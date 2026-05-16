# Codecomp

Codecomp is local working memory for coding agents.

It reads your past Claude, Cursor, Codex, OpenCode, and similar coding sessions,
stores raw memories in Redis, distills durable knowledge with Cognee, and keeps
human-readable LLM wikis in `~/.codecomp/wikis`.

The goal is simple: agents should not rediscover the same project context,
preferences, architecture decisions, workflows, and mistakes every session.

## How It Works

Codecomp has three memory layers:

- **Redis raw memory**: normalized session history, queryable and filterable.
- **Markdown wikis**: durable knowledge organized hierarchically.
- **Cognee graph memory**: permanent graph/vector memory used for `ask`,
  `distill`, and agentic cleanup.

Wikis are hierarchical:

```text
super::
opensource
opensource::codecomp
```

`super::` is the global companion wiki. Parent wikis store reusable patterns.
Project wikis store project-specific facts.

## Install

From this repo:

```bash
uv tool install . --force --refresh-package codecomp
```

This installs:

```bash
codecomp
codecomp-tool
```

`codecomp` is for humans and setup. `codecomp-tool` is for coding agents and
returns JSON.

## Requirements

Start Redis locally:

```bash
redis-server
```

Set an LLM key in your shell or `.env`:

```bash
OPENAI_API_KEY=...
```

`LLM_API_KEY=...` also works. Codecomp loads `.env` files from the current repo
and `~/.codecomp/.env`, then bridges the key into the Cognee variables it needs.

## Storage

Default Redis URL:

```text
redis://localhost:6379/7
```

Local files:

```text
~/.codecomp/wikis
~/.codecomp/state
~/.codecomp/cognee
```

## Full Demo

Run these from the repo root.

Reset and initialize memory:

```bash
codecomp reset-memory --yes
codecomp init
```

Create wikis and describe what they should know:

```bash
codecomp wiki create opensource --interactive
codecomp wiki create opensource::codecomp --root "$PWD" --interactive
```

Ingest raw sessions:

```bash
codecomp ingest --provider cursor --limit 200
```

Distill raw memory into Cognee and markdown wiki pages:

```bash
codecomp distill --wiki opensource::codecomp --limit 50
```

Run agentic memory cleanup:

```bash
codecomp lint --wiki opensource::codecomp --dry-run --max-iterations 1
codecomp lint --wiki opensource::codecomp --max-iterations 1
```

Ask a question:

```bash
codecomp ask "what is codecomp?" --wiki opensource::codecomp
```

## Agent Interface

Agents should use `codecomp-tool`:

```bash
codecomp-tool tools
codecomp-tool active-wikis --cwd "$PWD"
codecomp-tool ask "what should I know before working in this repo?" --cwd "$PWD"
codecomp-tool search-wiki "architecture workflows preferences" --cwd "$PWD"
codecomp-tool search-raw "distillation" --wiki opensource::codecomp --limit 10
codecomp-tool recent --wiki opensource::codecomp --limit 5
codecomp-tool stats --cwd "$PWD"
```

`codecomp-tool` returns stable JSON. Agents should check the `ok` field first.

## Daemon

Codecomp can run a background auto-improvement loop:

```bash
codecomp daemon start
codecomp daemon status
codecomp daemon stop
```

The daemon:

1. Ingests frequently from provider histories into Redis.
2. Distills periodically into project, parent, and `super::` wikis.
3. Runs agentic lint less frequently to clean stale, duplicated, or misplaced knowledge.
4. Remembers cleanup writes back into Cognee so future retrieval improves.

Suggested settings:

```bash
codecomp daemon start \
  --provider cursor \
  --ingest-interval 60 \
  --distill-interval 600 \
  --lint-interval 3600 \
  --ingest-limit 200 \
  --distill-limit 50 \
  --lint-iterations 1
```

Fast demo settings:

```bash
codecomp daemon start \
  --provider cursor \
  --ingest-interval 30 \
  --distill-interval 120 \
  --lint-interval 300 \
  --ingest-limit 50 \
  --distill-limit 10 \
  --lint-iterations 1
```

Daemon files:

```text
~/.codecomp/state/daemon.pid
~/.codecomp/state/daemon.status.json
~/.codecomp/state/daemon.log
```

## Useful Commands

```bash
codecomp status
codecomp wiki list
codecomp wiki active --cwd "$PWD"
codecomp search wiki "preferences" --wiki opensource::codecomp
codecomp search raw "redis" --wiki opensource::codecomp
codecomp lint --wiki opensource::codecomp --deterministic
```

## Architecture

The code is split into small modules:

- `codecomp.ingest`: provider scanners and normalization.
- `codecomp.storage`: Redis raw memory store and indexes.
- `codecomp.wiki`: markdown wiki registry, hierarchy, search, and writes.
- `codecomp.distill`: Cognee-backed distillation into durable wiki pages.
- `codecomp.lint`: agentic memory cleanup.
- `codecomp.daemon`: background ingest/distill/lint loop.
- `codecomp.cli`: human-facing commands.
- `codecomp.tool`: agent-facing JSON commands.
