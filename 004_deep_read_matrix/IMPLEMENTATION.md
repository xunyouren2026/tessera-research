# 004 deep_read_matrix · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 004/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 精读 10-15 篇，提取问题-方法-结论-局限四列矩阵 |
| 输入 | 003 的相关文献 |
| 输出 | 文献矩阵（每篇一行四列） |
| 产物路径 | outputs/004_read_matrix.csv |
| 验收标准 | 矩阵行数 >= 10；每行四列非空；局限列来自原文而非推测 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`004_deep_read_matrix/s004_deep_read_matrix.py`
- 是否需人工参与：`是`
- 独立自测：`python 004_deep_read_matrix/s004_deep_read_matrix.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:46:59+00:00 |
| 结束(UTC) | 2026-12-27T05:46:59+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 四列内容、页码、引句与原文摘录均来自输入材料；程序只做规范化、可追溯性校验、一致性检查与显式缺失标记，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| matrix_row_count_ge_min | 是 | 主矩阵 CSV 行数 12，要求 [10,15] | 004_read_matrix.csv |
| four_columns_all_nonempty | 是 | 四列均非空且非占位标记的行 12/12 | 004_read_matrix.csv |
| limitation_source_bound_for_all | 是 | 局限来源绑定通过 12/12 行 | 004_read_matrix.csv |
| quote_traceable_to_excerpt | 是 | 引句可逐字定位且五组件齐全 12/12 行 | 004_traceability.json |
| page_format_valid | 是 | 页码解析失败 0 行 | 004_read_matrix.csv |
| literature_ids_normalized_and_unique | 是 | 规范化标识 12/12 唯一 | 004_read_matrix.csv |
| no_error_consistency_flags | 是 | error 级一致性标记 0 条 | 004_consistency.json |
| csv_row_count_matches_stats | 是 | CSV 行数 12，统计记录 12 | 004_stats.json |
| excluded_rows_explicitly_documented | 是 | 总论文 14 = 合格 12 + 排除 2；全部排除记录带原因与显式标记 | 004_missing.json |
| limitation_quote_overlap_nonnegative | 是 | 局限与原文引句的词元重合度均达到参考下限 | 004_traceability.json |
| trace_score_bounded_and_mean_recomputable | 是 | 绑定分均值复算 1.0，产物 1.0 | 004_stats.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容逐字段一致 | 004_read_matrix.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 004_verification.json |
| markdown_contains_all_rows_and_criterion | 是 | Markdown 报告含全部编号、数据来源与原始验收标准 | 004_read_matrix.md |
| module_self_test_all_passed | 是 | 内嵌自测 77/77 通过 | 004_self_test.json |
| main_artifact_exists | 是 | 主产物 004_read_matrix.csv 存在 | 004_deep_read_matrix/outputs/004_read_matrix.csv |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 15 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 004_consistency.json | 402 | f62d3d9f2b011906dafac774ff8f2ce82aeb1981aa7085bce841e0b147a94b05 |
| 004_missing.json | 1296 | 76a48d61937562e36d04e2b9f9c260e1fdbe46185e66bed52478cde06fed1a18 |
| 004_read_matrix.csv | 5734 | 2a83a19201807738ae59b787127464f2e365e0bb49f3862aec60a170b8a8514a |
| 004_read_matrix.json | 43231 | 3c01a06f2d3c110e8bd9c01c116a8677396eb3ab1e4db7b187f1f2eefa40fb1b |
| 004_read_matrix.md | 8251 | 63ca23de9a2f046e8a482a3f7c67053b4f67c2b4b592596f22c48919b16c46dc |
| 004_self_test.json | 88352 | 2543e8e1a9de7e211edc86a462f6c2217272fec61a5909207e1c714eb4d2f3e0 |
| 004_stats.json | 552 | 7c3729bce9bca112ce14bfdea42f5feecbaed346e78b1af702a39f0271096a91 |
| 004_traceability.json | 9816 | d572f27d73fc84f498b981f1dd73de76acf93702e3ae71afe6eeaa9d039eb7eb |
| 004_verification.json | 610 | 80916124259feb1bb20e08adf85978a4ce26a9b4ac233b11814c1c2e4d01bfdf |
| _manifest.json | 1939 | 083635eabdb09e178a9abd665312bf4da268f782c9b6b7557e57fdaadde74a58 |
| _result.json | 5025 | 78982e3b542de5ee037debeb754fab0a3a325e3b2d9b753b3a30d4c1cc3868ea |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "004_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/004_input.json", "rows": 1, "sha256": "0552aec219bec7064c9ea2456d3ce21bb0054e52d39fa0a6ac6600cb16ebb542"}] |
| error_flag_count | 0 |
| excluded_count | 2 |
| four_column_complete_count | 12 |
| limitation_verified_count | 12 |
| mode | selftest |
| row_count | 12 |
| self_test_passed | 77 |
| self_test_total | 77 |
| total_papers | 14 |
| trace_score_mean | 1.0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 004_input | selftest_inputs/004_input.json | SYNTHETIC_SELFTEST | 0552aec219bec7064c9ea2456d3ce21bb0054e52d39fa0a6ac6600cb16ebb542 |

## 8. 复现命令

```bash
python -m research_agent run 4 --selftest
python 004_deep_read_matrix/s004_deep_read_matrix.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
