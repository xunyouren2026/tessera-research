# research_project — 通用科研 100 步能力地图

不绑定任何具体课题。每一步 = 一个英文小文件夹，内含 `SKILL.md`（可被 Agent 调用的
能力描述）+ `outputs/`（产物目录）。**每一步必须有输出物，没有输出物的步骤等于没做。**

## 入口（先读这个）

| 入口 | 用途 |
|---|---|
| `SKILL.md`（项目根） | **路由层**：`research-workflow-100`，判断「用户该走第几步」，8 阶段地图 + 起点路由表 + 硬规则 |
| `NNN_slug/SKILL.md` | **单步技能**：`rp-001-*` … `rp-100-*`，一次只加载当前这一步 |
| `python -m research_agent ...` | 运行框架（`list/spec/run/run-all/audit/verify/ledger`） |

装到技能根目录后（见文末「安装」），Agent 先命中 `research-workflow-100`，再按路由表加载单步。

## 结构

```
research_project/
├── SKILL.md              # 路由层（research-workflow-100）
├── steps_data.py         # 100 步定义：职责/输入/输出/验收/工具/researchkit 映射（唯一真源）
├── scripts/              # 运行期工具（保留在 scripts/，被 research_agent 调用）
│   ├── build_steps.py    # 生成入口（转发 legacy/build_steps.py）
│   ├── next_step.py      # L1 决策器（被 api/cli/orchestrator 调用）
│   └── legacy/build_steps.py  # 模板在此：SKILL_TEMPLATE + render_skill
├── tests/                # 测试/验收脚本（原 scripts/ 中 12 个测试脚本，非运行期依赖）
│   ├── check_step.py     # 单步 10 项硬判定（权威验收）
│   ├── verify_skill_layer.py  # 接入层回归（frontmatter/执行节/死链/账本）
│   ├── verify_smart_skill.py / verify_api.py / verify_001.py / inventory.py
│   └── _byproducts/      # 科研副产品（历史探测日志、_tmp_* 临时脚本），可整体删不影响运行
├── research_tasks.md     # 进度账本（重跑生成器会保留已有状态）
├── research_agent/       # 运行框架（spec/context/registry/ledger）
├── inputs/               # 真实输入材料（当前为空 → 真实模式如实 blocked）
├── selftest_inputs/      # 合成材料（标注 SYNTHETIC，仅供工程自检）
└── 001_topic_scoping/SKILL.md + s001_*.py + outputs/
```

## 使用方式

1. **先看路由**：读根 `SKILL.md`，用「路由：先定起点」表确定用户现在该进哪一步。
2. **执行一步**：只读那一步的 `SKILL.md`，按「职责→输入→输出→执行→验收」走。
3. **跑命令**：
   ```bash
   python -m research_agent spec 070            # 看规格与产物契约
   python -m research_agent run 070 --selftest  # 合成材料自检（非科研证据）
   python -m research_agent run 070             # 真实执行（缺 inputs/ 会 blocked）
   python tests/check_step.py 70                # 机器验收
   ```
4. **登记进度**：`research_tasks.md` 对应行改为「已完成」并提交 Git（附输出物路径）。
5. **改造**：改 `steps_data.py` 后重跑 `python scripts/build_steps.py`；
   **不要手改生成的 `SKILL.md`**（会被模板覆盖）。改模板请改
   `scripts/legacy/build_steps.py` 里的 `SKILL_TEMPLATE` / `render_skill()`。

## 与 research-plugin 的关系（当前为「索引」，未落地）

- 100 个 SKILL.md 的「现成工具/插件」节保留了 researchkit 与 vendored 技能的方法索引，
  但 **`../research-plugin` 在本机不存在**，这些条目已统一标注
  「未安装 / 未随本机安装」，**只作方法参考，不要按路径直接调用**。
- 若要真正启用：把 research-plugin 落地到 `E:\research-plugin`，再把
  `scripts/legacy/build_steps.py` 的 `tool_kind_label()` 与工具行 ref 改回真实路径。
- 本机**真实可调用**的替代技能：`academic-research`、`scientific-agent-skills`、`pdf`、
  `sheet`、`chart-visualization`、`aiq-research-audit`（已写入每个单步 SKILL.md）。
- 仅 9 步含人类判断型「需自建」项（005 gap 归纳、010/025 导师审阅、017 合规提示、
  020 LLM 打标、023 假设识别、048 评估集人工设计、059 人工复核、060 自建脚本）——
  属科研流程本质的人类环节，SKILL.md 已把输入/输出/验收写成可执行契约。

## 设计原则（承自 math-deriv v0.7）

1. 每步验收标准可机器检查（计数、阈值、文件存在性），不靠「感觉做完了」。
2. 验证类步骤（064/070/071/072/078/079/080/084/085/086）与生成步骤物理分离。
3. 阴性结果、失败案例只增不减（035/062）。
4. 输出物全部落盘，进度账本可 diff——科研智能体因此有真实的检查账本。
5. 真实/自检两种模式在 `_result.json` 的 `mode` 字段分离；自检产物不得当科研证据。

## 安装（同步到技能根目录）

```powershell
Copy-Item -LiteralPath "E:\research_project\SKILL.md" `
  -Destination "C:\Users\小冰\DoubaoWork\skills\research-workflow-100\SKILL.md" -Force
```

改完根 `SKILL.md` 需重新同步一次。回归检查：`python tests/verify_skill_layer.py`
（应为 `PASS 100/100`）。
