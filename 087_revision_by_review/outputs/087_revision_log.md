# 087 修订记录（按模拟审稿逐条闭环）

> 步骤 087/100 · revision_by_review · 模式 `selftest` · 生成时间 2026-12-27T04:27:30+00:00
>
> 本文件由程序按结构化输入计算生成：修订稿由作者提供，程序只核对记录与文本是否一致。
>
> **SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE**

## 0. 结论速览

| 项目 | 值 |
|---|---|
| 审稿意见总数 | 13 |
| major 闭环 | 6/6（1.0000） |
| minor 闭环 | 5/6 |
| minor 不采纳/延后且理由完备 | 1 条；未说明 0 条 |
| 修订动作 | 13 条（采纳 11 / 部分 0 / 不采纳 1 / 延后 1） |
| 文本差异 | +12 / -8 行，相似度 0.6231 |
| 未申报改动 | 1 块 / 1 行 |


## 1. 修订设置与输入

| 字段 | 值 |
|---|---|
| 审稿编号 | 086-SIM-REVIEW-v1 |
| 来源步骤 | 86 |
| 目标 venue | 自检用虚拟 venue |
| 上游建议 | major_revision |
| 问题代码分布 | abstract_overclaim, citation_format, no_ablation, no_data_availability, no_figure_reference, no_limitation, no_seed_or_repeat, no_statistical_test, percentage_without_uncertainty, thin_section, uncited_claim, undefined_abbreviation, vague_quantity |
| 合成材料 | 是 |


### 1.1 核对策略

| 参数 | 值 |
|---|---|
| min_major_closure | 1 |
| min_reject_reason_chars | 16 |
| min_match_chars | 8 |
| max_deferred_ratio | 0.34 |
| min_word_growth | -0.05 |
| min_log_chars | 3500 |
| match_prefix_chars | 24 |


### 1.2 两稿快照

| 稿件 | 版本 | 前 16 位 SHA-256 | 词数 | 章节数 |
|---|---|---|---|---|
| 原稿版本 | v1 | 56fa999ac9719fc3 | 334 | 6 |
| 修订稿版本 | v2 | 14343c52baa9323d | 540 | 6 |


### 1.3 上游 086 可用性

| 上游步骤 | 名称 | 状态 | 路径 | SHA-256 | 条目数 | 说明 |
|---|---|---|---|---|---|---|
| 86 | simulated_review | 可用 | 086_simulated_review/outputs/086_sim_review.md | aea5d2b1e13aaecf… | 23 | 读取 086_issues.jsonl 共 23 条 |


上游意见清单只按 issue_id 与本地输入对齐；同一编号背后的表述是否同义，仍需人工核对（程序不替审稿意见做语义映射）。

## 2. 验收判据实测

<!-- ACCEPTANCE:BEGIN -->
| 判据 | 要求 | 实测 | 阈值 | 比较 | 满足 | 说明 |
|---|---|---|---|---|---|---|
| major_closure_complete | major 闭环率必须达到 100% | 1 | 1 | ge | 是 | major 6/6 闭环，闭环率 1.0 |
| minor_reason_complete | 每条未闭环的 minor 必须有不采纳/延后理由（类别 + 正文） | 0 | 0 | eq | 是 | minor 未说明 0 条；闭环 5 条、理由完备不采纳/延后 1 条，共 6 条 |
| diff_available | 两稿必须产生可复核的文本差异（增删行 + 相似度） | 20 | 1 | ge | 是 | diff 增 12 行 / 删 8 行，相似度 0.6231（difflib_ratio） |

- major_closure_complete：major 6/6 闭环，闭环率 1.0；证据 `087_closure.csv`；满足
- minor_reason_complete：minor 未说明 0 条；闭环 5 条、理由完备不采纳/延后 1 条，共 6 条；证据 `087_closure.csv`；满足
- diff_available：diff 增 12 行 / 删 8 行，相似度 0.6231（difflib_ratio）；证据 `087_section_diff.csv`；满足
<!-- ACCEPTANCE:END -->

## 3. 逐条闭环总表

<!-- CLOSURE:BEGIN -->
| 编号 | 严重度 | 问题代码 | 位置 | 处置 | 状态 | 闭环 | 可定位 | diff 佐证 | 认领行数 | 理由完备 |
|---|---|---|---|---|---|---|---|---|---|---|
| M01 | major | abstract_overclaim | abstract · 第 1 段 第 2 句 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| M02 | major | uncited_claim | introduction · 第 2 段 第 2 句 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| M03 | major | no_ablation | methods · 第 2 段 | accepted | closed | 是 | 是 | 是 | 1 | 是 |
| M04 | major | no_statistical_test | results · 第 2 段 第 2 句 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| M05 | major | percentage_without_uncertainty | results · 第 1 段 第 1 句 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| M06 | major | no_data_availability | discussion · 文末声明缺失 | accepted | closed | 是 | 是 | 是 | 1 | 是 |
| n01 | minor | no_limitation | discussion · 第 1 段 | accepted | closed | 是 | 是 | 是 | 1 | 是 |
| n02 | minor | thin_section | discussion · 第 1 段 | rejected | declined_with_reason | 否 | 否 | 否 | 0 | 是 |
| n03 | minor | undefined_abbreviation | methods · 第 2 段 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| n04 | minor | no_figure_reference | results · 第 4 段 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| n05 | minor | vague_quantity | results · 第 3 段 第 1 句 | accepted | closed | 是 | 是 | 是 | 2 | 是 |
| n06 | minor | no_seed_or_repeat | methods · 第 2 段 第 3 句 | accepted | closed | 是 | 是 | 是 | 3 | 是 |
| i01 | info | citation_format | references · 条目 B | deferred | deferred_with_reason | 否 | 否 | 否 | 0 | 是 |

<!-- CLOSURE:END -->

## 4. Major 逐条处理

<!-- MAJOR:BEGIN -->
### M01 · abstract_overclaim · abstract · 第 1 段 第 2 句

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：`该案例在 2 个合成数据集上运行，一致率为 81%，未报告区间估计。`
- 动作 A01：采纳并改稿 / 改写
  - 原文本：`该案例在 2 个合成数据集上运行，一致率为 81%`
  - 修订文本：`该案例在 2 个合成数据集（各 40 条记录）上运行，一致率为 81%（95% CI 76%–86%），结论仅适用于本案例的二元判定任务`
  - 记录位置：abstract · 第 1 段 第 2 句
- 定位：修订稿第 2 行；可定位
- diff 佐证：认领 2 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位

### M02 · uncited_claim · introduction · 第 2 段 第 2 句

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：`该结构为首次提出。`
- 动作 A02：采纳并改稿 / 改写
  - 原文本：`该结构为首次提出。`
  - 修订文本：`据我们所知的检索范围内，尚未见到同类记录结构[1-2]，该判断受检索范围限制。`
  - 记录位置：introduction · 第 2 段 第 2 句
- 定位：修订稿第 2 行；可定位
- diff 佐证：认领 2 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位

### M03 · no_ablation · methods · 第 2 段

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：`筛选器采用二元判定模块与复核模块。`
- 动作 A03：采纳并改稿 / 插入
  - 修订文本：`消融设置：分别移除复核模块与二元判定模块，其余设置保持不变，在同一划分上各运行 3 次。`
  - 记录位置：methods · 第 3 段
- 定位：修订稿第 3 行；可定位
- diff 佐证：认领 1 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位

### M04 · no_statistical_test · results · 第 2 段 第 2 句

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：`差异的检验结果未报告。`
- 动作 A04：采纳并改稿 / 改写
  - 原文本：`差异的检验结果未报告。`
  - 修订文本：`配对检验采用 McNemar 检验，n = 40，p = 0.031。`
  - 记录位置：results · 第 2 段 第 2 句
- 定位：修订稿第 2 行；可定位
- diff 佐证：认领 2 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位

### M05 · percentage_without_uncertainty · results · 第 1 段 第 1 句

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：`在数据集 A 上一致率为 81%，漏检率为 9%。`
- 动作 A05：采纳并改稿 / 改写
  - 原文本：`在数据集 A 上一致率为 81%，漏检率为 9%`
  - 修订文本：`在数据集 A 上一致率为 81%（95% CI 76%–86%），漏检率为 9%`
  - 记录位置：results · 第 1 段 第 1 句
- 定位：修订稿第 1 行；可定位
- diff 佐证：认领 2 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位

### M06 · no_data_availability · discussion · 文末声明缺失

- 状态：已闭环（改稿已定位且 diff 佐证）
- 闭环：是
- 原句：（无原句，结构性问题）
- 动作 A06：采纳并改稿 / 插入
  - 修订文本：`数据可用性：合成数据随代码仓库一并提供，获取途径为仓库 data 目录。`
  - 记录位置：discussion · 第 3 段
- 定位：修订稿第 3 行；可定位
- diff 佐证：认领 1 行；有
- 原句退场：是（否表示原句仍逐字留在修订稿中）
- 复核说明：修订文本可在目标章节定位
<!-- MAJOR:END -->

## 5. Minor 处置与理由

minor 与 info 都必须给出处置；未闭环的 minor 必须同时具备理由类别与足够长的理由正文，否则视为未说明。

<!-- MINOR:BEGIN -->
| 编号 | 严重度 | 状态 | 处置 | 理由类别 | 理由 | 理由完备 | 说明 |
|---|---|---|---|---|---|---|---|
| n01 | minor | closed | accepted | — | （已闭环，定位与 diff 佐证见第 4 节） | 是 | 修订文本可在目标章节定位 |
| n02 | minor | declined_with_reason | rejected | journal_length_limit | 讨论节受期刊 600 字上限约束，扩展内容已放入补充材料，与补充材料重复。 | 是 | 不采纳且理由完备 |
| n03 | minor | closed | accepted | — | （已闭环，定位与 diff 佐证见第 4 节） | 是 | 修订文本可在目标章节定位 |
| n04 | minor | closed | accepted | — | （已闭环，定位与 diff 佐证见第 4 节） | 是 | 修订文本可在目标章节定位 |
| n05 | minor | closed | accepted | — | （已闭环，定位与 diff 佐证见第 4 节） | 是 | 修订文本可在目标章节定位 |
| n06 | minor | closed | accepted | — | （已闭环，定位与 diff 佐证见第 4 节） | 是 | 修订文本可在目标章节定位 |
| i01 | info | deferred_with_reason | deferred | typesetting_stage | 引用格式将在排版阶段统一处理，条目内容已核对。 | 是 | 延后且理由完备 |

<!-- MINOR:END -->

## 6. 文本差异（可 diff）

行级差异由自实现 LCS 计算；相似度超限时改用 difflib 字符比值，并在口径列标注。

<!-- DIFF:BEGIN -->
### 6.1 全文差异

| 指标 | 值 |
|---|---|
| 原稿行数 | 13 |
| 修订稿行数 | 17 |
| 新增行 | 12 |
| 删除行 | 8 |
| 未变行 | 5 |
| 改写块 | 3 |
| 新增字符 | 707 |
| 删除字符 | 299 |
| 全文相似度 | 0.623123 |
| 相似度口径 | difflib_ratio |
| 词元 Jaccard | 0.594142 |
| 原稿词数 | 334 |
| 修订稿词数 | 540 |
| 词数变化率 | 0.616766 |


### 6.2 分节差异

| 章节 | 标题 | 新增行 | 删除行 | 未变行 | 改写块 | 相似度 | 口径 | 有改动 | 说明 |
|---|---|---|---|---|---|---|---|---|---|
| abstract | 摘要 | 1 | 1 | 1 | 1 | 0.716763 | lcs_dp | 是 | 本节有改动 |
| introduction | 引言 | 1 | 1 | 1 | 1 | 0.842105 | lcs_dp | 是 | 本节有改动 |
| methods | 方法 | 4 | 2 | 0 | 1 | 0.491892 | lcs_dp | 是 | 本节有改动 |
| results | 结果 | 4 | 4 | 0 | 1 | 0.62 | lcs_dp | 是 | 本节有改动 |
| discussion | 讨论 | 2 | 0 | 1 | 1 | 0.237762 | lcs_dp | 是 | 本节有改动 |
| references | 参考文献 | 0 | 0 | 2 | 0 | 1 | lcs_dp | 否 | 本节无改动 |

<!-- DIFF:END -->

## 7. 未申报改动

以下改动在修订稿里真实存在，但没有任何修订动作认领；请作者确认它们是否属于编辑性修改并补登记。

- U01 · 章节 methods · 原稿无对应行（纯插入） / 修订稿第 8 行
  - 插入：`代码与运行说明见 https://example.org/selftest-repo （版本 v2.1），入口脚本为 run_pipeline.py。`
  - 说明：该块改动没有对应的修订动作，需作者确认是否补登记

## 8. 原句退场核查

| 编号 | 原句 | 已退场 | 状态 |
|---|---|---|---|
| M01 | 该案例在 2 个合成数据集上运行，一致率为 81%，未报告区间估计。 | 是 | closed |
| M02 | 该结构为首次提出。 | 是 | closed |
| M03 | 筛选器采用二元判定模块与复核模块。 | 是 | closed |
| M04 | 差异的检验结果未报告。 | 是 | closed |
| M05 | 在数据集 A 上一致率为 81%，漏检率为 9%。 | 是 | closed |

## 9. 动作台账

| 动作 | 意见 | 处置 | 改写类型 | 章节 | 修订文本 | diff 认领行数 | 理由类别 |
|---|---|---|---|---|---|---|---|
| A01 | M01 | accepted | replace | abstract | 该案例在 2 个合成数据集（各 40 条记录）上运行，一致率为 81%（95%… | 2 |  |
| A02 | M02 | accepted | replace | introduction | 据我们所知的检索范围内，尚未见到同类记录结构[1-2]，该判断受检索范围限制。 | 2 |  |
| A03 | M03 | accepted | insert | methods | 消融设置：分别移除复核模块与二元判定模块，其余设置保持不变，在同一划分上各运行… | 1 |  |
| A04 | M04 | accepted | replace | results | 配对检验采用 McNemar 检验，n = 40，p = 0.031。 | 2 |  |
| A05 | M05 | accepted | replace | results | 在数据集 A 上一致率为 81%（95% CI 76%–86%），漏检率为 9% | 2 |  |
| A06 | M06 | accepted | insert | discussion | 数据可用性：合成数据随代码仓库一并提供，获取途径为仓库 data 目录。 | 1 |  |
| A07 | n01 | accepted | insert | discussion | 局限有两条：其一，样本为合成记录，未覆盖真实筛选中的长尾条目；其二，一致率仅按二… | 1 |  |
| A08 | n02 | rejected | none | discussion | （未改动） | 0 | journal_length_limit |
| A09 | n03 | accepted | replace | methods | 筛选器采用二元判定模块（binary decision module, BDM）… | 2 |  |
| A10 | n04 | accepted | replace | results | 图 1 给出两个数据集上逐条判定的差异分布。 | 2 |  |
| A11 | n05 | accepted | replace | results | 32/40 条记录的一致性判定与人工判定相同。 | 2 |  |
| A12 | n06 | accepted | replace | methods | 随机种子固定为 20261115，重复 3 次并报告均值。 | 3 |  |
| A13 | i01 | deferred | none | references | （未改动） | 0 | typesetting_stage |


### 9.1 理由证据可查性

| 动作 | 理由类别 | 证据可查 | 证据片段 |
|---|---|---|---|
| A08 | journal_length_limit | 否（未提供或两稿中均未找到） | （未提供） |
| A13 | typesetting_stage | 是 | [2] 合成条目 B. 2021. |


## 10. 口径、局限与人工确认

- 本记录不替代作者的实际修改与逐条回复：修订稿由作者提供，程序只核对记录与文本是否一致，程序不生成研究内容，也不代表任何期刊的编辑决定。
- 闭环判定以「修订文本是否能在目标章节定位」为依据；定位成功但语义是否真正回应了审稿意见，仍需导师或合作者人工判断。
- 相似度只是文本层面的重合度，不能用于评价修订质量；LCS 超限时改用 difflib 比值，产物已标注口径。
- 上游 086 可用 1/1 个；不可用时如实记原因，不用推测补齐。
- 记录指纹（可对同输入复算）：`d039dc2f0fda71b7c36c0c3b8de7356dde02ad51ce784df9e1a98fc95500f51c`

---

人工确认栏（由作者/导师填写，程序不代签）：

| 项目 | 内容 |
|---|---|
| 逐条回复是否发出 |  |
| 未申报改动是否补登记 |  |
| 确认人 |  |
| 确认日期 |  |

