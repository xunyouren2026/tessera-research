# 006 research_question · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 006/100 |
| 阶段 | 阶段一：选题与开题（001-012） |
| 职责 | 收窄成一句可证伪、有边界的研究问题 |
| 输入 | 005 gap 清单 |
| 输出 | 唯一主问题陈述（PICO/变量形式） |
| 产物路径 | outputs/006_research_question.md |
| 验收标准 | 问题含人群/对象、干预或现象、结局三要素；可证伪；边界明确不含无限外推 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`006_research_question/s006_research_question.py`
- 是否需人工参与：`否`
- 独立自测：`python 006_research_question/s006_research_question.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:56:22+00:00 |
| 结束(UTC) | 2026-12-27T04:56:22+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 问题文本、PICO、变量、边界、版本均来自输入材料；程序只做解析、可证伪性/边界检查、gap 对应与版本化，不代写研究问题 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| question_text_nonempty | 是 | 主问题长度 63 字符 | 006_question.json |
| pico_three_elements_present | 是 | 缺失三要素 [] | 006_question.json |
| pico_annotated_spans_valid | 是 | 已定位要素 4/4 | 006_pico_rows.csv |
| outcome_measurable | 是 | 可测量结局信号 ['率', '错误率'] | 006_metrics.json |
| comparable_condition_present | 是 | 比较信号 ['相较于', '是否', '改变'] | 006_metrics.json |
| interrogative_structure | 是 | 主问题含疑问/可检验结构 | 006_question.json |
| falsifiable_flag_true | 是 | 可证伪评分 1.0000，阻断项 [] | 006_metrics.json |
| falsifiability_recomputable | 是 | 从问题文本/PICO 重算可证伪性与写入值一致 | 006_metrics.json |
| boundary_terms_present | 是 | 边界限定词 8 个 | 006_verification.json |
| no_unbounded_extrapolation | 是 | 无限外推词 [] | 006_verification.json |
| gap_alignment_exists | 是 | 目标 gap G01 在目录 5 条内 | 006_verification.json |
| gap_alignment_overlap_positive | 是 | 与 gap 陈述词元重合 0.1897 | 006_verification.json |
| version_chain_valid | 是 | 版本链问题 [] | 006_versions.jsonl |
| version_count_sufficient | 是 | 版本数 3 | 006_versions.jsonl |
| version_hash_unique | 是 | 各版本内容哈希互不相同 | 006_versions.jsonl |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 006_question.json |
| pico_csv_row_count_matches | 是 | CSV 行数 6 应等于要素+变量数 6 | 006_pico_rows.csv |
| version_jsonl_row_count_matches | 是 | 版本 JSONL 行数应等于版本数 3 | 006_versions.jsonl |
| main_markdown_contains_question | 是 | 主产物 Markdown 含唯一主问题原文 | 006_research_question.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 006_research_question.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 006_research_question.md |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 006_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 92/92 通过 | 006_self_test.json |
| main_artifact_exists | 是 | 主产物 006_research_question.md 存在 | 006_research_question/outputs/006_research_question.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 5 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_005'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 006_metrics.json | 1127 | fc71f3e05ca5ea5979b4ee6ee148f57c6b68db36bcb74c8522401d7f26f5bbe8 |
| 006_pico_rows.csv | 481 | 688f4bdadcab472c023e48767b3bf595309a2b9def08e39fd833125fe1cbcf58 |
| 006_question.json | 14349 | a6eabd7912c284d6b0518334a97b702e8a7ed589dd58a1f259178aae51f79999 |
| 006_research_question.md | 6155 | ecfb480d57ecbe15f261e2ddfc64b16f39c070c2b052818fe6583f7f8d1952a8 |
| 006_self_test.json | 31692 | f58f1a7b73c17ceca92d8ff8c43cd124bd4748d64cc9540138f157eabcc9fb32 |
| 006_verification.json | 1650 | 39b042be24567a156ad58b4d780a962f9199c9830dac8cb1e531e07f4ed1e3ef |
| 006_versions.jsonl | 1450 | 894fbba3651307840a630778b29421eddc5acae28adb1d4e74a8d835ea94d2eb |
| _manifest.json | 1529 | 5707a342bbd3527f5f38cf6444f017f52311238630d8ed418d260fabdef71a55 |
| _result.json | 7355 | b30017abbed035337e575b2fa92cce29e1a0811ac13161bbb2b7e2a0a4c553c3 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| boundary_has_hits | True |
| boundary_overreach_free | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "upstream_005", "origin": "UPSTREAM_STEP_005", "path": "005_gap_identification/outputs/005_gap_list.json", "rows": 1, "sha256": "5356cf0d5d3c3300e55025f97682d95c309a4fd8b5eb852699524336ee2d3cc3"}, {"name": "006_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/006_input.json", "rows": 1, "sha256": "78d695da2d3fb889dc79e01b7b5446ae9262b1e706ced62fc96cdae480547964"}, {"name" |
| falsifiability_score | 1.0 |
| falsifiable | True |
| gap_aligned | True |
| gap_catalog_size | 5 |
| gap_overlap | 0.189655 |
| mode | selftest |
| pico_required_present | True |
| question_char_length | 63 |
| schema_error_count | 0 |
| self_test_passed | 92 |
| self_test_total | 92 |
| upstream_used | True |
| version_count | 3 |
| version_problems | 0 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| upstream_005 | 005_gap_identification/outputs/005_gap_list.json | UPSTREAM_STEP_005 | 5356cf0d5d3c3300e55025f97682d95c309a4fd8b5eb852699524336ee2d3cc3 |
| 006_input | selftest_inputs/006_input.json | SYNTHETIC_SELFTEST | 78d695da2d3fb889dc79e01b7b5446ae9262b1e706ced62fc96cdae480547964 |
| 006_input | selftest_inputs/006_input.json | SYNTHETIC_SELFTEST | 78d695da2d3fb889dc79e01b7b5446ae9262b1e706ced62fc96cdae480547964 |
| 006_input | selftest_inputs/006_input.json | SYNTHETIC_SELFTEST | 78d695da2d3fb889dc79e01b7b5446ae9262b1e706ced62fc96cdae480547964 |
| 006_input | selftest_inputs/006_input.json | SYNTHETIC_SELFTEST | 78d695da2d3fb889dc79e01b7b5446ae9262b1e706ced62fc96cdae480547964 |

## 8. 复现命令

```bash
python -m research_agent run 6 --selftest
python 006_research_question/s006_research_question.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
