# 061 sensitivity_study · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 061/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 敏感性实验：换参数/模型/提示词 |
| 输入 | 058 |
| 输出 | 敏感性结果 |
| 产物路径 | outputs/061_sensitivity.json |
| 验收标准 | 变更维度预先声明；每个变体报告主指标；稳健性可量化 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`061_sensitivity_study/s061_sensitivity_study.py`
- 是否需人工参与：`否`
- 独立自测：`python 061_sensitivity_study/s061_sensitivity_study.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 敏感性研究完成：声明维度 3 个，变体 27 个（守恒=True），主指标极差 0.454545，翻转变体 22 个；逐变体指标、稳健性量化、翻转清单与可复核重算均来自真实计算。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_structure_complete | 是 | 主产物含 26 个顶层键，必需键齐全 | 061_sensitivity.json |
| dimensions_predeclared_before_run | 是 | 声明-运行时间差 100800.0 秒，冻结指纹 341b8336f2b5 | 061_sensitivity.json |
| declaration_fields_complete | 是 | 3 条声明均含维度ID/参数路径/网格/边界/声明时间 | 061_sensitivity.json |
| declared_at_strictly_before_run | 是 | 从产物时间戳独立重算声明-运行差为正 | 061_sensitivity.json |
| freeze_fingerprint_recomputable | 是 | 由产物声明重算冻结指纹与主产物记录一致 | 061_verification.json |
| no_undeclared_runtime_dimensions | 是 | 运行期观察 2 条均在预声明集合内，变体参数路径均为已声明路径 | 061_verification.json |
| variant_enumeration_conserved | 是 | 期望 27 / 生成 27 / 唯一 27 | 061_sensitivity.json |
| cartesian_product_count_matches | 是 | 各维度网格长度乘积 27 等于期望变体数 | 061_sensitivity.json |
| variant_fingerprints_unique | 是 | 27/27 个变体指纹唯一 | 061_sensitivity.json |
| every_variant_reports_metric | 是 | 27 个变体均报告主指标值/差/相对变化/样本量/状态 | 061_sensitivity.json |
| metrics_recomputable_from_product | 是 | 仅依赖主产物重算全部变体指标，最大误差 0.00e+00 | 061_verification.json |
| robustness_quantified | 是 | 极差 0.4545454545454546 / 标准差 0.14014757759226476 / 变异系数 0.17562797698271151，最好 V016，最坏 V003 | 061_sensitivity.json |
| best_worst_consistent | 是 | 最好/最坏变体与逐变体主指标极值一致 | 061_sensitivity.json |
| flip_records_include_thresholds | 是 | 27 条翻转记录均附 pass_threshold/alpha/min_effect 阈值 | 061_sensitivity.json |
| flip_detection_consistent | 是 | 翻转变体 22 个，翻转率 0.8148148148148148 | 061_sensitivity.json |
| flip_uses_direction_or_significance | 是 | 每条翻转记录含方向/显著性/达标性三类判定 | 061_sensitivity.json |
| thresholds_nontrivial | 是 | 阈值 pass_threshold=0.82, alpha=0.05, min_effect=0.02 | 061_sensitivity.json |
| hash_chain_verified | 是 | 哈希链自校验与产物重算均通过，记录 27 条 | 061_verification.json |
| recomputation_verified | 是 | 独立第二遍重算的指标与链头与主产物一致 | 061_verification.json |
| variant_csv_row_count_matches | 是 | 逐变体 CSV 行数 27 等于变体数 27 | 061_variants.csv |
| run_record_jsonl_count_matches | 是 | 运行记录 JSONL 条数 27 等于哈希链记录数 | 061_variants.jsonl |
| robustness_report_complete | 是 | 稳健性报告含验收标准、冻结指纹、链头与翻转清单 | 061_robustness.md |
| module_self_test_all_passed | 是 | 内嵌自测 137/137 通过（要求 ≥40 且全过） | 061_self_test.json |
| data_provenance_declared | 是 | 主产物如实声明数据来源与合成标注 | 061_sensitivity.json |
| upstream_recorded_honestly | 是 | 上游 058 可用/不可用如实记录：True | 061_sensitivity.json |
| main_artifact_exists | 是 | 主产物 061_sensitivity.json 存在 | 061_sensitivity_study/outputs/061_sensitivity.json |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_058'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 061_robustness.md | 8652 | 79470ca671b3d25e2c07629d8d7929b659b8e8f3b951ae2cc32a36e5c7b7fb44 |
| 061_robustness_summary.csv | 320 | 1d9dff891b2d42bd8b78a652a3a42935f77f10f38dd35c56528cda3e2153b1ac |
| 061_self_test.json | 18785 | 31c810d94b6e1066498da2ac33a68639fab1162c1cf98bb1d6bccdcc6882f97d |
| 061_sensitivity.json | 62931 | 2cf9245419a80cc7c048978e8bf5d646c5024d94f4a6ee6964f510a60b6d385f |
| 061_variants.csv | 8287 | 8bbed37e990ad8efe51f152216e8fc22d46d59bbe9bc85816757005c7e18cb6a |
| 061_variants.jsonl | 10252 | b464d0b4d242c896e19a4041a0d722ca8e9a11fee8d25c20638678fad7dee998 |
| 061_verification.json | 2900 | b465a32ba2a0db8a9b73b82145052a30ccfbfbd688c346afe3137eee4e43ca01 |
| _manifest.json | 1535 | 55ae118665d68a1f4f0dd48ab1724c0af49f9f9582577485764d463a90b18035 |
| _result.json | 7933 | 91fb679306afde8cb7b8b3e8f3acfbc81f8f6b6db41cb62d2fc8d056bc1975d4 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| baseline_metric | 0.9318181818181818 |
| best_variant_id | V016 |
| chain_verified | True |
| data_origins | [{"name": "061_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/061_input.json", "rows": 1, "sha256": "83f392731dfe00c182b3a7a8f7a7d665a3eef82ef65ab5e80e65a504d86811b2"}, {"name": "upstream_058", "origin": "UPSTREAM_STEP_058", "path": "058_improved_full_run/outputs/058_improved_results.json", "rows": 1, "sha256": "a5275ad89af728fc9da5bbbc2866a50c4f947097e5814eb38a19626009317618"}] |
| expected_variants | 27 |
| flip_count | 22 |
| flip_rate | 0.8148148148148148 |
| freeze_fingerprint | 341b8336f2b53e09e7c7e832c63e9e3ef72ddf0717a2fc133b2539054eac80c2 |
| metric_cv | 0.17562797698271151 |
| metric_name | accuracy |
| metric_range | 0.4545454545454546 |
| metric_stdev | 0.14014757759226476 |
| mode | selftest |
| n_variants | 27 |
| predeclaration_gap_seconds | 100800.0 |
| recomputation_verified | True |
| self_test_passed | 137 |
| self_test_total | 137 |
| upstream_058_available | True |
| variant_conservation | True |
| worst_variant_id | V003 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 061_input | selftest_inputs/061_input.json | SYNTHETIC_SELFTEST | 83f392731dfe00c182b3a7a8f7a7d665a3eef82ef65ab5e80e65a504d86811b2 |
| upstream_058 | 058_improved_full_run/outputs/058_improved_results.json | UPSTREAM_STEP_058 | a5275ad89af728fc9da5bbbc2866a50c4f947097e5814eb38a19626009317618 |

## 8. 复现命令

```bash
python -m research_agent run 61 --selftest
python 061_sensitivity_study/s061_sensitivity_study.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
