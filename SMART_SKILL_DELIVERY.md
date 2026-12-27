# 智能 SKILL 层交付说明

> 用户要求：**除了调用模型，其他全部实现**；后续进一步明确：**检索主体在 AI 那边，
> 本轮只做 G1 快照门、不碰抽取**。
> 结果：L1/L2/L3/L4 + G1 快照门 + **任意 AI 接口层** + SKILL 渐进披露层全部落地，
> 纯确定性、零模型、零联网。
> 回归 `tests/verify_smart_skill.py`、`tests/verify_api.py` 均全过且幂等。

## 一、做了什么

| 层 | 文件 | 能力 | 自测 |
|---|---|---|---|
| L1 决策 | `scripts/next_step.py` | 读账本/验收/产物/上游依赖 → 下一步 + 理由 + 缺料 + 回退候选 | 15/15 |
| L2 取材 | `research_agent/materialize.py` | 带锚点本地材料 → 019 契约；每条必带来源+位置，引文逐字可核，缺锚点拒收 | 15/15 |
| L3 判断 | `research_agent/claims.py` | claim 强度 A–E、证据链、rubric 规则、只降不升留痕、人工抽样、哈希链 | 16/16 |
| L4 记忆 | `research_agent/state.py` | state.json 快照、append-only run log、diff/resume、失败库→负向约束 | 13/13 |
| G1 快照门 | `research_agent/sources/snapshot.py` | AI 侧命中落 raw 快照（url/时间/sha256/片段/检索式）、验伪、门禁，无快照不放行 | 30/30 |
| 统一 API | `research_agent/api.py` | 12 个 action、统一 JSON 信封、异常不外泄、能力自描述 | 10/10 |
| 自动编排 | `research_agent/orchestrator.py` | decide→execute→verify 闭环，遇闸门/缺输入自停，stop_code 可分支 | 9/9 |
| 接口清单/协议 | `MANIFEST.json` + `AGENT_PROTOCOL.md` | 机器可读能力清单（与代码同源）+ 任意 AI 调用说明书 | 23/23 |
| 披露层 | `references/phase-1..8.md` + 根 `SKILL.md` | 三层渐进披露、启动澄清三问、46 步人工闸门清单 | 结构校验通过 |

### L1 决策智能
- 数据全部来自磁盘事实：账本状态、`verification/agent_NNN.json`、产物存在性、代码 AST 里的 `upstream(N)` 调用、`inputs/` 真实文件。
- 规则优先级可解释：进行中 → 人工闸门待验证 → 目标锚点 → 首个可做；每条结论带 `reason_code`。
- 回退检测：下游产物存在但上游验收不过或产物更新，列入 `rollback_candidates`（当前真实数据检出 7 步）。
- 启动澄清三问（领域 / 已有材料 / 目标产出）通过 `--domain / --has-materials / --goal` 传入，只缩小范围、不写科研结论。
- 命令：`python -m research_agent next --goal review --domain "<领域>"` → `verification/next_step.json`。

### L2 取材智能（019 样板）
- Markdown 标记语法：`# DOC` / `SOURCE_URL:` / `## [abstract p.1 para1]` / `@extract` / `@locator` / `@quote`。
- 三道硬校验：有来源 URL、有页/段锚点、引文能在原文逐字找到；任一不过进 `rejected` 清单并写明原因。
- `--fill-019-fields` 对 form 缺失字段补「未报告 + 来源位置」并在 provenance 里透明登记，不伪装成真实抽取。
- `--synthetic` 如实标注合成材料。**端到端证明**：物化输出注入 019 真实执行 `passed=True / 23 checks`。
- 命令：`python -m research_agent.materialize --input materials/ --out inputs/019_input.json --fill-019-fields`。

### L3 判断智能（非模型部分）
- 强度口径与 079 完全一致：A>B>C>D>E，只降不升，每次降级留痕。
- rubric 是确定性规则：无证据→上限 E；缺来源/锚点→D；引文未核→C；单源→B。只给"规则允许的最高强度"，不做主观判断。
- 人工抽样 `confirm/downgrade/upgrade_request/reject` 只记录，`upgrade_request` 绝不自动升级。
- `claims.jsonl` 用 append-only 哈希链，篡改历史行可被检测。
- 命令：`python -m research_agent.claims --self-test | --demo`。

### L4 记忆智能
- `state.json`：100 步状态 / 产物 SHA-256 / 运行模式 / 失败原因 / 时间，全部从磁盘重建、哈希可复算。
- `run_log.jsonl`：append-only，记录时间/步骤/模式/产物哈希/失败原因。
- `diff` / `resume`：产物哈希变化、验收退化、产物消失 → 需要重跑的步骤。
- 从 035 失败点库 + 062 失败案例库抽取 **14 条 negative constraints**，每条带 `evidence_ref`；含全局原子写 `.tmp` 残留检测（真实检出 062 的一处残留）。
- 命令：`python -m research_agent.state --build | --diff OLD | --resume | --constraints`。

### G1 快照门（本轮新增，不碰抽取）
- **角色边界**：检索主体在 AI 那边（AI 使用 SKILL 时自行取得命中）；本模块不联网、
  不检索、不调模型、不抽取字段、不下结论，只做"落快照 + 验来源真实性"。
- 快照字段：`source_id`(= `snap-`+sha256 前 12 位)、`url`、`title`、`fetched_at`、
  `snippet`(≥16 字符原文片段)、`query`、`rank`、`engine`、`sha256`；
  哈希对规范化 JSON 固定序列化复算，改任一字段或哈希本身都能检出。
- 门禁：`gate_snapshots()` **默认强制 raw 快照**——不传 raw 库一律拒绝（杜绝绕过），
  只有显式 `require_raw=False` 才退化为纯内容预检。
- 真实数据证明：用本环境 WebSearch 实跑「零训练图像编解码」的 **5 条真实命中**
  （OpenReview PSC / FluxC / arXiv 分节码本 / Lacuna PSC / 生成式先验综述）落
  `verification/snapshot_demo_002.json`，验伪 5/5 通过、有库放行、无库拒绝、篡改检出；
  标 `NOT RESEARCH EVIDENCE - NOT ENTERED INTO inputs/`，未经全文核验，不是科研证据。
- 命令：`python -m research_agent.sources.snapshot --self-test | --demo`；
  复现真实样例：`python scripts/_gen_snapshot_demo002.py`。

### 任意 AI 调用接口层（本轮新增）
- **一句话**：任何 AI 只需 `python -m research_agent api <action> '{json}'` 或
  `from research_agent.api import call`，即可驱动 100 步科研自动化，无需了解内部结构。
- 统一信封 `{api_version,action,ok,error,data}`；异常一律转成 `ok=false`，不外泄；
  CLI stdout 只有纯 JSON，可直接 `json.loads`；退出码 0=成功、2=失败。
- `capabilities` 自描述 12 个 action 的参数 schema，AI 可自我发现：
  capabilities/manifest/status/describe/next/run/run_many/verify/materialize/
  snapshot_gate/auto/ledger_confirm。
- 自动编排 `auto`：decide→execute→verify 闭环，用内部推进指针跳过已执行步
  （**不回写账本、不伪造"已完成"、不代签人工闸门**）；7 种 `stop_code` 供 AI 分支处理。
  实测 selftest 连续执行 001–006 全过，停在 MAX_STEPS_REACHED。
- `MANIFEST.json` 由 `scripts/build_manifest.py` 从 `ACTION_SPECS`+`steps_data` 生成，
  回归校验"清单与代码零漂移"；`AGENT_PROTOCOL.md` 是给任意 AI 的完整说明书。
- 边界不变：AI 负责检索/判断/抽取/成文/下结论，本接口只做确定性执行+校验+记账。

## 二、SKILL 渐进披露
- 三层：根 `SKILL.md`（L0）→ `references/phase-1..8.md`（L1，步号覆盖 1–100 无遗漏）→ 100 份单步 `SKILL.md`（L2）。
- 根 SKILL.md 新增：启动澄清三问、智能层职责边界表、三层披露说明。
- **修正过时文档**：人工闸门以代码 `requires_human=True` 为唯一真源，实际是 **46 步**（旧文档只写 8 步）。
- 安装副本 `C:\Users\小冰\DoubaoWork\skills\research-workflow-100\SKILL.md` 已同步，哈希一致；references 用绝对路径指向 E 盘项目。

## 三、交付话术契约（每次收尾强制）

根 `SKILL.md` 硬规则第 8 条 + 独立章节，任何一次交付最后必须三句式：

1. **做到了什么**——具体到文件/步号/数字；
2. **没做到什么 + blocked 原因**——如实列缺口、未联网/未调用模型/人工闸门待签，
   合成自检产物标明"非科研证据"；
3. **下一步该给什么材料**——用户马上能做的动作。

程序侧同构落地：`scripts/next_step.py` 的 `build_delivery_contract()` 把三句式写入
`next_step.json` 的 `delivery_contract` 字段，文本收尾读取同一来源渲染，
避免"程序输出一套、文档说一套"。回归脚本校验该字段存在且含边界披露。

## 四、回归与未受影响证明

| 校验 | 结果 |
|---|---|
| `tests/verify_api.py` | 23/23 全过（CLI 纯 JSON / MANIFEST 同源 / 协议 / auto 闭环），`ok=true` |
| `tests/verify_smart_skill.py` | 全过（含接口层接入项），`ok=true` |
| `tests/verify_skill_layer.py` | PASS 100/100 步 SKILL.md + 路由层 + 账本；安装副本一致 |
| `check_step.py 1 19 100` | 全 ok=true（001:1986行/79自测；019:3135行/135；100:5063行/144） |
| 物化→019 端到端 | passed=True，23 条验收断言 |
| 100 步实现总状态 | 未改动任何 `sNNN_*.py`，原 100/100 全绿不受影响 |

## 五、没有做（严格遵守边界）

- **不调用任何模型**：无模型评审、无模型写综述/摘要、无模型抽取字段。五个模块静态扫描无模型/联网库 import。
- **不检索、不抽取（本轮边界）**：检索由 AI 使用 SKILL 时自行完成，代码层不内嵌检索客户端、
  不联网；`llm/` 与 `evidence.py` 均不存在，模型抽取（AI 三进之一）本轮未实现，需要时再显式落地。
- **不伪造科研结论**：合成材料全部带 SYNTHETIC 标记；G1 真实命中快照标 `NOT RESEARCH EVIDENCE`、
  未进 `inputs/`；真实模式缺输入仍 `blocked=True`；缺锚点/假引文拒收；人工闸门不代签。
- **不擅自 git 操作**：054/066 等版本标签步骤仍如实记为待人工执行；未 `git init`、未提交。

## 六、下一步（需要你提供）

- `inputs/` 目前为空 → 所有步真实模式都会 blocked。要真正跑起来，请从 001 开始提供真实材料，
  或告诉我从哪一步切入（用澄清三问回答：领域 / 已有材料 / 目标产出）。
- 若要把 L2 取材用于你的真实文献，把全文整理成带 `# DOC`/`@locator` 标记的 Markdown 放进一个目录，
  用上面 materialize 命令即可生成 019 输入；引文会逐字核验，写不到原文位置的会被拒收。
