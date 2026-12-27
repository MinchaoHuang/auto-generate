import sys,json,math
sys.path.insert(0,'/home/claude/w/fir/src')
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo
for g in('elm','oak','ash','fir'):
  for v in(0,1):
    d=json.load(open(f'/home/claude/cmp/cands/m06_{g}_v{v}.json')); c=Candidate(**{k:x for k,x in d.items() if k not in('ok','hit','n','errs')})
    F=[mo.fk_frame(c,i) for i in range(c.frames)]
    yaw=[];a0=0
    for f in F:
        R,p=f['LowerTorso']; r=[list(x) for x in R]; a=math.atan2(r[0][2],r[2][2])
        yaw.append(a if not yaw else yaw[-1]+(a-yaw[-1]+math.pi)%(2*math.pi)-math.pi)
    t=[abs(y-yaw[0]) for y in yaw]; i0=next(i for i,x in enumerate(t) if x>math.radians(25)); i1=next((i for i,x in enumerate(t) if x>math.radians(335)),None)
    if i1 is None: print(g,v,'max turn',math.degrees(max(t))); continue
    toe=[]
    for f in F[i0:i1+1]:
        R,p=f['LeftFoot']; loc=(0,-.1,-.45); toe.append([p[k]+sum(R[k][j]*loc[j] for j in range(3)) for k in(0,2)])
    print(g,v,'frames',i0,i1,'forefoot spread %.2f stud'%max(math.dist(a,b) for a in toe for b in toe))
