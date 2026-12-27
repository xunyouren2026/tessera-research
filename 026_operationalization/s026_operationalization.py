# -*- coding: utf-8 -*-
"""步骤 026/100 · operationalization（变量操作化）。

规格（唯一真实来源是项目根 ``steps_data.py``，本模块不复制一份"看起来一样"
的规格）：
    职责  : 明确自变量/因变量/控制变量/评估指标
    输入  : 007 假设
    输出  : 变量表（角色+测量方式+控制策略）
    产物  : outputs/026_variables.json
    验收  : IV/DV/控制/混杂四类齐全；每个变量有可操作测量定义

本模块做的是一件真实、有限、可验证的软件工作：把研究者录入的"变量清单 +
测量方式 + 控制策略 + 因果/混杂关系"转成带 schema、带溯源、带量纲与测量层级
校验、带可对接 027 指标字段、带程序化验收的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者想出变量、不生成"看起来合理"的测量方式或控制策略；
      变量名、测量方法、单位、来源、时间点、控制策略都必须来自
      ``inputs/026_input.json``，缺输入即由框架抛 EvidenceError 阻塞。
    * 不把"字段格式合法"谎称为"变量已可测量"；操作性定义只做四要素
      （测量方法/单位/来源/时间点）完整性校验，报告显式写出校验层级。
    * 不代替人工审批与因果判断；``requires_human = False`` 仅表示程序走的是
      "录入 -> 结构化 -> 校验 -> 闭环"路径，因果方向由输入显式声明，程序只校验
      自洽性（端点存在、角色匹配、无环、混杂绑定齐全），不推断因果。
    * 不把自检合成材料冒充真实研究材料：selftest 模式每个产物都带
      data_origin=SYNTHETIC_SELFTEST 标记，且输入文件含合成声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包（环境无 scipy/statsmodels/pandas/
sklearn/pytest）。量纲解析、单位换算、文本规范化、相似度、Pearson 相关、
取值范围重叠、拓扑环检测、JSON/CSV/Markdown 渲染、确定性自测全部在本文件内
真实实现，可直接单跑：

    python 026_operationalization/s026_operationalization.py --self-test
    python 026_operationalization/s026_operationalization.py --selftest
    python -m research_agent run 026 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（026_operationalization/），不是 Python 包。
# 加入项目根，使 `python 026_operationalization/s026_operationalization.py
# --self-test` 独立运行时仍能导入 research_agent 框架（照抄标杆 001 的引导块）。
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
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 26
SLUG = "operationalization"
INPUT_NAME = "026_input"

# 主产物名必须等于 spec_of(STEP_NUM).artifact_rel（"026_variables.json"）。
# 这里保留一份字面量常量便于渲染/读取引用；真正的写盘用 self.spec.artifact_rel，
# 并在 self_test() 中断言两者一致，确保与 steps_data.py 同源。
ARTIFACT_VARIABLES = "026_variables.json"
ARTIFACT_VARIABLES_CSV = "026_variables.csv"
ARTIFACT_VARIABLES_MD = "026_variables.md"
ARTIFACT_UNITS_JSON = "026_unit_conversions.json"
ARTIFACT_UNITS_CSV = "026_unit_conversions.csv"
ARTIFACT_METRIC_BRIDGE_JSON = "026_metric_bridge.json"
ARTIFACT_METRIC_BRIDGE_CSV = "026_metric_bridge.csv"
ARTIFACT_CAUSAL_JSON = "026_causal_graph.json"
ARTIFACT_COLLINEARITY_JSON = "026_collinearity.json"
ARTIFACT_DIMENSION_JSON = "026_dimension_checks.json"
ARTIFACT_OPERATIONS_JSON = "026_operations_check.json"
ARTIFACT_VERIFICATION = "026_verification.json"
ARTIFACT_SELFTEST = "026_self_test.json"

# 变量角色四枚举（IV 自变量 / DV 因变量 / CONTROL 控制 / CONFOUNDER 混杂）。
ROLE_IV = "IV"
ROLE_DV = "DV"
ROLE_CONTROL = "CONTROL"
ROLE_CONFOUNDER = "CONFOUNDER"
ROLE_ENUM: tuple[str, ...] = (ROLE_IV, ROLE_DV, ROLE_CONTROL, ROLE_CONFOUNDER)
ROLE_LABELS: dict[str, str] = {
    ROLE_IV: "自变量",
    ROLE_DV: "因变量",
    ROLE_CONTROL: "控制变量",
    ROLE_CONFOUNDER: "混杂变量",
}

# 变量类型枚举。
VAR_TYPES: tuple[str, ...] = (
    "continuous", "discrete", "count", "binary", "categorical", "ordinal", "ratio",
)

# 测量层级四枚举（定类/定序/定距/定比）与中文标签。
LEVEL_NOMINAL = "nominal"
LEVEL_ORDINAL = "ordinal"
LEVEL_INTERVAL = "interval"
LEVEL_RATIO = "ratio"
MEASUREMENT_LEVELS: tuple[str, ...] = (
    LEVEL_NOMINAL, LEVEL_ORDINAL, LEVEL_INTERVAL, LEVEL_RATIO,
)
LEVEL_LABELS: dict[str, str] = {
    LEVEL_NOMINAL: "定类",
    LEVEL_ORDINAL: "定序",
    LEVEL_INTERVAL: "定距",
    LEVEL_RATIO: "定比",
}

# 每个测量层级允许的运算集合逐级累加（ Stevens 测量尺度的可允许运算）。
# 定类只能做相等/计数/众数/列联；定序增加次序与秩；定距增加加减与均值；
# 定比增加乘除、比值、变异系数、几何均值、对数。
_NOMINAL_OPS = frozenset({
    "equal", "not_equal", "count", "mode", "frequency", "chi_square", "contingency",
})
_ORDINAL_OPS = _NOMINAL_OPS | frozenset({
    "order", "compare", "median", "percentile", "rank", "spearman", "mann_whitney",
})
_INTERVAL_OPS = _ORDINAL_OPS | frozenset({
    "add", "subtract", "mean", "variance", "std", "pearson", "t_test", "anova",
    "linear_regression",
})
_RATIO_OPS = _INTERVAL_OPS | frozenset({
    "multiply", "divide", "ratio_op", "cv", "geometric_mean", "log", "harmonic_mean",
})
LEVEL_OPERATIONS: dict[str, frozenset[str]] = {
    LEVEL_NOMINAL: _NOMINAL_OPS,
    LEVEL_ORDINAL: _ORDINAL_OPS,
    LEVEL_INTERVAL: _INTERVAL_OPS,
    LEVEL_RATIO: _RATIO_OPS,
}

# 测量层级与变量类型的兼容表（用于一致性校验）。
LEVEL_VAR_TYPE_COMPAT: dict[str, frozenset[str]] = {
    LEVEL_NOMINAL: frozenset({"categorical", "binary"}),
    LEVEL_ORDINAL: frozenset({"ordinal", "categorical", "discrete"}),
    LEVEL_INTERVAL: frozenset({"continuous", "discrete"}),
    LEVEL_RATIO: frozenset({"continuous", "count", "discrete", "ratio"}),
}

# 由测量层级推导的默认聚合方式（供 027 指标对接字段使用）。
AGGREGATION_BY_LEVEL: dict[str, str] = {
    LEVEL_NOMINAL: "mode",
    LEVEL_ORDINAL: "median",
    LEVEL_INTERVAL: "mean",
    LEVEL_RATIO: "mean",
}

# 解读方向枚举（对接 027 "解读方向"要求）。
DIRECTIONS: tuple[str, ...] = ("higher_is_better", "lower_is_better", "neutral")

# 因果边种类。
EDGE_CAUSAL = "causal"
EDGE_KINDS: tuple[str, ...] = (EDGE_CAUSAL,)

# 操作性测量定义四要素（缺一即不合格）。
OPERATIONAL_FIELDS: tuple[str, ...] = ("method", "unit", "source", "timepoint")

# 方法学参数默认值，可被 ctx.config_value() 或输入 config 覆盖。
DEFAULT_COLLINEARITY_THRESHOLD = 0.90
DEFAULT_MIN_ROLE_COUNT = 1
DEFAULT_DUPLICATE_NAME_THRESHOLD = 0.92
DEFAULT_RANGE_OVERLAP_THRESHOLD = 0.80
DEFAULT_REFERENCE_UNIT = "s"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 单位换算表：1 单位 = factor × 基准单位 + offset。
# dimension 用量纲字符串（L 长度 / M 质量 / T 时间 / K 温度 / 1 无量纲），
# family 用于阻止跨语义换算（例如把 count 当 ratio 换算）。
# 这些是客观计量常量（方法学参数），不是任何科研结论或统计结果数值。
UNIT_DEFINITIONS: dict[str, dict[str, Any]] = {
    "s":       {"dimension": "T",   "family": "time",        "factor": 1.0,
                "offset": 0.0,    "label": "秒"},
    "ms":      {"dimension": "T",   "family": "time",        "factor": 0.001,
                "offset": 0.0,    "label": "毫秒"},
    "min":     {"dimension": "T",   "family": "time",        "factor": 60.0,
                "offset": 0.0,    "label": "分"},
    "h":       {"dimension": "T",   "family": "time",        "factor": 3600.0,
                "offset": 0.0,    "label": "小时"},
    "day":     {"dimension": "T",   "family": "time",        "factor": 86400.0,
                "offset": 0.0,    "label": "天"},
    "m":       {"dimension": "L",   "family": "length",      "factor": 1.0,
                "offset": 0.0,    "label": "米"},
    "cm":      {"dimension": "L",   "family": "length",      "factor": 0.01,
                "offset": 0.0,    "label": "厘米"},
    "mm":      {"dimension": "L",   "family": "length",      "factor": 0.001,
                "offset": 0.0,    "label": "毫米"},
    "km":      {"dimension": "L",   "family": "length",      "factor": 1000.0,
                "offset": 0.0,    "label": "千米"},
    "inch":    {"dimension": "L",   "family": "length",      "factor": 0.0254,
                "offset": 0.0,    "label": "英寸"},
    "kg":      {"dimension": "M",   "family": "mass",        "factor": 1.0,
                "offset": 0.0,    "label": "千克"},
    "g":       {"dimension": "M",   "family": "mass",        "factor": 0.001,
                "offset": 0.0,    "label": "克"},
    "mg":      {"dimension": "M",   "family": "mass",        "factor": 1e-6,
                "offset": 0.0,    "label": "毫克"},
    "K":       {"dimension": "K",   "family": "temperature", "factor": 1.0,
                "offset": 0.0,    "label": "开尔文"},
    "degC":    {"dimension": "K",   "family": "temperature", "factor": 1.0,
                "offset": 273.15, "label": "摄氏度"},
    "Hz":      {"dimension": "T^-1","family": "frequency",   "factor": 1.0,
                "offset": 0.0,    "label": "赫兹"},
    "count":   {"dimension": "1",   "family": "count",       "factor": 1.0,
                "offset": 0.0,    "label": "计数"},
    "percent": {"dimension": "1",   "family": "ratio",       "factor": 0.01,
                "offset": 0.0,    "label": "百分数"},
    "ratio":   {"dimension": "1",   "family": "ratio",       "factor": 1.0,
                "offset": 0.0,    "label": "比值"},
    "score":   {"dimension": "1",   "family": "score",       "factor": 1.0,
                "offset": 0.0,    "label": "量表分"},
    "category": {"dimension": "1",  "family": "nominal",     "factor": 1.0,
                "offset": 0.0,    "label": "类别"},
}

# 编译期正则。
_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.\-]*$")
_DIM_TOKEN_RE = re.compile(r"([A-Za-z]+)(?:\^(-?\d+))?")
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_PUNCT_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class VariableSchemaError(ValueError):
    """变量记录不符合 schema（缺字段、ID 非法、类型错误）。"""


class OperationalizationError(ValueError):
    """操作性测量定义不满足四要素完整性或其它操作化约束。"""


class DimensionError(ValueError):
    """量纲不一致、单位未知或单位换算非法。"""


class RoleConflictError(ValueError):
    """角色冲突（同一变量同时声明 IV 与 DV）或角色覆盖不全。"""


class MeasurementLevelError(ValueError):
    """测量层级与声明运算/变量类型不自洽。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅 CLI 使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（8 个 dataclass，均带显式 to_dict / from_dict，保证 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class DimensionVector:
    """一个量纲向量：基本量纲符号 -> 整数指数。

    例如 ``{"L": 1, "T": -2}`` 表示加速度量纲 L·T^-2；空向量表示无量纲。
    ``canonical`` 提供稳定、可比较、可哈希的字符串形式，用于相等性判定。
    """

    exponents: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"exponents": {k: int(v) for k, v in sorted(self.exponents.items())}}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DimensionVector":
        raw = payload.get("exponents", {})
        if not isinstance(raw, Mapping):
            raise DimensionError("DimensionVector.exponents 必须是对象")
        return cls(exponents={str(k): int(v) for k, v in raw.items()})

    @property
    def canonical(self) -> str:
        parts = [f"{k}^{v}" for k, v in sorted(self.exponents.items()) if v != 0]
        return "*".join(parts) if parts else "1"

    @property
    def is_dimensionless(self) -> bool:
        return all(v == 0 for v in self.exponents.values())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DimensionVector):
            return NotImplemented
        return self.canonical == other.canonical

    def __hash__(self) -> int:
        return hash(self.canonical)


@dataclass
class Measurement:
    """一个变量的可操作测量定义。

    四要素 ``method`` / ``unit`` / ``source`` / ``timepoint`` 缺一即视为
    操作性定义不完整（``is_operational()`` 返回 False）。
    """

    method: str = ""
    unit: str = ""
    dimension: str = ""
    source: str = ""
    timepoint: str = ""
    range_min: float = 0.0
    range_max: float = 0.0
    level: str = LEVEL_NOMINAL
    instrument: str = ""
    formula_ref: str = ""
    category_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "unit": self.unit,
            "dimension": self.dimension,
            "source": self.source,
            "timepoint": self.timepoint,
            "range_min": float(self.range_min),
            "range_max": float(self.range_max),
            "level": self.level,
            "instrument": self.instrument,
            "formula_ref": self.formula_ref,
            "category_count": int(self.category_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Measurement":
        return cls(
            method=str(payload.get("method", "")),
            unit=str(payload.get("unit", "")),
            dimension=str(payload.get("dimension", "")),
            source=str(payload.get("source", "")),
            timepoint=str(payload.get("timepoint", "")),
            range_min=float(payload.get("range_min", 0.0) or 0.0),
            range_max=float(payload.get("range_max", 0.0) or 0.0),
            level=str(payload.get("level", LEVEL_NOMINAL)),
            instrument=str(payload.get("instrument", "")),
            formula_ref=str(payload.get("formula_ref", "")),
            category_count=int(payload.get("category_count", 0) or 0),
        )

    def missing_fields(self) -> list[str]:
        """返回缺失的四要素字段名（用于报告"缺一即不合格"的具体位置）。"""
        missing: list[str] = []
        for key in OPERATIONAL_FIELDS:
            value = str(getattr(self, key, "")).strip()
            if not value:
                missing.append(key)
        return missing

    def is_operational(self) -> bool:
        return not self.missing_fields()


@dataclass
class Variable:
    """一个研究变量的完整定义（ID / 名称 / 角色 / 类型 / 单位 / 量纲 /
    取值范围 / 测量方法 / 数据来源 / 时间点 / 控制策略）。"""

    id: str = ""
    name: str = ""
    role: str = ROLE_CONTROL
    var_type: str = "continuous"
    description: str = ""
    measurement: Measurement = field(default_factory=Measurement)
    control_strategy: str = ""
    extra_roles: list[str] = field(default_factory=list)
    probe: list[float] = field(default_factory=list)
    direction: str = "neutral"
    hypothesis_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "var_type": self.var_type,
            "description": self.description,
            "measurement": self.measurement.to_dict(),
            "control_strategy": self.control_strategy,
            "extra_roles": list(self.extra_roles),
            "probe": [float(x) for x in self.probe],
            "direction": self.direction,
            "hypothesis_ref": self.hypothesis_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Variable":
        raw_measurement = payload.get("measurement", {})
        if not isinstance(raw_measurement, Mapping):
            raise VariableSchemaError("Variable.measurement 必须是对象")
        extra = payload.get("extra_roles", [])
        if isinstance(extra, str):
            extra = [p.strip() for p in extra.split(",") if p.strip()]
        probe = payload.get("probe", [])
        if not isinstance(probe, (list, tuple)):
            raise VariableSchemaError("Variable.probe 必须是数组")
        return cls(
            id=str(payload.get("id", "")),
            name=str(payload.get("name", "")),
            role=str(payload.get("role", ROLE_CONTROL)),
            var_type=str(payload.get("var_type", "continuous")),
            description=str(payload.get("description", "")),
            measurement=Measurement.from_dict(raw_measurement),
            control_strategy=str(payload.get("control_strategy", "")),
            extra_roles=[str(x) for x in extra],
            probe=[float(x) for x in probe],
            direction=str(payload.get("direction", "neutral")),
            hypothesis_ref=str(payload.get("hypothesis_ref", "")),
        )

    def effective_roles(self) -> set[str]:
        """主角色与 extra_roles 的并集，用于角色冲突检测。"""
        return {self.role} | set(self.extra_roles)


@dataclass
class CausalEdge:
    """一条 IV -> DV 的因果方向边（方向由输入显式声明，程序不推断因果）。"""

    edge_id: str = ""
    from_id: str = ""
    to_id: str = ""
    kind: str = EDGE_CAUSAL
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_id": self.edge_id,
            "from_id": self.from_id,
            "to_id": self.to_id,
            "kind": self.kind,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CausalEdge":
        return cls(
            edge_id=str(payload.get("edge_id", "")),
            from_id=str(payload.get("from_id", "")),
            to_id=str(payload.get("to_id", "")),
            kind=str(payload.get("kind", EDGE_CAUSAL)),
            note=str(payload.get("note", "")),
        )


@dataclass
class ConfounderBinding:
    """一条混杂绑定：某混杂变量同时关联到一条 IV -> DV 因果边。"""

    binding_id: str = ""
    confounder_id: str = ""
    iv_id: str = ""
    dv_id: str = ""
    mechanism: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "binding_id": self.binding_id,
            "confounder_id": self.confounder_id,
            "iv_id": self.iv_id,
            "dv_id": self.dv_id,
            "mechanism": self.mechanism,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfounderBinding":
        return cls(
            binding_id=str(payload.get("binding_id", "")),
            confounder_id=str(payload.get("confounder_id", "")),
            iv_id=str(payload.get("iv_id", "")),
            dv_id=str(payload.get("dv_id", "")),
            mechanism=str(payload.get("mechanism", "")),
        )


@dataclass
class MetricBridge:
    """变量 -> 027 指标字典的可对接字段（指标键/公式引用/单位/量纲/层级/
    取值范围/聚合方式/解读方向/主指标标记）。"""

    variable_id: str = ""
    metric_key: str = ""
    role: str = ""
    unit: str = ""
    dimension: str = ""
    level: str = ""
    range_min: float = 0.0
    range_max: float = 0.0
    method: str = ""
    source: str = ""
    timepoint: str = ""
    aggregation: str = ""
    interpretation_direction: str = ""
    formula_ref: str = ""
    formula_status: str = "deferred_to_step_027"
    primary_metric_candidate: bool = False
    is_primary: bool = False
    downstream_step: str = "027"

    def to_dict(self) -> dict[str, Any]:
        return {
            "variable_id": self.variable_id,
            "metric_key": self.metric_key,
            "role": self.role,
            "unit": self.unit,
            "dimension": self.dimension,
            "level": self.level,
            "range_min": float(self.range_min),
            "range_max": float(self.range_max),
            "method": self.method,
            "source": self.source,
            "timepoint": self.timepoint,
            "aggregation": self.aggregation,
            "interpretation_direction": self.interpretation_direction,
            "formula_ref": self.formula_ref,
            "formula_status": self.formula_status,
            "primary_metric_candidate": bool(self.primary_metric_candidate),
            "is_primary": bool(self.is_primary),
            "downstream_step": self.downstream_step,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricBridge":
        return cls(
            variable_id=str(payload.get("variable_id", "")),
            metric_key=str(payload.get("metric_key", "")),
            role=str(payload.get("role", "")),
            unit=str(payload.get("unit", "")),
            dimension=str(payload.get("dimension", "")),
            level=str(payload.get("level", "")),
            range_min=float(payload.get("range_min", 0.0) or 0.0),
            range_max=float(payload.get("range_max", 0.0) or 0.0),
            method=str(payload.get("method", "")),
            source=str(payload.get("source", "")),
            timepoint=str(payload.get("timepoint", "")),
            aggregation=str(payload.get("aggregation", "")),
            interpretation_direction=str(payload.get("interpretation_direction", "")),
            formula_ref=str(payload.get("formula_ref", "")),
            formula_status=str(payload.get("formula_status", "deferred_to_step_027")),
            primary_metric_candidate=bool(payload.get("primary_metric_candidate", False)),
            is_primary=bool(payload.get("is_primary", False)),
            downstream_step=str(payload.get("downstream_step", "027")),
        )


@dataclass
class SchemaIssue:
    """一条校验问题（error 阻塞 / warning 提示）。"""

    path: str = ""
    message: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message,
                "severity": self.severity}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            path=str(payload.get("path", "")),
            message=str(payload.get("message", "")),
            severity=str(payload.get("severity", "error")),
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class VariableSet:
    """一步输入的全部真实材料：变量清单 + 因果边 + 混杂绑定 + 运算声明 +
    主指标声明 + 单位系统覆盖 + 配置 + 数据来源。"""

    project_title: str = ""
    variables: list[Variable] = field(default_factory=list)
    causal_edges: list[CausalEdge] = field(default_factory=list)
    confounder_bindings: list[ConfounderBinding] = field(default_factory=list)
    declared_operations: list[dict[str, str]] = field(default_factory=list)
    primary_metric_variable: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    unit_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    data_origin: str = ""
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "variables": [v.to_dict() for v in self.variables],
            "causal_edges": [e.to_dict() for e in self.causal_edges],
            "confounder_bindings": [b.to_dict() for b in self.confounder_bindings],
            "declared_operations": [dict(x) for x in self.declared_operations],
            "primary_metric_variable": self.primary_metric_variable,
            "config": dict(self.config),
            "unit_overrides": {k: dict(v) for k, v in self.unit_overrides.items()},
            "data_origin": self.data_origin,
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariableSet":
        variables = payload.get("variables", [])
        edges = payload.get("causal_edges", [])
        bindings = payload.get("confounder_bindings", [])
        ops = payload.get("declared_operations", [])
        if not isinstance(variables, (list, tuple)):
            raise VariableSchemaError("VariableSet.variables 必须是数组")
        if not isinstance(edges, (list, tuple)):
            raise VariableSchemaError("VariableSet.causal_edges 必须是数组")
        if not isinstance(bindings, (list, tuple)):
            raise VariableSchemaError("VariableSet.confounder_bindings 必须是数组")
        if not isinstance(ops, (list, tuple)):
            raise VariableSchemaError("VariableSet.declared_operations 必须是数组")
        overrides = payload.get("unit_overrides", {})
        return cls(
            project_title=str(payload.get("project_title", "")),
            variables=[Variable.from_dict(v) if isinstance(v, Mapping)
                       else Variable() for v in variables],
            causal_edges=[CausalEdge.from_dict(e) if isinstance(e, Mapping)
                          else CausalEdge() for e in edges],
            confounder_bindings=[ConfounderBinding.from_dict(b) if isinstance(b, Mapping)
                                 else ConfounderBinding() for b in bindings],
            declared_operations=[{
                "variable_id": str(x.get("variable_id", "")),
                "operation": str(x.get("operation", "")),
            } if isinstance(x, Mapping) else {"variable_id": "", "operation": str(x)}
                for x in ops],
            primary_metric_variable=str(payload.get("primary_metric_variable", "")),
            config=dict(payload.get("config", {})),
            unit_overrides={str(k): dict(v) for k, v in overrides.items()}
            if isinstance(overrides, Mapping) else {},
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（真实实现：Unicode 折叠、编辑距离、Jaccard）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 归一化后去掉组合记号，得到可比较的 ASCII 近似串。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_name(text: str) -> str:
    """变量名判重用的稳定键：折叠空白、标点、大小写与重音。"""
    folded = fold_unicode(normalize_whitespace(text)).lower()
    translated = folded.translate(_PUNCT_TABLE)
    return " ".join(translated.split())


def slugify(text: str, *, max_length: int = 48) -> str:
    """把任意名称转成 027 指标键可用的小写连字符片段。"""
    folded = fold_unicode(str(text)).lower()
    pieces = [p for p in _NON_ALNUM_RE.split(folded) if p]
    result = "-".join(pieces)
    return result[:max_length].strip("-") or "metric"


def levenshtein(left: str, right: str) -> int:
    """标准 Levenshtein 编辑距离，O(len(a)*len(b)) 动态规划。"""
    a, b = str(left), str(right)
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
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            substitute = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度 1 - dist/maxlen，落在 [0,1]。"""
    a, b = normalize_name(left), normalize_name(right)
    if not a and not b:
        return 1.0
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def token_jaccard(left: str, right: str) -> float:
    """词项集合的 Jaccard 相似度（用于定义重复检测的辅助信号）。"""
    a = set(_WORD_RE.findall(normalize_name(left)))
    b = set(_WORD_RE.findall(normalize_name(right)))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def is_valid_id(value: str) -> bool:
    """变量 ID 规则：字母开头，仅含字母/数字/点/下划线/连字符。"""
    return bool(_ID_RE.match(str(value).strip()))


# ---------------------------------------------------------------------------
# 4. 量纲体系与单位换算（真实实现：量纲解析、规范式、换算、一致性）
# ---------------------------------------------------------------------------


def effective_unit_table(overrides: Mapping[str, Any] | None = None
                         ) -> dict[str, dict[str, Any]]:
    """构建可用单位表：默认表 + 输入覆盖（可配置单位系统）。"""
    table: dict[str, dict[str, Any]] = {
        key: dict(spec) for key, spec in UNIT_DEFINITIONS.items()
    }
    if isinstance(overrides, Mapping):
        for unit, spec in overrides.items():
            key = str(unit).strip()
            if not key or not isinstance(spec, Mapping):
                raise DimensionError(f"单位覆盖项 {unit!r} 不合法")
            base = dict(table.get(key, {
                "dimension": "1", "family": key, "factor": 1.0,
                "offset": 0.0, "label": key,
            }))
            for field_name in ("dimension", "family", "factor", "offset", "label"):
                if field_name in spec:
                    base[field_name] = spec[field_name]
            factor = float(base["factor"])
            if not math.isfinite(factor) or factor <= 0.0:
                raise DimensionError(f"单位 {key!r} 的 factor 必须为正有限数")
            table[key] = base
    return table


def parse_dimension(text: Any) -> DimensionVector:
    """把量纲字符串解析为向量。

    支持 ``"1"`` / ``""``（无量纲）、``"T"``、``"L^2"``、``"L T^-2"``、
    ``"L/T"``、``"L*T^-1"`` 等写法；``/`` 后的指数取负；相同符号指数累加。
    """
    raw = str(text or "").strip()
    if raw in ("", "1", "dimensionless", "DIMENSIONLESS", "无量纲"):
        return DimensionVector(exponents={})
    numerator, _, denominator = raw.partition("/")
    exponents: dict[str, int] = {}
    for sign, part in ((1, numerator), (-1, denominator)):
        if not part.strip():
            continue
        for match in _DIM_TOKEN_RE.finditer(part):
            symbol = match.group(1).upper()
            power = int(match.group(2)) if match.group(2) else 1
            exponents[symbol] = exponents.get(symbol, 0) + sign * power
    cleaned = {k: v for k, v in exponents.items() if v != 0}
    return DimensionVector(exponents=cleaned)


def canonical_dimension(text: Any) -> str:
    """量纲字符串的规范式（排序、合并、去零），用于相等性比较。"""
    return parse_dimension(text).canonical


def dimension_of_unit(unit: Any,
                      table: Mapping[str, dict[str, Any]] | None = None
                      ) -> DimensionVector:
    """由单位查量纲向量；未知单位抛 DimensionError。"""
    active = UNIT_DEFINITIONS if table is None else table
    key = str(unit).strip()
    if key not in active:
        raise DimensionError(f"未知单位 {key!r}（不在单位换算表中）")
    return parse_dimension(active[key]["dimension"])


def unit_of_family(table: Mapping[str, dict[str, Any]], family: str) -> str:
    """取某量纲族里 factor==1 且 offset==0 的基准单位名。"""
    candidates = [
        name for name, spec in table.items()
        if spec.get("family") == family
        and float(spec.get("factor", 0.0)) == 1.0
        and float(spec.get("offset", 0.0)) == 0.0
    ]
    if not candidates:
        raise DimensionError(f"量纲族 {family!r} 缺少基准单位")
    return sorted(candidates)[0]


def dimensions_equal(unit_a: Any, unit_b: Any,
                     table: Mapping[str, dict[str, Any]] | None = None) -> bool:
    """两个单位的量纲是否一致（以规范式比较）。"""
    active = UNIT_DEFINITIONS if table is None else table
    return dimension_of_unit(unit_a, active) == dimension_of_unit(unit_b, active)


def to_base_unit(value: float, unit: Any,
                 table: Mapping[str, dict[str, Any]] | None = None) -> float:
    """把某单位下的数值换算为该族基准单位数值。"""
    active = UNIT_DEFINITIONS if table is None else table
    key = str(unit).strip()
    if key not in active:
        raise DimensionError(f"未知单位 {key!r}")
    spec = active[key]
    return float(value) * float(spec["factor"]) + float(spec["offset"])


def from_base_unit(base: float, unit: Any,
                   table: Mapping[str, dict[str, Any]] | None = None) -> float:
    """把基准单位数值换算回目标单位数值。"""
    active = UNIT_DEFINITIONS if table is None else table
    key = str(unit).strip()
    if key not in active:
        raise DimensionError(f"未知单位 {key!r}")
    spec = active[key]
    factor = float(spec["factor"])
    if factor <= 0.0:
        raise DimensionError(f"单位 {key!r} 的 factor 非正")
    return (float(base) - float(spec["offset"])) / factor


def convert_unit(value: float, src: Any, dst: Any,
                 table: Mapping[str, dict[str, Any]] | None = None) -> float:
    """把 value 从 src 单位换算为 dst 单位。

    约束：两端单位已知、量纲规范式相同、属于同一 family（阻止跨语义换算）；
    温度这类带 offset 的单位通过 to_base/from_base 正确处理。
    已知参考：1 h -> 3600 s，1 km -> 1000 m，0 degC -> 273.15 K。
    """
    active = UNIT_DEFINITIONS if table is None else table
    src_key, dst_key = str(src).strip(), str(dst).strip()
    if src_key not in active or dst_key not in active:
        raise DimensionError(f"换算含未知单位：{src_key!r} -> {dst_key!r}")
    if not dimensions_equal(src_key, dst_key, active):
        raise DimensionError(f"量纲不一致，无法换算：{src_key!r} -> {dst_key!r}")
    if active[src_key]["family"] != active[dst_key]["family"]:
        raise DimensionError(
            f"跨量纲族禁止换算：{active[src_key]['family']} != "
            f"{active[dst_key]['family']}")
    base = to_base_unit(float(value), src_key, active)
    return from_base_unit(base, dst_key, active)


def build_unit_table(table: Mapping[str, dict[str, Any]]
                     ) -> dict[str, Any]:
    """生成单位换算表：逐单位行 + 逐族"1 单位 -> 基准单位"换算示例矩阵。"""
    rows: list[dict[str, Any]] = []
    for name in sorted(table):
        spec = table[name]
        vec = parse_dimension(spec["dimension"])
        rows.append({
            "unit": name,
            "label": str(spec.get("label", name)),
            "family": str(spec.get("family", "")),
            "dimension": spec["dimension"],
            "dimension_canonical": vec.canonical,
            "factor_to_base": float(spec["factor"]),
            "offset_to_base": float(spec["offset"]),
        })
    examples: list[dict[str, Any]] = []
    families = sorted({str(spec.get("family", "")) for spec in table.values()})
    for family in families:
        base = unit_of_family(table, family)
        for name in sorted(k for k, v in table.items()
                           if v.get("family") == family):
            converted = convert_unit(1.0, name, base, table)
            examples.append({
                "family": family,
                "from_unit": name,
                "to_base_unit": base,
                "input_value": 1.0,
                "converted_value": round(converted, 12),
            })
    return {
        "units": rows,
        "families": families,
        "examples": examples,
        "unit_count": len(rows),
        "example_count": len(examples),
    }


# ---------------------------------------------------------------------------
# 5. 测量层级与允许运算（真实实现：层级累进运算集合、兼容性校验）
# ---------------------------------------------------------------------------


def allowed_operations(level: str) -> list[str]:
    """返回某测量层级允许的全部运算（排序列表）。"""
    if level not in LEVEL_OPERATIONS:
        raise MeasurementLevelError(f"未知测量层级 {level!r}")
    return sorted(LEVEL_OPERATIONS[level])


def operation_allowed(level: str, operation: str) -> bool:
    """判断某运算是否被某测量层级允许。"""
    if level not in LEVEL_OPERATIONS:
        return False
    return str(operation).strip().lower() in LEVEL_OPERATIONS[level]


def level_accepts_var_type(level: str, var_type: str) -> bool:
    """测量层级与变量类型是否兼容。"""
    return str(var_type).strip().lower() in LEVEL_VAR_TYPE_COMPAT.get(level, frozenset())


def aggregation_for_level(level: str) -> str:
    """由测量层级推导默认聚合方式。"""
    return AGGREGATION_BY_LEVEL.get(level, "mode")


# ---------------------------------------------------------------------------
# 6. 校验算法（真实实现：四类齐全、唯一性、操作性、冲突、量纲、层级、方向）
# ---------------------------------------------------------------------------


def check_role_coverage(variables: Sequence[Variable],
                        min_count: int = DEFAULT_MIN_ROLE_COUNT
                        ) -> dict[str, Any]:
    """四类角色是否齐全：逐类计数，返回缺失角色清单。"""
    counts = {role: 0 for role in ROLE_ENUM}
    for var in variables:
        for role in var.effective_roles():
            if role in counts:
                counts[role] += 1
    missing = [role for role in ROLE_ENUM if counts[role] < int(min_count)]
    return {
        "counts": counts,
        "missing": missing,
        "ok": not missing,
        "min_count": int(min_count),
        "role_labels": {r: ROLE_LABELS[r] for r in ROLE_ENUM},
    }


def check_id_uniqueness(variables: Sequence[Variable]) -> dict[str, Any]:
    """变量 ID 唯一性；返回重复 ID 与非法 ID。"""
    seen: dict[str, int] = {}
    duplicates: list[str] = []
    invalid: list[str] = []
    for var in variables:
        if not is_valid_id(var.id) or not var.id.strip():
            invalid.append(var.id)
        if var.id in seen:
            duplicates.append(var.id)
        else:
            seen[var.id] = 1
    return {
        "ok": not duplicates and not invalid,
        "duplicates": sorted(set(duplicates)),
        "invalid_ids": invalid,
        "total": len(variables),
    }


def check_operational_completeness(variables: Sequence[Variable]
                                   ) -> dict[str, Any]:
    """逐变量校验操作性测量定义四要素（缺一即不合格）。"""
    per_variable: list[dict[str, Any]] = []
    for var in variables:
        missing = var.measurement.missing_fields()
        per_variable.append({
            "variable_id": var.id,
            "role": var.role,
            "operational": not missing,
            "missing_fields": missing,
            "present_fields": [f for f in OPERATIONAL_FIELDS
                               if f not in missing],
        })
    operational_count = sum(1 for row in per_variable if row["operational"])
    return {
        "all_ok": operational_count == len(variables) and bool(variables),
        "per_variable": per_variable,
        "operational_count": operational_count,
        "total": len(variables),
        "required_fields": list(OPERATIONAL_FIELDS),
    }


def detect_role_conflicts(variables: Sequence[Variable]) -> list[dict[str, Any]]:
    """角色冲突检测：同一变量不得同时为 IV 与 DV；同时校验角色取值合法。"""
    conflicts: list[dict[str, Any]] = []
    for var in variables:
        roles = var.effective_roles()
        illegal = sorted(r for r in roles if r not in ROLE_ENUM)
        if illegal:
            conflicts.append({
                "variable_id": var.id,
                "roles": sorted(roles),
                "reason": "unknown_role",
                "detail": f"含未声明角色 {illegal}",
            })
        if ROLE_IV in roles and ROLE_DV in roles:
            conflicts.append({
                "variable_id": var.id,
                "roles": sorted(roles),
                "reason": "iv_dv_conflict",
                "detail": "同一变量同时声明 IV 与 DV",
            })
    return conflicts


def check_dimension_consistency(variables: Sequence[Variable],
                                table: Mapping[str, dict[str, Any]]
                                ) -> dict[str, Any]:
    """量纲一致性：单位可解析、声明量纲与单位量纲一致、取值范围自洽。"""
    rows: list[dict[str, Any]] = []
    issues: list[dict[str, str]] = []
    for var in variables:
        unit = var.measurement.unit.strip()
        declared = var.measurement.dimension.strip()
        row: dict[str, Any] = {
            "variable_id": var.id,
            "unit": unit,
            "declared_dimension": declared,
        }
        if not unit:
            issues.append({"path": f"variables[{var.id}].measurement.unit",
                           "message": "单位为空，无法判断量纲", "severity": "error"})
            row["unit_dimension"] = ""
            row["consistent"] = False
            rows.append(row)
            continue
        try:
            vec = dimension_of_unit(unit, table)
        except DimensionError as exc:
            issues.append({"path": f"variables[{var.id}].measurement.unit",
                           "message": str(exc), "severity": "error"})
            row["unit_dimension"] = ""
            row["consistent"] = False
            rows.append(row)
            continue
        row["unit_dimension"] = vec.canonical
        declared_canonical = canonical_dimension(declared)
        row["declared_dimension_canonical"] = declared_canonical
        consistent = (declared_canonical == vec.canonical)
        row["consistent"] = consistent
        if not consistent:
            issues.append({
                "path": f"variables[{var.id}].measurement.dimension",
                "message": f"声明量纲 {declared_canonical} 与单位量纲 "
                           f"{vec.canonical} 不一致",
                "severity": "error",
            })
        if float(var.measurement.range_min) > float(var.measurement.range_max):
            issues.append({
                "path": f"variables[{var.id}].measurement.range",
                "message": "取值范围下限大于上限",
                "severity": "error",
            })
            row["consistent"] = False
        rows.append(row)
    return {
        "ok": not issues,
        "rows": rows,
        "issues": issues,
        "consistent_count": sum(1 for r in rows if r["consistent"]),
        "total": len(variables),
    }


def check_level_var_type(variables: Sequence[Variable]) -> list[dict[str, str]]:
    """测量层级取值合法性 + 层级/变量类型兼容性。"""
    issues: list[dict[str, str]] = []
    for var in variables:
        level = var.measurement.level
        if level not in MEASUREMENT_LEVELS:
            issues.append({
                "path": f"variables[{var.id}].measurement.level",
                "message": f"未知测量层级 {level!r}",
                "severity": "error",
            })
            continue
        if not level_accepts_var_type(level, var.var_type):
            issues.append({
                "path": f"variables[{var.id}].var_type",
                "message": f"变量类型 {var.var_type!r} 与层级 {level!r} 不兼容",
                "severity": "error",
            })
    return issues


def validate_directions(variables: Sequence[Variable]) -> list[dict[str, str]]:
    """解读方向取值合法性（对接 027 的"解读方向"字段）。"""
    issues: list[dict[str, str]] = []
    for var in variables:
        if var.direction not in DIRECTIONS:
            issues.append({
                "path": f"variables[{var.id}].direction",
                "message": f"解读方向 {var.direction!r} 不在 {list(DIRECTIONS)}",
                "severity": "error",
            })
    return issues


def validate_declared_operations(variables: Sequence[Variable],
                                 declarations: Sequence[Mapping[str, Any]]
                                 ) -> dict[str, Any]:
    """允许运算校验：每条 (变量, 运算) 声明是否被该变量测量层级允许。"""
    by_id = {v.id: v for v in variables}
    rows: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    for index, declaration in enumerate(declarations):
        vid = str(declaration.get("variable_id", ""))
        operation = str(declaration.get("operation", "")).strip().lower()
        var = by_id.get(vid)
        if var is None:
            violations.append({
                "index": index, "variable_id": vid, "operation": operation,
                "reason": "unknown_variable",
            })
            rows.append({"variable_id": vid, "operation": operation,
                         "level": "", "allowed": False})
            continue
        level = var.measurement.level
        allowed = operation_allowed(level, operation)
        rows.append({"variable_id": vid, "operation": operation,
                     "level": level, "allowed": allowed})
        if not allowed:
            violations.append({
                "index": index, "variable_id": vid, "operation": operation,
                "level": level, "reason": "operation_not_allowed_for_level",
            })
    return {
        "ok": not violations,
        "rows": rows,
        "violations": violations,
        "total": len(declarations),
        "allowed_count": sum(1 for r in rows if r["allowed"]),
        "level_operations": {k: sorted(v) for k, v in LEVEL_OPERATIONS.items()},
    }


def validate_primary_metric(variables: Sequence[Variable],
                            primary_id: str) -> dict[str, Any]:
    """主指标唯一且预先声明：必须存在、角色为 DV、且恰有一个。"""
    by_id = {v.id: v for v in variables}
    issues: list[dict[str, str]] = []
    if not primary_id.strip():
        issues.append({"path": "primary_metric_variable",
                       "message": "未预先声明主指标变量", "severity": "error"})
    elif primary_id not in by_id:
        issues.append({"path": "primary_metric_variable",
                       "message": f"主指标变量 {primary_id!r} 不存在",
                       "severity": "error"})
    elif by_id[primary_id].role != ROLE_DV:
        issues.append({"path": "primary_metric_variable",
                       "message": "主指标变量角色必须为 DV", "severity": "error"})
    return {
        "ok": not issues,
        "primary_metric_variable": primary_id,
        "issues": issues,
        "unique": primary_id.strip() != "",
    }


# ---------------------------------------------------------------------------
# 7. 重复与共线检测（真实实现：名称指纹、Pearson 相关、取值范围重叠）
# ---------------------------------------------------------------------------


def pearson_correlation(x: Sequence[float], y: Sequence[float]) -> float:
    """纯标准库 Pearson 积差相关系数；方差为零或样本不足返回 0.0。"""
    xs = [float(v) for v in x]
    ys = [float(v) for v in y]
    if len(xs) != len(ys):
        raise OperationalizationError("pearson_correlation 输入序列长度不一致")
    if len(xs) < 2:
        return 0.0
    mean_x = math.fsum(xs) / len(xs)
    mean_y = math.fsum(ys) / len(ys)
    cov = math.fsum((a - mean_x) * (b - mean_y)
                    for a, b in zip(xs, ys))
    var_x = math.fsum((a - mean_x) ** 2 for a in xs)
    var_y = math.fsum((b - mean_y) ** 2 for b in ys)
    if var_x <= 0.0 or var_y <= 0.0:
        return 0.0
    value = cov / math.sqrt(var_x * var_y)
    return max(-1.0, min(1.0, value))


def range_overlap(a_min: float, a_max: float,
                  b_min: float, b_max: float) -> float:
    """两个闭区间的重叠比例（交长/并长），落在 [0,1]。"""
    lo_a, hi_a = min(a_min, a_max), max(a_min, a_max)
    lo_b, hi_b = min(b_min, b_max), max(b_min, b_max)
    overlap_lo, overlap_hi = max(lo_a, lo_b), min(hi_a, hi_b)
    union_lo, union_hi = min(lo_a, lo_b), max(hi_a, hi_b)
    union_len = union_hi - union_lo
    if union_len <= 0.0:
        return 0.0
    overlap_len = max(0.0, overlap_hi - overlap_lo)
    return min(1.0, overlap_len / union_len)


def detect_duplicate_variables(
        variables: Sequence[Variable],
        name_threshold: float = DEFAULT_DUPLICATE_NAME_THRESHOLD,
) -> list[dict[str, Any]]:
    """变量重复检测：名称高度相似，或 (单位+测量方法+来源+层级) 完全一致。"""
    duplicates: list[dict[str, Any]] = []
    for i in range(len(variables)):
        for j in range(i + 1, len(variables)):
            a, b = variables[i], variables[j]
            name_sim = normalized_similarity(a.name, b.name)
            reasons: list[str] = []
            if a.id == b.id:
                reasons.append("same_id")
            if name_sim >= name_threshold and normalize_name(a.name):
                reasons.append("similar_name")
            same_definition = (
                a.measurement.unit.strip() == b.measurement.unit.strip()
                and normalize_name(a.measurement.method)
                == normalize_name(b.measurement.method)
                and normalize_name(a.measurement.source)
                == normalize_name(b.measurement.source)
                and a.measurement.level == b.measurement.level
            )
            if same_definition and a.name and b.name:
                reasons.append("identical_measurement_definition")
            if reasons:
                duplicates.append({
                    "a": a.id, "b": b.id,
                    "a_name": a.name, "b_name": b.name,
                    "name_similarity": round(name_sim, 6),
                    "reasons": sorted(set(reasons)),
                })
    return duplicates


def compute_collinearity(
        variables: Sequence[Variable],
        table: Mapping[str, dict[str, Any]],
        threshold: float = DEFAULT_COLLINEARITY_THRESHOLD,
) -> dict[str, Any]:
    """变量间共线/重复检测。

    对每个变量对计算：
      * 结构信号：量纲是否相同、单位是否相同、取值范围重叠度、来源是否相同；
      * 数值信号：若两侧层级都允许 pearson 且 probe 等长，计算 |Pearson r|；
      * 命中条件：|r| >= threshold 或结构指纹完全一致；
      * 每个命中项给出处理建议（如实标记，不替研究者删变量）。
    """
    rows: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    for i in range(len(variables)):
        for j in range(i + 1, len(variables)):
            a, b = variables[i], variables[j]
            ma, mb = a.measurement, b.measurement
            try:
                dim_equal = dimension_of_unit(ma.unit, table) == dimension_of_unit(
                    mb.unit, table)
            except DimensionError:
                dim_equal = False
            overlap = range_overlap(ma.range_min, ma.range_max,
                                    mb.range_min, mb.range_max)
            same_source = normalize_name(ma.source) == normalize_name(mb.source)
            same_method = normalize_name(ma.method) == normalize_name(mb.method)
            pearson: float | None = None
            can_pearson = (operation_allowed(ma.level, "pearson")
                           and operation_allowed(mb.level, "pearson")
                           and len(a.probe) == len(b.probe)
                           and len(a.probe) >= 2)
            if can_pearson:
                try:
                    pearson = round(pearson_correlation(a.probe, b.probe), 6)
                except OperationalizationError:
                    pearson = None
            structure_score = round(
                0.30 * (1.0 if dim_equal else 0.0)
                + 0.25 * overlap
                + 0.25 * (1.0 if same_source else 0.0)
                + 0.20 * (1.0 if same_method else 0.0), 6)
            numerical_hit = pearson is not None and abs(pearson) >= float(threshold)
            structure_hit = (dim_equal and same_source and same_method
                             and overlap >= DEFAULT_RANGE_OVERLAP_THRESHOLD)
            hit = bool(numerical_hit or structure_hit)
            row = {
                "a": a.id, "b": b.id,
                "dimension_equal": dim_equal,
                "range_overlap": round(overlap, 6),
                "same_source": same_source,
                "same_method": same_method,
                "pearson_r": pearson,
                "structure_score": structure_score,
                "flagged": hit,
            }
            rows.append(row)
            if hit:
                signal = "pearson" if numerical_hit else "structure"
                flagged.append({
                    "a": a.id, "b": b.id,
                    "signal": signal,
                    "pearson_r": pearson,
                    "dimension_equal": dim_equal,
                    "roles": sorted({a.role, b.role}),
                    "recommendation": (
                        "两变量观测高度共线：人工核查是否重复测量同一构念，"
                        "择一保留或显式构造合成指标，避免同时进入同一模型"
                    ),
                })
    pair_total = len(variables) * (len(variables) - 1) // 2
    return {
        "threshold": float(threshold),
        "pair_count": pair_total,
        "matrix": rows,
        "flagged": flagged,
        "flagged_count": len(flagged),
        "matrix_complete": len(rows) == pair_total,
    }


# ---------------------------------------------------------------------------
# 8. IV -> DV 因果方向与混杂绑定关系图（真实实现：邻接表、环检测、绑定校验）
# ---------------------------------------------------------------------------


def detect_cycles(adjacency: Mapping[str, Sequence[str]]) -> bool:
    """Kahn 拓扑排序判环：返回 True 表示有向图存在环。"""
    nodes: set[str] = set(adjacency)
    for successors in adjacency.values():
        nodes.update(successors)
    indegree = {node: 0 for node in nodes}
    for successors in adjacency.values():
        for target in successors:
            if target in indegree:
                indegree[target] += 1
    queue = [node for node in sorted(nodes) if indegree[node] == 0]
    visited = 0
    while queue:
        node = queue.pop(0)
        visited += 1
        for target in sorted(adjacency.get(node, [])):
            if target in indegree:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
    return visited != len(nodes)


def build_causal_graph(variables: Sequence[Variable],
                       edges: Sequence[CausalEdge],
                       bindings: Sequence[ConfounderBinding]) -> dict[str, Any]:
    """构建关系图：节点、IV->DV 邻接表、入/出度、混杂绑定、Mermaid 文本。"""
    by_id = {v.id: v for v in variables}
    adjacency: dict[str, list[str]] = {v.id: [] for v in variables}
    edge_rows: list[dict[str, Any]] = []
    for edge in edges:
        if edge.from_id in adjacency and edge.to_id in by_id:
            adjacency[edge.from_id].append(edge.to_id)
        edge_rows.append(edge.to_dict())
    outdegree = {k: len(v) for k, v in adjacency.items()}
    indegree = {v.id: 0 for v in variables}
    for targets in adjacency.values():
        for target in targets:
            if target in indegree:
                indegree[target] += 1
    mermaid: list[str] = ["graph LR"]
    for var in variables:
        label = re.sub(r"[\"\[\]]", "", var.name)[:20] or var.id
        mermaid.append(f"    {var.id}[\"{var.id} {label}\"]")
    for edge in edges:
        if edge.from_id in by_id and edge.to_id in by_id:
            mermaid.append(f"    {edge.from_id} -->|{edge.kind}| {edge.to_id}")
    for binding in bindings:
        if binding.confounder_id in by_id and binding.iv_id in by_id:
            mermaid.append(
                f"    {binding.confounder_id} -.->|confounds| {binding.iv_id}")
        if binding.confounder_id in by_id and binding.dv_id in by_id:
            mermaid.append(
                f"    {binding.confounder_id} -.->|confounds| {binding.dv_id}")
    return {
        "nodes": [{"id": v.id, "role": v.role, "name": v.name}
                  for v in variables],
        "edges": edge_rows,
        "adjacency": {k: sorted(v) for k, v in adjacency.items()},
        "indegree": indegree,
        "outdegree": outdegree,
        "confounder_bindings": [b.to_dict() for b in bindings],
        "mermaid": "\n".join(mermaid),
        "has_cycle": detect_cycles(adjacency),
    }


def validate_causal_edges(variables: Sequence[Variable],
                          edges: Sequence[CausalEdge],
                          bindings: Sequence[ConfounderBinding],
                          graph: Mapping[str, Any]) -> list[dict[str, str]]:
    """因果边合法性：端点存在、IV->DV 方向、无自环、每 IV 有出边/每 DV 有入边、
    混杂绑定角色正确且绑定到真实存在的 IV->DV 边、每个混杂变量至少绑定一次、
    因果图无环。"""
    issues: list[dict[str, str]] = []
    by_id = {v.id: v for v in variables}
    causal_pairs = {(e.from_id, e.to_id) for e in edges if e.kind == EDGE_CAUSAL}
    for index, edge in enumerate(edges):
        path = f"causal_edges[{index}].{edge.edge_id or edge.from_id}"
        if edge.from_id not in by_id or edge.to_id not in by_id:
            issues.append({"path": path, "severity": "error",
                           "message": "因果边端点引用了不存在的变量"})
            continue
        if edge.from_id == edge.to_id:
            issues.append({"path": path, "severity": "error",
                           "message": "因果边不允许自环"})
        if edge.kind not in EDGE_KINDS:
            issues.append({"path": path, "severity": "error",
                           "message": f"未知边类型 {edge.kind!r}"})
        from_roles = by_id[edge.from_id].effective_roles()
        to_roles = by_id[edge.to_id].effective_roles()
        if ROLE_IV not in from_roles:
            issues.append({"path": path, "severity": "error",
                           "message": "causal 边起点必须是 IV"})
        if ROLE_DV not in to_roles:
            issues.append({"path": path, "severity": "error",
                           "message": "causal 边终点必须是 DV"})
    iv_ids = {v.id for v in variables if v.role == ROLE_IV}
    dv_ids = {v.id for v in variables if v.role == ROLE_DV}
    for iv in sorted(iv_ids):
        if graph["outdegree"].get(iv, 0) < 1:
            issues.append({"path": f"variables[{iv}]", "severity": "error",
                           "message": "IV 缺少指向 DV 的因果出边"})
    for dv in sorted(dv_ids):
        if graph["indegree"].get(dv, 0) < 1:
            issues.append({"path": f"variables[{dv}]", "severity": "error",
                           "message": "DV 缺少来自 IV 的因果入边"})
    bound_confounders: set[str] = set()
    for index, binding in enumerate(bindings):
        path = f"confounder_bindings[{index}].{binding.binding_id or binding.confounder_id}"
        for key in ("confounder_id", "iv_id", "dv_id"):
            if getattr(binding, key) not in by_id:
                issues.append({"path": path, "severity": "error",
                               "message": f"{key} 引用了不存在的变量"})
        if binding.confounder_id in by_id:
            if by_id[binding.confounder_id].role != ROLE_CONFOUNDER:
                issues.append({"path": path, "severity": "error",
                               "message": "绑定主体角色必须为 CONFOUNDER"})
            bound_confounders.add(binding.confounder_id)
        if (binding.iv_id, binding.dv_id) not in causal_pairs:
            issues.append({"path": path, "severity": "error",
                           "message": "混杂绑定未对应到真实存在的 IV->DV 因果边"})
    for var in variables:
        if var.role == ROLE_CONFOUNDER and var.id not in bound_confounders:
            issues.append({"path": f"variables[{var.id}]", "severity": "error",
                           "message": "混杂变量未绑定到任何 IV->DV 关系"})
    if graph.get("has_cycle"):
        issues.append({"path": "causal_graph", "severity": "error",
                       "message": "因果方向图存在环"})
    return issues


# ---------------------------------------------------------------------------
# 9. 027 指标可对接字段（真实实现：逐变量生成指标桥接记录）
# ---------------------------------------------------------------------------


def build_metric_bridge(variables: Sequence[Variable],
                        primary_id: str,
                        table: Mapping[str, dict[str, Any]]) -> list[MetricBridge]:
    """把每个变量转成 027 指标字典可直接对接的字段记录。"""
    bridges: list[MetricBridge] = []
    for var in variables:
        m = var.measurement
        try:
            dimension_canonical = dimension_of_unit(m.unit, table).canonical
        except DimensionError:
            dimension_canonical = canonical_dimension(m.dimension)
        bridges.append(MetricBridge(
            variable_id=var.id,
            metric_key="metric_" + slugify(var.name or var.id),
            role=var.role,
            unit=m.unit,
            dimension=dimension_canonical,
            level=m.level,
            range_min=float(m.range_min),
            range_max=float(m.range_max),
            method=m.method,
            source=m.source,
            timepoint=m.timepoint,
            aggregation=aggregation_for_level(m.level),
            interpretation_direction=var.direction,
            formula_ref=m.formula_ref,
            formula_status="deferred_to_step_027",
            primary_metric_candidate=(var.role == ROLE_DV),
            is_primary=(var.id == primary_id),
            downstream_step="027",
        ))
    return bridges


# ---------------------------------------------------------------------------
# 10. 输入装载与配置（真实实现：ctx.require_input，缺输入由框架阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：默认值可被 ctx.config_value() 覆盖。"""
    return {
        "collinearity_threshold": float(ctx.config_value(
            "collinearity_threshold", DEFAULT_COLLINEARITY_THRESHOLD)),
        "min_role_count": int(ctx.config_value(
            "min_role_count", DEFAULT_MIN_ROLE_COUNT)),
        "duplicate_name_threshold": float(ctx.config_value(
            "duplicate_name_threshold", DEFAULT_DUPLICATE_NAME_THRESHOLD)),
        "range_overlap_threshold": float(ctx.config_value(
            "range_overlap_threshold", DEFAULT_RANGE_OVERLAP_THRESHOLD)),
        "reference_unit": str(ctx.config_value(
            "reference_unit", DEFAULT_REFERENCE_UNIT)),
    }


def _coerce_operation(item: Any, index: int) -> dict[str, str]:
    if not isinstance(item, Mapping):
        raise VariableSchemaError(f"declared_operations[{index}] 必须是对象")
    vid = str(item.get("variable_id", "")).strip()
    op = str(item.get("operation", "")).strip().lower()
    if not vid or not op:
        raise VariableSchemaError(
            f"declared_operations[{index}] 缺 variable_id 或 operation")
    return {"variable_id": vid, "operation": op}


def load_dataset(ctx: Any, config: Mapping[str, Any]) -> VariableSet:
    """从 026_input.json 装载全部材料；缺输入一律由框架抛 EvidenceError。

    字段严格校验：顶层对象、variables 非空数组、ID 合法、角色/层级/方向合法；
    不合规抛领域异常（会被 execute 转成 blocked，不生成假产物）。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise VariableSchemaError("026_input.json 顶层必须是对象")
    raw_variables = payload.get("variables")
    if not isinstance(raw_variables, list) or not raw_variables:
        raise VariableSchemaError("026_input.json 缺非空的 variables 数组")
    variables: list[Variable] = []
    for index, item in enumerate(raw_variables):
        if not isinstance(item, Mapping):
            raise VariableSchemaError(f"variables[{index}] 不是对象")
        var = Variable.from_dict(item)
        if not var.id.strip() or not is_valid_id(var.id):
            raise VariableSchemaError(f"variables[{index}].id 非法：{var.id!r}")
        if var.role not in ROLE_ENUM:
            raise VariableSchemaError(
                f"variables[{index}].role 非法：{var.role!r}")
        variables.append(var)
    edges: list[CausalEdge] = []
    raw_edges = payload.get("causal_edges", [])
    if not isinstance(raw_edges, list):
        raise VariableSchemaError("causal_edges 必须是数组")
    for index, item in enumerate(raw_edges):
        if not isinstance(item, Mapping):
            raise VariableSchemaError(f"causal_edges[{index}] 不是对象")
        edges.append(CausalEdge.from_dict(item))
    bindings: list[ConfounderBinding] = []
    raw_bindings = payload.get("confounder_bindings", [])
    if not isinstance(raw_bindings, list):
        raise VariableSchemaError("confounder_bindings 必须是数组")
    for index, item in enumerate(raw_bindings):
        if not isinstance(item, Mapping):
            raise VariableSchemaError(f"confounder_bindings[{index}] 不是对象")
        bindings.append(ConfounderBinding.from_dict(item))
    operations = [_coerce_operation(item, i)
                  for i, item in enumerate(payload.get("declared_operations", []))]
    merged_config = dict(config)
    extra_config = payload.get("config", {})
    if isinstance(extra_config, Mapping):
        for key, value in extra_config.items():
            merged_config[str(key)] = value
    overrides = payload.get("unit_overrides", {})
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return VariableSet(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        variables=variables,
        causal_edges=edges,
        confounder_bindings=bindings,
        declared_operations=operations,
        primary_metric_variable=str(payload.get("primary_metric_variable", "")).strip(),
        config=merged_config,
        unit_overrides=dict(overrides) if isinstance(overrides, Mapping) else {},
        data_origin=origin,
        notice=normalize_whitespace(str(payload.get("notice", ""))),
    )


# ---------------------------------------------------------------------------
# 11. 分析编排：把各项真实算法结果汇总成 self.analysis
# ---------------------------------------------------------------------------


def analyze_dataset(dataset: VariableSet) -> dict[str, Any]:
    """运行全部校验/计算，返回结构化分析结果（不写盘、不产生结论文字）。"""
    table = effective_unit_table(dataset.unit_overrides)
    config = dataset.config
    variables = dataset.variables
    graph = build_causal_graph(variables, dataset.causal_edges,
                               dataset.confounder_bindings)
    analysis: dict[str, Any] = {
        "unit_table": build_unit_table(table),
        "role_coverage": check_role_coverage(
            variables, int(config.get("min_role_count", DEFAULT_MIN_ROLE_COUNT))),
        "id_uniqueness": check_id_uniqueness(variables),
        "operational": check_operational_completeness(variables),
        "role_conflicts": detect_role_conflicts(variables),
        "duplicates": detect_duplicate_variables(
            variables, float(config.get("duplicate_name_threshold",
                                        DEFAULT_DUPLICATE_NAME_THRESHOLD))),
        "dimension": check_dimension_consistency(variables, table),
        "level_issues": check_level_var_type(variables),
        "direction_issues": validate_directions(variables),
        "operations": validate_declared_operations(
            variables, dataset.declared_operations),
        "primary_metric": validate_primary_metric(
            variables, dataset.primary_metric_variable),
        "collinearity": compute_collinearity(
            variables, table,
            float(config.get("collinearity_threshold",
                             DEFAULT_COLLINEARITY_THRESHOLD))),
        "causal_graph": graph,
        "causal_issues": validate_causal_edges(
            variables, dataset.causal_edges,
            dataset.confounder_bindings, graph),
        "metric_bridge": build_metric_bridge(
            variables, dataset.primary_metric_variable, table),
    }
    # 汇总阻塞性错误：任何 error 都让 run() 抛异常，避免产出"看起来合格"的产物。
    issues: list[SchemaIssue] = []
    for item in analysis["dimension"]["issues"]:
        issues.append(SchemaIssue.from_dict(item))
    for item in analysis["level_issues"]:
        issues.append(SchemaIssue.from_dict(item))
    for item in analysis["direction_issues"]:
        issues.append(SchemaIssue.from_dict(item))
    for item in analysis["causal_issues"]:
        issues.append(SchemaIssue.from_dict(item))
    if not analysis["role_coverage"]["ok"]:
        issues.append(SchemaIssue(
            path="role_coverage", severity="error",
            message=f"四类角色不齐，缺 {analysis['role_coverage']['missing']}"))
    if not analysis["id_uniqueness"]["ok"]:
        issues.append(SchemaIssue(
            path="id_uniqueness", severity="error",
            message=f"ID 重复/非法：{analysis['id_uniqueness']}"))
    if not analysis["operational"]["all_ok"]:
        issues.append(SchemaIssue(
            path="operational", severity="error",
            message="存在操作性测量定义不完整的变量"))
    if analysis["role_conflicts"]:
        issues.append(SchemaIssue(
            path="role_conflicts", severity="error",
            message=f"角色冲突 {len(analysis['role_conflicts'])} 处"))
    if analysis["duplicates"]:
        issues.append(SchemaIssue(
            path="duplicates", severity="error",
            message=f"疑似重复变量 {len(analysis['duplicates'])} 对"))
    if not analysis["operations"]["ok"]:
        issues.append(SchemaIssue(
            path="operations", severity="error",
            message=f"声明运算越界 {len(analysis['operations']['violations'])} 条"))
    if not analysis["primary_metric"]["ok"]:
        issues.append(SchemaIssue(
            path="primary_metric", severity="error",
            message="主指标声明不合规"))
    analysis["issues"] = issues
    analysis["blocking_errors"] = [i for i in issues if i.severity == "error"]
    return analysis


# ---------------------------------------------------------------------------
# 12. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_variable_rows(dataset: VariableSet,
                         analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """变量明细 CSV：一行一个变量，字段扁平化。"""
    operational_map = {r["variable_id"]: r["operational"]
                       for r in analysis["operational"]["per_variable"]}
    dimension_map = {r["variable_id"]: r.get("consistent", False)
                     for r in analysis["dimension"]["rows"]}
    rows: list[dict[str, Any]] = []
    for var in dataset.variables:
        m = var.measurement
        rows.append({
            "id": var.id,
            "name": var.name,
            "role": var.role,
            "role_label": ROLE_LABELS.get(var.role, ""),
            "var_type": var.var_type,
            "measurement_level": m.level,
            "level_label": LEVEL_LABELS.get(m.level, ""),
            "unit": m.unit,
            "dimension": m.dimension,
            "range_min": m.range_min,
            "range_max": m.range_max,
            "method": m.method,
            "source": m.source,
            "timepoint": m.timepoint,
            "instrument": m.instrument,
            "formula_ref": m.formula_ref,
            "control_strategy": var.control_strategy,
            "direction": var.direction,
            "hypothesis_ref": var.hypothesis_ref,
            "operational": operational_map.get(var.id, False),
            "dimension_consistent": dimension_map.get(var.id, False),
            "probe_length": len(var.probe),
        })
    return rows


VARIABLE_CSV_FIELDS = (
    "id", "name", "role", "role_label", "var_type", "measurement_level",
    "level_label", "unit", "dimension", "range_min", "range_max", "method",
    "source", "timepoint", "instrument", "formula_ref", "control_strategy",
    "direction", "hypothesis_ref", "operational", "dimension_consistent",
    "probe_length",
)

UNIT_CSV_FIELDS = (
    "unit", "label", "family", "dimension", "dimension_canonical",
    "factor_to_base", "offset_to_base",
)

BRIDGE_CSV_FIELDS = (
    "variable_id", "metric_key", "role", "unit", "dimension", "level",
    "range_min", "range_max", "method", "source", "timepoint", "aggregation",
    "interpretation_direction", "formula_ref", "formula_status",
    "primary_metric_candidate", "is_primary", "downstream_step",
)


def build_main_payload(dataset: VariableSet,
                       analysis: Mapping[str, Any],
                       *, generated_at: str) -> dict[str, Any]:
    """主产物 026_variables.json 的完整结构（写盘与报告共用同一份数据）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "artifact": spec_of(STEP_NUM).artifact_rel,
        "generated_at": generated_at,
        "dataset": dataset.to_dict(),
        "role_enum": list(ROLE_ENUM),
        "role_labels": {k: v for k, v in ROLE_LABELS.items()},
        "measurement_levels": list(MEASUREMENT_LEVELS),
        "level_labels": {k: v for k, v in LEVEL_LABELS.items()},
        "level_operations": {k: sorted(v) for k, v in LEVEL_OPERATIONS.items()},
        "operational_fields": list(OPERATIONAL_FIELDS),
        "unit_table": analysis["unit_table"],
        "role_coverage": analysis["role_coverage"],
        "id_uniqueness": analysis["id_uniqueness"],
        "operational_definition_check": analysis["operational"],
        "role_conflicts": analysis["role_conflicts"],
        "duplicate_variables": analysis["duplicates"],
        "dimension_checks": analysis["dimension"],
        "level_issues": analysis["level_issues"],
        "direction_issues": analysis["direction_issues"],
        "operations_check": analysis["operations"],
        "primary_metric_check": analysis["primary_metric"],
        "collinearity": analysis["collinearity"],
        "causal_graph": analysis["causal_graph"],
        "causal_issues": analysis["causal_issues"],
        "metric_bridge": [b.to_dict() for b in analysis["metric_bridge"]],
        "schema_issues": [i.to_dict() for i in analysis["issues"]],
    }


def render_markdown(payload: Mapping[str, Any],
                    checks: Sequence[Check]) -> str:
    """渲染 026_variables.md：变量总表 + 各校验报告 + 关系图 + 027 对接 +
    验收断言表 + 口径说明。仅展示输入/计算字段，不补写研究结论。"""
    lines: list[str] = []
    dataset = payload["dataset"]
    variables = dataset["variables"]
    lines.append("# 026 operationalization · 变量操作化记录")
    lines.append("")
    lines.append(f"- 步骤：026/100 · {SLUG}")
    lines.append(f"- 项目：{dataset.get('project_title', '') or '（输入未提供）'}")
    lines.append(f"- 生成时间(UTC)：{payload['generated_at']}")
    lines.append(f"- 数据来源：{dataset.get('data_origin', '')}")
    lines.append(f"- 合成声明：{dataset.get('notice', '') or '（无）'}")
    lines.append(f"- 原始验收标准：{payload['spec_acceptance']}")
    lines.append(f"- 主产物：{payload['artifact']}")
    lines.append("")
    lines.append("## 1. 变量总表")
    lines.append("")
    var_rows = [[v["id"], v["name"], ROLE_LABELS.get(v["role"], v["role"]),
                 v["var_type"], LEVEL_LABELS.get(v["measurement"]["level"], ""),
                 v["measurement"]["unit"], v["measurement"]["dimension"],
                 f'{v["measurement"]["range_min"]}~{v["measurement"]["range_max"]}',
                 v["measurement"]["method"], v["measurement"]["source"],
                 v["measurement"]["timepoint"]]
                for v in variables]
    lines.append(io.markdown_table(
        ["ID", "名称", "角色", "类型", "层级", "单位", "量纲", "取值范围",
         "测量方法", "数据来源", "时间点"], var_rows))
    lines.append("")
    lines.append("## 2. 四类角色齐全性")
    lines.append("")
    coverage = payload["role_coverage"]
    cov_rows = [[ROLE_LABELS.get(r, r), r, coverage["counts"].get(r, 0),
                 "齐全" if coverage["counts"].get(r, 0) >= coverage["min_count"]
                 else "不足"]
                for r in ROLE_ENUM]
    lines.append(io.markdown_table(["角色", "枚举", "数量", "状态"], cov_rows))
    lines.append("")
    lines.append(f"- 四类齐全：{'是' if coverage['ok'] else '否'}；"
                 f"缺失角色：{coverage['missing']}")
    lines.append(f"- ID 唯一性：{'通过' if payload['id_uniqueness']['ok'] else '未通过'}；"
                 f"重复 {payload['id_uniqueness']['duplicates']}，"
                 f"非法 {payload['id_uniqueness']['invalid_ids']}")
    lines.append("")
    lines.append("## 3. 可操作测量定义完整性（四要素缺一即不合格）")
    lines.append("")
    op = payload["operational_definition_check"]
    op_rows = [[r["variable_id"], r["role"],
                "合格" if r["operational"] else "不合格",
                ",".join(r["missing_fields"]) or "无"]
               for r in op["per_variable"]]
    lines.append(io.markdown_table(
        ["变量", "角色", "操作性", "缺失要素"], op_rows))
    lines.append("")
    lines.append(f"- 四要素定义：{op['required_fields']}；"
                 f"合格 {op['operational_count']}/{op['total']}；"
                 f"整体 {'通过' if op['all_ok'] else '未通过'}")
    lines.append("")
    lines.append("## 4. 量纲一致性与单位换算表")
    lines.append("")
    dim = payload["dimension_checks"]
    dim_rows = [[r["variable_id"], r["unit"],
                 r.get("declared_dimension_canonical", r["declared_dimension"]),
                 r["unit_dimension"],
                 "一致" if r["consistent"] else "不一致"]
                for r in dim["rows"]]
    lines.append(io.markdown_table(
        ["变量", "单位", "声明量纲(规范式)", "单位量纲(规范式)", "判定"], dim_rows))
    lines.append("")
    unit_rows = [[u["unit"], u["label"], u["family"], u["dimension_canonical"],
                  u["factor_to_base"], u["offset_to_base"]]
                 for u in payload["unit_table"]["units"]]
    lines.append(io.markdown_table(
        ["单位", "名称", "量纲族", "量纲规范式", "到基准因子", "到基准偏移"],
        unit_rows))
    lines.append("")
    example_rows = [[e["from_unit"], e["to_base_unit"], e["input_value"],
                     e["converted_value"]]
                    for e in payload["unit_table"]["examples"]]
    lines.append("单位换算示例（1 单位换算为同族基准单位）：")
    lines.append("")
    lines.append(io.markdown_table(
        ["源单位", "基准单位", "输入值", "换算值"], example_rows))
    lines.append("")
    lines.append("## 5. 测量层级与允许运算")
    lines.append("")
    lines.append("- 层级顺序：定类 < 定序 < 定距 < 定比，运算集合逐级累加。")
    lines.append(f"- 运算声明校验：{'通过' if payload['operations_check']['ok'] else '未通过'}；"
                 f"允许 {payload['operations_check']['allowed_count']}"
                 f"/{payload['operations_check']['total']} 条；"
                 f"越界 {len(payload['operations_check']['violations'])} 条")
    lines.append(f"- 层级/变量类型问题：{len(payload['level_issues'])} 条；"
                 f"解读方向问题：{len(payload['direction_issues'])} 条")
    lines.append("")
    lines.append("## 6. 变量间共线 / 重复检测")
    lines.append("")
    col = payload["collinearity"]
    lines.append(f"- 变量对总数 {col['pair_count']}；矩阵完整 "
                 f"{'是' if col['matrix_complete'] else '否'}；"
                 f"阈值 |r| >= {col['threshold']}")
    lines.append(f"- 命中 {col['flagged_count']} 对；"
                 f"疑似重复变量 {len(payload['duplicate_variables'])} 对")
    lines.append("")
    if col["flagged"]:
        flag_rows = [[f["a"], f["b"], f["signal"],
                      f["pearson_r"] if f["pearson_r"] is not None else "N/A",
                      ",".join(f["roles"]), f["recommendation"]]
                     for f in col["flagged"]]
        lines.append(io.markdown_table(
            ["变量A", "变量B", "命中信号", "Pearson r", "角色", "处理建议"],
            flag_rows))
        lines.append("")
    lines.append("## 7. IV -> DV 因果方向与混杂绑定关系图")
    lines.append("")
    graph = payload["causal_graph"]
    lines.append("```mermaid")
    lines.append(graph["mermaid"])
    lines.append("```")
    lines.append("")
    edge_rows = [[e["edge_id"], e["from_id"], e["to_id"], e["kind"]]
                 for e in graph["edges"]]
    lines.append(io.markdown_table(
        ["边ID", "起点(IV)", "终点(DV)", "类型"], edge_rows))
    lines.append("")
    bind_rows = [[b["binding_id"], b["confounder_id"], b["iv_id"], b["dv_id"],
                  b["mechanism"]] for b in graph["confounder_bindings"]]
    lines.append(io.markdown_table(
        ["绑定ID", "混杂变量", "关联IV", "关联DV", "机制说明"], bind_rows))
    lines.append("")
    lines.append(f"- 因果图有环：{'是' if graph['has_cycle'] else '否'}；"
                 f"因果边校验问题 {len(payload['causal_issues'])} 条")
    lines.append(f"- 角色冲突：{len(payload['role_conflicts'])} 处"
                 "（同一变量不得同时为 IV 与 DV）")
    lines.append("")
    lines.append("## 8. 与 027 指标字典的可对接字段")
    lines.append("")
    bridge_rows = [[b["variable_id"], b["metric_key"], b["role"], b["unit"],
                    b["dimension"], b["level"], b["aggregation"],
                    b["interpretation_direction"], b["formula_status"],
                    "是" if b["is_primary"] else "否"]
                   for b in payload["metric_bridge"]]
    lines.append(io.markdown_table(
        ["变量", "指标键", "角色", "单位", "量纲", "层级", "聚合",
         "解读方向", "公式状态", "主指标"], bridge_rows))
    lines.append("")
    lines.append(f"- 主指标唯一且预先声明："
                 f"{'通过' if payload['primary_metric_check']['ok'] else '未通过'}；"
                 f"声明变量 {payload['primary_metric_check']['primary_metric_variable']}")
    lines.append("- 公式本体由 027 定义；本步只提供 formula_ref 与取值范围/单位/层级等"
                 "可对接字段，不代写指标公式。")
    lines.append("")
    lines.append("## 9. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    lines.append("")
    lines.append("## 10. 口径说明")
    lines.append("")
    lines.append("- 变量、测量方式、控制策略、因果方向、混杂绑定均来自输入材料；"
                 "程序只做结构化、量纲/层级/操作性校验与验收，不代写研究内容。")
    lines.append("- 自检（selftest）模式使用 selftest_inputs 中标注 SYNTHETIC 的材料，"
                 "其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求 inputs 中研究者录入的材料；缺输入时步骤被阻塞，"
                 "程序不生成任何替代内容。")
    lines.append("- 共线检测基于输入探针序列的 Pearson 相关与结构指纹，命中项如实列出并"
                 "给出人工核查建议，不自动删除变量。")
    lines.append("")
    return "\n".join(lines)


def render_verification_payload(dataset: VariableSet,
                                analysis: Mapping[str, Any]) -> dict[str, Any]:
    """核验汇总：逐项校验状态 + 阻塞错误清单 + 声明口径。"""
    return {
        "step": STEP_NUM,
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "counts": {
            "variables": len(dataset.variables),
            "causal_edges": len(dataset.causal_edges),
            "confounder_bindings": len(dataset.confounder_bindings),
            "declared_operations": len(dataset.declared_operations),
        },
        "checks": {
            "role_coverage_ok": analysis["role_coverage"]["ok"],
            "id_uniqueness_ok": analysis["id_uniqueness"]["ok"],
            "operational_all_ok": analysis["operational"]["all_ok"],
            "role_conflicts": len(analysis["role_conflicts"]),
            "duplicate_pairs": len(analysis["duplicates"]),
            "dimension_ok": analysis["dimension"]["ok"],
            "level_issues": len(analysis["level_issues"]),
            "direction_issues": len(analysis["direction_issues"]),
            "operations_ok": analysis["operations"]["ok"],
            "primary_metric_ok": analysis["primary_metric"]["ok"],
            "collinearity_flagged": analysis["collinearity"]["flagged_count"],
            "causal_issues": len(analysis["causal_issues"]),
            "causal_graph_has_cycle": analysis["causal_graph"]["has_cycle"],
        },
        "schema_issues": [i.to_dict() for i in analysis["issues"]],
        "blocking_error_count": len(analysis["blocking_errors"]),
        "statement": "字段格式合法不等于变量已可测量；四类齐全/操作性四要素/"
                     "量纲一致/因果绑定齐全均按输入逐条复算",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 13. 确定性自测（不依赖外部文件/网络；期望值/参考值仅出现在本函数体内）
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


def _raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    return False


def _selftest_variables() -> list[Variable]:
    """构造一组完全合规的最小变量集，供各校验函数与往返一致用例使用。"""
    def mk(vid: str, name: str, role: str, var_type: str, unit: str,
           dimension: str, level: str, method: str, source: str,
           timepoint: str, rmin: float, rmax: float,
           probe: Sequence[float], direction: str = "neutral",
           extra_roles: Sequence[str] = ()) -> Variable:
        return Variable(
            id=vid, name=name, role=role, var_type=var_type,
            description=f"{name} 的操作性定义",
            measurement=Measurement(
                method=method, unit=unit, dimension=dimension, source=source,
                timepoint=timepoint, range_min=float(rmin), range_max=float(rmax),
                level=level, instrument="自检量表", formula_ref="REF-" + vid,
                category_count=0,
            ),
            control_strategy="阻断" if role in (ROLE_CONTROL, ROLE_CONFOUNDER)
            else "不适用",
            extra_roles=list(extra_roles),
            probe=[float(x) for x in probe],
            direction=direction,
            hypothesis_ref="H-026",
        )
    return [
        mk("V01", "学习时长", ROLE_IV, "continuous", "h", "T", LEVEL_RATIO,
           "累计在线时长", "平台日志", "T0", 0.0, 24.0,
           [3.1, 4.7, 2.2, 5.9, 4.0, 6.3, 3.8], "higher_is_better"),
        mk("V02", "前测成绩", ROLE_IV, "continuous", "score", "1", LEVEL_INTERVAL,
           "标准化前测得分", "教务系统", "T0", 0.0, 100.0,
           [7.2, 6.1, 8.4, 5.0, 7.9, 6.6, 8.1]),
        mk("V03", "后测成绩", ROLE_DV, "continuous", "score", "1", LEVEL_RATIO,
           "标准化后测得分", "教务系统", "T1", 0.0, 100.0,
           [12, 18, 11, 21, 15, 23, 14], "higher_is_better"),
        mk("V04", "错误次数", ROLE_DV, "count", "count", "1", LEVEL_RATIO,
           "任务内错误计数", "实验记录", "T1", 0.0, 50.0,
           [1, 0, 2, 1, 0, 3, 1], "lower_is_better"),
        mk("V05", "分组标签", ROLE_CONTROL, "categorical", "category", "1",
           LEVEL_NOMINAL, "随机分组编码", "随机化表", "T0", 0.0, 3.0,
           [0, 1, 1, 0, 1, 0, 1]),
        mk("V06", "年级", ROLE_CONTROL, "ordinal", "category", "1",
           LEVEL_ORDINAL, "年级序号", "学籍库", "T0", 1.0, 4.0,
           [1, 2, 2, 3, 2, 3, 3]),
        mk("V07", "体重", ROLE_CONFOUNDER, "continuous", "kg", "M", LEVEL_RATIO,
           "电子秤读数", "体检表", "T0", 30.0, 150.0,
           [60.5, 62.1, 59.8, 63.4, 61.0, 64.2, 60.9]),
        mk("V08", "基线活跃度", ROLE_CONFOUNDER, "continuous", "min", "T",
           LEVEL_RATIO, "基线会话时长", "平台日志", "T0", 0.0, 120.0,
           [60.5, 62.1, 59.8, 63.4, 61.0, 64.2, 60.9]),
    ]


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖量纲/换算/层级/校验/共线/因果图/往返/渲染。"""
    cases: list[dict[str, Any]] = []
    table = effective_unit_table({})

    # --- 规格常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_VARIABLES))
    cases.append(_case("role_enum_four", len(ROLE_ENUM), 4))
    cases.append(_case("levels_four", len(MEASUREMENT_LEVELS), 4))
    cases.append(_case("operational_fields_four", len(OPERATIONAL_FIELDS), 4))

    # --- 文本规范化与相似度 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n  c  "), "a b c"))
    cases.append(_case("normalize_name_case_punct",
                       normalize_name("Reaction Time (ms)!"),
                       normalize_name("reaction time ms")))
    cases.append(_case("slugify", slugify("Post-test Score (V03)"),
                       "post-test-score-v03"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim_identical",
                       normalized_similarity("A B", "a b"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("is_valid_id_good", is_valid_id("V01.a-2"), True))
    cases.append(_case("is_valid_id_bad", is_valid_id("1bad"), False))

    # --- 量纲解析与规范式 ---
    cases.append(_case("dim_T", parse_dimension("T").canonical, "T^1"))
    cases.append(_case("dim_L_over_T", parse_dimension("L/T").canonical,
                       "L^1*T^-1"))
    cases.append(_case("dim_LT_neg2", parse_dimension("L T^-2").canonical,
                       "L^1*T^-2"))
    cases.append(_case("dim_commutative",
                       parse_dimension("T^-1 L").canonical,
                       parse_dimension("L/T").canonical))
    cases.append(_case("dim_dimensionless", parse_dimension("1").canonical, "1"))
    cases.append(_case("dim_empty_is_dimensionless",
                       parse_dimension("").is_dimensionless, True))
    cases.append(_case("canonical_stable", canonical_dimension("L/T"),
                       canonical_dimension("L T^-1")))
    cases.append(_case("dimvec_roundtrip",
                       DimensionVector.from_dict(
                           parse_dimension("L/T").to_dict()).canonical,
                       "L^1*T^-1"))

    # --- 单位换算表与已知参考值 ---
    cases.append(_case("unit_h_dimension", dimension_of_unit("h").canonical, "T^1"))
    cases.append(_case("unit_km_dimension", dimension_of_unit("km").canonical,
                       "L^1"))
    cases.append(_case("unit_percent_dimensionless",
                       dimension_of_unit("percent").is_dimensionless, True))
    cases.append(_case("dimensions_equal_h_min",
                       dimensions_equal("h", "min"), True))
    cases.append(_case("dimensions_equal_m_s",
                       dimensions_equal("m", "s"), False))
    cases.append(_case("convert_1h_to_s", convert_unit(1.0, "h", "s"), 3600.0))
    cases.append(_case("convert_1km_to_m", convert_unit(1.0, "km", "m"), 1000.0))
    cases.append(_case("convert_1inch_to_m",
                       convert_unit(1.0, "inch", "m"), 0.0254, tolerance=1e-12))
    cases.append(_case("convert_1min_to_s", convert_unit(1.0, "min", "s"), 60.0))
    cases.append(_case("convert_1day_to_h", convert_unit(1.0, "day", "h"), 24.0))
    cases.append(_case("convert_1kg_to_g", convert_unit(1.0, "kg", "g"), 1000.0))
    cases.append(_case("convert_0degC_to_K",
                       convert_unit(0.0, "degC", "K"), 273.15, tolerance=1e-9))
    cases.append(_case("convert_100degC_to_K",
                       convert_unit(100.0, "degC", "K"), 373.15, tolerance=1e-9))
    cases.append(_case("convert_percent_to_ratio",
                       convert_unit(1.0, "percent", "ratio"), 0.01,
                       tolerance=1e-12))
    cases.append(_case("convert_roundtrip_h_s_h",
                       convert_unit(convert_unit(2.5, "h", "s"), "s", "h"),
                       2.5, tolerance=1e-9))
    cases.append(_case("convert_dimension_mismatch_raises",
                       _raises(lambda: convert_unit(1.0, "m", "s"),
                               DimensionError), True))
    cases.append(_case("convert_unknown_unit_raises",
                       _raises(lambda: convert_unit(1.0, "zzz", "s"),
                               DimensionError), True))
    unit_table = build_unit_table(table)
    cases.append(_case("unit_table_count",
                       unit_table["unit_count"], len(UNIT_DEFINITIONS)))
    cases.append(_case("unit_table_example_1h_3600s",
                       any(e["from_unit"] == "h" and e["converted_value"] == 3600.0
                           for e in unit_table["examples"]), True))
    cases.append(_case("effective_unit_table_override",
                       effective_unit_table({"wk": {"dimension": "T",
                                                    "family": "time",
                                                    "factor": 604800.0}})["wk"]["factor"],
                       604800.0))

    # --- 测量层级与允许运算 ---
    cases.append(_case("nominal_forbids_mean",
                       operation_allowed(LEVEL_NOMINAL, "mean"), False))
    cases.append(_case("ratio_allows_cv",
                       operation_allowed(LEVEL_RATIO, "cv"), True))
    cases.append(_case("ordinal_allows_median",
                       operation_allowed(LEVEL_ORDINAL, "median"), True))
    cases.append(_case("interval_forbids_cv",
                       operation_allowed(LEVEL_INTERVAL, "cv"), False))
    cases.append(_case("nominal_ops_subset_ratio",
                       set(allowed_operations(LEVEL_NOMINAL)).issubset(
                           set(allowed_operations(LEVEL_RATIO))), True))
    cases.append(_case("level_compat_nominal_categorical",
                       level_accepts_var_type(LEVEL_NOMINAL, "categorical"), True))
    cases.append(_case("level_compat_nominal_continuous",
                       level_accepts_var_type(LEVEL_NOMINAL, "continuous"), False))
    cases.append(_case("aggregation_ratio", aggregation_for_level(LEVEL_RATIO),
                       "mean"))
    cases.append(_case("aggregation_nominal", aggregation_for_level(LEVEL_NOMINAL),
                       "mode"))

    # --- 操作性定义完整性 ---
    full = _selftest_variables()
    cases.append(_case("operational_full", full[0].measurement.is_operational(),
                       True))
    incomplete = Measurement(method="计数", unit="", source="日志",
                             timepoint="T0", level=LEVEL_RATIO)
    cases.append(_case("operational_missing_unit", incomplete.is_operational(),
                       False))
    cases.append(_case("operational_missing_field_list",
                       incomplete.missing_fields(), ["unit"]))
    op_report = check_operational_completeness(full)
    cases.append(_case("operational_all_ok", op_report["all_ok"], True))
    cases.append(_case("operational_count", op_report["operational_count"],
                       len(full)))
    incomplete_var = Variable(id="X1", name="缺单位变量", role=ROLE_IV,
                              measurement=incomplete)
    op_bad = check_operational_completeness([full[0], incomplete_var])
    cases.append(_case("operational_missing_one_fails", op_bad["all_ok"], False))

    # --- 四类齐全 / 唯一性 / 冲突 ---
    coverage = check_role_coverage(full, 1)
    cases.append(_case("role_coverage_ok", coverage["ok"], True))
    cases.append(_case("role_coverage_counts",
                       [coverage["counts"][r] for r in ROLE_ENUM], [2, 2, 2, 2]))
    missing_dv = check_role_coverage([v for v in full if v.role != ROLE_DV], 1)
    cases.append(_case("role_coverage_missing_dv",
                       ROLE_DV in missing_dv["missing"], True))
    cases.append(_case("id_uniqueness_ok", check_id_uniqueness(full)["ok"], True))
    dup_ids = check_id_uniqueness([full[0], full[0]])
    cases.append(_case("id_uniqueness_duplicate",
                       dup_ids["duplicates"], ["V01"]))
    cases.append(_case("role_conflict_none",
                       len(detect_role_conflicts(full)), 0))
    conflict_var = Variable(id="X", name="冲突变量", role=ROLE_IV,
                            extra_roles=[ROLE_DV],
                            measurement=Measurement(unit="s"))
    conflicts = detect_role_conflicts([conflict_var])
    cases.append(_case("role_conflict_detected",
                       conflicts[0]["reason"], "iv_dv_conflict"))

    # --- 量纲一致性 / 层级 / 方向 ---
    dim_report = check_dimension_consistency(full, table)
    cases.append(_case("dimension_consistency_ok", dim_report["ok"], True))
    mismatch_var = Variable(id="M", name="错配变量", role=ROLE_IV,
                            measurement=Measurement(method="m", unit="h",
                                                    dimension="L", source="s",
                                                    timepoint="t",
                                                    range_min=0.0, range_max=1.0,
                                                    level=LEVEL_RATIO))
    dim_bad = check_dimension_consistency([mismatch_var], table)
    cases.append(_case("dimension_mismatch_detected", dim_bad["ok"], False))
    bad_range = Variable(id="R", name="范围反序", role=ROLE_IV,
                         measurement=Measurement(method="m", unit="s",
                                                 dimension="T", source="s",
                                                 timepoint="t", range_min=10.0,
                                                 range_max=1.0, level=LEVEL_RATIO))
    range_bad = check_dimension_consistency([bad_range], table)
    cases.append(_case("range_inversion_detected", range_bad["ok"], False))
    cases.append(_case("level_var_type_clean",
                       len(check_level_var_type(full)), 0))
    cases.append(_case("direction_clean", len(validate_directions(full)), 0))

    # --- 声明运算 / 主指标 ---
    declarations = [
        {"variable_id": "V01", "operation": "mean"},
        {"variable_id": "V03", "operation": "cv"},
        {"variable_id": "V05", "operation": "mode"},
        {"variable_id": "V06", "operation": "median"},
        {"variable_id": "V02", "operation": "pearson"},
    ]
    ops_ok = validate_declared_operations(full, declarations)
    cases.append(_case("operations_all_allowed", ops_ok["ok"], True))
    ops_bad = validate_declared_operations(
        full, [{"variable_id": "V05", "operation": "mean"}])
    cases.append(_case("operations_nominal_mean_violation",
                       ops_bad["violations"][0]["reason"],
                       "operation_not_allowed_for_level"))
    cases.append(_case("primary_metric_ok",
                       validate_primary_metric(full, "V03")["ok"], True))
    cases.append(_case("primary_metric_not_dv",
                       validate_primary_metric(full, "V01")["ok"], False))
    cases.append(_case("primary_metric_missing",
                       validate_primary_metric(full, "")["ok"], False))

    # --- 重复 / 共线 / 相关 / 重叠 ---
    cases.append(_case("pearson_perfect_positive",
                       pearson_correlation([1, 2, 3], [2, 4, 6]), 1.0,
                       tolerance=1e-12))
    cases.append(_case("pearson_perfect_negative",
                       pearson_correlation([1, 2, 3], [3, 2, 1]), -1.0,
                       tolerance=1e-12))
    cases.append(_case("pearson_length_mismatch_raises",
                       _raises(lambda: pearson_correlation([1, 2], [1]),
                               OperationalizationError), True))
    cases.append(_case("range_overlap_third",
                       range_overlap(0, 10, 5, 15), 1.0 / 3.0, tolerance=1e-12))
    cases.append(_case("range_overlap_disjoint",
                       range_overlap(0, 1, 2, 3), 0.0))
    dup_names = detect_duplicate_variables([
        Variable(id="A", name="Reaction Time", role=ROLE_IV,
                 measurement=Measurement(method="m1", unit="s", source="x",
                                         timepoint="t", level=LEVEL_RATIO)),
        Variable(id="B", name="reaction time", role=ROLE_IV,
                 measurement=Measurement(method="m1", unit="s", source="x",
                                         timepoint="t", level=LEVEL_RATIO)),
    ])
    cases.append(_case("duplicate_similar_name_detected",
                       any("similar_name" in d["reasons"] for d in dup_names),
                       True))
    cases.append(_case("duplicate_none_in_full",
                       len(detect_duplicate_variables(full)), 0))
    col = compute_collinearity(full, table, 0.90)
    cases.append(_case("collinearity_matrix_complete",
                       col["matrix_complete"], True))
    cases.append(_case("collinearity_pair_count",
                       col["pair_count"], len(full) * (len(full) - 1) // 2))
    cases.append(_case("collinearity_flags_v07_v08",
                       any({f["a"], f["b"]} == {"V07", "V08"}
                           for f in col["flagged"]), True))
    cases.append(_case("collinearity_flag_has_recommendation",
                       all(bool(f["recommendation"]) for f in col["flagged"]),
                       True))

    # --- 因果图与环检测 ---
    edges = [
        CausalEdge(edge_id="E1", from_id="V01", to_id="V03", kind=EDGE_CAUSAL),
        CausalEdge(edge_id="E2", from_id="V02", to_id="V03", kind=EDGE_CAUSAL),
        CausalEdge(edge_id="E3", from_id="V01", to_id="V04", kind=EDGE_CAUSAL),
    ]
    bindings = [
        ConfounderBinding(binding_id="B1", confounder_id="V07", iv_id="V01",
                          dv_id="V03", mechanism="共同原因"),
        ConfounderBinding(binding_id="B2", confounder_id="V07", iv_id="V02",
                          dv_id="V03", mechanism="共同原因"),
        ConfounderBinding(binding_id="B3", confounder_id="V08", iv_id="V01",
                          dv_id="V04", mechanism="共同原因"),
    ]
    graph = build_causal_graph(full, edges, bindings)
    cases.append(_case("causal_graph_no_cycle", graph["has_cycle"], False))
    cases.append(_case("causal_graph_v01_outdegree",
                       graph["outdegree"]["V01"], 2))
    cases.append(_case("causal_graph_v03_indegree",
                       graph["indegree"]["V03"], 2))
    cases.append(_case("causal_graph_mermaid",
                       "V01 -->|causal| V03" in graph["mermaid"], True))
    cases.append(_case("detect_cycles_acyclic",
                       detect_cycles({"A": ["B"], "B": ["C"]}), False))
    cases.append(_case("detect_cycles_cyclic",
                       detect_cycles({"A": ["B"], "B": ["A"]}), True))
    cases.append(_case("causal_edges_valid",
                       len(validate_causal_edges(full, edges, bindings, graph)), 0))
    bad_edge = [CausalEdge(edge_id="E", from_id="V03", to_id="V01",
                           kind=EDGE_CAUSAL)]
    bad_graph = build_causal_graph(full, bad_edge, [])
    cases.append(_case("causal_edge_wrong_direction_detected",
                       len(validate_causal_edges(full, bad_edge, [], bad_graph)) > 0,
                       True))

    # --- 027 对接字段 ---
    bridges = build_metric_bridge(full, "V03", table)
    cases.append(_case("bridge_count_matches", len(bridges), len(full)))
    cases.append(_case("bridge_primary_marked",
                       sum(1 for b in bridges if b.is_primary), 1))
    cases.append(_case("bridge_all_have_metric_key",
                       all(bool(b.metric_key) for b in bridges), True))
    cases.append(_case("bridge_formula_deferred",
                       all(b.formula_status == "deferred_to_step_027"
                           for b in bridges), True))
    cases.append(_case("bridge_roundtrip",
                       MetricBridge.from_dict(bridges[0].to_dict()).to_dict(),
                       bridges[0].to_dict()))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_measurement",
                       Measurement.from_dict(full[0].measurement.to_dict()).to_dict(),
                       full[0].measurement.to_dict()))
    cases.append(_case("roundtrip_variable",
                       Variable.from_dict(full[0].to_dict()).to_dict(),
                       full[0].to_dict()))
    cases.append(_case("roundtrip_causal_edge",
                       CausalEdge.from_dict(edges[0].to_dict()).to_dict(),
                       edges[0].to_dict()))
    cases.append(_case("roundtrip_binding",
                       ConfounderBinding.from_dict(bindings[0].to_dict()).to_dict(),
                       bindings[0].to_dict()))
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(SchemaIssue("p", "m", "warning").to_dict()).to_dict(),
                       SchemaIssue("p", "m", "warning").to_dict()))
    dataset = VariableSet(
        project_title="自检项目", variables=full, causal_edges=edges,
        confounder_bindings=bindings, declared_operations=declarations,
        primary_metric_variable="V03", config={"collinearity_threshold": 0.9},
        unit_overrides={}, data_origin="SYNTHETIC_SELFTEST",
        notice=SELFTEST_NOTICE)
    cases.append(_case("roundtrip_variableset",
                       VariableSet.from_dict(dataset.to_dict()).to_dict(),
                       dataset.to_dict()))

    # --- 汇总分析 / 渲染 ---
    analysis = analyze_dataset(dataset)
    cases.append(_case("analysis_no_blocking_errors",
                       len(analysis["blocking_errors"]), 0))
    cases.append(_case("analysis_coverage_ok",
                       analysis["role_coverage"]["ok"], True))
    cases.append(_case("analysis_operational_ok",
                       analysis["operational"]["all_ok"], True))
    cases.append(_case("render_variable_rows",
                       len(render_variable_rows(dataset, analysis)), len(full)))
    main_payload = build_main_payload(dataset, analysis, generated_at="2026-01-01T00:00:00+00:00")
    cases.append(_case("main_payload_artifact",
                       main_payload["artifact"], ARTIFACT_VARIABLES))
    cases.append(_case("main_payload_roundtrip",
                       VariableSet.from_dict(main_payload["dataset"]).to_dict(),
                       dataset.to_dict()))
    report = render_markdown(main_payload, [])
    cases.append(_case("markdown_contains_all_ids",
                       all(v.id in report for v in full), True))
    cases.append(_case("markdown_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("markdown_contains_data_origin",
                       dataset.data_origin in report, True))
    verification = render_verification_payload(dataset, analysis)
    cases.append(_case("verification_counts",
                       verification["counts"]["variables"], len(full)))
    cases.append(_case("self_test_payload",
                       render_self_test_payload([{"passed": True},
                                                 {"passed": False}])["passed"], 1))
    return cases


# ---------------------------------------------------------------------------
# 14. 步骤实现
# ---------------------------------------------------------------------------


class Step026(Step):
    """026 operationalization：变量登记、操作性定义校验、量纲/层级/因果自洽与验收。"""

    SPEC_NUM = 26  # 与 steps_data.py 的 num=26 对应（审计按字面量校验）
    requires_human = False
    description = ("登记 IV/DV/控制/混杂四类变量及其可操作测量定义，"
                   "做唯一性/操作性/量纲/允许运算/共线/因果绑定校验，"
                   "产出可对接 027 指标字典的结构化变量表")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: VariableSet | None = None
        self.analysis: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.main_rel = self.spec.artifact_rel

    def _load(self) -> None:
        self.dataset = load_dataset(self.ctx, self.config)

    def _analyze(self) -> None:
        assert self.dataset is not None
        self.analysis = analyze_dataset(self.dataset)
        blocking = self.analysis["blocking_errors"]
        if blocking:
            raise OperationalizationError(
                "输入材料不满足 026 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in blocking[:12]))

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        dataset = self.dataset
        analysis = self.analysis
        written: list[Any] = []
        generated_at = io.utc_now_iso()

        # 主产物：文件名 = spec_of(26).artifact_rel。
        main_payload = build_main_payload(dataset, analysis,
                                          generated_at=generated_at)
        written.append(store.write_json(self.main_rel, main_payload))

        # 结构化 CSV / JSON 明细。
        written.append(store.write_csv(
            ARTIFACT_VARIABLES_CSV, render_variable_rows(dataset, analysis),
            fieldnames=list(VARIABLE_CSV_FIELDS)))
        unit_table = analysis["unit_table"]
        written.append(store.write_json(ARTIFACT_UNITS_JSON, unit_table))
        written.append(store.write_csv(
            ARTIFACT_UNITS_CSV, unit_table["units"],
            fieldnames=list(UNIT_CSV_FIELDS)))
        bridge_rows = [b.to_dict() for b in analysis["metric_bridge"]]
        written.append(store.write_json(ARTIFACT_METRIC_BRIDGE_JSON, {
            "downstream_step": "027",
            "primary_metric_variable": dataset.primary_metric_variable,
            "bridges": bridge_rows,
        }))
        written.append(store.write_csv(
            ARTIFACT_METRIC_BRIDGE_CSV, bridge_rows,
            fieldnames=list(BRIDGE_CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_CAUSAL_JSON, analysis["causal_graph"]))
        written.append(store.write_json(
            ARTIFACT_COLLINEARITY_JSON, analysis["collinearity"]))
        written.append(store.write_json(
            ARTIFACT_DIMENSION_JSON, analysis["dimension"]))
        written.append(store.write_json(
            ARTIFACT_OPERATIONS_JSON, analysis["operations"]))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(
                                            dataset, analysis)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 两遍渲染：报告内展示验收断言表，存在自引用；先 preview 再最终覆写，
        # 使报告内断言状态与最终实际状态一致（照抄双标杆做法）。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(main_payload, preview_checks)
        written.append(store.write_text(ARTIFACT_VARIABLES_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(main_payload, final_checks)
        store.write_text(ARTIFACT_VARIABLES_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        analysis = self.analysis
        return self.ctx.result(
            artifacts=written,
            metrics={
                "variable_count": len(self.dataset.variables),
                "role_counts": analysis["role_coverage"]["counts"],
                "operational_count": analysis["operational"]["operational_count"],
                "causal_edge_count": len(self.dataset.causal_edges),
                "confounder_binding_count": len(self.dataset.confounder_bindings),
                "unit_count": analysis["unit_table"]["unit_count"],
                "collinearity_pair_count": analysis["collinearity"]["pair_count"],
                "collinearity_flagged": analysis["collinearity"]["flagged_count"],
                "metric_bridge_count": len(analysis["metric_bridge"]),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "blocking_error_count": len(analysis["blocking_errors"]),
                "data_origin": self.dataset.data_origin,
            },
            note="变量、测量方式、控制策略与因果方向均来自输入材料；程序只做"
                 "结构化、量纲/层级/操作性/共线/因果绑定校验与验收，不代写研究内容",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 026 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None or not self.analysis:
            return [Check("dataset_loaded", False, "数据集未装载")]
        analysis = self.analysis
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_VARIABLES_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        variables = dataset.variables
        all_ids = [v.id for v in variables]

        # 1. 主产物存在且能解析为 JSON，且文件名等于规格产物名。
        main_ok = False
        main_payload: dict[str, Any] = {}
        if self.store.exists(self.main_rel):
            try:
                loaded = self.store.read_json(self.main_rel)
                main_ok = isinstance(loaded, dict) and \
                    loaded.get("artifact") == self.main_rel
                main_payload = loaded if isinstance(loaded, dict) else {}
            except (FileNotFoundError, OSError, ValueError):
                main_ok = False
        checks.append(Check(
            "main_artifact_is_valid_json",
            main_ok,
            f"主产物 {self.main_rel} 存在且 artifact 字段与规格一致",
            self.main_rel))

        # 2. 四类角色齐全（逐类计数均达 min_count）。
        coverage = analysis["role_coverage"]
        checks.append(Check(
            "four_role_classes_complete",
            coverage["ok"],
            f"四类计数 {coverage['counts']}，缺失 {coverage['missing']}",
            self.main_rel))

        # 3. 每个变量 ID 唯一且合法。
        checks.append(Check(
            "all_variable_ids_unique_and_valid",
            bool(variables) and analysis["id_uniqueness"]["ok"],
            f"重复 {analysis['id_uniqueness']['duplicates']}，"
            f"非法 {analysis['id_uniqueness']['invalid_ids']}",
            ARTIFACT_VARIABLES_CSV))

        # 4. 每个变量有可操作测量定义（四要素缺一即不合格）。
        op = analysis["operational"]
        checks.append(Check(
            "every_variable_operationally_defined",
            bool(variables) and op["all_ok"],
            f"操作性定义合格 {op['operational_count']}/{op['total']}，"
            f"四要素 {op['required_fields']}",
            ARTIFACT_VARIABLES_CSV))

        # 5. 角色冲突检测为零（同一变量不得同时为 IV 与 DV）。
        checks.append(Check(
            "no_iv_dv_role_conflict",
            not analysis["role_conflicts"],
            f"角色冲突 {len(analysis['role_conflicts'])} 处",
            ARTIFACT_VERIFICATION))

        # 6. 量纲一致性：未知单位/声明量纲错配/范围反序均为零。
        dim = analysis["dimension"]
        checks.append(Check(
            "dimension_consistency_all_pass",
            bool(variables) and dim["ok"],
            f"量纲一致 {dim['consistent_count']}/{dim['total']}，"
            f"问题 {len(dim['issues'])} 条",
            ARTIFACT_DIMENSION_JSON))

        # 7. 单位换算表包含已知参考（1 h -> 3600 s 可从产物复算）。
        examples = analysis["unit_table"]["examples"]
        hour_example = next((e for e in examples if e["from_unit"] == "h"
                             and e["to_base_unit"] == "s"), None)
        hour_ok = hour_example is not None and \
            abs(hour_example["converted_value"] - 3600.0) < 1e-9
        checks.append(Check(
            "unit_conversion_1h_equals_3600s",
            hour_ok,
            "从单位换算表复算 1 h -> s 应为 3600",
            ARTIFACT_UNITS_CSV))

        # 8. 因果方向图：所有边合法、无环、混杂绑定齐全。
        checks.append(Check(
            "causal_graph_valid_and_acyclic",
            not analysis["causal_issues"]
            and not analysis["causal_graph"]["has_cycle"],
            f"因果边校验问题 {len(analysis['causal_issues'])} 条，"
            f"有环 {analysis['causal_graph']['has_cycle']}",
            ARTIFACT_CAUSAL_JSON))

        # 9. 混杂变量全部绑定到真实 IV->DV 关系。
        bound = {b["confounder_id"]
                 for b in analysis["causal_graph"]["confounder_bindings"]}
        confounders = {v.id for v in variables if v.role == ROLE_CONFOUNDER}
        checks.append(Check(
            "all_confounders_bound_to_iv_dv",
            bool(confounders) and confounders.issubset(bound),
            f"已绑定 {sorted(bound)} / 需绑定 {sorted(confounders)}",
            ARTIFACT_CAUSAL_JSON))

        # 10. 允许运算校验无越界。
        ops = analysis["operations"]
        checks.append(Check(
            "declared_operations_within_levels",
            ops["ok"],
            f"允许 {ops['allowed_count']}/{ops['total']} 条，"
            f"越界 {len(ops['violations'])} 条",
            ARTIFACT_OPERATIONS_JSON))

        # 11. 共线/重复检测：矩阵覆盖所有变量对，命中项均带处理建议。
        col = analysis["collinearity"]
        expected_pairs = len(variables) * (len(variables) - 1) // 2
        checks.append(Check(
            "collinearity_matrix_complete",
            col["matrix_complete"] and col["pair_count"] == expected_pairs
            and all(bool(f["recommendation"]) for f in col["flagged"]),
            f"变量对 {col['pair_count']}/{expected_pairs}，"
            f"命中 {col['flagged_count']} 对",
            ARTIFACT_COLLINEARITY_JSON))

        # 12. 027 可对接字段：每个变量一条，主指标唯一且为 DV。
        bridges = analysis["metric_bridge"]
        primary_flags = [b for b in bridges if b.is_primary]
        checks.append(Check(
            "metric_bridge_complete_for_027",
            len(bridges) == len(variables)
            and all(b.metric_key and b.downstream_step == "027" for b in bridges)
            and len(primary_flags) == 1
            and primary_flags[0].role == ROLE_DV,
            f"桥接记录 {len(bridges)}/{len(variables)}，"
            f"主指标标记 {len(primary_flags)} 条",
            ARTIFACT_METRIC_BRIDGE_JSON))

        # 13. 结构化 JSON 往返一致（从主产物反序列化后与写入内容一致）。
        roundtrip_ok = False
        if main_payload:
            try:
                rebuilt = VariableSet.from_dict(main_payload["dataset"])
                roundtrip_ok = rebuilt.to_dict() == main_payload["dataset"]
            except (KeyError, TypeError, ValueError):
                roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "主产物 dataset 反序列化后与写入内容一致",
            self.main_rel))

        # 14. CSV 行数等于变量数。
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_VARIABLES_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "variables_csv_row_count_matches",
            len(csv_rows) == len(variables),
            f"CSV 行数 {len(csv_rows)} 应等于变量数 {len(variables)}",
            ARTIFACT_VARIABLES_CSV))

        # 15. Markdown 报告含全部变量 id、验收标准文本与数据来源。
        checks.append(Check(
            "markdown_contains_all_variables_and_criteria",
            bool(report_text)
            and all(v.id in report_text for v in variables)
            and spec_of(STEP_NUM).acceptance[:10] in report_text
            and dataset.data_origin in report_text,
            "报告含全部变量 ID、原始验收标准与数据来源声明",
            ARTIFACT_VARIABLES_MD))

        # 16. 无阻塞性 schema 错误。
        checks.append(Check(
            "no_blocking_schema_errors",
            not analysis["blocking_errors"],
            f"阻塞错误 {len(analysis['blocking_errors'])} 条",
            ARTIFACT_VERIFICATION))

        # 17. 内嵌自测全通过。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step026


# ---------------------------------------------------------------------------
# 15. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 026 operationalization：变量操作化、量纲/层级/因果自洽与验收")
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
