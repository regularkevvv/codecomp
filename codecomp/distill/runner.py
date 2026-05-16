"""Run wiki distillation from Redis into Cognee and markdown."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from codecomp.config import CodecompConfig
from codecomp.distill.cognee_adapter import CogneeDistiller, DistillationResult
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki.files import SUPER_WIKI


def distill_wiki(
    config: CodecompConfig,
    *,
    wiki_ref: str,
    limit: int = 25,
    model: str = "gpt-4.1-mini",
) -> dict[str, Any]:
    store = RedisRawMemoryStore(config.redis)
    memories = store.pending_distill(wiki_ref, limit=limit)
    target_wikis = hierarchy_targets(wiki_ref)
    distiller = CogneeDistiller(
        config=config,
        wiki_ref=wiki_ref,
        target_wikis=target_wikis,
        skills_root=_skills_root(),
        model=model,
    )
    result = distiller.distill(memories)
    marked_distilled: dict[str, int] = {}
    if result.memories_processed and result.cognee_status == "remembered":
        memory_ids_by_wiki = _memory_ids_by_written_wiki(result, [memory.id for memory in memories])
        for target_wiki, memory_ids in memory_ids_by_wiki.items():
            marked_distilled[target_wiki] = store.mark_distilled(target_wiki, memory_ids)

    return {
        **_result_payload(result),
        "marked_distilled": marked_distilled,
        "target_wikis": target_wikis,
        "pending_remaining": len(store.pending_distill(wiki_ref, limit=limit)),
    }


def _result_payload(result: DistillationResult) -> dict[str, Any]:
    payload = asdict(result)
    if len(payload.get("summary") or "") > 4000:
        payload["summary"] = payload["summary"][:4000] + "\n\n... truncated ..."
    return payload


def _skills_root() -> Path | None:
    cwd_skills = Path.cwd() / "skills"
    if cwd_skills.exists():
        return cwd_skills
    source_skills = Path(__file__).resolve().parents[2] / "skills"
    try:
        source_skills.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        return None
    return source_skills if source_skills.exists() else None


def hierarchy_targets(wiki_ref: str) -> list[str]:
    targets = [SUPER_WIKI]
    if wiki_ref != SUPER_WIKI:
        parts = [part for part in wiki_ref.split("::") if part]
        for index in range(1, len(parts) + 1):
            targets.append("::".join(parts[:index]))
    return list(dict.fromkeys(targets))


def _memory_ids_by_written_wiki(
    result: DistillationResult,
    default_memory_ids: list[str],
) -> dict[str, list[str]]:
    ids_by_wiki: dict[str, set[str]] = {}
    for write in result.accepted_writes:
        wiki_ref = str(write.get("wiki_ref", "")).strip()
        if not wiki_ref:
            continue
        memory_ids = write.get("source_memory_ids") or default_memory_ids
        ids_by_wiki.setdefault(wiki_ref, set()).update(str(memory_id) for memory_id in memory_ids)
    return {wiki: sorted(ids) for wiki, ids in ids_by_wiki.items()}
