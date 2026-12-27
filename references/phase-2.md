# 阶段二：系统性文献综述与 PRISMA（013–025）

> 渐进披露第二层。单步细节看 `NNN_slug/SKILL.md`，一次只读一步。

## 这个阶段做什么

用可复现的检索协议建立文献证据链：协议→检索→去重→两轮筛选→结构化抽取→
聚类→共识/矛盾/隐含假设→综述稿→导师审阅。出口产物：`024_review_draft.md`。
这是 L2 取材智能（materializer）的主战场。

## 步骤链

| 步 | slug | 产物 | 职责 |
|---|---|---|---|
| 013 | search_strategy | `013_protocol.md` | 数据库/布尔式/时间窗/纳排标准 |
| 014 | search_execution | `014_raw_exports/` | 导出全部命中记录（目录型产物） |
| 015 | deduplication | `015_prisma_counts.json` | 去重，记录前后数量 |
| 016 | title_abstract_screening | `016_screening_ta.csv` | 第一轮标题摘要筛选 |
| 017 | fulltext_retrieval | `017_fulltexts/` | 获取全文，记录无法获取原因 |
| 018 | fulltext_screening | `018_screening_ft.csv` | 第二轮全文筛选 |
| 019 | structured_extraction | `019_extractions.json` | 每篇抽取问题/方法/数据/样本/结论/局限 |
| 020 | literature_clustering | `020_clusters.md` | 按问题类型与方法类型聚类 |
| 021 | consensus_identification | `021_consensus.md` | 识别 3-5 条领域共识 |
| 022 | contradiction_identification | `022_contradictions.json` | 矛盾点及样本/方法差异 |
| 023 | implicit_assumptions | `023_assumptions.md` | 未检验的默认假设 |
| 024 | review_synthesis | `024_review_draft.md` | 问题—共识—矛盾—空白综述 |
| 025 | supervisor_review_review | `025_review_notes.md` | 导师审阅（人工闸门） |

## 关键材料

- 013：真实数据库检索式与命中量（本环境不联网，研究者抄录）
- **G1 快照门（002 初检 / 014 检索执行 / 017 全文获取共用）**：检索主体在 **AI 那边**——
  AI 使用本 SKILL 时用其工具取得命中，**SKILL 代码层不联网、不检索、不抽取、不调模型**。
  AI 把命中原文交给 `research_agent.sources.snapshot` 落 raw 快照（含 url / 抓取时间 /
  sha256 / 原文片段 / 检索式 / 命中序号 / 引擎），无 raw 快照的记录不得进 `inputs/`：
  ```bash
  python -m research_agent.sources.snapshot --self-test   # 30 项门控自测
  python -m research_agent.sources.snapshot --demo        # 合成演示，不写 inputs/
  python scripts/_gen_snapshot_demo002.py                 # 真实 WebSearch 命中落 raw 样例
  ```
  真实命中落库样例见 `verification/snapshot_demo_002.json`（标 `NOT RESEARCH EVIDENCE`，
  未进正式 `inputs/`）。`gate_snapshots` 默认强制要求 raw 库，不传库一律拒绝；
  只有显式 `require_raw=False` 才退化成纯内容预检。
- 017/019：**全文材料**是 L2 物化的输入。`research_agent.materialize` 把带
  `SOURCE_URL` / `## [锚点]` / `@extract` / `@locator` / `@quote` 标记的本地文本
  转成 019 契约 JSON；每条 claim 必有 source_url + 页/段锚点，引文须在原文逐字可核，
  否则进 rejected 清单而不是入库。
  ```bash
  python -m research_agent.materialize --input materials/ --out inputs/019_input.json \
      --fill-019-fields --form-version 1.2.0   # 合成材料再加 --synthetic
  ```
- 025：导师真实审阅记录——程序不代签。

## 人工闸门

`016`、`017`、`018`、`019`、`024`、`025`。
019 的抽取字段若缺失，materializer 补"未报告+来源位置"并在 provenance 报告里
如实登记（`auto_filled_missing_fields`），不伪装成真实抽取。

## 失败回退

- 015 PRISMA 计数前后对不上 → 回 014 核对原始导出
- 018 全文获取失败篇目过多 → 回 013 调整纳入标准或 017 换获取渠道
- 019 抽取引文与 locator 章节/页码不一致 → 该 claim 被 019 拒绝，回原文重定位
- 022 矛盾无样本/方法差异支撑 → 回 019 补抽取，不得写成"结论互相矛盾"了事

## 智能层接入

```bash
python -m research_agent next --goal review --domain "<领域>"
```
