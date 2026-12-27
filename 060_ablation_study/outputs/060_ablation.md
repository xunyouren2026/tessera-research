# 060 消融研究 · 结果矩阵与复核记录

- 生成时间（UTC）：2026-12-27T05:44:01+00:00
- 主指标口径：`accuracy_over_successful`（correct / success (per configuration)）
- 评估集：EVAL-SET-051-FROZEN-v1 · 15 条
- 评估集 SHA-256：`e977f29cf7507915f7624724b6426e0ffeee3d6c1f0236d37416fa4a7e7d5328`
- 数据来源声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE

> 本文件由程序渲染。所有指标由逐条运行结果复算得到；程序不代写研究结论，负贡献与意外提升均显式列出。

## 1. 模块清单预声明与冻结指纹

| 字段 | 值 |
|---|---|
| 声明 ID | DECL-060-ABLA-01 |
| 声明时间(UTC) | 2026-11-14T09:00:00+00:00 |
| 冻结 | True |
| 模块数 | 4 |
| 模块 ID 列表 | M01_relevance_gate, M02_context_fusion, M03_lexical_bias, M04_confidence_shaping |
| 列表 SHA-256 指纹 | 239b88c03737248be1f6dd54406debe8429a81aa93cecbf2b955b94e7047b534 |

- 全部运行时间戳严格晚于声明时间：**True**（运行 5 个）

## 2. 组合守恒

| 字段 | 值 |
|---|---|
| 模块数 | 4 |
| 期望运行数(模块数+1) | 5 |
| 实际运行数 | 5 |
| 守恒通过 | True |
| 配置 ID 集合指纹 | ab036f91b88828cd27f1bc7e062c47baf74eb678b2490b77c257fd809a5431f3 |


## 3. 其余条件与主实验一致

| 配置 | 比对字段数 | 不一致字段 | 通过 |
|---|---|---|---|
| CFG_FULL | 5 | (none) | True |
| CFG_RM_01 | 5 | (none) | True |
| CFG_RM_02 | 5 | (none) | True |
| CFG_RM_03 | 5 | (none) | True |
| CFG_RM_04 | 5 | (none) | True |


## 4. 消融结果表（配置 / 移除模块 / 逐条数 / 主指标 / 贡献度 / 与 full 差值）

| 配置 ID | 移除模块 | 逐条记录数 | 主指标 | 贡献度 | 相对比例 | 符号 | 标注 | 与 full 差值 |
|---|---|---|---|---|---|---|---|---|
| CFG_FULL | (none_full) | 15 | 0.833333 | 0 | 0 | zero | reference_full | 0 |
| CFG_RM_01 | M01_relevance_gate | 15 | 0.833333 | 0 | 0 | zero | zero_contribution,non_positive_contribution | 0 |
| CFG_RM_02 | M02_context_fusion | 15 | 0.666667 | 0.166666 | 0.199999 | positive | positive_contribution | -0.166666 |
| CFG_RM_03 | M03_lexical_bias | 15 | 0.916667 | -0.083334 | -0.100001 | negative | unexpected_gain,negative_contribution,non_positive_contribution | 0.083334 |
| CFG_RM_04 | M04_confidence_shaping | 15 | 0.833333 | 0 | 0 | zero | zero_contribution,non_positive_contribution | 0 |


## 5. 负贡献 / 意外提升（显式标注，不隐藏）

| 模块 | full 主指标 | 消融主指标 | 贡献度 | 标注 |
|---|---|---|---|---|
| M01_relevance_gate | 0.833333 | 0.833333 | 0 | zero_contribution,non_positive_contribution |
| M03_lexical_bias | 0.833333 | 0.916667 | -0.083334 | unexpected_gain,negative_contribution,non_positive_contribution |
| M04_confidence_shaping | 0.833333 | 0.833333 | 0 | zero_contribution,non_positive_contribution |


## 6. 完整性与可复核重算

| 字段 | 值 |
|---|---|
| 确定性重跑字节一致 | True |
| 重跑次数 | 2 |
| 逐条结果 SHA-256 | c29c029602aba2f24bff5916b98a7761173f8d1a1f9215152a09499c8becb74f |
| 哈希链长度 | 75 |
| 哈希链复核通过 | True |
| 全量逐条守恒通过 | True |


## 7. 验收标准

> 原始验收标准：每个关键模块一次消融；其余条件与主实验一致；模块清单预先声明

## 8. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 贡献度含符号与相对比例；消融后指标高于 full 的配置标注为意外提升，与负贡献、零贡献一样显式列出。
