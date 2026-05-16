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
codecomp wiki create coding::codecomp --root ~/dev/opensource/codecomp
codecomp wiki active --cwd ~/dev/opensource/codecomp
codecomp ingest --provider claude --limit 25
codecomp search wiki preferences
codecomp lint
codecomp-tool tools
codecomp-tool active-wikis --cwd ~/dev/opensource/codecomp
codecomp-tool search-wiki preferences
```
