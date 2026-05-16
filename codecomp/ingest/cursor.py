"""Persistent ingestion cursors."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from codecomp.models import stable_hash, utc_now_iso


@dataclass(frozen=True)
class CursorRecord:
    provider: str
    path: str
    size: int
    mtime_ns: int
    next_offset: int
    updated_at: str


class IngestionCursorStore:
    """JSON-backed cursor store under ``~/.codecomp/state``."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._cache = self._load_records()
        self._dirty = False

    def start_offset(self, provider: str, source_path: Path) -> int:
        record = self._cache.get(self._key(provider, source_path))
        if record is None:
            return 0

        stat = source_path.stat()
        if stat.st_size < record.size:
            return 0
        return record.next_offset

    def mark_processed(self, provider: str, source_path: Path, next_offset: int) -> None:
        stat = source_path.stat()
        self._cache[self._key(provider, source_path)] = CursorRecord(
            provider=provider,
            path=str(source_path),
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            next_offset=next_offset,
            updated_at=utc_now_iso(),
        )
        self._dirty = True

    def flush(self) -> None:
        if not self._dirty:
            return
        self._write_records(self._cache)
        self._dirty = False

    def all(self) -> list[CursorRecord]:
        return sorted(self._cache.values(), key=lambda record: (record.provider, record.path))

    def _load_records(self) -> dict[str, CursorRecord]:
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return {key: CursorRecord(**value) for key, value in data.get("cursors", {}).items()}

    def _write_records(self, records: dict[str, CursorRecord]) -> None:
        payload = {"cursors": {key: asdict(value) for key, value in sorted(records.items())}}
        self.path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _key(provider: str, source_path: Path) -> str:
        return stable_hash(f"{provider}:{source_path.expanduser().resolve()}")
