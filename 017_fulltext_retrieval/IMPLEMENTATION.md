# 017 fulltext_retrieval · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 017/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 获取全文，记录无法获取篇目及原因 |
| 输入 | 016 纳入列表 |
| 输出 | 全文库 + 未获取清单 |
| 产物路径 | outputs/017_fulltexts/ |
| 验收标准 | 未获取每篇记录原因（付费/无电子版/语言）；获取率透明报告 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`017_fulltext_retrieval/s017_fulltext_retrieval.py`
- 是否需人工参与：`是`
- 独立自测：`python 017_fulltext_retrieval/s017_fulltext_retrieval.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:00:53+00:00 |
| 结束(UTC) | 2026-12-27T05:00:53+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 全文正文、获取状态与缺失原因均来自输入材料；程序只做写出、字节级登记、状态机与守恒校验，不代写研究内容或替人判定不可获取 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| artifact_dir_has_min_files | 是 | 目录内真实全文文件 2 个，要求 >= 2 | 017_fulltexts/_index.json |
| index_lists_every_disk_file | 是 | 清单文件 2 / 磁盘文件 2 | 017_fulltexts/_index.json |
| index_sha256_matches_disk | 是 | 清单每项 SHA-256 与磁盘字节重算一致 | 017_fulltexts/_index.json |
| index_size_matches_disk | 是 | 清单每项字节大小与磁盘 st_size 一致 | 017_fulltexts/_index.json |
| index_all_entries_verified | 是 | 清单内每个文件 verified 均为真 | 017_fulltexts/_index.json |
| index_digest_of_digests_consistent | 是 | digest_of_digests 与清单单项哈希聚合重算一致 | 017_fulltexts/_index.json |
| manifest_record_count_conserved | 是 | 台账记录 12 / 输入 12 | 017_fulltext_manifest.json |
| csv_row_count_matches_records | 是 | CSV 行 12 / 记录 12 | 017_fulltext_records.csv |
| jsonl_row_count_matches_records | 是 | JSONL 行 12 / 记录 12 | 017_fulltext_records.jsonl |
| acquired_records_have_verified_file | 是 | 2/2 已获取篇目具备校验通过的全文文件 | 017_fulltexts/_index.json |
| missing_reason_required_for_non_acquired | 是 | 10/10 非已获取篇目登记了合法原因 | 017_fulltext_records.csv |
| status_enum_all_valid | 是 | 全部篇目状态属于四态枚举 | 017_fulltext_manifest.json |
| no_unjustified_unobtainable_to_acquired | 是 | 状态机禁止无依据跳转，且不可获取篇目未附全文 | 017_verification.json |
| status_paths_all_legal | 是 | 全部篇目状态路径通过合法性复算 | 017_fulltext_manifest.json |
| duplicate_detection_consistent | 是 | 产物重复组 0 / 重算 0 | 017_fulltext_manifest.json |
| manifest_conservation_holds | 是 | 记录数、引用文件、磁盘文件、校验通过数守恒 | 017_verification.json |
| acquisition_rate_matches_recompute | 是 | 产物获取率与逐篇重算一致 | 017_verification.json |
| coverage_matches_recompute | 是 | 产物应获取覆盖率与逐篇重算一致 | 017_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 93/93 通过 | 017_self_test.json |
| report_contains_all_record_ids | 是 | Markdown 报告包含全部篇目编号 | 017_fulltext_report.md |
| report_restates_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 017_fulltext_report.md |
| structured_json_roundtrip | 是 | 逐篇记录 to_dict/from_dict 往返一致 | 017_fulltext_manifest.json |
| no_blocking_schema_errors | 是 | 阻塞级问题 0 条 | 017_verification.json |
| main_artifact_exists | 是 | 主产物 017_fulltexts 存在 | 017_fulltext_retrieval/outputs/017_fulltexts |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 3 |  |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 017_fulltext_manifest.json | 109236 | 981b1c5c809572eb56bc1d57d35d4b8a3e4e3554cef588497ee3eaa94d8db71e |
| 017_fulltext_records.csv | 6527 | c9ca95b2410bab12f9bd83918b3974dfd606042acf0f23e82c40e0fda60f4588 |
| 017_fulltext_records.jsonl | 12444 | 58f2ec587bf726c1185ec2540d3b000ef5136b6706675aa4d7201b4628aa7b6a |
| 017_fulltext_report.md | 5856 | 7fd4d7f84380f39bafc82962e24625e73026421e9159a621357ae4174577cb61 |
| 017_fulltexts/_index.json | 903 | 2eb65fbf857b6f02772bf9bad3a960b114f6f73c120b03c081a383bc5c5e2b04 |
| 017_fulltexts/P03.md | 34201 | ede3bb3a464c2c784f16da0dca13233c38afb680e6fce3c89beabe5e5bf2fdb5 |
| 017_fulltexts/P06.md | 55852 | 7226ca89c48b04f8c9803dbf00fd2fc2929e23649ee734c32aa1d57f69b17a2c |
| 017_self_test.json | 15987 | f2efcd0bf1bfe9b916b394eefc6317ce10bef49bc70ad4aae6b84357b8faa075 |
| 017_verification.json | 1445 | fea88b6e6947b49c87517919381bc21aa6222fa19e0143bffacdbfb560f227ed |
| _manifest.json | 1980 | 783ea6f68e24a0cef8058c77aa5a255f95eec7f2e87a16d466cba0200e1033cc |
| _result.json | 6817 | 11c1d72f86a45646bd2e4a0a30865302fa12df8fac08002f63c63d1cdd1192f4 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| acquired_count | 2 |
| acquisition_rate | 0.166667 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "017_input", "origin": "RESEARCHER_INPUT", "path": "inputs/017_input.json", "rows": 1, "sha256": "9092f11e4710bdd0cccaad74313b287632adafb5a53be46e5e018ee9311fa6f1"}] |
| duplicate_group_count | 0 |
| eligible_coverage | 0.166667 |
| index_file_count | 2 |
| manifest_conserved | True |
| mode | real |
| record_count | 12 |
| schema_issue_count | 0 |
| self_test_passed | 93 |
| self_test_total | 93 |
| verified_file_count | 2 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 017_input | inputs/017_input.json | RESEARCHER_INPUT | 9092f11e4710bdd0cccaad74313b287632adafb5a53be46e5e018ee9311fa6f1 |

## 8. 复现命令

```bash
python -m research_agent run 17 --selftest
python 017_fulltext_retrieval/s017_fulltext_retrieval.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
