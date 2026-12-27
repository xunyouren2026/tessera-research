# 097 学位论文整合稿（Thesis Integration Draft）

> 题名：Synthetic Thesis On Integration
> 作者：Synthetic Candidate A
> 生成时间（UTC）：2026-12-27T05:44:02+00:00
> 数据来源：SYNTHETIC_SELFTEST；运行模式：selftest
> 总体状态：integrated
> 叙事统一度：1.0
> 指纹（SHA-256）：f67489061bb964f6d4dc60235cdaed2eb980e8202cb83115de16b1ecf5e7ebe1

## 0. 核对声明与边界

- 叙事线索标记：`NARRATIVE-CHAIN: EVERY CHAPTER ADDRESSES A CORE QUESTION AND HANDS OVER TO THE NEXT`
- 去重标记：`NOT-A-PAPER-SALAD: CROSS-CHAPTER DUPLICATE PARAGRAPHS MUST BE REMOVED`
- 未发表标注标记：`UNPUBLISHED-WORK-LABEL: UNPUBLISHED CHAPTERS CARRY A VISIBLE LABEL`
- 致谢标记：`ACKNOWLEDGEMENT: ALL REQUIRED ELEMENTS MUST BE PRESENT AND NON-EMPTY`
- 补充实验标记：`SUPPLEMENT: STEP 094 ADDITIONAL EXPERIMENTS ARE INTEGRATED`
- 本程序只做学位论文的**结构层整合核对**（叙事承接、核心问题回指、重复内容、未发表标注、致谢要素），不评价学术贡献本身，也不替作者与导师撰写研究结论。
- 上游 094 补充实验的可用性按实际读取情况如实记录：缺失时记为不可用，不以任何方式推断或补写其内容。
- SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE：本产物由合成自检材料生成，用于验证代码路径，不构成任何研究证据。

## 1. 核心问题清单

| 问题编号 | 陈述 | 关键词 | 承接的上游问题 | 被哪些章节回指 |
|---|---|---|---|---|
| Q1 | Synthetic primary question about the registry | alpha、registry | - | C1 |
| Q2 | Synthetic secondary question about the sweep | gamma、sweep | Q1 | C2 |
| Q3 | Synthetic tertiary question about handover | delta、handover | Q2 | C3、S1 |


## 2. 章节回指表

| 章号 | 章节编号 | 章节标题 | 回指核心问题 | 问题已登记 | 正文出现回指标记 | 发表状态 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | C1 | Synthetic Chapter One | Q1 | 是 | 是 | 已发表 | 章节 C1 在正文中显式回指了核心问题 Q1 |
| 2 | C2 | Synthetic Chapter Two | Q2 | 是 | 是 | 未发表 | 章节 C2 在正文中显式回指了核心问题 Q2 |
| 3 | C3 | Synthetic Chapter Three | Q3 | 是 | 是 | 已发表 | 章节 C3 在正文中显式回指了核心问题 Q3 |
| S1 | S1 | Synthetic Supplement Section | Q3 | 是 | 是 | 未发表 | 章节 S1 在正文中显式回指了核心问题 Q3 |


## 3. 叙事线索（问题承接关系）

| 序号 | 前章 | 后章 | 承接关系 | 共享问题 | 承接的问题 | 关键词相似度 | 是否连通 | 说明 |
|---|---|---|---|---|---|---|---|---|
| 1 | C1 | C2 | 承接上一章的核心问题 | - | Q2 | 0.3333 | 是 | 章节「Synthetic Chapter One」→「Synthetic Chapter Two」的承接关系为承接上一章的核心问题（关键词相似度 0.3333） |
| 2 | C2 | C3 | 承接上一章的核心问题 | - | Q3 | 0.3333 | 是 | 章节「Synthetic Chapter Two」→「Synthetic Chapter Three」的承接关系为承接上一章的核心问题（关键词相似度 0.3333） |


跨章问题继承边：

| 前章 | 后章 | 后章回指的问题 | 所依赖的上游问题 | 依据 |
|---|---|---|---|---|
| C1 | C2 | Q2 | Q1 | depends_on |
| C2 | C3 | Q3 | Q2 | depends_on |


## 4. 重复内容核对（论文拼盘检查）

- 章对总数：3
- 命中近重复的章对：0
- 重复段落命中：0
- 唯一性：1.0

未检出跨章重复段落或近重复章节。

## 5. 未发表工作标注核对

| 章节编号 | 章节标题 | 发表状态 | 命中的标注词 | 有未发表说明 |
|---|---|---|---|---|
| C2 | Synthetic Chapter Two | 未发表 | UNPUBLISHED | 是 |
| S1 | Synthetic Supplement Section | 未发表 | UNPUBLISHED | 是 |


- 未发表类章节总数：2
- 已如实标注：2
- 未如实标注：0

## 6. 致谢

| 要素 | 条目数 | 内容 |
|---|---|---|
| 指导教师 | 1 | Synthetic Supervisor S |
| 合作导师/顾问 | 1 | Synthetic Advisor A |
| 经费资助 | 1 | Synthetic Grant G |
| 数据与材料来源 | 1 | Synthetic Data Depot D |
| 家人 | 1 | Synthetic Family F |
| 同门与协作同学 | 1 | Synthetic Colleague C |


Synthetic acknowledgement statement.

## 7. 补充实验章节（来自 094）

- 上游 094 可用：True
- 上游路径：094_supplementary_experiments/outputs/094_supplementary
- 上游说明：目录型上游，含 8 个文件
- 不可用原因：-
- 补入的补充章节数：1

### S1 Synthetic Supplement Section

- 回指核心问题：Q3
- 发表状态：未发表
- [UNPUBLISHED / 未发表工作标注] Synthetic note: extra batch embargoed.

This synthetic supplement addresses core question Q3 and is flagged UNPUBLISHED while the extra measurement batch is still under embargo.

The extra batch reuses the frozen instrumentation layout, so the archived measurements remain comparable with the earlier sweep outputs.

## 8. 学位论文正文（整合后）

### 1 Synthetic Chapter One

- 回指核心问题：Q1
- 发表状态：已发表

This synthetic chapter addresses core question Q1. It records the sampling plan, the registry conventions, and the frozen protocol reference used by every synthetic cohort.

The registration discipline is fixed before data collection begins, so later chapters can cite the same identifiers without renegotiation.

### 2 Synthetic Chapter Two

- 回指核心问题：Q2
- 发表状态：未发表
- [UNPUBLISHED / 未发表工作标注] Synthetic note: sweep material withheld.

This synthetic chapter addresses core question Q2 and carries the UNPUBLISHED marker for the sweep material that is not released yet.

The robustness sweep runs across three noise levels and keeps a deviation ledger for each synthetic run, where failed and incomplete runs are filed beside the successful ones.

### 3 Synthetic Chapter Three

- 回指核心问题：Q3
- 发表状态：已发表

This synthetic chapter addresses core question Q3 and closes the handover plan toward the follow-up study.

Boundary conditions are written out explicitly so that no later reader mistakes a narrow outcome for a general one, and the open questions stay listed until the follow-up work is actually finished.

## 9. 问题清单

本次整合未发现阻断性问题或提示项。

## 10. 边界声明

1. 本程序只做学位论文的结构层整合核对，不评价学术贡献。
2. 未发表工作按录入的发表状态如实标注，不代作者判断可否公开。
3. 致谢要素按登记表齐备性检查，不代作者与导师签署致谢。
4. 上游 094 补充实验缺失时如实记为不可用，不推断其内容。
5. 自检模式使用合成材料，其产物不是研究证据。
