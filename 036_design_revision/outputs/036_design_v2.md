# 036 设计修订 · v2 设计与变更影响面记录

> 项目：手性比例与方向对胶原基粘接材料搭接剪切粘接强度的影响
> 版本：v1 → v2
> 参考日期：2026-01-01
> 数据来源：RESEARCHER_INPUT
> 上游 035 可用：是（记录 7 条）
> 验收标准：每个失败点有「已解决/接受风险/变更设计」之一；变更影响面评估

本报告由程序依据输入材料结构化生成；失败点、处置决定、变更条目与依赖图均来自 `036_input`。程序不代写研究结论、不把本地格式校验说成已查证、不代替人工审批。

## 1. 输入失败点清单

| 失败点 id | 标题 | 关联组件 | 来源 | 严重度 | 观察日期 |
|---|---|---|---|---|---|
| FP-0001 | 演练样本 C05-01 输入校验失败（record_id 重复且 value 非数值） | proc.data_validation | pilot_run | medium | 2026-01-01 |
| DES-0002 | 028 每条件 24 例在 Cohen's d=0.5 规划下统计功效不足 | var.sample_size | power_analysis | high | 2026-01-01 |
| DES-0003 | 032 预标注 Cohen's kappa=0.6226 未达 target 0.7 | proc.annotation | annotation_dry_run | medium | 2026-01-01 |

## 2. 处置决策矩阵

三态说明：已解决 = 缺陷已修复并留痕；接受风险 = 保留原设计但附理由、证据引用与风险等级；变更设计 = 绑定具体变更条目与前后版本 diff。

| 失败点 | 标题 | 处置数 | 状态 | 中文标签 | 决策人 | 日期 | 证据引用 | 风险等级 | 变更条目数 | 一致性问题数 | 已覆盖 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FP-0001 | 演练样本 C05-01 输入校验失败（record_id 重复且 value 非数值） | 1 | resolved | 已解决 | 研究者自审（research_agent 代执行，非导师本人） | 2026-01-01 | 035_failure_point_log/outputs/035_failures.jsonl;034_pilot_experiment/outputs/034_pilot_logs/034_failures.json |  | 0 | 0 | 1 |
| DES-0002 | 028 每条件 24 例在 Cohen's d=0.5 规划下统计功效不足 | 1 | design_change | 变更设计 | 研究者自审（research_agent 代执行，非导师本人） | 2026-01-01 | 030_power_analysis/outputs/030_power.json |  | 1 | 0 | 1 |
| DES-0003 | 032 预标注 Cohen's kappa=0.6226 未达 target 0.7 | 1 | accepted_risk | 接受风险 | 研究者自审（research_agent 代执行，非导师本人） | 2026-01-01 | 032_interannotator_pilot/outputs/032_kappa.json;033_annotation_protocol_v2/outputs/033_protocol_v2.json | medium | 0 | 0 | 1 |

## 3. 三态状态机与处置覆盖率

- 失败点总数：3
- 已覆盖：3
- 处置覆盖率：1.000000
- 未覆盖失败点：（无）
- 缺失处置（0 个）：（无）
- 多重处置（>1 个）：（无）
- 未知状态：（无）
- 孤立处置（指向不存在的失败点）：（无）

| 状态 | 中文标签 | 处置数 |
|---|---|---|
| resolved | 已解决 | 1 |
| accepted_risk | 接受风险 | 1 |
| design_change | 变更设计 | 1 |

## 4. 决策一致性与元数据核验

未发现处置类型与附带字段不匹配、或决策人/日期/证据引用缺失的问题。

## 5. 变更条目与前后版本 diff

### 5.1 CH-SIZE-01 · 变量 · var.sample_size

- 关联失败点：`DES-0002`
- 版本：v1 → v2
- 决策人 / 日期 / 证据引用：`研究者自审（research_agent 代执行，非导师本人）` / `2026-01-01` / `030_power_analysis/outputs/030_power.json`
- 变更前：每条件 24 例（028 已验收：total_sample_size=120，5 条件 C01-C05 各 24 例，seed=20261118；主对比 C01(rac) vs C02(homo) 每组 24）
- 变更后：每条件 64 例（v2 规划：Cohen's d=0.5、alpha=0.05 双侧、target power=0.80 二分反解 n=64/组，achieved_power=0.80145956；主对比 n_total=128，若 5 条件全扩 total=320）
- 记录 SHA-256：`863544809404e0ffab57d48a507a2c1eadc9ad00a142c7828249393a292ff7e1`

```diff
- 每条件 24 例（028 已验收：total_sample_size=120，5 条件 C01-C05 各 24 例，seed=20261118；主对比 C01(rac) vs C02(homo) 每组 24）
+ 每条件 64 例（v2 规划：Cohen's d=0.5、alpha=0.05 双侧、target power=0.80 二分反解 n=64/组，achieved_power=0.80145956；主对比 n_total=128，若 5 条件全扩 total=320）
```

## 6. 变更影响面传播评估

依赖图为有向图，边方向表示「变更影响传播方向」。从每个变更条目的target 节点出发做 BFS，得到受影响节点集合与最短深度；同时以Kahn 拓扑排序与 DFS 三色标记做环检测。

- 变更源节点（已映射）：var.sample_size
- 未映射变更目标：（无）
- 可达节点数：4
- 受影响节点数（深度 > 0）：3
- 最大传播深度：2
- 环检测已执行：是；结果：未发现环；拓扑序覆盖 10/10 个节点

| 可达节点 | 最短深度 | 复核优先级 |
|---|---|---|
| var.sample_size | 0 | 0.933193 |
| stage.data_collection | 1 | 0.874928 |
| stage.stat_analysis | 1 | 0.874928 |
| stage.final_design | 2 | 0.788145 |

### 6.1 逐变更条目的影响闭包

| 条目 | 类型 | 目标 | 已映射 | 受影响节点数 | 该条目最大深度 |
|---|---|---|---|---|---|
| CH-SIZE-01 | 变量 | var.sample_size | 是 | 3 | 2 |

## 7. 版本指纹与变更日志

- 基线指纹（v1）：`dc26e84468705daa8cca750bf0f42d94f18d07f4986e9087bb7e03c3d6e7f92e`
- 结果指纹（v2）：`863544809404e0ffab57d48a507a2c1eadc9ad00a142c7828249393a292ff7e1`
- 变更条目数：1
- 变更日志哈希链摘要：`cebaa2ee4fa286f25a3180f4669e7e9557755567b4ee05ff882a2555212dcd0a`

变更日志逐条写入 `036_change_log.jsonl`，每条含前后版本 diff、决策字段与 SHA-256 链指针，可逐条重算校验。

## 8. 上游 035 与口径说明

- 上游 035 交叉核对：已按失败点标识与上游 035 记录交叉核对
- 匹配失败点：FP-0001；未在上游出现的失败点：DES-0002, DES-0003
- 三态处置（已解决 / 接受风险 / 变更设计）恰好其一；缺失或多重均判不合格，未覆盖的失败点在覆盖率表中显式列出。
- 「接受风险」须给出理由、证据引用与风险等级；「变更设计」须绑定变量/指标/条件/流程条目并给出前后版本 diff。
- 影响面由有向依赖图 BFS 计算，含环检测与拓扑序；环路径若存在会显式列出，不静默忽略。
- 自检模式使用明确标注 SYNTHETIC 的合成材料，产物不是科研结论。
- 程序只能把设计决策登记为待人工复核的结构化记录，不代替研究者审批。

## 9. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| all_failure_points_have_exactly_one_state | 是 | 恰好一个合法处置 3/3；缺失 0，多重 0，未知状态 0 | 036_verification.json |
| no_uncovered_failure_points | 是 | 未覆盖失败点 [] | 036_verification.json |
| coverage_ratio_is_complete | 是 | 处置覆盖率 1.000000 | 036_decisions.json |
| no_orphan_dispositions | 是 | 孤立处置 [] | 036_verification.json |
| all_disposition_states_in_enum | 是 | 状态枚举核对 3 项 | 036_verification.json |
| accepted_risk_fields_complete | 是 | 接受风险处置 1 条均含理由/证据引用/风险等级 | 036_verification.json |
| design_change_items_bound | 是 | 变更设计处置 1 条均绑定合法变更条目 | 036_verification.json |
| design_change_before_after_diff | 是 | 1 条变更均有前后差异与逐行 diff | 036_change_log.jsonl |
| change_kinds_are_valid | 是 | 变更类别集合 ['variable'] | 036_change_log.jsonl |
| decision_metadata_complete | 是 | 3 条处置的决策人/日期/证据引用校验 | 036_verification.json |
| all_decision_dates_parseable | 是 | 全部决策日期可由本地解析器还原为合法日历日期 | 036_decisions.json |
| decision_consistency_no_issues | 是 | 一致性问题 0 条 | 036_verification.json |
| decision_metadata_no_issues | 是 | 元数据问题 0 条 | 036_verification.json |
| impact_bfs_depths_recompute | 是 | 影响面 BFS 深度可复算一致 | 036_impact.json |
| impact_affected_nonempty | 是 | 受影响节点 3 个 | 036_impact.json |
| impact_max_depth_bounded | 是 | 最大传播深度 2 ≤ 配置上限 12 | 036_impact.json |
| cycle_detection_performed_and_consistent | 是 | 环检测已执行；has_cycle=False，环路径数=0 | 036_impact.json |
| topological_order_covers_acyclic_graph | 是 | 拓扑序覆盖 10/10 节点 | 036_impact.json |
| change_targets_all_mapped | 是 | 未映射变更目标 [] | 036_impact.json |
| version_fingerprint_recompute | 是 | v1 基线指纹可由当前设计状态重算一致 | 036_version.json |
| change_log_hash_chain_valid | 是 | 变更日志 1 条哈希链逐条复核 | 036_change_log.jsonl |
| change_log_jsonl_readback | 是 | JSONL 读回 1 条，应等于 1 | 036_change_log.jsonl |
| decision_matrix_csv_row_count | 是 | CSV 行数 3 应等于失败点数 3 | 036_decision_matrix.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 中的数据集可完整往返还原 | 036_decisions.json |
| markdown_contains_acceptance_criterion | 是 | 主产物回写原始验收标准，便于人工复核 | 036_design_v2.md |
| markdown_declares_data_origin | 是 | 主产物声明数据来源 RESEARCHER_INPUT | 036_design_v2.md |
| markdown_lists_uncovered_failure_points | 是 | 主产物显式列出未覆盖失败点栏目 | 036_design_v2.md |
| module_self_test_all_passed | 是 | 内嵌自测 121/121 通过 | 036_self_test.json |
| upstream_availability_recorded_honestly | 是 | 上游 035 可用性与交叉核对记录一致：True | 036_verification.json |

