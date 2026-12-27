---
name: rp-070-hypothesis-testing
description: 科研百步流程第 070 步（阶段六：数据分析与解释）。当用户要做「配对检验/McNemar，报告效应量与 CI」，或明确要求执行科研流程第 070 步时使用。产出：outputs/070_tests.json。
---

# SKILL: hypothesis_testing

> 步骤 070/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
配对检验/McNemar，报告效应量与 CI

## 输入
069

## 输出
检验报告（p+效应量+CI）

产物路径：`outputs/070_tests.json`

## 执行
```bash
python -m research_agent spec 070            # 查看本步真实规格与产物契约
python -m research_agent run 070 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 070             # 真实执行（缺 inputs/070_*.json 会如实 blocked，不代填）
python tests/check_step.py 70                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- statsmodels / scipy（包管理器可装）：pip install statsmodels scipy
- researchkit analysis.hypothesis_test（外部依赖·未安装（research-plugin/researchkit））：F3
- vendored: statistical-analysis-advisor（统计方法顾问）（参考技能·未随本机安装）：—
- vendored: meta-analysis（Meta 分析）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 检验方法与数据结构匹配；效应量与 CI 必报；多重比较校正声明

## 关联
- researchkit 技能映射：F3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
