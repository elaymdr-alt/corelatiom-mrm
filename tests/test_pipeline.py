"""Tests for the Phase-02 alignment and cleaning rules."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.align import build_panel
from scripts.clean import clean_frame


def _frame(times, closes, volume=10):
    index = pd.DatetimeIndex(times, tz="UTC")
    return pd.DataFrame(
        {
            "open": closes,
            "high": [c * 1.001 for c in closes],
            "low": [c * 0.999 for c in closes],
            "close": closes,
            "tick_volume": [volume] * len(closes),
            "spread": [10] * len(closes),
        },
        index=index,
    )


def test_clean_removes_duplicates_and_weekend():
    times = ["2024-01-05 10:00", "2024-01-05 10:00", "2024-01-06 12:00", "2024-01-08 10:00"]
    frame = _frame(times, [1.1, 1.1, 1.2, 1.3])
    cleaned, stats = clean_frame(frame, jump_sigma=8.0)
    assert stats["duplicates_removed"] == 1
    assert stats["weekend_removed"] == 1
    assert len(cleaned) == 2


def test_clean_flags_jump_but_keeps_row():
    times = pd.date_range("2024-01-08 10:00", periods=60, freq="15min", tz="UTC")
    closes = [1.10 + 0.00001 * i for i in range(60)]
    closes[30] = closes[29] * 1.05
    frame = _frame(times, closes)
    cleaned, stats = clean_frame(frame, jump_sigma=8.0)
    assert len(cleaned) == 60
    assert stats["jumps_flagged"] >= 1


def test_clean_marks_structural_gap():
    times = ["2024-01-08 10:00", "2024-01-08 10:15", "2024-01-08 14:00"]
    frame = _frame(times, [1.1, 1.11, 1.12])
    cleaned, stats = clean_frame(frame, jump_sigma=8.0)
    assert stats["structural_gaps"] == 1
    assert cleaned["structural_gap_flag"].iloc[-1]


def test_panel_has_no_bfill_behaviour():
    """A leading NaN must stay NaN: filling it backwards would leak the future."""
    times_a = pd.date_range("2024-01-08 10:00", periods=5, freq="15min", tz="UTC")
    times_b = times_a[2:]
    left = _frame(times_a, [1.1, 1.11, 1.12, 1.13, 1.14])
    right = _frame(times_b, [1.2, 1.21, 1.22])
    panel = build_panel({"A": left, "B": right}, gap_tolerance=2, max_nan_ratio=0.9)
    assert np.isnan(panel[("close", "B")].iloc[0])
    assert panel[("close", "B")].notna().sum() == 3


def test_panel_drops_rows_above_nan_ratio():
    times_a = pd.date_range("2024-01-08 10:00", periods=10, freq="15min", tz="UTC")
    left = _frame(times_a, list(np.linspace(1.1, 1.2, 10)))
    right = _frame(times_a[:2], [1.2, 1.21])
    panel = build_panel({"A": left, "B": right}, gap_tolerance=0, max_nan_ratio=0.3)
    assert len(panel) == 2
