# 097 thesis_integration · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 097/100 |
| 阶段 | 阶段八：返修、答辩与结题（093-100） |
| 职责 | 整合学位论文：统一叙事、补未发表章节、致谢 |
| 输入 | 全部章节 + 094 补充 |
| 输出 | 学位论文整合稿 |
| 产物路径 | outputs/097_thesis_draft.pdf |
| 验收标准 | 统一叙事线索（不是论文拼盘）；每章回指核心问题；未发表工作如实标注 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`097_thesis_integration/s097_thesis_integration.py`
- 是否需人工参与：`是`
- 独立自测：`python 097_thesis_integration/s097_thesis_integration.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:02+00:00 |
| 结束(UTC) | 2026-12-27T05:44:02+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | CoreQuestionError: 核心问题 Q2 依赖的 Q1 不在核心问题清单中 |
| 说明 | 执行异常 |

## 4. 验收断言逐条结果

本次执行未产生验收断言（通常为输入缺失导致阻塞）。

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| _result.json | 1422 | c76ddfa8a2f043d8a6bb9d39daa24c21568b3b17ffda00dbee7da5edb62db18a |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| traceback | Traceback (most recent call last):   File "E:\research_project\research_agent\core.py", line 527, in execute     result = self.run()   File "E:\research_project\097_thesis_integration\s097_thesis_integration.py", line 3867, in run     self.parsed = parse_input(payload)                   ~~~~~~~~~~~^^^^^^^^^   File "E:\research_project\097_thesis_integration\s097_thesis_integration.py", line 1178,  |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 097_input | selftest_inputs/097_input.json | SYNTHETIC_SELFTEST | 2bd2b2404476dc13980f8615e28c1b72e35ea0f18e73175cc9279797f9d8cefe |
| upstream_094 | 094_supplementary_experiments/outputs/094_supplementary | UPSTREAM_STEP_094 | b67e46c74bfb0a42c0521516ab60e1daa980ed34a9eeb2df178fb2345f876351 |

## 8. 复现命令

```bash
python -m research_agent run 97 --selftest
python 097_thesis_integration/s097_thesis_integration.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
