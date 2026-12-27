# 035 failure_point_log · 预实验失败点清单

> 本文件由结构化记录渲染，仅回写输入材料中的观察，不代写研究结论。

## 1. 规格与验收标准

| 字段 | 值 |
|---|---|
| 职责 | 记录预实验失败点 |
| 输入 | 034 日志 |
| 输出 | 失败点清单 |
| 主产物 | outputs/035_failures.jsonl |
| 验收标准 | 每个失败点有时间/原因/影响面；只追加不删除 |
| 数据来源 | RESEARCHER_INPUT |

## 2. 只追加不删除 · 追加审计

| 指标 | 值 |
|---|---|
| 追加前行数 | 7 |
| 追加后行数 | 7 |
| 本次新增行数 | 0 |
| 前 N 行字节一致 | True |
| 历史内容哈希不变 | True |
| 历史计数单调不减 | True |
| 哈希链复核 | True |
| 链长度 | 7 |
| 链尾哈希 | dae1dab48eb5e03e6eb1aba0a53dcbc9f411a2ec116969bc33b60354758a4489 |
| 追加模式 | a |
| 重复观测数 | 1 |

## 3. 分类统计与影响面分布

| 影响面 | 数量 |
|---|---|
| data_integrity | 2 |
| operational | 1 |
| resource | 1 |
| safety | 1 |
| schedule | 1 |
| scientific_validity | 1 |

| 原因分类 | 数量 |
|---|---|
| calibration | 1 |
| data_loss | 1 |
| encoding | 1 |
| environment | 1 |
| instrument | 1 |
| protocol_deviation | 1 |
| software | 1 |

| 严重度 | 数量 |
|---|---|
| low | 1 |
| medium | 2 |
| high | 3 |
| critical | 1 |

## 4. 失败点明细

| ID | UTC 时间 | 来源步骤 | 阶段 | 原因分类 | 影响面 | 严重度 | 状态 | 行号 | 记录哈希(前12) | 证据引用 | 详细描述 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FP-0001 | 2026-01-01T09:00:00+00:00 | 034_pilot_experiment | pilot_run | protocol_deviation | data_integrity | medium | open | 1 | b8cfaf88d115 | 034_pilot_logs/034_failures.json | 承接 034 演练显式登记失败 FAIL-002-validate：validate 阶段发现演练样本 C05-01 record_id 重复且 value 非数值（'未量化'），StageValidationError / input_validation；该不合规样本由研究者故意录入以触发校验失败，属输入数据规范偏离（编号唯一性／数值性）。validate 降级后下游结构／标注／复核／汇总阶段继续执行，未阻断流水线。此为演练输入校验失败，非真实仪器或环境事故。 |
| FP-0001 | 2026-11-10T08:15:00Z | 034_pilot_experiment | pilot_run | encoding | data_integrity | high | open | 2 | 0693089a400e | 034_pilot_logs/run_01.csv:line_12 | CSV 导入时列编码声明与实际字节不一致导致解析中断 |
| FP-0002 | 2026-11-10T09:40:00+00:00 | 034_pilot_experiment | pilot_run | instrument | safety | critical | open | 3 | 8e390a9a93b3 | 034_pilot_logs/temp_probe.log:line_77 | 恒温槽温控探头读数间歇性跳变超出允许误差带 |
| FP-0003 | 2026-11-10T11:05:00Z | 034_pilot_experiment | pilot_analysis | software | operational | low | open | 4 | 657581fd4d22 | 034_pilot_logs/scheduler.err:line_3 | 批量脚本在空输入目录上抛出未捕获异常而非显式跳过 |
| FP-0004 | 2026-11-11T02:20:00Z | 034_pilot_experiment | pilot_run | calibration | scientific_validity | high | open | 5 | 0982f6a6337f | 034_pilot_logs/balance.txt:line_3 | 天平未在读数前充分预热造成零点漂移 |
| FP-0005 | 2026-11-11T06:00:00Z | 034_pilot_experiment | pilot_setup | environment | schedule | medium | open | 6 | 132c342ad365 | 034_pilot_logs/power.log:line_19 | 实验室市电瞬时波动使两台采集机重启 |
| FP-0006 | 2026-11-11T08:45:00Z | 034_pilot_experiment | pilot_report | data_loss | resource | high | open | 7 | dae1dab48eb5 | 034_pilot_logs/disk.log:line_44 | 本地缓存盘写满导致一批中间结果文件被截断 |

## 5. 重复观测（标记但保留历史，不删）

| 新观测 ID | 同指纹历史 ID | 影响面 | 原因分类 |
|---|---|---|---|
| FP-0001 | FP-0001 | data_integrity | protocol_deviation |

## 6. 状态推进事件

| 目标 ID | 原状态 | 目标状态 | 接受 | 原因 |
|---|---|---|---|---|
| FP-0001 | open | acknowledged | True |  |

## 7. 口径说明

- 每个失败点均记录 UTC 时间、原因（分类 + 描述）与影响面枚举，三要素由程序逐条校验。
- 主产物以追加模式逐行 flush 写入，历史行不删不改；哈希链逐条可复核，断链即报错。
- 状态机仅约束状态推进动作，不改变任何已落盘记录。
- 数据来源：RESEARCHER_INPUT；上游 034 日志可用：True。
