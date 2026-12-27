---
name: rp-048-eval-set-construction
description: 科研百步流程第 048 步（阶段四：数据/材料准备与系统实现）。当用户要做「构建评估集：正例/边界/应拒答」，或明确要求执行科研流程第 048 步时使用。产出：outputs/048_eval_raw/。
---

# SKILL: eval_set_construction

> 步骤 048/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
构建评估集：正例/边界/应拒答

## 输入
027 指标

## 输出
评估集（未标注）+ 构建记录

产物路径：`outputs/048_eval_raw/`

## 执行
```bash
python -m research_agent spec 048            # 查看本步真实规格与产物契约
python -m research_agent run 048 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 048             # 真实执行（缺 inputs/048_*.json 会如实 blocked，不代填）
python tests/check_step.py 48                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit extras.domain.ml.data_leakage_check（外部依赖·未安装（research-plugin/researchkit））：J15 泄漏检查
- researchkit verify.negative_audit（外部依赖·未安装（research-plugin/researchkit））：K10 negative_audit 拒答/负样本设计检查
- 人工设计（需人工判断/需自建）：应拒答样本必须人工设计
- vendored: external-model-validation（外部验证集构建与评估）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 三类样本齐全；构建过程与来源可复现；与训练数据无泄漏

## 关联
- researchkit 技能映射：J15/K10
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
