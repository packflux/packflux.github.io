# Survival 3-punch dismantle (@s = this turret root, ~ ~ ~ = turret pos)
execute unless score @s animdemo.hp matches 1..3 run scoreboard players set @s animdemo.hp 3
scoreboard players remove @s animdemo.hp 1
particle minecraft:crit ~ ~1.1 ~ 0.4 0.4 0.4 0.1 14
playsound minecraft:block.anvil.land master @a ~ ~ ~ 0.7 1.4
execute if score @s animdemo.hp matches 2 run title @p[distance=..8] actionbar [{"text":"Arcane Turret Integrity: ","color":"light_purple"},{"text":"2 / 3","color":"yellow","bold":true}]
execute if score @s animdemo.hp matches 1 run title @p[distance=..8] actionbar [{"text":"Arcane Turret Integrity: ","color":"light_purple"},{"text":"1 / 3 (one more hit to dismantle)","color":"red","bold":true}]
execute if score @s animdemo.hp matches ..0 run function animdemo:entities/arcane_turret/dismantle
