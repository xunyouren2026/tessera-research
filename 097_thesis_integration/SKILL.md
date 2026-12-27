---
name: rp-097-thesis-integration
description: 科研百步流程第 097 步（阶段八：返修、答辩与结题）。当用户要做「整合学位论文：统一叙事、补未发表章节、致谢」，或明确要求执行科研流程第 097 步时使用。产出：outputs/097_thesis_draft.pdf。
---

# SKILL: thesis_integration

> 步骤 097/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
整合学位论文：统一叙事、补未发表章节、致谢

## 输入
全部章节 + 094 补充

## 输出
学位论文整合稿

产物路径：`outputs/097_thesis_draft.pdf`

## 执行
```bash
python -m research_agent spec 097            # 查看本步真实规格与产物契约
python -m research_agent run 097 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 097             # 真实执行（缺 inputs/097_*.json 会如实 blocked，不代填）
python tests/check_step.py 97                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf / Word（官网/在线服务）：https://www.overleaf.com
- researchkit defense.narrative（外部依赖·未安装（research-plugin/researchkit））：H1 narrative_integrate
- vendored: latex-manuscript-format-converter（学位论文整合稿 LaTeX 化统一排版）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 统一叙事线索（不是论文拼盘）；每章回指核心问题；未发表工作如实标注

## 关联
- researchkit 技能映射：H1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
