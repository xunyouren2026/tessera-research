# 通用 AI 调用协议（AGENT PROTOCOL）

> 这份文档是给**任何 AI 助手**看的。你不需要了解本项目内部模块结构，
> 只要会执行一条命令或会 import 一个函数，就能驱动完整的 100 步科研流程。
> 本技能只做确定性执行、校验、记账；**检索、判断、抽取、成文、下结论由你（AI）负责**。

## 0. 一句话定位

这是一个"科研自动化超级 SKILL"：把科研项目从选题到答辩拆成 100 个可执行、
可验收、有人工闸门的步骤，通过**统一的纯 JSON 接口**暴露给任意 AI 调用。

## 1. 两种调用方式（任选其一）

**方式 A：命令行（任何能跑 shell 的 AI）**

```bash
python -m research_agent api capabilities                    # 自我发现所有能力
python -m research_agent api describe '{"step":19}'          # 查某步契约
python -m research_agent api next '{"goal":"review"}'        # 现在该做第几步
python -m research_agent api run '{"step":19,"mode":"selftest"}'  # 执行一步
python -m research_agent api auto '{"goal":"review","max_steps":5,"mode":"selftest"}'  # 自动推进
```

**方式 B：Python（能执行代码的 AI）**

```python
from research_agent.api import call
resp = call("next", goal="review")   # 返回统一信封 dict
if resp["ok"]:
    print(resp["data"]["recommended_step"])
```

**统一返回信封**（永远如此，异常也不会破坏结构）：

```json
{"api_version": "1.0.0", "action": "next", "ok": true, "error": "", "data": {...}}
```

- `ok=true` 成功；`ok=false` 时读 `error` 字段。
- 命令行 `stdout` **只有这段 JSON**（日志走 stderr），可直接 `json.loads`。
- 退出码：`0` = ok；`2` = ok=false。

## 2. 标准工作流（照这个循环驱动）

```
capabilities ──► status ──► next ──► describe ──► run ──► verify ──┐
   (发现)       (全局)    (决策)     (看契约)    (执行)    (验收)    │
                                                                  ▼
                                              看 stop_code / reason_code 决定下一步
```

1. **发现**：`call("capabilities")` 拿到 12 个 action 及各自参数 schema。
2. **看全局**：`call("status")` 看 100 步账本分布、当前推荐步、交付三句式。
3. **做决策**：`call("next", goal=..., domain=...)` 拿 `recommended_step` 和 `reason_code`。
4. **看契约**：`call("describe", step=N)` 了解这步的输入/输出/产物/验收/是否人工闸门。
5. **执行**：`call("run", step=N, mode="selftest"|"real")`。
6. **验收**：`call("verify", step=N)`，只有 `data.ok=true` 才算工程完成。
7. **自动推进**（可选）：`call("auto", goal=..., max_steps=...)` 一次跑多步，遇闸门自停。

**每次推进后重新 `next`**，因为推荐步会随账本/产物变化。

## 3. 停止原因码（auto 的 `stop_code`）—— 你要据此行动

| stop_code | 含义 | AI 该做什么 |
|---|---|---|
| `COMPLETE` | 目标步已完成 | 收尾；**不要替人宣布科研结论成立** |
| `HUMAN_GATE_PENDING` | 推荐步需人工参与 | 停下来，把 `delivery_contract` 转述给用户，等人工确认 |
| `MISSING_INPUT` | real 模式缺真实输入 | 向用户索要 `inputs/NNN_*.json` 真实材料 |
| `UPSTREAM_NOT_READY` | 上游未就绪 | 先补跑上游步骤 |
| `STEP_FAILED` | 执行未过验收 | 读 `error`/`note` 定位，不要掩盖失败 |
| `MAX_STEPS_REACHED` | 达步数上限 | 调大 `max_steps` 再调 `auto`，或分步推进 |
| `NO_PROGRESS` | 无法继续 | 读 `stop_detail`，通常是输入契约问题 |

## 4. 两个模式（务必分清）

- **`selftest`**：用合成材料跑通工程链路。产物带 `SYNTHETIC ... NOT RESEARCH EVIDENCE`，
  **不是科研证据**，只能证明"代码能跑、契约成立"。
- **`real`**：读真实材料 `inputs/NNN_*.json`。缺输入会 `blocked=true`，
  程序**不会**用 selftest 产物冒充真实结果。

> 对用户汇报时，必须区分这两种模式，禁止把 selftest 通过说成"研究做完了"。

## 5. 人工闸门（绝不代签）

- 46 个步骤的 `requires_human=true`（清单见 `MANIFEST.json` 的 `human_gate_steps`）。
- real 模式下 `auto` 遇到这些步**自动停下**，不替人批准、评审、投稿、答辩。
- 人工确实完成后，才能调 `call("ledger_confirm", step=N, by="确认人")` 如实登记；
  `by` 必填，程序只记录事实、不核验行为本身。

## 6. 检索与 G1 快照门（检索由你做，SKILL 只守门）

1. 你用**自己的检索工具**取得文献命中（本 SKILL 不联网、不检索）。
2. 把命中原文交给 `call("snapshot_gate", records=[...], raw_path="...")` 落 raw 快照并验伪；
   无 raw 快照的记录**不得**进 `inputs/`。
3. 把全文整理成带锚点的材料后，用 `call("materialize", paths=[...])` 物化成 019 输入契约；
   引文逐字核验，缺锚点/假引文会被拒收。

## 7. 交付话术契约（每次向用户汇报都用这三句）

1. **做到了什么**：具体到步号/文件/数字。
2. **没做到什么 + blocked 原因**：如实列缺口、未联网/未调模型/人工闸门待签；
   合成产物标明非科研证据。
3. **下一步该给什么材料**：用户马上能做的动作。

`next` / `status` 返回的 `delivery_contract` 字段已经按这三句生成，直接转述即可，
不要另起一套说法。

## 8. 禁止事项（违反会破坏可信度）

- 不调用模型 API、不联网检索（这是你 AI 侧的事，不是本 SKILL 的事）。
- 不用合成产物冒充真实科研证据。
- 不替人签人工闸门、不替人宣布结论成立。
- 不删改验收断言、不把 `check_step` 不过说成过。
- 不跳步硬做：上游未就绪就先补上游。

## 9. 最小可用示例（端到端）

```python
from research_agent.api import call

assert call("capabilities")["ok"]
status = call("status")["data"]
print("已实现", status["implemented_steps"], "/", status["total_steps"])

decision = call("next", goal="review", domain="中医药质谱鉴别")["data"]
step = decision["recommended_step"]
contract = call("describe", step=step)["data"]
print("下一步", step, contract["duty"], "需人工=", contract["requires_human"])

# 自检跑通工程链路（非科研证据）
res = call("run", step=step, mode="selftest")["data"]
print("执行通过=", res["passed"], "验收断言=", len(res["checks"]))
ver = call("verify", step=step)["data"]
print("机器验收 ok=", ver["ok"])

# 自动推进多步，遇闸门自停
auto = call("auto", goal="review", mode="selftest", max_steps=5)
print("停止原因=", auto["data"]["stop_code"], auto["data"]["stop_detail"])
```
