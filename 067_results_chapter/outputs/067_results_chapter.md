# 067 results_chapter · 结果章节

> 本文件由步骤 067 依据 067_input.json 的真实登记内容渲染；章节正文原样保留，程序不代写研究结论。

## 元信息

| 字段 | 值 |
|---|---|
| 步骤 | 67/100 |
| 职责 | 写结果章节：只陈述数字与事实 |
| 验收标准 | 结果与讨论分离；每个数字可回溯到具体文件；阴性结果同样呈现 |
| 版本标签 | RC-067-SELFTEST-v1 |
| 输入指纹(SHA-256) | cf117f398a70a75e916bbba709db993d0f20a824acd7bfc1d0cdb63a7f340092 |
| 数据来源 | SYNTHETIC_SELFTEST |
| 材料声明 | SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE |
| 数值容差 | 1e-06 |
| 讨论标记词数 | 38 |

## 结果章节稿

### 3.1 （章节正文，结果段只陈述数字与事实）

#### 3.1 总体指标 [results]

对应假设编号：H1

针对假设 @H1，在评测集上，基线方法准确率为 0.720 [@RF1:baseline_acc]，改进方法准确率为 0.860 [@RF1:improved_acc]；两者差值 0.140 [@RF1:acc_gain]。

阳性对照 12 例 [@RF2:positive_count]，阴性对照 9 例 [@RF2:negative_count]，合计 21 例 [@RF2:total_count]。

| 指标 | 基线 | 改进 | 差值 |
|---|---|---|---|
| 准确率 | 0.720 | 0.860 | 0.140 |

| 对照 | 例数 |
|---|---|
| 阳性 | 12 |
| 阴性 | 9 |
| 合计 | 21 |

#### 3.2 分层与敏感性 [results]

对应假设编号：H2

[NEG:N1] 针对假设 @H2，分层 A 上两组准确率差 0.030 [@RF3:h2_effect]，检验值 0.410 [@RF3:h2_pvalue]，差异未达显著。

[NEG:N3] 子集 B 上改进方法相对基线无提升；阳性计数 12 [@RF2:positive_count]。

| 分层 | 差值 | 检验值 |
|---|---|---|
| A | 0.030 | 0.410 |

#### 3.3 低资源条件 [results]

对应假设编号：H3

[NEG:N2] 针对假设 @H3，低资源条件下改进方法准确率 0.610 [@RF4:low_resource_acc]，低于预设阈值 0.700 [@RF4:threshold]，未达标。

[NEG:N3] 该条件下阴性对照 9 例 [@RF2:negative_count]。

| 条件 | 准确率 | 阈值 |
|---|---|---|
| 低资源 | 0.610 | 0.700 |

#### 4 讨论 [discussion]

上述数值可能受样本分布影响；我们推测改进主要来自特征层面的调整，这一解释仍有待后续验证。

后续工作可以解释为分布偏移的补偿，也可能存在其他潜在解释，需要补做分层复核。

## 数字溯源摘要

| 项目 | 数量 |
|---|---|
| 带来源键的数值陈述 | 12 |
| 复算匹配(matched) | 12 |
| 悬空引用键 | 0 |
| 数值不符 | 0 |
| 无键裸数字 | 0 |
| 表格数字 | 10 |

| 小节/段 | 数值 | 来源键 | 结果文件 | 登记值 | 复算值 | 判定 |
|---|---|---|---|---|---|---|
| 3.1/p1 | 0.720 | RF1:baseline_acc | 058_improved_full_run/outputs/058_metrics.json | 0.72 | 0.72 | matched |
| 3.1/p1 | 0.860 | RF1:improved_acc | 058_improved_full_run/outputs/058_metrics.json | 0.86 | 0.86 | matched |
| 3.1/p1 | 0.140 | RF1:acc_gain | 058_improved_full_run/outputs/058_metrics.json | 0.14 | 0.14 | matched |
| 3.1/p2 | 12 | RF2:positive_count | 057_baseline_full_run/outputs/057_counts.json | 12 | 12 | matched |
| 3.1/p2 | 9 | RF2:negative_count | 057_baseline_full_run/outputs/057_counts.json | 9 | 9 | matched |
| 3.1/p2 | 21 | RF2:total_count | 057_baseline_full_run/outputs/057_counts.json | 21 | 21 | matched |
| 3.2/p1 | 0.030 | RF3:h2_effect | 061_sensitivity_study/outputs/061_h2.json | 0.03 | 0.03 | matched |
| 3.2/p1 | 0.410 | RF3:h2_pvalue | 061_sensitivity_study/outputs/061_h2.json | 0.41 | 0.41 | matched |
| 3.2/p2 | 12 | RF2:positive_count | 057_baseline_full_run/outputs/057_counts.json | 12 | 12 | matched |
| 3.3/p1 | 0.610 | RF4:low_resource_acc | 060_ablation_study/outputs/060_low_resource.json | 0.61 | 0.61 | matched |
| 3.3/p1 | 0.700 | RF4:threshold | 060_ablation_study/outputs/060_low_resource.json | 0.7 | 0.7 | matched |
| 3.3/p2 | 9 | RF2:negative_count | 057_baseline_full_run/outputs/057_counts.json | 9 | 9 | matched |

## 阴性结果清单（同样呈现）

| 编号 | 假设 | 类型 | 陈述 | 来源文件 | 正文出现 | 出现次数 |
|---|---|---|---|---|---|---|
| N1 | H2 | no_significant_difference | 分层 A 两组差异未达显著 | RF3 | 是 | 1 |
| N2 | H3 | below_threshold | 低资源条件下改进方法未达阈值 | RF4 | 是 | 1 |
| N3 | H1 | no_improvement | 子集 B 上改进方法相对基线无提升 | RF2 | 是 | 2 |

登记 3 条，正文标记 4 处，遗漏 0 条；遗漏项：[]。

## 扫描报告摘要

| 维度 | 计数 |
|---|---|
| 结果段讨论词命中 | 0 |
| 章节编号断点 | 0 |
| 术语违规 | 0 |
| 表格未覆盖数字 | 0 |
| 假设遗漏 | 0 |
| 假设悬空 | 0 |
| 阴性遗漏 | 0 |
| 违规合计 | 0 |

本次扫描未发现违规项。

## 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| results_discussion_separation | 是 | 结果段讨论/推测性表述命中 0 处 | 067_scan_report.json |
| both_section_kinds_present | 是 | 结果段 3 个、讨论段 1 个 | 067_chapter.json |
| every_number_has_source_key | 是 | 无来源引用键的裸数字 0 处 | 067_scan_report.json |
| every_source_key_resolves | 是 | 悬空来源引用键 0 条 | 067_number_provenance.json |
| every_number_recomputes_from_file | 是 | 复算匹配 12/12，不符 0 条 | 067_number_provenance.json |
| provenance_csv_row_count_matches | 是 | CSV 行数应等于数值陈述数 12 | 067_number_provenance.csv |
| all_negative_results_present | 是 | 登记 3 条，遗漏 0 条：[] | 067_negative_findings.json |
| no_positive_only_bias | 是 | 阴性正文标记 4 处，登记 3 条 | 067_negative_findings.json |
| negative_findings_json_complete | 是 | 阴性清单文件逐条留痕 3 条 | 067_negative_findings.json |
| table_numbers_match_narrative | 是 | 表格未在正文覆盖的数字 {} | 067_scan_report.json |
| hypothesis_ids_all_mapped | 是 | 假设遗漏 []、悬空 [] | 067_scan_report.json |
| section_numbering_continuous | 是 | 编号 ['3.1', '3.2', '3.3', '4']，断点 0 处 | 067_scan_report.json |
| terminology_consistent | 是 | 术语违规 0 处 | 067_scan_report.json |
| version_fingerprint_recorded | 是 | 主产物声明输入指纹 cf117f398a70… 与版本标签 | 067_results_chapter.md |
| markdown_contains_all_sections | 是 | 主产物含全部 4 个小节编号与标题 | 067_results_chapter.md |
| scan_report_aggregates_all_dimensions | 是 | 扫描报告覆盖 8 个维度及 8 个聚合字段 | 067_scan_report.json |
| module_self_test_all_passed | 是 | 内嵌自测 94/94 通过 | 067_self_test.json |
| structured_chapter_json_roundtrip | 是 | 章节结构 JSON 往返一致 | 067_chapter.json |

## 版本指纹与口径说明

- 版本标签：`RC-067-SELFTEST-v1`；输入指纹：`cf117f398a70a75e916bbba709db993d0f20a824acd7bfc1d0cdb63a7f340092`。
- 数字溯源采用公式真实复算（ratio/diff/sum/mean/percent/count/product/literal）与绝对容差比对，逐条留痕于 `067_number_provenance.csv`。
- 结果与讨论分离由结果段讨论/推测性表述扫描判定；阴性结果由登记集合与正文 [NEG:编号] 集合比对判定。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
