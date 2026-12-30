---
name: ocontext
description: >-
  Extend and edit long-horizon working context across compactions and multi-agent
  sessions using ocontext's two-region architecture: an append-only KV Cache
  prefix (100% KV-cache hit rate) and a freely editable tail Scratchpad, plus
  demand-paged lossless disk slabs.
---

# ocontext — KV Cache + Editable Tail Scratchpad

Use `ocontext` to maintain sharp Subject-Matter-Expert (SME) working memory across long tasks without busting Transformer KV prefix caches:

1. **Editable Tail Scratchpad (`pad_set`, `pad_edit`, `pad_delete`):**
   - Draft hypotheses, active TODOs, debugging notes, and evolving plans in named registers (`key="plan"`, `key="bug_triage"`).
   - Edit freely in place (`pad_edit`) as facts change—never invalidates upstream cached KV blocks.
2. **Immutable KV Cache (`kv_append`, `pad_promote`):**
   - Once a finding or invariant is verified, call `pad_promote(key)` (or `kv_append(topic, content)`) to seal it permanently into the append-only KV Cache prefix.
3. **Lossless Slabs & BM25 Search (`ctx_slab_archive`, `ctx_search`, `ctx_slab_load`):**
   - Offload large verbatim logs, diffs, or specs into content-addressed slabs (`slab-<hash>`) and demand-page them back only when needed.
4. **Loop Detection (`ctx_deja_vu`):**
   - Check repeated command/search signatures before re-running expensive actions.
