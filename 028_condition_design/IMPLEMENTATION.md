# 028 condition_design · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 028/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 设计基线/改进/人工参考等对照条件 |
| 输入 | 027 |
| 输出 | 条件矩阵（每组目的+理由） |
| 产物路径 | outputs/028_conditions.json |
| 验收标准 | 至少含阴性/基线对照；每个条件说明排除什么混杂 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`028_condition_design/s028_condition_design.py`
- 是否需人工参与：`是`
- 独立自测：`python 028_condition_design/s028_condition_design.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:03+00:00 |
| 结束(UTC) | 2026-12-27T05:01:03+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 条件、因子、混杂说明、样本量、分层与权重均来自输入材料；程序只做结构化、全组合枚举、单因子可比性判定、确定性区组随机化与守恒/平衡复算，不代写研究判定，随机化方案不等于已入组 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_name_matches_spec | 是 | 主产物 028_conditions.json / 规格 028_conditions.json | 028_conditions.json |
| main_payload_condition_count_matches | 是 | 主产物条件数 5 / 矩阵 5 | 028_conditions.json |
| negative_or_baseline_control_present | 是 | 对照条件数 2，阴性/基线齐全 True | 028_conditions.json |
| all_condition_types_valid | 是 | 全部条件类型落在五种枚举内 | 028_conditions.json |
| all_five_condition_types_present | 是 | 出现的类型 ['ablation', 'baseline', 'negative_control', 'positive_control', 'treatment'] | 028_conditions.json |
| every_condition_has_confounder_notes | 是 | 每个条件至少一条混杂排除说明 | 028_condition_detail.json |
| confounder_notes_all_bound | 是 | 未绑定说明 0 条，绑定层级 BOUND_TO_UPSTREAM_026 | 028_conditions.json |
| factor_combination_count_recomputed | 是 | 设计空间组合数 18 / 重算 18 | 028_conditions.json |
| condition_combination_keys_unique | 是 | 条件因子组合键无重复（去重生效） | 028_conditions.json |
| pairwise_pair_count_matches | 是 | 成对判定 10 / 期望 10 | 028_pairwise.csv |
| comparable_pairs_are_single_factor | 是 | 单因子可比对 5 组 | 028_pairwise.csv |
| allocation_conservation_ok | 是 | 观测和 120 / 记录数 120 / 总数 120 | 028_balance.json |
| allocation_reproducible_fixed_seed | 是 | 固定种子复跑分配序列指纹一致 | 028_balance.json |
| allocation_balance_within_tolerance | 是 | 卡方 0.0 / 容差达标 True | 028_balance.json |
| condition_graph_nodes_match | 是 | 节点 5 / 边 5 | 028_condition_graph.json |
| conditions_csv_row_count_matches | 是 | CSV 行数 5 / 条件数 5 | 028_conditions.csv |
| svg_graph_wellformed | 是 | SVG 关系图结构合法且节点数匹配 | 028_condition_graph.svg |
| module_self_test_all_passed | 是 | 内嵌自测 87/87 通过 | 028_self_test.json |
| data_origin_declared | 是 | 数据来源 RESEARCHER_INPUT | 028_conditions.json |
| no_blocking_schema_errors | 是 | error 级 schema 问题 0 条 | 028_verification.json |
| main_artifact_exists | 是 | 主产物 028_conditions.json 存在 | 028_condition_design/outputs/028_conditions.json |
| declared_artifacts_exist | 是 | 声明产物 14 个，实际存在 14 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_026', 'UPSTREAM_STEP_027'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 028_allocation.csv | 2912 | 8f58650bfd421726e738e2b174b74bf81e3773011d8b52fa8fe2d97f060892f6 |
| 028_allocation.jsonl | 12340 | e1a270c3dca30d208d6ecbd1d29343ff011d1ef1b4402d5ce20d5f416e0ca353 |
| 028_balance.json | 1066 | 229298f33b51136dcf45e73e8d3bf81bfc6f2bf725122c623d03116fef778569 |
| 028_condition_detail.json | 13086 | d9fea2598abc1189c40196f7dfa92f2f8152e00619461985229f5c759256314a |
| 028_condition_graph.dot | 762 | 695eea4e89776b9fe0ff76f3c76d773a11137955a6a76814b192da7a6e18e7de |
| 028_condition_graph.json | 1397 | 2b81131e6155a280a1e45b534799ac123134a2e9663a4a8fd208c3eecd7c980f |
| 028_condition_graph.svg | 1880 | 7c2e225da70a4f761dd2aee5e912df1c9d4cd94cefa8abf53fb7a9568f0d6dc0 |
| 028_condition_report.md | 12238 | b57d445736c6b5c0d5703286a6e66a55f3bec89dd2c29b41dae3fc382e215e2c |
| 028_conditions.csv | 1998 | 6a23b6c67f6abb5013fdd97c9c667ad53b8a448457a70125785c2549be8f111c |
| 028_conditions.json | 16423 | 1465fad4e68de604c8cb78bfcd003a316022f4b0398219a598050d42bebd8b80 |
| 028_metrics.json | 648 | 89eaf0eec29b943ae59388a7700ada560f7f1039eb265615cf06e22212ee3482 |
| 028_pairwise.csv | 513 | 4c26696976aeddb0271daaafeffdc701b6a9b34767da3a0f9ae6eeac2a880f90 |
| 028_self_test.json | 96260 | 72827c106878b3c1497f8c601a2c495fd102445b9066d93ece6c27a2a6d6fc81 |
| 028_verification.json | 1187 | 01cb6bd0e63f6f7bfe00f358d7816f49210c5c3887cf72e6f44a6af0858aa24d |
| _manifest.json | 2996 | bc69834bdfd6089a58dbcecdc110691fc3c51745c498bcdc0dbb1e456aefc7d2 |
| _result.json | 7178 | ebc84c23f0af11827b0eb72ff427a8e1d50ca9d25eb10b140a82bd60f0acbd35 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| adopted_conditions | 5 |
| all_five_types | True |
| block_size | 10 |
| chi_square | 0.0 |
| comparable_count | 5 |
| condition_count | 5 |
| confounder_binding_level | BOUND_TO_UPSTREAM_026 |
| conservation_ok | True |
| control_count | 2 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "028_input", "origin": "RESEARCHER_INPUT", "path": "inputs/028_input.json", "rows": 1, "sha256": "850d2a74d5cbf441fb7492978dd18901fd9049264225630b7a00396dec1fe3be"}, {"name": "upstream_026", "origin": "UPSTREAM_STEP_026", "path": "026_operationalization/outputs/026_variables.json", "rows": 1, "sha256": "5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10"}, {"name": "upstrea |
| design_coverage | 0.2777777777777778 |
| factor_count | 3 |
| graph_edge_count | 5 |
| graph_node_count | 5 |
| max_abs_deviation | 0.0 |
| mode | real |
| observed_sum | 120 |
| pair_count | 10 |
| schema_error_count | 0 |
| seed | 20261118 |
| self_test_passed | 87 |
| self_test_total | 87 |
| stratum_count | 2 |
| total_combinations | 18 |
| total_sample_size | 120 |
| upstream_026_status | present |
| upstream_027_status | present |
| within_tolerance | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 028_input | inputs/028_input.json | RESEARCHER_INPUT | 850d2a74d5cbf441fb7492978dd18901fd9049264225630b7a00396dec1fe3be |
| upstream_026 | 026_operationalization/outputs/026_variables.json | UPSTREAM_STEP_026 | 5792d978f105287f9beb9f577ee0a6b8513c6d0de453cce1e18adfbd2769fe10 |
| upstream_027 | 027_metric_definition/outputs/027_metrics.md | UPSTREAM_STEP_027 | edb0e46935045bf4a49f7ee0a93d224415ea10943ef814e68df41623c9b845d9 |

## 8. 复现命令

```bash
python -m research_agent run 28 --selftest
python 028_condition_design/s028_condition_design.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
