# -*- coding: utf-8 -*-
"""全量盘点 100 步实现状态（只读核验 + 真实执行），结果写 verification/inventory.json。

逐步骤检查：实现文件是否存在、行数、编译、导入、内嵌自测、selftest 整步执行。
不做任何修改，不生成步骤代码。
"""
from __future__ import annotations

import json
import py_compile
import sys
import tempfile
from datetime import datetime
from pathlib import Path

R = Path("E:/research_project")
if str(R) not in sys.path:
    sys.path.insert(0, str(R))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from _isolation import isolated_step_outputs  # noqa: E402
from research_agent.core import context_for  # noqa: E402
from research_agent.registry import load_step_class, module_path  # noqa: E402
from research_agent.spec import load_specs  # noqa: E402

specs = load_specs()
rows: list[dict] = []
for n in range(1, 101):
    s = specs[n]
    p = module_path(n)
    rec: dict = {
        "step": f"{n:03d}", "slug": s.slug, "exists": False,
        "lines": 0, "compile": "", "import": "", "selftest": "",
        "execute": "", "failed_checks": [], "error": "",
    }
    if not p.is_file():
        rows.append(rec)
        continue
    rec["exists"] = True
    try:
        rec["lines"] = len(p.read_text(encoding="utf-8").splitlines())
    except Exception as exc:  # noqa: BLE001
        rec["lines"] = -1
        rec["error"] = f"read: {exc!r}"
    try:
        py_compile.compile(str(p), doraise=True,
                           cfile=str(Path(tempfile.gettempdir()) / ("_rp_inv_%03d.pyc" % n)))
        rec["compile"] = "OK"
    except Exception as exc:  # noqa: BLE001
        rec["compile"] = "FAIL:" + str(exc)[:140]
    try:
        load_step_class(n)
        rec["import"] = "OK"
        mod = sys.modules.get(f"_research_step_{n:03d}")
        if mod is not None and hasattr(mod, "self_test"):
            cases = mod.self_test()
            ok = sum(1 for c in cases if c.get("passed"))
            rec["selftest"] = f"{ok}/{len(cases)}"
            if ok != len(cases):
                rec["error"] = (rec["error"] + " | selftest_fail")[:220]
        else:
            rec["selftest"] = "NO_SELFTEST"
        with isolated_step_outputs(n):
            result = load_step_class(n)(context_for(n, mode="selftest")).execute()
        rec["execute"] = "PASS" if result.passed else "FAIL"
        rec["failed_checks"] = [c.name for c in result.checks
                                if not c.passed][:8]
        if result.error:
            rec["error"] = (rec["error"] + " | " + result.error)[:220]
    except Exception as exc:  # noqa: BLE001
        rec["import"] = rec["import"] or "FAIL"
        rec["error"] = (rec["error"] + " | " + repr(exc))[:300]
    rows.append(rec)

summary = {
    "total": 100,
    "implemented": sum(1 for r in rows if r["exists"]),
    "lines_ge_1000": sum(1 for r in rows if r["exists"]
                         and r["lines"] >= 1000),
    "compile_ok": sum(1 for r in rows if r["compile"] == "OK"),
    "import_ok": sum(1 for r in rows if r["import"] == "OK"),
    "execute_pass": sum(1 for r in rows if r["execute"] == "PASS"),
    "total_lines": sum(r["lines"] for r in rows if r["lines"] > 0),
    "missing": [r["step"] for r in rows if not r["exists"]],
    "under_1000": [r["step"] for r in rows
                   if r["exists"] and r["lines"] < 1000],
    "compile_fail": [r["step"] for r in rows
                     if r["compile"] and r["compile"] != "OK"],
    "import_fail": [r["step"] for r in rows
                    if r["exists"] and r["import"] != "OK"],
    "selftest_fail": [r["step"] for r in rows
                      if r["selftest"] and
                      r["selftest"] != "NO_SELFTEST" and
                      r["selftest"].split("/")[0] != r["selftest"].split("/")[-1]],
    "execute_fail": [r["step"] for r in rows
                     if r["exists"] and r["execute"] != "PASS"],
}
report = {"summary": summary, "rows": rows,
          "generated_at": datetime.now().isoformat(timespec="seconds")}
out = R / "verification" / "inventory.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2,
                          default=str), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
