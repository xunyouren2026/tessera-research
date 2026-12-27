# 047_tests · 单元测试套件目录

本目录是步骤 047 的目录型产物：一套只用标准库 unittest 的真实测试套件，
含被测函数模块、三类测试用例、一键运行入口、逐用例报告与 SHA-256 清单。

## 文件

- `under_test.py`：被测函数模块（确定性纯函数，仅依赖标准库）。
- `test_suite.py`：unittest 测试用例（normal / boundary / exceptional）。
- `run_tests.py`：一键运行入口（unittest discover）。
- `console_output.txt`：TextTestRunner 真实输出文本。
- `test_registry.csv` / `test_registry.json` / `test_registry.jsonl`：登记表多格式渲染。
- `test_results.json`：逐用例结果 + 汇总 + 失败明细 + 假绿检测。
- `test_report.md`：测试报告（逐用例结果 + 汇总 + 失败明细 + 指纹）。
- `fingerprints.json`：测试源码与结果的 SHA-256 指纹。
- `_index.json`：目录内每个文件的 SHA-256 清单。

## 三类用例

| 类别 | 数量 |
|---|---|
| normal | 14 |
| boundary | 17 |
| exceptional | 14 |

异常类别的每个用例都使用 with self.assertRaises(...) 断言报错。

## 一键运行

```bash
python run_tests.py
```

或单独运行套件：python test_suite.py

本轮真实执行：45 个用例，通过 45 个，
失败 0 个，错误 0 个，通过率 1.000000。
