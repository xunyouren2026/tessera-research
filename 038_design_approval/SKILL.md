---
name: rp-038-design-approval
description: 科研百步流程第 038 步（阶段三：研究设计与预实验）。当用户要做「导师确认设计能回答研究问题」，或明确要求执行科研流程第 038 步时使用。产出：outputs/038_approval.md。
---

# SKILL: design_approval

> 步骤 038/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师确认设计能回答研究问题

## 输入
037

## 输出
设计确认记录

产物路径：`outputs/038_approval.md`

## 执行
```bash
python -m research_agent spec 038            # 查看本步真实规格与产物契约
python -m research_agent run 038 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 038             # 真实执行（缺 inputs/038_*.json 会如实 blocked，不代填）
python tests/check_step.py 38                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.gate（外部依赖·未安装（research-plugin/researchkit））：I7 gate_check（design 出口）
- vendored: feasibility-aware-study-planner（设计批准前按样本/时间/数据可达性约束把关）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 导师书面确认；未确认项列待办；通过 038 才进入阶段四

## 关联
- researchkit 技能映射：I7
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
