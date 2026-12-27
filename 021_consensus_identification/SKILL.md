---
name: rp-021-consensus-identification
description: 科研百步流程第 021 步（阶段二：系统性文献综述）。当用户要做「识别 3-5 条领域共识」，或明确要求执行科研流程第 021 步时使用。产出：outputs/021_consensus.md。
---

# SKILL: consensus_identification

> 步骤 021/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
识别 3-5 条领域共识

## 输入
020 聚类

## 输出
共识清单（各附 >=2 篇支撑）

产物路径：`outputs/021_consensus.md`

## 执行
```bash
python -m research_agent spec 021            # 查看本步真实规格与产物契约
python -m research_agent run 021 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 021             # 真实执行（缺 inputs/021_*.json 会如实 blocked，不代填）
python tests/check_step.py 21                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit retrieval.synthesis（外部依赖·未安装（research-plugin/researchkit））：C4
- vendored: evidence-level-ranker（证据等级排序）（参考技能·未随本机安装）：—
- vendored: contradictory-findings-resolver（共识/矛盾归因分析）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条共识有独立文献支撑；注明支撑强度（一致/多数）

## 关联
- researchkit 技能映射：C4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
