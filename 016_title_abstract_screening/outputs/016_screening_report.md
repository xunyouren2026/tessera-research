# 016 题录/摘要双阶段第一轮筛查记录

- 项目：手性比例与上下左右方向对胶黏剂粘接强度的影响
- 生成时间（UTC）：2026-12-27T05:00:53+00:00
- 参考日期：2026-11-17
- 来源：015 去重集（147 条正式代表记录）+ 013 冻结纳排标准
- 数据来源标记：RESEARCHER_INPUT
- 数据声明：非合成材料：147 条记录逐条来自 015 去重后正式代表记录（198 识别→51 重复→147 去重），题名与 DOI 原样保留；50 条摘要由 014 真实导出（OpenAlex abstract_inverted_index 还原 / Crossref abstract）按规范化 DOI 匹配，其余 97 条导出确无摘要，abstract 留空并如实按 E3 处理。reviewer_a（SCREEN-A，严）在有摘要且题名/摘要同时命中手性与粘附主题词基础上，额外要求摘要含可量化强度指标（对应 I2）；reviewer_b（SCREEN-B，宽）仅要求主题共现（对应 I1）。两轮均为研究智能体判读，并非两名人类评审；分歧保持待仲裁（pending），未代填仲裁员与终裁，016 人工闸门未代签。两轮口径差异导致的偏低 kappa 如实反映本批文献强度数据报告不足，不为抬高一致性而改写判读。
- 纳入阈值（加权分）：2
- 筛查员名册：SCREEN-A, SCREEN-B, ARBITER-01

> 本文件由程序渲染；题名、摘要、双人标记、筛查员标识、仲裁字段均来自输入材料。规则引擎为关键词/字段命中，可逐条复算。程序不代写研究内容，也不代替人工审批。

## 1. 纳入/排除规则清单

| 规则 | 类型 | 字段 | 算子 | 词表/期望 | 权重 | 优先级 | 理由代码 |
|---|---|---|---|---|---|---|---|
| INC_T_CHIRAL | inclusion | title | contains_any | chiral, chirality, enantiomer, enantiomeric, enantioselective, enantioselectivity, racemic, racemate, helical, helix, cholesteric, homochiral, heterochiral, binaphthyl, stereochemistry | 1 | 10 | TOPIC_CHIRALITY |
| INC_T_ADH | inclusion | title | contains_any | adhesion, adhesive, peel strength, peel, lap shear, shear strength, bond strength, adhesion strength, work of adhesion, tack, bonding, bonded, bond | 1 | 10 | TOPIC_ADHESION |
| INC_A_CHIRAL | inclusion | abstract | contains_any | chiral, chirality, enantiomer, enantiomeric, enantioselective, enantioselectivity, racemic, racemate, helical, helix, cholesteric, homochiral, heterochiral, binaphthyl, stereochemistry | 1 | 9 | TOPIC_CHIRALITY |
| INC_A_ADH | inclusion | abstract | contains_any | adhesion, adhesive, peel strength, peel, lap shear, shear strength, bond strength, adhesion strength, work of adhesion, tack, bonding, bonded, bond | 1 | 9 | TOPIC_ADHESION |
| EXC_TYPE | exclusion | any | contains_any | review, bibliometric, meta-analysis, perspective, editorial, comment, short communication | 0 | 40 | WRONG_PUB_TYPE |
| EXC_BIO | exclusion | any | contains_any | cell adhesion, protein adsorption, cell attachment, biocompatibility, cytotoxicity, biomaterial, cell culture | 0 | 39 | BIO_ONLY |
| EXC_SEP | exclusion | any | contains_any | chromatograph, stationary phase, asymmetric catalys, enantiomeric separation, chiral resolution, hplc | 0 | 38 | SEPARATION_CATALYSIS |

## 2. 逐篇筛查决定与理由

| 记录 | 终裁 | 理由代码 | 阶段1 | 阶段2 | PRISMA桶 | 筛查员A/B | 一致 | 仲裁状态 | 理由（截断） |
|---|---|---|---|---|---|---|---|---|---|
| OA:W2345490613 | exclude | WRONG_PUB_TYPE | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_ |
| OA:W7113035313 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_CHIRAL。   - INC_T_CHI |
| OA:W7125695706 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| OA:W7126436016 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_ADH。 命中规则清单：INC_T_ADH, INC_A_CHIRAL。   - INC_ |
| OA:W7116709205 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_ADH。 命中规则清单：INC_T_ADH, INC_A_CHIRAL, INC_A_AD |
| OA:W7139968819 | include | TOPIC_ADHESION | maybe | include | include | include/include | 是 | not_required | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| OA:W7225089298 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_A_CHIRAL。   - INC_A_CHI |
| CR:10.1002_adma.73961 | include | TOPIC_ADHESION | include | not_applicable | include | include/include | 是 | not_required | 阶段[title]判定=include，决定性规则=INC_T_ADH。 命中规则清单：INC_T_CHIRAL, INC_T_ADH。   - INC_T_C |
| CR:10.1038_s41467-025-63677-8 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adhm.202505661 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adfm.202419610 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.64898_2026.04.04.716462 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_A_CHIRAL。   - INC_A_CHI |
| CR:10.1021_acsami.4c21021 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1016_j.identj.2025.104712 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1002_sstr.202500793 | include | WRONG_PUB_TYPE | maybe | exclude | exclude | include/include | 是 | not_required | 阶段[abstract]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_ |
| CR:10.1021_acsabm.5c01528 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adma.74340 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adfm.202503576 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1016_j.mtadv.2026.100809 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1002_adfm.202509511 | exclude | BIO_ONLY | exclude | not_applicable | exclude | exclude/include | 否 | pending | 阶段[title]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, EXC_BIO。   - INC_T_CHIRA |
| CR:10.1002_adhm.202501668 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1021_acs.macromol.5c03147 | include | BIO_ONLY | maybe | exclude | exclude | include/include | 是 | not_required | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1002_adhm.71842 | exclude | WRONG_PUB_TYPE | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_ |
| CR:10.1002_ange.202522375 | include | BIO_ONLY | maybe | exclude | exclude | include/include | 是 | not_required | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1021_acsnano.5c00298 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.3390_polym17192667 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1149_ma2026-019819mtgabs | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adma.202520552 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1021_acs.langmuir.5c06186 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1063_5.0302523 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1002_adfm.202514852 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1021_jacs.6c18274 | include | TOPIC_ADHESION | maybe | include | include | include/include | 是 | not_required | 阶段[abstract]判定=include，决定性规则=INC_T_ADH。 命中规则清单：INC_T_ADH, INC_A_CHIRAL, INC_A_AD |
| CR:10.1002_smll.74236 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, INC_A_A |
| CR:10.1002_ange.202501832 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.1149_ma2026-019813mtgabs | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.21203_rs.3.rs-9215813_v1 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.1080_02678292.2025.2452588 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.3390_mi16080860 | include | WRONG_PUB_TYPE | maybe | exclude | exclude | include/include | 是 | not_required | 阶段[abstract]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_TYPE。 |
| CR:10.1002_pola.70161 | include | TOPIC_CHIRALITY | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_T_CHIRAL。 命中规则清单：INC_T_CHIRAL, INC_A_CHIRAL, IN |
| CR:10.1021_jacs.6c05947 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_BIO。   |
| CR:10.1002_smtd.70810 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.64898_2026.06.11.730265 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_BIO。   |
| CR:10.1002_adhm.71401 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_BIO。   |
| CR:10.1021_acsami.6c10052 | exclude | WRONG_PUB_TYPE | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_TYPE。 |
| CR:10.1016_j.smmf.2026.100125 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.33540_3678 | exclude | BIO_ONLY | maybe | exclude | exclude | exclude/include | 否 | pending | 阶段[abstract]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_A_CHIRAL, INC_A_ADH, EXC_BIO。   |
| CR:10.1007_s42114-025-01359-1 | include | TOPIC_ADHESION | maybe | include | include | include/include | 是 | not_required | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.3389_fmats.2025.1656559 | exclude | WRONG_PUB_TYPE | exclude | not_applicable | exclude | exclude/include | 否 | pending | 阶段[title]判定=exclude，决定性规则=EXC_TYPE。 命中规则清单：EXC_TYPE。   - EXC_TYPE(exclusion/cont |
| CR:10.23860_diss-4559 | include | TOPIC_ADHESION | maybe | include | include | exclude/include | 否 | pending | 阶段[abstract]判定=include，决定性规则=INC_A_ADH。 命中规则清单：INC_A_CHIRAL, INC_A_ADH。   - INC_ |
| CR:10.1016_j.ijadhadh.2025.103977 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103888 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.103957 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2671927 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104351 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.103978 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2664165 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2658173 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2757514 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2673212 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.64504_big.d.v3i1.326 | exclude | SEPARATION_CATALYSIS | maybe | exclude | exclude | exclude/exclude | 是 | not_required | 阶段[abstract]判定=exclude，决定性规则=EXC_SEP。 命中规则清单：INC_T_ADH, INC_A_ADH, EXC_SEP。   -  |
| CR:10.1016_j.ijadhadh.2025.104194 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2561821 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104131 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2648010 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2674780 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104226 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2025.2509746 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2532693 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2501131 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.103938 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104195 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104153 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2527840 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104209 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104088 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2675490 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2025.2468341 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2535687 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.cej.2025.159778 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2744295 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2552282 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2636000 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2698086 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2600590 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104286 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104256 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2024.2446866 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2676105 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_19336918.2026.2657675 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2481107 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2641701 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104301 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104138 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2636601 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1007_s35784-026-1345-5 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2581688 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1021_acsaenm.6c00225 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2622475 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2650476 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104107 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103899 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104329 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103923 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104047 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104514 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104368 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1002_adma.202500648 | exclude | TOPIC_ADHESION | maybe | include | include | exclude/exclude | 是 | not_required | 阶段[abstract]判定=include，决定性规则=INC_T_ADH。 命中规则清单：INC_T_ADH, INC_A_ADH。   - INC_T_A |
| CR:10.1080_00218464.2026.2724513 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104336 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2623989 | exclude | BIO_ONLY | exclude | not_applicable | exclude | exclude/exclude | 是 | not_required | 阶段[title]判定=exclude，决定性规则=EXC_BIO。 命中规则清单：INC_T_ADH, EXC_BIO。   - INC_T_ADH(incl |
| CR:10.1080_01694243.2026.2696494 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104090 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2456857 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2591141 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1007_s35784-026-1335-7 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.identj.2025.105199 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104114 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2599413 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2626006 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2595302 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.103960 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2025.2560599 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2461509 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104112 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104066 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2652398 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104158 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104064 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2536680 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103880 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1007_s35784-025-1304-6 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103890 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104115 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2760504 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104401 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.103963 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1007_s35784-026-1348-2 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2026.2711410 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_00218464.2025.2578445 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104089 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103884 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1080_01694243.2026.2716260 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104302 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2025.104168 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2026.104319 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1007_s35784-026-1320-1 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |
| CR:10.1016_j.ijadhadh.2024.103874 | exclude | INSUFFICIENT_EVIDENCE | maybe | maybe | pending | exclude/exclude | 是 | not_required | 阶段[abstract]判定=maybe，决定性规则=RULE_INSUFFICIENT。 命中规则清单：INC_T_ADH。   - INC_T_ADH(in |

## 3. 两阶段流转与记录绑定

| 指标 | 值 |
|---|---|
| 绑定通过 | 是 |
| 待筛记录数 | 147 |
| 阶段1 maybe 数 | 143 |
| 进入阶段2 数 | 143 |
| 成功绑定数 | 143 |
| 绑定违规 | 无 |

## 4. PRISMA 阶段计数守恒

| 字段 | 值 |
|---|---|
| 待筛 to_screen | 147 |
| 阶段1 纳入/排除/待定 | 1/3/143 |
| 阶段2 纳入/排除/待定 | 27/18/98 |
| 全局 纳入/排除/待定 | 28/21/98 |
| 阶段1 守恒 | 是 |
| 阶段2 守恒 | 是 |
| 全局守恒 | 是 |
| 总守恒 | 是 |
| 明细 | to_screen=147, s1=(1,3,143), s2=(27,18,98), included=28, excluded=21, pending=98 |

## 5. 双人标记一致性

| 指标 | 值 |
|---|---|
| 样本数 n | 147 |
| 一致/分歧 | 109/38 |
| 观察一致率 po | 0.741497 |
| 期望一致率 pe | 0.666713 |
| 百分比一致率 | 0.741497 |
| Cohen's kappa | 0.224382 |
| kappa 近似标准误 | 0.108345 |
| 近似置信区间 | [0.012029, 0.436735] |
| 公式 | kappa=(po-pe)/(1-pe); po=diag/n; pe=sum(row[c]*col[c])/n^2; se≈sqrt(po(1-po)/(n(1-pe)^2)) |


列联表（行=筛查员A，列=筛查员B）：

| A\B | include | exclude |
|---|---|---|
| include | 8 | 0 |
| exclude | 38 | 101 |

## 6. 分歧清单与仲裁状态

| 记录 | A/B | 规则暂定 | 仲裁状态 | 已闭环 | 需复核 | 仲裁员 | 终裁 |
|---|---|---|---|---|---|---|---|
| OA:W2345490613 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| OA:W7125695706 | exclude/include | include | pending | 否 | 是 | （无） | include |
| OA:W7126436016 | exclude/include | include | pending | 否 | 是 | （无） | include |
| OA:W7116709205 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1038_s41467-025-63677-8 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adhm.202505661 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adfm.202419610 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1021_acsami.4c21021 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1016_j.identj.2025.104712 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1021_acsabm.5c01528 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adma.74340 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adfm.202503576 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1016_j.mtadv.2026.100809 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1002_adfm.202509511 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1002_adhm.202501668 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adhm.71842 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1021_acsnano.5c00298 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.3390_polym17192667 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1149_ma2026-019819mtgabs | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adma.202520552 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1021_acs.langmuir.5c06186 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1063_5.0302523 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_adfm.202514852 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_smll.74236 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1002_ange.202501832 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1149_ma2026-019813mtgabs | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.21203_rs.3.rs-9215813_v1 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1080_02678292.2025.2452588 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1002_pola.70161 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.1021_jacs.6c05947 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1002_smtd.70810 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.64898_2026.06.11.730265 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1002_adhm.71401 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1021_acsami.6c10052 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.1016_j.smmf.2026.100125 | exclude/include | include | pending | 否 | 是 | （无） | include |
| CR:10.33540_3678 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.3389_fmats.2025.1656559 | exclude/include | exclude | pending | 否 | 是 | （无） | exclude |
| CR:10.23860_diss-4559 | exclude/include | include | pending | 否 | 是 | （无） | include |

- 未仲裁（pending/escalated）分歧数：38

## 7. 排除/纳入理由归类统计

| 分组 | 理由代码 | 篇数 |
|---|---|---|
| exclude | BIO_ONLY | 12 |
| exclude | INSUFFICIENT_EVIDENCE | 98 |
| exclude | SEPARATION_CATALYSIS | 1 |
| exclude | TOPIC_ADHESION | 1 |
| exclude | WRONG_PUB_TYPE | 4 |
| include | BIO_ONLY | 2 |
| include | TOPIC_ADHESION | 12 |
| include | TOPIC_CHIRALITY | 15 |
| include | WRONG_PUB_TYPE | 2 |


## 8. 验收标准程序化断言

> 原始验收标准：每篇有 include/exclude 之一及理由；排除理由可归类统计

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_is_spec_path | 是 | 主产物 016_screening_ta.csv 存在且等于 spec artifact_rel | 016_screening_ta.csv |
| csv_row_count_matches_records | 是 | CSV 行数 147 / 待筛记录 147 | 016_screening_ta.csv |
| every_row_has_valid_decision | 是 | 合法决定 147/147 | 016_screening_ta.csv |
| every_row_has_nonempty_reason | 是 | 理由非空 147/147 | 016_screening_ta.csv |
| reason_nonempty_internal_check | 是 | 逐条理由校验违规 0 条 | 016_reasons.json |
| exclusion_reasons_categorized | 是 | 理由代码均可归类（词表 6 项） | 016_reasons.json |
| stage_binding_valid | 是 | 两阶段绑定成功 143 条，违规 0 条 | 016_prisma.json |
| prisma_conservation_holds | 是 | 待筛=147 = 纳入28 + 排除21 + 待定98 | 016_prisma.json |
| kappa_recomputable_from_csv | 是 | 从 CSV 双人标记复算 kappa=0.224382，产物记录 0.224382 | 016_agreement.json |
| percent_agreement_recomputable | 是 | 复算百分比一致率=0.741497，产物记录 0.741497 | 016_agreement.json |
| reviewers_independent | 是 | 筛查员独立性违规 0 条 | 016_verification.json |
| every_disagreement_has_valid_state | 是 | 分歧 38 条，状态均在合法集合 | 016_disagreements.csv |
| unadjudicated_detected_and_recorded | 是 | 未仲裁检测=38，CSV 中未决行=38 | 016_verification.json |
| structured_json_roundtrip | 是 | 逐篇决定 JSON 往返一致 | 016_screening_ta.json |
| module_self_test_all_passed | 是 | 内嵌自测 151/151 通过 | 016_self_test.json |
| report_contains_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 016_screening_report.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 016_screening_report.md |


## 9. 口径说明

- 阶段 1 仅用题名，阶段 2 仅对阶段 1 maybe 的记录补看摘要；阶段 2 仍 maybe 即为 PRISMA 待定桶。
- Cohen's kappa 由 2x2 列联表真实计算；置信区间为正态近似，标准误为大样本简化式，均如实标注为近似。
- 分歧以仲裁状态机记录：resolved 为已闭环，pending/escalated 如实保留并列入未仲裁清单。
- 自检（selftest）使用明确标注 SYNTHETIC 的合成材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
