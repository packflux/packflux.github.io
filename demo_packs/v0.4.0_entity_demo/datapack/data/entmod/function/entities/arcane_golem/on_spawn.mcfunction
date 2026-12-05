scoreboard players set @s entmod.timer 0
particle minecraft:soul_fire_flame ~ ~1.2 ~ 0.6 0.8 0.6 0.05 30
playsound minecraft:entity.iron_golem.repair master @a ~ ~ ~ 1 0.7
tellraw @a [{"text":"[Arcane Golem] ","color":"aqua","bold":true},{"text":"Awakened! (3D Model + Boss AI + 100 HP)","color":"white"}]
