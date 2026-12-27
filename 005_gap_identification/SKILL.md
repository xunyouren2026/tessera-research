---
name: rp-005-gap-identification
description: 科研百步流程第 005 步（阶段一：选题与开题）。当用户要做「归纳三类 gap：没人做过/做过有缺陷/新场景未验证」，或明确要求执行科研流程第 005 步时使用。产出：outputs/005_gap_list.json。
---

# SKILL: gap_identification

> 步骤 005/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
归纳三类 gap：没人做过/做过有缺陷/新场景未验证

## 输入
004 文献矩阵

## 输出
gap 清单（类型+支撑文献+理由）

产物路径：`outputs/005_gap_list.json`

## 执行
```bash
python -m research_agent spec 005            # 查看本步真实规格与产物契约
python -m research_agent run 005 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 005             # 真实执行（缺 inputs/005_*.json 会如实 blocked，不代填）
python tests/check_step.py 5                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit question.gap（外部依赖·未安装（research-plugin/researchkit））：B1 gap_identify
- LLM 辅助归纳（需人工判断/需自建）：必须附文献证据，禁无源 gap
- vendored: translational-gap-analyzer（转化缺口分析）（参考技能·未随本机安装）：—
- vendored: target-novelty-scorer（选题新颖性评分）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条 gap 有支撑文献或明确的空白论证；三类中至少覆盖两类

## 关联
- researchkit 技能映射：B1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
