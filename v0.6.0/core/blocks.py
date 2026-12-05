"""PackFlux v0.6.0 — Custom Block Studio Compiler (100% Vanilla Minecraft 1.21.11).

Generates clean 1.21.11 Datapack + Resourcepack files:
- Placeable 3D Block Item (stackable up to 64 via `minecraft:bat_spawn_egg` + `minecraft:item_model`
  + `minecraft:entity_data={id:"minecraft:marker",Tags:["<ns>.blk.place.<id>"]}`).
- Placed Block: real vanilla backing block (`stone`, `deepslate`, `oak_planks`, `barrier`, etc.)
  + centered `item_display` (`scale: [1.002f, 1.002f, 1.002f]`) + optional `minecraft:interaction` hitbox.
- Automatic Survival break detection (`unless block ~ ~ ~ <backing>`) -> triggers `on_break.mcfunction`,
  drops the custom block item via `loot spawn`, and cleans up display/hitbox entities.
- Lifecycle hooks: `on_place`, `on_break`, `on_tick`, `on_interact`, `on_attack` (user `.mcfunction` files
  outside `_mcide/` are stubbed once and NEVER overwritten).
"""

from __future__ import annotations

import json
import re
import struct
import zlib
from typing import Any, Dict, List, Optional, Tuple

from .constants import GENERATED_HEADER, INTERNAL_DIR, META_DIR
from .events import delete_listener_meta, handler_to_path, save_listener_meta
from .items import RARITIES, TEXT_COLORS, _to_snbt
from .vfs import BaseFS

ID_RE = re.compile(r"[^a-z0-9_]+")

BACKING_BLOCKS: List[dict] = [
    {"id": "minecraft:stone", "label": "Stone (Pickaxe, Survival mineable)"},
    {"id": "minecraft:deepslate", "label": "Deepslate (Hard Ore / Pickaxe)"},
    {"id": "minecraft:oak_planks", "label": "Oak Planks (Axe, Wood)"},
    {"id": "minecraft:iron_block", "label": "Iron Block (Metal / Pickaxe)"},
    {"id": "minecraft:obsidian", "label": "Obsidian (Blast-resistant)"},
    {"id": "minecraft:glass", "label": "Glass (Transparent solid)"},
    {"id": "minecraft:barrier", "label": "Barrier (Unbreakable / Custom Hitbox)"},
    {"id": "minecraft:glowstone", "label": "Glowstone (Emits Light 15)"},
]

BLOCK_PATTERNS: List[str] = ["runes", "ore", "bricks", "crate", "crystal"]

BLOCK_HOOK_TYPES: List[dict] = [
    {"id": "on_place", "label": "On Block Placed", "desc": "Runs once at block center (~0.5 ~0.5 ~0.5) when placed."},
    {"id": "on_break", "label": "On Block Broken", "desc": "Runs once at block center when mined/broken in Survival or Creative."},
    {"id": "on_tick", "label": "Every Tick (Block Loop)", "desc": "Runs every tick at every placed instance (particles, machines, auras)."},
    {"id": "on_interact", "label": "On Player Right-Click", "desc": "Fires when a player right-clicks the block (requires Interactive Hitbox)."},
    {"id": "on_attack", "label": "On Player Left-Click / Punch", "desc": "Fires when a player punches the block hitbox (requires Interactive Hitbox)."},
]

PLACE_SOUNDS: List[str] = [
    "minecraft:block.stone.place",
    "minecraft:block.deepslate.place",
    "minecraft:block.amethyst_block.place",
    "minecraft:block.metal.place",
    "minecraft:block.wood.place",
    "minecraft:block.glass.place",
]

BREAK_SOUNDS: List[str] = [
    "minecraft:block.stone.break",
    "minecraft:block.deepslate.break",
    "minecraft:block.amethyst_block.break",
    "minecraft:block.metal.break",
    "minecraft:block.wood.break",
    "minecraft:block.glass.break",
]


def sanitize_block_id(raw: str) -> str:
    s = ID_RE.sub("_", (raw or "").strip().lower()).strip("_")
    return s or "custom_block"


def _hex_to_rgb(h: str, fb: Tuple[int, int, int]) -> Tuple[int, int, int]:
    h = (h or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except Exception:
            pass
    return fb


def make_block_texture_png(
    pattern: str = "runes",
    base_hex: str = "#263044",
    accent_hex: str = "#38bdf8",
) -> bytes:
    """Pure-Python 16x16 procedural block texture PNG generator."""
    b = _hex_to_rgb(base_hex, (38, 48, 68))
    a = _hex_to_rgb(accent_hex, (56, 189, 248))
    dk = (max(0, b[0] - 24), max(0, b[1] - 24), max(0, b[2] - 24), 255)
    lt = (min(255, b[0] + 22), min(255, b[1] + 22), min(255, b[2] + 22), 255)
    hi = (min(255, a[0] + 70), min(255, a[1] + 70), min(255, a[2] + 70), 255)
    ba = (b[0], b[1], b[2], 255)
    aa = (a[0], a[1], a[2], 255)

    W = H = 16
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            border = (x == 0 or x == 15 or y == 0 or y == 15)
            inner_b = (x == 1 or x == 14 or y == 1 or y == 14)
            if pattern == "ore":
                vein = ((x, y) in {(3, 3), (4, 3), (4, 4), (10, 5), (11, 5), (11, 6), (6, 10), (7, 10), (7, 11), (12, 12), (3, 12)})
                vein_hi = ((x, y) in {(4, 3), (11, 5), (7, 10)})
                if vein_hi:
                    c = hi
                elif vein:
                    c = aa
                elif (x * 5 + y * 11) % 7 == 0:
                    c = dk
                elif (x * 3 + y * 7) % 9 == 0:
                    c = lt
                else:
                    c = ba
            elif pattern == "bricks":
                row = y // 4
                mortar = (y % 4 == 0) or ((x + (row % 2) * 4) % 8 == 0)
                if mortar:
                    c = dk
                elif y % 4 == 1:
                    c = lt
                elif (x + y) % 5 == 0:
                    c = aa if (row == 1 and x in (5, 6)) else ba
                else:
                    c = ba
            elif pattern == "crate":
                diag = (abs(x - y) <= 1 or abs(x + y - 15) <= 1) and 2 <= x <= 13 and 2 <= y <= 13
                rivet = (x in (2, 13) and y in (2, 13))
                if border:
                    c = dk
                elif rivet:
                    c = hi
                elif inner_b:
                    c = aa
                elif diag:
                    c = lt
                else:
                    c = ba
            elif pattern == "crystal":
                d = abs(x - 7.5) + abs(y - 7.5)
                if d < 3.5:
                    c = hi
                elif d < 6.5:
                    c = aa
                elif border:
                    c = dk
                else:
                    c = lt if (x + y) % 2 == 0 else ba
            else:  # "runes"
                center_ring = (abs(x - 7.5) <= 3.5 and abs(y - 7.5) <= 3.5) and (
                    abs(x - 7.5) >= 2.5 or abs(y - 7.5) >= 2.5
                )
                center_dot = (6 <= x <= 9 and 6 <= y <= 9) and (x in (7, 8) and y in (7, 8))
                if border:
                    c = dk
                elif inner_b:
                    c = lt
                elif center_dot:
                    c = hi
                elif center_ring:
                    c = aa
                else:
                    c = ba
            raw.extend(c)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def normalize_block(data: dict, namespace: str) -> dict:
    bid = sanitize_block_id(data.get("id") or data.get("name") or "custom_block")
    name = str(data.get("name") or bid.replace("_", " ").title()).strip()
    name_color = str(data.get("name_color") or "aqua").strip()
    if name_color not in TEXT_COLORS:
        name_color = "aqua"
    rarity = str(data.get("rarity") or "uncommon").strip()
    if rarity not in RARITIES:
        rarity = "uncommon"

    lore_raw = data.get("lore") or []
    if isinstance(lore_raw, str):
        lore = [ln.strip() for ln in lore_raw.splitlines() if ln.strip()]
    else:
        lore = [str(ln).strip() for ln in lore_raw if str(ln).strip()]

    backing_block = str(data.get("backing_block") or "minecraft:stone").strip()
    if ":" not in backing_block:
        backing_block = f"minecraft:{backing_block}"

    pattern = str(data.get("pattern") or "runes").strip()
    if pattern not in BLOCK_PATTERNS:
        pattern = "runes"

    texture = str(data.get("texture") or f"{namespace}:block/{bid}").strip()
    valid_hooks = {h["id"] for h in BLOCK_HOOK_TYPES}
    listeners_out: List[dict] = []
    seen = set()
    for l in data.get("listeners") or []:
        if not isinstance(l, dict):
            continue
        hook = str(l.get("hook") or "on_place").strip()
        if hook not in valid_hooks or hook in seen:
            continue
        seen.add(hook)
        handler = str(l.get("handler") or f"{namespace}:blocks/{bid}/{hook}").strip()
        if ":" not in handler:
            handler = f"{namespace}:{handler.lstrip('/')}"
        listeners_out.append({
            "hook": hook,
            "enabled": bool(l.get("enabled", True)),
            "cooldown_ticks": max(0, int(l.get("cooldown_ticks") or 0)),
            "handler": handler,
            "handler_path": handler_to_path(handler),
        })

    return {
        "id": bid,
        "name": name,
        "name_color": name_color,
        "name_bold": bool(data.get("name_bold", False)),
        "rarity": rarity,
        "lore": lore,
        "backing_block": backing_block,
        "drop_self": bool(data.get("drop_self", True)),
        "interactive": bool(data.get("interactive", False)),
        "bright": bool(data.get("bright", False)),
        "place_sound": str(data.get("place_sound") or "minecraft:block.stone.place").strip(),
        "break_sound": str(data.get("break_sound") or "minecraft:block.stone.break").strip(),
        "pattern": pattern,
        "base_color": str(data.get("base_color") or "#263044").strip(),
        "accent_color": str(data.get("accent_color") or "#38bdf8").strip(),
        "texture": texture,
        "block_tag": f"{namespace}.blk.{bid}",
        "place_tag": f"{namespace}.blk.place.{bid}",
        "listeners": listeners_out,
    }


def _build_block_item_components(blk: dict, namespace: str) -> Dict[str, Any]:
    bid = blk["id"]
    name_comp: Dict[str, Any] = {"text": blk["name"], "italic": False}
    if blk["name_color"]:
        name_comp["color"] = blk["name_color"]
    if blk["name_bold"]:
        name_comp["bold"] = True

    comps: Dict[str, Any] = {
        "minecraft:item_model": f"{namespace}:block_{bid}",
        "minecraft:custom_data": {namespace: {"block_id": bid}},
        "minecraft:item_name": name_comp,
        "minecraft:max_stack_size": 64,
        "minecraft:rarity": blk["rarity"],
        "minecraft:entity_data": {
            "id": "minecraft:marker",
            "Tags": [blk["place_tag"]],
        },
    }
    if blk["lore"]:
        comps["minecraft:lore"] = [{"text": ln, "italic": False, "color": "gray"} for ln in blk["lore"]]
    return comps


def _generate_single_block_artifacts(blk: dict, namespace: str) -> dict:
    bid = blk["id"]
    btag = blk["block_tag"]
    ptag = blk["place_tag"]
    backing = blk["backing_block"]
    backing_id_only = backing.split("[", 1)[0]
    model_id = f"{namespace}:block_{bid}"

    dp_files: Dict[str, str] = {}
    rp_files: Dict[str, str] = {}
    tick_lines: List[str] = []

    comps = _build_block_item_components(blk, namespace)
    comp_parts = [f"{k}={_to_snbt(v)}" for k, v in comps.items()]
    give_cmd = f"give @s minecraft:bat_spawn_egg[{','.join(comp_parts)}]"

    # 1. Give placeable block item function
    give_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/give_{bid}.mcfunction"
    dp_files[give_path] = GENERATED_HEADER + f"# Custom Block Item: {blk['name']} ({namespace}:{bid})\n{give_cmd}\n"

    # 2. Loot table for Survival drops (`loot spawn ~ ~ ~ loot <ns>:_mcide/blocks/<id>`)
    loot_path = f"datapack/data/{namespace}/loot_table/{INTERNAL_DIR}/blocks/{bid}.json"
    loot_json = {
        "type": "minecraft:generic",
        "pools": [
            {
                "rolls": 1,
                "entries": [
                    {
                        "type": "minecraft:item",
                        "name": "minecraft:bat_spawn_egg",
                        "functions": [
                            {
                                "function": "minecraft:set_components",
                                "components": comps,
                            }
                        ],
                    }
                ],
            }
        ],
    }
    dp_files[loot_path] = json.dumps(loot_json, indent=2, ensure_ascii=False) + "\n"

    # 3. Place block function (aligns to block center, sets backing block, summons item_display + optional hitbox)
    disp_fields = [
        f'Tags:["{btag}"]',
        'billboard:"fixed"',
        "transformation:{left_rotation:[0.0f,0.0f,0.0f,1.0f],right_rotation:[0.0f,0.0f,0.0f,1.0f],translation:[0.0f,0.0f,0.0f],scale:[1.002f,1.002f,1.002f]}",
        f'item:{{id:"minecraft:paper",count:1,components:{{"minecraft:item_model":{json.dumps(model_id)}}}}}',
    ]
    if blk["bright"]:
        disp_fields.append("brightness:{block:15,sky:15}")
    if blk["interactive"]:
        disp_fields.append(
            "Passengers:[{"
            'id:"minecraft:interaction",'
            f'Tags:["{btag}","{btag}.hitbox"],'
            "width:1.02f,height:1.02f,response:1b"
            "}]"
        )
    summon_disp_cmd = f"summon minecraft:item_display ~ ~ ~ {{{','.join(disp_fields)}}}"

    on_place_hook = next((l for l in blk["listeners"] if l["hook"] == "on_place" and l.get("enabled", True)), None)
    on_break_hook = next((l for l in blk["listeners"] if l["hook"] == "on_break" and l.get("enabled", True)), None)
    on_attack_hook = next((l for l in blk["listeners"] if l["hook"] == "on_attack" and l.get("enabled", True)), None)

    place_lines = [
        GENERATED_HEADER.rstrip("\n"),
        f"# Place Custom Block: {blk['name']} ({namespace}:{bid})",
        f"setblock ~ ~ ~ {backing}",
        summon_disp_cmd,
        f"playsound {blk['place_sound']} block @a ~ ~ ~ 1 1",
    ]
    if on_place_hook:
        place_lines.append(f"function {on_place_hook['handler']}")
    place_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/place_{bid}.mcfunction"
    dp_files[place_path] = "\n".join(place_lines) + "\n"

    # 4. Spawn-from-item dispatcher (converts placed marker -> real custom block!)
    spawn_item_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/spawn_item_{bid}.mcfunction"
    dp_files[spawn_item_path] = (
        GENERATED_HEADER
        + f"execute align xyz positioned ~0.5 ~0.5 ~0.5 run function {namespace}:{INTERNAL_DIR}/blocks/place_{bid}\n"
        + "kill @s\n"
    )
    tick_lines.append(
        f"execute as @e[type=minecraft:marker,tag={ptag}] at @s run function {namespace}:{INTERNAL_DIR}/blocks/spawn_item_{bid}"
    )

    # 5. Break detection & Survival drop handler
    break_lines = [
        GENERATED_HEADER.rstrip("\n"),
        f"# Break Custom Block: {blk['name']} ({namespace}:{bid})",
        f"playsound {blk['break_sound']} block @a ~ ~ ~ 1 1",
    ]
    if on_break_hook:
        break_lines.append(f"function {on_break_hook['handler']}")
    if blk["drop_self"]:
        # Drop custom block item cleanly in Survival (avoid duplicating in Creative? Always drop via loot spawn!)
        break_lines.append(f"loot spawn ~ ~ ~ loot {namespace}:{INTERNAL_DIR}/blocks/{bid}")
    break_lines.append("kill @s")
    break_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/break_{bid}.mcfunction"
    dp_files[break_path] = "\n".join(break_lines) + "\n"

    tick_lines.append(
        f"execute as @e[type=minecraft:item_display,tag={btag}] at @s unless block ~ ~ ~ {backing_id_only} run function {namespace}:{INTERNAL_DIR}/blocks/break_{bid}"
    )

    # 6. Optional interactive hitbox cleanup & on_attack handler
    if blk["interactive"]:
        dp_files[f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/blocks/has_vehicle.json"] = json.dumps(
            {"condition": "minecraft:entity_properties", "entity": "this", "predicate": {"vehicle": {}}},
            indent=2,
            ensure_ascii=False,
        ) + "\n"
        tick_lines.append(
            f"execute as @e[tag={btag}.hitbox] unless predicate {namespace}:{INTERNAL_DIR}/blocks/has_vehicle run kill @s"
        )
        if on_attack_hook:
            atk_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/attack_{bid}.mcfunction"
            dp_files[atk_path] = (
                GENERATED_HEADER
                + "data remove entity @s attack\n"
                + f"execute on vehicle at @s run function {on_attack_hook['handler']}\n"
            )
            tick_lines.append(
                f"execute as @e[tag={btag}.hitbox] if data entity @s attack run function {namespace}:{INTERNAL_DIR}/blocks/attack_{bid}"
            )

    # 7. Cleanup helper
    kill_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks/kill_{bid}.mcfunction"
    dp_files[kill_path] = (
        GENERATED_HEADER
        + f"execute as @e[type=minecraft:item_display,tag={btag}] at @s run setblock ~ ~ ~ minecraft:air\n"
        + f"kill @e[tag={btag}]\n"
        + f"kill @e[tag={btag}.hitbox]\n"
    )

    # 8. Resourcepack 3D Block Item + Cube Model
    rp_files[f"resourcepack/assets/{namespace}/items/block_{bid}.json"] = json.dumps(
        {"model": {"type": "minecraft:model", "model": f"{namespace}:block/{bid}"}},
        indent=2,
        ensure_ascii=False,
    ) + "\n"
    tex_ref = blk["texture"] or f"{namespace}:block/{bid}"
    rp_files[f"resourcepack/assets/{namespace}/models/block/{bid}.json"] = json.dumps(
        {"parent": "minecraft:block/cube_all", "textures": {"all": tex_ref}},
        indent=2,
        ensure_ascii=False,
    ) + "\n"

    return {
        "block": blk,
        "give_command": give_cmd,
        "give_function_id": f"{namespace}:{INTERNAL_DIR}/blocks/give_{bid}",
        "place_function_id": f"{namespace}:{INTERNAL_DIR}/blocks/place_{bid}",
        "kill_function_id": f"{namespace}:{INTERNAL_DIR}/blocks/kill_{bid}",
        "loot_table_id": f"{namespace}:{INTERNAL_DIR}/blocks/{bid}",
        "tick_lines": tick_lines,
        "datapack_files": dp_files,
        "resourcepack_files": rp_files,
    }


def sync_block_listeners_meta(fs: BaseFS, blk: dict, namespace: str) -> List[str]:
    bid = blk["id"]
    btag = blk["block_tag"]
    prefix = f"blk_{bid}_"
    active_ids = set()

    for l in blk.get("listeners") or []:
        hook = l["hook"]
        hpath = handler_to_path(l["handler"])
        if hook in ("on_place", "on_break", "on_attack"):
            if not fs.is_file(hpath):
                fs.write_text(
                    hpath,
                    (
                        f"# Block Lifecycle Handler: {blk['name']} ({hook})\n"
                        f"# Context: @s = block display entity, ~ ~ ~ = block center\n"
                        f"# PackFlux will NEVER overwrite this file.\n\n"
                        f"particle minecraft:happy_villager ~ ~0.6 ~ 0.3 0.3 0.3 0.05 8\n"
                    ),
                )
            continue

        ev_id = f"{prefix}{hook}"
        active_ids.add(ev_id)
        if hook == "on_tick":
            save_listener_meta(
                fs,
                {
                    "id": ev_id,
                    "name": f"{blk['name']} (Tick)",
                    "enabled": l.get("enabled", True),
                    "trigger": "entity_tick",
                    "handler": l["handler"],
                    "entity_type": "minecraft:item_display",
                    "entity_tag": btag,
                    "cooldown_ticks": l.get("cooldown_ticks", 0),
                    "owner_type": "block",
                    "owner_id": bid,
                },
                namespace,
            )
        elif hook == "on_interact":
            save_listener_meta(
                fs,
                {
                    "id": ev_id,
                    "name": f"{blk['name']} (Right-Click)",
                    "enabled": l.get("enabled", True),
                    "trigger": "interacted_with_entity",
                    "handler": l["handler"],
                    "entity_tag": btag,
                    "cooldown_ticks": l.get("cooldown_ticks", 0),
                    "owner_type": "block",
                    "owner_id": bid,
                },
                namespace,
            )

    for path in fs.list_files(f"{META_DIR}/events"):
        if path.endswith(".json"):
            fname = path.split("/")[-1][:-5]
            if fname.startswith(prefix) and fname not in active_ids:
                delete_listener_meta(fs, fname)

    return sorted(active_ids)


def list_blocks(fs: BaseFS, namespace: str) -> List[dict]:
    out: List[dict] = []
    for path in fs.list_files(f"{META_DIR}/blocks"):
        if not path.endswith(".json"):
            continue
        try:
            raw = json.loads(fs.read_text(path))
            if isinstance(raw, dict):
                b = normalize_block(raw, namespace)
                b["give_function_id"] = f"{namespace}:{INTERNAL_DIR}/blocks/give_{b['id']}"
                b["place_function_id"] = f"{namespace}:{INTERNAL_DIR}/blocks/place_{b['id']}"
                out.append(b)
        except Exception:
            continue
    out.sort(key=lambda b: b["id"])
    return out


def save_block_meta(fs: BaseFS, block_data: dict, namespace: str) -> dict:
    blk = normalize_block(block_data, namespace)
    fs.write_text(f"{META_DIR}/blocks/{blk['id']}.json", json.dumps(blk, indent=2, ensure_ascii=False) + "\n")

    # Auto-generate 16x16 block texture if missing
    if ":" in blk["texture"]:
        tns, trel = blk["texture"].split(":", 1)
        tpath = f"resourcepack/assets/{tns}/textures/{trel}.png"
        if not fs.is_file(tpath):
            fs.write_bytes(
                tpath,
                make_block_texture_png(blk["pattern"], blk["base_color"], blk["accent_color"]),
            )

    sync_block_listeners_meta(fs, blk, namespace)
    blk["give_function_id"] = f"{namespace}:{INTERNAL_DIR}/blocks/give_{blk['id']}"
    blk["place_function_id"] = f"{namespace}:{INTERNAL_DIR}/blocks/place_{blk['id']}"
    return blk


def generate_block_texture(
    fs: BaseFS,
    block_id: str,
    pattern: str,
    base_color: str,
    accent_color: str,
    namespace: str,
) -> dict:
    bid = sanitize_block_id(block_id)
    path = f"resourcepack/assets/{namespace}/textures/block/{bid}.png"
    fs.write_bytes(path, make_block_texture_png(pattern, base_color, accent_color))
    return {"id": f"{namespace}:block/{bid}", "path": path}


def delete_block_meta(fs: BaseFS, block_id: str, namespace: str) -> None:
    bid = sanitize_block_id(block_id)
    p = f"{META_DIR}/blocks/{bid}.json"
    if fs.is_file(p):
        fs.delete(p)
    prefix = f"blk_{bid}_"
    for path in fs.list_files(f"{META_DIR}/events"):
        if path.endswith(".json"):
            fname = path.split("/")[-1][:-5]
            if fname.startswith(prefix):
                delete_listener_meta(fs, fname)


def preview_block(block_data: dict, namespace: str) -> dict:
    blk = normalize_block(block_data, namespace)
    return _generate_single_block_artifacts(blk, namespace)


def compile_all_blocks(fs: BaseFS, namespace: str) -> Tuple[List[str], List[str]]:
    blocks = list_blocks(fs, namespace)
    expected_dp: Dict[str, str] = {}
    expected_rp: Dict[str, str] = {}
    tick_lines: List[str] = []

    for blk in blocks:
        art = _generate_single_block_artifacts(blk, namespace)
        expected_dp.update(art["datapack_files"])
        expected_rp.update(art["resourcepack_files"])
        tick_lines.extend(art["tick_lines"])

    managed_dp_prefixes = [
        f"datapack/data/{namespace}/function/{INTERNAL_DIR}/blocks",
        f"datapack/data/{namespace}/loot_table/{INTERNAL_DIR}/blocks",
        f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/blocks",
    ]
    for pfx in managed_dp_prefixes:
        for existing in fs.list_files(pfx):
            if existing not in expected_dp:
                fs.delete(existing)

    written: List[str] = []
    for path, content in sorted(expected_dp.items()):
        fs.write_text(path, content)
        written.append(path)
    for path, content in sorted(expected_rp.items()):
        # Preserve custom 3D block models if user authored elements!
        if "/models/block/" in path and fs.is_file(path):
            try:
                existing_obj = json.loads(fs.read_text(path))
                if isinstance(existing_obj, dict) and existing_obj.get("elements"):
                    continue
            except Exception:
                pass
        fs.write_text(path, content)
        written.append(path)

    return tick_lines, written


def get_block_studio_schema() -> dict:
    return {
        "backing_blocks": BACKING_BLOCKS,
        "patterns": BLOCK_PATTERNS,
        "hook_types": BLOCK_HOOK_TYPES,
        "place_sounds": PLACE_SOUNDS,
        "break_sounds": BREAK_SOUNDS,
        "text_colors": TEXT_COLORS,
        "rarities": RARITIES,
    }
