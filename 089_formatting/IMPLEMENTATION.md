# 089 formatting · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 089/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 格式化参考文献、图表、补充材料、贡献声明 |
| 输入 | 088 |
| 输出 | 格式合规稿 + 材料包 |
| 产物路径 | outputs/089_formatted/ |
| 验收标准 | venue 格式清单 100% 通过；补充材料可独立打开；数据可用性声明齐全 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`089_formatting/s089_formatting.py`
- 是否需人工参与：`是`
- 独立自测：`python 089_formatting/s089_formatting.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:02+00:00 |
| 结束(UTC) | 2026-12-27T05:44:02+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | venue 规则、参考文献排序口径与引用样式全部取自录入材料；格式合规与否由逐条规则求值决定。本步只做格式核对与排版，不代表已通过 venue 审稿，最终投稿仍须作者本人在投稿系统中核对并提交。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| package_directory_populated | 是 | 材料包目录内真实文件 10 个（补充材料 2 份），索引存在=True | 089_formatted |
| index_sha256_recomputable | 是 | 索引登记 8 个文件，独立重算一致 True | 089_formatted/_index.json |
| venue_checklist_fully_passed | 否 | 规则 15 条，失败 6 条（VR-02, VR-03, VR-04, VR-12, VR-14） | 089_formatted/format_check.json |
| rule_outcomes_match_rule_definitions | 是 | 规则定义 15 条与结果 15 行逐条对齐（编号/类型/目标一致） | 089_formatted/rule_outcomes.csv |
| acceptance_criteria_recomputable | 否 | 判据 4 行，不满足/不可复算 ['0.6 == 1.0 -> 不满足', '0.0 == 1.0 -> 不满足', '0.0 == 1.0 -> 不满足'] | 089_formatted/format_check.json |
| reference_sort_matches_venue_rule | 是 | 排序口径 citation_key，产物顺序 2 条，与指纹载荷一致=True | 089_formatted/references.md |
| reference_fields_complete | 是 | 文献 2 条，缺字段合计 0 处；不完整条目 0 条 | 089_formatted/references.md |
| supplementary_materials_standalone | 否 | 补充材料 1 份，磁盘文件 2 份，问题 ['SUP-B:核验未通过'] | 089_formatted/supplements |
| data_availability_statement_complete | 否 | 必备字段 3 个，缺失 无；声明正文 60 字符 | 089_formatted/data_availability.md |
| contribution_statement_complete | 否 | 贡献 2 条，条目问题 2 处，缺必备类型 无 | 089_formatted/contributions.md |
| figures_tables_numbered_and_captioned | 是 | 图 1 张（问题 0），表 1 张（问题 0），图编号连续=True | 089_formatted/figures_tables.md |
| in_text_citations_resolvable | 否 | 正文引用标记 1 处，无法解析 1 处：ref_a | 089_formatted/manuscript.md |
| manuscript_blocks_and_headers_complete | 是 | 主稿 7102 字符；必需小节 6/6；机器可复读块 6/6 | 089_formatted/manuscript.md |
| manuscript_structure_meets_thresholds | 否 | 正文 189 字符 / 摘要 43 字符 / 关键词 2 个 / 分节 2 节；结构问题 ['正文总长 189 字符 < 策略下限 607', '摘要长度 43 字符 < 策略下限 97', '关键词数 2 < 策略下限 16'] | 089_formatted/manuscript.md |
| fingerprint_recomputable | 是 | 重算 6767577f85413d5f… vs 记录 6767577f85413d5f… | 089_formatted/format_check.json |
| rule_outcome_csv_matches_json | 是 | CSV 15 行 / JSON 15 行，编号顺序一致=True | 089_formatted/rule_outcomes.csv |
| module_self_test_sufficient | 是 | 内嵌自测 173/173 通过，要求 >= 40 且全过 | 089_self_test.json |
| mode_notice_consistent | 否 | 模式 selftest，合成声明=不存在 | 089_formatted/manuscript.md |
| human_review_disclaimer | 是 | requires_human=True 且主稿含两条人工职责声明 | 089_formatted/manuscript.md |
| upstream_snapshots_truthful | 是 | 上游 1 个，异常 无，可用 1 个 | 089_formatted/format_check.json |
| artifact_verification_consistent | 是 | 核验记录 10 个产物，一致性=True | 089_verification.json |
| main_artifact_exists | 是 | 主产物 089_formatted 存在 | 089_formatting/outputs/089_formatted |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 10 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_088'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 089_formatted/_index.json | 1604 | 14588ae8032d759670bdbe88e9070c46e3db6f8a40a63b7d4ac8d483ee9b8930 |
| 089_formatted/contributions.md | 698 | 2316f2b8fd46dd6a6b2ad97b910f6b0efa8e23e2a05c7be997de7ad7831a9111 |
| 089_formatted/data_availability.md | 495 | e0c3738e11bacf2d718c37f143373245fb70cceed8dd4371b20977e0b801bab6 |
| 089_formatted/figures_tables.md | 773 | 441d03597914714d00808f59018d8eca31ae76227c160bcb234ff3f61429d30d |
| 089_formatted/format_check.json | 44994 | 704d2aaaaf1708a6c20e63636d0bb2f481feae1dd595a9bee14ba89fd75d43b6 |
| 089_formatted/manuscript.md | 10785 | 9e1d097c268a57c032c00b666079c767059bb82aeafcec344159e16e01cd615f |
| 089_formatted/references.md | 568 | e482d4c25ab00e0df19f38328f1bfb31abb26deb9efa69969df16b860143c24f |
| 089_formatted/rule_outcomes.csv | 1712 | 41fecf563110e1faf81fb998629e857bff899000249b8795daff83d14ffc539f |
| 089_formatted/supplements/SUP-B.md | 935 | ea12df6717ad3bd7443f1cb2d6de83fbba05a82f0db7cc258c614a6f073efa17 |
| 089_self_test.json | 25477 | 059fc413aae71d340249abde67483c476cc6bf83128d4c21a15cbe813c9080d1 |
| 089_verification.json | 5353 | 3d2c636cb4eeaaa48c511fe41e4517d1756c8800b5fa7ab28be9fdb032c22ef6 |
| _manifest.json | 2457 | a44b4f70e0b874907dc66ede1a8351225b620adeba0fb33c6dbdd06361ab8126 |
| _result.json | 8260 | 30dfece1cbbb996d4f32dcd5f9b1f614e65e676709123f76dbe9b5afd9d59299 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| citation_marker_total | 1 |
| citation_unresolved_total | 1 |
| compliant | False |
| contribution_problem_total | 2 |
| contribution_total | 2 |
| criteria_failed | 4 |
| data_missing_count | 1 |
| data_origins | [{"name": "089_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/089_input.json", "rows": 1, "sha256": "ddb766d4d8ab6f5026564072256d0c8e0d2700773b46155a301c7651e8284aad"}, {"name": "upstream_088", "origin": "UPSTREAM_STEP_088", "path": "088_final_supervisor_review/outputs/088_final_review.md", "rows": 1, "sha256": "838486c7eb2396c7a1a8d2d360c3a06dbfa680ee42f8689aaeb1676220aa3bd8"}] |
| failed_rule_ids | ["VR-02", "VR-03", "VR-04", "VR-12", "VR-14", "VR-15"] |
| figure_total | 1 |
| fingerprint | 6767577f85413d5f1f887a986a66b80f4f814849bdf88b771dae6d890ab48599 |
| index_file_count | 8 |
| index_hash_ok | True |
| mode | selftest |
| reference_missing_field_total | 0 |
| reference_total | 2 |
| requires_human_confirmation | True |
| rule_applicable | 15 |
| rule_failed | 6 |
| rule_pass_ratio | 0.6 |
| rule_passed | 9 |
| rule_skipped | 0 |
| rule_total | 15 |
| self_test_passed | 173 |
| self_test_total | 173 |
| supplement_standalone_ok | False |
| supplement_total | 1 |
| table_total | 1 |
| upstream_available | [88] |
| upstream_unavailable | [] |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 089_input | selftest_inputs/089_input.json | SYNTHETIC_SELFTEST | ddb766d4d8ab6f5026564072256d0c8e0d2700773b46155a301c7651e8284aad |
| upstream_088 | 088_final_supervisor_review/outputs/088_final_review.md | UPSTREAM_STEP_088 | 838486c7eb2396c7a1a8d2d360c3a06dbfa680ee42f8689aaeb1676220aa3bd8 |

## 8. 复现命令

```bash
python -m research_agent run 89 --selftest
python 089_formatting/s089_formatting.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
