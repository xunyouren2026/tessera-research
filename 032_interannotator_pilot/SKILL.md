---
name: rp-032-interannotator-pilot
description: 科研百步流程第 032 步（阶段三：研究设计与预实验）。当用户要做「2 人预标注，计算 Cohen's kappa」，或明确要求执行科研流程第 032 步时使用。产出：outputs/032_kappa.json。
---

# SKILL: interannotator_pilot

> 步骤 032/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
2 人预标注，计算 Cohen's kappa

## 输入
031 手册 + 抽样数据

## 输出
一致性报告

产物路径：`outputs/032_kappa.json`

## 执行
```bash
python -m research_agent spec 032            # 查看本步真实规格与产物契约
python -m research_agent run 032 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 032             # 真实执行（缺 inputs/032_*.json 会如实 blocked，不代填）
python tests/check_step.py 32                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- sklearn（包管理器可装）：from sklearn.metrics import cohen_kappa_score
- statsmodels（包管理器可装）：pip install statsmodels
- vendored: statistical-analysis（标注一致性统计（Cohen kappa 等））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- kappa 达标（领域惯例，如 >=0.7）或不达标有修订计划

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
