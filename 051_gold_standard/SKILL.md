---
name: rp-051-gold-standard
description: 科研百步流程第 051 步（阶段四：数据/材料准备与系统实现）。当用户要做「解决分歧，形成金标准」，或明确要求执行科研流程第 051 步时使用。产出：outputs/051_gold.json。
---

# SKILL: gold_standard

> 步骤 051/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
解决分歧，形成金标准

## 输入
049/050

## 输出
金标准标注集

产物路径：`outputs/051_gold.json`

## 执行
```bash
python -m research_agent spec 051            # 查看本步真实规格与产物契约
python -m research_agent run 051 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 051             # 真实执行（缺 inputs/051_*.json 会如实 blocked，不代填）
python tests/check_step.py 51                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit infra.versioning（外部依赖·未安装（research-plugin/researchkit））：A5 冻结
- vendored: reproducibility-check（金标准冻结版本化并纳入 FAIR/复现性审计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条分歧有裁决理由；金标准冻结并打版本

## 关联
- researchkit 技能映射：A5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
