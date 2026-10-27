"""Phase-01 §7 - H4 lead-lag test with the R-03 de-biasing filters.

Three mandatory filters before a lag may be believed:
1. only London-New York overlap hours (deepest liquidity),
2. drop bars whose spread is above the 75th percentile of that symbol,
3. recompute on two independent halves and require the same peak lag.

Without them, the "leader" is usually just the more liquid instrument.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _common as common  # noqa: E402
from corr_engine.correlation import log_returns  # noqa: E402
from corr_engine.regime import RegimeDetector  # noqa: E402
from corr_engine.validation import ValidationUtils  # noqa: E402

MAX_LAG = 20
MIN_IMPROVEMENT = 0.05


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="H4 lead-lag test")
    parser.add_argument("--timeframes", nargs="*", default=["M15", "H1"])
    parser.add_argument("--top", type=int, default=6)
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def load_candidates(timeframe: str, top: int) -> list[tuple[str, str]]:
    source = common.PROJECT_ROOT / "reports" / "phase-01" / "data" / "h1_stability_all.csv"
    frame = pd.read_csv(source)
    subset = frame[(frame["timeframe"] == timeframe) & (frame["verdict"] != "رد")]
    subset = subset.reindex(subset["mean_rho"].abs().sort_values(ascending=False).index)
    return [(row.left, row.right) for row in subset.head(top).itertuples()]


def liquid_mask(panel: pd.DataFrame, left: str, right: str) -> pd.Series:
    sessions = RegimeDetector.sessions(panel.index)
    mask = sessions["overlap_ldn_ny"].to_numpy().copy()
    for symbol in (left, right):
        spread = panel[("spread", symbol)]
        threshold = spread.quantile(0.75)
        mask &= (spread <= threshold).fillna(False).to_numpy()
    return pd.Series(mask, index=panel.index)


def peak(ccf: pd.Series) -> tuple[int, float]:
    if ccf.empty:
        return 0, np.nan
    return int(ccf.abs().idxmax()), float(ccf.loc[ccf.abs().idxmax()])


def analyse(panel: pd.DataFrame, left: str, right: str) -> dict:
    prices = panel["close"][[left, right]]
    returns = log_returns(prices)
    full = ValidationUtils.ccf(returns[left], returns[right], MAX_LAG)
    mask = liquid_mask(panel, left, right)
    filtered = returns.loc[mask]
    clean = ValidationUtils.ccf(filtered[left], filtered[right], MAX_LAG)

    half = len(filtered) // 2
    first = ValidationUtils.ccf(filtered[left].iloc[:half], filtered[right].iloc[:half], MAX_LAG)
    second = ValidationUtils.ccf(filtered[left].iloc[half:], filtered[right].iloc[half:], MAX_LAG)

    lag_all, value_all = peak(full)
    lag_clean, value_clean = peak(clean)
    lag_first, _ = peak(first)
    lag_second, _ = peak(second)
    n_eff = int(filtered[left].notna().sum())
    threshold = 2.0 / np.sqrt(n_eff) if n_eff > 0 else np.nan

    stable = lag_first == lag_second == lag_clean
    significant = np.isfinite(value_clean) and abs(value_clean) > threshold and abs(lag_clean) >= 1
    better_than_zero = np.isfinite(clean.get(0, np.nan)) and (abs(value_clean) - abs(clean.loc[0])) > MIN_IMPROVEMENT
    verdict = "تأیید" if (stable and significant and better_than_zero) else "رد"

    return {
        "pair": f"{left}-{right}",
        "lag_all": lag_all,
        "ccf_all": value_all,
        "lag_clean": lag_clean,
        "ccf_clean": value_clean,
        "ccf_zero": float(clean.loc[0]) if 0 in clean.index else np.nan,
        "lag_first_half": lag_first,
        "lag_second_half": lag_second,
        "threshold": threshold,
        "n_eff": n_eff,
        "verdict": verdict,
    }


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    out_dir = common.PROJECT_ROOT / "reports" / "phase-01"
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    lines = [
        "# آزمون H4 — رابطه پیشرو–پیرو",
        "",
        f"دیتاست `{config['dataset_version']}` · بازه In-Sample · تولید {common.utc_now_iso()}",
        "",
        "پیک `CCF` فقط وقتی پذیرفته می‌شود که پس از سه فیلتر `R-03` (ساعات همپوشانی لندن–نیویورک،",
        "حذف کندل‌های با اسپرد بالای صدک ۷۵، و تکرار در دو نیمه مستقل) باقی بماند.",
        "",
    ]
    records = []
    for timeframe in args.timeframes:
        path = paths.curated / f"panel_{timeframe}.parquet"
        if not path.exists():
            continue
        panel = pd.read_parquet(path)
        start, end = config["split"]["in_sample"]
        panel = panel.loc[(panel.index >= pd.Timestamp(start, tz="UTC")) & (panel.index <= pd.Timestamp(end, tz="UTC"))]
        candidates = load_candidates(timeframe, args.top)
        if not candidates:
            continue

        lines += [
            f"## {timeframe}",
            "",
            "| جفت | پیک خام | پیک پس از فیلتر | `CCF(0)` | آستانه ۲/√N | پیک نیمه ۱ | پیک نیمه ۲ | حکم |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for left, right in candidates:
            record = analyse(panel, left, right)
            record["timeframe"] = timeframe
            records.append(record)
            lines.append(
                "| {pair} | {la:+d} ({va:+.3f}) | {lc:+d} ({vc:+.3f}) | {z:+.3f} | {th:.3f} | {l1:+d} | {l2:+d} | {v} |".format(
                    pair=record["pair"],
                    la=record["lag_all"],
                    va=record["ccf_all"],
                    lc=record["lag_clean"],
                    vc=record["ccf_clean"],
                    z=record["ccf_zero"],
                    th=record["threshold"],
                    l1=record["lag_first_half"],
                    l2=record["lag_second_half"],
                    v=record["verdict"],
                )
            )
        lines.append("")

    if records:
        pd.DataFrame(records).to_csv(out_dir / "data" / "h4_leadlag.csv", index=False)
        frame = pd.DataFrame(records)
        print(frame[["pair", "timeframe", "lag_clean", "ccf_clean", "ccf_zero", "verdict"]].to_string(index=False))
    (out_dir / "05-leadlag-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report written: {out_dir / '05-leadlag-report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
