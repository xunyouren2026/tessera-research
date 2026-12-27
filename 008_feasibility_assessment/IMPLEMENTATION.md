# 008 feasibility_assessment · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 008/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 评估数据、算力、时间、伦理四维可行性 |
| 输入 | 006/007 + 资源清单 |
| 输出 | 可行性评分 + 风险 + 备选方案 |
| 产物路径 | outputs/008_feasibility.md |
| 验收标准 | 四维各有量化或明确判断；高风险项有替代路径；伦理涉及人/动物/敏感数据时触发合规清单 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`008_feasibility_assessment/s008_feasibility_assessment.py`
- 是否需人工参与：`否`
- 独立自测：`python 008_feasibility_assessment/s008_feasibility_assessment.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:56:22+00:00 |
| 结束(UTC) | 2026-12-27T04:56:23+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 四维评分、风险等级、合规清单、资源组合均由输入数值计算得到；程序不代写可行性结论，不代替伦理审批，不声称资源已落实 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| primary_artifact_name_matches_spec | 是 | 主产物名 008_feasibility.md 与规格一致 | 008_feasibility.md |
| primary_artifact_nonempty_markdown | 是 | 主 Markdown 存在且含四维/风险/合规章节 | 008_feasibility.md |
| four_dimensions_scored | 是 | 四维得分 [('data', 0.968889), ('compute', 0.82), ('time', 0.848684), ('ethics', 0.867895)] | 008_feasibility.json |
| weights_sum_to_one | 是 | 维度权重与各维指标权重均和为 1 | 008_feasibility.json |
| weighted_score_recomputable | 是 | 复算总体 0.882377 与存储 0.882377 一致 | 008_feasibility.json |
| indicator_normalization_recomputable | 是 | 每个指标归一化值可由原始值复算 | 008_dimension_scores.csv |
| risk_matrix_recomputable | 是 | 风险分与等级可复算，矩阵单元合计 6 | 008_risk_matrix.json |
| high_risk_have_alternatives | 是 | 高风险/临界风险 3 项均绑定替代路径 | 008_alternatives.json |
| alternative_closure_verified | 是 | 高风险闭环 3/3 | 008_alternatives.json |
| ethics_triggers_fired_when_flagged | 是 | 命中触发器 ['E01', 'E03', 'E07', 'E09'] | 008_ethics_checklist.json |
| compliance_checklist_bound_to_triggers | 是 | 合规清单 14 条覆盖 14 个规格条目 | 008_ethics_checklist.json |
| compliance_status_honest | 是 | 清单状态仅含已录证据/待补，未声称审批通过 | 008_ethics_checklist.json |
| resource_solution_feasible | 是 | 精确解通过独立可行性复核 | 008_resource_solution.json |
| resource_solution_value_le_upper_bound | 是 | 精确值 185.0 <= 上界 193.333333 | 008_resource_solution.json |
| exact_at_least_greedy | 是 | 精确 185.0 >= 贪心 185.0 | 008_resource_solution.json |
| self_test_all_passed | 是 | 内嵌自测 80/80 通过 | 008_self_test.json |
| csv_row_counts_match | 是 | 评分 CSV 5 行，风险 CSV 6 行 | 008_dimension_scores.csv |
| markdown_contains_all_dimensions | 是 | 报告含全部四维名称 | 008_feasibility.md |
| sensitivity_record_present_and_deterministic | 是 | 敏感性记录 8 条且可复算一致 | 008_sensitivity.json |
| structured_json_roundtrip | 是 | 结构化 JSON 可完整往返 | 008_feasibility.json |
| data_origin_declared | 是 | 产物声明数据来源 SYNTHETIC_SELFTEST | 008_feasibility.md |
| acceptance_criterion_restated | 是 | 主产物与结构化 JSON 回写原始验收标准 | 008_feasibility.md |
| main_artifact_exists | 是 | 主产物 008_feasibility.md 存在 | 008_feasibility_assessment/outputs/008_feasibility.md |
| declared_artifacts_exist | 是 | 声明产物 13 个，实际存在 13 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 22 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_006', 'UPSTREAM_STEP_007'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 008_alternatives.json | 2850 | 9b98f94a45f1d71ed847299f5d8904c7c4ccea0c7421a3fa276e58ee1340a657 |
| 008_dimension_scores.csv | 430 | ba7ce1f30c066be836229b420667446ce2e8b04c688cc5c3ab2573685b7076bb |
| 008_ethics_checklist.json | 12632 | 503cfdd9b09a0afd57c790a278b3b7df517d116b9e57ca73d094ce20d7ddcd8a |
| 008_feasibility.html | 1482 | 2dfad8ab19881c2669ff59e1ca611e2cdcfd553ccc58a086bc86bb167c88c16c |
| 008_feasibility.json | 34972 | 3f7c707dd613f8422fac6b4402dbc70282b91b0b2b37f45bf865d7c2abeb9740 |
| 008_feasibility.md | 8810 | b772eccd2c6696830fe250d71d7657b2a9deeda3420d7e71b1406404772e584c |
| 008_records.jsonl | 3410 | 53c1010a8b045169c29281a4957c96695761dfdd732c964aac97cc8a78052525 |
| 008_resource_solution.json | 2902 | f23d14df5b7aab01a5909b7fd926fddcdb312dffe12e0bb4bc0ffef56748f930 |
| 008_risk_matrix.json | 2961 | 9c8748428890d2a370e811b3e3ce8f7b34c537b764a44c011e90b682d4fa90a9 |
| 008_risk_register.csv | 281 | f174cf78b673c8242d119da70d5e8a173aae668fdca156edc9f9ec5dd143b9f0 |
| 008_self_test.json | 64623 | 2f84b7e20079aef68a78bd94486b0153ed36642546b962356fe3b3a929f36163 |
| 008_sensitivity.json | 2524 | 3bd52fdfb6d526698bd78b8568af8f3219794893f05e8d2ec2801596fc4b5f0d |
| 008_verification.json | 1614 | f0cc6b04ed8ad91026e8aa3521b7631bb43469a32e934b3afb1058edd22851b9 |
| _manifest.json | 2798 | 3d6ffbc40797a218cc2da4b9512c46953a3f8979bf8ede56e860076e961474e1 |
| _result.json | 7483 | 56ba7bcff48d8ce7111422884dd8dc03eb4163000604c1e35f20323d01c86cb1 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| checklist_count | 14 |
| closed_high_risk_count | 3 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "upstream_006", "origin": "UPSTREAM_STEP_006", "path": "006_research_question/outputs/006_research_question.md", "rows": 1, "sha256": "5ed08db2a2dd26dedcb7082eb569d05bdfdcaf07e9ea52a14bfad3dc6411c7a2"}, {"name": "upstream_007", "origin": "UPSTREAM_STEP_007", "path": "007_subquestions_hypotheses/outputs/007_hypotheses.json", "rows": 1, "sha256": "78ec9cff035bd920a4ab4c038d65599f3b84a778e7 |
| dimension_count | 4 |
| exact_value | 185.0 |
| fired_trigger_count | 4 |
| greedy_value | 185.0 |
| high_risk_count | 3 |
| indicator_count | 11 |
| mandatory_recorded | 10 |
| mode | selftest |
| overall_score | 0.882377 |
| overall_verdict | above_high_reference |
| risk_concentration | 0.370968 |
| risk_count | 6 |
| self_test_passed | 80 |
| self_test_total | 80 |
| sensitivity_flip_count | 0 |
| upper_bound | 193.333333 |
| upstream_probe | {"step006_present": true, "step007_present": true} |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| upstream_006 | 006_research_question/outputs/006_research_question.md | UPSTREAM_STEP_006 | 5ed08db2a2dd26dedcb7082eb569d05bdfdcaf07e9ea52a14bfad3dc6411c7a2 |
| upstream_007 | 007_subquestions_hypotheses/outputs/007_hypotheses.json | UPSTREAM_STEP_007 | 78ec9cff035bd920a4ab4c038d65599f3b84a778e74d0b74a3d2df4176b9b790 |
| 008_input | selftest_inputs/008_input.json | SYNTHETIC_SELFTEST | a0443b35c508c673c35cf9956f33a3ed52f9447b0b04cfac45a54ff71d580158 |

## 8. 复现命令

```bash
python -m research_agent run 8 --selftest
python 008_feasibility_assessment/s008_feasibility_assessment.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
