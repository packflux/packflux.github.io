"""Milestone 3 unit & integration tests for PackForge v0.3.0 Custom Item Studio."""

from __future__ import annotations

import base64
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
from core.items import make_placeholder_png
from core.project import scaffold_new_project
from core.vfs import MemoryFS
from server.app import create_server


class TestCustomItemStudio(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, "Arcane", "arcane")
        self.engine = PackForgeEngine(fs=self.fs, meta={"name": "Arcane", "namespace": "arcane"})

    def test_save_item_generates_121_dp_rp_and_item_listeners(self):
        res = self.engine.save_item(
            {
                "id": "plasma_blade",
                "name": "Plasma Blade",
                "name_color": "aqua",
                "name_bold": True,
                "lore": ["Cuts through reality"],
                "base_item": "minecraft:carrot_on_a_stick",
                "rarity": "epic",
                "max_damage": 250,
                "max_stack_size": 16,  # must auto-clamp to 1 when max_damage > 0!
                "unbreakable": True,
                "glint": "on",
                "use_cooldown_seconds": 1.5,
                "attribute_modifiers": [
                    {
                        "type": "minecraft:attack_damage",
                        "amount": 9.5,
                        "operation": "add_value",
                        "slot": "mainhand",
                    }
                ],
                "equippable": {
                    "enabled": True,
                    "slot": "head",
                    "equip_sound": "minecraft:item.armor.equip_diamond",
                },
                "combat": {
                    "swing_type": "stab",
                    "swing_duration": 8,
                    "attack_range_enabled": True,
                    "min_reach": 0.0,
                    "max_reach": 5.5,
                    "hitbox_margin": 0.4,
                },
                "listeners": [
                    {"hook": "on_use", "cooldown_ticks": 30},
                    {"hook": "on_attack", "cooldown_ticks": 0},
                ],
            }
        )

        # Verify max_stack_size clamped to 1 due to max_damage
        self.assertEqual(res["item"]["max_stack_size"], 1)

        # Verify Resourcepack 1.21.4+/1.21.11 files + auto placeholder PNG
        self.assertTrue(self.fs.is_file("resourcepack/assets/arcane/textures/item/plasma_blade.png"))
        self.assertTrue(self.fs.read_bytes("resourcepack/assets/arcane/textures/item/plasma_blade.png").startswith(b"\x89PNG"))
        rp_item = json.loads(self.fs.read_text("resourcepack/assets/arcane/items/plasma_blade.json"))
        self.assertEqual(rp_item["model"]["model"], "arcane:item/plasma_blade")
        rp_model = json.loads(self.fs.read_text("resourcepack/assets/arcane/models/item/plasma_blade.json"))
        self.assertEqual(rp_model["textures"]["layer0"], "arcane:item/plasma_blade")

        # Verify Datapack give function, loot table (1.21.5+ list attribute_modifiers!), & holding predicate
        give_txt = self.fs.read_text("datapack/data/arcane/function/_mcide/items/give_plasma_blade.mcfunction")
        self.assertIn('minecraft:item_model="arcane:plasma_blade"', give_txt)
        self.assertIn('minecraft:custom_data={arcane:{id:"plasma_blade"}}', give_txt)
        self.assertIn("minecraft:equippable={", give_txt)
        self.assertIn("minecraft:swing_animation={", give_txt)

        loot = json.loads(self.fs.read_text("datapack/data/arcane/loot_table/_mcide/items/plasma_blade.json"))
        comps = loot["pools"][0]["entries"][0]["functions"][0]["components"]
        self.assertIsInstance(comps["minecraft:attribute_modifiers"], list)
        self.assertEqual(comps["minecraft:attribute_modifiers"][0]["amount"], 9.5)
        self.assertEqual(comps["minecraft:equippable"]["slot"], "head")

        pred = json.loads(self.fs.read_text("datapack/data/arcane/predicate/_mcide/items/holding_plasma_blade.json"))
        self.assertEqual(
            pred["predicate"]["equipment"]["mainhand"]["predicates"]["minecraft:custom_data"],
            '{arcane:{id:"plasma_blade"}}',
        )

        # Verify per-item listeners generated & user handler stubbed (and never overwritten!)
        use_handler = "datapack/data/arcane/function/items/plasma_blade/on_use.mcfunction"
        self.assertTrue(self.fs.is_file(use_handler))
        self.assertTrue(self.fs.is_file("datapack/data/arcane/function/_mcide/events/item_plasma_blade_on_use.mcfunction"))
        self.assertTrue(self.fs.is_file("datapack/data/arcane/advancement/_mcide/events/item_plasma_blade_on_attack.json"))

        custom_code = "# My blade ability\nsay SLASH!\n"
        self.fs.write_text(use_handler, custom_code)
        self.engine.save_item(res["item"])
        self.assertEqual(self.fs.read_text(use_handler), custom_code)

        # Verify indexer immediately exposes the new RP item_model & DP give function!
        self.assertIn("arcane:plasma_blade", self.engine.index.item_models)
        self.assertIn("arcane:_mcide/items/give_plasma_blade", self.engine.index.functions)

        # Deleting item prunes _mcide/items/ + owned event plumbing, keeps user handler & texture safe!
        self.engine.delete_item("plasma_blade")
        self.assertFalse(self.fs.is_file("datapack/data/arcane/function/_mcide/items/give_plasma_blade.mcfunction"))
        self.assertFalse(self.fs.is_file("datapack/data/arcane/function/_mcide/events/item_plasma_blade_on_use.mcfunction"))
        self.assertTrue(self.fs.is_file(use_handler))
        self.assertTrue(self.fs.is_file("resourcepack/assets/arcane/textures/item/plasma_blade.png"))

    def test_http_items_api_and_texture_upload(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            png_b64 = base64.b64encode(make_placeholder_png("ruby_wand", "#ff3366")).decode("ascii")
            req_tex = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/items/texture",
                data=json.dumps({"name": "ruby_wand.png", "base64": png_b64}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_tex) as r:
                tex_res = json.loads(r.read().decode("utf-8"))
                self.assertEqual(tex_res["id"], "starter:item/ruby_wand")

            req_save = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/items/save",
                data=json.dumps({
                    "id": "ruby_wand",
                    "name": "Ruby Wand",
                    "base_item": "minecraft:carrot_on_a_stick",
                    "texture": "starter:item/ruby_wand",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_save) as r:
                saved = json.loads(r.read().decode("utf-8"))
                self.assertEqual(saved["item"]["id"], "ruby_wand")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
