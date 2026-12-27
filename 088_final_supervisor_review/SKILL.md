---
name: rp-088-final-supervisor-review
description: 科研百步流程第 088 步（阶段七：写作与投稿）。当用户要做「导师终审：贡献声明与局限性」，或明确要求执行科研流程第 088 步时使用。产出：outputs/088_final_review.md。
---

# SKILL: final_supervisor_review

> 步骤 088/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师终审：贡献声明与局限性

## 输入
087

## 输出
终审意见 + 修订

产物路径：`outputs/088_final_review.md`

## 执行
```bash
python -m research_agent spec 088            # 查看本步真实规格与产物契约
python -m research_agent run 088 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 088             # 真实执行（缺 inputs/088_*.json 会如实 blocked，不代填）
python tests/check_step.py 88                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.claim_audit（外部依赖·未安装（research-plugin/researchkit））：I1
- vendored: paper-sprint-review（终审多透镜评审（贡献/严谨/写作/编辑）与修订待办）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 贡献声明与 gap/假设对应；局限性覆盖红队清单；作者顺序/署名确认

## 关联
- researchkit 技能映射：I1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
