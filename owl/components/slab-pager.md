# Slab Pager

Content-addressed lossless archive, BM25 lexical search index, and `DejaVu` repeat-action tracker.

## State
- Immutable content-addressed disk slabs `slab-<sha256[:12]>.json` storing raw verbatim text, title, tags, creation timestamp, and byte/token estimates.
- Rolling `DejaVu` action signature table tracking `(action_name, args_hash) -> count` within the active namespace, bounded to 200 keys.

## Capabilities
- Archive raw context into deduplicated slabs (`slab_archive` / MCP `ctx_slab_archive`). Dedup verifies that the stored content still hashes to the slab id and matches the requested payload.
- Demand-page slabs by ID (`slab_load` / MCP `ctx_slab_load`), with character offset/windowing (`offset_chars`, `max_chars` clamped to `[1, 262144]`).
- Search KV entries, scratchpad registers, and slabs with pure-stdlib BM25 (`search` / MCP `ctx_search`). There is no tag-filter argument and no `list_slabs` API.
- Record repeated action/query signatures (`check_deja_vu` / MCP `ctx_deja_vu`).

## Interfaces
- **exposes:** `slab_archive`, `slab_load`, `search`, `check_deja_vu`.
- **depends on:** Python standard library only.

## Invariants
- Identical content archived twice yields the same `slab_id` without duplicating storage, after an integrity check of the existing file.
- Slab lookups reject any ID outside `^slab-[a-f0-9]{12}$`.
- Load and search recompute `sha256(content)[:12]` and refuse a slab whose bytes no longer match its id.
- Corrupt `dejavu.json` fails closed rather than resetting counts.
