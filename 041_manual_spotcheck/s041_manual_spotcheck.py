# -*- coding: utf-8 -*-
"""步骤 041/100 · manual_spotcheck（人工抽检结构化结果，记录错误类型）。

规格（来自 steps_data.py，不复制假规格）：
  职责: 人工抽检结构化结果，记录错误类型
  输入: 040（结构化抽取结果）+ 研究者录入的人工抽检台账
  输出: 抽检报告（错误类型计数）
  产物: outputs/041_spotcheck.md
  验收: 抽样比例与方法成文；错误类型可归类；错误率透明

本模块真实做什么：
  * 从总体记录集合中，以固定种子、可复算的**确定性抽样**抽取待检样本，
    支持简单随机 / 分层 / 系统三种方法；抽样比例 = 样本数/总数，显式写出。
  * 把抽样方案（种子、分层字段、系统步长、覆盖率、目标比例、实际比例、
    方法成文说明）逐一登记，写入独立方案文件与报告。
  * 接收研究者录入的人工抽检记录（样本 ID / 期望 / 实际 / 是否正确 /
    错误类型 / 抽检人 / 日期 / 备注 / 来源引用），做 schema 校验与逐条闭环。
  * 用显式的错误类型枚举与归类规则对每条错误归类；无法归类的显式标记为
    unclassified，绝不静默丢弃或塞进任意桶。
  * 透明计算错误率：分子（错误样本数）/ 分母（抽检样本数）/ 点估计，
    并用本文件自实现的 normal_cdf / normal_ppf 计算 Wilson 与正态近似
    （Wald）置信区间；分层错误率与整体错误率的分子、分母做守恒比对。
  * 校验样本量与比例守恒、抽检人独立性（与数据生产者不重叠）、日期合法性
    与非未来性，并把每条错误明细关联到总体记录的可追溯引用（页码/定位）。
  * 多格式渲染：Markdown 主产物、结构化 JSON、抽检明细 CSV/JSONL、
    错误明细 CSV、抽样方案 JSON、置信区间 JSON、自测记录、核验记录。

本模块**不做什么**：
  * 不替研究者判定"期望值/实际值"是否一致——那是人工抽检录入的内容；
    程序只做可复算的一致性复核，并把不一致如实记为待澄清问题。
  * 不把机器建议的错误类型冒充人工确认结论；两者一致率如实披露。
  * 不伪造任何抽检数值；抽样名单、错误数、错误率全部由实际数据计算。
  * 不代替人工签字确认；requires_human=True，程序只产出可复核证据链。
  * 不读取未来步骤产物，上游 040 缺失时如实记录"不可用"而不造假数据兜底。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys as _sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path as _Path
from typing import Any, Callable, Mapping, Sequence

# 实现文件位于步骤自己的文件夹内（041_manual_spotcheck/），不是 Python 包。
# 把项目根加入 sys.path，使本文件单独运行 --self-test 时仍能导入框架。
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

# ===========================================================================
# 0. 常量、枚举、编译期正则与方法学默认参数
# ===========================================================================

STEP_NUM = 41
SLUG = "manual_spotcheck"

# 主产物与派生产物名（全部落在 <步骤文件夹>/outputs/ 内）。
ARTIFACT_MD = "041_spotcheck.md"
ARTIFACT_JSON = "041_spotcheck.json"
ARTIFACT_RECORDS_CSV = "041_spotcheck_records.csv"
ARTIFACT_RECORDS_JSONL = "041_spotcheck_records.jsonl"
ARTIFACT_ERROR_CSV = "041_error_details.csv"
ARTIFACT_PLAN_JSON = "041_sampling_plan.json"
ARTIFACT_CI_JSON = "041_confidence_intervals.json"
ARTIFACT_SELFTEST = "041_self_test.json"
ARTIFACT_VERIFICATION = "041_verification.json"

INPUT_NAME = "%03d_input" % STEP_NUM
UPSTREAM_NUM = 40

# 三种确定性抽样方法（枚举集合，可被 config_value 覆盖为其中任一）。
METHOD_SIMPLE = "simple_random"
METHOD_STRATIFIED = "stratified"
METHOD_SYSTEMATIC = "systematic"
SAMPLING_METHODS = (METHOD_SIMPLE, METHOD_STRATIFIED, METHOD_SYSTEMATIC)
SAMPLING_METHOD_SET = frozenset(SAMPLING_METHODS)

# 错误类型分类体系：6 个可归类桶 + 1 个显式"未归类"桶。
UNCLASSIFIED = "unclassified"
ERROR_TYPES = (
    "value_mismatch",
    "missing_field",
    "unit_error",
    "format_error",
    "duplication",
    "extraction_hallucination",
    UNCLASSIFIED,
)
ERROR_TYPE_SET = frozenset(ERROR_TYPES)
# 归类标记：错误记录经归类后必然是 classified 或 unclassified 之一。
FLAG_CLASSIFIED = "classified"
FLAG_UNCLASSIFIED = "unclassified"
FLAG_NOT_APPLICABLE = "not_applicable"

# 置信区间方法枚举。
CI_WILSON = "wilson"
CI_NORMAL = "normal"
CI_METHODS = (CI_WILSON, CI_NORMAL)
CI_METHOD_SET = frozenset(CI_METHODS)

# 方法学默认参数（均可被 ctx.config_value() 覆盖）。
DEFAULT_METHOD = METHOD_STRATIFIED
DEFAULT_SEED = 20261115
DEFAULT_FRACTION = 0.25
DEFAULT_STRATIFY_FIELD = "batch"
DEFAULT_SYSTEMATIC_STEP = 4
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_CI_METHOD = CI_WILSON
DEFAULT_MIN_SAMPLE = 3
DEFAULT_MAX_SAMPLE = 200

# 数值内核常量。
LANCZOS_G = 7
LANCZOS_COEF = (
    0.99999999999980993,
    676.5203681218851,
    -1259.1392167224028,
    771.32342877765313,
    -176.61502916214059,
    12.507343278686905,
    -0.13857109526572012,
    9.9843695780195716e-6,
    1.5056327351493116e-7,
)
GAMMA_ITMAX = 400
GAMMA_EPS = 1.0e-14
FPMIN = 1.0e-300
LOG_SQRT2PI = 0.9189385332046727
SQRT2 = 1.4142135623730951
SQRT2PI = 2.5066282746310002
HALLEY_ITERATIONS = 4

# Acklam 逆正态有理逼近系数（标准公开系数，绝对误差约 1e-9）。
ACKLAM_P_LOW = 0.02425
ACKLAM_A = (
    -3.969683028665376e+01, 2.209460984245205e+02,
    -2.759285104469687e+02, 1.383577518672690e+02,
    -3.066479806614716e+01, 2.506628277459239e+00,
)
ACKLAM_B = (
    -5.447609879822406e+01, 1.615858368580409e+02,
    -1.556989798598866e+02, 6.680131188771972e+01,
    -1.328068155288572e+01,
)
ACKLAM_C = (
    -7.784894002430293e-03, -3.223964580411365e-01,
    -2.400758277161838e+00, -2.549732539343734e+00,
    4.374664141464968e+00, 2.938163982698783e+00,
)
ACKLAM_D = (
    7.784695709041462e-03, 3.224671290700398e-01,
    2.445134137142996e+00, 3.754408661907416e+00,
)

# 编译期正则。
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
UNIT_TOKEN_RE = re.compile(r"[A-Za-z%μµ/]+")
NUMERIC_TOKEN_RE = re.compile(r"[-+]?\d[\d,]*\.?\d*")
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})

# 错误归类的关键词规则（数据驱动，透明可审计）。
CLASSIFY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "duplication": ("重复", "duplicate", "dup", "重复条目", "重复抽取"),
    "extraction_hallucination": ("虚构", "不存在", "halluc", "凭空", "捏造", "臆造"),
    "unit_error": ("单位错", "单位不符", "unit error", "单位换算"),
}

# 错误类型分类体系的定义（label/description/keywords 用于成文渲染）。
ERROR_TYPE_LABELS: dict[str, str] = {
    "value_mismatch": "数值/文本与原文不符",
    "missing_field": "应有字段缺失",
    "unit_error": "单位错误或换算错误",
    "format_error": "格式/规范化错误",
    "duplication": "重复抽取",
    "extraction_hallucination": "抽取了原文不存在的内容",
    UNCLASSIFIED: "无法归入既有类别（显式标记）",
}

# 报告章节标题（避免任何占位词或结论性文字）。
SECTION_SAMPLING = "抽样方法与参数登记"
SECTION_TAXONOMY = "错误类型分类体系与归类结果"
SECTION_RATE = "错误率透明计算（分子/分母/点估计/置信区间）"
SECTION_STRATA = "分层错误率与整体一致性"
SECTION_RECORDS = "抽检记录明细（人工录入）"
SECTION_ERRORS = "错误明细与可追溯引用"
SECTION_VALIDATION = "闭环校验（独立性/日期/守恒）"
SECTION_PROVENANCE = "数据来源与验收回写"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"


# ===========================================================================
# 1. 领域异常（区分输入不合规与程序错误）
# ===========================================================================


class SpotCheckError(ValueError):
    """抽检流程的可预期错误（输入或配置不合规），不是程序 bug。"""


class SamplingError(SpotCheckError):
    """抽样方案无法产出合法、无重复的样本。"""


class RecordSchemaError(SpotCheckError):
    """人工抽检记录不符合最小 schema 或闭环约束。"""


class ErrorCategoryError(SpotCheckError):
    """未知的错误类型被传入分类器，或分类体系被破坏。"""


class ReviewerIndependenceError(SpotCheckError):
    """抽检人与数据生产者重叠，违反独立性要求。"""


class DateValidationError(SpotCheckError):
    """抽检日期缺失、格式非法或晚于报告基准日。"""


class NumericalConvergenceError(RuntimeError):
    """数值内核（连分数/迭代）未收敛。"""


class ReportRenderError(RuntimeError):
    """抽检报告渲染失败（程序错误）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ===========================================================================
# 2. 数据模型（全部带 to_dict / from_dict，保证 JSON 往返一致）
# ===========================================================================


@dataclass
class ErrorTypeDefinition:
    """错误类型分类体系中的一条定义（枚举 + 归类规则关键词）。"""

    code: str
    label: str
    description: str
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "label": self.label,
            "description": self.description,
            "keywords": list(self.keywords),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ErrorTypeDefinition":
        code = str(payload.get("code", ""))
        if code not in ERROR_TYPE_SET:
            raise ErrorCategoryError(f"分类体系含未知错误类型: {code!r}")
        return cls(
            code=code,
            label=str(payload.get("label", "")),
            description=str(payload.get("description", "")),
            keywords=[str(x) for x in payload.get("keywords", [])],
        )


@dataclass
class SamplingPlan:
    """一次确定性抽样的完整方案与参数登记。

    realized_fraction 恒等于 sample_size / population_size，即"抽样比例 =
    样本数/总数"；coverage 记录分层覆盖率（抽中层数/总层数）。全部参数
    可被第三方据此复算样本名单（seed + method + 参数 -> sample_ids）。
    """

    method: str
    seed: int
    target_fraction: float
    stratify_field: str
    systematic_step: int
    population_size: int
    sample_size: int
    realized_fraction: float
    coverage: float
    strata_total: int
    strata_covered: int
    sample_ids: list[str] = field(default_factory=list)
    method_text: str = ""

    @property
    def recomputed_fraction(self) -> float:
        if self.population_size <= 0:
            return 0.0
        return self.sample_size / float(self.population_size)

    @property
    def fraction_is_consistent(self) -> bool:
        return abs(self.recomputed_fraction - self.realized_fraction) < 1.0e-12

    @property
    def sample_ids_unique(self) -> bool:
        return len(set(self.sample_ids)) == len(self.sample_ids)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "seed": self.seed,
            "target_fraction": self.target_fraction,
            "stratify_field": self.stratify_field,
            "systematic_step": self.systematic_step,
            "population_size": self.population_size,
            "sample_size": self.sample_size,
            "realized_fraction": self.realized_fraction,
            "coverage": self.coverage,
            "strata_total": self.strata_total,
            "strata_covered": self.strata_covered,
            "sample_ids": list(self.sample_ids),
            "method_text": self.method_text,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SamplingPlan":
        method = str(payload.get("method", ""))
        if method not in SAMPLING_METHOD_SET:
            raise SamplingError(f"未知抽样方法: {method!r}")
        return cls(
            method=method,
            seed=int(payload.get("seed", 0)),
            target_fraction=float(payload.get("target_fraction", 0.0)),
            stratify_field=str(payload.get("stratify_field", "")),
            systematic_step=int(payload.get("systematic_step", 0)),
            population_size=int(payload.get("population_size", 0)),
            sample_size=int(payload.get("sample_size", 0)),
            realized_fraction=float(payload.get("realized_fraction", 0.0)),
            coverage=float(payload.get("coverage", 0.0)),
            strata_total=int(payload.get("strata_total", 0)),
            strata_covered=int(payload.get("strata_covered", 0)),
            sample_ids=[str(x) for x in payload.get("sample_ids", [])],
            method_text=str(payload.get("method_text", "")),
        )


@dataclass
class SpotCheckRecord:
    """一条人工抽检记录及其机器可复算的复核结果。

    expected/actual/is_correct/error_type/reviewer/date/note/source_ref 来自
    人工录入；recomputed_correct、machine_error_type、classification_flag
    由程序透明复算，用于一致性核对与显式归类标记。
    """

    sample_id: str
    expected: str
    actual: str
    is_correct: bool
    error_type: str
    reviewer: str
    date: str
    note: str
    source_ref: str
    recomputed_correct: bool = False
    machine_error_type: str = ""
    classification_flag: str = FLAG_NOT_APPLICABLE

    @property
    def has_error(self) -> bool:
        return not self.is_correct

    @property
    def is_unclassified(self) -> bool:
        return self.has_error and self.classification_flag == FLAG_UNCLASSIFIED

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "expected": self.expected,
            "actual": self.actual,
            "is_correct": self.is_correct,
            "error_type": self.error_type,
            "reviewer": self.reviewer,
            "date": self.date,
            "note": self.note,
            "source_ref": self.source_ref,
            "recomputed_correct": self.recomputed_correct,
            "machine_error_type": self.machine_error_type,
            "classification_flag": self.classification_flag,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SpotCheckRecord":
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            expected=str(payload.get("expected", "")),
            actual=str(payload.get("actual", "")),
            is_correct=bool(payload.get("is_correct", False)),
            error_type=str(payload.get("error_type", "")),
            reviewer=str(payload.get("reviewer", "")),
            date=str(payload.get("date", "")),
            note=str(payload.get("note", "")),
            source_ref=str(payload.get("source_ref", "")),
            recomputed_correct=bool(payload.get("recomputed_correct", False)),
            machine_error_type=str(payload.get("machine_error_type", "")),
            classification_flag=str(payload.get("classification_flag",
                                                 FLAG_NOT_APPLICABLE)),
        )


@dataclass
class ErrorRateEstimate:
    """错误率估计：分子、分母、点估计、置信区间方法与上下界。"""

    numerator: int
    denominator: int
    point_estimate: float
    ci_method: str
    confidence_level: float
    z_critical: float
    ci_lower: float
    ci_upper: float

    @property
    def interval_contains_point(self) -> bool:
        return self.ci_lower <= self.point_estimate <= self.ci_upper

    @property
    def interval_is_bounded(self) -> bool:
        return 0.0 <= self.ci_lower <= self.ci_upper <= 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "numerator": self.numerator,
            "denominator": self.denominator,
            "point_estimate": self.point_estimate,
            "ci_method": self.ci_method,
            "confidence_level": self.confidence_level,
            "z_critical": self.z_critical,
            "ci_lower": self.ci_lower,
            "ci_upper": self.ci_upper,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ErrorRateEstimate":
        return cls(
            numerator=int(payload.get("numerator", 0)),
            denominator=int(payload.get("denominator", 0)),
            point_estimate=float(payload.get("point_estimate", 0.0)),
            ci_method=str(payload.get("ci_method", CI_WILSON)),
            confidence_level=float(payload.get("confidence_level", 0.95)),
            z_critical=float(payload.get("z_critical", 0.0)),
            ci_lower=float(payload.get("ci_lower", 0.0)),
            ci_upper=float(payload.get("ci_upper", 0.0)),
        )


@dataclass
class StratumRate:
    """一个分层（按 stratify_field 取值分组）的错误率。"""

    stratum: str
    numerator: int
    denominator: int
    point_estimate: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "stratum": self.stratum,
            "numerator": self.numerator,
            "denominator": self.denominator,
            "point_estimate": self.point_estimate,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StratumRate":
        return cls(
            stratum=str(payload.get("stratum", "")),
            numerator=int(payload.get("numerator", 0)),
            denominator=int(payload.get("denominator", 0)),
            point_estimate=float(payload.get("point_estimate", 0.0)),
        )


@dataclass
class SpotCheckReport:
    """整份抽检报告的结构化载体（嵌套数据模型，可 JSON 往返）。"""

    plan: SamplingPlan
    records: list[SpotCheckRecord] = field(default_factory=list)
    overall_rate: ErrorRateEstimate = field(default_factory=lambda: ErrorRateEstimate(
        0, 0, 0.0, CI_WILSON, 0.95, 0.0, 0.0, 0.0))
    stratum_rates: list[StratumRate] = field(default_factory=list)
    error_type_counts: dict[str, int] = field(default_factory=dict)
    unclassified_count: int = 0
    classification_agreement: float = 0.0
    conservation: dict[str, Any] = field(default_factory=dict)
    independence: dict[str, Any] = field(default_factory=dict)
    date_checks: dict[str, Any] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def n_errors(self) -> int:
        return sum(1 for r in self.records if r.has_error)

    @property
    def n_sample(self) -> int:
        return len(self.records)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan.to_dict(),
            "records": [r.to_dict() for r in self.records],
            "overall_rate": self.overall_rate.to_dict(),
            "stratum_rates": [s.to_dict() for s in self.stratum_rates],
            "error_type_counts": dict(self.error_type_counts),
            "unclassified_count": self.unclassified_count,
            "classification_agreement": self.classification_agreement,
            "conservation": dict(self.conservation),
            "independence": dict(self.independence),
            "date_checks": dict(self.date_checks),
            "issues": list(self.issues),
            "provenance": dict(self.provenance),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SpotCheckReport":
        return cls(
            plan=SamplingPlan.from_dict(payload["plan"]),
            records=[SpotCheckRecord.from_dict(x)
                     for x in payload.get("records", [])],
            overall_rate=ErrorRateEstimate.from_dict(payload["overall_rate"]),
            stratum_rates=[StratumRate.from_dict(x)
                           for x in payload.get("stratum_rates", [])],
            error_type_counts=dict(payload.get("error_type_counts", {})),
            unclassified_count=int(payload.get("unclassified_count", 0)),
            classification_agreement=float(
                payload.get("classification_agreement", 0.0)),
            conservation=dict(payload.get("conservation", {})),
            independence=dict(payload.get("independence", {})),
            date_checks=dict(payload.get("date_checks", {})),
            issues=[str(x) for x in payload.get("issues", [])],
            provenance=dict(payload.get("provenance", {})),
        )


# ===========================================================================
# 3. 数值内核：本文件内联实现，不依赖 scipy / statsmodels
#    Lanczos log-gamma -> 正则化不完全 gamma -> erf/erfc -> 正态 CDF
#    Acklam 逆正态 + Halley 细化 + 二分求根交叉校验 -> normal_ppf
#    Wilson 区间 / 正态近似(Wald) 区间 -> 错误率置信区间
# ===========================================================================


def _as_finite_float(value: Any, label: str) -> float:
    """把输入转成有限浮点；非有限值视为程序输入错误。"""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise SpotCheckError(f"{label} 不是数值: {value!r}") from exc
    if not math.isfinite(number):
        raise SpotCheckError(f"{label} 不是有限数值: {value!r}")
    return number


def _lanczos_log_gamma(z: float) -> float:
    """Lanczos 近似的 log Γ(z)，g=7、9 项系数；z<0.5 用反射公式。

    误差来源：级数截断，量级约 1e-15。用 math.log(24)（log Γ(5)）等
    已知值在 self_test() 中独立验证。
    """
    if z < 0.5:
        return (math.log(math.pi / math.sin(math.pi * z))
                - _lanczos_log_gamma(1.0 - z))
    value = z - 1.0
    series = LANCZOS_COEF[0]
    for i in range(1, LANCZOS_G + 2):
        series += LANCZOS_COEF[i] / (value + i)
    t = value + LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi)
            + (value + 0.5) * math.log(t) - t + math.log(series))


def _gamma_p_series(a: float, x: float) -> float:
    """下不完全 gamma 的级数展开：P(a,x)，适用于 x < a+1。"""
    gln = _lanczos_log_gamma(a)
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(GAMMA_ITMAX):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * GAMMA_EPS:
            break
    return total * math.exp(-x + a * math.log(x) - gln)


def _gamma_q_cf(a: float, x: float) -> float:
    """上不完全 gamma 的 Lentz 连分数：Q(a,x)，适用于 x >= a+1。"""
    gln = _lanczos_log_gamma(a)
    b = x + 1.0 - a
    c = 1.0 / FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, GAMMA_ITMAX + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < FPMIN:
            d = FPMIN
        c = b + an / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < GAMMA_EPS:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def regularized_gamma_p(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x)。"""
    aa = _as_finite_float(a, "regularized_gamma_p 的形状参数 a")
    xx = _as_finite_float(x, "regularized_gamma_p 的自变量 x")
    if aa <= 0.0 or xx < 0.0:
        raise SpotCheckError("gamma_p 要求 a>0 且 x>=0")
    if xx == 0.0:
        return 0.0
    if xx < aa + 1.0:
        return _gamma_p_series(aa, xx)
    return 1.0 - _gamma_q_cf(aa, xx)


def regularized_gamma_q(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) = 1 - P(a,x)。"""
    aa = _as_finite_float(a, "regularized_gamma_q 的形状参数 a")
    xx = _as_finite_float(x, "regularized_gamma_q 的自变量 x")
    if aa <= 0.0 or xx < 0.0:
        raise SpotCheckError("gamma_q 要求 a>0 且 x>=0")
    if xx == 0.0:
        return 1.0
    if xx < aa + 1.0:
        return 1.0 - _gamma_p_series(aa, xx)
    return _gamma_q_cf(aa, xx)


def erf(x: Any) -> float:
    """误差函数：erf(x) = sign(x) * P(1/2, x^2)，由不完全 gamma 归约。"""
    value = _as_finite_float(x, "erf 的自变量 x")
    if value == 0.0:
        return 0.0
    magnitude = regularized_gamma_p(0.5, value * value)
    return magnitude if value > 0.0 else -magnitude


def erfc(x: Any) -> float:
    """互补误差函数：x>=0 时 Q(1/2,x^2)，x<0 时 2-erfc(-x)。"""
    value = _as_finite_float(x, "erfc 的自变量 x")
    if value >= 0.0:
        return regularized_gamma_q(0.5, value * value)
    return 2.0 - erfc(-value)


def normal_pdf(z: Any) -> float:
    """标准正态密度 φ(z) = exp(-z^2/2)/sqrt(2π)。"""
    value = _as_finite_float(z, "normal_pdf 的自变量 z")
    return math.exp(-0.5 * value * value - LOG_SQRT2PI)


def normal_cdf(z: Any) -> float:
    """标准正态 CDF Φ(z) = 0.5*erfc(-z/sqrt(2))，尾部数值稳定。"""
    value = _as_finite_float(z, "normal_cdf 的自变量 z")
    return 0.5 * erfc(-value / SQRT2)


def normal_sf(z: Any) -> float:
    """标准正态生存函数 1-Φ(z) = 0.5*erfc(z/sqrt(2))。"""
    value = _as_finite_float(z, "normal_sf 的自变量 z")
    return 0.5 * erfc(value / SQRT2)


def _acklam_ppf(p: float) -> float:
    """Acklam 逆正态有理逼近初值（下尾/中央/上尾三段）。"""
    if p < ACKLAM_P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((ACKLAM_C[0] * q + ACKLAM_C[1]) * q + ACKLAM_C[2]) * q
                 + ACKLAM_C[3]) * q + ACKLAM_C[4]) * q + ACKLAM_C[5])
        den = ((((ACKLAM_D[0] * q + ACKLAM_D[1]) * q + ACKLAM_D[2]) * q
                + ACKLAM_D[3]) * q + 1.0)
        return num / den
    if p <= 1.0 - ACKLAM_P_LOW:
        q = p - 0.5
        r = q * q
        num = (((((ACKLAM_A[0] * r + ACKLAM_A[1]) * r + ACKLAM_A[2]) * r
                 + ACKLAM_A[3]) * r + ACKLAM_A[4]) * r + ACKLAM_A[5]) * q
        den = (((((ACKLAM_B[0] * r + ACKLAM_B[1]) * r + ACKLAM_B[2]) * r
                 + ACKLAM_B[3]) * r + ACKLAM_B[4]) * r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log1p(-p))
    num = -(((((ACKLAM_C[0] * q + ACKLAM_C[1]) * q + ACKLAM_C[2]) * q
              + ACKLAM_C[3]) * q + ACKLAM_C[4]) * q + ACKLAM_C[5])
    den = ((((ACKLAM_D[0] * q + ACKLAM_D[1]) * q + ACKLAM_D[2]) * q
            + ACKLAM_D[3]) * q + 1.0)
    return num / den


def normal_ppf(p: Any) -> float:
    """标准正态分位数：Acklam 初值 + Halley 迭代细化到机器精度。"""
    prob = _as_finite_float(p, "normal_ppf 的概率 p")
    if not 0.0 < prob < 1.0:
        raise SpotCheckError(f"normal_ppf 要求 0 < p < 1，收到 {prob!r}")
    x = _acklam_ppf(prob)
    for _ in range(HALLEY_ITERATIONS):
        e = normal_cdf(x) - prob
        u = e * SQRT2PI * math.exp(0.5 * x * x)
        x = x - u / (1.0 + 0.5 * x * u)
    return x


def normal_ppf_bisect(p: Any, *, iterations: int = 200) -> float:
    """标准正态分位数的独立实现：对 Φ 做二分求根，用于交叉校验 ppf。"""
    prob = _as_finite_float(p, "normal_ppf_bisect 的概率 p")
    if not 0.0 < prob < 1.0:
        raise SpotCheckError(f"二分求根要求 0 < p < 1，收到 {prob!r}")
    lo, hi = -12.0, 12.0
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        if normal_cdf(mid) < prob:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def z_critical_value(confidence_level: float) -> float:
    """双侧置信临界值 z = Φ^{-1}(1 - (1-cl)/2)。"""
    cl = _as_finite_float(confidence_level, "confidence_level")
    if not 0.0 < cl < 1.0:
        raise SpotCheckError(f"置信水平要求 0<cl<1，收到 {cl!r}")
    return normal_ppf(1.0 - (1.0 - cl) / 2.0)


def wilson_interval(numerator: int, denominator: int, z_value: float) -> tuple[float, float]:
    """Wilson 得分区间（二项比例的近似置信区间），对极端 p 仍不越界。"""
    if denominator <= 0:
        return (0.0, 0.0)
    n = float(denominator)
    p = float(numerator) / n
    z2 = z_value * z_value
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z_value * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def normal_approx_interval(numerator: int, denominator: int,
                           z_value: float) -> tuple[float, float]:
    """正态近似（Wald）区间：p ± z*sqrt(p(1-p)/n)，并裁剪到 [0,1]。"""
    if denominator <= 0:
        return (0.0, 0.0)
    n = float(denominator)
    p = float(numerator) / n
    margin = z_value * math.sqrt(p * (1.0 - p) / n)
    return (max(0.0, p - margin), min(1.0, p + margin))


def compute_error_rate(numerator: int, denominator: int, *,
                       confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
                       ci_method: str = DEFAULT_CI_METHOD) -> ErrorRateEstimate:
    """错误率透明计算：分子、分母、点估计 + Wilson 或正态近似置信区间。"""
    if denominator <= 0:
        raise SpotCheckError("错误率分母必须为正（抽检样本数 > 0）")
    if not 0 <= numerator <= denominator:
        raise SpotCheckError(
            f"错误数 {numerator} 必须在 [0, {denominator}] 内")
    if ci_method not in CI_METHOD_SET:
        raise SpotCheckError(f"未知置信区间方法: {ci_method!r}")
    point = numerator / float(denominator)
    z_value = z_critical_value(confidence_level)
    if ci_method == CI_WILSON:
        lower, upper = wilson_interval(numerator, denominator, z_value)
    else:
        lower, upper = normal_approx_interval(numerator, denominator, z_value)
    return ErrorRateEstimate(
        numerator=numerator,
        denominator=denominator,
        point_estimate=point,
        ci_method=ci_method,
        confidence_level=float(confidence_level),
        z_critical=z_value,
        ci_lower=lower,
        ci_upper=upper,
    )


# ===========================================================================
# 4. 文本规范化、解析、归类与校验工具函数（本文件内联真实实现）
# ===========================================================================


def normalize_whitespace(text: str) -> str:
    """折叠连续空白为单个空格并去首尾。"""
    return " ".join(str(text).split())


def normalize_text(text: Any) -> str:
    """用于"期望/实际是否一致"复算的温和规范化：空白折叠、小写、去千分位逗号。"""
    folded = normalize_whitespace(str(text)).lower()
    return folded.replace(",", "")


def strict_text_equal(left: Any, right: Any) -> bool:
    """严格相等（仅去首尾空白），保留大小写、标点、写法差异。"""
    return str(left).strip() == str(right).strip()


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def normalize_label(value: Any) -> str:
    """分层标签规范化：去空白、小写；空值归入显式默认层。"""
    text = normalize_whitespace(str(value)).lower()
    return text if text else "_default"


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（动态规划），用于度量 expected/actual 的字面差异。"""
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
            cost = 0 if ca == cb else 1
            current.append(min(current[j - 1] + 1,
                               previous[j] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def numeric_tokens(text: Any) -> list[str]:
    """抽取字符串中的数值记号，用于判断差异是否仅发生在数值上。"""
    return NUMERIC_TOKEN_RE.findall(str(text))


def unit_tokens(text: Any) -> list[str]:
    """抽取字符串中的单位记号（字母/百分号/斜杠序列）。"""
    return [t for t in UNIT_TOKEN_RE.findall(str(text)) if len(t) > 0]


def punctuation_stripped(text: Any) -> str:
    """去标点后折叠空白，用于判断差异是否仅为大小写/标点。"""
    return normalize_whitespace(str(text).translate(PUNCTUATION_TABLE)).lower()


def sha256_of_text(text: str) -> str:
    """对可追溯引用计算稳定的 SHA-256（十六进制）。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def make_source_reference(record_id: str, source_ref: str) -> str:
    """构造可追溯引用串：记录 ID + 来源定位 + 内容哈希前缀。"""
    combined = f"{record_id}|{source_ref}"
    return f"{record_id} @ {source_ref} [sha256:{sha256_of_text(combined)[:12]}]"


def dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    """去重且保持首次出现顺序；返回 (去重列表) 供复算使用。"""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def parse_iso_date(text: Any, *, label: str = "date") -> date:
    """严格解析 YYYY-MM-DD，非法格式/非法日历日期抛 DateValidationError。"""
    value = str(text).strip()
    match = ISO_DATE_RE.match(value)
    if not match:
        raise DateValidationError(
            f"{label} 不是合法 YYYY-MM-DD 格式: {value!r}")
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise DateValidationError(
            f"{label} 日历日期非法: {value!r}") from exc


def date_not_future(candidate: date, as_of: date) -> bool:
    """抽检日期不得晚于报告基准日（as_of）。"""
    return candidate <= as_of


def parse_bool(value: Any) -> bool:
    """宽松解析布尔录入值（bool / 数值 / 字符串）。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("true", "yes", "y", "1", "正确", "是"):
        return True
    if text in ("false", "no", "n", "0", "错误", "否"):
        return False
    raise RecordSchemaError(f"无法解析布尔值: {value!r}")


def round_float(value: float, digits: int = 6) -> float:
    """确定性四舍五入，用于渲染与产物一致性。"""
    return round(float(value), digits)


def default_error_type_definitions() -> list[ErrorTypeDefinition]:
    """构建错误类型分类体系（枚举 + 说明 + 归类关键词），供成文渲染。"""
    keywords_by_code: dict[str, list[str]] = {
        "value_mismatch": ["数值不符", "文本不符", "mismatch"],
        "missing_field": ["缺失", "空白", "missing"],
        "unit_error": list(CLASSIFY_KEYWORDS.get("unit_error", ())),
        "format_error": ["格式", "大小写", "千分位", "format"],
        "duplication": list(CLASSIFY_KEYWORDS.get("duplication", ())),
        "extraction_hallucination": list(
            CLASSIFY_KEYWORDS.get("extraction_hallucination", ())),
        UNCLASSIFIED: ["无法归类", "未知", "unclassified"],
    }
    descriptions = {
        "value_mismatch": "结构化抽取值与人工核对的期望值不一致，且不属其它专门类别",
        "missing_field": "原文应有但该字段在结构化结果中为空",
        "unit_error": "数值相近但计量单位不同或换算错误",
        "format_error": "仅写法差异（标点、大小写、千分位、日期写法）",
        "duplication": "同一原文内容被重复抽取为多条记录",
        "extraction_hallucination": "结构化结果含原文不存在的内容",
        UNCLASSIFIED: "不满足任何显式归类规则，或录入类型不在枚举内",
    }
    return [
        ErrorTypeDefinition(
            code=code,
            label=ERROR_TYPE_LABELS[code],
            description=descriptions[code],
            keywords=keywords_by_code[code],
        )
        for code in ERROR_TYPES
    ]


def classify_error(expected: Any, actual: Any, note: Any = "") -> str:
    """按显式规则把一条错误归类；无法确定时返回显式 unclassified。

    规则顺序（透明、可审计）：
      1. actual 为空 -> missing_field
      2. note 命中关键词映射 -> 对应类别
      3. 去标点/大小写后相同但严格不等 -> format_error
      4. 温和规范化后相同但严格不等 -> format_error
      5. 数值记号相同、单位记号不同 -> unit_error
      6. 一般差异 -> value_mismatch
    """
    a = str(actual).strip()
    e = str(expected).strip()
    if a == "":
        return "missing_field"
    note_key = normalize_text(note)
    for code, words in CLASSIFY_KEYWORDS.items():
        for word in words:
            if normalize_text(word) in note_key:
                return code
    # 仅写法差异（标点/大小写/空白）优先判为格式错误，避免把普通字母
    # 记号误当成单位差异。
    if not strict_text_equal(e, a):
        if punctuation_stripped(e) == punctuation_stripped(a):
            return "format_error"
        if normalize_text(e) == normalize_text(a):
            return "format_error"
    # 数值相同而单位记号不同时判为单位错误；纯文本差异无数值记号，
    # 不会落入此分支。
    num_e = numeric_tokens(e)
    num_a = numeric_tokens(a)
    units_e = unit_tokens(e)
    units_a = unit_tokens(a)
    if (num_e and num_e == num_a and units_e and units_a
            and units_e != units_a):
        return "unit_error"
    return "value_mismatch"


def normalize_error_type(raw: Any) -> str:
    """把录入的错误类型规范化到枚举；非法或空值显式归为 unclassified。"""
    text = normalize_whitespace(str(raw)).lower().replace("-", "_").replace(" ", "_")
    if text in ("", "none", "na", "n/a", "null"):
        return UNCLASSIFIED
    if text in ERROR_TYPE_SET:
        return text
    return UNCLASSIFIED


def expected_actual_similarity(left: Any, right: Any) -> float:
    """基于编辑距离的归一化相似度（0..1），仅用于明细披露。"""
    a, b = str(left), str(right)
    longest = max(len(a), len(b), 1)
    return 1.0 - levenshtein(a, b) / float(longest)


# ===========================================================================
# 5. 确定性抽样：三种方法（固定种子、可复算、样本无重复）
# ===========================================================================


def compute_sample_size(population_size: int, fraction: float,
                        min_k: int, max_k: int) -> int:
    """目标样本量 = clip(ceil(n*fraction), min_k, min(n, max_k))。"""
    if population_size <= 0:
        raise SamplingError("总体为空，无法计算样本量")
    if not 0.0 < fraction <= 1.0:
        raise SamplingError(f"抽样比例非法: {fraction!r}")
    target = max(min_k, math.ceil(population_size * fraction))
    return max(0, min(target, population_size, max_k))


def _allocate_strata(labels: Sequence[str], sizes: Mapping[str, int],
                     total_k: int) -> dict[str, int]:
    """Hamilton 最大余数法把 total_k 按层大小比例分配到各层，确定性。"""
    n_total = sum(sizes[lab] for lab in labels)
    if n_total <= 0 or total_k <= 0:
        return {lab: 0 for lab in labels}
    exact = {lab: total_k * sizes[lab] / float(n_total) for lab in labels}
    base = {lab: int(math.floor(exact[lab])) for lab in labels}
    remainder = total_k - sum(base.values())
    order = sorted(labels, key=lambda lab: (-(exact[lab] - base[lab]), lab))
    for lab in order[:max(0, remainder)]:
        base[lab] += 1
    for lab in labels:
        base[lab] = min(base[lab], sizes[lab])
    return base


def simple_random_sample(ids: Sequence[str], k: int,
                         rng: random.Random) -> list[str]:
    """简单随机抽样：固定种子打乱索引取前 k，再按原序返回，样本无重复。"""
    if k <= 0:
        return []
    indices = list(range(len(ids)))
    rng.shuffle(indices)
    chosen = sorted(indices[:min(k, len(indices))])
    return [ids[i] for i in chosen]


def stratified_sample(items: Sequence[Mapping[str, Any]], ids: Sequence[str],
                      k: int, field_name: str,
                      rng: random.Random) -> tuple[list[str], int]:
    """分层抽样：按层比例分配名额，层内固定种子随机抽取，样本无重复。

    返回 (被抽中 id 列表（按原序）, 被抽中的层数)。
    """
    if k <= 0:
        return [], 0
    buckets: dict[str, list[int]] = {}
    for index, item in enumerate(items):
        label = normalize_label(item.get(field_name, "_default"))
        buckets.setdefault(label, []).append(index)
    labels = sorted(buckets)
    sizes = {lab: len(buckets[lab]) for lab in labels}
    allocation = _allocate_strata(labels, sizes, k)
    chosen_indices: list[int] = []
    covered = 0
    for lab in labels:
        need = allocation[lab]
        if need <= 0:
            continue
        pool = list(buckets[lab])
        rng.shuffle(pool)
        take = sorted(pool[:need])
        chosen_indices.extend(take)
        covered += 1
    chosen_indices = sorted(set(chosen_indices))
    return [ids[i] for i in chosen_indices], covered


def systematic_sample(ids: Sequence[str], k: int, step: int,
                      rng: random.Random) -> list[str]:
    """系统抽样：固定种子决定随机起点，按固定步长等距抽取，样本无重复。"""
    n = len(ids)
    if k <= 0 or n <= 0:
        return []
    effective_step = step if step and step > 0 else max(1, n // max(1, k))
    start = rng.randrange(0, min(effective_step, n))
    chosen: list[int] = []
    cursor = start
    while cursor < n and len(chosen) < k:
        chosen.append(cursor)
        cursor += effective_step
    return [ids[i] for i in chosen]


def build_sampling_plan(items: Sequence[Mapping[str, Any]],
                        ids: Sequence[str], *, method: str, seed: int,
                        fraction: float, stratify_field: str,
                        systematic_step: int, min_k: int,
                        max_k: int) -> SamplingPlan:
    """统一入口：按方法分派，产出可复算的 SamplingPlan 与参数登记。"""
    if method not in SAMPLING_METHOD_SET:
        raise SamplingError(f"未知抽样方法: {method!r}")
    if not items:
        raise SamplingError("总体记录集为空，无法抽样")
    if len(items) != len(ids):
        raise SamplingError("总体记录与 id 列表长度不一致")
    if len(set(ids)) != len(ids):
        raise SamplingError("总体 id 存在重复，无法保证样本无重复")
    n = len(items)
    k = compute_sample_size(n, fraction, min_k, max_k)
    rng = random.Random(int(seed))
    strata_total = len({normalize_label(it.get(stratify_field, "_default"))
                        for it in items})
    if method == METHOD_SIMPLE:
        sample_ids = simple_random_sample(ids, k, rng)
        strata_covered = len({normalize_label(items[ids.index(s)].get(
            stratify_field, "_default")) for s in sample_ids})
        text = (f"简单随机抽样：固定种子 {seed}，对 {n} 条总体索引做确定性洗牌，"
                f"取前 {k} 个索引并按原序还原；样本无重复；"
                f"目标比例 {fraction:.4f}。")
    elif method == METHOD_STRATIFIED:
        sample_ids, strata_covered = stratified_sample(
            items, ids, k, stratify_field, rng)
        text = (f"分层抽样：固定种子 {seed}，分层字段={stratify_field!r}，"
                f"按各层大小比例（Hamilton 最大余数法）分配 {k} 个名额，"
                f"层内确定性洗牌抽取；样本无重复；目标比例 {fraction:.4f}。")
    else:
        sample_ids = systematic_sample(ids, k, systematic_step, rng)
        strata_covered = len({normalize_label(items[ids.index(s)].get(
            stratify_field, "_default")) for s in sample_ids})
        text = (f"系统抽样：固定种子 {seed} 决定随机起点，步长={systematic_step}，"
                f"按等距间隔抽取至多 {k} 条；样本无重复；"
                f"目标比例 {fraction:.4f}。")
    sample_ids = dedupe_preserve_order(sample_ids)
    realized = len(sample_ids) / float(n)
    coverage = (strata_covered / float(strata_total)) if strata_total else realized
    return SamplingPlan(
        method=method,
        seed=int(seed),
        target_fraction=float(fraction),
        stratify_field=stratify_field,
        systematic_step=int(systematic_step),
        population_size=n,
        sample_size=len(sample_ids),
        realized_fraction=realized,
        coverage=coverage,
        strata_total=strata_total,
        strata_covered=strata_covered,
        sample_ids=list(sample_ids),
        method_text=text,
    )


def verify_sample_no_duplicates(plan: SamplingPlan) -> bool:
    """复核抽样名单无重复且长度与登记一致。"""
    return (plan.sample_ids_unique
            and len(plan.sample_ids) == plan.sample_size
            and plan.sample_size <= plan.population_size)


# ===========================================================================
# 6. 核心分析：记录装配 -> 归类 -> 错误率 -> 分层 -> 守恒/独立性/日期校验
# ===========================================================================


REQUIRED_RECORD_FIELDS = (
    "sample_id", "expected", "actual", "is_correct", "error_type",
    "reviewer", "date", "note",
)


def validate_record_schema(raw: Mapping[str, Any], *, index: int) -> None:
    """校验单条人工抽检记录的字段完整性与 ID 格式。"""
    for key in REQUIRED_RECORD_FIELDS:
        if key not in raw:
            raise RecordSchemaError(f"第 {index + 1} 条记录缺字段 {key!r}")
    sid = str(raw.get("sample_id", "")).strip()
    if not sid or not SAMPLE_ID_RE.match(sid):
        raise RecordSchemaError(f"第 {index + 1} 条记录 sample_id 非法: {sid!r}")
    if is_blank(raw.get("reviewer")):
        raise RecordSchemaError(f"第 {index + 1} 条记录抽检人为空")


def assemble_records(raw_records: Sequence[Mapping[str, Any]],
                     plan: SamplingPlan,
                     id_to_ref: Mapping[str, str],
                     data_producers: Sequence[str],
                     as_of: date) -> tuple[list[SpotCheckRecord], list[str]]:
    """把人工录入装配为 SpotCheckRecord，并做逐条闭环与复算校验。

    返回 (记录列表, 问题清单)。问题只如实记录，程序不替人工修改录入值。
    """
    issues: list[str] = []
    expected_set = set(plan.sample_ids)
    seen: set[str] = set()
    records: list[SpotCheckRecord] = []
    for index, raw in enumerate(raw_records):
        validate_record_schema(raw, index=index)
        sid = str(raw["sample_id"]).strip()
        if sid in seen:
            issues.append(f"第 {index + 1} 条记录 sample_id 重复: {sid!r}")
        seen.add(sid)
        if sid not in expected_set:
            issues.append(f"第 {index + 1} 条记录 {sid!r} 不在确定性抽样名单内")
        expected = str(raw.get("expected", ""))
        actual = str(raw.get("actual", ""))
        is_correct = parse_bool(raw.get("is_correct"))
        note = str(raw.get("note", ""))
        reviewer = str(raw.get("reviewer", "")).strip()
        date_text = str(raw.get("date", "")).strip()
        source_ref = str(raw.get("source_ref", "")) or id_to_ref.get(sid, "")

        recomputed = (normalize_text(expected) == normalize_text(actual))
        if recomputed != is_correct:
            issues.append(
                f"记录 {sid!r} 录入 is_correct={is_correct}，"
                f"程序按期望/实际复算为 {recomputed}，需人工澄清")

        # 日期校验（合法格式 + 非未来）。
        try:
            parsed_date = parse_iso_date(date_text, label=f"记录 {sid} 的抽检日期")
            if not date_not_future(parsed_date, as_of):
                issues.append(f"记录 {sid!r} 抽检日期 {date_text} 晚于基准日 {as_of.isoformat()}")
        except DateValidationError as exc:
            issues.append(str(exc))

        # 抽检人独立性（与数据生产者不重叠）。
        if normalize_label(reviewer) in {normalize_label(p) for p in data_producers}:
            issues.append(f"记录 {sid!r} 抽检人 {reviewer!r} 与数据生产者重叠")

        if is_correct:
            error_type = ""
            flag = FLAG_NOT_APPLICABLE
            machine = ""
        else:
            normalized = normalize_error_type(raw.get("error_type"))
            machine = classify_error(expected, actual, note)
            if normalized == UNCLASSIFIED:
                error_type = UNCLASSIFIED
                flag = FLAG_UNCLASSIFIED
            else:
                error_type = normalized
                flag = FLAG_CLASSIFIED
            if machine not in ERROR_TYPE_SET:
                issues.append(f"记录 {sid!r} 机器归类得到非法类型 {machine!r}")
        records.append(SpotCheckRecord(
            sample_id=sid,
            expected=expected,
            actual=actual,
            is_correct=is_correct,
            error_type=error_type,
            reviewer=reviewer,
            date=date_text,
            note=note,
            source_ref=source_ref,
            recomputed_correct=recomputed,
            machine_error_type=machine,
            classification_flag=flag,
        ))
    # 闭环：抽中名单必须逐条都有人工记录。
    missing = sorted(expected_set - seen)
    for sid in missing:
        issues.append(f"抽样名单中的 {sid!r} 缺少人工抽检记录（闭环未完成）")
    if len(records) != plan.sample_size:
        issues.append(
            f"人工记录数 {len(records)} 与抽中样本数 {plan.sample_size} 不一致")
    return records, issues


def compute_stratum_rates(records: Sequence[SpotCheckRecord],
                          id_to_stratum: Mapping[str, str]) -> list[StratumRate]:
    """按分层字段计算每层的错误分子、分母与点估计。"""
    groups: dict[str, list[SpotCheckRecord]] = {}
    for record in records:
        label = id_to_stratum.get(record.sample_id, "_default")
        groups.setdefault(label, []).append(record)
    out: list[StratumRate] = []
    for label in sorted(groups):
        rows = groups[label]
        numerator = sum(1 for r in rows if r.has_error)
        denominator = len(rows)
        out.append(StratumRate(
            stratum=label,
            numerator=numerator,
            denominator=denominator,
            point_estimate=(numerator / float(denominator)
                            if denominator else 0.0),
        ))
    return out


def check_stratum_consistency(overall: ErrorRateEstimate,
                              strata: Sequence[StratumRate]) -> dict[str, Any]:
    """分层分子/分母求和必须与整体一致（守恒），否则如实标记。"""
    num_sum = sum(s.numerator for s in strata)
    den_sum = sum(s.denominator for s in strata)
    return {
        "strata_numerator_sum": num_sum,
        "overall_numerator": overall.numerator,
        "strata_denominator_sum": den_sum,
        "overall_denominator": overall.denominator,
        "numerator_matches": num_sum == overall.numerator,
        "denominator_matches": den_sum == overall.denominator,
        "consistent": (num_sum == overall.numerator
                       and den_sum == overall.denominator),
    }


def check_sample_conservation(plan: SamplingPlan,
                              records: Sequence[SpotCheckRecord]) -> dict[str, Any]:
    """样本量与比例守恒：记录数=样本数，比例=样本数/总数，名单无重复。"""
    n_records = len(records)
    ids = [r.sample_id for r in records]
    unique = len(set(ids)) == n_records
    fraction_ok = (plan.population_size > 0
                   and abs(plan.realized_fraction
                           - plan.sample_size / float(plan.population_size)) < 1e-12)
    return {
        "population_size": plan.population_size,
        "sample_size": plan.sample_size,
        "record_count": n_records,
        "record_ids_unique": unique,
        "record_count_matches_sample": n_records == plan.sample_size,
        "realized_fraction": plan.realized_fraction,
        "fraction_is_sample_over_population": fraction_ok,
        "conserved": (unique and n_records == plan.sample_size
                      and fraction_ok and plan.fraction_is_consistent),
    }


def check_reviewer_independence(records: Sequence[SpotCheckRecord],
                                data_producers: Sequence[str]) -> dict[str, Any]:
    """抽检人独立性：非空、与数据生产者不重叠、至少一名独立抽检人。"""
    producers = {normalize_label(p) for p in data_producers}
    reviewers = sorted({r.reviewer for r in records if r.reviewer})
    overlap = sorted({r.reviewer for r in records
                      if normalize_label(r.reviewer) in producers})
    return {
        "reviewers": reviewers,
        "reviewer_count": len(reviewers),
        "data_producers": sorted(producers),
        "overlap": overlap,
        "no_overlap": not overlap,
        "all_records_have_reviewer": all(bool(r.reviewer) for r in records),
        "independent": (bool(reviewers) and not overlap
                        and all(bool(r.reviewer) for r in records)),
    }


def check_dates(records: Sequence[SpotCheckRecord], as_of: date) -> dict[str, Any]:
    """日期校验：全部合法、全部不晚于基准日。"""
    valid = 0
    future = 0
    distinct: set[str] = set()
    for record in records:
        try:
            parsed = parse_iso_date(record.date, label=f"记录 {record.sample_id} 日期")
            valid += 1
            distinct.add(record.date)
            if not date_not_future(parsed, as_of):
                future += 1
        except DateValidationError:
            future += 1
    return {
        "as_of_date": as_of.isoformat(),
        "valid_count": valid,
        "invalid_or_future_count": future,
        "distinct_dates": sorted(distinct),
        "all_valid": valid == len(records),
        "all_not_future": future == 0,
    }


def build_error_details(records: Sequence[SpotCheckRecord],
                        id_to_ref: Mapping[str, str]) -> list[dict[str, Any]]:
    """错误明细：逐条关联可追溯引用（页码/定位 + 内容哈希）。"""
    details: list[dict[str, Any]] = []
    for record in records:
        if not record.has_error:
            continue
        ref = record.source_ref or id_to_ref.get(record.sample_id, "")
        details.append({
            "sample_id": record.sample_id,
            "error_type": record.error_type,
            "classification_flag": record.classification_flag,
            "expected": record.expected,
            "actual": record.actual,
            "similarity": round_float(expected_actual_similarity(
                record.expected, record.actual)),
            "reviewer": record.reviewer,
            "date": record.date,
            "note": record.note,
            "source_ref": ref,
            "trace_reference": make_source_reference(record.sample_id, ref),
            "trace_sha256": sha256_of_text(f"{record.sample_id}|{ref}"),
        })
    return details


def analyze(data: Mapping[str, Any], config: Mapping[str, Any],
            provenance: Mapping[str, Any]) -> SpotCheckReport:
    """端到端分析：抽样 -> 记录装配 -> 归类 -> 错误率 -> 分层 -> 校验 -> 报告。"""
    population = data["population"]
    if not isinstance(population, list) or not population:
        raise RecordSchemaError("population 必须是非空列表")
    ids: list[str] = []
    for index, item in enumerate(population):
        if not isinstance(item, Mapping) or "id" not in item:
            raise RecordSchemaError(f"population 第 {index + 1} 条缺 id")
        ids.append(str(item["id"]))
    stratify_field = str(config["stratify_field"])
    id_to_ref = {str(it["id"]): str(it.get("source_ref", "")) for it in population}
    id_to_stratum = {
        str(it["id"]): normalize_label(it.get(stratify_field, "_default"))
        for it in population
    }

    plan = build_sampling_plan(
        population, ids,
        method=str(config["method"]),
        seed=int(config["seed"]),
        fraction=float(config["fraction"]),
        stratify_field=stratify_field,
        systematic_step=int(config["systematic_step"]),
        min_k=int(config["min_sample"]),
        max_k=int(config["max_sample"]),
    )
    # 同种子、同参数独立重建一次抽样名单，用于"可复算"校验。
    recomputed_plan = build_sampling_plan(
        population, ids,
        method=str(config["method"]),
        seed=int(config["seed"]),
        fraction=float(config["fraction"]),
        stratify_field=stratify_field,
        systematic_step=int(config["systematic_step"]),
        min_k=int(config["min_sample"]),
        max_k=int(config["max_sample"]),
    )
    as_of = parse_iso_date(config["as_of_date"], label="报告基准日 as_of_date")
    raw_records = data.get("spotcheck_records")
    if not isinstance(raw_records, list) or not raw_records:
        raise RecordSchemaError("spotcheck_records 必须是非空列表（人工抽检台账）")
    data_producers = [str(x) for x in data.get("data_producers", [])]
    records, issues = assemble_records(
        raw_records, plan, id_to_ref, data_producers, as_of)

    numerator = sum(1 for r in records if r.has_error)
    overall = compute_error_rate(
        numerator, len(records),
        confidence_level=float(config["confidence_level"]),
        ci_method=str(config["ci_method"]),
    )
    strata = compute_stratum_rates(records, id_to_stratum)

    counts: dict[str, int] = {code: 0 for code in ERROR_TYPES}
    for record in records:
        if record.has_error:
            counts[record.error_type] = counts.get(record.error_type, 0) + 1
    unclassified_count = sum(1 for r in records if r.is_unclassified)

    agreed = 0
    classifiable = 0
    for record in records:
        if record.has_error and record.classification_flag == FLAG_CLASSIFIED:
            classifiable += 1
            if record.machine_error_type == record.error_type:
                agreed += 1
    agreement = (agreed / float(classifiable)) if classifiable else 0.0

    conservation = check_sample_conservation(plan, records)
    conservation["stratum_consistency"] = check_stratum_consistency(overall, strata)
    conservation["sampling_recomputable"] = (
        recomputed_plan.sample_ids == plan.sample_ids)
    independence = check_reviewer_independence(records, data_producers)
    date_checks = check_dates(records, as_of)
    details = build_error_details(records, id_to_ref)

    # 把关键校验结论并入问题清单（如实披露，不隐藏）。
    if not conservation["conserved"]:
        issues.append("样本量/比例守恒校验未通过")
    if not conservation["sampling_recomputable"]:
        issues.append("抽样方案同种子复算不一致")
    if not conservation["stratum_consistency"]["consistent"]:
        issues.append("分层错误率与整体错误率守恒校验未通过")
    if not independence["independent"]:
        issues.append("抽检人独立性校验未通过")
    if not date_checks["all_valid"] or not date_checks["all_not_future"]:
        issues.append("日期校验未通过")
    if not verify_sample_no_duplicates(plan):
        issues.append("抽样名单存在重复或数量登记不一致")

    return SpotCheckReport(
        plan=plan,
        records=records,
        overall_rate=overall,
        stratum_rates=strata,
        error_type_counts=counts,
        unclassified_count=unclassified_count,
        classification_agreement=agreement,
        conservation=conservation,
        independence=independence,
        date_checks=date_checks,
        issues=list(issues),
        provenance=dict(provenance),
        # 错误明细单独挂到 provenance 之外，随结构化 JSON 一并落盘。
    )


# ===========================================================================
# 7. 输入装载（必需人工台账 + 可选上游 040）
# ===========================================================================


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载必需输入并纳入可选上游 040 的数据血缘；缺输入让框架阻塞。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, dict):
        raise RecordSchemaError(f"{INPUT_NAME} 顶层必须是对象")
    if data.get("synthetic") is not True:
        raise RecordSchemaError("自检材料必须显式标注 synthetic=true")
    if str(data.get("notice", "")) != SELFTEST_NOTICE:
        raise RecordSchemaError("自检材料缺标准 SYNTHETIC 声明")

    upstream_view = ctx.upstream(UPSTREAM_NUM, optional=True)
    upstream_available = upstream_view is not None
    upstream_files = 0
    if upstream_view is not None:
        try:
            upstream_files = len(upstream_view.files())
        except MissingInputError:
            upstream_files = 0

    config = {
        "method": str(data.get("method",
                               ctx.config_value("spotcheck_method", DEFAULT_METHOD))),
        "seed": int(data.get("seed", ctx.config_value("seed", DEFAULT_SEED))),
        "fraction": float(data.get(
            "sample_fraction",
            ctx.config_value("spotcheck_fraction", DEFAULT_FRACTION))),
        "stratify_field": str(data.get(
            "stratify_field",
            ctx.config_value("spotcheck_stratify_field", DEFAULT_STRATIFY_FIELD))),
        "systematic_step": int(data.get(
            "systematic_step",
            ctx.config_value("spotcheck_systematic_step", DEFAULT_SYSTEMATIC_STEP))),
        "confidence_level": float(data.get(
            "confidence_level",
            ctx.config_value("spotcheck_confidence", DEFAULT_CONFIDENCE_LEVEL))),
        "ci_method": str(data.get(
            "ci_method", ctx.config_value("spotcheck_ci_method", DEFAULT_CI_METHOD))),
        "min_sample": int(ctx.config_value("spotcheck_min_sample",
                                           DEFAULT_MIN_SAMPLE)),
        "max_sample": int(ctx.config_value("spotcheck_max_sample",
                                           DEFAULT_MAX_SAMPLE)),
        "as_of_date": str(data.get("as_of_date", "2026-11-15")),
    }
    if config["method"] not in SAMPLING_METHOD_SET:
        raise SamplingError(f"非法抽样方法: {config['method']!r}")
    if config["ci_method"] not in CI_METHOD_SET:
        raise SpotCheckError(f"非法置信区间方法: {config['ci_method']!r}")

    origins = [o for o in ctx.data_origins]
    input_sha = ""
    for origin in origins:
        if origin.get("name") == INPUT_NAME:
            input_sha = str(origin.get("sha256", ""))
            break
    provenance = {
        "input_name": INPUT_NAME,
        "input_sha256": input_sha,
        "origin_labels": sorted({str(o.get("origin", "")) for o in origins}),
        "upstream_040_available": upstream_available,
        "upstream_040_files": upstream_files,
        "data_origins": origins,
    }
    return data, {"config": config, "provenance": provenance}


# ===========================================================================
# 8. 多格式渲染
# ===========================================================================


def render_markdown(report: SpotCheckReport, acceptance_text: str) -> str:
    """主产物 041_spotcheck.md：把方法/参数/分类/错误率/明细/校验成文。"""
    plan = report.plan
    rate = report.overall_rate
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} {SLUG} · 人工抽检报告")
    lines.append("")
    lines.append("> 本报告由研究者录入的人工抽检台账经确定性复算生成。"
                 "抽样名单、错误分类、错误率与置信区间全部可复算；"
                 "程序不替研究者判定期望值，也不冒充人工签字。")
    lines.append("")

    # 1. 抽样方法与参数登记
    lines.append(f"## 1. {SECTION_SAMPLING}")
    lines.append("")
    lines.append(f"- 抽样方法：`{plan.method}`")
    lines.append(f"- 固定种子（seed）：`{plan.seed}`")
    lines.append(f"- 分层字段（stratify_field）：`{plan.stratify_field}`")
    lines.append(f"- 系统抽样步长（systematic_step）：`{plan.systematic_step}`")
    lines.append(f"- 总体记录数：`{plan.population_size}`")
    lines.append(f"- 抽中样本数：`{plan.sample_size}`")
    lines.append(f"- 目标抽样比例：`{plan.target_fraction:.6f}`")
    lines.append(
        f"- **实际抽样比例 = 样本数 / 总数 = "
        f"{plan.sample_size} / {plan.population_size} = "
        f"{plan.realized_fraction:.6f}**")
    lines.append(f"- 分层覆盖率（coverage）：`{plan.coverage:.6f}`"
                 f"（抽中层数 {plan.strata_covered} / 总层数 {plan.strata_total}）")
    lines.append(f"- 方法说明：{plan.method_text}")
    lines.append(f"- 抽中样本 ID：{', '.join(plan.sample_ids)}")
    lines.append("")

    # 2. 错误类型分类体系与归类结果
    lines.append(f"## 2. {SECTION_TAXONOMY}")
    lines.append("")
    taxonomy_rows = [
        [d.code, d.label, d.description, "、".join(d.keywords) or "—"]
        for d in default_error_type_definitions()
    ]
    lines.append(io.markdown_table(
        ["类型码", "名称", "归类规则说明", "归类关键词"], taxonomy_rows))
    lines.append("")
    count_rows = [[code, str(report.error_type_counts.get(code, 0))]
                  for code in ERROR_TYPES]
    lines.append(io.markdown_table(["错误类型", "计数"], count_rows))
    lines.append("")
    lines.append(f"- 未归类显式标记数：`{report.unclassified_count}`")
    lines.append(f"- 机器建议类型与人工录入类型一致率："
                 f"`{report.classification_agreement:.4f}`"
                 "（仅供参考，不覆盖人工判定）")
    lines.append("")

    # 3. 错误率透明
    lines.append(f"## 3. {SECTION_RATE}")
    lines.append("")
    lines.append(f"- 分子（错误样本数）：`{rate.numerator}`")
    lines.append(f"- 分母（抽检样本数）：`{rate.denominator}`")
    lines.append(f"- 点估计（错误率）= 分子/分母 = "
                 f"{rate.numerator}/{rate.denominator} = "
                 f"`{rate.point_estimate:.6f}`")
    lines.append(f"- 置信水平：`{rate.confidence_level:.4f}`")
    lines.append(f"- 临界值 z = Φ⁻¹(1-(1-cl)/2) = `{rate.z_critical:.6f}`"
                 "（本文件自实现 normal_ppf）")
    lines.append(f"- 置信区间方法：`{rate.ci_method}`")
    lines.append(f"- 置信区间：[`{rate.ci_lower:.6f}`, `{rate.ci_upper:.6f}`]")
    lines.append("- 说明：Wilson 区间在小样本或极端比例下仍保持在 [0,1]；"
                 "正态近似（Wald）区间作为对照，方法可由配置切换。")
    lines.append("")

    # 4. 分层错误率与一致性
    lines.append(f"## 4. {SECTION_STRATA}")
    lines.append("")
    strata_rows = [
        [s.stratum, s.numerator, s.denominator, f"{s.point_estimate:.6f}"]
        for s in report.stratum_rates
    ]
    lines.append(io.markdown_table(
        ["分层", "错误数", "样本数", "分层错误率"], strata_rows))
    lines.append("")
    cons = report.conservation.get("stratum_consistency", {})
    lines.append(f"- 分层分子求和 = `{cons.get('strata_numerator_sum', 0)}`，"
                 f"整体分子 = `{cons.get('overall_numerator', 0)}`")
    lines.append(f"- 分层分母求和 = `{cons.get('strata_denominator_sum', 0)}`，"
                 f"整体分母 = `{cons.get('overall_denominator', 0)}`")
    lines.append(f"- 一致性结论：`{'守恒' if cons.get('consistent') else '不守恒'}`")
    lines.append("")

    # 5. 抽检记录明细
    lines.append(f"## 5. {SECTION_RECORDS}")
    lines.append("")
    record_rows = [
        [r.sample_id, r.expected, r.actual,
         "是" if r.is_correct else "否",
         r.error_type or "—", r.classification_flag,
         r.reviewer, r.date, r.source_ref]
        for r in report.records
    ]
    lines.append(io.markdown_table(
        ["样本ID", "期望", "实际", "正确", "错误类型", "归类标记",
         "抽检人", "日期", "来源引用"], record_rows))
    lines.append("")

    # 6. 错误明细与可追溯引用
    lines.append(f"## 6. {SECTION_ERRORS}")
    lines.append("")
    details = build_error_details(report.records, {})
    if details:
        detail_rows = [
            [d["sample_id"], d["error_type"], d["expected"], d["actual"],
             f"{d['similarity']:.4f}", d["reviewer"], d["trace_reference"]]
            for d in details
        ]
        lines.append(io.markdown_table(
            ["样本ID", "错误类型", "期望", "实际", "字面相似度",
             "抽检人", "可追溯引用"], detail_rows))
    else:
        lines.append("本次抽检未记录错误样本。")
    lines.append("")

    # 7. 闭环校验
    lines.append(f"## 7. {SECTION_VALIDATION}")
    lines.append("")
    cons2 = report.conservation
    ind = report.independence
    dc = report.date_checks
    validation_rows = [
        ["样本量/比例守恒", cons2.get("conserved", False),
         f"记录数={cons2.get('record_count', 0)}, "
         f"样本数={cons2.get('sample_size', 0)}"],
        ["抽样名单无重复", plan.sample_ids_unique,
         f"去重后={len(set(plan.sample_ids))}/{plan.sample_size}"],
        ["抽检人独立性", ind.get("independent", False),
         f"抽检人={ind.get('reviewers', [])}, 重叠={ind.get('overlap', [])}"],
        ["日期合法", dc.get("all_valid", False),
         f"合法={dc.get('valid_count', 0)}/{len(report.records)}"],
        ["日期非未来", dc.get("all_not_future", False),
         f"基准日={dc.get('as_of_date', '')}"],
        ["问题清单为空", len(report.issues) == 0,
         f"问题数={len(report.issues)}"],
    ]
    lines.append(io.markdown_table(["校验项", "通过", "依据"],
                                   [[a, "是" if b else "否", c]
                                    for a, b, c in validation_rows]))
    lines.append("")
    if report.issues:
        for issue in report.issues:
            lines.append(f"- 待澄清：{issue}")
        lines.append("")

    # 8. 数据来源与验收回写
    lines.append(f"## 8. {SECTION_PROVENANCE}")
    lines.append("")
    prov = report.provenance
    lines.append(f"- 输入材料：`{prov.get('input_name', INPUT_NAME)}`")
    lines.append(f"- 输入 SHA-256：`{prov.get('input_sha256', '')}`")
    lines.append(f"- 上游 040 可用性：`{prov.get('upstream_040_available', False)}`"
                 f"（文件数 {prov.get('upstream_040_files', 0)}）")
    lines.append(f"- 数据血缘来源：{', '.join(prov.get('origin_labels', []))}")
    lines.append("")
    lines.append(f"- 原始验收标准：{acceptance_text}")
    lines.append(f"- 步骤规格职责：{spec_of(STEP_NUM).duty}")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_json_payload(report: SpotCheckReport) -> dict[str, Any]:
    """结构化 JSON 载体（含报告全文 + 分类体系 + 错误明细）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "report": report.to_dict(),
        "taxonomy": [d.to_dict() for d in default_error_type_definitions()],
        "error_details": build_error_details(report.records, {}),
    }


def render_record_rows(records: Sequence[SpotCheckRecord]) -> list[dict[str, Any]]:
    """抽检记录明细 CSV 行。"""
    return [
        {
            "sample_id": r.sample_id,
            "expected": r.expected,
            "actual": r.actual,
            "is_correct": int(r.is_correct),
            "recomputed_correct": int(r.recomputed_correct),
            "error_type": r.error_type,
            "classification_flag": r.classification_flag,
            "machine_error_type": r.machine_error_type,
            "reviewer": r.reviewer,
            "date": r.date,
            "note": r.note,
            "source_ref": r.source_ref,
        }
        for r in records
    ]


def render_jsonl_records(records: Sequence[SpotCheckRecord]) -> list[dict[str, Any]]:
    """抽检记录 JSONL（每行一个对象，字段齐全可解析）。"""
    return [r.to_dict() for r in records]


def render_error_detail_rows(report: SpotCheckReport) -> list[dict[str, Any]]:
    """错误明细 CSV 行（含可追溯引用与内容哈希）。"""
    return build_error_details(report.records, {})


def render_plan_payload(plan: SamplingPlan) -> dict[str, Any]:
    """抽样方案独立成文（种子/分层字段/步长/覆盖率/比例）。"""
    return {
        "step": STEP_NUM,
        "artifact": ARTIFACT_PLAN_JSON,
        "plan": plan.to_dict(),
        "recomputed_fraction": plan.recomputed_fraction,
        "fraction_is_consistent": plan.fraction_is_consistent,
        "sample_ids_unique": plan.sample_ids_unique,
    }


def render_ci_payload(report: SpotCheckReport) -> dict[str, Any]:
    """置信区间透明文件：Wilson 与正态近似两种结果并列，便于复核。"""
    rate = report.overall_rate
    wilson = compute_error_rate(rate.numerator, rate.denominator,
                                confidence_level=rate.confidence_level,
                                ci_method=CI_WILSON)
    wald = compute_error_rate(rate.numerator, rate.denominator,
                              confidence_level=rate.confidence_level,
                              ci_method=CI_NORMAL)
    return {
        "step": STEP_NUM,
        "numerator": rate.numerator,
        "denominator": rate.denominator,
        "point_estimate": rate.point_estimate,
        "confidence_level": rate.confidence_level,
        "z_critical": rate.z_critical,
        "selected_method": rate.ci_method,
        "methods": {
            CI_WILSON: wilson.to_dict(),
            CI_NORMAL: wald.to_dict(),
        },
        "stratum_rates": [s.to_dict() for s in report.stratum_rates],
        "stratum_consistency": report.conservation.get("stratum_consistency", {}),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录。"""
    passed = sum(1 for c in cases if c.get("passed"))
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": passed,
        "all_passed": passed == len(cases),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(report: SpotCheckReport,
                                checks: Sequence[Check]) -> dict[str, Any]:
    """核验记录：把验收断言与报告关键数值一并落盘。"""
    return {
        "step": STEP_NUM,
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c.passed),
        "checks": [c.as_dict() for c in checks],
        "key_numbers": {
            "population_size": report.plan.population_size,
            "sample_size": report.plan.sample_size,
            "realized_fraction": report.plan.realized_fraction,
            "numerator": report.overall_rate.numerator,
            "denominator": report.overall_rate.denominator,
            "point_estimate": report.overall_rate.point_estimate,
            "ci_lower": report.overall_rate.ci_lower,
            "ci_upper": report.overall_rate.ci_upper,
            "unclassified_count": report.unclassified_count,
            "issue_count": len(report.issues),
        },
    }


# ===========================================================================
# 9. 内嵌确定性自测（不依赖外部文件/网络）
# ===========================================================================


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；浮点可给容差，否则精确相等。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    elif isinstance(actual, float) or isinstance(expected, float):
        passed = abs(float(actual) - float(expected)) <= 1.0e-9
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(name: str, fn: Callable[[], Any], exc: type) -> dict[str, Any]:
    """断言调用抛出指定异常类型。"""
    hit = False
    try:
        fn()
    except exc:
        hit = True
    except Exception:
        hit = False
    return {"name": name, "passed": hit, "actual": hit, "expected": True}


def _roundtrip(cls: Any, obj: Any) -> dict[str, Any]:
    """辅助：to_dict -> json 往返 -> from_dict -> to_dict 应完全一致。"""
    first = obj.to_dict()
    restored = cls.from_dict(json.loads(json.dumps(first, ensure_ascii=False)))
    second = restored.to_dict()
    return first, second


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("methods_enum_size", len(SAMPLING_METHODS), 3))
    cases.append(_case("error_types_include_unclassified",
                       UNCLASSIFIED in ERROR_TYPE_SET, True))
    cases.append(_case("ci_methods_enum", set(CI_METHODS),
                       {CI_WILSON, CI_NORMAL}))

    # --- Lanczos log-gamma 与不完全 gamma（独立参考值） ---
    cases.append(_case("log_gamma_5", _lanczos_log_gamma(5.0),
                       math.log(24.0), tolerance=1e-9))
    cases.append(_case("log_gamma_1", _lanczos_log_gamma(1.0),
                       0.0, tolerance=1e-9))
    cases.append(_case("gamma_p_half_0", regularized_gamma_p(0.5, 0.0), 0.0))
    cases.append(_case("gamma_q_half_0", regularized_gamma_q(0.5, 0.0), 1.0))

    # --- erf/erfc 与标准库 math.erf 独立交叉验证 ---
    cases.append(_case("erf_1_ref", erf(1.0), math.erf(1.0), tolerance=1e-9))
    cases.append(_case("erf_1_3_ref", erf(1.3), math.erf(1.3), tolerance=1e-9))
    cases.append(_case("erf_neg_odd", erf(-0.7), -erf(0.7), tolerance=1e-12))
    cases.append(_case("erfc_complement", erfc(0.9), 1.0 - math.erf(0.9),
                       tolerance=1e-9))

    # --- 正态 CDF / SF / PPF 已知参考值 ---
    cases.append(_case("normal_cdf_0", normal_cdf(0.0), 0.5, tolerance=1e-12))
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96),
                       0.9750021, tolerance=1e-6))
    cases.append(_case("normal_cdf_neg_1_96", normal_cdf(-1.96),
                       0.0249979, tolerance=1e-6))
    cases.append(_case("normal_sf_1_96", normal_sf(1.96),
                       1.0 - 0.9750021, tolerance=1e-6))
    cases.append(_case("normal_cdf_math_ref", normal_cdf(0.8),
                       0.5 * (1.0 + math.erf(0.8 / SQRT2)), tolerance=1e-9))
    cases.append(_case("normal_pdf_0", normal_pdf(0.0),
                       1.0 / SQRT2PI, tolerance=1e-12))
    cases.append(_case("normal_ppf_0_975", normal_ppf(0.975),
                       1.959963984540054, tolerance=1e-6))
    cases.append(_case("normal_ppf_0_5", normal_ppf(0.5), 0.0, tolerance=1e-9))
    cases.append(_case("normal_ppf_roundtrip", normal_cdf(normal_ppf(0.3)),
                       0.3, tolerance=1e-9))
    cases.append(_case("ppf_bisect_matches", normal_ppf_bisect(0.975),
                       normal_ppf(0.975), tolerance=1e-5))
    cases.append(_case("z_critical_95", z_critical_value(0.95),
                       1.959963984540054, tolerance=1e-6))
    cases.append(_raises("ppf_out_of_range", lambda: normal_ppf(1.5),
                         SpotCheckError))

    # --- Wilson / Wald 置信区间 ---
    w_lo, w_hi = wilson_interval(5, 20, z_critical_value(0.95))
    n_lo, n_hi = normal_approx_interval(5, 20, z_critical_value(0.95))
    cases.append(_case("wilson_lower_known", w_lo, 0.1119, tolerance=2e-3))
    cases.append(_case("wilson_upper_known", w_hi, 0.4687, tolerance=2e-3))
    cases.append(_case("wald_lower_known", n_lo, 0.0602, tolerance=2e-3))
    cases.append(_case("wald_upper_known", n_hi, 0.4398, tolerance=2e-3))
    cases.append(_case("wilson_bounded", 0.0 <= w_lo <= w_hi <= 1.0, True))
    cases.append(_case("wilson_extreme_zero", wilson_interval(0, 10,
                       z_critical_value(0.95))[0], 0.0, tolerance=1e-12))
    est = compute_error_rate(4, 16, confidence_level=0.95, ci_method=CI_WILSON)
    cases.append(_case("error_rate_point", est.point_estimate, 0.25))
    cases.append(_case("error_rate_in_interval", est.interval_contains_point, True))
    cases.append(_case("error_rate_bounded", est.interval_is_bounded, True))
    est_wald = compute_error_rate(4, 16, ci_method=CI_NORMAL)
    cases.append(_case("wald_differs_from_wilson",
                       est_wald.ci_lower != est.ci_lower, True))
    cases.append(_raises("error_rate_bad_denominator",
                         lambda: compute_error_rate(1, 0), SpotCheckError))

    # --- 文本规范化、编辑距离、引用哈希 ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalize_comma", normalize_text("1,234.5"), "1234.5"))
    cases.append(_case("punct_strip_equal",
                       punctuation_stripped("A-1") == punctuation_stripped("a 1"),
                       True))
    cases.append(_case("sha256_stable", sha256_of_text("abc"),
                       hashlib.sha256(b"abc").hexdigest()))
    cases.append(_case("dedupe_order",
                       dedupe_preserve_order(["b", "a", "b", "c"]),
                       ["b", "a", "c"]))
    cases.append(_case("parse_bool_yes", parse_bool("yes"), True))
    cases.append(_case("parse_bool_no", parse_bool("否"), False))
    cases.append(_raises("parse_bool_bad", lambda: parse_bool("maybe"),
                         RecordSchemaError))

    # --- 日期解析 ---
    cases.append(_case("date_valid", parse_iso_date("2026-11-10").isoformat(),
                       "2026-11-10"))
    cases.append(_case("date_not_future_true",
                       date_not_future(date(2026, 11, 10), date(2026, 11, 15)),
                       True))
    cases.append(_case("date_not_future_false",
                       date_not_future(date(2026, 11, 16), date(2026, 11, 15)),
                       False))
    cases.append(_raises("date_bad_calendar",
                         lambda: parse_iso_date("2025-13-40"),
                         DateValidationError))
    cases.append(_raises("date_bad_format",
                         lambda: parse_iso_date("2025/11/10"),
                         DateValidationError))

    # --- 错误归类规则 ---
    cases.append(_case("classify_missing", classify_error("5", "", ""),
                       "missing_field"))
    cases.append(_case("classify_unit", classify_error("5 mg", "5 kg", ""),
                       "unit_error"))
    cases.append(_case("classify_format", classify_error("A-1", "a 1", ""),
                       "format_error"))
    cases.append(_case("classify_duplicate", classify_error("5", "7", "重复抽取"),
                       "duplication"))
    cases.append(_case("classify_hallucination",
                       classify_error("x", "y", "原文不存在该值"),
                       "extraction_hallucination"))
    cases.append(_case("classify_value_mismatch",
                       classify_error("12.3", "45.6", "数值抄错"),
                       "value_mismatch"))
    cases.append(_case("normalize_error_type_unknown",
                       normalize_error_type("some_unknown"), UNCLASSIFIED))
    cases.append(_case("normalize_error_type_blank",
                       normalize_error_type(""), UNCLASSIFIED))
    cases.append(_case("normalize_error_type_valid",
                       normalize_error_type("unit_error"), "unit_error"))
    cases.append(_case("taxonomy_size", len(default_error_type_definitions()),
                       len(ERROR_TYPES)))

    # --- 三种确定性抽样：可复算、无重复、比例正确 ---
    items = [
        {"id": f"P{i:03d}", "batch": f"B{i % 4}", "source_ref": f"doc{i}:p{i}"}
        for i in range(24)
    ]
    ids = [it["id"] for it in items]
    p1 = build_sampling_plan(items, ids, method=METHOD_SIMPLE, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    p2 = build_sampling_plan(items, ids, method=METHOD_SIMPLE, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    cases.append(_case("simple_deterministic", p1.sample_ids, p2.sample_ids))
    cases.append(_case("simple_no_duplicates", p1.sample_ids_unique, True))
    cases.append(_case("simple_size", p1.sample_size, 6))
    cases.append(_case("simple_fraction", p1.recomputed_fraction, 6 / 24.0))

    p3 = build_sampling_plan(items, ids, method=METHOD_STRATIFIED, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    p4 = build_sampling_plan(items, ids, method=METHOD_STRATIFIED, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    cases.append(_case("stratified_deterministic", p3.sample_ids, p4.sample_ids))
    cases.append(_case("stratified_no_duplicates", p3.sample_ids_unique, True))
    cases.append(_case("stratified_all_strata_covered",
                       p3.strata_covered == p3.strata_total, True))
    cases.append(_case("stratified_fraction_consistent",
                       p3.fraction_is_consistent, True))

    p5 = build_sampling_plan(items, ids, method=METHOD_SYSTEMATIC, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    p6 = build_sampling_plan(items, ids, method=METHOD_SYSTEMATIC, seed=123,
                             fraction=0.25, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200)
    cases.append(_case("systematic_deterministic", p5.sample_ids, p6.sample_ids))
    cases.append(_case("systematic_no_duplicates", p5.sample_ids_unique, True))
    cases.append(_case("systematic_step_gap",
                       ids.index(p5.sample_ids[1]) - ids.index(p5.sample_ids[0]),
                       4))
    cases.append(_raises("sample_bad_fraction",
                         lambda: build_sampling_plan(
                             items, ids, method=METHOD_SIMPLE, seed=1,
                             fraction=1.5, stratify_field="batch",
                             systematic_step=4, min_k=3, max_k=200),
                         SamplingError))
    cases.append(_case("compute_sample_size_clip",
                       compute_sample_size(24, 0.25, 3, 200), 6))
    cases.append(_case("allocate_strata_sum",
                       sum(_allocate_strata(["a", "b"], {"a": 6, "b": 6}, 6).values()),
                       6))

    # --- 分层错误率与整体守恒 ---
    strata = compute_stratum_rates(
        [SpotCheckRecord("x", "1", "1", True, "", "r", "2026-11-10", "", "d1"),
         SpotCheckRecord("y", "1", "2", False, "value_mismatch", "r",
                         "2026-11-10", "", "d1")],
        {"x": "B0", "y": "B0"})
    consistency = check_stratum_consistency(
        compute_error_rate(1, 2, ci_method=CI_WILSON), strata)
    cases.append(_case("stratum_num_sum",
                       consistency["strata_numerator_sum"], 1))
    cases.append(_case("stratum_den_sum",
                       consistency["strata_denominator_sum"], 2))
    cases.append(_case("stratum_consistent", consistency["consistent"], True))

    # --- 独立性与日期校验 ---
    recs_ind = [
        SpotCheckRecord("x", "1", "1", True, "", "reviewer_li",
                        "2026-11-10", "", "d1"),
        SpotCheckRecord("y", "1", "2", False, "value_mismatch", "reviewer_wang",
                        "2026-11-11", "", "d1"),
    ]
    ind = check_reviewer_independence(recs_ind, ["extractor_bot"])
    cases.append(_case("independence_no_overlap", ind["no_overlap"], True))
    cases.append(_case("independence_two_reviewers", ind["reviewer_count"], 2))
    bad_ind = check_reviewer_independence(recs_ind, ["reviewer_li"])
    cases.append(_case("independence_overlap_detected",
                       bad_ind["no_overlap"], False))
    dc = check_dates(recs_ind, date(2026, 11, 15))
    cases.append(_case("dates_all_valid", dc["all_valid"], True))
    cases.append(_case("dates_all_not_future", dc["all_not_future"], True))

    # --- dataclass JSON 往返一致 ---
    d1, d2 = _roundtrip(ErrorTypeDefinition,
                        ErrorTypeDefinition("unit_error", "单位错误", "说明",
                                            ["单位"]))
    cases.append(_case("roundtrip_taxonomy", d1, d2))
    plan = build_sampling_plan(items, ids, method=METHOD_STRATIFIED, seed=7,
                               fraction=0.25, stratify_field="batch",
                               systematic_step=4, min_k=3, max_k=200)
    r1, r2 = _roundtrip(SamplingPlan, plan)
    cases.append(_case("roundtrip_plan", r1, r2))
    record = SpotCheckRecord("P001", "12.3", "45.6", False,
                             "value_mismatch", "reviewer_li", "2026-11-10",
                             "数值抄错", "doc1:p3", False,
                             "value_mismatch", FLAG_CLASSIFIED)
    q1, q2 = _roundtrip(SpotCheckRecord, record)
    cases.append(_case("roundtrip_record", q1, q2))
    rate = compute_error_rate(3, 8, ci_method=CI_WILSON)
    e1, e2 = _roundtrip(ErrorRateEstimate, rate)
    cases.append(_case("roundtrip_rate", e1, e2))
    s1, s2 = _roundtrip(StratumRate, StratumRate("B0", 1, 3, 1 / 3))
    cases.append(_case("roundtrip_stratum", s1, s2))
    report = SpotCheckReport(
        plan=plan, records=[record], overall_rate=rate,
        stratum_rates=[StratumRate("B0", 1, 1, 1.0)],
        error_type_counts={"value_mismatch": 1}, unclassified_count=0,
        classification_agreement=1.0,
        conservation={"conserved": True}, independence={"independent": True},
        date_checks={"all_valid": True}, issues=[], provenance={"input": "x"})
    b1, b2 = _roundtrip(SpotCheckReport, report)
    cases.append(_case("roundtrip_report", b1, b2))

    # --- 守恒校验与错误明细 ---
    cons = check_sample_conservation(plan, [record] * 0 + [
        SpotCheckRecord(sid, "1", "1", True, "", "r", "2026-11-10", "", "d")
        for sid in plan.sample_ids])
    cases.append(_case("conservation_record_count",
                       cons["record_count_matches_sample"], True))
    cases.append(_case("conservation_fraction",
                       cons["fraction_is_sample_over_population"], True))
    details = build_error_details([record], {"P001": "doc1:p3"})
    cases.append(_case("error_detail_count", len(details), 1))
    cases.append(_case("error_detail_has_trace",
                       "sha256:" in details[0]["trace_reference"], True))
    cases.append(_case("error_detail_hash_stable",
                       details[0]["trace_sha256"],
                       sha256_of_text("P001|doc1:p3")))
    cases.append(_case("unclassified_flag_record",
                       record.is_unclassified, False))

    # --- 报告渲染成文（关键片段出现） ---
    small_report = SpotCheckReport(
        plan=plan, records=[], overall_rate=rate, stratum_rates=[],
        error_type_counts={}, unclassified_count=0,
        conservation={"stratum_consistency": consistency},
        independence=ind, date_checks=dc, issues=[], provenance={})
    md = render_markdown(small_report, spec_of(STEP_NUM).acceptance)
    cases.append(_case("render_has_sampling_section",
                       SECTION_SAMPLING in md, True))
    cases.append(_case("render_has_rate_section", SECTION_RATE in md, True))
    cases.append(_case("render_states_fraction_formula",
                       "样本数 / 总数" in md, True))
    cases.append(_case("render_has_acceptance",
                       "错误率透明" in md, True))
    return cases


# ===========================================================================
# 10. Step 实现
# ===========================================================================


class Step041(Step):
    SPEC_NUM = 41
    requires_human = True
    description = ("人工抽检结构化结果：确定性抽样（简单随机/分层/系统）成文与参数登记，"
                   "错误类型枚举归类（未归类显式标记），错误率透明计算（分子/分母/"
                   "点估计 + Wilson 或正态近似置信区间），并校验分层一致性、"
                   "样本量与比例守恒、抽检人独立性与日期；人工判定不由程序代做。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.report: SpotCheckReport | None = None
        self.config: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.acceptance_text: str = spec_of(STEP_NUM).acceptance

    def _load(self) -> None:
        self.ctx.event("load_input", name=INPUT_NAME, upstream=UPSTREAM_NUM)
        data, bundle = load_input(self.ctx)
        self.config = bundle["config"]
        self.report = analyze(data, self.config, bundle["provenance"])

    def _compute(self) -> None:
        self.selftest_results = list(self_test())

    def _write(self) -> list[Path]:
        report = self.report
        if report is None:
            raise ReportRenderError("报告未生成，拒绝渲染空产物")
        store = self.store
        written: list[Path] = []
        md_text = render_markdown(report, self.acceptance_text)
        written.append(store.write_text(ARTIFACT_MD, md_text))
        written.append(store.write_json(ARTIFACT_JSON,
                                        render_json_payload(report)))
        written.append(store.write_csv(
            ARTIFACT_RECORDS_CSV, render_record_rows(report.records),
            fieldnames=["sample_id", "expected", "actual", "is_correct",
                        "recomputed_correct", "error_type",
                        "classification_flag", "machine_error_type",
                        "reviewer", "date", "note", "source_ref"]))
        written.append(store.write_jsonl(
            ARTIFACT_RECORDS_JSONL, render_jsonl_records(report.records)))
        written.append(store.write_csv(
            ARTIFACT_ERROR_CSV, render_error_detail_rows(report),
            fieldnames=["sample_id", "error_type", "classification_flag",
                        "expected", "actual", "similarity", "reviewer",
                        "date", "note", "source_ref", "trace_reference",
                        "trace_sha256"]))
        written.append(store.write_json(ARTIFACT_PLAN_JSON,
                                        render_plan_payload(report.plan)))
        written.append(store.write_json(ARTIFACT_CI_JSON,
                                        render_ci_payload(report)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        return written

    def run(self) -> StepResult:
        self._load()
        self._compute()
        written = self._write()
        report = self.report
        assert report is not None
        checks = list(self._checks())
        self.store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(report, checks))
        all_written = [str(p.relative_to(self.store.base)).replace("\\", "/")
                       for p in written] + [ARTIFACT_VERIFICATION]
        return self.ctx.result(
            artifacts=all_written,
            metrics={
                "method": report.plan.method,
                "seed": report.plan.seed,
                "n_population": report.plan.population_size,
                "n_sample": report.plan.sample_size,
                "realized_fraction": report.plan.realized_fraction,
                "n_errors": report.overall_rate.numerator,
                "error_rate": report.overall_rate.point_estimate,
                "ci_method": report.overall_rate.ci_method,
                "ci_lower": report.overall_rate.ci_lower,
                "ci_upper": report.overall_rate.ci_upper,
                "n_unclassified": report.unclassified_count,
                "classification_agreement": report.classification_agreement,
                "n_issues": len(report.issues),
                "upstream_040_available": report.provenance.get(
                    "upstream_040_available", False),
                "upstream_040_files": report.provenance.get(
                    "upstream_040_files", 0),
                "self_test_passed": sum(
                    1 for c in self.selftest_results if c["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("人工抽检：抽样名单与错误率可复算；错误归类含显式未归类标记；"
                  "人工判定与签字不在本程序内完成。"),
        )

    def _checks(self, md_text: str | None = None) -> list[Check]:
        """≥10 条基于产物内容/真实复算的验收断言。"""
        report = self.report
        checks: list[Check] = []
        if report is None:
            return [Check("report_loaded", False, "报告未装载", ARTIFACT_JSON)]
        plan = report.plan
        rate = report.overall_rate

        # 1. 抽样方法成文且合法
        checks.append(Check(
            "sampling_method_recorded",
            plan.method in SAMPLING_METHOD_SET and len(plan.method_text) > 0,
            f"方法={plan.method}，说明长度={len(plan.method_text)}",
            ARTIFACT_PLAN_JSON))

        # 2. 参数登记齐全（种子/分层字段/步长/覆盖率）
        params_ok = (isinstance(plan.seed, int)
                     and bool(plan.stratify_field)
                     and isinstance(plan.systematic_step, int)
                     and 0.0 <= plan.coverage <= 1.0)
        checks.append(Check(
            "sampling_parameters_registered", params_ok,
            f"seed={plan.seed}, 分层字段={plan.stratify_field}, "
            f"步长={plan.systematic_step}, 覆盖率={plan.coverage:.4f}",
            ARTIFACT_PLAN_JSON))

        # 3. 抽样比例 = 样本数/总数 且显式写出
        fraction_ok = (plan.fraction_is_consistent
                       and plan.sample_size > 0
                       and plan.population_size > 0)
        checks.append(Check(
            "sampling_fraction_is_sample_over_population", fraction_ok,
            f"样本数/总数 = {plan.sample_size}/{plan.population_size} "
            f"= {plan.realized_fraction:.6f}", ARTIFACT_PLAN_JSON))

        # 4. 样本无重复
        no_dup = verify_sample_no_duplicates(plan)
        checks.append(Check(
            "sample_no_duplicates", no_dup,
            f"去重后 {len(set(plan.sample_ids))}/{plan.sample_size}",
            ARTIFACT_PLAN_JSON))

        # 4b. 抽样方案可复算：同种子与参数重建名单逐项一致
        checks.append(Check(
            "sampling_recomputable",
            bool(report.conservation.get("sampling_recomputable", False)),
            "固定种子+参数重建的抽样名单与登记名单一致",
            ARTIFACT_PLAN_JSON))

        # 5. 错误类型可归类（枚举齐全，每条错误都有归类标记）
        categorized = all(
            (r.error_type in ERROR_TYPE_SET
             and r.classification_flag in (FLAG_CLASSIFIED, FLAG_UNCLASSIFIED))
            for r in report.records if r.has_error)
        checks.append(Check(
            "error_types_categorized", bool(report.records) and categorized,
            f"错误记录 {report.n_errors} 条，全部具备合法归类标记",
            ARTIFACT_JSON))

        # 6. 未归类显式标记（计数与逐条标记一致）
        unclassified_flagged = sum(
            1 for r in report.records if r.is_unclassified)
        checks.append(Check(
            "unclassified_explicitly_flagged",
            unclassified_flagged == report.unclassified_count
            and report.error_type_counts.get(UNCLASSIFIED, 0)
            == unclassified_flagged,
            f"显式未归类 {unclassified_flagged} 条，计数登记 "
            f"{report.unclassified_count} 条", ARTIFACT_JSON))

        # 7. 错误率透明（分子/分母/点估计自洽）
        if rate.denominator > 0:
            point_ok = (rate.denominator == report.n_sample
                        and rate.numerator == report.n_errors
                        and abs(rate.point_estimate
                                - rate.numerator / float(rate.denominator))
                        < 1e-12)
        else:
            point_ok = False
        checks.append(Check(
            "error_rate_transparent", bool(point_ok),
            f"分子={rate.numerator}, 分母={rate.denominator}, "
            f"点估计={rate.point_estimate:.6f}", ARTIFACT_CI_JSON))

        # 8. 置信区间合法且包含点估计
        checks.append(Check(
            "confidence_interval_valid",
            rate.interval_contains_point and rate.interval_is_bounded
            and rate.z_critical > 0.0,
            f"{rate.ci_method} 区间 [{rate.ci_lower:.6f}, "
            f"{rate.ci_upper:.6f}], z={rate.z_critical:.6f}",
            ARTIFACT_CI_JSON))

        # 9. 分层错误率与整体守恒
        sc = report.conservation.get("stratum_consistency", {})
        checks.append(Check(
            "stratum_rates_consistent", bool(sc.get("consistent", False)),
            f"分层分子和={sc.get('strata_numerator_sum')} "
            f"整体分子={sc.get('overall_numerator')}", ARTIFACT_CI_JSON))

        # 10. 样本量与比例守恒
        checks.append(Check(
            "sample_conservation",
            bool(report.conservation.get("conserved", False)),
            f"记录数={report.conservation.get('record_count')} "
            f"样本数={plan.sample_size}", ARTIFACT_RECORDS_CSV))

        # 11. 抽检人独立性
        checks.append(Check(
            "reviewer_independence",
            bool(report.independence.get("independent", False)),
            f"抽检人={report.independence.get('reviewers')}，"
            f"与数据生产者重叠={report.independence.get('overlap')}",
            ARTIFACT_RECORDS_CSV))

        # 12. 日期合法且非未来
        checks.append(Check(
            "record_dates_valid",
            bool(report.date_checks.get("all_valid", False))
            and bool(report.date_checks.get("all_not_future", False)),
            f"合法={report.date_checks.get('valid_count')}/"
            f"{len(report.records)}, 基准日="
            f"{report.date_checks.get('as_of_date')}",
            ARTIFACT_RECORDS_CSV))

        # 13. 错误明细含可追溯引用
        details = build_error_details(report.records, {})
        traced = all("sha256:" in d["trace_reference"] and d["source_ref"]
                     for d in details)
        checks.append(Check(
            "error_details_traceable",
            (not details) or traced,
            f"错误明细 {len(details)} 条，均可追溯", ARTIFACT_ERROR_CSV))

        # 14. 闭环问题清单为空
        checks.append(Check(
            "no_open_issues", len(report.issues) == 0,
            f"待澄清问题 {len(report.issues)} 条", ARTIFACT_JSON))

        # 15. 内嵌自测全部通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))

        # 16. 主产物成文（方法、比例公式、错误率、验收回写）
        if md_text is None:
            try:
                md_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                md_text = ""
        written_ok = (SECTION_SAMPLING in md_text
                      and SECTION_RATE in md_text
                      and "样本数 / 总数" in md_text
                      and self.acceptance_text[:8] in md_text)
        checks.append(Check(
            "markdown_report_complete",
            bool(md_text) and written_ok,
            "主产物含抽样方法成文、比例公式、错误率章节与验收回写",
            ARTIFACT_MD))

        # 17. 多格式产物可解析（CSV 行数 = 记录数；JSONL 行数 = 记录数）
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RECORDS_CSV))
            jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_RECORDS_JSONL))
            formats_ok = (len(csv_rows) == len(report.records)
                          and len(jsonl_rows) == len(report.records))
        except (FileNotFoundError, OSError, ValueError):
            formats_ok = False
        checks.append(Check(
            "multi_format_artifacts_consistent", formats_ok,
            f"CSV/JSONL 行数应等于抽检记录数 {len(report.records)}",
            ARTIFACT_RECORDS_JSONL))

        # 18. 结构化 JSON 往返一致
        payload = self.store.read_json(ARTIFACT_JSON)
        roundtrip_ok = (SpotCheckReport.from_dict(payload["report"]).to_dict()
                        == report.to_dict())
        checks.append(Check(
            "structured_json_roundtrip", roundtrip_ok,
            "结构化报告 to_dict/from_dict 往返一致", ARTIFACT_JSON))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step041


# ===========================================================================
# 11. 独立 CLI
# ===========================================================================


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 041 manual_spotcheck：确定性人工抽检与透明错误率")
    parser.add_argument("--self-test", action="store_true",
                        help="运行内置确定性自测（无需外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 合成材料执行整步")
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    _sys.exit(main())
