particle minecraft:sonic_boom ~ ~1.3 ~ 0 0 0 0 1
particle minecraft:soul_fire_flame ~ ~1 ~ 2.0 0.4 2.0 0.08 35
playsound minecraft:entity.warden.sonic_boom master @a ~ ~ ~ 0.8 1.4
execute as @a[distance=..6.5,gamemode=survival] run damage @s 3 minecraft:magic
execute as @a[distance=..6.5,gamemode=adventure] run damage @s 3 minecraft:magic
