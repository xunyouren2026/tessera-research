---
name: rp-069-descriptive-stats
description: 科研百步流程第 069 步（阶段六：数据分析与解释）。当用户要做「描述统计：准确率/召回率/拒答率/幻觉率」，或明确要求执行科研流程第 069 步时使用。产出：outputs/069_descriptive.csv。
---

# SKILL: descriptive_stats

> 步骤 069/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
描述统计：准确率/召回率/拒答率/幻觉率

## 输入
057/058

## 输出
描述统计表

产物路径：`outputs/069_descriptive.csv`

## 执行
```bash
python -m research_agent spec 069            # 查看本步真实规格与产物契约
python -m research_agent run 069 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 069             # 真实执行（缺 inputs/069_*.json 会如实 blocked，不代填）
python tests/check_step.py 69                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pandas / scipy（包管理器可装）：pip install pandas scipy
- researchkit analysis.explore（外部依赖·未安装（research-plugin/researchkit））：F1
- vendored: data-stats-analysis（数据统计分析）（参考技能·未随本机安装）：—
- vendored: experimental-data-analysis（实验数据分析）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 主指标+分布同报；样本量透明；不选择性报告子集

## 关联
- researchkit 技能映射：F1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
