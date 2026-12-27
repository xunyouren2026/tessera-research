# 026 operationalization · 变量操作化记录

- 步骤：026/100 · operationalization
- 项目：手性比例与上下左右方向对胶黏剂粘接强度的影响（026 操作化：统一指标下的因子设计）
- 生成时间(UTC)：2026-12-27T05:01:02+00:00
- 数据来源：RESEARCHER_INPUT
- 合成声明：非合成材料，但不是新采集的实验数据：本变量表由研究者（research_agent 代执行）依据本课题 021 共识识别、022 矛盾识别（两条指标错配伪矛盾）、023 隐含假设（a01-a04）与 024/025 综述审阅意见，把核心研究问题操作化为一份可在统一指标下判定的因子设计。四个变量角色、测量定义、控制策略与混杂绑定均为研究者的设计判断，不是文献原文结论；probe 数组是为共线性/结构自检提供的示例读数，不是实验观测数据。血缘披露：SKILL.md 标注本步输入为「007 假设」，但当前 007 产物主题为『检索增强对事实性错误率的影响』，与本课题『手性比例与方向对胶黏剂粘接强度的影响』不一致，故 hypothesis_ref 一律引用本课题真实上游结论编号（021-cxx / 022-Fxx / 023-a0x），不冒充 007 的 RAG 假设。主指标 V04 采用搭接剪切强度，直接回应 022 指出的『宏观粘附力 vs 弹性模量/ tack 能量纲错配』——在同一力学量下重新判定方向效应。
- 原始验收标准：IV/DV/控制/混杂四类齐全；每个变量有可操作测量定义
- 主产物：026_variables.json

## 1. 变量总表

| ID | 名称 | 角色 | 类型 | 层级 | 单位 | 量纲 | 取值范围 | 测量方法 | 数据来源 | 时间点 |
|---|---|---|---|---|---|---|---|---|---|---|
| V01 | 手性配对类型 | 自变量 | categorical | 定类 | category | 1 | 0.0~2.0 | 按配料手性比例编码为 0/1/2 并核对投料单 | 配投料记录与手性试剂批号单 | T0 配胶投料时 |
| V02 | 相对取向角 | 自变量 | ordinal | 定序 | category | 1 | 0.0~2.0 | 取向夹具刻度设定 0/45/90 度并编码 0/1/2 | 装配夹具角度记录表 | T0 试片装配时 |
| V03 | 儿茶酚交联密度 | 自变量 | continuous | 定比 | percent | 1 | 0.0~100.0 | 按交联单体摩尔百分比计算 catechol mol% | 配投料记录与交联剂批号单 | T0 配胶投料时 |
| V04 | 搭接剪切粘接强度 | 因变量 | continuous | 定比 | kPa | M L^-1 T^-2 | 0.0~500.0 | 搭接剪切峰值载荷除以粘接面积 F/A | 万能材料试验机原始载荷-位移曲线 | T1 固化 24h 后测试 |
| V05 | 界面断裂能 | 因变量 | continuous | 定比 | J/m2 | M T^-2 | 0.0~100.0 | 180° 剥离平台力除以胶层宽度 G=F/w | 剥离试验机原始力-位移曲线 | T1 固化 24h 后测试 |
| V06 | 基底表面粗糙度Ra | 控制变量 | continuous | 定比 | um | L | 0.0~10.0 | 白光干涉轮廓仪测算术平均粗糙度 Ra | 台阶仪抽检报告 | T0 基底预处理后 |
| V07 | 固化温度 | 控制变量 | continuous | 定距 | degC | K | 20.0~80.0 | 恒温箱温度传感器连续记录固化温度 | 恒温箱温度日志 | T0 固化全程 |
| V08 | 环境湿度 | 混杂变量 | continuous | 定比 | percent | 1 | 0.0~100.0 | 温湿度记录仪读取测试舱相对湿度 | 测试舱温湿度日志 | T1 力学测试全程 |
| V09 | 涂层厚度 | 混杂变量 | continuous | 定比 | um | L | 0.0~200.0 | 膜厚仪台阶法测干膜厚度 | 椭偏仪测量报告 | T1 固化后测试前 |


## 2. 四类角色齐全性

| 角色 | 枚举 | 数量 | 状态 |
|---|---|---|---|
| 自变量 | IV | 3 | 齐全 |
| 因变量 | DV | 2 | 齐全 |
| 控制变量 | CONTROL | 2 | 齐全 |
| 混杂变量 | CONFOUNDER | 2 | 齐全 |


- 四类齐全：是；缺失角色：[]
- ID 唯一性：通过；重复 []，非法 []

## 3. 可操作测量定义完整性（四要素缺一即不合格）

| 变量 | 角色 | 操作性 | 缺失要素 |
|---|---|---|---|
| V01 | IV | 合格 | 无 |
| V02 | IV | 合格 | 无 |
| V03 | IV | 合格 | 无 |
| V04 | DV | 合格 | 无 |
| V05 | DV | 合格 | 无 |
| V06 | CONTROL | 合格 | 无 |
| V07 | CONTROL | 合格 | 无 |
| V08 | CONFOUNDER | 合格 | 无 |
| V09 | CONFOUNDER | 合格 | 无 |


- 四要素定义：['method', 'unit', 'source', 'timepoint']；合格 9/9；整体 通过

## 4. 量纲一致性与单位换算表

| 变量 | 单位 | 声明量纲(规范式) | 单位量纲(规范式) | 判定 |
|---|---|---|---|---|
| V01 | category | 1 | 1 | 一致 |
| V02 | category | 1 | 1 | 一致 |
| V03 | percent | 1 | 1 | 一致 |
| V04 | kPa | L^-1*M^1*T^-2 | L^-1*M^1*T^-2 | 一致 |
| V05 | J/m2 | M^1*T^-2 | M^1*T^-2 | 一致 |
| V06 | um | L^1 | L^1 | 一致 |
| V07 | degC | K^1 | K^1 | 一致 |
| V08 | percent | 1 | 1 | 一致 |
| V09 | um | L^1 | L^1 | 一致 |


| 单位 | 名称 | 量纲族 | 量纲规范式 | 到基准因子 | 到基准偏移 |
|---|---|---|---|---|---|
| Hz | 赫兹 | frequency | T^-1 | 1 | 0 |
| J/m2 | 焦每平方米 | energy_per_area | M^1*T^-2 | 1 | 0 |
| K | 开尔文 | temperature | K^1 | 1 | 0 |
| N/m | 牛每米（界面断裂能基准单位） | energy_per_area | M^1*T^-2 | 1 | 0 |
| Pa | 帕（压强基准单位） | pressure | L^-1*M^1*T^-2 | 1 | 0 |
| category | 类别 | nominal | 1 | 1 | 0 |
| cm | 厘米 | length | L^1 | 0.01 | 0 |
| count | 计数 | count | 1 | 1 | 0 |
| day | 天 | time | T^1 | 86400 | 0 |
| degC | 摄氏度 | temperature | K^1 | 1 | 273.15 |
| g | 克 | mass | M^1 | 0.001 | 0 |
| h | 小时 | time | T^1 | 3600 | 0 |
| inch | 英寸 | length | L^1 | 0.0254 | 0 |
| kPa | 千帕 | pressure | L^-1*M^1*T^-2 | 1000 | 0 |
| kg | 千克 | mass | M^1 | 1 | 0 |
| km | 千米 | length | L^1 | 1000 | 0 |
| m | 米 | length | L^1 | 1 | 0 |
| mg | 毫克 | mass | M^1 | 1e-06 | 0 |
| min | 分 | time | T^1 | 60 | 0 |
| mm | 毫米 | length | L^1 | 0.001 | 0 |
| ms | 毫秒 | time | T^1 | 0.001 | 0 |
| percent | 百分数 | ratio | 1 | 0.01 | 0 |
| ratio | 比值 | ratio | 1 | 1 | 0 |
| s | 秒 | time | T^1 | 1 | 0 |
| score | 量表分 | score | 1 | 1 | 0 |
| um | 微米 | length | L^1 | 1e-06 | 0 |


单位换算示例（1 单位换算为同族基准单位）：

| 源单位 | 基准单位 | 输入值 | 换算值 |
|---|---|---|---|
| count | count | 1 | 1 |
| J/m2 | J/m2 | 1 | 1 |
| N/m | J/m2 | 1 | 1 |
| Hz | Hz | 1 | 1 |
| cm | m | 1 | 0.01 |
| inch | m | 1 | 0.0254 |
| km | m | 1 | 1000 |
| m | m | 1 | 1 |
| mm | m | 1 | 0.001 |
| um | m | 1 | 1e-06 |
| g | kg | 1 | 0.001 |
| kg | kg | 1 | 1 |
| mg | kg | 1 | 1e-06 |
| category | category | 1 | 1 |
| Pa | Pa | 1 | 1 |
| kPa | Pa | 1 | 1000 |
| percent | ratio | 1 | 0.01 |
| ratio | ratio | 1 | 1 |
| score | score | 1 | 1 |
| K | K | 1 | 1 |
| degC | K | 1 | 274.15 |
| day | s | 1 | 86400 |
| h | s | 1 | 3600 |
| min | s | 1 | 60 |
| ms | s | 1 | 0.001 |
| s | s | 1 | 1 |


## 5. 测量层级与允许运算

- 层级顺序：定类 < 定序 < 定距 < 定比，运算集合逐级累加。
- 运算声明校验：通过；允许 8/8 条；越界 0 条
- 层级/变量类型问题：0 条；解读方向问题：0 条

## 6. 变量间共线 / 重复检测

- 变量对总数 36；矩阵完整 是；阈值 |r| >= 0.9
- 命中 5 对；疑似重复变量 0 对

| 变量A | 变量B | 命中信号 | Pearson r | 角色 | 处理建议 |
|---|---|---|---|---|---|
| V03 | V04 | pearson | 0.915931 | DV,IV | 两变量观测高度共线：人工核查是否重复测量同一构念，择一保留或显式构造合成指标，避免同时进入同一模型 |
| V03 | V07 | pearson | 0.948683 | CONTROL,IV | 两变量观测高度共线：人工核查是否重复测量同一构念，择一保留或显式构造合成指标，避免同时进入同一模型 |
| V04 | V06 | pearson | 0.997103 | CONTROL,DV | 两变量观测高度共线：人工核查是否重复测量同一构念，择一保留或显式构造合成指标，避免同时进入同一模型 |
| V04 | V07 | pearson | 0.969966 | CONTROL,DV | 两变量观测高度共线：人工核查是否重复测量同一构念，择一保留或显式构造合成指标，避免同时进入同一模型 |
| V06 | V07 | pearson | 0.965438 | CONTROL | 两变量观测高度共线：人工核查是否重复测量同一构念，择一保留或显式构造合成指标，避免同时进入同一模型 |


## 7. IV -> DV 因果方向与混杂绑定关系图

```mermaid
graph LR
    V01["V01 手性配对类型"]
    V02["V02 相对取向角"]
    V03["V03 儿茶酚交联密度"]
    V04["V04 搭接剪切粘接强度"]
    V05["V05 界面断裂能"]
    V06["V06 基底表面粗糙度Ra"]
    V07["V07 固化温度"]
    V08["V08 环境湿度"]
    V09["V09 涂层厚度"]
    V01 -->|causal| V04
    V02 -->|causal| V04
    V03 -->|causal| V04
    V01 -->|causal| V05
    V08 -.->|confounds| V01
    V08 -.->|confounds| V04
    V09 -.->|confounds| V02
    V09 -.->|confounds| V04
```

| 边ID | 起点(IV) | 终点(DV) | 类型 |
|---|---|---|---|
| E1 | V01 | V04 | causal |
| E2 | V02 | V04 | causal |
| E3 | V03 | V04 | causal |
| E4 | V01 | V05 | causal |


| 绑定ID | 混杂变量 | 关联IV | 关联DV | 机制说明 |
|---|---|---|---|---|
| B1 | V08 | V01 | V04 | 湿度同时影响手性膜界面水化状态与搭接剪切读数 |
| B2 | V09 | V02 | V04 | 涂层厚度随取向装配变化并直接影响剪切强度 |


- 因果图有环：否；因果边校验问题 0 条
- 角色冲突：0 处（同一变量不得同时为 IV 与 DV）

## 8. 与 027 指标字典的可对接字段

| 变量 | 指标键 | 角色 | 单位 | 量纲 | 层级 | 聚合 | 解读方向 | 公式状态 | 主指标 |
|---|---|---|---|---|---|---|---|---|---|
| V01 | metric_metric | IV | category | 1 | nominal | mode | neutral | deferred_to_step_027 | 否 |
| V02 | metric_metric | IV | category | 1 | ordinal | median | neutral | deferred_to_step_027 | 否 |
| V03 | metric_metric | IV | percent | 1 | ratio | mean | higher_is_better | deferred_to_step_027 | 否 |
| V04 | metric_metric | DV | kPa | L^-1*M^1*T^-2 | ratio | mean | higher_is_better | deferred_to_step_027 | 是 |
| V05 | metric_metric | DV | J/m2 | M^1*T^-2 | ratio | mean | higher_is_better | deferred_to_step_027 | 否 |
| V06 | metric_ra | CONTROL | um | L^1 | ratio | mean | neutral | deferred_to_step_027 | 否 |
| V07 | metric_metric | CONTROL | degC | K^1 | interval | mean | neutral | deferred_to_step_027 | 否 |
| V08 | metric_metric | CONFOUNDER | percent | 1 | ratio | mean | neutral | deferred_to_step_027 | 否 |
| V09 | metric_metric | CONFOUNDER | um | L^1 | ratio | mean | neutral | deferred_to_step_027 | 否 |


- 主指标唯一且预先声明：通过；声明变量 V04
- 公式本体由 027 定义；本步只提供 formula_ref 与取值范围/单位/层级等可对接字段，不代写指标公式。

## 9. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_artifact_is_valid_json | 是 | 主产物 026_variables.json 存在且 artifact 字段与规格一致 | 026_variables.json |
| four_role_classes_complete | 是 | 四类计数 {'IV': 3, 'DV': 2, 'CONTROL': 2, 'CONFOUNDER': 2}，缺失 [] | 026_variables.json |
| all_variable_ids_unique_and_valid | 是 | 重复 []，非法 [] | 026_variables.csv |
| every_variable_operationally_defined | 是 | 操作性定义合格 9/9，四要素 ['method', 'unit', 'source', 'timepoint'] | 026_variables.csv |
| no_iv_dv_role_conflict | 是 | 角色冲突 0 处 | 026_verification.json |
| dimension_consistency_all_pass | 是 | 量纲一致 9/9，问题 0 条 | 026_dimension_checks.json |
| unit_conversion_1h_equals_3600s | 是 | 从单位换算表复算 1 h -> s 应为 3600 | 026_unit_conversions.csv |
| causal_graph_valid_and_acyclic | 是 | 因果边校验问题 0 条，有环 False | 026_causal_graph.json |
| all_confounders_bound_to_iv_dv | 是 | 已绑定 ['V08', 'V09'] / 需绑定 ['V08', 'V09'] | 026_causal_graph.json |
| declared_operations_within_levels | 是 | 允许 8/8 条，越界 0 条 | 026_operations_check.json |
| collinearity_matrix_complete | 是 | 变量对 36/36，命中 5 对 | 026_collinearity.json |
| metric_bridge_complete_for_027 | 是 | 桥接记录 9/9，主指标标记 1 条 | 026_metric_bridge.json |
| structured_json_roundtrip | 是 | 主产物 dataset 反序列化后与写入内容一致 | 026_variables.json |
| variables_csv_row_count_matches | 是 | CSV 行数 9 应等于变量数 9 | 026_variables.csv |
| markdown_contains_all_variables_and_criteria | 是 | 报告含全部变量 ID、原始验收标准与数据来源声明 | 026_variables.md |
| no_blocking_schema_errors | 是 | 阻塞错误 0 条 | 026_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 115/115 通过 | 026_self_test.json |


## 10. 口径说明

- 变量、测量方式、控制策略、因果方向、混杂绑定均来自输入材料；程序只做结构化、量纲/层级/操作性校验与验收，不代写研究内容。
- 自检（selftest）模式使用 selftest_inputs 中标注 SYNTHETIC 的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 inputs 中研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 共线检测基于输入探针序列的 Pearson 相关与结构指纹，命中项如实列出并给出人工核查建议，不自动删除变量。
