---
name: rp-040-structuring-script
description: 科研百步流程第 040 步（阶段四：数据/材料准备与系统实现）。当用户要做「编写结构化脚本，输出标准格式」，或明确要求执行科研流程第 040 步时使用。产出：outputs/040_structured/。
---

# SKILL: structuring_script

> 步骤 040/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
编写结构化脚本，输出标准格式

## 输入
039 原始数据

## 输出
结构化数据集 + 脚本

产物路径：`outputs/040_structured/`

## 执行
```bash
python -m research_agent spec 040            # 查看本步真实规格与产物契约
python -m research_agent run 040 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 040             # 真实执行（缺 inputs/040_*.json 会如实 blocked，不代填）
python tests/check_step.py 40                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Python / Jupyter（包管理器可装）：pip install jupyter
- vendored: data-transform（数据转换）（参考技能·未随本机安装）：—
- vendored: markitdown（文档转 Markdown）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 脚本可重跑（同输入同输出）；输出格式有 schema

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
