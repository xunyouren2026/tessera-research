# 步骤 081 目标期刊/会议遴选 · target_venue_selection

> 批次时间戳 `2026-12-27T04:27:28+00:00` · 数据基准日 `2026-11-16` · 数据来源 `SYNTHETIC_SELFTEST`
> 本文件由程序按结构化结果拼装：venue 属性、关键词、格式要求与稿件能力全部来自输入材料；程序不新增研究句子，也不代替研究者做投稿决策。

## 1. 口径与总览

- 步骤：081/100 · `target_venue_selection`
- 运行模式：`selftest`
- 职责：确定目标期刊/会议，下载模板与指南
- 输入：080 确认稿；本批读取 `081_input.json`
- 输出：目标 venue + 模板 + 指南摘要
- 验收：scope 匹配本研究成果；格式要求清单化；备选 venue 一个
- 批次时间戳：`2026-12-27T04:27:28+00:00` · 数据基准日：`2026-11-16`
- 数据来源：`SYNTHETIC_SELFTEST`（SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE）

| 口径项 | 数值 |
|---|---|
| 候选 venue | 5 |
| 其中期刊 / 会议 | 4 / 1 |
| 合格候选 | 3 |
| 不合格候选 | 2 |
| scope 通过硬门槛 | 3 |
| 类型兼容候选 | 4 |
| 主投 venue | SYNV01 |
| 备选 venue | SYNV03 |
| 主备分差 | 0.183544 |
| 主投必备格式项 | 3/5 |
| 必备缺口 | 2 |
| 格式清单条数 | 7 |
| 核心关键词命中 | 4/4 |
| 权重和 | 1 |
| 提醒级缺陷 | 3 |
| 阻断级缺陷 | 0 |

门禁状态：`ready_with_mandatory_gaps` — 主备已选定，但主投必备格式项仍有缺口，须先补齐

上游 080 确认稿：`可用` · 上游 080 记录可用，放行清单 2 条；输入未声明已放行主张编号，仅记录上游放行数量

| 权重项 | 权重 | 口径 |
|---|---|---|
| scope | 0.42 | 范围匹配（核心覆盖 + TF-IDF 余弦） |
| type | 0.12 | 稿件类型兼容 |
| format | 0.18 | 格式要求可满足度 |
| metrics | 0.16 | 计量指标（四分位 + 影响因子对数刻度） |
| policy | 0.12 | 投稿政策（OA / 费用 / 截止） |

| 阈值项 | 取值 | 用途 |
|---|---|---|
| min_scope_cosine | 0.1 | scope 余弦低于此值判为范围不匹配 |
| min_core_coverage | 0.34 | 核心关键词覆盖率低于此值判为范围不匹配 |
| min_candidates | 2 | 候选数量下限（含备选） |
| prep_days_min | 45 | 固定截止日期距基准日的最小准备天数 |
| max_primary_apc_usd | 2500 | 可承受 APC 上限（与稿件预算取较小者） |
| optional_format_weight | 0.5 | 可选项在格式可满足度中的权重 |
| idf_smoothing | 1 | TF-IDF 的 IDF 平滑系数 |
| min_format_items | 3 | venue 至少列出的格式要求条数 |

## 2. 稿件画像与主题关键词

| 稿件项 | 值 |
|---|---|
| 稿件编号 | MS-SYN-081 |
| 标题 | Synthetic profile for venue matching checks |
| 主领域 | synthetic analytical science |
| 成果类型 | research_article |
| 正文词数 | 8400 |
| 图 / 表 | 6 / 3 |
| 参考文献 | 62 |
| 偏好开放获取 | 是 |
| APC 预算（USD） | 2500 |
| 关键词数 / 核心词数 | 7 / 4 |

主题关键词（权重与核心标记均由输入给出，程序不调整）：

| 关键词 | 规范形 | 权重 | 核心 | 记号 |
|---|---|---|---|---|
| marker stability | marker stability | 0.95 | 是 | marker / stability |
| chromatographic fingerprint | chromatographic fingerprint | 0.9 | 是 | chromatographic / fingerprint |
| herbal matrix | herbal matrix | 0.8 | 是 | herbal / matrix |
| storage condition | storage condition | 0.7 | 是 | condition / storage |
| quality control | quality control | 0.65 | 否 | control / quality |
| method validation | method validation | 0.55 | 否 | method / validation |
| hplc | hplc | 0.6 | 否 | hplc |

方法词（参与 TF-IDF 文档构造，不参与核心覆盖判定）：

reversed phase separation、photodiode array detection

稿件能力登记（格式清单逐项核对的依据；缺键按未确认处理）：

| 能力键 | 当前值 |
|---|---|
| cover_letter | 具备 |
| data_availability_statement | 具备 |
| double_blind_manuscript | 不具备 |
| figure_tiff_600dpi | 不具备 |
| graphical_abstract | 不具备 |
| reference_style_vancouver | 具备 |
| structured_abstract | 具备 |
| supplementary_material | 具备 |
| word_limit_8000 | 具备 |

## 3. 候选 venue 与资格判定

候选资格先于打分：下表列出每个候选的硬门槛结论与原因代码。不合格候选不参与排序，但仍保留在打分表与 CSV 中备查。

| 编号 | 名称 | 类型 | 领域 | 影响因子 | 分区 | 关键词 Jaccard | 资格 | 原因代码 |
|---|---|---|---|---|---|---|---|---|
| SYNV01 | Synthetic Journal of Separation Studies | journal | synthetic analytical science | 3.8 | Q2 | 0.928571 | 合格 | — |
| SYNV02 | Synthetic Letters in Matrix Analysis | journal | synthetic natural product science | 2.4 | Q3 | 0.375 | 合格 | — |
| SYNV03 | Synthetic Journal of Chemometric Methods | journal | synthetic chemometrics | 4.6 | Q1 | 0.333333 | 合格 | — |
| SYNV04 | Synthetic Conference on Applied Measurement | conference | synthetic measurement science | 0 |  | 0.25 | 不合格 | ARTICLE_TYPE_INCOMPATIBLE、DEADLINE_TOO_SOON、SCOPE_MISMATCH |
| SYNV05 | Synthetic Journal of Energy Systems | journal | synthetic energy systems | 5.2 | Q1 | 0 | 不合格 | SCOPE_MISMATCH |

不合格候选 2 个，逐条原因：

| 编号 | 原因代码 | 含义 | 对应数值 |
|---|---|---|---|
| SYNV04 | ARTICLE_TYPE_INCOMPATIBLE | 稿件类型不在该 venue 收稿类型内 | 余弦 0.193202 / 核心覆盖 0 / 类型分 0 |
| SYNV04 | DEADLINE_TOO_SOON | 固定截止日期早于稿件准备窗 | 余弦 0.193202 / 核心覆盖 0 / 类型分 0 |
| SYNV04 | SCOPE_MISMATCH | scope 余弦或核心关键词覆盖低于阈值 | 余弦 0.193202 / 核心覆盖 0 / 类型分 0 |
| SYNV05 | SCOPE_MISMATCH | scope 余弦或核心关键词覆盖低于阈值 | 余弦 0 / 核心覆盖 0 / 类型分 1 |

## 4. 匹配打分矩阵

综合分 = Σ 权重 × 子分；子分均为 [0,1]。排序只作用于合格候选，排序键为总分降序、scope 余弦降序、必备项满足数降序、编号升序。

| 名次 | 编号 | scope 余弦 | 核心覆盖 | 权重覆盖 | scope 分 | 类型分 | 格式分 | 指标分 | 政策分 | 总分 | 资格 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | SYNV01 | 0.672074 | 1 | 1 | 0.852433 | 1 | 0.583333 | 0.793891 | 1 | 0.830045 | 合格 |
| 2 | SYNV03 | 0.25699 | 0.5 | 0.427184 | 0.390645 | 1 | 0.7 | 0.977686 | 0.666667 | 0.646501 | 合格 |
| 3 | SYNV02 | 0.294323 | 0.5 | 0.466019 | 0.407445 | 1 | 0.777778 | 0.568291 | 0.666667 | 0.602054 | 合格 |
| — | SYNV04 | 0.193202 | 0 | 0.23301 | 0.0869409 | 0 | 0.6 | 0 | 0.333333 | 0.184515 | 不合格 |
| — | SYNV05 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 1 | 0.58 | 不合格 |

主投候选的子分拆解（每一列都可从候选数据复算）：

| 子分 | 组成 | 取值 |
|---|---|---|
| scope | 0.55 × 核心覆盖 + 0.45 × 余弦 | 0.852433 |
| type | 类型精确命中=1，any=0.6，否则 0 | 1 |
| format | 必备项权重 1、可选项按阈值加权 | 0.583333 |
| metrics | 0.6 × 分区 + 0.4 × 影响因子对数刻度 | 0.793891 |
| policy | OA / APC / 截止三项布尔均值 | 1 |
| total | 五项加权和 | 0.830045 |

| 政策分项 | 取值 | 口径 |
|---|---|---|
| OA 一致 | 1 | 稿件偏好 OA 时要求 venue 支持 OA |
| APC 可承受 | 1 | venue APC 不超过预算与全局限额的较小者 |
| 截止可行 | 1 | 固定截止需晚于基准日 + 45 天 |

## 5. 主投与备选选择

| 角色 | 编号 | 名称 | 总分 | 名次 |
|---|---|---|---|---|
| 主投 | SYNV01 | Synthetic Journal of Separation Studies | 0.830045 | 1 |
| 备选 | SYNV03 | Synthetic Journal of Chemometric Methods | 0.646501 | 2 |

主投选择依据（由数据直接生成，不含价值判断）：

- scope 余弦 0.672074，核心关键词命中 4/4，权重覆盖 1
- 命中的核心关键词：marker stability、chromatographic fingerprint、herbal matrix、storage condition
- 类型分 1（稿件类型 `research_article`，venue 收稿类型 research_article、review）
- 格式可满足度 0.583333，必备项满足 3/5
- 计量子分 0.793891（分区 Q2，影响因子 3.8）
- 政策子分 1（OA 一致 1、APC 可承受 1、截止可行 1）
- 领先备选 SYNV03 总分 0.183544

备选的用途：主投被拒或格式无法在截止前满足时按同一清单改投；备选的格式要求尚未展开为清单，切换前需重跑本步。

## 6. 主投 venue 格式要求清单

主投格式要求共 7 条（必备 5、可选 2）；必备项满足 3 条，缺口 2 条。

| 序 | 编号 | 格式要求 | 类别 | 级别 | 能力键 | 当前状态 | 动作 |
|---|---|---|---|---|---|---|---|
| 1 | F01 | 双盲稿件正文 | review_model | 必备 | double_blind_manuscript | 未满足（能力标记为否） | 补齐能力 double_blind_manuscript 以满足 F01 |
| 2 | F02 | 结构式摘要 250 词以内 | front_matter | 必备 | structured_abstract | 已满足（按稿件能力标记） | 保持现状，投稿前按官方模板复核一次 |
| 3 | F03 | 正文 8000 词以内 | length | 必备 | word_limit_8000 | 已满足（按稿件能力标记） | 保持现状，投稿前按官方模板复核一次 |
| 4 | F04 | 图件 600 dpi TIFF | figures | 必备 | figure_tiff_600dpi | 未满足（能力标记为否） | 补齐能力 figure_tiff_600dpi 以满足 F04 |
| 5 | F05 | 数据可得性声明 | statements | 必备 | data_availability_statement | 已满足（按稿件能力标记） | 保持现状，投稿前按官方模板复核一次 |
| 6 | F06 | Vancouver 参考文献格式 | references | 可选 | reference_style_vancouver | 已满足（按稿件能力标记） | 保持现状，投稿前按官方模板复核一次 |
| 7 | F07 | 图文摘要 5×13 cm | figures | 可选 | graphical_abstract | 未满足（能力标记为否） | 补齐能力 graphical_abstract 以满足 F07 |

必备项缺口（未满足即不能按该 venue 定稿）：

| 编号 | 格式要求 | 状态 | 动作 |
|---|---|---|---|
| F01 | 双盲稿件正文 | 未满足（能力标记为否） | 补齐能力 double_blind_manuscript 以满足 F01 |
| F04 | 图件 600 dpi TIFF | 未满足（能力标记为否） | 补齐能力 figure_tiff_600dpi 以满足 F04 |

## 7. 模板与指南摘要

指南摘要只汇总输入中给出的字段，不做任何联网抓取；摘要哈希用于确认下游引用的是同一版本登记。

| 摘要项 | 值 |
|---|---|
| venue | SYNV01 / Synthetic Journal of Separation Studies |
| 指南字段数 | 5 |
| 指南字段 | abstract_limit_words、figure_format、reference_style、supplementary_allowed、word_limit |
| 格式要求条数 | 7 |
| 必备 / 可选 | 5 / 2 |
| 要求类别 | figures、front_matter、length、references、review_model、statements |
| 模板来源完整度 | 1 |
| 摘要 SHA-256 | `174bba5aac0926dd6bcee057cf7a98881aeb591fc8e2fa1161ba4e19f97afae3` |

指南字段明细：

| 字段 | 值 |
|---|---|
| abstract_limit_words | 250 |
| figure_format | TIFF 600 dpi |
| reference_style | Vancouver |
| supplementary_allowed | True |
| word_limit | 8000 |

模板来源登记：

| 部件 | 来源标识 | 状态 |
|---|---|---|
| LaTeX 模板包 | synthetic://author-kit/latex | 已登记 |
| Word 模板 | synthetic://author-kit/docx | 已登记 |
| 作者指南 | synthetic://author-kit/guide | 已登记 |

程序不联网下载模板：来源标识为输入原样登记，下载、版本与许可证核对必须由研究者按 venue 官方站点完成；本报告不声称模板已获取或已适配。

## 8. 数据血缘与独立复核

数据血缘（程序从这些文件读取数据，产物可追溯到具体字节）：

| 来源 | 路径 | 行数 | SHA-256 | 类型 |
|---|---|---|---|---|
| 081_input | selftest_inputs/081_input.json | 1 | `19d03595e99881b45f51a89824f84c09640cc62b0167ec674baab741bfb6c7db` | SYNTHETIC_SELFTEST |
| upstream_080 | 080_discussion_approval/outputs/080_approval.md | 1 | `6da08e4a8c1d5583459e56294de8fb4260f67f4e908155979b8fb14ef8ff83a5` | UPSTREAM_STEP_080 |

| 上游项 | 值 |
|---|---|
| 步骤 | 80 |
| 可用 | True |
| 产物路径 | 080_discussion_approval/outputs/080_approval.md |
| 记录可解析 | True |
| 放行清单条数 | 2 |
| 门禁状态 | evidence_mismatch |
| 交叉核对 | False |
| 说明 | 上游 080 记录可用，放行清单 2 条；输入未声明已放行主张编号，仅记录上游放行数量 |

| 复核项 | 结果 |
|---|---|
| 独立重算 | True |
| 重算差异条数 | 0 |
| 重算候选数 | 5 |
| 重算清单条数 | 7 |
| 选择指纹 | `56886e14f0aa0fbd913a634ef96c9fc2c6e90c8d91c6bfeb6f1f99e7323a75b9` |
| 指纹一致性 | True |

记录级缺陷清单（由候选数据与产物状态算出，不写死）：

| 代码 | 级别 | 对象 | 说明 |
|---|---|---|---|
| APC_OVER_BUDGET | warning | SYNV03 | venue SYNV03 的 APC 2900 超过可承受上限 2500 |
| LOW_ACCEPTANCE_RATE | warning | SYNV05 | venue SYNV05 接收率 0.120 低于 0.15，仅作风险提示，不计入总分 |
| QUARTILE_UNKNOWN | warning | SYNV04 | venue SYNV04 的分区 '' 不在 Q1/Q2/Q3/Q4 内，计量子分只按影响因子计算 |

本次产物哈希（写入结构化记录，供下游核对）：

| 产物 | SHA-256 |
|---|---|
| 081_candidate_scores.csv | `05ca8b288b3499d3144428abcc345a3e9145fb274bf4d36cacb7443a2a592029` |
| 081_format_checklist.csv | `d108807a6fb5a3df9658d94acdc7eafc96390fa7b3d673e3689d784ceb5c2c14` |
| 081_self_test.json | `80241de5d663c12f08043343bde49a8dac9d3815a57c7edc9604db49c445322a` |
| 081_template_manifest.json | `ca8086da5d8e039a476cf062a4310e04e5ad7c0b583b7440a6eb8e2e283bbe2f` |

## 9. 后续动作与人工职责

共生成 4 条后续动作，按类型直接映射，不做模糊措辞。

| 动作 | 类型 | 对象 | 责任人 | 说明 |
|---|---|---|---|---|
| AV-001 | format_gap | F01 | 作者 | 补齐能力 double_blind_manuscript 以满足 F01 |
| AV-002 | format_gap | F04 | 作者 | 补齐能力 figure_tiff_600dpi 以满足 F04 |
| AV-003 | format_optional | F07 | 作者 | 补齐能力 graphical_abstract 以满足 F07 |
| AV-004 | backup_keep | SYNV03 | 作者 | 保留备选；若主投被拒或截止不可行，切换前需以该备选为输入重跑本步生成其格式清单 |

人工职责边界：

| 事项 | 由谁完成 | 程序做了什么 |
|---|---|---|
| 最终投哪一本 | 作者与导师 | 给出可复算排序、主备与分差，不代替决策 |
| 获取模板与核对版本 | 作者 | 登记来源标识与缺失项，不联网、不伪造链接 |
| 确认稿件是否满足格式项 | 作者 | 按能力键复算状态，缺键标未确认，不写成已满足 |
| 向备选切换 | 作者 | 保留备选编号，切换后需重跑本步生成新清单 |

## 10. 验收口径逐条自检

| 验收口径 | 本批证据 | 结论 |
|---|---|---|
| scope 匹配本研究成果 | 主投余弦 0.672074（阈值 0.1）、核心覆盖 1（阈值 0.34）、命中核心词 4 个 | 达成 |
| 格式要求清单化 | 清单 7 条，覆盖主投声明 7 条，每条带状态与动作 | 达成 |
| 备选 venue 一个 | 备选 `SYNV03`（名次 2，总分 0.646501） | 达成 |

本批门禁：`ready_with_mandatory_gaps` — 主备已选定，但主投必备格式项仍有缺口，须先补齐
