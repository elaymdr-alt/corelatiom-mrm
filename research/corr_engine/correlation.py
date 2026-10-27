"""Correlation estimators and stability diagnostics (Phase-03 §2, Phase-01 §4).

All functions operate on log returns, never on raw prices: correlation of two
non-stationary price series is spurious (SANAD-MADAR §4.2).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MIN_PERIODS_RATIO = 0.8
# Phase-03 §2.3: lambda scales with sampling frequency.
EWMA_LAMBDA = {"M15": 0.98, "H1": 0.97, "H4": 0.97, "D1": 0.94}
RHO_WEAK_THRESHOLD = 0.5
Z_95 = 1.959963984540054


@dataclass(frozen=True)
class StabilityMetrics:
    n_obs: int
    mean: float
    std: float
    cv: float
    rng: float
    p_weak: float
    sign_changes: int


def log_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """``ln(P_t / P_{t-1})``; the first row is NaN by construction (no look-ahead)."""
    if (prices <= 0).to_numpy().any():
        raise ValueError("non-positive prices present; run clean.py first")
    return np.log(prices).diff()


def min_periods_for(window: int) -> int:
    return max(10, int(round(MIN_PERIODS_RATIO * window)))


def rolling_pair_corr(
    left: pd.Series, right: pd.Series, window: int, min_periods: int | None = None
) -> pd.Series:
    """Pearson correlation over a trailing window, using closed bars only."""
    if min_periods is None:
        min_periods = min_periods_for(window)
    return left.rolling(window, min_periods=min_periods).corr(right)


def stability_metrics(rho: pd.Series, weak_threshold: float = RHO_WEAK_THRESHOLD) -> StabilityMetrics:
    """Six stability measures from Phase-01 §4.1 step 3."""
    clean = rho.dropna()
    if clean.empty:
        return StabilityMetrics(0, np.nan, np.nan, np.nan, np.nan, np.nan, 0)
    values = clean.to_numpy()
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if values.size > 1 else np.nan
    cv = float(std / abs(mean)) if mean not in (0.0,) and np.isfinite(std) else np.nan
    signs = np.sign(values)
    nonzero = signs[signs != 0]
    changes = int(np.count_nonzero(np.diff(nonzero))) if nonzero.size > 1 else 0
    return StabilityMetrics(
        n_obs=int(values.size),
        mean=mean,
        std=std,
        cv=cv,
        rng=float(values.max() - values.min()),
        p_weak=float(np.mean(np.abs(values) < weak_threshold)),
        sign_changes=changes,
    )


def ar1_phi(series: pd.Series) -> float:
    """Lag-1 autocorrelation, clipped away from the unit root."""
    clean = series.dropna()
    if clean.size < 3:
        return 0.0
    x = clean.to_numpy(dtype=float)
    x0, x1 = x[:-1], x[1:]
    if x0.std() == 0 or x1.std() == 0:
        return 0.0
    phi = float(np.corrcoef(x0, x1)[0, 1])
    return float(np.clip(phi, -0.99, 0.99))


def effective_n(n_obs: int, phi: float) -> float:
    """Phase-01 §4.1 step 4: N_eff = N (1 - phi) / (1 + phi)."""
    if n_obs <= 0:
        return 0.0
    phi = float(np.clip(phi, -0.99, 0.99))
    return max(4.0, n_obs * (1.0 - phi) / (1.0 + phi))


def fisher_ci(rho: float, n_eff: float, z: float = Z_95) -> tuple[float, float]:
    """Fisher z interval; returns (nan, nan) when the sample is too small."""
    if not np.isfinite(rho) or n_eff <= 3:
        return (np.nan, np.nan)
    clipped = float(np.clip(rho, -0.999999, 0.999999))
    z_value = np.arctanh(clipped)
    se = 1.0 / np.sqrt(n_eff - 3.0)
    return (float(np.tanh(z_value - z * se)), float(np.tanh(z_value + z * se)))


def beta_hedge_ratio(left: pd.Series, right: pd.Series) -> float:
    """Coverage ratio beta = Cov(A,B) / Var(B) (Phase-03 §2.5)."""
    frame = pd.concat([left, right], axis=1).dropna()
    if len(frame) < 3:
        return np.nan
    a = frame.iloc[:, 0].to_numpy()
    b = frame.iloc[:, 1].to_numpy()
    var_b = float(np.var(b, ddof=1))
    if var_b == 0:
        return np.nan
    return float(np.cov(a, b, ddof=1)[0, 1] / var_b)


def ewma_corr_series(
    returns: pd.DataFrame, left: str, right: str, lam: float
) -> pd.Series:
    """RiskMetrics EWMA correlation path for one pair (zero-mean assumption)."""
    x = returns[left].to_numpy(dtype=float)
    y = returns[right].to_numpy(dtype=float)
    cov = var_x = var_y = 0.0
    out = np.full(x.size, np.nan)
    for t in range(x.size):
        if np.isnan(x[t]) or np.isnan(y[t]):
            out[t] = np.nan
            continue
        cov = lam * cov + (1.0 - lam) * x[t] * y[t]
        var_x = lam * var_x + (1.0 - lam) * x[t] * x[t]
        var_y = lam * var_y + (1.0 - lam) * y[t] * y[t]
        denom = np.sqrt(var_x * var_y)
        out[t] = cov / denom if denom > 0 else np.nan
    return pd.Series(out, index=returns.index, name=f"ewma_{left}_{right}")


def ewma_corr_matrix(returns: pd.DataFrame, lam: float) -> pd.DataFrame:
    """Last EWMA correlation matrix, computed with a single vectorised recursion."""
    values = returns.to_numpy(dtype=float)
    n_assets = values.shape[1]
    cov = np.zeros((n_assets, n_assets))
    for t in range(values.shape[0]):
        row = values[t]
        if np.isnan(row).any():
            continue
        cov = lam * cov + (1.0 - lam) * np.outer(row, row)
    std = np.sqrt(np.diag(cov))
    with np.errstate(divide="ignore", invalid="ignore"):
        corr = cov / np.outer(std, std)
    corr = np.clip(corr, -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    return pd.DataFrame(corr, index=returns.columns, columns=returns.columns)


def spearman_pair(left: pd.Series, right: pd.Series) -> float:
    """Rank correlation, robust to single-bar news spikes (SANAD-MADAR §4.4)."""
    frame = pd.concat([left, right], axis=1).dropna()
    if len(frame) < 3:
        return np.nan
    return float(frame.iloc[:, 0].corr(frame.iloc[:, 1], method="spearman"))


class CorrelationCalculator:
    """Facade used by the pipeline: one object, one correlation policy."""

    def __init__(self, window: int = 200, method: str = "pearson", min_periods: int | None = None):
        if method not in {"pearson", "spearman"}:
            raise ValueError(f"unsupported method: {method}")
        self.window = window
        self.method = method
        self.min_periods = min_periods if min_periods is not None else min_periods_for(window)

    def matrix(self, returns: pd.DataFrame) -> pd.DataFrame:
        """Full-sample matrix; a constant series yields NaN instead of a fake 1.0."""
        frame = returns.dropna(how="all")
        if self.method == "spearman":
            return frame.corr(method="spearman", min_periods=self.min_periods)
        return frame.corr(method="pearson", min_periods=self.min_periods)

    def rolling_pair(self, returns: pd.DataFrame, left: str, right: str) -> pd.Series:
        return rolling_pair_corr(returns[left], returns[right], self.window, self.min_periods)

    def ewma(self, returns: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        lam = EWMA_LAMBDA.get(timeframe)
        if lam is None:
            raise ValueError(f"no EWMA lambda configured for {timeframe}")
        return ewma_corr_matrix(returns, lam)
