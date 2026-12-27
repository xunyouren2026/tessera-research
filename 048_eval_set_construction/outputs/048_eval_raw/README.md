# 步骤 048 · 评估集构建记录（未标注）

> 本文件由程序依据本次真实运行产物生成；不手写研究结论。

- 数据血缘：16 条目标中实际入选 16 条
- 规范化哈希（canonical_sha256）：`f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885`
- 重建逐字节一致：是

## 1. 三类配额（分层最大余数分配，守恒）

| 类别 | 权重 | 分配配额 | 净候选数 | 实际入选 |
|---|---|---|---|---|
| typical | 5 | 8 | 11 | 8 |
| boundary | 3 | 5 | 8 | 5 |
| adversarial | 2 | 3 | 6 | 3 |

配额之和 = 16，目标总数 = 16，守恒 = 是。

## 2. 与训练数据无泄漏

- 训练语料指纹数：25
- 构建期显式拦截：2 条
- 样本去重移除：2 条
- 最终交集大小：0

| 被拦截样本 | 命中训练 | 命中度量 | 编辑相似度 | Jaro-Winkler | token Jaccard |
|---|---|---|---|---|---|
| c027 | train_0001 | norm_fingerprint;edit_similarity;jaro_winkler;token_fingerprint | 1 | 1 | 1 |
| c028 | train_0001 | edit_similarity;jaro_winkler | 0.975 | 0.99 | 0.7143 |


## 3. 构建可复现登记

| 字段 | 值 |
|---|---|
| 源码 SHA-256 | 313370a00212e0cd6c46775d6001d6fab96d82d93f3662b8dc3f9bf80d3ff2f8 |
| 首次哈希 | f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885 |
| 重建哈希 | f75aba079797f6340ca28b6a4ecf04513e12950df1a298fcd7750863f03fa885 |
| 规范字节长度 | 11754 |
| 固定种子 | 48048 |
| 输入来源数 | 3 |


## 4. 逐条样本（前 8 条摘要）

| ID | 类别 | 判定规则 | 来源 ID | 来源定位 | 难度 |
|---|---|---|---|---|---|
| c001 | typical | R_TYPICAL_DEFAULT | SRC-A | pool:index=1;field=text | 0.18 |
| c002 | typical | R_TYPICAL_DEFAULT | SRC-A | pool:index=2;field=text | 0.22 |
| c004 | typical | R_TYPICAL_DEFAULT | SRC-B | pool:index=4;field=text | 0.31 |
| c005 | typical | R_TYPICAL_DEFAULT | SRC-B | pool:index=5;field=text | 0.2 |
| c006 | typical | R_TYPICAL_DEFAULT | SRC-B | pool:index=6;field=text | 0.35 |
| c007 | typical | R_TYPICAL_DEFAULT | SRC-C | pool:index=7;field=text | 0.29 |
| c008 | typical | R_TYPICAL_DEFAULT | SRC-C | pool:index=8;field=text | 0.24 |
| c011 | typical | R_TYPICAL_DEFAULT | SRC-D | pool:index=11;field=text | 0.3 |


> 完整逐条样本见 samples.jsonl 与 samples.csv；schema 见 schema.json。
