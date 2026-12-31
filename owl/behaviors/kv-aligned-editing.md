# KV-Aligned Editing

1. Agent reads or initializes a namespace (`default` or project-specific such as `ocompute`).
2. Agent drafts working notes in the scratchpad with `pad_set(key, content)`, `pad_edit(key, old_text, new_text)`, or `pad_delete(key)`.
3. Each scratchpad mutation validates the register (`pad_edit` fails if `old_text` is missing or ambiguous) and rewrites `scratchpad.json` only. `kv.jsonl` is not touched.
4. Settled facts are sealed with `kv_append(topic, content)` or `pad_promote(key)`.
5. `ctx_view` returns KV entries, the rendered monotonic wire prefix, the prefix SHA-256 prefix, and the current scratchpad map.
