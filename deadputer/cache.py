"""Tiny on-disk JSON cache for year listings (not audio)."""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, List, Optional

from .archive import ArchiveClient, Recording


def default_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "deadputer"


class JsonCache:
    def __init__(self, root: Optional[Path] = None, ttl: float = 7 * 86400):
        self.root = Path(root) if root else default_dir()
        self.ttl = ttl

    def _path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str, allow_stale: bool = False) -> Optional[Any]:
        p = self._path(key)
        try:
            if not allow_stale and time.time() - p.stat().st_mtime > self.ttl:
                return None
            return json.loads(p.read_text())
        except (OSError, ValueError):
            return None

    def set(self, key: str, value: Any) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            self._path(key).write_text(json.dumps(value))
        except OSError:
            pass  # cache is best-effort


def load_year(client: ArchiveClient, cache: JsonCache, year: int) -> List[Recording]:
    key = f"year-{year}"
    hit = cache.get(key)
    if hit is not None:
        return [Recording(**d) for d in hit]
    try:
        recs = client.search_year(year)
    except Exception:
        stale = cache.get(key, allow_stale=True)  # offline: any data beats none
        if stale is not None:
            return [Recording(**d) for d in stale]
        raise
    cache.set(key, [asdict(r) for r in recs])
    return recs
