# 003 摘要筛查记录（三档相关性标记）

- 项目：手性比例与上下左右方向对胶黏剂粘接强度的影响
- 生成时间（UTC）：2026-12-27T05:51:53+00:00
- 参考日期：2026-11-15
- 数据来源：RESEARCHER_INPUT
- 数据声明：非合成材料：40 篇题名与摘要由 OpenAlex works API 的 title_and_abstract.search 检索返回（2024-11-15 至 2026-11-15 窗口），经 G1 快照门按 DOI 落库；摘要由 abstract_inverted_index 还原，未改写。reviewer_a/reviewer_b 记录研究智能体两轮独立判读（严/宽），分歧由 003 可复算规则引擎仲裁，并非两名人类评审；003 人工闸门未代签。
- 筛查协议：题名+摘要双读；A 轮从严（题名须含粘附词且摘要手性+粘附双命中），B 轮从宽（摘要双命中即可）；三档 relevant/possibly/irrelevant；一致即终裁，分歧由关键词加权规则引擎仲裁，含判重与 PRISMA 计数。
- 主题关键词：chiral, chirality, enantioselective, enantiomer, homochiral, heterochiral, racemic, cholesteric, helical, handedness, adhesion, adhesive, peel, lap shear, shear strength, work of adhesion, bonding strength, tack
- 计分权重：标题词×3，摘要词×1；阈值 相关≥6，可能相关≥2
- 双人标记员：reviewer_a, reviewer_b

> 本文件由程序渲染；摘要、主题词、双人标记均来自输入材料。关键词命中是透明启发式，不等于全文语义判断；DOI 规范化不等于文献已核实。

## 1. 三档计数与比例

| 档位 | 中文 | 计数 | 比例 |
|---|---|---|---|
| relevant | 相关 | 5 | 0.1250 |
| possibly | 可能相关 | 29 | 0.7250 |
| irrelevant | 不相关 | 6 | 0.1500 |


- 纳入（相关+可能相关）：34 篇，下限 10 篇
- 一致率：0.9250；Cohen's kappa：0.8338 （po=0.9250, pe=0.5487）
- 分歧 3 条，经规则引擎仲裁 3 条；机器与终裁对齐率 0.5000

## 2. PRISMA 前置计数

| 阶段 | 计数 |
|---|---|
| identified（识别） | 41 |
| duplicates_removed（判重移除） | 1 |
| screened（扫读） | 40 |
| excluded（不相关排除） | 6 |
| included（纳入） | 34 |


- 恒等式一 identified = screened + removed：成立
- 恒等式二 screened = excluded + included：成立

## 3. 判重簇

| 保留 id | 成员 id | 依据 | 相似度 |
|---|---|---|---|
| S18 | S18, S19 | title_fuzzy | 1.0000 |


## 4. 规则引擎理由样例（前 3 条）

- **S01**（R1 -> relevant）：规则 R1：标题命中 2 词（chirality, adhesion），摘要命中 6 词（chiral, enantioselective, homochiral, heterochiral, racemic, adhesive）；加权分 12（标题词×3、摘要词×1），命中词数 8；阈值 相关≥6 / 可能相关≥2，故判为相关。
- **S02**（R1 -> relevant）：规则 R1：标题命中 1 词（chirality），摘要命中 6 词（chiral, homochiral, heterochiral, helical, handedness, adhesion）；加权分 9（标题词×3、摘要词×1），命中词数 7；阈值 相关≥6 / 可能相关≥2，故判为相关。
- **S03**（R1 -> relevant）：规则 R1：标题命中 1 词（chiral），摘要命中 4 词（chirality, racemic, handedness, adhesion）；加权分 7（标题词×3、摘要词×1），命中词数 5；阈值 相关≥6 / 可能相关≥2，故判为相关。

## 5. 分歧与仲裁清单

| 记录 | 标记员 A | 标记员 B | 机器判定 | 终裁 | 规则 |
|---|---|---|---|---|---|
| S06 | possibly | relevant | possibly | possibly | R2 |
| S14 | relevant | possibly | possibly | possibly | R2 |
| S21 | possibly | relevant | relevant | relevant | R1 |


## 6. 验收标准与程序化断言

> 原始验收标准：每篇有三档标记之一；相关+可能相关合计 >= 10 篇

| 断言 | 通过 | 依据 |
|---|---|---|
| screened_count_within_30_50 | 是 | 实际扫读并写入 CSV 的记录 40 篇，要求 [30,50] |
| every_row_has_valid_tier | 是 | 40/40 行终裁值属于三档 |
| included_count_at_least_min | 是 | 相关+可能相关合计 34（要求 >= 10） |
| included_recomputable_from_csv | 是 | 从 CSV 复算纳入 34，统计结果 34 |
| csv_row_count_matches_decisions | 是 | CSV 行数 40 应等于判定数 40 |
| every_decision_has_explainable_reason | 是 | 40/40 条判定含可解释理由与规则号 |
| doi_normalization_clean | 是 | 规范化后不合规 DOI 0 条 |
| duplicates_resolved_consistently | 是 | 判重移除 1 条、簇 1 个；identified=41, screened=40 |
| prisma_identities_hold | 是 | identified=41, screened=40, removed=1, excluded=6, included=34 |
| kappa_recomputable_from_csv | 是 | 从 CSV 双人标记复算 kappa=0.833795，产物记录 0.833795 |
| disagreements_all_listed | 是 | CSV 分歧 3 条，清单 3 条；分歧全部经仲裁 True |
| tally_and_ratios_recomputable | 是 | 计数 {'relevant': 5, 'possibly': 29, 'irrelevant': 6}；比例和 1.000000 |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容逐字段一致 |
| no_blocking_schema_errors | 是 | schema 错误 0 条 |
| markdown_declares_origin_and_criterion | 是 | Markdown 报告声明数据来源并回写原始验收标准 |
| module_self_test_all_passed | 是 | 内嵌自测 94/94 通过 |


## 7. 口径说明

- 一致时终裁取双人共同标记；分歧时终裁取可复算规则引擎结果并标记 adjudicated。
- 自检（selftest）模式产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式缺输入时步骤被阻塞，程序不生成任何替代内容。
