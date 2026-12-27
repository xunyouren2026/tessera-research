# 007 subquestions_hypotheses · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 007/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 拆 2-3 个子问题，对应可检验假设 H0/H1 |
| 输入 | 006 主问题 |
| 输出 | 子问题列表 + 假设表 |
| 产物路径 | outputs/007_hypotheses.json |
| 验收标准 | 每个子问题有方向性假设；假设可被 026-038 的设计检验 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`007_subquestions_hypotheses/s007_subquestions_hypotheses.py`
- 是否需人工参与：`否`
- 独立自测：`python 007_subquestions_hypotheses/s007_subquestions_hypotheses.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:56:22+00:00 |
| 结束(UTC) | 2026-12-27T04:56:22+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 子问题、方向、变量、效应均来自输入材料；程序只做形式化、绑定核验与可检验性判定，不代写研究内容，也不代替 038 人工审批 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| primary_artifact_name_matches_spec | 是 | 主产物名 007_hypotheses.json 与规格一致 | 007_hypotheses.json |
| primary_artifact_is_valid_json | 是 | 主产物可反序列化且含 dataset.hypotheses | 007_hypotheses.json |
| subquestion_count_in_2_3 | 是 | 子问题数 3 在 2-3 | 007_hypotheses.json |
| bijection_is_one_to_one | 是 | 双射=True，编号唯一=True | 007_families.json |
| hypothesis_ids_follow_sequence | 是 | 假设编号按 H1..Hn 连续 | 007_hypotheses.json |
| every_hypothesis_has_formal_h0_h1 | 是 | 每条假设均有符号化与陈述化 H0/H1 及算子 | 007_hypotheses.json |
| directionality_all_pass | 是 | 方向性检查通过 3/3 | 007_directionality.json |
| every_direction_declared_and_valid | 是 | 方向集合 ['noninferiority', 'one_sided_greater', 'one_sided_less'] | 007_hypotheses.json |
| all_h1_use_strict_or_neq_operator | 是 | 全部 H1 使用严格不等式或 ≠，方向性明确 | 007_directionality.json |
| at_least_one_one_sided_hypothesis | 是 | 单侧假设数 3 | 007_directionality.json |
| variable_bindings_complete | 是 | 自变量/因变量/控制变量/结局绑定完整 | 007_variable_bindings.json |
| all_outcomes_measurable | 是 | 全部结局具备指标编号、量表与测量方式 | 007_variable_bindings.json |
| testability_engine_all_testable | 是 | 可检验 3/3 | 007_testability.json |
| testability_score_at_threshold | 是 | 得分阈值 1.0 | 007_testability.json |
| no_required_rule_failures | 是 | 无必需规则失败 | 007_testability.json |
| design_step_coverage_full | 是 | 026-038 覆盖率阈值 1.0 | 007_testability.json |
| families_assigned_and_numbered | 是 | 族系数 2，全部假设已分族并分配 α | 007_families.json |
| family_alpha_recomputable | 是 | 族系 α 分配可由字段复算一致 | 007_families.json |
| multiple_correction_recomputation_matches | 是 | 多重校正汇总可由族系复算一致 | 007_families.json |
| self_test_all_passed | 是 | 内嵌自测 75/75 通过 | 007_self_test.json |
| structured_json_roundtrip | 是 | 主产物 dataset 可完整 JSON 往返 | 007_hypotheses.json |
| csv_row_count_matches | 是 | CSV 行数等于假设数 3 | 007_hypotheses.csv |
| markdown_contains_all_hypothesis_ids | 是 | Markdown 报告含全部假设编号 | 007_hypotheses.md |
| data_origin_declared | 是 | 主产物与报告声明数据来源 SYNTHETIC_SELFTEST | 007_hypotheses.json |
| acceptance_criterion_restated | 是 | 主产物与报告回写原始验收标准 | 007_hypotheses.md |
| no_near_duplicate_subquestions | 是 | 近重复子问题对 0 | 007_verification.json |
| main_artifact_exists | 是 | 主产物 007_hypotheses.json 存在 | 007_subquestions_hypotheses/outputs/007_hypotheses.json |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 26 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 007_directionality.json | 1745 | f71b30c4e919ad61fb137bb8cdf7bde4d40e2dcd5a9c3aa35c306b16a461dfd3 |
| 007_families.json | 1634 | 1fea794a407896ba400850da54dc66233a60d2418deac5501c4ed0e7b3615ec3 |
| 007_hypotheses.csv | 656 | 95d2c28673cfd80621568969a80d7629694930cd08cc89c2da65aa029b81dc58 |
| 007_hypotheses.html | 1710 | 32601a200d6748652cb764b6b80cb377d71ab37430835897a7f0ffe8c41a6401 |
| 007_hypotheses.json | 53613 | f79878b96749748c7b16a5073dc2e32179022699815bfd05e07a674edc22a7dd |
| 007_hypotheses.jsonl | 1115 | 745e223464cfe938a83d05a46603a1cc60c2d75184685bbe677b7ecca5b993f3 |
| 007_hypotheses.md | 11693 | c7ad98308594d333644f8780ea3edd0a1d72f4b39828495fe54c8e4f0a96d283 |
| 007_self_test.json | 63278 | d2e0448c1dd08c5bb504cb70731321a7fe266664148ff0830766dbb17c905316 |
| 007_testability.json | 15209 | ddc3f8cbb69f79ba57cabb2af0a1878e388df154f476f368a81c2a9737ca2e87 |
| 007_variable_bindings.json | 1799 | 73b1f8e824e9a59b7ff6f1c98a3f3a64ab3640059b006530566d4f0bc05dcd7f |
| 007_verification.json | 1410 | 6a83f6087c3eaebc24ae7933b52b73f3624ea586f6bd03cec050ed6e0f967edb |
| _manifest.json | 2371 | 62f7e61483caae5a3bb24d61edecf859c74dceb3937a6e83f55c5d9421fd156b |
| _result.json | 6984 | a62950494f582c57676a87477da5608254cd5cfd163d9031275f050604a3203a |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bijective | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "007_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/007_input.json", "rows": 1, "sha256": "001db9dbe8fc27fdbc66da1314af5095ec613d8aa08a9c00cd7e16a89c64f3af"}] |
| family_count | 2 |
| hypothesis_count | 3 |
| mean_testability_score | 1.0 |
| mode | selftest |
| one_sided_count | 3 |
| self_test_passed | 75 |
| self_test_total | 75 |
| subquestion_count | 3 |
| testable_count | 3 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 007_input | selftest_inputs/007_input.json | SYNTHETIC_SELFTEST | 001db9dbe8fc27fdbc66da1314af5095ec613d8aa08a9c00cd7e16a89c64f3af |

## 8. 复现命令

```bash
python -m research_agent run 7 --selftest
python 007_subquestions_hypotheses/s007_subquestions_hypotheses.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
