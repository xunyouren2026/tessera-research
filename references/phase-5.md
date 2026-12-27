# 阶段五：正式实验与数据收集（056–068）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

锁定实验协议，基线与改进完整跑测试集，人工复核差异，做消融与敏感性实验，
建立失败案例库并检查记录完整性，备份数据、打结果版本标签，写结果章节并交导师审阅。
出口产物：`068_results_review.md`。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 056 | experiment_protocol | `056_protocol.md` | 轮次/条件/重试规则 |
| 057 | baseline_full_run | `057_baseline_results.json` | 基线完整跑 |
| 058 | improved_full_run | `058_improved_results.json` | 改进完整跑 |
| 059 | discrepancy_review | `059_discrepancy_review.md` | 人工复核不一致输出 |
| 060 | ablation_study | `060_ablation.json` | 消融实验 |
| 061 | sensitivity_study | `061_sensitivity.json` | 敏感性实验 |
| 062 | failure_case_library | `062_failure_cases.jsonl` | 失败案例库（只增不减） |
| 063 | failure_classification | `063_failure_distribution.csv` | 失败分类统计 |
| 064 | record_integrity_check | `064_integrity_report.json` | 输入/输出/环境/时间完整性 |
| 065 | data_backup | `065_backup_manifest.json` | 数据备份与校验和 |
| 066 | results_version_tag | `066_tag.txt` | 结果标签 v1.0-results |
| 067 | results_chapter | `067_results_chapter.md` | 结果章节：只陈述数字与事实 |
| 068 | results_review | `068_results_review.md` | 导师审阅结果可信度 |

## 关键材料

- 056：冻结的实验协议，跑的过程中不得暗中改条件
- 057/058：真实运行结果；程序记录与校验，不替你产出实验数据
- 059：**人工复核**不一致输出并记录原因，不得直接删掉不利结果
- 062：所有失败案例。与 035 一样是 L4 negative constraints 数据源；
  两条失败链（035 预实验 / 062 正式实验）的类别都会被
  `research_agent.state.build_negative_constraints` 抽取成"避免重蹈"清单

## 人工闸门

`059`、`068`。结果未经导师审阅不得进入统计分析与解释阶段。

## 失败回退

- 059 发现协议被违反 → 回 056 冻结条件，重跑 057/058，旧结果留痕不删
- 064 完整性检查失败 → 回对应步骤补记录，不得带着缺字段的结果做统计
- 062 失败案例增加 → 回 060/061 看是否消融/敏感性未覆盖该失败模式

## 智能层接入

```bash
python -m research_agent next --goal experiment
python -m research_agent state --constraints
```
