#!/usr/bin/env python3
"""Structural validation of a produced story outline (markdown).

Checks: story bible present, three acts present, scenes present, no leftover
placeholders, minimum length, and (optionally) every source fragment referenced.
Pure standard library, offline. Exits non-zero on failure so it can gate CI.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDERS = [
    "TODO", "TBD", "XXX", "FIXME",
    "待补充", "待写", "待定", "待补", "［待补］", "【待补】",
]


def validate(text: str, inventory_ids: list[str] | None = None) -> tuple[bool, list[str]]:
    msgs: list[str] = []
    ok = True
    low = text.lower()

    if "故事圣经" not in text and "story bible" not in low:
        ok = False
        msgs.append("缺少『故事圣经』章节")

    acts = sum(1 for kw in ["第一幕", "第二幕", "第三幕", "act i", "act ii", "act iii"]
               if kw in low)
    if acts < 3:
        ok = False
        msgs.append(f"三幕结构不完整（检测到 {acts}/3 个幕标题）")

    scene_marks = len(re.findall(r"场景[:：]|### 场景|scene", low))
    if scene_marks < 3:
        ok = False
        msgs.append(f"场景数量不足（检测到 {scene_marks} 个场景标记，需 >=3）")

    if len(text) < 300:
        ok = False
        msgs.append(f"大纲过短（{len(text)} 字，需 >=300）")

    found_ph = [ph for ph in PLACEHOLDERS if ph.lower() in low]
    if found_ph:
        ok = False
        msgs.append("遗留占位符：" + ", ".join(found_ph))

    if inventory_ids:
        missing = [fid for fid in inventory_ids if fid not in text]
        if missing:
            ok = False
            msgs.append("孤儿片段（未在大纲中引用）：" + ", ".join(missing))

    if ok:
        msgs.append("校验通过：结构完整、三幕齐全、无占位符、片段可追溯。")
    return ok, msgs


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Validate a produced story outline.")
    p.add_argument("outline", help="STORY_OUTLINE.md path")
    p.add_argument(
        "--inventory",
        default=None,
        help="Optional fragments.json to check that no source fragment is orphaned",
    )
    args = p.parse_args(argv)

    txt = Path(args.outline).read_text(encoding="utf-8", errors="replace")
    ids = None
    if args.inventory and Path(args.inventory).exists():
        inv = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
        ids = [f["id"] for f in inv.get("fragments", [])]

    ok, msgs = validate(txt, ids)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
