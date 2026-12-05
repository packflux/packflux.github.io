particle minecraft:sonic_boom ~ ~1.3 ~ 0 0 0 0 1
particle minecraft:electric_spark ~ ~1.2 ~ 2.5 0.6 2.5 0.15 45
playsound minecraft:block.beacon.power_select master @a ~ ~ ~ 1 1.6
execute as @e[type=!player,type=!item_display,type=!interaction,type=!item,distance=..8] run damage @s 8 minecraft:magic
