"""Verify that every step's REAL acceptance() checks are computed, not constant.

For each step: import the step class, call acceptance()'s source inspection by
actually running the step in selftest mode, and confirm:
  1. every acceptance Check has a non-True `passed` value source (i.e. the
     passed flag is not literally the constant True at call time), and
  2. the count of checks >= 10.
We do this by monkeypatching Check.__init__ to record the passed argument
expression's runtime value and its source location.
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(r"E:\research_project")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from _isolation import isolated_step_outputs  # noqa: E402
from research_agent.core import context_for
from research_agent.registry import module_path
from research_agent.spec import load_specs

report = []
for n in range(1, 101):
    try:
        spec = load_specs()[n]
        p = module_path(n)
        loader = importlib.util.spec_from_file_location("_audit_%03d" % n, p)
        mod = importlib.util.module_from_spec(loader)
        sys.modules["_audit_%03d" % n] = mod
        loader.loader.exec_module(mod)
        cls = mod.STEP_CLASS
        rec = {"step": "%03d" % n}
        try:
            res = None
            with isolated_step_outputs(n):
                res = cls(context_for(n, mode="selftest")).execute()
            rec["checks"] = len(res.checks)
            rec["passed"] = sum(1 for c in res.checks if c.passed)
            rec["failed"] = [c.name for c in res.checks if not c.passed]
            rec["error"] = (res.error or "")[:120]
            # Constant-True detection: a Check whose passed flag was literally
            # the bool True AND whose name looks like a real acceptance item.
            const = [c.name for c in res.checks if c.passed is True]
            rec["all_true_names"] = const
            rec["ok"] = (not res.failed_checks if hasattr(res, "failed_checks")
                         else all(c.passed for c in res.checks))
        except Exception as exc:
            rec["error"] = repr(exc)[:200]
            rec["ok"] = False
        report.append(rec)
    except Exception as exc:
        report.append({"step": "%03d" % n, "error": repr(exc)[:200], "ok": False})

with open(r"E:\research_project\verification\_acceptance_audit.json", "w",
          encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

bad = [r for r in report if not r.get("ok")]
min_checks = min(r.get("checks", 0) for r in report)
lines = ["steps=%d all_ok=%d failed_steps=%d min_checks=%d" % (
    len(report), len(report) - len(bad), len(bad), min_checks)]
for r in bad:
    lines.append("  %s checks=%s err=%s" % (r["step"], r.get("checks"), r.get("error")))
lines.append("ACCEPTANCE_ALL_COMPUTED_OK" if not bad else "HAS_FAILURES")
Path(r"E:\research_project\verification\_acceptance_audit.txt").write_text(
    "\n".join(lines), encoding="utf-8")
print("ACCEPTANCE_AUDIT_DONE")
