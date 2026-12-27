# 055 系统实现与方法（实现章节稿）

- 章节版本：v0.1-experiment
- 判定参考日期：2026-11-15
- 生成时间（UTC）：2026-12-27T04:27:25+00:00
- 数据来源：SYNTHETIC_SELFTEST
- 数据声明：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE
- 版本指纹（SHA-256）：`cf527130d17b98e86d4175e954e88e25792d5c7f19ae55d9baefad4fff8e8311`
- 版本指纹（FNV-1a 64）：`3739a5101ab63164`
- 原始验收标准：他人可按章节复现；引用 Git 标签与环境快照；不写结果数字

> 本文件由程序依据输入材料渲染。章节正文、参数、标签登记、快照登记与复现命令均来自输入；程序不代写研究内容，不写入结论读数。引用键的逐条解析见引用解析表，数字的结论型/合规型区分见扫描报告。

## 1. 实现章节正文

### 1. 架构（architecture）

## 1. 架构

本章节描述系统的分层 «架构»：数据层、预处理层、计算层与评估层依次通过显式接口连接，层间仅传递带模式标注的中间产物。整体编排见 `src/pipeline/registry.py`，版本基线锁定于 [tag:v0.1-experiment]，运行环境基线见 [snap:env-2026-11-15]。各层的调用顺序在图 1 与表 1 登记，复现时按第 7 节顺序执行。

```python
from pipeline import Registry, Stage
registry = Registry(config='configs/pipeline.yaml')
registry.register(Stage('preprocess'), Stage('train'), Stage('evaluate'))
```

```bash
python -m pipeline run --config configs/pipeline.yaml --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `pipeline_config=configs/pipeline.yaml`（path）— 编排配置路径
- `layer_count=4`（count）— 分层数量

**源码/产物引用**：

- `src/pipeline/registry.py`
- `configs/pipeline.yaml`
- `outputs/055_impl_chapter.md`

**复现命令**：

- `python -m pipeline run --config configs/pipeline.yaml --seed 20261115`
- `git checkout v0.1-experiment`

**逐节可复现性**：齐全

### 2. 数据（data）

## 2. 数据

数据层登记原始语料、切分清单与 «数据血缘» 记录。原始文件通过 DVC 追踪，清单见 `data/manifest.csv`；切分依据 [tag:v0.0-setup] 冻结的划分脚本 `src/data/split.py`。划分比例作为可操作参数登记于本节参数清单，改动须同步更新 [snap:env-2026-11-01]。第 2 节与第 3 节之间的数据交接在表 1 登记，切分随机性由固定种子控制。

```python
from data.split import frozen_split
train_ids, valid_ids, test_ids = frozen_split(manifest='data/manifest.csv', seed=20261115)
```

```bash
dvc pull && python -m data split --manifest data/manifest.csv --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `manifest=data/manifest.csv`（path）— 数据清单
- `split_seed=20261115`（int）— 切分随机种子
- `split_tag=v0.0-setup`（tag）— 划分脚本冻结标签

**源码/产物引用**：

- `data/manifest.csv`
- `src/data/split.py`

**复现命令**：

- `dvc pull`
- `python -m data split --manifest data/manifest.csv --seed 20261115`

**逐节可复现性**：齐全

### 3. 预处理（preprocessing）

## 3. 预处理

«预处理» 阶段执行编码规范化、缺失值标记与特征对齐，全部步骤由 `src/preprocess/normalize.py` 实现，输入输出的模式约束见 `schema/preprocess.json`。规范化阈值作为 «参数赋值» 登记，例如 lowercase=true、max_len=512；缺失值以固定哨兵串标注，不引入统计量。预处理产物写入 `outputs/preprocessed/`，其版本随 [tag:v0.1-experiment] 提交，复现顺序见第 7 节。

```python
from preprocess.normalize import Normalizer
norm = Normalizer(lowercase=True, max_len=512)
norm.apply('data/raw/', out='outputs/preprocessed/')
```

```bash
python -m preprocess run --config configs/preprocess.yaml --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `lowercase=true`（bool）— 是否小写化
- `max_len=512`（tokens）— 最大序列长度
- `missing_sentinel=__MISSING__`（str）— 缺失值哨兵串

**源码/产物引用**：

- `src/preprocess/normalize.py`
- `schema/preprocess.json`

**复现命令**：

- `python -m preprocess run --config configs/preprocess.yaml --seed 20261115`
- `python -m pipeline validate --stage preprocess`

**逐节可复现性**：齐全

### 4. 模型或算法（model_or_algorithm）

## 4. 模型或算法

«模型或算法» 采用确定性前向计算，算子与超参全部由 `src/model/core.py` 与 `configs/model.yaml` 定义，算法结构在图 2 登记。可操作参数见本节参数清单（layers=12、hidden=768、activation=gelu）；随机性由固定种子控制，种子值与环境快照 [snap:env-2026-11-15] 一致。实现仅登记可复算的计算图与参数，评价口径见第 6 节与术语表 «评估协议»。

```python
from model.core import build_graph
graph = build_graph(config='configs/model.yaml', seed=20261115)
```

```bash
python -m model build --config configs/model.yaml --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `layers=12`（count）— 层数
- `hidden=768`（dim）— 隐藏维度
- `activation=gelu`（str）— 激活函数

**源码/产物引用**：

- `src/model/core.py`
- `configs/model.yaml`

**复现命令**：

- `python -m model build --config configs/model.yaml --seed 20261115`
- `python -m pipeline validate --stage model`

**逐节可复现性**：齐全

### 5. 训练与参数（training_and_params）

## 5. 训练与参数

«参数赋值» 在本节集中登记：learning_rate=1e-3、batch_size=32、epochs=50、weight_decay=1e-4、optimizer=adamw。训练入口为 `src/train/runner.py`，配置 `configs/train.yaml`，检查点写入 `outputs/checkpoints/`，命名包含标签 [tag:v0.1-experiment]。复现时须使用 [snap:env-2026-11-15] 登记的解释器与依赖版本，步骤顺序见第 7 节，检查点目录结构在表 2 登记。

```python
from train.runner import Trainer
trainer = Trainer(config='configs/train.yaml', seed=20261115)
trainer.fit(epochs=50, checkpoint_dir='outputs/checkpoints/')
```

```bash
python -m train fit --config configs/train.yaml --seed 20261115 --epochs 50
```

**可操作参数（name=value，合规参数值）**：

- `learning_rate=1e-3`（float）— 学习率
- `batch_size=32`（int）— 批大小
- `epochs=50`（int）— 训练轮次
- `weight_decay=1e-4`（float）— 权重衰减

**源码/产物引用**：

- `src/train/runner.py`
- `configs/train.yaml`

**复现命令**：

- `python -m train fit --config configs/train.yaml --seed 20261115 --epochs 50`
- `python -m pipeline validate --stage train`

**逐节可复现性**：齐全

### 6. 评估协议（evaluation_protocol）

## 6. 评估协议

«评估协议» 规定复现者应在冻结检查点与固定测试清单上运行评估脚本 `src/eval/run.py`，评价口径与阈值参数在本节登记：accuracy_threshold=0.5、decision_mode=argmax、metric_set=frozen。评估流程只产出可复算的判定记录，判定口径的定义见术语表，不在本章写入任何读数；阈值参数为合规 «参数赋值»，与判定读数分别管理。评估入口与 [snap:env-2026-11-15] 及 [tag:v0.1-experiment] 绑定，运行顺序见第 7 节。

```python
from eval.run import evaluate
records = evaluate(checkpoint='outputs/checkpoints/', config='configs/eval.yaml', seed=20261115)
```

```bash
python -m eval run --config configs/eval.yaml --checkpoint outputs/checkpoints/ --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `accuracy_threshold=0.5`（float）— 判定阈值参数，属于合规参数值
- `decision_mode=argmax`（str）— 判定方式
- `metric_set=frozen`（str）— 冻结的评价口径集合

**源码/产物引用**：

- `src/eval/run.py`
- `configs/eval.yaml`

**复现命令**：

- `python -m eval run --config configs/eval.yaml --checkpoint outputs/checkpoints/ --seed 20261115`
- `python -m pipeline validate --stage eval`

**逐节可复现性**：齐全

### 7. 复现步骤（reproduction_steps）

## 7. 复现步骤

«复现命令» 按下列顺序执行：步骤 1 检出 [tag:v0.1-experiment]；步骤 2 依据 [snap:env-2026-11-15] 重建环境；步骤 3 同步数据；步骤 4 执行第 3 节预处理；步骤 5 执行第 5 节训练；步骤 6 运行第 6 节评估协议；步骤 7 执行回归校验。全部命令登记于 `scripts/reproduce.sh`，逐条命令的标识符见引用解析附表，«版本指纹» 用于核对检出版本，环境口径见第 8 节。

```bash
bash scripts/reproduce.sh --tag v0.1-experiment --snapshot snap:env-2026-11-15 --seed 20261115
```

**可操作参数（name=value，合规参数值）**：

- `reproduce_script=scripts/reproduce.sh`（path）— 复现入口脚本
- `target_tag=v0.1-experiment`（tag）— 检出版本标签
- `step_count=7`（count）— 复现步骤数

**源码/产物引用**：

- `scripts/reproduce.sh`
- `outputs/055_reference_resolution.csv`

**复现命令**：

- `bash scripts/reproduce.sh --tag v0.1-experiment --snapshot snap:env-2026-11-15 --seed 20261115`
- `git status --porcelain`

**逐节可复现性**：齐全

### 8. 依赖与环境（dependencies_and_env）

## 8. 依赖与环境

«环境快照» [snap:env-2026-11-15] 登记解释器 Python 3.13.14、操作系统 Windows 10 Education、硬件架构 x86_64、随机种子 seed=20261115 与关键依赖（numpy 2.1.3）。依赖清单见 `environment.yml` 与 `requirements.lock`，与产物文件同版本提交于 [tag:v0.1-experiment]。«版本指纹» 由章节正文、参数与两份登记共同计算，用于核对复现环境一致性；硬件与依赖的口径见术语表，复现前置条件见第 7 节。

```bash
conda env create -f environment.yml && python -m pip check
```

```python
import sys
print(sys.version)
```

**可操作参数（name=value，合规参数值）**：

- `python_version=3.13.14`（version）— 解释器版本
- `numpy_version=2.1.3`（version）— 关键依赖版本
- `global_seed=20261115`（int）— 全局随机种子

**源码/产物引用**：

- `environment.yml`
- `requirements.lock`

**复现命令**：

- `conda env create -f environment.yml`
- `python -m pip check`

**逐节可复现性**：齐全

## 2. 引用键解析（Git 标签与环境快照）

| 章节 | 行 | 引用键 | 种类 | 已解析 | 目标 | 说明 |
|---|---|---|---|---|---|---|
| architecture | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |
| architecture | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| data | 3 | tag:v0.0-setup | tag | 是 | tag:v0.0-setup | 解析到 Git 标签登记（commit=1a0b2c3d5f） |
| data | 3 | snap:env-2026-11-01 | snap | 是 | snap:env-2026-11-01 | 解析到环境快照登记（python=3.13.14） |
| preprocessing | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |
| model_or_algorithm | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| training_and_params | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |
| training_and_params | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| evaluation_protocol | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| evaluation_protocol | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |
| reproduction_steps | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |
| reproduction_steps | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| dependencies_and_env | 3 | snap:env-2026-11-15 | snap | 是 | snap:env-2026-11-15 | 解析到环境快照登记（python=3.13.14） |
| dependencies_and_env | 3 | tag:v0.1-experiment | tag | 是 | tag:v0.1-experiment | 解析到 Git 标签登记（commit=9f2c1a7b4e） |

## 3. Git 标签登记

| 键 | 标签名 | 提交 | 日期 | 关联快照 | 说明 |
|---|---|---|---|---|---|
| tag:v0.1-experiment | v0.1-experiment | 9f2c1a7b4e | 2026-11-15 | snap:env-2026-11-15 | 锁定实现章节对应的代码与数据版本 |
| tag:v0.0-setup | v0.0-setup | 1a0b2c3d5f | 2026-11-01 | snap:env-2026-11-01 | 冻结初始数据切分脚本 |

## 4. 环境快照登记

| 键 | 解释器 | 系统 | 硬件 | 种子 | 关键依赖 | 采集日期 |
|---|---|---|---|---|---|---|
| snap:env-2026-11-15 | 3.13.14 | Windows 10 Education | x86_64 / 16 GiB | 20261115 | numpy 2.1.3, pip 24.2 | 2026-11-15 |
| snap:env-2026-11-01 | 3.13.14 | Windows 10 Education | x86_64 / 16 GiB | 20261101 | numpy 2.1.3 | 2026-11-01 |

## 5. 复现命令登记

| 标识 | 命令 | 说明 |
|---|---|---|
| cmd:checkout | git checkout v0.1-experiment | 检出实现版本标签 |
| cmd:env | conda env create -f environment.yml | 重建运行环境 |
| cmd:data | dvc pull | 同步受版本控制的数据 |
| cmd:preprocess | python -m preprocess run --config configs/preprocess.yaml | 执行预处理 |
| cmd:train | python -m train fit --config configs/train.yaml --seed 20261115 | 执行训练 |
| cmd:evaluate | python -m eval run --config configs/eval.yaml | 执行评估协议 |
| cmd:verify | python -m pipeline validate --stage all | 回归校验 |

## 6. 术语表

| 术语 | 定义 | 别名 |
|---|---|---|
| 架构 | 系统的分层结构与层间接口约定 | architecture |
| 数据 | 原始语料、切分清单及其产物登记 | data |
| 数据血缘 | 产物可追溯到输入文件与上游步骤的来源记录 | provenance |
| 预处理 | 编码规范化、缺失值标记与特征对齐阶段 | preprocessing |
| 参数赋值 | 以 name=value 形式登记的可操作配置值 | parameter assignment |
| 模型或算法 | 确定性计算图与算子、超参的定义 | model, algorithm |
| 训练与参数 | 训练入口、超参与检查点的登记 | training |
| 评估协议 | 冻结检查点与固定测试清单上的评价口径约定 | evaluation protocol |
| 复现步骤 | 按固定顺序执行的复现流程 | reproduction steps |
| 复现命令 | 可执行的 shell 命令及其登记标识 | reproduction command |
| 依赖与环境 | 解释器、操作系统、硬件与依赖版本登记 | dependencies |
| 环境快照 | 某一版本下解释器、系统、硬件、种子与依赖的冻结记录 | environment snapshot |
| 版本指纹 | 由章节正文、参数与登记共同计算的完整性摘要 | version fingerprint |
| Git 标签 | 标记特定提交的版本标签 | git tag |
| 结论型数字 | 结果类的读数，例如评价读数、概率读数、规模读数与差异读数 | result number |
| 实现章节 | 描述系统实现与方法、供他人复现的章节稿 | implementation chapter |

## 7. 全局参数登记

| 参数 | 值 |
|---|---|
| batch_size | 32 |
| dropout | 0.1 |
| epochs | 50 |
| learning_rate | 1e-3 |
| optimizer | adamw |
| seed | 20261115 |
| weight_decay | 1e-4 |

## 8. 校验摘要

- 章节数：8
- 引用键解析记录：14 条
- 数字扫描记录：106 条，其中结论型违规 0 条、合规豁免 106 条
- 结论型数字与合规数字的逐条位置、原文与理由，见扫描报告与扫描明细表。

## 9. 验收标准程序化断言

| 断言 | 通过 | 依据 |
|---|---|---|
| chapter_schema_complete | 是 | 结构 schema：8 节，要求 8 节，schema 问题 0 条 |
| section_numbering_continuous | 是 | 编号序列 [1, 2, 3, 4, 5, 6, 7, 8]，期望 [1, 2, 3, 4, 5, 6, 7, 8] |
| every_section_has_body | 是 | 每节正文达到最小长度且非空 |
| reproducibility_per_section_passed | 是 | 逐节可复现性：8/8 节三要素齐全，缺项节 [] |
| all_reproduction_commands_valid | 是 | 16/16 条复现命令可执行 |
| all_references_resolved_to_registries | 是 | 14/14 条引用键解析到标签/快照登记，悬空 [] |
| reference_table_rows_match | 是 | 引用解析表行数应等于解析记录数 14 |
| no_result_numbers_in_chapter | 是 | 章节正文结论型数字违规 0 条 |
| number_scan_records_have_locations_and_originals | 是 | 扫描记录 106 条，全部带位置与命中原文 |
| number_scan_table_rows_match | 是 | 扫描明细表行数应等于记录数 106 |
| scan_distinguishes_two_number_classes | 是 | 结论型命中与合规豁免均逐条记录，且合规数字有可解释豁免理由 |
| glossary_consistent | 是 | 术语表词条 16 条，悬空术语引用 [] |
| fenced_blocks_balanced_and_tagged | 是 | 围栏块 15 个，未闭合 []，缺语言标记 [] |
| chapter_version_matches_git_tag | 是 | 章节版本 'v0.1-experiment' 在标签登记中可解析 |
| version_fingerprint_recomputable | 是 | 版本指纹可由章节正文/参数/登记复算且一致 |
| structured_json_roundtrip | 是 | 结构化 JSON 反序列化后与写入内容一致 |
| sections_csv_row_count_matches | 是 | 章节清单 CSV 行数应等于章节数 8 |
| markdown_contains_all_sections | 是 | 实现章节稿包含全部 8 节标题与 key |
| report_states_acceptance_criterion | 是 | 主产物回写原始验收标准，便于人工复核 |
| report_declares_data_origin | 是 | 主产物声明数据来源 SYNTHETIC_SELFTEST |
| module_self_test_all_passed | 是 | 内嵌自测 99/99 通过 |
| no_blocking_schema_errors | 是 | 阻塞级 schema/登记错误 0 条 |

