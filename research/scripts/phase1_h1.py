"""Phase-01 §4 - H1 correlation-stability test (the mandatory gate).

Produces:
    reports/phase-01/01-correlation-atlas.md
    reports/phase-01/02-stability-report.md
    reports/phase-01/data/h1_stability_{TF}.csv

The Test window (config.split.test_locked) is never read: requesting it raises
unless ``--allow-test`` is passed, which also appends to the access log.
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
from corr_engine.correlation import (  # noqa: E402
    ar1_phi,
    effective_n,
    fisher_ci,
    log_returns,
    rolling_pair_corr,
    stability_metrics,
)

BARS_PER_DAY = {"M15": 96, "H1": 24, "H4": 6, "D1": 1}
DOC_PAIRS = [
    ("EURUSD", "GBPUSD"),
    ("EURUSD", "USDCHF"),
    ("AUDUSD", "NZDUSD"),
    ("XAUUSD", "DXY"),
    ("USDJPY", "USDCAD"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="H1 stability test")
    parser.add_argument("--timeframes", nargs="*", default=["D1", "H1", "M15"])
    parser.add_argument("--window", type=int, default=200)
    parser.add_argument("--period", default="in_sample", choices=["in_sample", "validation", "test"])
    parser.add_argument("--allow-test", action="store_true")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def slice_period(panel: pd.DataFrame, config: dict, period: str, allow_test: bool) -> pd.DataFrame:
    start, end = config["split"][period]
    if period == "test" and not allow_test:
        raise SystemExit("refusing to open the locked test window without --allow-test")
    if period == "test":
        common.append_jsonl(
            common.PROJECT_ROOT / "reports" / "test-access-log.jsonl",
            {"accessed_utc": common.utc_now_iso(), "period": period, "rows": int(len(panel))},
        )
    mask = (panel.index >= pd.Timestamp(start, tz="UTC")) & (panel.index <= pd.Timestamp(end, tz="UTC"))
    return panel.loc[mask]


def pair_table(returns: pd.DataFrame, window: int, timeframe: str) -> pd.DataFrame:
    rows = []
    symbols = list(returns.columns)
    for i, left in enumerate(symbols):
        for right in symbols[i + 1 :]:
            rho = rolling_pair_corr(returns[left], returns[right], window).dropna()
            metrics = stability_metrics(rho)
            phi = max(abs(ar1_phi(returns[left])), abs(ar1_phi(returns[right])))
            n_obs = int(min(returns[left].notna().sum(), returns[right].notna().sum()))
            n_eff = effective_n(n_obs, phi)
            low, high = fisher_ci(metrics.mean, n_eff)
            rows.append(
                {
                    "pair": f"{left}-{right}",
                    "timeframe": timeframe,
                    "left": left,
                    "right": right,
                    "window": window,
                    "mean_rho": metrics.mean,
                    "std_rho": metrics.std,
                    "cv": metrics.cv,
                    "range_rho": metrics.rng,
                    "p_weak": metrics.p_weak,
                    "sign_changes": metrics.sign_changes,
                    "n_obs": n_obs,
                    "n_eff": n_eff,
                    "ci_low": low,
                    "ci_high": high,
                }
            )
    return pd.DataFrame(rows)


def window_stability(rho: pd.Series, days: int, timeframe: str) -> dict:
    bars = days * BARS_PER_DAY.get(timeframe, 1)
    rolling_std = rho.rolling(bars, min_periods=max(10, bars // 2)).std()
    valid = rolling_std.dropna()
    if valid.empty:
        return {"share_below": np.nan, "max_std": np.nan, "median_std": np.nan}
    return {
        "share_below": float((valid < 0.15).mean()),
        "max_std": float(valid.max()),
        "median_std": float(valid.median()),
    }


def verdict(row: dict, extra: dict) -> str:
    strong = abs(row["mean_rho"]) >= 0.5
    ci_ok = (row["ci_low"] > 0.5) if row["mean_rho"] > 0 else (row["ci_high"] < -0.5)
    std_ok = row["std_rho"] < 0.15 and extra["share_below"] >= 0.8
    if strong and ci_ok and std_ok:
        return "تأیید"
    if std_ok and strong:
        return "تأیید مشروط"
    return "رد"


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    out_dir = common.PROJECT_ROOT / "reports" / "phase-01"
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "charts").mkdir(parents=True, exist_ok=True)

    atlas_lines = ["# اطلس همبستگی — بازه In-Sample", ""]
    stability_lines = ["# گزارش پایداری همبستگی (H1)", ""]
    all_rows = []

    for timeframe in args.timeframes:
        panel_path = paths.curated / f"panel_{timeframe}.parquet"
        if not panel_path.exists():
            print(f"missing panel {timeframe}")
            continue
        panel = pd.read_parquet(panel_path)
        panel = slice_period(panel, config, args.period, args.allow_test)
        returns = log_returns(panel["close"]).dropna(how="all")

        corr = returns.corr(min_periods=config["correlation"]["min_obs"])
        atlas_lines += [
            f"## {timeframe}",
            "",
            f"بازه: {panel.index.min():%Y-%m-%d} تا {panel.index.max():%Y-%m-%d} — {len(returns):,} کندل",
            "",
            "| | " + " | ".join(corr.columns) + " |",
            "|---|" + "---|" * len(corr.columns),
        ]
        for symbol in corr.index:
            cells = " | ".join("—" if pd.isna(v) else f"{v:+.2f}" for v in corr.loc[symbol])
            atlas_lines.append(f"| **{symbol}** | {cells} |")
        atlas_lines.append("")

        table = pair_table(returns, args.window, timeframe)
        enriched = []
        for record in table.to_dict("records"):
            rho = rolling_pair_corr(returns[record["left"]], returns[record["right"]], args.window).dropna()
            extra = window_stability(rho, 60, timeframe)
            record.update({f"w60_{k}": v for k, v in extra.items()})
            record["verdict"] = verdict(record, extra)
            enriched.append(record)
        frame = pd.DataFrame(enriched).sort_values("mean_rho", key=lambda s: s.abs(), ascending=False)
        frame.to_csv(out_dir / "data" / f"h1_stability_{timeframe}.csv", index=False)
        all_rows.append(frame)

        stability_lines += [
            f"## {timeframe} — پنجره {args.window} کندل",
            "",
            "| جفت | میانگین ρ | انحراف معیار ρ | کران پایین CI95 | سهم پنجره‌های ۶۰روزه با std<۰٫۱۵ | حکم |",
            "|---|---|---|---|---|---|",
        ]
        for record in enriched:
            stability_lines.append(
                "| {pair} | {mean:+.3f} | {std:.3f} | {lo:+.3f} | {share:.0%} | {verdict} |".format(
                    pair=record["pair"],
                    mean=record["mean_rho"],
                    std=record["std_rho"],
                    lo=record["ci_low"],
                    share=record["w60_share_below"],
                    verdict=record["verdict"],
                )
            )
        stability_lines.append("")

    (out_dir / "01-correlation-atlas.md").write_text("\n".join(atlas_lines) + "\n", encoding="utf-8")
    if all_rows:
        combined = pd.concat(all_rows, ignore_index=True)
        combined.to_csv(out_dir / "data" / "h1_stability_all.csv", index=False)
        summary = [
            "",
            "## خلاصه جفت‌های سند مرجع (H1 §4.2)",
            "",
            "| جفت | تایم‌فریم | میانگین ρ | انحراف معیار ρ | CI95 پایین | حکم |",
            "|---|---|---|---|---|---|",
        ]
        documented = {f"{a}-{b}" for a, b in DOC_PAIRS} | {f"{b}-{a}" for a, b in DOC_PAIRS}
        for record in combined[combined["pair"].isin(documented)].to_dict("records"):
            summary.append(
                "| {pair} | {tf} | {mean:+.3f} | {std:.3f} | {lo:+.3f} | {verdict} |".format(
                    pair=record["pair"],
                    tf=record.get("timeframe", ""),
                    mean=record["mean_rho"],
                    std=record["std_rho"],
                    lo=record["ci_low"],
                    verdict=record["verdict"],
                )
            )
        stability_lines += summary
        confirmed = combined[combined["verdict"].isin(["تأیید", "تأیید مشروط"])]
        print(f"pairs tested: {len(combined)} | confirmed: {len(confirmed)}")
        print(confirmed[["pair", "window", "mean_rho", "std_rho", "verdict"]].head(15).to_string(index=False))
    (out_dir / "02-stability-report.md").write_text("\n".join(stability_lines) + "\n", encoding="utf-8")
    print(f"reports written to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
