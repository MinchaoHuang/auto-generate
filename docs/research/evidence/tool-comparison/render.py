"""统一评审图：fir 的渲染代码，所有组同一套。render.py <文件通配>... → cmp/img/<名>_{full,key}.png"""
import sys, json, math, glob
from pathlib import Path
sys.path.insert(0,'/home/claude/w/fir/src')
from animgen.datatypes import Candidate
from animgen.tools import bodies, box_sheet as bs, motion_ops as mo
O=Path('/home/claude/cmp/img'); O.mkdir(exist_ok=True)
fs=sorted(f for g in sys.argv[1:] for f in glob.glob(f'/home/claude/cmp/cands/{g}.json'))
jobs=[]
for f in fs:
    d=json.loads(Path(f).read_text()); hit=d['hit']; name=Path(f).stem
    c=Candidate(**{k:v for k,v in d.items() if k not in('ok','hit','n','errs')})
    n=c.frames; combat=name[:3] in ('m01','m02','m03','m04','m05','m07','m08')
    if combat: a=max(0,min(n-16,hit-9)); key=list(range(a,a+16))          # 命中前 9 帧到后 6 帧，逐帧
    else:                                                                  # 动得最多的 31 帧，隔一帧
        P=[mo.fk_frame(c,i) for i in range(n)]; J=[j for j in P[0] if j!='HumanoidRootPart']
        s=[sum(math.dist(P[i][j][1],P[i+1][j][1]) for j in J) for i in range(n-1)]
        a=max(range(0,n-30),key=lambda i:sum(s[i:i+30])); key=list(range(a,a+31,2))
    d=bodies.load('Masculine')
    for k,ks in (('full',[round(i*(n-1)/15) for i in range(16)]),('key',key)):
        jobs.append({"out":str(O/f'{name}_{k}.png'),"frames":bodies.fit(c,'Masculine',ks),"sizes":{"HumanoidRootPart":[1,1,1],**d["sizes"]},"ground":bodies.ground('Masculine'),"turns":[-28.0,-90.0,90.0],"shapes":{p:{"around":12,"verts":bodies.surface('Masculine',p)} for p in d["outline"]}})
    if len(jobs)>=16: bs._run(jobs,O/f'_{name}',None); jobs=[]
if jobs: bs._run(jobs,O/f'_{name}',None)
print('ok',len(fs))
