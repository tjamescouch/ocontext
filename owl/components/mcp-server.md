# MCP Server

Zero-dependency JSON-RPC 2.0 `stdio` Model Context Protocol server and plugin bundle exposing `ocontext` to Antigravity, Claude Desktop, Claude Code, and custom runtimes.

## State
- Lazy per-namespace `OContextStore` handles rooted at `~/.ocontext` (overridable via `OCONTEXT_DIR`).

## Capabilities
- Expose 10 annotated MCP tools:
  - `ctx_set`, `ctx_patch`, `ctx_delete` (append-only KV-aligned register edits)
  - `ctx_view`, `ctx_status`, `ctx_compact` (inspection, prefix telemetry, and LSM generation rollover)
  - `ctx_slab_archive`, `ctx_slab_load`, `ctx_search` (lossless demand paging and BM25 search)
  - `ctx_deja_vu` (repeat-action loop sensor)
- Support both `Content-Length` framed and newline-delimited JSON-RPC 2.0 `stdio` transports.

## Interfaces
- **exposes:** MCP `2024-11-05` `stdio` tools and Antigravity `.gemini-plugin/plugin.json` + `skills/ocontext/SKILL.md`.
- **depends on:** [lsm-scratchpad](lsm-scratchpad.md) and [slab-pager](slab-pager.md).

## Invariants
- Every tool carries accurate `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint: false` annotations.
