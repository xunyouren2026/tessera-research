---
name: rp-073-failure-distribution
description: 科研百步流程第 073 步（阶段六：数据分析与解释）。当用户要做「分析失败案例分布」，或明确要求执行科研流程第 073 步时使用。产出：outputs/073_failure_figs/。
---

# SKILL: failure_distribution

> 步骤 073/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
分析失败案例分布

## 输入
062/063

## 输出
失败分布图表+解读

产物路径：`outputs/073_failure_figs/`

## 执行
```bash
python -m research_agent spec 073            # 查看本步真实规格与产物契约
python -m research_agent run 073 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 073             # 真实执行（缺 inputs/073_*.json 会如实 blocked，不代填）
python tests/check_step.py 73                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pandas / matplotlib（包管理器可装）：pip install matplotlib
- researchkit verify.figure_audit（外部依赖·未安装（research-plugin/researchkit））：K3 图表数据须可溯源
- vendored: graph-interpretation（图表解读）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 分布图与原始库可对应；解读不超数据（禁过度归因）

## 关联
- researchkit 技能映射：K3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
