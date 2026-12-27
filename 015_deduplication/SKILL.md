---
name: rp-015-deduplication
description: 科研百步流程第 015 步（阶段二：系统性文献综述）。当用户要做「去重，记录前后数量」，或明确要求执行科研流程第 015 步时使用。产出：outputs/015_prisma_counts.json。
---

# SKILL: deduplication

> 步骤 015/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
去重，记录前后数量

## 输入
014 导出

## 输出
去重后文献集 + PRISMA 计数

产物路径：`outputs/015_prisma_counts.json`

## 执行
```bash
python -m research_agent spec 015            # 查看本步真实规格与产物契约
python -m research_agent run 015 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 015             # 真实执行（缺 inputs/015_*.json 会如实 blocked，不代填）
python tests/check_step.py 15                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Zotero 去重（官网/在线服务）：https://www.zotero.org/download
- researchkit.extras.pylibs.fuzzy（PyPI 小库·未安装（按需 pip））：标题模糊判重（rapidfuzz 适配器）
- researchkit.extras.pylibs.bibliography（PyPI 小库·未安装（按需 pip））：RIS/BibTeX 解析后统一 DOI/标题字段
- researchkit retrieval.screening（外部依赖·未安装（research-plugin/researchkit））：C2 PRISMA 计数
- vendored: multi-database-literature-collector（多库检索收集与去重）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 记录 identified→deduplicated 数量；DOI/标题双重判重

## 关联
- researchkit 技能映射：C2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
