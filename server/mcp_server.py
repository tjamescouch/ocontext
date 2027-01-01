#!/usr/bin/env python3
"""ocontext MCP Server — Two-region Context Extension (Append-Only KV Cache + Editable Tail Scratchpad).

Zero external dependencies (Python 3.9+ stdlib only). Zero open network ports.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

_ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from ocontext.engine import OContextStore  # noqa: E402

SERVER_NAME = "ocontext"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"


def _store(args: dict[str, Any]) -> OContextStore:
    return OContextStore(namespace=str(args.get("namespace") or "default"))


def _require_str(args: dict[str, Any], field: str, *, allow_empty: bool = False) -> str:
    if field not in args:
        raise ValueError(f"Missing required argument '{field}'.")
    val = args[field]
    if not isinstance(val, str):
        raise ValueError(f"'{field}' must be a string.")
    if not allow_empty and field != "content" and not val and field in {"topic", "key", "query", "slab_id", "action", "title", "old_text"}:
        raise ValueError(f"'{field}' must be a non-empty string.")
    return val


def _optional_str(args: dict[str, Any], field: str) -> str | None:
    if field not in args or args[field] is None:
        return None
    val = args[field]
    if not isinstance(val, str):
        raise ValueError(f"'{field}' must be a string.")
    return val


def _optional_bool(args: dict[str, Any], field: str, default: bool = False) -> bool:
    if field not in args or args[field] is None:
        return default
    val = args[field]
    if not isinstance(val, bool):
        raise ValueError(f"'{field}' must be a boolean.")
    return val


def _optional_int(args: dict[str, Any], field: str, default: int) -> int:
    if field not in args or args[field] is None:
        return default
    val = args[field]
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"'{field}' must be an integer.")
    return val


def _optional_tags(args: dict[str, Any]) -> list[str] | None:
    if "tags" not in args or args["tags"] is None:
        return None
    tags = args["tags"]
    if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
        raise ValueError("'tags' must be an array of strings.")
    return tags


# ---------------------------------------------------------------------------
# Tool Implementations
# ---------------------------------------------------------------------------

def tool_kv_append(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    entry = s.kv_append(
        topic=_require_str(args, "topic"),
        content=_require_str(args, "content"),
        tags=_optional_tags(args),
    )
    st = s.status()
    return {"status": "appended", "entry": entry, "kv_prefix_sha256_16": st["kv_prefix_sha256_16"]}


def tool_pad_set(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    slot = s.pad_set(key=_require_str(args, "key"), content=_require_str(args, "content", allow_empty=True))
    return {"status": "set", "namespace": s.namespace, "slot": slot}


def tool_pad_edit(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    slot = s.pad_edit(
        key=_require_str(args, "key"),
        old_text=_require_str(args, "old_text"),
        new_text=_require_str(args, "new_text", allow_empty=True),
        replace_all=_optional_bool(args, "replace_all", False),
    )
    return {"status": "edited", "namespace": s.namespace, "slot": slot}


def tool_pad_delete(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    key = _require_str(args, "key")
    deleted = s.pad_delete(key=key)
    return {"status": "deleted" if deleted else "not_found", "namespace": s.namespace, "key": key}


def tool_pad_promote(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    entry = s.pad_promote(
        key=_require_str(args, "key"),
        topic=_optional_str(args, "topic"),
        tags=_optional_tags(args),
        keep_in_pad=_optional_bool(args, "keep_in_pad", False),
    )
    st = s.status()
    return {"status": "promoted", "entry": entry, "kv_prefix_sha256_16": st["kv_prefix_sha256_16"]}


def tool_ctx_view(args: dict[str, Any]) -> dict[str, Any]:
    return _store(args).view()


def tool_ctx_status(args: dict[str, Any]) -> dict[str, Any]:
    return _store(args).status()


def tool_ctx_slab_archive(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    rec = s.slab_archive(
        title=_require_str(args, "title"),
        content=_require_str(args, "content"),
        tags=_optional_tags(args),
    )
    return {"namespace": s.namespace, **rec}


def tool_ctx_slab_load(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    return s.slab_load(
        slab_id=_require_str(args, "slab_id"),
        offset_chars=_optional_int(args, "offset_chars", 0),
        max_chars=_optional_int(args, "max_chars", 32768),
    )


def tool_ctx_search(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    hits = s.search(query=_require_str(args, "query"), limit=_optional_int(args, "limit", 10))
    return {"namespace": s.namespace, "count": len(hits), "results": hits}


def tool_ctx_deja_vu(args: dict[str, Any]) -> dict[str, Any]:
    s = _store(args)
    return s.check_deja_vu(
        action=_require_str(args, "action"),
        signature=_require_str(args, "signature", allow_empty=True),
        threshold=_optional_int(args, "threshold", 2),
    )


# ---------------------------------------------------------------------------
# Tool Definitions & Annotations
# ---------------------------------------------------------------------------

_RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUT = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
_IDEM = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "kv_append",
        "description": "Append a verified, immutable entry to the upstream KV Cache prefix (never mutates existing prefix bytes, preserving 100% Transformer KV cache hits).",
        "annotations": _MUT,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "description": "Context namespace (default 'default')."},
                "topic": {"type": "string", "description": "Short topic slug (e.g., 'invariants', 'api-contract')."},
                "content": {"type": "string", "description": "Immutable content to seal into the KV Cache prefix."},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "Optional tags."},
            },
            "required": ["topic", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pad_set",
        "description": "Create or overwrite a named register in the mutable downstream Scratchpad tail (zero upstream KV-prefix invalidation).",
        "annotations": _IDEM,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "key": {"type": "string", "description": "Scratchpad register key (e.g., 'hypothesis', 'todo')."},
                "content": {"type": "string", "description": "Register text content."},
            },
            "required": ["key", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pad_edit",
        "description": "Edit an existing mutable Scratchpad register in place by exact substring replacement without touching the KV Cache prefix.",
        "annotations": _MUT,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "key": {"type": "string"},
                "old_text": {"type": "string", "description": "Exact substring in the Scratchpad register to replace."},
                "new_text": {"type": "string", "description": "Replacement text."},
                "replace_all": {"type": "boolean", "description": "Replace all occurrences instead of requiring uniqueness."},
            },
            "required": ["key", "old_text", "new_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pad_delete",
        "description": "Delete a stale register from the mutable Scratchpad tail.",
        "annotations": _IDEM,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "key": {"type": "string"},
            },
            "required": ["key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pad_promote",
        "description": "Graduate a settled Scratchpad register out of the mutable tail and append it permanently onto the immutable KV Cache prefix.",
        "annotations": _MUT,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "key": {"type": "string", "description": "Scratchpad key to promote."},
                "topic": {"type": "string", "description": "Optional KV topic override (defaults to key)."},
                "tags": {"type": "array", "items": {"type": "string"}},
                "keep_in_pad": {"type": "boolean", "description": "Keep copy in Scratchpad after promoting (default false)."},
            },
            "required": ["key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_view",
        "description": "View both regions of an ocontext namespace: the immutable KV Cache prefix (with SHA-256 prefix hash) and the editable tail Scratchpad.",
        "annotations": _RO,
        "inputSchema": {
            "type": "object",
            "properties": {"namespace": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_status",
        "description": "Inspect KV Cache prefix byte size, SHA-256 prefix stability hash, Scratchpad register count, and archived lossless slab count.",
        "annotations": _RO,
        "inputSchema": {
            "type": "object",
            "properties": {"namespace": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_slab_archive",
        "description": "Archive large verbatim transcripts, diffs, or logs into a deduplicated, content-addressed lossless disk slab ('slab-<hash>').",
        "annotations": _IDEM,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_slab_load",
        "description": "Demand-page a lossless disk slab verbatim by its content-addressed ID ('slab-<12 hex chars>').",
        "annotations": _RO,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "slab_id": {"type": "string"},
                "offset_chars": {"type": "integer"},
                "max_chars": {"type": "integer"},
            },
            "required": ["slab_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_search",
        "description": "BM25 lexical search across KV Cache entries, editable Scratchpad registers, and archived lossless Slabs.",
        "annotations": _RO,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ctx_deja_vu",
        "description": "Interoceptive repeat-action sensor: record an action/query signature and warn when the agent is repeating itself.",
        "annotations": _MUT,
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "action": {"type": "string"},
                "signature": {"type": "string"},
                "threshold": {"type": "integer"},
            },
            "required": ["action", "signature"],
            "additionalProperties": False,
        },
    },
]

TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "kv_append": tool_kv_append,
    "pad_set": tool_pad_set,
    "pad_edit": tool_pad_edit,
    "pad_delete": tool_pad_delete,
    "pad_promote": tool_pad_promote,
    "ctx_view": tool_ctx_view,
    "ctx_status": tool_ctx_status,
    "ctx_slab_archive": tool_ctx_slab_archive,
    "ctx_slab_load": tool_ctx_slab_load,
    "ctx_search": tool_ctx_search,
    "ctx_deja_vu": tool_ctx_deja_vu,
}


def _invalid_request(req_id: Any = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32600, "message": "Invalid Request"}}


def _handle_rpc(req: Any) -> dict[str, Any] | None:
    if not isinstance(req, dict):
        return _invalid_request(None)
    req_id = req.get("id")
    if req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return _invalid_request(req_id if "id" in req else None)
    method = req.get("method")
    params = req.get("params") if "params" in req else {}
    if params is None:
        params = {}

    if method == "notifications/initialized" or req_id is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        client_ver = params.get("protocolVersion") if isinstance(params, dict) else None
        ver = client_ver if isinstance(client_ver, str) and client_ver else DEFAULT_PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        args = (params.get("arguments") or {}) if isinstance(params, dict) else {}
        if name not in TOOL_HANDLERS:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        try:
            out = TOOL_HANDLERS[name](args if isinstance(args, dict) else {})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(out, indent=2)}], "isError": False},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        try:
            resp = _handle_rpc(req)
        except Exception as exc:
            req_id = req.get("id") if isinstance(req, dict) else None
            resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": f"Internal error: {exc}"}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp, separators=(",", ":")) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
