"""两组特效用同一套机位、同一批帧、同一个体型截图。Mac 上开着 Studio 测试 place 时：
  PYTHONPATH=src python3 docs/research/evidence/tool-vs-bare-vfx/capture.py <版本目录> <输出目录> [s1_tool s2_bare …]
版本目录里每个版本一个子目录 s1_tool/（vfx.json、可选 brushes/）或 s1_bare/（fx.luau），动作在 v1/motions/。
加 --smoke 只用 luau 模拟跑一遍，查裸模型组的代码有没有错，不出图。"""
import json
import re
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "src"))
from animgen.config import load_config
from animgen.datatypes import Candidate
from animgen.steps import expand_recipes
from animgen.tools import offline_fx, studio
from animgen.tools.airborne import air_spans
from animgen.tools.motion_ops import clearance, contact_track

SHOTS, TAIL = 16, 0.5  # 每个机位 16 帧，均匀铺满动作和之后半秒

WRAP = """local make = (function()
%s
end)()
return { play = function(ctx, params)
	local ts = ctx.timeScale or 1
	local root = workspace:FindFirstChild("AnimgenFx_Layers") or Instance.new("Folder")
	root.Name = "AnimgenFx_Layers"
	root.Parent = workspace
	local folder = Instance.new("Folder")
	folder.Name = "Fx"
	folder.Parent = root
	folder.DescendantAdded:Connect(function(d) -- 截图是慢放的，粒子和拖尾要跟着慢
		if d:IsA("ParticleEmitter") then d.TimeScale = ts elseif d:IsA("Trail") then d.Lifetime = math.min(20, d.Lifetime / ts) end
	end)
	local ok, update = pcall(make, ctx.character, folder)
	if not ok then
		ctx.stage.error = tostring(update) -- 只 warn 的话截图里看不出出过错
		return
	end
	ctx.kit.run(ctx, params.total, function(t) update(t + params.start) end, function() folder:Destroy() end)
end }
"""


def bare_plan(code: str, cand: Candidate) -> dict:
    # 标记放在第 1 帧：第 0 帧的标记在 Studio 里不一定触发；t 补上这一帧
    p = {"start": 1 / cand.fps, "total": (cand.frames - 1) / cand.fps + 0.7}
    return {"markers": [{"name": "fx", "frame": 1}], "effects": [{"marker": "fx", "template": "brush_bare", "params": p}],
            "brushes": {"bare": WRAP % code}}


class Studio(studio.MCPStudio):
    def _vfx_prelude(self, plan):
        own = [e for e in plan.get("effects", []) if e["template"].startswith("brush_")]
        if not own:
            return super()._vfx_prelude(plan)
        return super()._vfx_prelude({**plan, "effects": []}) + (
            f"\n_G.AnimgenVfx.plan.effects = game:GetService('HttpService'):JSONDecode([==[{json.dumps(own)}]==])")


def load(src: Path, name: str):
    sid, arm = name.split("_")[:2]
    cand = Candidate(**json.loads((HERE / "v1" / "motions" / f"{sid}.json").read_text(encoding="utf-8")))
    d = src / name
    if arm == "bare":
        plan = bare_plan((d / "fx.luau").read_text(encoding="utf-8").replace("--!strict", ""), cand)
    else:
        plan, errs = expand_recipes(json.loads((d / "vfx.json").read_text(encoding="utf-8")), REPO / "library" / "vfx_recipes", d / "brushes")
        assert not errs, errs
    contact = contact_track(cand)
    plan["procedural"] = [{"layer": "root_fit", "params": {"fps": cand.fps, "clearance": clearance(cand), "air": air_spans(cand)}},
                          *([{"layer": "contact_fit", "params": contact}] if contact else []),
                          *(x for x in plan.get("procedural", []) if x.get("layer") not in ("root_fit", "contact_fit"))]
    plan["view"] = json.loads((HERE / "items.json").read_text(encoding="utf-8"))[sid]["view"]
    plan["element"] = plan.get("element") or "neutral"
    return cand, plan


def frames(cand: Candidate) -> list[int]:
    last = cand.frames - 1 + TAIL * cand.fps
    return [round(last * i / (SHOTS - 1)) for i in range(SHOTS)]


def smoke(cand: Candidate, plan: dict) -> list[str]:
    from animgen.tools import offline_studio as off

    # 模拟的 Folder 没有 DescendantAdded；不截图也用不着慢放
    plan["brushes"] = {k: re.sub(r"\tfolder\.DescendantAdded.*?\n\tend\)\n", "", v, flags=re.S) for k, v in plan.get("brushes", {}).items()}

    inner = offline_fx._inline
    sizes, ground, _, poses = off._body(cand, "Masculine", list(range(cand.frames)))
    job = {"fps": cand.fps, "frames": cand.frames, "ground": ground, "element": plan["element"], "sizes": {"HumanoidRootPart": [2, 2, 1], **sizes},
           "poses": [{n: offline_fx._flat(cf) for n, cf in p.items()} for p in poses], "markers": plan["markers"], "shots": frames(cand),
           "views": [{"name": "front", "eye": [4.5, 5, -8.5], "look": [0, 3, 0]}]}
    offline_fx._inline = lambda p: "nil" if p.stem == "brush_bare" else inner(p)
    try:
        with tempfile.TemporaryDirectory() as t:
            # program() 先写空的模板表项，再由 brushes 覆盖成真的
            return offline_fx.simulate(plan, job, offline_fx.find_luau(), Path(t), 120)[1]["warnings"]
    finally:
        offline_fx._inline = inner


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--smoke"]
    src, out = Path(args[0]), Path(args[1])
    names = args[2:] or sorted(p.name for p in src.iterdir() if p.name[:1] == "s" and "_" in p.name)
    out.mkdir(parents=True, exist_ok=True)
    dry, log = "--smoke" in sys.argv, {}
    client = None if dry else Studio(load_config().studio)
    for name in names:
        try:
            cand, plan = load(src, name)
            if dry:
                log[name] = smoke(cand, plan)
            else:
                tid = client.build_keyframe_sequence(cand, markers=plan["markers"])
                res = client.preview_vfx(tid, plan, ["Masculine"], [plan["element"]], out / name, frames(cand), cand.fps, ("front", "game"))
                log[name] = {"fired": res["fired"], "shots": {k: [Path(p).name for p in v] for k, v in res["shots"].items()}}
        except Exception as e:  # 一版出错不影响其他版，错误交还给作者
            log[name] = {"error": f"{type(e).__name__}: {e}"[-3000:], "trace": traceback.format_exc()[-1500:]}
        print(name, json.dumps(log[name], ensure_ascii=False)[:600], flush=True)
        (out / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
