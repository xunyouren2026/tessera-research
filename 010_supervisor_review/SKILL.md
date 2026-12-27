---
name: rp-010-supervisor-review
description: 科研百步流程第 010 步（阶段一：选题与开题）。当用户要做「导师审阅，记录修改意见」，或明确要求执行科研流程第 010 步时使用。产出：outputs/010_review_notes.md。
---

# SKILL: supervisor_review

> 步骤 010/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师审阅，记录修改意见

## 输入
009 开题报告

## 输出
审阅意见表（逐条+严重度）

产物路径：`outputs/010_review_notes.md`

## 执行
```bash
python -m research_agent spec 010            # 查看本步真实规格与产物契约
python -m research_agent run 010 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 010             # 真实执行（缺 inputs/010_*.json 会如实 blocked，不代填）
python tests/check_step.py 10                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 评审表模板（需人工判断/需自建）：researchkit writing.review_sim(G4) 可做预审稿
- vendored: docx-feedback-tracker（审阅意见追踪）（参考技能·未随本机安装）：—
- vendored: meeting-minutes（组会纪要）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条意见可执行；标注必须改/建议改/讨论

## 关联
- researchkit 技能映射：G4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
