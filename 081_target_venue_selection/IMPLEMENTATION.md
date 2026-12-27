# 081 target_venue_selection · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 081/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 确定目标期刊/会议，下载模板与指南 |
| 输入 | 080 确认稿 |
| 输出 | 目标 venue + 模板 + 指南摘要 |
| 产物路径 | outputs/081_venue.md |
| 验收标准 | scope 匹配本研究成果；格式要求清单化；备选 venue 一个 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`081_target_venue_selection/s081_target_venue_selection.py`
- 是否需人工参与：`是`
- 独立自测：`python 081_target_venue_selection/s081_target_venue_selection.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:28+00:00 |
| 结束(UTC) | 2026-12-27T04:27:28+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 遴选为程序化排序建议；最终投稿决策、模板下载与版本核对需研究者人工完成 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| venue_report_sections_complete | 是 | 主产物章节 10 个（要求 10），标题与 DOC_SECTIONS 逐条一致 | 081_venue.md |
| candidate_csv_rows_match_candidates | 是 | CSV 行数 5，候选数 5，表头 26 列 | 081_candidate_scores.csv |
| ranking_monotone_and_dense | 是 | 合格候选 3 个，名次 [1, 2, 3]，总分序列 [0.83, 0.647, 0.602] 单调不增 | 081_selection.json |
| primary_scope_match_recomputed | 是 | 主投 SYNV01 重算余弦 0.672074（阈值 0.1），核心覆盖 1.000000（阈值 0.34），命中核心词 4 个 | 081_selection.json |
| backup_venue_present_and_eligible | 是 | 备选 SYNV03（名次 2、总分 0.646501） | 081_selection.json |
| format_checklist_covers_declared | 是 | 清单 7 条，venue 声明 7 条，逐条按必备优先、编号升序排列 | 081_format_checklist.csv |
| format_status_matches_capabilities | 是 | 逐项核对 7 条状态，不一致 0 条 | 081_format_checklist.csv |
| mandatory_gap_and_gate_consistent | 是 | 必备缺口 2 条（重算 2），门禁 ready_with_mandatory_gaps（应为 ready_with_mandatory_gaps） | 081_selection.json |
| weights_normalized_from_input | 是 | 权重 scope=0.420000、type=0.120000、format=0.180000、metrics=0.160000、policy=0.120000，和 1.000000 | 081_selection.json |
| selection_json_roundtrip | 是 | 结构化 bundle 可被 from_dict 复原且逐字段一致 | 081_selection.json |
| independent_recompute_matches | 是 | 重算差异 0 条，指纹 56886e14f0aa0fbd… 一致 | 081_verification.json |
| guide_digest_recomputable | 是 | 指南摘要 SHA-256 与主投 venue 结构化字段复算一致 | 081_selection.json |
| embedded_self_test_all_passed | 是 | 内嵌自测 123/123 通过 | 081_self_test.json |
| format_checklist_csv_matches_json | 是 | CSV 7 行与 JSON 清单逐条一致 | 081_format_checklist.csv |
| recorded_hashes_match_disk | 是 | 登记产物哈希 5 个，不一致 0 个 | 081_selection.json |
| data_lineage_recorded | 是 | 输入来源 2 条（含 081_input=True），上游 080 可用=True | 081_verification.json |
| ineligible_never_recommended | 是 | 主投 SYNV01 / 备选 SYNV03 均来自合格集合 | 081_candidate_scores.csv |
| main_artifact_exists | 是 | 主产物 081_venue.md 存在 | 081_target_venue_selection/outputs/081_venue.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_080'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 081_candidate_scores.csv | 1606 | 05ca8b288b3499d3144428abcc345a3e9145fb274bf4d36cacb7443a2a592029 |
| 081_format_checklist.csv | 977 | d108807a6fb5a3df9658d94acdc7eafc96390fa7b3d673e3689d784ceb5c2c14 |
| 081_selection.json | 33304 | 139dd2389e2267c6b4d89370a032640aad065541e3b13c7587a2a39c30a91b16 |
| 081_self_test.json | 97738 | 80241de5d663c12f08043343bde49a8dac9d3815a57c7edc9604db49c445322a |
| 081_template_manifest.json | 1215 | ca8086da5d8e039a476cf062a4310e04e5ad7c0b583b7440a6eb8e2e283bbe2f |
| 081_venue.md | 15363 | badf8df69b7542ce0e5b1ded1f3d651aab030a2b60b09d4ab8b9c93f81837df6 |
| 081_verification.json | 2194 | b6147dc9e9ad40ec03aa987e7df635f085da06f40416fb0806fb1c29b9727a27 |
| _manifest.json | 1542 | 43cd2554f1044cce6ed37c85021916869f62fc7625b07485ad459e8dce9a2c05 |
| _result.json | 6286 | 46967e448ef33d84eb432be539ecbf8e2195008314d370c41a154b43bf63f2c0 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| backup_id | SYNV03 |
| blocking_total | 0 |
| candidate_total | 5 |
| checklist_total | 7 |
| core_coverage_primary | 1.0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "081_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/081_input.json", "rows": 1, "sha256": "19d03595e99881b45f51a89824f84c09640cc62b0167ec674baab741bfb6c7db"}, {"name": "upstream_080", "origin": "UPSTREAM_STEP_080", "path": "080_discussion_approval/outputs/080_approval.md", "rows": 1, "sha256": "6da08e4a8c1d5583459e56294de8fb4260f67f4e908155979b8fb14ef8ff83a5"}] |
| eligible_total | 3 |
| fingerprint | 56886e14f0aa0fbd913a634ef96c9fc2c6e90c8d91c6bfeb6f1f99e7323a75b9 |
| gate_state | ready_with_mandatory_gaps |
| ineligible_total | 2 |
| mandatory_missing | 2 |
| mandatory_total | 5 |
| mode | selftest |
| primary_id | SYNV01 |
| rank_margin | 0.183543765327 |
| recompute_ok | True |
| self_test_passed | 123 |
| self_test_total | 123 |
| upstream_available | True |
| warning_total | 3 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 081_input | selftest_inputs/081_input.json | SYNTHETIC_SELFTEST | 19d03595e99881b45f51a89824f84c09640cc62b0167ec674baab741bfb6c7db |
| upstream_080 | 080_discussion_approval/outputs/080_approval.md | UPSTREAM_STEP_080 | 6da08e4a8c1d5583459e56294de8fb4260f67f4e908155979b8fb14ef8ff83a5 |

## 8. 复现命令

```bash
python -m research_agent run 81 --selftest
python 081_target_venue_selection/s081_target_venue_selection.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
