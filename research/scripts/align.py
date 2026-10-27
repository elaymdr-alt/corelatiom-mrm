"""T2.3 / T2.5 - align symbols on a master calendar and build the analysis panel.

Policy (Phase-02 §4, T2.3):
1. master calendar = union of all symbol timestamps
2. reindex every symbol on it
3. forward-fill only short internal gaps (``gap_tolerance`` bars)
4. drop rows where more than ``max_nan_ratio`` of symbols are missing
``bfill`` is forbidden: it leaks future information into the past.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402

FIELDS = ["open", "high", "low", "close", "tick_volume", "spread"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Align staging data into a panel")
    parser.add_argument("--timeframes", nargs="*")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def load_staging(paths, symbol: str, timeframe: str) -> pd.DataFrame | None:
    path = paths.staging / f"{symbol}_{timeframe}_clean.parquet"
    if not path.exists():
        return None
    return pd.read_parquet(path)


def align_symbol(frame: pd.DataFrame, master: pd.DatetimeIndex, gap_tolerance: int) -> pd.DataFrame:
    fields = [field for field in FIELDS if field in frame.columns]
    aligned = frame[fields].reindex(master)
    if gap_tolerance > 0:
        aligned = aligned.ffill(limit=gap_tolerance)
    return aligned


def build_panel(frames: dict[str, pd.DataFrame], gap_tolerance: int, max_nan_ratio: float) -> pd.DataFrame:
    master = frames[sorted(frames)[0]].index
    for frame in frames.values():
        master = master.union(frame.index)
    master = master.sort_values()

    blocks = {}
    for symbol, frame in frames.items():
        blocks[symbol] = align_symbol(frame, master, gap_tolerance)

    panel = pd.concat(blocks, axis=1)
    panel.columns = pd.MultiIndex.from_tuples([(field, symbol) for symbol, field in panel.columns])

    close_block = panel["close"]
    nan_ratio = close_block.isna().mean(axis=1)
    keep = nan_ratio <= max_nan_ratio
    panel = panel.loc[keep]
    return panel


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    symbols = config["symbols"] + config.get("analysis_only", [])
    timeframes = args.timeframes or list(config["timeframes"].keys())
    gap_tolerance = config["align"]["gap_tolerance"]
    max_nan_ratio = config["align"]["max_nan_ratio"]

    for timeframe in timeframes:
        frames = {}
        for symbol in symbols:
            frame = load_staging(paths, symbol, timeframe)
            if frame is None or frame.empty:
                print(f"skip {symbol} {timeframe}: no staging data")
                continue
            frames[symbol] = frame
        if len(frames) < 2:
            print(f"skip {timeframe}: fewer than two symbols")
            continue
        panel = build_panel(frames, gap_tolerance, max_nan_ratio)
        target = paths.curated / f"panel_{timeframe}.parquet"
        panel.to_parquet(target, compression="snappy")
        coverage = panel["close"].notna().mean().mean()
        print(f"panel {timeframe}: {panel.shape[0]} rows x {len(frames)} symbols, mean coverage {coverage:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
