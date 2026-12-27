# 069 descriptive_stats · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 069/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 描述统计：准确率/召回率/拒答率/幻觉率 |
| 输入 | 057/058 |
| 输出 | 描述统计表 |
| 产物路径 | outputs/069_descriptive.csv |
| 验收标准 | 主指标+分布同报；样本量透明；不选择性报告子集 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`069_descriptive_stats/s069_descriptive_stats.py`
- 是否需人工参与：`否`
- 独立自测：`python 069_descriptive_stats/s069_descriptive_stats.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 逐观测实时计算描述统计；每个单元同报点估计与分布、逐行声明样本量、程序化比对输入与报告全集，不做选择性报告 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_csv_artifact_exists | 是 | 主产物 069_descriptive.csv 存在 | 069_descriptive.csv |
| csv_readable_by_stdlib | 是 | 读回 16 行，表头字段 40 个 | 069_descriptive.csv |
| csv_row_count_matches_units | 是 | CSV 行数 16 应等于报告单元数 16 | 069_descriptive.csv |
| point_and_distribution_co_reported_all_rows | 是 | 逐行核对点估计+28 项分布描述，缺失行数 0 | 069_descriptive.csv |
| distribution_fields_present_in_header | 是 | 分布描述字段 28 项均在表头 | 069_descriptive.csv |
| sample_size_conservation_all_rows | 是 | 逐行复算 N=有效N+缺失N，违规 0 行 | 069_descriptive.csv |
| sample_size_columns_present_and_positive | 是 | 每行列明 N/有效N/缺失数且有效N>0 | 069_descriptive.csv |
| no_hidden_input_cells | 是 | 输入单元 12 个，报告单元 12 个，被隐藏 0 个 | 069_verification.json |
| no_hidden_metrics_or_groups | 是 | 隐藏指标 0 个，隐藏分组 0 个 | 069_verification.json |
| reported_cells_equal_expected_no_selective_subset | 是 | 报告集合与输入全集严格相等（既无隐藏也无多报） | 069_verification.json |
| overall_unit_for_every_metric | 是 | 整体单元 4 个覆盖 4 个指标 | 069_descriptive.csv |
| by_group_unit_for_every_input_cell | 是 | 逐组单元 12 行 = 输入组合 12 个 | 069_descriptive.csv |
| bootstrap_ci_ordered_all_rows | 是 | 每行 bootstrap 均值置信区间下界 <= 上界 | 069_descriptive.csv |
| jarque_bera_finite_and_p_bounded | 是 | 每行 Jarque-Bera 统计量有限且 p 值在 [0,1] | 069_descriptive.csv |
| both_outlier_rules_reported_with_details | 是 | 1.5×IQR 与 3×MAD 两种规则均列计数与明细 | 069_descriptive.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 可重建为等价报告对象 | 069_descriptive.json |
| verification_declares_three_criteria | 是 | 核验记录逐条声明三条验收标准结论与原始验收文字 | 069_verification.json |
| markdown_report_contains_all_metrics_and_criterion | 是 | 分布报告包含全部指标名与原始验收标准文字 | 069_distribution_report.md |
| module_self_test_all_passed | 是 | 内嵌自测 104/104 通过 | 069_self_test.json |
| selftest_material_declared_synthetic | 是 | 自检模式输入显式声明 synthetic 与合成材料声明 | 069_verification.json |
| main_artifact_exists | 是 | 主产物 069_descriptive.csv 存在 | 069_descriptive_stats/outputs/069_descriptive.csv |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 069_descriptive.csv | 4548 | 2c8a77caca9a8e924ae0ea94d18b02221d557c874cfbe47ca47816906f43efb6 |
| 069_descriptive.json | 36195 | 92889de2f5765468e718ba0f808a2cb44ce3929eaa6bb2d0fb6b9138480681cf |
| 069_descriptive.jsonl | 22140 | 267888e18a23ae8f669d2ec086ce3e9187533e98858aa8760f9df1ac7a070a46 |
| 069_distribution_report.md | 10543 | 860aa827b3e1e3f378c653c1cce484120f07ca1d16dc49a5f42dd40ef1348791 |
| 069_self_test.json | 30093 | 60dedd34ef1ca9c10712e24bd2faff4ec87172375eed497bd0dc90926d5f4a0d |
| 069_verification.json | 5900 | 83193b1cf18c3aa5fd7d4848c1e9e7c63237f217202072212fe65b010731b439 |
| _manifest.json | 1338 | 27a3dae15b2db6c2bba9e46ee0bf36795b12e2ab686437fef232f36c50a7bf77 |
| _result.json | 6201 | 7c8a87b79a249e3b9f748fc8d1ada1c71977000d66858a80c1c96ca03aeb5171 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| completeness_passed | True |
| conservation_passed | True |
| coverage_passed | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "069_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/069_input.json", "rows": 1, "sha256": "91f93c917d69a34b7ee4c81eee239528e6373559d4ae1565c4fcc983ab362073"}] |
| distribution_fields_required | 28 |
| hidden_items_count | 0 |
| mode | selftest |
| n_by_group_units | 12 |
| n_expected_cells | 12 |
| n_overall_units | 4 |
| n_units | 16 |
| selftest_passed | 104 |
| selftest_total | 104 |
| total_iqr_outliers | 6 |
| total_mad_outliers | 7 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 069_input | selftest_inputs/069_input.json | SYNTHETIC_SELFTEST | 91f93c917d69a34b7ee4c81eee239528e6373559d4ae1565c4fcc983ab362073 |

## 8. 复现命令

```bash
python -m research_agent run 69 --selftest
python 069_descriptive_stats/s069_descriptive_stats.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
