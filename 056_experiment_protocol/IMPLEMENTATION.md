# 056 experiment_protocol · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 056/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 确认实验协议：轮次、条件、重试规则 |
| 输入 | 055 |
| 输出 | 实验协议（冻结版） |
| 产物路径 | outputs/056_protocol.md |
| 验收标准 | 协议先于执行冻结；重试/失败规则成文；协议变更需记录理由 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`056_experiment_protocol/s056_experiment_protocol.py`
- 是否需人工参与：`否`
- 独立自测：`python 056_experiment_protocol/s056_experiment_protocol.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 协议条目、冻结/执行时间戳、重试规则、变更记录与观测状态均来自输入材料；程序只做解析、时区规范化、逐条复算、时序守卫、缺理由拦截、指纹与篡改检测，不代执行实验、不代替人工审批 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| schema_sections_complete | 是 | 齐备组件 9/9 | 056_protocol.json |
| freeze_strictly_before_all_executions | 是 | 从结构化 JSON 反序列化后复算：冻结严格早于所有执行记录时间戳 | 056_protocol.json |
| timezone_normalization_applied | 是 | 至少一条执行记录带非 UTC 偏移且 UTC 折算可复算一致 | 056_execution_records.csv |
| retry_policy_written | 是 | 策略=exponential，失败格式字段 8 个 | 056_protocol.json |
| retry_policy_logically_consistent | 是 | 规则错误 0 条，退避调度复算一致=True | 056_integrity.json |
| accepted_changes_have_reason_and_approval | 是 | 已受理 2 条，全部含非空理由与审批 | 056_changes.jsonl |
| missing_reason_changes_intercepted | 是 | 缺理由拦截 1 条；受理+拦截=3 应等于输入变更 3 | 056_changes.jsonl |
| freeze_fingerprint_present | 是 | 冻结指纹 711c44341bfb… 与载荷复算一致 | 056_freeze_record.json |
| post_freeze_tamper_detected_and_blocked | 是 | 未记录改动 1 处并已全部拦截 | 056_integrity.json |
| fingerprint_chain_verified | 是 | 哈希链 3 环，末环与有效协议指纹一致 | 056_fingerprint_chain.jsonl |
| state_machine_terminal_rejects_actions | 是 | 终态 sealed 拒绝后续动作=True | 056_state_transitions.jsonl |
| state_transitions_valid | 是 | 记录迁移 5 条，均合法或为终态拒绝 | 056_state_transitions.jsonl |
| parameters_all_recomputable | 是 | 7/7 条参数声明值与推导式复算一致 | 056_parameters.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容逐字段一致 | 056_protocol.json |
| csv_row_counts_match | 是 | 参数 CSV 行=7，执行 CSV 行=4 | 056_parameters.csv |
| changes_jsonl_count_matches | 是 | 变更 JSONL 行=3（受理+拦截全覆盖） | 056_changes.jsonl |
| markdown_contains_all_sections | 是 | Markdown 报告含 1..11 全部小节 | 056_protocol.md |
| report_declares_origin_and_acceptance | 是 | 报告回写规格验收标准并声明数据来源 | 056_protocol.md |
| no_blocking_validation_errors | 是 | 阻断级错误 0 条 | 056_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 98/98 通过 | 056_self_test.json |
| main_artifact_exists | 是 | 主产物 056_protocol.md 存在 | 056_experiment_protocol/outputs/056_protocol.md |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_055'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 056_changes.jsonl | 1140 | f6a0944f3f0eb35948f0bb257286ae8c3a15316bce81dc471f38e169ed25c6cb |
| 056_execution_records.csv | 728 | d2973e4f66f5f5d27051a18df706172609a6584cc75de5b304a8d86cf64c18b2 |
| 056_fingerprint_chain.jsonl | 725 | e4ea5772345044faac491667442efc6188fa30858f5e13519ec7144afcd75138 |
| 056_freeze_record.json | 384 | b66bbc5e9754546ff21a611cec88cc6a95dc61893a125fc9981945b9df261430 |
| 056_integrity.json | 2782 | 9982b08efa08664ff0b88623c1827d72d37fdbc9dac3a595fef7a6bfc06dc1f9 |
| 056_parameters.csv | 360 | aaa6ae2588f2b95735bb9cd61b3e818bbed45d72796f0e2be1f859f098cbb37b |
| 056_protocol.json | 14456 | 8dfba0dbab6a30032645858b3d071287401a8dbb6f74d8806a42ad1fc69bd248 |
| 056_protocol.md | 9640 | ccebd0da51b8641bdb7899459a37948cc548068a65b01d653f340c53cd0edae6 |
| 056_self_test.json | 7246 | c9576e3fecd745aeb3308a5ea38639d20a6f925ce955fb77349293da517ed8f0 |
| 056_state_transitions.jsonl | 660 | 87b8d8c2851b9594fcd8ac9979b2fa08b08b3c4da3b04734726d820f48a6a013 |
| 056_verification.json | 1506 | 41ecefac70daa00b9faee50a8b1958a6568a97b0a79c2a8b582dc33dca195d86 |
| _manifest.json | 2371 | 3f645fad9934aa1986bf9a43f3d17cf4f528e5fc6905aa0d65565cfe2d1c5f31 |
| _result.json | 6933 | 2f3e4cdb14cecd0e2138c69f2706ece6da184ca5ad83951ffb8572df4d72f404 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| accepted_change_count | 2 |
| chain_verified | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "056_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/056_input.json", "rows": 1, "sha256": "019e785f6e3336a89859b9c303d2bc8f5cd7644382abaa5858fab3412a826bc2"}, {"name": "upstream_055", "origin": "UPSTREAM_STEP_055", "path": "055_implementation_chapter/outputs/055_impl_chapter.md", "rows": 1, "sha256": "4e9ac80762b1834ab701319d5b4def210758d24f6d7165bac7a51048ed0315c4"}] |
| execution_record_count | 4 |
| final_state | sealed |
| fingerprint | 711c44341bfb42c281618ae373e1502ef1a69d8baab8e89b941e0e37ae970cc7 |
| freeze_order_checked_timestamps | 8 |
| freeze_order_violations | 0 |
| intercepted_change_count | 1 |
| missing_reason_intercepts | 1 |
| mode | selftest |
| parameter_count | 7 |
| parameters_recomputable | 7 |
| schema_sections_present | 9 |
| schema_sections_required | 9 |
| self_test_passed | 98 |
| self_test_total | 98 |
| tamper_detected | True |
| terminal_state_rejects_actions | True |
| undocumented_changes | 1 |
| upstream_055_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 056_input | selftest_inputs/056_input.json | SYNTHETIC_SELFTEST | 019e785f6e3336a89859b9c303d2bc8f5cd7644382abaa5858fab3412a826bc2 |
| upstream_055 | 055_implementation_chapter/outputs/055_impl_chapter.md | UPSTREAM_STEP_055 | 4e9ac80762b1834ab701319d5b4def210758d24f6d7165bac7a51048ed0315c4 |

## 8. 复现命令

```bash
python -m research_agent run 56 --selftest
python 056_experiment_protocol/s056_experiment_protocol.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
