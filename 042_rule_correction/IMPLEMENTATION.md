# 042 rule_correction · 实现与验收记录

> 本文件由 `research_agent.core.Step.execute()` 依据本次真实运行结果生成；不手写结论，不补写研究内容。

## 1. 步骤规格（来源：steps_data.py / SKILL.md）

| 字段 | 值 |
|---|---|
| 步骤 | 042/100 |
| 阶段 | 阶段四：数据/材料准备与系统实现（039-055） |
| 职责 | 修正规则，重新生成 |
| 输入 | 041 |
| 输出 | 结构化数据集 v2 + 规则变更记录 |
| 产物路径 | outputs/042_structured_v2/ |
| 验收标准 | 修复前后错误率对比；变更可回溯到具体规则 |
| 步骤文档 | SKILL.md |

## 2. 实现文件

- 代码：`042_rule_correction/s042_rule_correction.py`
- 是否需人工参与：`否`
- 独立自测：`python 042_rule_correction/s042_rule_correction.py --self-test`

## 3. 本次执行

| 字段 | 值 |
|---|---|
| 模式 | real |
| 开始(UTC) | 2026-12-27T04:37:44+00:00 |
| 结束(UTC) | 2026-12-27T04:37:45+00:00 |
| 通过 | 是 |
| 阻塞 | 否 |
| 错误 | 无 |
| 说明 | 修复前后错误率在同一评测样本上由相同检测器重算；变更绑定覆盖率与回归清单均经程序化校验。 |

## 4. 验收断言逐条结果

| 断言 | 通过 | 依据 | 证据文件 |
|---|---|---|---|
| same_evaluation_sample_for_before_after | 是 | 修复前/后评测样本数 6 / 6（应相等且非空） | 042_structured_v2/v1_records.json |
| records_are_reruns_of_parser | 是 | 前后记录均含解析器重跑的错误集合与命中规则 | 042_structured_v2/v2_records.json |
| error_rate_numerators_within_denominators | 是 | 分子/分母 1/6 与 0/6；分母应等于样本数 6 | 042_structured_v2/error_rate_comparison.json |
| point_estimate_recomputed | 是 | 点估计 0.166667/0.000000 与分子/分母复算一致 | 042_structured_v2/error_rate_comparison.json |
| wilson_ci_contains_point_estimate | 是 | Wilson 区间均包含各自点估计 | 042_structured_v2/error_rate_comparison.json |
| grouped_net_equals_fixed_minus_regression | 是 | 按错误类型分组净改善 = 修复数 - 新增回归数（1 行） | 042_structured_v2/error_rate_comparison.json |
| grouped_before_minus_after_equals_net | 是 | 分组前后差与净改善逐行一致 | 042_structured_v2/error_rate_comparison.json |
| csv_row_count_matches_grouped_table | 是 | CSV 行数 1 应等于分组表行数 1 | 042_structured_v2/comparison_table.csv |
| comparison_md_reports_regression_count | 是 | Markdown 对比表显式写出回归数 | 042_structured_v2/error_rate_comparison.md |
| all_changes_bound_no_dangling | 是 | 修订绑定 2/2，案例覆盖 2/2，问题 0 条 | 042_structured_v2/binding_coverage.json |
| field_and_block_binding_full_coverage | 是 | 字段改动 2/2、差异块 2/2 全部绑定 | 042_structured_v2/binding_coverage.json |
| every_diff_block_has_rule_and_case | 是 | 差异块 2 个，均含规则 ID、案例 ID 与变更类型 | 042_structured_v2/rule_changes.json |
| regressions_explicitly_listed_not_hidden | 是 | 重算回归 0 条，显式清单 0 条，逐条一致 | 042_structured_v2/regression_list.json |
| regression_count_in_table_matches | 是 | 分组表回归数合计 0 与重算 0 一致 | 042_structured_v2/error_rate_comparison.json |
| version_fingerprints_recomputed | 是 | v1/v2 规则指纹由产物规则集重新计算一致 | 042_structured_v2/rules_v2.json |
| unified_diff_roundtrip_rebuilds_v2 | 是 | unified diff 文本作用回 v1 规范行可重建 v2 规范行 | 042_structured_v2/rule_diff.txt |
| change_log_hash_chain_verified | 是 | 变更日志 2 条哈希链重算通过 | 042_structured_v2/change_log.jsonl |
| index_sha256_matches_disk | 是 | _index.json 登记 14 个文件且 SHA-256 与磁盘一致 | 042_structured_v2/_index.json |
| self_test_all_passed | 是 | 内嵌自测 90/90 通过 | 042_self_test.json |
| report_states_acceptance_criterion | 是 | 报告回写原始验收标准并显式提及回归 | 042_structured_v2/report.md |
| main_artifact_exists | 是 | 主产物 042_structured_v2 存在 | 042_rule_correction/outputs/042_structured_v2 |
| artifact_dir_nonempty | 是 | 目录型产物内真实文件数 15 |  |
| declared_artifacts_exist | 是 | 声明产物 17 个，实际存在 17 个 |  |
| no_placeholder_in_artifacts | 是 | 产物无占位符 |  |
| has_acceptance_checks | 是 | 本步骤自定义验收断言 20 条（要求 >= 3） |  |
| has_data_provenance | 是 | 数据血缘 2 条，来源 ['RESEARCHER_INPUT', 'UPSTREAM_STEP_041'] | _result.json |

## 5. 产物清单（含 SHA-256）

| 文件 | 字节 | SHA-256 |
|---|---|---|
| 042_self_test.json | 11942 | 61481e95df6115b307752afae07b2548cc5ae3a036bc3617791cda59ebb42da7 |
| 042_structured_v2/_index.json | 3076 | ca5627c319c4aa4df1b0dc4c440026d5622364f70b0dab10d683c9cbd5e39fb3 |
| 042_structured_v2/binding_coverage.json | 866 | 0b6d82092b1cf8089b52b71be08c92e817cf9c1981885063e0f5a65e8d94835e |
| 042_structured_v2/change_log.jsonl | 886 | 4f89f145451bdbf43852b58987910b8dc2d69e9ffeb02c4b89398b6a57cda003 |
| 042_structured_v2/comparison_table.csv | 105 | d738f2f34b4e57aa28f5d4a87ff9017ab24e09fbeed9f9029b67a735cd9b7f39 |
| 042_structured_v2/error_rate_comparison.json | 1054 | 3d0c3577573487c22834585769373be23d8ee8a4c43314e06f46eb29f62137a3 |
| 042_structured_v2/error_rate_comparison.md | 888 | 4a8c6062d78b38e70aab5cc69f20cb1cd78c9065cf7df9680b0ba239a78c3cb7 |
| 042_structured_v2/regression_list.json | 276 | 81a19f5c34cf544dfc6daaa15d30b52716ff622e4825daaa23543100fa261d24 |
| 042_structured_v2/report.md | 2652 | 0c6efe5742119c76ebcdf9651561c86519941f3186d299a6246d9bc4550141ff |
| 042_structured_v2/report_regression.md | 75 | 6b47a6230517d881ee5d19590147595f95d44c49fd331398667651e3068dd840 |
| 042_structured_v2/rule_changes.json | 3706 | a710d1e144610273061cf2aa274f992b00de74eaf6b9615362342f2f20c96d04 |
| 042_structured_v2/rule_diff.txt | 907 | e08c13701afda4ea7820fae053bf94bd709a48acb4b1f5927d00e65fa1d6c0b9 |
| 042_structured_v2/rules_v1.json | 1887 | b29bb2bdee76e9cb0708e9a2eba5e85e4afca801c5e431cc2c7b20906bbd3bc2 |
| 042_structured_v2/rules_v2.json | 1993 | 170abf2776726f921e6a2ddc36e830de3b0fd7c62bcc7711ed9b548cf32c74d4 |
| 042_structured_v2/v1_records.json | 2649 | ffadb806591446bc4d6a3751895d5dac5937e2b379e8eaeed3f38646f0e62db5 |
| 042_structured_v2/v2_records.json | 2682 | 42ba3973058069ce70d535f73d06ef220bb3b04d17a14a7b1b4fd10b272cac42 |
| 042_verification.json | 901 | ec17850baf01971bcada72a04f05ea2f6fa109a9a3e923b9ab0c2d5fbe1d0adc |
| _manifest.json | 3832 | 4fed0a8ad882b8eb68de569e46ae30a4aa71a934b3e7ac0c8e4720ef45992d26 |
| _result.json | 7880 | bd5073178aa704ec7a6ad7cb038cb54dc39fd753a9d0701276af414e8d8e094e |

## 6. 运行指标

| 指标 | 值 |
|---|---|
| data_origins | [{"name": "042_input", "origin": "RESEARCHER_INPUT", "path": "inputs/042_input.json", "rows": 1, "sha256": "20199cfd219fa64fce1c31cb5d9bb2db088ca9bc8ba02b839ca34fd055ad0822"}, {"name": "upstream_041", "origin": "UPSTREAM_STEP_041", "path": "041_manual_spotcheck/outputs/041_spotcheck.md", "rows": 1, "sha256": "6d48afb27c6af4d972e0d8ad8128366e66dcd0587913cf71b4e18fee4c9b3fd6"}] |
| diff_block_coverage | 1.0 |
| error_rate_after | 0.0 |
| error_rate_before | 0.16666666666666666 |
| error_record_after | 0 |
| error_record_before | 1 |
| field_change_coverage | 1.0 |
| fixed_event_count | 1 |
| hash_chain_length | 2 |
| index_file_count | 14 |
| mode | real |
| point_estimate_drop | 0.16666666666666666 |
| record_level_improvement | 1 |
| regression_event_count | 0 |
| regressions_listed | 0 |
| revision_binding_coverage | 1.0 |
| rule_count_v1 | 3 |
| rule_count_v2 | 3 |
| sample_count | 6 |
| self_test_passed | 90 |
| self_test_total | 90 |
| upstream_041_available | True |
| version_fingerprint_v1 | b2349812ab0f2ce7816a21d1962a4ab4b0db524b3c36d47d3be1a731b4275a90 |
| version_fingerprint_v2 | 374b22b85bc97dc6caf6f02433a6c3b79e87f160c5e020357b56ff112c570be3 |


## 7. 数据血缘

| 输入 | 路径 | 来源 | SHA-256 |
|---|---|---|---|
| 042_input | inputs/042_input.json | RESEARCHER_INPUT | 20199cfd219fa64fce1c31cb5d9bb2db088ca9bc8ba02b839ca34fd055ad0822 |
| upstream_041 | 041_manual_spotcheck/outputs/041_spotcheck.md | UPSTREAM_STEP_041 | 6d48afb27c6af4d972e0d8ad8128366e66dcd0587913cf71b4e18fee4c9b3fd6 |

## 8. 复现命令

```bash
python -m research_agent run 42 --selftest
python 042_rule_correction/s042_rule_correction.py --self-test
```

## 9. 口径说明

- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC 的材料，其产物**不是**科研结论，仅用于验证代码路径真实可执行。
- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时步骤被阻塞，程序不生成任何替代内容。
- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。
