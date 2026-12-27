# 033 annotation_protocol_v2 · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 033/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 修订标注手册，消除歧义 |
| 输入 | 032 分歧案例 |
| 输出 | 标注手册 v2 |
| 产物路径 | outputs/033_annotation_v2.md |
| 验收标准 | 每条分歧案例在 v2 中有对应规则；版本变更记录在案 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`033_annotation_protocol_v2/s033_annotation_protocol_v2.py`
- 是否需人工参与：`否`
- 独立自测：`python 033_annotation_protocol_v2/s033_annotation_protocol_v2.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:25+00:00 |
| 结束(UTC) | 2026-12-27T04:37:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 分歧案例与 v2 规则来自输入材料；程序完成 LCS 逐行 diff、双向绑定覆盖率、变更记录、版本与指纹、冲突重复守恒四要素校验 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_disagreement_has_rule | 是 | 分歧 3 条，未覆盖 无，覆盖率 1.0000 | 033_annotation_v2.md |
| bidirectional_binding_consistent | 是 | 双向绑定异常：无 | 033_protocol_v2.json |
| change_log_recorded | 是 | 变更记录 11 条，字段齐全=True | 033_changelog.jsonl |
| version_semver_incremented | 是 | v1=1.0.0 -> v2=2.0.0；问题=无 | 033_protocol_v2.json |
| content_fingerprint_matches | 是 | 产物指纹 6130d934b8f3ebc30b14dd280ef19bbe408198d9f13e991e10c3c3820db262f0 / 复算 6130d934b8f3ebc30b14dd280ef19bbe408198d9f13e991e10c3c3820db262f0 | 033_protocol_v2.json |
| no_rule_conflicts | 是 | 冲突规则对 0 个 | 033_verification.json |
| no_duplicate_rules | 是 | 重复规则对 0 个 | 033_verification.json |
| v1_rule_conservation_holds | 是 | 守恒问题：无 | 033_verification.json |
| four_elements_complete | 是 | 四要素问题：无 | 033_annotation_v2.md |
| lcs_diff_rebuilds_both_versions | 是 | 块序列可逆重建 v1 与 v2 | 033_diff.json |
| lcs_diff_has_all_change_blocks | 是 | 块统计：equal=4, insert=1, delete=1, modify=3 | 033_diff.json |
| markdown_lists_all_disagreements | 是 | Markdown 字节 12407，含全部 3 个案例 ID | 033_annotation_v2.md |
| structured_json_roundtrip | 是 | protocol 对象 JSON 往返一致 | 033_protocol_v2.json |
| rules_csv_wellformed | 是 | CSV 行数 11 / 规则数 11 | 033_rules.csv |
| changelog_jsonl_wellformed | 是 | JSONL 行数 11 / changelog 11 | 033_changelog.jsonl |
| module_self_test_all_passed | 是 | 内嵌自测 119/119 通过 | 033_self_test.json |
| main_artifact_exists | 是 | 主产物 033_annotation_v2.md 存在 | 033_annotation_protocol_v2/outputs/033_annotation_v2.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 16 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_031', 'UPSTREAM_STEP_032'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 033_annotation_v2.md | 24073 | 7aa4c3d137c5ab55a7e2dfbeb3b70cff9c6c03bce72d2d25f0137c987cfc0ffb |
| 033_changelog.jsonl | 5750 | 6f99cb536d2dc52a7ff5a87307886dd34e709b91261c929f84372bf9ffe4116e |
| 033_diff.json | 4746 | b6bc11b5e1d0194a0a62c97648178b8fd5aa53d18d1454612b600c3d4581dd70 |
| 033_disagreements.csv | 2895 | 0c7112e30ed16a27c33396dec0b3c505d2f0eadeb0aa75c4f22a074bf649974c |
| 033_protocol_v2.json | 26847 | 5e457c254d8848a8d0f9a0ad05cd639bc51ba05198fa863ba339701153be466f |
| 033_rules.csv | 5635 | 944f6f53689c537e9679ba786fbf94c358946d72689508ecd0212beffe47f2f5 |
| 033_self_test.json | 17537 | e66a082d6133bc9bba42551e63e6fafd3a06bf15df0067f175878e3b68c44bc2 |
| 033_verification.json | 916 | b6d89a744fe72b5f9b3984c839541da3b4835c3f332713404d33c2e3a838e706 |
| _manifest.json | 1732 | d1c25fb60f0e39f168149312ef0b3dc3ed8282646377d686a41470fb68912505 |
| _result.json | 6092 | 9531ee3d8b1a7cd18c6cc1eb64a2a6e13fe6094260ef45b9e0a7bdfb5b77efe0 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bidirectional_consistent | True |
| change_block_counts | {"delete": 1, "equal": 4, "insert": 1, "modify": 3} |
| changelog_count | 11 |
| conflict_rule_pairs | 0 |
| conservation_ok | True |
| coverage_ratio | 1.0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "033_input", "origin": "RESEARCHER_INPUT", "path": "inputs/033_input.json", "rows": 1, "sha256": "d9aa5f62a6a04374cd9b148886565a57346535453865bc50a7f5ad774dac5462"}, {"name": "upstream_031", "origin": "UPSTREAM_STEP_031", "path": "031_annotation_protocol_v1/outputs/031_annotation_v1.md", "rows": 1, "sha256": "216f80304b92705884b4229b63344c2c45775eebd10015d00ea9c9257c642e3e"}, {"name": "u |
| diff_rebuild_ok | True |
| disagreement_count | 3 |
| duplicate_rule_pairs | 0 |
| four_element_issues | 0 |
| mode | real |
| rule_count | 11 |
| self_test_passed | 119 |
| self_test_total | 119 |
| tag_count | 4 |
| uncovered_disagreements | [] |
| upstream_031_available | True |
| upstream_032_available | True |
| v1_version | 1.0.0 |
| v2_content_sha256 | 6130d934b8f3ebc30b14dd280ef19bbe408198d9f13e991e10c3c3820db262f0 |
| v2_version | 2.0.0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 033_input | inputs/033_input.json | RESEARCHER_INPUT | d9aa5f62a6a04374cd9b148886565a57346535453865bc50a7f5ad774dac5462 |
| upstream_031 | 031_annotation_protocol_v1/outputs/031_annotation_v1.md | UPSTREAM_STEP_031 | 216f80304b92705884b4229b63344c2c45775eebd10015d00ea9c9257c642e3e |
| upstream_032 | 032_interannotator_pilot/outputs/032_kappa.json | UPSTREAM_STEP_032 | efc430da8e4d85dd30ee51c791a05604a9d63a8991ae8d9b2559ed04311fc548 |

## 8. 复现命令

```bash
python -m research_agent run 33 --selftest
python 033_annotation_protocol_v2/s033_annotation_protocol_v2.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
