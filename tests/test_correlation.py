"""Unit tests for the correlation core (normal, boundary and degenerate cases)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from corr_engine.correlation import (
    ar1_phi,
    beta_hedge_ratio,
    effective_n,
    ewma_corr_matrix,
    fisher_ci,
    log_returns,
    rolling_pair_corr,
    spearman_pair,
    stability_metrics,
)


@pytest.fixture()
def prices() -> pd.DataFrame:
    index = pd.date_range("2024-01-01", periods=300, freq="h", tz="UTC")
    rng = np.random.default_rng(7)
    steps = rng.normal(0, 0.001, size=(300, 2))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=index, columns=["A", "B"])


def test_log_returns_matches_manual(prices):
    returns = log_returns(prices)
    assert np.isnan(returns.iloc[0]).all()
    expected = np.log(prices["A"].iloc[1] / prices["A"].iloc[0])
    assert returns["A"].iloc[1] == pytest.approx(expected)


def test_log_returns_rejects_non_positive():
    frame = pd.DataFrame({"A": [1.0, 0.0, 1.0]})
    with pytest.raises(ValueError):
        log_returns(frame)


def test_rolling_corr_detects_perfect_relation():
    index = pd.date_range("2024-01-01", periods=100, freq="h", tz="UTC")
    base = pd.Series(np.linspace(1, 2, 100), index=index)
    rho = rolling_pair_corr(base, -2 * base, 20)
    assert rho.dropna().iloc[-1] == pytest.approx(-1.0, abs=1e-9)


def test_stability_metrics_on_constant_series():
    rho = pd.Series([0.8] * 50)
    metrics = stability_metrics(rho)
    assert metrics.std == pytest.approx(0.0, abs=1e-12)
    assert metrics.sign_changes == 0
    assert metrics.p_weak == 0.0


def test_effective_n_shrinks_with_autocorrelation():
    assert effective_n(1000, 0.0) == pytest.approx(1000.0)
    assert effective_n(1000, 0.5) == pytest.approx(1000 / 3, rel=1e-6)
    assert effective_n(10, 0.99) >= 4


def test_fisher_ci_brackets_estimate():
    low, high = fisher_ci(0.8, 500)
    assert low < 0.8 < high
    assert low > 0.7


def test_fisher_ci_returns_nan_for_tiny_sample():
    low, high = fisher_ci(0.8, 3)
    assert np.isnan(low) and np.isnan(high)


def test_ar1_phi_detects_persistence():
    rng = np.random.default_rng(3)
    noise = rng.normal(size=2000)
    series = np.zeros(2000)
    for i in range(1, 2000):
        series[i] = 0.7 * series[i - 1] + noise[i]
    assert ar1_phi(pd.Series(series)) == pytest.approx(0.7, abs=0.05)


def test_beta_hedge_ratio_recovers_scale():
    rng = np.random.default_rng(11)
    b = pd.Series(rng.normal(size=500))
    a = 2.0 * b + rng.normal(0, 0.01, size=500)
    assert beta_hedge_ratio(a, b) == pytest.approx(2.0, abs=0.05)


def test_ewma_matrix_is_valid_correlation(prices):
    returns = log_returns(prices).dropna()
    corr = ewma_corr_matrix(returns, 0.97)
    assert np.allclose(np.diag(corr), 1.0)
    assert np.allclose(corr, corr.T)
    assert (corr.to_numpy() <= 1.0).all() and (corr.to_numpy() >= -1.0).all()


def test_spearman_is_robust_to_outlier():
    index = pd.date_range("2024-01-01", periods=300, freq="h", tz="UTC")
    rng = np.random.default_rng(19)
    base = pd.Series(rng.normal(size=300), index=index)
    coupled = base + pd.Series(rng.normal(0, 0.3, size=300), index=index)
    spiked = coupled.copy()
    spiked.iloc[10] = 50.0
    assert spearman_pair(spiked, base) > 0.5
