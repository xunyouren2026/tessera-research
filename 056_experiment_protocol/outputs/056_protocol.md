# 056 实验协议（冻结版）· 1.4.0

> 数据来源：`SYNTHETIC_SELFTEST` ｜ 合成声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
> 本文件由程序依据输入材料真实复算生成；不手写研究结论，不代替人工审批。

- 规格职责：确认实验协议：轮次、条件、重试规则
- 规格验收：协议先于执行冻结；重试/失败规则成文；协议变更需记录理由
- 冻结时刻（原始）：`2026-11-10T09:00:00Z`
- 冻结时刻（UTC）：`2026-11-10T09:00:00+00:00`
- 协议状态（终态）：`sealed`

## 1. 协议 schema 组件齐备性

| 组件 | 是否齐备 | 说明 |
|---|---|---|
| version | 是 | 来自 protocol_entries |
| freeze_timestamp | 是 | 冻结时间戳由 frozen_at 派生 |
| dataset_and_split | 是 | 来自 protocol_entries |
| parameters | 是 | 来自 protocol_entries |
| seed | 是 | 来自 protocol_entries |
| evaluation_metrics | 是 | 来自 protocol_entries |
| system_inventory | 是 | 来自 protocol_entries |
| run_order | 是 | 来自 protocol_entries |
| stopping_conditions | 是 | 来自 protocol_entries |

齐备组件数：9 / 9。

## 2. 版本 / 数据集与划分 / 种子

| 划分 | 路径/引用 | 比例 | 种子 |
|---|---|---|---|
| train | data/train_v3.jsonl | 0.7 | 20261115 |
| val | data/val_v3.jsonl | 0.2 | 20261115 |
| test | data/test_v3.jsonl | 0.1 | 20261115 |

- 协议版本：`1.4.0`
- 全局随机种子：`20261115`

## 3. 逐条参数可复算

每条参数的声明值由 derivation 表达式（受限算术求值）复算，二者必须一致。

| 参数 | 声明值 | 推导式 | 单位 | 复算值 | 一致 |
|---|---|---|---|---|---|
| learning_rate | 0.001 | `0.001` | - | 0.001 | 是 |
| batch_size | 32 | `32` | samples | 32 | 是 |
| rounds | 5 | `5` | count | 5 | 是 |
| conditions | 3 | `3` | count | 3 | 是 |
| samples_per_condition | 100 | `100` | count | 100 | 是 |
| total_runs | 1500 | `rounds * conditions * samples_per_condition` | count | 1500 | 是 |
| max_attempts_per_sample | 4 | `3 + 1` | count | 4 | 是 |


## 4. 评价指标 / 系统清单 / 运行顺序 / 停止条件

评价指标：exact_match, f1, latency_ms

| 组件 | 版本 |
|---|---|
| runner | 2.4.1 |
| model | 0.9.3 |
| tokenizer | 1.2.0 |

运行顺序：load_dataset -> init_seed -> warmup -> run_condition -> collect -> finalize

| 停止条件 | 阈值字段 | 阈值 |
|---|---|---|
| max_rounds_reached | threshold | threshold=5 |
| wall_clock_budget | threshold_minutes | threshold_minutes=180 |

## 5. 协议先于执行冻结（程序化校验）

校验结论：**通过**。冻结 UTC unix 秒 = `1794301200.0`，核对执行时间戳 8 个（含 started_at/ended_at），违反条数 0。

所有时间戳先经 ISO8601 解析 + 时区规范化折算到 UTC 再比较；冻结时刻必须严格早于每一条执行记录时间戳，含时区等价折算（如 +08:00 与 Z）。

| 记录 | 样本 | 开始(原始) | 开始(UTC) | 结束(UTC) | 时区偏移(分) | 显式时区 | 时长(秒) | 状态 | 尝试 | 错误类别 | 重试分类 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| EXEC-001 | S-001 | 2026-11-10T10:00:00Z | 2026-11-10T10:00:00+00:00 | 2026-11-10T10:04:30+00:00 | 0 | 1 | 270 | ok | 1 |  | unknown |
| EXEC-002 | S-002 | 2026-11-10T18:30:00+08:00 | 2026-11-10T10:30:00+00:00 | 2026-11-10T10:36:00+00:00 | 480 | 1 | 360 | ok | 1 |  | unknown |
| EXEC-003 | S-003 | 2026-11-10T11:00:00 | 2026-11-10T11:00:00+00:00 | 2026-11-10T11:02:00+00:00 | 0 | 0 | 120 | ok | 2 | timeout | retryable |
| EXEC-004 | S-004 | 2026-11-10T12:15:30Z | 2026-11-10T12:15:30+00:00 | 2026-11-10T12:16:00+00:00 | 0 | 1 | 30 | failed | 1 | rate_limit | retryable |

执行时长分布（可复算）：样本 4，中位数 195.0s，p95 346.5s。

## 6. 重试 / 失败规则（成文）

| 字段 | 值 |
|---|---|
| 最大重试次数 max_retries | 3 |
| 最大总尝试次数 | 4 |
| 退避策略 | exponential |
| 退避基数(秒) | 2 |
| 退避倍数 | 2 |
| 可重试错误类别 | timeout, rate_limit, transient_network, resource_busy |
| 不可重试错误类别 | invalid_input, schema_mismatch, permission_denied |
| 失败记录格式字段 | record_id, timestamp, sample_id, attempt, error_category, status, message, stack_digest |
| 失败后是否继续后续样本 | 是 |

退避调度（逐次复算，秒）：2.0, 4.0, 8.0

规则校验问题数：0（error 级为 0 方可冻结）。

## 7. 协议变更需记录理由（受理 / 拦截）

变更记录含：变更 ID、字段路径、前后值、理由、申请人、审批人、审批时间、时间。理由非空且审批存在、时间晚于冻结时刻方予受理；否则一律拦截，不生效。

| 变更ID | 字段 | 前值 | 后值 | 理由 | 申请人 | 审批 | 状态 | 拦截原因 | 差异量 |
|---|---|---|---|---|---|---|---|---|---|
| CHG-001 | parameters.learning_rate.value | 0.001 | 0.0005 | 依据预实验记录下调学习率以稳定收敛，避免训练过程震荡 | researcher_a | pi_chen | accepted | — | 2 |
| CHG-003 | stopping_conditions.1.threshold_minutes | 180 | 200 | 为长尾样本补充运行时间余量，避免提前触发墙钟停止条件 | researcher_a | pi_li | accepted | — | 2 |
| CHG-002 | parameters.batch_size.value | 32 | 64 | （空） | researcher_b | pi_chen | intercepted | missing_reason | 2 |

已受理 2 条；被拦截 1 条（其中缺理由拦截 1 条）。

## 8. 状态机（draft -> frozen -> amended，终态拒动作）

| 序号 | 原状态 | 动作 | 新状态 | 变更ID | 成功 | 被拒 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | draft | freeze | frozen |  | 是 | 否 |  |
| 2 | frozen | amend | amended | CHG-001 | 是 | 否 |  |
| 3 | amended | amend | amended | CHG-003 | 是 | 否 |  |
| 4 | amended | seal | sealed |  | 是 | 否 |  |
| 5 | sealed | amend | sealed |  | 否 | 是 | terminal_state_rejects_actions |

终态 `sealed` 拒绝后续动作：**已验证**。

## 9. 冻结内容 SHA-256 指纹 / 哈希链 / 篡改检测

| 项目 | 值 |
|---|---|
| 冻结载荷指纹 frozen_sha256 | 711c44341bfb42c281618ae373e1502ef1a69d8baab8e89b941e0e37ae970cc7 |
| 冻结记录内容指纹 content_sha256 | 711c44341bfb42c281618ae373e1502ef1a69d8baab8e89b941e0e37ae970cc7 |
| 有效协议指纹 reconstructed_sha256 | 26fe3086e18bf313c3c64ba5c4f493dfef21903d9f613a86a5229ff8711022a8 |
| 观测状态指纹 observed_sha256 | fc5de0e57bc2bfd72e4d7abce07b301e9dd5c66155d76ca6fc2b0bde0da117cb |


SHA-256 指纹链（逐受理变更一环）：

| 环 | 变更ID | 字段 | 前指纹(前12) | 后指纹(前12) |
|---|---|---|---|---|
| 0 | FREEZE | — | 711c44341bfb | 711c44341bfb |
| 1 | CHG-001 | parameters.learning_rate.value | 711c44341bfb | af5845558847 |
| 2 | CHG-003 | stopping_conditions.1.threshold_minutes | af5845558847 | 26fe3086e18b |

哈希链复核：**通过**。

- 已记录改动（有受理变更覆盖）：parameters.learning_rate.value, stopping_conditions.1.threshold_minutes
- 未记录改动（判定为篡改并拦截）：seed
- 篡改判定：检测到并已拦截
- 有效协议回退：是（丢弃未记录改动）

完整性与规则校验问题总数：0。

## 10. 验收断言逐条结果（基于产物内容 / 真实复算）

| 断言 | 通过 | 依据 |
|---|---|---|
| schema_sections_complete | 是 | 齐备组件 9/9 |
| freeze_strictly_before_all_executions | 是 | 从结构化 JSON 反序列化后复算：冻结严格早于所有执行记录时间戳 |
| timezone_normalization_applied | 是 | 至少一条执行记录带非 UTC 偏移且 UTC 折算可复算一致 |
| retry_policy_written | 是 | 策略=exponential，失败格式字段 8 个 |
| retry_policy_logically_consistent | 是 | 规则错误 0 条，退避调度复算一致=True |
| accepted_changes_have_reason_and_approval | 是 | 已受理 2 条，全部含非空理由与审批 |
| missing_reason_changes_intercepted | 是 | 缺理由拦截 1 条；受理+拦截=3 应等于输入变更 3 |
| freeze_fingerprint_present | 是 | 冻结指纹 711c44341bfb… 与载荷复算一致 |
| post_freeze_tamper_detected_and_blocked | 是 | 未记录改动 1 处并已全部拦截 |
| fingerprint_chain_verified | 是 | 哈希链 3 环，末环与有效协议指纹一致 |
| state_machine_terminal_rejects_actions | 是 | 终态 sealed 拒绝后续动作=True |
| state_transitions_valid | 是 | 记录迁移 5 条，均合法或为终态拒绝 |
| parameters_all_recomputable | 是 | 7/7 条参数声明值与推导式复算一致 |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容逐字段一致 |
| csv_row_counts_match | 是 | 参数 CSV 行=7，执行 CSV 行=4 |
| changes_jsonl_count_matches | 是 | 变更 JSONL 行=3（受理+拦截全覆盖） |
| markdown_contains_all_sections | 是 | Markdown 报告含 1..11 全部小节 |
| report_declares_origin_and_acceptance | 是 | 报告回写规格验收标准并声明数据来源 |
| no_blocking_validation_errors | 是 | 阻断级错误 0 条 |
| module_self_test_all_passed | 是 | 内嵌自测 98/98 通过 |


## 11. 口径说明

- 自检（selftest）模式使用 selftest_inputs/ 中标注 SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 inputs/ 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只校验审批字段存在性，不判断审批是否恰当；不代替人工审批。
- 程序只做格式/时序/指纹复算，不代执行实验、不下达研究判定。

