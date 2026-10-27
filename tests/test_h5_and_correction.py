"""Tests for the multiple-testing correction and the ATR helper used by H5."""
from __future__ import annotations

import numpy as np

from scripts.phase1_h3 import benjamini_hochberg
from scripts.phase1_h5 import _atr


def test_bh_is_monotone_and_bounded():
    pvalues = [0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205]
    qvalues = benjamini_hochberg(pvalues)
    assert np.all(qvalues >= np.array(pvalues) - 1e-12)
    assert np.all(qvalues <= 1.0)
    assert np.all(np.diff(qvalues) >= -1e-12)


def test_bh_matches_hand_computation():
    # m=4, sorted p: 0.01, 0.02, 0.03, 0.04 -> q = p*4/rank, then monotone from the top
    pvalues = [0.04, 0.01, 0.03, 0.02]
    qvalues = benjamini_hochberg(pvalues)
    expected = {0.01: 0.04, 0.02: 0.04, 0.03: 0.04, 0.04: 0.04}
    for p, q in zip(pvalues, qvalues):
        assert abs(q - expected[p]) < 1e-12


def test_bh_single_test_is_identity():
    assert benjamini_hochberg([0.03])[0] == 0.03


def test_atr_warmup_and_positivity():
    rng = np.random.default_rng(3)
    close = 100 + np.cumsum(rng.normal(0, 0.5, 200))
    high = close + 0.4
    low = close - 0.4
    atr = _atr(high, low, close, 14)
    assert np.isnan(atr[:13]).all()
    assert np.isfinite(atr[13:]).all()
    assert (atr[13:] > 0).all()
