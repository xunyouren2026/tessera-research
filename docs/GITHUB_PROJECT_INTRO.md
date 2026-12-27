# Tessera — 科研百步工作流（research-workflow-100）
### Tessera — a 100-step, machine-verifiable research workflow：让任意 AI 都能驱动 100 步科研全流程、且每一步都可机器验收、可追溯、可复现的「超级 SKILL」项目

> **一句话**：把一篇论文从"选题"到"答辩"拆成 100 个有输入契约、有产物落盘、有硬验收、有进度账本的步骤；
> 用纯确定性、零模型、零联网的 Python 框架把每一步的执行、校验、记账、决策全部工具化，让 AI 负责"想与写"，框架负责"不许糊弄"。

---

## 一、项目是什么

`research_project` 是一个**通用科研 100 步编排技能**。它不绑定任何具体课题，任何学科、任何方向的科研项目都可以套用。

整个仓库由四块组成：

1. **100 个步骤目录**：`001_topic_scoping` … `100_final_defense`。每个目录里有
   - `SKILL.md`：单步技能描述（职责、输入、输出、执行方式、验收标准、工具索引），带 YAML frontmatter；
   - `sNNN_slug.py`：该步的 Python 实现（含输入读取、产物生成、验收断言、内嵌 `self_test()` 用例）；
   - `IMPLEMENTATION.md`：实现说明；
   - `outputs/`：该步运行产物（落盘才算做完）。
2. **运行框架 `research_agent/`**：一个 4,000 余行的纯标准库 Python 包，负责规格加载、步骤注册、上下文构造、产物存储、账本记录、状态快照、断言校验、编排调度与统一 API。
3. **智能层与接口层**：`scripts/next_step.py`（L1 决策）、`research_agent/materialize.py`（L2 取材）、`research_agent/claims.py`（L3 判断）、`research_agent/state.py`（L4 记忆）、`research_agent/sources/snapshot.py`（G1 快照门），以及 `research_agent/api.py` + `orchestrator.py` 组成的「任意 AI 调用入口」——一条命令或一次 `import` 就能驱动整个流程。
4. **质量与测试体系 `tests/`**：12 个验收/回归/探测脚本 + 隔离工具 `_isolation.py` + 一键回归脚本 `run_regression.ps1` + 被剥离出来的科研副产品 `_byproducts/`。

项目的规模数据（截至 2026-12-27）：

| 指标 | 数值 |
|---|---|
| 步骤数 | 100（8 个阶段） |
| 单步实现代码 | 约 26.8 万行 Python（含每步内嵌自测） |
| 运行框架 `research_agent/` | 约 4,156 行 |
| 规格唯一真源 `steps_data.py` | 854 行，100 条步骤定义 |
| 工具脚本 `scripts/` | 约 5,300 行 |
| 单步 `SKILL.md` | 100 份（`rp-001-*` … `rp-100-*`） |
| 阶段参考 `references/phase-1..8.md` | 8 份 |
| 人工闸门（需真人确认的步） | 46 步 |
| 统一 API action | 12 个 |
| 已真实跑通的 real 步 | 40 个（001–003、009–013、015–046） |
| selftest 步 | 60 个 |
| 真实输入 `inputs/` | 47 个契约文件 |
| 合成自检输入 `selftest_inputs/` | 111 个文件 |
| 回归状态 | verify_skill_layer 100/100、verify_smart_skill 74/74、verify_api 23/23 |

---

## 二、为什么做这个项目

用 AI 做科研，最大的风险不是"不会写"，而是**看起来很顺、其实无人负责**：

- 让它做文献综述，它给你一段通顺的文字，但说不出每条论断来自哪篇文章；
- 让它设计实验，它给的样本量、指标、对照条件是"凭感觉"的，换个人复核就散架；
- 让它写论文，中间"做了哪些步骤、哪些做了、哪些没做、哪些被人工否决过"全无记录；
- 同一个 Agent 既生成结果又评价自己，永远"全部通过"。

这个项目针对上述每一个痛点给出工程化回答：

- **把科研流程拆成 100 个编号步骤**，每一步都有唯一的输入契约、产物路径和验收标准，没有落盘的产物等于没做；
- **生成与验证物理分离**：想校验的步骤（064 完整性检查、070 假设检验、071 假设检查、072 敏感性、078 红队、079 结论降级、084 引文核验、085 内部一致性、086 模拟评审）与生成稿件的步骤拆成不同的编号，杜绝"自己写自己夸"；
- **真实模式与自检模式严格隔离**：`mode=real` 只读 `inputs/` 的真实材料，缺材料就 `blocked=True` 如实停下；`mode=selftest` 用合成材料跑通工程链路，并强制标注「SYNTHETIC，非科研证据」；
- **失败与阴性结果只增不减**：035 失败点日志、062 失败案例库，禁止删改以美化结论；
- **46 步人工闸门只记录不代签**：AI 不能替人签字批准（是否 `requires_human` 由各步实现代码为唯一真源，API 用 `ledger_confirm` 登记时必须写明确认人）；
- **验收以机器硬判定为准**：`check_step.py` 的 10 项硬判定（行数、编译、导入、自测用例数、执行断言、静态审计、反硬编码、数据血缘调用等）全过才算 `ok=true`，不靠"感觉做完了"。

反过来说，这个项目**不追求让 AI 替你做科研**。它做的是科研的"制度"：把该有的步骤、该交的材料、该守的边界编程化，让 AI 在这个制度内工作，产生的结果能被另一个人类或另一个 AI 复核。

---

## 三、核心特性一览

1. **100 步全流程覆盖**：从选题开题、系统性文献综述（PRISMA）、研究设计与预实验、数据与系统实现、正式实验、数据分析与统计检验、论文写作与投稿，到返修与答辩结题。
2. **三层渐进披露**：L0 根路由 `SKILL.md`（8 阶段地图 + 起点路由表 + 硬规则）→ L1 阶段参考 `references/phase-N.md` → L2 单步 `NNN_slug/SKILL.md`。强制"一次只加载一步"，避免上下文爆炸。
3. **统一超级 SKILL 接口**：`python -m research_agent api <action> '{json}'`，stdout 只有统一 JSON 信封 `{api_version, action, ok, error, data}`，退出码 0/2 语义化；或 `from research_agent.api import call; call("next", goal="review")`。
4. **12 个 action**：`capabilities`（自我发现）、`manifest`、`status`、`describe`、`next`、`run`、`run_many`、`verify`、`materialize`、`snapshot_gate`、`auto`、`ledger_confirm`。
5. **自动编排闭环 `auto`**：decide → execute → verify 循环推进，碰到人工闸门、缺输入或上游未完成会停下并给出 `stop_code`（如 `HUMAN_GATE_PENDING`、`MISSING_INPUT`）。
6. **L1 决策器 `next_step.py`**：读取进度账本、验收报告、产物存在性与上游依赖，输出"下一步做哪步、为什么、缺什么材料、该回退哪一步"；对 selftest 产物一律不视为完成。
7. **L2 取材器 `materialize.py`**：把带锚点的本地文本/JSON 物化成 019 结构化抽取的输入契约；每条必须带 `source_url` + 位置锚点，引文逐字核对，缺锚点或假引文直接拒收。
8. **L3 判断层 `claims.py`**：claim 强度分 A–E 五级，按确定性 rubric 规则只降不升、改动留痕，append-only 哈希链防篡改，支持人工抽样记录。
9. **L4 记忆层 `state.py`**：`state.json` 全量快照（每一步的 result_mode、artifact_sha256、账本状态）、append-only 运行日志、resume/diff，以及把 035/062 的失败库转成 `negative_constraints` 负向约束。
10. **G1 快照门 `sources/snapshot.py`**：AI 侧检索得到的命中必须先落成 raw 快照（url + 时间 + sha256 + 原文片段 + 检索式），无快照不得进 `inputs/`；能验伪、能检出篡改。
11. **机器验收 `check_step.py`**：对任意一步执行 10 项硬判定，写 `verification/agent_NNN.json`。
12. **测试隔离 `_isolation.py`**：所有测试执行步骤前先快照 `outputs/` 与 `IMPLEMENTATION.md`，执行后逐字节还原，保证测试永远不改写真实产物。

---

## 四、仓库结构与数据流

```
E:\research_project\
├── SKILL.md                    # L0 根路由：research-workflow-100（唯一入口）
├── README.md                   # 本仓库说明
├── steps_data.py               # 100 步规格唯一真源（职责/输入/输出/验收/工具映射）
├── config.json                 # 全局方法学参数（alpha=0.05、power=0.8、seed、校正方法…）
├── MANIFEST.json               # 机器可读技能清单（12 action 的 schema、8 阶段、46 闸门、边界）
├── AGENT_PROTOCOL.md           # 给任意 AI 的完整调用协议（工作流/停止码/模式/闸门/话术）
├── research_tasks.md           # 进度账本（100 行，生成器重跑时保留已有状态）
├── SMART_SKILL_DELIVERY.md / FINAL_DELIVERY_REPORT.md   # 交付说明
│
├── 001_topic_scoping/ … 100_final_defense/    # 100 个步骤目录（1882 文件 / 68 MB）
│      ├── SKILL.md            # 单步技能（frontmatter + 职责/输入/输出/执行/验收）
│      ├── sNNN_*.py           # 单步实现 + 内嵌 self_test()
│      ├── IMPLEMENTATION.md   # 实现说明
│      └── outputs/            # 运行产物（_result.json / _manifest.json / 业务产物 / run_events.jsonl）
│
├── research_agent/             # 运行框架（纯标准库）
│      ├── core.py             # RunContext / 产物存储 / 步骤执行主流程
│      ├── spec.py             # 步骤规格加载
│      ├── registry.py         # 步骤类加载 / 静态审计 / 导入审计
│      ├── io.py               # 原子写、哈希、时间戳
│      ├── ledger.py           # 进度账本读写
│      ├── verification.py     # 编译审计 / 反硬编码审计 / 自测审计
│      ├── cli.py              # python -m research_agent list/spec/run/run-all/audit/verify/ledger
│      ├── api.py              # 12 个 action 的统一 JSON 接口
│      ├── orchestrator.py     # auto 自动编排闭环
│      ├── state.py            # L4 记忆：状态快照 / run log / resume / negative constraints
│      ├── claims.py           # L3 判断：claim A–E 强度 / 哈希链
│      ├── materialize.py      # L2 取材：锚点物化与引文核验
│      └── sources/snapshot.py # G1 快照门
│
├── scripts/                    # 运行期工具（被 research_agent 调用）
│      ├── build_steps.py      # 生成器入口 → legacy/build_steps.py（SKILL_TEMPLATE + render_skill）
│      ├── next_step.py        # L1 决策器
│      ├── build_manifest.py   # 从代码生成 MANIFEST.json（防文档漂移）
│      ├── organize.py         # 目录整理
│      └── _materialize_*.py / _collect_*.py   # 课题专项材料化脚本（证据血缘）
│
├── tests/                      # 测试 / 验收 / 回归（非运行期依赖）
│      ├── check_step.py       # 单步 10 项硬判定（权威验收）
│      ├── inventory.py        # 100 步全量盘点
│      ├── verify_001.py / verify_api.py / verify_skill_layer.py / verify_smart_skill.py
│      ├── _acceptance_audit.py / _audit_all.py / _mutation_probe.py / _tamper_probe.py
│      ├── _pdf_verify_all.py / _verify_chirality_001_input.py
│      ├── _isolation.py       # 测试隔离（快照→执行→逐字节还原）
│      ├── run_regression.ps1  # 一键全量回归 + 隔离自检
│      └── _byproducts/        # 科研副产品（199 文件，可整体删除）
│
├── inputs/                     # 真实输入材料（47 个契约文件）
├── selftest_inputs/            # 合成自检材料（111 个文件，SYNTHETIC）
├── references/                 # phase-1.md … phase-8.md（L1 阶段参考）
├── verification/               # 运行态与证据（state.json / next_step.json / agent_NNN.json / 各类报告）
└── docs/                       # AI_LAYER_ROADMAP.md、PROJECT_INVENTORY_20261227.md
```

**一次单步运行的数据流**：

```
inputs/NNN_*.json（真实）  或  selftest_inputs/NNN_input.json（合成）
        │
        ▼
run NNN [--selftest]  →  research_agent.core.RunContext
        │  读上游步的 outputs（血缘声明 require_input / optional_input / upstream）
        ▼
sNNN_*.py::execute()  →  写 outputs/ 业务产物 + _manifest.json + _result.json + run_events.jsonl
        │
        ▼
tests/check_step.py NNN  → 10 项硬判定 → verification/agent_NNN.json（ok=true 才算过）
        │
        ▼
research_agent.state --build  → verification/state.json（result_mode、artifact_sha256）
        │
        ▼
scripts/next_step.py  → verification/next_step.json（下一步 + 理由 + 缺料 + 回退候选）
```

---

## 五、100 步流程地图（8 阶段）

| 阶段 | 步号 | 内容 | 出口产物 |
|---|---|---|---|
| 阶段一：选题与开题 | 001–012 | 方向 → 初步检索 → 摘要筛选 → 深读矩阵 → 缺口识别 → 研究问题 → 子问题/假设 → 可行性 → 开题稿 v1 → 导师审阅 → 修改 → 开题答辩 | `012_defense_qa.md` |
| 阶段二：系统性文献综述 | 013–025 | 检索策略 → 检索执行 → 去重 → 标题摘要筛选 → 全文获取 → 全文筛选 → 结构化抽取 → 聚类 → 共识 → 矛盾 → 隐含假设 → 综述稿 → 导师审阅 | `024_review_draft.md` |
| 阶段三：研究设计与预实验 | 026–038 | 操作化 → 指标定义 → 条件设计 → 数据源设计 → 样本量/功效 → 标注协议 v1 → 标注者间试标 → 协议 v2 → 预实验 → 失败点日志 → 设计修订 → 方法章草稿 → 设计审批 | `038_approval.md` |
| 阶段四：数据/材料准备与系统实现 | 039–055 | 原始数据采集 → 结构化脚本 → 人工抽检 → 规则修正 → 索引构建 → 基线实现 → 核心校验器 → 改进实现 → 单元测试 → 评估集构建 → 评估集标注 → 第二标注者 → 金标准 → 试跑 → 环境快照 → 版本标签 → 实现章 | `055_impl_chapter.md` |
| 阶段五：正式实验/数据收集 | 056–068 | 实验协议 → 基线全跑 → 改进全跑 → 差异复核 → 消融 → 敏感性 → 失败案例库 → 失败分类 → 记录完整性检查 → 数据备份 → 结果版本标签 → 结果章 → 结果审阅 | `068_results_review.md` |
| 阶段六：数据分析与解释 | 069–080 | 描述统计 → 假设检验 → 假设检查 → 敏感性分析 → 失败分布 → 阴性结果解读 → 基线比较 → 讨论章 → 局限性 → 红队评审 → 结论降级 → 讨论审批 | `080_approval.md` |
| 阶段七：写作与投稿 | 081–092 | 选刊 → 完整初稿 → 摘要引言 → 引文核验 → 内部一致性 → 模拟评审 → 按评审修改 → 导师终审 → 格式化 → 投稿 → 答辩准备 → 审稿意见分类 | `092_review_classification.md` |
| 阶段八：返修、答辩与结题 | 093–100 | 回复信 v1 → 补充实验 → 回复信终稿 → 返修提交 → 论文整合 → 答辩幻灯片 → 预答辩 → 终稿答辩 | `100_final_thesis.pdf` |

**起点路由表**（根 `SKILL.md` 内置）：用户说"帮我想选题"→ 从 001 开始；说"写开题"→ 006/008；说"做文献综述/PRISMA"→ 013；说"设计实验/算样本量"→ 026；说"采数据/写实现"→ 039；说"跑正式实验"→ 056；说"消融/敏感性"→ 060；说"统计分析"→ 069；说"写论文/投稿"→ 081；说"回复审稿意见"→ 092；说"答辩/终稿"→ 097。跨阶段跳步时必须先用 `spec` 查上游依赖，缺上游就回去补。

**46 步人工闸门**（需要真人判断的步骤）：001/003/004/010/011/012、016/017/018/019/024/025、027/028/029/030/032/036/038、041/049/050/051、059/068、076/077/078/080、081/083/086/087/088/089/090/091/092、093/094/095/096/097/098/099/100。人工闸门只记录不代签，缺记录一律写 `pending`，`check_step` 过了 ≠ 人已批准。

### 各阶段在做什么（逐步说明）

**阶段一：选题与开题（001–012）**。这是整条链上"把想法变成可研究问题"的一段。001 先接住用户的方向构想与导师确认记录，产出一个排过序的方向候选与打分；002 做初步检索看这个方向有没有文献基础；003 对摘要做筛选，把明显不相关的剔掉并给出 PRISMA 计数；004 把留下的文献整理成深读矩阵，标明哪篇读了哪篇没读到（缺口也要写出来）；005 在深读矩阵上识别研究缺口（gap）、给出证据链接；006 把缺口收束成一个明确的研究问题；007 拆子问题与可检验假设；008 做可行性评估；009 写开题稿 v1；010 是导师审阅（人工闸门）；011 按意见修改；012 是开题答辩记录与 Q&A。出口产物是 `012_defense_qa.md`。这一阶段的路由起点取决于用户手上有多少材料：只有构想就从 001 走；已经有研究问题可以从 008 走；已经有开题稿可以直接进 010。

**阶段二：系统性文献综述（013–025）**。这是一条严格按 PRISMA 逻辑组织的链。013 先定检索策略（数据库、检索式、时间窗、纳排标准），并写成可复算的协议；014 执行检索并保留真实记录（时间、命中数、检索式原文）；015 去重（标题相似度阈值来自 `config.json`，默认 0.88）；016 标题摘要筛选（人工闸门）；017 全文获取（合规提示，全文要落盘到目录型产物里）；018 全文筛选（人工闸门）；019 结构化抽取，把每篇文献按统一字段抽成条目，每条都要有来源锚点；020 主题聚类；021 共识识别；022 矛盾识别；023 隐含假设挖掘；024 把以上综合成综述稿；025 导师审阅。出口产物是 `024_review_draft.md`。这一阶段最忌"凭印象综述"，所以每一步都有计数与可追溯的中间表，`materialize.py` 还会在 019 之前把材料逐字核验一遍。

**阶段三：研究设计与预实验（026–038）**。把研究问题翻译成可执行的研究设计。026 操作化（把抽象概念落成可测量变量）；027 指标定义；028 条件设计；029 数据源设计；030 样本量与功效分析（alpha=0.05、power=0.8 等全局参数来自 `config.json`，结果用 `seed` 固定可复现）；031 标注协议 v1；032 标注者间试标（算一致性）；033 协议 v2；034 预实验；035 失败点日志（只增不减）；036 设计修订；037 方法章草稿；038 设计审批（人工闸门）。出口产物 `038_approval.md`。这一阶段的设计哲学是"能先试跑一小圈就先试跑"，预实验的目的就是暴露 035 的失败点，再回来改设计，而不是等正式实验才发现跑不通。

**阶段四：数据/材料准备与系统实现（039–055）**。这一阶段最像软件工程。039 原始数据采集（产物含 dry-run 声明，其中的 `dryrun_*` 文件是只读的，防止误改）；040 结构化脚本；041 人工抽检（人工闸门）；042 规则修正；043 索引构建；044 基线实现；045 核心校验器；046 改进实现；047 单元测试；048 评估集构建（人工设计）；049 评估集标注；050 第二标注者；051 金标准；052 试跑输出；053 环境快照；054 版本标签；055 实现章。出口产物 `055_impl_chapter.md`。这一阶段产出的脚本、索引、评估集都是后续所有数字的来源，所以 047 的单元测试、053 的环境快照与 054 的版本标签缺一不可。

**阶段五：正式实验/数据收集（056–068）**。056 实验协议；057 基线全跑；058 改进全跑；059 差异复核（人工闸门）；060 消融研究；061 敏感性研究；062 失败案例库（只增不减）；063 失败分类；064 记录完整性检查（验证类步骤，与生成步骤分离）；065 数据备份；066 结果版本标签；067 结果章；068 结果审阅（人工闸门）。出口产物 `068_results_review.md`。这一阶段的关键词是"完整"：所有跑过的配置、所有失败样例都要在，不允许只留成功的。

**阶段六：数据分析与解释（069–080）**。069 描述统计；070 假设检验；071 假设前提检查（正态性、独立性、方差齐性等）；072 敏感性分析；073 失败分布；074 阴性结果解读；075 基线比较；076 讨论章（人工闸门）；077 局限性；078 红队评审（专门挑自己毛病，验证类）；079 结论降级（发现证据支撑不足时，把结论强度往下调——只降不升）；080 讨论审批。出口产物 `080_approval.md`。这一阶段把"红队"和"结论降级"写成必须走的步骤，就是为了对抗 AI 写作中最常见的"过度自信"。

**阶段七：写作与投稿（081–092）**。081 选刊（人工闸门）；082 完整初稿；083 摘要与引言（人工闸门）；084 引文核验（逐条对照来源，验证类）；085 内部一致性检查（数字前后是否对得上，验证类）；086 模拟评审（验证类）；087 按评审修改；088 导师终审（人工闸门）；089 格式化；090 投稿（AI 不代投，只记录状态）；091 答辩准备 v1；092 审稿意见分类。出口产物 `092_review_classification.md`。

**阶段八：返修、答辩与结题（093–100）**。093 回复信 v1；094 补充实验；095 回复信终稿；096 返修提交；097 论文整合；098 答辩幻灯片；099 预答辩；100 终稿答辩。出口产物 `100_final_thesis.pdf`。这一阶段结束意味着 100 步全部走完，此时 `state.json` 里 100 个步骤的 `result_mode`、`artifact_sha256`、账本状态应当自洽可复算。

---

## 六、运行框架 `research_agent/` 拆解

| 模块 | 职责 |
|---|---|
| `core.py` | `RunContext`（步号、模式、输入目录、产物存储 `ArtifactStore(spec.outputs_dir)`、上游读取）、`context_for(n, mode=...)`、步骤执行主流程 `run()` 与结果落盘 `_result.json` / `run_events.jsonl` |
| `spec.py` | 从 `steps_data.py` 加载 100 步规格：slug、职责、输入、输出、产物相对路径、验收项 |
| `registry.py` | 动态加载 `sNNN_*.py` 步骤类；`static_audit()`（行数、结构、血缘调用）、`import_audit()`（真实 import 检查） |
| `io.py` | 原子写 JSON、SHA256、UTC 时间戳等基础工具 |
| `ledger.py` | `research_tasks.md` 账本读写（未开始→进行中→待验证→已完成） |
| `verification.py` | `compile_audit()`、`hardcode_audit()`（反硬编码规则）、`self_test_audit()`（每步必须有 ≥40 条自测用例） |
| `cli.py` | `python -m research_agent list|spec|run|run-all|audit|verify|ledger` 命令行 |
| `api.py` | 统一 API：12 个 action 的 handler，纯 JSON 信封，不调模型、不联网 |
| `orchestrator.py` | `run_auto()`：读决策 → 前置检查（人工闸门/缺输入/上游依赖）→ 执行 → 记录 trace → 直到停止码 |
| `state.py` | `state.json` 构建、run log 追加、resume、diff、negative constraints 导出 |
| `claims.py` | claim 强度 A–E、rubric 规则、只降不升、append-only 哈希链 |
| `materialize.py` | 带锚点文本/JSON → 019 输入契约，引文逐字核验 |
| `sources/snapshot.py` | G1 raw 快照落库与校验、门禁判定 |

框架的设计要点：

- **零第三方依赖**：只用 Python 标准库；模块自测中通过 AST 扫描明确禁止 `openai/anthropic/requests/urllib/socket/httpx/aiohttp` 等真实 import。
- **规格驱动**：100 个步骤的唯一真源是 `steps_data.py`；`python scripts/build_steps.py` 从模板（`scripts/legacy/build_steps.py` 的 `SKILL_TEMPLATE` + `render_skill()`）重新生成 100 份 `SKILL.md`，并且**只补缺、不重置账本已有状态**。
- **真实/自检共用 outputs 但模式分离**：`_result.json` 的 `mode` 字段（`real` / `selftest`）是判定依据；`next_step` 与 `state` 对 selftest 产物一律不认作"已完成的科研步骤"。

---

## 七、智能层：L1–L4 + G1 快照门

| 层 | 模块 | 做什么 | 明确不做什么 |
|---|---|---|---|
| L1 决策 | `scripts/next_step.py` | 读账本/验收/产物/上游依赖 → 下一步 + 理由 + 缺料清单 + 回退候选 | 不替用户决定科研方向，不联网 |
| L2 取材 | `research_agent/materialize.py` | 把带锚点的本地文本/JSON 物化成 019 契约；每条必带 `source_url` + 位置锚点；引文逐字可核 | 不代读文献，不生成抽取内容，不联网 |
| L3 判断 | `research_agent/claims.py` | claim 强度 A–E、证据链、确定性 rubric、只降不升留痕、人工抽样、append-only 哈希链 | 不调用模型评审，不替你定结论强度 |
| L4 记忆 | `research_agent/state.py` | state 快照、append-only run log、resume/diff、035/062 失败库→负向约束 | 不凭记忆编状态，不擅自 git 提交 |
| G1 门 | `research_agent/sources/snapshot.py` | AI 侧取得的检索命中落 raw 快照（url + 时间 + sha256 + 原文片段 + 检索式）、验伪、门禁；无快照不得进 `inputs/` | 不检索、不联网、不调模型、不抽取字段、不下结论 |

**关键边界声明**：文献检索由使用本 SKILL 的 AI 用自己的工具完成；本 SKILL 代码层不内嵌检索客户端、不联网、不调模型、不抽取字段，只负责"把你已经拿到的命中落成可复算的证据，并校验它没有被篡改"。AI 侧三进是：检索、取材判断、模型抽取；其中模型抽取层（`llm/`、`evidence.py`）在本轮明确**未实现**。

---

## 八、任意 AI 的超级 SKILL 接口

```bash
python -m research_agent api capabilities               # 自我发现 12 个 action 及参数
python -m research_agent api describe '{"step":19}'     # 查某一步的契约
python -m research_agent api status                     # 全局状态：账本分布、验收统计、推荐步
python -m research_agent api next '{"goal":"review"}'   # 现在该做第几步
python -m research_agent api run '{"step":19,"mode":"real"}'
python -m research_agent api auto '{"goal":"review","mode":"selftest","max_steps":5}'
```

统一 JSON 信封：

```json
{"api_version": "...", "action": "next", "ok": true, "error": "", "data": {...}}
```

退出码：0 = `ok:true`，2 = `ok:false`；stdout 只有这一个 JSON（日志走 stderr），任何语言、任何 AI 都能解析。
Python 侧同样可以直接 `from research_agent.api import call; call("next", goal="review")`。
`MANIFEST.json` 与 `api.ACTION_SPECS` 严格同源（`scripts/build_manifest.py` 生成），`verify_api.py` 校验"无漂移"。
`AGENT_PROTOCOL.md` 是给任意 AI 的完整协议文档：工作流、停止码、两种模式、人工闸门、G1 快照门、交付话术、禁止事项与最小可用示例。

---

## 九、两种执行模式与单步契约

```bash
python -m research_agent spec 001            # 1) 看规格：职责/输入/输出/产物路径/验收
python -m research_agent run 001 --selftest  # 2) 自检：合成材料跑通链路（非科研证据）
python -m research_agent run 001             # 3) 真实：读 inputs/001_*.json；缺失则 blocked=True
python tests/check_step.py 1                 # 4) 机器验收：10 项硬判定
```

- **selftest 模式**：用 `selftest_inputs/` 的合成材料验证工程链路；产物带 `SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE` 标记，`_result.json` 的 `mode` 为 `selftest`；任何下游步骤、任何决策器、任何交付话术都不得把它当作科研证据。
- **real 模式**：只读 `inputs/NNN_*.json`；缺失时 `blocked=True` 并停下，**程序不代填、不回退到 selftest 产物冒充**。
- **产物落盘才算做完**：每步产物路径写入 `outputs/`，`_manifest.json` 记录文件与哈希，`run_events.jsonl` 记录运行事件。

---

## 十、质量保障与测试体系

`tests/check_step.py` 对单步做 **10 项硬判定**（任一失败即 `ok=false`）：

1. 实现文件存在且位于该步骤自己的文件夹；
2. 行数 ≥ 1000（真实代码，不灌水）；
3. `py_compile` 编译通过；
4. `registry.load_step_class` 导入通过；
5. 内嵌 `self_test()` 用例数 ≥ 40 且全部通过；
6. 整步 `execute()` 通过，验收断言 ≥ 10 条且无失败；
7. `static_audit` 该步无 issues；
8. `verification.hardcode_audit` 该步无 issues（反硬编码）；
9. `import_audit` 该步无错误；
10. 正文确有 `require_input` / `optional_input` / `upstream` 数据血缘调用。

**测试家族**（全部在 `tests/`）：

| 脚本 | 作用 |
|---|---|
| `check_step.py` | 单步 10 项硬判定，写 `verification/agent_NNN.json` |
| `inventory.py` | 100 步全量盘点，写 `verification/inventory.json` |
| `verify_001.py` | 001 端到端验证 |
| `verify_api.py` | 接口层 23 项回归（模块、自测、CLI 纯 JSON、MANIFEST 同源、协议文档、auto 闭环） |
| `verify_skill_layer.py` | 接入层回归（frontmatter、执行节、死链、账本、安装副本一致性），PASS 100/100 |
| `verify_smart_skill.py` | 智能层回归（L1–L4 + G1 门 + 019 物化端到端），74/74 |
| `_acceptance_audit.py` | 验收断言"非恒真"审计（换输入是否真的会失败） |
| `_audit_all.py` | 独立全项目审计 |
| `_mutation_probe.py` | 变异探测：篡改输入，看步骤是否检出 |
| `_tamper_probe.py` | 篡改产物探测：篡改产物内容后看断言是否仍全过（防"恒真断言"） |
| `_pdf_verify_all.py` | PDF 字节结构校验 |
| `_verify_chirality_001_input.py` | 001 真实输入 schema 只读校验 |
| `_isolation.py` | 测试隔离：`isolated_step_outputs(n)` / `protect_real_outputs()` |
| `run_regression.ps1` | 一键全量回归 + 每个测试后核对 40 个 real 步的产物 SHA256 是否不变 |

**测试隔离**（贯穿整个测试体系的一个硬约束）：因为 `RunContext(mode="selftest")` 与 real 模式写同一个 `NNN_slug/outputs/`，任何直接执行步骤的测试都会覆盖 real 产物。因此所有测试脚本在执行前都套上 `_isolation`：先快照 `outputs/` 与 `IMPLEMENTATION.md`，执行后逐字节还原。两个已经踩过的坑也写进了文档：039 的 `dryrun_*` 产物是只读文件，删除前必须去掉只读位；`verify_api.py` 中 `orchestrator.self_test()` 会真实执行 001/003/004，必须把整个 `main()` 包在 `protect_real_outputs()` 里。

---

## 十·补、质量证据长什么样（示例数字）

回归体系给出的不是"我觉得可以"，而是具体到数字的检查结果：

- `check_step.py 1 19 100`：001 共 1,986 行、79 条内嵌自测、22 条验收断言全部通过；019 共 3,135 行、135 条自测、23 条断言；100 共 5,063 行、144 条自测、28 条断言；三者均 `ok=true`。
- `verify_skill_layer.py`：`PASS 100/100`，且 100 份 SKILL.md 与安装副本一致（frontmatter、执行节、死链、账本均已校验）。
- `verify_smart_skill.py`：74/74 项通过，覆盖 L1–L4、G1 快照门验伪与门禁、019 物化端到端。
- `verify_api.py`：23/23 项通过（模块自测、CLI 纯 JSON、MANIFEST 与代码同源、协议文档、auto 闭环）。
- `next_step.py --self-test`：21/21 项通过。
- `_acceptance_audit.py`：100 步全部通过"验收断言非恒真"审计（若换输入/篡改产物断言不会总是通过）。
- `_audit_all.py`：100 步合计约 300,350 行，另有 6 条既有 `constant_true_check` 被标记待人工复核（001、005、006、011、012、067）。
- 状态一致性：`verification/state.json` 显示 40 个 real 步、60 个 selftest 步；`verification/next_step.json` 保留决策快照。

这些数字本身也是"可复算"的：`state.json` 里的 `artifact_sha256` 由真实文件的哈希算出，`_isolation` 的回归脚本会在每个测试后重新核对 40 个 real 步的产物是否逐字节一致。

---

## 十·补二、与"直接把任务丢给大模型"的区别

| 维度 | 直接对大模型说"帮我做科研" | 本项目 |
|---|---|---|
| 步骤是否完整 | 不可知，模型自己决定要做什么 | 100 个编号步骤，缺哪步账本上一目了然 |
| 产物是否落盘 | 通常只有聊天文本 | 每步产物写入该步 `outputs/`，带 manifest 与哈希 |
| 是否可复核 | 无法定位到输入与断言 | 每一步的输入契约、输出契约、断言行都在代码里 |
| 是否区分真实与合成 | 常常混在一起 | `mode` 字段强制区分，合成产物不得当证据 |
| 失败与阴性结果 | 倾向于只留好看的结果 | 035/062 只增不减，negative constraints 来自真实失败 |
| 人工审批 | 模型自己说通过就通过 | 46 步人工闸门只记录不代签 |
| 能不能换 AI 来跑 | 要重写全部提示词 | 只要会调用 `python -m research_agent api <action>` 的 AI 都能接 |
| 能不能自动化回归 | 没有回归概念 | tests/ 12 个脚本 + 隔离 + 一键回归 + 数字门槛 |

---

## 十一、设计原则

1. **每步验收可机器检查**（计数、阈值、文件存在性），不靠"感觉做完了"。
2. **验证类步骤与生成步骤物理分离**（064/070/071/072/078/079/080/084/085/086）。
3. **阴性结果、失败案例只增不减**（035/062）。
4. **输出物全部落盘，进度账本可 diff**。
5. **真实/自检两模式在 `_result.json` 的 `mode` 字段分离**，自检产物不得当科研证据。
6. **验收通过只证明工程链路与产物契约成立，不构成对科研结论正确性的背书**。
7. **人工闸门只记录不代签**。
8. **每次交付必须三句式收尾**：①做到了什么（具体到文件/步号/数字）；②没做到什么 + blocked 原因（含合成产物须标明非科研证据）；③下一步该给什么材料。程序侧 `next_step.py` 的 `decision` JSON 里也有同构的 `delivery_contract` 字段。

---

## 十二、快速开始

```powershell
# 环境：Windows + PowerShell 7（在 Python 3.12 上验证通过），纯标准库，无第三方依赖
cd E:\research_project

# 1) 看全局
python -m research_agent list
python -m research_agent api capabilities

# 2) 看单步规格
python -m research_agent spec 019

# 3) 自检（合成材料，非科研证据）
python -m research_agent run 019 --selftest
python tests/check_step.py 19

# 4) 真实执行（需要 inputs/019_input.json）
python -m research_agent run 19
python tests/check_step.py 19

# 5) 跑回归
pwsh -NoProfile -File tests\run_regression.ps1
python tests\verify_skill_layer.py
python tests\verify_smart_skill.py
python tests\verify_api.py
python scripts\next_step.py --self-test

# 6) 装到技能根目录（让 Agent 先命中 research-workflow-100 路由层）
Copy-Item -LiteralPath "E:\research_project\SKILL.md" `
  -Destination "C:\Users\小冰\DoubaoWork\skills\research-workflow-100\SKILL.md" -Force
```

改造流程：**只改 `steps_data.py` 或模板 `scripts/legacy/build_steps.py` 里的 `SKILL_TEMPLATE` / `render_skill()`，然后重跑 `python scripts/build_steps.py`**；不要手改生成的 100 份 `SKILL.md`（会被模板覆盖）。

---

## 十二·补、一个完整使用示例（对话视角）

假设一位用户说："帮我做一篇关于某主题的系统性综述，目标是投稿。"

1. **AI 先读根 `SKILL.md`（L0 路由）**：命中"系统性文献综述"→ 读取 `references/phase-2.md`（L1），确定起点是 013。
2. **AI 跑 `next`**：`python -m research_agent api next '{"goal":"review"}'`，返回推荐步、理由与缺料清单，并写 `verification/next_step.json`。
3. **AI 跑 `describe 013`**：得到 013 的契约——输入、输出、产物路径、验收项、是否人工闸门。
4. **AI 执行 013**：如果用户还没给检索式材料，`real` 模式会 `blocked=True` 并说明缺 `inputs/013_*.json`；AI 把缺料清单转述给用户。
5. **用户补材料后**，AI 再次 `run 13` → 产物落盘到 `013_search_strategy/outputs/` → `_result.json` 记录 `mode=real`。
6. **AI 跑 `verify`**（即 `tests/check_step.py 13`）→ 10 项硬判定 → `verification/agent_013.json`；`ok=true` 才算过。
7. **AI 继续 `auto`**：`python -m research_agent api auto '{"goal":"review","mode":"real","max_steps":5}'`，编排器一步步往下走，遇到人工闸门（如 016）或缺口停下，返回 `stop_code`。
8. **收尾**：按「交付话术契约」三句式回复用户——做到了哪些步、缺什么材料、下一步该给什么。

整个过程里，AI 不需要理解 100 个步骤的全部细节，也不需要一次性把所有 `SKILL.md` 灌进上下文：路由层告诉它"现在在哪、下一步去哪"，单步 `SKILL.md` 告诉它"这一步的输入输出验收是什么"，程序负责"跑、查、记、判"。

---

## 十二·补二、如何新增或修改一个步骤

1. 在 `steps_data.py` 里增加/修改该步的规格条目（slug、编号、职责、输入、输出、验收项、工具映射）。
2. 在 `scripts/legacy/build_steps.py` 的 `SKILL_TEMPLATE` 中调整模板（若需要）。
3. 运行 `python scripts/build_steps.py`：会重新生成 100 份 `SKILL.md`（只补缺、不重置 `research_tasks.md` 账本里已有状态），并保留完成度。
4. 写好该步的 `sNNN_slug.py`：
   - 类需提供 `execute()`，返回含 `checks` 列表的结果对象；
   - 内嵌 `self_test()`，至少 40 条用例（`check_step` 的硬门槛）；
   - 正文必须真实调用 `require_input` / `optional_input` / `upstream` 之一（数据血缘硬门槛）；
   - 产物写入 `ctx.outputs`，并通过 `_manifest.json` 记录；
   - 需要真人确认的步骤设 `requires_human=True`（这会成为 `MANIFEST.json` 里 46 步人工闸门的依据）。
5. 跑 `python tests/check_step.py NNN` 直到 `ok=true`；再跑 `python tests/verify_skill_layer.py`、`verify_smart_skill.py`、`verify_api.py` 确认无回归。
6. 如果改了 API 的 action 或参数，记得跑 `python scripts/build_manifest.py` 重新生成 `MANIFEST.json`，并用 `verify_api.py` 确认"清单与代码无漂移"。

---

## 十二·补三、多智能体如何在这个项目里分工（建议）

项目文档里给过一套推荐分工，边界原则是"先定谁也不许碰谁"：

| 角色 | 只读 | 只写 | 禁止 |
|---|---|---|---|
| 阶段执行体（可 8 个，每阶段 1 个） | 自己的 `NNN_slug/`、`inputs/NNN_*`、上游阶段摘要、`references/phase-K.md` | 自己的 `NNN_slug/outputs/`、`inputs/` 新文件、`research_tasks.md` 对应行 | 改 `steps_data.py`、改 `tests/`、改别人阶段的 outputs、绕过 G1 门直接联网取材 |
| 测试/验收体（1 个，归口 `tests/`） | `tests/`、`verification/` | `verification/*.json` 回归报告 | 改任何步骤实现或 output；改断言让测试变绿 |
| 框架维护体（1 个，归口 `research_agent/` + `scripts/`） | 全项目 | 按需修框架与模板，改后必须重跑生成器与回归 | 动 `verification/` 证据、动 `tests/` |
| 清理/归档体（1 个） | `tests/_byproducts/`、`.backup_20261117/`、`shuimo3d/` | 只做移动或删除，且先列清单 | 碰核心代码、证据与运行态 |

派活顺序：先测试体做全量回归并落报告，再清理体处理待决项，再审计体复核历史审计项，再到阶段体拿一句话课题从 001 走到 002，之后 8 个阶段执行体并行（但必须等各自上游出口产物存在才放行）。所有阶段执行体在 selftest 模式下产生的产物都必须如实标注"SYNTHETIC，非科研证据"。

---

## 十二·补四、常见问题（FAQ）

**Q：为什么不直接用一个大 prompt 让 AI 从头做到尾？**
A：因为大 prompt 无法保证"每一步都真的做了、产物真的落盘、结论真的可复核"。100 步 + 机器验收 + 账本的意义，是让"漏做一步"变成能被发现的事件，而不是隐形的。大 prompt 适合创作，不适合需要被审计的科研流程。

**Q：为什么要 100 步这么多？会不会太碎？**
A：拆得细才能验收。每一步只做一件可检查的事，输入输出都是明确的文件契约，任何一步失败都能精确定位到文件、字段或断言行，而不是"整篇稿子重来"。实际使用时并不需要一次走完 100 步，按起点路由从当前需要的阶段进入即可。

**Q：`check_step` 全过，是不是说明科研结论是对的？**
A：不是。`check_step` 只证明"工程链路成立、产物契约成立、断言确实在检查东西"。它不验证科研结论的真实性——那是人类评审与外部证据（原文、数据、实验）的责任。这一点在 `SKILL.md` 的"已知边界"里写死了。

**Q：selftest 和 real 到底差在哪？**
A：差在输入来源与证据地位。selftest 用 `selftest_inputs/` 的合成材料，产物带 `SYNTHETIC` 标记，只能用于验证工程链路；real 用 `inputs/` 的真实材料，缺材料就 `blocked=True` 停下。`next_step` 与 `state` 一律不把 selftest 产物当成"该步已完成"。

**Q：这个项目会联网吗？会调模型吗？**
A：不会。代码层不联网、不调模型，自测里有 AST 扫描禁止 `openai/anthropic/requests/urllib/socket/httpx/aiohttp` 等 import。检索是使用本 SKILL 的 AI 用自己的工具去做的，本 SKILL 只负责把 AI 拿到的命中落成可复算的 G1 快照并验伪。

**Q：`inputs/` 是空的吗？为什么很多步 blocked？**
A：不是空的，目前有 47 个真实输入契约文件，40 个 real 步已经跑通（001–003、009–013、015–046），其余 60 步处于 selftest 状态。对没有真实输入的步骤，real 模式 blocked 是设计行为，不是 bug——它阻止程序用合成数据冒充真实材料。

**Q：测试脚本会不会把真实产物覆盖掉？**
A：不会。所有会执行步骤的测试都套了 `tests/_isolation.py`：执行前快照 `outputs/` 与 `IMPLEMENTATION.md`，执行后逐字节还原。`tests/run_regression.ps1` 每跑完一个测试就核对 40 个 real 步的产物 SHA256 是否变化。这一机制是在 2026-12-27 排查事故后补上的，并在 `tests/README.md` 与 `docs/PROJECT_INVENTORY_20261227.md` 留有记录。

**Q：如何把它挂到我自己的 AI 工具上？**
A：把 `SKILL.md` 复制到你的技能根目录（安装副本路径见「快速开始」），然后在任意 AI 的提示里写"使用 research-workflow-100 技能，从第 X 步开始"，或者直接把 `AGENT_PROTOCOL.md` 交给 AI，让它按协议调用 `python -m research_agent api <action>`。API 的 stdout 是纯 JSON 信封，任何能跑命令的 AI 环境都能接。

**Q：`research-plugin` / `researchkit` 能用吗？**
A：当前不可用。本机不存在 `research-plugin` 目录，100 份 `SKILL.md` 里相关条目已统一标注「未安装 / 未随本机安装」，只作方法参考。若要启用，需要把插件落地到指定路径，再改模板里的 `tool_kind_label()` 与工具行 ref，重跑 `build_steps.py`。

**Q：这个项目有没有开源协议？**
A：仓库当前没有附带 LICENSE 文件；未声明开源协议前，默认按保留所有权利对待，引用或再分发前请与作者确认。

---

## 十三、已知边界（项目自己写明的"不做"）

- 本 SKILL **不联网、不检索、不调用模型 API**；检索与模型抽取是 AI 侧的事。模型抽取层（`llm/`、`evidence.py`）本轮未实现。
- `research-plugin` / `researchkit` 条目在 SKILL.md 中标注为「未随本机安装」，只作方法索引，不可按路径直接调用。
- 合成自检产物带 `SYNTHETIC` 标记，**不可作为科研证据引用**。
- `verification/snapshot_demo_002.json` 是 G1 快照门的演示，带 `NOT RESEARCH EVIDENCE - NOT ENTERED INTO inputs/` 标记。
- 环境无网络：不做真实 DOI/Crossref 在线核验，不代投稿；相关字段仅本地规则核查或 `pending`。
- 验收通过只说明工程链路和产物契约成立，不代表科研结论正确。
- `shuimo3d/`、全项目 `__pycache__`、`.backup_20261117/` 等非业务文件是否清理仍待定（详见 `docs/PROJECT_INVENTORY_20261227.md`）。

---

## 十三·补、项目演进时间线（按文件创建时间）

从创建时间能清楚看到这个项目的生长方式：

- **11-15 12:59**：一次性批量生成 100 个步骤目录（1,882 个文件，约 68 MB），这是流程骨架的起点。
- **11-15 13:54–14:24**：搭起 `research_agent/`、`selftest_inputs/`、`scripts/`、`verification/` —— 运行框架与测试输入。
- **11-16**：`inputs/`（47 个）落盘，并出现 `.workbuddy/` 工作目录。
- **11-17**：`.backup_20261117/`（121 个文件）、`references/phase-1..8.md` 阶段参考、`docs/`。
- **11-17~18**：开始真实材料化与验收（chirality、cpt4、glue 等课题专项脚本产生材料与快照）。
- **12-23**：全项目 `__pycache__` 刷新（说明有新一次导入/运行）。
- **12-25~26**：根目录出现 `.box-agent` 与无关的 `shuimo3d/index.html`。
- **12-27**：全项目盘点；测试脚本 12 个迁入 `tests/`、副产品 199 个文件迁入 `tests/_byproducts/`；新增 `_isolation.py` 与 `run_regression.ps1`；修复测试覆盖 real 产物的副作用并恢复 40 个 real 步。

这条时间线的启示是：核心的 100 步与框架在 11-15 就已成型，之后的所有增量基本都在"验证、材料、隔离"三个方向——这也正是一个可信科研工作流该有的演进方向：**功能先立骨架，之后不断把边界收紧**。

---

## 十四、路线图（未完成 / 下一步）

1. **模型抽取层**：`llm/` + `evidence.py`（AI 三进之三）——在用户明确授权后，把"检索到的全文 → 带锚点 claim"这一步正式落地并纳入 `claims.py` 的 A–E 链。
2. **联网核验**：打开 `config.json` 的 `verify_doi_online` 后接入 Crossref 核验；当前默认关闭。
3. **真实课题走通 001→100**：`inputs/` 已有 47 个契约文件，40 个 real 步已跑通；剩余 60 步需要用户给材料后逐步解锁。
4. **清理待决项**：`shuimo3d/index.html`、全项目 `__pycache__`、`scripts/_diag_state.py` 与 `scripts/_make_report.py`、`tests/_byproducts/` 的处置。
5. **6 条既有 `constant_true_check` 审计项**（001、005、006、011、012、067）待独立审计复核。

---

## 十四·补、术语表

| 术语 | 含义 |
|---|---|
| SKILL.md | 技能描述文件。根 `SKILL.md` 是路由层（research-workflow-100），各步的 `NNN_slug/SKILL.md` 是单步技能，带 frontmatter（name/description）与「执行」节 |
| `steps_data.py` | 100 步规格唯一真源；改它之后必须重跑 `build_steps.py` |
| 产物 / artifact | 步骤执行后写入 `NNN_slug/outputs/` 的文件，包含业务产物与 `_manifest.json`、`_result.json` |
| `_result.json` | 每次运行的元数据：`mode`（real/selftest）、`ok`、`passed`、checks 列表、时间戳 |
| `mode=real` / `mode=selftest` | 真实材料模式 / 合成材料自检模式；后者产物带 SYNTHETIC 标记，不得当科研证据 |
| blocked | real 模式缺输入时的状态，程序如实停下不代填 |
| `stop_code` | `auto` 编排停止时的原因码，如 `HUMAN_GATE_PENDING`、`MISSING_INPUT` |
| 人工闸门 | `requires_human=True` 的步骤（共 46 步），必须由真人确认，程序只记录不代签 |
| G1 快照门 | AI 侧检索命中必须先落 raw 快照（url+时间+sha256+原文片段+检索式），无快照不得进 `inputs/` |
| 数据血缘 | 每步正文必须调用 `require_input` / `optional_input` / `upstream`，证明产物有上游来源 |
| 硬编码审计 | `verification.hardcode_audit`，检查步骤实现里是否存在写死答案等违规字面量 |
| 恒真断言 | 永远为真、无法失败的验收断言；`_acceptance_audit` 与 `_tamper_probe` 负责揪出它们 |
| negative constraints | 从 035/062 失败库导出的负向约束，防止再犯同样的错误 |
| 交付话术契约 | 每次交付收尾的三句式：做到了什么 / 没做到什么 + blocked 原因 / 下一步给什么材料 |

---

## 十五、结语

科研流程里真正难被 AI 替代的，不是写，而是"守规矩"：该有的步骤一步不少、该交的材料一份不糊、该等的人批准一秒不抢、该记的失败一条不删。
这个项目把这份"规矩"写成了 100 个可执行、可验收、可追溯的步骤，和一个零模型、零联网、纯确定性的执行与校验框架——
AI 可以在这个框架里自由地思考、检索、写作，但每一步的结果都要落在磁盘上、过得了机器验收、经得起复核。

> 仓库内可进一步阅读：根 `SKILL.md`（路由层）、`AGENT_PROTOCOL.md`（给任意 AI 的协议）、`MANIFEST.json`（机器清单）、`references/phase-1..8.md`（阶段参考）、`docs/PROJECT_INVENTORY_20261227.md`（全项目文件盘点与测试隔离说明）、`tests/README.md`（测试层说明）。