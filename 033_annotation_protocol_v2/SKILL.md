---
name: rp-033-annotation-protocol-v2
description: 科研百步流程第 033 步（阶段三：研究设计与预实验）。当用户要做「修订标注手册，消除歧义」，或明确要求执行科研流程第 033 步时使用。产出：outputs/033_annotation_v2.md。
---

# SKILL: annotation_protocol_v2

> 步骤 033/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
修订标注手册，消除歧义

## 输入
032 分歧案例

## 输出
标注手册 v2

产物路径：`outputs/033_annotation_v2.md`

## 执行
```bash
python -m research_agent spec 033            # 查看本步真实规格与产物契约
python -m research_agent run 033 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 033             # 真实执行（缺 inputs/033_*.json 会如实 blocked，不代填）
python tests/check_step.py 33                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit collab.decision_log（外部依赖·未安装（research-plugin/researchkit））：decision_log 修订决策留痕
- vendored: content-proofreading（标注手册 v2 中英术语一致性与格式校对）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条分歧案例在 v2 中有对应规则；版本变更记录在案

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
