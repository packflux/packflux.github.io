"""Project scaffolding, Animated Java-inspired plumbing sync, and live folder mounting."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .constants import (
    GENERATED_HEADER,
    INTERNAL_DIR,
    MC_VERSION,
    META_DIR,
    make_datapack_mcmeta,
    make_resourcepack_mcmeta,
)
from .blocks import compile_all_blocks
from .entities import compile_all_entities
from .events import compile_all_events
from .items import compile_all_items
from .models_anim import compile_all_models
from .vfs import BaseFS, CompositeFS, DiskFS, MemoryFS

NAMESPACE_RE = re.compile(r"^[a-z0-9_.-]+$")


def sanitize_namespace(name: str) -> str:
    ns = re.sub(r"[^a-z0-9_.-]+", "_", name.strip().lower()).strip("_")
    return ns or "mypack"


def read_json_safe(fs: BaseFS, path: str, default: Optional[dict] = None) -> dict:
    if not fs.is_file(path):
        return dict(default or {})
    try:
        data = json.loads(fs.read_text(path))
        return data if isinstance(data, dict) else dict(default or {})
    except Exception:
        return dict(default or {})


def write_json_pretty(fs: BaseFS, path: str, payload: dict) -> None:
    fs.write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def infer_namespace(fs: BaseFS) -> str:
    """Detect the primary custom namespace from .mcide/project.json or datapack/data/."""
    meta = read_json_safe(fs, f"{META_DIR}/project.json")
    if meta.get("namespace"):
        return str(meta["namespace"])
    namespaces = set()
    for f in fs.list_files("datapack/data"):
        parts = f.split("/")
        if len(parts) >= 3 and parts[2] != "minecraft":
            namespaces.add(parts[2])
    if namespaces:
        return sorted(namespaces)[0]
    for f in fs.list_files("resourcepack/assets"):
        parts = f.split("/")
        if len(parts) >= 3 and parts[2] != "minecraft":
            namespaces.add(parts[2])
    if namespaces:
        return sorted(namespaces)[0]
    return "mypack"


def merge_function_tag(fs: BaseFS, tag_path: str, required_entry: str) -> None:
    """Safely merge a function entry into a minecraft function tag without wiping user values."""
    data = read_json_safe(fs, tag_path, default={"values": []})
    values = data.get("values")
    if not isinstance(values, list):
        values = []
    if required_entry not in values:
        values.append(required_entry)
    data["values"] = values
    write_json_pretty(fs, tag_path, data)


def sync_internal_plumbing(fs: BaseFS, namespace: str) -> List[str]:
    """Regenerate ONLY _mcide/ plumbing files and safely merge load/tick tags.

    Never overwrites user-authored .mcfunction files outside '_mcide/'.
    """
    ns = sanitize_namespace(namespace)
    written: List[str] = []

    load_tag = "datapack/data/minecraft/tags/function/load.json"
    tick_tag = "datapack/data/minecraft/tags/function/tick.json"
    merge_function_tag(fs, load_tag, f"{ns}:{INTERNAL_DIR}/load")
    merge_function_tag(fs, tick_tag, f"{ns}:{INTERNAL_DIR}/tick")
    written.extend([load_tag, tick_tag])

    # Compile Custom Items into _mcide/items/ + RP items & models
    written.extend(compile_all_items(fs, ns))

    # Compile 3D Animated Models & Keyframe Clips into _mcide/models/ + RP per-bone models
    mdl_load_lines, mdl_tick_lines, mdl_written = compile_all_models(fs, ns)
    written.extend(mdl_written)

    # Compile Custom Blocks into _mcide/blocks/ + RP block models
    blk_tick_lines, blk_written = compile_all_blocks(fs, ns)
    written.extend(blk_written)

    # Compile Custom Entities into _mcide/entities/ + RP display models
    ent_tick_lines, ent_written = compile_all_entities(fs, ns)
    written.extend(ent_written)

    # Compile Event Listeners into _mcide/events/ and collect load/tick hooks
    ev_load_lines, ev_tick_lines, ev_written = compile_all_events(fs, ns)
    written.extend(ev_written)
    all_load_lines = mdl_load_lines + ev_load_lines
    all_tick_lines = mdl_tick_lines + blk_tick_lines + ent_tick_lines + ev_tick_lines

    # Load dispatcher calls user load function if present
    user_load = f"datapack/data/{ns}/function/load.mcfunction"
    user_tick = f"datapack/data/{ns}/function/tick.mcfunction"

    load_lines = [GENERATED_HEADER.rstrip("\n")]
    load_lines.append(f"scoreboard objectives add {ns}.internal dummy")
    if all_load_lines:
        load_lines.append("")
        load_lines.append("# Animation & Event Listener Objectives")
        load_lines.extend(all_load_lines)
    if fs.is_file(user_load):
        load_lines.append("")
        load_lines.append(f"function {ns}:load")
    internal_load = f"datapack/data/{ns}/function/{INTERNAL_DIR}/load.mcfunction"
    fs.write_text(internal_load, "\n".join(load_lines) + "\n")
    written.append(internal_load)

    tick_lines = [GENERATED_HEADER.rstrip("\n")]
    if all_tick_lines:
        tick_lines.append("# Event Listener & Entity Spawn Dispatchers")
        tick_lines.extend(all_tick_lines)
    if fs.is_file(user_tick):
        if all_tick_lines:
            tick_lines.append("")
        tick_lines.append(f"function {ns}:tick")
    internal_tick = f"datapack/data/{ns}/function/{INTERNAL_DIR}/tick.mcfunction"
    fs.write_text(internal_tick, "\n".join(tick_lines) + "\n")
    written.append(internal_tick)

    return written


def scaffold_new_project(
    fs: BaseFS,
    name: str,
    namespace: str,
    description: str = "",
) -> dict:
    """Create a clean, Animated Java-structured 1.21.11 Datapack + Resourcepack project."""
    ns = sanitize_namespace(namespace)
    desc = description.strip() or f"{name} — Built with PackForge for Minecraft {MC_VERSION}"

    meta = {
        "name": name.strip() or ns,
        "namespace": ns,
        "mc_version": MC_VERSION,
        "description": desc,
        "schema_version": 1,
    }
    write_json_pretty(fs, f"{META_DIR}/project.json", meta)
    fs.mkdir(f"{META_DIR}/events")
    fs.mkdir(f"{META_DIR}/items")
    fs.mkdir(f"{META_DIR}/entities")

    # Datapack pack.mcmeta (1.21.11: format 94 / [94, 0]..[94, 1])
    write_json_pretty(fs, "datapack/pack.mcmeta", make_datapack_mcmeta(desc))

    # User-authored starter functions (created only if missing)
    user_load = f"datapack/data/{ns}/function/load.mcfunction"
    if not fs.is_file(user_load):
        fs.write_text(
            user_load,
            (
                f"# {name} — Load entrypoint (runs on /reload and world load)\n"
                f"# Your code here is NEVER overwritten by PackForge.\n"
                f'tellraw @a [{{"text":"[{name}] ","color":"gold","bold":true}},'
                f'{{"text":"Loaded cleanly for {MC_VERSION}!","color":"green"}}]\n'
            ),
        )

    user_tick = f"datapack/data/{ns}/function/tick.mcfunction"
    if not fs.is_file(user_tick):
        fs.write_text(
            user_tick,
            (
                f"# {name} — Tick entrypoint (runs every tick, 20 Hz)\n"
                f"# Tip: Use Ctrl+Space for 1.21.11 command, component, and cross-pack autocomplete.\n"
            ),
        )

    fs.mkdir(f"datapack/data/{ns}/function/events")
    fs.mkdir(f"datapack/data/{ns}/predicate")
    fs.mkdir(f"datapack/data/{ns}/advancement")
    fs.mkdir(f"datapack/data/{ns}/loot_table")

    # Resourcepack pack.mcmeta (1.21.11: format 75 / [75, 0])
    write_json_pretty(fs, "resourcepack/pack.mcmeta", make_resourcepack_mcmeta(desc))
    fs.mkdir(f"resourcepack/assets/{ns}/items")
    fs.mkdir(f"resourcepack/assets/{ns}/models/item")
    fs.mkdir(f"resourcepack/assets/{ns}/textures/item")
    sounds_path = f"resourcepack/assets/{ns}/sounds.json"
    if not fs.is_file(sounds_path):
        write_json_pretty(fs, sounds_path, {})

    sync_internal_plumbing(fs, ns)
    return meta


def open_workspace_fs(
    project_dir: Optional[str] = None,
    datapack_dir: Optional[str] = None,
    resourcepack_dir: Optional[str] = None,
) -> Tuple[BaseFS, dict]:
    """Open either a unified PackForge project folder or separate live DP + RP folders."""
    if datapack_dir or resourcepack_dir:
        mounts: Dict[str, BaseFS] = {}
        dp_path = Path(datapack_dir).expanduser().resolve() if datapack_dir else None
        rp_path = Path(resourcepack_dir).expanduser().resolve() if resourcepack_dir else None
        mounts["datapack"] = DiskFS(dp_path) if dp_path else MemoryFS()
        mounts["resourcepack"] = DiskFS(rp_path) if rp_path else MemoryFS()
        meta_root = (dp_path.parent / ".packforge_meta") if dp_path else (rp_path.parent / ".packforge_meta")
        mounts[META_DIR] = DiskFS(meta_root)
        fs: BaseFS = CompositeFS(mounts)
    elif project_dir:
        root = Path(project_dir).expanduser().resolve()
        # Smart detection: if user pointed directly at a raw datapack (has data/ + pack.mcmeta)
        if (root / "pack.mcmeta").is_file() and (root / "data").is_dir() and not (root / "datapack").is_dir():
            fs = CompositeFS(
                {
                    "datapack": DiskFS(root),
                    "resourcepack": MemoryFS(),
                    META_DIR: DiskFS(root.parent / f".{root.name}.mcide"),
                }
            )
        elif (root / "pack.mcmeta").is_file() and (root / "assets").is_dir() and not (root / "resourcepack").is_dir():
            fs = CompositeFS(
                {
                    "datapack": MemoryFS(),
                    "resourcepack": DiskFS(root),
                    META_DIR: DiskFS(root.parent / f".{root.name}.mcide"),
                }
            )
        else:
            fs = DiskFS(root)
            fs.mkdir("datapack")
            fs.mkdir("resourcepack")
    else:
        fs = MemoryFS()

    meta = read_json_safe(fs, f"{META_DIR}/project.json")
    ns = meta.get("namespace") or infer_namespace(fs)
    if not meta:
        meta = {
            "name": Path(project_dir).name if project_dir else ns,
            "namespace": ns,
            "mc_version": MC_VERSION,
            "description": "",
            "schema_version": 1,
        }
    return fs, meta
