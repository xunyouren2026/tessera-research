# 063 failure_classification · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 063/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 失败案例分类统计 |
| 输入 | 062 |
| 输出 | 失败类型分布表 |
| 产物路径 | outputs/063_failure_distribution.csv |
| 验收标准 | 分类体系先定义后归类；每类有计数与代表案例 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`063_failure_classification/s063_failure_classification.py`
- 是否需人工参与：`否`
- 独立自测：`python 063_failure_classification/s063_failure_classification.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 分类体系先定义冻结后逐条归类；计数、占比与代表案例全部由输入案例实时统计，守恒与指纹可复算 |

## 4. 验收断言逐条结果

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
| main_artifact_exists | 是 | 主产物 063_failure_distribution.csv 存在 | 063_failure_classification/outputs/063_failure_distribution.csv |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_062'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 063_classification_detail.jsonl | 6738 | ecb15228acf4b26cfa376a53f10968a35de13eb2646d1e96365ee85b95d7c9f7 |
| 063_failure_distribution.csv | 561 | d90e38d05d04a1c3c64c5ca69644644e26d6b032362c2d288826dd23685c6e5c |
| 063_failure_distribution.json | 3499 | a6ec3ca67209be58053de896e6580fb9ea1b55a51e545812f989b9b8cd0191b3 |
| 063_failure_distribution.md | 6456 | 50fac4b2254c9c232158e62c55c011dcf28e89535c613b464ef3433cefd233a2 |
| 063_parent_aggregation.json | 511 | 2a7df1a6493e721bba0d0eea90a81b9c9e3c112062a23a8bd00fa4e7b17fd1d2 |
| 063_self_test.json | 27035 | 483909f99ff53b4077272064d4d128854beb7c6c7ca197847021976e1b0e168d |
| 063_taxonomy_definition.json | 5129 | d3095ed2eaa31cd2b902cad5bf1e74a87360ad6a6c09318c35eb162e888569aa |
| 063_verification.json | 1157 | 28c86540b86f9edecd79f7e2a0d1f81ba263390785cf900c2c2c5db6abb8545e |
| _manifest.json | 1793 | e983fff2544df3b638a21b51619fa5243a377269f0c5e73d7d59f5eef3ce2f10 |
| _result.json | 6730 | 18751a01c046f768e19c5abeb0077962252eb27e3fc3e1dbf9203c68abe20e8e |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| classified_cases | 11 |
| conservation_balanced | True |
| data_origins | [{"name": "063_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/063_input.json", "rows": 1, "sha256": "a63903e20750c56d618ed855d5da19b399696ce062a11b704bc9692d77d58b19"}, {"name": "upstream_062", "origin": "UPSTREAM_STEP_062", "path": "062_failure_case_library/outputs/062_failure_cases.jsonl", "rows": 1, "sha256": "e39f7f8bd9264c5b44c02df609a16f2bac5bbd228aca942a98982d82e1316916"}] |
| empty_categories | 1 |
| frozen_fingerprint | b43bf68604bb85ec63c21de46c38b0471b5c0eec51f8453a6776fa5f0d8ccb3f |
| herfindahl_index | 0.256198347107438 |
| mode | selftest |
| multi_hit_cases | 1 |
| n_cases | 11 |
| n_categories | 7 |
| n_leaf_categories | 5 |
| representative_strategy | most_severe |
| self_test_passed | 96 |
| self_test_total | 96 |
| shannon_entropy | 1.9808259362290785 |
| upstream_062_available | True |
| zero_hit_cases | 0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 063_input | selftest_inputs/063_input.json | SYNTHETIC_SELFTEST | a63903e20750c56d618ed855d5da19b399696ce062a11b704bc9692d77d58b19 |
| upstream_062 | 062_failure_case_library/outputs/062_failure_cases.jsonl | UPSTREAM_STEP_062 | e39f7f8bd9264c5b44c02df609a16f2bac5bbd228aca942a98982d82e1316916 |

## 8. 复现命令

```bash
python -m research_agent run 63 --selftest
python 063_failure_classification/s063_failure_classification.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
