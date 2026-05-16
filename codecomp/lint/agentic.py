"""Cognee-backed agentic memory linting."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI
from redis.exceptions import RedisError

from codecomp.ask import _ask_cognee
from codecomp.config import CodecompConfig
from codecomp.distill.cognee_adapter import prepare_cognee_environment
from codecomp.lint.rules import lint_wiki
from codecomp.models import NormalizedMemory
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki.files import iter_wiki_markdown, wiki_path
from codecomp.wiki.writer import WikiWrite, apply_wiki_writes


@dataclass(frozen=True)
class AgenticLintResult:
    wiki: str
    dataset: str
    iterations: int
    deterministic_findings: list[dict[str, str]]
    cognee_status: str
    cognee_error: str | None
    actions: list[dict[str, Any]] = field(default_factory=list)
    applied: list[dict[str, str]] = field(default_factory=list)
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def agentic_lint_wiki(
    config: CodecompConfig,
    wiki_ref: str,
    *,
    model: str = "gpt-4.1-mini",
    max_iterations: int = 2,
    dry_run: bool = False,
) -> AgenticLintResult:
    """Run a bounded Cognee/LLM loop that cleans durable wiki memory."""

    prepare_cognee_environment(config, model=model)
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required for agentic `codecomp lint`.")

    dataset = f"codecomp::{wiki_ref}"
    deterministic = [proposal.to_dict() for proposal in lint_wiki(config, wiki_ref)]
    raw_samples = _recent_raw_samples(config, wiki_ref)
    cognee_context, cognee_status, cognee_error = _lint_cognee_context(dataset)
    remember_errors: list[str] = []

    all_actions: list[WikiWrite] = []
    applied: list[dict[str, str]] = []
    iterations_run = 0
    for iteration in range(max(1, max_iterations)):
        iterations_run = iteration + 1
        pages = _wiki_pages(config, wiki_ref)
        actions = _plan_cleanup_actions(
            wiki_ref=wiki_ref,
            pages=pages,
            deterministic=deterministic,
            raw_samples=raw_samples,
            cognee_context=cognee_context,
            model=model,
        )
        if not actions:
            break
        all_actions.extend(actions)
        if dry_run:
            break
        applied.extend(apply_wiki_writes(config, actions))
        try:
            _remember_lint_cleanup(config, wiki_ref, dataset, actions)
        except Exception as exc:
            remember_errors.append(str(exc))
            break

    if remember_errors:
        cognee_status = "remember_failed" if cognee_status == "ok" else cognee_status
        cognee_error = "; ".join(error for error in [cognee_error, *remember_errors] if error)

    return AgenticLintResult(
        wiki=wiki_ref,
        dataset=dataset,
        iterations=iterations_run,
        deterministic_findings=deterministic,
        cognee_status=cognee_status,
        cognee_error=cognee_error,
        actions=[action.to_dict() for action in all_actions],
        applied=applied,
        dry_run=dry_run,
    )


def _lint_cognee_context(dataset: str) -> tuple[Any, str, str | None]:
    return _ask_cognee(
        (
            "Review this Codecomp wiki memory for stale, duplicate, conflicting, "
            "misplaced, or under-specified knowledge. Return concise cleanup guidance."
        ),
        dataset=dataset,
        top_k=8,
    )


def _plan_cleanup_actions(
    *,
    wiki_ref: str,
    pages: dict[str, str],
    deterministic: list[dict[str, str]],
    raw_samples: list[dict[str, Any]],
    cognee_context: Any,
    model: str,
) -> list[WikiWrite]:
    client = OpenAI()
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "You are the Codecomp memory linter. You clean durable wiki "
                    "memory, not raw transcripts. Produce JSON only. Return concrete "
                    "safe page actions that remove duplication, resolve stale or "
                    "conflicting claims with uncertainty, move misplaced knowledge, "
                    "and clarify open questions. Prefer update for cleanup. Do not "
                    "invent facts not supported by the provided wiki, Cognee, or raw evidence."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Wiki ref: {wiki_ref}\n\n"
                    "Return JSON with this shape:\n"
                    "{\n"
                    '  "actions": [\n'
                    '    {"wiki_ref": "...", "page_path": "pages/overview.md", '
                    '"operation": "update", "markdown": "...", '
                    '"source_memory_ids": ["..."], "reason": "..."}\n'
                    "  ]\n"
                    "}\n\n"
                    "Only use operation values: append, create, update.\n\n"
                    f"Deterministic findings:\n{json.dumps(deterministic, indent=2)}\n\n"
                    f"Cognee cleanup guidance:\n{json.dumps(cognee_context, indent=2, default=str)}\n\n"
                    f"Recent raw samples:\n{json.dumps(raw_samples, indent=2, default=str)}\n\n"
                    f"Current wiki pages:\n{json.dumps(pages, indent=2)}"
                ),
            },
        ],
    )
    content = response.choices[0].message.content or "{}"
    return _parse_actions(content, wiki_ref, raw_samples)


def _parse_actions(content: str, wiki_ref: str, raw_samples: list[dict[str, Any]]) -> list[WikiWrite]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return []

    valid_memory_ids = {
        str(sample.get("id"))
        for sample in raw_samples
        if sample.get("id")
    }
    actions = []
    for item in payload.get("actions", []):
        if not isinstance(item, dict):
            continue
        target_wiki = str(item.get("wiki_ref") or wiki_ref).strip()
        if target_wiki != wiki_ref:
            continue
        markdown = str(item.get("markdown") or "").strip()
        if not markdown:
            continue
        operation = str(item.get("operation") or "update").strip().lower()
        if operation not in {"append", "create", "update"}:
            operation = "update"
        memory_ids = [
            str(memory_id)
            for memory_id in item.get("source_memory_ids", [])
            if str(memory_id) in valid_memory_ids
        ]
        actions.append(
            WikiWrite(
                wiki_ref=wiki_ref,
                page_path=str(item.get("page_path") or "pages/overview.md"),
                operation=operation,  # type: ignore[arg-type]
                markdown=markdown,
                source_memory_ids=memory_ids,
                reason=str(item.get("reason") or "Agentic lint cleanup.").strip(),
            )
        )
    return actions


def _wiki_pages(config: CodecompConfig, wiki_ref: str) -> dict[str, str]:
    root = wiki_path(config.wikis_dir, wiki_ref)
    pages = {}
    for path in iter_wiki_markdown(config.wikis_dir, wiki_ref):
        pages[str(path.relative_to(root))] = path.read_text(encoding="utf-8")[:6000]
    return pages


def _recent_raw_samples(config: CodecompConfig, wiki_ref: str) -> list[dict[str, Any]]:
    try:
        store = RedisRawMemoryStore(config.redis)
        memories = store.recent(wiki=wiki_ref, limit=20)
    except RedisError:
        return []
    return [_raw_sample(memory) for memory in memories]


def _raw_sample(memory: NormalizedMemory) -> dict[str, Any]:
    return {
        "id": memory.id,
        "provider": memory.source.provider,
        "kind": memory.kind,
        "timestamp": memory.timestamp,
        "cwd": memory.context.cwd,
        "wiki_refs": memory.wiki_refs,
        "content": memory.content[:1200],
    }


def _remember_lint_cleanup(
    config: CodecompConfig,
    wiki_ref: str,
    dataset: str,
    actions: list[WikiWrite],
) -> None:
    asyncio.run(_remember_lint_cleanup_async(config, wiki_ref, dataset, actions))


async def _remember_lint_cleanup_async(
    config: CodecompConfig,
    wiki_ref: str,
    dataset: str,
    actions: list[WikiWrite],
) -> None:
    import cognee

    skills_root = _skills_root()
    if skills_root and skills_root.exists():
        await cognee.remember(
            str(skills_root),
            dataset_name=dataset,
            content_type="skills",
        )
    await cognee.remember(
        _cleanup_payload(wiki_ref, actions),
        dataset_name=dataset,
    )


def _cleanup_payload(wiki_ref: str, actions: list[WikiWrite]) -> str:
    lines = [f"# Codecomp Lint Cleanup: {wiki_ref}", ""]
    for action in actions:
        lines.append(f"## {action.page_path}")
        lines.append("")
        lines.append(f"Operation: `{action.operation}`")
        lines.append(f"Reason: {action.reason}")
        if action.source_memory_ids:
            lines.append("")
            lines.append("Source memory IDs:")
            lines.extend(f"- {memory_id}" for memory_id in action.source_memory_ids)
        lines.append("")
        lines.append(action.markdown)
        lines.append("")
    return "\n".join(lines)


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
