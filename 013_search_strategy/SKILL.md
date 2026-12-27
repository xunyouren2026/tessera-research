---
name: rp-013-search-strategy
description: 科研百步流程第 013 步（阶段二：系统性文献综述）。当用户要做「设计数据库、布尔检索式、时间窗口、语言、纳入/排除标准」，或明确要求执行科研流程第 013 步时使用。产出：outputs/013_protocol.md。
---

# SKILL: search_strategy

> 步骤 013/100 · 阶段二：系统性文献综述（013-025）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
设计数据库、布尔检索式、时间窗口、语言、纳入/排除标准

## 输入
006 研究问题

## 输出
可复现检索协议

产物路径：`outputs/013_protocol.md`

## 执行
```bash
python -m research_agent spec 013            # 查看本步真实规格与产物契约
python -m research_agent run 013 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 013             # 真实执行（缺 inputs/013_*.json 会如实 blocked，不代填）
python tests/check_step.py 13                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- PRISMA 2020 模板（官网/在线服务）：http://prisma-statement.org
- researchkit retrieval.search.strategy（外部依赖·未安装（research-plugin/researchkit））：C1 search_strategy
- vendored: meta-protocol-writer（综述协议撰写）（参考技能·未随本机安装）：—
- vendored: inclusion-criteria-gen（纳入排除标准生成）（参考技能·未随本机安装）：—
- vendored: prospero-registration-helper（PROSPERO 注册）（参考技能·未随本机安装）：—
- vendored: INPLASY-registration-helper（INPLASY 注册）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 检索式逐库可复现；纳入/排除标准先于检索冻结；协议可写入综述方法章节

## 关联
- researchkit 技能映射：C1
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
