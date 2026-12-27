# 094 supplementary_experiments · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 094/100 |
| 阶段 | 阶段八：返修、答辩与结题（093-100） |
| 职责 | 补做审稿人要求的额外实验/分析 |
| 输入 | 093 承诺清单 |
| 输出 | 补充实验结果 |
| 产物路径 | outputs/094_supplementary/ |
| 验收标准 | 补充实验同协议（056）；环境与主实验一致或声明差异；失败同样报告 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`094_supplementary_experiments/s094_supplementary_experiments.py`
- 是否需人工参与：`是`
- 独立自测：`python 094_supplementary_experiments/s094_supplementary_experiments.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:33+00:00 |
| 结束(UTC) | 2026-12-27T04:27:35+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 补充实验只做承诺闭环核对、协议/环境一致性判定、指标复算与失败登记：没有代替研究者跑实验、没有伪造实验读数、没有隐藏失败；每条执行记录的状态、一致性判定与统计量均可由录入的数据点逐条复算。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| artifact_directory_with_index | 是 | 目录型产物 094_supplementary 内真实文件 7 个，_index.json 存在=True | 094_supplementary |
| index_sha256_recomputable | 是 | 索引登记 7 个文件，逐个重算 SHA-256 一致=True | 094_supplementary/_index.json |
| every_artifact_file_covered_by_index | 是 | 目录内真实文件 7 个，索引登记 7 个，未登记 [] | 094_supplementary/_index.json |
| every_commitment_appears_in_closure | 是 | 承诺 4 条，闭环表登记 4 条，缺失 [] | 094_supplementary/commitment_closure.csv |
| closure_state_matches_recomputation | 是 | 闭环表 4 行，状态与复算不一致 [] | 094_supplementary/commitment_closure.csv |
| every_execution_recorded_including_failures | 是 | 执行记录 4 条，判定表登记 4 条；其中失败 1 条、未完成 1 条 | 094_supplementary/experiment_summary.json |
| failed_and_incomplete_counts_match_input | 是 | 录入失败 1 / 未完成 1；产物登记失败 1 / 未完成 1 | 094_supplementary/experiment_summary.json |
| failure_ratio_recomputable | 是 | 复算失败率 0.250000，产物记录 0.25 | 094_supplementary/experiment_summary.json |
| protocol_consistency_verified | 是 | 执行记录 4 条，协议引用不一致或差异未声明 []；已声明差异项 1 个 | 094_supplementary/experiment_summary.json |
| environment_consistency_or_declared_difference | 是 | 环境差异未声明的执行记录 []；已声明环境差异项 0 个 | 094_supplementary/experiment_summary.json |
| metric_statistics_recomputed_from_data_points | 是 | 指标统计量复算不一致的条目 []；数据点总数 10 | 094_supplementary/experiment_summary.json |
| difference_from_main_baseline_recomputable | 是 | 与主实验基线差值复算不一致的条目 [] | 094_supplementary/experiment_summary.json |
| aggregated_data_point_total_matches_records | 是 | 录入数据点合计 10，产物汇总记 10 | 094_supplementary/experiment_summary.json |
| per_execution_files_match_records | 是 | 逐实验执行记录文件 4 个，首个文件记录状态 success | 094_supplementary/executions |
| failed_experiments_keep_status_and_reason | 是 | 失败/未完成执行 2 条，逐实验文件保留状态与原因=True | 094_supplementary/executions |
| failed_experiments_present_in_report | 是 | 失败/未完成执行 2 条全部出现在报告中=True；失败率 0.2500 | 094_supplementary/protocol_environment_check.md |
| execution_ledger_hash_chain_recomputed | 是 | 台账 4 条 / 执行 4 条，链校验=True | 094_supplementary/experiment_summary.json |
| closure_ratio_recomputable | 是 | 复算闭环率 1.000000，产物记录 1.000000 | 094_supplementary/experiment_summary.json |
| upstream_availability_recorded_truthfully | 是 | upstream_093 可用=True；upstream_056 可用=True；不可用时均写明原因，且与磁盘事实一致 | 094_supplementary/experiment_summary.json |
| data_origin_declared | 是 | 数据来源标记 SYNTHETIC_SELFTEST，主产物同步声明=True | 094_supplementary/experiment_summary.json |
| selftest_all_passed | 是 | 内嵌自测 201/201 通过 | 094_self_test.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 6 项，一致=True | 094_verification.json |
| independent_recomputation_consistent | 是 | 独立重算执行 4 条、承诺 4 条，一致=True；不一致项 [] | 094_verification.json |
| main_artifact_exists | 是 | 主产物 094_supplementary 存在 | 094_supplementary_experiments/outputs/094_supplementary |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 8 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_056', 'UPSTREAM_STEP_093'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 094_ledger.jsonl | 1998 | 4f3b6a1c69805ef7da1750160cd73db4407892768d452196eb5b827cef26a30f |
| 094_self_test.json | 35051 | 26b7b73cdfcd0a13f011ac60f32a6ef06e741a05c86b943167eab198c4d10067 |
| 094_supplementary/_index.json | 1485 | d51e0168a8113f4fbd57faeac3b5ce7dcbefccf6d77be5b9704586eb52a65e5d |
| 094_supplementary/commitment_closure.csv | 684 | bff7406d050296d33e51da05a49392b222b24237f45af9b22e4de9688b782e17 |
| 094_supplementary/executions/SE-01.json | 2744 | e0fbeb64ffb152f77054cf4522f7a4a42d3cf2c41c5ed6dc5676d8c841ef408a |
| 094_supplementary/executions/SE-02.json | 2766 | 4cfa7f33bab33e770e25150717a400353723362a2b6cee908b0b83764371c8ff |
| 094_supplementary/executions/SE-03.json | 2946 | 42b65d261f3ab1c5af5269cdf79efc33a651ebfdb632ee153c34a15e7fcac515 |
| 094_supplementary/executions/SE-04.json | 3553 | 4f02232babba2e87e8e59f1094c9357fd4c614af1274d87d25c5465f354149e1 |
| 094_supplementary/experiment_summary.json | 24017 | 203bd06c6b657873b5e8429f7cd2e6b21dfd2f104c5e03b3c4d99960aba6b9f6 |
| 094_supplementary/protocol_environment_check.md | 11666 | b36004ad4e4bc4af9132cef306ca793790b6add8f5151b567d046c1a33487a09 |
| 094_verification.json | 5708 | 273158b20454a6d90f1891d2830113e370761b46948ba639b15ea1a813082e30 |
| _manifest.json | 2520 | bec564d6fba7b721097aa0b653a581d8e32b61c65f7e53c0020a1d2ea7b4466c |
| _result.json | 9081 | 772112e1ddc2470e717457c439a2f7f1adbe805ef5e48bff2ad76409a3862f1d |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocking_issue_total | 0 |
| closed_total | 4 |
| closure_ratio | 1.0 |
| commitment_total | 4 |
| data_origins | [{"name": "094_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/094_input.json", "rows": 1, "sha256": "8a3ca23dfc60138ce108c141de09b1571241152189ff82cdb71d238295346710"}, {"name": "upstream_093", "origin": "UPSTREAM_STEP_093", "path": "093_response_letter_v1/outputs/093_response_v1.md", "rows": 1, "sha256": "2dddbcd76631d84f00476739cfb870fc0a28656365431a4f504981fab8154343"}, {"name |
| data_point_total | 10 |
| environment_consistency_ratio | 1.0 |
| environment_consistent_total | 4 |
| environment_declared_difference_total | 0 |
| execution_total | 4 |
| failed_total | 1 |
| failure_ratio | 0.25 |
| fingerprint | 1374c6da76a2c0b679adea0ed89d6decf80b5ec8d5619ef7766fbd3beff4eaac |
| incomplete_total | 1 |
| index_file_count | 7 |
| index_hash_ok | True |
| mode | selftest |
| open_total | 0 |
| protocol_consistency_ratio | 1.0 |
| protocol_consistent_total | 4 |
| protocol_declared_difference_total | 1 |
| self_test_passed | 201 |
| self_test_total | 201 |
| success_total | 2 |
| upstream_commitment_available | True |
| upstream_protocol_available | True |
| warning_issue_total | 2 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 094_input | selftest_inputs/094_input.json | SYNTHETIC_SELFTEST | 8a3ca23dfc60138ce108c141de09b1571241152189ff82cdb71d238295346710 |
| upstream_093 | 093_response_letter_v1/outputs/093_response_v1.md | UPSTREAM_STEP_093 | 2dddbcd76631d84f00476739cfb870fc0a28656365431a4f504981fab8154343 |
| upstream_056 | 056_experiment_protocol/outputs/056_protocol.md | UPSTREAM_STEP_056 | aa6621acea54d2ca2b1bc77a6eba750960291c78df33d345cdea273e86dabb39 |

## 8. 复现命令

```bash
python -m research_agent run 94 --selftest
python 094_supplementary_experiments/s094_supplementary_experiments.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
