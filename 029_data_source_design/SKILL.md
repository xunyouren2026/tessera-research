---
name: rp-029-data-source-design
description: 科研百步流程第 029 步（阶段三：研究设计与预实验）。当用户要做「确定数据来源与采集方式」，或明确要求执行科研流程第 029 步时使用。产出：outputs/029_data_plan.md。
---

# SKILL: data_source_design

> 步骤 029/100 · 阶段三：研究设计与预实验（026-038）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
确定数据来源与采集方式

## 输入
028

## 输出
数据来源清单 + 采集协议

产物路径：`outputs/029_data_plan.md`

## 执行
```bash
python -m research_agent spec 029            # 查看本步真实规格与产物契约
python -m research_agent run 029 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 029             # 真实执行（缺 inputs/029_*.json 会如实 blocked，不代填）
python tests/check_step.py 29                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit compliance.license（外部依赖·未安装（research-plugin/researchkit））：license_check
- researchkit compliance.ethics（外部依赖·未安装（research-plugin/researchkit））：ethics_check
- vendored: knowledge-base-search（本地知识库检索定位数据源，引用可核验（文件+位置））（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 来源合法可核（许可/伦理）；采集字段与 026 变量一一对应

## 关联
- researchkit 技能映射：license/ethics
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
