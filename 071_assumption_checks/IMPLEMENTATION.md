# 071 assumption_checks · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 071/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 检查独立性、样本量、多重比较校正 |
| 输入 | 070 |
| 输出 | 前提检查报告 |
| 产物路径 | outputs/071_assumptions.json |
| 验收标准 | 每条检验的前提有检查结论；不满足时换方法并说明 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`071_assumption_checks/s071_assumption_checks.py`
- 是否需人工参与：`否`
- 独立自测：`python 071_assumption_checks/s071_assumption_checks.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 前提矩阵逐条给出结论；violated 前提已给出替代方法、理由及是否改用的闭环记录 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_parses | 是 | 主产物 071_assumptions.json 解析为步骤 71 报告 | 071_assumptions.json |
| every_test_has_full_premise_set | 是 | 2 条检验，每条 5 类前提齐全 | 071_assumptions.json |
| every_premise_has_conclusion_method_and_evidence | 是 | 10 个前提均有结论/方法/统计量或判据 | 071_assumptions.json |
| normality_computed_by_jarque_bera | 是 | 2 个正态性前提均由 JB 给出卡方 p | 071_assumptions.json |
| homogeneity_levene_f_sf_recomputed | 是 | 逐检验复算 2 条 Levene W/p 与 F 分布 SF 一致，自由度有效（汇总 W=0.867383512544803） | 071_assumptions.json |
| independence_runs_recomputed | 是 | 游程 R=10 z=1.816590212458495 p 与正态近似复算一致 | 071_assumptions.json |
| outliers_iqr_and_mad_rules | 是 | 诊断明细同时含 IQR 规则与 MAD 规则 | 071_diagnostics.jsonl |
| sample_size_and_df_validated | 是 | 所需每组 63，残差自由度 14 为正 | 071_assumptions.json |
| every_violated_premise_has_substitution | 是 | 5 个 violated 前提均在替代表中有记录 | 071_assumptions.json |
| substitution_records_closed_loop | 是 | 5 条替代记录均含建议/理由/是否改用/结果方法 | 071_assumptions.json |
| substitution_map_recomputable | 是 | 映射表 8 条规则字段齐全，SHA-256 复算一致 | 071_assumptions.json |
| premise_matrix_shape | 是 | 前提矩阵 2 行 × 5 列，单元格无缺 | 071_premise_matrix.json |
| multiformat_artifacts_parse | 是 | CSV/JSONL/Markdown 均可被标准解析器读回且内容完整 | 071_premise_matrix.csv |
| ks_approximation_declared | 是 | KS 近似方法与适用边界在主产物中显式标注 | 071_assumptions.json |
| upstream_and_provenance_recorded | 是 | 上游 070 可用=True，登记检验 5 个，关联网 2 条，data_origin=SYNTHETIC_SELFTEST | 071_assumptions.json |
| holm_correction_valid | 是 | Holm 校正 5 个 p 值均合法 | 071_assumptions.json |
| self_test_all_passed | 是 | 内嵌自测 116/116 通过 | 071_self_test.json |
| main_artifact_exists | 是 | 主产物 071_assumptions.json 存在 | 071_assumption_checks/outputs/071_assumptions.json |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_070'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 071_assumptions.json | 25196 | 050369afe5b42af33dc696d5e2709dbcb3243ed7292c2cab593990ee72b4c6c3 |
| 071_assumptions.md | 8417 | b2d293113ed9c2eac491a69618431b377abfae37c1053cd55972db1912444507 |
| 071_diagnostics.jsonl | 6004 | 4fb1eff58c9dfa3294b8efb036c35d70c641daa64e8890d68c1afcb7b7a574b3 |
| 071_premise_matrix.csv | 2621 | c57bae789ce3a56ed7019a805c24b1d028bdd0587c5bb1ee2b237992278e9675 |
| 071_premise_matrix.json | 3345 | f3f73cde48918ba4c5644585533d531db70b429ba2bb371f7e69514c6051a612 |
| 071_self_test.json | 74935 | 993185021699431f613f3e45194d6f4287299f9549af2b27753205c816fb3bdc |
| 071_substitutions.csv | 1687 | ee8535eace70bec8b0c28a60c5e45ccfc1abcd974f500a5531defd05b992c705 |
| 071_substitutions.jsonl | 2367 | a3b50f4dd2174f32efd4e8caf8705d983e9d449e4246974a9c387c0cef496f85 |
| 071_verification.json | 1260 | ed9bcd5e5f14bc3088a744c116bb6338bbf8ba3b3fcb7f4785296bb902f086df |
| _manifest.json | 1962 | ed4e64af4407b7dc73bf0ed6b6d63e652b8f20d5be5633568730d359e05cb425 |
| _result.json | 5812 | 11459ced15230af948136015ecd1d91f4adca85c6a64565bfd1dd72e2cdce249 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "071_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/071_input.json", "rows": 1, "sha256": "ede76d1d60af79f40a3c5357b860cadaffa84fd96fe7028df16a10cf61740250"}, {"name": "upstream_070", "origin": "UPSTREAM_STEP_070", "path": "070_hypothesis_testing/outputs/070_tests.json", "rows": 1, "sha256": "6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed"}] |
| mode | selftest |
| n_applied | 2 |
| n_premise_cells | 10 |
| n_substitutions | 5 |
| n_tests | 2 |
| n_violated | 5 |
| self_test_passed | 116 |
| self_test_total | 116 |
| upstream_070_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 071_input | selftest_inputs/071_input.json | SYNTHETIC_SELFTEST | ede76d1d60af79f40a3c5357b860cadaffa84fd96fe7028df16a10cf61740250 |
| upstream_070 | 070_hypothesis_testing/outputs/070_tests.json | UPSTREAM_STEP_070 | 6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed |

## 8. 复现命令

```bash
python -m research_agent run 71 --selftest
python 071_assumption_checks/s071_assumption_checks.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
