"""Deterministic wiki lint rules.

These checks are intentionally simple. Cognee-backed semantic linting can build
on top of these proposals once distillation is wired in.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from codecomp.config import CodecompConfig
from codecomp.wiki.files import iter_wiki_markdown, wiki_path


LintType = Literal["duplicate_heading", "empty_page", "missing_index", "missing_log"]


@dataclass(frozen=True)
class LintProposal:
    type: LintType
    wiki: str
    path: str
    message: str
    recommendation: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def lint_wiki(config: CodecompConfig, wiki_ref: str) -> list[LintProposal]:
    root = wiki_path(config.wikis_dir, wiki_ref)
    if not root.exists():
        return [
            LintProposal(
                type="missing_index",
                wiki=wiki_ref,
                path=".",
                message="Wiki directory does not exist.",
                recommendation="Create the wiki with `codecomp wiki create`.",
            )
        ]

    proposals: list[LintProposal] = []
    proposals.extend(_required_file_checks(root, wiki_ref))
    proposals.extend(_empty_page_checks(config.wikis_dir, root, wiki_ref))
    proposals.extend(_duplicate_heading_checks(config.wikis_dir, root, wiki_ref))
    return proposals


def _required_file_checks(root: Path, wiki_ref: str) -> list[LintProposal]:
    checks = [
        ("index.md", "missing_index", "Create an index that lists pages and query hints."),
        ("log.md", "missing_log", "Create an append-only log for ingest/query/lint events."),
    ]
    proposals = []
    for relative, lint_type, recommendation in checks:
        if not (root / relative).exists():
            proposals.append(
                LintProposal(
                    type=lint_type,
                    wiki=wiki_ref,
                    path=relative,
                    message=f"Required wiki file `{relative}` is missing.",
                    recommendation=recommendation,
                )
            )
    return proposals


def _empty_page_checks(wikis_dir: Path, root: Path, wiki_ref: str) -> list[LintProposal]:
    proposals = []
    for path in iter_wiki_markdown(wikis_dir, wiki_ref):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            proposals.append(
                LintProposal(
                    type="empty_page",
                    wiki=wiki_ref,
                    path=str(path.relative_to(root)),
                    message="Markdown page is empty.",
                    recommendation="Add content, mark it as a stub, or remove it.",
                )
            )
    return proposals


def _duplicate_heading_checks(wikis_dir: Path, root: Path, wiki_ref: str) -> list[LintProposal]:
    headings: dict[str, list[str]] = {}
    for path in iter_wiki_markdown(wikis_dir, wiki_ref):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#"):
                continue
            normalized = line.lstrip("#").strip().casefold()
            headings.setdefault(normalized, []).append(str(path.relative_to(root)))

    proposals = []
    for heading, paths in headings.items():
        if len(paths) <= 1:
            continue
        proposals.append(
            LintProposal(
                type="duplicate_heading",
                wiki=wiki_ref,
                path=", ".join(sorted(set(paths))),
                message=f"Heading `{heading}` appears in multiple wiki pages.",
                recommendation="Merge duplicated claims or make the headings more specific.",
            )
        )
    return proposals
