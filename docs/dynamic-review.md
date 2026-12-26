# 动态评审与回放

联系表每个体型只抽 12 帧。这个工具回答两个问题：动作在两张截图之间有没有跳一帧，试玩录像里按键、动画标记和命中落在哪个画面。
它只做可核查的测量，要不要修、打几分由评审会话决定。全部离线，不需要 Studio。

[动作信号](../src/animgen/tools/dynamic.py) · [评审任务集成](../src/animgen/dynamic_review.py) · [录像检查](../src/animgen/play_review.py)

## 在评审任务里

`animgen preview` 和 `animgen auto` 出的评审任务带“动态复核”一节：每个候选一份匿名逐帧回放（`dynamic/NN.html`），下面列出要回看的帧段。
先看原速，再看提示的片段，最后和三种体型的截图核对。刻意急停也会触发提示，不能据此直接扣分。

## 单独看一个或两个动作

```sh
animgen dynamic motion out/<clip>/candidates/<A>.json [<B>.json] --out out/replay
```

打开输出的 `index.html`：空格播放，方向键逐帧，可以拖动速度图或点击事件。两个动作按秒同步，适合比较修改前后。
`--out` 要给新目录或空目录。`report.json` 有每帧位置、掌向、速度和事件。骨架是默认 R15，看不出皮肤穿模、体型差异和运行时 IK。

| 提示 | 规则（30 fps） |
| --- | --- |
| 单帧折返 | 相邻两步都至少 15°（根位移 0.12 stud），又回到原处附近 |
| 偏离局部趋势 | 某帧和前后帧的中点差 15° 以上，两侧外推都说不通 |
| 孤立跳变 | 单步至少 30°（根位移 0.30 stud），是相邻步幅的三倍以上；肘膝屈伸放宽到 75° |
| 手速峰值 | 只供定位出手，不等于命中 |

低于 30 fps 时门槛按 30/fps 放宽。阈值没有独立标定过，不影响硬指标、排名和自动选定。

要检查“手心朝上保持到收招”这类要求，加 `--holds rules.json`，帧号是最终时间轴上的，区间含两端：

```json
[{"joint": "LeftHand", "start": 18, "end": 44, "min_y": 0.5}]
```

`min_y` 是掌心朝上的分量，+1 完全朝上，−1 完全朝下。

## 复核试玩录像

```sh
animgen dynamic play <录像目录> --out out/replay-play
```

需要本机有 `ffmpeg`、`ffprobe`，目录里要有同一次录制的 `play.json`、`manifest.json`、`frame_times.json`、`play.mp4`。
视频时间和清单对不上（约 1 ms）就终止。旧录像没有同步游戏时钟，事件位置是估算的；标记和命中的差值都是客户端记录，不代表输入延迟或服务器判定。

## 验证到什么程度

- 注入测试：120 个没参与开发的 Kimodo 候选，各改一帧手腕（20°、25°、35°），定位到 115 个，加趋势规则之前是 107 个。
  这是人为注入的单关节异常，不能当成自然缺陷的召回率。
- 复跑回归：`PYTHONPATH=src python3 scripts/check_dynamic_review.py out`，只扫本机 `out/` 里的 Kimodo 候选。
- 单元测试：`tests/test_dynamic*.py`、`tests/test_play_review.py`，用合成数据。

自动修手腕、修穿地、三体型 Studio 逐帧实拍和当时的盲评证据没有并入 main，在
[备份分支](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/docs/dynamic-review.md)。
修复工具接上 `tools/protect.py` 的关键姿势保护之前不要拿来改动作。
