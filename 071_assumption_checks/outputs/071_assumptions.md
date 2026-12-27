# 步骤 071 assumption_checks · 统计前提检查报告

> 本报告由程序对输入数据做真实数值检验生成；结论字符串仅描述前提是否满足，不构成研究结论。

- 显著性水平 alpha = 0.05
- 目标功效 target_power = 0.8
- 数据来源 data_origin = SYNTHETIC_SELFTEST
- 合成自检声明 notice = SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 上游 070 产物可用 = True
- 验收标准（来自 steps_data.py）：每条检验的前提有检查结论；不满足时换方法并说明

## 1. 前提矩阵（每条检验 × 五类前提逐条给出结论）

| 检验 ID | 方法 | 前提 | 检查方法 | 统计量 | p | 判据 | 结论 |
|---|---|---|---|---|---|---|---|
| T070_01 | independent_t | 正态性 | jarque_bera(+ks_asymptotic_approx) | 2.839 | 0.2418 | Jarque-Bera p >= alpha(0.05) | satisfied |
| T070_01 | independent_t | 方差齐性 | levene_median_brown_forsythe | 38.2 | 2.391e-05 | Levene W 的 F(df1=1,df2=14) 上尾 p >= alpha(0.05) | violated |
| T070_01 | independent_t | 独立性 | wald_wolfowitz_runs(+lag1_autocorr) | 2.588 | 0.009661 | 游程正态近似双侧 p >= alpha(0.05) | violated |
| T070_01 | independent_t | 样本量/自由度 | power_based_required_n(normal_approx) | 8 | - | 每组最少样本量 per_group_min >= required_per_group(63) | violated |
| T070_01 | independent_t | 测量层级 | ordinal_level_comparison | 0 | - | actual_level(interval) >= required_level(interval) | satisfied |
| T070_02 | paired_t | 正态性 | jarque_bera(+ks_asymptotic_approx) | 9.565 | 0.008375 | Jarque-Bera p >= alpha(0.05) | violated |
| T070_02 | paired_t | 方差齐性 | levene_median_brown_forsythe | 0.8674 | 0.3675 | Levene W 的 F(df1=1,df2=14) 上尾 p >= alpha(0.05) | satisfied |
| T070_02 | paired_t | 独立性 | wald_wolfowitz_runs(+lag1_autocorr) | -0.6179 | 0.5366 | 游程正态近似双侧 p >= alpha(0.05) | satisfied |
| T070_02 | paired_t | 样本量/自由度 | power_based_required_n(normal_approx) | 8 | - | 每组最少样本量 per_group_min >= required_per_group(63) | violated |
| T070_02 | paired_t | 测量层级 | ordinal_level_comparison | 0 | - | actual_level(interval) >= required_level(interval) | satisfied |


## 2. 各检验整体结论

| 检验 ID | 原方法 | 070 采用方法 | 整体前提结论 |
|---|---|---|---|
| T070_01 | independent_t | welch_t | violated |
| T070_02 | paired_t | wilcoxon_signed_rank | violated |


## 3. 替代方法表（前提 violated 时的建议与闭环）

| 检验 ID | 触发前提 | 原方法 | 替代方法 | 理由 | 闭环 | 已在结果改用 | 结果方法 |
|---|---|---|---|---|---|---|---|
| T070_01 | variance_homogeneity | independent_t | welch_t | 方差齐性被违反时合并方差 t 检验的 I 类错误率失控，Welch 用分离方差与 Satterthwaite 自由度校正 | 是 | 是 | welch_t |
| T070_01 | independence | independent_t | mixed_model_or_cluster_robust | 独立性被违反时改用混合效应模型或聚类稳健标准误 | 是 | 否 | independent_t |
| T070_01 | sample_size | independent_t | exact_test_or_collect_more | 样本量不足以达到目标功效时改用精确检验或补充样本，并如实报告功效不足 | 是 | 否 | independent_t |
| T070_02 | normality | paired_t | wilcoxon_signed_rank | 配对差非正态时配对 t 的分布假设不成立，改用 Wilcoxon 符号秩检验 | 是 | 是 | wilcoxon_signed_rank |
| T070_02 | sample_size | paired_t | exact_test_or_collect_more | 样本量不足以达到目标功效时改用精确检验或补充样本，并如实报告功效不足 | 是 | 否 | paired_t |


替代闭环统计：共 5 条，其中已在 070 结果改用替代方法 2 条，仅给出建议待确认 3 条。

## 4. 替代映射表（输入提供，可复算）

| 规则 | 适用方法 | 触发前提 | 替代方法 | 理由 |
|---|---|---|---|---|
| S1 | independent_t | variance_homogeneity | welch_t | 方差齐性被违反时合并方差 t 检验的 I 类错误率失控，Welch 用分离方差与 Satterthwaite 自由度校正 |
| S2 | independent_t | normality | mann_whitney_u | 正态性被违反且样本量不足以依赖中心极限定理时改用基于秩的 Mann-Whitney U |
| S3 | paired_t | normality | wilcoxon_signed_rank | 配对差非正态时配对 t 的分布假设不成立，改用 Wilcoxon 符号秩检验 |
| S4 | * | normality | rank_based_test | 通用兜底：正态性不满足时改用基于秩的方法或置换检验 |
| S5 | * | variance_homogeneity | welch_t_or_robust | 通用兜底：方差不齐改用 Welch 类或稳健标准误方法 |
| S6 | * | sample_size | exact_test_or_collect_more | 样本量不足以达到目标功效时改用精确检验或补充样本，并如实报告功效不足 |
| S7 | * | independence | mixed_model_or_cluster_robust | 独立性被违反时改用混合效应模型或聚类稳健标准误 |
| S8 | * | measurement_level | ordinal_or_categorical_test | 测量层级不足时改用适配该层级的秩检验或分类数据检验 |

- 映射表 SHA-256：`9d5b9d9dd260375c42ff8aaaca4b73feef97995aebd3806875b4eafd700ff79e`

## 5. 各组描述统计与诊断

| 组 | n | 均值 | 标准差 | 偏度 | 峰度 | JB | JB p | KS D | KS p(近似) | IQR 离群数 | MAD 离群数 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| control | 8 | 2.004 | 0.03114 | -0.2518 | 2.4 | 0.2044 | 0.9028 | 0.09782 | 1 | 0 | 0 |
| paired_a | 8 | 5.05 | 0.1604 | 2.217e-15 | 2.185 | 0.2213 | 0.8952 | 0.1276 | 0.9987 | 0 | 0 |
| paired_b | 8 | 5.675 | 1.71 | 2.251 | 6.102 | 9.964 | 0.006859 | 0.4844 | 0.03036 | 1 | 1 |
| treatment | 8 | 2.812 | 1.811 | 0.131 | 1.596 | 0.6795 | 0.712 | 0.1731 | 0.9519 | 0 | 0 |


## 6. 样本量与自由度校验

| 字段 | 值 |
|---|---|
| 总样本量 | 16 |
| 每组最少 | 8 |
| 效应量 | 0.5 |
| 所需每组 | 63 |
| 目标功效 | 0.8 |
| 充分 | 否 |
| 残差自由度 | 14 |
| 自由度为正 | 是 |
| 口径 | 两样本均数比较样本量为正态近似估计 |


## 7. 方差齐性 / 独立性汇总

| 检验 | W | p(F 上尾) | df1 | df2 | 中心 |
|---|---|---|---|---|---|
| Levene(Brown-Forsythe) | 0.8674 | 0.3675 | 1 | 14 | median |
| Levene(均值中心对照) | 4.185 | 0.06005 | 1 | 14 | mean |


| 检验 | 统计量 | p | 说明 |
|---|---|---|---|
| 游程检验 z | 1.817 | 0.06928 | R=10, 期望=7.000, 方差=2.727 |


## 8. 多重比较校正（Holm）

| 原始 p | 秩 | 校正 p | alpha | 显著 |
|---|---|---|---|---|
| 0.008 | 2 | 0.032 | 0.05 | 是 |
| 0.021 | 3 | 0.063 | 0.05 | 否 |
| 0.043 | 4 | 0.086 | 0.05 | 否 |
| 0.134 | 5 | 0.134 | 0.05 | 否 |
| 0.002 | 1 | 0.01 | 0.05 | 是 |


## 9. 近似方法标注与适用边界

近似方法：Kolmogorov 渐近分布级数 Q(lambda)=2*sum((-1)^(j-1)*exp(-2*j^2*lambda^2))，并对 D 用 Stephens 有限样本修正 lambda=(sqrt(n)+0.12+0.11/sqrt(n))*D。适用边界：均值与标准差由同一样本估计，故该 p 值属于 Lilliefors 情形的保守近似而非精确分布；n>=30 时渐近近似较可靠，n<30 仅作参考，应优先采用 Jarque-Bera 或置换/精确检验。本步骤明确标注其为近似。

- Jarque-Bera 的 p 值为卡方 df=2 的渐近分布；小样本下应结合精确/置换检验复核。
- 游程检验 p 值为正态近似（含中位数分割符号）。
- 样本量估算为正态近似，仅作 planning 口径参考。

## 10. 验收口径与数据血缘

- 每条检验的五类前提均逐条给出检查结论；任一 violated 前提均在替代方法表中给出建议、理由与是否改用的闭环记录。
- 数据血缘：{"required_input": "071_input", "mode": "selftest", "data_origins": [{"name": "071_input", "path": "selftest_inputs/071_input.json", "rows": 1, "sha256": "ede76d1d60af79f40a3c5357b860cadaffa84fd96fe7028df16a10cf61740250", "origin": "SYNTHETIC_SELFTEST"}, {"name": "upstream_070", "path": "070_hypothesis_testing/outputs/070_tests.json", "rows": 1, "sha256": "6f884ef8adb48b137cec345ab93efe7763fe3dd11d6ef417ec23021eaed2dbed", "origin": "UPSTREAM_STEP_070"}], "upstream_070_available": true, "upstream_070_hypothesis_ids": ["H1", "H2", "H3", "H4", "H5"], "upstream_070_n_tests": 5, "linked_070_ids": ["H3", "H1"], "n_linked_to_070": 2, "upstream_070_note": "上游 070 产物可读，登记 5 个检验 ID 并纳入血缘"}
- 结论取值集合：['satisfied', 'violated', 'insufficient_evidence']
