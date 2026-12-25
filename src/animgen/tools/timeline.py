"""多段描述时间轴：一个动作按时间分段写 prompt（spec.kimodo.segments），以及给评审看的分段对照。

Kimodo 原生支持（2026-12-21 读源码确认，github.com/nv-tlabs/kimodo 的 kimodo/model/kimodo_model.py `_multiprompt`）：
  model(prompts=[p1, p2, ...], num_frames=[n1, n2, ...], multi_prompt=True, num_transition_frames=5, num_samples=k)
  - 每段一次独立的扩散生成；从第 2 段起，前 5 帧用上一段末尾 5 帧做全身 + 手脚约束，再线性混合，所以段间连续；
  - 总长 = n1 + n2 + ...（混合帧不吃掉长度）；
  - constraint_lst 的帧号是整段的全局帧号，按段裁剪平移后交给各段；
  - 10 秒上限按单次生成算，也就是每段（加 5 帧过渡）不超过 10 秒。这里保守地要求总长也不超过 10 秒，
    因为 Roblox 动作和评审联系表都按一个短 clip 设计。
  - 注意 num_frames 要给列表、num_samples 要给整数，源码里 int / None 的分支有 bug。

spec 写法（每段 prompt 都要是完整的一句英文，写这一段身体在做什么）：
  "kimodo": {
    "segments": [
      {"label": "windup", "duration": 0.5, "prompt": "A person draws the right arm back ..."},
      {"label": "strike", "duration": 0.8, "prompt": "A person drives the right arm straight forward ..."},
      {"label": "recover", "duration": 0.7, "prompt": "A person lowers the arm and stands relaxed."}
    ],
    "variants": [{"label": "seg_a", "segments": [...]}, {"label": "single", "prompt": "..."}]
  }
第 2 段起每段的前 5 帧被过渡约束占掉、基本不动，所以出手段要写 0.7–0.9 秒（实测 0.4 秒时出手段几乎不动）。
variant 写了 segments 就按分段生成，只写 prompt 就是一句话（两者可以在同一个 spec 里对比）。
"""

from __future__ import annotations

import math
from typing import Any

from animgen.datatypes import Candidate, MotionSpec

FPS = 30
TRANSITION_FRAMES = 5          # Kimodo 默认 num_transition_frames
MIN_SEG_FRAMES = 9             # 0.3 秒；短于过渡帧数的段会被混合吃掉
MAX_TOTAL_S = 10.0             # Kimodo-SOMA-RP 模型卡：最长 10 秒


def seg_frames(duration: float, fps: int = FPS) -> int:
    return int(round(float(duration) * fps))


def normalize(segments: list[dict[str, Any]], fps: int = FPS) -> list[dict[str, Any]]:
    """补上每段的起止帧（全局，含起不含止）。不合法时抛 ValueError。"""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments 要是非空列表")
    out, cur = [], 0
    for i, s in enumerate(segments):
        if not isinstance(s, dict) or not str(s.get("prompt", "")).strip():
            raise ValueError(f"第 {i + 1} 段缺 prompt")
        if "duration" not in s:
            raise ValueError(f"第 {i + 1} 段缺 duration（秒）")
        n = seg_frames(s["duration"], fps)
        if n < MIN_SEG_FRAMES:
            raise ValueError(f"第 {i + 1} 段（{s.get('label', '')}）只有 {n} 帧，至少 {MIN_SEG_FRAMES} 帧（0.3 秒），"
                             f"否则会被段间 {TRANSITION_FRAMES} 帧的混合吃掉")
        out.append({"label": str(s.get("label") or f"seg{i + 1}"), "prompt": str(s["prompt"]).strip(),
                    "duration": round(n / fps, 4), "start": cur, "end": cur + n})
        cur += n
    if cur / fps > MAX_TOTAL_S + 1e-6:
        raise ValueError(f"分段总长 {cur / fps:.2f} 秒，超过 {MAX_TOTAL_S:.0f} 秒")
    return out


def total_frames(segments: list[dict[str, Any]], fps: int = FPS) -> int:
    return sum(seg_frames(s["duration"], fps) for s in segments)


def joined_prompt(segments: list[dict[str, Any]]) -> str:
    """记录用的一行文字：各段 prompt 用 “ | ” 连起来。"""
    return " | ".join(str(s["prompt"]).strip() for s in segments)


def spec_segment_sets(spec: MotionSpec | dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    """spec 里所有分段写法：[(variant 标签或 "default", segments)]。"""
    k = (spec.kimodo if isinstance(spec, MotionSpec) else spec.get("kimodo")) or {}
    res = []
    if k.get("segments"):
        res.append(("default", k["segments"]))
    for v in k.get("variants") or []:
        if v.get("segments"):
            res.append((str(v.get("label", "variant")), v["segments"]))
    return res


def validate_spec(spec: MotionSpec) -> list[str]:
    """检查分段写法：每段合法；分段总长和 spec.frames 对得上（差 1 帧以内），否则 conform 变速会把段界挪走。"""
    errs = []
    k = spec.kimodo or {}
    for label, segs in spec_segment_sets(spec):
        try:
            normalize(segs, spec.fps)
        except ValueError as e:
            errs.append(f"{label}：{e}")
            continue
        n = total_frames(segs, spec.fps)
        if abs(n - spec.frames) > 1:
            errs.append(f"{label}：分段总长 {n} 帧，spec.frames 是 {spec.frames}；改成一致")
    if spec.router_hint == "kimodo" and not k.get("prompt") and not k.get("segments"):
        missing = [v.get("label") for v in k.get("variants") or [] if not v.get("prompt") and not v.get("segments")]
        if not k.get("variants") or missing:
            errs.append("kimodo spec 要写 kimodo.prompt 或 kimodo.segments（每个 variant 也一样）")
    return errs


def retimed(cand: Candidate) -> bool:
    """局部变速版（tempo.py）：帧号和源动作对不上。力度层也写 meta["retime"]，但只记节点，不算在内。"""
    return "old_to_new" in cand.meta.get("retime", {})


def mapped_frame(cand: Candidate, frame: int) -> int:
    """将 conform 后的原始帧号转换到候选自己的时间轴，含末尾开区间边界。"""
    lookup = cand.meta.get("retime", {}).get("old_to_new")
    if lookup and 0 <= frame < cand.frames:
        return lookup[frame]
    return frame


def contact_spans(cand: Candidate, spec: MotionSpec, foot: str) -> list[list[int]] | None:
    spans = spec.contacts.get(foot)
    if spans is None:
        return None
    return [[mapped_frame(cand, a), mapped_frame(cand, b)] for a, b in spans]


def candidate_segments(cand: Candidate) -> list[dict[str, Any]] | None:
    """候选的分段（已换算到 conform 之后的帧号）。没有分段时返回 None。"""
    segs = cand.meta.get("kimodo_segments")
    if not segs:
        return None
    src = int(cand.meta.get("src_frames") or 0)
    win = cand.meta.get("src_window")  # [起始源帧, 结束源帧]，conform / loop 写（和 autofix.to_source_frames 同一口径）
    if win and src:
        s0 = float(win[0])
        length = (float(win[1]) - s0) or 1.0
        scale = (cand.frames - 1) / length
    else:
        s0, scale = 0.0, 1.0
    out = []
    for s in segs:
        a = int(round((s["start"] - s0) * scale))
        b = int(round((s["end"] - s0) * scale))
        a, b = mapped_frame(cand, max(0, a)), mapped_frame(cand, min(cand.frames, b))
        if b > a:
            out.append({**s, "start": a, "end": b})
    return out or None


def segment_at(segs: list[dict[str, Any]], f: int) -> dict[str, Any] | None:
    for s in segs:
        if s["start"] <= f < s["end"]:
            return s
    return segs[-1] if segs and f >= segs[-1]["end"] else None


# ---------------------------------------------------------------- 给评审的 FK 参考
def _dist(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def hands_near_head(cand: Candidate, radius: float = 1.3, below: float = 0.3) -> dict[str, Any]:
    """两只手同时贴着头（离头中心 radius stud 内、且不低于头中心 below stud，R15 头约 1.2 stud 大）的帧占比和最长连续帧数。
    Kimodo 对 fist、chin 一类描述常出“双手抱头”，这个数给评审和对比实验用。高度条件是为了不把下巴前的拳击护架算进去。"""
    from animgen.tools.motion_ops import fk_frame

    def near(hand: list[float], head: list[float]) -> bool:
        return _dist(hand, head) < radius and hand[1] >= head[1] - below

    flags = []
    for f in range(cand.frames):
        p = fk_frame(cand, f)
        head = p["Head"][1]
        flags.append(near(p["RightHand"][1], head) and near(p["LeftHand"][1], head))
    run = best = 0
    for x in flags:
        run = run + 1 if x else 0
        best = max(best, run)
    return {"ratio": round(sum(flags) / max(1, len(flags)), 3), "longest": best}


def reach(cand: Candidate) -> dict[str, Any]:
    """每只手的最远前伸和最高上举（FK，相对 UpperTorso / 头中心，stud），带帧号。

    联系表每行只取 6 帧，出拳这种 0.1–0.2 秒的伸直常常落在两帧之间看不到（2026-12-22 实测），评审拿这个数补。
    角色面朝 -Z。前伸只算手在肩高附近（离头中心向下 0.5–2.2 stud）的帧，免得把举过头顶算成出拳。
    R15 手臂水平伸直时手中心前伸约 1.7 stud（单测里算的），≥ 1.5 可以算打直了。"""
    from animgen.tools.motion_ops import fk_frame

    out: dict[str, Any] = {}
    best = {h: {"forward": (-9.0, 0), "up": (-9.0, 0)} for h in ("RightHand", "LeftHand")}
    for f in range(cand.frames):
        p = fk_frame(cand, f)
        torso, head = p["UpperTorso"][1], p["Head"][1]
        for h in best:
            hp = p[h][1]
            fwd, up = -(hp[2] - torso[2]), hp[1] - head[1]
            if -2.2 <= up <= -0.5 and fwd > best[h]["forward"][0]:
                best[h]["forward"] = (fwd, f)
            if up > best[h]["up"][0]:
                best[h]["up"] = (up, f)
    for h, b in best.items():
        out[h] = {"forward": round(b["forward"][0], 2), "forward_frame": b["forward"][1],
                  "up": round(b["up"][0], 2), "up_frame": b["up"][1]}
    return out


def timing(cand: Candidate, segs: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """手速峰值落在哪一段；每段的平均手速。segs 不给时用候选自己的分段，没有就返回 None。"""
    segs = segs or candidate_segments(cand)
    if not segs:
        return None
    from animgen.tools.beats import curves

    cv = curves(cand)
    hand, f, v = max(((h, i, x) for h, xs in cv["hand_speed"].items() for i, x in enumerate(xs)), key=lambda t: t[2])
    seg = segment_at(segs, f)
    per = []
    for s in segs:
        xs = [max(cv["hand_speed"][h][i] for h in cv["hand_speed"]) for i in range(s["start"], s["end"])]
        per.append({"label": s["label"], "frames": [s["start"], s["end"] - 1],
                    "mean_hand_speed": round(sum(xs) / max(1, len(xs)), 2)})
    return {"peak_frame": f, "peak_hand": hand, "peak_speed": round(v, 1),
            "peak_segment": seg["label"] if seg else None, "segments": per}
