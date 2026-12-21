"""Kimodo 局部修复（MVP 第 5 步）：一个候选只有某段帧不好时，只重生成那一段。

在 3090 PC 的 WSL 里、Kimodo 的 venv 中运行：
  python scripts/kimodo_repair.py <run_dir> <sample_name> --frames A B [--n 3] [--prompt ...] [--seed N]
                                  [--stride 3] [--margin 8] [--cfg_weight 文本 约束] [--no-splice]
GPU 共享时包一层锁：flock ~/ml/gpu.lock python scripts/kimodo_repair.py ...

做法：读源样本的 Kimodo npz（local_rot_mats、root_positions、smooth_root_pos），把 [A, B] 以外的帧写成
fullbody 约束（远离修复段的帧每 stride 帧取一帧省时间；修复段两侧 margin 帧内全取，保证接缝连续；
首尾帧总是取），用同一 prompt（或 --prompt 指定的新说法）重新生成 n 个样本，再转成和
kimodo_tools.dump_npz 相同格式的 JSON。Kimodo 会把约束帧原样写回输出（实测误差 0），但隔帧约束之间的帧
模型自己补，会偏 1–2 cm；所以默认最后把 [A, B] 以外的帧整段换回原样本（splice），修复段以外逐帧不变。

实测（mvp4_aura_power_showcase/r1 sample_00，2026-12-20）：修复段 30 帧时即使换说法、调高文本权重，
段内平均只变 1.5–2 cm（前后文把动作卡死了）；50 帧（20–69）换说法后平均变 11–13 cm、最大 75 cm。
接缝处角速度变化 0.4–6 °/帧，不超过整段的 95 分位（3.8–16 °/帧）。

输出 <run_dir>/repair_<sample>_<A>_<B>/：
  sample_XX.json   重定向用的骨骼数据（可以进 git）
  constraints.json 写给 Kimodo 的约束
  meta.json        源样本、帧段、约束帧、prompt、seed，以及每个样本的自查指标
  kimodo/          原始 npz（gitignore）

源 npz 的定位（locate_source_npz）：meta.json 里样本的 "npz" 字段 → sample_XX.json 的 "source" 字段
（kimodo_v{k}_{j}.npz 在 kimodo_v{k}/ 下，kimodo_{j}.npz 在 kimodo/ 下，单样本时是 run 目录下的 kimodo.npz）
→ 按 meta.json 里样本的顺序推出 variant 序号和组内序号。修复结果本身也可以再修（meta 里同样记了 npz）。

约束格式（Kimodo docs/source/user_guide/constraints.md）：local_joints_rot 是相对标准 T-pose 的轴角，
77 个关节；root_positions 的 Y 是髋的绝对高度，XZ 相对第 0 帧的规范原点（平滑根轨迹第 0 帧），
smooth_root_2d 同一个原点。Kimodo 输出的 local_rot_mats 就是相对 T-pose 的（FK 复算误差 < 1e-6 m）。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

FPS = 30
# 自查指标用的关节（SOMA 名）：躯干、头、四肢主要关节
CHECK_BONES = ["Hips", "Chest", "Head", "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm",
               "RightHand", "LeftLeg", "LeftShin", "LeftFoot", "RightLeg", "RightShin", "RightFoot"]


# ---------------------------------------------------------------- 纯逻辑（单元测试覆盖，不依赖 GPU / numpy）
def select_constraint_frames(T: int, a: int, b: int, stride: int = 3, margin: int = 8) -> list[int]:
    """[a, b] 以外的约束帧：离修复段 margin 帧以内全取，更远的每 stride 帧取一帧，首尾帧总取。"""
    if not (0 <= a <= b < T):
        raise ValueError(f"帧段 [{a}, {b}] 超出 0..{T - 1}")
    if a == 0 and b == T - 1:
        raise ValueError("修复段覆盖了整个动作，没有可以约束的帧；这种情况直接重新生成")
    stride, margin = max(1, int(stride)), max(0, int(margin))
    out = set()
    for f in range(T):
        if a <= f <= b:
            continue
        dist = a - f if f < a else f - b  # 到修复段的距离（≥ 1）
        if dist <= margin or f in (0, T - 1):
            out.add(f)
        elif f < a and (a - margin - 1 - f) % stride == 0:  # 从边界往外数，保证网格贴着全取区
            out.add(f)
        elif f > b and (f - b - margin - 1) % stride == 0:
            out.add(f)
    return sorted(out)


def normalize_sample_name(name: str) -> str:
    """"sample_00" / "sample_00.json" / "0" → "sample_00"。"""
    name = Path(str(name)).name
    if name.endswith(".json"):
        name = name[:-5]
    if name.isdigit():
        name = f"sample_{int(name):02d}"
    if not re.fullmatch(r"sample_\d+", name):
        raise ValueError(f"样本名应该像 sample_00：{name!r}")
    return name


def repair_dir_name(sample: str, a: int, b: int) -> str:
    return f"repair_{normalize_sample_name(sample)}_{a}_{b}"


def npz_candidates_from_source(run_dir: Path, source: str) -> list[Path]:
    """由 sample_XX.json 的 "source"（npz 文件名）推出可能的位置。"""
    name = Path(source).name
    out = []
    m = re.fullmatch(r"(.+)_(\d+)\.npz", name)
    if m:
        out.append(run_dir / m.group(1) / name)
    out.append(run_dir / name)
    return out


def npz_from_meta_order(run_dir: Path, samples: list[dict], sample: str) -> list[Path]:
    """老的 meta.json 没有 "npz" 字段时，按样本顺序推：variant 按首次出现编号 k，组内序号 j。
    多 variant：kimodo_v{k}/kimodo_v{k}_{j:02d}.npz；单 variant：kimodo/kimodo_{j:02d}.npz 或 kimodo.npz。"""
    labels: list[str] = []
    counts: dict[str, int] = {}
    target = None
    for s in samples:
        lab = str(s.get("variant", "default"))
        if lab not in labels:
            labels.append(lab)
        j = counts.get(lab, 0)
        counts[lab] = j + 1
        if normalize_sample_name(s.get("sample", "")) == sample:
            target = (labels.index(lab), lab, j)
    if target is None:
        return []
    k, lab, j = target
    if len(labels) > 1:
        return [run_dir / f"kimodo_v{k}" / f"kimodo_v{k}_{j:02d}.npz"]
    c = [run_dir / "kimodo" / f"kimodo_{j:02d}.npz"]
    if counts[lab] == 1:
        c.append(run_dir / "kimodo.npz")
    return c


def locate_source_npz(run_dir: Path, sample: str) -> Path:
    run_dir = Path(run_dir)
    sample = normalize_sample_name(sample)
    tried: list[Path] = []
    meta_samples = _meta_samples(run_dir)
    entry = next((s for s in meta_samples if normalize_sample_name(s.get("sample", "x_0")) == sample), None)
    if entry and entry.get("npz"):
        tried.append(run_dir / entry["npz"])
    sj = run_dir / f"{sample}.json"
    if sj.exists():
        src = _read_source_field(sj)
        if src:
            tried += npz_candidates_from_source(run_dir, src)
    tried += npz_from_meta_order(run_dir, meta_samples, sample)
    for p in tried:
        if p.exists():
            return p
    raise FileNotFoundError(f"找不到 {run_dir / sample} 的 Kimodo 原始 npz（只在生成它的 PC 本地有）。试过：\n  "
                            + "\n  ".join(str(p) for p in tried))


def _meta_samples(run_dir: Path) -> list[dict]:
    p = Path(run_dir) / "meta.json"
    if not p.exists():
        return []
    return [s for s in json.loads(p.read_text(encoding="utf-8")).get("samples", []) if isinstance(s, dict)]


def _read_source_field(sample_json: Path) -> str | None:
    """sample_XX.json 很大，"source" 在开头，只读前 4 KB。"""
    with open(sample_json, encoding="utf-8") as fh:
        head = fh.read(4096)
    m = re.search(r'"source"\s*:\s*"([^"]+)"', head)
    return m.group(1) if m else None


# ---------------------------------------------------------------- 约束（需要 numpy）
def log_map_batch(R):
    """[..., 3, 3] 旋转矩阵 → [..., 3] 轴角。接近 180° 的退回逐个用特征向量算。"""
    import numpy as np

    R = np.asarray(R, dtype=np.float64)
    flat = R.reshape(-1, 3, 3)
    c = np.clip((np.trace(flat, axis1=1, axis2=2) - 1) / 2, -1.0, 1.0)
    th = np.arccos(c)
    w = np.stack([flat[:, 2, 1] - flat[:, 1, 2], flat[:, 0, 2] - flat[:, 2, 0], flat[:, 1, 0] - flat[:, 0, 1]], -1)
    s = np.sin(th)
    out = np.zeros((flat.shape[0], 3))
    ok = (th > 1e-8) & (np.pi - th >= 1e-5)
    out[ok] = w[ok] / (2 * s[ok, None]) * th[ok, None]
    for i in np.where(np.pi - th < 1e-5)[0]:
        ev, V = np.linalg.eigh((flat[i] + np.eye(3)) / 2)
        out[i] = V[:, np.argmax(ev)] * th[i]
    return out.reshape(R.shape[:-2] + (3,))


def build_repair_constraints(d, frames: list[int]) -> list[dict]:
    """源 npz 的若干帧 → 一个 fullbody 约束（XZ 相对平滑根第 0 帧）。"""
    import numpy as np

    # 原点取源样本第 0 帧的髋 XZ：Kimodo 输出的 root_positions 第 0 帧就是 (0, y, 0)，约束帧会原样写回输出，
    # 用同一个原点修复结果和原样本在约束帧上逐位相同（用平滑根第 0 帧会整体偏 0.3–0.4 mm）
    origin = np.asarray(d["root_positions"][0], dtype=np.float64)[[0, 2]]
    root = np.asarray(d["root_positions"], dtype=np.float64)[frames].copy()
    root[:, [0, 2]] -= origin
    smooth = np.asarray(d["smooth_root_pos"], dtype=np.float64)[frames][:, [0, 2]] - origin
    rots = log_map_batch(np.asarray(d["local_rot_mats"])[frames])
    return [{"type": "fullbody", "frame_indices": [int(f) for f in frames],
             "local_joints_rot": rots.round(6).tolist(), "root_positions": root.round(5).tolist(),
             "smooth_root_2d": smooth.round(5).tolist()}]


# ---------------------------------------------------------------- 自查指标
def _ang_vel_deg(G):
    """[T, J, 3, 3] 世界旋转 → [T-1, J] 相邻帧转角（度/帧）。"""
    import numpy as np

    rel = np.einsum("tjba,tjbc->tjac", G[:-1], G[1:])  # R_f^T R_{f+1}
    c = np.clip((np.trace(rel, axis1=2, axis2=3) - 1) / 2, -1.0, 1.0)
    return np.degrees(np.arccos(c))


def evaluate(orig, new, a: int, b: int, cons_frames: list[int], idx: list[int]) -> dict:
    """约束帧关节位置误差、修复段内和原样本差异、接缝处角速度跳变。位置单位 cm，角度单位度/帧。
    接缝跳变 = 边界前后两帧之间的角速度变化（|ω_f - ω_{f-1}|）的最大值，和原样本同位置比较。"""
    import numpy as np

    P0, P1 = np.asarray(orig["posed_joints"])[:, idx], np.asarray(new["posed_joints"])[:, idx]
    T = min(len(P0), len(P1))
    P0, P1 = P0[:T], P1[:T]
    err = np.linalg.norm(P0 - P1, axis=-1) * 100  # [T, J] cm
    cf = [f for f in cons_frames if f < T]
    inside = list(range(a, min(b, T - 1) + 1))
    w0 = _ang_vel_deg(np.asarray(orig["global_rot_mats"])[:T, idx])
    w1 = _ang_vel_deg(np.asarray(new["global_rot_mats"])[:T, idx])

    def jerk(w, f):  # 在帧 f 处的角速度变化：ω(f→f+1) - ω(f-1→f)
        if f < 1 or f >= len(w):
            return 0.0
        return float(np.abs(w[f] - w[f - 1]).max())

    seams = [f for f in (a, b + 1) if 1 <= f < T - 1]
    all_jerk1 = [jerk(w1, f) for f in range(1, len(w1))]
    return {
        "constraint_err_cm": {"mean": round(float(err[cf].mean()), 2), "max": round(float(err[cf].max()), 2)},
        "outside_err_cm": {"mean": round(float(np.delete(err, inside, 0).mean()), 2)},
        "inside_diff_cm": {"mean": round(float(err[inside].mean()), 2), "max": round(float(err[inside].max()), 2)},
        "seam_jerk_deg": {str(f): {"new": round(jerk(w1, f), 2), "orig": round(jerk(w0, f), 2)} for f in seams},
        "max_ang_vel_deg": {"new": round(float(w1.max()), 1), "orig": round(float(w0.max()), 1)},
        "jerk_p95_deg": round(float(np.percentile(all_jerk1, 95)), 2) if all_jerk1 else 0.0,
    }


# ---------------------------------------------------------------- 生成
def _generate(kt, prompt, model: str, duration: float, n: int, seed: int, cons: list, cfg_weight,
              out_dir: Path, seg_frames: list[int] | None = None):
    """用 kimodo_tools._run_kimodo（主线程版本是进程内常驻模型；老版本调用 kimodo_gen 命令），
    写出 out_dir/constraints.json 和 out_dir/kimodo/kimodo_XX.npz（n = 1 时可能是 out_dir/kimodo.npz）。
    prompt 是列表时按多段时间轴生成（seg_frames 每段帧数），约束帧号是全局的，和一段时一样。"""
    if seg_frames:
        npzs = kt._run_kimodo(prompt, model, duration, n, seed, cons, cfg_weight, out_dir, "", seg_frames)
    else:
        npzs = kt._run_kimodo(prompt, model, duration, n, seed, cons, cfg_weight, out_dir, "")
    return sorted(Path(p) for p in npzs)


TIME_KEYS = ("local_rot_mats", "global_rot_mats", "posed_joints", "posed_joints_norootpos", "root_positions",
             "smooth_root_pos", "foot_contacts", "global_root_heading")


def splice(orig, new, a: int, b: int) -> dict:
    """[a, b] 以外的帧整段换回原样本。约束帧本来就和原样本逐位相同，这一步只是把隔帧约束之间
    模型自己补的帧（偏 1–2 cm，会造成细小抖动）也换回原样本；接缝两侧 margin 帧是全约束，所以接缝不受影响。"""
    import numpy as np

    out = {k: np.array(new[k]) for k in new.files}
    T = out["posed_joints"].shape[0]
    keep = np.ones(T, dtype=bool)
    keep[a:b + 1] = False
    for k in TIME_KEYS:
        if k in out and k in orig.files and orig[k].shape == out[k].shape:
            out[k][keep] = orig[k][keep]
    return out


def repair(run_dir: Path, sample: str, a: int, b: int, n: int = 3, prompt: str | None = None,
           seed: int | None = None, stride: int = 3, margin: int = 8, cfg_weight=None,
           do_splice: bool = True) -> list[Path]:
    import numpy as np

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kimodo_tools as kt

    run_dir = Path(run_dir)
    sample = normalize_sample_name(sample)
    src_npz = locate_source_npz(run_dir, sample)
    d = np.load(src_npz)
    T = int(d["posed_joints"].shape[0])
    frames = select_constraint_frames(T, a, b, stride, margin)
    run_meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8")) if (run_dir / "meta.json").exists() else {}
    entry = next((s for s in run_meta.get("samples", []) if isinstance(s, dict)
                  and normalize_sample_name(s.get("sample", "x_0")) == sample), {})
    # 源样本是多段时间轴生成的、又没给新说法：修复也按原来的分段生成（每段的说法留在它自己的时间里）
    segs = None if prompt else entry.get("segments")
    if segs and sum(int(x["end"]) - int(x["start"]) for x in segs) != T:
        segs = None
    prompt = prompt or entry.get("prompt")
    if not prompt:
        raise SystemExit(f"{run_dir / 'meta.json'} 里没有 {sample} 的 prompt，请用 --prompt 指定")
    model = run_meta.get("model", "Kimodo-SOMA-RP-v1.2")
    if "SMPLX" in model.upper():
        raise SystemExit("SMPLX-RP 权重只许非商用研究，本项目不用")
    if seed is None:
        seed = int(entry.get("seed", run_meta.get("seed", 0))) * 1000 + a  # 和原样本不同、可复现

    out = run_dir / repair_dir_name(sample, a, b)
    out.mkdir(parents=True, exist_ok=True)
    for old in list(out.glob("sample_*.json")):  # 清掉上次的结果，免得混进旧样本
        old.unlink()
    shutil.rmtree(out / "kimodo", ignore_errors=True)
    (out / "kimodo.npz").unlink(missing_ok=True)

    cons = build_repair_constraints(d, frames)
    t0 = time.time()
    if segs:
        npzs = _generate(kt, [x["prompt"] for x in segs], model, T / FPS, n, seed, cons, cfg_weight, out,
                         [int(x["end"]) - int(x["start"]) for x in segs])
    else:
        npzs = _generate(kt, prompt, model, (T + 0.01) / FPS, n, seed, cons, cfg_weight, out)
    gen_s = time.time() - t0

    skel = kt.skeleton()
    rest = kt.rest_positions(skel)
    idx = [skel.bone_index[x] for x in CHECK_BONES]
    outs, samples = [], []
    for i, p in enumerate(npzs):
        raw = np.load(p)
        raw_m = evaluate(d, raw, a, b, frames, idx)
        final = p
        if do_splice:
            (out / "kimodo").mkdir(exist_ok=True)  # 放在 kimodo/ 下，gitignore 覆盖
            final = out / "kimodo" / (p.stem + "_spliced.npz")
            np.savez(final, **splice(d, raw, a, b))
        m = evaluate(d, np.load(final), a, b, frames, idx)
        o = out / f"sample_{i:02d}.json"
        kt.dump_npz(final, o, skel, rest)
        outs.append(o)
        samples.append({"sample": o.name, "npz": str(final.relative_to(out)).replace("\\", "/"),
                        "raw_npz": str(p.relative_to(out)).replace("\\", "/"), "seed": seed, "prompt": prompt,
                        "variant": "repair", "metrics": m, **({"segments": segs} if segs else {}),
                        "metrics_raw": {k: raw_m[k] for k in ("constraint_err_cm", "outside_err_cm", "seam_jerk_deg")}})
    meta = {"model": model, "repaired_from": {"run": str(run_dir), "sample": sample, "npz": str(src_npz)},
            "frames": [a, b], "n": len(outs), "seed": seed, "prompt": prompt, "duration": T / FPS,
            "cfg_weight": cfg_weight, "spliced": do_splice, "stride": stride, "margin": margin,
            "constraint_frames": len(frames), "constraint_frame_list": frames,
            "gen_seconds": round(gen_s, 1), "samples": samples}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print("[kimodo_repair] 约束帧", len(frames), "，生成", round(gen_s, 1), "秒，写出", [str(o) for o in outs], flush=True)
    for s in samples:
        print("[kimodo_repair]", s["sample"], json.dumps({"final": s["metrics"], "raw": s["metrics_raw"]},
                                                         ensure_ascii=False), flush=True)
    return outs


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kimodo 局部修复：只重生成一段帧")
    ap.add_argument("run_dir")
    ap.add_argument("sample")
    ap.add_argument("--frames", type=int, nargs=2, required=True, metavar=("A", "B"))
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--prompt")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--stride", type=int, default=3, help="远离修复段的约束帧间隔")
    ap.add_argument("--margin", type=int, default=8, help="修复段两侧全取的帧数")
    ap.add_argument("--cfg_weight", type=float, nargs=2, metavar=("TEXT", "CONSTRAINT"),
                    help="Kimodo 分离式 CFG 权重，默认 2 2；换说法后修复段变化太小时可以调高文本权重")
    ap.add_argument("--no-splice", action="store_true", help="不把修复段以外的帧换回原样本（调试用）")
    a = ap.parse_args(argv)
    repair(Path(a.run_dir), a.sample, a.frames[0], a.frames[1], a.n, a.prompt, a.seed, a.stride, a.margin,
           a.cfg_weight, not a.no_splice)


if __name__ == "__main__":
    sys.exit(main())
