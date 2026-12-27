---
name: research-workflow-100
description: 通用科研全流程 100 步编排技能，覆盖选题开题、系统性文献综述与 PRISMA、研究设计与预实验、数据材料与系统实现、正式实验、数据分析与统计检验、论文写作与投稿、返修答辩结题。当用户要做科研项目或课题、写开题报告、做系统文献综述、设计实验与指标、算样本量、做消融与敏感性分析、做统计检验、写论文投稿、回复审稿意见、准备答辩或查某一步的输入输出与验收契约时使用。
---

# 科研百步工作流（唯一入口）

本技能是 `E:\research_project` 的**路由层**：它不实现任何科研逻辑，只负责判断「用户现在该走第几步」，
然后引导加载**那一步**的 `SKILL.md` 并调用对应 CLI。100 个单步技能（`rp-001-*` … `rp-100-*`）
**不要一次性全部加载**。

## 任意 AI 调用入口（超级 SKILL 接口）

任何 AI（不限于本环境）只需一条命令或一次 import 即可驱动全流程，无需了解内部结构：

```bash
python -m research_agent api capabilities              # 自我发现 12 个 action 及参数
python -m research_agent api describe '{"step":19}'    # 查某步契约
python -m research_agent api next '{"goal":"review"}'  # 现在该做第几步
python -m research_agent api auto '{"goal":"review","mode":"selftest","max_steps":5}'
```

或 `from research_agent.api import call; call("next", goal="review")`。
**stdout 只有统一 JSON 信封** `{api_version,action,ok,error,data}`；退出码 0=成功、2=失败。

- 机器可读清单：`E:\research_project\MANIFEST.json`（能力/参数/阶段/闸门/边界，与代码同源，
  改 API 后跑 `python scripts/build_manifest.py`）。
- **给任意 AI 的完整协议**：`E:\research_project\AGENT_PROTOCOL.md`（工作流、停止码、
  两模式、人工闸门、G1 快照门、交付话术、端到端示例）——把这份文档交给 AI 即可自主调用。
- 自动编排 `auto`：decide→execute→verify 闭环，遇人工闸门/缺输入自停并给 `stop_code`；
  `mode=selftest` 产物非科研证据，`mode=real` 缺输入 blocked。

## 三层渐进披露（按需展开，不要一次读完）

| 层 | 内容 | 何时读 |
|---|---|---|
| L0 根路由（本文件） | 8 阶段地图、静态路由、硬规则 | 总是先读 |
| L1 阶段参考 | `E:\research_project\references\phase-1.md` … `phase-8.md`，各讲一个阶段的步骤链/材料/闸门/回退 | 确定阶段后，只读该阶段那一份 |
| L2 单步技能 | `NNN_slug/SKILL.md`（100 份），单步输入/输出/验收/命令 | 确定具体步后，只读那一步 |

补充的智能层模块（纯确定性、零模型调用，见下文「智能层」）：
`scripts/next_step.py`（L1 决策）、`research_agent/materialize.py`（L2 取材）、
`research_agent/claims.py`（L3 判断）、`research_agent/state.py`（L4 记忆）、
`research_agent/sources/snapshot.py`（G1 快照门）。

**检索与抽取的角色边界**：文献检索由 **AI 使用本 SKILL 时自行完成**（AI 侧工具，
主题在 AI 那边），SKILL 代码层**不内嵌检索客户端、不联网、不调模型、不抽取字段**；
代码层只守 G1 快照门——把 AI 已取得的命中落成可复算的 raw 快照，无快照不得进 `inputs/`。

## 启动澄清三问（开新项目时先问，别急着跑）

1. **课题领域/方向？**（如"中医药质谱鉴别""教育公平"）→ 决定 001 的真实输入与 013 检索式
2. **已有材料？**（方向构想 / 文献 / 数据 / 结果 / 都还没有）→ 决定起点步；没有材料就从 001
3. **目标产出？**（开题 / 综述 / 论文投稿 / 返修 / 答辩）→ `--goal topic|review|design|experiment|analysis|paper|revision|defense`

把答案代入 `python -m research_agent next --goal <目标> --domain "<领域>" --has-materials <true|false>`，
它会读账本/验收/产物事实给出下一步与缺料清单。这三问只用于缩小范围，不写成科研结论。

## 何时用 / 何时不用

用：用户要推进一个完整科研项目，或点名要其中某个环节（开题、综述、实验设计、统计、投稿、返修、答辩）。
不用：只要读一篇论文 → `academic-research`；只要算账/做表 → `sheet`；只要画图 → `chart-visualization`；
只要查文献数据库单次检索 → 直接联网检索，不必启动本流程。

## 真实位置

| 内容 | 路径 |
|---|---|
| 100 个步骤目录 | `E:\research_project\NNN_slug\`（每个含 `SKILL.md`、`sNNN_slug.py`、`outputs/`） |
| 步骤定义（唯一真源） | `E:\research_project\steps_data.py` |
| 生成器（改模板后重跑） | `python scripts/build_steps.py`（`E:\research_project` 下执行） |
| 运行框架 | `python -m research_agent ...`（`list/spec/run/run-all/audit/verify/ledger`） |
| 机器验收 | `python tests/check_step.py NNN`（测试/验收脚本统一放 `E:\research_project\tests\`；历史探测日志与临时脚本在 `tests/_byproducts/`，不参与运行） |
| 进度账本 | `E:\research_project\research_tasks.md` |
| 阶段参考（渐进披露） | `E:\research_project\references\phase-1.md` … `phase-8.md`（安装副本也指向此绝对路径） |
| 任意 AI 入口 | `python -m research_agent api <action> '{json}'`（纯 JSON）；协议见 `AGENT_PROTOCOL.md`；清单 `MANIFEST.json` |
| 自动编排 | `python -m research_agent api auto '{"goal":"review","mode":"selftest","max_steps":5}'` → `stop_code` |
| L1 决策 | `python -m research_agent next [--goal …] [--domain …]` → `verification/next_step.json` |
| L2 取材 | `python -m research_agent.materialize --input materials/ --out inputs/019_input.json` |
| L3 判断 | `python -m research_agent.claims --self-test\|--demo`；claims.jsonl append-only 哈希链 |
| L4 记忆 | `python -m research_agent.state --build\|--diff OLD\|--resume\|--constraints` |
| G1 快照门 | `python -m research_agent.sources.snapshot --self-test\|--demo`（落库样例脚本 `scripts/_gen_snapshot_demo002.py`） |

## 8 阶段地图（步号区间与出口产物）

| 阶段 | 步号 | 内容 | 出口产物 |
|---|---|---|---|
| 阶段一：选题与开题 | 001–012 | 方向→缺口→研究问题→假设→可行性→开题稿与答辩 | `012_defense_qa.md` |
| 阶段二：系统性文献综述 | 013–025 | 检索协议→PRISMA 计数→双筛→结构化抽取→聚类→共识/矛盾→综述稿 | `024_review_draft.md` |
| 阶段三：研究设计与预实验 | 026–038 | 操作化→指标→条件→数据源→样本量→标注协议→预实验→设计定稿 | `038_approval.md` |
| 阶段四：数据/材料准备与系统实现 | 039–055 | 采集→结构化→抽检→索引→基线/改进实现→单测→评估集→环境快照 | `055_impl_chapter.md` |
| 阶段五：正式实验/数据收集 | 056–068 | 实验协议→基线/改进全跑→差异复核→结果章节→完整性检查 | `068_results_review.md` |
| 阶段六：数据分析与解释 | 069–080 | 描述统计→假设检验→假设检查→敏感性→失败分布→讨论→局限→红队 | `080_approval.md` |
| 阶段七：写作与投稿 | 081–092 | 选刊→初稿→摘要引言→引文核验→一致性→模拟评审→改稿→投出 | `092_review_classification.md` |
| 阶段八：返修、答辩与结题 | 093–100 | 回复信→补充实验→返修→大论文整合→答辩稿→预答辩→终稿 | `100_final_thesis.pdf` |

## 路由：先定起点

| 用户说的 | 起点 | 说明 |
|---|---|---|
| 「帮我想选题 / 找方向 / 这个方向值不值得做」 | 001 | 001→002→005→006→007 |
| 「老师让写开题 / 这个方案可行吗」 | 006 / 008 | 有 RQ 直接 008，然后 009→012 |
| 「做文献综述 / 系统检索 / PRISMA」 | 013 | 无 RQ 时先补 001→006；013–025 是一条链 |
| 「设计实验 / 定指标 / 算样本量 / 标注方案」 | 026 | 026→027→028→029→030→031–033 |
| 「这个设计能不能跑 / 先做预实验」 | 034 | 034→035→036→038 |
| 「采数据 / 写代码实现 / 跑基线」 | 039 | 039–043 数据，044–047 实现，048–051 评估集 |
| 「跑正式实验 / 做对照」 | 056 | 056→057→058→059 |
| 「做消融 / 敏感性 / 失败分析」 | 060 | 060→061→062→063 |
| 「分析数据 / 显著性 / 假设检验」 | 069 | 069→070→071→072 |
| 「写论文 / 选期刊 / 投稿」 | 081 | 有结果可直接 081→082→089→090 |
| 「审稿意见怎么回 / 返修」 | 092 | 092→093→094→095→096 |
| 「写大论文 / 答辩 / 终稿」 | 097 | 097→098→099→100 |

跨阶段跳步时先 `spec` 看依赖：每步 SKILL.md 的「输入」写的是上游步号，缺上游就回去补，别硬跳。

## 单步执行契约（唯一合法调用方式）

```bash
# 1) 看规格：职责/输入/输出/产物路径/验收
python -m research_agent spec 001
# 2) 自检模式：用 selftest_inputs/ 的合成材料跑通工程链路（产物非科研证据）
python -m research_agent run 001 --selftest
# 3) 真实模式：读 inputs/001_*.json；缺失会 blocked=True，程序不代填
python -m research_agent run 001
# 4) 机器验收：10 项硬判定（行数/编译/导入/自测/断言/静态/硬编码/血缘）
python tests/check_step.py 1
```

## 硬规则

1. **一次只加载 1 个步骤的 SKILL.md**，看完执行完再进下一步；不要把 100 个一起读进来。
2. **验收以 `check_step.py` / `verify` 为准**，不以「感觉做完了」为准；`ok=true` 才算过。
3. **真实模式缺输入就阻塞，不得回退到 selftest 产物冒充结果**；`_result.json` 里的 `mode` 字段是判定依据。
4. **人工闸门只记录不代签**：以各步实现代码的 `requires_human=True` 为准（唯一真源），
   当前共 46 步：001/003/004/010/011/012、016/017/018/019/024/025、027/028/029/030/032/036/038、
   041/049/050/051、059/068、076/077/078/080、081/083/086/087/088/089/090/091/092、
   093/094/095/096/097/098/099/100。缺人工记录一律如实写 `pending`，
   `check_step` 过 ≠ 人已批准。（可用 `python -m research_agent next` 的 `requires_human` 字段核对）
5. **阴性结果与失败案例只增不减**（035 失败点日志、062 失败案例库），不得删改以美化结论。
6. **产物落盘才算做完**，路径写进该步 `outputs/`，并同步 `research_tasks.md` 状态（未开始→进行中→待验证→已完成）。
7. **不要把本流程的参考技能当已安装能力调用**：SKILL.md 里标注「未随本机安装 / 未安装」的
   `research-plugin/researchkit` 与 `extras/vendored/*` 在本机不存在，只作方法索引。
8. **每次交付必须三句式收尾**（见下「交付话术契约」）；禁止用合成产物充数或把
   `selftest` 通过说成科研结论成立。

## 交付话术契约（每次收尾强制三句式）

任何一次向用户交付结果，最后一律按这三句回答，缺一不可：

1. **做到了什么**：具体到文件/步号/数字（例：`019 结构化抽取已落盘，14 条 claim 带来源锚点`）。
2. **没做到什么 + blocked 原因**：如实列缺口与阻塞（例：`real 模式 blocked，inputs/019_input.json 未提供`；
   `未联网检索/未调用模型评审/人工闸门待签`）。合成自检产物必须在此句标明 **非科研证据**。
3. **下一步该给什么材料**：给出用户马上能做的动作（例：`请给 3 篇全文 PDF 或带 @locator 的 Markdown`）。

禁止：只报喜不报缺口；把 `check_step ok=true` 说成结论正确；用 selftest 产物冒充真实结果；
在人没给材料时声称"已完成研究"。这条是防止科研技能用空心产物翻车的最后一道闸，
程序侧 `next_step.py` 的收尾摘要与本契约同构（`做到了/没做到/下一步给什么`）。

## 智能层（除模型调用外已全部实现）

四个模块都是**纯确定性、零模型、零联网**；静态扫描禁用 `openai/anthropic/requests/urllib/socket`
的真实 import（返回码见各模块 `--self-test`）。职责边界：

| 层 | 模块 | 做什么 | 不做什么 |
|---|---|---|---|
| L1 决策 | `scripts/next_step.py` | 读账本/验收/产物/上游依赖 → 下一步+理由+缺料+回退候选 | 不替你决定科研方向、不联网 |
| L2 取材 | `research_agent/materialize.py` | 把带锚点的本地文本/JSON 物化成 019 契约；每条必带 source_url+位置锚点，引文逐字可核，缺锚点/假引文拒收 | 不代读文献、不生成抽取内容、不联网 |
| L3 判断 | `research_agent/claims.py` | claim 强度 A-E、证据链、rubric 确定性规则、只降不升留痕、人工抽样记录、append-only 哈希链 | 不调用模型评审、不替你定结论强度、不自动升级 |
| L4 记忆 | `research_agent/state.py` | state.json 快照、append-only run log、resume/diff、035/062 失败库→negative constraints | 不凭记忆编状态、不擅自 git 提交 |
| G1 快照门 | `research_agent/sources/snapshot.py` | 把 AI 侧已取得的检索命中落 raw 快照（url+时间+sha256+原文片段+检索式），验伪、门禁；无快照不得进 `inputs/` | 不检索、不联网、不调模型、不抽取字段、不下结论 |

G1 的角色边界再强调一次：**检索主体在 AI 那边**（AI 使用本 SKILL 时用其工具取得命中），
本 SKILL 只在命中到手后负责"落快照 + 验来源真实性"。模型抽取（AI 三进之一）本轮未实现，
`llm/` 与 `evidence.py` 均不存在，需要时再显式落地。

回归：`python tests/verify_smart_skill.py`（校验五模块存在、无模型/联网调用、自测、物化→019 端到端、G1 快照门验伪与门禁）。

## 已知边界（回答用户时必须如实说明）

- `inputs/` 目前为空 → 100/100 步真实模式都会 blocked，这是设计行为，不是 bug。
- 合成自检产物带 `SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE` 标记，**不可作为科研证据引用**。
- `verification/snapshot_demo_002.json` 是 AI 侧真实 WebSearch 命中的 **G1 快照门演示**，
  带 `NOT RESEARCH EVIDENCE - NOT ENTERED INTO inputs/` 标记，未经全文核验，不是科研证据。
- 检索由 AI 使用 SKILL 时自行完成；本 SKILL 不联网、不检索、不调模型抽取。模型抽取层（`llm/`、`evidence.py`）本轮未实现。
- 环境无网络：不做真实 DOI/Crossref 在线核验，不代投稿；相关字段仅本地规则核查或 `pending`。
- 验收通过只证明工程链路与产物契约成立，**不构成对科研结论正确性的背书**。

## 失败处理

| 现象 | 处理 |
|---|---|
| `blocked=True` 且报缺 inputs | 让用户补该步输入材料，或用其已有材料改造 `inputs/NNN_*.json` 契约 |
| `check_step` 不过 | 读 `verification/agent_NNN.json` 的 `failed_checks`，修实现或修契约，禁止删断言 |
| 上传/下游步骤等不到上游产物 | 回上游补跑，不要在空输入上造产物 |
| 用户要的环节不在 100 步内 | 用 `academic-research` / `scientific-agent-skills` 等真实技能兜底，并说明已超出本流程 |
