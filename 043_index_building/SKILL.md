---
name: rp-043-index-building
description: 科研百步流程第 043 步（阶段四：数据/材料准备与系统实现）。当用户要做「构建检索/索引（关键词+向量）」，或明确要求执行科研流程第 043 步时使用。产出：outputs/043_index/。
---

# SKILL: index_building

> 步骤 043/100 · 阶段四：数据/材料准备与系统实现（039-055）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
构建检索/索引（关键词+向量）

## 输入
042

## 输出
索引产物 + 构建参数

产物路径：`outputs/043_index/`

## 执行
```bash
python -m research_agent spec 043            # 查看本步真实规格与产物契约
python -m research_agent run 043 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 043             # 真实执行（缺 inputs/043_*.json 会如实 blocked，不代填）
python tests/check_step.py 43                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- FAISS（包管理器可装）：pip install faiss-cpu
- Elasticsearch（官网/在线服务）：https://www.elastic.co
- pgvector（官网/在线服务）：https://github.com/pgvector/pgvector
- vendored: medical-vector-search（向量检索索引构建）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 索引可复现（参数+版本登记）；抽样查询验证可用

## 关联
- researchkit 技能映射：（无直接映射，属流程管理步）
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
