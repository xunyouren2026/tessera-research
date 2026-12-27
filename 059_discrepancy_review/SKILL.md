---
name: rp-059-discrepancy-review
description: 科研百步流程第 059 步（阶段五：正式实验/数据收集）。当用户要做「人工复核不一致输出，记录原因」，或明确要求执行科研流程第 059 步时使用。产出：outputs/059_discrepancy_review.md。
---

# SKILL: discrepancy_review

> 步骤 059/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
人工复核不一致输出，记录原因

## 输入
057/058

## 输出
分歧样本复核记录

产物路径：`outputs/059_discrepancy_review.md`

## 执行
```bash
python -m research_agent spec 059            # 查看本步真实规格与产物契约
python -m research_agent run 059 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 059             # 真实执行（缺 inputs/059_*.json 会如实 blocked，不代填）
python tests/check_step.py 59                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 复核模板（需人工判断/需自建）：—
- researchkit verify.conflict（外部依赖·未安装（research-plugin/researchkit））：I4 conflict_resolve 分歧仲裁
- vendored: experiment-detail-comparator（基线/改进两系统输出细节比对，定位分歧来源）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 抽样或全量分歧复核；每条分歧归类（标注错/系统缺陷/边界案例）

## 关联
- researchkit 技能映射：I4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
