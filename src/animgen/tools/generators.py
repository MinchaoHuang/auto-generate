"""生成器：按路由出 N 个候选。

- fake            假数据，正弦曲线组成的 R15 动作
- roblox_generate Studio MCP 的 generate_animation（这版 Studio 对外不可用）
- mixamo          本地 Mixamo 库检索 + 重定向到 R15（MVP 第 1 步的临时来源）
- kimodo          3090 上的 Kimodo 推理服务（第 4 步），出 SOMA 骨架，需要重定向
- motionbricks    3090 上的 MotionBricks（移动类，可选）
HY-Motion 许可未确认，不注册。
"""

from __future__ import annotations

import math
from pathlib import Path
from abc import ABC, abstractmethod
from dataclasses import replace
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec


class Generator(ABC):
    name = "base"
    outputs_r15 = True

    def __init__(self, settings: dict[str, Any] | None = None, studio=None):
        self.settings = settings or {}
        self.studio = studio

    @abstractmethod
    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]: ...

    def repair(self, cand: Candidate, frames: list[int], spec: MotionSpec) -> Candidate:
        """只重做 frames 指定的帧段，其余帧作为约束。默认不支持。"""
        raise NotImplementedError(f"{self.name} 不支持局部修复")


class FakeGenerator(Generator):
    name = "fake"

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        out = []
        for i in range(n):
            k = seed * 100 + i
            # 第 0 个候选故意带一段脚滑，让硬指标和修复分支有东西可跑
            slide = 1.0 if i == 0 else 0.0
            out.append(_fake_motion(f"{spec.clip}_r{seed}_c{i}", spec, phase=0.3 * k, slide=slide))
        return out

    def repair(self, cand: Candidate, frames: list[int], spec: MotionSpec) -> Candidate:
        fixed = _fake_motion(cand.id + "_fix", spec, phase=0.0, slide=0.0)
        fixed.meta["repaired_from"] = cand.id
        fixed.meta["repaired_frames"] = frames
        return fixed


class RobloxGenerateAnimation(Generator):
    """通过 Studio MCP 的 generate_animation 生成。只接受文字描述（或 R6 动画 ID 转 R15），最长 10 秒。

    实测（2026-12-17，Studio 0.751）：外部 MCP 客户端拿不到 generate_animation（官方文档列了，
    但 tools/list 里没有，直接调用报 "Tool handler not found"）。在它开放之前这个生成器不可用，
    产物形式、候选数、限流都还没测到。
    """

    name = "roblox_generate"

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        if self.studio is None:
            raise RuntimeError("roblox_generate 需要 Studio 客户端")
        if spec.frames / spec.fps > 10:
            raise ValueError("generate_animation 最长 10 秒")
        return [self.studio.generate_animation(spec.text, f"{spec.clip}_r{seed}_c{i}") for i in range(n)]


class MixamoGenerator(Generator):
    """MVP 第 1 步的动作来源：从本地 Mixamo 库按关键词检索 n 个动作，重定向成 R15。

    不是真正的生成，是检索；同一个 spec 重复调用（seed 不同）会依次往后取。
    原始文件在 library/mixamo_raw/（不进 git，再分发许可不明确）。
    """

    name = "mixamo"

    def __init__(self, settings=None, studio=None):
        super().__init__(settings, studio)
        from animgen.config import REPO_ROOT
        from animgen.tools.mixamo import MixamoLibrary

        root = Path(self.settings.get("dir", REPO_ROOT / "library" / "mixamo_raw"))
        if not root.is_absolute():
            root = REPO_ROOT / root
        self.lib = MixamoLibrary(root, self.settings.get("blender"))

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        from animgen.tools.mixamo import dump_to_candidate

        query = " ".join([spec.text, spec.category])
        hits = self.lib.search(query, k=n * (seed + 1))[n * seed:]
        if not hits:
            raise RuntimeError(f"Mixamo 库里没有和 {spec.text!r} 匹配的动作（{self.lib.root}）")
        out = []
        for i, (score, fbx) in enumerate(hits[:n]):
            cand = dump_to_candidate(self.lib.dump(fbx), f"{spec.clip}_r{seed}_c{i}", fps=spec.fps)
            cand.meta["retrieval_score"] = round(score, 3)
            out.append(cand)
        return out


def stale_prompts(kimodo: dict, metas: list[dict]) -> list[str]:
    """样本记录的 prompt 里，哪些在现在的 spec 里找不到。"""
    def texts(x):
        if isinstance(x, dict):
            return [t for k, v in x.items() for t in ([v] if k == "prompt" and isinstance(v, str) else texts(v))]
        return [t for v in x for t in texts(v)] if isinstance(x, list) else []

    now = {t.strip() for t in texts(kimodo)}
    used = [g["prompt"] for m in metas for g in (m.get("segments") or ([m] if m.get("prompt") else []))]
    return sorted({p for p in used if p.strip() not in now}) if now else []


class KimodoGenerator(Generator):
    """Kimodo（3090 PC 的 WSL 里）。只用 SOMA 权重（Kimodo-SOMA-RP-v1.2，NVIDIA Open Model License，可以商用），
    不用 Kimodo-SMPLX-RP（只许非商用研究）。

    一次生成存成一个 run：library/kimodo_runs/<clip>/r<seed>/sample_XX.json（scripts/kimodo_tools.py 写出，
    骨骼世界旋转，和 Mixamo dump 同格式），这里读出来重定向成 R15。
      - run 已存在（比如 PC 上生成后 git push、Mac 上 git pull）：直接读，不需要 GPU。
      - run 不存在且 mode = "wsl"（在 PC 的 Windows 上跑 animgen）：用 wsl.exe 调 kimodo_tools.py gen 现场生成。
      - run 不存在且 mode = "queue"（Mac 上）：通过 git 任务队列（animgen.jobqueue，分支 animgen-queue）
        交给 PC 上的 `animgen worker` 生成，等结果文件回传到本地 run 目录后照常读。
        可选设置：queue_remote（默认 origin）、queue_branch（默认 animgen-queue）、
        queue_timeout_s（默认 1800）、queue_poll_s（默认 10）。
    生成参数在 spec.kimodo（prompt、duration、keyposes 姿势约束；或 segments 多段时间轴，见 tools/timeline.py），
    见 scripts/kimodo_tools.py。
    """

    name = "kimodo"
    outputs_r15 = True  # 重定向在这里做完

    def __init__(self, settings=None, studio=None):
        super().__init__(settings, studio)
        from animgen.config import REPO_ROOT

        self.repo = REPO_ROOT
        root = Path(self.settings.get("runs_dir", "library/kimodo_runs"))
        self.runs = root if root.is_absolute() else REPO_ROOT / root

    def run_dir(self, spec: MotionSpec, seed: int) -> Path:
        return self.runs / spec.clip / f"r{seed}"

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        import json

        from animgen.tools.mixamo import dump_to_candidate

        from animgen.tools import pose_goal
        from animgen.tools.timeline import validate_spec

        spec = replace(spec, kimodo=pose_goal.compile_kimodo(spec.kimodo))  # 目标点 → 骨骼朝向，PC 只看到朝向
        errs = validate_spec(spec)
        if errs:
            raise ValueError("kimodo spec 有问题：\n- " + "\n- ".join(errs))
        d = self.run_dir(spec, seed)
        samples = sorted(d.glob("sample_*.json"))
        if len(samples) < n:
            mode = self.settings.get("mode")
            if mode == "queue":
                self._queue_run("gen", {"spec": spec.to_dict(), "seed": seed, "n": n})
            elif mode == "wsl":
                self._gen_wsl(spec, d, seed, n)
            else:
                raise RuntimeError(f"{d} 里只有 {len(samples)} 个样本，需要 {n} 个。请在 3090 PC 上生成"
                                   f"（mode = \"wsl\" 的配置跑 animgen preview，或直接跑 scripts/kimodo_tools.py gen）后同步过来，"
                                   f"或者在 Mac 上设 mode = \"queue\" 让 PC 上的 animgen worker 代跑")
            samples = sorted(d.glob("sample_*.json"))
            if len(samples) < n:
                raise RuntimeError(f"生成完了，但 {d} 里只有 {len(samples)} 个样本，需要 {n} 个")
        meta_p = d / "meta.json"
        smeta = {}
        if meta_p.exists():
            smeta = {m["sample"]: m for m in json.loads(meta_p.read_text(encoding="utf-8")).get("samples", [])
                     if isinstance(m, dict)}
        old = stale_prompts(spec.kimodo, list(smeta.values()))
        if old:  # PC 按 clip + 种子缓存：spec 改了、种子没换，拿回来的还是旧描述的动作（2026-12-22 捶胸改写白跑一次）
            raise RuntimeError(f"{d} 是按旧 prompt 生成的（{old[0][:60]}…），spec 改过后要换一个种子")
        out = []
        for i, f in enumerate(samples[:n]):
            dump = json.loads(f.read_text())
            cand = dump_to_candidate(dump, f"{spec.clip}_r{seed}_c{i}", fps=spec.fps, rig="soma")
            cand.meta["source_file"] = str(f.relative_to(self.repo)).replace("\\", "/")
            fc = kimodo_contacts(dump)
            if fc:
                cand.meta["foot_contacts"] = fc
            m = smeta.get(f.name, {})
            cand.meta["kimodo_prompt"] = m.get("prompt", spec.kimodo.get("prompt", ""))
            if m.get("segments"):
                cand.meta["kimodo_segments"] = m["segments"]
            if m:
                cand.meta["kimodo_variant"] = m.get("variant")
                cand.meta["kimodo_constraints"] = m.get("constraints")
            kps = pose_goal.variant_keyposes(spec.kimodo, m.get("variant"))
            pose_goal.anchor(cand, kps)
            pose_goal.aim_palms(cand, kps)
            out.append(cand)
        return out

    def _queue_run(self, kind: str, payload: dict) -> dict:
        """mode = "queue"：提交到 git 任务队列，等 PC worker 做完，结果文件已拷回本地仓库。"""
        from animgen import jobqueue

        remote = self.settings.get("queue_remote", jobqueue.DEFAULT_REMOTE)
        branch = self.settings.get("queue_branch", jobqueue.DEFAULT_BRANCH)
        job_id = jobqueue.submit(self.repo, kind, payload, remote=remote, branch=branch)
        print(f"[kimodo] 已提交队列任务 {job_id}，等 PC worker 处理……", flush=True)
        return jobqueue.wait(self.repo, job_id, timeout_s=float(self.settings.get("queue_timeout_s", 1800)),
                             poll_s=float(self.settings.get("queue_poll_s", 10)), remote=remote, branch=branch)

    def _gen_wsl(self, spec: MotionSpec, d: Path, seed: int, n: int) -> None:
        import json
        import subprocess
        import tempfile

        def wsl_path(p: Path) -> str:
            p = p.resolve()
            return f"/mnt/{p.drive[0].lower()}{p.as_posix()[2:]}" if p.drive else p.as_posix()

        venv = self.settings.get("wsl_venv", "~/ml/kimodo/.venv")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, dir=self.runs.parent, encoding="utf-8") as fh:
            json.dump(spec.to_dict(), fh, ensure_ascii=False)
            tmp = Path(fh.name)
        try:
            cmd = (f"cd {wsl_path(self.repo)} && source {venv}/bin/activate && "
                   f"python scripts/kimodo_tools.py gen {wsl_path(tmp)} {wsl_path(d)} --seed {seed} --n {n}")
            r = subprocess.run(["wsl.exe", "-d", self.settings.get("wsl_distro", "Ubuntu"), "--", "bash", "-lc", cmd],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                raise RuntimeError(f"Kimodo 生成失败：\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
        finally:
            tmp.unlink(missing_ok=True)

    def repair(self, cand: Candidate, frames: list[int], spec: MotionSpec) -> Candidate:
        """局部修复（第 5 步）：只重生成 frames = [起, 止] 这段，其余帧写成 Kimodo 的 fullbody 约束
        （scripts/kimodo_repair.py）。结果存在 <run>/repair_<sample>_<起>_<止>/，已存在就直接读（Mac 上也能用）；
        不存在时 mode = "wsl" 现场生成，mode = "queue" 交给 PC worker。出 repair_n（默认 3）个样本，返回接缝最平滑的一个，
        其余记在 meta["repair_alternatives"]。

        可选设置：repair_n、repair_cfg_weight（[文本, 约束]）、gpu_lock（默认 ~/ml/gpu.lock，空字符串不加锁）、
        repair_force（已有结果也重跑）。换说法写在 spec.kimodo["repair_prompt"]，没写就沿用原样本的 prompt。
        """
        import json

        from animgen.tools.mixamo import dump_to_candidate

        run_dir, sample, a, b = self._repair_target(cand, frames)
        out = run_dir / f"repair_{sample}_{a}_{b}"
        prompt = (spec.kimodo or {}).get("repair_prompt")
        meta = self._read_repair_meta(out, prompt)
        if meta is None or self.settings.get("repair_force"):
            if self.settings.get("mode") == "queue":
                self._queue_run("repair", {"clip": spec.clip, "run": self._rel(run_dir), "sample": sample,
                                           "frames": [a, b], "prompt": prompt,
                                           "force": bool(self.settings.get("repair_force"))})
            elif self.settings.get("mode") != "wsl":
                raise RuntimeError(f"{out} 里没有现成的修复结果。Kimodo 局部修复要在 3090 PC 上跑（mode = \"wsl\" 的配置，"
                                   f"或 WSL 里直接跑 scripts/kimodo_repair.py {run_dir.name} {sample} --frames {a} {b}），"
                                   f"再把 {out.name}/ 同步过来")
            else:
                self._repair_wsl(run_dir, sample, a, b, prompt)
            meta = self._read_repair_meta(out, prompt)
            if meta is None:
                raise RuntimeError(f"kimodo_repair.py 跑完了，但 {out} 里没有结果")
        best, others = self._pick_repair_sample(meta)
        f = out / best["sample"]
        rdump = json.loads(f.read_text())
        fixed = dump_to_candidate(rdump, f"{cand.id}_fix{a}_{b}", fps=spec.fps, rig="soma")
        fc = kimodo_contacts(rdump)
        if fc:
            fixed.meta["foot_contacts"] = fc
        fixed.meta.update({
            "source_file": self._rel(f),
            "repaired_from": cand.id,
            "repaired_frames": [a, b],
            "kimodo_prompt": best.get("prompt", meta.get("prompt")),
            "repair_metrics": best.get("metrics"),
            "repair_alternatives": [self._rel(out / s["sample"]) for s in others],
        })
        if best.get("segments"):
            fixed.meta["kimodo_segments"] = best["segments"]
        for k in ("kimodo_variant", "kimodo_constraints", "kimodo_segments"):
            if k in cand.meta:
                fixed.meta[k] = cand.meta[k]
        from animgen.tools import pose_goal

        kimodo = pose_goal.compile_kimodo(spec.kimodo or {})
        kps = pose_goal.variant_keyposes(kimodo, fixed.meta.get("kimodo_variant"))
        pose_goal.anchor(fixed, kps)
        pose_goal.aim_palms(fixed, kps)
        return fixed

    def _rel(self, p: Path) -> str:
        try:
            return str(p.resolve().relative_to(self.repo.resolve())).replace("\\", "/")
        except ValueError:
            return str(p).replace("\\", "/")

    def _repair_target(self, cand: Candidate, frames: list[int]) -> tuple[Path, str, int, int]:
        """cand.meta["source_file"]（run 里的 sample_XX.json）→ (run 目录, 样本名, 起, 止)。"""
        if not frames:
            raise ValueError("局部修复要给帧段 [起, 止]")
        a, b = int(min(frames)), int(max(frames))
        n = int(cand.meta.get("src_frames") or cand.frames or 0)  # 帧段是原样本的帧号（见 autofix.to_source_frames）
        if a < 0 or (n and b >= n):
            raise ValueError(f"帧段 [{a}, {b}] 超出候选 {cand.id} 原样本的 0..{n - 1}")
        src = cand.meta.get("source_file")
        if not src:
            raise ValueError(f"候选 {cand.id} 没有 source_file，不是从 Kimodo run 读出来的，没法局部修复")
        p = Path(src)
        if not p.is_absolute():
            p = self.repo / p
        if not p.name.startswith("sample_") or p.suffix != ".json":
            raise ValueError(f"source_file 应该指向 run 里的 sample_XX.json：{src}")
        return p.parent, p.stem, a, b

    @staticmethod
    def _read_repair_meta(out: Path, prompt: str | None) -> dict | None:
        """读已有的修复结果；不存在、样本缺失或 prompt 对不上时返回 None。"""
        import json

        mp = out / "meta.json"
        if not mp.exists():
            return None
        meta = json.loads(mp.read_text(encoding="utf-8"))
        samples = [s for s in meta.get("samples", []) if isinstance(s, dict) and (out / s.get("sample", "")).exists()]
        if not samples or (prompt and meta.get("prompt") != prompt):
            return None
        return {**meta, "samples": samples}

    @staticmethod
    def _pick_repair_sample(meta: dict) -> tuple[dict, list[dict]]:
        """按接缝处角速度跳变（各接缝取最大）从小到大排，取第一个。没有指标时保持原顺序。"""
        def seam(s: dict) -> float:
            sj = (s.get("metrics") or {}).get("seam_jerk_deg") or {}
            return max((float(v.get("new", 0.0)) for v in sj.values()), default=0.0)

        ranked = sorted(meta["samples"], key=seam)
        return ranked[0], ranked[1:]

    def _repair_wsl(self, run_dir: Path, sample: str, a: int, b: int, prompt: str | None) -> None:
        import shlex
        import subprocess

        def wsl_path(p: Path) -> str:
            p = p.resolve()
            return f"/mnt/{p.drive[0].lower()}{p.as_posix()[2:]}" if p.drive else p.as_posix()

        venv = self.settings.get("wsl_venv", "~/ml/kimodo/.venv")
        lock = self.settings.get("gpu_lock", "~/ml/gpu.lock")
        args = [wsl_path(run_dir), sample, "--frames", str(a), str(b), "--n", str(int(self.settings.get("repair_n", 3)))]
        if prompt:
            args += ["--prompt", prompt]
        cw = self.settings.get("repair_cfg_weight")
        if cw:
            args += ["--cfg_weight", *[str(float(x)) for x in cw]]
        py = "python scripts/kimodo_repair.py " + " ".join(shlex.quote(x) for x in args)
        cmd = (f"cd {shlex.quote(wsl_path(self.repo))} && source {venv}/bin/activate && export HF_HUB_OFFLINE=1 && "
               + (f"flock {lock} {py}" if lock else py))  # lock 不加引号，让 ~ 展开
        r = subprocess.run(["wsl.exe", "-d", self.settings.get("wsl_distro", "Ubuntu"), "--", "bash", "-lc", cmd],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"Kimodo 局部修复失败：\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")


def kimodo_contacts(dump: dict) -> dict[str, str] | None:
    """Kimodo 样本自带的逐帧触地标记（6 列：左脚 3 个点、右脚 3 个点）→ {"LeftFoot": "0011…", "RightFoot": …}，
    任一点触地算这只脚触地。循环动作用它找落脚帧、量站立脚滑动（R15 的脚是一整块，用几何高度判断触地不准）。"""
    fc = dump.get("foot_contacts")
    if not fc or not isinstance(fc[0], list) or len(fc[0]) < 2:
        return None
    h = len(fc[0]) // 2
    return {"LeftFoot": "".join("1" if any(r[:h]) else "0" for r in fc),
            "RightFoot": "".join("1" if any(r[h:]) else "0" for r in fc)}


class ProgramGenerator(Generator):
    """动作程序：agent 会话（任何前沿模型）自己写分轨道的节奏和目标，这里编译成 R15 动作。
    不需要 PC、不联网、不调 API；换 seed 没有意义，要新候选就多写一个 variant 或改程序。"""

    name = "program"

    @staticmethod
    def programs(spec: MotionSpec) -> list[dict[str, Any]]:
        p = spec.program or {}
        vs = p.get("variants") if "variants" in p else [p] if p else []
        if not vs:
            raise ValueError(f"{spec.clip} 没有写动作程序：在 spec 里加 program.variants，写法见 .agents/skills/animgen-program/SKILL.md")
        base = {"fps": spec.fps, "frames": spec.frames, "loop": spec.loop}
        return [{**base, **v} for v in vs]

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        from animgen.tools.program import build

        return [build(p, f"{spec.clip}_r{seed}_c{i}") for i, p in enumerate(self.programs(spec))]


class MotionBricksGenerator(Generator):
    name = "motionbricks"
    outputs_r15 = False

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        raise NotImplementedError(f"MotionBricks 服务未接入：{self.settings.get('endpoint')}")


REGISTRY: dict[str, type[Generator]] = {
    g.name: g for g in (FakeGenerator, RobloxGenerateAnimation, MixamoGenerator, KimodoGenerator, ProgramGenerator, MotionBricksGenerator)
}


def make_generators(cfg_generators: dict[str, Any], studio) -> dict[str, Generator]:
    gens = {}
    for name in cfg_generators.get("enabled", []):
        if name not in REGISTRY:
            raise ValueError(f"未知生成器 {name!r}，可选：{', '.join(REGISTRY)}")
        gens[name] = REGISTRY[name](cfg_generators.get(name, {}), studio)
    return gens


def default_generator(cfg_generators: dict[str, Any]) -> str:
    """spec 没指定时用哪个：配置的 default，没写就是 enabled 里的第一个。"""
    on = cfg_generators.get("enabled", [])
    d = cfg_generators.get("default") or (on[0] if on else "")
    if d not in on:
        raise ValueError(f"[generators] default = {d!r} 不在 enabled {on} 里")
    return d


def route(gens: dict[str, Generator], spec: MotionSpec, cfg_generators: dict[str, Any]) -> Generator:
    """这个 spec 由谁生成：spec 点名的优先；没点名就看写了动作程序还是 Kimodo 参数；都没有用配置的默认。"""
    if spec.router_hint in gens:
        return gens[spec.router_hint]
    if spec.router_hint in ("program", "kimodo"):
        raise ValueError(f"spec 指定了生成器 {spec.router_hint}，但配置 [generators] enabled 里没有它")
    for name in ("program", "kimodo"):
        if getattr(spec, name) and name in gens:
            return gens[name]
    return gens[default_generator(cfg_generators)]


# ---------------------------------------------------------------------------
def _fake_motion(cid: str, spec: MotionSpec, phase: float, slide: float) -> Candidate:
    n = spec.frames
    rot: dict[str, list[list[float]]] = {}
    for j_idx, joint in enumerate(r15.JOINTS):
        amp = 0.4 if "Arm" in joint else 0.15
        track = []
        for f in range(n):
            # 首尾两帧回到 0（即 idle_default），中间摆动
            env = math.sin(math.pi * f / (n - 1))
            track.append([amp * env * math.sin(2 * math.pi * f / n + phase + j_idx), 0.0, 0.0])
        rot[joint] = track
    root = [[0.0, 0.3 * math.sin(math.pi * f / (n - 1)), 0.0] for f in range(n)]
    feet = {
        foot: [[(-0.5 if foot == "LeftFoot" else 0.5) + slide * f / n, 0.0, 0.0] for f in range(n)]
        for foot in r15.FEET
    }
    return Candidate(id=cid, source="fake", rig="R15", fps=spec.fps, frames=n,
                     rotations=rot, root=root, foot_pos=feet)
