# LSM Scratchpad

Editable key-value register bank backed by an immutable base snapshot ($B_G$) and an append-only write-ahead delta log ($\Delta$).

## State
- Generation counter $G \ge 0$ and immutable base dictionary $B_G: \text{Key} \to \text{Text}$, with deterministic SHA-256 `base_hash`.
- Ordered delta log $\Delta = [\delta_1, \dots, \delta_k]$ where each $\delta_i \in \{\text{SET}(k, v), \text{PATCH}(k, \text{old}, \text{new}), \text{DEL}(k)\}$ carries a monotonic sequence number `seq`.

## Capabilities
- Apply `set(key, value)`, `patch(key, old_text, new_text)`, and `delete(key)` by validating against the current materialized state $M = B_G \oplus \Delta$ and appending one immutable delta record to $\Delta$.
- Render two dual representations:
  1. **KV-Aligned Wire Prefix (`render_kv_wire`):** Canonical immutable `FROZEN_BASE[G]` block followed by append-only `DELTA[seq]` lines—guaranteed byte-prefix-monotonic across turns within generation $G$.
  2. **Materialized View (`materialize`):** Clean folded key-value map $M$ with tombstones and superseded edits already collapsed.
- Compact $B_G \oplus \Delta \to B_{G+1}$ (`compact`), resetting $\Delta = []$ and recording compaction savings.

## Interfaces
- **exposes:** `set`, `patch`, `delete`, `get`, `materialize`, `render_kv_wire`, `compact`, `status`.
- **depends on:** [slab-pager](slab-pager.md) to archive pre-compaction generation snapshots losslessly.

## Invariants
- `materialize(B_G, Δ)` after `compact()` equals `materialize(B_{G+1}, [])` bit-for-bit.
- `render_kv_wire` at sequence $k$ starts with the exact UTF-8 byte sequence of `render_kv_wire` at sequence $k-1$ for all $k$ within generation $G$.
