# 029 data_source_design · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 029/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 确定数据来源与采集方式 |
| 输入 | 028 |
| 输出 | 数据来源清单 + 采集协议 |
| 产物路径 | outputs/029_data_plan.md |
| 验收标准 | 来源合法可核（许可/伦理）；采集字段与 026 变量一一对应 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`029_data_source_design/s029_data_source_design.py`
- 是否需人工参与：`是`
- 独立自测：`python 029_data_source_design/s029_data_source_design.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:03+00:00 |
| 结束(UTC) | 2026-12-27T05:01:03+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 来源、字段、变量、许可证、审批号均来自输入材料；程序只做结构化、合法可核校验与一一对应复算，不代写研究内容、不代替人工审批 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_named_by_spec | 是 | 主产物 029_data_plan.md 存在且与 spec_of(29).artifact_rel 一致 | 029_data_plan.md |
| every_source_license_in_allowed_enum | 是 | 1/1 个来源许可证属于允许枚举 | 029_ethics_triggers.json |
| ethics_approval_present_when_required | 是 | 触发伦理审查的来源均具备格式合法的审批号 | 029_ethics_triggers.json |
| no_non_compliant_sources | 是 | 合规来源 1/1 | 029_compliance.csv |
| variable_field_one_to_one | 是 | 一一对应=True，缺失 0 个，多余 0 个 | 029_variable_mapping.json |
| no_field_definition_mismatch | 是 | 字段类型/单位/取值范围不一致 0 项 | 029_variable_mapping.json |
| no_duplicate_sources | 是 | 疑似重复来源 0 组（仅标记不删除） | 029_verification.json |
| every_source_has_valid_sampling_plan | 是 | 采样计划阻断级问题 0 条 | 029_verification.json |
| sensitive_sources_have_desensitization | 是 | 脱敏计划阻断级问题 0 条 | 029_verification.json |
| no_blocking_unresolved_items | 是 | 阻断级未决项 0 条 | 029_compliance_checklist.json |
| all_reliability_tiers_valid | 是 | 全部来源可靠性已按公开公式分级且分数在 [0,1] | 029_reliability.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 029_data_plan.json |
| field_csv_row_count_matches | 是 | 字段 CSV 行数 9 应等于采集字段总数 9 | 029_fields.csv |
| report_contains_all_source_ids | 是 | Markdown 报告包含全部数据源 ID | 029_data_plan.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 029_data_plan.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 029_data_plan.md |
| upstream_status_recorded | 是 | 可选上游 026/028 的存在性如实记录（缺失不阻塞） | 029_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 110/110 通过 | 029_self_test.json |
| main_artifact_exists | 是 | 主产物 029_data_plan.md 存在 | 029_data_source_design/outputs/029_data_plan.md |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_026', 'UPSTREAM_STEP_028'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 029_compliance.csv | 127 | cf7156567eb9e056a30bd4473fd4ff9a70531d24b8e7f18221cde691fb4392cd |
| 029_compliance_checklist.json | 1684 | 1bc479d7477c6969446435f4e6eabff0bf4bd0e1898b142dd60a292e171802ed |
| 029_data_plan.json | 11518 | 73d71bdd273d506802f6a12af8c2ef1158347fe5baf235457d91132a7a84a258 |
| 029_data_plan.md | 8818 | 4ef3869477e53ff068d3f99361e8aec29a7bff8b6eeda9530ee2132455dde4c0 |
| 029_ethics_triggers.json | 1306 | 8f41fa1145528da30b0aa85c95256816412300b1e76776e213594a27dfa48aa3 |
| 029_fields.csv | 828 | a536d1b844b08a8a7e891cae10f0fe032cec3d78946c14092e3db714343c57d3 |
| 029_reliability.csv | 139 | a5d0b4b0e53e76f2ed35c91e4d0e1a551252b454e4f98138a01cc77cb6a6f53a |
| 029_self_test.json | 26996 | 9e564ed1d820b1ae24472e3c80168fca87be923dd2d7a119e8541a2184b9a22b |
| 029_sources.csv | 608 | 6c7ec924c2540933da4e87fd4366ff3e820659ec10bd0465c8d874ede6013669 |
| 029_variable_mapping.json | 796 | 4ddfc207ba0e65cab2b9bc8e8561d476325a320c749e412ce30423e1a9c94f42 |
| 029_verification.json | 2048 | 281e8c421e96ee9ee8dc9b412f331562dcb889c7f3d6cd1a95958d0d59530234 |
| _manifest.json | 2364 | 29da1e489b445b2bedb27b4f53dcb2a8127170a07e877b53868cffff0e2033ea |
| _result.json | 6440 | 439a378b2aed3dc98281bbbb787194cf054439633b98dc4ff00dbb7df1f72338 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| compliant_source_count | 1 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "029_input", "origin": "RESEARCHER_INPUT", "path": "inputs/029_input.json", "rows": 1, "sha256": "81f181a5acd7c5b0041e84a88d17fc9d4b3c350858b495f5d8c18c88255d8be9"}, {"name": "upstream_026", "origin": "UPSTREAM_STEP_026", "path": "026_operationalization/outputs/026_variables.json", "rows": 1, "sha256": "5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10"}, {"name": "upstrea |
| duplicate_source_count | 0 |
| extra_field_count | 0 |
| field_count | 9 |
| field_definition_mismatch_count | 0 |
| mapping_one_to_one | True |
| missing_field_count | 0 |
| mode | real |
| self_test_passed | 110 |
| self_test_total | 110 |
| source_count | 1 |
| unresolved_item_count | 0 |
| upstream_026_available | True |
| upstream_028_available | True |
| variable_count | 9 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 029_input | inputs/029_input.json | RESEARCHER_INPUT | 81f181a5acd7c5b0041e84a88d17fc9d4b3c350858b495f5d8c18c88255d8be9 |
| upstream_026 | 026_operationalization/outputs/026_variables.json | UPSTREAM_STEP_026 | 5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10 |
| upstream_028 | 028_condition_design/outputs/028_conditions.json | UPSTREAM_STEP_028 | 1b16ce834c16b60d92d34f92b96839f9288b0969f37290ddf56b124588a55eb7 |

## 8. 复现命令

```bash
python -m research_agent run 29 --selftest
python 029_data_source_design/s029_data_source_design.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
