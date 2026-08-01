#!/usr/bin/env python3
"""Render an interactive 3D character-relationship constellation (HTML).

Inspired by in-game hero-relationship viewers (game character-relationship UIs): the selected
character sits at the centre of a rotatable 3D sphere; directly-connected
characters orbit on an inner shell; clicking a connected character opens a
panel with *the relationship(s) and the story that happened between them*;
clicking again (or the panel button) re-centres the view on that character.

This is a deterministic, offline generator: it reads a relationship-graph
JSON (the schema produced by ``build_relationship_graph.py``, extended with an
optional ``summary`` field per edge) and emits a single self-contained HTML
file. No CDN, no network, no third-party JS — everything (a small Canvas 3D
engine) is inlined, so the file opens offline in any modern browser.

The relationship triples + per-edge ``summary`` prose are the *creative*
layer: the agent (or the author) supplies them. This script only renders.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
<title>关系星图 · Relationship Constellation</title>
<style>
  :root{
    --bg0:#070a12; --bg1:#0e1424; --panel:#10182b; --panel2:#16203a;
    --ink:#e8eefc; --ink-dim:#9aa7b5; --gold:#ffd76a; --line:rgba(255,255,255,.08);
  }
  *{box-sizing:border-box;}
  html,body{margin:0;height:100%;overflow:hidden;font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;}
  body{background:radial-gradient(120% 120% at 50% 18%,var(--bg1),var(--bg0) 70%);color:var(--ink);}
  #scene{position:fixed;inset:0;width:100%;height:100%;display:block;cursor:grab;}
  #scene:active{cursor:grabbing;}
  .hud{position:fixed;pointer-events:none;z-index:5;}
  #title{top:18px;left:22px;}
  #title h1{margin:0;font-size:17px;letter-spacing:2px;font-weight:600;color:var(--ink);}
  #title .sub{margin-top:4px;font-size:12px;color:var(--ink-dim);letter-spacing:1px;}
  #title .center{color:var(--gold);font-weight:600;}
  #hint{bottom:16px;left:50%;transform:translateX(-50%);font-size:12px;color:var(--ink-dim);
        background:rgba(8,12,22,.55);padding:7px 14px;border-radius:20px;border:1px solid var(--line);
        white-space:nowrap;}
  #legend{bottom:16px;left:22px;font-size:11.5px;color:var(--ink-dim);line-height:1.9;
          background:rgba(8,12,22,.5);padding:10px 12px;border-radius:10px;border:1px solid var(--line);}
  #legend b{color:var(--ink);font-weight:600;display:block;margin-bottom:3px;letter-spacing:1px;}
  .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;vertical-align:middle;}
  #panel{position:fixed;top:0;right:0;height:100%;width:340px;max-width:86vw;z-index:10;
         background:linear-gradient(180deg,var(--panel),var(--panel2));border-left:1px solid var(--line);
         box-shadow:-18px 0 40px rgba(0,0,0,.45);transform:translateX(110%);transition:transform .35s cubic-bezier(.2,.8,.2,1);
         padding:22px 20px;overflow-y:auto;}
  #panel.open{transform:translateX(0);}
  #panel .close{position:absolute;top:14px;right:14px;width:28px;height:28px;border-radius:8px;border:1px solid var(--line);
               background:transparent;color:var(--ink-dim);font-size:16px;cursor:pointer;}
  #panel .close:hover{color:var(--ink);}
  #panel h2{margin:2px 0 2px;font-size:19px;letter-spacing:1px;}
  #panel .pair{font-size:13px;color:var(--ink-dim);margin-bottom:14px;}
  #panel h2 .a{color:var(--gold);}
  #panel h2 .b{color:#ff8db0;}
  .rel{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:10px;
       padding:10px 12px;margin-bottom:10px;}
  .rel .tag{display:inline-block;font-size:11px;padding:2px 8px;border-radius:6px;margin-bottom:6px;color:#0b0f1a;font-weight:600;}
  .rel .arrow{font-size:12px;color:var(--ink-dim);line-height:1.6;}
  .rel .arrow b{color:var(--ink);}
  .summary{font-size:13px;line-height:1.85;color:#d6deec;background:rgba(255,255,255,.03);
           border-left:3px solid var(--gold);padding:10px 12px;border-radius:0 8px 8px 0;margin-top:4px;}
  .btn{margin-top:16px;width:100%;padding:11px;border-radius:10px;border:none;cursor:pointer;
       background:linear-gradient(90deg,#ffd76a,#ff9d6a);color:#1a1206;font-weight:700;font-size:14px;letter-spacing:1px;}
  .btn:hover{filter:brightness(1.06);}
  .meta{font-size:12px;color:var(--ink-dim);line-height:1.8;margin-top:6px;}
  .meta .row{display:flex;justify-content:space-between;gap:10px;border-bottom:1px dashed var(--line);padding:6px 0;}
  .meta .row span:last-child{color:var(--ink);}
</style>
</head>
<body>
<canvas id="scene"></canvas>
<div id="title" class="hud">
  <h1>关系星图</h1>
  <div class="sub">当前视角中心：<span class="center" id="centerName">—</span></div>
</div>
<div id="legend" class="hud"><b>关系图例</b><span id="legendBody"></span></div>
<div id="hint" class="hud">拖拽旋转 · 滚轮缩放 · 点击相连角色查看关系 · 再次点击切换视角中心</div>
<div id="panel">
  <button class="close" onclick="closePanel()">×</button>
  <div id="panelBody"></div>
</div>

<script>
const GRAPH = __GRAPH_DATA__;

const TYPE_COLOR = {
  "恋人":"#ff5d8f","仇敌":"#ff4d4d","亲属":"#4d9bff","上下级":"#ffa64d",
  "师徒":"#4dffa6","认识":"#9aa7b5","朋友":"#4dd2ff","未明":"#c08bff"
};
const DEFAULT_COLOR = "#9aa7b5";

const links = {};
GRAPH.nodes.forEach(function(n){ links[n] = []; });
GRAPH.edges.forEach(function(e){
  links[e.source].push(e);
  if(e.target !== e.source) links[e.target].push(e);
});

const cv = document.getElementById('scene');
const ctx = cv.getContext('2d');
const dpr = window.devicePixelRatio || 1;
let W=0,H=0,cx=0,cy=0,scaleBase=0;
let stars = [];

function resize(){
  W = cv.width = Math.floor(cv.clientWidth * dpr);
  H = cv.height = Math.floor(cv.clientHeight * dpr);
  cx = W/2; cy = H/2;
  scaleBase = Math.min(W,H) / 16;
  if(stars.length===0){
    for(let i=0;i<150;i++){ stars.push({x:Math.random(),y:Math.random(),r:Math.random()*1.4+0.3,p:Math.random()*6.28}); }
  }
}
window.addEventListener('resize', resize);

let center = GRAPH.nodes[0];
let selected = null;
let rotX = -0.28, rotY = 0.6;
let autoRot = true;
let camDist = 6.2;
let dragging=false, lastX=0, lastY=0, moved=0;

const rt = {}; const rc = {};
GRAPH.nodes.forEach(function(n){ rt[n]={x:0,y:0,z:0}; rc[n]={x:0,y:0,z:0}; });

function clamp(v,a,b){ return v<a?a:(v>b?b:v); }

function fibSphere(i,n,r){
  const phi = Math.acos(1 - 2*(i+0.5)/n);
  const theta = Math.PI * (1 + Math.sqrt(5)) * i;
  return { x: r*Math.sin(phi)*Math.cos(theta), y: r*Math.cos(phi), z: r*Math.sin(phi)*Math.sin(theta) };
}

function layout(){
  const neighbors = links[center].map(function(e){ return e.source===center? e.target : e.source; })
                                  .filter(function(n){ return n!==center; });
  const seen = {}; const uniq = [];
  neighbors.forEach(function(n){ if(!seen[n]){ seen[n]=1; uniq.push(n); } });
  const others = GRAPH.nodes.filter(function(n){ return n!==center && !seen[n]; });
  rt[center] = {x:0,y:0,z:0};
  uniq.forEach(function(n,i){ rt[n] = fibSphere(i, uniq.length, 2.25); });
  others.forEach(function(n,i){ rt[n] = fibSphere(i, others.length, 3.7); });
}

function project(p){
  const cosY=Math.cos(rotY), sinY=Math.sin(rotY);
  let x = p.x*cosY + p.z*sinY;
  let z = -p.x*sinY + p.z*cosY;
  let y = p.y;
  const cosX=Math.cos(rotX), sinX=Math.sin(rotX);
  let y2 = y*cosX - z*sinX;
  let z2 = y*sinX + z*cosX;
  const f = camDist/(camDist - z2);
  return { sx: cx + x*scaleBase*f, sy: cy - y2*scaleBase*f, f:f, z:z2 };
}

function neighborsOf(c){
  const m = {};
  links[c].forEach(function(e){
    const o = e.source===c? e.target : e.source;
    if(o===c) return;
    (m[o] = m[o]||[]).push(e);
  });
  return m;
}

let nbMap = {};

function draw(){
  ctx.clearRect(0,0,W,H);
  // stars
  for(let i=0;i<stars.length;i++){
    const s=stars[i];
    const tw = 0.5 + 0.5*Math.sin(performance.now()*0.001 + s.p);
    ctx.globalAlpha = 0.25 + 0.45*tw;
    ctx.fillStyle = "#aebfe0";
    ctx.beginPath();
    ctx.arc(s.x*W, s.y*H, s.r*dpr, 0, 6.2832);
    ctx.fill();
  }
  ctx.globalAlpha = 1;

  nbMap = neighborsOf(center);

  // edges center -> neighbors
  Object.keys(nbMap).forEach(function(other){
    const edges = nbMap[other];
    const col = TYPE_COLOR[edges[0].type] || DEFAULT_COLOR;
    const p1 = project(rc[center]); const p2 = project(rc[other]);
    ctx.globalAlpha = 0.55;
    ctx.strokeStyle = col; ctx.lineWidth = 2.2*dpr;
    ctx.beginPath(); ctx.moveTo(p1.sx,p1.sy); ctx.lineTo(p2.sx,p2.sy); ctx.stroke();
    // label
    const label = edges.map(function(x){ return x.role || x.type; }).join("·");
    const mx=(p1.sx+p2.sx)/2, my=(p1.sy+p2.sy)/2;
    ctx.globalAlpha = 0.92;
    ctx.font = (12*dpr)+"px 'PingFang SC','Microsoft YaHei',sans-serif";
    ctx.textAlign="center"; ctx.textBaseline="middle";
    const w = ctx.measureText(label).width + 12*dpr;
    ctx.fillStyle="rgba(8,12,22,.78)";
    ctx.fillRect(mx-w/2, my-9*dpr, w, 18*dpr);
    ctx.fillStyle = col;
    ctx.fillText(label, mx, my);
  });
  ctx.globalAlpha = 1;

  // nodes (depth sorted)
  const order = GRAPH.nodes.slice().sort(function(a,b){ return project(rc[a]).z - project(rc[b]).z; });
  order.forEach(function(n){
    const pr = project(rc[n]);
    const isCenter = (n===center);
    const isNb = (nbMap[n]!==undefined);
    const isSel = (n===selected);
    const baseR = isCenter? 34 : (isNb? 25 : 15);
    const r = baseR * pr.f;
    let color = isCenter? "#ffd76a" : (isNb? (TYPE_COLOR[nbMap[n][0].type]||DEFAULT_COLOR) : "#6b7686");
    const alpha = (isNb||isCenter)? 1 : 0.5;
    // glow
    const g = ctx.createRadialGradient(pr.sx,pr.sy, r*0.2, pr.sx,pr.sy, r*2.1);
    g.addColorStop(0, color); g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.globalAlpha = (isNb||isCenter)? 0.28 : 0.14;
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r*2.1, 0, 6.2832); ctx.fill();
    // body
    ctx.globalAlpha = alpha;
    ctx.fillStyle = "#0c1322";
    ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r, 0, 6.2832); ctx.fill();
    ctx.lineWidth = (isCenter?3:2)*dpr;
    ctx.strokeStyle = color; ctx.stroke();
    if(isSel){
      ctx.globalAlpha = 1; ctx.lineWidth = 2*dpr; ctx.strokeStyle="#fff";
      ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r+6*dpr, 0, 6.2832); ctx.stroke();
    }
    // name
    ctx.globalAlpha = (isNb||isCenter)? 1 : 0.7;
    ctx.fillStyle = (isCenter||isNb)? "#ffffff" : "#c4cdda";
    ctx.font = ((isCenter?15:13)*dpr)+"px 'PingFang SC','Microsoft YaHei',sans-serif";
    ctx.textAlign="center"; ctx.textBaseline="middle";
    ctx.fillText(n, pr.sx, pr.sy + r + 13*dpr);
  });
  ctx.globalAlpha = 1;
}

function loop(){
  if(autoRot) rotY += 0.0026;
  GRAPH.nodes.forEach(function(n){
    rc[n].x += (rt[n].x - rc[n].x)*0.14;
    rc[n].y += (rt[n].y - rc[n].y)*0.14;
    rc[n].z += (rt[n].z - rc[n].z)*0.14;
  });
  draw();
  requestAnimationFrame(loop);
}

function handleClick(e){
  const rect = cv.getBoundingClientRect();
  const mx = (e.clientX-rect.left)*dpr;
  const my = (e.clientY-rect.top)*dpr;
  let best=null, bestD=1e9;
  GRAPH.nodes.forEach(function(n){
    const pr = project(rc[n]);
    const baseR = (n===center?34:(nbMap[n]!==undefined?25:15))*pr.f;
    const d = Math.hypot(mx-pr.sx, my-pr.sy);
    if(d <= baseR+8*dpr && d<bestD){ bestD=d; best=n; }
  });
  if(!best) return;
  if(best===center){ openCenterInfo(); return; }
  const isNb = (nbMap[best]!==undefined);
  if(isNb){
    if(selected===best){ recenter(best); }
    else { selected=best; openPairPanel(center,best); }
  } else {
    recenter(best);
  }
}

function recenter(n){
  center = n; selected = null;
  layout(); updateCenterName(); closePanel();
}

function updateCenterName(){ document.getElementById('centerName').textContent = center; }

function closePanel(){ document.getElementById('panel').classList.remove('open'); }

function relTagHtml(type){
  const c = TYPE_COLOR[type] || DEFAULT_COLOR;
  return '<span class="tag" style="background:'+c+'">'+type+'</span>';
}

function openPairPanel(a,b){
  const edges = links[a].filter(function(e){
    return (e.source===a&&e.target===b)||(e.source===b&&e.target===a);
  });
  let html = '<h2><span class="a">'+a+'</span> <span style="color:#9aa7b5">与</span> <span class="b">'+b+'</span></h2>';
  html += '<div class="pair">点击连线角色即可查看二人关系与故事。再次点击该角色可切换视角中心。</div>';
  edges.forEach(function(e){
    const fromA = (e.source===a);
    const subj = fromA? a : b;
    const obj  = fromA? b : a;
    const arrow = e.directed? (fromA? "→" : "←") : "—";
    const rel = e.role || e.type;
    html += '<div class="rel">'+relTagHtml(e.type);
    html += '<div class="arrow"><b>'+subj+'</b> '+arrow+' '+rel+' '+arrow+' <b>'+obj+'</b></div>';
    if(e.summary){ html += '<div class="summary">'+e.summary+'</div>'; }
    html += '</div>';
  });
  // fallback summary if none
  const anySummary = edges.some(function(e){ return e.summary; });
  if(!anySummary){
    html += '<div class="summary" style="border-left-color:#9aa7b5">（暂未填写二人之间的故事概要。可在关系网 JSON 对应边的 <code>summary</code> 字段补充。）</div>';
  }
  html += '<button class="btn" onclick="recenterTo(\''+b+'\')">▶ 以 '+b+' 为中心查看</button>';
  document.getElementById('panelBody').innerHTML = html;
  document.getElementById('panel').classList.add('open');
}

function openCenterInfo(){
  const m = neighborsOf(center);
  let html = '<h2><span class="a">'+center+'</span></h2>';
  html += '<div class="pair">该角色处于关系网中心，点击下方任一相连角色查看关系详情。</div>';
  html += '<div class="meta">';
  Object.keys(m).forEach(function(other){
    const rels = m[other].map(function(x){ return x.role||x.type; }).join("、");
    html += '<div class="row"><span>'+other+'</span><span>'+rels+'</span></div>';
  });
  html += '</div>';
  document.getElementById('panelBody').innerHTML = html;
  document.getElementById('panel').classList.add('open');
}

window.recenterTo = function(n){ recenter(n); };

// legend
(function(){
  const order = ["恋人","仇敌","亲属","上下级","师徒","认识","朋友","未明"];
  let h="";
  order.forEach(function(t){
    if(TYPE_COLOR[t]) h += '<div><span class="dot" style="background:'+TYPE_COLOR[t]+'"></span>'+t+'</div>';
  });
  document.getElementById('legendBody').innerHTML = h;
})();

// interaction
cv.addEventListener('mousedown', function(e){ dragging=true; lastX=e.clientX; lastY=e.clientY; moved=0; autoRot=false; });
window.addEventListener('mouseup', function(){ dragging=false; });
window.addEventListener('mousemove', function(e){
  if(dragging){
    const dx=e.clientX-lastX, dy=e.clientY-lastY;
    moved += Math.abs(dx)+Math.abs(dy);
    rotY += dx*0.006; rotX = clamp(rotX + dy*0.006, -1.25, 1.25);
    lastX=e.clientX; lastY=e.clientY;
  }
});
cv.addEventListener('click', function(e){ if(moved<6) handleClick(e); });
cv.addEventListener('wheel', function(e){ camDist = clamp(camDist + e.deltaY*0.003, 3.6, 12); e.preventDefault(); }, {passive:false});
// touch
let tStart=null;
cv.addEventListener('touchstart', function(e){ const t=e.touches[0]; dragging=true; lastX=t.clientX; lastY=t.clientY; moved=0; autoRot=false; tStart={x:t.clientX,y:t.clientY}; }, {passive:true});
cv.addEventListener('touchmove', function(e){ const t=e.touches[0]; if(dragging){ const dx=t.clientX-lastX, dy=t.clientY-lastY; moved+=Math.abs(dx)+Math.abs(dy); rotY+=dx*0.006; rotX=clamp(rotX+dy*0.006,-1.25,1.25); lastX=t.clientX; lastY=t.clientY; } }, {passive:true});
cv.addEventListener('touchend', function(e){ dragging=false; if(tStart && moved<8){ handleClick({clientX:tStart.x,clientY:tStart.y}); } });

resize();
layout();
updateCenterName();
loop();
</script>
</body>
</html>
"""


def _sanitize(json_text: str) -> str:
    # Prevent the JSON from breaking out of the <script> context.
    return json_text.replace("</", "<\\/")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Render a 3D character-relationship constellation (HTML).")
    p.add_argument("--input", required=True, help="Relationship-graph JSON (from build_relationship_graph.py or enriched)")
    p.add_argument("--out", default="relationship_constellation.html", help="Output HTML path")
    p.add_argument("--title", default=None, help="Optional page title override")
    args = p.parse_args(argv)

    raw = Path(args.input).read_text(encoding="utf-8")
    data = json.loads(raw)  # validate JSON up front

    # Minimal structural checks (keep generator forgiving but loud on bad input)
    if "nodes" not in data or "edges" not in data:
        print("错误：输入 JSON 必须包含 'nodes' 与 'edges' 字段。", file=sys.stderr)
        return 2
    for e in data["edges"]:
        for k in ("source", "target", "type"):
            if k not in e:
                print(f"错误：边缺少字段 '{k}'：{e}", file=sys.stderr)
                return 2

    graph_json = json.dumps(data, ensure_ascii=False, indent=2)
    html = TEMPLATE.replace("__GRAPH_DATA__", _sanitize(graph_json))
    if args.title:
        html = html.replace("<title>关系星图 · Relationship Constellation</title>",
                            f"<title>{args.title}</title>")

    out = Path(args.out)
    out.write_text(html, encoding="utf-8")
    print(f"== 3D 关系星图 ==")
    print(f"  角色数={len(data['nodes'])}，关系边数={len(data['edges'])}")
    print(f"  已写出：{out}")
    print("  用浏览器打开即可：拖拽旋转、点击相连角色看关系、再次点击切换中心。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
