# -*- coding: utf-8 -*-
"""全量验收：编译、静态反硬编码审计、导入契约、内嵌自测、100 步全链路。

反硬编码不是口号，而是可执行的规则：
    * 运行时：每步产物必须带数据血缘（输入文件/上游产物的 SHA-256），
      由 core.RunContext 记录，Step._generic_checks 强制断言；
    * 静态：扫描恒真断言、死代码分支、写死的统计结论数值/结论文字、
      完全不读取任何输入或上游产物的步骤；
    * 全链路：按 1..100 顺序真实执行，统计通过/阻塞/异常。

所有报告如实写出失败项，不做"看起来全绿"的美化。
"""
from __future__ import annotations

import py_compile
import re
import sys
import traceback
from pathlib import Path
from typing import Any

from . import io
from .core import context_for
from .registry import (import_audit, load_step_class, module_path,
                       static_audit)
from .spec import PROJECT_ROOT, load_specs

# 扫描时排除 self_test() 函数体：测试里的期望值/参考值是合法的字面量。
HARDCODE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"Check\(\s*['\"][^'\"]+['\"]\s*,\s*True\s*[,)]"),
     "恒真验收断言（无条件 passed=True）"),
    (re.compile(r"\bif\s+(?:False|0)\s*:|\bwhile\s+False\s*:"),
     "死代码分支"),
    (re.compile(
        r"['\"](?:p_value|pvalue|conclusion|结论|effect_size|效应量|"
        r"sample_size|样本量|accuracy|准确率|kappa|correlation)['\"]\s*:\s*"
        r"(?:[0-9]+\.?[0-9]*|['\"][^'\"]{2,}['\"])"),
     "硬编码统计结论/数值结果"),
    (re.compile(r"显著提升|显著高于|研究表明|实验证明|我们提出|"
                r"结果证明|证实了该假设|明显优于基线"),
     "硬编码结论性文字"),
    (re.compile(r"^\s*(?:RESULTS|SCORES|VALUES|OUTPUT|FAKE_\w+)\s*=\s*\[",
                re.M),
     "硬编码结果数组常量"),
    (re.compile(r"^\s*return\s*\{[^}]*['\"](?:结论|result|conclusion)['\"]\s*:",
                re.M),
     "直接返回写死的结论对象"),
)

INPUT_CALL_RE = re.compile(
    r"\b(?:require_input|optional_input|upstream\w*)\s*\(")


def _strip_self_test(text: str) -> str:
    """去掉 self_test 函数体，避免把测试参考值误判为硬编码结果。"""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.match(r"^def\s+self_test\s*\(", line)), None)
    if start is None:
        return text
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"^(?:def|class)\s+\w|^STEP_CLASS\s*=", lines[j]):
            end = j
            break
    return "\n".join(lines[:start] + lines[end:])


def compile_audit() -> dict[str, Any]:
    report: dict[str, Any] = {"files": 0, "errors": [], "ok": False}
    paths = sorted((PROJECT_ROOT / "research_agent").rglob("*.py"))
    for num in range(1, 101):
        path = module_path(num)
        if path.is_file():
            paths.append(path)
    for path in paths:
        report["files"] += 1
        try:
            py_compile.compile(str(path), doraise=True,
                               cfile=str(path) + ".pyc")
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(
                f"{path.relative_to(PROJECT_ROOT)}: "
                f"{type(exc).__name__}: {exc}")
    report["ok"] = not report["errors"]
    report["summary"] = (f"编译 {report['files']} 个文件，"
                         f"错误 {len(report['errors'])}")
    return report


def hardcode_audit() -> dict[str, Any]:
    report: dict[str, Any] = {
        "checked": 0, "violations": [], "per_step": {}, "ok": False}
    specs = load_specs()
    for num in range(1, 101):
        path = module_path(num)
        if not path.is_file():
            continue
        report["checked"] += 1
        text = path.read_text(encoding="utf-8")
        body = _strip_self_test(text)
        issues: list[str] = []
        for pattern, label in HARDCODE_RULES:
            if pattern.search(body):
                issues.append(label)
        if not INPUT_CALL_RE.search(body):
            issues.append("未读取任何输入/上游产物（结果无法追溯）")
        if "data_origins" not in text and "require_input" not in text \
                and "upstream" not in text:
            issues.append("产物未声明数据血缘")
        report["per_step"][specs[num].number] = {
            "lines": len(text.splitlines()), "issues": issues}
        report["violations"].extend(
            f"{specs[num].number}: {issue}" for issue in issues)
    report["ok"] = report["checked"] > 0 and not report["violations"]
    report["summary"] = (f"检查 {report['checked']} 个步骤文件，"
                         f"反硬编码违规 {len(report['violations'])}")
    return report


def self_test_audit() -> dict[str, Any]:
    report: dict[str, Any] = {
        "modules": 0, "cases": 0, "passed": 0, "errors": [], "ok": False}
    for num in range(1, 101):
        if not module_path(num).is_file():
            continue
        try:
            load_step_class(num)
            module = sys.modules.get(f"_research_step_{num:03d}")
            if module is None:
                raise AttributeError("模块未进入 sys.modules")
            fn = getattr(module, "self_test", None)
            if fn is None:
                report["errors"].append(f"{num:03d}: 缺 self_test()")
                continue
            cases = fn()
            if not isinstance(cases, list) or not cases:
                report["errors"].append(f"{num:03d}: self_test() 未返回用例")
                continue
            report["modules"] += 1
            report["cases"] += len(cases)
            failed = [c for c in cases if not c.get("passed")]
            report["passed"] += len(cases) - len(failed)
            for case in failed[:5]:
                report["errors"].append(
                    f"{num:03d}: self_test 用例失败 {case.get('name')} "
                    f"actual={case.get('actual')!r} "
                    f"expected={case.get('expected')!r}")
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(
                f"{num:03d}: self_test 异常 {type(exc).__name__}: {exc}")
    report["ok"] = not report["errors"]
    report["summary"] = (f"{report['modules']} 个模块内嵌自测，"
                         f"{report['passed']}/{report['cases']} 用例通过，"
                         f"错误 {len(report['errors'])}")
    return report


def run_all_audit() -> dict[str, Any]:
    """按 1..100 顺序在 selftest 模式真实执行，返回逐步结果。"""
    results: list[dict[str, Any]] = []
    for num in range(1, 101):
        try:
            klass = load_step_class(num)
            ctx = context_for(num, mode="selftest")
            result = klass(ctx).execute()
            results.append({
                "step": f"{num:03d}",
                "slug": result.slug,
                "passed": result.passed,
                "blocked": result.blocked,
                "checks": len(result.checks),
                "artifacts": len(result.artifacts),
                "error": result.error,
                "note": result.note,
            })
        except Exception as exc:  # noqa: BLE001
            results.append({
                "step": f"{num:03d}", "passed": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(limit=4),
            })
    passed = sum(1 for r in results if r["passed"])
    return {
        "ok": passed == 100,
        "total": 100,
        "passed": passed,
        "failed": 100 - passed,
        "results": results,
        "summary": f"全链路 {passed}/100 步通过",
    }


def run_full_verification(*, skip_run_all: bool = False) -> dict[str, Any]:
    sections: dict[str, Any] = {}
    sections["compile"] = compile_audit()
    sections["static"] = static_audit()
    sections["hardcode"] = hardcode_audit()
    sections["imports"] = import_audit()
    sections["self_tests"] = self_test_audit()
    if skip_run_all:
        sections["run_all"] = {"ok": True, "skipped": True,
                               "summary": "本次跳过全链路执行"}
    else:
        sections["run_all"] = run_all_audit()
    return {
        "ok": all(section.get("ok") for section in sections.values()),
        "sections": sections,
        "generated_at": io.utc_now_iso(),
        "note": "所有失败项均如实列出；缺实现/未达标行数不会被标记为通过",
    }
