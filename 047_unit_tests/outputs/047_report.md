# 步骤 047 · unit_tests 执行报告

> 产物目录：outputs/047_tests/；验收：三类用例齐全；异常用例必须断言报错（防假绿）；通过率 100%

## 1. 验收断言逐条结果

| 断言 | 通过 | 依据 |
|---|---|---|
| three_categories_all_present | 是 | 三类用例计数 {'normal': 14, 'boundary': 17, 'exceptional': 14} |
| normal_cases_present | 是 | normal 用例 14 条 |
| boundary_cases_present | 是 | boundary 用例 17 条 |
| exceptional_cases_present | 是 | exceptional 用例 14 条 |
| unasserted_exception_detection_clean | 是 | 异常用例 14 条，含 raises 断言 14 条，未断言异常用例 [] |
| every_exceptional_case_has_raises_assertion | 是 | 逐条核对 14 条异常用例的 raises 断言 |
| declared_exceptions_cover_source_exceptions | 是 | 源码异常类型 ['IndexError', 'KeyError', 'TypeError', 'ValueError', 'ZeroDivisionError'] / 输入声明 ['IndexError', 'KeyError', 'TypeError', 'ValueError', 'ZeroDivisionError'] |
| pass_rate_is_one_hundred_percent | 是 | 通过率 1.000000，全部通过=True |
| no_failure_error_or_skip_records | 是 | failures=0 errors=0 skipped=0 |
| tests_run_matches_registry_rows | 是 | TestResult.testsRun=45 / 登记表行数=45 |
| registry_rows_have_all_columns | 是 | 45 行均含 ID/类别/目标函数/预期/实际/状态 |
| report_lists_every_case_id | 是 | 报告覆盖 45 个用例 id |
| report_has_failure_and_green_sections | 是 | 报告含逐用例结果、失败明细与假绿检测章节 |
| console_output_is_real_texttestrunner_output | 是 | TextTestRunner 输出含 'Ran 45 tests' 与 OK |
| fingerprints_recompute_match_files | 是 | 复核 7 条源码/结果 SHA-256 指纹 |
| index_json_hashes_recompute | 是 | _index.json 登记 11 个文件，哈希重算一致 |
| index_json_covers_all_directory_files | 是 | 清单 11 / 实际 11 个文件，含 _index.json=True |
| artifact_dir_has_multiple_real_files | 是 | 目录型产物内真实文件 12 个 |
| test_suite_independently_runnable | 是 | subprocess rc=0，stdout 含 OK=True |
| multi_format_registry_parseable | 是 | CSV/JSONL/JSON 均可读回且行数=45 |
| embedded_source_modules_compile | 是 | 被测函数/测试套件/一键入口三份源码均可 compile |
| module_self_test_all_passed | 是 | 内嵌自测 88/88 通过 |
| input_case_definitions_cover_three_categories | 是 | 输入声明用例类别 ['boundary', 'exceptional', 'normal'] |
| function_specs_cover_used_targets | 是 | 源码目标函数 14 个 / 输入声明 14 个 |

## 2. 测试执行汇总

| 指标 | 值 |
|---|---|
| 总用例数 | 45 |
| 通过 | 45 |
| 失败 | 0 |
| 错误 | 0 |
| 通过率 | 1.000000 |

## 3. 假绿检测

| 指标 | 值 |
|---|---|
| 异常用例总数 | 14 |
| 含 raises 断言数 | 14 |
| 未断言异常用例数 | 0 |
| 结论 | 通过 |

## 4. 上游产物可用性（缺失如实记录，不作失败）

| 上游步骤 | 可用 |
|---|---|
| 44 | 是 |
| 45 | 是 |
| 46 | 是 |

