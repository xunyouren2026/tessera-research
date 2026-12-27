# -*- coding: utf-8 -*-
"""统一程序化 API —— 任何 AI 调用本「超级 SKILL」的唯一稳定入口。

设计目标（协议无关）：
  * 调用方只需能执行一条命令 ``python -m research_agent api <action>``，
    或 ``from research_agent.api import call``，不需要了解本项目的内部模块结构；
  * 所有 action 输入是 JSON 兼容参数，返回是 JSON 兼容 dict，统一信封：
        {"api_version": "1.0.0", "action": ..., "ok": bool,
         "error": str, "data": {...}}
  * **异常不外泄**：任何内部异常都转成 ok=false + error，调用方永远拿到结构化结果；
  * 零模型、零联网、零隐含副作用（除显式 run/auto 与状态写入）；
  * 能力自描述：``capabilities`` 返回每个 action 的参数 schema，AI 可自我发现。

这是"智能 SKILL"与"任意 AI 大脑"之间的确定性合同：AI 负责判断与取材，
本 API 负责执行、校验、记账，且绝不替 AI 下科研结论、不代签人工闸门。

用法：
    python -m research_agent api capabilities
    python -m research_agent api describe '{"step":19}'
    python -m research_agent api run '{"step":19,"mode":"selftest"}'
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from . import io  # noqa: E402

API_VERSION = "1.0.0"
VALID_GOALS = ("topic", "review", "design", "experiment",
               "analysis", "paper", "revision", "defense")
VALID_MODES = ("selftest", "real")

# action -> (一句话说明, 参数 schema)。capabilities 直接返回它，AI 据此自我发现。
ACTION_SPECS: dict[str, dict[str, Any]] = {
    "capabilities": {
        "description": "列出所有可调用 action 及其参数 schema（自我发现入口）",
        "params": {},
    },
    "manifest": {
        "description": "返回机器可读技能清单 MANIFEST.json 的内容",
        "params": {},
    },
    "status": {
        "description": "返回全局状态：100 步账本分布、验收统计、当前推荐步",
        "params": {},
    },
    "describe": {
        "description": "返回某一步的机器可读契约（输入/输出/产物/验收/人工闸门/命令）",
        "params": {"step": "int 1..100"},
    },
    "next": {
        "description": "L1 决策：现在该做第几步、为什么、缺什么材料",
        "params": {
            "goal": f"str 可选，{','.join(VALID_GOALS)}",
            "domain": "str 可选，研究主题（仅用于缩小范围，不写结论）",
            "from_step": "int 可选，起点步 1..100，默认 1",
            "no_write": "bool 可选，只读不落 verification/next_step.json",
        },
    },
    "run": {
        "description": "执行单步；real 模式缺输入会 blocked（不伪造）",
        "params": {
            "step": "int 1..100",
            "mode": f"str 可选 {','.join(VALID_MODES)}，默认 real",
            "strict": "bool 可选，严格证据模式",
        },
    },
    "run_many": {
        "description": "顺序执行多步，逐步返回结构化结果（遇错继续，不中断整批）",
        "params": {
            "steps": "list[int] 1..100",
            "mode": f"str 可选 {','.join(VALID_MODES)}，默认 real",
        },
    },
    "verify": {
        "description": "单步机器验收（check_step.py 同款硬判定），ok=true 才算完成",
        "params": {"step": "int 1..100"},
    },
    "materialize": {
        "description": "把带锚点的本地文本/JSON 物化成 019 输入契约；引文逐字核验",
        "params": {
            "paths": "list[str] 本地材料文件路径",
            "project_title": "str 可选",
            "synthetic": "bool 可选，合成材料须如实标注",
        },
    },
    "snapshot_gate": {
        "description": "G1 快照门：校验 AI 侧检索命中是否落 raw 快照，无快照拒绝",
        "params": {
            "records": "list[dict] 快照记录",
            "raw_path": "str 可选，raw 快照库路径；不传一律拒绝（默认强制）",
            "require_raw": "bool 可选，默认 true；显式 false 退化为纯内容预检",
        },
    },
    "auto": {
        "description": "自动编排闭环：决策→执行→校验，遇人工闸门/缺输入即停并给出精确原因",
        "params": {
            "goal": f"str 可选，{','.join(VALID_GOALS)}",
            "domain": "str 可选",
            "mode": f"str 可选 {','.join(VALID_MODES)}，默认 selftest",
            "max_steps": "int 可选，最多推进步数，默认 10",
        },
    },
    "ledger_confirm": {
        "description": "人工确认某步完成（仅人工调用；API 不自动替人签名）",
        "params": {"step": "int 1..100", "by": "str 确认人标识（如实记录）"},
    },
}

_HANDLERS: dict[str, Callable[..., Any]] = {}


def envelope(action: str, ok: bool, data: Any = None, error: str = "") -> dict[str, Any]:
    """统一响应信封；保证 JSON 可序列化。"""
    return {
        "api_version": API_VERSION,
        "action": action,
        "ok": bool(ok),
        "error": str(error),
        "data": data if data is not None else {},
    }


def _need_int(params: dict[str, Any], key: str, lo: int, hi: int) -> int:
    if key not in params:
        raise ValueError(f"缺必填参数 {key}")
    value = params[key]
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"参数 {key} 必须是整数，实际 {value!r}") from exc
    if not lo <= num <= hi:
        raise ValueError(f"参数 {key}={num} 越界，应在 {lo}..{hi}")
    return num


def _act_capabilities(params: dict[str, Any]) -> dict[str, Any]:
    return {
        "api_version": API_VERSION,
        "actions": [
            {"name": name, "description": spec["description"], "params": spec["params"]}
            for name, spec in ACTION_SPECS.items()
        ],
        "call_contract": {
            "python": "from research_agent.api import call; call(action, **params)",
            "cli": 'python -m research_agent api <action> \'{"param": value}\'',
            "stdout": "纯 JSON（信封结构），日志走 stderr",
            "exit_code": "0=ok=true；2=ok=false",
        },
        "principles": [
            "检索与判断由 AI 侧完成；本 API 只做确定性执行、校验与记账",
            "不调用模型、不联网、不抽取字段、不替人下科研结论、不代签人工闸门",
            "real 模式缺真实输入一律 blocked，合成产物标 SYNTHETIC 且非科研证据",
        ],
    }


def _load_manifest() -> dict[str, Any]:
    path = ROOT / "MANIFEST.json"
    if not path.is_file():
        raise FileNotFoundError(f"技能清单不存在：{path}")
    return io.read_json(path)


def _act_manifest(params: dict[str, Any]) -> dict[str, Any]:
    return _load_manifest()


def _act_status(params: dict[str, Any]) -> dict[str, Any]:
    from .spec import load_specs
    from .registry import module_path

    specs = load_specs()
    ledger = _get_ledger()
    counts = ledger.summary()
    inconsistencies = ledger.assert_consistent_with_specs()
    implemented = sum(1 for num in specs if module_path(num).is_file())

    decision = _compute_next(goal=None, domain="", from_step=1, no_write=True)
    return {
        "skill": "research-workflow-100",
        "api_version": API_VERSION,
        "implemented_steps": implemented,
        "total_steps": len(specs),
        "ledger_counts": counts,
        "ledger_inconsistencies": inconsistencies,
        "recommended_step": decision.get("recommended_step"),
        "reason_code": decision.get("reason_code"),
        "delivery_contract": decision.get("delivery_contract", {}),
    }


def _get_ledger():
    from .ledger import Ledger
    return Ledger()


def _compute_next(*, goal: str | None, domain: str, from_step: int,
                  no_write: bool) -> dict[str, Any]:
    """调用 scripts/next_step.py 的决策内核（纯读逻辑，零模型）。"""
    import subprocess
    cmd = [sys.executable, str(ROOT / "scripts" / "next_step.py")]
    if goal:
        cmd += ["--goal", goal]
    if domain:
        cmd += ["--domain", domain]
    cmd += ["--from", str(from_step)]
    if no_write:
        cmd += ["--no-write"]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    # next_step.py 把决策 JSON 写入 verification/next_step.json（--no-write 时不写）
    out_path = ROOT / "verification" / "next_step.json"
    if no_write:
        # 只读模式：直接 import 决策内核，避免依赖落盘文件
        sys.path.insert(0, str(ROOT / "scripts"))
        import next_step as ns  # type: ignore
        facts = ns.collect_facts(ROOT, _get_ledger())
        return ns.decide(facts, goal=goal, domain=domain,
                         start_from=from_step, root=ROOT)
    if proc.returncode not in (0,) and not out_path.is_file():
        raise RuntimeError(f"next_step 决策失败：{proc.stderr[:300]}")
    if not out_path.is_file():
        raise RuntimeError("next_step 未产出决策文件")
    return io.read_json(out_path)


def _act_describe(params: dict[str, Any]) -> dict[str, Any]:
    from .spec import spec_of
    from .registry import module_path, import_audit

    num = _need_int(params, "step", 1, 100)
    spec = spec_of(num)
    audit = import_audit()
    # requires_human 元素形如 "001_Step001"（类 __name__），取前 3 位步号比对
    human = [n for n in audit.get("requires_human", [])
             if str(n)[:3].isdigit() and int(str(n)[:3]) == num]
    return {
        "step": spec.number,
        "slug": spec.slug,
        "phase": spec.phase,
        "phase_name": spec.phase_name,
        "duty": spec.duty,
        "inputs": spec.inputs,
        "outputs": spec.outputs,
        "acceptance": spec.acceptance,
        "artifact": spec.artifact,
        "artifact_is_dir": spec.artifact_is_dir,
        "module_file": spec.import_path,
        "implemented": module_path(num).is_file(),
        "requires_human": bool(human),
        "commands": {
            "spec": f"python -m research_agent spec {num}",
            "selftest": f"python -m research_agent run {num} --selftest",
            "real": f"python -m research_agent run {num}",
            "verify": f"python tests/check_step.py {num}",
        },
    }


def _act_next(params: dict[str, Any]) -> dict[str, Any]:
    goal = params.get("goal")
    if goal is not None and goal not in VALID_GOALS:
        raise ValueError(f"未知 goal={goal!r}，可选 {VALID_GOALS}")
    domain = str(params.get("domain") or "")
    from_step = _need_int(params, "from_step", 1, 100) if "from_step" in params else 1
    no_write = bool(params.get("no_write", False))
    return _compute_next(goal=goal, domain=domain, from_step=from_step,
                         no_write=no_write)


def _act_run(params: dict[str, Any]) -> dict[str, Any]:
    from .registry import load_step_class
    from .core import context_for

    num = _need_int(params, "step", 1, 100)
    mode = str(params.get("mode") or "real")
    if mode not in VALID_MODES:
        raise ValueError(f"未知 mode={mode!r}，可选 {VALID_MODES}")
    strict = bool(params.get("strict", False))
    klass = load_step_class(num)
    ctx = context_for(num, mode=mode, strict=strict)
    result = klass(ctx).execute()
    out = result.as_dict()
    out["mode"] = mode
    return out


def _act_run_many(params: dict[str, Any]) -> dict[str, Any]:
    steps = params.get("steps")
    if not isinstance(steps, (list, tuple)) or not steps:
        raise ValueError("steps 必须是非空 list[int]")
    nums = [_need_int({"step": s}, "step", 1, 100) for s in steps]
    mode = str(params.get("mode") or "real")
    if mode not in VALID_MODES:
        raise ValueError(f"未知 mode={mode!r}")
    results = []
    for n in nums:
        try:
            results.append(call("run", step=n, mode=mode)["data"])
        except Exception as exc:  # noqa: BLE001
            results.append({"step": n, "passed": False, "ok": False,
                            "blocked": False, "error": f"{type(exc).__name__}: {exc}"})
    passed = sum(1 for r in results if r.get("passed"))
    return {
        "mode": mode,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }


def _act_verify(params: dict[str, Any]) -> dict[str, Any]:
    num = _need_int(params, "step", 1, 100)
    cmd = [sys.executable, str(ROOT / "tests" / "check_step.py"), str(num)]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    report_path = ROOT / "verification" / f"agent_{num:03d}.json"
    report = io.read_json(report_path) if report_path.is_file() else {}
    return {
        "step": f"{num:03d}",
        "ok": bool(report.get("ok")),
        "returncode": proc.returncode,
        "failed_checks": report.get("failed_checks", []),
        "stdout": proc.stdout.strip()[-800:],
        "stderr": proc.stderr.strip()[-400:],
    }


def _act_materialize(params: dict[str, Any]) -> dict[str, Any]:
    from .materialize import materialize

    paths = params.get("paths")
    if not isinstance(paths, (list, tuple)) or not paths:
        raise ValueError("paths 必须是非空 list[str]")
    resolved = [Path(p) if Path(p).is_absolute() else ROOT / p for p in paths]
    missing = [str(p) for p in resolved if not p.is_file()]
    if missing:
        raise ValueError(f"材料文件不存在：{missing}")
    payload, provenance = materialize(
        list(resolved),
        project_title=str(params.get("project_title") or ""),
        source_label="API",
        synthetic=bool(params.get("synthetic", False)),
    )
    return {"payload": payload, "provenance": provenance}


def _act_snapshot_gate(params: dict[str, Any]) -> dict[str, Any]:
    from .sources.snapshot import gate_snapshots

    records = params.get("records")
    if not isinstance(records, (list, tuple)):
        raise ValueError("records 必须是 list[dict] 快照记录")
    raw_path = params.get("raw_path")
    require_raw = bool(params.get("require_raw", True))
    return gate_snapshots(
        list(records),
        raw_path=(str(raw_path) if raw_path else None),
        require_raw=require_raw,
    )


def _act_auto(params: dict[str, Any]) -> dict[str, Any]:
    from .orchestrator import run_auto

    goal = params.get("goal")
    if goal is not None and goal not in VALID_GOALS:
        raise ValueError(f"未知 goal={goal!r}，可选 {VALID_GOALS}")
    mode = str(params.get("mode") or "selftest")
    if mode not in VALID_MODES:
        raise ValueError(f"未知 mode={mode!r}")
    max_steps = params.get("max_steps", 10)
    try:
        max_steps = int(max_steps)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_steps 必须是整数") from exc
    if not 1 <= max_steps <= 100:
        raise ValueError("max_steps 应在 1..100")
    return run_auto(goal=goal, domain=str(params.get("domain") or ""),
                    mode=mode, max_steps=max_steps)


def _act_ledger_confirm(params: dict[str, Any]) -> dict[str, Any]:
    """人工确认：如实记录 by，程序绝不自动替人签名。"""
    num = _need_int(params, "step", 1, 100)
    by = str(params.get("by") or "").strip()
    if not by:
        raise ValueError("ledger_confirm 必须提供 by（确认人标识），不得匿名代签")
    ledger = _get_ledger()
    row = ledger.set_status(num, "已完成", allow_human_only=True)
    record = {
        "step": f"{num:03d}",
        "by": by,
        "at": io.utc_now_iso(),
        "status": row["status"],
        "note": "人工确认事实由调用方声明；API 仅记录，未核验人工行为本身",
    }
    out = ROOT / "verification" / "human_confirmations.jsonl"
    with out.open("a", encoding="utf-8") as handle:
        handle.write(io.dumps_json(record, pretty=False).rstrip("\n") + "\n")
    return record


def _register_handlers() -> None:
    _HANDLERS.update({
        "capabilities": _act_capabilities,
        "manifest": _act_manifest,
        "status": _act_status,
        "describe": _act_describe,
        "next": _act_next,
        "run": _act_run,
        "run_many": _act_run_many,
        "verify": _act_verify,
        "materialize": _act_materialize,
        "snapshot_gate": _act_snapshot_gate,
        "auto": _act_auto,
        "ledger_confirm": _act_ledger_confirm,
    })


def call(action: str, **params: Any) -> dict[str, Any]:
    """程序化调用入口：任何 action 都返回统一信封，异常不外泄。"""
    if not _HANDLERS:
        _register_handlers()
    if action not in _HANDLERS:
        return envelope(action, False, {},
                        f"未知 action={action!r}；可选 {sorted(_HANDLERS)}")
    try:
        data = _HANDLERS[action](params)
        return envelope(action, True, data, "")
    except Exception as exc:  # noqa: BLE001
        return envelope(action, False, {}, f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------
# 自测
# --------------------------------------------------------------------------
def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    def add(name: str, cond: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(cond), "detail": detail})

    caps = call("capabilities")
    add("capabilities_ok", caps["ok"] and len(caps["data"]["actions"]) >= 10)
    names = {a["name"] for a in caps["data"]["actions"]}
    add("capabilities_match_handlers", names == set(ACTION_SPECS))
    add("envelope_shape", all(k in caps for k in
        ("api_version", "action", "ok", "error", "data")))

    bad = call("no_such_action")
    add("unknown_action_structured", (not bad["ok"]) and "未知 action" in bad["error"])

    bad_step = call("run", step=999)
    add("bad_step_structured", (not bad_step["ok"]) and "越界" in bad_step["error"])

    desc = call("describe", step=19)
    add("describe_ok", desc["ok"] and desc["data"]["step"] == "019"
        and desc["data"]["implemented"])

    status = call("status")
    add("status_ok", status["ok"] and status["data"]["total_steps"] == 100
        and status["data"]["implemented_steps"] == 100)

    nxt = call("next", no_write=True)
    add("next_ok", nxt["ok"] and "recommended_step" in nxt["data"])

    gate = call("snapshot_gate", records=[])
    add("gate_empty_rejects", gate["ok"] and not gate["data"]["ok"])

    confirm = call("ledger_confirm", step=19, by="")
    add("confirm_requires_by", (not confirm["ok"]) and "by" in confirm["error"])

    return cases


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="api")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        cases = self_test()
        bad = [c for c in cases if not c["passed"]]
        print(json.dumps({"total": len(cases), "passed": len(cases) - len(bad),
                          "failed": bad}, ensure_ascii=False, indent=2))
        return 0 if not bad else 2
    print("用法: python -m research_agent.api --self-test；"
          "程序化调用见 research_agent.api.call；CLI 见 research_agent api --help")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
