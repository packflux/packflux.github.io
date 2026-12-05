function animdemo:_mcide/models/arcane_turret_rig/play_fire
playsound minecraft:entity.guardian.attack master @a ~ ~ ~ 0.7 1.8
scoreboard players set #steps animdemo.beam 16
execute positioned ~ ~1.3 ~ facing entity @e[tag=animdemo.target,limit=1] eyes positioned ^ ^ ^0.9 run function animdemo:entities/arcane_turret/beam_step
damage @e[tag=animdemo.target,limit=1] 4 minecraft:magic
