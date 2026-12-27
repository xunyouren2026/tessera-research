---
name: rp-100-final-defense
description: 科研百步流程第 100 步（阶段八：返修、答辩与结题）。当用户要做「正式答辩，记录评委问题；修订并提交学位论文终稿」，或明确要求执行科研流程第 100 步时使用。产出：outputs/100_final_thesis.pdf。
---

# SKILL: final_defense

> 步骤 100/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
正式答辩，记录评委问题；修订并提交学位论文终稿

## 输入
099 + 097

## 输出
答辩记录 + 论文终稿提交回执

产物路径：`outputs/100_final_thesis.pdf`

## 执行
```bash
python -m research_agent spec 100            # 查看本步真实规格与产物契约
python -m research_agent run 100 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 100             # 真实执行（缺 inputs/100_*.json 会如实 blocked，不代填）
python tests/check_step.py 100                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit defense.format（外部依赖·未安装（research-plugin/researchkit））：H4 thesis_format
- 学校学位系统（官网/在线服务）：按机构
- vendored: slide-deck-for-lab-meeting（答辩幻灯片构建）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 评委问题逐条记录；修订项闭环；终稿按学校系统提交并存档

## 关联
- researchkit 技能映射：H4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
