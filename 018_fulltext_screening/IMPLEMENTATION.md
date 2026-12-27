# 018 fulltext_screening · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 018/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 第二轮全文筛选 |
| 输入 | 017 全文 |
| 输出 | 最终纳入集 + 排除理由 |
| 产物路径 | outputs/018_screening_ft.csv |
| 验收标准 | 全文级排除必须给段落级证据；与 016 结论冲突的篇目单独复核 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`018_fulltext_screening/s018_fulltext_screening.py`
- 是否需人工参与：`是`
- 独立自测：`python 018_fulltext_screening/s018_fulltext_screening.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:00+00:00 |
| 结束(UTC) | 2026-12-27T05:01:00+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 资格条件、逐篇人工判定、排除理由与段落证据均来自输入材料；程序只做规则求值、必填校验、计数复算与复核状态记录，不代写判定、不伪造复核、不补齐上游缺失数据 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_csv_row_count_matches | 是 | 主产物 CSV 12 行，逐篇判定 12 篇 | 018_screening_ft.csv |
| count_conservation_holds | 是 | 评估=12 纳入=4 排除=8 未决=0 | 018_screening_ft.json |
| every_exclusion_has_registered_reason | 是 | 8/8 条排除理由码已登记 | 018_exclusion_reasons.json |
| every_exclusion_reason_detail_nonempty | 是 | 排除理由明细均 >= 4 字 | 018_exclusion_reasons.json |
| every_exclusion_has_paragraph_evidence | 是 | 8/8 条排除具备合格段落级证据 | 018_exclusion_reasons.json |
| reason_binding_consistent | 是 | 理由必填/绑定失败 0 篇 | 018_verification.json |
| every_record_expression_evaluated | 是 | 已求值 12/12 篇 | 018_rule_assessment.json |
| expression_value_matches_machine_decision | 是 | 组合表达式求值结果与机器判定逐篇一致 | 018_rule_assessment.json |
| no_blocking_schema_errors | 是 | 阻断级 schema 问题 0 条 | 018_verification.json |
| adjudication_states_valid | 是 | 状态分布：pending=0 resolved=0 invalid=0 | 018_adjudication.json |
| all_disagreements_flagged_for_review | 是 | 分歧来源 0 篇，标记需复核 0 篇 | 018_adjudication.json |
| prior_016_conflicts_separately_reviewed | 是 | 016 冲突 0 篇，单独复核清单 0 篇 | 018_prior_conflicts.json |
| prisma_upstream_identities_hold | 是 | identified_minus_duplicates_equals_screened_ta:147==147=1; screened_ta_minus_excluded_ta_equals_sought_fulltext:126==126=1; sought_fulltext_nonnegative:126==126=1 | 018_prisma_link.json |
| batch_within_declared_fulltext | 是 | 本批次 12 篇，上游声明 126 篇，差额 114 篇需人工核对 | 018_prisma_link.json |
| upstream_links_recorded_honestly | 是 | 衔接记录 2 条，可用 2 条，缺失如实说明 | 018_prisma_link.json |
| structured_json_roundtrip | 是 | 逐篇判定 JSON 往返一致且汇总数与判定数相符 | 018_screening_ft.json |
| module_self_test_all_passed | 是 | 内嵌自测 122/122 通过 | 018_self_test.json |
| report_contains_counts_and_origin | 是 | 报告含评估计数、数据来源与原验收标准文本 | 018_screening_report.md |
| main_artifact_exists | 是 | 主产物 018_screening_ft.csv 存在 | 018_fulltext_screening/outputs/018_screening_ft.csv |
| declared_artifacts_exist | 是 | 声明产物 10 个，实际存在 10 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_016', 'UPSTREAM_STEP_017'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 018_adjudication.json | 5276 | de1cebeef9ce46e6d9e9bb66345ed3f377863e9aaead2f3a0ea244b38003703f |
| 018_exclusion_reasons.json | 6709 | fd39e17742ec50909ffc7ea49269fbe122cac19e6cc920f6cdabd775a6aebac1 |
| 018_prior_conflicts.json | 160 | 5baf1d42fd98663a564c1e9e03d64215a599dcdd8d5d96cde1fa5563d3e35e03 |
| 018_prisma_link.json | 16474 | ad0ed340f851c3eccb4ac8c461cd3919ec1a1e0e34224a4772879b57c5fe1fd9 |
| 018_rule_assessment.json | 28889 | dc2c63803eb47e619d193169021cf424c72f12a283f919bb189df304f6f58dc6 |
| 018_screening_ft.csv | 10801 | 5a2b92c20d42b5820e7bd72a411c8f9f10464f253e65ae09436506fd360264cc |
| 018_screening_ft.json | 40013 | bcd1c5031e707c9574b62581cd5f3bb694a2434566bbc67569d967b9acf40904 |
| 018_screening_report.md | 7893 | 83417e348ccf3438563a1ef5cc58170f6e85d3b1ccf60ebf40174de593ae1c3a |
| 018_self_test.json | 14905 | cfd4958895c0915108743b143ab2df0325728bec1503f0cfb81c80a76fba3cbb |
| 018_verification.json | 1483 | da3c94778db265daacbc3973565ef9f7e35157143112cf484651a689afa748b6 |
| _manifest.json | 2184 | e845b065ace764987ba23b305bf920545e7a50207e1029c5d4894a1b4a8f8ae4 |
| _result.json | 6812 | 2019016260668ba953578141b8a6eeffab4b190610ae27f4a0049c0aacfc3757 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| cohens_kappa_value | 1.0 |
| count_conserved | True |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "018_input", "origin": "RESEARCHER_INPUT", "path": "inputs/018_input.json", "rows": 1, "sha256": "939367c1472258d7b1891d99bdf34280d248d2f9206198bc448c1aa961b5937f"}, {"name": "upstream_016", "origin": "UPSTREAM_STEP_016", "path": "016_title_abstract_screening/outputs/016_screening_ta.csv", "rows": 1, "sha256": "43ca74a147adaa0f789ac5cc2175b8346b78a26e29399c4c3c1c2c2a433642da"}, {"name":  |
| mode | real |
| needs_adjudication_count | 0 |
| pending_adjudication_count | 0 |
| prior_016_conflict_count | 0 |
| prisma_identities_all_hold | True |
| records_assessed | 12 |
| records_excluded | 8 |
| records_included | 4 |
| resolved_adjudication_count | 0 |
| reviewer_agreement_value | 1.0 |
| reviewer_disagreement_count | 0 |
| rule_human_disagreement_count | 0 |
| schema_error_count | 0 |
| self_test_passed | 122 |
| self_test_total | 122 |
| upstream_available_count | 2 |
| upstream_missing_count | 0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 018_input | inputs/018_input.json | RESEARCHER_INPUT | 939367c1472258d7b1891d99bdf34280d248d2f9206198bc448c1aa961b5937f |
| upstream_016 | 016_title_abstract_screening/outputs/016_screening_ta.csv | UPSTREAM_STEP_016 | 43ca74a147adaa0f789ac5cc2175b8346b78a26e29399c4c3c1c2c2a433642da |
| upstream_017 | 017_fulltext_retrieval/outputs/017_fulltexts | UPSTREAM_STEP_017 | 984fa2fe1c3f83c77cb85b2f482cb8e63a32cf0e9ff384fd4047eb6b5735a5e4 |

## 8. 复现命令

```bash
python -m research_agent run 18 --selftest
python 018_fulltext_screening/s018_fulltext_screening.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
