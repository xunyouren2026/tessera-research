---
name: rp-057-baseline-full-run
description: 科研百步流程第 057 步（阶段五：正式实验/数据收集）。当用户要做「基线完整跑测试集，记录结果」，或明确要求执行科研流程第 057 步时使用。产出：outputs/057_baseline_results.json。
---

# SKILL: baseline_full_run

> 步骤 057/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
基线完整跑测试集，记录结果

## 输入
056 + 051

## 输出
基线完整结果 + 原始日志

产物路径：`outputs/057_baseline_results.json`

## 执行
```bash
python -m research_agent spec 057            # 查看本步真实规格与产物契约
python -m research_agent run 057 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 057             # 真实执行（缺 inputs/057_*.json 会如实 blocked，不代填）
python tests/check_step.py 57                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.runner（外部依赖·未安装（research-plugin/researchkit））：E1
- researchkit infra.scheduler（外部依赖·未安装（research-plugin/researchkit））：M9
- vendored: result-reliability-checker（基线全量运行结果可信度审计（失败样本计数核对））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 全量无抽样；失败样本保留并计数；结果含时间戳与环境引用

## 关联
- researchkit 技能映射：E1/M9
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
