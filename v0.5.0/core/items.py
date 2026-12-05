"""Minecraft 1.21.11 Custom Item Studio — Schema, Texture Helper, & Datapack+Resourcepack Compiler.

Generates 100% vanilla 1.21.11 files:
- Resourcepack:
    - `resourcepack/assets/<ns>/textures/item/<tex>.png` (uploaded or placeholder)
    - `resourcepack/assets/<ns>/models/item/<id>.json`
    - `resourcepack/assets/<ns>/items/<id>.json` (1.21.4+ client item_model definition)
- Datapack (strictly under `_mcide/items/`):
    - `datapack/data/<ns>/function/_mcide/items/give_<id>.mcfunction`
    - `datapack/data/<ns>/loot_table/_mcide/items/<id>.json`
    - `datapack/data/<ns>/predicate/_mcide/items/holding_<id>.json`
- Per-Item Event Listeners:
    - Synced cleanly into `.mcide/events/item_<id>_<hook>.json` via `core/events.py`,
      stubbing user handlers at `datapack/data/<ns>/function/items/<id>/<hook>.mcfunction`
      and NEVER overwriting hand-written user code.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import struct
import zlib
from typing import Any, Dict, List, Optional, Tuple

from .constants import GENERATED_HEADER, INTERNAL_DIR, META_DIR
from .events import delete_listener_meta, handler_to_path, save_listener_meta
from .mc121_data import ATTRIBUTES, VANILLA_ITEMS
from .vfs import BaseFS

ID_RE = re.compile(r"[^a-z0-9_.-]+")

ITEM_HOOK_TYPES: List[dict] = [
    {"id": "on_use", "label": "Right-Click / Use", "desc": "Uses COAS/WFOAS scoreboard right-click if base item matches, otherwise minecraft:using_item advancement."},
    {"id": "on_consume", "label": "On Consume / Eat", "desc": "Fires when player finishes consuming this item (pair with Consumable component)."},
    {"id": "on_attack", "label": "On Attack Entity", "desc": "Fires when player deals melee damage while holding this item (minecraft:player_hurt_entity)."},
    {"id": "on_kill", "label": "On Kill Entity", "desc": "Fires when player kills an entity while holding this item (minecraft:player_killed_entity)."},
    {"id": "on_interact_entity", "label": "On Right-Click Entity", "desc": "Fires when right-clicking any entity with this item."},
    {"id": "on_use_block", "label": "On Use on Block", "desc": "Fires when right-clicking a block with this item."},
    {"id": "on_tick", "label": "Every Tick (While Held/Equipped)", "desc": "Runs every tick while the item is in the selected slot (mainhand, offhand, head, chest, legs, feet)."},
    {"id": "on_pickup", "label": "On Inventory Pickup / Change", "desc": "Fires when this item is in the player's inventory after an inventory change."},
]

EQUIP_SLOTS = ["head", "chest", "legs", "feet", "body", "mainhand", "offhand", "saddle"]
ATTR_SLOTS = ["mainhand", "offhand", "hand", "head", "chest", "legs", "feet", "armor", "body", "saddle", "any"]
ATTR_OPERATIONS = ["add_value", "add_multiplied_base", "add_multiplied_total"]
CONSUME_ANIMATIONS = ["eat", "drink", "bow", "block", "spyglass", "toot_horn", "brush", "spear", "none"]
RARITIES = ["common", "uncommon", "rare", "epic"]
TEXT_COLORS = [
    "white", "gold", "yellow", "aqua", "green", "light_purple", "red",
    "blue", "dark_aqua", "dark_green", "dark_purple", "dark_red", "gray", "dark_gray",
]
EQUIP_SOUNDS = [
    "minecraft:item.armor.equip_generic",
    "minecraft:item.armor.equip_diamond",
    "minecraft:item.armor.equip_netherite",
    "minecraft:item.armor.equip_iron",
    "minecraft:item.armor.equip_gold",
    "minecraft:item.armor.equip_chain",
    "minecraft:item.armor.equip_leather",
    "minecraft:item.armor.equip_elytra",
    "minecraft:item.armor.equip_turtle",
]
SWING_TYPES = ["none", "whack", "stab"]


def sanitize_item_id(raw: str) -> str:
    clean = ID_RE.sub("_", raw.strip().lower()).strip("_.")
    return clean or "custom_item"


def make_placeholder_png(seed_name: str, accent_hex: str = "") -> bytes:
    """Generate a crisp 16x16 RGBA pixel-art placeholder PNG using pure Python stdlib."""
    digest = hashlib.sha256(seed_name.encode("utf-8")).digest()
    if accent_hex and re.match(r"^#[0-9a-fA-F]{6}$", accent_hex):
        r = int(accent_hex[1:3], 16)
        g = int(accent_hex[3:5], 16)
        b = int(accent_hex[5:7], 16)
    else:
        r = 80 + (digest[0] % 160)
        g = 80 + (digest[1] % 160)
        b = 80 + (digest[2] % 160)

    dark = (max(0, r - 65), max(0, g - 65), max(0, b - 65), 255)
    mid = (r, g, b, 255)
    hi = (min(255, r + 65), min(255, g + 65), min(255, b + 65), 255)
    handle = (132, 94, 60, 255)
    outline = (22, 26, 36, 255)
    clear = (0, 0, 0, 0)

    # Symmetric 16x16 gem/blade icon pattern
    pattern = [
        "................",
        "...........oo...",
        "..........ohmo..",
        ".........ohmmo..",
        "........ohmmmo..",
        ".......ohmmmo...",
        "......ohmmmo....",
        ".....ohmmmo.....",
        "....ohmmmo......",
        "...o.oddo.......",
        "..oHo.oo........",
        "...oHo..........",
        "..oHo.o.........",
        ".oHo............",
        ".oo.............",
        "................",
    ]
    palette = {".": clear, "o": outline, "d": dark, "m": mid, "h": hi, "H": handle}
    raw_rows = bytearray()
    for row in pattern:
        raw_rows.append(0)  # PNG filter type 0
        for ch in row:
            raw_rows.extend(palette[ch])

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _to_snbt(val: Any) -> str:
    """Serialize a Python JSON-like value into clean Minecraft 1.21.11 SNBT."""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        s = repr(val)
        return s
    if isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        return "[" + ",".join(_to_snbt(v) for v in val) + "]"
    if isinstance(val, dict):
        parts = []
        for k, v in val.items():
            key_s = k if re.match(r"^[A-Za-z0-9_.-]+$", str(k)) else json.dumps(str(k), ensure_ascii=False)
            parts.append(f"{key_s}:{_to_snbt(v)}")
        return "{" + ",".join(parts) + "}"
    return json.dumps(val, ensure_ascii=False)


def normalize_item(data: dict, namespace: str) -> dict:
    item_id = sanitize_item_id(str(data.get("id") or data.get("name") or "custom_item"))
    base_item = str(data.get("base_item") or "minecraft:carrot_on_a_stick").strip()
    if ":" not in base_item:
        base_item = f"minecraft:{base_item}"

    max_damage = max(0, int(data.get("max_damage") or 0))
    max_stack = max(1, min(99, int(data.get("max_stack_size") or 1)))
    # Minecraft 1.21+ forbids max_stack_size > 1 on any damageable base item or when max_damage > 0!
    damageable_suffixes = (
        "_sword", "_pickaxe", "_axe", "_shovel", "_hoe", "_helmet", "_chestplate", "_leggings", "_boots",
        "_on_a_stick", "bow", "crossbow", "trident", "shield", "elytra", "flint_and_steel", "shears",
        "fishing_rod", "brush", "mace", "spear",
    )
    if max_damage > 0 or base_item.endswith(damageable_suffixes):
        max_stack = 1

    # Normalize attribute modifiers
    attrs_out: List[dict] = []
    for idx, am in enumerate(data.get("attribute_modifiers") or []):
        if not isinstance(am, dict):
            continue
        attr_type = str(am.get("type") or "minecraft:attack_damage").strip()
        if ":" not in attr_type:
            attr_type = f"minecraft:{attr_type}"
        try:
            amount = float(am.get("amount", 0))
        except (TypeError, ValueError):
            amount = 0.0
        op = str(am.get("operation") or "add_value")
        if op not in ATTR_OPERATIONS:
            op = "add_value"
        slot = str(am.get("slot") or "mainhand")
        if slot not in ATTR_SLOTS:
            slot = "mainhand"
        mod_id = str(am.get("id") or f"{namespace}:{item_id}_mod_{idx + 1}").strip()
        if ":" not in mod_id:
            mod_id = f"{namespace}:{mod_id}"
        attrs_out.append({"type": attr_type, "id": mod_id, "amount": amount, "operation": op, "slot": slot})

    # Normalize equippable block
    eq_in = data.get("equippable") if isinstance(data.get("equippable"), dict) else {}
    eq_slot = str(eq_in.get("slot") or "head")
    if eq_slot not in EQUIP_SLOTS:
        eq_slot = "head"
    equippable = {
        "enabled": bool(eq_in.get("enabled", False)),
        "slot": eq_slot,
        "equip_sound": str(eq_in.get("equip_sound") or "minecraft:item.armor.equip_generic").strip(),
        "asset_id": str(eq_in.get("asset_id") or "").strip(),
        "camera_overlay": str(eq_in.get("camera_overlay") or "").strip(),
        "dispensable": bool(eq_in.get("dispensable", True)),
        "swappable": bool(eq_in.get("swappable", True)),
        "damage_on_hurt": bool(eq_in.get("damage_on_hurt", True)),
        "equip_on_interact": bool(eq_in.get("equip_on_interact", False)),
    }

    # Normalize consumable & food
    cons_in = data.get("consumable") if isinstance(data.get("consumable"), dict) else {}
    anim = str(cons_in.get("animation") or "eat")
    if anim not in CONSUME_ANIMATIONS:
        anim = "eat"
    consumable = {
        "enabled": bool(cons_in.get("enabled", False)),
        "consume_seconds": max(0.05, float(cons_in.get("consume_seconds") or 1.6)),
        "animation": anim,
        "has_consume_particles": bool(cons_in.get("has_consume_particles", True)),
        "food_enabled": bool(cons_in.get("food_enabled", False)),
        "nutrition": max(0, int(cons_in.get("nutrition") or 4)),
        "saturation": max(0.0, float(cons_in.get("saturation") or 2.4)),
        "can_always_eat": bool(cons_in.get("can_always_eat", True)),
    }

    # Normalize 1.21.11 combat extras
    combat_in = data.get("combat") if isinstance(data.get("combat"), dict) else {}
    swing_type = str(combat_in.get("swing_type") or "")
    if swing_type and swing_type not in SWING_TYPES:
        swing_type = ""
    combat = {
        "weapon_enabled": bool(combat_in.get("weapon_enabled", False)),
        "item_damage_per_attack": max(0, int(combat_in.get("item_damage_per_attack") or 1)),
        "disable_blocking_for_seconds": max(0.0, float(combat_in.get("disable_blocking_for_seconds") or 0.0)),
        "swing_type": swing_type,
        "swing_duration": max(1, int(combat_in.get("swing_duration") or 6)),
        "attack_range_enabled": bool(combat_in.get("attack_range_enabled", False)),
        "min_reach": max(0.0, float(combat_in.get("min_reach") or 0.0)),
        "max_reach": max(0.5, float(combat_in.get("max_reach") or 4.5)),
        "hitbox_margin": max(0.0, float(combat_in.get("hitbox_margin") or 0.3)),
    }

    # Normalize per-item listeners
    valid_hooks = {h["id"] for h in ITEM_HOOK_TYPES}
    listeners_out: List[dict] = []
    seen_hooks = set()
    for l in data.get("listeners") or []:
        if not isinstance(l, dict):
            continue
        hook = str(l.get("hook") or "on_use")
        if hook not in valid_hooks or hook in seen_hooks:
            continue
        seen_hooks.add(hook)
        handler = str(l.get("handler") or f"{namespace}:items/{item_id}/{hook}").strip()
        if ":" not in handler:
            handler = f"{namespace}:{handler.lstrip('/')}"
        listeners_out.append({
            "hook": hook,
            "enabled": bool(l.get("enabled", True)),
            "slot": str(l.get("slot") or "mainhand"),
            "cooldown_ticks": max(0, int(l.get("cooldown_ticks") or 0)),
            "handler": handler,
            "handler_path": handler_to_path(handler),
        })

    lore_raw = data.get("lore")
    if isinstance(lore_raw, str):
        lore_lines = [ln for ln in lore_raw.splitlines() if ln.strip()]
    elif isinstance(lore_raw, list):
        lore_lines = [str(ln) for ln in lore_raw if str(ln).strip()]
    else:
        lore_lines = []

    rarity = str(data.get("rarity") or "common")
    if rarity not in RARITIES:
        rarity = "common"

    glint = str(data.get("glint") or "default")
    if glint not in ("default", "on", "off"):
        glint = "default"

    model_parent = str(data.get("model_parent") or "minecraft:item/generated")
    if model_parent not in ("minecraft:item/generated", "minecraft:item/handheld"):
        model_parent = "minecraft:item/generated"

    use_cd_sec = max(0.0, float(data.get("use_cooldown_seconds") or 0.0))

    return {
        "id": item_id,
        "name": str(data.get("name") or item_id.replace("_", " ").title()).strip(),
        "name_color": str(data.get("name_color") or "gold").strip(),
        "name_bold": bool(data.get("name_bold", False)),
        "lore": lore_lines,
        "lore_color": str(data.get("lore_color") or "gray").strip(),
        "base_item": base_item,
        "rarity": rarity,
        "use_custom_model": bool(data.get("use_custom_model", True)),
        "texture": str(data.get("texture") or f"{namespace}:item/{item_id}").strip(),
        "model_parent": model_parent,
        "max_stack_size": max_stack,
        "max_damage": max_damage,
        "unbreakable": bool(data.get("unbreakable", False)),
        "glint": glint,
        "glider": bool(data.get("glider", False)),
        "hide_tooltip": bool(data.get("hide_tooltip", False)),
        "use_cooldown_seconds": use_cd_sec,
        "use_cooldown_group": str(data.get("use_cooldown_group") or f"{namespace}:{item_id}").strip(),
        "extra_custom_data": str(data.get("extra_custom_data") or "").strip(),
        "attribute_modifiers": attrs_out,
        "equippable": equippable,
        "consumable": consumable,
        "combat": combat,
        "listeners": listeners_out,
    }


def _build_components_dict(item: dict, namespace: str) -> Dict[str, Any]:
    """Build exact Minecraft 1.21.11 component map used by both `/give` and `loot_table`."""
    comps: Dict[str, Any] = {}

    if item["use_custom_model"]:
        comps["minecraft:item_model"] = f"{namespace}:{item['id']}"

    # custom_data always carries <ns>:{id:"<item_id>"} so predicates & listeners match cleanly
    cd_obj: Dict[str, Any] = {namespace: {"id": item["id"]}}
    if item["extra_custom_data"]:
        try:
            extra = json.loads(item["extra_custom_data"])
            if isinstance(extra, dict):
                cd_obj[namespace].update(extra)
        except Exception:
            pass
    comps["minecraft:custom_data"] = cd_obj

    name_comp: Dict[str, Any] = {"text": item["name"], "italic": False}
    if item["name_color"]:
        name_comp["color"] = item["name_color"]
    if item["name_bold"]:
        name_comp["bold"] = True
    comps["minecraft:item_name"] = name_comp

    if item["lore"]:
        comps["minecraft:lore"] = [
            {"text": ln, "italic": False, "color": item["lore_color"] or "gray"}
            for ln in item["lore"]
        ]

    if item["rarity"] != "common":
        comps["minecraft:rarity"] = item["rarity"]

    comps["minecraft:max_stack_size"] = item["max_stack_size"]
    if item["max_damage"] > 0:
        comps["minecraft:max_damage"] = item["max_damage"]
    if item["unbreakable"]:
        comps["minecraft:unbreakable"] = {}
    if item["glint"] == "on":
        comps["minecraft:enchantment_glint_override"] = True
    elif item["glint"] == "off":
        comps["minecraft:enchantment_glint_override"] = False
    if item["glider"]:
        comps["minecraft:glider"] = {}
    if item["hide_tooltip"]:
        comps["minecraft:tooltip_display"] = {"hide_tooltip": True}
    if item["use_cooldown_seconds"] > 0:
        comps["minecraft:use_cooldown"] = {
            "seconds": item["use_cooldown_seconds"],
            "cooldown_group": item["use_cooldown_group"] or f"{namespace}:{item['id']}",
        }

    # 1.21.5+ attribute_modifiers is a direct list!
    if item["attribute_modifiers"]:
        comps["minecraft:attribute_modifiers"] = [
            {
                "type": am["type"],
                "id": am["id"],
                "amount": am["amount"],
                "operation": am["operation"],
                "slot": am["slot"],
            }
            for am in item["attribute_modifiers"]
        ]

    eq = item["equippable"]
    if eq["enabled"]:
        eq_comp: Dict[str, Any] = {
            "slot": eq["slot"],
            "dispensable": eq["dispensable"],
            "swappable": eq["swappable"],
            "damage_on_hurt": eq["damage_on_hurt"],
            "equip_on_interact": eq["equip_on_interact"],
        }
        if eq["equip_sound"]:
            eq_comp["equip_sound"] = eq["equip_sound"]
        if eq["asset_id"]:
            eq_comp["asset_id"] = eq["asset_id"]
        if eq["camera_overlay"]:
            eq_comp["camera_overlay"] = eq["camera_overlay"]
        comps["minecraft:equippable"] = eq_comp

    cons = item["consumable"]
    if cons["enabled"]:
        comps["minecraft:consumable"] = {
            "consume_seconds": cons["consume_seconds"],
            "animation": cons["animation"],
            "has_consume_particles": cons["has_consume_particles"],
        }
        if cons["food_enabled"]:
            comps["minecraft:food"] = {
                "nutrition": cons["nutrition"],
                "saturation": cons["saturation"],
                "can_always_eat": cons["can_always_eat"],
            }

    cmb = item["combat"]
    if cmb["weapon_enabled"]:
        comps["minecraft:weapon"] = {
            "item_damage_per_attack": cmb["item_damage_per_attack"],
            "disable_blocking_for_seconds": cmb["disable_blocking_for_seconds"],
        }
    if cmb["swing_type"]:
        comps["minecraft:swing_animation"] = {
            "type": cmb["swing_type"],
            "duration": cmb["swing_duration"],
        }
    if cmb["attack_range_enabled"]:
        comps["minecraft:attack_range"] = {
            "min_reach": cmb["min_reach"],
            "max_reach": cmb["max_reach"],
            "hitbox_margin": cmb["hitbox_margin"],
        }

    return comps


def build_give_command(item: dict, namespace: str, target: str = "@s") -> str:
    comps = _build_components_dict(item, namespace)
    parts = [f"{k}={_to_snbt(v)}" for k, v in comps.items()]
    return f"give {target} {item['base_item']}[{','.join(parts)}]"


def _generate_single_item_artifacts(item: dict, namespace: str) -> dict:
    item_id = item["id"]
    comps = _build_components_dict(item, namespace)
    give_cmd = build_give_command(item, namespace, "@s")

    dp_files: Dict[str, str] = {}
    rp_files: Dict[str, str] = {}

    # 1. Give helper function
    give_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/items/give_{item_id}.mcfunction"
    dp_files[give_path] = (
        GENERATED_HEADER
        + f"# Custom Item: {item['name']} ({namespace}:{item_id})\n"
        + f"{give_cmd}\n"
    )

    # 2. Loot table using 1.21+ minecraft:set_components
    loot_path = f"datapack/data/{namespace}/loot_table/{INTERNAL_DIR}/items/{item_id}.json"
    loot_json = {
        "pools": [
            {
                "rolls": 1,
                "entries": [
                    {
                        "type": "minecraft:item",
                        "name": item["base_item"],
                        "functions": [
                            {
                                "function": "minecraft:set_components",
                                "components": comps,
                            }
                        ],
                    }
                ],
            }
        ]
    }
    dp_files[loot_path] = json.dumps(loot_json, indent=2, ensure_ascii=False) + "\n"

    # 3. Holding predicate (1.21.11 stringified SNBT in predicates.minecraft:custom_data!)
    pred_path = f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/items/holding_{item_id}.json"
    pred_json = {
        "condition": "minecraft:entity_properties",
        "entity": "this",
        "predicate": {
            "equipment": {
                "mainhand": {
                    "items": item["base_item"],
                    "predicates": {
                        "minecraft:custom_data": f'{{{namespace}:{{id:"{item_id}"}}}}',
                    },
                }
            }
        },
    }
    dp_files[pred_path] = json.dumps(pred_json, indent=2, ensure_ascii=False) + "\n"

    # 4. Resourcepack 1.21.4+/1.21.11 item_model + model JSON
    if item["use_custom_model"]:
        rp_item_path = f"resourcepack/assets/{namespace}/items/{item_id}.json"
        rp_item_json = {
            "model": {
                "type": "minecraft:model",
                "model": f"{namespace}:item/{item_id}",
            }
        }
        rp_files[rp_item_path] = json.dumps(rp_item_json, indent=2, ensure_ascii=False) + "\n"

        rp_model_path = f"resourcepack/assets/{namespace}/models/item/{item_id}.json"
        tex_ref = item["texture"] or f"{namespace}:item/{item_id}"
        rp_model_json = {
            "parent": item["model_parent"],
            "textures": {
                "layer0": tex_ref,
            },
        }
        rp_files[rp_model_path] = json.dumps(rp_model_json, indent=2, ensure_ascii=False) + "\n"

    return {
        "item": item,
        "give_command": give_cmd,
        "give_function_id": f"{namespace}:{INTERNAL_DIR}/items/give_{item_id}",
        "loot_table_id": f"{namespace}:{INTERNAL_DIR}/items/{item_id}",
        "predicate_id": f"{namespace}:{INTERNAL_DIR}/items/holding_{item_id}",
        "datapack_files": dp_files,
        "resourcepack_files": rp_files,
    }


def _hook_to_event_trigger(hook: str, base_item: str) -> str:
    if hook == "on_use":
        if base_item == "minecraft:carrot_on_a_stick":
            return "right_click_coas"
        if base_item == "minecraft:warped_fungus_on_a_stick":
            return "right_click_wfoas"
        return "using_item"
    mapping = {
        "on_consume": "consume_item",
        "on_attack": "player_hurt_entity",
        "on_kill": "player_killed_entity",
        "on_interact_entity": "interacted_with_entity",
        "on_use_block": "item_used_on_block",
        "on_tick": "player_tick",
        "on_pickup": "inventory_changed",
    }
    return mapping.get(hook, "using_item")


def sync_item_listeners_meta(fs: BaseFS, item: dict, namespace: str) -> List[str]:
    """Sync `.mcide/events/item_<item_id>_*.json` definitions owned by this custom item."""
    item_id = item["id"]
    prefix = f"item_{item_id}_"
    active_ids = set()

    for l in item.get("listeners") or []:
        ev_id = f"{prefix}{l['hook']}"
        active_ids.add(ev_id)
        trigger = _hook_to_event_trigger(l["hook"], item["base_item"])
        save_listener_meta(
            fs,
            {
                "id": ev_id,
                "name": f"{item['name']} ({l['hook'].replace('_', ' ').title()})",
                "enabled": l.get("enabled", True),
                "trigger": trigger,
                "handler": l["handler"],
                "item_id": item["base_item"],
                "item_custom_data": f'{{{namespace}:{{id:"{item_id}"}}}}',
                "item_slot": l.get("slot") or "mainhand",
                "cooldown_ticks": l.get("cooldown_ticks", 0),
                "owner_type": "item",
                "owner_id": item_id,
            },
            namespace,
        )

    # Remove event metas for hooks unchecked on this item (user handlers remain safe!)
    for path in fs.list_files(f"{META_DIR}/events"):
        if not path.endswith(".json"):
            continue
        fname = path.split("/")[-1][:-5]
        if fname.startswith(prefix) and fname not in active_ids:
            delete_listener_meta(fs, fname)

    return sorted(active_ids)


def list_item_textures(fs: BaseFS, namespace: str) -> List[dict]:
    """List PNG textures in resourcepack/assets/<ns>/textures/ with base64 previews."""
    out: List[dict] = []
    for path in fs.list_files("resourcepack/assets"):
        if not path.endswith(".png"):
            continue
        parts = path.split("/")
        # resourcepack/assets/<ns>/textures/<rest>.png
        if len(parts) >= 5 and parts[3] == "textures":
            ns = parts[2]
            rel_no_ext = "/".join(parts[4:])[:-4]
            try:
                b64 = base64.b64encode(fs.read_bytes(path)).decode("ascii")
            except Exception:
                b64 = ""
            out.append({
                "id": f"{ns}:{rel_no_ext}",
                "path": path,
                "name": parts[-1],
                "base64": b64,
            })
    return out


def list_items(fs: BaseFS, namespace: str) -> List[dict]:
    out: List[dict] = []
    for path in fs.list_files(f"{META_DIR}/items"):
        if not path.endswith(".json"):
            continue
        try:
            raw = json.loads(fs.read_text(path))
            if isinstance(raw, dict):
                it = normalize_item(raw, namespace)
                it["give_function_id"] = f"{namespace}:{INTERNAL_DIR}/items/give_{it['id']}"
                it["loot_table_id"] = f"{namespace}:{INTERNAL_DIR}/items/{it['id']}"
                it["predicate_id"] = f"{namespace}:{INTERNAL_DIR}/items/holding_{it['id']}"
                out.append(it)
        except Exception:
            continue
    out.sort(key=lambda x: x["id"])
    return out


def save_item_meta(fs: BaseFS, item_data: dict, namespace: str) -> dict:
    item = normalize_item(item_data, namespace)
    fs.write_text(f"{META_DIR}/items/{item['id']}.json", json.dumps(item, indent=2, ensure_ascii=False) + "\n")

    # Auto-create placeholder texture ONLY if custom model is enabled and texture file doesn't exist yet
    if item["use_custom_model"] and ":" in item["texture"]:
        tex_ns, tex_rel = item["texture"].split(":", 1)
        tex_path = f"resourcepack/assets/{tex_ns}/textures/{tex_rel}.png"
        if not fs.is_file(tex_path):
            fs.write_bytes(tex_path, make_placeholder_png(item["id"]))

    sync_item_listeners_meta(fs, item, namespace)
    item["give_function_id"] = f"{namespace}:{INTERNAL_DIR}/items/give_{item['id']}"
    item["loot_table_id"] = f"{namespace}:{INTERNAL_DIR}/items/{item['id']}"
    item["predicate_id"] = f"{namespace}:{INTERNAL_DIR}/items/holding_{item['id']}"
    return item


def delete_item_meta(fs: BaseFS, item_id: str, namespace: str) -> None:
    iid = sanitize_item_id(item_id)
    meta_path = f"{META_DIR}/items/{iid}.json"
    if fs.is_file(meta_path):
        fs.delete(meta_path)
    # Remove owned event definitions (keeping user handlers safe!)
    prefix = f"item_{iid}_"
    for path in fs.list_files(f"{META_DIR}/events"):
        if path.endswith(".json"):
            fname = path.split("/")[-1][:-5]
            if fname.startswith(prefix):
                delete_listener_meta(fs, fname)


def preview_item(item_data: dict, namespace: str) -> dict:
    item = normalize_item(item_data, namespace)
    return _generate_single_item_artifacts(item, namespace)


def compile_all_items(fs: BaseFS, namespace: str) -> List[str]:
    """Compile all `.mcide/items/*.json` into `_mcide/items/` DP plumbing + RP item models."""
    items = list_items(fs, namespace)
    expected_dp: Dict[str, str] = {}
    expected_rp: Dict[str, str] = {}

    for it in items:
        art = _generate_single_item_artifacts(it, namespace)
        expected_dp.update(art["datapack_files"])
        expected_rp.update(art["resourcepack_files"])

    # Prune stale _mcide/items/ files in datapack (never prune user textures!)
    managed_dp_prefixes = [
        f"datapack/data/{namespace}/function/{INTERNAL_DIR}/items",
        f"datapack/data/{namespace}/loot_table/{INTERNAL_DIR}/items",
        f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/items",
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
        fs.write_text(path, content)
        written.append(path)

    return written


def get_item_studio_schema() -> dict:
    return {
        "base_items": VANILLA_ITEMS,
        "attributes": ATTRIBUTES,
        "equip_slots": EQUIP_SLOTS,
        "attr_slots": ATTR_SLOTS,
        "attr_operations": ATTR_OPERATIONS,
        "consume_animations": CONSUME_ANIMATIONS,
        "rarities": RARITIES,
        "text_colors": TEXT_COLORS,
        "equip_sounds": EQUIP_SOUNDS,
        "swing_types": SWING_TYPES,
        "hook_types": ITEM_HOOK_TYPES,
    }
