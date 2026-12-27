# 013 search_strategy · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 013/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 设计数据库、布尔检索式、时间窗口、语言、纳入/排除标准 |
| 输入 | 006 研究问题 |
| 输出 | 可复现检索协议 |
| 产物路径 | outputs/013_protocol.md |
| 验收标准 | 检索式逐库可复现；纳入/排除标准先于检索冻结；协议可写入综述方法章节 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`013_search_strategy/s013_search_strategy.py`
- 是否需人工参与：`否`
- 独立自测：`python 013_search_strategy/s013_search_strategy.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:58:36+00:00 |
| 结束(UTC) | 2026-12-27T04:58:36+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 检索式由概念词表与限定条件编译；本步仅构造协议，不执行检索、不产出任何检索命中数值 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| md_contains_research_question | 是 | 主协议回写研究问题 | 013_protocol.md |
| every_database_complete_query | 是 | 逐库完整检索式 3/3 | 013_queries.json |
| queries_csv_row_count_matches | 是 | 检索式 CSV 行数 3 应等于库数 3 | 013_queries.csv |
| canonical_query_parseable | 是 | 主检索式可解析出词项 16 个 | 013_protocol.json |
| canonical_query_idempotent | 是 | 规范主检索式满足幂等 | 013_protocol.json |
| ast_roundtrip_integrity | 是 | 检索式 AST 字典往返一致 | 013_protocol.json |
| no_blocking_schema_errors | 是 | 阻塞级 schema 错误 0 条 | 013_verification.json |
| criteria_frozen_before_search | 是 | 纳排标准先于检索冻结（标记+时间戳+报告章节） | 013_protocol.md |
| no_criteria_conflicts | 是 | 纳排精确冲突 0 组 | 013_verification.json |
| prisma_conservation_verified | 是 | PRISMA 守恒校验，error 0 条 | 013_verification.json |
| prisma_csv_row_count_matches | 是 | PRISMA CSV 行数 7 应等于 7 | 013_prisma.csv |
| databases_all_normalized | 是 | 未知数据库标识 0 个 | 013_verification.json |
| time_window_valid | 是 | 时间窗解析成功、跨度为正、无越界 | 013_verification.json |
| fingerprint_recomputable | 是 | 策略内容 SHA-256 指纹可复算且长度 64 | 013_verification.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 013_protocol.json |
| markdown_contains_all_databases | 是 | Markdown 报告包含全部规范数据库名 | 013_protocol.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 013_protocol.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 013_protocol.md |
| module_self_test_all_passed | 是 | 内嵌自测 96/96 通过 | 013_self_test.json |
| query_dedupe_equivalence_recorded | 是 | 去重输入 3 条，唯一 1 条，移除 2 条 | 013_verification.json |
| main_artifact_exists | 是 | 主产物 013_protocol.md 存在 | 013_search_strategy/outputs/013_protocol.md |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 013_criteria.csv | 2686 | 863d108713d5354536e8c0f4ce8f6309dc980d576bc53b6ad6e45886923caa8e |
| 013_databases.csv | 162 | bbbf48f1f10b9fcdbe10989efe41cc2cc808cc66c2db2ae61b1213d7ba75faf7 |
| 013_prisma.csv | 299 | 96cd427c7a0b92e87d26a511abb1ca92f8355451282ba7e43bb346396a46366e |
| 013_protocol.json | 17103 | c311b3869aa58d56d78efc1c7077e0443a78fbf78b358ebb5264c0c411a00f91 |
| 013_protocol.md | 11671 | 84bd1121398e30b5d683ddecb24f89df84bf783d716aeb485b58535f11dc43c5 |
| 013_queries.csv | 3632 | 21f9bdfcecd2f277c92ac822ac6acad3421ba6d2fe5c836d71cd529015ea29ad |
| 013_queries.json | 3917 | a9ffeb73ced92539285f1762afd4e3e5a1da9645ca501bbc23e22c80872322c4 |
| 013_self_test.json | 21640 | e8ff71b1147032d2aabd68266fab62d31b8900ff6c6a73027d5e3a4eb64037a9 |
| 013_verification.json | 4592 | cbb6cf977b198c133e3102848360c32a075a18b739146c112dd6eabe6bfee6b0 |
| _manifest.json | 1923 | d02067457d4c4c5653576beeb8c024f607eb9aecef25845d6242108694383a97 |
| _result.json | 5938 | 839fd556ea4157b2241689c682995c899194a63f2baab38c18274e83bc6e8fc0 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| concept_count | 2 |
| criteria_conflict_blocking | False |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "013_input", "origin": "RESEARCHER_INPUT", "path": "inputs/013_input.json", "rows": 1, "sha256": "1bfe1e6e80db9bf72d6c4167724b5432eb5745067dc5f720b23a8be445dfd8c1"}] |
| database_count | 3 |
| distinct_databases | 3 |
| exclusion_count | 5 |
| inclusion_count | 5 |
| mode | real |
| prisma_conservation_ok | True |
| schema_error_count | 0 |
| self_test_passed | 96 |
| self_test_total | 96 |
| strategy_fingerprint | 3c052acb899cea566b05260488cf38aa7246e59abdb4d4d434b71340654a0022 |
| strategy_version | 1.0.0 |
| synonym_count | 16 |
| time_window_span_months | 36 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 013_input | inputs/013_input.json | RESEARCHER_INPUT | 1bfe1e6e80db9bf72d6c4167724b5432eb5745067dc5f720b23a8be445dfd8c1 |

## 8. 复现命令

```bash
python -m research_agent run 13 --selftest
python 013_search_strategy/s013_search_strategy.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
