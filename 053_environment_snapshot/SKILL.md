---
name: rp-053-environment-snapshot
description: 科研百步流程第 053 步（阶段四：数据/材料准备与系统实现）。当用户要做「记录依赖、版本、随机种子、硬件」，或明确要求执行科研流程第 053 步时使用。产出：outputs/053_env_snapshot.json。
---

# SKILL: environment_snapshot

> 步骤 053/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
记录依赖、版本、随机种子、硬件

## 输入
052 运行环境

## 输出
环境快照文件

产物路径：`outputs/053_env_snapshot.json`

## 执行
```bash
python -m research_agent spec 053            # 查看本步真实规格与产物契约
python -m research_agent run 053 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 053             # 真实执行（缺 inputs/053_*.json 会如实 blocked，不代填）
python tests/check_step.py 53                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pip freeze / conda env export / Docker（官网/在线服务）：https://docs.docker.com
- researchkit infra.env_snapshot（外部依赖·未安装（research-plugin/researchkit））：E2/M1
- vendored: reproducibility-check（环境快照（依赖/种子/硬件）纳入复现性审计）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 快照含 Python/OS/关键依赖/种子/硬件；与结果文件同版本提交

## 关联
- researchkit 技能映射：E2/M1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
