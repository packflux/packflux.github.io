particle minecraft:explosion ~ ~1 ~ 0.3 0.3 0.3 0 1
particle minecraft:electric_spark ~ ~1 ~ 0.5 0.5 0.5 0.12 24
playsound minecraft:entity.item.break master @a ~ ~ ~ 1 0.8
execute as @p[distance=..10] run function animdemo:_mcide/items/give_turret_kit
title @p[distance=..10] actionbar [{"text":"Arcane Turret dismantled → ","color":"green"},{"text":"+1 Arcane Turret Kit","color":"light_purple","bold":true}]
kill @s
