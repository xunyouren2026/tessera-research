---
name: rp-061-sensitivity-study
description: 科研百步流程第 061 步（阶段五：正式实验/数据收集）。当用户要做「敏感性实验：换参数/模型/提示词」，或明确要求执行科研流程第 061 步时使用。产出：outputs/061_sensitivity.json。
---

# SKILL: sensitivity_study

> 步骤 061/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
敏感性实验：换参数/模型/提示词

## 输入
058

## 输出
敏感性结果

产物路径：`outputs/061_sensitivity.json`

## 执行
```bash
python -m research_agent spec 061            # 查看本步真实规格与产物契约
python -m research_agent run 061 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 061             # 真实执行（缺 inputs/061_*.json 会如实 blocked，不代填）
python tests/check_step.py 61                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit analysis.sensitivity（外部依赖·未安装（research-plugin/researchkit））：F4 sensitivity_analysis
- vendored: meta-results-sensitivity-analysis（敏感性分析（Meta 变体））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 变更维度预先声明；每个变体报告主指标；稳健性可量化

## 关联
- researchkit 技能映射：F4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
