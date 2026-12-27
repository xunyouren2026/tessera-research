---
name: rp-083-abstract-intro
description: 科研百步流程第 083 步（阶段七：写作与投稿）。当用户要做「写摘要与引言：问题/别人做到哪/贡献」，或明确要求执行科研流程第 083 步时使用。产出：outputs/083_abstract_intro.md。
---

# SKILL: abstract_intro

> 步骤 083/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写摘要与引言：问题/别人做到哪/贡献

## 输入
082

## 输出
摘要 + 引言

产物路径：`outputs/083_abstract_intro.md`

## 执行
```bash
python -m research_agent spec 083            # 查看本步真实规格与产物契约
python -m research_agent run 083 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 083             # 真实执行（缺 inputs/083_*.json 会如实 blocked，不代填）
python tests/check_step.py 83                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.argument（外部依赖·未安装（research-plugin/researchkit））：G2
- researchkit writing.outline（外部依赖·未安装（research-plugin/researchkit））：G1
- vendored: abstract-trimmer（摘要精简）（参考技能·未随本机安装）：—
- vendored: key-takeaways（要点提炼）（参考技能·未随本机安装）：—
- vendored: lay-summary-gen（通俗摘要生成）（参考技能·未随本机安装）：—
- vendored: scientific-writing（学术写作）（参考技能·未随本机安装）：—
- vendored: title-and-abstract-optimizer（标题摘要优化）（参考技能·未随本机安装）：—
- vendored: introduction-logic-builder（引言逻辑构建）（参考技能·未随本机安装）：—
- vendored: conference-abstract-adaptor（会议摘要改写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 摘要含问题-方法-结果-结论四句；引言三段式（重要性-局限-贡献）

## 关联
- researchkit 技能映射：G1/G2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
