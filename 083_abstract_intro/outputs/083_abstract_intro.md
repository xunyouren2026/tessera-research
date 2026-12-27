# 步骤 083 · 摘要与引言（abstract_intro）

> 规格来源：`steps_data.py` num=83（职责：写摘要与引言：问题 / 别人做到哪 / 贡献）。
> 本文件由 `s083_abstract_intro.py` 依据输入要素组装并做结构核对生成；程序不新增研究句子或结论。
> 材料性质：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE（自检产物，不是研究证据）。
> 稿件题名：合成自检：半监督分割流程的摘要与引言
> 目标刊物/会议：自检用虚拟投稿模板
> 结构指纹（SHA-256 前 16 位）：`2e148422996ee880`

## 1. 摘要（问题—方法—结果—结论四句）

有效长度 164（约束 130-360），句数 4/4，关键词覆盖 1.000。

| 序号 | 要素 | 有效长度 | 关键词命中 | 角色判定 | 提示词得分 |
|---|---|---|---|---|---|
| 1 | 问题 | 48 | 标注稀缺 | 问题 | 2.00 |
| 2 | 方法 | 44 | 半监督分割；一致性正则 | 方法 | 4.00 |
| 3 | 结果 | 36 | 无 | 结果 | 4.00 |
| 4 | 结论 | 36 | 标注稀缺 | 结论 | 4.00 |

### 1.1 摘要正文

<!-- ABSTRACT:BEGIN -->
医学影像分割是临床辅助诊断的关键环节，但逐像素标注稀缺且成本高，使全监督流程在真实科室中难以稳定落地。
本文构建半监督分割框架，采用一致性正则与伪标签筛选，并在训练中引入不确定性估计以抑制噪声累积。
在三个合成数据集上，分割一致性指标的均值达到 0.83，标注比例降至一成时仍保持稳定。
因此，该框架在标注稀缺场景具备可用性，其训练结构与评测口径可复现，便于后续复核。
<!-- ABSTRACT:END -->

### 1.2 关键词覆盖

- 输入关键词：半监督分割；标注稀缺；一致性正则
- 命中 3/3，覆盖率 1.000（下限 0.600）

### 1.3 摘要结构实测

| 约束 | 范围 | 下界 | 上界 | 实测 | 状态 |
|---|---|---|---|---|---|
| abstract_sentence_count | abstract | 4 | 4 | 4 | 通过 |
| abstract_effective_length | abstract | 130 | 360 | 164 | 通过 |
| abstract_sentence_max_effective | abstract | 0 | 120 | 48 | 通过 |
| abstract_keyword_coverage | keywords | 0.6 | 1 | 1 | 通过 |
| abstract_duplicate_similarity | abstract | 0 | 0.6 | 0.090909 | 通过 |
| abstract_quantity_conflict_count | abstract | 0 | 0 | 0 | 通过 |


## 2. 引言（三段式：重要性—局限—贡献）

### 2.1 研究重要性与背景（重要性）

<!-- PARA:importance:BEGIN -->
医学影像分割是临床辅助诊断的基础环节，其质量影响后续判读流程。在标注资源有限的机构中，可复现的分割流程具有明确的现实需求。
<!-- PARA:importance:END -->

> 有效长度 57；要素 introduction.importance；引用标记 0 处。

### 2.2 已有工作与局限（局限）

<!-- PARA:limitation:BEGIN -->
已有全监督分割工作依赖大规模像素级标注，在标注稀缺时性能波动明显 [1]。部分半监督工作引入一致性正则，但对伪标签噪声的抑制仍不充分 [2]。这些工作多在同一数据分布内评测，跨中心迁移与标注预算变化下的稳定性仍缺少系统比较。
<!-- PARA:limitation:END -->

> 有效长度 100；要素 introduction.prior_work.1、introduction.prior_work.2、introduction.limitation；引用标记 2 处。

### 2.3 本文贡献（贡献）

<!-- PARA:contribution:BEGIN -->
本文构建半监督分割框架，将一致性正则与不确定性筛选结合，形成可复现的训练流程。本文报告标注比例变化下的分割一致性走势，并公开训练配置与评测脚本以保证结果可复核。
<!-- PARA:contribution:END -->

> 有效长度 75；要素 introduction.contribution.1、introduction.contribution.2；引用标记 0 处。

### 2.4 引言结构实测

| 约束 | 范围 | 下界 | 上界 | 实测 | 状态 |
|---|---|---|---|---|---|
| intro_paragraph_effective_length[importance] | importance | 50 | 480 | 57 | 通过 |
| intro_paragraph_effective_length[limitation] | limitation | 50 | 480 | 100 | 通过 |
| intro_paragraph_effective_length[contribution] | contribution | 50 | 480 | 75 | 通过 |
| intro_prior_work_count | limitation | 2 |  | 2 | 通过 |
| intro_contribution_count | contribution | 2 |  | 2 | 通过 |
| contribution_linkage_min | contribution | 0.15 | 1 | 0.384615 | 通过 |


## 3. 要素映射表（输入要素 → 句子 → 长度 → 哈希）

| 要素键 | 角色 | 段 | 句数 | 有效长度 | 关键词 | 引用数 | 句子哈希前 12 |
|---|---|---|---|---|---|---|---|
| abstract.problem | 问题 | 0 | 1 | 48 | 标注稀缺 | 0 | 05729a1566c9 |
| abstract.method | 方法 | 0 | 1 | 44 | 半监督分割；一致性正则 | 0 | 90254f7677d1 |
| abstract.result | 结果 | 0 | 1 | 36 | 无 | 0 | 00727fe50ad5 |
| abstract.conclusion | 结论 | 0 | 1 | 36 | 标注稀缺 | 0 | b1d129dbdfc9 |
| introduction.importance | 重要性 | 1 | 2 | 57 | 无 | 0 | 2cd527002fbe |
| introduction.prior_work.1 | 已有工作 | 2 | 1 | 32 | 标注稀缺 | 1 | 9eaf50734e93 |
| introduction.prior_work.2 | 已有工作 | 2 | 1 | 29 | 一致性正则 | 1 | b5c0c50b9115 |
| introduction.limitation | 局限 | 2 | 1 | 39 | 无 | 0 | f23a968a0971 |
| introduction.contribution.1 | 贡献 | 3 | 1 | 36 | 半监督分割；一致性正则 | 0 | 394c628455bb |
| introduction.contribution.2 | 贡献 | 3 | 1 | 39 | 无 | 0 | db704608c44d |

逐句指标见 `083_sentence_metrics.csv`，完整要素表见 `083_element_map.csv`。

## 4. 问题清单（结构 / 重复 / 矛盾 / 追溯 / 上游）

阻断 0 项，提示 1 项，信息 0 项，合计 1 项。明细见 `083_issues.csv`。

| 严重度 | 代码 | 对象 | 说明 |
|---|---|---|---|
| warning | upstream_number_missing | number:0.83 | 该数字未在 082 全文中出现，需确认是否尚未回填或写法不同 |


## 5. 约束参数与实测（可逐行复算）

| 约束 | 范围 | 下界 | 上界 | 实测 | 状态 |
|---|---|---|---|---|---|
| abstract_sentence_count | abstract | 4 | 4 | 4 | 通过 |
| abstract_effective_length | abstract | 130 | 360 | 164 | 通过 |
| abstract_sentence_max_effective | abstract | 0 | 120 | 48 | 通过 |
| abstract_keyword_coverage | keywords | 0.6 | 1 | 1 | 通过 |
| abstract_duplicate_similarity | abstract | 0 | 0.6 | 0.090909 | 通过 |
| abstract_quantity_conflict_count | abstract | 0 | 0 | 0 | 通过 |
| intro_paragraph_effective_length[importance] | importance | 50 | 480 | 57 | 通过 |
| intro_paragraph_effective_length[limitation] | limitation | 50 | 480 | 100 | 通过 |
| intro_paragraph_effective_length[contribution] | contribution | 50 | 480 | 75 | 通过 |
| intro_prior_work_count | limitation | 2 |  | 2 | 通过 |
| intro_contribution_count | contribution | 2 |  | 2 | 通过 |
| contribution_linkage_min | contribution | 0.15 | 1 | 0.384615 | 通过 |

约束统计：12 项，未通过 0 项。

## 6. 上游 082 与数据来源

| 项目 | 值 |
|---|---|
| 上游步骤 | 082 full_draft_v1 |
| 主产物 | 082_full_draft_v1/outputs/082_draft_v1.pdf |
| 对齐用 Markdown | 082_full_draft_v1/outputs/082_draft_v1.md |
| 字符数 | 3410 |
| SHA-256 | 753670b80951c7e106c588b33834d0e86d1611b09ec86094e54b288794a4862e |
| 摘要/引言数字 | 1 个 |
| 在上游命中 | 0 个 |
| 未命中数字 | 0.83 |


| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 083_input | selftest_inputs/083_input.json | SYNTHETIC_SELFTEST | b19bd62d4bfac9b08c5310f170a669991e4acbb847a1e858b4276cf0c9dd495c |
| 083_author_notes | selftest_inputs/083_author_notes.json | SYNTHETIC_SELFTEST | f31c512f42a41efbf8e56ec936b82baf93138b6854f3ab67e423cc544634f98c |
| upstream_082 | 082_full_draft_v1/outputs/082_draft_v1.pdf | UPSTREAM_STEP_082 | b2c875caccf57f59a8807901e0ea8859cb67dcff8f920e5e1a85a0337f21fdaa |


## 7. 作者确认清单（程序不能代替署名确认）

状态：待作者确认。以下条目由本次实测结果推导：

- [ ] 复核 1 项提示项（角色判定/引用标记/上游数字）
- [ ] 逐句确认摘要四要素的措辞与数值均由作者认可
- [ ] 确认引言三段（重要性/局限/贡献）与目标期刊结构要求一致
- [ ] 确认已有工作的引用编号与参考文献表一致
- [ ] 作者附注：核对关键词与目标期刊的字数上限是否一致
- [ ] 作者附注：确认贡献条目与结果表逐条对应
- 附注提供者：合成自检作者（非真实署名）

## 8. 复现命令

```bash
python -m research_agent run 083 --selftest
python 083_abstract_intro/s083_abstract_intro.py --self-test
```
