# 038 design_approval · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 038/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 导师确认设计能回答研究问题 |
| 输入 | 037 |
| 输出 | 设计确认记录 |
| 产物路径 | outputs/038_approval.md |
| 验收标准 | 导师书面确认；未确认项列待办；通过 038 才进入阶段四 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`038_design_approval/s038_design_approval.py`
- 是否需人工参与：`是`
- 独立自测：`python 038_design_approval/s038_design_approval.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:41+00:00 |
| 结束(UTC) | 2026-12-27T04:37:41+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 审批项、确认布尔、书面意见全部来自录入材料；程序只做四要素强校验、门禁状态机、整改行动项生成与多格式渲染，不代替导师批准 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| approval_items_nonempty | 是 | 审批项 9 条，schema 字段齐备 | 038_approval.json |
| evidence_refs_present | 是 | 证据引用数 [3, 3, 2, 2, 2, 2, 3, 2, 2] | 038_items.csv |
| written_confirmation_quad_enforced | 是 | 四要素强校验结论与审批项 is_confirmed 一致 | 038_verification.json |
| unconfirmed_items_have_defects | 是 | 未确认项 9 条均登记缺失要素 | 038_verification.json |
| gate_state_recomputed_consistent | 是 | 门禁 BLOCKED，确认 0/8 | 038_gate.json |
| phase4_action_gate_intercept | 是 | BLOCKED：阶段四动作被 GateBlockedError 拦截 | 038_gate.json |
| branch_coverage_both_reachable | 是 | 反事实自检确认 OPEN 分支可达，真实门禁仍以录入材料为准 | 038_gate.json |
| action_tasks_match_unconfirmed | 是 | 整改行动项 9 条，逐一对应未确认项 | 038_tasks.jsonl |
| action_tasks_fields_complete | 是 | 每条行动项含编号/责任/优先级/来源审批项/初始状态 | 038_tasks.jsonl |
| task_terminal_state_rejects_action | 是 | 行动项终态拒绝任何后续状态转换（闭环状态机） | 038_verification.json |
| opinions_severity_classified | 是 | 意见 6 条，严重度分布可复算 | 038_opinions.csv |
| reviewer_identity_valid | 否 | 审批人身份校验问题 3 条 | 038_verification.json |
| confirmation_dates_format_checked | 是 | 确认日期逐条校验，非法日期 9 条已登记 | 038_verification.json |
| version_fingerprint_stable | 是 | 轮次 1 版本指纹可复算 | 038_approval.json |
| no_program_approval | 是 | 程序未把任何确认布尔从否提升为是（不代替导师批准） | 038_verification.json |
| structured_json_roundtrip | 是 | 审批记录与门禁判定 JSON 往返一致 | 038_approval.json |
| items_csv_row_count_matches | 是 | CSV 行数等于审批项数 9 | 038_items.csv |
| tasks_jsonl_line_count_matches | 是 | JSONL 行数等于行动项数 9 | 038_tasks.jsonl |
| module_self_test_all_passed | 是 | 内嵌自测 143/143 通过 | 038_self_test.json |
| report_contains_all_items | 是 | Markdown 报告含全部审批项编号与门禁状态 | 038_approval.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 038_approval.md |
| report_declares_no_program_approval | 是 | 报告明确声明程序不代替导师批准 | 038_approval.md |
| main_artifact_exists | 是 | 主产物 038_approval.md 存在 | 038_design_approval/outputs/038_approval.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 22 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_037'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 038_approval.json | 17424 | 4ed4cc96b951b91ca732eca1f5f421c71c84673268a9612df78762ca7598d269 |
| 038_approval.md | 12231 | 290e1b4ddf1d03019e51eecf8c07e8c70dae1da4d89fa04f85e0def5ee9465d9 |
| 038_gate.json | 1018 | 408343f53e36dfb2ceb4c2fdfd5ba6736867a9cd8ef09f5162ca225b405bf1b6 |
| 038_items.csv | 2442 | 74d19041f5ccc9a74f0e7c5ad161628a009e4c1d3de04f46072000a23b1af0ad |
| 038_opinions.csv | 1400 | b2eba8fb8aa8d6699ef28a7970dd508b13a7badd703183fb82318a099dd8e741 |
| 038_self_test.json | 23957 | dc7c7c3b662527ff6e059361f11118f19835d79401cbd3385ec9542f41329455 |
| 038_tasks.jsonl | 2457 | 72e94e2a7a4b10589f695f3130309b27a035b1416f47db0180d87c6cb3acc408 |
| 038_verification.json | 1374 | fa52992eba4a2a80b47942575a15e38defdf28f29ad5b0c4e4a20bfab7c8b667 |
| _manifest.json | 1716 | 13f007e2e88aab2a4ed052ca97083328d8fe107630d2c5f7a84bf233bdf2e58e |
| _result.json | 6870 | 52dcd335e4c55a1725387d85bafae909417b8cfa89f0cf4f862f6d782be49487 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| action_task_count | 9 |
| approval_item_count | 9 |
| approval_round | 1 |
| branch_open_reachable | True |
| confirmed_mandatory_count | 0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "038_input", "origin": "RESEARCHER_INPUT", "path": "inputs/038_input.json", "rows": 1, "sha256": "cbbdc946b2513cf34012540bef7c0998445eeefdeb321cc979ab5e2f76aa6340"}, {"name": "upstream_037", "origin": "UPSTREAM_STEP_037", "path": "037_method_chapter_draft/outputs/037_method_chapter.md", "rows": 1, "sha256": "7fcaec2a0e06896839a149e2072b58bd788f77822719a47da9de52cacd7efe34"}] |
| date_issue_count | 9 |
| gate_state | BLOCKED |
| identity_issue_count | 3 |
| mandatory_item_count | 8 |
| mode | real |
| opinion_count | 6 |
| phase4_blocked_actions | 3 |
| self_test_passed | 143 |
| self_test_total | 143 |
| unconfirmed_mandatory_count | 8 |
| upstream_037_available | True |
| version_fingerprint | ad7c5639b3f6cc84b48bad3cf1901a6a9884a5f8e11614f54bf87f0bdcb7c6d5 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 038_input | inputs/038_input.json | RESEARCHER_INPUT | cbbdc946b2513cf34012540bef7c0998445eeefdeb321cc979ab5e2f76aa6340 |
| upstream_037 | 037_method_chapter_draft/outputs/037_method_chapter.md | UPSTREAM_STEP_037 | 7fcaec2a0e06896839a149e2072b58bd788f77822719a47da9de52cacd7efe34 |

## 8. 复现命令

```bash
python -m research_agent run 38 --selftest
python 038_design_approval/s038_design_approval.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
