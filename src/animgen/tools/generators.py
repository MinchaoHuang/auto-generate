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


class KimodoGenerator(Generator):
    """Kimodo 推理服务（3090 PC）。只用 SOMA 权重（商用可），不用 Kimodo-SMPLX-RP。"""

    name = "kimodo"
    outputs_r15 = False

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        raise NotImplementedError(f"Kimodo 服务未接入：{self.settings.get('endpoint')}")

    def repair(self, cand: Candidate, frames: list[int], spec: MotionSpec) -> Candidate:
        raise NotImplementedError("Kimodo 局部修复未接入")


class MotionBricksGenerator(Generator):
    name = "motionbricks"
    outputs_r15 = False

    def generate(self, spec: MotionSpec, n: int, seed: int = 0) -> list[Candidate]:
        raise NotImplementedError(f"MotionBricks 服务未接入：{self.settings.get('endpoint')}")


REGISTRY: dict[str, type[Generator]] = {
    g.name: g for g in (FakeGenerator, RobloxGenerateAnimation, MixamoGenerator, KimodoGenerator, MotionBricksGenerator)
}


def make_generators(cfg_generators: dict[str, Any], studio) -> dict[str, Generator]:
    gens = {}
    for name in cfg_generators.get("enabled", []):
        if name not in REGISTRY:
            raise ValueError(f"未知生成器 {name!r}，可选：{', '.join(REGISTRY)}")
        gens[name] = REGISTRY[name](cfg_generators.get(name, {}), studio)
    return gens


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
