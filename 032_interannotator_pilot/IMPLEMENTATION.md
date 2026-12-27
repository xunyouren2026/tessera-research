# 032 interannotator_pilot · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 032/100 |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 2 人预标注，计算 Cohen's kappa |
| 输入 | 031 手册 + 抽样数据 |
| 输出 | 一致性报告 |
| 产物路径 | outputs/032_kappa.json |
| 验收标准 | kappa 达标（领域惯例，如 >=0.7）或不达标有修订计划 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`032_interannotator_pilot/s032_interannotator_pilot.py`
- 是否需人工参与：`是`
- 独立自测：`python 032_interannotator_pilot/s032_interannotator_pilot.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:21+00:00 |
| 结束(UTC) | 2026-12-27T04:37:22+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 一致性统计由纯标准库真实计算；达标判定基于输入/配置阈值，未达标时校验修订计划与低一致标签绑定；结论待人工复核 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_readable | 是 | 主产物可解析且步骤编号/标识正确 | 032_kappa.json |
| raw_items_present_for_recompute | 是 | 产物内保留 37 条原始标注供独立复算 | 032_kappa.json |
| cohen_recomputed_matches_artifact | 是 | 独立复算 kappa=0.622642，产物记录 0.622642 | 032_kappa.json |
| cohen_po_pe_consistent | 是 | po=0.722222, pe=0.263889 与 (po-pe)/(1-pe) 自洽 | 032_kappa.json |
| cohen_in_valid_range | 是 | kappa 处于 [-1,1]：0.622642 | 032_kappa.json |
| marginals_consistent | 是 | 行和 [11, 10, 9, 6] 列和 [12, 9, 10, 5] 总数 36 | 032_confusion.csv |
| weighted_kappas_recomputed | 是 | 线性 0.623529 / 二次 0.632153 复算一致 | 032_weights.csv |
| weighted_two_forms_agree | 是 | 分歧权重形式与相似权重形式互相校验通过 | 032_kappa.json |
| fleiss_components_consistent | 是 | 标注者不足 3 人，按设计不计算 Fleiss kappa | 032_kappa.json |
| krippendorff_recomputed_from_do_de | 是 | alpha 由 Do=0.277778 / De=0.745696 复算一致 | 032_kappa.json |
| percent_agreement_matches_diagonal | 是 | 百分比一致率 0.722222 等于对角线比例 | 032_confusion.csv |
| per_label_complete_and_valid | 是 | 逐标签 kappa 共 4 项，均与类别数一致 | 032_confusion.csv |
| se_and_wald_ci_valid | 是 | SE=0.102953，Wald CI [0.420858, 0.824425] | 032_kappa.json |
| se_recomputed_matches_artifact | 是 | delta-method 标准误独立复算一致 | 032_kappa.json |
| bootstrap_ci_deterministic | 是 | 固定种子 20293403 重抽 2000 次，百分位 CI 复算一致 | 032_kappa.json |
| bootstrap_ci_contains_point | 是 | bootstrap CI [0.397485, 0.812500] 覆盖点估计 | 032_kappa.json |
| threshold_recorded_and_valid | 是 | 阈值 0.7000，来源 input:target_kappa | 032_kappa.json |
| decision_consistent_with_threshold | 是 | 判定 met_target=False，比较 0.622642 vs 0.700000 | 032_kappa.json |
| revision_plan_binding_valid | 是 | 未达标：3 条动作绑定 3 个低一致标签，校验问题 0 条 | 032_kappa.json |
| revision_evidence_closed_loop | 是 | 每条修订证据均指向真实存在的分歧单元 | 032_disagreements.jsonl |
| missing_values_explicitly_accounted | 是 | 显式缺失 1 个，逐条清点 1 个 | 032_kappa.json |
| dropped_pairs_recorded | 是 | 不完整配对 1 条已如实记录 | 032_kappa.json |
| multiformat_artifacts_parseable | 是 | 7 个辅助产物齐全且 CSV/JSONL 可解析：混淆 28 行 / 权重 16 行 | 032_confusion.csv |
| self_test_all_passed | 是 | 内嵌自测 128/128 通过 | 032_self_test.json |
| verification_recompute_all_passed | 是 | 独立复算记录全部通过 | 032_verification.json |
| report_contains_all_key_values | 是 | Markdown 报告含 kappa 数值与原始验收标准 | 032_kappa_report.md |
| main_artifact_exists | 是 | 主产物 032_kappa.json 存在 | 032_interannotator_pilot/outputs/032_kappa.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 26 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_031'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 032_confusion.csv | 1775 | 5fa89df0e306a75ac905132c46e84de566afdce61b39618b47411144041734ad |
| 032_disagreements.jsonl | 2775 | 810a5811b99ed0ee2645e5d0d5b218f32706c3d37a239f940501c52473a2208d |
| 032_kappa.json | 18357 | 6578357291cf155de50613942721464c6b4a1c6a7eda3b09213a04ca52c4d01b |
| 032_kappa_report.md | 6941 | a39b031f65a4ace72263a5a4e3322dc9e4f7951dec30cf8a0618986a28319461 |
| 032_self_test.json | 49311 | 44b0f1d5b121c4d0791958e3ecbe8856dedfb0551ed9a57b91874dae784ff341 |
| 032_summary.txt | 699 | a17e4db152d17def692d2039c43de8dbbe18563bdc262493e2dbbc1620555039 |
| 032_verification.json | 616 | 2ba906fc78037c3b5b39efb5d2d439d1c066945b5d8cd84dc76b81d8a94e0320 |
| 032_weights.csv | 1422 | 6a85d05c4d9a224ddfd71fac05744dc3d6ac526e08a698f0b77d1d89606f46ab |
| _manifest.json | 1727 | 355fc1ce7499b2bbe7a63ffcf2231dd8f82024677aea76c29ff7ef1ff60c7f8a |
| _result.json | 7599 | d9cb8e6e2b0c6ba0363268fff02bc04304ec20f31c33f4261329f1386f1cadad |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| cohen_kappa | 0.6226415094339622 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "032_input", "origin": "RESEARCHER_INPUT", "path": "inputs/032_input.json", "rows": 1, "sha256": "1acf5a821e61df6ddc5c6271596c0de654f96ef755a1ea7130af077fa5ef53eb"}, {"name": "upstream_031", "origin": "UPSTREAM_STEP_031", "path": "031_annotation_protocol_v1/outputs/031_annotation_v1.md", "rows": 1, "sha256": "216f80304b92705884b4229b63344c2c45775eebd10015d00ea9c9257c642e3e"}] |
| fleiss_kappa | None |
| krippendorff_alpha | 0.6274921301154249 |
| low_agreement_labels | ["cohesive_failure", "interfacial_failure", "mixed_failure"] |
| met_target | False |
| mode | real |
| n_items | 37 |
| n_missing | 1 |
| percent_agreement | 0.7222222222222222 |
| self_test_passed | 128 |
| self_test_total | 128 |
| target_kappa | 0.7 |
| upstream_031_available | True |
| weighted_linear_kappa | 0.6235294117647059 |
| weighted_quadratic_kappa | 0.6321525885558583 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 032_input | inputs/032_input.json | RESEARCHER_INPUT | 1acf5a821e61df6ddc5c6271596c0de654f96ef755a1ea7130af077fa5ef53eb |
| upstream_031 | 031_annotation_protocol_v1/outputs/031_annotation_v1.md | UPSTREAM_STEP_031 | 216f80304b92705884b4229b63344c2c45775eebd10015d00ea9c9257c642e3e |

## 8. 复现命令

```bash
python -m research_agent run 32 --selftest
python 032_interannotator_pilot/s032_interannotator_pilot.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
