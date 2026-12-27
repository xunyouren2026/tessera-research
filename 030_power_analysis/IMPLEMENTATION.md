# 030 power_analysis · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 030/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 估算样本量/统计功效 |
| 输入 | 027 指标 + 预期效应量 |
| 输出 | 样本量计算报告 |
| 产物路径 | outputs/030_power.md |
| 验收标准 | 报告 alpha/power/效应量来源；标注近似方法；结论=所需最小样本量 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`030_power_analysis/s030_power_analysis.py`
- 是否需人工参与：`是`
- 独立自测：`python 030_power_analysis/s030_power_analysis.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:36:00+00:00 |
| 结束(UTC) | 2026-12-27T04:37:20+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 功效由内联数值内核真实计算；所需最小样本量由二分法对功效函数反解得到；每处近似方法与误差来源已在报告逐条标注，结论数值未在代码或产物中写死。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| report_has_min_sample_conclusion | 是 | 报告结论句含最小样本量 n=64 | 030_power.md |
| report_declares_alpha_power_effect_source | 是 | 报告回写 alpha、目标功效与效应量来源类别/引用 | 030_power.md |
| min_n_power_meets_target_from_function | 是 | 复算 power(n*)=0.80145956 >= 目标 0.8 | 030_power.json |
| min_n_is_minimal | 是 | power(n*-1)=0.79516834 < 目标 0.8 | 030_power.json |
| power_monotonicity_verified | 是 | 单调性抽样 15 点，二分收敛=True | 030_verification.json |
| approximation_notes_listed | 是 | 近似方法标注 11 条，均在报告逐条列出 | 030_power.md |
| power_methods_compared | 是 | 精确积分-级数差=1.72e-13 | 030_verification.json |
| sensitivity_matrix_shape | 是 | 敏感性 9 格 = 3x3，CSV 9 行 | 030_sensitivity.csv |
| structured_json_roundtrip | 是 | PowerDataset JSON 往返一致且结论 n 与反解结果一致 | 030_power.json |
| effect_source_traceable | 是 | 效应量来源 domain_convention:PLAN030-COHEN-D-MEDIUM (规划假设（planning assumption，非实测数据）：采用 Cohen 中等效应约定 Cohen's d=0.5，用于 028 的 C01(rac) 与 C02(homo) 两独立条件在 026 主指标 V04 搭接剪切粘接强度(kPa) 上的双样本比较，对应 027 预注册冻结主指标 M01=tau_homo/tau_rac 的手性主效应方向。本课题尚无预实验或实测样本，故不采用 literature/pilot 来源，也不从 027 的示例代入值反推效应量；敏感性矩阵以 0.75/1.0/1.25 缩放覆盖 d=0.375~0.625 的不确定性。) | 030_power.json |
| power_curve_csv_row_count | 是 | 功效曲线采样 12 点，CSV 12 行 | 030_power_curve.csv |
| module_self_test_all_passed | 是 | 内嵌自测 107/107 通过 | 030_self_test.json |
| report_states_acceptance_criterion | 是 | 报告回写 steps_data.py 的原始验收标准 | 030_power.md |
| no_nonfinite_numbers | 是 | 校验 28 个计算数值均有限 | 030_power.json |
| conclusion_equals_bisection_upper | 是 | 二分终值 hi=64 与结论 n 一致 | 030_verification.json |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 030_power.md |
| main_artifact_exists | 是 | 主产物 030_power.md 存在 | 030_power_analysis/outputs/030_power.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 030_power.json | 12938 | b093355112191b01fb2a5b2e1d7e76e9edf42d3d86bb9f84ed096596003dfd4f |
| 030_power.md | 13172 | c7db52f071cf80626be82d91695c136fcb813bca77d6a286a19568bdf19d974e |
| 030_power_curve.csv | 284 | 97882cddad79fcec1a3cc795445429049c8a62337813307653aced33cbfea969 |
| 030_self_test.json | 13548 | 54a988934b562334dfd3b4a93ff2978f930a5dee04374d3038031886a760c59b |
| 030_sensitivity.csv | 316 | bdd948a4e2b810a88f4171fabcdc2e52bd1eb8e64df07cd389b6c294d2577a8b |
| 030_verification.json | 6179 | ad76be41ef80e78475ccea5011c9a0e5ec07c5c215223e073b374fbd330ffb93 |
| _manifest.json | 1313 | 22670317373d37b8b10f501a3931a3598229b1728ea9f1ac2aa82fa7f8dc9d0b |
| _result.json | 5978 | 83475c3ca18ed6745445646b39058bf376804a4f934d98f4cf5513ed0caa6742 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| achieved_power | 0.80145956 |
| alpha | 0.05 |
| approximation_note_count | 11 |
| critical_value | 1.9789706 |
| curve_points | 12 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "030_input", "origin": "RESEARCHER_INPUT", "path": "inputs/030_input.json", "rows": 1, "sha256": "86e5ebce54e9cf5a2d96cfdb48c12cfdff3ef7ca61cf14ea21213473e4836b3c"}] |
| degrees_of_freedom | 126.0 |
| effect_kind | d |
| effect_source_kind | domain_convention |
| effect_source_ref | PLAN030-COHEN-D-MEDIUM |
| effect_value | 0.5 |
| method | exact_series |
| method_diff_normal_vs_series | 0.00597086 |
| min_n_per_group | 64 |
| mode | real |
| n_total | 128 |
| noncentrality | 2.82842712 |
| self_test_passed | 107 |
| self_test_total | 107 |
| sensitivity_cells | 9 |
| sides | 2 |
| target_power | 0.8 |
| test_type | two_sample_t |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 030_input | inputs/030_input.json | RESEARCHER_INPUT | 86e5ebce54e9cf5a2d96cfdb48c12cfdff3ef7ca61cf14ea21213473e4836b3c |

## 8. 复现命令

```bash
python -m research_agent run 30 --selftest
python 030_power_analysis/s030_power_analysis.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
