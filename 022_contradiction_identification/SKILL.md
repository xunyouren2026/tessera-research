---
name: rp-022-contradiction-identification
description: 科研百步流程第 022 步（阶段二：系统性文献综述）。当用户要做「识别矛盾点及样本/方法差异」，或明确要求执行科研流程第 022 步时使用。产出：outputs/022_contradictions.json。
---

# SKILL: contradiction_identification

> 步骤 022/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
识别矛盾点及样本/方法差异

## 输入
019 提取表

## 输出
矛盾对清单 + 根源初判

产物路径：`outputs/022_contradictions.json`

## 执行
```bash
python -m research_agent spec 022            # 查看本步真实规格与产物契约
python -m research_agent run 022 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 022             # 真实执行（缺 inputs/022_*.json 会如实 blocked，不代填）
python tests/check_step.py 22                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit retrieval.contradiction（外部依赖·未安装（research-plugin/researchkit））：C5 contradiction_detect
- vendored: contradictory-findings-resolver（矛盾发现与样本/方法归因）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每对矛盾给出 stance 与可能根源（样本/方法/定义）；不断言谁对

## 关联
- researchkit 技能映射：C5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
