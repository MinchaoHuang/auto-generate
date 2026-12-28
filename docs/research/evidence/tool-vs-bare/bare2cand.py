import json,math,sys
sys.path.insert(0,'/home/claude/auto-generate/src')
from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo
rows=[]
for s in range(1,7):
  for v in (0,1):
    d=json.load(open(f'/home/claude/bare/s{s}/v{v}.json')); n=d['frames']; R=d['rotations_deg']
    assert d['fps']==30 and set(R)==set(r15.JOINTS) and all(len(x)==n for x in R.values()) and len(d['root'])==n,(s,v)
    c=Candidate(f's{s}_bare{v}','bare','R15',30,n,{j:[[math.radians(a) for a in e] for e in x] for j,x in R.items()},d['root'])
    c.foot_pos=mo.compute_feet(c)
    json.dump(c.to_dict(),open(f'/home/claude/cmp/cands/{c.id}.json','w')); rows.append((c.id,n))
print(rows)
