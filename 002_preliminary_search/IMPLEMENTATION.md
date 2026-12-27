# 002 preliminary_search · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 002/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 3-5 组关键词初步检索，记录检索式与命中量 |
| 输入 | 宽泛方向 |
| 输出 | 检索式列表 + 各库命中量记录 |
| 产物路径 | outputs/002_search_log.md |
| 验收标准 | 每组关键词记录数据库、检索式、时间窗、命中量；命中量级可支撑判断冷热 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`002_preliminary_search/s002_preliminary_search.py`
- 是否需人工参与：`否`
- 独立自测：`python 002_preliminary_search/s002_preliminary_search.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:58:26+00:00 |
| 结束(UTC) | 2026-12-27T04:58:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 关键词、检索式、时间窗、命中量均来自输入材料；程序只做解析、规范化去重、多库合并与复算，不代为执行检索或判定冷热 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| keyword_group_count_within_spec | 是 | 关键词组数 4，要求 3-5 | 002_queries.json |
| every_group_has_database | 是 | 每组命中记录数 [2, 2, 2, 2] | 002_hits.csv |
| every_group_has_query | 是 | 每组均登记原始检索式与规范化检索式 | 002_queries.json |
| every_query_parseable | 是 | 4/4 条检索式可解析出词项 | 002_queries.json |
| canonical_queries_stable | 是 | 4/4 条规范式满足幂等 | 002_queries.json |
| every_group_has_valid_window | 是 | 各时间窗覆盖月数 [36, 36, 36, 36] | 002_verification.json |
| every_group_has_nonneg_hits | 是 | 命中记录 8 条，全部非负 | 002_hits.csv |
| all_databases_valid | 是 | 8/8 条数据库标识合法 | 002_verification.json |
| no_duplicate_group_ids | 是 | group_id 唯一性 4/4 | 002_queries.json |
| csv_row_count_matches | 是 | CSV 行数 8 应等于命中记录数 8 | 002_hits.csv |
| hit_totals_recomputable_from_csv | 是 | 从 CSV 复算合计 10，合并结果 10 | 002_hits.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 002_queries.json |
| markdown_contains_all_groups | 是 | Markdown 报告包含全部关键词组 id | 002_search_log.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 002_search_log.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 002_search_log.md |
| coverage_metrics_complete | 是 | 覆盖度组数 4，综合分 0.36529 | 002_metrics.json |
| hot_cold_recomputable | 是 | 冷热指标总命中量 10 与合并结果一致 | 002_metrics.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 002_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 121/121 通过 | 002_self_test.json |
| main_artifact_exists | 是 | 主产物 002_search_log.md 存在 | 002_preliminary_search/outputs/002_search_log.md |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 002_hit_totals.json | 1054 | 903afc9f40450adc0162bce3116cd0064eccb87594d81d68a8b33f9348b4aa12 |
| 002_hits.csv | 2076 | 48229f85e5cc745fe119c716f02184c2eabdc1f1e835471f0360bd4a18ccd2b7 |
| 002_hits.jsonl | 2906 | 9fbc4b91492a131f5d3ec3fdf4124d3bbaa6a0a86966cd98157315f45e825d32 |
| 002_metrics.json | 1715 | 72f34a8b03d4a5236d6ee7d8b49644fc7698b7785ee4f83f7e49f730e1348e0d |
| 002_queries.csv | 1661 | c4f822680eade822dd830688bfad611ce3c43f6f2784ef11f0b6894cb90e36cb |
| 002_queries.json | 6645 | 11be5e388c411132586bdd19315d40a4008b8ba4051f4daa95e6ca15c1421527 |
| 002_search_log.md | 10897 | 75136ab6417ba6c7a4c6881ec45fb4b8daaa5ef77ef547e7ce9dec5250f7de3a |
| 002_self_test.json | 27897 | 257ab5f5c56ea2fd9701f1a9491a17fe2feda4d1462669ef918d7a6033ae0860 |
| 002_verification.json | 3706 | 7987748a6fe9cbf6e036965cdb2d6feabad7aad3f43c005aaad78b020460df11 |
| _manifest.json | 1923 | 2659a11ff1dec80078786a87ba443a350846e0f2fbefe890e2fd53d064af06b6 |
| _result.json | 5552 | 4e363a9ed061bc610f8eea59f1087d2b1ee2bdc7e51cd428019f64e216dbc508 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| coverage_overall_score | 0.36529 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "002_input", "origin": "RESEARCHER_INPUT", "path": "inputs/002_input.json", "rows": 1, "sha256": "dd2c004ad4f131ecefaf8fde35d0dfc3ada485b01f4c336530a5253b748d9969"}] |
| dedupe_removed | 0 |
| distinct_databases | 2 |
| grand_total_hits | 10 |
| hit_record_count | 8 |
| hot_cold_p75 | 2.5 |
| keyword_group_count | 4 |
| mode | real |
| schema_error_count | 0 |
| self_test_passed | 121 |
| self_test_total | 121 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 002_input | inputs/002_input.json | RESEARCHER_INPUT | dd2c004ad4f131ecefaf8fde35d0dfc3ada485b01f4c336530a5253b748d9969 |

## 8. 复现命令

```bash
python -m research_agent run 2 --selftest
python 002_preliminary_search/s002_preliminary_search.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
