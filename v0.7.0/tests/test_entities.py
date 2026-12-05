"""Milestone 4 unit & integration tests for PackForge v0.4.0 Custom Entity Studio."""

from __future__ import annotations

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


class TestCustomEntityStudio(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, "Arcane", "arcane")
        self.engine = PackForgeEngine(fs=self.fs, meta={"name": "Arcane", "namespace": "arcane"})

    def test_mob_with_custom_item_equipment_attributes_spawn_egg_and_hooks(self):
        # First create a custom item to equip on the boss!
        self.engine.save_item({
            "id": "boss_blade",
            "name": "Boss Blade",
            "base_item": "minecraft:netherite_sword",
        })

        res = self.engine.save_entity({
            "id": "arcane_golem",
            "name": "Arcane Golem",
            "name_color": "aqua",
            "name_bold": True,
            "mode": "mob",
            "base_entity": "minecraft:iron_golem",
            "attributes": [
                {"id": "minecraft:max_health", "base": 120.0},
                {"id": "minecraft:scale", "base": 1.3},
            ],
            "equipment": [
                {"slot": "mainhand", "item": "custom:boss_blade", "drop_chance": 0.25},
            ],
            "generate_spawn_item": True,
            "spawn_egg_base": "minecraft:iron_golem_spawn_egg",
            "listeners": [
                {"hook": "on_spawn"},
                {"hook": "on_tick"},
                {"hook": "on_hurt"},
                {"hook": "on_death"},
            ],
        })

        summon_txt = self.fs.read_text("datapack/data/arcane/function/_mcide/entities/summon_arcane_golem.mcfunction")
        # 1.21.5+ direct SNBT CustomName, Health auto-synced to 120.0f, 1.21.5+ equipment & drop_chances
        self.assertIn('CustomName:{text:"Arcane Golem",color:"aqua",bold:true}', summon_txt)
        self.assertIn("Health:120.0f", summon_txt)
        self.assertIn('id:"minecraft:max_health",base:120.0d', summon_txt)
        self.assertIn('equipment:{mainhand:{id:"minecraft:netherite_sword"', summon_txt)
        self.assertIn('"minecraft:item_model":"arcane:boss_blade"', summon_txt)
        self.assertIn("drop_chances:{mainhand:0.25f}", summon_txt)

        # Spawn egg generated with entity_data
        egg_txt = self.fs.read_text("datapack/data/arcane/function/_mcide/entities/give_spawn_arcane_golem.mcfunction")
        self.assertIn("minecraft:iron_golem_spawn_egg[", egg_txt)
        self.assertIn("minecraft:entity_data={", egg_txt)

        # Lifecycle hooks generated & user handler preserved!
        spawn_handler = "datapack/data/arcane/function/entities/arcane_golem/on_spawn.mcfunction"
        self.assertTrue(self.fs.is_file(spawn_handler))
        self.assertTrue(self.fs.is_file("datapack/data/arcane/advancement/_mcide/events/ent_arcane_golem_on_hurt.json"))
        self.assertTrue(self.fs.is_file("datapack/data/arcane/advancement/_mcide/events/ent_arcane_golem_on_death.json"))

        custom_logic = "# Boss spawn roar\nsay ROAR!\n"
        self.fs.write_text(spawn_handler, custom_logic)
        self.engine.save_entity(res["entity"])
        self.assertEqual(self.fs.read_text(spawn_handler), custom_logic)

        # Delete prunes _mcide/entities/ + owned events, preserves user handler
        self.engine.delete_entity("arcane_golem")
        self.assertFalse(self.fs.is_file("datapack/data/arcane/function/_mcide/entities/summon_arcane_golem.mcfunction"))
        self.assertFalse(self.fs.is_file("datapack/data/arcane/advancement/_mcide/events/ent_arcane_golem_on_hurt.json"))
        self.assertTrue(self.fs.is_file(spawn_handler))

    def test_display_rig_with_interaction_hitbox_and_http_api(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/entities/save",
                data=json.dumps({
                    "id": "arcane_turret",
                    "name": "Arcane Turret",
                    "mode": "display",
                    "base_entity": "minecraft:item_display",
                    "interaction": {"enabled": True, "width": 1.2, "height": 1.8, "response": True},
                    "listeners": [{"hook": "on_interact"}],
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as r:
                saved = json.loads(r.read().decode("utf-8"))
                self.assertEqual(saved["entity"]["id"], "arcane_turret")

            summon = engine.fs.read_text("datapack/data/starter/function/_mcide/entities/summon_arcane_turret.mcfunction")
            self.assertIn('id:"minecraft:interaction"', summon)
            self.assertIn("width:1.2f,height:1.8f,response:1b", summon)
            self.assertTrue(engine.fs.is_file("resourcepack/assets/starter/items/entity_arcane_turret.json"))
            self.assertTrue(engine.fs.is_file("resourcepack/assets/starter/textures/item/entity_arcane_turret.png"))
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
