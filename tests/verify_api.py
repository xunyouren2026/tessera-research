# -*- coding: utf-8 -*-
"""接口层回归：任意 AI 调用的超级 SKILL 接口是否真实、自洽、可解析。

校验：
  1. api/orchestrator 模块存在、可 import、无模型/联网库真实 import（AST）；
  2. 两模块 self_test 全过；
  3. CLI `api` 子命令 stdout 是纯 JSON（真实 subprocess 调 capabilities/describe/bad）；
  4. MANIFEST.json 与 api.ACTION_SPECS 严格同源（防文档代码漂移），且步数/闸门数正确；
  5. AGENT_PROTOCOL.md 含自我发现/工作流/停止码/模式/闸门/禁止/示例；
  6. 端到端 auto 闭环跑通（selftest，多步执行且结构完整）；
  7. 错误 action 返回统一信封 ok=false 且退出码 2。

用法：python tests/verify_api.py
结果：verification/verify_api.json（ok=true 全过）
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BANNED = {"openai", "anthropic", "requests", "urllib", "socket", "httpx", "aiohttp"}
PY = sys.executable
MODULES = {
    "api": ROOT / "research_agent" / "api.py",
    "orchestrator": ROOT / "research_agent" / "orchestrator.py",
}


def _imports_in(path: Path) -> set[str]:
    mods: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


def _check(name: str, ok: bool, detail: str, results: list[dict[str, Any]]) -> None:
    results.append({"check": name, "passed": bool(ok), "detail": detail})


def _run_cli(*args: str) -> tuple[int, str, str]:
    proc = subprocess.run([PY, "-m", "research_agent", "api", *args],
                          cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout, proc.stderr


def main() -> int:
    # 整个 main 都包在隔离里：下面 orchestrator.self_test() 和 auto 闭环都会以 selftest
    # 模式真实执行 001/003/004 并把产物写进它们的 outputs/，不隔离就会覆盖 real 产物。
    from _isolation import protect_real_outputs
    with protect_real_outputs():
        return _main()


def _main() -> int:
    results: list[dict[str, Any]] = []
    report: dict[str, Any] = {"schema": "research-workflow-100/api-verify/v1"}
    loaded: dict[str, Any] = {}

    # 1+2 模块存在/可导入/无禁用 import/self_test
    for name, path in MODULES.items():
        _check(f"module_exists:{name}", path.is_file(), str(path), results)
        if not path.is_file():
            continue
        imps = _imports_in(path)
        _check(f"no_model_import:{name}", not (imps & BANNED),
               f"命中 {sorted(imps & BANNED)}", results)
        try:
            loaded[name] = __import__(f"research_agent.{name}", fromlist=["x"])
            _check(f"import_ok:{name}", True, name, results)
        except Exception as exc:  # noqa: BLE001
            _check(f"import_ok:{name}", False, f"{type(exc).__name__}: {exc}", results)
        mod = loaded.get(name)
        if mod and hasattr(mod, "self_test"):
            try:
                cases = mod.self_test()
                passed = sum(1 for c in cases if c.get("passed"))
                _check(f"selftest:{name}", passed == len(cases) and len(cases) >= 5,
                       f"{passed}/{len(cases)}", results)
                report[f"selftest_{name}"] = f"{passed}/{len(cases)}"
            except Exception as exc:  # noqa: BLE001
                _check(f"selftest:{name}", False, f"{type(exc).__name__}: {exc}", results)

    api = loaded.get("api")
    if api is None:
        print("接口层回归中止：api 模块无法导入")
        return 2

    # 3 CLI api 子命令 stdout 纯 JSON
    for label, args in [
        ("capabilities", ("capabilities",)),
        ("describe", ("describe", '{"step":19}')),
    ]:
        rc, out, err = _run_cli(*args)
        try:
            obj = json.loads(out)
            _check(f"cli_pure_json:{label}", obj.get("ok") is True,
                   f"rc={rc} action={obj.get('action')}", results)
        except json.JSONDecodeError as exc:
            _check(f"cli_pure_json:{label}", False,
                   f"stdout 非纯 JSON: {exc}; head={out[:80]!r}", results)
    rc, out, _ = _run_cli("definitely_not_an_action")
    try:
        obj = json.loads(out)
        _check("cli_error_structured", rc == 2 and obj.get("ok") is False
               and bool(obj.get("error")), f"rc={rc}", results)
    except json.JSONDecodeError as exc:
        _check("cli_error_structured", False, str(exc), results)

    # 4 MANIFEST 与代码同源
    man_path = ROOT / "MANIFEST.json"
    _check("manifest_exists", man_path.is_file(), str(man_path), results)
    if man_path.is_file():
        man = json.loads(man_path.read_text(encoding="utf-8"))
        caps = {c["name"]: c for c in man.get("capabilities", [])}
        _check("manifest_actions_match_code", set(caps) == set(api.ACTION_SPECS),
               f"清单 {len(caps)} / 代码 {len(api.ACTION_SPECS)}", results)
        drift = [n for n, s in api.ACTION_SPECS.items()
                 if n in caps and (caps[n]["description"] != s["description"]
                                   or caps[n]["params"] != s["params"])]
        _check("manifest_schema_no_drift", not drift, f"漂移 {drift[:5]}", results)
        _check("manifest_version_match", man.get("skill", {}).get("version") == api.API_VERSION,
               f"清单 {man.get('skill', {}).get('version')} / 代码 {api.API_VERSION}", results)
        _check("manifest_steps_100", man.get("skill", {}).get("total_steps") == 100,
               str(man.get("skill", {}).get("total_steps")), results)
        _check("manifest_human_gates_46", man.get("skill", {}).get("human_gate_count") == 46,
               str(man.get("skill", {}).get("human_gate_count")), results)
        report["manifest_actions"] = len(caps)

    # 5 协议文档
    proto_path = ROOT / "AGENT_PROTOCOL.md"
    _check("protocol_exists", proto_path.is_file(), str(proto_path), results)
    if proto_path.is_file():
        text = proto_path.read_text(encoding="utf-8")
        required = ["capabilities", "stop_code", "HUMAN_GATE_PENDING", "MISSING_INPUT",
                    "selftest", "real", "人工闸门", "G1", "交付话术", "禁止", "最小可用示例"]
        missing = [t for t in required if t not in text]
        _check("protocol_sections", not missing, f"缺 {missing}", results)

    # 6 端到端 auto 闭环（已在外层 protect_real_outputs 隔离内）
    try:
        orch = loaded.get("orchestrator")
        if orch:
            rr = orch.run_auto(goal="review", domain="接口回归", mode="selftest", max_steps=3)
            _check("auto_e2e_runs", len(rr.get("executed_steps", [])) >= 1,
                   f"执行 {rr.get('executed_steps')} stop={rr.get('stop_code')}", results)
            _check("auto_e2e_structure", rr.get("stop_code") in
                   set(orch.STOP_CODES) and isinstance(rr.get("trace"), list),
                   f"stop={rr.get('stop_code')}", results)
            _check("auto_e2e_no_evidence_claim", "非科研证据" in rr.get("notice", ""),
                   rr.get("notice", ""), results)
            report["auto_executed"] = rr.get("executed_steps")
    except Exception as exc:  # noqa: BLE001
        _check("auto_e2e_runs", False, f"{type(exc).__name__}: {exc}", results)

    # 7 程序化 call 错误结构化
    bad = api.call("nope")
    _check("call_unknown_structured", (not bad["ok"]) and
           all(k in bad for k in ("api_version", "action", "ok", "error", "data")),
           str(bad["error"])[:80], results)

    passed = sum(1 for r in results if r["passed"])
    report["ok"] = passed == len(results)
    report["checks_total"] = len(results)
    report["checks_passed"] = passed
    report["checks_failed"] = [r for r in results if not r["passed"]]
    out = ROOT / "verification" / "verify_api.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
                   encoding="utf-8")
    print(f"接口层回归：{passed}/{len(results)} 通过；ok={report['ok']}")
    for r in report["checks_failed"]:
        print(f"  FAIL {r['check']}: {r['detail']}")
    print(f"报告 -> {out}")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
