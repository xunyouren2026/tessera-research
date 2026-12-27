---
name: rp-024-review-synthesis
description: 科研百步流程第 024 步（阶段二：系统性文献综述）。当用户要做「按「问题—共识—矛盾—空白」组织综述」，或明确要求执行科研流程第 024 步时使用。产出：outputs/024_review_draft.md。
---

# SKILL: review_synthesis

> 步骤 024/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
按「问题—共识—矛盾—空白」组织综述

## 输入
019-023

## 输出
综述地图/章节稿

产物路径：`outputs/024_review_draft.md`

## 执行
```bash
python -m research_agent spec 024            # 查看本步真实规格与产物契约
python -m research_agent run 024 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 024             # 真实执行（缺 inputs/024_*.json 会如实 blocked，不代填）
python tests/check_step.py 24                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.render（外部依赖·未安装（research-plugin/researchkit））：分级渲染
- Overleaf（官网/在线服务）：https://www.overleaf.com
- vendored: systematic-review（综述写作）（参考技能·未随本机安装）：—
- vendored: literature-review（文献综述撰写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 四段结构齐全；不按作者罗列；每段可回溯到具体文献

## 关联
- researchkit 技能映射：G2/report
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
