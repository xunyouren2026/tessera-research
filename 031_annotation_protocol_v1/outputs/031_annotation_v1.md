# 标注手册 v1.0.0：胶原基粘接材料搭接剪切断口失效模式标注手册 v1.0（本课题设计稿）

- 步骤：031/100 · annotation_protocol_v1
- 生成时间（UTC）：2026-12-27T04:37:20+00:00
- 版本号：v1.0.0（原始 v1.0.0）
- 协议指纹（SHA-256）：`1c3f708869135ad636efb3fbf3b42d1d1aeb4406687f087bac5135a057c470ea`
- 数据来源：RESEARCHER_INPUT
- 数据声明：非合成材料，但不是已采集的真实观测数据：本标注手册由研究者（research_agent 代执行，非导师本人）为本课题『手性比例与方向对胶原基粘接材料搭接剪切粘接强度的影响』设计，用于规划 DS01 自建实验中搭接剪切试片断口失效模式的人工判读任务，并直接衔接到 032 的双人预标注（Cohen's kappa）。标签定义属材料粘接失效分析的领域约定与本研究的设计假设，尚未经真实试片判读校验；全部示例（source=protocol-illustrative，locator=031-EX-xx:Lx）均为教学示例（illustrative design examples），不是真实观测数据、不是已核验文献引文、不构成真实实验结论，不得伪造文献页码或实验记录定位。血缘承接本课题真实上游 028 条件设计（5 条件/120 例/seed=20261118）、029 数据源设计（DS01 自建实验，9 字段↔9 变量一一对应），以及 026 变量操作化（V04=搭接剪切粘接强度 kPa）、027 预注册冻结（M01=tau_homo/tau_rac）、030 功效分析（d=0.5 规划假设下 n=64/组，如实记录 028 的 24 例/条件功效不足）。诚信披露：026/027/028/029/030 的 SKILL.md 标注上游为『007 假设』，但 007 产物实际主题是『检索增强/RAG 事实性错误率』，与本课题无关；本步一律引用本课题 021-029 真实编号，不冒充 007。027 变量表交叉核验为 LOCAL_REGISTRY_FALLBACK。任何确认/审批均为研究者自审（research_agent 代执行，非导师本人），不构成真实导师或伦理审批。断口失效判读只是 tau 物理解读的辅助分类变量，不替代主指标本身。
- 标注对象：搭接剪切试片断口失效模式的单标签人工显微判读：把每个试片断裂后的断口形貌判为内聚失效(cohesive_failure)、界面失效(interfacial_failure)、混合失效(mixed_failure)或基材失效(substrate_failure)之一。该判读是 DS01 自建实验中真实需要人工完成的任务，直接决定主指标 V04 搭接剪切强度 tau 的物理解读（内聚受限/界面受限/基底受限），并为 032 的双人预标注一致性与 Cohen's kappa 提供离散分类对象。
- 可选上游血缘：028=可用，029=可用（缺失不作失败）

> 本文件由程序渲染；标签定义、正例、反例、边界规则与歧义流程均来自输入材料。程序不代写研究内容，不把格式校验说成质量达标。

> 原始验收标准：每个标签有定义+正例+反例+边界规则；歧义处理流程成文

## 1. 标签 schema 总览

| 标签 ID | 名称 | 定义字数 | 正例 | 反例 | 边界 | 非空边界 | 歧义引导 | 版本 | 父标签 | 互斥标签 |
|---|---|---|---|---|---|---|---|---|---|---|
| T01 | cohesive_failure | 84 | 2 | 2 | 3 | 3 | 有 | v1.0.0 | （顶层） | T02, T03, T04 |
| T02 | interfacial_failure | 79 | 2 | 2 | 3 | 3 | 有 | v1.0.0 | （顶层） | T01, T03, T04 |
| T03 | mixed_failure | 107 | 2 | 2 | 3 | 3 | 有 | v1.0.0 | （顶层） | T01, T02, T04 |
| T04 | substrate_failure | 75 | 2 | 2 | 3 | 3 | 有 | v1.0.0 | （顶层） | T01, T02, T03 |

schema 必备字段：id, name, definition, positive_examples, negative_examples, boundary_rules, ambiguity_guide, version。
四要素（缺任一即判不合格）：definition, positive_examples, negative_examples, boundary_rules。

## 2. 标签逐条定义（定义 / 正例 / 反例 / 边界规则 / 歧义引导）

### T01 · cohesive_failure（版本 v1.0.0）

**定义**：断裂主平面位于胶原基胶层内部，断口两侧基底均残留可见胶层、基底表面不可裸见；表明胶层本体强度是搭接剪切的主控环节，此时测得的 tau 主要反映胶层内聚强度而非界面结合。

**正例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 断口两侧均见乳白色胶原胶层残留，胶层被撕裂成纤维状，基底沟槽被胶填满不可见 | protocol-illustrative | 031-EX-01:L1 | 教学示例：两侧残胶、主平面在胶层内，非真实试片 |
| 1 | 显微下断口呈胶层本体拉丝与孔洞，两侧表面胶原特征峰强度相当 | protocol-illustrative | 031-EX-02:L1 | 教学示例：两侧残胶量相当，非真实观测/文献引文 |

**反例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 一侧基底露出抛光金属光泽、对侧为完整胶膜，界面分离清晰可辨 | protocol-illustrative | 031-EX-03:L1 | 教学示例：界面分离，应归 interfacial_failure |
| 1 | 断裂面贯穿基底本体，胶层仍粘附于两片基底表面且保持完整 | protocol-illustrative | 031-EX-04:L1 | 教学示例：基材断裂，应归 substrate_failure |

**边界规则**：

| 规则 ID | 规则文本 | 覆盖类别 |
|---|---|---|
| B01 | 判为内聚失效须断口主平面在胶层内部且两侧基底均残留可见胶层；仅单侧见残胶、对侧露出洁净基底者不归本类。 | scope |
| B02 | 内聚与界面残胶并存时，胶层内撕裂面积大于 60% 且连续者归本类；接近各半者归 mixed_failure，不重复计数。 | overlap |
| B03 | 基底本体先断裂导致胶层被整体剥离者，即使胶层表面粗糙也不归本类，应判 substrate_failure。 | exception |

**歧义引导**：残胶面积接近各半时先按 B02 量化，仍存疑进入歧义处理流程；不得自行改判为界面失效。

**关系**：父标签 = （顶层）；互斥标签 = T02, T03, T04。

### T02 · interfacial_failure（版本 v1.0.0）

**定义**：断裂主平面位于胶原基胶层与基底的界面，一侧基底露出无残胶的洁净区域、对侧胶膜基本完整；表明界面结合是本环节薄弱点，此时 tau 反映界面粘附而非胶层本体强度。

**正例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 一侧基底露出均匀抛光纹路且无残胶，对侧附着完整胶膜，界面分界线平直 | protocol-illustrative | 031-EX-05:L1 | 教学示例：界面洁净分离，非真实试片 |
| 1 | 断口能谱显示基底元素峰在一侧突增、胶原峰仅见于对侧，界面两侧成分截然分开 | protocol-illustrative | 031-EX-06:L1 | 教学示例：界面成分突变，非真实观测/文献引文 |

**反例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 两侧基底均覆盖等量撕裂胶层，胶本体呈纤维状拉丝 | protocol-illustrative | 031-EX-07:L1 | 教学示例：内聚主导，应归 cohesive_failure |
| 1 | 胶层仍完好粘附两侧，裂纹扩展进入基底本体使其一分为二 | protocol-illustrative | 031-EX-08:L1 | 教学示例：基材断裂，应归 substrate_failure |

**边界规则**：

| 规则 ID | 规则文本 | 覆盖类别 |
|---|---|---|
| B04 | 判为界面失效须断口沿胶-基底界面扩展且至少一侧基底露出无残胶洁净区；薄层均匀残胶覆盖不视为界面分离。 | scope |
| B05 | 界面与内聚特征并存时，界面洁净面积大于 60% 归本类，接近各半归 mixed_failure；与 B02 使用同一面积口径，避免重复计数。 | overlap |
| B06 | 若加载初期出现边缘脱粘但最终断口主平面在胶层内部，按最终断口判为 cohesive_failure，不以脱粘事件先后改判本类。 | temporal |

**歧义引导**：对薄层残胶是否算界面分离存疑时先查 B04 与 B05，仍存疑进入歧义处理流程。

**关系**：父标签 = （顶层）；互斥标签 = T01, T03, T04。

### T03 · mixed_failure（版本 v1.0.0）

**定义**：同一断口上胶层内聚撕裂与胶-基底界面分离并存且面积相当（各约 40% 至 60%），无法以单一主平面归类；本类是单标签协议下的折中类别，避免把混合形貌强行归入任一纯类，其 tau 解读须同时保留内聚与界面两种可能。

**正例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 断口约一半区域为胶层纤维状撕裂、另一半为露出基底的洁净界面，两种形貌连续交错各占近半 | protocol-illustrative | 031-EX-09:L1 | 教学示例：两形貌各半，非真实试片 |
| 1 | 同一试片不同象限分别呈现内聚残胶与界面洁净区，面积比约 55 比 45，无单一形貌过半 | protocol-illustrative | 031-EX-10:L1 | 教学示例：面积相当，非真实观测/文献引文 |

**反例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 断口九成以上为胶层内部撕裂，仅边缘少量界面分离 | protocol-illustrative | 031-EX-11:L1 | 教学示例：内聚主导，应归 cohesive_failure |
| 1 | 断口几乎全部沿界面分离，仅零星少量胶层残留 | protocol-illustrative | 031-EX-12:L1 | 教学示例：界面主导，应归 interfacial_failure |

**边界规则**：

| 规则 ID | 规则文本 | 覆盖类别 |
|---|---|---|
| B07 | 只有内聚与界面形貌面积均处于 40% 至 60% 且无明显主导时才归本类；任一类明显过半（大于 60%）应归对应纯类。 | scope |
| B08 | 本类与内聚、界面两类互斥，须先用 T01/T02 面积规则排除主导类再落入本类，避免同一断口被重复计数。 | overlap |
| B09 | 若混合形貌由制样缺陷（气泡、污染、涂布不匀）造成而非正常断裂扩展，应标记缺陷并进入歧义流程，不直接归本类。 | exception |

**歧义引导**：面积比例在 40%/60% 临界附近或疑为制样缺陷时，查 B07/B09 并进入歧义处理流程，禁止凭印象二选一。

**关系**：父标签 = （顶层）；互斥标签 = T01, T02, T04。

### T04 · substrate_failure（版本 v1.0.0）

**定义**：断裂主平面位于基底材料内部，胶层本身保持完整并粘附在断裂后的两片基底上；此时测得的 tau 受基底本体强度限制，不能解读为胶层内聚强度或界面粘附强度。

**正例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 基底沿沟槽根部断裂成两半，两断面上胶层连续完整未撕裂，破坏发生在基底本体 | protocol-illustrative | 031-EX-13:L1 | 教学示例：基底贯穿断裂，非真实试片 |
| 1 | 断口可见基底晶粒或纤维拔出形貌，胶层作为完整薄膜覆盖其上且无内聚撕裂痕迹 | protocol-illustrative | 031-EX-14:L1 | 教学示例：基底本体形貌，非真实观测/文献引文 |

**反例**：

| # | 文本 | 来源 | 定位 | 说明 |
|---|---|---|---|---|
| 0 | 基底表面洁净露出、对侧为完整胶膜，断裂沿胶-基底界面发生 | protocol-illustrative | 031-EX-15:L1 | 教学示例：界面失效，应归 interfacial_failure |
| 1 | 两侧基底均残留撕裂胶层，基底本体完好未断 | protocol-illustrative | 031-EX-16:L1 | 教学示例：内聚失效，应归 cohesive_failure |

**边界规则**：

| 规则 ID | 规则文本 | 覆盖类别 |
|---|---|---|
| B10 | 判为基材失效须见基底本体贯穿断裂痕迹（晶粒或纤维拔出、沟槽根部撕裂）且胶层完整；胶层整片剥离而基底未断者不归本类。 | scope |
| B11 | 基底断裂与胶层内聚同时可见时，以基底是否贯穿断裂为准：贯穿断裂归本类，仅表面浅层损伤仍按胶层形貌归类。 | overlap |
| B12 | 剥离过程中基底先出现浅表裂纹但最终主断口在胶层内者，按最终主断口归 cohesive_failure；本类仅记最终贯穿基底断裂。 | temporal |

**歧义引导**：浅表裂纹是否算贯穿断裂存疑时查 B10/B11/B12，仍存疑进入歧义处理流程，不得因基底可见就草率归本类。

**关系**：父标签 = （顶层）；互斥标签 = T01, T02, T03。

## 3. 歧义处理流程（触发条件 → 裁决人 → 裁决依据 → 归档）

**触发条件**：

1. 两名标注者对同一试片的断口主类判断不一致（如内聚 vs 混合）
2. 内聚与界面残胶面积落入 40% 至 60% 的临界带且难以量化（B02/B05/B07）
3. 断口形貌同时命中两个互斥标签的边界规则，或出现 B01-B12 未覆盖的新情形
4. 疑为制样缺陷（气泡、污染、涂布不匀、基底浅裂）造成而非正常断裂扩展（B09/B12）
5. 仅见单侧残胶或基底浅表裂纹，无法判断主平面位于胶层、界面还是基底

**裁决人**：第二标注员（资深，具材料失效分析背景）主持裁决；两人仍无法达成一致时提交研究者（research_agent 代执行，非导师本人）做自审裁决，不冒充真实导师或伦理审批。

**裁决依据**：

1. 标签定义（T01-T04）
2. 边界规则 B01-B12 与面积口径（60% 主导阈值、40%-60% 混合带）
3. 教学正反例对照（031-EX-01 至 031-EX-16，illustrative design examples，非真实数据）
4. 届时真实试片的断口显微图像与能谱原始记录（按 DS01 试片编号归档，本手册不含此类真实记录）
5. 上一轮分歧裁决记录（031_ambiguity_cases.json 按协议指纹归档）

**归档方式**：分歧案例写入 031_ambiguity_cases.json，关联当次协议指纹并标注裁决人、裁决依据与最终标签；示例来源一律为 protocol-illustrative / 031-EX-xx，不引用文献页码或实验记录定位。

**状态机**：初始态 `detected` → 终态 `archived`；状态列表：detected, clarifying, adjudicating, archived。

| 状态 | 允许的后继状态 |
|---|---|
| detected | clarifying |
| clarifying | adjudicating, detected |
| adjudicating | archived, clarifying |
| archived | （终态，拒绝一切动作） |

程序对一条歧义案例做了一次真实流转验证：

| 步 | 从 | 到 | 执行角色 | 裁决依据条目数 | 证据引用 |
|---|---|---|---|---|---|
| 1 | detected | clarifying | 标注者 | 0 | （无） |
| 2 | clarifying | adjudicating | 第二标注员（资深，具材料失效分析背景）主持裁决；两人仍无法达成一致时提交研究者（research_agent 代执行，非导师本人）做自审裁决，不冒充真实导师或伦理审批。 | 5 | （无） |
| 3 | adjudicating | archived | 第二标注员（资深，具材料失效分析背景）主持裁决；两人仍无法达成一致时提交研究者（research_agent 代执行，非导师本人）做自审裁决，不冒充真实导师或伦理审批。 | 0 | 分歧案例写入 031_ambiguity_cases.json，关联当次协议指纹并标注裁决人、裁决依据与最终标签；示例来源一律为 protocol-illustrative / 031-EX-xx，不引用文献页码或实验记录定位。 |

案例 ID `AMB-031-001` 终态状态为 `archived`；终态再次请求推进被拒：是（terminal_state_rejects_action）。

> 程序只把流程成文并验证状态机闭环，不代替裁决人作实质判断。

## 4. 标签四要素完整性校验

- 错误：0；警告：0
- 四要素完整度得分：1.0000

无结构校验问题。

## 5. 正例与反例冲突检测（含规范化后比对）

比对口径：NFKC + 小写 + 空白折叠的规范化相等；去标点仅留字母数字/汉字的激进规范化相等；以及编辑距离近似重复（阈值 0.92，仅警告）。

- 冲突记录数：0（其中硬冲突 0）

未发现同一文本同时作为正例与反例的情形。

## 6. 边界规则覆盖率与空规则检测

- 标签级覆盖率：1.0000（有非空边界规则的标签 / 全部标签）
- 类别覆盖率：1.0000（被覆盖类别 4 / 总类别 4）
- 覆盖类别：exception, overlap, scope, temporal
- 类别枚举：scope, overlap, exception, temporal
- 空规则数：0

| 标签 | 规则总数 | 非空规则 | 是否有规则 | 覆盖类别 |
|---|---|---|---|---|
| T01 | 3 | 3 | 是 | exception, overlap, scope |
| T02 | 3 | 3 | 是 | overlap, scope, temporal |
| T03 | 3 | 3 | 是 | exception, overlap, scope |
| T04 | 3 | 3 | 是 | overlap, scope, temporal |

## 7. 标签互斥 / 层级关系与冲突图

- 节点数：4；互斥边：6；层级边：0；连通分量：1
- 层级环：0；互斥不对称：0；祖先-互斥冲突：0；未知目标：0；自父节点：0

| 边类型 | 源 | 目标 |
|---|---|---|
| 互斥 | T01 | T02 |
| 互斥 | T01 | T03 |
| 互斥 | T01 | T04 |
| 互斥 | T02 | T03 |
| 互斥 | T02 | T04 |
| 互斥 | T03 | T04 |

连通分量：{T01, T02, T03, T04}。
## 8. 示例来源定位与可追溯性

- 示例总数：16；可追溯：16；缺失：0；覆盖率：1.0000
- provenance_key = SHA-256(source|locator|规范化文本) 前 16 位

| 标签 | 类别 | # | 来源 | 定位 | 有效 | 追溯键 |
|---|---|---|---|---|---|---|
| T01 | positive | 0 | protocol-illustrative | 031-EX-01:L1 | 是 | 665667b7a72ea1da |
| T01 | positive | 1 | protocol-illustrative | 031-EX-02:L1 | 是 | 8c2d33d380a7b8b4 |
| T01 | negative | 0 | protocol-illustrative | 031-EX-03:L1 | 是 | 5e97d5e79ae98d8c |
| T01 | negative | 1 | protocol-illustrative | 031-EX-04:L1 | 是 | ebaad784e8588f77 |
| T02 | positive | 0 | protocol-illustrative | 031-EX-05:L1 | 是 | 400f9f20778e0163 |
| T02 | positive | 1 | protocol-illustrative | 031-EX-06:L1 | 是 | 27a37d76fbf3ffb6 |
| T02 | negative | 0 | protocol-illustrative | 031-EX-07:L1 | 是 | 4ec63af3ed2bc4f0 |
| T02 | negative | 1 | protocol-illustrative | 031-EX-08:L1 | 是 | 0ecf6890b2366437 |
| T03 | positive | 0 | protocol-illustrative | 031-EX-09:L1 | 是 | c7f534f25c8d377d |
| T03 | positive | 1 | protocol-illustrative | 031-EX-10:L1 | 是 | 5b94f87facd1e2dc |
| T03 | negative | 0 | protocol-illustrative | 031-EX-11:L1 | 是 | a3229f24ef40f498 |
| T03 | negative | 1 | protocol-illustrative | 031-EX-12:L1 | 是 | ff8b3a922e13a4b4 |
| T04 | positive | 0 | protocol-illustrative | 031-EX-13:L1 | 是 | 0f581c16406f4c8f |
| T04 | positive | 1 | protocol-illustrative | 031-EX-14:L1 | 是 | 2317cede8283d56b |
| T04 | negative | 0 | protocol-illustrative | 031-EX-15:L1 | 是 | 9b1c571299e44e73 |
| T04 | negative | 1 | protocol-illustrative | 031-EX-16:L1 | 是 | 74980b4a86477cce |

## 9. 协议指纹与版本号

| 字段 | 值 |
|---|---|
| 原始版本号 | v1.0.0 |
| 归一化版本号 | v1.0.0 |
| 解析 (major, minor, patch) | [1, 0, 0] |
| 协议指纹 | 1c3f708869135ad636efb3fbf3b42d1d1aeb4406687f087bac5135a057c470ea |
| 指纹口径 | 规范化协议内容 → sort_keys JSON → SHA-256 |
| 版本比较基准 | vMAJOR.MINOR.PATCH，支持 bump major/minor/patch |

## 10. 程序化验收断言

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| every_tag_has_definition | 是 | 标签数 4，定义字数 [84, 79, 107, 75] | 031_protocol_v1.json |
| every_tag_has_positive_examples | 是 | 每个标签均有非空正例 | 031_protocol_v1.json |
| every_tag_has_negative_examples | 是 | 每个标签均有非空反例 | 031_protocol_v1.json |
| every_tag_has_boundary_rules | 是 | 每个标签均有非空边界规则 | 031_protocol_v1.json |
| four_elements_complete_no_gap | 是 | 四要素缺失/非法 0 条（缺任一即不合格） | 031_verification.json |
| no_positive_negative_conflict | 是 | 正例/反例硬冲突 0 条（含规范化与激进规范化比对） | 031_conflicts.json |
| boundary_tag_coverage_full | 是 | 标签级边界覆盖率 1.0000 | 031_boundary_coverage.json |
| no_empty_boundary_rules | 是 | 空边界规则 0 条 | 031_boundary_coverage.json |
| ambiguity_flow_four_parts_documented | 是 | 触发条件/裁决人/裁决依据/归档四要素齐全且状态机合法 | 031_annotation_v1.md |
| ambiguity_terminal_rejects_action | 是 | 终态 archived 再次推进被拒=True | 031_ambiguity_cases.json |
| relation_graph_no_cycles | 是 | 层级环 0 个 | 031_relations.jsonl |
| mutual_exclusion_symmetric | 是 | 互斥不对称 0 条 | 031_relations.jsonl |
| no_hierarchy_mutual_conflict | 是 | 祖先-互斥冲突/未知目标/自父节点合计 0 | 031_relations.jsonl |
| example_provenance_traceable | 是 | 可追溯示例 16/16 | 031_provenance.json |
| protocol_fingerprint_consistent | 是 | 指纹复算一致且为 64 位 sha256 摘要 | 031_protocol_v1.json |
| fingerprint_and_version_in_json | 是 | 结构化 JSON 含指纹与合法版本号 | 031_protocol_v1.json |
| protocol_json_roundtrip | 是 | 协议及全部 dataclass JSON 往返一致 | 031_protocol_v1.json |
| module_self_test_all_passed | 是 | 内嵌自测 117/117 通过 | 031_self_test.json |
| no_blocking_schema_errors | 是 | schema 错误 0 条 | 031_verification.json |
| report_contains_all_tags | 是 | Markdown 手册包含全部标签 ID 与名称 | 031_annotation_v1.md |
| report_declares_fingerprint_and_origin | 是 | 报告声明协议指纹与数据血缘 | 031_annotation_v1.md |
| tags_csv_row_count_matches | 是 | 标签 CSV 行数 4 应等于标签数 4 | 031_tags.csv |
| examples_csv_row_count_matches | 是 | 示例 CSV 行数 16 应等于示例数 16 | 031_examples.csv |
| relations_jsonl_parsable | 是 | 关系 JSONL 记录 7 条，均可按行解析 | 031_relations.jsonl |

## 11. 口径与边界说明

- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，产物不是科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求研究者录入 inputs/；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 四要素完整性、正反例冲突、边界覆盖、状态机、冲突图、来源定位、指纹均为本地可复算的结构校验，不代表外部事实已查证。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
