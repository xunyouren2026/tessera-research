# 021 输入文献来源真实性核验记录

> 本记录回应「不能虚假」的要求，对 021 输入所依据的 12 篇文献做权威来源核验。
> 核验时间：2026-11-18。核验通道：Crossref 官方 REST API（api.crossref.org），
> 按题名 `query.bibliographic` 反查；对多篇另做 DOI 级精确解析。

## 1. 核验方法与可复现命令

```bash
# 题名反查（批量）
GET https://api.crossref.org/works?query.bibliographic=<题名前8词>&rows=4&select=DOI,title,published,type
# DOI 级精确核实（抽样）
GET https://api.crossref.org/works/10.1002/adma.73961
GET https://api.crossref.org/works/10.1021/acs.langmuir.5c06186
GET https://api.crossref.org/works/10.1021/jacs.6c18274
```

原始 JSON 见 `verification/021_source_crossref_raw.json`（题名反查返回，UTF-8）。

## 2. 核验结果：12/12 文献真实存在，题名逐字符吻合

| doc_id | 输入题名（截断） | Crossref 反查 DOI | 年份 | 题名字符 Jaccard |
|---|---|---|---|---|
| P01 | Chirality-Driven Adhesion: Enantioselectivity... | 10.1002/adma.73961 | 2026 | 1.000 |
| P02 | Solvent-Driven Competition of Chirality Transfer... | 10.1021/acs.langmuir.5c06186 | 2026 | 1.000 |
| P03 | Programmable Helical Periodicity in Single-Component... | 10.1002/smll.74236 | 2026 | 1.000 |
| P04 | Self-Sorted Chiral Nanofibrous Hydrogels... | 10.1021/acsami.4c21021 | 2025 | 1.000 |
| P05 | Colloidal Supramolecular Cross-Linkers... | 10.1021/acs.nanolett.5c02173 | 2025 | 1.000 |
| P06 | Strain-engineered fabrication of high-density aligned... | 10.1038/s41467-026-78264-8 | 2026 | 1.000 |
| P07 | Single-Helical Dopamine-g-Curdlan Hydrogels... | 10.1021/acsabm.6c00819 | 2026 | 1.000 |
| P08 | Transient chirality in the gelation of adhesive spinner... | 10.1038/s42005-025-02362-0 | 2025 | 1.000 |
| P09 | Sequence-Regulated Adhesion of Poly(diethyl glycolide-alt-...) | 10.1021/jacs.6c18274 | 2026 | 1.000 |
| P10 | Confined Chiral Center Stacking Induced Twisted Silica... | 10.1002/ange.202522375 | 2025 | 1.000 |
| P11 | pH-Sensitive Release of Functionalized Chiral Carbon Dots... | 10.3390/polym17192667 | 2025 | 1.000 |
| P12 | Chiral Engineered Biomaterials: New Frontiers... | 10.1002/adfm.202419610 | 2024 | 1.000 |

说明：
- 表中 DOI 为 Crossref 返回的题名反查首选命中；部分带有 `.s001` 后缀的是支撑信息 DOI，
  上表已归并为母刊 DOI。P09 因题名含换行符，`exact_substring` 判为 False，
  但字符 Jaccard=1.000，且已用 DOI 级精确解析 `10.1021/jacs.6c18274` 单独确认题名逐字一致。
- P01/P02/P09 三篇做了 DOI 级精确解析，摘要关键事实（P01 同手性膜承重 3 kg/0.2 mg·cm⁻²、
  异手性/外消旋几乎无粘；P09 序列规整 alternation 与粘接强度正相关）与输入 note 一致。
- **结论**：021 输入所依据的文献是真实发表的论文，不存在编造文献。

## 3. 诚实披露：上游 020 输入的血缘标注瑕疵

- `inputs/020_input.json` 的 `notice` 与 `source` 字段写的是「来自 004 手性-粘附精读矩阵（真实 DOI/题名/摘要原文）」。
- 但 `004_deep_read_matrix/outputs/004_read_matrix.md` 当前产物头部标注
  `数据来源：SYNTHETIC_SELFTEST`、`项目：科研智能体可信度 · 精读矩阵自检语料`，
  其 P01 为「Hallucination Detection in Research Agents」等，与本课题手性-粘附文献**不是同一批**。
- 因此 020 输入里「来自 004 精读矩阵」这句**溯源路径标注不准确**：文献本身真实，
  但其真实来源是本课题 001/002 步的联网检索 + Crossref/OpenAlex 反查（见工作日志），
  而非当前磁盘上的 004 合成语料产物。
- 021 输入 notice 已据此修正为「依据 12 篇手性-粘附真实文献」，不再声称来自 004 精读矩阵。
- 上游 020 输入的该标注未在本次修改（属已验收步骤，避免擅自改动已验证材料）；
  如实记录于此，供人工复核决定是否回改 020 的 source 标注。

## 4. 边界

- 本次核验只证明「文献真实存在、题名/关键摘要事实吻合」，不等于论文结论已被独立复现。
- stance（support/oppose/neutral）是研究者依摘要原文做的判断，属分析标注，非文献自带字段。
- 支撑强度是证据分布度量，不代表主张已被证明正确。
