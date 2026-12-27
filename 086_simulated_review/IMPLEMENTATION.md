# 086 simulated_review · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 086/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 同行模拟审稿，按真实标准写意见 |
| 输入 | 082-085 |
| 输出 | 模拟审稿意见（分 major/minor） |
| 产物路径 | outputs/086_sim_review.md |
| 验收标准 | 按目标 venue 标准；major 意见逐条可执行；不写空泛意见 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`086_simulated_review/s086_simulated_review.py`
- 是否需人工参与：`是`
- 独立自测：`python 086_simulated_review/s086_simulated_review.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:29+00:00 |
| 结束(UTC) | 2026-12-27T04:27:30+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 模拟审稿意见由规则库与 venue 标准计算生成；major 意见均带位置/理由/动作三要素，但结论仍须作者与导师人工研判，程序不替人评审、不代表期刊决定 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_report_complete | 是 | 主产物 18540 字符，必需章节 4/4 齐备 | 086_sim_review.md |
| rubric_weights_sum_to_one | 是 | 5 个维度，权重和 1.0，容差 1e-06 | 086_review.json |
| every_dimension_scored_once | 是 | 评分 5 项 / 标准 5 项，维度集合一致=True | 086_rubric_scores.csv |
| dimension_scores_recomputed | 是 | 重算 5 个维度分，不一致 无 | 086_rubric_scores.csv |
| weighted_score_recomputed | 是 | 重算加权分 1.61 vs 记录 1.61 | 086_rubric_scores.csv |
| decision_recomputed | 是 | 记录 reject / 重算 reject | 086_review.json |
| major_three_elements_recomputed | 是 | major 12 条，三要素重算不合格 无 | 086_issues.jsonl |
| major_all_actionable | 是 | major 12 条，标记可执行 12，统计不可执行 0 | 086_issues.jsonl |
| no_vague_major_opinion | 是 | 空泛 major 0 条（统计 0） | 086_sim_review.md |
| issue_ids_unique_and_sections_valid | 是 | 23 条意见，唯一=True，未知章节 无 | 086_issues.jsonl |
| severity_distribution_consistent | 是 | 分项和 23 / 意见 23 / 统计 23 | 086_review.json |
| issues_jsonl_matches_json | 是 | JSONL 23 行 / JSON 23 项，逐条一致=True | 086_issues.jsonl |
| scores_csv_matches_json | 是 | CSV 5 行 / JSON 5 项，逐行一致=True | 086_rubric_scores.csv |
| report_lists_every_major_with_action | 是 | major 段含编号 12/12，含动作 12/12 | 086_sim_review.md |
| upstream_snapshots_truthful | 是 | 上游 4 个，异常 无，可用 4 个 | 086_review.json |
| constraint_table_recomputable | 是 | 约束 13 行，必备项齐备=True，逐行可复算=True，未通过 0 项 | 086_review.json |
| fingerprint_recomputable | 是 | 重算 fb880764ab15576c… vs 记录 fb880764ab15576c… | 086_review.json |
| module_self_test_sufficient | 是 | 内嵌自测 134/134 通过，要求 >= 40 且全过 | 086_self_test.json |
| mode_notice_consistent | 是 | 模式 selftest，合成声明=存在 | 086_sim_review.md |
| human_review_disclaimer_present | 是 | requires_human=True 且报告含两条人工复核声明 | 086_sim_review.md |
| main_artifact_exists | 是 | 主产物 086_sim_review.md 存在 | 086_simulated_review/outputs/086_sim_review.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 5 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_082', 'UPSTREAM_STEP_083', 'UPSTREAM_STEP_084', 'UPSTREAM_STEP_085'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 086_issues.jsonl | 23970 | 4b845550545ebedd825459e814d669b93ec027bbb100284cfa6affbc7bcf24cf |
| 086_review.json | 86430 | f9747dec6e4fab9985ea2b1d4bc53659eba8ee330413a0abc92d1f53cf1d4ce5 |
| 086_rubric_scores.csv | 877 | ff252c4c5f5b68ba13d85689729a3171bf1e119b60bb57b782b3133465504ee9 |
| 086_self_test.json | 159270 | c319049760eb3a2f0f71b1fa0bbd6899c74d7b21bf4d2ac54ae5065397c44ad7 |
| 086_sim_review.md | 33347 | aea5d2b1e13aaecfa838b09f94598cf484381534fa6589922b132ce11899bda8 |
| 086_verification.json | 5059 | 36863ace40750f83c52b74eded795d3e6241cc9fc9a9a4cc4c337bc01e60ac0b |
| _manifest.json | 1321 | 9545c4d245366af734f905a38faafebf0445e8fd7809f3f03f6ed6c58afee781 |
| _result.json | 7509 | b1f79b706d663991363705dd3bf152c837c33a0887c767386406f36f50fd8f13 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| constraint_failed | 0 |
| constraint_total | 13 |
| data_origins | [{"name": "086_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/086_input.json", "rows": 1, "sha256": "53fe434f5518a1b610206826517c4be58430d9f44b87bb7742f4732e85167517"}, {"name": "upstream_082", "origin": "UPSTREAM_STEP_082", "path": "082_full_draft_v1/outputs/082_draft_v1.pdf", "rows": 1, "sha256": "b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa"}, {"name": "ups |
| decision | reject |
| decision_label | 拒稿（reject） |
| dimension_total | 5 |
| duplicates_dropped | 0 |
| fingerprint | fb880764ab15576c16c3bc5a3e77487d17ab16b290237dce31f9993c31835338 |
| info_total | 2 |
| issue_total | 23 |
| major_actionable | 12 |
| major_not_actionable | 0 |
| major_total | 12 |
| min_dimension_score | 0.0 |
| minor_total | 9 |
| mode | selftest |
| required_signal_total | 10 |
| requires_human_review | True |
| satisfied_signal_total | 5 |
| section_total | 5 |
| self_test_passed | 134 |
| self_test_total | 134 |
| signal_coverage | 0.5 |
| upstream_available | 4 |
| upstream_blockers | 1 |
| upstream_issues | 7 |
| vague_major | 0 |
| weighted_score | 1.61 |
| words_total | 373 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 086_input | selftest_inputs/086_input.json | SYNTHETIC_SELFTEST | 53fe434f5518a1b610206826517c4be58430d9f44b87bb7742f4732e85167517 |
| upstream_082 | 082_full_draft_v1/outputs/082_draft_v1.pdf | UPSTREAM_STEP_082 | b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa |
| upstream_083 | 083_abstract_intro/outputs/083_abstract_intro.md | UPSTREAM_STEP_083 | a72247dece2aef9af9471cafe0b29aa66bd28c7fbbe15dd3d3df20d5227f7823 |
| upstream_084 | 084_citation_verification/outputs/084_citation_check.json | UPSTREAM_STEP_084 | ce6769d873dc501d9dd0980403377de50c3f7ef54f3a1d569cf3e8c95f0dd6e5 |
| upstream_085 | 085_internal_consistency/outputs/085_consistency.json | UPSTREAM_STEP_085 | a859cdd46451cdd6b77bbb0a185cbfb3a473a54723e9974e48f87f7b8e49828d |

## 8. 复现命令

```bash
python -m research_agent run 86 --selftest
python 086_simulated_review/s086_simulated_review.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
