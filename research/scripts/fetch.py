"""T2.1 - extract bars from the running MetaTrader 5 terminal into ``1-raw``.

The raw layer is append-only: an existing file is never rewritten unless the
caller explicitly passes ``--force``, and every fetch is journalled in
``_meta/fetch_log.jsonl`` with a SHA-256 hash.

Usage:
    python fetch.py --timeframes M15 H1 D1
    python fetch.py --symbols EURUSD GBPUSD --force
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as common  # noqa: E402

RATE_COLUMNS = ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
OFFSET_ROUNDING_SEC = 900  # server offsets are whole quarter-hours
# MetaQuotes demo servers run on EET/EEST: UTC+2 in winter, UTC+3 in summer.
# Treating the epoch as naive local time and converting through the tz database
# keeps summer bars from drifting one hour against UTC.
SERVER_TZ = "Europe/Athens"


def server_epoch_to_utc(epoch_seconds: pd.Series) -> pd.Series:
    naive = pd.to_datetime(epoch_seconds, unit="s")
    localized = naive.dt.tz_localize(SERVER_TZ, ambiguous=True, nonexistent="shift_forward")
    return localized.dt.tz_convert("UTC")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch MT5 bars into the raw data lake")
    parser.add_argument("--symbols", nargs="*", help="override symbol list")
    parser.add_argument("--timeframes", nargs="*", help="override timeframe list")
    parser.add_argument("--start", help="ISO date, default from config")
    parser.add_argument("--end", help="ISO date, default from config")
    parser.add_argument("--force", action="store_true", help="overwrite existing raw files")
    parser.add_argument("--config", default=str(common.CONFIG_PATH))
    return parser.parse_args()


def init_terminal(mt5, terminal_path: str) -> dict:
    if not mt5.initialize(path=terminal_path):
        raise SystemExit(f"mt5.initialize failed: {mt5.last_error()}")
    account = mt5.account_info()
    terminal = mt5.terminal_info()
    if account is None or terminal is None:
        raise SystemExit("terminal is not logged in; open MT5 and sign in first")
    return {
        "account": account.login,
        "server": account.server,
        "company": account.company,
        "currency": account.currency,
        "hedging": bool(account.margin_mode == mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING),
        "build": terminal.build,
        "terminal_path": terminal_path,
    }


def _path_allowed(path: str, forbidden: tuple[str, ...]) -> bool:
    lowered = (path or "").lower()
    return not any(term.lower() in lowered for term in forbidden)


def resolve_symbol(mt5, requested: str, forbidden: tuple[str, ...] = ()) -> str | None:
    """Handle broker suffixes such as ``EURUSD.a`` without hard-coding them.

    The prefix search is restricted to the requested instrument class: an
    unrestricted search for ``DXY`` happily returns ``DXYN`` — a Nasdaq stock
    ("The Dixie Group"), not the dollar index.
    """
    info = mt5.symbol_info(requested)
    if info is not None and _path_allowed(info.path, forbidden):
        return requested
    pattern = requested.upper()
    matches = [
        s.name
        for s in mt5.symbols_get()
        if s.name.upper().startswith(pattern) and _path_allowed(s.path, forbidden)
    ]
    if not matches:
        return None
    matches.sort(key=lambda name: (len(name), name))
    return matches[0]


def detect_server_offset(mt5, symbols: list[str]) -> int:
    """Server clock minus UTC in seconds, rounded to the nearest quarter hour."""
    now = datetime.now(timezone.utc).timestamp()
    samples = []
    for symbol in symbols:
        tick = mt5.symbol_info_tick(symbol)
        if tick is not None and tick.time > 0:
            samples.append(tick.time - now)
    if not samples:
        return 0
    median = sorted(samples)[len(samples) // 2]
    return int(round(median / OFFSET_ROUNDING_SEC) * OFFSET_ROUNDING_SEC)


def fetch_symbol(
    mt5, symbol: str, timeframe_name: str, timeframe_value: int, start: datetime, end: datetime
) -> pd.DataFrame:
    """Fetch in one-year slices.

    ``copy_rates_range`` returns "Invalid params" instead of clipping when the
    requested start predates the broker's history for that timeframe, so the
    range is chunked and empty slices are skipped.
    """
    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(f"symbol_select failed for {symbol}: {mt5.last_error()}")
    frames = []
    cursor = start
    while cursor < end:
        slice_end = min(cursor + timedelta(days=365), end)
        rates = mt5.copy_rates_range(symbol, timeframe_value, cursor, slice_end)
        if rates is not None and len(rates):
            frames.append(pd.DataFrame(rates))
        cursor = slice_end
    if not frames:
        raise RuntimeError(f"no bars for {symbol} {timeframe_name}: {mt5.last_error()}")
    frame = pd.concat(frames, ignore_index=True).drop_duplicates(subset="time")
    frame = frame[[column for column in RATE_COLUMNS if column in frame.columns]].copy()
    frame["time_server"] = frame["time"].astype("int64")
    frame["time_utc"] = server_epoch_to_utc(frame["time_server"]).to_numpy()
    frame = frame.drop(columns=["time"]).set_index("time_utc").sort_index()
    frame["symbol"] = symbol
    return frame


def main() -> int:
    args = parse_args()
    config = common.load_config(args.config)
    paths = common.paths_from(config)
    symbols = args.symbols or config["symbols"] + config.get("analysis_only", [])
    timeframes = args.timeframes or list(config["timeframes"].keys())
    start = pd.Timestamp(args.start or config["range"]["start"], tz="UTC").to_pydatetime()
    end = pd.Timestamp(args.end or config["range"]["end"], tz="UTC").to_pydatetime()

    import MetaTrader5 as mt5

    meta = init_terminal(mt5, config["source"]["terminal_path"])
    print(f"terminal build {meta['build']} | account {meta['account']} | hedging={meta['hedging']}")

    resolved, missing = {}, []
    forbidden = tuple(config["source"].get("forbidden_path_terms", []))
    for symbol in symbols:
        name = resolve_symbol(mt5, symbol, forbidden)
        if name is None:
            missing.append(symbol)
        else:
            resolved[symbol] = name
    if missing:
        print(f"WARNING unresolved symbols: {missing}")

    offset = detect_server_offset(mt5, list(resolved.values()))
    print(f"server offset vs UTC: {offset / 3600:+.2f} h")

    failures = 0
    try:
        for requested, symbol in resolved.items():
            for timeframe_name in timeframes:
                target = paths.raw / requested / f"{timeframe_name}.parquet"
                if target.exists() and not args.force:
                    print(f"skip {requested} {timeframe_name} (exists)")
                    continue
                try:
                    frame = fetch_symbol(
                        mt5, symbol, timeframe_name, config["timeframes"][timeframe_name], start, end
                    )
                except RuntimeError as error:
                    print(f"FAIL {requested} {timeframe_name}: {error}")
                    failures += 1
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                frame.to_parquet(target, compression="snappy")
                common.append_jsonl(
                    paths.meta / "fetch_log.jsonl",
                    {
                        "logged_utc": common.utc_now_iso(),
                        "symbol_requested": requested,
                        "symbol_broker": symbol,
                        "timeframe": timeframe_name,
                        "rows": int(len(frame)),
                        "first_bar_utc": str(frame.index.min()),
                        "last_bar_utc": str(frame.index.max()),
                        "server_offset_sec": offset,
                        "sha256": common.sha256_file(target),
                        "terminal_build": meta["build"],
                        "server": meta["server"],
                    },
                )
                print(f"ok {requested} {timeframe_name}: {len(frame)} bars")
    finally:
        mt5.shutdown()

    print(f"done, failures={failures}, unresolved={missing}")
    return 1 if failures and not resolved else 0


if __name__ == "__main__":
    raise SystemExit(main())
