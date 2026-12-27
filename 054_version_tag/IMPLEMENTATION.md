# 054 version_tag · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 054/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 提交 Git，打标签 v0.1-experiment |
| 输入 | 039-053 |
| 输出 | Git 标签 + 提交记录 |
| 产物路径 | outputs/054_tag.txt |
| 验收标准 | 工作树干净；标签含环境快照引用；DVC 数据同步（如用） |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`054_version_tag/s054_version_tag.py`
- 是否需人工参与：`否`
- 独立自测：`python 054_version_tag/s054_version_tag.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:25+00:00 |
| 结束(UTC) | 2026-12-27T04:27:25+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 标签字段、纳入文件、快照登记、前序标签与 DVC 声明均来自输入材料；程序只做逐文件 SHA-256 复算、快照引用解析、DVC 同步核验与多格式登记 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| working_tree_clean | 是 | 工作树判定 clean，异常 0 项 (modified=[] missing=[] extra=[]) | 054_verification.json |
| every_file_hash_matches_baseline | 是 | 5/5 个文件实测 SHA-256 与登记基线一致 | 054_file_manifest.jsonl |
| environment_snapshot_ref_resolved | 是 | 引用 ENV-2026-11-15-001 状态 resolved，登记条数 2 | 054_tag.json |
| tag_declares_snapshot_reference | 是 | 标签 schema 含 environment_snapshot_ref 且主产物回写该引用 | 054_tag.txt |
| content_fingerprint_recomputed | 是 | 指纹重算 dd9fc0125fabd8a2… 与写入值一致 | 054_tag.json |
| tag_unique_no_duplicate | 是 | 与前序 1 个标签比对，重复原因 [] | 054_tag.json |
| semantic_version_valid_and_derived | 是 | semantic_version=0.1.0, derive_next_version=0.1.0 | 054_tag.json |
| tag_name_version_prefix_consistent | 是 | tag_name=v0.1-experiment 与 semantic_version=0.1.0 major.minor 一致 | 054_tag.txt |
| commit_fingerprint_valid | 是 | 提交指纹为 40 位小写十六进制 | 054_tag.txt |
| tag_schema_complete | 是 | 必填字段 11 项，缺失 []，格式问题 [] | 054_tag.json |
| manifest_jsonl_row_count_matches | 是 | JSONL 5 行，纳入文件 5 个 | 054_file_manifest.jsonl |
| changelog_csv_row_count_matches | 是 | CSV 7 行，变更日志条目 7 条 | 054_changelog.csv |
| changelog_has_required_categories | 是 | 变更日志 7 条，类别 ['added', 'modified', 'snapshot_ref', 'unchanged', 'version_bump'] | 054_changelog.json |
| dvc_sync_status_recorded | 是 | applicable=True status=synced checked=2 | 054_verification.json |
| report_restates_acceptance_criteria | 是 | 主产物回写 steps_data.py 的验收标准，便于人工复核 | 054_tag.txt |
| all_rendered_formats_present | 是 | 多格式产物 8/8 存在（txt/json/md/csv/jsonl/…） | 054_tag.json |
| tag_json_roundtrip | 是 | 主标签 JSON 往返一致 | 054_tag.json |
| clean_dirty_branches_verified | 是 | clean=True, dirty 三类异常 (modified/missing/extra)=3，拦截=True | 054_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 81/81 通过 | 054_self_test.json |
| main_artifact_exists | 是 | 主产物 054_tag.txt 存在 | 054_version_tag/outputs/054_tag.txt |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 19 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_053'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 054_changelog.csv | 1050 | 848a2f8b6b4d5e4fbee960b078bd1bd84543f86fecc0e345963ae24fc9af8260 |
| 054_changelog.json | 2058 | 5e87cb19915c75c93b86a896dba9fb3ca74fe0832c11d87e3774c2395c0cbad1 |
| 054_file_manifest.jsonl | 1275 | de8d713c74641f8a1d531778b268a280224a78ad5b64dd03987605ccf942b68d |
| 054_self_test.json | 22087 | b900bc95f80307fe8680f2b78243f69c8d64ed6f684f9e2e122ce71ed9129faa |
| 054_tag.json | 5375 | 60790bdd62df02c304d34de62332cfb917a78370c9d51c6b29779dbfb916a00e |
| 054_tag.md | 3035 | df9be2f72078773aa1a399e6cdfac1f25e14ab126824ac79b90ee38837f793e8 |
| 054_tag.txt | 4077 | 1d2f3cdf9c5d32b842920fd7be27c0d0b77cc4a45217418ae2363e95690056ea |
| 054_verification.json | 2744 | 0d8e44b45a2ddcbe242dd6d18d013e67efe80b0d225c3e2b114b6bec48971018 |
| _manifest.json | 1716 | f7b793cebd6329fec3fd4e7588161f1b2adc1a8b9a014d46536e9ad3292d1ff2 |
| _result.json | 6633 | 5f7f132214024dca1dfa1de85059392dc8e7cfae3a379b773113c7d0c9965c19 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| changelog_count | 7 |
| content_fingerprint | dd9fc0125fabd8a24471e230e6ddaba4c528685c6cde719d4465b8cb8f5a897c |
| data_origins | [{"name": "054_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/054_input.json", "rows": 1, "sha256": "fd17a35fbcdb47f0cd60f1d61e816729a03ca4a71385a160698c2b6e9d640789"}, {"name": "upstream_053", "origin": "UPSTREAM_STEP_053", "path": "053_environment_snapshot/outputs/053_env_snapshot.json", "rows": 1, "sha256": "8f2d595726459780cab86bd3e310ca8431123dc3593faa1ee8623c9d76e4b012"}] |
| derived_next_version | 0.1.0 |
| dirty_issue_classes | {"extra": 1, "missing": 1, "modified": 1} |
| dirty_sample_blocked | True |
| duplicate | False |
| dvc_status | synced |
| file_count | 5 |
| file_manifest_digest | ae03605bc772856a4f8c2941b505bfb0935580133147e72a926fbd2519c2de12 |
| mode | selftest |
| schema_valid | True |
| self_test_passed | 81 |
| self_test_total | 81 |
| semantic_version | 0.1.0 |
| snapshot_ref_resolved | True |
| tag_name | v0.1-experiment |
| tree_clean | True |
| tree_issue_count | 0 |
| upstream_053_crosscheck | 引用未出现在上游快照登记（如实记录） |
| upstream_053_status | available |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 054_input | selftest_inputs/054_input.json | SYNTHETIC_SELFTEST | fd17a35fbcdb47f0cd60f1d61e816729a03ca4a71385a160698c2b6e9d640789 |
| upstream_053 | 053_environment_snapshot/outputs/053_env_snapshot.json | UPSTREAM_STEP_053 | 8f2d595726459780cab86bd3e310ca8431123dc3593faa1ee8623c9d76e4b012 |

## 8. 复现命令

```bash
python -m research_agent run 54 --selftest
python 054_version_tag/s054_version_tag.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
