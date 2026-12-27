# 046 improved_implementation · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 046/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 实现改进系统/改进方法 |
| 输入 | 044 基线 + 036 设计 |
| 输出 | 改进代码 + 与基线差异说明 |
| 产物路径 | outputs/046_improved/ |
| 验收标准 | 差异点逐条列出并对应研究问题；不允许未声明的额外改进混入 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`046_improved_implementation/s046_improved_implementation.py`
- 是否需人工参与：`否`
- 独立自测：`python 046_improved_implementation/s046_improved_implementation.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:51+00:00 |
| 结束(UTC) | 2026-12-27T04:37:54+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 改进算法在 046_improved/ 内由独立入口脚本真实两阶段拟合与逐条预测；差异点逐条绑定研究问题，未声明改进由程序化参数/代码路径 diff 显式拦截；与 044 基线文件哈希及模块依赖零交叉（缺失如实记录），确定性重跑字节一致。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| improved_dir_is_directory | 是 | 目录型产物 046_improved 存在=True | 046_improved |
| improved_dir_has_multiple_real_files | 是 | 目录内真实文件数 18（要求 >= 3） | 046_improved/_index.json |
| index_lists_every_file | 是 | _index.json 登记 17 个，目录实际 17 个 | 046_improved/_index.json |
| index_sha256_recomputable | 是 | _index.json 中每个 SHA-256 均可由真实文件重算复现 | 046_improved/_index.json |
| two_phase_records_match_input | 是 | 逐条预测记录 20 条 / 输入样本 20 条 | 046_improved/improved_predictions.json |
| records_recomputed_from_model | 是 | 每条预测均可从落盘 model.json 独立复算得到一致结果 | 046_improved/046_recompute.json |
| scores_within_unit_interval | 是 | 全部逐条置信分数落在 [0,1] | 046_improved/improved_predictions.json |
| confidence_has_real_variation | 是 | 置信分数不同取值数 7（证明真实计算） | 046_improved/improved_predictions.json |
| differences_bound_to_real_questions | 是 | 声明差异 4 条，研究问题 4 条，绑定完整=True | 046_improved/046_differences.json |
| declared_before_after_matches_param_diff | 是 | 每条声明差异的 before/after 与程序化参数 diff 一致 | 046_improved/046_differences.json |
| no_undeclared_improvement | 是 | 实际差异集合全部落在声明集合内，未声明改进被显式拦截机制覆盖 | 046_improved/046_undeclared_detection.json |
| undeclared_detector_is_real | 是 | 未声明改进检测报告状态为无未声明改进（负例在自测中验证拦截） | 046_improved/046_undeclared_detection.json |
| no_orphan_or_mismatch_differences | 是 | 无悬空研究问题 ID、无前后 diff 不符、无多声明 | 046_improved/046_differences.json |
| param_diff_has_four_declared_fields | 是 | 参数 diff 恰好产生 D1-D4 四个差异 | 046_improved/046_differences.json |
| code_path_diff_is_real | 是 | 代码路径 diff 文本非空，新增顶层函数 9 个 | 046_improved/046_differences.md |
| difference_coverage_and_conservation | 是 | 覆盖度 1.0 且声明数 = 实际数 = 覆盖数（守恒） | 046_improved/046_coverage.json |
| determinism_byte_identical | 是 | 内部算法两次与脚本两次运行均字节一致 | 046_improved/046_determinism.json |
| verify_reproduces_prediction_hash | 是 | 独立脚本 --verify 复现 predictions SHA-256 | 046_improved/046_determinism.json |
| baseline_zero_shared_code | 是 | 044 产物存在则文件哈希/模块依赖零交叉；缺失则如实记录 | 046_improved/046_independence.json |
| program_imports_stdlib_only | 是 | 改进程序仅依赖标准库、不引用 044 基线模块 | 046_improved/046_independence.json |
| standalone_program_produced_all_formats | 是 | json / csv / jsonl / md 四种格式产物齐备 | 046_improved/improved_predictions.json |
| multi_format_row_counts_match | 是 | CSV 20 行 / JSONL 20 行 / 记录 20 条 | 046_improved/improved_predictions.csv |
| module_self_test_all_passed | 是 | 内嵌自测 92/92 通过 | 046_self_test.json |
| structured_json_roundtrip | 是 | 差异记录 dataclass JSON 往返一致 | 046_improved/046_differences.json |
| report_renders_all_differences | 是 | 报告逐条渲染全部差异 ID 与其研究问题 ID | 046_report.md |
| main_artifact_exists | 是 | 主产物 046_improved 存在 | 046_improved_implementation/outputs/046_improved |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 18 |  |
| declared_artifacts_exist | 是 | 声明产物 21 个，实际存在 21 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 25 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 046_improved/046_coverage.json | 158 | 38279e6ec6e6a162bebc6b9545c1368177b260e8421490beb7db8360d71544ef |
| 046_improved/046_determinism.json | 601 | b4424d2888bcd0ca289d7765f299b95688e2d0f53cfd2219252b6d0d7b30a30b |
| 046_improved/046_differences.json | 7104 | 06e0106d0c50795de0158efb5db673a6e4e3bc48e726f0408f0c1158b8372c28 |
| 046_improved/046_differences.md | 3936 | a869515b18202e9802dae1317e394f9d51da795808899efcc6dc8f3731ab373f |
| 046_improved/046_independence.json | 613 | 1a867d14bd1a4cca81b94f834ceab0be5178444b8baeef5e9dfd70dc63af7560 |
| 046_improved/046_recompute.json | 4373 | eeb362e7e87f280eeb7eaed0ddcd86b6d87a8fc4c62998a578f695723d5997eb |
| 046_improved/046_undeclared_detection.json | 316 | 6882693a000cbb8ecc26fac132493733d8532ddc954c791369e3d153207126db |
| 046_improved/_index.json | 2881 | e0f5e115bd5578d53024ca8b5806ced18ccabadf6fa99f86128da37f8d510452 |
| 046_improved/improved_params.json | 538 | b51b0acde3c30d08ab190ba06851bc0bdfe1900206db454b3ba4d28911521687 |
| 046_improved/improved_program.py | 15235 | 6f0610bd26eff7332c9143fc4b37bb836f6c645757b6d58b2e2b432d7edf9a90 |
| 046_improved/improved_readme.md | 1444 | cb694144493ce78f0378de65e93254a16e3356148e071852e6cef19a5a1373ee |
| 046_improved/improved_samples.json | 4407 | 52c73e78cce22ebbb6f96f4f12a3fda0816e3fef35e0a9bdff0ad3cda529efad |
| 046_report.md | 6929 | 989f982f3a490cacbc21032df3192473c5483afdeac010769cb6eb2e90a384e4 |
| 046_self_test.json | 26354 | 3c321cf951c1c801e6d08b66bf83d197ce897f7fd62829d7c513b535e235ffce |
| 046_verification.json | 697 | fe1da57865b9d56344c9769f38483d6b88978df038b72e3831e5a523ea4acb45 |
| _manifest.json | 3338 | fa9c01e6a61345ca377e9514142d325a8ee003ea0b283234d53c721cac043a81 |
| _result.json | 8817 | 9f1659e38a2d4dd3a07e8164514f47eda5dcbcc0a6fce71724208dab8bb10b29 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| baseline_available | True |
| conservation_ok | True |
| correct_rate | 0.9 |
| coverage_ratio | 1.0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "046_input", "origin": "RESEARCHER_INPUT", "path": "inputs/046_input.json", "rows": 1, "sha256": "92bcf475d085d2ded3ece6befb334359e976bc4e651f7150e456f3892d49cef2"}] |
| determinism_byte_identical | True |
| determinism_sha256 | 373a7568be9e52726b32d6e74205e34f0c221861db5649acad111e16426377d4 |
| independence_status | checked_zero_overlap |
| index_file_count | 17 |
| mode | real |
| n_actual_differences | 4 |
| n_correct | 18 |
| n_declared_differences | 4 |
| n_research_questions | 4 |
| n_samples | 20 |
| n_test | 7 |
| n_train | 13 |
| recompute_all_match | True |
| self_test_passed | 92 |
| self_test_total | 92 |
| shared_hash_count | 0 |
| undeclared_count | 0 |
| undeclared_status | no_undeclared_improvement |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 046_input | inputs/046_input.json | RESEARCHER_INPUT | 92bcf475d085d2ded3ece6befb334359e976bc4e651f7150e456f3892d49cef2 |

## 8. 复现命令

```bash
python -m research_agent run 46 --selftest
python 046_improved_implementation/s046_improved_implementation.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
