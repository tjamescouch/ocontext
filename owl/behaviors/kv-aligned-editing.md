# KV-Aligned Editing

1. Agent reads or initializes a namespace (`default` or project-specific such as `ocompute`).
2. Agent writes or refines working knowledge using `ctx_set(key, value)`, `ctx_patch(key, old_text, new_text)`, or `ctx_delete(key)`.
3. Each mutation validates against the materialized dictionary (e.g., failing fast if `old_text` is missing in `ctx_patch`) and appends an immutable delta entry $\delta_{k}$ to the generation's write-ahead log without touching `frozen_base`.
4. Calling `ctx_view` returns the folded materialized state alongside the monotonic wire prefix (`frozen_base` + `delta_tail`) and `base_hash`, preserving downstream Transformer KV prefix caches across edits.
