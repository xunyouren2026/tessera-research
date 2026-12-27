# 金标准标注集（步骤 51 · gold_standard）

> 本文件由程序依据录入的两方标注与人工裁决确定性生成；程序不代写研究判定，不代替人工裁决。

## 1. 冻结与版本

| 项目 | 值 |
|---|---|
| 语义化版本 | 1.0.1 |
| 版本标识 | gold-standard-1.0.1 |
| 冻结时间戳(UTC) | 2026-12-27T04:27:24+00:00 |
| 冻结指纹(SHA-256) | 9788bc6e449180433aeefabb884fb6b2b43ee464c1314c068e425ca8a3512633 |
| 指纹算法 | sha256/canonical-json/gold-records |
| 数据来源 | SYNTHETIC_SELFTEST |
| 验收标准 | 每条分歧有裁决理由；金标准冻结并打版本 |


## 2. 逐样本覆盖度与裁决统计

| 指标 | 值 |
|---|---|
| 输入样本数 | 12 |
| 金标准条目数 | 12 |
| 一致样本数 | 4 |
| 分歧样本数 | 8 |
| 已闭环裁决数 | 8 |
| 分歧解决率 | 1.0000 |
| 两方一致率 | 0.3333 |
| 覆盖度 | 1.0000 |
| 裁决理由长度 p50 | 89.5 |
| 裁决理由长度 p90 | 108.3 |


## 3. 标签关系分类分布

| 关系分类 | 条目数 |
|---|---|
| adopt_a | 2 |
| adopt_b | 4 |
| agreement | 4 |
| third_label | 2 |


## 4. 金标准条目（逐样本）

| sample_id | label_a | label_b | gold_label | source | relation | n_votes | majority_label | majority_is_tie | weighted_label | weighted_is_tie | adjudication_ref |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S001 | relevant | relevant | relevant | agreement | agreement | 2 | relevant | False | relevant | False |  |
| S002 | irrelevant | irrelevant | irrelevant | agreement | agreement | 3 | irrelevant | False | irrelevant | False |  |
| S003 | partial | partial | partial | agreement | agreement | 2 | partial | False | partial | False |  |
| S004 | relevant | relevant | relevant | agreement | agreement | 4 | relevant | False | relevant | False |  |
| S005 | relevant | irrelevant | relevant | adjudication | adopt_a | 3 | relevant | False | relevant | False | S005 |
| S006 | relevant | partial | partial | adjudication | adopt_b | 4 | partial | False | partial | False | S006 |
| S007 | relevant | irrelevant | undecidable | adjudication | third_label | 2 | (tie) | True | (tie) | True | S007 |
| S008 | irrelevant | relevant | relevant | adjudication | adopt_b | 3 | relevant | False | relevant | False | S008 |
| S009 | partial | relevant | relevant | adjudication | adopt_b | 3 | relevant | False | relevant | False | S009 |
| S010 | relevant | irrelevant | irrelevant | adjudication | adopt_b | 4 | (tie) | True | relevant | False | S010 |
| S011 | partial | undecidable | partial | adjudication | adopt_a | 4 | (tie) | True | partial | False | S011 |
| S012 | relevant | partial | irrelevant | adjudication | third_label | 5 | relevant | False | relevant | False | S012 |


## 5. 分歧裁决逐条闭环

| 样本 ID | 裁决标签 | 关系分类 | 理由长度 | 依据规则存在 | 裁决人 | 有效日期 | 硬四项 | 闭环状态 |
|---|---|---|---|---|---|---|---|---|
| S005 | relevant | adopt_a | 109 | True | True | True | True | closed |
| S006 | partial | adopt_b | 86 | True | True | True | True | closed |
| S007 | undecidable | third_label | 89 | True | True | True | True | closed |
| S008 | relevant | adopt_b | 90 | True | True | True | True | closed |
| S009 | relevant | adopt_b | 83 | True | True | True | True | closed |
| S010 | irrelevant | adopt_b | 97 | True | True | True | True | closed |
| S011 | partial | adopt_a | 78 | True | True | True | True | closed |
| S012 | irrelevant | third_label | 108 | True | True | True | True | closed |


## 6. 多数投票 / 加权投票对照（不代替人工裁决）

| sample_id | gold_label | majority_label | majority_is_tie | weighted_label | weighted_is_tie | majority_matches_gold | weighted_matches_gold |
|---|---|---|---|---|---|---|---|
| S001 | relevant | relevant | False | relevant | False | True | True |
| S002 | irrelevant | irrelevant | False | irrelevant | False | True | True |
| S003 | partial | partial | False | partial | False | True | True |
| S004 | relevant | relevant | False | relevant | False | True | True |
| S005 | relevant | relevant | False | relevant | False | True | True |
| S006 | partial | partial | False | partial | False | True | True |
| S007 | undecidable |  | True |  | True | False | False |
| S008 | relevant | relevant | False | relevant | False | True | True |
| S009 | relevant | relevant | False | relevant | False | True | True |
| S010 | irrelevant |  | True | relevant | False | False | False |
| S011 | partial |  | True | partial | False | False | True |
| S012 | irrelevant | relevant | False | relevant | False | False | False |


> 投票仅作对照记录：平局不给自动标签，金标准标签始终来自人工裁决或两方一致标签。

## 7. 版本变更日志

| 序号 | 版本 | 变更类型 | 时间戳 | 新指纹 |
|---|---|---|---|---|
| 1 | 1.0.0 | initial_freeze | 2026-11-10T08:00:00+00:00 | 0000000000000000000000000000000000000000000000000000000000000000 |
| 2 | 1.0.1 | content_revision | 2026-12-27T04:27:24+00:00 | 9788bc6e449180433aeefabb884fb6b2b43ee464c1314c068e425ca8a3512633 |


## 8. 冻结完整性与变更检测

| 检查 | 值 |
|---|---|
| 冻结指纹 == 磁盘重算指纹 | True |
| 当前集违规判定 | False |
| 重算指纹 | 9788bc6e449180433aeefabb884fb6b2b43ee464c1314c068e425ca8a3512633 |


| 探针 | 检测到违规 | 指纹发生变化 |
|---|---|---|
| label_edit | True | True |
| record_drop | True | True |
| record_add | True | True |
| unchanged_control | False | False |

