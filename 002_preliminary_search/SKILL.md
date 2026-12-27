---
name: rp-002-preliminary-search
description: 科研百步流程第 002 步（阶段一：选题与开题）。当用户要做「3-5 组关键词初步检索，记录检索式与命中量」，或明确要求执行科研流程第 002 步时使用。产出：outputs/002_search_log.md。
---

# SKILL: preliminary_search

> 步骤 002/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
3-5 组关键词初步检索，记录检索式与命中量

## 输入
宽泛方向

## 输出
检索式列表 + 各库命中量记录

产物路径：`outputs/002_search_log.md`

## 执行
```bash
python -m research_agent spec 002            # 查看本步真实规格与产物契约
python -m research_agent run 002 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 002             # 真实执行（缺 inputs/002_*.json 会如实 blocked，不代填）
python tests/check_step.py 2                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Semantic Scholar API（官网/在线服务）：https://api.semanticscholar.org
- OpenAlex API（官网/在线服务）：https://api.openalex.org
- researchkit.extras.pylibs.arxiv_lib（PyPI 小库·未安装（按需 pip））：arxiv 元数据检索适配器
- researchkit.extras.pylibs.crossref（PyPI 小库·未安装（按需 pip））：Crossref/DOI 元数据检索
- researchkit retrieval.search（外部依赖·未安装（research-plugin/researchkit））：router.call('A1', query=..., corpus=...)
- vendored: research-hotspot-analysis（研究热点分析）（参考技能·未随本机安装）：—
- vendored: keyword-velocity-tracker（关键词增速追踪）（参考技能·未随本机安装）：—
- vendored: deep-research（深度调研流水线）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每组关键词记录数据库、检索式、时间窗、命中量；命中量级可支撑判断冷热

## 关联
- researchkit 技能映射：A1/C1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
