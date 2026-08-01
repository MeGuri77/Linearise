#!/usr/bin/env python3
"""Render the multi-character parallel timeline as a self-contained HTML.

Takes ``parallel_timeline.json`` (from ``detect_parallel_timeline.py``) and
draws a swimlane grid:

    * columns = characters
    * rows    = the four periods (相遇前 / 相遇时 / 分离期 / 重逢后)
    * a cell  = that character's experiences in that period

Reading across one row shows, at a glance, which characters were living
**concurrent** lives in that era — the core question this module answers.
Pairwise meetings are shown in a banner at the top.

No CDN, no network, no third-party JS — opens offline.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PERIOD_ORDER = ["相遇前", "相遇时", "分离期", "重逢后"]
PERIOD_COLOR = {
    "相遇前": "#7d8aa5",
    "相遇时": "#4dd2ff",
    "分离期": "#ffa64d",
    "重逢后": "#ff5d8f",
}


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def render(data: dict, out_path: Path) -> None:
    chars = list(data.get("characters", {}).keys())
    concurrent = data.get("concurrent_by_period", [])
    # index: period -> {char: [exps]}
    by_period: dict[str, dict] = {p: {c: [] for c in chars} for p in PERIOD_ORDER}
    for blk in concurrent:
        p = blk["period"]
        if p in by_period:
            for c, exps in blk["experiences"].items():
                by_period[p][c] = exps

    meeting_pairs = data.get("meeting_pairs", [])
    if meeting_pairs:
        banner = " · ".join(
            f"{p['pair'][0]} ↔ {p['pair'][1]}（{p['period']}）" for p in meeting_pairs
        )
    else:
        mp = data.get("meeting", {})
        banner = f"全局相遇点：{mp.get('period','未指定')}"

    # build header
    head_cells = "".join(
        f'<th>{_esc(c)}</th>' for c in chars
    )
    rows_html = []
    for p in PERIOD_ORDER:
        color = PERIOD_COLOR.get(p, "#9aa7b5")
        cells = []
        for c in chars:
            exps = by_period[p].get(c, [])
            if exps:
                items = "".join(f"<li>{_esc(e)}</li>" for e in exps)
                cells.append(f'<td><ul class="ev">{items}</ul></td>')
            else:
                cells.append('<td class="empty">—</td>')
        rows_html.append(
            f'<tr><th class="period" style="border-left:4px solid {color}">{p}</th>'
            + "".join(cells) + "</tr>"
        )
    rows_str = "\n".join(rows_html)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>多角色并行时间线 · Parallel Timeline</title>
<style>
  :root{{--bg:#0b0f1a;--panel:#121a2c;--ink:#e8eefc;--dim:#9aa7b5;--line:rgba(255,255,255,.08);}}
  *{{box-sizing:border-box;}}
  body{{margin:0;background:var(--bg);color:var(--ink);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;padding:22px;}}
  h1{{font-size:18px;letter-spacing:1px;margin:0 0 4px;}}
  .sub{{color:var(--dim);font-size:12.5px;margin-bottom:12px;}}
  .banner{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:11px 14px;font-size:13px;margin-bottom:16px;}}
  .banner b{{color:#ffd76a;}}
  .grid{{width:100%;border-collapse:collapse;background:var(--panel);border-radius:10px;overflow:hidden;}}
  .grid th,.grid td{{padding:10px 12px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line);border-right:1px solid var(--line);}}
  .grid thead th{{background:#0e1626;font-size:14px;letter-spacing:1px;position:sticky;top:0;}}
  .grid .period{{background:#0e1626;font-size:13px;white-space:nowrap;width:64px;}}
  .grid ul.ev{{margin:0;padding-left:16px;}}
  .grid ul.ev li{{font-size:12.5px;line-height:1.55;color:#d6deec;margin-bottom:4px;}}
  .grid td.empty{{color:var(--dim);font-size:12px;text-align:center;}}
  .legend{{margin-top:14px;font-size:11.5px;color:var(--dim);}}
  .legend span{{margin-right:14px;}}
  .dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:middle;}}
</style></head><body>
<h1>多角色并行时间线</h1>
<div class="sub">横向同一行 = 同一时期；跨角色对照即可看出哪些经历在<b style="color:#fff">同期进行</b>。</div>
<div class="banner">成对相遇：<b>{_esc(banner)}</b></div>
<table class="grid">
<thead><tr><th class="period">时期＼角色</th>{head_cells}</tr></thead>
<tbody>
{rows_str}
</tbody></table>
<div class="legend">
  <span><i class="dot" style="background:#7d8aa5"></i>相遇前</span>
  <span><i class="dot" style="background:#4dd2ff"></i>相遇时</span>
  <span><i class="dot" style="background:#ffa64d"></i>分离期</span>
  <span><i class="dot" style="background:#ff5d8f"></i>重逢后</span>
</div>
</body></html>"""
    out_path.write_text(html, encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Render the multi-character parallel timeline HTML.")
    p.add_argument("--input", required=True, help="parallel_timeline.json")
    p.add_argument("--out", default="parallel_timeline.html", help="Output HTML path")
    args = p.parse_args(argv)

    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    render(data, Path(args.out))
    print("== 多角色并行时间线（可视化）==")
    print(f"  {data.get('summary','')}")
    print(f"  已写出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
