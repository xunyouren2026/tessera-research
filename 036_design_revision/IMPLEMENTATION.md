# 036 design_revision · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 036/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 根据失败点调整设计 |
| 输入 | 035 |
| 输出 | 设计变更记录 + v2 设计 |
| 产物路径 | outputs/036_design_v2.md |
| 验收标准 | 每个失败点有「已解决/接受风险/变更设计」之一；变更影响面评估 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`036_design_revision/s036_design_revision.py`
- 是否需人工参与：`是`
- 独立自测：`python 036_design_revision/s036_design_revision.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:40+00:00 |
| 结束(UTC) | 2026-12-27T04:37:40+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 三态处置状态机、覆盖率、影响面传播与版本指纹均基于输入真实复算；程序不代写设计决策，不伪造上游产物 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| all_failure_points_have_exactly_one_state | 是 | 恰好一个合法处置 3/3；缺失 0，多重 0，未知状态 0 | 036_verification.json |
| no_uncovered_failure_points | 是 | 未覆盖失败点 [] | 036_verification.json |
| coverage_ratio_is_complete | 是 | 处置覆盖率 1.000000 | 036_decisions.json |
| no_orphan_dispositions | 是 | 孤立处置 [] | 036_verification.json |
| all_disposition_states_in_enum | 是 | 状态枚举核对 3 项 | 036_verification.json |
| accepted_risk_fields_complete | 是 | 接受风险处置 1 条均含理由/证据引用/风险等级 | 036_verification.json |
| design_change_items_bound | 是 | 变更设计处置 1 条均绑定合法变更条目 | 036_verification.json |
| design_change_before_after_diff | 是 | 1 条变更均有前后差异与逐行 diff | 036_change_log.jsonl |
| change_kinds_are_valid | 是 | 变更类别集合 ['variable'] | 036_change_log.jsonl |
| decision_metadata_complete | 是 | 3 条处置的决策人/日期/证据引用校验 | 036_verification.json |
| all_decision_dates_parseable | 是 | 全部决策日期可由本地解析器还原为合法日历日期 | 036_decisions.json |
| decision_consistency_no_issues | 是 | 一致性问题 0 条 | 036_verification.json |
| decision_metadata_no_issues | 是 | 元数据问题 0 条 | 036_verification.json |
| impact_bfs_depths_recompute | 是 | 影响面 BFS 深度可复算一致 | 036_impact.json |
| impact_affected_nonempty | 是 | 受影响节点 3 个 | 036_impact.json |
| impact_max_depth_bounded | 是 | 最大传播深度 2 ≤ 配置上限 12 | 036_impact.json |
| cycle_detection_performed_and_consistent | 是 | 环检测已执行；has_cycle=False，环路径数=0 | 036_impact.json |
| topological_order_covers_acyclic_graph | 是 | 拓扑序覆盖 10/10 节点 | 036_impact.json |
| change_targets_all_mapped | 是 | 未映射变更目标 [] | 036_impact.json |
| version_fingerprint_recompute | 是 | v1 基线指纹可由当前设计状态重算一致 | 036_version.json |
| change_log_hash_chain_valid | 是 | 变更日志 1 条哈希链逐条复核 | 036_change_log.jsonl |
| change_log_jsonl_readback | 是 | JSONL 读回 1 条，应等于 1 | 036_change_log.jsonl |
| decision_matrix_csv_row_count | 是 | CSV 行数 3 应等于失败点数 3 | 036_decision_matrix.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 中的数据集可完整往返还原 | 036_decisions.json |
| markdown_contains_acceptance_criterion | 是 | 主产物回写原始验收标准，便于人工复核 | 036_design_v2.md |
| markdown_declares_data_origin | 是 | 主产物声明数据来源 RESEARCHER_INPUT | 036_design_v2.md |
| markdown_lists_uncovered_failure_points | 是 | 主产物显式列出未覆盖失败点栏目 | 036_design_v2.md |
| module_self_test_all_passed | 是 | 内嵌自测 121/121 通过 | 036_self_test.json |
| upstream_availability_recorded_honestly | 是 | 上游 035 可用性与交叉核对记录一致：True | 036_verification.json |
| main_artifact_exists | 是 | 主产物 036_design_v2.md 存在 | 036_design_revision/outputs/036_design_v2.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 29 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_035'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 036_change_log.jsonl | 1504 | 61ad7ba1923d6e260781c6ec54dc239dfa1aae695ba5d4d7447a9b21e0a95c02 |
| 036_decision_matrix.csv | 1054 | 3e9b71f0d9f971e0914085d224ca0ec3a566ed9830459969cc12d6674f749b32 |
| 036_decisions.json | 12178 | bc6c37d98fe7775b792cdd4ccc1f855a6c82583f89108ec98741f00398eab482 |
| 036_design_v2.md | 9585 | 8c72b479a40ebc05b3228f582ff9f442a28a1b97988450a79d41ff85f188bdf3 |
| 036_impact.json | 1761 | 2b64688c151a72e250082f1761284429d540e01baae28fc38afe9c0f84560be2 |
| 036_self_test.json | 30536 | 2dd433b3bd9168cee1520ad8f1e65182e9fda106a1df9195b1e60a5e82b6469d |
| 036_verification.json | 1923 | e4584d37dcd9c2cad5432162589d4318b1894a6f6f26f4000dbcfc829d78c7a4 |
| 036_version.json | 389 | 175cc4ce6c7e23877a70836ec27a5f49d978b01feff8b073a0f9ef04c211faee |
| _manifest.json | 1733 | 1dc4984d03d1e50ac7063178ba6b40979e1acc9adf0090f6c6286dfcf9d86712 |
| _result.json | 8397 | bc75769d243214a34237b06094b2f7cb401363f2bd372a71c5982ad8e5fb3ea3 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| base_fingerprint | dc26e84468705daa8cca750bf0f42d94f18d07f4986e9087bb7e03c3d6e7f92e |
| change_item_count | 1 |
| consistency_issue_count | 0 |
| coverage_ratio | 1.0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "036_input", "origin": "RESEARCHER_INPUT", "path": "inputs/036_input.json", "rows": 1, "sha256": "6cafa39e84057793f56535680235d1386e5d78efd708790017ac95d055eaab7a"}, {"name": "upstream_035", "origin": "UPSTREAM_STEP_035", "path": "035_failure_point_log/outputs/035_failures.jsonl", "rows": 1, "sha256": "d8689db3e3b0fa67f4d665b5b49a5d85bbf4e05b7c37d787e435ee8551194ca3"}] |
| decision_valid | True |
| disposition_count | 3 |
| exactly_one_count | 3 |
| failure_point_count | 3 |
| final_fingerprint | 863544809404e0ffab57d48a507a2c1eadc9ad00a142c7828249393a292ff7e1 |
| impact_affected_count | 3 |
| impact_cycle_count | 0 |
| impact_has_cycle | False |
| impact_max_depth | 2 |
| impact_reachable_count | 4 |
| metadata_issue_count | 0 |
| mode | real |
| orphan_count | 0 |
| self_test_passed | 121 |
| self_test_total | 121 |
| state_counts | {"accepted_risk": 1, "design_change": 1, "resolved": 1} |
| uncovered_count | 0 |
| unmapped_target_count | 0 |
| upstream_035_available | True |
| upstream_035_record_count | 7 |
| version_from | v1 |
| version_to | v2 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 036_input | inputs/036_input.json | RESEARCHER_INPUT | 6cafa39e84057793f56535680235d1386e5d78efd708790017ac95d055eaab7a |
| upstream_035 | 035_failure_point_log/outputs/035_failures.jsonl | UPSTREAM_STEP_035 | d8689db3e3b0fa67f4d665b5b49a5d85bbf4e05b7c37d787e435ee8551194ca3 |

## 8. 复现命令

```bash
python -m research_agent run 36 --selftest
python 036_design_revision/s036_design_revision.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
