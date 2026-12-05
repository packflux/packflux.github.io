scoreboard players add @s animdemo.timer 1
tag @e[tag=animdemo.target] remove animdemo.target
tag @e[type=!player,type=!item_display,type=!block_display,type=!text_display,type=!interaction,type=!item,type=!experience_orb,distance=..14,sort=nearest,limit=1] add animdemo.target
# If target found, lock turret facing and fire with recoil animation every 25t!
execute if entity @e[tag=animdemo.target,limit=1] facing entity @e[tag=animdemo.target,limit=1] eyes run rotate @s ~ 0
execute if score @s animdemo.timer matches 25.. if entity @e[tag=animdemo.target,limit=1] run function animdemo:entities/arcane_turret/fire
execute if score @s animdemo.timer matches 25.. run scoreboard players set @s animdemo.timer 0
tag @e[tag=animdemo.target] remove animdemo.target
