"""Live cross-pack symbol indexer for Minecraft 1.21.11 Datapacks + Resourcepacks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Set

from .constants import LEGACY_PLURAL_FOLDERS
from .vfs import BaseFS

OBJ_ADD_RE = re.compile(r"\bscoreboard\s+objectives\s+add\s+([A-Za-z0-9_.+-]+)")
STORAGE_RE = re.compile(r"\bstorage\s+([a-z0-9_.-]+:[a-z0-9_./-]+)")
TAG_RE = re.compile(r"\btag\s+\S+\s+(?:add|remove)\s+([A-Za-z0-9_.+-]+)")
MACRO_VAR_RE = re.compile(r"\$\(([A-Za-z0-9_]+)\)")
CUSTOM_DATA_BLOCK_RE = re.compile(r"(?:minecraft:)?custom_data\s*=\s*\{([^{}]{1,200})\}")
SNBT_KEY_RE = re.compile(r'(?:^|,)\s*"?([A-Za-z0-9_.-]+)"?\s*:')


@dataclass
class ProjectIndex:
    namespaces: Set[str] = field(default_factory=set)
    # Datapack registries: resource_id -> workspace relative path
    functions: Dict[str, str] = field(default_factory=dict)
    function_tags: Dict[str, str] = field(default_factory=dict)
    predicates: Dict[str, str] = field(default_factory=dict)
    advancements: Dict[str, str] = field(default_factory=dict)
    loot_tables: Dict[str, str] = field(default_factory=dict)
    recipes: Dict[str, str] = field(default_factory=dict)
    dialogs: Dict[str, str] = field(default_factory=dict)
    dimensions: Dict[str, str] = field(default_factory=dict)
    enchantments: Dict[str, str] = field(default_factory=dict)
    structures: Dict[str, str] = field(default_factory=dict)
    # Resourcepack registries: resource_id -> workspace relative path
    item_models: Dict[str, str] = field(default_factory=dict)
    models: Dict[str, str] = field(default_factory=dict)
    textures: Dict[str, str] = field(default_factory=dict)
    sounds: Dict[str, str] = field(default_factory=dict)
    # Inferred runtime symbols from .mcfunction scans
    scoreboards: Set[str] = field(default_factory=set)
    storages: Set[str] = field(default_factory=set)
    tags: Set[str] = field(default_factory=set)
    custom_data_keys: Set[str] = field(default_factory=set)
    function_macros: Dict[str, List[str]] = field(default_factory=dict)
    # Structural warnings (e.g. legacy 1.20 plural folder names)
    legacy_paths: List[Dict[str, str]] = field(default_factory=list)

    def to_summary(self) -> dict:
        return {
            "namespaces": sorted(self.namespaces),
            "counts": {
                "functions": len(self.functions),
                "function_tags": len(self.function_tags),
                "predicates": len(self.predicates),
                "advancements": len(self.advancements),
                "loot_tables": len(self.loot_tables),
                "dialogs": len(self.dialogs),
                "dimensions": len(self.dimensions),
                "item_models": len(self.item_models),
                "models": len(self.models),
                "textures": len(self.textures),
                "sounds": len(self.sounds),
                "scoreboards": len(self.scoreboards),
                "storages": len(self.storages),
                "tags": len(self.tags),
            },
            "functions": sorted(self.functions.keys()),
            "function_tags": sorted(self.function_tags.keys()),
            "item_models": sorted(self.item_models.keys()),
            "scoreboards": sorted(self.scoreboards),
            "storages": sorted(self.storages),
            "tags": sorted(self.tags),
            "legacy_paths": self.legacy_paths,
        }


def _strip_ext(rel: str, ext: str) -> str:
    return rel[:-len(ext)] if rel.endswith(ext) else rel


def build_index(fs: BaseFS) -> ProjectIndex:
    """Scan datapack/ and resourcepack/ and build a full cross-pack ProjectIndex."""
    idx = ProjectIndex()

    # 1. Scan Datapack
    for path in fs.list_files("datapack/data"):
        # Expected: datapack/data/<ns>/<category>/<rest>
        parts = path.split("/")
        if len(parts) < 4:
            continue
        ns = parts[2]
        if ns != "minecraft":
            idx.namespaces.add(ns)

        cat = parts[3]
        rest = "/".join(parts[4:]) if len(parts) > 4 else ""

        # Check legacy pre-1.21 plural folders
        two_part = f"{parts[3]}/{parts[4]}" if len(parts) > 4 else ""
        if two_part in LEGACY_PLURAL_FOLDERS:
            idx.legacy_paths.append(
                {
                    "path": path,
                    "legacy": two_part,
                    "expected": LEGACY_PLURAL_FOLDERS[two_part],
                }
            )
        elif cat in LEGACY_PLURAL_FOLDERS:
            idx.legacy_paths.append(
                {
                    "path": path,
                    "legacy": cat,
                    "expected": LEGACY_PLURAL_FOLDERS[cat],
                }
            )

        if cat == "function" and rest.endswith(".mcfunction"):
            fid = f"{ns}:{_strip_ext(rest, '.mcfunction')}"
            idx.functions[fid] = path
            _scan_mcfunction_symbols(fs, path, fid, idx)
        elif cat == "tags" and len(parts) >= 6 and parts[4] == "function" and rest.endswith(".json"):
            tag_sub = "/".join(parts[5:])
            tid = f"#{ns}:{_strip_ext(tag_sub, '.json')}"
            idx.function_tags[tid] = path
        elif cat == "predicate" and rest.endswith(".json"):
            idx.predicates[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "advancement" and rest.endswith(".json"):
            idx.advancements[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "loot_table" and rest.endswith(".json"):
            idx.loot_tables[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "recipe" and rest.endswith(".json"):
            idx.recipes[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "dialog" and rest.endswith(".json"):
            idx.dialogs[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "dimension" and rest.endswith(".json"):
            idx.dimensions[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "enchantment" and rest.endswith(".json"):
            idx.enchantments[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "structure" and rest.endswith(".nbt"):
            idx.structures[f"{ns}:{_strip_ext(rest, '.nbt')}"] = path

    # 2. Scan Resourcepack
    for path in fs.list_files("resourcepack/assets"):
        # Expected: resourcepack/assets/<ns>/<category>/<rest>
        parts = path.split("/")
        if len(parts) < 4:
            continue
        ns = parts[2]
        if ns != "minecraft":
            idx.namespaces.add(ns)

        cat = parts[3]
        rest = "/".join(parts[4:]) if len(parts) > 4 else ""

        if cat == "items" and rest.endswith(".json"):
            idx.item_models[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "models" and rest.endswith(".json"):
            idx.models[f"{ns}:{_strip_ext(rest, '.json')}"] = path
        elif cat == "textures" and rest.endswith(".png"):
            idx.textures[f"{ns}:{_strip_ext(rest, '.png')}"] = path
        elif cat == "sounds.json":
            try:
                sounds_data = json.loads(fs.read_text(path))
                if isinstance(sounds_data, dict):
                    for sound_key in sounds_data.keys():
                        idx.sounds[f"{ns}:{sound_key}"] = path
            except Exception:
                pass

    return idx


def _scan_mcfunction_symbols(fs: BaseFS, path: str, fid: str, idx: ProjectIndex) -> None:
    try:
        text = fs.read_text(path)
    except Exception:
        return
    macros: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        for m in OBJ_ADD_RE.finditer(line):
            idx.scoreboards.add(m.group(1))
        for m in STORAGE_RE.finditer(line):
            idx.storages.add(m.group(1))
        for m in TAG_RE.finditer(line):
            idx.tags.add(m.group(1))
        for m in CUSTOM_DATA_BLOCK_RE.finditer(line):
            for km in SNBT_KEY_RE.finditer(m.group(1)):
                idx.custom_data_keys.add(km.group(1))
        if line.startswith("$"):
            for m in MACRO_VAR_RE.finditer(line):
                var = m.group(1)
                if var not in macros:
                    macros.append(var)
    if macros:
        idx.function_macros[fid] = macros
