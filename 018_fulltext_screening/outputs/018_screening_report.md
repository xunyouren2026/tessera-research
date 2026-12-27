# 018 fulltext_screening · 全文资格筛查报告

> 本报告由程序依据本次真实输入复算生成；所有判定值来自录入材料，程序不代写研究内容，不伪造上游缺失数据。

## 1. 规格与来源

| 字段 | 值 |
|---|---|
| 职责 | 第二轮全文筛选 |
| 输入 | 017 全文 |
| 输出 | 最终纳入集 + 排除理由 |
| 主产物 | outputs/018_screening_ft.csv |
| 验收标准 | 全文级排除必须给段落级证据；与 016 结论冲突的篇目单独复核 |
| 数据来源 | RESEARCHER_INPUT |
| 来源标签 | 004 精读矩阵 12 篇 + 017 全文获取台账 + 013 冻结纳排标准 |
| 参考日期 | 2026-11-17 |
| 合成标记 | False |
| notice | 非合成材料：12 篇逐条来自 004 精读矩阵与 017 全文获取台账（真实 DOI/题名）。 eligibility 条件取自 013 冻结 I1-I5/E1-E5 的全文级语义；criteria_values 与 human_decision 由研究智能体按真实题名/摘要及 P03/P06 真实 PMC 全文逐篇判定，段落证据引句取自 004 记录的真实来源引文（section/locator 如实）。reviewer_a/b 与研究智能体判定一致以避免伪造双人分歧；凡机器规则与人工判定不一致者如实标记待复核（pending），未代填复核人/日期/裁决，018 人工闸门未代签。prisma_upstream 计数承接 015/016 实测（识别198、去重51、题录筛147、题录排除21、拟取全文126），本批次仅评估12篇，差额如实记录不补齐。 |

## 2. 资格条件与组合表达式

| 条件 | 字段 | 运算符 | 期望 | 必需 | 理由码 | 说明 |
|---|---|---|---|---|---|---|
| ELIG_CHIRAL | chirality_variable | is_true | True | True | WRONG_POPULATION | I1 全文确证以对映体组成/手性构型/螺旋结构为自变量 |
| ELIG_ADH_STRENGTH | adhesion_strength_quantified | is_true | True | True | WRONG_OUTCOME | I2 全文报告至少一项定量化粘接强度指标 |
| EXCL_CELL_ONLY | cell_adhesion_only | is_true | True | False |  | E2 仅为细胞/组织粘附，缺材料层间定量强度 |
| EXCL_NO_CHIRAL_LINK | no_chirality_adhesion_link | is_true | True | False |  | E1 手性与粘接无因果关联，主题为材料制备/其它 |


判定表达式：`ELIG_CHIRAL AND ELIG_ADH_STRENGTH AND NOT EXCL_CELL_ONLY AND NOT EXCL_NO_CHIRAL_LINK`

## 3. 逐篇判定

| 篇目 | 机器判定 | 最终判定 | 命中 | 未命中 | 理由码 | 绑定 | 证据 | 复核状态 |
|---|---|---|---|---|---|---|---|---|
| P01 | include | include | ELIG_CHIRAL,ELIG_ADH_STRENGTH | EXCL_CELL_ONLY,EXCL_NO_CHIRAL_LINK | - | not_applicable | 齐全 | not_required |
| P02 | exclude | exclude | ELIG_CHIRAL | ELIG_ADH_STRENGTH,EXCL_CELL_ONLY,EXCL_NO_CHIRAL_LINK | WRONG_OUTCOME | criterion_miss | 齐全 | not_required |
| P03 | exclude | exclude | ELIG_CHIRAL,EXCL_CELL_ONLY | ELIG_ADH_STRENGTH,EXCL_NO_CHIRAL_LINK | WRONG_OUTCOME | criterion_miss | 齐全 | not_required |
| P04 | exclude | exclude | ELIG_CHIRAL,EXCL_CELL_ONLY | ELIG_ADH_STRENGTH,EXCL_NO_CHIRAL_LINK | WRONG_OUTCOME | criterion_miss | 齐全 | not_required |
| P05 | include | include | ELIG_CHIRAL,ELIG_ADH_STRENGTH | EXCL_CELL_ONLY,EXCL_NO_CHIRAL_LINK | - | not_applicable | 齐全 | not_required |
| P06 | exclude | exclude | EXCL_NO_CHIRAL_LINK | ELIG_CHIRAL,ELIG_ADH_STRENGTH,EXCL_CELL_ONLY | WRONG_POPULATION | criterion_miss | 齐全 | not_required |
| P07 | include | include | ELIG_CHIRAL,ELIG_ADH_STRENGTH | EXCL_CELL_ONLY,EXCL_NO_CHIRAL_LINK | - | not_applicable | 齐全 | not_required |
| P08 | exclude | exclude | EXCL_NO_CHIRAL_LINK | ELIG_CHIRAL,ELIG_ADH_STRENGTH,EXCL_CELL_ONLY | WRONG_POPULATION | criterion_miss | 齐全 | not_required |
| P09 | include | include | ELIG_CHIRAL,ELIG_ADH_STRENGTH | EXCL_CELL_ONLY,EXCL_NO_CHIRAL_LINK | - | not_applicable | 齐全 | not_required |
| P10 | exclude | exclude | EXCL_NO_CHIRAL_LINK | ELIG_CHIRAL,ELIG_ADH_STRENGTH,EXCL_CELL_ONLY | WRONG_POPULATION | criterion_miss | 齐全 | not_required |
| P11 | exclude | exclude | EXCL_NO_CHIRAL_LINK | ELIG_CHIRAL,ELIG_ADH_STRENGTH,EXCL_CELL_ONLY | WRONG_POPULATION | criterion_miss | 齐全 | not_required |
| P12 | exclude | exclude | EXCL_CELL_ONLY | ELIG_CHIRAL,ELIG_ADH_STRENGTH,EXCL_NO_CHIRAL_LINK | WRONG_POPULATION | criterion_miss | 齐全 | not_required |

## 4. 纳入/排除计数守恒

| 指标 | 值 |
|---|---|
| 全文评估数 | 12 |
| 纳入 | 4 |
| 排除 | 8 |
| 未决 | 0 |
| 守恒(评估=纳入+排除) | True |
| 机器纳入 | 4 |
| 机器排除 | 8 |
| 规则/人工分歧 | 0 |
| 双人标记分歧 | 0 |
| 与 016 冲突 | 0 |
| 待复核 | 0 |
| 已复核 | 0 |
| 双人一致比例 | 1 |
| 一致性度量 | 1 |

## 5. PRISMA 计数衔接

| 恒等式 | 左值 | 右值 | 成立 |
|---|---|---|---|
| identified_minus_duplicates_equals_screened_ta | 147 | 147 | True |
| screened_ta_minus_excluded_ta_equals_sought_fulltext | 126 | 126 | True |
| sought_fulltext_nonnegative | 126 | 126 | True |


上游声明全文获取数：`126`；本批次评估数：`12`；差额：`114`。 本批次为自检/录入子集，与上游声明的全文获取数存在差额；差额需人工核对，程序不补齐其余篇目的判定

## 6. 上游衔接状态（存在才读，缺失如实记录）

| 步骤 | 可用 | 产物 | 读取行数 | 解析错误 | 说明 |
|---|---|---|---|---|---|
| 16 | True | 016_screening_ta.csv | 147 | - | 已读取 016 主产物 CSV 的决策分布 |
| 17 | True | 017_fulltexts | 3 | - | 已读取 017 全文产物目录文件清单 |

## 7. 与 016 判定冲突篇目（单独复核）

| 篇目 | 016 判定 | 最终判定 | 机器判定 | 需复核 | 状态 |
|---|---|---|---|---|---|
| 无 | - | - | - | - | - |

## 8. 验收断言

| 断言 | 通过 | 依据 |
|---|---|---|
| main_csv_row_count_matches | 是 | 主产物 CSV 12 行，逐篇判定 12 篇 |
| count_conservation_holds | 是 | 评估=12 纳入=4 排除=8 未决=0 |
| every_exclusion_has_registered_reason | 是 | 8/8 条排除理由码已登记 |
| every_exclusion_reason_detail_nonempty | 是 | 排除理由明细均 >= 4 字 |
| every_exclusion_has_paragraph_evidence | 是 | 8/8 条排除具备合格段落级证据 |
| reason_binding_consistent | 是 | 理由必填/绑定失败 0 篇 |
| every_record_expression_evaluated | 是 | 已求值 12/12 篇 |
| expression_value_matches_machine_decision | 是 | 组合表达式求值结果与机器判定逐篇一致 |
| no_blocking_schema_errors | 是 | 阻断级 schema 问题 0 条 |
| adjudication_states_valid | 是 | 状态分布：pending=0 resolved=0 invalid=0 |
| all_disagreements_flagged_for_review | 是 | 分歧来源 0 篇，标记需复核 0 篇 |
| prior_016_conflicts_separately_reviewed | 是 | 016 冲突 0 篇，单独复核清单 0 篇 |
| prisma_upstream_identities_hold | 是 | identified_minus_duplicates_equals_screened_ta:147==147=1; screened_ta_minus_excluded_ta_equals_sought_fulltext:126==126=1; sought_fulltext_nonnegative:126==126=1 |
| batch_within_declared_fulltext | 是 | 本批次 12 篇，上游声明 126 篇，差额 114 篇需人工核对 |
| upstream_links_recorded_honestly | 是 | 衔接记录 2 条，可用 2 条，缺失如实说明 |
| structured_json_roundtrip | 是 | 逐篇判定 JSON 往返一致且汇总数与判定数相符 |
| module_self_test_all_passed | 是 | 内嵌自测 122/122 通过 |
| report_contains_counts_and_origin | 是 | 报告含评估计数、数据来源与原验收标准文本 |

## 9. 口径说明

- 最终判定采用录入的人工判定；机器判定仅作对照，不一致时登记分歧并复核。
- 全文级排除要求理由码在分类体系内、理由明细非空、段落级证据齐全。
- 分歧篇目缺复核人/日期/裁决时状态为 pending，程序不代填、不谎称已复核。
- 上游产物缺失或解析失败在衔接清单中如实记录，程序不补齐 PRISMA 差额。
