# 005 研究缺口（gap）清单与核验报告

- 项目：科研智能体可验证流程（合成自检材料）
- 生成时间（UTC）：2026-12-27T05:43:34+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 合成自检材料：否
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 文献池条目：7；gap 候选：4

> 本文件由程序渲染。gap 陈述、类型声明、支撑文献与空白论证均来自输入材料；程序只做分类、绑定、校验、统计与渲染，不代写研究内容。标识符存在性绑定不等于文献已查证。

## 1. 验收标准（回写规格，便于人工复核）

每条 gap 有支撑文献或明确的空白论证；三类中至少覆盖两类

## 2. 类别覆盖度

| 类型 | 展示名 | gap 数 |
|---|---|---|
| unexplored | 没人做过 | 2 |
| flawed | 做过有缺陷 | 1 |
| new_scenario | 新场景未验证 | 1 |

- 覆盖类数：3/3；覆盖比例：1.0000
- Shannon 熵：1.5000；归一熵：0.9464
- 最小覆盖要求（2 类）：满足
- 主导类型：没人做过；最稀缺类型：做过有缺陷

## 3. gap 清单（按证据充分度排序）

| gap_id | 类型 | 陈述 | 有效支撑文献 | 空白论证充分 | 置信度 | 证据分 | 排名 |
|---|---|---|---|---|---|---|---|
| G02 | 做过有缺陷 | 现有事实性度量依赖人工原子事实拆分，其主观性未被量化 | P06 | 是 | medium | 0.7094 | 2 |
| G03 | 新场景未验证 | 多智能体协作产出的论断溯源协议尚未在新场景验证 | （无） | 是 | medium | 0.3232 | 4 |
| G04 | 没人做过 | 非英文文献的引文去重方法研究不足 | P05 | 否 | low | 0.3700 | 3 |
| G05 | 没人做过 | 跨库检索结果的语义级去重缺乏公开可复现基线 | P05 | 是 | high | 0.7660 | 1 |


### 3.1 逐条空白论证与分类依据

#### G02 · 做过有缺陷

- 陈述：现有事实性度量依赖人工原子事实拆分，其主观性未被量化
- 录入类型：flawed -> 规范类型：flawed（来源 declared）
- 特征词命中：{'unexplored': 0, 'flawed': 3, 'new_scenario': 0}
- 支撑引用：P06
- 空白论证：现有原子事实拆分方法（P06）未评估标注者间一致性，主观性缺乏量化依据

#### G03 · 新场景未验证

- 陈述：多智能体协作产出的论断溯源协议尚未在新场景验证
- 录入类型：new_scenario -> 规范类型：new_scenario（来源 declared）
- 特征词命中：{'unexplored': 0, 'flawed': 0, 'new_scenario': 3}
- 支撑引用：（无）
- 空白论证：尚无针对多智能体协作场景的溯源评测集，现有协议仅在单智能体设置下验证

#### G04 · 没人做过

- 陈述：非英文文献的引文去重方法研究不足
- 录入类型：没人做过 -> 规范类型：unexplored（来源 declared）
- 特征词命中：{'unexplored': 1, 'flawed': 1, 'new_scenario': 1}
- 支撑引用：P05
- 空白论证：（未提供，以支撑文献作为证据）

#### G05 · 没人做过

- 陈述：跨库检索结果的语义级去重缺乏公开可复现基线
- 录入类型：unexplored -> 规范类型：unexplored（来源 declared）
- 特征词命中：{'unexplored': 1, 'flawed': 0, 'new_scenario': 1}
- 支撑引用：P05
- 空白论证：现有去重工作（P05）未公开跨库语义级去重的统一评测集与基线实现

## 4. gap 与支撑文献的多对多关系

| gap_id | 有效支撑文献 | 度数 |
|---|---|---|
| G02 | P06 | 1 |
| G04 | P05 | 1 |
| G05 | P05 | 1 |

| 文献 id | 支撑的 gap | 度数 |
|---|---|---|
| P05 | G04, G05 | 2 |
| P06 | G02 | 1 |

- 有效关系边：3；多条文献支撑的 gap：（无）；支撑多条 gap 的文献：P05
- 文献支撑强度（分摊权重和）：{'P06': 1.0, 'P05': 2.0}

## 5. 重复 / 矛盾 / 悬空引用核验

- 重复记录：0 条
- 矛盾记录：0 条
- 悬空引用：0 条

## 6. Schema 校验问题

无校验问题。

## 7. 验收标准程序化断言

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| gap_count_positive | 是 | gap 候选数 4 | 005_gap_list.json |
| all_gaps_have_valid_type | 是 | 合法类型 4/4 | 005_gap_list.json |
| every_gap_has_evidence_or_blank | 是 | 每条 gap 至少有一条有效支撑文献或一条充分的空白论证 | 005_gap_list.json |
| blank_arguments_sufficient | 是 | 空白论证充分 3/3 | 005_verification.json |
| coverage_at_least_two_types | 是 | 覆盖类数 3，要求 >= 2 | 005_metrics.json |
| coverage_metrics_recomputable | 是 | 从 gap 清单重算覆盖度与写入值一致 | 005_metrics.json |
| evidence_links_bound_to_pool | 是 | 全部有效关系边指向文献池内条目 | 005_evidence_links.jsonl |
| no_dangling_references | 是 | 悬空引用 0 条 | 005_verification.json |
| no_unresolved_duplicates | 是 | 重复记录 0 条 | 005_verification.json |
| no_unresolved_contradictions | 是 | 矛盾记录 0 条 | 005_verification.json |
| multi_to_multi_relation_present | 是 | 多支撑 gap 0，多 gap 文献 1 | 005_gap_list.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 005_gap_list.json |
| csv_row_count_matches | 是 | CSV 行数 4 应等于 gap 数 4 | 005_gap_rows.csv |
| link_jsonl_row_count_matches | 是 | 关系 JSONL 行数应等于关系边数 3 | 005_evidence_links.jsonl |
| markdown_contains_all_gap_ids | 是 | Markdown 报告包含全部 gap_id | 005_gap_report.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 005_gap_report.md |
| report_declares_data_origin | 是 | 报告声明数据来源 SYNTHETIC_SELFTEST | 005_gap_report.md |
| coverage_entropy_bounded | 是 | 归一熵 0.9464 | 005_metrics.json |
| module_self_test_all_passed | 是 | 内嵌自测 109/109 通过 | 005_self_test.json |


## 8. 口径说明

- 类型归一采用「录入声明优先、特征词建议仅作一致性提示」的规则，不擅自改写研究者录入的分类。
- 空白论证充分性 = 长度达标 + 含缺口否定词 + 多信号加权分达到阈值。
- 类别覆盖度含三类分布、覆盖类数与 Shannon 熵，全部由计数复算。
- 自检（selftest）产物不是科研结论；真实模式缺输入会被阻塞。
