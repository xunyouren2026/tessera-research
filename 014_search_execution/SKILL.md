---
name: rp-014-search-execution
description: 科研百步流程第 014 步（阶段二：系统性文献综述）。当用户要做「执行检索，导出全部命中记录」，或明确要求执行科研流程第 014 步时使用。产出：outputs/014_raw_exports/。
---

# SKILL: search_execution

> 步骤 014/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
执行检索，导出全部命中记录

## 输入
013 协议

## 输出
各库原始导出文件（RIS/BibTeX/CSV）

产物路径：`outputs/014_raw_exports/`

## 执行
```bash
python -m research_agent spec 014            # 查看本步真实规格与产物契约
python -m research_agent run 014 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 014             # 真实执行（缺 inputs/014_*.json 会如实 blocked，不代填）
python tests/check_step.py 14                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Zotero（官网/在线服务）：https://www.zotero.org/download
- researchkit.extras.pylibs.pubmed（PyPI 小库·未安装（按需 pip））：PubMed E-utilities 检索适配器（pymed）
- researchkit.extras.pylibs.bibliography（PyPI 小库·未安装（按需 pip））：RIS/BibTeX 导入导出适配器（rispy/pybtex）
- researchkit retrieval.search（外部依赖·未安装（research-plugin/researchkit））：A1
- vendored: openalex-db（OpenAlex 检索）（参考技能·未随本机安装）：—
- vendored: semantic-scholar-database（Semantic Scholar 检索）（参考技能·未随本机安装）：—
- vendored: pubmed-search-specialist（PubMed 专家检索）（参考技能·未随本机安装）：—
- vendored: search-pubmed（PubMed 检索）（参考技能·未随本机安装）：—
- vendored: pubmed-literature-search（PubMed 文献检索）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 按协议逐库执行并记录执行日期与命中量；原始导出保留不修改

## 关联
- researchkit 技能映射：A1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
