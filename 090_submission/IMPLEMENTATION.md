# 090 submission · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 090/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 提交投稿系统，记录稿件编号 |
| 输入 | 089 |
| 输出 | 投稿回执 + 稿件编号 |
| 产物路径 | outputs/090_submission_receipt.pdf |
| 验收标准 | 回执存档；作者信息与贡献声明一致；提交时间记录 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`090_submission/s090_submission.py`
- 是否需人工参与：`是`
- 独立自测：`python 090_submission/s090_submission.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:30+00:00 |
| 结束(UTC) | 2026-12-27T04:27:30+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 回执只归档研究者录入的投稿记录：没有联网、没有代替作者提交、没有编造稿件编号；作者—贡献一致性、提交时序、稿件编号与必填提交项逐项核对并留痕，缺项如实记为 pending。最终投稿事实与人工放行由作者本人确认。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| receipt_pdf_exists_and_is_pdf | 是 | 主产物 090_submission_receipt.pdf 字节 6671，PDF 头尾合法=True | 090_submission_receipt.pdf |
| pdf_xref_offsets_point_to_objects | 是 | 从 PDF 字节解析出 9 个对象偏移，逐个指向对应 'N 0 obj'=True | 090_submission_receipt.pdf |
| pdf_structure_validated | 是 | 字节级校验 all_ok=True，页数声明 2，内容流 2 个 | 090_submission_receipt.pdf |
| pdf_page_count_consistent | 是 | 布局记录页数 2，PDF 内声明 2，内容流 2 个 | 090_pdf_layout.json |
| companion_markdown_with_offline_notice | 是 | 同名 .md 4327 字符，含离线声明=True | 090_submission_receipt.md |
| structured_receipt_complete | 是 | 结构化回执区块 9/9 齐备，缺失 [] | 090_submission_receipt.json |
| author_contribution_consistency_recomputed | 是 | 未匹配作者 0 位、无主条目 0 条、顺序一致=True，重新计算一致 | 090_submission_receipt.json |
| every_author_appears_in_contribution_statement | 是 | 作者 3 位，全部出现在贡献声明正文=True，未出现者 [] | 090_submission_receipt.json |
| author_order_matches_statement_order | 是 | 贡献声明中出现的作者顺序 ['A-01', 'A-02', 'A-03']，与署名顺序一致=True | 090_submission_receipt.json |
| submission_time_recorded_and_ordered | 是 | 投稿时间 2026-11-15T09:42:00+08:00，时序状态 ok，定稿到投稿 55320 秒，回执签发 2026-11-15T09:45:00+08:00 | 090_submission_receipt.json |
| manuscript_number_valid_and_unique | 是 | 稿件编号 JSE-2026-000417，字符集=True，唯一=True | 090_submission_receipt.json |
| required_items_completeness_recomputed | 是 | 必填项 11 项，已提供 11，待补 [] | 090_checklist.csv |
| checklist_csv_matches_required_items | 是 | 清单 CSV 11 行，其中必填 11 项与固定清单一致 | 090_checklist.csv |
| author_map_csv_matches_author_count | 是 | 作者映射 CSV 3 行 / 作者 3 位 | 090_author_map.csv |
| offline_submission_declared | 是 | PDF 字节与中文全文均含离线声明标记，结构化回执含声明条目 | 090_submission_receipt.json |
| human_gate_state_recorded | 是 | 人工闸门状态 confirmed；确认人 Synth Author A；产物记录值 confirmed | 090_submission_receipt.json |
| upstream_availability_recorded_truthfully | 是 | 上游 089 可用=True，不可用原因已记录=True | 090_submission_receipt.json |
| verification_and_selftest_records_written | 是 | 内嵌自测 183/183 通过，核验记录登记 7 个产物 | 090_self_test.json |
| overall_state_consistent_with_components | 是 | 产物记录的总体状态 complete；由四项分项结论推出的状态 complete | 090_submission_receipt.json |
| complete_state_has_no_pending_items | 是 | 声明 complete 时待补项数 0；待补清单 [] | 090_checklist.csv |
| material_manifest_hashes_wellformed | 是 | 随稿材料 7 份，哈希格式不合规 []，未标记已提交 [] | 090_submission_receipt.json |
| upstream_material_crosscheck_consistent | 是 | 上游可用=True，对照可执行=True，对上 7 / 未对上 0，材料共 7 份 | 090_submission_receipt.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 7 项，一致=True | 090_verification.json |
| main_artifact_exists | 是 | 主产物 090_submission_receipt.pdf 存在 | 090_submission/outputs/090_submission_receipt.pdf |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_089'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 090_author_map.csv | 571 | bcbdba79330e6569102fbf225dd13333daf8a7c673d09fe74a15a5981fd8670c |
| 090_checklist.csv | 1109 | 85e9d302ca8074d267761a17c05b75c9d3500fa047ba69c9eeb8e7e295cc93a9 |
| 090_pdf_layout.json | 1518 | 484dc0a4c5279abdcb3823c19b567bb025e0d89e9f07c88ef03d5a093694724f |
| 090_self_test.json | 47797 | 6347555b335229ccad431d49bd39c8effb94b2e797cb10e6896f3f43c1b90850 |
| 090_submission_receipt.json | 12689 | 4b3e5222d61510a8b7e1560aec2baf528ba05b0c5322eb6f1b01281de2acc9e9 |
| 090_submission_receipt.md | 5967 | 6be503b603d4a733a4a9d6fd48e850a0c8bf6fac2dce0e19bc893bc512b8e38e |
| 090_submission_receipt.pdf | 6671 | 5ce3c468e50e88b02a79e7ebabd8066b0bed43bfafe007cad9ef8c87f4b30270 |
| 090_verification.json | 3677 | 5c42107708a93a623a9d9db933975556c1733a2ef998431b86643f4280c97500 |
| _manifest.json | 1757 | 8915cf32e5d7f7869473cb1a6f0cfd9e2358cad7d9f114b04f7071db4d3ee2b3 |
| _result.json | 8448 | 3b1c7f47898580abf61b21a93c10ddd0603ed32791441c9468f1730297bc19e4 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| author_matched_total | 3 |
| author_missing_total | 0 |
| author_total | 3 |
| contribution_consistent | True |
| data_origins | [{"name": "090_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/090_input.json", "rows": 1, "sha256": "5e91a64d2d66720978acc7c3339e3805bc74e9d53cd0be96ba194c1070a69e51"}, {"name": "upstream_089", "origin": "UPSTREAM_STEP_089", "path": "089_formatting/outputs/089_formatted", "rows": 10, "sha256": "1065d6af0e1af21399ec49bee8a0fe08b807e4bc4ab760b7174decd42f8098f2"}] |
| fingerprint | 1e5df1f7eb5b9449853fe9dd1407987ed8eb795d75e80fbf7ed02e51bb27356a |
| human_gate_state | confirmed |
| manuscript_number | JSE-2026-000417 |
| manuscript_number_status | ok |
| material_hashes_valid | True |
| material_total | 7 |
| mode | selftest |
| offline_submission | True |
| order_consistent | True |
| orphan_entry_total | 0 |
| overall_state | complete |
| pdf_byte_length | 6671 |
| pdf_page_count | 2 |
| pdf_validation_ok | True |
| required_item_pending | 0 |
| required_item_provided | 11 |
| required_item_total | 11 |
| requires_human_confirmation | True |
| self_test_passed | 183 |
| self_test_total | 183 |
| submitted_at | 2026-11-15T09:42:00+08:00 |
| timeline_gap_seconds | 55320 |
| timeline_status | ok |
| upstream_available | True |
| upstream_matched_total | 7 |
| upstream_missing_total | 0 |
| venue | Journal of Synthetic Examples |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 090_input | selftest_inputs/090_input.json | SYNTHETIC_SELFTEST | 5e91a64d2d66720978acc7c3339e3805bc74e9d53cd0be96ba194c1070a69e51 |
| upstream_089 | 089_formatting/outputs/089_formatted | UPSTREAM_STEP_089 | 1065d6af0e1af21399ec49bee8a0fe08b807e4bc4ab760b7174decd42f8098f2 |

## 8. 复现命令

```bash
python -m research_agent run 90 --selftest
python 090_submission/s090_submission.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
