# Constraints

## KV-Cache Prefix Invariance
- **Strict monotonic wire growth within a generation:** Within any generation $G$, applying `ctx_set`, `ctx_patch`, or `ctx_delete` must never mutate any byte of `frozen_base` or any previously emitted delta entry $\Delta_1 \dots \Delta_{k-1}$. The serialized wire prefix at step $k-1$ must remain an exact byte prefix of step $k$.
- **Explicit compaction boundary:** Prefix replacement occurs exclusively on explicit `ctx_compact` (or watermark auto-compaction), advancing $G \to G+1$ atomically.

## Security & Isolation
- **Owner-only local storage:** All namespaces, delta logs, slabs, and locks under `~/.ocontext` (or `OCONTEXT_DIR`) must enforce `0700` directory and `0600` file permissions with `O_NOFOLLOW` where supported.
- **Strict identifier validation:** Namespace names, register keys, and slab IDs must match strict allowlist regexes (`^[a-zA-Z0-9][a-zA-Z0-9._/-]{0,63}$` with zero `..` segments or leading slashes) to make path traversal impossible even under indirect prompt injection.
- **Zero listening sockets & zero secrets:** The MCP server communicates strictly over JSON-RPC 2.0 `stdio` with zero open network ports and zero external Python dependencies (Python 3.9+ stdlib only).

## Concurrency
- Multi-agent concurrent reads and edits to a shared namespace (e.g., Antigravity + Claude collaborating on one repo) must be serialized safely via advisory file locks (`fcntl.flock`) and atomic temp-file renames.
