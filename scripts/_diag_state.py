"""Read-only state diagnostic for the 100-step research pipeline.

This script ONLY reads the filesystem and writes a factual snapshot JSON.
It never generates, edits, or deletes any step implementation code.
"""
import os
import re
import glob
import json

b = r"E:\research_project"

dirs = sorted(d for d in os.listdir(b) if re.match(r"^\d{3}_", d))

rows = []
for d in dirs:
    num = d[:3]
    pys = sorted(glob.glob(os.path.join(b, d, "s*.py")))
    lines = 0
    if pys:
        try:
            with open(pys[0], encoding="utf-8") as f:
                lines = sum(1 for _ in f)
        except Exception:
            lines = -1
    vfiles = glob.glob(os.path.join(b, "verification", "*" + num + "*.json"))
    vok = None
    for vf in vfiles:
        try:
            vd = json.load(open(vf, encoding="utf-8"))
            if isinstance(vd, dict) and "ok" in vd:
                vok = vd["ok"]
        except Exception:
            pass
    rows.append({
        "num": num, "dir": d, "lines": lines, "has_py": bool(pys),
        "vok": vok, "vfile_count": len(vfiles),
    })

matrix = {}
for n in range(1, 101):
    num = "%03d" % n
    r = next((x for x in rows if x["num"] == num), None)
    matrix[num] = r

verif_dir = os.path.join(b, "verification")
verif_files = sorted(os.listdir(verif_dir)) if os.path.isdir(verif_dir) else None

scripts_dir = os.path.join(b, "scripts")
key_scripts = {
    name: os.path.exists(os.path.join(scripts_dir, name))
    for name in ["check_step.py", "inventory.py", "AGENT_CONTRACT.md",
                 "BATCH_BRIEF.md", "organize.py"]
}

out = {
    "step_dirs": len(dirs),
    "ge1000": [r["num"] for r in rows if r["lines"] >= 1000],
    "ge1000_count": sum(1 for r in rows if r["lines"] >= 1000),
    "missing_py": [r["num"] for r in rows if not r["has_py"]],
    "short_lt1000": [(r["num"], r["lines"]) for r in rows if 0 < r["lines"] < 1000],
    "vok_true_count": sum(1 for r in rows if r["vok"] is True),
    "vok_false_count": sum(1 for r in rows if r["vok"] is False),
    "vok_none_count": sum(1 for r in rows if r["vok"] is None),
    "matrix": matrix,
    "verification_dir_exists": os.path.isdir(verif_dir),
    "verification_files": verif_files,
    "key_scripts": key_scripts,
}

os.makedirs(os.path.join(b, "verification"), exist_ok=True)
with open(os.path.join(b, "verification", "_diag_state.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

print("WROTE_DIAG_JSON")
