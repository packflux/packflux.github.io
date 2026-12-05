execute as @e[tag=animdemo.ent.arcane_turret,sort=nearest,limit=1] at @s run function animdemo:_mcide/models/arcane_turret_rig/play_fire
playsound minecraft:block.beacon.power_select master @s ~ ~ ~ 1 1.6
tellraw @s [{"text":"[Arcane Turret] ","color":"light_purple","bold":true},{"text":"Manual Railgun Recoil triggered!","color":"aqua"}]
