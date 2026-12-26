# 复跑动作程序审查

对应[调研报告](../../2026-12-26-frontier-motion.md)。使用 Python 3.13.4 和 Git 本地已有的提交。仅从临时目录读取动作程序分支。所有结果均为离线数据，不依赖 PC、Blender、Studio 或网络。

在本次评审的工作区根目录运行。最后一条需要本工作区未提交的动态修复模块。前面三项只需要此目录的脚本及指定提交。脚本会新建临时目录，输出不会覆盖已有报告。

```sh
A="$PWD/docs/research/evidence/motion-program-audit"
D=$(mktemp -d)
git archive fb1349a8987de38fca400ab39b0c427cb2717c06 src config library/programs library/specs library/poses library/bodies.json library/rubric library/vfx_recipes tests scripts studio | tar -xf - -C "$D"
export PYTHONDONTWRITEBYTECODE=1
(cd "$D" && PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_program.py')
(cd "$D" && PYTHONPATH=src python3 "$A/audit.py") > "$D/results.json"
(cd "$D" && PYTHONPATH=src python3 "$A/kicks.py") > "$D/kicks.json"
(cd "$D" && PYTHONPATH=src python3 "$A/guard.py") > "$D/guard.json"
(cd "$D" && PYTHONPATH=src python3 "$A/bridge.py" make) | PYTHONPATH=src python3 "$A/bridge.py" check > "$D/bridge.json"
printf '%s\n' "$D"
```

- [audit.py](audit.py) 只观察原有 `clear_arms` 调用前后的副本。每个整数帧手脚目标计一次，包含首尾及保持键。手用原轨道坐标，脚用地面为零的 Roblox 坐标。误差以 stud 计，P95 取升序第 ⌈0.95n⌉ 项。分数帧保留在 `fractional`。用不要求首尾对齐的最小规格做硬检查，不等同于原流程评审。另附合成循环和输入校验探针。[结果](results.json)
- [kicks.py](kicks.py) 按原规格执行 `conform` 和硬检查。速度为目标帧及前三帧相对前一帧的脚中心前向差分乘帧率。左脚偏移是从出脚前四帧到第 43 帧相对于该窗口起点的最大三维距离。附加体型使用分支自带尺寸和离线适配，各自地面高度归零。[结果](kicks.json)
- [guard.py](guard.py) 取胸坐标的水平轴，向左为正。记录双手均越中线、两手次序反转两个指标。超限量只覆盖原避穿器采样的部件，采用原程序容差，不能衡量两臂互穿。改变前向位置的版本仅用于敏感性检查。[结果](guard.json)
- [bridge.py](bridge.py) 生成合成候选后，通过标准输入交给当前工作区的 `dynamic_fix.propose`。不执行覆盖或发布。若更新修复保护逻辑，预期两组均不建议修改。[结果](bridge.json)

当前工作区单测另用 `PYTHONPATH=src python3 -m unittest discover -s tests`。本次运行合计 224 项，218 项通过、6 项跳过。程序分支临时目录中单独跑的 14 项通过。两次测试不能视为合并后的全套回归。
