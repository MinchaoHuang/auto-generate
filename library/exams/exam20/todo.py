"""列出等评审、等改写的任务。"""
import json, glob; from pathlib import Path
R=Path('out/exam20'); st={}
for p in sorted(R.glob('exam_x*/auto.json')):
    s=json.loads(p.read_text()); i=p.parent.name[5:]; st.setdefault(s['state'],[]).append(i)
    if s['state']=='needs_review':
        for t,j in zip(s['review_tasks'],'ab'):
            if not (Path(t).parent/f'reviews_{j}.json').exists(): print('REVIEW',j,Path(t).relative_to(Path.cwd()) if Path(t).is_absolute() else t)
    if s['state']=='needs_rewrite' and not (R/f'_exam/ready/{i}.rw').exists(): print('REWRITE',s['rewrite_task'])
for p in sorted(R.glob('examc_x*/pick/task.md')):
    for j in 'ab':
        if not (p.parent/f'reviews_{j}.json').exists(): print('PICK',j,p)
print(st); print('ready',sorted(x.name for x in (R/'_exam/ready').iterdir())); print('control captured',len(list(R.glob('examc_x*/pick/task.md'))))
