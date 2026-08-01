#!/usr/bin/env python3
"""Render the canonical story outline markdown from a structured analysis dict.

The agent performs the creative assembly (per SKILL.md) and records the result
in analysis.json. This script renders that analysis into a consistent,
source-traceable STORY_OUTLINE.md so every scene maps back to an original
fragment id or a clearly-marked bridging (new) scene. Pure standard library.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(lines)


def build(analysis: dict) -> str:
    a = analysis or {}
    title = a.get("title", "未命名作品")
    out = [f"# {title} — 完整故事大纲", ""]

    # --- Story Bible ---
    bible = a.get("story_bible", {})
    out.append("## 故事圣经（Story Bible）")
    out.append("")
    if bible.get("logline"):
        out.append(f"**一句话前提（Logline）**：{bible['logline']}")
        out.append("")
    chars = bible.get("characters", [])
    if chars:
        rows = [
            [
                c.get("name", ""),
                c.get("role", ""),
                c.get("want", ""),
                c.get("need", ""),
                c.get("arc", ""),
            ]
            for c in chars
        ]
        out.append("**人物表**")
        out.append(_md_table(["角色", "身份", "外在目标(want)", "内在需求(need)", "弧光"], rows))
        out.append("")
    for key, label in [
        ("world", "世界与基调"),
        ("central_conflict", "核心冲突"),
        ("theme", "主题"),
    ]:
        if bible.get(key):
            out.append(f"**{label}**：{bible[key]}")
            out.append("")
    bible_src = a.get("bible_sources")
    if bible_src:
        out.append(f"_（角色设定素材来源：{', '.join(bible_src)}）_")
        out.append("")

    # --- Acts ---
    for act in a.get("acts", []):
        out.append(f"## {act.get('name', '幕')}")
        out.append("")
        if act.get("summary"):
            out.append(act["summary"])
            out.append("")
        for s in act.get("scenes", []):
            src = s.get("source", "")
            src_label = src if src else "NEW"
            out.append(f"### 场景：{s.get('title', '未命名场景')}  （来源：{src_label}）")
            out.append(f"- **目标(Goal)**：{s.get('goal', '')}")
            out.append(f"- **冲突(Conflict)**：{s.get('conflict', '')}")
            out.append(f"- **结果(Payoff)**：{s.get('payoff', '')}")
            out.append("")

    # --- Bridging scenes ---
    bridge = a.get("bridging_scenes", [])
    if bridge:
        out.append("## 补拍场景明细（Bridging Scenes）")
        out.append("")
        for b in bridge:
            out.append(
                f"- **{b.get('title', '补拍场景')}**：{b.get('logline', '')} "
                f"_（结构功能：{b.get('function', '')}）_"
            )
        out.append("")

    # --- Character arcs & theme payoff ---
    if a.get("character_arcs"):
        out.append("## 人物弧光总览")
        out.append("")
        out.append(a["character_arcs"])
        out.append("")
    if a.get("theme_payoff"):
        out.append("## 主题落点")
        out.append("")
        out.append(a["theme_payoff"])
        out.append("")

    return "\n".join(out).rstrip() + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Render story outline from analysis.json")
    p.add_argument("--analysis", required=True, help="Structured analysis JSON")
    p.add_argument("--out", default="STORY_OUTLINE.md", help="Output markdown path")
    args = p.parse_args(argv)

    data = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
    md = build(data)
    Path(args.out).write_text(md, encoding="utf-8")
    print(f"Outline written to {args.out} ({len(md)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
