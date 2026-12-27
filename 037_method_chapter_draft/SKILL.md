---
name: rp-037-method-chapter-draft
description: 科研百步流程第 037 步（阶段三：研究设计与预实验）。当用户要做「写研究设计章节」，或明确要求执行科研流程第 037 步时使用。产出：outputs/037_method_chapter.md。
---

# SKILL: method_chapter_draft

> 步骤 037/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写研究设计章节

## 输入
026-036

## 输出
方法章节稿

产物路径：`outputs/037_method_chapter.md`

## 执行
```bash
python -m research_agent spec 037            # 查看本步真实规格与产物契约
python -m research_agent run 037 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 037             # 真实执行（缺 inputs/037_*.json 会如实 blocked，不代填）
python tests/check_step.py 37                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf（官网/在线服务）：https://www.overleaf.com
- vendored: method-writing（方法章节写作）（参考技能·未随本机安装）：—
- vendored: methods-section-writer（方法章节撰写）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 写到他人可复现；标注哪些决策来自 pilot 失败点

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
