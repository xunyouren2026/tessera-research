---
name: rp-067-results-chapter
description: 科研百步流程第 067 步（阶段五：正式实验/数据收集）。当用户要做「写结果章节：只陈述数字与事实」，或明确要求执行科研流程第 067 步时使用。产出：outputs/067_results_chapter.md。
---

# SKILL: results_chapter

> 步骤 067/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写结果章节：只陈述数字与事实

## 输入
057-066

## 输出
结果章节稿

产物路径：`outputs/067_results_chapter.md`

## 执行
```bash
python -m research_agent spec 067            # 查看本步真实规格与产物契约
python -m research_agent run 067 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 067             # 真实执行（缺 inputs/067_*.json 会如实 blocked，不代填）
python tests/check_step.py 67                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf（官网/在线服务）：https://www.overleaf.com
- researchkit verify.negative_audit（外部依赖·未安装（research-plugin/researchkit））：K10 防隐藏阴性结果
- vendored: table-1-generator（Table 1 生成）（参考技能·未随本机安装）：—
- vendored: figure-legend-gen（图注生成）（参考技能·未随本机安装）：—
- vendored: visual-content-desc（图表内容描述）（参考技能·未随本机安装）：—
- vendored: results-section-structurer（结果章节结构化）（参考技能·未随本机安装）：—
- vendored: table-narrative-writer（表格叙述撰写）（参考技能·未随本机安装）：—
- vendored: multi-panel-figure-assembler（多面板图组装）（参考技能·未随本机安装）：—
- vendored: scientific-schematics（科学示意图绘制）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 结果与讨论分离；每个数字可回溯到具体文件；阴性结果同样呈现

## 关联
- researchkit 技能映射：K10
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
