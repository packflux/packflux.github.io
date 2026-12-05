scoreboard players set @s animdemo.timer 0
particle minecraft:soul_fire_flame ~ ~1.2 ~ 0.6 0.8 0.6 0.05 24
playsound minecraft:entity.iron_golem.repair master @a ~ ~ ~ 1 0.75
tellraw @a [{"text":"[Arcane Golem] ","color":"aqua","bold":true},{"text":"7-bone Animated Rig spawned! (walk + overhead smash attack)","color":"white"}]
