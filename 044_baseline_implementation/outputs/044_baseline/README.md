# 044_baseline · 独立基线目录

本目录是一个独立、自包含的基线实现：含独立入口脚本、独立参数、
独立样本快照、独立输出与版本指纹。全部内容仅依赖 Python 标准库。

## 文件

- `baseline_cli.py`：独立入口脚本（训练/拟合 + 预测，一键运行）。
- `params.json`：登记的基线参数（含固定种子）。
- `samples.json`：带标签样本快照（本目录自持，无需外部数据）。
- `model.json`：阶段一 FIT 产出的词表与 log 概率参数。
- `predictions.json` / `.csv` / `.jsonl` / `.md`：逐条预测的多格式渲染。
- `version_fingerprint.json`：算法/版本/参数/模型/代码/预测的 SHA-256 指纹。
- `_index.json`：目录内每个文件的 SHA-256 清单。

## 一键运行

```bash
python baseline_cli.py
```

从 `samples.json` 与 `params.json` 读输入，真实完成分层划分、词频拟合、
逐条打分，并写出全部预测文件与版本指纹。输出不含时间戳，可重复。

## 单命令重跑并验证输出哈希一致

```bash
python baseline_cli.py --verify
```

该命令在内存中重新计算 predictions.json 的字节并与已落盘文件比对，
一致则打印其 SHA-256 并返回码 0，否则返回码 3。

## 口径说明

- 种子 seed=4417；训练比例 train_fraction=0.7。
- 本目录样本数 20 条，来自自检/录入输入，非本程序臆造。
- 本目录仅实现并登记基线，不评价其与任何改进方法的相对优劣。
- 材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE。
