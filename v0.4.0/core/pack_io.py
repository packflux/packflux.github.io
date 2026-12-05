"""ZIP import and clean vanilla export for Minecraft 1.21.11 Datapacks and Resourcepacks."""

from __future__ import annotations

import io
import zipfile
from typing import Dict, List, Tuple

from .vfs import BaseFS, norm_rel


def _strip_single_root(names: List[str]) -> str:
    """If every entry in a ZIP shares a single top-level wrapper folder, return that prefix."""
    clean = [n.strip("/") for n in names if n and not n.startswith("__MACOSX/")]
    if not clean:
        return ""
    first_parts = {p.split("/", 1)[0] for p in clean}
    if len(first_parts) == 1:
        only = next(iter(first_parts))
        # Only strip if it's a wrapper around pack.mcmeta / data / assets / datapack / resourcepack
        children = [p.split("/", 1)[1] for p in clean if "/" in p]
        if any(
            c == "pack.mcmeta"
            or c.startswith("data/")
            or c.startswith("assets/")
            or c.startswith("datapack/")
            or c.startswith("resourcepack/")
            for c in children
        ):
            return only + "/"
    return ""


def detect_zip_kind(zip_bytes: bytes) -> str:
    """Detect whether a ZIP contains a 'datapack', 'resourcepack', 'both', or 'unknown'."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        raw_names = [i.filename.replace("\\", "/") for i in zf.infolist() if not i.is_dir()]
    prefix = _strip_single_root(raw_names)
    rel_names = [
        n[len(prefix):] if prefix and n.startswith(prefix) else n
        for n in raw_names
        if not n.startswith("__MACOSX/")
    ]
    has_dp_dir = any(n.startswith("datapack/") for n in rel_names)
    has_rp_dir = any(n.startswith("resourcepack/") for n in rel_names)
    if has_dp_dir or has_rp_dir:
        return "both"
    has_data = any(n.startswith("data/") for n in rel_names)
    has_assets = any(n.startswith("assets/") for n in rel_names)
    if has_data and has_assets:
        return "both_merged"
    if has_data:
        return "datapack"
    if has_assets:
        return "resourcepack"
    return "unknown"


def import_zip_into_fs(
    fs: BaseFS,
    zip_bytes: bytes,
    target: str = "auto",
    clear_target: bool = False,
) -> Dict[str, object]:
    """Import a datapack, resourcepack, or combined ZIP into the active workspace FS.

    Args:
        fs: Target workspace BaseFS.
        zip_bytes: Raw bytes of the uploaded .zip file.
        target: 'auto', 'datapack', 'resourcepack', or 'both'.
        clear_target: If True, removes existing files in the target pack first.
    """
    detected = detect_zip_kind(zip_bytes)
    effective = detected if target == "auto" else target
    if effective == "unknown":
        effective = "datapack"

    imported_files: List[str] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        infos = [
            i for i in zf.infolist()
            if not i.is_dir() and not i.filename.replace("\\", "/").startswith("__MACOSX/")
        ]
        raw_names = [i.filename.replace("\\", "/") for i in infos]
        prefix = _strip_single_root(raw_names)

        if clear_target:
            if effective in ("datapack", "both", "both_merged") and fs.exists("datapack"):
                for f in fs.list_files("datapack"):
                    fs.delete(f)
            if effective in ("resourcepack", "both", "both_merged") and fs.exists("resourcepack"):
                for f in fs.list_files("resourcepack"):
                    fs.delete(f)

        for info in infos:
            raw = info.filename.replace("\\", "/")
            rel = raw[len(prefix):] if prefix and raw.startswith(prefix) else raw
            rel = norm_rel(rel)
            if not rel:
                continue
            data = zf.read(info)

            if effective == "both":
                if rel.startswith(("datapack/", "resourcepack/", ".mcide/")):
                    dest = rel
                else:
                    continue
            elif effective == "both_merged":
                if rel.startswith("data/"):
                    dest = f"datapack/{rel}"
                elif rel.startswith("assets/"):
                    dest = f"resourcepack/{rel}"
                elif rel == "pack.mcmeta":
                    fs.write_bytes("datapack/pack.mcmeta", data)
                    fs.write_bytes("resourcepack/pack.mcmeta", data)
                    imported_files.extend(["datapack/pack.mcmeta", "resourcepack/pack.mcmeta"])
                    continue
                else:
                    dest = f"datapack/{rel}"
            elif effective == "resourcepack":
                dest = f"resourcepack/{rel}"
            else:
                dest = f"datapack/{rel}"

            fs.write_bytes(dest, data)
            imported_files.append(dest)

    return {
        "detected": detected,
        "target": effective,
        "count": len(imported_files),
        "files": imported_files[:50],
    }


def export_pack_zip(fs: BaseFS, kind: str = "datapack") -> Tuple[str, bytes]:
    """Export clean vanilla ZIP bytes. Never includes .mcide/ metadata in vanilla packs.

    Args:
        kind: 'datapack', 'resourcepack', or 'bundle' (contains datapack/ + resourcepack/).
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if kind == "datapack":
            for path in fs.list_files("datapack"):
                arcname = path[len("datapack/"):]
                zf.writestr(arcname, fs.read_bytes(path))
            filename = "datapack.zip"
        elif kind == "resourcepack":
            for path in fs.list_files("resourcepack"):
                arcname = path[len("resourcepack/"):]
                zf.writestr(arcname, fs.read_bytes(path))
            filename = "resourcepack.zip"
        elif kind == "bundle":
            for pack in ("datapack", "resourcepack"):
                for path in fs.list_files(pack):
                    zf.writestr(path, fs.read_bytes(path))
            filename = "packforge_bundle.zip"
        else:
            raise ValueError(f"Unknown export kind: {kind!r}")

    return filename, buf.getvalue()
