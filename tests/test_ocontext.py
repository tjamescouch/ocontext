import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ocontext import OContextStore  # noqa: E402


class OContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OContextStore(namespace="ocompute_dev", root_dir=self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_kv_prefix_byte_invariance_under_scratchpad_edits_and_promotion(self) -> None:
        """Editing the Scratchpad 20 times must change 0 bytes of the KV Cache prefix,
        and promoting/appending to the KV Cache must strictly extend the prior byte prefix."""
        self.store.kv_append("arch", "Four backends: laptop, mac-studio, fpga, colab.")
        prefix_1 = self.store.render_kv_prefix().encode("utf-8")
        hash_1 = self.store.status()["kv_prefix_sha256_16"]

        # Perform heavy in-place Scratchpad mutations (set, edit, delete)
        self.store.pad_set("hypothesis", "Suspect cache miss in system[2] due to clock.")
        self.store.pad_edit("hypothesis", "clock.", "every-turn TemporalSource polling.")
        self.store.pad_set("scratch_temp", "discard me")
        self.store.pad_delete("scratch_temp")

        # KV prefix must be 100% unchanged
        self.assertEqual(self.store.render_kv_prefix().encode("utf-8"), prefix_1)
        self.assertEqual(self.store.status()["kv_prefix_sha256_16"], hash_1)

        # Promote settled scratchpad note into KV Cache: new prefix MUST start with prefix_1!
        self.store.pad_promote("hypothesis", topic="kv_cache_finding", tags=["perf", "caching"])
        prefix_2 = self.store.render_kv_prefix().encode("utf-8")
        self.assertTrue(prefix_2.startswith(prefix_1))
        self.assertGreater(len(prefix_2), len(prefix_1))
        self.assertEqual(self.store.status()["scratchpad_registers"], 0)

        # Append another KV fact: prefix_3 MUST start with prefix_2!
        self.store.kv_append("fpga", "CMSIS-DAP board locked via flock.")
        prefix_3 = self.store.render_kv_prefix().encode("utf-8")
        self.assertTrue(prefix_3.startswith(prefix_2))

    def test_lossless_slabs_bm25_search_and_deja_vu(self) -> None:
        self.store.kv_append("ieee_verilog", "IEEE 1364-2005 Clause 5.2.1 bit-select bounds.")
        self.store.pad_set("active_task", " calibrating Heston SLV vol-of-vol xi bounds ")
        slab = self.store.slab_archive(
            title="Full gro audit log",
            content="StreamMarkerParser maskCodeSpans chunk boundary regression on fenced blocks.",
            tags=["audit", "gro"],
        )
        self.assertFalse(slab["deduplicated"])
        dup = self.store.slab_archive(
            title="Duplicate title",
            content="StreamMarkerParser maskCodeSpans chunk boundary regression on fenced blocks.",
        )
        self.assertTrue(dup["deduplicated"])
        self.assertEqual(slab["slab_id"], dup["slab_id"])

        loaded = self.store.slab_load(slab["slab_id"])
        self.assertIn("maskCodeSpans", loaded["content"])

        hits = self.store.search("maskCodeSpans fenced")
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], slab["slab_id"])

        dv1 = self.store.check_deja_vu("grep", "maskCodeSpans src/")
        self.assertFalse(dv1["deja_vu_warning"])
        dv2 = self.store.check_deja_vu("grep", "maskCodeSpans src/")
        self.assertTrue(dv2["deja_vu_warning"])

    def test_path_traversal_and_injection_rejected(self) -> None:
        with self.assertRaises(ValueError):
            OContextStore(namespace="../escape", root_dir=self._tmp.name)
        with self.assertRaises(ValueError):
            self.store.pad_set("../../etc/passwd", "nope")
        with self.assertRaises(ValueError):
            self.store.slab_load("../../package")

    def test_mcp_stdio_protocol_roundtrip(self) -> None:
        server_script = ROOT / "server" / "mcp_server.py"
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "pad_set",
                    "arguments": {"namespace": "mcp_test", "key": "note", "content": "hello world"},
                },
            },
        ]
        env = {"PATH": "/usr/bin:/bin", "OCONTEXT_DIR": self._tmp.name}
        proc = subprocess.run(
            [sys.executable, str(server_script)],
            input="\n".join(json.dumps(r) for r in reqs) + "\n",
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "ocontext")
        self.assertEqual(len(lines[1]["result"]["tools"]), 11)
        self.assertFalse(lines[2]["result"]["isError"])



    def test_torn_kv_tail_resilience_and_small_slab_slice_and_unicode_bm25(self) -> None:
        self.store.kv_append("ito_lemma", "Itô calculus drift α_1 and Fiedler λ_2 spectral bound.")
        prefix_valid = self.store.render_kv_prefix()

        # Simulate mid-write crash appending a torn JSON fragment to kv.jsonl
        with self.store.kv_path.open("a", encoding="utf-8") as f:
            f.write('{"seq":2,"topic":"broken_write","content":"unterminated')

        # Reader must tolerate torn trailing line and preserve exact committed prefix!
        self.assertEqual(self.store.render_kv_prefix(), prefix_valid)
        self.assertEqual(self.store.status()["kv_entries"], 1)

        # Next kv_append repairs torn tail cleanly and assigns seq=2
        e2 = self.store.kv_append("after_crash", "Recovered cleanly with Freivalds check.")
        self.assertEqual(e2["seq"], 2)
        self.assertEqual(self.store.status()["kv_entries"], 2)

        # slab_load honors small max_chars < 256 (clamped to [1, 262144])
        slab = self.store.slab_archive("Unicode Slab", "0123456789abcdefghijklmnopqrstuvwxyz")
        sliced = self.store.slab_load(slab["slab_id"], offset_chars=4, max_chars=10)
        self.assertEqual(sliced["content"], "456789abcd")
        self.assertEqual(sliced["returned_chars"], 10)
        self.assertTrue(sliced["truncated"])

        # Unicode BM25 + deduplicated query terms: repeating query token must give identical score
        h_single = self.store.search("Itô λ_2")
        h_dup = self.store.search("Itô Itô Itô λ_2 λ_2")
        self.assertGreaterEqual(len(h_single), 1)
        self.assertEqual(h_single[0]["id"], "kv#1")
        self.assertEqual(h_single[0]["score"], h_dup[0]["score"])

    def _mcp(self, payload: str) -> subprocess.CompletedProcess[str]:
        server_script = ROOT / "server" / "mcp_server.py"
        env = {"PATH": "/usr/bin:/bin", "OCONTEXT_DIR": self._tmp.name}
        return subprocess.run(
            [sys.executable, str(server_script)],
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )

    def test_kv_missing_newline_does_not_erase_history(self) -> None:
        self.store.kv_append("t1", "FIRST_COMMITTED_FACT")
        raw = self.store.kv_path.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.store.kv_path.write_bytes(raw.rstrip(b"\n"))

        self.assertEqual(self.store.status()["kv_entries"], 1)
        self.assertIn("FIRST_COMMITTED_FACT", self.store.render_kv_prefix())

        e2 = self.store.kv_append("t2", "SECOND")
        self.assertEqual(e2["seq"], 2)
        self.assertEqual(self.store.status()["kv_entries"], 2)
        prefix = self.store.render_kv_prefix()
        self.assertIn("FIRST_COMMITTED_FACT", prefix)
        self.assertIn("SECOND", prefix)

        e3 = self.store.kv_append("t3", "THIRD")
        self.assertEqual(e3["seq"], 3)
        self.assertEqual(self.store.status()["kv_entries"], 3)
        self.assertTrue(self.store.kv_path.read_bytes().endswith(b"\n"))
        file_text = self.store.kv_path.read_text(encoding="utf-8")
        self.assertIn("FIRST_COMMITTED_FACT", file_text)
        self.assertIn("SECOND", file_text)
        self.assertIn("THIRD", file_text)

    def test_kv_concatenated_objects_are_recovered(self) -> None:
        self.store.kv_append("t1", "alpha")
        line1 = self.store.kv_path.read_text(encoding="utf-8").strip()
        rec2 = {"seq": 2, "topic": "t2", "content": "beta", "tags": [], "ts": "x"}
        self.store.kv_path.write_text(line1 + json.dumps(rec2, separators=(",", ":")) + "\n", encoding="utf-8")

        self.assertEqual(self.store.status()["kv_entries"], 2)
        e3 = self.store.kv_append("t3", "gamma")
        self.assertEqual(e3["seq"], 3)
        contents = [e["content"] for e in self.store.view()["kv_cache"]["entries"]]
        self.assertEqual(contents, ["alpha", "beta", "gamma"])

    def test_mcp_non_object_jsonrpc_rejected_without_crash(self) -> None:
        proc = self._mcp('[]\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines()]
        self.assertEqual(lines[0]["error"]["code"], -32600)
        self.assertEqual(lines[1]["id"], 1)
        self.assertEqual(lines[1]["result"], {})

        for payload in ("null\n", "42\n", '"hi"\n'):
            proc = self._mcp(payload)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            err = json.loads(proc.stdout.strip().splitlines()[0])
            self.assertEqual(err["error"]["code"], -32600)

    def test_corrupt_scratchpad_fails_closed_without_wipe(self) -> None:
        self.store.pad_set("keep", "important note")
        self.store.pad_path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.view()
        with self.assertRaises(ValueError):
            self.store.pad_set("new", "replacement")
        self.assertEqual(self.store.pad_path.read_text(encoding="utf-8"), "{not json")

    def test_pad_promote_retry_does_not_duplicate_kv(self) -> None:
        import ocontext.engine as eng

        self.store.pad_set("k", "settled fact")
        real = eng._atomic_write_json

        def boom(path: Path, obj: object) -> None:
            if path == self.store.pad_path:
                raise OSError("simulated crash during pad delete")
            real(path, obj)

        eng._atomic_write_json = boom  # type: ignore[assignment]
        try:
            with self.assertRaises(OSError):
                self.store.pad_promote("k")
        finally:
            eng._atomic_write_json = real  # type: ignore[assignment]

        self.assertEqual(self.store.status()["kv_entries"], 1)
        self.assertIn("k", self.store.view()["scratchpad"]["registers"])
        entry = self.store.pad_promote("k")
        self.assertEqual(entry["seq"], 1)
        self.assertEqual(self.store.status()["kv_entries"], 1)
        self.assertEqual(self.store.status()["scratchpad_registers"], 0)

    def test_slab_dedup_verifies_content_hash(self) -> None:
        rec = self.store.slab_archive("one", "payload-aaa")
        fp = self.store.slabs_dir / f"{rec['slab_id']}.json"
        data = json.loads(fp.read_text(encoding="utf-8"))
        data["content"] = "TAMPERED-DIFFERENT-CONTENT"
        fp.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.slab_load(rec["slab_id"])
        repaired = self.store.slab_archive("two", "payload-aaa")
        self.assertEqual(repaired["slab_id"], rec["slab_id"])
        loaded = self.store.slab_load(rec["slab_id"])
        self.assertEqual(loaded["content"], "payload-aaa")

    def test_slab_rearchive_repairs_corrupt_file(self) -> None:
        rec = self.store.slab_archive("one", "payload-bbb")
        fp = self.store.slabs_dir / f"{rec['slab_id']}.json"
        fp.write_text("{broken", encoding="utf-8")
        again = self.store.slab_archive("one", "payload-bbb")
        self.assertEqual(again["slab_id"], rec["slab_id"])
        loaded = self.store.slab_load(rec["slab_id"])
        self.assertEqual(loaded["content"], "payload-bbb")

    def test_reads_reject_symlinks(self) -> None:
        rec = self.store.slab_archive("one", "secret-slab-content")
        fp = self.store.slabs_dir / f"{rec['slab_id']}.json"
        outside = Path(self._tmp.name) / "outside.json"
        outside.write_text(fp.read_text(encoding="utf-8"), encoding="utf-8")
        fp.unlink()
        fp.symlink_to(outside)
        with self.assertRaises(OSError):
            self.store.slab_load(rec["slab_id"])

        self.store.kv_append("t", "original")
        kv_outside = Path(self._tmp.name) / "outside.jsonl"
        kv_outside.write_text(self.store.kv_path.read_text(encoding="utf-8"), encoding="utf-8")
        self.store.kv_path.unlink()
        self.store.kv_path.symlink_to(kv_outside)
        with self.assertRaises(OSError):
            self.store.status()

    def test_kv_invalid_utf8_committed_fails_closed(self) -> None:
        self.store.kv_append("t", "hello")
        raw = bytearray(self.store.kv_path.read_bytes())
        raw[raw.find(b"hello")] = 0xFF
        self.store.kv_path.write_bytes(bytes(raw))
        with self.assertRaises(ValueError):
            self.store.render_kv_prefix()
        with self.assertRaises(ValueError):
            self.store.kv_append("t2", "after")
        self.assertIn(0xFF, self.store.kv_path.read_bytes())

    def test_malformed_pad_slot_raises(self) -> None:
        self.store.pad_path.write_text(json.dumps({"k": {"content": "x"}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.view()

    def test_corrupt_dejavu_fails_closed(self) -> None:
        self.store.check_deja_vu("grep", "sig")
        self.store.dejavu_path.write_text("{bad", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.check_deja_vu("grep", "sig")

    def test_mcp_boolean_flags_reject_strings(self) -> None:
        setup = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "pad_set", "arguments": {"namespace": "b", "key": "k", "content": "aaa"}},
        }
        promote = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "pad_promote",
                "arguments": {"namespace": "b", "key": "k", "keep_in_pad": "false"},
            },
        }
        proc = self._mcp(json.dumps(setup) + "\n" + json.dumps(promote) + "\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines()]
        self.assertFalse(lines[0]["result"]["isError"])
        self.assertTrue(lines[1]["result"]["isError"])
        self.assertIn("boolean", lines[1]["result"]["content"][0]["text"])

    def test_search_limit_zero_returns_empty(self) -> None:
        self.store.kv_append("alpha", "unique_token_xyz")
        self.assertEqual(self.store.search("unique_token_xyz", limit=0), [])
        proc = self._mcp(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "ctx_search",
                        "arguments": {"namespace": "ocompute_dev", "query": "unique_token_xyz", "limit": 0},
                    },
                }
            )
            + "\n"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = json.loads(json.loads(proc.stdout)["result"]["content"][0]["text"])
        self.assertEqual(body["count"], 0)

    def test_empty_pad_cannot_be_promoted(self) -> None:
        self.store.pad_set("blank", "")
        with self.assertRaises(ValueError):
            self.store.pad_promote("blank")
        self.assertEqual(self.store.status()["kv_entries"], 0)
        self.assertEqual(self.store.status()["scratchpad_registers"], 1)

    def test_deja_vu_threshold_one_warns_on_first_call(self) -> None:
        rec = self.store.check_deja_vu("act", "sig", threshold=1)
        self.assertTrue(rec["deja_vu_warning"])

    def test_tag_and_title_overflow_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.store.kv_append("top", "c", tags=[f"t{i}" for i in range(17)])
        with self.assertRaises(ValueError):
            self.store.slab_archive("T" * 161, "body")

    def test_mcp_missing_required_content_rejected(self) -> None:
        proc = self._mcp(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "pad_set", "arguments": {"namespace": "m", "key": "k"}},
                }
            )
            + "\n"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)["result"]
        self.assertTrue(result["isError"])
        self.assertIn("content", result["content"][0]["text"])

    def test_mutating_writes_are_fsynced(self) -> None:
        import os as os_mod

        calls: list[int] = []
        real_fsync = os_mod.fsync

        def tracking_fsync(fd: int) -> None:
            calls.append(fd)
            real_fsync(fd)

        os_mod.fsync = tracking_fsync  # type: ignore[assignment]
        try:
            self.store.kv_append("sync", "durable fact")
            self.store.pad_set("note", "scratch")
        finally:
            os_mod.fsync = real_fsync  # type: ignore[assignment]
        self.assertGreaterEqual(len(calls), 2)

    def test_interior_malformed_kv_fails_closed(self) -> None:
        self.store.kv_append("t1", "one")
        with self.store.kv_path.open("a", encoding="utf-8") as f:
            f.write("NOT JSON\n")
            f.write(json.dumps({"seq": 3, "topic": "t3", "content": "three"}) + "\n")
        with self.assertRaises(ValueError):
            self.store.render_kv_prefix()

    def test_owl_specs_match_implemented_tools(self) -> None:
        mcp_spec = (ROOT / "owl" / "components" / "mcp-server.md").read_text(encoding="utf-8")
        self.assertIn("`kv_append`", mcp_spec)
        self.assertIn("`pad_set`", mcp_spec)
        self.assertIn("no `ctx_set`", mcp_spec)
        self.assertIn("Content-Length / LSP framing is not implemented", mcp_spec)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("across compactions", readme)


if __name__ == "__main__":
    unittest.main()
