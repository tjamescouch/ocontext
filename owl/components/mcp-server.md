# MCP Server

Zero-dependency JSON-RPC 2.0 `stdio` Model Context Protocol server and plugin bundle exposing `ocontext` to Antigravity, Claude Desktop, Claude Code, and custom runtimes.

## State
- Per-call `OContextStore` handles rooted at `~/.ocontext` (overridable via `OCONTEXT_DIR`).

## Capabilities
- Expose 11 annotated MCP tools:
  - `kv_append`, `pad_promote` (append-only KV Cache writes)
  - `pad_set`, `pad_edit`, `pad_delete` (mutable scratchpad tail)
  - `ctx_view`, `ctx_status` (inspection and prefix telemetry)
  - `ctx_slab_archive`, `ctx_slab_load`, `ctx_search` (lossless demand paging and BM25 search)
  - `ctx_deja_vu` (repeat-action loop sensor)
- Speak newline-delimited JSON-RPC 2.0 on `stdio`, matching MCP `2024-11-05`. Content-Length / LSP framing is not implemented.
- Reject non-object JSON payloads with `-32600` and keep the process alive for later requests.

## Interfaces
- **exposes:** MCP `2024-11-05` `stdio` tools and Antigravity `.gemini-plugin/plugin.json` + `skills/ocontext/SKILL.md`.
- **depends on:** [lsm-scratchpad](lsm-scratchpad.md) and [slab-pager](slab-pager.md).

## Invariants
- Every tool carries `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint: false` annotations.
- Tool handlers require schema types: strings for text fields, booleans for flags, integers for numeric options.
- There is no `ctx_set`, `ctx_patch`, `ctx_delete`, or `ctx_compact` tool.
