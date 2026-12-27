# 040 structuring_script · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 040/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 编写结构化脚本，输出标准格式 |
| 输入 | 039 原始数据 |
| 输出 | 结构化数据集 + 脚本 |
| 产物路径 | outputs/040_structured/ |
| 验收标准 | 脚本可重跑（同输入同输出）；输出格式有 schema |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`040_structuring_script/s040_structuring_script.py`
- 是否需人工参与：`否`
- 独立自测：`python 040_structuring_script/s040_structuring_script.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:42+00:00 |
| 结束(UTC) | 2026-12-27T04:37:42+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 统一记录、schema、失败明细与重跑证据均由输入材料经纯函数派生；程序只做结构化解析与确定性验证，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| schema_defined_with_version_and_fingerprint | 是 | schema_version=1.0.0 fields=9 | 040_structured/schema.json |
| schema_fingerprint_matches_recompute | 是 | recomputed=ea0d2523486a9062bb8a0e2a767f21256e279c0f276e5c121d2985d1faa36de6 | 040_structured/schema.json |
| success_records_pass_schema_recheck | 是 | success_records=6 rechecked_clean=True | 040_structured/records.json |
| violations_explicitly_listed | 否 | listed=0 expected=0 | 040_structured/validation_issues.json |
| parse_stats_conservation | 是 | per_source_conserved=True global_conserved=True | 040_structured/parse_stats.json |
| failure_details_cover_all_failures | 否 | failed_records=0 detail_lines=0 | 040_structured/failures.jsonl |
| rerun_byte_identical | 是 | two_run_identical=True third_recompute_disk_equal=True | 040_structured/rerun_verification.json |
| no_timestamp_in_artifacts | 是 | scanned=13 hits=[] | 040_structured/_index.json |
| index_lists_files_with_sha256 | 是 | indexed_files=12 | 040_structured/_index.json |
| index_sha256_matches_disk | 是 | verified=12 files | 040_structured/_index.json |
| multi_format_record_counts_consistent | 是 | json=6 csv=6 jsonl=6 expected=6 | 040_structured/records.json |
| repro_fingerprint_matches_script_and_params | 是 | script_sha=cbda2070f945 | 040_structured/repro_fingerprint.json |
| field_mapping_applied | 是 | field_names=['chirality_pair', 'orientation_deg', 'catechol_molpct', 'lap_shear_kpa', 'interface_energy_jm2', 'substrate_ra_um', 'cure_temp_c', 'ambient_humidity_pct', 'dry_film_um'] | 040_structured/records.json |
| typed_values_are_native_types | 否 | checked=6 float_scores | 040_structured/records.json |
| content_fingerprint_recomputable | 是 | fingerprint=bacb52cff4be | 040_structured/records.json |
| module_self_test_all_passed | 是 | selftest=104/104 | 040_self_test.json |
| main_artifact_exists | 是 | 主产物 040_structured 存在 | 040_structuring_script/outputs/040_structured |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 13 |  |
| declared_artifacts_exist | 是 | 声明产物 15 个，实际存在 15 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_039'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 040_self_test.json | 22665 | 288d548d665c2d4065736cbb8d59ee2954cecf0f90d5ac3289e91c498e4a0824 |
| 040_structured/_index.json | 2156 | c72d26bc66c414dd82688fbf7a094d4ffd75d87b571d062493842100fef889c5 |
| 040_structured/failures.jsonl | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
| 040_structured/parse_stats.json | 1249 | 5a66051914ce6163bb3c11cfe4f37de4779a59c73f42fad4a05f900c226c86d7 |
| 040_structured/records.csv | 655 | 2a635ef954d755182c574507f809b427b57f7b2a213c0e419553d31293c17d64 |
| 040_structured/records.json | 7540 | cb09decefcdd0346b7febc92ebe1b661080adbcfcdb6f9f57460b126e4a29f1d |
| 040_structured/records.jsonl | 4005 | 93f1f4c10ec0c35e4b7a543c4dd805db97791c3b49d94a7fdb69388b95eb052f |
| 040_structured/records.md | 1606 | 0d502be3d768d775f18e660f5b7af5ad67dabf5f9e5308135bd5f07789eebef3 |
| 040_structured/records_delimited.txt | 573 | c194586fcba3a15eb214ef47ca72684d586fb8347f821a3244aa734c6f117bf6 |
| 040_structured/records_fixed_width.txt | 735 | 02ce0de91af3019c5635ffd56727e3d1c0fb66009310ec033fd0144cfa9a8ff7 |
| 040_structured/repro_fingerprint.json | 782 | b07813e8b421590f81ffa193f3ef66455ddc6e259f9cdd1c29ea504b4ad9d205 |
| 040_structured/rerun_verification.json | 3660 | 2fd85b1c7b53fc1966f88819839408a8f83196c1c7a35c9e84eef2714ccc4f26 |
| 040_structured/schema.json | 4119 | d95d06c09e150408ad2773b0c0510a83602bf666ffc5d53c0b077f6283936de9 |
| 040_structured/validation_issues.json | 107 | f569ce09ed865f56bf48e1d51a4d02282aaf07cd88b87d82ad63c17c9b8b0610 |
| 040_verification.json | 3644 | 96a1c1cc5b4c5573d6c70a15e468124ecb5853c2688d6b2cfef14fd143d1fe99 |
| _manifest.json | 3338 | ed94fe8623bb1f4899ba2b00b9cda807dc3da41ea7cbd519346a5d68cfa26afa |
| _result.json | 6462 | 52c281423425f01b12d159bab11ca82c1076f1db2e26e83d1acd2f096b293c54 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| artifact_file_count | 13 |
| content_fingerprint | bacb52cff4be1085e657d4815c29ef51209757b99bb3c661b78e75c642ecd936 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "040_input", "origin": "RESEARCHER_INPUT", "path": "inputs/040_input.json", "rows": 1, "sha256": "8a3afbde5cd93f2b1fcbfd4f83360433d9d3cf9f601ed4c550262f3be659d2a9"}, {"name": "upstream_039", "origin": "UPSTREAM_STEP_039", "path": "039_raw_data_collection/outputs/039_raw_data", "rows": 4, "sha256": "6b2dae30f7e09cee4db921c818724f5f40f363621c9ba7f70a916774f3751c22"}] |
| failed_count | 0 |
| failure_detail_count | 0 |
| mode | real |
| nondeterminism_hits | 0 |
| record_count | 6 |
| rerun_byte_identical | True |
| rerun_overall_sha | de7d6593f1d3091a8588717c88ee595dc97d59c7735f0737ffe2615e95fa8c49 |
| schema_fingerprint | ea0d2523486a9062bb8a0e2a767f21256e279c0f276e5c121d2985d1faa36de6 |
| schema_version | 1.0.0 |
| self_test_passed | 104 |
| self_test_total | 104 |
| skipped_count | 0 |
| stats_conserved | True |
| success_count | 6 |
| upstream_039_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 040_input | inputs/040_input.json | RESEARCHER_INPUT | 8a3afbde5cd93f2b1fcbfd4f83360433d9d3cf9f601ed4c550262f3be659d2a9 |
| upstream_039 | 039_raw_data_collection/outputs/039_raw_data | UPSTREAM_STEP_039 | 6b2dae30f7e09cee4db921c818724f5f40f363621c9ba7f70a916774f3751c22 |

## 8. 复现命令

```bash
python -m research_agent run 40 --selftest
python 040_structuring_script/s040_structuring_script.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
