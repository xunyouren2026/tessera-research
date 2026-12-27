---
name: rp-012-proposal-defense
description: 科研百步流程第 012 步（阶段一：选题与开题）。当用户要做「开题答辩，记录关键质疑」，或明确要求执行科研流程第 012 步时使用。产出：outputs/012_defense_qa.md。
---

# SKILL: proposal_defense

> 步骤 012/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
开题答辩，记录关键质疑

## 输入
011 + 答辩 PPT

## 输出
答辩质疑清单 + 回应

产物路径：`outputs/012_defense_qa.md`

## 执行
```bash
python -m research_agent spec 012            # 查看本步真实规格与产物契约
python -m research_agent run 012 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 012             # 真实执行（缺 inputs/012_*.json 会如实 blocked，不代填）
python tests/check_step.py 12                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit defense.simulate（外部依赖·未安装（research-plugin/researchkit））：H3 预演质询
- vendored: grant-mock-reviewer（开题模拟评审（NIH 评分量表））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个质疑有回应或待办；待办进入 research_tasks.md 跟踪

## 关联
- researchkit 技能映射：H3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
