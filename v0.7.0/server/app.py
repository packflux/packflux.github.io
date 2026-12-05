"""Local userspace HTTP + JSON API server for PackForge (Windows & Linux, stdlib only)."""

from __future__ import annotations

import json
import mimetypes
import os
import posixpath
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from core.api import PackForgeEngine

ROOT_DIR = Path(__file__).resolve().parent.parent
UI_DIR = ROOT_DIR / "ui"
CORE_DIR = ROOT_DIR / "core"


def _browse_host_dir(path_str: Optional[str] = None) -> dict:
    """List directories on the local machine for the cross-platform folder picker modal."""
    if not path_str or not path_str.strip():
        target = Path.home()
    else:
        target = Path(path_str).expanduser()
        if not target.exists():
            target = target.parent if target.parent.exists() else Path.home()
    target = target.resolve()

    entries = []
    try:
        for child in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            try:
                if child.is_dir() and not child.name.startswith("."):
                    has_dp = (child / "datapack").is_dir() or (child / "data").is_dir()
                    has_rp = (child / "resourcepack").is_dir() or (child / "assets").is_dir()
                    entries.append(
                        {
                            "name": child.name,
                            "path": str(child),
                            "is_pack_like": has_dp or has_rp or (child / "pack.mcmeta").is_file(),
                        }
                    )
            except PermissionError:
                continue
    except PermissionError:
        pass

    parent = str(target.parent) if target.parent != target else None
    return {
        "current": str(target),
        "parent": parent,
        "home": str(Path.home()),
        "entries": entries,
    }


def make_handler(engine: PackForgeEngine):
    class PackForgeHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Keep terminal output quiet unless PACKFORGE_DEBUG=1
            if os.environ.get("PACKFORGE_DEBUG") == "1":
                super().log_message(format, *args)

        def _send_bytes(
            self,
            data: bytes,
            content_type: str = "application/octet-stream",
            status: int = 200,
            extra_headers: Optional[Dict[str, str]] = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8", status=status)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8")) if raw else {}

        def _serve_static(self, base_dir: Path, rel_path: str) -> None:
            norm = posixpath.normpath(rel_path).lstrip("/")
            if norm.startswith("..") or "/../" in norm:
                self._send_json({"error": "Invalid static path"}, status=400)
                return
            target = (base_dir / norm).resolve()
            try:
                target.relative_to(base_dir.resolve())
            except ValueError:
                self._send_json({"error": "Forbidden"}, status=403)
                return
            if not target.is_file():
                self._send_json({"error": f"Not found: {rel_path}"}, status=404)
                return
            mime, _ = mimetypes.guess_type(str(target))
            if target.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif target.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif target.suffix == ".html":
                mime = "text/html; charset=utf-8"
            elif target.suffix == ".py":
                mime = "text/plain; charset=utf-8"
            self._send_bytes(target.read_bytes(), mime or "application/octet-stream")

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            qs = parse_qs(parsed.query)

            try:
                if path == "/api/status":
                    self._send_json(engine.status())
                elif path == "/api/tree":
                    self._send_json(engine.get_tree())
                elif path == "/api/events":
                    self._send_json(engine.list_events())
                elif path == "/api/items":
                    self._send_json(engine.list_items())
                elif path == "/api/entities":
                    self._send_json(engine.list_entities())
                elif path == "/api/models":
                    self._send_json(engine.list_models())
                elif path == "/api/models/preset":
                    pid = qs.get("id", ["blank_cube"])[0]
                    self._send_json(engine.get_model_preset(pid))
                elif path == "/api/blocks":
                    self._send_json(engine.list_blocks())
                elif path == "/api/file":
                    fpath = qs.get("path", [""])[0]
                    self._send_json(engine.read_file(fpath))
                elif path == "/api/diagnose/project":
                    self._send_json(engine.diagnose_project())
                elif path == "/api/export":
                    kind = qs.get("kind", ["datapack"])[0]
                    fname, data = engine.export_zip_bytes(kind=kind)
                    self._send_bytes(
                        data,
                        "application/zip",
                        extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'},
                    )
                elif path == "/api/fs/browse":
                    bdir = qs.get("dir", [None])[0]
                    self._send_json(_browse_host_dir(bdir))
                elif path.startswith("/py/core/"):
                    self._serve_static(CORE_DIR, path[len("/py/core/"):])
                elif path in ("/", ""):
                    self._serve_static(UI_DIR, "index.html")
                else:
                    self._serve_static(UI_DIR, path.lstrip("/"))
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=400)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)

            try:
                body = self._read_json()

                if path == "/api/project/new":
                    res = engine.new_project(
                        name=body.get("name", "My Pack"),
                        namespace=body.get("namespace", "mypack"),
                        description=body.get("description", ""),
                        directory=body.get("directory") or None,
                    )
                    self._send_json(res)
                elif path == "/api/project/open":
                    res = engine.open_project(
                        project_dir=body.get("project_dir") or None,
                        datapack_dir=body.get("datapack_dir") or None,
                        resourcepack_dir=body.get("resourcepack_dir") or None,
                    )
                    self._send_json(res)
                elif path == "/api/project/sync":
                    self._send_json(engine.sync_plumbing())
                elif path == "/api/project/reindex":
                    self._send_json({"index": engine.reindex()})
                elif path == "/api/file/write":
                    res = engine.write_file(
                        path=body["path"],
                        content=body.get("content", ""),
                        is_base64=bool(body.get("is_base64", False)),
                    )
                    self._send_json(res)
                elif path == "/api/file/create":
                    self._send_json(engine.create_file(body["path"], body.get("content", "")))
                elif path == "/api/folder/create":
                    self._send_json(engine.create_folder(body["path"]))
                elif path == "/api/file/rename":
                    self._send_json(engine.rename_path(body["old_path"], body["new_path"]))
                elif path == "/api/file/delete":
                    self._send_json(engine.delete_path(body["path"]))
                elif path == "/api/complete":
                    res = engine.complete(
                        path=body.get("path", ""),
                        text=body.get("text", ""),
                        line=int(body.get("line", 0)),
                        col=int(body.get("col", 0)),
                    )
                    self._send_json(res)
                elif path == "/api/definition":
                    res = engine.definition(
                        path=body.get("path", ""),
                        text=body.get("text", ""),
                        line=int(body.get("line", 0)),
                        col=int(body.get("col", 0)),
                    )
                    self._send_json(res)
                elif path == "/api/diagnose":
                    res = engine.diagnose(body.get("path", ""), body.get("text"))
                    self._send_json(res)
                elif path == "/api/import/zip":
                    res = engine.import_zip_b64(
                        zip_b64=body["base64"],
                        target=body.get("target", "auto"),
                        clear_target=bool(body.get("clear_target", False)),
                    )
                    self._send_json(res)
                elif path == "/api/events/save":
                    self._send_json(engine.save_event(body))
                elif path == "/api/events/delete":
                    self._send_json(engine.delete_event(body["id"]))
                elif path == "/api/events/preview":
                    self._send_json(engine.preview_event(body))
                elif path == "/api/items/save":
                    self._send_json(engine.save_item(body))
                elif path == "/api/items/delete":
                    self._send_json(engine.delete_item(body["id"]))
                elif path == "/api/items/preview":
                    self._send_json(engine.preview_item(body))
                elif path == "/api/items/texture":
                    self._send_json(engine.upload_item_texture(body["name"], body["base64"]))
                elif path == "/api/items/texture/placeholder":
                    self._send_json(engine.generate_placeholder_texture(body["name"], body.get("color", "")))
                elif path == "/api/entities/save":
                    self._send_json(engine.save_entity(body))
                elif path == "/api/entities/delete":
                    self._send_json(engine.delete_entity(body["id"]))
                elif path == "/api/entities/preview":
                    self._send_json(engine.preview_entity(body))
                elif path == "/api/models/save":
                    self._send_json(engine.save_model(body))
                elif path == "/api/models/delete":
                    self._send_json(engine.delete_model(body["id"]))
                elif path == "/api/models/preview":
                    self._send_json(engine.preview_model(body))
                elif path == "/api/models/atlas":
                    self._send_json(engine.regenerate_model_atlas(body.get("id", "custom_rig"), body.get("palette") or {}))
                elif path == "/api/blocks/save":
                    self._send_json(engine.save_block(body))
                elif path == "/api/blocks/delete":
                    self._send_json(engine.delete_block(body["id"]))
                elif path == "/api/blocks/preview":
                    self._send_json(engine.preview_block(body))
                elif path == "/api/blocks/texture":
                    self._send_json(engine.upload_block_texture(body["name"], body["base64"]))
                elif path == "/api/blocks/texture/generate":
                    self._send_json(
                        engine.generate_block_texture(
                            body.get("id", "custom_block"),
                            body.get("pattern", "runes"),
                            body.get("base_color", "#263044"),
                            body.get("accent_color", "#38bdf8"),
                        )
                    )
                elif path == "/api/search":
                    self._send_json(
                        engine.search_project(
                            query=body.get("query", ""),
                            case_sensitive=bool(body.get("case_sensitive", False)),
                            limit=int(body.get("limit", 120)),
                        )
                    )
                elif path == "/api/eject":
                    self._send_json(engine.eject_asset(body.get("kind", ""), body.get("id", "")))
                else:
                    self._send_json({"error": f"Unknown API endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)
            except FileExistsError as exc:
                self._send_json({"error": str(exc)}, status=409)
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=400)

    return PackForgeHandler


def create_server(
    engine: Optional[PackForgeEngine] = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    eng = engine if engine is not None else PackForgeEngine()
    handler = make_handler(eng)
    try:
        return ThreadingHTTPServer((host, port), handler)
    except OSError:
        # Fallback to an OS-assigned free port in userspace
        return ThreadingHTTPServer((host, 0), handler)
