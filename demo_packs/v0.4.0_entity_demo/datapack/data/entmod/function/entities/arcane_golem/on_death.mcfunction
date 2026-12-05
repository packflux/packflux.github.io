particle minecraft:explosion_emitter ~ ~1 ~ 0 0 0 0 1
playsound minecraft:entity.iron_golem.death master @a ~ ~ ~ 1 0.8
tellraw @a [{"text":"[Arcane Golem] ","color":"aqua","bold":true},{"text":"Defeated!","color":"green"}]
