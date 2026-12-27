# 046_improved · 改进实现产物目录

本目录是步骤 046 的目录型主产物，包含真实可运行的改进算法程序及其产物。

## 内容

- `improved_program.py`：独立入口脚本（改进程序本身，仅依赖标准库）。
- `improved_params.json` / `improved_samples.json`：目录自持的输入快照。
- `improved_predictions.{json,csv,jsonl,md}`：逐条预测的多格式渲染。
- `improved_model.json`：FIT 阶段产出的模型（词表 / IDF / 先验 / 概率 / 偏置）。
- `improved_version_fingerprint.json`：参数 / 模型 / 预测的 SHA-256。
- `046_differences.{json,md}`：差异点清单（逐条绑定研究问题）。
- `046_undeclared_detection.json`：未声明改进检测报告。
- `046_coverage.json`：差异覆盖度与守恒。
- `046_independence.json`：与 044 基线无共享代码静态校验。
- `046_determinism.json`：确定性重跑字节一致。
- `046_recompute.json`：从落盘模型逐条独立复算的核对。
- `_index.json`：目录内每个文件的 SHA-256 清单。

## 复现

```bash
python improved_program.py
python improved_program.py --verify
```

拟合与预测使用固定种子，同输入重跑产出字节一致。

材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE。
本目录样本数 20 条，来自输入材料，非程序臆造。
本目录只登记改进实现与其差异，不评价与基线的相对优劣。
