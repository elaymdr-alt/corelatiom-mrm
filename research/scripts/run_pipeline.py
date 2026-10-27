"""Run the whole Phase-02 chain with one command (AC2.7).

    python run_pipeline.py --all
    python run_pipeline.py --steps fetch clean align qa panel
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402

SCRIPTS = {
    "fetch": "fetch.py",
    "clean": "clean.py",
    "align": "align.py",
    "qa": "qa.py",
    "panel": "build_panel.py",
}
ORDER = ["fetch", "clean", "align", "qa", "panel"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase-02 pipeline runner")
    parser.add_argument("--all", action="store_true", help="run every step in order")
    parser.add_argument("--steps", nargs="*", choices=list(SCRIPTS), default=[])
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    steps = ORDER if args.all or not args.steps else [step for step in ORDER if step in args.steps]
    if not steps:
        print("nothing to run")
        return 2

    for step in steps:
        command = [sys.executable, str(Path(__file__).resolve().parent / SCRIPTS[step]), "--config", args.config]
        started = time.time()
        print(f"\n=== {step} ===")
        result = subprocess.run(command, check=False)
        elapsed = time.time() - started
        if result.returncode != 0:
            print(f"step {step} failed with code {result.returncode} after {elapsed:.1f}s")
            return result.returncode
        print(f"step {step} ok in {elapsed:.1f}s")
    print("\npipeline complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
