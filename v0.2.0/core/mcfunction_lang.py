"""Minecraft 1.21.11 .mcfunction autocomplete, go-to-definition, and live diagnostics."""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple

from .indexer import ProjectIndex
from .mc121_data import (
    ATTRIBUTES,
    COMMAND_SET,
    COMMAND_SIGNATURES,
    COMMANDS,
    ENTITY_TYPES,
    EQUIPMENT_SLOTS,
    ITEM_COMPONENTS,
    PARTICLES,
    SCOREBOARD_CRITERIA,
    SELECTOR_ARGS,
    SELECTORS,
    STATUS_EFFECTS,
    SUBCOMMANDS,
    VANILLA_DIMENSIONS,
    VANILLA_ITEMS,
)
from .nbt_schemas import (
    COMPONENT_SCHEMAS,
    NBT_ENUMS,
    get_schema_tags,
    resolve_nested_schema,
)

RESLOC_RE = re.compile(r"^[#]?[a-z0-9_.-]+:[a-z0-9_./-]+$")
FUNC_CALL_RE = re.compile(r"\bfunction\s+([#]?[A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+)")
PRED_REF_RE = re.compile(r"(?:\bpredicate\s+|predicate=)([A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+)")
ITEM_MODEL_REF_RE = re.compile(r'item_model\s*=\s*"([A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+)"')
DIALOG_REF_RE = re.compile(r"\bdialog\s+show\s+\S+\s+([A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+)")


def _make_item(
    label: str,
    kind: str,
    detail: str = "",
    insert: Optional[str] = None,
    caret_offset: int = 0,
    retrigger: bool = False,
) -> dict:
    item = {
        "label": label,
        "insertText": insert if insert is not None else label,
        "kind": kind,
        "detail": detail,
    }
    if caret_offset:
        item["caretOffset"] = caret_offset
    if retrigger:
        item["retrigger"] = True
    return item


def _filter_items(items: List[dict], prefix: str, limit: int = 40) -> List[dict]:
    p = prefix.lower()
    if not p:
        return items[:limit]
    exact = []
    starts = []
    contains = []
    for it in items:
        lbl = it["label"].lower()
        if lbl == p:
            exact.append(it)
        elif lbl.startswith(p):
            starts.append(it)
        elif p in lbl:
            contains.append(it)
    return (exact + starts + contains)[:limit]


def _tokenize_prefix(line_prefix: str) -> Tuple[List[str], str, int]:
    """Split line_prefix into completed whitespace tokens + current partial token + its start col."""
    i = 0
    n = len(line_prefix)
    tokens: List[str] = []
    depth_sq = 0
    depth_curly = 0
    in_quote: Optional[str] = None
    tok_start: Optional[int] = None

    while i < n:
        ch = line_prefix[i]
        if in_quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ('"', "'"):
            if tok_start is None:
                tok_start = i
            in_quote = ch
        elif ch == "[":
            if tok_start is None:
                tok_start = i
            depth_sq += 1
        elif ch == "]":
            depth_sq = max(0, depth_sq - 1)
        elif ch == "{":
            if tok_start is None:
                tok_start = i
            depth_curly += 1
        elif ch == "}":
            depth_curly = max(0, depth_curly - 1)
        elif ch.isspace() and depth_sq == 0 and depth_curly == 0:
            if tok_start is not None:
                tokens.append(line_prefix[tok_start:i])
                tok_start = None
        else:
            if tok_start is None:
                tok_start = i
        i += 1

    if tok_start is not None:
        return tokens, line_prefix[tok_start:], tok_start
    return tokens, "", n


def _strip_execute_run(tokens: List[str]) -> Tuple[List[str], bool]:
    """If inside `execute ... run <cmd...>`, return tokens after the last `run`."""
    if not tokens:
        return tokens, False
    head = tokens[0].lstrip("$")
    if head != "execute":
        return tokens, False
    for idx in range(len(tokens) - 1, -1, -1):
        if tokens[idx] == "run":
            return tokens[idx + 1:], True
    return tokens, False


def _complete_bracket_context(
    current: str,
    tok_start: int,
    index: ProjectIndex,
    default_ns: str,
) -> Optional[Tuple[List[dict], int]]:
    """Handle completions inside selector `[...]` or item component `minecraft:item[...]`."""
    lb = current.rfind("[")
    if lb == -1 or current.rfind("]") > lb:
        return None

    before_lb = current[:lb]
    inside = current[lb + 1:]

    # Determine segment after last comma outside braces/quotes
    seg_start = 0
    depth = 0
    in_q = None
    for idx, ch in enumerate(inside):
        if in_q:
            if ch == "\\" and idx + 1 < len(inside):
                continue
            if ch == in_q:
                in_q = None
        elif ch in ('"', "'"):
            in_q = ch
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            seg_start = idx + 1

    seg = inside[seg_start:]
    seg_col = tok_start + lb + 1 + seg_start

    # Case 1: Target selector arguments @e[...]
    if before_lb in {"@a", "@e", "@p", "@r", "@s", "@n"}:
        if "=" in seg:
            key, val = seg.split("=", 1)
            key = key.strip()
            val_col = seg_col + seg.index("=") + 1
            neg = val.startswith("!")
            val_clean = val[1:] if neg else val
            if neg:
                val_col += 1
            if key == "type":
                items = [_make_item(e, "entity", "Entity type") for e in ENTITY_TYPES]
                return _filter_items(items, val_clean), val_col
            if key == "tag":
                items = [_make_item(t, "tag", "Project tag") for t in sorted(index.tags)]
                return _filter_items(items, val_clean), val_col
            if key == "predicate":
                items = [
                    _make_item(p, "predicate", f"Predicate ({path})")
                    for p, path in sorted(index.predicates.items())
                ]
                return _filter_items(items, val_clean), val_col
            if key == "gamemode":
                items = [_make_item(g, "keyword", d) for g, d in SUBCOMMANDS["gamemode"]]
                return _filter_items(items, val_clean), val_col
            if key == "sort":
                items = [
                    _make_item(s, "keyword", "Sort order")
                    for s in ("nearest", "furthest", "random", "arbitrary")
                ]
                return _filter_items(items, val_clean), val_col
            if key == "nbt":
                items = [
                    _make_item(
                        "{...}",
                        "nbt_tag",
                        "Open entity SNBT matcher compound",
                        insert="{}",
                        caret_offset=-1,
                        retrigger=True,
                    )
                ]
                return items, val_col
            return [], val_col
        else:
            items = [
                _make_item(k, "property", desc, insert=f"{k}=", retrigger=(k in ("type", "tag", "predicate", "gamemode", "sort", "nbt")))
                for k, desc in SELECTOR_ARGS
            ]
            return _filter_items(items, seg), seg_col

    # Case 2: 1.21.11 Item Components e.g. minecraft:carrot_on_a_stick[minecraft:item_model="..."]
    if "=" in seg:
        key, val = seg.split("=", 1)
        key = key.strip()
        short_key = key.split(":", 1)[-1]
        val_col = seg_col + seg.index("=") + 1
        # Cross-pack resourcepack item_model completion!
        if short_key == "item_model":
            quote_strip = val.lstrip('"')
            items = [
                _make_item(im, "item_model", f"Resourcepack item model ({p})", insert=f'"{im}"')
                for im, p in sorted(index.item_models.items())
            ]
            return _filter_items(items, quote_strip), val_col
        if short_key == "rarity":
            items = [_make_item(r, "keyword", "Item rarity") for r in ("common", "uncommon", "rare", "epic")]
            return _filter_items(items, val), val_col
        if short_key == "enchantment_glint_override":
            items = [_make_item(b, "keyword", "Boolean") for b in ("true", "false")]
            return _filter_items(items, val), val_col
        if short_key == "attribute_modifiers":
            items = [
                _make_item(
                    "[{...}]",
                    "nbt_tag",
                    "Open 1.21.11 attribute modifier list",
                    insert="[{}]",
                    caret_offset=-2,
                    retrigger=True,
                )
            ]
            return items, val_col
        if short_key in COMPONENT_SCHEMAS:
            items = [
                _make_item(
                    "{...}",
                    "nbt_tag",
                    f"Open SNBT compound for {key}",
                    insert="{}",
                    caret_offset=-1,
                    retrigger=True,
                )
            ]
            return items, val_col
        return [], val_col

    # Suggest 1.21.11 item component keys (with smart NBTac-style cursor placement & aliases)
    items = []
    for comp, template, desc in ITEM_COMPONENTS:
        short = comp.split(":", 1)[-1]
        if short == "item_model":
            ins, coff, retrig = f'{comp}=""', -1, True
        elif short == "attribute_modifiers":
            ins, coff, retrig = f"{comp}=[{{}}]", -2, True
        elif short in COMPONENT_SCHEMAS:
            ins, coff, retrig = f"{comp}={{}}", -1, True
        elif short in ("rarity", "enchantment_glint_override"):
            ins, coff, retrig = f"{comp}=", 0, True
        else:
            ins, coff, retrig = f"{comp}={template.replace('{ns}', default_ns)}", 0, False
        items.append(_make_item(comp, "component", desc, insert=ins, caret_offset=coff, retrigger=retrig))

    # Friendly alias matching: typing "nbt" or "customdata" surfaces minecraft:custom_data!
    seg_low = seg.strip().lower()
    filtered = _filter_items(items, seg)
    if seg_low and (seg_low in "customdata" or seg_low in "nbt"):
        cd_item = _make_item(
            "minecraft:custom_data",
            "component",
            "1.21.11 item NBT replacement — custom SNBT compound {ns:{...}}",
            insert="minecraft:custom_data={}",
            caret_offset=-1,
            retrigger=True,
        )
        filtered = [cd_item] + [i for i in filtered if i["label"] != "minecraft:custom_data"]
    return filtered, seg_col


def _parse_snbt_context(line_prefix: str) -> Optional[dict]:
    """Detect if cursor at end of line_prefix is inside an open SNBT `{...}` (or nested `[...]`).

    Returns a dict with:
      - outer_brace_col: index of the outermost unclosed `{`
      - key_path: enclosing compound keys leading to current container
      - mode: 'key' | 'value'
      - active_key: key name if mode == 'value'
      - partial: text currently being typed
      - replace_start: column where partial begins
      - existing_keys: set of keys already present in the innermost `{...}`
    """
    frames: List[dict] = []  # each: {'kind': '{'|'[', 'pos': int, 'pending_key': Optional[str], 'after_colon': bool, 'key_start': int, 'val_start': int, 'keys': set}
    in_quote: Optional[str] = None
    i = 0
    n = len(line_prefix)

    while i < n:
        ch = line_prefix[i]
        if in_quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ('"', "'"):
            in_quote = ch
            i += 1
            continue

        if ch == "{":
            frames.append({
                "kind": "{",
                "pos": i,
                "pending_key": None,
                "after_colon": False,
                "seg_start": i + 1,
                "val_start": i + 1,
                "keys": set(),
            })
        elif ch == "}":
            if frames and frames[-1]["kind"] == "{":
                frames.pop()
        elif ch == "[":
            frames.append({
                "kind": "[",
                "pos": i,
                "pending_key": None,
                "after_colon": False,
                "seg_start": i + 1,
                "val_start": i + 1,
                "keys": set(),
            })
        elif ch == "]":
            if frames and frames[-1]["kind"] == "[":
                frames.pop()
        elif ch == ":" and frames and frames[-1]["kind"] == "{" and not frames[-1]["after_colon"]:
            top = frames[-1]
            raw_key = line_prefix[top["seg_start"]:i].strip()
            clean_key = raw_key.strip('"').strip("'")
            top["pending_key"] = clean_key
            top["after_colon"] = True
            top["val_start"] = i + 1
            if clean_key:
                top["keys"].add(clean_key)
        elif ch == "," and frames:
            top = frames[-1]
            top["pending_key"] = None
            top["after_colon"] = False
            top["seg_start"] = i + 1
            top["val_start"] = i + 1

        i += 1

    # Must have at least one open `{` on the stack
    brace_frames = [f for f in frames if f["kind"] == "{"]
    if not brace_frames:
        return None

    outer_brace_col = brace_frames[0]["pos"]
    top = frames[-1]

    # Build key_path from all enclosing `{` frames before `top`
    key_path: List[str] = []
    for f in frames[:-1]:
        if f["kind"] == "{" and f["pending_key"]:
            key_path.append(f["pending_key"])

    if top["kind"] == "{":
        if top["after_colon"]:
            raw_val = line_prefix[top["val_start"]:]
            lead_ws = len(raw_val) - len(raw_val.lstrip())
            rep_start = top["val_start"] + lead_ws
            return {
                "outer_brace_col": outer_brace_col,
                "key_path": key_path,
                "mode": "value",
                "active_key": top["pending_key"] or "",
                "partial": line_prefix[rep_start:],
                "replace_start": rep_start,
                "existing_keys": top["keys"],
            }
        else:
            raw_k = line_prefix[top["seg_start"]:]
            lead_ws = len(raw_k) - len(raw_k.lstrip())
            rep_start = top["seg_start"] + lead_ws
            return {
                "outer_brace_col": outer_brace_col,
                "key_path": key_path,
                "mode": "key",
                "active_key": "",
                "partial": line_prefix[rep_start:],
                "replace_start": rep_start,
                "existing_keys": top["keys"],
            }

    # Innermost container is `[` inside an open `{` (e.g. Tags:[""] or attribute_modifiers:[)
    raw_elem = line_prefix[top["seg_start"]:]
    lead_ws = len(raw_elem) - len(raw_elem.lstrip())
    rep_start = top["seg_start"] + lead_ws
    active_key = key_path[-1] if key_path else ""
    parent_path = key_path[:-1] if key_path else []
    return {
        "outer_brace_col": outer_brace_col,
        "key_path": parent_path,
        "mode": "value",
        "active_key": active_key,
        "partial": line_prefix[rep_start:],
        "replace_start": rep_start,
        "existing_keys": set(),
    }


def _infer_nbt_root_schema(
    line_prefix: str,
    outer_brace_col: int,
    eff_tokens: List[str],
    index: ProjectIndex,
) -> Tuple[str, Optional[List[str]]]:
    """Determine which NBT schema applies to the `{...}` starting at outer_brace_col.

    Returns (schema_name, optional_macro_var_list).
    """
    before = line_prefix[:outer_brace_col].rstrip()

    # 1. Selector nbt={...}: e.g. @e[type=minecraft:item_display,nbt={...}]
    m_sel_nbt = re.search(r"(@[aeprsn])\[[^\]]*nbt\s*=\s*$", before)
    if m_sel_nbt:
        sel_head = m_sel_nbt.group(1)
        m_type = re.search(r"type\s*=\s*!?([a-z0-9_.-]+:[a-z0-9_./-]+|[a-z0-9_./-]+)", m_sel_nbt.group(0))
        if m_type:
            return m_type.group(1), None
        if sel_head in ("@a", "@p", "@r"):
            return "player", None
        return "generic_entity", None

    # 2. Item component compound: e.g. minecraft:stick[minecraft:equippable={...}] or custom_data={...}
    # Also tolerates `:` (e.g. [customdata:{...}] / [nbt:{...}]) so autocomplete works while linter warns!
    m_comp = re.search(r"([a-z0-9_.-]+:)?([a-z0-9_]+)\s*[=:]\s*\[?\s*$", before)
    if m_comp:
        comp_short = m_comp.group(2)
        if comp_short in COMPONENT_SCHEMAS:
            return COMPONENT_SCHEMAS[comp_short], None

    # 3. Command-level inference
    if not eff_tokens:
        return "generic_entity", None
    cmd = eff_tokens[0].lstrip("$")

    if cmd == "summon" and len(eff_tokens) >= 2:
        return eff_tokens[1], None

    if cmd == "function" and len(eff_tokens) >= 2:
        fid = eff_tokens[1]
        macros = index.function_macros.get(fid)
        if macros:
            return "__macros__", macros

    if cmd in ("tellraw", "title"):
        return "text_component", None

    if cmd == "data" and len(eff_tokens) >= 3:
        if eff_tokens[2] == "block":
            return "block_entity", None
        if eff_tokens[2] == "entity":
            sel = eff_tokens[3] if len(eff_tokens) >= 4 else "@s"
            m_type = re.search(r"type\s*=\s*([a-z0-9_.-]+:[a-z0-9_./-]+|[a-z0-9_./-]+)", sel)
            if m_type:
                return m_type.group(1), None
            if sel.startswith(("@a", "@p", "@r")):
                return "player", None
            return "generic_entity", None

    if cmd in ("setblock", "fill"):
        return "block_entity", None

    return "generic_entity", None


def _complete_snbt_value(
    hint: str,
    partial: str,
    index: ProjectIndex,
) -> List[dict]:
    clean = partial.strip().lstrip('"').lstrip("'")
    if hint.startswith("enum:"):
        enum_name = hint[len("enum:"):]
        vals = NBT_ENUMS.get(enum_name, [])
        items = [_make_item(v, "nbt_val", f"NBT value ({enum_name})") for v in vals]
        return _filter_items(items, partial.strip())

    if hint == "special:item_models":
        items = [
            _make_item(im, "item_model", f"Resourcepack item model ({p})", insert=f'"{im}"')
            for im, p in sorted(index.item_models.items())
        ]
        return _filter_items(items, clean)

    if hint == "special:items":
        items = [_make_item(it, "item", "Vanilla item", insert=f'"{it}"') for it in VANILLA_ITEMS]
        return _filter_items(items, clean)

    if hint == "special:attributes":
        items = [_make_item(a, "attribute", "1.21.11 attribute", insert=f'"{a}"') for a in ATTRIBUTES]
        return _filter_items(items, clean)

    if hint == "special:tags":
        items = [_make_item(t, "tag", "Project tag", insert=f'"{t}"') for t in sorted(index.tags)]
        return _filter_items(items, clean)

    if hint == "special:entities":
        items = [_make_item(e, "entity", "Entity type", insert=f'"{e}"') for e in ENTITY_TYPES]
        return _filter_items(items, clean)

    if hint == "special:sounds":
        items = [
            _make_item(s, "sound", f"Resourcepack sound ({p})", insert=f'"{s}"')
            for s, p in sorted(index.sounds.items())
        ]
        return _filter_items(items, clean)

    if hint == "special:effects":
        items = [_make_item(ef, "effect", "1.21.11 status effect", insert=f'"{ef}"') for ef in STATUS_EFFECTS]
        return _filter_items(items, clean)

    return []


def _complete_snbt(
    line_prefix: str,
    col: int,
    eff_tokens: List[str],
    index: ProjectIndex,
    default_ns: str,
) -> Optional[dict]:
    ctx = _parse_snbt_context(line_prefix)
    if ctx is None:
        return None

    root_schema, macro_vars = _infer_nbt_root_schema(
        line_prefix, ctx["outer_brace_col"], eff_tokens, index
    )

    if root_schema == "__macros__" and macro_vars and ctx["mode"] == "key":
        items = [
            _make_item(v, "nbt_tag", "Function macro parameter", insert=f'{v}:""')
            for v in macro_vars
            if v not in ctx["existing_keys"]
        ]
        return {
            "items": _filter_items(items, ctx["partial"].strip('"')),
            "replaceStart": ctx["replace_start"],
            "replaceEnd": col,
        }

    if root_schema == "comp_custom_data" and ctx["mode"] == "key":
        # Support both top-level `{ns:{...}}` and inside `{ns:{id:..., ...}}`
        items: List[dict] = []
        seen = set(ctx["existing_keys"])
        if not ctx["key_path"] and default_ns not in seen:
            items.append(
                _make_item(
                    default_ns,
                    "nbt_tag",
                    f"[compound] Project namespace compound ({default_ns}:{{...}})",
                    insert=f"{default_ns}:{{}}",
                    caret_offset=-1,
                    retrigger=True,
                )
            )
            seen.add(default_ns)
        for k in sorted(index.custom_data_keys):
            if k not in seen:
                items.append(_make_item(k, "nbt_tag", "Project custom_data key", insert=f"{k}:"))
                seen.add(k)
        for key, typ, default_val, desc, nested in get_schema_tags("comp_custom_data"):
            if key in seen:
                continue
            retrig = bool(nested and nested.startswith("enum:"))
            ins = f"{key}:" if retrig else f"{key}:{default_val}"
            items.append(_make_item(key, "nbt_tag", f"[{typ}] {desc}", insert=ins, retrigger=retrig))
            seen.add(key)
        return {
            "items": _filter_items(items, ctx["partial"].strip('"')),
            "replaceStart": ctx["replace_start"],
            "replaceEnd": col,
        }

    if ctx["mode"] == "key":
        schema_name, _ = resolve_nested_schema(root_schema, ctx["key_path"])
        if not schema_name:
            return {"items": [], "replaceStart": ctx["replace_start"], "replaceEnd": col}
        tags = get_schema_tags(schema_name)
        items: List[dict] = []
        for key, typ, default_val, desc, nested in tags:
            bare = key.strip('"')
            if bare in ctx["existing_keys"]:
                continue
            # Smart NBTac-style insertion & chaining!
            if nested and nested.startswith("schema:"):
                ins = f"{key}:{{}}"
                caret_off = -1
                retrig = True
            elif nested and nested.startswith("list:"):
                ins = f"{key}:[{{}}]"
                caret_off = -2
                retrig = True
            elif nested and (nested.startswith("enum:") or nested.startswith("special:")):
                if typ.startswith("list"):
                    ins = f"{key}:[]"
                    caret_off = -1
                else:
                    ins = f"{key}:"
                    caret_off = 0
                retrig = True
            else:
                val = default_val.replace("mypack", default_ns)
                ins = f"{key}:{val}"
                caret_off = 0
                retrig = False
            items.append(
                _make_item(
                    bare,
                    "nbt_tag",
                    f"[{typ}] {desc}",
                    insert=ins,
                    caret_offset=caret_off,
                    retrigger=retrig,
                )
            )
        return {
            "items": _filter_items(items, ctx["partial"].strip('"')),
            "replaceStart": ctx["replace_start"],
            "replaceEnd": col,
        }

    # Value mode
    sub_schema, val_hint = resolve_nested_schema(root_schema, ctx["key_path"] + [ctx["active_key"]])
    if val_hint:
        items = _complete_snbt_value(val_hint, ctx["partial"], index)
        return {
            "items": items,
            "replaceStart": ctx["replace_start"],
            "replaceEnd": col,
        }
    if sub_schema:
        items = [
            _make_item(
                "{...}",
                "nbt_val",
                f"Open nested {sub_schema} compound",
                insert="{}",
                caret_offset=-1,
                retrigger=True,
            )
        ]
        return {
            "items": _filter_items(items, ctx["partial"]),
            "replaceStart": ctx["replace_start"],
            "replaceEnd": col,
        }
    return {"items": [], "replaceStart": ctx["replace_start"], "replaceEnd": col}


def _complete_nbt_dot_path(
    current: str,
    tok_start: int,
    root_schema: str,
) -> Tuple[List[dict], int]:
    """Complete dot-separated NBT paths for `data get/modify/remove` and `execute if data`."""
    if "." in current:
        parts = current.split(".")
        key_path = [re.sub(r"\[.*\]$", "", p).strip('"') for p in parts[:-1] if p]
        partial = parts[-1]
        rep_start = tok_start + current.rfind(".") + 1
    else:
        key_path = []
        partial = current
        rep_start = tok_start

    schema_name, _ = resolve_nested_schema(root_schema, key_path)
    if not schema_name:
        return [], rep_start
    tags = get_schema_tags(schema_name)
    items: List[dict] = []
    for key, typ, _, desc, nested in tags:
        bare = key.strip('"')
        has_children = bool(nested and (nested.startswith("schema:") or nested.startswith("list:")))
        ins = f"{key}." if has_children else key
        items.append(
            _make_item(
                bare,
                "nbt_tag",
                f"[{typ}] {desc}",
                insert=ins,
                retrigger=has_children,
            )
        )
    return _filter_items(items, partial.strip('"')), rep_start


def _infer_selector_schema(sel: str) -> str:
    m_type = re.search(r"type\s*=\s*([a-z0-9_.-]+:[a-z0-9_./-]+|[a-z0-9_./-]+)", sel)
    if m_type:
        return m_type.group(1)
    if sel.startswith(("@a", "@p", "@r")):
        return "player"
    return "generic_entity"


def complete_mcfunction(
    text: str,
    line: int,
    col: int,
    index: ProjectIndex,
    default_ns: str = "mypack",
) -> dict:
    """Return context-aware 1.21.11 autocomplete suggestions at (line, col)."""
    lines = text.splitlines()
    raw_line = lines[line] if 0 <= line < len(lines) else ""
    prefix = raw_line[:col]

    # No completion inside comments
    stripped = prefix.lstrip()
    if stripped.startswith("#"):
        return {"items": [], "replaceStart": col, "replaceEnd": col}

    tokens, current, tok_start = _tokenize_prefix(prefix)

    # Check if inside `execute ... run ...`
    eff_tokens, after_run = _strip_execute_run(tokens)
    sig_cmd = eff_tokens[0].lstrip("$") if eff_tokens else current.lstrip("$")
    signature = COMMAND_SIGNATURES.get(sig_cmd, "")

    # Check SNBT `{...}` NBT autocomplete FIRST (handles summon, nbt={...}, components={...}, tellraw, data merge, macros!)
    snbt_res = _complete_snbt(prefix, col, eff_tokens, index, default_ns)
    if snbt_res is not None:
        snbt_res["signature"] = signature
        return snbt_res

    # Check if inside [...] selector or item components
    bracket_res = _complete_bracket_context(current, tok_start, index, default_ns)
    if bracket_res is not None:
        items, rep_start = bracket_res
        return {"items": items, "replaceStart": rep_start, "replaceEnd": col, "signature": signature}

    # Position 0: command name (supports `$` macro prefix)
    if not eff_tokens:
        is_macro = current.startswith("$")
        clean_cur = current[1:] if is_macro else current
        rep_start = tok_start + (1 if is_macro else 0)
        items = [_make_item(cmd, "command", desc) for cmd, desc in COMMANDS]
        return {"items": _filter_items(items, clean_cur), "replaceStart": rep_start, "replaceEnd": col, "signature": signature}

    cmd = eff_tokens[0].lstrip("$")
    arg_idx = len(eff_tokens)  # 1 means completing first argument after command
    prev = eff_tokens[-1]

    # Command-specific contextual completion
    candidates: List[dict] = []

    if cmd == "execute" and not after_run:
        if prev in ("if", "unless"):
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["execute_if"]]
        elif prev == "store":
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["execute_store"]]
        elif prev in ("result", "success") and len(eff_tokens) >= 2 and eff_tokens[-2] == "store":
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["execute_store_target"]]
        elif prev == "on":
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["execute_on"]]
        elif prev == "predicate":
            candidates = [
                _make_item(p, "predicate", f"Predicate ({fp})")
                for p, fp in sorted(index.predicates.items())
            ]
        elif prev == "in":
            dims = list(VANILLA_DIMENSIONS) + sorted(index.dimensions.keys())
            candidates = [_make_item(d, "dimension", "Dimension") for d in dims]
        elif prev == "storage":
            candidates = [_make_item(s, "storage", "Command storage") for s in sorted(index.storages)]
        elif prev == "function":
            candidates = _all_function_items(index)
        elif prev in ("as", "at", "entity"):
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif prev == "summon":
            candidates = [_make_item(e, "entity", "Entity type") for e in ENTITY_TYPES]
        else:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["execute"]]
            if current.startswith("@"):
                candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]

    elif cmd == "function":
        if arg_idx == 1:
            candidates = _all_function_items(index)
        elif arg_idx == 2:
            candidates = [_make_item("with", "keyword", "Pass macro arguments from storage/entity/block")]
        elif prev == "with":
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data_target"]]
        elif prev == "storage":
            candidates = [_make_item(s, "storage", "Command storage") for s in sorted(index.storages)]

    elif cmd == "scoreboard":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["scoreboard"]]
        elif eff_tokens[1] == "objectives":
            if arg_idx == 2:
                candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["scoreboard_objectives"]]
            elif arg_idx == 3 and eff_tokens[2] in ("remove", "modify"):
                candidates = [_make_item(o, "scoreboard", "Objective") for o in sorted(index.scoreboards)]
            elif arg_idx == 4 and eff_tokens[2] == "add":
                candidates = [_make_item(c, "keyword", "Scoreboard criterion") for c in SCOREBOARD_CRITERIA]
        elif eff_tokens[1] == "players":
            if arg_idx == 2:
                candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["scoreboard_players"]]
            elif arg_idx == 3:
                candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
            elif arg_idx == 4:
                candidates = [_make_item(o, "scoreboard", "Objective") for o in sorted(index.scoreboards)]
            elif arg_idx == 5 and eff_tokens[2] == "operation":
                candidates = [
                    _make_item(op, "operator", desc)
                    for op, desc in [
                        ("=", "Assign"),
                        ("+=", "Add"),
                        ("-=", "Subtract"),
                        ("*=", "Multiply"),
                        ("/=", "Floor divide"),
                        ("%=", "Modulo"),
                        ("<", "Min"),
                        (">", "Max"),
                        ("><", "Swap"),
                    ]
                ]
            elif arg_idx == 7 and eff_tokens[2] == "operation":
                candidates = [_make_item(o, "scoreboard", "Objective") for o in sorted(index.scoreboards)]

    elif cmd == "data":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data"]]
        elif arg_idx == 2:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data_target"]]
        elif prev == "storage":
            candidates = [_make_item(s, "storage", "Command storage") for s in sorted(index.storages)]
        elif prev == "entity":
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif eff_tokens[1] == "merge" and (
            (eff_tokens[2] == "entity" and arg_idx == 4)
            or (eff_tokens[2] == "storage" and arg_idx == 4)
            or (eff_tokens[2] == "block" and arg_idx == 6)
        ):
            candidates = [
                _make_item("{...}", "nbt_tag", "Open SNBT compound to merge", insert="{}", caret_offset=-1, retrigger=True)
            ]
        elif eff_tokens[1] in ("get", "modify", "remove") and (
            (eff_tokens[2] == "entity" and arg_idx == 4)
            or (eff_tokens[2] == "block" and arg_idx == 6)
        ):
            root_schema = _infer_selector_schema(eff_tokens[3]) if eff_tokens[2] == "entity" else "block_entity"
            path_items, rep_start = _complete_nbt_dot_path(current, tok_start, root_schema)
            return {"items": path_items, "replaceStart": rep_start, "replaceEnd": col, "signature": signature}
        elif eff_tokens[1] == "modify" and (
            (eff_tokens[2] in ("entity", "storage") and arg_idx == 5)
            or (eff_tokens[2] == "block" and arg_idx == 7)
        ):
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data_modify_op"]]
        elif eff_tokens[1] == "modify" and prev in ("set", "merge", "append", "prepend"):
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data_modify_src"]]
        elif prev == "from":
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["data_target"]]

    elif cmd == "give":
        if arg_idx == 1:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 2:
            candidates = [_make_item(i, "item", "Vanilla item (add [...] for 1.21.11 components)") for i in VANILLA_ITEMS]

    elif cmd == "item":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["item"]]
        elif arg_idx == 2:
            candidates = [_make_item("entity", "keyword", "Entity slot"), _make_item("block", "keyword", "Block container slot")]
        elif arg_idx == 3 and eff_tokens[2] == "entity":
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 4 and eff_tokens[2] == "entity":
            candidates = [_make_item(sl, "property", "Equipment/inventory slot") for sl in EQUIPMENT_SLOTS]
        elif prev == "with":
            candidates = [_make_item(i, "item", "Vanilla item") for i in VANILLA_ITEMS]

    elif cmd == "summon":
        if arg_idx == 1:
            candidates = [_make_item(e, "entity", "Entity type") for e in ENTITY_TYPES]
        elif arg_idx == 2:
            candidates = [
                _make_item("~ ~ ~", "keyword", "Relative position (current execution coords)"),
                _make_item("^ ^ ^", "keyword", "Local position (facing-relative coords)"),
                _make_item("~", "keyword", "Relative X coordinate"),
            ]
        elif arg_idx == 3:
            candidates = [
                _make_item("~ ~", "keyword", "Relative Y Z coordinates"),
                _make_item("^ ^", "keyword", "Local Y Z coordinates"),
                _make_item("~", "keyword", "Relative Y coordinate"),
            ]
        elif arg_idx == 4:
            candidates = [
                _make_item("~", "keyword", "Relative Z coordinate"),
                _make_item("^", "keyword", "Local Z coordinate"),
            ]
        elif arg_idx == 5:
            ent = eff_tokens[1] if len(eff_tokens) > 1 else "entity"
            candidates = [
                _make_item(
                    "{...}",
                    "nbt_tag",
                    f"Open SNBT entity NBT compound for {ent}",
                    insert="{}",
                    caret_offset=-1,
                    retrigger=True,
                )
            ]

    elif cmd == "tellraw":
        if arg_idx == 1:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 2:
            candidates = [
                _make_item("{...}", "nbt_tag", "JSON/SNBT text component", insert="{}", caret_offset=-1, retrigger=True)
            ]

    elif cmd == "tag":
        if arg_idx == 1:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 2:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["tag"]]
        elif arg_idx == 3:
            candidates = [_make_item(t, "tag", "Project tag") for t in sorted(index.tags)]

    elif cmd == "schedule":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["schedule"]]
        elif arg_idx == 2:
            candidates = _all_function_items(index)
        elif arg_idx == 4:
            candidates = [
                _make_item("append", "keyword", "Allow multiple scheduled instances"),
                _make_item("replace", "keyword", "Replace existing schedule for this function"),
            ]

    elif cmd == "advancement":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["advancement"]]
        elif arg_idx == 2:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 3:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["advancement_mode"]]
        elif arg_idx == 4:
            candidates = [
                _make_item(a, "advancement", f"Advancement ({fp})")
                for a, fp in sorted(index.advancements.items())
            ]

    elif cmd == "dialog":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["dialog"]]
        elif arg_idx == 2:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 3 and eff_tokens[1] == "show":
            candidates = [
                _make_item(d, "dialog", f"Dialog ({fp})")
                for d, fp in sorted(index.dialogs.items())
            ]

    elif cmd == "attribute":
        if arg_idx == 1:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 2:
            candidates = [_make_item(a, "attribute", "1.21.11 entity attribute") for a in ATTRIBUTES]
        elif arg_idx == 3:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["attribute"]]

    elif cmd == "playsound":
        if arg_idx == 1:
            candidates = [
                _make_item(s, "sound", f"Resourcepack sound ({fp})")
                for s, fp in sorted(index.sounds.items())
            ]
        elif arg_idx == 2:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["sound_source"]]
        elif arg_idx == 3:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]

    elif cmd == "particle":
        if arg_idx == 1:
            candidates = [_make_item(p, "particle", "Particle type") for p in PARTICLES]

    elif cmd == "effect":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["effect"]]
        elif arg_idx == 2:
            candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]
        elif arg_idx == 3:
            candidates = [_make_item(ef, "effect", "1.21.11 status effect") for ef in STATUS_EFFECTS]

    elif cmd == "loot":
        if arg_idx == 1:
            candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS["loot"]]
        elif prev == "loot":
            candidates = [
                _make_item(lt, "loot_table", f"Loot table ({fp})")
                for lt, fp in sorted(index.loot_tables.items())
            ]

    elif cmd in SUBCOMMANDS and arg_idx == 1:
        candidates = [_make_item(k, "keyword", d) for k, d in SUBCOMMANDS[cmd]]

    # Generic selector fallback whenever typing `@`
    if not candidates and (current.startswith("@") or arg_idx == 1 and cmd in ("kill", "tp", "teleport", "clear", "tellraw", "damage", "ride", "rotate", "xp", "experience", "enchant", "effect", "title")):
        candidates = [_make_item(s, "selector", d) for s, d in SELECTORS]

    return {
        "items": _filter_items(candidates, current),
        "replaceStart": tok_start,
        "replaceEnd": col,
        "signature": signature,
    }


def _all_function_items(index: ProjectIndex) -> List[dict]:
    items = []
    for fid, fp in sorted(index.functions.items()):
        macros = index.function_macros.get(fid)
        detail = f"Function ({fp})"
        if macros:
            detail += f" — macro args: {', '.join(macros)}"
        items.append(_make_item(fid, "function", detail))
    for tid, fp in sorted(index.function_tags.items()):
        items.append(_make_item(tid, "function_tag", f"Function tag ({fp})"))
    return items


def resolve_definition(text: str, line: int, col: int, index: ProjectIndex) -> Optional[dict]:
    """Resolve a resource location under cursor to its file path in datapack or resourcepack."""
    lines = text.splitlines()
    if not (0 <= line < len(lines)):
        return None
    raw = lines[line]
    # Expand around col for resource location characters
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_./-:#")
    start = min(col, len(raw))
    while start > 0 and raw[start - 1] in allowed:
        start -= 1
    end = min(col, len(raw))
    while end < len(raw) and raw[end] in allowed:
        end += 1
    token = raw[start:end]
    if ":" not in token:
        return None

    # Check every registry
    for kind, table in (
        ("function", index.functions),
        ("function_tag", index.function_tags),
        ("predicate", index.predicates),
        ("advancement", index.advancements),
        ("loot_table", index.loot_tables),
        ("dialog", index.dialogs),
        ("dimension", index.dimensions),
        ("item_model", index.item_models),
        ("model", index.models),
        ("texture", index.textures),
        ("sound", index.sounds),
    ):
        if token in table:
            return {"kind": kind, "id": token, "path": table[token]}
    return None


def _check_balanced(line: str) -> Optional[str]:
    stack: List[str] = []
    pairs = {"}": "{", "]": "[", ")": "("}
    in_quote: Optional[str] = None
    i = 0
    while i < len(line):
        ch = line[i]
        if in_quote:
            if ch == "\\" and i + 1 < len(line):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ('"', "'"):
                in_quote = ch
            elif ch in "{[(":
                stack.append(ch)
            elif ch in "}])":
                if not stack or stack[-1] != pairs[ch]:
                    return f"Unmatched closing '{ch}'"
                stack.pop()
        i += 1
    if in_quote:
        return f"Unclosed string literal ({in_quote})"
    if stack:
        return f"Unclosed '{stack[-1]}'"
    return None


def diagnose_file(text: str, file_path: str, index: ProjectIndex) -> List[dict]:
    """Run fast live diagnostics on a .mcfunction or .json/.mcmeta file."""
    diags: List[dict] = []

    if file_path.endswith((".json", ".mcmeta")):
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            diags.append(
                {
                    "line": max(0, exc.lineno - 1),
                    "col": max(0, exc.colno - 1),
                    "severity": "error",
                    "message": f"Invalid JSON: {exc.msg}",
                    "file": file_path,
                }
            )
        return diags

    if not file_path.endswith(".mcfunction"):
        return diags

    project_ns = set(index.namespaces)

    for line_no, raw in enumerate(text.splitlines()):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        # Leading slash warning
        if stripped.startswith("/"):
            diags.append(
                {
                    "line": line_no,
                    "col": raw.find("/"),
                    "severity": "error",
                    "message": "Do not prefix commands with '/' inside .mcfunction files.",
                    "file": file_path,
                }
            )
            continue

        # Macro check: $(var) used without leading $
        if "$(" in stripped and not stripped.startswith("$"):
            diags.append(
                {
                    "line": line_no,
                    "col": raw.find("$("),
                    "severity": "error",
                    "message": "Macro variable '$(...)' requires the line to start with '$'.",
                    "file": file_path,
                }
            )

        # Command existence check (skip macro lines with dynamic command names)
        first_tok = stripped.lstrip("$").split(None, 1)[0]
        if "$(" not in first_tok and first_tok not in COMMAND_SET:
            diags.append(
                {
                    "line": line_no,
                    "col": raw.find(first_tok),
                    "severity": "warning",
                    "message": f"Unknown 1.21.11 command '{first_tok}'.",
                    "file": file_path,
                }
            )

        # Bracket / quote balance check
        bal_err = _check_balanced(stripped)
        if bal_err:
            diags.append(
                {
                    "line": line_no,
                    "col": 0,
                    "severity": "error",
                    "message": bal_err,
                    "file": file_path,
                }
            )

        # Catch legacy/colon syntax inside item component brackets e.g. [customdata:{}] or [nbt:{}]
        m_bad_comp = re.search(r"\[\s*(?:minecraft:)?(customdata|custom_data|nbt)\s*:", raw, re.IGNORECASE)
        if m_bad_comp and first_tok in ("give", "item", "clear"):
            diags.append(
                {
                    "line": line_no,
                    "col": m_bad_comp.start(1),
                    "severity": "error",
                    "message": "1.21.11 item components use '=' and 'minecraft:custom_data={...}' (not ':' or 'nbt:').",
                    "file": file_path,
                }
            )

        # Check function calls
        for m in FUNC_CALL_RE.finditer(raw):
            ref = m.group(1)
            if "$(" in ref:
                continue
            if not RESLOC_RE.match(ref):
                diags.append(
                    {
                        "line": line_no,
                        "col": m.start(1),
                        "severity": "error",
                        "message": f"Invalid resource location '{ref}' (must be lowercase [a-z0-9_./-]).",
                        "file": file_path,
                    }
                )
            elif ref.startswith("#"):
                ns = ref[1:].split(":", 1)[0]
                if ns in project_ns and ref not in index.function_tags:
                    diags.append(
                        {
                            "line": line_no,
                            "col": m.start(1),
                            "severity": "warning",
                            "message": f"Function tag '{ref}' not found in datapack.",
                            "file": file_path,
                        }
                    )
            else:
                ns = ref.split(":", 1)[0]
                if ns in project_ns and ref not in index.functions:
                    diags.append(
                        {
                            "line": line_no,
                            "col": m.start(1),
                            "severity": "warning",
                            "message": f"Function '{ref}' not found in datapack.",
                            "file": file_path,
                        }
                    )

        # Check predicate refs
        for m in PRED_REF_RE.finditer(raw):
            ref = m.group(1)
            if "$(" in ref:
                continue
            ns = ref.split(":", 1)[0]
            if ns in project_ns and ref not in index.predicates:
                diags.append(
                    {
                        "line": line_no,
                        "col": m.start(1),
                        "severity": "warning",
                        "message": f"Predicate '{ref}' not found in datapack.",
                        "file": file_path,
                    }
                )

        # Check cross-pack item_model refs
        for m in ITEM_MODEL_REF_RE.finditer(raw):
            ref = m.group(1)
            if "$(" in ref:
                continue
            ns = ref.split(":", 1)[0]
            if ns in project_ns and ref not in index.item_models:
                diags.append(
                    {
                        "line": line_no,
                        "col": m.start(1),
                        "severity": "warning",
                        "message": f"Item model '{ref}' not found in resourcepack/assets/{ns}/items/.",
                        "file": file_path,
                    }
                )

        # Check dialog refs
        for m in DIALOG_REF_RE.finditer(raw):
            ref = m.group(1)
            if "$(" in ref:
                continue
            ns = ref.split(":", 1)[0]
            if ns in project_ns and ref not in index.dialogs:
                diags.append(
                    {
                        "line": line_no,
                        "col": m.start(1),
                        "severity": "warning",
                        "message": f"Dialog '{ref}' not found in datapack/data/{ns}/dialog/.",
                        "file": file_path,
                    }
                )

    return diags
