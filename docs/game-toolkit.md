# 游戏制作工具与评测入口

后续会话可以直接复用建模、局部修改、GLB 验收和玩法状态检查。判断造型是否好看、动作是否自然、交互是否有趣，仍需要查看画面或亲自试玩。公开题用于检查代码有没有退步，衡量模型收益另用[配对实验](paired-benchmark.md)。

## 从任务到验证

以下命令在仓库根目录运行。用 Python 3.10+ 和项目依赖，构建网格时还需要 Blender，本次实测版本为 5.3.1。已安装命令时可把 `PYTHONPATH=src python3 -m animgen` 换成 `animgen`。本页的命令不需要 Studio、动作库、远端 worker 或模型 API。

```sh
PYTHONPATH=src python3 -m animgen bench list
PYTHONPATH=src python3 -m animgen bench run --out out/bench-first --render
PYTHONPATH=src python3 -m animgen bench score chest out/bench-first/chest/base/asset.glb out/bench-first/chest/edit/asset.glb
```

`run` 从 [mesh_v1 清单](../benchmarks/mesh_v1/suite.json) 依次构建原版和改稿，输出 `summary.json` 和每题的 `score.json`。默认不渲染，开启 `--render` 会从重新导入的 GLB 拍摄两张图。每题还会提交原版两次、改稿两次、交换版本，三组均应失败。构建失败会记入结果，并继续下一题。复跑时选择空目录。

`score` 直接读取两份 GLB，也接受独立的任务 JSON 路径作为第一个参数。可将原生 Blender 导出的结果交给同一套检查。不会用生成器的报告代替测量。命令返回 0 表示通过，1 表示验收未通过或对照记录不完整，2 表示参数、数据格式或命令运行出错。

| 公开任务 | 受控变化 | 固定条件 |
| --- | --- | --- |
| [宝箱](../benchmarks/mesh_v1/chest/task.json) | Lid 的拱高从 0.50 增至 0.75 | 底面 Z=1，铰链位置与其他八件保持不变 |
| [信标](../benchmarks/mesh_v1/beacon/task.json) | Shade 的宽度从 1.20 增至 1.60 | 保持中心，灯芯位置与其他九件保持不变 |

## 给新道具写配方

从 [base.json](../benchmarks/mesh_v1/chest/base.json) 看完整装配，从 [edit.json](../benchmarks/mesh_v1/chest/edit.json) 看单部件补丁。制作新类型时无需改写导出器或验收器。

```sh
PYTHONPATH=src python3 -m animgen mesh benchmarks/mesh_v1/chest/base.json --out out/box-a
PYTHONPATH=src python3 -m animgen mesh out/box-a/recipe.json --patch benchmarks/mesh_v1/chest/edit.json --out out/box-b
```

`kind` 为 `assembly` 时，输入包含 `id`、`triangle_budget`、`materials`、`sockets` 和 `parts`。Z 向上，正面朝 −Y。每个部件有唯一的 `id`、`material` 和 `op`，可先按 `rotation` 的 XYZ 欧拉角旋转，再按 `at` 平移。角度单位为度，未指定的变换默认全零。材质使用 `color` 的 #RRGGBB 色值，`metallic`、`roughness` 和 `glow` 可选，范围 0 到 1。挂点为世界坐标下的具名空节点。

| op | 参数和坐标 |
| --- | --- |
| box | `size` 是沿 X、Y、Z 的三个正数，中心在局部原点 |
| lathe | `profile` 是按高度递增的 [z, 正半径] 序列，绕 Z 旋转，`sides` 默认 12 |
| extrude | `polygon` 是 XZ 平面逆时针严格凸多边形，沿 Y 向两侧各拉伸 `depth` 的一半 |
| sweep | `stations` 为 [x, z, 半宽, 半厚] 序列，沿路径法线与 Y 轴放置 `polygon` 截面 |
| wire | `points` 为 [x, y, z, 半径倍率] 序列，`radius` 为贝塞尔曲线的基础半径 |

实体可选 `cuts` 和 `bevel`。每个切刀使用相同的实体操作和世界变换，无需名称和材质。先做布尔差集，再倒角。曲线不能用作切刀。更多约束见[配方校验](../src/animgen/assembly.py)和[造型函数](../scripts/mesh_ops.py)。

补丁的 `target` 指向一件，`set` 替换该件列出的几何字段，数组整体替换。禁止换名、更换操作或材质。构建时重新求值整套配方，按部件保留独立节点与各自的 UV 空间。`uv_area_per_node` 列出逐件 UV 面积，汇总 `uv_area` 可大于 1。结果包含 `asset.blend`、`asset.glb`、冻结配方和回读报告。手动改过的 Blender 工程不会自动写回配方。旧的[长杖配方](emberfall-mesh.md)仍走原入口，输出单网格 `staff.glb`。

## 写独立题和看失败原因

复制任一 `task.json` 到实验目录。声明每个部件原始包围盒 [最小点, 最大点]、挂点、三角面上限和一个修改目标。指定 `axis` 和正增量 `increase`，`fixed_side` 用 `min` 固定下界或 `center` 保持中心。独立评分无需提供参考配方。为避免答案泄露，正式实验使用新题，在两组会话都不可见参考解的环境中执行。冻结任务、工具版本和验收条件后再开始。

[独立评分器](../src/animgen/mesh_judge.py) 读取 GLB 2.0 的内嵌二进制顶点与索引，转换至 Z 向上。使用扁平根节点，每件一个具名网格，导出前应用旋转、缩放。支持静态索引三角形和常量 PBR 材质。贴图、顶点色、动画、扩展和复杂层级不在此版范围内。

- 对两个版本检查名称、世界包围盒、挂点、退化面、重复面、焊接后每条边是否被两面共享、三角面上限。包围盒和挂点坐标容差为 0.00001。
- 除目标外，按六位小数比较每件三角形及其材质分配，允许顶点和面的存储顺序变化。目标要求材质参数集合保持不变。未覆盖 UV 变化、法线朝向、自交、碰撞或铰链是否真的会动。
- 相同包围盒可对应多种造型。几何通过不能证明拱形或坡顶的美术质量。应另做多视角盲评和功能检查。结果保留任务和两份文件的摘要，便于追溯。

## 从游戏记录定位错误

```sh
PYTHONPATH=src python3 -m animgen bench trace benchmarks/trace_v1/geode.json docs/research/evidence/geode-play.json
PYTHONPATH=src python3 -m animgen bench trace benchmarks/trace_v1/combat.json docs/research/evidence/trial.json
```

[晶石](../benchmarks/trace_v1/geode.json) 检查具名快照的字段。[战斗](../benchmarks/trace_v1/combat.json) 对 `steps` 依次匹配检查点，可有额外步骤，时间应单调不减。可用 `inputs` 要求完整按键序列。每个 `expect` 可写精确值或含 `min`、`max` 的闭区间，点号访问嵌套字段。缺失字段、用数字冒充布尔值、失败记录都会被拒绝。失败输出含检查点、字段、预期与实测。

`trace` 只读取已有 JSON，无法证明日志来源或未采样时刻的状态。采集新玩法时可以复用 [Playback](../src/animgen/playtest.py) 的按键、等待、读取和截图方法，由新场景定义状态探针。Studio 仅使用指定的本地未发布空测试场景。

## 回归与接手

要定位两张静帧之间的动作问题，或对照按键和实拍录像，请看[动态评审与回放](dynamic-review.md)。新生成的动作评审任务会附带逐帧证据。

```sh
ANIMGEN_TEST_BLENDER=1 PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_benchmark.py'
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_mesh_judge.py'
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_paired.py'
```

不设置 `ANIMGEN_TEST_BLENDER` 会跳过真实 Blender 集成测试。[进度记录](frontier-progress.md) 保留人工观察和已知失败。动作方面已有[事件选帧](../src/animgen/tools/evidence.py)、[局部编辑](../src/animgen/tools/local_edit.py)和[节奏修复](../src/animgen/tools/tempo.py)，可独立使用。
