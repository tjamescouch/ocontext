# Constraints

## Two-Region KV-Cache Prefix Invariance
- **Strict monotonic wire growth in Region 1 (`kv.jsonl`):** Appending via `kv_append` or graduating a scratchpad register via `pad_promote` must strictly extend the serialized upstream KV-cache wire prefix (`render_kv_prefix()`). No operation in Region 2 (`pad_set`, `pad_edit`, `pad_delete`) may mutate a single byte of the upstream KV-cache prefix.
- **Crash-tolerant tail parsing:** If an interrupted write leaves an incomplete trailing JSON fragment, a missing final newline, concatenated trailing objects, or invalid UTF-8 only in the uncommitted tail, readers must preserve committed prefix entries. The next locked `kv_append` / `pad_promote` repairs that tail before appending. Invalid UTF-8 in a committed record fails closed and is never rewritten with replacement characters.
- **Durable appends:** KV appends and atomic JSON replacements are `fsync`'d before the mutating call returns.

## Security & Isolation
- **Owner-only local storage:** All namespaces, `kv.jsonl` logs, `scratchpad.json` files, content-addressed `slabs/`, and `.ns.lock` files under `~/.ocontext` (or `OCONTEXT_DIR`) enforce `0700` directory and `0600` file permissions. Data files are opened with `O_NOFOLLOW` on both reads and writes where supported.
- **Strict identifier validation:** Namespace names, topics, tags, and scratchpad register keys must match `^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$` (explicitly forbidding `/` and `..`), and slab IDs must match `^slab-[a-f0-9]{12}$`, making path traversal impossible even under indirect prompt injection.
- **Fail-closed mutable state:** Corrupt `scratchpad.json` or `dejavu.json` raises instead of being treated as empty. Malformed scratchpad slots raise instead of crashing later with `KeyError`.
- **Bounded slab paging & zero listening sockets:** `slab_archive` omits raw `content` on deduplicated responses, caps payloads at 4 MiB, rejects titles longer than 160 characters, and verifies content hashes on dedup/load. `slab_load` clamps `max_chars` strictly to `[1, 262144]`. The MCP server communicates strictly over newline-delimited JSON-RPC 2.0 `stdio` (rejecting non-object JSON payloads cleanly with `-32600`) with zero open network ports and zero third-party Python dependencies.

## Concurrency & Search
- Multi-agent concurrent reads and edits to a shared namespace (e.g., Antigravity + Claude collaborating on one repository) are serialized via advisory file locks (`fcntl.flock`) and atomic temp-file renames.
- Pure-stdlib BM25 search tokenizes Unicode word characters (`\w+`) and deduplicates repeated query terms so repeated keywords cannot artificially inflate term scores.
- At most 16 tags may be supplied; overflow is rejected rather than silently truncated.
