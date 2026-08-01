#!/usr/bin/env python3
"""Render a combined 3D relationship constellation + per-character profile codex (HTML).

Builds on the in-game hero-viewer idea but adds the part original / OC writers
actually need: drop a story in, and every character gets a *profile* — identity,
factions, likes / dislikes / traits, a relationship web, and an **experience
timeline** — so that on the next writing session the author sees at a glance
"who likes what, what they did, what happened when", killing 吃书 (canon drift).

v1.1 additions:
  * **confidence badges** — each section shows a high/medium/low confidence flag
    derived from the extractor; low-confidence fields are dimmed so the author
    knows what to review first;
  * **continuity conflicts** — pass a conflicts JSON (from ``diff_codex.py``) and
    a red "续写冲突" block appears at the top of any affected character's panel;
  * **editable codex** — identity / affiliations / likes / dislikes / traits are
    inline-editable; an "导出修正覆盖层" button downloads a ``user_overrides.json``
    that can be fed back via ``build_character_profiles.py --overrides`` so manual
    corrections persist and are never overwritten by re-runs.

Unified interaction model (reuses the constellation engine from
``render_relationship_3d.py``):
  * the selected character sits at the centre of a rotatable 3D sphere;
  * directly-connected characters orbit on an inner shell;
  * click a connected character -> a side panel opens with THAT character's
    full档案, plus a "与中心角色的关系" section (relationship type + the story
    that happened between them) at the top;
  * click the centre character -> its own档案;
  * "▶ 以 TA 为中心" recenters the constellation on any character.

Self-contained: no CDN, no network, no third-party JS — a small Canvas 3D
engine and the profile/timeline renderer are inlined. Opens offline.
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
<title>角色档案库 · Character Codex</title>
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
  #panel{position:fixed;top:0;right:0;height:100%;width:400px;max-width:92vw;z-index:10;
         background:linear-gradient(180deg,var(--panel),var(--panel2));border-left:1px solid var(--line);
         box-shadow:-18px 0 40px rgba(0,0,0,.45);transform:translateX(110%);transition:transform .35s cubic-bezier(.2,.8,.2,1);
         padding:22px 20px;overflow-y:auto;}
  #panel.open{transform:translateX(0);}
  #panel .close{position:absolute;top:14px;right:14px;width:28px;height:28px;border-radius:8px;border:1px solid var(--line);
               background:transparent;color:var(--ink-dim);font-size:16px;cursor:pointer;}
  #panel .close:hover{color:var(--ink);}
  #panel h2{margin:2px 0 2px;font-size:20px;letter-spacing:1px;}
  #panel h2 .a{color:var(--gold);}
  #panel .pairsub{font-size:12.5px;color:var(--ink-dim);margin-bottom:12px;}
  .sec{margin-top:16px;}
  .sec .lbl{font-size:12px;letter-spacing:2px;color:var(--gold);font-weight:600;margin-bottom:8px;
            border-left:3px solid var(--gold);padding-left:8px;display:flex;align-items:center;gap:8px;}
  .cflag{font-size:10.5px;font-weight:600;letter-spacing:0;padding:1px 7px;border-radius:6px;
         background:rgba(255,255,255,.06);border:1px solid var(--line);}
  .rel{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:10px;
       padding:10px 12px;margin-bottom:9px;}
  .rel .tag{display:inline-block;font-size:11px;padding:2px 8px;border-radius:6px;margin-bottom:6px;color:#0b0f1a;font-weight:600;}
  .rel .arrow{font-size:12.5px;color:var(--ink-dim);line-height:1.6;}
  .rel .arrow b{color:var(--ink);}
  .summary{font-size:13px;line-height:1.8;color:#d6deec;background:rgba(255,255,255,.03);
           border-left:3px solid var(--gold);padding:9px 12px;border-radius:0 8px 8px 0;margin-top:5px;}
  .chips{display:flex;flex-wrap:wrap;gap:7px;}
  .chip{font-size:12px;padding:4px 10px;border-radius:14px;background:rgba(255,255,255,.05);
        border:1px solid var(--line);color:#d6deec;}
  .chip.neg{color:#ffb4b4;border-color:rgba(255,120,120,.3);}
  .chip.pos{color:#a8f0c8;border-color:rgba(120,255,180,.25);}
  .identity{font-size:13.5px;line-height:1.85;color:#d6deec;background:rgba(255,255,255,.03);
            border-radius:8px;padding:10px 12px;}
  .ed{font-size:13px;line-height:1.8;color:#d6deec;background:rgba(255,255,255,.04);
      border:1px dashed rgba(255,215,106,.4);border-radius:8px;padding:8px 10px;margin-top:2px;outline:none;}
  .ed:focus{border-color:var(--gold);background:rgba(255,215,106,.06);}
  .edhint{font-size:11px;color:var(--ink-dim);margin-top:4px;}
  /* timeline */
  .tl{position:relative;padding-left:16px;margin-top:4px;}
  .tl:before{content:"";position:absolute;left:4px;top:2px;bottom:2px;width:2px;background:linear-gradient(var(--gold),rgba(255,215,106,.15));}
  .tl .ev{position:relative;margin-bottom:13px;}
  .tl .ev:before{content:"";position:absolute;left:-15px;top:4px;width:9px;height:9px;border-radius:50%;background:var(--gold);box-shadow:0 0 0 3px rgba(255,215,106,.15);}
  .tl .ev.low:before{background:#6b7686;box-shadow:0 0 0 3px rgba(107,118,134,.15);}
  .tl .ev.inferred:before{background:transparent;border:2px dashed #6b7686;box-shadow:none;}
  .tl .ph{display:inline-block;font-size:10.5px;padding:1px 7px;border-radius:5px;margin-bottom:3px;color:#0b0f1a;font-weight:700;background:#9aa7b5;}
  .tl .tx{font-size:13px;line-height:1.7;color:#d6deec;}
  .tl .an{font-size:11px;color:var(--ink-dim);margin-right:6px;}
  .tl .cf{font-size:10px;margin-left:6px;color:var(--ink-dim);}
  .btn{margin-top:14px;width:100%;padding:11px;border-radius:10px;border:none;cursor:pointer;
       background:linear-gradient(90deg,#ffd76a,#ff9d6a);color:#1a1206;font-weight:700;font-size:14px;letter-spacing:1px;}
  .btn:hover{filter:brightness(1.06);}
  .btn.ghost{background:transparent;border:1px solid var(--line);color:var(--ink-dim);font-weight:600;}
  .meta{font-size:12px;color:var(--ink-dim);line-height:1.8;margin-top:6px;}
  .none{font-size:12.5px;color:var(--ink-dim);font-style:italic;}
  .conflict-box{background:rgba(255,93,108,.08);border:1px solid rgba(255,93,108,.4);border-radius:10px;
                padding:10px 12px;margin-bottom:12px;}
  .conflict-box .ch{font-size:12px;font-weight:700;color:#ff8d97;letter-spacing:1px;margin-bottom:6px;}
  .conflict-box .ci{font-size:12.5px;line-height:1.6;color:#ffc2c8;margin-bottom:5px;}
  .conflict-box .ci.review{color:#ffd29a;}
</style>
</head>
<body>
<canvas id="scene"></canvas>
<div id="title" class="hud">
  <h1>角色档案库</h1>
  <div class="sub">当前视角中心：<span class="center" id="centerName">—</span></div>
</div>
<div id="legend" class="hud"><b>关系图例</b><span id="legendBody"></span></div>
<div id="hint" class="hud">拖拽旋转 · 滚轮缩放 · 点击角色查看专属档案（含经历时间轴）· 面板内可切换视角中心</div>
<div id="panel">
  <button class="close" onclick="closePanel()">×</button>
  <div id="panelBody"></div>
</div>

<script>
const GRAPH = __GRAPH_DATA__;
const PROFILES = __PROFILE_DATA__;
const CONFLICTS = __CONFLICTS_DATA__;
const TYPE_COLOR = {
  "恋人":"#ff5d8f","仇敌":"#ff4d4d","亲属":"#4d9bff","上下级":"#ffa64d",
  "师徒":"#4dffa6","认识":"#9aa7b5","朋友":"#4dd2ff","同框":"#c08bff","未明":"#c08bff"
};
const PHASE_COLOR = {
  "前史":"#7d8aa5","成长期":"#4dd2ff","事业":"#ffa64d","重逢":"#ff5d8f","未定":"#9aa7b5"
};
const PHASE_ORDER = {"前史":0,"成长期":1,"事业":2,"重逢":3,"未定":9};
const DEFAULT_COLOR = "#9aa7b5";
const CONF = {
  high:{t:"✓ 高置信",c:"#6ee7a8"},
  medium:{t:"≈ 中置信",c:"#ffd76a"},
  low:{t:"⚠ 低置信",c:"#ffb454"},
  none:{t:"",c:"#9aa7b5"}
};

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
  Object.keys(nbMap).forEach(function(other){
    const edges = nbMap[other];
    const col = TYPE_COLOR[edges[0].type] || DEFAULT_COLOR;
    const p1 = project(rc[center]); const p2 = project(rc[other]);
    ctx.globalAlpha = 0.55;
    ctx.strokeStyle = col; ctx.lineWidth = 2.2*dpr;
    ctx.beginPath(); ctx.moveTo(p1.sx,p1.sy); ctx.lineTo(p2.sx,p2.sy); ctx.stroke();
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
    const g = ctx.createRadialGradient(pr.sx,pr.sy, r*0.2, pr.sx,pr.sy, r*2.1);
    g.addColorStop(0, color); g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.globalAlpha = (isNb||isCenter)? 0.28 : 0.14;
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r*2.1, 0, 6.2832); ctx.fill();
    ctx.globalAlpha = alpha;
    ctx.fillStyle = "#0c1322";
    ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r, 0, 6.2832); ctx.fill();
    ctx.lineWidth = (isCenter?3:2)*dpr;
    ctx.strokeStyle = color; ctx.stroke();
    if(isSel){
      ctx.globalAlpha = 1; ctx.lineWidth = 2*dpr; ctx.strokeStyle="#fff";
      ctx.beginPath(); ctx.arc(pr.sx,pr.sy, r+6*dpr, 0, 6.2832); ctx.stroke();
    }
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
  if(best===center){ openProfile(center, null); return; }
  if(nbMap[best]!==undefined){
    selected=best; openProfile(best, center);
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

function edgesBetween(a,b){
  return links[a].filter(function(e){
    return (e.source===a&&e.target===b)||(e.source===b&&e.target===a);
  });
}
function relTagHtml(type){
  const c = TYPE_COLOR[type] || DEFAULT_COLOR;
  return '<span class="tag" style="background:'+c+'">'+type+'</span>';
}
function confBadge(level){
  const m = CONF[level] || CONF.none;
  if(!m.t) return '';
  return '<span class="cflag" style="color:'+m.c+'">'+m.t+'</span>';
}
function conflictsFor(name){
  return (CONFLICTS||[]).filter(function(c){ return c.character===name; });
}

function openProfile(name, pairWith){
  const prof = PROFILES && PROFILES.characters ? PROFILES.characters[name] : null;
  const conf = (prof && prof.confidence) || {};
  let html = '<h2><span class="a">'+name+'</span></h2>';
  if(pairWith){
    html += '<div class="pairsub">下方先展示「与 <b style="color:#fff">'+pairWith+
            '</b> 的关系」，再展示 '+name+' 的完整档案。</div>';
  } else {
    html += '<div class="pairsub">'+name+' 的完整角色档案（防吃书设定库）。低置信字段已标黄，可点开编辑后导出覆盖层。</div>';
  }

  // ---- continuity conflicts ----
  const cf = conflictsFor(name);
  if(cf.length){
    html += '<div class="conflict-box"><div class="ch">⚠ 续写冲突（与设定库不符）</div>';
    cf.forEach(function(c){
      const cls = c.severity==='conflict' ? '' : 'review';
      const tag = c.severity==='conflict' ? '硬冲突' : '需复核';
      html += '<div class="ci '+cls+'">['+tag+'] '+c.field+'：'+c.detail+'</div>';
    });
    html += '</div>';
  }

  // ---- pair relationship + story ----
  if(pairWith){
    const edges = edgesBetween(name, pairWith);
    if(edges.length){
      html += '<div class="sec"><div class="lbl">与 '+pairWith+' 的关系</div>';
      edges.forEach(function(e){
        const fromA = (e.source===name);
        const subj = fromA? name : pairWith;
        const obj  = fromA? pairWith : name;
        const arrow = e.directed? (fromA? "→" : "←") : "—";
        const rel = e.role || e.type;
        html += '<div class="rel">'+relTagHtml(e.type);
        html += '<div class="arrow"><b>'+subj+'</b> '+arrow+' '+rel+' '+arrow+' <b>'+obj+'</b></div>';
        if(e.summary){ html += '<div class="summary">'+e.summary+'</div>'; }
        html += '</div>';
      });
      html += '</div>';
    } else {
      html += '<div class="sec"><div class="lbl">与 '+pairWith+' 的关系</div>'+
              '<div class="none">关系网中未登记二人关系。</div></div>';
    }
  }

  // ---- identity (editable) ----
  if(prof && prof.identity){
    html += '<div class="sec"><div class="lbl">身份 / 简介 '+confBadge(conf.identity)+'</div>'+
            '<div class="ed" data-char="'+name+'" data-f="identity">'+prof.identity+'</div></div>';
  }

  // ---- factions (editable) ----
  if(prof && prof.affiliations && prof.affiliations.length){
    html += '<div class="sec"><div class="lbl">阵营 / 归属 '+confBadge(conf.affiliations)+'</div>'+
            '<div class="ed" data-char="'+name+'" data-f="affiliations">'+prof.affiliations.join('、')+'</div>'+
            '<div class="edhint">多个阵营用「、」分隔，可修改后导出覆盖层。</div></div>';
  }

  // ---- likes / dislikes / traits (editable) ----
  if(prof && (prof.likes.length || prof.dislikes.length || prof.traits.length)){
    html += '<div class="sec"><div class="lbl">喜好 · 性格 '+
            confBadge(conf.likes)+confBadge(conf.dislikes)+confBadge(conf.traits)+'</div>';
    html += '<div class="ed" data-char="'+name+'" data-f="likes">喜欢：'+(prof.likes||[]).join('、')+'</div>';
    html += '<div class="ed" data-char="'+name+'" data-f="dislikes">讨厌：'+(prof.dislikes||[]).join('、')+'</div>';
    html += '<div class="ed" data-char="'+name+'" data-f="traits">性格：'+(prof.traits||[]).join('、')+'</div>';
    html += '<div class="edhint">每行以「喜欢：/讨厌：/性格：」开头，值用「、」分隔，可改后导出。</div></div>';
  }

  // ---- relationship web (all neighbors) ----
  const nb = neighborsOf(name);
  const nbKeys = Object.keys(nb);
  if(nbKeys.length){
    html += '<div class="sec"><div class="lbl">关系网</div>';
    nbKeys.forEach(function(other){
      const rels = nb[other].map(function(x){ return x.role||x.type; }).join("、");
      html += '<div class="rel"><div class="arrow"><b>'+other+'</b> — '+rels+'</div></div>';
    });
    html += '</div>';
  }

  // ---- experience timeline ----
  if(prof && prof.timeline && prof.timeline.length){
    html += '<div class="sec"><div class="lbl">经历时间轴 '+
            '<span class="cflag" style="color:var(--ink-dim)">锚定率 '+(conf.timeline_anchored!==undefined?conf.timeline_anchored:'?')+'</span></div><div class="tl">';
    prof.timeline.forEach(function(ev){
      const pc = PHASE_COLOR[ev.phase_short] || "#9aa7b5";
      const an = ev.anchor? '<span class="an">'+ev.anchor+'</span>' : '';
      const evCls = ev.confidence==='low' ? 'low' : (ev.inferred ? 'inferred' : '');
      const cf = ev.confidence==='low' ? '<span class="cf">低置信</span>' : (ev.inferred ? '<span class="cf">推断</span>' : '');
      html += '<div class="ev '+evCls+'"><span class="ph" style="background:'+pc+'">'+ev.phase_short+
              '</span>'+an+'<div class="tx">'+ev.text+' '+cf+'</div></div>';
    });
    html += '</div></div>';
  } else if(!prof){
    html += '<div class="sec"><div class="lbl">经历时间轴</div>'+
            '<div class="none">该角色暂无自动档案（仅出现在关系网）。可在角色档案 JSON 中补全 identity / timeline。</div></div>';
  }

  html += '<button class="btn" onclick="recenterTo(\''+name+'\')">▶ 以 '+name+' 为中心查看</button>';
  html += '<button class="btn ghost" onclick="exportOverrides()">⬇ 导出修正覆盖层 (JSON)</button>';
  document.getElementById('panelBody').innerHTML = html;
  document.getElementById('panel').classList.add('open');
}

window.recenterTo = function(n){ recenter(n); openProfile(n, null); };

window.exportOverrides = function(){
  const ov = {};
  document.querySelectorAll('#panelBody .ed').forEach(function(el){
    const ch = el.getAttribute('data-char');
    const f = el.getAttribute('data-f');
    let v = el.textContent.replace(/^(喜欢|讨厌|性格)[：:]\s*/, '').trim();
    if(f==='identity'){
      if(v) (ov[ch]=ov[ch]||{})[f]=v;
    } else {
      const arr = v.split(/[、，,\s]+/).map(function(s){return s.trim();}).filter(Boolean);
      if(arr.length) (ov[ch]=ov[ch]||{})[f]=arr;
    }
  });
  if(!Object.keys(ov).length){ alert('没有可导出的修改。'); return; }
  const blob = new Blob([JSON.stringify(ov,null,2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'user_overrides.json';
  a.click();
  alert('已导出 user_overrides.json。\n重新运行：\npython3 scripts/build_character_profiles.py --input <故事> --overrides user_overrides.json --out character_profiles.json');
};

(function(){
  const order = ["恋人","仇敌","亲属","上下级","师徒","认识","朋友","同框","未明"];
  let h="";
  order.forEach(function(t){
    if(TYPE_COLOR[t]) h += '<div><span class="dot" style="background:'+TYPE_COLOR[t]+'"></span>'+t+'</div>';
  });
  document.getElementById('legendBody').innerHTML = h;
})();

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

CONFLICTS_DEFAULT = "[]"


def _sanitize(json_text: str) -> str:
    # Prevent the JSON from breaking out of the <script> context.
    return json_text.replace("</", "<\\/")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Render a 3D character codex (constellation + profiles).")
    p.add_argument("--graph", required=True, help="Relationship-graph JSON")
    p.add_argument("--profiles", default=None, help="Optional character-profiles JSON")
    p.add_argument("--conflicts", default=None, help="Optional continuity conflicts JSON (from diff_codex.py)")
    p.add_argument("--out", default="character_codex.html", help="Output HTML path")
    p.add_argument("--title", default=None, help="Optional page title override")
    args = p.parse_args(argv)

    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    if "nodes" not in graph or "edges" not in graph:
        print("错误：关系网 JSON 必须包含 'nodes' 与 'edges' 字段。", file=sys.stderr)
        return 2

    profiles = {"characters": {}}
    if args.profiles:
        profiles = json.loads(Path(args.profiles).read_text(encoding="utf-8"))
        # union any graph nodes missing from profiles
        for n in graph["nodes"]:
            profiles["characters"].setdefault(n, None)

    conflicts_json = CONFLICTS_DEFAULT
    if args.conflicts:
        conflicts_json = Path(args.conflicts).read_text(encoding="utf-8")

    graph_json = json.dumps(graph, ensure_ascii=False, indent=2)
    prof_json = json.dumps(profiles, ensure_ascii=False, indent=2)
    html = TEMPLATE.replace("__GRAPH_DATA__", _sanitize(graph_json))
    html = html.replace("__PROFILE_DATA__", _sanitize(prof_json))
    html = html.replace("__CONFLICTS_DATA__", _sanitize(conflicts_json))
    if args.title:
        html = html.replace("<title>角色档案库 · Character Codex</title>",
                            f"<title>{args.title}</title>")

    out = Path(args.out)
    out.write_text(html, encoding="utf-8")
    print("== 角色档案库（3D 星图 + 档案）==")
    print(f"  角色数={len(graph['nodes'])}，关系边数={len(graph['edges'])}，"
          f"有档案角色={sum(1 for v in profiles['characters'].values() if v)}")
    if args.conflicts:
        print("  已载入续写冲突，受影响的角色面板会显示红/黄冲突提示。")
    print(f"  已写出：{out}")
    print("  用浏览器打开：拖拽旋转星图，点击角色查看专属档案（含经历时间轴）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
