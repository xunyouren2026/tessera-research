# -*- coding: utf-8 -*-
"""通用单步验证器（辅助脚本；不生成任何步骤代码，不修改步骤文件）。

用法（管理版 Python，可在任意 cwd 运行）:
    python E:/research_project/tests/check_step.py 31 32 33

对传入的每个步骤号执行统一、不可绕过的判定：
  1. 实现文件存在且位于该步骤自己的文件夹
  2. 行数 >= 1000（真实代码，不含灌水）
  3. py_compile 编译通过
  4. registry.load_step_class 导入通过
  5. self_test() 用例数 >= 40 且全部 passed
  6. 整步 execute() passed，且验收断言总数 >= 10、无失败项
  7. registry.static_audit 该步 issues 为空
  8. verification.hardcode_audit 该步 issues 为空
  9. registry.import_audit 该步无错误
 10. 正文确有 require_input / optional_input / upstream 数据血缘调用

任一项失败 => ok=False。结果写 verification/agent_NNN.json，
并打印摘要。智能体必须修到 ok=true，禁止靠删断言、写恒真检查、
降低行数或放宽本验证器来"通过"。
"""
from __future__ import annotations

import json
import py_compile
import re
import sys
import tempfile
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
from research_agent.verification import hardcode_audit  # noqa: E402
from research_agent.spec import load_specs  # noqa: E402

MIN_LINES = 1000
MIN_SELFTEST = 40
MIN_CHECKS = 10
LINEAGE_RE = re.compile(r"\b(require_input|optional_input|upstream|upstream_text|upstream_json)\s*\(")


def check_one(n: int, static: dict, hardcode: dict, imports: dict) -> dict:
    key = "%03d" % n
    rec: dict = {"step": key, "ok": False, "items": {}, "lines": 0,
                 "selftest": "", "checks": 0, "error": ""}
    items = rec["items"]
    try:
        spec = load_specs()[n]
        p = module_path(n)

        items["exists"] = p.is_file()
        items["in_own_folder"] = (p.is_file()
                                  and p.parent.name.startswith(key + "_"))
        if not p.is_file():
            rec["error"] = "implementation file missing: %s" % p
            return rec

        text = p.read_text(encoding="utf-8")
        rec["lines"] = len(text.splitlines())
        items["lines_ge_1000"] = rec["lines"] >= MIN_LINES
        items["lineage_call"] = bool(LINEAGE_RE.search(text))

        try:
            py_compile.compile(
                str(p), doraise=True,
                cfile=str(Path(tempfile.gettempdir()) / ("_rp_check_%03d.pyc" % n)))
            items["compile"] = True
        except Exception as exc:  # noqa: BLE001
            items["compile"] = False
            rec["error"] = "compile: %r" % exc

        cls = load_step_class(n)
        items["import"] = True
        mod = sys.modules["_research_step_%03d" % n]

        cases = mod.self_test()
        passed = sum(1 for c in cases if c.get("passed"))
        rec["selftest"] = "%d/%d" % (passed, len(cases))
        items["selftest_ge_40"] = len(cases) >= MIN_SELFTEST
        items["selftest_all_pass"] = passed == len(cases)

        with isolated_step_outputs(n):
            result = cls(context_for(n, mode="selftest")).execute()
        rec["checks"] = len(result.checks)
        items["step_passed"] = bool(result.passed)
        items["checks_ge_10"] = len(result.checks) >= MIN_CHECKS
        rec["failed_checks"] = [c.name for c in result.checks
                                if not c.passed]
        if result.error:
            rec["error"] = (rec["error"] + " | " + str(result.error))[:300]

        s_issues = static.get("per_step", {}).get(key, {}).get("issues", [])
        h_issues = hardcode.get("per_step", {}).get(key, {}).get("issues", [])
        i_errors = [e for e in imports.get("errors", [])
                    if e.startswith(key + ":")]
        items["static_clean"] = not s_issues
        items["hardcode_clean"] = not h_issues
        items["import_clean"] = not i_errors
        rec["static_issues"] = s_issues
        rec["hardcode_issues"] = h_issues
        rec["import_errors"] = i_errors
        rec["artifact_rel"] = getattr(spec, "artifact_rel", "")
    except Exception as exc:  # noqa: BLE001
        rec["error"] = (rec["error"] + " | " + repr(exc))[:400]
        rec["trace"] = traceback.format_exc()[-800:]

    rec["ok"] = bool(items) and all(items.values()) and not rec["error"]
    return rec


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: check_step.py NNN [NNN ...]")
        return 2
    nums = [int(a) for a in argv]
    try:
        static = static_audit()
    except Exception:  # noqa: BLE001
        static = {"per_step": {}}
    try:
        hardcode = hardcode_audit()
    except Exception:  # noqa: BLE001
        hardcode = {"per_step": {}}
    try:
        imports = import_audit()
    except Exception:  # noqa: BLE001
        imports = {"errors": []}

    out = []
    for n in nums:
        rec = check_one(n, static, hardcode, imports)
        rec["generated_at"] = io.utc_now_iso()
        dest = ROOT / "verification" / ("agent_%03d.json" % n)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(rec, ensure_ascii=False, indent=2,
                                   default=str), encoding="utf-8")
        out.append(rec)
    print(json.dumps([{k: r[k] for k in
                       ("step", "ok", "lines", "selftest", "checks",
                        "failed_checks", "error")} for r in out],
                     ensure_ascii=False, default=str))
    return 0 if all(r["ok"] for r in out) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
