# 020 literature_clustering · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 020/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 按问题类型和方法类型聚类 |
| 输入 | 019 提取表 |
| 输出 | 聚类图谱（问题×方法矩阵） |
| 产物路径 | outputs/020_clusters.md |
| 验收标准 | 每篇归入至少一个簇；簇名可被领域外读者理解 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`020_literature_clustering/s020_literature_clustering.py`
- 是否需人工参与：`否`
- 独立自测：`python 020_literature_clustering/s020_literature_clustering.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:01+00:00 |
| 结束(UTC) | 2026-12-27T05:01:01+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 文献、元数据与聚类参数均来自输入材料；程序只做分词、向量化、确定性聚类与可解释性计算，不代写研究结论或人工命名簇 |

## 4. 验收断言逐条结果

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
| main_artifact_exists | 是 | 主产物 020_clusters.md 存在 | 020_literature_clustering/outputs/020_clusters.md |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 21 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_019'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 020_assignments.csv | 3795 | 0d8cff241088ffb8bd4673940ed7c9514f85799bd3fbc45dcc8e7ca2f32222e1 |
| 020_assignments.jsonl | 5547 | e4b6bd2466723c9efa7d12eebb3f21365cb548362358af641cff122cbafad59d |
| 020_clusters.json | 70242 | 51c00a3dec41e5debba73c507426df9f851cf1e95e77a17b0895be150f952f7d |
| 020_clusters.md | 10368 | 159a4a9dc15801a3659c327fa5eee336d4d8127607f3690ccc836f0ccef82c0d |
| 020_metrics.json | 1602 | 6ffbaf12676a1a202b3d676bf579d730fdbc770c78e0437da2e1753491c7ee19 |
| 020_self_test.json | 19215 | 2fda4229cb60189f283635ec262bc9a5e8c4819276ece7d3c2b00b76c2acffa5 |
| 020_verification.json | 1584 | 4b9c8fca55212697cb9feda38bfa81d4d8365af30e106025fc0f70f8ee92433d |
| _manifest.json | 1527 | cf569e044a8711d7e5c061961c31bf1ac59a3d93a191f6a39d5628e6936c5422 |
| _result.json | 6448 | 02d815f8a146890400407abd1941ff4a02b02672f8d1534b93938eb53cf193b1 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| cluster_count | 3 |
| cluster_size_balance | 0.333333 |
| converged | True |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "020_input", "origin": "RESEARCHER_INPUT", "path": "inputs/020_input.json", "rows": 1, "sha256": "9ac8e3e8e890f5dcbe3dcc0a8b79d14a35cfb5271b606e90c315023cdc47f344"}, {"name": "upstream_019", "origin": "UPSTREAM_STEP_019", "path": "019_structured_extraction/outputs/019_extractions.json", "rows": 1, "sha256": "f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8"}] |
| document_count | 12 |
| empty_cluster_repairs | 0 |
| empty_clusters_final | 0 |
| iterations | 2 |
| mode | real |
| outlier_count | 2 |
| self_test_passed | 111 |
| self_test_total | 111 |
| silhouette_mean | 0.022301 |
| silhouette_min | -0.016006 |
| upstream_sources | ["step_019_structured_extraction"] |
| vocabulary_size | 766 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 020_input | inputs/020_input.json | RESEARCHER_INPUT | 9ac8e3e8e890f5dcbe3dcc0a8b79d14a35cfb5271b606e90c315023cdc47f344 |
| upstream_019 | 019_structured_extraction/outputs/019_extractions.json | UPSTREAM_STEP_019 | f11be6107ef75c87a60a5fdad2cbf13b84da2c3f6f57d198724f927fe18a92c8 |

## 8. 复现命令

```bash
python -m research_agent run 20 --selftest
python 020_literature_clustering/s020_literature_clustering.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
