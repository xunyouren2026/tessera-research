# 088 导师终审记录（贡献声明与局限性）

> 步骤 088/100 · final_supervisor_review · 模式 `selftest` · 生成时间 2026-12-27T04:27:30+00:00
>
> 本文件由程序按结构化输入计算生成：贡献声明、局限条目、作者与终审意见均来自研究者/导师录入材料。
>
> **SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE**

## 0. 终审速览

| 项目 | 值 |
|---|---|
| 贡献声明 | 4 条；对应完整 4 条（1.0000） |
| gap/假设 登记 | 5 条（gap 3 / 假设 2） |
| 未登记锚点/证据 | 0 / 0 |
| 局限条目 | 5 条；红队清单 5 条，已覆盖 5 条（1.0000） |
| 作者 | 4 名；顺序合规 是；归属冲突 0 处 |
| 署名确认 | 已记录；合规 是；顺序逆序数 0 |
| 终审意见 | 12 条 / 受审目标 12 个；通过 12、需修改 0、驳回 0、缺记录 0 |
| 待办 | 0 条（阻塞 0 条） |
| 终审状态 | approved_records_complete（记录齐备（仅代表材料闭环，仍须导师签署）） |


## 1. 终审设置与输入

| 字段 | 值 |
|---|---|
| 终审编号 | SIM-FINAL-088 |
| 终审人 | 导师-合成 |
| 稿件版本 | v0.9-sim |
| 目标 venue | 自检用虚拟 venue |
| 来源步骤 | 87 |
| 轮次 | 1 |
| 合成材料 | 是 |
| 意见链创世哈希 | 83cd5a252864bf7401e9f66247ddc1f2… |


### 1.1 核对策略

| 参数 | 值 |
|---|---|
| min_rationale_chars | 12 |
| min_report_chars | 3000 |
| min_statement_chars | 10 |
| duplicate_similarity_threshold | 0.82 |
| require_red_team_coverage | True |
| require_signature | True |
| require_all_targets_decided | True |


### 1.2 上游可用性

| 步骤 | 名称 | 产物 | 状态 | 条目数 | 路径 | SHA-256 前16位 | 说明 |
|---|---|---|---|---|---|---|---|
| 087 | revision_by_review | 087_revision_log.md | 可用 | 13 | 087_revision_by_review/outputs/087_revision_log.md | c151461e93c0c828… | 主产物 + 087_closure.csv 共 13 条 |
| 078 | red_team_review | 078_redteam.md | 可用 | 5 | 078_red_team_review/outputs/078_redteam.md | bf420e6e5e939f27… | 主产物 + 078_issues.jsonl 共 5 条 |


上游只用于交叉核对编号是否对齐；不可用时如实记原因，程序不推测其内容，也不据此重算覆盖关系。

### 1.3 数据血缘

| 输入 | 路径 | 来源 | SHA-256 前16位 |
|---|---|---|---|
| 088_input | selftest_inputs/088_input.json | SYNTHETIC_SELFTEST | bd1ff0063e5382bf… |
| upstream_087 | 087_revision_by_review/outputs/087_revision_log.md | UPSTREAM_STEP_087 | fe4084fcd8a66ad0… |
| upstream_078 | 078_red_team_review/outputs/078_redteam.md | UPSTREAM_STEP_078 | 140ec08adac8953d… |


## 2. 验收判据实测

<!-- ACCEPTANCE:BEGIN -->
| 判据 | 要求 | 实测 | 比较 | 阈值 | 结论 |
|---|---|---|---|---|---|
| contribution_anchor_linkage | 每条贡献声明都必须回指已登记的 gap 或假设（存在性校验） | 1.000000 | == | 1.000000 | 满足 |
| limitation_red_team_coverage | 局限性章节必须覆盖红队清单全部条目（差集为空） | 1.000000 | >= | 1.000000 | 满足 |
| author_order_signature_confirmed | 作者顺序为 1..N 置换、归属无冲突、署名确认与顺序一致 | 1.000000 | == | 1.000000 | 满足 |
| supervisor_decisions_recorded | 每个受审目标都有当前终审意见，且意见理由达到最小字数 | 1.000000 | == | 1.000000 | 满足 |

- contribution_anchor_linkage：贡献 4 条，对应完整 4 条；未登记锚点 0 个，未登记证据 0 个；证据 `088_correspondence.csv`；满足
- limitation_red_team_coverage：红队清单 5 条，已覆盖 5 条，缺口 0 条；证据 `088_correspondence.csv`；满足
- author_order_signature_confirmed：作者 4 名；顺序合规 True；归属冲突 0 处；署名确认 True；顺序逆序数 0；证据 `088_correspondence.csv`；满足
- supervisor_decisions_recorded：受审目标 12 个，意见 12 条，通过 12 个，缺记录 0 个；证据 `088_review.json`；满足
<!-- ACCEPTANCE:END -->

## 3. 贡献声明与 gap/假设 对应

对应判定只看编号是否存在：锚点必须出现在已登记的 gap 表或假设表，证据必须出现在证据表；程序不判断贡献表述的学术价值。

<!-- CONTRIBUTION:BEGIN -->
| 贡献 | 类型 | 声明锚点 | 已登记锚点 | 证据 | 认领作者 | 对应状态 | 合格 |
|---|---|---|---|---|---|---|---|
| C-01 | method | GAP-01 | GAP-01 | SE-01 | A-01, A-02 | linked | 是 |
| C-02 | hypothesis_test | HYP-01 | HYP-01 | SE-02 | A-02 | linked | 是 |
| C-03 | benchmark | GAP-02, HYP-02 | GAP-02, HYP-02 | SE-03 | A-03 | linked | 是 |
| C-04 | artifact | GAP-03 | GAP-03 | SE-04, SE-05 | A-01, A-04 | linked | 是 |


### C-01 · method

- 贡献表述：合成贡献一：给出合成指标的可加分解，并说明各分解项如何由原始记录复算。
- 回指锚点：GAP-01；类型 gap
- 认领作者：A-01, A-02；声明作者：A-01, A-02
- 备注：共同贡献，按作者顺序确定首位署名人
- 状态：linked（对应完整（锚点与证据均可查））

### C-02 · hypothesis_test

- 贡献表述：合成贡献二：在合成条件下检验合成假设一的方向，并报告区间而非单点。
- 回指锚点：HYP-01；类型 hypothesis
- 认领作者：A-02；声明作者：A-02
- 状态：linked（对应完整（锚点与证据均可查））

### C-03 · benchmark

- 贡献表述：合成贡献三：给出合成场景下的对照基线，并写明其适用边界。
- 回指锚点：GAP-02, HYP-02；类型 gap, hypothesis
- 认领作者：A-03；声明作者：A-03
- 状态：linked（对应完整（锚点与证据均可查））

### C-04 · artifact

- 贡献表述：合成贡献四：公开合成数据整理脚本与校验规则，供第三方复跑。
- 回指锚点：GAP-03；类型 gap
- 认领作者：A-01, A-04；声明作者：A-01, A-04
- 备注：共同贡献，按作者顺序确定首位署名人
- 状态：linked（对应完整（锚点与证据均可查））

<!-- CONTRIBUTION:END -->

## 4. 局限性覆盖红队清单

覆盖分母是红队清单（078）的全部条目，分子是局限条目显式引用且存在于清单中的编号；`missing = 清单 − 覆盖` 必须为空。文本相似度只作为未覆盖项的排查线索，程序不据此认定已覆盖。

<!-- LIMITATION:BEGIN -->
| 局限条目 | 章节 | 严重度 | 引用红队编号 | 清单内 | 清单外 | 状态 |
|---|---|---|---|---|---|---|
| L-01 | limitations | high | RT-01 | RT-01 | （无） | covered |
| L-02 | limitations | high | RT-02 | RT-02 | （无） | covered |
| L-03 | limitations | medium | RT-03 | RT-03 | （无） | covered |
| L-04 | limitations | medium | RT-04 | RT-04 | （无） | covered |
| L-05 | limitations | low | RT-05 | RT-05 | （无） | covered |


| 红队项 | 严重度 | 章节 | 覆盖条目 | 状态 | 文本最接近（仅供参考） |
|---|---|---|---|---|---|
| RT-01 | high | 讨论 | L-01 | covered | （无） |
| RT-02 | high | 结果 | L-02 | covered | （无） |
| RT-03 | medium | 方法 | L-03 | covered | （无） |
| RT-04 | medium | 讨论 | L-04 | covered | （无） |
| RT-05 | low | 附录 | L-05 | covered | （无） |


红队清单全部条目均已被局限条目覆盖，差集为空。

<!-- LIMITATION:END -->

## 5. 作者顺序与署名确认

<!-- AUTHOR:BEGIN -->
| 作者 | 姓名 | 顺序 | 角色 | 通讯 | 认领贡献 | 已签署 | 问题 |
|---|---|---|---|---|---|---|---|
| A-01 | 作者甲 | 1 | first_author | 是 | C-01, C-04 | 是 | 无 |
| A-02 | 作者乙 | 2 | co_author | 否 | C-01, C-02 | 是 | 无 |
| A-03 | 作者丙 | 3 | co_author | 否 | C-03 | 是 | 无 |
| A-04 | 作者丁 | 4 | co_author | 否 | C-04 | 是 | 无 |


### 5.1 顺序诊断

| 项目 | 值 |
|---|---|
| 顺序号 | 1, 2, 3, 4 |
| 是否 1..N 置换 | 是 |
| 重复序号 | 无 |
| 跳号 | 无 |
| 越界序号 | 无 |
| 作者表顺序 | A-01 > A-02 > A-03 > A-04 |
| 匹配大小 | 4/4 |
| 共同贡献 | C-01, C-04 |


### 5.2 署名确认记录

| 项目 | 值 |
|---|---|
| 记录编号 | SIG-01 |
| 确认人 | 导师-合成 |
| 确认时间 | 2026-11-10T09:30:00+08:00 |
| 记录存在 | 是 |
| 记录合规 | 是 |
| 顺序逆序数 | 0 |
| 检查·confirmer_matches_supervisor | 通过 |
| 检查·confirmed_at_parseable | 通过 |
| 检查·order_authors_registered | 通过 |
| 检查·order_matches_author_table | 通过 |
| 检查·covers_all_authors | 通过 |
| 检查·no_dissenting_author | 通过 |
| 检查·all_authors_signed | 通过 |
| 检查·statement_present | 通过 |

<!-- AUTHOR:END -->

## 6. 导师终审意见逐条

每个受审目标都必须有当前意见；缺记录记 `pending_record_missing`，程序不默认放行。同一时刻两个不同结论记 `ambiguous_timestamp`，须由导师澄清。

<!-- DECISION:BEGIN -->
| 目标类型 | 目标 | 结论 | 意见编号 | 时间 | 理由达标 | 条数 | 理由摘录 |
|---|---|---|---|---|---|---|---|
| contribution | C-01 | approved | D-01 | 2026-11-12T09:00:00+08:00 | 是 | 1 | 贡献表述与 GAP-01 对应，证据 SE-01 可定位。 |
| contribution | C-02 | approved | D-02 | 2026-11-12T09:05:00+08:00 | 是 | 1 | 贡献表述与 HYP-01 对应，区间报告方式已确认。 |
| contribution | C-03 | approved | D-03 | 2026-11-12T09:10:00+08:00 | 是 | 1 | 两处对应关系均落地，适用边界已在贡献句内写明。 |
| contribution | C-04 | approved | D-04 | 2026-11-12T09:15:00+08:00 | 是 | 1 | 脚本与校验规则可复跑，证据两处均可定位。 |
| limitation | L-01 | approved | D-05 | 2026-11-12T09:20:00+08:00 | 是 | 1 | 覆盖 RT-01，适用范围限定写在局限句内。 |
| limitation | L-02 | approved | D-06 | 2026-11-12T09:25:00+08:00 | 是 | 1 | 覆盖 RT-02，口径差异以单独一张表说明。 |
| limitation | L-03 | approved | D-07 | 2026-11-12T09:30:00+08:00 | 是 | 1 | 覆盖 RT-03，单一来源已在方法章节登记。 |
| limitation | L-04 | approved | D-08 | 2026-11-12T09:35:00+08:00 | 是 | 1 | 覆盖 RT-04，比较性措辞已按建议删除。 |
| limitation | L-05 | approved | D-09 | 2026-11-12T09:40:00+08:00 | 是 | 1 | 覆盖 RT-05，环境快照编号已写入附录。 |
| author_order | AUTHOR-ORDER | approved | D-10 | 2026-11-12T09:45:00+08:00 | 是 | 1 | 署名顺序与贡献声明一致，无重复序号。 |
| signature | SIG-01 | approved | D-11 | 2026-11-12T09:50:00+08:00 | 是 | 1 | 全体作者签署回执齐备，确认时间与轮次匹配。 |
| manuscript | MANUSCRIPT | approved | D-12 | 2026-11-12T09:55:00+08:00 | 是 | 1 | 终稿版本与贡献、局限章节一致，可进入下一步排版。 |


全部受审目标的当前结论均为通过。

<!-- DECISION:END -->

## 7. 待办与修订清单

待办由结构问题与意见结论合并生成；`阻塞` 项未清零前，本步不能视为终审通过。

<!-- FOLLOWUP:BEGIN -->
本次没有待办。

<!-- FOLLOWUP:END -->

## 8. 口径、局限与人工签署栏

- 程序不替代导师的实际终审，也不代表任何学位或期刊机构的审批；本记录只证明材料层面的对应关系可以被逐条复核。
- 程序不生成研究内容，也不改写贡献声明与局限性文字；所有表述均来自录入材料。
- 覆盖判定基于编号引用，不基于文本语义：一条局限只要引用了红队编号即计入覆盖，其论证是否充分须人工判断。
- 文本相似度只用于未覆盖项的排查提示，不构成覆盖证据。
- 作者顺序与共同贡献的首位责任人由作者与导师确认，程序只核对一致性。
- 上游可用 2/2 个；不可用时如实记录，不用推测补齐。
- 材料指纹（同输入可复算）：`d12156b502cb3967e85bfe999a3affef310e80f0af32a0a00f7eaaf796044e30`
- 意见链头哈希：`cc33721be2c934096e63e7fff21b900091c7658a7957103803cc52f295ce29ae`

---

人工签署栏（由导师手填，程序不代签）：

| 项目 | 内容 |
|---|---|
| 终审结论（通过/需修改/驳回） |  |
| 导师签字 |  |
| 签署日期 |  |
| 需保留的异议 |  |

