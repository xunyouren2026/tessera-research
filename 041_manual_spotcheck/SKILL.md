---
name: rp-041-manual-spotcheck
description: 科研百步流程第 041 步（阶段四：数据/材料准备与系统实现）。当用户要做「人工抽检结构化结果，记录错误类型」，或明确要求执行科研流程第 041 步时使用。产出：outputs/041_spotcheck.md。
---

# SKILL: manual_spotcheck

> 步骤 041/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
人工抽检结构化结果，记录错误类型

## 输入
040

## 输出
抽检报告（错误类型计数）

产物路径：`outputs/041_spotcheck.md`

## 执行
```bash
python -m research_agent spec 041            # 查看本步真实规格与产物契约
python -m research_agent run 041 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 041             # 真实执行（缺 inputs/041_*.json 会如实 blocked，不代填）
python tests/check_step.py 41                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.sampling（外部依赖·未安装（research-plugin/researchkit））：seeded_sample 可复现抽检抽样
- vendored: xlsx（参考技能·未随本机安装）：—
- vendored: outlier-detection-handler（离群值处理）（参考技能·未随本机安装）：—
- vendored: spreadsheet-ops（表格操作）（参考技能·未随本机安装）：—
- vendored: quality-assessment（质量评估）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 抽样比例与方法成文；错误类型可归类；错误率透明

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
