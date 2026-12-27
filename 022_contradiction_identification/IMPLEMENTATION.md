# 022 contradiction_identification · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 022/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 识别矛盾点及样本/方法差异 |
| 输入 | 019 提取表 |
| 输出 | 矛盾对清单 + 根源初判 |
| 产物路径 | outputs/022_contradictions.json |
| 验收标准 | 每对矛盾给出 stance 与可能根源（样本/方法/定义）；不断言谁对 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`022_contradiction_identification/s022_contradiction_identification.py`
- 是否需人工参与：`否`
- 独立自测：`python 022_contradiction_identification/s022_contradiction_identification.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:01+00:00 |
| 结束(UTC) | 2026-12-27T05:01:01+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 结论声明、数值与来源均来自输入材料；程序只做极性抽取、量纲归一化、可比性判定与矛盾分类，可比性不足即标不可判定，不断言谁对谁错 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_valid_json | 是 | 主产物 pairs 字段存在，共 2 对 | 022_contradictions.json |
| pairs_enumerated_from_combinations | 是 | 实际判定对 2 + 去重移除 0 应等于组合数 2 | 022_contradictions.json |
| every_pair_binds_both_sides | 是 | 2/2 对具备双方证据绑定 | 022_contradictions.json |
| every_pair_has_source_locators | 是 | 2/2 对具备来源定位 | 022_contradictions.json |
| every_pair_has_rationale | 是 | 2/2 对具备判定依据（>= 24 字） | 022_contradictions.json |
| pair_ids_unique | 是 | 2 个唯一 pair_id / 2 对 | 022_contradictions.json |
| verdicts_and_types_within_enum | 是 | verdict 合法 2/2，类型合法 2/2 | 022_contradictions.json |
| incomparable_marked_undecidable | 是 | 2/2 个不可比对正确标为不可判定且强度为 0 | 022_comparability.json |
| strength_bounded_and_recomputable | 是 | 逐对重算加权强度与证据折扣，与产物一致 | 022_verification.json |
| evidence_sufficiency_consistent | 是 | 门槛 min_n=30, score>=0.6; 证据不足对强度不超过原始值 | 022_verification.json |
| every_contradiction_has_root_cause | 是 | 0/0 个矛盾对给出根源初判 | 022_contradictions.json |
| comparability_records_match_pairs | 是 | 可比性明细 2 条 / 判定对 2 | 022_comparability.json |
| pairs_csv_row_count_matches | 是 | CSV 2 行 / 判定对 2，含 evidence/来源列 | 022_pairs.csv |
| claims_csv_row_count_matches | 是 | 声明 CSV 4 行 / 声明 4 条 | 022_claims.csv |
| markdown_declares_topics_acceptance_policy | 是 | 报告含 2 个 topic、验收标准与不判定谁对声明 | 022_contradictions.md |
| structured_json_roundtrip | 是 | 2/2 对 JSON 往返一致 | 022_contradictions.json |
| module_self_test_all_passed | 是 | 内嵌自测 118/118 通过 | 022_self_test.json |
| main_declares_data_origin | 是 | 主产物 data_origin=RESEARCHER_INPUT | 022_contradictions.json |
| main_artifact_exists | 是 | 主产物 022_contradictions.json 存在 | 022_contradiction_identification/outputs/022_contradictions.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 18 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_019'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 022_claims.csv | 1240 | 59e75c52d536334a917ffcf2d109da9fec86ebd0a4c189f85c086365fd8e974f |
| 022_claims.json | 4870 | 7eba7fdbd520b099dba92e2d676a6af7f33e2f191d92c7fb137ccf88013697b9 |
| 022_comparability.json | 1778 | 7fafe7f024839ecc58eb7164c61d586df735bb65c37783df7f495394c5261d3e |
| 022_contradictions.json | 22903 | c8debfa378c193ed48ca6a19b56d57f58a0434180a6be9ea8d5bbb7dff4ddeeb |
| 022_contradictions.md | 9245 | 4bf5feefefeab7307874f745decee619733e8608de72b117a5a88b8c43f317ad |
| 022_pairs.csv | 2231 | b622a848340659247abc69a6dd2008fa374333271486fc1ef2a706d8b00d378a |
| 022_self_test.json | 28319 | 2cc80154c32cee5bde644b9a037dd283fa5caa259ada6052a5a53509de119265 |
| 022_verification.json | 6133 | 6c126ac65c71c7f6e31a0504ebcd73904e8c7c132b7df298f91d5fd99937d041 |
| _manifest.json | 1734 | 2d784c9fc69b7678fddb021f3e600a543a5798d1183a22b890909df1ec71b72c |
| _result.json | 5998 | f0ac9890590a1a6faf3cff0fa41d82567411bc7ee356a390868fa297ee023ac8 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| claim_count | 4 |
| consistent_pairs | 0 |
| contradiction_pairs | 0 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "upstream_019", "origin": "UPSTREAM_STEP_019", "path": "019_structured_extraction/outputs/019_extractions.json", "rows": 1, "sha256": "f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8"}, {"name": "022_input", "origin": "RESEARCHER_INPUT", "path": "inputs/022_input.json", "rows": 1, "sha256": "dbce1c1757ad007ffb502da299ab91531762cb2d75c3412ce8cb88abb91399c0"}] |
| insufficient_evidence_pairs | 2 |
| mean_strength | 0.0 |
| mode | real |
| pair_count | 2 |
| removed_duplicate_pairs | 0 |
| schema_warnings | 2 |
| self_test_passed | 118 |
| self_test_total | 118 |
| topic_count | 2 |
| undecidable_pairs | 2 |
| upstream_019_used | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| upstream_019 | 019_structured_extraction/outputs/019_extractions.json | UPSTREAM_STEP_019 | f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8 |
| 022_input | inputs/022_input.json | RESEARCHER_INPUT | dbce1c1757ad007ffb502da299ab91531762cb2d75c3412ce8cb88abb91399c0 |

## 8. 复现命令

```bash
python -m research_agent run 22 --selftest
python 022_contradiction_identification/s022_contradiction_identification.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
