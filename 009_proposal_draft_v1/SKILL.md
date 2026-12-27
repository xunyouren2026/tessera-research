---
name: rp-009-proposal-draft-v1
description: 科研百步流程第 009 步（阶段一：选题与开题）。当用户要做「写开题报告初稿（问题/假设/方法/贡献/时间线）」，或明确要求执行科研流程第 009 步时使用。产出：outputs/009_proposal_v1.pdf。
---

# SKILL: proposal_draft_v1

> 步骤 009/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写开题报告初稿（问题/假设/方法/贡献/时间线）

## 输入
005-008 全部输出

## 输出
2-5 页开题报告

产物路径：`outputs/009_proposal_v1.pdf`

## 执行
```bash
python -m research_agent spec 009            # 查看本步真实规格与产物契约
python -m research_agent run 009 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 009             # 真实执行（缺 inputs/009_*.json 会如实 blocked，不代填）
python tests/check_step.py 9                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf（官网/在线服务）：https://www.overleaf.com
- researchkit question.proposal（外部依赖·未安装（research-plugin/researchkit））：B3 proposal_draft
- vendored: research-proposal-generator（开题报告生成）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 五要素齐全；时间线按月分解；贡献声明与 gap 一一对应

## 关联
- researchkit 技能映射：B3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
