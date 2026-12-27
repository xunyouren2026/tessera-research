# 021 consensus_identification · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 021/100 |
| 阶段 | 阶段二：系统性文献综述（013-025） |
| 职责 | 识别 3-5 条领域共识 |
| 输入 | 020 聚类 |
| 输出 | 共识清单（各附 >=2 篇支撑） |
| 产物路径 | outputs/021_consensus.md |
| 验收标准 | 每条共识有独立文献支撑；注明支撑强度（一致/多数） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`021_consensus_identification/s021_consensus_identification.py`
- 是否需人工参与：`否`
- 独立自测：`python 021_consensus_identification/s021_consensus_identification.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:01:01+00:00 |
| 结束(UTC) | 2026-12-27T05:01:01+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 共识识别完成；支撑强度为证据分布度量，证据不足不判共识，程序不代写研究结论。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| claim_count_in_3_5 | 是 | 候选主张数 5（规格要求识别 3-5 条） | 021_consensus.json |
| tristate_partition_complete | 是 | 状态合法=True，三态计数和=5/主张数=5 | 021_consensus.json |
| consensus_count_meets_min | 是 | 共识态条数 3（要求 >= 3） | 021_consensus.json |
| every_consensus_has_support_count | 是 | 每条共识支撑文献数 >= 2；实际 [3, 3, 2] | 021_consensus.json |
| every_consensus_has_counterexample_record | 是 | 每条共识均显式记录反例（计数=列表长度=反对证据数） | 021_consensus.json |
| every_consensus_has_strength | 是 | 共识支撑强度 ['agreement', 'majority', 'agreement'] | 021_consensus.json |
| insufficient_never_labeled_consensus | 是 | 证据不足主张 2 条，均未判为共识且充分性为否 | 021_consensus.json |
| no_forced_consensus | 是 | 全部共识满足支持比例>=0.60、反例比例<=0.50 与决定性证据门槛 | 021_verification.json |
| ratio_and_entropy_bounds | 是 | 全部主张的支持比例/反例比例/归一化熵 ∈ [0,1]，Shannon 熵 >= 0 | 021_consensus.json |
| fingerprints_unique_and_valid | 是 | 5/5 个唯一合法指纹 | 021_verification.json |
| bipartite_edges_match_csv | 是 | 边数=14，唯一关系=14，CSV 明细行=14（三者应相等） | 021_support_detail.csv |
| graph_node_count_consistent | 是 | 主张节点=5/5，文献节点=9 | 021_consensus.json |
| main_markdown_complete | 是 | Markdown 含全部 cid、支撑强度、反例记录与验收标准回写 | 021_consensus.md |
| structured_json_roundtrip | 是 | 产物 JSON 可重建为 ConsensusReport 且 to_dict 往返一致 | 021_consensus.json |
| module_self_test_all_passed | 是 | 内嵌自测 102/102 通过 | 021_self_test.json |
| all_rendered_formats_nonempty | 是 | 6 类辅助产物存在且非空：6/6 | 021_verification.json |
| verification_payload_consistent | 是 | 核验记录的主张数/三态汇总/判定不变量与产物一致 | 021_verification.json |
| main_artifact_exists | 是 | 主产物 021_consensus.md 存在 | 021_consensus_identification/outputs/021_consensus.md |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 17 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_020'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 021_bipartite.dot | 1881 | e4987b7b446b6d5ac646635e0b0549693403e457412a8205ff2416720dd1b6a2 |
| 021_bipartite_edges.jsonl | 1460 | b855fe670f88d1ffe428c31b8edfdc6759dc5cc9f58bc396e14905d1bce03bc0 |
| 021_consensus.json | 19340 | 5019a5dd75c4ee62bc3028c5b2d3db776244279404de7b7d96a1c5c270ac1764 |
| 021_consensus.md | 7629 | f3540520d599586af3385bdc243f54aa26eb3dbd969df64d7880d31591cfde24 |
| 021_self_test.json | 31529 | 1734013b7d64536aaa767c763abb36e8d3c726b1da97d83b3b1e5f0918bc01d9 |
| 021_summary.txt | 942 | b2135bde895645b3dba9c9c21fefa2615a50fd88bdcccd97b7fbe055a313cb53 |
| 021_support_detail.csv | 3562 | 29af5aaddeb7fb9efd03f06246946602a96a7232ed021fc4329a65dcdd8f5a0d |
| 021_verification.json | 1961 | 8b4b641ba93787193c79b3bbcd7180c610128082df8223d9dd185fcaaee5e6ce |
| _manifest.json | 1738 | 1119f20b4746498812ba5b366b1be7adb956d040e1f54325e5c6566f7101058f |
| _result.json | 5999 | 4cf986634536589c1c8055b698e5b885133c60327558fb55129e922a755c9832 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bipartite_edges | 14 |
| claim_count | 5 |
| consensus_count | 3 |
| counterexample_total | 4 |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "021_input", "origin": "RESEARCHER_INPUT", "path": "inputs/021_input.json", "rows": 1, "sha256": "276130c845a4aabc4756a62c7695b114d2d119ceec010c0c21303d389184e5b6"}, {"name": "upstream_020", "origin": "UPSTREAM_STEP_020", "path": "020_literature_clustering/outputs/020_clusters.md", "rows": 1, "sha256": "ca96af4b6e16f1b4e0f74598ccb05caaca92b222698067cb04610d8ee1f45fee"}] |
| duplicates_removed | 0 |
| entropy_max | 0.811278 |
| mode | real |
| near_duplicate_clusters | 0 |
| self_test_passed | 102 |
| self_test_total | 102 |
| strengths | ["agreement", "majority", "minority"] |
| tristate_summary | {"consensus": 3, "insufficient_evidence": 2, "non_consensus": 0} |
| upstream_020 | present |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 021_input | inputs/021_input.json | RESEARCHER_INPUT | 276130c845a4aabc4756a62c7695b114d2d119ceec010c0c21303d389184e5b6 |
| upstream_020 | 020_literature_clustering/outputs/020_clusters.md | UPSTREAM_STEP_020 | ca96af4b6e16f1b4e0f74598ccb05caaca92b222698067cb04610d8ee1f45fee |

## 8. 复现命令

```bash
python -m research_agent run 21 --selftest
python 021_consensus_identification/s021_consensus_identification.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
