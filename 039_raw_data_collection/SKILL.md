---
name: rp-039-raw-data-collection
description: 科研百步流程第 039 步（阶段四：数据/材料准备与系统实现）。当用户要做「收集原始数据/材料，清洗格式」，或明确要求执行科研流程第 039 步时使用。产出：outputs/039_raw_data/。
---

# SKILL: raw_data_collection

> 步骤 039/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
收集原始数据/材料，清洗格式

## 输入
029 数据计划

## 输出
原始数据集（未修改保留）

产物路径：`outputs/039_raw_data/`

## 执行
```bash
python -m research_agent spec 039            # 查看本步真实规格与产物契约
python -m research_agent run 039 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 039             # 真实执行（缺 inputs/039_*.json 会如实 blocked，不代填）
python tests/check_step.py 39                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- pandas（包管理器可装）：pip install pandas
- researchkit execution.runner（外部依赖·未安装（research-plugin/researchkit））：E1
- vendored: file-management（文件管理）（参考技能·未随本机安装）：—
- vendored: file-search（文件检索）（参考技能·未随本机安装）：—
- vendored: clinical-data-cleaner（数据清洗）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 原始文件只读留存；清洗脚本与原始数据分离；记录数据字典

## 关联
- researchkit 技能映射：E1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
