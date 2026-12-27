---
name: rp-054-version-tag
description: 科研百步流程第 054 步（阶段四：数据/材料准备与系统实现）。当用户要做「提交 Git，打标签 v0.1-experiment」，或明确要求执行科研流程第 054 步时使用。产出：outputs/054_tag.txt。
---

# SKILL: version_tag

> 步骤 054/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
提交 Git，打标签 v0.1-experiment

## 输入
039-053

## 输出
Git 标签 + 提交记录

产物路径：`outputs/054_tag.txt`

## 执行
```bash
python -m research_agent spec 054            # 查看本步真实规格与产物契约
python -m research_agent run 054 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 054             # 真实执行（缺 inputs/054_*.json 会如实 blocked，不代填）
python tests/check_step.py 54                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Git（官网/在线服务）：https://git-scm.com
- DVC（包管理器可装）：pip install dvc
- vendored: reproducibility-check（实验版本标签与复现指南关联（开放科学实践））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 工作树干净；标签含环境快照引用；DVC 数据同步（如用）

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
