# 全项目盘点（按创建时间）与智能体分工安排 — 2026-12-27

范围：`E:\research_project` 全部一级目录 + 根文件（只读遍历，`CreationTime` 排序）。
盘点时整理已执行（见 §四），整理后：**2763 个文件 / 110.7 MB**。

## 一、按创建时间的六个批次

| 时间 | 对象 | 文件数 | 说明 |
|---|---|---|---|
| 11-15 12:59 | `001_topic_scoping` … `100_final_defense` | 1882 | 由 `steps_data.py` 批量生成（100 目录同秒创建） |
| 11-15 13:54–14:24 | `research_agent/`、`selftest_inputs/`、`scripts/`、`verification/` | 41 / 111 / 30 / 295 | 运行框架 → 合成自检材料 → 辅助脚本 → 验收输出 |
| 11-16 15:54 / 21:44 | `inputs/`、`.workbuddy/` | 47 / 4 | 真实输入（001–046） + 工作记忆日志 |
| 11-17 10:23–11:44 | `.backup_20261117/`、`references/`、`docs/` | 121 / 8 / 1 | 模板改造前备份、8 阶段渐进披露、AI 层路线图 |
| 11-17 ~ 11-18 | 步骤 `outputs/`、`verification/` 大量写入 | — | 真实材料化与验收（chirality / cpt4 / glue 系列） |
| 12-23 15:21 | 全项目 `__pycache__` | 101 目录 | 一次全量编译缓存刷新（无业务改动） |
| 12-25 / 12-26 | `.box-agent/`(2)、`shuimo3d/`(1) | 3 | **非本项目内容**：任务注册表、无关 HTML |
| 12-27 | `tests/` | 新建 | 本轮整理产物 |

结论：项目只有两次真正的"建设波次"（11-15 12:59 批量生成、11-17~18 真实跑）；12 月除编译缓存外无代码变更。

## 二、分类结果

| 类别 | 路径 | 规模 | 处置 |
|---|---|---|---|
| **核心-步骤** | 100 个 `NNN_slug/`（`SKILL.md` + `sNNN_*.py` + `outputs/`） | 1882 文件 / 68 MB | 不动 |
| **核心-框架** | `research_agent/`、`steps_data.py`、`scripts/next_step.py`、`build_steps.py`、`legacy/build_steps.py`、`organize.py`、`build_manifest.py` | 41 + 4 | 不动（`api.py` 只改 2 处路径） |
| **核心-输入** | `inputs/`(47)、`selftest_inputs/`(111) | 158 | 不动 |
| **核心-文档** | 根 `SKILL.md`/`README.md`/`AGENT_PROTOCOL.md`/`MANIFEST.json`/`research_tasks.md`/`config.json`、`references/`、`docs/` | 22 | 改路径文字，重新生成 100 份 SKILL.md |
| **运行态/证据** | `verification/`（`agent_001..100.json`、`state.json`、`next_step.json`、`021_source_*`、`014_*`、`chirality_*`/`cpt4_*`/`glue_*`、`oa_pdf/`、`pmc_html/` 等） | 295 文件 / 38.7 MB | **原地保留**（被代码/inputs 引用或为证据链） |
| **测试** | 12 个测试/验收脚本 | 迁移后 `tests/` 13 文件 | **→ `tests/`**，引用同步改 |
| **副产品** | 根目录 `_tmp_*`/`_probe*`/`_final*`/`_run*` + 两个 `_tmp_*_backup` 目录；`verification/` 中 126 个未被引用探测日志；`scripts/_cleanup_scan.py` | 199 文件 / 448 KB | **→ `tests/_byproducts/`** |
| **备份（保留）** | `.backup_20261117/` | 121 文件 / 0.26 MB | 不动（用户先前同意的备份点） |
| **无关** | `shuimo3d/index.html`、`.box-agent/`、`.workbuddy/` | 3 + 4 | 不动，待用户定夺 |

## 三、逐项判定依据（防止误移）

- `verification/agent_NNN.json`（100 个）是 `next_step / state / api / check_step` **动态拼名**读取的运行态，文本扫描会误判"未引用"——必须原地。
- `chirality_* / cpt4_* / glue_*`（G1 门、raw snapshots、materialize）与 `glue_pool.json`、`glue_oa_pool.json` 是 `scripts/_materialize_*.py` 的输入/输出，也是 `inputs/001–016` 真实性的血缘证据——原地。
- `verification/021_source_verification.md`、`021_source_crossref_raw.json` 被 `inputs/024_input.json`、`inputs/037_input.json`、`inputs/043_input.json` 正文点名引用——原地。
- `verification/014_*` 是 014 检索执行的真实记录（Crossref/OpenAlex 导出 CSV）——原地。
- 6 个 `scripts/_materialize_*` / `_collect_*` / `_pdf_text` / `_pmc_fulltext` / `_gen_snapshot_demo002` 属"课题专项工具"，不是垃圾；删了会破坏证据复现，留在 `scripts/`。
- 历史 `outputs/`、`selftest_inputs/053_input.json` 里残留的旧路径 `scripts/check_step.py`：属历史快照，不回改。

## 四、本轮已执行的整理

1. 新建 `tests/`，迁入 12 个测试脚本（与 `scripts/` 同深度，`parents[1]` 仍指向项目根，无需改 ROOT）。
2. 同步引用：`research_agent/api.py` 2 处（`verify` 命令串 + `_act_verify` 实际调用）、`tests/verify_smart_skill.py` 1 处、`scripts/legacy/build_steps.py` 模板 1 处、`SKILL.md`、`README.md`、`SMART_SKILL_DELIVERY.md`；4 个脚本文件头的用法说明。
3. 重跑 `python scripts/build_steps.py`：100 份 `SKILL.md` 全部刷新为 `python tests/check_step.py NNN`，账本已保留 44 项状态；`SKILL.md` 重新 Copy-Item 到 `C:\Users\小冰\DoubaoWork\skills\research-workflow-100\`。
4. 副产品迁入 `tests/_byproducts/{root_tmp,verification_logs}`（199 文件）；`tests/README.md` 写明目录、路径约定、回归命令与回滚步骤。
5. 回归：`verify_skill_layer` PASS 100/100 + 安装副本一致；`verify_smart_skill` 74/74；`verify_api` 23/23；`next_step --self-test` 21/21；`check_step 1 19 100` 全 ok；`verify_001` ok；`_acceptance_audit` 100/100；`_tamper_probe`/`_mutation_probe` 跑通；`api verify {"step":1}` 走新路径返回 ok。

## 四·补、测试隔离（12-27 发现并修复的副作用）

**事故**：`research_agent.core.RunContext(mode="selftest")` 与 real 模式共用 `NNN_slug/outputs/`。
测试脚本一执行步骤，就把该步 real 产物覆盖成 selftest 产物（017 的目录型 outputs 还会把
FT001-004 混进去）。当天全量回归时 40 个 real 步被改写过，已用 `python -m research_agent run NNN`
全部重跑回 real（017 需先清空 `017_fulltext_retrieval/outputs/017_fulltexts/`）。

**根治**：新增 `tests/_isolation.py`
- `isolated_step_outputs(n)`：快照 outputs/ + IMPLEMENTATION.md → 清空 → 执行 → 逐字节还原；
- `protect_real_outputs()`：把所有 result_mode=="real" 的步整体快照，退出时还原。
- 已接入：`check_step.py`、`inventory.py`、`_acceptance_audit.py`、`verify_001.py`、
  `verify_smart_skill.py`（019 端到端）、`verify_api.py`（整个 main）、`_tamper_probe.py`、`_mutation_probe.py`。

**两个坑（已修）**：
1. 039 的 `outputs/039_raw_data/dryrun_*` 是只读文件，清空/还原前要先去只读位（`chmod S_IWRITE`），
   否则 `PermissionError: [WinError 5]`，`_clear_dir` 中途失败还会打断其余步的还原；
2. `verify_api.py` 里 `orchestrator.self_test()` 会以 selftest 模式真实执行 001/003/004 再写 outputs/，
   必须把整个 `main()` 包在 `protect_real_outputs()` 里（只包 `run_auto` 那段不够）。

**状态**：001–003、009–013、015–046 共 40 步 real，其余 60 步 selftest；`verification/state.json`
已按此重建。`tests/run_regression.ps1` 为带隔离自检的一键回归脚本（逐测试核对 40 个 real 步的
SHA256 是否变化）。新增任何会执行步骤的测试前必须套 `_isolation`。

## 五、智能体安排（建议）

**边界总原则（先定谁也不许碰谁）**

| 角色 | 只读 | 只写 | 禁止 |
|---|---|---|---|
| 阶段执行体（8 个，按阶段派） | 自己的 `NNN_slug/`、`inputs/NNN_*`、上游阶段摘要、`references/phase-K.md` | 自己的 `NNN_slug/outputs/`、`inputs/` 新文件、`research_tasks.md` 对应行 | 改 `steps_data.py`、改 `tests/`、改别人阶段的 outputs、直接联网绕过 materialize |
| 测试/验收体（1 个，归口 `tests/`） | `tests/`、`verification/` | `verification/*.json`（回归报告） | 改任何步骤实现或 output；改断言让测试变绿 |
| 框架维护体（1 个，归口 `research_agent/` + `scripts/`） | 全项目 | `research_agent/`、`scripts/`、`steps_data.py`（变更须重跑 build_steps + 回归） | 动 `verification/` 证据、动 `tests/` |
| 清理/归档体（1 个） | `tests/_byproducts/`、`.backup_20261117/`、`shuimo3d/` | 只做移动/删除，且先列清单 | 碰核心/证据/运行态 |

**派活顺序（每轮一个短任务，前后依赖串行）**

1. **P0 测试体**：在 `tests/` 归位后跑一遍全量回归并落报告（本轮已代跑，可复跑复核）。
2. **P1 清理体**：处置 §六 的四个待决项（列清单 → 用户点头 → 移动）。
3. **P2 审计体**：复核 `_audit_all` 报出的 6 条既有 `constant_true_check`（001/005/006/011/012/067），只报告不擅改。
4. **P3 阶段体（1 个先行）**：拿用户的一句话课题，从 001 走到 002，把"缺料清单"变成可填的 `inputs/` 模板。
5. **P4 阶段体（8 个并行）**：只有 `inputs/` 就位且上一阶段出口产物存在时才放行；未就位就只做 selftest（且必须标注 SYNTHETIC）。
6. **P5 框架体**：按需改 `steps_data.py` / 模板 → `build_steps.py` → 测试体回归 → 同步安装副本。

**一句话**：80% 的目录属于核心 + 证据，已守死；本轮只把 `tests/` 和 448 KB 副产品从主路径上摘出去，没有删任何东西。

## 六、待决项（需要你拍板）

1. `shuimo3d/index.html`（61 KB，12-26 创建，与本项目无关）要不要移出项目根？
2. 根 `__pycache__` 与 100 个步骤目录的 `__pycache__`（12-23 生成）是否清理（清理后首次运行会重编译，无功能影响）？
3. `scripts/_diag_state.py`、`scripts/_make_report.py` 是 11-16 的一次性开发诊断/报告生成器，是否也归到 `tests/_byproducts/`（它们在 `scripts/` 但不被任何代码 import）？
4. `tests/_byproducts/` 是否只保留到下一次整理，还是现在就整体删掉（不影响任何运行/回归）？