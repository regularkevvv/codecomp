"""Run wiki distillation from Redis into Cognee and markdown."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from codecomp.config import CodecompConfig
from codecomp.distill.cognee_adapter import CogneeDistiller, DistillationResult
from codecomp.storage import RedisRawMemoryStore


def distill_wiki(
    config: CodecompConfig,
    *,
    wiki_ref: str,
    limit: int = 25,
    model: str = "gpt-4.1-mini",
) -> dict[str, Any]:
    store = RedisRawMemoryStore(config.redis)
    memories = store.pending_distill(wiki_ref, limit=limit)
    distiller = CogneeDistiller(
        config=config,
        wiki_ref=wiki_ref,
        skills_root=_skills_root(),
        model=model,
    )
    result = distiller.distill(memories)
    marked_distilled = 0
    if result.memories_processed and result.cognee_status == "remembered":
        marked_distilled = store.mark_distilled(wiki_ref, [memory.id for memory in memories])

    return {
        **_result_payload(result),
        "marked_distilled": marked_distilled,
        "pending_remaining": len(store.pending_distill(wiki_ref, limit=limit)),
    }


def _result_payload(result: DistillationResult) -> dict[str, Any]:
    payload = asdict(result)
    if len(payload.get("summary") or "") > 4000:
        payload["summary"] = payload["summary"][:4000] + "\n\n... truncated ..."
    return payload


def _skills_root() -> Path:
    return Path(__file__).resolve().parents[2] / "skills"
