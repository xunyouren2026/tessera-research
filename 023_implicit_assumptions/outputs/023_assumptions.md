# 步骤 023 · 隐含假设清单与影响分析

- 生成时间（UTC）：2026-12-27T05:01:01+00:00
- 数据来源：RESEARCHER_INPUT
- 数据声明：非合成材料：本文献片段与引句逐条来自已发表论文摘要原文（经 Crossref 官方 API 核实），doc_id 对应真实 DOI/arXiv ID；passages.text 为摘要原文片段，assumptions.source.quote 为其中逐字子串。assumption/accepted_by/evidence_never_tested/test_proposal 为研究者依 021 共识与 022 矛盾识别结果所做的分析判断，不是文献自带字段。相对 019 的关系：本批为识别隐含假设另经 Crossref 补检真实文献，已在 source_note 标注，不冒充 019 原始提取表。程序只做逐字定位、显式性/可检验性/影响分级与依赖图计算，不替研究者确证假设真伪。
- 主问题：手性构型与上下左右取向如何决定胶黏剂的宏观粘接强度，以及现有文献结论能否在同一指标口径下相互比较
- 假设条数：4；论断节点：3；语料文档：4

> 本文件由程序依据录入的假设条目、原文引句与依赖边结构化生成。程序不代写假设内容、不臆断证据不足的条目、不代替人工判读；「谁默认接受」「从未被检验的证据」「与主问题相关」三列为验收核心。

## 1. 分类体系与枚举口径

| 类别键 | 含义 |
|---|---|
| distributional | 分布与数据生成前提 |
| measurement | 测量与标注口径前提 |
| methodological | 方法与实现前提 |
| independence | 独立性与相关结构前提 |
| temporal | 时间与稳定性前提 |
| generalization | 泛化与异质性前提 |
| missing_data | 缺失与数据完整性前提 |
| causal | 因果识别前提 |
| definitional | 概念与定义前提 |
| statistical | 统计推断前提 |
| resource | 算力与资源前提 |
| unclassified | 未归类（需人工补充） |

## 2. 方法学参数（可被 config 覆盖）

| 参数 | 取值 |
|---|---|
| contradiction_min_hits | 1 |
| impact_broad_min | 2 |
| impact_critical_min | 4 |
| min_quote_chars | 3 |
| min_rule_hits | 1 |
| min_statement_chars | 4 |
| testability_conditional | 0.25 |
| testability_direct | 0.8 |
| testability_proxy | 0.5 |

## 3. 假设清单（逐条）

### 3.1 a01 · 

- 谁默认接受：手性-粘附宏观实验研究默认接受
- 从未被检验的证据：未在同一材料体系同时测量宏观粘附力与弹性模量或 tack 能并检验其等价性
- 与主问题相关：是（来自录入字段，程序不代为判定）
- 类别：`measurement`／显式性：`implicit`／极性：`affirm`
- 可检验性：`directly_testable`（打分 1.0000）／影响范围：`critical`（打分 0.8000，可达论断 2 个）
- 状态：`registered`
- 可操作检验建议：在同一批样品上并行测宏观搭接剪切强度、弹性模量与 tack 能，报告三者相关性与量纲换算关系
- 来源定位：doc_id=P01，page=1，paragraph=1，kind=document
- 原文引句：Homochiral films demonstrate strong interfacial adhesion and can withstand a weight of up to 3 kg
- 逐字校验：quote_verified=是，offset=0，matched=Homochiralfilmsdemonstratestronginterfacialadhesionandcanwithstandaweightofupto3kg
- 识别依据：显式性依据：R_IMP_DEFAULT
- 触发词命中：

| 规则 | 方向 | 命中词 | 跨度 | 解释 |
|---|---|---|---|---|
| R_IMP_DEFAULT | implicit | 默认 | 12-14 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |
| R_IMP_DEFAULT | implicit | 默认接受 | 12-16 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |


### 3.2 a02 · 

- 谁默认接受：外消旋共组装力学研究默认接受
- 从未被检验的证据：弹性模量提升未在宏观粘接强度指标上被检验，未证明刚度增益可外推为粘接力增益
- 与主问题相关：是（来自录入字段，程序不代为判定）
- 类别：`definitional`／显式性：`implicit`／极性：`affirm`
- 可检验性：`directly_testable`（打分 1.0000）／影响范围：`moderate`（打分 0.2750，可达论断 1 个）
- 状态：`registered`
- 可操作检验建议：对同手性与外消旋薄膜在相同基底上测搭接剪切强度，检验模量差异是否伴随粘接力同向变化
- 来源定位：doc_id=DOPA，page=1，paragraph=1，kind=document
- 原文引句：whose oxidation products have increased binding energy, resulting in stronger intermolecular forces, which significantly increases the elastic modulus
- 逐字校验：quote_verified=是，offset=84，matched=whoseoxidationproductshaveincreasedbindingenergy,resultinginstrongerintermolecularforces,whichsignificantlyincreasestheelasticmodulus
- 识别依据：显式性依据：R_IMP_DEFAULT
- 触发词命中：

| 规则 | 方向 | 命中词 | 跨度 | 解释 |
|---|---|---|---|---|
| R_IMP_DEFAULT | implicit | 默认 | 11-13 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |
| R_IMP_DEFAULT | implicit | 默认接受 | 11-15 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |


### 3.3 a03 · 

- 谁默认接受：方向性粘附与手性材料研究默认接受
- 从未被检验的证据：未在同一材料中跨尺度对照宏观取向与分子手性取向对粘附的贡献
- 与主问题相关：是（来自录入字段，程序不代为判定）
- 类别：`generalization`／显式性：`implicit`／极性：`affirm`
- 可检验性：`directly_testable`（打分 1.0000）／影响范围：`moderate`（打分 0.2750，可达论断 1 个）
- 状态：`registered`
- 可操作检验建议：构筑同时具备宏观取向与分子手性的样品，做二因子实验分离两种取向对粘接强度的效应
- 来源定位：doc_id=ORIENT-GROOVE，page=1，paragraph=1，kind=document
- 原文引句：the strongest adhesion appears when the grooves are parallel to each other, while the weakest adhesion exists at a perpendicular crossing contact
- 逐字校验：quote_verified=是，offset=0，matched=thestrongestadhesionappearswhenthegroovesareparalleltoeachother,whiletheweakestadhesionexistsataperpendicularcrossingcontact
- 识别依据：显式性依据：R_IMP_DEFAULT
- 触发词命中：

| 规则 | 方向 | 命中词 | 跨度 | 解释 |
|---|---|---|---|---|
| R_IMP_DEFAULT | implicit | 默认 | 13-15 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |
| R_IMP_DEFAULT | implicit | 默认接受 | 13-17 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |


### 3.4 a04 · 

- 谁默认接受：LCE 压敏胶建模与评测默认接受
- 从未被检验的证据：tack 能方向性未在服役剥离或剪切工况下被检验，未报告与实际接头强度的一致性
- 与主问题相关：是（来自录入字段，程序不代为判定）
- 类别：`methodological`／显式性：`implicit`／极性：`affirm`
- 可检验性：`directly_testable`（打分 1.0000）／影响范围：`moderate`（打分 0.2750，可达论断 1 个）
- 状态：`registered`
- 可操作检验建议：对同一 LCE 材料同时做探针 tack 与实际 180 度剥离、搭接剪切测试，比较方向效应一致性
- 来源定位：doc_id=ORIENT-LCE，page=1，paragraph=1，kind=document
- 原文引句：The tack energy is larger in the parallel alignment than the isotropic case by over a factor of two
- 逐字校验：quote_verified=是，offset=0，matched=Thetackenergyislargerintheparallelalignmentthantheisotropiccasebyoverafactoroftwo
- 识别依据：显式性依据：R_IMP_DEFAULT
- 触发词命中：

| 规则 | 方向 | 命中词 | 跨度 | 解释 |
|---|---|---|---|---|
| R_IMP_DEFAULT | implicit | 默认 | 13-15 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |
| R_IMP_DEFAULT | implicit | 默认接受 | 13-17 | 出现『默认/按默认』措辞，提示该前提被默认接受而未加论证 |
| R_NEG_UNTESTED | negation | 未报告 | 43-46 | 出现『未检验/未做/未报告』措辞，提示该前提从未被检验 |


## 4. 来源定位与逐字校验汇总

| 编号 | 文档 | 页/段 | 引句 | 逐字命中 | 偏移量 |
|---|---|---|---|---|---|
| a01 | P01 | 1/1 | Homochiral films demonstrate strong interfacial adhesion and can withstand a weight of up to 3 kg | 是 | 0 |
| a02 | DOPA | 1/1 | whose oxidation products have increased binding energy, resulting in stronger intermolecular forces, which significantly increases the elastic modulus | 是 | 84 |
| a03 | ORIENT-GROOVE | 1/1 | the strongest adhesion appears when the grooves are parallel to each other, while the weakest adhesion exists at a perpendicular crossing contact | 是 | 0 |
| a04 | ORIENT-LCE | 1/1 | The tack energy is larger in the parallel alignment than the isotropic case by over a factor of two | 是 | 0 |

> 逐字校验口径：去除全部空白后，引句必须作为连续子串精确出现在给定文档的段落原文中；未命中者状态标为「待核」。

## 5. 假设-论断依赖有向图

- 节点数：7；边数：5；是否有环：否
- 环检测：未检测到有向环（DFS 三色标记）
- 拓扑序（Kahn，字典序稳定）：a01 -> a02 -> a03 -> a04 -> c1 -> c2 -> c3

| 起点 | 终点 | 边类型 |
|---|---|---|
| a01 | c1 | supports |
| a02 | c2 | supports |
| a03 | c3 | supports |
| a04 | c3 | supports |
| a01 | a02 | depends_on |

| 节点 | 最长路径层级 |
|---|---|
| a01 | 0 |
| a02 | 1 |
| a03 | 0 |
| a04 | 0 |
| c1 | 1 |
| c2 | 2 |
| c3 | 1 |

## 6. 可检验性与影响范围矩阵

| 编号 | 可检验性 | 检验打分 | 影响范围 | 影响打分 | 可达论断数 | 关键链 | 状态 |
|---|---|---|---|---|---|---|---|
| a01 | directly_testable | 1.0000 | critical | 0.8000 | 2 | 是 | registered |
| a02 | directly_testable | 1.0000 | moderate | 0.2750 | 1 | 否 | registered |
| a03 | directly_testable | 1.0000 | moderate | 0.2750 | 1 | 否 | registered |
| a04 | directly_testable | 1.0000 | moderate | 0.2750 | 1 | 否 | registered |

影响分数分位数（供相对位置参考，非研究判定）：

| 分位 | 影响分数 |
|---|---|
| 0.00 | 0.2750 |
| 0.25 | 0.2750 |
| 0.50 | 0.2750 |
| 0.75 | 0.4062 |
| 1.00 | 0.8000 |

## 7. 相互矛盾的假设对

未检测到满足条件的相互矛盾假设对。

## 8. 待核清单（证据不足，非臆断）

无待核条目。

## 9. 显式/隐含区分说明

显式性由规则引擎对「默认/隐含/惯例/显然」等隐式线索与「明确假设/显式声明」等显式线索的加权聚合得到；两者都出现且权重相当记为 mixed，无线索记为 unspecified，后者会触发「待核」判定。触发词逐条列于第 3 节，可复核。

## 10. 验收标准与程序化断言口径

> 原始验收标准：每条假设注明「谁默认接受」「从未被检验的证据」；与主问题相关

验收断言逐条在 acceptance() 中基于本产物与结构化 JSON/CSV 的真实内容重新计算，覆盖：谁默认接受、从未被检验的证据、与主问题相关、分类体系、逐字校验绑定、依赖图无环、拓扑序覆盖全部节点、矛盾对一致性、CSV 行数、JSON 往返、待核均有理由、内嵌自测全通过、报告含全部假设与数据血缘。

## 11. 口径与限制

- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，其产物不是科研证据，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 inputs/ 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
- 规则命中、可检验性、影响分级、矛盾对均为可解释的计算结果，不代替研究者对假设是否成立作出判定。
