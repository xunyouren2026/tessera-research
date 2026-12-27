---
name: rp-019-structured-extraction
description: 科研百步流程第 019 步（阶段二：系统性文献综述）。当用户要做「每篇提取问题/方法/数据/样本/结论/局限」，或明确要求执行科研流程第 019 步时使用。产出：outputs/019_extractions.json。
---

# SKILL: structured_extraction

> 步骤 019/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
每篇提取问题/方法/数据/样本/结论/局限

## 输入
018 纳入集

## 输出
结构化提取表

产物路径：`outputs/019_extractions.json`

## 执行
```bash
python -m research_agent spec 019            # 查看本步真实规格与产物契约
python -m research_agent run 019 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 019             # 真实执行（缺 inputs/019_*.json 会如实 blocked，不代填）
python tests/check_step.py 19                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit.extras.pylibs.bibliography（PyPI 小库·未安装（按需 pip））：RIS/BibTeX 元数据预填（rispy/pybtex）
- vendored: xlsx（参考技能·未随本机安装）：—
- researchkit retrieval.extract（外部依赖·未安装（research-plugin/researchkit））：C3 evidence_extract
- vendored: methodology-extractor（方法提取）（参考技能·未随本机安装）：—
- vendored: image-ocr（OCR 提取）（参考技能·未随本机安装）：—
- vendored: spreadsheet-ops（表格操作）（参考技能·未随本机安装）：—
- vendored: clinical-study-info-extractor（研究信息提取）（参考技能·未随本机安装）：—
- vendored: baseline-extraction-for-clinical-trials（基线数据提取）（参考技能·未随本机安装）：—
- vendored: outcome-extraction-for-clinical-trials（结局数据提取）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 六列齐全；每个字段标注来源（章节/摘要）；无信息填「未报告」不留空

## 关联
- researchkit 技能映射：C3
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
