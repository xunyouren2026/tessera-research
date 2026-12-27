---
name: rp-027-metric-definition
description: 科研百步流程第 027 步（阶段三：研究设计与预实验）。当用户要做「定义指标与计算公式」，或明确要求执行科研流程第 027 步时使用。产出：outputs/027_metrics.md。
---

# SKILL: metric_definition

> 步骤 027/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
定义指标与计算公式

## 输入
026 变量表

## 输出
指标字典（公式+取值范围+解读方向）

产物路径：`outputs/027_metrics.md`

## 执行
```bash
python -m research_agent spec 027            # 查看本步真实规格与产物契约
python -m research_agent run 027 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 027             # 真实执行（缺 inputs/027_*.json 会如实 blocked，不代填）
python tests/check_step.py 27                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.units（外部依赖·未安装（research-plugin/researchkit））：K5 量纲检查（如涉物理量）
- vendored: math-deriv（指标公式严格推导）（参考技能·未随本机安装）：—
- vendored: endpoint-definition-designer（终点指标定义设计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个指标有公式；主指标唯一且预先声明（防事后换指标）

## 关联
- researchkit 技能映射：K5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
