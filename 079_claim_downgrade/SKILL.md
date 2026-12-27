---
name: rp-079-claim-downgrade
description: 科研百步流程第 079 步（阶段六：数据分析与解释）。当用户要做「按红队意见降级过强主张，补不确定性」，或明确要求执行科研流程第 079 步时使用。产出：outputs/079_downgrade_log.json。
---

# SKILL: claim_downgrade

> 步骤 079/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
按红队意见降级过强主张，补不确定性

## 输入
078

## 输出
修订稿 + 降级记录

产物路径：`outputs/079_downgrade_log.json`

## 执行
```bash
python -m research_agent spec 079            # 查看本步真实规格与产物契约
python -m research_agent run 079 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 079             # 真实执行（缺 inputs/079_*.json 会如实 blocked，不代填）
python tests/check_step.py 79                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit claim（外部依赖·未安装（research-plugin/researchkit））：grade_claim + mark_recomputed/reviewed
- researchkit verify.strength（外部依赖·未安装（research-plugin/researchkit））：K9
- vendored: claim-strength-calibrator（主张强度校准降级）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条降级有前后对照；E 级变化在 Claim 记录中留痕

## 关联
- researchkit 技能映射：A7/K9
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
