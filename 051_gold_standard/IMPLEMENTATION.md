# 051 gold_standard · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 051/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 解决分歧，形成金标准 |
| 输入 | 049/050 |
| 输出 | 金标准标注集 |
| 产物路径 | outputs/051_gold.json |
| 验收标准 | 每条分歧有裁决理由；金标准冻结并打版本 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`051_gold_standard/s051_gold_standard.py`
- 是否需人工参与：`是`
- 独立自测：`python 051_gold_standard/s051_gold_standard.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:24+00:00 |
| 结束(UTC) | 2026-12-27T04:27:24+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 金标准标签全部来自两方一致或人工裁决记录；多数/加权投票仅作对照，冻结集以 SHA-256 指纹登记并打版本 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| gold_items_nonempty | 是 | 金标准条目 12 条 | 051_gold.json |
| gold_item_count_equals_input | 是 | 输入 12 / 金标准 12 | 051_gold.json |
| every_sample_id_covered | 是 | ID 集合一致，缺失 []，多余 [] | 051_gold.json |
| agreement_plus_adjudicated_equals_total | 是 | 一致 4 + 裁决 8 = 12 | 051_verification.json |
| every_dispute_has_complete_adjudication | 是 | 逐条闭环 8/8 | 051_verification.json |
| every_dispute_reason_explainable | 是 | 理由最短 78 字，要求 >= 12 字 | 051_verification.json |
| every_dispute_rule_refs_exist | 是 | 依据规则存在性校验 8/8 | 051_verification.json |
| every_dispute_has_adjudicator | 是 | 裁决人登记 8/8 | 051_verification.json |
| every_dispute_date_valid | 是 | 有效日期 8/8 | 051_verification.json |
| adjudication_labels_within_enum | 是 | 裁决标签枚举合法 8/8 | 051_verification.json |
| relation_classes_valid | 是 | 关系分类分布 {'adopt_a': 2, 'adopt_b': 4, 'agreement': 4, 'third_label': 2} | 051_gold_records.csv |
| resolution_rate_full | 是 | 分歧解决率 1.0000 | 051_verification.json |
| version_semantic_format | 是 | 语义化版本 1.0.1 | 051_freeze_record.json |
| changelog_nonempty_and_versioned | 是 | 版本变更日志 2 条，末条版本 1.0.1 | 051_freeze_record.json |
| frozen_fingerprint_present | 是 | 冻结指纹 9788bc6e4491…，时间戳 2026-12-27T04:27:24+00:00 | 051_gold.json |
| frozen_fingerprint_matches_recomputed | 是 | 冻结指纹 == 磁盘重算指纹：9788bc6e4491… | 051_gold.json |
| freeze_integrity_current_no_violation | 是 | 冻结集当前内容未触发违规 | 051_freeze_record.json |
| tamper_detection_effective | 是 | 变更检测探针 4 项，三类变更均被判违规 | 051_verification.json |
| vote_results_recomputable | 是 | 多数/加权投票结果可从输入逐条重算复现 | 051_vote_comparison.csv |
| csv_row_count_matches | 是 | CSV 行数 12 / 金标准条目 12 | 051_gold_records.csv |
| jsonl_row_count_matches | 是 | JSONL 行数 8 / 裁决 8 | 051_adjudications.jsonl |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 051_gold_structured.json |
| report_states_acceptance_criterion | 是 | Markdown 回写验收标准与冻结指纹 | 051_gold.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 051_gold.md |
| module_self_test_all_passed | 是 | 内嵌自测 139/139 通过 | 051_self_test.json |
| main_artifact_exists | 是 | 主产物 051_gold.json 存在 | 051_gold_standard/outputs/051_gold.json |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 4 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_049', 'UPSTREAM_STEP_050'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 051_adjudications.jsonl | 6526 | 4ea31f172bf3b70ddf17ca9f91ed45ff6771bfa0ea748d0861431650f6156c9f |
| 051_freeze_record.json | 2145 | 64a79aef9a302ba7dcc43ef79e6ef79b611ebce7989145acb612a7d5f8744023 |
| 051_gold.json | 19958 | 439a970384c748b2bc06c3b191f8a618f43366dc310ba53606b42d86d61105d4 |
| 051_gold.md | 5541 | d06638fa411f6dd4ac00f6c3ec07ccac11fdb91a2acc5f2700e51c9187c5adad |
| 051_gold_records.csv | 1114 | e61335714648e5f9a9b8f0eb3aadf40f45249a5d1eb1e6f9dd905a085ff1f32e |
| 051_gold_structured.json | 19739 | 1b9151210307d5fb9ddea9f76811999e3c0b02f03442859d84dc763c6dc17399 |
| 051_self_test.json | 48958 | dca42fad6f185150fc23c6410b431126bc07b2b28d2094f5d6c3a6ca76ecfe3f |
| 051_verification.json | 4266 | caf633cdda2eeb0cbb456eb61a96d9fdd53948041f309cdad0e3805356edbd4d |
| 051_vote_comparison.csv | 580 | e898e73162f5c0225727136913cd8a5857b4706ba94d603a22c684ccf3bc498a |
| _manifest.json | 1950 | e87ae89d60728e2441a264c601089737ca569fa8e3cd4bc63e7f9567393c4dfa |
| _result.json | 7696 | 7720f88fc5de2b55657e3e26991bb0821c19f79c706982516c67672469bdfa4c |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origins | [{"name": "upstream_049", "origin": "UPSTREAM_STEP_049", "path": "049_eval_set_annotation/outputs/049_annotations_v1.json", "rows": 1, "sha256": "704c66e243036ede21605480b9ea441e007f8e4688c30894be8839c92bccad5e"}, {"name": "upstream_050", "origin": "UPSTREAM_STEP_050", "path": "050_second_annotator/outputs/050_agreement.json", "rows": 1, "sha256": "91b492c13f4f0a3143ccf3b3e9d1fa7004e49c27eca78c20d |
| disputes | 8 |
| freeze_consistent | True |
| frozen_at | 2026-12-27T04:27:24+00:00 |
| frozen_fingerprint | 9788bc6e449180433aeefabb884fb6b2b43ee464c1314c068e425ca8a3512633 |
| gold_items | 12 |
| input_samples | 12 |
| mode | selftest |
| resolution_rate | 1.0 |
| resolved_disputes | 8 |
| self_test_passed | 139 |
| self_test_total | 139 |
| tamper_detection_effective | True |
| upstream_049_available | True |
| upstream_050_available | True |
| version | 1.0.1 |
| version_id | gold-standard-1.0.1 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| upstream_049 | 049_eval_set_annotation/outputs/049_annotations_v1.json | UPSTREAM_STEP_049 | 704c66e243036ede21605480b9ea441e007f8e4688c30894be8839c92bccad5e |
| upstream_050 | 050_second_annotator/outputs/050_agreement.json | UPSTREAM_STEP_050 | 91b492c13f4f0a3143ccf3b3e9d1fa7004e49c27eca78c20d76d3598f3fc05f5 |
| 051_input | selftest_inputs/051_input.json | SYNTHETIC_SELFTEST | 08b778e43c8b889795598f138f75e97ef2d5ffb91ddeffcd95456252d2973e59 |
| 051_previous_freeze | selftest_inputs/051_previous_freeze.json | SYNTHETIC_SELFTEST | 5c4eb9018b47359b7791eb9bd776e163233c6cf7167a17a8dfbac83765068ca3 |

## 8. 复现命令

```bash
python -m research_agent run 51 --selftest
python 051_gold_standard/s051_gold_standard.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
