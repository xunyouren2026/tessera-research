# 步骤 052 · pilot_run_outputs · 试点运行原始输出

> 本目录为**目录型主产物**：两次系统运行的**原始输出**逐条落盘，
> 不筛选、不修饰、不丢弃任何样本。自检产物不是科研结论。

- 验收标准（来自 steps_data.py）：`同评估集同环境；原始输出不筛选不修饰；含运行元数据`
- 数据来源：selftest=`SYNTHETIC_SELFTEST` / real=`RESEARCHER_INPUT`
- 固定种子：`20261115`
- 评估集 SHA-256：`1bf965a7b2bae79f9f810c8056cb27effe1707b98426d37a34b0e476e9a419b0`
- 环境配置指纹：`d42382c9146cc2c9d17c11b6f4c65ed9196d0472610bdcf05f1af90172d7d056`
- 源码 SHA-256：`8dd17f9c440e1fd9990edc75995f533807277edefa3449712fe950fe2fab9165`

## 1. 同评估集同环境校验

| 校验项 | 结果 |
|---|---|
| 评估集指纹一致 | True |
| 环境配置指纹一致 | True |
| Python 版本一致 | True |
| 运行平台一致 | True |
| 是否拦截 | False |
| 说明 | 同评估集同环境，校验通过 |

## 2. 两系统运行概览

| 系统 | 输出记录数 | 失败/非正常样本数 | 状态分布 | 记录哈希 |
|---|---|---|---|---|
| baseline | 12 | 3 | {"error": 1, "failure": 1, "low_score": 1, "ok": 9} | d04b1c9ca8202499855620989b112d97045bb888fb7e9a2135ae32d3cc326af7 |
| improved | 12 | 3 | {"error": 1, "failure": 1, "low_score": 1, "ok": 9} | de97cb25268e276efeeb85803b772693a3966e35a2dde378b9870b24a138a8dc |

## 3. 原始输出守恒与未修饰证明

| 系统 | 守恒通过 | 输入样本数 | 输出记录数 | 依据 |
|---|---|---|---|---|
| baseline | True | 12 | 12 | 输入 12 条 / 输出 12 条，ID 顺序一致=True |
| improved | True | 12 | 12 | 输入 12 条 / 输出 12 条，ID 顺序一致=True |


| 系统 | 未修饰通过 | 直接重算条数 | 依据 |
|---|---|---|---|
| baseline | True | 12 | 逐条直接重算比对 12 条，全部一致 |
| improved | True | 12 | 逐条直接重算比对 12 条，全部一致 |


## 4. 两次运行确定性字节一致校验

| 系统 | 字节一致 | 首次 SHA-256 | 重跑 SHA-256 | 记录数 |
|---|---|---|---|---|
| baseline | True | d04b1c9ca8202499855620989b112d97045bb888fb7e9a2135ae32d3cc326af7 | d04b1c9ca8202499855620989b112d97045bb888fb7e9a2135ae32d3cc326af7 | 12 |
| improved | True | de97cb25268e276efeeb85803b772693a3966e35a2dde378b9870b24a138a8dc | de97cb25268e276efeeb85803b772693a3966e35a2dde378b9870b24a138a8dc | 12 |

## 5. 运行元数据

| 字段 | 值 |
|---|---|
| python_version | 3.13.16 |
| platform | Windows-10-10.0.18363-SP0 |
| machine | AMD64 |
| seed | 20261115 |
| eval_set_sha256 | 1bf965a7b2bae79f9f810c8056cb27effe1707b98426d37a34b0e476e9a419b0 |
| env_snapshot_ref | 052_run_outputs/environment.json |
| env_snapshot_sha256 | 4adfa5d31dae1882c88685841d79fd9b4024d86f28b2d97dee565ce60c674144 |
| source_sha256 | 8dd17f9c440e1fd9990edc75995f533807277edefa3449712fe950fe2fab9165 |
| started_at | 2026-12-27T04:27:24+00:00 |
| finished_at | 2026-12-27T04:27:24+00:00 |
| parameters | `{"cost_unit_ms": 0.35, "jitter_scale": 0.02, "low_score_threshold": 0.6}` |

## 6. 目录产物清单（_index.json 含每文件 SHA-256）

- 目录内真实文件数：`8`
- 逐文件 SHA-256 清单见同目录 `_index.json`（写入阶段生成），
  覆盖：`raw_outputs.jsonl`、`raw_outputs.csv`、`raw_outputs.json`、`run_metadata.json`、`environment.json`、`determinism_report.json`、`README.md`、`report.txt`。

## 7. 多格式输出

- `raw_outputs.jsonl`：原始输出逐条 JSONL（每行一条记录）
- `raw_outputs.csv`：原始输出逐条 CSV
- `raw_outputs.json`：结构化原始输出 + content_sha256
- `run_metadata.json` / `environment.json`：运行元数据与环境快照
- `determinism_report.json`：确定性/守恒/未修饰/同环境校验明细
- `README.md` / `report.txt`：人读报告
- `_index.json`：目录内每个文件的 SHA-256 清单

说明：低分、异常（error）、超时（timeout）样本全部逐条保留，
失败样本显式计数；程序不对两系统输出下任何优劣判断。
