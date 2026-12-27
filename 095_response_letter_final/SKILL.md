---
name: rp-095-response-letter-final
description: 科研百步流程第 095 步（阶段八：返修、答辩与结题）。当用户要做「导师审阅回复信语气与论证」，或明确要求执行科研流程第 095 步时使用。产出：outputs/095_response_final.md。
---

# SKILL: response_letter_final

> 步骤 095/100 · 阶段八：返修、答辩与结题（093-100）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
导师审阅回复信语气与论证

## 输入
093/094

## 输出
回复信终稿

产物路径：`outputs/095_response_final.md`

## 执行
```bash
python -m research_agent spec 095            # 查看本步真实规格与产物契约
python -m research_agent run 095 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 095             # 真实执行（缺 inputs/095_*.json 会如实 blocked，不代填）
python tests/check_step.py 95                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit writing.response（外部依赖·未安装（research-plugin/researchkit））：G5
- vendored: response-tone-polisher（回复语气润色）（参考技能·未随本机安装）：—
- vendored: medical-english-precision-editor（回复信英文精修）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 语气专业不对抗；每条论证有出处；承诺事项全部闭环

## 关联
- researchkit 技能映射：G5
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
