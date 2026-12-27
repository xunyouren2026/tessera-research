---
name: rp-023-implicit-assumptions
description: 科研百步流程第 023 步（阶段二：系统性文献综述）。当用户要做「识别被默认接受但未检验的假设」，或明确要求执行科研流程第 023 步时使用。产出：outputs/023_assumptions.md。
---

# SKILL: implicit_assumptions

> 步骤 023/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
识别被默认接受但未检验的假设

## 输入
021/022

## 输出
隐含假设清单

产物路径：`outputs/023_assumptions.md`

## 执行
```bash
python -m research_agent spec 023            # 查看本步真实规格与产物契约
python -m research_agent run 023 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 023             # 真实执行（缺 inputs/023_*.json 会如实 blocked，不代填）
python tests/check_step.py 23                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- LLM 辅助（需人工判断/需自建）：输出必须引用文献中的默认用法作证据
- researchkit analysis.assumptions（外部依赖·未安装（research-plugin/researchkit））：F2 assumptions_check 假设审计
- vendored: discernment-nudge（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条假设注明「谁默认接受」「从未被检验的证据」；与主问题相关

## 关联
- researchkit 技能映射：F2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
