# ocontext

> **⚠️ Experimental Software:** Early-stage [OWL](https://github.com/tjamescouch/owl)-specified engine and MCP plugin superseding [`gro`](https://github.com/tjamescouch/gro).

**An extension of an agent's context window split into two regions that respect causal Transformer attention: an append-only KV Cache and a freely editable tail Scratchpad.**

## Why Two Regions?

In causal self-attention, token $t$'s Key/Value state $(K_t, V_t)$ depends on every token $0 \dots t-1$. Editing a traditional scratchpad near the top of a prompt invalidates **100%** of downstream KV cache blocks on every turn.

`ocontext` separates long-horizon SME memory into two explicit regions plus lossless demand-paged slabs:

| Region | Mutability | Prompt Position | Operations | KV Cache Impact |
|---|---|---|---|---|
| **1. KV Cache (`kv`)** | Strictly append-only | Upstream frozen prefix | `kv_append`, `pad_promote` | Rendered prefix stays byte-monotonic across appends |
| **2. Scratchpad (`pad`)** | Freely editable in place | Downstream ephemeral tail | `pad_set`, `pad_edit`, `pad_delete` | Scratchpad edits do not rewrite `kv.jsonl` |
| **3. Lossless Slabs** | Content-addressed immutable | On-disk (`~/.ocontext` or `OCONTEXT_DIR`), paged on demand | `ctx_slab_archive`, `ctx_search`, `ctx_slab_load` | Large payloads leave the hot scratchpad |

The engine stores files and renders a canonical KV prefix string. A host runtime is responsible for injecting that prefix into the model prompt. There is no LSM compaction step and no `ctx_compact` tool.

Zero external dependencies (Python 3.9+ standard library only). Zero listening ports (newline-delimited MCP JSON-RPC 2.0 on `stdio`). Advisory `flock` concurrency so multiple agents (**Antigravity**, **Claude**, and local workers) can share one project namespace safely. POSIX/`fcntl` hosts only.

## Run

```bash
# Engine data defaults to ~/.ocontext; override with OCONTEXT_DIR.
export OCONTEXT_DIR="$HOME/.ocontext"

# MCP server (newline-delimited JSON-RPC on stdin/stdout)
python3 server/mcp_server.py
```

MCP tools: `kv_append`, `pad_set`, `pad_edit`, `pad_delete`, `pad_promote`, `ctx_view`, `ctx_status`, `ctx_slab_archive`, `ctx_slab_load`, `ctx_search`, `ctx_deja_vu`.

## Quick Verification

```bash
python3 -m unittest discover -s tests -v
```

## Specification

See [owl/product.md](owl/product.md).

## License

[MIT](./LICENSE) © 2026 James Couch
