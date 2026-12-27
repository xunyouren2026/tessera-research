# 075 baseline_comparison · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 075/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 与已有工作对比，定位本研究位置 |
| 输入 | 070 + 022 矛盾 + 外部文献 |
| 输出 | 对比表 |
| 产物路径 | outputs/075_baseline_table.md |
| 验收标准 | 同条件对比声明；缺基线时明说「无法比较」而非暗示更优 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`075_baseline_comparison/s075_baseline_comparison.py`
- 是否需人工参与：`否`
- 独立自测：`python 075_baseline_comparison/s075_baseline_comparison.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:27+00:00 |
| 结束(UTC) | 2026-12-27T04:27:27+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 四维度全部同条件才计算差值与显著性；缺基线/缺条件/条件不一致均输出无法比较并列出原因，不输出方向性判断 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| structured_json_schema_complete | 是 | 结构化 JSON 含 10/10 个必需字段 | 075_comparison.json |
| report_sections_complete | 是 | 主产物含 10/10 个规定章节 | 075_baseline_table.md |
| verdict_jsonl_matches_json | 是 | JSONL 含链头/链尾与 5 条判定记录 | 075_verdicts.jsonl |
| matrix_rows_match_verdicts | 是 | 可比性矩阵 5 行与逐条判定一一对应 | 075_comparability_matrix.json |
| same_condition_pairs_fully_checked | 是 | 2 条同条件判定均覆盖四维度且给出差值 | 075_comparison.json |
| incomparable_pairs_state_reason | 是 | 3 条无法比较判定均含原因字段与明确措辞 | 075_comparison.json |
| no_values_for_incomparable_pairs | 是 | 所有无法比较条目均不携带差值与概率 | 075_comparison.json |
| missing_baseline_probe_incomparable | 是 | 专门的缺基线探针输出无法比较且不给差值 | 075_verification.json |
| deltas_recomputed_from_artifact | 是 | 从产物重算 2 个差值全部一致 | 075_verdicts.jsonl |
| significance_recomputed_from_artifact | 是 | 从产物重算 2 个双侧概率全部一致 | 075_verification.json |
| hash_chain_valid | 是 | 哈希链 5 条，链头链尾与重算一致 | 075_verdicts.jsonl |
| independent_recompute_passed | 是 | 独立重算 5/5 条一致 | 075_verification.json |
| report_states_same_condition_comparison | 是 | 主产物声明仅对同条件条目比较并给出差值 | 075_baseline_table.md |
| report_lists_incomparable_reasons | 是 | 主产物逐条列出 3 条无法比较原因 | 075_baseline_table.md |
| report_has_no_directional_claim | 是 | 主产物不出现任何方向性或优劣性措辞 | 075_baseline_table.md |
| report_declares_data_origin | 是 | 主产物如实声明数据来源 SYNTHETIC_SELFTEST | 075_baseline_table.md |
| upstream_cross_references_recorded | 是 | 上游 2 个目标均登记可用/不可用状态 | 075_comparison.json |
| module_self_test_all_passed | 是 | 内嵌自测 80/80 通过 | 075_self_test.json |
| main_artifact_exists | 是 | 主产物 075_baseline_table.md 存在 | 075_baseline_comparison/outputs/075_baseline_table.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_022', 'UPSTREAM_STEP_070'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 075_baseline_table.md | 6718 | c645b32e8ef455e0f2f9f8089918e6c50840dffb512c85ff72f48542094a8128 |
| 075_comparability_matrix.json | 1812 | 43a4a5e73d1f62930b735c140f431f5370e7afed74bb5dca7232f3e269b35a38 |
| 075_comparison.json | 21451 | 779b7628f67b10790e660d6fad1a04cbc501373988bb183876a79f7cdd666bbc |
| 075_self_test.json | 60304 | 2100e9a2d0e2dc681b037f3e547a287aec7d9d7c13be7be55ba75dfba5f74687 |
| 075_verdicts.jsonl | 3182 | fa0ce4ea6493f8d4452254ca42e8a9bde6c3da88252d63f45687b431ba872b68 |
| 075_verification.json | 2081 | cb6521a31a70b338fa3fc4df51d637b69904c34d2aa90f3e32938edce09ceeed |
| _manifest.json | 1337 | 4c4bd4a1b3edba69d63980543d56a12e2165fb996cafa0cfa5027fe689c52665 |
| _result.json | 6348 | 66960e16b57102f33eeb999ffa462454972a23e080ecf563fd17a5dc5ff3c35c |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| baseline_records | 5 |
| chain_ok | True |
| comparable_count | 2 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "075_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/075_input.json", "rows": 1, "sha256": "248135584327de859e04f0b9067e36f1ad55f2b7c1558557f3e8a43d4e97943a"}, {"name": "upstream_070", "origin": "UPSTREAM_STEP_070", "path": "070_hypothesis_testing/outputs/070_tests.json", "rows": 1, "sha256": "6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed"}, {"name": " |
| incomparable_count | 3 |
| mismatch_count | 1 |
| missing_baseline_count | 1 |
| missing_baseline_probe_proved | True |
| missing_condition_count | 1 |
| mode | selftest |
| recompute_ok | True |
| self_test_passed | 80 |
| self_test_total | 80 |
| significance_testable_count | 2 |
| upstream_available | 2 |
| upstream_unavailable | 0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 075_input | selftest_inputs/075_input.json | SYNTHETIC_SELFTEST | 248135584327de859e04f0b9067e36f1ad55f2b7c1558557f3e8a43d4e97943a |
| upstream_070 | 070_hypothesis_testing/outputs/070_tests.json | UPSTREAM_STEP_070 | 6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed |
| upstream_022 | 022_contradiction_identification/outputs/022_contradictions.json | UPSTREAM_STEP_022 | 6f1c83bfca7d4a16fa080b84153d4f9f1782e28a81f0bf0f39215d30ad52ad35 |

## 8. 复现命令

```bash
python -m research_agent run 75 --selftest
python 075_baseline_comparison/s075_baseline_comparison.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
