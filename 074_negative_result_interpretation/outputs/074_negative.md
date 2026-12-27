# 步骤 074 · negative_result_interpretation · 阴性结果原因解释

> 本文由程序依据本次真实计算渲染；所有数值来自 074_input.json 与内联数值内核，不手写研究结论，不把阴性改写为阳性。

## 1. 规格与验收标准

| 字段 | 值 |
|---|---|
| 职责 | 解释阴性结果可能原因 |
| 输入 | 070 + 030 |
| 输出 | 阴性结果解释 |
| 主产物 | 074_negative.md |
| 验收标准 | 三选一及以上（假设错/功效不足/方法不灵敏）有依据；不粉饰 |
| 数据来源 | SYNTHETIC_SELFTEST |
| 分析标识 | selfcheck-074-negative-interpretation |

## 2. 判定口径与阈值

判定口径：先由区间反推标准误并复算双侧概率与功效，再对三条候选原因分别给出数值依据；方法不灵敏或功效不足成立时，禁止把阴性读数升级为假设层面的证据；所有概率值低于 alpha 的检验保持阴性归类，不改写为阳性或倾向性表述。

| 参数 | 取值 |
|---|---|
| alpha | 0.05 |
| ci_exclusion_margin | 0 |
| consistency_tolerance | 0.03 |
| direction_epsilon | 1e-09 |
| max_assay_resolution_ratio | 1 |
| min_dynamic_range_coverage | 0.9 |
| min_positive_control_rate | 0.8 |
| min_reliability | 0.7 |
| min_supported_causes | 1 |
| power_tolerance | 0.02 |
| sesoi_default | 0.5 |
| small_effect_bound | 0.2 |
| target_power | 0.8 |


三类原因编号：HYPOTHESIS_NOT_SUPPORTED=假设本身错误（所假设的效应缺乏支持）、INSUFFICIENT_POWER=统计功效不足、METHOD_INSENSITIVE=方法不灵敏。

## 3. 内部一致性复算

由区间半宽反推标准误并回算双侧概率；由关注效应与实际样本量回算功效与所需样本量。冲突逐项列出，不改写研究材料。

| 检验 | 回算概率 | 概率差 | 一致 | 回算功效 | 功效差 | 一致 | 所需每组样本量 | 一致 | 整体一致 |
|---|---|---|---|---|---|---|---|---|---|
| T1 | 0.700751 | 0.000751 | 是 | 0.998817 | 0 | 是 | 63 | 是 | 是 |
| T2 | 0.170071 | 7.1e-05 | 是 | 0.352409 | 0 | 是 | 63 | 是 | 是 |
| T3 | 0.609533 | 0.000467 | 是 | 0.997311 | 0 | 是 | 63 | 是 | 是 |
| T4 | 0.279758 | 0.000242 | 是 | 0.423794 | 0 | 是 | 63 | 是 | 是 |

## 4. 三原因数值证据逐检验判定

supported=有 表示该原因具备可复核的数值依据；未达阈值时一律记为无，不因文字上「讲得通」而置真。方法不灵敏或功效不足成立时，假设层面的解释被门控关闭。

| 检验 | 原因编号 | 有数值依据 | 数值依据 | 证据引用 |
|---|---|---|---|---|
| T1 | HYPOTHESIS_NOT_SUPPORTED | 有 | 功效 0.998817 >= 目标 0.8（容差 0.02）；实际每组样本量 200 >= 所需 63；区间 [-0.123, 0.183] 排除 [-0.5, 0.5] = True；观测效应绝对值 0.03 <= 小效应界 0.2；方法门控通过=True；功效门控通过=True | 070:T1:p_value_effect_ci_n；030:T1:power_required_n_sesoi；074_input:method_profiles:T1:instrument-A |
| T1 | INSUFFICIENT_POWER | 无 | 功效 0.998817 与目标 0.8（容差 0.02）；实际每组样本量 200 与所需每组样本量 63；区间 [-0.123, 0.183] 覆盖零=True 且覆盖关注效应=False | 070:T1:p_value_effect_ci_n；030:T1:power_required_n_observed_n_sesoi |
| T1 | METHOD_INSENSITIVE | 无 | — | 074_input:method_profiles:T1:instrument-A；030:T1:sesoi |
| T2 | HYPOTHESIS_NOT_SUPPORTED | 无 | 功效 0.352409 >= 目标 0.8（容差 0.02）；实际每组样本量 20 >= 所需 63；区间 [-0.15, 0.85] 排除 [-0.5, 0.5] = False；观测效应绝对值 0.35 <= 小效应界 0.2；方法门控通过=True；功效门控通过=False | 070:T2:p_value_effect_ci_n；030:T2:power_required_n_sesoi；074_input:method_profiles:T2:instrument-B |
| T2 | INSUFFICIENT_POWER | 有 | 功效 0.352409 与目标 0.8（容差 0.02）；实际每组样本量 20 与所需每组样本量 63；区间 [-0.15, 0.85] 覆盖零=True 且覆盖关注效应=True | 070:T2:p_value_effect_ci_n；030:T2:power_required_n_observed_n_sesoi |
| T2 | METHOD_INSENSITIVE | 无 | — | 074_input:method_profiles:T2:instrument-B；030:T2:sesoi |
| T3 | HYPOTHESIS_NOT_SUPPORTED | 无 | 功效 0.997311 >= 目标 0.8（容差 0.02）；实际每组样本量 180 >= 所需 63；区间 [-0.227, 0.387] 排除 [-0.5, 0.5] = True；观测效应绝对值 0.08 <= 小效应界 0.2；方法门控通过=False；功效门控通过=True | 070:T3:p_value_effect_ci_n；030:T3:power_required_n_sesoi；074_input:method_profiles:T3:instrument-C |
| T3 | INSUFFICIENT_POWER | 无 | 功效 0.997311 与目标 0.8（容差 0.02）；实际每组样本量 180 与所需每组样本量 63；区间 [-0.227, 0.387] 覆盖零=True 且覆盖关注效应=False | 070:T3:p_value_effect_ci_n；030:T3:power_required_n_observed_n_sesoi |
| T3 | METHOD_INSENSITIVE | 有 | 阳性对照检出率 0.55 < 阈值 0.8；信度 0.62 < 阈值 0.7；动态范围覆盖 0.7 < 阈值 0.9；分辨力效应 0.8 / 关注效应 0.5 = 1.6 > 阈值 1 | 074_input:method_profiles:T3:instrument-C；030:T3:sesoi |
| T4 | HYPOTHESIS_NOT_SUPPORTED | 无 | 功效 0.423794 >= 目标 0.8（容差 0.02）；实际每组样本量 25 >= 所需 63；区间 [-0.244, 0.844] 排除 [-0.5, 0.5] = False；观测效应绝对值 0.3 <= 小效应界 0.2；方法门控通过=False；功效门控通过=False | 070:T4:p_value_effect_ci_n；030:T4:power_required_n_sesoi；074_input:method_profiles:T4:instrument-D |
| T4 | INSUFFICIENT_POWER | 有 | 功效 0.423794 与目标 0.8（容差 0.02）；实际每组样本量 25 与所需每组样本量 63；区间 [-0.244, 0.844] 覆盖零=True 且覆盖关注效应=True | 070:T4:p_value_effect_ci_n；030:T4:power_required_n_observed_n_sesoi |
| T4 | METHOD_INSENSITIVE | 有 | 阳性对照检出率 0.6 < 阈值 0.8；信度 0.65 < 阈值 0.7；动态范围覆盖 0.88 < 阈值 0.9 | 074_input:method_profiles:T4:instrument-D；030:T4:sesoi |

## 5. 不粉饰审计（表述降级）

对待审表述只做语言层面的风险标记与降级理由，不替作者改写正文。

| 表述 | 检验 | 风险等级 | 风险标记 | 降级理由 | 可原样采用 |
|---|---|---|---|---|---|
| S1 | T1 | high | absolute_negative、overreads_small_effect | 区间 [-0.123, 0.183] 未穷尽全部效应，绝对化措辞不成立：完全无效、被证伪；区间虽排除关注效应，但点估计 0.03 附近的小效应仍在区间内，不可作绝对否定 | 否 |
| S2 | T2 | high | positive_spin_on_negative | 双侧概率 0.17 不低于 alpha 0.05，却出现倾向性措辞：接近显著、改善趋势 | 否 |
| S3 | T3 | high | absolute_negative、ignores_method_limitation | 区间 [-0.227, 0.387] 未穷尽全部效应，绝对化措辞不成立：不成立；方法灵敏度存在未达标指标，含否定含义但未交代方法局限 | 否 |
| S4 | T4 | medium | overstated_certainty | 确定性措辞超出检验可支持范围：证明 | 否 |

## 6. 中性解释文本（区分证据不支持与表述过强）

### T1 · 判定档位：证据不支持所关注的效应水平

检验 T1 采用 paired_t，双侧概率为 0.7，alpha 为 0.05，标准化效应量为 0.03，区间为 [-0.123, 0.183]，每组样本量为 200。功效分析给出功效 0.998817，达到目标功效所需每组样本量为 63，所关注效应水平为 0.5。判定档位：证据不支持所关注的效应水平。在方法灵敏度指标达标、功效达到目标且区间排除所关注效应水平的前提下，「效应达到实际关注水平」这一命题未获本数据支持；区间内的微小效应仍不能被排除，故不采用绝对否定措辞。

有数值依据的原因：HYPOTHESIS_NOT_SUPPORTED

### T2 · 判定档位：现有数据不足以判定

检验 T2 采用 paired_t，双侧概率为 0.17，alpha 为 0.05，标准化效应量为 0.35，区间为 [-0.15, 0.85]，每组样本量为 20。功效分析给出功效 0.352409，达到目标功效所需每组样本量为 63，所关注效应水平为 0.5。判定档位：现有数据不足以判定。当前功效低于目标水平且区间同时覆盖零与关注效应水平，本数据不足以在「无效应」与「有实际意义效应」之间作出区分；如需判定，应先补足样本量。

有数值依据的原因：INSUFFICIENT_POWER

### T3 · 判定档位：方法灵敏度不足，读数不可据以判定假设

检验 T3 采用 mcnemar_derived，双侧概率为 0.61，alpha 为 0.05，标准化效应量为 0.08，区间为 [-0.227, 0.387]，每组样本量为 180。功效分析给出功效 0.997311，达到目标功效所需每组样本量为 63，所关注效应水平为 0.5。判定档位：方法灵敏度不足，读数不可据以判定假设。方法灵敏度画像中至少一项指标未达方法学阈值，当前阴性读数只能说明该测量链路未检出信号，不足以支撑假设层面的判断。

有数值依据的原因：METHOD_INSENSITIVE

### T4 · 判定档位：方法灵敏度不足，读数不可据以判定假设

检验 T4 采用 wilcoxon_derived，双侧概率为 0.28，alpha 为 0.05，标准化效应量为 0.3，区间为 [-0.244, 0.844]，每组样本量为 25。功效分析给出功效 0.423794，达到目标功效所需每组样本量为 63，所关注效应水平为 0.5。判定档位：方法灵敏度不足，读数不可据以判定假设。当前功效低于目标水平且区间同时覆盖零与关注效应水平，本数据不足以在「无效应」与「有实际意义效应」之间作出区分；如需判定，应先补足样本量。方法灵敏度画像中至少一项指标未达方法学阈值，当前阴性读数只能说明该测量链路未检出信号，不足以支撑假设层面的判断。

有数值依据的原因：INSUFFICIENT_POWER、METHOD_INSENSITIVE

## 7. 逐检验哈希链与可复核性

| 字段 | 值 |
|---|---|
| 链头 | 3d2df3e12d7bd04bf83a891b71dd3a1678fac88235da6392d28c250bcf64d805 |
| 链尾 | dcb8647457c03d24018b3a82f7741744bf02a0e832f413da011af983ff7c3225 |
| 链长 | 4 |
| 链校验 | 一致 |

## 8. 可选上游交叉引用

| 步骤号 | 产物可用 | 纳入分析 | 原因 | 内容形态 |
|---|---|---|---|---|
| 70 | 是 | 是 | upstream_artifact_present | json |
| 30 | 是 | 是 | upstream_artifact_present | text |
| 77 | 否 | 否 | future_or_self_step_cannot_be_upstream | — |


上游缺失不作失败；未来步骤不可作为上游，如实记录不可用状态

## 9. 数据血缘与产物清单

| 输入 | 来源 | 路径 | SHA-256(前16位) |
|---|---|---|---|
| 074_input | SYNTHETIC_SELFTEST | selftest_inputs/074_input.json | 51e7cd8067f3ad71… |
| upstream_070 | UPSTREAM_STEP_070 | 070_hypothesis_testing/outputs/070_tests.json | 6f884ef8adb48b13… |
| upstream_030 | UPSTREAM_STEP_030 | 030_power_analysis/outputs/030_power.md | e8d960b3ed455e83… |


- 检验数：4；不同原因覆盖数：3。
- 原因覆盖：{"HYPOTHESIS_NOT_SUPPORTED":1,"INSUFFICIENT_POWER":2,"METHOD_INSENSITIVE":2}。

## 10. 声明

- 本解释只陈述数值事实与证据边界，不代替研究者撰写讨论章节。
- 自检材料明确标注 SYNTHETIC，其产物不是科研证据。
- 表述审计只标记语言风险，是否修改由作者与人工复核决定。
