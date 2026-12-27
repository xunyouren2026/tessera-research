# 091 defense_prep_v1 · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 091/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 准备可能被问的问题及回答要点 |
| 输入 | 082 全文 + 局限性 |
| 输出 | 预期问题库 + 回答要点 |
| 产物路径 | outputs/091_qa_bank.md |
| 验收标准 | 每个弱点（未复算/矛盾/阴性/缺基线）至少一题；答不知道的预案成文 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`091_defense_prep_v1/s091_defense_prep_v1.py`
- 是否需人工参与：`是`
- 独立自测：`python 091_defense_prep_v1/s091_defense_prep_v1.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:30+00:00 |
| 结束(UTC) | 2026-12-27T04:27:31+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 题库只做覆盖计算与缺口检出：没有代写结论、没有代替答辩、没有伪造上游；每个弱点是否被问到、承认不知道时预案是否成文均可由产物复算。回答质量与最终签署由答辩人本人负责。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| qa_bank_contains_every_question | 是 | 主产物 091_qa_bank.md 字符 5246，问题 8 条，缺失编号 [] | 091_qa_bank.md |
| every_weakness_has_at_least_one_question | 是 | 弱点 6 条，未覆盖（覆盖差集）[]；产物记录 [] | 091_weakness_coverage.csv |
| mandatory_weakness_types_have_denominator | 是 | 规格点名类型 ('uncalculated', 'contradiction', 'negative', 'missing_baseline')，本步已登记分母的类型 ['contradiction', 'missing_baseline', 'negative', 'uncalculated']，缺登记类型 [] | 091_qa_bank.json |
| type_denominators_recomputed | 是 | 类型 6 类，分母合计 6（弱点总数 6），与产物一致=True | 091_qa_bank.json |
| coverage_ratios_consistent_with_denominators | 是 | 逐类复算覆盖率与分母自洽=True，类型数 6 | 091_qa_bank.json |
| weighted_coverage_index_recomputed | 是 | 按类型权重复算加权覆盖指数 1.0，产物记录 1.0 | 091_qa_bank.json |
| every_question_targets_weakness_or_method_point | 是 | 问题 8 道，孤立问题 []；产物记录 [] | 091_qa_bank.json |
| no_dangling_question_references | 是 | 悬空弱点引用 []，悬空方法学要点引用 []；产物记录 [] | 091_qa_bank.json |
| admit_unknown_questions_have_complete_plan | 是 | 承认不知道 3 题，预案未成文 []；产物记录 [] | 091_fallback_plans.csv |
| fallback_plan_text_written_in_artifact | 是 | 预案 3 条，未在主产物中出现的 [] | 091_qa_bank.md |
| answer_kind_partition_complete | 是 | 有据可答 5 题，承认不知道 3 题，合计 8 / 题目总数 8 | 091_qa_bank.json |
| every_question_has_answer_points | 是 | 缺回答要点的问题 []；产物记录 [] | 091_qa_bank.json |
| priority_order_recomputed_and_stable | 是 | 复算顺序 ['Q-01', 'Q-04', 'Q-07']…，产物顺序 ['Q-01', 'Q-04', 'Q-07']…，分数单调=True | 091_qa_bank.json |
| coverage_csv_matches_recomputation | 是 | 覆盖矩阵 CSV 6 行 / 弱点 6 条，逐行复算一致=True | 091_weakness_coverage.csv |
| fallback_plan_csv_matches_admit_questions | 是 | 预案清单 CSV 3 行 / 承认不知道 3 题 | 091_fallback_plans.csv |
| human_review_boundary_declared | 是 | 主产物与结构化载荷均声明「程序不替人答辩、回答质量由答辩人评估」 | 091_qa_bank.md |
| upstream_availability_recorded_truthfully | 是 | upstream_082 可用=True；upstream_077 可用=True；不可用时均写明原因，且与磁盘事实一致 | 091_qa_bank.json |
| gap_report_recorded | 是 | 缺口总条数 产物 0 / 复算 0，主产物含缺口清单章节 | 091_qa_bank.json |
| selftest_all_passed | 是 | 内嵌自测 133/133 通过 | 091_self_test.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 5 项，一致=True | 091_verification.json |
| data_origin_declared | 是 | 数据来源标记 SYNTHETIC_SELFTEST，主产物同步声明=True | 091_qa_bank.json |
| main_artifact_exists | 是 | 主产物 091_qa_bank.md 存在 | 091_defense_prep_v1/outputs/091_qa_bank.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_077', 'UPSTREAM_STEP_082'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 091_fallback_plans.csv | 737 | 5c4e30215014dd3ba91027e222a546ad8dc805ff498884bb7362d184b33fcdb5 |
| 091_qa_bank.json | 20887 | d7c42e2ef0ea919cf72d7d602570e923f91e631f359c2c1a995f8e93185802be |
| 091_qa_bank.md | 10272 | ada715b7738d5b4ed656faac23f0aff5e3ddeb284b90f8bc94f92abc6b4ce963 |
| 091_self_test.json | 25614 | ad76180507c4a060a635c27518401fa2b802c385bbe96211aa9aaaa44ecb7bba |
| 091_verification.json | 2250 | 496c2984b2b59591e67a28a9458865d06b2a4583bd42a015e7bed2267ef6190b |
| 091_weakness_coverage.csv | 912 | 7df8a82f46f9f1911261dc5b7dd2bc054027ff5e4f07ec1748d33a72c0df23db |
| _manifest.json | 1326 | 762276bbe95c2c4715685b28ab6958d11417c5751eafb8d22578362d48b7a5db |
| _result.json | 7768 | 7836cab9655fe425c718f66140f6de5fe32fed5713b6c12829cca82894ff10b9 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| answer_admit_total | 3 |
| answer_evidence_total | 5 |
| covered_weakness_total | 6 |
| dangling_ref_total | 0 |
| data_origins | [{"name": "091_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/091_input.json", "rows": 1, "sha256": "7ce67dfdaf3739df86e26a5fd736545eb9531628e01b5a020891e9f7bbfa4d34"}, {"name": "upstream_082", "origin": "UPSTREAM_STEP_082", "path": "082_full_draft_v1/outputs/082_draft_v1.pdf", "rows": 1, "sha256": "b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa"}, {"name": "ups |
| fingerprint | 3dc7c21741fdda5c188313838bdda2286b7e29d4171a86d1ecdcdb1e0ab5fb19 |
| gap_total | 0 |
| manuscript_point_total | 3 |
| method_point_total | 3 |
| missing_plan_total | 0 |
| mode | selftest |
| orphan_question_total | 0 |
| plan_complete_ratio | 1.0 |
| plan_total | 3 |
| question_total | 8 |
| self_test_passed | 133 |
| self_test_total | 133 |
| type_denominator_total | 6 |
| uncovered_weakness_total | 0 |
| upstream_draft_available | True |
| upstream_limitations_available | True |
| weakness_total | 6 |
| weighted_coverage_index | 1.0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 091_input | selftest_inputs/091_input.json | SYNTHETIC_SELFTEST | 7ce67dfdaf3739df86e26a5fd736545eb9531628e01b5a020891e9f7bbfa4d34 |
| upstream_082 | 082_full_draft_v1/outputs/082_draft_v1.pdf | UPSTREAM_STEP_082 | b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa |
| upstream_077 | 077_limitations_section/outputs/077_limitations.md | UPSTREAM_STEP_077 | 1a4b8b21f6bc168e21495d1d13611e6a52c3da59d2fbc3881b3dd2272360e6f4 |

## 8. 复现命令

```bash
python -m research_agent run 91 --selftest
python 091_defense_prep_v1/s091_defense_prep_v1.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
