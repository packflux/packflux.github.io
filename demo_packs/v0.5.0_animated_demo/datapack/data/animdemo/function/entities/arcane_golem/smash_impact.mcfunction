particle minecraft:sonic_boom ~ ~1.2 ~ 0 0 0 0 1
particle minecraft:soul_fire_flame ~ ~0.6 ~ 2.2 0.3 2.2 0.08 30
playsound minecraft:entity.warden.sonic_boom master @a ~ ~ ~ 0.8 1.3
execute as @a[distance=..6.5,gamemode=survival] run damage @s 4 minecraft:magic
