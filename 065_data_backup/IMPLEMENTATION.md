# 065 data_backup · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 065/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 原始数据备份，计算校验和 |
| 输入 | 039-064 产物 |
| 输出 | 备份 + 校验和清单 |
| 产物路径 | outputs/065_backup_manifest.json |
| 验收标准 | 备份后哈希比对一致；异地/异介质一份；校验和登记 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`065_data_backup/s065_data_backup.py`
- 是否需人工参与：`否`
- 独立自测：`python 065_data_backup/s065_data_backup.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 源文件、备份副本、介质标识、校验和均来自真实读盘复制与分块重算；程序只做备份、核验与登记，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_parses | 是 | 主产物 JSON 可解析且步骤号/slug 正确 | 065_backup_manifest.json |
| manifest_schema_complete | 是 | 清单含 sources/media/entries/checksums/archives/restore_drills/conservation/integrity/data_origin | 065_backup_manifest.json |
| entry_schema_nine_fields | 是 | 每条含 ID/源路径/备份路径/介质/字节数/双 SHA-256/时间/状态且哈希为 64 位 | 065_backup_manifest.json |
| source_count_matches_input | 是 | 源文件数 5 与输入一致 | 065_backup_manifest.json |
| source_files_materialized_on_disk | 是 | 每个源文件真实存在于磁盘 | 065_backup_manifest.json |
| source_hashes_recompute_match | 是 | 源文件分块重算 SHA-256 与登记一致 | 065_verification.json |
| all_backup_hashes_equal_source | 是 | 复制后源与备份 SHA-256 逐条相等 | 065_backup_entries.csv |
| backup_hashes_recompute_match | 是 | 备份副本分块重算 SHA-256 与登记一致 | 065_verification.json |
| no_hash_mismatch_entries | 是 | 无哈希不一致条目（不一致即判不合格并列出） | 065_verification.json |
| media_count_ge_two | 是 | 介质/位置副本 3 份（要求 >= 2） | 065_backup_manifest.json |
| media_identifiers_distinct | 是 | 介质标识互异且归一化距离足够 | 065_backup_manifest.json |
| offsite_copy_registered_and_present | 是 | 至少一份异地副本，备份文件真实存在且数量守恒 | 065_backup_manifest.json |
| each_media_backups_exist | 是 | 每个介质的每个备份文件真实存在 | 065_backup_entries.csv |
| conservation_source_equals_each_media | 是 | 备份守恒：源文件数 = 每份备份文件数 | 065_backup_manifest.json |
| checksum_registration_recomputable | 是 | 每个副本校验和逐条可由磁盘重算复核 | 065_checksums.json |
| aggregate_fingerprint_recomputable | 是 | 聚合清单指纹可由读回条目确定性重算 | 065_checksums.json |
| sha256sum_file_matches_disk | 是 | 校验和文件每行 hash 与磁盘重算一致 | 065_checksums.sha256 |
| tar_gz_archives_readable | 是 | tar.gz 归档可被标准解析器读回且成员/哈希一致 | 065_archives.json |
| zip_archives_readable | 是 | zip 归档可被标准解析器读回且成员/哈希一致 | 065_archives.json |
| restore_drills_all_match | 是 | 恢复演练从归档解包并逐文件比对哈希一致 | 065_archives.json |
| tamper_and_missing_detection | 是 | 备份内容被改后复算判不一致、删源判缺失 | 065_verification.json |
| disk_state_no_integrity_issues | 是 | 磁盘状态核验无缺源/损坏/篡改问题 | 065_verification.json |
| multi_format_artifacts_parse | 是 | JSON 主产物 + CSV/JSONL/Markdown + 校验和文件均存在且可解析 | 065_backup_entries.csv |
| embedded_self_test_all_passed | 是 | 内嵌自测 >= 40 且全部通过 | 065_self_test.json |
| data_provenance_declared | 是 | 主产物声明数据来源且运行期存在输入血缘 | 065_backup_manifest.json |
| main_artifact_exists | 是 | 主产物 065_backup_manifest.json 存在 | 065_data_backup/outputs/065_backup_manifest.json |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_064'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 065_archives.json | 12184 | 960ae0ccc08fc894f2e47b8bc0ccb7892e15e962afc344e9db4e6ea6c1499d4e |
| 065_backup_entries.csv | 4726 | a1805fe297d2a57b1645a4fefcc06ccf84571305c1d91501678a0170e2afa549 |
| 065_backup_entries.jsonl | 7194 | a53b6685960e40cfe7ea94161106ce69108a75200200cddcc8ed78ac44024def |
| 065_backup_manifest.json | 34256 | f3f66084a17df3f78e8167259e29e2a9fccd67c05e76675affe284f6c6d80b73 |
| 065_backup_report.md | 9984 | c5ace71a462e35bbbfc8b9369768956cc08daa71ed2425e422ef25e793689623 |
| 065_checksums.json | 7582 | 77d45d6d9aa94d239481034094d5d251df2b1cc9964a732e4a214c9a612ce25a |
| 065_checksums.sha256 | 1760 | 4b8ac88186b66d52e1e8d22ef6b4cd82b82756f9e5f019b8df5f901c1988edfb |
| 065_self_test.json | 28707 | 3dfd126f85da2e5b540152db82b32a3c5327a4c6dcdd10e965389910eea2ee1e |
| 065_verification.json | 5444 | 6fe88845c83a0ed6689005bb2fd127c42c9c6d18e1b1c288048fe5cad2ccc66c |
| _manifest.json | 4367 | cf7a9ddc5374fa8c021849190f2046fd9d199649e4b6ac503daabd5280efe5f0 |
| _result.json | 7812 | 1ec13f610d84ea80a9ab53163488eb97e46824d181589e731e4de4d4ec5d596e |
| archives/MEDIA_CLOUD_OBJECT_C.tar.gz | 595 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 |
| archives/MEDIA_CLOUD_OBJECT_C.zip | 1001 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 |
| archives/MEDIA_LOCAL_DISK_A.tar.gz | 595 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 |
| archives/MEDIA_LOCAL_DISK_A.zip | 1001 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 |
| archives/MEDIA_OFFSITE_TAPE_B.tar.gz | 595 | 0a90257da0ceafca78fe02b6e70c9aa38ab8fb9bdc999d141c42796ed00a8b24 |
| archives/MEDIA_OFFSITE_TAPE_B.zip | 1001 | 85ffdd4dd36ef468a9159776062ab25557726b290e7430b4b70e05d32078b891 |
| source/raw/field_notes_002.md | 172 | be50d124d98b89405d703d27ecddec168bba769a77149b926c7a8bfce0313f07 |
| source/raw/measurements_001.csv | 126 | c91fbd3c208aaee90d360cd1aa471cd1f4861da55c7fe8adde925acd72084047 |
| source/raw/run_config_004.json | 101 | 9af3988487fcf6d193e9f03b5035f61c8479d1c63849c7da03a053785e38e74e |
| source/raw/seed_bytes_005.hex | 11 | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |
| source/raw/spectra_003.bin | 11 | d968d5d3ac03622040adbc8b5477ea2429dc9567d574a68824a43828e0566b62 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| aggregate_fingerprint | 6d73753c8ba1fc1939b706bc1cdd8d8efd57c9d0a57e76c79c251ab2bd93a6de |
| archive_count | 6 |
| archive_formats | ["tar.gz", "zip"] |
| backup_entry_count | 15 |
| checksum_record_count | 15 |
| conservation_all_equal | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "065_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/065_input.json", "rows": 1, "sha256": "55c0d10773e2b7340cc1b55190c8b7fdeea366365e2cb567ed2ef6a9a9a98cca"}, {"name": "upstream_064", "origin": "UPSTREAM_STEP_064", "path": "064_record_integrity_check/outputs/064_integrity_report.json", "rows": 1, "sha256": "ca1e4e47af067d0c6d7d22401c6ddad919883936cbfbbd92a06ae482417218b |
| disk_issue_count | 0 |
| hash_mismatch_count | 0 |
| media_count | 3 |
| mode | selftest |
| offsite_copies | 2 |
| recompute_issue_count | 0 |
| restore_drill_count | 3 |
| self_test_passed | 98 |
| self_test_total | 98 |
| source_count | 5 |
| upstream_064_available | True |
| upstream_064_used | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 065_input | selftest_inputs/065_input.json | SYNTHETIC_SELFTEST | 55c0d10773e2b7340cc1b55190c8b7fdeea366365e2cb567ed2ef6a9a9a98cca |
| upstream_064 | 064_record_integrity_check/outputs/064_integrity_report.json | UPSTREAM_STEP_064 | ca1e4e47af067d0c6d7d22401c6ddad919883936cbfbbd92a06ae482417218bf |

## 8. 复现命令

```bash
python -m research_agent run 65 --selftest
python 065_data_backup/s065_data_backup.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
