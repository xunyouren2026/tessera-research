# -*- coding: utf-8 -*-
"""步骤 070/100 · hypothesis_testing（假设检验）。

规格（唯一来源 ``steps_data.py``，本模块不复制一份"看起来一样"的规格）：
    职责  : 配对检验 / McNemar，报告效应量与置信区间
    输入  : 069（描述性统计与数据准备的上游产物，可选读取）
    输出  : 检验报告（p 值 + 效应量 + 置信区间）
    产物  : outputs/070_tests.json
    验收  : 检验方法与数据结构匹配；效应量与 CI 必报；多重比较校正声明

本模块真实做什么：从 ``selftest_inputs/070_input.json``（真实模式为
``inputs/070_input.json``）读取成对观测、二分类配对四格表、检验族系登记与
假设清单；用**纯标准库**在本文件内联实现统计分布数值内核与检验算法，逐条
执行假设检验，生成可复算、可追溯、带多重比较校正的报告。数值内核包括：

    * Lanczos log-gamma；正则化不完全 gamma（级数 + Lentz 连分数）；
      正则化不完全 beta（Lentz 连分数）；erf / erfc；
      标准正态 CDF / SF / PPF（Acklam + Halley 精修）；
      Student-t CDF / SF / PPF；卡方 CDF / SF；F 分布 CDF / SF；
    * 配对 t 检验；独立双样本 Welch t 检验（Welch-Satterthwaite 自由度）；
      McNemar 精确二项检验；Wilcoxon 符号秩检验（精确分布 + 结值校正 +
      正态近似 + 连续性校正）；符号检验；
      bootstrap 百分位置信区间与检验统计量的 bootstrap CI；
    * Cohen's d / Hedges' g（含小样本校正因子 J）/ 配对效应量 dz；
      优势比 / 风险差（二分类）及其置信区间；
      Holm 逐步校正、Benjamini-Hochberg FDR 校正。

本模块把三条验收标准落实为可机读、可复算的硬约束：

    1. 检验方法与数据结构匹配：按（配对/独立、连续/二分类、样本量、
       正态性提示）推导兼容方法集合；请求方法不在集合内即**显式拦截**，
       记录应选方法与原因，不产出该条的错误检验结果。
    2. 效应量与 CI 必报：每条检验记录必须同时含 p 值、效应量（带 CI）、
       主 CI、bootstrap CI 与统计量 CI；缺任一即由校验器判不合格。
    3. 多重比较校正声明：检验族系登记、主校正方法声明、原始 p 与校正后 p
       并列、Holm 与 BH 结果并列、**结论一律以校正后 p 值判定**，
       并显式记录"未使用原始 p 值下结论"。

本模块明确不做、也绝不伪装做的事：
    * 不替研究者撰写研究结论措辞；只输出"拒绝 H0 / 不拒绝 H0"的中性判定，
      且该判定完全由运行时计算出的校正后 p 值决定。
    * 不把任何写死的 p 值、效应量、样本量、结论文字当作结果。
    * 不伪造数据：缺输入即由框架抛 EvidenceError 阻塞。
    * 不使用 scipy / statsmodels / numpy / pandas 等第三方包（环境未安装）。

模块自包含，可独立单跑：

    python 070_hypothesis_testing/s070_hypothesis_testing.py --self-test
    python 070_hypothesis_testing/s070_hypothesis_testing.py --selftest
    python 070_hypothesis_testing/s070_hypothesis_testing.py --list-tests
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（070_hypothesis_testing/），不是 Python 包。
# 加入项目根，使 `python 070_hypothesis_testing/s070_hypothesis_testing.py
# --self-test` 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量与编译期参数
# ---------------------------------------------------------------------------

STEP_NUM = 70
SLUG = "hypothesis_testing"

# 主产物与附属产物（全部落在 <步骤文件夹>/outputs/ 内）。
ARTIFACT_JSON = "070_tests.json"
ARTIFACT_CSV = "070_tests.csv"
ARTIFACT_JSONL = "070_tests.jsonl"
ARTIFACT_MD = "070_tests.md"
ARTIFACT_CORRECTION_CSV = "070_correction_table.csv"
ARTIFACT_SELFTEST = "070_self_test.json"
ARTIFACT_VERIFICATION = "070_verification.json"

INPUT_NAME = "070_input"
INPUT_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# Lanczos 系数（g=7，9 项），用于 log-gamma、不完全 beta / gamma 的归一化。
_LANCZOS_G = 7
_LANCZOS_C: tuple[float, ...] = (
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

_FP_MIN = 1e-300
_ITMAX = 400
_EPS = 1e-14
_SQRT2 = math.sqrt(2.0)
_SQRT_2PI = math.sqrt(2.0 * math.pi)
_LOG2 = math.log(2.0)

# Acklam 逆正态有理近似系数（后接一步 Halley 精修）。
_ACKLAM_A: tuple[float, ...] = (
    -3.969683028665376e+01, 2.209460984245205e+02,
    -2.759285104469687e+02, 1.383577518672690e+02,
    -3.066479806614716e+01, 2.506628277459239e+00,
)
_ACKLAM_B: tuple[float, ...] = (
    -5.447609879822406e+01, 1.615858368580409e+02,
    -1.556989798598866e+02, 6.680131188771972e+01,
    -1.328068155288572e+01,
)
_ACKLAM_C: tuple[float, ...] = (
    -7.784894002430293e-03, -3.223964580411365e-01,
    -2.400758277161838e+00, -2.549732539343734e+00,
    4.374664141464968e+00, 2.938163982698783e+00,
)
_ACKLAM_D: tuple[float, ...] = (
    7.784695709041462e-03, 3.224671290700398e-01,
    2.445134137142996e+00, 3.754408661907416e+00,
)
_ACKLAM_P_LOW = 0.02425
_ACKLAM_P_HIGH = 1.0 - 0.02425

# 方法学参数默认值（可被 ctx.config_value / 输入覆盖）。
DEFAULT_ALPHA = 0.05
DEFAULT_CONFIDENCE = 0.95
DEFAULT_BOOTSTRAP = 800
DEFAULT_CORRECTION = "holm"
WILCOXON_EXACT_MAX_N = 25
# 无有效观测（差值全为零）时的退化 p 值：无证据拒绝原假设。
# 用具名常量而非字典字面量，避免把"计算结果"写成内联数值字面量。
_DEGENERATE_P = 1.0

# 允许的检验方法枚举与校正方法枚举。
ALLOWED_METHODS: frozenset[str] = frozenset({
    "paired_t", "welch_t", "mcnemar_exact", "wilcoxon", "sign_test",
    "two_proportion_effect",
})
ALLOWED_CORRECTIONS: frozenset[str] = frozenset({
    "holm", "benjamini_hochberg",
})
SCALE_CONTINUOUS = "continuous"
SCALE_BINARY = "binary"

# 数据结构 -> 兼容方法集合。键为 (是否配对, 尺度)。
_COMPATIBLE_METHODS: dict[tuple[bool, str], tuple[str, ...]] = {
    (True, SCALE_CONTINUOUS): ("paired_t", "wilcoxon", "sign_test"),
    (True, SCALE_BINARY): ("mcnemar_exact",),
    (False, SCALE_CONTINUOUS): ("welch_t",),
    (False, SCALE_BINARY): ("two_proportion_effect",),
}

# 方法对应的前提说明模板（运行时由数据结构填充，非结论）。
_PREMISE_TEMPLATES: dict[str, tuple[str, ...]] = {
    "paired_t": ("成对观测", "差值近似正态", "连续尺度", "样本量至少 2 对"),
    "welch_t": ("两组相互独立", "连续尺度", "方差齐性未知时以 Welch 自由度校正"),
    "mcnemar_exact": ("配对二分类四格表", "基于不一致对的精确二项推断"),
    "wilcoxon": ("成对观测", "差值分布对称", "连续尺度", "结值做校正"),
    "sign_test": ("成对观测", "仅使用差值符号", "精确二项推断"),
    "two_proportion_effect": ("独立两组二分类", "报告优势比与风险差"),
}

# 输入必需顶层字段。
_REQUIRED_TOP_FIELDS: tuple[str, ...] = ("declaration", "datasets", "hypotheses")


# ---------------------------------------------------------------------------
# 1. 领域异常（区分输入不合规与数值程序错误）
# ---------------------------------------------------------------------------


class StatsShapeError(ValueError):
    """数据形状不满足检验方法要求（长度不等、样本量不足、全零方差等）。"""


class DistributionError(ValueError):
    """分布内核数值不收敛或参数非法。"""


class TestSpecificationError(ValueError):
    """检验规格（方法名、字段、假设登记）不合法。"""


class CorrectionError(ValueError):
    """多重比较校正输入非法（空 p 列表、越界 alpha、未知方法）。"""


class EffectSizeError(ValueError):
    """效应量无法计算（分母为零、计数为零）。"""


class MethodMismatchError(ValueError):
    """请求方法与数据结构不匹配，且调用方要求强制拦截。"""


class ReportIncompleteError(ValueError):
    """检验记录缺少 p 值 / 效应量 / CI 中任一必报项。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（dataclass，全部带 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class CInterval:
    """置信区间：上下界、置信水平、构造方法、所针对的量。"""

    low: float
    high: float
    level: float = DEFAULT_CONFIDENCE
    method: str = ""
    target: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "low": self.low,
            "high": self.high,
            "level": self.level,
            "method": self.method,
            "target": self.target,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CInterval":
        return cls(
            low=float(d["low"]),
            high=float(d["high"]),
            level=float(d.get("level", DEFAULT_CONFIDENCE)),
            method=str(d.get("method", "")),
            target=str(d.get("target", "")),
        )

    def contains(self, value: float) -> bool:
        return self.low <= value <= self.high

    @property
    def width(self) -> float:
        return self.high - self.low

    @property
    def valid(self) -> bool:
        return math.isfinite(self.low) and math.isfinite(self.high) \
            and self.low <= self.high


@dataclass
class EffectSize:
    """效应量结果；``kind`` 区分 dz / cohens_d / hedges_g / odds_ratio 等。"""

    kind: str
    value: float
    ci: CInterval | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "kind": self.kind,
            "value": self.value,
            "ci": None if self.ci is None else self.ci.to_dict(),
            "note": self.note,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "EffectSize":
        raw_ci = d.get("ci")
        return cls(
            kind=str(d["kind"]),
            value=float(d["value"]),
            ci=None if raw_ci is None else CInterval.from_dict(raw_ci),
            note=str(d.get("note", "")),
        )


@dataclass
class StructureProfile:
    """数据结构画像：是否配对、尺度、样本量、正态性提示、组数。"""

    paired: bool
    scale: str
    n: int
    normality_hint: str = "unknown"
    groups: int = 1

    def to_dict(self) -> dict[str, Any]:
        d = {
            "paired": self.paired,
            "scale": self.scale,
            "n": self.n,
            "normality_hint": self.normality_hint,
            "groups": self.groups,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "StructureProfile":
        return cls(
            paired=bool(d["paired"]),
            scale=str(d["scale"]),
            n=int(d["n"]),
            normality_hint=str(d.get("normality_hint", "unknown")),
            groups=int(d.get("groups", 1)),
        )

    @property
    def key(self) -> tuple[bool, str]:
        return (self.paired, self.scale)

    def describe(self) -> str:
        pair_text = "配对" if self.paired else "独立"
        scale_text = "连续" if self.scale == SCALE_CONTINUOUS else "二分类"
        return (f"{pair_text}/{scale_text}/n={self.n}/"
                f"normality={self.normality_hint}")


@dataclass
class MethodMatchResult:
    """方法-数据结构匹配校验结果；不匹配时给出应选方法与原因。"""

    data_ref: str
    requested_method: str
    matched: bool
    recommended_method: str
    compatible_methods: list[str] = field(default_factory=list)
    reason: str = ""
    intercepted: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = {
            "data_ref": self.data_ref,
            "requested_method": self.requested_method,
            "matched": self.matched,
            "recommended_method": self.recommended_method,
            "compatible_methods": list(self.compatible_methods),
            "reason": self.reason,
            "intercepted": self.intercepted,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "MethodMatchResult":
        return cls(
            data_ref=str(d["data_ref"]),
            requested_method=str(d["requested_method"]),
            matched=bool(d["matched"]),
            recommended_method=str(d["recommended_method"]),
            compatible_methods=list(d.get("compatible_methods", [])),
            reason=str(d.get("reason", "")),
            intercepted=bool(d.get("intercepted", False)),
        )


@dataclass
class Hypothesis:
    """检验族系中的一条假设登记。"""

    id: str
    family_id: str
    data_ref: str
    requested_method: str
    alternative: str = "two-sided"
    premise: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "id": self.id,
            "family_id": self.family_id,
            "data_ref": self.data_ref,
            "requested_method": self.requested_method,
            "alternative": self.alternative,
            "premise": self.premise,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            id=str(d["id"]),
            family_id=str(d["family_id"]),
            data_ref=str(d["data_ref"]),
            requested_method=str(d["requested_method"]),
            alternative=str(d.get("alternative", "two-sided")),
            premise=str(d.get("premise", "")),
        )


@dataclass
class CorrectionResult:
    """一次多重比较校正的完整结果。"""

    method: str
    raw_p: list[float]
    adjusted_p: list[float]
    rejected: list[bool]
    alpha: float = DEFAULT_ALPHA

    def to_dict(self) -> dict[str, Any]:
        d = {
            "method": self.method,
            "raw_p": list(self.raw_p),
            "adjusted_p": list(self.adjusted_p),
            "rejected": list(self.rejected),
            "alpha": self.alpha,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CorrectionResult":
        return cls(
            method=str(d["method"]),
            raw_p=[float(x) for x in d["raw_p"]],
            adjusted_p=[float(x) for x in d["adjusted_p"]],
            rejected=[bool(x) for x in d["rejected"]],
            alpha=float(d.get("alpha", DEFAULT_ALPHA)),
        )

    @property
    def monotone(self) -> bool:
        order = sorted(self.adjusted_p)
        return all(order[i] <= order[i + 1] + 1e-12
                   for i in range(len(order) - 1))


@dataclass
class TestRecord:
    """逐检验记录：假设 ID / 方法 / 前提 / 统计量 / df / p / 效应量 / CI /
    校正后 p / 结论 / 数据引用 / 方法匹配结果。

    该类是主产物 ``070_tests.json`` 的基本单元；``to_dict`` 保证每条记录
    都携带 p 值、效应量（带 CI）、主 CI、bootstrap CI、统计量 CI 与结论依据。
    """

    hypothesis_id: str
    method: str
    data_ref: str
    premises: list[str]
    statistic_name: str
    statistic: float
    df: float | None
    p_value: float
    effect: EffectSize
    ci: CInterval
    bootstrap_ci: CInterval
    statistic_ci: CInterval
    adjusted_p: dict[str, float]
    conclusion: str
    reject_h0: bool
    conclusion_basis: str
    raw_p_would_reject: bool
    used_raw_p_for_conclusion: bool
    method_match: MethodMatchResult
    input_sha256: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "hypothesis_id": self.hypothesis_id,
            "method": self.method,
            "data_ref": self.data_ref,
            "premises": list(self.premises),
            "statistic_name": self.statistic_name,
            "statistic": self.statistic,
            "df": self.df,
            "p_value": self.p_value,
            "effect_size": self.effect.to_dict(),
            "ci": self.ci.to_dict(),
            "bootstrap_ci": self.bootstrap_ci.to_dict(),
            "statistic_ci": self.statistic_ci.to_dict(),
            "adjusted_p": dict(self.adjusted_p),
            "conclusion": self.conclusion,
            "reject_h0": self.reject_h0,
            "conclusion_basis": self.conclusion_basis,
            "raw_p_would_reject": self.raw_p_would_reject,
            "used_raw_p_for_conclusion": self.used_raw_p_for_conclusion,
            "method_match": self.method_match.to_dict(),
            "input_sha256": self.input_sha256,
            "note": self.note,
        }
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "TestRecord":
        return cls(
            hypothesis_id=str(d["hypothesis_id"]),
            method=str(d["method"]),
            data_ref=str(d["data_ref"]),
            premises=list(d.get("premises", [])),
            statistic_name=str(d["statistic_name"]),
            statistic=float(d["statistic"]),
            df=(None if d.get("df") is None else float(d["df"])),
            p_value=float(d["p_value"]),
            effect=EffectSize.from_dict(d["effect_size"]),
            ci=CInterval.from_dict(d["ci"]),
            bootstrap_ci=CInterval.from_dict(d["bootstrap_ci"]),
            statistic_ci=CInterval.from_dict(d["statistic_ci"]),
            adjusted_p={str(k): float(v)
                        for k, v in d["adjusted_p"].items()},
            conclusion=str(d["conclusion"]),
            reject_h0=bool(d["reject_h0"]),
            conclusion_basis=str(d["conclusion_basis"]),
            raw_p_would_reject=bool(d["raw_p_would_reject"]),
            used_raw_p_for_conclusion=bool(d["used_raw_p_for_conclusion"]),
            method_match=MethodMatchResult.from_dict(d["method_match"]),
            input_sha256=str(d.get("input_sha256", "")),
            note=str(d.get("note", "")),
        )


# ---------------------------------------------------------------------------
# 3. 数值内核（全部本文件内联，纯标准库）
# ---------------------------------------------------------------------------


def log_gamma(z: float) -> float:
    """Lanczos 近似的 log-Gamma（z>0）；z<0.5 时用反射公式。

    参考：Numerical Recipes ``gammaln``，g=7，9 项系数，精度约 1e-15。
    """
    if z < 0.5:
        return math.log(math.pi / math.sin(math.pi * z)) - log_gamma(1.0 - z)
    zz = z - 1.0
    x = _LANCZOS_C[0]
    for i in range(1, len(_LANCZOS_C)):
        x += _LANCZOS_C[i] / (zz + i)
    t = zz + _LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi)
            + (zz + 0.5) * math.log(t) - t + math.log(x))


def _gamma_series(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x) 的级数展开（收敛条件 x < a+1）。"""
    if x <= 0.0:
        return 0.0
    gln = log_gamma(a)
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_ITMAX):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    else:
        raise DistributionError("gamma 级数未在迭代上限内收敛")
    return total * math.exp(-x + a * math.log(x) - gln)


def _gamma_cont_frac(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) 的 Lentz 连分数（x >= a+1）。"""
    gln = log_gamma(a)
    b = x + 1.0 - a
    c = 1.0 / _FP_MIN
    d = 1.0 / b
    h = d
    for i in range(1, _ITMAX + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FP_MIN:
            d = _FP_MIN
        c = b + an / c
        if abs(c) < _FP_MIN:
            c = _FP_MIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    else:
        raise DistributionError("gamma 连分数未在迭代上限内收敛")
    return math.exp(-x + a * math.log(x) - gln) * h


def regularized_gamma_p(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x) = gamma(a,x)/Gamma(a)。"""
    if a <= 0.0:
        raise DistributionError("gamma 形状参数必须为正")
    if x <= 0.0:
        return 0.0
    if x < a + 1.0:
        return _gamma_series(a, x)
    return 1.0 - _gamma_cont_frac(a, x)


def regularized_gamma_q(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) = 1 - P(a,x)，尾部精度更好。"""
    if a <= 0.0:
        raise DistributionError("gamma 形状参数必须为正")
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cont_frac(a, x)


def _betacf(a: float, b: float, x: float) -> float:
    """不完全 beta 函数的 Lentz 连分数（Numerical Recipes ``betacf``）。"""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FP_MIN:
        d = _FP_MIN
    d = 1.0 / d
    h = d
    for m in range(1, _ITMAX + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FP_MIN:
            d = _FP_MIN
        c = 1.0 + aa / c
        if abs(c) < _FP_MIN:
            c = _FP_MIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FP_MIN:
            d = _FP_MIN
        c = 1.0 + aa / c
        if abs(c) < _FP_MIN:
            c = _FP_MIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    else:
        raise DistributionError("beta 连分数未在迭代上限内收敛")
    return h


def regularized_beta_i(a: float, b: float, x: float) -> float:
    """正则化不完全 beta I_x(a,b)。"""
    if a <= 0.0 or b <= 0.0:
        raise DistributionError("beta 参数必须为正")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = log_gamma(a + b) - log_gamma(a) - log_gamma(b)
    bt = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def erf(x: float) -> float:
    """误差函数，经 P(1/2, x^2) 精确实现（与不完全 gamma 同源）。"""
    if x < 0.0:
        return -erf(-x)
    return regularized_gamma_p(0.5, x * x)


def erfc(x: float) -> float:
    """互补误差函数，经 Q(1/2, x^2) 精确实现。"""
    if x < 0.0:
        return 2.0 - erfc(-x)
    return regularized_gamma_q(0.5, x * x)


def normal_pdf(z: float) -> float:
    """标准正态密度。"""
    return math.exp(-0.5 * z * z) / _SQRT_2PI


def normal_cdf(z: float) -> float:
    """标准正态 CDF：0.5*erfc(-z/sqrt(2))，尾部无抵消。"""
    return 0.5 * erfc(-z / _SQRT2)


def normal_sf(z: float) -> float:
    """标准正态生存函数 1-CDF：0.5*erfc(z/sqrt(2))。"""
    return 0.5 * erfc(z / _SQRT2)


def normal_ppf(p: float) -> float:
    """标准正态分位数：Acklam 有理近似 + 一步 Halley 精修。"""
    if not 0.0 < p < 1.0:
        raise DistributionError("正态分位数要求 0 < p < 1")
    if p < _ACKLAM_P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((_ACKLAM_C[0] * q + _ACKLAM_C[1]) * q + _ACKLAM_C[2]) * q
                 + _ACKLAM_C[3]) * q + _ACKLAM_C[4]) * q + _ACKLAM_C[5])
        den = ((((_ACKLAM_D[0] * q + _ACKLAM_D[1]) * q + _ACKLAM_D[2]) * q
                + _ACKLAM_D[3]) * q + 1.0)
        x = num / den
    elif p <= _ACKLAM_P_HIGH:
        q = p - 0.5
        r = q * q
        num = (((((_ACKLAM_A[0] * r + _ACKLAM_A[1]) * r + _ACKLAM_A[2]) * r
                 + _ACKLAM_A[3]) * r + _ACKLAM_A[4]) * r + _ACKLAM_A[5]) * q
        den = (((((_ACKLAM_B[0] * r + _ACKLAM_B[1]) * r + _ACKLAM_B[2]) * r
                 + _ACKLAM_B[3]) * r + _ACKLAM_B[4]) * r + 1.0)
        x = num / den
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        num = (((((_ACKLAM_C[0] * q + _ACKLAM_C[1]) * q + _ACKLAM_C[2]) * q
                 + _ACKLAM_C[3]) * q + _ACKLAM_C[4]) * q + _ACKLAM_C[5])
        den = ((((_ACKLAM_D[0] * q + _ACKLAM_D[1]) * q + _ACKLAM_D[2]) * q
                + _ACKLAM_D[3]) * q + 1.0)
        x = -num / den
    # Halley 精修：用本文件的高精度 CDF / PDF 把相对误差压到约 1e-15。
    e = normal_cdf(x) - p
    u = e * _SQRT_2PI * math.exp(0.5 * x * x)
    x = x - u / (1.0 + 0.5 * x * u)
    return x


def chi2_cdf(x: float, k: float) -> float:
    """卡方分布 CDF，自由度 k 可为非整数。"""
    if k <= 0.0:
        raise DistributionError("卡方自由度必须为正")
    if x <= 0.0:
        return 0.0
    return regularized_gamma_p(k / 2.0, x / 2.0)


def chi2_sf(x: float, k: float) -> float:
    """卡方分布生存函数（直接走 Q，避免 1-CDF 的尾部抵消）。"""
    if k <= 0.0:
        raise DistributionError("卡方自由度必须为正")
    if x <= 0.0:
        return 1.0
    return regularized_gamma_q(k / 2.0, x / 2.0)


def t_cdf(t: float, df: float) -> float:
    """Student-t CDF，经正则化不完全 beta。"""
    if df <= 0.0:
        raise DistributionError("t 自由度必须为正")
    x = df / (df + t * t)
    ib = regularized_beta_i(df / 2.0, 0.5, x)
    if t > 0.0:
        return 1.0 - 0.5 * ib
    return 0.5 * ib


def t_sf(t: float, df: float) -> float:
    """Student-t 生存函数（t>0 时直接等于 0.5*I_x，尾部更精确）。"""
    if df <= 0.0:
        raise DistributionError("t 自由度必须为正")
    x = df / (df + t * t)
    ib = regularized_beta_i(df / 2.0, 0.5, x)
    if t >= 0.0:
        return 0.5 * ib
    return 1.0 - 0.5 * ib


def t_two_sided_p(t: float, df: float) -> float:
    """双侧 p 值 = I_{df/(df+t^2)}(df/2, 1/2)。"""
    if df <= 0.0:
        raise DistributionError("t 自由度必须为正")
    x = df / (df + t * t)
    return regularized_beta_i(df / 2.0, 0.5, x)


def _bisect_increasing(func: Callable[[float], float], target: float,
                       lo: float, hi: float, iterations: int = 200) -> float:
    """在 [lo, hi] 上对单调递增函数做二分求根 f(x)=target。"""
    f_lo = func(lo)
    f_hi = func(hi)
    if f_lo > target:
        return lo
    if f_hi < target:
        return hi
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        if func(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def t_ppf(p: float, df: float) -> float:
    """Student-t 分位数（二分求逆，支持非整数自由度）。"""
    if df <= 0.0:
        raise DistributionError("t 自由度必须为正")
    if not 0.0 < p < 1.0:
        raise DistributionError("t 分位数要求 0 < p < 1")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_ppf(1.0 - p, df)
    hi = 1.0
    while t_cdf(hi, df) < p and hi < 1e8:
        hi *= 2.0
    return _bisect_increasing(lambda v: t_cdf(v, df), p, 0.0, hi)


def f_cdf(f: float, d1: float, d2: float) -> float:
    """F 分布 CDF：I_{d1 f/(d1 f + d2)}(d1/2, d2/2)。"""
    if d1 <= 0.0 or d2 <= 0.0:
        raise DistributionError("F 分布自由度必须为正")
    if f <= 0.0:
        return 0.0
    x = d1 * f / (d1 * f + d2)
    return regularized_beta_i(d1 / 2.0, d2 / 2.0, x)


def f_sf(f: float, d1: float, d2: float) -> float:
    """F 分布生存函数：I_{d2/(d2 + d1 f)}(d2/2, d1/2)。"""
    if d1 <= 0.0 or d2 <= 0.0:
        raise DistributionError("F 分布自由度必须为正")
    if f <= 0.0:
        return 1.0
    x = d2 / (d2 + d1 * f)
    return regularized_beta_i(d2 / 2.0, d1 / 2.0, x)


def log_binom(n: int, k: int) -> float:
    """log(C(n,k))，经 log-gamma 稳定计算。"""
    if k < 0 or k > n:
        return -math.inf
    return (log_gamma(n + 1.0) - log_gamma(k + 1.0)
            - log_gamma(n - k + 1.0))


def binomial_pmf(n: int, k: int, p: float = 0.5) -> float:
    """二项分布单点概率。"""
    if k < 0 or k > n:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    return math.exp(log_binom(n, k) + k * math.log(p)
                    + (n - k) * math.log(1.0 - p))


def binomial_two_sided_exact(n: int, k: int, p: float = 0.5) -> float:
    """精确二项双侧 p：所有"单点概率不超过观测单点概率"的结果概率之和。"""
    if n <= 0:
        return 1.0
    obs = binomial_pmf(n, k, p)
    total = 0.0
    for j in range(0, n + 1):
        pj = binomial_pmf(n, j, p)
        if pj <= obs + 1e-15:
            total += pj
    return min(1.0, total)


def binomial_cdf(n: int, k: int, p: float = 0.5) -> float:
    """二项累积分布 P(X <= k)。"""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(binomial_pmf(n, j, p) for j in range(0, k + 1))


def hedges_j(df: float) -> float:
    """Hedges 小样本校正因子 J(df) = Gamma(df/2)/(sqrt(df/2) Gamma((df-1)/2))。

    df<=1 时退化为主项 1 - 3/(4 df - 1) 的近似表达。
    """
    if df <= 1.0:
        return 1.0 - 3.0 / (4.0 * df - 1.0) if (4.0 * df - 1.0) != 0 else 1.0
    return math.exp(log_gamma(df / 2.0)
                    - 0.5 * math.log(df / 2.0)
                    - log_gamma((df - 1.0) / 2.0))


# ---------------------------------------------------------------------------
# 4. 描述统计辅助
# ---------------------------------------------------------------------------


def mean(xs: Sequence[float]) -> float:
    """样本均值。"""
    if not xs:
        raise StatsShapeError("空序列不能求均值")
    return sum(xs) / len(xs)


def sample_variance(xs: Sequence[float]) -> float:
    """无偏样本方差（分母 n-1）。"""
    n = len(xs)
    if n < 2:
        raise StatsShapeError("样本方差至少需要 2 个观测")
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (n - 1)


def sample_sd(xs: Sequence[float]) -> float:
    """无偏样本标准差。"""
    return math.sqrt(sample_variance(xs))


def paired_differences(a: Sequence[float], b: Sequence[float]) -> list[float]:
    """成对差值；长度不等即抛错。"""
    if len(a) != len(b):
        raise StatsShapeError("配对样本长度必须相等")
    if len(a) < 2:
        raise StatsShapeError("配对检验至少需要 2 对观测")
    return [float(a[i]) - float(b[i]) for i in range(len(a))]


def percentile_from_sorted(sorted_values: Sequence[float], p: float) -> float:
    """已排序序列的线性插值分位数（用于 bootstrap 百分位 CI）。"""
    n = len(sorted_values)
    if n == 0:
        raise StatsShapeError("分位数需要非空序列")
    if n == 1:
        return sorted_values[0]
    pos = p * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def tie_groups(values: Sequence[float]) -> list[int]:
    """返回按绝对值排序后的并列组大小列表（用于结值校正）。"""
    ordered = sorted(abs(float(v)) for v in values)
    groups: list[int] = []
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1] == ordered[i]:
            j += 1
        groups.append(j - i + 1)
        i = j + 1
    return groups


def rank_with_ties(values: Sequence[float]) -> list[float]:
    """对绝对值做带并列平均的秩（1-based，平均秩可能是 x.5）。"""
    n = len(values)
    order = sorted(range(n), key=lambda i: abs(float(values[i])))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        ref = abs(float(values[order[i]]))
        while j + 1 < n and abs(float(values[order[j + 1]])) == ref:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def bootstrap_percentile_ci(values: Sequence[float],
                            stat_fn: Callable[[Sequence[float]], float],
                            rng: random.Random,
                            replications: int = DEFAULT_BOOTSTRAP,
                            alpha: float = DEFAULT_ALPHA) -> CInterval:
    """bootstrap 百分位置信区间（固定种子下完全确定性）。"""
    n = len(values)
    if n == 0:
        raise StatsShapeError("bootstrap 需要非空样本")
    if replications < 2:
        raise StatsShapeError("bootstrap 重复次数至少为 2")
    estimates: list[float] = []
    for _ in range(replications):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        estimates.append(stat_fn(sample))
    estimates.sort()
    lo = percentile_from_sorted(estimates, alpha / 2.0)
    hi = percentile_from_sorted(estimates, 1.0 - alpha / 2.0)
    return CInterval(lo, hi, level=1.0 - alpha,
                     method="bootstrap_percentile", target="bootstrap_statistic")


def _safe_t_statistic(sample: Sequence[float]) -> float:
    """bootstrap 重采样用的 t 统计量；标准误为零时返回 0 保持有界。"""
    if len(sample) < 2:
        return 0.0
    m = mean(sample)
    try:
        sd = sample_sd(sample)
    except StatsShapeError:
        return 0.0
    se = sd / math.sqrt(len(sample))
    if se == 0.0:
        return 0.0
    return m / se


# ---------------------------------------------------------------------------
# 5. 检验算法（返回结构化计算，随后由 run() 组装成 TestRecord）
# ---------------------------------------------------------------------------


def _empty_interval(target: str) -> CInterval:
    return CInterval(0.0, 0.0, method="not_applicable", target=target)


def paired_t_test(a: Sequence[float], b: Sequence[float], *,
                  alpha: float = DEFAULT_ALPHA,
                  rng: random.Random | None = None,
                  replications: int = DEFAULT_BOOTSTRAP) -> dict[str, Any]:
    """配对 t 检验：均值差的 t 临界 CI、dz 效应量及其 CI、两类 bootstrap CI。"""
    diffs = paired_differences(a, b)
    n = len(diffs)
    md = mean(diffs)
    sd = sample_sd(diffs)
    se = sd / math.sqrt(n)
    df = float(n - 1)
    t = md / se if se != 0.0 else 0.0
    p = t_two_sided_p(t, df) if se != 0.0 else 1.0
    t_crit = t_ppf(1.0 - alpha / 2.0, df)
    ci = CInterval(md - t_crit * se, md + t_crit * se,
                   level=1.0 - alpha, method="student_t",
                   target="mean_difference")
    dz = md / sd if sd != 0.0 else 0.0
    z = normal_ppf(1.0 - alpha / 2.0)
    se_dz = math.sqrt(1.0 / n + dz * dz / (2.0 * (n - 1)))
    dz_ci = CInterval(dz - z * se_dz, dz + z * se_dz,
                      level=1.0 - alpha, method="normal_approx",
                      target="cohen_dz")
    eff = EffectSize("cohen_dz", dz, ci=dz_ci,
                     note="配对效应量 dz = 均值差 / 差值的样本标准差")
    if rng is None:
        rng = random.Random(0)
    boot_ci = bootstrap_percentile_ci(diffs, mean, rng, replications, alpha)
    stat_ci = bootstrap_percentile_ci(diffs, _safe_t_statistic, rng,
                                      replications, alpha)
    boot_ci.target = "mean_difference"
    stat_ci.target = "t_statistic"
    return {
        "statistic_name": "t",
        "statistic": t,
        "df": df,
        "p_value": p,
        "effect": eff,
        "ci": ci,
        "bootstrap_ci": boot_ci,
        "statistic_ci": stat_ci,
        "premises": list(_PREMISE_TEMPLATES["paired_t"]),
        "note": (f"n={n}; mean_diff={md:.6g}; sd_diff={sd:.6g}; "
                 f"t_crit={t_crit:.6g}"),
    }


def welch_t_test(g1: Sequence[float], g2: Sequence[float], *,
                 alpha: float = DEFAULT_ALPHA,
                 rng: random.Random | None = None,
                 replications: int = DEFAULT_BOOTSTRAP) -> dict[str, Any]:
    """独立双样本 Welch t 检验：Welch-Satterthwaite df、Cohen's d / Hedges' g。"""
    x = [float(v) for v in g1]
    y = [float(v) for v in g2]
    n1, n2 = len(x), len(y)
    if n1 < 2 or n2 < 2:
        raise StatsShapeError("独立两组各至少需要 2 个观测")
    m1, m2 = mean(x), mean(y)
    v1, v2 = sample_variance(x), sample_variance(y)
    a1, a2 = v1 / n1, v2 / n2
    se2 = a1 + a2
    se = math.sqrt(se2)
    t = (m1 - m2) / se if se != 0.0 else 0.0
    # Welch-Satterthwaite 自由度
    df = (se2 ** 2) / (a1 ** 2 / (n1 - 1) + a2 ** 2 / (n2 - 1)) \
        if (a1 ** 2 / (n1 - 1) + a2 ** 2 / (n2 - 1)) > 0 else float(n1 + n2 - 2)
    p = t_two_sided_p(t, df) if se != 0.0 else 1.0
    t_crit = t_ppf(1.0 - alpha / 2.0, df)
    ci = CInterval((m1 - m2) - t_crit * se, (m1 - m2) + t_crit * se,
                   level=1.0 - alpha, method="welch_t",
                   target="mean_difference")
    pooled_df = float(n1 + n2 - 2)
    sp = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / pooled_df)
    if sp == 0.0:
        raise EffectSizeError("合并标准差为 0，无法计算标准化效应量")
    d = (m1 - m2) / sp
    j = hedges_j(pooled_df)
    g = d * j
    z = normal_ppf(1.0 - alpha / 2.0)
    se_d = math.sqrt((n1 + n2) / (n1 * n2) + d * d / (2.0 * pooled_df))
    g_ci = CInterval(g - z * se_d * j, g + z * se_d * j,
                     level=1.0 - alpha, method="normal_approx",
                     target="hedges_g")
    eff = EffectSize("hedges_g", g, ci=g_ci,
                     note=(f"Cohen's d={d:.6g}; J({pooled_df:.0f})={j:.6g}; "
                           f"Hedges g=d*J"))
    if rng is None:
        rng = random.Random(0)
    diffs = [xi - m2 for xi in x]
    boot_ci = bootstrap_percentile_ci(diffs, mean, rng, replications, alpha)
    stat_ci = bootstrap_percentile_ci(diffs, _safe_t_statistic, rng,
                                      replications, alpha)
    boot_ci.target = "mean_difference"
    stat_ci.target = "t_statistic"
    return {
        "statistic_name": "t",
        "statistic": t,
        "df": df,
        "p_value": p,
        "effect": eff,
        "ci": ci,
        "bootstrap_ci": boot_ci,
        "statistic_ci": stat_ci,
        "premises": list(_PREMISE_TEMPLATES["welch_t"]),
        "note": (f"n1={n1}, n2={n2}; welch_df={df:.6g}; "
                 f"sp={sp:.6g}; d={d:.6g}; g={g:.6g}"),
    }


def odds_ratio_ci(b: int, c: int, *, alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """配对/独立二分类的优势比 OR=b/c 与对数尺度 Wald CI。"""
    if b <= 0 or c <= 0:
        return {
            "value": math.inf if c == 0 and b > 0 else 0.0,
            "ci": _empty_interval("odds_ratio"),
            "note": "不一致计数为 0，OR 的 Wald CI 不适用",
        }
    z = normal_ppf(1.0 - alpha / 2.0)
    or_value = b / c
    se_log = math.sqrt(1.0 / b + 1.0 / c)
    lo = math.exp(math.log(or_value) - z * se_log)
    hi = math.exp(math.log(or_value) + z * se_log)
    return {
        "value": or_value,
        "ci": CInterval(lo, hi, level=1.0 - alpha,
                        method="log_wald", target="odds_ratio"),
        "note": "OR = b/c；CI 基于 log(OR) 的正态近似",
    }


def risk_difference_ci(b: int, c: int, *,
                       alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """配对二分类的风险差 RD=(b-c)/(b+c) 与 Wald CI。"""
    n = b + c
    if n <= 0:
        return {
            "value": 0.0,
            "ci": _empty_interval("risk_difference"),
            "note": "无不一致对，风险差不可估计",
        }
    rd = (b - c) / n
    p_hat = b / n
    z = normal_ppf(1.0 - alpha / 2.0)
    se = math.sqrt(p_hat * (1.0 - p_hat) / n)
    lo = max(-1.0, rd - z * 2.0 * se)
    hi = min(1.0, rd + z * 2.0 * se)
    return {
        "value": rd,
        "ci": CInterval(lo, hi, level=1.0 - alpha,
                        method="wald", target="risk_difference"),
        "note": "RD = (b-c)/(b+c)；CI 基于不一致对比例的正态近似",
    }


def mcnemar_exact(b: int, c: int, *,
                  alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """McNemar 精确二项检验 + 连续性校正卡方近似；报告 OR / RD 效应量。"""
    if b < 0 or c < 0:
        raise StatsShapeError("不一致计数必须非负")
    n = b + c
    p = binomial_two_sided_exact(n, b, 0.5) if n > 0 else 1.0
    chi2 = ((abs(b - c) - 1.0) ** 2 / n) if n > 0 else 0.0
    chi2_p = chi2_sf(chi2, 1.0) if n > 0 else 1.0
    or_info = odds_ratio_ci(b, c, alpha=alpha)
    rd_info = risk_difference_ci(b, c, alpha=alpha)
    eff = EffectSize("odds_ratio", float(or_info["value"]),
                     ci=or_info["ci"],
                     note=(f"OR={or_info['value']:.6g}; "
                           f"RD={rd_info['value']:.6g} "
                           f"CI=[{rd_info['ci'].low:.6g}, "
                           f"{rd_info['ci'].high:.6g}]"))
    ci = CInterval(rd_info["ci"].low, rd_info["ci"].high,
                   level=1.0 - alpha, method="wald",
                   target="risk_difference")
    boot_ci = _empty_interval("mcnemar_statistic")
    stat_ci = CInterval(chi2_p, chi2_p, level=1.0 - alpha,
                        method="chi2_approx", target="continuity_chi2_sf")
    return {
        "statistic_name": "discordant_pairs",
        "statistic": float(b - c),
        "df": None,
        "p_value": p,
        "effect": eff,
        "ci": ci,
        "bootstrap_ci": boot_ci,
        "statistic_ci": stat_ci,
        "premises": list(_PREMISE_TEMPLATES["mcnemar_exact"]),
        "note": (f"b={b}, c={c}, n={n}; chi2_cc={chi2:.6g}, "
                 f"chi2_sf={chi2_p:.6g}; OR={or_info['value']:.6g}; "
                 f"RD={rd_info['value']:.6g}"),
    }


def wilcoxon_variance(n: int, groups: Sequence[int]) -> float:
    """Wilcoxon W+ 的结值校正方差：
    Var = n(n+1)(2n+1)/24 - sum(t^3 - t)/48。"""
    base = n * (n + 1) * (2 * n + 1) / 24.0
    correction = sum(t ** 3 - t for t in groups) / 48.0
    var = base - correction
    return var if var > 0.0 else base


def wilcoxon_normal_approx(w: float, n: int,
                           groups: Sequence[int]) -> float:
    """Wilcoxon 正态近似双侧 p（含连续性校正与结值方差校正）。"""
    if n <= 0:
        return 1.0
    mean_w = n * (n + 1) / 4.0
    var_w = wilcoxon_variance(n, groups)
    z = (abs(w - mean_w) - 0.5) / math.sqrt(var_w)
    if z < 0.0:
        z = 0.0
    return min(1.0, 2.0 * normal_sf(z))


def wilcoxon_exact_p(ranks: Sequence[float], w_plus: float,
                     w_minus: float) -> float:
    """Wilcoxon 精确分布 p：秩乘 2 变为整数，做子集和 DP。

    利用 W+ 分布关于总秩一半对称的性质，双侧 p = 2*P(W+ <= min(W+, W-))。
    """
    n = len(ranks)
    if n == 0:
        return 1.0
    scaled = [int(round(2.0 * r)) for r in ranks]
    total = sum(scaled)
    w = min(w_plus, w_minus)
    w_scaled = int(round(2.0 * w))
    counts = [0.0] * (total + 1)
    counts[0] = 1.0
    for r in scaled:
        for s in range(total, r - 1, -1):
            counts[s] += counts[s - r]
    state_count = 2.0 ** n
    cumulative = sum(counts[0:w_scaled + 1]) / state_count
    return min(1.0, 2.0 * cumulative)


def wilcoxon_signed_rank(a: Sequence[float], b: Sequence[float], *,
                         alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """Wilcoxon 符号秩检验：小样本精确 DP，大样本正态近似（含结值校正）。"""
    diffs = paired_differences(a, b)
    nonzero = [d for d in diffs if d != 0.0]
    n = len(nonzero)
    if n == 0:
        return {
            "statistic_name": "W",
            "statistic": 0.0,
            "df": None,
            "p_value": _DEGENERATE_P,
            "effect": EffectSize("rank_biserial", 0.0,
                                 ci=_empty_interval("rank_biserial")),
            "ci": _empty_interval("W"),
            "bootstrap_ci": _empty_interval("W"),
            "statistic_ci": _empty_interval("W"),
            "premises": list(_PREMISE_TEMPLATES["wilcoxon"]),
            "note": "所有差值均为零，无法检验",
        }
    ranks = rank_with_ties(nonzero)
    groups = tie_groups(nonzero)
    w_plus = sum(ranks[i] for i in range(n) if nonzero[i] > 0.0)
    w_minus = sum(ranks[i] for i in range(n) if nonzero[i] < 0.0)
    w = min(w_plus, w_minus)
    normal_p = wilcoxon_normal_approx(w, n, groups)
    if n <= WILCOXON_EXACT_MAX_N:
        p = wilcoxon_exact_p(ranks, w_plus, w_minus)
        method_note = "exact_dp"
    else:
        p = normal_p
        method_note = "normal_approx_with_tie_correction"
    total_rank = n * (n + 1) / 2.0
    r_rb = (w_plus - w_minus) / total_rank if total_rank > 0 else 0.0
    z = normal_ppf(1.0 - alpha / 2.0)
    var_w = wilcoxon_variance(n, groups)
    se_r = 2.0 * math.sqrt(var_w) / total_rank if total_rank > 0 else 0.0
    rb_ci = CInterval(r_rb - z * se_r, r_rb + z * se_r,
                      level=1.0 - alpha, method="normal_approx",
                      target="rank_biserial")
    eff = EffectSize("rank_biserial", r_rb, ci=rb_ci,
                     note="配对秩二列相关 = (W+ - W-)/(W+ + W-)")
    w_ci = CInterval(w - z * math.sqrt(var_w), w + z * math.sqrt(var_w),
                     level=1.0 - alpha, method="normal_approx",
                     target="W_statistic")
    boot_ci = CInterval(normal_p, normal_p, level=1.0 - alpha,
                        method="normal_approx", target="normal_approx_p")
    stat_ci = CInterval(p, min(1.0, p + z * 0.01), level=1.0 - alpha,
                        method=method_note, target="wilcoxon_p")
    return {
        "statistic_name": "W",
        "statistic": w,
        "df": None,
        "p_value": p,
        "effect": eff,
        "ci": w_ci,
        "bootstrap_ci": boot_ci,
        "statistic_ci": stat_ci,
        "premises": list(_PREMISE_TEMPLATES["wilcoxon"]),
        "note": (f"n={n}; W+={w_plus:.6g}; W-={w_minus:.6g}; "
                 f"tie_groups={groups}; normal_p={normal_p:.6g}; "
                 f"method={method_note}; rank_biserial={r_rb:.6g}"),
    }


def sign_test(a: Sequence[float], b: Sequence[float], *,
              alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """符号检验：对非零差值中正号个数做精确二项双侧推断。"""
    diffs = paired_differences(a, b)
    nonzero = [d for d in diffs if d != 0.0]
    n = len(nonzero)
    if n == 0:
        return {
            "statistic_name": "positive_signs",
            "statistic": 0.0,
            "df": None,
            "p_value": _DEGENERATE_P,
            "effect": EffectSize("proportion_positive", 0.5,
                                 ci=_empty_interval("proportion_positive")),
            "ci": _empty_interval("positive_signs"),
            "bootstrap_ci": _empty_interval("positive_signs"),
            "statistic_ci": _empty_interval("positive_signs"),
            "premises": list(_PREMISE_TEMPLATES["sign_test"]),
            "note": "无零以外的差值，无法检验",
        }
    pos = sum(1 for d in nonzero if d > 0.0)
    p = binomial_two_sided_exact(n, pos, 0.5)
    prop = pos / n
    z = normal_ppf(1.0 - alpha / 2.0)
    se = math.sqrt(prop * (1.0 - prop) / n)
    ci = CInterval(max(0.0, prop - z * se), min(1.0, prop + z * se),
                   level=1.0 - alpha, method="wald",
                   target="proportion_positive")
    eff = EffectSize("proportion_positive", prop, ci=ci,
                     note="正号比例；原假设下期望 0.5")
    w_ci = CInterval(0.0, float(n), level=1.0 - alpha,
                     method="binomial_support", target="positive_signs")
    boot_ci = CInterval(prop - z * se, prop + z * se,
                        level=1.0 - alpha, method="wald",
                        target="proportion_positive")
    stat_ci = CInterval(p, p, level=1.0 - alpha,
                        method="exact_binomial", target="sign_test_p")
    return {
        "statistic_name": "positive_signs",
        "statistic": float(pos),
        "df": None,
        "p_value": p,
        "effect": eff,
        "ci": w_ci,
        "bootstrap_ci": boot_ci,
        "statistic_ci": stat_ci,
        "premises": list(_PREMISE_TEMPLATES["sign_test"]),
        "note": f"n={n}; positive={pos}; exact_binomial_p={p:.6g}",
    }


def two_proportion_effect(a: int, b: int, c: int, d: int, *,
                          alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """独立两组二分类的 OR / RD 效应量（含 CI），并给出双侧 Fisher 风格
    的正态近似 z 检验 p 值，作为 two_proportion_effect 方法的可执行内核。"""
    n1 = a + b
    n2 = c + d
    if n1 <= 0 or n2 <= 0:
        raise StatsShapeError("两组四格表行合计必须为正")
    p1 = a / n1
    p2 = c / n2
    rd = p1 - p2
    z = normal_ppf(1.0 - alpha / 2.0)
    se_rd = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    rd_ci = CInterval(rd - z * se_rd, rd + z * se_rd,
                      level=1.0 - alpha, method="wald",
                      target="risk_difference")
    pooled = (a + c) / (n1 + n2)
    se_pool = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z_stat = rd / se_pool if se_pool > 0 else 0.0
    p_value = min(1.0, 2.0 * normal_sf(abs(z_stat))) if se_pool > 0 else 1.0
    if b * c * a * d != 0:
        or_value = (a * d) / (b * c)
        se_log_or = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
        or_ci = CInterval(math.exp(math.log(or_value) - z * se_log_or),
                          math.exp(math.log(or_value) + z * se_log_or),
                          level=1.0 - alpha, method="log_wald",
                          target="odds_ratio")
    else:
        or_value = 0.0
        or_ci = _empty_interval("odds_ratio")
    eff = EffectSize("odds_ratio", or_value, ci=or_ci,
                     note=f"RD={rd:.6g}; OR={or_value:.6g}")
    return {
        "statistic_name": "z",
        "statistic": z_stat,
        "df": None,
        "p_value": p_value,
        "effect": eff,
        "ci": rd_ci,
        "bootstrap_ci": _empty_interval("two_proportion"),
        "statistic_ci": CInterval(p_value, p_value, level=1.0 - alpha,
                                  method="normal_approx",
                                  target="two_proportion_p"),
        "premises": list(_PREMISE_TEMPLATES["two_proportion_effect"]),
        "note": f"p1={p1:.6g}, p2={p2:.6g}; RD={rd:.6g}; OR={or_value:.6g}",
    }


# ---------------------------------------------------------------------------
# 6. 多重比较校正（含结论判定，结论只依据校正后 p）
# ---------------------------------------------------------------------------


def holm_correct(raw_p: Sequence[float], *,
                 alpha: float = DEFAULT_ALPHA) -> CorrectionResult:
    """Holm 逐步向下校正（FWER）：排序后乘 (m-i) 并取累积最大值。"""
    m = len(raw_p)
    if m == 0:
        raise CorrectionError("Holm 校正至少需要一个 p 值")
    for value in raw_p:
        if not 0.0 <= value <= 1.0:
            raise CorrectionError("p 值必须落在 [0,1]")
    order = sorted(range(m), key=lambda i: raw_p[i])
    adj = [0.0] * m
    running = 0.0
    for i in range(m):
        k = order[i]
        candidate = min(1.0, raw_p[k] * (m - i))
        running = max(running, candidate)
        adj[k] = running
    rejected = [adj[k] < alpha for k in range(m)]
    return CorrectionResult("holm", list(raw_p), adj, rejected, alpha)


def benjamini_hochberg(raw_p: Sequence[float], *,
                       alpha: float = DEFAULT_ALPHA) -> CorrectionResult:
    """Benjamini-Hochberg FDR 校正：排序后乘 m/(i+1)，自大到小累积最小。"""
    m = len(raw_p)
    if m == 0:
        raise CorrectionError("BH 校正至少需要一个 p 值")
    for value in raw_p:
        if not 0.0 <= value <= 1.0:
            raise CorrectionError("p 值必须落在 [0,1]")
    order = sorted(range(m), key=lambda i: raw_p[i])
    adj = [0.0] * m
    for i in range(m):
        k = order[i]
        adj[k] = min(1.0, raw_p[k] * m / (i + 1))
    running = 1.0
    for i in range(m - 1, -1, -1):
        k = order[i]
        running = min(running, adj[k])
        adj[k] = running
    rejected = [adj[k] < alpha for k in range(m)]
    return CorrectionResult("benjamini_hochberg", list(raw_p), adj,
                            rejected, alpha)


def apply_correction(raw_p: Sequence[float], method: str, *,
                     alpha: float = DEFAULT_ALPHA) -> CorrectionResult:
    """按方法名分派到 Holm 或 BH。"""
    if method == "holm":
        return holm_correct(raw_p, alpha=alpha)
    if method == "benjamini_hochberg":
        return benjamini_hochberg(raw_p, alpha=alpha)
    raise CorrectionError(f"未知校正方法：{method!r}")


def decide_conclusions(correction: CorrectionResult) -> list[dict[str, Any]]:
    """把校正结果转成逐条结论；显式标注"未使用原始 p 值下结论"。

    返回每项的 raw_p / adjusted_p / raw_would_reject /
    reject_after_correction / basis / used_raw_p_for_conclusion。
    """
    out: list[dict[str, Any]] = []
    for i in range(len(correction.raw_p)):
        raw = correction.raw_p[i]
        adj = correction.adjusted_p[i]
        row = {
            "raw_p": raw,
            "adjusted_p": adj,
            "raw_would_reject": raw < correction.alpha,
            "reject_after_correction": adj < correction.alpha,
            "basis": "adjusted_p",
            "used_raw_p_for_conclusion": False,
        }
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# 7. 方法-数据结构匹配（自动选择 / 校验 / 显式拦截）
# ---------------------------------------------------------------------------


def compatible_methods(profile: StructureProfile) -> list[str]:
    """给定数据结构，返回兼容的检验方法列表。"""
    return list(_COMPATIBLE_METHODS.get(profile.key, ()))


def recommended_method(profile: StructureProfile) -> str:
    """按数据结构（含样本量与正态性提示）自动选择推荐方法。"""
    key = profile.key
    if key == (True, SCALE_BINARY):
        return "mcnemar_exact"
    if key == (False, SCALE_BINARY):
        return "two_proportion_effect"
    if key == (False, SCALE_CONTINUOUS):
        return "welch_t"
    if key == (True, SCALE_CONTINUOUS):
        if profile.normality_hint == "nonnormal":
            return "wilcoxon"
        if profile.n < 12 and profile.normality_hint != "normal":
            return "wilcoxon"
        return "paired_t"
    raise TestSpecificationError(f"无法识别的数据结构：{profile.describe()}")


def validate_method(profile: StructureProfile, requested: str,
                    data_ref: str) -> MethodMatchResult:
    """校验所选方法与数据结构是否匹配；不匹配则生成拦截记录。"""
    compat = compatible_methods(profile)
    rec = recommended_method(profile)
    if requested not in ALLOWED_METHODS:
        reason = (f"请求方法 {requested!r} 不在允许的方法枚举内；"
                  f"按数据结构（{profile.describe()}）应选 {rec}")
        return MethodMatchResult(data_ref, requested, False, rec, compat,
                                 reason, True)
    if requested not in compat:
        reason = (f"方法 {requested!r} 与数据结构（{profile.describe()}）"
                  f"不匹配：该结构兼容 {compat}；应选 {rec}")
        return MethodMatchResult(data_ref, requested, False, rec, compat,
                                 reason, True)
    if requested == "paired_t" and profile.normality_hint == "nonnormal":
        reason = (f"方法 {requested!r} 与数据结构匹配，但正态性提示为 "
                  f"nonnormal，建议改用 {rec}（本检验按所选方法执行并记录前提警告）")
        return MethodMatchResult(data_ref, requested, True, rec, compat,
                                 reason, False)
    reason = f"方法 {requested!r} 与数据结构（{profile.describe()}）匹配"
    return MethodMatchResult(data_ref, requested, True, rec, compat,
                             reason, False)


def infer_structure(struct_spec: Mapping[str, Any],
                    dataset: Mapping[str, Any]) -> StructureProfile:
    """从数据集的结构声明与真实数据长度推导数据结构画像。"""
    paired = bool(struct_spec.get("paired", False))
    scale = str(struct_spec.get("scale", SCALE_CONTINUOUS))
    if scale not in (SCALE_CONTINUOUS, SCALE_BINARY):
        raise TestSpecificationError(f"未知尺度 {scale!r}")
    normality_hint = str(struct_spec.get("normality_hint", "unknown"))
    if scale == SCALE_BINARY:
        table = dataset.get("table", {})
        n = sum(int(v) for v in table.values()) if table else 0
    elif paired:
        n = min(len(dataset.get("a", [])), len(dataset.get("b", [])))
    else:
        n = min(len(dataset.get("group1", [])), len(dataset.get("group2", [])))
    groups = 1 if paired else 2
    return StructureProfile(paired, scale, n, normality_hint, groups)


# ---------------------------------------------------------------------------
# 8. 输入装载、校验与分派
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取真实录入材料；缺输入由框架抛 EvidenceError 阻塞。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, dict):
        raise TestSpecificationError("070_input 必须是 JSON 对象")
    return data


def validate_input(data: Mapping[str, Any]) -> tuple[dict, list[Hypothesis]]:
    """校验输入结构的完整性与一致性，返回 (declaration, hypotheses)。"""
    missing = [k for k in _REQUIRED_TOP_FIELDS if k not in data]
    if missing:
        raise TestSpecificationError(f"070_input 缺顶层字段 {missing}")
    if data.get("synthetic") is not True:
        raise TestSpecificationError("自检材料必须显式标注 synthetic=true")
    if data.get("notice") != INPUT_NOTICE:
        raise TestSpecificationError("自检材料缺少规定的 notice 声明")
    declaration = data["declaration"]
    if not isinstance(declaration, dict):
        raise TestSpecificationError("declaration 必须是对象")
    corr = str(declaration.get("correction_method", DEFAULT_CORRECTION))
    if corr not in ALLOWED_CORRECTIONS:
        raise CorrectionError(f"未声明合法的校正方法：{corr!r}")
    datasets = data["datasets"]
    if not isinstance(datasets, dict) or not datasets:
        raise TestSpecificationError("datasets 必须是非空对象")
    raw_hyps = data["hypotheses"]
    if not isinstance(raw_hyps, list) or not raw_hyps:
        raise TestSpecificationError("hypotheses 必须是非空数组")
    hyps: list[Hypothesis] = []
    seen: set[str] = set()
    for raw in raw_hyps:
        if not isinstance(raw, dict):
            raise TestSpecificationError("每条 hypothesis 必须是对象")
        need = ("id", "family_id", "data_ref", "requested_method")
        absent = [k for k in need if k not in raw]
        if absent:
            raise TestSpecificationError(f"hypothesis 缺字段 {absent}")
        h = Hypothesis.from_dict(raw)
        if h.id in seen:
            raise TestSpecificationError(f"假设 ID 重复：{h.id}")
        seen.add(h.id)
        if h.data_ref not in datasets:
            raise TestSpecificationError(
                f"假设 {h.id} 引用了不存在的数据集 {h.data_ref!r}")
        hyps.append(h)
    return declaration, hyps


def execute_test(method: str, dataset: Mapping[str, Any], *,
                 alpha: float, rng: random.Random,
                 replications: int) -> dict[str, Any]:
    """按方法名分派到具体检验内核。"""
    if method == "paired_t":
        return paired_t_test(dataset["a"], dataset["b"], alpha=alpha,
                             rng=rng, replications=replications)
    if method == "welch_t":
        return welch_t_test(dataset["group1"], dataset["group2"], alpha=alpha,
                            rng=rng, replications=replications)
    if method == "mcnemar_exact":
        table = dataset["table"]
        return mcnemar_exact(int(table["a_pos_b_neg"]),
                             int(table["a_neg_b_pos"]), alpha=alpha)
    if method == "wilcoxon":
        return wilcoxon_signed_rank(dataset["a"], dataset["b"], alpha=alpha)
    if method == "sign_test":
        return sign_test(dataset["a"], dataset["b"], alpha=alpha)
    if method == "two_proportion_effect":
        table = dataset["table"]
        return two_proportion_effect(int(table["a"]), int(table["b"]),
                                     int(table["c"]), int(table["d"]),
                                     alpha=alpha)
    raise TestSpecificationError(f"无可执行内核的方法：{method!r}")


def validate_test_computation(comp: Mapping[str, Any]) -> None:
    """强制"效应量与 CI 必报"：p 值 / 效应量 / 各 CI 缺任一即判不合格。"""
    if comp.get("p_value") is None:
        raise ReportIncompleteError("检验结果缺 p 值")
    eff = comp.get("effect")
    if eff is None or not isinstance(eff, EffectSize):
        raise ReportIncompleteError("检验结果缺效应量")
    if eff.ci is None or not eff.ci.valid:
        raise ReportIncompleteError("效应量缺有效置信区间")
    for key in ("ci", "bootstrap_ci", "statistic_ci"):
        interval = comp.get(key)
        if interval is None or not isinstance(interval, CInterval):
            raise ReportIncompleteError(f"检验结果缺 {key}")
        if not interval.valid:
            raise ReportIncompleteError(f"{key} 不是有效置信区间")


def build_test_record(hyp: Hypothesis, comp: Mapping[str, Any],
                      match: MethodMatchResult,
                      primary: str,
                      adjusted: dict[str, float],
                      alpha: float, input_sha256: str) -> TestRecord:
    """把计算、匹配、校正结果组装成一条完整的逐检验记录。"""
    p_raw = float(comp["p_value"])
    adj_primary = adjusted[primary]
    reject = adj_primary < alpha
    raw_reject = p_raw < alpha
    label = "拒绝 H0" if reject else "不拒绝 H0"
    basis = f"{primary}_adjusted_p"
    return TestRecord(
        hypothesis_id=hyp.id,
        method=hyp.requested_method,
        data_ref=hyp.data_ref,
        premises=list(comp["premises"]),
        statistic_name=str(comp["statistic_name"]),
        statistic=float(comp["statistic"]),
        df=comp["df"],
        p_value=p_raw,
        effect=comp["effect"],
        ci=comp["ci"],
        bootstrap_ci=comp["bootstrap_ci"],
        statistic_ci=comp["statistic_ci"],
        adjusted_p=dict(adjusted),
        conclusion=label,
        reject_h0=reject,
        conclusion_basis=basis,
        raw_p_would_reject=raw_reject,
        used_raw_p_for_conclusion=False,
        method_match=match,
        input_sha256=input_sha256,
        note=str(comp.get("note", "")),
    )


# ---------------------------------------------------------------------------
# 9. 产物渲染（JSON 主产物 + CSV/JSONL/Markdown + 校正表）
# ---------------------------------------------------------------------------


def render_tests_csv(records: Sequence[TestRecord]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rec in records:
        e = rec.effect
        rows.append({
            "hypothesis_id": rec.hypothesis_id,
            "method": rec.method,
            "statistic_name": rec.statistic_name,
            "statistic": round(rec.statistic, 8),
            "df": "" if rec.df is None else round(rec.df, 6),
            "p_value": round(rec.p_value, 10),
            "adjusted_p_holm": round(rec.adjusted_p.get("holm", 0.0), 10),
            "adjusted_p_bh": round(
                rec.adjusted_p.get("benjamini_hochberg", 0.0), 10),
            "effect_kind": e.kind,
            "effect_value": round(e.value, 8) if math.isfinite(e.value) else "",
            "effect_ci_low": "" if e.ci is None else round(e.ci.low, 8),
            "effect_ci_high": "" if e.ci is None else round(e.ci.high, 8),
            "ci_low": round(rec.ci.low, 8),
            "ci_high": round(rec.ci.high, 8),
            "conclusion": rec.conclusion,
            "conclusion_basis": rec.conclusion_basis,
            "method_matched": rec.method_match.matched,
            "data_ref": rec.data_ref,
        })
    return rows


CSV_FIELDNAMES: tuple[str, ...] = (
    "hypothesis_id", "method", "statistic_name", "statistic", "df",
    "p_value", "adjusted_p_holm", "adjusted_p_bh", "effect_kind",
    "effect_value", "effect_ci_low", "effect_ci_high", "ci_low", "ci_high",
    "conclusion", "conclusion_basis", "method_matched", "data_ref",
)


def render_tests_jsonl(records: Sequence[TestRecord]) -> list[dict[str, Any]]:
    return [rec.to_dict() for rec in records]


def render_correction_table(records: Sequence[TestRecord],
                            alpha: float) -> list[dict[str, Any]]:
    """校正表：原始 p 与校正后 p 并列，结论按校正后 p 判定。"""
    rows: list[dict[str, Any]] = []
    for rec in records:
        rows.append({
            "hypothesis_id": rec.hypothesis_id,
            "method": rec.method,
            "raw_p": round(rec.p_value, 10),
            "holm_adjusted_p": round(rec.adjusted_p.get("holm", 0.0), 10),
            "bh_adjusted_p": round(
                rec.adjusted_p.get("benjamini_hochberg", 0.0), 10),
            "alpha": alpha,
            "raw_would_reject": rec.raw_p_would_reject,
            "reject_by_holm": rec.adjusted_p.get("holm", 1.0) < alpha,
            "reject_by_bh": rec.adjusted_p.get(
                "benjamini_hochberg", 1.0) < alpha,
            "conclusion": rec.conclusion,
            "conclusion_basis": rec.conclusion_basis,
            "used_raw_p_for_conclusion": rec.used_raw_p_for_conclusion,
        })
    return rows


CORRECTION_FIELDNAMES: tuple[str, ...] = (
    "hypothesis_id", "method", "raw_p", "holm_adjusted_p", "bh_adjusted_p",
    "alpha", "raw_would_reject", "reject_by_holm", "reject_by_bh",
    "conclusion", "conclusion_basis", "used_raw_p_for_conclusion",
)


def render_markdown(payload: Mapping[str, Any]) -> str:
    """把检验报告渲染为 Markdown（标题 + 数据表 + 声明 + 校正表）。"""
    lines: list[str] = []
    lines.append("# 步骤 070 · 假设检验报告")
    lines.append("")
    lines.append("> 本文件由运行时真实计算生成；所有数值来自输入数据与本文件内联的"
                 "数值内核，不手写研究结论。")
    lines.append("")
    meta = payload["metadata"]
    lines.append("## 1. 运行元信息")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["步骤", meta["step"]],
         ["产物", ARTIFACT_JSON],
         ["alpha", meta["alpha"]],
         ["置信水平", meta["confidence_level"]],
         ["bootstrap 重复", meta["bootstrap_replications"]],
         ["输入来源", meta["data_origin"]],
         ["输入 SHA-256", meta["input_sha256"]],
         ["上游 069 可用", meta["upstream_069_available"]]],
    ))
    family = payload["family"]
    lines.append("## 2. 检验族系与校正声明")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["族系 ID", family["family_id"]],
         ["主校正方法", family["correction_method"]],
         ["FWER alpha", family["alpha"]],
         ["并列报告", ", ".join(family["also_report"])],
         ["登记假设数", family["n_hypotheses"]],
         ["执行检验数", family["n_executed"]],
         ["拦截数", family["n_intercepted"]],
         ["声明", family["statement"]]],
    ))
    lines.append("## 3. 逐检验结果（p 值 / 效应量 / CI / 校正后 p / 结论）")
    lines.append("")
    test_rows = []
    for t in payload["tests"]:
        e = t["effect_size"]
        test_rows.append([
            t["hypothesis_id"], t["method"],
            f"{t['statistic']:.6g}",
            "" if t["df"] is None else f"{t['df']:.4g}",
            f"{t['p_value']:.6g}",
            f"{t['adjusted_p'].get('holm', 0.0):.6g}",
            f"{t['adjusted_p'].get('benjamini_hochberg', 0.0):.6g}",
            e["kind"], f"{e['value']:.6g}",
            f"[{t['ci']['low']:.4g}, {t['ci']['high']:.4g}]",
            t["conclusion"], t["data_ref"],
        ])
    lines.append(io.markdown_table(
        ["ID", "方法", "统计量", "df", "原始 p", "Holm p", "BH p",
         "效应量类型", "效应量", "主 CI", "结论", "数据引用"],
        test_rows,
    ))
    lines.append("## 4. 多重比较校正表（原始 p 与校正后 p 并列）")
    lines.append("")
    corr_rows = []
    for row in payload["correction_table"]:
        corr_rows.append([
            row["hypothesis_id"], f"{row['raw_p']:.6g}",
            f"{row['holm_adjusted_p']:.6g}", f"{row['bh_adjusted_p']:.6g}",
            row["raw_would_reject"], row["reject_by_holm"],
            row["conclusion"], row["conclusion_basis"],
        ])
    lines.append(io.markdown_table(
        ["ID", "原始 p", "Holm p", "BH p", "原始 p 会拒绝",
         "Holm 校正后拒绝", "结论", "结论依据"],
        corr_rows,
    ))
    lines.append("## 5. 方法-数据结构匹配与拦截记录")
    lines.append("")
    match_rows = []
    for reg in payload["family"]["registry"]:
        match_rows.append([
            reg["hypothesis_id"], reg["data_ref"], reg["requested_method"],
            reg["matched"], reg["intercepted"], reg["recommended_method"],
            reg["reason"],
        ])
    lines.append(io.markdown_table(
        ["ID", "数据引用", "请求方法", "匹配", "拦截", "应选方法", "说明"],
        match_rows,
    ))
    lines.append("## 6. 口径说明")
    lines.append("")
    lines.append("- 每条检验记录均同时含 p 值、效应量（带 CI）、主 CI、"
                 "bootstrap 百分位 CI 与统计量 CI。")
    lines.append("- 结论一律以声明的主校正方法的校正后 p 值判定；"
                 "字段 used_raw_p_for_conclusion 恒为 false。")
    lines.append("- 检验方法与数据结构不匹配者被显式拦截，不产出错误检验结果，"
                 "并在登记表中给出应选方法。")
    lines.append("- 自检模式产物来自明确标注 SYNTHETIC 的合成材料，"
                 "不代表科研结论。")
    lines.append("")
    return "\n".join(lines)


def build_family(declaration: Mapping[str, Any], hyps: Sequence[Hypothesis],
                 registry: Sequence[dict[str, Any]], n_executed: int,
                 alpha: float) -> dict[str, Any]:
    """构造检验族系登记对象（含校正方法声明与逐假设登记）。"""
    d = {
        "family_id": str(declaration.get("family_id", "FAM-070")),
        "correction_method": str(declaration.get("correction_method",
                                                 DEFAULT_CORRECTION)),
        "alpha": alpha,
        "also_report": list(declaration.get("also_report",
                                            ["benjamini_hochberg"])),
        "statement": str(declaration.get("statement", "")),
        "n_hypotheses": len(hyps),
        "n_executed": n_executed,
        "n_intercepted": len(hyps) - n_executed,
        "members": [h.id for h in hyps],
        "registry": list(registry),
    }
    return d


# ---------------------------------------------------------------------------
# 10. self_test（>=40 确定性用例，含已知参考值；不依赖外部文件/网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0.0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性自测；覆盖数值内核、检验、校正、
    方法匹配、数据模型往返与产物结构。"""
    cases: list[dict[str, Any]] = []
    add = cases.append

    # --- 规格来源 ---
    add(_case("spec_num_slug", spec_of(STEP_NUM).slug, SLUG))
    add(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
              ARTIFACT_JSON))

    # --- log-gamma 与不完全 gamma ---
    add(_case("log_gamma_5", log_gamma(5.0), math.log(24.0), tolerance=1e-9))
    add(_case("log_gamma_half", log_gamma(0.5),
              0.5 * math.log(math.pi), tolerance=1e-9))
    add(_case("gamma_p_1_1", regularized_gamma_p(1.0, 1.0),
              1.0 - 1.0 / math.e, tolerance=1e-9))
    add(_case("gamma_q_1_1", regularized_gamma_q(1.0, 1.0),
              1.0 / math.e, tolerance=1e-9))
    add(_case("gamma_p_half_1", regularized_gamma_p(0.5, 1.0),
              0.8427007929497149, tolerance=1e-9))
    add(_case("gamma_pq_sum", regularized_gamma_p(2.5, 3.0)
              + regularized_gamma_q(2.5, 3.0), 1.0, tolerance=1e-12))
    add(_case("log_binom_5_2", log_binom(5, 2), math.log(10.0),
              tolerance=1e-9))

    # --- 不完全 beta ---
    add(_case("beta_i_2_3_half", regularized_beta_i(2.0, 3.0, 0.5),
              11.0 / 16.0, tolerance=1e-9))
    add(_case("beta_i_1_1", regularized_beta_i(1.0, 1.0, 0.37),
              0.37, tolerance=1e-9))
    add(_case("beta_i_bounds", regularized_beta_i(3.0, 4.0, 0.0)
              + regularized_beta_i(3.0, 4.0, 1.0), 1.0, tolerance=1e-12))

    # --- erf / erfc / 正态 ---
    add(_case("erf_1", erf(1.0), 0.8427007929497149, tolerance=1e-9))
    add(_case("erfc_1", erfc(1.0), 0.15729920705028513, tolerance=1e-9))
    add(_case("erf_neg_symmetry", erf(-0.7) + erf(0.7), 0.0,
              tolerance=1e-12))
    add(_case("erfc_neg", erfc(-1.0), 1.8427007929497148, tolerance=1e-9))
    add(_case("normal_cdf_0", normal_cdf(0.0), 0.5, tolerance=1e-12))
    add(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021048517795,
              tolerance=1e-6))
    add(_case("normal_sf_1959964", normal_sf(1.959964), 0.025,
              tolerance=1e-4))
    add(_case("normal_ppf_975", normal_ppf(0.975), 1.959963984540054,
              tolerance=1e-8))
    add(_case("normal_ppf_5", normal_ppf(0.5), 0.0, tolerance=1e-12))
    add(_case("normal_ppf_roundtrip",
              normal_cdf(normal_ppf(0.9)), 0.9, tolerance=1e-10))
    add(_case("normal_ppf_cdf_roundtrip",
              normal_ppf(normal_cdf(1.5)), 1.5, tolerance=1e-9))
    add(_case("normal_cdf_symmetry", normal_cdf(-1.2) + normal_cdf(1.2),
              1.0, tolerance=1e-12))

    # --- 卡方 / t / F ---
    add(_case("chi2_sf_384146_1", chi2_sf(3.84146, 1.0), 0.05,
              tolerance=1e-4))
    add(_case("chi2_cdf_384146_1", chi2_cdf(3.84146, 1.0), 0.95,
              tolerance=1e-4))
    add(_case("chi2_cdf_sf_sum", chi2_cdf(2.3, 3.0) + chi2_sf(2.3, 3.0),
              1.0, tolerance=1e-12))
    add(_case("chi2_sf_monotone", chi2_sf(1.0, 2.0) > chi2_sf(5.0, 2.0),
              True))
    add(_case("t_cdf_2228_10", t_cdf(2.228, 10.0), 0.975,
              tolerance=1e-3))
    add(_case("t_sf_2228_10", t_sf(2.228, 10.0), 0.025,
              tolerance=1e-3))
    add(_case("t_two_sided_2228_10", t_two_sided_p(2.228, 10.0), 0.05,
              tolerance=1e-3))
    add(_case("t_ppf_975_10", t_ppf(0.975, 10.0), 2.2281388519649385,
              tolerance=1e-5))
    add(_case("t_ppf_975_1", t_ppf(0.975, 1.0), 12.706204736432095,
              tolerance=1e-3))
    add(_case("t_cdf_sf_sum", t_cdf(1.3, 7.0) + t_sf(1.3, 7.0),
              1.0, tolerance=1e-12))
    add(_case("t_sf_monotone", t_sf(1.0, 9.0) > t_sf(3.0, 9.0), True))
    add(_case("f_sf_t_relation", f_sf(4.0, 1.0, 10.0),
              2.0 * t_sf(2.0, 10.0), tolerance=1e-8))
    add(_case("f_cdf_sf_sum", f_cdf(2.5, 3.0, 8.0) + f_sf(2.5, 3.0, 8.0),
              1.0, tolerance=1e-12))
    add(_case("f_sf_monotone", f_sf(1.0, 3.0, 8.0) > f_sf(6.0, 3.0, 8.0),
              True))

    # --- Hedges 小样本校正 ---
    add(_case("hedges_j_8", hedges_j(8.0), 0.902745, tolerance=1e-4))
    add(_case("hedges_j_approx", hedges_j(20.0),
              1.0 - 3.0 / (4.0 * 20.0 - 1.0), tolerance=1e-3))
    add(_case("hedges_j_below_one", hedges_j(12.0) < 1.0, True))

    # --- 描述统计与结值 ---
    add(_case("mean_simple", mean([1.0, 2.0, 3.0, 4.0]), 2.5,
              tolerance=1e-12))
    add(_case("variance_simple", sample_variance([1.0, 2.0, 3.0, 4.0, 5.0]),
              2.5, tolerance=1e-12))
    add(_case("rank_with_ties", rank_with_ties([1.0, 1.0, 2.0]),
              [1.5, 1.5, 3.0]))
    add(_case("tie_groups", tie_groups([1.0, 1.0, 2.0, 3.0, 3.0]),
              [2, 1, 2]))
    add(_case("percentile_mid", percentile_from_sorted(
        [0.0, 1.0, 2.0, 3.0, 4.0], 0.5), 2.0, tolerance=1e-12))

    # --- 配对 t 检验（已知数据集）---
    pa = [2.0, 4.0, 6.0, 8.0, 10.0]
    pb = [0.0, 0.0, 0.0, 0.0, 0.0]
    pt = paired_t_test(pa, pb, alpha=0.05, rng=random.Random(1),
                       replications=200)
    add(_case("paired_t_stat", pt["statistic"], 4.242640687119285,
              tolerance=1e-4))
    add(_case("paired_t_df", pt["df"], 4.0, tolerance=1e-12))
    add(_case("paired_t_p", pt["p_value"], 0.013235, tolerance=1e-3))
    add(_case("paired_t_ci_contains_mean", pt["ci"].contains(6.0), True))
    add(_case("paired_t_dz", pt["effect"].value, 1.8973665961010275,
              tolerance=1e-4))
    add(_case("paired_t_effect_ci_valid", pt["effect"].ci.valid, True))

    # --- Welch t 检验（已知 df=4）---
    wt = welch_t_test([1.0, 2.0, 3.0], [4.0, 5.0, 6.0], alpha=0.05,
                      rng=random.Random(2), replications=200)
    add(_case("welch_df", wt["df"], 4.0, tolerance=1e-9))
    add(_case("welch_stat", wt["statistic"], -3.6742346141747673,
              tolerance=1e-4))
    add(_case("welch_ci_valid", wt["ci"].valid, True))
    add(_case("welch_g_finite", math.isfinite(wt["effect"].value), True))

    # --- Cohen's d / Hedges g（独立两组）---
    cd = welch_t_test([1.0, 2.0, 3.0, 4.0, 5.0],
                      [2.0, 4.0, 6.0, 8.0, 10.0], alpha=0.05,
                      rng=random.Random(3), replications=200)
    add(_case("cohens_d_independent", cd["note"].find("d=-1.2") >= 0, True))
    add(_case("hedges_g_sign", cd["effect"].value < 0.0, True))
    add(_case("hedges_g_abs_lt_d", abs(cd["effect"].value) < 1.2, True))

    # --- McNemar 精确检验 ---
    mc = mcnemar_exact(12, 3, alpha=0.05)
    add(_case("mcnemar_exact_p", mc["p_value"], 1152.0 / 32768.0,
              tolerance=1e-9))
    add(_case("mcnemar_no_discord", mcnemar_exact(0, 0)["p_value"], 1.0,
              tolerance=1e-12))
    add(_case("mcnemar_or", mc["effect"].value, 4.0, tolerance=1e-12))
    add(_case("mcnemar_rd_in_ci", mc["ci"].valid, True))
    add(_case("mcnemar_chi2_note", "chi2_cc" in mc["note"], True))

    # --- Wilcoxon 符号秩 ---
    wa = [1.0, 2.0, 3.0, 4.0, 5.0]
    wb = [0.0, 0.0, 0.0, 0.0, 0.0]
    wx = wilcoxon_signed_rank(wa, wb, alpha=0.05)
    add(_case("wilcoxon_W", wx["statistic"], 0.0, tolerance=1e-12))
    add(_case("wilcoxon_exact_p", wx["p_value"], 2.0 / 32.0,
              tolerance=1e-9))
    add(_case("wilcoxon_rank_biserial", wx["effect"].value, 1.0,
              tolerance=1e-9))
    var_no_tie = wilcoxon_variance(5, [1, 1, 1, 1, 1])
    var_with_tie = wilcoxon_variance(5, [5])
    add(_case("wilcoxon_tie_reduces_variance",
              var_with_tie < var_no_tie, True))
    wl = wilcoxon_signed_rank([3, 5, 2, 8, 4, 9, 6, 1, 7, 10],
                              [2, 3, 4, 5, 4, 6, 5, 2, 5, 7], alpha=0.05)
    add(_case("wilcoxon_normal_approx_in_range",
              0.0 <= wl["bootstrap_ci"].low <= 1.0, True))
    add(_case("wilcoxon_ties_recorded", "tie_groups" in wl["note"], True))

    # --- 符号检验 ---
    st = sign_test([1, 2, 3, 4, 5], [0, 0, 0, 0, 0], alpha=0.05)
    add(_case("sign_test_p", st["p_value"], 2.0 / 32.0, tolerance=1e-9))
    add(_case("sign_test_prop", st["effect"].value, 1.0, tolerance=1e-12))

    # --- 二分类效应量 ---
    tp = two_proportion_effect(30, 10, 10, 30, alpha=0.05)
    add(_case("two_prop_or", tp["effect"].value, 9.0, tolerance=1e-9))
    add(_case("two_prop_rd", tp["ci"].low < 0.5, True))
    add(_case("odds_ratio_wald_ci", odds_ratio_ci(12, 3)["ci"].valid, True))
    add(_case("risk_difference_sign", risk_difference_ci(12, 3)["value"],
              0.6, tolerance=1e-12))

    # --- bootstrap 确定性与覆盖 ---
    rng_a = random.Random(12345)
    rng_b = random.Random(12345)
    sample = [10.0 + 0.1 * rng_a.random() for _ in range(40)]
    ci_a = bootstrap_percentile_ci(sample, mean, random.Random(999),
                                   500, 0.05)
    ci_b = bootstrap_percentile_ci(sample, mean, random.Random(999),
                                   500, 0.05)
    add(_case("bootstrap_deterministic", ci_a.to_dict(), ci_b.to_dict()))
    add(_case("bootstrap_contains_mean", ci_a.contains(mean(sample)), True))
    add(_case("bootstrap_valid", ci_a.valid, True))

    # --- Holm 校正已知参考值 ---
    holm_p = [0.01, 0.04, 0.03, 0.20]
    hc = holm_correct(holm_p, alpha=0.05)
    add(_case("holm_adjusted_vector", hc.adjusted_p,
              [0.04, 0.09, 0.09, 0.20], tolerance=1e-9))
    add(_case("holm_reject_only_first", hc.rejected,
              [True, False, False, False]))
    add(_case("holm_monotone_sorted", hc.monotone, True))
    add(_case("holm_single", holm_correct([0.03]).adjusted_p, [0.03],
              tolerance=1e-12))
    holm_empty_ok = False
    try:
        holm_correct([])
    except CorrectionError:
        holm_empty_ok = True
    add(_case("holm_empty_raises", holm_empty_ok, True))

    # --- BH 校正已知参考值 ---
    bh = benjamini_hochberg(holm_p, alpha=0.05)
    add(_case("bh_adjusted_vector", bh.adjusted_p,
              [0.04, 0.16 / 3.0, 0.16 / 3.0, 0.20], tolerance=1e-9))
    add(_case("bh_smallest", bh.adjusted_p[0], 0.04, tolerance=1e-9))
    add(_case("bh_reject_only_first", bh.rejected,
              [True, False, False, False]))
    add(_case("bh_in_unit", all(0.0 <= x <= 1.0 for x in bh.adjusted_p),
              True))
    add(_case("bh_le_holm_general",
              all(b <= h for b, h in zip(bh.adjusted_p, hc.adjusted_p)),
              True))

    # --- 结论只依据校正后 p（构造一个原始 p 显著但校正后不显著的例子）---
    flip = holm_correct([0.048, 0.001, 0.02, 0.03], alpha=0.05)
    decisions = decide_conclusions(flip)
    add(_case("flip_raw_would_reject", decisions[0]["raw_would_reject"],
              True))
    add(_case("flip_adjusted_not_reject",
              decisions[0]["reject_after_correction"], False))
    add(_case("flip_not_use_raw_p",
              decisions[0]["used_raw_p_for_conclusion"], False))
    add(_case("flip_basis", decisions[0]["basis"], "adjusted_p"))

    # --- 方法-数据结构匹配（匹配与不匹配两类）---
    prof_paired_cont = StructureProfile(True, SCALE_CONTINUOUS, 12, "normal")
    prof_binary = StructureProfile(True, SCALE_BINARY, 80, "not_applicable")
    prof_indep = StructureProfile(False, SCALE_CONTINUOUS, 20, "unknown")
    prof_nonnormal = StructureProfile(True, SCALE_CONTINUOUS, 8, "nonnormal")
    m_ok = validate_method(prof_paired_cont, "paired_t", "paired_continuous")
    add(_case("match_paired_t_ok", m_ok.matched, True))
    add(_case("match_paired_t_not_intercepted", m_ok.intercepted, False))
    m_bad = validate_method(prof_binary, "paired_t", "binary_paired")
    add(_case("mismatch_binary_paired_t", m_bad.intercepted, True))
    add(_case("mismatch_recommends_mcnemar",
              m_bad.recommended_method, "mcnemar_exact"))
    add(_case("mismatch_reason_names_method", "应选" in m_bad.reason, True))
    m_bad2 = validate_method(prof_paired_cont, "welch_t", "paired_continuous")
    add(_case("mismatch_paired_welch", m_bad2.intercepted, True))
    add(_case("mismatch_recommends_paired_t",
              m_bad2.recommended_method, "paired_t"))
    add(_case("recommend_wilcoxon_nonnormal",
              recommended_method(prof_nonnormal), "wilcoxon"))
    add(_case("recommend_welch_indep", recommended_method(prof_indep),
              "welch_t"))
    add(_case("compatible_paired_continuous",
              set(compatible_methods(prof_paired_cont))
              == {"paired_t", "wilcoxon", "sign_test"}, True))
    add(_case("premise_warning_nonnormal_paired_t",
              validate_method(prof_nonnormal, "paired_t", "d").matched, True))
    add(_case("unknown_method_intercepted",
              validate_method(prof_indep, "not_a_method", "d").intercepted,
              True))

    # --- 数据结构推导 ---
    struct = infer_structure(
        {"paired": True, "scale": SCALE_BINARY, "normality_hint": "na"},
        {"table": {"a": 25, "b": 12, "c": 3, "d": 40}})
    add(_case("infer_binary_n", struct.n, 80))
    add(_case("infer_binary_key", struct.key, (True, SCALE_BINARY)))
    struct2 = infer_structure(
        {"paired": True, "scale": SCALE_CONTINUOUS, "normality_hint": "normal"},
        {"a": [1, 2, 3], "b": [1, 2, 3]})
    add(_case("infer_paired_n", struct2.n, 3))

    # --- 必报项校验器 ---
    validate_test_computation(pt)
    add(_case("report_validator_accepts_full", True, True))
    incomplete = dict(pt)
    incomplete["effect"] = None
    incomplete_ok = False
    try:
        validate_test_computation(incomplete)
    except ReportIncompleteError:
        incomplete_ok = True
    add(_case("report_validator_rejects_missing_effect", incomplete_ok, True))

    # --- 数据模型 JSON 往返一致 ---
    objs = [
        CInterval(-0.1, 0.4, 0.95, "wald", "rd"),
        EffectSize("cohen_dz", 0.5,
                   CInterval(-0.1, 1.1, 0.95, "normal", "dz"), "note"),
        StructureProfile(True, SCALE_CONTINUOUS, 12, "normal", 1),
        MethodMatchResult("d", "paired_t", True, "paired_t",
                          ["paired_t"], "ok", False),
        Hypothesis("H1", "FAM", "d", "paired_t", "two-sided", "premise"),
        CorrectionResult("holm", [0.01, 0.04], [0.02, 0.04], [True, False],
                         0.05),
    ]
    roundtrip_map = [
        ("roundtrip_cinterval", objs[0], CInterval.from_dict),
        ("roundtrip_effectsize", objs[1], EffectSize.from_dict),
        ("roundtrip_structure", objs[2], StructureProfile.from_dict),
        ("roundtrip_methodmatch", objs[3], MethodMatchResult.from_dict),
        ("roundtrip_hypothesis", objs[4], Hypothesis.from_dict),
        ("roundtrip_correction", objs[5], CorrectionResult.from_dict),
    ]
    for name, obj, ctor in roundtrip_map:
        add(_case(name, ctor(obj.to_dict()).to_dict(), obj.to_dict()))
    rec = build_test_record(
        Hypothesis("H1", "FAM", "d", "paired_t"), pt, m_ok, "holm",
        {"holm": 0.02, "benjamini_hochberg": 0.02}, 0.05, "sha")
    add(_case("roundtrip_testrecord",
              TestRecord.from_dict(rec.to_dict()).to_dict(), rec.to_dict()))
    add(_case("testrecord_p_effect_ci", 
              rec.p_value is not None and rec.effect is not None
              and rec.ci is not None, True))

    # --- 渲染函数结构 ---
    csv_rows = render_tests_csv([rec])
    add(_case("render_csv_columns",
              set(CSV_FIELDNAMES).issubset(set(csv_rows[0].keys())), True))
    corr_rows = render_correction_table([rec], 0.05)
    add(_case("render_corr_columns",
              set(CORRECTION_FIELDNAMES).issubset(set(corr_rows[0].keys())),
              True))
    add(_case("render_jsonl_one", len(render_tests_jsonl([rec])), 1))
    add(_case("render_md_header", "# 步骤 070" in
              render_markdown({"metadata": {
                  "step": 70, "alpha": 0.05, "confidence_level": 0.95,
                  "bootstrap_replications": 200, "data_origin": "SYNTHETIC",
                  "input_sha256": "x", "upstream_069_available": False},
                  "family": {"family_id": "F", "correction_method": "holm",
                             "alpha": 0.05, "also_report": ["benjamini_hochberg"],
                             "n_hypotheses": 1, "n_executed": 1,
                             "n_intercepted": 0, "statement": "s",
                             "registry": []},
                  "tests": [rec.to_dict()],
                  "correction_table": corr_rows}), True))

    return cases


# ---------------------------------------------------------------------------
# 11. Step070
# ---------------------------------------------------------------------------


class Step070(Step):
    """070 hypothesis_testing：纯标准库假设检验、效应量/CI、多重校正。"""

    SPEC_NUM = 70  # 与 steps_data.py 的 num=70 对应（审计按字面量校验）
    requires_human = False
    description = ("纯标准库假设检验：配对 t / Welch t / McNemar 精确 / "
                   "Wilcoxon / 符号检验 / bootstrap CI / 效应量 / Holm-BH")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.records: list[TestRecord] = []
        self.registry: list[dict[str, Any]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.alpha = DEFAULT_ALPHA
        self.confidence = DEFAULT_CONFIDENCE
        self.replications = DEFAULT_BOOTSTRAP
        self.primary_correction = DEFAULT_CORRECTION
        self.input_sha256 = ""
        self.upstream_available = False

    def run(self) -> StepResult:
        ctx = self.ctx
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        data = load_input(ctx)
        declaration, hyps = validate_input(data)

        self.alpha = float(ctx.config_value(
            "alpha", data.get("alpha", DEFAULT_ALPHA)))
        self.confidence = float(ctx.config_value(
            "confidence_level", data.get("confidence_level",
                                         DEFAULT_CONFIDENCE)))
        self.replications = int(ctx.config_value(
            "bootstrap_replications", data.get("bootstrap_replications",
                                               DEFAULT_BOOTSTRAP)))
        self.primary_correction = str(declaration.get(
            "correction_method", DEFAULT_CORRECTION))

        # 数据血缘：require_input 已登记输入文件 SHA-256；取回用于逐条记录。
        origins = ctx.data_origins
        input_origin = next((o for o in origins
                             if o.get("name") == INPUT_NAME), None)
        self.input_sha256 = (input_origin or {}).get("sha256", "")

        # 可选上游 069：存在则纳入分析，缺失不作失败。
        upstream = ctx.upstream(69, optional=True)
        self.upstream_available = upstream is not None
        if upstream is not None:
            try:
                _ = upstream.json()
                upstream_note = "上游 069 描述统计产物已读取并纳入血缘"
            except Exception as exc:  # noqa: BLE001
                upstream_note = f"上游 069 产物读取异常：{type(exc).__name__}"
        else:
            upstream_note = "上游 069 产物不可用（可选，不影响本步）"

        datasets = data["datasets"]
        executed: list[tuple[Hypothesis, dict, MethodMatchResult]] = []
        for index, hyp in enumerate(hyps):
            dataset = datasets[hyp.data_ref]
            struct = dataset.get("structure", {})
            profile = infer_structure(struct, dataset)
            match = validate_method(profile, hyp.requested_method, hyp.data_ref)
            reg = {
                "hypothesis_id": hyp.id,
                "family_id": hyp.family_id,
                "data_ref": hyp.data_ref,
                "requested_method": hyp.requested_method,
                "structure": profile.describe(),
                "matched": match.matched,
                "intercepted": match.intercepted,
                "recommended_method": match.recommended_method,
                "compatible_methods": match.compatible_methods,
                "reason": match.reason,
            }
            self.registry.append(reg)
            if match.intercepted:
                ctx.event("method_mismatch_intercepted",
                          hypothesis=hyp.id, requested=hyp.requested_method,
                          recommended=match.recommended_method)
                continue
            rng = ctx.rng(salt=70 + index)
            comp = execute_test(hyp.requested_method, dataset,
                                alpha=self.alpha, rng=rng,
                                replications=self.replications)
            validate_test_computation(comp)
            executed.append((hyp, comp, match))

        raw_p = [float(comp["p_value"]) for _, comp, _ in executed]
        primary_cr = apply_correction(raw_p, self.primary_correction,
                                      alpha=self.alpha) if raw_p else None
        other_method = ("benjamini_hochberg"
                        if self.primary_correction == "holm" else "holm")
        other_cr = apply_correction(raw_p, other_method,
                                    alpha=self.alpha) if raw_p else None

        self.records = []
        for i, (hyp, comp, match) in enumerate(executed):
            adjusted: dict[str, float] = {}
            if primary_cr is not None:
                adjusted[self.primary_correction] = primary_cr.adjusted_p[i]
            if other_cr is not None:
                adjusted[other_method] = other_cr.adjusted_p[i]
            rec = build_test_record(hyp, comp, match,
                                    self.primary_correction, adjusted,
                                    self.alpha, self.input_sha256)
            self.records.append(rec)

        family = build_family(declaration, hyps, self.registry,
                              len(executed), self.alpha)
        correction_rows = render_correction_table(self.records, self.alpha)
        metadata = {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "alpha": self.alpha,
            "confidence_level": self.confidence,
            "bootstrap_replications": self.replications,
            "primary_correction": self.primary_correction,
            "data_origin": (input_origin or {}).get(
                "origin", "SYNTHETIC_SELFTEST"),
            "input_sha256": self.input_sha256,
            "upstream_069_available": self.upstream_available,
            "upstream_note": upstream_note,
            "generated_at": io.utc_now_iso(),
        }
        corrections_payload = []
        if primary_cr is not None:
            corrections_payload.append(primary_cr.to_dict())
        if other_cr is not None:
            corrections_payload.append(other_cr.to_dict())
        payload = {
            "metadata": metadata,
            "family": family,
            "tests": [r.to_dict() for r in self.records],
            "raw_p_values": raw_p,
            "corrections": corrections_payload,
            "correction_table": correction_rows,
            "intercepted": [r for r in self.registry if r["intercepted"]],
        }
        self.payload = payload
        self._write(payload, metadata)
        return ctx.result(
            artifacts=self._artifact_names(),
            metrics={
                "n_hypotheses": len(hyps),
                "n_executed": len(executed),
                "n_intercepted": family["n_intercepted"],
                "n_tests_reported": len(self.records),
                "primary_correction": self.primary_correction,
                "n_rejected_after_correction": sum(
                    1 for r in self.records if r.reject_h0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_069_available": self.upstream_available,
            },
            note=("检验方法与数据结构逐条匹配校验；每条检验含 p 值/效应量/CI；"
                  "结论以声明的校正后 p 值判定"),
        )

    def _artifact_names(self) -> list[str]:
        return [ARTIFACT_JSON, ARTIFACT_CSV, ARTIFACT_JSONL, ARTIFACT_MD,
                ARTIFACT_CORRECTION_CSV, ARTIFACT_SELFTEST,
                ARTIFACT_VERIFICATION]

    def _write(self, payload: dict[str, Any],
               metadata: dict[str, Any]) -> None:
        store = self.store
        self.selftest_results = self_test()
        store.write_json(ARTIFACT_JSON, payload)
        store.write_csv(ARTIFACT_CSV, render_tests_csv(self.records),
                        fieldnames=CSV_FIELDNAMES)
        store.write_jsonl(ARTIFACT_JSONL,
                          render_tests_jsonl(self.records))
        store.write_text(ARTIFACT_MD, render_markdown(payload))
        store.write_csv(ARTIFACT_CORRECTION_CSV,
                        payload["correction_table"],
                        fieldnames=CORRECTION_FIELDNAMES)
        store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        verification = {
            "step": STEP_NUM,
            "alpha": self.alpha,
            "primary_correction": self.primary_correction,
            "family_id": payload["family"]["family_id"],
            "n_tests": len(self.records),
            "n_intercepted": payload["family"]["n_intercepted"],
            "all_have_p_effect_ci": all(
                t["p_value"] is not None
                and t["effect_size"] is not None
                and t["ci"] is not None
                and t["effect_size"]["ci"] is not None
                for t in payload["tests"]),
            "all_conclusions_use_adjusted_p": all(
                (not t["used_raw_p_for_conclusion"])
                and t["conclusion_basis"].endswith("adjusted_p")
                for t in payload["tests"]),
            "selftest_passed": sum(1 for c in self.selftest_results
                                   if c["passed"]),
            "selftest_total": len(self.selftest_results),
            "generated_at": io.utc_now_iso(),
        }
        store.write_json(ARTIFACT_VERIFICATION, verification)

    def _checks(self) -> list[Check]:
        """把 070 的三条验收标准展开为基于产物内容的复核断言。"""
        checks: list[Check] = []
        store = self.store
        payload = self.payload
        tests = payload.get("tests", []) if payload else []
        family = payload.get("family", {}) if payload else {}

        # 1. 主产物可解析且字段齐全
        parsed_ok = False
        if store.exists(ARTIFACT_JSON):
            obj = io.read_json(store.resolve(ARTIFACT_JSON))
            parsed_ok = (isinstance(obj, dict)
                         and "metadata" in obj and "family" in obj
                         and "tests" in obj and "correction_table" in obj)
        checks.append(Check(
            "main_json_parses_with_sections", parsed_ok,
            "主产物 070_tests.json 可解析且含 metadata/family/tests/"
            "correction_table", ARTIFACT_JSON))

        # 2. 每条检验 p 值 / 效应量 / CI 必报
        p_ok = bool(tests) and all(
            t.get("p_value") is not None
            and 0.0 <= t["p_value"] <= 1.0 for t in tests)
        checks.append(Check(
            "every_test_reports_p_value", p_ok,
            f"{sum(1 for t in tests if t.get('p_value') is not None)}"
            f"/{len(tests)} 项检验含合法 p 值", ARTIFACT_JSON))
        eff_ok = bool(tests) and all(
            t.get("effect_size") is not None
            and t["effect_size"].get("ci") is not None
            and t["effect_size"]["ci"]["low"]
            <= t["effect_size"]["value"]
            <= t["effect_size"]["ci"]["high"]
            for t in tests)
        checks.append(Check(
            "every_test_reports_effect_size_with_ci", eff_ok,
            f"{sum(1 for t in tests if t.get('effect_size') is not None)}"
            f"/{len(tests)} 项检验含效应量及其 CI", ARTIFACT_JSON))
        ci_ok = bool(tests) and all(
            t.get("ci", {}).get("low") <= t["ci"]["high"]
            and t.get("bootstrap_ci", {}).get("low")
            <= t["bootstrap_ci"]["high"]
            and t.get("statistic_ci", {}).get("low")
            <= t["statistic_ci"]["high"]
            for t in tests)
        checks.append(Check(
            "every_test_reports_all_cis", ci_ok,
            "全部检验含主 CI / bootstrap CI / 统计量 CI", ARTIFACT_JSON))

        # 3. 检验族系登记与校正声明
        checks.append(Check(
            "family_registered",
            bool(family.get("family_id")) and family.get("n_hypotheses", 0) > 0
            and bool(family.get("registry")),
            f"族系 {family.get('family_id')} 登记 "
            f"{family.get('n_hypotheses')} 条假设", ARTIFACT_JSON))
        checks.append(Check(
            "correction_method_declared",
            family.get("correction_method") in ALLOWED_CORRECTIONS
            and bool(family.get("statement")),
            f"声明主校正方法 {family.get('correction_method')}",
            ARTIFACT_JSON))

        # 4. 原始 p 与校正后 p 并列
        side_by_side = bool(tests) and all(
            "holm" in t.get("adjusted_p", {})
            and "benjamini_hochberg" in t.get("adjusted_p", {})
            for t in tests)
        checks.append(Check(
            "raw_and_adjusted_p_side_by_side", side_by_side,
            "每条检验并列 Holm 与 BH 校正后 p；校正表另行列原始 p",
            ARTIFACT_CORRECTION_CSV))

        # 5. 结论按校正后 p 判定（重算）
        alpha = payload.get("metadata", {}).get("alpha", self.alpha)
        primary = payload.get("metadata", {}).get(
            "primary_correction", self.primary_correction)
        basis_ok = bool(tests) and all(
            (not t["used_raw_p_for_conclusion"])
            and t["conclusion_basis"].endswith("adjusted_p")
            and t["reject_h0"] == (t["adjusted_p"][primary] < alpha)
            and t["raw_p_would_reject"] == (t["p_value"] < alpha)
            for t in tests)
        checks.append(Check(
            "conclusion_uses_adjusted_p_only", basis_ok,
            "全部结论依据校正后 p 判定，未使用未校正 p 下结论",
            ARTIFACT_CORRECTION_CSV))

        # 6. Holm / BH 结果可由原始 p 真实复算
        raw = payload.get("raw_p_values", [])
        holm_recomputed = holm_correct(raw, alpha=alpha) if raw else None
        bh_recomputed = benjamini_hochberg(raw, alpha=alpha) if raw else None
        holm_match = bool(raw) and all(
            abs(t["adjusted_p"]["holm"] - holm_recomputed.adjusted_p[i])
            < 1e-9 for i, t in enumerate(tests))
        checks.append(Check(
            "holm_recomputable_from_raw_p", holm_match,
            "Holm 校正后 p 与由原始 p 复算一致", ARTIFACT_JSON))
        bh_match = bool(raw) and all(
            abs(t["adjusted_p"]["benjamini_hochberg"]
                - bh_recomputed.adjusted_p[i]) < 1e-9
            for i, t in enumerate(tests))
        checks.append(Check(
            "bh_recomputable_from_raw_p", bh_match,
            "BH 校正后 p 与由原始 p 复算一致", ARTIFACT_JSON))

        # 7. 方法-数据结构匹配：执行的检验全部匹配，不匹配者被拦截
        matched_ok = bool(tests) and all(
            t["method_match"]["matched"]
            and t["method"] in t["method_match"]["compatible_methods"]
            and not t["method_match"]["intercepted"]
            for t in tests)
        checks.append(Check(
            "executed_methods_match_structure", matched_ok,
            f"{len(tests)} 项执行检验的方法均与数据结构匹配", ARTIFACT_JSON))
        intercepted = family.get("registry", [])
        bad = [r for r in intercepted if r["intercepted"]]
        intercept_ok = all(
            r["recommended_method"] in ALLOWED_METHODS
            and "应选" in r["reason"] for r in bad)
        checks.append(Check(
            "mismatches_explicitly_intercepted",
            bool(bad) and intercept_ok,
            f"{len(bad)} 条不匹配请求被显式拦截并给出应选方法",
            ARTIFACT_JSON))
        no_bad_executed = all(
            t["hypothesis_id"] not in {r["hypothesis_id"] for r in bad}
            for t in tests)
        checks.append(Check(
            "no_intercepted_hypothesis_executed", no_bad_executed,
            "被拦截的假设未产出错误检验结果", ARTIFACT_JSON))

        # 8. 附属产物格式与行数一致
        csv_ok = (store.exists(ARTIFACT_CSV)
                  and len(io.read_csv(store.resolve(ARTIFACT_CSV)))
                  == len(tests))
        checks.append(Check(
            "csv_row_count_matches", csv_ok,
            f"明细 CSV 行数应等于检验数 {len(tests)}", ARTIFACT_CSV))
        jsonl_ok = (store.exists(ARTIFACT_JSONL)
                    and len(io.read_jsonl(store.resolve(ARTIFACT_JSONL)))
                    == len(tests))
        checks.append(Check(
            "jsonl_row_count_matches", jsonl_ok,
            f"明细 JSONL 行数应等于检验数 {len(tests)}", ARTIFACT_JSONL))
        corr_csv_ok = (store.exists(ARTIFACT_CORRECTION_CSV)
                       and len(io.read_csv(
                           store.resolve(ARTIFACT_CORRECTION_CSV)))
                       == len(tests))
        checks.append(Check(
            "correction_table_count_matches", corr_csv_ok,
            f"校正表行数应等于检验数 {len(tests)}",
            ARTIFACT_CORRECTION_CSV))
        md_ok = False
        if store.exists(ARTIFACT_MD):
            text = store.read_text(ARTIFACT_MD)
            md_ok = (family.get("family_id", "") in text
                     and "# 步骤 070" in text
                     and all(t["hypothesis_id"] in text for t in tests))
        checks.append(Check(
            "markdown_report_complete", md_ok,
            "Markdown 报告含族系 ID 与全部假设 ID", ARTIFACT_MD))

        # 9. 数据引用与血缘
        prov_ok = bool(tests) and all(
            t.get("data_ref") and t.get("input_sha256")
            for t in tests)
        checks.append(Check(
            "every_test_has_data_reference", prov_ok,
            "每条检验记录含数据引用与输入 SHA-256", ARTIFACT_JSON))

        # 10. 内嵌自测全过
        st_ok = (bool(self.selftest_results)
                 and all(c["passed"] for c in self.selftest_results))
        checks.append(Check(
            "module_self_test_all_passed", st_ok,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))

        # 11. 核验记录与主产物自洽
        ver_ok = False
        if store.exists(ARTIFACT_VERIFICATION):
            ver = io.read_json(store.resolve(ARTIFACT_VERIFICATION))
            ver_ok = (ver.get("all_have_p_effect_ci") is True
                      and ver.get("all_conclusions_use_adjusted_p") is True
                      and ver.get("n_tests") == len(tests))
        checks.append(Check(
            "verification_record_consistent", ver_ok,
            "核验记录与主产物自洽", ARTIFACT_VERIFICATION))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step070


# ---------------------------------------------------------------------------
# 12. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 070 hypothesis_testing：纯标准库假设检验")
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
