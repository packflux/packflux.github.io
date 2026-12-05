"""Minecraft 1.21.11 Event Listener Studio — Schema Catalog & _mcide Plumbing Compiler.

Animated Java-inspired contract:
- Listener definitions are stored in `.mcide/events/<id>.json` (never exported in vanilla ZIPs).
- Generated plumbing lives ONLY under:
    - `datapack/data/<ns>/advancement/_mcide/events/<id>.json`
    - `datapack/data/<ns>/function/_mcide/events/<id>.mcfunction`
    - hook lines emitted into `_mcide/load.mcfunction` and `_mcide/tick.mcfunction`
- User handler `.mcfunction` files outside `_mcide/` are stubbed only if missing and NEVER overwritten.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple

from .constants import GENERATED_HEADER, INTERNAL_DIR, META_DIR
from .vfs import BaseFS

ID_RE = re.compile(r"[^a-z0-9_.-]+")

# Event trigger catalog (metadata drives both UI forms and compiler dispatch)
EVENT_CATALOG: List[dict] = [
    # ---- Item & Interaction (Advancement & Scoreboard) ----
    {
        "id": "right_click_coas",
        "label": "Right-Click (Carrot on a Stick)",
        "category": "Item & Interaction",
        "mechanism": "scoreboard",
        "desc": "Instant right-click detection using minecraft.used:carrot_on_a_stick. Great for custom abilities & wands.",
        "fields": ["item_custom_data", "item_slot", "predicate", "cooldown_ticks"],
    },
    {
        "id": "right_click_wfoas",
        "label": "Right-Click (Warped Fungus on a Stick)",
        "category": "Item & Interaction",
        "mechanism": "scoreboard",
        "desc": "Instant right-click detection using minecraft.used:warped_fungus_on_a_stick.",
        "fields": ["item_custom_data", "item_slot", "predicate", "cooldown_ticks"],
    },
    {
        "id": "using_item",
        "label": "Using / Holding Right-Click Item",
        "category": "Item & Interaction",
        "mechanism": "advancement",
        "desc": "Zero-tick-overhead advancement trigger (minecraft:using_item) for spyglass, bow, shield, or consumable items.",
        "fields": ["item_id", "item_custom_data", "predicate", "cooldown_ticks"],
    },
    {
        "id": "consume_item",
        "label": "Item Consumed",
        "category": "Item & Interaction",
        "mechanism": "advancement",
        "desc": "Fires when a player finishes eating/drinking an item (works with 1.21+ minecraft:consumable component).",
        "fields": ["item_id", "item_custom_data", "predicate", "cooldown_ticks"],
    },
    {
        "id": "item_used_on_block",
        "label": "Item Used on Block",
        "category": "Item & Interaction",
        "mechanism": "advancement",
        "desc": "Fires when right-clicking a block with a matching item (minecraft:item_used_on_block).",
        "fields": ["item_id", "item_custom_data", "block_id", "predicate", "cooldown_ticks"],
    },
    {
        "id": "inventory_changed",
        "label": "Inventory Changed / Item Pickup",
        "category": "Item & Interaction",
        "mechanism": "advancement",
        "desc": "Fires when a player's inventory changes and contains a matching item (minecraft:inventory_changed).",
        "fields": ["item_id", "item_custom_data", "predicate", "cooldown_ticks"],
    },
    # ---- Combat & Entities ----
    {
        "id": "player_hurt_entity",
        "label": "Player Hurts Entity (Attack)",
        "category": "Combat & Entities",
        "mechanism": "advancement",
        "desc": "Fires when a player deals damage to an entity. Supports held item & target entity filters.",
        "fields": ["item_id", "item_custom_data", "entity_type", "entity_tag", "predicate", "cooldown_ticks"],
    },
    {
        "id": "entity_hurt_player",
        "label": "Player Takes Damage",
        "category": "Combat & Entities",
        "mechanism": "advancement",
        "desc": "Fires when an entity hurts a player (minecraft:entity_hurt_player).",
        "fields": ["entity_type", "entity_tag", "predicate", "cooldown_ticks"],
    },
    {
        "id": "player_killed_entity",
        "label": "Player Kills Entity",
        "category": "Combat & Entities",
        "mechanism": "advancement",
        "desc": "Fires when a player kills a matching entity (minecraft:player_killed_entity).",
        "fields": ["item_id", "item_custom_data", "entity_type", "entity_tag", "predicate", "cooldown_ticks"],
    },
    {
        "id": "interacted_with_entity",
        "label": "Player Right-Clicks Entity",
        "category": "Combat & Entities",
        "mechanism": "advancement",
        "desc": "Fires when right-clicking an entity or interaction hitbox (minecraft:player_interacted_with_entity).",
        "fields": ["item_id", "item_custom_data", "entity_type", "entity_tag", "predicate", "cooldown_ticks"],
    },
    # ---- Player Actions ----
    {
        "id": "player_join",
        "label": "Player Join / Rejoin",
        "category": "Player Actions",
        "mechanism": "scoreboard",
        "desc": "Fires once on first join AND every time a player reconnects (tag + leave_game criterion).",
        "fields": ["predicate"],
    },
    {
        "id": "player_death",
        "label": "Player Death",
        "category": "Player Actions",
        "mechanism": "scoreboard",
        "desc": "Fires when a player dies (deathCount objective auto-reset).",
        "fields": ["predicate"],
    },
    {
        "id": "sneak_tick",
        "label": "While Player Sneaking",
        "category": "Player Actions",
        "mechanism": "scoreboard",
        "desc": "Runs every tick while a player holds sneak (minecraft.custom:minecraft.sneak_time).",
        "fields": ["item_id", "item_custom_data", "item_slot", "predicate", "cooldown_ticks"],
    },
    {
        "id": "player_jump",
        "label": "Player Jumps",
        "category": "Player Actions",
        "mechanism": "scoreboard",
        "desc": "Fires when a player jumps (minecraft.custom:minecraft.jump).",
        "fields": ["item_id", "item_custom_data", "item_slot", "predicate", "cooldown_ticks"],
    },
    {
        "id": "effects_changed",
        "label": "Status Effects Changed",
        "category": "Player Actions",
        "mechanism": "advancement",
        "desc": "Fires when a player gains or loses a status effect (minecraft:effects_changed).",
        "fields": ["predicate", "cooldown_ticks"],
    },
    {
        "id": "started_riding",
        "label": "Started Riding Entity",
        "category": "Player Actions",
        "mechanism": "advancement",
        "desc": "Fires when a player mounts an entity (minecraft:started_riding).",
        "fields": ["predicate", "cooldown_ticks"],
    },
    # ---- World & Blocks ----
    {
        "id": "placed_block",
        "label": "Block Placed",
        "category": "World & Blocks",
        "mechanism": "advancement",
        "desc": "Fires when a player places a block (minecraft:placed_block).",
        "fields": ["block_id", "item_custom_data", "predicate", "cooldown_ticks"],
    },
    {
        "id": "changed_dimension",
        "label": "Changed Dimension",
        "category": "World & Blocks",
        "mechanism": "advancement",
        "desc": "Fires when a player travels between dimensions (minecraft:changed_dimension).",
        "fields": ["from_dimension", "to_dimension", "predicate"],
    },
    # ---- Tick & Timers ----
    {
        "id": "interval_timer",
        "label": "Repeating Timer (Every N Ticks)",
        "category": "Tick & Timers",
        "mechanism": "tick",
        "desc": "Runs on a fixed tick interval (20 ticks = 1 second), either once globally or as every player.",
        "fields": ["interval_ticks", "run_as", "predicate"],
    },
    {
        "id": "player_tick",
        "label": "Every Tick (Per Player)",
        "category": "Tick & Timers",
        "mechanism": "tick",
        "desc": "Runs every tick as/at matching players. Ideal for passive held/worn item effects.",
        "fields": ["item_id", "item_custom_data", "item_slot", "entity_tag", "predicate", "cooldown_ticks"],
    },
    {
        "id": "entity_tick",
        "label": "Every Tick (Matching Entities)",
        "category": "Tick & Timers",
        "mechanism": "tick",
        "desc": "Runs every tick as/at matching entities (@e[type=...,tag=...]). Ideal for custom mobs & displays.",
        "fields": ["entity_type", "entity_tag", "predicate"],
    },
    # ---- Custom ----
    {
        "id": "custom_advancement",
        "label": "Custom Advancement Trigger",
        "category": "Custom",
        "mechanism": "advancement",
        "desc": "Any raw 1.21.11 minecraft:* advancement trigger with custom JSON conditions + auto-revoke.",
        "fields": ["raw_trigger", "raw_conditions", "predicate", "cooldown_ticks"],
    },
]

CATALOG_BY_ID: Dict[str, dict] = {e["id"]: e for e in EVENT_CATALOG}

SLOT_MAP: Dict[str, str] = {
    "mainhand": "weapon.mainhand",
    "offhand": "weapon.offhand",
    "head": "armor.head",
    "chest": "armor.chest",
    "legs": "armor.legs",
    "feet": "armor.feet",
    "body": "armor.body",
}


def sanitize_event_id(raw: str) -> str:
    clean = ID_RE.sub("_", raw.strip().lower()).strip("_.")
    return clean or "new_event"


def _obj_name(ns: str, suffix: str) -> str:
    """Create a valid Minecraft scoreboard objective name."""
    raw = f"{ns}.{suffix}"
    return re.sub(r"[^a-zA-Z0-9_.+-]", "_", raw)


def normalize_listener(data: dict, namespace: str) -> dict:
    """Normalize and validate an event listener definition dict."""
    ev_id = sanitize_event_id(str(data.get("id") or data.get("name") or "new_event"))
    trigger = str(data.get("trigger") or "right_click_coas")
    if trigger not in CATALOG_BY_ID:
        trigger = "right_click_coas"

    handler = str(data.get("handler") or f"{namespace}:events/{ev_id}").strip()
    if ":" not in handler:
        handler = f"{namespace}:{handler.lstrip('/')}"

    try:
        cooldown = max(0, int(data.get("cooldown_ticks") or 0))
    except (TypeError, ValueError):
        cooldown = 0
    try:
        interval = max(1, int(data.get("interval_ticks") or 20))
    except (TypeError, ValueError):
        interval = 20

    raw_conds = data.get("raw_conditions")
    if isinstance(raw_conds, str):
        raw_conds = raw_conds.strip()
    elif isinstance(raw_conds, dict):
        raw_conds = json.dumps(raw_conds, indent=2)
    else:
        raw_conds = "{}"

    return {
        "id": ev_id,
        "name": str(data.get("name") or ev_id.replace("_", " ").title()).strip(),
        "enabled": bool(data.get("enabled", True)),
        "trigger": trigger,
        "handler": handler,
        "item_id": str(data.get("item_id") or "").strip(),
        "item_custom_data": str(data.get("item_custom_data") or "").strip(),
        "item_slot": str(data.get("item_slot") or "mainhand").strip() or "mainhand",
        "entity_type": str(data.get("entity_type") or "").strip(),
        "entity_tag": str(data.get("entity_tag") or "").strip(),
        "block_id": str(data.get("block_id") or "").strip(),
        "predicate": str(data.get("predicate") or "").strip(),
        "cooldown_ticks": cooldown,
        "interval_ticks": interval,
        "run_as": "players" if str(data.get("run_as")) == "players" else "server",
        "from_dimension": str(data.get("from_dimension") or "").strip(),
        "to_dimension": str(data.get("to_dimension") or "").strip(),
        "raw_trigger": str(data.get("raw_trigger") or "minecraft:tick").strip(),
        "raw_conditions": raw_conds,
        "owner_type": str(data.get("owner_type") or "global"),
        "owner_id": str(data.get("owner_id") or ""),
    }


def handler_to_path(handler_id: str) -> str:
    ns, rest = handler_id.split(":", 1)
    return f"datapack/data/{ns}/function/{rest}.mcfunction"


def list_listeners(fs: BaseFS, namespace: str) -> List[dict]:
    """Load all saved event listener definitions from `.mcide/events/*.json`."""
    out: List[dict] = []
    for path in fs.list_files(f"{META_DIR}/events"):
        if not path.endswith(".json"):
            continue
        try:
            raw = json.loads(fs.read_text(path))
            if isinstance(raw, dict):
                ev = normalize_listener(raw, namespace)
                ev["handler_path"] = handler_to_path(ev["handler"])
                ev["handler_exists"] = fs.is_file(ev["handler_path"])
                out.append(ev)
        except Exception:
            continue
    out.sort(key=lambda e: e["id"])
    return out


def save_listener_meta(fs: BaseFS, listener: dict, namespace: str) -> dict:
    """Save `.mcide/events/<id>.json` and create user handler stub ONLY if missing."""
    ev = normalize_listener(listener, namespace)
    meta_path = f"{META_DIR}/events/{ev['id']}.json"
    fs.write_text(meta_path, json.dumps(ev, indent=2, ensure_ascii=False) + "\n")

    # Stub user handler function ONLY if it doesn't already exist (never overwrite user code!)
    hpath = handler_to_path(ev["handler"])
    if not fs.is_file(hpath):
        info = CATALOG_BY_ID.get(ev["trigger"], {})
        label = info.get("label", ev["trigger"])
        stub = (
            f"# Event Handler: {ev['name']} ({ev['id']})\n"
            f"# Trigger: {label}\n"
            f"# Context: @s = triggering entity/player, ~ ~ ~ = executor position\n"
            f"# PackForge will NEVER overwrite this file.\n\n"
            f'tellraw @s [{{"text":"[{ev["name"]}] ","color":"aqua"}},{{"text":"Event triggered!","color":"white"}}]\n'
        )
        fs.write_text(hpath, stub)

    ev["handler_path"] = hpath
    ev["handler_exists"] = True
    return ev


def delete_listener_meta(fs: BaseFS, event_id: str) -> None:
    ev_id = sanitize_event_id(event_id)
    meta_path = f"{META_DIR}/events/{ev_id}.json"
    if fs.is_file(meta_path):
        fs.delete(meta_path)


def _parse_custom_data_value(snbt_or_json: str) -> Optional[str]:
    """For 1.21.11 advancement predicates.minecraft:custom_data, emit a stringified SNBT compound."""
    s = snbt_or_json.strip()
    if not s:
        return None
    return s


def _build_adv_item_predicate(item_id: str, custom_data: str) -> Optional[dict]:
    pred: dict = {}
    if item_id:
        pred["items"] = item_id
    if custom_data:
        cd = _parse_custom_data_value(custom_data)
        if cd is not None:
            pred["predicates"] = {"minecraft:custom_data": cd}
    return pred or None


def _build_adv_entity_predicate(entity_type: str, entity_tag: str) -> Optional[dict]:
    pred: dict = {}
    if entity_type:
        pred["type"] = entity_type
    if entity_tag:
        pred["nbt"] = f'{{Tags:["{entity_tag}"]}}'
    return pred or None


def _build_execute_item_clause(item_id: str, custom_data: str, slot: str) -> str:
    """Build 1.21.11 `if items entity @s <slot> <item>[minecraft:custom_data~...]` clause."""
    if not item_id and not custom_data:
        return ""
    mc_slot = SLOT_MAP.get(slot, "weapon.mainhand")
    base = item_id if item_id else "*"
    if custom_data:
        return f"if items entity @s {mc_slot} {base}[minecraft:custom_data~{custom_data}]"
    return f"if items entity @s {mc_slot} {base}"


def _build_advancement_json(ev: dict, namespace: str) -> Optional[dict]:
    """Build the 1.21.11 advancement JSON for an advancement-driven listener."""
    trig = ev["trigger"]
    info = CATALOG_BY_ID.get(trig)
    if not info or info["mechanism"] != "advancement":
        return None

    item_pred = _build_adv_item_predicate(ev["item_id"], ev["item_custom_data"])
    ent_pred = _build_adv_entity_predicate(ev["entity_type"], ev["entity_tag"])
    conditions: dict = {}

    if trig == "using_item":
        mc_trigger = "minecraft:using_item"
        if item_pred:
            conditions["item"] = item_pred
    elif trig == "consume_item":
        mc_trigger = "minecraft:consume_item"
        if item_pred:
            conditions["item"] = item_pred
    elif trig == "inventory_changed":
        mc_trigger = "minecraft:inventory_changed"
        if item_pred:
            conditions["items"] = [item_pred]
    elif trig == "player_hurt_entity":
        mc_trigger = "minecraft:player_hurt_entity"
        if ent_pred:
            conditions["entity"] = ent_pred
        if item_pred:
            conditions["player"] = {"equipment": {"mainhand": item_pred}}
    elif trig == "entity_hurt_player":
        mc_trigger = "minecraft:entity_hurt_player"
        if ent_pred:
            conditions["damage"] = {"source_entity": ent_pred}
    elif trig == "player_killed_entity":
        mc_trigger = "minecraft:player_killed_entity"
        if ent_pred:
            conditions["entity"] = ent_pred
        if item_pred:
            conditions["player"] = {"equipment": {"mainhand": item_pred}}
    elif trig == "interacted_with_entity":
        mc_trigger = "minecraft:player_interacted_with_entity"
        if item_pred:
            conditions["item"] = item_pred
        if ent_pred:
            conditions["entity"] = ent_pred
    elif trig == "placed_block":
        mc_trigger = "minecraft:placed_block"
        loc_list = []
        if ev["block_id"]:
            loc_list.append({"condition": "minecraft:block_state_property", "block": ev["block_id"]})
        if item_pred:
            loc_list.append({"condition": "minecraft:match_tool", "predicate": item_pred})
        if loc_list:
            conditions["location"] = loc_list
    elif trig == "item_used_on_block":
        mc_trigger = "minecraft:item_used_on_block"
        loc_list = []
        if ev["block_id"]:
            loc_list.append({"condition": "minecraft:block_state_property", "block": ev["block_id"]})
        if item_pred:
            loc_list.append({"condition": "minecraft:match_tool", "predicate": item_pred})
        if loc_list:
            conditions["location"] = loc_list
    elif trig == "effects_changed":
        mc_trigger = "minecraft:effects_changed"
    elif trig == "started_riding":
        mc_trigger = "minecraft:started_riding"
    elif trig == "changed_dimension":
        mc_trigger = "minecraft:changed_dimension"
        if ev["from_dimension"]:
            conditions["from"] = ev["from_dimension"]
        if ev["to_dimension"]:
            conditions["to"] = ev["to_dimension"]
    elif trig == "custom_advancement":
        mc_trigger = ev["raw_trigger"] or "minecraft:tick"
        try:
            parsed = json.loads(ev["raw_conditions"] or "{}")
            if isinstance(parsed, dict):
                conditions = parsed
        except Exception:
            conditions = {}
    else:
        return None

    return {
        "criteria": {
            "trigger": {
                "trigger": mc_trigger,
                "conditions": conditions,
            }
        },
        "rewards": {
            "function": f"{namespace}:{INTERNAL_DIR}/events/{ev['id']}",
        },
    }


def _generate_single_event_artifacts(ev: dict, namespace: str) -> dict:
    """Build all generated plumbing pieces for one enabled event listener."""
    ev_id = ev["id"]
    trig = ev["trigger"]
    info = CATALOG_BY_ID[trig]
    handler = ev["handler"]
    cd_ticks = ev["cooldown_ticks"]
    cd_obj = _obj_name(namespace, f"cd.{ev_id}") if cd_ticks > 0 else ""

    load_lines: List[str] = []
    tick_lines: List[str] = []
    files: Dict[str, str] = {}

    if cd_ticks > 0:
        load_lines.append(f"scoreboard objectives add {cd_obj} dummy")
        tick_lines.append(f"execute as @a[scores={{{cd_obj}=1..}}] run scoreboard players remove @s {cd_obj} 1")

    # Build optional extra guards inside wrapper function
    guard_clauses: List[str] = []
    if cd_ticks > 0:
        guard_clauses.append(f"unless score @s {cd_obj} matches 1..")
    if ev["predicate"]:
        guard_clauses.append(f"if predicate {ev['predicate']}")

    internal_fn_id = f"{namespace}:{INTERNAL_DIR}/events/{ev_id}"
    internal_fn_path = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/events/{ev_id}.mcfunction"

    if info["mechanism"] == "advancement":
        adv_id = f"{namespace}:{INTERNAL_DIR}/events/{ev_id}"
        adv_path = f"datapack/data/{namespace}/advancement/{INTERNAL_DIR}/events/{ev_id}.json"
        adv_json = _build_advancement_json(ev, namespace)
        if adv_json is not None:
            files[adv_path] = json.dumps(adv_json, indent=2, ensure_ascii=False) + "\n"

        fn_lines = [
            GENERATED_HEADER.rstrip("\n"),
            f"# Listener: {ev['name']} ({trig})",
            f"advancement revoke @s only {adv_id}",
        ]
        if guard_clauses:
            fn_lines.append(f"execute {' '.join(guard_clauses)} run function {namespace}:{INTERNAL_DIR}/events/{ev_id}_run")
            run_lines = [GENERATED_HEADER.rstrip("\n")]
            if cd_ticks > 0:
                run_lines.append(f"scoreboard players set @s {cd_obj} {cd_ticks}")
            run_lines.append(f"function {handler}")
            files[f"datapack/data/{namespace}/function/{INTERNAL_DIR}/events/{ev_id}_run.mcfunction"] = "\n".join(run_lines) + "\n"
        else:
            fn_lines.append(f"function {handler}")
        files[internal_fn_path] = "\n".join(fn_lines) + "\n"

    elif info["mechanism"] == "scoreboard":
        fn_lines = [GENERATED_HEADER.rstrip("\n"), f"# Listener: {ev['name']} ({trig})"]
        if trig in ("right_click_coas", "right_click_wfoas"):
            crit = (
                "minecraft.used:minecraft.carrot_on_a_stick"
                if trig == "right_click_coas"
                else "minecraft.used:minecraft.warped_fungus_on_a_stick"
            )
            obj = _obj_name(namespace, f"ev.{ev_id}")
            load_lines.append(f"scoreboard objectives add {obj} {crit}")
            item_id = "minecraft:carrot_on_a_stick" if trig == "right_click_coas" else "minecraft:warped_fungus_on_a_stick"
            item_clause = _build_execute_item_clause(item_id, ev["item_custom_data"], ev["item_slot"])
            tick_lines.append(f"execute as @a[scores={{{obj}=1..}}] at @s run function {internal_fn_id}")
            fn_lines.append(f"scoreboard players set @s {obj} 0")
            all_guards = ([item_clause] if item_clause else []) + guard_clauses
            if all_guards:
                if cd_ticks > 0:
                    fn_lines.append(f"execute {' '.join(all_guards)} run function {namespace}:{INTERNAL_DIR}/events/{ev_id}_run")
                    files[f"datapack/data/{namespace}/function/{INTERNAL_DIR}/events/{ev_id}_run.mcfunction"] = (
                        GENERATED_HEADER + f"scoreboard players set @s {cd_obj} {cd_ticks}\nfunction {handler}\n"
                    )
                else:
                    fn_lines.append(f"execute {' '.join(all_guards)} run function {handler}")
            else:
                fn_lines.append(f"function {handler}")

        elif trig == "player_death":
            obj = _obj_name(namespace, f"ev.{ev_id}")
            load_lines.append(f"scoreboard objectives add {obj} deathCount")
            tick_lines.append(f"execute as @a[scores={{{obj}=1..}}] at @s run function {internal_fn_id}")
            fn_lines.append(f"scoreboard players set @s {obj} 0")
            if guard_clauses:
                fn_lines.append(f"execute {' '.join(guard_clauses)} run function {handler}")
            else:
                fn_lines.append(f"function {handler}")

        elif trig == "player_join":
            obj = _obj_name(namespace, f"ev.{ev_id}")
            join_tag = f"{namespace}.{INTERNAL_DIR}.joined_{ev_id}"
            load_lines.append(f"scoreboard objectives add {obj} minecraft.custom:minecraft.leave_game")
            tick_lines.append(f"execute as @a[tag=!{join_tag}] at @s run function {internal_fn_id}")
            tick_lines.append(f"execute as @a[scores={{{obj}=1..}}] at @s run function {internal_fn_id}")
            fn_lines.append(f"tag @s add {join_tag}")
            fn_lines.append(f"scoreboard players set @s {obj} 0")
            if guard_clauses:
                fn_lines.append(f"execute {' '.join(guard_clauses)} run function {handler}")
            else:
                fn_lines.append(f"function {handler}")

        elif trig in ("sneak_tick", "player_jump"):
            crit = "minecraft.custom:minecraft.sneak_time" if trig == "sneak_tick" else "minecraft.custom:minecraft.jump"
            obj = _obj_name(namespace, f"ev.{ev_id}")
            load_lines.append(f"scoreboard objectives add {obj} {crit}")
            tick_lines.append(f"execute as @a[scores={{{obj}=1..}}] at @s run function {internal_fn_id}")
            fn_lines.append(f"scoreboard players set @s {obj} 0")
            item_clause = _build_execute_item_clause(ev["item_id"], ev["item_custom_data"], ev["item_slot"])
            all_guards = ([item_clause] if item_clause else []) + guard_clauses
            if all_guards:
                if cd_ticks > 0:
                    fn_lines.append(f"execute {' '.join(all_guards)} run function {namespace}:{INTERNAL_DIR}/events/{ev_id}_run")
                    files[f"datapack/data/{namespace}/function/{INTERNAL_DIR}/events/{ev_id}_run.mcfunction"] = (
                        GENERATED_HEADER + f"scoreboard players set @s {cd_obj} {cd_ticks}\nfunction {handler}\n"
                    )
                else:
                    fn_lines.append(f"execute {' '.join(all_guards)} run function {handler}")
            else:
                fn_lines.append(f"function {handler}")

        files[internal_fn_path] = "\n".join(fn_lines) + "\n"

    elif info["mechanism"] == "tick":
        if trig == "interval_timer":
            interval = ev["interval_ticks"]
            int_obj = f"{namespace}.internal"
            holder = f"#timer_{ev_id}"
            tick_lines.append(f"scoreboard players add {holder} {int_obj} 1")
            tick_lines.append(f"execute if score {holder} {int_obj} matches {interval}.. run function {internal_fn_id}")
            fn_lines = [
                GENERATED_HEADER.rstrip("\n"),
                f"# Repeating timer every {interval} ticks",
                f"scoreboard players set {holder} {int_obj} 0",
            ]
            if ev["run_as"] == "players":
                pred = f" if predicate {ev['predicate']}" if ev["predicate"] else ""
                fn_lines.append(f"execute as @a at @s{pred} run function {handler}")
            else:
                pred = f"execute if predicate {ev['predicate']} run " if ev["predicate"] else ""
                fn_lines.append(f"{pred}function {handler}")
            files[internal_fn_path] = "\n".join(fn_lines) + "\n"

        elif trig == "player_tick":
            sel = f"@a[tag={ev['entity_tag']}]" if ev["entity_tag"] else "@a"
            item_clause = _build_execute_item_clause(ev["item_id"], ev["item_custom_data"], ev["item_slot"])
            all_guards = ([item_clause] if item_clause else []) + guard_clauses
            if cd_ticks > 0:
                cond = f" {' '.join(all_guards)}" if all_guards else ""
                tick_lines.append(f"execute as {sel} at @s{cond} run function {internal_fn_id}")
                files[internal_fn_path] = (
                    GENERATED_HEADER + f"scoreboard players set @s {cd_obj} {cd_ticks}\nfunction {handler}\n"
                )
            else:
                cond = f" {' '.join(all_guards)}" if all_guards else ""
                tick_lines.append(f"execute as {sel} at @s{cond} run function {handler}")

        elif trig == "entity_tick":
            sel_parts = []
            if ev["entity_type"]:
                sel_parts.append(f"type={ev['entity_type']}")
            if ev["entity_tag"]:
                sel_parts.append(f"tag={ev['entity_tag']}")
            sel = f"@e[{','.join(sel_parts)}]" if sel_parts else "@e"
            pred = f" if predicate {ev['predicate']}" if ev["predicate"] else ""
            tick_lines.append(f"execute as {sel} at @s{pred} run function {handler}")

    return {
        "load_lines": load_lines,
        "tick_lines": tick_lines,
        "files": files,
    }


def preview_listener(listener: dict, namespace: str) -> dict:
    """Generate a live preview of all plumbing files & load/tick lines without writing to disk."""
    ev = normalize_listener(listener, namespace)
    art = _generate_single_event_artifacts(ev, namespace)
    return {
        "event": ev,
        "load_lines": art["load_lines"],
        "tick_lines": art["tick_lines"],
        "files": art["files"],
        "handler_path": handler_to_path(ev["handler"]),
    }


def compile_all_events(fs: BaseFS, namespace: str) -> Tuple[List[str], List[str], List[str]]:
    """Compile all enabled `.mcide/events/*.json` into `_mcide/` plumbing & prune stale event files.

    Returns (load_lines, tick_lines, written_paths).
    """
    listeners = list_listeners(fs, namespace)
    load_lines: List[str] = []
    tick_lines: List[str] = []
    expected_files: Dict[str, str] = {}

    for ev in listeners:
        if not ev.get("enabled", True):
            continue
        art = _generate_single_event_artifacts(ev, namespace)
        for line in art["load_lines"]:
            if line not in load_lines:
                load_lines.append(line)
        tick_lines.extend(art["tick_lines"])
        expected_files.update(art["files"])

    # Prune stale files in _mcide/events/ (both advancements & functions)
    managed_prefixes = [
        f"datapack/data/{namespace}/advancement/{INTERNAL_DIR}/events",
        f"datapack/data/{namespace}/function/{INTERNAL_DIR}/events",
    ]
    for pfx in managed_prefixes:
        for existing in fs.list_files(pfx):
            if existing not in expected_files:
                fs.delete(existing)

    written: List[str] = []
    for path, content in sorted(expected_files.items()):
        fs.write_text(path, content)
        written.append(path)

    return load_lines, tick_lines, written
