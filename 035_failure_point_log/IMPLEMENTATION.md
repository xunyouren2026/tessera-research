# 035 failure_point_log · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 035/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 记录预实验失败点 |
| 输入 | 034 日志 |
| 输出 | 失败点清单 |
| 产物路径 | outputs/035_failures.jsonl |
| 验收标准 | 每个失败点有时间/原因/影响面；只追加不删除 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`035_failure_point_log/s035_failure_point_log.py`
- 是否需人工参与：`否`
- 独立自测：`python 035_failure_point_log/s035_failure_point_log.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:39+00:00 |
| 结束(UTC) | 2026-12-27T04:37:40+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 失败点三要素逐条校验；主产物 open('a') 逐行 flush 追加，历史行不删不改，哈希链逐条可复核，断链即报错 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_jsonl_nonempty | 是 | 主产物 JSONL 记录数 7 | 035_failures.jsonl |
| every_record_has_full_schema | 是 | 每条记录含 ID/UTC 时间/来源步骤/阶段/原因分类/描述/影响面/严重度/证据引用/状态及链字段 | 035_failures.jsonl |
| every_failure_has_parsable_time | 是 | 每个失败点时间均为可解析的 ISO8601 带时区时间 | 035_failures.jsonl |
| every_failure_has_cause | 是 | 每个失败点原因描述非空且原因分类合法 | 035_failures.jsonl |
| every_failure_has_impact_in_enum | 是 | 每个失败点影响面属于允许枚举集合 | 035_failures.jsonl |
| every_record_hash_fields_hex64 | 是 | 每条 prev_hash/record_hash 均为 64 位十六进制 | 035_failures.jsonl |
| hash_chain_intact | 是 | 哈希链复核长度 7，断链信息 None | 035_failures.jsonl |
| append_final_equals_initial_plus_new | 是 | 追加后 7 = 追加前 7 + 新增 0 | 035_append_audit.json |
| append_prefix_lines_byte_identical | 是 | 前 N 行字节完全一致、历史内容哈希不变 | 035_append_audit.json |
| append_history_count_monotonic | 是 | 历史行计数单调不减（只追加不删除） | 035_append_audit.json |
| append_uses_true_append_mode | 是 | 主产物以 open('a') 逐行 flush 追加，未整体重写覆盖 | 035_append_audit.json |
| append_audit_chain_valid | 是 | 审计记录链有效，链长 7 | 035_append_audit.json |
| history_rows_never_removed | 是 | 读回行数与审计一致，历史前缀 SHA-256 前后相同 | 035_append_audit.json |
| duplicates_marked_not_deleted | 是 | 重复观测 1 条均标记 duplicate_of 且历史保留 | 035_summary.json |
| no_duplicate_data_rows_in_jsonl | 是 | 主产物无同指纹重复数据行（重复只登记不追加） | 035_failures.jsonl |
| impact_distribution_sums_to_total | 是 | 影响面分布合计 7 等于记录数 7 | 035_summary.json |
| cause_distribution_sums_to_total | 是 | 原因分类统计合计等于记录数 | 035_summary.json |
| csv_row_count_matches_jsonl | 是 | CSV 行数 7 应等于 JSONL 记录数 7 | 035_failures.csv |
| markdown_contains_all_ids_and_origin | 是 | Markdown 报告含全部失败点 ID 与数据来源 | 035_failures.md |
| markdown_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 035_failures.md |
| verification_chain_report_ok | 是 | 核验记录声明链复核通过并登记状态机 | 035_verification.json |
| status_machine_terminal_rejects | 是 | resolved 为终态，拒绝任何后续动作 | 035_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 111/111 通过 | 035_self_test.json |
| main_artifact_exists | 是 | 主产物 035_failures.jsonl 存在 | 035_failure_point_log/outputs/035_failures.jsonl |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_034'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 035_append_audit.json | 635 | 447281b7d947f9195579eb4c86457ab42c82e4056b0526deea5bc42b56405ccb |
| 035_failures.csv | 3352 | 6327c53bce18f7c16a2f886edef5dd95c7bc97b770ffb7638671966774f1e233 |
| 035_failures.jsonl | 5015 | d2f84181533a178f274360abe22c5663d2f5ae12ad1d0a95139b1b9c4ac122f9 |
| 035_failures.md | 4403 | 44e20f56a1e48773631d414091149fa3c3ceba43923fcce1e150ff8ba90076c2 |
| 035_self_test.json | 26820 | 232e6b49cc8f22381a1d3b1d235d86764192e52474c1f2fdd45b5c7eef436124 |
| 035_summary.json | 2444 | 0daab7e65a5cbb207689c02fcea072d6366d4e728a112af7ab34fb44b3ef8f01 |
| 035_verification.json | 2574 | 9cbd1678c8d4966db5471ba58d2e1e40c52c3f7259c325da1710c1597765fc5b |
| _manifest.json | 1522 | 7b31aa8ab0a66522b3721e86ea8a3c62715696fa713c0c6002323b428e8f55c1 |
| _result.json | 8026 | 46fe693c51d6b3acdd63a2bfe9be8c94612f423def0ba5e0b2ce0126a56a467a |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| appended_count | 0 |
| chain_tail_hash | dae1dab48eb5e03e6eb1aba0a53dcbc9f411a2ec116969bc33b60354758a4489 |
| chain_valid | True |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "035_input", "origin": "RESEARCHER_INPUT", "path": "inputs/035_input.json", "rows": 1, "sha256": "c3c31de3d95150e0733ec59e5f20ff0949f1c6375e45c9810ca674181c4eb27e"}, {"name": "upstream_034", "origin": "UPSTREAM_STEP_034", "path": "034_pilot_experiment/outputs/034_pilot_logs", "rows": 9, "sha256": "979297c04441e07bfdc36df1f5e27a9293555026f44f39be1824cf31c71216b0"}] |
| distribution | {"by_cause_category": {"calibration": 1, "data_loss": 1, "encoding": 1, "environment": 1, "instrument": 1, "protocol_deviation": 1, "software": 1}, "by_impact": {"data_integrity": 2, "operational": 1, "resource": 1, "safety": 1, "schedule": 1, "scientific_validity": 1}, "by_phase": {"pilot_analysis": 1, "pilot_report": 1, "pilot_review": 0, "pilot_run": 4, "pilot_setup": 1}, "by_severity": {"criti |
| duplicate_count | 1 |
| failure_count | 7 |
| final_lines | 7 |
| history_content_hash_unchanged | True |
| history_count_monotonic | True |
| initial_lines | 7 |
| mode | real |
| prefix_line_matches | True |
| self_test_passed | 111 |
| self_test_total | 111 |
| upstream_034_available | True |
| upstream_034_evidence_refs | ["034_run_log.jsonl"] |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 035_input | inputs/035_input.json | RESEARCHER_INPUT | c3c31de3d95150e0733ec59e5f20ff0949f1c6375e45c9810ca674181c4eb27e |
| upstream_034 | 034_pilot_experiment/outputs/034_pilot_logs | UPSTREAM_STEP_034 | 979297c04441e07bfdc36df1f5e27a9293555026f44f39be1824cf31c71216b0 |

## 8. 复现命令

```bash
python -m research_agent run 35 --selftest
python 035_failure_point_log/s035_failure_point_log.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
