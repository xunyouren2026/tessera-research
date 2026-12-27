# -*- coding: utf-8 -*-
"""步骤 042/100 · rule_correction（规则修正，重新生成结构化数据集 v2）。

规格（唯一来源：项目根 steps_data.py 的 num=42 条目，本模块不复制假规格）：
    职责  : 修正规则，重新生成
    输入  : 041（抽检报告；本实现同时读取显式录入的规则修订材料）
    输出  : 结构化数据集 v2 + 规则变更记录
    验收  : 修复前后错误率对比；变更可回溯到具体规则
    产物  : outputs/042_structured_v2/（目录型产物）

本模块做的是一件真实、有限、可复算的软件工作：把「一组带 schema 的解析规则、
一组固定评测样本、一组抽检错误案例、一组规则修订」变成
    1) 规则版本 v1 -> v2 的差异比对（纯标准库 LCS + unified diff，新增/删除/修改块）；
    2) 每条变更到「具体规则 ID + 触发它的错误案例 ID」的强绑定（覆盖率显式计算）；
    3) 在同一评测样本上分别用 v1/v2 规则集真实重跑解析器、计算错误率
       （分子/分母/点估计 + Wilson 置信区间）；
    4) 按错误类型分组的修复前后对比表（修复数/新增回归数/净改善，回归显式列出）；
    5) 规则版本指纹与 JSONL 变更日志哈希链；
    6) 目录型主产物（>=2 个真实文件 + _index.json 含 SHA-256）与多格式渲染。

所有错误计数、覆盖率、置信区间都由本文件内的算法对实际记录复算得到，
不在代码里写死任何方向名、文献、p 值、样本量、准确率或结论性文字。

它明确不做、也绝不伪装做的事：
    * 不替研究者「想出」规则；v1/v2 规则集、评测样本、错误案例、修订记录必须来自
      ``selftest_inputs/042_input.json``（自检）或 ``inputs/042_input.json``（真实），
      缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把「机器可检测错误减少」包装成研究判定；只报告可复算的前后差异。
    * 不隐藏回归：原本正确变错误的记录会被程序化检出、显式逐条列出，并接受
      验收断言复核；清单与重算不一致即抛异常拦截。
    * 不把合成自检材料冒充科研证据；自检产物携带 SYNTHETIC_SELFTEST 血缘标记。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外只用 Python 标准库。条件表达式词法/语法分析、
最长公共子序列、统一差异文本、数值内核（erf/正态分位数/Wilson 区间）、
解析器与检测器、绑定校验、哈希链、多格式渲染、确定性自测全部在本文件内联实现。
可直接单跑：

    python 042_rule_correction/s042_rule_correction.py --self-test
    python 042_rule_correction/s042_rule_correction.py --list-tests
    python 042_rule_correction/s042_rule_correction.py --selftest
    python -m research_agent run 042 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（042_rule_correction/），不是 Python 包。
# 加入项目根，使 `python 042_rule_correction/s042_rule_correction.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import (
    Check,
    EvidenceError as MissingInputError,
    Step,
    StepResult,
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 42
SLUG = "rule_correction"
INPUT_NAME = "%03d_input" % STEP_NUM

# 目录型主产物：spec_of(42).artifact_rel == "042_structured_v2"
ARTIFACT_DIR = "042_structured_v2"

# 目录内真实文件（多格式：json / jsonl / csv / md / txt）
F_RULES_V1 = ARTIFACT_DIR + "/rules_v1.json"
F_RULES_V2 = ARTIFACT_DIR + "/rules_v2.json"
F_V1_RECORDS = ARTIFACT_DIR + "/v1_records.json"
F_V2_RECORDS = ARTIFACT_DIR + "/v2_records.json"
F_RULE_CHANGES = ARTIFACT_DIR + "/rule_changes.json"
F_RULE_DIFF = ARTIFACT_DIR + "/rule_diff.txt"
F_COMP_JSON = ARTIFACT_DIR + "/error_rate_comparison.json"
F_COMP_MD = ARTIFACT_DIR + "/error_rate_comparison.md"
F_TABLE_CSV = ARTIFACT_DIR + "/comparison_table.csv"
F_REGRESSION = ARTIFACT_DIR + "/regression_list.json"
F_REGRESSION_MD = ARTIFACT_DIR + "/report_regression.md"
F_BINDING = ARTIFACT_DIR + "/binding_coverage.json"
F_CHANGE_LOG = ARTIFACT_DIR + "/change_log.jsonl"
F_REPORT = ARTIFACT_DIR + "/report.md"
F_INDEX = ARTIFACT_DIR + "/_index.json"

# 步骤级（outputs 根）产物
F_SELFTEST = "042_self_test.json"
F_VERIFICATION = "042_verification.json"

# 目录内被 _index.json 登记的全部真实文件（不含 _index.json 自身）
DIR_FILES = (
    F_RULES_V1, F_RULES_V2, F_V1_RECORDS, F_V2_RECORDS,
    F_RULE_CHANGES, F_RULE_DIFF, F_COMP_JSON, F_COMP_MD,
    F_TABLE_CSV, F_REGRESSION, F_REGRESSION_MD, F_BINDING, F_CHANGE_LOG, F_REPORT,
)

# 方法学默认参数（可被 ctx.config_value 覆盖）
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_RANGE_LOW = 0.0
DEFAULT_RANGE_HIGH = 1.0e9
DEFAULT_DIFF_CONTEXT = 3
DEFAULT_REQUIRED_FIELDS = ("id", "value", "unit", "doi")
DEFAULT_UPSTREAM_NUM = 41
GENESIS_HASH = "0" * 64

# 规则 schema 允许的动作集合（动作全部在本文件内联实现）
ALLOWED_ACTIONS = frozenset({
    "identity", "coerce_number", "normalize_unit", "reformat_doi",
    "strip", "append_suffix", "set_default",
})
ALLOWED_CHANGE_TYPES = frozenset({"added", "deleted", "modified"})
ALLOWED_VERSIONS = frozenset({"v1", "v2"})

# 单位同义词：键为原始写法（区分大小写），值为规范化写法。
# 检测器用「键的精确成员判断」识别未规范单位，避免把规范化后的值误判。
UNIT_SYNONYMS: dict[str, str] = {
    "mmol/l": "mmol/L",
    "mg/dl": "mg/dL",
    "mg / dl": "mg/dL",
    "kpa": "kPa",
    "u/l": "U/L",
}

# DOI 合法形态：前缀 10. + 4~9 位登记号 + / + 非空串，且无首尾空白。
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
# 条件表达式里的字符串/数字/标识符/运算符词法
_NUM_RE = re.compile(r"^\d+(?:\.\d+)?$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TWO_CHAR_OPS = ("==", "!=", "<=", ">=")
_SINGLE_CHAR_OPS = frozenset("<>()[],")


# ---------------------------------------------------------------------------
# 1. 领域异常（区分输入不合规与程序错误）
# ---------------------------------------------------------------------------


class RuleCorrectionError(ValueError):
    """规则修正流程的可预期错误基类。"""


class RuleDefinitionError(RuleCorrectionError):
    """规则定义非法：缺 ID、未知动作、非法版本或条件表达式语法错误。"""


class RecordSchemaError(RuleCorrectionError):
    """评测样本或输入材料不符合最小 schema。"""


class ExpressionError(RuleCorrectionError):
    """条件表达式词法/语法/求值失败。"""


class BindingIntegrityError(RuleCorrectionError):
    """变更未绑定到具体规则 ID 与错误案例 ID（悬空或未绑定）。"""


class RegressionIntegrityError(RuleCorrectionError):
    """回归清单与真实重算结果不一致（存在被隐藏的回归）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都有 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Rule:
    """规则 schema：ID / 条件表达式 / 动作 / 适用字段 / 版本 / 证据引用 / 参数。"""

    rule_id: str
    condition: str
    action: str
    applies_to: list[str] = field(default_factory=list)
    version: str = "v1"
    evidence_ref: str = ""
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "condition": self.condition,
            "action": self.action,
            "applies_to": list(self.applies_to),
            "version": self.version,
            "evidence_ref": self.evidence_ref,
            "params": dict(self.params),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Rule":
        rid = str(payload.get("rule_id", "")).strip()
        if not rid:
            raise RuleDefinitionError("规则缺少 rule_id")
        condition = str(payload.get("condition", "")).strip()
        if not condition:
            raise RuleDefinitionError("规则 %s 缺条件表达式" % rid)
        action = str(payload.get("action", "")).strip()
        if action not in ALLOWED_ACTIONS:
            raise RuleDefinitionError("规则 %s 动作非法: %r" % (rid, action))
        version = str(payload.get("version", "v1")).strip()
        if version not in ALLOWED_VERSIONS:
            raise RuleDefinitionError("规则 %s 版本非法: %r" % (rid, version))
        applies = payload.get("applies_to", [])
        if not isinstance(applies, (list, tuple)):
            applies = []
        params = payload.get("params", {})
        if not isinstance(params, dict):
            params = {}
        return cls(
            rule_id=rid,
            condition=condition,
            action=action,
            applies_to=[str(x) for x in applies],
            version=version,
            evidence_ref=str(payload.get("evidence_ref", "")),
            params=dict(params),
        )


@dataclass
class ErrorCase:
    """一条抽检错误案例：触发某条规则修订的具体证据。"""

    case_id: str
    record_id: str
    error_type: str
    rule_id: str
    observed: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "record_id": self.record_id,
            "error_type": self.error_type,
            "rule_id": self.rule_id,
            "observed": self.observed,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ErrorCase":
        cid = str(payload.get("case_id", "")).strip()
        if not cid:
            raise RecordSchemaError("错误案例缺 case_id")
        return cls(
            case_id=cid,
            record_id=str(payload.get("record_id", "")),
            error_type=str(payload.get("error_type", "")),
            rule_id=str(payload.get("rule_id", "")),
            observed=str(payload.get("observed", "")),
        )


@dataclass
class RuleRevision:
    """一条显式规则修订：必须绑定规则 ID 与触发它的错误案例 ID。"""

    revision_id: str
    rule_id: str
    change_type: str
    trigger_case_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "rule_id": self.rule_id,
            "change_type": self.change_type,
            "trigger_case_id": self.trigger_case_id,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleRevision":
        change = str(payload.get("change_type", "")).strip()
        if change not in ALLOWED_CHANGE_TYPES:
            raise RuleDefinitionError("修订变更类型非法: %r" % change)
        return cls(
            revision_id=str(payload.get("revision_id", "")),
            rule_id=str(payload.get("rule_id", "")).strip(),
            change_type=change,
            trigger_case_id=str(payload.get("trigger_case_id", "")).strip(),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class EvalSample:
    """一条固定评测样本：记录 ID + 原始字段（字符串/数值）。"""

    record_id: str
    fields: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"record_id": self.record_id, "fields": dict(self.fields)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalSample":
        rid = str(payload.get("record_id", "")).strip()
        if not rid:
            raise RecordSchemaError("评测样本缺 record_id")
        raw = payload.get("fields", {})
        if not isinstance(raw, dict):
            raise RecordSchemaError("评测样本 %s 的 fields 必须是对象" % rid)
        return cls(record_id=rid, fields=dict(raw))


@dataclass
class ParsedRecord:
    """解析器对一条样本的输出：规范化字段、命中的规则、检测出的错误类型集合。"""

    record_id: str
    fields: dict[str, Any] = field(default_factory=dict)
    applied_rules: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "fields": dict(self.fields),
            "applied_rules": list(self.applied_rules),
            "errors": list(self.errors),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedRecord":
        return cls(
            record_id=str(payload.get("record_id", "")),
            fields=dict(payload.get("fields", {})),
            applied_rules=[str(x) for x in payload.get("applied_rules", [])],
            errors=[str(x) for x in payload.get("errors", [])],
        )


@dataclass
class FieldChange:
    """一处字段级改动：绑定具体规则 ID 与触发它的错误案例 ID。"""

    field_name: str
    old_value: Any
    new_value: Any
    rule_id: str = ""
    case_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field_name,
            "old": self.old_value,
            "new": self.new_value,
            "rule_id": self.rule_id,
            "case_id": self.case_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FieldChange":
        return cls(
            field_name=str(payload.get("field", "")),
            old_value=payload.get("old"),
            new_value=payload.get("new"),
            rule_id=str(payload.get("rule_id", "")),
            case_id=str(payload.get("case_id", "")),
        )


@dataclass
class ErrorRateStat:
    """错误率统计：分子 / 分母 / 点估计 / 置信区间 / 置信水平 / 方法。"""

    numerator: int
    denominator: int
    point_estimate: float
    ci_lower: float
    ci_upper: float
    confidence_level: float
    method: str = "wilson"

    def to_dict(self) -> dict[str, Any]:
        return {
            "numerator": self.numerator,
            "denominator": self.denominator,
            "point_estimate": self.point_estimate,
            "ci_lower": self.ci_lower,
            "ci_upper": self.ci_upper,
            "confidence_level": self.confidence_level,
            "method": self.method,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ErrorRateStat":
        return cls(
            numerator=int(payload.get("numerator", 0)),
            denominator=int(payload.get("denominator", 0)),
            point_estimate=float(payload.get("point_estimate", 0.0)),
            ci_lower=float(payload.get("ci_lower", 0.0)),
            ci_upper=float(payload.get("ci_upper", 0.0)),
            confidence_level=float(payload.get("confidence_level", 0.95)),
            method=str(payload.get("method", "wilson")),
        )


@dataclass
class RegressionItem:
    """一条回归：v1 正确、v2 变错误的 (记录, 错误类型)。"""

    record_id: str
    error_type: str
    before_present: bool = False
    after_present: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "error_type": self.error_type,
            "before_present": bool(self.before_present),
            "after_present": bool(self.after_present),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RegressionItem":
        return cls(
            record_id=str(payload.get("record_id", "")),
            error_type=str(payload.get("error_type", "")),
            before_present=bool(payload.get("before_present", False)),
            after_present=bool(payload.get("after_present", True)),
        )


@dataclass
class DiffBlock:
    """规则差异块：新增/删除/修改，附规则 ID、前后规范行与触发案例 ID。"""

    rule_id: str
    change_type: str
    before_line: str = ""
    after_line: str = ""
    case_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "change_type": self.change_type,
            "before_line": self.before_line,
            "after_line": self.after_line,
            "case_id": self.case_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DiffBlock":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            change_type=str(payload.get("change_type", "")),
            before_line=str(payload.get("before_line", "")),
            after_line=str(payload.get("after_line", "")),
            case_id=str(payload.get("case_id", "")),
        )


# ---------------------------------------------------------------------------
# 3. 条件表达式：分词 / 递归下降解析 / 求值（不使用 eval）
# ---------------------------------------------------------------------------


def tokenize(expr: str) -> list[tuple[str, str]]:
    """把条件表达式切成 (kind, value) 序列；kind ∈ {num,str,ident,op,eof}。"""
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if ch in ("'", '"'):
            j = i + 1
            buf: list[str] = []
            while j < n and expr[j] != ch:
                buf.append(expr[j])
                j += 1
            if j >= n:
                raise ExpressionError("字符串字面量未闭合: %r" % expr)
            tokens.append(("str", "".join(buf)))
            i = j + 1
            continue
        if ch.isdigit():
            j = i
            while j < n and (expr[j].isdigit() or expr[j] == "."):
                j += 1
            tokens.append(("num", expr[i:j]))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (expr[j].isalnum() or expr[j] == "_"):
                j += 1
            tokens.append(("ident", expr[i:j]))
            i = j
            continue
        two = expr[i:i + 2]
        if two in _TWO_CHAR_OPS:
            tokens.append(("op", two))
            i += 2
            continue
        if ch in _SINGLE_CHAR_OPS:
            tokens.append(("op", ch))
            i += 1
            continue
        raise ExpressionError("无法识别的字符 %r（位置 %d）" % (ch, i))
    tokens.append(("eof", ""))
    return tokens


class _ExprParser:
    """小型递归下降解析器，优先级：OR < AND < NOT < 比较 < 原子。"""

    def __init__(self, tokens: Sequence[tuple[str, str]]) -> None:
        self.tokens = list(tokens)
        self.pos = 0

    def peek(self) -> tuple[str, str]:
        return self.tokens[self.pos]

    def take(self) -> tuple[str, str]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def accept_ident(self, word: str) -> bool:
        if self.peek() == ("ident", word):
            self.take()
            return True
        return False

    def accept_op(self, op: str) -> bool:
        if self.peek() == ("op", op):
            self.take()
            return True
        return False

    def parse(self) -> Any:
        node = self.parse_or()
        if self.peek()[0] != "eof":
            raise ExpressionError("表达式尾部有多余记号: %r" % (self.peek(),))
        return node

    def parse_or(self) -> Any:
        node = self.parse_and()
        while self.accept_ident("OR"):
            node = ("binop", "OR", node, self.parse_and())
        return node

    def parse_and(self) -> Any:
        node = self.parse_not()
        while self.accept_ident("AND"):
            node = ("binop", "AND", node, self.parse_not())
        return node

    def parse_not(self) -> Any:
        if self.accept_ident("NOT"):
            return ("unop", "NOT", self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self) -> Any:
        left = self.parse_primary()
        kind, value = self.peek()
        if kind == "op" and value in ("==", "!=", "<", ">", "<=", ">="):
            self.take()
            return ("binop", value, left, self.parse_primary())
        if self.accept_ident("in"):
            return ("binop", "in", left, self.parse_primary())
        return left

    def parse_primary(self) -> Any:
        kind, value = self.take()
        if kind == "num":
            return ("lit", float(value) if "." in value else int(value))
        if kind == "str":
            return ("lit", value)
        if kind == "ident":
            if value == "true":
                return ("lit", True)
            if value == "false":
                return ("lit", False)
            if self.peek() == ("op", "("):
                self.take()
                args: list[Any] = []
                if self.peek() != ("op", ")"):
                    args.append(self.parse_or())
                    while self.accept_op(","):
                        args.append(self.parse_or())
                if not self.accept_op(")"):
                    raise ExpressionError("函数调用缺右括号: %s" % value)
                return ("call", value, args)
            return ("var", value)
        if kind == "op" and value == "(":
            node = self.parse_or()
            if not self.accept_op(")"):
                raise ExpressionError("括号未闭合")
            return node
        if kind == "op" and value == "[":
            items: list[Any] = []
            if self.peek() != ("op", "]"):
                items.append(self.parse_or())
                while self.accept_op(","):
                    items.append(self.parse_or())
            if not self.accept_op("]"):
                raise ExpressionError("列表未闭合")
            return ("list", items)
        raise ExpressionError("意外记号 %r: %r" % (kind, value))


def doi_ok(value: Any) -> bool:
    """DOI 是否为合法形态（供检测器与表达式函数共用）。"""
    text = str(value)
    return DOI_RE.fullmatch(text) is not None and text == text.strip()


def is_synonym(value: Any) -> bool:
    """字段值是否为未规范的单位同义词（精确键匹配）。"""
    return isinstance(value, str) and value in UNIT_SYNONYMS


def _call_function(name: str, args: Sequence[Any], ctx: Mapping[str, Any]) -> Any:
    """受白名单约束的内置函数，禁止任意代码执行。"""
    first = args[0] if args else None
    if name == "is_str":
        return isinstance(first, str)
    if name == "is_num":
        return isinstance(first, (int, float)) and not isinstance(first, bool)
    if name == "is_blank":
        return first is None or (isinstance(first, str) and first.strip() == "")
    if name == "has_space":
        return isinstance(first, str) and first != first.strip()
    if name == "matches":
        pattern = str(args[1]) if len(args) > 1 else ""
        return re.search(pattern, str(first)) is not None
    if name == "doi_ok":
        return doi_ok(first)
    if name == "is_synonym":
        return is_synonym(first)
    if name == "lower":
        return str(first).lower()
    if name == "upper":
        return str(first).upper()
    if name == "length":
        return len(str(first))
    if name == "abs":
        try:
            return abs(float(first))
        except (TypeError, ValueError):
            return 0.0
    raise ExpressionError("未知函数: %s" % name)


def _truthy(value: Any) -> bool:
    """表达式真值：None/空串/0/False 为假，其余按 Python 语义。"""
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != "" and value.strip().lower() != "false"
    return bool(value)


def _as_number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _eval_ast(node: Any, ctx: Mapping[str, Any]) -> Any:
    kind = node[0]
    if kind == "lit":
        return node[1]
    if kind == "var":
        return ctx.get(node[1])
    if kind == "list":
        return [_eval_ast(x, ctx) for x in node[1]]
    if kind == "call":
        args = [_eval_ast(a, ctx) for a in node[2]]
        return _call_function(node[1], args, ctx)
    if kind == "unop":
        return not _truthy(_eval_ast(node[2], ctx))
    if kind == "binop":
        op = node[1]
        left = _eval_ast(node[2], ctx)
        right = _eval_ast(node[3], ctx)
        if op == "AND":
            return _truthy(left) and _truthy(right)
        if op == "OR":
            return _truthy(left) or _truthy(right)
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if op == "in":
            if isinstance(right, (list, tuple, set, frozenset, str)):
                return left in right
            return False
        ln = _as_number(left)
        rn = _as_number(right)
        if ln is not None and rn is not None:
            a, b = ln, rn
        else:
            a, b = str(left), str(right)
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        raise ExpressionError("未知二元运算: %s" % op)
    raise ExpressionError("未知 AST 节点: %r" % (kind,))


def eval_condition(expr: str, ctx: Mapping[str, Any]) -> bool:
    """对条件表达式做词法->语法->求值，返回布尔判定。"""
    parser = _ExprParser(tokenize(expr))
    ast = parser.parse()
    return bool(_truthy(_eval_ast(ast, ctx)))


def validate_rule_expression(rule: Rule) -> None:
    """装载期校验条件表达式可解析（用一个安全上下文试解析，不求值副作用）。"""
    try:
        _ExprParser(tokenize(rule.condition)).parse()
    except ExpressionError as exc:
        raise RuleDefinitionError(
            "规则 %s 条件表达式非法: %s" % (rule.rule_id, exc)
        ) from exc


# ---------------------------------------------------------------------------
# 4. 数值内核：erf / 正态 CDF / 逆正态（二分） / Wilson 区间
# ---------------------------------------------------------------------------


def erf(x: float) -> float:
    """Abramowitz & Stegun 7.1.26 误差函数逼近（最大绝对误差约 1.5e-7）。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(z: float) -> float:
    """标准正态累积分布函数。"""
    return 0.5 * (1.0 + erf(z / math.sqrt(2.0)))


def chi2_sf_1df(x: float) -> float:
    """自由度 1 的卡方生存函数：2*(1 - Phi(sqrt(x)))。"""
    if x <= 0:
        return 1.0
    return 2.0 * (1.0 - normal_cdf(math.sqrt(x)))


def inv_normal_cdf(p: float, *, lo: float = -8.0, hi: float = 8.0,
                   iterations: int = 200) -> float:
    """逆正态 CDF：对单调的 normal_cdf 做二分求根（纯标准库、确定性）。"""
    if not 0.0 < p < 1.0:
        raise ValueError("p 必须位于 (0,1)")
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        if normal_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def wilson_interval(numerator: int, denominator: int,
                    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL
                    ) -> tuple[float, float]:
    """二项比例的 Wilson score 置信区间（点估计的置信区间）。"""
    n = int(denominator)
    if n <= 0:
        return (0.0, 0.0)
    k = min(max(int(numerator), 0), n)
    z = inv_normal_cdf(1.0 - (1.0 - confidence_level) / 2.0)
    p = k / float(n)
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def error_rate_stat(numerator: int, denominator: int,
                    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL
                    ) -> ErrorRateStat:
    """把「错误记录数 / 评测样本数」变成带 Wilson 区间的统计对象。"""
    n = int(denominator)
    point = (int(numerator) / float(n)) if n > 0 else 0.0
    lo, hi = wilson_interval(int(numerator), n, confidence_level)
    return ErrorRateStat(
        numerator=int(numerator),
        denominator=n,
        point_estimate=point,
        ci_lower=lo,
        ci_upper=hi,
        confidence_level=confidence_level,
        method="wilson",
    )


# ---------------------------------------------------------------------------
# 5. 差异比对：LCS / 编辑距离 / 统一差异文本 / 新增删除修改块
# ---------------------------------------------------------------------------


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（插入/删除/替换），动态规划纯标准库实现。"""
    m, n = len(left), len(right)
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        for j in range(1, n + 1):
            cost = 0 if left[i - 1] == right[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[n]


def lcs_table(a: Sequence[Any], b: Sequence[Any]) -> list[list[int]]:
    """最长公共子序列 DP 表（从右下向左上填）。"""
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            if a[i] == b[j]:
                dp[i][j] = dp[i + 1][j + 1] + 1
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])
    return dp


def lcs_length(a: Sequence[Any], b: Sequence[Any]) -> int:
    """最长公共子序列长度。"""
    return lcs_table(a, b)[0][0]


def lcs_matches(a: Sequence[Any], b: Sequence[Any]) -> list[tuple[int, int]]:
    """回溯 DP 表，得到一组 (a_index, b_index) 的最长公共子序列匹配。"""
    dp = lcs_table(a, b)
    i = j = 0
    m, n = len(a), len(b)
    matches: list[tuple[int, int]] = []
    while i < m and j < n:
        if a[i] == b[j]:
            matches.append((i, j))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return matches


def diff_opcodes(a: Sequence[Any], b: Sequence[Any]
                 ) -> list[tuple[str, int, int, int, int]]:
    """由 LCS 匹配导出 (tag, i1, i2, j1, j2)：equal 或 replace（含前/后导空隙）。"""
    matches = lcs_matches(a, b)
    opcodes: list[tuple[str, int, int, int, int]] = []
    i = j = 0
    for mi, mj in matches:
        if i < mi or j < mj:
            opcodes.append(("replace", i, mi, j, mj))
        opcodes.append(("equal", mi, mi + 1, mj, mj + 1))
        i, j = mi + 1, mj + 1
    if i < len(a) or j < len(b):
        opcodes.append(("replace", i, len(a), j, len(b)))
    return opcodes


def unified_diff_text(a: Sequence[str], b: Sequence[str], *,
                      fromfile: str = "v1", tofile: str = "v2",
                      context: int = DEFAULT_DIFF_CONTEXT) -> str:
    """纯标准库实现的 unified diff 文本（---/+++/@@/空格/-/+ 行）。"""
    opcodes = diff_opcodes(a, b)
    pieces: list[tuple[str, int, int, int, int]] = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal" and (i2 - i1) > 2 * context:
            pieces.append(("equal", i1, i1 + context, j1, j1 + context))
            pieces.append(("break", 0, 0, 0, 0))
            pieces.append(("equal", i2 - context, i2, j2 - context, j2))
        else:
            pieces.append((tag, i1, i2, j1, j2))
    hunks: list[list[tuple[str, int, int, int, int]]] = []
    cur: list[tuple[str, int, int, int, int]] = []
    for piece in pieces:
        if piece[0] == "break":
            if cur:
                hunks.append(cur)
                cur = []
        else:
            cur.append(piece)
    if cur:
        hunks.append(cur)
    hunks = [h for h in hunks if any(x[0] != "equal" for x in h)]
    out: list[str] = ["--- " + fromfile, "+++ " + tofile]
    for hunk in hunks:
        i_start = hunk[0][1]
        j_start = hunk[0][3]
        a_len = sum(x[2] - x[1] for x in hunk)
        b_len = sum(x[4] - x[3] for x in hunk)
        out.append("@@ -%d,%d +%d,%d @@" % (i_start + 1, a_len,
                                            j_start + 1, b_len))
        for tag, i1, i2, j1, j2 in hunk:
            if tag == "equal":
                for k in range(i1, i2):
                    out.append(" " + str(a[k]))
            else:
                for k in range(i1, i2):
                    out.append("-" + str(a[k]))
                for k in range(j1, j2):
                    out.append("+" + str(b[k]))
    return "\n".join(out) + "\n"


def apply_unified_diff(a: Sequence[str], text: str) -> list[str]:
    """把 unified diff 文本作用回 a，用于验证差异文本可往返重建 b。"""
    lines = text.splitlines()
    out: list[str] = []
    ai = 0
    idx = 0
    while idx < len(lines) and not lines[idx].startswith("@@"):
        idx += 1
    while idx < len(lines):
        header = lines[idx]
        idx += 1
        m = re.match(r"@@ -(\d+)", header)
        if m is None:
            continue
        a_start = max(int(m.group(1)) - 1, ai)
        out.extend(a[ai:a_start])
        ai = a_start
        while idx < len(lines) and not lines[idx].startswith("@@"):
            line = lines[idx]
            idx += 1
            if line.startswith(" "):
                out.append(line[1:])
                ai += 1
            elif line.startswith("-"):
                ai += 1
            elif line.startswith("+"):
                out.append(line[1:])
    out.extend(a[ai:])
    return out


def rule_line(rule: Rule) -> str:
    """把一条规则序列化为可比对、可哈希的规范单行文本。"""
    fields = "|".join(rule.applies_to)
    params = io.dumps_json(rule.params, pretty=False)
    return "|".join([
        rule.rule_id, rule.version, rule.condition, rule.action,
        fields, rule.evidence_ref, params,
    ])


def canonical_rule_lines(rules: Sequence[Rule]) -> list[str]:
    """按 rule_id 排序后的规范行列表，作为 LCS/unified diff 的输入。"""
    return [rule_line(r) for r in sorted(rules, key=lambda r: r.rule_id)]


def rule_version_fingerprint(rules: Sequence[Rule]) -> str:
    """规则版本指纹：规范行集合的 SHA-256（排序后确定性）。"""
    return io.sha256_obj({
        "count": len(rules),
        "lines": canonical_rule_lines(rules),
    })


def change_blocks(rules_v1: Sequence[Rule], rules_v2: Sequence[Rule]
                  ) -> list[tuple[str, str, str, str]]:
    """按 rule_id 对齐，导出 (change_type, rule_id, before_line, after_line)。"""
    m1 = {r.rule_id: rule_line(r) for r in rules_v1}
    m2 = {r.rule_id: rule_line(r) for r in rules_v2}
    blocks: list[tuple[str, str, str, str]] = []
    for rid in sorted(set(m1) | set(m2)):
        if rid in m1 and rid not in m2:
            blocks.append(("deleted", rid, m1[rid], ""))
        elif rid not in m1 and rid in m2:
            blocks.append(("added", rid, "", m2[rid]))
        elif m1[rid] != m2[rid]:
            blocks.append(("modified", rid, m1[rid], m2[rid]))
    return blocks


# ---------------------------------------------------------------------------
# 6. 解析器 / 检测器：在同一评测样本上真实重跑并计数错误
# ---------------------------------------------------------------------------


def apply_action(action: str, value: Any, params: Mapping[str, Any],
                 ctx: Mapping[str, Any]) -> tuple[Any, bool]:
    """对单个字段值执行一条动作，返回 (新值, 是否改变)。"""
    if action == "identity":
        return value, False
    if action == "coerce_number":
        if isinstance(value, str):
            text = value.strip().replace(",", "")
            try:
                return float(text), value != float(text)
            except ValueError:
                return value, False
        return value, False
    if action == "normalize_unit":
        if isinstance(value, str) and value in UNIT_SYNONYMS:
            target = UNIT_SYNONYMS[value]
            return target, target != value
        return value, False
    if action == "reformat_doi":
        text = str(value).strip()
        if text.lower().startswith("doi:"):
            text = text[4:].strip()
        return text, text != str(value)
    if action == "strip":
        if isinstance(value, str) and value != value.strip():
            return value.strip(), True
        return value, False
    if action == "append_suffix":
        suffix = str(params.get("suffix", ""))
        return str(value) + suffix, True
    if action == "set_default":
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return params.get("value", ""), True
        return value, False
    raise RuleDefinitionError("未知动作: %r" % action)


def parse_record(record_id: str, fields: Mapping[str, Any],
                 rules: Sequence[Rule]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """按规则集顺序对一条记录逐字段求值条件、执行动作，返回 (字段, 改动明细)。"""
    out: dict[str, Any] = dict(fields)
    changes: list[dict[str, Any]] = []
    for rule in rules:
        targets = list(rule.applies_to) if rule.applies_to else list(out.keys())
        for field_name in targets:
            if field_name not in out:
                continue
            ctx = {
                "field": field_name,
                "value": out[field_name],
                "record_id": record_id,
                "record": dict(out),
            }
            if not eval_condition(rule.condition, ctx):
                continue
            old = out[field_name]
            new_value, changed = apply_action(rule.action, old, rule.params, ctx)
            if changed:
                out[field_name] = new_value
                changes.append({
                    "record_id": record_id,
                    "field": field_name,
                    "old": old,
                    "new": new_value,
                    "rule_id": rule.rule_id,
                })
    return out, changes


def detect_errors(fields: Mapping[str, Any], required_fields: Sequence[str],
                  range_low: float, range_high: float) -> list[str]:
    """对规范化后的字段做确定性校验，返回排序后的错误类型集合。"""
    errors: set[str] = set()
    for name in required_fields:
        value = fields.get(name)
        if value is None or (isinstance(value, str) and value.strip() == ""):
            errors.add("missing_field")
    for name, value in fields.items():
        if isinstance(value, str) and value != value.strip():
            errors.add("whitespace")
    unit = fields.get("unit")
    if isinstance(unit, str) and unit in UNIT_SYNONYMS:
        errors.add("unit_case")
    doi = fields.get("doi")
    if isinstance(doi, str) and doi.strip() and not doi_ok(doi):
        errors.add("doi_bad")
    value = fields.get("value")
    if isinstance(value, bool):
        errors.add("type_mismatch")
    elif isinstance(value, (int, float)):
        num = float(value)
        if not (range_low <= num <= range_high):
            errors.add("out_of_range")
    elif isinstance(value, str) and value.strip():
        text = value.strip().replace(",", "")
        try:
            float(text)
            errors.add("value_as_string")
        except ValueError:
            errors.add("type_mismatch")
    return sorted(errors)


def evaluate(samples: Sequence[EvalSample], rules: Sequence[Rule],
             config: Mapping[str, Any]
             ) -> tuple[list[ParsedRecord], list[dict[str, Any]]]:
    """在一组固定样本上重跑解析器 + 检测器；返回逐记录结果与全部字段改动。"""
    required = list(config["required_fields"])
    low = float(config["range_low"])
    high = float(config["range_high"])
    parsed: list[ParsedRecord] = []
    all_changes: list[dict[str, Any]] = []
    for sample in samples:
        out_fields, changes = parse_record(sample.record_id, sample.fields, rules)
        errs = detect_errors(out_fields, required, low, high)
        applied = sorted(set(c["rule_id"] for c in changes))
        parsed.append(ParsedRecord(sample.record_id, out_fields, applied, errs))
        all_changes.extend(changes)
    return parsed, all_changes


def error_record_count(parsed: Sequence[ParsedRecord]) -> int:
    """错误记录数（记录级分子）：检出任意错误类型即计 1。"""
    return sum(1 for p in parsed if p.errors)


def _error_maps(v1: Sequence[ParsedRecord], v2: Sequence[ParsedRecord]
                ) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    m1 = {p.record_id: set(p.errors) for p in v1}
    m2 = {p.record_id: set(p.errors) for p in v2}
    return m1, m2


def compute_regressions(v1: Sequence[ParsedRecord], v2: Sequence[ParsedRecord]
                        ) -> list[RegressionItem]:
    """回归检测：原本正确（v1 无该错误）变错误（v2 有）即一条回归。"""
    m1, m2 = _error_maps(v1, v2)
    items: list[RegressionItem] = []
    for rid in sorted(m1):
        for error_type in sorted(m2.get(rid, set()) - m1.get(rid, set())):
            items.append(RegressionItem(rid, error_type, False, True))
    return items


def compute_fixed(v1: Sequence[ParsedRecord], v2: Sequence[ParsedRecord]
                  ) -> list[RegressionItem]:
    """修复项：v1 有、v2 无的错误类型。"""
    m1, m2 = _error_maps(v1, v2)
    items: list[RegressionItem] = []
    for rid in sorted(m1):
        for error_type in sorted(m1.get(rid, set()) - m2.get(rid, set())):
            items.append(RegressionItem(rid, error_type, True, False))
    return items


def comparison_table(v1: Sequence[ParsedRecord], v2: Sequence[ParsedRecord]
                     ) -> list[dict[str, Any]]:
    """按错误类型分组：修复前/后记录数、修复数、新增回归数、净改善。"""
    m1, m2 = _error_maps(v1, v2)
    types = sorted({t for m in (m1, m2) for s in m.values() for t in s})
    rows: list[dict[str, Any]] = []
    for error_type in types:
        before = sum(1 for p in v1 if error_type in p.errors)
        after = sum(1 for p in v2 if error_type in p.errors)
        fixed = sum(1 for rid in m1
                    if error_type in m1[rid] and error_type not in m2.get(rid, set()))
        regression = sum(1 for rid in m1
                         if error_type not in m1[rid] and error_type in m2.get(rid, set()))
        rows.append({
            "error_type": error_type,
            "before_count": before,
            "after_count": after,
            "fixed_count": fixed,
            "regression_count": regression,
            "net_improvement": fixed - regression,
        })
    return rows


# ---------------------------------------------------------------------------
# 7. 变更绑定 / 覆盖率 / 回归完整性
# ---------------------------------------------------------------------------


def validate_bindings(revisions: Sequence[RuleRevision],
                      rules_v1: Sequence[Rule], rules_v2: Sequence[Rule],
                      error_cases: Sequence[ErrorCase]) -> dict[str, Any]:
    """逐条校验修订绑定到存在的规则 ID 与触发它的错误案例 ID。"""
    v1_ids = {r.rule_id for r in rules_v1}
    v2_ids = {r.rule_id for r in rules_v2}
    cases = {c.case_id: c for c in error_cases}
    bound = 0
    bound_cases: set[str] = set()
    problems: list[str] = []
    for rev in revisions:
        ok = True
        rid = rev.rule_id
        cid = rev.trigger_case_id
        if not rid:
            problems.append("%s: 规则 ID 为空" % rev.revision_id)
            ok = False
        if rev.change_type in ("added", "modified") and rid not in v2_ids:
            problems.append("%s: 规则 %s 不在 v2（悬空）" % (rev.revision_id, rid))
            ok = False
        if rev.change_type == "deleted" and rid not in v1_ids:
            problems.append("%s: 规则 %s 不在 v1（悬空）" % (rev.revision_id, rid))
            ok = False
        if not cid:
            problems.append("%s: 未绑定错误案例 ID" % rev.revision_id)
            ok = False
        elif cid not in cases:
            problems.append("%s: 错误案例 %s 不存在（悬空）" % (rev.revision_id, cid))
            ok = False
        elif cases[cid].rule_id != rid:
            problems.append("%s: 案例 %s 指向规则 %s，与 %s 不一致"
                            % (rev.revision_id, cid, cases[cid].rule_id, rid))
            ok = False
        if ok:
            bound += 1
            bound_cases.add(cid)
    total = len(revisions)
    case_total = len(cases)
    return {
        "total_revisions": total,
        "bound_revisions": bound,
        "revision_coverage": (bound / total) if total else 1.0,
        "case_total": case_total,
        "case_bound": len(bound_cases),
        "case_coverage": (len(bound_cases) / case_total) if case_total else 1.0,
        "problems": problems,
        "valid": (bound == total and not problems),
    }


def rule_to_case_map(revisions: Sequence[RuleRevision]
                     ) -> dict[str, str]:
    """由合法修订导出 rule_id -> case_id（供字段改动与差异块绑定）。"""
    return {r.rule_id: r.trigger_case_id for r in revisions
            if r.rule_id and r.trigger_case_id}


def bind_field_changes(raw_changes: Sequence[Mapping[str, Any]],
                       rule_to_case: Mapping[str, str]
                       ) -> tuple[list[FieldChange], dict[str, Any]]:
    """把字段改动绑定规则 ID 与案例 ID，并显式计算绑定覆盖率。"""
    items: list[FieldChange] = []
    bound = 0
    for change in raw_changes:
        rid = str(change.get("rule_id", ""))
        cid = rule_to_case.get(rid, "")
        items.append(FieldChange(
            field_name=str(change.get("field", "")),
            old_value=change.get("old"),
            new_value=change.get("new"),
            rule_id=rid,
            case_id=cid,
        ))
        if rid and cid:
            bound += 1
    total = len(items)
    return items, {
        "field_change_total": total,
        "field_change_bound": bound,
        "field_change_coverage": (bound / total) if total else 1.0,
    }


def bind_diff_blocks(blocks: Sequence[tuple[str, str, str, str]],
                     rule_to_case: Mapping[str, str]
                     ) -> tuple[list[DiffBlock], dict[str, Any]]:
    """把差异块绑定触发案例 ID，并显式计算块绑定覆盖率。"""
    items = [DiffBlock(rid, change, before, after, rule_to_case.get(rid, ""))
             for change, rid, before, after in blocks]
    bound = sum(1 for b in items if b.rule_id and b.case_id)
    total = len(items)
    return items, {
        "diff_block_total": total,
        "diff_block_bound": bound,
        "diff_block_coverage": (bound / total) if total else 1.0,
    }


def screen_regressions(v1: Sequence[ParsedRecord], v2: Sequence[ParsedRecord],
                       listed: Sequence[RegressionItem]) -> dict[str, Any]:
    """程序化拦截：清单必须与真实重算的回归集合逐条一致，不得隐藏。"""
    computed = compute_regressions(v1, v2)
    key = lambda r: (r.record_id, r.error_type, r.before_present, r.after_present)
    computed_keys = sorted(key(r) for r in computed)
    listed_keys = sorted(key(r) for r in listed)
    if computed_keys != listed_keys:
        raise RegressionIntegrityError(
            "回归清单与重算不一致：重算 %d 条，清单 %d 条"
            % (len(computed_keys), len(listed_keys))
        )
    for item in listed:
        if item.before_present or not item.after_present:
            raise RegressionIntegrityError("回归项状态非法（非 v1 正确 v2 错误）")
    return {
        "computed_count": len(computed_keys),
        "listed_count": len(listed_keys),
        "all_regressions_consistent": True,
    }


# ---------------------------------------------------------------------------
# 8. 规则版本指纹 / JSONL 变更日志哈希链
# ---------------------------------------------------------------------------


def build_change_log(blocks: Sequence[DiffBlock], fp_v1: str, fp_v2: str,
                     genesis: str = GENESIS_HASH) -> list[dict[str, Any]]:
    """构造哈希链：每条 hash = SHA-256(prev_hash + '|' + 规范化记录体)。"""
    records: list[dict[str, Any]] = []
    prev = genesis
    for index, block in enumerate(blocks, 1):
        body = {
            "seq": index,
            "rule_id": block.rule_id,
            "case_id": block.case_id,
            "change_type": block.change_type,
            "version_fingerprint_before": fp_v1,
            "version_fingerprint_after": fp_v2,
        }
        digest = io.sha256_bytes(
            (prev + "|" + io.dumps_json(body, pretty=False)).encode("utf-8")
        )
        record = dict(body)
        record["prev_hash"] = prev
        record["hash"] = digest
        records.append(record)
        prev = digest
    return records


def verify_hash_chain(records: Sequence[Mapping[str, Any]],
                      genesis: str = GENESIS_HASH) -> bool:
    """重算并逐条比对哈希链；任何篡改都会返回 False。"""
    prev = genesis
    for record in records:
        body = {k: v for k, v in record.items()
                if k not in ("hash", "prev_hash")}
        expected = io.sha256_bytes(
            (prev + "|" + io.dumps_json(body, pretty=False)).encode("utf-8")
        )
        if record.get("prev_hash") != prev or record.get("hash") != expected:
            return False
        prev = expected
    return True


# ---------------------------------------------------------------------------
# 9. 输入装载（含可选上游 041 的血缘记录）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取并严格校验本步输入；缺材料由框架抛 EvidenceError 阻塞。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, dict):
        raise MissingInputError("%s 顶层必须是对象" % INPUT_NAME)
    samples_raw = data.get("evaluation_samples")
    if not isinstance(samples_raw, list) or not samples_raw:
        raise RecordSchemaError("evaluation_samples 必须是非空列表")
    samples = [EvalSample.from_dict(s) for s in samples_raw]
    for key in ("rules_v1", "rules_v2", "rule_revisions", "error_cases"):
        if not isinstance(data.get(key), list) or not data.get(key):
            raise RecordSchemaError("%s 必须是非空列表" % key)
    rules_v1 = [Rule.from_dict(r) for r in data["rules_v1"]]
    rules_v2 = [Rule.from_dict(r) for r in data["rules_v2"]]
    revisions = [RuleRevision.from_dict(r) for r in data["rule_revisions"]]
    cases = [ErrorCase.from_dict(c) for c in data["error_cases"]]
    for rule in rules_v1 + rules_v2:
        validate_rule_expression(rule)
    ids = [s.record_id for s in samples]
    if len(set(ids)) != len(ids):
        raise RecordSchemaError("评测样本 record_id 必须唯一")
    raw_config = data.get("config", {})
    if not isinstance(raw_config, dict):
        raw_config = {}
    config = {
        "confidence_level": float(ctx.config_value(
            "confidence_level", raw_config.get("confidence_level", DEFAULT_CONFIDENCE_LEVEL))),
        "range_low": float(ctx.config_value(
            "range_low", raw_config.get("range_low", DEFAULT_RANGE_LOW))),
        "range_high": float(ctx.config_value(
            "range_high", raw_config.get("range_high", DEFAULT_RANGE_HIGH))),
        "diff_context": int(ctx.config_value(
            "diff_context", raw_config.get("diff_context", DEFAULT_DIFF_CONTEXT))),
        "required_fields": tuple(data.get("required_fields", DEFAULT_REQUIRED_FIELDS)),
    }
    return {
        "samples": samples,
        "rules_v1": rules_v1,
        "rules_v2": rules_v2,
        "revisions": revisions,
        "error_cases": cases,
        "config": config,
    }


def probe_upstream(ctx: Any) -> dict[str, Any]:
    """可选读上游 041 抽检产物：存在则纳入血缘，缺失不作失败、如实记录。"""
    try:
        view = ctx.upstream(DEFAULT_UPSTREAM_NUM, optional=True)
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": "probe_error:" + type(exc).__name__}
    if view is None:
        return {"available": False, "reason": "upstream_041_absent"}
    try:
        files = view.files()
        return {
            "available": True,
            "file_count": len(files),
            "names": sorted(p.name for p in files),
        }
    except Exception as exc:  # noqa: BLE001
        return {"available": True, "reason": "listing_error:" + type(exc).__name__}


# ---------------------------------------------------------------------------
# 10. 多格式渲染（JSON / JSONL / CSV / Markdown / TXT / 目录索引）
# ---------------------------------------------------------------------------


def render_rules(rules: Sequence[Rule], version: str) -> dict[str, Any]:
    """规则快照：对象列表 + 规范行 + 版本指纹。"""
    return {
        "version": version,
        "rule_count": len(rules),
        "rules": [r.to_dict() for r in rules],
        "canonical_lines": canonical_rule_lines(rules),
        "version_fingerprint": rule_version_fingerprint(rules),
    }


def render_records(parsed: Sequence[ParsedRecord], version: str) -> dict[str, Any]:
    """解析器重跑结果快照。"""
    return {
        "version": version,
        "record_count": len(parsed),
        "error_record_count": error_record_count(parsed),
        "records": [p.to_dict() for p in parsed],
    }


def render_comparison(before: ErrorRateStat, after: ErrorRateStat,
                      table: Sequence[Mapping[str, Any]],
                      regressions: Sequence[RegressionItem],
                      fixed: Sequence[RegressionItem],
                      record_before: int, record_after: int) -> dict[str, Any]:
    """修复前后错误率对比（分子/分母/点估计/区间 + 分组表 + 回归计数）。"""
    return {
        "before": before.to_dict(),
        "after": after.to_dict(),
        "error_record_before": record_before,
        "error_record_after": record_after,
        "record_level_improvement": record_before - record_after,
        "point_estimate_drop": before.point_estimate - after.point_estimate,
        "grouped_by_error_type": [dict(row) for row in table],
        "fixed_event_count": len(fixed),
        "regression_event_count": len(regressions),
        "label_level_net_improvement": (
            sum(int(r["fixed_count"]) for r in table)
            - sum(int(r["regression_count"]) for r in table)
        ),
        "note": "前后错误率由相同检测器对同一评测样本的实际记录计数得到；"
                "置信区间为 Wilson score 区间；回归单独列出，不并入修复数抵消。",
    }


def render_comparison_md(comparison: Mapping[str, Any]) -> str:
    """把对比结果渲染成 Markdown（总体表 + 分组表 + 回归清单）。"""
    before = comparison["before"]
    after = comparison["after"]
    lines: list[str] = [
        "# 042 修复前后错误率对比",
        "",
        "口径：在同一评测样本上分别用 v1 / v2 规则集重跑解析器与检测器；"
        "错误记录数含任意错误类型即计 1。",
        "",
        "## 1. 总体错误率",
        "",
        io.markdown_table(
            ["版本", "分子(错误记录)", "分母(样本)", "点估计", "CI 下界",
             "CI 上界", "置信水平", "方法"],
            [
                ["v1(修复前)", before["numerator"], before["denominator"],
                 "%.6f" % before["point_estimate"], "%.6f" % before["ci_lower"],
                 "%.6f" % before["ci_upper"], before["confidence_level"],
                 before["method"]],
                ["v2(修复后)", after["numerator"], after["denominator"],
                 "%.6f" % after["point_estimate"], "%.6f" % after["ci_lower"],
                 "%.6f" % after["ci_upper"], after["confidence_level"],
                 after["method"]],
            ],
        ),
        "点估计下降：%.6f；记录级净改善：%d 条。"
        % (comparison["point_estimate_drop"],
           comparison["record_level_improvement"]),
        "",
        "## 2. 按错误类型分组（修复数 / 新增回归数 / 净改善）",
        "",
        io.markdown_table(
            ["错误类型", "修复前记录数", "修复后记录数", "修复数",
             "新增回归数", "净改善"],
            [[r["error_type"], r["before_count"], r["after_count"],
              r["fixed_count"], r["regression_count"], r["net_improvement"]]
             for r in comparison["grouped_by_error_type"]],
        ),
        "标签级净改善：%d（= 修复事件 %d - 回归事件 %d）；回归不隐藏、不抵消。"
        % (comparison["label_level_net_improvement"],
           comparison["fixed_event_count"],
           comparison["regression_event_count"]),
        "",
    ]
    return "\n".join(lines)


def render_regression_md(regressions: Sequence[RegressionItem]) -> str:
    """回归清单 Markdown（显式逐条列出）。"""
    lines = ["# 042 回归清单（原本正确变错误）", ""]
    if not regressions:
        lines.append("本次未检测到回归。")
    else:
        lines.append(io.markdown_table(
            ["记录 ID", "错误类型", "v1 是否存在", "v2 是否存在"],
            [[r.record_id, r.error_type, "是" if r.before_present else "否",
              "是" if r.after_present else "否"] for r in regressions],
        ))
        lines.append("共 %d 条，逐条显式列出，不并入修复数抵消。" % len(regressions))
    return "\n".join(lines) + "\n"


def render_report(spec: Any, comparison: Mapping[str, Any],
                  binding: Mapping[str, Any],
                  field_cov: Mapping[str, Any],
                  block_cov: Mapping[str, Any],
                  fp_v1: str, fp_v2: str,
                  regressions: Sequence[RegressionItem],
                  upstream: Mapping[str, Any],
                  index_files: Sequence[str]) -> str:
    """综合报告：规格、前后对比、绑定覆盖率、指纹、回归、血缘、文件清单。"""
    before = comparison["before"]
    after = comparison["after"]
    lines: list[str] = [
        "# 步骤 042 · 规则修正与结构化数据集 v2 · 实现报告",
        "",
        "> 内容全部由本次真实执行的计算结果渲染；不手写研究判定。",
        "",
        "## 1. 步骤规格（来源 steps_data.py / SKILL.md）",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["步骤", "%d/100" % STEP_NUM],
             ["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["验收标准", spec.acceptance],
             ["主产物", spec.artifact]],
        ),
        "验收标准原文：%s" % spec.acceptance,
        "",
        "## 2. 修复前后错误率（同一样本重跑解析器）",
        "",
        io.markdown_table(
            ["指标", "修复前 v1", "修复后 v2"],
            [["评测样本数(分母)", before["denominator"], after["denominator"]],
             ["错误记录数(分子)", before["numerator"], after["numerator"]],
             ["错误率点估计", "%.6f" % before["point_estimate"],
              "%.6f" % after["point_estimate"]],
             ["Wilson CI 下界", "%.6f" % before["ci_lower"],
              "%.6f" % after["ci_lower"]],
             ["Wilson CI 上界", "%.6f" % before["ci_upper"],
              "%.6f" % after["ci_upper"]]],
        ),
        "记录级净改善 %d 条；点估计下降 %.6f。"
        % (comparison["record_level_improvement"],
           comparison["point_estimate_drop"]),
        "",
        "## 3. 按错误类型分组对比",
        "",
        io.markdown_table(
            ["错误类型", "修复前", "修复后", "修复数", "新增回归数", "净改善"],
            [[r["error_type"], r["before_count"], r["after_count"],
              r["fixed_count"], r["regression_count"], r["net_improvement"]]
             for r in comparison["grouped_by_error_type"]],
        ),
        "",
        "## 4. 变更可回溯（绑定覆盖率，分子/分母/比值）",
        "",
        io.markdown_table(
            ["覆盖率类型", "分子", "分母", "比值"],
            [["修订绑定", binding["bound_revisions"], binding["total_revisions"],
              "%.6f" % binding["revision_coverage"]],
             ["错误案例覆盖", binding["case_bound"], binding["case_total"],
              "%.6f" % binding["case_coverage"]],
             ["字段改动绑定", field_cov["field_change_bound"],
              field_cov["field_change_total"],
              "%.6f" % field_cov["field_change_coverage"]],
             ["差异块绑定", block_cov["diff_block_bound"],
              block_cov["diff_block_total"],
              "%.6f" % block_cov["diff_block_coverage"]]],
        ),
        "绑定校验问题数：%d。" % len(binding["problems"]),
        "",
        "## 5. 规则版本指纹",
        "",
        io.markdown_table(
            ["版本", "SHA-256 指纹"],
            [["v1", fp_v1], ["v2", fp_v2]],
        ),
        "",
        "## 6. 回归检测（显式列出，程序化拦截）",
        "",
    ]
    if regressions:
        lines.append(io.markdown_table(
            ["记录 ID", "错误类型"],
            [[r.record_id, r.error_type] for r in regressions],
        ))
        lines.append("共 %d 条回归，已逐条显式列出，未并入修复数抵消。"
                     % len(regressions))
    else:
        lines.append("本次未检测到回归。")
    lines.extend([
        "",
        "## 7. 数据血缘与上游",
        "",
        "可选上游 %d 可用：%s；细节：%s"
        % (DEFAULT_UPSTREAM_NUM, upstream.get("available"),
           io.dumps_json(upstream, pretty=False)),
        "",
        "## 8. 目录型产物文件清单",
        "",
        io.markdown_table(["文件"], [[name] for name in index_files]),
        "",
        "## 9. 口径说明",
        "",
        "- 自检（selftest）模式使用 selftest_inputs/ 中标注 SYNTHETIC 的材料，"
        "其产物不是科研结论，仅用于验证代码路径真实可执行。",
        "- 真实（real）模式要求 inputs/ 中由研究者录入材料；缺输入时步骤被阻塞。",
        "- 程序只把可机检错误的计数差异透明报告，回归如实列出，不代替人工判定。",
        "",
    ])
    return "\n".join(lines)


def build_index(store: Any) -> dict[str, Any]:
    """目录型产物 _index.json：登记每个真实文件的 SHA-256 与字节数。"""
    records: list[dict[str, Any]] = []
    for rel in DIR_FILES:
        path = store.resolve(rel)
        if path.is_file():
            records.append({
                "file": rel.split("/")[-1],
                "path": rel,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
    return {
        "artifact": ARTIFACT_DIR,
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "file_count": len(records),
        "files": records,
    }


def comparison_csv_rows(table: Sequence[Mapping[str, Any]]
                        ) -> list[dict[str, Any]]:
    """CSV 行（字段固定，可被 csv.DictReader 读回）。"""
    return [
        {
            "error_type": r["error_type"],
            "before_count": r["before_count"],
            "after_count": r["after_count"],
            "fixed_count": r["fixed_count"],
            "regression_count": r["regression_count"],
            "net_improvement": r["net_improvement"],
        }
        for r in table
    ]


# ---------------------------------------------------------------------------
# 11. 内嵌自测（>=40 用例，含已知参考值 / 往返一致 / 篡改检测）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个确定性用例；数值比较支持容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试，覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_is_dir",
                       spec_of(STEP_NUM).artifact.strip().endswith("/"), True))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))

    # --- 已知参考值：编辑距离 / LCS ---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("lcs_classic",
                       lcs_length(list("ABCBDAB"), list("BDCABA")), 4))
    cases.append(_case("lcs_lines",
                       lcs_length(["a", "b", "c"], ["a", "x", "c"]), 2))

    # --- 已知参考值：数值内核 ---
    cases.append(_case("normal_cdf_196",
                       normal_cdf(1.96), 0.9750021, tolerance=1e-5))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-6))
    cases.append(_case("inv_normal_975",
                       inv_normal_cdf(0.975), 1.959964, tolerance=1e-4))
    cases.append(_case("chi2_sf_1df",
                       chi2_sf_1df(3.84146), 0.05, tolerance=1e-4))
    lo5, hi5 = wilson_interval(5, 10, 0.95)
    cases.append(_case("wilson_contains_point", lo5 <= 0.5 <= hi5, True))
    cases.append(_case("wilson_bounds_unit", 0.0 <= lo5 and hi5 <= 1.0, True))
    lo0, _ = wilson_interval(0, 10, 0.95)
    cases.append(_case("wilson_zero_lower", lo0, 0.0, tolerance=1e-12))
    _, hi10 = wilson_interval(10, 10, 0.95)
    cases.append(_case("wilson_full_upper", hi10, 1.0, tolerance=1e-12))

    # --- 条件表达式：词法 / 语法 / 求值 ---
    cases.append(_case("cond_and_true",
                       eval_condition("field == 'value' AND is_str(value)",
                                      {"field": "value", "value": "12.5"}), True))
    cases.append(_case("cond_and_false",
                       eval_condition("field == 'value' AND is_str(value)",
                                      {"field": "unit", "value": "12.5"}), False))
    cases.append(_case("cond_not",
                       eval_condition("NOT doi_ok(value)",
                                      {"value": " DOI:10.1000/a "}), True))
    cases.append(_case("cond_in_list",
                       eval_condition("value in ['a', 'b']", {"value": "a"}), True))
    cases.append(_case("cond_in_list_false",
                       eval_condition("value in ['a', 'b']", {"value": "z"}), False))
    cases.append(_case("cond_or_and_precedence",
                       eval_condition("true OR false AND false", {}), True))
    cases.append(_case("cond_parentheses",
                       eval_condition("(true OR false) AND NOT false", {}), True))
    cases.append(_case("cond_numeric_compare",
                       eval_condition("2 < 3 AND 3 >= 3", {}), True))
    cases.append(_case("cond_record_id",
                       eval_condition("field == 'value' AND record_id == 'REC-0008'",
                                      {"field": "value", "record_id": "REC-0008"}), True))
    cases.append(_case("cond_matches",
                       eval_condition("matches(value, '^[0-9]+')",
                                      {"value": "10.1000/a"}), True))
    cases.append(_case("cond_matches_false",
                       eval_condition("matches(value, '^[A-Z]+')",
                                      {"value": "10.1000/a"}), False))
    bad_expr = False
    try:
        eval_condition("field ===", {"field": "x"})
    except ExpressionError:
        bad_expr = True
    cases.append(_case("malformed_expression_rejected", bad_expr, True))

    # --- 动作函数 ---
    cases.append(_case("action_coerce",
                       apply_action("coerce_number", "12.5", {}, {}), (12.5, True)))
    cases.append(_case("action_coerce_bad",
                       apply_action("coerce_number", "oops", {}, {}), ("oops", False)))
    cases.append(_case("action_normalize_unit",
                       apply_action("normalize_unit", "mmol/l", {}, {}),
                       ("mmol/L", True)))
    cases.append(_case("action_normalize_unit_noop",
                       apply_action("normalize_unit", "kPa", {}, {}), ("kPa", False)))
    cases.append(_case("action_strip",
                       apply_action("strip", " x ", {}, {}), ("x", True)))
    cases.append(_case("action_reformat_doi",
                       apply_action("reformat_doi", " DOI:10.1000/a ", {}, {}),
                       ("10.1000/a", True)))
    cases.append(_case("action_append_suffix",
                       apply_action("append_suffix", 9.9, {"suffix": "_x"}, {}),
                       ("9.9_x", True)))
    cases.append(_case("action_identity",
                       apply_action("identity", "v", {}, {}), ("v", False)))

    # --- 检测器 ---
    clean = {"id": "R", "value": 1.0, "unit": "kg", "doi": "10.1000/a"}
    cases.append(_case("detect_clean", detect_errors(
        clean, DEFAULT_REQUIRED_FIELDS, DEFAULT_RANGE_LOW, DEFAULT_RANGE_HIGH), []))
    dirty = {"id": " R ", "value": "3.14", "unit": "mmol/l", "doi": " DOI:10.1/a "}
    cases.append(_case("detect_dirty_set", detect_errors(
        dirty, DEFAULT_REQUIRED_FIELDS, DEFAULT_RANGE_LOW, DEFAULT_RANGE_HIGH),
        ["doi_bad", "unit_case", "value_as_string", "whitespace"]))
    cases.append(_case("detect_missing", detect_errors(
        {"id": "x", "value": 1, "unit": "kg"},
        DEFAULT_REQUIRED_FIELDS, DEFAULT_RANGE_LOW, DEFAULT_RANGE_HIGH),
        ["missing_field"]))
    cases.append(_case("detect_type_mismatch", detect_errors(
        {"id": "x", "value": "9.9_x", "unit": "kg", "doi": "10.1000/a"},
        DEFAULT_REQUIRED_FIELDS, DEFAULT_RANGE_LOW, DEFAULT_RANGE_HIGH),
        ["type_mismatch"]))
    cases.append(_case("detect_out_of_range", detect_errors(
        {"id": "x", "value": -5, "unit": "kg", "doi": "10.1000/a"},
        DEFAULT_REQUIRED_FIELDS, DEFAULT_RANGE_LOW, DEFAULT_RANGE_HIGH),
        ["out_of_range"]))

    # --- 解析器（真实重跑一段规则集） ---
    r_coerce = Rule("R1", "field == 'value' AND is_str(value)",
                    "coerce_number", ["value"], "v2", "EC1", {})
    r_unit = Rule("R2", "field == 'unit' AND is_synonym(value)",
                  "normalize_unit", ["unit"], "v2", "EC2", {})
    fields, changes = parse_record("S1", dirty, [r_coerce, r_unit])
    cases.append(_case("parser_value_coerced", fields["value"], 3.14))
    cases.append(_case("parser_unit_normalized", fields["unit"], "mmol/L"))
    cases.append(_case("parser_change_count", len(changes), 2))
    cases.append(_case("parser_change_rule_ids",
                       [c["rule_id"] for c in changes], ["R1", "R2"]))

    # --- 错误率统计 ---
    stat = error_rate_stat(6, 8, 0.95)
    cases.append(_case("error_rate_numerator", stat.numerator, 6))
    cases.append(_case("error_rate_denominator", stat.denominator, 8))
    cases.append(_case("error_rate_point", stat.point_estimate, 0.75, tolerance=1e-12))
    cases.append(_case("error_rate_ci_contains",
                       stat.ci_lower <= 0.75 <= stat.ci_upper, True))

    # --- 统一差异文本：结构 + 往返重建 ---
    a_lines = ["A", "B", "C"]
    b_lines = ["A", "X", "C"]
    diff_text = unified_diff_text(a_lines, b_lines, context=3)
    cases.append(_case("unified_diff_header",
                       diff_text.startswith("--- v1\n+++ v2\n"), True))
    cases.append(_case("unified_diff_hunk", "@@" in diff_text, True))
    cases.append(_case("unified_diff_minus_plus",
                       "-B" in diff_text and "+X" in diff_text, True))
    cases.append(_case("unified_diff_roundtrip",
                       apply_unified_diff(a_lines, diff_text), b_lines))
    op = diff_opcodes(a_lines, b_lines)
    cases.append(_case("diff_opcodes_has_equal",
                       any(x[0] == "equal" for x in op), True))

    # --- 差异块（按 ID 对齐） ---
    v1_rules = [
        Rule("R-A", "field == 'x'", "identity", [], "v1", "c", {}),
        Rule("R-B", "field == 'x'", "identity", [], "v1", "c", {}),
    ]
    v2_rules = [
        Rule("R-A", "field == 'y'", "strip", [], "v2", "c", {}),
        Rule("R-C", "field == 'x'", "identity", [], "v2", "c", {}),
    ]
    blocks = change_blocks(v1_rules, v2_rules)
    kinds = {rid: change for change, rid, _, _ in blocks}
    cases.append(_case("diff_block_modified", kinds.get("R-A"), "modified"))
    cases.append(_case("diff_block_deleted", kinds.get("R-B"), "deleted"))
    cases.append(_case("diff_block_added", kinds.get("R-C"), "added"))
    cases.append(_case("diff_block_count", len(blocks), 3))

    # --- 指纹稳定与变更检测 ---
    fp1 = rule_version_fingerprint(v1_rules)
    fp1_again = rule_version_fingerprint(list(reversed(v1_rules)))
    fp2 = rule_version_fingerprint(v2_rules)
    cases.append(_case("fingerprint_order_independent", fp1, fp1_again))
    cases.append(_case("fingerprint_changes", fp1 != fp2, True))
    cases.append(_case("fingerprint_hex_len", len(fp1), 64))

    # --- 哈希链：验证与篡改检测 ---
    sample_blocks = [
        DiffBlock("R-A", "modified", "l1", "l2", "EC1"),
        DiffBlock("R-C", "added", "", "l3", "EC2"),
    ]
    log = build_change_log(sample_blocks, "fp1", "fp2")
    cases.append(_case("hash_chain_len", len(log), 2))
    cases.append(_case("hash_chain_valid", verify_hash_chain(log), True))
    tampered = [dict(x) for x in log]
    tampered[1]["rule_id"] = "R-Z"
    cases.append(_case("hash_chain_tamper_detected",
                       verify_hash_chain(tampered), False))
    cases.append(_case("hash_chain_genesis",
                       log[0]["prev_hash"], GENESIS_HASH))

    # --- 绑定校验：全合法 + 悬空检测 ---
    revs = [
        RuleRevision("RV1", "R-A", "modified", "EC1", "d"),
        RuleRevision("RV2", "R-C", "added", "EC2", "d"),
    ]
    ecs = [
        ErrorCase("EC1", "S1", "unit_case", "R-A", "x"),
        ErrorCase("EC2", "S2", "doi_bad", "R-C", "y"),
    ]
    good = validate_bindings(revs, v1_rules, v2_rules, ecs)
    cases.append(_case("binding_valid", good["valid"], True))
    cases.append(_case("binding_coverage", good["revision_coverage"], 1.0))
    cases.append(_case("binding_case_coverage", good["case_coverage"], 1.0))
    dangling = validate_bindings(
        [RuleRevision("RV3", "R-MISSING", "added", "EC1", "d")],
        v1_rules, v2_rules, ecs)
    cases.append(_case("binding_dangling_rejected", dangling["valid"], False))
    unbound = validate_bindings(
        [RuleRevision("RV4", "R-A", "modified", "", "d")],
        v1_rules, v2_rules, ecs)
    cases.append(_case("binding_unbound_rejected", unbound["valid"], False))

    # --- 字段改动绑定覆盖率 ---
    raw_changes = [
        {"record_id": "S1", "field": "unit", "old": "mmol/l",
         "new": "mmol/L", "rule_id": "R-A"},
        {"record_id": "S1", "field": "value", "old": "1",
         "new": 1.0, "rule_id": "R-UNKNOWN"},
    ]
    fchanges, fcov = bind_field_changes(raw_changes, {"R-A": "EC1"})
    cases.append(_case("field_change_count", len(fchanges), 2))
    cases.append(_case("field_change_bound", fcov["field_change_bound"], 1))
    cases.append(_case("field_change_coverage",
                       fcov["field_change_coverage"], 0.5, tolerance=1e-12))
    bbound, bcov = bind_diff_blocks(blocks, {"R-A": "EC1", "R-B": "EC6", "R-C": "EC2"})
    cases.append(_case("diff_block_coverage", bcov["diff_block_coverage"], 1.0))

    # --- 回归检测 / 对比表（构造小样本） ---
    pv1 = [
        ParsedRecord("S1", {}, [], ["unit_case", "value_as_string"]),
        ParsedRecord("S2", {}, [], []),
        ParsedRecord("S3", {}, [], ["doi_bad"]),
    ]
    pv2 = [
        ParsedRecord("S1", {}, [], []),
        ParsedRecord("S2", {}, [], ["type_mismatch"]),
        ParsedRecord("S3", {}, [], []),
    ]
    regs = compute_regressions(pv1, pv2)
    cases.append(_case("regression_count", len(regs), 1))
    cases.append(_case("regression_record", regs[0].record_id, "S2"))
    cases.append(_case("regression_type", regs[0].error_type, "type_mismatch"))
    fixed_items = compute_fixed(pv1, pv2)
    cases.append(_case("fixed_event_count", len(fixed_items), 3))
    tbl = comparison_table(pv1, pv2)
    row_map = {r["error_type"]: r for r in tbl}
    cases.append(_case("table_regression_row",
                       row_map["type_mismatch"]["regression_count"], 1))
    cases.append(_case("table_fixed_row",
                       row_map["unit_case"]["fixed_count"], 1))
    cases.append(_case("table_net_consistent",
                       all(r["net_improvement"]
                           == r["fixed_count"] - r["regression_count"]
                           for r in tbl), True))
    screen = screen_regressions(pv1, pv2, regs)
    cases.append(_case("regression_screen_ok",
                       screen["all_regressions_consistent"], True))
    hidden = False
    try:
        screen_regressions(pv1, pv2, [])
    except RegressionIntegrityError:
        hidden = True
    cases.append(_case("regression_hidden_intercepted", hidden, True))

    # --- dataclass JSON 往返一致 ---
    models = [
        Rule("R-Z", "field == 'x'", "strip", ["id"], "v2", "EC", {"k": 1}),
        ErrorCase("EC-Z", "S", "unit_case", "R-Z", "o"),
        RuleRevision("RV-Z", "R-Z", "added", "EC-Z", "d"),
        EvalSample("S-Z", {"id": "S-Z", "value": 1}),
        ParsedRecord("S-Z", {"id": 1}, ["R-Z"], ["unit_case"]),
        FieldChange("id", " a ", "a", "R-Z", "EC-Z"),
        ErrorRateStat(3, 8, 0.375, 0.1, 0.7, 0.95, "wilson"),
        RegressionItem("S-Z", "type_mismatch", False, True),
        DiffBlock("R-Z", "modified", "l1", "l2", "EC-Z"),
    ]
    roundtrips = [
        (type(m).__name__, m, type(m).from_dict(m.to_dict()).to_dict())
        for m in models
    ]
    cases.append(_case("dataclass_roundtrip_count", len(roundtrips), 9))
    cases.append(_case("dataclass_roundtrip_all",
                       all(orig.to_dict() == back
                           for _, orig, back in roundtrips), True))

    # --- 端到端：同一批样本 v1 / v2 重跑，错误率下降且回归被检出 ---
    cfg = {
        "required_fields": list(DEFAULT_REQUIRED_FIELDS),
        "range_low": DEFAULT_RANGE_LOW,
        "range_high": DEFAULT_RANGE_HIGH,
    }
    e_samples = [
        EvalSample("E1", {"id": "E1", "value": "12.5", "unit": "mmol/l",
                          "doi": "10.1000/a1"}),
        EvalSample("E2", {"id": "E2", "value": 9.9, "unit": "kg",
                          "doi": "10.1000/a2"}),
    ]
    e_v1 = [Rule("I1", "field == 'nothing'", "identity", [], "v1", "c", {})]
    e_v2 = [
        Rule("C1", "field == 'value' AND is_str(value)",
             "coerce_number", ["value"], "v2", "c", {}),
        Rule("C2", "field == 'unit' AND is_synonym(value)",
             "normalize_unit", ["unit"], "v2", "c", {}),
        Rule("X1", "field == 'value' AND record_id == 'E2'",
             "append_suffix", ["value"], "v2", "c", {"suffix": "_x"}),
    ]
    ep1, _ = evaluate(e_samples, e_v1, cfg)
    ep2, _ = evaluate(e_samples, e_v2, cfg)
    cases.append(_case("pipeline_before_errors", error_record_count(ep1), 1))
    cases.append(_case("pipeline_after_errors", error_record_count(ep2), 1))
    cases.append(_case("pipeline_value_fixed", ep2[0].fields["value"], 12.5))
    cases.append(_case("pipeline_regression_type", ep2[1].errors,
                       ["type_mismatch"]))
    cases.append(_case("pipeline_regression_listed",
                       len(compute_regressions(ep1, ep2)), 1))
    return cases


# ---------------------------------------------------------------------------
# 12. Step 实现：装载 -> 真实计算 -> 写目录型产物 -> 验收断言
# ---------------------------------------------------------------------------


class Step042(Step):
    """步骤 042：规则修正、v2 重生成、错误率对比与变更回溯。"""

    SPEC_NUM = 42
    requires_human = False
    description = ("按显式规则修订重生成 v2；用 LCS/unified diff 比对规则版本，"
                   "把每处变更绑定到规则 ID 与错误案例 ID，在同一评测样本上重跑解析器"
                   "计算修复前后错误率与 Wilson 区间，显式检出并列出回归，"
                   "产出目录型结构化产物、哈希链变更日志与多格式渲染。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self._analysis: dict[str, Any] = {}

    def run(self) -> StepResult:
        ctx = self.ctx
        ctx.event("load_input", name=INPUT_NAME)
        loaded = load_input(ctx)
        samples = loaded["samples"]
        rules_v1 = loaded["rules_v1"]
        rules_v2 = loaded["rules_v2"]
        revisions = loaded["revisions"]
        error_cases = loaded["error_cases"]
        config = loaded["config"]

        upstream = probe_upstream(ctx)

        # 规则版本指纹与差异比对
        fp_v1 = rule_version_fingerprint(rules_v1)
        fp_v2 = rule_version_fingerprint(rules_v2)
        lines_v1 = canonical_rule_lines(rules_v1)
        lines_v2 = canonical_rule_lines(rules_v2)
        diff_text = unified_diff_text(lines_v1, lines_v2,
                                      context=config["diff_context"])
        blocks = change_blocks(rules_v1, rules_v2)

        # 绑定校验：悬空或未绑定即判不合格（程序化拦截）
        binding = validate_bindings(revisions, rules_v1, rules_v2, error_cases)
        if not binding["valid"]:
            raise BindingIntegrityError(
                "变更绑定不合格：%s" % "; ".join(binding["problems"][:5])
            )
        rule_to_case = rule_to_case_map(revisions)
        diff_block_items, block_cov = bind_diff_blocks(blocks, rule_to_case)
        if block_cov["diff_block_bound"] != block_cov["diff_block_total"]:
            raise BindingIntegrityError("存在差异块未绑定到触发错误案例 ID")

        # 在同一评测样本上真实重跑解析器（v1 修复前 / v2 修复后）
        v1_parsed, _ = evaluate(samples, rules_v1, config)
        v2_parsed, raw_changes = evaluate(samples, rules_v2, config)
        field_changes, field_cov = bind_field_changes(raw_changes, rule_to_case)
        if field_cov["field_change_bound"] != field_cov["field_change_total"]:
            raise BindingIntegrityError("存在字段改动未绑定到具体规则与错误案例")

        # 错误率（分子/分母/点估计 + Wilson 置信区间）
        n = len(samples)
        k1 = error_record_count(v1_parsed)
        k2 = error_record_count(v2_parsed)
        before_stat = error_rate_stat(k1, n, config["confidence_level"])
        after_stat = error_rate_stat(k2, n, config["confidence_level"])

        # 分组对比表 / 回归 / 修复项；回归程序化拦截（不得隐藏）
        table = comparison_table(v1_parsed, v2_parsed)
        regressions = compute_regressions(v1_parsed, v2_parsed)
        fixed = compute_fixed(v1_parsed, v2_parsed)
        regression_screen = screen_regressions(v1_parsed, v2_parsed, regressions)

        comparison = render_comparison(
            before_stat, after_stat, table, regressions, fixed, k1, k2)

        # 变更日志哈希链
        change_log = build_change_log(diff_block_items, fp_v1, fp_v2)
        if not verify_hash_chain(change_log):
            raise RuleCorrectionError("变更日志哈希链自校验失败")

        spec = spec_of(STEP_NUM)
        store = self.store
        written: list[Path] = []

        written.append(store.write_json(F_RULES_V1, render_rules(rules_v1, "v1")))
        written.append(store.write_json(F_RULES_V2, render_rules(rules_v2, "v2")))
        written.append(store.write_json(F_V1_RECORDS,
                                        render_records(v1_parsed, "v1")))
        written.append(store.write_json(F_V2_RECORDS,
                                        render_records(v2_parsed, "v2")))

        changes_payload = {
            "rule_count_v1": len(rules_v1),
            "rule_count_v2": len(rules_v2),
            "version_fingerprint_v1": fp_v1,
            "version_fingerprint_v2": fp_v2,
            "diff_block_binding": block_cov,
            "diff_blocks": [b.to_dict() for b in diff_block_items],
            "revisions": [r.to_dict() for r in revisions],
            "error_cases": [c.to_dict() for c in error_cases],
            "unified_diff": diff_text,
        }
        written.append(store.write_json(F_RULE_CHANGES, changes_payload))
        written.append(store.write_text(F_RULE_DIFF, diff_text))
        written.append(store.write_json(F_COMP_JSON, comparison))
        written.append(store.write_text(F_COMP_MD,
                                        render_comparison_md(comparison)))
        written.append(store.write_csv(
            F_TABLE_CSV, comparison_csv_rows(table),
            fieldnames=["error_type", "before_count", "after_count",
                        "fixed_count", "regression_count", "net_improvement"]))
        regression_payload = {
            "regression_count": len(regressions),
            "items": [r.to_dict() for r in regressions],
            "fixed_event_count": len(fixed),
            "screen": regression_screen,
            "note": "原本正确变错误即回归；全部逐条显式列出，不并入修复数抵消。",
        }
        written.append(store.write_json(F_REGRESSION, regression_payload))
        written.append(store.write_text(F_REGRESSION_MD,
                                        render_regression_md(regressions)))

        binding_payload = {
            "validation": binding,
            "field_change_binding": field_cov,
            "diff_block_binding": block_cov,
            "rule_to_case": dict(rule_to_case),
            "field_changes": [c.to_dict() for c in field_changes],
        }
        written.append(store.write_json(F_BINDING, binding_payload))
        written.append(store.write_jsonl(F_CHANGE_LOG, change_log))

        index_names = [rel.split("/")[-1] for rel in DIR_FILES]
        report_text = render_report(
            spec, comparison, binding, field_cov, block_cov,
            fp_v1, fp_v2, regressions, upstream, index_names)
        written.append(store.write_text(F_REPORT, report_text))

        # _index.json 最后写，登记此前所有目录内文件的 SHA-256
        index_payload = build_index(store)
        written.append(store.write_json(F_INDEX, index_payload))

        # 步骤级自检/核验记录
        selftest_cases = self_test()
        written.append(store.write_json(F_SELFTEST, {
            "total": len(selftest_cases),
            "passed": sum(1 for c in selftest_cases if c["passed"]),
            "cases": selftest_cases,
        }))
        written.append(store.write_json(F_VERIFICATION, {
            "step": STEP_NUM,
            "mode": ctx.mode,
            "upstream_041": upstream,
            "version_fingerprint_v1": fp_v1,
            "version_fingerprint_v2": fp_v2,
            "regression_count": len(regressions),
            "hash_chain_length": len(change_log),
            "index_file_count": index_payload["file_count"],
            "data_origins": ctx.data_origins,
        }))

        self._analysis = {
            "n": n, "k1": k1, "k2": k2,
            "before": before_stat, "after": after_stat,
            "table": table, "regressions": regressions,
            "binding": binding, "field_cov": field_cov,
            "block_cov": block_cov, "fp_v1": fp_v1, "fp_v2": fp_v2,
            "regression_screen": regression_screen,
        }

        artifacts = [str(p.relative_to(store.base)).replace("\\", "/")
                     for p in written]
        return ctx.result(
            artifacts=artifacts,
            metrics={
                "sample_count": n,
                "rule_count_v1": len(rules_v1),
                "rule_count_v2": len(rules_v2),
                "error_record_before": k1,
                "error_record_after": k2,
                "error_rate_before": before_stat.point_estimate,
                "error_rate_after": after_stat.point_estimate,
                "point_estimate_drop": before_stat.point_estimate
                                       - after_stat.point_estimate,
                "record_level_improvement": k1 - k2,
                "fixed_event_count": len(fixed),
                "regression_event_count": len(regressions),
                "regressions_listed": len(regressions),
                "revision_binding_coverage": binding["revision_coverage"],
                "field_change_coverage": field_cov["field_change_coverage"],
                "diff_block_coverage": block_cov["diff_block_coverage"],
                "version_fingerprint_v1": fp_v1,
                "version_fingerprint_v2": fp_v2,
                "hash_chain_length": len(change_log),
                "index_file_count": index_payload["file_count"],
                "upstream_041_available": bool(upstream.get("available")),
                "self_test_passed": sum(1 for c in selftest_cases if c["passed"]),
                "self_test_total": len(selftest_cases),
            },
            note=("修复前后错误率在同一评测样本上由相同检测器重算；"
                  "变更绑定覆盖率与回归清单均经程序化校验。"),
        )

    def _checks(self) -> list[Check]:
        """基于产物内容与真实复算的验收断言（全部非恒真）。"""
        checks: list[Check] = []
        store = self.store
        try:
            v1_payload = store.read_json(F_V1_RECORDS)
            v2_payload = store.read_json(F_V2_RECORDS)
            comp = store.read_json(F_COMP_JSON)
            rules1 = store.read_json(F_RULES_V1)
            rules2 = store.read_json(F_RULES_V2)
            changes_payload = store.read_json(F_RULE_CHANGES)
            binding_payload = store.read_json(F_BINDING)
            regression_payload = store.read_json(F_REGRESSION)
            index_payload = store.read_json(F_INDEX)
            selftest_payload = store.read_json(F_SELFTEST)
            report_text = store.read_text(F_REPORT)
            diff_text = store.read_text(F_RULE_DIFF)
            change_log = io.read_jsonl(store.resolve(F_CHANGE_LOG))
            csv_rows = io.read_csv(store.resolve(F_TABLE_CSV))
        except (FileNotFoundError, OSError, ValueError, KeyError) as exc:
            checks.append(Check("artifacts_readable", False,
                                "产物不可读: %r" % exc, F_COMP_JSON))
            return checks

        n1 = int(v1_payload.get("record_count", 0))
        n2 = int(v2_payload.get("record_count", 0))
        checks.append(Check(
            "same_evaluation_sample_for_before_after",
            n1 > 0 and n1 == n2,
            "修复前/后评测样本数 %d / %d（应相等且非空）" % (n1, n2),
            F_V1_RECORDS))
        checks.append(Check(
            "records_are_reruns_of_parser",
            all(isinstance(r.get("errors"), list)
                and isinstance(r.get("applied_rules"), list)
                for r in v1_payload.get("records", [])
                + v2_payload.get("records", [])),
            "前后记录均含解析器重跑的错误集合与命中规则",
            F_V2_RECORDS))

        before = comp.get("before", {})
        after = comp.get("after", {})
        bnum, bden = int(before.get("numerator", -1)), int(before.get("denominator", -1))
        anum, aden = int(after.get("numerator", -1)), int(after.get("denominator", -1))
        checks.append(Check(
            "error_rate_numerators_within_denominators",
            0 <= bnum <= bden and 0 <= anum <= aden and bden == aden == n1,
            "分子/分母 %d/%d 与 %d/%d；分母应等于样本数 %d"
            % (bnum, bden, anum, aden, n1),
            F_COMP_JSON))
        bp = before.get("point_estimate", -1.0)
        ap = after.get("point_estimate", -1.0)
        checks.append(Check(
            "point_estimate_recomputed",
            abs(bp - bnum / float(bden)) < 1e-12
            and abs(ap - anum / float(aden)) < 1e-12,
            "点估计 %.6f/%.6f 与分子/分母复算一致" % (bp, ap),
            F_COMP_JSON))
        checks.append(Check(
            "wilson_ci_contains_point_estimate",
            before.get("ci_lower", 1) <= bp <= before.get("ci_upper", -1)
            and after.get("ci_lower", 1) <= ap <= after.get("ci_upper", -1),
            "Wilson 区间均包含各自点估计",
            F_COMP_JSON))

        table = comp.get("grouped_by_error_type", [])
        checks.append(Check(
            "grouped_net_equals_fixed_minus_regression",
            bool(table) and all(
                int(r["net_improvement"])
                == int(r["fixed_count"]) - int(r["regression_count"])
                for r in table),
            "按错误类型分组净改善 = 修复数 - 新增回归数（%d 行）" % len(table),
            F_COMP_JSON))
        checks.append(Check(
            "grouped_before_minus_after_equals_net",
            bool(table) and all(
                int(r["before_count"]) - int(r["after_count"])
                == int(r["net_improvement"])
                for r in table),
            "分组前后差与净改善逐行一致",
            F_COMP_JSON))
        checks.append(Check(
            "csv_row_count_matches_grouped_table",
            len(csv_rows) == len(table),
            "CSV 行数 %d 应等于分组表行数 %d" % (len(csv_rows), len(table)),
            F_TABLE_CSV))
        checks.append(Check(
            "comparison_md_reports_regression_count",
            ("%d" % int(comp.get("regression_event_count", 0))) in
            store.read_text(F_COMP_MD),
            "Markdown 对比表显式写出回归数",
            F_COMP_MD))

        validation = binding_payload.get("validation", {})
        checks.append(Check(
            "all_changes_bound_no_dangling",
            bool(validation.get("valid"))
            and abs(float(validation.get("revision_coverage", 0)) - 1.0) < 1e-12
            and abs(float(validation.get("case_coverage", 0)) - 1.0) < 1e-12
            and not validation.get("problems"),
            "修订绑定 %d/%d，案例覆盖 %d/%d，问题 %d 条"
            % (validation.get("bound_revisions", 0),
               validation.get("total_revisions", 0),
               validation.get("case_bound", 0),
               validation.get("case_total", 0),
               len(validation.get("problems", []))),
            F_BINDING))
        fcov = binding_payload.get("field_change_binding", {})
        dcov = binding_payload.get("diff_block_binding", {})
        checks.append(Check(
            "field_and_block_binding_full_coverage",
            abs(float(fcov.get("field_change_coverage", 0)) - 1.0) < 1e-12
            and abs(float(dcov.get("diff_block_coverage", 0)) - 1.0) < 1e-12,
            "字段改动 %d/%d、差异块 %d/%d 全部绑定"
            % (fcov.get("field_change_bound", 0), fcov.get("field_change_total", 0),
               dcov.get("diff_block_bound", 0), dcov.get("diff_block_total", 0)),
            F_BINDING))
        diff_blocks = changes_payload.get("diff_blocks", [])
        checks.append(Check(
            "every_diff_block_has_rule_and_case",
            bool(diff_blocks)
            and all(b.get("rule_id") and b.get("case_id")
                    and b.get("change_type") in ("added", "deleted", "modified")
                    for b in diff_blocks),
            "差异块 %d 个，均含规则 ID、案例 ID 与变更类型" % len(diff_blocks),
            F_RULE_CHANGES))

        # 回归：从产物 v1/v2 记录重新计算，验证清单完整（不隐藏）
        pv1 = [ParsedRecord.from_dict(r) for r in v1_payload.get("records", [])]
        pv2 = [ParsedRecord.from_dict(r) for r in v2_payload.get("records", [])]
        recomputed = compute_regressions(pv1, pv2)
        listed = [RegressionItem.from_dict(x)
                  for x in regression_payload.get("items", [])]
        key = lambda r: (r.record_id, r.error_type)
        checks.append(Check(
            "regressions_explicitly_listed_not_hidden",
            sorted(key(r) for r in recomputed) == sorted(key(r) for r in listed)
            and int(regression_payload.get("regression_count", -1)) == len(recomputed),
            "重算回归 %d 条，显式清单 %d 条，逐条一致"
            % (len(recomputed), len(listed)),
            F_REGRESSION))
        checks.append(Check(
            "regression_count_in_table_matches",
            sum(int(r.get("regression_count", 0)) for r in table) == len(recomputed),
            "分组表回归数合计 %d 与重算 %d 一致"
            % (sum(int(r.get("regression_count", 0)) for r in table),
               len(recomputed)),
            F_COMP_JSON))

        # 指纹复算
        r1 = [Rule.from_dict(x) for x in rules1.get("rules", [])]
        r2 = [Rule.from_dict(x) for x in rules2.get("rules", [])]
        checks.append(Check(
            "version_fingerprints_recomputed",
            rule_version_fingerprint(r1) == changes_payload.get("version_fingerprint_v1")
            and rule_version_fingerprint(r2) == changes_payload.get("version_fingerprint_v2")
            and rules1.get("version_fingerprint") == rule_version_fingerprint(r1)
            and rules2.get("version_fingerprint") == rule_version_fingerprint(r2),
            "v1/v2 规则指纹由产物规则集重新计算一致",
            F_RULES_V2))
        checks.append(Check(
            "unified_diff_roundtrip_rebuilds_v2",
            apply_unified_diff(rules1.get("canonical_lines", []), diff_text)
            == rules2.get("canonical_lines", []),
            "unified diff 文本作用回 v1 规范行可重建 v2 规范行",
            F_RULE_DIFF))

        # 哈希链 / 目录索引 / 自测 / 报告
        checks.append(Check(
            "change_log_hash_chain_verified",
            bool(change_log) and verify_hash_chain(change_log),
            "变更日志 %d 条哈希链重算通过" % len(change_log),
            F_CHANGE_LOG))
        index_files = index_payload.get("files", [])
        sha_ok = all(
            io.sha256_file(store.resolve(rec["path"])) == rec["sha256"]
            for rec in index_files
        )
        checks.append(Check(
            "index_sha256_matches_disk",
            len(index_files) >= 2 and sha_ok
            and int(index_payload.get("file_count", 0)) == len(index_files),
            "_index.json 登记 %d 个文件且 SHA-256 与磁盘一致" % len(index_files),
            F_INDEX))
        checks.append(Check(
            "self_test_all_passed",
            int(selftest_payload.get("total", 0)) >= 40
            and int(selftest_payload.get("passed", 0))
            == int(selftest_payload.get("total", 0)),
            "内嵌自测 %s/%s 通过"
            % (selftest_payload.get("passed"), selftest_payload.get("total")),
            F_SELFTEST))
        checks.append(Check(
            "report_states_acceptance_criterion",
            spec_of(STEP_NUM).acceptance[:10] in report_text
            and "回归" in report_text,
            "报告回写原始验收标准并显式提及回归",
            F_REPORT))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step042


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 042 rule_correction：规则修正、v2 重生成与错误率对比")
    parser.add_argument("--self-test", action="store_true",
                        help="运行内嵌确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="以 selftest 模式真实执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部自测用例及结果")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            mark = "OK" if case["passed"] else "FAIL"
            print("%s  %s" % (mark, case["name"]))
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print("FAIL %s: actual=%r expected=%r"
                  % (case["name"], case["actual"], case["expected"]))
        print("自测 %d/%d 通过" % (len(cases) - len(failed), len(cases)))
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
