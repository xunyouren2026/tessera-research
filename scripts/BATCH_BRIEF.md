# 批次公共简报（031–100 步骤智能体群专用）

> 本文件是**约束说明**，不生成任何步骤代码。每个步骤文件仍由智能体独立、真实编写。
> 与 `scripts/AGENT_CONTRACT.md` 一起阅读；两者冲突时以本简报为准（本简报更严格）。
> 验证以 `scripts/check_step.py` 为**唯一权威判定**，任何自造的"通过"都不算数。

---

## 0. 唯一验收命令（必须实际执行，不改验证器）

```bash
cd /e/research_project && /c/Users/小冰/.workbuddy/binaries/python/versions/3.13.12/python.exe scripts/check_step.py NNN
```

- 把 `NNN` 换成你的步骤号（整数，如 `31`）。
- 该命令写 `verification/agent_NNN.json`，并打印摘要。
- **必须 `ok: true`**；否则继续扩写/修复到 ok=true，禁止修改 `check_step.py`、
  禁止删断言、禁止写恒真检查、禁止降低行数、禁止把失败项改名为通过。
- 用 Read 工具读 `verification/agent_NNN.json` 确认，不要只看终端 stdout。

## 1. `check_step.py` 的 10 项硬判定（全部满足才 ok=true）

| # | 判定 | 要求 |
|---|---|---|
| 1 | exists | 实现文件存在 |
| 2 | in_own_folder | 文件在 `NNN_<slug>/` 内 |
| 3 | lines_ge_1000 | **≥1000 行真实代码**（1986 行的 001、2323 行的 002 为标杆；禁止空行/重复注释灌水） |
| 4 | compile | `py_compile` 通过 |
| 5 | import | `registry.load_step_class` 通过 |
| 6 | selftest_ge_40 | `self_test()` **≥40 个**确定性用例 |
| 7 | selftest_all_pass | 全部 passed（含**已知参考值**断言：编辑距离、分布分位数、公式结果、往返一致） |
| 8 | step_passed | 整步 `execute()` passed，`failed_checks=[]`，`error=""` |
| 9 | checks_ge_10 | 验收断言总数 **≥10** 条，且全部基于产物内容/真实复算 |
| 10 | static_clean / hardcode_clean / import_clean | 三审计该步零违规；正文含 `require_input`/`upstream` 数据血缘 |

## 2. 文件固定结构（照抄 001 的骨架与完整度）

路径：`E:\research_project\NNN_<slug>\sNNN_<slug>.py`

```
# -*- coding: utf-8 -*-
"""步骤 NNN/100 · <slug>：职责/输入/输出/产物/验收；明确写出不做什么。"""
from __future__ import annotations
import ...                      # 标准库为主；numpy 可选
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))
from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of
```

依次实现：
1. 常量与正则（方法学默认参数可被 `ctx.config_value()` 覆盖，允许枚举集合）
2. **4-6 个领域异常类**（区分输入不合规 / 程序错误）
3. **≥4 个 dataclass**，每个都有 `to_dict()` / `from_dict()`，JSON 往返一致（写进自测）
4. **≥12 个内联真实算法函数**（文本规范化、解析、数值内核全部本文件内实现）
5. 核心算法：把该步科研职责变成**可复算的计算**
6. 输入装载 `load_*(ctx)`：用 `ctx.require_input('NNN_input', kind='json')`
7. 产物渲染：主产物 + 结构化 JSON + CSV/JSONL + `NNN_self_test.json` + 核验记录
8. `self_test()`：≥40 用例，返回 `[{"name","passed","actual","expected"}]`
9. `class StepNNN(Step)`：`SPEC_NUM = NNN` **字面量**、`requires_human`（审批/答辩/投稿/人工复核类 True）、
   `description`、`run()`（装载→真实计算→写产物→`ctx.result(...)`）、
   `acceptance()`（≥10 条 `Check`，每条附 `detail` 与 `evidence` 文件名）
10. `STEP_CLASS = StepNNN`
11. `main(argv)`：`--self-test` / `--selftest` / `--list-tests`；
    `if __name__ == "__main__": sys.exit(main())`

## 3. 输入与产物契约

- 主产物名 = `spec_of(NNN).artifact_rel`，写到 `self.store`（即 `<步骤文件夹>/outputs/`）。
- **目录型产物**（artifact 以 `/` 结尾或无扩展名）：目录内写 **≥2 个真实文件** +
  `_index.json`（含每个文件的 SHA-256）。
- 建议每步 4-6 个产物：主产物、结构化 JSON、明细 CSV/JSONL、`NNN_self_test.json`、
  `NNN_verification.json`。
- `selftest_inputs/NNN_input.json` 必须含：
  ```json
  {"synthetic": true, "notice": "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE", ...}
  ```
  字段**贴合该步职责**，不与别的步骤共用同一份数据。
- `selftest` 模式输入来自 `selftest_inputs/`，`real` 模式来自 `inputs/`；
  **缺输入就让框架抛 EvidenceError 阻塞，绝不兜底造假数据**。
- 可选上游 `ctx.upstream(M, optional=True)`（M < NNN）：存在则纳入分析，
  缺失**不作失败**，但要在 metrics 里如实记录来源可用/不可用。**禁止伪造上游产物**。
- 人工步骤（`requires_human=True`）：实现真实记录/审批/闭环状态机（字段、时间戳、
  证据引用、逐条闭环校验），**不假装程序能替人答辩、投稿、批准或评审**。

## 4. 绝对禁令（自动审计，命中即不合格）

- 裸 `pass`、`TODO` / `FIXME` / `TBD`、`NotImplementedError`
- `mock` / `dummy` / `fake data`、中文占位词（待填 / 占位符 / 示例结论）
- 恒真断言 `Check("x", True, ...)`、死代码 `if False:` / `if 0:` / `while False:`
- 正文逻辑里硬编码科研数据或结论：方向名、文献题名、p 值、样本量、效应量、
  准确率、`"结论": "..."`、`显著提升` / `研究表明` / `明显优于基线`
- 把合成数据写进代码分支当结果（自检材料只能放 `selftest_inputs/`）
- `import scipy` / `statsmodels` / `pandas` / `sklearn` / `pytest` / `reportlab` /
  `matplotlib` / `PIL`：**环境没有这些包**，写了就是跑不通的假实现
- 无任何 `require_input` / `optional_input` / `upstream*` 调用（按硬编码处理）
- **禁止创建任何批量生成步骤代码的脚本**；禁止修改 `research_agent/`、
  `scripts/check_step.py`、以及**其他步骤**的文件

数值算法若复杂，本文件内实现小型数值内核（Lanczos log-gamma、不完全 beta/gamma
连分数、Acklam 逆正态、二分求根等），并在 `self_test()` 用已知参考值验证，例如
`normal_cdf(1.96)≈0.9750021`、`chi2_sf(3.84146,1)≈0.05`、`levenshtein("kitten","sitting")=3`。

## 5. 特殊产物格式（禁止伪造文件类型）

环境无 reportlab / matplotlib / PIL：

- **`.pdf` 产物**：禁止把文本改扩展名冒充。用纯标准库生成**合法 PDF 1.4**：
  `Catalog` / `Pages` / `Page` / `Contents` / `Font(Helvetica)` 对象、内容流
  （`BT /F1 11 Tf ... Tj ... ET`，转义 `(` `)` `\`，非 ASCII 用 WinAnsi 可表示字符
  或 ASCII 转写并旁附 `.md` 全文）、正确的字节偏移 `xref` 表、`trailer`、`%%EOF`。
  同时输出同名 `.md`。`self_test()` 断言 `%PDF-` 头、`xref`、`%%EOF`、偏移量一致。
- **图件/图片目录**：纯标准库生成合法 **SVG**（XML 声明 + `<svg>` +
  由真实数据映射的坐标/柱高/标签），不写假 `.png` 字节；目录内 ≥2 文件 +
  `_index.json`（含 SHA-256）。
- **`.jsonl` / `.csv` / `.json` / `.md` / `.txt`**：按真实格式写，字段齐全，
  可被标准解析器读回。

二进制/结构化产物必须能被对应格式解析器识别，生成函数本身要有
`self_test()` 用例验证文件头、结构与字节级一致性。

## 6. 返回报告（给主智能体，简短）

- 实现文件绝对路径、**实际行数**（须 ≥1000）
- `selftest_inputs/NNN_input.json` 是否新建/重写
- `self_test` 通过数/总数（须 ≥40 且全过）
- `check_step.py NNN` 的 `ok` 与 `failed_checks`
- 该步真实实现的算法要点（2-3 句）
- 特殊产物（PDF/SVG/目录型）是否真实合法
- **任何未解决的问题如实写出，不要隐瞒**
