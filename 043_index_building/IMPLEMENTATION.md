# 043 index_building · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 043/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 构建检索/索引（关键词+向量） |
| 输入 | 042 |
| 输出 | 索引产物 + 构建参数 |
| 产物路径 | outputs/043_index/ |
| 验收标准 | 索引可复现（参数+版本登记）；抽样查询验证可用 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`043_index_building/s043_index_building.py`
- 是否需人工参与：`否`
- 独立自测：`python 043_index_building/s043_index_building.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T05:40:59+00:00 |
| 结束(UTC) | 2026-12-27T05:41:00+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 文档集、参数、抽样查询与预期命中均来自输入材料；程序只做索引构建、BM25 打分、可复现性比对与抽样验证，不代写研究内容 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| postings_json_exists | 是 | 倒排索引主文件 043_index/postings.json 存在 | 043_index/postings.json |
| index_json_present | 是 | 目录型产物含 _index.json | 043_index/_index.json |
| index_lists_min_files | 是 | _index.json 登记 8 个文件（要求 >= 2） | 043_index/_index.json |
| index_sha256_fields_valid | 是 | 每个登记文件均含合法 SHA-256 | 043_index/_index.json |
| index_sha256_all_match | 是 | 逐文件重算 SHA-256 与登记值一致 | 043_index/_index.json |
| term_count_consistent | 是 | postings=274 statistics=274 lexicon=274 | 043_index/index_statistics.json |
| statistics_conservation_ok | 是 | 守恒校验 True；postings_total=443 position_sum=501 | 043_index/index_statistics.json |
| document_count_consistent | 是 | csv=18 input=18 statistics=18 | 043_index/doc_stats.csv |
| avgdl_recomputable | 是 | 复算 avgdl=27.833333 登记=27.833333 | 043_index/index_statistics.json |
| idf_all_positive | 是 | 词项 274 个，IDF 均为正 | 043_index/lexicon.jsonl |
| bm25_score_recomputable | 是 | 查询 q1 top 文档 复算分数差 3.74e-13 | 043_index/query_validation.jsonl |
| rebuild_byte_identical | 是 | canonical=33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b same=True shuffled=True | 043_index/reproducibility.json |
| build_params_registered | 是 | 参数 + 分词器版本 + 源码/语料 SHA-256 均已登记 | 043_index/build_params.json |
| sampled_query_expected_hit | 是 | 命中预期文档的查询 9/10 条 | 043_verification.json |
| query_log_complete | 是 | 查询日志 10 条 / 抽样查询 10 条 | 043_index/query_validation.jsonl |
| ranking_deterministic | 是 | 所有查询结果按分数降序、同分按文档 id 稳定排序 | 043_index/query_validation.jsonl |
| boolean_and_or_not_exercised | 是 | 已执行操作符 ['AND', 'NOT', 'OR', 'TERM'] | 043_index/query_validation.jsonl |
| query_coverage_recorded | 是 | 10 条查询覆盖度均在 [0,1] | 043_index/query_validation.jsonl |
| module_self_test_all_passed | 是 | 内嵌自测 95/95 通过 | 043_self_test.json |
| readme_declares_acceptance | 是 | README 回写验收标准与数据来源标记 | 043_index/README.md |
| main_artifact_exists | 是 | 主产物 043_index 存在 | 043_index_building/outputs/043_index |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 9 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_042'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 043_index/_index.json | 1502 | b97ca98ca5aecbf1286507672d9ffbb51808901763e581527d2817f238fa6f64 |
| 043_index/build_params.json | 1010 | efc10fe1b0fb652c5e7e7009d35439d13da28796b9892aafbc6380be4f0e1bde |
| 043_index/doc_stats.csv | 542 | 3db89ccd186aff797782d0e4b3cca5ce214d00e3b66238d3acf61eacef82abb0 |
| 043_index/index_statistics.json | 332 | bf728d76c7360e639d0db4d3b4024223a3f6716a1056e13a1fd52640b7b67551 |
| 043_index/lexicon.jsonl | 23612 | c3f9a380b143a8ba8ea0ad3fd819240eb53949d50bf444141326deee7a6f7565 |
| 043_index/postings.json | 95806 | e81dcf6698fd1fb0ecf71cc0971cd56e9ec9c7c7a8450408a34672b6d0a6e676 |
| 043_index/query_validation.jsonl | 5877 | 9d36cc1ee5b0dbe8ef7b2817abb341731bf6d231ef3e916a9992a461b867de31 |
| 043_index/README.md | 4680 | 10d5ceb3b7a051e0b51a8ee07d2b46e0ffea5b29256fd4e679973d848c271aa1 |
| 043_index/reproducibility.json | 1796 | 696dc1cc70cb4017358e9903d4de965cb50ddc95a6228ce8c3045ca517602f33 |
| 043_self_test.json | 14232 | 29148cb4626da2a5637eca6d9a42d582dcccacaf38f6457e45bccd4e68f652c2 |
| 043_verification.json | 3259 | 482f561f54958e897d717dc3890f026e90fa579385098dfa89a72f129a8796b9 |
| _manifest.json | 2419 | 97be3a0b843586414273732331abbe99e1c608c4667cc9de895479ec97dee160 |
| _result.json | 6817 | eec946523c6d5aa79e0fc74e66bafc99e29dfe14a7327773358933b74ba23298 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| average_document_length | 27.833333 |
| bm25_b | 0.75 |
| bm25_k1 | 1.5 |
| canonical_index_sha256 | 33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b |
| conservation_ok | True |
| data_origin | RESEARCHER_INPUT |
| data_origins | [{"name": "043_input", "origin": "RESEARCHER_INPUT", "path": "inputs/043_input.json", "rows": 1, "sha256": "458b5057b5229c30c58ab025bfff224248e5e73863a5e20ded8cff2b51afd098"}, {"name": "upstream_042", "origin": "UPSTREAM_STEP_042", "path": "042_rule_correction/outputs/042_structured_v2", "rows": 15, "sha256": "87d55f069d752b321eec345f52b4226a3298de63dd84029c845b5b1c169aa214"}] |
| document_count | 18 |
| idf_smoothing | lucene |
| mode | real |
| postings_total | 443 |
| queries_hitting_expected | 9 |
| rebuild_all_identical | True |
| sampled_query_count | 10 |
| self_test_passed | 95 |
| self_test_total | 95 |
| term_count | 274 |
| tokenizer_version | tok-1.0-cjk-char-latin-word |
| upstream_042_available | True |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 043_input | inputs/043_input.json | RESEARCHER_INPUT | 458b5057b5229c30c58ab025bfff224248e5e73863a5e20ded8cff2b51afd098 |
| upstream_042 | 042_rule_correction/outputs/042_structured_v2 | UPSTREAM_STEP_042 | 87d55f069d752b321eec345f52b4226a3298de63dd84029c845b5b1c169aa214 |

## 8. 复现命令

```bash
python -m research_agent run 43 --selftest
python 043_index_building/s043_index_building.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
