# 052 pilot_run_outputs · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 052/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 基线与改进各跑一遍，记录原始输出 |
| 输入 | 051 + 044 + 046 |
| 输出 | 原始运行输出（两系统） |
| 产物路径 | outputs/052_run_outputs/ |
| 验收标准 | 同评估集同环境；原始输出不筛选不修饰；含运行元数据 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`052_pilot_run_outputs/s052_pilot_run_outputs.py`
- 是否需人工参与：`否`
- 独立自测：`python 052_pilot_run_outputs/s052_pilot_run_outputs.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | selftest |
| 开始(UTC) | 2026-12-27T04:27:24+00:00 |
| 结束(UTC) | 2026-12-27T04:27:24+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 评估集、系统参数、环境配置、种子均来自输入材料；程序只做确定性逐条计算、原始输出登记、守恒/未修饰/确定性/同环境校验与运行元数据登记，不筛选不修饰不丢弃样本，不下科研结论 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| conservation_baseline | 是 | 系统 baseline: 输入 12 / 落盘 12 条 | 052_run_outputs/raw_outputs.json |
| conservation_improved | 是 | 系统 improved: 输入 12 / 落盘 12 条 | 052_run_outputs/raw_outputs.json |
| jsonl_row_count_matches | 是 | raw_outputs.jsonl 24 行 / 应 24 条 | 052_run_outputs/raw_outputs.jsonl |
| csv_row_count_matches | 是 | raw_outputs.csv 24 行 / 应 24 条 | 052_run_outputs/raw_outputs.csv |
| json_record_count_matches | 是 | raw_outputs.json 24 条 / 应 24 条 | 052_run_outputs/raw_outputs.json |
| same_eval_set_fingerprint | 是 | 两次运行评估集指纹均等于 1bf965a7b2bae79f... | 052_run_outputs/determinism_report.json |
| same_environment_fingerprint | 是 | 两次运行环境指纹均等于 d42382c9146cc2c9... | 052_run_outputs/determinism_report.json |
| common_basis_not_blocked | 是 | 同评估集同环境校验：同评估集同环境，校验通过 | 052_run_outputs/determinism_report.json |
| determinism_baseline_bytes_identical | 是 | 系统 baseline 两次运行哈希 d04b1c9ca8202499... | 052_run_outputs/determinism_report.json |
| determinism_improved_bytes_identical | 是 | 系统 improved 两次运行哈希 de97cb25268e276e... | 052_run_outputs/determinism_report.json |
| content_hash_matches_direct_computation | 是 | raw_outputs.json / JSONL / 直接重算三处内容哈希一致 | 052_run_outputs/raw_outputs.json |
| no_tamper_baseline | 是 | 系统 baseline 直接重算比对 12 条全部一致 | 052_run_outputs/raw_outputs.json |
| no_tamper_improved | 是 | 系统 improved 直接重算比对 12 条全部一致 | 052_run_outputs/raw_outputs.json |
| failure_samples_explicitly_recorded | 是 | 非正常样本 6 条全部逐条保留且显式计数 | 052_run_outputs/run_metadata.json |
| all_sample_ids_present | 是 | 每系统均覆盖全部 12 个样本 ID | 052_run_outputs/raw_outputs.json |
| run_metadata_complete | 是 | 元数据含 Python/平台/种子/评估集 SHA/环境快照/源码指纹/时间戳/参数 | 052_run_outputs/run_metadata.json |
| run_metadata_timestamps_ordered | 是 | 起 2026-12-27T04:27:24+00:00 / 止 2026-12-27T04:27:24+00:00 | 052_run_outputs/run_metadata.json |
| environment_snapshot_reference_valid | 是 | 环境快照引用 052_run_outputs/environment.json 与落盘文件哈希一致 | 052_run_outputs/environment.json |
| dir_index_sha256_valid | 是 | _index.json 校验 8 个文件 SHA-256 | 052_run_outputs/_index.json |
| multi_format_artifacts_present | 是 | JSONL/JSON/CSV/Markdown/TXT 齐全，Markdown 回写指纹与验收标准 | 052_run_outputs/README.md |
| raw_output_unmodified_for_failure_samples | 是 | 4 条异常/超时记录的原始输出为空且哈希完整 | 052_run_outputs/raw_outputs.json |
| raw_record_roundtrip_consistent | 是 | 落盘记录通过 RawRecord.from_dict/to_dict 往返一致 | 052_run_outputs/raw_outputs.json |
| module_self_test_all_passed | 是 | 内嵌自测 116/116 通过 | 052_self_test.json |
| main_artifact_exists | 是 | 主产物 052_run_outputs 存在 | 052_pilot_run_outputs/outputs/052_run_outputs |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 9 |  |
| declared_artifacts_exist | 是 | 声明产物 11 个，实际存在 11 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 23 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 4 条，来源 ['SYNTHETIC_SELFTEST', 'UPSTREAM_STEP_044', 'UPSTREAM_STEP_046', 'UPSTREAM_STEP_051'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 052_run_outputs/_index.json | 1743 | 86947b69b7ac700a10f48ce37f37607d9077f2e270aa5d4fc90f803f877a116f |
| 052_run_outputs/determinism_report.json | 1761 | 65b54397678ef10237d0ef11f8fb8fdfbd169f4dca47e49afaf7831a5506b908 |
| 052_run_outputs/environment.json | 497 | 4adfa5d31dae1882c88685841d79fd9b4024d86f28b2d97dee565ce60c674144 |
| 052_run_outputs/raw_outputs.csv | 2951 | 45b6ad9fdad2817cb7a5c94becbefa17aa39ae8c64c02db0c6bd5d9c158df38b |
| 052_run_outputs/raw_outputs.json | 8240 | 042e42d41b4b85565f11f14d3e10d0711e33144abcee2b775524604281a33bdb |
| 052_run_outputs/raw_outputs.jsonl | 5770 | 1d71d6b7619593aa1b261e112b2efe30c5756d65de13672294c27513c01d8a56 |
| 052_run_outputs/README.md | 4060 | f48e91d0123b64732326f575cc75144fd70bab05c2b35d85cbcf1dc8c69f5d1e |
| 052_run_outputs/report.txt | 1423 | f55dc1cf7f312298a2574ccf525eaab7db730828d25937af5d2413e5aa462e0d |
| 052_run_outputs/run_metadata.json | 1035 | ef4a742739dbcfcd80790ba9ad474400415ae3e010cf437c692e86a2404b6b9b |
| 052_self_test.json | 44069 | 54b70085f246dddd1f183823a9c51bf2d39989e0913361c5c7902e3c98bbbd04 |
| 052_verification.json | 2391 | cb732eed8ccf51aee558617150d40356cbcb796f1905d6d09850b927883c86d9 |
| _manifest.json | 2467 | aa9737ec88f4255e60c20b0289bae988f522f9949055fa277d744988e5d427cb |
| _result.json | 9200 | cd9b5189c71a0d332c57a3edf16da955b3c2526a21572071e57195eee4e17227 |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| common_basis_blocked | False |
| conservation_all_ok | True |
| data_origin | SYNTHETIC_SELFTEST |
| data_origins | [{"name": "052_input", "origin": "SYNTHETIC_SELFTEST", "path": "selftest_inputs/052_input.json", "rows": 1, "sha256": "c0c2eaa4867b95605715257147175a132b049ae23ebf47a91cdd1ccdf3c24e59"}, {"name": "upstream_051", "origin": "UPSTREAM_STEP_051", "path": "051_gold_standard/outputs/051_gold.json", "rows": 1, "sha256": "a45cb0b54f07c36d75a68784071d9a9978e8f6e444c70b2a68678955dfee984d"}, {"name": "upstre |
| determinism_all_identical | True |
| dir_file_count | 8 |
| env_fingerprint | d42382c9146cc2c9d17c11b6f4c65ed9196d0472610bdcf05f1af90172d7d056 |
| eval_set_sha256 | 1bf965a7b2bae79f9f810c8056cb27effe1707b98426d37a34b0e476e9a419b0 |
| failure_samples_explicit_count | 6 |
| mode | selftest |
| near_duplicate_ids | 41 |
| no_tamper_all_ok | True |
| records_per_system | 12 |
| sample_count | 12 |
| seed | 20261115 |
| self_test_passed | 116 |
| self_test_total | 116 |
| source_sha256 | 8dd17f9c440e1fd9990edc75995f533807277edefa3449712fe950fe2fab9165 |
| status_counts | {"baseline": {"error": 1, "failure": 1, "low_score": 1, "ok": 9}, "improved": {"error": 1, "failure": 1, "low_score": 1, "ok": 9}} |
| system_ids | ["baseline", "improved"] |
| total_output_records | 24 |
| upstream_044_available | True |
| upstream_044_file_count | 11 |
| upstream_046_available | True |
| upstream_046_file_count | 18 |
| upstream_051_available | True |
| upstream_051_file_count | 1 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 052_input | selftest_inputs/052_input.json | SYNTHETIC_SELFTEST | c0c2eaa4867b95605715257147175a132b049ae23ebf47a91cdd1ccdf3c24e59 |
| upstream_051 | 051_gold_standard/outputs/051_gold.json | UPSTREAM_STEP_051 | a45cb0b54f07c36d75a68784071d9a9978e8f6e444c70b2a68678955dfee984d |
| upstream_044 | 044_baseline_implementation/outputs/044_baseline | UPSTREAM_STEP_044 | fd7177d7219dce44cd427691ff0ef4aef6243b006f0cc37e70dae326f5aa8116 |
| upstream_046 | 046_improved_implementation/outputs/046_improved | UPSTREAM_STEP_046 | 72cb444cc908a45ca75aedc68ae553b7070e736ad45531d19d00459e5c54cb21 |

## 8. 复现命令

```bash
python -m research_agent run 52 --selftest
python 052_pilot_run_outputs/s052_pilot_run_outputs.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
