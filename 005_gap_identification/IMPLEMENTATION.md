# 005 gap_identification · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 005/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 归纳三类 gap：没人做过/做过有缺陷/新场景未验证 |
| 输入 | 004 文献矩阵 |
| 输出 | gap 清单（类型+支撑文献+理由） |
| 产物路径 | outputs/005_gap_list.json |
| 验收标准 | 每条 gap 有支撑文献或明确的空白论证；三类中至少覆盖两类 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`005_gap_identification/s005_gap_identification.py`
- 是否需人工参与：`否`
- 独立自测：`python 005_gap_identification/s005_gap_identification.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:43:34+00:00 |
| 结束(UTC) | 2026-12-27T05:43:34+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | gap 陈述、类型、支撑文献、空白论证均来自输入材料；程序只做分类、绑定、充分性/覆盖度/多对多关系计算与渲染，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| gap_count_positive | 是 | gap 候选数 4 | 005_gap_list.json |
| all_gaps_have_valid_type | 是 | 合法类型 4/4 | 005_gap_list.json |
| every_gap_has_evidence_or_blank | 是 | 每条 gap 至少有一条有效支撑文献或一条充分的空白论证 | 005_gap_list.json |
| blank_arguments_sufficient | 是 | 空白论证充分 3/3 | 005_verification.json |
| coverage_at_least_two_types | 是 | 覆盖类数 3，要求 >= 2 | 005_metrics.json |
| coverage_metrics_recomputable | 是 | 从 gap 清单重算覆盖度与写入值一致 | 005_metrics.json |
| evidence_links_bound_to_pool | 是 | 全部有效关系边指向文献池内条目 | 005_evidence_links.jsonl |
| no_dangling_references | 是 | 悬空引用 0 条 | 005_verification.json |
| no_unresolved_duplicates | 是 | 重复记录 0 条 | 005_verification.json |
| no_unresolved_contradictions | 是 | 矛盾记录 0 条 | 005_verification.json |
| multi_to_multi_relation_present | 是 | 多支撑 gap 0，多 gap 文献 1 | 005_gap_list.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 005_gap_list.json |
| csv_row_count_matches | 是 | CSV 行数 4 应等于 gap 数 4 | 005_gap_rows.csv |
| link_jsonl_row_count_matches | 是 | 关系 JSONL 行数应等于关系边数 3 | 005_evidence_links.jsonl |
| markdown_contains_all_gap_ids | 是 | Markdown 报告包含全部 gap_id | 005_gap_report.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 005_gap_report.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 005_gap_report.md |
| coverage_entropy_bounded | 是 | 归一熵 0.9464 | 005_metrics.json |
| module_self_test_all_passed | 是 | 内嵌自测 109/109 通过 | 005_self_test.json |
| main_artifact_exists | 是 | 主产物 005_gap_list.json 存在 | 005_gap_identification/outputs/005_gap_list.json |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_004'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 005_evidence_links.jsonl | 252 | 4ef3ad980e7b9b561920fab36a46c4fd476566aca6b2660f100b9e0b9db281a8 |
| 005_gap_list.json | 14885 | c3d4fae338ebc8157fc4e173609bf55fd45b78517b35e1211520d881b215fe65 |
| 005_gap_report.md | 6262 | da9f79a3fe41685591f7df73b94209cb15527f968413ec49ccd3c954c247f6e7 |
| 005_gap_rows.csv | 805 | 7f1976267c67692b9b29c41a86841129756967dc9ff6b54b205137cec81e6fe9 |
| 005_metrics.json | 2426 | 40ae5921ea12334c5eabaab1332a9ac2ff4852733c71de4c9e15ee7656988eef |
| 005_self_test.json | 24797 | 4f38d428c8b044db4cacb52b85539370a34b28eb5b8928f51759dda747f76beb |
| 005_verification.json | 1554 | 89c22cc66d48cffb77111ee0517146a9dac0bb1b10692522f69c052bd3302731 |
| _manifest.json | 1526 | 1f49bcf89f8f488e586ebd8910c9c868c93c37264adfdb27ee46d8de274dc9e5 |
| _result.json | 5928 | ff90fb9b774f1f732a6c2956074e84ff9eb5dc18f92a3cde72f3e255be6e904a |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| blank_assessment_count | 3 |
| contradiction_count | 0 |
| coverage_count | 3 |
| coverage_entropy | 1.5 |
| coverage_ratio | 1.0 |
| dangling_count | 0 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "005_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/005_input.json", "rows": 1, "sha256": "dc08fb2b2c8ace6d6db97916f22fc6cdfce31b0a05c81e16d3474d9e6891c97c"}, {"name": "upstream_004", "origin": "UPSTREAM_STEP_004", "path": "004_deep_read_matrix/outputs/004_read_matrix.csv", "rows": 1, "sha256": "935dac51e641eeffdd1ba09da02573054a6174b09671611daa7a0d038d9d7973"}] |
| duplicate_count | 0 |
| gap_count | 4 |
| min_coverage_met | True |
| mode | selftest |
| reference_count | 7 |
| schema_warning_count | 0 |
| self_test_passed | 109 |
| self_test_total | 109 |
| upstream_used | True |
| valid_link_count | 3 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 005_input | selftest_inputs/005_input.json | SYNTHETIC_SELFTEST | dc08fb2b2c8ace6d6db97916f22fc6cdfce31b0a05c81e16d3474d9e6891c97c |
| upstream_004 | 004_deep_read_matrix/outputs/004_read_matrix.csv | UPSTREAM_STEP_004 | 935dac51e641eeffdd1ba09da02573054a6174b09671611daa7a0d038d9d7973 |

## 8. 复现命令

```bash
python -m research_agent run 5 --selftest
python 005_gap_identification/s005_gap_identification.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
