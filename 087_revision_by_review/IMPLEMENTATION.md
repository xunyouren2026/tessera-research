# 087 revision_by_review · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 087/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 按模拟审稿修改，逐条记录改了什么 |
| 输入 | 086 |
| 输出 | 修订稿 + 逐条修改记录 |
| 产物路径 | outputs/087_revision_log.md |
| 验收标准 | major 100% 闭环；minor 有采纳/不采纳理由；修改可 diff |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`087_revision_by_review/s087_revision_by_review.py`
- 是否需人工参与：`是`
- 独立自测：`python 087_revision_by_review/s087_revision_by_review.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:30+00:00 |
| 结束(UTC) | 2026-12-27T04:27:30+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 修订稿与修订动作均由研究者提供；程序核对了 major 闭环、minor 理由与两稿 diff，但逐条回复是否真正回应学术问题仍须作者与导师人工确认 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_report_complete | 是 | 主产物 9827 字符（下限 3500），必需小节 8/8 齐备 | 087_revision_log.md |
| revised_manuscript_consistent | 是 | 章节标题 7 个，章节齐备=True，正文逐节落地=True | 087_revised_manuscript.md |
| major_closure_complete | 是 | major 6 条，全部闭环=True，记录闭环率 1.0 | 087_closure.csv |
| major_closure_recomputed | 是 | 重算 6 条 major 的闭环状态，不一致 无 | 087_closure.csv |
| minor_reason_complete | 是 | minor 6 条，未闭环 1 条，理由不合格 无 | 087_closure.csv |
| closure_table_covers_all_issues | 是 | CSV 13 行 / 意见 13 条，顺序一致=True | 087_closure.csv |
| disposition_totals_consistent | 是 | 处置合计 13 / 动作 13；重复认领 无；未知动作引用 无 | 087_revision.json |
| global_diff_recomputed | 是 | 重算增删行/相似度，不一致 无 | 087_section_diff.csv |
| section_diff_recomputed | 是 | 分节 6 行，重算不一致 无 | 087_section_diff.csv |
| accepted_actions_located | 是 | 采纳类动作定位失败 无（共 11 条） | 087_revised_manuscript.md |
| diff_corroborates_every_accepted_action | 是 | 缺少 diff 佐证的动作 无 | 087_section_diff.csv |
| unregistered_changes_declared | 是 | 重算未申报块 1 个，记录 1 个，报告逐块列出=True | 087_revision_log.md |
| major_quotes_retired | 是 | 带原句的 major 5 条，原句仍残留 无 | 087_revision_log.md |
| report_blocks_consistent | 是 | 判据段=True，闭环段=True，major 段=True，minor 段=True | 087_revision_log.md |
| fingerprint_recomputable | 是 | 重算 d039dc2f0fda71b7… vs 记录 d039dc2f0fda71b7… | 087_revision.json |
| upstream_snapshots_truthful | 是 | 上游 1 个，异常 无，可用 1 个 | 087_revision.json |
| upstream_match_consistent | 是 | 本地 13 条，匹配 13 / 缺失 0 / 上游多出 10 | 087_revision.json |
| acceptance_criteria_recomputable | 是 | 判据 3 行，不满足/不可复算 无 | 087_revision.json |
| module_self_test_sufficient | 是 | 内嵌自测 97/97 通过，要求 >= 40 且全过 | 087_self_test.json |
| mode_notice_consistent | 是 | 模式 selftest，合成声明=存在 | 087_revision_log.md |
| human_confirmation_disclaimer | 是 | requires_human=True 且报告含两条人工确认声明 | 087_revision_log.md |
| word_counts_recomputed | 是 | 原稿 334 词 / 修订稿 540 词，变化率 0.616766 | 087_revision.json |
| main_artifact_exists | 是 | 主产物 087_revision_log.md 存在 | 087_revision_by_review/outputs/087_revision_log.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 22 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_086'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 087_closure.csv | 3500 | 48c0be2bf57787018a51da5083527c13dc9bd7f31d4cb341ea882501e0bffd50 |
| 087_revised_manuscript.md | 2300 | 9ee51ce3270a16e6301fddc7822dd6c9bb9ac9461d490d24438f2fb67e083d63 |
| 087_revision.json | 42123 | 486ea61dcecf2b50d59ff24d652d513fda6cd6d7785cb725c11b9cfebca31819 |
| 087_revision_log.md | 15601 | c151461e93c0c8281b5a585c65d93cd9ecfbaccb5a2e82cb8f2d90b8a2a54f33 |
| 087_section_diff.csv | 583 | c20a507d1df46c8d17a31b1c805015f9e45795ae30b2ed3e9c82aa73f94d1283 |
| 087_self_test.json | 41855 | 66c89d8bedcaf0319fb767f9fcced84f40de31fa1c9589cacd50cd246fb9e263 |
| 087_verification.json | 2998 | 11dcc5f3c74663d783bd3255043533777bf1f8f16e81ffded817069497158580 |
| _manifest.json | 1534 | 7089603cf8541745e561f6f27bf1392ddf0f836af675c71199888afff1383061 |
| _result.json | 7306 | b6693638d69ddaa974716d78e674648e17b8eaa4db308435c7b714e17b1aab8d |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| accepted_total | 11 |
| action_total | 13 |
| added_lines | 12 |
| changed_sections | 5 |
| criteria_failed | 0 |
| data_origins | [{"name": "087_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/087_input.json", "rows": 1, "sha256": "5eb1378f8ef3a347fedd4f8d73858bb33e7ec3a56038587ba68911223c8ee9c1"}, {"name": "upstream_086", "origin": "UPSTREAM_STEP_086", "path": "086_simulated_review/outputs/086_sim_review.md", "rows": 1, "sha256": "9af6c9c2bacd5cfafa5612c71ccadefe511dfed8742d9be75f37ae4c4358ebf9"}] |
| deferred_total | 1 |
| fingerprint | d039dc2f0fda71b7c36c0c3b8de7356dde02ad51ce784df9e1a98fc95500f51c |
| info_total | 1 |
| issue_total | 13 |
| major_closed | 6 |
| major_closure_rate | 1.0 |
| major_total | 6 |
| minor_closed | 5 |
| minor_justified | 1 |
| minor_total | 6 |
| minor_unjustified | 0 |
| mode | selftest |
| orphan_actions | 0 |
| partial_total | 0 |
| quote_residual | 0 |
| quote_total | 5 |
| rejected_total | 1 |
| removed_lines | 8 |
| requires_human_confirmation | True |
| self_test_passed | 97 |
| self_test_total | 97 |
| similarity | 0.623123 |
| similarity_method | difflib_ratio |
| unregistered_blocks | 1 |
| unregistered_lines | 1 |
| upstream_available | 1 |
| upstream_matched | 13 |
| upstream_missing | 0 |
| word_growth | 0.616766 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 087_input | selftest_inputs/087_input.json | SYNTHETIC_SELFTEST | 5eb1378f8ef3a347fedd4f8d73858bb33e7ec3a56038587ba68911223c8ee9c1 |
| upstream_086 | 086_simulated_review/outputs/086_sim_review.md | UPSTREAM_STEP_086 | 9af6c9c2bacd5cfafa5612c71ccadefe511dfed8742d9be75f37ae4c4358ebf9 |

## 8. 复现命令

```bash
python -m research_agent run 87 --selftest
python 087_revision_by_review/s087_revision_by_review.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
