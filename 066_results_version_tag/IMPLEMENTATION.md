# 066 results_version_tag · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 066/100 |
| 阶段 | 阶段五：正式实验/数据收集（056-068） |
| 职责 | 提交结果，打标签 v1.0-results |
| 输入 | 057-065 |
| 输出 | Git 标签 v1.0-results |
| 产物路径 | outputs/066_tag.txt |
| 验收标准 | 结果+环境+代码同标签；标签说明写清复现命令 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`066_results_version_tag/s066_results_version_tag.py`
- 是否需人工参与：`否`
- 独立自测：`python 066_results_version_tag/s066_results_version_tag.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:26+00:00 |
| 结束(UTC) | 2026-12-27T04:27:26+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 标签三类引用、版本与复现命令均来自输入材料；程序做真实读盘 SHA-256 核验、程序化拦截与多格式登记，不执行 git 打标签 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| main_tag_txt_contains_tag_name | 是 | 主产物 066_tag.txt 长度 3104，含标签名 v1.0-results | 066_tag.txt |
| tag_txt_has_full_schema | 是 | 主产物含标签名/版本/创建时间/指纹/说明/三类清单/复现命令 | 066_tag.txt |
| three_categories_present_in_one_tag | 是 | 结果 2 / 代码 2 / 环境快照 'selftest_inputs/066_registered/environment_snapshot.txt' 同标签 | 066_tag.json |
| every_result_file_hash_verified | 是 | 结果清单 2/2 读盘核验一致，问题 0 条 | 066_verification.json |
| every_code_file_hash_verified | 是 | 代码清单 2/2 读盘核验一致 | 066_verification.json |
| environment_snapshot_resolved_and_verified | 是 | 环境快照 selftest_inputs/066_registered/environment_snapshot.txt 读盘哈希与登记一致 | 066_verification.json |
| no_missing_or_dangling_refs | 是 | 缺失/悬空/越界引用 0 条 | 066_verification.json |
| no_hash_mismatch_in_formal_manifest | 是 | 正式清单哈希不符 0 条 | 066_verification.json |
| worktree_clean | 是 | 工作树状态 clean（登记哈希 vs 读盘哈希） | 066_verification.json |
| repro_command_complete | 是 | 复现命令问题 []；命令='python -m research_agent run 66 --selftest && cat 066_results_version_tag/outputs/066_tag.txt' | 066_tag.txt |
| repro_has_entrypoint_and_artifact_ref | 是 | 可执行入口 True；主产物引用 True | 066_tag.txt |
| tag_txt_writes_full_repro_command | 是 | 主产物 [5] 节含完整复现命令字符串/工作目录/预期产物/参数 | 066_tag.txt |
| repro_artifact_reference_consistency | 是 | 悬空产物引用 [] | 066_tag.json |
| content_fingerprint_recompute_matches | 是 | 指纹 130755da8670… 重算一致 | 066_tag.json |
| tag_name_unique | 是 | 与 3 个前序标签比较，冲突 [] | 066_tag.json |
| semantic_version_consistent_with_tag_name | 是 | 版本 1.0.0 与标签名 v1.0-results 核心一致 | 066_tag.json |
| three_manifests_conserved_and_deduped | 是 | 守恒问题 []；总数 5 去重后 5 | 066_manifest.csv |
| interception_probes_all_blocked | 是 | 3/3 探针按预期理由被拦截 | 066_verification.json |
| hash_mismatch_sample_intercepted | 是 | 故意哈希不符样本被 hash_mismatch 理由拦截 | 066_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 82/82 通过 | 066_self_test.json |
| tag_schema_json_roundtrip | 是 | TagRecord.to_dict/from_dict 往返一致 | 066_tag.json |
| manifest_jsonl_parseable_and_complete | 是 | JSONL 5 行 / 期望 5 行，哈希列合法 | 066_manifest.jsonl |
| manifest_csv_row_count_matches | 是 | CSV 5 行 / 期望 5 行 | 066_manifest.csv |
| markdown_renders_tables_and_repro | 是 | Markdown 含三类清单表头与复现命令小节 | 066_tag.md |
| main_artifact_exists | 是 | 主产物 066_tag.txt 存在 | 066_results_version_tag/outputs/066_tag.txt |
| declared_artifacts_exist | 是 | 声明产物 7 个，实际存在 7 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 24 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 1 条，来源 ['SYNTHETIC_SELFTEST'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 066_manifest.csv | 1079 | 8822c817284552ad616092c0e9c1c7c3e56054eeec3c37f0784840d4f06618cb |
| 066_manifest.jsonl | 2222 | 04586c06029d94b46b856a4081edfc8cec50c5e039d73a463713ea0addde4188 |
| 066_self_test.json | 22977 | d1c15d2e68e56ddb0ef79126a2a5943b0c064891d4d463eba37b635bdd160d80 |
| 066_tag.json | 3049 | 8bc75cee03dada00a16566cb4faa5a8197a9dbf3eca604e70f6c00c0db9f13d2 |
| 066_tag.md | 2487 | 3291544bbff924903a99cc0132e12c6039eb837a95b01f6919f2a0cf9bc376fe |
| 066_tag.txt | 3346 | 5a3af6c61ef751f8bd1cb4e245205f7d77a6d243fde345715c1dec1061de88d4 |
| 066_verification.json | 1555 | da2d72b4036bccf2cb77d4ae964c9975e36b2928bd4746d3118622dfc21b94fc |
| _manifest.json | 1504 | b0e5dbc615e950584f134bbf5945d1f63f44d93f9b11dcb7fe7eca3ef7faed3b |
| _result.json | 7151 | 12ebf25b9df8423c74116ebe892d8d98fe32137d1c21db620555e44113fa2bca |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| code_file_count | 2 |
| content_fingerprint | 130755da867074c80960fb05f1e631211bc81dfb4245f7741f5bd54545f9b836 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "066_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/066_input.json", "rows": 1, "sha256": "dad75a9448250350e25b01e8639634b018dd80c9ca93c758aa6375ae76a529ca"}] |
| environment_snapshot | selftest_inputs/066_registered/environment_snapshot.txt |
| fingerprint_ok | True |
| integrity_issue_count | 0 |
| mode | selftest |
| probes_all_blocked | True |
| repro_artifact_consistency | True |
| repro_command_ok | True |
| result_file_count | 2 |
| self_test_passed | 82 |
| self_test_total | 82 |
| semantic_version | 1.0.0 |
| tag_name | v1.0-results |
| tag_unique | True |
| tagging_allowed | True |
| verified_file_count | 5 |
| worktree_state | clean |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 066_input | selftest_inputs/066_input.json | SYNTHETIC_SELFTEST | dad75a9448250350e25b01e8639634b018dd80c9ca93c758aa6375ae76a529ca |

## 8. 复现命令

```bash
python -m research_agent run 66 --selftest
python 066_results_version_tag/s066_results_version_tag.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
