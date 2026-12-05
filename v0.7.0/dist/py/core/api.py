"""High-level PackForgeEngine facade shared by Desktop HTTP server and Browser Pyodide."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .blocks import (
    delete_block_meta,
    generate_block_texture,
    get_block_studio_schema,
    list_blocks,
    preview_block,
    sanitize_block_id,
    save_block_meta,
)
from .constants import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    INTERNAL_DIR,
    MC_VERSION,
    TEXT_EXTENSIONS,
)
from .entities import (
    delete_entity_meta,
    get_entity_studio_schema,
    list_entities,
    preview_entity,
    save_entity_meta,
)
from .events import (
    EVENT_CATALOG,
    delete_listener_meta,
    list_listeners,
    preview_listener,
    save_listener_meta,
)
from .items import (
    delete_item_meta,
    get_item_studio_schema,
    list_item_textures,
    list_items,
    make_placeholder_png,
    preview_item,
    sanitize_item_id,
    save_item_meta,
)
from .indexer import ProjectIndex, build_index
from .mcfunction_lang import complete_mcfunction, diagnose_file, resolve_definition
from .models_anim import (
    delete_model_meta,
    get_model_studio_schema,
    get_rig_presets,
    list_models,
    preview_model,
    regenerate_model_atlas,
    save_model_meta,
)
from .pack_io import export_pack_zip, import_zip_into_fs
from .project import (
    infer_namespace,
    open_workspace_fs,
    scaffold_new_project,
    sync_internal_plumbing,
)
from .vfs import BaseFS, DiskFS, MemoryFS, norm_rel


def _file_kind(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in TEXT_EXTENSIONS:
        return "text"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    return "binary"


def _is_generated_path(path: str) -> bool:
    parts = path.split("/")
    return INTERNAL_DIR in parts


def _build_nested_tree(files: List[str], dirs: List[str], root_prefix: str) -> List[dict]:
    """Convert flat file/dir lists under root_prefix into a sorted nested tree."""
    root_children: Dict[str, dict] = {}

    def ensure_dir(rel_parts: List[str], full_prefix: str) -> Dict[str, dict]:
        curr = root_children
        acc = full_prefix
        for part in rel_parts:
            acc = f"{acc}/{part}" if acc else part
            node = curr.get(part)
            if node is None:
                node = {
                    "name": part,
                    "path": acc,
                    "type": "dir",
                    "generated": _is_generated_path(acc),
                    "children": {},
                }
                curr[part] = node
            curr = node["children"]
        return curr

    pfx = root_prefix + "/"
    for d in dirs:
        if not d.startswith(pfx):
            continue
        sub = d[len(pfx):]
        if sub:
            ensure_dir(sub.split("/"), root_prefix)

    for f in files:
        if not f.startswith(pfx):
            continue
        sub = f[len(pfx):]
        parts = sub.split("/")
        parent = ensure_dir(parts[:-1], root_prefix)
        name = parts[-1]
        parent[name] = {
            "name": name,
            "path": f,
            "type": "file",
            "kind": _file_kind(f),
            "generated": _is_generated_path(f),
        }

    def finalize(mapping: Dict[str, dict]) -> List[dict]:
        nodes = list(mapping.values())
        for n in nodes:
            if n["type"] == "dir":
                n["children"] = finalize(n["children"])
        # Directories first, then generated last among siblings, alphabetical
        nodes.sort(key=lambda n: (0 if n["type"] == "dir" else 1, 1 if n["generated"] else 0, n["name"].lower()))
        return nodes

    return finalize(root_children)


class PackForgeEngine:
    """Stateful workspace controller exposing pure JSON-compatible IDE operations."""

    def __init__(self, fs: Optional[BaseFS] = None, meta: Optional[dict] = None) -> None:
        if fs is None:
            self.fs: BaseFS = MemoryFS()
            self.meta: dict = scaffold_new_project(
                self.fs,
                name="Starter Pack",
                namespace="starter",
                description=f"Starter 1.21.11 Datapack + Resourcepack",
            )
        else:
            self.fs = fs
            self.meta = meta or {
                "name": "Workspace",
                "namespace": infer_namespace(fs),
                "mc_version": MC_VERSION,
                "description": "",
            }
        self._index: ProjectIndex = build_index(self.fs)

    @property
    def index(self) -> ProjectIndex:
        return self._index

    def reindex(self) -> dict:
        self._index = build_index(self.fs)
        if not self.meta.get("namespace") or self.meta["namespace"] == "mypack":
            inferred = infer_namespace(self.fs)
            if inferred:
                self.meta["namespace"] = inferred
        return self._index.to_summary()

    def status(self) -> dict:
        return {
            "mc_version": MC_VERSION,
            "meta": self.meta,
            "workspace": self.fs.describe(),
            "is_live_disk": not isinstance(self.fs, MemoryFS),
            "index": self._index.to_summary(),
        }

    def new_project(
        self,
        name: str,
        namespace: str,
        description: str = "",
        directory: Optional[str] = None,
    ) -> dict:
        if directory and directory.strip():
            self.fs = DiskFS(directory.strip())
        else:
            self.fs = MemoryFS()
        self.meta = scaffold_new_project(self.fs, name=name, namespace=namespace, description=description)
        self.reindex()
        return self.status()

    def open_project(
        self,
        project_dir: Optional[str] = None,
        datapack_dir: Optional[str] = None,
        resourcepack_dir: Optional[str] = None,
    ) -> dict:
        self.fs, self.meta = open_workspace_fs(
            project_dir=project_dir,
            datapack_dir=datapack_dir,
            resourcepack_dir=resourcepack_dir,
        )
        self.reindex()
        return self.status()

    def get_tree(self) -> dict:
        dp_files = self.fs.list_files("datapack")
        dp_dirs = self.fs.list_dirs("datapack")
        rp_files = self.fs.list_files("resourcepack")
        rp_dirs = self.fs.list_dirs("resourcepack")
        return {
            "datapack": _build_nested_tree(dp_files, dp_dirs, "datapack"),
            "resourcepack": _build_nested_tree(rp_files, rp_dirs, "resourcepack"),
            "all_files": dp_files + rp_files,
        }

    def read_file(self, path: str) -> dict:
        rel = norm_rel(path)
        kind = _file_kind(rel)
        raw = self.fs.read_bytes(rel)
        if kind == "text":
            text = raw.decode("utf-8", errors="replace")
            return {
                "path": rel,
                "kind": kind,
                "generated": _is_generated_path(rel),
                "content": text,
                "size": len(raw),
                "diagnostics": diagnose_file(text, rel, self._index),
            }
        mime, _ = mimetypes.guess_type(rel)
        b64 = base64.b64encode(raw).decode("ascii")
        return {
            "path": rel,
            "kind": kind,
            "generated": _is_generated_path(rel),
            "mime": mime or "application/octet-stream",
            "base64": b64,
            "size": len(raw),
            "diagnostics": [],
        }

    def write_file(self, path: str, content: str, is_base64: bool = False) -> dict:
        rel = norm_rel(path)
        if is_base64:
            self.fs.write_bytes(rel, base64.b64decode(content))
            self.reindex()
            return {"path": rel, "saved": True, "diagnostics": [], "index": self._index.to_summary()}
        self.fs.write_text(rel, content)
        self.reindex()
        diags = diagnose_file(content, rel, self._index)
        return {
            "path": rel,
            "saved": True,
            "diagnostics": diags,
            "index": self._index.to_summary(),
        }

    def create_file(self, path: str, content: str = "") -> dict:
        rel = norm_rel(path)
        if self.fs.exists(rel):
            raise FileExistsError(f"Path already exists: {rel}")
        self.fs.write_text(rel, content)
        self.reindex()
        return {"path": rel, "created": True}

    def create_folder(self, path: str) -> dict:
        rel = norm_rel(path)
        self.fs.mkdir(rel)
        return {"path": rel, "created": True}

    def rename_path(self, old_path: str, new_path: str) -> dict:
        self.fs.rename(old_path, new_path)
        self.reindex()
        return {"old_path": norm_rel(old_path), "new_path": norm_rel(new_path)}

    def delete_path(self, path: str) -> dict:
        rel = norm_rel(path)
        self.fs.delete(rel)
        self.reindex()
        return {"deleted": rel}

    def complete(self, path: str, text: str, line: int, col: int) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return complete_mcfunction(text, line, col, self._index, default_ns=ns)

    def definition(self, path: str, text: str, line: int, col: int) -> dict:
        target = resolve_definition(text, line, col, self._index)
        return {"target": target}

    def diagnose(self, path: str, text: Optional[str] = None) -> dict:
        rel = norm_rel(path)
        src = text if text is not None else self.fs.read_text(rel)
        return {"path": rel, "diagnostics": diagnose_file(src, rel, self._index)}

    def diagnose_project(self) -> dict:
        all_diags: List[dict] = []
        for lp in self._index.legacy_paths:
            all_diags.append(
                {
                    "file": lp["path"],
                    "line": 0,
                    "col": 0,
                    "severity": "error",
                    "message": f"Legacy pre-1.21 folder '{lp['legacy']}/' — rename to singular '{lp['expected']}/' for 1.21.11.",
                }
            )
        for path in self.fs.list_files("datapack") + self.fs.list_files("resourcepack"):
            if path.endswith((".mcfunction", ".json", ".mcmeta")):
                try:
                    txt = self.fs.read_text(path)
                    all_diags.extend(diagnose_file(txt, path, self._index))
                except Exception:
                    pass
        return {"diagnostics": all_diags}

    def sync_plumbing(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {"written": written, "index": self._index.to_summary()}

    # ---- Milestone 2: Event Listener Studio ----
    def list_events(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return {
            "namespace": ns,
            "catalog": EVENT_CATALOG,
            "events": list_listeners(self.fs, ns),
        }

    def save_event(self, event: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        ev = save_listener_meta(self.fs, event, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "event": ev,
            "written": written,
            "status": self.status(),
        }

    def delete_event(self, event_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        delete_listener_meta(self.fs, event_id)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "deleted": event_id,
            "written": written,
            "status": self.status(),
        }

    def preview_event(self, event: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return preview_listener(event, ns)

    # ---- Milestone 3: Custom Item Studio ----
    def list_items(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return {
            "namespace": ns,
            "schema": get_item_studio_schema(),
            "items": list_items(self.fs, ns),
            "textures": list_item_textures(self.fs, ns),
        }

    def save_item(self, item: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        saved = save_item_meta(self.fs, item, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "item": saved,
            "written": written,
            "textures": list_item_textures(self.fs, ns),
            "status": self.status(),
        }

    def delete_item(self, item_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        delete_item_meta(self.fs, item_id, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "deleted": item_id,
            "written": written,
            "status": self.status(),
        }

    def preview_item(self, item: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return preview_item(item, ns)

    def upload_item_texture(self, name: str, base64_png: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        stem = sanitize_item_id(Path(name).stem)
        path = f"resourcepack/assets/{ns}/textures/item/{stem}.png"
        self.fs.write_bytes(path, base64.b64decode(base64_png))
        self.reindex()
        return {
            "id": f"{ns}:item/{stem}",
            "path": path,
            "textures": list_item_textures(self.fs, ns),
        }

    def generate_placeholder_texture(self, name: str, accent_hex: str = "") -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        stem = sanitize_item_id(Path(name).stem)
        path = f"resourcepack/assets/{ns}/textures/item/{stem}.png"
        self.fs.write_bytes(path, make_placeholder_png(stem, accent_hex=accent_hex))
        self.reindex()
        return {
            "id": f"{ns}:item/{stem}",
            "path": path,
            "textures": list_item_textures(self.fs, ns),
        }

    # ---- Milestone 4: Custom Entity Studio ----
    def list_entities(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return {
            "namespace": ns,
            "schema": get_entity_studio_schema(self.fs, ns),
            "entities": list_entities(self.fs, ns),
            "textures": list_item_textures(self.fs, ns),
        }

    def save_entity(self, entity: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        saved = save_entity_meta(self.fs, entity, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "entity": saved,
            "written": written,
            "textures": list_item_textures(self.fs, ns),
            "status": self.status(),
        }

    def delete_entity(self, entity_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        delete_entity_meta(self.fs, entity_id, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "deleted": entity_id,
            "written": written,
            "status": self.status(),
        }

    def preview_entity(self, entity: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return preview_entity(self.fs, entity, ns)

    # ---- Milestone 5 (v0.5.0): 3D Model & Keyframe Animation Studio ----
    def list_models(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return {
            "namespace": ns,
            "schema": get_model_studio_schema(),
            "models": list_models(self.fs, ns),
        }

    def get_model_preset(self, preset_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        presets = get_rig_presets()
        raw = presets.get(preset_id) or presets["blank_cube"]
        from .models_anim import normalize_model
        return {"preset": normalize_model(raw, ns)}

    def save_model(self, model: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        saved = save_model_meta(self.fs, model, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "model": saved,
            "written": written,
            "status": self.status(),
        }

    def delete_model(self, model_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        delete_model_meta(self.fs, model_id)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "deleted": model_id,
            "written": written,
            "status": self.status(),
        }

    def preview_model(self, model: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return preview_model(model, ns)

    def regenerate_model_atlas(self, model_id: str, palette: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        res = regenerate_model_atlas(self.fs, model_id, palette or {}, ns)
        self.reindex()
        return res

    # ---- v0.6.0: Custom Block Studio ----
    def list_blocks(self) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return {
            "namespace": ns,
            "schema": get_block_studio_schema(),
            "blocks": list_blocks(self.fs, ns),
        }

    def save_block(self, block: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        saved = save_block_meta(self.fs, block, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "block": saved,
            "written": written,
            "status": self.status(),
        }

    def delete_block(self, block_id: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        delete_block_meta(self.fs, block_id, ns)
        written = sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "deleted": block_id,
            "written": written,
            "status": self.status(),
        }

    def preview_block(self, block: dict) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        return preview_block(block, ns)

    def upload_block_texture(self, name: str, base64_png: str) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        bid = sanitize_block_id(Path(name).stem)
        path = f"resourcepack/assets/{ns}/textures/block/{bid}.png"
        self.fs.write_bytes(path, base64.b64decode(base64_png))
        self.reindex()
        return {"id": f"{ns}:block/{bid}", "path": path}

    def generate_block_texture(
        self,
        block_id: str,
        pattern: str = "runes",
        base_color: str = "#263044",
        accent_color: str = "#38bdf8",
    ) -> dict:
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        res = generate_block_texture(self.fs, block_id, pattern, base_color, accent_color, ns)
        self.reindex()
        return res

    # ---- v0.7.0: IDE-First Power Tools (Project Search & Eject to Raw Code) ----
    def search_project(self, query: str, case_sensitive: bool = False, limit: int = 120) -> dict:
        q = (query or "").strip()
        if not q:
            return {"query": "", "matches": [], "total": 0}
        needle = q if case_sensitive else q.lower()
        matches: List[dict] = []
        total = 0
        for path in sorted(self.fs.list_files("datapack") + self.fs.list_files("resourcepack")):
            if _file_kind(path) != "text":
                continue
            try:
                text = self.fs.read_text(path)
            except Exception:
                continue
            for idx, line in enumerate(text.splitlines(), start=1):
                hay = line if case_sensitive else line.lower()
                col = hay.find(needle)
                if col != -1:
                    total += 1
                    if len(matches) < limit:
                        matches.append({
                            "path": path,
                            "line": idx,
                            "col": col + 1,
                            "preview": line.strip()[:160],
                            "generated": _is_generated_path(path),
                        })
        return {"query": q, "matches": matches, "total": total}

    def eject_asset(self, kind: str, asset_id: str) -> dict:
        """Eject a managed studio asset (item, block, entity, event) out of _mcide/ into user-owned files."""
        ns = self.meta.get("namespace") or infer_namespace(self.fs)
        k = (kind or "").strip().lower()
        aid = (asset_id or "").strip()
        if k not in ("item", "block", "entity", "event") or not aid:
            raise ValueError(f"Unsupported eject target: {kind}:{asset_id}")

        folder_map = {"item": "items", "block": "blocks", "entity": "entities", "event": "events"}
        sub = folder_map[k]
        eject_dir = f"ejected/{k}_{aid}"
        ejected_files: List[str] = []
        entry_file = ""

        # Find all generated _mcide/ files belonging to this asset
        prefixes = [
            f"datapack/data/{ns}/function/{INTERNAL_DIR}/{sub}",
            f"datapack/data/{ns}/loot_table/{INTERNAL_DIR}/{sub}",
            f"datapack/data/{ns}/predicate/{INTERNAL_DIR}/{sub}",
            f"datapack/data/{ns}/advancement/{INTERNAL_DIR}/{sub}",
        ]
        for pfx in prefixes:
            for src_path in sorted(self.fs.list_files(pfx)):
                fname = src_path.split("/")[-1]
                stem = fname.rsplit(".", 1)[0]
                if aid not in stem:
                    continue
                content = self.fs.read_text(src_path)
                # Strip auto-generated warning header & rewrite internal references to user-owned ejected/ folder
                lines = [ln for ln in content.splitlines() if "AUTO-GENERATED BY PACK" not in ln and "DO NOT EDIT DIRECTLY" not in ln and "=====" not in ln]
                rewritten = (
                    f"# Ejected from PackFlux ({k}: {ns}:{aid}) — 100% user-owned raw code\n"
                    + "\n".join(lines).lstrip("\n")
                    + "\n"
                )
                rewritten = rewritten.replace(f"{ns}:{INTERNAL_DIR}/{sub}/", f"{ns}:{eject_dir}/")
                dst_path = src_path.replace(f"/{INTERNAL_DIR}/{sub}/", f"/{eject_dir}/")
                self.fs.write_text(dst_path, rewritten)
                ejected_files.append(dst_path)
                if not entry_file and dst_path.endswith(".mcfunction"):
                    entry_file = dst_path

        # Remove .mcide metadata so PackFlux stops managing this asset
        if k == "item":
            delete_item_meta(self.fs, aid, ns)
        elif k == "block":
            delete_block_meta(self.fs, aid, ns)
        elif k == "entity":
            delete_entity_meta(self.fs, aid, ns)
        elif k == "event":
            delete_listener_meta(self.fs, aid)

        sync_internal_plumbing(self.fs, ns)
        self.reindex()
        return {
            "ejected": True,
            "kind": k,
            "id": aid,
            "files": ejected_files,
            "entry_file": entry_file,
            "status": self.status(),
        }

    def import_zip_bytes(self, zip_bytes: bytes, target: str = "auto", clear_target: bool = False) -> dict:
        res = import_zip_into_fs(self.fs, zip_bytes, target=target, clear_target=clear_target)
        self.reindex()
        res["status"] = self.status()
        return res

    def import_zip_b64(self, zip_b64: str, target: str = "auto", clear_target: bool = False) -> dict:
        return self.import_zip_bytes(base64.b64decode(zip_b64), target=target, clear_target=clear_target)

    def export_zip_bytes(self, kind: str = "datapack") -> Tuple[str, bytes]:
        return export_pack_zip(self.fs, kind=kind)

    def export_zip_b64(self, kind: str = "datapack") -> dict:
        filename, data = export_pack_zip(self.fs, kind=kind)
        return {"filename": filename, "base64": base64.b64encode(data).decode("ascii"), "size": len(data)}
