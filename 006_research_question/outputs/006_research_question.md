# 006 唯一主问题陈述（PICO / 变量形式）

- 项目：科研智能体可验证流程（合成自检材料）
- 生成时间（UTC）：2026-12-27T04:56:22+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 合成自检材料：是
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 目标 gap：G01

> 本文件由程序渲染。问题文本、PICO 要素、变量、边界与版本历史均来自输入材料；程序只做解析、检查、计算与渲染，不代写研究问题。可证伪性与边界判定是文本/要素层面的可复算检查，不等于问题已实证检验。

## 1. 主问题（唯一）

**在 2020 至 2025 年英文生物医学摘要的科研智能体长文本生成任务中，相较于无检索基线，检索增强是否会改变事实性错误率？**

> 原始验收标准：问题含人群/对象、干预或现象、结局三要素；可证伪；边界明确不含无限外推

## 2. PICO / 变量要素

| 要素 | 角色 | 内容 | 原文起止 | 已定位 |
|---|---|---|---|---|
| 人群/对象 | population | 2020 至 2025 年英文生物医学摘要的科研智能体长文本生成任务 | 2-36 | 是 |
| 干预或现象 | intervention | 检索增强 | 47-51 | 是 |
| 对照/比较条件 | comparator | 无检索基线 | 41-46 | 是 |
| 结局 | outcome | 事实性错误率 | 56-62 | 是 |


| 变量 | 角色 | 水平 | 单位 | 度量 |
|---|---|---|---|---|
| 检索条件 | independent | 检索增强 / 无检索基线 |  |  |
| 事实性错误率 | dependent |  | 百分比 | 错误论断数 / 论断总数 |


## 3. 可证伪性评估

| 条件 | 满足 | 命中信号 |
|---|---|---|
| 可测量结局 | 是 | 率, 错误率 |
| 可比较条件 | 是 | 相较于, 是否, 改变 |
| 疑问/检验结构 | 是 | — |
| 三要素齐备 | 是 | — |
| 无无限外推 | 是 | — |

- 综合可证伪：是；评分 1.0000；阻断项 （无）

## 4. 边界与无限外推检测

- 边界限定词命中（8）：在, 中, 年, 至, 任务, 英文, 场景, year_literal
- 无限外推词命中（0）：（无）
- 边界明确：是；无外推：是；评分 1.0000

| 范围维度 | 声明 |
|---|---|
| domain_scope | 英文生物医学摘要 |
| exclusion | 不推广到非英文文献、全文正文与多智能体协作场景 |
| task_scope | 科研智能体长文本生成任务 |
| time_scope | 2020 至 2025 年 |


## 5. 与上游 gap 的对应

| 字段 | 值 |
|---|---|
| 目标 gap_id | G01 |
| 目录中存在 | 是 |
| gap 类型 | unexplored |
| gap 陈述 | 针对科研智能体长文本生成的跨领域幻觉分布，尚缺统一评测基准 |
| 词元重合度 | 0.1897 |
| 对齐 | 是 |
| 依据来源 | upstream_005 |
| 目录条目数 | 5 |


## 6. 问题版本链

| 版本 | 父版本 | 位置 | 内容哈希(前12) | 词元变更 | 说明 |
|---|---|---|---|---|---|
| v1 | — | 1 | b7c89cf56ea8 | （首个） | 初始宽泛问题 |
| v2 | v1 | 2 | 419face4775c | +事, +变, +实, +性, +成, +摘, +改, +文, +是, +率, +生, +英, +要, +误, +错, -信, -升, -可, -度, -提, -能 | 加入对象、比较条件与可测量结局 |
| v_current | v2 | 3 | 83aa37b746bc | +2020, +2025, +于, +任, +会, +务, +医, +基, +学, +年, +文, +无, +本, +检, +物, +生, +相, +索, +线, +至, +较, +长 | 收窄为可证伪、有边界的唯一主问题 |


## 7. Schema 校验问题

无校验问题。

## 8. 验收标准程序化断言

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


## 9. 口径说明

- 三要素 = 人群/对象 + 干预或现象 + 结局；对照为可比较条件的支撑。
- 可证伪 = 可测量结局 + 可比较条件 + 疑问/检验结构 + 三要素 + 无外推。
- 边界由限定词与声明范围共同刻画；绝对化外推词命中即判不合格。
- 版本哈希为规范化文本的 SHA-256；词元变更由 Counter 差集复算。
- 自检（selftest）产物不是科研结论；真实模式缺输入会被阻塞。
