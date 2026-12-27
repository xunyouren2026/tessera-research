# 058 improved_full_run · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 058/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 改进完整跑测试集，记录结果 |
| 输入 | 056 + 051 |
| 输出 | 改进完整结果 + 原始日志 |
| 产物路径 | outputs/058_improved_results.json |
| 验收标准 | 同 057；两系统运行条件一致（同种子/同环境） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`058_improved_full_run/s058_improved_full_run.py`
- 是否需人工参与：`否`
- 独立自测：`python 058_improved_full_run/s058_improved_full_run.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 改进算法对同一评估集全量逐条真实执行；两系统运行条件四字段逐字段一致后方放行；失败样本保留并计数；聚合与哈希均由逐条结果复算，不代写结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_schema_complete | 是 | 主产物关键字段齐备 | 058_improved_results.json |
| full_coverage_no_sampling | 是 | 逐条结果 15 条，评估集 15 条，全量无抽样 | 058_improved_results.json |
| per_id_coverage_exact | 是 | 结果 ID 集合与评估集一致，唯一数 15 | 058_sample_results.jsonl |
| status_conservation_total_eq_success_plus_failed | 是 | total=15 = success=12 + failed=3 | 058_improved_results.json |
| failed_samples_preserved_and_counted | 是 | 失败样本 3 条，声明 3 条，均保留且带失败原因 | 058_sample_results.jsonl |
| per_result_fields_complete | 是 | 每条结果均含 8 项必需字段 | 058_sample_results.jsonl |
| input_hashes_reproducible | 是 | 逐条输入 SHA-256 均可由原始样本重算一致 | 058_sample_results.jsonl |
| condition_parity_all_four_fields_match | 是 | 两系统种子/环境快照/评估集 SHA-256/协议版本四字段全部一致 | 058_verification.json |
| condition_parity_field_set_exact | 是 | 一致性校验覆盖且仅覆盖四个规定字段 | 058_verification.json |
| baseline_source_recorded_truthfully | 是 | 基线来源=input_declared_baseline，上游057可用=True | 058_verification.json |
| upstream_cross_check_recorded_completely | 是 | 与 057 交叉核对覆盖 4 项，不一致字段 [] | 058_verification.json |
| environment_reference_not_dangling | 是 | 环境快照 ID 可在登记表解析到真实条目（非悬空） | 058_verification.json |
| protocol_reference_not_dangling | 是 | 协议版本可在登记表解析到真实条目（非悬空） | 058_verification.json |
| utc_timestamps_valid | 是 | 主产物与每条结果均为合法 UTC 时间戳 | 058_improved_results.json |
| determinism_rerun_byte_identical | 是 | 固定种子两次全量重跑核心结果字节级一致 | 058_verification.json |
| aggregate_recomputed_from_per_sample_rows | 是 | 从落盘 JSONL 逐条读回独立复算聚合指标与主产物一致 | 058_aggregate_recompute.json |
| results_sha256_reproducible | 是 | 结果 SHA-256 可由逐条核心投影复核重算一致 | 058_aggregate_recompute.json |
| hash_chain_reproducible | 是 | 逐条结果哈希链可由落盘 JSONL 完整复算 | 058_verification.json |
| evaluation_set_sha256_recomputed | 是 | 两系统评估集 SHA-256 均等于真实计算值 | 058_verification.json |
| jsonl_and_csv_row_count_match_total | 是 | JSONL / CSV 明细行数均等于聚合 total | 058_sample_results.csv |
| multi_format_artifacts_present | 是 | 主产物/明细/复算/核验/自测/Markdown 多格式产物齐备 | 058_improved_results.md |
| module_self_test_all_passed | 是 | 内嵌自测 107/107 通过 | 058_self_test.json |
| markdown_report_states_acceptance_and_ids | 是 | Markdown 报告回写验收标准并覆盖全部样本 ID | 058_improved_results.md |
| main_artifact_exists | 是 | 主产物 058_improved_results.json 存在 | 058_improved_full_run/outputs/058_improved_results.json |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_057'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 058_aggregate_recompute.json | 1245 | 86ed999a1e3b3cb83b3026bf3212898d56e270ea447f3ba9ae8eb4eca9bf070c |
| 058_improved_results.json | 15596 | d5d3c14f8d5605334be944a8a3338cb78c2c826cfd51ba9030b90bee2439a915 |
| 058_improved_results.md | 3830 | f62a2e698b087348bdac89fc885595f63bbba5971b8f2d395913ccf749406179 |
| 058_sample_results.csv | 2902 | 1bb4ac71dc8ded87279537b85c940953a58bd8101237ca24d6bcc885ca14660d |
| 058_sample_results.jsonl | 5353 | 181debf5388128e7bd7dd90b4f8db60f1f72de153d517425cc57b85bf28265e0 |
| 058_self_test.json | 20514 | 955fdfea5151a2752333a9baba1cef59d8e71a44663e6052d7d9a951fcc57611 |
| 058_verification.json | 4058 | c4c9084803c6843b08b2796028b9b28ab61108677698799c4535d5c490d224ff |
| _manifest.json | 1560 | 72828d710505869d894a06a4c18e21414270818d8b51b16c730e154566a62456 |
| _result.json | 7535 | 0fe2439bfc579328aaac8dbc3cc0e26160ac7c559a9a18ee3111eeaac7ddcb37 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| accuracy_recomputed | 1.0 |
| baseline_condition_source | input_declared_baseline |
| condition_parity_mismatch_fields | [] |
| condition_parity_ok | True |
| data_origins | [{"name": "058_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/058_input.json", "rows": 1, "sha256": "4118b622fe9c099f87f0101bc589af0ca0575c1f5b2d74bb1d14d566a5ac9bed"}, {"name": "upstream_057", "origin": "UPSTREAM_STEP_057", "path": "057_baseline_full_run/outputs/057_baseline_results.json", "rows": 1, "sha256": "39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f"}] |
| determinism_byte_identical | True |
| evaluation_set_id | EVAL-SET-051-FROZEN-v1 |
| evaluation_set_sha256 | e977f29cf7507915f7624724b6426e0ffeee3d6c1f0236d37416fa4a7e7d5328 |
| evaluation_set_size | 15 |
| failed | 3 |
| mode | selftest |
| results_sha256 | 4953516300021a092d3d1cd821b83b26567f1f1f871937d5f5cf6c823dd99abd |
| self_test_passed | 107 |
| self_test_total | 107 |
| success | 12 |
| total | 15 |
| upstream_057_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 058_input | selftest_inputs/058_input.json | SYNTHETIC_SELFTEST | 4118b622fe9c099f87f0101bc589af0ca0575c1f5b2d74bb1d14d566a5ac9bed |
| upstream_057 | 057_baseline_full_run/outputs/057_baseline_results.json | UPSTREAM_STEP_057 | 39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f |

## 8. 复现命令

```bash
python -m research_agent run 58 --selftest
python 058_improved_full_run/s058_improved_full_run.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
