---
name: rp-078-red-team-review
description: 科研百步流程第 078 步（阶段六：数据分析与解释）。当用户要做「同组红队审阅：挑过度推断」，或明确要求执行科研流程第 078 步时使用。产出：outputs/078_redteam.md。
---

# SKILL: red_team_review

> 步骤 078/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
同组红队审阅：挑过度推断

## 输入
076/077

## 输出
红队意见清单

产物路径：`outputs/078_redteam.md`

## 执行
```bash
python -m research_agent spec 078            # 查看本步真实规格与产物契约
python -m research_agent run 078 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 078             # 真实执行（缺 inputs/078_*.json 会如实 blocked，不代填）
python tests/check_step.py 78                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.review_sim（外部依赖·未安装（research-plugin/researchkit））：G4
- researchkit verify.strength（外部依赖·未安装（research-plugin/researchkit））：K9 主张强度匹配
- vendored: scientific-critical-thinking（红队批判性思维）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条过度推断有位置与改法；区分「证据不支持」与「表述过强」

## 关联
- researchkit 技能映射：G4/K9
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
