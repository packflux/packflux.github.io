"""Unit and integration tests for PackForge v0.1.0 (Milestone 1)."""

from __future__ import annotations

import base64
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api import PackForgeEngine
from core.constants import DATAPACK_FORMAT, RESOURCEPACK_FORMAT
from core.indexer import build_index
from core.mcfunction_lang import complete_mcfunction, diagnose_file, resolve_definition
from core.pack_io import detect_zip_kind, export_pack_zip, import_zip_into_fs
from core.project import scaffold_new_project, sync_internal_plumbing
from core.vfs import CompositeFS, DiskFS, MemoryFS
from server.app import create_server


class TestVFSAndProject(unittest.TestCase):
    def test_memory_fs_and_traversal_guard(self):
        fs = MemoryFS()
        fs.write_text("datapack/test.txt", "hello")
        self.assertEqual(fs.read_text("datapack/test.txt"), "hello")
        fs.rename("datapack/test.txt", "datapack/renamed.txt")
        self.assertFalse(fs.exists("datapack/test.txt"))
        self.assertTrue(fs.is_file("datapack/renamed.txt"))
        with self.assertRaises(ValueError):
            fs.read_text("../outside.txt")

    def test_disk_and_composite_fs(self):
        with tempfile.TemporaryDirectory() as tmp:
            dp_dir = Path(tmp) / "live_dp"
            rp_dir = Path(tmp) / "live_rp"
            meta_dir = Path(tmp) / ".meta"
            cfs = CompositeFS({
                "datapack": DiskFS(dp_dir),
                "resourcepack": DiskFS(rp_dir),
                ".mcide": DiskFS(meta_dir),
            })
            scaffold_new_project(cfs, "Plasma Mod", "plasma")
            self.assertTrue((dp_dir / "pack.mcmeta").is_file())
            self.assertTrue((rp_dir / "pack.mcmeta").is_file())
            dp_meta = json.loads((dp_dir / "pack.mcmeta").read_text("utf-8"))
            rp_meta = json.loads((rp_dir / "pack.mcmeta").read_text("utf-8"))
            self.assertEqual(dp_meta["pack"]["pack_format"], DATAPACK_FORMAT)
            self.assertEqual(dp_meta["pack"]["min_format"], [94, 0])
            self.assertEqual(dp_meta["pack"]["max_format"], [94, 1])
            self.assertEqual(rp_meta["pack"]["pack_format"], RESOURCEPACK_FORMAT)
            self.assertEqual(rp_meta["pack"]["min_format"], [75, 0])

    def test_sync_preserves_user_functions_and_tags(self):
        fs = MemoryFS()
        scaffold_new_project(fs, "Chaos", "chaos")
        user_load = "datapack/data/chaos/function/load.mcfunction"
        custom_code = "# My custom hand-written code\nsay hello world\n"
        fs.write_text(user_load, custom_code)

        # Add user entry to minecraft:tick tag
        tick_tag = "datapack/data/minecraft/tags/function/tick.json"
        fs.write_text(tick_tag, json.dumps({"values": ["other_pack:custom_tick"]}))

        sync_internal_plumbing(fs, "chaos")
        # User load.mcfunction must NEVER be overwritten
        self.assertEqual(fs.read_text(user_load), custom_code)
        # User tag entry must be preserved alongside _mcide/tick
        merged = json.loads(fs.read_text(tick_tag))
        self.assertIn("other_pack:custom_tick", merged["values"])
        self.assertIn("chaos:_mcide/tick", merged["values"])


class TestIndexerAutocompleteAndDiagnostics(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        scaffold_new_project(self.fs, "Arcane", "arcane")
        self.fs.write_text(
            "datapack/data/arcane/function/cast_fireball.mcfunction",
            (
                "$say Casting $(spell)!\n"
                "scoreboard objectives add arcane.mana dummy\n"
                "tag @s add caster\n"
                "data modify storage arcane:state last_spell set value 1\n"
            ),
        )
        self.fs.write_text(
            "datapack/data/arcane/predicate/holding_wand.json",
            json.dumps({"condition": "minecraft:entity_properties"}),
        )
        self.fs.write_text(
            "resourcepack/assets/arcane/items/fire_wand.json",
            json.dumps({"model": {"type": "minecraft:model", "model": "arcane:item/fire_wand"}}),
        )
        self.fs.write_text(
            "resourcepack/assets/arcane/sounds.json",
            json.dumps({"spell.fireball": {"sounds": ["arcane:fireball"]}}),
        )
        self.idx = build_index(self.fs)

    def test_cross_pack_indexing(self):
        self.assertIn("arcane:cast_fireball", self.idx.functions)
        self.assertIn("arcane:holding_wand", self.idx.predicates)
        self.assertIn("arcane:fire_wand", self.idx.item_models)
        self.assertIn("arcane:spell.fireball", self.idx.sounds)
        self.assertIn("arcane.mana", self.idx.scoreboards)
        self.assertIn("arcane:state", self.idx.storages)
        self.assertIn("caster", self.idx.tags)
        self.assertEqual(self.idx.function_macros.get("arcane:cast_fireball"), ["spell"])

    def test_autocomplete_execute_chain_and_item_model(self):
        # Chained execute ... run function <ns:>
        line = "execute as @a if predicate arcane:holding_wand run function arcane:c"
        res = complete_mcfunction(line, 0, len(line), self.idx, "arcane")
        labels = [it["label"] for it in res["items"]]
        self.assertIn("arcane:cast_fireball", labels)

        # Cross-pack 1.21.11 item_model completion from resourcepack!
        line2 = 'give @s minecraft:carrot_on_a_stick[minecraft:item_model="arcane:f'
        res2 = complete_mcfunction(line2, 0, len(line2), self.idx, "arcane")
        labels2 = [it["label"] for it in res2["items"]]
        self.assertIn("arcane:fire_wand", labels2)

        # Selector tag completion
        line3 = "execute as @e[tag=cas"
        res3 = complete_mcfunction(line3, 0, len(line3), self.idx, "arcane")
        self.assertIn("caster", [it["label"] for it in res3["items"]])

    def test_nbt_autocomplete_entities_components_text_and_macros(self):
        # 1. summon item_display root & nested transformation + billboard enum
        l1 = "summon minecraft:item_display ~ ~ ~ {bil"
        r1 = complete_mcfunction(l1, 0, len(l1), self.idx, "arcane")
        self.assertIn("billboard", [i["label"] for i in r1["items"]])

        l1v = "summon minecraft:item_display ~ ~ ~ {billboard:"
        r1v = complete_mcfunction(l1v, 0, len(l1v), self.idx, "arcane")
        self.assertIn('"center"', [i["label"] for i in r1v["items"]])

        l2 = "summon minecraft:item_display ~ ~ ~ {transformation:{left_"
        r2 = complete_mcfunction(l2, 0, len(l2), self.idx, "arcane")
        self.assertIn("left_rotation", [i["label"] for i in r2["items"]])

        # 2. Deep nested item -> components -> item_model cross-pack completion!
        l3 = 'summon minecraft:item_display ~ ~ ~ {item:{id:"minecraft:stick",components:{"minecraft:item_model":"arcane:'
        r3 = complete_mcfunction(l3, 0, len(l3), self.idx, "arcane")
        self.assertIn("arcane:fire_wand", [i["label"] for i in r3["items"]])

        # 3. Selector nbt={...} inheriting zombie + living_entity + entity
        l4 = "execute as @e[type=minecraft:zombie,nbt={No"
        r4 = complete_mcfunction(l4, 0, len(l4), self.idx, "arcane")
        labels4 = [i["label"] for i in r4["items"]]
        self.assertIn("NoAI", labels4)
        self.assertIn("NoGravity", labels4)

        # 4. 1.21.11 component compound (equippable + attribute_modifiers)
        l5 = "give @s minecraft:stick[minecraft:equippable={slot:"
        r5 = complete_mcfunction(l5, 0, len(l5), self.idx, "arcane")
        self.assertIn('"head"', [i["label"] for i in r5["items"]])

        l6 = "give @s minecraft:stick[minecraft:attribute_modifiers=[{type:"
        r6 = complete_mcfunction(l6, 0, len(l6), self.idx, "arcane")
        self.assertIn("minecraft:attack_damage", [i["label"] for i in r6["items"]])

        # 5. Tellraw 1.21.5+ text component + click_event
        l7 = "tellraw @a {click_event:{action:"
        r7 = complete_mcfunction(l7, 0, len(l7), self.idx, "arcane")
        self.assertIn('"show_dialog"', [i["label"] for i in r7["items"]])

        # 6. Function macro argument compound autocomplete
        l8 = "function arcane:cast_fireball {"
        r8 = complete_mcfunction(l8, 0, len(l8), self.idx, "arcane")
        self.assertIn("spell", [i["label"] for i in r8["items"]])

        # 7. Full summon syntax chain (coords + NBT compound trigger + signature)
        ls1 = "summon minecraft:item_display "
        rs1 = complete_mcfunction(ls1, 0, len(ls1), self.idx, "arcane")
        self.assertIn("~ ~ ~", [i["label"] for i in rs1["items"]])
        self.assertIn("<nbt: {...}>", rs1.get("signature", ""))

        ls2 = "summon minecraft:item_display ~ ~ ~ "
        rs2 = complete_mcfunction(ls2, 0, len(ls2), self.idx, "arcane")
        self.assertEqual(rs2["items"][0]["insertText"], "{}")
        self.assertEqual(rs2["items"][0].get("caretOffset"), -1)
        self.assertTrue(rs2["items"][0].get("retrigger"))

        # 8. Dot-path NBT autocomplete for `data get/modify`
        ld1 = "data get entity @e[type=minecraft:item_display,limit=1] transformation."
        rd1 = complete_mcfunction(ld1, 0, len(ld1), self.idx, "arcane")
        self.assertIn("scale", [i["label"] for i in rd1["items"]])
        self.assertIn("left_rotation", [i["label"] for i in rd1["items"]])

        # 9. /give <item>[custom_data={...}] + aliases (customdata / nbt) + entity_data + colon lint
        lg1 = "give @s minecraft:stick[nbt"
        rg1 = complete_mcfunction(lg1, 0, len(lg1), self.idx, "arcane")
        self.assertEqual(rg1["items"][0]["label"], "minecraft:custom_data")
        self.assertEqual(rg1["items"][0]["insertText"], "minecraft:custom_data={}")
        self.assertEqual(rg1["items"][0].get("caretOffset"), -1)
        self.assertTrue(rg1["items"][0].get("retrigger"))

        lg2 = "give @s minecraft:stick[minecraft:custom_data={"
        rg2 = complete_mcfunction(lg2, 0, len(lg2), self.idx, "arcane")
        labels_g2 = [i["label"] for i in rg2["items"]]
        self.assertIn("arcane", labels_g2)
        self.assertIn("id", labels_g2)

        lg3 = "give @s minecraft:stick[minecraft:custom_data={arcane:{"
        rg3 = complete_mcfunction(lg3, 0, len(lg3), self.idx, "arcane")
        self.assertIn("id", [i["label"] for i in rg3["items"]])

        # Also works if user typed colon by habit, while linter flags it
        lg4 = "give @s minecraft:stick[customdata:{"
        rg4 = complete_mcfunction(lg4, 0, len(lg4), self.idx, "arcane")
        self.assertIn("arcane", [i["label"] for i in rg4["items"]])
        diags_colon = diagnose_file("give @s minecraft:stick[customdata:{}]", "datapack/data/arcane/function/t.mcfunction", self.idx)
        self.assertTrue(any("minecraft:custom_data={...}" in d["message"] for d in diags_colon))

        lg5 = "give @s minecraft:zombie_spawn_egg[minecraft:entity_data={No"
        rg5 = complete_mcfunction(lg5, 0, len(lg5), self.idx, "arcane")
        self.assertIn("NoAI", [i["label"] for i in rg5["items"]])

        # 10. Deep nested on_consume_effects list -> consume_effect -> effects -> status_effect -> id
        lc1 = "give @a minecraft:dirt[minecraft:consumable={on_consume_effects:["
        rc1 = complete_mcfunction(lc1, 0, len(lc1), self.idx, "arcane")
        self.assertEqual(rc1["items"][0]["insertText"], "{}")
        self.assertTrue(rc1["items"][0].get("retrigger"))

        lc2 = "give @a minecraft:dirt[minecraft:consumable={on_consume_effects:[{"
        rc2 = complete_mcfunction(lc2, 0, len(lc2), self.idx, "arcane")
        labels_c2 = [i["label"] for i in rc2["items"]]
        self.assertIn("type", labels_c2)
        self.assertIn("effects", labels_c2)
        self.assertIn("diameter", labels_c2)

        lc3 = 'give @a minecraft:dirt[minecraft:consumable={on_consume_effects:[{type:'
        rc3 = complete_mcfunction(lc3, 0, len(lc3), self.idx, "arcane")
        self.assertIn('"minecraft:apply_effects"', [i["label"] for i in rc3["items"]])
        self.assertIn('"minecraft:teleport_randomly"', [i["label"] for i in rc3["items"]])

        lc4 = 'give @a minecraft:dirt[minecraft:consumable={on_consume_effects:[{type:"minecraft:apply_effects",effects:[{id:'
        rc4 = complete_mcfunction(lc4, 0, len(lc4), self.idx, "arcane")
        self.assertIn("minecraft:speed", [i["label"] for i in rc4["items"]])
        self.assertIn("minecraft:breath_of_the_nautilus", [i["label"] for i in rc4["items"]])

    def test_go_to_definition_across_packs(self):
        txt = 'give @s minecraft:stick[minecraft:item_model="arcane:fire_wand"]\nfunction arcane:cast_fireball\n'
        target_rp = resolve_definition(txt, 0, txt.index("arcane:fire_wand") + 3, self.idx)
        self.assertIsNotNone(target_rp)
        self.assertEqual(target_rp["path"], "resourcepack/assets/arcane/items/fire_wand.json")

        target_dp = resolve_definition(txt, 1, 15, self.idx)
        self.assertIsNotNone(target_dp)
        self.assertEqual(target_dp["path"], "datapack/data/arcane/function/cast_fireball.mcfunction")

    def test_diagnostics_catch_errors_and_legacy_folders(self):
        bad_fn = (
            "/say leading slash\n"
            "say missing macro dollar $(spell)\n"
            "function arcane:does_not_exist\n"
            'give @s minecraft:stick[minecraft:item_model="arcane:missing_model"\n'
        )
        diags = diagnose_file(bad_fn, "datapack/data/arcane/function/bad.mcfunction", self.idx)
        msgs = " | ".join(d["message"] for d in diags)
        self.assertIn("Do not prefix commands with '/'", msgs)
        self.assertIn("Macro variable", msgs)
        self.assertIn("not found in datapack", msgs)
        self.assertIn("Unclosed '['", msgs)

        # Legacy pre-1.21 plural folder detection
        self.fs.write_text("datapack/data/arcane/functions/old.mcfunction", "say old\n")
        idx2 = build_index(self.fs)
        self.assertTrue(any(lp["legacy"] == "functions" for lp in idx2.legacy_paths))


class TestZipImportExportAndHTTPServer(unittest.TestCase):
    def test_zip_export_excludes_mcide_and_reimports_cleanly(self):
        fs = MemoryFS()
        scaffold_new_project(fs, "ZipTest", "ziptest")
        fname, dp_zip = export_pack_zip(fs, "datapack")
        self.assertEqual(fname, "datapack.zip")
        with zipfile.ZipFile(io.BytesIO(dp_zip), "r") as zf:
            names = zf.namelist()
            self.assertIn("pack.mcmeta", names)
            self.assertFalse(any(".mcide" in n for n in names))
        self.assertEqual(detect_zip_kind(dp_zip), "datapack")

        # Wrap inside a top-level folder (common GitHub/Modrinth download layout) and import
        wrapped = io.BytesIO()
        with zipfile.ZipFile(wrapped, "w") as zf:
            zf.writestr("cool_rp_v1/pack.mcmeta", json.dumps({"pack": {"pack_format": 75, "description": "RP"}}))
            zf.writestr("cool_rp_v1/assets/cool/items/laser.json", json.dumps({"model": {"type": "minecraft:model", "model": "cool:item/laser"}}))
        dest_fs = MemoryFS()
        res = import_zip_into_fs(dest_fs, wrapped.getvalue(), target="auto")
        self.assertEqual(res["detected"], "resourcepack")
        self.assertTrue(dest_fs.is_file("resourcepack/assets/cool/items/laser.json"))

    def test_http_server_roundtrip(self):
        engine = PackForgeEngine()
        httpd = create_server(engine=engine, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status") as r:
                status = json.loads(r.read().decode("utf-8"))
                self.assertEqual(status["mc_version"], "1.21.11")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/complete",
                data=json.dumps({"path": "datapack/data/starter/function/tick.mcfunction", "text": "exec", "line": 0, "col": 4}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as r:
                comp = json.loads(r.read().decode("utf-8"))
                self.assertIn("execute", [i["label"] for i in comp["items"]])

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
                html = r.read().decode("utf-8")
                self.assertIn("PackForge", html)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
