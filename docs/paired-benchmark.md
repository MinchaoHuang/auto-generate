# 如何比较同一个模型使用工具前后的表现

先固定任务清单、重复次数和验收方法，再分别记录两组结果。每个独立需求对应一个任务。每个任务都在相同的 `seeds` 下各做两次，一次仅用原生工具，一次允许使用本仓库的工具。如果运行环境不能设置模型随机种子，用相同的整数标识配对轮次，并在实验条件中说明。每次启动独立会话，交替两组的执行顺序，避免把前一组的答案带到后一组。

把下列示例保存为 `study.json`，在仓库根目录运行 `PYTHONPATH=src python3 -m animgen bench compare study.json`。数字纯属演示，未测量模型收益。

```json
{
  "version": 1,
  "tasks": ["lid-edit-v1"],
  "seeds": [17],
  "baseline": {
    "model": "model-v1",
    "conditions": "lid-protocol-v1",
    "budget_s": 600,
    "budget_tokens": 12000,
    "runs": [
      {"task":"lid-edit-v1", "seed":17, "status":"timeout", "elapsed_s":600, "tokens":9800, "human_s":20}
    ]
  },
  "tools": {
    "model": "model-v1",
    "conditions": "lid-protocol-v1",
    "budget_s": 600,
    "budget_tokens": 12000,
    "runs": [
      {"task":"lid-edit-v1", "seed":17, "status":"pass", "elapsed_s":510, "tokens":9200, "human_s":10}
    ]
  }
}
```

## 记录口径

- `conditions` 填预先冻结的实验规程版本或内容摘要。规程应列明需求、素材版本、推理设置、设备、候选上限、允许的工具及版本、计时方式、验收脚本和人工评分标准。两组间只改变工具权限。比较器只检查声明的模型、条件和单次预算是否一致，无法验证实际操作。
- 每个任务和每个轮次都需要各组的一条结果。验收通过填 `pass`，不合格、崩溃或令牌超限填 `fail`，超时填 `timeout`。失败和超时都按成功率 0 计入。尚未执行或待复核时保留任务，留空对应记录。可用每条记录的 `evidence` 保存报告路径，由评审者核实。
- `elapsed_s` 是包含重试的总耗时，`tokens` 是实际用量，`human_s` 是人工验收和修复秒数。未测量的值省略或写 `null`。若记录的耗时或令牌超出预算，比较器拒绝将其记为通过。数据缺失时不能确认相应预算是否满足。

## 读取结果

示例中 `summary.success.delta` 为 1，即高出 100 个百分点，`summary.elapsed_s.delta` 为 −90 秒。所有差值均为工具组减去基线组。每题轮次数相同，所以整体平均与先按题求均值再跨题平均等价。单题结果在 `tasks` 中，失败与超时数量在 `counts` 中。单题示例不能估计新任务的整体收益。

`complete` 只表示所有预定结果均已登记。缺失的组、任务、轮次列在 `missing` 中。每项指标都有 `observed_pairs`，缺失任一侧数据时，该指标在对应任务和整体中的均值及差值为 `null`。这样不会把未知人工耗时当成零，也不会只留下成功样本。若两组均漏掉同一任务，比较器仍能通过预定清单发现缺口。清单本身应在实验前另存版本，以便复核。

## 对通过记录复核原始网格

如果只比较几何验收，使用 `PYTHONPATH=src python3 -m animgen bench compare study.json --verify-mesh benchmarks/mesh_v1`。独立实验请将最后的目录换成自己的冻结题库。该模式会按任务名读取 `<目录>/<task>/task.json`。每个通过记录必须有实测的时间和 Token 用量，并提供相对实验文件的两份 GLB 路径。例如下列一条记录只用于说明格式。

```json
{"task":"chest","seed":17,"status":"pass","elapsed_s":460,"tokens":8000,"human_s":20,"evidence":{"base":"session-17/base.glb","edit":"session-17/edit.glb"}}
```

复核会重新验收两份文件，拒绝无效的通过记录，并在 `verified_passes` 输出每次通过对应的任务和文件摘要。未启用复核时这一项为 null。失败、超时可能没有产物，保留其声明状态。工具无法验证会话隔离、计时与用量来源，也不会给外观打分。

`changed_outcomes` 逐对统计从失败变成通过的次数、从通过退步的次数、结果不变的次数。任何一组有缺项时不汇总这一项。用量缺失和试验尚未执行应区分记录。完整性检查未通过时命令会返回 1，格式错误、条件不匹配或复核失败时返回 2。
