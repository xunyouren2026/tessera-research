# 062 failure_case_library · 失败案例库

> 本报告由步骤程序按本次真实产物渲染；不含任何研究结论性文字。

## 1. 规格

| 字段 | 值 |
|---|---|
| 职责 | 记录所有失败案例 |
| 输入 | 057-061 |
| 输出 | 失败案例库 |
| 产物 | outputs/062_failure_cases.jsonl |
| 验收标准 | 失败案例只增不减；每条含输入/期望/实际/环境引用 |
| 主产物 | 062_failure_cases.jsonl |

## 2. 四要素校验口径

四要素为 input_snapshot / expected / actual / env_ref；缺一即判不合格。环境引用必须解析到输入的环境登记，悬空引用同样判不合格。不合格候选不进入主库，仅在 `062_rejected_cases.json` 中登记原因。

## 3. 环境登记

| env_id | os | runtime | python | seed | digest(12) |
|---|---|---|---|---|---|
| ENV-057-A | Windows-10-Education | CPython-3.13 | 3.13.14 | 20261115 | 43eb74f74e78 |
| ENV-059-B | Linux-5.15 | CPython-3.13 | 3.13.14 | 20261115 | 913e45553f67 |
| ENV-061-C | Windows-10-Education | CPython-3.13 | 3.13.14 | 20261117 | 8360dc67ada6 |


## 4. 入库案例

| seq | case_id | env_ref | src | category | severity | hash(12) |
|---|---|---|---|---|---|---|
| 1 | FC-0001 | ENV-057-A | 57 | data_missing | high | 1ec7488ea1f5 |
| 2 | FC-0002 | ENV-057-A | 57 | timeout | medium | ef9847c890a0 |
| 3 | FC-0003 | ENV-059-B | 59 | numeric_divergence | critical | 7786d76c90a4 |
| 4 | FC-0004 | ENV-059-B | 59 | assertion_mismatch | low | f678e46bed16 |
| 5 | FC-0005 | ENV-061-C | 61 | io_error | high | 0c5cd90e2ee3 |
| 6 | FC-0006 | ENV-061-C | 60 | config_error | medium | d3cc988d8ef9 |
| 7 | FC-0007 | ENV-057-A | 58 | crash | critical | 0e0f1b46a2d6 |
| 8 | FC-0009 | ENV-057-A | 57 | timeout | medium | 606c5cf898e2 |


## 5. 分类分布

| severity | count |
|---|---|
| critical | 2 |
| high | 2 |
| low | 1 |
| medium | 3 |

| category | count |
|---|---|
| assertion_mismatch | 1 |
| config_error | 1 |
| crash | 1 |
| data_missing | 1 |
| dependency_error | 0 |
| io_error | 1 |
| numeric_divergence | 1 |
| timeout | 2 |

| source_step | count |
|---|---|
| 57 | 3 |
| 58 | 1 |
| 59 | 2 |
| 60 | 1 |
| 61 | 1 |


## 6. 哈希链

| 字段 | 值 |
|---|---|
| 行数 | 8 |
| 全部有效 | True |
| 断链索引 | [] |
| 头哈希前驱 | 0000000000000000 |
| 尾哈希 | 606c5cf898e2d941 |
| record_hash 口径 | SHA256(规范 JSON: seq + prev_hash + core) |


## 7. 近似聚类

| cluster | size | representative | members | max_sim |
|---|---|---|---|---|
| 1 | 1 | FC-0001 | FC-0001 | 0.000000 |
| 2 | 2 | FC-0002 | FC-0002, FC-0009 | 0.962963 |
| 3 | 1 | FC-0003 | FC-0003 | 0.000000 |
| 4 | 1 | FC-0004 | FC-0004 | 0.000000 |
| 5 | 1 | FC-0005 | FC-0005 | 0.000000 |
| 6 | 1 | FC-0006 | FC-0006 | 0.000000 |
| 7 | 1 | FC-0007 | FC-0007 | 0.000000 |


## 8. 只增不减与幂等证明

| 指标 | 第一次 | 第二次 |
|---|---|---|
| 追加前行数 | 8 | 8 |
| 追加后行数 | 8 | 8 |
| 本次追加 | 0 | 0 |
| 指纹判重跳过 | 9 | 9 |
| 追加前字节 | 5745 | 5745 |
| 追加后字节 | 5745 | 5745 |
| 历史行字节不变 | True | True |
| 计数单调不减 | True | True |


第二次追加 appended_count = 0，主产物字节不变 = True，整体幂等 = True。

## 9. 不合格候选

| case_id | issues |
|---|---|
| FC-0901 | missing_expected |
| FC-0902 | dangling_env_ref |


## 10. 口径说明

- 主产物仅以 open(path, 'a') 逐行追加并逐行 flush，禁止整体重写覆盖。
- 历史行字节逐行比对、计数单调不减、哈希链逐行复核均可由 `062_append_log.json` / `062_chain_verification.json` 复算。
- 自检模式输入来自 selftest_inputs/ 中标注 SYNTHETIC 的材料，其产物不是科研结论。
