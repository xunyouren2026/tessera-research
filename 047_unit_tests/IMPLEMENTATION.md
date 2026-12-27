# 047 unit_tests · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 047/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 编写单元测试：正常/边界/异常 |
| 输入 | 044/045/046 |
| 输出 | 测试套件 + 通过报告 |
| 产物路径 | outputs/047_tests/ |
| 验收标准 | 三类用例齐全；异常用例必须断言报错（防假绿）；通过率 100% |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`047_unit_tests/s047_unit_tests.py`
- 是否需人工参与：`否`
- 独立自测：`python 047_unit_tests/s047_unit_tests.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T05:44:00+00:00 |
| 结束(UTC) | 2026-12-27T05:44:00+00:00 |
| 通过 | 否 |
| 阻塞 | 否 |
| 错误 | UnitTestInputError: 047_input.json 必须显式标注 synthetic=true |
| 说明 | 执行异常 |

## 4. 验收断言逐条结果

本次执行未产生验收断言（通常为输入缺失导致阻塞）。

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| _result.json | 1393 | 18e3af0154c4fcba0baa85c2e4420f19932cbeb0e2cdeed111a33349ac23a432 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| traceback | Traceback (most recent call last):   File "E:\research_project\research_agent\core.py", line 527, in execute     result = self.run()   File "E:\research_project\047_unit_tests\s047_unit_tests.py", line 2229, in run     self._load()     ~~~~~~~~~~^^   File "E:\research_project\047_unit_tests\s047_unit_tests.py", line 2097, in _load     self.input_payload = load_payload(self.ctx)                     |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 047_input | selftest_inputs/047_input.json | SYNTHETIC_SELFTEST | bf43ba09bbcef92a40ee3ac5c958b3f7a09d2343ac346d49a8c151338ff5e443 |

## 8. 复现命令

```bash
python -m research_agent run 47 --selftest
python 047_unit_tests/s047_unit_tests.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
