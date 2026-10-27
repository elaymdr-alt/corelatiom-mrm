"""T2.6 - validate curated panels and write the dataset manifest.

The manifest is the reproducibility contract: every later report must cite the
``dataset_version`` and the SHA-256 of the panel it was computed from.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate panels and write manifest.json")
    parser.add_argument("--timeframes", nargs="*")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def validate(panel: pd.DataFrame) -> list[str]:
    problems = []
    if panel.index.duplicated().any():
        problems.append("duplicate timestamps")
    if not panel.index.is_monotonic_increasing:
        problems.append("index not sorted")
    if panel.index.tz is None:
        problems.append("index is timezone-naive")
    widths = {len(panel[field].columns) for field in panel.columns.get_level_values(0).unique()}
    if len(widths) != 1:
        problems.append("unequal column counts across fields")
    if (panel["close"] <= 0).to_numpy().any():
        problems.append("non-positive close")
    return problems


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    timeframes = args.timeframes or list(config["timeframes"].keys())

    files = []
    failed = False
    for timeframe in timeframes:
        path = paths.curated / f"panel_{timeframe}.parquet"
        if not path.exists():
            print(f"missing panel {timeframe}")
            failed = True
            continue
        panel = pd.read_parquet(path)
        problems = validate(panel)
        if problems:
            print(f"INVALID panel {timeframe}: {problems}")
            failed = True
            continue
        files.append(
            {
                "path": str(path.relative_to(common.PROJECT_ROOT)).replace("\\", "/"),
                "timeframe": timeframe,
                "rows": int(panel.shape[0]),
                "symbols": list(panel["close"].columns),
                "fields": list(panel.columns.get_level_values(0).unique()),
                "first_bar_utc": str(panel.index.min()),
                "last_bar_utc": str(panel.index.max()),
                "sha256": common.sha256_file(path),
            }
        )

    manifest = {
        "dataset_version": config["dataset_version"],
        "created_utc": common.utc_now_iso(),
        "source": config["source"],
        "range": config["range"],
        "split": config["split"],
        "align": config["align"],
        "files": files,
    }
    common.write_json(paths.meta / "manifest.json", manifest)
    print(f"manifest written with {len(files)} panels")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
