# 规则、程序和记录

全部用 git 管理。动作只生成，不从这里检索复用（Max 2026-12-21 定）。

| 目录 | 内容 |
| --- | --- |
| `specs/` | motion spec（JSON），动作程序写在 `program.variants` 里。`mvp*`、`batch1_*`、`e2e_*`、`ms_*`、`goal_*`、`loop_*`、`rwp_*`、`exam*` 是 Kimodo 时期的旧实验，留作复算 |
| `programs/` | 单独存放的动作程序，开发和回归用的样例 |
| `selected/` | 在没有 Studio 的机器上选定、等 Mac 接着做特效的动作（`animgen auto resume`） |
| `poses/`、`bodies.json` | 姿势库（`idle_default` 是全零占位）、测试体型的尺寸 |
| `rubric/` | 按类别的评审规则，`_default.md` 兜底；`error_tags.json` 是固定错误标签表 |
| `rework/` | 返工账本：哪种修法对哪种毛病有效 |
| `vfx_templates/`、`vfx_recipes/`、`vfx_plans/` | 特效运行时模板（Luau）、按动作节点的配方、各动作的特效计划 |
| `vfx_brushes/` | agent 自己写的特效画笔（Luau），每个文件开头写了画什么、有哪些字段 |
| `exams/` | 盲评考试的题目、匿名映射和原始评分 |
| `kimodo_runs/` | Kimodo 生成的骨骼数据，只留 4 个：`batch1_fireball_cast`、`batch1_geode_rare_cheer`、`mvp4_aura_power_showcase` 和 `auto2_fire_uppercut` 的 `r2`（试玩场景、晶洞场景和测试要读）。其余约 600 MB 在 2026-12-28 移出 main，复算旧实验时取回：`git checkout 4714266 -- library/kimodo_runs/<clip>` |
| `props/` | 道具配方（建模试点） |
| `published/` | 已发布成 Roblox 资产的记录 |
| `mixamo_raw/` | Mixamo 原始文件，不进 git |

HY-Motion 的产出不能进这里的任何目录（许可不允许用于全球上线的游戏，见 [SETUP.md](../SETUP.md)）。
