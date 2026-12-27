---
name: rp-034-pilot-experiment
description: 科研百步流程第 034 步（阶段三：研究设计与预实验）。当用户要做「小样本跑通完整链路」，或明确要求执行科研流程第 034 步时使用。产出：outputs/034_pilot_logs/。
---

# SKILL: pilot_experiment

> 步骤 034/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
小样本跑通完整链路

## 输入
033 + 029 数据

## 输出
pilot 运行记录 + 产物

产物路径：`outputs/034_pilot_logs/`

## 执行
```bash
python -m research_agent spec 034            # 查看本步真实规格与产物契约
python -m research_agent run 034 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 034             # 真实执行（缺 inputs/034_*.json 会如实 blocked，不代填）
python tests/check_step.py 34                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Jupyter（包管理器可装）：pip install jupyter
- researchkit execution.runner（外部依赖·未安装（research-plugin/researchkit））：E1 experiment_run
- vendored: academic-pipeline（端到端流水线编排）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 端到端跑通；每步有日志；失败有记录（不静默）

## 关联
- researchkit 技能映射：E1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
