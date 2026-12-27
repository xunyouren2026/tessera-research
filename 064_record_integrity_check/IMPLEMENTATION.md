# 064 record_integrity_check · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 064/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 检查每条结果是否有输入/输出/环境/时间 |
| 输入 | 057/058 |
| 输出 | 完整性检查报告 |
| 产物路径 | outputs/064_integrity_report.json |
| 验收标准 | 100% 结果记录四要素齐全；缺一项即标记不可复现 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`064_record_integrity_check/s064_record_integrity_check.py`
- 是否需人工参与：`否`
- 独立自测：`python 064_record_integrity_check/s064_record_integrity_check.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 逐条复核完成：8/19 条可复现，哈希链适用=True，缺一项即标记不可复现，未修改任何原始记录 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_report_is_structured_json | 是 | 主产物含四要素定义/字段映射/链规范/总览/逐条明细/修复建议 | 064_integrity_report.json |
| four_elements_defined_in_writing | 是 | 四要素标准名、含义、实际字段名、判定规则均成文 | 064_integrity_report.json |
| field_map_covers_all_four_elements | 是 | field_map 覆盖 ['env_ref', 'input_ref', 'output_ref', 'run_param'] | 064_integrity_report.json |
| every_record_checked_once | 是 | 总记录 19 条，逐条明细 19 条，覆盖数 19 | 064_integrity_report.json |
| every_record_has_four_element_flags | 是 | 全部记录逐条记录四要素存在/解析/齐备标志 | 064_integrity_report.json |
| missing_any_marks_irreproducible_strict | 是 | 逐条复算：缺任一要素或链断即为 irreproducible，不因其他要素放行 | 064_integrity_report.json |
| conservation_total_equals_repro_plus_irrepro | 是 | 报告 19=8+11；逐条重数 8+11 | 064_integrity_report.json |
| completeness_rate_recomputable | 是 | 完整率 0.421053 复算自 8/19 | 064_integrity_report.json |
| missing_distribution_matches_records | 是 | 缺失项分布复算一致：{'input_ref': 4, 'output_ref': 3, 'run_param': 4, 'env_ref': 4} | 064_integrity_report.json |
| hash_chain_applicability_and_recompute | 是 | 链适用=True（复算=True），断链 2 条且均有重算/前驱依据，链自洽条声明哈希等于重算哈希 | 064_integrity_report.json |
| chain_broken_records_flagged_irreproducible | 是 | 2 条断链记录均标 irreproducible 并列入明细 | 064_integrity_report.json |
| dangling_references_flagged | 是 | 2 条悬空引用均标缺失且不可复现 | 064_integrity_report.json |
| repair_suggestions_aggregated_without_mutation | 是 | 修复建议覆盖 17 个问题实例，按类型聚合并声明不改原始记录 | 064_repair_suggestions.json |
| report_sha256_recomputable | 是 | 读回主产物字典重算 SHA-256 与校验和文件一致 | 064_report_checksum.json |
| multiformat_records_consistent | 是 | CSV 19 行 / JSONL 19 行 与 JSON 逐条明细 ID 序列一致 | 064_integrity_records.csv |
| markdown_report_complete | 是 | Markdown 报告含四要素定义、守恒说明与全部逐条记录 ID | 064_integrity_report.md |
| module_self_test_all_passed | 是 | 内嵌自测 138/138 通过 | 064_self_test.json |
| report_declares_criterion_and_origin | 是 | 报告回写验收标准并声明数据来源 064_input(SYNTHETIC_SELFTEST) | 064_integrity_report.json |
| main_artifact_exists | 是 | 主产物 064_integrity_report.json 存在 | 064_record_integrity_check/outputs/064_integrity_report.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 064_integrity_records.csv | 1334 | 18c096ec73db473b7e226719d5df1456afb33a20c4552628930796bd529f5588 |
| 064_integrity_records.jsonl | 21172 | a84ec3da8897dd0b85e28a07b4084862e0af4c032530bc8dab0f23d24589877d |
| 064_integrity_report.json | 37014 | 8c435bfe137caf6301ede3cde0219b6ab379ac1cdec5607c134bbb3aa956fe52 |
| 064_integrity_report.md | 8454 | 26b821613a94adea8f0b37b20afbc799742bcd106d9c6d9dcbc11e1c640cf289 |
| 064_repair_suggestions.json | 2117 | aeeedc2936b6646b036314c0096a5c4bd39f6c2ef18d1a74e56d1f172480ed63 |
| 064_report_checksum.json | 476 | a657ee35d19f5d5b75a34ae38b7dabaa924284f3dc2d677961085e6ae51220fd |
| 064_self_test.json | 49902 | f9f2f5bc539ebf713eee69a667497f9b7158bf42e04bf00aec2e72ce9577611b |
| 064_verification.json | 1025 | d20393ec6cbe5aabfcd1dff91bd7110a7f7eeba23c917ee335b68b403bf9caa9 |
| _manifest.json | 1777 | 78a912a8c463a090099c1e7e428c2be690ceb9f6b7c6a1e39003ee6ef31a801e |
| _result.json | 6177 | 23c52f29ff77f058588eeb55ddeed55d84eaedf73fa1a59f43b67569e283530c |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| chain_applicable | True |
| chain_broken_count | 2 |
| completeness_rate | 0.421053 |
| data_origin | 064_input(SYNTHETIC_SELFTEST) |
| data_origins | [{"name": "064_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/064_input.json", "rows": 1, "sha256": "eb7dd2a111beb8ed259741162ffebf52930552bf78e17aae47ad0ee1a718a5e7"}] |
| irreproducible_count | 11 |
| mode | selftest |
| reproducible_count | 8 |
| self_test_passed | 138 |
| self_test_total | 138 |
| strict_mode | True |
| total_records | 19 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 064_input | selftest_inputs/064_input.json | SYNTHETIC_SELFTEST | eb7dd2a111beb8ed259741162ffebf52930552bf78e17aae47ad0ee1a718a5e7 |

## 8. 复现命令

```bash
python -m research_agent run 64 --selftest
python 064_record_integrity_check/s064_record_integrity_check.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
