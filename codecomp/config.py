"""Configuration and filesystem layout for Codecomp."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


APP_NAME = "codecomp"
DEFAULT_REDIS_URL = "redis://localhost:6379/7"


@dataclass(frozen=True)
class RedisSettings:
    """Redis connection settings for raw normalized memories."""

    url: str = DEFAULT_REDIS_URL
    instance_id: str = "local"

    @property
    def key_prefix(self) -> str:
        return f"{APP_NAME}:{self.instance_id}"


@dataclass(frozen=True)
class CodecompConfig:
    """Runtime config shared by the CLI, agent tool, server, and ingestion modules."""

    home: Path
    redis: RedisSettings

    @property
    def wikis_dir(self) -> Path:
        return self.home / "wikis"

    @property
    def raw_dir(self) -> Path:
        return self.home / "raw"

    @property
    def state_dir(self) -> Path:
        return self.home / "state"

    @property
    def registry_path(self) -> Path:
        return self.state_dir / "wiki_registry.json"

    @property
    def ingestion_cursors_path(self) -> Path:
        return self.state_dir / "ingest_cursors.json"

    def ensure_dirs(self) -> None:
        for path in (self.home, self.wikis_dir, self.raw_dir, self.state_dir):
            path.mkdir(parents=True, exist_ok=True)


def default_home() -> Path:
    """Return the durable user-facing Codecomp home.

    We intentionally keep wikis under ``~/.codecomp`` by default because they are
    markdown artifacts users should be able to inspect and back up easily.
    """

    configured = os.environ.get("CODECOMP_HOME")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".codecomp"


def load_config() -> CodecompConfig:
    return CodecompConfig(
        home=default_home(),
        redis=RedisSettings(
            url=os.environ.get("CODECOMP_REDIS_URL", DEFAULT_REDIS_URL),
            instance_id=os.environ.get("CODECOMP_INSTANCE", "local"),
        ),
    )
