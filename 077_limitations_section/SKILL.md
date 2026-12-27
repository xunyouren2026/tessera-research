---
name: rp-077-limitations-section
description: 科研百步流程第 077 步（阶段六：数据分析与解释）。当用户要做「写局限性：样本、范围、主观性、版本依赖」，或明确要求执行科研流程第 077 步时使用。产出：outputs/077_limitations.md。
---

# SKILL: limitations_section

> 步骤 077/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写局限性：样本、范围、主观性、版本依赖

## 输入
072/074/075 + 全部 flag

## 输出
局限性章节

产物路径：`outputs/077_limitations.md`

## 执行
```bash
python -m research_agent spec 077            # 查看本步真实规格与产物契约
python -m research_agent run 077 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 077             # 真实执行（缺 inputs/077_*.json 会如实 blocked，不代填）
python tests/check_step.py 77                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.limitation（外部依赖·未安装（research-plugin/researchkit））：G3 limitation_write
- vendored: study-limitations-drafter（局限性撰写）（参考技能·未随本机安装）：—
- vendored: limitation-and-risk-writer（局限与风险撰写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 至少覆盖四类；每条局限对应证据；审稿人必问项先自答

## 关联
- researchkit 技能映射：G3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
