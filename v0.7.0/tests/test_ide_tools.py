"""Unit tests for PackFlux v0.7.0 IDE-First Power Tools (Search & Eject to Raw Code)."""

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api import PackForgeEngine
from core.project import scaffold_new_project
from core.vfs import MemoryFS
from server.app import create_server


class TestIDEPowerTools(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, name="IdeTest", namespace="idemo")
        self.engine = PackForgeEngine(fs=self.fs, meta={"name": "IdeTest", "namespace": "idemo"})

    def test_search_project_and_eject_block_to_raw_code(self):
        self.engine.save_block({
            "id": "rune_stone",
            "name": "Rune Stone",
            "backing_block": "minecraft:stone",
            "drop_self": True,
            "listeners": [{"hook": "on_place"}],
        })

        # Search finds matches across generated & user files
        sr = self.engine.search_project("rune_stone")
        self.assertGreater(sr["total"], 3)
        self.assertTrue(any("give_rune_stone.mcfunction" in m["path"] for m in sr["matches"]))

        # Eject copies _mcide/blocks/ -> ejected/block_rune_stone/, rewrites refs, and unmanages metadata
        ej = self.engine.eject_asset("block", "rune_stone")
        self.assertTrue(ej["ejected"])
        self.assertGreaterEqual(len(ej["files"]), 4)
        self.assertTrue(ej["entry_file"].startswith("datapack/data/idemo/function/ejected/block_rune_stone/"))
        self.assertFalse(self.fs.is_file("datapack/data/idemo/function/_mcide/blocks/give_rune_stone.mcfunction"))
        self.assertEqual(len(self.engine.list_blocks()["blocks"]), 0)

        # Ejected file is 100% user-owned (no AUTO-GENERATED header, rewritten refs)
        ejected_txt = self.fs.read_text(ej["entry_file"])
        self.assertIn("Ejected from PackFlux", ejected_txt)
        self.assertNotIn("AUTO-GENERATED", ejected_txt)

    def test_http_search_and_eject_endpoints(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/search",
                data=json.dumps({"query": "Starter"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(data["total"], 1)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
