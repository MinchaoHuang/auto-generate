# 局部改稿试跑（2026-12-27）

结论在 [proposal.md](../../../../proposal.md) 的“局部改稿：一句话改一处，别处不动”一节。

- `items.json`：8 条修改要求和参照范围，动手改之前写定。`eN/old.json` 原版，`eN/plain.json` 旧做法，`eN/new_tool.json` 和 `eN/scope.json` 新命令。
- 当时的 `scope.json` 有 `strike` 字段，现在改成写在动作程序里的 `hit_part`。重跑时要把它挪过去。
- `referee.json`：按参照范围逐帧量的结果，`broken` 是超出范围的变化。有三处不算漏改：e5 旧做法的第 84–109 帧是动作变长多出来的，“总长不变”是参照范围自己加的，用户没提；e7 两份的“脚步”只是片尾随总长后移；e4 两份的“右手”是左手够不到、不得不挪。
- `reviews_1.json`、`reviews_2.json`：两位盲评的原始打分。评审 1 的 P、Q 对应 `key.json` 的 X、Y，评审 2 反过来。`judge_task.md` 是给评审看的 8 条要求。
- 图没有放进来。`e7/new_tool.json` 是评审看到的那份，右手第 41 帧有 0.14 stud 的抽动，是后来补的检查查出来的。
