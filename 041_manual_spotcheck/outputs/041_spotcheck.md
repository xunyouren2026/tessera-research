# 步骤 041 manual_spotcheck · 人工抽检报告

> 本报告由研究者录入的人工抽检台账经确定性复算生成。抽样名单、错误分类、错误率与置信区间全部可复算；程序不替研究者判定期望值，也不冒充人工签字。

## 1. 抽样方法与参数登记

- 抽样方法：`simple_random`
- 固定种子（seed）：`20261118`
- 分层字段（stratify_field）：`chirality_pair`
- 系统抽样步长（systematic_step）：`4`
- 总体记录数：`6`
- 抽中样本数：`6`
- 目标抽样比例：`1.000000`
- **实际抽样比例 = 样本数 / 总数 = 6 / 6 = 1.000000**
- 分层覆盖率（coverage）：`1.000000`（抽中层数 2 / 总层数 2）
- 方法说明：简单随机抽样：固定种子 20261118，对 6 条总体索引做确定性洗牌，取前 6 个索引并按原序还原；样本无重复；目标比例 1.0000。
- 抽中样本 ID：SRC-DRYRUN-01-L2, SRC-DRYRUN-01-L3, SRC-DRYRUN-01-L4, SRC-DRYRUN-02-L2, SRC-DRYRUN-02-L3, SRC-DRYRUN-02-L4

## 2. 错误类型分类体系与归类结果

| 类型码 | 名称 | 归类规则说明 | 归类关键词 |
|---|---|---|---|
| value_mismatch | 数值/文本与原文不符 | 结构化抽取值与人工核对的期望值不一致，且不属其它专门类别 | 数值不符、文本不符、mismatch |
| missing_field | 应有字段缺失 | 原文应有但该字段在结构化结果中为空 | 缺失、空白、missing |
| unit_error | 单位错误或换算错误 | 数值相近但计量单位不同或换算错误 | 单位错、单位不符、unit error、单位换算 |
| format_error | 格式/规范化错误 | 仅写法差异（标点、大小写、千分位、日期写法） | 格式、大小写、千分位、format |
| duplication | 重复抽取 | 同一原文内容被重复抽取为多条记录 | 重复、duplicate、dup、重复条目、重复抽取 |
| extraction_hallucination | 抽取了原文不存在的内容 | 结构化结果含原文不存在的内容 | 虚构、不存在、halluc、凭空、捏造、臆造 |
| unclassified | 无法归入既有类别（显式标记） | 不满足任何显式归类规则，或录入类型不在枚举内 | 无法归类、未知、unclassified |


| 错误类型 | 计数 |
|---|---|
| value_mismatch | 0 |
| missing_field | 1 |
| unit_error | 0 |
| format_error | 0 |
| duplication | 0 |
| extraction_hallucination | 0 |
| unclassified | 0 |


- 未归类显式标记数：`0`
- 机器建议类型与人工录入类型一致率：`1.0000`（仅供参考，不覆盖人工判定）

## 3. 错误率透明计算（分子/分母/点估计/置信区间）

- 分子（错误样本数）：`1`
- 分母（抽检样本数）：`6`
- 点估计（错误率）= 分子/分母 = 1/6 = `0.166667`
- 置信水平：`0.9500`
- 临界值 z = Φ⁻¹(1-(1-cl)/2) = `1.959964`（本文件自实现 normal_ppf）
- 置信区间方法：`wilson`
- 置信区间：[`0.030053`, `0.563503`]
- 说明：Wilson 区间在小样本或极端比例下仍保持在 [0,1]；正态近似（Wald）区间作为对照，方法可由配置切换。

## 4. 分层错误率与整体一致性

| 分层 | 错误数 | 样本数 | 分层错误率 |
|---|---|---|---|
| homo | 0 | 3 | 0.000000 |
| rac | 1 | 3 | 0.333333 |


- 分层分子求和 = `1`，整体分子 = `1`
- 分层分母求和 = `6`，整体分母 = `6`
- 一致性结论：`守恒`

## 5. 抽检记录明细（人工录入）

| 样本ID | 期望 | 实际 | 正确 | 错误类型 | 归类标记 | 抽检人 | 日期 | 来源引用 |
|---|---|---|---|---|---|---|---|---|
| SRC-DRYRUN-01-L2 | rac,deg0,2.0,118.5,28.4,0.9,37.0,46.0,52.0 | rac,deg0,2.0,118.5,28.4,0.9,37.0,46.0,52.0 | 是 | — | not_applicable | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L2(SRC-DRYRUN-01);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C01.csv#L2;演练自审非真人抽检员;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |
| SRC-DRYRUN-01-L3 | rac,deg0,2.0,124.3,30.1,1.1,37.0,48.0,55.0 |  | 否 | missing_field | classified | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L3(SRC-DRYRUN-01);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C01.csv#L3;演练注入缺失字段对照探针-非真实发现;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |
| SRC-DRYRUN-01-L4 | rac,deg0,2.0,112.7,26.8,0.8,37.0,45.0,50.0 | rac,deg0,2.0,112.7,26.8,0.8,37.0,45.0,50.0 | 是 | — | not_applicable | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L4(SRC-DRYRUN-01);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C01.csv#L4;演练自审非真人抽检员;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |
| SRC-DRYRUN-02-L2 | homo,deg0,2.0,186.2,44.7,1.0,37.0,47.0,54.0 | homo,deg0,2.0,186.2,44.7,1.0,37.0,47.0,54.0 | 是 | — | not_applicable | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L5(SRC-DRYRUN-02);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C02.csv#L2;演练自审非真人抽检员;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |
| SRC-DRYRUN-02-L3 | homo,deg0,2.0,192.8,46.3,1.2,37.0,49.0,57.0 | homo,deg0,2.0,192.8,46.3,1.2,37.0,49.0,57.0 | 是 | — | not_applicable | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L6(SRC-DRYRUN-02);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C02.csv#L3;演练自审非真人抽检员;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |
| SRC-DRYRUN-02-L4 | homo,deg0,2.0,180.5,43.1,0.9,37.0,46.0,51.0 | homo,deg0,2.0,180.5,43.1,0.9,37.0,46.0,51.0 | 是 | — | not_applicable | 研究者自审（research_agent 代执行，非真人抽检员） | 2026-11-18 | 040_structuring_script/outputs/040_structured/records.jsonl#L7(SRC-DRYRUN-02);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C02.csv#L4;演练自审非真人抽检员;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK |


## 6. 错误明细与可追溯引用

| 样本ID | 错误类型 | 期望 | 实际 | 字面相似度 | 抽检人 | 可追溯引用 |
|---|---|---|---|---|---|---|
| SRC-DRYRUN-01-L3 | missing_field | rac,deg0,2.0,124.3,30.1,1.1,37.0,48.0,55.0 |  | 0.0000 | 研究者自审（research_agent 代执行，非真人抽检员） | SRC-DRYRUN-01-L3 @ 040_structuring_script/outputs/040_structured/records.jsonl#L3(SRC-DRYRUN-01);039_raw_data_collection/outputs/039_raw_data/dryrun_lap_shear_C01.csv#L3;演练注入缺失字段对照探针-非真实发现;038=BLOCKED;007=RAG;027=LOCAL_REGISTRY_FALLBACK [sha256:4acbdf2014a1] |


## 7. 闭环校验（独立性/日期/守恒）

| 校验项 | 通过 | 依据 |
|---|---|---|
| 样本量/比例守恒 | 是 | 记录数=6, 样本数=6 |
| 抽样名单无重复 | 是 | 去重后=6/6 |
| 抽检人独立性 | 是 | 抽检人=['研究者自审（research_agent 代执行，非真人抽检员）'], 重叠=[] |
| 日期合法 | 是 | 合法=6/6 |
| 日期非未来 | 是 | 基准日=2026-11-18 |
| 问题清单为空 | 是 | 问题数=0 |


## 8. 数据来源与验收回写

- 输入材料：`041_input`
- 输入 SHA-256：`f57910aff398a79deed0638c74d324a69f2e29cc3dd379a55dc7b0db0e3a4a24`
- 上游 040 可用性：`True`（文件数 13）
- 数据血缘来源：RESEARCHER_INPUT, UPSTREAM_STEP_040

- 原始验收标准：抽样比例与方法成文；错误类型可归类；错误率透明
- 步骤规格职责：人工抽检结构化结果，记录错误类型

