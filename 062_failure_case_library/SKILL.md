---
name: rp-062-failure-case-library
description: 科研百步流程第 062 步（阶段五：正式实验/数据收集）。当用户要做「记录所有失败案例」，或明确要求执行科研流程第 062 步时使用。产出：outputs/062_failure_cases.jsonl。
---

# SKILL: failure_case_library

> 步骤 062/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
记录所有失败案例

## 输入
057-061

## 输出
失败案例库

产物路径：`outputs/062_failure_cases.jsonl`

## 执行
```bash
python -m research_agent spec 062            # 查看本步真实规格与产物契约
python -m research_agent run 062 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 062             # 真实执行（缺 inputs/062_*.json 会如实 blocked，不代填）
python tests/check_step.py 62                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.failure_log（外部依赖·未安装（research-plugin/researchkit））：E3
- vendored: protocol-deviation-classifier（失败案例按偏差类型分级入库（只增不减））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 失败案例只增不减；每条含输入/期望/实际/环境引用

## 关联
- researchkit 技能映射：E3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
