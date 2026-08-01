#!/usr/bin/env python3
"""Detect continuity conflicts between an existing codex and new writing.

This is the operational half of "防吃书 (canon drift)": the codex
(``character_profiles.json``) is the single source of truth for established
facts; as the author keeps writing, new chapters can silently contradict what
was already locked in. This script:

  1. re-extracts profiles from the *new* chapter(s) (fresh, so we see what the
     new text *asserts* on its own);
  2. compares them against the existing codex and flags **hard conflicts**
     (e.g. a character who was dead is now acting alive; a stated like is now a
     stated dislike; a 恋人 pair is now 仇敌) and **review-required** mismatches
     (e.g. affiliation seems to have shifted);
  3. writes an **incrementally merged** codex (old events + new events, user
     overrides preserved) so the设定库 keeps growing with the manuscript;
  4. renders a standalone ``continuity_report.html`` listing every conflict in
     red/amber with its evidence.

Pure standard library, offline.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_character_profiles as bcp  # noqa: E402

# relationship types that contradict each other when both asserted for one pair.
# 上下级/师徒 -> 仇敌 are dramatic reversals worth flagging as hard conflicts.
OPPOSE = {
    "恋人": {"仇敌", "敌人", "未明"},
    "朋友": {"仇敌", "敌人"},
    "仇敌": {"恋人", "朋友", "上下级", "师徒"},
    "亲属": set(),
    "上下级": {"仇敌"},
    "师徒": {"仇敌"},
    "认识": set(),
    "同框": set(),
    "未明": set(),
}

DEATH_RE = re.compile(r"(死|亡|殁|去世|牺牲|离世|入土|没了|不在人世|饮弹|自尽|跳楼)")


def _norm(x: str) -> str:
    return x.strip(" ，。；！？、的是的了").lower()


def _rel_index(prof: dict) -> dict[tuple[str, str], str]:
    """(other, type) -> type (directed loose)."""
    idx: dict[tuple[str, str], str] = {}
    for r in prof.get("relationships", []):
        other = r.get("with")
        rtype = r.get("type")
        if other and rtype:
            idx[(other, rtype)] = rtype
    return idx


def diff_codex(existing: dict, new_text: str, characters=None,
               graph=None) -> dict:
    """Return {conflicts, merged_codex, summary}."""
    new_profiles = bcp.build(new_text, characters, graph, source="new-chapter")

    conflicts: list[dict] = []
    old_chars = existing.get("characters", {})
    new_chars = new_profiles["characters"]

    for name, new_prof in new_chars.items():
        old_prof = old_chars.get(name)
        if not old_prof:
            continue  # brand-new character, nothing to contradict

        # 1) likes vs dislikes reversal
        # NOTE: use substring containment (not set membership) so that a new
        # '泡茶' still matches an old '安静地泡茶'.
        old_likes = {_norm(x) for x in old_prof.get("likes", [])}
        old_dis = {_norm(x) for x in old_prof.get("dislikes", [])}
        new_likes = {_norm(x) for x in new_prof.get("likes", [])}
        new_dis = {_norm(x) for x in new_prof.get("dislikes", [])}
        for x in new_likes:
            if x and any(x in item for item in old_dis):
                conflicts.append(_mk(name, "喜好/厌恶", "conflict",
                                     f"旧档案记为『讨厌·{x}』，新章节却写『喜欢·{x}』",
                                     "、".join(old_dis), x))
        for x in new_dis:
            if x and any(x in item for item in old_likes):
                conflicts.append(_mk(name, "喜好/厌恶", "conflict",
                                     f"旧档案记为『喜欢·{x}』，新章节却写『讨厌·{x}』",
                                     "、".join(old_likes), x))

        # 2) relationship reversal
        old_rel = _rel_index(old_prof)
        new_rel = _rel_index(new_prof)
        for (other, ntype), _ in new_rel.items():
            for (other2, otype), _ in old_rel.items():
                if other2 != other:
                    continue
                if otype in OPPOSE.get(ntype, set()) or ntype in OPPOSE.get(otype, set()):
                    conflicts.append(_mk(
                        name, "关系", "conflict",
                        f"与「{other}」的关系：旧档案为『{otype}』，新章节却出现『{ntype}』",
                        f"{name}—{otype}—{other}", f"{name}—{ntype}—{other}"))

        # 3) alive / dead contradiction
        old_dead = any(DEATH_RE.search(e.get("text", "")) for e in old_prof.get("timeline", []))
        new_dead = any(DEATH_RE.search(e.get("text", "")) for e in new_prof.get("timeline", []))
        new_alive = any(len(e.get("text", "")) > 0 for e in new_prof.get("timeline", []))
        # previously marked dead, now re-appears and is NOT being re-killed
        # (subject attribution already means the new sentence is *about* them).
        if old_dead and new_alive and not new_dead:
            conflicts.append(_mk(
                name, "生死状态", "conflict",
                "旧档案时间轴含死亡/离世线索，新章节却让该角色继续出现（未再次声明死亡）",
                "已死亡/离世", "新章节仍在出现"))

        # 4) affiliation shift (review, not hard conflict)
        old_aff = set(old_prof.get("affiliations", []))
        new_aff = set(new_prof.get("affiliations", []))
        if old_aff and new_aff and not (old_aff & new_aff):
            # only flag if old affiliation is *explicitly* left / betrayed
            shift_kw = re.compile(r"(离开|退出|背叛|脱离|反出|抛弃|不再是).{0,6}"
                                  r"(" + "|".join(re.escape(a) for a in old_aff) + r")")
            if any(shift_kw.search(e.get("text", "")) for e in new_prof.get("timeline", [])):
                conflicts.append(_mk(
                    name, "阵营/归属", "review",
                    f"旧档案归属『{('、'.join(old_aff))}』，新章节出现脱离/背叛该阵营的线索，"
                    f"新阵营『{('、'.join(new_aff))}』",
                    "、".join(old_aff), "、".join(new_aff)))

    # incremental merge: build merged codex from the SAME new text, carrying the
    # old codex as `existing` so overrides persist and old events are kept.
    merged = bcp.build(new_text, characters, graph, source="merged",
                       existing=existing)

    # attach conflict count to merged meta
    merged["meta"]["conflict_count"] = len(conflicts)
    merged["meta"]["has_conflict"] = any(c["severity"] == "conflict" for c in conflicts)

    n_conf = sum(1 for c in conflicts if c["severity"] == "conflict")
    n_rev = sum(1 for c in conflicts if c["severity"] == "review")
    summary = (f"比对完成：检出硬冲突 {n_conf} 处、需复核 {n_rev} 处。"
               if (n_conf or n_rev) else
               "比对完成：未检出明显的设定冲突，可放心增量合并。")
    return {"conflicts": conflicts, "merged_codex": merged, "summary": summary}


def _mk(character, field, severity, detail, existing, new) -> dict:
    return {
        "character": character,
        "field": field,
        "severity": severity,
        "detail": detail,
        "existing": existing,
        "new": new,
    }


def render_report(conflicts: list[dict], summary: str, out_path: Path) -> None:
    rows = []
    for c in conflicts:
        cls = "conflict" if c["severity"] == "conflict" else "review"
        tag = "硬冲突" if c["severity"] == "conflict" else "需复核"
        rows.append(
            f'<div class="row {cls}"><div class="tag">{tag}</div>'
            f'<div class="who"><b>{c["character"]}</b> · {c["field"]}</div>'
            f'<div class="detail">{c["detail"]}</div>'
            f'<div class="ev"><span class="old">旧：{_esc(str(c["existing"]))}</span>'
            f'<span class="arrow">→</span>'
            f'<span class="new">新：{_esc(str(c["new"]))}</span></div></div>'
        )
    body = "\n".join(rows) if rows else '<div class="clean">✓ 未检出设定冲突。</div>'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>续写一致性报告 · Continuity Report</title>
<style>
  :root{{--bg:#0b0f1a;--panel:#121a2c;--ink:#e8eefc;--dim:#9aa7b5;--red:#ff5d6c;--amber:#ffb454;--green:#6ee7a8;}}
  *{{box-sizing:border-box;}}
  body{{margin:0;background:var(--bg);color:var(--ink);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;padding:24px;line-height:1.6;}}
  h1{{font-size:19px;letter-spacing:1px;margin:0 0 4px;}}
  .sub{{color:var(--dim);font-size:13px;margin-bottom:18px;}}
  .sum{{background:var(--panel);border:1px solid rgba(255,255,255,.08);border-radius:10px;padding:14px 16px;margin-bottom:18px;font-size:14px;}}
  .row{{background:var(--panel);border-left:4px solid var(--red);border-radius:8px;padding:12px 14px;margin-bottom:11px;}}
  .row.review{{border-left-color:var(--amber);}}
  .row .tag{{display:inline-block;font-size:11px;font-weight:700;padding:2px 9px;border-radius:6px;margin-bottom:6px;}}
  .row.conflict .tag{{background:var(--red);color:#1a0608;}}
  .row.review .tag{{background:var(--amber);color:#1a1206;}}
  .who{{font-size:15px;margin-bottom:4px;}}
  .detail{{font-size:13.5px;color:#d6deec;margin-bottom:6px;}}
  .ev{{font-size:12.5px;color:var(--dim);}}
  .ev .old{{color:#ffb4b4;}} .ev .new{{color:#a8f0c8;}} .ev .arrow{{margin:0 8px;}}
  .clean{{background:var(--panel);border:1px solid rgba(110,231,168,.3);border-radius:8px;padding:16px;color:var(--green);}}
</style></head><body>
<h1>续写一致性报告（防吃书）</h1>
<div class="sub">将新章节与既有设定库（character_profiles.json）比对，标红真正矛盾、标黄需人工复核。</div>
<div class="sum">{_esc(summary)}</div>
{body}
</body></html>"""
    out_path.write_text(html, encoding="utf-8")


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Detect continuity conflicts vs an existing codex.")
    p.add_argument("--codex", required=True, help="Existing character_profiles.json")
    p.add_argument("--new-chapter", required=True, help="New chapter(s) text file")
    p.add_argument("--characters", default=None, help="Optional seed character names")
    p.add_argument("--graph", default=None, help="Optional relationship-graph JSON")
    p.add_argument("--out", default="character_profiles.json",
                   help="Merged codex output path (incremental update)")
    p.add_argument("--report", default="continuity_report.html",
                   help="Continuity report HTML output path")
    args = p.parse_args(argv)

    existing = json.loads(Path(args.codex).read_text(encoding="utf-8"))
    new_text = Path(args.new_chapter).read_text(encoding="utf-8")
    seed = [c.strip() for c in args.characters.split(",")] if args.characters else None
    graph = None
    if args.graph:
        graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))

    result = diff_codex(existing, new_text, seed, graph)
    conflicts = result["conflicts"]
    merged = result["merged_codex"]

    Path(args.out).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    render_report(conflicts, result["summary"], Path(args.report))

    print("== 续写一致性检测（防吃书）==")
    print("  " + result["summary"])
    for c in conflicts:
        mark = "🔴冲突" if c["severity"] == "conflict" else "🟠复核"
        print(f"  {mark} {c['character']}·{c['field']}：{c['detail']}")
    print(f"  增量合并档案已写出：{args.out}")
    print(f"  一致性报告已写出：{args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
