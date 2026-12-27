# 步骤 058 · improved_full_run 改进版全量运行结果

> 本报告由本次真实执行结果渲染，不手写研究结论。

- 生成时间(UTC)：2026-12-27T04:27:25+00:00
- 评估集：EVAL-SET-051-FROZEN-v1 （15 条，全量无抽样）
- 评估集 SHA-256：`e977f29cf7507915f7624724b6426e0ffeee3d6c1f0236d37416fa4a7e7d5328`
- 改进系统：improved_system_v2
- 基线条件来源：input_declared_baseline （上游 057 可用：True）

## 1. 验收标准（来自 steps_data.py）

同 057；两系统运行条件一致（同种子/同环境）

## 2. 两系统运行条件一致性（同种子 / 同环境）

| 字段 | 改进运行 | 基线运行 | 结论 |
|---|---|---|---|
| seed | 20261115 | 20261115 | 一致 |
| environment_snapshot_id | ENV-057-CPU-01 | ENV-057-CPU-01 | 一致 |
| evaluation_set_sha256 | e977f29cf7507915f7624724b6426e0ffeee3d6c1f0236d37416fa4a7e7d5328 | e977f29cf7507915f7624724b6426e0ffeee3d6c1f0236d37416fa4a7e7d5328 | 一致 |
| protocol_version | PROTO-057-FROZEN-01 | PROTO-057-FROZEN-01 | 一致 |

一致性总结：全部一致；不一致字段 []

## 3. 环境 / 协议引用（悬空即判不合格）

| 引用类型 | 标识 | 已解析条目字段 |
|---|---|---|
| 环境快照 | ENV-057-CPU-01 | captured_at_utc,executor,platform,python_version,snapshot_sha256 |
| 协议版本 | PROTO-057-FROZEN-01 | failure_policy,frozen_at_utc,retry_policy,rounds,sampling_policy |


## 4. 聚合指标（从逐条结果真实复算）

| 指标 | 值 |
|---|---|
| accuracy | 1 |
| correct | 12 |
| failed | 3 |
| failure_reasons | `{"dimension_mismatch": 1, "empty_feature_vector": 1, "missing_feature_vector": 1}` |
| incorrect | 0 |
| mean_confidence | 0.822997 |
| per_output | `{"irrelevant": 2, "partial": 3, "relevant": 4, "undecidable": 3}` |
| success | 12 |
| total | 15 |


## 5. 逐条结果（ID / 状态 / 输出 / 分数 / 是否正确 / 耗时 / 系统 ID）

| 样本ID | 状态 | 输出 | 分数 | 是否正确 | 耗时(ms) | 系统ID |
|---|---|---|---|---|---|---|
| S001 | success | relevant | 0.996206 | True | 0.0346 | improved_system_v2 |
| S002 | success | irrelevant | 0.996212 | True | 0.0275 | improved_system_v2 |
| S003 | success | partial | 0.996271 | True | 0.0248 | improved_system_v2 |
| S004 | success | undecidable | 0.994932 | True | 0.0235 | improved_system_v2 |
| S005 | success | relevant | 0.981528 | True | 0.025 | improved_system_v2 |
| S006 | success | irrelevant | 0.98789 | True | 0.0245 | improved_system_v2 |
| S007 | success | partial | 0.990785 | True | 0.0211 | improved_system_v2 |
| S008 | success | undecidable | 0.990447 | True | 0.0211 | improved_system_v2 |
| S009 | success | relevant | 0.523832 | True | 0.0207 | improved_system_v2 |
| S010 | success | partial | 0.599165 | True | 0.0205 | improved_system_v2 |
| S011 | success | relevant | 0.307711 | True | 0.0213 | improved_system_v2 |
| S012 | success | undecidable | 0.510984 | True | 0.0214 | improved_system_v2 |
| S013 | failed |  |  |  | 0.0033 | improved_system_v2 |
| S014 | failed |  |  |  | 0.0025 | improved_system_v2 |
| S015 | failed |  |  |  | 0.0019 | improved_system_v2 |


## 6. 可复核性

| 项目 | 值 |
|---|---|
| 逐条结果 SHA-256 | 4953516300021a092d3d1cd821b83b26567f1f1f871937d5f5cf6c823dd99abd |
| 确定性重跑字节一致 | True |
| 确定性重跑次数 | 2 |
| 守恒 total=success+failed | 15 = 12 + 3 |
| 逐 ID 覆盖唯一数 | 15 |
| 哈希链长度 | 15 |


## 7. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中标注 SYNTHETIC 的材料，
  其产物不是科研结论，仅用于验证代码路径真实可执行。
- 失败样本（无效特征向量）保留并计数，不丢弃、不抽样。
- 程序不声称改进系统优于基线；正确性仅由逐条标签比对与复算得到。
