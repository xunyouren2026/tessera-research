# 074 negative_result_interpretation · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 074/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 解释阴性结果可能原因 |
| 输入 | 070 + 030 |
| 输出 | 阴性结果解释 |
| 产物路径 | outputs/074_negative.md |
| 验收标准 | 三选一及以上（假设错/功效不足/方法不灵敏）有依据；不粉饰 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`074_negative_result_interpretation/s074_negative_result_interpretation.py`
- 是否需人工参与：`否`
- 独立自测：`python 074_negative_result_interpretation/s074_negative_result_interpretation.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:27+00:00 |
| 结束(UTC) | 2026-12-27T04:27:27+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 三类原因的 supported 均由数值复算得出；方法不灵敏或功效不足时关闭假设层面解释；待审表述逐条给出降级理由，不写倾向性结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_sections_complete | 是 | 主产物含 10/10 节且列出全部检验 ID | 074_negative.md |
| structured_schema_complete | 是 | 结构化产物含 9/9 个必需字段，记录数 4 | 074_structured.json |
| all_tests_kept_negative | 是 | 4 条检验的概率值均不低于各自 alpha，未改为阳性 | 074_structured.json |
| at_least_one_cause_with_evidence_per_test | 是 | 每条检验至少 1 类原因有数值依据；不同原因覆盖 3/3 类 | 074_cause_evidence.csv |
| three_causes_fixed_per_record | 是 | 每条记录均含三条固定原因编号 ['HYPOTHESIS_NOT_SUPPORTED', 'INSUFFICIENT_POWER', 'METHOD_INSENSITIVE'] | 074_cause_evidence.csv |
| supported_causes_have_numeric_basis | 是 | 逐条检查 12 条原因证据结构，supported=True 者均带数值依据与证据引用 | 074_cause_evidence.csv |
| causes_and_metrics_recomputed_from_artifact | 是 | 从产物独立复算 4 条检验的原因与数值，不一致项：无 | 074_structured.json |
| method_and_power_gates_respected | 是 | 方法不灵敏或功效不足成立时，假设层面解释均被门控关闭 | 074_structured.json |
| all_proposed_statements_audited | 是 | 待审表述 4 条全部留下等级与理由记录 | 074_statement_audit.jsonl |
| neutral_wording_has_no_positive_spin | 是 | 中性解释文本不含把阴性写成阳性的倾向性措辞 | 074_negative.md |
| verdict_never_promoted_to_positive | 是 | 判定档位仅取预定义中性档：['方法灵敏度不足，读数不可据以判定假设', '现有数据不足以判定', '证据不支持所关注的效应水平'] | 074_structured.json |
| evidence_csv_rows_match | 是 | 明细 CSV 12 行 = 期望 12 行，表头齐全 | 074_cause_evidence.csv |
| audit_jsonl_structure | 是 | JSONL 含链头/链尾与 4 条表述审计记录 | 074_statement_audit.jsonl |
| hash_chain_valid | 是 | 逐检验哈希链 4 条，独立重算一致 | 074_statement_audit.jsonl |
| upstream_cross_references_recorded | 是 | 交叉引用 3 个目标全部登记状态；可用 2 / 缺失 1 | 074_structured.json |
| input_provenance_present | 是 | 数据血缘 3 条，含 074_input 与 SHA-256 | 074_structured.json |
| module_self_test_all_passed | 是 | 内嵌自测 108/108 通过 | 074_self_test.json |
| report_declares_data_origin | 是 | 主产物如实声明数据来源（自检/研究者录入） | 074_negative.md |
| verdict_distribution_consistent | 是 | 判定档位分布合计 4 = 检验数 4 | 074_verification.json |
| main_artifact_exists | 是 | 主产物 074_negative.md 存在 | 074_negative_result_interpretation/outputs/074_negative.md |
| declared_artifacts_exist | 是 | 声明产物 6 个，实际存在 6 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 3 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_030', 'UPSTREAM_STEP_070'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 074_cause_evidence.csv | 7707 | 7fd904f0b8e0ef224e9db43280ce34a3d482461dc0ea2f903123a2dc1f51574e |
| 074_negative.md | 11261 | be15837f3ffa4a969bda2820fd4d24b3d65291d70f5a294b0ac22a69dacbdc67 |
| 074_self_test.json | 23953 | dea45aba5fdaa09bd21258f02d15616a133bf6fb9b1eea8e0042c9f09b579b0d |
| 074_statement_audit.jsonl | 2256 | 794cb315cd4f46ef7bddcf505626bdbd1ec6a9dc5261349b57c40984375ab104 |
| 074_structured.json | 29154 | 1bf50bc80d1400654e981fe3241c5a71bc0620707f760b744b9c68bf56aa8edf |
| 074_verification.json | 3234 | 80e0a64815d03b24c0884750896204585fe924a5ecab154fcfd912365a83258e |
| _manifest.json | 1332 | 2420b29aba1419293bdbd40a87c3dadddea230ced9695785429bae67b02cfdfd |
| _result.json | 7100 | 8b33c447978beb34ece2cad8e91e5c78ecad6e825d97a217f9f435b1a5f2b3fe |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| all_negative | True |
| cause_counts | {"HYPOTHESIS_NOT_SUPPORTED": 1, "INSUFFICIENT_POWER": 2, "METHOD_INSENSITIVE": 2} |
| chain_ok | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "074_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/074_input.json", "rows": 1, "sha256": "51e7cd8067f3ad718c8490885bea8c5f7ca88f452887ecdb467238dabe2d931b"}, {"name": "upstream_070", "origin": "UPSTREAM_STEP_070", "path": "070_hypothesis_testing/outputs/070_tests.json", "rows": 1, "sha256": "6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed"}, {"name": " |
| distinct_supported_causes | 3 |
| mode | selftest |
| self_test_passed | 108 |
| self_test_total | 108 |
| statement_flagged | 4 |
| statement_total | 4 |
| test_total | 4 |
| upstream_available | 2 |
| upstream_unavailable | 1 |
| verdict_counts | {"方法灵敏度不足，读数不可据以判定假设": 2, "现有数据不足以判定": 1, "证据不支持所关注的效应水平": 1} |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 074_input | selftest_inputs/074_input.json | SYNTHETIC_SELFTEST | 51e7cd8067f3ad718c8490885bea8c5f7ca88f452887ecdb467238dabe2d931b |
| upstream_070 | 070_hypothesis_testing/outputs/070_tests.json | UPSTREAM_STEP_070 | 6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed |
| upstream_030 | 030_power_analysis/outputs/030_power.md | UPSTREAM_STEP_030 | e8d960b3ed455e8317868697f303c0577d43858e84c0c92a26c5d510db51d0ee |

## 8. 复现命令

```bash
python -m research_agent run 74 --selftest
python 074_negative_result_interpretation/s074_negative_result_interpretation.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
