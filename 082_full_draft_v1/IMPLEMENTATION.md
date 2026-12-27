# 082 full_draft_v1 · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 082/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 整合章节，统一术语/符号/图表编号 |
| 输入 | 067/076/077 + 081 模板 |
| 输出 | 全文初稿 |
| 产物路径 | outputs/082_draft_v1.pdf |
| 验收标准 | 术语表一致；图表编号连续；引用键全部解析 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`082_full_draft_v1/s082_full_draft_v1.py`
- 是否需人工参与：`否`
- 独立自测：`python 082_full_draft_v1/s082_full_draft_v1.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:28+00:00 |
| 结束(UTC) | 2026-12-27T04:27:28+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 整合为确定性结构计算：术语/符号/编号/引用均由输入算出；稿件是否可投由研究者人工判断 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| sections_rendered_in_full_text | 是 | 整合章节 6 个，正文逐条出现在全文中的 6 个 | 082_draft_v1.md |
| term_table_consistent | 是 | 重算残留变体 无；术语冲突 error 行 0；变体映射 5 条 / 输入声明 5 条 | 082_term_conflicts.csv |
| term_replacement_recomputable | 是 | 原始正文 6 段重算替换 5 次（记录 5 次），逐规范形计数一致=True | 082_integration.json |
| symbol_table_accounted | 是 | 符号定义 3 个，使用明细 3 行，未定义使用 无，同符号多义 无 | 082_symbols.csv |
| figure_numbering_contiguous | 是 | 统一标签 [1, 2]，映射值 [1, 2]，声明 2 个，缺号 无，悬空引用 无 | 082_numbering.csv |
| table_numbering_contiguous | 是 | 统一标签 [1, 2]，映射值 [1, 2]，声明 2 个，缺号 无，悬空引用 无 | 082_numbering.csv |
| citation_keys_all_resolved | 是 | 引用键 2 个，编号 [1, 2]，未解析 无，参考文献 2 条，正文数值标签齐备=True | 082_references.csv |
| pdf_is_structurally_valid | 是 | 头=True xref偏移=True 逐对象偏移=True /Size=True 页数=True EOF=True | 082_draft_v1.pdf |
| pdf_layout_matches_bytes | 是 | 布局页数 3 vs 字节页对象 3；xref 偏移 6971 vs 6971 | 082_pdf_layout.json |
| pdf_contains_unified_labels | 是 | PDF 文本行 113 行；图标签齐备=True；表标签齐备=True | 082_draft_v1.pdf |
| issues_csv_matches_state | 是 | CSV 1 行 / JSON 1 条 / 内存 1 条，严重度-代码完全一致=True | 082_issues.csv |
| fingerprint_recomputable | 是 | 重算指纹 2c9572cd44121637… vs 记录 2c9572cd44121637…；章节正文哈希一致=True | 082_integration.json |
| module_self_test_sufficient | 是 | 内嵌自测 109/109 通过，要求 >= 40 且全过 | 082_self_test.json |
| main_artifact_exists | 是 | 主产物 082_draft_v1.pdf 存在 | 082_full_draft_v1/outputs/082_draft_v1.pdf |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 13 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 5 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_067', 'UPSTREAM_STEP_076', 'UPSTREAM_STEP_077', 'UPSTREAM_STEP_081'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 082_draft_v1.md | 5311 | 753670b80951c7e106c588b33834d0e86d1611b09ec86094e54b288794a4862e |
| 082_draft_v1.pdf | 7270 | 4cbc72dd86a690edc9279a1343b0037db1c311cf11ebd18729e08e56c3474a4b |
| 082_integration.json | 67242 | ab77a40caaa6fe019ca63988868239d5c667b72a8d24176cf2e374d95cdee270 |
| 082_issues.csv | 142 | be5b77f8ec3df9b31d91a6bcf4f4a857e6b9d5453b1f0345c8fb80757a8d60c5 |
| 082_numbering.csv | 320 | c690cb374fc6a3e2388a9367372566f0a563b1960a1bb0d6b79dd006df6c0db6 |
| 082_pdf_layout.json | 1422 | f0c5f12defef578c1a6d81ffde826648d41f3a41f94e91af710dba3813e2e801 |
| 082_references.csv | 176 | c907b6e7f4deebfd1351264b161b76bba56b844ef6dc9531e827bb9066b9c56f |
| 082_self_test.json | 16973 | 526374826ab800a6328267f6782d1f7d517cd0b843dc0820b36c7f40ba84cd08 |
| 082_symbols.csv | 203 | cfab7eb1be0e7bc2634545ec42b69664e0f786b51921a04e0b962677ab1d1ca3 |
| 082_term_conflicts.csv | 39 | a27b29d13e5dc5077c584735c739919fc5848075d319176dc375ac377e673d19 |
| 082_verification.json | 2735 | 4df32f37ba965d568bc14d6b35bcbbfe585427a6692974111392134ff0beb454 |
| _manifest.json | 2341 | d38fa65fc5560823410e3e5c4b9a75694caa7ff60feb93ffdc026b66667d2ebc |
| _result.json | 6460 | 82a4a7a1034fd929531d41d87df7153957e2c2a60c68f30ed66cfefdf63ce2bc |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| body_chars | 266 |
| citation_count | 2 |
| citation_unresolved_total | 0 |
| data_origins | [{"name": "082_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/082_input.json", "rows": 1, "sha256": "105c12a252c7b383ab42bcf11cb97126498a41827ede1c303e2506797c29513d"}, {"name": "upstream_067", "origin": "UPSTREAM_STEP_067", "path": "067_results_chapter/outputs/067_results_chapter.md", "rows": 1, "sha256": "bd4a002ced97d70626003f2069aafa0d30ff92a7f9d0cae6fabe3b358d618bd0"}, {"nam |
| error_total | 0 |
| figure_count | 2 |
| fingerprint | 2c9572cd44121637317b6d8534bf54d7f9c76378dbe80ca1f06030c131cfaa6d |
| issue_total | 1 |
| mode | selftest |
| pdf_all_ok | True |
| pdf_bytes | 7270 |
| pdf_pages | 3 |
| reference_count | 2 |
| replacement_total | 5 |
| residual_variant_total | 0 |
| section_count | 6 |
| self_test_passed | 109 |
| self_test_total | 109 |
| table_count | 2 |
| term_count | 3 |
| upstream_available | True |
| variant_count | 5 |
| warning_total | 1 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 082_input | selftest_inputs/082_input.json | SYNTHETIC_SELFTEST | 105c12a252c7b383ab42bcf11cb97126498a41827ede1c303e2506797c29513d |
| upstream_067 | 067_results_chapter/outputs/067_results_chapter.md | UPSTREAM_STEP_067 | bd4a002ced97d70626003f2069aafa0d30ff92a7f9d0cae6fabe3b358d618bd0 |
| upstream_076 | 076_discussion_chapter/outputs/076_discussion.md | UPSTREAM_STEP_076 | 6077c70feee52f375e0becccd939a274966434faaa685d184b3015228572b9a0 |
| upstream_077 | 077_limitations_section/outputs/077_limitations.md | UPSTREAM_STEP_077 | 1a4b8b21f6bc168e21495d1d13611e6a52c3da59d2fbc3881b3dd2272360e6f4 |
| upstream_081 | 081_target_venue_selection/outputs/081_venue.md | UPSTREAM_STEP_081 | fcb3cd5b9df11ab95b2d43365e691f5027b61638f060e0856f2817410d2aaa62 |

## 8. 复现命令

```bash
python -m research_agent run 82 --selftest
python 082_full_draft_v1/s082_full_draft_v1.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
