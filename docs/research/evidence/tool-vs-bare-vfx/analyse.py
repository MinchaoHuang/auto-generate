"""python3 analyse.py：用 judge_key.json 和 reviews.json 重算结果。"""
import json,random,statistics as S
from pathlib import Path
D=Path(__file__).parent; K=json.load(open(D/'judge_key.json')); rv=json.load(open(D/'reviews.json')); s={}
for f,k in K.items():
    j,m=f.split('_'); assert sorted(r['id'] for r in rv[f])==sorted(k)
    for r in rv[f]: s[m,k[r['id']],j]=r['score']
M=[f's{i}' for i in range(1,7)]
def q(m,v):
    if (m,v,'a') not in s: v=v.replace('final','first') # 第一版就过线，没改
    return (s[m,v,'a']+s[m,v,'b'])/2
def boot(d):
    r=random.Random(1); b=sorted(S.mean(r.choices(d,k=len(d))) for _ in range(20000)); return f'{S.mean(d):+.3f} [{b[500]:+.3f}, {b[19499]:+.3f}] win {sum(x>1e-9 for x in d)}/{len(d)}'
V=['tool_first','tool_final','bare_first','bare_final']; print('    ',*V)
for m in M: print(m,*(f'{q(m,v):.3f}     ' for v in V))
c={v:[q(m,v) for m in M] for v in V}; print('mean',*(f'{S.mean(c[v]):.3f}     ' for v in V)); print('>=.7',*(sum(x>=.7-1e-9 for x in c[v]) for v in V))
for a,b in [('tool_final','bare_final'),('tool_first','bare_first'),('tool_final','tool_first'),('bare_final','bare_first')]: print(a,'-',b,boot([x-y for x,y in zip(c[a],c[b])]))
for j in 'ab': print('judge',j,'tool_final - bare_final %+.3f'%S.mean(s.get((m,'tool_final',j),s.get((m,'tool_first',j)))-s[m,'bare_final',j] for m in M))
x=[v for (m,k,j),v in s.items() if j=='a']; y=[s[m,k,'b'] for (m,k,j) in s if j=='a']; print('judge mean abs diff %.3f r %.2f'%(S.mean(abs(a-b) for a,b in zip(x,y)),S.correlation(x,y)))
