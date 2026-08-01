#!/usr/bin/env python3
"""Build a character relationship network from natural-language statements.

Creators often hold a tangle of "A 认识 B, B 认识 C, A 是 C 的仇人 …" in their
head but cannot *see* the web. This script turns those statements into a graph:

    nodes   = unique character names
    edges   = (source, target, type, role?, directed?)

Supported relationship utterances (Chinese):
    认识 / 知道      A认识B、A认识B和C        -> 认识 (无向)
    亲属              A是B的父亲/母亲/…       -> 亲属 (有向, 带角色)
    上下级            A是B的下属/老板；A为B效力 -> 上下级 (有向)
    仇敌              A是B的仇人；A恨B         -> 仇敌 (有向)
    恋人              A是B的恋人；A和B相爱      -> 恋人 (无向)
    师徒              A是B的师父；A教B          -> 师徒 (有向)
    朋友              A是B的朋友；A和B是朋友    -> 朋友 (无向)

Output: node list, edge list, a plain-text adjacency table, and a Mermaid
diagram string (``graph LR``) that renders in most Markdown viewers.

Pure standard library, offline. No NLP model — relationship triples are
extracted directly from the utterance patterns, so names come from the
captured subject/object and no fragile name recognition is needed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

NAME = r"([一-龥]{1,6})"
SEP = r"[、，,与和及\s]+"

# (compiled regex, relation_type, directed, role_group_or_None)
PATTERNS = [
    # 认识 / 知道 (one subject, possibly several objects)
    (re.compile(NAME + r"(?:认识|知道|认得)([一-龥、，,与和及\s]+)"), "认识", False, None),
    # 亲属
    (re.compile(NAME + r"是" + NAME + r"的(父亲|母亲|儿子|女儿|哥哥|弟弟|姐姐|妹妹|"
                r"丈夫|妻子|老婆|老公|养父|养母|祖父|祖母|外公|外婆|儿媳|女婿)"),
     "亲属", True, 3),
    # 上下级
    (re.compile(NAME + r"是" + NAME + r"的(下属|上司|老板|领导|雇主|手下)"), "上下级", True, 3),
    (re.compile(NAME + r"为" + NAME + r"(?:效力|工作)"), "上下级", True, None),
    (re.compile(NAME + r"在" + NAME + r"(?:手下|麾下)"), "上下级", True, None),
    # 仇敌
    (re.compile(NAME + r"是" + NAME + r"的(敌人|仇人|仇敌)"), "仇敌", True, None),
    (re.compile(NAME + r"(?:恨|仇视|厌恶)" + NAME), "仇敌", True, None),
    (re.compile(NAME + r"与" + NAME + r"(?:敌对|结仇|为敌)"), "仇敌", True, None),
    # 恋人
    (re.compile(NAME + r"是" + NAME + r"的(恋人|爱人|情人|对象|伴侣|妻子|丈夫)"), "恋人", False, None),
    (re.compile(NAME + r"和" + NAME + r"(?:相爱|在一起|有染|相恋|暧昧)"), "恋人", False, None),
    # 师徒
    (re.compile(NAME + r"是" + NAME + r"的(老师|师父|师傅)"), "师徒", True, None),
    (re.compile(NAME + r"教" + NAME), "师徒", True, None),
    # 朋友
    (re.compile(NAME + r"是" + NAME + r"的朋友"), "朋友", False, None),
    (re.compile(NAME + r"和" + NAME + r"是朋友"), "朋友", False, None),
]

TYPE_CN = {
    "认识": "认识",
    "亲属": "亲属",
    "上下级": "上下级",
    "仇敌": "仇敌",
    "恋人": "恋人",
    "师徒": "师徒",
    "朋友": "朋友",
    "同框": "同框",
}


def _clean(name: str) -> str:
    return name.strip(" （）()　").strip()


def detect_characters(text: str, seed: list[str] | None = None) -> list[str]:
    """Auto-detect character names: seed first, else speaker-based + frequency."""
    found: list[str] = []
    seen: set[str] = set()
    STOP_LOCAL = set(
        "我们他们她们你我他她它们什么怎么为什么因为所以但是而且于是如果"
        "这个那个这些那些一个一些自己已经还是不是没有可以能够应该可能"
    )

    def add(n):
        n = _clean(n)
        if n and n not in seen and n not in STOP_LOCAL and 1 <= len(n) <= 4:
            seen.add(n)
            found.append(n)

    if seed:
        for n in seed:
            add(n)
        return found

    SPEAKER = re.compile(r"([一-龥]{2,4})(?:说|想|问|道|看|觉得|认为|告诉|回道)")
    FREQ = re.compile(r"([一-龥]{2,4})")
    for m in SPEAKER.finditer(text):
        add(m.group(1))
    counts: dict[str, int] = {}
    for m in FREQ.finditer(text):
        tok = m.group(1)
        if tok in STOP_LOCAL or len(tok) < 2:
            continue
        counts[tok] = counts.get(tok, 0) + 1
    for tok, c in sorted(counts.items(), key=lambda kv: -kv[1]):
        if c >= 3:
            add(tok)
    return found


def _split_objects(raw: str) -> list[str]:
    return [_clean(o) for o in re.split(SEP, raw) if _clean(o)]


def build(text: str) -> dict:
    nodes: set[str] = set()
    edges: list[dict] = []
    seen: set[tuple] = set()

    def add_edge(a, b, rtype, directed, role=None):
        a, b = _clean(a), _clean(b)
        if not a or not b or a == b:
            return
        nodes.add(a)
        nodes.add(b)
        if directed:
            key = (a, b, rtype)
        else:
            key = (frozenset((a, b)), rtype)
        if key in seen:
            return
        seen.add(key)
        edges.append({
            "source": a, "target": b, "type": rtype,
            "role": role, "directed": directed,
        })

    sentences = re.split(r"[。；！？\n]", text)
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        for rx, rtype, directed, role_grp in PATTERNS:
            for m in rx.finditer(sent):
                if rtype == "认识":
                    subj = _clean(m.group(1))
                    for obj in _split_objects(m.group(2)):
                        add_edge(subj, obj, "认识", False)
                elif role_grp:
                    a, b = _clean(m.group(1)), _clean(m.group(2))
                    role = m.group(role_grp) if role_grp else None
                    add_edge(a, b, rtype, directed, role)
                else:
                    a, b = _clean(m.group(1)), _clean(m.group(2))
                    add_edge(a, b, rtype, directed)

    adjacency = _adjacency(nodes, edges)
    mermaid = _mermaid(nodes, edges)
    summary = _summary(nodes, edges)
    return {
        "nodes": sorted(nodes),
        "edges": edges,
        "adjacency": adjacency,
        "mermaid": mermaid,
        "summary": summary,
    }


def _adjacency(nodes, edges) -> dict:
    adj: dict[str, list[dict]] = {n: [] for n in nodes}
    for e in edges:
        label = e["role"] or TYPE_CN[e["type"]]
        if e["directed"]:
            adj[e["source"]].append({"to": e["target"], "rel": label, "dir": "->"})
            adj[e["target"]].append({"to": e["source"], "rel": label, "dir": "<-"})
        else:
            adj[e["source"]].append({"to": e["target"], "rel": label, "dir": "--"})
            adj[e["target"]].append({"to": e["source"], "rel": label, "dir": "--"})
    return adj


def _mermaid(nodes, edges) -> str:
    lines = ["graph LR"]
    for n in sorted(nodes):
        lines.append(f"    {n}[{n}]")
    for e in edges:
        label = e["role"] or TYPE_CN[e["type"]]
        if e["directed"]:
            lines.append(f"    {e['source']} -- {label} --> {e['target']}")
        else:
            lines.append(f"    {e['source']} ---|{label}| {e['target']}")
    return "\n".join(lines)


def _summary(nodes, edges) -> str:
    if not edges:
        return ("未解析到任何关系。请使用如『角色A认识角色B』『角色B是角色C的下属』"
                "『角色A是角色C的仇人』『角色A和角色B相爱』这样的句式。")
    parts = [f"共 {len(nodes)} 个角色、{len(edges)} 条关系。"]
    # key relationships
    for e in edges:
        label = e["role"] or TYPE_CN[e["type"]]
        arrow = "→" if e["directed"] else "—"
        parts.append(f"{e['source']} {arrow}{label}{arrow} {e['target']}")
    return " ".join(parts)


# --- prose mode: auto-build from a free-form story -------------------------
# relation verbs that, when two known characters share a sentence, imply a
# typed edge (directed A->B if the verb sits between them in that order).
PROSE_REL = [
    (re.compile(NAME + r"(?:恨|仇视|厌恶|记恨)" + NAME), "仇敌", True),
    (re.compile(NAME + r"(?:爱|喜欢|迷恋|痴迷)" + NAME), "恋人", False),
    (re.compile(NAME + r"和" + NAME + r"(?:相爱|在一起|相恋|有染|暧昧)"), "恋人", False),
    (re.compile(NAME + r"是" + NAME + r"的(父亲|母亲|儿子|女儿|哥哥|弟弟|姐姐|妹妹|"
                r"丈夫|妻子|老婆|老公|养父|养母)"), "亲属", True),
    (re.compile(NAME + r"是" + NAME + r"的(下属|上司|老板|领导|雇主|手下)"), "上下级", True),
    (re.compile(NAME + r"教" + NAME), "师徒", True),
    (re.compile(NAME + r"是" + NAME + r"的(老师|师父|师傅)"), "师徒", True),
    (re.compile(NAME + r"是" + NAME + r"的朋友"), "朋友", False),
    (re.compile(NAME + r"和" + NAME + r"是朋友"), "朋友", False),
    (re.compile(NAME + r"认识" + NAME), "认识", False),
]


def build_from_prose(text: str, characters: list[str] | None = None) -> dict:
    """Auto-extract a relationship graph from a free-form story.

    Pairs of characters that co-occur in the same sentence get an edge: a
    typed edge when a relation verb is detected, otherwise a neutral 同框
    (co-appearance) edge so the web is still visible. Names are taken from
    ``characters`` when provided, else auto-detected (see detect_characters).
    """
    text = text.replace("\r\n", "\n")
    names = detect_characters(text, characters) if characters else detect_characters(text)
    name_set = set(names)

    nodes: set[str] = set(names)
    edges: list[dict] = []
    seen: set[tuple] = set()

    def add_edge(a, b, rtype, directed, role=None, via="共现"):
        a, b = _clean(a), _clean(b)
        if not a or not b or a == b or a not in name_set or b not in name_set:
            return
        nodes.add(a)
        nodes.add(b)
        key = (frozenset((a, b)), rtype) if not directed else (a, b, rtype)
        if key in seen:
            return
        seen.add(key)
        edges.append({"source": a, "target": b, "type": rtype,
                      "role": role, "directed": directed, "via": via})

    sents = re.split(r"[。；！？\n]", text)
    for sent in sents:
        sent = sent.strip()
        if not sent:
            continue
        present = [n for n in names if n in sent]
        if len(present) < 2:
            continue
        # typed relation detection
        typed = False
        for rx, rtype, directed in PROSE_REL:
            for m in rx.finditer(sent):
                a, b = _clean(m.group(1)), _clean(m.group(2))
                if a in name_set and b in name_set and a != b:
                    role = m.group(3) if m.lastindex and m.lastindex >= 3 else None
                    add_edge(a, b, rtype, directed, role, via="关系动词")
                    typed = True
        if typed:
            continue
        # otherwise: every co-present pair gets a neutral 同框 edge
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                add_edge(present[i], present[j], "同框", False, via="共现")

    adjacency = _adjacency(nodes, edges)
    mermaid = _mermaid(nodes, edges)
    summary = _summary(nodes, edges)
    return {
        "nodes": sorted(nodes),
        "edges": edges,
        "adjacency": adjacency,
        "mermaid": mermaid,
        "summary": summary,
        "mode": "prose-auto",
    }



def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Build a character relationship graph.")
    p.add_argument("--input", required=True, help="File with relationship statements OR a story")
    p.add_argument("--out", default="relationship_graph.json", help="Output JSON path")
    p.add_argument("--prose", action="store_true",
                   help="Auto-extract from a free-form story (co-occurrence + relation verbs)")
    p.add_argument("--characters", default=None,
                   help="Optional comma-separated seed list of character names (for --prose)")
    args = p.parse_args(argv)

    text = Path(args.input).read_text(encoding="utf-8")
    if args.prose:
        seed = [c.strip() for c in args.characters.split(",")] if args.characters else None
        result = build_from_prose(text, seed)
        mode = "（正文自动提取）"
    else:
        result = build(text)
        mode = ""
    Path(args.out).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("== 角色关系网" + mode + " ==")
    print("  " + result["summary"])
    if not args.prose:
        print("  Mermaid 图：")
        for line in result["mermaid"].splitlines():
            print("    " + line)
    print(f"  结果已写出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
