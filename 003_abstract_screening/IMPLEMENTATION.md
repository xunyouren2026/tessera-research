# 003 abstract_screening · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 003/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 扫读 30-50 篇摘要，标记相关/可能相关/不相关 |
| 输入 | 002 检索结果 |
| 输出 | 带相关性标记的摘要清单 |
| 产物路径 | outputs/003_abstract_screening.csv |
| 验收标准 | 每篇有三档标记之一；相关+可能相关合计 >= 10 篇 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`003_abstract_screening/s003_abstract_screening.py`
- 是否需人工参与：`是`
- 独立自测：`python 003_abstract_screening/s003_abstract_screening.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:51:52+00:00 |
| 结束(UTC) | 2026-12-27T05:51:53+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 摘要、主题词与双人标记均来自输入材料；程序只做规范化、判重、可解释规则判定、一致性与 PRISMA 复算，不代写研究结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| screened_count_within_30_50 | 是 | 实际扫读并写入 CSV 的记录 40 篇，要求 [30,50] | 003_abstract_screening.csv |
| every_row_has_valid_tier | 是 | 40/40 行终裁值属于三档 | 003_abstract_screening.csv |
| included_count_at_least_min | 是 | 相关+可能相关合计 34（要求 >= 10） | 003_abstract_screening.csv |
| included_recomputable_from_csv | 是 | 从 CSV 复算纳入 34，统计结果 34 | 003_abstract_screening.csv |
| csv_row_count_matches_decisions | 是 | CSV 行数 40 应等于判定数 40 | 003_abstract_screening.csv |
| every_decision_has_explainable_reason | 是 | 40/40 条判定含可解释理由与规则号 | 003_decisions.json |
| doi_normalization_clean | 是 | 规范化后不合规 DOI 0 条 | 003_abstract_screening.csv |
| duplicates_resolved_consistently | 是 | 判重移除 1 条、簇 1 个；identified=41, screened=40 | 003_duplicates.json |
| prisma_identities_hold | 是 | identified=41, screened=40, removed=1, excluded=6, included=34 | 003_prisma.json |
| kappa_recomputable_from_csv | 是 | 从 CSV 双人标记复算 kappa=0.833795，产物记录 0.833795 | 003_agreement.json |
| disagreements_all_listed | 是 | CSV 分歧 3 条，清单 3 条；分歧全部经仲裁 True | 003_agreement.json |
| tally_and_ratios_recomputable | 是 | 计数 {'relevant': 5, 'possibly': 29, 'irrelevant': 6}；比例和 1.000000 | 003_stats.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容逐字段一致 | 003_abstract_screening.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 003_verification.json |
| markdown_declares_origin_and_criterion | 是 | Markdown 报告声明数据来源并回写原始验收标准 | 003_screening.md |
| module_self_test_all_passed | 是 | 内嵌自测 94/94 通过 | 003_self_test.json |
| main_artifact_exists | 是 | 主产物 003_abstract_screening.csv 存在 | 003_abstract_screening/outputs/003_abstract_screening.csv |
| declared_artifacts_exist | 是 | 声明产物 10 个，实际存在 10 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 003_abstract_screening.csv | 23658 | e5c3f6a0efb8d3818a5f08c42c7c6ff45d2232724806889bfdf4b9ae220424e6 |
| 003_abstract_screening.json | 128783 | abe31ddefb3ef52fe1989b5c093a7969ce991638c5ee0811acff28cc4e9c99c9 |
| 003_agreement.json | 1296 | 0ab795611b19eebcaeaafafd4b230ebd9ff359da07db8505ad1f87395587d33c |
| 003_decisions.json | 23580 | d161de6ce02010552b2d3c3df2327a21cdeed6540969910e583e0cc96c840172 |
| 003_duplicates.json | 320 | 2e1f84c079455efa9cae7024815f053521972b046dc6f9a3166238d47054e976 |
| 003_prisma.json | 421 | 84a293d74c423dce69022b227e0d05b3bb04f5e9ff8edb7d1211f733ccba4bd4 |
| 003_screening.md | 5553 | d36435a45d54ee086e25d5dc5e8a5a76fca8230b6a01125ddb500e846e8c4d9b |
| 003_self_test.json | 53416 | 516ff82e36b87d05b45f819e9423ee4294a47843d6e12709286d79250fbb86ac |
| 003_stats.json | 865 | 4e90377e272daef6e3eaf9dcf41efcef8db6de741813fa9ae412c109f4b5ee3f |
| 003_verification.json | 1003 | 4cf6ba65bb97b0c58450fc7089af4bc098b5698560558212d377ad6f88fe4469 |
| _manifest.json | 2156 | 8c3e524b1b3bba1ef00917219d56c5a828512af347d42a81c88bd0ff65816e40 |
| _result.json | 5486 | 676c56e2fa81e7a2ef2c0f700e609d267a28a9e3907fa257fe9fa26a4aae3e4e |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| cohens_kappa | 0.833795 |
| counts | {"irrelevant": 6, "possibly": 29, "relevant": 5} |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "003_input", "origin": "RESEARCHER_INPUT", "path": "inputs/003_input.json", "rows": 1, "sha256": "c3ba9265fe1539089fc52e93df939187ea724e6f6f75e5534ef1ce3f035df1a1"}] |
| decision_count | 40 |
| disagreement_count | 3 |
| duplicates_removed | 1 |
| identified_count | 41 |
| include_count | 34 |
| mode | real |
| prisma_balance_ok | True |
| prisma_identity_ok | True |
| screened_count | 40 |
| self_test_passed | 94 |
| self_test_total | 94 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 003_input | inputs/003_input.json | RESEARCHER_INPUT | c3ba9265fe1539089fc52e93df939187ea724e6f6f75e5534ef1ce3f035df1a1 |

## 8. 复现命令

```bash
python -m research_agent run 3 --selftest
python 003_abstract_screening/s003_abstract_screening.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
