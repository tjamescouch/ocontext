# ocontext

An agent context extension split explicitly into **two regions** matching how causal Transformer attention actually works:

1. **The KV Cache (`kv` — Immutable, Append-Only Prefix):**
   - Verified facts, architectural invariants, and settled decisions append monotonically (`kv_append`).
   - Not a single byte of the `kv` region ever mutates in place, guaranteeing **100% hardware KV prefix-cache reuse** across turns (`prefix(t)` is always an exact byte prefix of `prefix(t+1)`).
2. **The Scratchpad (`pad` — Freely Editable Tail):**
   - Named working buffers (`pad_set`, `pad_edit`, `pad_delete`) positioned strictly **downstream** at the ephemeral tail after the KV cache breakpoint.
   - Agents freely rewrite, patch, and delete scratchpad notes in place without ever invalidating a single upstream token in the `kv` cache.
   - **`pad_promote(key)`:** Graduates a settled scratchpad buffer out of the mutable tail and appends it cleanly onto the immutable `kv` prefix.

Heavy raw transcripts, diffs, and logs archive into content-addressed **lossless disk slabs** (`slab-<sha256[:12]>`) searchable via pure-stdlib BM25 (`ctx_search`) and pageable on demand (`ctx_slab_load`).

Supersedes [`gro`](https://github.com/tjamescouch/gro) as a lightweight, zero-dependency Python 3.9+ engine and MCP plugin mountable by **Antigravity**, **Claude**, and local runtimes.

## Components
- [kv-and-scratchpad](components/lsm-scratchpad.md)
- [slab-pager](components/slab-pager.md)
- [mcp-server](components/mcp-server.md)

## Behaviors
- [kv-aligned-editing](behaviors/kv-aligned-editing.md)
- [compaction-and-paging](behaviors/compaction-and-paging.md)

## Constraints
- [constraints](constraints.md)
