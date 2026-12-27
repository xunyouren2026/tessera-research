---
name: rp-007-subquestions-hypotheses
description: 科研百步流程第 007 步（阶段一：选题与开题）。当用户要做「拆 2-3 个子问题，对应可检验假设 H0/H1」，或明确要求执行科研流程第 007 步时使用。产出：outputs/007_hypotheses.json。
---

# SKILL: subquestions_hypotheses

> 步骤 007/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
拆 2-3 个子问题，对应可检验假设 H0/H1

## 输入
006 主问题

## 输出
子问题列表 + 假设表

产物路径：`outputs/007_hypotheses.json`

## 执行
```bash
python -m research_agent spec 007            # 查看本步真实规格与产物契约
python -m research_agent run 007 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 007             # 真实执行（缺 inputs/007_*.json 会如实 blocked，不代填）
python tests/check_step.py 7                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit design.hypothesis（外部依赖·未安装（research-plugin/researchkit））：D1 hypothesis_formulate
- vendored: hypothesis-generation（假设生成）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个子问题有方向性假设；假设可被 026-038 的设计检验

## 关联
- researchkit 技能映射：D1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
