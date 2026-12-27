---
name: rp-036-design-revision
description: 科研百步流程第 036 步（阶段三：研究设计与预实验）。当用户要做「根据失败点调整设计」，或明确要求执行科研流程第 036 步时使用。产出：outputs/036_design_v2.md。
---

# SKILL: design_revision

> 步骤 036/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
根据失败点调整设计

## 输入
035

## 输出
设计变更记录 + v2 设计

产物路径：`outputs/036_design_v2.md`

## 执行
```bash
python -m research_agent spec 036            # 查看本步真实规格与产物契约
python -m research_agent run 036 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 036             # 真实执行（缺 inputs/036_*.json 会如实 blocked，不代填）
python tests/check_step.py 36                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit collab.decision_log（外部依赖·未安装（research-plugin/researchkit））：decision_log
- vendored: study-objective-refiner（按失败点修订研究目标）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个失败点有「已解决/接受风险/变更设计」之一；变更影响面评估

## 关联
- researchkit 技能映射：decision_log
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
