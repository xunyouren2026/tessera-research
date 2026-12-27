# 步骤 046/100 · improved_implementation 实现与验收报告

> 本报告由本次真实执行结果生成；数据、指标、哈希、断言均取自落盘产物，
> 不手写研究结论，不把格式校验说成已查证。

## 1. 步骤规格（来源 steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 046/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 实现改进系统/改进方法 |
| 输入 | 044 基线 + 036 设计 |
| 输出 | 改进代码 + 与基线差异说明 |
| 产物路径 | outputs/046_improved/ |
| 验收标准 | 差异点逐条列出并对应研究问题；不允许未声明的额外改进混入 |
| 步骤文档 | SKILL.md |


## 2. 改进算法（两阶段）

FIT：固定种子分层划分 -> 平滑 IDF / TF-IDF 加权拟合 -> 类别均衡先验 -> 训练集网格搜索决策偏置。PREDICT：加权打分 -> 决策偏置 -> argmax -> 温度缩放置信，逐条输出预测。

| 指标 | 值 |
|---|---|
| 算法 | tfidf_weighted_balanced_calibrated_nb |
| 版本 | 2.0.0 |
| 样本数 | 20 |
| 训练数 | 13 |
| 测试数 | 7 |
| 正确数 | 18 |
| 正确率 | 0.9 |
| 词表大小 | 74 |
| 决策偏置 | 0 |


## 3. 差异点清单（逐条对应研究问题）

| 差异 ID | 研究问题 ID | 影响字段 | before | after |
|---|---|---|---|---|
| D1 | RQ-01 | feature_weighting | count | tfidf |
| D2 | RQ-04 | prior_mode | empirical | balanced |
| D3 | RQ-02 | calibration_mode | none | grid_search |
| D4 | RQ-03 | confidence_temperature | 1 | 0.8 |


## 4. 未声明改进检测 / 覆盖度守恒

| 项目 | 值 |
|---|---|
| 实际差异集合 | D1, D2, D3, D4 |
| 声明差异集合 | D1, D2, D3, D4 |
| 未声明改进 | 无 |
| 拦截状态 | no_undeclared_improvement |
| 悬空差异 | 无 |
| 前后 diff 不符 | 无 |
| 覆盖度 | 1 |
| 守恒 | 是 |


## 5. 确定性与独立性

| 项目 | 值 |
|---|---|
| 内部算法字节一致 | True |
| 脚本重跑字节一致 | True |
| 整体字节一致 | True |
| --verify 返回码 | 0 |
| 与 044 基线状态 | checked_zero_overlap |
| 共享哈希数 | 0 |
| 共享文件名数 | 0 |
| 非标准库依赖数 | 0 |
| 逐条复算一致 | True |


## 6. 逐条预测记录（节选）

| id | 期望 | 预测 | 正确 | 分数 | 置信 | 边际 | 划分 |
|---|---|---|---|---|---|---|---|
| S-C021-c01 | chinese_claim | chinese_claim | True | 0.999992 | 0.999992 | 9.41441 | train |
| S-C021-c02 | chinese_claim | chinese_claim | True | 0.999992 | 0.999992 | 9.41441 | train |
| S-C021-c03 | chinese_claim | chinese_claim | True | 0.5 | 0.5 | 0 | test |
| S-C021-c04 | chinese_claim | chinese_claim | True | 1 | 1 | 18.8288 | train |
| S-C021-c05 | chinese_claim | chinese_claim | True | 0.997224 | 0.997224 | 4.7072 | train |
| S-C024-Q1 | chinese_claim | chinese_claim | True | 1 | 1 | 23.536 | train |
| S-C024-C1 | chinese_claim | chinese_claim | True | 1 | 1 | 14.1216 | train |
| S-C024-C3 | chinese_claim | chinese_claim | True | 1 | 1 | 14.1216 | train |
| S-C024-X1 | chinese_claim | chinese_claim | True | 1 | 1 | 18.8288 | train |
| S-C037-3.1 | chinese_claim | chinese_claim | True | 1 | 1 | 32.9504 | train |
| S-C037-3.3 | chinese_claim | chinese_claim | True | 0.5 | 0.5 | 0 | test |
| S-C037-3.8 | chinese_claim | chinese_claim | True | 0.5 | 0.5 | 0 | test |
| S-REF-P01 | english_ref | english_ref | True | 1 | 1 | 31.6902 | train |
| S-REF-P02 | english_ref | english_ref | True | 1 | 1 | 49.2255 | train |
| S-REF-P05 | english_ref | english_ref | True | 1 | 1 | 47.9587 | train |
| S-REF-P06 | english_ref | english_ref | True | 0.999786 | 0.999786 | 6.76075 | test |
| S-REF-P07 | english_ref | english_ref | True | 1 | 1 | 30.4234 | train |
| S-REF-P08 | english_ref | english_ref | True | 0.993421 | 0.993421 | 4.01378 | test |
| S-CONTRA-E01 | chinese_claim | english_ref | False | 1 | 1 | 49.2255 | test |
| S-CONTRA-C01 | english_ref | chinese_claim | False | 0.999992 | 0.999992 | 9.41441 | test |


## 7. 验收断言逐条结果

| 断言 | 通过 | 依据 |
|---|---|---|
| improved_dir_is_directory | 是 | 目录型产物 046_improved 存在=True |
| improved_dir_has_multiple_real_files | 是 | 目录内真实文件数 18（要求 >= 3） |
| index_lists_every_file | 是 | _index.json 登记 17 个，目录实际 17 个 |
| index_sha256_recomputable | 是 | _index.json 中每个 SHA-256 均可由真实文件重算复现 |
| two_phase_records_match_input | 是 | 逐条预测记录 20 条 / 输入样本 20 条 |
| records_recomputed_from_model | 是 | 每条预测均可从落盘 model.json 独立复算得到一致结果 |
| scores_within_unit_interval | 是 | 全部逐条置信分数落在 [0,1] |
| confidence_has_real_variation | 是 | 置信分数不同取值数 7（证明真实计算） |
| differences_bound_to_real_questions | 是 | 声明差异 4 条，研究问题 4 条，绑定完整=True |
| declared_before_after_matches_param_diff | 是 | 每条声明差异的 before/after 与程序化参数 diff 一致 |
| no_undeclared_improvement | 是 | 实际差异集合全部落在声明集合内，未声明改进被显式拦截机制覆盖 |
| undeclared_detector_is_real | 是 | 未声明改进检测报告状态为无未声明改进（负例在自测中验证拦截） |
| no_orphan_or_mismatch_differences | 是 | 无悬空研究问题 ID、无前后 diff 不符、无多声明 |
| param_diff_has_four_declared_fields | 是 | 参数 diff 恰好产生 D1-D4 四个差异 |
| code_path_diff_is_real | 是 | 代码路径 diff 文本非空，新增顶层函数 9 个 |
| difference_coverage_and_conservation | 是 | 覆盖度 1.0 且声明数 = 实际数 = 覆盖数（守恒） |
| determinism_byte_identical | 是 | 内部算法两次与脚本两次运行均字节一致 |
| verify_reproduces_prediction_hash | 是 | 独立脚本 --verify 复现 predictions SHA-256 |
| baseline_zero_shared_code | 是 | 044 产物存在则文件哈希/模块依赖零交叉；缺失则如实记录 |
| program_imports_stdlib_only | 是 | 改进程序仅依赖标准库、不引用 044 基线模块 |
| standalone_program_produced_all_formats | 是 | json / csv / jsonl / md 四种格式产物齐备 |
| multi_format_row_counts_match | 是 | CSV 20 行 / JSONL 20 行 / 记录 20 条 |
| module_self_test_all_passed | 是 | 内嵌自测 92/92 通过 |
| structured_json_roundtrip | 是 | 差异记录 dataclass JSON 往返一致 |
| report_renders_all_differences | 是 | 报告逐条渲染全部差异 ID 与其研究问题 ID |


## 8. 口径说明

- 自检模式使用 selftest_inputs/ 中标注 SYNTHETIC 的合成材料，其产物不是科研结论。
- 缺输入时步骤被框架阻塞，程序不生成任何替代内容。
- 程序只把账本推进到「待验证」；「已完成」须人工确认。
- 差异清单只登记输入声明的改进，未声明的额外改进由检测环节显式拦截。
