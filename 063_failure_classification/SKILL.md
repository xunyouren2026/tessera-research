---
name: rp-063-failure-classification
description: 科研百步流程第 063 步（阶段五：正式实验/数据收集）。当用户要做「失败案例分类统计」，或明确要求执行科研流程第 063 步时使用。产出：outputs/063_failure_distribution.csv。
---

# SKILL: failure_classification

> 步骤 063/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
失败案例分类统计

## 输入
062

## 输出
失败类型分布表

产物路径：`outputs/063_failure_distribution.csv`

## 执行
```bash
python -m research_agent spec 063            # 查看本步真实规格与产物契约
python -m research_agent run 063 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 063             # 真实执行（缺 inputs/063_*.json 会如实 blocked，不代填）
python tests/check_step.py 63                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pandas（包管理器可装）：pip install pandas
- vendored: protocol-deviation-classifier（失败案例/偏差分类统计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 分类体系先定义后归类；每类有计数与代表案例

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
