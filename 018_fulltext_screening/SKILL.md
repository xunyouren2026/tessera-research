---
name: rp-018-fulltext-screening
description: 科研百步流程第 018 步（阶段二：系统性文献综述）。当用户要做「第二轮全文筛选」，或明确要求执行科研流程第 018 步时使用。产出：outputs/018_screening_ft.csv。
---

# SKILL: fulltext_screening

> 步骤 018/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
第二轮全文筛选

## 输入
017 全文

## 输出
最终纳入集 + 排除理由

产物路径：`outputs/018_screening_ft.csv`

## 执行
```bash
python -m research_agent spec 018            # 查看本步真实规格与产物契约
python -m research_agent run 018 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 018             # 真实执行（缺 inputs/018_*.json 会如实 blocked，不代填）
python tests/check_step.py 18                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Rayyan / Covidence（官网/在线服务）：https://www.rayyan.ai
- vendored: pdf（参考技能·未随本机安装）：—
- researchkit retrieval.screening（外部依赖·未安装（research-plugin/researchkit））：C2
- vendored: meta-screening-fulltext（全文筛选）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 全文级排除必须给段落级证据；与 016 结论冲突的篇目单独复核

## 关联
- researchkit 技能映射：C2
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
