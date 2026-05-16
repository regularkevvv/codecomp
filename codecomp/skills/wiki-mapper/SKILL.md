---
description: Assign normalized raw memories to the correct Codecomp wiki refs.
allowed-tools: memory_search
---

# Instructions

Given a batch of normalized raw memories, decide which wiki refs should own each
memory. Always include `super::`. Add project-specific refs when the memory's
cwd, repo root, or content clearly matches a registered wiki root.

Codecomp wikis are hierarchical. For a memory assigned to `opensource::codecomp`,
also consider `opensource` as the reusable parent wiki and `super::` as the
global companion wiki.

Assignment rules:

- Project wiki refs own implementation details, local commands, repo context, and
  decisions that are only true inside that project.
- Parent wiki refs own reusable patterns that apply to multiple projects in that
  domain, such as open-source workflows or package management habits.
- `super::` owns durable user preferences, cross-provider habits, and a compact
  current-focus note. Do not store detailed project facts there.
- Attach wiki refs conservatively when context is weak.

Return structured output with memory IDs, selected wiki refs, and a short reason.
