# 064 结果记录完整性复核报告

- 步骤规格职责：检查每条结果是否有输入/输出/环境/时间
- 原始验收标准：100% 结果记录四要素齐全；缺一项即标记不可复现
- 生成时间（UTC）：2026-12-27T04:27:26+00:00
- 运行模式：selftest
- 数据来源：064_input(SYNTHETIC_SELFTEST)
- 合成自检材料：是
- 材料声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE

> 本报告由程序依据输入记录逐条复核生成。四要素齐备性、登记解析、交叉引用与 SHA-256 哈希链均为可复算结果；程序不修改原始记录，不代研究者声明结论。

## 1. 四要素定义（成文，字段名可配置）

逐条结果记录必须同时具备下列四要素，缺一项即标记不可复现。标准名固定，实际字段名由 field_map 指定并在此列明：

| 标准名 | 含义 | 本数据集字段名 | 判定规则 |
|---|---|---|---|
| input_ref | 输入标识 | input_id | 字段值非空，且能在输入登记里解析到（交叉引用一致性）。 |
| output_ref | 输出或结果 | result_ref | 字段值非空（输出或结果引用明确可定位）。 |
| run_param | 运行参数或种子 | run_seed | 字段值非空（参数或种子显式给出）。 |
| env_ref | 环境引用 | env_id | 字段值非空，且能在环境登记里解析到（悬空即标缺失）。 |


## 2. 完整性总览（守恒：总数 = 可复现 + 不可复现）

| 指标 | 值 |
|---|---|
| 总记录数 | 19 |
| 逐条校验覆盖数 | 19 |
| 可复现数 | 8 |
| 不可复现数 | 11 |
| 完整率 | 42.1053% |
| 守恒成立 | 是 |
| 哈希链复核适用 | 是 |


## 3. 缺失项分布（按四要素）

| 标准名 | 含义 | 齐备性失败次数 |
|---|---|---|
| input_ref | 输入标识 | 4 |
| output_ref | 输出或结果 | 3 |
| run_param | 运行参数或种子 | 4 |
| env_ref | 环境引用 | 4 |


问题类型分布：

| 问题类型 | 含义 | 出现次数 |
|---|---|---|
| dangling_env_ref | 环境引用悬空（不在环境登记） | 1 |
| dangling_input_ref | 输入 ID 交叉引用悬空（不在输入登记） | 1 |
| hash_chain_broken | SHA-256 哈希链断链或重算不一致 | 2 |
| missing_env_ref | 缺环境引用 | 3 |
| missing_input_ref | 缺输入标识 | 3 |
| missing_output_ref | 缺输出或结果 | 3 |
| missing_run_param | 缺运行参数或种子 | 4 |


## 4. 哈希链完整性复核

| 项 | 值 |
|---|---|
| 规范名称 | CHAIN-SHA256-V1 |
| 是否适用 | 是 |
| 哈希字段 | record_hash |
| 前驱字段 | prev_hash |
| genesis | GENESIS |
| 公式 | H_i = SHA256( canonical_json(content_i) + '\|' + prev_hash_i ) |
| 链自洽条数 | 17 |
| 断链条数 | 2 |
| 不适用条数 | 0 |


规范说明：content_i 为第 i 条记录去掉 hash_field 与 prev_field 后的全部键值对；prev_hash_i 为记录自带的前驱哈希字符串；链连续要求 i>0 时 prev_hash_i 等于上一条的重算哈希 H_{i-1}，i=0 时等于 genesis；声明的 record_hash 必须等于 H_i。

复核结论：记录集携带 prev_hash 字段，逐条重算 SHA-256 并校验链连续性；链自洽 17 条，断链 2 条，断链记录一律标记为不可复现。

## 5. 逐条状态明细（100% 逐条校验，不以比例替代）

| 记录 ID | 状态 | 缺失要素 | 问题清单 | 链状态 |
|---|---|---|---|---|
| R-001 | reproducible | 无 | 无 | ok |
| R-002 | reproducible | 无 | 无 | ok |
| R-003 | reproducible | 无 | 无 | ok |
| R-004 | reproducible | 无 | 无 | ok |
| R-005 | reproducible | 无 | 无 | ok |
| R-006 | reproducible | 无 | 无 | ok |
| R-007 | reproducible | 无 | 无 | ok |
| R-008 | reproducible | 无 | 无 | ok |
| R-101 | irreproducible | input_ref | missing_input_ref | ok |
| R-102 | irreproducible | output_ref | missing_output_ref | ok |
| R-103 | irreproducible | run_param | missing_run_param | ok |
| R-104 | irreproducible | env_ref | missing_env_ref | ok |
| R-105 | irreproducible | input_ref\|run_param | missing_input_ref\|missing_run_param | ok |
| R-106 | irreproducible | output_ref\|run_param\|env_ref | missing_output_ref\|missing_run_param\|missing_env_ref | ok |
| R-107 | irreproducible | input_ref\|output_ref\|run_param\|env_ref | missing_input_ref\|missing_output_ref\|missing_run_param\|missing_env_ref | ok |
| R-201 | irreproducible | env_ref | dangling_env_ref | ok |
| R-202 | irreproducible | input_ref | dangling_input_ref | ok |
| R-301 | irreproducible | 无 | hash_chain_broken | broken |
| R-302 | irreproducible | 无 | hash_chain_broken | broken |


## 6. 修复建议清单（按缺失项聚合，不改原始记录）

| 问题项 | 影响记录数 | 影响记录 ID | 修复建议 |
|---|---|---|---|
| 环境引用悬空（不在环境登记） | 1 | R-201 | 核对环境登记，修正引用到已登记的环境 ID，或把该运行环境补登到环境登记。 |
| 输入 ID 交叉引用悬空（不在输入登记） | 1 | R-202 | 核对输入登记，修正引用到已登记的输入 ID，或把缺失的输入补登到输入登记。 |
| SHA-256 哈希链断链或重算不一致 | 2 | R-301\|R-302 | 依据 CHAIN-SHA256-V1 规范重算记录哈希与前驱链接，恢复链连续；不要直接改写原始结果内容。 |
| 缺环境引用 | 3 | R-104\|R-106\|R-107 | 补录运行环境或镜像引用，并与环境登记条目对齐。 |
| 缺输入标识 | 3 | R-101\|R-105\|R-107 | 补录该结果对应的输入标识或输入快照 ID，并确保其能在输入登记里查到。 |
| 缺输出或结果 | 3 | R-102\|R-106\|R-107 | 补录该次运行产生的输出值或结果引用，使结果可被定位。 |
| 缺运行参数或种子 | 4 | R-103\|R-105\|R-106\|R-107 | 补录运行参数、随机种子或配置摘要，使他人可用相同设置重跑。 |


## 7. 验收断言逐条结果（基于产物真实复算）

| 断言 | 通过 | 依据 |
|---|---|---|
| main_report_is_structured_json | 是 | 主产物含四要素定义/字段映射/链规范/总览/逐条明细/修复建议 |
| four_elements_defined_in_writing | 是 | 四要素标准名、含义、实际字段名、判定规则均成文 |
| field_map_covers_all_four_elements | 是 | field_map 覆盖 ['env_ref', 'input_ref', 'output_ref', 'run_param'] |
| every_record_checked_once | 是 | 总记录 19 条，逐条明细 19 条，覆盖数 19 |
| every_record_has_four_element_flags | 是 | 全部记录逐条记录四要素存在/解析/齐备标志 |
| missing_any_marks_irreproducible_strict | 是 | 逐条复算：缺任一要素或链断即为 irreproducible，不因其他要素放行 |
| conservation_total_equals_repro_plus_irrepro | 是 | 报告 19=8+11；逐条重数 8+11 |
| completeness_rate_recomputable | 是 | 完整率 0.421053 复算自 8/19 |
| missing_distribution_matches_records | 是 | 缺失项分布复算一致：{'input_ref': 4, 'output_ref': 3, 'run_param': 4, 'env_ref': 4} |
| hash_chain_applicability_and_recompute | 是 | 链适用=True（复算=True），断链 2 条且均有重算/前驱依据，链自洽条声明哈希等于重算哈希 |
| chain_broken_records_flagged_irreproducible | 是 | 2 条断链记录均标 irreproducible 并列入明细 |
| dangling_references_flagged | 是 | 2 条悬空引用均标缺失且不可复现 |
| repair_suggestions_aggregated_without_mutation | 是 | 修复建议覆盖 17 个问题实例，按类型聚合并声明不改原始记录 |
| report_sha256_recomputable | 是 | 读回主产物字典重算 SHA-256 与校验和文件一致 |
| multiformat_records_consistent | 是 | CSV 19 行 / JSONL 19 行 与 JSON 逐条明细 ID 序列一致 |
| markdown_report_complete | 是 | Markdown 报告含四要素定义、守恒说明与全部逐条记录 ID |
| module_self_test_all_passed | 是 | 内嵌自测 138/138 通过 |
| report_declares_criterion_and_origin | 是 | 报告回写验收标准并声明数据来源 064_input(SYNTHETIC_SELFTEST) |


## 8. 报告可复核校验和

主产物字典经 canonical_json 规范化后求 SHA-256，校验和写入 064_report_checksum.json；读者可用 recompute_report_sha256 重算比对。

口径声明：本步仅对结果记录做四要素齐备性、登记解析、交叉引用与 SHA-256 哈希链的如实复核与登记；不修改任何原始记录，不补齐缺失项，不代研究者声明结果已复核通过。完整率与逐条状态均由输入记录真实计算得出。
