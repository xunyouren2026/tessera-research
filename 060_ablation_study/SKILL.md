---
name: rp-060-ablation-study
description: 科研百步流程第 060 步（阶段五：正式实验/数据收集）。当用户要做「消融实验：去掉关键模块分别跑」，或明确要求执行科研流程第 060 步时使用。产出：outputs/060_ablation.json。
---

# SKILL: ablation_study

> 步骤 060/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
消融实验：去掉关键模块分别跑

## 输入
046 改进实现

## 输出
消融结果矩阵

产物路径：`outputs/060_ablation.json`

## 执行
```bash
python -m research_agent spec 060            # 查看本步真实规格与产物契约
python -m research_agent run 060 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 060             # 真实执行（缺 inputs/060_*.json 会如实 blocked，不代填）
python tests/check_step.py 60                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 自建脚本（需人工判断/需自建）：配合 researchkit infra.registry(M3) 登记每轮
- researchkit analysis.sensitivity（外部依赖·未安装（research-plugin/researchkit））：F4 sensitivity_run 消融/敏感性分析
- vendored: meta-results-sensitivity-analysis（消融实验结果矩阵整理与敏感性表述）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个关键模块一次消融；其余条件与主实验一致；模块清单预先声明

## 关联
- researchkit 技能映射：F4/M3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
