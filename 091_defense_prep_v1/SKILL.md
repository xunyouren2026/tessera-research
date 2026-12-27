---
name: rp-091-defense-prep-v1
description: 科研百步流程第 091 步（阶段七：写作与投稿）。当用户要做「准备可能被问的问题及回答要点」，或明确要求执行科研流程第 091 步时使用。产出：outputs/091_qa_bank.md。
---

# SKILL: defense_prep_v1

> 步骤 091/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
准备可能被问的问题及回答要点

## 输入
082 全文 + 局限性

## 输出
预期问题库 + 回答要点

产物路径：`outputs/091_qa_bank.md`

## 执行
```bash
python -m research_agent spec 091            # 查看本步真实规格与产物契约
python -m research_agent run 091 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 091             # 真实执行（缺 inputs/091_*.json 会如实 blocked，不代填）
python tests/check_step.py 91                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit defense.simulate（外部依赖·未安装（research-plugin/researchkit））：H3 defense_simulate
- vendored: q-and-a-prep-partner（答辩问答准备）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个弱点（未复算/矛盾/阴性/缺基线）至少一题；答不知道的预案成文

## 关联
- researchkit 技能映射：H3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
