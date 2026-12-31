# Archival and Paging

This engine has no automatic compaction, generation rollover, or `ctx_compact` tool. Callers keep the hot scratchpad small by promoting settled notes into the KV Cache and by archiving large verbatim payloads as slabs.

1. `ctx_status` reports `kv_entries`, `kv_prefix_bytes`, `kv_prefix_sha256_16`, `scratchpad_registers`, `scratchpad_tail_bytes`, and `archived_slabs`. It does not report `delta_bytes`, `base_bytes`, or `should_compact`.
2. Large logs, diffs, or transcripts are stored with `ctx_slab_archive`. Identical content deduplicates to the same `slab-<hash>` after an integrity check.
3. When an agent later needs verbatim details, it calls `ctx_search(query)` to rank KV entries, scratchpad registers, and slabs via BM25, then `ctx_slab_load(slab_id)` to page a character window of the slab into the current turn.
