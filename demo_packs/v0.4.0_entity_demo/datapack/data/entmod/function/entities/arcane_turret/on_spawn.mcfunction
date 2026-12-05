scoreboard players set @s entmod.timer 0
particle minecraft:end_rod ~ ~1.2 ~ 0.5 0.5 0.5 0.06 20
playsound minecraft:block.beacon.activate master @a ~ ~ ~ 0.8 1.3
tellraw @a [{"text":"[Arcane Turret] ","color":"light_purple","bold":true},{"text":"Online! Auto-targets mobs within 14 blocks. Right-click for Overcharge Nova.","color":"white"}]
