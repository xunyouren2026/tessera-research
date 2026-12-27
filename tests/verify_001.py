# -*- coding: utf-8 -*-
"""001 端到端验证（辅助脚本；不生成任何步骤代码）。

检查：全部 Python 文件编译、001 从自身文件夹加载、内嵌自测、
整步执行、静态审计、反硬编码审计、数据血缘、目录分离。
结果写入 verification/verify_001.json。
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from _isolation import isolated_step_outputs  # noqa: E402
from research_agent import io  # noqa: E402
from research_agent.core import context_for  # noqa: E402
from research_agent.registry import (import_audit, load_step_class,  # noqa: E402
                                    module_path, static_audit)
from research_agent.verification import (compile_audit, hardcode_audit,  # noqa: E402
                                         self_test_audit)

report: dict = {"checks": {}}

try:
    report["checks"]["compile"] = compile_audit()
except Exception:  # noqa: BLE001
    report["checks"]["compile"] = {"ok": False, "error": traceback.format_exc()}

try:
    path = module_path(1)
    report["implementation_file"] = str(path.relative_to(ROOT)).replace("\\", "/")
    report["implementation_lines"] = len(path.read_text(encoding="utf-8").splitlines())
    report["in_own_folder"] = path.parent.name == "001_topic_scoping"
    load_step_class(1)
    module = sys.modules["_research_step_001"]
    cases = module.self_test()
    report["checks"]["self_test"] = {
        "ok": all(c["passed"] for c in cases),
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "failed": [c for c in cases if not c["passed"]],
    }
    with isolated_step_outputs(1):
        result = load_step_class(1)(context_for(1, mode="selftest")).execute()
    report["checks"]["step_execution"] = result.as_dict()
    report["checks"]["step_execution"]["ok"] = result.passed
except Exception:  # noqa: BLE001
    report["checks"]["step_execution"] = {
        "ok": False, "error": traceback.format_exc()}

try:
    static = static_audit()
    report["checks"]["static_for_001"] = static["per_step"].get("001", {})
    report["checks"]["static_for_001"]["ok"] = not static["per_step"].get(
        "001", {}).get("issues")
    report["static_total_lines"] = static["total_lines"]
    report["static_modules_found"] = static["modules_found"]
except Exception:  # noqa: BLE001
    report["checks"]["static_for_001"] = {
        "ok": False, "error": traceback.format_exc()}

try:
    hardcode = hardcode_audit()
    report["checks"]["hardcode_for_001"] = hardcode["per_step"].get("001", {})
    report["checks"]["hardcode_for_001"]["ok"] = not hardcode["per_step"].get(
        "001", {}).get("issues")
except Exception:  # noqa: BLE001
    report["checks"]["hardcode_for_001"] = {
        "ok": False, "error": traceback.format_exc()}

try:
    report["checks"]["selftest_modules"] = self_test_audit()
except Exception:  # noqa: BLE001
    report["checks"]["selftest_modules"] = {
        "ok": False, "error": traceback.format_exc()}

try:
    imports = import_audit()
    report["checks"]["import_for_001"] = {
        "ok": "001" not in " ".join(imports["errors"]),
        "errors_for_001": [e for e in imports["errors"] if e.startswith("001:")],
        "total_imported": imports["imported"],
    }
except Exception:  # noqa: BLE001
    report["checks"]["import_for_001"] = {
        "ok": False, "error": traceback.format_exc()}

report["directory_layout"] = {
    "scripts_folder_exists": (ROOT / "scripts").is_dir(),
    "agent_contract_exists": (ROOT / "scripts" / "AGENT_CONTRACT.md").is_file(),
    "step_code_outside_research_agent": not (
        ROOT / "research_agent" / "steps").exists(),
    "step_document_exists": (ROOT / "001_topic_scoping" / "SKILL.md").is_file(),
    "implementation_doc_exists": (
        ROOT / "001_topic_scoping" / "IMPLEMENTATION.md").is_file(),
    "outputs_exist": (ROOT / "001_topic_scoping" / "outputs").is_dir(),
}

key_checks = ["compile", "self_test", "step_execution", "static_for_001",
              "hardcode_for_001", "import_for_001"]
report["ok"] = all(report["checks"].get(k, {}).get("ok") for k in key_checks)
report["generated_at"] = io.utc_now_iso()
out = ROOT / "verification" / "verify_001.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str),
               encoding="utf-8")
