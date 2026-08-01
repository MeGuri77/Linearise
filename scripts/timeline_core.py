#!/usr/bin/env python3
"""Shared temporal-anchor extraction for the linearise skill.

Centralised so ``reconstruct_timeline.py`` and ``detect_parallel_timeline.py``
never drift apart. Pure standard library, offline.

What it does
------------
* classify a fragment of text into one of 4 life-period phases
  (P0 前史 / P1 成长期·依附 / P2 独立·事业 / P3 重逢·纠缠);
* honour an explicit inline override such as ``[阶段: P1]`` / ``[前史]`` /
  ``[复仇]`` — lets a creator pin a fragment that has no obvious time word;
* flag flashback / recollection fragments (回忆 / 闪回 / 当年 / 记得 …)
  so the顾问 knows the *depicted* time is earlier than the narrative slot;
* expose the scored anchors so callers can explain *why* a phase was chosen.

The classifier is deliberately lexical (not semantic). It proposes; the agent
or creator confirms and refines.
"""
from __future__ import annotations

import re

# Phase order, earliest -> latest. Do NOT rename — reconstruct_timeline.py and
# the opening-strategy logic depend on these exact strings.
PHASES = [
    "P0_前史(家变前)",
    "P1_成长期·依附",
    "P2_独立·事业",
    "P3_重逢·纠缠",
]

# regex -> phase. Highest aggregate score wins (ties -> earliest phase).
# NOTE: anchors are intentionally GENERIC (life-stage / plot signals only). No
# project-specific names, places, or private vocabulary are baked in — every
# story differs, so creators should pin phases with [阶段: P1] when unsure.
ANCHORS = [
    (r"破产|入狱|父亲|家破人亡|小时候|童年|当年|当初|从前|"
     r"一开始|最初|起初|母亲车祸|母亲离世|母亲被撞|家变前|原生家庭|孤儿",
     "P0_前史(家变前)"),
    (r"初三|高一|高二|高三|高考|高中|初中|相遇|初遇|老师|照顾|监督|周末|"
     r"家长会|偷听|发现真相",
     "P1_成长期·依附"),
    (r"大学|本科|实习|入职|重创|被裁|复仇|报复|分离|"
     r"离开后|多年打拼|创业",
     "P2_独立·事业"),
    (r"重逢|再见面|后来|多年后|几年后|五年后|如今|现在|出差|合作|"
     r"寄回|寄给|重逢后",
     "P3_重逢·纠缠"),
]

# grade / age -> phase (adds weight to the right bucket)
GRADE_PHASE = [
    (r"初三|初中", "P1_成长期·依附"),
    (r"高一|高二|高三|高中", "P1_成长期·依附"),
    (r"大学|本科|读研|研究生", "P2_独立·事业"),
]

# explicit inline override tokens -> phase
MANUAL_TOKENS = [
    (r"前史|家变前|\bP0\b", "P0_前史(家变前)"),
    (r"成长期|依附|相遇|\bP1\b", "P1_成长期·依附"),
    (r"独立|事业|分离|\bP2\b", "P2_独立·事业"),
    (r"重逢|纠缠|\bP3\b", "P3_重逢·纠缠"),
]

# flashback / recollection markers — the depicted time is earlier than the
# narrative position, so the fragment should be *placed* by its content anchors.
FLASHBACK = re.compile(
    r"回忆|闪回|梦回|想当年|记得|往事|旧事|回想|忆起|当年(?!初)|那时(?!候)|"
    r"梦见|恍惚间"
)

_PUNCT = re.compile(r"[\s\W]+", re.UNICODE)


def extract_manual_phase(text: str):
    """Return an explicitly pinned phase from inline ``[阶段: ...]`` tags,
    falling back to scanning the whole text for override tokens."""
    m = re.search(r"\[阶段\s*[:：]\s*([^\]]+)\]", text)
    token = m.group(1) if m else text
    for pat, phase in MANUAL_TOKENS:
        if re.search(pat, token):
            return phase
    return None


def grade_phase(text: str):
    for pat, phase in GRADE_PHASE:
        if re.search(pat, text):
            return phase
    return None


def score_anchors(text: str):
    scores = {p: 0 for p in PHASES}
    evidence = {p: [] for p in PHASES}
    for pat, phase in ANCHORS:
        for mt in re.finditer(pat, text):
            scores[phase] += 1
            hit = mt.group(0)
            if hit not in evidence[phase]:
                evidence[phase].append(hit)
    return scores, evidence


def bigrams(text: str) -> set[str]:
    """Chinese character bigrams (punctuation/space stripped) for cheap
    cross-fragment similarity — used to infer the phase of anchor-less text."""
    cleaned = _PUNCT.sub("", text)
    return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}


def classify(text: str) -> dict:
    """Classify one piece of text.

    Returns dict:
        primary_phase  (phase string, or "未定(需创作者/agent确认)")
        evidence       (list of matched tokens / notes)
        flashback      (bool)
        manual_phase   (pinned phase or None)
        confidence     ("high" | "low" | "none")
        inferred       (bool)
    """
    manual = extract_manual_phase(text)
    flashback = bool(FLASHBACK.search(text))
    scores, evidence = score_anchors(text)

    # grade / age adds weight
    gp = grade_phase(text)
    if gp:
        scores[gp] += 1
        if "学龄" not in evidence[gp]:
            evidence[gp].append("学龄")

    result = {
        "flashback": flashback,
        "manual_phase": manual,
        "evidence": [],
        "confidence": "none",
        "inferred": False,
    }

    if manual:
        result["primary_phase"] = manual
        result["evidence"] = ["[手动标注]"]
        result["confidence"] = "high"
        return result

    if any(scores.values()):
        best = sorted(
            scores.items(), key=lambda kv: (-kv[1], PHASES.index(kv[0]))
        )[0]
        result["primary_phase"] = best[0]
        result["evidence"] = evidence[best[0]]
        result["confidence"] = "high"
        return result

    result["primary_phase"] = "未定(需创作者/agent确认)"
    result["evidence"] = []
    return result


def phase_index(phase: str) -> int:
    return PHASES.index(phase) if phase in PHASES else 99


if __name__ == "__main__":
    import sys
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        print(line, "->", classify(line)["primary_phase"])
