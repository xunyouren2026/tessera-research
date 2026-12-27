# 050 second_annotator · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 050/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 第二标注者独立标注，算一致性 |
| 输入 | 049 |
| 输出 | 一致性报告 |
| 产物路径 | outputs/050_agreement.json |
| 验收标准 | 独立盲标；一致性指标达惯例阈值或触发修订 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`050_second_annotator/s050_second_annotator.py`
- 是否需人工参与：`是`
- 独立自测：`python 050_second_annotator/s050_second_annotator.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:23+00:00 |
| 结束(UTC) | 2026-12-27T04:27:24+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 盲标校验、配对、一致性指标与修订闭环均由输入材料真实计算；程序不代标注、不代裁决、不批准修订 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| blind_independence_verified | 是 | 独立盲标子检查 6/6 通过，违规 0 条 | 050_agreement.json |
| annotator_ids_distinct | 是 | 两标注者 ID：ANNOT-A1 / ANNOT-B2 | 050_agreement.json |
| no_label_leakage_in_second_records | 是 | 第二标注记录泄露发现 0 条 | 050_verification.json |
| temporal_order_valid | 是 | 协议冻结→第一标注→第二独立盲标→声明的时间顺序成立 | 050_agreement.json |
| protocol_version_consistent | 是 | 两份记录集均声明手册版本 1.3.0 | 050_agreement.json |
| blind_attestation_valid | 是 | 第二标注者盲标声明完整且为真 | 050_agreement.json |
| protocol_fingerprint_recorded | 是 | 协议版本指纹 91f9a32e56fb…（SHA-256 复算一致） | 050_agreement.json |
| pairing_one_to_one | 是 | 一对一配对 20 条，有效=True | 050_pairs.csv |
| no_missing_or_extra_samples | 是 | 缺失 0 / 多余 0 均显式列出 | 050_pairs.csv |
| labels_within_label_set | 是 | 非法标签 0 条 | 050_confusion.csv |
| confusion_matrix_sums_to_n | 是 | 混淆矩阵合计 20，配对数 20 | 050_confusion.csv |
| kappa_formula_recomputes | 是 | (p_o-p_e)/(1-p_e) 复算 0.42623 = 产物 0.42623 | 050_agreement.json |
| expected_agreement_recomputes | 是 | p_e 由边际复算 0.39 = 产物 0.39 | 050_agreement.json |
| percent_agreement_bounded | 是 | 百分比一致率 0.65 落在 [0,1] | 050_agreement.json |
| per_label_metrics_complete | 是 | 逐标签一致率 3 项，标签 3 个 | 050_agreement.json |
| weighted_kappa_present | 是 | 线性 0.329268 / 二次 0.233871 均在合法区间 | 050_agreement.json |
| bootstrap_ci_reproducible | 是 | 固定种子 20261115 重算 CI [0.090805, 0.723534] 一致 | 050_agreement.json |
| bootstrap_ci_ordered | 是 | CI [0.090805, 0.723534] 有序 | 050_agreement.json |
| acceptance_criterion_satisfied | 是 | 验收标准「一致性指标达惯例阈值或触发修订」：达标=False / 触发修订=True / 修订有效=True | 050_agreement.json |
| revision_actions_bound_to_low_labels_or_samples | 是 | 修订校验问题 0 条，动作 2 条均绑定低一致标签/分歧样本 | 050_verification.json |
| disagreement_list_complete | 是 | 分歧清单 7 条 = 不一致配对 7 条 | 050_disagreements.jsonl |
| every_disagreement_has_required_fields | 是 | 每条分歧含样本 ID / 两标签 / 类别 / 是否需裁决 | 050_disagreements.jsonl |
| state_machine_closed | 是 | 状态机终态 CLOSED，转移 7 次且首尾相接 | 050_agreement.json |
| verdict_consistent | 是 | 综合判定 REVISE 由盲标/达标/修订闭环复算得到 | 050_agreement.json |
| module_self_test_all_passed | 是 | 内嵌自测 103/103 通过 | 050_self_test.json |
| main_artifact_structured | 是 | 主产物 JSON 可解析且含 blinding/agreement/revision/state_machine | 050_agreement.json |
| multi_format_artifacts_valid | 是 | 配对 CSV / 混淆 CSV / 分歧 JSONL 均可解析且行数一致 | 050_pairs.csv |
| report_states_acceptance_criterion | 是 | Markdown 报告回写原始验收标准，便于人工复核 | 050_agreement.md |
| main_artifact_exists | 是 | 主产物 050_agreement.json 存在 | 050_second_annotator/outputs/050_agreement.json |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 28 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_049'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 050_agreement.json | 9466 | de3a303d49ffd43aa730b828f87fbd4a4fea5f683f85830cff0eb216964ef64b |
| 050_agreement.md | 7044 | 334b18f37df7fa37af9d6a8510b893d26ffa529fcf47d4fe27da46e65a4fd285 |
| 050_confusion.csv | 279 | 515719532970fe73bc6e4f7ed80f938b7c1de8866c2b73409436a4923955a9a3 |
| 050_disagreements.jsonl | 1311 | 4bbce44c92388870a804cd94c5c305cda57a4d36cd37e430adc7f6984d2f5acd |
| 050_pairs.csv | 618 | fc5b40f7a9f0c7b0bd477948bf9684a026b410cbfb0d466fd90a75bf7306a839 |
| 050_self_test.json | 34759 | 7a5ab4cd4c499f4404454780ac049f90cb51d46f67cf91e7f6f9ddf5346552f0 |
| 050_verification.json | 673 | a62728c085be1679d1dd6ca9ce969b2013f40629e43167ec5134f06cd62b3e3c |
| _manifest.json | 1521 | 3af4e57f6e3a025229e2f6ee07f926024a979fec32d154605fdaeb744d14b109 |
| _result.json | 8205 | 62276c42d6411615742241592bf540cbe7a15b7d5e0d677ac300b9b853eccdbb |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blinding_violations | 0 |
| bootstrap_ci_high | 0.723534 |
| bootstrap_ci_low | 0.090805 |
| cohens_kappa | 0.42623 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "050_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/050_input.json", "rows": 1, "sha256": "37c3c4e17514faecc15a92fa81cb87ed7704d3d1e413c38bdea4844a3e9ad45c"}, {"name": "upstream_049", "origin": "UPSTREAM_STEP_049", "path": "049_eval_set_annotation/outputs/049_annotations_v1.json", "rows": 1, "sha256": "704c66e243036ede21605480b9ea441e007f8e4688c30894be8839c92bccad5e"}] |
| disagreement_count | 7 |
| expected_agreement | 0.39 |
| is_blind | True |
| leak_findings | 0 |
| mode | selftest |
| needs_adjudication_count | 6 |
| overall_agreement_pass | False |
| paired_count | 20 |
| percent_agreement | 0.65 |
| protocol_fingerprint | 91f9a32e56fb4a1af606cc5ca571aed328e0e6fc6b81c0d92b3f908d9241c89a |
| revision_action_count | 2 |
| revision_issue_count | 0 |
| revision_required | True |
| self_test_passed | 103 |
| self_test_total | 103 |
| state_final | CLOSED |
| upstream_049_available | True |
| verdict | REVISE |
| weighted_quadratic | 0.233871 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 050_input | selftest_inputs/050_input.json | SYNTHETIC_SELFTEST | 37c3c4e17514faecc15a92fa81cb87ed7704d3d1e413c38bdea4844a3e9ad45c |
| upstream_049 | 049_eval_set_annotation/outputs/049_annotations_v1.json | UPSTREAM_STEP_049 | 704c66e243036ede21605480b9ea441e007f8e4688c30894be8839c92bccad5e |

## 8. 复现命令

```bash
python -m research_agent run 50 --selftest
python 050_second_annotator/s050_second_annotator.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
