# 步骤 049 · eval_set_annotation · 评估集标注 v1

- 验收标准（原文）：标注者按手册执行；歧义样本单独队列
- 职责（原文）：人工标注评估集
- 数据来源：SYNTHETIC_SELFTEST
- 合成材料标记：True
- 说明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 手册版本：1.2.0；手册指纹（SHA-256）：`23ef979469cd69d375812e639468c070aeee788f71273ddfd09fb01d3b449b42`
- 参考时刻：2026-01-10T00:00:00Z

## 1. 口径说明

程序只做结构化、按手册合规校验、歧义识别与隔离、统计与渲染；不代写标签、不臆造依据、不替人裁决歧义样本。格式合法与规则引用可解析均不等于标注正确。

## 2. 标注手册

| 规则 ID | 预期标签 | 适用范围 | 描述 |
|---|---|---|---|
| R01 | entailment | direct_support | 假设与文本证据方向一致且被直接支持时取蕴含 |
| R02 | entailment | paraphrase_support | 文本复述了假设的关键要素且无否定词时取蕴含 |
| R03 | contradiction | explicit_negation | 文本明确否定假设或与假设互斥时取矛盾 |
| R04 | neutral | insufficient_evidence | 文本与假设相关但不足以判断真伪时取中立 |
| R05 | abstain | unreadable | 样本缺字段或不可判读时取弃标 |
| R06 | contradiction | numeric_conflict | 数值或时间与假设直接冲突时取矛盾 |

标签枚举：entailment, contradiction, neutral, abstain

## 3. 标注者名册（身份与独立性）

| 标注者 ID | 角色 | 受训版本 | 活跃 | 独立性分组 |
|---|---|---|---|---|
| ANN-01 | primary | 1.2.0 | True | G1 |
| ANN-02 | primary | 1.2.0 | True | G2 |

## 4. 标注统计与分布

| 指标 | 值 |
|---|---|
| 样本数 | 12 |
| 标注数 | 12 |
| 已决标注数 | 8 |
| 歧义队列数 | 4 |
| 歧义率 | 0.333333 |
| 标签分布 | `{"abstain": 1, "contradiction": 2, "entailment": 3, "neutral": 2}` |
| 标签熵(bit) | 1.90564 |
| 置信最小值 | 0.4 |
| 置信 p25 | 0.8675 |
| 置信中位数 | 0.895 |
| 置信 p75 | 0.9125 |
| 置信最大值 | 0.95 |
| 每标注者计数 | `{"ANN-01": 6, "ANN-02": 6}` |
| 歧义原因分布 | `{"annotator_flag": 1, "low_confidence": 1, "multi_rule_hit": 2, "rule_label_conflict": 2}` |
| 已决比例 Wilson 区间 | `[0.390622, 0.86188]` |
| 逐样本覆盖率 | 1 |


## 5. 已决标注（按手册执行、非歧义）

| 样本 ID | 标注 ID | 标签 | 标注者 | 版本 | 依据规则 | 置信 | 终态 |
|---|---|---|---|---|---|---|---|
| S001 | AN-0001 | entailment | ANN-01 | 1.2.0 | R01 | 0.95 | decided |
| S002 | AN-0002 | entailment | ANN-02 | 1.2.0 | R02 | 0.9 | decided |
| S003 | AN-0003 | contradiction | ANN-01 | 1.2.0 | R03 | 0.93 | decided |
| S004 | AN-0004 | contradiction | ANN-02 | 1.2.0 | R06 | 0.88 | decided |
| S005 | AN-0005 | neutral | ANN-01 | 1.2.0 | R04 | 0.86 | decided |
| S006 | AN-0006 | abstain | ANN-02 | 1.2.0 | R05 | 0.91 | decided |
| S007 | AN-0007 | entailment | ANN-01 | 1.2.0 | R01 | 0.89 | decided |
| S008 | AN-0008 | neutral | ANN-02 | 1.2.0 | R04 | 0.84 | decided |

## 6. 歧义队列（独立、待裁决、不与已决混合）

| 样本 ID | 标注 ID | 标签 | 标注者 | 置信 | 依据规则 | 歧义原因 | 触发证据 | 状态 |
|---|---|---|---|---|---|---|---|---|
| S009 | AN-0009 | neutral | ANN-01 | 0.4 | R04 | low_confidence | `{"confidence": 0.4, "confidence_threshold": 0.65}` | pending_adjudication |
| S010 | AN-0010 | entailment | ANN-02 | 0.9 | R01;R02 | multi_rule_hit | `{"multi_rule_threshold": 2, "rule_count": 2, "rule_refs": ["R01", "R02"]}` | pending_adjudication |
| S011 | AN-0011 | entailment | ANN-01 | 0.87 | R01;R03 | multi_rule_hit;rule_label_conflict | `{"annotated_label": "entailment", "expected_labels": ["contradiction", "entailment"], "multi_rule_threshold": 2, "rule_count": 2, "rule_refs": ["R01", "R03"]}` | pending_adjudication |
| S012 | AN-0012 | contradiction | ANN-02 | 0.92 | R04 | rule_label_conflict;annotator_flag | `{"ambiguity_flag": true, "annotated_label": "contradiction", "expected_labels": ["neutral"], "submitted_status": "flagged"}` | pending_adjudication |

队列状态统一为 `pending_adjudication`，`resolution` 留空，交由后续独立标注与金标准裁决处理。

## 7. 互斥与并集守恒

| 校验项 | 值 |
|---|---|
| decided_count | 8 |
| queue_count | 4 |
| annotation_count | 12 |
| sample_count | 12 |
| disjoint | True |
| no_duplicate_decided | True |
| no_duplicate_queue | True |
| union_equals_samples | True |
| union_equals_annotations | True |
| count_conserved | True |
| complete | True |


## 8. 合规校验问题

无合规校验问题（全部标注按手册执行、悬空引用为零）。

## 9. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_schema_complete | 是 | 主产物顶层键 17 个，必备 17 个 | 049_annotations_v1.json |
| manual_fingerprint_recomputable | 是 | 主产物手册指纹等于对规范化手册真实计算的 SHA-256 | 049_annotations_v1.json |
| every_annotation_binds_existing_rule | 是 | 12/12 条标注的依据规则均存在于手册 | 049_annotations_v1.json |
| no_dangling_rule_refs_recorded | 是 | 核验记录中的悬空引用 0 条 | 049_verification.json |
| manual_version_consistent | 是 | 全部标注所用版本与手册 1.2.0 一致 | 049_annotations_v1.json |
| label_enum_legal | 是 | 全部标签在手册标签枚举内 | 049_annotations_v1.json |
| annotator_registered_and_active | 是 | 全部标注者已注册且处于活跃状态 | 049_annotations_v1.json |
| annotator_trained_version_matches | 是 | 全部标注者受训手册版本与当前手册一致 | 049_annotations_v1.json |
| annotator_independence_no_excluded | 是 | 无标注者命中其标注样本的回避约束 | 049_annotations_v1.json |
| per_sample_exactly_one_annotation | 是 | 标注样本 12/12 覆盖且无重复 | 049_annotations_v1.json |
| timestamps_utc_valid_and_ordered | 是 | 时间戳可解析、明确 UTC、录入序号递增且时间非递减 | 049_annotations_v1.json |
| decided_all_manual_compliant | 是 | 已决标注 8 条全部按手册执行 | 049_annotations_v1.json |
| ambiguity_queue_separate_and_pending | 是 | 独立队列 4 项，状态均为 pending_adjudication | 049_annotations_v1.json |
| ambiguity_reasons_explainable | 是 | 每条队列项均带枚举内原因与非空触发证据 | 049_annotations_v1.json |
| queue_decided_disjoint | 是 | 已决 8 与队列 4 样本 ID 不相交 | 049_annotations_v1.json |
| union_conservation_covers_all_samples | 是 | 已决+队列 = 8+4 = 样本 12 | 049_annotations_v1.json |
| statistics_label_distribution_recomputable | 是 | 主产物标签分布等于从已决标注真实复算 | 049_statistics.json |
| statistics_confidence_median_recomputable | 是 | 主产物置信中位数等于真实分位数复算 | 049_statistics.json |
| conservation_record_complete | 是 | 主产物与运行时守恒校验均为 complete | 049_annotations_v1.json |
| csv_row_count_matches | 是 | CSV 行数 12 应等于标注数 12 | 049_annotations.csv |
| jsonl_row_count_matches | 是 | JSONL 行数 12 应等于标注数 12 | 049_annotations.jsonl |
| queue_csv_only_ambiguous_samples | 是 | 队列 CSV 4 行，样本均属于独立队列 | 049_ambiguity_queue.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 049_annotations_detail.json |
| lifecycle_closed_for_every_annotation | 是 | 每条标注均有合规状态、终态与完整闭环轨迹 | 049_annotations_v1.json |
| markdown_states_acceptance_and_origin | 是 | Markdown 报告回写原始验收标准并声明数据来源 | 049_annotations_v1.md |
| module_self_test_all_passed | 是 | 内嵌自测 116/116 通过 | 049_self_test.json |

## 10. 歧义判定口径

| 原因 | 触发条件 |
|---|---|
| low_confidence | 置信度 < 0.65 |
| multi_rule_hit | 援引规则数 >= 2 |
| rule_label_conflict | 援引规则的预期标签不唯一，或不含标注标签 |
| annotator_flag | 标注者主动标记需裁决 |

验收原文回写：标注者按手册执行；歧义样本单独队列
数据来源标记：SYNTHETIC_SELFTEST

