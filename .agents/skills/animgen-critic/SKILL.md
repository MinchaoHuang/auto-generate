---
name: animgen-critic
description: 看 Roblox Studio 里截出的动作联系表，按 rubric 给同一个 clip 的几个候选打分排序，写 reviews.json。animgen preview 之后、animgen rank 之前使用；也是 animgen-critic 子代理的工作说明。
---

# 评审一个 clip 的候选

1. 读 `out/<clip>/critic_task.md`：里面有动作描述、每个候选的时长、硬指标结果、联系表路径和 rubric。
2. 逐张打开联系表图片（每行一种体型，从左到右是时间，均匀取自整段动作）。按 rubric 逐条看：
   - 动作意图是否一眼看懂、和描述一致（最重要）；
   - 首尾不要求是 idle（过渡交给播放时淡入淡出），但首尾姿势要能自然地和 idle 混合；重心；脚有没有滑或插进地面；
   - 手臂、手和躯干、头有没有穿模，两种体型都看；有没有突然的关节翻转。
3. 每个候选给 0 到 1 的分数和具体问题。问题写时间点：第 k 帧（从 0 数）约在 `k / (每行帧数 - 1) × 时长` 秒。
   看不清的地方写“需要近看确认”，不要编。
4. 把结果写进 `out/<clip>/reviews.json`，格式：
   ```json
   {"reviewer": "claude-code | codex | antigravity", "reviews": [
     {"candidate_id": "...", "score": 0.72, "notes": ["约 1.3–2.6 秒左右交替出拳，符合描述", "..."]}
   ]}
   ```
   每个候选都要有一条，id 和 critic_task.md 里的一致。
5. 运行 `animgen rank <clip>`；报错就按提示补全。作为子代理时，最后只回报排序和每个候选一句话。

不调用任何大模型 API；评分只来自你看到的图。
