"""新动作考试：同一批没见过的句子，两组各做一遍，匿名混在一起打分，量出这套流程把模型放大了多少。

  实验组（full）   完整流程：策划写 spec（分段、关键姿势）→ 6 个候选 → 质检、体型修正 → 评审 → 自动返工 / 改写。
  对照组（plain）  没看过本仓库的子代理只拿到句子和“Kimodo 是个文本生成动作的模型”，直接写一句 prompt 和时长。
                   不写关键姿势、不分段，不套力度层，不修手臂、脚、跳变，不按体型对齐接触，不返工。R15 重定向和落地高度两组相同（不然没法放进 Roblox 看）。

终评每句最多 4 个版本，放进同一轮，两个没评过的评审打分，用来把几种来源的好处拆开：
  plain_one    对照组第 0 个样本（事先定好，不挑）：只用模型、只生成一次
  plain_best   对照组 6 个里评审挑出的最好一个：只多抽几次签
  full_first   实验组第一版 6 个里的最好一个：抽签次数和 plain_best 一样，差距就是策划 + 修饰的作用
  full_final   实验组走完返工后的最终版（没过线的也交最好的那个）：和 full_first 的差距是自动返工的作用（它用的候选更多，报告里列出个数）
终评的图不带特效，任务里只有原句、时长和图，不给硬指标、分段这些会露馅的信息；循环动作两组都从同一个机位拍。

用法：animgen exam <步骤> <考题.json> --sha <封存时的 sha256>
  brief     写对照组和策划的任务说明（这一步才第一次打开考题）
  control   对照组：读 control_prompts.json，生成、截帧，写挑选任务（评审后 plain_best 才定得下来）
  final     两组都做完后：写终评任务
  report    成绩单
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
import shutil
from pathlib import Path
from typing import Any

from animgen import rework, steps
from animgen.config import Config
from animgen.datatypes import Candidate, MotionSpec

N = 6  # 两组第一版都是 6 个候选
ARMS = ("plain_one", "plain_best", "full_first", "full_final")
BODIES = ["Masculine", "Feminine", "Block"]


def load_items(path: Path, sha: str) -> list[dict[str, Any]]:
    raw = Path(path).read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha:
        raise SystemExit(f"考题文件和封存时不一致：{got}")
    return json.loads(raw)["items"]


def _dir(cfg: Config) -> Path:
    d = cfg.resolve("out_dir") / "_exam"
    d.mkdir(parents=True, exist_ok=True)
    return d


def full_clip(item: dict[str, Any]) -> str:
    return f"exam_{item['id']}"


def plain_clip(item: dict[str, Any]) -> str:
    return f"examc_{item['id']}"


# ------------------------------------------------------------------ 任务说明
def brief(cfg: Config, items: list[dict[str, Any]]) -> list[str]:
    d = _dir(cfg)
    out = d / "control_prompts.json"
    c = d / "control_task.md"
    c.write_text("\n".join([
        "# 给文本生成动作模型写提示词", "",
        "Kimodo 是一个文本生成人体动作的模型：输入一句英文描述和时长（最长 10 秒），输出一段单人动作。",
        "下面每个需求各写一条英文 prompt 和时长（秒），让生成的动作尽量符合需求、好看，能直接用在游戏里。",
        "只凭你自己的判断写。**不要看任何代码仓库、技能说明或别的文件**，不要联网。", "",
        *[f"- {x['id']}（{'要循环播放' if x.get('loop') else '播放一次'}）：{x['request']}" for x in items], "",
        f"把结果写进 `{out}`：", "", '{"x01": {"prompt": "A person ...", "duration": 3.0}, ...}', ""]), encoding="utf-8")
    p = d / "planner_items.json"
    steps._dump(p, [{**x, "clip": full_clip(x), "spec": f"library/specs/{full_clip(x)}.json"} for x in items])
    return [str(c), str(p)]


# ------------------------------------------------------------------ 对照组
def plain_spec(item: dict[str, Any], prompt: str, duration: float) -> MotionSpec:
    dur = min(10.0, max(1.0, float(duration)))
    return MotionSpec.from_dict({
        "clip": plain_clip(item), "category": item["category"], "request": item["request"], "text": item["request"], "router_hint": "kimodo",
        "fps": 30, "frames": round(dur * 30), "start_pose": None, "end_pose": None, "n_candidates": N, "test_bodies": BODIES,
        "kimodo": {"prompt": prompt, "duration": dur}, "force": {"mode": "off"},
        "conform": {"clear_arms": False, "ground_fix": False, "smooth_flips": False}})


def _plain_studio(cfg: Config):
    from animgen.tools.studio import make_studio

    return make_studio({**cfg.studio, "contact_fit": False})


def _in_place(c: Candidate) -> None:
    """循环动作去掉匀速位移，留在镜头里。开考后加的（2026-12-22）：对照组的走、跑会走出画面，
    而实验组本来就是原地循环，这是拍摄方式造成的差别，不该扣对照组的分。"""
    n = max(1, c.frames - 1)
    a, b = c.root[0], c.root[-1]
    c.root = [[r[0] - (b[0] - a[0]) * f / n, r[1], r[2] - (b[2] - a[2]) * f / n] for f, r in enumerate(c.root)]


def _level_root(c: Candidate, run_dir: Path) -> float:
    """转骨架时"上"取的是静止姿势胯到头的方向，对 Kimodo 骨架歪了约 2.7°，往前走就会越走越高
    （原始数据里脚一直贴地）。实验组的后处理会压回去，对照组没有后处理，这里按真正的竖直方向算高度。
    开考后加的（2026-12-22）。返回最大改动（stud）。"""
    from animgen.tools.mixamo import _world_basis

    C = _world_basis(_load(sorted(run_dir.glob("sample_*.json"))[0])["rest"])
    d = [C[0][1] * r[0] + (C[1][1] - 1) * r[1] + C[2][1] * r[2] for r in c.root]
    c.root = [[r[0], round(r[1] + e, 4), r[2]] for r, e in zip(c.root, d)]
    return max(map(abs, d))


def control(cfg: Config, items: list[dict[str, Any]], verbose: bool = True) -> list[str]:
    from animgen.tools.generators import make_generators
    from animgen.tools.hard_check import hard_check
    from animgen.tools.motion_ops import conform

    d = _dir(cfg)
    prompts = json.loads((d / "control_prompts.json").read_text(encoding="utf-8"))
    miss = [x["id"] for x in items if x["id"] not in prompts]
    if miss:
        raise SystemExit(f"control_prompts.json 漏了 {miss}")
    studio = _plain_studio(cfg)
    gen = make_generators(cfg.generators, studio)["kimodo"]
    tasks = []
    for x in items:
        spec = plain_spec(x, prompts[x["id"]]["prompt"], prompts[x["id"]]["duration"])
        out = cfg.resolve("out_dir") / spec.clip
        if not (out / "preview.json").exists():
            caps = {}
            for c in [conform(c, spec, {}) for c in gen.generate(spec, N, seed=0)]:
                _level_root(c, cfg.resolve("library_dir") / "kimodo_runs" / spec.clip / "r0")
                if x.get("loop"):
                    _in_place(c)
                steps._dump(out / "candidates" / f"{c.id}.json", c.to_dict())
                caps[c.id] = steps._capture_one(studio, c, spec, out, int(cfg.pipeline.get("frames_per_body", 6)),
                                                hard_check(c, spec, cfg.hard_check, cfg.resolve("library_dir")))
            steps._dump(out / "preview.json", {"clip": spec.clip, "spec": spec.to_dict(), "candidates": caps})
            if verbose:
                print("[exam]", spec.clip, len(caps), flush=True)
        tasks += blind_round(cfg, x, out / "pick", {cid: _caps(cfg, spec.clip, cid) for cid in _load(out / "preview.json")["candidates"]})
    return tasks


# ------------------------------------------------------------------ 匿名评审
def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _caps(cfg: Config, clip: str, cid: str, attempt: int | None = None) -> dict[str, Any]:
    """一个候选的联系表和时长。attempt 给出时去归档的那一版里找。"""
    out = cfg.resolve("out_dir") / clip
    base = out / f"attempt{attempt}" if attempt is not None and (out / f"attempt{attempt}").exists() else out
    c = json.loads(json.dumps(_load(base / "preview.json")["candidates"][cid]).replace(str(out / "captures"), str(base / "captures")))
    return {**c, "candidate_file": str(base / "candidates" / f"{cid}.json")}


def _same_camera(cfg: Config, caps: dict[str, Any], tag: str, clip: str) -> dict[str, Any]:
    """实验组的循环动作平时从侧面拍；终评要和对照组同一个机位，重拍一遍。"""
    cand = Candidate(**_load(Path(caps["candidate_file"])))
    if not cand.meta.get("loop"):
        return caps
    from animgen.tools.hard_check import hard_check
    from animgen.tools.studio import make_studio

    out = cfg.resolve("out_dir") / clip
    c = copy.deepcopy(cand)
    c.meta.pop("loop")
    c.id = f"{cand.id}_{tag}"
    spec = MotionSpec.from_dict({**_load(Path(caps["candidate_file"]).parents[1] / "preview.json")["spec"], "loop": False})
    return steps._capture_one(make_studio(cfg.studio), c, spec, out / "final_loop", int(cfg.pipeline.get("frames_per_body", 6)),
                              hard_check(c, spec, cfg.hard_check, cfg.resolve("library_dir")))


def blind_round(cfg: Config, item: dict[str, Any], d: Path, caps: dict[str, dict[str, Any]]) -> list[str]:
    from animgen.tools.library import Library

    if d.exists():
        shutil.rmtree(d)
    (d / "frames").mkdir(parents=True)
    order = sorted(caps)
    random.Random(f"{item['id']}-{d.name}").shuffle(order)
    key = {chr(65 + i): x for i, x in enumerate(order)}
    steps._dump(d / "key.json", key)
    lines = [f"# 盲评：{item['id']}", "", f"需求原句：**{item['request']}**（{'循环播放' if item.get('loop') else '播放一次'}）", "",
             "每个版本一张联系表：每行一种体型（" + "、".join(BODIES) + "），从左到右是时间，首帧到末帧均匀取样。", ""]
    for a, x in key.items():
        c = caps[x]
        if c.get("sheet"):
            shutil.copy(c["sheet"], d / f"{a}_sheet.png")
        for ps in c["frames"].values():
            for p in ps:
                shutil.copy(p, d / "frames" / f"{a}_{Path(p).name}")
        lines += [f"## {a}", f"- 时长 {c['duration_s']} 秒", f"- 图：{d / f'{a}_sheet.png'}", ""]
    lines += ["## 评分标准", "", Library(cfg.resolve("library_dir")).rubric("_default"), "",
              "0.7 = 可以直接放进游戏；0.5 = 看得懂但有明显毛病；0.3 = 看不出在做需求里的动作。", "",
              "## 输出", "", f"只看上面的图和 `{d / 'frames'}` 里的单帧原图，独立打分。不要看 `key.json`、别人的评审和其他文件，不要猜各版本的来历。",
              f"评审 a 写 `{d / 'reviews_a.json'}`，评审 b 写 `{d / 'reviews_b.json'}`（派你的人会说你是哪个）：", "",
              '{"reviews": [{"candidate_id": "A", "score": 0.0, "notes": ["一两句理由"]}]}', ""]
    (d / "task.md").write_text("\n".join(lines), encoding="utf-8")
    return [str(d / "task.md")]


def read_blind(d: Path) -> dict[str, float] | None:
    key = _load(d / "key.json")
    got: dict[str, list[float]] = {x: [] for x in key.values()}
    for j in rework.JUDGES:
        p = d / f"reviews_{j}.json"
        if not p.exists():
            return None
        rs = {r["candidate_id"]: float(r["score"]) for r in _load(p)["reviews"]}
        if set(rs) != set(key):
            raise SystemExit(f"{p} 的候选对不上：{sorted(rs)} / {sorted(key)}")
        for a, x in key.items():
            got[x].append(rs[a])
    return {x: round(sum(v) / len(v), 4) for x, v in got.items()}


# ------------------------------------------------------------------ 终评
def arms_of(cfg: Config, item: dict[str, Any]) -> dict[str, tuple[str, str, int | None]]:
    """每个版本是哪个候选：(clip, 候选 id, 第几版)。"""
    root = cfg.resolve("out_dir")
    pc, fc = plain_clip(item), full_clip(item)
    pick = read_blind(root / pc / "pick")
    if pick is None:
        raise SystemExit(f"{pc} 的挑选评审还没做完")
    st = _load(root / fc / "auto.json")
    if st["state"] not in ("needs_vfx", "done", "failed"):
        raise SystemExit(f"{fc} 还没跑完：{st['state']}")
    first, final = rework._first_and_final(st)
    res: dict[str, tuple[str, str, int | None]] = {
        "plain_one": (pc, f"{pc}_r0_c0", None), "plain_best": (pc, max(sorted(pick), key=lambda c: pick[c]), None)}
    for arm, x in (("full_first", first), ("full_final", final)):
        if x:
            res[arm] = (fc, x[1], x[0])
    return res


def final(cfg: Config, items: list[dict[str, Any]]) -> list[str]:
    d = _dir(cfg) / "final"
    tasks = []
    for x in items:
        arms = arms_of(cfg, x)
        uniq = {f"{clip}|{cid}|{att}": (clip, cid, att) for clip, cid, att in arms.values()}  # 两个版本是同一个候选时只评一次
        caps = {k: _same_camera(cfg, _caps(cfg, *v), f"v{v[2]}", v[0]) for k, v in uniq.items()}
        tasks += blind_round(cfg, x, d / x["id"], caps)
        steps._dump(d / x["id"] / "arms.json", {a: "|".join(map(str, v)) for a, v in arms.items()})
    return tasks


def _made(cfg: Config, item: dict[str, Any]) -> int:
    """实验组这句一共用了多少个候选（生成的 + 修出来的）。"""
    out = cfg.resolve("out_dir") / full_clip(item)
    return sum(len(list(p.glob("*.json"))) for p in [out / "candidates", *out.glob("attempt*/candidates")])


def report(cfg: Config, items: list[dict[str, Any]], line: float) -> dict[str, Any]:
    rows, waiting = [], []
    for x in items:
        d = _dir(cfg) / "final" / x["id"]
        sc = read_blind(d) if (d / "key.json").exists() else None
        if sc is None:
            waiting.append(x["id"])
            continue
        arms = _load(d / "arms.json")
        # 实验组一个候选都没有（全被硬指标淘汰）时按 0 分算，不从分母里去掉
        rows.append({"id": x["id"], "category": x["category"], "candidates_full": _made(cfg, x),
                     **{a: sc[arms[a]] if a in arms else 0.0 for a in ARMS}})
    n = len(rows)
    if not n:
        return {"total": 0, "waiting": waiting}
    gap = lambda a, b: _gap([r[a] - r[b] for r in rows])  # noqa: E731
    return {"total": n, "waiting": waiting, "line": line,
            "pass": {a: sum(r[a] >= line for r in rows) for a in ARMS},
            "mean": {a: round(sum(r[a] for r in rows) / n, 3) for a in ARMS},
            "gap": {"整套流程（full_final - plain_one）": gap("full_final", "plain_one"),
                    "只多抽签（plain_best - plain_one）": gap("plain_best", "plain_one"),
                    "策划和修饰，抽签次数相同（full_first - plain_best）": gap("full_first", "plain_best"),
                    "自动返工（full_final - full_first）": gap("full_final", "full_first")},
            "candidates": {"plain_one": 1, "plain_best": N, "full_first": N,
                           "full_final": round(sum(r["candidates_full"] for r in rows) / n, 1)},
            "rows": rows}


def _gap(d: list[float]) -> dict[str, Any]:
    """平均差、95% 自助区间、赢 / 输的句数。"""
    rng = random.Random(0)
    bs = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(2000))
    return {"mean": round(sum(d) / len(d), 3), "ci95": [round(bs[50], 3), round(bs[1949], 3)],
            "better": sum(x > 0.02 for x in d), "worse": sum(x < -0.02 for x in d)}
