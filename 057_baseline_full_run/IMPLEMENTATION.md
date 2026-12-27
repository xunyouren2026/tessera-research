# 057 baseline_full_run · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 057/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 基线完整跑测试集，记录结果 |
| 输入 | 056 + 051 |
| 输出 | 基线完整结果 + 原始日志 |
| 产物路径 | outputs/057_baseline_results.json |
| 验收标准 | 全量无抽样；失败样本保留并计数；结果含时间戳与环境引用 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`057_baseline_full_run/s057_baseline_full_run.py`
- 是否需人工参与：`否`
- 独立自测：`python 057_baseline_full_run/s057_baseline_full_run.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 对完整评估集逐条真实执行确定性基线；失败样本保留并计数；时间戳与环境/源码引用均来自输入登记；固定种子下重跑逐字节一致 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| full_run_conservation_input_equals_records | 是 | 输入 24 条，结果记录 24 条，主产物 records 24 条 | 057_baseline_results.json |
| id_coverage_exact_no_missing_no_extra | 是 | 覆盖样本 24 个，缺失 0，多余 0 | 057_baseline_results.json |
| failure_samples_retained_with_reason | 是 | 失败记录 4 条，均带失败原因与原始输出未产生说明 | 057_baseline_results.json |
| conservation_equation_total_equals_success_plus_failed | 是 | 24 = 20 + 4 | 057_baseline_results.json |
| no_silent_drop_every_input_id_has_record | 是 | 输入 ID 24 个，结果 ID 24 个 | 057_baseline_results.json |
| every_record_has_required_fields | 是 | 检查 24 条记录的 15 个必需字段 | 057_baseline_results.json |
| utc_start_finish_timestamps_valid | 是 | 起 2026-11-15T09:00:00Z / 止 2026-11-15T09:42:17Z | 057_baseline_results.json |
| environment_snapshot_reference_resolved | 是 | 环境快照 ENV-057-CPU-01 命中登记=True | 057_baseline_results.json |
| source_fingerprint_reference_resolved | 是 | 源码指纹 SRC-057-BASELINE-01 命中登记=True，sha256 合法=True | 057_baseline_results.json |
| no_dangling_result_references | 是 | 复算 3 类引用，全部命中=True | 057_baseline_results.json |
| results_sha256_recomputable | 是 | 记录哈希 ab5b63377f550dfc… 与主产物一致 | 057_baseline_results.json |
| aggregation_recomputed_from_records | 是 | 聚合指标由主产物 records 复算并与落盘值一致 | 057_aggregation.json |
| deterministic_rerun_byte_identical | 是 | 重跑 24 条，与主产物逐字节一致 | 057_verification.json |
| protocol_reference_recorded_and_upstream_honest | 是 | 协议 PROTO-057-FROZEN-01 命中登记；上游 056 可用=True（缺失如实记录） | 057_baseline_results.json |
| jsonl_row_count_matches_records | 是 | JSONL 24 行 / 结果 24 条 | 057_baseline_records.jsonl |
| csv_row_count_matches_records | 是 | CSV 24 行 / 结果 24 条 | 057_baseline_records.csv |
| duration_deterministic_and_positive | 是 | 每条耗时由确定性成本模型派生，可逐条复算且为正 | 057_run_metadata.json |
| module_self_test_all_passed | 是 | 内嵌自测 100/100 通过 | 057_self_test.json |
| records_json_roundtrip_consistent | 是 | 逐条记录 JSON 往返一致 | 057_baseline_results.json |
| main_artifact_exists | 是 | 主产物 057_baseline_results.json 存在 | 057_baseline_full_run/outputs/057_baseline_results.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_056'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 057_aggregation.json | 975 | bb28ff4c92ba9bcfb5e64c02b047e09047914590f445c625cceefff2ab2d4c92 |
| 057_baseline_records.csv | 11434 | bdbd3cb0915d5ac87b4edea0d6bc7c30219adbacf0f76b15cb5bae08f355c764 |
| 057_baseline_records.jsonl | 17069 | bd3f4fa77a4f551129dc65401d19df755485af976a32e909b6e3a4a565e117f5 |
| 057_baseline_report.md | 7186 | a3f92bd610bea0816caa3a0970b6eda36b1eee706ddb4de86d75afa192d89bd7 |
| 057_baseline_results.json | 27226 | ea21c9e3f026cae0e6d3f7d131c3728e3fbc68099b5180197aae2d023cdecedd |
| 057_run_metadata.json | 3267 | afc477f870d2ac84599526cf1f5fe19e96f1e00e0f12fb1747df2f6b84b309de |
| 057_self_test.json | 48663 | 1aee010cd2b47561b5e2f6b0eb1b437c2fc8756c27e05f3a219fb38dcbf05d50 |
| 057_verification.json | 2639 | a2a115d8aa5c93e256686465661c1c1c9965693c06dcd4da71b04f944f95bbf1 |
| _manifest.json | 1765 | 31ccdeab9fa0b927638bd64cdaa5b00f68ed3424fd55941780335e577343f2e7 |
| _result.json | 7050 | f4d2d7a928ffee22e69b69183a805e9f717f474d206337e025cb3996261448a3 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| conservation_equation_holds | True |
| data_origins | [{"name": "057_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/057_input.json", "rows": 1, "sha256": "526c6d26961a755297d3d0ad97fab4750c74a460c0ae26100021a18407103234"}, {"name": "upstream_056", "origin": "UPSTREAM_STEP_056", "path": "056_experiment_protocol/outputs/056_protocol.md", "rows": 1, "sha256": "aa6621acea54d2ca2b1bc77a6eba750960291c78df33d345cdea273e86dabb39"}] |
| deterministic_rerun_expected | True |
| environment_snapshot_id | ENV-057-CPU-01 |
| failed_count_retained | 4 |
| full_run_no_sampling | True |
| id_coverage_full | True |
| input_sample_count | 24 |
| mode | selftest |
| protocol_ref | PROTO-057-FROZEN-01 |
| result_record_count | 24 |
| results_sha256 | ab5b63377f550dfc99052d85b2b1f06b2500d463b0ba1bdacd1eb28fc805e3ba |
| self_test_passed | 100 |
| self_test_total | 100 |
| source_fingerprint_ref | SRC-057-BASELINE-01 |
| source_fingerprint_sha256 | ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad |
| success_count | 20 |
| timestamps | {"finished_at_utc": "2026-11-15T09:42:17Z", "source": "input_run_registry (no wall-clock in results)", "started_at_utc": "2026-11-15T09:00:00Z"} |
| upstream_056_available | True |
| upstream_056_note | 已读取上游 056 冻结协议产物并纳入数据血缘 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 057_input | selftest_inputs/057_input.json | SYNTHETIC_SELFTEST | 526c6d26961a755297d3d0ad97fab4750c74a460c0ae26100021a18407103234 |
| upstream_056 | 056_experiment_protocol/outputs/056_protocol.md | UPSTREAM_STEP_056 | aa6621acea54d2ca2b1bc77a6eba750960291c78df33d345cdea273e86dabb39 |

## 8. 复现命令

```bash
python -m research_agent run 57 --selftest
python 057_baseline_full_run/s057_baseline_full_run.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
