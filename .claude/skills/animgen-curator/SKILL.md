---
name: animgen-curator
description: （草稿）把人挑选和打回的原因归纳成 rubric 规则，更新 library/rubric/。攒到几条人工反馈后使用。
---

# 整理 rubric（草稿）

1. 读 `out/*/picked.json` 和 `out/*/ranking.json`，找出你排第一但人没选的 clip，以及人写的 note。
2. 把原因归纳成简短、可检查的规则（写清在哪种体型、哪个时间段看什么）。
3. 和 `library/rubric/` 里已有规则去重后，加到对应类别的文件里；类别没有专门文件就加到 `_default.md`。
4. 告诉人改了哪几条。
