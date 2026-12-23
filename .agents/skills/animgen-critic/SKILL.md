---
name: animgen-critic
description: 看 Roblox Studio 里截出的动作联系表，按 rubric 给同一个 clip 的几个候选打分排序，写 reviews.json。animgen preview 之后、animgen rank 之前使用；也是 animgen-critic 子代理的工作说明。
---

# 评审一个 clip 的候选

1. 读 `out/<clip>/critic_task.md`：里面有动作描述、每个候选的时长、硬指标结果、联系表路径和 rubric。
2. 逐张打开联系表图片（每行一种体型，从左到右是时间，按任务里列出的实际帧号看，事件采样的间距可能不同）。按 rubric 逐条看：
   - 动作意图是否一眼看懂、和描述一致（最重要）；
   - 有出手的动作（攻击、施法、推掌、挥、甩）看出手力度：蓄力、加速、急停是否干脆有劲，意图同样清楚时力度强的排前面，
     软绵绵推出去的明显扣分；critic_task 里的“出手力度（FK 参考）”给了手速峰值和有没有急停；
   - 首尾不要求是 idle（过渡交给播放时淡入淡出），但首尾姿势要能自然地和 idle 混合；重心；脚有没有滑或插进地面；
   - 手臂、手和躯干、头有没有穿模，两种体型都看；有没有突然的关节翻转。
   - 带“分段”的候选（多段描述时间轴生成）：按帧段对着联系表看每段有没有做到它那段的描述，出手应落在出手段
     （critic_task 给了手速峰落在哪段）；段界处有没有停顿或跳变。“双手贴头”占比高的候选看是不是抱头、捂脸，是就按动作不符处理。
   - R15 的手没有手指骨骼，手掌张开是角色手部模型本身的样子，不是动作问题，不要因为“出拳没握拳”扣分。
3. 发现的问题先对照固定错误标签表 `library/rubric/error_tags.json`，能归到哪个标签就写成标签，
   带帧段（时间轴上的帧号，0 到 总帧数-1，按 `秒 × fps` 换算）。只能用表里的标签，不要自创；
   表里没有的问题写进 notes。标签决定后续处理：repair 类会被 `animgen autofix` 自动局部修复，
   动作不符直接淘汰。没有问题就给空列表。每个候选给 0 到 1 的分数和具体问题。第 k 帧从 0 数，时间为 `k / fps` 秒。
   若唯一问题是关键姿势早晚，给 `timing_off` 指定调整窗口 frames、当前姿势帧 event、目标帧 to。
   若向前出拳缺少爆发力，给 `weak_strike` 指定 frames、到位帧 event 和 joint（LeftHand 或 RightHand）。
   示例见 critic_task.md。两者只支持一次局部调整，缺参数、同时有其他待修问题或复查失败均淘汰。
   复评时对照新帧号检查姿势和落脚，速度提高本身不能证明力度改善。
   看不清的地方写“需要近看确认”，不要编。
4. 把结果写进 `out/<clip>/reviews.json`，格式：
   ```json
   {"reviewer": "claude-code | codex | antigravity", "reviews": [
     {"candidate_id": "...", "score": 0.72,
      "tags": [{"tag": "self_penetration", "frames": [70, 100], "note": "约 2.3–3.3 秒右手插进胸口"}],
      "notes": ["约 1.3–2.6 秒左右交替出拳，符合描述", "..."]}
   ]}
   ```
   每个候选都要有一条，id 和 critic_task.md 里的一致。
5. 运行 `animgen rank <clip>`（会校验标签）；报错就按提示补全。有 repair/reject 标签时再运行
   `animgen autofix <clip>`：每个带标签的候选最多修 3 轮，修好的是新候选（id 带 `_fix`），
   要重新看它的联系表再 rank；修满 3 轮还不过或有无法局部处理的 reject 标签时淘汰。作为子代理时，最后只回报排序和每个候选一句话。
   **auto 模式**（`critic_task.md` 末尾有“auto 模式”一节）：只写 reviews.json（可以跑 rank 校验），不跑 autofix 和 pick，由 `animgen auto next` 做；修复轮只评审列出的新候选，已有评审保留。

不调用任何大模型 API；评分只来自你看到的图。
