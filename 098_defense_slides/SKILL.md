---
name: rp-098-defense-slides
description: 科研百步流程第 098 步（阶段八：返修、答辩与结题）。当用户要做「准备答辩 PPT：问题—方法—贡献—局限」，或明确要求执行科研流程第 098 步时使用。产出：outputs/098_slides.pdf。
---

# SKILL: defense_slides

> 步骤 098/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
准备答辩 PPT：问题—方法—贡献—局限

## 输入
097

## 输出
答辩 slides

产物路径：`outputs/098_slides.pdf`

## 执行
```bash
python -m research_agent spec 098            # 查看本步真实规格与产物契约
python -m research_agent run 098 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 098             # 真实执行（缺 inputs/098_*.json 会如实 blocked，不代填）
python tests/check_step.py 98                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- PowerPoint / Keynote / LaTeX Beamer（官网/在线服务）：https://www.overleaf.com
- vendored: pptx（参考技能·未随本机安装）：—
- researchkit defense.slides（外部依赖·未安装（research-plugin/researchkit））：H2 slide_build
- vendored: presentation-hook（演示钩子）（参考技能·未随本机安装）：—
- vendored: poster-storyline-builder（答辩海报叙事构建）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 结构四段式；一页一事；局限单独成页；时长可控

## 关联
- researchkit 技能映射：H2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
