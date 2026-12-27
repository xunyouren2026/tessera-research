---
name: rp-016-title-abstract-screening
description: 科研百步流程第 016 步（阶段二：系统性文献综述）。当用户要做「第一轮标题摘要筛选，记录纳入/排除理由」，或明确要求执行科研流程第 016 步时使用。产出：outputs/016_screening_ta.csv。
---

# SKILL: title_abstract_screening

> 步骤 016/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
第一轮标题摘要筛选，记录纳入/排除理由

## 输入
015 去重集 + 纳入排除标准

## 输出
逐篇筛选决定+理由

产物路径：`outputs/016_screening_ta.csv`

## 执行
```bash
python -m research_agent spec 016            # 查看本步真实规格与产物契约
python -m research_agent run 016 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 016             # 真实执行（缺 inputs/016_*.json 会如实 blocked，不代填）
python tests/check_step.py 16                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Rayyan（官网/在线服务）：https://www.rayyan.ai
- Covidence（官网/在线服务）：https://www.covidence.org
- vendored: sr-screener（参考技能·未随本机安装）：—
- vendored: meta-abstract-screener（摘要筛选）（参考技能·未随本机安装）：—
- vendored: literature-filtering（文献过滤）（参考技能·未随本机安装）：—
- vendored: systematic-review-screener（系统综述筛选）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每篇有 include/exclude 之一及理由；排除理由可归类统计

## 关联
- researchkit 技能映射：C2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
