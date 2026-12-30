# Compaction and Paging

1. As deltas accumulate, `ctx_status` reports `delta_bytes`, `base_bytes`, and `should_compact` against the namespace's watermark (default `4096` bytes, or manual trigger at phase boundaries).
2. When `ctx_compact` runs, `ocontext` archives the pre-compaction state and delta log into an immutable lossless slab (`slab-<hash>`), folds all live keys into `frozen_base` for generation $G+1$, purges tombstones and delta entries, and emits the new `base_hash`.
3. Whenever an agent later needs verbatim details from an evicted slab or raw archived transcript, it calls `ctx_search(query)` to rank matching registers and slabs via BM25, then `ctx_slab_load(slab_id)` to page the exact slab into the current turn's tail without mutating `frozen_base`.
