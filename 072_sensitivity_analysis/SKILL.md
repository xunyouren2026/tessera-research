---
name: rp-072-sensitivity-analysis
description: 科研百步流程第 072 步（阶段六：数据分析与解释）。当用户要做「换评估口径/子集，检验结论稳健性」，或明确要求执行科研流程第 072 步时使用。产出：outputs/072_robustness.json。
---

# SKILL: sensitivity_analysis

> 步骤 072/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
换评估口径/子集，检验结论稳健性

## 输入
070

## 输出
稳健性报告

产物路径：`outputs/072_robustness.json`

## 执行
```bash
python -m research_agent spec 072            # 查看本步真实规格与产物契约
python -m research_agent run 072 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 072             # 真实执行（缺 inputs/072_*.json 会如实 blocked，不代填）
python tests/check_step.py 72                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit analysis.sensitivity（外部依赖·未安装（research-plugin/researchkit））：F4
- researchkit verify.stat_recheck（外部依赖·未安装（research-plugin/researchkit））：K6 独立复核
- vendored: meta-results-sensitivity-analysis（换口径/子集的稳健性结果撰写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 变体预先声明；robustness 量化；<1.0 时必须进局限性

## 关联
- researchkit 技能映射：F4/K6
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
