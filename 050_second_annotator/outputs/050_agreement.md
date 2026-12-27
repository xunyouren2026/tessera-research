# 步骤 050 · second_annotator（独立盲标一致性报告）

- 数据来源：`SYNTHETIC_SELFTEST`；notice：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 上游 049 产物可用：True
- 协议版本指纹：`91f9a32e56fb4a1af606cc5ca571aed328e0e6fc6b81c0d92b3f908d9241c89a`
- 原始验收标准：独立盲标；一致性指标达惯例阈值或触发修订
- 综合判定：**REVISE**；状态机终态：CLOSED

## 1. 独立盲标校验

| 子检查 | 结果 |
|---|---|
| annotator_ids_distinct | 通过 |
| blind_attestation_valid | 通过 |
| no_field_or_value_leakage | 通过 |
| protocol_version_consistent | 通过 |
| record_schema_valid | 通过 |
| temporal_order_valid | 通过 |

盲标结论：独立盲标成立；违规 0 条，泄露发现 0 条。

证据引用：050_input.json:annotators.first；050_input.json:annotators.second；050_input.json:second_annotations；050_input.json:protocol；050_agreement.json:blinding

## 2. 双标注配对

| 项目 | 值 |
|---|---|
| 配对数 | 20 |
| 第二记录集缺失 | [] |
| 第二记录集多余 | [] |
| 第一重复 ID | [] |
| 第二重复 ID | [] |
| 非法标签 | [] |
| 配对有效 | True |


## 3. 混淆矩阵（行=第一标注者，列=第二标注者）

| label_first \ label_second | relevant | irrelevant | partial | 行合计 |
|---|---|---|---|---|
| relevant | 8 | 1 | 2 | 11 |
| irrelevant | 0 | 4 | 1 | 5 |
| partial | 2 | 1 | 1 | 4 |


## 4. 一致性指标

| 指标 | 值 |
|---|---|
| 样本数 N | 20 |
| 百分比一致率 p_o | 0.65 |
| 期望一致率 p_e | 0.39 |
| Cohen's kappa | 0.42623 |
| 加权 kappa（线性） | 0.329268 |
| 加权 kappa（二次） | 0.233871 |
| bootstrap 次数 | 2000 |
| bootstrap 种子 | 20261115 |
| bootstrap CI 下界 | 0.090805 |
| bootstrap CI 上界 | 0.723534 |


| 标签 | support | hits | PSA | one-vs-rest kappa | one-vs-rest 一致率 |
|---|---|---|---|---|---|
| relevant | 21 | 8 | 0.761905 | 0.5 | 0.75 |
| irrelevant | 11 | 4 | 0.727273 | 0.625 | 0.85 |
| partial | 8 | 1 | 0.25 | 0.0625 | 0.7 |


## 5. 达标判定

| 阈值项 | 结果 |
|---|---|
| kappa_pass | 不通过 |
| per_label_pass | 不通过 |
| percent_pass | 不通过 |

整体达标：False；低一致标签：["partial"]；阈值：{"kappa_min": 0.6, "per_label_agreement_min": 0.6, "percent_agreement_min": 0.75}

## 6. 分歧清单（逐条）

| 样本 ID | 第一标签 | 第二标签 | 类别 | 混淆计数 | 是否需裁决 | 裁决引用 |
|---|---|---|---|---|---|---|
| S013 | partial | relevant | systematic_confusion | 2 | 已裁决 | ADJ-001 |
| S014 | partial | relevant | systematic_confusion | 2 | 需裁决 |  |
| S015 | partial | irrelevant | sporadic_confusion | 1 | 需裁决 |  |
| S016 | relevant | partial | systematic_confusion | 2 | 需裁决 |  |
| S017 | relevant | partial | systematic_confusion | 2 | 需裁决 |  |
| S018 | irrelevant | partial | sporadic_confusion | 1 | 需裁决 |  |
| S020 | relevant | irrelevant | sporadic_confusion | 1 | 需裁决 |  |


## 7. 修订计划

| 项目 | 值 |
|---|---|
| 需要修订 | True |
| 计划存在 | True |
| 计划有效 | True |
| 触发标记 | True |
| 问题数 | 0 |
| 动作数 | 2 |

| 动作 ID | 目标类型 | 绑定标签 | 动作 | 样本 ID | 责任人 | 期限 |
|---|---|---|---|---|---|---|
| R1 | label | partial | 澄清 partial 与 relevant/irrelevant 的判定边界，更新手册 3.2 条后对全部涉及 partial 的样本重标 | ["S013", "S014", "S015", "S016", "S017", "S018", "S019"] | annotation_lead | 2026-12-01 |
| R2 | sample |  | 对 S20 的 relevant/irrelevant 分歧组织第三方裁决并回写裁决理由 | ["S020"] | adjudication_board | 2026-12-02 |


## 8. 盲标状态机（证据引用）

| 序号 | 起始状态 | 目标状态 | 证据引用 |
|---|---|---|---|
| 1 | PROTOCOL_FROZEN | ANNOTATORS_REGISTERED | 050_input.json:annotators |
| 2 | ANNOTATORS_REGISTERED | SECOND_COLLECTED | 050_input.json:second_annotations |
| 3 | SECOND_COLLECTED | BLIND_AUDITED | 050_agreement.json:blinding |
| 4 | BLIND_AUDITED | PAIRED | 050_pairs.csv |
| 5 | PAIRED | AGREEMENT_COMPUTED | 050_agreement.json:agreement |
| 6 | AGREEMENT_COMPUTED | REVISION_ROUTED | 050_agreement.json:revision |
| 7 | REVISION_ROUTED | CLOSED | 050_verification.json |


## 9. 验收断言逐条

| 断言 | 通过 | 依据 |
|---|---|---|
| blind_independence_verified | 是 | 独立盲标子检查 6/6 通过，违规 0 条 |
| annotator_ids_distinct | 是 | 两标注者 ID：ANNOT-A1 / ANNOT-B2 |
| no_label_leakage_in_second_records | 是 | 第二标注记录泄露发现 0 条 |
| temporal_order_valid | 是 | 协议冻结→第一标注→第二独立盲标→声明的时间顺序成立 |
| protocol_version_consistent | 是 | 两份记录集均声明手册版本 1.3.0 |
| blind_attestation_valid | 是 | 第二标注者盲标声明完整且为真 |
| protocol_fingerprint_recorded | 是 | 协议版本指纹 91f9a32e56fb…（SHA-256 复算一致） |
| pairing_one_to_one | 是 | 一对一配对 20 条，有效=True |
| no_missing_or_extra_samples | 是 | 缺失 0 / 多余 0 均显式列出 |
| labels_within_label_set | 是 | 非法标签 0 条 |
| confusion_matrix_sums_to_n | 是 | 混淆矩阵合计 20，配对数 20 |
| kappa_formula_recomputes | 是 | (p_o-p_e)/(1-p_e) 复算 0.42623 = 产物 0.42623 |
| expected_agreement_recomputes | 是 | p_e 由边际复算 0.39 = 产物 0.39 |
| percent_agreement_bounded | 是 | 百分比一致率 0.65 落在 [0,1] |
| per_label_metrics_complete | 是 | 逐标签一致率 3 项，标签 3 个 |
| weighted_kappa_present | 是 | 线性 0.329268 / 二次 0.233871 均在合法区间 |
| bootstrap_ci_reproducible | 是 | 固定种子 20261115 重算 CI [0.090805, 0.723534] 一致 |
| bootstrap_ci_ordered | 是 | CI [0.090805, 0.723534] 有序 |
| acceptance_criterion_satisfied | 是 | 验收标准「一致性指标达惯例阈值或触发修订」：达标=False / 触发修订=True / 修订有效=True |
| revision_actions_bound_to_low_labels_or_samples | 是 | 修订校验问题 0 条，动作 2 条均绑定低一致标签/分歧样本 |
| disagreement_list_complete | 是 | 分歧清单 7 条 = 不一致配对 7 条 |
| every_disagreement_has_required_fields | 是 | 每条分歧含样本 ID / 两标签 / 类别 / 是否需裁决 |
| state_machine_closed | 是 | 状态机终态 CLOSED，转移 7 次且首尾相接 |
| verdict_consistent | 是 | 综合判定 REVISE 由盲标/达标/修订闭环复算得到 |
| module_self_test_all_passed | 是 | 内嵌自测 103/103 通过 |
| main_artifact_structured | 是 | 主产物 JSON 可解析且含 blinding/agreement/revision/state_machine |
| multi_format_artifacts_valid | 是 | 配对 CSV / 混淆 CSV / 分歧 JSONL 均可解析且行数一致 |
| report_states_acceptance_criterion | 是 | Markdown 报告回写原始验收标准，便于人工复核 |


> 自检产物不是科研证据；分歧裁决与修订批准由人工完成，程序只做校验、计算与记录闭环。
