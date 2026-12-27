# 028 condition_design · 实验条件矩阵与对照关系

> 本文件由结构化输入经确定性算法生成；条件、因子、混杂说明与样本量均来自输入材料。数据来源：RESEARCHER_INPUT。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 028/100 |
| 职责 | 设计基线/改进/人工参考等对照条件 |
| 输入 | 027 |
| 输出 | 条件矩阵（每组目的+理由） |
| 产物路径 | outputs/028_conditions.json |
| 验收标准 | 至少含阴性/基线对照；每个条件说明排除什么混杂 |
| 数据来源 | RESEARCHER_INPUT |
| 合成声明 | 非合成材料，但不是新采集的实验数据：本条件矩阵由研究者（research_agent 代执行）依据本课题 026 变量操作化、027 预注册冻结的主次指标，把『同手性/方向对粘接强度的影响』设计成一组单因子阶梯对照条件。因子名与水平值为 ASCII 短名（chirality/orientation/catechol），逐项对应 026 中文变量，已在 factors[].description 与 conditions[].purpose 中注明。每个条件的 confounder_notes 说明该组合排除/固定了哪个混杂（对应 026 的 V07/V08/V09 控制项与 023 隐含假设）。total_sample_size 与 seed 为设计参数，allocation 由程序确定性生成，不是真实受试者数据。血缘承接 026/027（RESEARCHER_INPUT），不引用与本课题无关的 007 RAG 假设产物。研究内核：把 022 的两条『指标错配伪矛盾』转化为在同一切削指标下只差一个因子的可判定对照（C01→C02 测手性效应对应 M01，C03→C04 测取向效应对应 M02）。 |


## 2. 数据血缘与上游绑定

| 项目 | 状态/值 |
|---|---|
| 026 混杂变量上游 | present |
| 027 指标上游 | present |
| 混杂变量来源 |  |
| 绑定层级 | BOUND_TO_UPSTREAM_026 |
| 声明混杂变量数 | 3 |
| 未绑定说明数 | 0 |


## 3. 因子空间与全组合枚举

| 因子 | 水平数 | 水平 | 角色 |
|---|---|---|---|
| chirality | 3 | rac,homo,hetero | independent |
| orientation | 3 | deg0,deg45,deg90 | independent |
| catechol | 2 | low,high | independent |


- 全组合枚举原始数：18
- 去重后设计空间组合数：18
- 去重移除：0
- 实际采用条件数：5
- 落入设计空间的采用组合：5
- 设计空间覆盖率：0.2778

## 4. 条件矩阵（每组目的 + 理由）

| 编号 | 名称 | 类型 | 对照锚点 | 因子水平组合 | 目的 | 理由 | 混杂说明数 | 分配数 |
|---|---|---|---|---|---|---|---|---|
| C01 | rac_low_neg | negative_control | 1 | catechol=low\|chirality=rac\|orientation=deg0 | 提供外消旋、无儿茶酚增强、0° 取向的阴性参照，界定搭接剪切强度的背景下限 | 该组合不启用同手性配对与儿茶酚增强两项待测机制，用作判断背景响应幅度的阴性锚点 | 2 | 24 |
| C02 | homo_low_baseline | baseline | 1 | catechol=low\|chirality=homo\|orientation=deg0 | 与 C01 仅差 chirality 的基线条件，用于在同一剪切指标下估计手性主效应（对应 027-M01） | 保留低儿茶酚与 0° 取向，仅把配对改为同手性，构成单因子可比对 C01-C02 | 2 | 24 |
| C03 | homo_high_treatment | treatment | 0 | catechol=high\|chirality=homo\|orientation=deg0 | 主处理条件：同手性加高儿茶酚交联、0° 取向；与 C02 仅差 catechol，估计儿茶酚增强效应 | 在基线上只提升儿茶酚交联密度，构成单因子可比对 C02-C03，并作为取向消融的参照 | 2 | 24 |
| C04 | homo_high_deg90_ablation | ablation | 0 | catechol=high\|chirality=homo\|orientation=deg90 | 取向消融条件：把 0° 改为 90°，与 C03 仅差 orientation，估计取向各向异性效应（对应 027-M02） | 移除平行取向增益后测垂直方向强度，构成单因子可比对 C03-C04 | 2 | 24 |
| C05 | homo_high_deg45_pos | positive_control | 0 | catechol=high\|chirality=homo\|orientation=deg45 | 阳性参照条件：同手性加高儿茶酚、45° 中间取向，预期强度高于阴性参照，确认检测体系有响应 | 45° 为中间取向水平，与 C03/C04 各差一个取向因子，构成单因子可比对，验证体系可检出取向梯度 | 2 | 24 |


## 5. 对照组齐全性与混杂排除说明

| 项目 | 值 |
|---|---|
| 对照条件数 | 2 |
| 阴性对照 | True |
| 基线对照 | True |
| 满足阴性/基线对照 | True |
| 阳性对照 | True |
| 五类齐全 | True |
| 出现的类型 | ablation,baseline,negative_control,positive_control,treatment |


每个条件的混杂排除说明（绑定到声明的混杂变量）：

| 条件 | 混杂变量 ID | 排除理由 | 控制动作 | 绑定层级 |
|---|---|---|---|---|
| C01 | CF01 | 固定测试舱湿度在同一区间，使湿度不随条件变化 | 湿度协变量记录并分层 | BOUND_TO_UPSTREAM_026 |
| C01 | CF02 | 统一涂布工艺把干膜厚度控制在窄区间内 | 膜厚逐片抽检 | BOUND_TO_UPSTREAM_026 |
| C02 | CF02 | 同手性与外消旋用同一涂布厚度目标值，排除厚度混淆手性效应 | 膜厚匹配到目标值 | BOUND_TO_UPSTREAM_026 |
| C02 | CF03 | 两类配对使用同一批抛光基底，排除基底粗糙度差异 | 同一基底批次 | BOUND_TO_UPSTREAM_026 |
| C03 | CF01 | 高低儿茶酚组在同一湿度舱内交替测试，排除湿度漂移 | 交替顺序平衡 | BOUND_TO_UPSTREAM_026 |
| C03 | CF02 | 儿茶酚用量变化可能改变膜厚，故逐片测厚并纳入协变量 | 膜厚协变量校正 | BOUND_TO_UPSTREAM_026 |
| C04 | CF03 | 同一批基底装配不同取向，排除基底沟槽形貌随取向变化 | 基底批次固定 | BOUND_TO_UPSTREAM_026 |
| C04 | CF01 | 不同取向试片在同一湿度条件下测试，排除湿度与取向混淆 | 湿度区间分层 | BOUND_TO_UPSTREAM_026 |
| C05 | CF02 | 与 C03/C04 统一膜厚目标值，排除厚度造成取向间差异 | 膜厚目标值统一 | BOUND_TO_UPSTREAM_026 |
| C05 | CF03 | 同一抛光基底批次装配 45° 取向，排除基底差异 | 同一基底批次 | BOUND_TO_UPSTREAM_026 |


## 6. 成对可比性（仅单一因子差异）

| 条件 A | 条件 B | 差异因子 | 差异数 | 可比 | 关系 |
|---|---|---|---|---|---|
| C01 | C02 | chirality | 1 | 1 | control_anchor |
| C01 | C03 | catechol\|chirality | 2 | 0 | multi_factor |
| C01 | C04 | catechol\|chirality\|orientation | 3 | 0 | multi_factor |
| C01 | C05 | catechol\|chirality\|orientation | 3 | 0 | multi_factor |
| C02 | C03 | catechol | 1 | 1 | control_anchor |
| C02 | C04 | catechol\|orientation | 2 | 0 | multi_factor |
| C02 | C05 | catechol\|orientation | 2 | 0 | multi_factor |
| C03 | C04 | orientation | 1 | 1 | single_factor |
| C03 | C05 | orientation | 1 | 1 | single_factor |
| C04 | C05 | orientation | 1 | 1 | single_factor |


## 7. 条件编号与对照关系图

关系图同时以结构化 JSON（`028_condition_graph.json`）、Graphviz DOT（`028_condition_graph.dot`）与 SVG（`028_condition_graph.svg`）落盘。下图为 DOT 文本：

```dot
digraph condition_graph {
  rankdir=LR;
  node [shape=box, style="filled,rounded", fontname="Helvetica"];
  "C01" [label="C01 negative_control", fillcolor="#c0392b", fontcolor="#ffffff"];
  "C02" [label="C02 baseline", fillcolor="#2c3e50", fontcolor="#ffffff"];
  "C03" [label="C03 treatment", fillcolor="#2980b9", fontcolor="#ffffff"];
  "C04" [label="C04 ablation", fillcolor="#8e44ad", fontcolor="#ffffff"];
  "C05" [label="C05 positive_control", fillcolor="#27ae60", fontcolor="#ffffff"];
  "C01" -> "C02" [label="control_anchor:chirality"];
  "C02" -> "C03" [label="control_anchor:catechol"];
  "C03" -> "C04" [label="single_factor:orientation"];
  "C03" -> "C05" [label="single_factor:orientation"];
  "C04" -> "C05" [label="single_factor:orientation"];
}
```

## 8. 确定性分层区组随机化分配

| 项目 | 值 |
|---|---|
| 方法 | 分层 + 置换区组（stratified_permuted_block） |
| 固定种子 | 20261118 |
| 总样本数 | 120 |
| 分层数 | 2 |
| 分层标签 | batch=B1,batch=B2 |
| 完整区组大小 | 10 |
| 区组重复 | 2 |
| 守恒通过 | True |
| 分配记录数 | 120 |
| 各条件分配和 | 120 |
| 序列指纹 | 105e7ac63783c6d8 |


逐单元分配记录（前 12 条，全量见 028_allocation.csv / .jsonl）：

| 单元 | 分层 | 区组序号 | 层内序号 | 条件 |
|---|---|---|---|---|
| U0001 | batch=B1 | 0 | 0 | C02 |
| U0002 | batch=B1 | 0 | 1 | C05 |
| U0003 | batch=B1 | 0 | 2 | C01 |
| U0004 | batch=B1 | 0 | 3 | C04 |
| U0005 | batch=B1 | 0 | 4 | C02 |
| U0006 | batch=B1 | 0 | 5 | C03 |
| U0007 | batch=B1 | 0 | 6 | C04 |
| U0008 | batch=B1 | 0 | 7 | C01 |
| U0009 | batch=B1 | 0 | 8 | C03 |
| U0010 | batch=B1 | 0 | 9 | C05 |
| U0011 | batch=B1 | 1 | 10 | C04 |
| U0012 | batch=B1 | 1 | 11 | C01 |


## 9. 分配平衡性复算

| 指标 | 值 |
|---|---|
| 总单元数 | 120 |
| 各条件实际分配 | {"C01": 24, "C02": 24, "C03": 24, "C04": 24, "C05": 24} |
| 各条件期望分配 | {"C01": 24.0, "C02": 24.0, "C03": 24.0, "C04": 24.0, "C05": 24.0} |
| 最大绝对偏差 | 0 |
| 允许偏差 | 3.6 |
| 卡方统计量 | 0 |
| 变异系数 | 0 |
| 分层内最大偏差 | 0 |
| 容差比例 | 0.15 |
| 平衡达标 | True |


## 10. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_name_matches_spec | 是 | 主产物 028_conditions.json / 规格 028_conditions.json | 028_conditions.json |
| main_payload_condition_count_matches | 是 | 主产物条件数 5 / 矩阵 5 | 028_conditions.json |
| negative_or_baseline_control_present | 是 | 对照条件数 2，阴性/基线齐全 True | 028_conditions.json |
| all_condition_types_valid | 是 | 全部条件类型落在五种枚举内 | 028_conditions.json |
| all_five_condition_types_present | 是 | 出现的类型 ['ablation', 'baseline', 'negative_control', 'positive_control', 'treatment'] | 028_conditions.json |
| every_condition_has_confounder_notes | 是 | 每个条件至少一条混杂排除说明 | 028_condition_detail.json |
| confounder_notes_all_bound | 是 | 未绑定说明 0 条，绑定层级 BOUND_TO_UPSTREAM_026 | 028_conditions.json |
| factor_combination_count_recomputed | 是 | 设计空间组合数 18 / 重算 18 | 028_conditions.json |
| condition_combination_keys_unique | 是 | 条件因子组合键无重复（去重生效） | 028_conditions.json |
| pairwise_pair_count_matches | 是 | 成对判定 10 / 期望 10 | 028_pairwise.csv |
| comparable_pairs_are_single_factor | 是 | 单因子可比对 5 组 | 028_pairwise.csv |
| allocation_conservation_ok | 是 | 观测和 120 / 记录数 120 / 总数 120 | 028_balance.json |
| allocation_reproducible_fixed_seed | 是 | 固定种子复跑分配序列指纹一致 | 028_balance.json |
| allocation_balance_within_tolerance | 是 | 卡方 0.0 / 容差达标 True | 028_balance.json |
| condition_graph_nodes_match | 是 | 节点 5 / 边 5 | 028_condition_graph.json |
| conditions_csv_row_count_matches | 是 | CSV 行数 5 / 条件数 5 | 028_conditions.csv |
| svg_graph_wellformed | 是 | SVG 关系图结构合法且节点数匹配 | 028_condition_graph.svg |
| module_self_test_all_passed | 是 | 内嵌自测 87/87 通过 | 028_self_test.json |
| data_origin_declared | 是 | 数据来源 RESEARCHER_INPUT | 028_conditions.json |
| no_blocking_schema_errors | 是 | error 级 schema 问题 0 条 | 028_verification.json |


## 11. 口径说明

- 条件、因子、混杂说明、样本量、分层与权重均来自输入材料，程序只做结构化、枚举、判定、随机化与复算，不代写研究判定。
- 随机化序列是分配方案，不是受试者已入组的事实；是否执行、何时执行由研究者决定（requires_human=True）。
- 混杂排除说明是设计声明，绑定到 026 混杂变量；上游缺失时按输入声明绑定并如实标注，格式合规不等于混杂已真实控制。
- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，其产物不是科研证据，仅用于验证代码路径真实可执行。
- 平衡性卡方统计量与偏差均为纯 Python 复算值；容差阈值可通过 config.json 的 condition_balance_tolerance 覆盖。
