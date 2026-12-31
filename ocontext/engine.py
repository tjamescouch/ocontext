"""ocontext.engine — Two-region Context Extension: Append-Only KV Cache + Editable Tail Scratchpad."""

from __future__ import annotations

import contextlib
import datetime
import fcntl
import hashlib
import json
import math
import os
_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)
import re
import uuid
from pathlib import Path
from typing import Any, Iterator

IDENT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
SLAB_ID_RE = re.compile(r"^slab-[a-f0-9]{12}$")
TOKEN_RE = re.compile(r"\w+", re.UNICODE)
MAX_VALUE_BYTES = 256 * 1024


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_ident(raw: Any, field: str = "key") -> str:
    val = str(raw or "").strip()
    if not IDENT_RE.fullmatch(val) or ".." in val:
        raise ValueError(
            f"Invalid {field} {raw!r}: use 1-64 letters, digits, '.', '_', or '-' (no '..' or '/')."
        )
    return val


def validate_text(raw: Any, field: str = "value", *, allow_empty: bool = False) -> str:
    if raw is None:
        val = ""
    else:
        val = str(raw)
    if "\x00" in val:
        raise ValueError(f"'{field}' cannot contain NUL bytes.")
    if not allow_empty and not val.strip():
        raise ValueError(f"'{field}' must be non-empty.")
    if len(val.encode("utf-8")) > MAX_VALUE_BYTES:
        raise ValueError(f"'{field}' exceeds {MAX_VALUE_BYTES} bytes; archive large payloads as a slab instead.")
    return val


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _atomic_write_json(path: Path, obj: Any) -> None:
    _ensure_dir(path.parent)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | _NOFOLLOW | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(obj, indent=2, sort_keys=False) + "\n")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(str(tmp), str(path))



def _atomic_write_json_raw_lines(path: Path, raw_text: str) -> None:
    _ensure_dir(path.parent)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | _NOFOLLOW | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(raw_text)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(str(tmp), str(path))


class OContextStore:
    """Manages one namespace containing:
      1. KV Cache (`kv.jsonl`): strictly append-only, prefix-immutable entries (100% KV-cache hit).
      2. Scratchpad (`scratchpad.json`): freely editable in-place tail registers (`set`, `edit`, `delete`, `promote`).
      3. Slabs (`slabs/slab-<hash>.json`): content-addressed lossless pages searchable via BM25.
      4. DejaVu (`dejavu.json`): rolling repeat-action loop detector.
    """

    def __init__(self, namespace: str = "default", root_dir: str | Path | None = None) -> None:
        self.namespace = validate_ident(namespace, "namespace")
        base_root = Path(root_dir or os.environ.get("OCONTEXT_DIR") or (Path.home() / ".ocontext")).expanduser()
        _ensure_dir(base_root)
        self.ns_dir = base_root / self.namespace
        self.slabs_dir = self.ns_dir / "slabs"
        _ensure_dir(self.ns_dir)
        _ensure_dir(self.slabs_dir)
        self.kv_path = self.ns_dir / "kv.jsonl"
        self.pad_path = self.ns_dir / "scratchpad.json"
        self.dejavu_path = self.ns_dir / "dejavu.json"
        self.lock_path = self.ns_dir / ".ns.lock"

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        fd = os.open(str(self.lock_path), os.O_RDWR | os.O_CREAT | _NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    # ------------------------------------------------------------------
    # Region 1: Immutable Append-Only KV Cache (Upstream Prefix)
    # ------------------------------------------------------------------

    def _read_kv_unlocked(self, *, repair_torn_tail: bool = False) -> list[dict[str, Any]]:
        if not self.kv_path.exists():
            return []
        raw_lines = self.kv_path.read_text(encoding="utf-8", errors="replace").splitlines()
        entries: list[dict[str, Any]] = []
        nonempty_idx = [i for i, ln in enumerate(raw_lines) if ln.strip()]
        last_idx = nonempty_idx[-1] if nonempty_idx else -1
        had_torn_tail = False
        for i, line in enumerate(raw_lines):
            s = line.strip()
            if not s:
                continue
            try:
                rec = json.loads(s)
                if isinstance(rec, dict) and "seq" in rec and "topic" in rec and "content" in rec:
                    entries.append(rec)
                elif i == last_idx:
                    had_torn_tail = True
                else:
                    raise ValueError(f"Malformed interior KV record at line {i + 1}")
            except json.JSONDecodeError:
                if i == last_idx:
                    had_torn_tail = True
                else:
                    raise
        if repair_torn_tail and had_torn_tail:
            # Truncate only the uncommitted torn trailing bytes so existing valid prefix bytes stay identical
            valid_blob = "".join(raw_lines[i] + "\n" for i in nonempty_idx[:-1])
            _atomic_write_json_raw_lines(self.kv_path, valid_blob)
        return entries

    def kv_append(self, topic: str, content: str, tags: list[str] | None = None) -> dict[str, Any]:
        """Append an immutable entry to the KV Cache prefix. Never mutates existing prefix bytes."""
        clean_topic = validate_ident(topic, "topic")
        clean_content = validate_text(content, "content")
        clean_tags = [validate_ident(t, "tag").lower() for t in (tags or [])][:16]

        with self._locked():
            existing = self._read_kv_unlocked(repair_torn_tail=True)
            seq = (int(existing[-1]["seq"]) + 1) if existing else 1
            entry = {
                "seq": seq,
                "topic": clean_topic,
                "content": clean_content,
                "tags": clean_tags,
                "ts": _now_iso(),
            }
            fd = os.open(str(self.kv_path), os.O_WRONLY | os.O_CREAT | _NOFOLLOW | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, separators=(",", ":")) + "\n")
            return entry

    def render_kv_prefix(self) -> str:
        """Render the exact canonical upstream KV Cache text block (byte-monotonic across appends!)."""
        with self._locked():
            entries = self._read_kv_unlocked()
        lines: list[str] = [f"=== OCONTEXT KV CACHE [{self.namespace}] ==="]
        for e in entries:
            lines.append(f"[KV #{e['seq']} | {e['topic']}]\n{e['content']}\n")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Region 2: Editable Tail Scratchpad (Downstream Mutable Workspace)
    # ------------------------------------------------------------------

    def _read_pad_unlocked(self) -> dict[str, dict[str, Any]]:
        if not self.pad_path.exists():
            return {}
        try:
            data = json.loads(self.pad_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def pad_set(self, key: str, content: str) -> dict[str, Any]:
        """Create or overwrite a mutable register in the tail Scratchpad."""
        clean_key = validate_ident(key, "key")
        clean_content = validate_text(content, "content", allow_empty=True)
        with self._locked():
            pad = self._read_pad_unlocked()
            prev_rev = int((pad.get(clean_key) or {}).get("rev", 0))
            slot = {
                "key": clean_key,
                "content": clean_content,
                "rev": prev_rev + 1,
                "updated_at": _now_iso(),
            }
            pad[clean_key] = slot
            _atomic_write_json(self.pad_path, pad)
            return slot

    def pad_edit(self, key: str, old_text: str, new_text: str, *, replace_all: bool = False) -> dict[str, Any]:
        """In-place substring edit inside a mutable Scratchpad buffer (zero KV-prefix invalidation)."""
        clean_key = validate_ident(key, "key")
        if not old_text or "\x00" in old_text:
            raise ValueError("'old_text' must be a non-empty string without NUL bytes.")
        clean_new = validate_text(new_text, "new_text", allow_empty=True)

        with self._locked():
            pad = self._read_pad_unlocked()
            if clean_key not in pad:
                raise KeyError(f"Scratchpad key {clean_key!r} does not exist.")
            cur = str(pad[clean_key].get("content", ""))
            occurrences = cur.count(old_text)
            if occurrences == 0:
                raise ValueError(f"'old_text' not found in scratchpad key {clean_key!r}.")
            if occurrences > 1 and not replace_all:
                raise ValueError(
                    f"'old_text' matched {occurrences} times in {clean_key!r}; include more context or set replace_all=True."
                )
            updated = cur.replace(old_text, clean_new) if replace_all else cur.replace(old_text, clean_new, 1)
            if len(updated.encode("utf-8")) > MAX_VALUE_BYTES:
                raise ValueError(f"Edited scratchpad exceeds {MAX_VALUE_BYTES} bytes.")
            slot = {
                "key": clean_key,
                "content": updated,
                "rev": int(pad[clean_key].get("rev", 0)) + 1,
                "updated_at": _now_iso(),
            }
            pad[clean_key] = slot
            _atomic_write_json(self.pad_path, pad)
            return slot

    def pad_delete(self, key: str) -> bool:
        """Delete a key from the mutable tail Scratchpad."""
        clean_key = validate_ident(key, "key")
        with self._locked():
            pad = self._read_pad_unlocked()
            if clean_key not in pad:
                return False
            del pad[clean_key]
            _atomic_write_json(self.pad_path, pad)
            return True

    def pad_promote(self, key: str, *, topic: str | None = None, tags: list[str] | None = None, keep_in_pad: bool = False) -> dict[str, Any]:
        """Graduate a settled Scratchpad buffer into the immutable upstream KV Cache prefix."""
        clean_key = validate_ident(key, "key")
        target_topic = validate_ident(topic or clean_key, "topic")
        clean_tags = [validate_ident(t, "tag").lower() for t in (tags or [])][:16]

        with self._locked():
            pad = self._read_pad_unlocked()
            if clean_key not in pad:
                raise KeyError(f"Scratchpad key {clean_key!r} does not exist.")
            content = validate_text(pad[clean_key].get("content", ""), "content")
            existing = self._read_kv_unlocked(repair_torn_tail=True)
            seq = (int(existing[-1]["seq"]) + 1) if existing else 1
            entry = {
                "seq": seq,
                "topic": target_topic,
                "content": content,
                "tags": clean_tags,
                "promoted_from_pad": clean_key,
                "ts": _now_iso(),
            }
            fd = os.open(str(self.kv_path), os.O_WRONLY | os.O_CREAT | _NOFOLLOW | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, separators=(",", ":")) + "\n")
            if not keep_in_pad:
                del pad[clean_key]
                _atomic_write_json(self.pad_path, pad)
            return entry

    def render_scratchpad_tail(self) -> str:
        """Render the ephemeral downstream Scratchpad block (placed at the uncached tail)."""
        with self._locked():
            pad = self._read_pad_unlocked()
        lines = [f"=== OCONTEXT EDITABLE SCRATCHPAD (TAIL) [{self.namespace}] ==="]
        for k in sorted(pad.keys()):
            slot = pad[k]
            lines.append(f"[PAD {k} (rev {slot['rev']})]\n{slot['content']}\n")
        return "\n".join(lines)

    def view(self) -> dict[str, Any]:
        """Inspect both regions and their KV-cache prefix hash."""
        with self._locked():
            kv_entries = self._read_kv_unlocked()
            pad = self._read_pad_unlocked()
        kv_wire = [f"=== OCONTEXT KV CACHE [{self.namespace}] ==="]
        for e in kv_entries:
            kv_wire.append(f"[KV #{e['seq']} | {e['topic']}]\n{e['content']}\n")
        kv_prefix_str = "\n".join(kv_wire)
        kv_hash = hashlib.sha256(kv_prefix_str.encode("utf-8")).hexdigest()[:16]

        pad_wire = [f"=== OCONTEXT EDITABLE SCRATCHPAD (TAIL) [{self.namespace}] ==="]
        for k in sorted(pad.keys()):
            slot = pad[k]
            pad_wire.append(f"[PAD {k} (rev {slot['rev']})]\n{slot['content']}\n")
        pad_tail_str = "\n".join(pad_wire)

        return {
            "namespace": self.namespace,
            "kv_cache": {
                "entries": kv_entries,
                "count": len(kv_entries),
                "prefix_bytes": len(kv_prefix_str.encode("utf-8")),
                "prefix_sha256_16": kv_hash,
                "wire_prefix": kv_prefix_str,
            },
            "scratchpad": {
                "registers": pad,
                "count": len(pad),
                "tail_bytes": len(pad_tail_str.encode("utf-8")),
                "wire_tail": pad_tail_str,
            },
        }

    # ------------------------------------------------------------------
    # Content-Addressed Lossless Slabs & BM25 Search
    # ------------------------------------------------------------------

    def slab_archive(self, title: str, content: str, tags: list[str] | None = None) -> dict[str, Any]:
        clean_title = validate_text(title, "title")[:160]
        if "\x00" in content or not content.strip():
            raise ValueError("'content' must be non-empty without NUL bytes.")
        raw_bytes = content.encode("utf-8")
        if len(raw_bytes) > 4 * 1024 * 1024:
            raise ValueError("Slab exceeds 4 MiB safety cap.")
        clean_tags = [validate_ident(t, "tag").lower() for t in (tags or [])][:16]
        digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
        slab_id = f"slab-{digest}"
        slab_file = self.slabs_dir / f"{slab_id}.json"

        with self._locked():
            if slab_file.exists():
                existing = json.loads(slab_file.read_text(encoding="utf-8"))
                return {k: v for k, v in existing.items() if k != "content"} | {"deduplicated": True}
            record = {
                "slab_id": slab_id,
                "title": clean_title,
                "tags": clean_tags,
                "bytes": len(raw_bytes),
                "est_tokens": max(1, len(raw_bytes) // 4),
                "created_at": _now_iso(),
                "content": content,
            }
            _atomic_write_json(slab_file, record)
            return {k: v for k, v in record.items() if k != "content"} | {"deduplicated": False}

    def slab_load(self, slab_id: str, *, offset_chars: int = 0, max_chars: int = 32768) -> dict[str, Any]:
        sid = str(slab_id or "").strip()
        if not SLAB_ID_RE.fullmatch(sid):
            raise ValueError(f"Invalid slab_id {slab_id!r} (expected 'slab-<12 hex chars>').")
        slab_file = self.slabs_dir / f"{sid}.json"
        if not slab_file.exists():
            raise FileNotFoundError(f"Slab {sid!r} not found in namespace {self.namespace!r}.")
        record = json.loads(slab_file.read_text(encoding="utf-8"))
        full_text = str(record.get("content", ""))
        start = max(0, int(offset_chars))
        limit = max(1, min(262144, int(max_chars)))
        sliced = full_text[start : start + limit]
        return {
            "slab_id": sid,
            "title": record.get("title", ""),
            "tags": record.get("tags", []),
            "total_chars": len(full_text),
            "offset_chars": start,
            "returned_chars": len(sliced),
            "truncated": (start + limit) < len(full_text),
            "content": sliced,
        }

    def search(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        """Pure-stdlib BM25 search across KV Cache entries, Scratchpad registers, and archived Slabs."""
        q_terms = list(dict.fromkeys(TOKEN_RE.findall((query or "").lower())))
        if not q_terms:
            return []

        docs: list[dict[str, Any]] = []
        with self._locked():
            for e in self._read_kv_unlocked():
                docs.append({
                    "kind": "kv_cache",
                    "id": f"kv#{e['seq']}",
                    "title": e["topic"],
                    "text": f"{e['topic']} {' '.join(e.get('tags', []))} {e['content']}",
                    "preview": e["content"][:200],
                })
            for k, slot in self._read_pad_unlocked().items():
                docs.append({
                    "kind": "scratchpad",
                    "id": f"pad:{k}",
                    "title": k,
                    "text": f"{k} {slot['content']}",
                    "preview": str(slot["content"])[:200],
                })
            for fp in sorted(self.slabs_dir.glob("slab-*.json")):
                try:
                    rec = json.loads(fp.read_text(encoding="utf-8"))
                    docs.append({
                        "kind": "slab",
                        "id": rec["slab_id"],
                        "title": rec.get("title", ""),
                        "text": f"{rec.get('title', '')} {' '.join(rec.get('tags', []))} {rec.get('content', '')}",
                        "preview": str(rec.get("content", ""))[:200],
                    })
                except (OSError, json.JSONDecodeError):
                    continue

        if not docs:
            return []

        tokenized = [TOKEN_RE.findall(d["text"].lower()) for d in docs]
        avg_dl = sum(len(t) for t in tokenized) / max(1, len(tokenized))
        n_docs = len(docs)
        df: dict[str, int] = {}
        for qt in set(q_terms):
            df[qt] = sum(1 for toks in tokenized if qt in toks)

        k1, b = 1.5, 0.75
        scored: list[tuple[float, dict[str, Any]]] = []
        for doc, toks in zip(docs, tokenized):
            if not toks:
                continue
            tf_map: dict[str, int] = {}
            for t in toks:
                tf_map[t] = tf_map.get(t, 0) + 1
            dl = len(toks)
            score = 0.0
            for qt in q_terms:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
                denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
                score += idf * (tf * (k1 + 1.0)) / denom
            if score > 0.0:
                scored.append((
                    score,
                    {
                        "kind": doc["kind"],
                        "id": doc["id"],
                        "title": doc["title"],
                        "score": round(score, 4),
                        "preview": doc["preview"],
                    },
                ))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[: max(1, min(50, int(limit)))]]

    # ------------------------------------------------------------------
    # Interoceptive DejaVu Repeat-Action Sensor
    # ------------------------------------------------------------------

    def check_deja_vu(self, action: str, signature: str, *, threshold: int = 2) -> dict[str, Any]:
        act = validate_ident(action, "action")
        sig_hash = hashlib.sha256(str(signature or "").encode("utf-8")).hexdigest()[:16]
        compound = f"{act}:{sig_hash}"

        with self._locked():
            table: dict[str, Any] = {}
            if self.dejavu_path.exists():
                try:
                    table = json.loads(self.dejavu_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    table = {}
            rec = table.get(compound) or {"count": 0, "preview": str(signature)[:100]}
            rec["count"] = int(rec.get("count", 0)) + 1
            rec["last_seen"] = _now_iso()
            table[compound] = rec
            # Bound table size to 200 most recent keys
            if len(table) > 200:
                oldest = sorted(table.keys(), key=lambda k: table[k].get("last_seen", ""))[: len(table) - 200]
                for ok in oldest:
                    del table[ok]
            _atomic_write_json(self.dejavu_path, table)

        count = int(rec["count"])
        return {
            "action": act,
            "signature_hash": sig_hash,
            "count": count,
            "deja_vu_warning": count >= max(2, int(threshold)),
            "preview": rec["preview"],
        }

    def status(self) -> dict[str, Any]:
        snap = self.view()
        slab_count = len(list(self.slabs_dir.glob("slab-*.json")))
        return {
            "namespace": self.namespace,
            "kv_entries": snap["kv_cache"]["count"],
            "kv_prefix_bytes": snap["kv_cache"]["prefix_bytes"],
            "kv_prefix_sha256_16": snap["kv_cache"]["prefix_sha256_16"],
            "scratchpad_registers": snap["scratchpad"]["count"],
            "scratchpad_tail_bytes": snap["scratchpad"]["tail_bytes"],
            "archived_slabs": slab_count,
        }
