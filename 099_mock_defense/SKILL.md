---
name: rp-099-mock-defense
description: 科研百步流程第 099 步（阶段八：返修、答辩与结题）。当用户要做「2 次模拟答辩，记录被问住的问题并补答案」，或明确要求执行科研流程第 099 步时使用。产出：outputs/099_mock_defense.md。
---

# SKILL: mock_defense

> 步骤 099/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
2 次模拟答辩，记录被问住的问题并补答案

## 输入
098 + 091 QA 库

## 输出
模拟答辩记录 + 补答

产物路径：`outputs/099_mock_defense.md`

## 执行
```bash
python -m research_agent spec 099            # 查看本步真实规格与产物契约
python -m research_agent run 099 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 099             # 真实执行（缺 inputs/099_*.json 会如实 blocked，不代填）
python tests/check_step.py 99                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit defense.simulate（外部依赖·未安装（research-plugin/researchkit））：H3
- vendored: journal-club-presenter（组会/模拟答辩）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 两轮完整计时；被问住问题 100% 有补答或预案

## 关联
- researchkit 技能映射：H3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
