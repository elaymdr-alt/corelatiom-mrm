"""T2.4 - data-quality report for every symbol and timeframe.

Writes ``_meta/qa_report.md`` with a traffic-light status per symbol, so that a
symbol failing the 98% coverage gate is visible before any model touches it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate the QA report")
    parser.add_argument("--timeframes", nargs="*")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


MARKET_TZ = "America/New_York"


def own_session_coverage(frame: pd.DataFrame, master: pd.DatetimeIndex) -> float:
    """Coverage inside the symbol's own trading pattern.

    Sessions are anchored to New York time, not UTC: gold's daily break sits at
    17:00 ET year-round, which is 21:00 UTC in summer and 22:00 UTC in winter.
    A slot counts as "expected" only if the symbol trades it in at least half of
    the weeks, so a structural break is not counted as missing data.
    """
    window = master[(master >= frame.index.min()) & (master <= frame.index.max())]
    if len(window) == 0:
        return np.nan
    local = frame.index.tz_convert(MARKET_TZ)
    iso = local.isocalendar()
    n_weeks = max(1, len(set(zip(iso.year, iso.week))))
    slot_counts = pd.Series(list(zip(local.day_of_week, local.hour))).value_counts()
    expected_slots = set(slot_counts[slot_counts / n_weeks >= 0.5].index)

    window_local = window.tz_convert(MARKET_TZ)
    mask = np.array([(d, h) in expected_slots for d, h in zip(window_local.day_of_week, window_local.hour)])
    expected_index = window[mask]
    if len(expected_index) == 0:
        return np.nan
    return len(frame.index.intersection(expected_index)) / len(expected_index)


def symbol_metrics(frame: pd.DataFrame, master: pd.DatetimeIndex) -> dict:
    window = master[(master >= frame.index.min()) & (master <= frame.index.max())]
    coverage_master = len(frame.index.intersection(window)) / len(window) if len(window) else np.nan
    coverage = own_session_coverage(frame, master)
    gaps = frame.index.to_series().diff().dt.total_seconds()
    step = gaps.mode().iloc[0] if not gaps.dropna().empty else np.nan
    longest_gap = float(gaps.max() / step) if np.isfinite(step) and len(gaps.dropna()) else np.nan
    jumps = int(frame["jump_flag"].sum()) if "jump_flag" in frame else 0
    zero_volume = int(frame["zero_volume_flag"].sum()) if "zero_volume_flag" in frame else 0
    hours = frame.index.hour
    active_hours = sorted(set(hours.tolist()))
    return {
        "rows": int(len(frame)),
        "first": frame.index.min(),
        "last": frame.index.max(),
        "coverage": float(coverage),
        "coverage_master": float(coverage_master),
        "longest_gap_bars": longest_gap,
        "jumps": jumps,
        "jump_ratio": jumps / len(frame) if len(frame) else np.nan,
        "zero_volume": zero_volume,
        "active_hours": len(active_hours),
        "missing_hours": sorted(set(range(24)) - set(active_hours)),
    }


def status_for(metrics: dict, qa: dict) -> str:
    if metrics["coverage"] < qa["drop_below"]:
        return "RED"
    if metrics["coverage"] < qa["min_coverage"] or metrics["jump_ratio"] > qa["max_jump_ratio"]:
        return "AMBER"
    return "GREEN"


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    symbols = config["symbols"] + config.get("analysis_only", [])
    timeframes = args.timeframes or list(config["timeframes"].keys())
    qa = config["qa"]

    lines = [
        "# گزارش کیفیت داده (QA)",
        "",
        f"نسخه دیتاست: `{config['dataset_version']}` — تولید: {common.utc_now_iso()}",
        "",
        "پوشش بر مبنای «تقویم نماد» محاسبه شده است: ساعاتی که نماد به‌طور ساختاری معامله نمی‌شود (مثل توقف روزانه طلا) از مخرج حذف می‌شود.",
        "",
        "| نماد | TF | ردیف | شروع | پایان | پوشش (تقویم نماد) | پوشش (تقویم مشترک) | بلندترین شکاف (کندل) | جهش | حجم صفر | ساعت‌های خالی | وضعیت |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    summary = {}
    for timeframe in timeframes:
        panel_path = paths.curated / f"panel_{timeframe}.parquet"
        master = pd.read_parquet(panel_path).index if panel_path.exists() else None
        for symbol in symbols:
            path = paths.staging / f"{symbol}_{timeframe}_clean.parquet"
            if not path.exists():
                continue
            frame = pd.read_parquet(path)
            master_index = master if master is not None else frame.index
            metrics = symbol_metrics(frame, master_index)
            status = status_for(metrics, qa)
            summary[f"{symbol}_{timeframe}"] = {**metrics, "status": status}
            missing = "—" if timeframe in ("D1", "H4") else (",".join(str(h) for h in metrics["missing_hours"]) or "—")
            lines.append(
                "| {s} | {tf} | {rows} | {first:%Y-%m-%d} | {last:%Y-%m-%d} | {cov:.2%} | {covm:.2%} | {gap:.1f} | {jumps} | {zv} | {mh} | {st} |".format(
                    s=symbol,
                    tf=timeframe,
                    rows=metrics["rows"],
                    first=metrics["first"],
                    last=metrics["last"],
                    cov=metrics["coverage"],
                    covm=metrics["coverage_master"],
                    gap=metrics["longest_gap_bars"],
                    jumps=metrics["jumps"],
                    zv=metrics["zero_volume"],
                    mh=missing,
                    st=status,
                )
            )

    lines += [
        "",
        "## آستانه‌ها",
        "",
        f"- پوشش قبولی: ≥ {qa['min_coverage']:.0%} — حذف نماد زیر {qa['drop_below']:.0%}",
        f"- سقف نسبت جهش علامت‌خورده: {qa['max_jump_ratio']:.2%}",
        "",
        "> `GREEN` = آماده تحلیل، `AMBER` = قابل استفاده با احتیاط، `RED` = خارج از دامنه.",
    ]
    (paths.meta / "qa_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    common.write_json(paths.meta / "qa_summary.json", summary)
    print(f"qa report written: {paths.meta / 'qa_report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
