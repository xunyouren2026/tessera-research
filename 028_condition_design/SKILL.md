---
name: rp-028-condition-design
description: 科研百步流程第 028 步（阶段三：研究设计与预实验）。当用户要做「设计基线/改进/人工参考等对照条件」，或明确要求执行科研流程第 028 步时使用。产出：outputs/028_conditions.json。
---

# SKILL: condition_design

> 步骤 028/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
设计基线/改进/人工参考等对照条件

## 输入
027

## 输出
条件矩阵（每组目的+理由）

产物路径：`outputs/028_conditions.json`

## 执行
```bash
python -m research_agent spec 028            # 查看本步真实规格与产物契约
python -m research_agent run 028 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 028             # 真实执行（缺 inputs/028_*.json 会如实 blocked，不代填）
python tests/check_step.py 28                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit design.controls（外部依赖·未安装（research-plugin/researchkit））：D3 control_design
- vendored: experiment-design（实验设计）（参考技能·未随本机安装）：—
- vendored: randomization-gen（随机化方案生成）（参考技能·未随本机安装）：—
- vendored: study-design-scale-selector（设计量表选择）（参考技能·未随本机安装）：—
- vendored: confounder-and-bias-control-planner（混杂因素与偏倚控制规划）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 至少含阴性/基线对照；每个条件说明排除什么混杂

## 关联
- researchkit 技能映射：D3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
