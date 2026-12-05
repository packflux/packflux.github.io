"""Unit tests for PackForge v0.5.0 — 3D Model & Keyframe Animation Studio."""

import json
import math
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api import PackForgeEngine
from core.models_anim import evaluate_rig_pose, get_rig_presets, normalize_model
from core.project import scaffold_new_project
from core.vfs import MemoryFS
from server.app import create_server


class TestModelsAndAnimationStudio(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, name="AnimTest", namespace="animpack")
        self.engine = PackForgeEngine(fs=self.fs, meta={"name": "AnimTest", "namespace": "animpack"})

    def test_hierarchical_fk_parent_rotation_moves_child(self):
        preset = normalize_model(get_rig_presets()["golem_rig"], "animpack")
        # At rest pose, head sits directly above torso (x=0, z=0)
        rest = evaluate_rig_pose(preset, anim=None, tick=0.0)
        self.assertAlmostEqual(rest["head"]["translation"][2], 0.0, places=4)

        # In `attack` at tick 12, torso pitches +28deg forward -> head (child of torso) must move forward (+Z)!
        attack = next(a for a in preset["animations"] if a["id"] == "attack")
        mid = evaluate_rig_pose(preset, anim=attack, tick=12.0)
        self.assertGreater(mid["head"]["translation"][2], 0.15)
        # Quaternion must remain unit length
        q = mid["arm_l"]["left_rotation"]
        qlen = math.sqrt(sum(v * v for v in q))
        self.assertAlmostEqual(qlen, 1.0, places=4)

    def test_save_compile_entity_binding_and_prune(self):
        golem_rig = get_rig_presets()["golem_rig"]
        golem_rig["mount_y_offset"] = -1.95
        res = self.engine.save_model(golem_rig)
        mid = res["model"]["id"]

        # Per-bone RP files + 64x64 atlas PNG created, all elements strictly within [-16, 32]
        self.assertTrue(self.fs.is_file(f"resourcepack/assets/animpack/textures/item/rig_{mid}.png"))
        for bone in res["model"]["bones"]:
            rp_model_path = f"resourcepack/assets/animpack/models/item/rig_{mid}_{bone['id']}.json"
            self.assertTrue(self.fs.is_file(rp_model_path))
            mj = json.loads(self.fs.read_text(rp_model_path))
            for el in mj["elements"]:
                for v in el["from"] + el["to"]:
                    self.assertGreaterEqual(v, -16.0)
                    self.assertLessEqual(v, 32.0)

        # Datapack animation functions + scoreboards + tick wiring generated
        self.assertTrue(self.fs.is_file(f"datapack/data/animpack/function/_mcide/models/{mid}/summon.mcfunction"))
        self.assertTrue(self.fs.is_file(f"datapack/data/animpack/function/_mcide/models/{mid}/play_walk.mcfunction"))
        self.assertTrue(self.fs.is_file(f"datapack/data/animpack/function/_mcide/models/{mid}/anim_attack/f_0.mcfunction"))
        load_txt = self.fs.read_text("datapack/data/animpack/function/_mcide/load.mcfunction")
        tick_txt = self.fs.read_text("datapack/data/animpack/function/_mcide/tick.mcfunction")
        self.assertIn("scoreboard objectives add animpack.anim_id dummy", load_txt)
        self.assertIn(f"execute as @e[tag=animpack.rig.{mid}] run function animpack:_mcide/models/{mid}/step_root", tick_txt)

        # Bind this animated rig directly onto a Custom Entity with default_anim = "walk"!
        ent_res = self.engine.save_entity({
            "id": "boss_golem",
            "name": "Animated Boss Golem",
            "mode": "mob",
            "base_entity": "minecraft:zombie",
            "animated_model": mid,
            "default_anim": "walk",
            "attributes": [{"id": "minecraft:max_health", "base": 120.0}],
        })
        summon_ent = self.fs.read_text("datapack/data/animpack/function/_mcide/entities/summon_boss_golem.mcfunction")
        init_ent = self.fs.read_text("datapack/data/animpack/function/_mcide/entities/init_boss_golem.mcfunction")
        self.assertIn(f'"animpack.rig.{mid}"', summon_ent)
        self.assertIn("Invisible:1b", summon_ent)
        self.assertIn(f"animpack:rig_{mid}_arm_l", summon_ent)
        self.assertIn(f"function animpack:_mcide/models/{mid}/play_walk", init_ent)

        # Project diagnostics must report 0 errors!
        diags = self.engine.diagnose_project()["diagnostics"]
        self.assertEqual(len(diags), 0, f"Unexpected diagnostics: {diags}")

        # Delete model prunes generated _mcide/models/ & RP rig files cleanly
        self.engine.delete_model(mid)
        self.assertFalse(self.fs.is_file(f"datapack/data/animpack/function/_mcide/models/{mid}/summon.mcfunction"))
        self.assertFalse(self.fs.is_file(f"resourcepack/assets/animpack/models/item/rig_{mid}_torso.json"))

    def test_http_models_api_roundtrip(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/models/preset?id=turret_rig") as resp:
                preset = json.loads(resp.read().decode("utf-8"))["preset"]
            self.assertEqual(preset["id"], "arcane_turret_rig")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/models/save",
                data=json.dumps(preset).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                saved = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(saved["model"]["id"], "arcane_turret_rig")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/models") as resp:
                listed = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(listed["models"]), 1)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
