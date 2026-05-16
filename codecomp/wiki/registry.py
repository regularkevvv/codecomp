"""Wiki registry and active-wiki resolution."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.wiki.files import SUPER_WIKI, WikiProfile, ensure_wiki_files


@dataclass(frozen=True)
class WikiRecord:
    ref: str
    roots: list[str]
    description: str = ""


class WikiRegistry:
    def __init__(self, config: CodecompConfig):
        self.config = config
        self.config.ensure_dirs()

    def init(self) -> WikiRecord:
        return self.create(SUPER_WIKI, description="Global companion wiki")

    def create(
        self,
        ref: str,
        *,
        root: str | None = None,
        description: str = "",
        profile: WikiProfile | None = None,
    ) -> WikiRecord:
        records = {record.ref: record for record in self.list()}
        roots = list(records.get(ref, WikiRecord(ref=ref, roots=[])).roots)
        if root:
            normalized_root = str(Path(root).expanduser().resolve())
            if normalized_root not in roots:
                roots.append(normalized_root)

        record = WikiRecord(ref=ref, roots=roots, description=description)
        records[ref] = record
        self._write_records(records.values())
        ensure_wiki_files(self.config.wikis_dir, ref, profile=profile)

        for parent in _parents(ref):
            if parent not in records:
                self.create(parent, description=f"Parent wiki for {ref}")

        return record

    def list(self) -> list[WikiRecord]:
        if not self.config.registry_path.exists():
            return []
        data = json.loads(self.config.registry_path.read_text(encoding="utf-8"))
        return [WikiRecord(**item) for item in data.get("wikis", [])]

    def active_for_cwd(self, cwd: str | None) -> list[WikiRecord]:
        records = {record.ref: record for record in self.list()}
        if SUPER_WIKI not in records:
            records[SUPER_WIKI] = self.init()

        active_refs = {SUPER_WIKI}
        if cwd:
            current = Path(cwd).expanduser().resolve()
            for record in records.values():
                for root in record.roots:
                    try:
                        current.relative_to(Path(root))
                    except ValueError:
                        continue
                    active_refs.add(record.ref)
                    active_refs.update(_parents(record.ref))

        def sort_key(record: WikiRecord) -> tuple[int, str]:
            return (record.ref.count("::"), record.ref)

        return sorted((records[ref] for ref in active_refs if ref in records), key=sort_key)

    def _write_records(self, records: list[WikiRecord] | object) -> None:
        payload = {"wikis": [asdict(record) for record in sorted(records, key=lambda item: item.ref)]}
        self.config.registry_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _parents(ref: str) -> list[str]:
    parts = [part for part in ref.split("::") if part]
    if len(parts) <= 1:
        return []
    parents: list[str] = []
    for idx in range(1, len(parts)):
        parents.append("::".join(parts[:idx]))
    return parents
