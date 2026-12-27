# 步骤 057 · baseline_full_run · 基线全量运行记录

> 本报告由程序依据本次真实全量运行逐条结果渲染；不手写结论，不补写研究内容。

## 1. 规格与来源

| 字段 | 值 |
|---|---|
| 职责 | 基线完整跑测试集，记录结果 |
| 验收标准 | 全量无抽样；失败样本保留并计数；结果含时间戳与环境引用 |
| 主产物 | 057_baseline_results.json |
| 系统 ID | baseline-token-prototype-v0 |
| 固定种子 | 20261115 |
| 运行标签 | baseline_full_run_selftest |
| 数据来源 | selftest_inputs/057_input.json（合成自检材料） |

## 2. 时间戳与环境引用

| 字段 | 值 |
|---|---|
| 起始(UTC) | 2026-11-15T09:00:00Z |
| 结束(UTC) | 2026-11-15T09:42:17Z |
| 时区 | UTC |
| 时间戳来源 | input_run_registry (no wall-clock in results) |
| 环境快照 ID | ENV-057-CPU-01 |
| 环境快照登记 | {"blas": "none", "captured_at_utc": "2026-11-15T08:00:00Z", "config_sha256": "9f2c1e6ab4d80573f0c1a6d2e4b7c90a13d5e8f260b4c7d1a93e5f6082b4c7d1a9", "locale": "C.UTF-8", "platform": "win32", "python": "3.13.12", "snapshot_id": "ENV-057-CPU-01"} |
| 源码指纹引用 | SRC-057-BASELINE-01 |
| 源码指纹 SHA-256 | ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad |
| 协议引用 | PROTO-057-FROZEN-01 |
| 上游 056 可用 | True |
| 上游 056 说明 | 已读取上游 056 冻结协议产物并纳入数据血缘 |

## 3. 全量守恒与逐 ID 覆盖

| 字段 | 值 |
|---|---|
| 输入样本数 | 24 |
| 结果记录数 | 24 |
| 成功数 | 20 |
| 失败数（已保留） | 4 |
| 守恒方程 | total = success + failed |
| 方程成立 | True |
| 全量无抽样 | True |
| 缺失 ID | [] |
| 多余 ID | [] |
| 逐 ID 全覆盖 | True |

## 4. 结果聚合指标（从逐条记录复算）

| 指标 | 值 |
|---|---|
| accuracy_over_all | 0.75 |
| correct_count | 18 |
| failed_count | 4 |
| failure_rate | 0.166667 |
| incorrect_count | 2 |
| mean_score | 0.924754 |
| per_expected_label | {"irrelevant": 7, "nonexistent_label": 1, "partial": 6, "relevant": 10} |
| per_failure_category | {"invalid_input": 3, "runtime_exception": 1} |
| per_predicted_label | {"": 4, "irrelevant": 7, "partial": 4, "relevant": 9} |
| per_status | {"failed": 4, "success": 20} |
| score_max | 1 |
| score_median | 1 |
| score_min | 0.554153 |
| score_quantiles | {"q25": 0.904705, "q50": 1.0, "q75": 1.0} |
| success_accuracy | 0.9 |
| success_count | 20 |
| total | 24 |

## 5. 失败样本清单（保留并计数）

| 样本 ID | 失败分类 | 失败原因 | 输入哈希(前16) | 原始输出说明 |
|---|---|---|---|---|
| S021 | invalid_input | BaselineInputError: 输入为空字符串，缺少待判定内容 | 8b7f6147ecbc7215 | 未产生基线输出；该样本执行失败，保留失败原因与原始输入哈希，不写入任何替代输出内容 |
| S022 | invalid_input | BaselineInputError: 输入类型不合规：int，期望字符串 | 498ddb7f7655fc67 | 未产生基线输出；该样本执行失败，保留失败原因与原始输入哈希，不写入任何替代输出内容 |
| S023 | invalid_input | BaselineInputError: gold 标签 'nonexistent_label' 不在基线标签集合内 | dd84ee5fbca025f9 | 未产生基线输出；该样本执行失败，保留失败原因与原始输入哈希，不写入任何替代输出内容 |
| S024 | runtime_exception | BaselineRuntimeError: 注入的运行期异常：基线执行器在判定阶段被显式标记为失败 | 464ff2d1084fe321 | 未产生基线输出；该样本执行失败，保留失败原因与原始输入哈希，不写入任何替代输出内容 |

## 6. 逐条结果记录

| 样本 ID | 状态 | 预测 | gold | 正确 | 分数 | 耗时(ms) | 系统 ID |
|---|---|---|---|---|---|---|---|
| S001 | success | relevant | relevant | True | 0.922551 | 1.392 | baseline-token-prototype-v0 |
| S002 | success | irrelevant | irrelevant | True | 1 | 2.019 | baseline-token-prototype-v0 |
| S003 | success | partial | partial | True | 1 | 1.669 | baseline-token-prototype-v0 |
| S004 | success | relevant | relevant | True | 0.913245 | 1.593 | baseline-token-prototype-v0 |
| S005 | success | irrelevant | irrelevant | True | 1 | 1.954 | baseline-token-prototype-v0 |
| S006 | success | relevant | partial | False | 0.554153 | 1.897 | baseline-token-prototype-v0 |
| S007 | success | relevant | relevant | True | 1 | 2.011 | baseline-token-prototype-v0 |
| S008 | success | irrelevant | irrelevant | True | 1 | 1.554 | baseline-token-prototype-v0 |
| S009 | success | partial | partial | True | 1 | 1.754 | baseline-token-prototype-v0 |
| S010 | success | relevant | relevant | True | 0.860164 | 1.919 | baseline-token-prototype-v0 |
| S011 | success | irrelevant | irrelevant | True | 1 | 1.771 | baseline-token-prototype-v0 |
| S012 | success | relevant | partial | False | 0.611427 | 1.395 | baseline-token-prototype-v0 |
| S013 | success | relevant | relevant | True | 1 | 1.39 | baseline-token-prototype-v0 |
| S014 | success | irrelevant | irrelevant | True | 1 | 1.296 | baseline-token-prototype-v0 |
| S015 | success | partial | partial | True | 1 | 1.874 | baseline-token-prototype-v0 |
| S016 | success | relevant | relevant | True | 0.879087 | 1.519 | baseline-token-prototype-v0 |
| S017 | success | irrelevant | irrelevant | True | 1 | 1.751 | baseline-token-prototype-v0 |
| S018 | success | partial | partial | True | 0.754448 | 1.923 | baseline-token-prototype-v0 |
| S019 | success | relevant | relevant | True | 1 | 2.055 | baseline-token-prototype-v0 |
| S020 | success | irrelevant | irrelevant | True | 1 | 1.602 | baseline-token-prototype-v0 |
| S021 | failed |  | relevant | False | 0 | 1.323 | baseline-token-prototype-v0 |
| S022 | failed |  | relevant | False | 0 | 1.551 | baseline-token-prototype-v0 |
| S023 | failed |  | nonexistent_label | False | 0 | 1.767 | baseline-token-prototype-v0 |
| S024 | failed |  | relevant | False | 0 | 1.374 | baseline-token-prototype-v0 |

## 7. 结果内容哈希与确定性

| 字段 | 值 |
|---|---|
| 结果内容 SHA-256 | ab5b63377f550dfc99052d85b2b1f06b2500d463b0ba1bdacd1eb28fc805e3ba |
| 哈希口径 | sha256(canonical_json(records)) where canonical_json=sort_keys+compact |
| 耗时口径 | deterministic_cost_model (no wall-clock) |
| 确定性口径 | 固定种子 + 输入登记时间戳/引用 + 确定性抖动与耗时，重跑逐字节一致 |

## 8. 验收标准回写

- 原始验收标准：全量无抽样；失败样本保留并计数；结果含时间戳与环境引用
- 全量无抽样：以输入样本数 = 结果记录数守恒 + 逐 ID 覆盖校验证明。
- 失败样本保留并计数：失败记录显式写入，失败数纳入守恒方程。
- 时间戳与环境引用：UTC 起止时间戳、环境快照 ID、源码指纹引用均来自输入登记并解析命中。

## 9. 口径说明

- 材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 自检模式产物仅验证代码路径，不是科研结论；真实模式需研究者在 inputs/ 录入材料，缺输入时步骤被阻塞。
- 程序只把进度账本推进到「待验证」，「已完成」须人工确认。
