# 045 core_validator · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 045/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 实现核心校验器/验证模块 |
| 输入 | 027 指标定义 |
| 输出 | 验证器代码 + 测试 |
| 产物路径 | outputs/045_validator/ |
| 验收标准 | 验证器独立于生成代码（物理分离）；对错误输入必须报错而非放过 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`045_core_validator/s045_core_validator.py`
- 是否需人工参与：`否`
- 独立自测：`python 045_core_validator/s045_core_validator.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:51+00:00 |
| 结束(UTC) | 2026-12-27T04:37:51+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 独立验证器在 045_validator/ 内由独立入口脚本真实运行；逐类错误输入真实抛错、正确输入通过、错误 100% 检出、正确 0 误报，物理分离经三目录文件哈希与模块依赖扫描证明。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| validator_dir_is_independent_directory | 是 | 独立目录 045_validator 存在=True | 045_validator |
| validator_dir_has_multiple_real_files | 是 | 目录内真实文件 12 个：['README.md', '_index.json', 'cases.json', 'rules.json', 'run_summary.json', 'strict_report.json'] | 045_validator/_index.json |
| validator_dir_has_cli_entry | 是 | 独立入口脚本 validator_cli.py 存在 | 045_validator/validator_cli.py |
| validator_dir_has_rules_and_cases | 是 | 独立规则集与样本集均在目录内 | 045_validator/rules.json |
| ruleset_schema_fields_complete | 是 | 规则 13 条，六字段与参数校验通过=True | 045_validator/rules.json |
| rule_constraints_within_allowed_set | 是 | 全部约束类型在七类白名单内=True | 045_validator/rules.json |
| rule_severities_within_allowed_set | 是 | 全部严重度合法=True | 045_validator/rules.json |
| ruleset_content_fingerprint_recomputes | 是 | 规则内容指纹可复算一致=True | 045_validator/rules.json |
| index_json_hashes_recompute_correctly | 是 | _index.json 登记 11 个文件，重算哈希一致=True | 045_validator/_index.json |
| index_json_lists_all_directory_files | 是 | 清单覆盖 11 个 / 实际 11 个，含 _index.json=True | 045_validator/_index.json |
| cli_entry_is_valid_python | 是 | 独立入口脚本源码可被 compile() 接受=True | 045_validator/validator_cli.py |
| entry_script_dependencies_stdlib_only | 是 | import=['__future__', 'argparse', 'csv', 'hashlib', 'io', 'json', 'pathlib', 're', 'sys']，非标准库=[]，禁用引用=[] | 045_validator/validator_cli.py |
| cli_self_check_returncode_zero | 是 | 验证器自检 rc=0 | 045_validator/run_summary.json |
| strict_mode_all_error_inputs_raise | 是 | 错误样本 11 条，真实抛错 11 条，rc=0 | 045_validator/strict_report.json |
| results_record_count_matches_cases | 是 | 逐条结果 16 条 / 输入样本 16 条 | 045_validator/validation_results.json |
| every_result_has_full_fields | 是 | 每条记录含 case_id/通过或失败/命中规则/违规明细/详情 | 045_validator/validation_results.json |
| error_detection_rate_is_one | 是 | 错误检出率 1.000000 | 045_detection.json |
| no_missed_errors | 是 | 漏检 0 条：[] | 045_detection.json |
| false_positive_rate_is_zero | 是 | 误报率 0.000000 | 045_detection.json |
| no_false_positives | 是 | 误报 0 条：[] | 045_detection.json |
| known_errors_all_detected | 是 | 已知错误样本全部被判失败（检出） | 045_validator/validation_results.json |
| known_correct_all_pass | 是 | 已知正确样本全部通过（防一律报错） | 045_validator/validation_results.json |
| csv_render_parseable | 是 | CSV 解析 16 行 / 记录 16 条 | 045_validator/validation_results.csv |
| jsonl_render_parseable | 是 | JSONL 解析 16 行 / 记录 16 条 | 045_validator/validation_results.jsonl |
| markdown_render_contains_all_ids | 是 | Markdown 渲染包含全部记录 id | 045_validator/validation_results.md |
| version_fingerprint_cli_code_sha256_matches | 是 | 版本指纹登记的脚本 SHA-256 与真实文件一致 | 045_validator/version_fingerprint.json |
| version_fingerprint_cases_sha256_matches | 是 | 版本指纹登记的样本集 SHA-256 与真实文件一致 | 045_validator/version_fingerprint.json |
| version_fingerprint_results_sha256_matches | 是 | 版本指纹登记的逐条结果 SHA-256 与真实文件一致 | 045_validator/version_fingerprint.json |
| version_fingerprint_ruleset_sha256_matches | 是 | 版本指纹登记的规则集 SHA-256 与内容指纹一致 | 045_validator/version_fingerprint.json |
| determinism_rerun_byte_identical | 是 | 两次运行 SHA-256 一致=True | 045_validator/validation_results.json |
| physical_separation_no_shared_hashes | 是 | 与基线共享 0 个，与改进实现共享 0 个哈希 | 045_separation.json |
| physical_separation_no_forbidden_refs | 是 | 禁用引用=[]，非标准库依赖=[] | 045_separation.json |
| physical_separation_both_sides_present | 是 | 基线侧文件 11 个，改进侧文件 18 个 | 045_separation.json |
| data_lineage_includes_input_and_upstream | 是 | 血缘来源 ['045_input', 'upstream_027']，上游 027 可用=True | _result.json |
| module_self_test_all_passed | 是 | 内嵌自测 105/105 通过 | 045_self_test.json |
| main_artifact_exists | 是 | 主产物 045_validator 存在 | 045_core_validator/outputs/045_validator |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 12 |  |
| declared_artifacts_exist | 是 | 声明产物 19 个，实际存在 19 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 35 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_027'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 045_detection.json | 239 | f4837c96d3f2dd3f62fdf1fff736ab267e188d098ed146c638df3bf1bb23e6e5 |
| 045_report.md | 8228 | 652cb62ffd34437583bc306633c71cedf813660cfd3013e11ead6d1a45cb8d40 |
| 045_self_test.json | 40456 | 305523d7d59989fcd1549708c2158ae198c342d7183e06f89c1b6c279aabbec2 |
| 045_separation.json | 3750 | 006409e6e36e60b85e1c558a1203713a9594c56de5e1d2a79aaa502a73811644 |
| 045_validation_records.csv | 1218 | 26e8e9f2c1398ba39933ad0f26e106458aa39d82951291f8302e99569dc3404d |
| 045_validation_records.jsonl | 4558 | 5c93fc7dd6d3290db3693822ce0a1e7aae310372de3d16be2a470db2032f0219 |
| 045_validator/_index.json | 1866 | c465231b8ffeee779011563fb3ae4982305ca6cb68a15f91770d7dc49a80a57c |
| 045_validator/cases.json | 14343 | 7be09282a3dae3ad3e2beb64e5113f9fd338158f1061b876c9d9daa523ec380b |
| 045_validator/README.md | 1730 | d37dd98febe63e6b7a66da42c855c9f1e9211087728b8a796ecfcbd31c621a5f |
| 045_validator/rules.json | 3754 | 7efcb8fcb0a5b8a90dc8ed61f5299bb6b45be6df53fd18ac9d18e20cc39fb657 |
| 045_validator/validator_cli.py | 13810 | 1bbddb09853cbc180ae13903a53735d227d8667c17053a48b326d53ecdf04dc9 |
| 045_verification.json | 2195 | e58b1d9284ff989ec6ebbf68fcb1640865f16e906763e97622e4afb8edf5578b |
| _manifest.json | 2609 | ecea807e8efeee0174ed3279425ccf506a6fd54d5ddf21a5e8357f2cc7dc4ae3 |
| _result.json | 10425 | 41d6730895b0bdc864c28f04d81be4564f58c69bf49867b54dbcd85726c3ec49 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "045_input", "origin": "RESEARCHER_INPUT", "path": "inputs/045_input.json", "rows": 1, "sha256": "f9b378c6286a25d46d96624db11529d018a32b014c8e07939f6bd24672e6630a"}, {"name": "upstream_027", "origin": "UPSTREAM_STEP_027", "path": "027_metric_definition/outputs/027_metrics.md", "rows": 1, "sha256": "32566613721403b4718704acaa2e831813c9713c3897c807d9b7617cc048ba90"}] |
| detection_rate | 1.0 |
| determinism_byte_identical | True |
| false_positive_rate | 0.0 |
| index_file_count | 11 |
| mode | real |
| n_correct_cases | 5 |
| n_error_cases | 11 |
| n_false_positive | 0 |
| n_missed | 0 |
| n_rules | 13 |
| ruleset_version | 1.0.0 |
| self_test_passed | 105 |
| self_test_total | 105 |
| separation_status | checked_no_overlap |
| shared_hash_total | 0 |
| strict_all_raised | True |
| upstream_027_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 045_input | inputs/045_input.json | RESEARCHER_INPUT | f9b378c6286a25d46d96624db11529d018a32b014c8e07939f6bd24672e6630a |
| upstream_027 | 027_metric_definition/outputs/027_metrics.md | UPSTREAM_STEP_027 | 32566613721403b4718704acaa2e831813c9713c3897c807d9b7617cc048ba90 |

## 8. 复现命令

```bash
python -m research_agent run 45 --selftest
python 045_core_validator/s045_core_validator.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
