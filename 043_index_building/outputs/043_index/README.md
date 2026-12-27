# 043 倒排索引与 BM25 检索 · 构建记录

- 步骤：043/100 · index_building
- 职责：构建检索/索引（关键词+向量）
- 验收标准：索引可复现（参数+版本登记）；抽样查询验证可用
- 主产物目录：outputs/043_index/（目录型产物）
- 分词器版本：tok-1.0-cjk-char-latin-word
- BM25 公式版本：bm25-okapi-smoothed-idf-1.0
- 索引格式版本：inverted-index-postings-1.0
- 数据来源：RESEARCHER_INPUT

## 1. 构建参数与版本登记

| 参数 | 值 |
|---|---|
| k1 | 1.5 |
| b | 0.75 |
| idf_smoothing | lucene |
| remove_stopwords | True |
| lowercase | True |
| seed | 20261118 |
| tokenizer_version | tok-1.0-cjk-char-latin-word |
| bm25_formula_version | bm25-okapi-smoothed-idf-1.0 |
| source_sha256 | cf88e01e952c1ac3c56b10216786144b4d87f18840a03ea66227908b4c82321c |
| corpus_sha256 | 028318ee76ef15bb37aed1e6c3a01ee07965f74512710add7ff4d1c88d4f9fa2 |

## 2. 索引统计与守恒

| 指标 | 值 |
|---|---|
| document_count | 18 |
| term_count | 274 |
| postings_total | 443 |
| collection_frequency_sum | 501 |
| position_sum | 501 |
| total_indexed_length | 501 |
| average_document_length | 27.8333 |
| conservation_ok | True |

## 3. 可复现性（固定种子逐字节重建比对）

| 指标 | 值 |
|---|---|
| seed | 20261118 |
| canonical_index_sha256 | 33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b |
| rebuild_same_order_sha256 | 33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b |
| rebuild_shuffled_order_sha256 | 33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b |
| canonical_byte_length | 53162 |
| same_order_identical | True |
| shuffled_order_identical | True |
| all_identical | True |

## 4. 抽样查询验证（top-k 文档与分数）

| 查询 | 查询式 | 候选数 | 覆盖度 | 命中预期 | top-k（文档(分数)） |
|---|---|---|---|---|---|
| q1 | 手 AND 粘 | 7 | 1 | True | C021-c01(2.0395), C024-C1(1.7729), C024-Q1(1.7041), C021-c04(1.3294), C037-3.1(1.0952) |
| q2 | 粘 OR 附 | 10 | 1 | True | C021-c01(2.6749), C024-C3(2.498), C021-c03(1.8887), C024-C1(1.619), C024-X1(1.4167) |
| q3 | 手 AND NOT 左 | 7 | 1 | True | C024-C1(1.249), C024-Q1(1.2085), C021-c01(1.174), C021-c02(0.9043), C024-X1(0.6218) |
| q4 | 向 AND 强 | 6 | 1 | True | C021-c05(1.7434), C021-c04(1.4484), C024-C3(1.4265), C024-X1(1.1769), C037-3.3(0.9608) |
| q5 | chirality AND adhesion | 1 | 1 | True | REF-P01(6.0828) |
| q6 | adhesion OR adhesiveness | 2 | 1 | True | REF-P01(3.6505), REF-P07(3.5676) |
| q7 | chirality AND NOT adhesion | 2 | 1 | True | REF-P08(2.6146), REF-P02(2.2254) |
| q8 | gelation AND spinner | 1 | 1 | True | REF-P08(7.8484) |
| q9 | supramolecular AND helicity | 1 | 1 | True | REF-P02(6.008) |
| q10 | nonexistenttermxyz | 0 | 0 | True | （无命中） |

## 5. 验收断言逐条结果

| 断言 | 通过 | 依据 |
|---|---|---|
| postings_json_exists | 是 | 倒排索引主文件 043_index/postings.json 存在 |
| index_json_present | 是 | 目录型产物含 _index.json |
| index_lists_min_files | 是 | _index.json 登记 8 个文件（要求 >= 2） |
| index_sha256_fields_valid | 是 | 每个登记文件均含合法 SHA-256 |
| index_sha256_all_match | 否 | 存在 SHA-256 不一致的文件 |
| term_count_consistent | 是 | postings=274 statistics=274 lexicon=274 |
| statistics_conservation_ok | 是 | 守恒校验 True；postings_total=443 position_sum=501 |
| document_count_consistent | 是 | csv=18 input=18 statistics=18 |
| avgdl_recomputable | 是 | 复算 avgdl=27.833333 登记=27.833333 |
| idf_all_positive | 是 | 词项 274 个，IDF 均为正 |
| bm25_score_recomputable | 是 | 查询 q1 top 文档 复算分数差 3.74e-13 |
| rebuild_byte_identical | 是 | canonical=33fb8754d99274b27ef98b04c3ac08f47f7687026604e2b5941ea427c0fb325b same=True shuffled=True |
| build_params_registered | 是 | 参数 + 分词器版本 + 源码/语料 SHA-256 均已登记 |
| sampled_query_expected_hit | 是 | 命中预期文档的查询 9/10 条 |
| query_log_complete | 是 | 查询日志 10 条 / 抽样查询 10 条 |
| ranking_deterministic | 是 | 所有查询结果按分数降序、同分按文档 id 稳定排序 |
| boolean_and_or_not_exercised | 是 | 已执行操作符 ['AND', 'NOT', 'OR', 'TERM'] |
| query_coverage_recorded | 是 | 10 条查询覆盖度均在 [0,1] |
| module_self_test_all_passed | 是 | 内嵌自测 95/95 通过 |
| readme_declares_acceptance | 是 | README 回写验收标准与数据来源标记 |


> 自检（selftest）模式的材料标注为 SYNTHETIC，产物不是科研证据；真实模式要求 inputs/ 中由研究者录入的材料。
