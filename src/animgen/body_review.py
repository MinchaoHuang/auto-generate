"""在调用方已经验证的本地编辑场景中，逐帧定位并采集同一个窗口的三种体型。"""
from __future__ import annotations

import hashlib
import html
import json
import math
import tempfile
from dataclasses import replace
from pathlib import Path

from animgen.datatypes import Candidate
from animgen.tools.dynamic import _validate
from animgen.tools.studio import FakeStudio, MCPStudio

BODIES = ("Masculine", "Feminine", "Block")


class _FixedStudio(MCPStudio):
    def _setup_rig(self, temp_id, body, bi, **kwargs):
        """按体型固定取景。复用 rig 时上一条动作会改变 GetBoundingBox 的宽高。"""
        length, y, _, _, x = super()._setup_rig(temp_id, body, bi, **kwargs)
        scale = {"Masculine": 1.31, "Feminine": 1.14, "Block": 1.54}[body]
        return length, y, 5 * scale, 2.6 * scale, x


def _guard(mcp, name):
    rows = json.loads(mcp.call_text("list_roblox_studios", {}, with_studio=False))["studios"]
    row = next((r for r in rows if r["id"] == mcp.studio_id), {})
    if (row.get("mode") != "Edit" or row.get("persistedToCloud") is not False
            or Path(row.get("file") or "").stem != name):
        raise ValueError(f"仅允许名称完全匹配的未发布本地测试副本，当前文件 {row.get('file')}")
    check = """local rigs = workspace:FindFirstChild('AnimgenTestRigs')
if not (game.PlaceId == 0 and game:GetService('RunService'):IsStudio() and rigs) then return 'invalid' end
for _, n in {'Masculine','Feminine','Block'} do
    local r = rigs:FindFirstChild(n)
    if not r or not r:FindFirstChild('HumanoidRootPart') or not r:FindFirstChildOfClass('Humanoid')
        or r.Humanoid.RigType ~= Enum.HumanoidRigType.R15 then return 'missing ' .. n end
end
return 'ok'"""
    if mcp.luau(check).strip() != "ok":
        raise ValueError("需要 PlaceId 0 的 animgen_test 本地空场景副本及三种 R15 模板")


def capture_window(settings, name, source, out, frame, radius):
    if settings.get("client") == "fake":
        return review_bodies(FakeStudio(), source, out, frame, radius)
    name = name or settings.get("studio_name")
    if settings.get("client") != "mcp" or not name or Path(name).name != name:
        raise ValueError("请用 --studio-name 指定未发布测试副本名称")
    name = name.removesuffix(".rbxl").removesuffix(".rbxlx")
    if not name.strip():
        raise ValueError("测试副本名称不能为空")
    studio = _FixedStudio({**settings, "allowed_place_ids": [], "studio_name": name})
    mcp = studio.mcp
    try:
        _guard(mcp, name)
        return review_bodies(studio, source, out, frame, radius)
    finally:
        mcp.close()


def _check_clock(body, row, times, duration):
    def finite(x):
        return type(x) in (int, float) and math.isfinite(x) and x >= 0

    requested, observed = row.get("requested_s"), row.get("track_s")
    length = row.get("length_s")
    if (not finite(length) or length <= 0 or abs(length-duration) > .002
            or not isinstance(requested, list) or not isinstance(observed, list)
            or len(requested) != len(times) or len(observed) != len(times)):
        raise ValueError(f"{body} 时钟记录不全或时长不符")
    for i, (target, ask, actual) in enumerate(zip(times, requested, observed)):
        # MCPStudio.capture 在末帧会定位到轨道结束前 1 ms，仍按原始请求计算误差。
        if (not finite(ask) or abs(ask-target) > 1e-7 or not finite(actual)
                or abs(actual-target) > .0020001 or (i and actual <= observed[i-1])):
            raise ValueError(f"{body} 窗口第 {i+1} 张轨道时间异常，要求 {target:.6f} s，实测 {actual} s")
    return [round((s-t)*1000, 6) for s, t in zip(observed, times)]


def _files(folder, paths, body, frames):
    if not isinstance(paths, list) or len(paths) != len(frames):
        raise ValueError(f"{body} 截帧数量不符")
    files = []
    for f, name in zip(frames, paths):
        p = Path(name)
        if p.is_symlink() or p.resolve().parent != folder or not p.is_file():
            raise ValueError(f"{body} 第 {f} 帧文件不在本次采集目录")
        # Studio 实拍常以 png 后缀返回 JPEG。仅改为真实后缀，不重采样。
        data = p.read_bytes()
        if data.startswith(b"\xff\xd8\xff"):
            ext = "jpg"
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = "png"
        else:
            raise ValueError(f"{body} 第 {f} 帧图片无效")
        dest = folder / f"{body}-f{f}.{ext}"
        p.rename(dest)
        files.append(str(dest.relative_to(folder.parent).as_posix()))
    return files


def review_bodies(studio, source: Path, out: Path, frame: int, radius: int = 3) -> dict:
    """不启动 Studio、不选择场景。调用方负责检查空白测试场景以及三个模板。"""
    out = Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("请指定新的或空的评审目录")
    raw = Path(source).read_bytes()
    try:
        c = Candidate(**json.loads(raw))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"无效的候选文件 {source}") from exc
    _validate(c)
    if (type(frame) is not int or not 0 <= frame < c.frames or type(radius) is not int
            or radius < 1 or c.frames < 2):
        raise ValueError("需要至少两帧，中心帧从 0 开始且不能越界，半径为正整数")
    frames = list(range(max(0, frame-radius), min(c.frames, frame+radius+1)))
    times = [i/c.fps for i in frames]
    digest = hashlib.sha256(raw).hexdigest()
    # Studio 的临时序列按名字替换。独立命名，避免改掉原候选或嵌入外部字符串。
    zeros = [[0, 0, 0]] * c.frames
    clip = replace(c, id="BodyReview_" + digest[:16], root=c.root or zeros,
                   rotations={"LowerTorso": zeros, **c.rotations})
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        images = folder / "frames"
        trace = {}
        temp_id = studio.build_keyframe_sequence(clip)
        paths = studio.capture(temp_id, list(BODIES), images, n_frames=len(times),
                               times=times.copy(), trace=trace)
        fake = isinstance(studio, FakeStudio)
        mode = "fake" if fake else "edit"
        files, errors = {}, {}
        for body in BODIES:
            if trace.get(body, {}).get("mode") != mode:
                raise ValueError(f"{body} 采集模式不符或缺少轨道时间")
            if not fake:
                errors[body] = _check_clock(body, trace[body], times, (c.frames-1)/c.fps)
            files[body] = _files(images, paths.get(body), body, frames)
        summary = dict(mode=mode, clock_verified=not fake, frames=frames, frame=frame,
                       max_error_ms=max((abs(t) for row in errors.values() for t in row), default=None))
        hashes = {b: [hashlib.sha256((folder/p).read_bytes()).hexdigest() for p in paths]
                  for b, paths in files.items()}
        report = dict(**summary, id=c.id, source_sha256=digest, fps=c.fps, requested_s=times,
                      image_sha256=hashes, duration_s=(c.frames-1)/c.fps,
                      traces=trace, errors_ms=errors, images=files, tolerance_ms=2)
        (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
                                             encoding="utf-8")
        (folder / "index.html").write_text(_render(report), encoding="utf-8")
        folder.replace(out)
    return dict(**summary, index=str(out / "index.html"), report=str(out / "report.json"))


def _render(r):
    status = ("模拟占位图 · 不可验收" if r["mode"] == "fake" else
              f'编辑模式实拍 · 最大轨道误差 {r["max_error_ms"]:g} ms')
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R15 · 三体型逐帧复核</title><style>
*{box-sizing:border-box}body{background:#0b1720;color:#eaf3f6;max-width:1640px;margin:auto;padding:2vw;
font:15px/1.5 system-ui,sans-serif}h1{font-size:22px;overflow-wrap:anywhere}b,a,output{color:#8de7d6}
p,small{color:#bad0df}nav,main,header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
header{justify-content:space-between}main{flex-wrap:nowrap;overflow:auto}
article{flex:1;min-width:190px;border-radius:10px;background:#152838;padding:12px}
img{display:block;border-radius:5px;width:100%;height:min(50vh,36vw);object-fit:cover;object-position:center}
a{display:block;cursor:zoom-in}header a{cursor:pointer}button,select{padding:7px 12px;background:#182c3a;
color:inherit;border:1px solid #314655;border-radius:5px;font:inherit;cursor:pointer}
button:hover,select:hover{border-color:#8de7d6}input{width:100%;margin:20px 0;accent-color:#8de7d6}
label{display:flex;align-items:center;gap:6px}body.full img{object-fit:contain}
@media(max-width:720px){img{height:270px}article{padding:6px}}
</style><header><b>R15　 /　 三体型逐帧复核</b><a href="report.json">轨道记录</a></header>''',
             f'<h1>{html.escape(r["id"])}</h1><b>{status}</b>',
             '<p>三种体型分别定位到相同时间。此处按候选帧率轮播截图，无法验证实时播放流畅度。默认放大画面中心，点击图片打开原图。</p><main>']
    for body in BODIES:
        parts.append(f'<article><b>{body}</b><a target="_blank" rel="noopener"><img alt="{body}"></a><small></small></article>')
    parts.append('''</main><input type="range" aria-label="帧号" min="0"><nav>
<button id="prev">上一帧</button><button id="play">播放</button><button id="next">下一帧</button>
<button id="center">回到中心帧</button><select aria-label="速度">
<option value="1">原速</option><option value=".5">半速</option><option value=".25" selected>四分之一速</option>
</select><label><input type="checkbox">全图</label><output></output></nav>''')
    data = {k: r[k] for k in ("fps", "frames", "frame", "images", "errors_ms")}
    parts.append('<script>const d=' + json.dumps(data, allow_nan=False) + ';')
    parts.append('''
const $=s=>document.querySelector(s), slider=$('input'), n=d.frames.length;
const cards=[...document.querySelectorAll('article')],center=d.frames.indexOf(d.frame);
let i=center,timer;
slider.max=n-1;
function show(at){
  i=(at+n)%n;slider.value=i;
  $('output').textContent='第 '+d.frames[i]+' 帧  ·  '+(d.frames[i]/d.fps).toFixed(4)+' s';
  cards.forEach(card=>{
    const name=card.querySelector('b').textContent,url=d.images[name][i];
    card.querySelector('img').src=url;card.querySelector('a').href=url;
    card.querySelector('small').textContent=d.errors_ms[name]?
      '轨道偏差 '+d.errors_ms[name][i].toFixed(3)+' ms':'模拟图，未读取时钟';
  });
}
function pause(){clearInterval(timer);timer=null;$('#play').textContent='播放';}
function play(){timer=setInterval(()=>show(i+1),1000/(d.fps*Number($('select').value)));$('#play').textContent='暂停';}
function move(a){pause();show(a);}
$('#play').onclick=()=>timer?pause():play();
$('#prev').onclick=()=>move(i-1);$('#next').onclick=()=>move(i+1);
$('#center').onclick=()=>move(center);slider.oninput=()=>move(Number(slider.value));
$('select').onchange=()=>{if(timer){pause();play();}};
$('input[type=checkbox]').onchange=e=>document.body.classList.toggle('full',e.target.checked);
document.onkeydown=e=>{
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if(e.key==='ArrowRight')move(i+1);
  if(e.key==='ArrowLeft')move(i-1);
};
show(center);
const preload=Object.values(d.images).flat().map(url=>{const im=new Image();im.src=url;return im;});
</script></html>''')
    return "\n".join(parts)
