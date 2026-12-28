"""统一评审图：render.py <候选名>... → img/<名>_{full,key}.png。两组同一套规则，不用任何一组自己标的命中帧。"""
import sys, json, math
from pathlib import Path
sys.path.insert(0,'/home/claude/auto-generate/src')
from animgen.datatypes import Candidate
from animgen.tools import bodies, box_sheet as bs, motion_ops as mo
D=Path('/home/claude/cmp'); jobs=[]
for name in sys.argv[1:]:
    c=Candidate(**{k:v for k,v in json.loads((D/f'cands/{name}.json').read_text()).items() if k in Candidate.__dataclass_fields__})
    n=c.frames
    P=[mo.fk_frame(c,i) for i in range(n)]; J=[j for j in P[0] if j!='HumanoidRootPart']
    s=[sum(math.dist(P[i][j][1],P[i+1][j][1]) for j in J) for i in range(n-1)]
    a=max(range(0,n-30),key=lambda i:sum(s[i:i+30])); key=list(range(a,a+31,2))   # 动得最多的 31 帧，隔帧
    d=bodies.load('Masculine')
    for k,ks in (('full',[round(i*(n-1)/15) for i in range(16)]),('key',key)):
        jobs.append({"out":str(D/f'img/{name}_{k}.png'),"frames":bodies.fit(c,'Masculine',ks),"sizes":{"HumanoidRootPart":[1,1,1],**d["sizes"]},"ground":bodies.ground('Masculine'),"turns":[-28.0,-90.0,90.0],"shapes":{p:{"around":12,"verts":bodies.surface('Masculine',p)} for p in d["outline"]}})
bs._run(jobs,D/f'img/_{sys.argv[1]}',None); print('ok',len(jobs))
