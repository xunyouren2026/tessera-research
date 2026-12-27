# 030 power_analysis · 统计功效分析与最小样本量报告

> 本报告由程序依据输入材料与内联数值内核真实计算生成；不代写研究结论、不伪造数据。

## 1. 步骤规格与数据来源

| 字段 | 值 |
|---|---|
| 步骤 | 030/100 · power_analysis |
| 阶段 | 阶段三：研究设计与预实验（026-038） |
| 职责 | 估算样本量/统计功效 |
| 输入 | 027 指标 + 预期效应量 |
| 输出 | 样本量计算报告 |
| 产物 | outputs/030_power.md |
| 验收标准 | 报告 alpha/power/效应量来源；标注近似方法；结论=所需最小样本量 |
| 数据来源标记 | RESEARCHER_INPUT |
| 输入声明 | 非合成材料（synthetic=false），但不是新采集的实验数据：本输入由研究者（research_agent 代执行）为本课题第 030 步 power_analysis 录入，alpha/power/效应量/检验设计全部为 planning assumption（规划假设），不是实测数据、不是预实验结果、也不是从已验收上游反推的统计估计。血缘承接本课题真实上游：026（主指标 V04=搭接剪切粘接强度 kPa，9 变量 V01-V09）、027（预注册冻结 M01 主指标 tau_homo/tau_rac 及 M02/M03/M04，freeze_clean）、028（手性×取向×儿茶酚 5 条件单因子阶梯矩阵 C01-C05，total_sample_size=120，seed=20261118，C01(rac)→C02(homo) 单因子差 chirality 即 M01 主对比，各条件 24 例等分配）、029（自建实验数据源 DS01，9 变量↔9 字段一一对应）。分配比 1.0 取自 028 的等权重设计；每条件 24 例为 028 已验收设计参数。诚信披露一：026/027/028/029 的 SKILL.md 标注上游为『007 假设』，但 007 产物实际主题为『检索增强/RAG 事实性错误率』，与本课题无关；本步一律引用本课题 021-029 真实结论编号，不冒充 007。诚信披露二：027 产物自述其变量表交叉核验为 LOCAL_REGISTRY_FALLBACK（upstream_available=false），未能与 026 变量表真实交叉核验；本步如实披露该血缘瑕疵，不代为美化。诚信披露三：本步 requires_human=true，任何确认/审批均为『研究者自审（research_agent 代执行，非导师本人）』，不构成真实导师确认或伦理委员会审批。结果解读：结论为由二分法反解的最小样本量；若所需每组样本量大于 028 的 24 例/条件，则说明以 d=0.5 规划时现有设计对该效应的功效不足，如实记录，不修改已验收的 028 输入或产物。 |
| 是否需人工确认 | 是（样本量与研究设计决策由研究者确认） |

## 2. 输入参数（alpha / power / 效应量来源 / 检验设计）

| 参数 | 值 |
|---|---|
| 显著性水平 alpha | 0.05 |
| 目标统计功效 power | 0.8 |
| 单/双侧 sides | 2 |
| 分配比 n2/n1 | 1 |
| 检验类型 | two_sample_t |
| 功效计算方法 | exact_series |
| 连续性校正 | 关 |


### 2.1 效应量及其可追溯来源

| 字段 | 值 |
|---|---|
| 效应量数值 | 0.5 |
| 效应量类型 | d |
| 来源类别 | domain_convention |
| 来源引用（可追溯） | PLAN030-COHEN-D-MEDIUM |
| 来源说明 | 规划假设（planning assumption，非实测数据）：采用 Cohen 中等效应约定 Cohen's d=0.5，用于 028 的 C01(rac) 与 C02(homo) 两独立条件在 026 主指标 V04 搭接剪切粘接强度(kPa) 上的双样本比较，对应 027 预注册冻结主指标 M01=tau_homo/tau_rac 的手性主效应方向。本课题尚无预实验或实测样本，故不采用 literature/pilot 来源，也不从 027 的示例代入值反推效应量；敏感性矩阵以 0.75/1.0/1.25 缩放覆盖 d=0.375~0.625 的不确定性。 |
| 是否由输入数据计算 | 否 |


效应量来源类别说明：`literature` 来自文献 ID、`pilot` 来自预实验编号、`domain_convention` 来自领域约定出处；三者均要求非空可机读引用，程序不代填效应量。

## 3. 使用的近似方法与误差来源（逐条列出）

- **[log-gamma]** Lanczos 逼近：Lanczos log-gamma（g=7, 9 项系数），相对误差约 1e-15；误差来源：9 项截断 + 反射公式；量级：相对误差 ~1e-15
- **[incomplete-gamma]** 级数 / Lentz 连分数两支：不完全 gamma P(a,x) 级数展开，收敛判据 |term|<EPS*|sum|；不完全 gamma Q(a,x) Lentz 连分数，收敛判据 |delta-1|<EPS；误差来源：级数 / 连分数截断判据 EPS；量级：EPS=3e-14
- **[erf/erfc]** 误差函数归约到不完全 gamma：erf(x)=P(1/2,x^2)，把误差函数归约到不完全 gamma；误差来源：继承 P/Q 的截断误差；量级：与不完全 gamma 同阶
- **[incomplete-beta]** Lentz 连分数 + 对称变换：不完全 beta I_x(a,b) Lentz 连分数 + 对称变换；误差来源：连分数截断 + log-gamma 前置因子；量级：EPS=3e-15
- **[normal-cdf]** erfc 构造的正态 CDF/SF：标准正态 CDF=0.5*erfc(-z/sqrt2)，继承 erfc 的求积误差；误差来源：erfc 的求积误差；量级：尾部无相消
- **[normal-ppf]** Acklam + Halley：Acklam 有理逼近作为初值（绝对误差约 1e-9）；Halley 迭代用自实现的 CDF/PDF 细化到机器精度；误差来源：初值有理逼近 + 有限次迭代；量级：Halley 4 次
- **[student-t]** 中心 t 由不完全 beta 精确表达：中心 t CDF 由 I_{df/(df+t^2)}(df/2,1/2) 精确表达；对中心 t CDF 二分求根（求根容差 1e-13）；误差来源：I_x 连分数 + 分位数求根容差；量级：求根容差 1e-13
- **[noncentral-t]** 正态近似路径（对比用）：非中心 t 近似为 N(ncp,1)：忽略分母卡方波动，小样本偏低估；误差来源：忽略分母卡方波动；量级：小自由度偏差明显
- **[noncentral-F]** 泊松—不完全 beta 精确级数：非中心 F=Poisson(ncp^2/2) 混合中心 F 的精确级数；误差来源：级数权重截断；量级：TOL=1e-14
- **[noncentral-t-integral]** 自适应 Simpson 精确积分：非中心 t 功效的一维自适应 Simpson 求积（离散化+截断误差）；卡方变量积分上限按 Q(df/2, u/2)<1e-13 截断；误差来源：离散化 + 尾部截断；量级：EPS=1e-11, 尾<1e-13
- **[bisection]** 最小样本量反解：最小样本量由功效函数二分反解，步长=1 组，整数取整；误差来源：整数取整 + 功效函数求值误差；量级：步长 1 组，上界 5000000

## 4. 三条功效计算路径的对比

对同一组 (ncp, df, 临界值) 分别用正态近似、精确级数、自适应 Simpson 积分计算功效，量化近似误差：

| 量 | 值 |
|---|---|
| 非中心参数 ncp | 2.82843 |
| 自由度 df | 126 |
| 正态临界值 zcrit | 1.95996 |
| t 临界值 tcrit | 1.97897 |
| 正态近似功效 | 0.80743 |
| 精确级数功效 | 0.80146 |
| 精确积分功效 | 0.80146 |
| \|正态近似 - 精确级数\| | 0.005971 |
| \|精确积分 - 精确级数\| | 0 |


## 5. 最小样本量的二分反解轨迹

| 项 | 值 |
|---|---|
| 目标功效 | 0.8 |
| 上界扩张步数 | 5 |
| 二分迭代次数 | 5 |
| 收敛（power(n*)>=目标且 power(n*-1)<目标） | 是 |
| 功效单调性校验 | 通过 |
| 二分下界 lo | 63 |
| 二分终值 hi（=最小样本量） | 64 |


<details><summary>上界扩张明细</summary>

| n | power |
|---|---|
| 4 | 0.0922824 |
| 8 | 0.154048 |
| 16 | 0.277745 |
| 32 | 0.503638 |
| 64 | 0.80146 |

</details>

<details><summary>二分迭代明细（前 40 条）</summary>

| iteration | lo | hi | mid | power |
|---|---|---|---|---|
| 0 | 32 | 64 | 48 | 0.678838 |
| 1 | 48 | 64 | 56 | 0.746217 |
| 2 | 56 | 64 | 60 | 0.775266 |
| 3 | 60 | 64 | 62 | 0.788708 |
| 4 | 62 | 64 | 63 | 0.795168 |

</details>

## 6. 功效曲线采样（n 与 power）

| n_per_group | power | target_power | meets_target |
|---|---|---|---|
| 25 | 0.4101 | 0.8 | 否 |
| 33 | 0.516199 | 0.8 | 否 |
| 41 | 0.608988 | 0.8 | 否 |
| 49 | 0.687969 | 0.8 | 否 |
| 57 | 0.753757 | 0.8 | 否 |
| 65 | 0.807584 | 0.8 | 是 |
| 74 | 0.855735 | 0.8 | 是 |
| 82 | 0.889252 | 0.8 | 是 |
| 90 | 0.915587 | 0.8 | 是 |
| 98 | 0.936078 | 0.8 | 是 |
| 106 | 0.951883 | 0.8 | 是 |
| 115 | 0.965273 | 0.8 | 是 |


## 7. 敏感性矩阵（最小样本量 n）

行 = 多组 alpha，列 = 效应量缩放系数；每格均为独立二分反解结果。

| alpha \ effect_scale | x0.75 | x1 | x1.25 |
|---|---|---|---|
| 0.01 | 168 | 96 | 62 |
| 0.05 | 113 | 64 | 42 |
| 0.1 | 89 | 51 | 33 |


| alpha | effect_scale | effect_value | n_per_group | achieved_power |
|---|---|---|---|---|
| 0.01 | 0.75 | 0.375 | 168 | 0.80067 |
| 0.01 | 1 | 0.5 | 96 | 0.804547 |
| 0.01 | 1.25 | 0.625 | 62 | 0.804162 |
| 0.05 | 0.75 | 0.375 | 113 | 0.801413 |
| 0.05 | 1 | 0.5 | 64 | 0.80146 |
| 0.05 | 1.25 | 0.625 | 42 | 0.807974 |
| 0.1 | 0.75 | 0.375 | 89 | 0.801541 |
| 0.1 | 1 | 0.5 | 51 | 0.805915 |
| 0.1 | 1.25 | 0.625 | 33 | 0.807024 |


## 8. 反解结果明细

| 字段 | 值 |
|---|---|
| 最小样本量（每组/配对数/总观测数） | 64 |
| 总观测数 | 128 |
| 该点功效 | 0.80146 |
| 目标功效 | 0.8 |
| n-1 功效 | 0.795168 |
| 临界值 | 1.97897 |
| 自由度 | 126 |
| 非中心参数 | 2.82843 |
| 分配比 | 1 |
| 效应量 | 0.5 |


## 9. 结论

**结论（所需最小样本量）**：在 alpha=0.05、目标功效=0.8、sides=2、检验类型=two_sample_t、效应量=0.500000（domain_convention:PLAN030-COHEN-D-MEDIUM (规划假设（planning assumption，非实测数据）：采用 Cohen 中等效应约定 Cohen's d=0.5，用于 028 的 C01(rac) 与 C02(homo) 两独立条件在 026 主指标 V04 搭接剪切粘接强度(kPa) 上的双样本比较，对应 027 预注册冻结主指标 M01=tau_homo/tau_rac 的手性主效应方向。本课题尚无预实验或实测样本，故不采用 literature/pilot 来源，也不从 027 的示例代入值反推效应量；敏感性矩阵以 0.75/1.0/1.25 缩放覆盖 d=0.375~0.625 的不确定性。)）与方法=exact_series 下，由二分法对功效函数真实反解得到每组最小样本量 **n = 64**（总观测数 128）；该点功效 0.801460 >= 目标 0.800000，而 n-1 时功效 0.795168 < 目标，故为满足条件的最小整数。

## 10. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| report_has_min_sample_conclusion | 是 | 报告结论句含最小样本量 n=64 | 030_power.md |
| report_declares_alpha_power_effect_source | 是 | 报告回写 alpha、目标功效与效应量来源类别/引用 | 030_power.md |
| min_n_power_meets_target_from_function | 是 | 复算 power(n*)=0.80145956 >= 目标 0.8 | 030_power.json |
| min_n_is_minimal | 是 | power(n*-1)=0.79516834 < 目标 0.8 | 030_power.json |
| power_monotonicity_verified | 是 | 单调性抽样 15 点，二分收敛=True | 030_verification.json |
| approximation_notes_listed | 是 | 近似方法标注 11 条，均在报告逐条列出 | 030_power.md |
| power_methods_compared | 是 | 精确积分-级数差=1.72e-13 | 030_verification.json |
| sensitivity_matrix_shape | 是 | 敏感性 9 格 = 3x3，CSV 9 行 | 030_sensitivity.csv |
| structured_json_roundtrip | 是 | PowerDataset JSON 往返一致且结论 n 与反解结果一致 | 030_power.json |
| effect_source_traceable | 是 | 效应量来源 domain_convention:PLAN030-COHEN-D-MEDIUM (规划假设（planning assumption，非实测数据）：采用 Cohen 中等效应约定 Cohen's d=0.5，用于 028 的 C01(rac) 与 C02(homo) 两独立条件在 026 主指标 V04 搭接剪切粘接强度(kPa) 上的双样本比较，对应 027 预注册冻结主指标 M01=tau_homo/tau_rac 的手性主效应方向。本课题尚无预实验或实测样本，故不采用 literature/pilot 来源，也不从 027 的示例代入值反推效应量；敏感性矩阵以 0.75/1.0/1.25 缩放覆盖 d=0.375~0.625 的不确定性。) | 030_power.json |
| power_curve_csv_row_count | 是 | 功效曲线采样 12 点，CSV 12 行 | 030_power_curve.csv |
| module_self_test_all_passed | 是 | 内嵌自测 107/107 通过 | 030_self_test.json |
| report_states_acceptance_criterion | 是 | 报告回写 steps_data.py 的原始验收标准 | 030_power.md |
| no_nonfinite_numbers | 是 | 校验 28 个计算数值均有限 | 030_power.json |
| conclusion_equals_bisection_upper | 是 | 二分终值 hi=64 与结论 n 一致 | 030_verification.json |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 030_power.md |


## 11. 口径说明与复现

- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，本报告中的样本量与功效**不是**科研结论，仅验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/030_input.json` 由研究者录入；缺输入时步骤被阻塞，程序不生成任何替代数值。
- 正态近似、非中心 t 近似、连续性校正、求积与连分数截断等所有近似方法与误差来源已在第 3 节逐条标注。
- 结论数值（所需最小样本量）由第 5 节的二分法对功效函数真实反解得到，未在代码或报告中写死。
- 复现：`python -m research_agent run 030 --selftest`；`python 030_power_analysis/s030_power_analysis.py --self-test`。

