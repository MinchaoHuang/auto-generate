# wait.sh <派出去还没回的任务数> <想等到的新任务数> : 最多等 580 秒
cd /Users/max/Documents/GitHub/auto-generate/.worktrees/auto-rework
for i in $(seq 58); do n=$(python3 out/exam20/todo.py | grep -c "^REVIEW\|^REWRITE\|^PICK"); [ $n -ge $(($1+$2)) ] && break; sleep 10; done
date; grep -v 已提交 out/exam20/drive.log | grep -v queue | tail -4; python3 out/exam20/todo.py | grep -v ^ready
