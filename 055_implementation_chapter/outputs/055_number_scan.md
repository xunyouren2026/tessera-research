# 055 不写结果数字 · 扫描报告

- 生成时间（UTC）：2026-12-27T04:27:25+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 扫描范围：8 节章节正文（逐行、逐数字）
- 总记录：106 条；结论型违规 0 条；合规豁免 106 条
- 判定：合格（正文未出现结论型结果数字）

> 本报告只做数字分类，不下研究结论。合规数字（版本号、章节号、参数赋值、日期、提交哈希、代码/命令块内数字）逐条给出豁免理由；结论型数字命中即列出位置与原文并判不合格。

## 1. 结论型数字违规明细（位置与原文）

无结论型数字违规记录。

## 2. 合规豁免记录（前若干条，完整逐条见扫描明细表）

| 章节 | 行 | 列 | 规则 | 命中原文 | 豁免理由 | 豁免依据 |
|---|---|---|---|---|---|---|
| architecture | 1 | 4 | neutral_number | 1 | 非结论语境的中性数字（计数或版本片段） | neutral_context |
| architecture | 3 | 12 | term_reference | «架构» | 术语引用标记 | term_reference |
| architecture | 3 | 101 | inline_ref_key | [tag:v0.1-experiment] | 引用键内的版本/快照标识 | inline_ref_key |
| architecture | 3 | 106 | semantic_version | v0.1-experiment | 版本号或依赖版本 | semantic_version |
| architecture | 3 | 131 | inline_ref_key | [snap:env-2026-11-15] | 引用键内的版本/快照标识 | inline_ref_key |
| architecture | 3 | 141 | iso_date | 2026-11-15 | 日期 | iso_date |
| architecture | 3 | 161 | figure_table_number | 图 1 | 图表或步骤序号 | figure_table_number |
| architecture | 3 | 166 | figure_table_number | 表 1 | 图表或步骤序号 | figure_table_number |
| architecture | 3 | 177 | section_number | 第 7 节 | 章节或步骤编号 | section_number |
| architecture | 12 | 62 | fenced_number | 20261115 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:bash |
| data | 1 | 4 | neutral_number | 2 | 非结论语境的中性数字（计数或版本片段） | neutral_context |
| data | 3 | 17 | term_reference | «数据血缘» | 术语引用标记 | term_reference |
| data | 3 | 70 | inline_ref_key | [tag:v0.0-setup] | 引用键内的版本/快照标识 | inline_ref_key |
| data | 3 | 75 | semantic_version | v0.0-setup | 版本号或依赖版本 | semantic_version |
| data | 3 | 144 | inline_ref_key | [snap:env-2026-11-01] | 引用键内的版本/快照标识 | inline_ref_key |
| data | 3 | 154 | iso_date | 2026-11-01 | 日期 | iso_date |
| data | 3 | 166 | section_number | 第 2 节 | 章节或步骤编号 | section_number |
| data | 3 | 172 | section_number | 第 3 节 | 章节或步骤编号 | section_number |
| data | 3 | 185 | figure_table_number | 表 1 | 图表或步骤序号 | figure_table_number |
| data | 7 | 82 | fenced_number | 20261115 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:python |
| data | 11 | 70 | fenced_number | 20261115 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:bash |
| preprocessing | 1 | 4 | neutral_number | 3 | 非结论语境的中性数字（计数或版本片段） | neutral_context |
| preprocessing | 3 | 1 | term_reference | «预处理» | 术语引用标记 | term_reference |
| preprocessing | 3 | 111 | term_reference | «参数赋值» | 术语引用标记 | term_reference |
| preprocessing | 3 | 139 | parameter_assignment | max_len=512 | 可操作参数的赋值 | parameter_assignment |
| preprocessing | 3 | 207 | inline_ref_key | [tag:v0.1-experiment] | 引用键内的版本/快照标识 | inline_ref_key |
| preprocessing | 3 | 212 | semantic_version | v0.1-experiment | 版本号或依赖版本 | semantic_version |
| preprocessing | 3 | 237 | section_number | 第 7 节 | 章节或步骤编号 | section_number |
| preprocessing | 7 | 43 | fenced_number | 512 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:python |
| preprocessing | 12 | 66 | fenced_number | 20261115 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:bash |
| model_or_algorithm | 1 | 4 | neutral_number | 4 | 非结论语境的中性数字（计数或版本片段） | neutral_context |
| model_or_algorithm | 3 | 1 | term_reference | «模型或算法» | 术语引用标记 | term_reference |
| model_or_algorithm | 3 | 79 | figure_table_number | 图 2 | 图表或步骤序号 | figure_table_number |
| model_or_algorithm | 3 | 99 | parameter_assignment | layers=12 | 可操作参数的赋值 | parameter_assignment |
| model_or_algorithm | 3 | 109 | parameter_assignment | hidden=768 | 可操作参数的赋值 | parameter_assignment |
| model_or_algorithm | 3 | 157 | inline_ref_key | [snap:env-2026-11-15] | 引用键内的版本/快照标识 | inline_ref_key |
| model_or_algorithm | 3 | 167 | iso_date | 2026-11-15 | 日期 | iso_date |
| model_or_algorithm | 3 | 203 | section_number | 第 6 节 | 章节或步骤编号 | section_number |
| model_or_algorithm | 3 | 213 | term_reference | «评估协议» | 术语引用标记 | term_reference |
| model_or_algorithm | 7 | 55 | fenced_number | 20261115 | 代码/命令块内数字，属可复现参数或版本标识 | fenced_block:python |

（合规豁免记录共 106 条，此处展示前 40 条。）

## 3. 按规则汇总

| 规则 | 记录数 |
|---|---|
| accuracy_metric | 1 |
| commit_or_fingerprint | 1 |
| fenced_number | 18 |
| figure_table_number | 12 |
| inline_ref_key | 14 |
| iso_date | 7 |
| neutral_number | 11 |
| parameter_assignment | 8 |
| section_number | 12 |
| semantic_version | 9 |
| term_reference | 13 |

## 4. 结论型数字规则清单（可解释口径）

| 规则 | 判定理由 |
|---|---|
| percent_value | 百分比/百分点读数属于结论型结果数字 |
| accuracy_metric | 评价读数（准确率类）附带数值 |
| named_metric_value | 命名指标读数附带数值 |
| p_value | 显著性概率读数 |
| sample_size | 样本规模读数 |
| effect_size | 效应量读数 |
| improvement_delta | 相对变化读数 |
| correlation_coefficient | 相关系数读数 |

## 5. 合规豁免规则清单（可解释口径）

| 规则 | 豁免理由 |
|---|---|
| inline_ref_key | 引用键内的版本/快照标识 |
| term_reference | 术语引用标记 |
| semantic_version | 版本号或依赖版本 |
| iso_date | 日期 |
| section_number | 章节或步骤编号 |
| figure_table_number | 图表或步骤序号 |
| parameter_assignment | 可操作参数的赋值 |
| commit_or_fingerprint | 提交哈希或版本指纹 |
