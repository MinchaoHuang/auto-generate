"""默认 R15 的离线 FK 回放。按原始采样时间对齐，保留瞬态和帧率差异。"""
from __future__ import annotations

import json
import math

from animgen.r15 import PARENT


def render(reports: list[dict]) -> str:
    """嵌入一到两个 dynamic.analyze 结果。所有用户文本均通过 textContent 显示。"""
    if not 1 <= len(reports) <= 2:
        raise ValueError("回放需要 1 或 2 个候选")
    for r in reports:
        if not (math.isfinite(r["fps"]) and r["fps"] > 0 and 0 < r["frames"] == len(r["poses"])):
            raise ValueError("回放帧率或姿势数无效")
    payload = json.dumps({"reports": reports, "parent": PARENT}, ensure_ascii=False,
                         allow_nan=False, separators=(",", ":"))
    return _PAGE.replace("@data@", payload.replace("<", r"\u003c"))


_PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R15 动作复核</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0a1019;color:#edf5fc;font:14px/1.55 system-ui,sans-serif;
font-variant-numeric:tabular-nums;accent-color:#63efd1}
main{width:min(1220px,95%);margin:22px auto}header,nav,.row,.legend{display:flex;flex-wrap:wrap;align-items:center;gap:9px}
header,.row{justify-content:space-between}strong{color:#63efd1;letter-spacing:.12em}
h1{font-size:24px;margin:0 0 5px}p{color:#aabed2;margin:4px 0 12px}
button,select{background:#1a293c;color:inherit;border:1px solid #35485e;border-radius:8px;padding:7px 12px;
font:inherit;cursor:pointer}button:hover,select:hover,button:focus-visible{border-color:#63efd1}
button:disabled{opacity:.48}#play{background:#63efd1;color:#0b2624;font-weight:700;min-width:78px}
nav{position:sticky;top:0;padding:12px 0;background:#0a1019;z-index:1}
#scrub{width:100%;margin:2px 0;cursor:pointer}#clock{margin-left:auto;color:#bde9ff}
#cards{display:grid;grid-auto-columns:1fr;grid-auto-flow:column;gap:14px;align-items:start}
article{min-width:0;border:1px solid #29384c;background:#101c2b;border-radius:14px;padding:14px}
article:only-child{width:min(100%,820px);margin:auto}
h2{margin:0;overflow-wrap:anywhere;font:600 15px/1.6 ui-monospace,monospace}
small,.count{color:#aabed2;font-size:13px}.row{margin:5px 0 10px}
canvas{display:block;width:100%;background:#080f18;border-radius:8px}
.rig{height:clamp(245px,38vh,388px)}.chart{height:98px;cursor:crosshair;touch-action:none}
.legend{margin:7px 0;justify-content:space-between;font-size:13px}
h3{font-size:15px;margin:14px 0 7px}.events{max-height:285px;overflow:auto}
.events button{display:block;width:100%;text-align:left;padding:8px 10px;margin:0 0 6px;overflow-wrap:anywhere}
.events b{display:block;font-size:13px;color:#9cccf9}.events .review b{color:#ffbd73}
.events button[aria-current=true]{background:#193834;border-color:#63efd1}
@media(max-width:760px){#cards{grid-auto-flow:row}.rig{height:238px}nav{gap:5px}button,select{padding:7px 9px}article{padding:10px}}
</style>
<main>
<header><h1><strong>R15</strong> 动作复核</h1><span>默认骨架 · FK 离线预览</span></header>
<p>连线表示部件中心。按秒同步，短片播完保持末帧。请在 Studio 确认实际体型、穿模与接触效果。</p>
<nav>
<button id="play">播放</button><button id="prev">前一帧</button><button id="next">后一帧</button>
<select id="rate" aria-label="播放速度"><option value=".25">0.25×</option><option value=".5">0.5×</option>
<option value="1" selected>1×</option><option value="2">2×</option></select>
<select id="angle" aria-label="观察方向"><option value="0">正视</option><option value="2">侧视</option></select>
<label><input type="checkbox" id="trace" checked>轨迹</label>
<label><input type="checkbox" id="loop">循环</label>
<output id="clock"></output><input id="scrub" type="range" min="0" step="any" aria-label="播放时间">
</nav>
<div id="cards"></div>
<p>空格播放或暂停，方向键逐帧。拖动速度图或点击事件定位。轨迹保留最近 0.25 秒，橙色区间提示复核。</p>
<p>短箭头为掌心朝向在当前视图的投影。朝上分量 +1 表示完全向上，−1 表示向下。</p>
<noscript>请开启 JavaScript 查看回放。</noscript>
</main>
<template id="card"><article>
<h2></h2><div class="row"><small></small><span class="count"></span></div>
<canvas class="rig" aria-label="R15 部件轨迹"></canvas>
<section class="support" hidden>
<div class="row"><b>脚底离地高度 · stud</b><button class="deepest">定位最深帧</button></div>
<canvas class="chart height" aria-label="双脚相对地面高度"></canvas>
<div class="footread"></div><small class="margin"></small>
<p>白线为地面，橙色为超出容差的区域。支撑余量按体积估计，仅供参考。</p>
</section>
<div class="palms"></div>
<div class="legend"></div><canvas class="chart speed" aria-label="四肢末端速度曲线，单位 stud/s"></canvas>
<h3></h3><div class="events"></div>
</article></template>
<script type="application/json" id="data">@data@</script>
<script>
"use strict";
const $=id=>document.getElementById(id);
const {reports,parent:parents}=JSON.parse($('data').textContent);
const limbs={LeftHand:['左手','#62e6ce'],RightHand:['右手','#ffa577'],
             LeftFoot:['左脚','#87adff'],RightFoot:['右脚','#d6a1ff']};
const joints=Object.keys(parents).filter(j=>parents[j]);
const end=r=>(r.frames-1)/r.fps;
const duration=Math.max(...reports.map(end));
const low=[Infinity,Infinity,Infinity], high=low.map(v=>-v);
let maxSpeed=1, time=0, running=false, last=0;
for(const r of reports){
  for(const p of r.poses)for(const j of joints)p[j].forEach((x,k)=>{
    low[k]=Math.min(low[k],x);high[k]=Math.max(high[k],x);
  });
  for(const j in limbs)for(const v of r.speeds[j])maxSpeed=Math.max(maxSpeed,Math.ceil(v));
}
function surface(canvas){
  const w=canvas.clientWidth,h=canvas.clientHeight,d=devicePixelRatio||1;
  const ctx=canvas.getContext('2d');
  if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){
    canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
  }
  ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);ctx.lineCap='round';
  return [ctx,w,h];
}
function line(c,color,width,points){
  c.beginPath();c.strokeStyle=color;c.lineWidth=width;
  for(const [x,y] of points)c.lineTo(x,y);
  c.stroke();
}
function rig(canvas,r,f){
  const [c,w,h]=surface(canvas), axis=Number($('angle').value);
  const scale=Math.min(w/(high[axis]-low[axis]+1.4),h/(high[1]-low[1]+1.4));
  const mid=k=>(low[k]+high[k])/2;
  const point=p=>[w/2-(p[axis]-mid(axis))*scale,h/2-(p[1]-mid(1))*scale];
  const [x0,y0]=point([0,0,0]);
  const interval=Math.max(1,Math.ceil(8/scale)), step=scale*interval;
  for(let x=x0%step;x<w;x+=step)line(c,'#192736',1,[[x,0],[x,h]]);
  for(let y=y0%step;y<h;y+=step)line(c,'#192736',1,[[0,y],[w,y]]);
  if(Number.isFinite(r.ground_y)){
    const ground=y0-r.ground_y*scale;
    line(c,'#416079',1,[[0,ground],[w,ground]]);
  }
  c.fillStyle='#aabed2';c.fillText('每格 '+interval+' stud',10,18);
  if($('trace').checked)for(const j in limbs){
    const trail=r.poses.slice(Math.max(0,f-Math.floor(r.fps/4)),f+1);
    line(c,limbs[j][1]+'aa',2,trail.map(p=>point(p[j])));
  }
  const p=r.poses[f];
  for(const j of joints){
    const parent=parents[j];
    if(parents[parent])line(c,'#90a6ba',Math.max(2,scale*.13),[point(p[parent]),point(p[j])]);
  }
  for(const j of joints){
    c.beginPath();c.fillStyle=limbs[j]?.[1]||'#e4effa';
    c.arc(...point(p[j]),Math.max(3,scale*(j==='Head' ? .31 : limbs[j] ? .14 : .087)),0,2*Math.PI);c.fill();
  }
  if(r.palms)for(const j of ['LeftHand','RightHand']){
    const normal=r.palms[j][f], start=point(p[j]);
    const dx=-normal[axis]*scale*.6, dy=-normal[1]*scale*.6;
    const len=Math.hypot(dx,dy);
    if(len<5)continue;
    const [x,y]=[start[0]+dx,start[1]+dy], [a,b]=[dx/len,dy/len];
    line(c,limbs[j][1],2,[start,[x,y]]);
    line(c,limbs[j][1],2,[[x-5*a+3*b,y-5*b-3*a],[x,y],[x-5*a-3*b,y-5*b+3*a]]);
  }
}
function chart(canvas,r){
  const [c,w,h]=surface(canvas), x=t=>w*t/(duration||1);
  for(const e of r.events)if(e.level==='review'){
    c.fillStyle='#ffad5225';
    c.fillRect(x(e.start/r.fps),0,Math.max(2,x((e.end+1-e.start)/r.fps)),h);
  }
  for(const j in limbs)line(c,limbs[j][1],1.7,
    r.speeds[j].map((v,i)=>[x(i/r.fps),h-5-v*(h-24)/maxSpeed]));
  c.fillStyle='#aabed2';c.fillText('0 – '+maxSpeed+' stud/s',8,14);
  line(c,'#ffffff',2,[[x(time),0],[x(time),h]]);
}
let depth=.08, rise=.12;
for(const {contact:t} of reports)if(t){
  depth=Math.max(depth,t.tolerance*1.2,t.penetration_max*1.1);
  for(const vals of Object.values(t.feet))for(const v of vals)rise=Math.max(rise,v*1.1);
}
function heightChart(canvas,r){
  const [c,w,h]=surface(canvas),t=r.contact;
  const x=s=>w*s/(duration||1), y=v=>h*(rise-v)/(rise+depth);
  c.fillStyle='#e67e3459';c.fillRect(0,y(-t.tolerance),w,h-y(-t.tolerance));
  line(c,'#edf5fc',1,[[0,y(0)],[w,y(0)]]);
  for(const [j,values] of Object.entries(t.feet))
    line(c,limbs[j][1],2,values.map((v,i)=>[x(i/r.fps),y(v)]));
  line(c,'#85edcc',2,[[x(time),0],[x(time),h]]);
}
const panels=reports.map((r,i)=>{
  const card=$('card').content.firstElementChild.cloneNode(true);
  $('cards').append(card);
  const el=s=>card.querySelector(s);
  el('h2').textContent=(reports.length>1?'AB'[i]+'  /  ':'')+r.id;
  el('small').textContent=r.fps+' fps  ·  '+end(r).toFixed(3)+' s';
  const values=Object.keys(limbs).map(j=>{
    const label=document.createElement('span');label.style.color=limbs[j][1];el('.legend').append(label);
    return f=>label.textContent=limbs[j][0]+' '+r.speeds[j][f].toFixed(2);
  });
  const holds=r.palm_holds||[];
  el('h3').textContent='事件定位  ·  '+r.events.filter(e=>e.level==='review').length+' 项需复核';
  if(holds.length){
    const text=document.createElement('p');
    text.textContent=holds.map(h=>limbs[h.joint][0]+' F'+h.start+'–'+h.end+' 朝上 ≥ '+h.min_y+
      '，'+(h.missed?'偏离 '+h.missed+' 帧':'全程达标')).join('  /  ');
    el('h3').after(text);
  }
  const buttons=r.events.map(e=>{
    const b=document.createElement('button'),head=document.createElement('b');
    b.className=e.level==='review'?'review':'info';
    head.textContent=(b.className==='review'?'复核':'参考')+' · F'+e.frame+' ['+e.start+'–'+e.end+'] · '+
      (limbs[e.joint]?.[0]||e.joint)+' · '+e.value+' '+e.unit;
    b.append(head,e.note);b.onclick=()=>{
      seek(e.frame/r.fps);
      // 长事件列表下方的按钮会把骨架推到视口外。定位后让两手和头重新可见。
      const box=el('.rig').getBoundingClientRect(), bar=document.querySelector('nav').offsetHeight;
      if(box.top<bar || box.bottom>innerHeight)window.scrollBy(0,box.top-bar-58);
    };
    el('.events').append(b);return b;
  });
  const graph=el('.speed');
  if(r.contact){
    const t=r.contact;
    el('.support').hidden=false;
    el('.deepest').textContent=t.penetrating_frames+' 帧超限 · 最深 '+t.penetration_max.toFixed(3)+' ↗';
    el('.deepest').onclick=()=>seek(t.worst_frame/r.fps);
    el('.height').onclick=e=>seek((e.clientX-e.currentTarget.getBoundingClientRect().left)/e.currentTarget.clientWidth*duration);
  }
  const jump=e=>seek((e.clientX-graph.getBoundingClientRect().left)/graph.clientWidth*duration);
  graph.onpointerdown=e=>{graph.setPointerCapture(e.pointerId);jump(e)};
  graph.onpointermove=e=>{if(graph.hasPointerCapture(e.pointerId))jump(e)};
  return ()=>{
    const f=Math.min(r.frames-1,Math.floor(time*r.fps+1e-7));
    el('.count').textContent='F'+f+' / '+(r.frames-1)+(time>end(r)?' · 已结束':'');
    if(r.palms)el('.palms').textContent='掌心朝上分量  ·  '+['LeftHand','RightHand'].map(
      j=>limbs[j][0]+' '+r.palms[j][f][1].toFixed(2)).join('  /  ');
    if(r.contact){
      const t=r.contact, m=t.margin[f];
      heightChart(el('.height'),r);
      el('.footread').textContent=['LeftFoot','RightFoot'].map(j=>limbs[j][0]+' '+t.feet[j][f].toFixed(3)).join('  /  ');
      el('.margin').textContent='支撑余量  '+(m===null?'双脚离地':m.toFixed(3)+' stud');
    }
    rig(el('.rig'),r,f);chart(graph,r);values.forEach(update=>update(f));
    buttons.forEach((b,k)=>{
      const e=r.events[k];b.setAttribute('aria-current',String(time<=end(r)&&f>=e.start&&f<=e.end));
    });
  };
});
function draw(){
  $('clock').textContent=time.toFixed(3)+' / '+duration.toFixed(3)+' s';
  $('scrub').value=time;panels.forEach(update=>update());
}
let timer;
function seek(t){
  running=false;cancelAnimationFrame(timer);$('play').textContent='播放';
  time=Math.min(duration,Math.max(0,t));draw();
}
function tick(now){
  time+=Math.max(0,now-last)*Number($('rate').value)/1000;last=now;
  if(time>=duration){
    if(!$('loop').checked)return seek(duration);
    time%=duration;
  }
  draw();timer=requestAnimationFrame(tick);
}
function toggle(){
  if(running||!duration)return seek(time);
  if(time>=duration)time=0;
  running=true;$('play').textContent='暂停';last=performance.now();timer=requestAnimationFrame(tick);
}
// 采用两个采样时间集合的并集。逐帧时不跳过高帧率一侧的样本。
function step(dir){
  const targets=reports.map(r=>{
    const i=Math.floor(time*r.fps*dir+1e-7)+1;
    return Math.min(r.frames-1,i*dir)/r.fps;
  });
  seek(dir>0?Math.min(duration,...targets.filter(t=>t>time)):Math.max(0,...targets));
}
$('scrub').max=duration;$('scrub').oninput=e=>seek(Number(e.target.value));
$('play').disabled=!duration;$('play').onclick=toggle;
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);
$('angle').onchange=$('trace').onchange=window.onresize=draw;
document.addEventListener('keydown',e=>{
  if(e.target.matches('input,select,button')||e.ctrlKey||e.metaKey||e.altKey)return;
  if(e.key===' ')toggle();
  else if(e.key==='ArrowLeft'||e.key==='ArrowRight')step(e.key==='ArrowLeft'?-1:1);
  else return;
  e.preventDefault();
});
if(reports[0].contact)time=reports[0].contact.worst_frame/reports[0].fps;
draw();
</script></html>"""
