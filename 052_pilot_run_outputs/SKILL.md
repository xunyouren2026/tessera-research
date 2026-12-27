---
name: rp-052-pilot-run-outputs
description: 科研百步流程第 052 步（阶段四：数据/材料准备与系统实现）。当用户要做「基线与改进各跑一遍，记录原始输出」，或明确要求执行科研流程第 052 步时使用。产出：outputs/052_run_outputs/。
---

# SKILL: pilot_run_outputs

> 步骤 052/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
基线与改进各跑一遍，记录原始输出

## 输入
051 + 044 + 046

## 输出
原始运行输出（两系统）

产物路径：`outputs/052_run_outputs/`

## 执行
```bash
python -m research_agent spec 052            # 查看本步真实规格与产物契约
python -m research_agent run 052 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 052             # 真实执行（缺 inputs/052_*.json 会如实 blocked，不代填）
python tests/check_step.py 52                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit execution.runner（外部依赖·未安装（research-plugin/researchkit））：E1 + E2 环境快照
- vendored: experiment-detail-comparator（基线/改进运行细节比对）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 同评估集同环境；原始输出不筛选不修饰；含运行元数据

## 关联
- researchkit 技能映射：E1/E2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
