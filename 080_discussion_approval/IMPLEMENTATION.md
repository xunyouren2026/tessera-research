# 080 discussion_approval · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 080/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 导师确认结论强度匹配证据强度 |
| 输入 | 079 |
| 输出 | 讨论确认记录 |
| 产物路径 | outputs/080_approval.md |
| 验收标准 | 导师逐条确认主张-证据匹配；未匹配项不进投稿稿 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`080_discussion_approval/s080_discussion_approval.py`
- 是否需人工参与：`是`
- 独立自测：`python 080_discussion_approval/s080_discussion_approval.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:28+00:00 |
| 结束(UTC) | 2026-12-27T04:27:28+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 导师逐条确认记录由录入材料提供，程序只做上限复算、状态机闭环、台账哈希链与独立重算；缺记录如实标记待确认，不自动放行；只有「已批准且强度不超过证据上限」的主张进入放行清单 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_schema_complete | 是 | 主产物含 22/22 个必需字段；主张 6 条、证据 7 项、决定 5 条、状态表 6 条、台账 5 条 | 080_approval_record.json |
| grade_scale_declared | 是 | 公开等级序 ['A', 'B', 'C', 'D', 'E']、秩 {'A': 5, 'B': 4, 'C': 3, 'D': 2, 'E': 1}，上限规则与批准规则均已声明 | 080_approval_record.json |
| human_gate_declared | 是 | 类属性 requires_human=True；主产物与待办产物均声明 requires_human；正文含人工职责声明章节 | 080_approval.md |
| verdict_status_counts_recomputed | 是 | 从 6 条状态表现场复算状态计数 {'approved_matched': 2, 'approved_above_evidence': 1, 'rejected': 1, 'needs_revision': 1, 'pending': 1, 'conflict': 0, 'invalid': 0}，与存储总账一致=True | 080_approval_record.json |
| single_decision_per_claim | 是 | 带决定编号的主张 5 条且编号互不重复；冲突 0 条、待确认 1 条，合计等于主张总数 6 | 080_claim_decisions.csv |
| approved_strength_within_evidence | 是 | 放行 2 条全部满足强度秩 <= 证据上限秩=True；批准超证据 1 条余量均为负=True；匹配项余量非负=True | 080_claim_decisions.csv |
| excluded_claims_listed_in_report | 是 | 4 条未放行主张全部在正文排除清单中列名并带原因代码=True | 080_approval.md |
| released_claims_listed_in_report | 是 | 2 条放行主张全部出现在正文放行清单=True；门禁放行清单与状态表一致=True | 080_approval.md |
| unconfirmed_claims_never_released | 是 | 待确认 1 条与放行清单交集为空=True | 080_approval_record.json |
| decision_csv_matches_json | 是 | 逐条状态表 6 行与 JSON 状态表字段一致=True | 080_claim_decisions.csv |
| confirmation_ledger_chain_recomputable | 是 | 台账 5 条逐条复算通过=True，链头一致=True，哈希差异 0 项 | 080_confirmation_ledger.jsonl |
| ledger_replay_matches_verdicts | 是 | 从 5 条决定重放第 1 轮：差异 0 项，冲突主张 [] | 080_confirmation_ledger.jsonl |
| independent_recompute_passed | 是 | 重算 6 条状态，门禁 evidence_mismatch，链头一致=True；存储的重算记录核对 6 条主张、5 条决定 | 080_approval_record.json |
| detector_probes_all_fired | 是 | 破坏性探针 9/9 触发（重复决定/缺决定/超证据/证据引用/缺理由/非法决定词/未知主张/早于开审/未登记确认人） | 080_verification.json |
| summary_recomputed | 是 | 从产物重算总账：放行 2、排除 4、覆盖率 0.833333，与存储一致=True | 080_approval_record.json |
| gate_state_recomputed | 是 | 现场复算门禁 evidence_mismatch（存在批准但强度超过证据上限的主张，必须先降级或撤回），与存储门禁一致=True | 080_approval_record.json |
| actions_cover_every_unreleased_claim | 是 | 4 条行动项与 4 条未放行主张一一对应，责任人与动作类型均已登记=True | 080_pending_actions.json |
| upstream_lineage_honest | 是 | 上游 079 可用=True，交叉核对主张 0 条，强度不一致 0 条；输入材料血缘 1 条且哈希合法 | 080_approval_record.json |
| artifact_hashes_match_files | 是 | 主产物登记 4 个配套产物哈希，全部与磁盘字节一致=True | 080_approval_record.json |
| ledger_entries_carry_identity_and_time | 是 | 5 条台账记录均带确认人、可解析时间戳、受控决定词与理由摘要哈希 | 080_confirmation_ledger.jsonl |
| blocking_defects_enumerated | 是 | 阻断级缺陷 1 条、提醒级 1 条，全部在正文与核验记录中登记；未登记代码 [] | 080_verification.json |
| evidence_ceiling_recomputed | 是 | 6 条主张的证据上限全部由证据库复算一致=True | 080_approval_record.json |
| decision_round_scope_closed | 是 | 第 1 轮决定 5 条、历史 0 条，合计等于台账 5 条 | 080_approval_record.json |
| module_self_test_all_passed | 是 | 内嵌自测 152/152 通过（要求 >= 40） | 080_self_test.json |
| main_artifact_exists | 是 | 主产物 080_approval.md 存在 | 080_discussion_approval/outputs/080_approval.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 24 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_079'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 080_approval.md | 10728 | 2abb0b34d07565abf31872be6f3bd9ddd310543d162e1534d8c46a0aa05aeac5 |
| 080_approval_record.json | 25537 | 8bd0bec575d528c028a452c70a897ff828ab81b01176b35321f18c391bfb85a3 |
| 080_claim_decisions.csv | 1210 | b870a032ecf2f6a8ba9d3b565b2691bd6ac13e61336465fe2b4b3d104f75bd69 |
| 080_confirmation_ledger.jsonl | 2336 | 03f7623de425b822526e0a4e1236f816968c848409ab266b599fb7bc06a4f5d7 |
| 080_pending_actions.json | 2157 | 9758b4cedac10f6496f21ecc294b4633890f2c3fc454cc50a1c02b4392c1709a |
| 080_self_test.json | 51277 | 376c11e41318b0bfd66faa4e3a1312d54f555b538a0c8077bc42fae29a81d2ca |
| 080_verification.json | 8389 | 9917129d7f138e78fb2befa5cff76b9ba6d3279b484cf48e6ef9fcdce56fdf85 |
| _manifest.json | 1554 | 574ec281d73be12d12bdf0ed405e53bc6fe452691e00a0c56cdab76a61b730ed |
| _result.json | 9035 | 9403993a0fc886c9864fb888cbe51c23ec3622bdd01a431c3ddbf40483d38786 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| above_evidence_total | 1 |
| action_total | 4 |
| blocking_count | 1 |
| claim_total | 6 |
| conflict_total | 0 |
| coverage_ratio | 0.833333 |
| current_decisions | 5 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "080_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/080_input.json", "rows": 1, "sha256": "b184d0af099365b19cc1ce0f92cc392a069a103961ffd1b4fe21cc8122176de8"}, {"name": "upstream_079", "origin": "UPSTREAM_STEP_079", "path": "079_claim_downgrade/outputs/079_downgrade_log.json", "rows": 1, "sha256": "e47c2c032464f616dbe2c78f2826f42a344e9faeedce970e6cb00570647d4d88"}] |
| decision_total | 5 |
| evidence_total | 7 |
| excluded_total | 4 |
| gate_state | evidence_mismatch |
| includable_total | 2 |
| invalid_total | 0 |
| ledger_length | 5 |
| ledger_ok | True |
| match_ratio | 0.666667 |
| matched_total | 2 |
| mode | selftest |
| needs_revision_total | 1 |
| pending_total | 1 |
| probe_count | 9 |
| probes_all_fired | True |
| recompute_ok | True |
| rejected_total | 1 |
| release_ratio | 0.333333 |
| replay_ok | True |
| requires_human_review | True |
| self_test_passed | 152 |
| self_test_total | 152 |
| upstream_available | True |
| upstream_cross_checked | True |
| warning_count | 1 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 080_input | selftest_inputs/080_input.json | SYNTHETIC_SELFTEST | b184d0af099365b19cc1ce0f92cc392a069a103961ffd1b4fe21cc8122176de8 |
| upstream_079 | 079_claim_downgrade/outputs/079_downgrade_log.json | UPSTREAM_STEP_079 | e47c2c032464f616dbe2c78f2826f42a344e9faeedce970e6cb00570647d4d88 |

## 8. 复现命令

```bash
python -m research_agent run 80 --selftest
python 080_discussion_approval/s080_discussion_approval.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
