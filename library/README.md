# 动作库和 rubric

全部用 git 管理，供检索复用和 few-shot。

| 目录 | 内容 |
| --- | --- |
| `specs/` | 已通过的 motion spec（JSON）。现在只有立项书里的示例 |
| `poses/` | 姿势库，spec 里用 `pose_ref` 引用。`idle_default` 目前是全零占位 |
| `rubric/` | 每个动作类别一份评审规则，critic 和 planner 都读；`_default.md` 兜底 |
| `vfx_templates/` | 特效模板（Luau），特效师优先套用 |
| `accepted/` | 已通过的动作数据（以后加） |
| `index/` | 向量索引，不进 git（以后加，现在用关键词重合度检索） |

HY-Motion 的产出在许可确认前不能进这里的任何目录。
