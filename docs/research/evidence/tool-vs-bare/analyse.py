import json,random,statistics as S,sys
from pathlib import Path
D=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
K=json.load(open(D/'judge_key.json')); rv=json.load(open(D/'reviews.json')); s={}
for f,k in K.items():
    j,m=f.split('_'); assert sorted(r['id'] for r in rv[f])==sorted(k)
    for r in rv[f]: s[m,k[r['id']],j]=r['score']
M=[f's{i}' for i in range(1,7)]; q=lambda m,v:(s[m,v,'a']+s[m,v,'b'])/2
fin=lambda m:q(m,'final' if (m,'final','a') in s else 'first')
def boot(d):
    r=random.Random(1); b=sorted(S.mean(r.choices(d,k=len(d))) for _ in range(20000)); return f'{S.mean(d):+.3f} [{b[500]:+.3f}, {b[19499]:+.3f}] win {sum(x>1e-9 for x in d)}/{len(d)}'
print('     bare0 bare1 first final | judge a / b per version')
for m in M: print(m,*(f'{x:.3f}' for x in(q(m,'bare0'),q(m,'bare1'),q(m,'first'),fin(m))),{v:(s[m,v,'a'],s[m,v,'b']) for (mm,v,j) in s if mm==m and j=='a'})
avg=[(q(m,'bare0')+q(m,'bare1'))/2 for m in M]; best=[max(q(m,'bare0'),q(m,'bare1')) for m in M]; F=[fin(m) for m in M]; f1=[q(m,'first') for m in M]
print('means bare avg %.3f bare best %.3f tool first %.3f tool final %.3f'%tuple(map(S.mean,(avg,best,f1,F))))
print('final-bare avg ',boot([a-b for a,b in zip(F,avg)])); print('final-bare best',boot([a-b for a,b in zip(F,best)])); print('first-bare avg ',boot([a-b for a,b in zip(f1,avg)]))
print('>=0.7: bare versions',sum(q(m,v)>=.7-1e-9 for m in M for v in('bare0','bare1')),'/12; bare best',sum(x>=.7-1e-9 for x in best),'/6; tool first',sum(x>=.7-1e-9 for x in f1),'tool final',sum(x>=.7-1e-9 for x in F),'/6')
x=[v for (m,k,j),v in s.items() if j=='a']; y=[s[m,k,'b'] for (m,k,j) in s if j=='a']; print('judge mean abs diff %.3f r %.2f'%(S.mean(abs(a-b) for a,b in zip(x,y)),S.correlation(x,y)))
