---
name: rp-089-formatting
description: 科研百步流程第 089 步（阶段七：写作与投稿）。当用户要做「格式化参考文献、图表、补充材料、贡献声明」，或明确要求执行科研流程第 089 步时使用。产出：outputs/089_formatted/。
---

# SKILL: formatting

> 步骤 089/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
格式化参考文献、图表、补充材料、贡献声明

## 输入
088

## 输出
格式合规稿 + 材料包

产物路径：`outputs/089_formatted/`

## 执行
```bash
python -m research_agent spec 089            # 查看本步真实规格与产物契约
python -m research_agent run 089 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 089             # 真实执行（缺 inputs/089_*.json 会如实 blocked，不代填）
python tests/check_step.py 89                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Zotero + Overleaf（官网/在线服务）：https://www.zotero.org/download
- researchkit.extras.pylibs.zotero_lib（PyPI 小库·未安装（按需 pip））：从 Zotero 库生成参考文献表
- researchkit.extras.pylibs.bibliography（PyPI 小库·未安装（按需 pip））：RIS/BibTeX→目标格式转换（pybtex）
- researchkit defense.format.journal（外部依赖·未安装（research-plugin/researchkit））：journal_format_check
- vendored: format-references-zotero（Zotero 参考文献格式化）（参考技能·未随本机安装）：—
- vendored: citation-formatter（引文格式化）（参考技能·未随本机安装）：—
- vendored: authorship-credit-gen（作者贡献声明）（参考技能·未随本机安装）：—
- vendored: conflict-of-interest-checker（利益冲突检查）（参考技能·未随本机安装）：—
- vendored: open-source-license-check（开源许可证检查）（参考技能·未随本机安装）：—
- vendored: reporting-guideline-compliance-checker（报告规范符合性（CONSORT/PRISMA））（参考技能·未随本机安装）：—
- vendored: latex-manuscript-format-converter（LaTeX 稿件格式转换）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- venue 格式清单 100% 通过；补充材料可独立打开；数据可用性声明齐全

## 关联
- researchkit 技能映射：H4/journal
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
