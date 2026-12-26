"""校验两组已实拍的三体型连续帧，生成互换顺序的匿名联系表及独立答案。"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import secrets
import shutil
import tempfile
from pathlib import Path

from animgen.body_review import BODIES, _check_clock
from animgen.steps import contact_sheet


def load_capture(folder):
    data = json.loads((folder/"report.json").read_text())
    if data["mode"] != "edit" or data["clock_verified"] is not True:
        raise ValueError("只能使用有轨道记录的实拍")
    frames = data["frames"]
    if not 2 <= len(frames) <= 16 or frames != list(range(frames[0], frames[-1]+1)):
        raise ValueError("需要 2–16 个连续帧")
    rows, hashes = [], []
    for body in BODIES:
        trace = data["traces"][body]
        if trace.get("mode") != "edit":
            raise ValueError("缺少体型实拍记录")
        _check_clock(body, trace, [i/data["fps"] for i in frames], data.get("duration_s", trace["length_s"]))
        paths = [(folder/p).resolve() for p in data["images"][body]]
        if len(paths) != len(frames) or any(p.parent != (folder/"frames").resolve() for p in paths):
            raise ValueError("实拍目录或数量不符")
        digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        if len(set(digests)) < 2:
            raise ValueError("没有可辨认的动态画面")
        if "image_sha256" in data and data["image_sha256"][body] != digests:
            raise ValueError("实拍文件有变化")
        rows.append(list(map(str, paths)))
        hashes.append(digests)
    return data, rows, hashes



def viewer(frames, fps, ground=None):
    """复用匿名联系表，确保 A、B 同时换帧，无需把原视频或候选路径交给评审。"""
    payload = json.dumps({"frames": frames, "fps": fps, "ground": ground}, allow_nan=False).replace("<", r"\u003c")
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>动作盲评 · A / B</title>
<style>
*{box-sizing:border-box}body{background:#0d1621;color:#f4f7fa;font:15px/1.6 system-ui;
max-width:1050px;margin:auto;padding:20px}h1{font-size:24px;margin:0}p,small{color:#acc2d5}
nav,header{display:flex;align-items:center;flex-wrap:wrap;gap:9px}
header{justify-content:space-between}nav{position:sticky;top:0;background:#0d1621;padding:12px 0}
b,output,a{color:#85edcc}a{text-decoration:none}button,select{font:inherit;background:#1b3043;color:white;
border:1px solid #436075;padding:6px 12px;border-radius:8px;cursor:pointer}button:hover{border-color:#85edcc}
#run{background:#85edcc;color:#0d1621}input{width:100%;accent-color:#85edcc}
main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}article{background:#172738;
border-radius:10px;padding:8px}canvas{width:100%;display:block;border-radius:6px;margin-top:5px}
@media(max-width:600px){body{padding:9px}article{padding:3px}button,select{padding:4px}}
</style><header><h1>三体型同步对照</h1><b>R15　/　Studio</b></header>
<p>每行对比同一体型。左右键逐帧，点 A 或 B 展开连续帧。画面来自编辑模式定位，循环处不代表原动作接缝。</p>
<nav><button id="run" disabled>播放</button><button id="prev">上一帧</button><button id="next">下一帧</button>
<select aria-label="倍速"><option value=".125">⅛ 倍</option><option selected value=".25">¼ 倍</option>
<option value=".5">½ 倍</option><option value="1">原速</option></select><output></output>
<input type="range" min="0" aria-label="帧号"></nav><main></main>
<script>
const data=__DATA__, n=data.frames.length, $=s=>document.querySelector(s);
let i=Math.floor(n/2), timer;
const slider=$('input'), cards=[], images=['A','B'].map(name=>{const im=new Image();im.src=name+'.png';return im});
slider.max=n-1;
if(data.ground){
 document.title=$('h1').textContent='三体型脚底对照';
 $('p').textContent='左侧为原片，右侧为建议版。左右键逐帧查看。读数来自同一动作、体型和时刻的独立测量，按脚部包围盒计算。负值表示穿地。';
 const link=document.createElement('a');link.href='summary.md';link.textContent='查看窗口验收记录 ↗';
 $('header').append(link);
}
for(const [row,body] of ['Masculine','Feminine','Block'].entries()){
 images.forEach((im,col)=>{
  const box=document.createElement('article'),a=document.createElement('a'),canvas=document.createElement('canvas');
  a.href=im.src;a.target='_blank';a.rel='noopener';a.textContent='AB'[col]+'　/　'+body;
  const note=document.createElement('div');
  if(data.ground)a.textContent=['原片','建议版'][col]+'　/　'+body;
  box.append(a,canvas,note);$('main').append(box);cards.push({row,canvas,im,note,body,col});
 });
}
function show(at){
 i=(at+n)%n;slider.value=i;$('output').textContent='第 '+data.frames[i]+' 帧　·　'+(data.frames[i]/data.fps).toFixed(3)+' 秒';
 for(const {row,canvas,im,note,body,col} of cards){
  if(data.ground){
   const [l,r,status]=data.ground[body][col][i];
   note.style.color=status?'#ffb26d':'#b6ebde';
   note.textContent='左 '+l.toFixed(3)+'　右 '+r.toFixed(3)+' stud　'+status;
  }
  const gap=4,w=(im.naturalWidth-gap*(n-1))/n,h=(im.naturalHeight-2*gap)/3;
  canvas.width=w;canvas.height=h;
  canvas.getContext('2d').drawImage(im,i*(w+gap),row*(h+gap),w,h,0,0,w,h);
 }
}
function pause(){clearInterval(timer);timer=null;$('#run').textContent='播放'}
function play(){timer=setInterval(()=>show(i+1),1000/(data.fps*Number($('select').value)));$('#run').textContent='暂停'}
Promise.all(images.map(im=>im.decode())).then(()=>{
 show(i);$('#run').disabled=false;
 $('#run').onclick=()=>timer?pause():play();
 $('#prev').onclick=()=>{pause();show(i-1)};$('#next').onclick=()=>{pause();show(i+1)};
 slider.oninput=()=>{pause();show(Number(slider.value))};
 $('select').onchange=()=>{if(timer){pause();play()}};
 document.onkeydown=e=>{
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if(e.key==='ArrowRight')$('#next').click();
  if(e.key==='ArrowLeft')$('#prev').click();
 };
}).catch(()=>{$('output').textContent='无法解码连续帧，请检查 A.png、B.png'});
</script></html>""".replace("__DATA__",payload)


def paired(first, second, out, readback=None):
    if out.exists():
        raise ValueError("请使用新的输出目录")
    left, right = map(load_capture, (first, second))
    a,b = left[0], right[0]
    if any(a[k] != b[k] for k in ("frames","fps")) or a["source_sha256"] == b["source_sha256"]:
        raise ValueError("需要两个不同候选，且帧率与帧号一致")
    for body in BODIES:
        for field in ("camera","look_at"):
            va, vb = a["traces"][body].get(field), b["traces"][body].get(field)
            if not va or not vb or len(va) != 3 or len(vb) != 3 or not math.dist(va, vb) <= 1e-4:
                raise ValueError("机位不同，需按相同条件重拍")
    out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)
        if readback is not None:
            _ground_page(root, left, right, readback)
            root.rename(out)
            return
        order = secrets.randbelow(2)
        keys = {}
        for judge in (1, 2):
            seat = root/f"seat{judge}"
            seat.mkdir()
            keys[seat.name] = {}
            for letter, idx in zip("AB", [order, 1-order]):
                data, rows, hashes = (left, right)[idx]
                png = seat/f"{letter}.png"
                if judge == 1:
                    if not contact_sheet(rows, png, cell_w=320, crop=[-.38,-.36,.38,.31]):
                        raise RuntimeError("联系表生成失败，请检查 Blender")
                else:
                    shutil.copyfile(root/"seat1"/("B.png" if letter=="A" else "A.png"), png)
                keys[seat.name][letter] = dict(id=data["id"], source=data["source_sha256"],
                                                images=hashes, sheet=hashlib.sha256(png.read_bytes()).hexdigest())
            (seat/"task.md").write_text(f"按 A.png 和 B.png 独立判断。每行依次为 Masculine、Feminine、Block。"
                f"每列按时间从左到右，帧号 {a['frames']}，{a['fps']} fps。"
                "写出更符合需求的版本、具体帧段和无法确定的地方。允许平局。", encoding="utf-8")
            (seat/"index.html").write_text(viewer(a["frames"], a["fps"]), encoding="utf-8")
            order = 1-order
        (root/"key.json").write_text(json.dumps(keys, indent=2))
        root.rename(out)


def _ground_page(root, left, right, readback):
    """具名脚底对照。仅接受与两次截图同输入、同时刻的实测记录。"""
    from animgen.ground_studio import annotate, _markdown

    report = annotate(json.loads(readback.read_bytes()))
    shots = (left, right)
    for (data, _, _), digest in zip(shots, ("source_sha256", "fixed_sha256")):
        if (data["source_sha256"] != report[digest] or data["frames"] != report["frames"]
                or data["fps"] != report["fps"]):
            raise ValueError("脚底回读与截帧输入或时间轴不一致")
    ground = {body: [] for body in BODIES}
    for letter, key, (_, rows, _) in zip("AB", ("before", "after"), shots):
        if not contact_sheet(rows, root/(letter+".png"), cell_w=380, crop=[-.22,-.015,.22,.33]):
            raise RuntimeError("联系表生成失败，请检查 Blender")
        for body in BODIES:
            lost = report["verdict"]["per_body"][body]["lost_support_frames"]
            values = []
            for point in report[key][body]["samples"]:
                l, r = (point[j]["height"] for j in ("LeftFoot", "RightFoot"))
                status = "穿地超限" if min(l,r) < -report["depth_limit_stud"] else ""
                if key == "after" and point["frame"] in lost:
                    status = "失去支撑"
                values.append([l, r, status])
            ground[body].append(values)
    (root/"report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    (root/"summary.md").write_text(_markdown(report), encoding="utf-8")
    (root/"index.html").write_text(viewer(report["frames"], report["fps"], ground), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("first", type=Path)
    ap.add_argument("second", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--readback", type=Path, help="改为生成具名脚底对照，指定 ground-check 的 report.json")
    args = ap.parse_args()
    paired(args.first, args.second, args.out, args.readback)
