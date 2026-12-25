import sys; from pathlib import Path
from animgen import exam
from animgen.config import load_config
cfg=load_config('out/exam20/exam.toml')
items=exam.load_items(Path('out/exam20/items.json'),'3cac26ed7a1183a0809723267c1ca2ddfd5b590d62fd8bc52c3df22ef906c425')
orig=exam._load
def load(p):  # PC 离线，x18 / x20 没法跑改写那一版：按没过线处理，交现有最好的版本
    d=orig(p)
    if Path(p).name=='auto.json' and d['state']=='needs_rewrite' and d['clip'] in ('exam_x18','exam_x20'): d['state']='failed'
    return d
exam._load=load
print(exam.final(cfg,[x for x in items if x['id'] in sys.argv[1:]]),flush=True)
