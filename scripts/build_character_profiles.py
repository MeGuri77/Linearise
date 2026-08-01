#!/usr/bin/env python3
"""Auto-build per-character profiles (a lore / "设定库") from a story text.

Original authors and OC (original-character) writers accumulate a tangle of
facts across many writing sessions: who likes what, what each character did,
when it happened. Re-reading the whole manuscript every time is impractical,
and inconsistencies ("吃书") creep in. This script extracts a structured,
reusable character档案 from the text so that *next* time the author writes,
every character's preferences, history and timeline are one glance away.

What it extracts per character
------------------------------
* identity   — first descriptive sentence (role / who they are)
* affiliations — organisations / factions co-mentioned with the character
* likes / dislikes / traits — heuristic affective & personality cues
* relationships — merged from an optional relationship-graph JSON
* timeline   — every event sentence mentioning the character, phase-tagged
                via ``timeline_core`` (so experiences sort into a real axis)

Reliability layer (added in v1.1)
---------------------------------
* ``confidence`` — per-field heuristic confidence (high / medium / low / none).
  The extraction is lexical and *proposes*; confidence tells the author which
  fields to review first. Low-confidence sections are dimmed in the renderer.
* ``sources`` — the source sentence(s) that produced each extracted item, so the
  author can verify provenance instead of trusting the guess blindly.
* ``user_overrides`` — a top-level, hand-editable layer. Values placed here are
  treated as authoritative and never overwritten by re-runs (see ``--overrides``
  / ``--merge``). This is what makes the codex *editable* and persistent.

Incremental update
------------------
Pass ``--merge <existing codex json>`` (or let ``run_pipeline`` do it) and the
new extraction is merged into the old one: user_overrides are preserved, and
old timeline events the new text no longer mentions are kept. This is the
mechanism behind "续写冲突自动标红 + 增量更新档案库".

Pure standard library, offline. The extraction is lexical and proposes; the
author (or the agent) reviews, corrects and enriches — the JSON is meant to be
a living document, not a one-shot guess.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timeline_core as tc  # noqa: E402

NAME = r"[一-龥]{1,6}"
SENT_SPLIT = re.compile(r"[。！？；\n]")
SPEAKER = re.compile(r"([一-龥]{2,4})(?:说|想|问|道|看|觉得|认为|告诉|回道|喊|低声)")
FREQ_TOKEN = re.compile(r"([一-龥]{2,4})")
STOP = set(
    "我们他们她们你我他她它们什么怎么为什么因为所以但是而且于是如果"
    "这个那个这些那些一个一些自己已经还是不是没有可以能够应该可能"
    "看着听着说着笑着哭着走着跑着想着知道觉得认为告诉回答问道"
    "的时候那一天那一年那个时候从小一直忽然突然慢慢渐渐终于"
    "母亲父亲家族集团科技公司股东儿子女儿"
    "一下头发他说她说我说你想知道什么这样那样只是可是"
)

# organisation / faction detectors — name part limited to 2-4 chars so we don't
# accidentally grab long descriptive phrases (e.g. "把角色A扫地出门的企业").
ORG_SUFFIX = (r"集团|科技|公司|企业|家族|帮派|门派|组织|学院|学校|军团|"
              r"商会|财团|世家|学生会|党派")
ORG_NAMED = re.compile(r"([一-龥]{2,4})(" + ORG_SUFFIX + r")")
# a name part containing any of these is a sentence-function / verb fragment,
# not a proper-noun organisation name (blocks "离开学院" / "说沧澜学院" etc.)
ORG_BAD = re.compile(
    r"[的\s是了把让给对在与从和及、，。；！？"
    r"离离开走说听看用做想想要被叫当成改派送托捎回出入起接任居隐谋建设开"
    r"将她他你我都这那一个有着又再也都很不没就过向被为比因虽但而乃]"
)
# explicit possessive / membership cues
ORG_VERB = re.compile(r"([一-龥]{2,4})(?:手下|麾下|效力|打工|任职|隶属)")

LIKE_RE = re.compile(r"(?:喜欢|最爱|钟爱|爱|嗜好|爱好|迷恋|痴迷)([^，。；！？\n]{1,14})")
DISLIKE_RE = re.compile(r"(?:讨厌|恨|厌恶|反感|怕|畏惧|忌惮|反感)([^，。；！？\n]{1,14})")
TRAIT_RE = re.compile(r"(?:性格|生性|为人|脾气|骨子里|本性)(?:是|比较|颇为|很)?([^，。；！？\n]{1,14})")

PHASE_SHORT = {
    "P0_前史(家变前)": "前史",
    "P1_成长期·依附": "成长期",
    "P2_独立·事业": "事业",
    "P3_重逢·纠缠": "重逢",
    "未定(需创作者/agent确认)": "未定",
}

# death / exit markers — used by diff_codex to flag alive/dead contradictions.
DEATH_RE = re.compile(r"(死|亡|殁|去世|牺牲|离世|入土|没了|不在人世)")


def _read(text: str) -> str:
    return text.replace("\r\n", "\n")


def detect_characters(text: str, seed: list[str] | None = None) -> list[str]:
    """Return a character name list: seed first, else speaker-based + frequency."""
    found: list[str] = []
    seen = set()

    def add(n):
        n = n.strip()
        if n and n not in seen and n not in STOP and 1 <= len(n) <= 4:
            seen.add(n)
            found.append(n)

    if seed:
        for n in seed:
            add(n)
        return found

    # speakers
    for m in SPEAKER.finditer(text):
        add(m.group(1))
    # frequency fallback
    counts: dict[str, int] = {}
    for m in FREQ_TOKEN.finditer(text):
        tok = m.group(1)
        if tok in STOP or len(tok) < 2:
            continue
        counts[tok] = counts.get(tok, 0) + 1
    for tok, c in sorted(counts.items(), key=lambda kv: -kv[1]):
        if c >= 3:
            add(tok)
    return found


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def _first_identity(name: str, sents: list[str]) -> tuple[str, str]:
    role_hit = None
    first_hit = None
    pat = re.compile(re.escape(name) + r".{0,6}(?:是|叫|为|乃|，.{0,4}是)")
    for s in sents:
        if name in s:
            if first_hit is None:
                first_hit = s
            if role_hit is None and pat.search(s):
                role_hit = s
    base = role_hit or first_hit or ""
    return base[:80], (role_hit or "")


def _extract_affiliations(name: str, sents: list[str]) -> tuple[list[str], list[str]]:
    affs: list[str] = []
    sources: list[str] = []
    seen = set()
    for s in sents:
        if name not in s:
            continue
        for m in ORG_NAMED.finditer(s):
            org = m.group(0)
            nm = m.group(1)
            # reject if the captured name part is a function-word fragment
            if ORG_BAD.search(nm) or nm in STOP or len(nm) < 2:
                continue
            if org not in seen:
                seen.add(org)
                affs.append(org)
                sources.append(s[:80])
        for m in ORG_VERB.finditer(s):
            org = m.group(1)
            if org and org not in seen and org not in STOP and not ORG_BAD.search(org):
                # only treat as org if an org keyword also appears nearby
                if re.search(ORG_SUFFIX, s):
                    if org not in seen:
                        seen.add(org)
                        affs.append(org)
                        sources.append(s[:80])
    return affs, sources


def _attribute_subjects(chars: list[str], sents: list[str]) -> list[str | None]:
    """Map each sentence to the character it is *about*.

    Chinese prose often drops the name after first mention and uses 她/他. We
    keep the last name-mentioned character as the implicit subject so that later
    pronoun sentences are still attributed correctly (otherwise 性格/喜好/时间轴
    lose every pronoun sentence). A sentence that names a character resets the
    subject; **when several characters are named in one sentence, the one that
    appears *earliest* is treated as the subject** (not the first in the char
    list). An unrelated sentence with no pronoun clears the subject.
    """
    subj: list[str | None] = []
    current: str | None = None
    for s in sents:
        best: str | None = None
        best_pos: int | None = None
        for c in chars:
            i = s.find(c)
            if i != -1 and (best_pos is None or i < best_pos):
                best_pos = i
                best = c
        if best:
            current = best
            subj.append(best)
        elif ("她" in s) or ("他" in s):
            subj.append(current)  # pronoun continues previous subject
        else:
            current = None
            subj.append(None)
    return subj


def _extract_affect(chars: list[str], sents: list[str],
                    subj: list[str | None]) \
        -> dict[str, tuple[list[str], list[str], list[str], list[str], list[str], list[str]]]:
    out: dict = {c: ([], [], [], [], [], []) for c in chars}
    for s, who in zip(sents, subj):
        if not who:
            continue
        likes, dislikes, traits, lsrc, dsrc, tsrc = out[who]
        for m in LIKE_RE.finditer(s):
            v = m.group(1).strip("，。；！？、的是的了")
            if v and len(v) <= 12 and v not in likes:
                likes.append(v)
                lsrc.append(s[:80])
        for m in DISLIKE_RE.finditer(s):
            v = m.group(1).strip("，。；！？、的是的了")
            if v and len(v) <= 12 and v not in dislikes:
                dislikes.append(v)
                dsrc.append(s[:80])
        for m in TRAIT_RE.finditer(s):
            v = m.group(1).strip("，。；！？、的是的了")
            if v and len(v) <= 12 and v not in traits:
                traits.append(v)
                tsrc.append(s[:80])
    return out


def _build_timeline(chars: list[str], sents: list[str],
                    subj: list[str | None]) -> dict[str, list[dict]]:
    events: dict[str, list[dict]] = {c: [] for c in chars}
    seen_text: dict[str, set] = {c: set() for c in chars}
    for idx, (s, who) in enumerate(zip(sents, subj)):
        if not who:
            continue
        clean = s[:120]
        if clean in seen_text[who]:
            continue
        seen_text[who].add(clean)
        cls = tc.classify(s)
        anchor = ""
        if cls["evidence"] and cls["evidence"] != ["[手动标注]"]:
            anchor = cls["evidence"][0]
        events[who].append({
            "phase": cls["primary_phase"],
            "anchor": anchor,
            "text": clean,
            "order": idx,
            "confidence": cls["confidence"],
            "inferred": cls["inferred"],
        })
    for c in chars:
        evs = events[c]
        evs.sort(key=lambda e: (tc.phase_index(e["phase"]), e["order"]))
        for e in evs:
            e["phase_short"] = PHASE_SHORT.get(e["phase"], "未定")
            del e["order"]
    return events


def _relationships_from_graph(name: str, graph: dict | None) -> list[dict]:
    if not graph:
        return []
    out = []
    for e in graph.get("edges", []):
        if e["source"] == name:
            out.append({"with": e["target"], "type": e["type"], "directed": e["directed"],
                        "role": e.get("role"), "summary": e.get("summary"),
                        "dir": "out"})
        elif e["target"] == name:
            out.append({"with": e["source"], "type": e["type"], "directed": e["directed"],
                        "role": e.get("role"), "summary": e.get("summary"),
                        "dir": "in"})
    # dedupe by (with, type)
    seen = set()
    uniq = []
    for r in out:
        k = (r["with"], r["type"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def _frac_anchored(timeline: list[dict]) -> float:
    if not timeline:
        return 0.0
    hi = sum(1 for e in timeline if e.get("confidence") == "high")
    return round(hi / len(timeline), 2)


def _merge_into(profiles: dict[str, dict], existing: dict,
                overrides: dict | None) -> tuple[dict, dict]:
    """Apply user_overrides (from existing codex and/or a separate file) and
    merge old timeline events the new text no longer mentions.

    Returns (profiles, effective_overrides).
    """
    user_overrides: dict = {}
    if existing:
        user_overrides.update(existing.get("user_overrides", {}) or {})
    if overrides:
        user_overrides.update(overrides)

    ov_fields = ("identity", "affiliations", "likes", "dislikes", "traits")
    for name, prof in profiles.items():
        ov = user_overrides.get(name)
        if not ov:
            continue
        for k in ov_fields:
            if k in ov and ov[k] not in (None, [], ""):
                prof[k] = ov[k]
                prof.setdefault("confidence", {})[k] = "high"  # user-confirmed

    # merge timelines: keep old events absent from the new extraction
    old_chars = (existing or {}).get("characters", {})
    for name, oldprof in old_chars.items():
        if name in profiles:
            seen_texts = {e["text"] for e in profiles[name]["timeline"]}
            for e in oldprof.get("timeline", []):
                if e.get("text") not in seen_texts:
                    profiles[name]["timeline"].append(e)
                    seen_texts.add(e["text"])
            profiles[name]["timeline"].sort(
                key=lambda e: (tc.phase_index(e.get("phase", "未定(需创作者/agent确认)")),
                               e.get("order", 0))
            )
        else:
            # character no longer detected in the new text — preserve it
            profiles[name] = oldprof

    for name, prof in profiles.items():
        prof.setdefault("confidence", {})["timeline_anchored"] = _frac_anchored(
            prof["timeline"]
        )
    return profiles, user_overrides


def build(text: str, characters: list[str] | None = None,
          graph: dict | None = None, source: str = "story",
          existing: dict | None = None, overrides: dict | None = None) -> dict:
    text = _read(text)
    chars = detect_characters(text, characters) if characters else detect_characters(text)
    sents = _sentences(text)
    subj = _attribute_subjects(chars, sents)
    affect_map = _extract_affect(chars, sents, subj)
    timeline_map = _build_timeline(chars, sents, subj)

    profiles: dict[str, dict] = {}
    total_events = 0
    for name in chars:
        identity, id_src = _first_identity(name, sents)
        affs, aff_src = _extract_affiliations(name, sents)
        likes, dislikes, traits, lsrc, dsrc, tsrc = affect_map[name]
        timeline = timeline_map[name]
        rels = _relationships_from_graph(name, graph)
        total_events += len(timeline)
        conf = {
            "identity": "high" if id_src else "low",
            "affiliations": "low" if affs else "none",  # regex heuristic, often noisy
            "likes": "medium" if likes else "none",
            "dislikes": "medium" if dislikes else "none",
            "traits": "medium" if traits else "none",
            "timeline_anchored": _frac_anchored(timeline),
        }
        profiles[name] = {
            "identity": identity,
            "affiliations": affs,
            "likes": likes,
            "dislikes": dislikes,
            "traits": traits,
            "relationships": rels,
            "timeline": timeline,
            "confidence": conf,
            "sources": {
                "identity": id_src,
                "affiliations": aff_src,
                "likes": lsrc,
                "dislikes": dsrc,
                "traits": tsrc,
            },
        }

    profiles, user_overrides = _merge_into(profiles, existing, overrides)

    return {
        "meta": {
            "source": source,
            "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
            "character_count": len(profiles),
            "event_count": total_events,
            "note": ("本档案由 skill 自动从故事文本提取，并标注了置信度与原文来源；"
                     "建议作者人工复核低置信字段，并将确认值写入 user_overrides，"
                     "作为防止吃书（设定前后矛盾）的设定库。"),
        },
        "user_overrides": user_overrides,
        "characters": profiles,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Auto-build character profiles / lore DB from a story.")
    p.add_argument("--input", required=True, help="Story .md/.txt file")
    p.add_argument("--out", default="character_profiles.json", help="Output JSON path")
    p.add_argument("--characters", default=None,
                   help="Optional comma-separated seed list of character names")
    p.add_argument("--graph", default=None,
                   help="Optional relationship-graph JSON to merge relationships")
    p.add_argument("--merge", default=None,
                   help="Optional existing codex JSON to incrementally merge into")
    p.add_argument("--overrides", default=None,
                   help="Optional user_overrides JSON ({character:{field:value}}) to apply")
    args = p.parse_args(argv)

    text = Path(args.input).read_text(encoding="utf-8")
    seed = [c.strip() for c in args.characters.split(",")] if args.characters else None
    graph = None
    if args.graph:
        graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    existing = None
    if args.merge:
        existing = json.loads(Path(args.merge).read_text(encoding="utf-8"))
    overrides = None
    if args.overrides:
        overrides = json.loads(Path(args.overrides).read_text(encoding="utf-8"))

    result = build(text, seed, graph, source=args.input,
                   existing=existing, overrides=overrides)

    Path(args.out).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("== 角色档案（防吃书设定库）==")
    print(f"  角色数={result['meta']['character_count']}，经历事件数={result['meta']['event_count']}")
    for n, prof in result["characters"].items():
        c = prof["confidence"]
        print(f"  · {n}：身份{_c(c['identity'])}｜阵营{len(prof['affiliations'])}｜"
              f"喜好{len(prof['likes'])}｜性格{len(prof['traits'])}｜"
              f"关系{len(prof['relationships'])}｜时间轴{len(prof['timeline'])}条"
              f"（锚定率{c['timeline_anchored']}）")
    if result["user_overrides"]:
        print(f"  已应用 user_overrides：{', '.join(result['user_overrides'])}")
    print(f"  已写出：{args.out}")
    return 0


def _c(level: str) -> str:
    return {"high": "✓高", "medium": "≈中", "low": "⚠低", "none": "—无"}.get(level, level)


if __name__ == "__main__":
    raise SystemExit(main())
