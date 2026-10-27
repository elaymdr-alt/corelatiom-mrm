"""Shared paths, configuration and IO helpers for the research pipeline.

Every script in ``research/scripts`` imports from here so that the data-lake
layout and the configuration are defined exactly once (Phase-02 §2, §5).
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.json"


@dataclass(frozen=True)
class Paths:
    root: Path
    raw: Path
    staging: Path
    curated: Path
    features: Path
    meta: Path

    def ensure(self) -> "Paths":
        for path in (self.raw, self.staging, self.curated, self.features, self.meta):
            path.mkdir(parents=True, exist_ok=True)
        return self


def load_config(path: Path | str = CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def paths_from(config: dict) -> Paths:
    data_root = PROJECT_ROOT / config["data_root"]
    return Paths(
        root=data_root,
        raw=data_root / "1-raw",
        staging=data_root / "2-staging",
        curated=data_root / "3-curated",
        features=data_root / "4-features",
        meta=data_root / "_meta",
    ).ensure()


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_jsonl(path: Path, record: dict) -> None:
    """Append-only log; never rewrites existing lines (Phase-02 §2)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
        handle.write("\n")
    os.replace(tmp, path)


def read_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
