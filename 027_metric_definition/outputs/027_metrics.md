# 027 指标定义与计算公式记录

- 项目：手性比例与方向对胶黏剂粘接强度的影响（027 指标字典：主指标预注册冻结）
- 生成时间（UTC）：2026-12-27T05:01:03+00:00
- 数据来源：RESEARCHER_INPUT
- 变量表来源：LOCAL_REGISTRY_FALLBACK（上游可用：否）
- 预注册协议：PREREG-027-CHIRAL-ADHESION-01
- 预注册声明时间：2026-11-18T00:00:00+00:00
- 主指标（预先声明）：M01
- 当前主指标：M01
- 结果时间戳数量：3
- 复算容差：1e-09
- 数据声明：非合成材料，但不是新采集的实验数据：本指标字典由研究者（research_agent 代执行）依据本课题 026 变量操作化的主指标 V04（搭接剪切粘接强度）与次指标 V05（界面断裂能）定义，把「同手性/方向对粘接强度的影响」转化为四个预先冻结的比值型指标。公式引用的 ASCII 短变量（tau_homo/tau_rac/tau_0/tau_90/G_homo/G_rac）分别对应 026 的中文变量，已在 variables[].description 逐条注明；samples 是为验证公式可求值而提供的已知代入值，不是实验观测结果；result_timestamps 是声明冻结之后的结果时间占位，仅用于机器验证「先声明后结果」的时序。approval 为研究者自审式预注册记录，approver 如实写明非导师本人，不构成真实伦理委员会或导师审批。血缘说明：本步承接 026（RESEARCHER_INPUT），不引用与本课题无关的 007 RAG 假设产物。

> 本文件由程序渲染。指标名称、公式、代入值、预注册声明与审批记录均来自输入材料；程序只做解析、白名单求值、指纹冻结与验收，不代写研究判断。自检合成材料的产物不是科研证据。

> 原始验收标准：每个指标有公式；主指标唯一且预先声明（防事后换指标）

## 1. 指标字典

### M01 · 手性粘附增益比

| 字段 | 值 |
|---|---|
| 指标 ID | M01 |
| 名称 | 手性粘附增益比 |
| 公式 | `tau_homo/tau_rac` |
| 规范化公式 | `tau_homo/tau_rac` |
| 变量引用 | tau_homo, tau_rac |
| 单位 | ratio |
| 期望量纲 | dimensionless |
| 方向 | higher_is_better（越大越好） |
| 主次标记 | primary |
| 版本 | 1.0 |
| 预先声明时间戳 | 2026-11-18T00:00:00+00:00 |
| 取值范围 | [0.0, 100.0] |
| 目标边界 | range_max |
| 定义指纹 | f754590e834ccaf44175918f9221b8c9c8f4e356306d4f444621a70414323516 |
| 备注 | 主指标：回应 022 指标错配伪矛盾，在同一搭接剪切指标下比较同手性/外消旋 |

**已知代入值与参考值复算**：

| 样本 | 代入值 | 程序复算 | 参考值 | 绝对误差 | 是否一致 |
|---|---|---|---|---|---|
| M01-S1 | {"tau_homo": 3.0, "tau_rac": 1.5} | 2 | 2 | 0 | 是 |
| M01-S2 | {"tau_homo": 4.4, "tau_rac": 2.0} | 2.2 | 2.2 | 0 | 是 |

### M02 · 取向各向异性比

| 字段 | 值 |
|---|---|
| 指标 ID | M02 |
| 名称 | 取向各向异性比 |
| 公式 | `tau_0/tau_90` |
| 规范化公式 | `tau_0/tau_90` |
| 变量引用 | tau_0, tau_90 |
| 单位 | ratio |
| 期望量纲 | dimensionless |
| 方向 | higher_is_better（越大越好） |
| 主次标记 | secondary |
| 版本 | 1.0 |
| 预先声明时间戳 | 2026-11-18T00:00:00+00:00 |
| 取值范围 | [0.0, 100.0] |
| 目标边界 | range_max |
| 定义指纹 | 811f58e6fd8192b54b0ad7e10b52619c44068a9ffda5804a91220b00fe822483 |
| 备注 | 次指标：0°/90° 取向在同一剪切指标下的各向异性比 |

**已知代入值与参考值复算**：

| 样本 | 代入值 | 程序复算 | 参考值 | 绝对误差 | 是否一致 |
|---|---|---|---|---|---|
| M02-S1 | {"tau_0": 2.4, "tau_90": 1.0} | 2.4 | 2.4 | 0 | 是 |
| M02-S2 | {"tau_0": 3.6, "tau_90": 1.2} | 3 | 3 | 0 | 是 |

### M03 · 界面断裂能增益比

| 字段 | 值 |
|---|---|
| 指标 ID | M03 |
| 名称 | 界面断裂能增益比 |
| 公式 | `G_homo/G_rac` |
| 规范化公式 | `G_homo/G_rac` |
| 变量引用 | G_homo, G_rac |
| 单位 | ratio |
| 期望量纲 | dimensionless |
| 方向 | higher_is_better（越大越好） |
| 主次标记 | secondary |
| 版本 | 1.0 |
| 预先声明时间戳 | 2026-11-18T00:00:00+00:00 |
| 取值范围 | [0.0, 100.0] |
| 目标边界 | range_max |
| 定义指纹 | 06ee6018ff084468fde9f93d7fb140e42c03d338543701564a3a004ee56a256b |
| 备注 | 次指标：界面断裂能口径的增益比，检验主指标选择的敏感性 |

**已知代入值与参考值复算**：

| 样本 | 代入值 | 程序复算 | 参考值 | 绝对误差 | 是否一致 |
|---|---|---|---|---|---|
| M03-S1 | {"G_homo": 8.0, "G_rac": 4.0} | 2 | 2 | 0 | 是 |
| M03-S2 | {"G_homo": 10.0, "G_rac": 4.0} | 2.5 | 2.5 | 0 | 是 |

### M04 · 外消旋相对同手性强度比

| 字段 | 值 |
|---|---|
| 指标 ID | M04 |
| 名称 | 外消旋相对同手性强度比 |
| 公式 | `tau_rac/tau_homo` |
| 规范化公式 | `tau_rac/tau_homo` |
| 变量引用 | tau_rac, tau_homo |
| 单位 | ratio |
| 期望量纲 | dimensionless |
| 方向 | lower_is_better（越小越好） |
| 主次标记 | secondary |
| 版本 | 1.0 |
| 预先声明时间戳 | 2026-11-18T00:00:00+00:00 |
| 取值范围 | [0.0, 100.0] |
| 目标边界 | range_min |
| 定义指纹 | d8a89c8168ea417538870f941e6d592669b0c07f657a1e95d979ff6da3c3de4a |
| 备注 | 次指标：M01 的倒数口径，越小越好；用于核对解读方向一致性 |

**已知代入值与参考值复算**：

| 样本 | 代入值 | 程序复算 | 参考值 | 绝对误差 | 是否一致 |
|---|---|---|---|---|---|
| M04-S1 | {"tau_homo": 3.0, "tau_rac": 1.5} | 0.5 | 0.5 | 0 | 是 |
| M04-S2 | {"tau_homo": 4.0, "tau_rac": 1.0} | 0.25 | 0.25 | 0 | 是 |

## 2. 主指标唯一性与预先声明

| 项目 | 值 |
|---|---|
| 当前 primary 数量 | 1 |
| 当前 primary 列表 | M01 |
| 声明主指标 | M01 |
| 唯一性通过 | 是 |
| 声明时间 | 2026-11-18T00:00:00+00:00 |
| 最早结果时间 | 2026-12-01T09:00:00+00:00 |
| 结果时间戳数量 | 3 |
| 预先声明成立 | 是 |

## 3. 内容指纹冻结与事后变更检测

| 项目 | 值 |
|---|---|
| 注册归档指纹 | 42955d683b9c03ca1003d9903c63b5560c076f6f242d227eb3a018f3d75ce084 |
| 冻结快照复算指纹 | 42955d683b9c03ca1003d9903c63b5560c076f6f242d227eb3a018f3d75ce084 |
| 当前定义复算指纹 | 42955d683b9c03ca1003d9903c63b5560c076f6f242d227eb3a018f3d75ce084 |
| 冻结指标数 | 4 |
| 当前指标数 | 4 |
| 声明主指标 | M01 |
| 当前主指标 | M01 |
| 事后变更条数 | 0 |
| 冻结一致（未换指标） | 是 |

逐指标定义字段比对未发现差异。

## 4. 量纲与方向一致性

| 指标 | 公式推导量纲 | 声明量纲 | 一致 | 方向 | 解读 | 目标边界 |
|---|---|---|---|---|---|---|
| M01 | dimensionless | dimensionless | 是 | higher_is_better | 越大越好 | range_max |
| M02 | dimensionless | dimensionless | 是 | higher_is_better | 越大越好 | range_max |
| M03 | dimensionless | dimensionless | 是 | higher_is_better | 越大越好 | range_max |
| M04 | dimensionless | dimensionless | 是 | lower_is_better | 越小越好 | range_min |

## 5. 公式代入复算汇总

| 指标 | 样本 | 程序复算 | 参考值 | 绝对误差 | 是否一致 | 错误 |
|---|---|---|---|---|---|---|
| M01 | M01-S1 | 2 | 2 | 0 | 是 | （无） |
| M01 | M01-S2 | 2.2 | 2.2 | 0 | 是 | （无） |
| M02 | M02-S1 | 2.4 | 2.4 | 0 | 是 | （无） |
| M02 | M02-S2 | 3 | 3 | 0 | 是 | （无） |
| M03 | M03-S1 | 2 | 2 | 0 | 是 | （无） |
| M03 | M03-S2 | 2.5 | 2.5 | 0 | 是 | （无） |
| M04 | M04-S1 | 0.5 | 0.5 | 0 | 是 | （无） |
| M04 | M04-S2 | 0.25 | 0.25 | 0 | 是 | （无） |

## 6. 公式安全与除零探针

| 探针 | 公式 | 预期异常 | 已拦截 | 实际异常 | 说明 |
|---|---|---|---|---|---|
| P01 | `(tau_homo+tau_rac)/(tau_90-tau_90)` | division_by_zero | 是 | FormulaDivisionByZero | 分母恒为零应被拦截 |
| P02 | `tau_homo.__class__` | security | 是 | FormulaSecurityError | 属性访问字符不在白名单 |
| P03 | `tau_homo+tau_rac;t` | security | 是 | FormulaSecurityError | 分号不在白名单 |
| P04 | `(tau_homo+tau_rac` | syntax | 是 | FormulaSyntaxError | 括号不匹配应判语法错误 |

## 7. 公式等价归一化与去重

| 指标 | 规范化公式 | 规范化指纹 |
|---|---|---|
| M01 | `tau_homo/tau_rac` | 23bdf300fa8592563fa38dd0343b909c35347bb904393e972b883796c841c370 |
| M02 | `tau_0/tau_90` | f1d33ad767b2b6c9e2262a4c4aed2aebc6ebde1eb3fc43614dc3502a3d7acc96 |
| M03 | `G_homo/G_rac` | 3d84b6da1a263e1cde5d85a34e36d36a61f12bf0f9a132537396065f49cdb3fe |
| M04 | `tau_rac/tau_homo` | 15fadac15df4aab6ea6bbbb5f0d6caec04d40174c5aa6dc2b2f653238687f659 |

- 规范化幂等：是
- 等价分组数：4；重复定义组数：0

## 8. 变量表来源与逐条校验问题

| 项目 | 值 |
|---|---|
| 来源标签 | LOCAL_REGISTRY_FALLBACK |
| 上游变量数 | 0 |
| 本地变量数 | 8 |
| 可用变量数 | 8 |
| 本地有而上游缺 | （无） |
| 来源说明 | 上游 026 变量表产物不存在或不可解析，无法与上游交叉核验；改用本步输入自带变量表完成公式变量引用校验（如实记录，不编造上游） |

无校验问题。

## 9. 人工审批记录（requires_human）

| 字段 | 值 |
|---|---|
| 审批人 | 研究者自审（research_agent 代执行，非导师本人） |
| 方式 | 书面 |
| 审批时间 | 2026-11-18T01:00:00+00:00 |
| 佐证引用 | inputs/027_input.json#declaration.frozen_metrics（自审式预注册记录，非真实伦理/导师审批） |
| 意见 | 确认主指标 M01 与逐指标定义在声明的结果时间之前已冻结；本次审批为研究者自审记录，不构成导师或伦理委员会审批。 |
| 覆盖指标 | M01, M02, M03, M04 |
| 记录校验问题数 | 0 |

## 10. 验收标准程序化断言

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_metric_has_parseable_formula | 是 | 4/4 个指标有公式且可解析出变量 | 027_metrics.csv |
| formula_variables_in_registry | 是 | 变量引用问题 0 条；可用变量表来源 LOCAL_REGISTRY_FALLBACK，变量数 8 | 027_verification.json |
| primary_metric_exactly_one | 是 | primary 数量 1：['M01'] | 027_metrics.json |
| primary_matches_preregistration | 是 | 当前主指标 ['M01']，声明主指标 M01 | 027_freeze.json |
| predeclaration_before_all_results | 是 | 预先声明成立 True，结果时间戳 3 个 | 027_verification.json |
| frozen_fingerprint_equals_current | 是 | 冻结 42955d683b9c / 当前 42955d683b9c | 027_freeze.json |
| recorded_fingerprint_equals_frozen | 是 | 归档 42955d683b9c / 冻结复算 42955d683b9c | 027_freeze.json |
| no_posthoc_definition_changes | 是 | 事后变更 0 处，冻结/当前指标数 4/4 | 027_freeze.json |
| all_evaluations_match_reference | 是 | 8/8 组代入值与参考值一致 | 027_evaluations.csv |
| security_probes_all_intercepted | 是 | 4/4 条安全/除零探针按预期拦截 | 027_formula_probes.csv |
| dimension_consistency_all_metrics | 是 | 量纲不一致 0 条 | 027_verification.json |
| direction_enum_all_valid | 是 | 4/4 个指标方向合法 | 027_verification.json |
| formula_normalization_idempotent | 是 | 规范化幂等 True | 027_verification.json |
| no_duplicate_metric_definitions | 是 | 等价重复组 0，分组数 4 | 027_verification.json |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 | 027_metrics.json |
| metric_csv_row_count_matches | 是 | CSV 行数 4 应等于指标数 4 | 027_metrics.csv |
| evaluation_csv_row_count_matches | 是 | CSV 行数 8 应等于复算记录数 8 | 027_evaluations.csv |
| markdown_lists_all_metrics | 是 | Markdown 报告包含全部指标 ID | 027_metrics.md |
| markdown_names_primary_metric | 是 | Markdown 报告明确写出预先声明的主指标 | 027_metrics.md |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准便于人工复核 | 027_metrics.md |
| report_declares_data_origin | 是 | 报告声明数据来源 RESEARCHER_INPUT | 027_metrics.md |
| report_declares_variable_source | 是 | 报告声明变量表来源 LOCAL_REGISTRY_FALLBACK | 027_metrics.md |
| approval_record_complete | 是 | 人工审批记录校验问题 0 条 | 027_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 100/100 通过 | 027_self_test.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 027_verification.json |

## 11. 口径说明

- 公式仅允许 `+ - * / ( )`、数字与变量引用；不使用 `eval`，未知构造一律拒绝并在探针中复核。
- 内容指纹对定义性字段复算，归档指纹校验冻结快照本身；冻结与当前指纹比对用于发现事后更换主指标或改写公式。
- 上游 026 变量表缺失时不阻塞、不编造，改用本步变量表完成公式变量引用校验，并在上方如实写出来源层级。
- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料；其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只校验审批记录的完整性与时序，不代替人对预注册声明做批准；进度账本由框架推进到「待验证」，「已完成」须人工确认。
