# 014 search_execution · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 014/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 执行检索，导出全部命中记录 |
| 输入 | 013 协议 |
| 输出 | 各库原始导出文件（RIS/BibTeX/CSV） |
| 产物路径 | outputs/014_raw_exports/ |
| 验收标准 | 按协议逐库执行并记录执行日期与命中量；原始导出保留不修改 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`014_search_execution/s014_search_execution.py`
- 是否需人工参与：`否`
- 独立自测：`python 014_search_execution/s014_search_execution.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:56:28+00:00 |
| 结束(UTC) | 2026-12-27T04:56:29+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 原始导出文本来自输入材料并按字节原样落盘；程序真实执行了多格式解析、计数守恒、重复导出检测、缺失标记、状态机与 SHA-256 清单复核，不联网、不代真文献、不改写检索式 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| at_least_two_export_files | 是 | 原样落盘导出文件 6 个，目录内可见 10 个 | 014_raw_exports/_index.json |
| index_lists_every_export_file | 是 | 清单登记 6 个文件，落盘 6 个 | 014_raw_exports/_index.json |
| index_hashes_recompute | 是 | 6/6 个导出文件哈希复核一致 | 014_raw_exports/_index.json |
| raw_export_preserved_unmodified | 是 | 6/6 个导出文件与输入文本字节一致 | 014_integrity.json |
| declared_hits_equals_parsed_count | 是 | 6/6 个批次命中数守恒 | 014_verification.json |
| count_conservation_recorded | 是 | 守恒记录 6 条，应等于实际批次 6 | 014_verification.json |
| query_and_date_recorded | 是 | 7 个批次均记录检索式与执行日期 2026-01-10 | 014_batch_registry.json |
| duplicate_export_detection_recorded | 是 | 指纹 6 个，重复组 1 组 | 014_verification.json |
| missing_batches_explicitly_flagged | 是 | 缺失库 ['Web of Science']，显式标记批次 1 个 | 014_verification.json |
| batch_state_machine_terminal | 是 | 7/7 个批次处于合法终态 | 014_batch_registry.json |
| cross_db_identity_normalized | 是 | 25 条记录均带规范化跨库标识键 | 014_records.jsonl |
| records_jsonl_row_count_conserved | 是 | JSONL 行数 25 == 解析记录总数 25 | 014_records.jsonl |
| cross_database_duplicates_detected | 是 | 跨库簇 2 组，重算 2 组 | 014_verification.json |
| multi_format_rendering_present | 是 | Markdown / JSON / CSV / JSONL 四类产物均存在且非空 | 014_raw_exports/014_export_report.md |
| module_self_test_all_passed | 是 | 内嵌自测 107/107 通过 | 014_self_test.json |
| report_declares_protocol_and_acceptance | 是 | 报告回写协议编号/执行日期/验收标准，且无占位标记 | 014_raw_exports/014_export_report.md |
| main_artifact_exists | 是 | 主产物 014_raw_exports 存在 | 014_search_execution/outputs/014_raw_exports |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 12 |  |
| declared_artifacts_exist | 是 | 声明产物 14 个，实际存在 14 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 014_batch_registry.csv | 2210 | 86ec8a09ec3405718bfa599031122dc897498a30de98255597076bd29da17b3b |
| 014_batch_registry.json | 27428 | 7f4fb86235f854e4a574fcc9dd7da8e3461e48fbdc722e247db0d646893f6120 |
| 014_integrity.json | 4052 | 0e04558aec8402701c6f0853988a0446da25d7c063df7abbbf9df4dff8d38d57 |
| 014_raw_exports/014_export_report.md | 6052 | e56e1e80257cfaa77280a8d7841cff328cc48468fd9da430bb85b3096f8652f6 |
| 014_raw_exports/_index.json | 2225 | de089dfe73b23c3b847a73bbdfed8ba09f855b702d6b722a53c4258e86375900 |
| 014_raw_exports/b01_pubmed.csv | 594 | 8b0fdebedcb0ea1af88a44132319ef9497e28954c82ad823c3d531814dced43d |
| 014_raw_exports/b02_ieee_xplore.json | 776 | e4ff21efccec7f2fae4128cd24690e654b5877722a3d01568449ffcbb64c3a73 |
| 014_raw_exports/b03_acm_dl.ris | 586 | 9f61d8bdd5a8b77f30a2e44498526a936f9b271014a8307a9e1e6294a303ab9f |
| 014_raw_exports/b04_cnki.bib | 702 | ce894f22136e7cc1946e1f8b14f4a72da1832817debbc5ea1c05b73953889fec |
| 014_raw_exports/b05_scopus.csv | 316 | 5dce1973f2154b7cc36b34588a00710fd96562f77ed7e363c13088542732e023 |
| 014_raw_exports/b06_scopus.csv | 316 | 5dce1973f2154b7cc36b34588a00710fd96562f77ed7e363c13088542732e023 |
| 014_records.jsonl | 7153 | 5a5f1a7f695f824a66d13e6eb45874352f0b0f8fb477e11dc10be4558d74bf81 |
| 014_self_test.json | 24288 | ce742179e99fa90f6230d57f6244c43320915364b51653e796703c3e9a37fa8c |
| 014_verification.json | 2122 | 421eea7e87b8ff348b711675d79eaa466cd0be05b780a9e17e7a8d7f46ea3a07 |
| _manifest.json | 3076 | 6f851f35162ea2d5abab736424f458dbdcf0c069209adbd6d15133ac16af72f3 |
| _result.json | 5926 | d239b3146aae12d26a21625b161b88d3f87fd9433154068ee5cf743faac9e5c1 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| all_conserved | True |
| batch_count | 7 |
| cross_database_cluster_count | 2 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "014_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/014_input.json", "rows": 1, "sha256": "f98e456e52bc1301e657a329792cd2c40298ac2e8b7c7fe578514fe4b14ebe80"}] |
| duplicate_export_group_count | 1 |
| execution_date | 2026-01-10 |
| export_file_count | 6 |
| grand_total_effective | 22 |
| grand_total_raw | 25 |
| manifest_all_ok | True |
| missing_database_count | 1 |
| mode | selftest |
| protocol_id | PROT-013-SELFTEST |
| self_test_passed | 107 |
| self_test_total | 107 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 014_input | selftest_inputs/014_input.json | SYNTHETIC_SELFTEST | f98e456e52bc1301e657a329792cd2c40298ac2e8b7c7fe578514fe4b14ebe80 |

## 8. 复现命令

```bash
python -m research_agent run 14 --selftest
python 014_search_execution/s014_search_execution.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
