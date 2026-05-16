"""Cognee distillation boundary.

The rest of Codecomp should not import Cognee directly. This adapter will own
skill ingestion, AGENTIC_COMPLETION calls, SkillRunEntry feedback, and explicit
proposal application.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from codecomp.models import NormalizedMemory


@dataclass(frozen=True)
class DistillationResult:
    dataset: str
    memories_processed: int
    summary: str


class CogneeDistiller:
    def __init__(self, *, dataset: str, skills_root: Path):
        self.dataset = dataset
        self.skills_root = skills_root

    async def ingest_skills(self) -> None:
        """Ingest Codecomp skills into Cognee.

        This is intentionally a placeholder until Cognee becomes a project
        dependency. Expected implementation:

        ``await cognee.remember(str(self.skills_root), dataset_name=..., content_type="skills")``
        """

        raise NotImplementedError("Cognee dependency is not wired yet.")

    async def distill(self, memories: list[NormalizedMemory]) -> DistillationResult:
        """Promote selected raw memories into Cognee's permanent graph."""

        raise NotImplementedError("Cognee distillation is not wired yet.")
