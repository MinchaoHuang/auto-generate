"""考试调度：PC 队列和 Studio 都不空转。只负责跑命令，不改流程。
gen 线程：提示词 / spec 一就绪就排进 PC；主循环独占 Studio，先推进评审完的，再截新到的，最后截对照组。"""
import json, subprocess, sys, time, shutil, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from animgen import exam
from animgen.config import load_config
from animgen.datatypes import MotionSpec
from animgen.tools.generators import make_generators
R = Path('out/exam20'); E = R/'_exam'; READY = E/'ready'; CFG = str(R/'exam.toml')
SHA = '3cac26ed7a1183a0809723267c1ca2ddfd5b590d62fd8bc52c3df22ef906c425'
cfg = load_config(R/'exam.toml'); items = {x['id']: x for x in exam.load_items(R/'items.json', SHA)}
pool = ThreadPoolExecutor(12); jobs = {}; retry = {}
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def gen(spec, seed): return len(make_generators(cfg.generators, None)['kimodo'].generate(spec, spec.n_candidates, seed=seed))
def want(key, f):
    j = jobs.get(key)
    if j is None: jobs[key] = pool.submit(f); log('queue', key); return False
    if not j.done(): return False
    if j.exception():
        retry[key] = retry.get(key, 0) + 1
        if retry[key] <= 3: log('gen error', key, repr(j.exception())[:300]); jobs[key] = pool.submit(f)
        return False
    return True
def cli(*a, name):
    t = time.time()
    with open(R/'logs'/f'{name}.log', 'a') as fh: rc = subprocess.run([sys.executable, '-m', 'animgen', '--config', CFG, *a], stdout=fh, stderr=subprocess.STDOUT).returncode
    if rc: time.sleep(30)
    log('done', name, 'rc', rc, round(time.time()-t), 's'); return rc
def auto(x):
    p = R/exam.full_clip(x)/'auto.json'; return json.loads(p.read_text()) if p.exists() else None
def both(st): return all((Path(t).parent/f'reviews_{j}.json').exists() for t, j in zip(st['review_tasks'], 'ab'))
def step():
    prompts = json.loads((E/'control_prompts.json').read_text()) if (READY/'control').exists() else {}
    adv, new, ctl, open_ = [], [], [], 0
    for i, x in items.items():
        st = auto(x); sp = f'library/specs/{exam.full_clip(x)}.json'
        if st is None:
            open_ += 1
            if (READY/i).exists():
                s = MotionSpec.from_dict(json.loads(Path(sp).read_text()))
                if want(('full', i, 0), lambda s=s: gen(s, 0)): new.append((i, sp))
        elif st['state'] == 'needs_review':
            open_ += 1
            if both(st): adv.append((i, x))
        elif st['state'] == 'needs_rewrite':
            open_ += 1
            if (READY/f'{i}.rw').exists():
                s = MotionSpec.from_dict(json.loads(Path(sp).read_text()))
                if want(('full', i, 1), lambda s=s, k=st['seed']+1: gen(s, k)): adv.append((i, x))
        c = R/exam.plain_clip(x)
        if not (c/'pick'/'task.md').exists():
            open_ += 1
            if i in prompts:
                s = exam.plain_spec(x, prompts[i]['prompt'], prompts[i]['duration'])
                if want(('plain', i), lambda s=s: gen(s, 0)): ctl.append(x)
    if adv: i, x = adv[0]; cli('auto', 'next', exam.full_clip(x), name=f'next_{i}'); return True, open_
    if new:
        i, sp = new[0]; cli('auto', 'start', sp, '--seed', '0', name=f'start_{i}'); st = auto(items[i]) or {}
        if str(st.get('reason') or '').startswith('出候选出错'):
            log('INFRA', i, st['reason'][:300]); retry[i] = retry.get(i, 0) + 1
            if retry[i] <= 2: shutil.rmtree(R/exam.full_clip(items[i]))
        return True, open_
    if ctl:
        t = time.time(); x = ctl[0]
        try: exam.control(cfg, [x], verbose=False)
        except Exception:
            retry['c'+x['id']] = retry.get('c'+x['id'], 0) + 1; log('control error', x['id'], traceback.format_exc()[-400:]); time.sleep(20)
        log('control', x['id'], round(time.time()-t), 's'); return True, open_
    return False, open_
(R/'logs').mkdir(exist_ok=True)
while True:
    try: did, n = step()
    except Exception: log('step error', traceback.format_exc()[-600:]); did, n = False, 1
    if n == 0: log('ALL DONE'); break
    if not did: time.sleep(5)
