# -*- coding: utf-8 -*-
"""步骤 045/100 · core_validator（核心校验器 / 验证模块）。

规格（唯一真实来源是项目根 steps_data.py，本模块不复制一份"看起来一样"的规格）：
    职责  : 实现核心校验器/验证模块
    输入  : 027 指标定义（本实现以 045_input.json 的规则集 + 样本集为主输入，
            并以 027 指标定义为可选上游纳入数据血缘）
    输出  : 验证器代码 + 测试
    产物  : outputs/045_validator/（目录型产物）
    验收  : 验证器独立于生成代码（物理分离）；对错误输入必须报错而非放过

本模块做的是一件真实、有限、可程序化复核的软件工作：把"一套独立于生成代码
的验证规则集 + 一个可一键运行的验证器"落成独立目录 045_validator/，并让
"物理分离""对错误输入必须报错""错误 100% 检出 / 正确 0 误报"三件事都能被
真实复算，而不是靠声明。

真实实现的内容：
    * 验证规则 schema：每条规则含 rule_id / field / constraint / params /
      severity / message 六个字段，约束类型覆盖 required / type / range /
      enum / regex / unique / reference 七类；规则本身要能被独立校验。
    * 一个**独立于生成代码**的验证器：规则集与引擎写在 045_validator/ 独立
      目录内的 validator_cli.py 中，该脚本只依赖 Python 标准库，不 import、
      不复用 044 基线 / 046 改进实现的任何模块；本步骤程序化扫描其模块依赖
      （标准库白名单 + 禁用引用标记）并比较 045 / 044 / 046 三个目录的文件
      SHA-256 集合，用"零交叉"证明物理分离。
    * 对多类错误输入真实抛错：缺字段 / 类型错 / 取值越界 / 枚举非法 / 格式错 /
      重复 ID / 引用悬空，逐类构造反例，`assert_valid()` 遇 error 级违规真实
      抛出 ValidationError（携带逐条命中规则），绝不静默放过。
    * 正确输入必须通过：已知正确样本集逐条断言通过，防止"一律报错"的假验证器。
    * 验证结果逐条记录：每条 case 记录 ID / 通过或失败 / 命中规则 / 详情 /
      违规明细，落盘为 JSON / CSV / JSONL / Markdown 多格式。
    * 错误检出率与漏检：对预置已知错误集必须 100% 检出，漏检即不合格。
    * 误报检测：对已知正确集误报必须为 0。
    * 规则版本与内容指纹：ruleset_version + SHA-256 内容指纹，登记规则、脚本、
      样本、结果四类字节哈希，可复算。
    * 验证器 CLI 可一键运行：`python validator_cli.py` 读目录内 rules.json /
      cases.json，真实执行校验并产出全部结果文件；另有 `--raise-on-error`
      模式对每条错误样本真实抛错，`--self-check` 模式核对检出率与误报。

它明确不做、也绝不伪装做的事：
    * 不代写科研结论，不对任何实现方法的相对优劣下判断；本模块只实现、
      登记、复算、渲染，验证表现由真实计算得出后照实写入产物。
    * 不把"声明独立"当作"证明独立"：物理分离结论必须来自文件哈希集合比较
      与模块依赖扫描，并且 044 / 046 缺失时如实记录"未检出"而非伪造。
    * 不放过错误输入：error 级违规必须抛错或判失败；warning 级违规单独登记
      但不构成判失败，验证器区分二者而非"一律报错"。
    * 不把代码文本写进目录冒充程序真的运行过：本步骤通过 subprocess 真实
      执行目录内的独立验证器脚本，再对产物做字节级与哈希级复核。
    * 缺输入即阻塞：真实模式输入来自 inputs/，自检模式来自 selftest_inputs/，
      缺文件由框架抛 EvidenceError，绝不兜底造假数据。
    * 自检合成材料只放 selftest_inputs/045_input.json，且带 synthetic 标记；
      不把合成数据写进代码分支当结果。

模块自包含：除执行框架 research_agent.core / io / spec 外只用标准库；
所有规范化、数值内核、哈希、规则引擎、渲染、自测均在本文件内真实实现。
独立目录 045_validator/ 内的 validator_cli.py 是一份独立、标准库、可单命令
重跑的业务产物（验证器本身），不是批量生成步骤代码的脚本。

复现命令：
    python 045_core_validator/s045_core_validator.py --self-test
    python 045_core_validator/s045_core_validator.py --selftest
    python 045_core_validator/outputs/045_validator/validator_cli.py
    python 045_core_validator/outputs/045_validator/validator_cli.py --self-check
    python 045_core_validator/outputs/045_validator/validator_cli.py --raise-on-error
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（045_core_validator/），不是 Python 包。
# 加入项目根，使 `python 045_core_validator/s045_*.py --self-test` 独立运行时
# 仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则、方法学默认参数
#    方法学参数可被 ctx.config_value("validator_<key>", default) 覆盖。
# ---------------------------------------------------------------------------

STEP_NUM = 45
SLUG = "core_validator"

# 主产物（目录型）：写到 self.store 内的 045_validator/ 子目录。
ARTIFACT_DIR = "045_validator"
CLI_NAME = "validator_cli.py"
RULES_NAME = "rules.json"
CASES_NAME = "cases.json"
RESULTS_JSON = "validation_results.json"
RESULTS_CSV = "validation_results.csv"
RESULTS_JSONL = "validation_results.jsonl"
RESULTS_MD = "validation_results.md"
SUMMARY_NAME = "run_summary.json"
FINGERPRINT_NAME = "version_fingerprint.json"
STRICT_NAME = "strict_report.json"
INDEX_NAME = "_index.json"
README_NAME = "README.md"

# 步骤级辅助产物（写在 outputs/ 顶层，不在目录型主产物内）。
ARTIFACT_REPORT = "045_report.md"
ARTIFACT_SELFTEST = "045_self_test.json"
ARTIFACT_VERIFICATION = "045_verification.json"
ARTIFACT_SEPARATION = "045_separation.json"
ARTIFACT_DETECTION = "045_detection.json"

INPUT_NAME = "045_input"
UPSTREAM_METRIC_DEF_NUM = 27
BASELINE_STEP_NUM = 44
IMPROVED_STEP_NUM = 46

ENGINE_VERSION = "validator-engine/1.0"
DEFAULT_RULESET_VERSION = "1.0.0"
DEFAULT_CLI_TIMEOUT = 180

# 七类约束，逐类对应一类必须被真实检出的错误输入。
ALLOWED_CONSTRAINTS = frozenset({
    "required", "type", "range", "enum", "regex", "unique", "reference",
})
CONSTRAINT_ORDER = (
    "required", "type", "range", "enum", "regex", "unique", "reference",
)
ALLOWED_TYPES = frozenset({
    "str", "int", "float", "number", "bool", "list", "dict", "none",
})
ALLOWED_SEVERITIES = frozenset({"error", "warning"})
ALLOWED_EXPECTED = frozenset({"error", "pass"})
REQUIRED_RULE_KEYS = (
    "rule_id", "field", "constraint", "params", "severity", "message",
)

# 验证器脚本允许依赖的顶层模块白名单（纯标准库）。
STDLIB_MODULES = frozenset({
    "argparse", "csv", "hashlib", "io", "json", "math", "os", "random",
    "re", "sys", "unicodedata", "pathlib", "collections", "typing",
    "dataclasses", "subprocess", "tempfile", "shutil", "functools",
    "itertools", "statistics", "textwrap", "__future__", "string",
})

# 物理分离的静态判定：验证器脚本正文不得引用这些"生成侧"标记。
FORBIDDEN_MODULE_MARKERS = (
    "import s044", "import s046", "from s044", "from s046",
    "s044_", "s046_", "baseline_cli", "improved_program",
    "baseline_implementation", "improved_implementation",
    "research_agent", "core_validator", "044_baseline", "046_improved",
    "outputs/044", "outputs/046",
)

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
IMPORT_RE = re.compile(
    r"^\s*(?:from\s+([A-Za-z_][A-Za-z0-9_]*)|"
    r"import\s+([A-Za-z_][A-Za-z0-9_]*))", re.M)
RULE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

DEFAULT_CONFIG: dict[str, Any] = {
    "validator_ruleset_version": DEFAULT_RULESET_VERSION,
    "validator_cli_timeout": DEFAULT_CLI_TIMEOUT,
    "validator_require_strict": True,
}


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序/校验错误"
# ---------------------------------------------------------------------------


class ValidatorInputError(ValueError):
    """输入材料缺失或结构不合规（研究侧尚未提供合格材料）。"""


class RuleSchemaError(ValueError):
    """验证规则 schema 非法：字段 / 约束类型 / 参数 / 严重度 / 信息不合规。"""


class ValidationError(ValueError):
    """对错误输入抛出的核心异常：携带全部 error 级违规明细而非静默放过。"""

    def __init__(self, violations: Sequence[Any]) -> None:
        self.violations = list(violations)
        pieces = []
        for item in self.violations:
            rule_id = getattr(item, "rule_id", "?")
            message = getattr(item, "message", "")
            pieces.append(f"{rule_id}:{message}")
        detail = " | ".join(pieces) if pieces else "未登记的校验违规"
        super().__init__(f"验证未通过，共 {len(self.violations)} 条 error 级违规：{detail}")


class DetectionError(RuntimeError):
    """已知错误集未被 100% 检出，或已知正确集出现误报时抛出。"""


class SeparationError(RuntimeError):
    """验证器与生成代码的物理分离校验失败时抛出。"""


class ValidatorRunError(RuntimeError):
    """独立验证器 CLI 运行失败、返回码非零或输出不合规时抛出。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都有 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Rule:
    """一条验证规则：ID / 目标字段 / 约束类型 / 参数 / 严重度 / 错误信息。"""

    rule_id: str
    field: str
    constraint: str
    params: dict
    severity: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "field": self.field,
            "constraint": self.constraint,
            "params": dict(self.params),
            "severity": self.severity,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Rule":
        raw_params = payload.get("params", {})
        params = dict(raw_params) if isinstance(raw_params, Mapping) else {}
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            field=str(payload.get("field", "")),
            constraint=str(payload.get("constraint", "")),
            params=params,
            severity=str(payload.get("severity", "error")),
            message=str(payload.get("message", "")),
        )

    @property
    def is_error(self) -> bool:
        return self.severity == "error"

    def validate_schema(self) -> list[str]:
        """返回该规则的 schema 问题列表；空列表表示合法。"""
        problems: list[str] = []
        if not str(self.rule_id).strip():
            problems.append("rule_id 为空")
        elif not RULE_ID_RE.match(str(self.rule_id)):
            problems.append(f"rule_id 格式不合规：{self.rule_id!r}")
        if not str(self.field).strip():
            problems.append(f"{self.rule_id}: field 为空")
        if self.constraint not in ALLOWED_CONSTRAINTS:
            problems.append(f"{self.rule_id}: 未知约束类型 {self.constraint!r}")
        if self.severity not in ALLOWED_SEVERITIES:
            problems.append(f"{self.rule_id}: 未知严重度 {self.severity!r}")
        if not str(self.message).strip():
            problems.append(f"{self.rule_id}: message 为空")
        if not isinstance(self.params, dict):
            problems.append(f"{self.rule_id}: params 必须是对象")
            return problems
        if self.constraint == "type":
            type_name = str(self.params.get("type", ""))
            if type_name not in ALLOWED_TYPES:
                problems.append(f"{self.rule_id}: type 参数非法 {type_name!r}")
        elif self.constraint == "range":
            try:
                low = float(self.params["min"])
                high = float(self.params["max"])
            except (KeyError, TypeError, ValueError):
                problems.append(f"{self.rule_id}: range 需可数值化的 min/max")
            else:
                if low > high:
                    problems.append(f"{self.rule_id}: range 下界大于上界")
        elif self.constraint == "enum":
            allowed = self.params.get("allowed")
            if not isinstance(allowed, list) or not allowed:
                problems.append(f"{self.rule_id}: enum 需非空 allowed 列表")
        elif self.constraint == "regex":
            pattern = str(self.params.get("pattern", ""))
            if not pattern:
                problems.append(f"{self.rule_id}: regex 需非空 pattern")
            else:
                try:
                    re.compile(pattern)
                except re.error:
                    problems.append(f"{self.rule_id}: regex 无法编译")
        elif self.constraint == "reference":
            pool = str(self.params.get("ref_pool", ""))
            if not pool:
                problems.append(f"{self.rule_id}: reference 需非空 ref_pool")
        return problems


@dataclass
class RuleSet:
    """规则集：版本 + 规则列表 + 合法引用池 + 引擎标识 + 内容指纹。"""

    version: str
    rules: list
    valid_source_ids: list
    engine: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "rules": [r.to_dict() for r in self.rules],
            "valid_source_ids": list(self.valid_source_ids),
            "engine": self.engine,
            "content_fingerprint": self.content_fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleSet":
        raw_rules = payload.get("rules", [])
        rules = [Rule.from_dict(r) if isinstance(r, Mapping) else r
                 for r in raw_rules]
        raw_ids = payload.get("valid_source_ids", [])
        ids = [str(x) for x in raw_ids] if isinstance(raw_ids, (list, tuple)) else []
        return cls(
            version=str(payload.get("version", DEFAULT_RULESET_VERSION)),
            rules=rules,
            valid_source_ids=ids,
            engine=str(payload.get("engine", ENGINE_VERSION)),
        )

    @property
    def content_fingerprint(self) -> str:
        """由规则列表的规范化 JSON 计算 SHA-256；规则一变指纹即变。"""
        body = [r.to_dict() for r in self.rules]
        return sha256_hex(canonical_json_bytes(body).decode("utf-8"))

    @property
    def rule_ids(self) -> list[str]:
        return [r.rule_id for r in self.rules]

    @property
    def error_rules(self) -> list:
        return [r for r in self.rules if r.is_error]

    def validate(self) -> list[str]:
        problems: list[str] = []
        seen: set[str] = set()
        if not str(self.version).strip():
            problems.append("ruleset version 为空")
        if not self.rules:
            problems.append("规则集为空")
        for rule in self.rules:
            problems.extend(rule.validate_schema())
            if rule.rule_id in seen:
                problems.append(f"规则 ID 重复：{rule.rule_id}")
            seen.add(rule.rule_id)
        return problems


@dataclass
class Violation:
    """一条命中规则的违规明细：规则 / 字段 / 约束 / 严重度 / 信息 / 实际值。"""

    rule_id: str
    field: str
    constraint: str
    severity: str
    message: str
    actual: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "field": self.field,
            "constraint": self.constraint,
            "severity": self.severity,
            "message": self.message,
            "actual": self.actual,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Violation":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            field=str(payload.get("field", "")),
            constraint=str(payload.get("constraint", "")),
            severity=str(payload.get("severity", "error")),
            message=str(payload.get("message", "")),
            actual=str(payload.get("actual", "")),
        )

    @property
    def is_error(self) -> bool:
        return self.severity == "error"


@dataclass
class Case:
    """一条待验证输入：case_id / 类别 / 期望 / 记录 / 上下文（已知 ID、引用池）。"""

    case_id: str
    category: str
    expected: str
    record: dict
    context: dict

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "expected": self.expected,
            "record": dict(self.record),
            "context": dict(self.context),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Case":
        raw_record = payload.get("record", {})
        record = dict(raw_record) if isinstance(raw_record, Mapping) else {}
        raw_context = payload.get("context", {})
        context = dict(raw_context) if isinstance(raw_context, Mapping) else {}
        return cls(
            case_id=str(payload.get("case_id", "")),
            category=str(payload.get("category", "")),
            expected=str(payload.get("expected", "")),
            record=record,
            context=context,
        )

    @property
    def known_ids(self) -> list[str]:
        raw = self.context.get("known_ids", [])
        return [str(x) for x in raw] if isinstance(raw, (list, tuple)) else []

    @property
    def valid_refs(self) -> list[str]:
        raw = self.context.get("valid_refs", [])
        return [str(x) for x in raw] if isinstance(raw, (list, tuple)) else []


@dataclass
class ValidationRecord:
    """逐条验证结果：记录 ID / 通过或失败 / 命中规则 / 详情 / 违规明细。"""

    case_id: str
    category: str
    expected: str
    passed: bool
    hit_rules: list
    violations: list
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "expected": self.expected,
            "passed": bool(self.passed),
            "hit_rules": list(self.hit_rules),
            "violations": [v.to_dict() for v in self.violations],
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ValidationRecord":
        raw_violations = payload.get("violations", [])
        violations = [Violation.from_dict(v) if isinstance(v, Mapping) else v
                      for v in raw_violations]
        raw_hits = payload.get("hit_rules", [])
        hits = [str(x) for x in raw_hits] if isinstance(raw_hits, (list, tuple)) else []
        return cls(
            case_id=str(payload.get("case_id", "")),
            category=str(payload.get("category", "")),
            expected=str(payload.get("expected", "")),
            passed=bool(payload.get("passed", False)),
            hit_rules=hits,
            violations=violations,
            detail=str(payload.get("detail", "")),
        )

    @property
    def is_correct(self) -> bool:
        """验证判定与输入期望一致：错误样本被判失败、正确样本被判通过。"""
        return self.passed == (self.expected == "pass")

    @property
    def error_violations(self) -> list:
        return [v for v in self.violations if v.is_error]


@dataclass
class DetectionMetrics:
    """错误检出率 / 漏检 / 误报的汇总；漏检或误报即判不合格。"""

    n_total: int
    n_errors_expected: int
    n_correct_expected: int
    n_detected: int
    n_missed: int
    n_false_positive: int
    detection_rate: float
    false_positive_rate: float
    missed_ids: list
    false_positive_ids: list

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_total": self.n_total,
            "n_errors_expected": self.n_errors_expected,
            "n_correct_expected": self.n_correct_expected,
            "n_detected": self.n_detected,
            "n_missed": self.n_missed,
            "n_false_positive": self.n_false_positive,
            "detection_rate": self.detection_rate,
            "false_positive_rate": self.false_positive_rate,
            "missed_ids": list(self.missed_ids),
            "false_positive_ids": list(self.false_positive_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DetectionMetrics":
        missed = payload.get("missed_ids", [])
        false_pos = payload.get("false_positive_ids", [])
        return cls(
            n_total=int(payload.get("n_total", 0)),
            n_errors_expected=int(payload.get("n_errors_expected", 0)),
            n_correct_expected=int(payload.get("n_correct_expected", 0)),
            n_detected=int(payload.get("n_detected", 0)),
            n_missed=int(payload.get("n_missed", 0)),
            n_false_positive=int(payload.get("n_false_positive", 0)),
            detection_rate=float(payload.get("detection_rate", 0.0)),
            false_positive_rate=float(payload.get("false_positive_rate", 0.0)),
            missed_ids=[str(x) for x in missed]
            if isinstance(missed, (list, tuple)) else [],
            false_positive_ids=[str(x) for x in false_pos]
            if isinstance(false_pos, (list, tuple)) else [],
        )

    @property
    def passed(self) -> bool:
        return (self.n_errors_expected > 0
                and self.n_correct_expected > 0
                and self.n_missed == 0
                and self.n_false_positive == 0
                and abs(self.detection_rate - 1.0) <= 1e-12
                and abs(self.false_positive_rate) <= 1e-12)


@dataclass
class SeparationReport:
    """物理分离证据：三目录文件哈希集合、共享哈希、模块依赖、禁用引用。"""

    validator_dir: str
    baseline_dir: str
    improved_dir: str
    baseline_exists: bool
    improved_exists: bool
    validator_file_count: int
    baseline_file_count: int
    improved_file_count: int
    validator_hashes: list
    baseline_hashes: list
    improved_hashes: list
    shared_with_baseline: list
    shared_with_improved: list
    module_imports: list
    non_stdlib_imports: list
    forbidden_references: list
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "validator_dir": self.validator_dir,
            "baseline_dir": self.baseline_dir,
            "improved_dir": self.improved_dir,
            "baseline_exists": bool(self.baseline_exists),
            "improved_exists": bool(self.improved_exists),
            "validator_file_count": self.validator_file_count,
            "baseline_file_count": self.baseline_file_count,
            "improved_file_count": self.improved_file_count,
            "validator_hashes": list(self.validator_hashes),
            "baseline_hashes": list(self.baseline_hashes),
            "improved_hashes": list(self.improved_hashes),
            "shared_with_baseline": list(self.shared_with_baseline),
            "shared_with_improved": list(self.shared_with_improved),
            "module_imports": list(self.module_imports),
            "non_stdlib_imports": list(self.non_stdlib_imports),
            "forbidden_references": list(self.forbidden_references),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SeparationReport":
        def str_list(key: str) -> list[str]:
            raw = payload.get(key, [])
            return [str(x) for x in raw] if isinstance(raw, (list, tuple)) else []
        return cls(
            validator_dir=str(payload.get("validator_dir", "")),
            baseline_dir=str(payload.get("baseline_dir", "")),
            improved_dir=str(payload.get("improved_dir", "")),
            baseline_exists=bool(payload.get("baseline_exists", False)),
            improved_exists=bool(payload.get("improved_exists", False)),
            validator_file_count=int(payload.get("validator_file_count", 0)),
            baseline_file_count=int(payload.get("baseline_file_count", 0)),
            improved_file_count=int(payload.get("improved_file_count", 0)),
            validator_hashes=str_list("validator_hashes"),
            baseline_hashes=str_list("baseline_hashes"),
            improved_hashes=str_list("improved_hashes"),
            shared_with_baseline=str_list("shared_with_baseline"),
            shared_with_improved=str_list("shared_with_improved"),
            module_imports=str_list("module_imports"),
            non_stdlib_imports=str_list("non_stdlib_imports"),
            forbidden_references=str_list("forbidden_references"),
            status=str(payload.get("status", "")),
        )

    @property
    def independent(self) -> bool:
        return (not self.shared_with_baseline
                and not self.shared_with_improved
                and not self.non_stdlib_imports
                and not self.forbidden_references)


@dataclass
class ValidatorInput:
    """本步骤装载后的输入：规则集 + 已知错误集 + 已知正确集 + 血缘信息。"""

    ruleset: RuleSet
    error_cases: list
    correct_cases: list
    notice: str
    metric_note: str
    data_origin: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ruleset": self.ruleset.to_dict(),
            "error_cases": [c.to_dict() for c in self.error_cases],
            "correct_cases": [c.to_dict() for c in self.correct_cases],
            "notice": self.notice,
            "metric_note": self.metric_note,
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ValidatorInput":
        raw_ruleset = payload.get("ruleset", {})
        ruleset = (RuleSet.from_dict(raw_ruleset)
                   if isinstance(raw_ruleset, Mapping)
                   else RuleSet.from_dict({}))
        def case_list(key: str) -> list:
            raw = payload.get(key, [])
            return [Case.from_dict(c) if isinstance(c, Mapping) else c
                    for c in raw] if isinstance(raw, (list, tuple)) else []
        return cls(
            ruleset=ruleset,
            error_cases=case_list("error_cases"),
            correct_cases=case_list("correct_cases"),
            notice=str(payload.get("notice", "")),
            metric_note=str(payload.get("metric_note", "")),
            data_origin=str(payload.get("data_origin", "")),
        )


@dataclass
class VersionFingerprint:
    """规则版本与内容指纹：规则 / 脚本 / 样本 / 结果四类 SHA-256。"""

    ruleset_version: str
    ruleset_sha256: str
    cli_code_sha256: str
    cases_sha256: str
    results_sha256: str
    engine_version: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ruleset_version": self.ruleset_version,
            "ruleset_sha256": self.ruleset_sha256,
            "cli_code_sha256": self.cli_code_sha256,
            "cases_sha256": self.cases_sha256,
            "results_sha256": self.results_sha256,
            "engine_version": self.engine_version,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VersionFingerprint":
        return cls(
            ruleset_version=str(payload.get("ruleset_version", "")),
            ruleset_sha256=str(payload.get("ruleset_sha256", "")),
            cli_code_sha256=str(payload.get("cli_code_sha256", "")),
            cases_sha256=str(payload.get("cases_sha256", "")),
            results_sha256=str(payload.get("results_sha256", "")),
            engine_version=str(payload.get("engine_version", "")),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实工具函数：文本规范化、数值内核、哈希、静态扫描
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠连续空白并去掉首尾空白（不改变大小写）。"""
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合记号，得到可用于比对的折叠文本。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed
                   if not unicodedata.combining(ch))


def canonical_text(text: str) -> str:
    """规范化 + Unicode 折叠 + 大小写折叠，作稳定比对键。"""
    return fold_unicode(normalize_whitespace(text)).casefold()


def levenshtein(left: str, right: str) -> int:
    """经典动态规划编辑距离；self_test 用已知参考值验证。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            substitute_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, substitute_cost))
        previous = current
    return previous[-1]


def erf(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 近似，绝对误差约 1.5e-7。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t)
              + 1.421413741) * t - 0.284496736) * t
            + 0.254829592) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态 CDF；normal_cdf(1.96) 的已知参考值用于自测。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def chi2_sf_1df(x: float) -> float:
    """卡方(1 自由度)生存函数：1 - erf(sqrt(x/2))。"""
    if x <= 0:
        return 1.0
    return 1.0 - erf(math.sqrt(float(x) / 2.0))


def sha256_hex(text: str) -> str:
    """对 UTF-8 文本求 SHA-256 十六进制串。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sha256_bytes(payload: bytes) -> str:
    """对字节求 SHA-256 十六进制串。"""
    return hashlib.sha256(payload).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    """规范化 JSON 字节：固定键序、紧凑分隔符、保留 UTF-8 文本。"""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    return text.encode("utf-8")


def stringify(value: Any) -> str:
    """把任意实际值转成稳定的、可写入结果的字符串。"""
    if value is None:
        return "<none>"
    if isinstance(value, (dict, list, tuple)):
        return canonical_json_bytes(list(value) if isinstance(value, tuple)
                                    else value).decode("utf-8")
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def scan_module_imports(py_text: str) -> list[str]:
    """提取 Python 源码中被 import 的顶层模块名（去重、排序）。"""
    found: list[str] = []
    for match in IMPORT_RE.finditer(py_text):
        name = match.group(1) or match.group(2)
        if name and name not in found:
            found.append(name)
    return sorted(found)


def scan_forbidden_references(py_text: str) -> list[str]:
    """检测源码是否引用了"生成侧"标记（应为空才证明物理分离）。"""
    hits: list[str] = []
    for marker in FORBIDDEN_MODULE_MARKERS:
        if marker in py_text:
            hits.append(marker)
    return sorted(set(hits))


def collect_file_hashes(dir_path: Path) -> dict[str, str]:
    """递归收集目录内所有文件的 {相对路径: SHA-256}；目录不存在返回空字典。"""
    out: dict[str, str] = {}
    if not dir_path.is_dir():
        return out
    for path in sorted(dir_path.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(dir_path)).replace("\\", "/")
            out[rel] = io.sha256_file(path)
    return out


def index_records_from(payloads: Mapping[str, bytes]) -> list[dict[str, Any]]:
    """纯函数：由 {文件名: 字节} 生成 _index.json 的文件记录（含 SHA-256）。"""
    records: list[dict[str, Any]] = []
    for name in sorted(payloads):
        body = payloads[name]
        records.append({
            "file": name,
            "sha256": sha256_bytes(body),
            "size_bytes": len(body),
        })
    return records


def baseline_artifact_dir() -> Path:
    """由 spec 精确推导步骤 044 基线产物目录（不硬编码路径）。"""
    spec = spec_of(BASELINE_STEP_NUM)
    return spec.outputs_dir / spec.artifact_rel


def improved_artifact_dir() -> Path:
    """由 spec 精确推导步骤 046 改进实现产物目录（不硬编码路径）。"""
    spec = spec_of(IMPROVED_STEP_NUM)
    return spec.outputs_dir / spec.artifact_rel


def validator_artifact_dir() -> Path:
    """由 spec 精确推导本步骤目录型主产物路径（不硬编码路径）。"""
    spec = spec_of(STEP_NUM)
    return spec.outputs_dir / spec.artifact_rel


# ---------------------------------------------------------------------------
# 4. 验证规则引擎（本文件内实现；目录内 CLI 另有一份独立实现，互不 import）
# ---------------------------------------------------------------------------


def coerce_number(value: Any) -> float:
    """把 int/float 转成 float；bool 与字符串一律拒绝，交给 type 规则处理。"""
    if isinstance(value, bool):
        raise ValueError("布尔值不作为数值")
    if isinstance(value, (int, float)):
        return float(value)
    raise ValueError("非数值类型")


def type_matches(value: Any, type_name: str) -> bool:
    """判断值是否满足 type 约束声明的类型名。"""
    if type_name == "none":
        return value is None
    if type_name == "str":
        return isinstance(value, str)
    if type_name == "bool":
        return isinstance(value, bool)
    if type_name == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "float":
        return isinstance(value, float)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "list":
        return isinstance(value, list)
    if type_name == "dict":
        return isinstance(value, dict)
    return False


def make_violation(rule: Rule, actual: Any) -> Violation:
    """由命中的规则与实际值构造一条违规明细。"""
    return Violation(
        rule_id=rule.rule_id,
        field=rule.field,
        constraint=rule.constraint,
        severity=rule.severity,
        message=rule.message,
        actual=stringify(actual),
    )


def check_required(record: Mapping[str, Any], rule: Rule,
                   context: Mapping[str, Any]) -> Violation | None:
    """缺字段 / 空值检测：required 约束。"""
    del context
    if rule.field not in record:
        return make_violation(rule, "<missing>")
    value = record[rule.field]
    if value is None or (isinstance(value, str) and value == ""):
        return make_violation(rule, value)
    return None


def check_type(record: Mapping[str, Any], rule: Rule,
               context: Mapping[str, Any]) -> Violation | None:
    """类型约束：不匹配声明类型即命中。"""
    del context
    value = record.get(rule.field)
    wanted = str(rule.params.get("type", "str"))
    if type_matches(value, wanted):
        return None
    return make_violation(rule, value)


def check_range(record: Mapping[str, Any], rule: Rule,
                context: Mapping[str, Any]) -> Violation | None:
    """取值越界约束；值非数值时跳过（由 type 规则负责）。"""
    del context
    value = record.get(rule.field)
    try:
        number = coerce_number(value)
    except ValueError:
        return None
    low = float(rule.params["min"])
    high = float(rule.params["max"])
    if number < low or number > high:
        return make_violation(rule, value)
    return None


def check_enum(record: Mapping[str, Any], rule: Rule,
               context: Mapping[str, Any]) -> Violation | None:
    """枚举约束：值不在 allowed 列表即命中。"""
    del context
    value = record.get(rule.field)
    allowed = [str(x) for x in rule.params.get("allowed", [])]
    if str(value) in allowed:
        return None
    return make_violation(rule, value)


def check_regex(record: Mapping[str, Any], rule: Rule,
                context: Mapping[str, Any]) -> Violation | None:
    """格式约束：非字符串跳过（由 type 规则负责），不匹配即命中。"""
    del context
    value = record.get(rule.field)
    if not isinstance(value, str):
        return None
    pattern = str(rule.params.get("pattern", ""))
    try:
        matched = re.fullmatch(pattern, value) is not None
    except re.error:
        return make_violation(rule, value)
    if matched:
        return None
    return make_violation(rule, value)


def check_unique(record: Mapping[str, Any], rule: Rule,
                 context: Mapping[str, Any]) -> Violation | None:
    """重复 ID 约束：值已出现在 context.known_ids 即命中。"""
    value = record.get(rule.field)
    raw = context.get("known_ids", [])
    known = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in known:
        return make_violation(rule, value)
    return None


def check_reference(record: Mapping[str, Any], rule: Rule,
                    context: Mapping[str, Any]) -> Violation | None:
    """引用悬空约束：值不在 context[ref_pool] 即命中。"""
    value = record.get(rule.field)
    pool_key = str(rule.params.get("ref_pool", "valid_refs"))
    raw = context.get(pool_key, [])
    pool = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in pool:
        return None
    return make_violation(rule, value)


CONSTRAINT_CHECKERS = {
    "required": check_required,
    "type": check_type,
    "range": check_range,
    "enum": check_enum,
    "regex": check_regex,
    "unique": check_unique,
    "reference": check_reference,
}


def apply_rule(record: Mapping[str, Any], rule: Rule,
               context: Mapping[str, Any]) -> Violation | None:
    """把一条规则作用到一条记录；缺字段的非 required 规则跳过。"""
    fn = CONSTRAINT_CHECKERS.get(rule.constraint)
    if fn is None:
        return None
    if rule.constraint != "required" and rule.field not in record:
        return None
    return fn(record, rule, context)


def validate_rule_schema(raw: Mapping[str, Any]) -> list[str]:
    """校验原始规则字典的六个字段与约束参数；返回问题列表。"""
    problems: list[str] = []
    if not isinstance(raw, Mapping):
        return ["规则条目必须是对象"]
    for key in REQUIRED_RULE_KEYS:
        if key not in raw:
            problems.append(f"规则缺字段 {key}")
    rule = Rule.from_dict(raw)
    problems.extend(rule.validate_schema())
    return sorted(set(problems))


def evaluate_record(record: Mapping[str, Any], rules: Sequence[Rule],
                    context: Mapping[str, Any]) -> list[Violation]:
    """逐条应用全部规则，收集所有命中（含 warning 级）。"""
    violations: list[Violation] = []
    for rule in rules:
        hit = apply_rule(record, rule, context)
        if hit is not None:
            violations.append(hit)
    return violations


def assert_valid(record: Mapping[str, Any], rules: Sequence[Rule],
                 context: Mapping[str, Any]) -> list[Violation]:
    """严格验证：遇 error 级违规真实抛 ValidationError，绝不静默放过。

    返回全部命中（含 warning）；未抛异常即表示该输入通过验证。这是"对错误
    输入必须报错而非放过"的核心实现，self_test 逐类构造反例断言 raises。
    """
    violations = evaluate_record(record, rules, context)
    errors = [v for v in violations if v.is_error]
    if errors:
        raise ValidationError(errors)
    return violations


def evaluate_case(case: Case, ruleset: RuleSet) -> ValidationRecord:
    """验证一条输入并逐条记录：ID / 通过或失败 / 命中规则 / 详情。"""
    violations = evaluate_record(case.record, ruleset.rules, case.context)
    errors = [v for v in violations if v.is_error]
    passed = not errors
    hit_rules = sorted({v.rule_id for v in violations})
    detail = (f"error 级违规 {len(errors)} 条；命中规则 "
              f"{','.join(hit_rules) if hit_rules else '无'}")
    return ValidationRecord(
        case_id=case.case_id,
        category=case.category,
        expected=case.expected,
        passed=passed,
        hit_rules=hit_rules,
        violations=violations,
        detail=detail,
    )


def evaluate_dataset(cases: Sequence[Case],
                     ruleset: RuleSet) -> list[ValidationRecord]:
    """对一个样本集逐条验证，保持输入顺序。"""
    return [evaluate_case(case, ruleset) for case in cases]


def compute_detection_metrics(records: Sequence[ValidationRecord]) -> DetectionMetrics:
    """计算错误检出率、漏检、误报；漏检或误报即判不合格。"""
    errors = [r for r in records if r.expected == "error"]
    correct = [r for r in records if r.expected == "pass"]
    detected = [r for r in errors if not r.passed]
    missed = [r for r in errors if r.passed]
    false_positive = [r for r in correct if not r.passed]
    detection_rate = len(detected) / len(errors) if errors else 0.0
    false_positive_rate = (len(false_positive) / len(correct)
                           if correct else 0.0)
    return DetectionMetrics(
        n_total=len(records),
        n_errors_expected=len(errors),
        n_correct_expected=len(correct),
        n_detected=len(detected),
        n_missed=len(missed),
        n_false_positive=len(false_positive),
        detection_rate=detection_rate,
        false_positive_rate=false_positive_rate,
        missed_ids=[r.case_id for r in missed],
        false_positive_ids=[r.case_id for r in false_positive],
    )


def ruleset_fingerprint(ruleset: RuleSet) -> str:
    """由规则列表规范化 JSON 独立计算 SHA-256 内容指纹。"""
    body = [r.to_dict() for r in ruleset.rules]
    return sha256_bytes(canonical_json_bytes(body))


# ---------------------------------------------------------------------------
# 5. 独立验证器源码（业务产物，不是批量生成步骤代码的脚本）
#
#    这是一份完整、独立、仅依赖 Python 标准库的验证器程序。本步骤把它写入
#    045_validator/validator_cli.py，随后通过 subprocess 真实执行：
#      python validator_cli.py                      -> 逐条校验并产出多格式结果
#      python validator_cli.py --self-check         -> 核对检出率/误报并给返回码
#      python validator_cli.py --raise-on-error     -> 对每条错误样本真实抛错
#      python validator_cli.py --output-dir DIR     -> 把产物写到指定目录（复跑用）
#    它不 import、不复用任何生成侧模块；规则与样本全部从本目录 rules.json /
#    cases.json 读取。输出全部确定性、无时间戳，两次运行字节一致。
# ---------------------------------------------------------------------------

VALIDATOR_CLI_PROGRAM = r'''# -*- coding: utf-8 -*-
"""Standalone validation program for the 045_validator directory.

This script reads rules.json and cases.json from its own directory, applies a
rule set to every case, records each verdict, and writes JSON / CSV / JSONL /
Markdown results plus a version fingerprint. It depends only on the Python
standard library and does not import any generator-side module.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path


class ValidationError(Exception):
    """Raised when a record violates at least one error-level rule."""

    def __init__(self, violations):
        self.violations = list(violations)
        super().__init__("validation rejected: %d error-level violation(s)"
                         % len(self.violations))


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def canonical_bytes(obj):
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)
    return text.encode("utf-8")


def stringify(value):
    if value is None:
        return "<none>"
    if isinstance(value, (dict, list)):
        return canonical_bytes(value).decode("utf-8")
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def type_matches(value, type_name):
    if type_name == "none":
        return value is None
    if type_name == "str":
        return isinstance(value, str)
    if type_name == "bool":
        return isinstance(value, bool)
    if type_name == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "float":
        return isinstance(value, float)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "list":
        return isinstance(value, list)
    if type_name == "dict":
        return isinstance(value, dict)
    return False


def coerce_number(value):
    if isinstance(value, bool):
        raise ValueError("bool is not numeric")
    if isinstance(value, (int, float)):
        return float(value)
    raise ValueError("value is not numeric")


def make_violation(rule, actual):
    return {
        "rule_id": rule.get("rule_id", ""),
        "field": rule.get("field", ""),
        "constraint": rule.get("constraint", ""),
        "severity": rule.get("severity", "error"),
        "message": rule.get("message", ""),
        "actual": stringify(actual),
    }


def check_required(record, rule, context):
    name = rule.get("field", "")
    if name not in record:
        return make_violation(rule, "<missing>")
    value = record[name]
    if value is None or (isinstance(value, str) and value == ""):
        return make_violation(rule, value)
    return None


def check_type(record, rule, context):
    value = record.get(rule.get("field", ""))
    wanted = str(rule.get("params", {}).get("type", "str"))
    if type_matches(value, wanted):
        return None
    return make_violation(rule, value)


def check_range(record, rule, context):
    value = record.get(rule.get("field", ""))
    try:
        number = coerce_number(value)
    except ValueError:
        return None
    params = rule.get("params", {})
    low = float(params["min"])
    high = float(params["max"])
    if number < low or number > high:
        return make_violation(rule, value)
    return None


def check_enum(record, rule, context):
    value = record.get(rule.get("field", ""))
    allowed = [str(x) for x in rule.get("params", {}).get("allowed", [])]
    if str(value) in allowed:
        return None
    return make_violation(rule, value)


def check_regex(record, rule, context):
    value = record.get(rule.get("field", ""))
    if not isinstance(value, str):
        return None
    pattern = str(rule.get("params", {}).get("pattern", ""))
    try:
        matched = re.fullmatch(pattern, value) is not None
    except re.error:
        return make_violation(rule, value)
    if matched:
        return None
    return make_violation(rule, value)


def check_unique(record, rule, context):
    value = record.get(rule.get("field", ""))
    raw = context.get("known_ids", [])
    known = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in known:
        return make_violation(rule, value)
    return None


def check_reference(record, rule, context):
    value = record.get(rule.get("field", ""))
    pool_key = str(rule.get("params", {}).get("ref_pool", "valid_refs"))
    raw = context.get(pool_key, [])
    pool = {str(x) for x in raw} if isinstance(raw, (list, tuple)) else set()
    if str(value) in pool:
        return None
    return make_violation(rule, value)


CHECKERS = {
    "required": check_required,
    "type": check_type,
    "range": check_range,
    "enum": check_enum,
    "regex": check_regex,
    "unique": check_unique,
    "reference": check_reference,
}


def apply_rule(record, rule, context):
    constraint = rule.get("constraint", "")
    fn = CHECKERS.get(constraint)
    if fn is None:
        return None
    if constraint != "required" and rule.get("field", "") not in record:
        return None
    return fn(record, rule, context)


def evaluate_record(record, rules, context):
    hits = []
    for rule in rules:
        hit = apply_rule(record, rule, context)
        if hit is not None:
            hits.append(hit)
    return hits


def strict_validate(record, rules, context):
    hits = evaluate_record(record, rules, context)
    errors = [v for v in hits if v.get("severity") == "error"]
    if errors:
        raise ValidationError(errors)
    return hits


def evaluate_case(case, rules):
    record = case.get("record", {})
    context = case.get("context", {})
    hits = evaluate_record(record, rules, context)
    errors = [v for v in hits if v.get("severity") == "error"]
    passed = not errors
    hit_rules = sorted({v.get("rule_id", "") for v in hits})
    detail = ("error-level violations: %d; hit rules: %s"
              % (len(errors), ",".join(hit_rules) if hit_rules else "none"))
    return {
        "case_id": case.get("case_id", ""),
        "category": case.get("category", ""),
        "expected": case.get("expected", ""),
        "passed": bool(passed),
        "hit_rules": hit_rules,
        "violations": hits,
        "detail": detail,
    }


def compute_metrics(records):
    errors = [r for r in records if r.get("expected") == "error"]
    correct = [r for r in records if r.get("expected") == "pass"]
    detected = [r for r in errors if not r.get("passed")]
    missed = [r for r in errors if r.get("passed")]
    false_pos = [r for r in correct if not r.get("passed")]
    detection_rate = len(detected) / len(errors) if errors else 0.0
    false_positive_rate = (len(false_pos) / len(correct)
                           if correct else 0.0)
    payload = {
        "n_total": len(records),
        "n_errors_expected": len(errors),
        "n_correct_expected": len(correct),
        "n_detected": len(detected),
        "n_missed": len(missed),
        "n_false_positive": len(false_pos),
        "detection_rate": detection_rate,
        "false_positive_rate": false_positive_rate,
        "missed_ids": [r.get("case_id", "") for r in missed],
        "false_positive_ids": [r.get("case_id", "") for r in false_pos],
        "passed": (len(errors) > 0 and len(correct) > 0
                   and not missed and not false_pos
                   and abs(detection_rate - 1.0) <= 1e-12
                   and abs(false_positive_rate) <= 1e-12),
    }
    return payload


def render_results_json(records, metrics, rules_payload):
    return {
        "ruleset_version": rules_payload.get("version", ""),
        "engine_version": rules_payload.get("engine", ""),
        "content_fingerprint": rules_payload.get("content_fingerprint", ""),
        "metrics": metrics,
        "records": records,
    }


def render_csv_text(records):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["case_id", "category", "expected", "passed",
                     "hit_rules", "n_violations", "detail"])
    for rec in records:
        writer.writerow([
            rec.get("case_id", ""),
            rec.get("category", ""),
            rec.get("expected", ""),
            int(bool(rec.get("passed"))),
            "|".join(rec.get("hit_rules", [])),
            len(rec.get("violations", [])),
            rec.get("detail", ""),
        ])
    return buffer.getvalue()


def render_jsonl_text(records):
    lines = []
    for rec in records:
        lines.append(json.dumps(rec, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


def render_md_text(records, metrics):
    lines = [
        "# Validation results",
        "",
        "Detection rate: %.6f; false-positive rate: %.6f; "
        "missed: %d; false positives: %d."
        % (metrics.get("detection_rate", 0.0),
           metrics.get("false_positive_rate", 0.0),
           metrics.get("n_missed", 0), metrics.get("n_false_positive", 0)),
        "",
        "| case_id | expected | passed | hit_rules | detail |",
        "|---|---|---|---|---|",
    ]
    for rec in records:
        lines.append("| %s | %s | %s | %s | %s |"
                     % (rec.get("case_id", ""), rec.get("expected", ""),
                        "yes" if rec.get("passed") else "no",
                        ",".join(rec.get("hit_rules", [])) or "none",
                        rec.get("detail", "").replace("|", "\\|")))
    return "\n".join(lines) + "\n"


def write_text(path, text):
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    payload = json.dumps(obj, ensure_ascii=False, indent=2,
                         sort_keys=True) + "\n"
    write_text(path, payload)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_strict(error_cases, rules, out_dir):
    raised_count = 0
    not_raised = []
    for case in error_cases:
        try:
            strict_validate(case.get("record", {}), rules,
                            case.get("context", {}))
        except ValidationError:
            raised_count += 1
        else:
            not_raised.append(case.get("case_id", ""))
    payload = {
        "mode": "raise_on_error",
        "error_cases": len(error_cases),
        "raised_count": raised_count,
        "not_raised": not_raised,
        "all_raised": (raised_count == len(error_cases)
                       and not not_raised),
    }
    write_json(out_dir / "strict_report.json", payload)
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return 0 if payload["all_raised"] else 4


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Standalone validator: apply rules.json to cases.json")
    parser.add_argument("--self-check", action="store_true",
                        help="verify detection rate and false-positive rate")
    parser.add_argument("--raise-on-error", action="store_true",
                        help="assert every error case really raises")
    parser.add_argument("--output-dir", default="",
                        help="write products into this directory")
    args = parser.parse_args(argv)

    here = Path(__file__).resolve().parent
    out_dir = (Path(args.output_dir).resolve() if args.output_dir else here)
    out_dir.mkdir(parents=True, exist_ok=True)

    rules_payload = load_json(here / "rules.json")
    cases_payload = load_json(here / "cases.json")
    rules = rules_payload.get("rules", [])
    error_cases = cases_payload.get("error_cases", [])
    correct_cases = cases_payload.get("correct_cases", [])

    computed_fp = sha256_bytes(canonical_bytes(rules))
    if rules_payload.get("content_fingerprint") != computed_fp:
        sys.stderr.write("ruleset content fingerprint mismatch\n")
        return 5

    if args.raise_on_error:
        return run_strict(error_cases, rules, out_dir)

    all_cases = list(error_cases) + list(correct_cases)
    records = [evaluate_case(case, rules) for case in all_cases]
    metrics = compute_metrics(records)

    results_path = out_dir / "validation_results.json"
    write_json(results_path, render_results_json(records, metrics,
                                                 rules_payload))
    write_text(out_dir / "validation_results.csv", render_csv_text(records))
    write_text(out_dir / "validation_results.jsonl",
               render_jsonl_text(records))
    write_text(out_dir / "validation_results.md",
               render_md_text(records, metrics))

    results_bytes = results_path.read_bytes()
    fingerprint = {
        "ruleset_version": rules_payload.get("version", ""),
        "engine_version": rules_payload.get("engine", ""),
        "ruleset_sha256": computed_fp,
        "cli_code_sha256": sha256_bytes(Path(__file__).read_bytes()),
        "cases_sha256": sha256_bytes((here / "cases.json").read_bytes()),
        "results_sha256": sha256_bytes(results_bytes),
    }
    write_json(out_dir / "version_fingerprint.json", fingerprint)
    write_json(out_dir / "run_summary.json", metrics)

    sys.stdout.write(json.dumps({
        "records": len(records),
        "detection_rate": metrics["detection_rate"],
        "false_positive_rate": metrics["false_positive_rate"],
        "n_missed": metrics["n_missed"],
        "n_false_positive": metrics["n_false_positive"],
        "self_check_ok": metrics["passed"],
    }, sort_keys=True) + "\n")
    if args.self_check and not metrics["passed"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


from io import StringIO

ARTIFACT_RECORDS_CSV = "045_validation_records.csv"
ARTIFACT_RECORDS_JSONL = "045_validation_records.jsonl"


# ---------------------------------------------------------------------------
# 6. 源码编译校验、配置、输入装载
# ---------------------------------------------------------------------------


def _source_compiles(source: str) -> bool:
    """纯函数：判断一段 Python 源码能否被 compile() 接受（供自测/验收用）。"""
    try:
        compile(source, "validator_cli.py", "exec")
    except SyntaxError:
        return False
    return True


def effective_config(ctx: Any, raw: Mapping[str, Any]) -> dict[str, Any]:
    """合并方法学默认参数与 ctx.config_value 覆盖。"""
    return {
        "validator_ruleset_version": str(ctx.config_value(
            "validator_ruleset_version",
            raw.get("ruleset_version", DEFAULT_RULESET_VERSION))),
        "validator_cli_timeout": int(ctx.config_value(
            "validator_cli_timeout", DEFAULT_CLI_TIMEOUT)),
        "validator_require_strict": bool(ctx.config_value(
            "validator_require_strict", True)),
    }


def load_payload(ctx: Any) -> ValidatorInput:
    """用 ctx.require_input('045_input', kind='json') 装载规则集与样本集。

    结构不合规（缺规则 / 规则 schema 非法 / 样本集为空 / case_id 重复 /
    expected 非法）一律抛 ValidatorInputError 或 RuleSchemaError，绝不兜底。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise ValidatorInputError("045_input.json 顶层必须是对象")
    if not bool(payload.get("synthetic")):
        raise ValidatorInputError("045_input.json 必须显式标注 synthetic=true")
    notice = str(payload.get("notice", ""))
    if "SYNTHETIC" not in notice.upper():
        raise ValidatorInputError("045_input.json 缺少合成材料声明 notice")

    raw_rules = payload.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise ValidatorInputError("rules 必须是非空规则列表")
    rules: list[Rule] = []
    for index, item in enumerate(raw_rules):
        problems = validate_rule_schema(item)
        if problems:
            raise RuleSchemaError(
                f"rules[{index}] schema 不合规：{'; '.join(problems)}")
        rules.append(Rule.from_dict(item))

    cfg = effective_config(ctx, payload)
    raw_ids = payload.get("valid_source_ids", [])
    ids = [str(x) for x in raw_ids] if isinstance(raw_ids, (list, tuple)) else []
    ruleset = RuleSet(
        version=cfg["validator_ruleset_version"],
        rules=rules,
        valid_source_ids=ids,
        engine=ENGINE_VERSION,
    )
    schema_problems = ruleset.validate()
    if schema_problems:
        raise RuleSchemaError(
            "规则集整体校验失败：" + "; ".join(schema_problems))

    def parse_cases(key: str, expected: str) -> list[Case]:
        raw = payload.get(key)
        if not isinstance(raw, list) or not raw:
            raise ValidatorInputError(f"{key} 必须是非空样本列表")
        cases: list[Case] = []
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise ValidatorInputError(f"{key}[{index}] 不是对象")
            case = Case.from_dict(item)
            if not case.case_id:
                raise ValidatorInputError(f"{key}[{index}] 缺 case_id")
            if case.expected not in ALLOWED_EXPECTED:
                raise ValidatorInputError(
                    f"{key}[{index}].expected 非法：{case.expected!r}")
            if case.expected != expected:
                raise ValidatorInputError(
                    f"{key}[{index}].expected 应为 {expected!r}，"
                    f"实际 {case.expected!r}")
            if not isinstance(case.record, dict) or not case.record:
                raise ValidatorInputError(f"{key}[{index}] record 为空")
            if "valid_refs" not in case.context:
                case.context["valid_refs"] = list(ruleset.valid_source_ids)
            cases.append(case)
        return cases

    error_cases = parse_cases("known_errors", "error")
    correct_cases = parse_cases("known_correct", "pass")
    all_ids = [c.case_id for c in error_cases] + [c.case_id for c in correct_cases]
    if len(set(all_ids)) != len(all_ids):
        raise ValidatorInputError("case_id 在错误集与正确集之间重复")

    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return ValidatorInput(
        ruleset=ruleset,
        error_cases=error_cases,
        correct_cases=correct_cases,
        notice=notice,
        metric_note=str(payload.get("metric_definition_note", "")),
        data_origin=origin,
    )


# ---------------------------------------------------------------------------
# 7. 物理分离的程序化证明：模块依赖扫描 + 文件哈希集合比较
# ---------------------------------------------------------------------------


def assess_separation(validator_dir: Path,
                      cli_text: str) -> SeparationReport:
    """证明验证器与生成代码的物理分离，结论来自真实扫描而非声明。

    * 文件哈希：收集 045_validator/、044_baseline/、046_improved/ 三个目录
      内所有文件的 SHA-256 集合，断言验证器侧与两侧生成代码零交叉；
      某侧目录缺失时如实记录 exists=False，绝不伪造产物来"通过"。
    * 模块依赖：扫描验证器脚本的 import，要求全部在标准库白名单内，
      且正文不含任何生成侧模块引用标记。
    """
    baseline = baseline_artifact_dir()
    improved = improved_artifact_dir()
    baseline_exists = baseline.is_dir()
    improved_exists = improved.is_dir()

    validator_hashes = collect_file_hashes(validator_dir)
    baseline_hashes = collect_file_hashes(baseline) if baseline_exists else {}
    improved_hashes = collect_file_hashes(improved) if improved_exists else {}

    v_set = set(validator_hashes.values())
    b_set = set(baseline_hashes.values())
    i_set = set(improved_hashes.values())
    shared_b = sorted(v_set & b_set)
    shared_i = sorted(v_set & i_set)

    imports = scan_module_imports(cli_text)
    non_stdlib = sorted(set(imports) - STDLIB_MODULES)
    forbidden = scan_forbidden_references(cli_text)

    if shared_b or shared_i:
        status = "checked_overlap_found"
    elif baseline_exists and improved_exists:
        status = "checked_no_overlap"
    else:
        status = "absent_sides_recorded"

    return SeparationReport(
        validator_dir=str(validator_dir),
        baseline_dir=str(baseline),
        improved_dir=str(improved),
        baseline_exists=baseline_exists,
        improved_exists=improved_exists,
        validator_file_count=len(validator_hashes),
        baseline_file_count=len(baseline_hashes),
        improved_file_count=len(improved_hashes),
        validator_hashes=sorted(v_set),
        baseline_hashes=sorted(b_set),
        improved_hashes=sorted(i_set),
        shared_with_baseline=shared_b,
        shared_with_improved=shared_i,
        module_imports=imports,
        non_stdlib_imports=non_stdlib,
        forbidden_references=forbidden,
        status=status,
    )


def run_cli(cli_path: Path, args: Sequence[str], cwd: Path,
            timeout: int = DEFAULT_CLI_TIMEOUT):
    """用管理版解释器真实执行独立验证器脚本；不吞掉任何失败。"""
    command = [sys.executable, str(cli_path)] + list(args)
    return subprocess.run(command, cwd=str(cwd), capture_output=True,
                          text=True, timeout=timeout)


def parse_cli_stdout(stdout: str) -> dict[str, Any]:
    """从 CLI 标准输出最后一行解析 JSON 摘要（解析失败返回空对象）。"""
    for line in reversed(stdout.splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            value = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return {}


# ---------------------------------------------------------------------------
# 8. 多格式渲染（本文件内独立实现，用于步骤级产物与格式合法性自测）
# ---------------------------------------------------------------------------


def render_readme(ruleset: RuleSet, n_error: int, n_correct: int) -> str:
    """目录内运行说明：一键运行、严格模式、复跑命令，不写研究结论。"""
    lines = [
        "# 045_validator · 独立验证器目录",
        "",
        "本目录是一个独立、自包含的验证器：含独立入口脚本、规则集、",
        "样本集、逐条验证结果（JSON/CSV/JSONL/MD）、版本指纹与文件清单。",
        "全部内容仅依赖 Python 标准库，不引用任何生成侧模块。",
        "",
        "## 文件",
        "",
        f"- `{CLI_NAME}`：独立验证器入口（读 {RULES_NAME} / {CASES_NAME}，一键运行）。",
        f"- `{RULES_NAME}`：规则集（每条含 ID/字段/约束类型/参数/严重度/错误信息）。",
        f"- `{CASES_NAME}`：已知错误样本集与已知正确样本集。",
        f"- `{RESULTS_JSON}` / `{RESULTS_CSV}` / `{RESULTS_JSONL}` / `{RESULTS_MD}`：逐条结果多格式渲染。",
        f"- `{SUMMARY_NAME}`：错误检出率 / 漏检 / 误报汇总。",
        f"- `{STRICT_NAME}`：严格模式逐条抛错记录。",
        f"- `{FINGERPRINT_NAME}`：规则 / 脚本 / 样本 / 结果四类 SHA-256 指纹。",
        f"- `{INDEX_NAME}`：目录内每个文件的 SHA-256 清单。",
        "",
        "## 一键运行",
        "",
        "```bash",
        f"python {CLI_NAME}",
        "```",
        "",
        f"规则集版本 {ruleset.version}，共 {len(ruleset.rules)} 条规则；",
        f"错误样本 {n_error} 条，正确样本 {n_correct} 条。输出不含时间戳，可重复。",
        "",
        "## 单命令自检与严格模式",
        "",
        "```bash",
        f"python {CLI_NAME} --self-check",
        f"python {CLI_NAME} --raise-on-error",
        "```",
        "",
        "`--self-check` 要求已知错误集 100% 检出、正确集 0 误报，否则返回码 3。",
        "`--raise-on-error` 对每条错误样本真实抛错，任一未抛则返回码 4。",
        "",
        "## 口径说明",
        "",
        "- error 级违规必须报错或判失败；warning 级违规登记但不判失败。",
        "- 本目录只实现并登记验证器，不评价任何实现方法的相对优劣。",
        "- 材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE。",
    ]
    return "\n".join(lines) + "\n"


def render_records_csv(records: Sequence[Any]) -> str:
    """把逐条验证结果渲染成合法 CSV 文本（可被 csv.DictReader 读回）。"""
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["case_id", "category", "expected", "passed",
                     "hit_rules", "n_violations", "detail"])
    for rec in records:
        data = rec.to_dict() if hasattr(rec, "to_dict") else dict(rec)
        writer.writerow([
            data.get("case_id", ""),
            data.get("category", ""),
            data.get("expected", ""),
            int(bool(data.get("passed", False))),
            "|".join(str(x) for x in data.get("hit_rules", [])),
            len(data.get("violations", [])),
            str(data.get("detail", "")).replace("\n", " "),
        ])
    return buffer.getvalue()


def render_records_jsonl(records: Sequence[Any]) -> str:
    """把逐条验证结果渲染成合法 JSONL 文本（每行一个对象）。"""
    lines = []
    for rec in records:
        data = rec.to_dict() if hasattr(rec, "to_dict") else dict(rec)
        lines.append(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


def render_rules_md(ruleset: RuleSet) -> str:
    """把规则集渲染成 Markdown 表格，供步骤报告复核规则 schema。"""
    rows = []
    for rule in ruleset.rules:
        rows.append([
            rule.rule_id, rule.field, rule.constraint,
            canonical_json_bytes(rule.params).decode("utf-8"),
            rule.severity, rule.message,
        ])
    return io.markdown_table(
        ["规则 ID", "字段", "约束类型", "参数", "严重度", "错误信息"], rows)


def render_detection_md(metrics: DetectionMetrics) -> str:
    """把检出率 / 漏检 / 误报渲染成 Markdown 表格。"""
    rows = [
        ["总样本", metrics.n_total],
        ["已知错误样本", metrics.n_errors_expected],
        ["已知正确样本", metrics.n_correct_expected],
        ["检出错误", metrics.n_detected],
        ["漏检", metrics.n_missed],
        ["误报", metrics.n_false_positive],
        ["错误检出率", round(metrics.detection_rate, 6)],
        ["误报率", round(metrics.false_positive_rate, 6)],
        ["漏检 ID", ",".join(metrics.missed_ids) or "无"],
        ["误报 ID", ",".join(metrics.false_positive_ids) or "无"],
    ]
    return io.markdown_table(["指标", "值"], rows)


def render_separation_md(sep: SeparationReport) -> str:
    """把物理分离的程序化证据渲染成 Markdown 表格。"""
    rows = [
        ["验证器目录文件数", sep.validator_file_count],
        ["基线侧存在", sep.baseline_exists],
        ["改进侧存在", sep.improved_exists],
        ["基线侧文件数", sep.baseline_file_count],
        ["改进侧文件数", sep.improved_file_count],
        ["与基线共享哈希", len(sep.shared_with_baseline)],
        ["与改进实现共享哈希", len(sep.shared_with_improved)],
        ["脚本 import 模块", ",".join(sep.module_imports) or "无"],
        ["非标准库依赖", len(sep.non_stdlib_imports)],
        ["禁用引用命中", len(sep.forbidden_references)],
        ["状态", sep.status],
    ]
    return io.markdown_table(["判定项", "值"], rows)


def render_step_report(spec: Any, vinp: ValidatorInput,
                       metrics: DetectionMetrics,
                       sep: SeparationReport,
                       fingerprint: VersionFingerprint,
                       checks: Sequence[Check]) -> str:
    """步骤级报告：规则集、检出率、物理分离、指纹、逐条验收断言。"""
    lines = [
        f"# {spec.number} {spec.slug} · 核心验证器实现与验收记录",
        "",
        "> 本文件由本步骤依据本次真实运行结果生成；不手写结论，不补写研究内容。",
        "",
        "## 1. 规则集（schema：ID / 字段 / 约束类型 / 参数 / 严重度 / 错误信息）",
        "",
        f"- 版本：{vinp.ruleset.version}；引擎：{vinp.ruleset.engine}",
        f"- 内容指纹（SHA-256）：{ruleset_fingerprint(vinp.ruleset)}",
        f"- 规则数：{len(vinp.ruleset.rules)}；error 级：{len(vinp.ruleset.error_rules)}",
        "",
        render_rules_md(vinp.ruleset),
        "## 2. 错误检出率与误报",
        "",
        render_detection_md(metrics),
        "## 3. 物理分离证明",
        "",
        render_separation_md(sep),
        "## 4. 规则版本与内容指纹",
        "",
        io.markdown_table(
            ["项", "值"],
            [["规则集版本", fingerprint.ruleset_version],
             ["规则集 SHA-256", fingerprint.ruleset_sha256],
             ["验证器脚本 SHA-256", fingerprint.cli_code_sha256],
             ["样本集 SHA-256", fingerprint.cases_sha256],
             ["逐条结果 SHA-256", fingerprint.results_sha256],
             ["引擎版本", fingerprint.engine_version]],
        ),
        "## 5. 验收断言逐条结果",
        "",
    ]
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据", "证据文件"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ))
    else:
        lines.append("本次执行未产生验收断言。")
        lines.append("")
    lines.extend([
        "## 6. 口径说明",
        "",
        "- 自检（selftest）模式使用 selftest_inputs/ 中标注 SYNTHETIC 的材料，",
        "  其产物不是科研结论，仅用于验证代码路径真实可执行。",
        "- 真实（real）模式要求 inputs/ 中由研究者录入的材料；缺输入时步骤被阻塞，",
        "  程序不生成任何替代内容。",
        "- 物理分离结论来自三目录文件哈希集合比较与模块依赖扫描，非声明。",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（不依赖外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；数值型可给容差。"""
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """覆盖关键函数：已知参考值、七类错误 raises、正确输入通过、
    检出率/漏检/误报、dataclass 往返一致、CLI 源码静态性质、多格式渲染。"""
    cases: list[dict[str, Any]] = []

    # --- 规格契约 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("baseline_artifact_rel",
                       spec_of(BASELINE_STEP_NUM).artifact_rel, "044_baseline"))
    cases.append(_case("improved_artifact_rel",
                       spec_of(IMPROVED_STEP_NUM).artifact_rel, "046_improved"))

    # --- 数值 / 文本内核（已知参考值）---
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-9))
    cases.append(_case("chi2_sf_1df", chi2_sf_1df(3.84146), 0.05,
                       tolerance=1e-3))
    cases.append(_case("chi2_sf_1df_zero", chi2_sf_1df(0.0), 1.0))
    cases.append(_case("sha256_empty", sha256_hex(""), EMPTY_SHA256))
    cases.append(_case("sha256_abc", sha256_hex("abc"), ABC_SHA256))
    cases.append(_case("sha256_bytes_abc", sha256_bytes(b"abc"), ABC_SHA256))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b \n c  "), "a b c"))
    cases.append(_case("canonical_text_case", canonical_text("  AbC  "), "abc"))

    # --- 静态扫描内核 ---
    cases.append(_case("scan_imports",
                       scan_module_imports(
                           "import json\nfrom pathlib import Path\nimport os\n"),
                       ["json", "os", "pathlib"]))
    cases.append(_case("forbidden_refs_clean",
                       scan_forbidden_references("import json\nimport re\n"), []))
    cases.append(_case("forbidden_refs_detected",
                       scan_forbidden_references("import research_agent\n"),
                       ["research_agent"]))
    cases.append(_case("stdlib_only",
                       sorted(set(scan_module_imports(
                           "import json\nimport math\n")) - STDLIB_MODULES), []))
    cases.append(_case("index_record_count",
                       len(index_records_from({"a.txt": b"abc"})), 1))
    cases.append(_case("index_record_sha256",
                       index_records_from({"a.txt": b"abc"})[0]["sha256"],
                       ABC_SHA256))
    cases.append(_case("index_record_size",
                       index_records_from({"a.txt": b"abc"})[0]["size_bytes"], 3))
    cases.append(_case("index_payload_sorted",
                       index_records_from({"b": b"x", "a": b"y"})[0]["file"],
                       "a"))

    # --- 微型规则集（内联测试材料，不参与产物）---
    mini_rules = [
        Rule("M001", "record_id", "required", {}, "error", "missing id"),
        Rule("M002", "metric_value", "required", {}, "error", "missing value"),
        Rule("M003", "record_id", "type", {"type": "str"}, "error", "id type"),
        Rule("M004", "metric_value", "type", {"type": "number"},
             "error", "value type"),
        Rule("M005", "metric_value", "range", {"min": 0.0, "max": 1.0},
             "error", "range"),
        Rule("M006", "label", "enum", {"allowed": ["alpha", "beta"]},
             "error", "enum"),
        Rule("M007", "record_id", "regex",
             {"pattern": r"^[A-Z]{2}-[0-9]{4}$"}, "error", "format"),
        Rule("M008", "record_id", "unique", {"scope": "dataset"},
             "error", "duplicate"),
        Rule("M009", "source_ref", "reference", {"ref_pool": "valid_refs"},
             "error", "dangling"),
        Rule("M010", "note", "type", {"type": "str"},
             "warning", "note warning"),
    ]
    mini_ruleset = RuleSet("1.0.0-test", mini_rules,
                           ["SRC-A", "SRC-B"], ENGINE_VERSION)
    good_record = {
        "record_id": "AB-0001", "metric_value": 0.5, "label": "alpha",
        "source_ref": "SRC-A", "note": "ok",
    }
    good_context = {"known_ids": [], "valid_refs": ["SRC-A", "SRC-B"]}
    bad_missing = {"metric_value": 0.5, "label": "alpha",
                   "source_ref": "SRC-A", "note": "x"}
    bad_type = {"record_id": "AB-0002", "metric_value": "0.5",
                "label": "alpha", "source_ref": "SRC-A", "note": "x"}
    bad_range = {"record_id": "AB-0003", "metric_value": 1.5,
                 "label": "alpha", "source_ref": "SRC-A", "note": "x"}
    bad_enum = {"record_id": "AB-0004", "metric_value": 0.5,
                "label": "delta", "source_ref": "SRC-A", "note": "x"}
    bad_format = {"record_id": "bad", "metric_value": 0.5,
                  "label": "alpha", "source_ref": "SRC-A", "note": "x"}
    bad_dup = {"record_id": "AB-0005", "metric_value": 0.5,
               "label": "alpha", "source_ref": "SRC-A", "note": "x"}
    dup_context = {"known_ids": ["AB-0005"],
                   "valid_refs": ["SRC-A", "SRC-B"]}
    bad_ref = {"record_id": "AB-0006", "metric_value": 0.5,
               "label": "alpha", "source_ref": "SRC-X", "note": "x"}

    def _expect_raise(record: Mapping[str, Any],
                      context: Mapping[str, Any]) -> bool:
        raised = False
        try:
            assert_valid(record, mini_rules, context)
        except ValidationError as exc:
            raised = len(exc.violations) > 0
        return raised

    # --- 七类错误输入逐类真实抛错（禁止静默放过）---
    cases.append(_case("raise_missing_field",
                       _expect_raise(bad_missing, good_context), True))
    cases.append(_case("raise_type_error",
                       _expect_raise(bad_type, good_context), True))
    cases.append(_case("raise_range_violation",
                       _expect_raise(bad_range, good_context), True))
    cases.append(_case("raise_enum_illegal",
                       _expect_raise(bad_enum, good_context), True))
    cases.append(_case("raise_format_error",
                       _expect_raise(bad_format, good_context), True))
    cases.append(_case("raise_duplicate_id",
                       _expect_raise(bad_dup, dup_context), True))
    cases.append(_case("raise_dangling_reference",
                       _expect_raise(bad_ref, good_context), True))

    # --- 正确输入必须通过（防"一律报错"的假验证器）---
    good_hits = assert_valid(good_record, mini_rules, good_context)
    cases.append(_case("good_input_no_error_violation",
                       len([v for v in good_hits if v.is_error]), 0))
    cases.append(_case("good_input_evaluate_no_error",
                       len([v for v in evaluate_record(
                           good_record, mini_rules, good_context)
                           if v.is_error]), 0))
    good_raised = False
    try:
        assert_valid(good_record, mini_rules, good_context)
    except ValidationError:
        good_raised = True
    cases.append(_case("good_input_assert_valid_no_raise", good_raised, False))
    warn_record = dict(good_record)
    warn_record["note"] = 123
    warn_hits = assert_valid(warn_record, mini_rules, good_context)
    cases.append(_case("warning_only_no_error",
                       len([v for v in warn_hits if v.is_error]), 0))
    cases.append(_case("warning_recorded",
                       any(v.rule_id == "M010" for v in warn_hits), True))

    # --- 七类约束纯函数逐类单测 ---
    cases.append(_case("check_required_hit",
                       check_required({}, mini_rules[0], {}) is not None, True))
    cases.append(_case("check_required_ok",
                       check_required(good_record, mini_rules[0], {}) is None,
                       True))
    cases.append(_case("check_type_hit",
                       check_type({"metric_value": "x"}, mini_rules[3], {})
                       is not None, True))
    cases.append(_case("check_type_ok",
                       check_type(good_record, mini_rules[3], {}) is None,
                       True))
    cases.append(_case("check_range_hit",
                       check_range({"metric_value": 2.0}, mini_rules[4], {})
                       is not None, True))
    cases.append(_case("check_range_ok",
                       check_range(good_record, mini_rules[4], {}) is None,
                       True))
    cases.append(_case("check_enum_hit",
                       check_enum({"label": "z"}, mini_rules[5], {})
                       is not None, True))
    cases.append(_case("check_enum_ok",
                       check_enum(good_record, mini_rules[5], {}) is None,
                       True))
    cases.append(_case("check_regex_hit",
                       check_regex({"record_id": "bad"}, mini_rules[6], {})
                       is not None, True))
    cases.append(_case("check_regex_ok",
                       check_regex(good_record, mini_rules[6], {}) is None,
                       True))
    cases.append(_case("check_unique_hit",
                       check_unique({"record_id": "AB-0001"}, mini_rules[7],
                                    {"known_ids": ["AB-0001"]}) is not None,
                       True))
    cases.append(_case("check_unique_ok",
                       check_unique(good_record, mini_rules[7],
                                    {"known_ids": []}) is None, True))
    cases.append(_case("check_reference_hit",
                       check_reference({"source_ref": "SRC-X"}, mini_rules[8],
                                       {"valid_refs": ["SRC-A"]})
                       is not None, True))
    cases.append(_case("check_reference_ok",
                       check_reference(good_record, mini_rules[8],
                                       {"valid_refs": ["SRC-A", "SRC-B"]})
                       is None, True))
    cases.append(_case("type_matches_number", type_matches(3, "number"), True))
    cases.append(_case("type_matches_bool_not_number",
                       type_matches(True, "number"), False))
    cases.append(_case("coerce_number_ok", coerce_number(3), 3.0))
    cases.append(_case("apply_rule_skips_missing_field",
                       apply_rule({"metric_value": 0.5}, mini_rules[6], {})
                       is None, True))

    # --- 规则 schema 校验 ---
    cases.append(_case("valid_rule_schema",
                       validate_rule_schema(mini_rules[0].to_dict()), []))
    bad_schema = {"rule_id": "X", "field": "f", "constraint": "unknown",
                  "params": {}, "severity": "error", "message": "m"}
    cases.append(_case("invalid_constraint_detected",
                       len(validate_rule_schema(bad_schema)) > 0, True))
    missing_key = {"rule_id": "X", "field": "f"}
    cases.append(_case("missing_schema_keys_detected",
                       len(validate_rule_schema(missing_key)) > 0, True))
    cases.append(_case("ruleset_validate_clean", mini_ruleset.validate(), []))
    cases.append(_case("ruleset_rule_ids",
                       mini_ruleset.rule_ids[:3],
                       ["M001", "M002", "M003"]))
    cases.append(_case("ruleset_error_rule_count",
                       len(mini_ruleset.error_rules), 9))
    cases.append(_case("constraints_cover_seven",
                       sorted(ALLOWED_CONSTRAINTS),
                       sorted(CONSTRAINT_ORDER)))

    # --- 规则版本与内容指纹 ---
    fp1 = ruleset_fingerprint(mini_ruleset)
    cases.append(_case("ruleset_fingerprint_matches_property",
                       fp1, mini_ruleset.content_fingerprint))
    changed = RuleSet("1.0.0-test", mini_rules[:-1],
                      ["SRC-A"], ENGINE_VERSION)
    cases.append(_case("ruleset_fingerprint_changes",
                       ruleset_fingerprint(changed) != fp1, True))
    cases.append(_case("ruleset_fingerprint_length", len(fp1), 64))
    cases.append(_case("canonical_json_deterministic",
                       canonical_json_bytes({"b": 2, "a": 1}).decode("utf-8"),
                       canonical_json_bytes({"a": 1, "b": 2}).decode("utf-8")))

    # --- 逐条验证 + 检出率 / 漏检 / 误报 ---
    mini_cases = [
        Case("e1", "missing_field", "error", dict(bad_missing),
             dict(good_context)),
        Case("e2", "type_error", "error", dict(bad_type), dict(good_context)),
        Case("e3", "range_violation", "error", dict(bad_range),
             dict(good_context)),
        Case("e4", "enum_illegal", "error", dict(bad_enum),
             dict(good_context)),
        Case("e5", "format_error", "error", dict(bad_format),
             dict(good_context)),
        Case("e6", "duplicate_id", "error", dict(bad_dup), dict(dup_context)),
        Case("e7", "dangling_reference", "error", dict(bad_ref),
             dict(good_context)),
        Case("c1", "valid", "pass", dict(good_record), dict(good_context)),
        Case("c2", "valid", "pass",
             {"record_id": "CD-0002", "metric_value": 0.0, "label": "beta",
              "source_ref": "SRC-B", "note": ""}, dict(good_context)),
    ]
    mini_records = evaluate_dataset(mini_cases, mini_ruleset)
    mini_metrics = compute_detection_metrics(mini_records)
    cases.append(_case("detection_n_total", mini_metrics.n_total, 9))
    cases.append(_case("detection_rate_one",
                       mini_metrics.detection_rate, 1.0))
    cases.append(_case("detection_no_missed", mini_metrics.n_missed, 0))
    cases.append(_case("false_positive_zero",
                       mini_metrics.n_false_positive, 0))
    cases.append(_case("false_positive_rate_zero",
                       mini_metrics.false_positive_rate, 0.0))
    cases.append(_case("detection_metrics_passed", mini_metrics.passed, True))
    cases.append(_case("all_records_is_correct",
                       all(r.is_correct for r in mini_records), True))
    cases.append(_case("every_error_case_hit_rules",
                       all(r.hit_rules for r in mini_records
                           if r.expected == "error"), True))
    cases.append(_case("correct_cases_passed",
                       all(r.passed for r in mini_records
                           if r.expected == "pass"), True))
    # 人为制造漏检 / 误报，验证检测逻辑真的能判不合格。
    tampered_miss = ValidationRecord("e1", "missing_field", "error",
                                     True, [], [], "tampered")
    tampered_records = [tampered_miss] + mini_records[1:]
    tampered_metrics = compute_detection_metrics(tampered_records)
    cases.append(_case("missed_case_is_detected",
                       tampered_metrics.n_missed, 1))
    cases.append(_case("missed_case_not_passed",
                       tampered_metrics.passed, False))
    tampered_fp = ValidationRecord("c1", "valid", "pass",
                                   False, [], [], "tampered")
    fp_records = [tampered_fp] + [r for r in mini_records
                                  if r.case_id != "c1"]
    fp_metrics = compute_detection_metrics(fp_records)
    cases.append(_case("false_positive_is_detected",
                       fp_metrics.n_false_positive, 1))
    cases.append(_case("false_positive_not_passed",
                       fp_metrics.passed, False))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_rule",
                       Rule.from_dict(mini_rules[0].to_dict()).to_dict(),
                       mini_rules[0].to_dict()))
    cases.append(_case("roundtrip_ruleset",
                       RuleSet.from_dict(mini_ruleset.to_dict()).to_dict(),
                       mini_ruleset.to_dict()))
    vio = make_violation(mini_rules[0], "x")
    cases.append(_case("roundtrip_violation",
                       Violation.from_dict(vio.to_dict()).to_dict(),
                       vio.to_dict()))
    cases.append(_case("roundtrip_case",
                       Case.from_dict(mini_cases[0].to_dict()).to_dict(),
                       mini_cases[0].to_dict()))
    cases.append(_case("roundtrip_record",
                       ValidationRecord.from_dict(
                           mini_records[0].to_dict()).to_dict(),
                       mini_records[0].to_dict()))
    cases.append(_case("roundtrip_metrics",
                       DetectionMetrics.from_dict(
                           mini_metrics.to_dict()).to_dict(),
                       mini_metrics.to_dict()))
    sep = SeparationReport(
        validator_dir="v", baseline_dir="b", improved_dir="i",
        baseline_exists=True, improved_exists=True,
        validator_file_count=3, baseline_file_count=2, improved_file_count=2,
        validator_hashes=["h1"], baseline_hashes=["h2"],
        improved_hashes=["h3"], shared_with_baseline=[],
        shared_with_improved=[], module_imports=["json"],
        non_stdlib_imports=[], forbidden_references=[],
        status="checked_no_overlap")
    cases.append(_case("roundtrip_separation",
                       SeparationReport.from_dict(sep.to_dict()).to_dict(),
                       sep.to_dict()))
    cases.append(_case("separation_independent", sep.independent, True))
    vinp = ValidatorInput(mini_ruleset, mini_cases[:7], mini_cases[7:],
                          SELFTEST_NOTICE, "note", "SYNTHETIC_SELFTEST")
    cases.append(_case("roundtrip_input",
                       ValidatorInput.from_dict(vinp.to_dict()).to_dict(),
                       vinp.to_dict()))
    fp_obj = VersionFingerprint("1.0.0", fp1, "aa", "bb", "cc",
                                ENGINE_VERSION)
    cases.append(_case("roundtrip_fingerprint",
                       VersionFingerprint.from_dict(
                           fp_obj.to_dict()).to_dict(),
                       fp_obj.to_dict()))

    # --- 多格式渲染可被标准解析器读回 ---
    csv_text = render_records_csv(mini_records)
    csv_rows = list(csv.DictReader(StringIO(csv_text)))
    cases.append(_case("csv_render_row_count",
                       len(csv_rows), len(mini_records)))
    cases.append(_case("csv_render_case_ids",
                       [r["case_id"] for r in csv_rows],
                       [r.case_id for r in mini_records]))
    jsonl_text = render_records_jsonl(mini_records)
    jsonl_rows = [json.loads(line) for line in jsonl_text.splitlines()
                  if line.strip()]
    cases.append(_case("jsonl_render_row_count",
                       len(jsonl_rows), len(mini_records)))
    cases.append(_case("jsonl_render_roundtrip",
                       jsonl_rows[0]["case_id"], mini_records[0].case_id))
    rules_md = render_rules_md(mini_ruleset)
    cases.append(_case("rules_md_contains_all_ids",
                       all(r.rule_id in rules_md for r in mini_rules), True))
    det_md = render_detection_md(mini_metrics)
    cases.append(_case("detection_md_contains_rate",
                       "错误检出率" in det_md, True))
    sep_md = render_separation_md(sep)
    cases.append(_case("separation_md_contains_status",
                       "checked_no_overlap" in sep_md, True))

    # --- 独立 CLI 源码的静态性质（物理分离）---
    cases.append(_case("cli_source_compiles",
                       _source_compiles(VALIDATOR_CLI_PROGRAM), True))
    cases.append(_case("cli_imports_stdlib_only",
                       sorted(set(scan_module_imports(
                           VALIDATOR_CLI_PROGRAM)) - STDLIB_MODULES), []))
    cases.append(_case("cli_no_forbidden_refs",
                       scan_forbidden_references(VALIDATOR_CLI_PROGRAM), []))
    cases.append(_case("cli_has_main",
                       "def main(" in VALIDATOR_CLI_PROGRAM, True))
    cases.append(_case("cli_has_raise_mode",
                       "--raise-on-error" in VALIDATOR_CLI_PROGRAM, True))
    cases.append(_case("cli_has_self_check",
                       "--self-check" in VALIDATOR_CLI_PROGRAM, True))
    cases.append(_case("cli_has_strict_validate",
                       "def strict_validate(" in VALIDATOR_CLI_PROGRAM, True))
    cases.append(_case("cli_has_output_dir",
                       "--output-dir" in VALIDATOR_CLI_PROGRAM, True))
    cases.append(_case("cli_source_compile_helper_negative",
                       _source_compiles("def broken(:\n"), False))
    return cases


# ---------------------------------------------------------------------------
# 10. 步骤类：装载 → 写独立目录 → 真实运行 CLI → 复核 → 验收
# ---------------------------------------------------------------------------


class Step045(Step):
    """045 core_validator：产出独立验证器目录并程序化校验其真实有效性。"""

    SPEC_NUM = 45  # 与 steps_data.py 的 num=45 对应（审计按字面量校验）
    requires_human = False
    description = ("实现独立验证规则集与可一键运行的验证器：目录型产物 045_validator/，"
                   "对七类错误输入真实抛错、正确输入通过、错误 100% 检出 / "
                   "正确 0 误报，并以依赖扫描与文件哈希证明物理分离")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.input_payload: ValidatorInput | None = None
        self.validator_dir: Path | None = None
        self.cli_path: Path | None = None
        self.rules_payload: dict[str, Any] = {}
        self.cases_payload: dict[str, Any] = {}
        self.results_payload: dict[str, Any] = {}
        self.summary_payload: dict[str, Any] = {}
        self.fingerprint_payload: dict[str, Any] = {}
        self.strict_payload: dict[str, Any] = {}
        self.index_payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.records_rebuilt: list[ValidationRecord] = []
        self.separation: SeparationReport | None = None
        self.metrics: DetectionMetrics | None = None
        self.fingerprint: VersionFingerprint | None = None
        self.upstream_available: bool = False
        self.cli_returncode: int = -1
        self.strict_returncode: int = -1
        self.determinism: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.verification_payload: dict[str, Any] = {}

    def _load(self) -> None:
        self.input_payload = load_payload(self.ctx)
        self.config = effective_config(self.ctx, {})
        # 可选上游 027 指标定义：存在则纳入数据血缘，缺失如实记录、不作失败。
        view = self.ctx.upstream(UPSTREAM_METRIC_DEF_NUM, optional=True)
        self.upstream_available = view is not None and view.exists

    def _prepare_validator_dir(self) -> None:
        assert self.input_payload is not None
        store = self.store
        self.validator_dir = store.resolve(ARTIFACT_DIR)
        self.validator_dir.mkdir(parents=True, exist_ok=True)
        self.cli_path = self.validator_dir / CLI_NAME
        # 独立验证器入口脚本（业务产物：验证器本身，不是批量生成步骤代码的脚本）。
        store.write_text(f"{ARTIFACT_DIR}/{CLI_NAME}", VALIDATOR_CLI_PROGRAM)
        # 独立规则集：含版本、规则、合法引用池、引擎标识与内容指纹。
        self.rules_payload = self.input_payload.ruleset.to_dict()
        store.write_json(f"{ARTIFACT_DIR}/{RULES_NAME}", self.rules_payload)
        # 独立样本集：目录自持，无需外部数据即可一键运行。
        self.cases_payload = {
            "data_origin": self.input_payload.data_origin,
            "valid_source_ids": list(
                self.input_payload.ruleset.valid_source_ids),
            "error_cases": [c.to_dict()
                            for c in self.input_payload.error_cases],
            "correct_cases": [c.to_dict()
                              for c in self.input_payload.correct_cases],
            "notice": self.input_payload.notice,
        }
        store.write_json(f"{ARTIFACT_DIR}/{CASES_NAME}", self.cases_payload)
        store.write_text(
            f"{ARTIFACT_DIR}/{README_NAME}",
            render_readme(self.input_payload.ruleset,
                          len(self.input_payload.error_cases),
                          len(self.input_payload.correct_cases)))

    def _execute_cli(self) -> None:
        assert self.cli_path is not None and self.validator_dir is not None
        proc = run_cli(self.cli_path, ["--self-check"], self.validator_dir,
                       self.config["validator_cli_timeout"])
        self.cli_returncode = int(proc.returncode)
        if proc.returncode != 0:
            raise ValidatorRunError(
                f"验证器自检运行失败 rc={proc.returncode}: "
                f"{proc.stderr[-300:]}")
        for name in (RESULTS_JSON, RESULTS_CSV, RESULTS_JSONL, RESULTS_MD,
                     SUMMARY_NAME, FINGERPRINT_NAME):
            if not (self.validator_dir / name).is_file():
                raise ValidatorRunError(f"验证器未产出 {name}")
        self.results_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{RESULTS_JSON}")
        self.summary_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{SUMMARY_NAME}")
        self.fingerprint_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}")

    def _execute_cli_strict(self) -> None:
        assert self.cli_path is not None and self.validator_dir is not None
        proc = run_cli(self.cli_path, ["--raise-on-error"], self.validator_dir,
                       self.config["validator_cli_timeout"])
        self.strict_returncode = int(proc.returncode)
        if proc.returncode != 0:
            raise ValidatorRunError(
                f"验证器严格模式失败 rc={proc.returncode}: "
                f"{proc.stderr[-300:]}")
        self.strict_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{STRICT_NAME}")
        if self.config["validator_require_strict"] and not bool(
                self.strict_payload.get("all_raised")):
            raise ValidatorRunError("严格模式存在未抛错的错误样本")

    def _verify_determinism(self) -> None:
        assert self.cli_path is not None and self.validator_dir is not None
        run1_bytes = (self.validator_dir / RESULTS_JSON).read_bytes()
        hash1 = io.sha256_bytes(run1_bytes)
        hash2 = ""
        identical = False
        verify_rc = -1
        verify_dir = Path(tempfile.mkdtemp(prefix="045_verify_"))
        try:
            proc2 = run_cli(self.cli_path,
                            ["--output-dir", str(verify_dir)],
                            self.validator_dir,
                            self.config["validator_cli_timeout"])
            verify_rc = int(proc2.returncode)
            if verify_rc != 0:
                raise ValidatorRunError(
                    f"第二次独立运行失败 rc={verify_rc}: "
                    f"{proc2.stderr[-300:]}")
            run2_path = verify_dir / RESULTS_JSON
            if not run2_path.is_file():
                raise ValidatorRunError("第二次运行未产出逐条结果文件")
            run2_bytes = run2_path.read_bytes()
            hash2 = io.sha256_bytes(run2_bytes)
            identical = (run1_bytes == run2_bytes) and (hash1 == hash2)
        finally:
            shutil.rmtree(verify_dir, ignore_errors=True)
        self.determinism = {
            "run1_sha256": hash1,
            "run2_sha256": hash2,
            "byte_identical": identical,
            "verify_returncode": verify_rc,
            "n_bytes": len(run1_bytes),
        }

    def _build_index(self) -> None:
        assert self.validator_dir is not None
        files = sorted(
            p for p in self.validator_dir.rglob("*")
            if p.is_file() and p.name != INDEX_NAME)
        records = []
        for path in files:
            rel = str(path.relative_to(self.validator_dir)).replace("\\", "/")
            records.append({
                "file": rel,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
        payload = {
            "artifact": ARTIFACT_DIR,
            "manifest": INDEX_NAME,
            "excluded": [INDEX_NAME],
            "count": len(records),
            "files": records,
        }
        self.store.write_json(f"{ARTIFACT_DIR}/{INDEX_NAME}", payload)
        self.index_payload = payload

    def _assess_separation(self) -> None:
        assert self.validator_dir is not None
        self.separation = assess_separation(self.validator_dir,
                                            VALIDATOR_CLI_PROGRAM)

    def _declared_artifacts(self) -> list[str]:
        assert self.validator_dir is not None
        names: list[str] = []
        for path in sorted(self.validator_dir.rglob("*")):
            if path.is_file():
                rel = str(path.relative_to(self.store.base)).replace("\\", "/")
                names.append(rel)
        names.extend([
            ARTIFACT_REPORT, ARTIFACT_SELFTEST, ARTIFACT_VERIFICATION,
            ARTIFACT_SEPARATION, ARTIFACT_DETECTION,
            ARTIFACT_RECORDS_CSV, ARTIFACT_RECORDS_JSONL,
        ])
        return names

    def _rebuild_records(self) -> None:
        raw = list(self.results_payload.get("records", []))
        self.records_rebuilt = [ValidationRecord.from_dict(r) for r in raw]
        self.metrics = compute_detection_metrics(self.records_rebuilt)
        self.fingerprint = VersionFingerprint.from_dict(
            self.fingerprint_payload)

    def _write_step_artifacts(self, checks: Sequence[Check]) -> None:
        assert self.input_payload is not None
        assert self.separation is not None
        assert self.metrics is not None and self.fingerprint is not None
        self.store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        self.store.write_json(ARTIFACT_DETECTION, self.metrics.to_dict())
        self.store.write_json(ARTIFACT_SEPARATION, self.separation.to_dict())
        self.store.write_text(ARTIFACT_RECORDS_CSV,
                              render_records_csv(self.records_rebuilt))
        self.store.write_text(ARTIFACT_RECORDS_JSONL,
                              render_records_jsonl(self.records_rebuilt))
        self.verification_payload = {
            "ruleset_version": self.input_payload.ruleset.version,
            "ruleset_sha256": ruleset_fingerprint(self.input_payload.ruleset),
            "n_rules": len(self.input_payload.ruleset.rules),
            "n_error_cases": len(self.input_payload.error_cases),
            "n_correct_cases": len(self.input_payload.correct_cases),
            "detection_rate": self.metrics.detection_rate,
            "false_positive_rate": self.metrics.false_positive_rate,
            "n_missed": self.metrics.n_missed,
            "n_false_positive": self.metrics.n_false_positive,
            "strict_all_raised": bool(self.strict_payload.get("all_raised")),
            "strict_raised_count": int(self.strict_payload.get("raised_count", 0)),
            "determinism_byte_identical": bool(
                self.determinism.get("byte_identical")),
            "separation_status": self.separation.status,
            "shared_hash_total": (len(self.separation.shared_with_baseline)
                                  + len(self.separation.shared_with_improved)),
            "index_file_count": self.index_payload.get("count", 0),
            "cli_returncode": self.cli_returncode,
            "strict_returncode": self.strict_returncode,
            "upstream_027_available": self.upstream_available,
            "data_origin": self.input_payload.data_origin,
            "notice": self.input_payload.notice,
        }
        self.store.write_json(ARTIFACT_VERIFICATION,
                              self.verification_payload)
        report = render_step_report(
            self.spec, self.input_payload, self.metrics,
            self.separation, self.fingerprint, checks)
        self.store.write_text(ARTIFACT_REPORT, report)

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._prepare_validator_dir()
        self._execute_cli()
        self._execute_cli_strict()
        self._verify_determinism()
        self._build_index()
        self._assess_separation()
        self._rebuild_records()
        self.selftest_results = self_test()
        preview_checks = self._checks()
        self._write_step_artifacts(preview_checks)
        return self.ctx.result(
            artifacts=self._declared_artifacts(),
            metrics={
                "ruleset_version": self.input_payload.ruleset.version,
                "n_rules": len(self.input_payload.ruleset.rules),
                "n_error_cases": len(self.input_payload.error_cases),
                "n_correct_cases": len(self.input_payload.correct_cases),
                "detection_rate": self.metrics.detection_rate,
                "false_positive_rate": self.metrics.false_positive_rate,
                "n_missed": self.metrics.n_missed,
                "n_false_positive": self.metrics.n_false_positive,
                "strict_all_raised": bool(
                    self.strict_payload.get("all_raised")),
                "determinism_byte_identical": bool(
                    self.determinism.get("byte_identical")),
                "separation_status": self.separation.status,
                "shared_hash_total": (
                    len(self.separation.shared_with_baseline)
                    + len(self.separation.shared_with_improved)),
                "index_file_count": self.index_payload.get("count", 0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_027_available": self.upstream_available,
                "data_origin": self.input_payload.data_origin,
            },
            note=("独立验证器在 045_validator/ 内由独立入口脚本真实运行；"
                  "逐类错误输入真实抛错、正确输入通过、错误 100% 检出、"
                  "正确 0 误报，物理分离经三目录文件哈希与模块依赖扫描证明。"),
        )

    def _checks(self) -> list[Check]:
        """把 045 验收标准逐条转成基于产物内容 / 真实复算的断言。"""
        checks: list[Check] = []
        if self.input_payload is None or self.validator_dir is None:
            return [Check("dataset_loaded", False, "输入未装载")]
        dir_path = self.validator_dir
        in_dir_files = sorted(p.name for p in dir_path.rglob("*")
                              if p.is_file())

        checks.append(Check(
            "validator_dir_is_independent_directory",
            dir_path.is_dir(),
            f"独立目录 {ARTIFACT_DIR} 存在={dir_path.is_dir()}",
            ARTIFACT_DIR))
        checks.append(Check(
            "validator_dir_has_multiple_real_files",
            len(in_dir_files) >= 8,
            f"目录内真实文件 {len(in_dir_files)} 个：{in_dir_files[:6]}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        checks.append(Check(
            "validator_dir_has_cli_entry",
            (dir_path / CLI_NAME).is_file(),
            f"独立入口脚本 {CLI_NAME} 存在",
            f"{ARTIFACT_DIR}/{CLI_NAME}"))
        checks.append(Check(
            "validator_dir_has_rules_and_cases",
            (dir_path / RULES_NAME).is_file()
            and (dir_path / CASES_NAME).is_file(),
            "独立规则集与样本集均在目录内",
            f"{ARTIFACT_DIR}/{RULES_NAME}"))

        # 规则 schema：从产物读回逐条校验六字段与约束/严重度合法性。
        rules_payload = self.store.read_json(f"{ARTIFACT_DIR}/{RULES_NAME}")
        raw_rules = list(rules_payload.get("rules", []))
        schema_ok = bool(raw_rules) and all(
            not validate_rule_schema(r) for r in raw_rules)
        checks.append(Check(
            "ruleset_schema_fields_complete",
            schema_ok,
            f"规则 {len(raw_rules)} 条，六字段与参数校验通过={schema_ok}",
            f"{ARTIFACT_DIR}/{RULES_NAME}"))
        constraints_ok = bool(raw_rules) and all(
            r.get("constraint") in ALLOWED_CONSTRAINTS for r in raw_rules)
        checks.append(Check(
            "rule_constraints_within_allowed_set",
            constraints_ok,
            f"全部约束类型在七类白名单内={constraints_ok}",
            f"{ARTIFACT_DIR}/{RULES_NAME}"))
        severities_ok = bool(raw_rules) and all(
            r.get("severity") in ALLOWED_SEVERITIES for r in raw_rules)
        checks.append(Check(
            "rule_severities_within_allowed_set",
            severities_ok,
            f"全部严重度合法={severities_ok}",
            f"{ARTIFACT_DIR}/{RULES_NAME}"))
        expected_fp = sha256_bytes(canonical_json_bytes(raw_rules))
        declared_fp = str(rules_payload.get("content_fingerprint", ""))
        fingerprint_ok = bool(declared_fp) and declared_fp == expected_fp
        checks.append(Check(
            "ruleset_content_fingerprint_recomputes",
            fingerprint_ok,
            f"规则内容指纹可复算一致={fingerprint_ok}",
            f"{ARTIFACT_DIR}/{RULES_NAME}"))

        # _index.json：每个登记哈希都要能被真实重算复现。
        index_payload = self.store.read_json(f"{ARTIFACT_DIR}/{INDEX_NAME}")
        index_ok = True
        listed: set[str] = set()
        for record in index_payload.get("files", []):
            name = str(record.get("file", ""))
            listed.add(name)
            target = dir_path / name
            if not target.is_file():
                index_ok = False
                break
            if io.sha256_file(target) != record.get("sha256"):
                index_ok = False
                break
        checks.append(Check(
            "index_json_hashes_recompute_correctly",
            bool(index_payload.get("files")) and index_ok,
            f"_index.json 登记 {index_payload.get('count', 0)} 个文件，"
            f"重算哈希一致={index_ok}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        actual_files = {p.name for p in dir_path.rglob("*")
                        if p.is_file() and p.name != INDEX_NAME}
        checks.append(Check(
            "index_json_lists_all_directory_files",
            listed == actual_files and INDEX_NAME in in_dir_files,
            f"清单覆盖 {len(listed)} 个 / 实际 {len(actual_files)} 个，"
            f"含 _index.json={INDEX_NAME in in_dir_files}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))

        # 独立脚本的静态性质：语法、模块依赖、禁用引用。
        cli_text = (dir_path / CLI_NAME).read_text(encoding="utf-8")
        cli_compiles = _source_compiles(cli_text)
        checks.append(Check(
            "cli_entry_is_valid_python",
            cli_compiles,
            f"独立入口脚本源码可被 compile() 接受={cli_compiles}",
            f"{ARTIFACT_DIR}/{CLI_NAME}"))
        cli_imports = scan_module_imports(cli_text)
        cli_forbidden = scan_forbidden_references(cli_text)
        deps_ok = (not (set(cli_imports) - STDLIB_MODULES)
                   and not cli_forbidden)
        checks.append(Check(
            "entry_script_dependencies_stdlib_only",
            deps_ok,
            f"import={cli_imports}，非标准库="
            f"{sorted(set(cli_imports) - STDLIB_MODULES)}，"
            f"禁用引用={cli_forbidden}",
            f"{ARTIFACT_DIR}/{CLI_NAME}"))

        # CLI 真实运行 + 严格模式逐条抛错。
        checks.append(Check(
            "cli_self_check_returncode_zero",
            self.cli_returncode == 0
            and bool(self.cli_stdout_summary_ok()),
            f"验证器自检 rc={self.cli_returncode}",
            f"{ARTIFACT_DIR}/{SUMMARY_NAME}"))
        strict_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{STRICT_NAME}")
        strict_ok = (bool(strict_payload.get("all_raised"))
                     and int(strict_payload.get("raised_count", 0))
                     == len(self.input_payload.error_cases)
                     and self.strict_returncode == 0)
        checks.append(Check(
            "strict_mode_all_error_inputs_raise",
            strict_ok,
            f"错误样本 {len(self.input_payload.error_cases)} 条，"
            f"真实抛错 {strict_payload.get('raised_count', 0)} 条，"
            f"rc={self.strict_returncode}",
            f"{ARTIFACT_DIR}/{STRICT_NAME}"))

        # 逐条验证结果：条数、字段、检出率、漏检、误报。
        results = self.store.read_json(f"{ARTIFACT_DIR}/{RESULTS_JSON}")
        raw_records = list(results.get("records", []))
        rebuilt = [ValidationRecord.from_dict(r) for r in raw_records]
        n_expected = (len(self.input_payload.error_cases)
                      + len(self.input_payload.correct_cases))
        checks.append(Check(
            "results_record_count_matches_cases",
            len(raw_records) == n_expected,
            f"逐条结果 {len(raw_records)} 条 / 输入样本 {n_expected} 条",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        fields_ok = bool(raw_records) and all(
            bool(r.get("case_id")) and "passed" in r
            and "hit_rules" in r and "violations" in r and "detail" in r
            for r in raw_records)
        checks.append(Check(
            "every_result_has_full_fields",
            fields_ok,
            "每条记录含 case_id/通过或失败/命中规则/违规明细/详情",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        metrics = compute_detection_metrics(rebuilt)
        checks.append(Check(
            "error_detection_rate_is_one",
            abs(metrics.detection_rate - 1.0) <= 1e-12,
            f"错误检出率 {metrics.detection_rate:.6f}",
            ARTIFACT_DETECTION))
        checks.append(Check(
            "no_missed_errors",
            metrics.n_missed == 0,
            f"漏检 {metrics.n_missed} 条：{metrics.missed_ids}",
            ARTIFACT_DETECTION))
        checks.append(Check(
            "false_positive_rate_is_zero",
            abs(metrics.false_positive_rate) <= 1e-12,
            f"误报率 {metrics.false_positive_rate:.6f}",
            ARTIFACT_DETECTION))
        checks.append(Check(
            "no_false_positives",
            metrics.n_false_positive == 0,
            f"误报 {metrics.n_false_positive} 条："
            f"{metrics.false_positive_ids}",
            ARTIFACT_DETECTION))
        checks.append(Check(
            "known_errors_all_detected",
            bool(rebuilt) and all(not r.passed for r in rebuilt
                                  if r.expected == "error"),
            "已知错误样本全部被判失败（检出）",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))
        checks.append(Check(
            "known_correct_all_pass",
            bool(rebuilt) and all(r.passed for r in rebuilt
                                  if r.expected == "pass"),
            "已知正确样本全部通过（防一律报错）",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))

        # 多格式渲染：CSV / JSONL / Markdown 均可被标准解析器读回。
        try:
            csv_rows = list(csv.DictReader(StringIO(
                (dir_path / RESULTS_CSV).read_text(encoding="utf-8"))))
            csv_ok = len(csv_rows) == len(raw_records)
        except (OSError, csv.Error, ValueError):
            csv_rows = []
            csv_ok = False
        checks.append(Check(
            "csv_render_parseable",
            csv_ok,
            f"CSV 解析 {len(csv_rows)} 行 / 记录 {len(raw_records)} 条",
            f"{ARTIFACT_DIR}/{RESULTS_CSV}"))
        try:
            jsonl_rows = [json.loads(line) for line in
                          (dir_path / RESULTS_JSONL).read_text(
                              encoding="utf-8").splitlines() if line.strip()]
            jsonl_ok = len(jsonl_rows) == len(raw_records)
        except (OSError, ValueError):
            jsonl_rows = []
            jsonl_ok = False
        checks.append(Check(
            "jsonl_render_parseable",
            jsonl_ok,
            f"JSONL 解析 {len(jsonl_rows)} 行 / 记录 {len(raw_records)} 条",
            f"{ARTIFACT_DIR}/{RESULTS_JSONL}"))
        try:
            md_text = (dir_path / RESULTS_MD).read_text(encoding="utf-8")
            md_ok = all(str(r.get("case_id", "")) in md_text
                        for r in raw_records)
        except OSError:
            md_text = ""
            md_ok = False
        checks.append(Check(
            "markdown_render_contains_all_ids",
            bool(raw_records) and md_ok,
            "Markdown 渲染包含全部记录 id",
            f"{ARTIFACT_DIR}/{RESULTS_MD}"))

        # 版本指纹：规则 / 脚本 / 样本 / 结果四类 SHA-256 可复算。
        fp = self.store.read_json(f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}")
        code_hash = io.sha256_file(dir_path / CLI_NAME)
        cases_hash = io.sha256_file(dir_path / CASES_NAME)
        results_hash = io.sha256_file(dir_path / RESULTS_JSON)
        checks.append(Check(
            "version_fingerprint_cli_code_sha256_matches",
            fp.get("cli_code_sha256") == code_hash,
            "版本指纹登记的脚本 SHA-256 与真实文件一致",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))
        checks.append(Check(
            "version_fingerprint_cases_sha256_matches",
            fp.get("cases_sha256") == cases_hash,
            "版本指纹登记的样本集 SHA-256 与真实文件一致",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))
        checks.append(Check(
            "version_fingerprint_results_sha256_matches",
            fp.get("results_sha256") == results_hash,
            "版本指纹登记的逐条结果 SHA-256 与真实文件一致",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))
        checks.append(Check(
            "version_fingerprint_ruleset_sha256_matches",
            fp.get("ruleset_sha256") == expected_fp,
            "版本指纹登记的规则集 SHA-256 与内容指纹一致",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))

        # 确定性：两次独立运行逐条结果字节一致。
        det = self.determinism
        checks.append(Check(
            "determinism_rerun_byte_identical",
            bool(det.get("byte_identical"))
            and det.get("run1_sha256") == det.get("run2_sha256"),
            f"两次运行 SHA-256 一致={det.get('byte_identical', False)}",
            f"{ARTIFACT_DIR}/{RESULTS_JSON}"))

        # 物理分离：三目录文件哈希零交叉 + 无生成侧模块引用。
        sep = self.separation
        checks.append(Check(
            "physical_separation_no_shared_hashes",
            sep is not None and not sep.shared_with_baseline
            and not sep.shared_with_improved,
            f"与基线共享 {len(sep.shared_with_baseline) if sep else 'NA'} 个，"
            f"与改进实现共享 "
            f"{len(sep.shared_with_improved) if sep else 'NA'} 个哈希",
            ARTIFACT_SEPARATION))
        checks.append(Check(
            "physical_separation_no_forbidden_refs",
            sep is not None and not sep.forbidden_references
            and not sep.non_stdlib_imports,
            f"禁用引用={sep.forbidden_references if sep else 'NA'}，"
            f"非标准库依赖={sep.non_stdlib_imports if sep else 'NA'}",
            ARTIFACT_SEPARATION))
        checks.append(Check(
            "physical_separation_both_sides_present",
            sep is not None and sep.baseline_exists and sep.improved_exists
            and sep.baseline_file_count > 0 and sep.improved_file_count > 0,
            f"基线侧文件 {sep.baseline_file_count if sep else 'NA'} 个，"
            f"改进侧文件 {sep.improved_file_count if sep else 'NA'} 个",
            ARTIFACT_SEPARATION))

        # 数据血缘：输入记录与可选上游可用性如实登记。
        origins = self.ctx.data_origins
        origin_names = [str(o.get("name", "")) for o in origins]
        input_recorded = INPUT_NAME in origin_names
        upstream_ok = (not self.upstream_available) or any(
            n.startswith("upstream_") for n in origin_names)
        checks.append(Check(
            "data_lineage_includes_input_and_upstream",
            input_recorded and upstream_ok,
            f"血缘来源 {origin_names}，上游 027 可用="
            f"{self.upstream_available}",
            "_result.json"))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results)
            and len(self.selftest_results) >= 40,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def cli_stdout_summary_ok(self) -> bool:
        """自检运行的 stdout 摘要必须回报零漏检与零误报。"""
        summary = self.summary_payload
        return (int(summary.get("n_missed", -1)) == 0
                and int(summary.get("n_false_positive", -1)) == 0
                and bool(summary.get("passed")))

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step045


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 045 core_validator：独立验证器与物理分离校验")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        ctx = context_for(STEP_NUM, mode="selftest")
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

