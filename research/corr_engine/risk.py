"""Reference implementation of the Phase-05 risk engine (version 2.0.0).

This module is the *golden model* for the MQL5 port: the sizing chain, the two
hard caps and the governor are defined once here and tested against 1000 random
scenarios. Any divergence between this and the EA is a bug in the EA.

Design rules from `phase-05-risk-engine.md`:
- hard caps, not soft scaling (``H5`` showed soft scaling is indistinguishable
  from a random leverage cut);
- a position keeps the cluster it was opened in, even if clustering later
  changes;
- if the final size falls below the broker minimum, the trade is cancelled, never
  rounded up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

EPSILON = 1e-9


@dataclass(frozen=True)
class SymbolSpec:
    name: str
    base: str
    quote: str
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    point: float

    def value_per_unit(self, quote_to_account: float) -> float:
        """Account-currency P&L for a 1.0 price move, per lot."""
        return self.contract_size * quote_to_account


@dataclass
class Position:
    symbol: str
    direction: int  # +1 long, -1 short
    lots: float
    entry: float
    stop: float
    cluster: int

    def risk_amount(self, spec: SymbolSpec, quote_to_account: float) -> float:
        distance = abs(self.entry - self.stop)
        return self.lots * distance * spec.value_per_unit(quote_to_account)


@dataclass
class Intent:
    symbol: str
    direction: int
    entry: float
    stop: float


@dataclass
class SizingResult:
    lots: float
    stage_lots: dict[str, float] = field(default_factory=dict)
    reject_reason: str | None = None


@dataclass
class RiskParams:
    risk_per_trade_pct: float = 0.5
    max_cluster_risk_pct: float = 1.0
    max_currency_exposure_pct: float = 150.0
    max_portfolio_heat_pct: float = 2.0
    margin_buffer_pct: float = 0.30


def currency_exposure(
    positions: Iterable[Position],
    specs: dict[str, SymbolSpec],
    prices: dict[str, float],
    rates_to_account: dict[str, float],
) -> dict[str, float]:
    """Signed notional per currency, expressed in account currency.

    A long 1 lot EURUSD is +100k EUR and -110k USD. The two legs live in
    *different* currencies, so they are never netted against each other; they are
    only converted to the account currency to be comparable with equity.
    """
    exposure: dict[str, float] = {}
    for position in positions:
        spec = specs[position.symbol]
        notional = position.direction * position.lots * spec.contract_size
        price = prices[position.symbol]
        _add(exposure, spec.base, notional * rates_to_account[spec.base])
        _add(exposure, spec.quote, -notional * price * rates_to_account[spec.quote])
    return exposure


def exposure_pct(exposure: dict[str, float], equity: float) -> dict[str, float]:
    return {currency: value / equity * 100.0 for currency, value in exposure.items()}


def cluster_risk(
    positions: Iterable[Position], specs: dict[str, SymbolSpec], rates: dict[str, float]
) -> dict[int, float]:
    totals: dict[int, float] = {}
    for position in positions:
        spec = specs[position.symbol]
        totals[position.cluster] = totals.get(position.cluster, 0.0) + position.risk_amount(
            spec, rates[spec.quote]
        )
    return totals


def size_position(
    intent: Intent,
    spec: SymbolSpec,
    specs: dict[str, SymbolSpec],
    open_positions: list[Position],
    equity: float,
    prices: dict[str, float],
    rates_to_account: dict[str, float],
    cluster_of: int,
    params: RiskParams,
    free_margin: float | None = None,
    leverage: float = 100.0,
) -> SizingResult:
    """Run the six-stage chain and return the final size."""
    stages: dict[str, float] = {}
    value_per_unit = spec.value_per_unit(rates_to_account[spec.quote])
    stop_distance = abs(intent.entry - intent.stop)
    if stop_distance <= 0 or value_per_unit <= 0:
        return SizingResult(0.0, stages, "SIG_RISK_BAD_STOP")

    # [1] risk-based
    risk_amount = equity * params.risk_per_trade_pct / 100.0
    lots = risk_amount / (stop_distance * value_per_unit)
    stages["raw"] = lots

    # [2] hard cluster cap
    used = cluster_risk(open_positions, specs, rates_to_account)
    remaining = params.max_cluster_risk_pct / 100.0 * equity - used.get(cluster_of, 0.0)
    if remaining <= EPSILON:
        return SizingResult(0.0, stages, "SIG_RISK_CLUSTER_FULL")
    lots = min(lots, remaining / (stop_distance * value_per_unit))
    stages["cluster"] = lots

    # [3] hard currency cap
    lots = _apply_currency_cap(
        lots, intent, spec, specs, open_positions, equity, prices, rates_to_account, params
    )
    stages["currency"] = lots
    if lots <= EPSILON:
        return SizingResult(0.0, stages, "SIG_RISK_CCY_FULL")

    # [4] portfolio heat
    heat = sum(cluster_risk(open_positions, specs, rates_to_account).values())
    heat_cap = params.max_portfolio_heat_pct / 100.0 * equity
    if heat_cap - heat <= EPSILON:
        return SizingResult(0.0, stages, "SIG_RISK_HEAT_FULL")
    lots = min(lots, (heat_cap - heat) / (stop_distance * value_per_unit))
    stages["heat"] = lots

    # [5] margin
    if free_margin is not None:
        usable = max(0.0, free_margin * (1.0 - params.margin_buffer_pct))
        margin_per_lot = intent.entry * spec.contract_size / max(leverage, 1.0)
        margin_per_lot *= rates_to_account[spec.base]
        if margin_per_lot > 0:
            lots = min(lots, usable / margin_per_lot)
    stages["margin"] = lots

    # [6] broker constraints: floor to step, cancel below minimum
    lots = _floor_to_step(lots, spec.volume_step)
    lots = min(lots, spec.volume_max)
    if lots + EPSILON < spec.volume_min:
        return SizingResult(0.0, stages, "SIG_RISK_BELOW_MIN_LOT")
    stages["final"] = lots
    return SizingResult(lots, stages)


def _apply_currency_cap(
    lots: float,
    intent: Intent,
    spec: SymbolSpec,
    specs: dict[str, SymbolSpec],
    open_positions: list[Position],
    equity: float,
    prices: dict[str, float],
    rates: dict[str, float],
    params: RiskParams,
) -> float:
    """Largest size that keeps every touched currency inside the cap.

    Exposure is linear in lots, so each currency gives a closed-form bound:
    ``|current + lots * coef| <= cap``.
    """
    current = currency_exposure(open_positions, specs, prices, rates)
    cap = params.max_currency_exposure_pct / 100.0 * equity
    coefficients = {
        spec.base: intent.direction * spec.contract_size * rates[spec.base],
        spec.quote: -intent.direction * spec.contract_size * intent.entry * rates[spec.quote],
    }
    allowed = lots
    for currency, coefficient in coefficients.items():
        if abs(coefficient) < EPSILON:
            continue
        start = current.get(currency, 0.0)
        headroom = (cap - start) if coefficient > 0 else (-cap - start)
        allowed = min(allowed, max(0.0, headroom / coefficient))
    return allowed


def _add(store: dict[str, float], key: str, value: float) -> None:
    store[key] = store.get(key, 0.0) + value


def _floor_to_step(lots: float, step: float) -> float:
    if step <= 0:
        return lots
    return float(np.floor((lots + EPSILON) / step) * step)


@dataclass
class GovernorState:
    state: str
    drawdown_daily: float
    drawdown_weekly: float
    drawdown_total: float


def check_governor(
    equity: float,
    equity_day_start: float,
    equity_week_peak: float,
    equity_peak: float,
    max_daily_dd: float = 3.0,
    max_weekly_dd: float = 6.0,
    max_total_dd: float = 15.0,
) -> GovernorState:
    daily = (equity - equity_day_start) / equity_day_start * 100.0 if equity_day_start else 0.0
    weekly = (equity - equity_week_peak) / equity_week_peak * 100.0 if equity_week_peak else 0.0
    total = (equity_peak - equity) / equity_peak * 100.0 if equity_peak else 0.0
    if total >= max_total_dd:
        state = "HALTED"
    elif -daily >= max_daily_dd:
        state = "DAILY_STOP"
    elif -weekly >= max_weekly_dd:
        state = "REDUCED"
    else:
        state = "NORMAL"
    return GovernorState(state, daily, weekly, total)


def kill_switch_reasons(state: dict, thresholds: dict | None = None) -> list[str]:
    """Evaluate the seven triggers from phase-05 §5.1 against a state snapshot."""
    limits = {
        "total_dd_pct": 15.0,
        "consecutive_errors": 5,
        "missing_bars": 10,
        "exposure_breach_bars": 5,
        "margin_level_pct": 200.0,
        "spread_multiple": 3.0,
    }
    limits.update(thresholds or {})
    reasons = []
    if state.get("total_dd_pct", 0.0) >= limits["total_dd_pct"]:
        reasons.append("TOTAL_DD_LIMIT")
    if state.get("consecutive_errors", 0) >= limits["consecutive_errors"]:
        reasons.append("EXECUTION_ERRORS")
    if state.get("missing_bars", 0) > limits["missing_bars"]:
        reasons.append("DATA_GAP")
    if state.get("exposure_breach_bars", 0) >= limits["exposure_breach_bars"]:
        reasons.append("EXPOSURE_BREACH")
    if state.get("manual_flag", False):
        reasons.append("MANUAL_FLAG")
    if state.get("margin_level_pct", 10_000.0) < limits["margin_level_pct"]:
        reasons.append("MARGIN_LEVEL")
    if state.get("spread_multiple", 1.0) > limits["spread_multiple"]:
        reasons.append("SPREAD_SPIKE")
    return reasons
