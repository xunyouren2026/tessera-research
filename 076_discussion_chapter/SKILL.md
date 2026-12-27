---
name: rp-076-discussion-chapter
description: 科研百步流程第 076 步（阶段六：数据分析与解释）。当用户要做「写讨论：发现、与文献关系、机制、假设对应」，或明确要求执行科研流程第 076 步时使用。产出：outputs/076_discussion.md。
---

# SKILL: discussion_chapter

> 步骤 076/100 · 阶段六：数据分析与解释（069-080）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写讨论：发现、与文献关系、机制、假设对应

## 输入
069-075

## 输出
讨论章节稿

产物路径：`outputs/076_discussion.md`

## 执行
```bash
python -m research_agent spec 076            # 查看本步真实规格与产物契约
python -m research_agent run 076 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 076             # 真实执行（缺 inputs/076_*.json 会如实 blocked，不代填）
python tests/check_step.py 76                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf（官网/在线服务）：https://www.overleaf.com
- researchkit writing.argument（外部依赖·未安装（research-plugin/researchkit））：G2 论证结构
- vendored: discussion-section-architect（讨论章节架构）（参考技能·未随本机安装）：—
- vendored: discussion-composer（讨论章节撰写）（参考技能·未随本机安装）：—
- vendored: mechanism-flowchart（机制流程图绘制）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个发现回指假设；与文献共识/矛盾的关系显式；机制推测标注为推测

## 关联
- researchkit 技能映射：G2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
