# 步骤 063 失败案例分类分布（体系先行 / 守恒 / 代表案例）

> 本文件由程序依据本次真实归类结果渲染。分类体系先定义并冻结，
> 再逐条归类；计数、占比与代表案例全部来自输入案例实时统计。

## 1. 验收标准与职责（来自 steps_data.py）

- 职责：失败案例分类统计
- 验收：分类体系先定义后归类；每类有计数与代表案例
- 产物：`063_failure_distribution.csv`

## 2. 分类体系（先定义、后归类）

- 体系版本：`TAX-063-SELFTEST-v1`
- 体系定义时间：`2025-01-05T00:00:00Z`
- 冻结指纹：`b43bf68604bb85ec63c21de46c38b0471b5c0eec51f8453a6776fa5f0d8ccb3f`
- 定义时间严格早于全部案例的归类时间戳（见逐条明细）。

| 类别 ID | 名称 | 父类 | 叶子 | 优先级 | 边界 | 定义时间 |
|---|---|---|---|---|---|---|
| C_MODEL | 模型层大类 | (顶层) | 否 | 0 | 聚合层，不直接接收失败案例 | 2025-01-05T00:00:00Z |
| C_SYSTEM | 系统层大类 | (顶层) | 否 | 0 | 聚合层，不直接接收失败案例 | 2025-01-05T00:00:00Z |
| C_REASONING | 推理链路错误 | C_MODEL | 是 | 10 | 仅覆盖推导与逻辑链路类失败，不含资源与时延问题 | 2025-01-05T00:00:00Z |
| C_KNOWLEDGE | 知识与事实缺失 | C_MODEL | 是 | 11 | 覆盖事实性错误与知识缺口，不含推导过程错误 | 2025-01-05T00:00:00Z |
| C_TIMEOUT | 超时与资源耗尽 | C_SYSTEM | 是 | 20 | 覆盖时延与内存资源类失败，不含接口语义错误 | 2025-01-05T00:00:00Z |
| C_TOOL | 工具与接口失败 | C_SYSTEM | 是 | 21 | 覆盖外部工具与接口调用类失败，不含纯时延问题 | 2025-01-05T00:00:00Z |
| C_FORMAT | 格式与解析错误 | C_SYSTEM | 是 | 30 | 覆盖输出格式与字段解析类失败；本自检集合特意不含此类案例，用于验证空类计数 0 显式列出 | 2025-01-05T00:00:00Z |

## 3. 失败类型分布（每类含计数与代表案例）

| 类别 ID | 名称 | 父类 | 计数 | 占比 | 代表案例 | 选取规则 |
|---|---|---|---|---|---|---|
| C_REASONING | 推理链路错误 | C_MODEL | 3 | 0.272727 | F002 | most_severe |
| C_KNOWLEDGE | 知识与事实缺失 | C_MODEL | 3 | 0.272727 | F005 | most_severe |
| C_TIMEOUT | 超时与资源耗尽 | C_SYSTEM | 2 | 0.181818 | F007 | most_severe |
| C_TOOL | 工具与接口失败 | C_SYSTEM | 3 | 0.272727 | F009 | most_severe |
| C_FORMAT | 格式与解析错误 | C_SYSTEM | 0 | 0.000000 | (空类) | most_severe |

- 案例总数：11；已归类：11
- 守恒：各类计数之和 11 = 案例总数 11
- 空类（计数 0，显式列出）：1 个

## 4. 分布统计（Shannon 熵 / 集中度）

| 指标 | 值 |
|---|---|
| Shannon 熵 H | 1.980826 |
| 归一化熵 H/log2(K) | 0.853095 |
| HHI 集中度 | 0.256198 |
| Gini 系数 | 0.254545 |
| Top-1 占比 | 0.272727 |
| 叶子类数 K | 5 |

## 5. 双层结构：大类聚合

| 大类 ID | 名称 | 计数 | 占比 | 子类 |
|---|---|---|---|---|
| C_MODEL | 模型层大类 | 6 | 0.545455 | C_REASONING,C_KNOWLEDGE |
| C_SYSTEM | 系统层大类 | 5 | 0.454545 | C_TIMEOUT,C_TOOL,C_FORMAT |

## 6. 多命中 / 零命中显式清单

- 多命中案例：['F003']
- 零命中（未归类）案例：无
- 零命中即判不合格；本次结果若非空，整步会被拦截。

## 7. 数据血缘与来源可用性

- 上游 062 可用：是
- 上游登记：上游产物存在，仅登记来源可用性；本步归类以必需输入为准
- 守恒明细：{'C_REASONING': 3, 'C_KNOWLEDGE': 3, 'C_TIMEOUT': 2, 'C_TOOL': 3}

## 8. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| csv_main_artifact_exists | 是 | 主产物 063_failure_distribution.csv 存在 | 063_failure_distribution.csv |
| csv_rowcount_equals_leaf_categories | 是 | CSV 行数 5 / 叶子类 5 | 063_failure_distribution.csv |
| csv_counts_conserve_total_cases | 是 | CSV 复算计数和 11 == 案例总数 11 | 063_failure_distribution.csv |
| csv_proportions_sum_to_one | 是 | 占比之和 1.000000000 应约为 1.0 | 063_failure_distribution.csv |
| every_leaf_category_has_count_row | 是 | 分布表覆盖叶子类 ['C_FORMAT', 'C_KNOWLEDGE', 'C_REASONING', 'C_TIMEOUT', 'C_TOOL'] | 063_failure_distribution.csv |
| empty_categories_explicitly_listed_with_zero | 是 | 空类显式列出 ['C_FORMAT']，期望 ['C_FORMAT'] | 063_failure_distribution.csv |
| representative_cases_deterministic_recomputed | 是 | 代表案例按确定性规则重算与 CSV 一致（无随机） | 063_failure_distribution.csv |
| detail_rowcount_matches_cases | 是 | 明细 11 行 / 案例 11 条 | 063_classification_detail.jsonl |
| every_detail_has_reason_and_evidence | 是 | 逐条明细均含归类理由与命中证据 | 063_classification_detail.jsonl |
| multi_and_zero_hit_flags_explicit | 是 | 每条明细显式列出多命中 / 零命中标志与命中类别列表 | 063_classification_detail.jsonl |
| no_unclassified_cases | 是 | 零命中案例 []；验收要求未归类即判不合格 | 063_verification.json |
| scheme_defined_before_all_classifications | 是 | 体系定义时间 2025-01-05T00:00:00Z 严格早于全部归类时间戳 | 063_taxonomy_definition.json |
| frozen_fingerprint_stable_and_bound_to_details | 是 | 冻结指纹 b43bf68604bb… 与体系定义、逐条明细一致 | 063_taxonomy_definition.json |
| no_dangling_category_ids | 是 | 归类使用的全部类别 ID 均存在于冻结体系（悬空即拦截） | 063_taxonomy_definition.json |
| shannon_entropy_recomputable_from_csv | 是 | 从 CSV 计数复算 H=1.980825936 与 JSON 声明一致 | 063_failure_distribution.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 063_failure_distribution.json |
| markdown_contains_all_categories | 是 | Markdown 报告包含全部叶子类 ID | 063_failure_distribution.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 063_failure_distribution.md |
| module_self_test_all_passed | 是 | 内嵌自测 96/96 通过 | 063_self_test.json |

## 9. 口径说明

- 代表案例按确定性规则选取（无随机）：most_severe / earliest / highest_information，带完整 tie-break。
- 命中证据只是可解释的归类依据，不等于根因已查明。
- 自检模式使用明确标注 SYNTHETIC 的材料，产物不是科研证据。
