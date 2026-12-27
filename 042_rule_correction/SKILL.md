---
name: rp-042-rule-correction
description: 科研百步流程第 042 步（阶段四：数据/材料准备与系统实现）。当用户要做「修正规则，重新生成」，或明确要求执行科研流程第 042 步时使用。产出：outputs/042_structured_v2/。
---

# SKILL: rule_correction

> 步骤 042/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
修正规则，重新生成

## 输入
041

## 输出
结构化数据集 v2 + 规则变更记录

产物路径：`outputs/042_structured_v2/`

## 执行
```bash
python -m research_agent spec 042            # 查看本步真实规格与产物契约
python -m research_agent run 042 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 042             # 真实执行（缺 inputs/042_*.json 会如实 blocked，不代填）
python tests/check_step.py 42                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit infra.versioning（外部依赖·未安装（research-plugin/researchkit））：A5/M2 版本管理
- vendored: quality-assessment（规则修复前后错误率对比与结构化质量评估）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 修复前后错误率对比；变更可回溯到具体规则

## 关联
- researchkit 技能映射：A5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
