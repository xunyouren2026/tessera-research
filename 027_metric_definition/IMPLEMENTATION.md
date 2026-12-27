# 027 metric_definition · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 027/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 定义指标与计算公式 |
| 输入 | 026 变量表 |
| 输出 | 指标字典（公式+取值范围+解读方向） |
| 产物路径 | outputs/027_metrics.md |
| 验收标准 | 每个指标有公式；主指标唯一且预先声明（防事后换指标） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`027_metric_definition/s027_metric_definition.py`
- 是否需人工参与：`是`
- 独立自测：`python 027_metric_definition/s027_metric_definition.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:03+00:00 |
| 结束(UTC) | 2026-12-27T05:01:03+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 指标定义、公式、代入值与预注册声明均来自输入材料；程序只做解析、安全求值、指纹冻结与验收，不代写研究判断 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_metric_has_parseable_formula | 是 | 4/4 个指标有公式且可解析出变量 | 027_metrics.csv |
| formula_variables_in_registry | 是 | 变量引用问题 0 条；可用变量表来源 LOCAL_REGISTRY_FALLBACK，变量数 8 | 027_verification.json |
| primary_metric_exactly_one | 是 | primary 数量 1：['M01'] | 027_metrics.json |
| primary_matches_preregistration | 是 | 当前主指标 ['M01']，声明主指标 M01 | 027_freeze.json |
| predeclaration_before_all_results | 是 | 预先声明成立 True，结果时间戳 3 个 | 027_verification.json |
| frozen_fingerprint_equals_current | 是 | 冻结 42955d683b9c / 当前 42955d683b9c | 027_freeze.json |
| recorded_fingerprint_equals_frozen | 是 | 归档 42955d683b9c / 冻结复算 42955d683b9c | 027_freeze.json |
| no_posthoc_definition_changes | 是 | 事后变更 0 处，冻结/当前指标数 4/4 | 027_freeze.json |
| all_evaluations_match_reference | 是 | 8/8 组代入值与参考值一致 | 027_evaluations.csv |
| security_probes_all_intercepted | 是 | 4/4 条安全/除零探针按预期拦截 | 027_formula_probes.csv |
| dimension_consistency_all_metrics | 是 | 量纲不一致 0 条 | 027_verification.json |
| direction_enum_all_valid | 是 | 4/4 个指标方向合法 | 027_verification.json |
| formula_normalization_idempotent | 是 | 规范化幂等 True | 027_verification.json |
| no_duplicate_metric_definitions | 是 | 等价重复组 0，分组数 4 | 027_verification.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 027_metrics.json |
| metric_csv_row_count_matches | 是 | CSV 行数 4 应等于指标数 4 | 027_metrics.csv |
| evaluation_csv_row_count_matches | 是 | CSV 行数 8 应等于复算记录数 8 | 027_evaluations.csv |
| markdown_lists_all_metrics | 是 | Markdown 报告包含全部指标 ID | 027_metrics.md |
| markdown_names_primary_metric | 是 | Markdown 报告明确写出预先声明的主指标 | 027_metrics.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 027_metrics.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 027_metrics.md |
| report_declares_variable_source | 是 | 报告声明变量表来源 LOCAL_REGISTRY_FALLBACK | 027_metrics.md |
| approval_record_complete | 是 | 人工审批记录校验问题 0 条 | 027_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 100/100 通过 | 027_self_test.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 027_verification.json |
| main_artifact_exists | 是 | 主产物 027_metrics.md 存在 | 027_metric_definition/outputs/027_metrics.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_026'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 027_evaluations.csv | 587 | 914dd54574b61d5933d11a91df5b88bfff542501dabcb2a58249681e00d90822 |
| 027_formula_probes.csv | 430 | 08dc44c09eeaef93f165eedaa47c8d5a5f5cf521226bc66c989f0b908e00fb71 |
| 027_freeze.json | 1866 | f66dcbbbd12627be36da671a09c4167f8f13abf48180fed8e8414119ad25ec63 |
| 027_metrics.csv | 1093 | 8fc8c6cca3a9327de6840b797f4587a61831783222c7b0fd5169ba499e6a03ec |
| 027_metrics.json | 17811 | d6566b0a0e530ecbb3e37092faccc3f17cdc12b66f13fca51307af7c0c1a74b3 |
| 027_metrics.md | 13430 | 87861391dd46d8ff562f7d397d665496d1d050fa03de3d2e06350dcbab7cb17a |
| 027_self_test.json | 27919 | b28f2c1d7d27fa260a04000b79ea6fee5c849543caafe9e1dd809d02ab4f4946 |
| 027_verification.json | 4465 | 7474a63199ea3b1761337a6db6873e1aa2a00d25dcc4e4d3a29a2a7d102248dc |
| _manifest.json | 1726 | ee6542ead7c94af721944eed355cccc05d0216b04d7633fd4988395857166851 |
| _result.json | 7394 | 41037397a4a3a21b6dfb07adae16429a29caa9ac051f6d9b7b85c21a7b0eb8b9 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| current_fingerprint | 42955d683b9c03ca1003d9903c63b5560c076f6f242d227eb3a018f3d75ce084 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "027_input", "origin": "RESEARCHER_INPUT", "path": "inputs/027_input.json", "rows": 1, "sha256": "ef754987fc56b98ecf740c5a176f658c26dc21c75ee9efd97f76c9e0e01abf11"}, {"name": "upstream_026", "origin": "UPSTREAM_STEP_026", "path": "026_operationalization/outputs/026_variables.json", "rows": 1, "sha256": "5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10"}] |
| duplicate_group_count | 0 |
| evaluation_count | 8 |
| evaluation_matched | 8 |
| freeze_clean | True |
| frozen_fingerprint | 42955d683b9c03ca1003d9903c63b5560c076f6f242d227eb3a018f3d75ce084 |
| metric_count | 4 |
| mode | real |
| posthoc_change_count | 0 |
| predeclaration_ok | True |
| primary_metric_id | M01 |
| primary_unique | True |
| probe_count | 4 |
| probe_intercepted | 4 |
| schema_error_count | 0 |
| self_test_passed | 100 |
| self_test_total | 100 |
| upstream_available | False |
| variable_source | LOCAL_REGISTRY_FALLBACK |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 027_input | inputs/027_input.json | RESEARCHER_INPUT | ef754987fc56b98ecf740c5a176f658c26dc21c75ee9efd97f76c9e0e01abf11 |
| upstream_026 | 026_operationalization/outputs/026_variables.json | UPSTREAM_STEP_026 | 5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10 |

## 8. 复现命令

```bash
python -m research_agent run 27 --selftest
python 027_metric_definition/s027_metric_definition.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
