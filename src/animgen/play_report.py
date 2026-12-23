"""生成离线试玩报告，逐张对照输入、游戏状态与截图，不假定录像和探针时钟相同。"""
from __future__ import annotations

import html
from pathlib import Path


def render(folder: Path, log: dict):
    esc = lambda value: html.escape(str(value), quote=True)
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Studio 单人试玩</title><style>
*{box-sizing:border-box}body{background:#091723;color:#eef2ee;margin:24px auto;width:min(1260px,94vw);
font:15px/1.5 system-ui,sans-serif}header,nav,.data{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
header{justify-content:space-between}h1{font-size:23px;color:#ffcf86}code,p{color:#a8c0cf}
button,a{border:1px solid #325066;background:#142839;color:#f6f3e9;padding:7px 12px;border-radius:6px;
cursor:pointer;text-decoration:none;font:inherit}button[aria-current=true]{background:#7de4d8;color:#092531}
img,video{width:100%;max-height:72vh;object-fit:contain;background:#06121a;border-radius:8px}
section{margin:14px 0}span{padding:6px 10px;background:#142839;color:#a3ebeb;border-radius:5px}
.data{margin:10px 0}summary{cursor:pointer}pre{white-space:pre-wrap;color:#ffb09a}
</style><header><h1>Studio 单人试玩</h1>''',
             f'<code>{esc(log["build"])}</code><b>{"检查通过" if log["pass"] else "检查失败"}</b>',
             '<a href="play.json">完整记录</a></header>']
    if log.get("error"):
        parts.append(f'<pre>{esc(log["error"])}</pre>')
    parts.append('<p>按左右方向键切换截图。状态采样略早于截图，时间从连接测试场景后算起。</p><nav>')
    steps = log["steps"]
    for i, step in enumerate(steps):
        parts.append(f'<button aria-current="{str(i==0).lower()}">{esc(step["name"])}</button>')
    parts.append('</nav>')
    previous = -1
    for i, step in enumerate(steps):
        row = step["state"]
        image = esc(Path(step["image"]).name)
        name = esc(step["name"])
        inputs = " → ".join(a["key"] + (f' {a["hold_ms"]}ms' if a["hold_ms"] else "")
                            for a in log["inputs"] if previous < a["t"] <= step["t"])
        previous = step["t"]
        values = [f'{previous:.2f} s', row.get("Phase","—"), "玩家 HP "+str(row.get("PlayerHP","—")),
                  "敌人 HP "+str(row.get("EnemyHP","—")), "奖励 "+str(row.get("Reward","—")),
                  "本段输入 "+(inputs or "无")]
        parts.append('<section'+(' hidden' if i else '')+'><div class="data">')
        parts.extend(f'<span>{esc(x)}</span>' for x in values)
        parts.append(f'</div><img src="{image}" alt="{name}"></section>')
    if (folder/"play.mp4").is_file():
        status = log.get("recording", {}).get("status")
        parts.append(f'<details><summary>主战斗录像 · {esc(status)}</summary>'
                     '<video controls preload="metadata" src="play.mp4"></video></details>')
    parts.append('''<script>
const buttons=[...document.querySelectorAll("button")],frames=[...document.querySelectorAll("section")];
let at=0;
function show(i){
 at=(i+buttons.length)%buttons.length;
 buttons.forEach((b,j)=>{b.setAttribute("aria-current",String(j===at));frames[j].hidden=j!==at});
}
buttons.forEach((b,i)=>b.onclick=()=>show(i));
document.addEventListener("keydown",e=>{
 if(e.target.tagName==="VIDEO"||!buttons.length)return;
 if(e.key==="ArrowRight")show(at+1);
 if(e.key==="ArrowLeft")show(at-1);
});
</script></html>''')
    (folder/"index.html").write_text("\n".join(parts), encoding="utf-8")
