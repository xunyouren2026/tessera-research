---
name: rp-035-failure-point-log
description: 科研百步流程第 035 步（阶段三：研究设计与预实验）。当用户要做「记录预实验失败点」，或明确要求执行科研流程第 035 步时使用。产出：outputs/035_failures.jsonl。
---

# SKILL: failure_point_log

> 步骤 035/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
记录预实验失败点

## 输入
034 日志

## 输出
失败点清单

产物路径：`outputs/035_failures.jsonl`

## 执行
```bash
python -m research_agent spec 035            # 查看本步真实规格与产物契约
python -m research_agent run 035 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 035             # 真实执行（缺 inputs/035_*.json 会如实 blocked，不代填）
python tests/check_step.py 35                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.failure_log（外部依赖·未安装（research-plugin/researchkit））：E3 failure_log
- vendored: protocol-deviation-classifier（预实验失败点按影响维度（安全/数据完整性/科学性）分级）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个失败点有时间/原因/影响面；只追加不删除

## 关联
- researchkit 技能映射：E3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
