# 099 mock_defense · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 099/100 |
| 阶段 | 阶段八：返修、答辩与结题（093-100） |
| 职责 | 2 次模拟答辩，记录被问住的问题并补答案 |
| 输入 | 098 + 091 QA 库 |
| 输出 | 模拟答辩记录 + 补答 |
| 产物路径 | outputs/099_mock_defense.md |
| 验收标准 | 两轮完整计时；被问住问题 100% 有补答或预案 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`099_mock_defense/s099_mock_defense.py`
- 是否需人工参与：`是`
- 独立自测：`python 099_mock_defense/s099_mock_defense.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:37+00:00 |
| 结束(UTC) | 2026-12-27T04:27:38+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 模拟答辩只做计时复算与补答闭环校验：两轮是否都逐页计时、每条被问住的提问与追问是否都有补答或成文预案、两轮同一题的表现是否可比，全部由输入材料与上游 098/091 产物复算得到；不评价回答质量、不代写研究结论、不代替作者上台答辩。上游缺失时如实记为不可用，不以任何方式推断其内容。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| mock_defense_record_exists_with_two_rounds | 是 | 主产物 099_mock_defense.md 8267 字符，轮次小节 2 个 / 登记轮次 2 轮，含全部机器标记 | 099_mock_defense.md |
| exactly_two_rounds_recorded | 是 | 登记轮次 2 轮（要求 2 轮），轮次编号去重后 2 个 | 099_mock_defense.md |
| both_rounds_timed_page_by_page | 是 | 第 1 轮缺页 0 页、计时完整=True；第 2 轮缺页 0 页、计时完整=True | 099_timing_table.csv |
| timing_csv_covers_every_page_of_every_round | 是 | 计时表 8 行 / 期望 8 行；各轮记录合计与申报总用时一致=True | 099_timing_table.csv |
| timing_estimate_recomputed_from_script_words | 是 | 逐轮估算用时由讲稿词数 ÷ 语速 130 词/分 复算得到；CSV 记录合计 9.3000 分钟，内存记录合计 9.3000 分钟 | 099_timing_table.csv |
| every_stumped_question_has_supplement_or_plan | 是 | 补答义务 6 条，已关闭 6 条，未关闭 0 条，闭环率 1.0000；重算未关闭 0 条 | 099_supplement_closure.csv |
| follow_ups_counted_as_closure_obligations | 是 | 被判为被问住的追问 2 次，对应追问义务 2 条，全部已关闭=True | 099_supplement_closure.csv |
| closure_table_matches_recomputed_obligations | 是 | 闭环表 6 行 / 义务 6 条；键集合一致=True；未关闭行 0 行 | 099_supplement_closure.csv |
| closure_source_is_supplement_or_written_plan | 是 | 每条义务的关闭方式都能追溯到补答记录或成文预案：True；补答记录 5 条，按方式分布 预案 1、补答 5 | 099_supplement_closure.csv |
| round_comparison_recomputed_matches | 是 | 对比表 5 行 / 比较 5 行；可比题数 3，改善 1 题，改善率复算 0.3333 / 记录 0.3333 | 099_round_comparison.csv |
| comparison_transition_consistent_with_verdicts | 是 | 对比表 5 行的转变类型均由两轮判定重新推导得到：True | 099_round_comparison.csv |
| structured_report_complete | 是 | 结构化报告区块 17/17 齐备，缺失 []；登记轮次 2 | 099_mock_defense.json |
| upstream_availability_recorded_truthfully | 是 | 上游 098 可用=True，上游 091 可用=True；不可用时原因已登记=False | 099_mock_defense.json |
| human_review_gate_state_consistent | 是 | 人工复核状态 confirmed；复核人 Synthetic Candidate；产物中带有人工评估标记=True | 099_mock_defense.json |
| verification_and_selftest_records_written | 是 | 内嵌自测 202/202 通过，核验记录登记 6 个产物 | 099_self_test.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 9 项，一致=True | 099_verification.json |
| scope_statements_declared_in_artifacts | 是 | 边界声明在中文全文与结构化报告中均出现，声明条目 6 条 | 099_mock_defense.json |
| overall_state_consistent_with_components | 是 | 产物记录的总体状态 ready_for_final_defense；阻断性问题 0 条，提示 1 条 | 099_mock_defense.json |
| bundle_fingerprint_recomputed_matches | 是 | 重新计算的指纹 66beca86a4fdb67e…，产物记录 66beca86a4fdb67e… | 099_mock_defense.json |
| main_artifact_exists | 是 | 主产物 099_mock_defense.md 存在 | 099_mock_defense/outputs/099_mock_defense.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_091', 'UPSTREAM_STEP_098'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 099_mock_defense.json | 28652 | 183419e5763838f342a7e18800e4f1c610a37db837cc99270664fac7445d74cd |
| 099_mock_defense.md | 14903 | b801bcb8c0afbd9425fdd8725821912cee7265029f3b6f0b3f82ae40157937a2 |
| 099_round_comparison.csv | 604 | 30196ecb014058a90fb79f1e3ecb4e83c54bc93ff4143bba795e44ff25da43c5 |
| 099_self_test.json | 100806 | 68cb0f9813e8b802725cd13e9767377532ff988003f0b3a7bee64e31297ad328 |
| 099_supplement_closure.csv | 1229 | ab8abc9382f5fe6b677fc6809bc670d1e2cbfa1ff2c85d145853cdb9e5c562fb |
| 099_timing_table.csv | 681 | b35bf4c80a96e038479b1d8ebf7d5c88c898967140f68000cfb3278cae5d6d31 |
| 099_verification.json | 3254 | 60003c6d9d5adbde7873cc56f07a263f2dbdd7c94149df87ffd7e4846deb0567 |
| _manifest.json | 1548 | 02fb90b51b083a2947c618a99dc9d3d84bd40e1f91f428e15a75bce3217466de |
| _result.json | 8422 | e03178155f945868308abf803adc8b734e66ee50880fdfcba8e049cae0c36265 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| closed_obligation_total | 6 |
| closure_ratio | 1.0 |
| comparable_question_total | 3 |
| data_origins | [{"name": "099_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/099_input.json", "rows": 1, "sha256": "b02087681c3e302d2d6c6da185e1aff340569d1e7e6c7808b2974a66c4392f3d"}, {"name": "upstream_098", "origin": "UPSTREAM_STEP_098", "path": "098_defense_slides/outputs/098_slides.pdf", "rows": 1, "sha256": "06721af858a6f778aa009e8128e29bf730fcca9fe2f4765cb5ebc8758e3e2434"}, {"name": "upst |
| defense_title | Synthetic Simulated Defense Session |
| error_finding_total | 0 |
| fingerprint | 66beca86a4fdb67e962d423c0ed1d9f7b65e864bdfbf980ccffd2389d69ddb32 |
| follow_up_total | 2 |
| human_gate_state | confirmed |
| improvement_rate | 0.333333 |
| mode | selftest |
| obligation_total | 6 |
| overall_state | ready_for_final_defense |
| qa_item_total | 6 |
| question_total | 8 |
| requires_human_confirmation | True |
| round_deviation_minutes | [0.6462, 0.3462] |
| round_estimated_minutes | [4.1538, 4.1538] |
| round_recorded_minutes | [4.8, 4.5] |
| round_timing_complete | [true, true] |
| round_total | 2 |
| self_test_passed | 202 |
| self_test_total | 202 |
| slide_total | 4 |
| stumped_follow_up_total | 2 |
| stumped_question_total | 4 |
| unclosed_obligation_total | 0 |
| upstream_qa_available | True |
| upstream_slides_available | True |
| upstream_unavailable_ids | [] |
| warning_finding_total | 1 |
| words_per_minute | 130 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 099_input | selftest_inputs/099_input.json | SYNTHETIC_SELFTEST | b02087681c3e302d2d6c6da185e1aff340569d1e7e6c7808b2974a66c4392f3d |
| upstream_098 | 098_defense_slides/outputs/098_slides.pdf | UPSTREAM_STEP_098 | 06721af858a6f778aa009e8128e29bf730fcca9fe2f4765cb5ebc8758e3e2434 |
| upstream_091 | 091_defense_prep_v1/outputs/091_qa_bank.md | UPSTREAM_STEP_091 | 3d0fe98c95681fbdbc5d5637b12fc3918589c04eb79424db20c9702f7fff1373 |

## 8. 复现命令

```bash
python -m research_agent run 99 --selftest
python 099_mock_defense/s099_mock_defense.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
