# 步骤 022 · contradiction_identification · 矛盾对清单与根源初判

> 本文件由程序依据输入材料与真实计算结果渲染，不手写研究结论。

- 数据来源（data_origin）：`RESEARCHER_INPUT`
- 合成声明：非合成材料：本批结论声明逐条来自已发表论文，doc_id 与 study_id 指向真实文献；每条 claim 的 statement/direction_text 由研究者依 Crossref 官方摘要原文转述，数值与方向词均可在摘要中核实。与 019 提取表的关系：019 仅含 4 篇（P01/P05/P07/P09），本批为识别真实矛盾另经 Crossref 补检 3 篇真实文献（DOPA-POLY / ORIENT-GROOVE / ORIENT-LCE），已在 source_note 明确标注超出 019 原表范围，不冒充 019 原始记录。程序只做极性抽取、可比性与矛盾判定，不判定谁对、不生成研究结论。
- 合成标记 synthetic：False
- 项目/材料说明：手性比例与上下左右方向对胶黏剂粘接强度的影响
- 来源说明：真实来源：P01=Adv. Mater. 2026 DOI 10.1002/adma.73961（Crossref 核实）；DOPA-POLY=Nat. Commun. 2023 DOI 10.1038/s41467-023-38845-3（Crossref 核实）；ORIENT-GROOVE=Adv. Mater. Interfaces 2018 DOI 10.1002/admi.201801268（Crossref 核实）；ORIENT-LCE=arXiv:1208.2348（预印本， tack energy 方向性结论取自其公开摘要）。工作日志中转述的 poly(DOPA) 单分子力数值与 acsami.6c06193 的四取向/peel-lap-shear 细节未获 Crossref 摘要支持，故不采用。
- 规格职责：识别矛盾点及样本/方法差异
- 规格验收标准：每对矛盾给出 stance 与可能根源（样本/方法/定义）；不断言谁对
- 判定口径：每对矛盾给出双方 stance 与可能根源（样本/方法/定义/条件），程序不断言谁对谁错；可比性不足时明确标为「不可判定」。

## 1. 汇总

| 指标 | 值 |
|---|---|
| 结论声明数 | 4 |
| topic 数 | 2 |
| 枚举组合数 | 2 |
| 去重移除的组合数 | 0 |
| 最终矛盾对/判定对数 | 2 |
| 矛盾(contradiction) | 0 |
| 一致(consistent) | 0 |
| 不可判定(undecidable) | 2 |
| 证据不足对数 | 2 |
| 平均强度 | 0 |
| 最大强度 | 0 |

### 1.1 按类型分布

| 矛盾类型 | 数量 |
|---|---|
| direction_opposite | 0 |
| magnitude_inconsistent | 0 |
| conditional_dependence | 0 |
| sample_heterogeneity | 0 |
| consistent | 0 |
| undecidable | 2 |

## 2. 结论声明（归一化后）

| claim_id | topic | polarity | metric | value/unit | canonical | dimension | population | study_id |
|---|---|---|---|---|---|---|---|---|
| F01 | chirality_vs_adhesion_strength | increase | macroscale_adhesion | 3.0/kg_per_0.2mg_cm2 | None/kg_per_0.2mg_cm2 | unknown | fluoroalkylated_binaphthyl_amphiphile_film | P01 |
| F02 | chirality_vs_adhesion_strength | increase | elastic_modulus | None/ | None/ | unknown | L-DOPA_self_assembled_film | DOPA-POLY |
| F03 | orientation_vs_adhesion_anisotropy | unknown | adhesion_force | 2.0/orders_of_magnitude | None/orders_of_magnitude | unknown | rectangular_grooved_polymer_surfaces | ORIENT-GROOVE |
| F04 | orientation_vs_adhesion_anisotropy | increase | tack_energy | 50.0/% | 0.5/fraction | proportion | nematic_liquid_crystal_elastomer | ORIENT-LCE |

## 3. 逐对判定

### 3.1 chirality-vs-adhesion-strength::F01::F02::elastic-modulus|macroscale-adhesion

| 字段 | 值 |
|---|---|
| topic | chirality_vs_adhesion_strength |
| 双方 claim_id | F01 / F02 |
| 双方 stance | support / oppose |
| 双方 polarity | increase / increase |
| 矛盾类型 | undecidable |
| 判定三态 | undecidable |
| 可比 | False |
| 强度(原始/打折后) | 0.0 / 0.0 |
| 证据充分性 | False |
| 证据分 A/B | 0.4 / 0.4 |


| 侧 | 结论原文 | 数值/单位 | 归一化 | 人群 | 条件 | 来源定位 |
|---|---|---|---|---|---|---|
| A | 同手性膜呈现强界面粘附并可承重 3 kg/0.2 mg·cm^-2，异手性或外消旋配对几乎无粘附 | 3.0/kg_per_0.2mg_cm2 | None/kg_per_0.2mg_cm2 | fluoroalkylated_binaphthyl_amphiphile_film | homochiral_pairing | Crossref DOI 10.1002/adma.73961 (Adv. Mater. 2026) abstract |
| B | L+D 外消旋混合物共组装的氧化产物结合能增加、分子间作用力更强，显著提高弹性模量（刚度），但未直接测量宏观粘接强度 | None/ | None/ | L-DOPA_self_assembled_film | racemic_L_plus_D;tyrosinase_oxidative_polymerization | Crossref DOI 10.1038/s41467-023-38845-3 (Nat. Commun. 2023) abstract |


- 来源定位汇总：doi:10.1002/adma.73961; 019_extraction_table.json#P01; Crossref DOI 10.1002/adma.73961 (Adv. Mater. 2026) abstract; doi:10.1038/s41467-023-38845-3; Crossref DOI 10.1038/s41467-023-38845-3 (Nat. Commun. 2023) abstract
- 根源初判：样本描述不同; 方法/测量手段不同; 定义/口径不同; 人群/亚组不同; 实验条件不同
- 判定依据：不可判定：量纲不一致或无法识别，数值没有共同的比较基准；双侧单位无法换算到同一量纲；指标名称差异过大，不能视为同一测量对象；人群/样本不相关，缺乏共同的外推基础；至少一侧缺少可归一化的数值，量级无从比较。两侧极性分别为 increase/increase，指标 macroscale_adhesion/elastic_modulus，量纲 unknown/unknown，人群相似度 0.1625。按规则不强行判为矛盾，留待人工核对指标与量纲后重判。
- 可比性理由：量纲不一致或无法识别，数值没有共同的比较基准; 双侧单位无法换算到同一量纲; 指标名称差异过大，不能视为同一测量对象; 人群/样本不相关，缺乏共同的外推基础; 至少一侧缺少可归一化的数值，量级无从比较

### 3.2 orientation-vs-adhesion-anisotropy::F03::F04::adhesion-force|tack-energy

| 字段 | 值 |
|---|---|
| topic | orientation_vs_adhesion_anisotropy |
| 双方 claim_id | F03 / F04 |
| 双方 stance | support / support |
| 双方 polarity | unknown / increase |
| 矛盾类型 | undecidable |
| 判定三态 | undecidable |
| 可比 | False |
| 强度(原始/打折后) | 0.0 / 0.0 |
| 证据充分性 | False |
| 证据分 A/B | 0.4 / 0.4 |


| 侧 | 结论原文 | 数值/单位 | 归一化 | 人群 | 条件 | 来源定位 |
|---|---|---|---|---|---|---|
| A | 两相同矩形沟槽聚合物表面：沟槽彼此平行时粘附最强，垂直交叉时最弱，改变对准状态可使粘附件变化超过两个数量级 | 2.0/orders_of_magnitude | None/orders_of_magnitude | rectangular_grooved_polymer_surfaces | parallel_groove_alignment | Crossref DOI 10.1002/admi.201801268 (Adv. Mater. Interfaces 2018) abstract |
| B | 向列型液晶弹性体：指向矢平行于基底时 tack energy 比各向同性状态高两倍以上，垂直时比各向同性低约 50% | 50.0/% | 0.5/fraction | nematic_liquid_crystal_elastomer | director_perpendicular_to_substrate | arXiv:1208.2348 (Tack energy and switchable adhesion of liquid crystal elastomers) abstract |


- 来源定位汇总：doi:10.1002/admi.201801268; Crossref DOI 10.1002/admi.201801268 (Adv. Mater. Interfaces 2018) abstract; arXiv:1208.2348; arXiv:1208.2348 (Tack energy and switchable adhesion of liquid crystal elastomers) abstract
- 根源初判：样本描述不同; 方法/测量手段不同; 定义/口径不同; 人群/亚组不同; 实验条件不同
- 判定依据：不可判定：量纲不一致或无法识别，数值没有共同的比较基准；双侧单位无法换算到同一量纲；指标名称差异过大，不能视为同一测量对象；人群/样本不相关，缺乏共同的外推基础；至少一侧缺少可归一化的数值，量级无从比较。两侧极性分别为 unknown/increase，指标 adhesion_force/tack_energy，量纲 unknown/proportion，人群相似度 0.0000。按规则不强行判为矛盾，留待人工核对指标与量纲后重判。
- 可比性理由：量纲不一致或无法识别，数值没有共同的比较基准; 双侧单位无法换算到同一量纲; 指标名称差异过大，不能视为同一测量对象; 人群/样本不相关，缺乏共同的外推基础; 至少一侧缺少可归一化的数值，量级无从比较

## 4. 方法学口径

| 项 | 口径 |
|---|---|
| 单位换算 | UNIT_TABLE 把不同单位折算到 canonical 单位与量纲，仅同量纲才允许数值比较 |
| 极性抽取 | 词典 + 否定检测 + 优先级；confidence=主类命中/方向总命中 |
| 可比性 | 同量纲 + 单位可换算 + 指标相近 + 人群达标 + 双侧数值齐备 |
| 不可判定 | 可比性任一不满足即产出 undecidable，不强行判矛盾 |
| 强度评分 | sum(weight[k]*component[k]) / sum(weights) -> [0,1] |
| 证据门槛 | 0.40*min(1,n/min_n)+0.20*has_source+0.20*has_ci+0.20*has_study_id |
| 量级差 | \|canon_a - canon_b\| / max(\|canon_a\|,\|canon_b\|) |
| 量级阈值 | 0.25 |
| 最小样本量 | 30 |
| 证据充分性下限 | 0.6 |
| 证据不足强度折扣 | 0.5 |


## 5. 边界声明

- 本步骤只做结构化判定，不代替人工判断，不判定任何研究谁对谁错。
- 来源定位、样本量、置信区间均为录入值，程序只做解析与回写，不联网核实元数据。
- 自检（selftest）模式使用合成材料，其产物不是科研结论。
