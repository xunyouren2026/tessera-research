---
name: rp-086-simulated-review
description: 科研百步流程第 086 步（阶段七：写作与投稿）。当用户要做「同行模拟审稿，按真实标准写意见」，或明确要求执行科研流程第 086 步时使用。产出：outputs/086_sim_review.md。
---

# SKILL: simulated_review

> 步骤 086/100 · 阶段七：写作与投稿（081-092）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
同行模拟审稿，按真实标准写意见

## 输入
082-085

## 输出
模拟审稿意见（分 major/minor）

产物路径：`outputs/086_sim_review.md`

## 执行
```bash
python -m research_agent spec 086            # 查看本步真实规格与产物契约
python -m research_agent run 086 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 086             # 真实执行（缺 inputs/086_*.json 会如实 blocked，不代填）
python tests/check_step.py 86                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.review_sim（外部依赖·未安装（research-plugin/researchkit））：G4 review_simulate
- vendored: academic-paper-reviewer（参考技能·未随本机安装）：—
- vendored: peer-review（模拟同行评审）（参考技能·未随本机安装）：—
- vendored: sci-paper-reviewer（科研论文审稿）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 按目标 venue 标准；major 意见逐条可执行；不写空泛意见

## 关联
- researchkit 技能映射：G4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
