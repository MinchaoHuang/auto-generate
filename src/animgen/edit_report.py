"""把逐帧位置与体型回读画在同一份可离线查看的 HTML 里。"""
from __future__ import annotations

from html import escape
import json
from pathlib import Path


def write_review(path: Path, report: dict) -> None:
    request = report["edit"]
    plant = request["op"] == "plant"
    metric = "travel" if plant else "max_error"
    title = "左" if request["joint"].startswith("Left") else "右"
    title += "脚锁定" if plant else "手相对调整" if request.get("offset") is not None else "手固定目标"
    measure = "水平累计路程" if plant else "最大目标误差"
    outcome = "体型复测通过" if report.get("studio") else "仅默认骨架通过"
    if not report["accepted"]:
        outcome = "未通过"
    data = {}
    table = []
    for name, row in (report.get("studio") or {}).items():
        cells = "".join(f"<td>{row[k][metric]:.6f}</td>" if k in row else "<td>—</td>"
                        for k in ("before", "shared", "adapted"))
        reason = row.get("reason", "通过")
        if row.get("unreachable"):
            worst = max(row["unreachable"], key=lambda v: v["shortfall"])
            reason += f" · 第 {worst['frame']} 帧差 {worst['shortfall']:.4f} stud"
        elif not row["verified"] and "max_change_deg" in row:
            reason += f" · 最大改动 {row['max_change_deg']:.2f}°"
        table.append(f'<tr><th>{escape(name)}</th>{cells}<td>{escape(reason)}</td></tr>')
        data[name] = {"first": request["hold"][0], "goal": row["goal"], **row["points"]}
    if report.get("trace"):
        data["默认骨架 FK"] = {"first": request["window"][0], "goal": report["goal"],
                               "before": [r["before"] for r in report["trace"]],
                               "shared": [r["after"] for r in report["trace"]]}
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 编辑复核</title>
<style>
*{{box-sizing:border-box}}body{{background:#101821;color:#e1eaf1;font:16px/1.6 system-ui;margin:3vw auto;
max-width:970px;padding:0 20px;font-variant-numeric:tabular-nums}}
small,p{{color:#a5b8c9}}h1{{font-size:30px;margin:10px 0 0}}h2{{font-size:18px}}b{{color:#70eac7}}
section{{background:#182535;padding:20px;border-radius:12px;margin:20px 0;overflow:auto}}
table{{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}}td,th{{padding:10px;text-align:left;
border-bottom:1px solid #33465a}}select{{color:inherit;background:#22374c;border:1px solid #405470;
padding:8px;border-radius:6px}}svg{{width:100%;display:block;max-height:300px;margin:8px 0}}
input{{width:70%;accent-color:#70eac7;vertical-align:middle}}output{{padding:0 12px}}#detail{{font-size:14px}}
</style><main>
<small>ANIMGEN　 / 　R15　 · 　{escape(report['parent'])}</small>
<h1>{title}　·　{outcome}</h1>
<p>编辑窗 {request['window'][0]}–{request['window'][1]} 帧　 / 　保持窗 {request['hold'][0]}–{request['hold'][1]} 帧　 / 　单位 stud</p>
{escape(report.get("reason", ""))}
<section {"hidden" if not table else ""}><h2>Studio 编辑模式　·　{measure}</h2>
<table><thead><tr><th>体型</th><th>原版</th><th>共享修正</th><th>分体型修正</th><th>分体型复测</th></tr></thead>
<tbody>{''.join(table)}</tbody></table>
<p>数值越低越好。共享修正直接使用默认骨架的关节旋转。分体型版本重新解算并回读。缺失值表示没有实测结果。</p></section>
<section {"hidden" if not data else ""}>
<select id="body" aria-label="体型"></select>　<select id="plane" aria-label="投影方向">
<option value="02">俯视 X / Z</option><option value="21">侧视 Z / Y</option><option value="01">正视 X / Y</option></select>
<svg id="chart" viewBox="0 0 760 300" aria-label="相对于目标的末端轨迹"></svg>
<input type="range" min="0" id="frame" aria-label="采样帧"><output id="index"></output>
<div id="detail"></div></section>
<p>十字为目标，圆点为当前帧。坐标相对 HumanoidRootPart。Studio 仅显示保持窗，默认骨架显示整个编辑窗。
{"锁脚只约束水平位置，图中纵向高度以目标段均值为参考。" if plant else "手部测量点为手中心。"}
几何通过后仍需要复核姿态、节奏与遮挡。</p></main>
<script type="application/json" id="payload">{payload}</script>"""
    path.write_text(html + SCRIPT, encoding="utf-8")


SCRIPT = """
<script>
const get = id => document.getElementById(id)
const data = JSON.parse(get('payload').textContent), body = get('body'), plane = get('plane'), frame = get('frame')
const series = [['before','原版','#ffb775'],['shared','共享修正','#a5b4ff'],['adapted','分体型修正','#70eac7']]
const plant = document.title.includes('脚锁定')
for(const name in data) body.add(new Option(name,name))
plane.value = plant ? '02' : '21'
function draw() {
 const row = data[body.value]
 if (!row) return
 const [x,y] = [...plane.value].map(Number), n = +frame.value
 const available = series.filter(([k]) => row[k])
 const diff = (p,i) => p[i]-row.goal[i]
 const max = Math.max(.001,...available.flatMap(([k])=>row[k].map(p=>Math.max(Math.abs(diff(p,x))/2.4,Math.abs(diff(p,y))))))
 const coord = p => [380+135*diff(p,x)/max,150+(y===1?-1:1)*135*diff(p,y)/max]
 let view = '<path d="M380 0V300 M0 150H760" stroke="#51687f" stroke-dasharray="4 5"/>'
 let labels = []
 for(const [key,label,color] of available) {
  const pts = row[key], pos = pts[n], [cx,cy] = coord(pos)
  view += '<polyline fill="none" stroke="'+color+'" stroke-width="2.5" points="'+pts.map(coord).join(' ')+'"/>'
  view += '<circle r="5" fill="'+color+'" cx="'+cx+'" cy="'+cy+'"/>'
  const err = Math.hypot(diff(pos,0),plant?0:diff(pos,1),diff(pos,2))
  labels.push('<span style="color:'+color+'">'+label+' · 偏差 '+err.toFixed(6)+'</span>')
 }
 get('chart').innerHTML = view+'<path d="M371 150H389 M380 141V159" stroke="white" stroke-width="1.5"/>'
 get('index').textContent = '第 '+(row.first+n)+' 帧'
 get('detail').innerHTML = labels.join('　')
}
function reset() {
 frame.max = data[body.value].before.length-1
 frame.value = Math.floor(frame.max/2)
 frame.disabled = frame.max === '0'
 draw()
}
body.onchange = reset
frame.oninput = plane.onchange = draw
if(body.value) reset()
</script></html>
"""
