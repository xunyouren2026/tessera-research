# -*- coding: utf-8 -*-
"""100 个步骤模块的注册表与静态契约审计。

实现文件放在**各自的步骤文件夹**内，例如：

    E:/research_project/001_topic_scoping/s001_topic_scoping.py
    E:/research_project/070_hypothesis_testing/s070_hypothesis_testing.py
    E:/research_project/100_final_defense/s100_final_defense.py

步骤文件夹不是 Python 包，因此注册表按文件路径动态导入。这样每个步骤
文件既是流水线的一个模块，也能用 ``python <步骤文件夹>/<文件> --self-test``
独立运行。缺模块即报错，不做"造一个占位步骤"的兜底。
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Iterator

from .core import Step
from .spec import StepSpec, load_specs, spec_of

FORBIDDEN_PATTERNS = (
    (re.compile(r"^\s*pass\s*$", re.M), "裸 pass 语句"),
    (re.compile(r"\bTODO\b|\bFIXME\b|\bTBD\b", re.I), "TODO/FIXME/TBD 标记"),
    (re.compile(r"NotImplementedError"), "NotImplementedError"),
    (re.compile(r"\bmock\b|\bdummy\b|\bfake[_ ]data\b", re.I),
     "mock/dummy/fake 数据"),
    (re.compile(r"待填|占位符|示例结论"), "中文占位标记"),
    (re.compile(r"return\s+None\s*#\s*stub", re.I), "stub 返回"),
)

# 用户明确要求：每个步骤文件 1000 行以上。审计如实报告未达标的文件。
MIN_MODULE_LINES = 1000


def module_path(num: int) -> Path:
    return spec_of(num).module_file


def load_step_class(num: int) -> type[Step]:
    """按文件路径加载步骤模块并校验类契约。"""
    num = int(num)
    spec = spec_of(num)
    path = module_path(num)
    if not path.is_file():
        raise FileNotFoundError(
            f"步骤 {spec.number} 实现缺失：{path}（应放在该步骤文件夹内）"
        )
    module_name = f"_research_step_{num:03d}"
    module = sys.modules.get(module_name)
    if module is None:
        loader_spec = importlib.util.spec_from_file_location(module_name, path)
        if loader_spec is None or loader_spec.loader is None:
            raise ImportError(f"无法为 {path} 创建导入规格")
        module = importlib.util.module_from_spec(loader_spec)
        sys.modules[module_name] = module
        try:
            loader_spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(module_name, None)
            raise
    klass = getattr(module, "STEP_CLASS", None)
    if klass is None:
        raise AttributeError(f"{path.name} 未导出 STEP_CLASS")
    if not isinstance(klass, type) or not issubclass(klass, Step):
        raise TypeError(f"{path.name}.STEP_CLASS 不是 Step 子类")
    if klass.SPEC_NUM != num:
        raise TypeError(
            f"{path.name}.STEP_CLASS.SPEC_NUM={klass.SPEC_NUM} != {num}"
        )
    return klass


def iter_specs() -> Iterator[StepSpec]:
    specs = load_specs()
    for num in range(1, 101):
        yield specs[num]


def static_audit() -> dict:
    """对 100 个步骤文件做静态检查，返回结构化报告（不修改文件）。"""
    specs = load_specs()
    report: dict = {
        "expected": 100,
        "modules_found": 0,
        "total_lines": 0,
        "under_1000_lines": [],
        "violations": [],
        "per_step": {},
    }
    for num in range(1, 101):
        spec = specs[num]
        path = module_path(num)
        entry: dict = {
            "slug": spec.slug,
            "path": str(path.relative_to(spec.step_dir.parent)).replace("\\", "/"),
            "exists": path.is_file(),
            "lines": 0,
            "issues": [],
        }
        if not path.is_file():
            entry["issues"].append("实现文件缺失")
            report["violations"].append(f"{spec.number}: 实现文件缺失")
            report["per_step"][spec.number] = entry
            continue
        report["modules_found"] += 1
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        entry["lines"] = len(lines)
        report["total_lines"] += len(lines)
        if len(lines) < MIN_MODULE_LINES:
            entry["issues"].append(
                f"仅 {len(lines)} 行，低于要求的 {MIN_MODULE_LINES} 行"
            )
            report["under_1000_lines"].append(
                {"step": spec.number, "lines": len(lines)}
            )
        for pattern, label in FORBIDDEN_PATTERNS:
            if pattern.search(text):
                entry["issues"].append(f"含{label}")
        if "STEP_CLASS" not in text:
            entry["issues"].append("未导出 STEP_CLASS")
        if not re.search(r"def\s+run\s*\(", text):
            entry["issues"].append("未实现 run()")
        if not re.search(r"def\s+acceptance\s*\(", text):
            entry["issues"].append("未实现 acceptance()")
        if not re.search(r"SPEC_NUM\s*=\s*%d\b" % num, text):
            entry["issues"].append(f"SPEC_NUM 未声明为 {num}")
        if not re.search(r"def\s+self_test\s*\(", text):
            entry["issues"].append("未实现 self_test()")
        if entry["issues"]:
            report["violations"].extend(
                f"{spec.number}: {issue}" for issue in entry["issues"]
            )
        report["per_step"][spec.number] = entry
    report["ok"] = (report["modules_found"] == 100
                    and not report["violations"])
    return report


def import_audit() -> dict:
    """动态导入全部 100 个步骤文件并校验类契约。"""
    report: dict = {"imported": 0, "errors": [], "requires_human": [],
                    "module_paths": {}}
    for num in range(1, 101):
        try:
            klass = load_step_class(num)
            report["imported"] += 1
            report["module_paths"][f"{num:03d}"] = str(module_path(num))
            if klass.requires_human:
                report["requires_human"].append(f"{num:03d}_{klass.__name__}")
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(f"{num:03d}: {type(exc).__name__}: {exc}")
    report["ok"] = report["imported"] == 100 and not report["errors"]
    return report
