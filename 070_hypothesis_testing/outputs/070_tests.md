# 步骤 070 · 假设检验报告

> 本文件由运行时真实计算生成；所有数值来自输入数据与本文件内联的数值内核，不手写研究结论。

## 1. 运行元信息

| 字段 | 值 |
|---|---|
| 步骤 | 70 |
| 产物 | 070_tests.json |
| alpha | 0.05 |
| 置信水平 | 0.95 |
| bootstrap 重复 | 2000 |
| 输入来源 | SYNTHETIC_SELFTEST |
| 输入 SHA-256 | ea48be76b591651ffafa3fbdb985fd2adfbea5d050835bb0b4358e1b8054990e |
| 上游 069 可用 | True |

## 2. 检验族系与校正声明

| 字段 | 值 |
|---|---|
| 族系 ID | FAM-070-A |
| 主校正方法 | holm |
| FWER alpha | 0.05 |
| 并列报告 | benjamini_hochberg |
| 登记假设数 | 7 |
| 执行检验数 | 5 |
| 拦截数 | 2 |
| 声明 | 本检验族系预先登记；以 Holm 逐步校正控制 FWER 作为主口径，并列报告 Benjamini-Hochberg FDR 校正供参考；统计推断一律以校正后 p 值判定，不以未校正 p 值下结论。 |

## 3. 逐检验结果（p 值 / 效应量 / CI / 校正后 p / 结论）

| ID | 方法 | 统计量 | df | 原始 p | Holm p | BH p | 效应量类型 | 效应量 | 主 CI | 结论 | 数据引用 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | paired_t | 18.4397 | 11 | 1.27508e-09 | 6.37539e-09 | 6.37539e-09 | cohen_dz | 5.32309 | [1.666, 2.117] | 拒绝 H0 | paired_continuous |
| H2 | mcnemar_exact | 9 |  | 0.0351562 | 0.140625 | 0.0878906 | odds_ratio | 4 | [0.1952, 1] | 不拒绝 H0 | binary_paired |
| H3 | welch_t | -1.33916 | 18 | 0.197188 | 0.394375 | 0.246485 | hedges_g | -0.573527 | [-0.4624, 0.1024] | 不拒绝 H0 | independent_continuous |
| H4 | wilcoxon | 7 |  | 0.078125 | 0.234375 | 0.130208 | rank_biserial | 0.688889 | [-9.369, 23.37] | 不拒绝 H0 | wilcoxon_paired |
| H5 | sign_test | 3 |  | 1 | 1 | 1 | proportion_positive | 0.428571 | [0, 7] | 不拒绝 H0 | sign_paired |

## 4. 多重比较校正表（原始 p 与校正后 p 并列）

| ID | 原始 p | Holm p | BH p | 原始 p 会拒绝 | Holm 校正后拒绝 | 结论 | 结论依据 |
|---|---|---|---|---|---|---|---|
| H1 | 1.3e-09 | 6.4e-09 | 6.4e-09 | True | True | 拒绝 H0 | holm_adjusted_p |
| H2 | 0.0351562 | 0.140625 | 0.0878906 | True | False | 不拒绝 H0 | holm_adjusted_p |
| H3 | 0.197188 | 0.394375 | 0.246485 | False | False | 不拒绝 H0 | holm_adjusted_p |
| H4 | 0.078125 | 0.234375 | 0.130208 | False | False | 不拒绝 H0 | holm_adjusted_p |
| H5 | 1 | 1 | 1 | False | False | 不拒绝 H0 | holm_adjusted_p |

## 5. 方法-数据结构匹配与拦截记录

| ID | 数据引用 | 请求方法 | 匹配 | 拦截 | 应选方法 | 说明 |
|---|---|---|---|---|---|---|
| H1 | paired_continuous | paired_t | True | False | paired_t | 方法 'paired_t' 与数据结构（配对/连续/n=12/normality=normal）匹配 |
| H2 | binary_paired | mcnemar_exact | True | False | mcnemar_exact | 方法 'mcnemar_exact' 与数据结构（配对/二分类/n=80/normality=not_applicable）匹配 |
| H3 | independent_continuous | welch_t | True | False | welch_t | 方法 'welch_t' 与数据结构（独立/连续/n=10/normality=unknown）匹配 |
| H4 | wilcoxon_paired | wilcoxon | True | False | wilcoxon | 方法 'wilcoxon' 与数据结构（配对/连续/n=10/normality=nonnormal）匹配 |
| H5 | sign_paired | sign_test | True | False | wilcoxon | 方法 'sign_test' 与数据结构（配对/连续/n=8/normality=nonnormal）匹配 |
| H6 | binary_paired | paired_t | False | True | mcnemar_exact | 方法 'paired_t' 与数据结构（配对/二分类/n=80/normality=not_applicable）不匹配：该结构兼容 ['mcnemar_exact']；应选 mcnemar_exact |
| H7 | paired_continuous | welch_t | False | True | paired_t | 方法 'welch_t' 与数据结构（配对/连续/n=12/normality=normal）不匹配：该结构兼容 ['paired_t', 'wilcoxon', 'sign_test']；应选 paired_t |

## 6. 口径说明

- 每条检验记录均同时含 p 值、效应量（带 CI）、主 CI、bootstrap 百分位 CI 与统计量 CI。
- 结论一律以声明的主校正方法的校正后 p 值判定；字段 used_raw_p_for_conclusion 恒为 false。
- 检验方法与数据结构不匹配者被显式拦截，不产出错误检验结果，并在登记表中给出应选方法。
- 自检模式产物来自明确标注 SYNTHETIC 的合成材料，不代表科研结论。
