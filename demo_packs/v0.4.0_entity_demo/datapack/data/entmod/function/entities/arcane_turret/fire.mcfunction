playsound minecraft:entity.guardian.attack master @a ~ ~ ~ 0.7 1.8
scoreboard players set #steps entmod.beam 18
execute positioned ~ ~1.35 ~ facing entity @e[tag=entmod.turret_target,limit=1] eyes positioned ^ ^ ^0.9 run function entmod:entities/arcane_turret/beam_step
damage @e[tag=entmod.turret_target,limit=1] 4 minecraft:magic
