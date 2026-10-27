"""Statistical validation helpers: ADF/Engle-Granger, half-life, DFA-Hurst, CCF.

Implements Phase-01 §6 and §7 including the corrective requirements R-03
(remove non-synchronous periods from lead-lag tests) and R-04 (no classical
R/S estimator; DFA with Monte-Carlo confidence interval).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint, grangercausalitytests


class ValidationUtils:
    """Thin, testable wrappers around statsmodels plus the DFA estimator."""

    @staticmethod
    def engle_granger(left: pd.Series, right: pd.Series, maxlag: int | None = None) -> dict:
        """Cointegration test on log prices using the correct EG critical values.

        ``autolag`` is disabled: on 40k intraday bars the AIC search fits dozens
        of auxiliary regressions per call and dominates the runtime, while the
        Schwert rule gives the same lag order in practice.
        """
        frame = pd.concat([left, right], axis=1).dropna()
        if len(frame) < 30:
            return {"stat": np.nan, "pvalue": np.nan, "crit": {}}
        if maxlag is None:
            # Schwert rule, capped so the AIC search stays affordable on 40k bars.
            maxlag = min(20, int(round(12 * (len(frame) / 100.0) ** 0.25)))
        stat, pvalue, crit = coint(frame.iloc[:, 0], frame.iloc[:, 1], maxlag=maxlag, autolag="aic")
        if hasattr(crit, "items"):
            crit_values = {str(key): float(value) for key, value in crit.items()}
        else:  # statsmodels >= 0.15 returns an ndarray ordered 1%, 5%, 10%
            crit_values = {"1%": float(crit[0]), "5%": float(crit[1]), "10%": float(crit[2])}
        return {"stat": float(stat), "pvalue": float(pvalue), "crit": crit_values}

    @staticmethod
    def half_life(spread: pd.Series) -> float:
        """AR(1) half-life in bars; ``inf`` when there is no mean reversion."""
        clean = spread.dropna()
        if len(clean) < 10:
            return float("inf")
        lagged = clean.shift(1).dropna()
        delta = clean.diff().dropna()
        common = lagged.index.intersection(delta.index)
        x = lagged.loc[common].to_numpy()
        y = delta.loc[common].to_numpy()
        design = np.column_stack([np.ones_like(x), x])
        coef, *_ = np.linalg.lstsq(design, y, rcond=None)
        b = float(coef[1])
        if b >= 0:
            return float("inf")
        theta = -np.log(1.0 + b)
        return float(np.log(2.0) / theta) if theta > 0 else float("inf")

    @staticmethod
    def dfa_hurst(series: pd.Series, n_boot: int = 1000, seed: int = 42) -> dict:
        """DFA exponent plus a permutation envelope.

        The envelope is the distribution of H after shuffling the series, i.e.
        what H looks like when there is no serial dependence. It is a null
        distribution, not a confidence interval for H: an observed H above the
        envelope means significant persistence, below it significant
        anti-persistence (mean reversion).
        """
        clean = series.dropna().to_numpy(dtype=float)
        if clean.size < 100:
            return {"h": np.nan, "null_low": np.nan, "null_high": np.nan, "n_boot": 0}
        h = _dfa_point(clean)
        if n_boot <= 0:
            return {"h": h, "null_low": np.nan, "null_high": np.nan, "n_boot": 0}
        rng = np.random.default_rng(seed)
        draws = np.array([_dfa_point(rng.permutation(clean)) for _ in range(n_boot)])
        low, high = np.nanpercentile(draws, [2.5, 97.5])
        return {"h": h, "null_low": float(low), "null_high": float(high), "n_boot": int(n_boot)}

    @staticmethod
    def ccf(left: pd.Series, right: pd.Series, max_lag: int = 20) -> pd.Series:
        """CCF(k) = corr(r_A,t, r_B,t-k) for k in [-max_lag, +max_lag]."""
        frame = pd.concat([left, right], axis=1).dropna()
        if len(frame) < max_lag + 30:
            return pd.Series(dtype=float)
        a = frame.iloc[:, 0]
        b = frame.iloc[:, 1]
        lags = range(-max_lag, max_lag + 1)
        values = [a.corr(b.shift(k)) for k in lags]
        return pd.Series(values, index=list(lags), dtype=float)

    @staticmethod
    def granger(left: pd.Series, right: pd.Series, maxlag: int = 5) -> dict:
        """Granger causality: does ``right`` help predict ``left``?"""
        frame = pd.concat([left, right], axis=1).dropna()
        if len(frame) < maxlag * 10:
            return {"min_pvalue": np.nan, "best_lag": None}
        data = frame.to_numpy()
        result = grangercausalitytests(data, maxlag=maxlag, verbose=False)
        pvalues = {lag: res[0]["ssr_ftest"][1] for lag, res in result.items()}
        best_lag = min(pvalues, key=pvalues.get)
        return {"min_pvalue": float(pvalues[best_lag]), "best_lag": int(best_lag)}

    @staticmethod
    def newey_west_tstat(values: pd.Series, lags: int = 5) -> float:
        """t-statistic of the mean with Newey-West standard errors."""
        clean = values.dropna().to_numpy(dtype=float)
        n = clean.size
        if n < 10:
            return np.nan
        mean = clean.mean()
        demeaned = clean - mean
        var = float(np.dot(demeaned, demeaned) / n)
        for lag in range(1, min(lags, n - 1) + 1):
            weight = 1.0 - lag / (lags + 1.0)
            cov = float(np.dot(demeaned[lag:], demeaned[:-lag]) / n)
            var += 2.0 * weight * cov
        if var <= 0:
            return np.nan
        return float(mean / np.sqrt(var / n))


def _dfa_point(series: np.ndarray, min_window: int = 16, max_window: int = 1024) -> float:
    profile = np.cumsum(series - series.mean())
    windows = [2**k for k in range(4, 11) if 2**k <= len(series) // 4]
    windows = [w for w in windows if w >= min_window]
    if len(windows) < 3:
        return np.nan
    fluctuations = []
    for window in windows:
        segments = len(profile) // window
        if segments < 2:
            continue
        reshaped = profile[: segments * window].reshape(segments, window)
        t = np.arange(window)
        design = np.column_stack([np.ones(window), t])
        coeffs, *_ = np.linalg.lstsq(design, reshaped.T, rcond=None)
        trend = (design @ coeffs).T
        rms = np.sqrt(np.mean((reshaped - trend) ** 2, axis=1))
        fluctuations.append(np.sqrt(np.mean(rms**2)))
    if len(fluctuations) < 3:
        return np.nan
    log_n = np.log(windows[: len(fluctuations)])
    log_f = np.log(np.asarray(fluctuations))
    slope, _ = np.polyfit(log_n, log_f, 1)
    return float(slope)
