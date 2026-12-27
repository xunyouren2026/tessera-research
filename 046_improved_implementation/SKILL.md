---
name: rp-046-improved-implementation
description: 科研百步流程第 046 步（阶段四：数据/材料准备与系统实现）。当用户要做「实现改进系统/改进方法」，或明确要求执行科研流程第 046 步时使用。产出：outputs/046_improved/。
---

# SKILL: improved_implementation

> 步骤 046/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
实现改进系统/改进方法

## 输入
044 基线 + 036 设计

## 输出
改进代码 + 与基线差异说明

产物路径：`outputs/046_improved/`

## 执行
```bash
python -m research_agent spec 046            # 查看本步真实规格与产物契约
python -m research_agent run 046 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 046             # 真实执行（缺 inputs/046_*.json 会如实 blocked，不代填）
python tests/check_step.py 46                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Git（官网/在线服务）：https://git-scm.com
- vendored: code-refactor-for-reproducibility（改进实现代码注释/共享准备，差异可回溯）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 差异点逐条列出并对应研究问题；不允许未声明的额外改进混入

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
