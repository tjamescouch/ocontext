# ocontext

> **⚠️ Deprecated:** ocontext does not work. It is deprecated, and there is no replacement yet. Do not use it.

> **⚠️ Experimental Software:** Early-stage [OWL](https://github.com/tjamescouch/owl)-specified engine and MCP plugin superseding [`gro`](https://github.com/tjamescouch/gro).

**An extension of an agent's context window split into two regions that respect causal Transformer attention: an append-only KV Cache and a freely editable tail Scratchpad.**

## Why Two Regions?

In causal self-attention, token $t$'s Key/Value state $(K_t, V_t)$ depends on every token $0 \dots t-1$. Editing a traditional scratchpad near the top of a prompt invalidates **100%** of downstream KV cache blocks on every turn.

`ocontext` separates long-horizon SME memory into two explicit regions plus lossless demand-paged slabs:

| Region | Mutability | Prompt Position | Operations | KV Cache Impact |
|---|---|---|---|---|
| **1. KV Cache (`kv`)** | Strictly append-only | Upstream frozen prefix | `kv_append`, `pad_promote` | **0 bytes invalidated** (`prefix(t)` is an exact byte prefix of `prefix(t+1)`) |
| **2. Scratchpad (`pad`)** | Freely editable in place | Downstream ephemeral tail | `pad_set`, `pad_edit`, `pad_delete` | **0 upstream KV blocks invalidated** |
| **3. Lossless Slabs** | Content-addressed immutable | On-disk (`~/.ocontext`), paged on demand | `ctx_slab_archive`, `ctx_search`, `ctx_slab_load` | Keeps hot context `O(1)` across compactions |

Zero external dependencies (Python 3.9+ standard library only). Zero listening ports (`stdio` MCP JSON-RPC 2.0). Advisory `flock` concurrency so multiple agents (**Antigravity**, **Claude**, and local workers) can share one project namespace safely.

## Quick Verification

```bash
python3 -m unittest discover -s tests -v
```

## Specification

See [owl/product.md](owl/product.md).

## License

[MIT](./LICENSE) © 2026 James Couch
