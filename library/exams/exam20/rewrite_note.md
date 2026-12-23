先读 agents/animgen-rework-planner.md，按它当策划，做改写任务。任务文件：out/exam20/exam_<id>/rewrite_task.md（<id> 由派你的人给）。
- 直接改 task 里写明的 spec 文件，clip 和 request 不变，跑 pose check 到没有问题。
- 每改好一条、不再改动时 `touch out/exam20/_exam/ready/<id>.rw`，后面的机器会马上拿去生成，之后不要再改那个 spec。
- 命令用 `PYTHONPATH=src python3 -m animgen ...`。临时脚本放 out/exam20/tmp_<id>/，用完删掉。
- 不看别的动作的 spec、library/kimodo_runs 和 out/ 里别的东西。不改代码、不用 git、不动 Studio、不自己生成。报告只要一两句话。
