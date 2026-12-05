scoreboard players set @s animdemo.timer 0
scoreboard players set @s animdemo.hp 3
particle minecraft:end_rod ~ ~1.2 ~ 0.4 0.4 0.4 0.05 16
tellraw @a [{"text":"[Arcane Turret] ","color":"light_purple","bold":true},{"text":"Online! Right-click to fire, or punch 3x to dismantle & pick up.","color":"white"}]
