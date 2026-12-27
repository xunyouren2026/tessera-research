---
name: rp-017-fulltext-retrieval
description: 科研百步流程第 017 步（阶段二：系统性文献综述）。当用户要做「获取全文，记录无法获取篇目及原因」，或明确要求执行科研流程第 017 步时使用。产出：outputs/017_fulltexts/。
---

# SKILL: fulltext_retrieval

> 步骤 017/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
获取全文，记录无法获取篇目及原因

## 输入
016 纳入列表

## 输出
全文库 + 未获取清单

产物路径：`outputs/017_fulltexts/`

## 执行
```bash
python -m research_agent spec 017            # 查看本步真实规格与产物契约
python -m research_agent run 017 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 017             # 真实执行（缺 inputs/017_*.json 会如实 blocked，不代填）
python tests/check_step.py 17                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- 图书馆/馆际互借（官网/在线服务）：机构图书馆服务
- researchkit.extras.pylibs.zotero_lib（PyPI 小库·未安装（按需 pip））：Zotero 本地库定位全文附件
- researchkit compliance.license（外部依赖·未安装（research-plugin/researchkit））：来源许可合规检查 license_check
- 合规提示（需人工判断/需自建）：仅用合法获取途径，记录来源许可
- vendored: fulltext-fetcher（全文获取）（参考技能·未随本机安装）：—
- vendored: pmc-official-download（PMC 官方下载）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 未获取每篇记录原因（付费/无电子版/语言）；获取率透明报告

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
