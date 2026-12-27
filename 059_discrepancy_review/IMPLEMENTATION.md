# 059 discrepancy_review · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 059/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 人工复核不一致输出，记录原因 |
| 输入 | 057/058 |
| 输出 | 分歧样本复核记录 |
| 产物路径 | outputs/059_discrepancy_review.md |
| 验收标准 | 抽样或全量分歧复核；每条分歧归类（标注错/系统缺陷/边界案例） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`059_discrepancy_review/s059_discrepancy_review.py`
- 是否需人工参与：`是`
- 独立自测：`python 059_discrepancy_review/s059_discrepancy_review.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 分歧配对、三分类、守恒与闭环校验均基于输入材料真实复算；分类理由与人工复核状态来自输入，程序不代人评审；上游 057/058 缺失已如实记录 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| input_schema_valid | 是 | 结构错误 0 条；两系统逐条结果已装载 | 059_discrepancy_review.json |
| pairing_no_orphan_no_duplicate | 是 | 按样本 ID 对齐，无孤儿 ID、无重复 ID | 059_discrepancy_review.json |
| discrepancies_detected | 是 | 检出分歧 9 条，与配对复算一致 | 059_discrepancy_review.json |
| pairing_conservation | 是 | 共同样本数 = 一致数 + 分歧数 | 059_discrepancy_review.json |
| discrepancy_ids_unique_sequential | 是 | 分歧 ID 唯一且连续编号 | 059_discrepancy_review.json |
| review_mode_declared | 是 | 复核模式 full 与参数成文且合法 | 059_discrepancy_review.json |
| review_params_written_to_artifact | 是 | 模式/比例/种子已写入结构化产物并可复算 | 059_discrepancy_review.json |
| full_review_coverage | 是 | 复核覆盖 9/9，全量覆盖且复核 ID 无重复 | 059_discrepancy_review.json |
| sampling_path_truly_executed | 是 | 固定种子抽样真实执行：无重复、比例可复算、确定性 | 059_verification.json |
| every_discrepancy_classified_once | 是 | 每条分歧恰好归入三类之一；未归类 0 条 | 059_discrepancy_review.json |
| classification_evidence_complete | 是 | 每条分类具备命中规则、证据与理由 | 059_discrepancy_details.jsonl |
| distribution_conservation | 是 | 分歧总数 9 = 三类之和 9 = 已复核数 9 | 059_discrepancy_review.json |
| three_category_sum_matches_review_set | 是 | 分类分布三类之和等于复核集合大小 | 059_discrepancy_review.json |
| reviewed_count_matches_review_set | 是 | 已复核数等于复核集合大小 | 059_discrepancy_review.json |
| status_consistency_clean | 是 | 一致性违规 0 条；未复核不得标 resolved | 059_verification.json |
| no_resolved_without_review | 是 | 7 条 resolved 均经 reviewed 且字段齐全 | 059_verification.json |
| terminal_state_rejects_action | 是 | 终态 resolved 拒绝任何后续动作（真实探测） | 059_verification.json |
| state_machine_replay_matches | 是 | 状态机重放终态与记录状态逐条一致 | 059_verification.json |
| engine_record_agreement | 是 | 引擎分类与人工记录不一致 0 条 | 059_discrepancy_details.jsonl |
| review_record_schema_complete | 是 | 复核记录十字段 schema 完整 | 059_review_records.csv |
| review_records_cover_review_set | 是 | 复核记录集合与复核集合完全一致 | 059_review_records.csv |
| csv_row_count_matches | 是 | CSV 行数 9 应等于复核记录数 9 | 059_review_records.csv |
| jsonl_row_count_matches | 是 | JSONL 行数 9 应等于分歧数 9 | 059_discrepancy_details.jsonl |
| structured_json_roundtrip | 是 | 分歧与复核记录 JSON 往返一致 | 059_discrepancy_review.json |
| upstream_cross_check_recorded | 是 | 057/058 上游可用/不可用如实记录，未伪造 | 059_verification.json |
| markdown_contains_acceptance | 是 | Markdown 回写原始验收标准，便于人工复核 | 059_discrepancy_review.md |
| markdown_contains_all_categories | 是 | 报告包含三分类枚举名称 | 059_discrepancy_review.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 059_discrepancy_review.md |
| module_self_test_all_passed | 是 | 内嵌自测 103/103 通过 | 059_self_test.json |
| main_artifact_exists | 是 | 主产物 059_discrepancy_review.md 存在 | 059_discrepancy_review/outputs/059_discrepancy_review.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 29 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_057', 'UPSTREAM_STEP_058'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 059_classification_rules.json | 1337 | 4618f85d8a7690380ef4c3d29e9f62cddfcbdeeb97c7bfefdde1041c35da588f |
| 059_discrepancy_details.jsonl | 7713 | 57c64872297b9280bdb23563724e8cb2369957825b4a4502551f43be41fd3441 |
| 059_discrepancy_review.json | 21414 | 146341577ffc55595c110ee46b209bd0d53ef622fbd6c1ab368a0517ad262380 |
| 059_discrepancy_review.md | 15248 | 8190755da8a0c0e4b5a5f7d150ed17156684c514a0a9ffa4d4e244b0c5a2260a |
| 059_review_records.csv | 2128 | 7c7d90aa7a4a819b39f43b48b5158b79e71a39ab3626b2804ef08960bad48f2f |
| 059_self_test.json | 23911 | f83fcc5c4bd3ec97c795eba6abadd41504a047b16b86c0c7b7aa2a8bc970dbe0 |
| 059_verification.json | 1417 | fa957e01b8564db960bed93de5c84ea8258bc4d89af523d86b12d8ca25fde5b5 |
| _manifest.json | 1571 | 52360b63e39520d82937f80a7ff69bdbaf18ac0eb4810da4afa5b04eaf140cef |
| _result.json | 8637 | 0223accbac76c3dfad155359e725dfcbcd56a9ced71f512bddc840b76576db89 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| annotation_error | 3 |
| boundary_case | 4 |
| conservation_holds | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "059_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/059_input.json", "rows": 1, "sha256": "a9a48c4a00ebf32f3275ac3537ad32fb2750ad299d02223bd3bcc9ab961e1b42"}, {"name": "upstream_057", "origin": "UPSTREAM_STEP_057", "path": "057_baseline_full_run/outputs/057_baseline_results.json", "rows": 1, "sha256": "39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f"},  |
| mode | selftest |
| review_coverage | 1.0 |
| review_mode | full |
| review_set_size | 9 |
| reviewed_count | 9 |
| self_test_passed | 103 |
| self_test_total | 103 |
| status_violations | 0 |
| system_defect | 2 |
| terminal_state_rejects | True |
| total_discrepancies | 9 |
| unclassified | 0 |
| upstream_057_available | True |
| upstream_058_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 059_input | selftest_inputs/059_input.json | SYNTHETIC_SELFTEST | a9a48c4a00ebf32f3275ac3537ad32fb2750ad299d02223bd3bcc9ab961e1b42 |
| upstream_057 | 057_baseline_full_run/outputs/057_baseline_results.json | UPSTREAM_STEP_057 | 39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f |
| upstream_058 | 058_improved_full_run/outputs/058_improved_results.json | UPSTREAM_STEP_058 | a5275ad89af728fc9da5bbbc2866a50c4f947097e5814eb38a19626009317618 |

## 8. 复现命令

```bash
python -m research_agent run 59 --selftest
python 059_discrepancy_review/s059_discrepancy_review.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
