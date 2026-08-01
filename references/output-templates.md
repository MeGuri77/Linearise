# 输出模板（Output Templates）

本文件给出 `build_outline.py` 渲染的两种标准产物结构，供 agent 在编写
`analysis.json` 时对照。脚本会严格按此结构输出，保证可追溯、可复核。

---

## A. 故事圣经（Story Bible）— `analysis.json.story_bible`

```json
{
  "logline": "山村少年离乡学艺，多年后带着手艺与成长归来。",
  "characters": [
    { "name": "角色A", "role": "山村少年/学徒", "want": "走出大山学一门手艺", "need": "找到自己的位置与价值", "arc": "从怯懦到自立" },
    { "name": "角色B", "role": "支教老师", "want": "把知识带进山里", "need": "看到学生真正走出去", "arc": "从播种到见证" }
  ],
  "world": "偏远山村与省城手艺行；贴近现实、温和写实的基调。",
  "central_conflict": "内在：安稳与远方之间的撕扯；外在：现实条件与理想的对立；主题：离开与归来。",
  "theme": "成长与反哺"
}
```

---

## B. 三幕大纲 — `analysis.json.acts`

```json
{
  "acts": [
    {
      "name": "第一幕 · 铺垫",
      "summary": "建立角色A的处境与角色B的善意介入。",
      "scenes": [
        { "title": "角色A在山坡放羊时演算算术", "source": "F01", "goal": "角色A想读书认字", "conflict": "家境限制、无人引导", "payoff": "凸显求知欲，建立共情" },
        { "title": "角色B把旧课本留给角色A", "source": "F02", "goal": "角色B不忍见其埋没", "conflict": "自身停留有限", "payoff": "关系起点，种下离乡种子" },
        { "title": "（补拍）角色A下定决心下山", "source": "NEW", "goal": "角色A想改变命运", "conflict": "母亲的不舍与贫困", "payoff": "埋下离别与归来的伏笔" }
      ]
    }
  ]
}
```

`source` 字段规则：
- 复用原素材 → 填该片段 `id`（如 `F01`）。
- 建议新写的补拍场景 → 填 `NEW`。

---

## C. 补拍场景 — `analysis.json.bridging_scenes`

```json
{
  "bridging_scenes": [
    { "title": "角色A决心离乡", "logline": "角色A攒够盘缠、瞒着母亲下山", "function": "伏笔：离别与归来的闭环" },
    { "title": "多年后归来", "logline": "角色A学成回乡，与角色B重逢", "function": "高潮前的情感总引爆" }
  ]
}
```

---

## D. 人物弧光与主题 — `analysis.json`

```json
{
  "character_arcs": "角色A：怯懦→自立→（归来）反哺；角色B：给予者→亦被见证。",
  "theme_payoff": "真正的成长是离开后再回来；善意不因距离而失效。"
}
```

---

## E. 完整 `analysis.json` 顶层字段

| 字段 | 必填 | 说明 |
|------|------|------|
| `title` | 否 | 作品名，缺省“未命名作品” |
| `bible_sources` | 否 | 被吸收进故事圣经（而非作为场景）的原片段 id，如 `["F01","F02"]`；用于结构校验的覆盖检查 |
| `story_bible` | 是 | 见 A |
| `acts` | 是 | 见 B，建议 3 个元素（三幕） |
| `bridging_scenes` | 否 | 见 C |
| `character_arcs` | 否 | 见 D |
| `theme_payoff` | 否 | 见 D |

`assets/fragment-inventory-schema.json` 给出机器可读的字段说明，供编写时校验。
