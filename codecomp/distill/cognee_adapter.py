"""Cognee-backed distillation boundary."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from codecomp.config import CodecompConfig
from codecomp.models import NormalizedMemory
from codecomp.wiki.files import ensure_wiki_files
from codecomp.wiki.writer import write_distillation


@dataclass(frozen=True)
class DistillationResult:
    wiki: str
    dataset: str
    memories_processed: int
    summary: str
    markdown_paths: dict[str, str]
    cognee_status: str
    cognee_error: str | None = None


class CogneeDistiller:
    def __init__(
        self,
        *,
        config: CodecompConfig,
        wiki_ref: str,
        skills_root: Path,
        model: str = "gpt-4.1-mini",
    ):
        self.config = config
        self.wiki_ref = wiki_ref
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

        root = ensure_wiki_files(self.config.wikis_dir, self.wiki_ref)
        what = (root / "what.md").read_text(encoding="utf-8")
        markdown = self._generate_markdown(what, memories)
        cognee_status, cognee_error = self._remember_in_cognee(markdown, memories)
        if cognee_error is not None:
            return DistillationResult(
                wiki=self.wiki_ref,
                dataset=self.dataset,
                memories_processed=len(memories),
                summary=markdown,
                markdown_paths={},
                cognee_status=cognee_status,
                cognee_error=cognee_error,
            )
        paths = write_distillation(
            self.config,
            wiki_ref=self.wiki_ref,
            markdown=markdown,
            memory_ids=[memory.id for memory in memories],
        )

        return DistillationResult(
            wiki=self.wiki_ref,
            dataset=self.dataset,
            memories_processed=len(memories),
            summary=markdown,
            markdown_paths=paths,
            cognee_status=cognee_status,
            cognee_error=cognee_error,
        )

    def _generate_markdown(self, what: str, memories: list[NormalizedMemory]) -> str:
        client = OpenAI()
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You maintain a developer LLM wiki. Distill raw session "
                        "memories into durable facts, preferences, workflows, "
                        "project conventions, contradictions, and open questions. "
                        "Return concise markdown only."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Wiki ref: {self.wiki_ref}\n\n"
                        f"Wiki instructions (`what.md`):\n{what}\n\n"
                        f"Raw memories:\n{_format_memories(memories)}"
                    ),
                },
            ],
        )
        content = response.choices[0].message.content
        return content or "No durable knowledge extracted."

    def _remember_in_cognee(
        self, markdown: str, memories: list[NormalizedMemory]
    ) -> tuple[str, str | None]:
        try:
            asyncio.run(self._remember_in_cognee_async(markdown, memories))
            return "remembered", None
        except Exception as exc:
            return "failed", str(exc)

    async def _remember_in_cognee_async(
        self, markdown: str, memories: list[NormalizedMemory]
    ) -> None:
        import cognee

        if self.skills_root.exists():
            await cognee.remember(
                str(self.skills_root),
                dataset_name=self.dataset,
                content_type="skills",
            )
        await cognee.remember(
            _cognee_payload(self.wiki_ref, markdown, memories),
            dataset_name=self.dataset,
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


def _cognee_payload(wiki_ref: str, markdown: str, memories: list[NormalizedMemory]) -> str:
    source_ids = "\n".join(f"- {memory.id}" for memory in memories)
    return f"""# Codecomp Distillation: {wiki_ref}

{markdown}

## Source Memory IDs

{source_ids}
"""


def _cognee_model_name(model: str) -> str:
    if "/" in model:
        return model
    return f"openai/{model}"


def prepare_cognee_environment(config: CodecompConfig, *, model: str) -> None:
    load_dotenv()
    openai_key = os.environ.get("OPENAI_API_KEY")
    if openai_key:
        os.environ.setdefault("LLM_API_KEY", openai_key)
        os.environ.setdefault("EMBEDDING_API_KEY", openai_key)
        os.environ.setdefault("BAML_LLM_API_KEY", openai_key)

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
