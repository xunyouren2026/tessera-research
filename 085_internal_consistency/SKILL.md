---
name: rp-085-internal-consistency
description: 科研百步流程第 085 步（阶段七：写作与投稿）。当用户要做「检查正文数字与表格/图一致」，或明确要求执行科研流程第 085 步时使用。产出：outputs/085_consistency.json。
---

# SKILL: internal_consistency

> 步骤 085/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
检查正文数字与表格/图一致

## 输入
082

## 输出
一致性报告

产物路径：`outputs/085_consistency.json`

## 执行
```bash
python -m research_agent spec 085            # 查看本步真实规格与产物契约
python -m research_agent run 085 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 085             # 真实执行（缺 inputs/085_*.json 会如实 blocked，不代填）
python tests/check_step.py 85                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.consistency（外部依赖·未安装（research-plugin/researchkit））：G6
- researchkit verify.text_consistency（外部依赖·未安装（research-plugin/researchkit））：K2
- researchkit verify.figure_audit（外部依赖·未安装（research-plugin/researchkit））：K3
- vendored: semantic-consistency-auditor（语义一致性审计）（参考技能·未随本机安装）：—
- vendored: figure-reference-checker（图表引用核查）（参考技能·未随本机安装）：—
- vendored: consistency-checker-across-manuscript（全文一致性核查）（参考技能·未随本机安装）：—
- vendored: chart-style-unifier（图表风格统一）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 正文-表-图-摘要四层数字一致；不一致项 100% 修复

## 关联
- researchkit 技能映射：G6/K2/K3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
