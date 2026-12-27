# 系统性检索协议（search_strategy · 步骤 013）

> 数据来源：`RESEARCHER_INPUT`；合成声明：`检索式与纳排标准于 2026-11-17T09:00+08:00 冻结，先于任何检索执行。PRISMA 计划数为计划值，不是实测命中数，推导规则如下：records_total = 282 = OpenAlex 实测 52（filter=title_and_abstract.search:chiral,title_and_abstract.search:adhesion,from_publication_date:2024-11-15,to_publication_date:2026-11-15,has_abstract:true，2026-11-17 实测）+ Crossref 相关性截断上限 200 + arXiv 计划 30；duplicates_removed 按跨库重复率 30% 估（282×0.30≈85），依据是 OpenAlex 大量吸收 Crossref DOI；full_text_assessed 取 60、studies_included 取 15，与 004 精读矩阵 10–15 篇的规模一致。Crossref 不支持严格布尔，其 28,199 条模糊命中不可作为筛查集，故只取相关性前 200 条并注明为补充通道；arXiv 与 Semantic Scholar 在 2026-11-17 抓取时返回 429，本协议仍保留 arXiv 作为计划库，执行结果在 014 如实记录成功或失败，不预设成功。另须说明一项实现限制：本步只对 PubMed/IEEE Xplore/ACM/CNKI/Web of Science 提供库专属语法，OpenAlex/Crossref/arXiv 回退为同一套通用语法（TITLE_ABSTRACT/YEAR/LANG 通用字段代号），因此 CSV 中三库检索串字形相同；执行前须由研究者手工翻译为各库真实 API 语法（OpenAlex 用 filter=title_and_abstract.search:… 逗号即 AND；Crossref 用 query.bibliographic 加 from-pub-date/until-pub-date；arXiv 用 all:… AND all:…），翻译后的实际检索串与命中数在 014 原样记录，不以本步的通用串冒充可执行串。`
> 本步为**策略阶段**，仅构造协议；不执行检索、不产出任何真实命中量。

## 1. 协议标识与验收口径

| 字段 | 值 |
|---|---|
| 研究问题 | 在膜厚 20 ± 2 μm、基材同批等离子处理的玻璃—玻璃与钛—玻璃接头上，胶层对映体过量 ee 由 0% 增至 100%（9 个等距水平）时，界面粘接强度是否随 ee 非单调变化，且法向 90° 剥离与面内搭接剪切两种加载几何之间是否出现方向不一致。 |
| 策略版本 | 1.0.0 |
| 组合算子 | AND |
| 内容 SHA-256 指纹 | 3c052acb899cea566b05260488cf38aa7246e59abdb4d4d434b71340654a0022 |
| 版本联合指纹 | e453479e62083358c57d63cb0e463d9040d76af11e53d7036d0dc6ed393c4bd2 |
| 纳排标准冻结 | 是 |
| 冻结时间 | 2026-11-17T09:00:00+08:00 |
| 冻结登记 | 本人（研究者；冻结先于任何检索执行，冻结后不得因检索结果修改标准） |
| 数据来源 | RESEARCHER_INPUT |
| 验收标准（回写自 steps_data.py） | 检索式逐库可复现；纳入/排除标准先于检索冻结；协议可写入综述方法章节 |

## 2. 概念与同义词（检索式构造输入）

| 概念 | 字段限定 | 同义词数 | 同义词 |
|---|---|---|---|
| 手性 | title_abstract | 9 | chiral \| chirality \| enantiomer \| enantioselective \| homochiral \| heterochiral \| racemic \| helical \| cholesteric |
| 粘附 | title_abstract | 7 | adhesion \| adhesive \| peel strength \| lap shear \| shear strength \| work of adhesion \| tack |

- 概念数：2；同义词总数：16

## 3. 时间窗与语言

| 字段 | 值 |
|---|---|
| 原始串 | 2024-2026 |
| 粒度 | year |
| 起始 | 2024-01 |
| 结束 | 2026-12 |
| 闭区间覆盖月数 | 36 |
| 折合年数 | 3 |
| 越界检测 | 无 |

- 语言限定：English, Chinese

## 4. 纳入/排除标准（先于检索冻结）

- 冻结状态：已冻结；冻结时间 2026-11-17T09:00:00+08:00；登记 本人（研究者；冻结先于任何检索执行，冻结后不得因检索结果修改标准）
- 逻辑冲突检测：精确冲突 0 组，近似冲突 0 组（阈值 0.8）；阻塞级：否

### 纳入标准

- `INC-01` I1 原始研究，检验对映体组成、手性构型或螺旋结构与材料层间粘接性能之间的关系（签名：i1 之 体 关 原 型 始 层 性 成 手 接 料 旋 映 材 构 检 研 究 粘 系 组 结 能 螺 间 验）
- `INC-02` I2 报告至少一项可量化强度指标：剥离力、搭接剪切强度、粘附功或拉伸粘接强度（签名：i2 一 伸 切 剥 剪 力 功 化 可 告 少 度 强 报 拉 指 接 搭 标 离 粘 至 量 附 项）
- `INC-03` I3 材料体系为聚合物、超分子组装体或软物质胶层，允许含基底表面改性（签名：i3 体 允 分 合 含 基 子 层 底 性 改 料 材 物 系 组 聚 胶 表 装 许 质 超 软 面）
- `INC-04` I4 发表于 2024-11-15 至 2026-11-15，英文或中文，且有可读摘要（签名：11 15 2024 2026 i4 且 于 发 可 摘 文 有 至 英 表 要 读）
- `INC-05` I5 综述仅在给出未见于原始研究的新定量数据时纳入，并单独标注类型（签名：i5 于 仅 入 出 单 原 型 始 定 并 据 数 新 时 未 标 注 独 研 究 类 纳 给 综 见 述 量）

### 排除标准

- `EXC-01` E1 主题为对映体分离、色谱固定相或不对称催化，未测粘接强度（签名：e1 不 主 体 催 分 化 固 定 度 强 接 映 未 测 相 离 称 粘 色 谱 题）
- `EXC-02` E2 只报细胞粘附或蛋白吸附，缺材料层间强度数据（签名：e2 只 吸 层 度 强 报 据 数 料 材 白 粘 细 缺 胞 蛋 间 附）
- `EXC-03` E3 题录残缺或无摘要，无法判定相关性（签名：e3 关 判 定 录 性 摘 无 残 法 相 缺 要 题）
- `EXC-04` E4 同一工作预印本与正式版并存时只留正式版（签名：e4 一 作 印 只 同 存 工 并 式 时 本 正 版 留 预）
- `EXC-05` E5 非英文且非中文、无译本可读（签名：e5 且 可 文 无 本 英 译 读 非）

## 5. 规范主检索式与 AST

```text
(title_abstract:"chiral" OR title_abstract:"chirality" OR title_abstract:"enantiomer" OR title_abstract:"enantioselective" OR title_abstract:"homochiral" OR title_abstract:"heterochiral" OR title_abstract:"racemic" OR title_abstract:"helical" OR title_abstract:"cholesteric") AND (title_abstract:"adhesion" OR title_abstract:"adhesive" OR title_abstract:"peel strength" OR title_abstract:"lap shear" OR title_abstract:"shear strength" OR title_abstract:"work of adhesion" OR title_abstract:"tack")
```

- 规范化（幂等）串：`(title_abstract:"chiral" OR title_abstract:"chirality" OR title_abstract:"enantiomer" OR title_abstract:"enantioselective" OR title_abstract:"homochiral" OR title_abstract:"heterochiral" OR title_abstract:"racemic" OR title_abstract:"helical" OR title_abstract:"cholesteric") AND (title_abstract:"adhesion" OR title_abstract:"adhesive" OR title_abstract:"peel strength" OR title_abstract:"lap shear" OR title_abstract:"shear strength" OR title_abstract:"work of adhesion" OR title_abstract:"tack")`
- 词项数：16；算子：AND, OR；字段限定：title_abstract
- 查询去重/等价：输入 3 条，唯一 1 条，移除 2 条

### 抽象语法树

```text
AND
  OR
    OR
      OR
        OR
          OR
            OR
              OR
                OR
                  FIELDTERM(title_abstract:chiral)
                  FIELDTERM(title_abstract:chirality)
                FIELDTERM(title_abstract:enantiomer)
              FIELDTERM(title_abstract:enantioselective)
            FIELDTERM(title_abstract:homochiral)
          FIELDTERM(title_abstract:heterochiral)
        FIELDTERM(title_abstract:racemic)
      FIELDTERM(title_abstract:helical)
    FIELDTERM(title_abstract:cholesteric)
  OR
    OR
      OR
        OR
          OR
            OR
              FIELDTERM(title_abstract:adhesion)
              FIELDTERM(title_abstract:adhesive)
            FIELDTERM(title_abstract:peel strength)
          FIELDTERM(title_abstract:lap shear)
        FIELDTERM(title_abstract:shear strength)
      FIELDTERM(title_abstract:work of adhesion)
    FIELDTERM(title_abstract:tack)
```

## 6. 逐库检索式（可复制执行 · 各库方言）

### OpenAlex（generic）

- 结构完整：是；词项数：16；指纹：`80f6124506c3c5b1`；校验问题：0 条

```text
(TITLE_ABSTRACT:"chiral" OR TITLE_ABSTRACT:"chirality" OR TITLE_ABSTRACT:"enantiomer" OR TITLE_ABSTRACT:"enantioselective" OR TITLE_ABSTRACT:"homochiral" OR TITLE_ABSTRACT:"heterochiral" OR TITLE_ABSTRACT:"racemic" OR TITLE_ABSTRACT:"helical" OR TITLE_ABSTRACT:"cholesteric") AND (TITLE_ABSTRACT:"adhesion" OR TITLE_ABSTRACT:"adhesive" OR TITLE_ABSTRACT:"peel strength" OR TITLE_ABSTRACT:"lap shear" OR TITLE_ABSTRACT:"shear strength" OR TITLE_ABSTRACT:"work of adhesion" OR TITLE_ABSTRACT:"tack") AND YEAR=2024..2026 AND (LANG="English" OR LANG="Chinese")
```

### Crossref（generic）

- 结构完整：是；词项数：16；指纹：`80f6124506c3c5b1`；校验问题：0 条

```text
(TITLE_ABSTRACT:"chiral" OR TITLE_ABSTRACT:"chirality" OR TITLE_ABSTRACT:"enantiomer" OR TITLE_ABSTRACT:"enantioselective" OR TITLE_ABSTRACT:"homochiral" OR TITLE_ABSTRACT:"heterochiral" OR TITLE_ABSTRACT:"racemic" OR TITLE_ABSTRACT:"helical" OR TITLE_ABSTRACT:"cholesteric") AND (TITLE_ABSTRACT:"adhesion" OR TITLE_ABSTRACT:"adhesive" OR TITLE_ABSTRACT:"peel strength" OR TITLE_ABSTRACT:"lap shear" OR TITLE_ABSTRACT:"shear strength" OR TITLE_ABSTRACT:"work of adhesion" OR TITLE_ABSTRACT:"tack") AND YEAR=2024..2026 AND (LANG="English" OR LANG="Chinese")
```

### arXiv（generic）

- 结构完整：是；词项数：16；指纹：`80f6124506c3c5b1`；校验问题：0 条

```text
(TITLE_ABSTRACT:"chiral" OR TITLE_ABSTRACT:"chirality" OR TITLE_ABSTRACT:"enantiomer" OR TITLE_ABSTRACT:"enantioselective" OR TITLE_ABSTRACT:"homochiral" OR TITLE_ABSTRACT:"heterochiral" OR TITLE_ABSTRACT:"racemic" OR TITLE_ABSTRACT:"helical" OR TITLE_ABSTRACT:"cholesteric") AND (TITLE_ABSTRACT:"adhesion" OR TITLE_ABSTRACT:"adhesive" OR TITLE_ABSTRACT:"peel strength" OR TITLE_ABSTRACT:"lap shear" OR TITLE_ABSTRACT:"shear strength" OR TITLE_ABSTRACT:"work of adhesion" OR TITLE_ABSTRACT:"tack") AND YEAR=2024..2026 AND (LANG="English" OR LANG="Chinese")
```

## 7. 数据库别名收敛与覆盖度

| 指标 | 值 |
|---|---|
| 输入库数 | 3 |
| 成功规范化 | 3 |
| 未知标识数 | 0 |
| 规范库去重数 | 3 |
| 覆盖率 | 1 |
| 规范库清单 | Crossref, OpenAlex, arXiv |

## 8. PRISMA 计划计数（守恒复算 · 非实际命中量）

> 以下为协议中的**计划计数**结构，用于校验 PRISMA 流程守恒；任何数值都不代表本步执行过检索或得到过命中量。

| 阶段 | 字段 | 计划值 | 守恒复算值 | 一致 |
|---|---|---|---|---|
| identification | records_total | 282 | — | 是 |
| identification | duplicates_removed | 85 | — | 是 |
| screening | records_screened | 197 | 197 | 是 |
| screening | records_excluded | 137 | — | 是 |
| eligibility | full_text_assessed | 60 | 60 | 是 |
| eligibility | full_text_excluded | 45 | — | 是 |
| included | studies_included | 15 | 15 | 是 |

- 守恒校验通过：是；error 级问题：0 条

## 9. 校验问题与自测

无校验问题。

- 内嵌确定性自测：96/96 通过
- 阻塞级 schema 错误：0 条

## 10. 口径与复现声明

- 所有概念、数据库、时间窗、语言、纳排标准、计划计数均来自输入材料；程序只做解析、规范化、复算、冲突检测与渲染。
- 逐库检索式为平台方言字符串，供 014 执行阶段复制使用；本步不联网、不查询、不记录任何真实命中量。
- 纳排标准须在检索执行前由研究者冻结；本步只校验冻结标记与冲突。
- 复现命令：`python -m research_agent run 013 --selftest` 与 `python 013_search_strategy/s013_search_strategy.py --self-test`。
