---
name: rp-011-proposal-revision
description: 科研百步流程第 011 步（阶段一：选题与开题）。当用户要做「按意见修改，补方法论证」，或明确要求执行科研流程第 011 步时使用。产出：outputs/011_proposal_v2.pdf。
---

# SKILL: proposal_revision

> 步骤 011/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
按意见修改，补方法论证

## 输入
009 + 010

## 输出
开题报告 v2

产物路径：`outputs/011_proposal_v2.pdf`

## 执行
```bash
python -m research_agent spec 011            # 查看本步真实规格与产物契约
python -m research_agent run 011 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 011             # 真实执行（缺 inputs/011_*.json 会如实 blocked，不代填）
python tests/check_step.py 11                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 研究记录留痕（外部依赖·未安装（research-plugin/researchkit））：collab.decision_log
- vendored: doc-coauthoring（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 必须改项 100% 闭环；建议改项有采纳/不采纳理由

## 关联
- researchkit 技能映射：decision_log
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
