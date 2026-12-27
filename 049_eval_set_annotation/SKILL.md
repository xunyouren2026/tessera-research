---
name: rp-049-eval-set-annotation
description: 科研百步流程第 049 步（阶段四：数据/材料准备与系统实现）。当用户要做「人工标注评估集」，或明确要求执行科研流程第 049 步时使用。产出：outputs/049_annotations_v1.json。
---

# SKILL: eval_set_annotation

> 步骤 049/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
人工标注评估集

## 输入
048

## 输出
标注结果 v1

产物路径：`outputs/049_annotations_v1.json`

## 执行
```bash
python -m research_agent spec 049            # 查看本步真实规格与产物契约
python -m research_agent run 049 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 049             # 真实执行（缺 inputs/049_*.json 会如实 blocked，不代填）
python tests/check_step.py 49                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Label Studio（官网/在线服务）：https://labelstud.io
- vendored: quality-assessment（标注质量抽查与歧义样本分流队列）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 标注者按手册执行；歧义样本单独队列

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
