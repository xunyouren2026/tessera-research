---
name: rp-050-second-annotator
description: 科研百步流程第 050 步（阶段四：数据/材料准备与系统实现）。当用户要做「第二标注者独立标注，算一致性」，或明确要求执行科研流程第 050 步时使用。产出：outputs/050_agreement.json。
---

# SKILL: second_annotator

> 步骤 050/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
第二标注者独立标注，算一致性

## 输入
049

## 输出
一致性报告

产物路径：`outputs/050_agreement.json`

## 执行
```bash
python -m research_agent spec 050            # 查看本步真实规格与产物契约
python -m research_agent run 050 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 050             # 真实执行（缺 inputs/050_*.json 会如实 blocked，不代填）
python tests/check_step.py 50                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- sklearn（包管理器可装）：cohen_kappa_score
- vendored: statistical-analysis（第二标注者一致性计算）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 独立盲标；一致性指标达惯例阈值或触发修订

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
