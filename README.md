# Linearise

> Linearise：让你的零散设定，变成不会吃书的线性网络。

大家有没有过这样的经历：角色信息越来越完整，设定写了很多，零零散散的故事也有一些，但构建完整故事的时候却不知道该先写什么、从哪里开场、怎么连起来，写到一半发现角色设定前后矛盾，时间线产生冲突，一些伏笔细节丢失。Linearise为原创小说或剧本、同人、oc等文字创作者工作，将零散的片段和角色设定，以三幕结构、节拍表、人物弧光和场景解剖的方式，组装成一份结构完整、逻辑自洽、可溯源的大纲。它能防止你因内容过多、撰写时间跨度大导致的设定冲突、逻辑矛盾、部分角色边缘化。Linearise为创作者的每位角色都建立了一份设定库作为唯一事实源，将录入的内容进行解析与标注，重建时间线，把所有人设、关系、时间线锚定在固定位置，并为每个设定标记好置信度和出处。每加入一点新的设定或产生了新的灵感，Linearise就会将它拿去与旧库对比，检索出喜好与关系反转、生死冲突、阵营变动等等前后矛盾的地方并标红，还可以进行增量合并，防止前后不自洽的情况发生。此外，Linearise利用泳道对照与成对相遇检测，建立多角色并行时间线，将零散的剧情排列成线性，并生成3D可视化的可旋转人物关系星图。该skill纯本地、离线、零依赖，所有产物都是自带样式的 HTML，打开即用。作为减轻原创工作者信息管理的小帮手，Linearise只对信息进行加工和处理，并不会调用他人的文本、将你的文本传入数据库，也不具备生成剧情等作用哟。

## English

**Tagline**

> Linearise — turn your scattered lore into a coherent, retcon-free storyline.

**Intro**

> Have you ever found yourself in this situation: your character profiles keep growing more complete, you've written piles of worldbuilding, and you have a handful of scattered story fragments too — yet when it comes to actually building a complete story, you freeze. You don't know what to write first, where to open, or how to tie it all together. Halfway through, you notice your character settings contradict themselves, the timeline develops conflicts, and some foreshadowing details get lost.
>
> Linearise is built for writers of original novels and screenplays, fan fiction, OCs, and any text-based storytelling. It takes your scattered fragments and character settings and assembles them — via the three-act structure, beat sheet, character arcs, and scene breakdown — into an outline that is structurally complete, logically consistent, and traceable back to its sources.
>
> It guards against the setting conflicts, logical contradictions, and sidelined characters that creep in when you're juggling too much material across a long writing span.
>
> For every character, Linearise builds a character codex as the single source of truth. It parses and annotates whatever you feed in, reconstructs the timeline, and pins every trait, relationship, and timeline event to a fixed place — tagging each fact with a confidence level and its source sentence.
>
> Every time you add a new setting or a fresh spark of inspiration, Linearise checks it against the old codex and surfaces contradictions — reversed likes or relationships, life-and-death conflicts, faction shifts, and more — flagging them in red, then performing an incremental merge so nothing becomes inconsistent.
>
> Further, Linearise builds a multi-character parallel timeline using swimlane comparison and pairwise meeting detection, arranging your scattered plot threads into a linear sequence, and generates a rotatable, 3D character-relationship constellation you can explore at a glance.
>
> The skill runs fully local, offline, and dependency-free; every output is a self-contained HTML file that works the moment you open it. Think of Linearise as a small assistant that eases information management for original creators — it only processes and organizes your material. It does not pull in anyone else's text, nor does it upload your text to any database, and it does not generate plots or story content for you.

## 适用场景

- "我有一堆片段但组不成完整故事"
- "剧情很散""写不出完整作品"
- "我的片段之间衔接不上，帮我诊断缺什么、怎么连"
- 想要带人物弧光与章节结构的完整大纲
- 写到后期怕吃书、人设崩坏、前后矛盾

## 安装

把本仓库下载到对应 Agent 的 `skills` 目录即可（无需命令行，纯文件夹拖入）：

- **WorkBuddy**：`~/.workbuddy/skills/linearise`
- **Claude Code**：`~/.claude/skills/linearise`
- **VS Code Copilot**：`.github/skills/linearise`
- **Cursor**：`.cursor/skills/linearise`
- **通用**：`~/.agents/skills/linearise`

下载方式：在仓库页点绿色 **Code → Download ZIP**，解压后把 `linearise` 文件夹放进上述路径。
重启对应工具，新会话中输入 `/linearise <你的角色设定与零散片段>` 即可使用。

## 使用

新会话中输入：

```
/linearise 我有个角色设定和几段零散场景，帮我组一部完整电影
```

或直接把角色设定 + 零散片段作为文件/文本交给它。skill 会按工作流执行：
盘点 → 故事圣经 → 片段标注 → 缺口诊断 → 结构方案 → 组装 → 校验。

## 脚本（确定性辅助，纯标准库、离线）

| 脚本 | 作用 |
|------|------|
| `scripts/parse_fragments.py` | 把素材拆成片段，提取人物/关键词，输出 `fragments.json` |
| `scripts/build_outline.py` | 按 `analysis.json` 渲染统一格式的大纲 `STORY_OUTLINE.md` |
| `scripts/validate_story.py` | 结构校验：三幕、故事圣经、无占位符、无孤儿片段 |
| `scripts/build_character_profiles.py` | 从正文抽角色档案 + 经历时间轴，带置信度/出处，支持 `user_overrides` |
| `scripts/diff_codex.py` | 续写防吃书：比对旧设定库与新章节，标红硬冲突并增量合并 |
| `scripts/detect_parallel_timeline.py` | 多角色并行时间线 + 成对相遇检测 |
| `scripts/render_character_codex.py` | 角色设定库 3D/HTML 可视化（置信徽章、可编辑、导出覆盖层） |
| `scripts/render_relationship_3d.py` | 人物关系 3D 可旋转星图 |
| `scripts/run_pipeline.py` | 编排以上步骤（解析→渲染→校验→防吃书） |

示例：

```bash
python3 scripts/parse_fragments.py --input 素材.md --out fragments.json
python3 scripts/run_pipeline.py --input 素材.md --analysis analysis.json --out STORY_OUTLINE.md
python3 scripts/validate_story.py STORY_OUTLINE.md --inventory fragments.json
```

## 目录结构

```
linearise/
├── SKILL.md                 # 方法与工作流
├── scripts/                 # 确定性辅助脚本（纯标准库、离线）
├── references/              # 叙事工艺 / 片段标注 / 输出模板
├── assets/                  # 故事圣经与大纲模板、schema
├── LICENSE
└── README.md
```

## 许可

MIT
