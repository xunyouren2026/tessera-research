# 031 annotation_protocol_v1 · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 031/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 设计标注规范与歧义处理 |
| 输入 | 028/029 |
| 输出 | 标注手册 v1 |
| 产物路径 | outputs/031_annotation_v1.md |
| 验收标准 | 每个标签有定义+正例+反例+边界规则；歧义处理流程成文 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`031_annotation_protocol_v1/s031_annotation_protocol_v1.py`
- 是否需人工参与：`否`
- 独立自测：`python 031_annotation_protocol_v1/s031_annotation_protocol_v1.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:20+00:00 |
| 结束(UTC) | 2026-12-27T04:37:20+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 标签定义/正例/反例/边界规则/歧义流程均来自输入材料；程序只做四要素校验、正反例冲突检测、边界覆盖、状态机、冲突图、来源定位、指纹与多格式渲染，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_tag_has_definition | 是 | 标签数 4，定义字数 [84, 79, 107, 75] | 031_protocol_v1.json |
| every_tag_has_positive_examples | 是 | 每个标签均有非空正例 | 031_protocol_v1.json |
| every_tag_has_negative_examples | 是 | 每个标签均有非空反例 | 031_protocol_v1.json |
| every_tag_has_boundary_rules | 是 | 每个标签均有非空边界规则 | 031_protocol_v1.json |
| four_elements_complete_no_gap | 是 | 四要素缺失/非法 0 条（缺任一即不合格） | 031_verification.json |
| no_positive_negative_conflict | 是 | 正例/反例硬冲突 0 条（含规范化与激进规范化比对） | 031_conflicts.json |
| boundary_tag_coverage_full | 是 | 标签级边界覆盖率 1.0000 | 031_boundary_coverage.json |
| no_empty_boundary_rules | 是 | 空边界规则 0 条 | 031_boundary_coverage.json |
| ambiguity_flow_four_parts_documented | 是 | 触发条件/裁决人/裁决依据/归档四要素齐全且状态机合法 | 031_annotation_v1.md |
| ambiguity_terminal_rejects_action | 是 | 终态 archived 再次推进被拒=True | 031_ambiguity_cases.json |
| relation_graph_no_cycles | 是 | 层级环 0 个 | 031_relations.jsonl |
| mutual_exclusion_symmetric | 是 | 互斥不对称 0 条 | 031_relations.jsonl |
| no_hierarchy_mutual_conflict | 是 | 祖先-互斥冲突/未知目标/自父节点合计 0 | 031_relations.jsonl |
| example_provenance_traceable | 是 | 可追溯示例 16/16 | 031_provenance.json |
| protocol_fingerprint_consistent | 是 | 指纹复算一致且为 64 位 sha256 摘要 | 031_protocol_v1.json |
| fingerprint_and_version_in_json | 是 | 结构化 JSON 含指纹与合法版本号 | 031_protocol_v1.json |
| protocol_json_roundtrip | 是 | 协议及全部 dataclass JSON 往返一致 | 031_protocol_v1.json |
| module_self_test_all_passed | 是 | 内嵌自测 117/117 通过 | 031_self_test.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 031_verification.json |
| report_contains_all_tags | 是 | Markdown 手册包含全部标签 ID 与名称 | 031_annotation_v1.md |
| report_declares_fingerprint_and_origin | 是 | 报告声明协议指纹与数据血缘 | 031_annotation_v1.md |
| tags_csv_row_count_matches | 是 | 标签 CSV 行数 4 应等于标签数 4 | 031_tags.csv |
| examples_csv_row_count_matches | 是 | 示例 CSV 行数 16 应等于示例数 16 | 031_examples.csv |
| relations_jsonl_parsable | 是 | 关系 JSONL 记录 7 条，均可按行解析 | 031_relations.jsonl |
| main_artifact_exists | 是 | 主产物 031_annotation_v1.md 存在 | 031_annotation_protocol_v1/outputs/031_annotation_v1.md |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 24 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_028', 'UPSTREAM_STEP_029'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 031_ambiguity_cases.json | 5174 | 0d01c46427db686d926deddf1d317438b716ef7e270c854554095c6d0d279c0a |
| 031_annotation_v1.md | 22002 | 080c1f68a20650f2088ccd0ef5eec50302113751d81483d9a41bdd8c4f6d726e |
| 031_boundary_coverage.json | 980 | 53da27a09fcb0bdb8592d101e4845beec82bc4fefd40bdc1f1b8c0e2877aacd6 |
| 031_conflicts.json | 255 | 8e9e010c52220b6ac2a1258d8ab536477cabb26eb62407de6c9bb7de2277244b |
| 031_examples.csv | 4326 | 1b6a5083909523edd810335b46a5b8ce168a1a06560c0fdb839dae5114d2fd7f |
| 031_protocol_v1.json | 19454 | 0b3540caebb4907f0c8cd52391abe2cd240a9a50997c7dbf59c2debf04a1a26b |
| 031_provenance.json | 7260 | 56ee042165a4d1679eb1a5a7906a5f13ef8457596ed7670c8cddf1fa36d9c5ae |
| 031_relations.jsonl | 561 | 01705137be018af6612f80874f7d623a0339aa0b5c7bc4c58d5fa34f98163511 |
| 031_self_test.json | 53059 | 795fae480072fad3ba293756e9db80f3e6a01fc4aca3bb97aadf8cabf3e40749 |
| 031_tags.csv | 1842 | bdebba3b077dbde3746ee24b9ecf986917891f5831af29232435efd52441b600 |
| 031_verification.json | 15493 | 3a06ab3b2ad0fcf25c5a5d112881a21ad1e4627ccc9b5922ed1ab6a4a8f7c83e |
| _manifest.json | 2364 | f1b3618ed77753f61f08cf505afe86b8b1c7c74198034c0978df30d16c2b89af |
| _result.json | 7939 | 04ccab0cb436955daf1558a77796b77484d7d8442777207eed41e7dffa6958c0 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| ambiguity_terminal_rejected | True |
| ambiguity_transitions | 3 |
| boundary_category_coverage | 1.0 |
| boundary_rule_count | 12 |
| boundary_tag_coverage | 1.0 |
| completeness | 1.0 |
| conflict_count | 0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "031_input", "origin": "RESEARCHER_INPUT", "path": "inputs/031_input.json", "rows": 1, "sha256": "0c91059336abdfaa067195cc30787b102932556f5d70a3e7c238c168c0a88d5b"}, {"name": "upstream_028", "origin": "UPSTREAM_STEP_028", "path": "028_condition_design/outputs/028_conditions.json", "rows": 1, "sha256": "dd7f80fa564ddab73469441f8a91768d30c98cf55aebc46b301eb5f2a314781e"}, {"name": "upstream |
| empty_boundary_rules | 0 |
| example_count | 16 |
| hard_conflict_count | 0 |
| mode | real |
| protocol_fingerprint | 1c3f708869135ad636efb3fbf3b42d1d1aeb4406687f087bac5135a057c470ea |
| provenance_coverage | 1.0 |
| provenance_missing | 0 |
| relation_components | 1 |
| relation_cycles | 0 |
| relation_hierarchy_edges | 0 |
| relation_mutual_edges | 6 |
| schema_errors | 0 |
| schema_warnings | 0 |
| self_test_passed | 117 |
| self_test_total | 117 |
| tag_count | 4 |
| upstream_028_available | True |
| upstream_029_available | True |
| upstream_notes | ["upstream_028: available", "upstream_029: available"] |
| version | v1.0.0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 031_input | inputs/031_input.json | RESEARCHER_INPUT | 0c91059336abdfaa067195cc30787b102932556f5d70a3e7c238c168c0a88d5b |
| upstream_028 | 028_condition_design/outputs/028_conditions.json | UPSTREAM_STEP_028 | dd7f80fa564ddab73469441f8a91768d30c98cf55aebc46b301eb5f2a314781e |
| upstream_029 | 029_data_source_design/outputs/029_data_plan.md | UPSTREAM_STEP_029 | 12daf94299a1312652a928424ad3084c52d24c682400131f8dd064fbbf3a9ff4 |

## 8. 复现命令

```bash
python -m research_agent run 31 --selftest
python 031_annotation_protocol_v1/s031_annotation_protocol_v1.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
