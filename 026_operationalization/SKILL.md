---
name: rp-026-operationalization
description: 科研百步流程第 026 步（阶段三：研究设计与预实验）。当用户要做「明确自变量/因变量/控制变量/评估指标」，或明确要求执行科研流程第 026 步时使用。产出：outputs/026_variables.json。
---

# SKILL: operationalization

> 步骤 026/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
明确自变量/因变量/控制变量/评估指标

## 输入
007 假设

## 输出
变量表（角色+测量方式+控制策略）

产物路径：`outputs/026_variables.json`

## 执行
```bash
python -m research_agent spec 026            # 查看本步真实规格与产物契约
python -m research_agent run 026 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 026             # 真实执行（缺 inputs/026_*.json 会如实 blocked，不代填）
python tests/check_step.py 26                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit design.variables（外部依赖·未安装（research-plugin/researchkit））：D2 variable_design
- vendored: basic-research-design（基础研究设计）（参考技能·未随本机安装）：—
- vendored: clinic-research-design（临床研究设计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- IV/DV/控制/混杂四类齐全；每个变量有可操作测量定义

## 关联
- researchkit 技能映射：D2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
