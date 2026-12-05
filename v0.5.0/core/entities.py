"""Minecraft 1.21.11 Custom Entity Studio — Mob & Display+Interaction Rig Compiler.

Generates 100% vanilla 1.21.11 files:
- Datapack (strictly under `_mcide/entities/`):
    - `datapack/data/<ns>/function/_mcide/entities/summon_<id>.mcfunction`
    - `datapack/data/<ns>/function/_mcide/entities/init_<id>.mcfunction` (when on_spawn enabled)
    - `datapack/data/<ns>/function/_mcide/entities/kill_<id>.mcfunction`
    - `datapack/data/<ns>/function/_mcide/entities/give_spawn_<id>.mcfunction` (optional spawn egg)
    - `datapack/data/<ns>/predicate/_mcide/entities/is_<id>.json`
- Resourcepack (when custom display model rig is enabled):
    - `resourcepack/assets/<ns>/items/entity_<id>.json`
    - `resourcepack/assets/<ns>/models/item/entity_<id>.json`
    - `resourcepack/assets/<ns>/textures/item/entity_<id>.png`
- Lifecycle Event Listeners (`on_spawn`, `on_tick`, `on_interact`, `on_hurt`, `on_death`):
    - Wired cleanly via `core/events.py` (stubbing user handlers in `function/entities/<id>/<hook>.mcfunction`
      and NEVER overwriting hand-written user code).
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .constants import GENERATED_HEADER, INTERNAL_DIR, META_DIR
from .events import delete_listener_meta, handler_to_path, save_listener_meta
from .items import (
    TEXT_COLORS,
    _build_components_dict,
    _to_snbt,
    list_items,
    make_placeholder_png,
)
from .mc121_data import ATTRIBUTES, ENTITY_TYPES, VANILLA_ITEMS
from .models_anim import build_rig_passenger_nbt_list, list_models
from .vfs import BaseFS

ID_RE = re.compile(r"[^a-z0-9_.-]+")

ENTITY_HOOK_TYPES: List[dict] = [
    {"id": "on_spawn", "label": "On Spawn", "desc": "Runs once as/at the entity immediately when summoned or spawned via its spawn egg."},
    {"id": "on_tick", "label": "Every Tick (Entity AI Loop)", "desc": "Runs every tick as/at every live instance (@e[tag=<ns>.ent.<id>])."},
    {"id": "on_interact", "label": "On Player Right-Click", "desc": "Fires when a player right-clicks this entity (or its interaction hitbox)."},
    {"id": "on_attack", "label": "On Player Left-Click / Punch Hitbox", "desc": "Fires when a player left-clicks/punches a Display+Interaction hitbox (runs as the rig root @s)."},
    {"id": "on_hurt", "label": "On Player Attack / Hurt", "desc": "Fires when a player deals damage to this entity."},
    {"id": "on_death", "label": "On Player Kill / Death", "desc": "Fires when a player kills this entity."},
]

EQUIP_SLOTS_ENTITY = ["mainhand", "offhand", "head", "chest", "legs", "feet", "body"]
BILLBOARD_MODES = ["fixed", "vertical", "horizontal", "center"]
DISPLAY_TYPES = ["minecraft:item_display", "minecraft:block_display", "minecraft:text_display"]
SPAWN_EGG_BASES = [
    "minecraft:zombie_spawn_egg",
    "minecraft:skeleton_spawn_egg",
    "minecraft:creeper_spawn_egg",
    "minecraft:villager_spawn_egg",
    "minecraft:iron_golem_spawn_egg",
    "minecraft:warden_spawn_egg",
    "minecraft:breeze_spawn_egg",
    "minecraft:allay_spawn_egg",
    "minecraft:wolf_spawn_egg",
]


def sanitize_entity_id(raw: str) -> str:
    clean = ID_RE.sub("_", raw.strip().lower()).strip("_.")
    return clean or "custom_entity"


def _fmt_f(val: float) -> str:
    s = f"{float(val):.4f}".rstrip("0").rstrip(".")
    if "." not in s:
        s += ".0"
    return f"{s}f"


def _fmt_d(val: float) -> str:
    s = f"{float(val):.4f}".rstrip("0").rstrip(".")
    if "." not in s:
        s += ".0"
    return f"{s}d"


def normalize_entity(data: dict, namespace: str) -> dict:
    ent_id = sanitize_entity_id(str(data.get("id") or data.get("name") or "custom_entity"))
    mode = "display" if str(data.get("mode")) == "display" else "mob"
    base_entity = str(
        data.get("base_entity") or ("minecraft:item_display" if mode == "display" else "minecraft:zombie")
    ).strip()
    if ":" not in base_entity:
        base_entity = f"minecraft:{base_entity}"

    extra_tags_raw = data.get("extra_tags")
    if isinstance(extra_tags_raw, str):
        extra_tags = [t.strip() for t in extra_tags_raw.split(",") if t.strip()]
    elif isinstance(extra_tags_raw, list):
        extra_tags = [str(t).strip() for t in extra_tags_raw if str(t).strip()]
    else:
        extra_tags = []

    # Attributes list
    attrs_out: List[dict] = []
    for a in data.get("attributes") or []:
        if not isinstance(a, dict):
            continue
        aid = str(a.get("id") or "minecraft:max_health").strip()
        if ":" not in aid:
            aid = f"minecraft:{aid}"
        try:
            base_val = float(a.get("base", 20.0))
        except (TypeError, ValueError):
            base_val = 20.0
        attrs_out.append({"id": aid, "base": base_val})

    # Equipment list
    equip_out: List[dict] = []
    seen_slots = set()
    for eq in data.get("equipment") or []:
        if not isinstance(eq, dict):
            continue
        slot = str(eq.get("slot") or "mainhand")
        if slot not in EQUIP_SLOTS_ENTITY or slot in seen_slots:
            continue
        item_ref = str(eq.get("item") or "").strip()
        if not item_ref:
            continue
        seen_slots.add(slot)
        try:
            drop_chance = max(0.0, min(1.0, float(eq.get("drop_chance", 0.0))))
        except (TypeError, ValueError):
            drop_chance = 0.0
        equip_out.append({"slot": slot, "item": item_ref, "drop_chance": drop_chance})

    # Display rig config (used either as root for mode="display" or passenger for mode="mob")
    rig_in = data.get("display_rig") if isinstance(data.get("display_rig"), dict) else {}
    bb = str(rig_in.get("billboard") or "fixed")
    if bb not in BILLBOARD_MODES:
        bb = "fixed"
    display_rig = {
        "enabled": bool(rig_in.get("enabled", mode == "display")),
        "use_custom_model": bool(rig_in.get("use_custom_model", True)),
        "texture": str(rig_in.get("texture") or f"{namespace}:item/entity_{ent_id}").strip(),
        "block_state": str(rig_in.get("block_state") or "minecraft:diamond_block").strip(),
        "display_text": str(rig_in.get("display_text") or data.get("name") or ent_id).strip(),
        "billboard": bb,
        "scale_x": float(rig_in.get("scale_x", 1.5)),
        "scale_y": float(rig_in.get("scale_y", 1.5)),
        "scale_z": float(rig_in.get("scale_z", 1.5)),
        "trans_y": float(rig_in.get("trans_y", 0.5)),
        "bright": bool(rig_in.get("bright", True)),
        "hide_base_mob": bool(rig_in.get("hide_base_mob", False)),
    }

    # Interaction hitbox passenger (especially useful in display mode)
    int_in = data.get("interaction") if isinstance(data.get("interaction"), dict) else {}
    interaction = {
        "enabled": bool(int_in.get("enabled", mode == "display")),
        "width": max(0.1, float(int_in.get("width", 1.0))),
        "height": max(0.1, float(int_in.get("height", 1.5))),
        "response": bool(int_in.get("response", True)),
    }

    # Lifecycle listeners
    valid_hooks = {h["id"] for h in ENTITY_HOOK_TYPES}
    listeners_out: List[dict] = []
    seen_hooks = set()
    for l in data.get("listeners") or []:
        if not isinstance(l, dict):
            continue
        hook = str(l.get("hook") or "on_spawn")
        if hook not in valid_hooks or hook in seen_hooks:
            continue
        seen_hooks.add(hook)
        handler = str(l.get("handler") or f"{namespace}:entities/{ent_id}/{hook}").strip()
        if ":" not in handler:
            handler = f"{namespace}:{handler.lstrip('/')}"
        listeners_out.append({
            "hook": hook,
            "enabled": bool(l.get("enabled", True)),
            "cooldown_ticks": max(0, int(l.get("cooldown_ticks") or 0)),
            "handler": handler,
            "handler_path": handler_to_path(handler),
        })

    spawn_egg_base = str(data.get("spawn_egg_base") or "minecraft:zombie_spawn_egg").strip()
    if ":" not in spawn_egg_base:
        spawn_egg_base = f"minecraft:{spawn_egg_base}"

    return {
        "id": ent_id,
        "name": str(data.get("name") or ent_id.replace("_", " ").title()).strip(),
        "name_color": str(data.get("name_color") or "aqua").strip(),
        "name_bold": bool(data.get("name_bold", False)),
        "name_visible": bool(data.get("name_visible", True)),
        "mode": mode,
        "base_entity": base_entity,
        "entity_tag": f"{namespace}.ent.{ent_id}",
        "extra_tags": extra_tags,
        "no_ai": bool(data.get("no_ai", False)),
        "silent": bool(data.get("silent", False)),
        "invulnerable": bool(data.get("invulnerable", False)),
        "no_gravity": bool(data.get("no_gravity", False)),
        "glowing": bool(data.get("glowing", False)),
        "persistent": bool(data.get("persistent", True)),
        "invisible": bool(data.get("invisible", False)),
        "death_loot_table": str(data.get("death_loot_table") or "").strip(),
        "attributes": attrs_out,
        "equipment": equip_out,
        "display_rig": display_rig,
        "animated_model": str(data.get("animated_model") or "").strip(),
        "default_anim": str(data.get("default_anim") or "").strip(),
        "auto_locomotion": bool(data.get("auto_locomotion", True)),
        "interaction": interaction,
        "generate_spawn_item": bool(data.get("generate_spawn_item", True)),
        "spawn_egg_base": spawn_egg_base,
        "listeners": listeners_out,
    }


def _resolve_equip_item_snbt(item_ref: str, custom_items_by_id: Dict[str, dict], namespace: str) -> str:
    """Resolve either a PackForge custom item (`custom:<id>`) or vanilla item into 1.21.11 item_stack SNBT."""
    if item_ref.startswith("custom:"):
        cid = item_ref[len("custom:"):]
        citem = custom_items_by_id.get(cid)
        if citem:
            comps = _build_components_dict(citem, namespace)
            return f'{{id:{json.dumps(citem["base_item"])},count:1,components:{_to_snbt(comps)}}}'
    clean = item_ref if ":" in item_ref else f"minecraft:{item_ref}"
    return f"{{id:{json.dumps(clean)},count:1}}"


def _build_display_fields(ent: dict, namespace: str) -> List[str]:
    rig = ent["display_rig"]
    fields: List[str] = [
        f'billboard:"{rig["billboard"]}"',
        (
            "transformation:{"
            "left_rotation:[0.0f,0.0f,0.0f,1.0f],"
            "right_rotation:[0.0f,0.0f,0.0f,1.0f],"
            f"translation:[0.0f,{_fmt_f(rig['trans_y'])},0.0f],"
            f"scale:[{_fmt_f(rig['scale_x'])},{_fmt_f(rig['scale_y'])},{_fmt_f(rig['scale_z'])}]"
            "}"
        ),
        "teleport_duration:2",
        "interpolation_duration:2",
    ]
    if rig["bright"]:
        fields.append("brightness:{block:15,sky:15}")
    if ent["mode"] == "display" and ent["base_entity"] == "minecraft:block_display":
        fields.append(f'block_state:{{Name:{json.dumps(rig["block_state"])}}}')
    elif ent["mode"] == "display" and ent["base_entity"] == "minecraft:text_display":
        txt_comp = {"text": rig["display_text"] or ent["name"], "color": ent["name_color"] or "white"}
        if ent["name_bold"]:
            txt_comp["bold"] = True
        fields.append(f"text:{_to_snbt(txt_comp)}")
    else:
        # item_display using our custom RP item_model
        model_id = f"{namespace}:entity_{ent['id']}"
        fields.append(
            f'item:{{id:"minecraft:paper",count:1,components:{{"minecraft:item_model":{json.dumps(model_id)}}}}}'
        )
    return fields


def _build_entity_nbt(
    ent: dict,
    namespace: str,
    custom_items_by_id: Dict[str, dict],
    models_by_id: Optional[Dict[str, dict]] = None,
    extra_temp_tag: Optional[str] = None,
    include_id_key: bool = False,
) -> str:
    """Build exact Minecraft 1.21.11 SNBT compound for `summon` or `entity_data`."""
    fields: List[str] = []
    if include_id_key:
        fields.append(f'id:{json.dumps(ent["base_entity"])}')

    bound_rig = (models_by_id or {}).get(ent.get("animated_model") or "")

    # Tags
    tags = [ent["entity_tag"]] + [t for t in ent["extra_tags"] if t != ent["entity_tag"]]
    if bound_rig:
        if bound_rig["rig_tag"] not in tags:
            tags.append(bound_rig["rig_tag"])
        anim_ids = {a["id"] for a in bound_rig.get("animations") or []}
        if ent["mode"] == "mob" and ent.get("auto_locomotion", True) and {"idle", "walk"}.issubset(anim_ids):
            loco_tag = f"{bound_rig['rig_tag']}.auto_loco"
            if loco_tag not in tags:
                tags.append(loco_tag)
    if extra_temp_tag:
        tags.append(extra_temp_tag)
    fields.append("Tags:[" + ",".join(json.dumps(t) for t in tags) + "]")

    # 1.21.5+ CustomName is a direct SNBT text component (not an escaped JSON string!)
    if ent["name"]:
        cn: Dict[str, Any] = {"text": ent["name"]}
        if ent["name_color"]:
            cn["color"] = ent["name_color"]
        if ent["name_bold"]:
            cn["bold"] = True
        fields.append(f"CustomName:{_to_snbt(cn)}")
        if ent["name_visible"]:
            fields.append("CustomNameVisible:1b")

    # Common flags
    if ent["silent"]:
        fields.append("Silent:1b")
    if ent["invulnerable"]:
        fields.append("Invulnerable:1b")
    if ent["no_gravity"]:
        fields.append("NoGravity:1b")
    if ent["glowing"]:
        fields.append("Glowing:1b")

    passengers: List[str] = []

    if ent["mode"] == "mob":
        if ent["no_ai"]:
            fields.append("NoAI:1b")
        if ent["persistent"]:
            fields.append("PersistenceRequired:1b")
        if ent["invisible"] or bound_rig or (ent["display_rig"]["enabled"] and ent["display_rig"]["hide_base_mob"]):
            if ent["base_entity"] == "minecraft:armor_stand":
                fields.append("Invisible:1b")
            else:
                fields.append("Invisible:1b")
                fields.append('active_effects:[{id:"minecraft:invisibility",duration:-1,show_particles:0b}]')
        if ent["death_loot_table"]:
            fields.append(f'DeathLootTable:{json.dumps(ent["death_loot_table"])}')

        # Attributes + auto-sync Health to max_health!
        if ent["attributes"]:
            attr_entries = []
            max_hp: Optional[float] = None
            for a in ent["attributes"]:
                attr_entries.append(f'{{id:{json.dumps(a["id"])},base:{_fmt_d(a["base"])}}}')
                if a["id"] == "minecraft:max_health":
                    max_hp = a["base"]
            fields.append("attributes:[" + ",".join(attr_entries) + "]")
            if max_hp is not None and max_hp > 0:
                fields.append(f"Health:{_fmt_f(max_hp)}")

        # 1.21.5+ equipment & drop_chances
        if ent["equipment"]:
            eq_parts = []
            dc_parts = []
            for eq in ent["equipment"]:
                stack_snbt = _resolve_equip_item_snbt(eq["item"], custom_items_by_id, namespace)
                eq_parts.append(f'{eq["slot"]}:{stack_snbt}')
                dc_parts.append(f'{eq["slot"]}:{_fmt_f(eq["drop_chance"])}')
            fields.append("equipment:{" + ",".join(eq_parts) + "}")
            fields.append("drop_chances:{" + ",".join(dc_parts) + "}")

        # Multi-bone Animated 3D Rig takes precedence if bound; otherwise optional single display_rig
        if bound_rig:
            passengers.extend(build_rig_passenger_nbt_list(bound_rig, namespace))
        elif ent["display_rig"]["enabled"]:
            rig_fields = [
                'id:"minecraft:item_display"',
                f'Tags:["{ent["entity_tag"]}.rig"]',
            ] + _build_display_fields(ent, namespace)
            passengers.append("{" + ",".join(rig_fields) + "}")
    else:
        # Display root mode
        if bound_rig:
            passengers.extend(build_rig_passenger_nbt_list(bound_rig, namespace))
        else:
            fields.extend(_build_display_fields(ent, namespace))

    # Optional Interaction hitbox passenger
    if ent["interaction"]["enabled"]:
        inter = ent["interaction"]
        resp = "1b" if inter["response"] else "0b"
        passengers.append(
            "{"
            'id:"minecraft:interaction",'
            f'Tags:["{ent["entity_tag"]}","{ent["entity_tag"]}.hitbox"],'
            f"width:{_fmt_f(inter['width'])},"
            f"height:{_fmt_f(inter['height'])},"
            f"response:{resp}"
            "}"
        )

    if passengers:
        fields.append("Passengers:[" + ",".join(passengers) + "]")

    return "{" + ",".join(fields) + "}"


def _generate_single_entity_artifacts(
    ent: dict,
    namespace: str,
    custom_items_by_id: Dict[str, dict],
    models_by_id: Optional[Dict[str, dict]] = None,
) -> dict:
    ent_id = ent["id"]
    tag = ent["entity_tag"]
    bound_rig = (models_by_id or {}).get(ent.get("animated_model") or "")
    default_anim = ent.get("default_anim") or ""
    has_default_anim = bool(bound_rig and default_anim and any(a["id"] == default_anim for a in bound_rig.get("animations") or []))
    spawn_hook = next((l for l in ent["listeners"] if l["hook"] == "on_spawn" and l.get("enabled", True)), None)
    needs_init = bool(spawn_hook or has_default_anim)
    temp_tag = f"{namespace}.{INTERNAL_DIR}.spawning_{ent_id}" if needs_init else None

    summon_nbt = _build_entity_nbt(
        ent,
        namespace,
        custom_items_by_id,
        models_by_id=models_by_id,
        extra_temp_tag=temp_tag,
        include_id_key=False,
    )
    summon_cmd = f"summon {ent['base_entity']} ~ ~ ~ {summon_nbt}"

    dp_files: Dict[str, str] = {}
    rp_files: Dict[str, str] = {}
    tick_lines: List[str] = []

    # 1. Summon helper function
    summon_lines = [
        GENERATED_HEADER.rstrip("\n"),
        f"# Custom Entity: {ent['name']} ({namespace}:{ent_id})",
        summon_cmd,
    ]
    if needs_init and temp_tag:
        summon_lines.append(f"execute as @e[tag={temp_tag}] at @s run function {namespace}:{INTERNAL_DIR}/entities/init_{ent_id}")
        init_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities/init_{ent_id}.mcfunction"
        init_lines = [GENERATED_HEADER.rstrip("\n"), f"tag @s remove {temp_tag}"]
        if has_default_anim and bound_rig:
            init_lines.append(f"function {namespace}:{INTERNAL_DIR}/models/{bound_rig['id']}/play_{default_anim}")
        if spawn_hook:
            init_lines.append(f"function {spawn_hook['handler']}")
        dp_files[init_path] = "\n".join(init_lines) + "\n"
        # Also catch spawn-egg spawns cleanly on tick!
        tick_lines.append(
            f"execute as @e[tag={temp_tag}] at @s run function {namespace}:{INTERNAL_DIR}/entities/init_{ent_id}"
        )

    summon_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities/summon_{ent_id}.mcfunction"
    dp_files[summon_path] = "\n".join(summon_lines) + "\n"

    # 2. Cleanup/kill helper function
    kill_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities/kill_{ent_id}.mcfunction"
    kill_extra = f"kill @e[tag={bound_rig['rig_tag']}.bone]\n" if bound_rig else ""
    dp_files[kill_path] = (
        GENERATED_HEADER
        + f"kill @e[tag={tag}]\n"
        + f"kill @e[tag={tag}.rig]\n"
        + f"kill @e[tag={tag}.hitbox]\n"
        + kill_extra
    )

    # 2b. Automatic rig yaw-sync & orphan passenger cleanup on tick
    has_rig_passenger = (not bound_rig) and ent["mode"] == "mob" and ent["display_rig"]["enabled"]
    has_hitbox_passenger = ent["interaction"]["enabled"]
    if has_rig_passenger or has_hitbox_passenger:
        veh_pred_path = f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/entities/has_vehicle.json"
        dp_files[veh_pred_path] = json.dumps(
            {
                "condition": "minecraft:entity_properties",
                "entity": "this",
                "predicate": {"vehicle": {}},
            },
            indent=2,
            ensure_ascii=False,
        ) + "\n"
    if has_rig_passenger:
        tick_lines.append(
            f"execute as @e[tag={tag}] rotated as @s on passengers if entity @s[tag={tag}.rig] run rotate @s ~ 0"
        )
        tick_lines.append(
            f"execute as @e[tag={tag}.rig] unless predicate {namespace}:{INTERNAL_DIR}/entities/has_vehicle run kill @s"
        )
    if has_hitbox_passenger:
        tick_lines.append(
            f"execute as @e[tag={tag}.hitbox] unless predicate {namespace}:{INTERNAL_DIR}/entities/has_vehicle run kill @s"
        )
        attack_hook = next((l for l in ent["listeners"] if l["hook"] == "on_attack" and l.get("enabled", True)), None)
        if attack_hook:
            atk_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities/attack_{ent_id}.mcfunction"
            dp_files[atk_path] = (
                GENERATED_HEADER
                + "data remove entity @s attack\n"
                + f"execute on vehicle at @s run function {attack_hook['handler']}\n"
            )
            tick_lines.append(
                f"execute as @e[tag={tag}.hitbox] if data entity @s attack run function {namespace}:{INTERNAL_DIR}/entities/attack_{ent_id}"
            )

    # 3. Entity Predicate (`is_<id>`)
    pred_path = f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/entities/is_{ent_id}.json"
    pred_json = {
        "condition": "minecraft:entity_properties",
        "entity": "this",
        "predicate": {
            "nbt": f'{{Tags:["{tag}"]}}',
        },
    }
    dp_files[pred_path] = json.dumps(pred_json, indent=2, ensure_ascii=False) + "\n"

    # 4. Optional Spawn Egg helper function
    give_spawn_cmd = ""
    if ent["generate_spawn_item"]:
        egg_entity_nbt = _build_entity_nbt(
            ent,
            namespace,
            custom_items_by_id,
            models_by_id=models_by_id,
            extra_temp_tag=temp_tag,
            include_id_key=True,
        )
        egg_name = {"text": f"Spawn {ent['name']}", "italic": False, "color": ent["name_color"] or "aqua"}
        give_spawn_cmd = (
            f"give @s {ent['spawn_egg_base']}["
            f"minecraft:item_name={_to_snbt(egg_name)},"
            f'minecraft:custom_data={{{namespace}:{{spawn_entity:"{ent_id}"}}}},'
            f"minecraft:entity_data={egg_entity_nbt}"
            "]"
        )
        egg_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities/give_spawn_{ent_id}.mcfunction"
        dp_files[egg_path] = GENERATED_HEADER + f"# Spawn Egg for {ent['name']}\n{give_spawn_cmd}\n"

    # 5. Optional Resourcepack display model files
    needs_rp_model = (
        ent["display_rig"]["enabled"]
        and ent["display_rig"]["use_custom_model"]
        and not (ent["mode"] == "display" and ent["base_entity"] in ("minecraft:block_display", "minecraft:text_display"))
    )
    if needs_rp_model:
        model_key = f"entity_{ent_id}"
        rp_item_path = f"resourcepack/assets/{namespace}/items/{model_key}.json"
        rp_files[rp_item_path] = json.dumps(
            {"model": {"type": "minecraft:model", "model": f"{namespace}:item/{model_key}"}},
            indent=2,
            ensure_ascii=False,
        ) + "\n"

        rp_model_path = f"resourcepack/assets/{namespace}/models/item/{model_key}.json"
        tex_ref = ent["display_rig"]["texture"] or f"{namespace}:item/{model_key}"
        rp_files[rp_model_path] = json.dumps(
            {"parent": "minecraft:item/generated", "textures": {"layer0": tex_ref}},
            indent=2,
            ensure_ascii=False,
        ) + "\n"

    return {
        "entity": ent,
        "summon_command": summon_cmd,
        "give_spawn_command": give_spawn_cmd,
        "summon_function_id": f"{namespace}:{INTERNAL_DIR}/entities/summon_{ent_id}",
        "kill_function_id": f"{namespace}:{INTERNAL_DIR}/entities/kill_{ent_id}",
        "spawn_function_id": f"{namespace}:{INTERNAL_DIR}/entities/give_spawn_{ent_id}" if ent["generate_spawn_item"] else "",
        "predicate_id": f"{namespace}:{INTERNAL_DIR}/entities/is_{ent_id}",
        "tick_lines": tick_lines,
        "datapack_files": dp_files,
        "resourcepack_files": rp_files,
    }


def sync_entity_listeners_meta(fs: BaseFS, ent: dict, namespace: str) -> List[str]:
    """Sync lifecycle event listeners (`on_tick`, `on_interact`, `on_hurt`, `on_death`) + stub `on_spawn`."""
    ent_id = ent["id"]
    tag = ent["entity_tag"]
    prefix = f"ent_{ent_id}_"
    active_ids = set()

    trigger_map = {
        "on_tick": "entity_tick",
        "on_interact": "interacted_with_entity",
        "on_hurt": "player_hurt_entity",
        "on_death": "player_killed_entity",
    }

    for l in ent.get("listeners") or []:
        hook = l["hook"]
        hpath = handler_to_path(l["handler"])
        if hook == "on_spawn":
            # on_spawn is invoked directly by init_<id>; stub user handler if missing!
            if not fs.is_file(hpath):
                fs.write_text(
                    hpath,
                    (
                        f"# Entity Lifecycle Handler: {ent['name']} (On Spawn)\n"
                        f"# Context: @s = newly spawned {ent['id']}, ~ ~ ~ = spawn location\n"
                        f"# PackForge will NEVER overwrite this file.\n\n"
                        f"particle minecraft:happy_villager ~ ~1 ~ 0.4 0.4 0.4 0.05 12\n"
                    ),
                )
            continue

        if hook == "on_attack":
            if not fs.is_file(hpath):
                fs.write_text(
                    hpath,
                    (
                        f"# Entity Lifecycle Handler: {ent['name']} (On Left-Click / Punch Hitbox)\n"
                        f"# Context: @s = this {ent['id']} rig root, ~ ~ ~ = its position\n"
                        f"# PackForge will NEVER overwrite this file.\n\n"
                        f"particle minecraft:crit ~ ~1 ~ 0.3 0.3 0.3 0.05 8\n"
                        f"playsound minecraft:block.anvil.land master @a ~ ~ ~ 0.6 1.4\n"
                    ),
                )
            continue

        ev_id = f"{prefix}{hook}"
        active_ids.add(ev_id)
        save_listener_meta(
            fs,
            {
                "id": ev_id,
                "name": f"{ent['name']} ({hook.replace('_', ' ').title()})",
                "enabled": l.get("enabled", True),
                "trigger": trigger_map[hook],
                "handler": l["handler"],
                "entity_type": ent["base_entity"] if hook == "on_tick" else "",
                "entity_tag": tag,
                "cooldown_ticks": l.get("cooldown_ticks", 0),
                "owner_type": "entity",
                "owner_id": ent_id,
            },
            namespace,
        )

    # Prune unchecked entity event definitions
    for path in fs.list_files(f"{META_DIR}/events"):
        if path.endswith(".json"):
            fname = path.split("/")[-1][:-5]
            if fname.startswith(prefix) and fname not in active_ids:
                delete_listener_meta(fs, fname)

    return sorted(active_ids)


def list_entities(fs: BaseFS, namespace: str) -> List[dict]:
    out: List[dict] = []
    for path in fs.list_files(f"{META_DIR}/entities"):
        if not path.endswith(".json"):
            continue
        try:
            raw = json.loads(fs.read_text(path))
            if isinstance(raw, dict):
                ent = normalize_entity(raw, namespace)
                ent["summon_function_id"] = f"{namespace}:{INTERNAL_DIR}/entities/summon_{ent['id']}"
                ent["spawn_function_id"] = f"{namespace}:{INTERNAL_DIR}/entities/give_spawn_{ent['id']}" if ent["generate_spawn_item"] else ""
                out.append(ent)
        except Exception:
            continue
    out.sort(key=lambda e: e["id"])
    return out


def save_entity_meta(fs: BaseFS, entity_data: dict, namespace: str) -> dict:
    ent = normalize_entity(entity_data, namespace)
    fs.write_text(f"{META_DIR}/entities/{ent['id']}.json", json.dumps(ent, indent=2, ensure_ascii=False) + "\n")

    # Auto-create placeholder PNG if custom display model is enabled and texture file doesn't exist yet
    rig = ent["display_rig"]
    needs_tex = (
        rig["enabled"]
        and rig["use_custom_model"]
        and not (ent["mode"] == "display" and ent["base_entity"] in ("minecraft:block_display", "minecraft:text_display"))
    )
    if needs_tex and ":" in rig["texture"]:
        tex_ns, tex_rel = rig["texture"].split(":", 1)
        tex_path = f"resourcepack/assets/{tex_ns}/textures/{tex_rel}.png"
        if not fs.is_file(tex_path):
            fs.write_bytes(tex_path, make_placeholder_png(f"entity_{ent['id']}"))

    sync_entity_listeners_meta(fs, ent, namespace)
    ent["summon_function_id"] = f"{namespace}:{INTERNAL_DIR}/entities/summon_{ent['id']}"
    ent["spawn_function_id"] = f"{namespace}:{INTERNAL_DIR}/entities/give_spawn_{ent['id']}" if ent["generate_spawn_item"] else ""
    return ent


def delete_entity_meta(fs: BaseFS, entity_id: str, namespace: str) -> None:
    eid = sanitize_entity_id(entity_id)
    meta_path = f"{META_DIR}/entities/{eid}.json"
    if fs.is_file(meta_path):
        fs.delete(meta_path)
    prefix = f"ent_{eid}_"
    for path in fs.list_files(f"{META_DIR}/events"):
        if path.endswith(".json"):
            fname = path.split("/")[-1][:-5]
            if fname.startswith(prefix):
                delete_listener_meta(fs, fname)


def preview_entity(fs: BaseFS, entity_data: dict, namespace: str) -> dict:
    ent = normalize_entity(entity_data, namespace)
    citems = {it["id"]: it for it in list_items(fs, namespace)}
    models = {m["id"]: m for m in list_models(fs, namespace)}
    return _generate_single_entity_artifacts(ent, namespace, citems, models_by_id=models)


def compile_all_entities(fs: BaseFS, namespace: str) -> Tuple[List[str], List[str]]:
    """Compile all `.mcide/entities/*.json` into `_mcide/entities/` DP + RP files.

    Returns (tick_lines, written_paths).
    """
    entities = list_entities(fs, namespace)
    citems = {it["id"]: it for it in list_items(fs, namespace)}
    models = {m["id"]: m for m in list_models(fs, namespace)}
    expected_dp: Dict[str, str] = {}
    expected_rp: Dict[str, str] = {}
    tick_lines: List[str] = []

    for ent in entities:
        art = _generate_single_entity_artifacts(ent, namespace, citems, models_by_id=models)
        expected_dp.update(art["datapack_files"])
        expected_rp.update(art["resourcepack_files"])
        tick_lines.extend(art["tick_lines"])

    managed_dp_prefixes = [
        f"datapack/data/{namespace}/function/{INTERNAL_DIR}/entities",
        f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/entities",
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
        # Preserve custom 3D model JSONs the user authored in resourcepack/assets/<ns>/models/
        if "/models/" in path and fs.is_file(path):
            try:
                existing_obj = json.loads(fs.read_text(path))
                if isinstance(existing_obj, dict) and existing_obj.get("elements"):
                    continue
            except Exception:
                pass
        fs.write_text(path, content)
        written.append(path)

    return tick_lines, written


def get_entity_studio_schema(fs: BaseFS, namespace: str) -> dict:
    custom_items = [
        {"id": f"custom:{it['id']}", "label": f"[Custom] {it['name']} ({namespace}:{it['id']})"}
        for it in list_items(fs, namespace)
    ]
    animated_models = [
        {
            "id": m["id"],
            "name": m["name"],
            "animations": [a["id"] for a in m.get("animations") or []],
        }
        for m in list_models(fs, namespace)
    ]
    return {
        "entity_types": ENTITY_TYPES,
        "display_types": DISPLAY_TYPES,
        "attributes": ATTRIBUTES,
        "equip_slots": EQUIP_SLOTS_ENTITY,
        "vanilla_items": VANILLA_ITEMS,
        "custom_items": custom_items,
        "animated_models": animated_models,
        "billboard_modes": BILLBOARD_MODES,
        "spawn_egg_bases": SPAWN_EGG_BASES,
        "text_colors": TEXT_COLORS,
        "hook_types": ENTITY_HOOK_TYPES,
    }
