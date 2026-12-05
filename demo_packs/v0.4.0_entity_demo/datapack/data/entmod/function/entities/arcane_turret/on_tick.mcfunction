# Arcane Turret active AI: lock on & shoot nearest mob, or scan smoothly when idle
scoreboard players add @s entmod.timer 1
particle minecraft:witch ~ ~1.5 ~ 0.2 0.2 0.2 0.01 1
# Tag nearest non-player living target within 14 blocks
tag @e[tag=entmod.turret_target] remove entmod.turret_target
tag @e[type=!player,type=!item_display,type=!block_display,type=!text_display,type=!interaction,type=!item,type=!experience_orb,type=!arrow,distance=..14,sort=nearest,limit=1] add entmod.turret_target
# If no target, sweep-rotate smoothly
execute unless entity @e[tag=entmod.turret_target,limit=1] run rotate @s ~4 0
# If target found, lock turret barrel onto target and fire every 20 ticks (1s)
execute if entity @e[tag=entmod.turret_target,limit=1] facing entity @e[tag=entmod.turret_target,limit=1] eyes run rotate @s ~ 0
execute if score @s entmod.timer matches 20.. if entity @e[tag=entmod.turret_target,limit=1] run function entmod:entities/arcane_turret/fire
execute if score @s entmod.timer matches 20.. run scoreboard players set @s entmod.timer 0
tag @e[tag=entmod.turret_target] remove entmod.turret_target
