#!/usr/bin/env python3
"""PackForge v0.3.0 — Userspace Desktop Launcher (Windows & Linux, zero admin/pip required)."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

# Ensure repo root is importable regardless of working directory
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api import PackForgeEngine
from core.project import open_workspace_fs
from server.app import create_server


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="packforge",
        description="PackForge — Minecraft 1.21.11 Datapack & Resourcepack IDE",
    )
    parser.add_argument("--project", help="Open an existing PackForge project folder (or raw pack folder)")
    parser.add_argument("--datapack", help="Mount a live datapack folder directly")
    parser.add_argument("--resourcepack", help="Mount a live resourcepack folder directly")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open a browser tab")
    args = parser.parse_args()

    if args.project or args.datapack or args.resourcepack:
        fs, meta = open_workspace_fs(
            project_dir=args.project,
            datapack_dir=args.datapack,
            resourcepack_dir=args.resourcepack,
        )
        engine = PackForgeEngine(fs=fs, meta=meta)
    else:
        engine = PackForgeEngine()

    httpd = create_server(engine=engine, host=args.host, port=args.port)
    actual_host, actual_port = httpd.server_address[:2]
    url = f"http://{actual_host}:{actual_port}/"
    print(f"[PackForge v0.3.0] Running at {url}")
    print(f"[PackForge v0.3.0] Workspace: {engine.fs.describe()}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[PackForge] Shutting down.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
