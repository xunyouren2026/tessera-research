---
name: rp-055-implementation-chapter
description: 科研百步流程第 055 步（阶段四：数据/材料准备与系统实现）。当用户要做「写系统实现/方法章节」，或明确要求执行科研流程第 055 步时使用。产出：outputs/055_impl_chapter.md。
---

# SKILL: implementation_chapter

> 步骤 055/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
写系统实现/方法章节

## 输入
039-054

## 输出
实现章节稿

产物路径：`outputs/055_impl_chapter.md`

## 执行
```bash
python -m research_agent spec 055            # 查看本步真实规格与产物契约
python -m research_agent run 055 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 055             # 真实执行（缺 inputs/055_*.json 会如实 blocked，不代填）
python tests/check_step.py 55                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- Overleaf（官网/在线服务）：https://www.overleaf.com
- vendored: method-writing（方法章节写作）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 他人可按章节复现；引用 Git 标签与环境快照；不写结果数字

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
