---
name: rp-066-results-version-tag
description: 科研百步流程第 066 步（阶段五：正式实验/数据收集）。当用户要做「提交结果，打标签 v1.0-results」，或明确要求执行科研流程第 066 步时使用。产出：outputs/066_tag.txt。
---

# SKILL: results_version_tag

> 步骤 066/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
提交结果，打标签 v1.0-results

## 输入
057-065

## 输出
Git 标签 v1.0-results

产物路径：`outputs/066_tag.txt`

## 执行
```bash
python -m research_agent spec 066            # 查看本步真实规格与产物契约
python -m research_agent run 066 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 066             # 真实执行（缺 inputs/066_*.json 会如实 blocked，不代填）
python tests/check_step.py 66                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Git / DVC（官网/在线服务）：https://git-scm.com
- vendored: reproducibility-check（结果版本标签与复现命令说明核查）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 结果+环境+代码同标签；标签说明写清复现命令

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
