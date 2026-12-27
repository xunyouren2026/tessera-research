# 053 environment_snapshot · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 053/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 记录依赖、版本、随机种子、硬件 |
| 输入 | 052 运行环境 |
| 输出 | 环境快照文件 |
| 产物路径 | outputs/053_env_snapshot.json |
| 验收标准 | 快照含 Python/OS/关键依赖/种子/硬件；与结果文件同版本提交 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`053_environment_snapshot/s053_environment_snapshot.py`
- 是否需人工参与：`否`
- 独立自测：`python 053_environment_snapshot/s053_environment_snapshot.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:39:40+00:00 |
| 结束(UTC) | 2026-12-27T04:39:41+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 环境信息全部运行时真实采集；依赖版本探测不到如实记为未安装；与结果文件引用做双向一致性校验，缺失即判不合格 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| python_version_real | 是 | sys.version 与快照一致；实现=cpython | 053_env_snapshot.json |
| byteorder_and_fs_encoding_real | 是 | 字节序=little；文件系统编码=utf-8；位宽=64 | 053_env_snapshot.json |
| os_platform_real | 是 | platform=Windows-10-10.0.18363-SP0；machine=AMD64 | 053_env_snapshot.json |
| os_processor_field_present | 是 | processor 字段真实记录：AMD64 Family 25 Model 80 Stepping 0, Aut | 053_env_snapshot.json |
| dependencies_matches_input_declared | 是 | 探测模块数 11，声明数 11 | 053_env_snapshot.json |
| dependencies_status_enum_valid | 是 | 全部模块状态属于 installed/importable_no_version/not_installed | 053_env_snapshot.json |
| uninstalled_versions_not_fabricated | 是 | 未安装或未暴露版本的模块不写任何版本号 | 053_env_dependencies.jsonl |
| installed_count_recount | 是 | installed_count=4 与列表复算一致 | 053_env_snapshot.json |
| seeds_registered_match_input | 是 | 登记 5 项；主种子=20261115；框架种子=20261115 | 053_env_snapshot.json |
| env_secret_values_not_disclosed | 是 | 密钥类 7 项，仅记存在与否 | 053_env_snapshot.json |
| env_whitelist_only_categories | 是 | 环境变量记录分类仅含白名单研究项与密钥项 | 053_env_snapshot.json |
| hardware_sections_present | 是 | cpu_count=16；内存可用=True；磁盘可用=True | 053_env_snapshot.json |
| all_declared_files_present | 是 | 声明 9 个文件，存在 9 个 | 053_env_snapshot.json |
| file_digests_recomputed_match | 是 | 逐文件真实读盘复算 SHA-256 与清单记录一致 | 053_env_snapshot.json |
| file_manifest_sha256_matches | 是 | 整份文件清单派生 SHA-256 复算一致 | 053_env_snapshot.fingerprint.json |
| content_sha256_recomputed_from_artifact | 是 | 主产物规范化 JSON 的 SHA-256 指纹复算一致 | 053_env_snapshot.json |
| version_binding_bidirectional_consistent | 是 | 快照与结果文件引用的双向一致性校验通过 | 053_verification.json |
| result_refs_snapshot_id_equal | 是 | 每条结果引用的快照 ID 等于本快照 ID（缺失即不合格） | 053_verification.json |
| result_refs_version_tag_equal | 是 | 每条结果引用的版本标签等于本快照版本标签 | 053_verification.json |
| result_refs_files_present_and_hashed | 是 | 结果文件 1 个，均真实存在并计算 SHA-256 | 053_verification.json |
| snapshot_id_formula_matches | 是 | 快照 ID 由版本标签与主种子按确定性公式重算一致 | 053_env_snapshot.fingerprint.json |
| data_origin_declared | 是 | 数据来源声明 SYNTHETIC_SELFTEST 与运行模式一致 | 053_env_snapshot.json |
| upstream_availability_recorded | 是 | 上游 52 可用性如实记录：True | 053_verification.json |
| module_self_test_all_passed | 是 | 内嵌自测 135/135 通过 | 053_self_test.json |
| structured_json_roundtrip | 是 | 顶层快照 JSON 往返一致 | 053_env_snapshot.json |
| markdown_report_contains_core_sections | 是 | Markdown 报告含 Python/OS/依赖/种子/硬件各段及快照 ID/指纹 | 053_env_snapshot.md |
| fingerprint_file_matches | 是 | 独立指纹文件记录的内容 SHA-256 与主产物一致 | 053_env_snapshot.sha256 |
| csv_row_count_matches_recompute | 是 | CSV 行数与重新渲染的行数一致 | 053_env_snapshot.csv |
| dependency_jsonl_parseable | 是 | 依赖明细 JSONL 可被标准解析器读回且行数匹配 | 053_env_dependencies.jsonl |
| main_artifact_exists | 是 | 主产物 053_env_snapshot.json 存在 | 053_environment_snapshot/outputs/053_env_snapshot.json |
| declared_artifacts_exist | 是 | 声明产物 8 个，实际存在 8 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 29 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_052'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 053_env_dependencies.jsonl | 2759 | c4edb5f17255f3cabbe0515ec99db2fa4463a00c10845ecee01100984c1c7944 |
| 053_env_snapshot.csv | 7469 | 14967374b373b036e685530fe40f154fde07a363dccdf4255f1801fc84288fd1 |
| 053_env_snapshot.fingerprint.json | 539 | 40f5c2ef26e5d65c1672cf1b25774268a4d40d4ff0398f138e4fe6877bb58f5c |
| 053_env_snapshot.json | 15413 | 00939435c805b2d286d013b995d33dc2ae30c824cdda9c7bcf7ce29bd25d7a9d |
| 053_env_snapshot.md | 9201 | 7973bcd214bd5b9b868bb16fe6d66142d738f829c956430beab771f49d8019a8 |
| 053_env_snapshot.sha256 | 295 | 6a5f630ef74b1a352fe0fdcf4c9e7b2bfda7d19af0f59d0e00c29a68ea01f17c |
| 053_self_test.json | 31436 | 0d9c72efd2e6a07ff8f23ba320707584b505113ad9104476c3a713a5cdd36160 |
| 053_verification.json | 2686 | 624e7df505c2201066e0cd73e2c3a1b2e0f375b77ff92612d0894532bb88b30c |
| _manifest.json | 1766 | a30574a6ae4f3f8a239e7f9df27731958b1ae9ad51b81fd3fe1ff7b0fe4f4f61 |
| _result.json | 8723 | daab987181683c6284fed6dc214aa44d48ee9a7e78c2f395701e4e6da1ef9cbb |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| bidirectional_consistent | True |
| content_sha256 | a677067d592f4504c9a1565bd791d3c285db836e6397da8c39cbde5bece65f88 |
| cpu_count | 16 |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "053_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/053_input.json", "rows": 1, "sha256": "e0638249e85cc8cfa082b5e424bd4dd59b037c290fd3c723729d3ce335270792"}, {"name": "upstream_052", "origin": "UPSTREAM_STEP_052", "path": "052_pilot_run_outputs/outputs/052_run_outputs", "rows": 9, "sha256": "aa5772e900294dd2df5258ad18d6db2bb4cc8418fec5017390474586d3d2b8af"}] |
| dependency_count | 11 |
| env_secret_value_disclosed | False |
| file_digest_count | 9 |
| file_manifest_sha256 | 1652e389b1310309933d8f52787b19f90db9217a38e97d1c7df98e8ab361f0a1 |
| installed_dependency_count | 4 |
| mode | selftest |
| platform | Windows-10-10.0.18363-SP0 |
| python_version | 3.13.16 |
| result_reference_count | 1 |
| seed_count | 5 |
| self_test_passed | 135 |
| self_test_total | 135 |
| snapshot_id | esnap-febc65ba5f0af5964de516fe |
| upstream_available | True |
| upstream_step | 52 |
| version_tag | v0.1-experiment |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 053_input | selftest_inputs/053_input.json | SYNTHETIC_SELFTEST | e0638249e85cc8cfa082b5e424bd4dd59b037c290fd3c723729d3ce335270792 |
| upstream_052 | 052_pilot_run_outputs/outputs/052_run_outputs | UPSTREAM_STEP_052 | aa5772e900294dd2df5258ad18d6db2bb4cc8418fec5017390474586d3d2b8af |

## 8. 复现命令

```bash
python -m research_agent run 53 --selftest
python 053_environment_snapshot/s053_environment_snapshot.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
