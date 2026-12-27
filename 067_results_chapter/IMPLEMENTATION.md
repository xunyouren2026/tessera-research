# 067 results_chapter · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 067/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 写结果章节：只陈述数字与事实 |
| 输入 | 057-066 |
| 输出 | 结果章节稿 |
| 产物路径 | outputs/067_results_chapter.md |
| 验收标准 | 结果与讨论分离；每个数字可回溯到具体文件；阴性结果同样呈现 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`067_results_chapter/s067_results_chapter.py`
- 是否需人工参与：`否`
- 独立自测：`python 067_results_chapter/s067_results_chapter.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 章节正文、结果文件登记、阴性清单、假设编号与术语表均来自输入；程序只做结构校验、数字溯源复算与集合比对，不代写研究结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| results_discussion_separation | 是 | 结果段讨论/推测性表述命中 0 处 | 067_scan_report.json |
| both_section_kinds_present | 是 | 结果段 3 个、讨论段 1 个 | 067_chapter.json |
| every_number_has_source_key | 是 | 无来源引用键的裸数字 0 处 | 067_scan_report.json |
| every_source_key_resolves | 是 | 悬空来源引用键 0 条 | 067_number_provenance.json |
| every_number_recomputes_from_file | 是 | 复算匹配 12/12，不符 0 条 | 067_number_provenance.json |
| provenance_csv_row_count_matches | 是 | CSV 行数应等于数值陈述数 12 | 067_number_provenance.csv |
| all_negative_results_present | 是 | 登记 3 条，遗漏 0 条：[] | 067_negative_findings.json |
| no_positive_only_bias | 是 | 阴性正文标记 4 处，登记 3 条 | 067_negative_findings.json |
| negative_findings_json_complete | 是 | 阴性清单文件逐条留痕 3 条 | 067_negative_findings.json |
| table_numbers_match_narrative | 是 | 表格未在正文覆盖的数字 {} | 067_scan_report.json |
| hypothesis_ids_all_mapped | 是 | 假设遗漏 []、悬空 [] | 067_scan_report.json |
| section_numbering_continuous | 是 | 编号 ['3.1', '3.2', '3.3', '4']，断点 0 处 | 067_scan_report.json |
| terminology_consistent | 是 | 术语违规 0 处 | 067_scan_report.json |
| version_fingerprint_recorded | 是 | 主产物声明输入指纹 cf117f398a70… 与版本标签 | 067_results_chapter.md |
| markdown_contains_all_sections | 是 | 主产物含全部 4 个小节编号与标题 | 067_results_chapter.md |
| scan_report_aggregates_all_dimensions | 是 | 扫描报告覆盖 8 个维度及 8 个聚合字段 | 067_scan_report.json |
| module_self_test_all_passed | 是 | 内嵌自测 94/94 通过 | 067_self_test.json |
| structured_chapter_json_roundtrip | 是 | 章节结构 JSON 往返一致 | 067_chapter.json |
| fingerprint_file_integrity | 是 | 主产物指纹 一致，结构化产物 6 个一致 | 067_version_fingerprint.json |
| main_artifact_exists | 是 | 主产物 067_results_chapter.md 存在 | 067_results_chapter/outputs/067_results_chapter.md |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_058'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 067_chapter.json | 8046 | 4e331565e3710bab992c31b197588ea1f3fb0e5c3edc52a17fffe34583a0fbbc |
| 067_negative_findings.json | 1110 | b1cd8bca3b27e9b4a48312d4167f6398340c41c0e25ff9f8b47d97d8602e4398 |
| 067_number_provenance.csv | 1799 | 74da4901faeebb4f92b1fc9d39c540f68bb012316f62b829edce0402e949d242 |
| 067_number_provenance.json | 5503 | 6aae25be9288a0d7b01047afe0f9c453d7a5128e8c359eda902221071f95b922 |
| 067_results_chapter.md | 7405 | 6b487d1147dabbcd38d4bfe7311cb815e5b5960dbced9892110482533a4fee1d |
| 067_scan_report.json | 5802 | c9039466dc10019be9a8b1c2caaa577da6ba97fd60019d64f1602e1f6d22423d |
| 067_self_test.json | 11834 | 0590c07496a26c7a523113d3cd65bb09bad8c8db78c453bab6e1d3ce7f5e8ee7 |
| 067_verification.json | 6257 | d280cdedcb115fa7264ec3a2ab90a9a8d7a84dd1b8f385984079e1a4ef0f4d06 |
| 067_version_fingerprint.json | 1241 | eeef370d770b19da3a14bd8babe4682083217fa43c405b768353b1065d6aa4c8 |
| _manifest.json | 1976 | f300339b329faf5610d4fcbf6c4c45d0a3832dd204cd40e967bdb7604a7ea332 |
| _result.json | 6649 | e3654c02b5c4057e1889bc4c540f94f4a405da91f2e85e31a854089d2acb6daf |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bare_number_count | 0 |
| dangling_key_count | 0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "067_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/067_input.json", "rows": 1, "sha256": "c68f22205f381359310f0da00bd834c18182489ec604ec916b3e9590706838af"}, {"name": "067_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/067_input.json", "rows": 1, "sha256": "c68f22205f381359310f0da00bd834c18182489ec604ec916b3e9590706838af"}, {"name": "upstream_058", "o |
| discussion_section_count | 1 |
| input_fingerprint | cf117f398a70a75e916bbba709db993d0f20a824acd7bfc1d0cdb63a7f340092 |
| issue_total | 0 |
| matched_count | 12 |
| mismatch_count | 0 |
| mode | selftest |
| negative_missing | 0 |
| negative_registered | 3 |
| number_statement_count | 12 |
| result_section_count | 3 |
| section_count | 4 |
| self_test_passed | 94 |
| self_test_total | 94 |
| uncited_table_number_count | 0 |
| upstream_058_available | True |
| upstream_058_file_count | 1 |
| version_tag | RC-067-SELFTEST-v1 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 067_input | selftest_inputs/067_input.json | SYNTHETIC_SELFTEST | c68f22205f381359310f0da00bd834c18182489ec604ec916b3e9590706838af |
| 067_input | selftest_inputs/067_input.json | SYNTHETIC_SELFTEST | c68f22205f381359310f0da00bd834c18182489ec604ec916b3e9590706838af |
| upstream_058 | 058_improved_full_run/outputs/058_improved_results.json | UPSTREAM_STEP_058 | a5275ad89af728fc9da5bbbc2866a50c4f947097e5814eb38a19626009317618 |

## 8. 复现命令

```bash
python -m research_agent run 67 --selftest
python 067_results_chapter/s067_results_chapter.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
