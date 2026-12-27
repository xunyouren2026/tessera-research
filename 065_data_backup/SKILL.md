---
name: rp-065-data-backup
description: 科研百步流程第 065 步（阶段五：正式实验/数据收集）。当用户要做「原始数据备份，计算校验和」，或明确要求执行科研流程第 065 步时使用。产出：outputs/065_backup_manifest.json。
---

# SKILL: data_backup

> 步骤 065/100 · 阶段五：正式实验/数据收集（056-068）
> 入口技能：`research-workflow-100`（项目根 `SKILL.md`，负责 8 阶段路由）

## 职责
原始数据备份，计算校验和

## 输入
039-064 产物

## 输出
备份 + 校验和清单

产物路径：`outputs/065_backup_manifest.json`

## 执行
```bash
python -m research_agent spec 065            # 查看本步真实规格与产物契约
python -m research_agent run 065 --selftest  # 合成材料自检（产物仅供工程验证，非科研证据）
python -m research_agent run 065             # 真实执行（缺 inputs/065_*.json 会如实 blocked，不代填）
python tests/check_step.py 65                  # 机器验收（10 项硬判定）
```

## 现成工具/插件
- rsync / md5sum（官网/在线服务）：https://rsync.samba.org
- researchkit infra.backup（外部依赖·未安装（research-plugin/researchkit））：E4/M8 backup_verify
- DVC（包管理器可装）：pip install dvc
- vendored: file-security-toolkit（备份加密、敏感信息脱敏与口令强度校验）（参考技能·未随本机安装）：—

## 本机可直接调用的真实技能
`academic-research`、`scientific-agent-skills`、`pdf`、`sheet`、`chart-visualization`、`aiq-research-audit`。
（上方标注「未随本机安装 / 未安装」的条目仅作方法参考，调用前须先落地；不要按路径直接调用。）

## 验收标准
- 备份后哈希比对一致；异地/异介质一份；校验和登记

## 关联
- researchkit 技能映射：E4/M8
- 进度登记：完成本步后在 `../research_tasks.md` 把状态改为「已完成」并提交 Git
