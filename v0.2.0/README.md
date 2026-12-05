# PackForge v0.2.0

A **`.mcfunction`-first IDE** for building mod-like **Minecraft 1.21.11** Datapacks + Resourcepacks — running completely in **userspace (no admin, zero `pip` packages, zero Node/npm build)** on **Windows, Linux, and Browser (Pyodide)**.

## Quick Start (Windows & Linux)

```bash
packforge                 # via PowerShell command (launches latest version)
python run.py             # direct Python launch
```

Or open a live project / Minecraft world datapack directly:

```bash
python run.py --project ~/projs/my_pack
python run.py --datapack ~/.minecraft/saves/DevWorld/datapacks/my_dp --resourcepack ~/.minecraft/resourcepacks/my_rp
```

## Features
### Milestone 1 — `.mcfunction` IDE & Cross-Pack Engine
- **100% Vanilla 1.21.11 Packs:** Scaffolds `pack_format: 94` (`[94, 0]..[94, 1]`) for Datapacks and `pack_format: 75` (`[75, 0]`) for Resourcepacks.
- **Animated Java–Inspired Structure:** Clean separation between user `.mcfunction` files and `_mcide/` generated plumbing; `.mcide/` IDE metadata stays outside exported vanilla ZIPs.
- **Live Disk + ZIP Import/Export:** Edit real folders live on Windows/Linux, upload existing `.zip` packs, and export clean vanilla `.zip`s.
- **NBTac-Style 1.21.11 Autocomplete, Go-To-Definition (`F12`), & Per-File Undo/Redo:** Commands, `execute` chains, 140+ entities, deep `{...}` SNBT & dot-path NBT autocomplete, 1.21.11 item components (`minecraft:item_model`, `minecraft:custom_data`, `minecraft:consumable.on_consume_effects`, `minecraft:equippable`, etc.), live cross-pack symbols, and live diagnostics.

### Milestone 2 — Event Listener Studio (v0.2.0)
- **22 Built-In 1.21.11 Triggers:** Advancement triggers (`using_item`, `consume_item`, `player_hurt_entity`, `player_killed_entity`, `interacted_with_entity`, `placed_block`, `item_used_on_block`, `inventory_changed`, `changed_dimension`, custom triggers), Scoreboard triggers (`right_click_coas`, `right_click_wfoas`, `player_join`, `player_death`, `sneak_tick`, `player_jump`), and Tick/Timer hooks (`interval_timer`, `player_tick`, `entity_tick`).
- **Filters & Auto-Cooldowns:** Filter by item ID, 1.21+ `custom_data`, equipment slot, entity type/tag, block ID, predicate, and automatic tick cooldowns.
- **Transparent Live Plumbing Preview & One-Click Code Jump:** Inspect the exact `_mcide/` JSON & `.mcfunction` files before saving, and jump straight into your hand-written `.mcfunction` handler (which PackForge never overwrites).

## Running Tests

```bash
python -m unittest discover -s tests -v
```



---made with gemini 4 neon in google antigravity IDE---