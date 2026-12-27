---
name: rp-093-response-letter-v1
description: 科研百步流程第 093 步（阶段八：返修、答辩与结题）。当用户要做「逐条修改「必须改」，有理有据回复「不同意」」，或明确要求执行科研流程第 093 步时使用。产出：outputs/093_response_v1.md。
---

# SKILL: response_letter_v1

> 步骤 093/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
逐条修改「必须改」，有理有据回复「不同意」

## 输入
092 + 修订稿

## 输出
回复信 v1

产物路径：`outputs/093_response_v1.md`

## 执行
```bash
python -m research_agent spec 093            # 查看本步真实规格与产物契约
python -m research_agent run 093 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 093             # 真实执行（缺 inputs/093_*.json 会如实 blocked，不代填）
python tests/check_step.py 93                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.response（外部依赖·未安装（research-plugin/researchkit））：G5 response_draft
- vendored: internal-comms（参考技能·未随本机安装）：—
- vendored: rebuttal-letter-strategist（回复信策略）（参考技能·未随本机安装）：—
- vendored: peer-review-response-drafter（审稿回复起草）（参考技能·未随本机安装）：—
- vendored: author-response-builder（审稿意见回复构建）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 每条意见有回应；不同意项有证据与礼貌论证；修改位置可定位

## 关联
- researchkit 技能映射：G5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
