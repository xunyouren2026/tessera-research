# 096 resubmission · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 096/100 |
| 阶段 | 阶段八：返修、答辩与结题（093-100） |
| 职责 | 提交返修稿，等待最终决定 |
| 输入 | 095 |
| 输出 | 返修提交回执 |
| 产物路径 | outputs/096_resubmission.pdf |
| 验收标准 | 修订版与回复信一一对应；提交记录存档 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`096_resubmission/s096_resubmission.py`
- 是否需人工参与：`是`
- 独立自测：`python 096_resubmission/s096_resubmission.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:37+00:00 |
| 结束(UTC) | 2026-12-27T04:27:37+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 回执只归档研究者录入的返修提交记录：没有联网、没有代替作者提交、没有编造稿件编号或提交时间；修订稿与回复信的对应关系逐条定位核对、反向覆盖差集必须为空、提交记录按版本与时间核对并以哈希链存档、文件清单摘要逐份独立复算。最终决定仍由期刊与审稿人作出。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| resubmission_pdf_exists_and_is_pdf | 是 | 主产物 096_resubmission.pdf 字节 8702，PDF 头尾合法=True | 096_resubmission.pdf |
| pdf_xref_offsets_point_to_objects | 是 | 从 PDF 字节解析出 11 个对象偏移，逐个指向对应 'N 0 obj'=True | 096_resubmission.pdf |
| pdf_structure_validated | 是 | 字节级校验 all_ok=True，页数声明 3，内容流 3 个 | 096_resubmission.pdf |
| pdf_page_count_consistent | 是 | 布局记录页数 3，PDF 内声明 3，内容流 3 个 | 096_pdf_layout.json |
| companion_markdown_with_offline_notice | 是 | 同名 .md 5244 字符，含离线声明=True | 096_resubmission.md |
| structured_receipt_complete | 是 | 结构化回执区块 14/14 齐备，缺失 [] | 096_resubmission.json |
| correspondence_recomputed_matches | 是 | 正向=True，反向=True，最大匹配 4，重新计算一致 | 096_resubmission.json |
| every_response_location_located_in_manuscript | 是 | 回应条目 4 条，全部定位成功=True，未定位 [] | 096_resubmission.json |
| reverse_coverage_difference_empty | 是 | 未被任何回应解释的修订 0 条：[]；修订总数 4 | 096_correspondence.csv |
| submission_record_archived_monotonic_and_unique | 是 | 版本单调=True，本次版本 2，历史最高 1，编号唯一=True | 096_resubmission.json |
| submission_time_not_before_final_letter | 是 | 提交时间 2026-11-16T10:30:00+08:00，回复信定稿 2026-11-16T09:00:00+08:00，存档状态 ok | 096_resubmission.json |
| manuscript_number_status_recorded | 是 | 稿件编号 SJR-2026-0042，核对状态 ok，唯一=True | 096_resubmission.json |
| submission_ledger_hash_chain_consistent | 是 | 台账长度 2，链自检=True，链头 52b7568aabd71120 | 096_archive_ledger.jsonl |
| file_manifest_sha256_independently_recomputed | 是 | 清单 3 份，摘要复算一致 3 份，字节数一致 3 份 | 096_file_manifest.csv |
| manifest_content_cross_check_consistent | 是 | 内容印证可执行=True，一致=True，锚点缺失 [] | 096_resubmission.json |
| correspondence_csv_matches_response_entries | 是 | 对应核对表 CSV 4 行 / 回复条目 4 条 | 096_correspondence.csv |
| archive_csv_matches_ledger_length | 是 | 存档表 CSV 2 行 / 台账长度 2 | 096_submission_archive.csv |
| commitments_linked_to_response_entries | 是 | 承诺 3 条，挂不上回复信 0 条，无修订支撑 0 条 | 096_resubmission.json |
| offline_resubmission_declared | 是 | PDF 字节与中文全文均含离线声明标记，结构化回执含声明条目 | 096_resubmission.json |
| human_gate_state_recorded | 是 | 人工闸门状态 confirmed；确认人 Synth Author A；产物记录值 confirmed | 096_resubmission.json |
| upstream_availability_recorded_truthfully | 是 | 上游 095 可用=True，不可用原因已记录=True | 096_resubmission.json |
| upstream_comment_id_crosscheck_consistent | 是 | 上游对照可执行=True，共有意见编号 4 个，仅本步出现 []，仅上游出现 ['C-05', 'C-06'] | 096_resubmission.json |
| verification_and_selftest_records_written | 是 | 内嵌自测 223/223 通过，核验记录登记 9 个产物 | 096_self_test.json |
| overall_state_consistent_with_components | 是 | 产物记录的总体状态 complete；由分项结论重新推出的状态 complete | 096_resubmission.json |
| complete_state_has_no_pending_archive_fields | 是 | 声明 complete 时待补字段数 0；待补清单 [] | 096_resubmission.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 7 项，一致=True | 096_verification.json |
| correspondence_table_agrees_with_json_rows | 是 | CSV 中定位成功 4 行 / JSON 中 4 行，总行数 4 vs 4 | 096_correspondence.csv |
| main_artifact_exists | 是 | 主产物 096_resubmission.pdf 存在 | 096_resubmission/outputs/096_resubmission.pdf |
| declared_artifacts_exist | 是 | 声明产物 10 个，实际存在 10 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 27 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_095'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 096_archive_ledger.jsonl | 741 | a1ff9f4989be4ddd36fdb0ac8efcac09c104f48c39033f65625a0142913fe4f2 |
| 096_correspondence.csv | 622 | 4b44aea4cdba63ebe969e9c4da6e33e6d3a557767897f2b8ba696137e37152e1 |
| 096_file_manifest.csv | 621 | 53ea5ed588506abd6228391c81e728799f3427a273e93a802f67661daec76974 |
| 096_pdf_layout.json | 1552 | 38f1b3c30edd20131aa8850030262e25d604931e08c192ffd4f1b3ec2eb62bf7 |
| 096_resubmission.json | 18640 | 4279147d4e3814444382f47c7ae62c759602d8c62f16876fcbf291af9f56d478 |
| 096_resubmission.md | 7626 | 74a18f71dd6808963e797b03dbbf9d32102dcfa727488cd484f33dea661e3ed9 |
| 096_resubmission.pdf | 8702 | 43f3379cd2944d998ff6cea0c32a7bf9f9638a3934c8f4f5c8ccccb6b7f1ebd1 |
| 096_self_test.json | 58596 | 4e90d422a0e429fb134e4062f17cf9a9d4642a04b07faa16107a6e67a0ad080f |
| 096_submission_archive.csv | 566 | 0b3ac449529622b6adb0aa55c7654d9349731611caaaa0bf23cb702e5867c664 |
| 096_verification.json | 4068 | 06bd768fa5c2469e5eaa58499d5c6bd8d3f0b8176cdb9427d806eb5c7b3a4589 |
| _manifest.json | 2171 | d4369d68be37a6139f8e70f6a10adaa59df7c22b3bc6a3dd81a4b7a9a298529a |
| _result.json | 9442 | 86031d4ac9e47fbc63a4c426cdacb7c213fab2067d46a6bc2cd65ecd8363dea0 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| archive_status | ok |
| change_total | 4 |
| commitment_fulfilled_total | 3 |
| commitment_total | 3 |
| data_origins | [{"name": "096_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/096_input.json", "rows": 1, "sha256": "17e08d92ed4f1c0e36a4bb1231fc16d622944d712fd58c959174683011c8dd65"}, {"name": "upstream_095", "origin": "UPSTREAM_STEP_095", "path": "095_response_letter_final/outputs/095_response_final.md", "rows": 1, "sha256": "36f39d9b870fa378ddebaefb352b9e12c3e9855e0665747d3590b1c2d6a7d952"}] |
| fingerprint | 231750fe722dd4165bc869ba4d1798bbb1aae106e4e6d2cced7db2d8a2e17b7c |
| forward_ok | True |
| human_gate_state | confirmed |
| ledger_consistent | True |
| ledger_length | 2 |
| manifest_content_consistent | True |
| manifest_sha256_matched | 3 |
| manifest_total | 3 |
| manuscript_id | SYN-MID-0096 |
| manuscript_number | SJR-2026-0042 |
| manuscript_number_unique | True |
| matching_size | 4 |
| mode | selftest |
| offline_resubmission | True |
| one_to_one | True |
| overall_state | complete |
| pdf_byte_length | 8702 |
| pdf_page_count | 3 |
| pdf_validation_ok | True |
| requires_human_confirmation | True |
| response_total | 4 |
| reverse_ok | True |
| section_total | 4 |
| self_test_passed | 223 |
| self_test_total | 223 |
| submitted_at | 2026-11-16T10:30:00+08:00 |
| uncovered_change_total | 0 |
| unmatched_entry_total | 0 |
| upstream_available | True |
| venue | Synthetic Journal of Review Replies |
| version | 2 |
| version_monotonic | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 096_input | selftest_inputs/096_input.json | SYNTHETIC_SELFTEST | 17e08d92ed4f1c0e36a4bb1231fc16d622944d712fd58c959174683011c8dd65 |
| upstream_095 | 095_response_letter_final/outputs/095_response_final.md | UPSTREAM_STEP_095 | 36f39d9b870fa378ddebaefb352b9e12c3e9855e0665747d3590b1c2d6a7d952 |

## 8. 复现命令

```bash
python -m research_agent run 96 --selftest
python 096_resubmission/s096_resubmission.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
