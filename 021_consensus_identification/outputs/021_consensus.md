# 步骤 021 · 领域共识识别（consensus_identification）

> 本产物由程序依据录入的候选主张与支撑证据结构化生成；支撑强度仅度量证据分布（一致/多数/少数），不替研究结论背书。

- 生成时间(UTC): 2026-12-27T05:01:01+00:00
- 数据来源: `RESEARCHER_INPUT`
- 合成材料声明: 非合成材料：候选共识主张与每条证据的 stance 由研究者依据 12 篇手性-粘附真实文献（doc_id=P01-P12，题名与摘要原文）逐条分析判断后录入；statement 与 stance 不是文献自带字段，属研究者的分析判断，不是文献原文结论。study_id 对应真实文献；note 摘录/转述自对应摘要原文；study_type 按论文实际研究性质归类（材料实验=unspecified，模拟=simulation，不虚报 RCT 等高等级设计）。程序仅依据录入证据分布做三态判定与可解释性计算，不代写或背书任何研究结论。
- 候选主张数: 5（规格要求识别 3-5 条）
- 共识态条数: 3
- 上游 020 聚类: present

## 1. 方法学口径与可配置阈值

| 参数 | 取值 | 含义 |
|---|---|---|
| min_support | 2 | 每条共识最少独立支撑文献数 |
| min_total_studies | 2 | 证据充分性：去重后总文献下限 |
| min_decisive | 1 | 证据充分性：决定性（非中性）证据下限 |
| consensus_threshold | 0.6 | 支持比例共识阈值 |
| agreement_threshold | 0.8 | 一致/多数分界 |
| majority_threshold | 0.5 | 多数/少数分界 |
| max_counterexample_ratio | 0.5 | 反例比例上限 |
| denominator | decisive | 比例分母口径（decisive/all） |
| similarity_threshold | 0.85 | 近似重复主张聚类阈值 |


判定顺序：先做证据充分性判定，不足者一律记为「证据不足」，绝不因支持比例高而判为共识；充分者再按支持比例、反例比例、支撑强度判定「共识 / 非共识」。

## 2. 三态汇总

| 状态 | 标签 | 条数 |
|---|---|---|
| consensus | 共识 | 3 |
| non_consensus | 非共识 | 0 |
| insufficient_evidence | 证据不足 | 2 |


## 3. 共识清单（每条含支撑文献数与反例记录）

### 3.1 同手性配对在界面粘附中显著强于异手性或外消旋配对（对映选择性粘附）

- 编号: `c01` ｜ 来源主题: enantioselective_adhesion / chiral_film_fabrication（020 簇 C01）
- 主张指纹: `ee294be86482520690b97997e8e1933f6e8ec18854e82bc2026356fbcb278805`
- 支撑强度: **一致** （agreement）
- 支撑文献数: 3 ｜ 反对(反例)数: 0 ｜ 中性数: 0 ｜ 去重后独立文献数: 3
- 支持比例: 1.000 ｜ 反例比例: 0.000 ｜ 加权支持比例: 1.000
- Shannon 熵: 0.0000 bit ｜ 归一化熵: 0.0000 ｜ 分歧度: 0.0000
- 反例显式记录（0 条）:
  - （无反对证据；反例计数为 0）
- 支撑证据明细:
  - `P01` [support/moderate/w=0.50] 摘要原文：Homochiral films demonstrate strong interfacial adhesion and can withstand a weight of up to 3 kg per 0.2 mg·cm−2, whereas heterochiral or racemic pairings show minimal adhesion.
  - `P02` [support/moderate/w=0.50] 摘要：溶剂极性驱动超分子手性层级（Ala/Glu 构型分别支配），螺旋纳米纤维显著影响细胞粘附与增殖，支持手性状态调控界面/生物粘附。
  - `P04` [support/moderate/w=0.50] 摘要：自排序同手性 L-Phe 衍生物（LPPF+LPFA）水凝胶比单组分体系具更优细胞粘附与增殖能力。

### 3.2 分子手性可向介观/超分子结构传递并调控细胞行为

- 编号: `c02` ｜ 来源主题: chirality_transfer / chirality_induced_morphology / pitch_regulated_cell_response（020 簇 C00-C01）
- 主张指纹: `c5d7673ccec448445140c171f90f4738ddf02270640bc781e867765df7e6da9d`
- 支撑强度: **多数** （majority）
- 支撑文献数: 3 ｜ 反对(反例)数: 1 ｜ 中性数: 0 ｜ 去重后独立文献数: 4
- 支持比例: 0.750 ｜ 反例比例: 0.250 ｜ 加权支持比例: 0.789
- Shannon 熵: 0.8113 bit ｜ 归一化熵: 0.8113 ｜ 分歧度: 0.8113
- 反例显式记录（1 条）:
  - `P08` [low/w=0.40] 摘要：this chirality dissipates upon dynamical arrest, resulting in a final gel structure that resembles a conventional colloidal gel ... no sign of odd mechanical responses；反对'手性可稳定保留到终态并带来宏观机械效应'。
- 支撑证据明细:
  - `P02` [support/moderate/w=0.50] 摘要：溶剂极性驱动 stereochemical dominance，实现分子到超分子手性的层级传递与放大。
  - `P10` [support/moderate/w=0.50] 摘要：受限手性中心堆叠使分子手性传递到介观，形成左手扭曲二氧化硅纳米带，无药物抑制肿瘤细胞活性达 60%（非手性组装 <30%）。
  - `P03` [support/moderate/w=0.50] 摘要：单组分超分子纳米纤维实现可编程螺旋节距，用于节距调控的细胞响应。
  - `P08` [oppose/low/w=0.40] 摘要：this chirality dissipates upon dynamical arrest, resulting in a final gel structure that resembles a conventional colloidal gel ... no sign of odd mechanical responses；反对'手性可稳定保留到终态并带来宏观机械效应'。

### 3.3 儿茶酚/多巴胺官能化与超分子交联可增强软材料的水下/组织粘附

- 编号: `c03` ｜ 来源主题: tissue_adhesion_hydrogel / underwater_adhesion（020 簇 C00）
- 主张指纹: `264e17bd74ebc890b188b0f81e9a4b5900e937e74977dd1be2c37dcdf799dc3c`
- 支撑强度: **一致** （agreement）
- 支撑文献数: 2 ｜ 反对(反例)数: 0 ｜ 中性数: 0 ｜ 去重后独立文献数: 2
- 支持比例: 1.000 ｜ 反例比例: 0.000 ｜ 加权支持比例: 1.000
- Shannon 熵: 0.0000 bit ｜ 归一化熵: 0.0000 ｜ 分歧度: 0.0000
- 反例显式记录（0 条）:
  - （无反对证据；反例计数为 0）
- 支撑证据明细:
  - `P07` [support/moderate/w=0.50] 摘要：多巴胺接枝单螺旋 β-葡聚糖（Cur-DA）水凝胶借助儿茶酚介导界面作用呈高粘附性、可注射与自愈合，适用于创面管理。
  - `P05` [support/moderate/w=0.50] 摘要：胶体超分子交联剂物理缩合阳离子寡肽成全水下粘合剂，粘附强度可在 11.6–186.7 kPa 调节，7 天 PBS 浸泡保留 >50% 剪切强度。

## 4. 非共识主张


## 5. 证据不足主张（不强行判共识）

- `c04` 分子手性的绝对左右方向（L/D 或 left/right）本身即可跨体系普适预测粘接强度大小 ｜ 支持比例 0.250（即便如此仍判证据不足）｜ 独立支撑 1 篇
  - 不足依据: 独立支撑文献 1 少于门槛 2
- `c05` 上下左右方向对胶黏剂宏观粘接强度存在单调影响 ｜ 支持比例 1.000（即便如此仍判证据不足）｜ 独立支撑 1 篇
  - 不足依据: 独立支撑文献 1 少于门槛 2
  - 不足依据: 去重后总文献 1 少于门槛 2

## 6. 主张-文献二部图

| 指标 | 值 |
|---|---|
| 主张节点数 | 5 |
| 文献节点数 | 9 |
| 边数（去重后） | 14 |
| 主张平均度 | 2.8 |
| 文献平均度 | 1.55556 |
| 跨主张文献数 | 5 |


## 7. 验收标准（回写规格，便于人工复核）

- 规格职责: 识别 3-5 条领域共识
- 规格验收: 每条共识有独立文献支撑；注明支撑强度（一致/多数）
- 本步补充: 每条共识须同时具备支撑文献数、支撑强度、反例记录

## 8. 口径声明

- 自检模式产物来自标注 SYNTHETIC 的合成材料，仅验证代码路径，不是科研证据。
- 支撑强度是证据分布的度量，不代表主张已被证明正确；程序不代写研究结论。
- 证据不足时状态固定为「证据不足」，不进入共识清单。
