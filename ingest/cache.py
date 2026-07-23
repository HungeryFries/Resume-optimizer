"""Cache parsed resume results to skip unchanged files on re-ingest."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

_DIR = os.path.dirname(os.path.dirname(__file__))
DEFAULT_CACHE_PATH = os.path.join(_DIR, "data", ".ingest_cache.json")


def _file_fingerprint(path: str) -> str:
    stat = os.stat(path)
    return f"{os.path.abspath(path)}|{stat.st_mtime_ns}|{stat.st_size}"


def load_cache(path: str | None = None) -> dict:
    cache_path = path or DEFAULT_CACHE_PATH
    if not os.path.exists(cache_path):
        return {}
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def save_cache(cache: dict, path: str | None = None) -> None:
    cache_path = path or DEFAULT_CACHE_PATH
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
        f.write("\n")


def get_cached(path: str, cache: dict | None = None) -> dict | None:
    cache = cache if cache is not None else load_cache()
    return cache.get(_file_fingerprint(path))


def store_cached(path: str, data: dict, cache: dict | None = None) -> None:
    cache = cache if cache is not None else load_cache()
    cache[_file_fingerprint(path)] = {
        "parsed_at": datetime.now(timezone.utc).isoformat(),
        "source": os.path.basename(path),
        "data": data,
    }
    save_cache(cache)
