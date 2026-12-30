# Slab Pager

Content-addressed lossless archive, BM25 lexical search index, and `DejaVu` interoceptive repeat-action tracker.

## State
- Immutable content-addressed disk slabs `slab-<sha256[:12]>.json` storing raw verbatim text, title, tags, creation timestamp, and byte/token estimates.
- Rolling `DejaVu` action signature ring tracking `(action_name, args_hash) -> count` within the active namespace.

## Capabilities
- Archive arbitrary raw context (superseded scratchpad generations, long stack traces, design transcripts, or file diffs) into deduplicated immutable slabs (`archive_slab`).
- Demand-page slabs back verbatim by ID (`load_slab`), with optional line/character windowing.
- Search across both live materialized registers and archived slabs using pure-stdlib BM25 lexical scoring and tag filtering (`search`).
- Record and query repeated action/query signatures (`check_deja_vu`) so long-horizon agents detect loops before wasting turns.

## Interfaces
- **exposes:** `archive_slab`, `load_slab`, `list_slabs`, `search`, `check_deja_vu`.
- **depends on:** Python standard library only.

## Invariants
- Identical content archived twice yields the same `slab_id` without duplicating storage.
- Slab lookups reject any ID outside `^slab-[a-f0-9]{12}$`.
