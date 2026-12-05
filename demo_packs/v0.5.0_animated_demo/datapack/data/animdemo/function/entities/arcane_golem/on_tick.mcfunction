scoreboard players add @s animdemo.timer 1
particle minecraft:enchant ~ ~1.5 ~ 0.3 0.3 0.3 0.06 1
# Every 70t when player nearby, play the Overhead Smash animation clip!
execute if score @s animdemo.timer matches 70 if entity @a[distance=..7,gamemode=!spectator] run function animdemo:_mcide/models/arcane_golem_rig/play_attack
# At tick 82 (impact frame of smash!), unleash shockwave!
execute if score @s animdemo.timer matches 82 if entity @a[distance=..7,gamemode=!spectator] run function animdemo:entities/arcane_golem/smash_impact
# Reset ability cooldown at tick 95 (auto-locomotion automatically resumes idle or walk!)
execute if score @s animdemo.timer matches 95.. run scoreboard players set @s animdemo.timer 0
