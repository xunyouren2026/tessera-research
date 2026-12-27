# -*- coding: utf-8 -*-
"""命令行入口。

    python -m research_agent list                    列出 100 步及实现状态
    python -m research_agent spec 070                查看某步真实规格
    python -m research_agent run 070 --selftest      自检模式执行单步
    python -m research_agent run 070                 真实模式执行单步（需 inputs/）
    python -m research_agent run-all --selftest       按 1..100 顺序全链路自检
    python -m research_agent audit                   静态 + 导入审计
    python -m research_agent verify                  全量验收（静态/导入/单测/全链路）
    python -m research_agent ledger                  查看账本状态分布
    python -m research_agent ledger --confirm 070    人工确认某步「已完成」
    python -m research_agent next                     L1 决策：现在该做第几步（纯读/零模型）
    python -m research_agent api capabilities         【任意 AI 入口】纯 JSON 能力清单
    python -m research_agent api <action> '<json>'    纯 JSON 调用（stdout 只有 JSON）

自检模式使用 ``selftest_inputs/`` 中明确标注 SYNTHETIC 的材料，
产物同样落在各步骤 outputs/ 但 _result.json 会记录 mode=selftest，
不会被误当作真实科研结果。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import io
from .core import context_for
from .spec import PROJECT_ROOT, spec_of


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def cmd_list(args) -> int:
    from .registry import module_path
    from .spec import load_specs
    specs = load_specs()
    lo = args.start or 1
    hi = args.end or 100
    rows = []
    for num in range(lo, hi + 1):
        spec = specs[num]
        rows.append({
            "step": spec.number,
            "slug": spec.slug,
            "phase": spec.phase,
            "implemented": module_path(num).is_file(),
            "artifact": spec.artifact,
            "duty": spec.duty,
        })
    if args.json:
        _print(rows)
    else:
        for row in rows:
            flag = "OK " if row["implemented"] else "-- "
            print(f"{flag}{row['step']} {row['slug']:<38} {row['duty'][:42]}")
        print(f"\n共 {len(rows)} 步，已实现 "
              f"{sum(1 for r in rows if r['implemented'])} 步")
    return 0


def cmd_spec(args) -> int:
    spec = spec_of(args.step)
    print(spec.describe())
    print(f"  输入: {spec.inputs}")
    print(f"  输出: {spec.outputs}")
    print(f"  工具: {len(spec.tools)} 条")
    print(f"  模块: {spec.import_path}")
    return 0


def cmd_run(args) -> int:
    from .registry import load_step_class
    num = int(args.step)
    klass = load_step_class(num)
    ctx = context_for(num, mode="selftest" if args.selftest else "real",
                      strict=args.strict)
    result = klass(ctx).execute()
    _print(result.as_dict())
    return 0 if result.passed else 2


def cmd_run_all(args) -> int:
    from .registry import load_step_class
    results = []
    for num in range(1, 101):
        ctx = context_for(num, mode="selftest" if args.selftest else "real")
        try:
            klass = load_step_class(num)
            result = klass(ctx).execute()
        except Exception as exc:  # noqa: BLE001
            results.append({"step": f"{num:03d}", "passed": False,
                            "error": f"{type(exc).__name__}: {exc}"})
            continue
        results.append({
            "step": f"{num:03d}", "slug": result.slug,
            "passed": result.passed, "blocked": result.blocked,
            "error": result.error,
            "checks": len(result.checks),
            "artifacts": len(result.artifacts),
            "note": result.note,
        })
    passed = sum(1 for r in results if r["passed"])
    report = {
        "mode": "selftest" if args.selftest else "real",
        "total": 100, "passed": passed, "failed": 100 - passed,
        "results": results,
        "generated_at": io.utc_now_iso(),
    }
    out_dir = io.ensure_dir(PROJECT_ROOT / "verification")
    out = out_dir / ("run_all_selftest.json" if args.selftest
                     else "run_all_real.json")
    io.write_json(out, report)
    print(f"全链路执行完成：{passed}/100 通过；报告 -> {out}")
    for row in results:
        if not row["passed"]:
            print(f"  FAIL {row['step']} {row.get('slug', '')}: "
                  f"{row.get('error') or row.get('note') or '验收未通过'}")
    return 0 if passed == 100 else 2


def cmd_audit(args) -> int:
    from .registry import import_audit, static_audit
    static = static_audit()
    imports = import_audit()
    report = {"static": static, "imports": imports}
    out = PROJECT_ROOT / "verification" / "audit.json"
    io.ensure_dir(out.parent)
    io.write_json(out, report)
    print(f"静态审计: 模块 {static['modules_found']}/100, "
          f"总行数 {static['total_lines']}, "
          f"违规 {len(static['violations'])}")
    for item in static["violations"][:30]:
        print("  STATIC", item)
    print(f"导入审计: 成功 {imports['imported']}/100, "
          f"错误 {len(imports['errors'])}, "
          f"需人工步骤 {len(imports['requires_human'])}")
    for item in imports["errors"][:30]:
        print("  IMPORT", item)
    print(f"审计报告 -> {out}")
    return 0 if static["ok"] and imports["ok"] else 2


def cmd_verify(args) -> int:
    from .verification import run_full_verification
    report = run_full_verification()
    out = PROJECT_ROOT / "verification" / "verification_report.json"
    io.ensure_dir(out.parent)
    io.write_json(out, report)
    print(f"验收结论: {'全部通过' if report['ok'] else '存在问题'}")
    for section, payload in report["sections"].items():
        status = "PASS" if payload.get("ok") else "FAIL"
        print(f"  [{status}] {section}: {payload.get('summary', '')}")
    print(f"完整报告 -> {out}")
    return 0 if report["ok"] else 2


def cmd_ledger(args) -> int:
    from .ledger import Ledger
    ledger = Ledger()
    if args.confirm:
        row = ledger.set_status(int(args.confirm), "已完成",
                                allow_human_only=True)
        print(f"已人工确认步骤 {args.confirm} 完成：{row}")
        return 0
    _print({"counts": ledger.summary(),
            "consistency_errors": ledger.assert_consistent_with_specs()})
    return 0


def cmd_next(args) -> int:
    """L1 决策智能：读账本/验收/产物事实，输出下一步建议（不调用模型）。"""
    import subprocess
    cmd = [sys.executable, str(PROJECT_ROOT / "scripts" / "next_step.py")]
    if args.goal:
        cmd += ["--goal", args.goal]
    if args.domain:
        cmd += ["--domain", args.domain]
    if args.start_from:
        cmd += ["--from", str(args.start_from)]
    if args.no_write:
        cmd += ["--no-write"]
    return int(subprocess.call(cmd, cwd=str(PROJECT_ROOT)))


def cmd_api(args) -> int:
    """任意 AI 的程序化入口：stdout 只输出统一 JSON 信封，不问人类可读格式。

    python -m research_agent api capabilities
    python -m research_agent api describe '{"step":19}'
    python -m research_agent api run '{"step":19,"mode":"selftest"}'
    python -m research_agent api auto '{"goal":"review","max_steps":5}'
    """
    import json
    from .api import call

    params: dict = {}
    if args.json_args:
        try:
            params = json.loads(args.json_args)
        except json.JSONDecodeError as exc:
            # 解析失败也用统一信封，保持"stdout 永远可 json.loads"的承诺
            _print({"api_version": "1.0.0", "action": args.action, "ok": False,
                    "error": f"JSON 参数解析失败：{exc.msg}", "data": {}})
            return 2
        if not isinstance(params, dict):
            _print({"api_version": "1.0.0", "action": args.action, "ok": False,
                    "error": "JSON 参数必须是对象 {...}", "data": {}})
            return 2
    # --no-write 是 next 的常用开关，作为便利参数注入
    if getattr(args, "no_write", False):
        params["no_write"] = True
    resp = call(args.action, **params)
    _print(resp)
    return 0 if resp["ok"] else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research_agent")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list")
    p.add_argument("--start", type=int)
    p.add_argument("--end", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("spec")
    p.add_argument("step", type=int)
    p.set_defaults(func=cmd_spec)

    p = sub.add_parser("run")
    p.add_argument("step", type=int)
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("run-all")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_run_all)

    p = sub.add_parser("audit")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("verify")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("ledger")
    p.add_argument("--confirm", type=int)
    p.set_defaults(func=cmd_ledger)

    p = sub.add_parser("next")
    p.add_argument("--goal", choices=("topic", "review", "design", "experiment",
                                      "analysis", "paper", "revision", "defense"))
    p.add_argument("--domain", default="")
    p.add_argument("--from", dest="start_from", type=int)
    p.add_argument("--no-write", action="store_true")
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("api", help="任意 AI 调用的纯 JSON 入口")
    p.add_argument("action", help="action 名，先跑 api capabilities 查看全部")
    p.add_argument("json_args", nargs="?", help="JSON 对象参数，如 '{\"step\":19}'")
    p.add_argument("--no-write", action="store_true",
                   help="给 next action 用：只读不落盘")
    p.set_defaults(func=cmd_api)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
