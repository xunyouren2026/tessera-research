# 019 structured_extraction · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 019/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 每篇提取问题/方法/数据/样本/结论/局限 |
| 输入 | 018 纳入集 |
| 输出 | 结构化提取表 |
| 产物路径 | outputs/019_extractions.json |
| 验收标准 | 六列齐全；每个字段标注来源（章节/摘要）；无信息填「未报告」不留空 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`019_structured_extraction/s019_structured_extraction.py`
- 是否需人工参与：`是`
- 独立自测：`python 019_structured_extraction/s019_structured_extraction.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:00+00:00 |
| 结束(UTC) | 2026-12-27T05:01:00+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 字段值、来源定位、原文引句、抽取人与复核人均来自输入材料；程序只做形式校验、逐字引句定位、单位量纲规范化与结构化复算，不代写研究内容，不裁决冲突值 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_records_match | 是 | 主产物记录数 4 / 实际 4，表单版本 1.2.0 | 019_extractions.json |
| six_core_columns_complete | 是 | 每篇覆盖六列核心列 6 列 | 019_six_columns.csv |
| every_field_has_source_locator | 是 | 64/64 字段带章节/页码/段落/表号 | 019_field_matrix.csv |
| every_value_field_quote_verified | 是 | 33/33 有值字段引句逐字定位通过 | 019_verification.json |
| no_forged_quotes | 是 | 非空引句 33 条，未定位 0 条 | 019_verification.json |
| missing_explicitly_marked_no_blanks | 是 | 缺失字段 31 个全部显式标记，无未标记空值 | 019_missing_stats.json |
| missing_stats_recomputable_from_csv | 是 | CSV 复算缺失 31，统计 31；CSV 行 64 / 单元格 64 | 019_field_matrix.csv |
| unit_dimension_normalization_applied | 是 | 1/1 数值字段完成量纲规范化 | 019_consistency.json |
| reviewer_independence | 是 | 4/4 篇抽取人与复核人相互独立 | 019_extractions_detail.json |
| form_version_and_fingerprint_consistent | 是 | 全部记录表单版本兼容，主产物指纹与当前表单一致 | 019_extractions.json |
| conflicts_recorded_with_review_state | 是 | 冲突 0 组均带复核状态并保留双方取值 | 019_conflicts.json |
| consistency_reports_complete | 是 | 一致性报告 7 / 应报 7 字段 | 019_consistency.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 019_verification.json |
| structured_json_roundtrip | 是 | 主产物全部记录反序列化后与写入内容一致 | 019_extractions.json |
| module_self_test_all_passed | 是 | 内嵌自测 135/135 通过，用例数 135 >= 40 | 019_self_test.json |
| report_contains_all_records | 是 | Markdown 报告包含全部 4 篇记录 id | 019_extractions.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 019_extractions.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 019_extractions.md |
| main_artifact_exists | 是 | 主产物 019_extractions.json 存在 | 019_structured_extraction/outputs/019_extractions.json |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_018'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 019_conflicts.json | 559 | 2426d9359e389d2cb44c3753e3c35b8eef536e3f95bf9bf67168cfa9b99d4eec |
| 019_consistency.json | 4200 | 593cff782426074d2bb6d9d4bbbf72a3d20ee3dbfd6cb2b8fa006cdc704240a9 |
| 019_extractions.json | 199175 | f2aa417ad07fcead231595ad397228f67f55274f4ab10eb1f007743c53facab4 |
| 019_extractions.md | 19999 | a2db722c4ce0854574ef580be3133194d5b3d6f8f698da3fbf145e96dc78257c |
| 019_extractions_detail.json | 101794 | c618e37cb4e38c3ab52f66a731d52862c7b18a42f8dba8adca2cf08f060b00c8 |
| 019_field_matrix.csv | 23396 | 2c67c2b48863defcdca6f53079c51c25bb3c1115f12adca703c5d128af03cc2d |
| 019_missing_stats.json | 3980 | 885f00ca5a2d820d3f495c423f5758bde48b5756663d004b9a6758074fa2425e |
| 019_records.jsonl | 56125 | 0b9e4ed43e98a2873796c892d22ee8dbc6cf3e344e652ba4f31d99af39fa57ae |
| 019_self_test.json | 101944 | 2af4c91c77c1a5de2dcc2a88c03b3fd9afa46bf133c5b33c6c02b58064cb6a24 |
| 019_six_columns.csv | 5370 | d4e1ff690b0e801921ea86e3c004cb0b3e00e0967244aac303445be3042d4102 |
| 019_verification.json | 27252 | 0e8b794651101c04f6723e4c66a19c881ec18ed1a6c9e0142303aa957d14f503 |
| _manifest.json | 2379 | ac1011bd1cc632e7cefcd9162ebae0084e955885a77b3336c28025d30b97983a |
| _result.json | 6383 | 892efea9cb9557d1d9a93af2da648827a136ba3d26dce5cdb93dca172932bbc3 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| conflict_count | 0 |
| consistency_field_count | 7 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "019_input", "origin": "RESEARCHER_INPUT", "path": "inputs/019_input.json", "rows": 1, "sha256": "f972d36dd5db96b230abaafeff04c3b333215efb6d3ef759256fb090fead5317"}, {"name": "upstream_018", "origin": "UPSTREAM_STEP_018", "path": "018_fulltext_screening/outputs/018_screening_ft.csv", "rows": 1, "sha256": "58587036f5b8f33042e2dd2d1008d6eb894cd177a294ab1bcb2b507ba8b6d15a"}] |
| field_cell_count | 64 |
| field_count | 16 |
| form_fingerprint | b6dab3ad611705b69fcda4c2cb6a3d0f7a046bd759771a63d066575630f7586a |
| form_version | 1.2.0 |
| missing_cells | 31 |
| mode | real |
| overall_missing_rate | 0.484375 |
| quote_verbatim_count | 33 |
| quote_verified_count | 33 |
| record_count | 4 |
| schema_error_count | 0 |
| schema_warning_count | 0 |
| self_test_passed | 135 |
| self_test_total | 135 |
| six_core_columns | 6 |
| upstream_steps_used | [18] |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 019_input | inputs/019_input.json | RESEARCHER_INPUT | f972d36dd5db96b230abaafeff04c3b333215efb6d3ef759256fb090fead5317 |
| upstream_018 | 018_fulltext_screening/outputs/018_screening_ft.csv | UPSTREAM_STEP_018 | 58587036f5b8f33042e2dd2d1008d6eb894cd177a294ab1bcb2b507ba8b6d15a |

## 8. 复现命令

```bash
python -m research_agent run 19 --selftest
python 019_structured_extraction/s019_structured_extraction.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
