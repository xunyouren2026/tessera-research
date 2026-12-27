# 044 baseline_implementation · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 044/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 实现基线系统/基线方法 |
| 输入 | 028 条件矩阵 |
| 输出 | 基线代码 + 运行说明 |
| 产物路径 | outputs/044_baseline/ |
| 验收标准 | 基线独立成仓/目录；可一键运行；与改进实现无共享代码 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`044_baseline_implementation/s044_baseline_implementation.py`
- 是否需人工参与：`否`
- 独立自测：`python 044_baseline_implementation/s044_baseline_implementation.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:50+00:00 |
| 结束(UTC) | 2026-12-27T04:37:50+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 基线算法在 044_baseline/ 内由独立入口脚本真实拟合与逐条预测；程序化校验确定性复跑字节一致、目录 _index.json 哈希一致、与 046 改进实现无共享代码（缺失如实记录）。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| baseline_dir_is_independent_directory | 是 | 独立目录 044_baseline 存在=True | 044_baseline |
| baseline_dir_has_multiple_real_files | 是 | 目录内真实文件 11 个：['README.md', '_index.json', 'baseline_cli.py', 'model.json', 'params.json', 'predictions.csv'] | 044_baseline/_index.json |
| baseline_dir_has_entry_script | 是 | 独立入口脚本 baseline_cli.py 存在 | 044_baseline/baseline_cli.py |
| baseline_dir_has_params_and_output | 是 | 独立参数与逐条预测输出均在目录内 | 044_baseline/predictions.json |
| index_json_hashes_recompute_correctly | 是 | _index.json 登记 10 个文件，重算哈希一致=True | 044_baseline/_index.json |
| index_json_lists_all_directory_files | 是 | 清单覆盖 10 个文件 / 实际 10 个，含 _index.json=True | 044_baseline/_index.json |
| predictions_record_count_matches_input | 是 | 逐条预测 20 条 / 输入样本 20 条 | 044_baseline/predictions.json |
| every_prediction_has_full_fields | 是 | 每条记录含 id/期望/预测/是否正确/分数/间隔/log分数/词项/划分 | 044_baseline/predictions.json |
| correct_flag_matches_expected_vs_predicted | 是 | correct 字段与 expected==predicted 一致 | 044_baseline/predictions.json |
| predicted_labels_within_allowed_set | 是 | 全部预测类别在允许标签集合内 | 044_baseline/params.json |
| prediction_scores_bounded | 是 | 逐条置信分数均在 [0,1] | 044_baseline/predictions.json |
| predictions_recompute_from_fitted_model | 是 | 由 model.json 独立复算的预测/分数/间隔/log分数与落盘逐条一致 | 044_baseline/model.json |
| fitted_model_structure_consistent | 是 | 词表排序、log 概率键、类别集合自洽 | 044_baseline/model.json |
| csv_render_row_count_matches | 是 | CSV 行数 20 / 记录 20 | 044_baseline/predictions.csv |
| jsonl_render_parseable | 是 | JSONL 解析记录 20 条 | 044_baseline/predictions.jsonl |
| markdown_render_contains_all_ids | 是 | Markdown 渲染包含全部记录 id | 044_baseline/predictions.md |
| version_fingerprint_code_sha256_matches | 是 | 版本指纹登记算法/版本/种子及代码 SHA-256，且代码哈希可复算 | 044_baseline/version_fingerprint.json |
| version_fingerprint_predictions_sha256_matches | 是 | 版本指纹的 predictions_sha256 与确定性复跑哈希一致 | 044_baseline/version_fingerprint.json |
| determinism_rerun_byte_identical | 是 | 两次运行 SHA-256 一致=True | 044_determinism.json |
| single_command_verify_returncode_zero | 是 | --verify rc=0 且回报哈希一致 | 044_determinism.json |
| no_shared_code_with_improved_implementation | 是 | 046 存在=True，状态=checked_no_overlap，哈希交叉=0，非标准库依赖=0 | 044_independence.json |
| entry_script_dependencies_stdlib_only | 是 | 独立入口脚本仅依赖标准库且不含改进实现引用 | 044_baseline/baseline_cli.py |
| baseline_dir_disjoint_from_046_by_hash | 是 | 存在 046 产物时文件哈希集合无交叉；缺失时如实记录未检出 | 044_independence.json |
| entry_script_is_valid_python | 是 | 独立入口脚本源码可被 compile() 接受 | 044_baseline/baseline_cli.py |
| module_self_test_all_passed | 是 | 内嵌自测 69/69 通过 | 044_self_test.json |
| main_artifact_exists | 是 | 主产物 044_baseline 存在 | 044_baseline_implementation/outputs/044_baseline |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 11 |  |
| declared_artifacts_exist | 是 | 声明产物 16 个，实际存在 16 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_028'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 044_baseline/_index.json | 1677 | 0507cdf1c50ada99165cccf4c5d1fa679b33ca5a6cccbc34dc4d57339fb88d13 |
| 044_baseline/baseline_cli.py | 11676 | e4bc850201cce1f5a73df968b34e45f369f0038b4a7be21796b92b803b84c6e5 |
| 044_baseline/params.json | 252 | 4b8e35864c25c24d11e7505a62adc442c68387da4a13f8f3e2b417d3f7c2cc22 |
| 044_baseline/README.md | 1593 | 20c31705b76949c36586046bc03145ee702428ba62c7e532485b14e8ce6d3687 |
| 044_baseline/samples.json | 4323 | 96a4882200aa7350b85f57d04cc168cf970abbeae56f18b9b98f3e060c231f9c |
| 044_determinism.json | 389 | 9610c2b86f0fc1bd120c979b3ad5535d59d01e0dc332f7ccdf27bfbf9f75dd1f |
| 044_independence.json | 2704 | f3bde2eed14cce9117647cdddb37b82c12f301de57228a68b1d9eac31522134c |
| 044_report.md | 5631 | 9e85034a8abb27113c64f75cd539ee66903b07eb59ac703fbb94a8ddfc7bf38e |
| 044_self_test.json | 23753 | a19bb0fcd4d222e14c6a4d19b14c7e76c2e4850c8c81bfa43ad674dfa05d31c2 |
| 044_verification.json | 2177 | b40d2b4e0c7ea07acc97ee87ad222868e7c5c894c4d64806d3cd8ec9595571ca |
| _manifest.json | 2178 | 4bab56f15c934e16a90c1877cd1220e01bc9e8aed13995dc35ff2854ed96072b |
| _result.json | 8389 | 5d631f6d6f6838e43157fc737a9f6eeadcc69b3af59a68c79d5659897b470305 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| correct_rate | 0.9 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "044_input", "origin": "RESEARCHER_INPUT", "path": "inputs/044_input.json", "rows": 1, "sha256": "c9f7bf3dde0cfd3d629ca0bbc5de34043d46bfc5c852ba2114e14c0802c38373"}, {"name": "upstream_028", "origin": "UPSTREAM_STEP_028", "path": "028_condition_design/outputs/028_conditions.json", "rows": 1, "sha256": "dd7f80fa564ddab73469441f8a91768d30c98cf55aebc46b301eb5f2a314781e"}] |
| determinism_byte_identical | True |
| determinism_sha256 | 3a1a0e1cadf360510d223fe472020ddf1a3b5c8d85ddbdabca147f016de37de0 |
| improved_046_exists | True |
| independence_status | checked_no_overlap |
| mode | real |
| n_correct | 18 |
| n_samples | 20 |
| n_test | 7 |
| n_train | 13 |
| self_test_passed | 69 |
| self_test_total | 69 |
| shared_hash_count | 0 |
| upstream_028_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 044_input | inputs/044_input.json | RESEARCHER_INPUT | c9f7bf3dde0cfd3d629ca0bbc5de34043d46bfc5c852ba2114e14c0802c38373 |
| upstream_028 | 028_condition_design/outputs/028_conditions.json | UPSTREAM_STEP_028 | dd7f80fa564ddab73469441f8a91768d30c98cf55aebc46b301eb5f2a314781e |

## 8. 复现命令

```bash
python -m research_agent run 44 --selftest
python 044_baseline_implementation/s044_baseline_implementation.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
