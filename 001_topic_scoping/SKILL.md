---
name: rp-001-topic-scoping
description: 科研百步流程第 001 步（阶段一：选题与开题）。当用户要做「与导师/自己梳理 2-3 个宽泛方向，各附一句为什么现在值得做」，或明确要求执行科研流程第 001 步时使用。产出：outputs/001_directions.md。
---

# SKILL: topic_scoping

> 步骤 001/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
与导师/自己梳理 2-3 个宽泛方向，各附一句为什么现在值得做

## 输入
个人兴趣、导师方向、领域动态

## 输出
2-3 个宽泛方向及动机说明

产物路径：`outputs/001_directions.md`

## 执行
```bash
python -m research_agent spec 001            # 查看本步真实规格与产物契约
python -m research_agent run 001 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 001             # 真实执行（缺 inputs/001_*.json 会如实 blocked，不代填）
python tests/check_step.py 1                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit question.narrow（外部依赖·未安装（research-plugin/researchkit））：B2 question_narrow
- vendored: emerging-topic-scout（新兴选题嗅探）（参考技能·未随本机安装）：—
- vendored: brainstorming（头脑风暴）（参考技能·未随本机安装）：—
- vendored: academy-guide（学术路径与规范咨询）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每个方向有可查证的近期文献或事件支撑；导师口头/书面确认进入预检索

## 关联
- researchkit 技能映射：B2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
