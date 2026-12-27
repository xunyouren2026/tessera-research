# 015 deduplication · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 015/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 去重，记录前后数量 |
| 输入 | 014 导出 |
| 输出 | 去重后文献集 + PRISMA 计数 |
| 产物路径 | outputs/015_prisma_counts.json |
| 验收标准 | 记录 identified→deduplicated 数量；DOI/标题双重判重 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`015_deduplication/s015_deduplication.py`
- 是否需人工参与：`否`
- 独立自测：`python 015_deduplication/s015_deduplication.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:58:36+00:00 |
| 结束(UTC) | 2026-12-27T05:00:51+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 去重由 DOI/标题双重判重与并查集实算；PRISMA 计数记录前后数量与守恒恒等式，不评文献质量 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| prisma_artifact_parseable | 是 | PRISMA 计数 JSON 存在且含 prisma 字段 | 015_prisma_counts.json |
| identified_matches_input | 是 | 产物 identified=198，输入记录数=198 | 015_prisma_counts.json |
| prisma_conservation_identity | 是 | identified(198) - removed(51) = deduplicated(147) 且产物声明 holds | 015_prisma_counts.json |
| deduplicated_equals_cluster_count | 是 | 簇明细行数 147，deduplicated=147 | 015_clusters.csv |
| duplicates_log_complete | 是 | 重复日志 51 条，removed=51，且每条带 reason | 015_duplicates_log.json |
| doi_duplicate_detected | 是 | DOI 精确判重至少命中一组 removed 记录 | 015_duplicates_log.json |
| title_duplicate_detected | 是 | 题名模糊判重至少命中一组 removed 记录（双重判重第二路） | 015_duplicates_log.json |
| cluster_partition_valid | 是 | 簇成员 198 个且唯一、覆盖全部输入 | 015_deduplicated.json |
| every_cluster_has_valid_representative | 是 | 每簇代表 id 属于该簇且成员无重复 | 015_deduplicated.json |
| similarity_matrix_well_formed | 是 | 相似度矩阵 198×198，对称且对角线为 1 | 015_similarity_matrix.csv |
| blocking_reduces_comparisons | 是 | 完整打分候选对受控于阻塞，削减比 0.986771 | 015_verification.json |
| decision_reasons_traceable | 是 | 每条判重决定带 reason、signals，且条数与 removed 一致 | 015_decisions.json |
| structured_json_roundtrip | 是 | 全流程结果 JSON 反序列化后再序列化完全一致 | 015_deduplicated.json |
| records_csv_row_count_matches | 是 | 记录归属 CSV 198 行，输入 198 条 | 015_records.csv |
| module_self_test_all_passed | 是 | 内嵌确定性自测 132/132 通过（要求 >= 40 条） | 015_self_test.json |
| report_states_criterion_origin_identity | 是 | Markdown 报告含验收标准、数据来源与守恒恒等式 | 015_report.md |
| config_and_identity_recorded | 是 | 核验产物记录实际阈值、理由优先级与恒等式成立状态 | 015_verification.json |
| preprint_links_reference_valid_ids | 是 | 预印本关联明细引用的记录/簇 id 均有效 | 015_preprint_links.json |
| main_artifact_exists | 是 | 主产物 015_prisma_counts.json 存在 | 015_deduplication/outputs/015_prisma_counts.json |
| declared_artifacts_exist | 是 | 声明产物 13 个，实际存在 13 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_014'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 015_clusters.csv | 28945 | 8f11876fc607f377b5238d16018552e2695741775bf897df0cf40346bd4ad0ca |
| 015_decisions.json | 13996 | ce3dd429eb3cd667b7ad7161722fc730cdc57d05d42b4d27eb8f2edcae5c8559 |
| 015_decisions.jsonl | 10405 | cc11605ed698799aedcd2af06e0b5776685b0c88e4b031c3c556c8e769be1dfd |
| 015_deduplicated.json | 1195171 | 0593e7cceabb0dbc5a689141bd2c969bb4db914ee334f3a9ba05c95126a189f7 |
| 015_duplicates_log.json | 14136 | a73add676cff1b7832196f43ca39b0a4a0fa5dd9888ad51fda36296a85c108e8 |
| 015_preprint_links.json | 518 | 0ff2a4beed3677984d838aaa4d5ad7df69f78d54e247b6dbde7e4b7b0b6cca96 |
| 015_prisma_counts.json | 1524 | e78a58b690625c95391980d79c6dc68f7eb1f663b98a5bb34fbaa0503459e68b |
| 015_records.csv | 61966 | ae4c4970d51b09b70dc7df1a4272316912cd9abe92d0b5c7a5d4988765d6e48c |
| 015_report.html | 23463 | bc3ec2124d2be06b06bd640d31e39a2103230883a80dd9a530ace53b8e12c393 |
| 015_report.md | 17948 | a23f3565df0ad59272c5f09ee12df425f766fb09e0baa52aba164a6ffffd2258 |
| 015_self_test.json | 37684 | 6c8a0e19c845d747a4cdb8a72275eb1d8b5b6f28bb1db39a74b34496ec404299 |
| 015_similarity_matrix.csv | 357494 | b57fd97c27c3fb9ce90ffce762f0a333a7118ddff6ba41d9e734935980be97b7 |
| 015_verification.json | 11851 | 80e195831330264c49ec09e38acc7446e8af46e181d58da1e2791fcd0e15dbba |
| _manifest.json | 2788 | 913dd94397ad3d8eb0f2c337af99eb5df1a647bcc9d10eac542e4a06ec68a404 |
| _result.json | 6213 | be91eadfafbfd74d936a16b8f4b1e7960398bf5cbb257ce1543deb2bac0eeda4 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blocking_reduction_ratio | 0.986771 |
| cluster_count | 147 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "015_input", "origin": "RESEARCHER_INPUT", "path": "inputs/015_input.json", "rows": 1, "sha256": "502083c0dcfe657cad5d954890c6ed45b64fddcdfd248b0945ccf47890ba6814"}, {"name": "upstream_014", "origin": "UPSTREAM_STEP_014", "path": "014_search_execution/outputs/014_raw_exports", "rows": 12, "sha256": "bc6571d44f0e7b9cef8c69e8e1e6bacae6b2830a03896fe4bbff64083b016e49"}] |
| deduplicated | 147 |
| duplicates_removed | 51 |
| full_decision_comparisons | 258 |
| identified | 198 |
| mode | real |
| naive_all_pairs | 19503 |
| preprint_link_count | 0 |
| self_test_passed | 132 |
| self_test_total | 132 |
| upstream_014_used | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 015_input | inputs/015_input.json | RESEARCHER_INPUT | 502083c0dcfe657cad5d954890c6ed45b64fddcdfd248b0945ccf47890ba6814 |
| upstream_014 | 014_search_execution/outputs/014_raw_exports | UPSTREAM_STEP_014 | bc6571d44f0e7b9cef8c69e8e1e6bacae6b2830a03896fe4bbff64083b016e49 |

## 8. 复现命令

```bash
python -m research_agent run 15 --selftest
python 015_deduplication/s015_deduplication.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
