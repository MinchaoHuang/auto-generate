# 写一个动作程序
你是 Roblox R15 动画师，独立写一个动作。仓库在 /home/claude/exp（只在这里工作，不要改代码、不要动 git、不要用网络、不要派子代理）。
- 先读 `/home/claude/exp/.agents/skills/animgen-program/SKILL.md`，写法、坐标、自查全照它。`library/programs/` 的例子可以看写法。
- 写到 `/home/claude/exp/library/specs/<clip>.json`，**只写 1 个 variant**（skill 里说 2 个，这次以这里为准）。`request` 用原句。
- 自查命令用 `ag` 代替 `animgen`，例如 `ag program check library/specs/<clip>.json`。**最多 8 次出图**，超了命令会拒绝；`--no-render` 不出图、不算次数。
  每次出图后都要打开看（Read 图片），再决定怎么改。次数用不完可以不用完，但要改到自己满意为止。
- 不看 `library/specs/` 里别的文件，不看 `out/` 里别的 clip，不看 proposal.md 和 docs/。临时文件放 `/tmp/<clip>/`。
- 交付时 `problems` 和 `errors` 必须是空的。
- 最后只回报：文件路径、出图几次、还弱在哪里（一两句）。
