# 098 defense_slides · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 098/100 |
| 阶段 | 阶段八：返修、答辩与结题（093-100） |
| 职责 | 准备答辩 PPT：问题—方法—贡献—局限 |
| 输入 | 097 |
| 输出 | 答辩 slides |
| 产物路径 | outputs/098_slides.pdf |
| 验收标准 | 结构四段式；一页一事；局限单独成页；时长可控 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`098_defense_slides/s098_defense_slides.py`
- 是否需人工参与：`是`
- 独立自测：`python 098_defense_slides/s098_defense_slides.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:37+00:00 |
| 结束(UTC) | 2026-12-27T04:27:37+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 答辩稿只做结构层核对与时长估算：四段式、一页一事、局限单独成页与时长上限全部由输入材料与上游 097 产物复算得到；不评价学术贡献、不代写研究结论、不代替作者上台答辩。上游 097 缺失时如实记为不可用，不以任何方式推断其内容。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| defense_pdf_exists_and_is_pdf | 是 | 主产物 098_slides.pdf 字节 4202，PDF 头尾合法=True | 098_slides.pdf |
| pdf_xref_offsets_point_to_objects | 是 | 从 PDF 字节解析出 13 个对象偏移，逐个指向对应 'N 0 obj'=True | 098_slides.pdf |
| pdf_structure_validated | 是 | 字节级校验 all_ok=True，页数声明 4，内容流 4 个 | 098_slides.pdf |
| pdf_page_count_equals_slide_total | 是 | PDF 内声明页数 4，内容流 4 个，幻灯片 4 张 | 098_slides.pdf |
| companion_markdown_with_declarations | 是 | 同名 .md 3205 字符，逐页小节 4 个 / 幻灯片 4 张，含全部机器标记 | 098_slides.md |
| structured_report_complete | 是 | 结构化报告区块 15/15 齐备，缺失 [] | 098_defense_slides.json |
| four_part_structure_complete_and_ordered | 是 | 段落顺序 ['question', 'method', 'contribution', 'limitation']，缺失 []，顺序正确=True，各段连续=True | 098_structure_audit.csv |
| one_topic_per_page_holds | 是 | 混页 0 页，要点超载 0 页，重算混页 0 | 098_structure_audit.csv |
| limitation_isolated_on_own_page | 是 | 局限页 1 页（页号 [4]），混页 0 条，连续=True | 098_structure_audit.csv |
| estimated_time_within_total_budget | 是 | 估算总用时 0.4 分钟，上限 15.0 分钟，在限内=True | 098_slide_timing.csv |
| time_estimate_recomputed_from_word_counts | 是 | 逐页用时合计 0.4000 分钟；按词数÷语速手算 0.4000 分钟；语速 130 词/分 | 098_slide_timing.csv |
| timing_csv_matches_recomputed_minutes | 是 | 时长表 4 行，CSV 分钟合计 0.4000，复算合计 0.4000 | 098_slide_timing.csv |
| structure_csv_matches_slide_pages | 是 | 结构核对表 4 行，其中局限页 1 页 | 098_structure_audit.csv |
| compression_plan_consistent_with_deficit | 是 | 总时长在限内，无需压缩，压缩方案为空 | 098_slide_timing.csv |
| upstream_availability_recorded_truthfully | 是 | 上游 097 可用=True，产物记录的可用标记=True，不可用原因已登记=False | 098_defense_slides.json |
| human_confirmation_gate_state_consistent | 是 | 人工确认状态 confirmed；确认人 合成作者 B（Synthetic Candidate B） | 098_defense_slides.json |
| verification_and_selftest_records_written | 是 | 内嵌自测 200/200 通过，核验记录登记 6 个产物 | 098_self_test.json |
| artifacts_recomputed_from_disk_consistent | 是 | 磁盘复算 10 项，一致=True | 098_verification.json |
| scope_statements_declared_in_artifacts | 是 | 边界声明在中文全文与结构化报告中均出现，声明条目 6 条 | 098_defense_slides.json |
| overall_state_consistent_with_components | 是 | 产物记录的总体状态 ready_for_defense；阻断性问题 0 条，提示 0 条 | 098_defense_slides.json |
| every_page_carries_speaker_script | 是 | 无讲稿的页 0 页；结构核对表 4 行 | 098_structure_audit.csv |
| deck_fingerprint_recomputed_matches | 是 | 重新计算的指纹 88c381a6e7d6ea63…，产物记录 88c381a6e7d6ea63… | 098_defense_slides.json |
| main_artifact_exists | 是 | 主产物 098_slides.pdf 存在 | 098_defense_slides/outputs/098_slides.pdf |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 22 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_097'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 098_defense_slides.json | 14257 | 51be7f2c7114a11e3daecd755999969ad7c1db81215211558a9abb73b69c3c20 |
| 098_self_test.json | 58751 | fc8ec9ae9f046e72f71326f4ff7c8d6969ebc3075629b6cf6d42ba0a99488432 |
| 098_slide_timing.csv | 509 | fa70bada72e730bcb9152900047519d3ccf250a8e76c2c3e6ca0bb5989a898f2 |
| 098_slides.md | 4625 | e9c2891e7997a3e5d280d2f982cc956add08628a66a3b5e697c2835c953cf26e |
| 098_slides.pdf | 4202 | bc0b9faad2c8175cbe4c24c7feff788920576ee0d73961a030bddb153b2dd4c3 |
| 098_structure_audit.csv | 529 | edf204dd7fb695af8552700b03fe46b6f5018471d17790690bf8dcfc456fdf3d |
| 098_verification.json | 4103 | dbd283be8940ef2b04cca821228b284e59ea5bc931f58df962ff166e16a489f4 |
| _manifest.json | 1529 | 3939234d94b45ba623b5e3bf9a845c03348a16d0b24fd100dc794f6e6639ea66 |
| _result.json | 8454 | 9e9172ceb1fd49aa8827b1ef4f726beccb7a1bd6c3c037be08fac6ef568cafe7 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| compression_page_total | 0 |
| compression_pages | [] |
| data_origins | [{"name": "098_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/098_input.json", "rows": 1, "sha256": "1b7010eabd5a3200d285217a37a4e1889799e97f53c04c4d1651a1011bf8c7af"}, {"name": "upstream_097", "origin": "UPSTREAM_STEP_097", "path": "097_thesis_integration/outputs/097_thesis_draft.pdf", "rows": 1, "sha256": "51e637f4ca54894d46a96df551939bb385c876cf6a05811b0bb412b9b37dd34a"}] |
| defense_title | 合成答辩演练稿（Synthetic Defense Deck） |
| deficit_minutes | 0.0 |
| error_finding_total | 0 |
| estimated_total_minutes | 0.4 |
| fingerprint | 88c381a6e7d6ea636828b1c4aecc1cb0234604089bbad6e22c437f20a83e9a5c |
| human_gate_state | confirmed |
| limitation_contiguous | True |
| limitation_mixed_total | 0 |
| limitation_page_total | 1 |
| missing_sections | [] |
| mixed_topic_page_total | 0 |
| mode | selftest |
| order_valid | True |
| overall_state | ready_for_defense |
| overloaded_page_total | 0 |
| page_budget_minutes | 2.0 |
| pdf_byte_length | 4202 |
| pdf_page_count | 4 |
| pdf_validation_ok | True |
| point_total | 4 |
| requires_human_confirmation | True |
| section_order | ["question", "method", "contribution", "limitation"] |
| section_page_counts | {"contribution": 1, "limitation": 1, "method": 1, "question": 1} |
| sections_contiguous | True |
| self_test_passed | 200 |
| self_test_total | 200 |
| slide_total | 4 |
| total_budget_minutes | 15.0 |
| upstream_available | True |
| upstream_path | 097_thesis_integration/outputs/097_thesis_draft.pdf |
| warning_finding_total | 0 |
| within_budget | True |
| words_per_minute | 130 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 098_input | selftest_inputs/098_input.json | SYNTHETIC_SELFTEST | 1b7010eabd5a3200d285217a37a4e1889799e97f53c04c4d1651a1011bf8c7af |
| upstream_097 | 097_thesis_integration/outputs/097_thesis_draft.pdf | UPSTREAM_STEP_097 | 51e637f4ca54894d46a96df551939bb385c876cf6a05811b0bb412b9b37dd34a |

## 8. 复现命令

```bash
python -m research_agent run 98 --selftest
python 098_defense_slides/s098_defense_slides.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
