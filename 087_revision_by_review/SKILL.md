---
name: rp-087-revision-by-review
description: 科研百步流程第 087 步（阶段七：写作与投稿）。当用户要做「按模拟审稿修改，逐条记录改了什么」，或明确要求执行科研流程第 087 步时使用。产出：outputs/087_revision_log.md。
---

# SKILL: revision_by_review

> 步骤 087/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
按模拟审稿修改，逐条记录改了什么

## 输入
086

## 输出
修订稿 + 逐条修改记录

产物路径：`outputs/087_revision_log.md`

## 执行
```bash
python -m research_agent spec 087            # 查看本步真实规格与产物契约
python -m research_agent run 087 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 087             # 真实执行（缺 inputs/087_*.json 会如实 blocked，不代填）
python tests/check_step.py 87                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Git diff（官网/在线服务）：https://git-scm.com
- researchkit writing.response（外部依赖·未安装（research-plugin/researchkit））：G5 结构
- vendored: revision-strategy-planner（修订策略规划）（参考技能·未随本机安装）：—
- vendored: style-journal-rewrite（按期刊风格改写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- major 100% 闭环；minor 有采纳/不采纳理由；修改可 diff

## 关联
- researchkit 技能映射：G5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
