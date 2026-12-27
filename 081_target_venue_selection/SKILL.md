---
name: rp-081-target-venue-selection
description: 科研百步流程第 081 步（阶段七：写作与投稿）。当用户要做「确定目标期刊/会议，下载模板与指南」，或明确要求执行科研流程第 081 步时使用。产出：outputs/081_venue.md。
---

# SKILL: target_venue_selection

> 步骤 081/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
确定目标期刊/会议，下载模板与指南

## 输入
080 确认稿

## 输出
目标 venue + 模板 + 指南摘要

产物路径：`outputs/081_venue.md`

## 执行
```bash
python -m research_agent spec 081            # 查看本步真实规格与产物契约
python -m research_agent run 081 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 081             # 真实执行（缺 inputs/081_*.json 会如实 blocked，不代填）
python tests/check_step.py 81                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 期刊/会议官网（官网/在线服务）：按领域检索（IEEE/ACM/Springer/Nature 等）
- Overleaf 模板库（官网/在线服务）：https://www.overleaf.com/latex/templates
- vendored: journal-matchmaker（期刊匹配）（参考技能·未随本机安装）：—
- vendored: venue-templates（会议模板库）（参考技能·未随本机安装）：—
- vendored: journal-latest-issue（期刊最新动态）（参考技能·未随本机安装）：—
- vendored: journal-skills（期刊技能库）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- scope 匹配本研究成果；格式要求清单化；备选 venue 一个

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
