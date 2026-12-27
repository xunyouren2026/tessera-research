---
name: rp-044-baseline-implementation
description: 科研百步流程第 044 步（阶段四：数据/材料准备与系统实现）。当用户要做「实现基线系统/基线方法」，或明确要求执行科研流程第 044 步时使用。产出：outputs/044_baseline/。
---

# SKILL: baseline_implementation

> 步骤 044/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
实现基线系统/基线方法

## 输入
028 条件矩阵

## 输出
基线代码 + 运行说明

产物路径：`outputs/044_baseline/`

## 执行
```bash
python -m research_agent spec 044            # 查看本步真实规格与产物契约
python -m research_agent run 044 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 044             # 真实执行（缺 inputs/044_*.json 会如实 blocked，不代填）
python tests/check_step.py 44                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Git（官网/在线服务）：https://git-scm.com
- researchkit infra.versioning（外部依赖·未安装（research-plugin/researchkit））：A5
- vendored: medical-research-algorithm-matcher（基线算法匹配选型）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 基线独立成仓/目录；可一键运行；与改进实现无共享代码

## 关联
- researchkit 技能映射：A5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
