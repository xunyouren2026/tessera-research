# 011 proposal_revision · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 011/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 按意见修改，补方法论证 |
| 输入 | 009 + 010 |
| 输出 | 开题报告 v2 |
| 产物路径 | outputs/011_proposal_v2.pdf |
| 验收标准 | 必须改项 100% 闭环；建议改项有采纳/不采纳理由 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`011_proposal_revision/s011_proposal_revision.py`
- 是否需人工参与：`是`
- 独立自测：`python 011_proposal_revision/s011_proposal_revision.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:58:35+00:00 |
| 结束(UTC) | 2026-12-27T04:58:35+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 章节正文、评审意见、回应理由、方法论证均来自输入材料；程序只做绑定、LCS 差异复算、指纹、结构校验与合法 PDF 构造，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| required_changes_all_closed | 是 | 必须改项 3/3 闭环，闭环率 1.0 | 011_revision_dataset.json |
| suggested_changes_have_adopt_or_reject_reason | 是 | 建议改项有采纳/不采纳理由 3/3 | 011_closure.csv |
| no_unresponded_review_comments | 是 | 未回应意见 0 条：[] | 011_verification.json |
| every_change_bound_to_exactly_one_decision | 是 | 绑定 6 条 / 意见 6 条 | 011_change_binding.csv |
| every_adopted_required_change_has_section_diff | 是 | 被采纳的必须改项，其绑定章节 v1→v2 确有 LCS diff 改动 | 011_section_diff.json |
| section_structure_valid | 是 | 结构问题 [] | 011_verification.json |
| five_elements_all_present | 是 | 五要素落实 5/5 | 011_revision_dataset.json |
| method_argument_substantiated | 是 | 方法论证词元重叠 130，Jaccard 0.366197 | 011_verification.json |
| revision_meta_valid | 是 | 版本元信息问题 [] | 011_verification.json |
| diff_computed_and_replayable_all_sections | 是 | 6 个章节的 LCS diff 均可从 v1 重放到 v2 | 011_section_diff.json |
| revision_has_real_text_changes | 是 | 改动章节 5，新增 946 / 删除 31 词元 | 011_section_diff.json |
| v1_v2_fingerprints_distinct | 是 | v1 8b719321f185 vs v2 f470ee45ffee | 011_fingerprints.json |
| v2_fingerprint_recomputable_from_text | 是 | 从 v2 章节全文复算的 SHA-256 与记录一致 | 011_fingerprints.json |
| pdf_is_valid_pdf_14 | 是 | PDF 字节自检 all_ok=True，对象数 11 | 011_pdf_check.json |
| pdf_xref_and_length_bytes_consistent | 是 | xref 逐对象偏移、startxref 指向、/Length 与实际流长度均一致 | 011_pdf_check.json |
| pdf_not_a_renamed_markdown | 是 | 主产物为真 PDF 对象表字节，而非改名后的 Markdown 文本 | 011_proposal_v2.pdf |
| md_full_text_contains_all_sections | 是 | .md 全文包含全部章节键与 v2 中文正文 | 011_proposal_v2.md |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 011_revision_dataset.json |
| binding_csv_row_count_matches | 是 | 绑定 CSV 6 行 / 意见 6 条 | 011_change_binding.csv |
| diff_ops_replayable_from_csv | 是 | 从 diff CSV 读取的操作序列可精确重建 v2 词元序列 | 011_diff_ops.csv |
| module_self_test_all_passed | 是 | 内嵌自测 96/96 通过 | 011_self_test.json |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 011_proposal_v2.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 011_proposal_v2.md |
| main_artifact_exists | 是 | 主产物 011_proposal_v2.pdf 存在 | 011_proposal_revision/outputs/011_proposal_v2.pdf |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 011_change_binding.csv | 472 | b826ef4284d7f3a1912184dbd18430f84935ff906bed00c2095fed996f9aaa4e |
| 011_closure.csv | 331 | 6a5e868517489b2e347ef7c0beee92cfe9aa61b29e6fdccaa0b4426ea4c44eea |
| 011_diff_ops.csv | 72640 | e087618b79b05ae256a41041e07f2d2992859b6109517a143540d1da0dd80870 |
| 011_fingerprints.json | 2312 | 05e878d5a2839b66de50599e27ef52993e3e95f408bc444fb826ef171be6c89a |
| 011_pdf_check.json | 819 | d6c3e9d82b1e6801b240bce7fe5b860486a08e8f30cc10e690a7e5fdfbaa1d9c |
| 011_proposal_v2.md | 19447 | 7862e462f938cf61b1280e16eb348811effc41a7af4a76632fb4082f7d428dce |
| 011_proposal_v2.pdf | 8945 | 3c14cb1de5bc8094e82b791a37bf93e974f95a0e79014e4577df7f7ff99df9ac |
| 011_revision_dataset.json | 32977 | b6daffe29e2641ac69fb5d0930a1186a3cef72485535defac88004e0754f3d2b |
| 011_section_diff.json | 184462 | ab789a36bebf132948041d2f17c8f0036cc4779a0e9936076055e02c7d773e8f |
| 011_self_test.json | 35147 | de99bd3a193e6c4c4f6036dd084d89e0590765838424e92cead870093027ef8c |
| 011_verification.json | 2300 | 483e9e136eca0e515bbc6a499ad3358ef7c36b9a5646d79665a48957b8dc1093 |
| _manifest.json | 2367 | 5fd5d9bb71e67af6ff0ec12e32d9e5326f0236d9ce6dcf97245b7d7e4328abf8 |
| _result.json | 6986 | dd7513ac2bd25a2adddb31ab8f02c304fe92e7a1b81ed7bc73bcb587084f2919 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bound_change_count | 6 |
| changed_section_count | 5 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "011_input", "origin": "RESEARCHER_INPUT", "path": "inputs/011_input.json", "rows": 1, "sha256": "4f67b09f1a463b3548e24ff907580b7b049acd68d68940c4841380cf8d9620a2"}] |
| decision_count | 6 |
| mode | real |
| pdf_all_ok | True |
| pdf_bytes | 8945 |
| pdf_pages | 3 |
| required_change_count | 3 |
| required_closure_rate | 1.0 |
| section_count | 6 |
| self_test_passed | 96 |
| self_test_total | 96 |
| suggested_change_count | 3 |
| total_added_tokens | 946 |
| total_removed_tokens | 31 |
| unresponded_change_count | 0 |
| v1_sha256 | 8b719321f185fc601bee483fd71c32683276f8416fe23848ffcd01934198f12a |
| v2_sha256 | f470ee45ffeecbbdf901bb25177e5b2bd37b0d06629611e248c3d06451294eb0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 011_input | inputs/011_input.json | RESEARCHER_INPUT | 4f67b09f1a463b3548e24ff907580b7b049acd68d68940c4841380cf8d9620a2 |

## 8. 复现命令

```bash
python -m research_agent run 11 --selftest
python 011_proposal_revision/s011_proposal_revision.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
