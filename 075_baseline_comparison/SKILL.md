---
name: rp-075-baseline-comparison
description: 科研百步流程第 075 步（阶段六：数据分析与解释）。当用户要做「与已有工作对比，定位本研究位置」，或明确要求执行科研流程第 075 步时使用。产出：outputs/075_baseline_table.md。
---

# SKILL: baseline_comparison

> 步骤 075/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
与已有工作对比，定位本研究位置

## 输入
070 + 022 矛盾 + 外部文献

## 输出
对比表

产物路径：`outputs/075_baseline_table.md`

## 执行
```bash
python -m research_agent spec 075            # 查看本步真实规格与产物契约
python -m research_agent run 075 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 075             # 真实执行（缺 inputs/075_*.json 会如实 blocked，不代填）
python tests/check_step.py 75                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.baseline（外部依赖·未安装（research-plugin/researchkit））：I3 baseline_compare
- vendored: comparison-table-gen（对比表生成）（参考技能·未随本机安装）：—
- vendored: scholar-evaluation（已有工作评估定位）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 同条件对比声明；缺基线时明说「无法比较」而非暗示更优

## 关联
- researchkit 技能映射：I3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
