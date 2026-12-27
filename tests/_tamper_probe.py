"""Artifact-tampering probe (corrected).

Correct procedure per step:
  1. run the step once (artifacts written)
  2. corrupt the primary artifact CONTENT on disk
  3. call acceptance() on the SAME StepResult WITHOUT re-running run(),
     so the checks see the tampered artifacts
  4. restore the original bytes
A step that still reports all-pass on tampered artifacts has hollow
(恒真) acceptance assertions.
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

import atexit  # noqa: E402

from _isolation import protect_real_outputs  # noqa: E402  (测试隔离：退出时还原 real 产物)
_iso = protect_real_outputs()
_iso.__enter__()
atexit.register(_iso.__exit__, None, None, None)

from research_agent.core import context_for  # noqa: E402
from research_agent.registry import module_path
from research_agent.spec import load_specs

PROBE_STEPS = [1, 5, 20, 30, 43, 60, 70, 73, 76, 85, 89, 97, 100]


def load_step(n):
    p = module_path(n)
    loader = importlib.util.spec_from_file_location("_tamper2_%03d" % n, p)
    mod = importlib.util.module_from_spec(loader)
    sys.modules["_tamper2_%03d" % n] = mod
    loader.loader.exec_module(mod)
    return mod


def corrupt(path: Path) -> str:
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        path.write_bytes(raw + b"\nTAMPERED_MARKER_9f3a\n")
        return "text_append"
    changed = False

    def walk(node):
        nonlocal changed
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, bool):
                    node[k] = not v
                    changed = True
                    return
                if isinstance(v, (int, float)):
                    node[k] = v * 7 + 13 if isinstance(v, int) else v * 3.5 - 2.0
                    changed = True
                    return
                if isinstance(v, list) and v:
                    node[k] = v[1:] if len(v) > 1 else []
                    changed = True
                    return
                if isinstance(v, (dict, list)):
                    walk(v)
                    if changed:
                        return
        elif isinstance(node, list):
            for item in node:
                walk(item)
                if changed:
                    return

    walk(data)
    if not changed:
        path.write_bytes(raw + b"\nTAMPERED_MARKER_9f3a\n")
        return "append_fallback"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return "json_field"


rows = []
for n in PROBE_STEPS:
    spec = load_specs()[n]
    mod = load_step(n)
    ctx = context_for(n, mode="selftest")
    step = mod.STEP_CLASS(ctx)
    try:
        res = step.execute()
    except Exception as exc:
        rows.append({"step": "%03d" % n, "error": repr(exc)[:160],
                     "detected": False})
        continue
    base_checks = len(res.checks)
    base_failed = {c.name for c in res.checks if not c.passed}
    primary = ctx.outputs.resolve(spec.artifact_rel)
    backups = {}
    try:
        if primary.is_file():
            backups[primary] = primary.read_bytes()
            mode = corrupt(primary)
        elif primary.is_dir():
            files = sorted(f for f in primary.rglob("*") if f.is_file())
            mode = "dir"
            for f in files[:1]:
                backups[f] = f.read_bytes()
                mode = corrupt(f)
        else:
            mode = "missing"
    except Exception as exc:
        rows.append({"step": "%03d" % n, "error": "corrupt:%r" % exc,
                     "detected": False})
        continue
    try:
        # Re-evaluate acceptance against the tampered artifacts, without run().
        step2 = mod.STEP_CLASS(context_for(n, mode="selftest"))
        checks = list(step2.acceptance(res))
        tampered_failed = [c.name for c in checks if not c.passed]
        tampered_err = ""
    except Exception as exc:
        tampered_failed = []
        tampered_err = repr(exc)[:160]
    finally:
        for f, data in backups.items():
            try:
                f.write_bytes(data)
            except Exception:
                pass
    new_failures = [x for x in tampered_failed if x not in base_failed]
    detected = bool(new_failures) or bool(tampered_err)
    rows.append({
        "step": "%03d" % n,
        "artifact": primary.name,
        "corrupt_mode": mode,
        "base_checks": base_checks,
        "base_failed": len(base_failed),
        "tampered_checks": len(tampered_failed),
        "new_failures": new_failures[:6],
        "tampered_err": tampered_err,
        "detected": detected,
    })

with open(r"E:\research_project\verification\_tamper_probe.json", "w",
          encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

det = sum(1 for r in rows if r.get("detected"))
lines = ["tamper_probed=%d detected=%d" % (len(rows), det)]
for r in rows:
    lines.append("  %s mode=%-15s base_checks=%d base_failed=%d new_fail=%d err=%s" % (
        r["step"], r.get("corrupt_mode"), r.get("base_checks", -1),
        r.get("base_failed", -1), len(r.get("new_failures", [])),
        (r.get("tampered_err") or "-")[:50]))
lines.append("ALL_DETECT" if det == len(rows) else "PARTIAL")
Path(r"E:\research_project\verification\_tamper_probe.txt").write_text(
    "\n".join(lines), encoding="utf-8")
print("TAMPER_PROBE_DONE")
