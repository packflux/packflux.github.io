# PackForge v0.1.0

A **`.mcfunction`-first IDE** for building mod-like **Minecraft 1.21.11** Datapacks + Resourcepacks — running completely in **userspace (no admin, zero `pip` packages, zero Node/npm build)** on **Windows, Linux, and Browser (Pyodide)**.

## Quick Start (Windows & Linux)

```bash
python run.py
```

Or open a live project / Minecraft world datapack directly:

```bash
python run.py --project ~/projs/my_pack
python run.py --datapack ~/.minecraft/saves/DevWorld/datapacks/my_dp --resourcepack ~/.minecraft/resourcepacks/my_rp
```

## Milestone 1 Features (v0.1.0)
- **100% Vanilla 1.21.11 Packs:** Scaffolds `pack_format: 94` (`[94, 0]..[94, 1]`) for Datapacks and `pack_format: 75` (`[75, 0]`) for Resourcepacks.
- **Animated Java–Inspired Structure:** Clean separation between user `.mcfunction` files and `_mcide/` generated plumbing; `.mcide/` IDE metadata stays outside exported vanilla ZIPs.
- **Live Disk + ZIP Import/Export:** Edit real folders live on Windows/Linux, upload existing `.zip` packs (auto-detects datapack, resourcepack, or combined bundles), and export clean vanilla `.zip`s.
- **1.21.11 Cross-Pack Autocomplete & Go-To-Definition (`F12`):** Commands, `execute` chains, selectors, 1.21.11 item components (`minecraft:item_model`, `minecraft:equippable`, `minecraft:attribute_modifiers`, `minecraft:swing_animation`, etc.), plus live project functions, tags, predicates, scoreboards, storages, sounds, and resourcepack `item_model`s.
- **Live Linter:** Catches leading `/`, macro `$` errors, unbalanced brackets/quotes, broken function/predicate/item_model references, invalid JSON, and legacy pre-1.21 plural folder names (`functions/` → `function/`).

## Running Tests

```bash
python -m unittest discover -s tests -v
```



---made with gemini 4 neon in google antigravity IDE---