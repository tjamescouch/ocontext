# KV Cache and Scratchpad

Two-region register store: an append-only KV log plus a freely editable scratchpad map. The historical filename `lsm-scratchpad.md` is retained for existing links; the implementation is **not** an LSM tree and has no generation counter, `frozen_base`, or compaction.

## State
- `kv.jsonl`: newline-delimited JSON records `{seq, topic, content, tags, ts}` and optional `promoted_from_pad`. Sequence numbers start at 1 and increase by one per successful append/promote.
- `scratchpad.json`: object mapping register key → `{key, content, rev, updated_at}`.
- Rendered KV wire prefix (`render_kv_prefix()`): a canonical text block built from committed KV records. Scratchpad edits do not change this block. Appends and promotions extend it.

## Capabilities
- `kv_append(topic, content, tags?)` appends one immutable KV record.
- `pad_set(key, content)`, `pad_edit(key, old_text, new_text)`, and `pad_delete(key)` mutate only the scratchpad.
- `pad_promote(key, topic?, tags?, keep_in_pad?)` copies a non-empty scratchpad register onto the KV log. If the last KV record is already a promotion of the same key and content, a retry finishes the pad delete without appending a duplicate.
- `view()` / `status()` inspect both regions. `status()` reports KV prefix bytes/hash, scratchpad counts, and archived slab count.

## Interfaces
- **exposes:** `kv_append`, `pad_set`, `pad_edit`, `pad_delete`, `pad_promote`, `render_kv_prefix`, `render_scratchpad_tail`, `view`, `status`.
- **depends on:** [slab-pager](slab-pager.md) for optional archival of large payloads.

## Invariants
- Scratchpad mutations do not change `kv.jsonl` or `render_kv_prefix()`.
- `render_kv_prefix()` after an append/promote starts with the exact UTF-8 bytes of the previous prefix.
- Readers ignore an incomplete trailing KV fragment. The next locked `kv_append` / `pad_promote` repairs a torn tail, restores a missing final newline, and splits concatenated trailing objects so committed history is not dropped.
- Corrupt `scratchpad.json` fails closed; it is not treated as an empty pad.
