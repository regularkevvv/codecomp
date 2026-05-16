# Codecomp

Codecomp builds a developer working-memory layer from agent session histories.

The architecture is intentionally split into clean modules:

- `codecomp.ingest`: provider scanners and normalization for Claude, Codex, Cursor, OpenCode, and future sources.
- `codecomp.storage`: Redis-backed raw normalized memory store and indexes.
- `codecomp.wiki`: durable markdown wiki registry and filesystem layout.
- `codecomp.lint`: wiki coherence checks and lint proposals.
- `codecomp.distill`: Cognee boundary for promoting raw memories into permanent graph knowledge.
- `codecomp.server`: orchestration for scan -> normalize -> Redis, then future distillation into Cognee.
- `codecomp.cli`: human-facing commands.
- `codecomp.tool`: agent-facing JSON commands for active wiki discovery and search.

## Storage

Redis stores raw normalized memories and query indexes. The default Redis URL is:

```text
redis://localhost:6379/7
```

Wikis are stored as markdown under:

```text
~/.codecomp/wikis
```

This keeps the wiki readable, reviewable, and eventually git-versionable. Redis
remains the fast filterable raw-memory layer.

## First Commands

```bash
codecomp init
codecomp wiki create opensource::codecomp --root ~/dev/opensource/codecomp
codecomp wiki active --cwd ~/dev/opensource/codecomp
codecomp ingest --limit 25
codecomp distill --wiki opensource::codecomp --limit 25
codecomp serve --distill
codecomp search wiki preferences
codecomp lint
codecomp status
codecomp-tool tools
codecomp-tool active-wikis --cwd ~/dev/opensource/codecomp
codecomp-tool search-wiki preferences
codecomp-tool search-raw codecomp --wiki opensource::codecomp
codecomp-tool stats
codecomp-tool recent --limit 5
```

`wiki create` prints the markdown paths for the wiki. The wiki instructions live
in `what.md`, for example:

```text
~/.codecomp/wikis/opensource/codecomp/what.md
```

`ingest` scans known provider locations by default and maps each memory to wikis
from provider metadata or provider project folders. Use `--provider cursor` only
when you want to limit the scan to one provider.

`distill` is the LLM/Cognee step. It loads `OPENAI_API_KEY` from `.env`, reads
pending Redis memories for a wiki, stores the distilled knowledge in Cognee, and
then writes the markdown wiki artifact. `ingest` does not perform LLM calls.
