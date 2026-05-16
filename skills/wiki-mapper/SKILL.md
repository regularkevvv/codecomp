---
description: Assign normalized raw memories to the correct Codecomp wiki refs.
allowed-tools: memory_search
---

# Instructions

Given a batch of normalized raw memories, decide which wiki refs should own each
memory. Always include `super::`. Add project-specific refs when the memory's
cwd, repo root, or content clearly matches a registered wiki root.

Return structured output with memory IDs, selected wiki refs, and a short reason.
