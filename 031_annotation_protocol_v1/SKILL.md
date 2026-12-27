---
name: rp-031-annotation-protocol-v1
description: 科研百步流程第 031 步（阶段三：研究设计与预实验）。当用户要做「设计标注规范与歧义处理」，或明确要求执行科研流程第 031 步时使用。产出：outputs/031_annotation_v1.md。
---

# SKILL: annotation_protocol_v1

> 步骤 031/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
设计标注规范与歧义处理

## 输入
028/029

## 输出
标注手册 v1

产物路径：`outputs/031_annotation_v1.md`

## 执行
```bash
python -m research_agent spec 031            # 查看本步真实规格与产物契约
python -m research_agent run 031 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 031             # 真实执行（缺 inputs/031_*.json 会如实 blocked，不代填）
python tests/check_step.py 31                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit collab.clarify（外部依赖·未安装（research-plugin/researchkit））：question_clarify 歧义澄清流程
- vendored: sop-writer（SOP/标注手册编写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个标签有定义+正例+反例+边界规则；歧义处理流程成文

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
