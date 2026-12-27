---
name: rp-084-citation-verification
description: 科研百步流程第 084 步（阶段七：写作与投稿）。当用户要做「逐条核查引用真实性与支持度」，或明确要求执行科研流程第 084 步时使用。产出：outputs/084_citation_check.json。
---

# SKILL: citation_verification

> 步骤 084/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
逐条核查引用真实性与支持度

## 输入
082 参考文献

## 输出
引用核查报告

产物路径：`outputs/084_citation_check.json`

## 执行
```bash
python -m research_agent spec 084            # 查看本步真实规格与产物契约
python -m research_agent run 084 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 084             # 真实执行（缺 inputs/084_*.json 会如实 blocked，不代填）
python tests/check_step.py 84                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit citation.verify（外部依赖·未安装（research-plugin/researchkit））：A3 citation_verify
- researchkit citation.context（外部依赖·未安装（research-plugin/researchkit））：K4 断章取义检查
- DOI/Crossref 在线核验（官网/在线服务）：https://www.crossref.org
- researchkit.extras.pylibs.crossref（PyPI 小库·未安装（按需 pip））：Crossref DOI 元数据本地适配（habanero）
- vendored: retraction-watcher（撤稿监测）（参考技能·未随本机安装）：—
- vendored: reference-integrity-checker（参考文献完整性核查）（参考技能·未随本机安装）：—
- vendored: paper-to-claim-verifier（论文-主张支持度核验）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条引用有存在性+支持度结论；格式错误/不支持项列修订清单

## 关联
- researchkit 技能映射：A3/K4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
