"""Unit tests for PackForge v0.6.0 — Custom Block Studio."""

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


class TestCustomBlockStudio(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, name="BlockTest", namespace="blkmod")
        self.engine = PackForgeEngine(fs=self.fs, meta={"name": "BlockTest", "namespace": "blkmod"})

    def test_save_block_generates_121_dp_rp_hooks_and_preserves_user_code(self):
        res = self.engine.save_block({
            "id": "arcane_ore",
            "name": "Arcane Ore",
            "name_color": "aqua",
            "name_bold": True,
            "backing_block": "minecraft:deepslate",
            "drop_self": True,
            "interactive": True,
            "bright": True,
            "pattern": "ore",
            "base_color": "#263044",
            "accent_color": "#38bdf8",
            "listeners": [
                {"hook": "on_place"},
                {"hook": "on_break"},
                {"hook": "on_tick"},
                {"hook": "on_interact"},
                {"hook": "on_attack"},
            ],
        })

        # Placeable 3D block item (bat_spawn_egg + marker entity_data + item_model + stackable 64)
        give_txt = self.fs.read_text("datapack/data/blkmod/function/_mcide/blocks/give_arcane_ore.mcfunction")
        self.assertIn("minecraft:bat_spawn_egg[", give_txt)
        self.assertIn('minecraft:item_model="blkmod:block_arcane_ore"', give_txt)
        self.assertIn("minecraft:max_stack_size=64", give_txt)
        self.assertIn('id:"minecraft:marker"', give_txt)

        # Placed block + break detection + loot table
        place_txt = self.fs.read_text("datapack/data/blkmod/function/_mcide/blocks/place_arcane_ore.mcfunction")
        self.assertIn("setblock ~ ~ ~ minecraft:deepslate", place_txt)
        self.assertIn("scale:[1.002f,1.002f,1.002f]", place_txt)
        self.assertIn('id:"minecraft:interaction"', place_txt)

        break_txt = self.fs.read_text("datapack/data/blkmod/function/_mcide/blocks/break_arcane_ore.mcfunction")
        self.assertIn("loot spawn ~ ~ ~ loot blkmod:_mcide/blocks/arcane_ore", break_txt)
        self.assertTrue(self.fs.is_file("datapack/data/blkmod/loot_table/_mcide/blocks/arcane_ore.json"))

        # RP 1.21.11 item + cube_all block model + 16x16 PNG texture
        self.assertTrue(self.fs.is_file("resourcepack/assets/blkmod/items/block_arcane_ore.json"))
        self.assertTrue(self.fs.is_file("resourcepack/assets/blkmod/models/block/arcane_ore.json"))
        self.assertTrue(self.fs.is_file("resourcepack/assets/blkmod/textures/block/arcane_ore.png"))

        # User handler preserved on re-save and delete
        place_handler = "datapack/data/blkmod/function/blocks/arcane_ore/on_place.mcfunction"
        self.assertTrue(self.fs.is_file(place_handler))
        custom = "# Custom place logic\nsay PLACED_ARCANE_ORE\n"
        self.fs.write_text(place_handler, custom)
        self.engine.save_block(res["block"])
        self.assertEqual(self.fs.read_text(place_handler), custom)

        # 0 diagnostics
        diags = self.engine.diagnose_project()["diagnostics"]
        self.assertEqual(len(diags), 0, f"Unexpected diagnostics: {diags}")

        # Delete prunes _mcide/blocks/ + owned events, preserves user handler
        self.engine.delete_block("arcane_ore")
        self.assertFalse(self.fs.is_file("datapack/data/blkmod/function/_mcide/blocks/give_arcane_ore.mcfunction"))
        self.assertTrue(self.fs.is_file(place_handler))

    def test_http_blocks_api_roundtrip(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/blocks/save",
                data=json.dumps({
                    "id": "rune_pedestal",
                    "name": "Rune Pedestal",
                    "backing_block": "minecraft:stone",
                    "pattern": "runes",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                saved = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(saved["block"]["id"], "rune_pedestal")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/blocks") as resp:
                listed = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(listed["blocks"]), 1)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
