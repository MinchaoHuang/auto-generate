# Emberfall 长杖建模与验收

> 建模试点，2026-12-23。表里指向 `out/` 的链接要先在本机跑一遍下面的命令才有文件。

两件长杖使用同一份[生成器](../scripts/staff.py)和[试玩配色](../library/props/emberfall_styles.json)。图为 Blender 5.3.1 重新导入导出的 GLB 后，用 Cycles 渲染的特写。点击配方可查看尺寸和预算。

| [Solstice · 日蚀](../library/props/solstice.json) | [Vesper · 月升](../library/props/vesper.json) |
| --- | --- |
| ![日蚀长杖内收的弧刃和金色日轮](research/evidence/solstice-detail.png) | ![月升长杖外展的刃尖和银蓝色日轮](research/evidence/vesper-detail.png) |
| 63 个源物件，9,712 个三角面 | 59 个源物件，9,536 个三角面 |
| [全身](../out/mesh/Solstice-eclipse/preview.png) · [工程](../out/mesh/Solstice-eclipse/staff.blend) · [GLB](../out/mesh/Solstice-eclipse/staff.glb) · [验收](../out/mesh/Solstice-eclipse/report.json) | [全身](../out/mesh/Vesper-moonrise/preview.png) · [工程](../out/mesh/Vesper-moonrise/staff.blend) · [GLB](../out/mesh/Vesper-moonrise/staff.glb) · [验收](../out/mesh/Vesper-moonrise/report.json) |

## 生成与改稿

需要已配置的 Blender。本机用 5.3.1 验证。默认产物在本地 `out/mesh/<id>-<style>/`。已有文件会保留，重跑时给 `--out` 一个新目录。

```sh
PYTHONPATH=src python3 -m animgen mesh
PYTHONPATH=src python3 -m animgen mesh library/props/vesper.json
PYTHONPATH=src python3 -m animgen mesh library/props/solstice.json --style moonrise --out out/mesh/color-study --no-render
```

改造型时，复制一份 JSON，改 `id` 和下表中的参数。输出的 `recipe.json` 也能直接输入，它记录了具体色值。若指定 `--style`，就从试玩色板重新取色。仅比较配色时固定几何参数，比较轮廓时固定配色。

| 参数 | 范围 | 影响 |
| --- | --- | --- |
| shaft | 1.5–3 | 握点到下端金属尾饰基准的距离 |
| span | 0.93–1.28 | 主刃中上段距中轴的距离，侧刃随之移动 |
| crown | 0.9–1.6 | 刃尖高于日轮圆心的距离 |
| tips | 0.22–1.5 | 刃尖到中轴的距离，越小越内收 |
| rays | 6–16，整数 | 日轮外缘的放射装饰数 |
| triangle_budget | 1–50,000，整数 | 超出就终止导出。示例自定 12,000，未按平台上限设定 |

主刃将宽度和厚度沿 Catmull–Rom 曲线插值，每个截面分别形成刃口、镶边和深色脊面。金线、握把缠线和发光轨道保留为贝塞尔曲线。日轮用隐藏圆柱做布尔差集，再倒角。走 [命令行](../src/animgen/mesh.py) 才会重新求值、展 UV、检查并打包。

## 检查工程

- 打开 `staff.blend`，默认显示 `01 • Editable`。在该集合可修改 13 条曲线和网格，日轮的布尔、倒角修改器可继续编辑。切换到 `03 • Game UV` 前先隐藏源集合，避免重叠。该集合是生成时的静态副本，手动改源件后不会自动同步到 GLB。
- `02 • Sockets` 包含握点 `GripSocket` 和施法点 `CastSocket`。Blender 中握点在原点，施法点在 (0, 0, 2.45)。GLB 导出为 Y 向上，施法点在 (0, 2.45, 0)。两个挂点都是独立的空节点。项目中按 1 个建模单位对应 1 stud 设计，实际导入尺寸待测。
- `staff.glb` 含一个网格、六种 PBR 材质和一套 UV。使用底色、金属度、粗糙度和自发光参数，未烘焙纹理。各部件是独立闭合壳体，装饰之间允许穿插。检查不覆盖所有自交、动画穿模和碰撞。
- [导出脚本](../scripts/mesh_blender.py) 在合并前检查每个壳体的边，导出前检查 UV 重叠，清空场景并回读后核对包围盒、三角面数、材质参数、挂点和 UV 面积。两次都检查面积退化与 UV 越界。`uv_area` 是 UV 三角形面积之和。两件样例约为 0.32 和 0.36，大面积贴图绘制前可继续优化长条 UV 岛的排布。
- `--no-render` 只省去两张预览，仍执行 GLB 回读。通过检查才能写入目标目录。以下[测试](../tests/test_mesh.py)还会故意设置过低的三角面预算，验证错误路径。

```sh
ANIMGEN_TEST_BLENDER=1 PYTHONPATH=src python3 -m unittest discover -s tests -p test_mesh.py
```

本轮未上传资产，也未在 Roblox Studio 实测这两件长杖。接入战斗前，应在未发布的空白测试场景检查导入比例、材质、握点朝向，以及施法瞬间的手部和杖头轨迹。
