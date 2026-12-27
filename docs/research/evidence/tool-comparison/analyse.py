import json,random,statistics as S
from pathlib import Path
K=json.load(open('judge_key.json')); R=Path('/home/claude/review'); s={}; 
for f,k in K.items():
    j,m=f.split('_')
    rv=json.load(open(R/f/'scores.json'))['reviews']; assert sorted(r['id'] for r in rv)==list('ABCDEFGH')
    for r in rv: s[j,m,k[r['id']]]=r['score']
M=[f'm{i:02d}' for i in range(1,13)]; G=['elm','oak','ash','fir']; mean=S.mean
arm={(m,g):mean(s[j,m,f'{g}_v{v}'] for j in'ab' for v in(0,1)) for m in M for g in G}
best={(m,g):max(mean(s[j,m,f'{g}_v{v}'] for j in 'ab') for v in(0,1)) for m in M for g in G}
def boot(d):
    r=random.Random(1); b=sorted(mean(r.choices(d,k=len(d))) for _ in range(20000)); return f'{mean(d):+.3f} [{b[500]:+.3f}, {b[19499]:+.3f}] win {sum(x>0 for x in d)}/{len(d)}'
print('motion  A1    A2    B     C')
for m in M: print(m,*(f'{arm[m,g]:.3f}' for g in G))
print('mean',*(f'{mean(arm[m,g] for m in M):.3f}' for g in G))
for t,T in(('all',arm),('best-of-2 (exploratory)',best)):
  for n,ms in(('all',M),('targeted',M[:6]),('general',M[6:])):
    A=lambda m:(T[m,'elm']+T[m,'oak'])/2
    print(t,n,'\n B-A ',boot([T[m,'ash']-A(m) for m in ms]),'\n C-B ',boot([T[m,'fir']-T[m,'ash'] for m in ms]),'\n C-A ',boot([T[m,'fir']-A(m) for m in ms]),'\n A1-A2',boot([T[m,'elm']-T[m,'oak'] for m in ms]))
for g in G: print(g,'versions>=.7',sum(mean(s[j,m,f'{g}_v{v}'] for j in'ab')>=.7 for m in M for v in(0,1)),'/24; motions with one>=.7',sum(best[m,g]>=.7 for m in M))
x=[s['a',m,f'{g}_v{v}'] for m in M for g in G for v in(0,1)];y=[s['b',m,f'{g}_v{v}'] for m in M for g in G for v in(0,1)]
print('judge r',S.correlation(x,y),'mean abs diff',mean(abs(p-q) for p,q in zip(x,y)))
w=lambda z:[z[i*8+k]-mean(z[i*8:i*8+8]) for i in range(12) for k in range(8)]
print('within-motion r',S.correlation(w(x),w(y)), 'sd of within-motion',S.pstdev(w([(p+q)/2 for p,q in zip(x,y)])))
json.dump({'|'.join(k):v for k,v in s.items()},open('scores.json','w'),indent=0)
ms=[m for m in M if m not in('m04','m10')]
print('sensitivity without m04,m10: C-B',boot([arm[m,'fir']-arm[m,'ash'] for m in ms]))
for J in 'ab':
    q=lambda m,g:mean(s[J,m,f'{g}_v{v}'] for v in(0,1))
    print('judge',J,'B-A',boot([q(m,'ash')-(q(m,'elm')+q(m,'oak'))/2 for m in M]),'C-B',boot([q(m,'fir')-q(m,'ash') for m in M]))
