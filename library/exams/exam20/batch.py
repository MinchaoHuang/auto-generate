"""把还没派出去的评审任务写成清单 batches/NN_a.md、NN_b.md（b 倒序），打印编号。batch.py [每批最多几份]"""
import subprocess,sys; from pathlib import Path
B=Path('out/exam20/batches'); done=''.join(p.read_text() for p in B.glob('*.md')); cap=int(sys.argv[1]) if len(sys.argv)>1 else 4
t={'a':[],'b':[]}
for l in subprocess.run([sys.executable,'out/exam20/todo.py'],capture_output=True,text=True).stdout.splitlines():
    w=l.split()
    if w and w[0] in('REVIEW','PICK'):
        import os; tag=f"{w[2]} （写 reviews_{w[1]}.json）#{int(os.path.getmtime(w[2]))}"
        if tag not in done: t[w[1]].append(tag)
rew=[l for l in t['a']]
n=len(list(B.glob('*_a.md')))
for k in range(0,len(t['a']),cap):
    n+=1; (B/f'{n:02d}_a.md').write_text('\n'.join(t['a'][k:k+cap])+'\n'); (B/f'{n:02d}_b.md').write_text('\n'.join(t['b'][k:k+cap][::-1])+'\n'); print(f'{n:02d}',[x.split('/')[2]+'/'+x.split('/')[-2] for x in t['a'][k:k+cap]])
