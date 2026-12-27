# 步骤 047 · 单元测试执行报告

> 逐用例结果、汇总与假绿检测均由当前进程内 unittest.TestLoader + TextTestRunner 的真实 TestResult 推导，不是伪造结果字符串。

## 1. 汇总

| 指标 | 值 |
|---|---|
| 总用例数 | 45 |
| 通过 | 45 |
| 失败 | 0 |
| 错误 | 0 |
| 跳过 | 0 |
| 通过率 | 1.000000 |
| 全部通过 | 是 |
| 执行耗时(秒) | 0.001027 |
| 一键独立运行返回码 | 0 |

## 2. 三类用例计数

| 类别 | 数量 | 是否齐全 |
|---|---|---|
| normal | 14 | 是 |
| boundary | 17 | 是 |
| exceptional | 14 | 是 |

## 3. 逐用例结果（登记表）

| 用例ID | 类别 | 目标函数 | 预期 | 实际 | 状态 | 异常断言 |
|---|---|---|---|---|---|---|
| test_boundary_chunk_empty | boundary | chunk_list | [] | OK | passed | 否 |
| test_boundary_chunk_exact | boundary | chunk_list | [[1, 2], [3, 4]] | OK | passed | 否 |
| test_boundary_chunk_size_larger | boundary | chunk_list | [[1, 2]] | OK | passed | 否 |
| test_boundary_clamp_equal_bounds | boundary | clamp | 5 | OK | passed | 否 |
| test_boundary_clamp_lower | boundary | clamp | 0 | OK | passed | 否 |
| test_boundary_clamp_upper | boundary | clamp | 10 | OK | passed | 否 |
| test_boundary_fibonacci_one | boundary | fibonacci | 1 | OK | passed | 否 |
| test_boundary_fibonacci_zero | boundary | fibonacci | 0 | OK | passed | 否 |
| test_boundary_grade_hundred | boundary | grade_from_score | 'A' | OK | passed | 否 |
| test_boundary_grade_zero | boundary | grade_from_score | 'F' | OK | passed | 否 |
| test_boundary_is_palindrome_empty | boundary | is_palindrome | True | OK | passed | 否 |
| test_boundary_item_at_last | boundary | item_at | 3 | OK | passed | 否 |
| test_boundary_linear_search_absent | boundary | linear_search | -1 | OK | passed | 否 |
| test_boundary_mean_single | boundary | mean | 7.0 | OK | passed | 否 |
| test_boundary_normalize_empty | boundary | normalize_token | '' | OK | passed | 否 |
| test_boundary_percentile_q0 | boundary | percentile | 1.0 | OK | passed | 否 |
| test_boundary_percentile_q1 | boundary | percentile | 3.0 | OK | passed | 否 |
| test_exceptional_chunk_zero_size | exceptional | chunk_list | raises ValueError | OK | passed | 是 |
| test_exceptional_clamp_inverted_bounds | exceptional | clamp | raises ValueError | OK | passed | 是 |
| test_exceptional_dict_lookup_missing | exceptional | dict_lookup | raises KeyError | OK | passed | 是 |
| test_exceptional_fibonacci_negative | exceptional | fibonacci | raises ValueError | OK | passed | 是 |
| test_exceptional_fibonacci_wrong_type | exceptional | fibonacci | raises TypeError | OK | passed | 是 |
| test_exceptional_grade_above_100 | exceptional | grade_from_score | raises ValueError | OK | passed | 是 |
| test_exceptional_item_at_out_of_range | exceptional | item_at | raises IndexError | OK | passed | 是 |
| test_exceptional_mean_empty | exceptional | mean | raises ValueError | OK | passed | 是 |
| test_exceptional_parse_negative | exceptional | parse_positive_int | raises ValueError | OK | passed | 是 |
| test_exceptional_parse_non_numeric | exceptional | parse_positive_int | raises ValueError | OK | passed | 是 |
| test_exceptional_parse_zero | exceptional | parse_positive_int | raises ValueError | OK | passed | 是 |
| test_exceptional_percentile_empty | exceptional | percentile | raises ValueError | OK | passed | 是 |
| test_exceptional_percentile_q_out_of_range | exceptional | percentile | raises ValueError | OK | passed | 是 |
| test_exceptional_safe_divide_by_zero | exceptional | safe_divide | raises ZeroDivisionError | OK | passed | 是 |
| test_normal_chunk_list | normal | chunk_list | [[1, 2], [3, 4], [5]] | OK | passed | 否 |
| test_normal_clamp_within_range | normal | clamp | 5 | OK | passed | 否 |
| test_normal_dict_lookup | normal | dict_lookup | 1 | OK | passed | 否 |
| test_normal_fibonacci | normal | fibonacci | 55 | OK | passed | 否 |
| test_normal_grade_from_score | normal | grade_from_score | 'B' | OK | passed | 否 |
| test_normal_is_palindrome | normal | is_palindrome | True | OK | passed | 否 |
| test_normal_item_at | normal | item_at | 5 | OK | passed | 否 |
| test_normal_levenshtein | normal | levenshtein | 3 | OK | passed | 否 |
| test_normal_linear_search | normal | linear_search | 1 | OK | passed | 否 |
| test_normal_mean | normal | mean | 5.0 | OK | passed | 否 |
| test_normal_normalize_token | normal | normalize_token | 'ab c' | OK | passed | 否 |
| test_normal_parse_positive_int | normal | parse_positive_int | 42 | OK | passed | 否 |
| test_normal_percentile_median | normal | percentile | 3.0 | OK | passed | 否 |
| test_normal_safe_divide | normal | safe_divide | 2.5 | OK | passed | 否 |

## 4. 失败明细

本次执行无 failure / error 用例；TextTestRunner 汇总为 OK。

- testsRun = 45
- failures = 0
- errors = 0

## 5. 假绿检测（异常用例无 raises 断言即不合格）

| 指标 | 值 |
|---|---|
| 异常类别用例总数 | 14 |
| 含 raises 断言数 | 14 |
| 未断言异常用例 | 无 |
| 检测结论 | 通过 |

## 6. 测试源码与结果 SHA-256 指纹

| 名称 | 类型 | SHA-256 | 字节 |
|---|---|---|---|
| README.md | source_or_output | 4020372f9f5e85e2ce25d126467c3da7c749799def768729b04b9c890c0f79e9 | 1338 |
| console_output.txt | source_or_output | c5273b7d3809f8200b7a140798e0f5bdf732d2a5a1ce154ba5e9e2c49f8557b7 | 4624 |
| run_tests.py | source_or_output | 44d4df78111fc1e181fb8c1099817fe66c04d19058049afe6ad6aa8962acb7e4 | 613 |
| test_suite.py | source_or_output | e786ed0e0e7447514b8e05643f03c8061d5ad98ce7f1fb67aa8d83c419150a88 | 5684 |
| under_test.py | source_or_output | 9f56f5a7cf797fb6e3379a625ff00a5b5ef8db1ae7bc1f18765bb61c7a95236c | 4308 |
| test_results.json | result_object | e97f376013d8ce12e0c30ce7e44722438553321d05c91b5423cd65cdda5c0196 | 18786 |
| test_registry.json | registry_object | 4eebb3fdb7916138fe0d9bf4a44f866f0ae3654f14018b895f7dcb9d51da96de | 18149 |

## 7. 目录内一键独立运行

```bash
python 047_tests/run_tests.py
```

subprocess 返回码：0；stdout 含 OK：是。
