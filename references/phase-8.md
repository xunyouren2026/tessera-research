# 阶段八：返修、答辩与结题（093–100）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

逐条回复审稿意见、补做要求的实验、导师审阅回复信、提交返修稿、
整合学位论文、准备并演练答辩、正式答辩并提交终稿。
出口产物：`100_final_thesis.pdf`。最终结项须人工确认。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 093 | response_letter_v1 | `093_response_v1.md` | 逐条回复，不同意项有理有据 |
| 094 | supplementary_experiments | `094_supplementary/` | 补做额外实验/分析 |
| 095 | response_letter_final | `095_response_final.md` | 导师审阅回复语气与论证 |
| 096 | resubmission | `096_resubmission.pdf` | 提交返修稿 |
| 097 | thesis_integration | `097_thesis_draft.pdf` | 整合学位论文 |
| 098 | defense_slides | `098_slides.pdf` | 答辩 PPT 内容 |
| 099 | mock_defense | `099_mock_defense.md` | 2 次模拟答辩与被问住补答 |
| 100 | final_defense | `100_final_thesis.pdf` | 正式答辩与终稿提交 |

## 关键材料

- 093/095：回复信语气、出处、承诺三项均需人工把关；不同意项须附证据链
- 094：补充实验同样执行 056–068 的协议一致性要求，失败也要报告
- 096：`requires_human=True`，返修稿提交回执需真实稿件编号，不联网代投
- 097：未发表章节须标注，致谢须人工确认
- 099：模拟答辩记录被问住的问题，必须补答闭环
- 100：`requires_human=True`；正式答辩的评委问题、修订、终稿提交全由人完成，
  程序只做记录、校验、闭环状态机，缺记录如实写 `pending`

## 人工闸门（本阶段全部）

`093`、`094`、`095`、`096`、`097`、`098`、`099`、`100` 全部
`requires_human=True`。结项「已完成」只能由人工通过
`python -m research_agent ledger --confirm 100` 写入，程序无权宣布。

## 失败回退

- 093 不同意项无证据 → 回 092 重新分类，别硬顶审稿人
- 094 补充实验失败 → 如实写进 074 阴性解释，不得删
- 099 被问住的问题未补答 → 不得进入 100
- 100 评委问题未闭环 → 终稿不提交

## 智能层接入与结项

```bash
python -m research_agent next --goal defense
python -m research_agent ledger                       # 查看各步状态
python -m research_agent ledger --confirm 100         # 仅人工：确认最终完成
```
