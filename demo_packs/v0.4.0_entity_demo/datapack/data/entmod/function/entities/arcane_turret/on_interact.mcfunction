# Right-click Overcharge Nova! (@s is the clicking player)
execute at @e[tag=entmod.ent.arcane_turret,sort=nearest,limit=1] run function entmod:entities/arcane_turret/overcharge
tellraw @s [{"text":"[Arcane Turret] ","color":"light_purple","bold":true},{"text":"OVERCHARGE NOVA fired!","color":"aqua"}]
