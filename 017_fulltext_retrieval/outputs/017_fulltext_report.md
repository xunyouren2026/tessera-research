# 017 fulltext_retrieval · 全文获取与完整性登记报告

> 本报告由程序依据本次输入材料与磁盘真实字节生成，不手写研究结论；自检产物不是科研证据。

## 1. 步骤规格与数据来源

| 字段 | 值 |
|---|---|
| 步骤 | 017/100 |
| 职责 | 获取全文，记录无法获取篇目及原因 |
| 输入 | 016 纳入列表 |
| 输出 | 全文库 + 未获取清单 |
| 主产物 | outputs/017_fulltexts/ |
| 验收标准 | 未获取每篇记录原因（付费/无电子版/语言）；获取率透明报告 |
| 数据来源 | RESEARCHER_INPUT |
| 来源标签 | 004 精读矩阵 12 篇 + PMC OA 真实全文抓取 |
| 参考日期 | 2026-11-17 |
| 材料声明 | 非合成材料：12 篇篇目逐条来自 004 手性-粘附精读矩阵（真实 DOI 与题名）。其中 P03、P06 的全文为 2026-11-17 从 PMC Open Access 真实抓取的结构化正文（分别 33732/55723 字符），来源 URL 与 CC BY 许可证如实登记；其余 10 篇在 004 阶段仅取得摘要级证据、未获得合法开放全文，按 paywall/not_acquired 如实登记并标可重试，绝不编造正文。本步为全文获取台账，不代表全文筛选或数据提取结论。 |

## 2. 逐篇获取台账

| 编号 | 标题 | 状态 | 原因 | 机读标识 | 全文文件 | SHA-256(前12) | 字节 | 校验 |
|---|---|---|---|---|---|---|---|---|
| P01 | Chirality‐Driven Adhesion: Enantioselectivity at the Surface of Fluorous Binaphthyl Amphiphile Films | 未获取 | 付费墙 | doi:10.1002/adma.73961#38 | - | - | - | 不适用 |
| P02 | Solvent-Driven Competition of Chirality Transfer in Cyanostilbene-Based Dipeptide Amphiphiles and Correlating Supramolecular Helicity with Cell Proliferation | 未获取 | 付费墙 | doi:10.1021/acs.langmuir.5c06186#27 | - | - | - | 不适用 |
| P03 | Programmable Helical Periodicity in Single‐Component Supramolecular Nanofibers for Pitch‐Regulated Cellular Response | 已获取 | - | doi:10.1002/smll.74236#00 | P03.md | ede3bb3a464c | 34201 | 通过 |
| P04 | Self-Sorted Chiral Nanofibrous Hydrogels for Enhanced Osteoarthritis Cartilage Regeneration | 未获取 | 付费墙 | doi:10.1021/acsami.4c21021#04 | - | - | - | 不适用 |
| P05 | Colloidal Supramolecular Cross-Linkers: A Versatile Platform for Physical Condensation of Oligopeptide Segments into All-Underwater Adhesives | 未获取 | 付费墙 | doi:10.1021/acs.nanolett.5c02173#25 | - | - | - | 不适用 |
| P06 | Strain-engineered fabrication of high-density aligned graphene-based nanoscrolls via UV-tunable adhesive tapes | 已获取 | - | doi:10.1038/s41467-026-78264-8#77 | P06.md | 7226ca89c48b | 55852 | 通过 |
| P07 | Single-Helical Dopamine-g-Curdlan Hydrogels Showing High Adhesiveness and Injectability | 未获取 | 付费墙 | doi:10.1021/acsabm.6c00819#84 | - | - | - | 不适用 |
| P08 | Transient chirality in the gelation of adhesive spinner monolayers | 未获取 | 付费墙 | doi:10.1038/s42005-025-02362-0#22 | - | - | - | 不适用 |
| P09 | Sequence-Regulated Adhesion of Poly(diethyl glycolide- alt -β-butyrolactone) Synthesized via Enantiomorphic Site-Assisted Stereospecific Alternating Copolymerization | 未获取 | 付费墙 | doi:10.1021/jacs.6c18274#90 | - | - | - | 不适用 |
| P10 | Confined Chiral Center Stacking Induced Twisted Silica Nanoribbons for Tumor Cell Proliferation Regulation | 未获取 | 付费墙 | doi:10.1002/anie.202522375#77 | - | - | - | 不适用 |
| P11 | pH-Sensitive Release of Functionalized Chiral Carbon Dots from PLGA Coatings on Titanium Alloys for Biomedical Applications | 未获取 | 付费墙 | doi:10.3390/polym17192667#50 | - | - | - | 不适用 |
| P12 | Chiral Engineered Biomaterials: New Frontiers in Cellular Fate Regulation for Regenerative Medicine | 未获取 | 付费墙 | doi:10.1002/adfm.202419610#78 | - | - | - | 不适用 |

## 3. 获取率与覆盖率（分母口径透明）

| 指标 | 口径 | 数值 |
|---|---|---|
| 篇目总数 | 全部记录 | 12 |
| 已获取篇目 | status=acquired | 2 |
| 哈希校验通过篇目 | 已获取且文件校验通过 | 2 |
| 获取率 | 已获取 / 篇目总数 | 0.166667 |
| 校验获取率 | 校验通过篇目 / 篇目总数 | 0.166667 |
| 应获取口径篇目 | 总数 - 不可获取 | 12 |
| 应获取覆盖率 | 已获取 / 应获取口径篇目 | 0.166667 |
| 不可获取率 | 不可获取 / 篇目总数 | 0 |

## 4. 缺失原因分布

| 原因码 | 含义 | 篇数 |
|---|---|---|
| paywall | 付费墙 | 10 |

## 5. 重复文献标识检测

| 共享标识键 | 涉及编号 |
|---|---|
| 未发现重复 | - |

## 6. 清单守恒复核

| 检查项 | 值 |
|---|---|
| 记录数 | 12 |
| 唯一编号数 | 12 |
| 已获取篇目 | 2 |
| 被引用文件数 | 2 |
| 磁盘登记文件数 | 2 |
| 校验通过篇目 | 2 |
| 缺失引用 | 无 |
| 孤儿文件 | 无 |
| 是否守恒 | 是 |

## 7. 文件哈希清单（来自 _index.json）

| 文件 | SHA-256 | 字节 | 复核 |
|---|---|---|---|
| P03.md | ede3bb3a464c2c784f16da0dca13233c38afb680e6fce3c89beabe5e5bf2fdb5 | 34201 | 通过 |
| P06.md | 7226ca89c48b04f8c9803dbf00fd2fc2929e23649ee734c32aa1d57f69b17a2c | 55852 | 通过 |


- 哈希之哈希（digest_of_digests）：`35ca259e113fb14b77e39c97f19edbc82b66780507b7ec11cafcf0919b057eea`

## 8. 验收标准原文与口径说明

- 验收标准原文：未获取每篇记录原因（付费/无电子版/语言）；获取率透明报告
- 标识符解析与校验位只证明该标识可机读，不等于文献元数据已联网核实。
- 来源许可标签（license_tag）原样登记，程序不解释其法律含义。
- 不可获取篇目的最终判定、付费采购与馆际互借由研究者完成；程序只把台账推进到待验证。
- 自检模式产物携带 SYNTHETIC_SELFTEST 血缘标记，不作为科研结论。
