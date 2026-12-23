-- 伤害由服务器按 impact 结算，角色动画通过同名标记独立回读。
local rgb = Color3.fromRGB
return {
    EnemyHP=100, PlayerHP=100, Radius=16, PickupRange=6,
    AttackRange=5.5, Windup=1.25, EnemyDamage=15, ChaseSpeed=5,
    Skills={
        Q={name="Sun Lance", range=26, damage=22, cooldown=2, impact=.42, duration=.86, color=rgb(90,232,247)},
        F={name="Rift Cleave", range=10, damage=34, cooldown=2.6, impact=.45, duration=.95, color=rgb(255,181,79)},
        X={name="Starfall", range=14, damage=48, cooldown=5, impact=.65, duration=1.2, color=rgb(192,141,255)},
    }
}
