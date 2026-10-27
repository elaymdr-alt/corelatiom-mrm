"""Phase-01 §6 - H3 mean-reversion test on the pairs that passed H1.

Implements Engle-Granger (correct critical values via statsmodels.coint), AR(1)
half-life, DFA-Hurst against a permutation envelope (R-04), and the mandatory
time-trend test over four sub-periods (R-01). Costs come from historical spreads,
and the p-values are corrected for multiple testing with Benjamini-Hochberg (R-06).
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
from corr_engine.validation import ValidationUtils  # noqa: E402

HL_MIN, HL_MAX = 5.0, 100.0
MIN_EDGE_COST_RATIO = 2.0
FDR_LEVEL = 0.05
# DFA on fewer than ~5k points cannot resolve the crossover from persistent to
# stationary behaviour: an AR(0.9) series with N=1400 scores H ~ 1.0. Below this
# sample size Hurst is reported as a diagnostic only, never as a veto.
HURST_MIN_SAMPLE = 5000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="H3 cointegration and mean-reversion test")
    parser.add_argument("--timeframes", nargs="*", default=["D1", "H1", "M15"])
    parser.add_argument("--top", type=int, default=6, help="pairs per timeframe, ranked by |rho|")
    parser.add_argument("--boot", type=int, default=1000)
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def build_cost_table(paths, symbols: list[str], point_map: dict) -> dict:
    """Round-trip cost per symbol in basis points, taken from historical spreads.

    Intraday spreads (M15) are used first: daily bars often carry ``spread = 0``.
    """
    table: dict[str, float] = {}
    for timeframe in ("M15", "H1", "D1"):
        path = paths.curated / f"panel_{timeframe}.parquet"
        if not path.exists():
            continue
        panel = pd.read_parquet(path)
        for symbol in symbols:
            if symbol in table:
                continue
            spread = panel[("spread", symbol)].dropna()
            close = panel[("close", symbol)].dropna()
            point = point_map.get(symbol, {}).get("point", 0.0)
            if spread.empty or close.empty or point <= 0 or spread.median() <= 0:
                continue
            table[symbol] = 2.0 * float(spread.median()) * point / float(close.median()) * 1e4
    return table


def load_candidates(timeframe: str, top: int) -> list[tuple[str, str]]:
    source = common.PROJECT_ROOT / "reports" / "phase-01" / "data" / "h1_stability_all.csv"
    if not source.exists():
        raise SystemExit("run phase1_h1.py first: h1_stability_all.csv is missing")
    frame = pd.read_csv(source)
    subset = frame[(frame["timeframe"] == timeframe) & (frame["verdict"] != "رد")]
    subset = subset.reindex(subset["mean_rho"].abs().sort_values(ascending=False).index)
    return [(row.left, row.right) for row in subset.head(top).itertuples()]


def benjamini_hochberg(pvalues: list[float]) -> np.ndarray:
    """FDR control across all pair x timeframe tests (R-06)."""
    values = np.asarray(pvalues, dtype=float)
    count = values.size
    order = np.argsort(values)
    ranked = values[order]
    scaled = ranked * count / np.arange(1, count + 1)
    monotone = np.minimum.accumulate(scaled[::-1])[::-1]
    result = np.empty(count)
    result[order] = np.clip(monotone, 0.0, 1.0)
    return result


def spread_cost_bps(left: str, right: str, cost_table: dict) -> float:
    """Round-trip cost of both legs, in basis points of price."""
    return float(cost_table.get(left, np.nan) + cost_table.get(right, np.nan))


def analyse_pair(frame: pd.DataFrame, left: str, right: str, cost_table: dict, n_boot: int) -> dict:
    data = frame[[("close", left), ("close", right)]].dropna()
    data.columns = [left, right]
    log_a, log_b = np.log(data[left]), np.log(data[right])
    beta = float(np.polyfit(log_b, log_a, 1)[0])
    residual = log_a - beta * log_b

    eg = ValidationUtils.engle_granger(log_a, log_b)
    half_life = ValidationUtils.half_life(residual)
    hurst = ValidationUtils.dfa_hurst(residual, n_boot=n_boot)
    cost = spread_cost_bps(left, right, cost_table)
    residual_bps = float(residual.std(ddof=1) * 1e4)

    return {
        "pair": f"{left}-{right}",
        "n_obs": int(len(data)),
        "beta": beta,
        "adf_p": eg["pvalue"],
        "half_life": half_life,
        "hurst": hurst["h"],
        "hurst_null_low": hurst["null_low"],
        "hurst_null_high": hurst["null_high"],
        "residual_bps": residual_bps,
        "cost_bps": cost,
        "edge_cost_ratio": residual_bps / cost if cost > 0 else np.nan,
    }


def sub_periods(frame: pd.DataFrame, left: str, right: str, cost_table: dict) -> list[dict]:
    """R-01: the phenomenon must still exist in the most recent quarter."""
    data = frame[[("close", left), ("close", right)]].dropna()
    data.columns = [left, right]
    chunks = np.array_split(np.arange(len(data)), 4)
    rows = []
    for index, chunk in enumerate(chunks, start=1):
        block = data.iloc[chunk]
        log_a, log_b = np.log(block[left]), np.log(block[right])
        beta = float(np.polyfit(log_b, log_a, 1)[0])
        residual = log_a - beta * log_b
        eg = ValidationUtils.engle_granger(log_a, log_b)
        half_life = ValidationUtils.half_life(residual)
        cost = spread_cost_bps(left, right, cost_table)
        residual_bps = float(residual.std(ddof=1) * 1e4)
        rows.append(
            {
                "part": index,
                "start": block.index.min(),
                "end": block.index.max(),
                "adf_p": eg["pvalue"],
                "half_life": half_life,
                "residual_bps": residual_bps,
                "cost_bps": cost,
                "edge_cost_ratio": residual_bps / cost if cost > 0 else np.nan,
            }
        )
    return rows


def verdict(record: dict, parts: list[dict]) -> str:
    adf_ok = record["q_value"] < FDR_LEVEL
    hl_ok = HL_MIN < record["half_life"] < HL_MAX
    hurst_applicable = record["n_obs"] >= HURST_MIN_SAMPLE
    # Anti-persistence is what M3 needs: H below 0.45 *and* below the shuffled
    # envelope, otherwise the apparent reversion is indistinguishable from noise.
    hurst_ok = (not hurst_applicable) or (
        np.isfinite(record["hurst_null_low"])
        and record["hurst"] < 0.45
        and record["hurst"] < record["hurst_null_low"]
    )
    recent = parts[-1]["edge_cost_ratio"]
    trend_ok = np.isfinite(recent) and recent >= MIN_EDGE_COST_RATIO
    if adf_ok and hl_ok and hurst_ok and trend_ok:
        return "تأیید"
    if adf_ok and hl_ok and trend_ok:
        return "تأیید مشروط"
    return "رد"


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    symbols_meta = common.read_json(paths.meta / "symbols.json") if (paths.meta / "symbols.json").exists() else {}
    out_dir = common.PROJECT_ROOT / "reports" / "phase-01"
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    cost_table = build_cost_table(paths, config["symbols"], symbols_meta)
    blocks, all_records, all_parts = [], [], []

    for timeframe in args.timeframes:
        panel_path = paths.curated / f"panel_{timeframe}.parquet"
        if not panel_path.exists():
            continue
        panel = pd.read_parquet(panel_path)
        start, end = config["split"]["in_sample"]
        panel = panel.loc[(panel.index >= pd.Timestamp(start, tz="UTC")) & (panel.index <= pd.Timestamp(end, tz="UTC"))]
        candidates = load_candidates(timeframe, args.top)
        if not candidates:
            continue
        records = []
        for left, right in candidates:
            record = analyse_pair(panel, left, right, cost_table, args.boot)
            parts = sub_periods(panel, left, right, cost_table)
            record["timeframe"] = timeframe
            record["recent_ratio"] = parts[-1]["edge_cost_ratio"]
            records.append(record)
            all_records.append(record)
            for part in parts:
                all_parts.append({"pair": record["pair"], "timeframe": timeframe, **part})
        blocks.append(
            {
                "timeframe": timeframe,
                "first": panel.index.min(),
                "last": panel.index.max(),
                "rows": len(panel),
                "records": records,
            }
        )

    q_values = benjamini_hochberg([record["adf_p"] for record in all_records]) if all_records else []
    for record, q_value in zip(all_records, q_values):
        record["q_value"] = float(q_value)
    parts_by_key = {}
    for part in all_parts:
        parts_by_key.setdefault((part["pair"], part["timeframe"]), []).append(part)
    for record in all_records:
        record["verdict"] = verdict(record, parts_by_key[(record["pair"], record["timeframe"])])

    lines = [
        "# آزمون H3 — هم‌انباشتگی و بازگشت به میانگین",
        "",
        f"دیتاست `{config['dataset_version']}` · بازه In-Sample · تولید {common.utc_now_iso()}",
        "",
        "معیار پذیرش: `q(BH) < 0.05` **و** `5 < HL < 100` کندل **و** نسبت دامنه باقیمانده به هزینه در **زیربازه آخر** ≥ ۲ (الزام `R-01`).",
        "",
        "> **تصحیح چندگانه:** `q` مقدار `p` پس از تصحیح Benjamini–Hochberg روی همه ترکیب‌های جفت×تایم‌فریم است (`R-06`).",
        "> با ۱۸ آزمون، یک `p = 0.046` تنها به معنی «یک نتیجه در مرز شانس» است، نه کشف.",
        "",
        "> **قید روش‌شناختی Hurst:** نمای `DFA` روی نمونه‌های کمتر از ۵٬۰۰۰ کندل قابل اتکا نیست؛",
        "> یک سری `AR(0.9)` با ۱٬۴۰۰ نقطه `H ≈ 1.0` می‌گیرد. در `D1` مقدار Hurst فقط **تشخیصی** است",
        "> و وتو نمی‌کند؛ در `H1` و `M15` به‌عنوان شرط پذیرش اعمال می‌شود.",
        "",
    ]

    for block in blocks:
        lines += [
            f"## {block['timeframe']}",
            "",
            f"بازه: {block['first']:%Y-%m-%d} تا {block['last']:%Y-%m-%d} — {block['rows']:,} کندل",
            "",
            "| جفت | β | p(ADF) | q(BH) | نیمه‌عمر | Hurst [پاکت] | دامنه (bp) | هزینه (bp) | نسبت | حکم |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for record in block["records"]:
            lines.append(
                "| {pair} | {beta:.3f} | {p:.4f} | {q:.4f} | {hl:.1f} | {h:.3f} [{lo:.2f}, {hi:.2f}] | {rb:.1f} | {c:.2f} | {r:.2f} | {v} |".format(
                    pair=record["pair"],
                    beta=record["beta"],
                    p=record["adf_p"],
                    q=record["q_value"],
                    hl=record["half_life"],
                    h=record["hurst"],
                    lo=record["hurst_null_low"],
                    hi=record["hurst_null_high"],
                    rb=record["residual_bps"],
                    c=record["cost_bps"],
                    r=record["recent_ratio"],
                    v=record["verdict"],
                )
            )
        lines.append("")

    if all_records:
        pd.DataFrame(all_records).to_csv(out_dir / "data" / "h3_cointegration.csv", index=False)
        pd.DataFrame(all_parts).to_csv(out_dir / "data" / "h3_subperiods.csv", index=False)
        trend = ["## آزمون روند زمانی (R-01)", "", "| جفت | TF | زیربازه | p(ADF) | نیمه‌عمر | نسبت دامنه/هزینه |", "|---|---|---|---|---|---|"]
        for row in all_parts:
            trend.append(
                "| {pair} | {tf} | {part} | {p:.3f} | {hl:.1f} | {r:.2f} |".format(
                    pair=row["pair"], tf=row["timeframe"], part=row["part"], p=row["adf_p"], hl=row["half_life"], r=row["edge_cost_ratio"]
                )
            )
        lines += trend + [""]

    (out_dir / "03-cointegration-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    frame = pd.DataFrame(all_records)
    if not frame.empty:
        print(frame[["pair", "timeframe", "adf_p", "q_value", "half_life", "hurst", "verdict"]].to_string(index=False))
    print(f"report written: {out_dir / '03-cointegration-report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
