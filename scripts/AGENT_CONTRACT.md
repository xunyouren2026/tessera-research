# 步骤实现文件编写契约（智能体群专用）

本契约约束 **100 个步骤正文代码文件** 的编写。每个文件由智能体独立、真实编写，
**不允许用脚本套模板批量生成**。辅助脚本只做整理与验收，不产出步骤代码。

---

## 1. 交付物

为指定步骤 `NNN`（1..100）编写：

```
E:\research_project\NNN_<slug>\sNNN_<slug>.py
```

- 文件放在**该步骤自己的文件夹**内，不在 `research_agent/`、不在 `scripts/`。
- **不少于 1000 行**，且每一行都是真实可执行逻辑、真实数据模型、真实算法、
  真实断言、真实自测或真实文档说明；禁止靠空行/重复注释/复制粘贴灌水。
- 同时按需创建 `E:\research_project\selftest_inputs\NNN_<name>.json`（合成自检材料）。

## 2. 必读文件（先读，再动手）

| 文件 | 用途 |
|---|---|
| `E:\research_project\001_topic_scoping\s001_topic_scoping.py` | **标杆模板**（1980 行，结构照此） |
| `E:\research_project\research_agent\core.py` | Step / RunContext / Check / StepResult / ArtifactStore API |
| `E:\research_project\research_agent\io.py` | 原子写、JSON/CSV/JSONL、SHA-256、markdown 表格 |
| `E:\research_project\research_agent\spec.py` | StepSpec、spec_of |
| `E:\research_project\research_agent\registry.py` | 静态审计规则（会被用来检查你的文件） |
| `E:\research_project\research_agent\verification.py` | 反硬编码审计规则（会被用来检查你的文件） |
| `E:\research_project\steps_data.py` | 找到 `num=NNN` 那条，读 duty/inputs/outputs/acceptance/artifact |
| `E:\research_project\NNN_<slug>\SKILL.md` | 该步骤文档 |

## 3. 文件固定骨架

```python
# -*- coding: utf-8 -*-
"""步骤 NNN/100 · <slug>。

规格（来自 steps_data.py，不复制假规格）：职责 / 输入 / 输出 / 产物 / 验收。
本模块真实做什么；明确写出**不做什么**（不代写研究结论、不伪造数据、
不把本地格式校验说成已查证、不代替人工审批）。
"""
from __future__ import annotations
import ...                       # 标准库为主；numpy 可选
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

之后依次实现：

1. **常量与正则**：方法学参数默认值（须能被 `ctx.config_value()` 覆盖）、
   编译期正则、允许的枚举集合。
2. **领域异常类 4-6 个**：区分输入不合规与程序错误。
3. **dataclass 数据模型**（3-6 个）：每个都有 `to_dict()` / `from_dict()`，
   保证 JSON 往返一致（写进自测）。
4. **真实工具函数**：本步骤需要的文本规范化、解析、数值算法，**在本文件内联实现**。
5. **核心算法函数**：把该步骤的科研职责变成可复算的计算（见第 6 节）。
6. **输入装载**：`load_*(ctx)`，用 `ctx.require_input("NNN_xxx")`。
7. **产物渲染**：主产物 + 结构化 JSON + CSV/JSONL + 核验/自测记录。
8. **`self_test()`**：≥ 30 个确定性用例，返回
   `[{"name":..., "passed":bool, "actual":..., "expected":...}, ...]`，
   必须含已知参考值断言（例如编辑距离、分布分位数、公式结果、往返一致）。
   **自测不能依赖外部文件或网络**；需要模拟响应时用本文件内的私有 fake 类，
   且仅由 `self_test()` 使用。
9. **`class StepNNN(Step)`**：
   - `SPEC_NUM = NNN`、`requires_human`（人工审批/答辩/投稿类必须为 True）、`description`
   - `run()`：装载 → 真实计算 → 写产物 → `ctx.result(...)`
   - `acceptance()`：≥ 8 条 `Check`，每条基于**产物内容或真实计算结果**，
     附 `detail` 与 `evidence` 文件名
   - 建议把断言集中在 `_checks()`，报告渲染需要时可传入报告文本避免自引用
10. `STEP_CLASS = StepNNN`
11. `main(argv)` CLI：`--self-test` / `--selftest` / `--list-tests`；
    `if __name__ == "__main__": sys.exit(main())`

## 4. 绝对禁令（会被自动审计，命中即判不合格）

- 裸 `pass` 语句、`TODO` / `FIXME` / `TBD`、`NotImplementedError`、
  `mock` / `dummy` / `fake data`、中文占位词（待填 / 占位符 / 示例结论）。
- 恒真验收断言：`Check("xxx", True, ...)`（无条件 passed=True）。
- 死代码分支：`if False:` / `if 0:` / `while False:`。
- 在**正文逻辑**里硬编码科研数据或结论：方向名、文献题名、p 值、样本量、
  效应量、准确率、`"结论": "..."`、`显著提升` / `研究表明` / `明显优于基线` 等。
- 把合成数据写进代码分支里当结果。自检材料只能放
  `selftest_inputs/NNN_*.json`，且文件内含
  `"synthetic": true` 和
  `"notice": "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"`。
- `import scipy` / `statsmodels` / `pandas` / `sklearn` / `pytest`：
  **环境里没有这些包**，写了就是跑不通的假实现。只用标准库（numpy 可选）。
- 没有调用任何 `require_input` / `optional_input` / `upstream*` 的步骤
  （结果无法追溯，按硬编码处理）。

## 5. 输入 / 产物契约

- 主产物名 = `spec_of(NNN).artifact_rel`，例如 `002_search_log.md`，
  必须写到 `self.store`（即 `<步骤文件夹>/outputs/`）。
- 若 artifact 以 `/` 结尾（目录型产物）：在该目录内写 ≥ 2 个真实文件，
  外加 `_index.json` 列出文件清单与 SHA-256。
- 建议每步产出 4-6 个文件：主产物、结构化 JSON、明细 CSV/JSONL、
  `NNN_self_test.json`、`NNN_verification.json`。
- `selftest` 模式的输入来自 `selftest_inputs/`，`real` 模式来自 `inputs/`。
  **缺输入就让框架抛 EvidenceError 阻塞，绝不兜底造假数据**。
- 可选读上游：`ctx.upstream(M, optional=True)`（M < NNN），存在则纳入分析；
  不要把上游缺失当作失败，但要在结果 metrics 里如实记录使用了哪些来源。
- 人工步骤（`requires_human=True`）：实现真实的记录/审批/闭环状态机
  （录入字段、时间戳、证据引用、逐条闭环校验），**不要假装程序能替人答辩/投稿**。

## 6. 真实算法要求（按步骤职责选做，必须真的算）

| 类型 | 必须真实实现 |
|---|---|
| 检索/策略 | 布尔检索式构造与规范化、字段限定、时间窗解析、查询去重、命中量统计结构 |
| 筛查/判重 | DOI/标题规范化、Levenshtein/Jaro-Winkler、并查集连通分量、PRISMA 计数 |
| 抽取/矩阵 | schema 校验、字段完整性、来源页码/引文定位、缺失显式标记 |
| 聚类/共识 | TF-IDF 向量、余弦相似、k-means++ 确定性聚类、一致性/矛盾度量 |
| 设计/功效 | 纯 Python 正态/t/卡方分布 CDF 与 PPF、二分求最小样本量、标注近似方法 |
| 标注一致性 | Cohen's kappa / Fleiss kappa / 加权 kappa、置信区间、分歧清单 |
| 实验运行 | 确定性随机种子、逐条记录输入输出、失败分类、结果哈希链 |
| 统计分析 | 配对 t / McNemar / Wilcoxon、bootstrap CI、效应量、Holm/BH 多重校正 |
| 稳健性 | 前提检验（方差齐性/正态性）、留一法、参数扰动、结论翻转记录 |
| 写作/引用 | 章节结构校验、引用 DOI 格式核验、内部数字一致性比对、声明降级日志 |
| 版本/备份 | 文件 SHA-256 清单、tarball/清单生成、完整性复核 |
| 答辩/投稿 | 问题逐条记录、闭环状态机、回执字段校验、人工确认标记 |

数值算法若较复杂，允许在本文件内实现小型数值内核（Lanczos log-gamma、
不完全 beta/gamma 连分数、Acklam 逆正态、二分求根等），并在 `self_test()`
中用已知参考值验证（例如 `normal_cdf(1.96)≈0.9750021`、`chi2_sf(3.84146,1)≈0.05`）。

## 7. 必须实际执行验证（不能只写不跑）

用管理版 Python：`C:\Users\小冰\.workbuddy\binaries\python\versions\3.13.12\python.exe`

本环境终端 stdout 显示异常，**把结果写入 JSON 文件再用 Read 工具读取**：

```bash
python -c "import sys,json,py_compile;from pathlib import Path;root=Path(r'E:\research_project');sys.path.insert(0,str(root));p=root/'NNN_slug'/'sNNN_slug.py';py_compile.compile(str(p),doraise=True);from research_agent.core import context_for;from research_agent.registry import load_step_class;load_step_class(NNN);mod=sys.modules['_research_step_NNN'];cases=mod.self_test();r=load_step_class(NNN)(context_for(NNN,mode='selftest')).execute();out={'lines':len(p.read_text(encoding='utf-8').splitlines()),'selftest_passed':sum(1 for c in cases if c['passed']),'selftest_total':len(cases),'step_passed':r.passed,'failed_checks':[c.as_dict() for c in r.checks if not c.passed],'error':r.error,'note':r.note};(root/'verification'/'agent_NNN.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str),encoding='utf-8')"
```

（`verification/` 目录已存在。）把 `NNN` / `NNN_slug` / `sNNN_slug` 换成实际值。
**必须让 `step_passed=true` 且 `selftest_passed == selftest_total`**，
否则继续修到通过；不要靠删断言、写恒真检查来"通过"。

## 8. 返回报告（给主智能体）

简短报告以下内容：

- 实现文件绝对路径、实际行数（须 ≥1000）
- 新建的 `selftest_inputs/` 文件名
- 内嵌自测 `通过/总数`
- `python -m research_agent run NNN --selftest` 是否 passed
- 该步真实实现的算法要点（2-3 句）
- `verification/agent_NNN.json` 的结果摘要
- 任何未解决的问题（如实写出，不要隐瞒）

---

## 9. 特殊产物格式（重要，禁止伪造文件类型）

部分步骤的 `artifact` 是 `.pdf` 或图件目录。环境里**没有** reportlab /
matplotlib / PIL，因此：

- **`.pdf` 产物**：禁止把 Markdown/文本直接改名成 `.pdf`（那是假文件）。
  必须用纯标准库实现一个最小但**合法**的 PDF 1.4 写入器：
  构造 `Catalog` / `Pages` / `Page` / `Contents` / `Font(Helvetica)` 对象，
  写入内容流（`BT /F1 11 Tf ... Tj ... ET`，对 `(` `)` `\` 转义，
  非 ASCII 文本用 WinAnsi 可表示字符或写成 ASCII 转写并在旁附 `.md` 全文），
  生成正确的字节偏移 `xref` 表与 `trailer`，`%%EOF` 结尾。
  同时输出同名 `.md` 便于人工复核。`self_test()` 里要断言产物以 `%PDF-` 开头、
  含 `xref`、`%%EOF`，且 xref 偏移量与实际字节位置一致。
- **图件/图片目录**：用纯标准库生成合法 **SVG**（XML 声明 + `<svg>` +
  由真实数据映射出的坐标/柱高/标签），不要写假 `.png` 字节。
  目录型产物内至少 2 个真实文件 + `_index.json`（含 SHA-256）。
- **`.docx` / `.xlsx`**：本流程未要求；若遇到，用标准库 `zipfile` 生成
  符合 OOXML 最小结构的文件，不要伪造扩展名。

所有二进制/结构化产物都要能被对应格式的解析器识别；生成函数本身要有
`self_test()` 用例验证文件头、结构与字节级一致性。
