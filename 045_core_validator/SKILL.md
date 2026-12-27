---
name: rp-045-core-validator
description: 科研百步流程第 045 步（阶段四：数据/材料准备与系统实现）。当用户要做「实现核心校验器/验证模块」，或明确要求执行科研流程第 045 步时使用。产出：outputs/045_validator/。
---

# SKILL: core_validator

> 步骤 045/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
实现核心校验器/验证模块

## 输入
027 指标定义

## 输出
验证器代码 + 测试

产物路径：`outputs/045_validator/`

## 执行
```bash
python -m research_agent spec 045            # 查看本步真实规格与产物契约
python -m research_agent run 045 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 045             # 真实执行（缺 inputs/045_*.json 会如实 blocked，不代填）
python tests/check_step.py 45                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit verify.*（外部依赖·未安装（research-plugin/researchkit））：I/K 全系：独立复算/数据完整性/幻觉标记
- vendored: code-refactor-for-reproducibility（校验器代码文档化与可复现规范化）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 验证器独立于生成代码（物理分离）；对错误输入必须报错而非放过

## 关联
- researchkit 技能映射：I1-I7/K1-K10
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
