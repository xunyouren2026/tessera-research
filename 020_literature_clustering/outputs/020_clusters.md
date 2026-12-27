# 020 文献聚类与主题归纳记录

- 项目：手性比例与上下左右方向对胶黏剂粘接强度的影响
- 生成时间（UTC）：2026-12-27T05:01:01+00:00
- 判定参考日期：2026-11-17
- 数据来源：RESEARCHER_INPUT
- 合成自检材料：否
- 材料声明：非合成材料：12 篇文档逐条来自 004 手性-粘附精读矩阵（真实 DOI/题名/摘要原文）。problem_type/method_type/keywords 为研究者按真实研究内容的分类与关键词标注（不是文献自带字段，属分析判断）；聚类算法（TF-IDF + K-means）对本输入真实复算，不生成研究结论。doc_id 用 P01-P12 与上游步骤一致。
- 纳入的上游来源：step_019_structured_extraction

## 1. 规格回写（来源：steps_data.py / SKILL.md）

- 职责：按问题类型和方法类型聚类
- 输入：019 提取表
- 输出：聚类图谱（问题×方法矩阵）
- 验收标准：每篇归入至少一个簇；簇名可被领域外读者理解

## 2. 方法学口径

- 分词：中文按单字 + 相邻二元切分；英文按停用词过滤 + 词干化。
- IDF（平滑）：`idf(t) = ln((1 + N) / (1 + df(t))) + 1`
- 余弦：`cos(a,b) = (a·b) / (||a|| * ||b||)，向量经 L2 归一化`
- 聚类：`球面 k-means：质心取成员向量均值的 L2 归一化，按余弦最近分配`
- 轮廓系数：`s(i) = (b(i) - a(i)) / max(a(i), b(i))，距离取 1 - 余弦`
- 参数：k=3，seed=20261115，max_iter=100，tol=1e-06，idf_smooth=True
- 代表文献规则：到本簇质心余弦相似度最高的前 2 篇。
- 离群点规则：样本轮廓值 < 0.0 或所属簇为单成员。

## 3. 总体指标

| 指标 | 值 |
|---|---|
| 文献数 | 12 |
| 簇数 k | 3 |
| 词表规模 | 766 |
| 平均轮廓系数 | 0.022301 |
| 轮廓范围 | [-0.016006, 0.075359] |
| 是否收敛 | True |
| 迭代次数 | 2 |
| 末次质心位移 | 0 |
| 空簇修复次数 | 0 |
| 相似度矩阵对称 | True |


## 4. 簇摘要（自动标签 / 关键词 / 代表文献）

| 簇 | 自动标签 | 规模 | 关键词（前若干） | 代表文献 | 平均轮廓 |
|---|---|---|---|---|---|
| 0 | 主题簇 C00：hydrogel · helic · underwater｜问题=chiral_hydrogel_osteogenesis｜方法=dopamine_grafted_hydrogel | 4 | hydrogel, helic, underwater, supramolecular, sort, pitch | P04, P03 | 0.040583 |
| 1 | 主题簇 C01：chirality · chir · film｜问题=chiral_biomaterial_review｜方法=adhesive_spinner_dynamics | 6 | chirality, chir, film, biomaterial, gel, adhe | P10, P02 | 0.020894 |
| 2 | 主题簇 C02：alternat · graphene · nanoscroll｜问题=adhesive_tape_transfer｜方法=stereospecific_copolymerization | 2 | alternat, graphene, nanoscroll, copolymer, sequence, solvent | P09, P06 | -0.010041 |


> 簇标签由簇内 TF-IDF 权重最高的词项与成员元数据自动归纳，仅供人工复核，不代表人工命名或研究结论。

## 5. 逐簇详情

### 簇 C00 · 主题簇 C00：hydrogel · helic · underwater｜问题=chiral_hydrogel_osteogenesis｜方法=dopamine_grafted_hydrogel

- 规模：4 篇
- 主导问题类型：chiral_hydrogel_osteogenesis
- 主导方法类型：dopamine_grafted_hydrogel
- 平均轮廓系数：0.040583
| 词项 | TF-IDF 平均权重 |
|---|---|
| hydrogel | 0.168075 |
| helic | 0.142784 |
| underwater | 0.110934 |
| supramolecular | 0.109979 |
| sort | 0.109749 |
| pitch | 0.099425 |

- 代表文献（近质心）：P04, P03
- 成员文献：P03, P04, P05, P07

### 簇 C01 · 主题簇 C01：chirality · chir · film｜问题=chiral_biomaterial_review｜方法=adhesive_spinner_dynamics

- 规模：6 篇
- 主导问题类型：chiral_biomaterial_review
- 主导方法类型：adhesive_spinner_dynamics
- 平均轮廓系数：0.020894
| 词项 | TF-IDF 平均权重 |
|---|---|
| chirality | 0.158077 |
| chir | 0.121384 |
| film | 0.096508 |
| biomaterial | 0.086651 |
| gel | 0.085142 |
| adhe | 0.074451 |

- 代表文献（近质心）：P10, P02
- 成员文献：P01, P02, P08, P10, P11, P12

### 簇 C02 · 主题簇 C02：alternat · graphene · nanoscroll｜问题=adhesive_tape_transfer｜方法=stereospecific_copolymerization

- 规模：2 篇
- 主导问题类型：adhesive_tape_transfer
- 主导方法类型：stereospecific_copolymerization
- 平均轮廓系数：-0.010041
| 词项 | TF-IDF 平均权重 |
|---|---|
| alternat | 0.263172 |
| graphene | 0.231289 |
| nanoscroll | 0.185031 |
| copolymer | 0.164483 |
| sequence | 0.131586 |
| solvent | 0.105279 |

- 代表文献（近质心）：P09, P06
- 成员文献：P06, P09

## 6. 问题×方法矩阵（按簇）

| 簇 | 问题类型 | 方法类型 | 文献数 |
|---|---|---|---|
| 0 | chiral_hydrogel_osteogenesis | self_sorted_hydrogel | 1 |
| 0 | pitch_regulated_cell_response | supramolecular_nanofiber | 1 |
| 0 | tissue_adhesion_hydrogel | dopamine_grafted_hydrogel | 1 |
| 0 | underwater_adhesion | supramolecular_crosslinker | 1 |
| 1 | chiral_biomaterial_review | literature_review | 1 |
| 1 | chirality_gelation | adhesive_spinner_dynamics | 1 |
| 1 | chirality_induced_morphology | confined_stacking | 1 |
| 1 | chirality_transfer | supramolecular_assembly | 1 |
| 1 | controlled_release_coating | chiral_carbon_dot | 1 |
| 1 | enantioselective_adhesion | chiral_film_fabrication | 1 |
| 2 | adhesive_tape_transfer | strain_engineered_fabrication | 1 |
| 2 | sequence_regulated_adhesion | stereospecific_copolymerization | 1 |


## 7. 簇-文献分配表

| 文献 id | 题名 | 簇 | 相似度 | 样本轮廓 | 离群 |
|---|---|---|---|---|---|
| P01 | Chirality‐Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films | 1 | 0.499897 | 0.037323 | 否 |
| P02 | Solvent-Driven Competition of Chirality Transfer in Cyanostilbene-Based Dipeptide Amphiphiles and Correlating Supramolecular Helicity with Cell Proliferation | 1 | 0.527536 | 0.009733 | 否 |
| P03 | Programmable Helical Periodicity in Single‐Component Supramolecular Nanofibers for Pitch‐Regulated Cellular Response | 0 | 0.580263 | 0.005267 | 否 |
| P04 | Self-Sorted Chiral Nanofibrous Hydrogels for Enhanced Osteoarthritis Cartilage Regeneration | 0 | 0.613026 | 0.06652 | 否 |
| P05 | Colloidal Supramolecular Cross-Linkers: A Versatile Platform for Physical Condensation of Oligopeptide Segments into All-Underwater Adhesives | 0 | 0.517748 | 0.015187 | 否 |
| P06 | Strain-engineered fabrication of high-density aligned graphene-based nanoscrolls via UV-tunable adhesive tapes | 2 | 0.717276 | -0.004076 | 是 |
| P07 | Single-Helical Dopamine-g-Curdlan Hydrogels Showing High Adhesiveness and Injectability | 0 | 0.576606 | 0.075359 | 否 |
| P08 | Transient chirality in the gelation of adhesive spinner monolayers | 1 | 0.442727 | 0.016181 | 否 |
| P09 | Sequence-Regulated Adhesion of Poly(diethyl glycolide- alt -β-butyrolactone) Synthesized via Enantiomorphic Site-Assisted Stereospecific Alternating Copolymerization | 2 | 0.717276 | -0.016006 | 是 |
| P10 | Confined Chiral Center Stacking Induced Twisted Silica Nanoribbons for Tumor Cell Proliferation Regulation | 1 | 0.531635 | 0.046807 | 否 |
| P11 | pH-Sensitive Release of Functionalized Chiral Carbon Dots from PLGA Coatings on Titanium Alloys for Biomedical Applications | 1 | 0.429492 | 0.003552 | 否 |
| P12 | Chiral Engineered Biomaterials: New Frontiers in Cellular Fate Regulation for Regenerative Medicine | 1 | 0.484646 | 0.011767 | 否 |


## 8. 收敛日志

| 迭代 | 质心位移 | 空簇数 | 各簇成员数 |
|---|---|---|---|
| 1 | 2.53016 | 0 | 4, 6, 2 |
| 2 | 0 | 0 | 4, 6, 2 |


## 9. 簇规模分布与离群点

| 项 | 值 |
|---|---|
| 各簇规模 | 4, 6, 2 |
| 最小簇 | 2 |
| 最大簇 | 6 |
| 均值 | 4 |
| 总体标准差 | 1.63299 |
| 空簇数 | 0 |
| 均衡比 | 0.333333 |
| 离群点数 | 2 |

- 离群文献：P06, P09

## 10. 验收断言（基于产物内容的复核）

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| document_count_meets_minimum | 是 | 文献数 12，要求 >= 6 | 020_clusters.json |
| every_document_assigned_to_a_cluster | 是 | 分配数 12/12，簇 id 均在 [0,3) | 020_assignments.csv |
| all_clusters_nonempty | 是 | 簇数 3，各簇规模 [4, 6, 2] | 020_clusters.json |
| cluster_labels_readable | 是 | 每个簇均有自动标签与关键词 | 020_clusters.json |
| every_cluster_has_representatives | 是 | 各簇代表文献数 [2, 2, 2] | 020_clusters.json |
| representatives_are_cluster_members | 是 | 代表文献均来自本簇成员（近质心规则） | 020_clusters.json |
| kmeans_converged_within_budget | 是 | 收敛=True，迭代 2/100，末次位移 0.0 | 020_verification.json |
| silhouette_within_valid_range | 是 | 平均轮廓 0.022301，逐样本均在 [-1,1] | 020_metrics.json |
| cosine_matrix_recomputable_and_symmetric | 是 | N×N 余弦矩阵对称、对角为 1、与向量点积一致 | 020_metrics.json |
| tfidf_vectors_unit_normalized | 是 | 12 个向量模长为 1 | 020_clusters.json |
| kmeans_deterministic_replay | 是 | 固定种子复跑标签与迭代数一致 | 020_verification.json |
| cluster_keywords_sorted_desc | 是 | 各簇关键词按 TF-IDF 权重降序 | 020_clusters.json |
| cluster_size_distribution_sums_to_docs | 是 | 分布总计 12 应等于文献数 12 | 020_metrics.json |
| assignment_csv_row_count_matches | 是 | CSV 行数 12 应等于文献数 12 | 020_assignments.csv |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 020_clusters.json |
| outlier_flags_are_boolean | 是 | 离群点 2 个，标记均为布尔 | 020_assignments.csv |
| centroid_similarities_bounded | 是 | 各文献到质心余弦均在 [-1,1] | 020_assignments.csv |
| markdown_contains_all_cluster_labels | 是 | Markdown 报告包含全部簇自动标签 | 020_clusters.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 020_clusters.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 020_clusters.md |
| module_self_test_all_passed | 是 | 内嵌自测 111/111 通过 | 020_self_test.json |


---

本报告仅记录算法级聚类与可解释性结果；`data_origin` 与材料声明标明输入性质。自动标签、离群判定与问题×方法矩阵均需领域研究者复核后方可用于研究结论。
