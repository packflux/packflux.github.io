# PackForge v0.4.0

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
- **NBTac-Style 1.21.11 Autocomplete, Go-To-Definition (`F12`), & Per-File Undo/Redo:** Commands, `execute` chains, 140+ entities, deep `{...}` SNBT & dot-path NBT autocomplete, 1.21.11 item components, live cross-pack symbols, and live diagnostics.

### Milestone 2 — Event Listener Studio (v0.2.0)
- **22 Built-In 1.21.11 Triggers:** Advancement triggers, scoreboard right-clicks/join/death/sneak/jump, and tick/interval timers with item/entity/block/predicate filters, auto-cooldowns, and live `_mcide/` plumbing preview.

### Milestone 3 — Custom Item Studio (v0.3.0)
- **Texture Upload / Picker + 16×16 Placeholder Generator:** Auto-wires Resourcepack `textures/item/`, `models/item/`, and 1.21.11 `items/<id>.json` (`item_model`).
- **1.21.11 Item Components & Attributes:** Name/color/bold, lore, rarity, stack size/durability (auto-clamped to valid 1.21 rules), unbreakable, glint, glider, use cooldown, 1.21.11 swing animation & attack range, consumable & food.
- **Attribute Modifiers & Equippable/Slot Menus:** Dynamic attribute modifier rows (all 28 1.21.11 attributes, operation, slot) + full `minecraft:equippable` slot/sound/asset/overlay menu.
- **Per-Item Event Listeners & Generated Helpers:** Generates `_mcide/items/give_<id>.mcfunction`, `_mcide/items/<id>.json` (`set_components` loot table), `_mcide/items/holding_<id>.json` predicate, and wires per-item event listeners straight to your `.mcfunction` handlers.

### Milestone 4 — Custom Entity Studio (v0.4.0)
- **Mob & Display+Interaction Rig Modes:** Build custom boss mobs (1.21.11 attributes with auto-synced `Health`, 1.21.5+ `equipment`/`drop_chances` supporting PackForge Custom Items, optional `item_display` passenger model) OR Display+Interaction rigs (`item_display`/`block_display`/`text_display` + `minecraft:interaction` hitbox).
- **Spawn Eggs & Lifecycle Hooks:** Generates `summon_<id>`, `kill_<id>`, `give_spawn_<id>`, `is_<id>` predicate, and wires `on_spawn`, `on_tick`, `on_interact`, `on_hurt`, and `on_death` straight into your `.mcfunction` handlers.

## Running Tests

```bash
python -m unittest discover -s tests -v
```



---made with gemini 4 neon in google antigravity IDE---