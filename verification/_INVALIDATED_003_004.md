# 作废 / 重做状态：003 已重做，004 仍待重做

- 时间：2026-11-17
- 触发：研究者当面更正课题对象——「胶球」指**胶黏剂（胶水）本体**，不是 QCD 的 glueball。

## 当前状态

| 步骤 | 状态 | 说明 |
|---|---|---|
| 001 topic_scoping | ✅ 已按新课题重做 | 3 方向 / 6 证据；`agent_001.json` ok=true（1986 行、22 断言） |
| 002 preliminary_search | ✅ 已按新课题重做 | 4 组 / 8 命中 / Crossref+OpenAlex；`agent_002.json` ok=true（2323 行、24 断言） |
| 003 abstract_screening | ✅ 已按新课题重做 | 41 篇取自 OpenAlex，剔除 1 篇离题后 40 篇筛完；纳入 34、κ=0.834；`agent_003.json` ok=true（2104 行、21 断言、94/94 自测） |
| 004 deep_read_matrix | ❌ 待重做 | 现存产物仍为**胶球语料**（X(2370)、Casimir 扭率、FDM 晕、同位旋），与新课题无关 |

## 003 重做的取材口径

- 来源：OpenAlex works API，`title_and_abstract.search` 短语检索（chiral adhesion / chirality adhesion /
  enantioselective adhesion / enantiomer adhesion / chiral adhesive / cholesteric adhesion /
  helical polymer adhesion），窗口 2024-11-15 ~ 2026-11-15，`has_abstract:true`。
- 硬闸门：题名或摘要须同时出现手性词与粘附词，否则丢弃（9 组检索式 → 82 篇候选 → 取 41 篇）。
- 摘要由 `abstract_inverted_index` 还原，未改写；40/41 有 DOI。
- 取材阶段剔除 1 篇并留痕：`10.1002/jssc.70440`（手性 MOF 色谱固定相分离，与粘接强度无关）。
- `reviewer_a / reviewer_b` 为研究智能体两轮独立判读（严 / 宽），分歧由 003 规则引擎仲裁；
  非两名人类评审，`notice` 已写明；003 人工闸门未代签。

## 004 重做所需

- 10–15 篇手性-粘附体系的精读；每行 `limitation` 必须绑定一条**逐字原文引句**，
  且该引句必须是 `fulltext_excerpt` 的连续子串（004 的硬要求，`limitation_verified` 需 11/11 之类全覆盖）。
- 可直接复用 `verification/glue_pool.json`（82 篇真实摘要）作取材池。
