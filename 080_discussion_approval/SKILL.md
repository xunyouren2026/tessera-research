---
name: rp-080-discussion-approval
description: 科研百步流程第 080 步（阶段六：数据分析与解释）。当用户要做「导师确认结论强度匹配证据强度」，或明确要求执行科研流程第 080 步时使用。产出：outputs/080_approval.md。
---

# SKILL: discussion_approval

> 步骤 080/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师确认结论强度匹配证据强度

## 输入
079

## 输出
讨论确认记录

产物路径：`outputs/080_approval.md`

## 执行
```bash
python -m research_agent spec 080            # 查看本步真实规格与产物契约
python -m research_agent run 080 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 080             # 真实执行（缺 inputs/080_*.json 会如实 blocked，不代填）
python tests/check_step.py 80                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.claim_audit（外部依赖·未安装（research-plugin/researchkit））：I1 claim_evidence_audit
- vendored: docx-feedback-tracker（导师对讨论章节的确认意见轮次追踪）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 导师逐条确认主张-证据匹配；未匹配项不进投稿稿

## 关联
- researchkit 技能映射：I1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
