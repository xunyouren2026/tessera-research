# -*- coding: utf-8 -*-
"""步骤 027/100 · metric_definition（指标定义与计算公式）。

规格（唯一来源是项目根 steps_data.py，本模块不另存一份规格副本）：
    职责  : 定义指标与计算公式
    输入  : 026 变量表
    输出  : 指标字典（公式 + 取值范围 + 解读方向）
    产物  : outputs/027_metrics.md
    验收  : 每个指标有公式；主指标唯一且预先声明（防事后换指标）

本模块把「指标字典」做成一件真实、有限、可复算的软件工作：为每个指标
登记 schema（ID / 名称 / 公式 / 变量引用 / 单位 / 方向 / 类型 / 主次 /
预先声明时间戳 / 版本），用自建的词法与递归下降解析器把公式文本解析成
抽象语法树，在白名单运算（+ - * / 与括号、数字、变量引用）内安全求值，
用输入里给出的真实代入值复算并与参考值比对，再做主指标唯一性、预先声明
时序、内容指纹冻结与事后变更检测、量纲/方向一致性、公式等价归一化与去重，
最后渲染成 Markdown / JSON / CSV 多份可复核产物。

它明确不做、也绝不伪装做的事：
    * 不代替研究者构思指标名称、公式或主次决策；这些全部来自
      ``inputs/027_input.json``（自检模式来自 selftest_inputs/），缺输入即阻塞。
    * 不用 Python 的 ``eval`` / ``exec`` 求值公式；公式只能经过本文件内的
      token 化与递归下降解析器，未登记的构造一律拒绝，杜绝任意代码执行。
    * 不把「公式能算出数」说成「研究结论成立」；求值只做算术复算，
      报告显式标注自检材料的合成属性与核验层级。
    * 不代替人工对预注册声明的审批；``requires_human = True``，审批记录
      必须来自输入材料且逐字段、逐时序校验，程序只核对记录完整性。
    * 上游 026 变量表缺失时不阻塞、不编造：如实记录缺失原因，改用本步
      输入自带的变量表完成公式变量引用校验，并在产物里写明来源。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外只依赖标准库。可直接单跑：

    python 027_metric_definition/s027_metric_definition.py --self-test
    python 027_metric_definition/s027_metric_definition.py --selftest
    python 027_metric_definition/s027_metric_definition.py --list-tests
    python -m research_agent run 027 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（027_metric_definition/），不是 Python 包。
# 加入项目根，使 `python 027_metric_definition/s027_metric_definition.py --self-test`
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

STEP_NUM = 27
SLUG = "metric_definition"

# 主产物名直接取自规格，避免代码里另写一份路径造成文档/实现脱节。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel
ARTIFACT_JSON = "027_metrics.json"
ARTIFACT_METRIC_CSV = "027_metrics.csv"
ARTIFACT_EVAL_CSV = "027_evaluations.csv"
ARTIFACT_PROBE_CSV = "027_formula_probes.csv"
ARTIFACT_FREEZE_JSON = "027_freeze.json"
ARTIFACT_VERIFICATION = "027_verification.json"
ARTIFACT_SELFTEST = "027_self_test.json"

INPUT_NAME = "027_input"
UPSTREAM_STEP = 26
UPSTREAM_VARIABLE_FILE = "026_variables.json"

# 允许的方向：越大越好 / 越小越好。方向决定指标解读与目标边界，不允许其它值。
DIRECTIONS = frozenset({"higher_is_better", "lower_is_better"})
DIRECTION_LABELS = {
    "higher_is_better": "越大越好",
    "lower_is_better": "越小越好",
}

# 主次标记：primary 必须恰好一个，其余为 secondary。
METRIC_TYPES = frozenset({"primary", "secondary"})

# 公式词法单元种类与允许的运算符。任何其它运算符/字符都进入拒绝路径。
TOKEN_KINDS = ("NUMBER", "VAR", "OP", "LPAREN", "RPAREN", "END")
FORMULA_OPERATORS = frozenset({"+", "-", "*", "/"})
BINARY_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}

# 抽象语法树节点种类：叶子 NUMBER / VAR，一元 UNARY，二元 BINARY。
NODE_KINDS = ("NUMBER", "VAR", "UNARY", "BINARY")

# 量纲基（简单符号量纲，指数为整数）。可按需扩展，全部由输入变量携带。
DIMENSION_BASES = (
    "count", "ratio", "time", "length", "mass", "score", "dimensionless",
)

# 人工审批方式枚举，与 001 的确认方式保持同一套取值口径。
APPROVAL_METHODS = frozenset({
    "口头", "书面", "邮件", "会议纪要", "签名表",
    "oral", "written", "email", "meeting_minutes", "signature",
})

# 安全探针的预期异常种类，用于把「应被拦截」写成可复核的判定。
PROBE_EXCEPTIONS = frozenset({"division_by_zero", "security", "syntax"})

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 默认方法学参数，全部可通过 ctx.config_value() 覆盖。
DEFAULT_VALUE_TOLERANCE = 1e-9
DEFAULT_MIN_METRICS = 2
DEFAULT_MAX_METRICS = 40
DEFAULT_MIN_SAMPLES_PER_METRIC = 1
DEFAULT_REQUIRE_PREDECLARATION = True
DEFAULT_ALLOW_LOCAL_VARIABLE_FALLBACK = True
DEFAULT_REQUIRE_APPROVAL = True

# 编译期正则：变量名、数字 token、时间戳、空白与公式预检字符集。
VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
NUMBER_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)?$")
ISO_TS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?"
    r"(?:Z|[+-]\d{2}:\d{2})$"
)
DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WHITESPACE_RE = re.compile(r"\s+")
FORMULA_PRECHECK_RE = re.compile(r"^[0-9A-Za-z_+\-*/().\s]+$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")

METRIC_CSV_FIELDS = (
    "metric_id", "name", "formula", "canonical_formula", "variables",
    "unit", "expected_dimension", "direction", "metric_type", "version",
    "declared_at", "range_min", "range_max", "sample_count", "definition_fingerprint",
)
EVAL_CSV_FIELDS = (
    "metric_id", "sample_label", "values", "computed", "expected",
    "abs_error", "matched", "error",
)
PROBE_CSV_FIELDS = (
    "probe_id", "formula", "expect_exception", "intercepted",
    "observed_exception", "detail",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class MetricSchemaError(ValueError):
    """指标字典、变量表或预注册声明不符合本步 schema。"""


class FormulaSyntaxError(ValueError):
    """公式词法/语法不正确（括号不匹配、多余 token、非法数字等）。"""


class FormulaSecurityError(ValueError):
    """公式里出现白名单之外的字符或构造，出于安全一律拒绝。"""


class FormulaEvaluationError(ValueError):
    """公式求值失败：变量未提供、值非数值或结果不是有限数。"""


class FormulaDivisionByZero(FormulaEvaluationError):
    """公式求值时分母为零；这是必须显式拦截的确定性错误。"""


class TimestampError(ValueError):
    """时间戳无法解析，或预先声明时序不满足要求。"""


class FreezeIntegrityError(ValueError):
    """内容指纹冻结记录不完整或自相矛盾。"""


class SelfTestFailure(AssertionError):
    """内嵌自测构造失败（仅由 self_test 的辅助逻辑使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Token:
    """公式词法单元。

    ``kind`` 取 TOKEN_KINDS 之一；``value`` 对 NUMBER 存数值字符串、
    对 VAR 存变量名、对 OP 存运算符字符；``position`` 记录起始下标，
    便于在报错里指出非法字符所在位置。
    """

    kind: str = "END"
    value: str = ""
    position: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value,
                "position": int(self.position)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Token":
        return cls(kind=str(payload.get("kind", "END")),
                   value=str(payload.get("value", "")),
                   position=int(payload.get("position", 0)))

    def is_end(self) -> bool:
        return self.kind == "END"


@dataclass
class FormulaNode:
    """公式抽象语法树的节点。

    BINARY 节点 ``value`` 存运算符、``children`` 依次存左右操作数；
    UNARY 节点 ``value`` 存一元符号、``children`` 存被取反表达式；
    NUMBER / VAR 为叶子，``value`` 分别存数值与变量名。
    """

    kind: str = "NUMBER"
    value: Any = 0.0
    children: list["FormulaNode"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value,
                "children": [c.to_dict() for c in self.children]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FormulaNode":
        raw_children = payload.get("children", [])
        children = [cls.from_dict(c) for c in raw_children] \
            if isinstance(raw_children, list) else []
        return cls(kind=str(payload.get("kind", "NUMBER")),
                   value=payload.get("value", 0.0),
                   children=children)

    def is_leaf(self) -> bool:
        return self.kind in ("NUMBER", "VAR")

    def node_count(self) -> int:
        return 1 + sum(c.node_count() for c in self.children)

    def depth(self) -> int:
        if not self.children:
            return 1
        return 1 + max(c.depth() for c in self.children)


@dataclass
class VariableSpec:
    """一个可供公式引用的变量定义。

    ``dimension`` 是符号量纲到整数指数的映射，例如 ``{"count": 1}``；
    无量纲用空字典 ``{}`` 表示（与 ratio / percent 类指标对应）。
    ``role`` 仅作溯源说明（IV/DV/控制），不参与程序判定。
    """

    name: str = ""
    unit: str = ""
    dimension: dict[str, int] = field(default_factory=dict)
    role: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "unit": self.unit,
                "dimension": {str(k): int(v) for k, v in self.dimension.items()},
                "role": self.role, "description": self.description}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariableSpec":
        raw_dim = payload.get("dimension", {})
        dim = {str(k): int(v) for k, v in raw_dim.items()} \
            if isinstance(raw_dim, Mapping) else {}
        return cls(name=str(payload.get("name", "")),
                   unit=str(payload.get("unit", "")),
                   dimension=dim,
                   role=str(payload.get("role", "")),
                   description=str(payload.get("description", "")))


@dataclass
class MetricSample:
    """一个指标的一组已知代入值与参考值。

    ``values`` 是变量名到数值的映射；``expected`` 是研究者录入的参考结果，
    程序用自建解析器重新代入求值后与它比对，误差落在容差内才算复算通过。
    """

    label: str = ""
    values: dict[str, float] = field(default_factory=dict)
    expected: float = 0.0
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"label": self.label,
                "values": {str(k): float(v) for k, v in self.values.items()},
                "expected": float(self.expected), "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricSample":
        raw_values = payload.get("values", {})
        values = {str(k): float(v) for k, v in raw_values.items()} \
            if isinstance(raw_values, Mapping) else {}
        return cls(label=str(payload.get("label", "")),
                   values=values,
                   expected=float(payload.get("expected", 0.0)),
                   note=str(payload.get("note", "")))


@dataclass
class Metric:
    """一个指标的完整 schema（本步的核心记录）。

    字段覆盖验收要求与用户规格：ID、名称、公式、变量引用、单位、方向、
    类型、主次标记、预先声明时间戳、版本，另加取值范围、量纲期望、
    已知代入样本与备注。``metric_type`` 取 primary / secondary。
    """

    metric_id: str = ""
    name: str = ""
    formula: str = ""
    variables: list[str] = field(default_factory=list)
    unit: str = ""
    expected_dimension: dict[str, int] = field(default_factory=dict)
    direction: str = ""
    metric_type: str = "secondary"
    version: str = ""
    declared_at: str = ""
    range_min: float | None = None
    range_max: float | None = None
    samples: list[MetricSample] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_id": self.metric_id, "name": self.name,
            "formula": self.formula,
            "variables": list(self.variables),
            "unit": self.unit,
            "expected_dimension": {str(k): int(v)
                                   for k, v in self.expected_dimension.items()},
            "direction": self.direction, "metric_type": self.metric_type,
            "version": self.version, "declared_at": self.declared_at,
            "range_min": self.range_min, "range_max": self.range_max,
            "samples": [s.to_dict() for s in self.samples],
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Metric":
        raw_dim = payload.get("expected_dimension", {})
        dim = {str(k): int(v) for k, v in raw_dim.items()} \
            if isinstance(raw_dim, Mapping) else {}
        raw_vars = payload.get("variables", [])
        variables = [str(v) for v in raw_vars] \
            if isinstance(raw_vars, (list, tuple)) else []
        raw_samples = payload.get("samples", [])
        samples = [MetricSample.from_dict(s) for s in raw_samples] \
            if isinstance(raw_samples, list) else []
        rmin = payload.get("range_min", None)
        rmax = payload.get("range_max", None)
        return cls(
            metric_id=str(payload.get("metric_id", "")),
            name=str(payload.get("name", "")),
            formula=str(payload.get("formula", "")),
            variables=variables,
            unit=str(payload.get("unit", "")),
            expected_dimension=dim,
            direction=str(payload.get("direction", "")),
            metric_type=str(payload.get("metric_type", "secondary")),
            version=str(payload.get("version", "")),
            declared_at=str(payload.get("declared_at", "")),
            range_min=None if rmin is None else float(rmin),
            range_max=None if rmax is None else float(rmax),
            samples=samples,
            notes=str(payload.get("notes", "")),
        )

    def is_primary(self) -> bool:
        return self.metric_type == "primary"

    def has_formula(self) -> bool:
        return bool(self.formula.strip())


@dataclass
class Approval:
    """人工对预注册声明的审批记录（requires_human 步骤的闭环凭据）。

    程序只校验字段完整性、审批方式合法、审批时间落在「声明之后、结果之前」
    的时序内、以及覆盖全部指标 id；不代替人做批准决策。
    """

    approver: str = ""
    method: str = ""
    approved_at: str = ""
    evidence_ref: str = ""
    statement: str = ""
    covered_metric_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"approver": self.approver, "method": self.method,
                "approved_at": self.approved_at,
                "evidence_ref": self.evidence_ref,
                "statement": self.statement,
                "covered_metric_ids": list(self.covered_metric_ids)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Approval":
        raw_ids = payload.get("covered_metric_ids", [])
        ids = [str(i) for i in raw_ids] \
            if isinstance(raw_ids, (list, tuple)) else []
        return cls(approver=str(payload.get("approver", "")),
                   method=str(payload.get("method", "")),
                   approved_at=str(payload.get("approved_at", "")),
                   evidence_ref=str(payload.get("evidence_ref", "")),
                   statement=str(payload.get("statement", "")),
                   covered_metric_ids=ids)


@dataclass
class Declaration:
    """预先声明（预注册冻结记录）。

    ``declared_at`` 必须严格早于任何结果时间戳；``primary_metric_id`` 是
    冻结时点声明的主指标；``frozen_metrics`` 是声明时逐指标定义的归档快照；
    ``recorded_fingerprint`` 是注册时归档的整体内容指纹（由程序复算校验）。
    """

    declared_at: str = ""
    protocol_id: str = ""
    primary_metric_id: str = ""
    frozen_metrics: list[Metric] = field(default_factory=list)
    recorded_fingerprint: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"declared_at": self.declared_at,
                "protocol_id": self.protocol_id,
                "primary_metric_id": self.primary_metric_id,
                "frozen_metrics": [m.to_dict() for m in self.frozen_metrics],
                "recorded_fingerprint": self.recorded_fingerprint,
                "notes": self.notes}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Declaration":
        raw_frozen = payload.get("frozen_metrics", [])
        frozen = [Metric.from_dict(m) for m in raw_frozen] \
            if isinstance(raw_frozen, list) else []
        return cls(declared_at=str(payload.get("declared_at", "")),
                   protocol_id=str(payload.get("protocol_id", "")),
                   primary_metric_id=str(payload.get("primary_metric_id", "")),
                   frozen_metrics=frozen,
                   recorded_fingerprint=str(
                       payload.get("recorded_fingerprint", "")),
                   notes=str(payload.get("notes", "")))


@dataclass
class FormulaProbe:
    """一条公式安全/除零探针，用于证明解析器确实会拦截非法构造。

    ``expect_exception`` 取 PROBE_EXCEPTIONS 之一；``values`` 是代入值。
    程序对每条探针执行解析/求值，记录是否按预期触发对应异常。
    """

    probe_id: str = ""
    formula: str = ""
    values: dict[str, float] = field(default_factory=dict)
    expect_exception: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"probe_id": self.probe_id, "formula": self.formula,
                "values": {str(k): float(v) for k, v in self.values.items()},
                "expect_exception": self.expect_exception, "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FormulaProbe":
        raw_values = payload.get("values", {})
        values = {str(k): float(v) for k, v in raw_values.items()} \
            if isinstance(raw_values, Mapping) else {}
        return cls(probe_id=str(payload.get("probe_id", "")),
                   formula=str(payload.get("formula", "")),
                   values=values,
                   expect_exception=str(payload.get("expect_exception", "")),
                   note=str(payload.get("note", "")))


@dataclass
class EvaluationOutcome:
    """一次「代入值 -> 解析求值 -> 与参考值比对」的结果记录。

    字段名刻意避开 ``result`` / ``conclusion`` 这类结论性键，明确它只是
    一次算术复算的可复核记录，不是研究结论。
    """

    metric_id: str = ""
    sample_label: str = ""
    values: dict[str, float] = field(default_factory=dict)
    computed: float | None = None
    expected: float = 0.0
    abs_error: float | None = None
    matched: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"metric_id": self.metric_id, "sample_label": self.sample_label,
                "values": {str(k): float(v) for k, v in self.values.items()},
                "computed": self.computed, "expected": float(self.expected),
                "abs_error": self.abs_error, "matched": bool(self.matched),
                "error": self.error}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvaluationOutcome":
        raw_values = payload.get("values", {})
        values = {str(k): float(v) for k, v in raw_values.items()} \
            if isinstance(raw_values, Mapping) else {}
        computed = payload.get("computed", None)
        aerr = payload.get("abs_error", None)
        return cls(metric_id=str(payload.get("metric_id", "")),
                   sample_label=str(payload.get("sample_label", "")),
                   values=values,
                   computed=None if computed is None else float(computed),
                   expected=float(payload.get("expected", 0.0)),
                   abs_error=None if aerr is None else float(aerr),
                   matched=bool(payload.get("matched", False)),
                   error=str(payload.get("error", "")))


@dataclass
class ValidationIssue:
    """一条 schema / 量纲 / 方向 / 时序 / 变量引用校验问题。

    ``level`` 为 error 会阻塞本步产出，warning 只记录不阻塞。
    """

    level: str = "error"
    path: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"level": self.level, "path": self.path,
                "message": self.message}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ValidationIssue":
        return cls(level=str(payload.get("level", "error")),
                   path=str(payload.get("path", "")),
                   message=str(payload.get("message", "")))


@dataclass
class FreezeRecord:
    """内容指纹冻结与事后变更检测的结论记录。

    ``frozen_fingerprint`` 对声明快照复算，``current_fingerprint`` 对当前
    指标定义复算；两者相等且 ``changes`` 为空才算「没有事后换指标」。
    """

    frozen_fingerprint: str = ""
    current_fingerprint: str = ""
    recorded_fingerprint: str = ""
    primary_declared: str = ""
    primary_current: str = ""
    frozen_count: int = 0
    current_count: int = 0
    changes: list[dict[str, str]] = field(default_factory=list)
    clean: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "frozen_fingerprint": self.frozen_fingerprint,
            "current_fingerprint": self.current_fingerprint,
            "recorded_fingerprint": self.recorded_fingerprint,
            "primary_declared": self.primary_declared,
            "primary_current": self.primary_current,
            "frozen_count": int(self.frozen_count),
            "current_count": int(self.current_count),
            "changes": [dict(c) for c in self.changes],
            "clean": bool(self.clean),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FreezeRecord":
        raw_changes = payload.get("changes", [])
        changes = [dict(c) for c in raw_changes if isinstance(c, Mapping)] \
            if isinstance(raw_changes, list) else []
        return cls(
            frozen_fingerprint=str(payload.get("frozen_fingerprint", "")),
            current_fingerprint=str(payload.get("current_fingerprint", "")),
            recorded_fingerprint=str(payload.get("recorded_fingerprint", "")),
            primary_declared=str(payload.get("primary_declared", "")),
            primary_current=str(payload.get("primary_current", "")),
            frozen_count=int(payload.get("frozen_count", 0)),
            current_count=int(payload.get("current_count", 0)),
            changes=changes,
            clean=bool(payload.get("clean", False)),
        )


@dataclass
class MetricsDataset:
    """本步输入材料的顶层结构化聚合，可完整 JSON 往返。

    ``variables`` 是本步输入自带的候选变量表；当上游 026 变量表可用时，
    ``upstream_source`` 记录来源标签并优先用于交叉核验，否则如实记录缺失
    并退回本地变量表（不阻塞、不编造）。
    """

    project_title: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    variables: list[VariableSpec] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    declaration: Declaration = field(default_factory=Declaration)
    approval: Approval = field(default_factory=Approval)
    formula_probes: list[FormulaProbe] = field(default_factory=list)
    result_timestamps: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    upstream_source: str = ""
    upstream_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "variables": [v.to_dict() for v in self.variables],
            "metrics": [m.to_dict() for m in self.metrics],
            "declaration": self.declaration.to_dict(),
            "approval": self.approval.to_dict(),
            "formula_probes": [p.to_dict() for p in self.formula_probes],
            "result_timestamps": list(self.result_timestamps),
            "config": dict(self.config),
            "upstream_source": self.upstream_source,
            "upstream_note": self.upstream_note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricsDataset":
        raw_vars = payload.get("variables", [])
        variables = [VariableSpec.from_dict(v) for v in raw_vars] \
            if isinstance(raw_vars, list) else []
        raw_metrics = payload.get("metrics", [])
        metrics = [Metric.from_dict(m) for m in raw_metrics] \
            if isinstance(raw_metrics, list) else []
        raw_probes = payload.get("formula_probes", [])
        probes = [FormulaProbe.from_dict(p) for p in raw_probes] \
            if isinstance(raw_probes, list) else []
        raw_ts = payload.get("result_timestamps", [])
        timestamps = [str(t) for t in raw_ts] \
            if isinstance(raw_ts, (list, tuple)) else []
        raw_cfg = payload.get("config", {})
        config = dict(raw_cfg) if isinstance(raw_cfg, Mapping) else {}
        decl = Declaration.from_dict(payload.get("declaration", {}))
        appr = Approval.from_dict(payload.get("approval", {}))
        return cls(
            project_title=str(payload.get("project_title", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            variables=variables,
            metrics=metrics,
            declaration=decl,
            approval=appr,
            formula_probes=probes,
            result_timestamps=timestamps,
            config=config,
            upstream_source=str(payload.get("upstream_source", "")),
            upstream_note=str(payload.get("upstream_note", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本与时间戳工具
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """把任意文本折叠成单空格分隔的规范串，供标识比对与展示使用。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def parse_iso_timestamp(value: Any) -> datetime:
    """把 ISO-8601 时间戳解析为带时区的 datetime。

    接受 ``2026-01-05T09:00:00+00:00`` / ``...Z``，也接受纯日期并补成
    当日 00:00 UTC。任何无法解析或不带可识别格式的输入都抛 TimestampError，
    绝不返回「当前时间」这类兜底值掩盖错误。
    """
    raw = str(value).strip()
    if DATE_ONLY_RE.match(raw):
        raw = raw + "T00:00:00+00:00"
    if not raw or not ISO_TS_RE.match(raw):
        raise TimestampError(f"时间戳格式不合规：{value!r}")
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise TimestampError(f"时间戳无法解析：{value!r}（{exc}）") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def timestamp_strictly_before(earlier: Any, later: Any) -> bool:
    """严格早于判定：earlier < later（带时区，可直接比较绝对时刻）。"""
    return parse_iso_timestamp(earlier) < parse_iso_timestamp(later)


def earliest_timestamp(values: Sequence[Any]) -> datetime | None:
    """返回一组时间戳里的最早时刻；空序列返回 None。"""
    parsed = [parse_iso_timestamp(v) for v in values]
    return min(parsed) if parsed else None


def formula_charset_ok(text: Any) -> bool:
    """公式字符集的快速预检：只允许数字/字母/下划线/四则运算符/括号/空白。

    这只是第一道粗筛；真正的白名单执法在 tokenize_formula 逐字符进行。
    """
    src = str(text)
    return bool(src.strip()) and bool(FORMULA_PRECHECK_RE.match(src))


# ---------------------------------------------------------------------------
# 4. 公式词法：自建 token 化，仅允许 + - * / ( ) 与数字、变量引用
# ---------------------------------------------------------------------------


def tokenize_formula(text: Any) -> list[Token]:
    """把公式文本切成 Token 序列，未知字符一律抛 FormulaSecurityError。

    刻意不使用 ``eval`` / ``ast.literal_eval`` / ``compile``：这里逐个
    字符检查，只产出 NUMBER / VAR / OP / LPAREN / RPAREN 五种 token，
    末尾补一个 END。小数点只在数字字面量内部被接受，因此属性访问
    （``a.b``）、分号、方括号、逗号、字符串引号都会落到拒绝分支。
    """
    src = str(text)
    if not src.strip():
        raise FormulaSyntaxError("公式为空，无法解析")
    tokens: list[Token] = []
    index = 0
    length = len(src)
    while index < length:
        ch = src[index]
        if ch.isspace():
            index += 1
            continue
        if ch.isdigit():
            end = index
            while end < length and (src[end].isdigit() or src[end] == "."):
                end += 1
            raw_number = src[index:end]
            if not NUMBER_TOKEN_RE.match(raw_number):
                raise FormulaSecurityError(
                    f"非法数字字面量 {raw_number!r} @ {index}")
            if end < length and (src[end].isalpha() or src[end] == "_"):
                raise FormulaSecurityError(
                    f"数字后紧跟标识符（疑似科学计数法/属性访问）@ {end}")
            tokens.append(Token("NUMBER", raw_number, index))
            index = end
            continue
        if ch.isalpha() or ch == "_":
            end = index
            while end < length and (src[end].isalnum() or src[end] == "_"):
                end += 1
            raw_name = src[index:end]
            if not VAR_NAME_RE.match(raw_name):
                raise FormulaSecurityError(
                    f"非法变量名 {raw_name!r} @ {index}")
            tokens.append(Token("VAR", raw_name, index))
            index = end
            continue
        if ch in FORMULA_OPERATORS:
            tokens.append(Token("OP", ch, index))
            index += 1
            continue
        if ch == "(":
            tokens.append(Token("LPAREN", ch, index))
            index += 1
            continue
        if ch == ")":
            tokens.append(Token("RPAREN", ch, index))
            index += 1
            continue
        raise FormulaSecurityError(
            f"字符 {ch!r} 不在公式白名单内 @ {index}")
    tokens.append(Token("END", "", length))
    return tokens


class _FormulaParser:
    """递归下降解析器：expression -> term -> factor -> atom。

    运算优先级：括号 > 一元正负 > 乘除（左结合） > 加减（左结合）。
    解析完成后若还有非 END token，说明存在多余/相邻操作数，判语法错误。
    """

    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = list(tokens)
        self.pos = 0

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self) -> FormulaNode:
        node = self.parse_expression()
        trailing = self.peek()
        if not trailing.is_end():
            raise FormulaSyntaxError(
                f"多余 token {trailing.value!r} @ {trailing.position}")
        return node

    def parse_expression(self) -> FormulaNode:
        node = self.parse_term()
        while self.peek().kind == "OP" and self.peek().value in ("+", "-"):
            operator = self.advance().value
            right = self.parse_term()
            node = FormulaNode("BINARY", operator, [node, right])
        return node

    def parse_term(self) -> FormulaNode:
        node = self.parse_factor()
        while self.peek().kind == "OP" and self.peek().value in ("*", "/"):
            operator = self.advance().value
            right = self.parse_factor()
            node = FormulaNode("BINARY", operator, [node, right])
        return node

    def parse_factor(self) -> FormulaNode:
        token = self.peek()
        if token.kind == "OP" and token.value in ("+", "-"):
            self.advance()
            child = self.parse_factor()
            return FormulaNode("UNARY", token.value, [child])
        return self.parse_atom()

    def parse_atom(self) -> FormulaNode:
        token = self.peek()
        if token.kind == "NUMBER":
            self.advance()
            return FormulaNode("NUMBER", float(token.value))
        if token.kind == "VAR":
            self.advance()
            return FormulaNode("VAR", token.value)
        if token.kind == "LPAREN":
            self.advance()
            node = self.parse_expression()
            if self.peek().kind != "RPAREN":
                raise FormulaSyntaxError(
                    f"括号不匹配，期望 ')' @ {self.peek().position}")
            self.advance()
            return node
        raise FormulaSyntaxError(
            f"意外 token {token.value!r}（{token.kind}）@ {token.position}")


def parse_formula(text: Any) -> FormulaNode:
    """解析公式为抽象语法树；任何词法/语法问题都抛领域异常。"""
    return _FormulaParser(tokenize_formula(text)).parse()


def _collect_variables(node: FormulaNode, out: list[str]) -> None:
    if node.kind == "VAR":
        out.append(str(node.value))
    for child in node.children:
        _collect_variables(child, out)


def extract_variables(node: FormulaNode) -> list[str]:
    """返回公式 AST 引用到的全部变量名（去重后按字典序）。"""
    collected: list[str] = []
    _collect_variables(node, collected)
    return sorted(set(collected))


def ast_leaf_count(node: FormulaNode) -> int:
    """统计 AST 叶子数，用于报告里给出公式结构规模。"""
    if node.is_leaf():
        return 1
    return sum(ast_leaf_count(c) for c in node.children)


# ---------------------------------------------------------------------------
# 5. 公式安全求值（不使用 eval）
# ---------------------------------------------------------------------------


def evaluate_ast(node: FormulaNode, values: Mapping[str, Any]) -> float:
    """遍历 AST 求值：只做四则运算，显式拦截除零与缺变量。

    变量值必须是有限实数（bool 被排除，因为它常被误当作 0/1）。
    任何未登记的节点类型或运算符都抛异常，绝不回退到宿主表达式求值。
    """
    if node.kind == "NUMBER":
        return float(node.value)
    if node.kind == "VAR":
        name = str(node.value)
        if name not in values:
            raise FormulaEvaluationError(f"变量 {name!r} 未提供代入值")
        raw = values[name]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise FormulaEvaluationError(
                f"变量 {name!r} 的代入值不是数值：{raw!r}")
        number = float(raw)
        if not math.isfinite(number):
            raise FormulaEvaluationError(f"变量 {name!r} 的代入值不是有限数")
        return number
    if node.kind == "UNARY":
        child_value = evaluate_ast(node.children[0], values)
        return -child_value if str(node.value) == "-" else child_value
    if node.kind == "BINARY":
        left = evaluate_ast(node.children[0], values)
        right = evaluate_ast(node.children[1], values)
        operator = str(node.value)
        if operator == "+":
            return left + right
        if operator == "-":
            return left - right
        if operator == "*":
            return left * right
        if operator == "/":
            if right == 0.0:
                raise FormulaDivisionByZero(
                    f"分母求值为零（左={left}, 右={right}），公式不可求值")
            return left / right
        raise FormulaSecurityError(f"未知二元运算符 {operator!r}")
    raise FormulaEvaluationError(f"未知 AST 节点类型 {node.kind!r}")


def evaluate_formula(text: Any, values: Mapping[str, Any]) -> float:
    """解析并求值公式，返回有限浮点结果；错误以领域异常显式抛出。"""
    node = parse_formula(text)
    computed = evaluate_ast(node, values)
    if not math.isfinite(computed):
        raise FormulaEvaluationError(f"公式求值结果不是有限数：{computed}")
    return computed


def evaluate_metric_samples(metric: Metric,
                            tolerance: float) -> list[EvaluationOutcome]:
    """对单个指标的每组代入值复算，并与参考值逐一比对。"""
    outcomes: list[EvaluationOutcome] = []
    for sample in metric.samples:
        try:
            computed = evaluate_formula(metric.formula, sample.values)
            abs_error = abs(computed - sample.expected)
            outcomes.append(EvaluationOutcome(
                metric_id=metric.metric_id,
                sample_label=sample.label,
                values=dict(sample.values),
                computed=computed,
                expected=sample.expected,
                abs_error=abs_error,
                matched=abs_error <= tolerance,
                error="",
            ))
        except (FormulaEvaluationError, FormulaSyntaxError,
                FormulaSecurityError) as exc:
            outcomes.append(EvaluationOutcome(
                metric_id=metric.metric_id,
                sample_label=sample.label,
                values=dict(sample.values),
                computed=None,
                expected=sample.expected,
                abs_error=None,
                matched=False,
                error=f"{type(exc).__name__}: {exc}",
            ))
    return outcomes


# ---------------------------------------------------------------------------
# 6. 公式等价归一化、指纹与去重
# ---------------------------------------------------------------------------


def _is_number_node(node: FormulaNode, target: float) -> bool:
    return node.kind == "NUMBER" and abs(float(node.value) - target) < 1e-12


def const_fold(node: FormulaNode) -> FormulaNode:
    """常量折叠与单位元化简，生成等价的简化 AST。

    只做语义恒等变换：常量四则、x*1、1*x、x+0、0+x、x-0、x/1、
    双重取反消除。刻意不做 ``0*x -> 0``，避免掩盖 x 子树里的除零。
    """
    if node.is_leaf():
        return FormulaNode(node.kind, node.value, [])
    children = [const_fold(c) for c in node.children]
    if node.kind == "UNARY":
        child = children[0]
        if child.kind == "NUMBER":
            value = float(child.value)
            return FormulaNode("NUMBER", -value if str(node.value) == "-" else value)
        if (child.kind == "UNARY" and str(node.value) == "-"
                and str(child.value) == "-"):
            return child.children[0]
        return FormulaNode("UNARY", node.value, children)
    left, right = children[0], children[1]
    operator = str(node.value)
    if left.kind == "NUMBER" and right.kind == "NUMBER":
        a, b = float(left.value), float(right.value)
        if operator == "+":
            return FormulaNode("NUMBER", a + b)
        if operator == "-":
            return FormulaNode("NUMBER", a - b)
        if operator == "*":
            return FormulaNode("NUMBER", a * b)
        if operator == "/" and b != 0.0:
            return FormulaNode("NUMBER", a / b)
    if operator == "*":
        if _is_number_node(left, 1.0):
            return right
        if _is_number_node(right, 1.0):
            return left
    if operator == "+":
        if _is_number_node(left, 0.0):
            return right
        if _is_number_node(right, 0.0):
            return left
    if operator == "-":
        if _is_number_node(right, 0.0):
            return left
    if operator == "/":
        if _is_number_node(right, 1.0):
            return left
    return FormulaNode("BINARY", operator, children)


def _format_number(value: float) -> str:
    """规范串里的数字表示：整数去掉 .0，其余用最短往返表示。"""
    integral = int(value)
    if value == integral and abs(value) < 1e15:
        return str(integral)
    return repr(float(value))


def _canon(node: FormulaNode, parent_precedence: int) -> str:
    if node.kind == "NUMBER":
        return _format_number(float(node.value))
    if node.kind == "VAR":
        return str(node.value)
    if node.kind == "UNARY":
        return str(node.value) + _canon(node.children[0], 3)
    operator = str(node.value)
    precedence = BINARY_PRECEDENCE[operator]
    left = _canon(node.children[0], precedence)
    right = _canon(node.children[1], precedence + 1)
    if operator in ("+", "*"):
        # 交换律归一化：把两个操作数的规范串排序后再拼接。
        body = operator.join(sorted([left, right]))
    else:
        body = left + operator + right
    if precedence < parent_precedence:
        return "(" + body + ")"
    return body


def ast_to_canonical(node: FormulaNode) -> str:
    """把 AST 渲染为唯一规范串（含交换律排序与必要括号）。"""
    return _canon(node, 0)


def canonicalize_formula(text: Any) -> str:
    """公式 -> 折叠后的规范串，用于等价判定、去重与内容指纹。"""
    return ast_to_canonical(const_fold(parse_formula(text)))


def formula_fingerprint(text: Any) -> str:
    """公式规范串的 SHA-256，供等价公式快速比对。"""
    return io.sha256_bytes(canonicalize_formula(text).encode("utf-8"))


def _definition_view(metric: Metric) -> dict[str, Any]:
    """抽取「会触发换指标」嫌疑的定义性字段，作为指纹与差异比对输入。"""
    return {
        "name": metric.name,
        "formula": canonicalize_formula(metric.formula),
        "variables": sorted(metric.variables),
        "unit": metric.unit,
        "expected_dimension": {str(k): int(v)
                               for k, v in sorted(metric.expected_dimension.items())},
        "direction": metric.direction,
        "metric_type": metric.metric_type,
        "version": metric.version,
    }


DEFINITION_FIELDS = (
    "name", "formula", "variables", "unit", "expected_dimension",
    "direction", "metric_type", "version",
)


def metric_definition_fingerprint(metric: Metric) -> str:
    """单指标定义的内容指纹（对规范化的定义性字段做 SHA-256）。"""
    canonical = {"metric_id": metric.metric_id, **_definition_view(metric)}
    return io.sha256_bytes(
        io.dumps_json(canonical, pretty=False).encode("utf-8"))


def metricset_fingerprint(metrics: Sequence[Metric]) -> str:
    """整组指标定义的内容指纹（按 id 排序后汇总逐指标指纹）。

    排序保证指标顺序变化不影响指纹；逐指标指纹让「改了哪一个」可定位。
    """
    rows = [{"metric_id": m.metric_id,
             "fingerprint": metric_definition_fingerprint(m)}
            for m in sorted(metrics, key=lambda item: item.metric_id)]
    return io.sha256_bytes(io.dumps_json(rows, pretty=False).encode("utf-8"))


def deduplicate_formulas(metrics: Sequence[Metric]) -> dict[str, Any]:
    """按 (规范公式, 单位, 方向) 分组，标记等价的重复定义。

    本步不擅自删除指标（删除属于研究决策），只把重复组如实列出，
    由验收断言要求零重复组，并在报告里展示分组情况。
    """
    groups: dict[tuple[str, str, str], list[str]] = {}
    for metric in metrics:
        key = (canonicalize_formula(metric.formula), metric.unit, metric.direction)
        groups.setdefault(key, []).append(metric.metric_id)
    duplicate_groups = [
        {"canonical_formula": key[0], "unit": key[1], "direction": key[2],
         "metric_ids": sorted(ids)}
        for key, ids in sorted(groups.items()) if len(ids) > 1
    ]
    return {
        "group_count": len(groups),
        "duplicate_groups": duplicate_groups,
        "duplicate_group_count": len(duplicate_groups),
        "removed_count": 0,
    }


# ---------------------------------------------------------------------------
# 7. 量纲与方向一致性
# ---------------------------------------------------------------------------


def _dim_clean(dimension: Mapping[str, Any]) -> dict[str, int]:
    """去掉零指数，得到规范量纲映射。"""
    return {str(k): int(v) for k, v in dimension.items() if int(v) != 0}


def dimension_equal(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    """比较两个量纲是否一致（零指数视为不存在）。"""
    return _dim_clean(left) == _dim_clean(right)


def dimension_label(dimension: Mapping[str, Any]) -> str:
    """把量纲映射渲染成可读标签，例如 ``count/time`` 的形式。"""
    clean = _dim_clean(dimension)
    if not clean:
        return "dimensionless"
    positive = [(k, v) for k, v in sorted(clean.items()) if v > 0]
    negative = [(k, -v) for k, v in sorted(clean.items()) if v < 0]

    def _part(pairs: list[tuple[str, int]]) -> str:
        return "*".join(k if v == 1 else f"{k}^{v}" for k, v in pairs)

    numerator = _part(positive)
    if negative:
        return f"{numerator or '1'}/{_part(negative)}"
    return numerator


def _dim_combine(left: Mapping[str, Any], right: Mapping[str, Any],
                 sign: int) -> dict[str, int]:
    """量纲相乘（sign=1）或相除（sign=-1）：指数相加/相减。"""
    combined: dict[str, int] = {str(k): int(v)
                                for k, v in _dim_clean(left).items()}
    for key, exponent in _dim_clean(right).items():
        combined[key] = combined.get(key, 0) + sign * int(exponent)
    return {k: v for k, v in combined.items() if v != 0}


def infer_dimension(node: FormulaNode,
                    var_dimensions: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    """从 AST 推导结果量纲。加减要求两边量纲相同，乘除做指数加减。"""
    if node.kind == "NUMBER":
        return {}
    if node.kind == "VAR":
        name = str(node.value)
        if name not in var_dimensions:
            raise MetricSchemaError(f"量纲推导缺变量 {name!r} 的量纲定义")
        return _dim_clean(var_dimensions[name])
    if node.kind == "UNARY":
        return infer_dimension(node.children[0], var_dimensions)
    left = infer_dimension(node.children[0], var_dimensions)
    right = infer_dimension(node.children[1], var_dimensions)
    operator = str(node.value)
    if operator in ("+", "-"):
        if not dimension_equal(left, right):
            raise MetricSchemaError(
                f"加减法量纲不一致：{dimension_label(left)} 与 "
                f"{dimension_label(right)}")
        return dict(left)
    if operator == "*":
        return _dim_combine(left, right, 1)
    if operator == "/":
        return _dim_combine(left, right, -1)
    raise MetricSchemaError(f"量纲推导遇到未知运算符 {operator!r}")


def validate_direction(direction: str) -> bool:
    """方向取值必须落在 DIRECTIONS 枚举内。"""
    return direction in DIRECTIONS


def interpret_optimum(metric: Metric) -> str:
    """按方向给出目标边界标签，只是取值范围解读，不是研究结论。"""
    if metric.direction == "higher_is_better":
        return "range_max" if metric.range_max is not None else "unbounded_high"
    if metric.direction == "lower_is_better":
        return "range_min" if metric.range_min is not None else "unbounded_low"
    return "unknown_direction"


def check_dimension_consistency(
        metric: Metric,
        var_dimensions: Mapping[str, Mapping[str, int]]) -> list[ValidationIssue]:
    """校验公式推导量纲与该指标声明的期望量纲是否一致。"""
    issues: list[ValidationIssue] = []
    path = f"metrics[{metric.metric_id}].expected_dimension"
    try:
        inferred = infer_dimension(parse_formula(metric.formula), var_dimensions)
    except (FormulaSyntaxError, FormulaSecurityError, MetricSchemaError) as exc:
        issues.append(ValidationIssue("error", path,
                                      f"量纲推导失败：{exc}"))
        return issues
    if not dimension_equal(inferred, metric.expected_dimension):
        issues.append(ValidationIssue(
            "error", path,
            f"公式推导量纲 {dimension_label(inferred)} 与声明量纲 "
            f"{dimension_label(metric.expected_dimension)} 不一致"))
    return issues


def check_direction_consistency(
        metrics: Sequence[Metric]) -> list[ValidationIssue]:
    """校验方向枚举合法、取值范围自洽，并给出目标边界标签。"""
    issues: list[ValidationIssue] = []
    for metric in metrics:
        path = f"metrics[{metric.metric_id}].direction"
        if not validate_direction(metric.direction):
            issues.append(ValidationIssue(
                "error", path,
                f"方向 {metric.direction!r} 不在允许集合 "
                f"{sorted(DIRECTIONS)} 内"))
        if metric.range_min is not None and metric.range_max is not None:
            if not metric.range_min < metric.range_max:
                issues.append(ValidationIssue(
                    "error", f"metrics[{metric.metric_id}].range",
                    f"取值范围下界 {metric.range_min} 不小于上界 "
                    f"{metric.range_max}"))
    return issues


# ---------------------------------------------------------------------------
# 8. 校验核心：schema / 主指标唯一性 / 预先声明 / 指纹冻结 / 变更检测
# ---------------------------------------------------------------------------


def validate_metric_schema(metric: Metric, index: int, *,
                           min_samples: int) -> list[ValidationIssue]:
    """逐字段校验单指标 schema，并把公式引用变量与声明变量对齐。"""
    issues: list[ValidationIssue] = []
    path = f"metrics[{index}]"
    if not ID_RE.match(metric.metric_id):
        issues.append(ValidationIssue(
            "error", f"{path}.metric_id",
            f"指标 ID {metric.metric_id!r} 不符合标识规则"))
    if not metric.name.strip():
        issues.append(ValidationIssue("error", f"{path}.name", "指标名称为空"))
    if not metric.has_formula():
        issues.append(ValidationIssue("error", f"{path}.formula", "指标缺公式"))
    else:
        try:
            used = extract_variables(parse_formula(metric.formula))
            declared = sorted(set(metric.variables))
            if used != declared:
                issues.append(ValidationIssue(
                    "error", f"{path}.variables",
                    f"公式引用变量 {used} 与声明变量 {declared} 不一致"))
        except (FormulaSyntaxError, FormulaSecurityError) as exc:
            issues.append(ValidationIssue(
                "error", f"{path}.formula", f"公式无法解析：{exc}"))
    for variable in metric.variables:
        if not VAR_NAME_RE.match(variable):
            issues.append(ValidationIssue(
                "error", f"{path}.variables",
                f"变量名 {variable!r} 不符合 [A-Za-z_][A-Za-z0-9_]*"))
    if not metric.unit.strip():
        issues.append(ValidationIssue("error", f"{path}.unit", "单位为空"))
    if metric.metric_type not in METRIC_TYPES:
        issues.append(ValidationIssue(
            "error", f"{path}.metric_type",
            f"主次标记 {metric.metric_type!r} 非法"))
    if not metric.version.strip():
        issues.append(ValidationIssue("error", f"{path}.version", "版本为空"))
    if not metric.declared_at.strip():
        issues.append(ValidationIssue(
            "error", f"{path}.declared_at", "缺预先声明时间戳"))
    else:
        try:
            parse_iso_timestamp(metric.declared_at)
        except TimestampError as exc:
            issues.append(ValidationIssue(
                "error", f"{path}.declared_at", str(exc)))
    if len(metric.samples) < min_samples:
        issues.append(ValidationIssue(
            "error", f"{path}.samples",
            f"已知代入样本 {len(metric.samples)} 组，少于要求的 {min_samples} 组"))
    for sample_index, sample in enumerate(metric.samples):
        sample_path = f"{path}.samples[{sample_index}]"
        if not sample.label.strip():
            issues.append(ValidationIssue(
                "error", f"{sample_path}.label", "样本标签为空"))
        missing = [v for v in metric.variables if v not in sample.values]
        if missing:
            issues.append(ValidationIssue(
                "error", f"{sample_path}.values",
                f"代入值缺变量 {missing}"))
    return issues


def validate_primary_uniqueness(
        metrics: Sequence[Metric]) -> tuple[bool, list[str], list[ValidationIssue]]:
    """主指标必须恰好一个；缺失或多个都判失败，同时校验 ID 唯一。"""
    primary_ids = [m.metric_id for m in metrics if m.is_primary()]
    issues: list[ValidationIssue] = []
    if len(primary_ids) != 1:
        issues.append(ValidationIssue(
            "error", "metrics.primary",
            f"主指标数量 {len(primary_ids)}，要求恰好 1 个（当前 {primary_ids}）"))
    all_ids = [m.metric_id for m in metrics]
    if len(all_ids) != len(set(all_ids)):
        issues.append(ValidationIssue(
            "error", "metrics.metric_id", "存在重复的指标 ID"))
    return len(primary_ids) == 1 and len(all_ids) == len(set(all_ids)), \
        primary_ids, issues


def validate_pre_declaration(
        dataset: MetricsDataset) -> tuple[bool, dict[str, Any]]:
    """预先声明校验：声明时间严格早于任何结果时间戳。

    同时要求每个指标自己的声明时间也早于最早结果时间；没有结果时间戳
    时无法证明「预先」，如实判失败。
    """
    issues: list[ValidationIssue] = []
    details: dict[str, Any] = {
        "declared_at": dataset.declaration.declared_at,
        "result_count": len(dataset.result_timestamps),
    }
    try:
        declared_ts = parse_iso_timestamp(dataset.declaration.declared_at)
    except TimestampError as exc:
        issues.append(ValidationIssue(
            "error", "declaration.declared_at", str(exc)))
        return False, {"issues": [i.to_dict() for i in issues], **details}
    result_times: list[datetime] = []
    for raw in dataset.result_timestamps:
        try:
            result_times.append(parse_iso_timestamp(raw))
        except TimestampError as exc:
            issues.append(ValidationIssue(
                "error", "result_timestamps", str(exc)))
    if not dataset.result_timestamps:
        issues.append(ValidationIssue(
            "error", "result_timestamps",
            "没有结果时间戳，无法验证声明早于结果"))
    earliest = min(result_times) if result_times else None
    if earliest is not None and not declared_ts < earliest:
        issues.append(ValidationIssue(
            "error", "declaration.declared_at",
            f"声明时间 {dataset.declaration.declared_at} 未严格早于最早结果时间"))
    for metric in dataset.metrics:
        try:
            metric_ts = parse_iso_timestamp(metric.declared_at)
        except TimestampError as exc:
            issues.append(ValidationIssue(
                "error", f"metrics[{metric.metric_id}].declared_at", str(exc)))
            continue
        if earliest is not None and not metric_ts < earliest:
            issues.append(ValidationIssue(
                "error", f"metrics[{metric.metric_id}].declared_at",
                f"指标声明时间 {metric.declared_at} 未早于最早结果时间"))
    details["earliest_result"] = earliest.isoformat() if earliest else ""
    details["issues"] = [i.to_dict() for i in issues]
    return (not issues and bool(result_times)), details


def validate_variable_references(
        metrics: Sequence[Metric], allowed_names: Sequence[str],
        source_label: str) -> list[ValidationIssue]:
    """公式引用的变量必须存在于可用变量表（上游 026 或本地回退）。"""
    issues: list[ValidationIssue] = []
    allowed = set(str(n) for n in allowed_names)
    for metric in metrics:
        try:
            used = extract_variables(parse_formula(metric.formula))
        except (FormulaSyntaxError, FormulaSecurityError) as exc:
            issues.append(ValidationIssue(
                "error", f"metrics[{metric.metric_id}].formula", str(exc)))
            continue
        missing = [v for v in used if v not in allowed]
        if missing:
            issues.append(ValidationIssue(
                "error", f"metrics[{metric.metric_id}].variables",
                f"公式引用变量 {missing} 不在可用变量表（来源 {source_label}）"))
    return issues


def detect_posthoc_changes(metrics: Sequence[Metric],
                           declaration: Declaration) -> FreezeRecord:
    """内容指纹冻结 + 事后变更检测（防换指标的核心）。

    三重核对：归档指纹 vs 冻结快照复算值；冻结快照 vs 当前定义指纹；
    逐指标定义字段差异清单。任何差异都会体现在 changes 里，clean=False。
    """
    frozen = declaration.frozen_metrics
    frozen_fp = metricset_fingerprint(frozen)
    current_fp = metricset_fingerprint(metrics)
    frozen_map = {m.metric_id: m for m in frozen}
    current_map = {m.metric_id: m for m in metrics}
    changes: list[dict[str, str]] = []
    for metric_id in sorted(set(frozen_map) | set(current_map)):
        if metric_id not in current_map:
            changes.append({"metric_id": metric_id, "field": "metric",
                            "kind": "removed_after_declaration",
                            "frozen": "present", "current": "absent"})
            continue
        if metric_id not in frozen_map:
            changes.append({"metric_id": metric_id, "field": "metric",
                            "kind": "added_after_declaration",
                            "frozen": "absent", "current": "present"})
            continue
        frozen_view = _definition_view(frozen_map[metric_id])
        current_view = _definition_view(current_map[metric_id])
        for field_name in DEFINITION_FIELDS:
            if frozen_view[field_name] != current_view[field_name]:
                changes.append({
                    "metric_id": metric_id, "field": field_name,
                    "kind": "definition_changed",
                    "frozen": str(frozen_view[field_name]),
                    "current": str(current_view[field_name]),
                })
    primary_current = sorted(m.metric_id for m in metrics if m.is_primary())
    primary_current_label = (primary_current[0]
                             if len(primary_current) == 1
                             else ",".join(primary_current))
    if declaration.primary_metric_id != primary_current_label:
        changes.append({
            "metric_id": declaration.primary_metric_id,
            "field": "primary_metric_id", "kind": "primary_switched",
            "frozen": declaration.primary_metric_id,
            "current": primary_current_label,
        })
    clean = (frozen_fp == current_fp
             and not changes
             and len(frozen) == len(metrics))
    return FreezeRecord(
        frozen_fingerprint=frozen_fp,
        current_fingerprint=current_fp,
        recorded_fingerprint=declaration.recorded_fingerprint,
        primary_declared=declaration.primary_metric_id,
        primary_current=primary_current_label,
        frozen_count=len(frozen),
        current_count=len(metrics),
        changes=changes,
        clean=clean,
    )


def validate_frozen_integrity(dataset: MetricsDataset,
                              freeze: FreezeRecord) -> list[ValidationIssue]:
    """校验归档指纹与冻结快照复算值一致，确认冻结记录本身未被改动。"""
    issues: list[ValidationIssue] = []
    recorded = dataset.declaration.recorded_fingerprint
    if not recorded:
        issues.append(ValidationIssue(
            "error", "declaration.recorded_fingerprint",
            "缺注册时归档的内容指纹"))
    elif recorded != freeze.frozen_fingerprint:
        issues.append(ValidationIssue(
            "error", "declaration.recorded_fingerprint",
            "归档指纹与冻结快照复算值不一致，冻结记录存在变更"))
    if not dataset.declaration.frozen_metrics:
        issues.append(ValidationIssue(
            "error", "declaration.frozen_metrics",
            "预注册冻结快照为空，无法做防换指标比对"))
    return issues


def validate_approval(approval: Approval,
                      dataset: MetricsDataset) -> list[ValidationIssue]:
    """人工审批记录的字段完整性、时序与覆盖范围校验（不代替人批准）。"""
    issues: list[ValidationIssue] = []
    if not approval.approver.strip():
        issues.append(ValidationIssue(
            "error", "approval.approver", "审批人为空"))
    if approval.method not in APPROVAL_METHODS:
        issues.append(ValidationIssue(
            "error", "approval.method",
            f"审批方式 {approval.method!r} 不在允许集合内"))
    if not approval.approved_at.strip():
        issues.append(ValidationIssue(
            "error", "approval.approved_at", "审批时间为空"))
    else:
        try:
            approved_ts = parse_iso_timestamp(approval.approved_at)
            declared_ts = parse_iso_timestamp(dataset.declaration.declared_at)
            if not declared_ts <= approved_ts:
                issues.append(ValidationIssue(
                    "error", "approval.approved_at",
                    "审批时间早于预注册声明时间，时序不自洽"))
            earliest = earliest_timestamp(dataset.result_timestamps)
            if earliest is not None and not approved_ts < earliest:
                issues.append(ValidationIssue(
                    "error", "approval.approved_at",
                    "审批时间未早于最早结果时间"))
        except TimestampError as exc:
            issues.append(ValidationIssue(
                "error", "approval.approved_at", str(exc)))
    if not approval.evidence_ref.strip():
        issues.append(ValidationIssue(
            "error", "approval.evidence_ref", "审批佐证引用为空"))
    expected_ids = {m.metric_id for m in dataset.metrics}
    covered = set(approval.covered_metric_ids)
    if not expected_ids.issubset(covered):
        issues.append(ValidationIssue(
            "error", "approval.covered_metric_ids",
            f"审批覆盖 {sorted(covered)}，未覆盖全部指标 {sorted(expected_ids)}"))
    return issues


_EXCEPTION_BY_PROBE: dict[str, type[BaseException]] = {
    "division_by_zero": FormulaDivisionByZero,
    "security": FormulaSecurityError,
    "syntax": FormulaSyntaxError,
}


def run_formula_probes(probes: Sequence[FormulaProbe]) -> list[dict[str, Any]]:
    """执行安全/除零探针，记录每条是否按预期触发对应领域异常。"""
    rows: list[dict[str, Any]] = []
    for probe in probes:
        expected_type = _EXCEPTION_BY_PROBE.get(probe.expect_exception)
        observed = "no_exception"
        intercepted = False
        if expected_type is None:
            rows.append({
                "probe_id": probe.probe_id, "formula": probe.formula,
                "expect_exception": probe.expect_exception,
                "intercepted": False,
                "observed_exception": "unknown_expectation",
                "detail": f"未知预期异常种类 {probe.expect_exception!r}",
            })
            continue
        try:
            evaluate_formula(probe.formula, probe.values)
        except expected_type as exc:
            observed = type(exc).__name__
            intercepted = True
        except Exception as exc:  # noqa: BLE001
            observed = type(exc).__name__
        rows.append({
            "probe_id": probe.probe_id, "formula": probe.formula,
            "expect_exception": probe.expect_exception,
            "intercepted": intercepted,
            "observed_exception": observed,
            "detail": probe.note,
        })
    return rows


# ---------------------------------------------------------------------------
# 9. 上游变量表解析、配置、输入装载与聚合分析
# ---------------------------------------------------------------------------


def _names_from_sequence(sequence: Sequence[Any]) -> list[str]:
    """从「对象数组 / 字符串数组」里提取变量名，兼容多种上游字段命名。"""
    names: list[str] = []
    for item in sequence:
        if isinstance(item, Mapping):
            for key in ("name", "variable", "variable_name", "id"):
                if key in item and str(item[key]).strip():
                    names.append(str(item[key]).strip())
                    break
        elif isinstance(item, str) and item.strip():
            names.append(item.strip())
    return names


def extract_upstream_variable_names(payload: Any) -> list[str]:
    """解析 026 变量表 JSON，返回其中登记的变量名（去重排序）。"""
    names: list[str] = []
    if isinstance(payload, Mapping):
        for key in ("variables", "variable_table", "rows"):
            if isinstance(payload.get(key), (list, tuple)):
                names.extend(_names_from_sequence(payload[key]))
        if not names and str(payload.get("name", "")).strip():
            names.append(str(payload["name"]).strip())
    elif isinstance(payload, (list, tuple)):
        names.extend(_names_from_sequence(payload))
    return sorted(set(n for n in names if n))


def build_variable_source(upstream_names: Sequence[str],
                          local_names: Sequence[str], *,
                          upstream_available: bool) -> dict[str, Any]:
    """决定公式变量引用校验所依据的变量表来源，并如实记录来源标签。

    上游可用时以其为准并列出本地有而上游缺的变量；上游缺失时回退本地
    变量表，note 明确写出「无法与上游交叉核验」，不把缺失伪装成通过。
    """
    local = sorted(set(str(n) for n in local_names if str(n).strip()))
    if upstream_available:
        upstream = sorted(set(str(n) for n in upstream_names
                              if str(n).strip()))
        return {
            "source_label": "UPSTREAM_026",
            "allowed_names": upstream,
            "note": "上游 026 变量表可用，公式变量引用已与其交叉核验",
            "upstream_available": True,
            "upstream_count": len(upstream),
            "local_count": len(local),
            "missing_from_upstream": sorted(set(local) - set(upstream)),
        }
    return {
        "source_label": "LOCAL_REGISTRY_FALLBACK",
        "allowed_names": local,
        "note": ("上游 026 变量表产物不存在或不可解析，无法与上游交叉核验；"
                 "改用本步输入自带变量表完成公式变量引用校验（如实记录，不编造上游）"),
        "upstream_available": False,
        "upstream_count": 0,
        "local_count": len(local),
        "missing_from_upstream": [],
    }


def resolve_variable_source(ctx: Any,
                            local_names: Sequence[str]) -> dict[str, Any]:
    """尝试读取可选上游 026 变量表，交给 build_variable_source 定源。"""
    upstream_names: list[str] = []
    upstream_available = False
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    if view is not None:
        try:
            payload = view.json(UPSTREAM_VARIABLE_FILE)
            upstream_names = extract_upstream_variable_names(payload)
            upstream_available = bool(upstream_names)
        except (MissingInputError, ValueError, OSError, KeyError, TypeError):
            upstream_available = False
    return build_variable_source(upstream_names, local_names,
                                 upstream_available=upstream_available)


def var_dimension_map(dataset: MetricsDataset) -> dict[str, dict[str, int]]:
    """把变量表转成 变量名 -> 量纲映射 的查表结构。"""
    return {v.name: dict(v.dimension) for v in dataset.variables}


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "value_tolerance": float(ctx.config_value(
            "027_value_tolerance", DEFAULT_VALUE_TOLERANCE)),
        "min_metrics": int(ctx.config_value(
            "027_min_metrics", DEFAULT_MIN_METRICS)),
        "max_metrics": int(ctx.config_value(
            "027_max_metrics", DEFAULT_MAX_METRICS)),
        "min_samples_per_metric": int(ctx.config_value(
            "027_min_samples_per_metric", DEFAULT_MIN_SAMPLES_PER_METRIC)),
        "require_predeclaration": bool(ctx.config_value(
            "027_require_predeclaration", DEFAULT_REQUIRE_PREDECLARATION)),
        "allow_local_variable_fallback": bool(ctx.config_value(
            "027_allow_local_variable_fallback",
            DEFAULT_ALLOW_LOCAL_VARIABLE_FALLBACK)),
        "require_approval": bool(ctx.config_value(
            "027_require_approval", DEFAULT_REQUIRE_APPROVAL)),
    }


def load_dataset(ctx: Any,
                 config: Mapping[str, Any]) -> tuple[MetricsDataset, dict[str, Any]]:
    """装载并结构化输入材料（唯一入口是 ctx.require_input）。

    selftest 模式额外核对 synthetic / notice 标记；缺输入由框架抛
    EvidenceError 阻塞，本函数不提供任何兜底数据。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise MetricSchemaError("027_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if not bool(payload.get("synthetic", False)):
            raise MetricSchemaError("自检材料必须显式标记 synthetic=true")
        if normalize_whitespace(payload.get("notice", "")) != SELFTEST_NOTICE:
            raise MetricSchemaError("自检材料的 notice 声明不完整或不一致")
    raw_variables = payload.get("variables")
    if not isinstance(raw_variables, list):
        raise MetricSchemaError("027_input.json 缺 variables 数组")
    raw_metrics = payload.get("metrics")
    if not isinstance(raw_metrics, list):
        raise MetricSchemaError("027_input.json 缺 metrics 数组")
    variables = [VariableSpec.from_dict(v) if isinstance(v, Mapping)
                 else VariableSpec() for v in raw_variables]
    metrics = [Metric.from_dict(m) if isinstance(m, Mapping) else Metric()
               for m in raw_metrics]
    declaration = Declaration.from_dict(payload.get("declaration", {}))
    approval = Approval.from_dict(payload.get("approval", {}))
    raw_probes = payload.get("formula_probes", [])
    probes = [FormulaProbe.from_dict(p) for p in raw_probes] \
        if isinstance(raw_probes, list) else []
    raw_ts = payload.get("result_timestamps", [])
    timestamps = [str(t) for t in raw_ts] \
        if isinstance(raw_ts, (list, tuple)) else []
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    dataset = MetricsDataset(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(payload.get("notice", "")),
        data_origin=origin,
        variables=variables,
        metrics=metrics,
        declaration=declaration,
        approval=approval,
        formula_probes=probes,
        result_timestamps=timestamps,
        config=dict(config),
    )
    source = resolve_variable_source(ctx, [v.name for v in dataset.variables])
    dataset.upstream_source = source["source_label"]
    dataset.upstream_note = source["note"]
    return dataset, source


def analyze_dataset(dataset: MetricsDataset, source: Mapping[str, Any],
                    config: Mapping[str, Any]) -> dict[str, Any]:
    """把本步全部校验与复算跑一遍，汇成一份可供渲染/验收使用的结果包。"""
    issues: list[ValidationIssue] = []
    for index, metric in enumerate(dataset.metrics):
        issues.extend(validate_metric_schema(
            metric, index,
            min_samples=int(config["min_samples_per_metric"])))
    primary_ok, primary_ids, primary_issues = validate_primary_uniqueness(
        dataset.metrics)
    issues.extend(primary_issues)
    if not (int(config["min_metrics"]) <= len(dataset.metrics)
            <= int(config["max_metrics"])):
        issues.append(ValidationIssue(
            "error", "metrics",
            f"指标数 {len(dataset.metrics)} 不在 "
            f"[{config['min_metrics']}, {config['max_metrics']}] 内"))
    if not source["allowed_names"]:
        issues.append(ValidationIssue(
            "error", "variables", "可用变量表为空，无法校验公式变量引用"))
    issues.extend(validate_variable_references(
        dataset.metrics, source["allowed_names"], source["source_label"]))
    varmap = var_dimension_map(dataset)
    for metric in dataset.metrics:
        issues.extend(check_dimension_consistency(metric, varmap))
        issues.extend(check_direction_consistency([metric]))
    predecl_ok, predecl_details = validate_pre_declaration(dataset)
    if config["require_predeclaration"] and not predecl_ok:
        for item in predecl_details.get("issues", []):
            issues.append(ValidationIssue(
                "error", str(item.get("path", "predeclaration")),
                str(item.get("message", "预先声明时序不成立"))))
    freeze = detect_posthoc_changes(dataset.metrics, dataset.declaration)
    issues.extend(validate_frozen_integrity(dataset, freeze))
    if not freeze.clean:
        issues.append(ValidationIssue(
            "error", "declaration.frozen_metrics",
            f"检测到 {len(freeze.changes)} 处事后定义变更（防换指标）"))
    approval_issues = validate_approval(dataset.approval, dataset)
    if config["require_approval"]:
        issues.extend(approval_issues)
    outcomes: list[EvaluationOutcome] = []
    for metric in dataset.metrics:
        outcomes.extend(evaluate_metric_samples(
            metric, float(config["value_tolerance"])))
    for outcome in outcomes:
        if not outcome.matched:
            issues.append(ValidationIssue(
                "error", f"eval[{outcome.metric_id}/{outcome.sample_label}]",
                f"代入复算与参考值不一致："
                f"{outcome.error or ('绝对误差 ' + str(outcome.abs_error))}"))
    probe_rows = run_formula_probes(dataset.formula_probes)
    for row in probe_rows:
        if not row["intercepted"]:
            issues.append(ValidationIssue(
                "error", f"probe[{row['probe_id']}]",
                f"安全探针未按预期拦截（观察到 {row['observed_exception']}）"))
    canonical_forms = {m.metric_id: canonicalize_formula(m.formula)
                       for m in dataset.metrics}
    idempotent = all(canonicalize_formula(form) == form
                     for form in canonical_forms.values())
    if not idempotent:
        issues.append(ValidationIssue(
            "error", "formula.normalization", "公式规范化不满足幂等"))
    dedupe = deduplicate_formulas(dataset.metrics)
    return {
        "issues": issues,
        "primary_ok": primary_ok,
        "primary_ids": primary_ids,
        "predecl_ok": predecl_ok,
        "predecl_details": predecl_details,
        "freeze": freeze,
        "approval_issues": approval_issues,
        "outcomes": outcomes,
        "probe_rows": probe_rows,
        "canonical_forms": canonical_forms,
        "idempotent": idempotent,
        "dedupe": dedupe,
        "variable_source": dict(source),
    }


# ---------------------------------------------------------------------------
# 10. 产物渲染：主产物 Markdown + 结构化 JSON + CSV + 冻结/核验/自测记录
# ---------------------------------------------------------------------------


def render_metric_rows(dataset: MetricsDataset,
                       bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把指标字典渲染成 CSV 行，含规范式、量纲标签与定义指纹。"""
    rows: list[dict[str, Any]] = []
    for metric in dataset.metrics:
        rows.append({
            "metric_id": metric.metric_id,
            "name": metric.name,
            "formula": metric.formula,
            "canonical_formula": bundle["canonical_forms"].get(
                metric.metric_id, ""),
            "variables": ",".join(metric.variables),
            "unit": metric.unit,
            "expected_dimension": dimension_label(metric.expected_dimension),
            "direction": metric.direction,
            "metric_type": metric.metric_type,
            "version": metric.version,
            "declared_at": metric.declared_at,
            "range_min": metric.range_min,
            "range_max": metric.range_max,
            "sample_count": len(metric.samples),
            "definition_fingerprint": metric_definition_fingerprint(metric),
        })
    return rows


def render_evaluation_rows(
        outcomes: Sequence[EvaluationOutcome]) -> list[dict[str, Any]]:
    """把逐样本代入复算结果渲染成 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for outcome in outcomes:
        rows.append({
            "metric_id": outcome.metric_id,
            "sample_label": outcome.sample_label,
            "values": io.dumps_json(outcome.values, pretty=False),
            "computed": outcome.computed,
            "expected": outcome.expected,
            "abs_error": outcome.abs_error,
            "matched": outcome.matched,
            "error": outcome.error,
        })
    return rows


def render_probe_rows(
        probe_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把安全/除零探针结果整理成与 PROBE_CSV_FIELDS 对齐的 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for row in probe_rows:
        rows.append({
            "probe_id": row.get("probe_id", ""),
            "formula": row.get("formula", ""),
            "expect_exception": row.get("expect_exception", ""),
            "intercepted": bool(row.get("intercepted", False)),
            "observed_exception": row.get("observed_exception", ""),
            "detail": row.get("detail", ""),
        })
    return rows


def render_structured_payload(dataset: MetricsDataset,
                              bundle: Mapping[str, Any]) -> dict[str, Any]:
    """结构化 JSON：指标字典全量 + 分析结果 + 复算 + 探针，可 JSON 往返。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "dataset": dataset.to_dict(),
        "analysis": {
            "primary_ok": bool(bundle["primary_ok"]),
            "primary_ids": list(bundle["primary_ids"]),
            "predecl_ok": bool(bundle["predecl_ok"]),
            "predecl_details": bundle["predecl_details"],
            "freeze": bundle["freeze"].to_dict(),
            "canonical_forms": dict(bundle["canonical_forms"]),
            "normalization_idempotent": bool(bundle["idempotent"]),
            "deduplication": dict(bundle["dedupe"]),
            "variable_source": dict(bundle["variable_source"]),
            "issues": [issue.to_dict() for issue in bundle["issues"]],
            "approval_issues": [issue.to_dict()
                                for issue in bundle["approval_issues"]],
        },
        "evaluations": [outcome.to_dict() for outcome in bundle["outcomes"]],
        "formula_probes": [dict(row) for row in bundle["probe_rows"]],
    }


def render_freeze_payload(dataset: MetricsDataset,
                          bundle: Mapping[str, Any]) -> dict[str, Any]:
    """内容指纹冻结记录：归档/冻结/当前三重指纹 + 逐指标比对。"""
    freeze: FreezeRecord = bundle["freeze"]
    frozen_map = {m.metric_id: m
                  for m in dataset.declaration.frozen_metrics}
    per_metric: list[dict[str, Any]] = []
    for metric in sorted(dataset.metrics, key=lambda item: item.metric_id):
        frozen_metric = frozen_map.get(metric.metric_id)
        current_fp = metric_definition_fingerprint(metric)
        frozen_fp = (metric_definition_fingerprint(frozen_metric)
                     if frozen_metric is not None else "")
        per_metric.append({
            "metric_id": metric.metric_id,
            "current_definition_fingerprint": current_fp,
            "frozen_definition_fingerprint": frozen_fp,
            "unchanged": bool(frozen_metric) and frozen_fp == current_fp,
        })
    return {
        "step": STEP_NUM,
        "protocol_id": dataset.declaration.protocol_id,
        "declared_at": dataset.declaration.declared_at,
        "primary_declared": freeze.primary_declared,
        "primary_current": freeze.primary_current,
        "recorded_fingerprint": freeze.recorded_fingerprint,
        "frozen_fingerprint": freeze.frozen_fingerprint,
        "current_fingerprint": freeze.current_fingerprint,
        "frozen_count": freeze.frozen_count,
        "current_count": freeze.current_count,
        "changes": [dict(change) for change in freeze.changes],
        "clean": bool(freeze.clean),
        "per_metric": per_metric,
        "statement": (
            "指纹对定义性字段（名称/规范公式/变量/单位/量纲/方向/主次/版本）"
            "复算；归档指纹校验冻结快照本身，冻结与当前指纹比对防止事后换指标"),
    }


def render_verification_payload(dataset: MetricsDataset,
                                bundle: Mapping[str, Any]) -> dict[str, Any]:
    """核验明细：变量来源、逐项校验问题、量纲/方向、规范化与探针。"""
    issues: list[ValidationIssue] = bundle["issues"]
    varmap = var_dimension_map(dataset)
    dimension_rows: list[dict[str, Any]] = []
    for metric in dataset.metrics:
        try:
            inferred = infer_dimension(parse_formula(metric.formula), varmap)
            dimension_rows.append({
                "metric_id": metric.metric_id,
                "inferred_dimension": dimension_label(inferred),
                "declared_dimension": dimension_label(metric.expected_dimension),
                "consistent": dimension_equal(inferred,
                                              metric.expected_dimension),
                "error": "",
            })
        except (FormulaSyntaxError, FormulaSecurityError,
                MetricSchemaError) as exc:
            dimension_rows.append({
                "metric_id": metric.metric_id,
                "inferred_dimension": "",
                "declared_dimension": dimension_label(metric.expected_dimension),
                "consistent": False,
                "error": str(exc),
            })
    direction_rows = [
        {
            "metric_id": metric.metric_id,
            "direction": metric.direction,
            "direction_label": DIRECTION_LABELS.get(metric.direction,
                                                    "非法方向"),
            "optimum_boundary": interpret_optimum(metric),
            "valid": validate_direction(metric.direction),
        }
        for metric in dataset.metrics
    ]
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "acceptance_criteria": spec_of(STEP_NUM).acceptance,
        "upstream": dict(bundle["variable_source"]),
        "primary_uniqueness": {
            "ok": bool(bundle["primary_ok"]),
            "primary_ids": list(bundle["primary_ids"]),
        },
        "predeclaration": bundle["predecl_details"],
        "freeze": bundle["freeze"].to_dict(),
        "dimension_checks": dimension_rows,
        "direction_checks": direction_rows,
        "canonical_forms": dict(bundle["canonical_forms"]),
        "normalization_idempotent": bool(bundle["idempotent"]),
        "deduplication": dict(bundle["dedupe"]),
        "security_probes": [dict(row) for row in bundle["probe_rows"]],
        "issues": [issue.to_dict() for issue in issues],
        "error_count": sum(1 for issue in issues if issue.level == "error"),
        "warning_count": sum(1 for issue in issues
                             if issue.level == "warning"),
        "statement": (
            "离线可复算校验：公式白名单解析、变量引用、量纲方向、预先声明时序、"
            "指纹冻结与事后变更、逐样本代入复算；标识符与自测材料均标注来源层级"),
    }


def render_self_test_payload(
        cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录：逐用例名称、通过与否、实际值与期望值。"""
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def render_markdown(dataset: MetricsDataset,
                    bundle: Mapping[str, Any],
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染主产物 027_metrics.md：指标字典 + 全部可复核校验记录。

    报告内容全部来自输入材料与真实计算结果；程序不补写研究判断，
    自检材料的合成属性与上游来源层级都显式写出。
    """
    freeze: FreezeRecord = bundle["freeze"]
    source: Mapping[str, Any] = bundle["variable_source"]
    outcomes: list[EvaluationOutcome] = bundle["outcomes"]
    primary_id = (bundle["primary_ids"][0]
                  if bundle["primary_ids"] else "（无）")
    lines: list[str] = []
    lines.append("# 027 指标定义与计算公式记录")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 变量表来源：{source['source_label']}"
                 f"（上游可用：{'是' if source['upstream_available'] else '否'}）")
    lines.append(f"- 预注册协议：{dataset.declaration.protocol_id or '（未提供）'}")
    lines.append(f"- 预注册声明时间：{dataset.declaration.declared_at}")
    lines.append(f"- 主指标（预先声明）：{dataset.declaration.primary_metric_id}")
    lines.append(f"- 当前主指标：{freeze.primary_current}")
    lines.append(f"- 结果时间戳数量：{len(dataset.result_timestamps)}")
    lines.append(f"- 复算容差：{config['value_tolerance']}")
    lines.append(f"- 数据声明：{dataset.notice or '（无）'}")
    lines.append("")
    lines.append("> 本文件由程序渲染。指标名称、公式、代入值、预注册声明与审批记录"
                 "均来自输入材料；程序只做解析、白名单求值、指纹冻结与验收，"
                 "不代写研究判断。自检合成材料的产物不是科研证据。")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("## 1. 指标字典")
    lines.append("")
    for metric in dataset.metrics:
        lines.append(f"### {metric.metric_id} · {metric.name}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "值"],
            [
                ["指标 ID", metric.metric_id],
                ["名称", metric.name],
                ["公式", f"`{metric.formula}`"],
                ["规范化公式", f"`{bundle['canonical_forms'].get(metric.metric_id, '')}`"],
                ["变量引用", ", ".join(metric.variables)],
                ["单位", metric.unit],
                ["期望量纲", dimension_label(metric.expected_dimension)],
                ["方向", f"{metric.direction}（{DIRECTION_LABELS.get(metric.direction, '非法方向')}）"],
                ["主次标记", metric.metric_type],
                ["版本", metric.version],
                ["预先声明时间戳", metric.declared_at],
                ["取值范围", f"[{metric.range_min}, {metric.range_max}]"],
                ["目标边界", interpret_optimum(metric)],
                ["定义指纹", metric_definition_fingerprint(metric)],
                ["备注", metric.notes or "（无）"],
            ],
        ))
        lines.append("**已知代入值与参考值复算**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["样本", "代入值", "程序复算", "参考值", "绝对误差", "是否一致"],
            [
                [outcome.sample_label,
                 io.dumps_json(outcome.values, pretty=False),
                 outcome.computed if outcome.computed is not None else "错误",
                 outcome.expected,
                 outcome.abs_error if outcome.abs_error is not None else "—",
                 "是" if outcome.matched else "否"]
                for outcome in outcomes
                if outcome.metric_id == metric.metric_id
            ],
        ))
    lines.append("## 2. 主指标唯一性与预先声明")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["当前 primary 数量", len(bundle["primary_ids"])],
            ["当前 primary 列表", ", ".join(bundle["primary_ids"]) or "（无）"],
            ["声明主指标", dataset.declaration.primary_metric_id],
            ["唯一性通过", "是" if bundle["primary_ok"] else "否"],
            ["声明时间", dataset.declaration.declared_at],
            ["最早结果时间", bundle["predecl_details"].get("earliest_result", "")],
            ["结果时间戳数量", len(dataset.result_timestamps)],
            ["预先声明成立", "是" if bundle["predecl_ok"] else "否"],
        ],
    ))
    lines.append("## 3. 内容指纹冻结与事后变更检测")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["注册归档指纹", freeze.recorded_fingerprint],
            ["冻结快照复算指纹", freeze.frozen_fingerprint],
            ["当前定义复算指纹", freeze.current_fingerprint],
            ["冻结指标数", freeze.frozen_count],
            ["当前指标数", freeze.current_count],
            ["声明主指标", freeze.primary_declared],
            ["当前主指标", freeze.primary_current],
            ["事后变更条数", len(freeze.changes)],
            ["冻结一致（未换指标）", "是" if freeze.clean else "否"],
        ],
    ))
    if freeze.changes:
        lines.append(io.markdown_table(
            ["指标", "字段", "变更类型", "冻结值", "当前值"],
            [[c.get("metric_id", ""), c.get("field", ""),
              c.get("kind", ""), c.get("frozen", ""), c.get("current", "")]
             for c in freeze.changes],
        ))
    else:
        lines.append("逐指标定义字段比对未发现差异。")
        lines.append("")
    lines.append("## 4. 量纲与方向一致性")
    lines.append("")
    varmap = var_dimension_map(dataset)
    lines.append(io.markdown_table(
        ["指标", "公式推导量纲", "声明量纲", "一致", "方向", "解读", "目标边界"],
        [
            [metric.metric_id,
             dimension_label(infer_dimension(
                 parse_formula(metric.formula), varmap)),
             dimension_label(metric.expected_dimension),
             "是" if dimension_equal(
                 infer_dimension(parse_formula(metric.formula), varmap),
                 metric.expected_dimension) else "否",
             metric.direction,
             DIRECTION_LABELS.get(metric.direction, "非法方向"),
             interpret_optimum(metric)]
            for metric in dataset.metrics
        ],
    ))
    lines.append("## 5. 公式代入复算汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "样本", "程序复算", "参考值", "绝对误差", "是否一致", "错误"],
        [[o.metric_id, o.sample_label,
          o.computed if o.computed is not None else "错误",
          o.expected,
          o.abs_error if o.abs_error is not None else "—",
          "是" if o.matched else "否", o.error or "（无）"]
         for o in outcomes],
    ))
    lines.append("## 6. 公式安全与除零探针")
    lines.append("")
    lines.append(io.markdown_table(
        ["探针", "公式", "预期异常", "已拦截", "实际异常", "说明"],
        [[row["probe_id"], f"`{row['formula']}`",
          row["expect_exception"],
          "是" if row["intercepted"] else "否",
          row["observed_exception"], row["detail"]]
         for row in bundle["probe_rows"]],
    ))
    lines.append("## 7. 公式等价归一化与去重")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "规范化公式", "规范化指纹"],
        [[metric.metric_id,
          f"`{bundle['canonical_forms'].get(metric.metric_id, '')}`",
          formula_fingerprint(metric.formula)]
         for metric in dataset.metrics],
    ))
    lines.append(f"- 规范化幂等：{'是' if bundle['idempotent'] else '否'}")
    lines.append(f"- 等价分组数：{bundle['dedupe']['group_count']}；"
                 f"重复定义组数：{bundle['dedupe']['duplicate_group_count']}")
    lines.append("")
    lines.append("## 8. 变量表来源与逐条校验问题")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "值"],
        [
            ["来源标签", source["source_label"]],
            ["上游变量数", source["upstream_count"]],
            ["本地变量数", source["local_count"]],
            ["可用变量数", len(source["allowed_names"])],
            ["本地有而上游缺", ", ".join(source["missing_from_upstream"]) or "（无）"],
            ["来源说明", source["note"]],
        ],
    ))
    if bundle["issues"]:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[issue.level, issue.path, issue.message]
             for issue in bundle["issues"]],
        ))
    else:
        lines.append("无校验问题。")
        lines.append("")
    lines.append("## 9. 人工审批记录（requires_human）")
    lines.append("")
    approval = dataset.approval
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["审批人", approval.approver],
            ["方式", approval.method],
            ["审批时间", approval.approved_at],
            ["佐证引用", approval.evidence_ref],
            ["意见", approval.statement or "（无）"],
            ["覆盖指标", ", ".join(approval.covered_metric_ids) or "（无）"],
            ["记录校验问题数", len(bundle["approval_issues"])],
        ],
    ))
    lines.append("## 10. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[check.name, "是" if check.passed else "否",
          check.detail or check.evidence, check.evidence]
         for check in checks],
    ))
    lines.append("## 11. 口径说明")
    lines.append("")
    lines.append("- 公式仅允许 `+ - * / ( )`、数字与变量引用；不使用 "
                 "`eval`，未知构造一律拒绝并在探针中复核。")
    lines.append("- 内容指纹对定义性字段复算，归档指纹校验冻结快照本身；"
                 "冻结与当前指纹比对用于发现事后更换主指标或改写公式。")
    lines.append("- 上游 026 变量表缺失时不阻塞、不编造，改用本步变量表完成"
                 "公式变量引用校验，并在上方如实写出来源层级。")
    lines.append("- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 "
                 "SYNTHETIC 的材料；其产物不是科研结论，仅用于验证代码路径"
                 "真实可执行。")
    lines.append("- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；"
                 "缺输入时步骤被阻塞，程序不生成任何替代内容。")
    lines.append("- 程序只校验审批记录的完整性与时序，不代替人对预注册"
                 "声明做批准；进度账本由框架推进到「待验证」，"
                 "「已完成」须人工确认。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试，覆盖本模块全部关键函数。

    所有具体公式、代入值、参考值与时间戳都定义在本函数体内部，仅供测试
    使用，不参与任何产物渲染或运行时判定。
    """
    def mk_metric(mid: str, formula: str, variables: Sequence[str], *,
                  mtype: str = "secondary",
                  direction: str = "higher_is_better",
                  version: str = "1.0",
                  unit: str = "ratio",
                  dim: Mapping[str, int] | None = None,
                  samples: Sequence[MetricSample] | None = None,
                  declared: str = "2026-01-05T09:00:00+00:00") -> Metric:
        return Metric(
            metric_id=mid, name="指标" + mid, formula=formula,
            variables=list(variables), unit=unit,
            expected_dimension=dict(dim or {}), direction=direction,
            metric_type=mtype, version=version, declared_at=declared,
            samples=list(samples or []), notes="自检构造",
        )

    cases: list[dict[str, Any]] = []

    # --- 规格与枚举 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("direction_enum_contains_higher",
                       "higher_is_better" in DIRECTIONS, True))
    cases.append(_case("metric_type_enum",
                       sorted(METRIC_TYPES), ["primary", "secondary"]))
    cases.append(_case("operators_enum",
                       sorted(FORMULA_OPERATORS), ["*", "+", "-", "/"]))

    # --- 时间戳 ---
    cases.append(_case("parse_iso_z",
                       parse_iso_timestamp("2026-01-05T09:00:00Z").isoformat(),
                       "2026-01-05T09:00:00+00:00"))
    cases.append(_case("parse_iso_offset",
                       parse_iso_timestamp("2026-01-05T09:00:00+08:00")
                       .utcoffset().total_seconds(), 28800.0))
    cases.append(_case("parse_date_only",
                       parse_iso_timestamp("2026-01-05").isoformat(),
                       "2026-01-05T00:00:00+00:00"))
    cases.append(_case("parse_bad_timestamp",
                       _expect_raises(
                           lambda: parse_iso_timestamp("not-a-time"),
                           TimestampError), True))
    cases.append(_case("timestamp_strict_before_true",
                       timestamp_strictly_before(
                           "2026-01-01T00:00:00Z",
                           "2026-02-01T00:00:00Z"), True))
    cases.append(_case("timestamp_strict_before_false",
                       timestamp_strictly_before(
                           "2026-03-01T00:00:00Z",
                           "2026-02-01T00:00:00Z"), False))
    cases.append(_case("earliest_timestamp",
                       earliest_timestamp([
                           "2026-05-01T00:00:00Z",
                           "2026-02-01T00:00:00Z"]).isoformat(),
                       "2026-02-01T00:00:00+00:00"))
    cases.append(_case("earliest_timestamp_empty",
                       earliest_timestamp([]), None))

    # --- 词法与语法 ---
    cases.append(_case("tokenize_kinds",
                       [t.kind for t in tokenize_formula("(a+b)/c")],
                       ["LPAREN", "VAR", "OP", "VAR", "RPAREN",
                        "OP", "VAR", "END"]))
    cases.append(_case("tokenize_decimal_number",
                       [t.value for t in tokenize_formula("3.5*x")],
                       ["3.5", "*", "x", ""]))
    cases.append(_case("tokenize_reject_attribute",
                       _expect_raises(
                           lambda: tokenize_formula("a.__class__"),
                           FormulaSecurityError), True))
    cases.append(_case("tokenize_reject_semicolon",
                       _expect_raises(
                           lambda: tokenize_formula("a+b;c"),
                           FormulaSecurityError), True))
    cases.append(_case("tokenize_reject_exponent",
                       _expect_raises(
                           lambda: tokenize_formula("1e5"),
                           FormulaSecurityError), True))
    cases.append(_case("tokenize_reject_empty",
                       _expect_raises(
                           lambda: tokenize_formula("   "),
                           FormulaSyntaxError), True))
    cases.append(_case("formula_charset_ok",
                       formula_charset_ok("(a+b)/c"), True))
    cases.append(_case("formula_charset_bad",
                       formula_charset_ok("a[0]"), False))
    cases.append(_case("parse_precedence",
                       evaluate_formula("2+3*4", {}), 14.0))
    cases.append(_case("parse_parentheses",
                       evaluate_formula("(2+3)*4", {}), 20.0))
    cases.append(_case("parse_left_associative",
                       evaluate_formula("20/5/2", {}), 2.0))
    cases.append(_case("parse_unary_minus",
                       evaluate_formula("-a+b", {"a": 3, "b": 8}), 5.0))
    cases.append(_case("parse_double_negation",
                       evaluate_formula("--a", {"a": 7}), 7.0))
    cases.append(_case("parse_missing_paren",
                       _expect_raises(
                           lambda: parse_formula("(a+b"),
                           FormulaSyntaxError), True))
    cases.append(_case("parse_adjacent_operands",
                       _expect_raises(
                           lambda: parse_formula("a b"),
                           FormulaSyntaxError), True))
    cases.append(_case("extract_variables_sorted",
                       extract_variables(
                           parse_formula("(tp+tn)/(tp+tn+fp+fn)")),
                       ["fn", "fp", "tn", "tp"]))
    cases.append(_case("ast_leaf_count",
                       ast_leaf_count(parse_formula("(a+b)/c")), 3))

    # --- 安全求值与参考值比对 ---
    cases.append(_case("eval_known_ab_over_c",
                       evaluate_formula("(a+b)/c", {"a": 2, "b": 4, "c": 3}),
                       2.0))
    cases.append(_case("eval_known_ratio",
                       evaluate_formula(
                           "(tp+tn)/(tp+tn+fp+fn)",
                           {"tp": 40, "tn": 35, "fp": 10, "fn": 15}),
                       0.75))
    cases.append(_case("eval_known_percent",
                       evaluate_formula("errors/total*100",
                                        {"errors": 5, "total": 200}),
                       2.5))
    cases.append(_case("division_by_zero_probe",
                       _expect_raises(
                           lambda: evaluate_formula(
                               "(a+b)/(c-c)",
                               {"a": 2, "b": 4, "c": 3}),
                           FormulaDivisionByZero), True))
    cases.append(_case("division_by_zero_literal",
                       _expect_raises(
                           lambda: evaluate_formula("x/0", {"x": 1}),
                           FormulaDivisionByZero), True))
    cases.append(_case("missing_variable",
                       _expect_raises(
                           lambda: evaluate_formula("a+b", {"a": 1}),
                           FormulaEvaluationError), True))
    cases.append(_case("boolean_value_rejected",
                       _expect_raises(
                           lambda: evaluate_formula("a+1", {"a": True}),
                           FormulaEvaluationError), True))
    sample_metric = mk_metric(
        "S1", "(a+b)/c", ["a", "b", "c"],
        samples=[MetricSample("t1", {"a": 2, "b": 4, "c": 3}, 2.0, "用例")])
    sample_outcomes = evaluate_metric_samples(sample_metric, 1e-9)
    cases.append(_case("evaluate_metric_samples_matched",
                       sample_outcomes[0].matched, True))
    cases.append(_case("evaluate_metric_samples_value",
                       sample_outcomes[0].computed, 2.0))

    # --- 规范化 / 指纹 / 去重 ---
    cases.append(_case("canonical_whitespace",
                       canonicalize_formula("( a + b ) / c"), "(a+b)/c"))
    cases.append(_case("canonical_commutative",
                       canonicalize_formula("b+a"),
                       canonicalize_formula("a+b")))
    cases.append(_case("canonical_idempotent",
                       canonicalize_formula(
                           canonicalize_formula("(a+b)/c")),
                       canonicalize_formula("(a+b)/c")))
    cases.append(_case("const_fold_arithmetic",
                       canonicalize_formula("2+3*4"), "14"))
    cases.append(_case("const_fold_unit",
                       canonicalize_formula("x*1+0"), "x"))
    cases.append(_case("canonical_paren_preserved",
                       canonicalize_formula("a-(b-c)"), "a-(b-c)"))
    cases.append(_case("formula_fingerprint_equivalent",
                       formula_fingerprint("(a+b)/c"),
                       formula_fingerprint("(b+a)/c")))
    cases.append(_case("formula_fingerprint_differs",
                       formula_fingerprint("(a+b)/c")
                       != formula_fingerprint("(a+b)/d"), True))
    m_a = mk_metric("A", "(a+b)/c", ["a", "b", "c"])
    m_b = mk_metric("A", "(a-b)/c", ["a", "b", "c"])
    cases.append(_case("metric_fingerprint_changes_on_formula",
                       metric_definition_fingerprint(m_a)
                       != metric_definition_fingerprint(m_b), True))
    order_1 = mk_metric("O1", "(a+b)/c", ["a", "b", "c"])
    order_2 = mk_metric("O2", "a-b", ["a", "b"])
    cases.append(_case("metricset_fingerprint_order_independent",
                       metricset_fingerprint([order_1, order_2]),
                       metricset_fingerprint([order_2, order_1])))
    dup_a = mk_metric("D1", "a+b", ["a", "b"])
    dup_b = mk_metric("D2", "b+a", ["a", "b"])
    cases.append(_case("dedupe_detects_equivalent",
                       deduplicate_formulas([dup_a, dup_b])
                       ["duplicate_group_count"], 1))
    cases.append(_case("dedupe_no_false_positive",
                       deduplicate_formulas([
                           mk_metric("D1", "a+b", ["a", "b"]),
                           mk_metric("D2", "a-b", ["a", "b"])])
                       ["duplicate_group_count"], 0))

    # --- 量纲 / 方向 ---
    count_vars = {"tp": {"count": 1}, "fp": {"count": 1},
                  "n": {"count": 1}, "elapsed": {"time": 1}}
    cases.append(_case("dim_count_ratio",
                       infer_dimension(parse_formula("tp/(tp+fp)"),
                                       count_vars), {}))
    cases.append(_case("dim_count_per_time",
                       infer_dimension(parse_formula("n/elapsed"),
                                       count_vars),
                       {"count": 1, "time": -1}))
    cases.append(_case("dim_label",
                       dimension_label({"count": 1, "time": -1}),
                       "count/time"))
    cases.append(_case("dim_equal_zero_exponent",
                       dimension_equal({}, {"count": 0}), True))
    cases.append(_case("dim_mismatch_raises",
                       _expect_raises(
                           lambda: infer_dimension(
                               parse_formula("a+b"),
                               {"a": {"count": 1}, "b": {"time": 1}}),
                           MetricSchemaError), True))
    cases.append(_case("validate_direction_good",
                       validate_direction("lower_is_better"), True))
    cases.append(_case("validate_direction_bad",
                       validate_direction("sideways"), False))
    cases.append(_case("interpret_optimum_high",
                       interpret_optimum(Metric(
                           direction="higher_is_better", range_max=1.0)),
                       "range_max"))
    cases.append(_case("interpret_optimum_low",
                       interpret_optimum(Metric(
                           direction="lower_is_better", range_min=0.0)),
                       "range_min"))
    dim_ok = mk_metric("K1", "n/elapsed", ["n", "elapsed"],
                       dim={"count": 1, "time": -1}, unit="per_second")
    cases.append(_case("dimension_consistency_ok",
                       check_dimension_consistency(dim_ok, count_vars), []))
    dim_bad = mk_metric("K2", "n/elapsed", ["n", "elapsed"],
                        dim={"count": 1}, unit="per_second")
    cases.append(_case("dimension_consistency_flags",
                       len(check_dimension_consistency(
                           dim_bad, count_vars)), 1))

    # --- 主指标唯一性 / 预先声明 / 指纹冻结 ---
    p1 = mk_metric("P1", "(a+b)/c", ["a", "b", "c"], mtype="primary")
    s1 = mk_metric("S1", "a-b", ["a", "b"])
    s2 = mk_metric("S2", "a*b", ["a", "b"])
    cases.append(_case("primary_exactly_one",
                       validate_primary_uniqueness([p1, s1])[0], True))
    cases.append(_case("primary_zero_fails",
                       validate_primary_uniqueness([s1, s2])[0], False))
    cases.append(_case("primary_two_fails",
                       validate_primary_uniqueness([p1, p1])[0], False))
    declared_ds = MetricsDataset(
        declaration=Declaration(
            declared_at="2026-01-05T09:00:00+00:00",
            primary_metric_id="P1"),
        metrics=[p1, s1],
        result_timestamps=["2026-02-01T00:00:00+00:00",
                           "2026-02-03T00:00:00+00:00"])
    cases.append(_case("predeclaration_ok",
                       validate_pre_declaration(declared_ds)[0], True))
    late_ds = MetricsDataset(
        declaration=Declaration(
            declared_at="2026-03-05T09:00:00+00:00",
            primary_metric_id="P1"),
        metrics=[p1],
        result_timestamps=["2026-02-01T00:00:00+00:00"])
    cases.append(_case("predeclaration_late_fails",
                       validate_pre_declaration(late_ds)[0], False))
    frozen = [Metric.from_dict(m.to_dict()) for m in (p1, s1, s2)]
    declaration_ok = Declaration(
        declared_at="2026-01-05T09:00:00+00:00",
        protocol_id="PREREG-SELFTEST",
        primary_metric_id="P1",
        frozen_metrics=frozen,
        recorded_fingerprint=metricset_fingerprint(frozen))
    current_ok = [Metric.from_dict(m.to_dict()) for m in frozen]
    freeze_ok = detect_posthoc_changes(current_ok, declaration_ok)
    cases.append(_case("freeze_clean_when_unchanged", freeze_ok.clean, True))
    cases.append(_case("freeze_recorded_matches_frozen",
                       declaration_ok.recorded_fingerprint,
                       freeze_ok.frozen_fingerprint))
    cases.append(_case("freeze_integrity_ok",
                       validate_frozen_integrity(
                           MetricsDataset(declaration=declaration_ok),
                           freeze_ok), []))
    current_changed = [Metric.from_dict(m.to_dict()) for m in frozen]
    current_changed[1].formula = "(a+b)*c"
    current_changed[1].variables = ["a", "b", "c"]
    freeze_changed = detect_posthoc_changes(current_changed, declaration_ok)
    cases.append(_case("freeze_detects_formula_change",
                       freeze_changed.clean, False))
    cases.append(_case("freeze_lists_change",
                       any(c["field"] == "formula"
                           for c in freeze_changed.changes), True))
    current_switched = [Metric.from_dict(m.to_dict()) for m in frozen]
    current_switched[1].metric_type = "primary"
    freeze_switched = detect_posthoc_changes(current_switched, declaration_ok)
    cases.append(_case("freeze_detects_primary_switch",
                       any(c["field"] == "primary_metric_id"
                           for c in freeze_switched.changes), True))

    # --- 变量引用 / 上游变量表 ---
    ref_metric = mk_metric("R1", "(a+b)/c", ["a", "b", "c"])
    cases.append(_case("variable_references_ok",
                       validate_variable_references(
                           [ref_metric], ["a", "b", "c"], "UPSTREAM_026"), []))
    cases.append(_case("variable_references_missing",
                       len(validate_variable_references(
                           [ref_metric], ["a", "b"], "UPSTREAM_026")), 1))
    cases.append(_case("upstream_extract_mapping",
                       extract_upstream_variable_names(
                           {"variables": [{"name": "tp"}, {"name": "tn"}]}),
                       ["tn", "tp"]))
    cases.append(_case("upstream_extract_list",
                       extract_upstream_variable_names(["x", "y"]),
                       ["x", "y"]))
    cases.append(_case("build_source_upstream_label",
                       build_variable_source(
                           ["tp", "tn"], ["tp", "tn"],
                           upstream_available=True)["source_label"],
                       "UPSTREAM_026"))
    cases.append(_case("build_source_fallback_label",
                       build_variable_source(
                           [], ["tp"], upstream_available=False)
                       ["source_label"], "LOCAL_REGISTRY_FALLBACK"))
    cases.append(_case("build_source_fallback_note",
                       "无法与上游交叉核验" in build_variable_source(
                           [], ["tp"], upstream_available=False)["note"],
                       True))
    cases.append(_case("build_source_upstream_missing_local",
                       build_variable_source(
                           ["tp"], ["tp", "tn"], upstream_available=True)
                       ["missing_from_upstream"], ["tn"]))

    # --- 安全探针 / 审批记录 ---
    probes = [
        FormulaProbe("PZ", "(a+b)/(c-c)", {"a": 2, "b": 4, "c": 3},
                     "division_by_zero", "分母恒零"),
        FormulaProbe("PS", "a.__class__", {"a": 1}, "security", "属性访问"),
        FormulaProbe("PY", "(a+b", {"a": 1, "b": 2}, "syntax", "括号不匹配"),
    ]
    probe_rows = run_formula_probes(probes)
    cases.append(_case("probe_division_by_zero_intercepted",
                       probe_rows[0]["intercepted"], True))
    cases.append(_case("probe_security_intercepted",
                       probe_rows[1]["intercepted"], True))
    cases.append(_case("probe_syntax_intercepted",
                       probe_rows[2]["intercepted"], True))
    cases.append(_case("probe_all_intercepted",
                       all(row["intercepted"] for row in probe_rows), True))
    approval = Approval(
        approver="自检角色", method="书面",
        approved_at="2026-01-06T10:00:00+00:00",
        evidence_ref="prereg/027/frozen.json", statement="确认",
        covered_metric_ids=["P1", "S1"])
    approval_ds = MetricsDataset(
        declaration=Declaration(
            declared_at="2026-01-05T09:00:00+00:00"),
        metrics=[p1, s1], approval=approval,
        result_timestamps=["2026-02-01T00:00:00+00:00"])
    cases.append(_case("approval_record_valid",
                       validate_approval(approval, approval_ds), []))
    approval.covered_metric_ids = ["P1"]
    cases.append(_case("approval_incomplete_coverage",
                       len(validate_approval(approval, approval_ds)), 1))

    # --- dataclass 往返一致（>= 4 个，实际覆盖全部模型） ---
    token = Token("VAR", "tp", 3)
    cases.append(_case("token_roundtrip",
                       Token.from_dict(token.to_dict()).to_dict(),
                       token.to_dict()))
    node = parse_formula("(a+b)/c")
    cases.append(_case("formula_node_roundtrip",
                       FormulaNode.from_dict(node.to_dict()).to_dict(),
                       node.to_dict()))
    variable = VariableSpec("tp", "count", {"count": 1}, "DV", "说明")
    cases.append(_case("variable_spec_roundtrip",
                       VariableSpec.from_dict(variable.to_dict()).to_dict(),
                       variable.to_dict()))
    sample = MetricSample("t1", {"a": 2.0, "b": 4.0}, 2.0, "用例")
    cases.append(_case("metric_sample_roundtrip",
                       MetricSample.from_dict(sample.to_dict()).to_dict(),
                       sample.to_dict()))
    metric_full = Metric(
        metric_id="F1", name="完整指标", formula="(a+b)/c",
        variables=["a", "b", "c"], unit="ratio",
        expected_dimension={}, direction="higher_is_better",
        metric_type="primary", version="1.2",
        declared_at="2026-01-05T09:00:00+00:00",
        range_min=0.0, range_max=1.0, samples=[sample], notes="备注")
    cases.append(_case("metric_roundtrip",
                       Metric.from_dict(metric_full.to_dict()).to_dict(),
                       metric_full.to_dict()))
    cases.append(_case("approval_roundtrip",
                       Approval.from_dict(approval.to_dict()).to_dict(),
                       approval.to_dict()))
    declaration_full = Declaration(
        declared_at="2026-01-05T09:00:00+00:00", protocol_id="PR1",
        primary_metric_id="F1", frozen_metrics=[metric_full],
        recorded_fingerprint="abc123", notes="声明")
    cases.append(_case("declaration_roundtrip",
                       Declaration.from_dict(
                           declaration_full.to_dict()).to_dict(),
                       declaration_full.to_dict()))
    probe = probes[0]
    cases.append(_case("formula_probe_roundtrip",
                       FormulaProbe.from_dict(probe.to_dict()).to_dict(),
                       probe.to_dict()))
    outcome = sample_outcomes[0]
    cases.append(_case("evaluation_outcome_roundtrip",
                       EvaluationOutcome.from_dict(
                           outcome.to_dict()).to_dict(),
                       outcome.to_dict()))
    issue = ValidationIssue("error", "metrics[0]", "说明")
    cases.append(_case("validation_issue_roundtrip",
                       ValidationIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    freeze_payload = FreezeRecord(
        frozen_fingerprint="f1", current_fingerprint="f1",
        recorded_fingerprint="f1", primary_declared="F1",
        primary_current="F1", frozen_count=1, current_count=1,
        changes=[], clean=True)
    cases.append(_case("freeze_record_roundtrip",
                       FreezeRecord.from_dict(
                           freeze_payload.to_dict()).to_dict(),
                       freeze_payload.to_dict()))
    full_dataset = MetricsDataset(
        project_title="自检", synthetic=True,
        notice=SELFTEST_NOTICE, data_origin="SYNTHETIC_SELFTEST",
        variables=[variable], metrics=[metric_full],
        declaration=declaration_full, approval=approval,
        formula_probes=[probe],
        result_timestamps=["2026-02-01T00:00:00+00:00"],
        config={"value_tolerance": 1e-9},
        upstream_source="LOCAL_REGISTRY_FALLBACK", upstream_note="缺失")
    cases.append(_case("metrics_dataset_roundtrip",
                       MetricsDataset.from_dict(
                           full_dataset.to_dict()).to_dict(),
                       full_dataset.to_dict()))
    cases.append(_case("self_test_case_count_at_least_40",
                       len(cases) >= 40, True))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤类
# ---------------------------------------------------------------------------


class Step027(Step):
    """027 metric_definition：指标字典登记、公式安全求值与防换指标校验。"""

    SPEC_NUM = 27  # 与 steps_data.py 的 num=27 对应（审计按字面量校验）
    requires_human = True
    description = ("登记指标字典，解析并安全求值公式，校验主指标唯一、"
                   "预先声明时序与内容指纹冻结，产出可复核记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: MetricsDataset | None = None
        self.variable_source: dict[str, Any] = {}
        self.bundle: dict[str, Any] = {}
        self.issues: list[ValidationIssue] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.dataset, self.variable_source = load_dataset(self.ctx, self.config)

    def _analyze(self) -> None:
        assert self.dataset is not None
        self.bundle = analyze_dataset(self.dataset, self.variable_source,
                                      self.config)
        self.issues = list(self.bundle["issues"])

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        dataset = self.dataset
        bundle = self.bundle
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_JSON, render_structured_payload(dataset, bundle)))
        written.append(store.write_csv(
            ARTIFACT_METRIC_CSV, render_metric_rows(dataset, bundle),
            fieldnames=list(METRIC_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_EVAL_CSV, render_evaluation_rows(bundle["outcomes"]),
            fieldnames=list(EVAL_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_PROBE_CSV, render_probe_rows(bundle["probe_rows"]),
            fieldnames=list(PROBE_CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_FREEZE_JSON, render_freeze_payload(dataset, bundle)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(dataset, bundle)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态
        # 与最终实际状态一致（与 001/002 同一处理）。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(dataset, bundle, preview_checks,
                                         self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(dataset, bundle, final_checks,
                                       self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=UPSTREAM_STEP)
        self._load()
        self._analyze()
        blocking = [issue for issue in self.issues
                    if issue.level == "error"]
        if blocking:
            raise MetricSchemaError(
                "输入材料不满足 027 验收标准，停止产出：\n  - "
                + "\n  - ".join(issue.message for issue in blocking[:12]))
        written = self._write()
        assert self.dataset is not None
        bundle = self.bundle
        freeze: FreezeRecord = bundle["freeze"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "metric_count": len(self.dataset.metrics),
                "primary_metric_id": (bundle["primary_ids"][0]
                                      if bundle["primary_ids"] else ""),
                "primary_unique": bool(bundle["primary_ok"]),
                "predeclaration_ok": bool(bundle["predecl_ok"]),
                "variable_source": self.variable_source["source_label"],
                "upstream_available": bool(
                    self.variable_source["upstream_available"]),
                "frozen_fingerprint": freeze.frozen_fingerprint,
                "current_fingerprint": freeze.current_fingerprint,
                "freeze_clean": bool(freeze.clean),
                "posthoc_change_count": len(freeze.changes),
                "evaluation_count": len(bundle["outcomes"]),
                "evaluation_matched": sum(
                    1 for o in bundle["outcomes"] if o.matched),
                "probe_count": len(bundle["probe_rows"]),
                "probe_intercepted": sum(
                    1 for r in bundle["probe_rows"] if r["intercepted"]),
                "duplicate_group_count":
                    bundle["dedupe"]["duplicate_group_count"],
                "schema_error_count": len(blocking),
                "self_test_passed": sum(
                    1 for c in self.selftest_results if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="指标定义、公式、代入值与预注册声明均来自输入材料；程序只做"
                 "解析、安全求值、指纹冻结与验收，不代写研究判断",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 027 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        dataset = self.dataset
        bundle = self.bundle
        checks: list[Check] = []
        if dataset is None or not bundle:
            return [Check("dataset_loaded", False, "数据集或分析结果未就绪")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        metrics = dataset.metrics
        outcomes: list[EvaluationOutcome] = bundle["outcomes"]
        freeze: FreezeRecord = bundle["freeze"]
        issues: list[ValidationIssue] = bundle["issues"]
        source: Mapping[str, Any] = bundle["variable_source"]
        declaration = dataset.declaration

        parseable: list[bool] = []
        for metric in metrics:
            try:
                parseable.append(
                    metric.has_formula()
                    and bool(extract_variables(parse_formula(metric.formula))))
            except (FormulaSyntaxError, FormulaSecurityError):
                parseable.append(False)
        checks.append(Check(
            "every_metric_has_parseable_formula",
            bool(parseable) and all(parseable),
            f"{sum(parseable)}/{len(parseable)} 个指标有公式且可解析出变量",
            ARTIFACT_METRIC_CSV))

        var_issues = validate_variable_references(
            metrics, source["allowed_names"], source["source_label"])
        checks.append(Check(
            "formula_variables_in_registry",
            not var_issues and bool(source["allowed_names"]),
            f"变量引用问题 {len(var_issues)} 条；"
            f"可用变量表来源 {source['source_label']}，"
            f"变量数 {len(source['allowed_names'])}",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "primary_metric_exactly_one",
            bool(bundle["primary_ok"]) and len(bundle["primary_ids"]) == 1,
            f"primary 数量 {len(bundle['primary_ids'])}："
            f"{bundle['primary_ids']}",
            ARTIFACT_JSON))
        checks.append(Check(
            "primary_matches_preregistration",
            bool(bundle["primary_ids"])
            and bundle["primary_ids"][0] == declaration.primary_metric_id,
            f"当前主指标 {bundle['primary_ids']}，"
            f"声明主指标 {declaration.primary_metric_id}",
            ARTIFACT_FREEZE_JSON))
        checks.append(Check(
            "predeclaration_before_all_results",
            bool(bundle["predecl_ok"]) and bool(dataset.result_timestamps),
            f"预先声明成立 {bundle['predecl_ok']}，"
            f"结果时间戳 {len(dataset.result_timestamps)} 个",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "frozen_fingerprint_equals_current",
            bool(freeze.frozen_fingerprint)
            and freeze.frozen_fingerprint == freeze.current_fingerprint,
            f"冻结 {freeze.frozen_fingerprint[:12]} / "
            f"当前 {freeze.current_fingerprint[:12]}",
            ARTIFACT_FREEZE_JSON))
        checks.append(Check(
            "recorded_fingerprint_equals_frozen",
            bool(declaration.recorded_fingerprint)
            and declaration.recorded_fingerprint == freeze.frozen_fingerprint,
            f"归档 {declaration.recorded_fingerprint[:12]} / "
            f"冻结复算 {freeze.frozen_fingerprint[:12]}",
            ARTIFACT_FREEZE_JSON))
        checks.append(Check(
            "no_posthoc_definition_changes",
            bool(freeze.clean) and not freeze.changes,
            f"事后变更 {len(freeze.changes)} 处，"
            f"冻结/当前指标数 {freeze.frozen_count}/{freeze.current_count}",
            ARTIFACT_FREEZE_JSON))
        checks.append(Check(
            "all_evaluations_match_reference",
            bool(outcomes) and all(o.matched for o in outcomes),
            f"{sum(1 for o in outcomes if o.matched)}/{len(outcomes)} "
            f"组代入值与参考值一致",
            ARTIFACT_EVAL_CSV))
        checks.append(Check(
            "security_probes_all_intercepted",
            bool(bundle["probe_rows"])
            and all(row["intercepted"] for row in bundle["probe_rows"]),
            f"{sum(1 for r in bundle['probe_rows'] if r['intercepted'])}"
            f"/{len(bundle['probe_rows'])} 条安全/除零探针按预期拦截",
            ARTIFACT_PROBE_CSV))

        varmap = var_dimension_map(dataset)
        dimension_issues: list[ValidationIssue] = []
        for metric in metrics:
            dimension_issues.extend(
                check_dimension_consistency(metric, varmap))
        checks.append(Check(
            "dimension_consistency_all_metrics",
            not dimension_issues,
            f"量纲不一致 {len(dimension_issues)} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "direction_enum_all_valid",
            bool(metrics)
            and all(validate_direction(m.direction) for m in metrics),
            f"{sum(1 for m in metrics if validate_direction(m.direction))}"
            f"/{len(metrics)} 个指标方向合法",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "formula_normalization_idempotent",
            bool(bundle["idempotent"]),
            f"规范化幂等 {bundle['idempotent']}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_duplicate_metric_definitions",
            bundle["dedupe"]["duplicate_group_count"] == 0,
            f"等价重复组 {bundle['dedupe']['duplicate_group_count']}，"
            f"分组数 {bundle['dedupe']['group_count']}",
            ARTIFACT_VERIFICATION))

        try:
            payload = self.store.read_json(ARTIFACT_JSON)
            roundtrip_ok = (
                MetricsDataset.from_dict(payload["dataset"]).to_dict()
                == payload["dataset"])
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致",
            ARTIFACT_JSON))
        try:
            metric_csv_rows = io.read_csv(
                self.store.resolve(ARTIFACT_METRIC_CSV))
        except (FileNotFoundError, OSError, ValueError):
            metric_csv_rows = []
        checks.append(Check(
            "metric_csv_row_count_matches",
            len(metric_csv_rows) == len(metrics),
            f"CSV 行数 {len(metric_csv_rows)} 应等于指标数 {len(metrics)}",
            ARTIFACT_METRIC_CSV))
        try:
            eval_csv_rows = io.read_csv(
                self.store.resolve(ARTIFACT_EVAL_CSV))
        except (FileNotFoundError, OSError, ValueError):
            eval_csv_rows = []
        checks.append(Check(
            "evaluation_csv_row_count_matches",
            len(eval_csv_rows) == len(outcomes),
            f"CSV 行数 {len(eval_csv_rows)} 应等于复算记录数 "
            f"{len(outcomes)}",
            ARTIFACT_EVAL_CSV))
        checks.append(Check(
            "markdown_lists_all_metrics",
            bool(report_text) and all(m.metric_id in report_text
                                      for m in metrics),
            "Markdown 报告包含全部指标 ID", ARTIFACT_MD))
        checks.append(Check(
            "markdown_names_primary_metric",
            bool(report_text) and bool(bundle["primary_ids"])
            and bundle["primary_ids"][0] in report_text,
            "Markdown 报告明确写出预先声明的主指标", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"报告声明数据来源 {dataset.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_variable_source",
            bool(report_text) and source["source_label"] in report_text,
            f"报告声明变量表来源 {source['source_label']}", ARTIFACT_MD))
        checks.append(Check(
            "approval_record_complete",
            not bundle["approval_issues"],
            f"人工审批记录校验问题 {len(bundle['approval_issues'])} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 "
            f"{sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [issue for issue in issues if issue.level == "error"],
            f"schema 错误 "
            f"{sum(1 for i in issues if i.level == 'error')} 条",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step027


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 027 metric_definition：指标定义、公式安全求值与防换指标校验")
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
        outcome = STEP_CLASS(ctx).execute()
        print(json.dumps(outcome.as_dict(), ensure_ascii=False, indent=2))
        return 0 if outcome.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())


