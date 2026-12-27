# 048 eval_set_construction · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 048/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 构建评估集：正例/边界/应拒答 |
| 输入 | 027 指标 |
| 输出 | 评估集（未标注）+ 构建记录 |
| 产物路径 | outputs/048_eval_raw/ |
| 验收标准 | 三类样本齐全；构建过程与来源可复现；与训练数据无泄漏 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`048_eval_set_construction/s048_eval_set_construction.py`
- 是否需人工参与：`否`
- 独立自测：`python 048_eval_set_construction/s048_eval_set_construction.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:23+00:00 |
| 结束(UTC) | 2026-12-27T04:27:23+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 候选、训练样本、配额与阈值均来自输入材料与可选上游；程序只做 schema 校验、可解释类别标注、分层抽样、泄漏拦截与可复现登记，不代写题面、不伪造上游 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| three_categories_present | 是 | 三类计数 {'typical': 8, 'boundary': 5, 'adversarial': 3} | 048_eval_raw/eval_set.json |
| category_counts_match_apportioned_quota | 是 | 实际 [8, 5, 3] vs 配额 [8, 5, 3] | 048_eval_raw/eval_set.json |
| quota_conservation | 是 | 配额和 16、样本数 16、目标 16 | 048_eval_raw/build_record.json |
| every_sample_schema_complete | 是 | 16/16 条 schema 齐全 | samples.jsonl |
| every_sample_source_traceable | 是 | 16/16 条绑定来源 ID 与定位 | samples.jsonl |
| every_sample_category_annotated | 是 | 逐条标注类别、命中规则、理由与信号 | samples.jsonl |
| no_intra_set_duplicates | 是 | 规范化指纹唯一数 16/16 | 048_eval_raw/leakage_report.json |
| zero_leakage_intersection | 是 | 评估集与训练语料交集 0 | 048_eval_raw/leakage_report.json |
| leaks_explicitly_blocked | 是 | 构建期显式拦截 2 条泄漏候选 | 048_eval_raw/leakage_report.json |
| rebuild_byte_hash_identical | 是 | 重建哈希 f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885 == 首次 f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885 | 048_eval_raw/build_record.json |
| eval_set_json_readback_hash_matches | 是 | 从 eval_set.json 读回样本重算哈希与登记值一致 | 048_eval_raw/eval_set.json |
| build_record_registers_params_source_and_inputs | 是 | 构建记录含参数、源码 SHA-256 与来源 SHA-256 | 048_eval_raw/build_record.json |
| jsonl_row_count_matches_eval_size | 是 | JSONL 16 行 / 评估集 16 条 | 048_eval_raw/samples.jsonl |
| csv_row_count_matches_eval_size | 是 | CSV 16 行 / 评估集 16 条 | 048_eval_raw/samples.csv |
| schema_defines_all_required_fields | 是 | schema.json 覆盖七个必需字段 | 048_eval_raw/schema.json |
| dir_index_sha256_valid | 是 | _index.json 校验 8 个文件 SHA-256 | 048_eval_raw/_index.json |
| upstream_availability_recorded | 是 | 可选上游训练/指标来源的可用性如实登记 | 048_eval_raw/leakage_report.json |
| module_self_test_all_passed | 是 | 内嵌自测 98/98 通过 | 048_self_test.json |
| report_rendered_from_real_data | 是 | Markdown 报告回写规范哈希与三类配额 | 048_eval_raw/README.md |
| main_artifact_exists | 是 | 主产物 048_eval_raw 存在 | 048_eval_set_construction/outputs/048_eval_raw |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 9 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_027', 'UPSTREAM_STEP_044'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 048_eval_raw/_index.json | 1679 | 0bcec65a86566ba5d014ce7cd3e21b6332188b8151fba2f9f498c538928f65c7 |
| 048_eval_raw/build_record.json | 2472 | d5e088fd0a13b958db6ae10fc08dc4ab8756d9729f8da535ed83ef416b2f950e |
| 048_eval_raw/eval_set.json | 16102 | f24508cd5daf8c7bfa6046ee26a67fdd94ce5f7c34a8bf80d12c3a01578fd345 |
| 048_eval_raw/leakage_report.json | 3107 | 29ca85c8dfa06139911a1e9c663d5b3aa016f0c72ae04791221f7f582e7cd42d |
| 048_eval_raw/README.md | 2326 | 3f3daa94429c5c6005abc8beadfdef0fdf6d1fc9722a75d8daf9b5cdf5e0686f |
| 048_eval_raw/report.txt | 1764 | 61758ee44cee5b56ffc27b5851e5f049030f669a967938bd616683c84244d2e1 |
| 048_eval_raw/samples.csv | 5571 | 2b04a9df35adb16d63252a3ef33147def709cf0fc15d1da4a6cc1900b522b944 |
| 048_eval_raw/samples.jsonl | 12361 | 4774cfeee9d2543dd922eaea098ccc20754a629eb9c967d46248570ef1ac4027 |
| 048_eval_raw/schema.json | 2680 | 2018704f1ccb1478771a44f8cb3b149fb6558328c7e082d5b92ae0fb211407f9 |
| 048_self_test.json | 19623 | 972ca4935a9eaf2e12959a0d8bc6ee3e57aa4483747dc3bdfc9509e967ea81e6 |
| 048_verification.json | 1563 | 9499be3e4a953a890c69a5bc2ae7971766514edd670efadd54f9735c872b5d92 |
| _manifest.json | 2423 | 1581778360616da422afa0695525d884543236998c2a2a727b0d244d09126f7e |
| _result.json | 7288 | e298ae59d2c0c50e4926304278601c2b2de0135cc660d91181d44ad553642a19 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocked_leaks | 2 |
| canonical_sha256 | f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885 |
| category_counts | {"adversarial": 3, "boundary": 5, "typical": 8} |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "048_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/048_input.json", "rows": 1, "sha256": "7f268e857f9126af8bdbbc3d983ff32e83fe66dec992287d6b79f999b846653c"}, {"name": "upstream_044", "origin": "UPSTREAM_STEP_044", "path": "044_baseline_implementation/outputs/044_baseline", "rows": 11, "sha256": "fd7177d7219dce44cd427691ff0ef4aef6243b006f0cc37e70dae326f5aa8116"}, {"name |
| duplicates_removed | 2 |
| final_eval_size | 16 |
| final_intersection_size | 0 |
| mode | selftest |
| quota_apportioned | {"adversarial": 3, "boundary": 5, "typical": 8} |
| quota_conserved | True |
| rebuild_identical | True |
| self_test_passed | 98 |
| self_test_total | 98 |
| source_sha256 | 313370a00212e0cd6c46775d6001d6fab96d82d93f3662b8dc3f9bf80d3ff2f8 |
| training_corpus_size | 25 |
| upstream_metrics_available | True |
| upstream_training_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 048_input | selftest_inputs/048_input.json | SYNTHETIC_SELFTEST | 7f268e857f9126af8bdbbc3d983ff32e83fe66dec992287d6b79f999b846653c |
| upstream_044 | 044_baseline_implementation/outputs/044_baseline | UPSTREAM_STEP_044 | fd7177d7219dce44cd427691ff0ef4aef6243b006f0cc37e70dae326f5aa8116 |
| upstream_027 | 027_metric_definition/outputs/027_metrics.md | UPSTREAM_STEP_027 | b70dc9cb9838fbc5bcfdfee1bdf0d0e6aba9ad4eba972838755ca7bcb8b12760 |

## 8. 复现命令

```bash
python -m research_agent run 48 --selftest
python 048_eval_set_construction/s048_eval_set_construction.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
