# 096 返修提交回执（Resubmission Receipt）

> 本文件是 `096_resubmission.pdf` 的中文全文，二者内容同源。

## 1. 归档声明

- 离线声明标记：`OFFLINE-RESUBMISSION: NO ONLINE SUBMISSION WAS PERFORMED BY THIS PROGRAM`
- 本程序未联网提交返修稿：仅在本地核对修订稿与回复信的对应关系、登记并归档提交记录，没有访问任何期刊投稿系统，也没有代替作者完成任何提交动作。
- 本回执由步骤 096 在本地生成，用于归档返修提交记录；它证明录入材料内部自洽，不等于期刊已受理返修稿，也不代表编辑或审稿人已作出最终决定。
- 没有真实提交记录时，相关字段一律记为 pending：程序不代填提交时间、稿件编号、版本号或决定日期。
- 数据来源：SYNTHETIC_SELFTEST；运行模式：selftest
- 归档时间（UTC）：2026-12-27T04:27:37+00:00
- 归档指纹（SHA-256）：231750fe722dd4165bc869ba4d1798bbb1aae106e4e6d2cced7db2d8a2e17b7c
- 总体状态：complete

## 2. 提交记录

| 字段 | 值 |
|---|---|
| 目标期刊 | Synthetic Journal of Review Replies |
| 稿件内部编号 | SYN-MID-0096 |
| 稿件编号 | SJR-2026-0042 |
| 修订版本 | v2 |
| 提交时间 | 2026-11-16T10:30:00+08:00 |
| 返修稿定稿时间 | 2026-11-15T20:00:00+08:00 |
| 回复信定稿时间 | 2026-11-16T09:00:00+08:00 |
| 决定等待期限 | 2026-12-15T23:59:00+08:00 |
| 提交人 | Synth Author A |
| 提交状态 | submitted |
| 人工确认人 | Synth Author A |
| 人工确认时间 | 2026-11-16T10:40:00+08:00 |

## 3. 修订版与回复信一一对应核对

- 正向核对（每条回应都能定位到返修稿）：True
- 反向覆盖（每条实质修订都被回应解释）：True
- 一一对应（最大二部匹配覆盖全部双向）：True
- 最大匹配规模：4（回应 4 条，修订 4 条）
- 未定位的回应条目：无
- 未被覆盖的修订条目（反向差集）：无

| 回应编号 | 意见编号 | 声称的修改位置 | 定位结果 | 命中章节 | 覆盖的修订条目 | 相似度 | 说明 |
|---|---|---|---|---|---|---|---|
| RL-01 | C-01 | 3.1 | 命中章节编号 | 3.1 | CH-01 | 1.0000 | 章节编号 3.1 在返修稿中存在 |
| RL-02 | C-02 | 3.2 | 命中章节编号 | 3.2 | CH-02 | 1.0000 | 章节编号 3.2 在返修稿中存在 |
| RL-03 | C-03 | 4.1 | 命中章节编号 | 4.1 | CH-03 | 1.0000 | 章节编号 4.1 在返修稿中存在 |
| RL-04 | C-04 | 4.2 | 命中章节编号 | 4.2 | CH-04 | 1.0000 | 章节编号 4.2 在返修稿中存在 |

最大二部匹配（回应 → 修订）：

- RL-01 → CH-01
- RL-02 → CH-02
- RL-03 → CH-03
- RL-04 → CH-04

## 4. 返修稿章节与修订说明

| 章节编号 | 标题 | 是否实质修改 | 正文字数 | 正文 SHA-256（前 16 位） |
|---|---|---|---|---|
| 3.1 | Method and control condition | 是 | 138 | 73ede258da88bf50 |
| 3.2 | Results and reading consistency | 是 | 95 | 1f8205962d4845b0 |
| 4.1 | Discussion and boundary statement | 是 | 118 | 12304f80a47d2a4b |
| 4.2 | Discussion and scope limitation | 是 | 93 | 4f6a7ad25053311d |


| 修订编号 | 所属章节 | 锚点 | 修订说明 |
|---|---|---|---|
| CH-01 | 3.1 | control condition | Added the control condition description and the make-up protocol. |
| CH-02 | 3.2 | reading consistency | Re-checked each reading point by point and stated the discrepancy source. |
| CH-03 | 4.1 | boundary statement | Added the boundary statement for the restricted condition range. |
| CH-04 | 4.2 | scope limitation | Added the scope limitation note next to the unchanged conclusion wording. |

## 5. 承诺清单闭环

| 承诺编号 | 对应意见 | 承诺陈述 | 状态 |
|---|---|---|---|
| CM-C-01-001 | C-01 | Synthetic commitment one: state the control condition and the make-up protocol in the method section. | 已兑现（可在返修稿中定位） |
| CM-C-02-001 | C-02 | Synthetic commitment two: write the point-by-point reading verification note. | 已兑现（可在返修稿中定位） |
| CM-C-04-001 | C-04 | Synthetic commitment three: state the applicable scope of the conclusion in the discussion section. | 已兑现（可在返修稿中定位） |

- 承诺总数：3；已兑现：3；未兑现：0
- 挂不上回复信的承诺：无
- 标为已兑现但无修订支撑的承诺：无

## 6. 提交记录存档

| 检查项 | 结果 |
|---|---|
| 存档状态 | ok |
| 版本号 | 2 |
| 历史最高版本 | 1 |
| 版本单调递增 | True |
| 稿件编号非空 | True |
| 稿件编号唯一 | True |
| 稿件编号核对状态 | ok |
| 重复的稿件编号 | 无 |
| 提交时间已登记 | True |
| 不早于回复信定稿 | True |
| 不早于返修稿定稿 | True |
| 决定等待期限合法 | True |
| 待补字段 | 无 |


### 6.1 提交记录哈希链台账

| 序号 | 类别 | 版本 | 稿件编号 | 提交时间 | 前序摘要 | 本条摘要 |
|---|---|---|---|---|---|---|
| 1 | prior_submission | 1 | SJR-2026-0031 | 2026-05-01T09:00:00+08:00 | 000000000000 | 83fe61d7db76 |
| 2 | resubmission | 2 | SJR-2026-0042 | 2026-11-16T10:30:00+08:00 | 83fe61d7db76 | 52b7568aabd7 |

- 台账长度：2；链头：52b7568aabd71120773722d4c7b3ab0d07d306d11292cacbd8f3e9f187cdca05；链自检一致：True

## 7. 文件清单独立复算

| 文件 | 登记 SHA-256（前 16 位） | 复算 SHA-256（前 16 位） | 摘要一致 | 登记字节 | 复算字节 | 字节一致 | 必交文件 |
|---|---|---|---|---|---|---|---|
| manuscript_revised.md | 80e854bddcf7bf65 | 80e854bddcf7bf65 | 是 | 125 | 125 | 是 | 是 |
| response_letter_final.md | 5f24e1c38447c671 | 5f24e1c38447c671 | 是 | 117 | 117 | 是 | 是 |
| supplements/SUP-A.md | a027647f35329007 | a027647f35329007 | 是 | 115 | 115 | 是 | 否 |

- 清单内容与材料互相印证：True（已用登记正文的独立复算结果与清单摘要互相印证）
- 清单中定位不到锚点的修订：无
- 清单中定位不到修改位置的回应：无

## 8. 上游回复信终稿

| 字段 | 值 |
|---|---|
| 上游步骤 | 95 |
| 可用 | True |
| 路径 | 095_response_letter_final/outputs/095_response_final.md |
| 说明 | 单文件上游，12701 字节 |
| 不可用原因 | - |
| 意见编号对照可执行 | True |
| 双方共有的意见编号 | C-01, C-02, C-03, C-04 |
| 仅本步出现的意见编号 | 无 |
| 仅上游出现的意见编号 | C-05, C-06 |


## 9. PDF 字节级校验

| 校验项 | 结果 |
|---|---|
| all_ok | True |
| ascii_decodable | True |
| catalog_ok | True |
| comment_ok | True |
| content_operators_ok | True |
| endobj_count_matches | True |
| eof_ok | True |
| font_bold_ok | True |
| font_ok | True |
| header_ok | True |
| length_fields_consistent | True |
| nonempty | True |
| object_offsets_valid | True |
| page_count_matches_streams | True |
| page_ok | True |
| pages_ok | True |
| size_matches | True |
| startxref_keyword_ok | True |
| startxref_offset_valid | True |
| stream_ok | True |
| text_operator_ok | True |
| trailer_ok | True |
| xref_entries_valid | True |
| xref_keyword_ok | True |


## 10. 边界声明

1. 本程序未联网提交返修稿，未访问任何期刊投稿系统。
2. 提交记录字段由研究者录入；程序只做核对、归档与留痕。
3. 一一对应核对只证明录入材料内部自洽，不代表期刊已受理返修稿。
4. 最终决定由期刊与审稿人作出，程序不代为决定、不代为承诺。
5. 缺记录时相关字段如实记为 pending，不编造、不推断。
6. 自检模式使用标注 SYNTHETIC 的材料，其产物不是科研证据。
