---
name: rp-068-results-review
description: 科研百步流程第 068 步（阶段五：正式实验/数据收集）。当用户要做「导师审阅结果可信度与遗漏条件」，或明确要求执行科研流程第 068 步时使用。产出：outputs/068_results_review.md。
---

# SKILL: results_review

> 步骤 068/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师审阅结果可信度与遗漏条件

## 输入
067

## 输出
审阅意见 + 修订

产物路径：`outputs/068_results_review.md`

## 执行
```bash
python -m research_agent spec 068            # 查看本步真实规格与产物契约
python -m research_agent run 068 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 068             # 真实执行（缺 inputs/068_*.json 会如实 blocked，不代填）
python tests/check_step.py 68                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.review_sim（外部依赖·未安装（research-plugin/researchkit））：G4 预审
- vendored: result-reliability-checker（结果可信度检查）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 遗漏条件清单化；未测条件在局限性中预留位置

## 关联
- researchkit 技能映射：G4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
