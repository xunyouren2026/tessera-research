# 009 proposal_draft_v1 · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 009/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 写开题报告初稿（问题/假设/方法/贡献/时间线） |
| 输入 | 005-008 全部输出 |
| 输出 | 2-5 页开题报告 |
| 产物路径 | outputs/009_proposal_v1.pdf |
| 验收标准 | 五要素齐全；时间线按月分解；贡献声明与 gap 一一对应 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`009_proposal_draft_v1/s009_proposal_draft_v1.py`
- 是否需人工参与：`否`
- 独立自测：`python 009_proposal_draft_v1/s009_proposal_draft_v1.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:58:30+00:00 |
| 结束(UTC) | 2026-12-27T04:58:30+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 五要素正文来自输入材料；程序只做校验、复算、映射、合法 PDF 渲染与验收，不代写研究内容、不替导师审批 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| five_elements_schema_no_errors | 是 | 五要素与交叉引用校验 error 级问题 0 条 | 009_verification.json |
| five_elements_all_present | 是 | 结构化产物中五要素均存在且非空 | 009_proposal_v1.json |
| timeline_months_all_parseable | 是 | 时间线 19 条，均为严格 YYYY-MM | 009_timeline.csv |
| timeline_monthly_expansion | 是 | 按月展开期望 19 个月 = 跨度 18 + 1 | 009_timeline.csv |
| timeline_contiguous_no_gaps | 是 | 缺口 []，重复 []，连续=True | 009_verification.json |
| timeline_span_matches_recompute | 是 | 跨度 18 与首尾月序号差一致 | 009_timeline.csv |
| contribution_gap_one_to_one | 是 | 一一对应分量 {'no_orphan_contributions': True, 'no_unknown_gap_refs': True, 'no_duplicate_bindings': True, 'no_uncovered_gaps': True, 'counts_equal': True, 'coverage_is_full': True, 'one_to_one': True} | 009_gap_map.csv |
| gap_coverage_complete | 是 | 覆盖率 1.000000，未覆盖 [] | 009_gap_map.csv |
| no_orphan_or_unknown_bindings | 是 | 孤儿 []，未知引用 0，重复绑定 0 | 009_gap_map.csv |
| pdf_bytes_valid | 是 | PDF 字节级校验 all_ok=True | 009_pdf_layout.json |
| pdf_header_xref_eof | 是 | PDF 含 %PDF- 头、xref 段与 %%EOF 结尾 | 009_proposal_v1.pdf |
| pdf_xref_offsets_consistent | 是 | xref 偏移与实际字节位置、Size 一致 | 009_pdf_layout.json |
| pdf_objects_complete | 是 | 含 Catalog/Pages/Page/Contents/Font 对象与内容流 | 009_pdf_layout.json |
| pdf_page_count_plausible | 是 | PDF 页数 7（合法装配且规模受控） | 009_pdf_layout.json |
| markdown_full_text_has_five_sections | 是 | 中文全文 .md 含五要素章节 | 009_proposal_v1.md |
| markdown_declares_data_origin | 是 | 全文声明数据来源 RESEARCHER_INPUT | 009_proposal_v1.md |
| structured_json_roundtrip | 是 | 顶层聚合 JSON 往返一致 | 009_proposal_v1.json |
| pdf_document_roundtrip | 是 | PDFDocument 布局记录 JSON 往返一致 | 009_pdf_layout.json |
| timeline_csv_row_count_matches | 是 | 时间线 CSV 行数应等于 19 | 009_timeline.csv |
| gapmap_csv_row_count_matches | 是 | 映射 CSV 行数应等于 6 | 009_gap_map.csv |
| module_self_test_all_passed | 是 | 内嵌自测 118/118 通过 | 009_self_test.json |
| main_artifact_exists | 是 | 主产物 009_proposal_v1.pdf 存在 | 009_proposal_draft_v1/outputs/009_proposal_v1.pdf |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['RESEARCHER_INPUT'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 009_gap_map.csv | 2395 | c9deb0f02359348f15e9500152b42ec2a617e306379b8f1c0f8fe1ef16c7f858 |
| 009_pdf_layout.json | 1673 | 3d4128ec0102603350fa9376dd70efceab88232a05769f61a08512c8e8fe02d4 |
| 009_proposal_v1.json | 18534 | d9d6e0275b2c079b8382687839c5123984693e4ff8500c5e841ab3dec5673fbb |
| 009_proposal_v1.md | 13589 | 78042e523746c556f7ce101cf83d93019f31c7ab3e9b59a98d8d9b5a794b7103 |
| 009_proposal_v1.pdf | 25657 | d77c4a95f45f1bda462896f8f7d5700d4bb15d67d8e44d1800e6236350b8ecd2 |
| 009_self_test.json | 26713 | 560986e564b3ab7e917647fa32944f2583954be28199327f6769379c132225d7 |
| 009_timeline.csv | 1717 | 48fc3f07a46af5da26ee776c34d9797d898937cf8dec3556af68f8b50f8318c5 |
| 009_verification.json | 3038 | 55d647e7c68d361610c9baa3a415e71b6a031b25f6153d58fb7d00c7e9430b97 |
| _manifest.json | 1735 | 17dd7f1e28a3d6f1ca87565812da65a733ca4e490477ac925abbb28618684983 |
| _result.json | 6426 | 6f377809e2bb7f200bb97feb64ec84276dd54cc4e4ae0c266b285ab6a97e125c |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| contribution_count | 6 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "009_input", "origin": "RESEARCHER_INPUT", "path": "inputs/009_input.json", "rows": 1, "sha256": "cf9c3aaffd940656b3c8f8a01f1e33537efa795f46e568c02655219f511f64e9"}] |
| five_elements | ["problem", "hypotheses", "methods", "contributions", "timeline"] |
| gap_count | 6 |
| gap_coverage | 1.0 |
| gap_one_to_one | True |
| hypothesis_count | 3 |
| method_count | 6 |
| mode | real |
| pdf_byte_length | 25657 |
| pdf_object_count | 18 |
| pdf_page_count | 7 |
| pdf_validation_all_ok | True |
| requires_human | False |
| schema_error_count | 0 |
| self_test_passed | 118 |
| self_test_total | 118 |
| timeline_contiguous | True |
| timeline_month_count | 19 |
| timeline_span_months | 18 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 009_input | inputs/009_input.json | RESEARCHER_INPUT | cf9c3aaffd940656b3c8f8a01f1e33537efa795f46e568c02655219f511f64e9 |

## 8. 复现命令

```bash
python -m research_agent run 9 --selftest
python 009_proposal_draft_v1/s009_proposal_draft_v1.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
