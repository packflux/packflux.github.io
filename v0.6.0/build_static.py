#!/usr/bin/env python3
"""Build a ready-to-deploy static site bundle (`dist/`) for PackFlux Browser (Pyodide).

Works on GitHub Pages (including subpaths), Cloudflare Pages, Netlify, or any static file host.
Usage:
    python build_static.py [--out dist]
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build_static(out_dir: Path) -> None:
    ui_dir = ROOT / "ui"
    core_dir = ROOT / "core"

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy static UI assets (css/, js/)
    for sub in ("css", "js"):
        shutil.copytree(ui_dir / sub, out_dir / sub)

    # 2. Place shared DOM markup at shell.html and make Pyodide boot page the root index.html
    shutil.copy2(ui_dir / "index.html", out_dir / "shell.html")
    browser_html = (ui_dir / "browser.html").read_text(encoding="utf-8")
    browser_html = browser_html.replace('fetch("index.html")', 'fetch("shell.html")')
    (out_dir / "index.html").write_text(browser_html, encoding="utf-8")

    # 3. Copy pure-Python core modules into py/core/ (fetched relative to index.html)
    py_core_out = out_dir / "py" / "core"
    py_core_out.mkdir(parents=True, exist_ok=True)
    py_count = 0
    for py_file in sorted(core_dir.glob("*.py")):
        shutil.copy2(py_file, py_core_out / py_file.name)
        py_count += 1

    # Add .nojekyll so GitHub Pages serves everything cleanly without Jekyll processing
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    print(f"[PackFlux Static Build] Built {out_dir}")
    print(f"  - Root page: {out_dir / 'index.html'} (Pyodide Browser IDE)")
    print(f"  - Python core: {py_count} modules in {py_core_out}")
    print("  - Deploy: upload the dist/ folder to GitHub Pages, Cloudflare Pages, or Netlify.")
    print(f"  - Local test: python -m http.server 8080 -d \"{out_dir}\"")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build static Pyodide site for PackFlux")
    parser.add_argument("--out", default=str(ROOT / "dist"), help="Output directory (default: ./dist)")
    args = parser.parse_args()
    build_static(Path(args.out).resolve())


if __name__ == "__main__":
    main()
