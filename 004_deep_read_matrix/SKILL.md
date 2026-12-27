---
name: rp-004-deep-read-matrix
description: 科研百步流程第 004 步（阶段一：选题与开题）。当用户要做「精读 10-15 篇，提取问题-方法-结论-局限四列矩阵」，或明确要求执行科研流程第 004 步时使用。产出：outputs/004_read_matrix.csv。
---

# SKILL: deep_read_matrix

> 步骤 004/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
精读 10-15 篇，提取问题-方法-结论-局限四列矩阵

## 输入
003 的相关文献

## 输出
文献矩阵（每篇一行四列）

产物路径：`outputs/004_read_matrix.csv`

## 执行
```bash
python -m research_agent spec 004            # 查看本步真实规格与产物契约
python -m research_agent run 004 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 004             # 真实执行（缺 inputs/004_*.json 会如实 blocked，不代填）
python tests/check_step.py 4                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Zotero（官网/在线服务）：https://www.zotero.org/download
- researchkit.extras.pylibs.zotero_lib（PyPI 小库·未安装（按需 pip））：Zotero 本地库条目读写适配器
- vendored: pdf（参考技能·未随本机安装）：—
- researchkit retrieval.extract（外部依赖·未安装（research-plugin/researchkit））：C3 结构化提取
- vendored: literature-extensive-read（文献泛读）（参考技能·未随本机安装）：—
- vendored: literature-close-read（文献精读）（参考技能·未随本机安装）：—
- vendored: citation-chasing-mapping（引文追溯）（参考技能·未随本机安装）：—
- vendored: acronym-unpacker（缩略语解释）（参考技能·未随本机安装）：—
- vendored: concept-explainer（概念解释）（参考技能·未随本机安装）：—
- vendored: reference-finder（参考文献查找）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 矩阵行数 >= 10；每行四列非空；局限列来自原文而非推测

## 关联
- researchkit 技能映射：C3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
