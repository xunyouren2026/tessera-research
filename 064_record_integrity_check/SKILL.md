---
name: rp-064-record-integrity-check
description: 科研百步流程第 064 步（阶段五：正式实验/数据收集）。当用户要做「检查每条结果是否有输入/输出/环境/时间」，或明确要求执行科研流程第 064 步时使用。产出：outputs/064_integrity_report.json。
---

# SKILL: record_integrity_check

> 步骤 064/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
检查每条结果是否有输入/输出/环境/时间

## 输入
057/058

## 输出
完整性检查报告

产物路径：`outputs/064_integrity_report.json`

## 执行
```bash
python -m research_agent spec 064            # 查看本步真实规格与产物契约
python -m research_agent run 064 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 064             # 真实执行（缺 inputs/064_*.json 会如实 blocked，不代填）
python tests/check_step.py 64                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.data_integrity（外部依赖·未安装（research-plugin/researchkit））：K8 data_integrity_check
- vendored: reproducibility-check（可复现性检查）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 100% 结果记录四要素齐全；缺一项即标记不可复现

## 关联
- researchkit 技能映射：K8
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
