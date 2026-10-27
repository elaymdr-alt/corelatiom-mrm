"""Unit tests for the Phase-05 risk engine.

Each test pins one rule from `phase-05-risk-engine.md` §2: the currency
decomposition, the two hard caps, the min-lot cancellation, the governor and the
seven kill-switch triggers.
"""
from __future__ import annotations

import pytest

from corr_engine.risk import (
    Intent,
    Position,
    RiskParams,
    SymbolSpec,
    check_governor,
    cluster_risk,
    currency_exposure,
    exposure_pct,
    kill_switch_reasons,
    size_position,
)

EURUSD = SymbolSpec("EURUSD", "EUR", "USD", 100_000, 0.01, 100, 0.01, 1e-5)
EURJPY = SymbolSpec("EURJPY", "EUR", "JPY", 100_000, 0.01, 100, 0.01, 1e-3)
SPECS = {"EURUSD": EURUSD, "EURJPY": EURJPY}
PRICES = {"EURUSD": 1.10, "EURJPY": 165.0}
RATES = {"USD": 1.0, "EUR": 1.10, "JPY": 1.0 / 150.0}


def test_long_eurusd_is_long_eur_short_usd():
    position = Position("EURUSD", 1, 1.0, 1.10, 1.09, 0)
    pct = exposure_pct(currency_exposure([position], SPECS, PRICES, RATES), 100_000)
    assert pct["EUR"] == pytest.approx(110.0)
    assert pct["USD"] == pytest.approx(-110.0)


def test_opposite_positions_net_to_zero():
    book = [Position("EURUSD", 1, 1.0, 1.10, 1.09, 0), Position("EURUSD", -1, 1.0, 1.10, 1.11, 0)]
    pct = exposure_pct(currency_exposure(book, SPECS, PRICES, RATES), 100_000)
    assert pct["EUR"] == pytest.approx(0.0, abs=1e-9)
    assert pct["USD"] == pytest.approx(0.0, abs=1e-9)


def test_cross_pair_decomposes_into_both_legs():
    position = Position("EURJPY", 1, 1.0, 165.0, 164.0, 0)
    pct = exposure_pct(currency_exposure([position], SPECS, PRICES, RATES), 100_000)
    assert pct["EUR"] == pytest.approx(110.0)
    assert pct["JPY"] == pytest.approx(-110.0)


def test_cluster_cap_limits_size():
    params = RiskParams(max_cluster_risk_pct=1.0, max_portfolio_heat_pct=10.0)
    book = [Position("EURUSD", 1, 0.8, 1.10, 1.09, 0)]  # 0.8% risk in cluster 0
    intent = Intent("EURUSD", 1, 1.10, 1.09)
    result = size_position(intent, EURUSD, SPECS, book, 100_000, PRICES, RATES, 0, params)
    assert result.lots > 0
    total = cluster_risk(book + [Position("EURUSD", 1, result.lots, 1.10, 1.09, 0)], SPECS, RATES)
    assert total[0] / 100_000 * 100 <= 1.0 + 1e-6


def test_cluster_full_rejects():
    params = RiskParams(max_cluster_risk_pct=1.0)
    book = [Position("EURUSD", 1, 1.0, 1.10, 1.09, 0)]  # exactly 1%
    result = size_position(Intent("EURUSD", 1, 1.10, 1.09), EURUSD, SPECS, book, 100_000, PRICES, RATES, 0, params)
    assert result.lots == 0
    assert result.reject_reason == "SIG_RISK_CLUSTER_FULL"


def test_currency_cap_stops_exactly_at_the_limit():
    params = RiskParams(max_currency_exposure_pct=150.0, max_cluster_risk_pct=100.0, max_portfolio_heat_pct=100.0)
    book = [Position("EURUSD", 1, 1.0, 1.10, 1.09, 0)]  # EUR +110%, USD -110%
    result = size_position(Intent("EURUSD", 1, 1.10, 1.09), EURUSD, SPECS, book, 100_000, PRICES, RATES, 0, params)
    assert result.lots > 0
    combined = book + [Position("EURUSD", 1, result.lots, 1.10, 1.09, 0)]
    pct = exposure_pct(currency_exposure(combined, SPECS, PRICES, RATES), 100_000)
    assert pct["EUR"] == pytest.approx(150.0, abs=0.5)
    assert pct["USD"] == pytest.approx(-150.0, abs=0.5)


def test_currency_full_rejects():
    params = RiskParams(max_currency_exposure_pct=150.0, max_cluster_risk_pct=100.0, max_portfolio_heat_pct=100.0)
    book = [Position("EURUSD", 1, 1.37, 1.10, 1.09, 0)]  # above the 150% cap
    result = size_position(Intent("EURUSD", 1, 1.10, 1.09), EURUSD, SPECS, book, 100_000, PRICES, RATES, 0, params)
    assert result.lots == 0
    assert result.reject_reason == "SIG_RISK_CCY_FULL"


def test_below_min_lot_cancels_instead_of_rounding():
    params = RiskParams()
    result = size_position(Intent("EURUSD", 1, 1.10, 1.0999), EURUSD, SPECS, [], 100.0, PRICES, RATES, 0, params)
    assert result.lots == 0
    assert result.reject_reason == "SIG_RISK_BELOW_MIN_LOT"


def test_zero_stop_is_rejected():
    result = size_position(Intent("EURUSD", 1, 1.10, 1.10), EURUSD, SPECS, [], 100_000, PRICES, RATES, 0, RiskParams())
    assert result.reject_reason == "SIG_RISK_BAD_STOP"


def test_volume_step_is_floored():
    params = RiskParams(max_cluster_risk_pct=100, max_portfolio_heat_pct=100, max_currency_exposure_pct=10_000)
    result = size_position(Intent("EURUSD", 1, 1.10, 1.05), EURUSD, SPECS, [], 100_000, PRICES, RATES, 0, params)
    assert result.lots > 0
    assert result.lots % 0.01 == pytest.approx(0.0, abs=1e-9)


def test_governor_states():
    assert check_governor(9_700, 10_000, 10_000, 10_000).state == "DAILY_STOP"
    assert check_governor(9_000, 9_000, 10_000, 10_000).state == "REDUCED"
    assert check_governor(8_400, 10_000, 10_000, 10_000).state == "HALTED"
    assert check_governor(10_100, 10_000, 10_000, 10_100).state == "NORMAL"


def test_kill_switch_covers_all_triggers():
    state = {
        "total_dd_pct": 16.0,
        "consecutive_errors": 6,
        "missing_bars": 11,
        "exposure_breach_bars": 6,
        "manual_flag": True,
        "margin_level_pct": 150.0,
        "spread_multiple": 4.0,
    }
    reasons = kill_switch_reasons(state)
    assert set(reasons) == {
        "TOTAL_DD_LIMIT",
        "EXECUTION_ERRORS",
        "DATA_GAP",
        "EXPOSURE_BREACH",
        "MANUAL_FLAG",
        "MARGIN_LEVEL",
        "SPREAD_SPIKE",
    }


def test_kill_switch_quiet_when_healthy():
    assert kill_switch_reasons({"total_dd_pct": 1.0, "margin_level_pct": 800.0}) == []
