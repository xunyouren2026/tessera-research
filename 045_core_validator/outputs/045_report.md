# 045 core_validator · 核心验证器实现与验收记录

> 本文件由本步骤依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 规则集（schema：ID / 字段 / 约束类型 / 参数 / 严重度 / 错误信息）

- 版本：1.0.0；引擎：validator-engine/1.0
- 内容指纹（SHA-256）：bcef360694accf1ea52502448fb8caba181683eebbca898be0cdbcba1b2310da
- 规则数：13；error 级：12

| 规则 ID | 字段 | 约束类型 | 参数 | 严重度 | 错误信息 |
|---|---|---|---|---|---|
| R001 | record_id | required | {} | error | record_id 为必填字段：演练记录须带唯一标识（承接 040 结构化记录行标识口径） |
| R002 | record_id | type | {"type":"str"} | error | record_id 必须为字符串类型 |
| R003 | record_id | regex | {"pattern":"^DRY-[0-9]{4}$"} | error | record_id 不满足 DRY-NNNN 演练格式约束 |
| R004 | record_id | unique | {"scope":"dataset"} | error | record_id 在数据集中重复出现 |
| R005 | source_ref | required | {} | error | source_ref 为必填字段：须声明来源标识 |
| R006 | source_ref | reference | {"ref_pool":"valid_refs"} | error | source_ref 引用了不存在的来源标识 |
| R007 | chirality_pair | enum | {"allowed":["homo","rac","hetero"]} | error | chirality_pair 取值不在 040 允许的枚举集合内 |
| R008 | orientation_deg | enum | {"allowed":["deg0","deg45","deg90"]} | error | orientation_deg 取值不在 040 允许的取向枚举内 |
| R009 | lap_shear_kpa | type | {"type":"number"} | error | lap_shear_kpa 必须为数值类型（029-V04 搭接剪切强度） |
| R010 | lap_shear_kpa | range | {"max":500.0,"min":0.0} | error | lap_shear_kpa 取值越界，应位于 [0,500] kPa（029-V04 合理区间） |
| R011 | cure_temp_c | range | {"max":80.0,"min":20.0} | error | cure_temp_c 取值越界，应位于 [20,80] ℃ |
| R012 | m01_ratio | range | {"max":100.0,"min":0.0} | error | m01_ratio（027 主指标 M01=tau_homo/tau_rac）越界，应位于 027 冻结区间 [0,100] |
| R013 | note | type | {"type":"str"} | warning | note 建议为字符串类型（警告级，不构成判失败） |

## 2. 错误检出率与误报

| 指标 | 值 |
|---|---|
| 总样本 | 16 |
| 已知错误样本 | 11 |
| 已知正确样本 | 5 |
| 检出错误 | 11 |
| 漏检 | 0 |
| 误报 | 0 |
| 错误检出率 | 1 |
| 误报率 | 0 |
| 漏检 ID | 无 |
| 误报 ID | 无 |

## 3. 物理分离证明

| 判定项 | 值 |
|---|---|
| 验证器目录文件数 | 12 |
| 基线侧存在 | True |
| 改进侧存在 | True |
| 基线侧文件数 | 11 |
| 改进侧文件数 | 18 |
| 与基线共享哈希 | 0 |
| 与改进实现共享哈希 | 0 |
| 脚本 import 模块 | __future__,argparse,csv,hashlib,io,json,pathlib,re,sys |
| 非标准库依赖 | 0 |
| 禁用引用命中 | 0 |
| 状态 | checked_no_overlap |

## 4. 规则版本与内容指纹

| 项 | 值 |
|---|---|
| 规则集版本 | 1.0.0 |
| 规则集 SHA-256 | bcef360694accf1ea52502448fb8caba181683eebbca898be0cdbcba1b2310da |
| 验证器脚本 SHA-256 | 1bbddb09853cbc180ae13903a53735d227d8667c17053a48b326d53ecdf04dc9 |
| 样本集 SHA-256 | 7be09282a3dae3ad3e2beb64e5113f9fd338158f1061b876c9d9daa523ec380b |
| 逐条结果 SHA-256 | 5642f2a57fa15ad11cdb26b0fd9f7ec310b7824d71becd325c322243d8b102fa |
| 引擎版本 | validator-engine/1.0 |

## 5. 验收断言逐条结果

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

## 6. 口径说明

- 自检（selftest）模式使用 selftest_inputs/ 中标注 SYNTHETIC 的材料，
  其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 inputs/ 中由研究者录入的材料；缺输入时步骤被阻塞，
  程序不生成任何替代内容。
- 物理分离结论来自三目录文件哈希集合比较与模块依赖扫描，非声明。
