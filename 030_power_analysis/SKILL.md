---
name: rp-030-power-analysis
description: 科研百步流程第 030 步（阶段三：研究设计与预实验）。当用户要做「估算样本量/统计功效」，或明确要求执行科研流程第 030 步时使用。产出：outputs/030_power.md。
---

# SKILL: power_analysis

> 步骤 030/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
估算样本量/统计功效

## 输入
027 指标 + 预期效应量

## 输出
样本量计算报告

产物路径：`outputs/030_power.md`

## 执行
```bash
python -m research_agent spec 030            # 查看本步真实规格与产物契约
python -m research_agent run 030 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 030             # 真实执行（缺 inputs/030_*.json 会如实 blocked，不代填）
python tests/check_step.py 30                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- G*Power（官网/在线服务）：https://www.psychologie.hhu.de/gpower
- statsmodels（包管理器可装）：pip install statsmodels
- researchkit design.power（外部依赖·未安装（research-plugin/researchkit））：D4 power_analysis
- vendored: sample-size-basic（样本量估算）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 报告 alpha/power/效应量来源；标注近似方法；结论=所需最小样本量

## 关联
- researchkit 技能映射：D4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
