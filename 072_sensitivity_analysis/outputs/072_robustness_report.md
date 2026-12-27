# 步骤 072 · sensitivity_analysis · 稳健性报告

> 本文由程序依据本次真实计算结果渲染，不手写研究结论；数值全部来自评估集与冻结声明。

## 1. 规格与验收标准

| 字段 | 值 |
|---|---|
| 职责 | 换评估口径/子集，检验结论稳健性 |
| 输入 | 070 |
| 输出 | 稳健性报告 |
| 主产物 | 072_robustness.json |
| 验收标准 | 变体预先声明；robustness 量化；<1.0 时必须进局限性 |
| 数据来源 | SYNTHETIC_SELFTEST |

## 2. 口径与阈值（判定口径成文）

口径与判定（本段文字与阈值同写入主产物，供人工复核）：

1) 评估集：每条观测由基线值 baseline 与处理值 treatment 构成，逐样本差值 delta = treatment - baseline；主指标为按变体口径聚合后的 delta 综合值 effect。聚合口径含算术均值 mean、中位数 median、对称截尾均值 trimmed_mean、加权均值 weighted_mean，以及对固定种子 bootstrap 重采样均值的估计。

2) 变体预先声明：每个变体含唯一 id、单一变更维度、取值、声明时间；声明时间必须严格早于运行时间戳；声明内容计算冻结 SHA-256 指纹，整份清单再生成一个清单指纹作为哈希链链头；运行期守卫仅放行清单内变体，任何未声明变体立即拦截。

3) 三条件结论：方向 direction 由 sign(effect) 以 direction_epsilon 判定为正、负或零；显著性 significant 由配对 t 双侧检验，概率值低于 alpha 判为真，样本不足或方差退化时如实标注不可判定；阈值达标 threshold_met 由 |effect| 不低于 practical_threshold 判定。

4) 结论保持：变体的三条件与主实验重算得到的三条件逐项一致才算保持；任一条件不一致即记入结论翻转清单，并列出不一致的条件名。

5) robustness 量化：定义为保持主结论的变体数除以变体总数；同时报告主指标极差、总体标准差、变异系数（均值近零时记为不可定义）、与主实验指标偏离最大的最坏变体。目标阈值为 robustness_target，当 robustness 低于该目标时，必须为每个失败或翻转变体生成局限性议程条目并逐条核对覆盖；达到目标时如实标注无需新增条目。

6) 可复核：逐变体记录以 SHA-256 串成哈希链，另用底层内核独立第二遍重算指标与三条件并比对，全部一致才算可复核。



| 阈值项 | 取值 |
|---|---|
| alpha | 0.05 |
| practical_threshold | 1 |
| robustness_target | 1 |
| direction_epsilon | 1e-09 |
| trim_fraction | 0.1 |
| bootstrap_replications | 400 |
| min_samples_for_significance | 2 |

## 3. 变体预先声明（冻结清单）

| 变体 ID | 变更维度 | 取值 | 声明时间(UTC) | 冻结指纹(前16位) |
|---|---|---|---|---|
| V01 | metric | mean | 2026-11-14T08:00:00+00:00 | d784014658ab26b9… |
| V02 | metric | median | 2026-11-14T08:05:00+00:00 | 5ab0807ac826f2cd… |
| V03 | subset | stratum:A | 2026-11-14T08:10:00+00:00 | 17c4e04ec41e31b9… |
| V04 | subset | stratum:B | 2026-11-14T08:15:00+00:00 | c18185c527883b52… |
| V05 | perturbation | scale:0.2 | 2026-11-14T08:20:00+00:00 | 14957f6e7fac6a9c… |
| V06 | seed | seed:7777 | 2026-11-14T08:25:00+00:00 | 75dadb86a343a983… |


| 字段 | 值 |
|---|---|
| 清单指纹 | 943d85c2f015f495e442b4c72c6f30dfec835bf0d86e5444dd16f341243df363 |
| 冻结时间 | 2026-11-15T09:00:00+00:00 |
| 运行时间戳 | 2026-11-15T09:00:00+00:00 |
| 指纹重算一致 | 是 |
| 声明条数 | 6 |
| 策略 | declared_before_run_timestamp;sha256_frozen |

## 4. 主实验重算与声明核对

| 条件 | 输入声明 | 重算值 | 一致 |
|---|---|---|---|
| direction | + | + | 是 |
| significant | False | False | 是 |
| threshold_met | True | True | 是 |


| 字段 | 值 |
|---|---|
| 主实验主指标 | 2.75 |
| 方向 | + |
| 双侧概率 | 0.21107 |
| 样本数 | 8 |

## 5. 逐变体确定性运行结果

| 变体 | 维度 | 取值 | 主指标 | 方向 | 显著 | 达标 | 双侧概率 | 样本数 | 结论 | 不一致条件 |
|---|---|---|---|---|---|---|---|---|---|---|
| V01 | metric | mean | 2.75 | + | 否 | 是 | 0.21107 | 8 | 保持 | — |
| V02 | metric | median | 6 | + | 否 | 是 | 0.21107 | 8 | 保持 | — |
| V03 | subset | stratum:A | 6.8 | + | 是 | 是 | 5.4e-05 | 5 | 翻转 | significant |
| V04 | subset | stratum:B | -4 | - | 是 | 是 | 0.020204 | 3 | 翻转 | direction,significant |
| V05 | perturbation | scale:0.2 | 0.55 | + | 否 | 否 | 0.21107 | 8 | 翻转 | threshold_met |
| V06 | seed | seed:7777 | 2.66781 | + | 否 | 是 | 0.21107 | 8 | 保持 | — |

## 6. robustness 量化

定义：保持主结论的变体数 / 变体总数；低于目标阈值时触发局限性议程闭环。

| 量化项 | 值 |
|---|---|
| 变体总数 | 6 |
| 保持主结论变体数 | 3 |
| robustness | 0.5 |
| 主指标均值 | 2.4613 |
| 主指标最小 | -4 |
| 主指标最大 | 6.8 |
| 指标极差 | 10.8 |
| 指标标准差 | 3.57944 |
| 变异系数 | 1.45429 |
| 最坏变体 | V04 |
| 最坏偏离 | 6.75 |
| 结论翻转清单 | V03,V04,V05 |

## 7. 结论翻转清单

- V03（subset=stratum:A）：不一致条件 significant；主指标 6.8。
- V04（subset=stratum:B）：不一致条件 direction,significant；主指标 -4.0。
- V05（perturbation=scale:0.2）：不一致条件 threshold_met；主指标 0.55。

## 8. 局限性议程表与闭环核对

| 条目 | 变体 | 维度 | 取值 | 不一致条件 | robustness | 状态 | 证据文件 |
|---|---|---|---|---|---|---|---|
| LIM-001 | V03 | subset | stratum:A | significant | 0.5 | open_for_writeup | 072_variants.jsonl |
| LIM-002 | V04 | subset | stratum:B | direction,significant | 0.5 | open_for_writeup | 072_variants.jsonl |
| LIM-003 | V05 | perturbation | scale:0.2 | threshold_met | 0.5 | open_for_writeup | 072_variants.jsonl |


| 闭环核对字段 | 值 |
|---|---|
| required | 是 |
| expected_entries | 3 |
| actual_entries | 3 |
| missing | 无 |
| duplicates | 无 |
| field_ok | 是 |
| coverage_ok | 是 |


- LIM-001 · V03：变体 V03（维度 subset，取值 stratum:A）在条件 significant 上与主实验结论不一致；建议于讨论章节局限性部分披露该评估口径及其主指标观测值，由 discussion-chapter-owner 复核后闭环。
- LIM-002 · V04：变体 V04（维度 subset，取值 stratum:B）在条件 direction、significant 上与主实验结论不一致；建议于讨论章节局限性部分披露该评估口径及其主指标观测值，由 discussion-chapter-owner 复核后闭环。
- LIM-003 · V05：变体 V05（维度 perturbation，取值 scale:0.2）在条件 threshold_met 上与主实验结论不一致；建议于讨论章节局限性部分披露该评估口径及其主指标观测值，由 discussion-chapter-owner 复核后闭环。

## 9. 逐变体哈希链与可复核重算

| 字段 | 值 |
|---|---|
| 链头(genesis) | 943d85c2f015f495e442b4c72c6f30dfec835bf0d86e5444dd16f341243df363 |
| 链尾(head) | 8a7b71c28358465a15c4ffcd15fbf07b2b2159916d0a4776677f9b8ac15e1f09 |
| 链长 | 6 |
| 链校验一致 | 是 |
| 不一致项 | 无 |
| 独立重算条数 | 6 |
| 独立重算一致 | 是 |
| 重算不一致项 | 无 |

## 10. 可选上游交叉引用

| 步骤号 | 产物可用 | 纳入分析 | 原因 | SHA-256(前16位) |
|---|---|---|---|---|
| 61 | 是 | 是 | upstream_artifact_present | 2d5b20693b0fbbe0… |
| 67 | 是 | 是 | upstream_artifact_present | bd4a002ced97d706… |
| 77 | 否 | 否 | future_or_self_step_cannot_be_upstream | — |


上游缺失不作失败；未来步骤不可作为上游，如实记录不可用

## 11. 数据血缘与产物清单

| 输入 | 来源 | 路径 | SHA-256(前16位) |
|---|---|---|---|
| 072_input | SYNTHETIC_SELFTEST | selftest_inputs/072_input.json | 6a7786c2566f1e3c… |
| upstream_061 | UPSTREAM_STEP_061 | 061_sensitivity_study/outputs/061_sensitivity.json | 2d5b20693b0fbbe0… |
| upstream_067 | UPSTREAM_STEP_067 | 067_results_chapter/outputs/067_results_chapter.md | bd4a002ced97d706… |


## 12. 声明

- 本报告只做结构化、真实计算与验收，不代写研究结论，不把格式层面的合法性说成内容已核实。
- 局限性议程条目为待人工处理状态，由讨论章节负责人在写作阶段闭环。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据，仅用于验证代码路径真实可执行。
