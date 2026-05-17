"""Cognee-backed question answering over Codecomp wikis."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from codecomp.config import CodecompConfig
from codecomp.distill.cognee_adapter import prepare_cognee_environment
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki.search import search_wiki_files


@dataclass(frozen=True)
class AskResult:
    query: str
    wiki: str
    dataset: str
    answer: Any
    cognee_status: str
    cognee_error: str | None
    wiki_hits: list[dict[str, Any]]
    raw_hits: list[dict[str, Any]]


def compact_ask_result(result: AskResult) -> dict[str, Any]:
    return {
        "query": result.query,
        "wiki": result.wiki,
        "answer": answer_text(result.answer),
        "cognee_status": result.cognee_status,
        "cognee_error": result.cognee_error,
        "wiki_hit_count": len(result.wiki_hits),
        "raw_hit_count": len(result.raw_hits),
    }


def answer_text(answer: Any) -> str:
    if answer is None:
        return ""
    if isinstance(answer, str):
        return answer
    if isinstance(answer, list):
        parts = []
        for item in answer:
            if isinstance(item, dict):
                search_result = item.get("search_result")
                if isinstance(search_result, list):
                    parts.extend(str(value) for value in search_result)
                elif search_result is not None:
                    parts.append(str(search_result))
                elif "answer" in item:
                    parts.append(str(item["answer"]))
                else:
                    parts.append(str(item))
            else:
                parts.append(str(item))
        return "\n\n".join(part for part in parts if part)
    return str(answer)


def ask_wiki(
    config: CodecompConfig,
    *,
    query: str,
    wiki_ref: str,
    top_k: int = 5,
) -> AskResult:
    prepare_cognee_environment(config, model="gpt-4.1-mini")
    dataset = f"codecomp::{wiki_ref}"
    answer, status, error = _ask_cognee(query, dataset=dataset, top_k=top_k)
    wiki_hits = [
        asdict(result)
        for result in search_wiki_files(config, query, wikis=[wiki_ref], limit=top_k)
    ]
    store = RedisRawMemoryStore(config.redis)
    raw_hits = [
        memory.to_dict()
        for memory in store.search(query, wiki=wiki_ref, limit=top_k)
    ]

    return AskResult(
        query=query,
        wiki=wiki_ref,
        dataset=dataset,
        answer=answer,
        cognee_status=status,
        cognee_error=error,
        wiki_hits=wiki_hits,
        raw_hits=raw_hits,
    )


def _ask_cognee(query: str, *, dataset: str, top_k: int) -> tuple[Any, str, str | None]:
    try:
        return asyncio.run(_ask_cognee_async(query, dataset=dataset, top_k=top_k)), "ok", None
    except Exception as exc:
        return None, "failed", str(exc)


async def _ask_cognee_async(query: str, *, dataset: str, top_k: int) -> Any:
    import cognee
    from cognee.modules.search.types import SearchType

    return await cognee.search(
        query_text=query,
        query_type=SearchType.GRAPH_COMPLETION,
        datasets=[dataset],
        top_k=top_k,
    )
