#!/usr/bin/env python3
"""Reconstruct a provisional timeline + opening proposal from dropped fragments.

Many creators do NOT know the chronological order of their own material, nor
where to open the story. This script is the deterministic half of that help:

  1. Scan each fragment for *temporal anchors* (school stage, age, time words,
     plot-event keywords, and explicit inline ``[阶段: P1]`` overrides) and
     propose a phase (前史 / 成长期·依附 / 独立·事业 / 重逢·纠缠).
  2. Flag ``flashback`` fragments (回忆 / 闪回 / 当年 …) so the顾问 knows the
     depicted time predates the narrative slot.
  3. For anchor-less fragments, attempt a *low-confidence* inference from
     bigram overlap with anchored fragments (same scene / same characters
     usually means same phase). Still flagged ``inferred`` so it is never
     silently trusted.
  4. Flag genuinely undatable fragments as 「未定」 — these must be placed by
     the agent/creator.
  5. Compute the phase distribution and surface MISSING phases as structural gaps.
  6. Emit 2-3 opening strategies whose fit depends on that distribution.

Pure standard library, offline. It proposes; the agent confirms and refines.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_fragments  # noqa: E402
import timeline_core as tc  # noqa: E402

PHASES = tc.PHASES


def _infer_phase_by_overlap(text: str, anchored: list[dict]) -> str | None:
    """Low-confidence phase inference for anchor-less fragments.

    If the fragment shares enough Chinese bigrams with fragments that all sit
    in one phase, inherit that phase. Returns a phase string or None.
    """
    if not anchored:
        return None
    bg = tc.bigrams(text)
    if len(bg) < 3:
        return None
    best_phase, best_score = None, 0.0
    for f in anchored:
        obg = f.get("_bigrams")
        if not obg:
            continue
        inter = len(bg & obg)
        if not inter:
            continue
        jac = inter / len(bg | obg)
        if jac >= 0.18 and jac > best_score:
            best_score, best_phase = jac, f["proposed_phase"]
    return best_phase


def reconstruct(inventory: dict) -> dict:
    frags = inventory.get("fragments", [])
    rows = []
    dist = {p: 0 for p in PHASES}
    dist["未定(需确认)"] = 0
    datable_order = []
    undated = []

    # First pass: classify anchored / manual / flashback.
    anchored = []
    for f in frags:
        cls = tc.classify(f.get("text", ""))
        f["proposed_phase"] = cls["primary_phase"]
        f["phase_evidence"] = cls["evidence"]
        f["flashback"] = cls["flashback"]
        f["manual_phase"] = cls["manual_phase"]
        f["phase_confidence"] = cls["confidence"]
        f["phase_inferred"] = cls["inferred"]
        f["_bigrams"] = tc.bigrams(f.get("text", ""))
        if cls["primary_phase"].startswith("未定"):
            undated.append(f["id"])
            dist["未定(需确认)"] += 1
        else:
            dist[cls["primary_phase"]] += 1
            datable_order.append(
                (tc.phase_index(cls["primary_phase"]), f["id"], cls["evidence"])
            )
            if cls["confidence"] == "high" and not cls["flashback"]:
                anchored.append(f)

    # Second pass: try to rescue the undated via bigram overlap.
    for f in frags:
        if not f["proposed_phase"].startswith("未定"):
            continue
        guess = _infer_phase_by_overlap(f.get("text", ""), anchored)
        if guess:
            f["proposed_phase"] = guess
            f["phase_evidence"] = ["[推断·片段共现]"]
            f["phase_confidence"] = "low"
            f["phase_inferred"] = True
            dist["未定(需确认)"] -= 1
            dist[guess] += 1
            datable_order.append((tc.phase_index(guess), f["id"], f["phase_evidence"]))
            undated.remove(f["id"])

    datable_order.sort(key=lambda t: t[0])
    ordered_ids = [t[1] for t in datable_order] + undated

    missing = [p for p in PHASES if dist[p] == 0]
    datable_phases = [p for p in PHASES if dist[p] > 0]
    flashback_ids = [f["id"] for f in frags if f.get("flashback")]
    inferred_ids = [f["id"] for f in frags if f.get("phase_inferred")]

    opening_options = _opening_options(dist, missing, datable_phases)
    summary = _summary_text(
        dist, missing, datable_phases, undated, flashback_ids, inferred_ids
    )

    return {
        "per_fragment": [
            {
                "id": f["id"],
                "proposed_phase": f["proposed_phase"],
                "evidence": f["phase_evidence"],
                "flashback": f.get("flashback", False),
                "manual_phase": f.get("manual_phase"),
                "confidence": f.get("phase_confidence", "none"),
                "inferred": f.get("phase_inferred", False),
            }
            for f in frags
        ],
        "phase_distribution": dist,
        "proposed_order": ordered_ids,
        "missing_phases": missing,
        "datable_count": sum(dist[p] for p in PHASES),
        "undated_count": dist["未定(需确认)"],
        "flashback_count": len(flashback_ids),
        "inferred_count": len(inferred_ids),
        "opening_options": opening_options,
        "summary": summary,
    }


def _opening_options(dist, missing, datable_phases) -> list[dict]:
    opts = []
    early_missing = "P1_成长期·依附" in missing or "P2_独立·事业" in missing
    if early_missing:
        opts.append({
            "name": "中段强开局（in medias res）",
            "fit": "高（你的可定时间材料集中在后期，适合从冲突最密的重逢/纠缠阶段切入，用倒叙补前史）",
            "note": "钩子强、不要求先补全前中期；代价是需要设计倒叙结构。",
        })
        opts.append({
            "name": "框架叙事（以『现在』的回望视角开场）",
            "fit": "高（材料抒情/主题密度高时尤佳，先用一个当下的凝视引出全文）",
            "note": "适合抒情/文学性强的基调；同样需后续补前史。",
        })
        opts.append({
            "name": "顺时开场（从最早可定时间/前史切入）",
            "fit": "中（最贴合人物弧光，但你的前中期材料缺失，需先动笔补写）",
            "note": "若选此项，先按缺失幕清单把 Act1–2 写出来再开场。",
        })
    else:
        opts.append({
            "name": "顺时开场（从最早可定时间切入）",
            "fit": "高（时间线完整，慢热建立人物弧光）",
            "note": "最稳妥，适合人物驱动的故事。",
        })
        opts.append({
            "name": "中段强开局（in medias res）",
            "fit": "中（先抛高潮冲突再倒叙，张力强）",
            "note": "适合快节奏、强情节。",
        })
        opts.append({
            "name": "框架叙事（回望视角开场）",
            "fit": "中（主题/抒情先行）",
            "note": "适合文学性强的基调。",
        })
    return opts


def _summary_text(dist, missing, datable_phases, undated, flashback_ids, inferred_ids) -> str:
    parts = []
    parts.append(
        f"可定时间片段 {sum(dist[p] for p in PHASES)} 个，未定 {dist['未定(需确认)']} 个"
        + (f"（其中 {len(inferred_ids)} 个由片段共现低置信推断）" if inferred_ids else "")
        + "。"
    )
    if datable_phases:
        parts.append("已有材料分布在：" + "、".join(datable_phases) + "。")
    if missing:
        parts.append(
            "缺失阶段：" + "、".join(missing)
            + " —— 这正是故事『组不起来』的典型原因：这些幕还没有可落场景，需由创作者补写。"
        )
    if flashback_ids:
        parts.append(
            "以下片段含回忆/闪回标记（" + "、".join(flashback_ids)
            + "），其描摹时间早于叙事位置，放置时以『内容时间』为准。"
        )
    if undated:
        parts.append(
            "以下片段仍无时间锚点也无法由共现推断（" + "、".join(undated)
            + "），需 agent 依据因果/人物关系放置，或请你用 [阶段: P1] 手动标注。"
        )
    return " ".join(parts)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Reconstruct a provisional timeline + opening proposal."
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", help="Input .md/.txt file or directory")
    src.add_argument("--inventory", help="Existing fragments.json")
    p.add_argument("--out", default="timeline.json", help="Output JSON path")
    args = p.parse_args(argv)

    if args.inventory:
        inv = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
    else:
        text = parse_fragments.read_corpus(Path(args.input))
        inv = parse_fragments.parse_input(text)

    result = reconstruct(inv)
    Path(args.out).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("== 时间线重建 ==")
    print("  " + result["summary"])
    print("  建议开场：")
    for o in result["opening_options"]:
        print(f"   - {o['name']}（适配：{o['fit']}）")
    print(f"  时间线已写出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
