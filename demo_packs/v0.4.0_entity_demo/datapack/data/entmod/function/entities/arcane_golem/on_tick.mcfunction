# Arcane Golem active boss AI tick
scoreboard players add @s entmod.timer 1
particle minecraft:enchant ~ ~1.6 ~ 0.35 0.35 0.35 0.08 1
# Every 70 ticks (3.5s), unleash an Arcane Shockwave if a player is within 7 blocks
execute if score @s entmod.timer matches 70.. if entity @a[distance=..7,gamemode=!spectator] run function entmod:entities/arcane_golem/shockwave
execute if score @s entmod.timer matches 70.. run scoreboard players set @s entmod.timer 0
