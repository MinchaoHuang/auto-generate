import json,random,shutil
from pathlib import Path
R=Path('/home/claude/review'); shutil.rmtree(R,ignore_errors=True); R.mkdir()
T=json.load(open('topics.json')); print(type(T), str(T)[:200])
req={}
def walk(x):
    if isinstance(x,dict):
        if 'id' in x: req[x['id']]=next(x[k] for k in('text','request','sentence') if k in x)
        else:
            for k,v in x.items():
                if k[:1]=='m' and k[1:].isdigit(): req[k]=v if isinstance(v,str) else v['request']
                else: walk(v)
    elif isinstance(x,list): [walk(i) for i in x]
walk(T); assert len(req)==12,req
rnd=random.Random(20261227); key={}
for i in range(1,13):
    m=f'm{i:02d}'
    for j in 'ab':
        d=R/f'{j}_{m}'; d.mkdir()
        vs=[f'{a}_v{v}' for a in('elm','oak','ash','fir') for v in(0,1)]; rnd.shuffle(vs)
        key[f'{j}_{m}']=dict(zip('ABCDEFGH',vs))
        for L,v in zip('ABCDEFGH',vs):
            for k in('full','key'): shutil.copy(f'img/{m}_{v}_{k}.png',d/f'{L}_{k}.png')
        (d/'request.md').write_text(req[m]+'\n')
json.dump(key,open('judge_key.json','w'),indent=1)
