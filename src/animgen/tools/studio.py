"""Studio 端客户端：生成、搭 KeyframeSequence、播放截帧。

- FakeStudio：不连 Studio，写 1×1 占位 PNG。
- OfflineStudio（offline_studio.py）：不连 Studio，用 Blender 按同样的体型和机位渲染；特效见 offline_fx.py。
- MCPStudio：通过 Roblox Studio 内置 MCP server 调用（execute_luau、screen_capture、start_stop_play）。
  Studio 必须开着。具体 Luau 在仓库根目录 studio/src/。
  实测（2026-12-17，Studio 0.751 / StudioMCP 1.0.0）：
  - 外部客户端直接用 stdio 启动 /Applications/RobloxStudio.app/Contents/MacOS/StudioMCP 即可，
    每次调用都要带 studio_id（先调 list_roblox_studios；进程刚启动时可能要等几秒才列得出）。
  - 编辑模式下 Animator:StepAnimations 逐帧推进 + screen_capture 截帧可行，中间姿势截得到。
    screen_capture 必须带 capture_id，可带 camera_position / look_at_position，单次约 0.4 秒。
  - execute_luau 之间 _G 会保留，可以跨调用保存 track。
  - 这一版 MCP 没有 generate_animation（调用报 "Tool handler not found"），
    只有 generate_animation_from_video。
来源：https://create.roblox.com/docs/studio/mcp
"""

from __future__ import annotations

import contextlib
import math
import struct
import subprocess
import time
import uuid
import zlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from animgen.config import REPO_ROOT
from animgen.datatypes import Candidate
from animgen.tools import airborne
from animgen.tools.motion_ops import clearance, contact_track

LUAU_DIR = REPO_ROOT / "studio" / "src"


class StudioClient(ABC):
    @abstractmethod
    def generate_animation(self, text: str, cid: str) -> Candidate: ...

    @abstractmethod
    def build_keyframe_sequence(self, cand: Candidate, markers: list[dict[str, Any]] | None = None) -> str:
        """关节数据 → KeyframeSequence → 临时动画 ID（RegisterKeyframeSequence，只在 Studio 内有效）。"""

    @abstractmethod
    def capture(self, temp_id: str, bodies: list[str], out_dir: Path, n_frames: int = 6,
                loop: bool = False, *, times: list[float] | None = None, trace: dict | None = None,
                side: bool = False, view: View | None = None) -> dict[str, list[str]]:
        """在每种体型上播放并截帧，返回 体型 → 图片路径。loop=True（走跑待机循环）：从侧面拍，
        n_frames 帧均匀取在一个周期里（不含和第 0 帧相同的最后一帧）。
        times 指定秒数，省略时按实际轨道时长等分。trace 记录截帧前的轨道读数。side=True 从正侧面补拍。
        view 是 capture_view 给的机位，省略时用 CAPTURE_CAM。"""

    def preview_vfx(self, temp_id: str, plan: dict[str, Any], bodies: list[str], elements: list[str],
                    out_dir: Path, shot_frames: list[int], fps: int) -> dict[str, Any]:
        """挂上特效逐帧播放（编辑模式），记录每个 marker 实际触发的时间，在 shot_frames 截图。"""
        raise NotImplementedError

    def procedural_check(self, temp_id: str, plan: dict[str, Any], body: str, fade_in: float,
                         fps: int, frames: int, fade_out: float = 0.3, ground: str = "flat") -> dict[str, Any]:
        """在 playtest 里从 idle 淡入播放，叠上程序化修饰，逐帧量脚底高度、脚滑和头部朝向。"""
        raise NotImplementedError

    def publish_animation(self, cand: Candidate, markers: list[dict[str, Any]], name: str, description: str,
                          creator: dict[str, Any] | None, update_target: str | None = None) -> str:
        """把带 marker 的 KeyframeSequence 发布成 Roblox Animation 资产，返回 rbxassetid://<id>&version=<n>。
        这是对外操作：只有 `animgen publish --upload` 会调。"""
        raise NotImplementedError

    def install_viewer(self, clip: str, config_luau: str, plan_luau: str | None, ks_names: list[str], brushes: dict[str, str] | None = None) -> dict[str, Any]:
        """把候选查看器装进测试 place（ReplicatedStorage.AnimgenViewer + StarterPlayerScripts 里的 LocalScript），
        playtest 时人自己按键切换候选看播放和特效。不保存、不发布。"""
        raise NotImplementedError


def _png_1x1(path: Path, rgb=(128, 128, 128)) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    raw = b"\x00" + bytes(rgb)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


# 截帧相机：(位置, 看向)，以 HumanoidRootPart 为原点，按体型大小 k 等比放大。capture 和 sheet_crop 共用
CAPTURE_CAM = {"clip": ((4.0, 1.0, -7.5), (0.0, -0.5, 0.0)), "loop": ((8.0, 0.6, -1.0), (0.0, -0.5, 0.0))}
CAPTURE_FOV_DEG = 70.0  # Studio 编辑相机默认竖直 FOV


def camera_scale(height: float, width: float) -> float:
    """高个或宽的体型拉远镜头。"""
    return max(1.0, height / 5.0, width / 2.6)


View = tuple[tuple[float, float, float], tuple[float, float, float]]


def capture_view(cand: Candidate, loop: bool = False) -> View:
    """截这个动作用的机位 (位置, 看向)。整段都在画面里就用 CAPTURE_CAM；往前冲、跳得远会出画的，
    相机对准路线中点再往后拉，角度不变（2026-12-26 冲撞动作在真人体型上后半段全在画外，评审没图可看）。"""
    cam, look = CAPTURE_CAM["loop" if loop else "clip"]

    def fits(view: View) -> bool:
        x0, y0, x1, y1 = sheet_crop(cand, loop, view=view)
        return x0 > -0.85 and x1 < 0.85 and y0 > -0.5 and y1 < 0.5

    if not cand.root or fits((cam, look)):
        return cam, look
    mid = [1.1 * (min(v) + max(v)) / 2 for v in zip(*cand.root)]
    for i in range(21):
        k = 1 + 0.1 * i
        view = (tuple(round(m + k * v, 3) for m, v in zip((mid[0], 0.0, mid[2]), cam)), (round(mid[0], 3), look[1], round(mid[2], 3)))
        if fits(view):
            break
    return view


VFX_CAM: dict[str, View] = {"front": ((4.5, 1.6, -8.5), (0.0, 0.3, -0.8)),  # 右前方看动作
                            "game": ((1.5, 4.2, 10.5), (0.0, 0.6, -2.5))}  # 玩家在游戏里的视角，在角色背后偏上


def vfx_view(plan: dict[str, Any], height: float, name: str) -> View:
    """特效预览的机位 (位置, 看向)，相对 HumanoidRootPart。计划里 view.zoom 拉远，view.shift [左, 上, 前] 平移（冲出去的动作用）。"""
    v = plan.get("view") or {}
    k = max(1.0, height / 5.0) * float(v.get("zoom", 1.0)) * 0.85
    left, up, ahead = v.get("shift", (0, 0, 0))
    eye, at = (tuple(k * a + b for a, b in zip(p, (-left, up, -ahead))) for p in VFX_CAM[name])
    return eye, at


def sheet_crop(cand: Candidate, loop: bool = False, margin: float = 0.75, view: View | None = None) -> list[float]:
    """整段动作里角色在截帧画面上的范围（FK 投影，四周留 margin stud），给联系表裁剪用。view 是 capture_view 给的机位。
    返回 [x0, y0, x1, y1]：以画面中心为原点、画面高为单位，x 向右、y 向下。所有帧共用一个范围，位移和腾空仍看得出来。"""
    import math

    from animgen.tools.motion_ops import fk_frame

    fixed = CAPTURE_CAM["loop" if loop else "clip"]
    cam, look = view or fixed
    # 真人体型腿长，除掉 camera_scale 之后位移和脚的位置仍比标准骨架远到 1.2 倍；机位跟着位移调过的动作按这个留余地
    far = 1.0 if (cam, look) == fixed else 1.2
    unit = lambda v: [c / math.sqrt(sum(x * x for x in v)) for c in v]  # noqa: E731
    cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]  # noqa: E731
    fwd = unit([look[i] - cam[i] for i in range(3)])
    right = unit(cross(fwd, [0.0, 1.0, 0.0]))
    up = cross(right, fwd)
    scale = 0.5 / math.tan(math.radians(CAPTURE_FOV_DEG) / 2)
    xs, ys = [], []
    for f in range(cand.frames):
        extra = [(far - 1) * v for v in cand.root[f]] if cand.root else [0.0] * 3
        for name, (_, pos) in fk_frame(cand, f).items():
            if name == "HumanoidRootPart":  # 看不见，也不跟着动作走
                continue
            d = [pos[0] + extra[0] - cam[0], pos[1] * (far if pos[1] < 0 else 1.0) - cam[1], pos[2] + extra[2] - cam[2]]
            z = max(1.0, sum(a * b for a, b in zip(d, fwd)))
            px, py, m = (sum(a * b for a, b in zip(d, right)) * scale / z,
                         -sum(a * b for a, b in zip(d, up)) * scale / z, margin * scale / z)
            xs += [px - m, px + m]
            ys += [py - m, py + m]
    return [round(v, 4) for v in (min(xs), min(ys), max(xs), max(ys))]


class FakeStudio(StudioClient):
    def __init__(self, settings: dict[str, Any] | None = None):
        self.settings = settings or {}
        self._n = 0

    def generate_animation(self, text: str, cid: str) -> Candidate:
        raise NotImplementedError("FakeStudio 不生成动画；假数据请用 fake 生成器")

    def build_keyframe_sequence(self, cand: Candidate, markers=None) -> str:
        self._n += 1
        return f"rbxtemp://fake/{self._n}"

    def capture(self, temp_id: str, bodies: list[str], out_dir: Path, n_frames: int = 6,
                loop: bool = False, *, times: list[float] | None = None, trace: dict | None = None,
                side: bool = False, view: View | None = None) -> dict[str, list[str]]:
        out_dir.mkdir(parents=True, exist_ok=True)
        frames: dict[str, list[str]] = {}
        for body in bodies:
            paths = []
            if trace is not None:
                trace[body] = {"mode": "fake", "track_s": None}
            for i in range(len(times) if times is not None else n_frames):
                p = out_dir / f"{body}_{i:02d}.png"
                _png_1x1(p)
                paths.append(str(p))
            frames[body] = paths
        return frames

    def preview_vfx(self, temp_id, plan, bodies, elements, out_dir, shot_frames, fps, views=("front",)):
        out_dir.mkdir(parents=True, exist_ok=True)
        shots: dict[str, list[str]] = {}
        for el in elements:
            for body in bodies:
                key = f"{el}/{body}"
                shots[key] = []
                for f in shot_frames:
                    p = out_dir / f"{el}_{body}_{f:03d}.png"
                    _png_1x1(p)
                    shots[key].append(str(p))
        fired = [{"marker": m["name"], "time": m["frame"] / fps} for m in plan.get("markers", [])]
        return {"shots": shots, "fired": {key: fired for key in shots}}

    def procedural_check(self, temp_id, plan, body, fade_in, fps, frames, fade_out=0.3, ground="flat"):
        return {"layers": [p["layer"] for p in plan.get("procedural", [])], "without": {}, "with": {}}

    def locomotion_check(self, plan, body, natural_speed, cases=None, seconds=3.0, stance_frac=0.3,
                         repeats=1, samples_dir=None):
        return {"natural_speed": natural_speed, "cases": {}, "fake": True}

    def install_viewer(self, clip, config_luau, plan_luau, ks_names, brushes=None):
        return {"installed": True, "missing": [], "fake": True}

    def publish_animation(self, cand, markers, name, description, creator, update_target=None):
        if update_target:
            aid = update_target.split("rbxassetid://")[-1].split("&")[0]
            ver = int(self.settings.get("_fake_version", 1)) + 1
            self.settings["_fake_version"] = ver
            return f"rbxassetid://{aid}&version={ver}"
        self._n += 1
        return f"rbxassetid://{900000 + self._n}&version=1"


@contextlib.contextmanager
def studio_lock():
    """几个作者子代理会同时截特效图，镜头和时间轴只有一份，排队用。进程退出时系统自动放锁。"""
    import fcntl
    import tempfile

    with open(Path(tempfile.gettempdir()) / "animgen_studio.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


class BlankCapture(RuntimeError):
    """一个体型的所有帧完全相同。"""


class MCPStudio(StudioClient):
    """通过 Studio 自带的 StudioMCP（stdio）执行 studio/src/*.luau，再用 screen_capture 拿图。

    安全：只在未发布的空 place（PlaceId 0）或配置 [studio].allowed_place_ids 里的测试 place 上操作，
    其他 place 直接拒绝，避免误改游戏正式 place。所有东西放在 workspace.AnimgenStage（设置 stage 可改名）和
    ServerStorage.AnimgenKS 里，不保存、不发布。
    """

    # 测试体型优先用 place 里 workspace.AnimgenTestRigs/<体型名> 的官方 rig（studio/animgen_test.rbxl：
    # Masculine / Feminine 是 Rig Generator 的 Rthro 男女体型，另有 Mannequin、Block）。
    # 找不到时退回 HumanoidDescription 比例参数做的近似体型。
    BODIES = {"Masculine": (0.0, 0.0), "Feminine": (1.0, 1.0)}

    def __init__(self, settings: dict[str, Any] | None = None):
        self.settings = settings or {}
        self._mcp = None

    @property
    def mcp(self):
        if self._mcp is None:
            from animgen.tools.mcp_stdio import STUDIO_MCP, StudioMCPClient

            self._mcp = StudioMCPClient(self.settings.get("mcp_binary", STUDIO_MCP), self.settings.get("studio_name"))
            try:
                self._guard_place()
            except Exception:
                self._mcp.close()
                self._mcp = None
                raise
            stage = self.settings.get("stage", "AnimgenStage")
            if stage != "AnimgenStage":  # 几个会话共用一个 Studio 时各用各的台子，互不动对方的 rig
                run = self._mcp.luau
                self._mcp.luau = lambda code, *a, **k: run(code.replace("AnimgenStage", stage), *a, **k)
        return self._mcp

    def _guard_place(self) -> None:
        pid = int(self._mcp.luau("return game.PlaceId").strip() or -1)
        allowed = {0, *map(int, self.settings.get("allowed_place_ids", []))}
        if pid not in allowed:
            raise RuntimeError(f"当前 Studio 打开的 place {pid} 不在测试白名单里；请开一个空 Baseplate 或把测试 place 加进 allowed_place_ids")

    @staticmethod
    def _module(name: str) -> str:
        """把 studio/src/<name>.luau 包成一个立即执行的函数，返回模块值。"""
        body = (LUAU_DIR / f"{name}.luau").read_text(encoding="utf-8").replace("--!strict", "")
        body = body.replace("require(script.Parent.R15Hierarchy)", "__R15Hierarchy")
        return f"(function()\n{body}\nend)()"

    def generate_animation(self, text, cid):
        raise NotImplementedError("Studio 0.751 的 MCP 没有 generate_animation（2026-12-17 实测）")

    def build_keyframe_sequence(self, cand: Candidate, markers: list[dict[str, Any]] | None = None) -> str:
        import json as _json

        lp = cand.meta.get("loop") or {}
        looped = bool(lp) and "error" not in lp
        data = {"id": cand.id, "fps": cand.fps, "frames": cand.frames, "loop": looped,
                "priority": cand.meta.get("priority") or ("Movement" if looped and lp.get("speed", 0) > 0.5 else
                                                          "Idle" if looped else "Action"),
                "rotations": cand.rotations, "root": cand.root, "markers": markers or [], "clearance": clearance(cand),
                "air": airborne.air_spans(cand),
                "contact": contact_track(cand) if self.settings.get("contact_fit", True) else None}
        payload = _json.dumps(data, separators=(",", ":"))
        code = (
            "local __R15Hierarchy = " + self._module("R15Hierarchy") + "\n"
            "local build = " + self._module("BuildKeyframeSequence") + "\n"
            f"local data = game:GetService('HttpService'):JSONDecode([==[{payload}]==])\n"
            "local ss = game:GetService('ServerStorage')\n"
            "local folder = ss:FindFirstChild('AnimgenKS') or Instance.new('Folder', ss)\n"
            "folder.Name = 'AnimgenKS'\n"
            "local old = folder:FindFirstChild(data.id); if old then old:Destroy() end\n"
            "local kfs, tempId = build(data)\n"
            "_G.AnimgenClear = _G.AnimgenClear or {}\n"
            "_G.AnimgenClear[tempId] = {clear = data.clearance, air = data.air, fps = data.fps, contact = data.contact, name = data.id}\n"
            "kfs.Parent = folder\n"
            "return tempId"
        )
        return self.mcp.luau(code, timeout=180).strip()

    def missing_bodies(self) -> list[str]:
        """配置要的体型里，测试 place 没有模板的。没有模板时截帧会悄悄换成方块人。"""
        want = [b for b in self.settings.get("test_bodies", []) if b != "Block"]
        found = self.mcp.luau("local f = workspace:FindFirstChild('AnimgenTestRigs') local t = {} "
                              "if f then for _, m in f:GetChildren() do t[#t + 1] = m.Name end end return table.concat(t, ',')")
        return [b for b in want if b not in found.strip().split(",")]

    def _setup_rig(self, temp_id: str, body: str, bi: int, *, preview: bool = False, z: float = 0) -> tuple[float, float, float, float, float]:
        """把第 bi 个体型的 rig 摆到台上并加载动画（_G.AnimgenP / _G.AnimgenPlayState）。返回 长度、HRP 高度、高、宽、x。"""
        bt, prop = self.BODIES.get(body, (0.0, 0.0))
        # 离开原点，避免 place 里原有的东西挡镜头。预览放在另一侧、状态单独存，和特效播放互不停止轨道。
        x = (float(self.settings.get("stage_x", 200.0)) + 40.0 * bi) * (-1 if preview else 1)
        self._scope = "local _G = _G.AnimgenPreview " if preview else ""
        init = "_G.AnimgenPreview = {} " + self._scope if preview else ""
        self._session = uuid.uuid4().hex
        setup = f"""
local sharedG = _G -- 搭动作时存的贴地数据在共享表里，预览的 _G 是单独一份
{init}
local stage = workspace:FindFirstChild('AnimgenStage') or Instance.new('Folder', workspace)
stage.Name = 'AnimgenStage'
local tmpl = workspace:FindFirstChild('AnimgenTestRigs') and workspace.AnimgenTestRigs:FindFirstChild('{body}')
local name = '{"Preview_" if preview else ""}' .. (tmpl and 'Test_' or 'Proxy_') .. '{body}'
local rig = stage:FindFirstChild(name)
for _, o in stage:GetChildren() do -- 别的体型顺序留下的 rig 可能站在同一个位置（2026-12-22 踩过），挪开
	if o ~= rig and o:IsA('Model') and math.abs(o:GetPivot().Position.X - {x}) < 1 then o:PivotTo(CFrame.new({x}, o:GetPivot().Position.Y, 600)) end
end
if rig and not rig:GetAttribute('AnimgenY') then rig:Destroy() rig = nil end -- 旧版留下的，高度可能被挪过
if not rig then
	if tmpl then
		rig = tmpl:Clone()
		rig:PivotTo(CFrame.new({x}, tmpl:GetPivot().Position.Y, {z}))
	else
		local d = Instance.new('HumanoidDescription'); d.BodyTypeScale = {bt}; d.ProportionScale = {prop}
		rig = game:GetService('Players'):CreateHumanoidModelFromDescription(d, Enum.HumanoidRigType.R15)
		rig:PivotTo(CFrame.new({x}, 3.2, {z}))
	end
	rig.Name = name; rig.Parent = stage
	rig.HumanoidRootPart.Anchored = true
	-- 新建时把 rig 放到地面上：静止姿势下包围盒底面贴住下方地面（模板 rig 插入时可能悬空）
	local cf, size = rig:GetBoundingBox()
	local rp = RaycastParams.new() rp.FilterDescendantsInstances = {{rig}} rp.FilterType = Enum.RaycastFilterType.Exclude
	local hit = workspace:Raycast(cf.Position, Vector3.new(0, -200, 0), rp)
	local groundY = hit and hit.Position.Y or 0
	rig:PivotTo(rig:GetPivot() + Vector3.new(0, groundY - (cf.Position.Y - size.Y / 2), 0))
	rig:SetAttribute('AnimgenY', rig:GetPivot().Position.Y)
end
-- 每次都摆回本体型的位置：复用上一次留下的 rig 时，相机位置可能已经变了（2026-12-17 踩过：截出空画面）
rig:PivotTo(CFrame.new({x}, rig:GetAttribute('AnimgenY'), {z}))
local P = {self._module("PlayAndCapture")}
local animator = rig.Humanoid:FindFirstChildOfClass('Animator') or Instance.new('Animator', rig.Humanoid)
for _, t in animator:GetPlayingAnimationTracks() do t:Stop(0) end
animator:StepAnimations(0.5) -- 播到头的轨道会自己淡出约 0.1 秒，不推进过去，第 0 帧截到的就是新旧两条的混合（2026-12-22 击倒动作踩过）
local clr = (sharedG.AnimgenClear or {{}})['{temp_id}'] or {{}}
local PL = {self._module("ProceduralLayers")}
local fit = PL.rootFit(rig, clr.clear, clr.fps, clr.air)
P.setup("{temp_id}", rig, fit)
P.captureId = '{self._session}'
_G.AnimgenP = P
local st = _G.AnimgenPlayState
-- 刚注册的临时 ID 要异步加载，Length 为 0 时还没加载好（2026-12-17 实测：不等的话第一个体型全是第 0 帧）
local t0 = os.clock()
while st.track.Length == 0 and os.clock() - t0 < 10 do task.wait() end
if clr.contact and st.track.Length > 0 then
	-- 编辑模式改 Transform 不带动部件，所以把按体型修好的姿势逐帧烘成这个体型专用的临时动画再播
	local id2 = P.bake(rig, clr.name, '{body}', fit, PL.contactFit(rig, clr.contact))
	st.track:Stop(0)
	animator:StepAnimations(0.5)
	P.setup(id2, rig, nil)
	t0 = os.clock()
	while st.track.Length == 0 and os.clock() - t0 < 10 do task.wait() end
end
animator:StepAnimations(0) P.fit()
local _, size = rig:GetBoundingBox()
return string.format('%f %f %f %f', st.track.Length, rig.HumanoidRootPart.Position.Y, size.Y, math.max(size.X, size.Z))
"""
        parts = self.mcp.luau(setup).strip().split()
        length, hrp_y, height, width = (float(v) for v in parts) if len(parts) == 4 else (0.0, 3.2, 5.0, 2.0)
        if length <= 0:
            raise RuntimeError(f"{temp_id} 在 {body} 上加载失败（Length=0）")
        return length, hrp_y, height, width, x

    def _capture_guard(self) -> str:
        return (self._scope + f"assert(_G.AnimgenP.captureId == '{self._session}', "
                "'Studio capture session changed, stop concurrent previews') ")

    def _seek(self, t: float) -> float:
        raw = self.mcp.luau("do " + self._capture_guard() +
                            f"_G.AnimgenP.seek({t}) end task.wait() task.wait() " + self._capture_guard() +
                            "return tostring(_G.AnimgenPlayState.track.TimePosition)")
        pos = float(raw.strip())
        if not math.isfinite(pos) or abs(pos - t) > .002:
            raise RuntimeError(f"Studio 轨道时间异常，要求 {t:.4f}s，实测 {pos:.4f}s，已停止截帧")
        return pos

    def capture(self, temp_id: str, bodies: list[str], out_dir: Path, n_frames: int = 6, loop: bool = False,
                *, times: list[float] | None = None, trace: dict | None = None,
                side: bool = False, view: View | None = None) -> dict[str, list[str]]:
        """截帧。屏幕熄过或 Studio 窗口被挡住后，视口会停在白屏（2026-12-22 实测），这时把 Studio 叫到前台再截一次。"""
        try:
            return self._capture(temp_id, bodies, out_dir, n_frames, loop, times, trace, side, view)
        except BlankCapture:
            subprocess.run(["open", "-a", "RobloxStudio"], check=False)
            time.sleep(4)
            return self._capture(temp_id, bodies, out_dir, n_frames, loop, times, trace, side, view)

    def _capture(self, temp_id: str, bodies: list[str], out_dir: Path, n_frames: int, loop: bool,
                 times: list[float] | None, trace: dict | None, side: bool, view: View | None) -> dict[str, list[str]]:
        out_dir.mkdir(parents=True, exist_ok=True)
        frames: dict[str, list[str]] = {}
        for bi, body in enumerate(bodies):
            # 轴向错开各体型，侧拍时其他角色不会重叠在手臂后面。
            z = -48.0 * bi
            length, hrp_y, height, width, x = self._setup_rig(temp_id, body, bi, preview=True, z=z)
            k = camera_scale(height, width)
            paths = []
            requested = times if times is not None else [length * i / (n_frames if loop else max(1, n_frames - 1)) for i in range(n_frames)]
            readings = []
            if trace is not None:
                trace[body] = {"mode": "edit", "length_s": length, "requested_s": requested, "track_s": readings}
            for i, t in enumerate(requested):
                t = min(t, max(0.0, length - 1e-3))
                # 推进后等两帧再截图：否则截到的是上一帧渲染的姿势（2026-12-17 实测）
                readings.append(self._seek(t))
                p = out_dir / f"{body}_{i:02d}.png"
                # 循环（走跑）从正侧面看步幅和抬腿；其它动作从右前方看
                cam, look = view or CAPTURE_CAM["loop" if side or loop else "clip"]
                origin = (x, hrp_y, z)
                eye = [a + k*b for a, b in zip(origin, cam)]
                target = [a + k*b for a, b in zip(origin, look)]
                if trace is not None:
                    trace[body].update(camera=eye, look_at=target)
                self.mcp.screenshot(p, f"{out_dir.name}_{body}_{i}_{self._session[:8]}", eye, target)
                paths.append(str(p))
            self.mcp.luau(self._capture_guard() + "return 'ok'")
            # 同一体型所有帧字节相同，说明没拍到动的角色（相机没对准或动画没播），直接报错，别让评审看空图
            import hashlib

            digests = {hashlib.md5(Path(q).read_bytes()).hexdigest() for q in paths}
            if len(paths) > 1 and len(digests) == 1:
                raise BlankCapture(f"{temp_id} 在 {body} 上截到的 {len(paths)} 帧完全相同，角色可能不在镜头里")
            frames[body] = paths
        return frames

    # ------------------------------------------------------------------ 第 3 步：特效和程序化修饰
    @staticmethod
    def _inline_file(path: Path) -> str:
        return "(function()\n" + path.read_text(encoding="utf-8").replace("--!strict", "") + "\nend)()"

    def _vfx_prelude(self, plan: dict[str, Any]) -> str:
        """内联特效模板、元素调色板、VfxRuntime，存到 _G.AnimgenVfx。"""
        import json as _json

        tdir = REPO_ROOT / "library" / "vfx_templates"
        used = sorted({e["template"] for e in plan.get("effects", [])})
        lines = ["local T = {}"]
        for name in used:
            f = tdir / f"{name}.luau"
            if not f.exists():
                raise FileNotFoundError(f"没有特效模板 {f}")
            lines.append(f"T['{name}'] = {self._inline_file(f)}")
        for name, code in plan.get("brushes", {}).items():
            lines.append(f"T['brush_{name}'] = (function()\n{code}\nend)()")
        lines.append(f"local E = {self._inline_file(tdir / 'Elements.luau')}")
        lines.append(f"local K = {self._inline_file(tdir / 'FxKit.luau')}")
        lines.append(f"local R = {self._module('VfxRuntime')}")
        payload = _json.dumps({"effects": plan.get("effects", []), "element": plan.get("element"), "quality": plan.get("quality")}, separators=(",", ":"))
        lines.append(f"local plan = game:GetService('HttpService'):JSONDecode([==[{payload}]==])")
        lines.append("_G.AnimgenVfx = {T = T, E = E, K = K, R = R, plan = plan}")
        return "\n".join(lines)

    def preview_vfx(self, temp_id, plan, bodies, elements, out_dir, shot_frames, fps, views=("front",)):
        """逐帧推进动画和特效并截图。返回的 shots 按 元素/体型[/机位] 分组。"""
        import json as _json

        # 特效程序的层由 stage.now 推进，停住就停住。粒子只能按实时模拟：编辑模式下不到 1 秒的粒子不画、
        # 截一张图又要 0.4 秒，所以按 ts 慢放，每推进一帧就等够这一帧的实时时间（2026-12-17 实测）
        ts = float(self.settings.get("vfx_preview_time_scale", 0.2))
        out_dir.mkdir(parents=True, exist_ok=True)
        shots: dict[str, list[str]] = {}
        fired: dict[str, list[dict[str, Any]]] = {}
        self.mcp.luau(self._vfx_prelude(plan) + "\nreturn 'ok'")
        clear = ("for _, c in (_G.AnimgenVfxConns or {}) do c:Disconnect() end _G.AnimgenVfxConns = nil "
                 "local fx = workspace:FindFirstChild('AnimgenFx_Layers') if fx then fx:Destroy() end ")
        # 粒子和老模板按实时走，要等；只有形状层时不用等
        realtime = any(e["template"] != "fx_layers" or any(x["kind"] == "particles" or x.get("realtime") for x in e["params"]["layers"])
                       for e in plan.get("effects", []))
        first = min((m["frame"] for m in plan.get("markers", [])), default=0) / fps
        for el in elements:
            for bi, body in enumerate(bodies):
                length, hrp_y, height, width, x = self._setup_rig(temp_id, body, bi)
                bind = f"""
{clear}
local V = _G.AnimgenVfx
local st = _G.AnimgenPlayState
local rig = workspace.AnimgenStage:FindFirstChild('Test_{body}') or workspace.AnimgenStage:FindFirstChild('Proxy_{body}')
for _, d in rig:GetDescendants() do if d.Name:sub(1, 10) == 'AnimgenFx_' then d:Destroy() end end
_G.AnimgenFired = {{}}
local stage = {{now = 0, steps = {{}}}}
_G.AnimgenFxStage = stage
_G.AnimgenVfxConns = V.R.bind(st.track, rig, V.plan, {{element = '{el}', timeScale = {ts}, stage = stage, quality = V.plan.quality}}, V.T, V.E, function(m, t)
	table.insert(_G.AnimgenFired, {{marker = m, time = t, clock = os.clock()}})
end, V.K)
st.track.TimePosition = 0
st.animator:StepAnimations(0) _G.AnimgenP.fit()
return 'ok'
"""
                self.mcp.luau(self._capture_guard() + bind)
                key = f"{el}/{body}"
                here = views if bi == 0 else views[:1]
                rows = {v: shots.setdefault(key if v == "front" else f"{key}/{v}", []) for v in here}
                for f in sorted(set(min(max(0, s_), 10_000) for s_ in shot_frames)):
                    err = self.mcp.luau(
                        self._capture_guard() + "local st, stage = _G.AnimgenPlayState, _G.AnimgenFxStage "
                        f"while stage.now < {f / fps} - 1e-4 do local t0 = os.clock() "
                        # 停在末帧前一点：播到头的轨道会淡出，特效比动作长时角色要保持最后的姿势
                        f"stage.now += 1/{fps} "
                        f"if st.track.TimePosition < st.track.Length - 1.5/{fps} then st.animator:StepAnimations(1/{fps}) _G.AnimgenP.fit() end "
                        "task.wait() "  # marker 回调是延迟派发的，每步都要让出一次，不然会攒到后面一起触发
                        "for _, s in table.clone(stage.steps) do s() end "
                        f"if stage.now >= {first if realtime else 1e9} then "
                        f"while os.clock() - t0 < {1 / fps / ts} do task.wait() end end end "
                        "task.wait() return stage.error or ''", timeout=120).strip()
                    if err:
                        raise RuntimeError(f"特效程序在 Studio 里出错：{err}")
                    for v in here:
                        p = out_dir / f"{el}_{body}{'' if v == 'front' else '_' + v}_{f:03d}.png"
                        eye, at = ([x + c[0], hrp_y + c[1], c[2]] for c in vfx_view(plan, height, v))
                        # 拖尾、电弧要朝着镜头：先摆好这个机位再重画一次，不然截到的是按上一个机位画的
                        err = self.mcp.luau(
                            self._capture_guard() + "local cam = workspace.CurrentCamera cam.CameraType = Enum.CameraType.Scriptable "
                            f"cam.CFrame = CFrame.lookAt(Vector3.new({eye[0]}, {eye[1]}, {eye[2]}), Vector3.new({at[0]}, {at[1]}, {at[2]})) "
                            "for _, s in table.clone(_G.AnimgenFxStage.steps) do s() end return _G.AnimgenFxStage.error or ''").strip()
                        if err:
                            raise RuntimeError(f"特效程序在 Studio 里出错：{err}")
                        self.mcp.screenshot(p, f"vfx_{out_dir.parent.name}_{el}_{body}_{v}_{f}_{self._session[:8]}", eye, at)
                        rows[v].append(str(p))
                fired[key] = _json.loads(self.mcp.luau(
                    self._capture_guard() + "return game:GetService('HttpService'):JSONEncode(_G.AnimgenFired)") or "[]")
        self.mcp.luau(clear + "return 'ok'")
        return {"shots": shots, "fired": fired}

    def procedural_check(self, temp_id, plan, body, fade_in, fps, frames, fade_out=0.3, ground="flat"):
        """playtest 里从默认 idle 淡入播放、结尾淡出回 idle，跑两遍（不加 / 用 ProceduralLayers.bind 加程序化修饰），
        逐帧量最终姿势：脚底高度、接触段脚滑、抬脚高度、头和目标的夹角、手到目标的距离。会启动并停止 playtest。
        ground="step"：在右脚下垫一块 0.4 stud 高的台阶，检查地面不平时的贴地和骨盆下沉。"""
        import json as _json
        import time as _time

        ks_name = plan.get("_ks_name")
        layers = _travel_shift(plan.get("procedural", []), plan.get("_travel"), plan.get("markers", []))
        opts = {"fps": fps, "markers": plan.get("markers", []), "fadeOut": fade_out}
        code = f"""
local HS = game:GetService('HttpService')
local rig = workspace.AnimgenStage:FindFirstChild('Test_{body}') or workspace.AnimgenStage:FindFirstChild('Proxy_{body}')
if not rig then return HS:JSONEncode({{error = 'no rig'}}) end
local PL = {self._module("ProceduralLayers")}
local ks = game:GetService('ServerStorage').AnimgenKS:FindFirstChild('{ks_name}')
local id = game:GetService('KeyframeSequenceProvider'):RegisterKeyframeSequence(ks)
local animator = rig.Humanoid:FindFirstChildOfClass('Animator')
local function load(aid)
	local a = Instance.new('Animation') a.AnimationId = aid
	local tr = animator:LoadAnimation(a)
	local t0 = os.clock() while tr.Length == 0 and os.clock() - t0 < 8 do task.wait() end
	return tr
end
local idle = load('rbxassetid://507766388')
idle.Priority = Enum.AnimationPriority.Idle
local clip = load(id)
clip.Priority = Enum.AnimationPriority.Action
clip.Looped = false
local layers = HS:JSONDecode([==[{_json.dumps(layers)}]==])
local opts = HS:JSONDecode([==[{_json.dumps(opts)}]==])
local rayParams = RaycastParams.new() rayParams.FilterDescendantsInstances = {{rig}} rayParams.FilterType = Enum.RaycastFilterType.Exclude
local root = rig.HumanoidRootPart
local fitted = false
for _, L in layers do fitted = fitted or L.layer == 'root_fit' end
-- 测试 place 里有的体型叠在同一个位置：把离得近的其他测试角色挪开（playtest 里改的，停止后复原）
for _, m in workspace.AnimgenStage:GetChildren() do
	local r = m ~= rig and m:FindFirstChild('HumanoidRootPart')
	if r and (r.Position - root.Position).Magnitude < 8 then m:PivotTo(m:GetPivot() + Vector3.new(0, 0, 30)) end
end
local groundY = (function()
	local hit = workspace:Raycast(root.Position, Vector3.new(0, -50, 0), rayParams)
	return hit and hit.Position.Y or 0
end)()
local block
if '{ground}' == 'step' then
	block = Instance.new('Part') block.Anchored = true block.Size = Vector3.new(1.6, 0.4, 2.4)
	block.CFrame = CFrame.new(rig.RightFoot.Position.X, groundY + 0.2, rig.RightFoot.Position.Z) * root.CFrame.Rotation
	block.Parent = workspace
end
local function lowest(p)
	local cf, s = p.CFrame, p.Size
	return cf.Y - (math.abs(cf.RightVector.Y) * s.X + math.abs(cf.UpVector.Y) * s.Y + math.abs(cf.LookVector.Y) * s.Z) / 2
end
local function groundAt(pos)
	local hit = workspace:Raycast(pos + Vector3.new(0, 1.5, 0), Vector3.new(0, -4, 0), rayParams)
	return hit and hit.Position.Y or groundY
end
-- 目标点（两遍用同一批，没修饰的那一遍当基线）
local function targetPos(L)
	local o = L.params and L.params.offset
	if not o then return nil end
	-- 目标点按参考体型写。腿长的体型走得更远，多走的那段要补上（手臂伸出的部分不放大）
	local s, k = L.travelShift, fitted and PL.legScale(rig) - 1 or 0
	return root.CFrame:PointToWorldSpace(Vector3.new(o[1] + (s and s[1] * k or 0), o[2], o[3] + (s and s[2] * k or 0)))
end
local function run(withLayers)
	for _, t in animator:GetPlayingAnimationTracks() do t:Stop(0) end
	idle:Play(0) task.wait(0.6)
	local probes = {{}}
	for i, L in layers do
		local p = targetPos(L)
		if p then
			local a = Instance.new('Attachment') a.WorldPosition = p a.Parent = workspace.Terrain
			probes[i] = a
		end
	end
	local handle
	if withLayers then
		local o = table.clone(opts) o.targets = {{}}
		for i, L in layers do if probes[i] and L.params and L.params.target then o.targets[L.params.target] = probes[i] end end
		-- 没写 target 名的层直接用 offset（模块自己放点）；有名字的用上面放好的同一个点
		handle = PL.bind(clip, rig, layers, o)
	end
	clip:Play({fade_in})
	local samples, fired, conns = {{}}, {{}}, {{}}
	local t0 = os.clock()
	-- 实时播放时 marker 什么时候真的触发：记真实时间和当时播到哪
	for _, m in opts.markers or {{}} do
		table.insert(conns, clip:GetMarkerReachedSignal(m.name):Connect(function()
			local at = clip.TimePosition
			table.insert(fired, {{name = m.name, frame = m.frame, wall = os.clock() - t0, ct = at, marker = m.name, time = at}})
		end))
	end
	local len = clip.Length
	local stopped = false
	while os.clock() - t0 < len + 0.1 do -- 动作在 len - fade_out 开始淡出，len 时淡完；之后修饰松开，回到不带修饰的 idle
		local now = os.clock() - t0
		if not stopped and now >= len - {fade_out} then clip:Stop({fade_out}) idle:Play(0) stopped = true end
		local s = {{t = now, ct = clip.TimePosition, out = stopped or nil}}
		for _, side in {{'Left', 'Right'}} do
			local f = rig:FindFirstChild(side .. 'Foot')
			s[side] = {{f.Position.X, lowest(f) - groundAt(f.Position), f.Position.Z}}
			local h, k = rig:FindFirstChild(side .. 'Hand'), rig:FindFirstChild(side .. 'LowerLeg')
			s[side .. 'Hand'] = {{h.Position.X, h.Position.Y, h.Position.Z, lowest(h) - groundY}}
			s[side .. 'Knee'] = lowest(k) - groundY
		end
		for i, L in layers do
			local a = probes[i]
			if a and L.layer == 'look_at' then
				s.look = rig.Head.CFrame.LookVector:Dot((a.WorldPosition - rig.Head.Position).Unit)
			elseif a and L.layer == 'hand_reach' then
				local hand = rig:FindFirstChild((L.params.side or 'Right') .. 'Hand')
				s.hand = (hand.Position - a.WorldPosition).Magnitude
			end
		end
		table.insert(samples, s)
		task.wait(1 / {fps})
	end
	local steps = handle and handle.stats.steps or 0
	if handle then handle.destroy() end
	for _, a in probes do a:Destroy() end
	for _, c in conns do c:Disconnect() end
	return {{samples = samples, steps = steps, fired = fired}}
end
local res = {{without = run(false), with = run(true)}}
if block then block:Destroy() end
-- Studio 的 MCP 把返回文字截在 10 万字符：长动作、标记多时原样的 17 位小数会超，留 5 位够用
local function short(x)
	if type(x) == 'number' then return math.round(x * 1e5) / 1e5 end
	if type(x) == 'table' then for k, v in x do x[k] = short(v) end end
	return x
end
return HS:JSONEncode(short(res))
"""
        self.mcp.call_text("start_stop_play", {"is_start": True})
        try:
            _time.sleep(5)
            raw = self.mcp.luau(code, datamodel="Server", timeout=240)
        finally:
            self.mcp.call_text("start_stop_play", {"is_start": False})
        data = _json.loads(raw)
        if "error" in data:
            raise RuntimeError(data["error"])
        from animgen.tools.evidence import marker_sync

        return {"layers": [p["layer"] for p in layers], "ground": ground, "body": body,
                "markers": marker_timing(data["with"], fps, plan.get("markers", [])),
                **{k: {**_summarize_samples(v["samples"], travel=bool(plan.get("_travel"))), "steps": v["steps"],
                       "marker_sync": marker_sync(opts["markers"], v["fired"], fps)} for k, v in data.items()}}


    # 默认三种情况：速度对上（WalkSpeed = 自然速度）、游戏默认 16 并按比例调播放速度、16 但忘了调播放速度
    # "actual"：每帧按角色实际水平速度 / 自然速度调播放速度（导出说明里推荐游戏这么做）
    LOCO_CASES = (("matched", None, 1.0), ("matched_actual", None, "actual"),
                  ("ws16_scaled", 16.0, None), ("ws16_unscaled", 16.0, 1.0))

    def locomotion_check(self, plan, body, natural_speed, cases=None, seconds=3.0, stance_frac=0.3,
                         repeats=1, samples_dir=None):
        """playtest 里让测试角色真的走起来（Humanoid:Move 往前，循环播放走跑动作），每种情况跑两遍（不加 / 用
        ProceduralLayers.bind 加 foot_plant），逐帧量两只脚在世界里的位置：踩实（离地不超过本次最低 + 0.04 stud）时
        每秒滑多少 stud、脚底最低最高、补了几步、角色实际速度。会启动并停止 playtest。
        cases：[(名字, WalkSpeed（None = 自然速度）, 播放速度倍数（None = WalkSpeed / 自然速度；
        "actual" = 每帧按实际水平速度 / 自然速度）)]。
        stance_frac：站立脚速度取每只脚最慢的多少比例的帧，应不超过这条动作一只脚的触地占比（走约 0.4、跑约 0.17）。
        repeats：同一个 playtest 里重复几轮（每轮重新克隆角色、空跑一遍再记录），结果里每项给每轮的值和最小 / 平均 / 最大。
        samples_dir：给了就把每轮每遍的原始采样存成 <情况>_<without|with>_<轮>.txt，改口径时可以离线重算，不用再进 Studio。
        每轮还记诊断：KeyframeSequence 的关键帧数和轨道时长、采样帧数、平均帧间隔、起点附近除了地面还有什么部件。"""
        import json as _json
        import time as _time

        ks_name = plan.get("_ks_name")
        layers = [L for L in plan.get("procedural", []) if L.get("layer") == "foot_plant"] or [{"layer": "foot_plant"}]
        runs = []
        for name, ws, rate in cases or self.LOCO_CASES:
            ws = float(ws if ws is not None else natural_speed)
            adaptive = rate == "actual"
            r = 1.0 if adaptive else float(rate if rate is not None else ws / natural_speed)
            runs.append({"name": name, "ws": ws, "rate": r, "adaptive": adaptive})
        code = f"""
local HS = game:GetService('HttpService')
local RunService = game:GetService('RunService')
local src = workspace.AnimgenStage:FindFirstChild('Test_{body}') or workspace.AnimgenStage:FindFirstChild('Proxy_{body}')
if not src then return HS:JSONEncode({{error = 'no rig'}}) end
local PL = {self._module("ProceduralLayers")}
local ks = game:GetService('ServerStorage').AnimgenKS:FindFirstChild('{ks_name}')
local id = game:GetService('KeyframeSequenceProvider'):RegisterKeyframeSequence(ks)
local rig = src:Clone()
rig.Name = 'AnimgenWalker'
rig.Parent = workspace
for _, d in rig:GetDescendants() do if d:IsA('Script') or d:IsA('LocalScript') then d:Destroy() end end
local hum = rig:FindFirstChildOfClass('Humanoid')
local animator = hum:FindFirstChildOfClass('Animator') or Instance.new('Animator', hum)
local root = rig.HumanoidRootPart
local a = Instance.new('Animation') a.AnimationId = id
local tr = animator:LoadAnimation(a)
local t0 = os.clock() while tr.Length == 0 and os.clock() - t0 < 8 do task.wait() end
tr.Looped = true
tr.Priority = Enum.AnimationPriority.Movement
local diag = {{ks_keyframes = #ks:GetKeyframes(), track_length = tr.Length, ks_loop = ks.Loop}}
local layers = HS:JSONDecode([==[{_json.dumps(layers)}]==])
local runs = HS:JSONDecode([==[{_json.dumps(runs)}]==])
local rayParams = RaycastParams.new() rayParams.FilterDescendantsInstances = {{rig}} rayParams.FilterType = Enum.RaycastFilterType.Exclude
local function lowest(p)
	local cf, s = p.CFrame, p.Size
	return cf.Y - (math.abs(cf.RightVector.Y) * s.X + math.abs(cf.UpVector.Y) * s.Y + math.abs(cf.LookVector.Y) * s.Z) / 2
end
local function groundAt(pos)
	local hit = workspace:Raycast(pos + Vector3.new(0, 1.5, 0), Vector3.new(0, -6, 0), rayParams)
	return hit and hit.Position.Y or 0
end
local startPos = Vector3.new(-120, 0, 120)
do -- 起点到走过的路上有没有别的东西（别的检查留下的台阶之类会让结果不一样）
	local op = OverlapParams.new() op.FilterDescendantsInstances = {{rig}} op.FilterType = Enum.RaycastFilterType.Exclude
	local names = {{}}
	for _, p in workspace:GetPartBoundsInBox(CFrame.new(startPos + Vector3.new(0, 3, -10)), Vector3.new(8, 6, 30), op) do
		if #names < 10 then table.insert(names, p:GetFullName()) end
	end
	diag.obstacles = names
end
local function one(run, withLayers)
	if hum:GetState() == Enum.HumanoidStateType.Dead then return {{error = 'dead'}} end
	for _, t in animator:GetPlayingAnimationTracks() do t:Stop(0) end
	hum:Move(Vector3.zero)
	root.Anchored = true
	-- 测试角色的 pivot 在脚底：直接放到地面高度，等站稳（第一次放下来要落地、起身）
	rig:PivotTo(CFrame.new(startPos + Vector3.new(0, groundAt(startPos + Vector3.new(0, 20, 0)), 0)))
	root.Anchored = false
	root.AssemblyLinearVelocity = Vector3.zero
	task.wait(1.2)
	hum.WalkSpeed = run.ws
	local handle
	if withLayers then handle = PL.bind(tr, rig, layers, {{fadeOut = 0.2}}) end
	tr:Play(0.1)
	tr:AdjustSpeed(run.rate)
	local follow
	if run.adaptive then
		follow = RunService.PostSimulation:Connect(function()
			local v = (root.AssemblyLinearVelocity * Vector3.new(1, 0, 1)).Magnitude
			tr:AdjustSpeed(math.max(0.2, v / {natural_speed}))
		end)
	end
	hum:Move(Vector3.new(0, 0, -1))
	task.wait(0.6) -- 起步加速和淡入不算
	-- 结果超过 10 万字符会被 MCP 截断：每帧压成一行 "t,Lx,Ly,Lz,Rx,Ry,Rz"，保留 3 位小数
	local samples = {{}}
	local p0, c0 = root.Position, os.clock()
	while os.clock() - c0 < {seconds} do
		local L, R = rig.LeftFoot, rig.RightFoot
		table.insert(samples, string.format('%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f', os.clock() - c0,
			L.Position.X, lowest(L) - groundAt(L.Position), L.Position.Z,
			R.Position.X, lowest(R) - groundAt(R.Position), R.Position.Z))
		RunService.PostSimulation:Wait()
	end
	local dist = (root.Position - p0) * Vector3.new(1, 0, 1)
	if follow then follow:Disconnect() end
	hum:Move(Vector3.zero)
	tr:Stop(0.2)
	task.wait(0.4)
	local steps = handle and handle.stats.steps or 0
	if handle then handle.destroy() end
	return {{samples = table.concat(samples, ';'), steps = steps, speed = dist.Magnitude / (os.clock() - c0), n = #samples}}
end
-- 克隆出来的角色第一次放下时会摔倒（2026-12-21 实测，第一遍的脚底高度到 ±2.5 stud），先空跑一遍不记录
one(runs[1], false)
local out = {{}}
for _, run in runs do
	out[run.name] = {{ws = run.ws, rate = run.rate, adaptive = run.adaptive, without = one(run, false), with = one(run, true)}}
end
diag.physics_fps = workspace:GetRealPhysicsFPS()
diag.place_id = game.PlaceId
diag.gravity = workspace.Gravity
diag.hip_height = hum.HipHeight
rig:Destroy()
out._diag = diag
return HS:JSONEncode(out)
"""
        rounds = []
        self.mcp.call_text("start_stop_play", {"is_start": True})
        try:
            _time.sleep(5)
            for _ in range(max(1, int(repeats))):
                raw = self.mcp.luau(code, datamodel="Server", timeout=60 + (len(runs) * 2 + 1) * (seconds + 3.5))
                data = _json.loads(raw)
                if "error" in data:
                    raise RuntimeError(data["error"])
                rounds.append(data)
        finally:
            self.mcp.call_text("start_stop_play", {"is_start": False})
        return summarize_locomotion(rounds, natural_speed, body, stance_frac, samples_dir)

    def publish_animation(self, cand, markers, name, description, creator, update_target=None):
        import json as _json

        self.build_keyframe_sequence(cand, markers=markers)
        if update_target:
            opts = {"UpdateTarget": update_target}
        else:
            opts = {"Name": name, "Description": description}
            if creator:
                opts["CreatorId"] = int(creator["id"])
        ctype = "Group" if (creator and not update_target and creator["type"] == "Group") else None
        code = "\n".join([
            "local AS = game:GetService('AssetService')",
            "local HS = game:GetService('HttpService')",
            f"local kfs = game:GetService('ServerStorage').AnimgenKS:FindFirstChild({_json.dumps(cand.id)})",
            "if not kfs then return HS:JSONEncode({error = 'KeyframeSequence 没搭出来'}) end",
            f"local opts = HS:JSONDecode([==[{_json.dumps(opts, ensure_ascii=False)}]==])",
            f"if {_json.dumps(ctype == 'Group')} then opts.CreatorType = Enum.AssetCreatorType.Group end",
            "local ok, res = pcall(function() return AS:CreatePlatformContentAsync(kfs, Enum.AssetType.Animation, opts) end)",
            "if ok then return HS:JSONEncode({content = tostring(res.Uri or res)}) end",
            "if type(res) == 'table' then",
            "  local t = {} for k, v in res do t[tostring(k)] = tostring(v) end",
            "  return HS:JSONEncode({error = t})",
            "end",
            "return HS:JSONEncode({error = tostring(res)})",
        ])
        data = _json.loads(self.mcp.luau(code, timeout=300))
        if "error" in data:
            raise RuntimeError(f"发布 {name} 失败：{data['error']}")
        return data["content"]

    def install_viewer(self, clip, config_luau, plan_luau, ks_names, brushes=None):
        import json as _json

        def long(src: str) -> str:
            eq = "=" * 6
            while f"]{eq}]" in src:
                eq += "="
            return f"[{eq}[{src}]{eq}]"

        def src(path: Path) -> str:
            return path.read_text(encoding="utf-8").replace("--!strict", "")

        tpl_dir = REPO_ROOT / "library" / "vfx_templates"
        mods = [("VfxRuntime", src(LUAU_DIR / "VfxRuntime.luau")), ("Elements", src(tpl_dir / "Elements.luau")),
                ("FxKit", src(tpl_dir / "FxKit.luau")), ("Config", config_luau)]
        if plan_luau:
            mods.append(("Plan", plan_luau))
        tpls = [(p.stem, src(p)) for p in sorted(tpl_dir.glob("*.luau")) if p.stem[:1].islower()]
        tpls += [(f"brush_{k}", v) for k, v in (brushes or {}).items()]
        code = "\n".join([
            "local RS = game:GetService('ReplicatedStorage')",
            "local old = RS:FindFirstChild('AnimgenViewer') if old then old:Destroy() end",
            "local root = Instance.new('Folder') root.Name = 'AnimgenViewer'",
            "local function mod(parent, name, s) local m = Instance.new('ModuleScript') m.Name = name m.Source = s m.Parent = parent end",
            *[f"mod(root, '{n}', {long(c)})" for n, c in mods],
            "local tf = Instance.new('Folder') tf.Name = 'Templates' tf.Parent = root",
            *[f"mod(tf, '{n}', {long(c)})" for n, c in tpls],
            "local kf = Instance.new('Folder') kf.Name = 'KS' kf.Parent = root",
            "local missing = {}",
            f"for _, id in game:GetService('HttpService'):JSONDecode({long(_json.dumps(ks_names))}) do",
            "  local src = game:GetService('ServerStorage'):FindFirstChild('AnimgenKS') and game.ServerStorage.AnimgenKS:FindFirstChild(id)",
            "  if src then src:Clone().Parent = kf else table.insert(missing, id) end",
            "end",
            "root.Parent = RS",
            "local stage = workspace:FindFirstChild('AnimgenStage')",
            "if stage then for _, m in stage:GetChildren() do if m:IsA('Model') then m.ModelStreamingMode = Enum.ModelStreamingMode.Persistent end end end",
            "local sps = game:GetService('StarterPlayer'):WaitForChild('StarterPlayerScripts')",
            "local oldLs = sps:FindFirstChild('AnimgenViewer') if oldLs then oldLs:Destroy() end",
            "local ls = Instance.new('LocalScript') ls.Name = 'AnimgenViewer'",
            f"ls.Source = {long(src(LUAU_DIR / 'ViewerClient.luau'))}",
            "ls.Parent = sps",
            "return game:GetService('HttpService'):JSONEncode({installed = true, missing = missing})",
        ])
        return _json.loads(self.mcp.luau(code, timeout=120))


def marker_timing(run: dict[str, Any], fps: int, markers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """实时播放（原速、从 idle 淡入）时每个 marker 触发得准不准：frame 是计划帧，late_frames 是比计划晚几帧（按动作自己的时间轴），
    hand 是那一刻两只手的速度（stud/s）、离地高度和膝盖离地高度，用来看是不是正好在命中那一下。没触发的 fired 为 False。"""
    fired = {x["name"]: x for x in run.get("fired") or []}
    ss = run["samples"]
    out = []
    for m in markers:
        f = fired.get(m["name"])
        if not f:
            out.append({"name": m["name"], "frame": m["frame"], "fired": False})
            continue
        i = min(range(1, len(ss)), key=lambda j: abs(ss[j]["t"] - f["wall"])) if len(ss) > 1 else 0
        row = {"name": m["name"], "frame": m["frame"], "fired": True, "late_frames": round(f["ct"] * fps - m["frame"], 1),
               "wall_s": round(f["wall"], 3)}
        if i and "RightHand" in ss[i]:
            dt = max(1e-3, ss[i]["t"] - ss[i - 1]["t"])
            for side in ("Left", "Right"):
                a, b = ss[i - 1][side + "Hand"], ss[i][side + "Hand"]
                row[side.lower() + "_hand"] = {"speed": round(math.dist(a[:3], b[:3]) / dt, 1), "height": round(b[3], 2),
                                               "knee_height": round(ss[i][side + "Knee"], 2)}
        out.append(row)
    return out


def _travel_shift(layers: list[dict[str, Any]], travel: list[list[float]] | None, markers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """会位移的动作：给有目标点和时间窗的层记下窗口峰值那帧的身体水平位移 [x, z]，检查时按体型补多走的那段。"""
    if not travel:
        return layers
    at = {m["name"]: m["frame"] for m in markers}
    out = []
    for layer in layers:
        p = layer.get("params") or {}
        peak = (p.get("window") or {}).get("peak")
        f = at.get(peak, peak)
        if p.get("offset") and p.get("target") and isinstance(f, (int, float)):
            layer = {**layer, "travelShift": travel[max(0, min(int(f), len(travel) - 1))]}
        out.append(layer)
    return out


def _summarize_samples(samples: list[dict[str, Any]], contact_h: float = 0.1, planted_h: float = 0.04,
                       travel: bool = False) -> dict[str, Any]:
    """脚底离地高度（最低、最高）、接触时脚滑（stud）、头和目标方向的平均点积、手离目标的最近距离。
    contact_slide：脚底离地 < contact_h 时的水平移动（旧口径，补步的起落段也会算进去）；
    planted_slide：脚底离地不超过这只脚本次最低高度 + planted_h 时的水平移动（真正踩实的脚在滑）。
    travel：会位移的动作。游戏里 AnimgenPlayer 在淡出时把角色的根挪到身体位置，这里的根不动，身体会被拖回起点；
    那一段（样本带 out）单独记成 fade_out_slide，不算进脚滑。"""
    import math

    out: dict[str, Any] = {"n": len(samples)}
    for side in ("Left", "Right"):
        ys = [s[side][1] for s in samples]
        lo = min(ys)
        out[f"{side}_min_y"] = round(lo, 3)
        settled = [s[side][1] for s in samples if s.get("t", 1.0) > 0.15]
        if settled:
            out[f"{side}_min_y_settled"] = round(min(settled), 3)  # 去掉开头 IK 权重渐入的 0.15 秒
        out[f"{side}_max_y"] = round(max(ys), 3)
        slide = planted = fading = 0.0
        for a, b in zip(samples, samples[1:]):
            d = math.hypot(b[side][0] - a[side][0], b[side][2] - a[side][2])
            if travel and b.get("out"):
                if b[side][1] < contact_h:
                    fading += d
                continue
            if a[side][1] < contact_h and b[side][1] < contact_h:
                slide += d
            if a[side][1] < lo + planted_h and b[side][1] < lo + planted_h:
                planted += d
        out[f"{side}_contact_slide"] = round(slide, 3)
        out[f"{side}_planted_slide"] = round(planted, 3)
        if travel:
            out[f"{side}_fade_out_slide"] = round(fading, 3) if any(s.get("out") for s in samples) else None  # None：淡出段没采到样
    looks = [s["look"] for s in samples if "look" in s]
    if looks:
        out["look_dot_mean"] = round(sum(looks) / len(looks), 3)
    hands = [s["hand"] for s in samples if "hand" in s]
    if hands:
        out["hand_min_dist"] = round(min(hands), 3)
    return out


def parse_loco_samples(text: str) -> list[dict[str, Any]]:
    rows = [[float(x) for x in r.split(",")] for r in text.split(";") if r]
    return [{"t": r[0], "Left": r[1:4], "Right": r[4:7]} for r in rows]


def summarize_locomotion(rounds: list[dict[str, Any]], natural_speed: float, body: str, stance_frac: float,
                         samples_dir=None) -> dict[str, Any]:
    """locomotion_check 每轮的原始结果 → 每种情况、不加 / 加修饰各一份：最后一轮的完整指标（兼容旧格式），
    外加 spread：站立脚速度、踩实占比、实际速度在各轮的值和最小 / 平均 / 最大。"""
    res: dict[str, Any] = {}
    diags = []
    for i, data in enumerate(rounds):
        diags.append(data.get("_diag"))
        for name, d in data.items():
            if name == "_diag":
                continue
            r = res.setdefault(name, {"walk_speed": d["ws"],
                                      "anim_rate": "actual" if d.get("adaptive") else round(d["rate"], 3)})
            for k in ("without", "with"):
                v = d[k]
                if "error" in v:
                    r.setdefault("errors", []).append({k: v["error"], "round": i})
                    continue
                if samples_dir:
                    pth = Path(samples_dir) / f"{name}_{k}_{i}.txt"
                    pth.parent.mkdir(parents=True, exist_ok=True)
                    pth.write_text(v["samples"], encoding="utf-8")
                smp = parse_loco_samples(v["samples"])
                m = {**_planted_rate(smp, frac=stance_frac), "steps": v["steps"], "speed": round(v["speed"], 2),
                     "n": v.get("n", len(smp)),
                     "mean_dt": round((smp[-1]["t"] - smp[0]["t"]) / max(1, len(smp) - 1), 4) if len(smp) > 1 else None}
                r[k] = m
                sp = r.setdefault("spread", {}).setdefault(k, {})
                for key in ("Left_stance_speed", "Right_stance_speed", "Left_planted_frac", "Right_planted_frac",
                            "speed", "steps", "mean_dt"):
                    sp.setdefault(key, {"values": []})["values"].append(m.get(key))
    for r in res.values():
        for sp in r.get("spread", {}).values():
            for st in sp.values():
                vals = [x for x in st["values"] if x is not None]
                if vals:
                    st.update({"min": min(vals), "mean": round(sum(vals) / len(vals), 3), "max": max(vals)})
    return {"natural_speed": natural_speed, "body": body, "stance_frac": stance_frac, "rounds": len(rounds),
            "diag": diags, "cases": res}


def _planted_rate(samples: list[dict[str, Any]], slow: float = 1.0, frac: float = 0.3) -> dict[str, Any]:
    """移动中的锁脚口径：每只脚在世界里的水平速度（stud/s）。走路时总有一段时间这只脚应该踩在地上不动，
    所以看“最慢的 frac 帧”（默认 30%）的平均速度。frac 不能超过一只脚的触地占比：跑步一只脚只有约 17% 的时间着地，
    按 30% 算会把摆腿的帧也算进去（2026-12-22 跑步测出约 1 stud/s 的“滑动”主要是这个原因）。平均速度（stance_speed，脚踩实就接近 0，滑脚时等于滑的速度）和速度低于 slow 的时间占比
    （planted_frac）。不按离地高度判断踩实：R15 的脚是一整块，摆动腿的脚尖也几乎擦地（2026-12-21 实测）。
    另报脚底最低、最高（离地）。"""
    import math

    out: dict[str, Any] = {}
    for side in ("Left", "Right"):
        sp = []
        for a, b in zip(samples, samples[1:]):
            dt = b["t"] - a["t"]
            if dt > 1e-4:
                sp.append(math.hypot(b[side][0] - a[side][0], b[side][2] - a[side][2]) / dt)
        sp.sort()
        k = max(1, int(frac * len(sp)))
        ys = [s[side][1] for s in samples]
        out[f"{side}_stance_speed"] = round(sum(sp[:k]) / k, 3) if sp else None
        out[f"{side}_planted_frac"] = round(sum(1 for v in sp if v < slow) / len(sp), 2) if sp else 0.0
        out[f"{side}_min_y"] = round(min(ys), 3)
        out[f"{side}_max_y"] = round(max(ys), 3)
    return out


def client_kind(cfg_studio: dict[str, Any]) -> str:
    """fake、mcp、offline。auto：本机装了 Roblox Studio 就用它，没装就离线渲染。
    只看装没装，不看开没开：Mac 上 Studio 没开应该报错提醒，不能悄悄换成另一种图。"""
    from animgen.tools.mcp_stdio import STUDIO_MCP

    kind = cfg_studio.get("client", "fake")
    if kind == "auto":
        return "mcp" if Path(cfg_studio.get("mcp_binary", STUDIO_MCP)).exists() else "offline"
    return kind


def make_studio(cfg_studio: dict[str, Any]) -> StudioClient:
    from animgen.tools.offline_studio import OfflineStudio

    return {"fake": FakeStudio, "mcp": MCPStudio, "offline": OfflineStudio}[client_kind(cfg_studio)](cfg_studio)
