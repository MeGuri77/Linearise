# 角色档案库（防吃书设定库）· 第 0.9 步

原创作者与 OC（原创角色）作者最头疼的事之一：写了一大堆，回头发现某角色“喜欢什么、
做过什么、哪年发生了什么”前后对不上——“吃书”。本步骤把故事正文变成一份**可长期
复用的角色设定库**，让下次动笔前扫一眼就清楚。

## 它能产出什么

对故事里**每个角色**自动抽取：

| 字段 | 含义 | 提取方式 |
|------|------|----------|
| `identity` | 身份 / 一句话简介 | 首个含该角色且带“是/叫/为”的描述句 |
| `affiliations` | 阵营 / 归属组织 | 与角色同句出现的 `X集团 / X科技 / X家族…` 等 |
| `likes` / `dislikes` / `traits` | 喜好 · 性格 | 含角色的句子中匹配“喜欢/爱/讨厌/恨/性格…”等线索 |
| `relationships` | 关系网 | 并入关系网 JSON 的邻接（谁↔谁，什么关系） |
| `timeline` | **经历时间轴** | 每个提到该角色的事件句，用 `timeline_core` 分前史/成长期/事业/重逢 排序 |

并渲染成 `character_codex.html`：3D 星图 + 点击角色弹出上述档案（含时间轴），
点击相连角色时面板顶部还会先展示“与中心角色的关系 + 二人之间的故事”。

## 一键流程（推荐）

```bash
python3 scripts/run_pipeline.py --input <故事.md> --codex \
    --characters "角色A,角色B,角色C,角色D" --out STORY_OUTLINE.md
```

会依次生成：`relationship_graph.json`（关系网）、`character_profiles.json`
（角色档案）、`character_codex.html`（3D 档案库）。

> 省略 `--characters` 时，脚本用“说话人 + 高频词”启发式识别角色名，结果不如
> 显式列出稳妥，建议原作者显式给出主要角色。

## 分步流程（想精细控制时）

```bash
# 1) 关系网：--prose 从正文自动抽（也可用第 0.7 步的关系陈述）
python3 scripts/build_relationship_graph.py --input <故事.md> --prose \
    --characters "角色A,角色B" --out relationship_graph.json

# 2) 角色档案：从正文抽 identity/阵营/喜好/时间轴，并并入上面的关系网
python3 scripts/build_character_profiles.py --input <故事.md> \
    --characters "角色A,角色B,角色C,角色D" --graph relationship_graph.json \
    --out character_profiles.json

# 3) 3D 档案库：星图 + 点击角色弹出档案（含经历时间轴）
python3 scripts/render_character_codex.py --graph relationship_graph.json \
    --profiles character_profiles.json --out character_codex.html
```

## `character_profiles.json` 数据契约

```json
{
  "meta": { "character_count": 4, "event_count": 28,
            "note": "本档案由 skill 自动提取，建议人工复核补全，作为防吃书设定库。" },
  "characters": {
    "角色A": {
      "identity": "某家族的继承人，家道中落后独自谋生……",
      "affiliations": ["甲公司", "乙公司", "丙公司"],
      "likes": ["……"], "dislikes": ["……"], "traits": ["……"],
      "relationships": [
        {"with":"角色B","type":"恋人","directed":false,"role":null,"summary":null,"dir":"out"}
      ],
      "timeline": [
        {"phase":"P0_前史(家变前)","anchor":"家变前","text":"……","phase_short":"前史"},
        {"phase":"P1_成长期·依附","anchor":"少年时","text":"……","phase_short":"成长期"}
      ]
    }
  }
}
```

`timeline[].phase` 为 `timeline_core` 的四阶段原值，`phase_short` 为短标签
（前史 / 成长期 / 事业 / 重逢 / 未定），供渲染器分色分期。

## 防吃书用法（关键）

- **`character_profiles.json` 是设定的“单一事实源”**：创作者把它存好，每次续写前
  对照；若发现后文与档案冲突，以档案为准回改正文，或更新档案。
- **增量合并**：把新增章节再次喂给 `build_character_profiles.py`（同一
  `--characters`），人工把新提取的时间轴并入旧档案，让设定库随写作生长。
- **人工复核层**：脚本是词汇级、会“提议”。人物复杂的心理与隐情（如“她以为自己
  有罪，其实……”这类不可靠叙事）不会自动判明，需创作者/顾问补这一层——这也是
  结构顾问该做的工作。

## 边界

- 提取严格基于输入文本，不编造角色事实。若原文未提及某角色的喜好/某段经历，
  对应字段为空，不会杜撰。
- 对敏感/越界内容：脚本只做中性事件抽取，呈现的是作者已写下的成年人关系与情节；
  涉及人物不可靠的失真独白时，应作为“该角色的主观视角”标注，而非客观事实。
