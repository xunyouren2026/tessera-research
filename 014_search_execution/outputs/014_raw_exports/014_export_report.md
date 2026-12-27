# 步骤 014 · search_execution 原始导出执行报告

> 本报告由程序依据本次真实执行结果渲染，不手写研究结论。

## 1. 规格与口径

| 字段 | 值 |
|---|---|
| 职责 | 执行检索，导出全部命中记录 |
| 验收标准 | 按协议逐库执行并记录执行日期与命中量；原始导出保留不修改 |
| 协议编号 | PROT-013-SELFTEST |
| 执行日期 | 2026-01-10 |
| 数据来源 | SYNTHETIC_SELFTEST |
| 合成声明 | SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE |
| 主产物目录 | 014_raw_exports/ |


- 命中量来自输入材料的声明值与原始导出解析值，程序只做守恒复算。
- 原始导出文本按输入原样落盘；SHA-256 清单按 UTF-8 字节复核。
- 标识符规范化只做格式级处理，不等于文献元数据已核实。
- 自检产物不是科研证据；真实模式需研究者录入原始导出。

## 2. 导出批次登记

| 批次 | 数据库 | 格式 | 执行日期 | 声明命中 | 解析记录 | 守恒 | 状态 | 重复导出 | 文件 |
|---|---|---|---|---|---|---|---|---|---|
| B01 | PubMed | csv | 2026-01-10 | 6 | 6 | 是 | verified | 否 | b01_pubmed.csv |
| B02 | IEEE Xplore | json | 2026-01-10 | 5 | 5 | 是 | verified | 否 | b02_ieee_xplore.json |
| B03 | ACM Digital Library | ris | 2026-01-10 | 4 | 4 | 是 | verified | 否 | b03_acm_dl.ris |
| B04 | CNKI | bibtex | 2026-01-10 | 4 | 4 | 是 | verified | 否 | b04_cnki.bib |
| B05 | Scopus | csv | 2026-01-10 | 3 | 3 | 是 | verified | 否 | b05_scopus.csv |
| B06 | Scopus | csv | 2026-01-10 | 3 | 3 | 是 | duplicate | 是 | b06_scopus.csv |
| MISSING-01 | Web of Science |  | 2026-01-10 | 0 | 0 | 是 | missing | 否 |  |


## 3. 检索式与执行日期记录

| 批次 | 原始检索式 | 规范化检索式 | 检索词数 |
|---|---|---|---|
| B01 | ("large language model" OR LLM) AND ("named entity recognition" OR NER) AND 2015-2024[PY] | ("large language model" OR LLM) AND ("named entity recognition" OR NER) AND 2015-2024[PY] | 6 |
| B02 | ("domain adaptation" AND "low resource") AND 2015-2024[PY] | ("domain adaptation" AND "low resource") AND 2015-2024[PY] | 4 |
| B03 | ("prompt tuning" AND Chinese) AND 2015-2024[PY] | ("prompt tuning" AND Chinese) AND 2015-2024[PY] | 4 |
| B04 | 大语言模型 AND 命名实体识别 AND 2015-2024 | 大语言模型 AND 命名实体识别 AND 2015-2024 | 4 |
| B05 | ("retrieval augmentation" OR RAG) AND 2018-2024[PY] | ("retrieval augmentation" OR RAG) AND 2018-2024[PY] | 4 |
| B06 | ("retrieval augmentation" OR RAG) AND 2018-2024[PY] | ("retrieval augmentation" OR RAG) AND 2018-2024[PY] | 4 |
| MISSING-01 |  |  | 0 |


## 4. 文件 SHA-256 清单

| 文件 | 字节 | SHA-256 | 解析记录 |
|---|---|---|---|
| 014_raw_exports/b01_pubmed.csv | 594 | 8b0fdebedcb0ea1af88a44132319ef9497e28954c82ad823c3d531814dced43d | 6 |
| 014_raw_exports/b02_ieee_xplore.json | 776 | e4ff21efccec7f2fae4128cd24690e654b5877722a3d01568449ffcbb64c3a73 | 5 |
| 014_raw_exports/b03_acm_dl.ris | 586 | 9f61d8bdd5a8b77f30a2e44498526a936f9b271014a8307a9e1e6294a303ab9f | 4 |
| 014_raw_exports/b04_cnki.bib | 702 | ce894f22136e7cc1946e1f8b14f4a72da1832817debbc5ea1c05b73953889fec | 4 |
| 014_raw_exports/b05_scopus.csv | 316 | 5dce1973f2154b7cc36b34588a00710fd96562f77ed7e363c13088542732e023 | 3 |
| 014_raw_exports/b06_scopus.csv | 316 | 5dce1973f2154b7cc36b34588a00710fd96562f77ed7e363c13088542732e023 | 3 |


清单复核：共 6 个文件，全部通过；原始导出保留不修改：否。

## 5. 守恒 / 重复 / 缺失 / 跨库

- 批内守恒：全部守恒；原始解析总数 25，去重复导出后有效总数 22。
- 重复导出组：1 组。
- 缺失批次库：Web of Science。
- 跨库标识簇：2 簇。

| 跨库标识 | 出现库数 | 记录数 |
|---|---|---|
| doi:10.1000/syn.alpha | 2 | 2 |
| doi:10.1000/syn.beta | 3 | 3 |


## 6. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据 |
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


## 7. 方法学参数

| 参数 | 值 |
|---|---|
| duplicate_policy | flag_and_keep |
| max_records_per_batch | 100000 |
| min_declared_hits | 0 |
| min_export_files | 2 |
| require_synthetic_notice | True |


复现命令：`python -m research_agent run 14 --selftest`
