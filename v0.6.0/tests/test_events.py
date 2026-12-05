"""Milestone 2 unit & integration tests for PackForge v0.2.0 Event Listener Studio."""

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
from core.events import EVENT_CATALOG, compile_all_events, list_listeners, preview_listener, save_listener_meta
from core.project import scaffold_new_project, sync_internal_plumbing
from core.vfs import MemoryFS
from server.app import create_server


class TestEventListenerCompiler(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, "Arcane", "arcane")

    def test_advancement_listener_generates_121_predicates_and_preserves_user_code(self):
        ev = save_listener_meta(
            self.fs,
            {
                "id": "eat_magic_dirt",
                "name": "Eat Magic Dirt",
                "trigger": "consume_item",
                "item_id": "minecraft:dirt",
                "item_custom_data": '{"arcane":{"magic_dirt":1}}',
                "cooldown_ticks": 40,
            },
            "arcane",
        )
        # User edits handler function with custom code
        custom_body = "# Hand-written custom logic\nsay ATE MAGIC DIRT!\n"
        self.fs.write_text(ev["handler_path"], custom_body)

        sync_internal_plumbing(self.fs, "arcane")

        # Verify advancement JSON uses 1.21+ predicates.minecraft:custom_data
        adv_path = "datapack/data/arcane/advancement/_mcide/events/eat_magic_dirt.json"
        self.assertTrue(self.fs.is_file(adv_path))
        adv = json.loads(self.fs.read_text(adv_path))
        cond = adv["criteria"]["trigger"]["conditions"]["item"]
        self.assertEqual(cond["items"], "minecraft:dirt")
        self.assertEqual(cond["predicates"]["minecraft:custom_data"], '{"arcane":{"magic_dirt":1}}')
        self.assertEqual(adv["rewards"]["function"], "arcane:_mcide/events/eat_magic_dirt")

        # Verify auto-revoke + cooldown wrapper & load/tick wiring
        wrap = self.fs.read_text("datapack/data/arcane/function/_mcide/events/eat_magic_dirt.mcfunction")
        self.assertIn("advancement revoke @s only arcane:_mcide/events/eat_magic_dirt", wrap)
        self.assertIn("unless score @s arcane.cd.eat_magic_dirt matches 1..", wrap)

        load_fn = self.fs.read_text("datapack/data/arcane/function/_mcide/load.mcfunction")
        tick_fn = self.fs.read_text("datapack/data/arcane/function/_mcide/tick.mcfunction")
        self.assertIn("scoreboard objectives add arcane.cd.eat_magic_dirt dummy", load_fn)
        self.assertIn("scoreboard players remove @s arcane.cd.eat_magic_dirt 1", tick_fn)

        # User code MUST NEVER be overwritten on re-save/sync!
        save_listener_meta(self.fs, {**ev, "cooldown_ticks": 60}, "arcane")
        sync_internal_plumbing(self.fs, "arcane")
        self.assertEqual(self.fs.read_text(ev["handler_path"]), custom_body)

    def test_scoreboard_right_click_and_timer_and_prune_on_delete(self):
        engine = PackForgeEngine(fs=self.fs, meta={"name": "Arcane", "namespace": "arcane"})
        engine.save_event(
            {
                "id": "wand_click",
                "name": "Fire Wand Click",
                "trigger": "right_click_coas",
                "item_custom_data": '{arcane:{id:"fire_wand"}}',
                "cooldown_ticks": 20,
            }
        )
        engine.save_event(
            {
                "id": "mana_regen",
                "name": "Mana Regen",
                "trigger": "interval_timer",
                "interval_ticks": 40,
                "run_as": "players",
            }
        )

        load_txt = self.fs.read_text("datapack/data/arcane/function/_mcide/load.mcfunction")
        tick_txt = self.fs.read_text("datapack/data/arcane/function/_mcide/tick.mcfunction")
        self.assertIn("minecraft.used:minecraft.carrot_on_a_stick", load_txt)
        self.assertIn("scoreboard players add #timer_mana_regen arcane.internal 1", tick_txt)

        wand_wrap = self.fs.read_text("datapack/data/arcane/function/_mcide/events/wand_click.mcfunction")
        self.assertIn('if items entity @s weapon.mainhand minecraft:carrot_on_a_stick[minecraft:custom_data~{arcane:{id:"fire_wand"}}]', wand_wrap)

        # Delete wand_click -> _mcide plumbing removed, user handler preserved!
        user_handler = "datapack/data/arcane/function/events/wand_click.mcfunction"
        self.assertTrue(self.fs.is_file(user_handler))
        engine.delete_event("wand_click")
        self.assertFalse(self.fs.is_file("datapack/data/arcane/function/_mcide/events/wand_click.mcfunction"))
        self.assertTrue(self.fs.is_file(user_handler))
        self.assertEqual(len(list_listeners(self.fs, "arcane")), 1)

    def test_http_events_api_roundtrip(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/events") as r:
                data = json.loads(r.read().decode("utf-8"))
                self.assertEqual(len(data["catalog"]), len(EVENT_CATALOG))

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/events/save",
                data=json.dumps({
                    "id": "on_join",
                    "name": "Player Join",
                    "trigger": "player_join",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as r:
                saved = json.loads(r.read().decode("utf-8"))
                self.assertEqual(saved["event"]["id"], "on_join")
                self.assertTrue(saved["event"]["handler_exists"])

            req_prev = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/events/preview",
                data=json.dumps({"id": "boss_tick", "trigger": "entity_tick", "entity_type": "minecraft:warden", "entity_tag": "boss"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_prev) as r:
                prev = json.loads(r.read().decode("utf-8"))
                self.assertTrue(any("@e[type=minecraft:warden,tag=boss]" in l for l in prev["tick_lines"]))
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
