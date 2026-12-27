---
name: rp-094-supplementary-experiments
description: 科研百步流程第 094 步（阶段八：返修、答辩与结题）。当用户要做「补做审稿人要求的额外实验/分析」，或明确要求执行科研流程第 094 步时使用。产出：outputs/094_supplementary/。
---

# SKILL: supplementary_experiments

> 步骤 094/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
补做审稿人要求的额外实验/分析

## 输入
093 承诺清单

## 输出
补充实验结果

产物路径：`outputs/094_supplementary/`

## 执行
```bash
python -m research_agent spec 094            # 查看本步真实规格与产物契约
python -m research_agent run 094 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 094             # 真实执行（缺 inputs/094_*.json 会如实 blocked，不代填）
python tests/check_step.py 94                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.runner（外部依赖·未安装（research-plugin/researchkit））：E1
- researchkit analysis.*（外部依赖·未安装（research-plugin/researchkit））：F 系分析
- vendored: validation-strategy-designer（补充实验验证策略设计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 补充实验同协议（056）；环境与主实验一致或声明差异；失败同样报告

## 关联
- researchkit 技能映射：E1/F
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
