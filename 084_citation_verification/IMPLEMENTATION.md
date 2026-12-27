# 084 citation_verification · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 084/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 逐条核查引用真实性与支持度 |
| 输入 | 082 参考文献 |
| 输出 | 引用核查报告 |
| 产物路径 | outputs/084_citation_check.json |
| 验收标准 | 每条引用有存在性+支持度结论；格式错误/不支持项列修订清单 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`084_citation_verification/s084_citation_verification.py`
- 是否需人工参与：`否`
- 独立自测：`python 084_citation_verification/s084_citation_verification.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:29+00:00 |
| 结束(UTC) | 2026-12-27T04:27:29+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 逐条给出存在性（离线元数据口径）与支持度结论；未联网核验，DOI 格式合法不等于文献存在；修订清单由字段问题与不支持/弱支持/断章取义项推导 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_reference_has_both_conclusions | 是 | 题录 6 条，均含存在性结论与非空说明、支持度结论=True | 084_citation_check.json |
| every_citation_has_support_conclusion | 是 | 正文引用 9 条，均含支持度结论与说明=True | 084_citation_details.csv |
| existence_verdict_recomputable | 是 | 逐条重算存在性结论与记录一致=True（6 条） | 084_citation_check.json |
| doi_flags_recomputed | 是 | 重算 DOI 合规 6 条，记录 6，逐条一致=True | 084_citation_check.json |
| support_scores_recomputed | 是 | 重算 9 条已解析引用的支持度，不一致 无 | 084_citation_check.json |
| revision_list_covers_issues | 是 | 问题 4 项需修订，清单 4 项，逐项一致=True | 084_revision_list.csv |
| revision_csv_matches_json | 是 | CSV 4 行 / JSON 4 项，ID 与代码逐行一致=True | 084_revision_list.csv |
| detail_csv_matches_citations | 是 | 明细 CSV 9 行 / 引用 9 条；逐行一致=True | 084_citation_details.csv |
| stats_consistent | 是 | 存在性分项和 6/6，支持度分项和 9/9，严重度和 5/5 | 084_citation_check.json |
| constraint_table_recomputable | 是 | 约束 12 行，必备项齐备=True，逐行可复算=True，未通过 0 项 | 084_citation_check.json |
| fingerprint_recomputable | 是 | 重算 4fa5f4cfef54799e… vs 记录 4fa5f4cfef54799e… | 084_citation_check.json |
| report_states_conclusions_and_scope | 是 | 存在性段落含 6/6 个键，支持度段落非空=True，报告含未联网声明=True | 084_citation_check.md |
| network_scope_declared | 是 | scope=offline_metadata_rules_only，network_checked=False | 084_citation_check.json |
| citation_resolution_consistent | 是 | 9 条引用与题录键集合一致，悬空项均标注 citation_dangling=True | 084_citation_check.json |
| upstream_record_consistent | 是 | 上游 082_full_draft_v1/outputs/082_references.csv SHA 一致=True，键匹配 0 | 084_citation_check.json |
| mode_notice_consistent | 是 | 模式 selftest，合成声明=存在 | 084_citation_check.md |
| module_self_test_sufficient | 是 | 内嵌自测 149/149 通过，要求 >= 40 且全过 | 084_self_test.json |
| main_artifact_exists | 是 | 主产物 084_citation_check.json 存在 | 084_citation_verification/outputs/084_citation_check.json |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_082'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 084_citation_check.json | 60932 | dcc9fb0aeb8554003ff9e5016a039bf00a04c44f1bd9949b2c12a76f655e361d |
| 084_citation_check.md | 11037 | a44e5740ebf23c0b8448dd26694c8defaedb48e58118db12bd51a194287e6377 |
| 084_citation_details.csv | 1034 | f209f7ea2fba52dd82e09c80f53ff194e430a9342f9268cad85dce64a87f2b44 |
| 084_revision_list.csv | 836 | 66d08a789a251643081a9bc59ed132c7ada2a69c0815d4291feba29c63dc1483 |
| 084_self_test.json | 174223 | fe8e811b8a9336bd6732e8ca262ab88a379617f45ce58848f96beb78ece658f4 |
| 084_verification.json | 2970 | 432678b2370f0b94874d90e4327be5d7d9788e202f76f3ebe39bbd9c583854f5 |
| _manifest.json | 1340 | 371d6c3d4663b27029143dc309380ececbf3098d5bdd55202cdd3afd16096c3b |
| _result.json | 6533 | 4fbe68f157d8c41be2b295ff82d2a5ff6f47ab108cfab5a25d20813651741271 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| citation_total | 9 |
| constraint_failed | 0 |
| constraint_total | 12 |
| dangling_total | 0 |
| data_origins | [{"name": "084_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/084_input.json", "rows": 1, "sha256": "020ab775f6268ec93cc8e8406618bba5057ff22744af973038aeb2e540984daa"}, {"name": "upstream_082", "origin": "UPSTREAM_STEP_082", "path": "082_full_draft_v1/outputs/082_draft_v1.pdf", "rows": 1, "sha256": "b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa"}] |
| doi_valid_rate | 1.0 |
| error_total | 0 |
| existence_consistent_rate | 1.0 |
| fingerprint | 4fa5f4cfef54799e1f590dc2f92911c6288ee78fe146a4e55af9dece2126f600 |
| info_total | 2 |
| issue_total | 5 |
| mode | selftest |
| network_checked | False |
| out_of_context_total | 0 |
| reference_total | 6 |
| revision_total | 4 |
| score_max | 0.922581 |
| score_mean | 0.899333 |
| score_min | 0.875472 |
| self_test_passed | 149 |
| self_test_total | 149 |
| support_classified_rate | 1.0 |
| uncited_total | 0 |
| unsupported_rate | 0.0 |
| upstream_available | True |
| upstream_missing_keys | 6 |
| verification_scope | offline_metadata_rules_only |
| warning_total | 3 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 084_input | selftest_inputs/084_input.json | SYNTHETIC_SELFTEST | 020ab775f6268ec93cc8e8406618bba5057ff22744af973038aeb2e540984daa |
| upstream_082 | 082_full_draft_v1/outputs/082_draft_v1.pdf | UPSTREAM_STEP_082 | b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa |

## 8. 复现命令

```bash
python -m research_agent run 84 --selftest
python 084_citation_verification/s084_citation_verification.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
