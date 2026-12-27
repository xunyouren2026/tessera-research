# 034 pilot_experiment · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 034/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 小样本跑通完整链路 |
| 输入 | 033 + 029 数据 |
| 输出 | pilot 运行记录 + 产物 |
| 产物路径 | outputs/034_pilot_logs/ |
| 验收标准 | 端到端跑通；每步有日志；失败有记录（不静默） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`034_pilot_experiment/s034_pilot_experiment.py`
- 是否需人工参与：`否`
- 独立自测：`python 034_pilot_experiment/s034_pilot_experiment.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:29+00:00 |
| 结束(UTC) | 2026-12-27T04:37:29+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 六阶段真实执行并逐阶段留日志；异常显式捕获登记、不静默跳过；确定性时钟保证可复现，wall_ms 为真实测量值 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| artifact_dir_exists | 是 | 目录型产物 034_pilot_logs 存在 | 034_pilot_logs/_index.json |
| artifact_dir_has_min_files_and_index | 是 | 目录内真实文件 9 个并含 _index.json | 034_pilot_logs/_index.json |
| index_sha256_matches_every_file | 是 | _index.json 列出 8 个文件且 SHA-256 逐一复算一致 | 034_pilot_logs/_index.json |
| run_log_line_count_matches_stages | 是 | JSONL 行数 6 应等于日志条数 6 | 034_pilot_logs/034_run_log.jsonl |
| every_stage_has_exactly_one_log | 是 | 每个阶段恰有一条日志且无重复阶段 | 034_pilot_logs/034_run_log.jsonl |
| log_conservation_balanced | 是 | 守恒：执行 6 = 成功 5 + 失败 1 | 034_pilot_logs/034_run_summary.json |
| hash_chain_intact | 是 | SHA-256 哈希链逐条复算：intact | 034_pilot_logs/034_hash_chain.json |
| chain_links_connected | 是 | 首条 prev_hash 等于起点，后续 prev_hash 等于上一条 record_hash | 034_pilot_logs/034_hash_chain.json |
| failures_explicitly_recorded | 是 | 失败日志 1 条与失败明细 1 条、汇总一致 | 034_pilot_logs/034_failures.json |
| failure_entries_have_type_stage_reason_context | 是 | 每条失败明细含异常类型、阶段、原因与完整上下文 | 034_pilot_logs/034_failures.json |
| no_silent_failure | 是 | 全部日志状态合法，失败条目含类型与原因（无静默） | 034_pilot_logs/034_run_log.jsonl |
| dag_topologically_valid | 是 | 阶段依赖 DAG 拓扑序经复算合法且含依赖边 | 034_pilot_logs/034_pipeline_dag.json |
| end_to_end_all_stages_executed | 是 | 六阶段全部执行 6/6，端到端跑通 | 034_pilot_logs/034_run_summary.json |
| csv_row_count_matches_logs | 是 | CSV 行数 6 应等于日志条数 6 | 034_pilot_logs/034_stage_records.csv |
| markdown_contains_all_stages | 是 | Markdown 报告逐条列出全部阶段 | 034_pilot_logs/034_stage_report.md |
| markdown_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 034_pilot_logs/034_stage_report.md |
| markdown_restates_acceptance | 是 | 报告回写原始验收标准便于人工复核 | 034_pilot_logs/034_stage_report.md |
| resume_state_consistent | 是 | 断点状态链头与续跑点与本次执行真实复算一致 | 034_pilot_logs/034_resume_state.json |
| all_hashes_are_sha256_hex | 是 | 全部输入输出/链哈希为 64 位 SHA-256 十六进制 | 034_pilot_logs/034_run_log.jsonl |
| log_entries_json_roundtrip | 是 | 逐条日志 JSON 往返一致 | 034_pilot_logs/034_run_log.jsonl |
| module_self_test_all_passed | 是 | 内嵌自测 116/116 通过 | 034_self_test.json |
| main_artifact_exists | 是 | 主产物 034_pilot_logs 存在 | 034_pilot_experiment/outputs/034_pilot_logs |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 9 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_029', 'UPSTREAM_STEP_033'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 034_pilot_logs/034_failures.json | 1379 | 9a29a27b461f0d6d247d8e95d0a7e42fc991cbd1469f999136482100c3313a9a |
| 034_pilot_logs/034_hash_chain.json | 1762 | ffc9248751993be6222505586b5d58d24624ae09e2e6fd6b71af0c2f0b13a786 |
| 034_pilot_logs/034_pipeline_dag.json | 1827 | 0e6f45fb84439e7b478845de792c4c6488fa8e46b41be7a3d74d0f11d236d7a0 |
| 034_pilot_logs/034_resume_state.json | 449 | 35fe5a202ff0ddb242c7f1de22f593093ed033f55fd1aae2bb44858c95f20804 |
| 034_pilot_logs/034_run_log.jsonl | 4845 | 5807b533482835cd484c8367b4832372eb0e2751f3b8e6d1204d0523efdf6dc1 |
| 034_pilot_logs/034_run_summary.json | 2677 | b160c8fb63703801b83cabece09a4ed4453cbaeadd5ab787539c9236e1975323 |
| 034_pilot_logs/034_stage_records.csv | 3031 | f69238f98d534d7403e89075009d5c22c9130ba845e3b834314bdfdfcdbba6e5 |
| 034_pilot_logs/034_stage_report.md | 5266 | 7858ee310ed14a0f1bd2e2ced5c9af87a71f1156dfde0ddbb0767abf825a22c4 |
| 034_pilot_logs/_index.json | 1547 | 42623e77dd9dc2e2422ab1ce1d7364479251ae245bd5ae9018aced9a8bf5b93a |
| 034_self_test.json | 31375 | 833ef0a69c6708ddf11d8a63187727d3cf37fac37bef982836bd757ddfea3724 |
| 034_verification.json | 434 | 73190f266c7dc0abaef0405a507880b760a20c1c02a5001e330d7a322fb503e6 |
| _manifest.json | 2489 | 3abb140b37719c283cbe3056ca84b2896d6546ea023b066b8dbd4a5e69b08131 |
| _result.json | 7683 | 0fc6a0b6ca4c1b1357e4304e25de9821f842542e2bff0f3ebb4c834e7a4496e7 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| chain_intact | True |
| conservation_balanced | True |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "034_input", "origin": "RESEARCHER_INPUT", "path": "inputs/034_input.json", "rows": 1, "sha256": "27c3875f9b385c9c2046adb4d81c742831bcb8d9fb666a4bb2fe4873418484cc"}, {"name": "upstream_033", "origin": "UPSTREAM_STEP_033", "path": "033_annotation_protocol_v2/outputs/033_annotation_v2.md", "rows": 1, "sha256": "f9d5514e699fe42bb11d1ea6465300eab1dde729aefb42867f847fe567186edc"}, {"name": "u |
| end_to_end_reached | True |
| executed_stages | 6 |
| failed_logs | 1 |
| failure_count | 1 |
| mode | real |
| resumed_from_breakpoint | False |
| self_test_passed | 116 |
| self_test_total | 116 |
| success_logs | 5 |
| total_stages | 6 |
| upstream_sources | {"29": {"available": true, "files": 1, "names": ["029_data_plan.md"]}, "33": {"available": true, "files": 1, "names": ["033_annotation_v2.md"]}} |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 034_input | inputs/034_input.json | RESEARCHER_INPUT | 27c3875f9b385c9c2046adb4d81c742831bcb8d9fb666a4bb2fe4873418484cc |
| upstream_033 | 033_annotation_protocol_v2/outputs/033_annotation_v2.md | UPSTREAM_STEP_033 | f9d5514e699fe42bb11d1ea6465300eab1dde729aefb42867f847fe567186edc |
| upstream_029 | 029_data_source_design/outputs/029_data_plan.md | UPSTREAM_STEP_029 | 12daf94299a1312652a928424ad3084c52d24c682400131f8dd064fbbf3a9ff4 |

## 8. 复现命令

```bash
python -m research_agent run 34 --selftest
python 034_pilot_experiment/s034_pilot_experiment.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
