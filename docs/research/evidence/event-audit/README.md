# R15 事件与支点复测

对应[研究附件](../../2026-12-27-r15-event-review.md)。基线为 `5160151bb4db6e01dbc874f888972c75bef84e0b`，Python 3.13.4，macOS。使用标准库和仓库已有模块。脚本只读取配置和动作，修改内存副本或在临时目录写结果。无需调用大模型、运行 Blender、打开 Studio 或访问 Mixamo。

在仓库根目录执行下列命令。可用环境变量 `PYTHON` 指定解释器。本机直接输入 python3 会选到 3.9.6，复跑使用 Homebrew 的 3.13。

```sh
PYTHON=/opt/homebrew/bin/python3.13 sh docs/research/evidence/event-audit/verify.sh
```

[verify.sh](verify.sh) 先打印临时目录，再重算三份 JSON，逐字节核对。2026-12-27 在隔离的源码副本和当前工作区分别计算，三份结果一致。模型、配置、规格变更后核对可能失败，先对照变更和浮点精度，不要直接覆盖基准。

| 输入与脚本 | 输出和口径 |
|---|---|
| [probe.py](probe.py) | [probe.json](probe.json) 取 library/specs 下含 program 的规格，按文件名和变体序号排列。0 表示第一个变体。走原配置的 build、conform 和 hard_check。hit 取编译后的 strike_at，选帧为计划格子，特写用 sheets 产生的帧标签去重。net_root_xz 是动画根轨道首尾水平距离。ground 只测作者备注指定的手与地面包围盒净空，负数表示包围盒最低点在地面下 |
| [controls.py](controls.py) | [controls.json](controls.json) 独立读 library/selected 下的肩撞，右肩取 UpperTorso 上 RightUpperArm 的 Attachment0。对照仅用于诊断力度卡，未送审。静止往返对照的根 X 增量为 A sin²(πf/60)。主联系表有两种基线与两种重排，balanced 在指定帧两侧分配 11 个间隔。命令行可指定新算出的 probe.json，缺省读相邻文件 |
| [pivot_edit.py](pivot_edit.py) | [pivot_edit.json](pivot_edit.json) 只改 n3 的左脚水平轨道并重新编译。窗口按两个原稿中连续 32° 抬跟键确定。局部点取 (0, −高度/2, −0.4×全长)，每种体型用各自尺寸。峰值为相对该体型窗口第一帧的最大水平偏离。max_pose_delta_deg 是全身各关节对原版同帧局部旋转的最大夹角，outside_pose_delta_deg 对窗外取最大值。planted 是编译器从输入轨道推断的区间，并非实际锁脚记录 |

probe.json 中另有两种诊断性平移。对每种体型计算前掌相对起帧的水平位移，block 代表各体型都减去方块骨架位移，shared 代表都减去三者均值。由窗口内一阶和二阶差分乘 fps 和 fps² 计算默认根的速度与加速度。不计出入窗接缝，未将这种平移写回成品。前掌点不一定是最低点，另报脚尖边缘的水平偏离和脚盒最低点高度。离线拟合没有运行游戏的动态脚锁、动画混合或实际物理碰撞。

## 仓库测试边界

在临时副本中按文件并行跑完 50 个 unittest 文件共 352 项。首轮 344 通过、6 跳过、1 失败、1 错误。单独重跑两个相关文件后，合计 345 通过、6 跳过、1 错误。

- [盲评路径测试](../../../../tests/test_fx_program.py) 对完整任务文本检查是否含有 r1，随机临时目录名中恰含该子串。重跑该文件 13 项全部通过。建议核对路径段名或固定目录，不匹配任意子串。
- [真实离线渲染](../../../../tests/test_offline_studio.py) 中的 test_real_render 重试依旧失败。直接保留子进程输出后，Blender 5.3.1 退出码 −6，stdout 报告没有默认 Metal 设备，stderr 为 USD 的 ArchWarn。当前 [OfflineStudio](../../../../src/animgen/tools/offline_studio.py) 只保留 stderr 或 stdout 之一，建议同时显示退出码与两路尾部。尚未完成本机渲染验证，不能据此判定其他机器的渲染结果。

新增的三个探针均未要求图形设备。没有本轮 Studio 实播、手机性能数据、人工盲评或新模型胜率。
