# -*- coding: utf-8 -*-
"""步骤 007/100 · subquestions_hypotheses（子问题与可检验假设）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 拆 2-3 个子问题，对应可检验假设 H0/H1
    输入  : 006 主问题
    输出  : 子问题列表 + 假设表
    产物  : outputs/007_hypotheses.json
    验收  : 每个子问题有方向性假设；假设可被 026-038 的设计检验

本模块做的是一件真实、有限、可验证的软件工作：把"子问题候选 + 变量 +
可测量结局 + 方向 + 效应设定 + 设计步骤绑定"变成带 schema、带形式化 H0/H1、
带可检验性规则引擎、带多重假设族系编号、带程序化验收的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者想出子问题、假设方向或效应量。所有内容来自
      ``inputs/007_input.json``（真实）或 ``selftest_inputs/007_input.json``
      （自检），缺输入即由框架抛 EvidenceError 阻塞，不兜底造内容。
    * 不把"假设形式化且规则通过"说成"假设已被证实"。本步只标注
      ``testable``（能否被后续设计检验），不产出任何统计结论。
    * 不把 038 的人工审批伪装成程序已完成。``approval_gate`` 只是被绑定的
      设计闸门标识，程序不代替人工确认。
    * 不把合成自检材料冒充真实材料：selftest 模式产物携带
      data_origin=SYNTHETIC_SELFTEST 与 SYNTHETIC 声明。

真实实现的算法（全部在本文件内联，只用标准库）：
    * 子问题 schema 与 4+ 数据模型的 to_dict/from_dict JSON 往返；
    * H0/H1 形式化：按方向生成符号化假设与互补算子表；
    * 方向性检查：单侧/双侧/非劣效/等效、裕度、互补性与严格不等式校验；
    * 变量与可测量结局绑定：自变量/因变量/控制变量 + 指标编号 + 量表 + 单位；
    * 可检验性规则引擎：11 条带权重规则，含样本量功效计算与设计步骤覆盖；
    * 子问题↔假设一一对应（双射）校验、近重复检测；
    * 多重假设编号与族系管理：H1..Hn、族内字母编号、Bonferroni/Sidak/Holm/BH；
    * 纯 Python 数值内核：erf 正态 CDF、二分逆正态、两类最小样本量；
    * 多格式渲染：主 JSON、Markdown、CSV、JSONL、HTML + 结构化附属产物。

可独立运行：
    python 007_subquestions_hypotheses/s007_subquestions_hypotheses.py --self-test
    python 007_subquestions_hypotheses/s007_subquestions_hypotheses.py --selftest
    python -m research_agent run 007 --selftest
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（007_subquestions_hypotheses/），不是 Python 包。
# 加入项目根，使 `python 007_subquestions_hypotheses/s007_...py --self-test`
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
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 7
SLUG = "subquestions_hypotheses"

# 主产物名严格等于 spec_of(7).artifact_rel；另写多格式附属产物。
ARTIFACT_PRIMARY = "007_hypotheses.json"
ARTIFACT_MD = "007_hypotheses.md"
ARTIFACT_CSV = "007_hypotheses.csv"
ARTIFACT_JSONL = "007_hypotheses.jsonl"
ARTIFACT_HTML = "007_hypotheses.html"
ARTIFACT_BINDINGS = "007_variable_bindings.json"
ARTIFACT_TESTABILITY = "007_testability.json"
ARTIFACT_FAMILIES = "007_families.json"
ARTIFACT_DIRECTIONALITY = "007_directionality.json"
ARTIFACT_SELFTEST = "007_self_test.json"
ARTIFACT_VERIFICATION = "007_verification.json"

INPUT_NAME = "007_input"

MIN_SUBQUESTIONS = 2
MAX_SUBQUESTIONS = 3
DEFAULT_ALPHA = 0.05
DEFAULT_POWER = 0.80
DEFAULT_TESTABILITY_THRESHOLD = 1.0
DEFAULT_MIN_DESIGN_COVERAGE = 1.0
DEFAULT_NEAR_DUPLICATE_THRESHOLD = 0.90
DEFAULT_FAMILY_ALPHA = 0.05

MIN_DESIGN_STEP = 26
MAX_DESIGN_STEP = 38

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

DIRECTIONS = frozenset({
    "one_sided_greater", "one_sided_less", "two_sided",
    "noninferiority", "equivalence",
})
ONE_SIDED_DIRECTIONS = frozenset({
    "one_sided_greater", "one_sided_less", "noninferiority",
})
STRICT_H1_OPERATORS = frozenset({">", "<", "≠"})

MEASUREMENT_SCALES = frozenset({
    "continuous", "binary", "ordinal", "count", "categorical",
})
VARIABLE_ROLES = frozenset({
    "independent", "dependent", "controlled", "covariate", "moderator",
})
SUBQUESTION_ROLES = frozenset({"primary", "secondary", "exploratory"})
IMPROVEMENT_DIRECTIONS = frozenset({"increase", "decrease"})
EFFECT_KINDS = frozenset({"mean_difference", "proportion_difference"})
CORRECTION_METHODS = frozenset({"bonferroni", "sidak", "holm", "bh"})

DESIGN_STEPS_REQUIRED = frozenset({26, 27, 28, 29, 30, 34, 35, 36, 37, 38})
DESIGN_STEPS_ANNOTATION = frozenset({31, 32, 33})
DESIGN_STEPS_ALL = frozenset(range(MIN_DESIGN_STEP, MAX_DESIGN_STEP + 1))

DESIGN_STEP_LABELS = {
    26: "operationalization", 27: "metric_definition", 28: "condition_design",
    29: "data_source_design", 30: "power_analysis", 31: "annotation_protocol_v1",
    32: "interannotator_pilot", 33: "annotation_protocol_v2",
    34: "pilot_experiment", 35: "failure_point_log", 36: "design_revision",
    37: "method_chapter_draft", 38: "design_approval",
}

# 方向 -> H1/H0 算子与单双侧。互补算子对用于形式一致性核验。
OPERATOR_TABLE = {
    "one_sided_greater": {"h1": ">", "h0": "≤", "sidedness": "one_sided"},
    "one_sided_less": {"h1": "<", "h0": "≥", "sidedness": "one_sided"},
    "two_sided": {"h1": "≠", "h0": "=", "sidedness": "two_sided"},
    "noninferiority": {"h1": ">", "h0": "≤", "sidedness": "one_sided"},
    "equivalence": {"h1": "<", "h0": "≥", "sidedness": "two_sided"},
}
COMPLEMENTARY_PAIRS = frozenset({(">", "≤"), ("<", "≥"), ("≠", "=")})

DIRECTION_ALIASES = {
    "单侧大于": "one_sided_greater", "正向": "one_sided_greater",
    "greater": "one_sided_greater", "g": "one_sided_greater",
    "单侧小于": "one_sided_less", "负向": "one_sided_less",
    "less": "one_sided_less", "l": "one_sided_less",
    "双侧": "two_sided", "双尾": "two_sided", "two-sided": "two_sided",
    "two_sided": "two_sided", "t": "two_sided",
    "非劣": "noninferiority", "非劣效": "noninferiority",
    "non-inferiority": "noninferiority", "ni": "noninferiority",
    "等效": "equivalence", "等价": "equivalence", "eq": "equivalence",
}

# 可检验性规则引擎的规则清单。每条绑定若干 026-038 设计步骤与权重。
RULE_SPECS = (
    {"rule_id": "R01", "label": "变量操作化齐备", "severity": "required",
     "weight": 1.0, "design_steps": [26]},
    {"rule_id": "R02", "label": "结局指标已定义", "severity": "required",
     "weight": 1.0, "design_steps": [27]},
    {"rule_id": "R03", "label": "对照条件已声明", "severity": "required",
     "weight": 1.0, "design_steps": [28]},
    {"rule_id": "R04", "label": "数据来源与采集已声明", "severity": "required",
     "weight": 1.0, "design_steps": [29]},
    {"rule_id": "R05", "label": "样本量满足功效", "severity": "required",
     "weight": 1.5, "design_steps": [30]},
    {"rule_id": "R06", "label": "人工标注规范闭环", "severity": "conditional",
     "weight": 1.0, "design_steps": [31, 32, 33]},
    {"rule_id": "R07", "label": "预实验与失败点闭环", "severity": "required",
     "weight": 1.0, "design_steps": [34, 35, 36]},
    {"rule_id": "R08", "label": "方法章节与审批闸门", "severity": "required",
     "weight": 1.0, "design_steps": [37, 38]},
    {"rule_id": "R09", "label": "H0/H1 形式互补", "severity": "required",
     "weight": 1.5, "design_steps": []},
    {"rule_id": "R10", "label": "设计步骤覆盖 026-038", "severity": "required",
     "weight": 1.5, "design_steps": list(range(MIN_DESIGN_STEP, MAX_DESIGN_STEP + 1))},
    {"rule_id": "R11", "label": "族系与多重校正编号", "severity": "required",
     "weight": 1.0, "design_steps": []},
)

ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")
METRIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-./]*$")
TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class HypothesisSchemaError(ValueError):
    """子问题/假设记录不符合本步 schema。"""


class DirectionError(ValueError):
    """假设方向、算子或裕度设定非法。"""


class BindingError(ValueError):
    """变量与可测量结局绑定不完整。"""


class FamilyError(ValueError):
    """多重假设族系编号或 α 分配不自洽。"""


class NumericDomainError(ValueError):
    """数值内核的输入超出定义域（如概率不在 (0,1)）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过，步骤拒绝继续产出。"""


# ---------------------------------------------------------------------------
# 2. 通用强制转换辅助（保证 to_dict/from_dict 往返稳定）
# ---------------------------------------------------------------------------


def _s(payload: Mapping[str, Any], key: str, default: str = "") -> str:
    value = payload.get(key, default)
    return "" if value is None else str(value)


def _f(payload: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    value = payload.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _i(payload: Mapping[str, Any], key: str, default: int = 0) -> int:
    value = payload.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _b(payload: Mapping[str, Any], key: str, default: bool = False) -> bool:
    return bool(payload.get(key, default))


def _l(payload: Mapping[str, Any], key: str) -> list[Any]:
    value = payload.get(key, [])
    return list(value) if isinstance(value, (list, tuple)) else []


def _d(payload: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key, {})
    return dict(value) if isinstance(value, Mapping) else {}


def _int_list(values: Iterable[Any], *, lo: int, hi: int) -> list[int]:
    """把序列规整为 [lo, hi] 内的去重升序整数列表。"""
    result: set[int] = set()
    for value in values:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if lo <= number <= hi:
            result.add(number)
    return sorted(result)


# ---------------------------------------------------------------------------
# 3. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class Variable:
    """一个变量：名称、角色、量表、单位、指标编号。"""

    name: str = ""
    role: str = "independent"
    scale: str = ""
    unit: str = ""
    metric_id: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "scale": self.scale,
            "unit": self.unit,
            "metric_id": self.metric_id,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Variable":
        return cls(
            name=_s(payload, "name"),
            role=_s(payload, "role", "independent"),
            scale=_s(payload, "scale"),
            unit=_s(payload, "unit"),
            metric_id=_s(payload, "metric_id"),
            description=_s(payload, "description"),
        )

    @property
    def is_measurable(self) -> bool:
        """角色、量表、单位、指标编号齐备才视为可测量。"""
        return (
            bool(self.name.strip())
            and self.role in VARIABLE_ROLES
            and self.scale in MEASUREMENT_SCALES
            and bool(self.unit.strip())
            and bool(METRIC_ID_PATTERN.match(self.metric_id))
        )


@dataclass
class Outcome:
    """可测量结局：绑定到 027 定义的指标，并声明改善方向与测量方式。"""

    name: str = ""
    scale: str = ""
    unit: str = ""
    metric_id: str = ""
    direction_of_improvement: str = ""
    measurement: str = ""
    requires_human_annotation: bool = False
    annotation_protocol_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "scale": self.scale,
            "unit": self.unit,
            "metric_id": self.metric_id,
            "direction_of_improvement": self.direction_of_improvement,
            "measurement": self.measurement,
            "requires_human_annotation": bool(self.requires_human_annotation),
            "annotation_protocol_id": self.annotation_protocol_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Outcome":
        return cls(
            name=_s(payload, "name"),
            scale=_s(payload, "scale"),
            unit=_s(payload, "unit"),
            metric_id=_s(payload, "metric_id"),
            direction_of_improvement=_s(payload, "direction_of_improvement"),
            measurement=_s(payload, "measurement"),
            requires_human_annotation=_b(payload, "requires_human_annotation"),
            annotation_protocol_id=_s(payload, "annotation_protocol_id"),
        )

    @property
    def is_measurable(self) -> bool:
        return (
            bool(self.name.strip())
            and self.scale in MEASUREMENT_SCALES
            and bool(self.unit.strip())
            and bool(METRIC_ID_PATTERN.match(self.metric_id))
            and self.direction_of_improvement in IMPROVEMENT_DIRECTIONS
            and bool(self.measurement.strip())
        )


@dataclass
class EffectSpec:
    """效应设定：用于 030 功效分析所需的最小样本量计算。"""

    kind: str = "mean_difference"
    baseline: float = 0.0
    expected: float = 0.0
    variance: float = 0.0
    margin: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "baseline": float(self.baseline),
            "expected": float(self.expected),
            "variance": float(self.variance),
            "margin": float(self.margin),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EffectSpec":
        return cls(
            kind=_s(payload, "kind", "mean_difference"),
            baseline=_f(payload, "baseline"),
            expected=_f(payload, "expected"),
            variance=_f(payload, "variance"),
            margin=_f(payload, "margin"),
        )

    @property
    def effect_abs(self) -> float:
        return abs(self.expected - self.baseline)

    @property
    def is_computable(self) -> bool:
        if self.kind == "mean_difference":
            return self.variance > 0 and self.effect_abs > 0
        if self.kind == "proportion_difference":
            return (0.0 < self.baseline < 1.0 and 0.0 < self.expected < 1.0
                    and self.effect_abs > 0)
        return False


@dataclass
class SubQuestion:
    """一条子问题的完整录入 schema。"""

    subquestion_id: str = ""
    text: str = ""
    role: str = "primary"
    rationale: str = ""
    independent_variables: list[Variable] = field(default_factory=list)
    dependent_variables: list[Variable] = field(default_factory=list)
    controlled_variables: list[Variable] = field(default_factory=list)
    outcome: Outcome = field(default_factory=Outcome)
    comparator: str = ""
    data_source: str = ""
    collection_method: str = ""
    direction: str = "two_sided"
    sidedness: str = "two_sided"
    effect: EffectSpec = field(default_factory=EffectSpec)
    test_method: str = ""
    design_steps: list[int] = field(default_factory=list)
    requires_human_annotation: bool = False
    annotation_protocol_id: str = ""
    pilot_binding: str = ""
    method_chapter_binding: str = ""
    approval_gate: str = ""
    planned_n: int = 0
    alpha: float = DEFAULT_ALPHA
    power: float = DEFAULT_POWER
    family: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "subquestion_id": self.subquestion_id,
            "text": self.text,
            "role": self.role,
            "rationale": self.rationale,
            "independent_variables": [v.to_dict() for v in self.independent_variables],
            "dependent_variables": [v.to_dict() for v in self.dependent_variables],
            "controlled_variables": [v.to_dict() for v in self.controlled_variables],
            "outcome": self.outcome.to_dict(),
            "comparator": self.comparator,
            "data_source": self.data_source,
            "collection_method": self.collection_method,
            "direction": self.direction,
            "sidedness": self.sidedness,
            "effect": self.effect.to_dict(),
            "test_method": self.test_method,
            "design_steps": list(self.design_steps),
            "requires_human_annotation": bool(self.requires_human_annotation),
            "annotation_protocol_id": self.annotation_protocol_id,
            "pilot_binding": self.pilot_binding,
            "method_chapter_binding": self.method_chapter_binding,
            "approval_gate": self.approval_gate,
            "planned_n": int(self.planned_n),
            "alpha": float(self.alpha),
            "power": float(self.power),
            "family": self.family,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SubQuestion":
        return cls(
            subquestion_id=_s(payload, "subquestion_id"),
            text=_s(payload, "text"),
            role=_s(payload, "role", "primary"),
            rationale=_s(payload, "rationale"),
            independent_variables=[Variable.from_dict(v) for v in _l(payload, "independent_variables")
                                   if isinstance(v, Mapping)],
            dependent_variables=[Variable.from_dict(v) for v in _l(payload, "dependent_variables")
                                 if isinstance(v, Mapping)],
            controlled_variables=[Variable.from_dict(v) for v in _l(payload, "controlled_variables")
                                  if isinstance(v, Mapping)],
            outcome=Outcome.from_dict(_d(payload, "outcome")),
            comparator=_s(payload, "comparator"),
            data_source=_s(payload, "data_source"),
            collection_method=_s(payload, "collection_method"),
            direction=_s(payload, "direction", "two_sided"),
            sidedness=_s(payload, "sidedness", "two_sided"),
            effect=EffectSpec.from_dict(_d(payload, "effect")),
            test_method=_s(payload, "test_method"),
            design_steps=_int_list(_l(payload, "design_steps"),
                                   lo=MIN_DESIGN_STEP, hi=MAX_DESIGN_STEP),
            requires_human_annotation=_b(payload, "requires_human_annotation"),
            annotation_protocol_id=_s(payload, "annotation_protocol_id"),
            pilot_binding=_s(payload, "pilot_binding"),
            method_chapter_binding=_s(payload, "method_chapter_binding"),
            approval_gate=_s(payload, "approval_gate"),
            planned_n=_i(payload, "planned_n"),
            alpha=_f(payload, "alpha", DEFAULT_ALPHA),
            power=_f(payload, "power", DEFAULT_POWER),
            family=_s(payload, "family"),
        )

    @property
    def declared_steps_set(self) -> frozenset[int]:
        return frozenset(self.design_steps)


@dataclass
class Hypothesis:
    """一个子问题对应的形式化 H0/H1 假设对。"""

    subquestion_id: str = ""
    hypothesis_id: str = ""
    family_id: str = ""
    family_label: str = ""
    h1_symbolic: str = ""
    h0_symbolic: str = ""
    h1_statement: str = ""
    h0_statement: str = ""
    parameter: str = ""
    margin: float = 0.0
    h1_operator: str = ""
    h0_operator: str = ""
    direction: str = "two_sided"
    sidedness: str = "two_sided"
    test_method: str = ""
    alpha: float = DEFAULT_ALPHA
    power: float = DEFAULT_POWER
    alpha_allocated: float = DEFAULT_ALPHA
    testable: bool = False
    testability_score: float = 0.0
    design_step_coverage: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "subquestion_id": self.subquestion_id,
            "hypothesis_id": self.hypothesis_id,
            "family_id": self.family_id,
            "family_label": self.family_label,
            "h1_symbolic": self.h1_symbolic,
            "h0_symbolic": self.h0_symbolic,
            "h1_statement": self.h1_statement,
            "h0_statement": self.h0_statement,
            "parameter": self.parameter,
            "margin": float(self.margin),
            "h1_operator": self.h1_operator,
            "h0_operator": self.h0_operator,
            "direction": self.direction,
            "sidedness": self.sidedness,
            "test_method": self.test_method,
            "alpha": float(self.alpha),
            "power": float(self.power),
            "alpha_allocated": float(self.alpha_allocated),
            "testable": bool(self.testable),
            "testability_score": float(self.testability_score),
            "design_step_coverage": float(self.design_step_coverage),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            subquestion_id=_s(payload, "subquestion_id"),
            hypothesis_id=_s(payload, "hypothesis_id"),
            family_id=_s(payload, "family_id"),
            family_label=_s(payload, "family_label"),
            h1_symbolic=_s(payload, "h1_symbolic"),
            h0_symbolic=_s(payload, "h0_symbolic"),
            h1_statement=_s(payload, "h1_statement"),
            h0_statement=_s(payload, "h0_statement"),
            parameter=_s(payload, "parameter"),
            margin=_f(payload, "margin"),
            h1_operator=_s(payload, "h1_operator"),
            h0_operator=_s(payload, "h0_operator"),
            direction=_s(payload, "direction", "two_sided"),
            sidedness=_s(payload, "sidedness", "two_sided"),
            test_method=_s(payload, "test_method"),
            alpha=_f(payload, "alpha", DEFAULT_ALPHA),
            power=_f(payload, "power", DEFAULT_POWER),
            alpha_allocated=_f(payload, "alpha_allocated", DEFAULT_ALPHA),
            testable=_b(payload, "testable"),
            testability_score=_f(payload, "testability_score"),
            design_step_coverage=_f(payload, "design_step_coverage"),
        )

    @property
    def is_one_sided(self) -> bool:
        return self.sidedness == "one_sided"

    @property
    def has_formal_pair(self) -> bool:
        return (bool(self.h1_symbolic.strip()) and bool(self.h0_symbolic.strip())
                and bool(self.h1_operator) and bool(self.h0_operator)
                and bool(self.h1_statement.strip()) and bool(self.h0_statement.strip()))


@dataclass
class VariableBinding:
    """变量与可测量结局的绑定核验结果。"""

    hypothesis_id: str = ""
    subquestion_id: str = ""
    independent_names: list[str] = field(default_factory=list)
    dependent_names: list[str] = field(default_factory=list)
    controlled_names: list[str] = field(default_factory=list)
    outcome_name: str = ""
    outcome_metric_id: str = ""
    outcome_scale: str = ""
    all_iv_measurable: bool = False
    all_dv_measurable: bool = False
    outcome_measurable: bool = False
    binding_complete: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "subquestion_id": self.subquestion_id,
            "independent_names": list(self.independent_names),
            "dependent_names": list(self.dependent_names),
            "controlled_names": list(self.controlled_names),
            "outcome_name": self.outcome_name,
            "outcome_metric_id": self.outcome_metric_id,
            "outcome_scale": self.outcome_scale,
            "all_iv_measurable": bool(self.all_iv_measurable),
            "all_dv_measurable": bool(self.all_dv_measurable),
            "outcome_measurable": bool(self.outcome_measurable),
            "binding_complete": bool(self.binding_complete),
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariableBinding":
        return cls(
            hypothesis_id=_s(payload, "hypothesis_id"),
            subquestion_id=_s(payload, "subquestion_id"),
            independent_names=[str(x) for x in _l(payload, "independent_names")],
            dependent_names=[str(x) for x in _l(payload, "dependent_names")],
            controlled_names=[str(x) for x in _l(payload, "controlled_names")],
            outcome_name=_s(payload, "outcome_name"),
            outcome_metric_id=_s(payload, "outcome_metric_id"),
            outcome_scale=_s(payload, "outcome_scale"),
            all_iv_measurable=_b(payload, "all_iv_measurable"),
            all_dv_measurable=_b(payload, "all_dv_measurable"),
            outcome_measurable=_b(payload, "outcome_measurable"),
            binding_complete=_b(payload, "binding_complete"),
            issues=[str(x) for x in _l(payload, "issues")],
        )


@dataclass
class RuleResult:
    """可检验性规则引擎中单条规则的判定。"""

    rule_id: str = ""
    label: str = ""
    severity: str = "required"
    weight: float = 1.0
    design_steps: list[int] = field(default_factory=list)
    applicable: bool = True
    passed: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "label": self.label,
            "severity": self.severity,
            "weight": float(self.weight),
            "design_steps": list(self.design_steps),
            "applicable": bool(self.applicable),
            "passed": bool(self.passed),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleResult":
        return cls(
            rule_id=_s(payload, "rule_id"),
            label=_s(payload, "label"),
            severity=_s(payload, "severity", "required"),
            weight=_f(payload, "weight", 1.0),
            design_steps=_int_list(_l(payload, "design_steps"), lo=0, hi=1000),
            applicable=_b(payload, "applicable", True),
            passed=_b(payload, "passed"),
            reason=_s(payload, "reason"),
        )


@dataclass
class TestabilityReport:
    """单条假设的可检验性聚合报告。"""

    hypothesis_id: str = ""
    subquestion_id: str = ""
    rule_results: list[RuleResult] = field(default_factory=list)
    applicable_count: int = 0
    passed_count: int = 0
    total_weight: float = 0.0
    passed_weight: float = 0.0
    score: float = 0.0
    threshold: float = 1.0
    required_failures: list[str] = field(default_factory=list)
    design_steps_declared: list[int] = field(default_factory=list)
    verdict: str = "not_testable"

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "subquestion_id": self.subquestion_id,
            "rule_results": [r.to_dict() for r in self.rule_results],
            "applicable_count": int(self.applicable_count),
            "passed_count": int(self.passed_count),
            "total_weight": float(self.total_weight),
            "passed_weight": float(self.passed_weight),
            "score": float(self.score),
            "threshold": float(self.threshold),
            "required_failures": list(self.required_failures),
            "design_steps_declared": list(self.design_steps_declared),
            "verdict": self.verdict,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TestabilityReport":
        return cls(
            hypothesis_id=_s(payload, "hypothesis_id"),
            subquestion_id=_s(payload, "subquestion_id"),
            rule_results=[RuleResult.from_dict(r) for r in _l(payload, "rule_results")
                          if isinstance(r, Mapping)],
            applicable_count=_i(payload, "applicable_count"),
            passed_count=_i(payload, "passed_count"),
            total_weight=_f(payload, "total_weight"),
            passed_weight=_f(payload, "passed_weight"),
            score=_f(payload, "score"),
            threshold=_f(payload, "threshold", 1.0),
            required_failures=[str(x) for x in _l(payload, "required_failures")],
            design_steps_declared=_int_list(_l(payload, "design_steps_declared"),
                                            lo=0, hi=1000),
            verdict=_s(payload, "verdict", "not_testable"),
        )


@dataclass
class HypothesisFamily:
    """多重假设族系：编号、成员、族系 α 与可复算的校正阈值。"""

    family_id: str = ""
    source_family: str = ""
    member_ids: list[str] = field(default_factory=list)
    member_count: int = 0
    family_alpha: float = DEFAULT_FAMILY_ALPHA
    correction: str = "holm"
    per_hypothesis_alpha: float = DEFAULT_FAMILY_ALPHA
    bonferroni_alpha: float = DEFAULT_FAMILY_ALPHA
    sidak_alpha: float = DEFAULT_FAMILY_ALPHA
    holm_thresholds: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "family_id": self.family_id,
            "source_family": self.source_family,
            "member_ids": list(self.member_ids),
            "member_count": int(self.member_count),
            "family_alpha": float(self.family_alpha),
            "correction": self.correction,
            "per_hypothesis_alpha": float(self.per_hypothesis_alpha),
            "bonferroni_alpha": float(self.bonferroni_alpha),
            "sidak_alpha": float(self.sidak_alpha),
            "holm_thresholds": [float(x) for x in self.holm_thresholds],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HypothesisFamily":
        return cls(
            family_id=_s(payload, "family_id"),
            source_family=_s(payload, "source_family"),
            member_ids=[str(x) for x in _l(payload, "member_ids")],
            member_count=_i(payload, "member_count"),
            family_alpha=_f(payload, "family_alpha", DEFAULT_FAMILY_ALPHA),
            correction=_s(payload, "correction", "holm"),
            per_hypothesis_alpha=_f(payload, "per_hypothesis_alpha", DEFAULT_FAMILY_ALPHA),
            bonferroni_alpha=_f(payload, "bonferroni_alpha", DEFAULT_FAMILY_ALPHA),
            sidak_alpha=_f(payload, "sidak_alpha", DEFAULT_FAMILY_ALPHA),
            holm_thresholds=[float(x) for x in _l(payload, "holm_thresholds")],
        )


@dataclass
class HypothesisSet:
    """本步的完整结构化数据集，可整体 JSON 往返。"""

    main_question: str = ""
    gap_id: str = ""
    project_title: str = ""
    reference_date: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    source_file: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    subquestions: list[SubQuestion] = field(default_factory=list)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    bindings: list[VariableBinding] = field(default_factory=list)
    reports: list[TestabilityReport] = field(default_factory=list)
    families: list[HypothesisFamily] = field(default_factory=list)
    directionality_checks: list[dict[str, Any]] = field(default_factory=list)
    multiple_correction: dict[str, Any] = field(default_factory=dict)
    bijection: dict[str, Any] = field(default_factory=dict)
    near_duplicates: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "main_question": self.main_question,
            "gap_id": self.gap_id,
            "project_title": self.project_title,
            "reference_date": self.reference_date,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "source_file": self.source_file,
            "config": dict(self.config),
            "subquestions": [s.to_dict() for s in self.subquestions],
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "bindings": [b.to_dict() for b in self.bindings],
            "reports": [r.to_dict() for r in self.reports],
            "families": [f.to_dict() for f in self.families],
            "directionality_checks": list(self.directionality_checks),
            "multiple_correction": dict(self.multiple_correction),
            "bijection": dict(self.bijection),
            "near_duplicates": list(self.near_duplicates),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HypothesisSet":
        return cls(
            main_question=_s(payload, "main_question"),
            gap_id=_s(payload, "gap_id"),
            project_title=_s(payload, "project_title"),
            reference_date=_s(payload, "reference_date"),
            synthetic=_b(payload, "synthetic"),
            notice=_s(payload, "notice"),
            data_origin=_s(payload, "data_origin"),
            source_file=_s(payload, "source_file"),
            config=_d(payload, "config"),
            subquestions=[SubQuestion.from_dict(s) for s in _l(payload, "subquestions")
                          if isinstance(s, Mapping)],
            hypotheses=[Hypothesis.from_dict(h) for h in _l(payload, "hypotheses")
                        if isinstance(h, Mapping)],
            bindings=[VariableBinding.from_dict(b) for b in _l(payload, "bindings")
                      if isinstance(b, Mapping)],
            reports=[TestabilityReport.from_dict(r) for r in _l(payload, "reports")
                     if isinstance(r, Mapping)],
            families=[HypothesisFamily.from_dict(f) for f in _l(payload, "families")
                      if isinstance(f, Mapping)],
            directionality_checks=[dict(x) for x in _l(payload, "directionality_checks")
                                  if isinstance(x, Mapping)],
            multiple_correction=_d(payload, "multiple_correction"),
            bijection=_d(payload, "bijection"),
            near_duplicates=[dict(x) for x in _l(payload, "near_duplicates")
                             if isinstance(x, Mapping)],
        )


# ---------------------------------------------------------------------------
# 4. 文本规范化与相似度算法（判重 / 近重复检测）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠连续空白并去除首尾空白。"""
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解并丢弃组合符号，便于跨全半角比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_token(text: str) -> str:
    """标点转空格、小写化、折叠空白。"""
    folded = fold_unicode(str(text)).lower().translate(PUNCTUATION_TABLE)
    return normalize_whitespace(folded)


def tokenize(text: str) -> list[str]:
    """按 Unicode 词与 CJK 单字切分，得到用于 Jaccard 的记号序列。"""
    normalized = normalize_token(text)
    words = TOKEN_PATTERN.findall(normalized)
    tokens: list[str] = []
    for word in words:
        if CJK_PATTERN.search(word):
            tokens.extend(list(word))
        else:
            tokens.append(word)
    return tokens


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离，动态规划，纯 Python 实现。"""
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
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度，定义在 [0,1]。"""
    a = normalize_token(left)
    b = normalize_token(right)
    if not a and not b:
        return 1.0
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def jaccard(left: Sequence[Any], right: Sequence[Any]) -> float:
    """集合 Jaccard 相似度。"""
    set_a = set(left)
    set_b = set(right)
    if not set_a and not set_b:
        return 1.0
    union = set_a | set_b
    if not union:
        return 1.0
    return len(set_a & set_b) / len(union)


def token_jaccard(left: str, right: str) -> float:
    """文本记号 Jaccard 相似度。"""
    return jaccard(tokenize(left), tokenize(right))


def find_near_duplicate_subquestions(subquestions: Sequence[SubQuestion],
                                     threshold: float) -> list[dict[str, Any]]:
    """两两比较子问题文本，返回超过相似度阈值的近重复对。"""
    pairs: list[dict[str, Any]] = []
    for i in range(len(subquestions)):
        for j in range(i + 1, len(subquestions)):
            ta = subquestions[i].text
            tb = subquestions[j].text
            sim = max(token_jaccard(ta, tb), normalized_similarity(ta, tb))
            if sim >= threshold:
                pairs.append({
                    "left": subquestions[i].subquestion_id,
                    "right": subquestions[j].subquestion_id,
                    "similarity": round(sim, 6),
                })
    return pairs


# ---------------------------------------------------------------------------
# 5. 纯 Python 数值内核：正态 CDF / 逆正态 / 最小样本量
# ---------------------------------------------------------------------------


def normal_cdf(z: float) -> float:
    """标准正态 CDF，使用标准库 math.erf，无第三方依赖。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def normal_ppf(p: float, *, lo: float = -12.0, hi: float = 12.0,
               iterations: int = 200) -> float:
    """标准正态分位数，二分求根（确定性，可复算）。"""
    probability = float(p)
    if not (0.0 < probability < 1.0):
        raise NumericDomainError(f"分位数概率须在 (0,1)，收到 {probability!r}")
    lower = float(lo)
    upper = float(hi)
    for _ in range(int(iterations)):
        mid = 0.5 * (lower + upper)
        if normal_cdf(mid) < probability:
            lower = mid
        else:
            upper = mid
    return 0.5 * (lower + upper)


def z_for_alpha(alpha: float, sidedness: str) -> float:
    """按单/双侧返回临界 z 值。"""
    a = float(alpha)
    if not (0.0 < a < 1.0):
        raise NumericDomainError(f"显著性水平须在 (0,1)，收到 {a!r}")
    if sidedness == "one_sided":
        return normal_ppf(1.0 - a)
    return normal_ppf(1.0 - a / 2.0)


def min_sample_size_mean_diff(effect_abs: float, variance: float, *,
                              alpha: float = DEFAULT_ALPHA,
                              power: float = DEFAULT_POWER,
                              sidedness: str = "two_sided") -> float:
    """两独立组均值差检验的每组所需样本量（正态近似，连续值）。"""
    delta = float(effect_abs)
    var = float(variance)
    if delta <= 0 or var <= 0:
        raise NumericDomainError("均值差效应须 > 0 且方差须 > 0")
    z_alpha = z_for_alpha(alpha, sidedness)
    z_beta = normal_ppf(power)
    return 2.0 * (z_alpha + z_beta) ** 2 * var / (delta * delta)


def min_sample_size_two_proportion(p_control: float, p_treat: float, *,
                                   alpha: float = DEFAULT_ALPHA,
                                   power: float = DEFAULT_POWER,
                                   sidedness: str = "two_sided") -> float:
    """两比例检验的每组所需样本量（正态近似，连续值）。"""
    pc = float(p_control)
    pt = float(p_treat)
    if not (0.0 < pc < 1.0 and 0.0 < pt < 1.0):
        raise NumericDomainError("两比例须均在 (0,1)")
    diff = abs(pc - pt)
    if diff <= 0:
        raise NumericDomainError("两比例之差须非零")
    pbar = 0.5 * (pc + pt)
    z_alpha = z_for_alpha(alpha, sidedness)
    z_beta = normal_ppf(power)
    pooled = math.sqrt(2.0 * pbar * (1.0 - pbar))
    separate = math.sqrt(pc * (1.0 - pc) + pt * (1.0 - pt))
    numerator = (z_alpha * pooled + z_beta * separate) ** 2
    return numerator / (diff * diff)


def required_sample_size(effect: EffectSpec, alpha: float,
                         power: float, sidedness: str) -> float:
    """按效应类型分派最小样本量计算，供 030 功效规则调用。"""
    if not effect.is_computable:
        raise NumericDomainError(f"效应设定不可计算：{effect.to_dict()}")
    if effect.kind == "mean_difference":
        return min_sample_size_mean_diff(
            effect.effect_abs, effect.variance,
            alpha=alpha, power=power, sidedness=sidedness)
    if effect.kind == "proportion_difference":
        return min_sample_size_two_proportion(
            effect.baseline, effect.expected,
            alpha=alpha, power=power, sidedness=sidedness)
    raise NumericDomainError(f"未知效应类型 {effect.kind!r}")


# ---------------------------------------------------------------------------
# 6. 方向解析 / H0-H1 形式化 / 方向性检查
# ---------------------------------------------------------------------------


def normalize_direction(raw: str) -> str:
    """把方向别名规整为枚举值；非法值抛 DirectionError。"""
    key = str(raw).strip().lower()
    if key in DIRECTIONS:
        return key
    if key in DIRECTION_ALIASES:
        return DIRECTION_ALIASES[key]
    raise DirectionError(
        f"非法假设方向 {raw!r}（支持 {sorted(DIRECTIONS)} 及中文别名）"
    )


def sidedness_of(direction: str) -> str:
    """返回方向对应的单侧/双侧属性。"""
    return OPERATOR_TABLE[normalize_direction(direction)]["sidedness"]


def validate_direction_spec(direction: str, margin: float) -> list[str]:
    """方向设定校验：非劣效/等效必须给正裕度；其余方向裕度应为 0。"""
    errors: list[str] = []
    try:
        d = normalize_direction(direction)
    except DirectionError as exc:
        return [str(exc)]
    if d in ("noninferiority", "equivalence"):
        if not (float(margin) > 0):
            errors.append("非劣效/等效方向必须声明正的裕度 margin")
    else:
        if abs(float(margin)) > 0:
            errors.append("非裕度类方向的 margin 应为 0")
    return errors


def build_parameter(outcome: Outcome) -> str:
    """由结局构造符号化参数标签，不编造任何统计量。"""
    return (f"θ = μ_T − μ_C  (结局: {outcome.name}; "
            f"指标: {outcome.metric_id})")


def formalize_hypothesis_pair(sq: SubQuestion) -> tuple[str, str, str, str]:
    """按方向生成符号化 H1/H0 及其算子。

    返回 ``(h1_symbolic, h0_symbolic, h1_operator, h0_operator)``。
    所有文字由输入字段拼装，不含任何预置结论。
    """
    d = normalize_direction(sq.direction)
    ops = OPERATOR_TABLE[d]
    param = build_parameter(sq.outcome)
    margin = sq.effect.margin
    if d == "one_sided_greater":
        h1 = f"H1: {param} > 0"
        h0 = f"H0: {param} ≤ 0"
    elif d == "one_sided_less":
        h1 = f"H1: {param} < 0"
        h0 = f"H0: {param} ≥ 0"
    elif d == "two_sided":
        h1 = f"H1: {param} ≠ 0"
        h0 = f"H0: {param} = 0"
    elif d == "noninferiority":
        h1 = f"H1: {param} > −{margin:g}"
        h0 = f"H0: {param} ≤ −{margin:g}"
    else:
        h1 = f"H1: |{param}| < {margin:g}"
        h0 = f"H0: |{param}| ≥ {margin:g}"
    return h1, h0, ops["h1"], ops["h0"]


def build_statements(sq: SubQuestion) -> tuple[str, str]:
    """生成自然语言 H1/H0 陈述（通用模板，不含结论性判断）。"""
    text = sq.text.strip()
    h1 = (f"备择假设（声明方向：{sq.direction}）：针对“{text}”，"
          f"在 {sq.outcome.name} 上存在与所声明方向一致的效应或组间差异。")
    h0 = (f"零假设：在 α={sq.alpha:g} 水平下，针对“{text}”，"
          f"所关心的效应不存在或组间差异不具统计显著性。")
    return h1, h0


def check_complementarity(h1_operator: str, h0_operator: str,
                          direction: str) -> dict[str, Any]:
    """核验 H1/H0 算子是否互补、是否与方向匹配。"""
    reasons: list[str] = []
    try:
        d = normalize_direction(direction)
    except DirectionError as exc:
        return {"passed": False, "reasons": [str(exc)], "sidedness": ""}
    expected = OPERATOR_TABLE[d]
    sidedness = expected["sidedness"]
    if h1_operator != expected["h1"]:
        reasons.append(f"H1 算子 {h1_operator!r} 与方向 {d} 期望 {expected['h1']!r} 不符")
    if h0_operator != expected["h0"]:
        reasons.append(f"H0 算子 {h0_operator!r} 与方向 {d} 期望 {expected['h0']!r} 不符")
    if (h1_operator, h0_operator) not in COMPLEMENTARY_PAIRS:
        reasons.append(f"算子对 {(h1_operator, h0_operator)!r} 不构成互补划分")
    if sidedness == "one_sided" and h1_operator == "≠":
        reasons.append("单侧方向不应使用不等号 ≠")
    if d == "two_sided" and h1_operator != "≠":
        reasons.append("双侧方向的 H1 应使用 ≠")
    return {"passed": not reasons, "reasons": reasons, "sidedness": sidedness}


def check_directionality(sq: SubQuestion, h1_symbolic: str, h0_symbolic: str,
                         h1_operator: str, h0_operator: str) -> dict[str, Any]:
    """方向性总检查：互补性 + 符号串算子落位 + 裕度 + 单侧严格不等式。"""
    complement = check_complementarity(h1_operator, h0_operator, sq.direction)
    reasons: list[str] = list(complement["reasons"])
    symbolic_h1_ok = f" {h1_operator} " in h1_symbolic if h1_operator else False
    symbolic_h0_ok = f" {h0_operator} " in h0_symbolic if h0_operator else False
    if not symbolic_h1_ok:
        reasons.append("符号化 H1 未出现期望算子")
    if not symbolic_h0_ok:
        reasons.append("符号化 H0 未出现期望算子")
    margin_errors = validate_direction_spec(sq.direction, sq.effect.margin)
    reasons.extend(margin_errors)
    one_sided_strict = (complement["sidedness"] != "one_sided"
                        or h1_operator in (">", "<"))
    if not one_sided_strict:
        reasons.append("单侧方向的 H1 必须使用严格不等式")
    passed = complement["passed"] and symbolic_h1_ok and symbolic_h0_ok \
        and not margin_errors and one_sided_strict
    return {
        "subquestion_id": sq.subquestion_id,
        "direction": sq.direction,
        "sidedness": complement["sidedness"],
        "h1_operator": h1_operator,
        "h0_operator": h0_operator,
        "complementarity_ok": bool(complement["passed"]),
        "symbolic_h1_has_operator": bool(symbolic_h1_ok),
        "symbolic_h0_has_operator": bool(symbolic_h0_ok),
        "margin_ok": not margin_errors,
        "one_sided_uses_strict_inequality": bool(one_sided_strict),
        "passed": bool(passed),
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# 7. 变量与可测量结局绑定
# ---------------------------------------------------------------------------


def build_variable_binding(sq: SubQuestion, hyp: Hypothesis) -> VariableBinding:
    """把子问题的变量/结局绑定成可核验记录，逐项判断可测量性。"""
    iv_names = [v.name for v in sq.independent_variables]
    dv_names = [v.name for v in sq.dependent_variables]
    ctl_names = [v.name for v in sq.controlled_variables]
    iv_ok = bool(sq.independent_variables) and all(
        v.is_measurable for v in sq.independent_variables)
    dv_ok = bool(sq.dependent_variables) and all(
        v.is_measurable for v in sq.dependent_variables)
    out_ok = sq.outcome.is_measurable
    issues: list[str] = []
    if not iv_names:
        issues.append("缺少自变量")
    if not dv_names:
        issues.append("缺少因变量")
    if not ctl_names:
        issues.append("缺少控制变量")
    if not iv_ok:
        issues.append("存在不可测量的自变量")
    if not dv_ok:
        issues.append("存在不可测量的因变量")
    if not out_ok:
        issues.append("结局不可测量或缺指标编号/量表/单位/测量方式")
    if sq.outcome.name not in dv_names:
        issues.append("可测量结局未绑定为因变量")
    if not METRIC_ID_PATTERN.match(sq.outcome.metric_id):
        issues.append("结局指标编号格式不合规")
    return VariableBinding(
        hypothesis_id=hyp.hypothesis_id,
        subquestion_id=sq.subquestion_id,
        independent_names=iv_names,
        dependent_names=dv_names,
        controlled_names=ctl_names,
        outcome_name=sq.outcome.name,
        outcome_metric_id=sq.outcome.metric_id,
        outcome_scale=sq.outcome.scale,
        all_iv_measurable=iv_ok,
        all_dv_measurable=dv_ok,
        outcome_measurable=out_ok,
        binding_complete=not issues,
        issues=issues,
    )


def validate_binding(binding: VariableBinding) -> list[str]:
    """返回绑定问题清单；空清单表示绑定完整。"""
    return list(binding.issues)


def require_binding(binding: VariableBinding) -> None:
    """绑定不完整时抛 BindingError，供严格路径使用。"""
    if not binding.binding_complete:
        raise BindingError(
            f"{binding.subquestion_id} 变量绑定不完整："
            + "; ".join(binding.issues)
        )


# ---------------------------------------------------------------------------
# 8. 设计步骤覆盖 / 双射 / 编号 / 族系 / 多重校正
# ---------------------------------------------------------------------------


def required_design_steps(requires_annotation: bool) -> frozenset[int]:
    """按是否需要人工标注返回所需设计步骤集合。"""
    if requires_annotation:
        return DESIGN_STEPS_REQUIRED | DESIGN_STEPS_ANNOTATION
    return DESIGN_STEPS_REQUIRED


def design_step_coverage(steps: Sequence[int],
                         requires_annotation: bool) -> float:
    """声明步骤对所需步骤的覆盖率，定义在 [0,1]。"""
    required = required_design_steps(requires_annotation)
    declared = set(int(s) for s in steps)
    if not required:
        return 1.0
    return len(required & declared) / len(required)


def uncovered_design_steps(steps: Sequence[int],
                           requires_annotation: bool) -> list[int]:
    """返回未覆盖的设计步骤编号（升序）。"""
    required = required_design_steps(requires_annotation)
    declared = set(int(s) for s in steps)
    return sorted(required - declared)


def check_bijection(subquestions: Sequence[SubQuestion],
                    hypotheses: Sequence[Hypothesis]) -> dict[str, Any]:
    """子问题↔假设一一对应（双射）核验，检测重复、缺失与孤立。"""
    sq_ids = [s.subquestion_id for s in subquestions]
    links = [h.subquestion_id for h in hypotheses]
    duplicate_sq = sorted({x for x in sq_ids if sq_ids.count(x) > 1})
    duplicate_links = sorted({x for x in links if links.count(x) > 1})
    missing = sorted(set(sq_ids) - set(links))
    orphan = sorted(set(links) - set(sq_ids))
    is_bijective = (
        not duplicate_sq and not duplicate_links and not missing and not orphan
        and len(sq_ids) == len(hypotheses) and bool(sq_ids)
    )
    return {
        "is_bijective": bool(is_bijective),
        "subquestion_ids": sq_ids,
        "hypothesis_links": links,
        "duplicate_subquestion_ids": duplicate_sq,
        "duplicate_links": duplicate_links,
        "missing_hypothesis_for": missing,
        "orphan_hypothesis_links": orphan,
        "subquestion_count": len(sq_ids),
        "hypothesis_count": len(hypotheses),
    }


def hypothesis_ids_unique(hypotheses: Sequence[Hypothesis]) -> bool:
    """假设编号唯一性检查。"""
    ids = [h.hypothesis_id for h in hypotheses]
    return bool(ids) and len(set(ids)) == len(ids)


def hypothesis_id_sequence(hypotheses: Sequence[Hypothesis]) -> list[str]:
    """返回按 H1..Hn 规整的编号序列。"""
    return [f"H{i}" for i in range(1, len(hypotheses) + 1)]


def bonferroni_alpha(family_alpha: float, m: int) -> float:
    """Bonferroni 单次比较 α = family_alpha / m。"""
    if m < 1 or not (0.0 < family_alpha < 1.0):
        raise NumericDomainError("Bonferroni 要求 m>=1 且 0<family_alpha<1")
    return family_alpha / m


def sidak_alpha(family_alpha: float, m: int) -> float:
    """Šidák 单次比较 α = 1 − (1 − family_alpha)^(1/m)。"""
    if m < 1 or not (0.0 < family_alpha < 1.0):
        raise NumericDomainError("Šidák 要求 m>=1 且 0<family_alpha<1")
    return 1.0 - (1.0 - family_alpha) ** (1.0 / m)


def holm_thresholds(family_alpha: float, m: int) -> list[float]:
    """Holm 逐步下降的临界值序列 α/(m), α/(m-1), ..., α/1。"""
    if m < 1 or not (0.0 < family_alpha < 1.0):
        raise NumericDomainError("Holm 要求 m>=1 且 0<family_alpha<1")
    return [family_alpha / (m - k) for k in range(m)]


def holm_adjust(pvalues: Sequence[float]) -> list[float]:
    """Holm 逐步下降校正后的 p 值（保序、封顶 1）。"""
    ps = [float(x) for x in pvalues]
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(order):
        value = (m - rank) * ps[index]
        running = max(running, value)
        adjusted[index] = min(1.0, running)
    return adjusted


def bh_adjust(pvalues: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg 校正后的 q 值（保序、封顶 1）。"""
    ps = [float(x) for x in pvalues]
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [0.0] * m
    running = 1.0
    for rank in range(m - 1, -1, -1):
        index = order[rank]
        value = m / (rank + 1) * ps[index]
        running = min(running, value)
        adjusted[index] = min(1.0, running)
    return adjusted


def assign_numbers_and_families(subquestions: Sequence[SubQuestion],
                                hypotheses: Sequence[Hypothesis],
                                config: Mapping[str, Any]) -> list[HypothesisFamily]:
    """为每个假设分配全局编号、族内编号与族系 α，返回族系清单。"""
    if len(subquestions) != len(hypotheses):
        raise FamilyError("子问题与假设数量不等，无法编号")
    family_alpha = float(config.get("family_alpha", DEFAULT_FAMILY_ALPHA))
    correction = str(config.get("correction", "holm")).lower()
    if correction not in CORRECTION_METHODS:
        correction = "holm"
    order: list[str] = []
    groups: dict[str, list[tuple[SubQuestion, Hypothesis]]] = {}
    for sq, hyp in zip(subquestions, hypotheses):
        key = sq.family.strip() or "F-DEFAULT"
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((sq, hyp))
    families: list[HypothesisFamily] = []
    global_counter = 0
    for fam_index, key in enumerate(order, 1):
        members = groups[key]
        m = len(members)
        if correction == "sidak":
            per = sidak_alpha(family_alpha, m)
        elif correction in ("holm", "bh", "bonferroni"):
            per = bonferroni_alpha(family_alpha, m)
        else:
            per = bonferroni_alpha(family_alpha, m)
        family_id = f"FAM-{fam_index:02d}"
        member_ids: list[str] = []
        for local_index, (sq, hyp) in enumerate(members):
            global_counter += 1
            hid = f"H{global_counter}"
            letter = chr(ord("a") + local_index) if m > 1 else ""
            hyp.hypothesis_id = hid
            hyp.family_id = family_id
            hyp.family_label = f"{key}/{hid}{letter}"
            hyp.alpha_allocated = per
            hyp.alpha = sq.alpha
            hyp.power = sq.power
            member_ids.append(hid)
        families.append(HypothesisFamily(
            family_id=family_id,
            source_family=key,
            member_ids=member_ids,
            member_count=m,
            family_alpha=family_alpha,
            correction=correction,
            per_hypothesis_alpha=per,
            bonferroni_alpha=bonferroni_alpha(family_alpha, m),
            sidak_alpha=sidak_alpha(family_alpha, m),
            holm_thresholds=holm_thresholds(family_alpha, m),
        ))
    return families


def recompute_family_allocation(family: HypothesisFamily) -> float:
    """从族系字段重新计算单次比较 α，用于验收复算一致性。"""
    m = family.member_count
    if family.correction == "sidak":
        return sidak_alpha(family.family_alpha, m)
    return bonferroni_alpha(family.family_alpha, m)


def multiple_correction_summary(families: Sequence[HypothesisFamily]) -> dict[str, Any]:
    """汇总多重校正设计参数（不是统计结论，仅为设计阈值）。"""
    return {
        "family_count": len(families),
        "total_hypotheses": sum(f.member_count for f in families),
        "per_family_alpha": [round(recompute_family_allocation(f), 8) for f in families],
        "bonferroni_alphas": [round(f.bonferroni_alpha, 8) for f in families],
        "sidak_alphas": [round(f.sidak_alpha, 8) for f in families],
        "holm_threshold_lengths": [len(f.holm_thresholds) for f in families],
        "reference_holm_adjusted": [round(x, 8) for x in
                                    holm_adjust([0.01, 0.02, 0.03, 0.04])],
        "reference_bh_adjusted": [round(x, 8) for x in
                                  bh_adjust([0.01, 0.02, 0.03, 0.04])],
    }


# ---------------------------------------------------------------------------
# 9. 可检验性规则引擎
# ---------------------------------------------------------------------------


def evaluate_rule(spec: Mapping[str, Any], sq: SubQuestion, hyp: Hypothesis,
                  binding: VariableBinding, dircheck: Mapping[str, Any],
                  config: Mapping[str, Any]) -> RuleResult:
    """执行单条可检验性规则，返回带原因的判定。"""
    rule_id = spec["rule_id"]
    applicable = True
    passed = False
    reason = ""
    if rule_id == "R01":
        passed = (len(sq.independent_variables) >= 1
                  and len(sq.dependent_variables) >= 1
                  and binding.all_iv_measurable and binding.all_dv_measurable)
        reason = "自变量/因变量齐备且均可测量" if passed else "变量操作化不齐备"
    elif rule_id == "R02":
        passed = binding.outcome_measurable and bool(sq.outcome.metric_id)
        reason = "结局指标编号与量表齐备" if passed else "结局指标定义缺失"
    elif rule_id == "R03":
        passed = bool(sq.comparator.strip())
        reason = "对照条件已声明" if passed else "未声明对照条件"
    elif rule_id == "R04":
        passed = bool(sq.data_source.strip()) and bool(sq.collection_method.strip())
        reason = "数据来源与采集方式齐备" if passed else "数据来源或采集方式缺失"
    elif rule_id == "R05":
        try:
            need = required_sample_size(sq.effect, sq.alpha, sq.power, hyp.sidedness)
            passed = math.ceil(need) <= sq.planned_n
            reason = (f"功效所需样本量约 {need:.2f}/组，计划 {sq.planned_n}，"
                      f"{'满足' if passed else '不满足'}")
        except NumericDomainError as exc:
            passed = False
            reason = f"样本量不可计算：{exc}"
    elif rule_id == "R06":
        applicable = bool(sq.outcome.requires_human_annotation)
        if applicable:
            passed = (bool(sq.annotation_protocol_id.strip())
                      and DESIGN_STEPS_ANNOTATION.issubset(sq.declared_steps_set))
            reason = "标注规范与 031-033 已绑定" if passed else "人工标注闭环缺失"
        else:
            passed = True
            reason = "结局不依赖人工标注，规则不适用"
    elif rule_id == "R07":
        passed = (bool(sq.pilot_binding.strip())
                  and frozenset({34, 35, 36}).issubset(sq.declared_steps_set))
        reason = "预实验/失败点/设计修订已绑定" if passed else "预实验闭环缺失"
    elif rule_id == "R08":
        passed = (bool(sq.method_chapter_binding.strip())
                  and bool(sq.approval_gate.strip())
                  and frozenset({37, 38}).issubset(sq.declared_steps_set))
        reason = "方法章节与设计审批闸门已绑定" if passed else "方法/审批绑定缺失"
    elif rule_id == "R09":
        passed = bool(dircheck.get("passed"))
        reason = "H0/H1 形式互补且方向一致" if passed else "方向性检查未通过"
    elif rule_id == "R10":
        coverage = design_step_coverage(sq.design_steps,
                                        sq.outcome.requires_human_annotation)
        threshold = float(config.get("min_design_coverage",
                                     DEFAULT_MIN_DESIGN_COVERAGE))
        passed = coverage >= threshold
        reason = (f"026-038 设计步骤覆盖率 {coverage:.3f}，"
                  f"阈值 {threshold:.3f}")
    elif rule_id == "R11":
        passed = (bool(hyp.family_id) and bool(hyp.hypothesis_id)
                  and hyp.alpha_allocated > 0)
        reason = "族系编号与 α 分配齐备" if passed else "族系编号或 α 分配缺失"
    else:
        applicable = False
        passed = True
        reason = "未知规则标识"
    return RuleResult(
        rule_id=rule_id,
        label=str(spec["label"]),
        severity=str(spec["severity"]),
        weight=float(spec["weight"]),
        design_steps=_int_list(spec["design_steps"], lo=0, hi=1000),
        applicable=applicable,
        passed=bool(passed),
        reason=reason,
    )


def run_testability_engine(sq: SubQuestion, hyp: Hypothesis,
                           binding: VariableBinding,
                           dircheck: Mapping[str, Any],
                           config: Mapping[str, Any]) -> TestabilityReport:
    """执行全部规则，聚合成可检验性报告，并回写假设的 testable 标记。"""
    results = [evaluate_rule(spec, sq, hyp, binding, dircheck, config)
               for spec in RULE_SPECS]
    applicable = [r for r in results if r.applicable]
    total_weight = sum(r.weight for r in applicable)
    passed_weight = sum(r.weight for r in applicable if r.passed)
    score = passed_weight / total_weight if total_weight > 0 else 0.0
    required_failures = [r.rule_id for r in applicable
                         if r.severity == "required" and not r.passed]
    threshold = float(config.get("testability_threshold",
                                 DEFAULT_TESTABILITY_THRESHOLD))
    verdict = "testable" if (score >= threshold and not required_failures) \
        else "not_testable"
    hyp.testable = verdict == "testable"
    hyp.testability_score = round(score, 6)
    hyp.design_step_coverage = round(
        design_step_coverage(sq.design_steps, sq.outcome.requires_human_annotation), 6)
    return TestabilityReport(
        hypothesis_id=hyp.hypothesis_id,
        subquestion_id=sq.subquestion_id,
        rule_results=results,
        applicable_count=len(applicable),
        passed_count=sum(1 for r in applicable if r.passed),
        total_weight=round(total_weight, 6),
        passed_weight=round(passed_weight, 6),
        score=round(score, 6),
        threshold=threshold,
        required_failures=required_failures,
        design_steps_declared=list(sq.design_steps),
        verdict=verdict,
    )


# ---------------------------------------------------------------------------
# 10. 输入装载与数据集构建
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "alpha": float(ctx.config_value("alpha", DEFAULT_ALPHA)),
        "power": float(ctx.config_value("power", DEFAULT_POWER)),
        "family_alpha": float(ctx.config_value("family_alpha",
                                               DEFAULT_FAMILY_ALPHA)),
        "correction": str(ctx.config_value("correction", "holm")).lower(),
        "min_subquestions": int(ctx.config_value("min_subquestions",
                                                  MIN_SUBQUESTIONS)),
        "max_subquestions": int(ctx.config_value("max_subquestions",
                                                  MAX_SUBQUESTIONS)),
        "testability_threshold": float(ctx.config_value(
            "testability_threshold", DEFAULT_TESTABILITY_THRESHOLD)),
        "min_design_coverage": float(ctx.config_value(
            "min_design_coverage", DEFAULT_MIN_DESIGN_COVERAGE)),
        "near_duplicate_threshold": float(ctx.config_value(
            "near_duplicate_threshold", DEFAULT_NEAR_DUPLICATE_THRESHOLD)),
    }


def parse_subquestion(item: Mapping[str, Any], index: int,
                      config: Mapping[str, Any]) -> SubQuestion:
    """把单条录入材料解析为 SubQuestion，逐项做 schema 与方向校验。"""
    where = f"subquestions[{index}]"
    raw_id = _s(item, "subquestion_id") or f"SQ{index:02d}"
    if not ID_PATTERN.match(raw_id):
        raise HypothesisSchemaError(f"{where}.subquestion_id 非法：{raw_id!r}")
    direction = normalize_direction(item.get("direction", "two_sided"))
    sidedness = sidedness_of(direction)
    effect = EffectSpec.from_dict(_d(item, "effect"))
    dir_errors = validate_direction_spec(direction, effect.margin)
    if dir_errors:
        raise DirectionError(f"{where} 方向设定不自洽：{'; '.join(dir_errors)}")
    outcome = Outcome.from_dict(_d(item, "outcome"))
    steps = _int_list(_l(item, "design_steps"),
                      lo=MIN_DESIGN_STEP, hi=MAX_DESIGN_STEP)
    text = _s(item, "text")
    if not normalize_whitespace(text):
        raise HypothesisSchemaError(f"{where}.text 不能为空")
    return SubQuestion(
        subquestion_id=raw_id,
        text=normalize_whitespace(text),
        role=_s(item, "role", "primary"),
        rationale=normalize_whitespace(_s(item, "rationale")),
        independent_variables=[Variable.from_dict(v)
                               for v in _l(item, "independent_variables")
                               if isinstance(v, Mapping)],
        dependent_variables=[Variable.from_dict(v)
                             for v in _l(item, "dependent_variables")
                             if isinstance(v, Mapping)],
        controlled_variables=[Variable.from_dict(v)
                              for v in _l(item, "controlled_variables")
                              if isinstance(v, Mapping)],
        outcome=outcome,
        comparator=_s(item, "comparator"),
        data_source=_s(item, "data_source"),
        collection_method=_s(item, "collection_method"),
        direction=direction,
        sidedness=sidedness,
        effect=effect,
        test_method=_s(item, "test_method"),
        design_steps=steps,
        requires_human_annotation=outcome.requires_human_annotation,
        annotation_protocol_id=outcome.annotation_protocol_id,
        pilot_binding=_s(item, "pilot_binding"),
        method_chapter_binding=_s(item, "method_chapter_binding"),
        approval_gate=_s(item, "approval_gate"),
        planned_n=_i(item, "planned_n"),
        alpha=_f(item, "alpha", config["alpha"]),
        power=_f(item, "power", config["power"]),
        family=_s(item, "family"),
    )


def build_dataset(raw: Any, config: Mapping[str, Any],
                  data_origin: str, notice: str) -> HypothesisSet:
    """纯函数：把录入材料构建为完整结构化数据集（不依赖 ctx，便于自测）。"""
    if not isinstance(raw, dict):
        raise HypothesisSchemaError("007_input.json 顶层必须是对象")
    subs = raw.get("subquestions")
    if not isinstance(subs, list):
        raise HypothesisSchemaError("007_input.json 缺 subquestions 数组")
    min_sq = int(config.get("min_subquestions", MIN_SUBQUESTIONS))
    max_sq = int(config.get("max_subquestions", MAX_SUBQUESTIONS))
    if not (min_sq <= len(subs) <= max_sq):
        raise HypothesisSchemaError(
            f"子问题数 {len(subs)} 不在 {min_sq}-{max_sq} 范围")
    hs = HypothesisSet(
        main_question=normalize_whitespace(_s(raw, "main_question")),
        gap_id=_s(raw, "gap_id"),
        project_title=normalize_whitespace(_s(raw, "project_title")),
        reference_date=_s(raw, "reference_date"),
        synthetic=_b(raw, "synthetic"),
        notice=notice,
        data_origin=data_origin,
        source_file=INPUT_NAME,
        config=dict(config),
    )
    issues: list[str] = []
    for index, item in enumerate(subs, 1):
        if not isinstance(item, Mapping):
            raise HypothesisSchemaError(f"subquestions[{index}] 必须是对象")
        sq = parse_subquestion(item, index, config)
        h1_sym, h0_sym, h1_op, h0_op = formalize_hypothesis_pair(sq)
        h1_state, h0_state = build_statements(sq)
        dircheck = check_directionality(sq, h1_sym, h0_sym, h1_op, h0_op)
        hyp = Hypothesis(
            subquestion_id=sq.subquestion_id,
            h1_symbolic=h1_sym,
            h0_symbolic=h0_sym,
            h1_statement=h1_state,
            h0_statement=h0_state,
            parameter=build_parameter(sq.outcome),
            margin=sq.effect.margin,
            h1_operator=h1_op,
            h0_operator=h0_op,
            direction=sq.direction,
            sidedness=sq.sidedness,
            test_method=sq.test_method,
            alpha=sq.alpha,
            power=sq.power,
        )
        binding = build_variable_binding(sq, hyp)
        hs.subquestions.append(sq)
        hs.hypotheses.append(hyp)
        hs.directionality_checks.append(dircheck)
        if not dircheck["passed"]:
            issues.append(f"{sq.subquestion_id} 方向性检查未通过："
                          + "; ".join(dircheck["reasons"]))
        if not binding.binding_complete:
            issues.append(f"{sq.subquestion_id} 变量绑定不完整："
                          + "; ".join(binding.issues))
        hs.bindings.append(binding)
    # 先编号/分族，规则引擎 R11 才能核验 α 分配；再回填 hypothesis_id 到绑定。
    hs.families = assign_numbers_and_families(hs.subquestions, hs.hypotheses, config)
    for binding, hyp in zip(hs.bindings, hs.hypotheses):
        binding.hypothesis_id = hyp.hypothesis_id
    for sq, hyp, binding, dc in zip(hs.subquestions, hs.hypotheses,
                                    hs.bindings, hs.directionality_checks):
        hs.reports.append(run_testability_engine(sq, hyp, binding, dc, config))
    hs.bijection = check_bijection(hs.subquestions, hs.hypotheses)
    hs.multiple_correction = multiple_correction_summary(hs.families)
    hs.near_duplicates = find_near_duplicate_subquestions(
        hs.subquestions,
        float(config.get("near_duplicate_threshold",
                         DEFAULT_NEAR_DUPLICATE_THRESHOLD)),
    )
    if issues:
        raise HypothesisSchemaError(
            "输入材料不满足 007 验收标准，停止产出：\n  - "
            + "\n  - ".join(issues[:12])
        )
    return hs


def load_payload(ctx: Any, config: Mapping[str, Any]) -> HypothesisSet:
    """装载真实/自检输入并构建数据集；缺输入由框架阻塞。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    notice = SELFTEST_NOTICE if ctx.is_selftest else ""
    return build_dataset(raw, config, origin, notice)


def summarize_set(hs: HypothesisSet) -> dict[str, Any]:
    """汇总指标（计数与比例，不含任何结论性文字）。"""
    total = len(hs.hypotheses)
    testable = sum(1 for h in hs.hypotheses if h.testable)
    one_sided = sum(1 for h in hs.hypotheses if h.is_one_sided)
    all_h0h1 = all(h.has_formal_pair for h in hs.hypotheses)
    all_bindings = all(b.binding_complete for b in hs.bindings)
    all_dir = all(dc.get("passed") for dc in hs.directionality_checks)
    scores = [r.score for r in hs.reports]
    return {
        "subquestion_count": len(hs.subquestions),
        "hypothesis_count": total,
        "testable_count": testable,
        "one_sided_count": one_sided,
        "family_count": len(hs.families),
        "all_have_h0_h1": bool(all_h0h1),
        "all_bindings_complete": bool(all_bindings),
        "all_directionality_pass": bool(all_dir),
        "all_testable": bool(total > 0 and testable == total),
        "bijective": bool(hs.bijection.get("is_bijective")),
        "mean_testability_score": round(sum(scores) / len(scores), 6) if scores else 0.0,
        "near_duplicate_pairs": len(hs.near_duplicates),
        "directions": sorted({h.direction for h in hs.hypotheses}),
    }


# ---------------------------------------------------------------------------
# 11. 多格式渲染（主 JSON / Markdown / CSV / JSONL / HTML + 附属结构产物）
# ---------------------------------------------------------------------------


def render_main_payload(hs: HypothesisSet,
                        config: Mapping[str, Any]) -> dict[str, Any]:
    """主产物 007_hypotheses.json 的完整结构。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact_rel": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "data_origin": hs.data_origin,
        "notice": hs.notice,
        "synthetic": bool(hs.synthetic),
        "reference_date": hs.reference_date,
        "config": dict(config),
        "summary": summarize_set(hs),
        "dataset": hs.to_dict(),
        "directionality_checks": list(hs.directionality_checks),
        "testability_reports": [r.to_dict() for r in hs.reports],
        "families": [f.to_dict() for f in hs.families],
        "variable_bindings": [b.to_dict() for b in hs.bindings],
        "multiple_correction": dict(hs.multiple_correction),
        "bijection": dict(hs.bijection),
        "near_duplicates": list(hs.near_duplicates),
        "operator_table": {k: dict(v) for k, v in OPERATOR_TABLE.items()},
        "design_step_labels": {str(k): v for k, v in DESIGN_STEP_LABELS.items()},
    }


def render_csv_rows(hs: HypothesisSet) -> list[dict[str, Any]]:
    """每个假设一行，供 007_hypotheses.csv 与人工复核。"""
    report_by_id = {r.hypothesis_id: r for r in hs.reports}
    rows: list[dict[str, Any]] = []
    for h in hs.hypotheses:
        report = report_by_id.get(h.hypothesis_id)
        rows.append({
            "hypothesis_id": h.hypothesis_id,
            "subquestion_id": h.subquestion_id,
            "family_id": h.family_id,
            "family_label": h.family_label,
            "direction": h.direction,
            "sidedness": h.sidedness,
            "h1_operator": h.h1_operator,
            "h0_operator": h.h0_operator,
            "outcome_metric_id": "",
            "test_method": h.test_method,
            "alpha": h.alpha,
            "alpha_allocated": h.alpha_allocated,
            "planned_n": 0,
            "testable": int(h.testable),
            "testability_score": h.testability_score,
            "design_step_coverage": h.design_step_coverage,
            "applicable_rules": report.applicable_count if report else 0,
            "passed_rules": report.passed_count if report else 0,
        })
    for row, sq, b in zip(rows, hs.subquestions, hs.bindings):
        row["outcome_metric_id"] = b.outcome_metric_id
        row["planned_n"] = sq.planned_n
    return rows


CSV_FIELDS = [
    "hypothesis_id", "subquestion_id", "family_id", "family_label",
    "direction", "sidedness", "h1_operator", "h0_operator",
    "outcome_metric_id", "test_method", "alpha", "alpha_allocated",
    "planned_n", "testable", "testability_score",
    "design_step_coverage", "applicable_rules", "passed_rules",
]


def render_jsonl_records(hs: HypothesisSet) -> list[dict[str, Any]]:
    """每个假设一条 JSONL 记录，含 H0/H1 与规则摘要。"""
    report_by_id = {r.hypothesis_id: r for r in hs.reports}
    records: list[dict[str, Any]] = []
    for h in hs.hypotheses:
        report = report_by_id.get(h.hypothesis_id)
        records.append({
            "hypothesis_id": h.hypothesis_id,
            "subquestion_id": h.subquestion_id,
            "h1_symbolic": h.h1_symbolic,
            "h0_symbolic": h.h0_symbolic,
            "direction": h.direction,
            "sidedness": h.sidedness,
            "testable": bool(h.testable),
            "verdict": report.verdict if report else "not_testable",
            "required_failures": list(report.required_failures) if report else [],
        })
    return records


def render_markdown(hs: HypothesisSet, config: Mapping[str, Any]) -> str:
    """把结构化数据渲染为 Markdown 假设表（不生成研究结论）。"""
    spec = spec_of(STEP_NUM)
    summary = summarize_set(hs)
    lines: list[str] = []
    lines.append("# 007 子问题与可检验假设记录")
    lines.append("")
    lines.append(f"- 项目：{hs.project_title or '（未提供）'}")
    lines.append(f"- 主问题：{hs.main_question or '（未提供）'}")
    lines.append(f"- 关联 gap：{hs.gap_id or '（未提供）'}")
    lines.append(f"- 参考日期：{hs.reference_date or '（未提供）'}")
    lines.append(f"- 数据来源：{hs.data_origin}")
    lines.append(f"- 数据声明：{hs.notice or '（真实录入材料）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append("")
    lines.append("> 本文件由程序渲染。子问题、方向、变量、效应设定均来自输入材料；"
                 "程序只做形式化、绑定核验与可检验性判定，不代写研究内容，"
                 "也不把 testable 说成假设已被证实。")
    lines.append("")
    lines.append("## 1. 汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["子问题数", summary["subquestion_count"]],
         ["假设数", summary["hypothesis_count"]],
         ["可检验数", summary["testable_count"]],
         ["单侧假设数", summary["one_sided_count"]],
         ["族系数", summary["family_count"]],
         ["一一对应", summary["bijective"]],
         ["平均可检验性得分", summary["mean_testability_score"]],
         ["近重复对", summary["near_duplicate_pairs"]]],
    ))
    lines.append("## 2. 子问题与形式化假设")
    lines.append("")
    for sq, h in zip(hs.subquestions, hs.hypotheses):
        lines.append(f"### {h.hypothesis_id} · {sq.subquestion_id} · {h.direction}")
        lines.append("")
        lines.append(f"- 子问题：{sq.text}")
        lines.append(f"- 角色：{sq.role}；族系：{h.family_label}")
        lines.append(f"- 动机：{sq.rationale or '（未提供）'}")
        lines.append(f"- 单/双侧：{h.sidedness}；H1/H0 算子：{h.h1_operator} / {h.h0_operator}")
        lines.append(f"- H1（符号）：`{h.h1_symbolic}`")
        lines.append(f"- H0（符号）：`{h.h0_symbolic}`")
        lines.append(f"- H1（陈述）：{h.h1_statement}")
        lines.append(f"- H0（陈述）：{h.h0_statement}")
        lines.append(f"- 检验方法：{h.test_method or '（未提供）'}")
        lines.append(f"- α={h.alpha:g}；族系 α 分配={h.alpha_allocated:.6f}；"
                     f"计划样本量/组={sq.planned_n}")
        lines.append("")
        lines.append("**变量与结局绑定**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["角色", "名称", "量表", "单位", "指标编号", "可测量"],
            [[v.role, v.name, v.scale, v.unit, v.metric_id,
              "是" if v.is_measurable else "否"]
             for v in (sq.independent_variables + sq.dependent_variables
                       + sq.controlled_variables)],
        ))
        lines.append(f"结局：{sq.outcome.name}（量表 {sq.outcome.scale}，"
                     f"单位 {sq.outcome.unit}，指标 {sq.outcome.metric_id}，"
                     f"改善方向 {sq.outcome.direction_of_improvement}）")
        lines.append(f"测量方式：{sq.outcome.measurement}")
        lines.append("")
    lines.append("## 3. 可检验性规则引擎")
    lines.append("")
    lines.append(io.markdown_table(
        ["假设", "适用规则", "通过规则", "得分", "阈值", "判定", "必需规则失败"],
        [[r.hypothesis_id, r.applicable_count, r.passed_count,
          f"{r.score:.4f}", f"{r.threshold:.4f}", r.verdict,
          ", ".join(r.required_failures) or "无"]
         for r in hs.reports],
    ))
    lines.append("")
    lines.append("逐条规则明细：")
    lines.append("")
    for r in hs.reports:
        lines.append(f"#### {r.hypothesis_id}")
        lines.append("")
        lines.append(io.markdown_table(
            ["规则", "标签", "适用", "通过", "权重", "绑定步骤", "原因"],
            [[rr.rule_id, rr.label, "是" if rr.applicable else "否",
              "是" if rr.passed else "否", rr.weight,
              ",".join(str(s) for s in rr.design_steps) or "-",
              rr.reason]
             for rr in r.rule_results],
        ))
    lines.append("## 4. 多重假设族系与校正")
    lines.append("")
    lines.append(io.markdown_table(
        ["族系", "来源", "成员", "成员数", "族系 α", "校正", "单次 α",
         "Bonferroni", "Šidák", "Holm 阈值"],
        [[f.family_id, f.source_family, ",".join(f.member_ids),
          f.member_count, f.family_alpha, f.correction,
          f"{f.per_hypothesis_alpha:.6f}", f"{f.bonferroni_alpha:.6f}",
          f"{f.sidak_alpha:.6f}",
          ",".join(f"{x:.6f}" for x in f.holm_thresholds)]
         for f in hs.families],
    ))
    lines.append("")
    lines.append("## 5. 方向性检查")
    lines.append("")
    lines.append(io.markdown_table(
        ["子问题", "方向", "单/双侧", "互补", "符号H1", "符号H0", "裕度",
         "单侧严格", "通过"],
        [[dc["subquestion_id"], dc["direction"], dc["sidedness"],
          dc["complementarity_ok"], dc["symbolic_h1_has_operator"],
          dc["symbolic_h0_has_operator"], dc["margin_ok"],
          dc["one_sided_uses_strict_inequality"], dc["passed"]]
         for dc in hs.directionality_checks],
    ))
    lines.append("")
    lines.append("## 6. 验收标准（程序化复核用）")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec.acceptance}")
    lines.append("")
    lines.append("## 7. 口径说明")
    lines.append("")
    lines.append("- `testable` 仅表示假设可被 026-038 的设计检验，不代表假设成立。")
    lines.append("- 038 为人工审批闸门，本步只登记绑定标识，不代替人工确认。")
    lines.append("- 自检（selftest）模式产物携带 SYNTHETIC 声明，不是科研结论。")
    lines.append("")
    return "\n".join(lines)


def render_html(hs: HypothesisSet) -> str:
    """把假设表渲染为合法 HTML 表格，单元格统一转义。"""
    def esc(value: Any) -> str:
        return html.escape(str(value), quote=True)

    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append("<html lang=\"zh\"><head><meta charset=\"utf-8\">")
    parts.append("<title>007 子问题与假设</title></head><body>")
    parts.append(f"<h1>007 子问题与可检验假设</h1>")
    parts.append(f"<p>数据来源：{esc(hs.data_origin)}</p>")
    parts.append(f"<p>声明：{esc(hs.notice) or '真实录入材料'}</p>")
    parts.append("<table border=\"1\"><thead><tr>")
    headers = ["编号", "子问题", "方向", "单/双侧", "H1 符号", "H0 符号",
               "族系", "可检验", "得分"]
    for header in headers:
        parts.append(f"<th>{esc(header)}</th>")
    parts.append("</tr></thead><tbody>")
    for sq, h, r in zip(hs.subquestions, hs.hypotheses, hs.reports):
        cells = [h.hypothesis_id, sq.text, h.direction, h.sidedness,
                 h.h1_symbolic, h.h0_symbolic, h.family_label,
                 "是" if h.testable else "否", f"{r.score:.4f}"]
        parts.append("<tr>")
        for cell in cells:
            parts.append(f"<td>{esc(cell)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def render_bindings_payload(hs: HypothesisSet) -> dict[str, Any]:
    return {
        "bindings": [b.to_dict() for b in hs.bindings],
        "all_complete": all(b.binding_complete for b in hs.bindings),
        "count": len(hs.bindings),
    }


def render_testability_payload(hs: HypothesisSet) -> dict[str, Any]:
    return {
        "rule_specs": [dict(s) for s in RULE_SPECS],
        "reports": [r.to_dict() for r in hs.reports],
        "all_testable": all(r.verdict == "testable" for r in hs.reports),
    }


def render_families_payload(hs: HypothesisSet) -> dict[str, Any]:
    return {
        "families": [f.to_dict() for f in hs.families],
        "multiple_correction": dict(hs.multiple_correction),
        "bijection": dict(hs.bijection),
    }


def render_directionality_payload(hs: HypothesisSet) -> dict[str, Any]:
    return {
        "checks": list(hs.directionality_checks),
        "operator_table": {k: dict(v) for k, v in OPERATOR_TABLE.items()},
        "all_passed": all(dc.get("passed") for dc in hs.directionality_checks),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(hs: HypothesisSet,
                                written: Sequence[Path]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "main_artifact": ARTIFACT_PRIMARY,
        "artifact_count": len(written),
        "artifact_names": [p.name for p in written],
        "artifact_sha256": [io.sha256_file(p) for p in written],
        "data_origin": hs.data_origin,
        "notice": hs.notice,
        "statement": "本步只做形式化与可检验性判定；"
                     "testable 不等于假设成立，038 人工审批不由程序代替。",
    }


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测：不依赖任何外部文件或网络
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))
            and not isinstance(actual, bool) and not isinstance(expected, bool)):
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
    """≥40 个确定性用例，含已知参考值断言与 JSON 往返一致断言。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_PRIMARY))
    cases.append(_case("project_root_contains_module",
                       spec_of(STEP_NUM).module_file.is_relative_to(PROJECT_ROOT), True))

    # 文本与相似度算法
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity_identical",
                       normalized_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaccard_disjoint", jaccard([1, 2], [3, 4]), 0.0))
    cases.append(_case("jaccard_identical", jaccard(["a", "b"], ["a", "b"]), 1.0))
    cases.append(_case("jaccard_partial", jaccard([1, 2, 3], [2, 3, 4]), 0.5))
    cases.append(_case("token_jaccard_same",
                       token_jaccard("检索增强 基线", "检索增强 基线"), 1.0))
    cases.append(_case("normalize_whitespace_folds",
                       normalize_whitespace("  a \t b  "), "a b"))
    cases.append(_case("fold_unicode_fullwidth",
                       fold_unicode("ＡＢＣ"), "ABC"))

    # 数值内核：已知参考值
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021048517796,
                       tolerance=1e-9))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-12))
    cases.append(_case("normal_ppf_975", normal_ppf(0.975), 1.9599639845400545,
                       tolerance=1e-6))
    cases.append(_case("normal_ppf_80", normal_ppf(0.8), 0.8416212335729141,
                       tolerance=1e-6))
    cases.append(_case("normal_ppf_95", normal_ppf(0.95), 1.6448536269514715,
                       tolerance=1e-6))
    cases.append(_case("normal_ppf_bad_domain",
                       _expect_raises(lambda: normal_ppf(1.5), NumericDomainError), True))
    cases.append(_case("min_n_mean_two_sided",
                       min_sample_size_mean_diff(1.0, 1.0), 15.697759468698182,
                       tolerance=1e-4))
    cases.append(_case("min_n_mean_one_sided",
                       min_sample_size_mean_diff(0.06, 0.0144, sidedness="one_sided"),
                       49.460457856158094, tolerance=1e-4))
    cases.append(_case("min_n_prop_one_sided",
                       min_sample_size_two_proportion(0.30, 0.18,
                                                      sidedness="one_sided"),
                       155.574998744345, tolerance=1e-3))
    cases.append(_case("min_n_prop_two_sided",
                       min_sample_size_two_proportion(0.30, 0.18),
                       197.65523953011163, tolerance=1e-3))
    cases.append(_case("min_n_bad_effect",
                       _expect_raises(lambda: min_sample_size_mean_diff(0.0, 1.0),
                                      NumericDomainError), True))
    cases.append(_case("z_alpha_one_sided_lower_than_two",
                       z_for_alpha(0.05, "one_sided") < z_for_alpha(0.05, "two_sided"),
                       True))

    # 方向与互补性
    cases.append(_case("dir_alias_positive", normalize_direction("正向"),
                       "one_sided_greater"))
    cases.append(_case("dir_alias_noninferiority", normalize_direction("非劣效"),
                       "noninferiority"))
    cases.append(_case("dir_alias_two_sided", normalize_direction("双侧"),
                       "two_sided"))
    cases.append(_case("dir_reject_unknown",
                       _expect_raises(lambda: normalize_direction("magic"),
                                      DirectionError), True))
    cases.append(_case("sidedness_one", sidedness_of("one_sided_less"), "one_sided"))
    cases.append(_case("sidedness_two", sidedness_of("two_sided"), "two_sided"))
    cases.append(_case("complement_gt_le",
                       check_complementarity(">", "≤", "one_sided_greater")["passed"], True))
    cases.append(_case("complement_neq_eq",
                       check_complementarity("≠", "=", "two_sided")["passed"], True))
    cases.append(_case("complement_bad_pair",
                       check_complementarity(">", "=", "one_sided_greater")["passed"],
                       False))
    cases.append(_case("validate_margin_required",
                       len(validate_direction_spec("noninferiority", 0.0)) > 0, True))
    cases.append(_case("validate_margin_ok",
                       validate_direction_spec("noninferiority", 0.5), []))

    # 多重校正：已知参考值
    cases.append(_case("holm_reference", holm_adjust([0.01, 0.02, 0.03, 0.04]),
                       [0.04, 0.06, 0.06, 0.06]))
    cases.append(_case("bh_reference",
                       [round(x, 8) for x in bh_adjust([0.01, 0.02, 0.03, 0.04])],
                       [0.04, 0.04, 0.04, 0.04]))
    cases.append(_case("bonferroni_alpha", bonferroni_alpha(0.05, 4), 0.0125,
                       tolerance=1e-12))
    cases.append(_case("sidak_alpha", sidak_alpha(0.05, 4),
                       0.012741455098566168, tolerance=1e-12))
    cases.append(_case("holm_thresholds_len", len(holm_thresholds(0.05, 3)), 3))
    cases.append(_case("holm_thresholds_sorted",
                       holm_thresholds(0.05, 3) == sorted(holm_thresholds(0.05, 3)),
                       True))
    cases.append(_case("sidak_greater_than_bonferroni",
                       sidak_alpha(0.05, 4) > bonferroni_alpha(0.05, 4), True))

    # 设计步骤覆盖与双射
    cases.append(_case("coverage_full", design_step_coverage(list(range(26, 39)),
                                                            True), 1.0))
    cases.append(_case("coverage_partial", design_step_coverage([26, 27], False),
                       0.2, tolerance=1e-9))
    cases.append(_case("uncovered_sorted",
                       uncovered_design_steps([26, 27], False)[:2], [28, 29]))
    cases.append(_case("required_steps_count", len(DESIGN_STEPS_REQUIRED), 10))
    cases.append(_case("annotation_steps_count", len(DESIGN_STEPS_ANNOTATION), 3))

    # 形式化与方向性（构造内存对象，不读外部文件）
    demo_outcome = Outcome(name="错误率", scale="continuous", unit="比例",
                           metric_id="M-DEMO", direction_of_improvement="decrease",
                           measurement="人工计数")
    demo_effect = EffectSpec(kind="mean_difference", baseline=0.2,
                             expected=0.14, variance=0.01, margin=0.0)
    demo_sq = SubQuestion(subquestion_id="SQD", text="检索增强是否降低错误率？",
                          direction="one_sided_less", sidedness="one_sided",
                          outcome=demo_outcome, effect=demo_effect,
                          independent_variables=[Variable(name="条件", role="independent",
                                                          scale="categorical", unit="编码",
                                                          metric_id="M-C")],
                          dependent_variables=[Variable(name="错误率", role="dependent",
                                                        scale="continuous", unit="比例",
                                                        metric_id="M-DEMO")],
                          controlled_variables=[Variable(name="温度", role="controlled",
                                                         scale="continuous", unit="无量纲",
                                                         metric_id="M-T")],
                          design_steps=list(range(26, 39)),
                          planned_n=200, alpha=0.05, power=0.8, family="F-DEMO")
    h1s, h0s, op1, op0 = formalize_hypothesis_pair(demo_sq)
    cases.append(_case("formalize_h1_operator", op1, "<"))
    cases.append(_case("formalize_h0_operator", op0, "≥"))
    cases.append(_case("formalize_h1_has_lt", " < " in h1s, True))
    cases.append(_case("formalize_h0_has_ge", " ≥ " in h0s, True))
    dc = check_directionality(demo_sq, h1s, h0s, op1, op0)
    cases.append(_case("directionality_passed", dc["passed"], True))
    cases.append(_case("directionality_reasons_empty", dc["reasons"], []))
    cases.append(_case("parameter_contains_metric", "M-DEMO" in build_parameter(demo_outcome),
                       True))

    # 变量绑定
    demo_hyp = Hypothesis(subquestion_id="SQD", hypothesis_id="H1",
                          h1_operator=op1, h0_operator=op0,
                          direction="one_sided_less", sidedness="one_sided")
    demo_binding = build_variable_binding(demo_sq, demo_hyp)
    cases.append(_case("binding_complete", demo_binding.binding_complete, True))
    cases.append(_case("binding_issues_empty", demo_binding.issues, []))
    cases.append(_case("binding_outcome_measurable", demo_binding.outcome_measurable, True))
    cases.append(_case("require_binding_ok",
                       _expect_raises(lambda: require_binding(demo_binding),
                                      BindingError), False))

    # dataclass 往返
    cases.append(_case("variable_roundtrip",
                       Variable.from_dict(demo_sq.independent_variables[0].to_dict()).to_dict(),
                       demo_sq.independent_variables[0].to_dict()))
    cases.append(_case("outcome_roundtrip",
                       Outcome.from_dict(demo_outcome.to_dict()).to_dict(),
                       demo_outcome.to_dict()))
    cases.append(_case("effect_roundtrip",
                       EffectSpec.from_dict(demo_effect.to_dict()).to_dict(),
                       demo_effect.to_dict()))
    cases.append(_case("subquestion_roundtrip",
                       SubQuestion.from_dict(demo_sq.to_dict()).to_dict(),
                       demo_sq.to_dict()))
    cases.append(_case("hypothesis_roundtrip",
                       Hypothesis.from_dict(demo_hyp.to_dict()).to_dict(),
                       demo_hyp.to_dict()))
    cases.append(_case("binding_roundtrip",
                       VariableBinding.from_dict(demo_binding.to_dict()).to_dict(),
                       demo_binding.to_dict()))

    # 端到端构建（纯函数，内存输入）
    config = {
        "alpha": 0.05, "power": 0.8, "family_alpha": 0.05,
        "correction": "holm", "min_subquestions": 2, "max_subquestions": 3,
        "testability_threshold": 1.0, "min_design_coverage": 1.0,
        "near_duplicate_threshold": 0.90,
    }
    e2e_raw = {
        "main_question": "主问题示例",
        "subquestions": [
            {**demo_sq.to_dict(), "subquestion_id": "SQ1",
             "comparator": "基线", "data_source": "评测集",
             "collection_method": "成对生成", "pilot_binding": "034",
             "method_chapter_binding": "037", "approval_gate": "038",
             "test_method": "配对 t 检验", "family": "F-A"},
            {**demo_sq.to_dict(), "subquestion_id": "SQ2",
             "text": "检索增强是否提升可核验引用比例？",
             "direction": "one_sided_greater", "sidedness": "one_sided",
             "comparator": "基线", "data_source": "评测集",
             "collection_method": "双标注", "pilot_binding": "034",
             "method_chapter_binding": "037", "approval_gate": "038",
             "test_method": "两比例检验", "family": "F-A"},
        ],
    }
    e2e = build_dataset(e2e_raw, config, "SYNTHETIC_SELFTEST", SELFTEST_NOTICE)
    cases.append(_case("e2e_hypothesis_count", len(e2e.hypotheses), 2))
    cases.append(_case("e2e_bijective", e2e.bijection["is_bijective"], True))
    cases.append(_case("e2e_all_testable",
                       all(h.testable for h in e2e.hypotheses), True))
    cases.append(_case("e2e_family_count", len(e2e.families), 1))
    cases.append(_case("e2e_h2_id", e2e.hypotheses[1].hypothesis_id, "H2"))
    cases.append(_case("e2e_alpha_allocated", e2e.hypotheses[0].alpha_allocated,
                       0.025, tolerance=1e-9))
    cases.append(_case("e2e_all_directionality",
                       all(d["passed"] for d in e2e.directionality_checks), True))
    cases.append(_case("e2e_all_bindings",
                       all(b.binding_complete for b in e2e.bindings), True))
    cases.append(_case("e2e_set_roundtrip",
                       HypothesisSet.from_dict(e2e.to_dict()).to_dict(), e2e.to_dict()))
    cases.append(_case("e2e_summary_all_testable",
                       summarize_set(e2e)["all_testable"], True))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤类
# ---------------------------------------------------------------------------


class Step007(Step):
    """007 subquestions_hypotheses：子问题→形式化 H0/H1→可检验性判定。"""

    SPEC_NUM = 7
    requires_human = False
    description = ("拆 2-3 个子问题，生成方向性 H0/H1，绑定变量与可测量结局，"
                   "并用规则引擎判定能否被 026-038 设计检验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.hs: HypothesisSet | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Path] = []

    def _load(self) -> None:
        self.hs = load_payload(self.ctx, self.config)

    def _write(self) -> list[Path]:
        assert self.hs is not None
        hs = self.hs
        store = self.store
        self.selftest_results = self_test()
        if any(not c["passed"] for c in self.selftest_results):
            raise SelfTestFailure(
                "内嵌自测未全部通过，拒绝产出 007 假设文件："
                + ", ".join(c["name"] for c in self.selftest_results if not c["passed"])
            )
        written: list[Path] = []
        written.append(store.write_json(ARTIFACT_PRIMARY,
                                        render_main_payload(hs, self.config)))
        written.append(store.write_text(ARTIFACT_MD,
                                        render_markdown(hs, self.config)))
        written.append(store.write_csv(ARTIFACT_CSV, render_csv_rows(hs),
                                       fieldnames=CSV_FIELDS))
        written.append(store.write_jsonl(ARTIFACT_JSONL,
                                         render_jsonl_records(hs)))
        written.append(store.write_text(ARTIFACT_HTML, render_html(hs)))
        written.append(store.write_json(ARTIFACT_BINDINGS,
                                        render_bindings_payload(hs)))
        written.append(store.write_json(ARTIFACT_TESTABILITY,
                                        render_testability_payload(hs)))
        written.append(store.write_json(ARTIFACT_FAMILIES,
                                        render_families_payload(hs)))
        written.append(store.write_json(ARTIFACT_DIRECTIONALITY,
                                        render_directionality_payload(hs)))
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(hs, written)))
        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        written = self._write()
        assert self.hs is not None
        summary = summarize_set(self.hs)
        return self.ctx.result(
            artifacts=written,
            metrics={
                "subquestion_count": summary["subquestion_count"],
                "hypothesis_count": summary["hypothesis_count"],
                "testable_count": summary["testable_count"],
                "one_sided_count": summary["one_sided_count"],
                "family_count": summary["family_count"],
                "mean_testability_score": summary["mean_testability_score"],
                "bijective": summary["bijective"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.hs.data_origin,
            },
            note=("子问题、方向、变量、效应均来自输入材料；程序只做形式化、"
                  "绑定核验与可检验性判定，不代写研究内容，也不代替 038 人工审批"),
        )

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容/真实计算结果的验收断言。"""
        hs = self.hs
        checks: list[Check] = []
        if hs is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        payload = self.store.read_json(ARTIFACT_PRIMARY)
        dataset_payload = payload.get("dataset", {})
        primary_text = self.store.read_text(ARTIFACT_PRIMARY)
        md_text = self.store.read_text(ARTIFACT_MD)
        checks.append(Check(
            "primary_artifact_name_matches_spec",
            spec_of(STEP_NUM).artifact_rel == ARTIFACT_PRIMARY,
            f"主产物名 {ARTIFACT_PRIMARY} 与规格一致", ARTIFACT_PRIMARY))
        checks.append(Check(
            "primary_artifact_is_valid_json",
            isinstance(payload, dict) and isinstance(dataset_payload, dict)
            and "hypotheses" in dataset_payload,
            "主产物可反序列化且含 dataset.hypotheses", ARTIFACT_PRIMARY))
        checks.append(Check(
            "subquestion_count_in_2_3",
            self.config["min_subquestions"] <= len(hs.subquestions)
            <= self.config["max_subquestions"],
            f"子问题数 {len(hs.subquestions)} 在 "
            f"{self.config['min_subquestions']}-{self.config['max_subquestions']}",
            ARTIFACT_PRIMARY))
        checks.append(Check(
            "bijection_is_one_to_one",
            bool(hs.bijection.get("is_bijective"))
            and hypothesis_ids_unique(hs.hypotheses),
            f"双射={hs.bijection.get('is_bijective')}，编号唯一="
            f"{hypothesis_ids_unique(hs.hypotheses)}", ARTIFACT_FAMILIES))
        checks.append(Check(
            "hypothesis_ids_follow_sequence",
            [h.hypothesis_id for h in hs.hypotheses]
            == hypothesis_id_sequence(hs.hypotheses),
            "假设编号按 H1..Hn 连续", ARTIFACT_PRIMARY))
        checks.append(Check(
            "every_hypothesis_has_formal_h0_h1",
            all(h.has_formal_pair for h in hs.hypotheses),
            "每条假设均有符号化与陈述化 H0/H1 及算子", ARTIFACT_PRIMARY))
        checks.append(Check(
            "directionality_all_pass",
            all(dc.get("passed") for dc in hs.directionality_checks),
            f"方向性检查通过 "
            f"{sum(1 for d in hs.directionality_checks if d.get('passed'))}"
            f"/{len(hs.directionality_checks)}", ARTIFACT_DIRECTIONALITY))
        checks.append(Check(
            "every_direction_declared_and_valid",
            all(h.direction in DIRECTIONS
                and h.sidedness in ("one_sided", "two_sided")
                for h in hs.hypotheses),
            f"方向集合 {sorted({h.direction for h in hs.hypotheses})}",
            ARTIFACT_PRIMARY))
        checks.append(Check(
            "all_h1_use_strict_or_neq_operator",
            all(h.h1_operator in STRICT_H1_OPERATORS for h in hs.hypotheses),
            "全部 H1 使用严格不等式或 ≠，方向性明确", ARTIFACT_DIRECTIONALITY))
        checks.append(Check(
            "at_least_one_one_sided_hypothesis",
            any(h.is_one_sided for h in hs.hypotheses),
            f"单侧假设数 {sum(1 for h in hs.hypotheses if h.is_one_sided)}",
            ARTIFACT_DIRECTIONALITY))
        checks.append(Check(
            "variable_bindings_complete",
            all(b.binding_complete and not b.issues for b in hs.bindings),
            "自变量/因变量/控制变量/结局绑定完整", ARTIFACT_BINDINGS))
        checks.append(Check(
            "all_outcomes_measurable",
            all(b.outcome_measurable and bool(b.outcome_metric_id)
                for b in hs.bindings),
            "全部结局具备指标编号、量表与测量方式", ARTIFACT_BINDINGS))
        checks.append(Check(
            "testability_engine_all_testable",
            all(r.verdict == "testable" and h.testable
                for r, h in zip(hs.reports, hs.hypotheses)),
            f"可检验 "
            f"{sum(1 for r in hs.reports if r.verdict == 'testable')}"
            f"/{len(hs.reports)}", ARTIFACT_TESTABILITY))
        checks.append(Check(
            "testability_score_at_threshold",
            all(r.score >= self.config["testability_threshold"]
                for r in hs.reports),
            f"得分阈值 {self.config['testability_threshold']}",
            ARTIFACT_TESTABILITY))
        checks.append(Check(
            "no_required_rule_failures",
            all(not r.required_failures for r in hs.reports),
            "无必需规则失败", ARTIFACT_TESTABILITY))
        checks.append(Check(
            "design_step_coverage_full",
            all(h.design_step_coverage >= self.config["min_design_coverage"]
                for h in hs.hypotheses),
            f"026-038 覆盖率阈值 {self.config['min_design_coverage']}",
            ARTIFACT_TESTABILITY))
        checks.append(Check(
            "families_assigned_and_numbered",
            bool(hs.families)
            and all(f.member_count > 0 and f.member_ids for f in hs.families)
            and all(h.family_id and h.alpha_allocated > 0 for h in hs.hypotheses),
            f"族系数 {len(hs.families)}，全部假设已分族并分配 α",
            ARTIFACT_FAMILIES))
        checks.append(Check(
            "family_alpha_recomputable",
            all(abs(recompute_family_allocation(f) - f.per_hypothesis_alpha) < 1e-9
                for f in hs.families),
            "族系 α 分配可由字段复算一致", ARTIFACT_FAMILIES))
        checks.append(Check(
            "multiple_correction_recomputation_matches",
            multiple_correction_summary(hs.families) == hs.multiple_correction,
            "多重校正汇总可由族系复算一致", ARTIFACT_FAMILIES))
        checks.append(Check(
            "self_test_all_passed",
            len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 "
            f"{sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        checks.append(Check(
            "structured_json_roundtrip",
            HypothesisSet.from_dict(dataset_payload).to_dict() == dataset_payload,
            "主产物 dataset 可完整 JSON 往返", ARTIFACT_PRIMARY))
        checks.append(Check(
            "csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_CSV)))
            == len(hs.hypotheses),
            f"CSV 行数等于假设数 {len(hs.hypotheses)}", ARTIFACT_CSV))
        checks.append(Check(
            "markdown_contains_all_hypothesis_ids",
            bool(md_text) and all(h.hypothesis_id in md_text
                                  for h in hs.hypotheses),
            "Markdown 报告含全部假设编号", ARTIFACT_MD))
        checks.append(Check(
            "data_origin_declared",
            bool(hs.data_origin) and hs.data_origin in primary_text
            and hs.data_origin in md_text,
            f"主产物与报告声明数据来源 {hs.data_origin}", ARTIFACT_PRIMARY))
        checks.append(Check(
            "acceptance_criterion_restated",
            spec_of(STEP_NUM).acceptance[:10] in primary_text
            and spec_of(STEP_NUM).acceptance[:10] in md_text,
            "主产物与报告回写原始验收标准", ARTIFACT_MD))
        checks.append(Check(
            "no_near_duplicate_subquestions",
            len(hs.near_duplicates) == 0,
            f"近重复子问题对 {len(hs.near_duplicates)}", ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step007


# ---------------------------------------------------------------------------
# 14. 独立 CLI：--self-test / --selftest / --list-tests
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 007 subquestions_hypotheses：子问题→H0/H1→可检验性判定")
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
