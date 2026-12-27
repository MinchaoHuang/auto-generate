"""流水线里传递的数据结构。全部是普通 dataclass，可以直接存成 JSON。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

Vec3 = list[float]


@dataclass
class MotionSpec:
    """motion spec，字段对应立项书里的示例。"""

    clip: str
    category: str
    text: str
    request: str = ""  # 用户的原句，一个字不改；评审和特效作者以它为准，text 是作者自己写的动作描述
    router_hint: str = "roblox_generate"
    rig: str = "R15"
    fps: int = 30
    frames: int = 60
    loop: bool = False
    priority: str = "Action"
    start_pose: str | None = "idle_default"
    end_pose: str | None = "idle_default"
    keyframes: list[dict[str, Any]] = field(default_factory=list)
    contacts: dict[str, list[list[int]]] = field(default_factory=dict)
    test_bodies: list[str] = field(default_factory=lambda: ["Masculine", "Feminine"])
    n_candidates: int = 4
    vfx: list[dict[str, Any]] = field(default_factory=list)
    procedural: list[str] = field(default_factory=list)
    kimodo: dict[str, Any] = field(default_factory=dict)  # Kimodo 生成参数：prompt、duration、keyposes，见 scripts/kimodo_tools.py
    program: dict[str, Any] = field(default_factory=dict)  # 动作程序：{"variants": [程序, ...]}，写法见 tools/program.py
    force: dict[str, Any] = field(default_factory=dict)  # 力度层：{"preset": 名字, "mode": "replace" | "both" | "off"}，不写就按描述自动判断，见 force_layer.auto_plan
    conform: dict[str, Any] = field(default_factory=dict)  # 裁剪 / 变速 / 起止过渡参数，见 tools/motion_ops.conform

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "MotionSpec":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Candidate:
    """一个候选动作。rotations: 关节 → 每帧欧拉角（弧度，XYZ）；root: 每帧根位置（stud）。

    foot_pos 是可选的每帧脚部世界坐标，硬指标算脚滑时用；真实数据由重定向或 Studio FK 填。
    """

    id: str
    source: str  # 生成器名
    rig: str
    fps: int
    frames: int
    rotations: dict[str, list[Vec3]]
    root: list[Vec3]
    foot_pos: dict[str, list[Vec3]] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Issue:
    check: str
    frames: list[int]
    detail: str
    severity: str = "error"  # error | warn


@dataclass
class CheckResult:
    candidate_id: str
    ok: bool
    issues: list[Issue] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)


@dataclass
class Capture:
    candidate_id: str
    temp_anim_id: str
    frames: dict[str, list[str]]  # 体型 → 截帧图片路径
    video: dict[str, str] = field(default_factory=dict)  # 体型 → 录屏路径（可选）


@dataclass
class Review:
    candidate_id: str
    score: float  # 0–1
    notes: list[str] = field(default_factory=list)
    model: str = ""


@dataclass
class Decision:
    kind: str  # repair | edit_spec | switch_model | give_up
    reason: str = ""
    target: str | None = None  # repair：候选 id
    frames: list[int] = field(default_factory=list)  # repair：要重做的帧段 [start, end]
    new_spec: dict[str, Any] | None = None  # edit_spec
    model: str | None = None  # switch_model：生成器名


@dataclass
class VfxPlan:
    markers: list[dict[str, Any]]  # [{name, frame}]，写进 KeyframeSequence 的 KeyframeMarker
    luau: str  # 运行时脚本，用 GetMarkerReachedSignal 触发
    procedural_luau: str = ""
    templates_used: list[str] = field(default_factory=list)
