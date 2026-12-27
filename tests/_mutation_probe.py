"""Non-triviality probe: mutate step inputs, confirm acceptance actually fails.

For a sample of steps, take the step's selftest input, perturb it in a way
that should break the step's own acceptance criteria, and confirm that
execute() then reports failures. A step whose acceptance never fails under
perturbation is a hollow (恒真) implementation.

Perturbation strategy (generic, per step):
  - mutate numeric values in the selftest input by a large factor
  - remove list entries (drop evidence / drop rows)
  - if the input has no numeric/list content, flip boolean flags
Record how many steps became failing after perturbation.
"""
import copy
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

from research_agent.core import context_for
from research_agent.registry import module_path

INPUT_DIR = ROOT / "selftest_inputs"


def perturb(obj, depth=0):
    """Return a mutated deep copy of obj (deterministic)."""
    if depth > 12:
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = v * 3 + 7 if isinstance(v, int) else v * 2.5 - 1.0
            elif isinstance(v, bool):
                out[k] = not v
            elif isinstance(v, list) and len(v) > 1 and depth < 3:
                out[k] = perturb(v[1:], depth + 1)  # drop first element
            elif isinstance(v, list):
                out[k] = v
            else:
                out[k] = perturb(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [perturb(x, depth + 1) for x in obj]
    return obj


def run(n, patch_input):
    p = module_path(n)
    loader = importlib.util.spec_from_file_location("_probe_%03d" % n, p)
    mod = importlib.util.module_from_spec(loader)
    sys.modules["_probe_%03d" % n] = mod
    loader.loader.exec_module(mod)
    ctx = context_for(n, mode="selftest")
    if patch_input is not None:
        # Patch what require_input will return by monkeypatching the context.
        orig = ctx.require_input

        def patched(name, *a, **kw):
            data = orig(name, *a, **kw)
            if isinstance(data, (dict, list)):
                return perturb(data)
            return data

        ctx.require_input = patched
    res = mod.STEP_CLASS(ctx).execute()
    failed = [c.name for c in res.checks if not c.passed]
    return len(res.checks), failed, (res.error or "")[:150]


probe_steps = [1, 5, 15, 20, 30, 32, 43, 47, 60, 70, 73, 76, 79, 85, 89, 92, 97, 100]
rows = []
for n in probe_steps:
    base_checks, base_failed, base_err = run(n, None)
    p_checks, p_failed, p_err = run(n, True)
    rows.append({
        "step": "%03d" % n,
        "baseline_checks": base_checks,
        "baseline_failed": len(base_failed),
        "baseline_err": base_err,
        "perturbed_checks": p_checks,
        "perturbed_failed": len(p_failed),
        "perturbed_err": p_err,
        # A hollow step would have 0 failures even after perturbation.
        "detects_perturbation": len(p_failed) > 0 or bool(p_err),
    })

with open(r"E:\research_project\verification\_mutation_probe.json", "w",
          encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)

detected = sum(1 for r in rows if r["detects_perturbation"])
lines = ["probed=%d detected_perturbation=%d" % (len(rows), detected)]
for r in rows:
    lines.append("  %s base_failed=%d perturbed_failed=%d err=%s" % (
        r["step"], r["baseline_failed"], r["perturbed_failed"],
        (r["perturbed_err"] or "-")[:60]))
lines.append("ALL_DETECT" if detected == len(rows) else "SOME_BLIND")
Path(r"E:\research_project\verification\_mutation_probe.txt").write_text(
    "\n".join(lines), encoding="utf-8")
print("MUTATION_PROBE_DONE")
