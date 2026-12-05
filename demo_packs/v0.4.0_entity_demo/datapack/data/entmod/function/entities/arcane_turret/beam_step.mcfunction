particle minecraft:electric_spark ~ ~ ~ 0.05 0.05 0.05 0 2
particle minecraft:end_rod ~ ~ ~ 0 0 0 0 1
scoreboard players remove #steps entmod.beam 1
execute if score #steps entmod.beam matches 1.. unless entity @e[tag=entmod.turret_target,distance=..0.9] positioned ^ ^ ^0.75 run function entmod:entities/arcane_turret/beam_step
