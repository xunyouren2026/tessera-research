# 阶段一：选题与开题（001–012）

> 本文件是渐进披露的第二层：只在你要推进本阶段时才读。
> 入口在根 `SKILL.md`；单步细节在 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

把一个模糊的研究意向，收窄成一句可证伪、有边界的研究问题，配上可检验的假设、
四维可行性评估和一份通过开题答辩的方案。出口产物：`012_defense_qa.md`。

## 步骤链（步号 | slug | 主产物 | 职责）

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 001 | topic_scoping | `001_directions.md` | 与导师梳理 2-3 个宽泛方向，各附动机 |
| 002 | preliminary_search | `002_search_log.md` | 3-5 组关键词预检索，记录命中量 |
| 003 | abstract_screening | `003_abstract_screening.csv` | 扫读 30-50 篇摘要，三档标记 |
| 004 | deep_read_matrix | `004_read_matrix.csv` | 精读 10-15 篇，问题-方法-结论-局限四列 |
| 005 | gap_identification | `005_gap_list.json` | 归纳三类 gap，每条带支撑文献 |
| 006 | research_question | `006_research_question.md` | 收窄成一句可证伪、有边界的 RQ |
| 007 | subquestions_hypotheses | `007_hypotheses.json` | 拆 2-3 子问题，对应 H0/H1 |
| 008 | feasibility_assessment | `008_feasibility.md` | 数据/算力/时间/伦理四维评估 |
| 009 | proposal_draft_v1 | `009_proposal_v1.pdf` | 开题报告初稿 |
| 010 | supervisor_review | `010_review_notes.md` | 导师审阅意见（人工闸门） |
| 011 | proposal_revision | `011_proposal_v2.pdf` | 按意见修订，补方法论证 |
| 012 | proposal_defense | `012_defense_qa.md` | 开题答辩质疑记录（人工闸门） |

## 关键材料（inputs/ 需研究者录入）

- 001：个人兴趣、导师方向、领域动态（真实模式读 `inputs/001_directions.json`）
- 002：001 的宽泛方向 + 检索式；本环境不联网，命中量需研究者抄录自真实检索
- 003/004：真实文献摘要与全文——程序只做结构化与校验，不代读、不编造局限
- 010/012：导师/答辩的真实记录——程序只登记，不代签

## 人工闸门（代码 `requires_human=True`，程序不代签）

`001`（导师确认方向）、`003`、`004`、`010`、`011`、`012`。
缺人工记录一律如实写 `pending`；`check_step` 过 ≠ 导师已认可。

## 失败回退

- 002 命中量过小/过大 → 回到 001 调整方向或到 013 重设检索式
- 004 局限列来自推测而非原文 → 回原文补证，不得凭印象填写
- 005 gap 无支撑文献 → 视为无源 gap，回 004 补矩阵行
- 010/012 未通过 → 回 006 重收窄问题或 008 重评可行性

## 智能层接入

```bash
# 该从这一步的哪里开始（纯读/零模型）
python -m research_agent next --goal topic --domain "<你的领域>" --has-materials true
# 单步执行（先自检，再真实）
python -m research_agent spec 001
python -m research_agent run 001 --selftest
python -m research_agent run 001
```
