"""Tests for the validation estimators used by the H3 gate.

Each estimator is checked against a process whose answer is known analytically,
so a silent regression cannot flip a hypothesis verdict.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from corr_engine.validation import ValidationUtils


def _ar1(phi: float, n: int, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed)
    values = np.zeros(n)
    for i in range(1, n):
        values[i] = phi * values[i - 1] + rng.normal()
    return pd.Series(values)


def test_half_life_matches_ar1_formula():
    series = _ar1(0.9, 4000, seed=1)
    expected = np.log(2) / -np.log(0.9)
    assert ValidationUtils.half_life(series) == pytest.approx(expected, rel=0.15)


def test_half_life_infinite_without_mean_reversion():
    trending = pd.Series(np.linspace(0, 10, 500))
    assert ValidationUtils.half_life(trending) == float("inf")


def test_dfa_white_noise_is_near_half():
    rng = np.random.default_rng(3)
    noise = pd.Series(rng.normal(size=5000))
    result = ValidationUtils.dfa_hurst(noise, n_boot=0)
    assert result["h"] == pytest.approx(0.5, abs=0.08)


def test_dfa_random_walk_is_super_diffusive():
    rng = np.random.default_rng(4)
    walk = pd.Series(np.cumsum(rng.normal(size=5000)))
    assert ValidationUtils.dfa_hurst(walk, n_boot=0)["h"] > 1.2


def test_dfa_permutation_envelope_brackets_white_noise():
    rng = np.random.default_rng(5)
    noise = pd.Series(rng.normal(size=2000))
    result = ValidationUtils.dfa_hurst(noise, n_boot=200)
    assert result["null_low"] < result["h"] < result["null_high"]


def test_dfa_random_walk_exceeds_permutation_envelope():
    rng = np.random.default_rng(9)
    walk = pd.Series(np.cumsum(rng.normal(size=2000)))
    result = ValidationUtils.dfa_hurst(walk, n_boot=200)
    assert result["h"] > result["null_high"]


def test_engle_granger_detects_synthetic_cointegration():
    rng = np.random.default_rng(6)
    common_trend = np.cumsum(rng.normal(size=1200))
    noise = np.zeros(1200)
    for i in range(1, 1200):
        noise[i] = 0.9 * noise[i - 1] + rng.normal(scale=0.1)
    left = pd.Series(2 * common_trend + noise + 5)
    right = pd.Series(common_trend)
    assert ValidationUtils.engle_granger(left, right)["pvalue"] < 0.01


def test_engle_granger_rejects_independent_walks():
    rng = np.random.default_rng(7)
    left = pd.Series(np.cumsum(rng.normal(size=1200)))
    right = pd.Series(np.cumsum(rng.normal(size=1200)))
    assert ValidationUtils.engle_granger(left, right)["pvalue"] > 0.05


def test_ccf_peaks_at_known_lag():
    rng = np.random.default_rng(8)
    driver = pd.Series(rng.normal(size=2000))
    follower = driver.shift(3) + pd.Series(rng.normal(scale=0.1, size=2000))
    ccf = ValidationUtils.ccf(follower, driver, max_lag=10)
    assert ccf.idxmax() == 3
