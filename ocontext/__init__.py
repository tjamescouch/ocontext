"""ocontext — Two-region Context Extension (Append-Only KV Cache + Editable Tail Scratchpad)."""

from .engine import OContextStore, validate_ident, validate_text

__all__ = ["OContextStore", "validate_ident", "validate_text"]
