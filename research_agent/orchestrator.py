# -*- coding: utf-8 -*-
"""自动编排器（科研自动化闭环，纯确定性）。

把 L1 决策 + 单步执行 + 验收串成一条可自动推进、可审计的闭环：
    decide（下一步） → 前置检查（人工闸门/缺输入/上游） → execute → 记录 trace → 再 decide

硬性安全边界（不可越界）：
  * 人工闸门（requires_human=True）在 real 模式一律停下，交给人类；程序**不代签**；
  * real 模式缺真实输入（inputs/NNN_*.json）就停，标 blocked，**不回退 selftest 产物冒充**；
  * selftest 模式只验证工程链路，产物标 SYNTHETIC、非科研证据；
  * 不调用模型、不联网、不抽取字段、不下科研结论；
  * 同一步不重复执行（防死循环），受 max_steps 约束。

退出状态用结构化原因码表达，任何 AI 都能按 code 分支处理：
    COMPLETE / HUMAN_GATE_PENDING / MISSING_INPUT / UPSTREAM_NOT_READY /
    STEP_FAILED / MAX_STEPS_REACHED / NO_PROGRESS

用法：
    python -m research_agent api auto '{"goal":"review","mode":"selftest","max_steps":5}'
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from . import io  # noqa: E402

STOP_CODES = {
    "COMPLETE": "目标步骤已完成，正常收尾（程序不替人宣布科研结论成立）",
    "HUMAN_GATE_PENDING": "推荐步是人工闸门，需人类操作，程序停在此处不代签",
    "MISSING_INPUT": "real 模式缺真实输入 inputs/NNN_*.json，程序停在此处不伪造",
    "UPSTREAM_NOT_READY": "上游步骤未就绪，需先补跑上游，程序停在此处不硬跳",
    "STEP_FAILED": "步骤执行未通过验收，程序停在失败步，不掩盖失败",
    "MAX_STEPS_REACHED": "达到 max_steps 上限，安全停止",
    "NO_PROGRESS": "决策没有给出可推进的下一步，安全停止",
}


def _decide(goal: str | None, domain: str, start_from: int = 1) -> dict[str, Any]:
    """直接调用 L1 决策内核（纯读，零模型零联网）。

    start_from 是编排器自己的推进指针：已成功执行的步不回退账本、
    不伪造"已完成"（那是人工闸门），而是把指针前移，让决策从后续步找。
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    import next_step as ns  # type: ignore
    from .ledger import Ledger

    facts = ns.collect_facts(ROOT, Ledger())
    return ns.decide(facts, goal=goal, domain=domain,
                     start_from=start_from, root=ROOT, max_steps=3)


def _requires_human(num: int) -> bool:
    from .registry import import_audit
    audit = import_audit()
    return any(str(n)[:3].isdigit() and int(str(n)[:3]) == num
               for n in audit.get("requires_human", []))


def _run_step(num: int, mode: str) -> dict[str, Any]:
    from .registry import load_step_class
    from .core import context_for

    klass = load_step_class(num)
    ctx = context_for(num, mode=mode)
    result = klass(ctx).execute()
    out = result.as_dict()
    out["mode"] = mode
    return out


def run_auto(*, goal: str | None = None, domain: str = "",
             mode: str = "selftest", max_steps: int = 10) -> dict[str, Any]:
    """推进科研自动化闭环；返回结构化 trace 与停止原因。"""
    if mode not in ("selftest", "real"):
        raise ValueError(f"未知 mode={mode!r}")
    if not 1 <= max_steps <= 100:
        raise ValueError("max_steps 应在 1..100")

    trace: list[dict[str, Any]] = []
    visited: set[int] = set()
    cursor = 1  # 编排器推进指针：跳过已成功执行的步，不回写账本、不代签
    stop_code = "NO_PROGRESS"
    stop_detail = STOP_CODES["NO_PROGRESS"]

    for _ in range(max_steps):
        decision = _decide(goal, domain, start_from=cursor)
        rec = decision.get("recommended_step")
        reason = decision.get("reason_code", "")

        # 全部完成
        if rec is None or reason == "COMPLETE":
            stop_code = "COMPLETE"
            stop_detail = STOP_CODES["COMPLETE"]
            trace.append({"action": "complete", "reason_code": reason,
                          "delivery_contract": decision.get("delivery_contract", {})})
            break

        try:
            num = int(rec)
        except (TypeError, ValueError):
            stop_code = "NO_PROGRESS"
            stop_detail = f"决策给出非法 recommended_step={rec!r}"
            break

        # 同一步不重复执行：把推进指针前移，让决策从后续步找（不回写账本/不代签）
        if num in visited:
            next_cursor = max(cursor, num + 1)
            if next_cursor > 100:
                stop_code = "COMPLETE"
                stop_detail = "已推进过全部 100 步，安全收尾"
                break
            cursor = next_cursor
            trace.append({"action": "advance", "step": num, "cursor": cursor})
            continue
        visited.add(num)

        # 人工闸门：real 模式一律停，不代签
        if mode == "real" and _requires_human(num):
            stop_code = "HUMAN_GATE_PENDING"
            stop_detail = (f"步骤 {num:03d} 需要人工参与；请人工完成后用 "
                           f"`ledger_confirm` 如实登记，程序不代签")
            trace.append({"action": "human_gate", "step": num,
                          "reason_code": reason})
            break

        # real 模式缺输入：停，不回退 selftest 冒充
        missing = decision.get("missing_inputs") or []
        blocked_by = decision.get("blocked_by") or []
        if mode == "real" and missing:
            stop_code = "MISSING_INPUT"
            stop_detail = f"步骤 {num:03d} 缺真实输入：{missing}"
            trace.append({"action": "missing_input", "step": num,
                          "missing": missing})
            break
        if mode == "real" and blocked_by:
            stop_code = "UPSTREAM_NOT_READY"
            stop_detail = f"步骤 {num:03d} 上游未就绪：{blocked_by}"
            trace.append({"action": "blocked_by", "step": num,
                          "blocked_by": blocked_by})
            break

        # 执行
        res = _run_step(num, mode)
        entry = {
            "action": "execute",
            "step": num,
            "slug": res.get("slug", ""),
            "reason_code": reason,
            "mode": mode,
            "passed": bool(res.get("passed")),
            "blocked": bool(res.get("blocked")),
            "error": res.get("error", ""),
            "note": res.get("note", ""),
            "checks": len(res.get("checks", [])),
        }
        trace.append(entry)

        if not res.get("passed"):
            stop_code = "STEP_FAILED"
            stop_detail = (f"步骤 {num:03d} 执行未通过："
                           f"{res.get('error') or res.get('note') or '验收未过'}")
            break
        # 执行成功：推进指针前移（账本仍为待验证，留给人工闸门，不伪造已完成）
        cursor = max(cursor, num + 1)
        if cursor > 100:
            stop_code = "COMPLETE"
            stop_detail = "已执行通过全部 100 步，安全收尾"
            break

    else:
        stop_code = "MAX_STEPS_REACHED"
        stop_detail = f"达到 max_steps={max_steps} 上限，安全停止"

    return {
        "goal": goal,
        "domain": domain,
        "mode": mode,
        "max_steps": max_steps,
        "stop_code": stop_code,
        "stop_detail": stop_detail,
        "stop_meaning": STOP_CODES[stop_code],
        "completed": stop_code == "COMPLETE",
        "executed_steps": [t["step"] for t in trace if t.get("action") == "execute"
                           and t.get("passed")],
        "trace": trace,
        "notice": ("SELFTEST 模式产物非科研证据" if mode == "selftest"
                   else "REAL 模式；人工闸门与结论仍需人类确认"),
        "generated_at": io.utc_now_iso(),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="orchestrator")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--goal")
    parser.add_argument("--domain", default="")
    parser.add_argument("--mode", default="selftest", choices=("selftest", "real"))
    parser.add_argument("--max-steps", type=int, default=5)
    args = parser.parse_args(argv)

    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                          "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2

    report = run_auto(goal=args.goal, domain=args.domain,
                      mode=args.mode, max_steps=args.max_steps)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if report["completed"] or report["stop_code"] in (
        "HUMAN_GATE_PENDING", "MISSING_INPUT", "UPSTREAM_NOT_READY",
        "MAX_STEPS_REACHED") else 2


def self_test() -> list[dict[str, Any]]:
    """不跑真实 100 步（太慢），用纯逻辑断言验证闭环安全属性。"""
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    add("stop_codes_defined", len(STOP_CODES) >= 7)
    add("human_gate_never_autosign",
        "不代签" in STOP_CODES["HUMAN_GATE_PENDING"])

    # 真实跑一次 selftest 闭环（最多 2 步，验证端到端结构）
    report = run_auto(goal=None, domain="", mode="selftest", max_steps=2)
    add("auto_returns_envelope_keys",
        all(k in report for k in ("stop_code", "stop_detail", "trace",
                                  "executed_steps", "completed", "notice")))
    add("auto_stop_code_valid", report["stop_code"] in STOP_CODES)
    add("auto_trace_consistent",
        len(report["trace"]) <= 2 and
        report["executed_steps"] == [t["step"] for t in report["trace"]
                                     if t.get("action") == "execute" and t.get("passed")])
    add("auto_selftest_not_evidence", "非科研证据" in report["notice"])
    add("auto_no_duplicate_steps",
        len(set(report["executed_steps"])) == len(report["executed_steps"]))

    # 非法参数
    try:
        run_auto(mode="bad")
        add("reject_bad_mode", False)
    except ValueError:
        add("reject_bad_mode", True)
    try:
        run_auto(max_steps=0)
        add("reject_bad_maxsteps", False)
    except ValueError:
        add("reject_bad_maxsteps", True)

    return cases


if __name__ == "__main__":
    raise SystemExit(main())
