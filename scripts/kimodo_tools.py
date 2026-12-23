"""在 3090 PC 的 WSL 里、Kimodo 的 venv 中运行：按 spec 写姿势约束、调用 kimodo_gen、把 npz 转成重定向用的 JSON。

用法（WSL，source ~/ml/kimodo/.venv/bin/activate 之后）：
  python scripts/kimodo_tools.py gen <spec.json> <out_dir> [--seed N] [--n 4]
      读 spec["kimodo"]，写 constraints.json，调用 kimodo_gen，再把每个样本转成 <out_dir>/sample_XX.json
  python scripts/kimodo_tools.py batch <spec1.json> [spec2.json ...] [--seed N] [--runs library/kimodo_runs]
      一个进程里跑完多个 spec（模型和文本编码器只加载一次），每个 spec 写到 <runs>/<clip>/r<seed>/
  python scripts/kimodo_tools.py constraints <spec.json> <constraints.json>
      只写约束文件（调试用）
  python scripts/kimodo_tools.py dump <in.npz> <out.json>
      只做 npz → JSON

spec["kimodo"] 字段：
  prompt      英文描述（Kimodo 的文本编码器是英文的）
  duration    秒，最长 10
  model       默认 Kimodo-SOMA-RP-v1.2（NVIDIA Open Model License，可以商用）。不要用 SMPLX-RP（只许非商用）
  keyposes    [{"frame": 帧号, "pose": "姿势名" 或 {骨骼: [左, 上, 前]}, "mode": "fullbody" | "hands", "yaw"?: {骨骼: 度}}]
              yaw 可选：绕竖直轴转这节骨骼（和它带着的子骨骼），正值 = 右半身往前转（右手出拳时转胯的方向）。
              在父骨骼已有的转角上叠加，所以 Chest 写 15、Hips 写 20 时胸一共转 35°；Head 写负值可以让头保持朝前。
              写了朝向的骨骼（比如手臂）仍按写的方向，不跟着转。
              root_dz 可选：这一帧髋往前（+）或往后（-）移多少米，用来做重心前后移；root_dy 是上下。
              fullbody（默认）约束全身关节位置；hands 只约束双手位置和朝向（加髋），身体其余部分由模型自由发挥
  cfg_weight  可选，[文本权重, 约束权重]
  segments    可选，多段描述时间轴：[{"label", "prompt", "duration"}]，按顺序一段一段生成（Kimodo 的 multi_prompt，
              段间 5 帧混合），总长 = 各段之和，keyposes 的帧号是整段的全局帧号。写了 segments 就不用 prompt/duration。
              见 src/animgen/tools/timeline.py。
  variants    可选，提高候选多样性：[{"label", "prompt"?, "segments"?, "keyposes"?, "cfg_weight"?, "n"?}]
              每个 variant 是一次独立的 kimodo_gen（自己的说法、约束和 seed），没写的字段沿用上面的默认值；
              n 是这个 variant 出几个样本，默认把 --n 平均分。样本按 variant 顺序编号，meta.json 记录每个样本来自哪个 variant。

姿势用“骨骼朝向”写：骨骼名是 SOMA 骨骼（LeftArm 上臂、LeftForeArm 前臂、LeftLeg 大腿、LeftShin 小腿、
Chest 胸、Head 头），值是这节骨骼在角色自身坐标里的指向 [左, 上, 前]（会归一化）。
没写的骨骼保持和父骨骼相同的相对姿态（即 T-pose 里的相对关系）。命名姿势见 POSES。

输出 JSON 和 scripts/mixamo_dump.py 同格式（Kimodo 世界坐标：Y 朝上，角色初始面朝 +Z，单位米）：
  {"fps", "frames", "source", "rest": {bone: {"head", "mat"}}, "anim": {bone: [{"head", "mat"}]}}
Kimodo npz 的静止姿势是标准 T-pose，global_rot_mats 是相对 T-pose 的世界旋转，所以 rest 的 mat 都是单位阵。
只导出重定向要用的骨骼，文件小，可以进 git（Kimodo 产出不受模型许可限制分发）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

# 重定向用到的 SOMA 骨骼（和 src/animgen/tools/mixamo.py 的 SOMA_BONE_MAP / SOMA_LIMB_DIR 对应）
EXPORT_BONES = [
    "Hips", "Chest", "Neck1", "Head",
    "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand",
    "LeftLeg", "LeftShin", "LeftFoot", "LeftToeBase",
    "RightLeg", "RightShin", "RightFoot", "RightToeBase",
]

# 命名姿势：骨骼 → [左, 上, 前]
POSES: dict[str, dict[str, list[float]]] = {
    # 自然站立，手臂下垂略外展，和 Roblox 默认 idle 接近
    "idle": {
        "LeftArm": [0.18, -1.0, 0.02], "LeftForeArm": [0.10, -1.0, 0.12],
        "RightArm": [-0.18, -1.0, 0.02], "RightForeArm": [-0.10, -1.0, 0.12],
    },
    # 力量型展示：双臂高举成 V 字，挺胸微仰头
    "power_v": {
        "Chest": [0.0, 1.0, -0.12], "Head": [0.0, 1.0, -0.15],
        "LeftArm": [0.55, 0.83, 0.05], "LeftForeArm": [0.45, 0.89, 0.05],
        "RightArm": [-0.55, 0.83, 0.05], "RightForeArm": [-0.45, 0.89, 0.05],
    },
    # 力量型展示：双臂弯举秀肌肉（上臂水平外展，前臂竖直向上）
    "flex_double": {
        "Chest": [0.0, 1.0, -0.05],
        "LeftArm": [1.0, 0.1, 0.0], "LeftForeArm": [0.1, 1.0, 0.1],
        "RightArm": [-1.0, 0.1, 0.0], "RightForeArm": [-0.1, 1.0, 0.1],
    },
}


# ---------------------------------------------------------------- 小工具
def _norm(v):
    v = np.asarray(v, dtype=np.float64)
    return v / (np.linalg.norm(v) or 1.0)


def align(a, b) -> np.ndarray:
    """把方向 a 转到 b 的最小旋转。"""
    a, b = _norm(a), _norm(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if c < -0.999999:
        axis = _norm(np.cross(a, [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0]))
        return 2 * np.outer(axis, axis) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def log_map(R: np.ndarray) -> np.ndarray:
    """旋转矩阵 → 轴角。"""
    c = np.clip((np.trace(R) - 1) / 2, -1.0, 1.0)
    th = np.arccos(c)
    if th < 1e-8:
        return np.zeros(3)
    if np.pi - th < 1e-5:  # 接近 180°
        w, V = np.linalg.eigh((R + np.eye(3)) / 2)
        return V[:, np.argmax(w)] * th
    w = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(th))
    return w * th


def skeleton():
    from kimodo.skeleton import SOMASkeleton77

    return SOMASkeleton77()


def rest_positions(skel) -> np.ndarray:
    """T-pose（局部旋转全为单位阵）下各关节的世界位置，髋在原点。"""
    import torch

    J = skel.nbjoints
    rots = torch.eye(3).repeat(1, J, 1, 1)
    _, pos, _ = skel.fk(rots, torch.zeros(1, 3))
    return pos[0].numpy().astype(np.float64)


# ---------------------------------------------------------------- 姿势 → fullbody 约束
def yaw_mat(deg: float) -> np.ndarray:
    """绕世界 Y 轴转 deg 度；正值把右侧（-X）转向前方（+Z）。"""
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def pose_local_rots(skel, rest: np.ndarray, pose: dict[str, list[float]],
                    yaw: dict[str, float] | None = None) -> np.ndarray:
    """按骨骼朝向算 77 个关节的局部旋转（相对 T-pose）。角色坐标 [左, 上, 前] = 世界 [+X, +Y, +Z]。
    yaw：{骨骼: 度}，在父骨骼的转角上再绕竖直轴转（见模块说明）。"""
    yaw = yaw or {}
    names = skel.bone_order_names
    idx = skel.bone_index
    parents = skel.bone_parents
    # 每节骨骼的“指向”：到第一个子关节（Hips 用 Chest，Chest 用 Neck1，Head 用 HeadEnd）
    child_of = {"Hips": "Spine1", "Chest": "Neck1", "Head": "HeadEnd"}
    for n in names:
        p = parents.get(n)
        if p and p not in child_of:
            child_of[p] = n
    G = {}
    local = np.tile(np.eye(3), (len(names), 1, 1))
    for n in names:  # bone_order_names 是父在前的顺序
        p = parents.get(n)
        Gp = G[p] if p else np.eye(3)
        Gn = Gp
        if n in pose and n in child_of:
            d_rest = rest[idx[child_of[n]]] - rest[idx[n]]
            Gn = align(Gp @ d_rest, pose[n]) @ Gp
        if n in yaw:
            Gn = yaw_mat(float(yaw[n])) @ Gn
        G[n] = Gn
        local[idx[n]] = Gp.T @ Gn
    return local


def standing_root_y(skel, rest: np.ndarray, local: np.ndarray) -> float:
    """按姿势做 FK，算脚底贴地时髋的高度。"""
    import torch

    _, pos, _ = skel.fk(torch.tensor(local, dtype=torch.float32)[None], torch.zeros(1, 3))
    pos = pos[0].numpy()
    feet = [skel.bone_index[b] for b in ("LeftToeEnd", "RightToeEnd", "LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase")]
    return float(-pos[feet, 1].min())


def build_constraints(kspec: dict) -> list[dict]:
    skel = skeleton()
    rest = rest_positions(skel)
    li, ri = skel.bone_index["LeftArm"], skel.bone_index["RightArm"]
    assert rest[li, 0] > rest[ri, 0], "假设角色左手在 +X（面朝 +Z），和实际不符"
    groups: dict[str, tuple[list, list, list]] = {}
    for kp in kspec.get("keyposes", []):
        pose = kp["pose"]
        pose = POSES[pose] if isinstance(pose, str) else pose
        yaw = kp.get("yaw") or {}
        bad = [b for b in [*pose, *yaw] if b not in skel.bone_index]
        if bad:
            raise ValueError(f"未知 SOMA 骨骼：{bad}")
        local = pose_local_rots(skel, rest, pose, yaw)
        y = standing_root_y(skel, rest, local) + float(kp.get("root_dy", 0.0))
        mode = kp.get("mode", "fullbody")
        if mode not in ("fullbody", "hands"):
            raise ValueError(f"keypose mode 只能是 fullbody 或 hands：{mode}")
        frames, rots, roots = groups.setdefault(mode, ([], [], []))
        frames.append(int(kp["frame"]))
        rots.append([log_map(R).round(6).tolist() for R in local])
        dz = float(kp.get("root_dz", 0.0))
        roots.append([0.0, round(y, 4), round(dz, 4)])
    out = []
    for mode, (frames, rots, roots) in groups.items():
        base = {"frame_indices": frames, "local_joints_rot": rots, "root_positions": roots,
                "smooth_root_2d": [[0.0, r[2]] for r in roots]}
        if mode == "fullbody":
            out.append({"type": "fullbody", **base})
        else:
            out += [{"type": "left-hand", **base}, {"type": "right-hand", **base}]
    return out


# ---------------------------------------------------------------- npz → JSON
def dump_npz(npz: Path, out: Path, skel=None, rest=None) -> dict:
    skel = skel or skeleton()
    rest = rest if rest is not None else rest_positions(skel)
    d = np.load(npz)
    G, P = d["global_rot_mats"], d["posed_joints"]
    T = G.shape[0]
    hips0 = rest[skel.bone_index["Hips"]]
    # rest 放到“脚底贴地”的高度，和 posed_joints 同一个地面（y=0）
    lift = -rest[:, 1].min()
    res = {"fps": 30, "frames": int(T), "source": npz.name, "skeleton": "somaskel77",
           "rest": {}, "anim": {}, "foot_contacts": d["foot_contacts"].astype(int).tolist()}
    for b in EXPORT_BONES:
        i = skel.bone_index[b]
        res["rest"][b] = {"head": (rest[i] - [0, 0, 0] + [0, lift, 0]).round(5).tolist(),
                          "mat": np.eye(3).tolist()}
        res["anim"][b] = [{"head": P[f, i].round(5).tolist(), "mat": G[f, i].round(6).tolist()} for f in range(T)]
    res["rest_hips"] = (hips0 + [0, lift, 0]).round(5).tolist()
    out.write_text(json.dumps(res))
    return res


# ---------------------------------------------------------------- 生成
_MODELS: dict = {}


def _load(model: str):
    """进程内常驻模型：同一个进程里的多次生成只加载一次文本编码器和扩散模型。"""
    if model not in _MODELS:
        import torch
        from kimodo import load_model

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _MODELS[model] = load_model(model, device=dev, default_family="Kimodo")
        _skip_empty_constraints(_MODELS[model])
    return _MODELS[model]


def _skip_empty_constraints(m) -> None:
    """多段生成时 Kimodo 把全局约束按段裁剪（crop_move），落不进某段的约束会变成 0 帧的约束集，
    create_conditions 对 0 帧 reshape 报错（2026-12-21 实测，kimodo/motion_rep/conditioning.py write_frames）。
    这里在建条件前把 0 帧的约束集去掉；一段时约束都有帧，不受影响。"""
    rep = getattr(m, "motion_rep", None)
    if rep is None or getattr(rep, "_animgen_skip_empty", False):
        return
    orig = rep.create_conditions_from_constraints

    def filtered(constraints_lst, *args, **kwargs):
        keep = [c for c in constraints_lst if getattr(c, "frame_indices", None) is None or len(c.frame_indices) > 0]
        return orig(keep, *args, **kwargs)

    rep.create_conditions_from_constraints = filtered
    rep._animgen_skip_empty = True

    # 后处理（post_processing=True）每段也拿裁剪后的约束，同样去掉 0 帧的
    try:
        import kimodo.model.kimodo_model as km
    except ImportError:
        return
    if getattr(km, "_animgen_skip_empty", False) or not hasattr(km, "post_process_motion"):
        return
    orig_pp = km.post_process_motion

    def _nonempty(c) -> bool:
        return getattr(c, "frame_indices", None) is None or len(c.frame_indices) > 0

    def pp(*args, **kwargs):
        args = list(args)
        cons = kwargs.get("constraint_lst", args[4] if len(args) > 4 else None)
        if isinstance(cons, list):
            cons = [[c for c in x if _nonempty(c)] if isinstance(x, list) else x for x in cons]
            cons = [x for x in cons if not hasattr(x, "frame_indices") or _nonempty(x)]
            if "constraint_lst" in kwargs:
                kwargs["constraint_lst"] = cons
            else:
                args[4] = cons
        return orig_pp(*args, **kwargs)

    km.post_process_motion = pp
    km._animgen_skip_empty = True


def segment_plan(kv: dict, fps: int = 30) -> tuple[list[str], list[int]]:
    """prompt 列表和每段帧数。没有 segments 时是一段：[prompt], [duration * fps]。"""
    segs = kv.get("segments")
    if not segs:
        return [kv["prompt"]], [int(round(float(kv.get("duration", 3.0)) * fps))]
    prompts, frames = [], []
    for i, s in enumerate(segs):
        n = int(round(float(s["duration"]) * fps))
        if n < 9:
            raise ValueError(f"第 {i + 1} 段只有 {n} 帧，至少 9 帧（0.3 秒）")
        prompts.append(str(s["prompt"]).strip())
        frames.append(n)
    if sum(frames) > 10 * fps:
        raise ValueError(f"分段总长 {sum(frames) / fps:.2f} 秒，超过 10 秒")
    return prompts, frames


def segment_meta(kv: dict, fps: int = 30) -> list[dict] | None:
    """meta.json 里记的分段（全局起止帧，含起不含止）。"""
    if not kv.get("segments"):
        return None
    out, cur = [], 0
    for i, s in enumerate(kv["segments"]):
        n = int(round(float(s["duration"]) * fps))
        out.append({"label": s.get("label") or f"seg{i + 1}", "prompt": str(s["prompt"]).strip(),
                    "duration": round(n / fps, 4), "start": cur, "end": cur + n})
        cur += n
    return out


def _run_kimodo(prompt, model: str, duration: float, n: int, seed: int, cons: list, cfg_weight,
                out_dir: Path, tag: str, seg_frames: list[int] | None = None) -> list[Path]:
    """生成 n 个样本，存成 <out_dir>/kimodo<tag>/kimodo<tag>_XX.npz（和 kimodo_gen 命令行同样的命名）。
    prompt 是字符串（一段）或列表（多段时间轴，seg_frames 给每段帧数）。
    默认进程内调用（模型常驻）；环境变量 KIMODO_SUBPROCESS=1 时退回调用 kimodo_gen 命令。"""
    prompts = [prompt] if isinstance(prompt, str) else list(prompt)
    cpath = out_dir / f"constraints{tag}.json"
    cpath.write_text(json.dumps(cons))
    stem = out_dir / f"kimodo{tag}"
    if os.environ.get("KIMODO_SUBPROCESS") == "1":
        if len(prompts) > 1:
            # 命令行用句号分隔多段、--duration 给空格分隔的各段秒数；段内的句号会被当成分段，先去掉
            joined = ". ".join(p.replace(".", ",").rstrip(", ") for p in prompts) + "."
            dur = " ".join(f"{f / 30:.4f}" for f in seg_frames)
            return _run_kimodo_cli(joined, model, dur, n, seed, cpath if cons else None, cfg_weight, stem, out_dir, tag)
        return _run_kimodo_cli(prompts[0], model, duration, n, seed, cpath if cons else None, cfg_weight, stem, out_dir, tag)
    from kimodo.constraints import load_constraints_lst
    from kimodo.exports.motion_io import save_kimodo_npz
    from kimodo.tools import seed_everything

    m = _load(model)
    num_frames = list(seg_frames) if seg_frames else [int(round(duration * m.fps))]
    if len(num_frames) != len(prompts):
        raise ValueError(f"{len(prompts)} 段 prompt 对 {len(num_frames)} 个段长")
    cl = load_constraints_lst(str(cpath), m.skeleton) if cons else []
    seed_everything(seed)
    kw = {}
    if cfg_weight:
        kw = {"cfg_type": "separated" if len(cfg_weight) == 2 else "regular",
              "cfg_weight": list(cfg_weight) if len(cfg_weight) == 2 else float(cfg_weight[0])}
    print(f"[kimodo_tools] 生成 {n} 个，{sum(num_frames)} 帧（{len(prompts)} 段 {num_frames}），seed {seed}，"
          f"约束 {len(cl)} 组：{' | '.join(p[:50] for p in prompts)}", flush=True)
    # 多段时 Kimodo 每段一次扩散，从第 2 段起前 5 帧接上一段末尾；num_frames 必须是列表、num_samples 必须是整数
    out = m(prompts, num_frames, constraint_lst=cl, num_denoising_steps=100, num_samples=n,
            multi_prompt=True, num_transition_frames=5, post_processing=True, return_numpy=True, **kw)
    stem.mkdir(parents=True, exist_ok=True)
    k = int(out["posed_joints"].shape[0])
    paths = []
    for i in range(k):
        single = {key: (v[i] if hasattr(v, "shape") and len(v.shape) > 0 and v.shape[0] == k else v)
                  for key, v in out.items()}
        pth = stem / f"{stem.name}_{i:02d}.npz"
        save_kimodo_npz(str(pth), single)
        paths.append(pth)
    return paths


def _run_kimodo_cli(prompt, model, duration, n, seed, cpath, cfg_weight, stem, out_dir, tag) -> list[Path]:
    cmd = ["kimodo_gen", prompt, "--model", model, "--duration", str(duration),
           "--num_samples", str(n), "--seed", str(seed), "--output", str(stem)]
    if cpath:
        cmd += ["--constraints", str(cpath)]
    if cfg_weight:
        cmd += ["--cfg_weight", *[str(x) for x in cfg_weight]]
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    print("[kimodo_tools]", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    (out_dir / f"gen{tag}.log").write_text(r.stdout + "\n" + r.stderr)
    if r.returncode != 0:
        raise SystemExit(f"kimodo_gen 失败，见 {out_dir / f'gen{tag}.log'}\n{r.stderr[-2000:]}")
    return sorted(stem.glob("*.npz")) if stem.is_dir() else [stem.with_suffix(".npz")]


def gen(spec_path: Path, out_dir: Path, seed: int, n: int) -> list[Path]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    k = spec["kimodo"]
    model = k.get("model", "Kimodo-SOMA-RP-v1.2")
    if "SMPLX" in model.upper():
        raise SystemExit("SMPLX-RP 权重只许非商用研究，本项目不用")
    out_dir.mkdir(parents=True, exist_ok=True)
    variants = k.get("variants") or [{"label": "default"}]
    # 没写 n 的 variant 平均分剩下的样本数
    fixed = sum(int(v["n"]) for v in variants if "n" in v)
    free = [v for v in variants if "n" not in v]
    counts = []
    left = max(0, n - fixed)
    for v in variants:
        if "n" in v:
            counts.append(int(v["n"]))
        else:
            share = left // len(free) + (1 if free.index(v) < left % len(free) else 0)
            counts.append(share)
    skel = skeleton()
    rest = rest_positions(skel)
    outs, sample_meta = [], []
    for vi, (v, cnt) in enumerate(zip(variants, counts)):
        if cnt <= 0:
            continue
        kv = {**k, **{f: v[f] for f in ("prompt", "keyposes", "cfg_weight", "duration") if f in v}}
        # variant 自己写 prompt 没写 segments：按一句话生成（不继承顶层的 segments），反之亦然
        if "segments" in v:
            kv["segments"] = v["segments"]
        elif "prompt" in v:
            kv.pop("segments", None)
        cons = build_constraints(kv)
        tag = "" if len(variants) == 1 else f"_v{vi}"
        vseed = seed * 100 + vi  # 每个 variant 自己的 seed，换一批（seed+1）时也全部换掉
        prompts, seg_frames = segment_plan(kv)
        segs = segment_meta(kv)
        npzs = _run_kimodo(prompts if segs else prompts[0], model, sum(seg_frames) / 30, cnt, vseed, cons,
                           kv.get("cfg_weight"), out_dir, tag, seg_frames if segs else None)
        for npz in npzs:
            o = out_dir / f"sample_{len(outs):02d}.json"
            dump_npz(npz, o, skel, rest)
            outs.append(o)
            sample_meta.append({"sample": o.name, "variant": v.get("label", f"v{vi}"), "seed": vseed,
                                "npz": str(npz.relative_to(out_dir)),
                                "prompt": " | ".join(prompts),
                                **({"segments": segs} if segs else {}),
                                "constraints": [f"{kp.get('mode', 'fullbody')}:{kp['pose'] if isinstance(kp['pose'], str) else 'custom'}@{kp['frame']}{'+yaw' if kp.get('yaw') else ''}"
                                                for kp in kv.get("keyposes", [])]})
    meta = {"model": model, "seed": seed, "n": len(outs),
            "duration": (sum(segment_plan(k)[1]) / 30) if k.get("segments") else k.get("duration", 3.0),
            "samples": sample_meta}
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print("[kimodo_tools] 写出", [str(o) for o in outs], flush=True)
    return outs


def batch(specs: list[Path], runs_root: Path, seed: int, force: bool = False) -> dict:
    """一个进程里按顺序跑多个 spec（模型只加载一次）。每个 spec 写到 <runs_root>/<clip>/r<seed>/，
    已有样本的 run 跳过（--force 重跑）。返回 {clip: 状态}。"""
    import time

    res = {}
    for sp in specs:
        spec = json.loads(Path(sp).read_text(encoding="utf-8"))
        clip, n = spec["clip"], int(spec.get("n_candidates", 4))
        d = runs_root / clip / f"r{seed}"
        if not force and len(list(d.glob("sample_*.json"))) >= n:
            res[clip] = "已有，跳过"
            continue
        t0 = time.time()
        try:
            outs = gen(Path(sp), d, seed, n)
            res[clip] = f"{len(outs)} 个样本，{time.time() - t0:.0f} 秒"
        except Exception as e:  # 一个 spec 失败不影响其余
            res[clip] = f"失败：{e}"
        print(f"[kimodo_tools] {clip}: {res[clip]}", flush=True)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("spec")
    g.add_argument("out_dir")
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--n", type=int, default=4)
    c = sub.add_parser("constraints")
    c.add_argument("spec")
    c.add_argument("out")
    b = sub.add_parser("batch", help="一个进程里跑多个 spec，模型常驻")
    b.add_argument("specs", nargs="+")
    b.add_argument("--runs", default="library/kimodo_runs")
    b.add_argument("--seed", type=int, default=0)
    b.add_argument("--force", action="store_true")
    d = sub.add_parser("dump")
    d.add_argument("npz")
    d.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "gen":
        gen(Path(a.spec), Path(a.out_dir), a.seed, a.n)
    elif a.cmd == "batch":
        res = batch([Path(x) for x in a.specs], Path(a.runs), a.seed, a.force)
        print(json.dumps(res, ensure_ascii=False, indent=1))
    elif a.cmd == "constraints":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        Path(a.out).write_text(json.dumps(build_constraints(spec["kimodo"])))
    elif a.cmd == "dump":
        dump_npz(Path(a.npz), Path(a.out))


if __name__ == "__main__":
    sys.exit(main())
