---
name: rp-008-feasibility-assessment
description: 科研百步流程第 008 步（阶段一：选题与开题）。当用户要做「评估数据、算力、时间、伦理四维可行性」，或明确要求执行科研流程第 008 步时使用。产出：outputs/008_feasibility.md。
---

# SKILL: feasibility_assessment

> 步骤 008/100 · 阶段一：选题与开题（001-012）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
评估数据、算力、时间、伦理四维可行性

## 输入
006/007 + 资源清单

## 输出
可行性评分 + 风险 + 备选方案

产物路径：`outputs/008_feasibility.md`

## 执行
```bash
python -m research_agent spec 008            # 查看本步真实规格与产物契约
python -m research_agent run 008 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 008             # 真实执行（缺 inputs/008_*.json 会如实 blocked，不代填）
python tests/check_step.py 8                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- researchkit question.feasibility（外部依赖·未安装（research-plugin/researchkit））：B4 feasibility_check
- researchkit compliance.ethics（外部依赖·未安装（research-plugin/researchkit））：ethics_check
- vendored: meta-feasibility-analyzer（可行性分析）（参考技能·未随本机安装）：—
- vendored: irb-application-assistant（伦理审查申请）（参考技能·未随本机安装）：—
- vendored: phi-prompt-guard（隐私信息防护）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 四维各有量化或明确判断；高风险项有替代路径；伦理涉及人/动物/敏感数据时触发合规清单

## 关联
- researchkit 技能映射：B4
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
