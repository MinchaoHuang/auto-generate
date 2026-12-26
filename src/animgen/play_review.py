"""离线检查 Studio 录像的帧时间，按日志定位待看的画面。仅使用本机 FFmpeg。"""
from __future__ import annotations

import bisect
import html
import json
import math
import re
import shutil
import statistics
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _time(t):
    _require(type(t) in (int, float) and math.isfinite(t) and t >= 0, f"无效时间 {t!r}")
    return t


def _run(*args):
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{args[0]} 无法运行，请检查本机 FFmpeg 安装或录像时长") from exc
    if proc.returncode or proc.stderr.strip():
        raise RuntimeError(f"{args[0]} 读取录像失败 {proc.stderr[:500]}")
    return proc.stdout


def _frame_clock(meta, rows, decoded):
    """编码器的时间单位和容器可能不同，按秒核对每帧，不以常量帧率代替。"""
    _require(meta["status"] == "completed", "录像未完成")
    _require(meta["timing"]["origin"] == "first_encoded_frame", "未知的录像时间原点")
    tick = Fraction(meta["timing"]["time_base"])
    _require(tick > 0 and len(rows) == meta["video"]["encoded_frame_count"] == len(decoded)
             and len(rows) >= 2, "时间基或录像帧数不符")
    pts = []
    previous = -1
    for i, row in enumerate(rows):
        _require(type(row["frame_index"]) is int and row["frame_index"] == i
                 and type(row["pts"]) is int, f"第 {i} 帧索引或时间戳不符")
        t = float(row["pts"] * tick)
        actual = _time(float(decoded[i]["pts_time"]))
        _require((i > 0 or t == 0) and t > previous and (not i or actual > pts[-1])
                 and abs(actual - t) <= .001001, f"第 {i} 帧时间倒退、重复或与视频相差超过 1 ms")
        pts.append(actual)
        previous = t
    return pts


def _events(log, meta, pts):
    # Playback.press 在发送命令之前计时；shot 在探针返回之后计时。
    # creation_timestamp_ms 是录像创建时间，不能证明它就是第一帧的时钟值。
    origin = _time(meta["creation_timestamp_ms"]) / 1000
    events, warnings, offsets, seen, sync = [], [], [], set(), []
    paired = set()
    if log.get("pass") is not True or "error" in log or "stop_error" in log:
        warnings.append("原试玩未通过或不完整，保留现场供复核")
    health = meta.get("capture_health", {})
    if health.get("observed_capture_drops"):
        warnings.append(f"录制器报告丢帧 {health['observed_capture_drops']}")
    for item in [health, log["recording"]]:
        warnings.extend(map(str, item.get("warnings", [])))

    def add(kind, label, t, target):
        events.append(dict(kind=kind, label=label, source_s=t, video_s=target,
                           estimated=kind != "gap", frame=None, window=[]))

    for name in ("steps", "inputs"):
        _require(isinstance(log[name], list), f"无效 {name}")
        times = [_time(row["t"]) for row in log[name]]
        _require(times == sorted(times), f"{name} 时间倒退")
    for row in log["steps"]:
        state = row["state"]
        now = state.get("now")
        if now is not None:
            offsets.append(_time(now) - row["t"] - origin)
        client = state.get("client", {})
        for key, value in client.items():
            if not re.fullmatch(r"(Cast|Marker|Hit)At[A-Z0-9]+", key):
                continue
            stamp = _time(value)
            if (key, stamp) not in seen:  # 多次探针会读出同一个持久属性
                seen.add((key, stamp))
                add("client", key, stamp, stamp - origin)
            # 只比较同一探针中同轮只出手一次的技能，避免旧的命中属性与新动作拼接。
            skill = key.removeprefix("MarkerAt")
            hit = client.get("HitAt" + skill)
            cast = client.get("CastAt" + skill)
            if (key.startswith("MarkerAt") and (key, stamp) not in paired
                    and cast is not None and hit is not None
                    and state.get("Cast" + skill) == state.get("Hit" + skill) == 1
                    and _time(cast) <= min(_time(hit), stamp)):
                paired.add((key, stamp))
                delta = round((stamp - hit) * 1000, 3)
                sync.append(dict(skill=skill, round=state.get("Round"), marker_minus_hit_ms=delta))
                if abs(delta) > 150:  # check_trial_play.verify
                    warnings.append(f"{skill} 客户端动画标记和命中通知相差 {delta:+g} ms，超过 ±150 ms")
    offset = None
    if len(offsets) >= 2 and max(offsets) - min(offsets) <= .10:
        offset = statistics.median(offsets)
    else:
        warnings.append("时钟锚点不足两个或偏移跨度超过 100 ms，暂停定位按键和检查点")
    for name, field in (("steps", "name"), ("inputs", "key")):
        for row in log[name]:
            _require(isinstance(row[field], str), f"无效 {field}")
            add(name, row[field], row["t"], row["t"] + offset if offset is not None else None)

    intervals = [b-a for a, b in zip(pts, pts[1:])]
    typical = statistics.median(intervals)
    for i, gap in enumerate(intervals, 1):
        if gap > 2 * typical + 1e-9:
            add("gap", f"长帧间隔 {gap*1000:.1f} ms", pts[i], pts[i])
    if any(e["kind"] == "gap" for e in events):
        warnings.append("存在大于中位数两倍的录像帧间隔，原因待查")
    events.sort(key=lambda e: e["video_s"] if e["video_s"] is not None else math.inf)
    for event in events:
        t = event["video_s"]
        if t is None or not pts[0] <= t <= pts[-1]:
            continue  # 不把未覆盖事件硬贴到首尾帧
        j = bisect.bisect_left(pts, t)
        i = min((max(0, j-1), j), key=lambda k: abs(pts[k] - t))
        event.update(frame=i, pts_s=pts[i], window=list(range(max(0, i-3), min(len(pts), i+4))))
    return dict(events=events, warnings=warnings, client_sync=sync, frame_pts_s=pts,
                creation_s=origin, alignment=meta["timing"].get("game_clock_alignment"),
                estimated_video_minus_log_s=offset, anchor_count=len(offsets),
                median_frame_ms=1000 * typical, max_frame_ms=1000 * max(intervals))


def _extract(video, folder, events):
    indices = sorted({i for e in events for i in e["window"]})
    if not indices:
        return
    # 按解码序号取帧，时间留在 report 里。输出 JPEG 时重编号，避免相邻的
    # 可变帧率画面被取整到同一个编码时间戳。passthrough 禁止自动补帧。
    spans = []
    for i in indices:
        if spans and spans[-1][1] == i-1:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    select = "+".join(f"between(n,{a},{b})" for a, b in spans)
    _run("ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-i", video,
         "-map", "0:v:0", "-vf", f"select='{select}',setpts=N/TB,scale=384:-2", "-fps_mode", "passthrough",
         "-q:v", "3", str(folder / "raw-%06d.jpg"))
    images = sorted(folder.glob("raw-*.jpg"))
    _require(len(images) == len(indices), "解码得到的画面数量不符")
    for path, i in zip(images, indices):
        path.rename(folder / f"frame-{i}.jpg")


def _render(report):
    def esc(value):
        return html.escape(str(value))

    pts = report["frame_pts_s"]
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>动态评审 · Studio 录像</title><style>
*{box-sizing:border-box}body{background:#0b1720;color:#eaf3f6;max-width:1320px;margin:auto;
padding:2vw;font:15px/1.55 system-ui,sans-serif}b,h1{color:#8de7d6}h1{font-size:24px}
p,small,a{color:#a4bfd0}main{display:grid;grid-template-columns:1fr minmax(220px,25%);gap:16px}
video,img{display:block;width:100%;border-radius:6px}video{max-height:54vh;background:black}
button,select{background:#182c3a;border:1px solid #314655;border-radius:6px;color:inherit;
padding:7px;cursor:pointer;font:inherit}button:hover,button[aria-current=true]{border-color:#8de7d6;color:#8de7d6}
nav{overflow:auto;max-height:77vh}nav button{display:block;width:100%;margin:0 0 5px;text-align:left}
#strip{display:flex;gap:3px;overflow:auto;margin:12px 0}#strip button{flex:1;padding:2px;font-size:12px;min-width:80px}
aside{color:#ffce8d}section{min-width:0}@media(max-width:700px){main{grid-template-columns:1fr}nav{max-height:36vh}}
</style><h1>动态评审 · Studio 录像</h1>''',
             f'<b>{len(pts)} 帧 · 中位间隔 {report["median_frame_ms"]:.1f} ms · 最长 {report["max_frame_ms"]:.1f} ms</b> · <a href="report.json">时间证据</a>',
             '<p>按键和探针通过日志时钟估算，客户端事件以录像创建时间估算。时间仅供定位，无法确认输入延迟、画面命中或游戏掉帧。图条显示实际连续帧，点击看大图。</p>']
    parts.extend(f'<aside>{esc(w)}</aside>' for w in report["warnings"])
    parts.extend(f'<span>{esc(r["skill"])} 标记减命中通知 {r["marker_minus_hit_ms"]:+g} ms　</span>'
                 for r in report["client_sync"])
    parts.append('''<main><section><video controls muted playsinline preload="metadata" src="play.mp4"></video>
<p><button id="watch">回看前 0.5 秒起</button> <select aria-label="播放速度"><option>1</option>
<option selected>0.5</option><option>0.25</option></select> 倍速　<b id="focus"></b></p>
<div id="strip"></div></section><nav aria-label="录像事件">''')
    labels = dict(client="客户端", inputs="按键", steps="探针", gap="录像")
    missing = []
    for e in report["events"]:
        label = labels[e["kind"]] + " · " + esc(e["label"])
        if e["frame"] is None:
            missing.append(label)
            continue
        prefix = "≈" if e["estimated"] else ""
        parts.append(f'<button data-frame="{e["frame"]}">{label}<br><small>{prefix}{e["video_s"]:.3f} s · #{e["frame"]}</small></button>')
    parts.append('</nav></main><p>未定位或超出录像范围　' + (" / ".join(missing) or "无") + '</p>')
    parts.append('<script>const pts=' + json.dumps(pts, allow_nan=False) + ';')
    parts.append('''
const $=s=>document.querySelector(s),v=$('video'),rows=[...document.querySelectorAll('nav button')];
let at=0;
function choose(row) {
  rows.forEach(b=>b.setAttribute('aria-current',String(b===row)));
  at=Number(row.dataset.frame);
  v.pause();v.currentTime=pts[at];
  $('#focus').textContent=row.firstChild.textContent;
  $('#strip').replaceChildren();
  for(let i=Math.max(0,at-3);i<=Math.min(pts.length-1,at+3);i++){
    const b=document.createElement('button'),im=document.createElement('img');
    im.src='frame-'+i+'.jpg';im.alt='第 '+i+' 帧';
    b.append(im,'#'+i+' · '+pts[i].toFixed(3)+'s');
    b.setAttribute('aria-current',String(i===at));
    b.onclick=()=>{v.pause();v.currentTime=pts[i];};
    $('#strip').appendChild(b);
  }
}
const speed=()=>v.playbackRate=Number($('select').value);
$('select').onchange=speed;
$('#watch').onclick=()=>{v.currentTime=Math.max(0,pts[at]-.5);speed();v.play();};
rows.forEach(b=>b.onclick=()=>choose(b));
function ready(){speed();if(rows.length)choose(rows[0]);}
if(v.readyState)ready();else v.onloadedmetadata=ready;
</script></html>''')
    return "\n".join(parts)


def review_play(source: Path, out: Path) -> dict:
    """单次录制的便携评审包。输出目录必须为空，任何失败都不更改源录制。"""
    source, out = Path(source).resolve(), Path(out).resolve()
    _require(source != out and (not out.exists() or out.is_dir() and not any(out.iterdir())),
             "请指定新的或空的评审目录")
    log, meta, rows = (json.loads((source / name).read_text(encoding="utf-8"))
                       for name in ("play.json", "manifest.json", "frame_times.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp)
        video = folder / "play.mp4"
        shutil.copyfile(source / "play.mp4", video)
        decoded = json.loads(_run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                  "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                                  "-of", "json", video)).get("frames", [])
        try:
            _require(log["recording"]["status"] == "completed", "缺少完整的录像记录")
            rid = log["recording"].get("recording_id")
            if rid and meta["video"].get("file"):
                _require(rid == Path(meta["video"]["file"]).stem, "试玩与录像记录 ID 不符")
            pts = _frame_clock(meta, rows, decoded)
            report = _events(log, meta, pts)
        except (KeyError, TypeError, AttributeError, OverflowError, ZeroDivisionError) as exc:
            raise ValueError(f"录像时间记录格式错误 {exc}") from exc
        report.update(build=log.get("build"), recording_id=meta.get("recording_id"))
        _extract(video, folder, report["events"])
        (folder / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        (folder / "index.html").write_text(_render(report), encoding="utf-8")
        folder.replace(out)
    return dict(index=str(out / "index.html"), report=str(out / "report.json"), frames=len(pts),
                events=len(report["events"]), located=sum(e["frame"] is not None for e in report["events"]),
                warnings=report["warnings"])
