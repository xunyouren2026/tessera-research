# 049 eval_set_annotation · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 049/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 人工标注评估集 |
| 输入 | 048 |
| 输出 | 标注结果 v1 |
| 产物路径 | outputs/049_annotations_v1.json |
| 验收标准 | 标注者按手册执行；歧义样本单独队列 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`049_eval_set_annotation/s049_eval_set_annotation.py`
- 是否需人工参与：`是`
- 独立自测：`python 049_eval_set_annotation/s049_eval_set_annotation.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:23+00:00 |
| 结束(UTC) | 2026-12-27T04:27:23+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 标注标签、依据规则、置信均来自输入材料；程序只做按手册合规校验、歧义识别与隔离、统计与渲染，不代写标签、不替人裁决 |

## 4. 验收断言逐条结果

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
| main_artifact_exists | 是 | 主产物 049_annotations_v1.json 存在 | 049_eval_set_annotation/outputs/049_annotations_v1.json |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 26 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_048'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 049_ambiguity_queue.csv | 597 | e61ad86e0ef9f66917e91a58cb3527b0cec0f728812538e754f4f7f6aa341a10 |
| 049_annotations.csv | 1629 | 2dcd7a1d064f615d1ab8cf78ba5ea54502186a3c73439a880b7663b30479d28c |
| 049_annotations.jsonl | 11492 | d00a4eacaf105a04e9f4d3f500b728a362d77fce3607b6a43b979b789e40110d |
| 049_annotations_detail.json | 19633 | 8333ac467e574b2d671cfea91026060f88c383545d7a202f4fff8b9f6db0a9c9 |
| 049_annotations_v1.json | 27024 | e29e57d86e380ec2a173938ce5bce70ec5a91d0b5a691cd079a9a3eb8aee2de9 |
| 049_annotations_v1.md | 8248 | 09d260af693c2c1f83eef52221e87655806c43f3b4ec6fa3eaa5a8a841d8404e |
| 049_self_test.json | 56545 | 424afc83f049420b4e481619aa555aa1fb9862ffea415e506b0b7281b04f397e |
| 049_statistics.json | 1737 | f1b4525e495453c61064e8b822402ee44ef5a0ca23d228abb590fd5d1d5fea38 |
| 049_verification.json | 3295 | 1917e13c4f9105ae2032e50a52adaa7adbcf26ac3aa88adb4d5c693ff93f2a36 |
| _manifest.json | 1968 | b6a241e921917aeb907e74d21f696fc49543b09331351bf95a08db128ceb34ce |
| _result.json | 7797 | d811e6921377e26da8f1f38f712c6c6dcadbf0ff3e7db57eda21fb81724d3683 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| ambiguity_queue_count | 4 |
| ambiguity_rate | 0.333333 |
| annotation_count | 12 |
| conservation_complete | True |
| dangling_rule_ref_count | 0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "049_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/049_input.json", "rows": 1, "sha256": "23b15bc6717ab9279f0db393c461bb7cb1b27e1de799ba6f949e28aaeb9b444f"}, {"name": "upstream_048", "origin": "UPSTREAM_STEP_048", "path": "048_eval_set_construction/outputs/048_eval_raw", "rows": 9, "sha256": "7604be518d69882abeb09ee9c9320ac1cf2ab3c429a95563411e95eebab83f65"}] |
| decided_count | 8 |
| manual_fingerprint | 23ef979469cd69d375812e639468c070aeee788f71273ddfd09fb01d3b449b42 |
| manual_version | 1.2.0 |
| mode | selftest |
| sample_count | 12 |
| schema_error_count | 0 |
| self_test_passed | 116 |
| self_test_total | 116 |
| upstream_048_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 049_input | selftest_inputs/049_input.json | SYNTHETIC_SELFTEST | 23b15bc6717ab9279f0db393c461bb7cb1b27e1de799ba6f949e28aaeb9b444f |
| upstream_048 | 048_eval_set_construction/outputs/048_eval_raw | UPSTREAM_STEP_048 | 7604be518d69882abeb09ee9c9320ac1cf2ab3c429a95563411e95eebab83f65 |

## 8. 复现命令

```bash
python -m research_agent run 49 --selftest
python 049_eval_set_annotation/s049_eval_set_annotation.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
