# 073 failure_distribution · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 073/100 |
| 阶段 | 阶段六：数据分析与解释（069-080） |
| 职责 | 分析失败案例分布 |
| 输入 | 062/063 |
| 输出 | 失败分布图表+解读 |
| 产物路径 | outputs/073_failure_figs/ |
| 验收标准 | 分布图与原始库可对应；解读不超数据（禁过度归因） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`073_failure_distribution/s073_failure_distribution.py`
- 是否需人工参与：`否`
- 独立自测：`python 073_failure_distribution/s073_failure_distribution.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:01+00:00 |
| 结束(UTC) | 2026-12-27T05:44:01+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | DistributionInputError: selftest 模式输入必须显式标注 synthetic=true |
| 说明 | 执行异常 |

## 4. 验收断言逐条结果

本次执行未产生验收断言（通常为输入缺失导致阻塞）。

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| _result.json | 1352 | 79158ecdc599acfbe7d8edb00abb6952fcad8be2b1bb77ab608b81eabb5e8fd1 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| traceback | Traceback (most recent call last):   File "E:\research_project\research_agent\core.py", line 527, in execute     result = self.run()   File "E:\research_project\073_failure_distribution\s073_failure_distribution.py", line 1369, in run     self._load()     ~~~~~~~~~~^^   File "E:\research_project\073_failure_distribution\s073_failure_distribution.py", line 1355, in _load     self.payload, self.conf |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 073_input | selftest_inputs/073_input.json | SYNTHETIC_SELFTEST | ffc7fe848a27f67c4edbca7ea8d12af39ad376a8a6088f39118aee7c0d003243 |

## 8. 复现命令

```bash
python -m research_agent run 73 --selftest
python 073_failure_distribution/s073_failure_distribution.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
