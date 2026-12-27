# 085 internal_consistency · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 085/100 |
| 阶段 | 阶段七：写作与投稿（081-092） |
| 职责 | 检查正文数字与表格/图一致 |
| 输入 | 082 |
| 输出 | 一致性报告 |
| 产物路径 | outputs/085_consistency.json |
| 验收标准 | 正文-表-图-摘要四层数字一致；不一致项 100% 修复 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`085_internal_consistency/s085_internal_consistency.py`
- 是否需人工参与：`否`
- 独立自测：`python 085_internal_consistency/s085_internal_consistency.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:02+00:00 |
| 结束(UTC) | 2026-12-27T05:44:02+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | PolicyError: tol_abs 必须是 >= 0 的有限数 |
| 说明 | 执行异常 |

## 4. 验收断言逐条结果

本次执行未产生验收断言（通常为输入缺失导致阻塞）。

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| _result.json | 1548 | 1f626ececc98e3a09dcc2ceeb20dfac823b121f43d519030019ff9a4d7cfdba5 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| traceback | Traceback (most recent call last):   File "E:\research_project\research_agent\core.py", line 527, in execute     result = self.run()   File "E:\research_project\085_internal_consistency\s085_internal_consistency.py", line 4845, in run     parsed = parse_input(payload)   File "E:\research_project\085_internal_consistency\s085_internal_consistency.py", line 1994, in parse_input     policy = parse_po |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 085_input | selftest_inputs/085_input.json | SYNTHETIC_SELFTEST | ff037abdf27b098ca6c5b7c9cc79f5d4d24360ff7b0365f0e80dfb632f09d6dd |

## 8. 复现命令

```bash
python -m research_agent run 85 --selftest
python 085_internal_consistency/s085_internal_consistency.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
