"""Scoped reset of Codecomp runtime memory."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from redis.exceptions import RedisError

from codecomp.config import CodecompConfig
from codecomp.storage import RedisRawMemoryStore


@dataclass(frozen=True)
class ResetResult:
    removed_paths: list[str]
    removed_redis_keys: int
    redis_error: str | None = None


def reset_memory(config: CodecompConfig) -> ResetResult:
    removed_paths = []
    for path in _runtime_paths(config):
        if path.exists():
            shutil.rmtree(path)
            removed_paths.append(str(path))

    removed_keys = 0
    redis_error = None
    try:
        removed_keys = RedisRawMemoryStore(config.redis).delete_all()
    except RedisError as exc:
        redis_error = str(exc)

    config.ensure_dirs()
    return ResetResult(
        removed_paths=removed_paths,
        removed_redis_keys=removed_keys,
        redis_error=redis_error,
    )


def _runtime_paths(config: CodecompConfig) -> list[Path]:
    return [
        config.wikis_dir,
        config.state_dir,
        config.home / "cognee",
    ]
