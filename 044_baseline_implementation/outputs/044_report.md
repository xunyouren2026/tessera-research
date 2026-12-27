# 步骤 044/100 · baseline_implementation 实现与验收报告

> 本报告由本次真实执行结果生成；数据、指标、哈希、断言均取自落盘产物，
> 不手写研究结论，不把格式校验说成已查证。

## 1. 步骤规格（来源 steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 044/100 |
| 职责 | 实现基线系统/基线方法 |
| 输入 | 028 条件矩阵 |
| 输出 | 基线代码 + 运行说明 |
| 产物路径 | outputs/044_baseline/ |
| 验收标准 | 基线独立成仓/目录；可一键运行；与改进实现无共享代码 |
| 是否人工步骤 | 否 |

## 2. 真实实现的基线算法

- 阶段一 FIT：固定种子分层划分 → 排序词表 → 类别词频/文档数统计 →
  拉普拉斯平滑计算 log 先验与 log 条件概率（多项式词频模型）。
- 阶段二 PREDICT：逐条按 log 打分取最大类别（确定性平局规则），
  softmax 输出置信分数与间隔，记录 id/期望/预测/是否正确/分数。
- 全部计算在 `044_baseline/baseline_cli.py` 中由标准库真实执行，
  本步骤通过 subprocess 运行该程序并对产物做字节级与哈希级复核。

## 3. 本次运行指标（来自产物）

| 指标 | 值 |
|---|---|
| 样本数 | 20 |
| 命中数 | 18 |
| 命中率 | 0.9 |
| 训练/测试条数 | 13/7 |
| 种子 | 4417 |
| 独立程序 predictions.json SHA-256 | 3a1a0e1cadf360510d223fe472020ddf1a3b5c8d85ddbdabca147f016de37de0 |
| 确定性复跑字节一致 | True |
| 046 改进实现产物是否检出 | True |
| 独立性校验状态 | checked_no_overlap |

## 4. 一键运行与复现

```bash
python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py
python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py --verify
```

## 5. 与改进实现无共享代码（静态校验）

| 项 | 值 |
|---|---|
| 基线目录文件数 | 11 |
| 046 目录文件数 | 18 |
| 哈希集合交叉数 | 0 |
| 入口脚本依赖模块 | argparse, csv, hashlib, io, json, math, pathlib, random, re, sys, unicodedata |
| 非标准库依赖 | 无 |
| 改进实现引用标记 | 无 |
| 结论 | checked_no_overlap |

046 产物缺失时如实记录为未检出，不伪造改进实现来满足校验。

## 6. 验收断言逐条结果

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
| module_self_test_all_passed | 否 | 内嵌自测 0/0 通过 | 044_self_test.json |

