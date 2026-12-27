# 078 red_team_review · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 078/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 同组红队审阅：挑过度推断 |
| 输入 | 076/077 |
| 输出 | 红队意见清单 |
| 产物路径 | outputs/078_redteam.md |
| 验收标准 | 每条过度推断有位置与改法；区分「证据不支持」与「表述过强」 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`078_red_team_review/s078_red_team_review.py`
- 是否需人工参与：`是`
- 独立自测：`python 078_red_team_review/s078_red_team_review.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:27+00:00 |
| 结束(UTC) | 2026-12-27T04:27:27+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 每条问题意见都带位置锚点与改法；「证据不支持」与「表述过强」分章分计数；改写与意见关闭仍需作者完成，程序不代写句子 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| strength_matrix_schema_complete | 是 | 矩阵含 14/14 个必需字段，表述 10 条、判定 10 条、意见 5 条 | 078_strength_matrix.json |
| redteam_document_sections_complete | 是 | 意见清单含 8/8 个规定章节 | 078_redteam.md |
| strength_scale_declared | 是 | 公开主张等级 [1, 2, 3, 4]、支撑等级 [0, 1, 2, 3, 4] | 078_strength_matrix.json |
| classification_recomputed_from_artifact | 是 | 从产物重算 10 条判定，与存储判定一致 | 078_strength_matrix.json |
| issue_classes_counted_separately | 是 | 证据不支持 2 条、表述过强 3 条，与总账字段一致；两章独立存在 | 078_redteam.md |
| every_issue_has_location_anchor | 是 | 5 条意见全部带章节+段落+够长引句，且位置串出现在意见清单正文 | 078_redteam.md |
| every_issue_has_actionable_fix | 是 | 5 条意见的改法指令均出现在正文，复算可交付改法 5 条 | 078_redteam.md |
| overstated_targets_recomputed | 是 | 3 条表述过强意见的降级目标全部等于证据上限且低于主张强度=True | 078_issues.jsonl |
| unsupported_actions_recomputed | 是 | 2 条证据不支持意见均为补证据或删除类改法=True | 078_issues.jsonl |
| matrix_and_summary_recomputed | 是 | 矩阵 24 格复算一致=True，总账复算一致=True，格计数 10 | 078_strength_matrix.json |
| issue_chain_recomputable | 是 | 意见链 5 条，链头一致 | 078_issues.jsonl |
| independent_recompute_passed | 是 | 独立重算 10 条表述、5 条意见、24 格矩阵，差异 0 项 | 078_strength_matrix.json |
| detector_probes_all_fired | 是 | 5/5 个探针触发预期阻断代码 | 078_verification.json |
| upstream_references_recorded | 是 | 上游 2 个目标登记可用 2 / 不可用 0 | 078_strength_matrix.json |
| limitation_linkage_declared | 是 | 局限交叉核对状态 checked=True，未知编号 0 个 | 078_strength_matrix.json |
| no_blocking_defects_remain | 是 | 阻断级缺陷 0 条，提醒级 2 条，违规计数一致=True | 078_verification.json |
| claim_verdict_csv_matches_json | 是 | 判定明细 10 行，与 JSON 判定逐条一致=True | 078_claim_verdicts.csv |
| document_lists_every_claim | 是 | 意见清单逐条列出 10 条待审表述编号 | 078_redteam.md |
| evidence_registry_disclosed | 是 | 证据库 9 条全部出现在清单，其中未引用 1 条 | 078_redteam.md |
| report_declares_data_origin | 是 | 清单与 JSON 一致声明数据来源 SYNTHETIC_SELFTEST | 078_redteam.md |
| module_self_test_all_passed | 是 | 内嵌自测 150/150 通过 | 078_self_test.json |
| main_artifact_exists | 是 | 主产物 078_redteam.md 存在 | 078_red_team_review/outputs/078_redteam.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_076', 'UPSTREAM_STEP_077'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 078_claim_verdicts.csv | 1221 | 4345fb432a3be5de479d75fe22baf2c5c766c89f937a8795969f4f7c938d7c3c |
| 078_issues.jsonl | 4950 | ef9e16baf43d7e44335cfb13a1a9990b0d64db16e094feb4eda9ad63544c2f53 |
| 078_redteam.md | 14519 | bf420e6e5e939f27d0d71f58e26d577cd4ada35d472c4c1e59898805ba1ee176 |
| 078_self_test.json | 98539 | d0af9fdd38ff21e35a2fc27d47d8571a8177dd4c3950bb1ec7fc8bea96ac8139 |
| 078_strength_matrix.json | 29897 | 169faf974457b1ea2ff7fddefd45fcc7b66389f1b4d2f4eb800edbcf28d11013 |
| 078_verification.json | 10630 | 11f3d302cdc9ccd1a36027f3cd410d694138b6029b2d92c676162e5752dd389e |
| _manifest.json | 1328 | 343cea0c7925ee51d1b12deb25f203eda7444ca337b6cf3556d4c680510a0d55 |
| _result.json | 7673 | b6e5dd82ec70c7a0be7fad4cbe06633f606cff7e8bc7d2f891e573cd56bd38ad |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocking_count | 0 |
| chain_length | 5 |
| chain_ok | True |
| claim_cleared | 5 |
| claim_invalid | 0 |
| claim_overstated | 3 |
| claim_total | 10 |
| claim_unsupported | 2 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "078_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/078_input.json", "rows": 1, "sha256": "bf0744e65e8110340a22887297bd791d44405d010a277be3f342738e90ce6d4a"}, {"name": "upstream_076", "origin": "UPSTREAM_STEP_076", "path": "076_discussion_chapter/outputs/076_discussion.md", "rows": 1, "sha256": "6077c70feee52f375e0becccd939a274966434faaa685d184b3015228572b9a0"}, {"name" |
| detector_probes_fired | True |
| evidence_orphan | 1 |
| evidence_total | 9 |
| fix_ratio | 1.0 |
| issue_high | 3 |
| issue_medium | 2 |
| issue_overstated | 3 |
| issue_total | 5 |
| issue_unsupported | 2 |
| limitation_link_checked | True |
| location_ratio | 1.0 |
| match_rate | 0.5 |
| matrix_cells | 24 |
| matrix_claims | 10 |
| max_gap | 2 |
| mean_gap | 1.333333 |
| mode | selftest |
| overstatement_rate | 0.3 |
| probe_count | 5 |
| recompute_ok | True |
| requires_human_review | True |
| self_test_passed | 150 |
| self_test_total | 150 |
| unsupported_rate | 0.2 |
| upstream_available | 2 |
| upstream_unavailable | 0 |
| warning_count | 2 |
| weighted_kappa | 0.214286 |
| weighted_severity | 13 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 078_input | selftest_inputs/078_input.json | SYNTHETIC_SELFTEST | bf0744e65e8110340a22887297bd791d44405d010a277be3f342738e90ce6d4a |
| upstream_076 | 076_discussion_chapter/outputs/076_discussion.md | UPSTREAM_STEP_076 | 6077c70feee52f375e0becccd939a274966434faaa685d184b3015228572b9a0 |
| upstream_077 | 077_limitations_section/outputs/077_limitations.md | UPSTREAM_STEP_077 | 1a4b8b21f6bc168e21495d1d13611e6a52c3da59d2fbc3881b3dd2272360e6f4 |

## 8. 复现命令

```bash
python -m research_agent run 78 --selftest
python 078_red_team_review/s078_red_team_review.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
