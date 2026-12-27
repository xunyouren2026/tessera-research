# 001 topic_scoping · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 001/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 与导师/自己梳理 2-3 个宽泛方向，各附一句为什么现在值得做 |
| 输入 | 个人兴趣、导师方向、领域动态 |
| 输出 | 2-3 个宽泛方向及动机说明 |
| 产物路径 | outputs/001_directions.md |
| 验收标准 | 每个方向有可查证的近期文献或事件支撑；导师口头/书面确认进入预检索 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`001_topic_scoping/s001_topic_scoping.py`
- 是否需人工参与：`是`
- 独立自测：`python 001_topic_scoping/s001_topic_scoping.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:51:52+00:00 |
| 结束(UTC) | 2026-12-27T05:51:52+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 方向、动机、证据、导师确认均来自输入材料；程序只做结构化、核验与验收，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| direction_count_in_2_3 | 是 | 实际方向数 3 | 001_directions.json |
| every_direction_has_motivation | 是 | 每个方向均有说明为什么现在值得做的动机文字 | 001_directions.json |
| every_direction_has_evidence | 是 | 证据数 [2, 2, 2] | 001_evidence.csv |
| every_evidence_has_machine_readable_identifier | 是 | 6/6 条证据具备可机读标识 | 001_evidence.csv |
| every_evidence_within_recent_window | 是 | 6/6 条证据在 24 个月窗口内（参考日 2026-11-15） | 001_evidence.csv |
| all_identifiers_format_valid | 是 | 全部标识符通过本地格式规则（不等于元数据已核实） | 001_verification.json |
| no_false_metadata_verification_claim | 是 | metadata_verified 仅在 Crossref 真实返回时置真 | 001_verification.json |
| supervisor_confirmation_complete | 是 | 导师确认校验问题 0 条 | 001_directions.json |
| confirmation_covers_all_directions | 是 | 覆盖 ['D1', 'D2', 'D3'] / 需要 ['D1', 'D2', 'D3'] | 001_directions.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 001_verification.json |
| no_duplicate_or_conflicting_evidence | 是 | 冲突 0 组，判重移除 0 条 | 001_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 79/79 通过 | 001_self_test.json |
| structured_json_roundtrip | 是 | 方向记录 JSON 往返一致 | 001_directions.json |
| report_contains_all_directions | 是 | Markdown 报告包含全部方向标题与 id | 001_directions.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 001_directions.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 001_directions.md |
| evidence_csv_row_count_matches | 是 | CSV 行数应等于证据数 6 | 001_evidence.csv |
| main_artifact_exists | 是 | 主产物 001_directions.md 存在 | 001_topic_scoping/outputs/001_directions.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 001_directions.json | 12036 | 5711f661445a3e2ba6fac9194ac8c63e3592c81b01f8e72c2f033ccbddb0c579 |
| 001_directions.md | 9474 | d441fee3dedcd6ef03e5f59d2a0b0dd205c89a260f10faddf1861f6f0e3e594c |
| 001_evidence.csv | 3092 | e1cfe01d0237117259c6e55ab13fbf36d2629597464561c99f6b328ca5082bd7 |
| 001_scores.json | 1365 | 74255ac552da8a2babc83519cc5a584904f4700c9b8cd65f1fec1d952de68716 |
| 001_self_test.json | 13400 | b13ed8ea8ac244d2c412c0641cedcbe45ad9cc2117b68c19c8b92d41a17922b1 |
| 001_verification.json | 455 | 9e4ea7a21d0f95dd9c9849be719e42f44002b924846c39a46840abe8fc841505 |
| _manifest.json | 1316 | 3605b2b226a0d56c4bb5f7fc56b39eb8b69c874e0f28478d7faa0ab25aa313a7 |
| _result.json | 5479 | 8b813d7b40ef46f19f16382ea593566e0f295a7ccf9fd30def5a9332cc220cd4 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| coverage_mean | 0.736521 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "001_directions", "origin": "RESEARCHER_INPUT", "path": "inputs/001_directions.json", "rows": 1, "sha256": "738102c149b8e3c43ca6997a4ca3fedea5be8893d21c55ae5dc0a37bec28b27e"}, {"name": "001_supervisor_confirmation", "origin": "RESEARCHER_INPUT", "path": "inputs/001_supervisor_confirmation.json", "rows": 1, "sha256": "8a57c0556479aa30313c9d5f54d49728a9ccd39bdd3029528ff9eeafbf41a56e"}] |
| direction_count | 3 |
| duplicates_removed | 0 |
| evidence_count | 6 |
| mode | real |
| online_verifications | 0 |
| schema_warnings | 0 |
| self_test_passed | 79 |
| self_test_total | 79 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 001_directions | inputs/001_directions.json | RESEARCHER_INPUT | 738102c149b8e3c43ca6997a4ca3fedea5be8893d21c55ae5dc0a37bec28b27e |
| 001_supervisor_confirmation | inputs/001_supervisor_confirmation.json | RESEARCHER_INPUT | 8a57c0556479aa30313c9d5f54d49728a9ccd39bdd3029528ff9eeafbf41a56e |

## 8. 复现命令

```bash
python -m research_agent run 1 --selftest
python 001_topic_scoping/s001_topic_scoping.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
