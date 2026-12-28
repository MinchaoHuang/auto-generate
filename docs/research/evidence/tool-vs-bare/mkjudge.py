import json,random,shutil
from pathlib import Path
R=Path('/home/claude/review'); R.mkdir(); T=json.load(open('/tmp/topics.json')); rnd=random.Random(20261228); key={}
for i in range(1,7):
    vs=['bare0','bare1','first']+(['final'] if i==5 else []); prev=None
    for j in 'ab':
        while True:
            rnd.shuffle(vs)
            if vs!=prev: break
        prev=list(vs); d=R/f'{j}_s{i}'; d.mkdir(); key[d.name]=dict(zip('ABCD',vs))
        for L,v in key[d.name].items():
            for k in('full','key'): shutil.copy(f'img/s{i}_{v}_{k}.png',d/f'{L}_{k}.png')
        (d/'request.md').write_text(T[f's{i}']+'\n')
json.dump(key,open('judge_key.json','w'),indent=1)
