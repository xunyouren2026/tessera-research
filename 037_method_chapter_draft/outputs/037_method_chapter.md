# 037 方法章节初稿（研究设计与方法）

- 项目：手性比例与方向对胶原基粘接材料搭接剪切粘接强度的影响
- 版本：0.37.0-pilot-derived
- 生成时间（UTC）：2026-12-27T04:37:41+00:00
- 数据来源：RESEARCHER_INPUT
- 数据声明：诚信声明：本方法章节由研究者（research_agent 代执行）依据本课题 026 变量操作化、027 指标预注册冻结、028 条件设计、029 数据源、030 功效分析、031/032/033 断口标注手册与演练、034 六阶段 dry-run pilot、035 修复后失败点 FP-0001、036 设计 v2 的真实上游与 dry-run 演练结论撰写，性质为规划性方法设计稿（pilot-derived draft），不是已完成实验的方法报告。所有样本量与参数（每条件 64、主对比 128、alpha 0.05、power 0.80、d 0.5）均为设计规划值，非实测数据。断口标注一致性 kappa=0.6226 来自 032 演练矩阵（role_a/role_b 为角色标签，非真人独立标注），不构成真实评分者间信度。本课题尚未开展真实试片采集与真人试验，不得当作已完成实验的方法报告；真实实施须按 029 数据源方案用真实试片、真人标注重跑并重测 kappa。披露一：007 产物实为 RAG 主题（检索增强对事实性错误率的影响），与本课题无关，本稿血缘一律引用 021-036 真实上游，不冒充 007。披露二：027 指标定义的变量交叉核验为 LOCAL_REGISTRY_FALLBACK（upstream_available=false），如实记录该血缘瑕疵。披露三：所有确认或审批均为研究者自审（research_agent 代执行，非导师本人），不构成真实导师或伦理审批。文献来源：R01-R04 为 verification/021_source_verification.md 中经 Crossref 核验真实存在的论文，identifier 为真实 DOI；如需补充一律以内部技术报告或 to-be-added 标注，不编造作者、题名或 DOI。
- 版本指纹（SHA-256）：`66e85d22cab88dc303e7b3d6923f306bbe1957e7deaa3ed17cd9408467382775`
- 验收标准（原始）：写到他人可复现；标注哪些决策来自 pilot 失败点

> 说明：本稿把研究者的结构化材料编排为可复现的方法章节，并逐节核查可复现三要素。程序不代写研究定论、不伪造数据、不把本地格式校验说成已查证。

## 方法章节正文

### 3.1 研究对象

本研究对象为胶原基粘接材料搭接剪切试片，属自建实验的规划样本（非实测）。核心自变量为手性配对类型与相对取向角，主因变量为搭接剪切粘接强度（kPa），次因变量为界面断裂能。变量共 9 个，涵盖自变量、因变量、控制变量与混杂变量四类角色。参考同手性配对强粘附的已核验报道 [R01]。本稿为规划性设计稿，所有样本量均为规划值，尚未开展真实试片采集与力学测试。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| primary_dv | 搭接剪切粘接强度(kPa) |
| secondary_dv | 界面断裂能(J/m2) |
| status | planned_not_collected |
| subject | 胶原基粘接材料搭接剪切试片 |


来源引用键：R01

可执行复现步骤：

1. 读取 026_variables.json 核对 9 变量的角色与单位
1. 核对主因变量 V04 单位为 kPa、次因变量 V05 单位为 J/m2
1. 在本产物数字单位表核对样本量均为规划值

### 3.2 数据来源

数据源为 DS01 自建实验测量数据集（材料试片制备、力学测试与环境记录），字段与 026 变量一一对应，不含人类受试、动物数据或敏感信息，许可标识 internal-approved（内部受控，非外部法务授权）。本研究以此检验手性与序列规整对粘接强度的文献报道 [R04]。许可仅为内部受控标识，正式采集前须真人研究者完成法务与伦理确认；本稿不构成已完成的法律或伦理审查。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| human_subjects | False |
| license | internal-approved |
| sensitive_data | False |
| source_id | DS01 |
| type | self_collected |


来源引用键：R04

可执行复现步骤：

1. 读取 029_data_plan.json 核对 DS01 的 9 字段到 9 变量映射
1. 核对 contains_human_subjects 与 contains_sensitive_data 均为 false
1. 核对 license_id 为 internal-approved 且不构成外部授权

### 3.3 变量与操作化

变量与操作化承接 026 的 9 个变量：手性配对类型（三水平 homo/rac/hetero）、相对取向角（三档 0/45/90 度）、儿茶酚交联密度（摩尔百分比）为自变量；搭接剪切粘接强度（主）与界面断裂能为因变量；基底表面粗糙度、固化温度为控制变量；环境湿度、涂层厚度为混杂变量，纳入协变量并分层随机化。同手性配对效应见 [R01]，儿茶酚增强粘附见 [R03]。各变量的 probe 读数为结构自检示例，非实验观测值。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| confounder | ['环境湿度', '涂层厚度'] |
| control | ['基底表面粗糙度', '固化温度'] |
| dv | ['搭接剪切粘接强度', '界面断裂能'] |
| iv | ['手性配对类型', '相对取向角', '儿茶酚交联密度'] |
| variable_count | 9 |


来源引用键：R01, R03

可执行复现步骤：

1. 读取 026_variables.json 核对 V01-V09 的 role 与 measurement
1. 核对 V04 主指标 unit=kPa、dimension=M L^-1 T^-2
1. 核对 control/confounder 的策略与 028 的 CF01-CF03 绑定

### 3.4 指标与公式

指标承接 027 预注册冻结的 4 个比值指标：主指标 M01=tau_homo/tau_rac（手性粘附增益比），次指标 M02=tau_0/tau_90（取向各向异性比）、M03=G_homo/G_rac（界面断裂能增益比）、M04=tau_rac/tau_homo（外消旋相对同手性强度比）。各比值无量纲，tau 来自搭接剪切粘接强度、G 来自界面断裂能，均在结果采集前预注册冻结以防事后换指标 [R01][R04]。样本代入值仅用于验证公式可求值，非实验结果。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| declared_at | 2026-11-18 |
| primary_metric | M01=tau_homo/tau_rac |
| protocol_id | PREREG-027-CHIRAL-ADHESION-01 |
| secondary_metrics | ['M02=tau_0/tau_90', 'M03=G_homo/G_rac', 'M04=tau_rac/tau_homo'] |


来源引用键：R01, R04

可执行复现步骤：

1. 读取 027_freeze.json 核对冻结指纹与 current_fingerprint 一致
1. 核对 canonical_forms 中 M01-M04 的 ASCII 公式
1. 核对 declared_at 早于任何结果时间戳

### 3.5 条件与随机化

条件矩阵承接 028 的 5 个单因子阶梯条件：C01 阴性对照、C02 基线、C03 主处理、C04 取向消融、C05 阳性对照，按 chirality×orientation×catechol 阶梯排列；C01→C02 测手性主效应，C03→C04/C05 测取向效应 [R02]。采用分层区组随机化，固定种子 20261118，按湿度区间分层，分配序列是方案而非已入组事实。原设计每条件 24 个、总 120 个；设计 v2 依 030 功效反解上调为每条件 64 个（规划值），主对比总样本 128 个。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| conditions | ['C01', 'C02', 'C03', 'C04', 'C05'] |
| n_total_primary | 128 |
| per_condition_v2 | 64 |
| randomization | stratified_permuted_block |
| seed | 20261118 |
| strata | ['batch=B1', 'batch=B2'] |


来源引用键：R02

可执行复现步骤：

1. 读取 028_conditions.json 核对 C01-C05 的单因子可比边
1. 以 seed=20261118 重建分层区组分配序列
1. 读取 036_decisions.json 核对 DES-0002 的 24→64 变更

### 3.6 采集与清洗流程

采集按 029 的 9 个字段一一映射，缺失显式标记，清洗执行去重与格式规范化，脚本与原始数据分离。断口失效模式标注手册为 4 个标签的单标签显微判读，032 演练矩阵 Cohen's kappa=0.6226 来自 role_a/role_b 两角色（非真人），低于 0.7 目标；这是演练量值，不构成真实评分者间信度 [R03]。034 的 11 条演练样本中有一条不合规，pilot 失败点 FP-0001（承接 034 的 FAIL-002-validate，演练样本 C05-01 record_id 重复且 value 非数值）导致输入校验规则改为 record_id 唯一且 value 必为数值，失败显式登记不静默。033 已将面积临界带歧义修订为网格估读口径。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| dedup | True |
| failure_labels | ['cohesive_failure', 'interfacial_failure', 'mixed_failure', 'substrate_failure'] |
| input_validation | record_id_unique_and_value_numeric |
| missing_policy | explicit |
| normalization | nfkc |


来源引用键：R03

可执行复现步骤：

1. 读取 029_data_plan.json 核对 F01-F09 到 V01-V09 映射与 nullable 策略
1. 读取 032_kappa.json 核对 cohen.value=0.6226 与 met_target=false
1. 读取 035_failures.jsonl 核对 FP-0001 的 cause 与 status

### 3.7 分析方法

主分析为双样本 t 检验，alpha=0.05（双侧）、目标 power=0.80、Cohen's d=0.5（规划假设非实测）。按 030 精确级数反解，n=64（每组样本量）、主对比 n_total=128、achieved_power=0.80145956；原设计 24 个每条件在 d=0.5 下功效不足，如实记录。断口一致性采用 Cohen's kappa 与 Krippendorff's alpha，演练值不作为真实信度结论；低一致标签的修订见 033。取向与应变工程的证据见 [R02]，序列规整与强度关系见 [R04]。所有结论均为规划，不构成已完成实验的方法报告。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| agreement | ['cohen_kappa', 'krippendorff_alpha'] |
| alpha | 0.05 |
| effect_size_d | 0.5 |
| method | exact_series |
| target_power | 0.8 |
| test | two_sample_t |


来源引用键：R02, R04

可执行复现步骤：

1. 读取 030_power.json 核对 power_result 的 n_per_group=64 与 achieved_power=0.80145956
1. 核对 method=exact_series 与 sensitivity 缩放口径
1. 核对 028 每条件 24 例在 d=0.5 下功效不足的记录

### 3.8 复现命令与环境

复现环境为 python 3.13.12、stdlib-only（无第三方科学计算依赖），固定随机种子 20261118，章节号 3。复现命令逐条给出可执行入口：先以真实模式生成方法章节，再运行 check_step 机器验收，最后运行本模块确定性自测。环境指纹与版本指纹写入核验记录；所有结构化字段来自输入，程序只做可复现性核查与验收，不代写研究定论 [R02]。 selftest 模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据。

**可复现性判定：可复现**

可操作参数：

| 参数 | 取值 |
|---|---|
| chapter_number | 3 |
| dependencies | stdlib-only |
| python_version | 3.13.12 |
| random_seed | 20261118 |


来源引用键：R02

可执行复现步骤：

1. 运行 python -m research_agent run 037 生成真实方法章节
1. 运行 python scripts/check_step.py 37 完成机器验收
1. 运行 python 037_method_chapter_draft/s037_method_chapter_draft.py --self-test 完成确定性自测

## 方法决策溯源

本稿共 5 项方法决策，其中 3 项来自 pilot 失败点，占比 60.0%。

| 决策 | 内容 | 种类 | 来源（provenance） | 绑定章节 | 依据 |
|---|---|---|---|---|---|
| D01 | 将每条件规划样本量由 24 上调为 64（主对比总样本 128） | failure_point | pilot 失败点 DES-0002（步骤 036） | S5 | pilot 失败点 DES-0002（030 功效反解：Cohen's d=0.5 规划下每条件 24 例功效不足）导致此变更设计；依 030 n=64/组上调，为规划值非实测。 |
| D02 | 断口标注一致性 kappa 未达标按接受风险处理，待真人复标重测 | failure_point | pilot 失败点 DES-0003（步骤 036） | S6 | pilot 失败点 DES-0003（032 演练 kappa=0.6226 未达 0.7，且 role_a/role_b 非真人）导致此接受风险决策；不伪造虚高信度。 |
| D03 | 输入校验强制 record_id 唯一且 value 必为数值，失败显式登记不静默 | failure_point | pilot 失败点 FP-0001（步骤 035） | S6 | pilot 失败点 FP-0001（承接 034 FAIL-002-validate，演练样本 record_id 重复、value 非数值）导致此输入校验规则变更。 |
| D04 | 采用手性×取向×儿茶酚单因子阶梯五条件对照矩阵并控制混杂 | original_design | 原始设计 OD-01 | S5 | 原始设计（028）即确定单因子阶梯以隔离各机制效应；各条件绑定湿度、膜厚、基底粗糙度的混杂控制，属研究者规划的原始设计。 |
| D05 | 主指标 M01=tau_homo/tau_rac 在结果采集前预注册冻结 | original_design | 原始设计 OD-02 | S4 | 原始设计（027）即确定主次指标预注册冻结以防事后换指标；declared_at 2026-11-18，指纹由程序复算校验。 |


来自 pilot 失败点的决策清单（逐项标注）：

- D01 将每条件规划样本量由 24 上调为 64（主对比总样本 128） ← pilot 失败点 DES-0002（步骤 036）
- D02 断口标注一致性 kappa 未达标按接受风险处理，待真人复标重测 ← pilot 失败点 DES-0003（步骤 036）
- D03 输入校验强制 record_id 唯一且 value 必为数值，失败显式登记不静默 ← pilot 失败点 FP-0001（步骤 035）

溯源库登记条目：

| ID | 种类 | 来源步骤 | 摘要 |
|---|---|---|---|
| FP-0001 | failure_point | 35 | 承接 034 FAIL-002-validate：演练样本 C05-01 record_id 重复且 value 非数值；cause=protocol_deviation, impact=data_integrity |
| DES-0002 | failure_point | 36 | 030 功效反解显示 028 每条件 24 例在 d=0.5 规划下功效不足，设计 v2 上调为 64/组 |
| DES-0003 | failure_point | 36 | 032 演练 kappa=0.6226 未达 0.7，role_a/role_b 非真人，接受风险待真人复标 |
| OD-01 | original_design | 0 | 028 原始设计：手性×取向×儿茶酚单因子阶梯五条件对照矩阵与混杂控制 |
| OD-02 | original_design | 0 | 027 原始设计：M01-M04 主次指标预注册冻结防事后换指标 |


## 可复现性逐节检查

判定口径：每节必须同时具备可操作参数、来源引用键、可执行复现步骤；来源引用键还须能解析到输入文献库。缺任一即标为不可复现。

| 编号 | 章节 | 参数 | 引用键 | 复现步骤 | 缺项 | 可复现 |
|---|---|---|---|---|---|---|
| 3.1 | 研究对象 | 1 | 1 | 1 | （无） | 是 |
| 3.2 | 数据来源 | 1 | 1 | 1 | （无） | 是 |
| 3.3 | 变量与操作化 | 1 | 1 | 1 | （无） | 是 |
| 3.4 | 指标与公式 | 1 | 1 | 1 | （无） | 是 |
| 3.5 | 条件与随机化 | 1 | 1 | 1 | （无） | 是 |
| 3.6 | 采集与清洗流程 | 1 | 1 | 1 | （无） | 是 |
| 3.7 | 分析方法 | 1 | 1 | 1 | （无） | 是 |
| 3.8 | 复现命令与环境 | 1 | 1 | 1 | （无） | 是 |


可复现性指数：1.0（三要素加权均值，满值 1.0）。

不可复现章节清单：

- （无：全部章节满足可复现三要素）

## 术语表一致性

| 术语 | 定义 | 别名 |
|---|---|---|
| 搭接剪切粘接强度 | 标准搭接剪切试验的峰值剪切应力，主因变量 V04，单位 kPa | （无） |
| 手性配对类型 | 胶黏剂两亲分子的手性配对，含同手性、外消旋、异手性三水平 | （无） |
| 相对取向角 | 两粘接面沟槽或介晶取向的相对角，含 0/45/90 度三档 | （无） |
| 儿茶酚交联密度 | 儿茶酚或超分子交联单体的摩尔百分比 | （无） |
| 界面断裂能 | 180 度剥离平台力除以胶层宽度，次因变量 V05，单位 J/m2 | （无） |
| Cohen's kappa | 两评分者分类一致系数；本稿数值来自演练矩阵，非真人信度 | （无） |
| 断口失效模式 | 搭接剪切断口的单标签显微判读类别，含内聚、界面、混合、基材四类 | （无） |
| pilot 失败点 | 预实验演练中暴露并登记的缺陷编号，本稿来自 034-036 真实上游 | （无） |
| 规划值 | 设计阶段设定的规划参数，非实测数据 | （无） |


一致性核查：重复术语 0 项，空定义 0 项，别名冲突 0 项，正文未出现 0 项。

## 文献库与正文引用键

| 键 | 题名/说明 | 年份 | 标识 |
|---|---|---|---|
| R01 | Chirality-Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films | 2026 | doi:10.1002/adma.73961 |
| R02 | Strain-engineered fabrication of high-density aligned graphene-based nanoscrolls via UV-tunable adhesive tapes | 2026 | doi:10.1038/s41467-026-78264-8 |
| R03 | Single-Helical Dopamine-g-Curdlan Hydrogels Showing High Adhesiveness and Injectability | 2026 | doi:10.1021/acsabm.6c00819 |
| R04 | Sequence-Regulated Adhesion of Poly(diethyl glycolide-alt-beta-butyrolactone) Synthesized via Enantiomorphic Site-Assisted Stereospecific Alternating Copolymerization | 2026 | doi:10.1021/jacs.6c18274 |


正文引用键解析：已引用 R01, R02, R03, R04；悬空 （无）；未被引用 （无）。

## 数字/单位一致性

| 名称 | 数值 | 单位 | 归一值 | 正文出现 |
|---|---|---|---|---|
| 变量总数 | 9 | 个 | 9 | 是 |
| 预注册指标与标注标签数 | 4 | 个 | 4 | 是 |
| 条件总数 | 5 | 个 | 5 | 是 |
| 原设计每条件样本数 | 24 | 个 | 24 | 是 |
| 原设计总样本数 | 120 | 个 | 120 | 是 |
| 每条件规划样本数v2 | 64 | 个 | 64 | 是 |
| 主对比规划总样本数 | 128 | 个 | 128 | 是 |
| 034演练样本数 | 11 | 条 | 11 | 是 |


一致性判定：通过；未知数字单位对 0 项，未被引用声明 0 项，单位冲突 0 项。

## 复现命令与环境

| 字段 | 取值 |
|---|---|
| chapter_number | 3 |
| dependencies | ['stdlib-only'] |
| python_version | 3.13.12 |
| random_seed | 20261118 |
| reproduction_commands | ['python -m research_agent run 037', 'python scripts/check_step.py 37', 'python 037_method_chapter_draft/s037_method_chapter_draft.py --self-test'] |


复现命令清单：

1. `python -m research_agent run 037`
1. `python scripts/check_step.py 37`
1. `python 037_method_chapter_draft/s037_method_chapter_draft.py --self-test`

## 上游 035/036 可用性（如实记录）

| 上游 | 状态 | 读取文件数 | 抽取 ID | 说明 |
|---|---|---|---|---|
| upstream_035 | 可用 | 1 | （无） | 上游产物存在，已纳入 ID 交叉核对 |
| upstream_036 | 可用 | 1 | （无） | 上游产物存在，已纳入 ID 交叉核对 |


## 复核清单（验收断言目录）

| 断言 | 判定口径 |
|---|---|
| section_schema_complete | 8 个规定章节齐全且顺序正确、无重复无越界键 |
| numbering_continuity | 章节编号同前缀且二级编号 1..N 连续 |
| all_sections_reproducible | 每节三要素齐全且来源引用键可解析 |
| citation_keys_all_resolved | 正文 [Rxx] 全部解析到文献库且无悬空/未用键 |
| provenance_no_dangling | 决策 provenance 与绑定章节 ID 均不悬空 |
| failure_point_ratio_recomputed | 失败点决策占比与结构化产物复算一致 |
| glossary_consistent | 术语无重复/空定义/别名冲突且均在正文出现 |
| number_unit_consistent | 正文数字单位对与声明一致、无未知或漏引 |
| version_fingerprint_matches | 版本指纹与规范化结构复算一致 |
| main_markdown_contains_all_sections | 主产物包含全部章节标题 |
| report_annotates_pilot_decisions | 主产物逐项标注来自失败点的决策 |
| structured_json_roundtrip | 数据模型 JSON 往返一致 |
| self_test_record_all_passed | 内嵌自测记录全部通过且数量达标 |
| provenance_csv_row_count_matches | 溯源表行数等于决策数 |
| reproducibility_csv_row_count_matches | 逐节表行数等于章节数 |
| upstream_availability_recorded | 035/036 上游可用性如实记录且不伪造 |
| verification_record_complete | 核验记录字段齐全 |


## 数据血缘声明

- 主输入：`selftest_inputs/037_input.json`（来源 RESEARCHER_INPUT）。
- 可选上游：035 失败点清单、036 设计 v2，存在则纳入 ID 交叉核对。
- 所有结构化字段、决策、文献键、术语与数字声明均来自上述输入；版本指纹由规范化结构复算得到。
