# 072 sensitivity_analysis · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 072/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 换评估口径/子集，检验结论稳健性 |
| 输入 | 070 |
| 输出 | 稳健性报告 |
| 产物路径 | outputs/072_robustness.json |
| 验收标准 | 变体预先声明；robustness 量化；<1.0 时必须进局限性 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`072_sensitivity_analysis/s072_sensitivity_analysis.py`
- 是否需人工参与：`否`
- 独立自测：`python 072_sensitivity_analysis/s072_sensitivity_analysis.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:27+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 变体声明时间先于运行时间戳并冻结 SHA-256 指纹；主指标由评估集固定种子真实重算；robustness 量化与局限性议程闭环均基于产物 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_schema_complete | 是 | 主产物含 9/9 个必需字段，变体数 6 | 072_robustness.json |
| all_variants_predeclared_and_frozen | 是 | 6 条记录均匹配冻结声明且指纹可重算 | 072_variant_declarations.json |
| declarations_precede_run_timestamp | 是 | 6 条声明时间均严格早于 2026-11-15T09:00:00+00:00 | 072_variant_declarations.json |
| manifest_fingerprint_valid | 是 | 冻结清单 SHA-256 指纹合法且独立重算一致 | 072_variant_declarations.json |
| undeclared_variant_intercepted | 是 | 运行期未声明变体被守卫拦截并如实记录 | 072_verification.json |
| metrics_recomputed_from_artifact | 是 | 从产物独立重算 6 条，指标与三条件一致 | 072_variants.jsonl |
| robustness_formula_matches | 是 | robustness=0.500000 与 3/6 一致，离散度字段齐全 | 072_robustness.json |
| three_conclusion_conditions_per_variant | 是 | 6 条记录均含方向/显著性/阈值三条件比对 | 072_variants.csv |
| limitation_agenda_closed_per_flip | 是 | robustness<目标：3 个失败/翻转变体，议程 3 条，逐条核对通过 | 072_limitation_agenda.csv |
| hash_chain_valid | 是 | 逐变体哈希链 6 条，链头=清单指纹，独立重算一致 | 072_variants.jsonl |
| recompute_check_passed | 是 | 独立第二遍重算 6 条全部一致 | 072_verification.json |
| variant_csv_rows_match | 是 | CSV 6 行 = 变体数 6，表头齐全 | 072_variants.csv |
| variant_jsonl_structure | 是 | JSONL 含链头/链尾与 6 条逐变体记录 | 072_variants.jsonl |
| agenda_csv_rows_match | 是 | 局限性议程表 3 行 = 议程条目 3 | 072_limitation_agenda.csv |
| report_states_methodology_and_thresholds | 是 | 稳健性报告成文写明阈值、判定口径、robustness 定义与议程表 | 072_robustness_report.md |
| report_declares_data_origin | 是 | 报告如实声明数据来源（自检/研究者录入） | 072_robustness_report.md |
| upstream_cross_references_recorded | 是 | 交叉引用 3 个目标全部登记状态，未来步骤如实记为不可引用；可用 2/缺失 1 | 072_robustness.json |
| module_self_test_all_passed | 是 | 内嵌自测 132/132 通过 | 072_self_test.json |
| main_artifact_exists | 是 | 主产物 072_robustness.json 存在 | 072_sensitivity_analysis/outputs/072_robustness.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_061', 'UPSTREAM_STEP_067'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 072_limitation_agenda.csv | 1091 | 2ff36f4ce4d5f9ca62611565f62fe25ae2650dab1880ee59914eb69eaacf8ce0 |
| 072_robustness.json | 20798 | e4e79dd9bddd0dd43add006098e6eb9d49a41aef3b0244f536263b7a89af51cc |
| 072_robustness_report.md | 8498 | 73d7734e8bf95692c49c6c30a41b4649b38de420a33299576e94dfaaafa390f8 |
| 072_self_test.json | 23524 | 187f739483f6ffbd39edb4e1f2ea7173e5778d9821f857e857c440d53a5baabe |
| 072_variant_declarations.json | 1914 | 5bc65c9f9b15667246bb022eb8e02ad8ab7192251a9999c6390e994bbd626c81 |
| 072_variants.csv | 1738 | 352304c22ec62e19521d847e2336770d1501d9e8449e8011d23cdd7668085105 |
| 072_variants.jsonl | 5956 | 9ee2fd04dca8f25cdac552cd2d0e23a1e400f9118fb8bde6806efeca79d6ad19 |
| 072_verification.json | 2475 | 1fad5977e5db4330b157b7ad1011a6b8b49856775f4854a4b1bdb46d67c493d0 |
| _manifest.json | 1757 | 0bb04e87aa35c3fc6d1d21233b5180de07379369df97967a9829111ab5dda082 |
| _result.json | 6605 | c792985ebedc52585b3fe4225a298a81e7c7ab6e2011b9f2c8dc288d70120f84 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| agenda_entries | 3 |
| chain_ok | True |
| coverage_ok | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "072_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/072_input.json", "rows": 1, "sha256": "6a7786c2566f1e3c1c474c21a79eb2538f0958850e74c18d6a32622a561a1530"}, {"name": "upstream_061", "origin": "UPSTREAM_STEP_061", "path": "061_sensitivity_study/outputs/061_sensitivity.json", "rows": 1, "sha256": "2d5b20693b0fbbe0dc6fd84202541cc8cc8cd502f6e1aab96571d20d950d13c5"}, {"nam |
| flipped_variants | ["V03", "V04", "V05"] |
| limitations_required | True |
| mode | selftest |
| recompute_ok | True |
| robustness | 0.5 |
| self_test_passed | 132 |
| self_test_total | 132 |
| undeclared_intercept_blocked | True |
| upstream_available | 2 |
| upstream_unavailable | 1 |
| variant_kept | 3 |
| variant_total | 6 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 072_input | selftest_inputs/072_input.json | SYNTHETIC_SELFTEST | 6a7786c2566f1e3c1c474c21a79eb2538f0958850e74c18d6a32622a561a1530 |
| upstream_061 | 061_sensitivity_study/outputs/061_sensitivity.json | UPSTREAM_STEP_061 | 2d5b20693b0fbbe0dc6fd84202541cc8cc8cd502f6e1aab96571d20d950d13c5 |
| upstream_067 | 067_results_chapter/outputs/067_results_chapter.md | UPSTREAM_STEP_067 | bd4a002ced97d70626003f2069aafa0d30ff92a7f9d0cae6fabe3b358d618bd0 |

## 8. 复现命令

```bash
python -m research_agent run 72 --selftest
python 072_sensitivity_analysis/s072_sensitivity_analysis.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
