# 060 ablation_study · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 060/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 消融实验：去掉关键模块分别跑 |
| 输入 | 046 改进实现 |
| 输出 | 消融结果矩阵 |
| 产物路径 | outputs/060_ablation.json |
| 验收标准 | 每个关键模块一次消融；其余条件与主实验一致；模块清单预先声明 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`060_ablation_study/s060_ablation_study.py`
- 是否需人工参与：`否`
- 独立自测：`python 060_ablation_study/s060_ablation_study.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:01+00:00 |
| 结束(UTC) | 2026-12-27T05:44:01+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | AlgorithmConfigError: weights[irrelevant] 维度不合规 |
| 说明 | 执行异常 |

## 4. 验收断言逐条结果

本次执行未产生验收断言（通常为输入缺失导致阻塞）。

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| _result.json | 1269 | 7b8b4e2a418a222b7877a8153d5e9a5fa56c4005c2964644d09f2882eeaf8a8e |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| traceback | Traceback (most recent call last):   File "E:\research_project\research_agent\core.py", line 527, in execute     result = self.run()   File "E:\research_project\060_ablation_study\s060_ablation_study.py", line 2555, in run     self.dataset = load_dataset(self.ctx)                    ~~~~~~~~~~~~^^^^^^^^^^   File "E:\research_project\060_ablation_study\s060_ablation_study.py", line 1526, in load_da |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 060_input | selftest_inputs/060_input.json | SYNTHETIC_SELFTEST | 84d3023a69d1b180ecb9f4e023b7d5e677ed922a45bb9a2c0b75e8a331ca44c3 |

## 8. 复现命令

```bash
python -m research_agent run 60 --selftest
python 060_ablation_study/s060_ablation_study.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
