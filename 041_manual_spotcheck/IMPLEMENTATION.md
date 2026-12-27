# 041 manual_spotcheck · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 041/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 人工抽检结构化结果，记录错误类型 |
| 输入 | 040 |
| 输出 | 抽检报告（错误类型计数） |
| 产物路径 | outputs/041_spotcheck.md |
| 验收标准 | 抽样比例与方法成文；错误类型可归类；错误率透明 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`041_manual_spotcheck/s041_manual_spotcheck.py`
- 是否需人工参与：`是`
- 独立自测：`python 041_manual_spotcheck/s041_manual_spotcheck.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:43+00:00 |
| 结束(UTC) | 2026-12-27T04:37:43+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 人工抽检：抽样名单与错误率可复算；错误归类含显式未归类标记；人工判定与签字不在本程序内完成。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| sampling_method_recorded | 是 | 方法=simple_random，说明长度=70 | 041_sampling_plan.json |
| sampling_parameters_registered | 是 | seed=20261118, 分层字段=chirality_pair, 步长=4, 覆盖率=1.0000 | 041_sampling_plan.json |
| sampling_fraction_is_sample_over_population | 是 | 样本数/总数 = 6/6 = 1.000000 | 041_sampling_plan.json |
| sample_no_duplicates | 是 | 去重后 6/6 | 041_sampling_plan.json |
| sampling_recomputable | 是 | 固定种子+参数重建的抽样名单与登记名单一致 | 041_sampling_plan.json |
| error_types_categorized | 是 | 错误记录 1 条，全部具备合法归类标记 | 041_spotcheck.json |
| unclassified_explicitly_flagged | 是 | 显式未归类 0 条，计数登记 0 条 | 041_spotcheck.json |
| error_rate_transparent | 是 | 分子=1, 分母=6, 点估计=0.166667 | 041_confidence_intervals.json |
| confidence_interval_valid | 是 | wilson 区间 [0.030053, 0.563503], z=1.959964 | 041_confidence_intervals.json |
| stratum_rates_consistent | 是 | 分层分子和=1 整体分子=1 | 041_confidence_intervals.json |
| sample_conservation | 是 | 记录数=6 样本数=6 | 041_spotcheck_records.csv |
| reviewer_independence | 是 | 抽检人=['研究者自审（research_agent 代执行，非真人抽检员）']，与数据生产者重叠=[] | 041_spotcheck_records.csv |
| record_dates_valid | 是 | 合法=6/6, 基准日=2026-11-18 | 041_spotcheck_records.csv |
| error_details_traceable | 是 | 错误明细 1 条，均可追溯 | 041_error_details.csv |
| no_open_issues | 是 | 待澄清问题 0 条 | 041_spotcheck.json |
| module_self_test_all_passed | 是 | 自测 97/97 通过 | 041_self_test.json |
| markdown_report_complete | 是 | 主产物含抽样方法成文、比例公式、错误率章节与验收回写 | 041_spotcheck.md |
| multi_format_artifacts_consistent | 是 | CSV/JSONL 行数应等于抽检记录数 6 | 041_spotcheck_records.jsonl |
| structured_json_roundtrip | 是 | 结构化报告 to_dict/from_dict 往返一致 | 041_spotcheck.json |
| main_artifact_exists | 是 | 主产物 041_spotcheck.md 存在 | 041_manual_spotcheck/outputs/041_spotcheck.md |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_040'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 041_confidence_intervals.json | 1278 | 05f1102dc56a88fa9b3ae79676353fb809661e27a7cbbe6a5b8ad14c88c30889 |
| 041_error_details.csv | 1943 | adb8f5ffc349cc76ff8fa21ad18989dbed1f3e4248423dcacf2e7bfe2bf843e9 |
| 041_sampling_plan.json | 831 | 7d45e6c25c715bdfcb293830cd825347e9f01b8584b4dbe836e56ffa8792b2a6 |
| 041_self_test.json | 20714 | 8df83e53f1353fa2c0aa8699f5da67f66a3d71a9f436f27e1146542fc6c1cbbe |
| 041_spotcheck.json | 18081 | f09c8dc35ec91949fc6dc267076113423f113973f3ebb3f73fb26b9615112594 |
| 041_spotcheck.md | 7799 | 3a85722301e2076251a498c427422526ee1649b51561fdf4a7b7dd9307c7842f |
| 041_spotcheck_records.csv | 8279 | b5d9511ac92601e13077059dd0feae171f38a11705dd93527d6c735c1d1c0860 |
| 041_spotcheck_records.jsonl | 9389 | e6905f86345e184889431915801aa44032ae2c00dda4b920d83461342552cd58 |
| 041_verification.json | 3898 | dd4e694ad95367f07f5553b8ce443f84e9985e3aedeacf24b098ecf48fceb97d |
| _manifest.json | 1971 | 280c5d311cfba4d47053abeb433593d7f50ccfb8363a9e8c3c582ce73ffcca73 |
| _result.json | 6205 | 869dc28ac018a7ea963251204af131593c0eceded8d353cd76ded66f3338edd2 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| ci_lower | 0.030053369748306857 |
| ci_method | wilson |
| ci_upper | 0.5635028221864692 |
| classification_agreement | 1.0 |
| data_origins | [{"name": "041_input", "origin": "RESEARCHER_INPUT", "path": "inputs/041_input.json", "rows": 1, "sha256": "f57910aff398a79deed0638c74d324a69f2e29cc3dd379a55dc7b0db0e3a4a24"}, {"name": "upstream_040", "origin": "UPSTREAM_STEP_040", "path": "040_structuring_script/outputs/040_structured", "rows": 13, "sha256": "3c1a520577f67b99dcb3f8533c683f28fcfc1b3813989c29fb3e6a0eb1591593"}] |
| error_rate | 0.16666666666666666 |
| method | simple_random |
| mode | real |
| n_errors | 1 |
| n_issues | 0 |
| n_population | 6 |
| n_sample | 6 |
| n_unclassified | 0 |
| realized_fraction | 1.0 |
| seed | 20261118 |
| self_test_passed | 97 |
| self_test_total | 97 |
| upstream_040_available | True |
| upstream_040_files | 13 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 041_input | inputs/041_input.json | RESEARCHER_INPUT | f57910aff398a79deed0638c74d324a69f2e29cc3dd379a55dc7b0db0e3a4a24 |
| upstream_040 | 040_structuring_script/outputs/040_structured | UPSTREAM_STEP_040 | 3c1a520577f67b99dcb3f8533c683f28fcfc1b3813989c29fb3e6a0eb1591593 |

## 8. 复现命令

```bash
python -m research_agent run 41 --selftest
python 041_manual_spotcheck/s041_manual_spotcheck.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
