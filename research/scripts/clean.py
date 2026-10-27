"""T2.2 - apply the seven cleaning rules and write ``2-staging``.

Rules (Phase-02 §4): duplicates, non-positive prices, impossible jumps,
zero-volume bars, weekend bars, short gaps, structural gaps. Jumps are flagged,
never deleted: a large move is often real news and removing it would make the
risk model blind to exactly the events it must survive.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402

PRICE_COLUMNS = ["open", "high", "low", "close"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean raw bars into the staging layer")
    parser.add_argument("--symbols", nargs="*")
    parser.add_argument("--timeframes", nargs="*")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def clean_frame(frame: pd.DataFrame, jump_sigma: float) -> tuple[pd.DataFrame, dict]:
    stats: dict[str, int] = {}
    original_rows = len(frame)

    duplicated = int(frame.index.duplicated().sum())
    frame = frame[~frame.index.duplicated(keep="last")]
    stats["duplicates_removed"] = duplicated

    invalid_price = (frame[PRICE_COLUMNS] <= 0).any(axis=1)
    stats["invalid_price_removed"] = int(invalid_price.sum())
    frame = frame[~invalid_price]

    # The weekday must be taken from the *server* clock: a daily bar stamped
    # 00:00 server becomes 22:00 UTC of the previous calendar day, so filtering
    # on the UTC weekday would silently delete every Monday bar.
    if "time_server" in frame:
        server_time = pd.to_datetime(frame["time_server"], unit="s")
    else:
        server_time = pd.Series(frame.index.tz_localize(None), index=frame.index)
    weekend = server_time.dt.day_of_week >= 5
    stats["weekend_removed"] = int(weekend.sum())
    frame = frame[~weekend.to_numpy()]

    frame = frame.sort_index()
    returns = np.log(frame["close"]).diff()
    # Robust sigma (MAD-based): a single 5% spike would otherwise inflate the
    # very threshold used to detect it, and the jump would silently pass.
    median = returns.median()
    mad = (returns - median).abs().median()
    sigma = float(1.4826 * mad) if mad > 0 else float(returns.std(ddof=1))
    reversal = returns.shift(-1).abs() > returns.abs()
    jump = (returns.abs() > jump_sigma * sigma) & reversal
    frame["jump_flag"] = jump.fillna(False).to_numpy()
    stats["jumps_flagged"] = int(frame["jump_flag"].sum())

    if "tick_volume" in frame.columns:
        frame["zero_volume_flag"] = (frame["tick_volume"] == 0).to_numpy()
    else:
        frame["zero_volume_flag"] = False
    stats["zero_volume_flagged"] = int(frame["zero_volume_flag"].sum())

    gaps = frame.index.to_series().diff().dt.total_seconds()
    step = gaps.mode().iloc[0] if not gaps.dropna().empty else np.nan
    missing = (gaps / step).round().fillna(1).astype(int) - 1 if np.isfinite(step) else pd.Series(0, index=frame.index)
    frame["gap_bars"] = missing.clip(lower=0).to_numpy()
    frame["structural_gap_flag"] = (frame["gap_bars"] > 3).to_numpy()
    stats["short_gaps"] = int(((frame["gap_bars"] > 0) & (frame["gap_bars"] <= 3)).sum())
    stats["structural_gaps"] = int(frame["structural_gap_flag"].sum())

    stats["rows_in"] = original_rows
    stats["rows_out"] = int(len(frame))
    stats["sigma_returns"] = sigma
    return frame, stats


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    symbols = args.symbols or config["symbols"] + config.get("analysis_only", [])
    timeframes = args.timeframes or list(config["timeframes"].keys())

    report: dict[str, dict] = {}
    failures = 0
    for symbol in symbols:
        for timeframe in timeframes:
            source = paths.raw / symbol / f"{timeframe}.parquet"
            if not source.exists():
                print(f"missing raw {source}")
                failures += 1
                continue
            frame = pd.read_parquet(source)
            cleaned, stats = clean_frame(frame, config["qa"]["jump_sigma"])
            target = paths.staging / f"{symbol}_{timeframe}_clean.parquet"
            cleaned.to_parquet(target, compression="snappy")
            report[f"{symbol}_{timeframe}"] = stats
            print(f"cleaned {symbol} {timeframe}: {stats['rows_in']} -> {stats['rows_out']}")

    with open(paths.meta / "clean_report.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
