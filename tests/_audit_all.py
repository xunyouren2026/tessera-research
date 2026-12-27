"""Independent whole-project audit (read-only).

Scans all 100 step implementation files directly for contract violations,
WITHOUT relying on research_agent's own audit modules.
"""
import json
import os
import re
from pathlib import Path

ROOT = Path(r"E:\research_project")

BANNED_IMPORTS = [
    "scipy", "statsmodels", "pandas", "sklearn", "pytest",
    "reportlab", "matplotlib", "PIL", "requests", "numpy",
]
PLACEHOLDER_RE = re.compile(
    r"\b(TODO|FIXME|TBD|NotImplementedError)\b"
    r"|\bmock\b|\bdummy\b|\bfake data\b"
    r"|待填|占位符|示例结论",
    re.IGNORECASE,
)
BARE_PASS_RE = re.compile(r"^\s*pass\s*(#.*)?$", re.MULTILINE)
DEAD_CODE_RE = re.compile(r"^\s*if\s+(False|0)\s*:", re.MULTILINE)
CONSTANT_CHECK_RE = re.compile(r'Check\(\s*"[^"]+"\s*,\s*True\s*[,)]')
LINEAGE_RE = re.compile(
    r"\b(require_input|optional_input|upstream|upstream_text|upstream_json)\s*\("
)
HARDCODE_SCI_RE = re.compile(
    r"p_value\s*=\s*0\.\d+|显著优于|明显优于|研究表明|baseline_accuracy\s*=\s*0\.\d+",
    re.IGNORECASE,
)

rows = []
violations = []
for n in range(1, 101):
    num = "%03d" % n
    dirs = sorted(d for d in os.listdir(ROOT) if d.startswith(num + "_"))
    if not dirs:
        violations.append("%s: no step dir" % num)
        continue
    d = dirs[0]
    slug = d.split("_", 1)[1]
    py = ROOT / d / ("s%s_%s.py" % (num, slug))
    if not py.is_file():
        violations.append("%s: missing impl file %s" % (num, py.name))
        continue
    text = py.read_text(encoding="utf-8")
    lines = len(text.splitlines())
    code = [ln for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    finds = []
    for mod in BANNED_IMPORTS:
        if re.search(r"^\s*(import|from)\s+%s\b" % re.escape(mod), text, re.MULTILINE):
            finds.append("banned_import:%s" % mod)
    if PLACEHOLDER_RE.search(text):
        finds.append("placeholder_token")
    if BARE_PASS_RE.search(text):
        finds.append("bare_pass")
    if DEAD_CODE_RE.search(text):
        finds.append("dead_code")
    if CONSTANT_CHECK_RE.search(text):
        finds.append("constant_true_check")
    if HARDCODE_SCI_RE.search(text):
        finds.append("hardcoded_science")
    if not LINEAGE_RE.search(text):
        finds.append("no_lineage")
    if lines < 1000:
        finds.append("lines_lt_1000:%d" % lines)
    if finds:
        violations.append("%s: %s" % (num, ",".join(finds)))
    rows.append({"step": num, "dir": d, "lines": lines,
                 "code_lines": len(code), "finds": finds})

total_lines = sum(r["lines"] for r in rows)
total_code = sum(r["code_lines"] for r in rows)
out = {
    "steps_scanned": len(rows),
    "steps_with_violations": len(violations),
    "violations": violations,
    "total_lines": total_lines,
    "total_code_lines": total_code,
    "min_lines": min(r["lines"] for r in rows),
    "max_lines": max(r["lines"] for r in rows),
    "mean_lines": round(total_lines / max(len(rows), 1), 1),
    "rows": rows,
}
with open(r"E:\research_project\verification\_audit_100.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("AUDIT_DONE")
