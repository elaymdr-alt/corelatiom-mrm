"""Phase-06 parity harness: Python reference versus the MQL5 port.

    python research/scripts/phase6_parity.py --generate   # write fixtures
    python research/scripts/phase6_parity.py --compare    # diff the results

Fixtures are written to the terminal's *common* Files folder so the EA can read
them from the tester sandbox with FILE_COMMON.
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
from corr_engine.risk import (  # noqa: E402
    Intent,
    Position,
    RiskParams,
    SymbolSpec,
    size_position,
)

SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "EURJPY", "XAUUSD"]
SPECS = {
    "EURUSD": SymbolSpec("EURUSD", "EUR", "USD", 100_000, 0.01, 100, 0.01, 1e-5),
    "GBPUSD": SymbolSpec("GBPUSD", "GBP", "USD", 100_000, 0.01, 100, 0.01, 1e-5),
    "USDJPY": SymbolSpec("USDJPY", "USD", "JPY", 100_000, 0.01, 100, 0.01, 1e-3),
    "EURJPY": SymbolSpec("EURJPY", "EUR", "JPY", 100_000, 0.01, 100, 0.01, 1e-3),
    "XAUUSD": SymbolSpec("XAUUSD", "XAU", "USD", 100, 0.01, 50, 0.01, 0.01),
}
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "XAU"]
MAX_POSITIONS = 4
TOLERANCE = 1e-6


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Python/MQL5 parity harness")
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--scenarios", type=int, default=200)
    parser.add_argument("--seed", type=int, default=20261027)
    return parser.parse_args()


def common_files() -> Path:
    """<data folder>/Common/Files, where the tester can also reach it."""
    base = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"
    base.mkdir(parents=True, exist_ok=True)
    return base


def make_prices(rng: np.random.Generator) -> dict[str, float]:
    return {
        "EURUSD": round(float(rng.uniform(1.02, 1.18)), 5),
        "GBPUSD": round(float(rng.uniform(1.20, 1.35)), 5),
        "USDJPY": round(float(rng.uniform(140.0, 160.0)), 3),
        "EURJPY": round(float(rng.uniform(155.0, 180.0)), 3),
        "XAUUSD": round(float(rng.uniform(1800.0, 2400.0)), 2),
    }


def make_rates(prices: dict[str, float]) -> dict[str, float]:
    return {
        "USD": 1.0,
        "EUR": prices["EURUSD"],
        "GBP": prices["GBPUSD"],
        "JPY": 1.0 / prices["USDJPY"],
        "XAU": 1.0,
    }


def random_intent(rng: np.random.Generator, prices: dict[str, float]) -> tuple[Intent, int]:
    symbol = str(rng.choice(SYMBOLS))
    price = prices[symbol]
    direction = int(rng.choice([-1, 1]))
    stop_distance = price * float(rng.uniform(0.001, 0.03))
    return Intent(symbol, direction, price, price - direction * stop_distance), int(rng.integers(0, 3))


def forced_book(rng: np.random.Generator, prices: dict[str, float], equity: float, rates: dict) -> list[Position]:
    """A book pushed close to the caps.

    Books built *through* the sizer rarely reach a cap, so the parity test would
    never exercise the rejection branches. These books are constructed directly
    so cluster, currency and heat limits all bind somewhere in the fixture set.
    """
    book: list[Position] = []
    style = int(rng.integers(0, 3))
    for _ in range(int(rng.integers(1, 4))):
        symbol = str(rng.choice(SYMBOLS))
        spec = SPECS[symbol]
        price = prices[symbol]
        direction = int(rng.choice([-1, 1]))
        stop_distance = price * float(rng.uniform(0.004, 0.02))
        if style == 0:      # push the cluster cap
            target_risk = equity * float(rng.uniform(0.004, 0.009))
            lots = target_risk / (stop_distance * spec.value_per_unit(rates[spec.quote]))
        elif style == 1:    # push the currency cap
            target_notional = equity * float(rng.uniform(0.5, 1.1))
            lots = target_notional / (spec.contract_size * rates[spec.base])
        else:               # push portfolio heat
            target_risk = equity * float(rng.uniform(0.005, 0.01))
            lots = target_risk / (stop_distance * spec.value_per_unit(rates[spec.quote]))
        lots = round(lots, 2)
        if lots < spec.volume_min:
            lots = spec.volume_min
        book.append(Position(symbol, direction, lots, price, price - direction * stop_distance, int(rng.integers(0, 3))))
    return book


def build_fixtures(scenarios: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    params = RiskParams()
    rows = []

    for scenario in range(scenarios):
        prices = make_prices(rng)
        rates = make_rates(prices)
        equity = round(float(rng.uniform(2_000, 120_000)), 2)
        free_margin = round(equity * float(rng.uniform(0.4, 1.0)), 2)
        leverage = float(rng.choice([100, 200, 500]))

        if scenario % 5 < 2:
            book = forced_book(rng, prices, equity, rates)
        else:
            book = []
            for _ in range(int(rng.integers(0, MAX_POSITIONS))):
                seed_intent, seed_cluster = random_intent(rng, prices)
                seeded = size_position(
                    seed_intent, SPECS[seed_intent.symbol], SPECS, book, equity, prices, rates, seed_cluster, params, free_margin
                )
                if seeded.lots > 0:
                    book.append(
                        Position(seed_intent.symbol, seed_intent.direction, seeded.lots, seed_intent.entry, seed_intent.stop, seed_cluster)
                    )
        book = book[:MAX_POSITIONS]

        intent, cluster = random_intent(rng, prices)
        expected = size_position(intent, SPECS[intent.symbol], SPECS, book, equity, prices, rates, cluster, params, free_margin, leverage)

        row = {
            "scenario": scenario,
            "symbol": intent.symbol,
            "dir": intent.direction,
            "entry": f"{intent.entry:.10f}",
            "stop": f"{intent.stop:.10f}",
            "equity": f"{equity:.10f}",
            "cluster": cluster,
            "free_margin": f"{free_margin:.10f}",
            "leverage": f"{leverage:.0f}",
            "npos": len(book),
            "expected_lots": f"{expected.lots:.10f}",
            "expected_reject": expected.reject_reason or "",
        }
        for symbol in SYMBOLS:
            row[f"p_{symbol}"] = f"{prices[symbol]:.10f}"
        for currency in CURRENCIES:
            row[f"r_{currency}"] = f"{rates[currency]:.12f}"
        for index in range(MAX_POSITIONS):
            if index < len(book):
                position = book[index]
                row[f"s{index}"] = position.symbol
                row[f"d{index}"] = position.direction
                row[f"l{index}"] = f"{position.lots:.10f}"
                row[f"e{index}"] = f"{position.entry:.10f}"
                row[f"x{index}"] = f"{position.stop:.10f}"
                row[f"c{index}"] = position.cluster
            else:
                row[f"s{index}"] = ""
                row[f"d{index}"] = 0
                row[f"l{index}"] = "0"
                row[f"e{index}"] = "0"
                row[f"x{index}"] = "0"
                row[f"c{index}"] = 0
        rows.append(row)

    columns = ["scenario", "symbol", "dir", "entry", "stop", "equity", "cluster", "free_margin", "leverage", "npos"]
    columns += [f"p_{symbol}" for symbol in SYMBOLS]
    columns += [f"r_{currency}" for currency in CURRENCIES]
    for index in range(MAX_POSITIONS):
        columns += [f"s{index}", f"d{index}", f"l{index}", f"e{index}", f"x{index}", f"c{index}"]
    columns += ["expected_lots", "expected_reject"]
    return pd.DataFrame(rows)[columns]


def build_gov_fixtures(scenarios: int, seed: int) -> pd.DataFrame:
    """Governor inputs and expected outputs (phase-05 §4)."""
    from corr_engine.risk import check_governor

    rng = np.random.default_rng(seed + 1)
    rows = []
    for scenario in range(scenarios):
        peak = float(rng.uniform(50_000, 150_000))
        # bias the sample towards the thresholds so every branch is exercised
        day_start = peak * float(rng.uniform(0.90, 1.02))
        week_peak = peak * float(rng.uniform(0.92, 1.01))
        equity = peak * float(rng.uniform(0.82, 1.01))
        state = check_governor(equity, day_start, week_peak, peak)
        rows.append(
            {
                "scenario": scenario,
                "equity": f"{equity:.10f}",
                "day_start": f"{day_start:.10f}",
                "week_peak": f"{week_peak:.10f}",
                "peak": f"{peak:.10f}",
                "expected_state": state.state,
                "exp_dd_daily": f"{state.drawdown_daily:.10f}",
                "exp_dd_weekly": f"{state.drawdown_weekly:.10f}",
                "exp_dd_total": f"{state.drawdown_total:.10f}",
            }
        )
    return pd.DataFrame(rows)


def build_ks_fixtures(scenarios: int, seed: int) -> pd.DataFrame:
    """Kill-switch snapshots and expected trigger lists (phase-05 §5.1)."""
    from corr_engine.risk import kill_switch_reasons

    rng = np.random.default_rng(seed + 2)
    rows = []
    for scenario in range(scenarios):
        state = {
            "total_dd_pct": float(rng.choice([0.0, 5.0, 14.99, 15.0, 20.0])),
            "consecutive_errors": int(rng.choice([0, 4, 5, 9])),
            "missing_bars": int(rng.choice([0, 10, 11, 50])),
            "exposure_breach_bars": int(rng.choice([0, 4, 5, 12])),
            "manual_flag": bool(rng.integers(0, 2)),
            "margin_level_pct": float(rng.choice([150.0, 199.9, 200.0, 900.0])),
            "spread_multiple": float(rng.choice([1.0, 2.99, 3.0, 5.0])),
        }
        reasons = kill_switch_reasons(state)
        row = {"scenario": scenario}
        row.update({key: (int(value) if isinstance(value, bool) else value) for key, value in state.items()})
        row["expected_reasons"] = "|".join(reasons)
        rows.append(row)
    return pd.DataFrame(rows)


CORR_SCENARIOS = 10
CORR_BARS = 80
CORR_SYMS = 5
CLUSTER_SCENARIOS = 50


def build_corr_fixtures(scenarios: int, seed: int) -> pd.DataFrame:
    """Returns panels for the EWMA matrix parity check."""
    rng = np.random.default_rng(seed + 3)
    rows = []
    for scenario in range(scenarios):
        lam = float(rng.choice([0.94, 0.97, 0.99]))
        returns = rng.normal(0.0, 0.001, size=(CORR_BARS, CORR_SYMS))
        row = {"scenario": scenario, "lam": f"{lam:.10f}", "n_bars": CORR_BARS, "n_syms": CORR_SYMS}
        for index, value in enumerate(returns.ravel()):
            row[f"r{index}"] = f"{value:.12f}"
        rows.append(row)
    return pd.DataFrame(rows)


def build_cluster_fixtures(scenarios: int, seed: int) -> pd.DataFrame:
    """Correlation matrices for the union-find clustering parity check."""
    rng = np.random.default_rng(seed + 4)
    rows = []
    for scenario in range(scenarios):
        # a shared factor makes the matrix realistically block-structured
        factor = rng.normal(size=(120, 1))
        loadings = rng.uniform(0.0, 1.0, size=(1, CORR_SYMS))
        returns = factor @ loadings + rng.normal(scale=0.7, size=(120, CORR_SYMS))
        corr = np.corrcoef(returns.T)
        threshold = float(rng.choice([0.3, 0.5, 0.6, 0.8]))
        row = {"scenario": scenario, "threshold": f"{threshold:.10f}"}
        for index, value in enumerate(corr.ravel()):
            row[f"m{index}"] = f"{value:.12f}"
        rows.append(row)
    return pd.DataFrame(rows)


def compare_correlation(fixtures_dir: Path) -> tuple[int, float]:
    from corr_engine.correlation import ewma_corr_matrix

    source = common_files() / "corr_results.csv"
    if not source.exists():
        print("correlation results missing — run the EA once")
        return 1, 1.0
    results = pd.read_csv(source)
    fixtures = pd.read_csv(fixtures_dir / "corr_fixtures.csv")
    worst = 0.0
    mismatches = 0
    for row in fixtures.itertuples():
        lam = float(row.lam)
        values = np.array([getattr(row, f"r{i}") for i in range(CORR_BARS * CORR_SYMS)]).reshape(CORR_BARS, CORR_SYMS)
        expected = ewma_corr_matrix(pd.DataFrame(values), lam).to_numpy().ravel()
        actual = results[results["scenario"] == row.scenario]
        if actual.empty:
            mismatches += 1
            continue
        got = np.array([actual.iloc[0][f"c{i}"] for i in range(CORR_SYMS * CORR_SYMS)])
        diff = float(np.abs(expected - got).max())
        worst = max(worst, diff)
        if diff > TOLERANCE:
            mismatches += 1
    print(f"correlation: {len(fixtures)} panels | matrix mismatches {mismatches} | max diff {worst:.3e}")
    return mismatches, worst


def compare_cluster(fixtures_dir: Path) -> int:
    from corr_engine.clustering import ClusterEngine

    source = common_files() / "cluster_results.csv"
    if not source.exists():
        print("clustering results missing — run the EA once")
        return 1
    results = pd.read_csv(source)
    fixtures = pd.read_csv(fixtures_dir / "cluster_fixtures.csv")
    names = [f"S{i}" for i in range(CORR_SYMS)]
    mismatches = 0
    for row in fixtures.itertuples():
        matrix = np.array([getattr(row, f"m{i}") for i in range(CORR_SYMS * CORR_SYMS)]).reshape(CORR_SYMS, CORR_SYMS)
        expected = ClusterEngine.union_find_labels(
            pd.DataFrame(matrix, index=names, columns=names), float(row.threshold)
        ).to_numpy()
        actual = results[results["scenario"] == row.scenario]
        if actual.empty:
            mismatches += 1
            continue
        got = np.array([actual.iloc[0][f"l{i}"] for i in range(CORR_SYMS)])
        if not np.array_equal(expected, got):
            mismatches += 1
    print(f"clustering: {len(fixtures)} matrices | label mismatches {mismatches}")
    return mismatches


def generate(scenarios: int, seed: int) -> None:
    frame = build_fixtures(scenarios, seed)
    target = common_files() / "parity_fixtures.csv"
    frame.to_csv(target, index=False, encoding="ascii")
    local = common.PROJECT_ROOT / "reports" / "phase-06" / "data"
    local.mkdir(parents=True, exist_ok=True)
    frame.to_csv(local / "parity_fixtures.csv", index=False, encoding="ascii")

    gov = build_gov_fixtures(scenarios, seed)
    gov.to_csv(common_files() / "gov_fixtures.csv", index=False, encoding="ascii")
    gov.to_csv(local / "gov_fixtures.csv", index=False, encoding="ascii")

    ks = build_ks_fixtures(scenarios, seed)
    ks.to_csv(common_files() / "ks_fixtures.csv", index=False, encoding="ascii")
    ks.to_csv(local / "ks_fixtures.csv", index=False, encoding="ascii")

    corr = build_corr_fixtures(CORR_SCENARIOS, seed)
    corr.to_csv(common_files() / "corr_fixtures.csv", index=False, encoding="ascii")
    corr.to_csv(local / "corr_fixtures.csv", index=False, encoding="ascii")

    cluster = build_cluster_fixtures(CLUSTER_SCENARIOS, seed)
    cluster.to_csv(common_files() / "cluster_fixtures.csv", index=False, encoding="ascii")
    cluster.to_csv(local / "cluster_fixtures.csv", index=False, encoding="ascii")

    print(
        f"fixtures: {len(frame)} sizing · {len(gov)} governor · {len(ks)} kill-switch · "
        f"{len(corr)} corr · {len(cluster)} cluster -> {target.parent}"
    )


def compare_governor(fixtures_dir: Path) -> tuple[int, int]:
    source = common_files() / "gov_results.csv"
    if not source.exists():
        print("governor results missing — run the EA once")
        return 1, 1
    results = pd.read_csv(source)
    fixtures = pd.read_csv(fixtures_dir / "gov_fixtures.csv")
    merged = fixtures.merge(results, on="scenario")
    state_mismatch = int((merged["expected_state"] != merged["state_mq"]).sum())
    worst = 0.0
    for column, expected in (("dd_daily", "exp_dd_daily"), ("dd_weekly", "exp_dd_weekly"), ("dd_total", "exp_dd_total")):
        diff = (merged[expected] - merged[f"{column}_mq"]).abs().max()
        worst = max(worst, float(diff))
    print(f"governor: {len(merged)} scenarios | state mismatches {state_mismatch} | max dd diff {worst:.3e}")
    return state_mismatch, int(worst > TOLERANCE)


def compare_killswitch(fixtures_dir: Path) -> tuple[int, int]:
    source = common_files() / "ks_results.csv"
    if not source.exists():
        print("kill-switch results missing — run the EA once")
        return 1, 1
    results = pd.read_csv(source)
    fixtures = pd.read_csv(fixtures_dir / "ks_fixtures.csv")
    merged = fixtures.merge(results, on="scenario")
    expected = merged["expected_reasons"].fillna("")
    actual = merged["reasons_mq"].fillna("")
    mismatch = int((expected != actual).sum())
    print(f"kill-switch: {len(merged)} scenarios | reason mismatches {mismatch}")
    if mismatch:
        bad = merged[expected != actual].head(3)
        print(bad[["scenario", "expected_reasons", "reasons_mq"]].to_string(index=False))
    return mismatch, 0


def staleness_warnings() -> list[str]:
    """A results file older than its fixtures means the EA never re-ran."""
    pairs = [
        ("parity_results.csv", "parity_fixtures.csv"),
        ("gov_results.csv", "gov_fixtures.csv"),
        ("ks_results.csv", "ks_fixtures.csv"),
        ("corr_results.csv", "corr_fixtures.csv"),
        ("cluster_results.csv", "cluster_fixtures.csv"),
    ]
    warnings = []
    for result_name, fixture_name in pairs:
        result = common_files() / result_name
        fixture = common_files() / fixture_name
        if result.exists() and fixture.exists() and result.stat().st_mtime < fixture.stat().st_mtime:
            warnings.append(f"{result_name} is older than {fixture_name} — stale result, re-run the EA")
    return warnings


def compare() -> int:
    source = common_files() / "parity_results.csv"
    if not source.exists():
        print(f"missing results file: {source}")
        print("run the EA once: terminal64.exe /config:<tester.ini>")
        return 1
    results = pd.read_csv(source).rename(columns={"lots": "lots_mq", "reject": "reject_mq"})
    fixtures = pd.read_csv(common.PROJECT_ROOT / "reports" / "phase-06" / "data" / "parity_fixtures.csv")

    stale = staleness_warnings()
    if stale:
        print("WARNING: stale results detected")
        for line in stale:
            print("  " + line)

    merged = fixtures.merge(results, on="scenario")
    merged["diff"] = (merged["expected_lots"] - merged["lots_mq"]).abs()
    worst = merged.sort_values("diff", ascending=False).head(5)

    mismatched_reject = merged[
        merged["expected_reject"].fillna("") != merged["reject_mq"].fillna("")
    ]
    violations = merged[merged["diff"] > TOLERANCE]

    print(f"compared {len(merged)} scenarios")
    print(f"max |lots diff|: {merged['diff'].max():.3e}")
    print(f"lots mismatches (> {TOLERANCE}): {len(violations)}")
    print(f"reject-reason mismatches: {len(mismatched_reject)}")
    if not violations.empty:
        print(worst[["scenario", "symbol", "expected_lots", "lots_mq", "diff"]].to_string(index=False))
    if not mismatched_reject.empty:
        print(mismatched_reject[["scenario", "symbol", "expected_reject", "reject_mq"]].head().to_string(index=False))

    fixtures_dir = common.PROJECT_ROOT / "reports" / "phase-06" / "data"
    gov_state, gov_dd = compare_governor(fixtures_dir)
    ks_reason, _ = compare_killswitch(fixtures_dir)
    corr_mismatch, _ = compare_correlation(fixtures_dir)
    cluster_mismatch = compare_cluster(fixtures_dir)

    ok = (
        not stale
        and violations.empty
        and mismatched_reject.empty
        and gov_state == 0
        and gov_dd == 0
        and ks_reason == 0
        and corr_mismatch == 0
        and cluster_mismatch == 0
    )
    print("\nRESULT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main() -> int:
    args = parse_args()
    if args.generate:
        generate(args.scenarios, args.seed)
    if args.compare:
        return compare()
    if not args.generate:
        print("nothing to do: pass --generate or --compare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
