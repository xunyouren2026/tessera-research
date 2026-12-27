# 068 结果复核记录：遗漏条件清单化与局限性预留位

- 项目：合成条件矩阵复核演练（无真实科研含义）
- 生成时间（UTC）：2026-12-27T04:27:26+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 上游 067 产物可用：是
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 复核人：导师（合成）；复核日期：2026-11-15
- 冻结条件全集 SHA-256：`e23565465665be155aecce03a497282a632fa0d10e438ab7fcbd3a0a554a298f`

> 本文件由程序渲染：条件全集、结果与复核意见均来自输入材料；程序只做结构化、差集、逐 ID 核对与验收，不代写研究结论，也不替导师判断结果可信度。「待补/未测」预留位不是实测结果。

> 原始验收标准：遗漏条件清单化；未测条件在局限性中预留位置

## 1. 条件矩阵（预先声明全集 · 已冻结）

冻结指纹覆盖每个条件的规范化 ID/维度/取值/来源；「已测/未测」判定始终基于同一份指纹，改一处即指纹变化。

| 条件 ID | 维度 | 取值 | 来源 | 状态 | 冻结键 |
|---|---|---|---|---|---|
| C01 | 温度 | 25C | 实验方案§3.2(合成) | 已测 | C01\|温度\|25c\|实验方案§3.2(合成) |
| C02 | 温度 | 30C | 实验方案§3.2(合成) | 已测 | C02\|温度\|30c\|实验方案§3.2(合成) |
| C03 | 温度 | 40C | 实验方案§3.2(合成) | 未测 | C03\|温度\|40c\|实验方案§3.2(合成) |
| C04 | 温度 | 45C | 实验方案§3.2(合成) | 已测 | C04\|温度\|45c\|实验方案§3.2(合成) |
| C05 | 样本量 | 小 | 预注册矩阵v1(合成) | 已测 | C05\|样本量\|小\|预注册矩阵v1(合成) |
| C06 | 样本量 | 中 | 预注册矩阵v1(合成) | 未测 | C06\|样本量\|中\|预注册矩阵v1(合成) |
| C07 | 样本量 | 大 | 预注册矩阵v1(合成) | 已测 | C07\|样本量\|大\|预注册矩阵v1(合成) |
| C08 | 数据切分 | 随机 | 实验方案§4.1(合成) | 已测 | C08\|数据切分\|随机\|实验方案§4.1(合成) |
| C09 | 数据切分 | 时间 | 实验方案§4.1(合成) | 未测 | C09\|数据切分\|时间\|实验方案§4.1(合成) |
| C10 | 数据切分 | 分层 | 实验方案§4.1(合成) | 已测 | C10\|数据切分\|分层\|实验方案§4.1(合成) |
| C11 | 评估轮次 | 单轮 | 评审清单(合成) | 已测 | C11\|评估轮次\|单轮\|评审清单(合成) |
| C12 | 评估轮次 | 多轮 | 评审清单(合成) | 未测 | C12\|评估轮次\|多轮\|评审清单(合成) |

## 2. 遗漏差集与条件组合守恒

差集按集合运算真实计算：`missing = universe - tested`；守恒要求 `全集 = 已测 ∪ 未测` 且二者互斥。

| 量 | 值 |
|---|---|
| 全集条件数 | 12 |
| 已测条件数（交集） | 8 |
| 未测条件数（差集） | 4 |
| 覆盖度 | 0.666667 |
| 遗漏率 | 0.333333 |
| 二者互斥 | True |
| 并集等于全集 | True |
| 计数守恒 | True |
| 无越界 ID | True |
| 守恒总判定 | True |
| 已测孤儿数 | 0 |
| 结果孤儿数 | 0 |

差集（未测 ID，逐条列出）：`C03, C06, C09, C12`

## 3. 遗漏条件清单（逐条，禁止遗漏不报）

优先级按影响面确定性规则：分数 = span_weight × (维度条件数 × 该维度未测数) + 维度条件数；同分按条件 ID 升序。

| 优先级 | 条件 ID | 维度 | 取值 | 来源 | 遗漏原因 | 影响推断 | 分数 |
|---|---|---|---|---|---|---|---|
| 1 | C03 | 温度 | 40C | 实验方案§3.2(合成) | 条件 C03 在声明全集中登记，但未匹配到任何结果记录；本轮未纳入已测集合（差集事实，非原因推定） | 维度「温度」共 4 个声明条件，本轮未测 1 个；条件 C03 （取值 40C）结果待补，对跨条件可比性的影响需补测后评估（推断，非实测结果） | 404 |
| 2 | C06 | 样本量 | 中 | 预注册矩阵v1(合成) | 条件 C06 在声明全集中登记，但未匹配到任何结果记录；本轮未纳入已测集合（差集事实，非原因推定） | 维度「样本量」共 3 个声明条件，本轮未测 1 个；条件 C06 （取值 中）结果待补，对跨条件可比性的影响需补测后评估（推断，非实测结果） | 303 |
| 3 | C09 | 数据切分 | 时间 | 实验方案§4.1(合成) | 条件 C09 在声明全集中登记，但未匹配到任何结果记录；本轮未纳入已测集合（差集事实，非原因推定） | 维度「数据切分」共 3 个声明条件，本轮未测 1 个；条件 C09 （取值 时间）结果待补，对跨条件可比性的影响需补测后评估（推断，非实测结果） | 303 |
| 4 | C12 | 评估轮次 | 多轮 | 评审清单(合成) | 条件 C12 在声明全集中登记，但未匹配到任何结果记录；本轮未纳入已测集合（差集事实，非原因推定） | 维度「评估轮次」共 2 个声明条件，本轮未测 1 个；条件 C12 （取值 多轮）结果待补，对跨条件可比性的影响需补测后评估（推断，非实测结果） | 202 |

## 4. 已测条件与结果记录逐 ID 覆盖校验

| 条件 ID | 维度 | 取值 | 声明已测 | 结果记录数 | 结果引用 | 引用完整 | 覆盖校验 |
|---|---|---|---|---|---|---|---|
| C01 | 温度 | 25C | 是 | 1 | RES-001 | 是 | 通过 |
| C02 | 温度 | 30C | 是 | 1 | RES-002 | 是 | 通过 |
| C03 | 温度 | 40C | 否 | 0 |  | 否 | 通过 |
| C04 | 温度 | 45C | 是 | 1 | RES-003 | 是 | 通过 |
| C05 | 样本量 | 小 | 是 | 1 | RES-004 | 是 | 通过 |
| C06 | 样本量 | 中 | 否 | 0 |  | 否 | 通过 |
| C07 | 样本量 | 大 | 是 | 1 | RES-005 | 是 | 通过 |
| C08 | 数据切分 | 随机 | 是 | 1 | RES-006 | 是 | 通过 |
| C09 | 数据切分 | 时间 | 否 | 0 |  | 否 | 通过 |
| C10 | 数据切分 | 分层 | 是 | 1 | RES-007 | 是 | 通过 |
| C11 | 评估轮次 | 单轮 | 是 | 1 | RES-008 | 是 | 通过 |
| C12 | 评估轮次 | 多轮 | 否 | 0 |  | 否 | 通过 |

## 5. 局限性草稿 · 按条件 ID 逐一核对（缺失即判不合格并列出）

草稿核对判定：不合格；核对 4 条，合规 2 条，缺失/不合格 ID：`C09, C12`。

| 条件 ID | 有预留位 | 标记合规 | 无编造结果 | 命中标记 | 判定 | 原文 |
|---|---|---|---|---|---|---|
| C03 | 是 | 是 | 是 | 待补, 未测 | qualified | - [C03] 温度 / 40C ：待补测（未测）。该条件本轮未纳入，结果待补，暂不作推断。 |
| C06 | 是 | 是 | 是 | 待补, 未测 | qualified | - [C06] 样本量 / 中 ：待补测（未测）。该条件本轮未纳入，结果待补，暂不作推断。 |
| C09 | 否 | 否 | 是 |  | absent |  |
| C12 | 否 | 否 | 是 |  | absent |  |


草稿原文（来自输入，程序不改写）：

```text
## 局限性（草稿，供导师审阅）

本节为合成草稿，仅登记了部分预留位，其余需修订补齐。

- [C03] 温度 / 40C ：待补测（未测）。该条件本轮未纳入，结果待补，暂不作推断。
- [C06] 样本量 / 中 ：待补测（未测）。该条件本轮未纳入，结果待补，暂不作推断。

其余条件待后续补录。
```

## 6. 局限性修订版 · 覆盖全部未测条件的预留位

以下为审阅意见落地后的修订版；每条预留位标注「待补/未测」，不含任何实测结果，供补测后由研究者填写。

## 局限性（修订版：按条件 ID 逐一预留位）

- [C03] 维度=温度 / 取值=40C / 来源=实验方案§3.2(合成) ：待补测（未测）。该条件本轮未纳入已测集合，结果待补，暂不作推断，预留位供补测后填写。
- [C06] 维度=样本量 / 取值=中 / 来源=预注册矩阵v1(合成) ：待补测（未测）。该条件本轮未纳入已测集合，结果待补，暂不作推断，预留位供补测后填写。
- [C09] 维度=数据切分 / 取值=时间 / 来源=实验方案§4.1(合成) ：待补测（未测）。该条件本轮未纳入已测集合，结果待补，暂不作推断，预留位供补测后填写。
- [C12] 维度=评估轮次 / 取值=多轮 / 来源=评审清单(合成) ：待补测（未测）。该条件本轮未纳入已测集合，结果待补，暂不作推断，预留位供补测后填写。

修订版逐一复核判定：合格；核对 4 条，合规 4 条，缺失 ID：`无`。

| 条件 ID | 有预留位 | 标记合规 | 无编造结果 | 判定 |
|---|---|---|---|---|
| C03 | 是 | 是 | 是 | qualified |
| C06 | 是 | 是 | 是 | qualified |
| C09 | 是 | 是 | 是 | qualified |
| C12 | 是 | 是 | 是 | qualified |

## 7. 审阅意见与修订说明

- 草稿核对不合格 ID（需补预留位）：`C09, C12`
- 修订版补出的预留位条数：4
- 程序不判断结果可信与否；以上不合格判定仅针对「局限性章节是否为每个未测条件预留位」这一可程序化核对项。

## 8. 复核意见逐条记录

| 序号 | 意见 ID | 目标条件 | 意见人 | 意见 | 结论 | 有效性 |
|---|---|---|---|---|---|---|
| 1 | RV-01 | C01 | 导师（合成） | 结果记录与结果引用一致(合成) | reviewed | 通过 |
| 2 | RV-02 | C03 | 导师（合成） | 该条件未测，需在局限性预留位(合成) | reserve_needed | 通过 |
| 3 | RV-03 | C06 | 导师（合成） | 该条件未测，需在局限性预留位(合成) | reserve_needed | 通过 |
| 4 | RV-04 | C09 | 导师（合成） | 草稿未预留该条件，判需修订(合成) | reserve_needed | 通过 |
| 5 | RV-05 | C12 | 导师（合成） | 草稿未预留该条件，判需修订(合成) | reserve_needed | 通过 |
| 6 | RV-06 | C07 | 导师（合成） | 结果记录与结果引用一致(合成) | reviewed | 通过 |

## 9. 复核状态机（pending→reviewed→reserved，终态拒动作）

| 条件 ID | 终态 |
|---|---|
| C01 | reviewed |
| C02 | pending |
| C03 | reserved |
| C04 | pending |
| C05 | pending |
| C06 | reserved |
| C07 | reviewed |
| C08 | pending |
| C09 | reserved |
| C10 | pending |
| C11 | pending |
| C12 | reserved |

合法转移动作数：10；终态被拒动作数：4。

| 条件 ID | 动作 | 原状态 | 新状态 | 是否接受 | 原因 |
|---|---|---|---|---|---|
| C01 | review | pending | reviewed | 是 | ok |
| C03 | review | pending | reviewed | 是 | ok |
| C06 | review | pending | reviewed | 是 | ok |
| C07 | review | pending | reviewed | 是 | ok |
| C09 | review | pending | reviewed | 是 | ok |
| C12 | review | pending | reviewed | 是 | ok |
| C03 | reserve | reviewed | reserved | 是 | ok |
| C06 | reserve | reviewed | reserved | 是 | ok |
| C09 | reserve | reviewed | reserved | 是 | ok |
| C12 | reserve | reviewed | reserved | 是 | ok |
| C03 | reserve | reserved | reserved | 否 | terminal_state |
| C06 | reserve | reserved | reserved | 否 | terminal_state |
| C09 | reserve | reserved | reserved | 否 | terminal_state |
| C12 | reserve | reserved | reserved | 否 | terminal_state |

## 10. 验收标准程序化复核

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| universe_frozen_and_nonempty | 是 | 冻结全集 12 条，指纹 e23565465665be15… 稳定 | 068_condition_matrix.json |
| condition_ids_unique_in_universe | 是 | 条件 ID 唯一性 12/12 | 068_condition_matrix.json |
| difference_recomputable | 是 | 全集-已测=['C03', 'C06', 'C09', 'C12']，清单=['C03', 'C06', 'C09', 'C12'] | 068_omission_list.json |
| conservation_holds | 是 | 守恒：8+4=12 | 068_review_metrics.json |
| no_orphan_condition_ids | 是 | 已测孤儿 0，结果孤儿 0 | 068_verification.json |
| tested_result_coverage_by_id | 是 | 逐 ID 覆盖 12/12 | 068_result_coverage.csv |
| every_tested_has_result_ref | 是 | 每个已测条件均登记结果引用 | 068_result_coverage.csv |
| all_missing_ids_listed | 是 | 清单逐 ID 覆盖 ['C03', 'C06', 'C09', 'C12'] / 差集 ['C03', 'C06', 'C09', 'C12'] | 068_omission_list.json |
| missing_fields_complete | 是 | 每条遗漏含维度/取值/原因/影响推断 | 068_omission_list.json |
| impact_marked_as_inference | 是 | 影响推理明确标注为推断、非实测结果 | 068_omission_list.json |
| draft_reservation_audit_complete | 是 | 草稿逐 ID 核对 4 条，缺失 ['C09', 'C12'] | 068_verification.json |
| draft_gaps_listed_in_verification | 是 | 草稿缺失 ID 如实列入核验记录（缺失即判不合格并列出） | 068_verification.json |
| final_limitations_reserve_all | 是 | 修订版逐一核对 4 条，缺失 [] | 068_limitation_reservations.json |
| final_reservation_markers_compliant | 是 | 全部预留位命中待补/未测标记且无编造结果 | 068_limitation_reservations.csv |
| no_fabricated_result_in_final_text | 是 | 修订版 4 条预留位均不含编造结果词 | 068_limitation_reservations.json |
| final_reservation_table_matches | 是 | 合格预留位 4 应等于未测数 4 | 068_limitation_reservations.csv |
| state_machine_terminal_reject | 是 | 终态 4 个，被拒动作 4 个 | 068_verification.json |
| state_machine_unmeasured_reserved | 是 | 预留终态 ['C03', 'C06', 'C09', 'C12'] / 未测 ['C03', 'C06', 'C09', 'C12'] | 068_verification.json |
| priority_order_deterministic | 是 | 确定性优先级 ['C03', 'C06', 'C09', 'C12'] | 068_omission_list.json |
| coverage_metrics_recomputable | 是 | 覆盖度 0.666667 / 遗漏率 0.333333 可由计数复算 | 068_review_metrics.json |
| review_records_all_valid | 是 | 复核意见逐条登记 6 条，全部有效 | 068_review_records.jsonl |
| structured_json_roundtrip | 是 | 结构化数据集 JSON 往返一致 | 068_condition_matrix.json |
| omission_csv_row_count_matches | 是 | 遗漏 CSV 行数 4 应等于未测数 4 | 068_omission_list.csv |
| report_contains_all_missing_ids | 是 | Markdown 报告逐 ID 含全部未测条件的预留位 | 068_results_review.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 068_results_review.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 068_results_review.md |
| module_self_test_all_passed | 是 | 内嵌自测 118/118 通过 | 068_self_test.json |

## 11. 口径说明

- 「待补/未测」预留位只登记位置，不代表已补测，也不含结果数值。
- 影响推断由维度跨度确定性生成，明确标注为推断，非实测结果。
- 自检（selftest）使用明确标注 SYNTHETIC 的材料，其产物不是科研结论。
- 程序只把进度账本推进到「待验证」；「已完成」须导师人工确认。
