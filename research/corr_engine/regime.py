"""Market-regime classification (Phase-01 §4.3, Phase-03 §3).

Sessions are derived from local exchange hours converted to UTC with zoneinfo,
so daylight-saving transitions are handled by the tz database instead of a
hard-coded UTC window (Phase-02 §4, T2.3 note on DST).
"""
from __future__ import annotations

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

LONDON_TZ = ZoneInfo("Europe/London")
NEW_YORK_TZ = ZoneInfo("America/New_York")
TOKYO_TZ = ZoneInfo("Asia/Tokyo")

LONDON_HOURS = (8, 17)
NEW_YORK_HOURS = (8, 17)
TOKYO_HOURS = (9, 18)


class RegimeDetector:
    """Session, volatility and risk-appetite labels for a UTC-indexed series."""

    @staticmethod
    def sessions(index: pd.DatetimeIndex) -> pd.DataFrame:
        if index.tz is None:
            index = index.tz_localize("UTC")
        london = index.tz_convert(LONDON_TZ)
        new_york = index.tz_convert(NEW_YORK_TZ)
        tokyo = index.tz_convert(TOKYO_TZ)
        in_london = _within(london, *LONDON_HOURS)
        in_new_york = _within(new_york, *NEW_YORK_HOURS)
        in_tokyo = _within(tokyo, *TOKYO_HOURS)
        return pd.DataFrame(
            {
                "london": in_london,
                "new_york": in_new_york,
                "tokyo": in_tokyo,
                "overlap_ldn_ny": in_london & in_new_york,
            },
            index=index,
        )

    @staticmethod
    def atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
        high, low, close = frame["high"], frame["low"], frame["close"]
        previous_close = close.shift(1)
        true_range = pd.concat(
            [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
            axis=1,
        ).max(axis=1)
        return true_range.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()

    @staticmethod
    def volatility_buckets(atr: pd.Series, buckets: int = 3) -> pd.Series:
        """Rank-based volatility buckets; labels are stable across regimes."""
        valid = atr.dropna()
        if valid.empty:
            return pd.Series(dtype="object", index=atr.index)
        ranks = valid.rank(pct=True)
        labels = np.minimum((ranks * buckets).astype(int), buckets - 1)
        names = ["low_vol", "mid_vol", "high_vol"] if buckets == 3 else [f"vol_{i}" for i in range(buckets)]
        mapped = labels.map(dict(enumerate(names)))
        return mapped.reindex(atr.index)

    @staticmethod
    def risk_appetite(dxy_returns: pd.Series, gold_returns: pd.Series) -> pd.Series:
        """Risk-off = dollar up and gold up; risk-on = dollar down (Phase-01 §4.3).

        The equity leg is optional in version 1 because the watchlist has no
        index instrument; the two-leg definition is documented as a limitation.
        """
        frame = pd.concat([dxy_returns, gold_returns], axis=1).dropna()
        if frame.empty:
            return pd.Series(dtype="object")
        usd_up = frame.iloc[:, 0] > 0
        gold_up = frame.iloc[:, 1] > 0
        labels = np.where(usd_up & gold_up, "risk_off", np.where(~usd_up, "risk_on", "neutral"))
        return pd.Series(labels, index=frame.index, name="risk_regime")


def _within(local_index: pd.DatetimeIndex, start_hour: int, end_hour: int) -> np.ndarray:
    hours = local_index.hour.to_numpy()
    weekday = local_index.dayofweek.to_numpy()
    return (hours >= start_hour) & (hours < end_hour) & (weekday < 5)
