# 步骤 059/100 · discrepancy_review（分歧复核记录）

> 本文件由程序依据本次真实运行的输入材料与计算结果生成；不手写研究结论，不代替人工复核。

## 1. 规格与数据来源

| 字段 | 值 |
|---|---|
| 步骤 | 059/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 人工复核不一致输出，记录原因 |
| 输入 | 057/058 |
| 输出 | 分歧样本复核记录 |
| 原始验收标准 | 抽样或全量分歧复核；每条分歧归类（标注错/系统缺陷/边界案例） |
| 主产物 | outputs/059_discrepancy_review.md |
| 数据来源标记 | SYNTHETIC_SELFTEST |
| 合成材料声明 | SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE |
| 复核人（来自输入） | 自检复核员 |
| 复核日期（来自输入） | 2026-11-15 |


## 2. 复核模式与覆盖度

模式与抽样比例/参数成文如下，且由 ``select_review_set`` 真实执行。

| 参数 | 值 |
|---|---|
| 复核模式 | full |
| 声明抽样比例 | 1 |
| 固定种子 | 20261115 |
| 策略 | full_census |
| 分歧总数 | 9 |
| 复核集合大小 | 9 |
| 覆盖关系 | 9/9 |
| 实测比例 | 1 |
| 比例可复算 | 1 |
| 复核 ID 无重复 | True |
| 全量覆盖 | True |


抽样路径另以成文参数做真实确定性抽样验证（样本无重复、比例可复算）：

| 参数 | 值 |
|---|---|
| 抽样验证模式 | sampling |
| 抽样验证比例 | 0.5 |
| 抽样验证种子 | 20261115 |
| 应抽数量 | 5 |
| 实抽数量 | 5 |
| 实抽 ID | D001, D004, D005, D006, D009 |
| 无重复 | True |
| 比例可复算 | 0.555556 |


## 3. 分歧配对结果

按样本 ID 对齐基线/改进两系统逐条输出，仅对规范化输出不一致者记为分歧。

| 指标 | 值 |
|---|---|
| 基线记录数 | 12 |
| 改进记录数 | 12 |
| 共同样本数 | 12 |
| 一致样本数 | 3 |
| 分歧样本数 | 9 |
| 基线孤儿 ID | 无 |
| 改进孤儿 ID | 无 |
| 配对守恒 | True |
| 守恒等式 | common_id_count = agreement_count + discrepancy_count |


| 分歧 ID | 样本 ID | 基线输出 | 改进输出 | 差异类型 | 编辑距离 |
|---|---|---|---|---|---|
| D001 | S002 | relevant | irrelevant | label_mismatch | 2 |
| D002 | S003 | partial | relevant | label_mismatch | 7 |
| D003 | S004 | relevant | (空) | missing_output_on_side | 8 |
| D004 | S006 | relevant | partial | label_mismatch | 7 |
| D005 | S007 | undecidable | relevant | label_mismatch | 9 |
| D006 | S008 | partial | irrelevant | label_mismatch | 8 |
| D007 | S009 | (空) | relevant | missing_output_on_side | 8 |
| D008 | S011 | irrelevant | relevant | label_mismatch | 2 |
| D009 | S012 | partial | undecidable | label_mismatch | 8 |


## 4. 三分类规则引擎

规则按优先级升序评估，取首个命中规则，保证每条分歧恰好归入一类；未命中任何规则者显式列为未归类并判不合格。

| 规则 ID | 类别 | 优先级 | 谓词 | 说明 | 启用 |
|---|---|---|---|---|---|
| R1 | system_defect | 10 | invalid_output_on_either_side | 任一侧状态失败、输出为空或标签越界，判为系统缺陷 | True |
| R2 | annotation_error | 20 | gold_label_conflict | 金标准已知且两方均有效时恰有一方命中，判为标注错 | True |
| R3 | boundary_case | 30 | both_valid_and_differ | 两方均有效但不一致，含边界标签或小置信度间隔，判为边界案例 | True |


| 分歧 ID | 判定类别 | 命中规则 | 全部命中 | 理由 |
|---|---|---|---|---|
| D001 | annotation_error | R2 | R2, R3 | 金标准已知且仅一侧命中，按规则判为标注错（命中规则 R2；证据：gold_label=relevant;baseline_label=relevant;improved_label=irrelevant;baseline_matches_gold=True;improved_matches_gold=False） |
| D002 | boundary_case | R3 | R3 | 两方均有效但不一致，按规则判为边界案例（命中规则 R3；证据：canonical_baseline=partial;canonical_improved=relevant;confidence_margin=0.060000;margin_threshold=0.150000;margin_below_threshold=True） |
| D003 | system_defect | R1 | R1 | 至少一侧输出状态失败或标签越界，按规则判为系统缺陷（命中规则 R1；证据：invalid_side=improved;status_baseline=success;status_improved=failed;output_baseline='relevant';output_improved=''） |
| D004 | annotation_error | R2 | R2, R3 | 金标准已知且仅一侧命中，按规则判为标注错（命中规则 R2；证据：gold_label=partial;baseline_label=relevant;improved_label=partial;baseline_matches_gold=False;improved_matches_gold=True） |
| D005 | boundary_case | R3 | R3 | 两方均有效但不一致，按规则判为边界案例（命中规则 R3；证据：canonical_baseline=undecidable;canonical_improved=relevant;confidence_margin=0.080000;margin_threshold=0.150000;margin_below_threshold=True） |
| D006 | boundary_case | R3 | R3 | 两方均有效但不一致，按规则判为边界案例（命中规则 R3；证据：canonical_baseline=partial;canonical_improved=irrelevant;confidence_margin=0.070000;margin_threshold=0.150000;margin_below_threshold=True） |
| D007 | system_defect | R1 | R1 | 至少一侧输出状态失败或标签越界，按规则判为系统缺陷（命中规则 R1；证据：invalid_side=baseline;status_baseline=failed;status_improved=success;output_baseline='';output_improved='relevant'） |
| D008 | annotation_error | R2 | R2, R3 | 金标准已知且仅一侧命中，按规则判为标注错（命中规则 R2；证据：gold_label=relevant;baseline_label=irrelevant;improved_label=relevant;baseline_matches_gold=False;improved_matches_gold=True） |
| D009 | boundary_case | R3 | R3 | 两方均有效但不一致，按规则判为边界案例（命中规则 R3；证据：canonical_baseline=partial;canonical_improved=undecidable;confidence_margin=0.050000;margin_threshold=0.150000;margin_below_threshold=True） |


未归类分歧（必须为空）：无。

## 5. 分类分布统计与守恒

| 指标 | 值 |
|---|---|
| 标注错 annotation_error | 3 |
| 系统缺陷 system_defect | 2 |
| 边界案例 boundary_case | 4 |
| 未归类 unclassified | 0 |
| 三分类之和 | 9 |
| 分歧总数 | 9 |
| 复核集合大小 | 9 |
| 已复核数 | 9 |
| 守恒等式 | total_discrepancies = three_category_sum = reviewed_count |
| 守恒成立 | True |
| 复核集合守恒 | True |


抽样复核的比例不确定性用 Wilson 得分区间量化（纯标准库数值内核）：

| 指标 | 值 |
|---|---|
| 目标类别 | boundary_case |
| 命中数 k | 4 |
| 复核数 n | 9 |
| 置信概率 | 0.975 |
| z 分位数 | 1.95996 |
| 点估计 | 0.444444 |
| 区间下界 | 0.188779 |
| 区间上界 | 0.733349 |


## 6. 复核记录明细（schema）

字段：分歧 ID / 样本 ID / 两方输出 / 分类 / 理由 / 证据引用 / 复核人 / 日期 / 状态。

| 分歧 ID | 样本 ID | 基线输出 | 改进输出 | 分类 | 理由 | 证据引用 | 复核人 | 日期 | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| D001 | S002 | relevant | irrelevant | annotation_error | 金标准标签为 relevant，仅基线一方命中，按规则 R2 判为标注错 | E-059-S002 | 自检复核员 | 2026-11-15 | resolved |
| D002 | S003 | partial | relevant | boundary_case | 两方均有效但标签分别为 partial 与 relevant，置信度差低于阈值，按规则 R3 判为边界案例 | E-059-S003 | 自检复核员 | 2026-11-15 | resolved |
| D003 | S004 | relevant | (空) | system_defect | 改进侧状态失败且输出为空，按规则 R1 判为系统缺陷 | E-059-S004 | 自检复核员 | 2026-11-15 | resolved |
| D004 | S006 | relevant | partial | annotation_error | 金标准标签为 partial，仅改进一方命中，按规则 R2 判为标注错 | E-059-S006 | 自检复核员 | 2026-11-15 | resolved |
| D005 | S007 | undecidable | relevant | boundary_case | 两方均有效但含边界标签 undecidable，置信度差低于阈值，按规则 R3 判为边界案例 | E-059-S007 | 自检复核员 | 2026-11-15 | resolved |
| D006 | S008 | partial | irrelevant | boundary_case | 两方均有效但标签分别为 partial 与 irrelevant，置信度差低于阈值，按规则 R3 判为边界案例 | E-059-S008 | 自检复核员 | 2026-11-15 | resolved |
| D007 | S009 | (空) | relevant | system_defect | 基线侧状态失败且输出为空，按规则 R1 判为系统缺陷 | E-059-S009 | 自检复核员 | 2026-11-15 | resolved |
| D008 | S011 | irrelevant | relevant | annotation_error | 金标准标签为 relevant，仅改进一方命中，按规则 R2 判为标注错 | E-059-S011 | 自检复核员 | 2026-11-15 | reviewed |
| D009 | S012 | partial | undecidable | boundary_case | 两方均有效但含边界标签 partial 与 undecidable，置信度差低于阈值，按规则 R3 判为边界案例 | E-059-S012 | 自检复核员 | 2026-11-15 | reviewed |


## 7. 复核闭环状态机

状态流：pending -> reviewed -> resolved；终态 resolved 拒绝任何动作。

| 当前状态 | 允许的下一状态 |
|---|---|
| pending | reviewed |
| reviewed | resolved |
| resolved | （终态，拒绝动作） |


| 分歧 ID | 起点 | 目标 | 时间 | 操作人 |
|---|---|---|---|---|
| D001 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D001 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D002 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D002 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D003 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D003 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D004 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D004 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D005 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D005 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D006 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D006 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D007 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D007 | reviewed | resolved | 2026-11-15T10:30:00Z | 自检复核员 |
| D008 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |
| D009 | pending | reviewed | 2026-11-15T10:00:00Z | 自检复核员 |


一致性校验违规数：0；复核 schema 问题数：0；引擎与人工记录分类不一致数：0。

## 8. 上游 057/058 交叉核对

上游为可选来源；存在则按 sample_id 集合交叉核对，缺失如实标记，不伪造。

| 上游 | 可用 | 上游 ID 数 | 重合数 | 仅上游 | 仅本次 | 说明 |
|---|---|---|---|---|---|---|
| upstream_057 | True | 24 | 12 | S013, S014, S015, S016, S017, S018, S019, S020, S021, S022, S023, S024 | 无 | 已读取上游产物并按 sample_id 做集合交叉核对 |
| upstream_058 | True | 15 | 12 | S013, S014, S015 | 无 | 已读取上游产物并按 sample_id 做集合交叉核对 |


## 9. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| input_schema_valid | 是 | 结构错误 0 条；两系统逐条结果已装载 | 059_discrepancy_review.json |
| pairing_no_orphan_no_duplicate | 是 | 按样本 ID 对齐，无孤儿 ID、无重复 ID | 059_discrepancy_review.json |
| discrepancies_detected | 是 | 检出分歧 9 条，与配对复算一致 | 059_discrepancy_review.json |
| pairing_conservation | 是 | 共同样本数 = 一致数 + 分歧数 | 059_discrepancy_review.json |
| discrepancy_ids_unique_sequential | 是 | 分歧 ID 唯一且连续编号 | 059_discrepancy_review.json |
| review_mode_declared | 是 | 复核模式 full 与参数成文且合法 | 059_discrepancy_review.json |
| review_params_written_to_artifact | 是 | 模式/比例/种子已写入结构化产物并可复算 | 059_discrepancy_review.json |
| full_review_coverage | 是 | 复核覆盖 9/9，全量覆盖且复核 ID 无重复 | 059_discrepancy_review.json |
| sampling_path_truly_executed | 是 | 固定种子抽样真实执行：无重复、比例可复算、确定性 | 059_verification.json |
| every_discrepancy_classified_once | 是 | 每条分歧恰好归入三类之一；未归类 0 条 | 059_discrepancy_review.json |
| classification_evidence_complete | 是 | 每条分类具备命中规则、证据与理由 | 059_discrepancy_details.jsonl |
| distribution_conservation | 是 | 分歧总数 9 = 三类之和 9 = 已复核数 9 | 059_discrepancy_review.json |
| three_category_sum_matches_review_set | 是 | 分类分布三类之和等于复核集合大小 | 059_discrepancy_review.json |
| reviewed_count_matches_review_set | 是 | 已复核数等于复核集合大小 | 059_discrepancy_review.json |
| status_consistency_clean | 是 | 一致性违规 0 条；未复核不得标 resolved | 059_verification.json |
| no_resolved_without_review | 是 | 7 条 resolved 均经 reviewed 且字段齐全 | 059_verification.json |
| terminal_state_rejects_action | 是 | 终态 resolved 拒绝任何后续动作（真实探测） | 059_verification.json |
| state_machine_replay_matches | 是 | 状态机重放终态与记录状态逐条一致 | 059_verification.json |
| engine_record_agreement | 是 | 引擎分类与人工记录不一致 0 条 | 059_discrepancy_details.jsonl |
| review_record_schema_complete | 是 | 复核记录十字段 schema 完整 | 059_review_records.csv |
| review_records_cover_review_set | 是 | 复核记录集合与复核集合完全一致 | 059_review_records.csv |
| csv_row_count_matches | 是 | CSV 行数 9 应等于复核记录数 9 | 059_review_records.csv |
| jsonl_row_count_matches | 是 | JSONL 行数 9 应等于分歧数 9 | 059_discrepancy_details.jsonl |
| structured_json_roundtrip | 是 | 分歧与复核记录 JSON 往返一致 | 059_discrepancy_review.json |
| upstream_cross_check_recorded | 是 | 057/058 上游可用/不可用如实记录，未伪造 | 059_verification.json |
| markdown_contains_acceptance | 是 | Markdown 回写原始验收标准，便于人工复核 | 059_discrepancy_review.md |
| markdown_contains_all_categories | 是 | 报告包含三分类枚举名称 | 059_discrepancy_review.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 059_discrepancy_review.md |
| module_self_test_all_passed | 是 | 内嵌自测 103/103 通过 | 059_self_test.json |


## 10. 口径说明

- 规则引擎只按输入中成文的规则与证据做机械分类；人工复核的理由、证据引用、复核人、日期、状态均来自输入材料，程序不代人判定。
- 已复核数统计 status 为 reviewed 或 resolved 的记录；未复核不得标 resolved，由状态机重放与一致性校验双重约束。
- 自检模式的材料明确标注 SYNTHETIC，产物不是科研证据；真实模式须由研究者录入 059_input.json，缺输入即阻塞。
- 上游 057/058 产物仅在存在时纳入交叉核对；标识符/产物存在不等于内容已被核实。
- 方法学参数（置信概率、最小理由长度、边界间隔阈值）可通过 ctx.config_value() 覆盖；本次有效配置：{"ci_probability": 0.975, "margin_threshold_override": null, "min_reason_chars": 6}
