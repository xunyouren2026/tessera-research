# 016 title_abstract_screening · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 016/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 第一轮标题摘要筛选，记录纳入/排除理由 |
| 输入 | 015 去重集 + 纳入排除标准 |
| 输出 | 逐篇筛选决定+理由 |
| 产物路径 | outputs/016_screening_ta.csv |
| 验收标准 | 每篇有 include/exclude 之一及理由；排除理由可归类统计 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`016_title_abstract_screening/s016_title_abstract_screening.py`
- 是否需人工参与：`是`
- 独立自测：`python 016_title_abstract_screening/s016_title_abstract_screening.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:00:52+00:00 |
| 结束(UTC) | 2026-12-27T05:00:53+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 两阶段规则判定、双人标记、仲裁状态与 PRISMA 计数均由输入真实复算；程序不代写研究内容，未仲裁分歧如实保留 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_is_spec_path | 是 | 主产物 016_screening_ta.csv 存在且等于 spec artifact_rel | 016_screening_ta.csv |
| csv_row_count_matches_records | 是 | CSV 行数 147 / 待筛记录 147 | 016_screening_ta.csv |
| every_row_has_valid_decision | 是 | 合法决定 147/147 | 016_screening_ta.csv |
| every_row_has_nonempty_reason | 是 | 理由非空 147/147 | 016_screening_ta.csv |
| reason_nonempty_internal_check | 是 | 逐条理由校验违规 0 条 | 016_reasons.json |
| exclusion_reasons_categorized | 是 | 理由代码均可归类（词表 6 项） | 016_reasons.json |
| stage_binding_valid | 是 | 两阶段绑定成功 143 条，违规 0 条 | 016_prisma.json |
| prisma_conservation_holds | 是 | 待筛=147 = 纳入28 + 排除21 + 待定98 | 016_prisma.json |
| kappa_recomputable_from_csv | 是 | 从 CSV 双人标记复算 kappa=0.224382，产物记录 0.224382 | 016_agreement.json |
| percent_agreement_recomputable | 是 | 复算百分比一致率=0.741497，产物记录 0.741497 | 016_agreement.json |
| reviewers_independent | 是 | 筛查员独立性违规 0 条 | 016_verification.json |
| every_disagreement_has_valid_state | 是 | 分歧 38 条，状态均在合法集合 | 016_disagreements.csv |
| unadjudicated_detected_and_recorded | 是 | 未仲裁检测=38，CSV 中未决行=38 | 016_verification.json |
| structured_json_roundtrip | 是 | 逐篇决定 JSON 往返一致 | 016_screening_ta.json |
| module_self_test_all_passed | 是 | 内嵌自测 151/151 通过 | 016_self_test.json |
| report_contains_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 016_screening_report.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 016_screening_report.md |
| main_artifact_exists | 是 | 主产物 016_screening_ta.csv 存在 | 016_title_abstract_screening/outputs/016_screening_ta.csv |
| declared_artifacts_exist | 是 | 声明产物 9 个，实际存在 9 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 016_agreement.json | 831 | 172a6b94761271b84ee426560040133ae3a653eb7d12c76602e1f86e6017c853 |
| 016_disagreements.csv | 3639 | 6c93fed642b2945f173f0342e45b1dab7f0aee97941f189cd941d93b8f0d6aa6 |
| 016_prisma.json | 12067 | 5067b90a62d90c11a51880dc828539fa8f7ee883e3b11e6c409ba02bdffa269d |
| 016_reasons.json | 202497 | ec58856cc5ac27067d9eb995f1738b96d153d8f7dee0d8790f127b5b469869a1 |
| 016_screening_report.md | 48407 | 4e24a1426217363199fbeb1327b5cc71a02f979afba7b783b0ef7c9f9597c83e |
| 016_screening_ta.csv | 194409 | 2f07089fba3c7bedc7be25bd0cb53376da5faa6ae1e99d7de438c757571751fd |
| 016_screening_ta.json | 1349548 | df4da382ba798798c764f375f28945acf8c78bb92b2745edfc901d2e688f5c90 |
| 016_self_test.json | 82446 | 4e613ac285d4e03ed0abfbfb056bcc5e162daab475910642f8135558bb7ea2e4 |
| 016_verification.json | 7600 | e4f0473a5257dfb0c237f451799c544dd6b214add359e10eaf42245eee69461c |
| _manifest.json | 1955 | a5e59562850eda99af4108110877d0a8f1be6961db8e08ff435a7627e8bc7d6a |
| _result.json | 5450 | 2d81af966e78173a1f1f7096e863271847bd78da07110c33a79a12039dddd984 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| cohens_kappa | 0.224382 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "016_input", "origin": "RESEARCHER_INPUT", "path": "inputs/016_input.json", "rows": 1, "sha256": "9d3ddb9770146ab0b6544d1a85a2deae18c3fc291f7ca9b74d4d69733beb1e2e"}] |
| decisions_total | 147 |
| disagreement_count | 38 |
| excluded | 21 |
| included | 28 |
| mode | real |
| pending | 98 |
| percent_agreement | 0.741497 |
| prisma_conserved | True |
| reason_violations | 0 |
| records_total | 147 |
| self_test_passed | 151 |
| self_test_total | 151 |
| stage_binding_ok | True |
| unadjudicated_count | 38 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 016_input | inputs/016_input.json | RESEARCHER_INPUT | 9d3ddb9770146ab0b6544d1a85a2deae18c3fc291f7ca9b74d4d69733beb1e2e |

## 8. 复现命令

```bash
python -m research_agent run 16 --selftest
python 016_title_abstract_screening/s016_title_abstract_screening.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
