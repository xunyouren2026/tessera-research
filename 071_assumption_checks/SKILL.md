---
name: rp-071-assumption-checks
description: 科研百步流程第 071 步（阶段六：数据分析与解释）。当用户要做「检查独立性、样本量、多重比较校正」，或明确要求执行科研流程第 071 步时使用。产出：outputs/071_assumptions.json。
---

# SKILL: assumption_checks

> 步骤 071/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
检查独立性、样本量、多重比较校正

## 输入
070

## 输出
前提检查报告

产物路径：`outputs/071_assumptions.json`

## 执行
```bash
python -m research_agent spec 071            # 查看本步真实规格与产物契约
python -m research_agent run 071 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 071             # 真实执行（缺 inputs/071_*.json 会如实 blocked，不代填）
python tests/check_step.py 71                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- statsmodels / pingouin（包管理器可装）：pip install pingouin
- researchkit analysis.assumptions（外部依赖·未安装（research-plugin/researchkit））：F2
- vendored: statistical-analysis-advisor（统计方法顾问）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条检验的前提有检查结论；不满足时换方法并说明

## 关联
- researchkit 技能映射：F2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
