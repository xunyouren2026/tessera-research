---
name: rp-025-supervisor-review-review
description: 科研百步流程第 025 步（阶段二：系统性文献综述）。当用户要做「导师审阅综述，检查矛盾根源理解」，或明确要求执行科研流程第 025 步时使用。产出：outputs/025_review_notes.md。
---

# SKILL: supervisor_review_review

> 步骤 025/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师审阅综述，检查矛盾根源理解

## 输入
024

## 输出
审阅意见 + 修订版

产物路径：`outputs/025_review_notes.md`

## 执行
```bash
python -m research_agent spec 025            # 查看本步真实规格与产物契约
python -m research_agent run 025 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 025             # 真实执行（缺 inputs/025_*.json 会如实 blocked，不代填）
python tests/check_step.py 25                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 评审表（需人工判断/需自建）：—
- researchkit writing.review_sim（外部依赖·未安装（research-plugin/researchkit））：G4 review_sim 预审稿
- vendored: docx-feedback-tracker（审阅意见追踪）（参考技能·未随本机安装）：—
- vendored: academic-norm-review（学术规范审查）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 导师对矛盾根源的理解确认；未解决矛盾进入 075 讨论议程

## 关联
- researchkit 技能映射：G4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
