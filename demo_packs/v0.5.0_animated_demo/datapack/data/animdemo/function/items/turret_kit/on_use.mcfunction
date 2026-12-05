execute at @s positioned ^ ^ ^2.2 align y run function animdemo:_mcide/entities/summon_arcane_turret
playsound minecraft:block.anvil.place master @a ~ ~ ~ 0.8 1.2
execute if entity @s[gamemode=survival] run clear @s minecraft:carrot_on_a_stick[minecraft:custom_data~{animdemo:{id:"turret_kit"}}] 1
execute if entity @s[gamemode=adventure] run clear @s minecraft:carrot_on_a_stick[minecraft:custom_data~{animdemo:{id:"turret_kit"}}] 1
