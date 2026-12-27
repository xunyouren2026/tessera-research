---
name: rp-092-review-classification
description: 科研百步流程第 092 步（阶段七：写作与投稿）。当用户要做「收到审稿意见，分类：必须改/可讨论/不同意」，或明确要求执行科研流程第 092 步时使用。产出：outputs/092_review_classification.md。
---

# SKILL: review_classification

> 步骤 092/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
收到审稿意见，分类：必须改/可讨论/不同意

## 输入
审稿意见

## 输出
意见分类表

产物路径：`outputs/092_review_classification.md`

## 执行
```bash
python -m research_agent spec 092            # 查看本步真实规格与产物契约
python -m research_agent run 092 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 092             # 真实执行（缺 inputs/092_*.json 会如实 blocked，不代填）
python tests/check_step.py 92                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.conflict（外部依赖·未安装（research-plugin/researchkit））：I4 裁决规则参考
- vendored: revision-strategy-planner（审稿意见按必须改/可讨论/不同意分类并排优先级）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条意见三类之一；不同意项准备证据链；分类结果经导师确认

## 关联
- researchkit 技能映射：I4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
