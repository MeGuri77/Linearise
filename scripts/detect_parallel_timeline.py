#!/usr/bin/env python3
"""Align any number of characters' separate experience timelines against their meeting points.

A very common creator blind spot: they know *what* happened to A, *what*
happened to B (and C, D …), and *when* pairs met, but cannot see which of the
characters' experiences ran **concurrently** (i.e. before they met, several
parallel lives; or while apart, several separate arcs in the same era).

Input (a .md/.txt file), flexible format:

    ## 角色A的经历
    - 家道中落，父亲入狱
    - 母亲离世
    - 随亲人迁居异地

    ## 角色B的经历
    - 被家族送去外地谋生
    - 卷入一桩产业并购

    ## 角色C的经历
    - 远走他乡
    - 多年后归来

    ## 相遇
    异乡，角色A年少时，角色B曾出手相助

Or the looser "X的经历：…" / "他们在异乡相遇" prose style — both are parsed.
Supports **N characters** (not just two) and **multiple pairwise meetings**.

Output: for each character a phase-tagged experience list, a
``concurrent_by_period`` map (which experiences ran in the same period across
all characters), and ``meeting_pairs`` (who met whom, and when).

Pure standard library, offline. Uses timeline_core for phase classification.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timeline_core as tc  # noqa: E402

# meeting-relative period labels for the 4 story phases
PERIOD = {
    "P0_前史(家变前)": "相遇前",
    "P1_成长期·依附": "相遇时",
    "P2_独立·事业": "分离期",
    "P3_重逢·纠缠": "重逢后",
}
MEETING_KEYWORDS = ("相遇", "碰面", "重逢点", "meeting", "见面", "初遇", "再见面")

# narrative phases that matter for "parallel lives" (both before & while apart)
PARALLEL_PERIODS = ("相遇前", "分离期")

# pairwise meeting: "A与B" / "A和B" / "A、B" — names are validated against the
# known character set afterwards (see _detect_meetings), so the greedy [一-龥]{1,6}
# capture of the second name is trimmed back to a real character name.
PAIR = re.compile(r"([一-龥]{1,6})\s*(?:与|和|、)\s*([一-龥]{1,6})")


def _name_prefix(raw: str, name_set: set[str]) -> str | None:
    """Return the known character name that ``raw`` starts with (greedy capture
    of the second name may include following context, e.g. '陆沉在市集初' ->
    '陆沉')."""
    for n in name_set:
        if raw.startswith(n):
            return n
    return None


def _add_pair(pairs: list[dict], seen: set, a: str, b: str, sent: str) -> None:
    key = tuple(sorted((a, b)))
    if key in seen or a == b:
        return
    seen.add(key)
    cls = tc.classify(sent)
    pairs.append({
        "pair": list(key),
        "raw": f"{a}与{b}",
        "phase": cls["primary_phase"],
        "period": PERIOD.get(cls["primary_phase"], "相遇时(默认)"),
    })


def _clean_section_name(name: str) -> str:
    return re.sub(r"(的经历|的时间线|线|：|:)\s*$", "", name).strip()


def _parse_sections(text: str) -> tuple[dict, str | None, list[str]]:
    """Return (characters{name: [exps]}, meeting_text, meeting_lines)."""
    lines = text.splitlines()
    characters: dict[str, list[str]] = {}
    meeting_parts: list[str] = []
    meeting_lines: list[str] = []
    current: str | None = None
    buf: list[str] = []

    def flush():
        if current is not None:
            if any(k in current for k in MEETING_KEYWORDS):
                meeting_parts.extend(buf)
                meeting_lines.extend(buf)
            else:
                name = _clean_section_name(current)
                characters.setdefault(name, []).extend(buf)

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        heading = None
        m = re.match(r"^#{1,6}\s*(.+)$", s)
        if m:
            heading = m.group(1).strip()
        elif re.match(r"^.{1,16}(的经历|的时间线|线|：|:)\s*$", s):
            heading = s
        if heading is not None:
            flush()
            current = heading
            buf = []
            continue
        # detect an inline meeting statement
        if any(k in s for k in MEETING_KEYWORDS) and len(s) <= 80:
            meeting_parts.append(s)
            meeting_lines.append(s)
            continue
        exp = re.sub(r"^[-*•\d+.\s、，,]+", "", s).strip()
        if exp:
            buf.append(exp)  # keep raw text (incl. [阶段:..]) for classification
    flush()

    meeting = " ".join(meeting_parts).strip() or None
    return characters, meeting, meeting_lines


def _detect_meetings(text: str, char_names: list[str]) -> list[dict]:
    """Find pairwise meetings named in the text; only keep pairs where BOTH
    names are known characters (avoids matching random 'A与B' phrases). A
    sentence qualifies when it contains a meeting verb (相遇/重逢/初遇/…) and an
    explicit 'A与B' / 'A和B' pair — allowing arbitrary text (place, etc.) between
    them. Pairs are validated against the known name set, so a greedy capture of
    the second name is trimmed back to the real character."""
    name_set = set(char_names)
    pairs: list[dict] = []
    seen: set[tuple] = set()
    for sent in re.split(r"[。！？\n]", text):
        sent = sent.strip()
        if not sent:
            continue
        if not any(k in sent for k in MEETING_KEYWORDS):
            continue
        # connector-based pairs: "A与B" / "A和B" / "A、B"
        for m in PAIR.finditer(sent):
            a = _name_prefix(m.group(1), name_set)
            b = _name_prefix(m.group(2), name_set)
            if a and b:
                _add_pair(pairs, seen, a, b, sent)
        # fallback: exactly two known names present (no explicit connector)
        present = []
        for c in char_names:
            if c in sent and c not in present:
                present.append(c)
        if len(present) == 2 and not PAIR.search(sent):
            _add_pair(pairs, seen, present[0], present[1], sent)
    return pairs


def analyze(text: str) -> dict:
    characters, meeting, meeting_lines = _parse_sections(text)
    if len(characters) < 2:
        raise ValueError(
            "需要至少两个角色的经历区块（如『## 角色A的经历』『## 角色B的经历』），"
            "当前只解析到：" + (", ".join(characters) or "无")
        )

    char_data: dict[str, list[dict]] = {}
    for name, exps in characters.items():
        items = []
        for e in exps:
            cls = tc.classify(e)  # classify on raw text (keeps [阶段:..] override)
            e_clean = re.sub(r"\[阶段\s*[:：]\s*[^\]]+\]", "", e).strip()
            items.append({
                "exp": e_clean,
                "phase": cls["primary_phase"],
                "period": PERIOD.get(cls["primary_phase"], "未定"),
                "flashback": cls["flashback"],
            })
        char_data[name] = items

    # meeting phase (global fallback, from any named meeting line)
    if meeting:
        mcls = tc.classify(meeting)
        mphase = mcls["primary_phase"]
        mperiod = PERIOD.get(mphase, "相遇时(默认)")
        if mphase.startswith("未定"):
            mperiod = "相遇时(默认)"
    else:
        mphase, mperiod = "未定", "相遇时(默认)"

    # pairwise meetings (new in v1.1 — multi-character aware)
    meeting_pairs = _detect_meetings(text, list(char_data))

    # concurrent map: for each period, which characters have experiences there
    periods_order = ["相遇前", "相遇时", "分离期", "重逢后"]
    concurrent: list[dict] = []
    for period in periods_order:
        bucket: dict[str, list[str]] = {n: [] for n in char_data}
        for n, items in char_data.items():
            for it in items:
                if it["period"] == period:
                    bucket[n].append(it["exp"])
        if any(bucket.values()):
            note = (
                "相遇前各自的人生——真正『同时进行』的平行生命线"
                if period == "相遇前"
                else "分离期间虽不在一起，但处于同一时代，可交叉剪辑"
                if period == "分离期"
                else "两人在此期间同框/共处"
                if period == "相遇时"
                else "重逢后再次同框"
            )
            concurrent.append({"period": period, "experiences": bucket, "note": note})

    summary = _summary(char_data, meeting_pairs, mperiod, concurrent)
    return {
        "meeting": {"raw": meeting, "phase": mphase, "period": mperiod},
        "meeting_pairs": meeting_pairs,
        "characters": char_data,
        "concurrent_by_period": concurrent,
        "summary": summary,
    }


def _summary(char_data, meeting_pairs, mperiod, concurrent) -> str:
    parts = []
    names = list(char_data)
    parts.append(
        f"已解析 {len(names)} 位角色（{('、'.join(names))}）的经历，"
        f"全局相遇点判定为「{mperiod}」。".replace("「相遇时(默认)」", "「相遇时(默认推断)」")
    )
    if meeting_pairs:
        pp = "；".join(
            f"{p['pair'][0]}↔{p['pair'][1]}（{p['period']}）" for p in meeting_pairs
        )
        parts.append(f"已识别成对相遇：{pp}。")
    parallel = [c for c in concurrent if c["period"] in PARALLEL_PERIODS]
    if parallel:
        for c in parallel:
            exprs = "；".join(
                f"{n}：{('、'.join(x) if x else '（无）')}"
                for n, x in c["experiences"].items()
            )
            parts.append(f"【{c['period']}】同期进行：{exprs}。")
    else:
        parts.append("未检出明显的『相遇前/分离期』并行经历，请检查经历是否都落在相遇后。")
    return " ".join(parts)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Align character timelines (multi-character).")
    p.add_argument("--input", required=True, help="File with characters' experiences + meetings")
    p.add_argument("--out", default="parallel_timeline.json", help="Output JSON path")
    args = p.parse_args(argv)

    text = Path(args.input).read_text(encoding="utf-8")
    try:
        result = analyze(text)
    except ValueError as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 1
    Path(args.out).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("== 多角色并行经历对齐 ==")
    print("  " + result["summary"])
    print(f"  结果已写出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
