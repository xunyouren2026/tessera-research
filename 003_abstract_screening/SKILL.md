---
name: rp-003-abstract-screening
description: 科研百步流程第 003 步（阶段一：选题与开题）。当用户要做「扫读 30-50 篇摘要，标记相关/可能相关/不相关」，或明确要求执行科研流程第 003 步时使用。产出：outputs/003_abstract_screening.csv。
---

# SKILL: abstract_screening

> 步骤 003/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
扫读 30-50 篇摘要，标记相关/可能相关/不相关

## 输入
002 检索结果

## 输出
带相关性标记的摘要清单

产物路径：`outputs/003_abstract_screening.csv`

## 执行
```bash
python -m research_agent spec 003            # 查看本步真实规格与产物契约
python -m research_agent run 003 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 003             # 真实执行（缺 inputs/003_*.json 会如实 blocked，不代填）
python tests/check_step.py 3                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- vendored: sr-screener（参考技能·未随本机安装）：—
- Zotero（官网/在线服务）：https://www.zotero.org/download
- researchkit.extras.pylibs.zotero_lib（PyPI 小库·未安装（按需 pip））：Zotero 本地库条目读写适配器
- vendored: abstract-summarizer（摘要归纳）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每篇有三档标记之一；相关+可能相关合计 >= 10 篇

## 关联
- researchkit 技能映射：C2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
