---
name: rp-082-full-draft-v1
description: 科研百步流程第 082 步（阶段七：写作与投稿）。当用户要做「整合章节，统一术语/符号/图表编号」，或明确要求执行科研流程第 082 步时使用。产出：outputs/082_draft_v1.pdf。
---

# SKILL: full_draft_v1

> 步骤 082/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
整合章节，统一术语/符号/图表编号

## 输入
067/076/077 + 081 模板

## 输出
全文初稿

产物路径：`outputs/082_draft_v1.pdf`

## 执行
```bash
python -m research_agent spec 082            # 查看本步真实规格与产物契约
python -m research_agent run 082 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 082             # 真实执行（缺 inputs/082_*.json 会如实 blocked，不代填）
python tests/check_step.py 82                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf + Zotero（官网/在线服务）：https://www.overleaf.com
- vendored: docx（参考技能·未随本机安装）：—
- researchkit defense.format（外部依赖·未安装（research-plugin/researchkit））：H4 编号连续性检查
- vendored: biomed-outline-generator（论文大纲生成）（参考技能·未随本机安装）：—
- vendored: academic-paper（论文写作）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 术语表一致；图表编号连续；引用键全部解析

## 关联
- researchkit 技能映射：H4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
