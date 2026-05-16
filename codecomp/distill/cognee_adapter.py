"""Cognee-backed distillation boundary."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from codecomp.config import CodecompConfig
from codecomp.models import NormalizedMemory
from codecomp.wiki.files import ensure_wiki_files
from codecomp.wiki.writer import WikiWrite, apply_wiki_writes


@dataclass(frozen=True)
class DistillationResult:
    wiki: str
    dataset: str
    memories_processed: int
    summary: str
    markdown_paths: dict[str, str | list[dict[str, str]]]
    cognee_status: str
    cognee_error: str | None = None
    accepted_writes: list[dict] = field(default_factory=list)
    written_wikis: list[str] = field(default_factory=list)


class CogneeDistiller:
    def __init__(
        self,
        *,
        config: CodecompConfig,
        wiki_ref: str,
        target_wikis: list[str] | None = None,
        skills_root: Path | None,
        model: str = "gpt-4.1-mini",
    ):
        self.config = config
        self.wiki_ref = wiki_ref
        self.target_wikis = target_wikis or [wiki_ref]
        self.dataset = f"codecomp::{wiki_ref}"
        self.skills_root = skills_root
        self.model = model

    def distill(self, memories: list[NormalizedMemory]) -> DistillationResult:
        """Promote selected raw memories into Cognee and markdown wiki pages."""

        if not memories:
            return DistillationResult(
                wiki=self.wiki_ref,
                dataset=self.dataset,
                memories_processed=0,
                summary="No pending memories to distill.",
                markdown_paths={},
                cognee_status="skipped",
            )
        prepare_cognee_environment(self.config, model=self.model)
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is required for `codecomp distill`.")

        instructions = _target_wiki_instructions(self.config, self.target_wikis)
        writes = self._plan_writes(instructions, memories)
        summary = _summary_from_writes(writes)
        cognee_status, cognee_error = self._remember_in_cognee(writes, memories)
        if cognee_error is not None:
            return DistillationResult(
                wiki=self.wiki_ref,
                dataset=self.dataset,
                memories_processed=len(memories),
                summary=summary,
                markdown_paths={},
                cognee_status=cognee_status,
                cognee_error=cognee_error,
                accepted_writes=[write.to_dict() for write in writes],
                written_wikis=sorted({write.wiki_ref for write in writes}),
            )
        paths = {"writes": apply_wiki_writes(self.config, writes)}

        return DistillationResult(
            wiki=self.wiki_ref,
            dataset=self.dataset,
            memories_processed=len(memories),
            summary=summary,
            markdown_paths=paths,
            cognee_status=cognee_status,
            cognee_error=cognee_error,
            accepted_writes=[write.to_dict() for write in writes],
            written_wikis=sorted({write.wiki_ref for write in writes}),
        )

    def _plan_writes(
        self,
        instructions: dict[str, str],
        memories: list[NormalizedMemory],
    ) -> list[WikiWrite]:
        client = OpenAI()
        response = client.chat.completions.create(
            model=self.model,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are the Codecomp wiki maintainer. Produce JSON only. "
                        "Route durable knowledge to the most appropriate target wiki. "
                        "Use parent wikis only for reusable patterns. Use super:: only "
                        "for brief current-focus or durable user preference updates."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Source wiki: {self.wiki_ref}\n"
                        f"Target wikis: {', '.join(self.target_wikis)}\n\n"
                        "Return JSON with this shape:\n"
                        "{\n"
                        '  "writes": [\n'
                        '    {"wiki_ref": "...", "page_path": "pages/overview.md", '
                        '"operation": "append", "markdown": "...", '
                        '"source_memory_ids": ["..."], "reason": "..."}\n'
                        "  ]\n"
                        "}\n\n"
                        f"Target wiki instructions:\n{json.dumps(instructions, indent=2)}\n\n"
                        f"Raw memories:\n{_format_memories(memories)}"
                    ),
                },
            ],
        )
        content = response.choices[0].message.content or "{}"
        return _parse_writes(content, self.target_wikis, memories)

    def _remember_in_cognee(
        self, writes: list[WikiWrite], memories: list[NormalizedMemory]
    ) -> tuple[str, str | None]:
        try:
            asyncio.run(self._remember_in_cognee_async(writes, memories))
            return "remembered", None
        except Exception as exc:
            return "failed", str(exc)

    async def _remember_in_cognee_async(
        self, writes: list[WikiWrite], memories: list[NormalizedMemory]
    ) -> None:
        import cognee

        for wiki_ref in sorted({write.wiki_ref for write in writes}):
            dataset = f"codecomp::{wiki_ref}"
            if self.skills_root and self.skills_root.exists():
                await cognee.remember(
                    str(self.skills_root),
                    dataset_name=dataset,
                    content_type="skills",
                )
            wiki_writes = [write for write in writes if write.wiki_ref == wiki_ref]
            for write in wiki_writes:
                await cognee.remember(
                    _cognee_payload(write, memories),
                    dataset_name=dataset,
                )


def _format_memories(memories: list[NormalizedMemory]) -> str:
    chunks = []
    for memory in memories:
        chunks.append(
            "\n".join(
                [
                    f"ID: {memory.id}",
                    f"Provider: {memory.source.provider}",
                    f"Kind: {memory.kind}",
                    f"Timestamp: {memory.timestamp}",
                    f"CWD: {memory.context.cwd}",
                    f"Wiki refs: {', '.join(memory.wiki_refs)}",
                    "Content:",
                    memory.content[:4000],
                ]
            )
        )
    return "\n\n---\n\n".join(chunks)


def _cognee_payload(write: WikiWrite, memories: list[NormalizedMemory]) -> str:
    source_ids = "\n".join(f"- {memory_id}" for memory_id in write.source_memory_ids)
    return f"""# Codecomp Wiki Write: {write.wiki_ref}

Page: `{write.page_path}`
Reason: {write.reason}

{write.markdown}

## Source Memory IDs

{source_ids}
"""


def prepare_cognee_environment(config: CodecompConfig, *, model: str) -> None:
    _load_env_files(config)
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
    if api_key:
        os.environ.setdefault("OPENAI_API_KEY", api_key)
        os.environ.setdefault("LLM_API_KEY", api_key)
        os.environ.setdefault("EMBEDDING_API_KEY", api_key)
        os.environ.setdefault("BAML_LLM_API_KEY", api_key)

    cognee_root = config.home / "cognee"
    data_root = cognee_root / "data"
    system_root = cognee_root / "system"
    cache_root = cognee_root / "cache"
    logs_root = cognee_root / "logs"
    for path in (data_root, system_root, cache_root, logs_root):
        path.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("DATA_ROOT_DIRECTORY", str(data_root))
    os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", str(system_root))
    os.environ.setdefault("CACHE_ROOT_DIRECTORY", str(cache_root))
    os.environ.setdefault("COGNEE_LOGS_DIR", str(logs_root))
    os.environ.setdefault("LLM_MODEL", _cognee_model_name(model))
    os.environ.setdefault("BAML_LLM_MODEL", model.split("/")[-1])
    _allow_packaged_skill_roots()


def _target_wiki_instructions(config: CodecompConfig, target_wikis: list[str]) -> dict[str, str]:
    instructions = {}
    for wiki_ref in target_wikis:
        root = ensure_wiki_files(config.wikis_dir, wiki_ref)
        instructions[wiki_ref] = (root / "what.md").read_text(encoding="utf-8")
    return instructions


def _parse_writes(
    content: str,
    target_wikis: list[str],
    memories: list[NormalizedMemory],
) -> list[WikiWrite]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return [_fallback_write(target_wikis[-1], memories, content)]

    writes = payload.get("writes", [])
    parsed = []
    source_ids = {memory.id for memory in memories}
    for item in writes:
        if not isinstance(item, dict):
            continue
        wiki_ref = str(item.get("wiki_ref", "")).strip()
        if wiki_ref not in target_wikis:
            continue
        page_path = str(item.get("page_path") or "pages/overview.md").strip()
        operation = str(item.get("operation") or "append").strip().lower()
        if operation not in {"append", "create", "update"}:
            operation = "append"
        markdown = str(item.get("markdown") or "").strip()
        if not markdown:
            continue
        memory_ids = [
            str(memory_id)
            for memory_id in item.get("source_memory_ids", [])
            if str(memory_id) in source_ids
        ]
        if not memory_ids:
            memory_ids = [memory.id for memory in memories]
        parsed.append(
            WikiWrite(
                wiki_ref=wiki_ref,
                page_path=page_path,
                operation=operation,  # type: ignore[arg-type]
                markdown=markdown,
                source_memory_ids=memory_ids,
                reason=str(item.get("reason") or "").strip(),
            )
        )

    if parsed:
        return parsed
    return [_fallback_write(target_wikis[-1], memories, "No durable knowledge extracted.")]


def _fallback_write(wiki_ref: str, memories: list[NormalizedMemory], markdown: str) -> WikiWrite:
    return WikiWrite(
        wiki_ref=wiki_ref,
        page_path="pages/overview.md",
        operation="append",
        markdown=markdown.strip() or "No durable knowledge extracted.",
        source_memory_ids=[memory.id for memory in memories],
        reason="Fallback write because the distillation planner did not return valid page writes.",
    )


def _summary_from_writes(writes: list[WikiWrite]) -> str:
    lines = ["## Planned Wiki Writes", ""]
    for write in writes:
        lines.append(f"- `{write.wiki_ref}` -> `{write.page_path}` ({write.operation})")
    return "\n".join(lines)


def _cognee_model_name(model: str) -> str:
    if "/" in model:
        return model
    return f"openai/{model}"


def _load_env_files(config: CodecompConfig) -> None:
    for env_path in _candidate_env_paths(config):
        load_dotenv(env_path, override=False)


def _candidate_env_paths(config: CodecompConfig) -> list[Path]:
    paths: list[Path] = []
    current = Path.cwd().resolve()
    paths.extend(parent / ".env" for parent in (current, *current.parents))
    paths.append(config.home / ".env")

    unique = []
    seen = set()
    for path in paths:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        unique.append(path)
    return unique


def _allow_packaged_skill_roots() -> None:
    roots = []
    packaged = Path(__file__).resolve().parents[1] / "skills"
    source = Path(__file__).resolve().parents[2] / "skills"
    for path in (packaged, source):
        if path.exists():
            roots.append(str(path))

    existing = os.environ.get("COGNEE_SKILL_SOURCE_ROOTS", "")
    existing_roots = [root for root in existing.split(os.pathsep) if root]
    merged = list(dict.fromkeys([*existing_roots, *roots]))
    if merged:
        os.environ["COGNEE_SKILL_SOURCE_ROOTS"] = os.pathsep.join(merged)
