"""mkjudge.py <shots1> <shots2> <输出目录>：把每句的 4 版截图匿名打乱成评审文件夹（文件名统一成 front_000 / game_000）。"""
import json,random,shutil,sys
from pathlib import Path
S={'first':Path(sys.argv[1]),'final':Path(sys.argv[2])}; R=Path(sys.argv[3]); R.mkdir(); H=Path(__file__).parent
T=json.load(open(H/'topics.json')); rnd=random.Random(20261228); key={}
for i in range(1,7):
    vs=[f'{a}_{v}' for a in('tool','bare') for v in('first','final') if (S[v]/f's{i}_{a}').exists()]; prev=None
    for j in 'ab':
        while True:
            rnd.shuffle(vs)
            if vs!=prev: break
        prev=list(vs); d=R/f'{j}_s{i}'; d.mkdir(); key[d.name]=dict(zip('ABCD',vs))
        for L,v in key[d.name].items():
            a,w=v.split('_'); src=S[w]/f's{i}_{a}'; (d/L).mkdir(); shutil.copy(src/'sheet.png',d/f'{L}_sheet.png')
            for p in src.glob('*.jpg'): shutil.copy(p,d/L/f"{'game' if '_game_' in p.name else 'front'}_{p.stem[-3:]}.jpg")
        (d/'request.md').write_text(T[f's{i}']+'\n')
json.dump(key,open(H/'judge_key.json','w'),indent=1)
