#!/usr/bin/env python3
"""Parse dropped story material into a structured fragment inventory.

Splits character settings + scattered scene fragments into discrete fragments,
extracts candidate character names and keywords, and writes a JSON inventory.
Pure standard library, offline, no network calls.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

STOPWORDS = set(
    "的 了 是 在 我 你 他 她 它 们 这 那 有 和 与 就 也 都 而 及 把 被 让 给 "
    "对 从 向 到 上 下 里 中 后 前 一个 没有 自己 什么 这个 那个 因为 所以 "
    "但是 如果 已经 可以 这样 那样 现在 知道 觉得 看着 起来 出来 一样 一直 "
    "还是 不是 就是 这么 那么 他们 我们 你们 一个 一样".split()
)

SCENE_MARKER = re.compile(
    r"^\s*(?:#{1,6}\s+|(场景|片段|镜头|fragment|scene|act|第[一二三四五六]幕))",
    re.IGNORECASE,
)
COLON_NAME = re.compile(r"([一-龥]{2,4})\s*：")


def read_corpus(path: Path) -> str:
    """Read a single file, or concatenate all .md/.txt files in a directory."""
    if path.is_dir():
        parts = []
        for f in sorted(path.rglob("*")):
            if f.suffix.lower() in (".md", ".txt", ".markdown"):
                parts.append(f.read_text(encoding="utf-8", errors="replace"))
        return "\n\n".join(parts)
    return path.read_text(encoding="utf-8", errors="replace")


def split_fragments(text: str) -> list[str]:
    """Split material into discrete fragments on blank lines / hr rules.

    ``re.split`` consumes the blank-line delimiter, so each non-empty block is
    already a self-contained fragment. Single-line markdown headings (section
    labels like ``# 角色设定``) are skipped rather than turned into empty
    fragments.
    """
    text = text.replace("\r\n", "\n")
    blocks = re.split(r"\n\s*\n|^\s*[-=*]{3,}\s*$", text, flags=re.MULTILINE)
    frags: list[str] = []
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        # Skip single-line markdown headings (section labels, not content)
        if "\n" not in b and re.match(r"^#{1,6}\s+\S", b):
            continue
        frags.append(b)
    return frags


def extract_keywords(text: str, n: int = 8) -> list[str]:
    pieces = re.split(r"[，。、！？；：“”‘’（）—…\s]+", text)
    tokens: list[str] = []
    for p in pieces:
        if re.fullmatch(r"[一-龥]{2,}", p) and p not in STOPWORDS:
            tokens.append(p)
        elif re.fullmatch(r"[A-Za-z]{3,}", p):
            tokens.append(p)
    return [w for w, _ in Counter(tokens).most_common(n)]


SETTING_HEADERS = re.compile(
    r"^#{1,6}\s*.*(?:角色|人物|设定|character|profile)", re.IGNORECASE
)
NON_NAME_BLACKLIST = set(
    "巨大痛苦 因为 所以 这时 此时 这里 那里 后来 突然 终于 毕竟 其实 当然 奇怪 意外 显然".split()
)


def detect_characters(text: str) -> list[str]:
    """Extract candidate character names.

    Prefers names declared under a character-setting section (a heading
    containing 角色/人物/设定). Falls back to a global scan, excluding obvious
    non-name phrases. Balances recall with a small blacklist of false positives.
    """
    lines = text.splitlines()
    region: list[str] = []
    in_region = False
    for ln in lines:
        if re.match(r"^#{1,6}\s", ln):
            in_region = bool(SETTING_HEADERS.match(ln))
            continue
        if in_region:
            region.append(ln)
    names: list[str] = []
    if region:
        for m in COLON_NAME.finditer("\n".join(region)):
            cand = m.group(1)
            if cand not in NON_NAME_BLACKLIST and cand not in names:
                names.append(cand)
    if not names:
        for m in COLON_NAME.finditer(text):
            cand = m.group(1)
            if cand not in NON_NAME_BLACKLIST and cand not in names:
                names.append(cand)
    return names


def parse_input(text: str, character_list: list[str] | None = None) -> dict:
    frags = split_fragments(text)
    if character_list is None:
        character_list = detect_characters(text)
    inventory = {"characters": character_list, "fragments": []}
    for i, f in enumerate(frags, start=1):
        lines = f.splitlines()
        first_line = lines[0].strip() if lines else ""
        title = (first_line[:30] + ("…" if len(first_line) > 30 else "")) or f"片段{i}"
        present = [c for c in character_list if c and c in f]
        inventory["fragments"].append(
            {
                "id": f"F{i:02d}",
                "title": title,
                "char_count": len(f),
                "keywords": extract_keywords(f),
                "characters": present,
                "text": f,
            }
        )
    inventory["fragment_count"] = len(inventory["fragments"])
    return inventory


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Parse story material into a fragment inventory.")
    p.add_argument("--input", required=True, help="Input .md/.txt file or directory")
    p.add_argument("--out", default="fragments.json", help="Output JSON path")
    p.add_argument(
        "--characters",
        default=None,
        help="Optional file listing one character name per line (overrides auto-detect)",
    )
    args = p.parse_args(argv)

    inp = Path(args.input)
    if not inp.exists():
        print(f"ERROR: input not found: {inp}", file=sys.stderr)
        return 1

    text = read_corpus(inp)
    char_list = None
    if args.characters and Path(args.characters).exists():
        char_list = [
            l.strip()
            for l in Path(args.characters).read_text(encoding="utf-8").splitlines()
            if l.strip()
        ]

    inv = parse_input(text, char_list)
    Path(args.out).write_text(
        json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Parsed {inv['fragment_count']} fragments; "
          f"{len(inv['characters'])} candidate characters.")
    print("Characters:", ", ".join(inv["characters"]) or "(none detected)")
    for f in inv["fragments"]:
        print(f"  {f['id']} [{f['char_count']}字] {f['title']}  人物={f['characters']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
