---
name: rp-056-experiment-protocol
description: 科研百步流程第 056 步（阶段五：正式实验/数据收集）。当用户要做「确认实验协议：轮次、条件、重试规则」，或明确要求执行科研流程第 056 步时使用。产出：outputs/056_protocol.md。
---

# SKILL: experiment_protocol

> 步骤 056/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
确认实验协议：轮次、条件、重试规则

## 输入
055

## 输出
实验协议（冻结版）

产物路径：`outputs/056_protocol.md`

## 执行
```bash
python -m research_agent spec 056            # 查看本步真实规格与产物契约
python -m research_agent run 056 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 056             # 真实执行（缺 inputs/056_*.json 会如实 blocked，不代填）
python tests/check_step.py 56                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit infra.versioning（外部依赖·未安装（research-plugin/researchkit））：versioning.commit 协议冻结快照
- vendored: plan-generator（实验计划生成）（参考技能·未随本机安装）：—
- vendored: protocol-standardization（协议标准化）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 协议先于执行冻结；重试/失败规则成文；协议变更需记录理由

## 关联
- researchkit 技能映射：M3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
