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


if __name__ == "__main__":
    unittest.main()
