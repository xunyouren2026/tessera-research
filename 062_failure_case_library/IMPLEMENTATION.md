# 062 failure_case_library · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 062/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 记录所有失败案例 |
| 输入 | 057-061 |
| 输出 | 失败案例库 |
| 产物路径 | outputs/062_failure_cases.jsonl |
| 验收标准 | 失败案例只增不减；每条含输入/期望/实际/环境引用 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`062_failure_case_library/s062_failure_case_library.py`
- 是否需人工参与：`否`
- 独立自测：`python 062_failure_case_library/s062_failure_case_library.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 失败案例库 append-only 追加；四要素校验与环境引用解析；SHA-256 哈希链；同批候选两次追加幂等证明 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_exists | 是 | 主产物 062_failure_cases.jsonl 存在且为文件 | 062_failure_cases.jsonl |
| every_case_has_four_elements | 是 | 全部 8 条均含输入/期望/实际/环境引用四要素 | 062_failure_cases.jsonl |
| every_env_ref_resolves_to_registry | 是 | 8/8 条环境引用解析到输入登记 | 062_traceability.json |
| library_only_increases | 是 | 第一次 8->8、第二次 8->8 均单调不减 | 062_append_log.json |
| history_lines_byte_identical | 是 | 追加前后历史行字节逐行一致（未整体重写覆盖） | 062_append_log.json |
| row_increment_matches_appended | 是 | 行数增量 0 等于追加数 0 | 062_append_log.json |
| hash_chain_intact | 是 | 哈希链 8 行全部有效，断链索引 [] | 062_chain_verification.json |
| record_hash_recomputable | 是 | 每行 record_hash 均可由 seq+prev_hash+核心字段重算复现 | 062_chain_verification.json |
| content_fingerprint_recomputable | 是 | 每行内容指纹均可由记录字段重算复现 | 062_failure_library.json |
| second_append_is_noop | 是 | 第二次追加 appended_count=0 | 062_idempotency.json |
| main_artifact_bytes_unchanged_on_second | 是 | 第一次结束 5745 字节，第二次前后 5745/5745 字节不变 | 062_idempotency.json |
| invalid_candidates_rejected_with_reasons | 是 | 2 条不合格候选均登记具体判定原因 | 062_rejected_cases.json |
| library_contains_only_valid_cases | 是 | 主库每条的严重度/类别/来源步骤均落在允许枚举内 | 062_failure_library.json |
| csv_row_count_matches_library | 是 | CSV 8 行 == 主库 8 行 | 062_failure_cases.csv |
| chain_verification_row_count | 是 | 链校验记录 8 行 == 主库 8 行 | 062_chain_verification.json |
| cluster_count_bounded | 是 | 聚类 7 簇，主库 8 条 | 062_clusters.json |
| markdown_states_artifact_and_criterion | 是 | Markdown 报告回写主产物名与原始验收标准 | 062_failure_cases.md |
| severity_distribution_sums_to_rows | 是 | 严重度分布合计 8 == 主库 8 | 062_failure_library.json |
| chain_records_roundtrip | 是 | 每行均可由 ChainRecord.from_dict/to_dict 无损往返 | 062_failure_library.json |
| module_self_test_all_passed | 是 | 内嵌自测 115/115 通过 | 062_self_test.json |
| main_artifact_exists | 是 | 主产物 062_failure_cases.jsonl 存在 | 062_failure_case_library/outputs/062_failure_cases.jsonl |
| declared_artifacts_exist | 是 | 声明产物 12 个，实际存在 12 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 6 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_057', 'UPSTREAM_STEP_058', 'UPSTREAM_STEP_059', 'UPSTREAM_STEP_060', 'UPSTREAM_STEP_061'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 062_append_log.json | 1206 | 037ac476d336a0d8247fff91f1a04df4ae673d618527909dbe1cb746b9fa3e61 |
| 062_chain_verification.json | 4065 | de9f233411efc2c43dd07c36d5ef1debb2c0dbf46f25254312f05e23db15a7f2 |
| 062_clusters.json | 2079 | 43ab5b834b3561719230ee8182bfdd1200cb9b41e0f7283bc9cb7e31c3d71e00 |
| 062_failure_cases.csv | 4221 | c71f3027d6cf029f8eba5ef2826f7d0180002fa1ad7828da840ff70b77114118 |
| 062_failure_cases.jsonl | 5745 | 699c926547df2a115f086a0e8f49cea6e46635520867f8d800baac252c72778a |
| 062_failure_cases.md | 3733 | 06ea2e93e417b22e45b836e1e1da54f31187fe49dc34f39a7ff0133bdfc48a2d |
| 062_failure_library.json | 17589 | c08d03af5e3ff93beb5c9962070cf57f8e85668e57acf3c1e205553896f2358a |
| 062_idempotency.json | 1348 | 9d97b2f1b17581bcb6789a26ce88257fff4d3d99349697de23b77a7d22045072 |
| 062_rejected_cases.json | 2655 | 08b97367b20ab10ee4d6591d73e733c8f8f25438a34543ef01bb8be211836e14 |
| 062_self_test.json | 22673 | 3a92d3c78a22347785ae5c9a1d39e05db68596835b30ef40280c71d2f763ee37 |
| 062_traceability.json | 4090 | 966168017d2797c417bce7f69ae4ff9ca900f8eb1be5169af8e459420ae3a203 |
| 062_verification.json | 4868 | 6c80fb6d2212054f2519d916a0b7b7c33e6facd7785dbeec0c6eb0997e0977aa |
| _manifest.json | 2594 | 5d598ef4f72dd9a68a597cf17213a1ed9f1d4e019408cb719937ce613e848331 |
| _result.json | 7916 | 788e4d7eb86355973a5f1e96fea6bf65a5143a2543dcc9211b725c8f8241aaed |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| accepted_count | 9 |
| appended_count_first | 0 |
| appended_count_second | 0 |
| candidate_count | 11 |
| case_count | 8 |
| chain_rows | 8 |
| chain_valid | True |
| cluster_count | 7 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "062_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/062_input.json", "rows": 1, "sha256": "d29434a4feaa9f2f28eff8a80fdd3e74221610734d12b799ea5ed1be9998445c"}, {"name": "upstream_057", "origin": "UPSTREAM_STEP_057", "path": "057_baseline_full_run/outputs/057_baseline_results.json", "rows": 1, "sha256": "39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f"},  |
| duplicate_count_first | 9 |
| idempotent | True |
| mode | selftest |
| rejected_count | 2 |
| self_test_passed | 115 |
| self_test_total | 115 |
| severity_distribution | {"critical": 2, "high": 2, "low": 1, "medium": 3} |
| upstream_available | [57, 58, 59, 60, 61] |
| upstream_unavailable | [] |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 062_input | selftest_inputs/062_input.json | SYNTHETIC_SELFTEST | d29434a4feaa9f2f28eff8a80fdd3e74221610734d12b799ea5ed1be9998445c |
| upstream_057 | 057_baseline_full_run/outputs/057_baseline_results.json | UPSTREAM_STEP_057 | 39da0cf1c556dae4f55efa3d7400a073b52e086a00e9454645400be8606bfb5f |
| upstream_058 | 058_improved_full_run/outputs/058_improved_results.json | UPSTREAM_STEP_058 | a5275ad89af728fc9da5bbbc2866a50c4f947097e5814eb38a19626009317618 |
| upstream_059 | 059_discrepancy_review/outputs/059_discrepancy_review.md | UPSTREAM_STEP_059 | b18e00e0fbf1148a78488ad4c147192cbe7f39151e6117ee334f5f2629c1c230 |
| upstream_060 | 060_ablation_study/outputs/060_ablation.json | UPSTREAM_STEP_060 | 1164e93a03851ced52e5f79fcec3324e3b8384c44c1864e5e3e5b252404959ec |
| upstream_061 | 061_sensitivity_study/outputs/061_sensitivity.json | UPSTREAM_STEP_061 | 2d5b20693b0fbbe0dc6fd84202541cc8cc8cd502f6e1aab96571d20d950d13c5 |

## 8. 复现命令

```bash
python -m research_agent run 62 --selftest
python 062_failure_case_library/s062_failure_case_library.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
