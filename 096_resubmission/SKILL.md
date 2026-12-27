---
name: rp-096-resubmission
description: 科研百步流程第 096 步（阶段八：返修、答辩与结题）。当用户要做「提交返修稿，等待最终决定」，或明确要求执行科研流程第 096 步时使用。产出：outputs/096_resubmission.pdf。
---

# SKILL: resubmission

> 步骤 096/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
提交返修稿，等待最终决定

## 输入
095

## 输出
返修提交回执

产物路径：`outputs/096_resubmission.pdf`

## 执行
```bash
python -m research_agent spec 096            # 查看本步真实规格与产物契约
python -m research_agent run 096 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 096             # 真实执行（缺 inputs/096_*.json 会如实 blocked，不代填）
python tests/check_step.py 96                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 期刊投稿系统（官网/在线服务）：按 venue
- vendored: resubmission-deadline-tracker（返修期限追踪）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 修订版与回复信一一对应；提交记录存档

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
