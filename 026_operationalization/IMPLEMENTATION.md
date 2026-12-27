# 026 operationalization · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 026/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 明确自变量/因变量/控制变量/评估指标 |
| 输入 | 007 假设 |
| 输出 | 变量表（角色+测量方式+控制策略） |
| 产物路径 | outputs/026_variables.json |
| 验收标准 | IV/DV/控制/混杂四类齐全；每个变量有可操作测量定义 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`026_operationalization/s026_operationalization.py`
- 是否需人工参与：`否`
- 独立自测：`python 026_operationalization/s026_operationalization.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:02+00:00 |
| 结束(UTC) | 2026-12-27T05:01:02+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 变量、测量方式、控制策略与因果方向均来自输入材料；程序只做结构化、量纲/层级/操作性/共线/因果绑定校验与验收，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_is_valid_json | 是 | 主产物 026_variables.json 存在且 artifact 字段与规格一致 | 026_variables.json |
| four_role_classes_complete | 是 | 四类计数 {'IV': 3, 'DV': 2, 'CONTROL': 2, 'CONFOUNDER': 2}，缺失 [] | 026_variables.json |
| all_variable_ids_unique_and_valid | 是 | 重复 []，非法 [] | 026_variables.csv |
| every_variable_operationally_defined | 是 | 操作性定义合格 9/9，四要素 ['method', 'unit', 'source', 'timepoint'] | 026_variables.csv |
| no_iv_dv_role_conflict | 是 | 角色冲突 0 处 | 026_verification.json |
| dimension_consistency_all_pass | 是 | 量纲一致 9/9，问题 0 条 | 026_dimension_checks.json |
| unit_conversion_1h_equals_3600s | 是 | 从单位换算表复算 1 h -> s 应为 3600 | 026_unit_conversions.csv |
| causal_graph_valid_and_acyclic | 是 | 因果边校验问题 0 条，有环 False | 026_causal_graph.json |
| all_confounders_bound_to_iv_dv | 是 | 已绑定 ['V08', 'V09'] / 需绑定 ['V08', 'V09'] | 026_causal_graph.json |
| declared_operations_within_levels | 是 | 允许 8/8 条，越界 0 条 | 026_operations_check.json |
| collinearity_matrix_complete | 是 | 变量对 36/36，命中 5 对 | 026_collinearity.json |
| metric_bridge_complete_for_027 | 是 | 桥接记录 9/9，主指标标记 1 条 | 026_metric_bridge.json |
| structured_json_roundtrip | 是 | 主产物 dataset 反序列化后与写入内容一致 | 026_variables.json |
| variables_csv_row_count_matches | 是 | CSV 行数 9 应等于变量数 9 | 026_variables.csv |
| markdown_contains_all_variables_and_criteria | 是 | 报告含全部变量 ID、原始验收标准与数据来源声明 | 026_variables.md |
| no_blocking_schema_errors | 是 | 阻塞错误 0 条 | 026_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 115/115 通过 | 026_self_test.json |
| main_artifact_exists | 是 | 主产物 026_variables.json 存在 | 026_operationalization/outputs/026_variables.json |
| declared_artifacts_exist | 是 | 声明产物 13 个，实际存在 13 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 026_causal_graph.json | 3174 | 10587900df6d89ee64b30ae99c90fadd1f5d56f2160c59ed7aafaef3a756d945 |
| 026_collinearity.json | 10843 | 330b656fde6ea1abdda2c4990cf6792bc7eebf1d700201db93479f75350ca771 |
| 026_dimension_checks.json | 1899 | 56c95a4c615284f27b8aaf0a1379fd026ea29d12c6aa9193e9500095fb3d82a2 |
| 026_metric_bridge.csv | 2097 | 60cf9d78a773509ce57a20d44cfe444a0bfa3972ff34591591859c9d6bf1085c |
| 026_metric_bridge.json | 5904 | e7f13c6bd7ecb96a33b4b2f6c8b065d413c7108341191417ffcbbf408256b7a8 |
| 026_operations_check.json | 2424 | 2160a09fdcf151b4c5174bc571165d17354afd105a9c2a204bc89800a65cb979 |
| 026_self_test.json | 57656 | 4c194739fcbe5d38fe11404ddaa9b658dca981bdc42f8ea68f36d0d45b620c32 |
| 026_unit_conversions.csv | 1074 | 6cdc0e72f4338d421d6d45abc26b98c792266a80e5243d84424272dbbdd38a38 |
| 026_unit_conversions.json | 9590 | 7c3fe97dfe1cabb691ebbdfb3ac23fe2fbe58760a6c9d454e052b19084bd7246 |
| 026_variables.csv | 3693 | eb15e72c840ba611f3a4d2f16396fcea5bcbb9a1c76b0d0a98ecfa6b772575f6 |
| 026_variables.json | 56924 | 19060345fac2e552e5178323f65933f6315c361bd10e2a995ca8d8b7ee48f298 |
| 026_variables.md | 13404 | 49f049293fb2f02425f45a11aeffe0e3c81009f8a59ed32a85b92147644a5b26 |
| 026_verification.json | 1878 | cc882e111982bed21472a0d2aed38eefa1f1c7727b48adbfd4ef77d8916ad394 |
| _manifest.json | 2804 | 9fd0445513f4ae3c8ef0861ad112c2a131ee3bf94c9a2287f841588b5dde5b8b |
| _result.json | 5731 | f180ef05fb91c62d87093b1ce939c9e117485d80fff65039dded1a5a6e6363e3 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocking_error_count | 0 |
| causal_edge_count | 4 |
| collinearity_flagged | 5 |
| collinearity_pair_count | 36 |
| confounder_binding_count | 2 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "026_input", "origin": "RESEARCHER_INPUT", "path": "inputs/026_input.json", "rows": 1, "sha256": "2aa7b27a3a9646cbd3fb1e0303ccf9bdc56346f765dbec1db1a38022f89cb0cd"}] |
| metric_bridge_count | 9 |
| mode | real |
| operational_count | 9 |
| role_counts | {"CONFOUNDER": 2, "CONTROL": 2, "DV": 2, "IV": 3} |
| self_test_passed | 115 |
| self_test_total | 115 |
| unit_count | 26 |
| variable_count | 9 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 026_input | inputs/026_input.json | RESEARCHER_INPUT | 2aa7b27a3a9646cbd3fb1e0303ccf9bdc56346f765dbec1db1a38022f89cb0cd |

## 8. 复现命令

```bash
python -m research_agent run 26 --selftest
python 026_operationalization/s026_operationalization.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
