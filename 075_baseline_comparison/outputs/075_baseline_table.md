# 步骤 075 · baseline_comparison · 基线对比表

> 本文由程序依据本次真实计算渲染，不手写研究定位；所有判定与数值均来自输入记录与判定内核。

## 1. 规格与验收标准

| 字段 | 值 |
|---|---|
| 职责 | 与已有工作对比，定位本研究位置 |
| 输入 | 070 + 022 矛盾 + 外部文献 |
| 输出 | 对比表 |
| 主产物 | 075_baseline_table.md |
| 验收标准 | 同条件对比声明；缺基线时明说无法比较 |
| 数据来源 | SYNTHETIC_SELFTEST |


## 2. 判定口径

口径与判定（本段文字与阈值同写入主产物，供人工复核）：

1) 比较维度固定为数据集、指标定义、评估口径、样本范围四项，顺序固定；指标名称另行核对，名称不同即视为指标定义不可比。

2) 两侧条件先做书写规范化（NFKC、大小写、空白、分隔符），再按输入显式提供的别名表归一；程序不内置任何数据集或指标的语义等价关系。编辑距离只作为疑似书写接近的提示，不放宽可比条件。

3) 只有四个维度全部可比，才计算本研究值减基线值的差值、相对差、按指标极性换算的方向差与差值符号三分类；任一维度不满足均不计算。

4) 缺基线记录、基线缺指标值、缺任一维度条件或维度不一致，一律输出「无法比较」，并逐条列出缺哪个条件或哪个条件不一致；不输出方向性或优劣性措辞。

5) 显著性使用两侧离散度与样本数构造差值标准误 sqrt(s1^2/n1+s2^2/n2)，双侧正态尾概率与 alpha 比较；任一侧离散度或样本数不足时如实标注不可检验，不臆造概率值。

6) 逐条判定串成 SHA-256 哈希链，另用原始记录独立第二遍重算并比对状态、差值与概率；全部一致才算可复核。



| 阈值项 | 取值 |
|---|---|
| alpha | 0.05 |
| direction_epsilon | 1e-09 |
| min_sample_count_for_test | 2 |


## 3. 本研究结果

| 字段 | 值 |
|---|---|
| 工作编号 | STUDY-R1 |
| 角色 | study |
| 指标名称 | exact_match |
| 指标值 | 0.812 |
| 指标极性 | positive_polarity |
| 数据集 | Synthetic-Bench-V2 |
| 指标定义 | exact_match/strict/tokenized |
| 评估口径 | closed_book/zero_shot/seed_fixed |
| 样本范围 | test_split/adults |
| 样本数 | 120 |
| 离散度 | 0.043 |
| 来源标识 | internal:synthetic-run-r1 |
| 附加条件 | {"hardware": "synthetic-cpu", "language": "en"} |


## 4. 同条件对比声明

同条件对比声明：以下条目四维度均一致，仅对这些条目报告差值。

| 基线编号 | 差值 | 相对差 | 方向差 | 差值符号 | 双侧尾概率 | 可检验 |
|---|---|---|---|---|---|---|
| BASE-SAME-01 | 0.072 | 0.0972973 | 0.072 | positive | 5.89263e-32 | 是 |
| BASE-ALIAS-01 | 0.057 | 0.0754967 | 0.057 | positive | 3.08362e-19 | 是 |


## 5. 无法比较条目及原因

| 基线编号 | 判定状态 | 缺条件 | 不一致条件 | 说明 |
|---|---|---|---|---|
| BASE-DIFF-DATA | incomparable_condition_mismatch | — | 数据集 | 无法比较：比较条件不一致 数据集；不计算差值与方向 |
| BASE-MISSING-PROTO | incomparable_missing_condition | 评估口径 | — | 无法比较：缺比较条件 评估口径；不计算差值与方向 |
| BASE-NO-METRIC | incomparable_missing_baseline | baseline_metric_value | — | 无法比较：缺基线记录或基线无可比指标值（缺 baseline_metric_value）；不计算差值与方向 |


## 6. 条件可比性矩阵

| 基线编号 | 数据集 | 指标定义 | 评估口径 | 样本范围 | 整体可比 |
|---|---|---|---|---|---|
| BASE-SAME-01 | 是 | 是 | 是 | 是 | 是 |
| BASE-ALIAS-01 | 是 | 是 | 是 | 是 | 是 |
| BASE-DIFF-DATA | 否 | 是 | 是 | 是 | 否 |
| BASE-MISSING-PROTO | 是 | 是 | 否 | 是 | 否 |
| BASE-NO-METRIC | 否 | 否 | 否 | 否 | 否 |


## 7. 逐条判定明细

| 基线编号 | 判定状态 | 维度通过数 | 差值 | 差值符号 | 说明 |
|---|---|---|---|---|---|
| BASE-SAME-01 | comparable_same_conditions | 4/4 | 0.072 | positive | 同条件可比（数据集、指标定义、评估口径、样本范围均一致）：差值 0.072，方向 positive，显著性已按两侧离散度与样本数计算 |
| BASE-ALIAS-01 | comparable_same_conditions | 4/4 | 0.057 | positive | 同条件可比（数据集、指标定义、评估口径、样本范围均一致）：差值 0.057，方向 positive，显著性已按两侧离散度与样本数计算 |
| BASE-DIFF-DATA | incomparable_condition_mismatch | 3/4 | — | not_computed | 无法比较：比较条件不一致 数据集；不计算差值与方向 |
| BASE-MISSING-PROTO | incomparable_missing_condition | 3/4 | — | not_computed | 无法比较：缺比较条件 评估口径；不计算差值与方向 |
| BASE-NO-METRIC | incomparable_missing_baseline | 0/0 | — | not_computed | 无法比较：缺基线记录或基线无可比指标值（缺 baseline_metric_value）；不计算差值与方向 |


| 汇总项 | 数量 |
|---|---|
| 基线记录数 | 5 |
| 判定条目数 | 5 |
| 同条件可比 | 2 |
| 无法比较 | 3 |
| 缺基线 | 1 |
| 缺条件 | 1 |
| 条件不一致 | 1 |
| 显著性可检验 | 2 |


## 8. 独立重算与哈希链

| 字段 | 值 |
|---|---|
| 链头 | 7f6ed1757c28ccb64d5a3e251f24870ad0ee3cabc2a658b94b721de424868c41 |
| 链尾 | 457cf81db7993b87ebfaa05eaab4d56d4cbe1a997b79b93975568c7dbf2c07b3 |
| 链长 | 5 |
| 链校验 | 一致 |
| 独立重算条数 | 5 |
| 独立重算 | 一致 |
| 重算不一致项 | 无 |


## 9. 可选上游交叉引用

| 步骤号 | 产物可用 | 纳入血缘 | 原因 | SHA-256(前16位) |
|---|---|---|---|---|
| 70 | 是 | 是 | upstream_artifact_present | 6f884ef8adb48b13… |
| 22 | 是 | 是 | upstream_artifact_present | 6f1c83bfca7d4a16… |


上游缺失不作失败；未来步骤不可作为上游，如实记录不可用

## 10. 数据血缘与声明

| 输入 | 来源 | 路径 | SHA-256(前16位) |
|---|---|---|---|
| 075_input | SYNTHETIC_SELFTEST | selftest_inputs/075_input.json | 248135584327de85… |
| upstream_070 | UPSTREAM_STEP_070 | 070_hypothesis_testing/outputs/070_tests.json | 6f884ef8adb48b13… |
| upstream_022 | UPSTREAM_STEP_022 | 022_contradiction_identification/outputs/022_contradictions.json | 6f1c83bfca7d4a16… |


- 本报告只做结构化判定与真实计算，不替研究者写研究定位，不把格式层面的合法性说成内容已核实。
- 差值符号仅表示数值相减的结果，不代表任何优劣性判断。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据，仅用于验证代码路径真实可执行。
