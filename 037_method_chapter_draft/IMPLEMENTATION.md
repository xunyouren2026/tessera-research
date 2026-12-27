# 037 method_chapter_draft · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 037/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 写研究设计章节 |
| 输入 | 026-036 |
| 输出 | 方法章节稿 |
| 产物路径 | outputs/037_method_chapter.md |
| 验收标准 | 写到他人可复现；标注哪些决策来自 pilot 失败点 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`037_method_chapter_draft/s037_method_chapter_draft.py`
- 是否需人工参与：`否`
- 独立自测：`python 037_method_chapter_draft/s037_method_chapter_draft.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:41+00:00 |
| 结束(UTC) | 2026-12-27T04:37:41+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 章节、决策、文献键、术语与数字声明均来自输入材料；程序只做结构化、可复现性核查与验收，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| section_schema_complete | 是 | 缺漏 []，顺序 正确，重复 []，越界 [] | 037_method_chapter.json |
| numbering_continuity | 是 | 前缀 [3]，二级编号 [1, 2, 3, 4, 5, 6, 7, 8]，期望 [1, 2, 3, 4, 5, 6, 7, 8] | 037_method_chapter.json |
| all_sections_reproducible | 是 | 不可复现章节 []（共 8 节） | 037_reproducibility.csv |
| citation_keys_all_resolved | 是 | 已引用 ['R01', 'R02', 'R03', 'R04']，悬空 []，未用 [] | 037_method_chapter.json |
| provenance_no_dangling | 是 | provenance 问题 0 项，绑定问题 0 项 | 037_decision_provenance.csv |
| failure_point_ratio_recomputed | 是 | 复算 0.6，产物记录 0.6 | 037_method_chapter.json |
| glossary_consistent | 是 | 术语表问题 0 项 | 037_method_chapter.json |
| number_unit_consistent | 是 | 未知对 0，漏引 0，冲突 0 | 037_number_units.csv |
| version_fingerprint_matches | 是 | 复算 66e85d22cab88dc3…，产物 66e85d22cab88dc3… | 037_method_chapter.json |
| main_markdown_contains_all_sections | 是 | 主产物 11946 字符，覆盖 8/8 个章节标题 | 037_method_chapter.md |
| report_annotates_pilot_decisions | 是 | 失败点决策 3 项，ID 全部出现在主产物 | 037_method_chapter.md |
| structured_json_roundtrip | 是 | 由结构化产物重建后与原文逐字段一致 | 037_method_chapter.json |
| self_test_record_all_passed | 是 | 自测 81/81 通过 | 037_self_test.json |
| provenance_csv_row_count_matches | 是 | 溯源表 5 行，决策 5 条 | 037_decision_provenance.csv |
| reproducibility_csv_row_count_matches | 是 | 逐节表 8 行，章节 8 节 | 037_reproducibility.csv |
| upstream_availability_recorded | 是 | 035 可用 True，036 可用 True（缺失不伪造） | 037_verification.json |
| verification_record_complete | 是 | 核验记录含 9/9 个必需字段 | 037_verification.json |
| main_artifact_exists | 是 | 主产物 037_method_chapter.md 存在 | 037_method_chapter_draft/outputs/037_method_chapter.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_035', 'UPSTREAM_STEP_036'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 037_audit_trail.jsonl | 3529 | 9088012958f8243d8a1af76540b9fd52835e7b9a9c1c955dd6de40ab5f0d8513 |
| 037_decision_provenance.csv | 1443 | 1e3e3b90e60e013ca5a654fc9b6dd97dcbbff8726da5cca038accc55d83cb941 |
| 037_method_chapter.json | 26376 | 8ce878e2f1769bb6098a2890be2a4cfed6c4d0641bc1440a1f091d434bbb895d |
| 037_method_chapter.md | 20300 | 6c8fd7cd877822d13e06a727e5de70aab772cdc1f739f354df6a05f49a528178 |
| 037_number_units.csv | 378 | 1f93b6d9151b04ec5ab9f2fe88b14642a5517f198e4e0bfa888ebf07d046cd57 |
| 037_reproducibility.csv | 542 | 976d58c2d047c3e4e6c5e732ea4972eb5f24f84aea50c84c5c10b2ba8e97a076 |
| 037_self_test.json | 10887 | aa06b04b3e0a5c2ac9e972be805245d88e0682daead1e3becc7f85824407b0be |
| 037_verification.json | 3291 | caa68ada52fadacb8dcb96f004e895497e596cb2f566f516870d4453555b38cf |
| _manifest.json | 1760 | 020ffad7fc93ebaf80349934aa0d2591e73c416289dedd8b70b26c096233eb48 |
| _result.json | 6121 | f7d9fffd41810dd6fc8504e8ca561dc410aab2f551d81301333b6a3b73bf07fe |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "037_input", "origin": "RESEARCHER_INPUT", "path": "inputs/037_input.json", "rows": 1, "sha256": "d3c0cc333eeb3948276f03e6572d98ffb9e60ec90ce7535118c01203fff6dfa2"}, {"name": "upstream_035", "origin": "UPSTREAM_STEP_035", "path": "035_failure_point_log/outputs/035_failures.jsonl", "rows": 1, "sha256": "d8689db3e3b0fa67f4d665b5b49a5d85bbf4e05b7c37d787e435ee8551194ca3"}, {"name": "upstream |
| decision_count | 5 |
| failure_point_decision_count | 3 |
| failure_point_decision_ratio | 0.6 |
| mode | real |
| non_reproducible_sections | 0 |
| reproducibility_index | 1.0 |
| section_count | 8 |
| self_test_passed | 81 |
| self_test_total | 81 |
| upstream_035_available | True |
| upstream_036_available | True |
| version_fingerprint | 66e85d22cab88dc303e7b3d6923f306bbe1957e7deaa3ed17cd9408467382775 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 037_input | inputs/037_input.json | RESEARCHER_INPUT | d3c0cc333eeb3948276f03e6572d98ffb9e60ec90ce7535118c01203fff6dfa2 |
| upstream_035 | 035_failure_point_log/outputs/035_failures.jsonl | UPSTREAM_STEP_035 | d8689db3e3b0fa67f4d665b5b49a5d85bbf4e05b7c37d787e435ee8551194ca3 |
| upstream_036 | 036_design_revision/outputs/036_design_v2.md | UPSTREAM_STEP_036 | 0ca72446685eb6ba00decc2cdcaa98499ab8feb1cfb1b5b298589893273bfb16 |

## 8. 复现命令

```bash
python -m research_agent run 37 --selftest
python 037_method_chapter_draft/s037_method_chapter_draft.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
