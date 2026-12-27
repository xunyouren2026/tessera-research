---
name: rp-047-unit-tests
description: 科研百步流程第 047 步（阶段四：数据/材料准备与系统实现）。当用户要做「编写单元测试：正常/边界/异常」，或明确要求执行科研流程第 047 步时使用。产出：outputs/047_tests/。
---

# SKILL: unit_tests

> 步骤 047/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
编写单元测试：正常/边界/异常

## 输入
044/045/046

## 输出
测试套件 + 通过报告

产物路径：`outputs/047_tests/`

## 执行
```bash
python -m research_agent spec 047            # 查看本步真实规格与产物契约
python -m research_agent run 047 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 047             # 真实执行（缺 inputs/047_*.json 会如实 blocked，不代填）
python tests/check_step.py 47                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pytest（包管理器可装）：pip install pytest
- vendored: code-refactor-for-reproducibility（可复现代码重构与测试）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 三类用例齐全；异常用例必须断言报错（防假绿）；通过率 100%

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
