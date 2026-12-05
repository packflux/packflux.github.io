"""Minecraft 1.21.11 SNBT / NBT Tag Schemas for NBTac-style autocomplete.

Covers:
- Base Entity, Living Entity, Display Entities (item_display, block_display, text_display),
  Interaction, Marker, Armor Stand, Area Effect Cloud, Item, TNT, Falling Block, Projectiles,
  Player, Villager, and common mobs.
- 1.21.11 Item Components compound interiors (equippable, consumable, food, attribute_modifiers,
  tool, weapon, blocks_attacks, use_cooldown, tooltip_display, swing_animation, attack_range, etc.).
- Block Entities (chest, sign, command_block, spawner, etc.).
- 1.21.5+ Text Components (tellraw / title / text_display / custom_name).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# Tag entry format: (key, type_hint, default_insert_value, description, nested_schema_or_enum)
# nested_schema_or_enum:
#   - None: scalar
#   - "schema:<name>": nested compound schema
#   - "list:<name>": list of compounds of schema <name>
#   - "enum:<name>": value enum list
#   - "special:<name>": dynamic lookup (item_models, items, attributes, tags, entities, sounds)
TagSpec = Tuple[str, str, str, str, Optional[str]]

NBT_ENUMS: Dict[str, List[str]] = {
    "bool_b": ["1b", "0b"],
    "bool_json": ["true", "false"],
    "billboard": ['"fixed"', '"vertical"', '"horizontal"', '"center"'],
    "item_display_transform": [
        '"none"',
        '"thirdperson_lefthand"',
        '"thirdperson_righthand"',
        '"firstperson_lefthand"',
        '"firstperson_righthand"',
        '"head"',
        '"gui"',
        '"ground"',
        '"fixed"',
    ],
    "text_alignment": ['"center"', '"left"', '"right"'],
    "equip_slot": ['"head"', '"chest"', '"legs"', '"feet"', '"body"', '"mainhand"', '"offhand"', '"saddle"'],
    "attr_slot": ['"any"', '"mainhand"', '"offhand"', '"hand"', '"head"', '"chest"', '"legs"', '"feet"', '"armor"', '"body"', '"saddle"'],
    "attr_operation": ['"add_value"', '"add_multiplied_base"', '"add_multiplied_total"'],
    "consume_animation": [
        '"none"', '"eat"', '"drink"', '"block"', '"bow"', '"spear"',
        '"crossbow"', '"spyglass"', '"toot_horn"', '"brush"', '"bundle"',
    ],
    "swing_type": ['"none"', '"whack"', '"stab"'],
    "rarity": ['"common"', '"uncommon"', '"rare"', '"epic"'],
    "text_color": [
        '"white"', '"gold"', '"yellow"', '"green"', '"dark_green"', '"aqua"', '"dark_aqua"',
        '"blue"', '"dark_blue"', '"light_purple"', '"dark_purple"', '"red"', '"dark_red"',
        '"gray"', '"dark_gray"', '"black"',
    ],
    "click_action": [
        '"run_command"', '"suggest_command"', '"open_url"', '"show_dialog"',
        '"copy_to_clipboard"', '"change_page"', '"custom"',
    ],
    "consume_effect_type": [
        '"minecraft:apply_effects"',
        '"minecraft:remove_effects"',
        '"minecraft:clear_all_effects"',
        '"minecraft:teleport_randomly"',
        '"minecraft:play_sound"',
    ],
    "firework_shape": [
        '"small_ball"', '"large_ball"', '"star"', '"creeper"', '"burst"',
    ],
    "hover_action": ['"show_text"', '"show_item"', '"show_entity"'],
}

# Reusable sub-schemas
SCHEMAS: Dict[str, List[TagSpec]] = {
    "entity": [
        ("Tags", "list[str]", '[""]', "Scoreboard tags on this entity", "special:tags"),
        ("CustomName", "text", '{"text":""}', "Custom display name text component", "schema:text_component"),
        ("CustomNameVisible", "byte", "1b", "Always show custom name plate", "enum:bool_b"),
        ("NoGravity", "byte", "1b", "Disable gravity on this entity", "enum:bool_b"),
        ("Silent", "byte", "1b", "Silence all entity sounds", "enum:bool_b"),
        ("Invulnerable", "byte", "1b", "Immune to all non-creative/void damage", "enum:bool_b"),
        ("Glowing", "byte", "1b", "Apply glowing outline", "enum:bool_b"),
        ("Motion", "list[double]", "[0.0d,0.0d,0.0d]", "Velocity vector [vx, vy, vz]", None),
        ("Rotation", "list[float]", "[0.0f,0.0f]", "Yaw and pitch [yaw, pitch]", None),
        ("Pos", "list[double]", "[0.0d,0.0d,0.0d]", "World coordinates [x, y, z]", None),
        ("Passengers", "list[entity]", '[{id:"minecraft:marker"}]', "Entities riding this entity", "list:entity_passenger"),
        ("Fire", "short", "0s", "Remaining fire ticks", None),
        ("Air", "short", "300s", "Remaining air ticks", None),
        ("HasVisualFire", "byte", "1b", "Render fire flames visually even if not burning", "enum:bool_b"),
        ("TicksFrozen", "int", "0", "Powder snow freeze ticks", None),
        ("OnGround", "byte", "1b", "Whether entity is touching ground", "enum:bool_b"),
        ("UUID", "int_array", "[I;0,0,0,0]", "Entity UUID int array", None),
    ],
    "entity_passenger": [
        ("id", "resource", '"minecraft:item_display"', "Passenger entity type ID", "special:entities"),
    ],
    "living_entity": [
        ("Health", "float", "20.0f", "Current health points", None),
        ("AbsorptionAmount", "float", "0.0f", "Extra golden absorption hearts", None),
        ("NoAI", "byte", "1b", "Disable mob AI and movement", "enum:bool_b"),
        ("PersistenceRequired", "byte", "1b", "Prevent natural despawning", "enum:bool_b"),
        ("CanPickUpLoot", "byte", "0b", "Allow picking up dropped gear", "enum:bool_b"),
        ("LeftHanded", "byte", "0b", "Use left hand as main hand", "enum:bool_b"),
        ("equipment", "compound", '{mainhand:{id:"minecraft:iron_sword",count:1}}', "1.21.5+ equipment slots map", "schema:equipment"),
        ("drop_chances", "compound", "{mainhand:0.0f}", "1.21.5+ per-slot drop chances (0.0f..1.0f)", None),
        ("attributes", "list[compound]", '[{id:"minecraft:max_health",base:40.0d}]', "1.21+ entity base attributes & modifiers", "list:entity_attribute"),
        ("active_effects", "list[compound]", '[{id:"minecraft:speed",amplifier:0b,duration:200}]', "Active status effects", "list:status_effect"),
        ("DeathLootTable", "resource", '"minecraft:empty"', "Custom loot table on death", None),
        ("Team", "string", '""', "Scoreboard team name", None),
        ("HurtTime", "short", "0s", "Red hurt flash ticks", None),
        ("FallFlying", "byte", "0b", "Whether gliding with elytra", "enum:bool_b"),
    ],
    "equipment": [
        ("mainhand", "item_stack", '{id:"minecraft:diamond_sword",count:1}', "Main hand item stack", "schema:item_stack"),
        ("offhand", "item_stack", '{id:"minecraft:shield",count:1}', "Offhand item stack", "schema:item_stack"),
        ("head", "item_stack", '{id:"minecraft:iron_helmet",count:1}', "Head slot item stack", "schema:item_stack"),
        ("chest", "item_stack", '{id:"minecraft:iron_chestplate",count:1}', "Chest slot item stack", "schema:item_stack"),
        ("legs", "item_stack", '{id:"minecraft:iron_leggings",count:1}', "Legs slot item stack", "schema:item_stack"),
        ("feet", "item_stack", '{id:"minecraft:iron_boots",count:1}', "Feet slot item stack", "schema:item_stack"),
        ("body", "item_stack", '{id:"minecraft:wolf_armor",count:1}', "Body slot item stack (horse/wolf/etc.)", "schema:item_stack"),
        ("saddle", "item_stack", '{id:"minecraft:saddle",count:1}', "Saddle slot item stack", "schema:item_stack"),
    ],
    "entity_attribute": [
        ("id", "resource", '"minecraft:max_health"', "1.21.11 attribute ID", "special:attributes"),
        ("base", "double", "20.0d", "Base numeric value", None),
        ("modifiers", "list[compound]", '[{id:"mypack:mod",amount:2.0d,operation:"add_value"}]', "Active attribute modifiers", "list:attr_modifier"),
    ],
    "status_effect": [
        ("id", "resource", '"minecraft:speed"', "1.21.11 status effect ID", "special:effects"),
        ("amplifier", "byte", "0b", "Effect level minus 1 (0b = Level I)", None),
        ("duration", "int", "200", "Duration in ticks (-1 for infinite)", None),
        ("ambient", "bool", "false", "Translucent beacon-style particles", "enum:bool_json"),
        ("show_particles", "bool", "true", "Show effect particles", "enum:bool_json"),
        ("show_icon", "bool", "true", "Show HUD icon", "enum:bool_json"),
    ],
    "item_stack": [
        ("id", "resource", '"minecraft:carrot_on_a_stick"', "Vanilla item ID", "special:items"),
        ("count", "int", "1", "Stack count (1..99)", None),
        ("components", "compound", '{"minecraft:item_model":""}', "1.21.11 item data components map", "schema:item_components"),
    ],
    "display": [
        ("transformation", "compound", "{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[1f,1f,1f]}", "Affine 3D transform (scale, translation, rotations)", "schema:transformation"),
        ("interpolation_duration", "int", "4", "Ticks to smoothly interpolate transform changes", None),
        ("start_interpolation", "int", "0", "Delay in ticks before interpolation starts (set to 0 to trigger)", None),
        ("teleport_duration", "int", "2", "1.20.2+ smooth position/rotation lerp ticks (0..59)", None),
        ("billboard", "string", '"fixed"', "Facing mode: fixed | vertical | horizontal | center", "enum:billboard"),
        ("view_range", "float", "1.0f", "Render distance multiplier", None),
        ("shadow_radius", "float", "0.0f", "Ground shadow radius", None),
        ("shadow_strength", "float", "1.0f", "Ground shadow opacity (0..1)", None),
        ("width", "float", "0.0f", "Culling bounding box width", None),
        ("height", "float", "0.0f", "Culling bounding box height", None),
        ("glow_color_override", "int", "-1", "Custom RGB glow color (-1 = team color)", None),
        ("brightness", "compound", "{block:15,sky:15}", "Override light levels (0..15)", "schema:brightness"),
    ],
    "transformation": [
        ("translation", "list[float]", "[0.0f,0.0f,0.0f]", "Position offset [x, y, z]", None),
        ("scale", "list[float]", "[1.0f,1.0f,1.0f]", "Scale vector [sx, sy, sz]", None),
        ("left_rotation", "list[float]", "[0.0f,0.0f,0.0f,1.0f]", "Quaternion [x, y, z, w] or {angle:0f,axis:[0f,1f,0f]}", None),
        ("right_rotation", "list[float]", "[0.0f,0.0f,0.0f,1.0f]", "Quaternion [x, y, z, w]", None),
    ],
    "brightness": [
        ("block", "int", "15", "Block light override (0..15)", None),
        ("sky", "int", "15", "Sky light override (0..15)", None),
    ],
    "item_display": [
        ("item", "item_stack", '{id:"minecraft:stick",count:1}', "Item stack rendered by this item_display", "schema:item_stack"),
        ("item_display", "string", '"fixed"', "Display transform slot (fixed, head, gui, ground, etc.)", "enum:item_display_transform"),
    ],
    "block_display": [
        ("block_state", "compound", '{Name:"minecraft:stone"}', "Block state to render", "schema:block_state"),
    ],
    "block_state": [
        ("Name", "resource", '"minecraft:stone"', "Block ID", None),
        ("Properties", "compound", "{}", "Blockstate key-value string map", None),
    ],
    "text_display": [
        ("text", "text", '{"text":"Hello"}', "Text component to display", "schema:text_component"),
        ("line_width", "int", "200", "Max line width in pixels before wrapping", None),
        ("background", "int", "1073741824", "ARGB background color integer", None),
        ("text_opacity", "byte", "-1b", "Opacity byte (-1b = opaque)", None),
        ("shadow", "byte", "1b", "Render drop shadow on text", "enum:bool_b"),
        ("see_through", "byte", "0b", "Render through walls", "enum:bool_b"),
        ("default_background", "byte", "0b", "Use default chat background", "enum:bool_b"),
        ("alignment", "string", '"center"', "Horizontal alignment: center | left | right", "enum:text_alignment"),
    ],
    "interaction": [
        ("width", "float", "1.0f", "Hitbox width in blocks", None),
        ("height", "float", "1.0f", "Hitbox height in blocks", None),
        ("response", "byte", "1b", "Play hand swing animation when right-clicked", "enum:bool_b"),
        ("attack", "compound", "{}", "Last left-click attack record (player, timestamp)", None),
        ("interaction", "compound", "{}", "Last right-click interaction record (player, timestamp)", None),
    ],
    "marker": [
        ("data", "compound", "{}", "Arbitrary custom NBT storage compound on marker", None),
    ],
    "armor_stand": [
        ("Invisible", "byte", "1b", "Hide armor stand body", "enum:bool_b"),
        ("NoBasePlate", "byte", "1b", "Hide stone base plate", "enum:bool_b"),
        ("ShowArms", "byte", "1b", "Show arms", "enum:bool_b"),
        ("Small", "byte", "1b", "Small baby-sized armor stand", "enum:bool_b"),
        ("Marker", "byte", "1b", "Zero-size hitbox, non-interactable", "enum:bool_b"),
        ("DisabledSlots", "int", "4144959", "Bitmask disabling player equipment swaps", None),
        ("Pose", "compound", "{Head:[0f,0f,0f]}", "Limb rotations (Head, Body, LeftArm, RightArm, LeftLeg, RightLeg)", "schema:pose"),
    ],
    "pose": [
        ("Head", "list[float]", "[0f,0f,0f]", "Head rotation [x, y, z]", None),
        ("Body", "list[float]", "[0f,0f,0f]", "Body rotation [x, y, z]", None),
        ("LeftArm", "list[float]", "[0f,0f,0f]", "Left arm rotation [x, y, z]", None),
        ("RightArm", "list[float]", "[0f,0f,0f]", "Right arm rotation [x, y, z]", None),
        ("LeftLeg", "list[float]", "[0f,0f,0f]", "Left leg rotation [x, y, z]", None),
        ("RightLeg", "list[float]", "[0f,0f,0f]", "Right leg rotation [x, y, z]", None),
    ],
    "area_effect_cloud": [
        ("Duration", "int", "100", "Lifetime in ticks", None),
        ("Age", "int", "0", "Current age in ticks", None),
        ("Radius", "float", "3.0f", "Cloud radius in blocks", None),
        ("RadiusPerTick", "float", "-0.005f", "Radius change each tick", None),
        ("WaitTime", "int", "20", "Delay ticks before applying effects", None),
        ("ReapplicationDelay", "int", "20", "Ticks between effect reapplications", None),
        ("custom_particle", "compound", '{type:"minecraft:flame"}', "Particle rendered by cloud", None),
        ("potion_contents", "compound", "{custom_color:16711680}", "Potion color & custom_effects", None),
    ],
    "item_entity": [
        ("Item", "item_stack", '{id:"minecraft:diamond",count:1}', "Dropped item stack", "schema:item_stack"),
        ("Age", "short", "0s", "Age in ticks (6000s = despawn, -32768s = never)", None),
        ("PickupDelay", "short", "0s", "Ticks before pickup allowed (32767s = unpickable)", None),
        ("Health", "short", "5s", "Item entity health", None),
        ("Owner", "int_array", "[I;0,0,0,0]", "Only this UUID can pick up", None),
    ],
    "tnt": [
        ("fuse", "short", "80s", "Ticks until detonation", None),
        ("explosion_power", "float", "4.0f", "1.21+ explosion radius power", None),
        ("block_state", "compound", '{Name:"minecraft:tnt"}', "Visual block state", "schema:block_state"),
    ],
    "falling_block": [
        ("BlockState", "compound", '{Name:"minecraft:sand"}', "Falling block state", "schema:block_state"),
        ("Time", "int", "1", "Ticks alive (0 causes immediate despawn if no block below)", None),
        ("DropItem", "byte", "0b", "Drop item if unable to place", "enum:bool_b"),
        ("CancelDrop", "byte", "1b", "Never place block or drop item on landing", "enum:bool_b"),
        ("HurtEntities", "byte", "1b", "Deal anvil-style fall damage", "enum:bool_b"),
        ("FallHurtAmount", "float", "2.0f", "Damage per block fallen", None),
        ("FallHurtMax", "int", "40", "Max fall damage", None),
    ],
    "player": [
        ("SelectedItem", "item_stack", '{id:"minecraft:stick"}', "Item currently held in mainhand", "schema:item_stack"),
        ("SelectedItemSlot", "int", "0", "Active hotbar slot (0..8)", None),
        ("Inventory", "list[item_stack]", "[]", "Player inventory slots", "list:item_stack"),
        ("EnderItems", "list[item_stack]", "[]", "Ender chest contents", "list:item_stack"),
        ("playerGameType", "int", "0", "0=survival, 1=creative, 2=adventure, 3=spectator", None),
        ("XpLevel", "int", "0", "Experience level", None),
        ("foodLevel", "int", "20", "Hunger level (0..20)", None),
    ],
    "creeper": [
        ("powered", "byte", "1b", "Charged creeper", "enum:bool_b"),
        ("Fuse", "short", "30s", "Fuse time in ticks", None),
        ("ExplosionRadius", "byte", "3b", "Explosion blast radius", None),
        ("ignited", "byte", "1b", "Force immediate ignition", "enum:bool_b"),
    ],
    "zombie": [
        ("IsBaby", "byte", "1b", "Baby zombie variant", "enum:bool_b"),
        ("CanBreakDoors", "byte", "1b", "Can break wooden doors", "enum:bool_b"),
    ],
    "villager": [
        ("VillagerData", "compound", '{level:1,profession:"minecraft:librarian",type:"minecraft:plains"}', "Biome, profession, and level", None),
        ("Offers", "compound", "{Recipes:[]}", "Trade offers compound", None),
        ("Xp", "int", "0", "Villager trade XP", None),
    ],
    "projectile": [
        ("Owner", "int_array", "[I;0,0,0,0]", "UUID of entity that fired this projectile", None),
        ("HasBeenShot", "byte", "1b", "Whether initial shot event occurred", "enum:bool_b"),
        ("LeftOwner", "byte", "1b", "Whether projectile has cleared shooter hitbox", "enum:bool_b"),
    ],
    "arrow": [
        ("damage", "double", "2.0d", "Base arrow damage", None),
        ("crit", "byte", "1b", "Critical arrow with particle trail", "enum:bool_b"),
        ("pickup", "byte", "0b", "0=disallowed, 1=allowed, 2=creative_only", None),
        ("inGround", "byte", "0b", "Whether stuck in a block", "enum:bool_b"),
        ("life", "short", "0s", "Ticks in ground before despawn (1200)", None),
        ("PierceLevel", "byte", "0b", "Piercing count", None),
        ("item", "item_stack", '{id:"minecraft:arrow",count:1}', "1.20.5+ picked-up arrow item stack", "schema:item_stack"),
        ("weapon", "item_stack", '{id:"minecraft:bow",count:1}', "Weapon that fired this arrow", "schema:item_stack"),
    ],
    "fireball": [
        ("ExplosionPower", "byte", "1b", "Explosion radius power", None),
        ("Item", "item_stack", '{id:"minecraft:fire_charge",count:1}', "Rendered item stack", "schema:item_stack"),
        ("acceleration_power", "double", "0.1d", "1.21+ acceleration magnitude", None),
    ],
    "firework_rocket": [
        ("Life", "int", "0", "Ticks flown so far", None),
        ("LifeTime", "int", "20", "Ticks until detonation", None),
        ("ShotAtAngle", "byte", "1b", "Fly along Motion vector (crossbow style)", "enum:bool_b"),
        ("FireworksItem", "item_stack", '{id:"minecraft:firework_rocket",count:1}', "Firework rocket item & explosion components", "schema:item_stack"),
    ],
    "slime": [
        ("Size", "int", "1", "Slime/Magma Cube size (0 = tiny, 1 = small, 3 = large)", None),
    ],
    "tameable": [
        ("Owner", "int_array", "[I;0,0,0,0]", "Owner player UUID", None),
        ("Sitting", "byte", "0b", "Whether currently sitting", "enum:bool_b"),
        ("CollarColor", "byte", "14b", "Collar dye color (0..15)", None),
    ],
    "item_frame": [
        ("Item", "item_stack", '{id:"minecraft:diamond",count:1}', "Displayed item stack", "schema:item_stack"),
        ("ItemRotation", "byte", "0b", "Rotation steps (0..7)", None),
        ("Facing", "byte", "0b", "0=down, 1=up, 2=north, 3=south, 4=west, 5=east", None),
        ("Invisible", "byte", "1b", "Invisible item frame", "enum:bool_b"),
        ("Fixed", "byte", "1b", "Prevent breaking or rotating item", "enum:bool_b"),
    ],
    "end_crystal": [
        ("ShowBottom", "byte", "0b", "Show bedrock base plate", "enum:bool_b"),
        ("beam_target", "int_array", "[I;0,64,0]", "Target block coordinates for ender beam", None),
    ],
    "mannequin": [
        ("profile", "compound", '{name:"Notch"}', "1.21.9+ player skin profile for mannequin", None),
        ("immovable", "byte", "1b", "Prevent pushing/movement", "enum:bool_b"),
        ("hide_description", "byte", "0b", "Hide nameplate description line", "enum:bool_b"),
        ("description", "text", '{"text":"NPC"}', "Nameplate subtitle text component", "schema:text_component"),
        ("pose", "string", '"standing"', "Mannequin pose (standing, crouching, swimming, fall_flying, sleeping)", None),
        ("main_hand", "string", '"right"', "Main hand side (left | right)", None),
    ],
    "block_entity": [
        ("CustomName", "text", '{"text":"Chest"}', "Container title", "schema:text_component"),
        ("Items", "list[item_stack]", "[]", "Container inventory items", "list:item_stack"),
        ("lock", "compound", '{items:"minecraft:tripwire_hook"}', "1.21.2+ item predicate lock", None),
        ("Command", "string", '""', "Command block command", None),
        ("auto", "byte", "1b", "Always Active command block", "enum:bool_b"),
        ("powered", "byte", "0b", "Redstone powered state", "enum:bool_b"),
        ("front_text", "compound", '{messages:[""]}', "Sign front text compound", None),
        ("back_text", "compound", '{messages:[""]}', "Sign back text compound", None),
        ("SpawnData", "compound", '{entity:{id:"minecraft:zombie"}}', "Spawner entity data", None),
        ("Delay", "short", "20s", "Spawner delay ticks", None),
    ],
    # 1.21.11 Component compound schemas
    "comp_equippable": [
        ("slot", "string", '"head"', "Equipment slot (head, chest, legs, feet, body, mainhand, offhand, saddle)", "enum:equip_slot"),
        ("equip_sound", "resource", '"minecraft:item.armor.equip_generic"', "Sound played on equip", "special:sounds"),
        ("asset_id", "resource", '"mypack:custom_armor"', "1.21.2+ equipment model asset_id", None),
        ("camera_overlay", "resource", '"mypack:misc/visor"', "First-person overlay texture when worn on head", None),
        ("allowed_entities", "resource|list", '"minecraft:player"', "Entity types allowed to equip", "special:entities"),
        ("dispensable", "bool", "true", "Can be equipped by dispenser", "enum:bool_json"),
        ("swappable", "bool", "true", "Right-click hotbar swap into slot", "enum:bool_json"),
        ("damage_on_hurt", "bool", "true", "Lose durability when wearer takes damage", "enum:bool_json"),
        ("equip_on_interact", "bool", "false", "1.21.5+ right-click mob to equip on it", "enum:bool_json"),
    ],
    "comp_consumable": [
        ("consume_seconds", "float", "1.6", "Time in seconds to finish consuming", None),
        ("animation", "string", '"eat"', "Consume animation (eat, drink, bow, block, spyglass, toot_horn, brush, spear, none)", "enum:consume_animation"),
        ("sound", "resource", '"minecraft:entity.generic.eat"', "Consume sound event", "special:sounds"),
        ("has_consume_particles", "bool", "true", "Spawn eating particles", "enum:bool_json"),
        ("on_consume_effects", "list[compound]", '[{type:"minecraft:apply_effects",effects:[]}]', "1.21.2+ effects triggered on consume", "list:consume_effect"),
    ],
    "consume_effect": [
        ("type", "resource", '"minecraft:apply_effects"', "Consume effect type (apply_effects | remove_effects | clear_all_effects | teleport_randomly | play_sound)", "enum:consume_effect_type"),
        ("effects", "list[effect]|resource", '[{id:"minecraft:speed",amplifier:0b,duration:200}]', "[apply_effects] list of status effect compounds, or [remove_effects] effect ID/list", "list:status_effect"),
        ("probability", "float", "1.0", "[apply_effects] Chance 0.0..1.0 to apply effects", None),
        ("diameter", "float", "16.0", "[teleport_randomly] Max random teleport diameter (blocks)", None),
        ("sound", "resource", '"minecraft:entity.experience_orb.pickup"', "[play_sound] Sound event resource location", "special:sounds"),
    ],
    "comp_death_protection": [
        ("death_effects", "list[compound]", '[{type:"minecraft:clear_all_effects"}]', "Consume effects triggered when saving holder from death", "list:consume_effect"),
    ],
    "comp_food": [
        ("nutrition", "int", "4", "Hunger half-shanks restored", None),
        ("saturation", "float", "2.4", "Saturation restored", None),
        ("can_always_eat", "bool", "true", "Allow eating even at full hunger", "enum:bool_json"),
    ],
    "attr_modifier": [
        ("type", "resource", '"minecraft:attack_damage"', "1.21.11 attribute ID", "special:attributes"),
        ("id", "resource", '"mypack:modifier_1"', "Unique modifier resource location", None),
        ("amount", "double", "5.0", "Modifier numeric amount", None),
        ("operation", "string", '"add_value"', "add_value | add_multiplied_base | add_multiplied_total", "enum:attr_operation"),
        ("slot", "string", '"mainhand"', "Active slot group (mainhand, offhand, head, chest, legs, feet, armor, hand, any)", "enum:attr_slot"),
    ],
    "comp_use_cooldown": [
        ("seconds", "float", "1.5", "Cooldown duration in seconds", None),
        ("cooldown_group", "resource", '"mypack:ability"', "Shared cooldown group ID", None),
    ],
    "comp_tool": [
        ("default_mining_speed", "float", "1.0", "Default block mining speed", None),
        ("damage_per_block", "int", "1", "Durability lost per broken block", None),
        ("can_destroy_blocks_in_creative", "bool", "true", "1.21.5+ allow creative block breaking", "enum:bool_json"),
        ("rules", "list[compound]", '[{blocks:"#minecraft:mineable/pickaxe",speed:8.0,correct_for_drops:true}]', "Per-block mining rules", "list:tool_rule"),
    ],
    "tool_rule": [
        ("blocks", "resource|list", '"#minecraft:mineable/pickaxe"', "Block ID, #tag, or list of blocks", None),
        ("speed", "float", "8.0", "Mining speed multiplier", None),
        ("correct_for_drops", "bool", "true", "Whether breaking drops block loot", "enum:bool_json"),
    ],
    "comp_weapon": [
        ("item_damage_per_attack", "int", "1", "Durability lost per melee hit", None),
        ("disable_blocking_for_seconds", "float", "0.0", "Disable target shield for N seconds", None),
    ],
    "comp_blocks_attacks": [
        ("block_delay_seconds", "float", "0.0", "Raise delay before blocking starts", None),
        ("disable_cooldown_scale", "float", "1.0", "Multiplier on axe shield-disable duration", None),
        ("block_sound", "resource", '"minecraft:item.shield.block"', "Sound played on successful block", "special:sounds"),
        ("disabled_sound", "resource", '"minecraft:item.shield.break"', "Sound played when disabled", "special:sounds"),
    ],
    "comp_tooltip_display": [
        ("hide_tooltip", "bool", "false", "Hide entire item tooltip", "enum:bool_json"),
        ("hidden_components", "list[resource]", '["minecraft:attribute_modifiers"]', "Hide specific component lines", None),
    ],
    "comp_swing_animation": [
        ("type", "string", '"whack"', "1.21.11 swing style: none | whack | stab", "enum:swing_type"),
        ("duration", "int", "6", "Animation duration in ticks", None),
    ],
    "comp_attack_range": [
        ("min_reach", "float", "0.0", "Minimum attack reach in blocks", None),
        ("max_reach", "float", "4.5", "Maximum attack reach in blocks", None),
        ("hitbox_margin", "float", "0.3", "Extra hitbox forgiveness margin", None),
    ],
    "comp_use_effects": [
        ("can_sprint", "bool", "false", "Allow sprinting while using item", "enum:bool_json"),
        ("interact_vibrations", "bool", "true", "Emit sculk vibration when used", "enum:bool_json"),
        ("speed_multiplier", "float", "0.2", "Movement speed multiplier while using", None),
    ],
    "comp_custom_data": [
        ("id", "string", '""', "Custom item identifier (e.g. plasma_sword)", None),
        ("custom_item", "byte", "1b", "Flag marking a custom datapack item", "enum:bool_b"),
        ("tier", "int", "1", "Custom item tier/level", None),
        ("charges", "int", "3", "Ability charges counter", None),
        ("cooldown", "int", "0", "Custom cooldown ticks", None),
        ("owner", "string", '""', "Bound player/owner ID", None),
    ],
    "comp_custom_model_data": [
        ("floats", "list[float]", "[1.0f]", "1.21.4+ float dispatch values", None),
        ("strings", "list[str]", '[""]', "1.21.4+ string dispatch values", None),
        ("flags", "list[bool]", "[true]", "1.21.4+ boolean dispatch flags", None),
        ("colors", "list[int]", "[16711680]", "1.21.4+ RGB tint colors", None),
    ],
    "comp_potion_contents": [
        ("potion", "resource", '"minecraft:swiftness"', "Base vanilla potion type", None),
        ("custom_color", "int", "16711680", "Custom RGB liquid color", None),
        ("custom_effects", "list[compound]", '[{id:"minecraft:speed",amplifier:0b,duration:200}]', "Additional status effects", "list:status_effect"),
        ("custom_name", "string", '""', "Translation suffix for potion name", None),
    ],
    "comp_fireworks": [
        ("flight_duration", "byte", "1b", "Rocket flight duration (1..3)", None),
        ("explosions", "list[compound]", '[{shape:"large_ball",colors:[I;16711680]}]', "Firework star explosion list", "list:firework_explosion"),
    ],
    "firework_explosion": [
        ("shape", "string", '"large_ball"', "small_ball | large_ball | star | creeper | burst", "enum:firework_shape"),
        ("colors", "int_array", "[I;16711680]", "Primary RGB integer colors", None),
        ("fade_colors", "int_array", "[I;16777215]", "Fade-out RGB integer colors", None),
        ("has_trail", "bool", "true", "Sparkle trail effect", "enum:bool_json"),
        ("has_twinkle", "bool", "true", "Crackling twinkle effect", "enum:bool_json"),
    ],
    "comp_profile": [
        ("name", "string", '"Notch"', "Player username for skull skin", None),
        ("id", "int_array", "[I;0,0,0,0]", "Player UUID int array", None),
        ("properties", "list[compound]", '[{name:"textures",value:""}]', "Signed/base64 skin texture properties", "list:profile_property"),
    ],
    "profile_property": [
        ("name", "string", '"textures"', "Property name (usually textures)", None),
        ("value", "string", '""', "Base64-encoded texture payload", None),
        ("signature", "string", '""', "Optional Mojang signature", None),
    ],
    "comp_trim": [
        ("material", "resource", '"minecraft:gold"', "Trim material (gold, diamond, netherite, amethyst, ...)", None),
        ("pattern", "resource", '"minecraft:spire"', "Trim pattern (spire, silence, ward, vex, ...)", None),
    ],
    "comp_use_remainder": [
        ("id", "resource", '"minecraft:glass_bottle"', "Item left behind after consumption", "special:items"),
        ("count", "int", "1", "Stack count", None),
        ("components", "compound", "{}", "Components on the remainder item", "schema:item_components"),
    ],
    "comp_written_book": [
        ("title", "compound", '{raw:"Book"}', "Book title filterable pair", None),
        ("author", "string", '"Author"', "Book author name", None),
        ("generation", "int", "0", "0=original, 1=copy, 2=copy of copy, 3=tattered", None),
        ("pages", "list[text]", '[""]', "List of page text components", "list:text_component"),
        ("resolved", "bool", "true", "Whether selectors/scores are resolved", "enum:bool_json"),
    ],
    "comp_enchantable": [
        ("value", "int", "15", "Enchantability value (>= 1)", None),
    ],
    "comp_repairable": [
        ("items", "resource", '"minecraft:iron_ingot"', "Item ID or #tag usable in anvil", "special:items"),
    ],
    "comp_kinetic_weapon": [
        ("contact_cooldown_ticks", "int", "10", "1.21.11 cooldown between charge hits", None),
        ("delay_ticks", "int", "0", "Windup ticks before active", None),
        ("damage_multiplier", "float", "1.0", "Velocity-to-damage scale", None),
        ("forward_movement", "float", "0.0", "Forward lunge impulse", None),
    ],
    "comp_piercing_weapon": [
        ("deals_knockback", "bool", "true", "Apply knockback on thrust", "enum:bool_json"),
        ("dismounts", "bool", "false", "Dismount riding targets", "enum:bool_json"),
        ("sound", "resource", '"minecraft:item.spear.use"', "Thrust sound event", "special:sounds"),
        ("hit_sound", "resource", '"minecraft:item.spear.hit"', "Hit sound event", "special:sounds"),
    ],
    "comp_entity_data": [
        ("id", "resource", '"minecraft:zombie"', "Required entity type ID for entity_data", "special:entities"),
    ],
    "text_component": [
        ("text", "string", '""', "Literal text string", None),
        ("translate", "string", '""', "Translation key", None),
        ("selector", "string", '"@s"', "Entity selector to expand", None),
        ("score", "compound", '{name:"@s",objective:""}', "Scoreboard value display", None),
        ("nbt", "string", '""', "NBT path to display", None),
        ("color", "string", '"gold"', "Named color or #RRGGBB hex", "enum:text_color"),
        ("bold", "bool", "true", "Bold style", "enum:bool_json"),
        ("italic", "bool", "false", "Italic style (set false for clean item names/lore!)", "enum:bool_json"),
        ("underlined", "bool", "true", "Underlined text", "enum:bool_json"),
        ("strikethrough", "bool", "true", "Strikethrough text", "enum:bool_json"),
        ("obfuscated", "bool", "true", "Obfuscated glitch text", "enum:bool_json"),
        ("font", "resource", '"minecraft:default"', "Custom resourcepack font ID", None),
        ("shadow_color", "int", "0", "1.21.4+ ARGB drop shadow color", None),
        ("click_event", "compound", '{action:"run_command",command:"/say hi"}', "1.21.5+ click interaction event", "schema:click_event"),
        ("hover_event", "compound", '{action:"show_text",value:"Tooltip"}', "1.21.5+ hover tooltip event", "schema:hover_event"),
        ("extra", "list[text]", "[]", "Child text components", "list:text_component"),
    ],
    "click_event": [
        ("action", "string", '"run_command"', "run_command | suggest_command | open_url | show_dialog | copy_to_clipboard | change_page | custom", "enum:click_action"),
        ("command", "string", '"/trigger my_trigger set 1"', "Command for run_command / suggest_command", None),
        ("url", "string", '"https://example.com"', "URL for open_url", None),
        ("dialog", "resource", '"mypack:menu"', "1.21.6+ dialog ID for show_dialog", None),
        ("value", "string", '""', "Clipboard text for copy_to_clipboard", None),
    ],
    "hover_event": [
        ("action", "string", '"show_text"', "show_text | show_item | show_entity", "enum:hover_action"),
        ("value", "text", '{"text":""}', "Text component for show_text", "schema:text_component"),
        ("id", "resource", '"minecraft:stick"', "Item/entity ID", None),
    ],
    "item_components": [
        ('"minecraft:item_model"', "resource", '""', "1.21.4+ resourcepack items/<id>.json model", "special:item_models"),
        ('"minecraft:custom_data"', "compound", "{}", "Arbitrary custom SNBT tags for predicates/listeners", None),
        ('"minecraft:item_name"', "text", '{"text":"Custom Item"}', "Default non-italic item name", "schema:text_component"),
        ('"minecraft:custom_name"', "text", '{"text":"Custom Item","italic":false}', "Custom anvil-style name", "schema:text_component"),
        ('"minecraft:lore"', "list[text]", '[{"text":"Lore","italic":false,"color":"gray"}]', "Tooltip lore lines", "list:text_component"),
        ('"minecraft:rarity"', "string", '"rare"', "Item rarity", "enum:rarity"),
        ('"minecraft:max_stack_size"', "int", "1", "Max stack size (1..99)", None),
        ('"minecraft:max_damage"', "int", "250", "Max durability", None),
        ('"minecraft:unbreakable"', "compound", "{}", "Prevent durability loss", None),
        ('"minecraft:enchantment_glint_override"', "bool", "true", "Force enchantment glint", "enum:bool_json"),
        ('"minecraft:attribute_modifiers"', "list", "[]", "Attribute modifiers list", "list:attr_modifier"),
        ('"minecraft:equippable"', "compound", '{slot:"head"}', "Equippable armor/slot config", "schema:comp_equippable"),
        ('"minecraft:consumable"', "compound", '{consume_seconds:1.6,animation:"eat"}', "Consumable config", "schema:comp_consumable"),
        ('"minecraft:food"', "compound", "{nutrition:4,saturation:2.4,can_always_eat:true}", "Food stats", "schema:comp_food"),
        ('"minecraft:use_cooldown"', "compound", "{seconds:1.5}", "Item cooldown group", "schema:comp_use_cooldown"),
        ('"minecraft:tool"', "compound", "{default_mining_speed:1.0,rules:[]}", "Mining tool rules", "schema:comp_tool"),
        ('"minecraft:weapon"', "compound", "{item_damage_per_attack:1}", "Weapon attack durability & shield disable", "schema:comp_weapon"),
        ('"minecraft:blocks_attacks"', "compound", "{block_delay_seconds:0.0}", "Shield blocking config", "schema:comp_blocks_attacks"),
        ('"minecraft:tooltip_display"', "compound", "{hide_tooltip:false}", "Hide tooltip or components", "schema:comp_tooltip_display"),
        ('"minecraft:swing_animation"', "compound", '{type:"whack",duration:6}', "1.21.11 swing animation", "schema:comp_swing_animation"),
        ('"minecraft:attack_range"', "compound", "{min_reach:0.0,max_reach:4.5}", "1.21.11 reach range", "schema:comp_attack_range"),
        ('"minecraft:use_effects"', "compound", "{can_sprint:false,speed_multiplier:0.2}", "1.21.11 use movement effects", "schema:comp_use_effects"),
        ('"minecraft:glider"', "compound", "{}", "Elytra-like gliding when equipped", None),
    ],
}

# Inheritance mapping for entity types -> list of schemas merged in priority order
ENTITY_INHERITANCE: Dict[str, List[str]] = {
    "item_display": ["item_display", "display", "entity"],
    "block_display": ["block_display", "display", "entity"],
    "text_display": ["text_display", "display", "entity"],
    "interaction": ["interaction", "entity"],
    "marker": ["marker", "entity"],
    "armor_stand": ["armor_stand", "living_entity", "entity"],
    "area_effect_cloud": ["area_effect_cloud", "entity"],
    "item": ["item_entity", "entity"],
    "tnt": ["tnt", "entity"],
    "falling_block": ["falling_block", "entity"],
    "player": ["player", "living_entity", "entity"],
    "mannequin": ["mannequin", "living_entity", "entity"],
    "creeper": ["creeper", "living_entity", "entity"],
    "zombie": ["zombie", "living_entity", "entity"],
    "husk": ["zombie", "living_entity", "entity"],
    "drowned": ["zombie", "living_entity", "entity"],
    "zombie_villager": ["zombie", "villager", "living_entity", "entity"],
    "villager": ["villager", "living_entity", "entity"],
    "slime": ["slime", "living_entity", "entity"],
    "magma_cube": ["slime", "living_entity", "entity"],
    "wolf": ["tameable", "living_entity", "entity"],
    "cat": ["tameable", "living_entity", "entity"],
    "parrot": ["tameable", "living_entity", "entity"],
    "arrow": ["arrow", "projectile", "entity"],
    "spectral_arrow": ["arrow", "projectile", "entity"],
    "trident": ["arrow", "projectile", "entity"],
    "fireball": ["fireball", "projectile", "entity"],
    "small_fireball": ["fireball", "projectile", "entity"],
    "dragon_fireball": ["fireball", "projectile", "entity"],
    "wither_skull": ["fireball", "projectile", "entity"],
    "wind_charge": ["projectile", "entity"],
    "breeze_wind_charge": ["projectile", "entity"],
    "snowball": ["projectile", "entity"],
    "egg": ["projectile", "entity"],
    "ender_pearl": ["projectile", "entity"],
    "potion": ["projectile", "entity"],
    "firework_rocket": ["firework_rocket", "projectile", "entity"],
    "item_frame": ["item_frame", "entity"],
    "glow_item_frame": ["item_frame", "entity"],
    "end_crystal": ["end_crystal", "entity"],
    "comp_entity_data": ["comp_entity_data", "living_entity", "entity", "display", "interaction"],
    "generic_entity": ["living_entity", "entity", "player", "display", "interaction"],
}

# Map item component names inside `[comp={...}]` to their compound schema
COMPONENT_SCHEMAS: Dict[str, str] = {
    "custom_data": "comp_custom_data",
    "customdata": "comp_custom_data",
    "nbt": "comp_custom_data",
    "equippable": "comp_equippable",
    "consumable": "comp_consumable",
    "death_protection": "comp_death_protection",
    "food": "comp_food",
    "attribute_modifiers": "attr_modifier",
    "use_cooldown": "comp_use_cooldown",
    "tool": "comp_tool",
    "weapon": "comp_weapon",
    "blocks_attacks": "comp_blocks_attacks",
    "tooltip_display": "comp_tooltip_display",
    "swing_animation": "comp_swing_animation",
    "attack_range": "comp_attack_range",
    "use_effects": "comp_use_effects",
    "custom_model_data": "comp_custom_model_data",
    "potion_contents": "comp_potion_contents",
    "fireworks": "comp_fireworks",
    "profile": "comp_profile",
    "trim": "comp_trim",
    "use_remainder": "comp_use_remainder",
    "written_book_content": "comp_written_book",
    "enchantable": "comp_enchantable",
    "repairable": "comp_repairable",
    "kinetic_weapon": "comp_kinetic_weapon",
    "piercing_weapon": "comp_piercing_weapon",
    "entity_data": "comp_entity_data",
    "bucket_entity_data": "comp_entity_data",
    "block_entity_data": "block_entity",
    "custom_name": "text_component",
    "item_name": "text_component",
    "lore": "text_component",
}


def get_schema_tags(schema_name: str) -> List[TagSpec]:
    """Return merged list of TagSpecs for an entity type or named schema."""
    short = schema_name.split(":", 1)[-1]
    if short in ENTITY_INHERITANCE:
        seen = set()
        merged: List[TagSpec] = []
        for s in ENTITY_INHERITANCE[short]:
            for spec in SCHEMAS.get(s, []):
                if spec[0] not in seen:
                    seen.add(spec[0])
                    merged.append(spec)
        return merged
    if schema_name in SCHEMAS:
        return list(SCHEMAS[schema_name])
    if short in SCHEMAS:
        return list(SCHEMAS[short])
    # Fallback: most mobs are living_entity + entity
    seen = set()
    merged = []
    for s in ("living_entity", "entity"):
        for spec in SCHEMAS[s]:
            if spec[0] not in seen:
                seen.add(spec[0])
                merged.append(spec)
    return merged


def resolve_nested_schema(root_schema: str, key_path: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """Walk key_path from root_schema.

    Returns (schema_name_for_keys, value_hint_for_last_key_if_completing_value).
    """
    current_schema: Optional[str] = root_schema
    for key in key_path:
        if not current_schema:
            return None, None
        clean_key = key.strip().strip('"').strip("'")
        tags = get_schema_tags(current_schema)
        matched: Optional[TagSpec] = None
        for spec in tags:
            if spec[0].strip('"') == clean_key:
                matched = spec
                break
        if matched is None:
            return None, None
        nested = matched[4]
        if not nested:
            return None, None
        if nested.startswith("schema:"):
            current_schema = nested[len("schema:"):]
        elif nested.startswith("list:"):
            current_schema = nested[len("list:"):]
        else:
            # enum: or special: applies to value completion of this key
            return None, nested
    return current_schema, None
