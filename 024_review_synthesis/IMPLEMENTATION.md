# 024 review_synthesis · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 024/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 按「问题—共识—矛盾—空白」组织综述 |
| 输入 | 019-023 |
| 输出 | 综述地图/章节稿 |
| 产物路径 | outputs/024_review_draft.md |
| 验收标准 | 四段结构齐全；不按作者罗列；每段可回溯到具体文献 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`024_review_synthesis/s024_review_synthesis.py`
- 是否需人工参与：`是`
- 独立自测：`python 024_review_synthesis/s024_review_synthesis.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:02+00:00 |
| 结束(UTC) | 2026-12-27T05:01:02+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 章节、主张、文献与引用均来自输入材料；程序只做结构化、引用绑定、按作者罗列检测与验收，不代写正文、不新增文献 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| four_sections_present | 是 | 产物含 4 段：['consensus', 'contradiction', 'gap', 'question']，要求四段齐全 | 024_review_structure.json |
| sections_in_canonical_order | 是 | 目录章节顺序为 问题→共识→矛盾→空白 | 024_review_structure.json |
| every_section_has_title_body_claims | 是 | 每段均有标题、主张与正文 | 024_review_structure.json |
| toc_numbering_continuous | 是 | 章节编号 [1, 2, 3, 4] | 024_metrics.json |
| no_author_listing_in_sections | 是 | 各段作者姓名密度/枚举句式/作者式标题均未触发按作者罗列 | 024_verification.json |
| author_density_below_threshold | 是 | 作者姓名密度上限 0.25 | 024_metrics.json |
| no_author_enumeration_sentences | 是 | 各段枚举句式命中数未超阈值 | 024_verification.json |
| no_author_style_headings | 是 | 章节标题均非作者+年份式小标题 | 024_review_structure.json |
| all_citations_bound_to_real_references | 是 | 全部引用落在输入文献库 ['R01', 'R02', 'R03', 'R04', 'R05', 'R06', 'R07']，悬空 0 个 | 024_citations.csv |
| every_claim_traceable | 是 | 12/12 条主张引用可回溯 | 024_review_structure.json |
| citation_declared_inline_consistent | 是 | 每条主张的声明引用与内联标记一致 | 024_review_structure.json |
| every_section_traceable | 是 | 各段可回溯主张数 {'question': 3, 'consensus': 3, 'contradiction': 3, 'gap': 3} | 024_citations.csv |
| claims_deduplicated | 是 | 去重后残留近重复主张对 0 组 | 024_verification.json |
| polarity_and_strength_valid | 是 | 证据极性与强度标注均取合法枚举 | 024_claims.csv |
| cross_reference_consistent | 是 | 共识—矛盾—空白交叉引用 8 条全部合法 | 024_verification.json |
| topic_coverage_adequate | 是 | 主题覆盖度下限 0.5 | 024_metrics.json |
| section_length_adequate | 是 | 段落正文长度下限 60 字符 | 024_metrics.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 024_review_structure.json |
| claim_csv_row_count_matches | 是 | 主张 CSV 12 行 == 去重后主张 12 | 024_claims.csv |
| citation_csv_row_count_matches | 是 | 引用绑定 CSV 24 行 == 复算 24 | 024_citations.csv |
| reference_csv_row_count_matches | 是 | 文献库 CSV 7 行 == 输入文献 7 条 | 024_references.csv |
| markdown_contains_all_section_titles | 是 | Markdown 报告含全部四段标题 | 024_review_draft.md |
| markdown_contains_all_claim_ids | 是 | Markdown 报告含全部主张 id（便于逐条回溯） | 024_review_draft.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 024_review_draft.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 024_review_draft.md |
| no_blocking_schema_errors | 是 | 阻断性校验错误 0 条 | 024_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 93/93 通过 | 024_self_test.json |
| main_artifact_exists | 是 | 主产物 024_review_draft.md 存在 | 024_review_synthesis/outputs/024_review_draft.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 27 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 6 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_019', 'UPSTREAM_STEP_020', 'UPSTREAM_STEP_021', 'UPSTREAM_STEP_022', 'UPSTREAM_STEP_023'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 024_citations.csv | 3245 | 301e63b82b017ceeb8b78778731224edc659292b9d3f62b6af842efb5981316b |
| 024_claims.csv | 2619 | d6596d00f6db8d5b641ffcdfbaa01a294e065a2d30b82fd11ad1bba3fdefca2b |
| 024_metrics.json | 4498 | da657dedf8b3e13c5e33428ae80c37d8eb615ef9c3be5b3494d6543fec2c62fb |
| 024_references.csv | 1339 | 69a7188ebf5164850384750b705cd1c5e4390e7e7032e8f3f181ac4a9a94b507 |
| 024_review_draft.md | 21491 | 3f7075f0cf3963f04a848913fd981770c6da9d00b85e503799be78063fa48726 |
| 024_review_structure.json | 26997 | 8452aee1e76635af384f42e36fcc9eadfa63e82afb6821dc785dcd39345009ca |
| 024_self_test.json | 28434 | 064c3312a52864804afc8db2eb83862cdc1d25f05a934f1ed35cb0a324433b23 |
| 024_verification.json | 4752 | c858d78e927a556815bcfacea733f1df7ccdcbb171f8923d799df167538857be |
| _manifest.json | 1736 | 7b8b6f2518c5a343a1d8fdeed4275ac9a00eb149e5645b6c19c1efb447252f02 |
| _result.json | 8923 | 9128d6f149b4049d47b372a8a0c5453509bd604c18ab347925a0f3e90abe0683 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| author_listing_sections | [] |
| claim_count_after_dedup | 12 |
| cluster_count | 12 |
| cross_reference_edges | 8 |
| dangling_citation_count | 0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "024_input", "origin": "RESEARCHER_INPUT", "path": "inputs/024_input.json", "rows": 1, "sha256": "40e575769d8e231d6e01db82ea75c05112a994f732cf40cda45f55385ceebb90"}, {"name": "upstream_019", "origin": "UPSTREAM_STEP_019", "path": "019_structured_extraction/outputs/019_extractions.json", "rows": 1, "sha256": "f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8"}, {"name": "up |
| duplicate_claims_removed | 0 |
| error_count | 0 |
| mean_topic_coverage | 0.9375 |
| mode | real |
| reference_count | 7 |
| section_count | 4 |
| self_test_passed | 93 |
| self_test_total | 93 |
| toc_entries | 4 |
| upstream_present | [19, 20, 21, 22, 23] |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 024_input | inputs/024_input.json | RESEARCHER_INPUT | 40e575769d8e231d6e01db82ea75c05112a994f732cf40cda45f55385ceebb90 |
| upstream_019 | 019_structured_extraction/outputs/019_extractions.json | UPSTREAM_STEP_019 | f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8 |
| upstream_020 | 020_literature_clustering/outputs/020_clusters.md | UPSTREAM_STEP_020 | ca96af4b6e16f1b4e0f74598ccb05caaca92b222698067cb04610d8ee1f45fee |
| upstream_021 | 021_consensus_identification/outputs/021_consensus.md | UPSTREAM_STEP_021 | 33a23cc09511bccb7ab3a75f76f2d1caefcc38a07e67f6170b8636f05fa7b5a3 |
| upstream_022 | 022_contradiction_identification/outputs/022_contradictions.json | UPSTREAM_STEP_022 | a0578819eb7755da10da08d7a6eb5af71ff82c918bd38bf1419a59f1c452cc54 |
| upstream_023 | 023_implicit_assumptions/outputs/023_assumptions.md | UPSTREAM_STEP_023 | 43422bf3440aecf62450d9e2328e7c17f9421b287d351c6ea77dc8b3483f6935 |

## 8. 复现命令

```bash
python -m research_agent run 24 --selftest
python 024_review_synthesis/s024_review_synthesis.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
