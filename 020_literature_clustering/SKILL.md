---
name: rp-020-literature-clustering
description: 科研百步流程第 020 步（阶段二：系统性文献综述）。当用户要做「按问题类型和方法类型聚类」，或明确要求执行科研流程第 020 步时使用。产出：outputs/020_clusters.md。
---

# SKILL: literature_clustering

> 步骤 020/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
按问题类型和方法类型聚类

## 输入
019 提取表

## 输出
聚类图谱（问题×方法矩阵）

产物路径：`outputs/020_clusters.md`

## 执行
```bash
python -m research_agent spec 020            # 查看本步真实规格与产物契约
python -m research_agent run 020 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 020             # 真实执行（缺 inputs/020_*.json 会如实 blocked，不代填）
python tests/check_step.py 20                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit retrieval.synthesis（外部依赖·未安装（research-plugin/researchkit））：C4 synthesis_map
- LLM 辅助打标（需人工判断/需自建）：标签体系先冻结后使用
- vendored: citation-network（引文网络）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每篇归入至少一个簇；簇名可被领域外读者理解

## 关联
- researchkit 技能映射：C4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
