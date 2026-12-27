# 阶段七：写作与投稿（081–092）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

选目标期刊、整合初稿、写摘要引言、核验引文与内部一致性、模拟审稿、按意见改稿、
导师终审、格式化并投出，最后准备答辩题库与分类收到的审稿意见。
出口产物：`092_review_classification.md`。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 081 | target_venue_selection | `081_venue.md` | 选期刊/会议，模板与指南 |
| 082 | full_draft_v1 | `082_draft_v1.pdf` | 整合章节初稿（真 PDF） |
| 083 | abstract_intro | `083_abstract_intro.md` | 摘要与引言 |
| 084 | citation_verification | `084_citation_check.json` | 逐条核查引用真实性与支持度 |
| 085 | internal_consistency | `085_consistency.json` | 正文数字与图表一致 |
| 086 | simulated_review | `086_sim_review.md` | 模拟审稿意见 |
| 087 | revision_by_review | `087_revision_log.md` | 按意见修改并逐条记录 |
| 088 | final_supervisor_review | `088_final_review.md` | 导师终审（人工闸门） |
| 089 | formatting | `089_formatted/` | 格式化参考文献/图表/补充材料 |
| 090 | submission | `090_submission_receipt.pdf` | 投稿回执（人工闸门） |
| 091 | defense_prep_v1 | `091_qa_bank.md` | 答辩问答库 |
| 092 | review_classification | `092_review_classification.md` | 审稿意见分类 |

## 关键材料

- 081：本环境不联网，模板/指南不下载，选刊依据研究者提供的真实清单；如实声明未联网
- 082/090：PDF 由标准库生成合法 PDF 1.4（xref 偏移正确），中文用 `[U+XXXX]` 可逆转写，
  完整中文在同目录 `.md`
- 084：DOI/引用真实性只做本地规则核查，不做在线 Crossref 核验，字段标 `pending`
- 090：`requires_human=True`，投稿回执需真实稿件编号；程序只生成离线回执占位并如实标注未联网投稿

## 人工闸门

`081`、`083`、`086`、`087`、`088`、`089`、`090`、`091`、`092`。
投稿与终审绝不代签。

## 失败回退

- 084 引用真实性存疑 → 回原文核对，不得保留无法核实的引用
- 085 数字不一致 → 回 067 结果章节逐处对齐，不得改数字迁就正文
- 086 模拟审稿 major 项未闭环 → 回 087 逐条修改，major 必须全部关闭
- 088 导师终审未过 → 回 082/076 修订

## 智能层接入

```bash
python -m research_agent next --goal paper
```
