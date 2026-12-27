---
name: rp-006-research-question
description: 科研百步流程第 006 步（阶段一：选题与开题）。当用户要做「收窄成一句可证伪、有边界的研究问题」，或明确要求执行科研流程第 006 步时使用。产出：outputs/006_research_question.md。
---

# SKILL: research_question

> 步骤 006/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
收窄成一句可证伪、有边界的研究问题

## 输入
005 gap 清单

## 输出
唯一主问题陈述（PICO/变量形式）

产物路径：`outputs/006_research_question.md`

## 执行
```bash
python -m research_agent spec 006            # 查看本步真实规格与产物契约
python -m research_agent run 006 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 006             # 真实执行（缺 inputs/006_*.json 会如实 blocked，不代填）
python tests/check_step.py 6                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit question.narrow（外部依赖·未安装（research-plugin/researchkit））：B2 question_narrow
- vendored: meta-picos-generator（PICO 问题生成）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 问题含人群/对象、干预或现象、结局三要素；可证伪；边界明确不含无限外推

## 关联
- researchkit 技能映射：B2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
