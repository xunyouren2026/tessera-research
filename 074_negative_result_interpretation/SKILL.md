---
name: rp-074-negative-result-interpretation
description: 科研百步流程第 074 步（阶段六：数据分析与解释）。当用户要做「解释阴性结果可能原因」，或明确要求执行科研流程第 074 步时使用。产出：outputs/074_negative.md。
---

# SKILL: negative_result_interpretation

> 步骤 074/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
解释阴性结果可能原因

## 输入
070 + 030

## 输出
阴性结果解释

产物路径：`outputs/074_negative.md`

## 执行
```bash
python -m research_agent spec 074            # 查看本步真实规格与产物契约
python -m research_agent run 074 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 074             # 真实执行（缺 inputs/074_*.json 会如实 blocked，不代填）
python tests/check_step.py 74                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit analysis.negative（外部依赖·未安装（research-plugin/researchkit））：F5 negative_result_interpret
- vendored: scientific-critical-thinking（阴性结果多路径假设备审（假设错/功效不足/方法不灵敏））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 三选一及以上（假设错/功效不足/方法不灵敏）有依据；不粉饰

## 关联
- researchkit 技能映射：F5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
