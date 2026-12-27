# 077 limitations_section · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 077/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 写局限性：样本、范围、主观性、版本依赖 |
| 输入 | 072/074/075 + 全部 flag |
| 输出 | 局限性章节 |
| 产物路径 | outputs/077_limitations.md |
| 验收标准 | 至少覆盖四类；每条局限对应证据；审稿人必问项先自答 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`077_limitations_section/s077_limitations_section.py`
- 是否需人工参与：`是`
- 独立自测：`python 077_limitations_section/s077_limitations_section.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:27+00:00 |
| 结束(UTC) | 2026-12-27T04:27:27+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 四类局限必须齐全、每条局限必须有已登记证据、每个必问项必须先自答、激活 flag 必须被吸收；任一条不满足即阻断。生成的章节稿仍需作者确认，程序不代写局限判断 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| coverage_matrix_schema_complete | 是 | 覆盖矩阵含 12/12 个必需字段，局限 8 条、必问项 6 条 | 077_coverage_matrix.json |
| limitations_document_sections_complete | 是 | 章节稿含 9/9 个规定章节，四类小节齐全=True | 077_limitations.md |
| four_categories_covered | 是 | 四类覆盖 4/4，每类下限 1 条 | 077_coverage_matrix.json |
| every_limitation_has_registered_evidence | 是 | 8 条局限全部引用已登记证据，完整局限复算 8 条 | 077_coverage_matrix.json |
| evidence_binding_csv_matches_registry | 是 | 绑定表 9 行，与 JSON 的 9 对（局限, 证据）逐条一致，定位符一致=True | 077_evidence_bindings.csv |
| reviewer_questions_all_answered | 是 | 6 个必问项复算已自答 6 个，答句下限 12 字 | 077_coverage_matrix.json |
| reviewer_qa_chain_verified | 是 | 必问项审计 6 条，哈希链一致，全部状态 answered=True | 077_reviewer_qa.jsonl |
| document_lists_every_record | 是 | 章节稿逐条列出 8 条局限与 6 个必问项编号 | 077_limitations.md |
| no_blocking_defects_remain | 是 | 阻断级缺陷 0 条，提醒级 1 条，违规计数一致=True | 077_verification.json |
| limitation_chain_recomputable | 是 | 局限链 8 条，链头重算一致 | 077_coverage_matrix.json |
| independent_recompute_passed | 是 | 独立重算 8 条局限、6 个必问项，差异 0 项 | 077_coverage_matrix.json |
| detector_probes_all_fired | 是 | 4/4 个破坏性探针均触发预期阻断代码 | 077_verification.json |
| upstream_references_recorded | 是 | 上游 3 个目标登记可用 3 / 不可用 0 | 077_coverage_matrix.json |
| report_declares_data_origin | 是 | 章节稿与 JSON 一致声明数据来源 SYNTHETIC_SELFTEST | 077_limitations.md |
| coverage_recomputed_from_artifact | 是 | 从产物重算四类覆盖 4/4、总完整率 1.000、证据使用率 0.889 | 077_coverage_matrix.json |
| module_self_test_all_passed | 是 | 内嵌自测 130/130 通过 | 077_self_test.json |
| main_artifact_exists | 是 | 主产物 077_limitations.md 存在 | 077_limitations_section/outputs/077_limitations.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 4 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_072', 'UPSTREAM_STEP_074', 'UPSTREAM_STEP_075'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 077_coverage_matrix.json | 21334 | 46f98811644627aa9311c1273c139cedd68b5f514b1b977bb90f9a68facc7707 |
| 077_evidence_bindings.csv | 1256 | e1b914b463f06e09ecaf5f0e4ff0adac7cc4b8413e73518d0f8d5ef4baf5ec70 |
| 077_limitations.md | 14939 | e308b88c569b59df06384a6272eccddd74932eed194148052c668a8c35a77ad5 |
| 077_reviewer_qa.jsonl | 2884 | 35a4c46d06649c0946c693715b4e8fb2bd3ace80ce653b8876bf14cc7ea4fbee |
| 077_self_test.json | 61174 | 8e6a56e457b3a0ad1227a1ed57b127572066eef08472e4e5b1a3d641621ee6b2 |
| 077_verification.json | 4959 | aad68d5f089a6b28f97ef13ebd3d9d7c11b320cecf62db007af8f83701f95354 |
| _manifest.json | 1339 | ea9b0b81476881077a7e676ee45896e84337f2be30ac6e86dc954537bb65d8fe |
| _result.json | 6961 | 5d2838cece6cfa3d95f930975142e46a60327214cb5f30c6c7b319ad4d75ce46 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocking_count | 0 |
| categories_covered | 4 |
| category_ratio | 1.0 |
| category_total | 4 |
| chain_length | 8 |
| chain_ok | True |
| citation_total | 9 |
| completeness_ratio | 1.0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "077_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/077_input.json", "rows": 1, "sha256": "d3d02b81afa927a28f8c538c307d357a295610fbe05091b94b17c7cc7b80168f"}, {"name": "upstream_072", "origin": "UPSTREAM_STEP_072", "path": "072_sensitivity_analysis/outputs/072_robustness.json", "rows": 1, "sha256": "f5fafbf1d703222dc2031398b456d34a0b8ab6047893394638679cb9f38ec529"}, {"n |
| detector_probes_fired | True |
| evidence_density | 1.125 |
| evidence_total | 9 |
| evidence_used | 8 |
| evidence_utilization | 0.888889 |
| flag_absorbed | 5 |
| flag_active | 5 |
| flag_count | 6 |
| flag_ratio | 1.0 |
| limitation_complete | 8 |
| limitation_count | 8 |
| meets_target | True |
| mode | selftest |
| question_answered | 6 |
| question_count | 6 |
| question_ratio | 1.0 |
| recompute_ok | True |
| requires_human_review | True |
| self_test_passed | 130 |
| self_test_total | 130 |
| upstream_available | 3 |
| upstream_unavailable | 0 |
| warning_count | 1 |
| weighted_severity | 18 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 077_input | selftest_inputs/077_input.json | SYNTHETIC_SELFTEST | d3d02b81afa927a28f8c538c307d357a295610fbe05091b94b17c7cc7b80168f |
| upstream_072 | 072_sensitivity_analysis/outputs/072_robustness.json | UPSTREAM_STEP_072 | f5fafbf1d703222dc2031398b456d34a0b8ab6047893394638679cb9f38ec529 |
| upstream_074 | 074_negative_result_interpretation/outputs/074_negative.md | UPSTREAM_STEP_074 | e08243f720199ab7e1d33b62a5d296e70fe523f123928cfc664ec839dcbf39f5 |
| upstream_075 | 075_baseline_comparison/outputs/075_baseline_table.md | UPSTREAM_STEP_075 | 69d1f84b4f1207b767fa0a3b8f5b2b97d082f31d00bcd8c658bc6a484885bbde |

## 8. 复现命令

```bash
python -m research_agent run 77 --selftest
python 077_limitations_section/s077_limitations_section.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
