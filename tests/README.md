# tests/ — 测试、验收与科研副产品

本目录是 2026-12-27 从 `scripts/` 与项目根目录整理出来的测试层。它**不是运行期依赖**：
`research_agent/`、`scripts/next_step.py`、`scripts/build_steps.py` 不 import 这里的任何文件
（唯一例外：`research_agent/api.py` 的 `verify` 动作会 `subprocess` 调用 `tests/check_step.py`）。

## 目录

```
tests/
├── check_step.py                  # 单步 10 项硬判定（权威验收），写 verification/agent_NNN.json
├── inventory.py                   # 100 步全量盘点，写 verification/inventory.json
├── verify_001.py                  # 001 端到端验证，写 verification/verify_001.json
├── verify_api.py                  # 任意 AI 接口层回归（23 项），写 verification/verify_api.json
├── verify_skill_layer.py          # 接入层回归（frontmatter/执行节/死链/账本/安装副本一致性）
├── verify_smart_skill.py          # 智能层回归（L1-L4 + 物化端到端 + G1 快照门）
├── _acceptance_audit.py           # 验收断言“非恒真”审计，写 verification/_acceptance_audit.json
├── _audit_all.py                  # 独立全项目审计，写 verification/_audit_100.json
├── _mutation_probe.py             # 变异探测（改输入看是否被检出），写 verification/_mutation_probe.json
├── _tamper_probe.py               # 篡改产物探测，写 verification/_tamper_probe.json
├── _pdf_verify_all.py             # PDF 字节结构校验
├── _verify_chirality_001_input.py # 001 真实输入 schema 只读校验
├── _isolation.py                  # 测试隔离：执行前快照 outputs/+IMPLEMENTATION.md，执行后原样还原
├── run_regression.ps1             # 全量回归一键脚本（pwsh 7）：逐测试核对 40 个 real 步产物未被改
└── _byproducts/                   # 科研副产品（可整体删除，不影响任何运行/回归）
    ├── root_tmp/                  # 原根目录 _tmp_* / _probe* / _final* / _run* 及两个 _tmp_*_backup 目录（71 文件）
    ├── verification_logs/         # 原 verification/ 中未被引用的历史探测日志（127 文件，含 _cleanup_scan.json）
    └── _cleanup_scan.py           # 2026-12-27 盘点时用的临时扫描脚本
```

## 路径约定

所有脚本用 `Path(__file__).resolve().parents[1]` 定位 `E:\research_project`（扁平放在
`tests/` 下与原先在 `scripts/` 下同深度）。**不要在本目录下再建子目录放脚本**，否则
`parents[1]` 会失效；如需分目录请同步改 ROOT。

## 测试隔离（重要）

`research_agent.core.RunContext(mode="selftest")` 与 real 模式写同一个 `outputs/` 目录，
所以**任何直接 `execute()` 的测试都会把该步 real 产物覆盖成 selftest 产物**（017 的目录型
`017_fulltexts/` 还会被 selftest 的 FT001-004 混入而判失败）。

因此：`check_step.py`、`inventory.py`、`_acceptance_audit.py`、`verify_001.py`、
`verify_smart_skill.py`（019 端到端）、`verify_api.py`（auto 闭环）、
`_tamper_probe.py`、`_mutation_probe.py` 都已套 `_isolation.isolated_step_outputs()` /
`protect_real_outputs()`：执行前快照、执行后逐字节还原。测试跑完 real 产物不变。

`_isolation` 的两处坑（2026-12-27 已修）：
- 039 的 `outputs/039_raw_data/dryrun_*` 是只读文件，清空/还原前必须 `chmod` 去只读位再删，
  否则 `PermissionError: [WinError 5]`；
- 还原循环必须逐步 try/except，一步失败不能中断其余步的还原（否则会留下半还原状态）。

新增任何会执行步骤的测试（或直接 `python -m research_agent run NNN --selftest` 手工试跑）前，
也必须套同样的隔离；手工 `run NNN --selftest` 之后，若该步原本是 real（见 `verification/state.json`），
要用 `python -m research_agent run NNN`（无 --selftest）把该步 real 产物跑回来。

2026-12-27 已按 `next_step.json` 的 12-09 快照确认 real 步 40 个（001–003、009–013、015–046），
其余 60 步为 selftest。

## 回归命令（在 `E:\research_project` 下）

```powershell
pwsh -NoProfile -File tests\run_regression.ps1   # 一键全量回归 + 隔离自检（约 10 分钟）
python tests\check_step.py 1 19 39 100           # 单步硬判定
python tests\verify_skill_layer.py               # 应为 PASS 100/100 + 安装副本一致
python tests\verify_smart_skill.py               # 应为 74/74 ok=True
python tests\verify_api.py                       # 应为 23/23 ok=True
python scripts\next_step.py --self-test          # 应为 21/21
```

`run_regression.ps1` 先给 40 个 real 步 outputs 算 SHA256 清单，每跑完一个测试就核对一次，
最后打印 `real steps changed after tests:`；日志写 `tests/_last_regression.log`。
（注：脚本内函数名不要叫 `H`——PowerShell 里 `H` 是 `Get-History` 的内置别名，别名优先于函数。）

## 什么留在 verification/（不要移走）

- `agent_001.json` … `agent_100.json`：`next_step/state/api/check_step` 动态拼名读取的运行态。
- `state.json`、`next_step.json`、`negative_constraints.json`、`human_confirmations.jsonl`、
  `snapshot_demo_002*.json`、`verify_001.json`、`verify_api.json`、`verify_smart_skill.json`、`inventory.json`。
- 证据链：`021_source_*`（被 inputs 引用）、`014_*`（检索执行证据）、`chirality_*`/`cpt4_*`/`glue_*`（真实材料化快照与 G1 门）、
  `_INVALIDATED_003_004.md`、`research_note_021_022.md`、`001_supervisor_confirmation_TEMPLATE.json`、`035_selftest_*`、`oa_pdf/`、`pmc_html/`。
- 审计证书：`_acceptance_audit.*`、`_audit_100.*`、`_mutation_probe.*`、`_tamper_probe.*`、`_pdf_all_probe.json`、`_diag_state.json`。

## 回滚

`tests/_byproducts/root_tmp/*` 原名搬回 `E:\research_project\`；
`tests/_byproducts/verification_logs/*` 原名搬回 `verification/`；
`tests/*.py` 的 12 个脚本搬回 `scripts/`，并把 `research_agent/api.py`(2 处)、
`tests/verify_smart_skill.py`(1 处)、`scripts/legacy/build_steps.py` 模板里的 `tests/` 改回 `scripts/`，
重跑 `python scripts/build_steps.py` 并重新 Copy-Item `SKILL.md` 到已安装技能目录。