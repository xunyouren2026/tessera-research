# 038 设计审批记录（design_approval）

- 生成时间(UTC): 2026-12-27T04:37:41+00:00
- 执行模式: RESEARCHER_INPUT
- 数据来源声明: 诚信声明：本课题没有真实导师、没有真人审批。导师本人书面确认尚未取得，不得视为已通过设计审批，不得进入阶段四。本输入为如实记录：全部必审项 confirmed=false、确认人/确认日期/书面意见三元组留空，reviewer 使用占位标识（未指定真人，工号/邮箱/单位留空）而非真人导师——这些都是如实记载，不是程序失败，绝不为强行 OPEN 而伪造导师姓名、工号、邮箱、单位、签字日期或书面意见。门禁应由程序据四要素强校验复算为 BLOCKED，阶段四动作由 assert_phase4_action 程序化拦截，未确认项列入待办。上游血缘真实存在：037 方法章节稿（8 节 3.1-3.8，data_origin=RESEARCHER_INPUT，4 篇经 Crossref 独立核验的真实 DOI 文献）、036 设计 v2（FP-0001 resolved / DES-0002 design_change 24→64 / DES-0003 accepted_risk κ 待真人复标）、030 功效分析（d=0.5 下 n=64/组）、032 κ=0.6226 演练值（非真人）、033 标注手册 v2、034 dry-run pilot、035 唯一真实失败 FP-0001。诚信披露：007 实为 RAG 主题与本课题无关；027 指标交叉核验为 LOCAL_REGISTRY_FALLBACK；所有确认/审批均为研究者自审（research_agent 代执行，非导师本人），不构成真实导师或伦理审批；本设计稿为规划性方法设计，不是已完成实验的报告。
- 是否人工步骤: 是（requires_human=True，导师书面确认由人完成）

> 口径声明：本程序只解析录入材料、校验书面确认四要素、计算门禁状态，不代替导师批准，不生成研究结论，不把本地格式校验说成已查证。

## 1. 规格与验收标准

- 职责: 导师确认设计能回答研究问题
- 产物: outputs/038_approval.md
- 验收: 导师书面确认；未确认项列待办；通过 038 才进入阶段四
- 阶段: 阶段三：研究设计与预实验（026-038）

## 2. 审批轮次与版本指纹

| 字段 | 值 |
|---|---|
| 审批轮次 | 1 |
| 本轮版本指纹 | ad7c5639b3f6cc84b48bad3cf1901a6a9884a5f8e11614f54bf87f0bdcb7c6d5 |
| 上一轮指纹 | FIRST_ROUND_038_NO_PRIOR_FINGERPRINT |
| 指纹是否变化 | 是 |
| 参考日期 | 2026-11-15 |

## 3. 审批人身份

| 字段 | 值 |
|---|---|
| 姓名 | 导师书面确认待取得（未指定真人） |
| 角色 | advisor |
| 工号 |  |
| 邮箱 |  |
| 单位 |  |
| 身份校验问题 | 工号 '' 格式不合规；邮箱 '' 格式不合规；审批人单位为空 |

## 4. 阶段三到阶段四门禁状态机

门禁状态: **BLOCKED**

- 必审项总数: 8
- 通过书面确认四要素的必审项: 0
- 未确认必审项编号: DR-038-01, DR-038-02, DR-038-03, DR-038-04, DR-038-05, DR-038-06, DR-038-07, DR-038-08
- 放行覆盖率: 0.0000

判定规则: 仅当全部必审项均通过书面确认四要素（确认布尔+确认人+有效日期+意见文本）才放行 gate=OPEN；否则 gate=BLOCKED。

被程序化断言拦截的阶段四动作:
- 进入阶段四：原始数据收集
- 进入阶段四：系统实现
- 进入阶段四：数据字典登记

**未通过 038，不得进入阶段四**；任何阶段四动作在调用 `assert_phase4_action` 时均抛 GateBlockedError。

## 5. 审批项清单

| 编号 | 类别 | 内容 | 证据引用数 | 必审 | 确认布尔 | 四要素确认 |
|---|---|---|---|---|---|---|
| DR-038-01 | 研究问题与假设 | 研究问题（手性配对类型、相对取向角与儿茶酚交联密度对搭… | 3 | 是 | 否 | 否 |
| DR-038-02 | 样本与功效 | 每条件 64 例（主对比 128 例）规划样本的确定依… | 3 | 是 | 否 | 否 |
| DR-038-03 | 变量操作化 | 9 个变量的角色与测量口径：自变量三水平手性配对（ho… | 2 | 是 | 否 | 否 |
| DR-038-04 | 主指标 M01 | 主指标 M01=tau_homo/tau_rac（手性… | 2 | 是 | 否 | 否 |
| DR-038-05 | 数据分析方法 | 主分析双样本 t 检验（alpha=0.05 双侧、t… | 2 | 是 | 否 | 否 |
| DR-038-06 | 伦理与数据合规 | DS01 自建实验测量数据集，不含人类受试与敏感数据；… | 2 | 是 | 否 | 否 |
| DR-038-07 | pilot 失败点闭环 | 3 个失败点处置闭环：FP-0001 输入校验规则变更… | 3 | 是 | 否 | 否 |
| DR-038-08 | 复现环境 | 复现环境为 Python 3.13.12、stdlib… | 2 | 是 | 否 | 否 |
| DR-038-09 | 披露完整性（选填） | 诚信披露完整性：007 产物实为 RAG 主题与本课题… | 2 | 否 | 否 | 否 |

## 6. 书面确认四要素强校验

四要素 = 确认布尔 + 确认人 + 有效日期 + 意见文本；缺一即判未确认。

| 编号 | 四要素确认 | 缺失要素 | 日期有效 | 意见字数 |
|---|---|---|---|---|
| DR-038-01 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-02 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-03 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-04 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-05 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-06 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-07 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-08 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |
| DR-038-09 | 否 | 确认布尔；确认人；有效日期；意见文本 | 否 | 0 |

## 7. 未确认项整改行动项（待办清单）

每个未确认项自动生成一条整改行动项：编号 / 责任 / 优先级 / 来源审批项。

| 编号 | 责任 | 优先级 | 来源审批项 | 状态 | 成因 |
|---|---|---|---|---|---|
| TASK-038-001 | 导师书面确认待取得（未指定真人） | P3 | DR-038-01 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-002 | 导师书面确认待取得（未指定真人） | P1 | DR-038-02 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-003 | 导师书面确认待取得（未指定真人） | P3 | DR-038-03 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-004 | 导师书面确认待取得（未指定真人） | P3 | DR-038-04 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-005 | 导师书面确认待取得（未指定真人） | P1 | DR-038-05 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-006 | 导师书面确认待取得（未指定真人） | P0 | DR-038-06 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-007 | 导师书面确认待取得（未指定真人） | P1 | DR-038-07 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-008 | 导师书面确认待取得（未指定真人） | P2 | DR-038-08 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |
| TASK-038-009 | 导师书面确认待取得（未指定真人） | P3 | DR-038-09 | OPEN | 书面确认缺要素: 确认布尔、确认人、有效日期、意见文本 |

## 8. 逐条意见与严重度分类

| 意见编号 | 来源审批项 | 严重度 | 提出人 | 日期 | 内容 |
|---|---|---|---|---|---|
| OP-038-01 | DR-038-01 | blocking | 研究者自审（research_agent 代执行，非导师本人） | 2026-11-18 | 导师本人书面确认尚未取得，不得视为已通过设计审批，不得进入阶段四；本条… |
| OP-038-04 | DR-038-06 | blocking | 研究者自审（research_agent 代执行，非导师本人） | 2026-11-18 | 伦理与法务确认须真人研究者完成；internal-approved 仅… |
| OP-038-02 | DR-038-02 | major | 待导师复核 | 2026-11-18 | 样本量由每条件 24 上调为 64（主对比 128）系基于 030 功… |
| OP-038-03 | DR-038-07 | major | 待导师复核 | 2026-11-18 | DES-0003 断口标注一致性 kappa=0.6226 来自演练矩… |
| OP-038-05 | DR-038-05 | major | 研究者自审（research_agent 代执行，非导师本人） | 2026-11-18 | 全部必审项四要素留空、confirmed=false 为如实记录而非程… |
| OP-038-06 | DR-038-09 | info | 研究者自审（research_agent 代执行，非导师本人） | 2026-11-18 | 须如实保留披露：007 为 RAG 主题与本课题无关、027 为 LO… |


严重度分布: info=1，minor=0，major=3，blocking=2
加权风险指数: 0.645833
风险校准分位(近似): 0.614729

## 9. 行动项闭环状态机

状态: OPEN -> IN_PROGRESS -> RESOLVED / CLOSED。
终态（RESOLVED、CLOSED）拒绝任何后续状态转换；非法转换亦被拒绝，由 `task_transition` 抛 TaskStateError。

| 当前状态 | 允许目标状态 |
|---|---|
| OPEN | IN_PROGRESS、CLOSED |
| IN_PROGRESS | RESOLVED、OPEN、CLOSED |
| RESOLVED | （终态，拒绝动作） |
| CLOSED | （终态，拒绝动作） |

## 10. 上游 037 记录

上游 037 产物可用，来源 UPSTREAM_STEP_037:037_method_chapter.md; 已纳入数据血缘。

## 11. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| approval_items_nonempty | 是 | 审批项 9 条，schema 字段齐备 | 038_approval.json |
| evidence_refs_present | 是 | 证据引用数 [3, 3, 2, 2, 2, 2, 3, 2, 2] | 038_items.csv |
| written_confirmation_quad_enforced | 是 | 四要素强校验结论与审批项 is_confirmed 一致 | 038_verification.json |
| unconfirmed_items_have_defects | 是 | 未确认项 9 条均登记缺失要素 | 038_verification.json |
| gate_state_recomputed_consistent | 是 | 门禁 BLOCKED，确认 0/8 | 038_gate.json |
| phase4_action_gate_intercept | 是 | BLOCKED：阶段四动作被 GateBlockedError 拦截 | 038_gate.json |
| branch_coverage_both_reachable | 是 | 反事实自检确认 OPEN 分支可达，真实门禁仍以录入材料为准 | 038_gate.json |
| action_tasks_match_unconfirmed | 是 | 整改行动项 9 条，逐一对应未确认项 | 038_tasks.jsonl |
| action_tasks_fields_complete | 是 | 每条行动项含编号/责任/优先级/来源审批项/初始状态 | 038_tasks.jsonl |
| task_terminal_state_rejects_action | 是 | 行动项终态拒绝任何后续状态转换（闭环状态机） | 038_verification.json |
| opinions_severity_classified | 是 | 意见 6 条，严重度分布可复算 | 038_opinions.csv |
| reviewer_identity_valid | 否 | 审批人身份校验问题 3 条 | 038_verification.json |
| confirmation_dates_format_checked | 是 | 确认日期逐条校验，非法日期 9 条已登记 | 038_verification.json |
| version_fingerprint_stable | 是 | 轮次 1 版本指纹可复算 | 038_approval.json |
| no_program_approval | 是 | 程序未把任何确认布尔从否提升为是（不代替导师批准） | 038_verification.json |
| structured_json_roundtrip | 是 | 审批记录与门禁判定 JSON 往返一致 | 038_approval.json |
| items_csv_row_count_matches | 是 | CSV 行数等于审批项数 9 | 038_items.csv |
| tasks_jsonl_line_count_matches | 是 | JSONL 行数等于行动项数 9 | 038_tasks.jsonl |
| module_self_test_all_passed | 是 | 内嵌自测 143/143 通过 | 038_self_test.json |
| report_contains_all_items | 是 | Markdown 报告含全部审批项编号与门禁状态 | 038_approval.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准，便于人工复核 | 038_approval.md |
| report_declares_no_program_approval | 是 | 报告明确声明程序不代替导师批准 | 038_approval.md |

## 12. 数据血缘与声明

- 数据来源: RESEARCHER_INPUT
- 上游 037: 可用
- 程序只能把账本推进到「待验证」；「已完成」保留给人工确认。
- 自检材料明确标注 SYNTHETIC，其产物不是科研结论。

## 13. 复现命令

```bash
python -m research_agent run 38 --selftest
python 038_design_approval/s038_design_approval.py --self-test
```

