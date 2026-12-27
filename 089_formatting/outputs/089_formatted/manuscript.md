# 089 格式化稿件与材料包：合成示例稿件：格式化流程核对

> 步骤 089/100 · formatting · 模式 `selftest` · 生成时间 2026-12-27T05:44:02+00:00
>
> 本文件由程序按录入材料与 venue 格式清单计算生成：规则、排序口径与引用样式全部来自录入材料，程序不预置任何期刊的具体格式细节。

## 0. 格式化速览

| 项目 | 值 |
|---|---|
| 稿件编号 | MS-001 |
| 稿件版本 | v1 |
| 目标 venue | 合成示例期刊 |
| venue 规则条数 | 15 条（适用 15，通过 9，失败 6，不适用 0） |
| 规则通过率 | 0.600000 |
| 参考文献 | 2 条（排序 citation_key，样式 numeric；缺字段 0 处） |
| 图 / 表 | 1 图 / 1 表 |
| 补充材料 | 1 份；可独立打开 否 |
| 数据可用性声明 | 缺 statement |
| 贡献声明 | 2 条 / 2 位作者；问题 2 处 |
| 正文引用 | 1 处标记；无法解析 1 处 |
| 格式化合规 | 不合格 |


## 1. 格式化设置与输入

| 字段 | 值 |
|---|---|
| 稿件标题 | 合成示例稿件：格式化流程核对 |
| 正文长度 | 189 字符 / 160 词 |
| 摘要长度 | 43 字符 |
| 关键词数 | 2 |
| 分节数 | 2 |
| 参考文献排序口径 | citation_key |
| 引用样式 | numeric |
| 合成材料 | 否 |
| 材料指纹 | 6767577f85413d5f1f887a986a66b80f4f814849bdf88b771dae6d890ab48599 |


### 1.1 格式化策略

| 参数 | 值 |
|---|---|
| min_manuscript_chars | 607 |
| min_supplement_chars | 187 |
| min_statement_chars | 67 |
| min_abstract_chars | 97 |
| min_keywords | 16 |
| min_figures | 10 |
| min_tables | 10 |
| min_supplements | 10 |
| reference_sort | citation_key |
| citation_style | numeric |
| required_reference_fields | `["year", "title"]` |
| required_data_fields | `["identifier", "license", "contact"]` |
| required_contribution_categories | `["methodology"]` |
| required_supplement_sections | `["数据说明"]` |
| citation_templates | `{"author_year": "{authors} ({year}). {title}. {container}. {doi}", "numeric": "[{index}] {authors}. {title}. {container}, {volume}({issue}), {pages} ({year}). {doi}", "plain": "{authors}. {title}. {container} ({year}). {doi}"}` |


### 1.2 数据血缘

| 输入 | 路径 | 来源 | SHA-256 前16位 |
|---|---|---|---|
| 089_input | selftest_inputs/089_input.json | SYNTHETIC_SELFTEST | ddb766d4d8ab6f50… |
| upstream_088 | 088_final_supervisor_review/outputs/088_final_review.md | UPSTREAM_STEP_088 | 838486c7eb2396c7… |


### 1.3 稿件本体结构核对

| 结构项 | 实测 | 下限 | 结论 |
|---|---|---|---|
| 正文总字符数 | 189 | 607 | 不满足 |
| 摘要字符数 | 43 | 97 | 不满足 |
| 关键词数 | 2 | 16 | 不满足 |
| 分节数 | 2 | ≥1 | 满足 |


结构问题：正文总长 189 字符 < 策略下限 607；摘要长度 43 字符 < 策略下限 97；关键词数 2 < 策略下限 16

## 2. venue 格式清单逐条判定

判定口径：适用规则必须 100% 通过才算合格；非必填规则在目标缺失时记为不适用（不计入分母），目标存在时仍须通过。失败项在下表逐条列出。

<!-- ACCEPTANCE:BEGIN -->
| 判据 | 要求 | 实测 | 比较 | 阈值 | 结论 |
|---|---|---|---|---|---|
| venue_checklist_fully_passed | venue 格式清单中所有适用条目必须逐条通过（无失败项） | 0.600000 | == | 1.000000 | 不满足 |
| supplementary_materials_standalone | 每份补充材料必须可独立打开：自带说明、约定小节齐全、无包外依赖 | 0.000000 | == | 1.000000 | 不满足 |
| data_availability_statement_complete | 数据可用性声明的必备字段必须齐全 | 0.000000 | == | 1.000000 | 不满足 |
| material_package_complete | 材料包必须含主稿、文献表、图表清单、补充材料与两类声明，且索引可复算 | 0.600000 | == | 1.000000 | 不满足 |


<!-- RULES:BEGIN -->
| 规则 | 检查项 | 类型 | 目标 | 必填 | 结论 | 实测 | 比较 | 阈值 | 证据 |
|---|---|---|---|---|---|---|---|---|---|
| VR-02 | 摘要长度 | min_length | manuscript.abstract | 选填 | fail | 43.0000 | >= | 97.0000 | 1 项短于 97 字符：MS-001(43) |
| VR-03 | 关键词数量 | count_min | manuscript.keywords | 选填 | fail | 2.0000 | >= | 16.0000 | 条目数 2 < 下限 16 |
| VR-04 | 文献条目数 | count_min | references.entries | 选填 | fail | 2.0000 | >= | 16.0000 | 条目数 2 < 下限 16 |
| VR-05 | 文献 DOI 格式 | regex | references.doi | 选填 | pass | 2.0000 | == | 2.0000 | 2 项全部匹配 /^10\.\d{4,9}/\S+$/ |
| VR-06 | 图题注齐全 | presence | figures.captions | 选填 | pass | 1.0000 | == | 1.0000 | 1 项全部非空 |
| VR-07 | 表列定义 | presence | tables.columns | 选填 | pass | 1.0000 | == | 1.0000 | 1 项全部非空 |
| VR-08 | 补充材料自带说明 | presence | supplements.standalone_notes | 选填 | pass | 1.0000 | == | 1.0000 | 1 项全部非空 |
| VR-09 | 数据声明必备字段 | presence | data_availability.fields | 选填 | pass | 4.0000 | == | 4.0000 | 4 项全部非空 |
| VR-10 | 贡献声明非空 | presence | contributions.descriptions | 选填 | pass | 2.0000 | == | 2.0000 | 2 项全部非空 |
| VR-11 | 图归属分节可解析 | cross_reference | figures.sections | 选填 | pass | 1.0000 | == | 1.0000 | 1 个引用均可解析到 sections 表 |
| VR-12 | 正文引用可解析 | cross_reference | manuscript.citations | 选填 | fail | 0.0000 | == | 1.0000 | 1 个引用在 references 表中不存在：ref_a→ref_a |
| VR-13 | 文献引用键唯一 | unique_keys | references.doi | 选填 | pass | 2.0000 | == | 2.0000 | 2 项的编号与取值均唯一 |
| VR-14 | 补充材料数量 | count_min | supplements.titles | 选填 | fail | 1.0000 | >= | 10.0000 | 条目数 1 < 下限 10 |
| VR-15 | 图数量 | count_min | figures.captions | 选填 | fail | 1.0000 | >= | 10.0000 | 条目数 1 < 下限 10 |
| VR-16 | 关键词上限 | count_max | manuscript.keywords | 必填 | pass | 2.0000 | <= | 31.0000 | 条目数 2 ≤ 上限 31 |

<!-- RULES:END -->

未通过的规则（必须逐条修正后重跑）：

- VR-02 · 摘要长度：1 项短于 97 字符：MS-001(43)
- VR-03 · 关键词数量：条目数 2 < 下限 16
- VR-04 · 文献条目数：条目数 2 < 下限 16
- VR-12 · 正文引用可解析：1 个引用在 references 表中不存在：ref_a→ref_a
- VR-14 · 补充材料数量：条目数 1 < 下限 10
- VR-15 · 图数量：条目数 1 < 下限 10

<!-- ACCEPTANCE:END -->

## 3. 参考文献格式化结果

排序口径与引用样式均取自录入材料；缺字段的条目在下表「字段完整性」一列如实标出，程序不代为补写。

<!-- REFERENCES:BEGIN -->
| 序号 | 引用键 | 作者 | 年份 | 题名 | 出处 | DOI | 格式化条目 |
|---|---|---|---|---|---|---|---|
| 1 | ref_b | Gamma, Cara | 6067 | 合成条目二：补充材料独立打开 | 合成期刊乙 | 10.1234/synthetic.gamma | [1] Gamma, Cara. 合成条目二：补充材料独立打开. 合成期刊乙, 5(1), 20-33 (6067). 10.1234/synthetic.gamma |
| 2 | ref_c | Delta, Dan | 6070 | 合成条目三：数据可用性声明写法 | 合成期刊丙 | 10.1234/synthetic.delta | [2] Delta, Dan. 合成条目三：数据可用性声明写法. 合成期刊丙, 8(4), 200-219 (6070). 10.1234/synthetic.delta |


### 3.1 条目字段完整性

| 引用键 | 必备字段 | 缺失字段 | 核对结论 |
|---|---|---|---|
| ref_b | year、title | 无 | 是 |
| ref_c | year、title | 无 | 是 |

<!-- REFERENCES:END -->

## 4. 图表与补充材料清单

<!-- FIGURES:BEGIN -->
### 图清单

| 序号 | 图编号 | 题注 | 文件 | 归属分节 | 核对结论 |
|---|---|---|---|---|---|
| 1 | FIG-02 | 合成图二：参考文献表排序结果 | fig_2.svg | SEC-RESULT | 通过 |


### 表清单

| 序号 | 表编号 | 题注 | 列数 | 列名 | 行数 | 归属分节 | 核对结论 |
|---|---|---|---|---|---|---|---|
| 1 | TAB-02 | 合成表二：文献字段完整性核对 | 2 | 缺失字段 \| 完整 | 16 | SEC-RESULT | 通过 |


### 补充材料清单

| 补充材料 | 标题 | 内容块 | 正文字符 | 小节数 | 核对结论 |
|---|---|---|---|---|---|
| SUP-B | 合成补充材料二：声明字段清单 | 1 | 32 | 1 | 内容长度 32 字符 < 策略下限 187 |

<!-- FIGURES:END -->

<!-- SUPPLEMENTS:BEGIN -->
### 4.1 补充材料独立打开核验

| 补充材料 | 小节 | 缺约定小节 | 包外依赖 | 正文字符 | 可独立打开 |
|---|---|---|---|---|---|
| SUP-B | 数据说明 | 无 | 无 | 32 | 否 |


每份补充材料已单独渲染成独立文件（见材料包 `supplements/` 目录），文件自带标题、说明、目录、正文与资源清单。
<!-- SUPPLEMENTS:END -->

## 5. 数据可用性声明与贡献声明

### 5.1 数据可用性声明

合成数据可用性声明：本步使用的全部数据与材料均为合成自检材料，不代表任何真实研究数据；仓储、标识、许可与联系方式见下表。

| 必备字段 | 内容 | 填写状态 |
|---|---|---|
| identifier | 合成标识 SYN-2026-001 | 已填齐 |
| license | 合成许可 CC-BY-4.0 | 已填齐 |
| contact | 合成联系人（自检用） | 已填齐 |


### 5.2 贡献声明

| 编号 | 作者编号 | 作者 | 贡献类型 | 贡献描述 | 核对结论 |
|---|---|---|---|---|---|
| C-02 | A-01 | 合成作者甲 | methodology | 合成贡献描述：设计 venue 规则清单的求值方法与参考文献排序口径的选取办法。 | 贡献描述 40 字符 < 下限 67 |
| C-03 | A-02 | 合成作者乙 | data_curation | 合成贡献描述：整理自检输入材料并核对字段完整性，登记缺失项。 | 贡献描述 30 字符 < 下限 67 |


## 6. 待人工确认事项

<!-- HUMAN-REVIEW:BEGIN -->
| 事项 | 说明 |
|---|---|
| 最终排版与投稿系统提交 | 由通讯作者在投稿系统中逐项核对后执行；程序不代为提交 |
| 作者顺序与署名确认 | 沿用上游终审记录，投稿前仍须作者本人确认 |
| 参考文献条目补全 | 无缺字段条目 |
| 补充材料最终版本 | 补充材料内容须由作者确认后定稿 |

<!-- HUMAN-REVIEW:END -->

## 7. 口径与边界

- 本步只做**格式层面的可复算校验**：清单 100% 通过**不代表已通过 venue 审稿**，也不代表任何期刊的录用判断。
- venue 的规则、排序口径与引用样式全部来自录入材料；程序不预置任何具体期刊的格式细节。
- 程序不改写正文、不补写缺失的文献字段、不替作者分配贡献角色；只做核对与排版。
- 正文引用标记必须能落到已登记的文献条目上；无法解析的标记如实列出，不静默忽略。
- 材料指纹（同输入可复算）：`6767577f85413d5f1f887a986a66b80f4f814849bdf88b771dae6d890ab48599`
