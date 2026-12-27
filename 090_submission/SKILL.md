---
name: rp-090-submission
description: 科研百步流程第 090 步（阶段七：写作与投稿）。当用户要做「提交投稿系统，记录稿件编号」，或明确要求执行科研流程第 090 步时使用。产出：outputs/090_submission_receipt.pdf。
---

# SKILL: submission

> 步骤 090/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
提交投稿系统，记录稿件编号

## 输入
089

## 输出
投稿回执 + 稿件编号

产物路径：`outputs/090_submission_receipt.pdf`

## 执行
```bash
python -m research_agent spec 090            # 查看本步真实规格与产物契约
python -m research_agent run 090 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 090             # 真实执行（缺 inputs/090_*.json 会如实 blocked，不代填）
python tests/check_step.py 90                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 期刊投稿系统（官网/在线服务）：按 venue（Editorial Manager/ScholarOne 等）
- vendored: blind-review-sanitizer（双盲匿名化）（参考技能·未随本机安装）：—
- vendored: cover-letter-drafter（投稿信起草）（参考技能·未随本机安装）：—
- vendored: arxiv-preflight（投稿前预检）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 回执存档；作者信息与贡献声明一致；提交时间记录

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
