# 039 raw_data_collection · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 039/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 收集原始数据/材料，清洗格式 |
| 输入 | 029 数据计划 |
| 输出 | 原始数据集（未修改保留） |
| 产物路径 | outputs/039_raw_data/ |
| 验收标准 | 原始文件只读留存；清洗脚本与原始数据分离；记录数据字典 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`039_raw_data_collection/s039_raw_data_collection.py`
- 是否需人工参与：`否`
- 独立自测：`python 039_raw_data_collection/s039_raw_data_collection.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:42+00:00 |
| 结束(UTC) | 2026-12-27T04:37:42+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 原始文件按登记字节只读封存，清洗脚本物理分离，数据字典逐字段登记并与表头双向核对；程序不改写原始内容、不判定许可合规、不代写研究结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| post_write_readonly_seal_and_hash | 是 | 3 个原始文件权限位无写位且哈希/大小与索引一致 | 039_raw_data/_index.json |
| post_write_sha256_recomputed | 是 | 写盘后重算 SHA-256 与登记期望值逐项一致 | 039_raw_data/_index.json |
| post_write_size_recomputed | 是 | 写盘后重算字节数与登记期望值逐项一致 | 039_integrity.jsonl |
| raw_dir_contains_no_script | 是 | 原始数据目录 3 个文件，脚本类违规 0 个（含 .py 后缀检查） | 039_verification.json |
| cleaning_scripts_physically_separated | 是 | 原始目录 039_raw_data 与脚本目录 039_cleaning_scripts 不重叠，脚本文件 True | 039_cleaning_scripts/clean_and_summarize.py |
| index_lists_every_file_sha256 | 是 | 索引列出 3 个文件且 SHA-256 均为 64 位十六进制 | 039_raw_data/_index.json |
| directory_artifact_min_two_files | 是 | 目录型主产物含 3 个真实数据文件 + _index.json | 039_raw_data/_index.json |
| dictionary_all_fields_valid | 是 | 数据字典 18 字段，schema 问题 0 条 | 039_data_dictionary.csv |
| dictionary_csv_row_count_matches | 是 | 字典 CSV 行数 18 应等于字段数 18 | 039_data_dictionary.csv |
| dictionary_header_bidirectional | 是 | 表头每列有字典定义、字典每字段出现在表头 | 039_verification.json |
| collection_manifest_conservation | 是 | 登记 3 个，落盘 3 个 | 039_collection_register.json |
| no_duplicate_sources | 是 | 按来源标识/内容哈希/来源URI 检测重复，发现 0 组 | 039_duplicate_report.json |
| batch_fingerprint_reproducible | 是 | 按文件溯源字段重算批次指纹与索引记录一致 | 039_batch_fingerprint.txt |
| licenses_declared_for_all_files | 是 | 许可表 1 条，引用问题 0 条 | 039_collection_register.json |
| values_within_dictionary_ranges | 是 | CSV 数据逐值复核，越界 0 条 | 039_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 99/99 通过 | 039_self_test.json |
| multi_format_artifacts_present | 是 | JSON/CSV/JSONL/MD/TXT 多格式产物齐全 | 039_collection_register.json |
| report_declares_data_origin | 是 | 报告声明数据血缘 RESEARCHER_INPUT | 039_collection_report.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 039_collection_report.md |
| report_lists_all_raw_files | 是 | 报告登记清单包含全部原始文件名 | 039_collection_report.md |
| collection_batch_json_roundtrip | 是 | 采集批次数据模型 JSON 往返一致 | 039_collection_register.json |
| input_provenance_recorded | 是 | 数据血缘 2 条 | _result.json |
| main_artifact_exists | 是 | 主产物 039_raw_data 存在 | 039_raw_data_collection/outputs/039_raw_data |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 4 |  |
| declared_artifacts_exist | 是 | 声明产物 13 个，实际存在 13 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 22 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_029'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 039_batch_fingerprint.txt | 466 | ded2c2098749e5e591b43b5e5982309a4aad6d7fbf5fc18ea63ab0b0278606d7 |
| 039_cleaning_scripts/clean_and_summarize.py | 764 | 0fa5fe1e3665e220aa413f1f94255342e51f9849670c520d30c5c44420f2fcc7 |
| 039_cleaning_scripts/README.md | 563 | cd23f021ee121c956cd6dc22d2ea1beea8757c1cccd88ada4672b46b4142f22c |
| 039_collection_register.json | 2829 | 3cb60c5875a9b27100bbc296c3bad04ccbf240ac1e3f636bf799f388225bf318 |
| 039_collection_report.md | 10126 | 4ab50ed5e1e04f77dd66bde5b54bc5da2742cbf1261a831f3bb02919c797a218 |
| 039_data_dictionary.csv | 3315 | 28dea4494bd02863ec78eed38c5912fdac173f32c3f3bdbd9b7e0f25f1ef62d5 |
| 039_duplicate_report.json | 179 | d749f34f3acb59dc4d323b34dc0e1ca8fe2550fd341d3c83342b07fd4a221f2d |
| 039_integrity.jsonl | 1182 | 2a64e8ccb820f47c74abac0e3cb8b7fc7020cd3c28b8de4d99928c31c47bb38d |
| 039_raw_data/_index.json | 1399 | b6982bb5dda96312323520d9dce3698c140275b95c7bcf7ba8aee3d76d338d36 |
| 039_raw_data/dryrun_declaration.txt | 2193 | 2f6fccb44c282f48ec231b8d3773c00bd8a5b17006c241b2b854f6fb1d99a855 |
| 039_raw_data/dryrun_lap_shear_C01.csv | 272 | bc9fa7863922117992fcb7593555515ff42fd42915558ec286a459be701bc0f6 |
| 039_raw_data/dryrun_lap_shear_C02.csv | 275 | bb5f2ef8cb923969a6cf419d763691902c7a9e81b2182197d3179f150f4285df |
| 039_self_test.json | 12839 | 77b3767ebfaf3180ae653b1c16aff719e75de4d05033526dfba0bc64eb63639f |
| 039_verification.json | 3915 | d0c112feaa9da885eb4db299b5b35bda18d9f9d790bb2411147a472eca480e64 |
| _manifest.json | 3099 | e104bc856c513bcc266d317fc386f785f29068889bb631325c8540aa4d5b0f5b |
| _result.json | 7589 | f879dd0e57bb85b7279c2850ab86be78d640f6b828ff076ef986baebf0d3ccbf |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| batch_fingerprint | 3b8c29a14bca6c0295182b3f1564dd5902fc287f2f287f1f9ef2c845e17027ad |
| csv_count | 2 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "039_input", "origin": "RESEARCHER_INPUT", "path": "inputs/039_input.json", "rows": 1, "sha256": "37776f915ad4d5009784d348d6fac36673de64465092295a362691fa7a7ee069"}, {"name": "upstream_029", "origin": "UPSTREAM_STEP_029", "path": "029_data_source_design/outputs/029_data_plan.md", "rows": 1, "sha256": "12daf94299a1312652a928424ad3084c52d24c682400131f8dd064fbbf3a9ff4"}] |
| dictionary_field_count | 18 |
| dictionary_issues | 0 |
| duplicates_found | 0 |
| file_count | 3 |
| header_consistent | True |
| license_count | 1 |
| license_issues | 0 |
| manifest_conservation_ok | True |
| misplaced_script_count | 0 |
| mode | real |
| physical_separation | True |
| post_write_hash_matches | 3 |
| readonly_sealed_count | 3 |
| self_test_passed | 99 |
| self_test_total | 99 |
| upstream_029_available | True |
| upstream_029_files | 1 |
| value_violations | 0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 039_input | inputs/039_input.json | RESEARCHER_INPUT | 37776f915ad4d5009784d348d6fac36673de64465092295a362691fa7a7ee069 |
| upstream_029 | 029_data_source_design/outputs/029_data_plan.md | UPSTREAM_STEP_029 | 12daf94299a1312652a928424ad3084c52d24c682400131f8dd064fbbf3a9ff4 |

## 8. 复现命令

```bash
python -m research_agent run 39 --selftest
python 039_raw_data_collection/s039_raw_data_collection.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
