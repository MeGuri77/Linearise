#!/usr/bin/env python3
"""Orchestrator for linearise.

Wires the deterministic steps in code so the agent runs ONE command instead of
sequencing prose:

  1. parse_fragments  -> fragments.json (inventory)
  2. (agent performs the creative assembly and writes analysis.json)
  3. build_outline    -> STORY_OUTLINE.md
  4. validate_story   -> structural check

The creative step (2) is performed by the agent following SKILL.md; this script
orchestrates the mechanical parse -> build -> validate chain and fails forward
with a clear prompt when analysis.json is not yet provided. Pure stdlib, offline.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_fragments  # noqa: E402
import reconstruct_timeline  # noqa: E402
import detect_parallel_timeline  # noqa: E402
import build_relationship_graph  # noqa: E402
import build_character_profiles  # noqa: E402
import build_outline  # noqa: E402
import validate_story  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Assemble scattered fragments into a complete story outline."
    )
    p.add_argument("--input", required=True, help="Input .md/.txt file or directory")
    p.add_argument(
        "--analysis",
        default=None,
        help="Structured analysis.json produced by the agent (creative step)",
    )
    p.add_argument("--out", default="STORY_OUTLINE.md", help="Output outline path")
    p.add_argument(
        "--inventory",
        default=None,
        help="Fragment inventory JSON (default: <outdir>/fragments.json)",
    )
    p.add_argument(
        "--parallel",
        default=None,
        help="Optional: a two-character-experiences + meeting file; emits parallel_timeline.json",
    )
    p.add_argument(
        "--relationships",
        default=None,
        help="Optional: relationship statements file; emits relationship_graph.json",
    )
    p.add_argument(
        "--codex",
        action="store_true",
        help="一键自动：从故事正文提取关系网+角色档案，并渲染 3D 角色档案库 HTML",
    )
    p.add_argument(
        "--characters",
        default=None,
        help="Optional comma-separated seed character names (for --codex auto extraction)",
    )
    p.add_argument(
        "--codex-merge",
        default=None,
        help="Optional existing character_profiles.json to incrementally merge into (--codex)",
    )
    p.add_argument(
        "--diff",
        default=None,
        help="Optional new chapter file: detect continuity conflicts vs the codex (--codex)",
    )
    args = p.parse_args(argv)

    out_path = Path(args.out)
    inv_path = (
        Path(args.inventory)
        if args.inventory
        else out_path.parent / "fragments.json"
    )

    # Step 1: parse
    print("== Step 1: 解析素材 ==")
    inv = parse_fragments.parse_input(
        parse_fragments.read_corpus(Path(args.input))
    )
    inv_path.write_text(
        json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"   片段数={inv['fragment_count']}，候选人物={inv['characters']}")

    # Step 1.5: reconstruct timeline + opening proposal (serves 'unordered' creators)
    tl_path = out_path.parent / "timeline.json"
    timeline = reconstruct_timeline.reconstruct(inv)
    tl_path.write_text(
        json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("== Step 1.5: 时间线重建与开场建议 ==")
    print("   " + timeline["summary"])
    for o in timeline["opening_options"]:
        print(f"   - 开场候选：{o['name']}（{o['fit']}）")

    # Optional Step 1.6: multi-character parallel-timeline alignment
    if args.parallel:
        pl_path = out_path.parent / "parallel_timeline.json"
        try:
            pl = detect_parallel_timeline.analyze(
                Path(args.parallel).read_text(encoding="utf-8")
            )
            pl_path.write_text(
                json.dumps(pl, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print("\n== Step 1.6: 多角色并行经历对齐 ==")
            print("   " + pl["summary"])
            # render the swimlane HTML (self-contained)
            import importlib
            rpt_mod = importlib.import_module("render_parallel_timeline")
            rpt_path = out_path.parent / "parallel_timeline.html"
            rpt_mod.main(["--input", str(pl_path), "--out", str(rpt_path)])
        except ValueError as e:
            print(f"\n== Step 1.6: 双线对齐跳过（{e}）==")

    # Optional Step 1.7: character relationship network
    if args.relationships:
        rg_path = out_path.parent / "relationship_graph.json"
        rg = build_relationship_graph.build(
            Path(args.relationships).read_text(encoding="utf-8")
        )
        rg_path.write_text(
            json.dumps(rg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("\n== Step 1.7: 角色关系网 ==")
        print("   " + rg["summary"])

    # Optional Step 1.8: one-shot character codex (relationship network + profiles)
    if args.codex:
        seed = [c.strip() for c in args.characters.split(",")] if args.characters else None
        corp = parse_fragments.read_corpus(Path(args.input))
        rg_path = out_path.parent / "relationship_graph.json"
        rg = build_relationship_graph.build_from_prose(corp, seed)
        rg_path.write_text(json.dumps(rg, ensure_ascii=False, indent=2), encoding="utf-8")
        pf_path = out_path.parent / "character_profiles.json"
        existing_codex = None
        if args.codex_merge:
            existing_codex = json.loads(
                Path(args.codex_merge).read_text(encoding="utf-8")
            )
        pf = build_character_profiles.build(
            corp, seed, rg, source=args.input, existing=existing_codex
        )
        pf_path.write_text(json.dumps(pf, ensure_ascii=False, indent=2), encoding="utf-8")

        conflicts_path = None
        if args.diff:
            # detect continuity conflicts between the existing codex and a new chapter
            import importlib
            dc_mod = importlib.import_module("diff_codex")
            new_text = Path(args.diff).read_text(encoding="utf-8")
            res = dc_mod.diff_codex(pf, new_text, seed, rg)
            merged = res["merged_codex"]
            pf_path.write_text(
                json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            report_path = out_path.parent / "continuity_report.html"
            dc_mod.render_report(res["conflicts"], res["summary"], report_path)
            conflicts_path = out_path.parent / "continuity_conflicts.json"
            conflicts_path.write_text(
                json.dumps(res["conflicts"], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print("\n== Step 1.8b: 续写一致性检测 ==")
            print("   " + res["summary"])
            print(f"   一致性报告：{report_path}")

        codex_path = out_path.parent / "character_codex.html"
        import importlib
        rc_mod = importlib.import_module("render_character_codex")
        rc_args = ["--graph", str(rg_path), "--profiles", str(pf_path),
                   "--out", str(codex_path), "--title", "角色档案库"]
        if conflicts_path:
            rc_args += ["--conflicts", str(conflicts_path)]
        rc_mod.main(rc_args)
        print("\n== Step 1.8: 角色档案库（防吃书设定库）==")
        print(f"   {pf['meta']['character_count']} 位角色、"
              f"{pf['meta']['event_count']} 条经历已提取。"
              + ("（含增量合并与冲突标红）" if args.diff else ""))

    # Step 2-4 require the agent-produced analysis
    if not args.analysis:
        print("\n== 待创意组装 ==")
        print(f"   片段清单已生成：{inv_path}")
        print(f"   时间线建议已生成：{tl_path}（含缺失幕与开场候选）")
        print("   请按 SKILL.md 第0.5-4步完成：时间线重建 -> 故事圣经 -> 片段标注")
        print("   -> 缺口诊断 -> 结构方案（先给开场选项，再问偏好），")
        print("   将结构化结论写入 analysis.json（字段见 assets/fragment-inventory-schema.json），")
        print(f"   然后重新运行：")
        print(f"   python3 scripts/run_pipeline.py --input {args.input} "
              f"--analysis analysis.json --out {args.out}")
        return 0

    print("\n== Step 2-3: 渲染大纲 ==")
    data = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
    md = build_outline.build(data)
    out_path.write_text(md, encoding="utf-8")
    print(f"   大纲已写出：{out_path}")

    print("\n== Step 4: 结构校验 ==")
    ok, msgs = validate_story.validate(
        md, [f["id"] for f in inv["fragments"]]
    )
    for m in msgs:
        print("   " + m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
