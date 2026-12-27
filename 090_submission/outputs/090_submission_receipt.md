# 090 投稿回执（Submission Receipt）

> 本文件是 `090_submission_receipt.pdf` 的中文全文，二者内容同源。

## 1. 归档声明

- 离线声明标记：`OFFLINE-SUBMISSION: NO ONLINE SUBMISSION WAS PERFORMED BY THIS PROGRAM`
- 本程序未联网投稿：仅在本地归档研究者录入的提交记录与回执字段，没有访问任何投稿系统，也没有代替作者完成任何提交动作。
- 本回执由步骤 090 在本地生成，用于归档投稿记录；它证明录入材料内部自洽，不等于投稿已被期刊接收，也不代表已通过审稿。
- 数据来源：SYNTHETIC_SELFTEST；运行模式：selftest
- 归档时间（UTC）：2026-12-27T04:27:30+00:00
- 归档指纹（SHA-256）：1e5df1f7eb5b9449853fe9dd1407987ed8eb795d75e80fbf7ed02e51bb27356a

## 2. 投稿记录

| 字段 | 值 |
|---|---|
| 目标期刊 | Journal of Synthetic Examples |
| 投稿系统 | Editorial Manager |
| 稿件标题 | A Synthetic Manuscript Used to Verify the Submission Receipt Archiving Logic |
| 稿件编号 | JSE-2026-000417 |
| 回执编号 | RCPT-20261115-0042 |
| 材料定稿时间 | 2026-11-14T18:20:00+08:00 |
| 投稿时间 | 2026-11-15T09:42:00+08:00 |
| 回执签发时间 | 2026-11-15T09:45:00+08:00 |
| 提交人 | Synth Author A |
| 通信邮箱 | author.a@example.invalid |
| 投稿状态 | submitted |
| 人工闸门 | confirmed |
| 人工确认人 | Synth Author A |
| 人工确认时间 | 2026-11-15T09:50:00+08:00 |

## 3. 作者—贡献声明一致性核对

- 一致性判定：一致
- 署名顺序与贡献声明出现顺序一致：True
- 贡献声明中出现的作者顺序：A-01, A-02, A-03
- 未匹配到贡献条目的作者：无
- 无作者认领的贡献条目：无
- 未出现在贡献声明正文中的作者：无
- 贡献角色存在缺口的作者：无
- 姓名以模糊匹配命中的作者：无

| 顺序 | 作者编号 | 姓名 | 匹配状态 | 贡献条目 | 相似度 | 声明角色 | 缺角色 | 出现在正文 | 邮箱有效 | 通信作者 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A-01 | Synth Author A | matched | 0 | 1.0000 | conceptualization, methodology | 无 | 是 | 是 | 是 |
| 2 | A-02 | Synth Author B | matched | 1 | 1.0000 | data curation, writing - original draft | 无 | 是 | 是 | 否 |
| 3 | A-03 | Synth Author C | matched | 2 | 1.0000 | software, visualization | 无 | 是 | 是 | 否 |

## 4. 提交时序核对

| 检查项 | 结果 |
|---|---|
| 时序状态 | ok |
| 投稿时间不早于定稿时间 | True |
| 回执签发不早于投稿时间 | True |
| 定稿到投稿的时间差（秒） | 55320 |
| 时间差（可读） | 15 小时 22 分 0 秒 |
| 问题条数 | 0 |


## 5. 稿件编号核对

| 检查项 | 结果 |
|---|---|
| 编号取值 | JSE-2026-000417 |
| 非空 | True |
| 字符集合规 | True |
| 长度合规 | True |
| 含数字 | True |
| 与历史编号不重复 | True |
| 状态 | ok |


## 6. 必填提交项齐全性

| 提交项 | 名称 | 状态 | 证据 | 说明 |
|---|---|---|---|---|
| manuscript_file | 主稿文件（正文） | provided | manuscript.md | Main text file uploaded to the venue system. |
| figures | 图表清单 | provided | figures_tables.md | Figure and table list uploaded. |
| references | 参考文献表 | provided | references.md | Reference list uploaded. |
| supplementary | 补充材料 | provided | supplements/SUP-A.md | Supplementary package uploaded. |
| cover_letter | 投稿信 | provided | - | Cover letter attached. |
| author_metadata | 作者与机构信息 | provided | - | Author names, affiliations and ORCID entries filled in. |
| contribution_statement | 贡献声明 | provided | contributions.md | Contribution statement filled in. |
| conflict_of_interest | 利益冲突声明 | provided | - | Conflict of interest statement filled in. |
| data_availability | 数据可用性声明 | provided | data_availability.md | Data availability statement filled in. |
| ethics_approval | 伦理审批信息 | provided | - | Ethics approval identifier entered. |
| receipt_confirmed | 投稿系统回执确认 | provided | - | Venue system receipt screen captured by the submitter. |

- 齐全性判定：complete（已提供 11/11）

## 7. 随稿材料与上游交叉核对

| 材料 | 已提交 | SHA-256（前 16 位） | 哈希格式合规 |
|---|---|---|---|
| manuscript.md | 是 | 6f1e2d3c4b5a6978 | 是 |
| references.md | 是 | 1122334455667788 | 是 |
| figures_tables.md | 是 | aabbccddeeff0011 | 是 |
| contributions.md | 是 | 9988776655443322 | 是 |
| data_availability.md | 是 | 0102030405060708 | 是 |
| supplements/SUP-A.md | 是 | 1021324354657687 | 是 |
| supplements/SUP-B.md | 是 | ffeeddccbbaa9988 | 是 |

- 上游 089 材料包可用：None
- 上游路径：不可用
- 材料名对照可执行：True（说明：已按上游材料包文件名逐项对照）
- 与上游文件名对上：7；未对上：0

## 8. PDF 字节级校验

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


## 9. 边界声明

1. 本程序未联网投稿，未访问任何投稿系统，未代替作者完成提交。
2. 稿件编号与回执字段由研究者录入；程序只做核对、归档与留痕。
3. 本地一致性核对不等于期刊已受理，更不等于审稿通过。
4. 人工闸门的最终放行由作者/通讯作者本人确认。
