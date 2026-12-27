# 045_validator · 独立验证器目录

本目录是一个独立、自包含的验证器：含独立入口脚本、规则集、
样本集、逐条验证结果（JSON/CSV/JSONL/MD）、版本指纹与文件清单。
全部内容仅依赖 Python 标准库，不引用任何生成侧模块。

## 文件

- `validator_cli.py`：独立验证器入口（读 rules.json / cases.json，一键运行）。
- `rules.json`：规则集（每条含 ID/字段/约束类型/参数/严重度/错误信息）。
- `cases.json`：已知错误样本集与已知正确样本集。
- `validation_results.json` / `validation_results.csv` / `validation_results.jsonl` / `validation_results.md`：逐条结果多格式渲染。
- `run_summary.json`：错误检出率 / 漏检 / 误报汇总。
- `strict_report.json`：严格模式逐条抛错记录。
- `version_fingerprint.json`：规则 / 脚本 / 样本 / 结果四类 SHA-256 指纹。
- `_index.json`：目录内每个文件的 SHA-256 清单。

## 一键运行

```bash
python validator_cli.py
```

规则集版本 1.0.0，共 13 条规则；
错误样本 11 条，正确样本 5 条。输出不含时间戳，可重复。

## 单命令自检与严格模式

```bash
python validator_cli.py --self-check
python validator_cli.py --raise-on-error
```

`--self-check` 要求已知错误集 100% 检出、正确集 0 误报，否则返回码 3。
`--raise-on-error` 对每条错误样本真实抛错，任一未抛则返回码 4。

## 口径说明

- error 级违规必须报错或判失败；warning 级违规登记但不判失败。
- 本目录只实现并登记验证器，不评价任何实现方法的相对优劣。
- 材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE。
