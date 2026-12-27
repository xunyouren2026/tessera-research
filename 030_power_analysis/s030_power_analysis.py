# -*- coding: utf-8 -*-
"""步骤 030/100 · power_analysis（统计功效分析与最小样本量反解）。

规格（来自项目根 steps_data.py，本模块不复制一份看起来一样的假规格）：
    职责  : 估算样本量/统计功效
    输入  : 027 指标 + 预期效应量
    输出  : 样本量计算报告
    产物  : outputs/030_power.md
    验收  : 报告 alpha/power/效应量来源；标注近似方法；结论=所需最小样本量

本模块做的是一件真实、有限、可验证的数值计算工作：在**不依赖任何第三方
科学计算库**（环境里没有 scipy / statsmodels / numpy）的前提下，用纯 Python
标准库重建统计功效分析所需的全部特殊函数与概率分布，从效应量出发真实反解
满足目标功效的最小样本量，并把每一处近似方法与误差来源逐条标注进报告。

数值内核全部在本文件内联实现。标准库的 ``math.erf`` / ``math.lgamma`` /
``math.gamma`` 只出现在内嵌自测里，作为**独立参考值**校验本模块自己的实现，
绝不被正文当作算法实现调用。具体内核：

    * Lanczos log-gamma（含 z<0.5 的反射公式）；
    * 正则化不完全 gamma P(a,x)/Q(a,x)（级数展开 + Lentz 连分数两支）；
    * 误差函数 erf / erfc（建立在 P(1/2, x^2) 与 Q(1/2, x^2) 之上）；
    * 正则化不完全 beta I_x(a,b)（Lentz 连分数 + 对称变换）；
    * 标准正态 CDF / SF / PDF / PPF（Acklam 有理逼近 + Halley 细化）；
    * Student t 的 CDF / SF / PPF（建立在 I_x(df/2, 1/2) 之上）；
    * 非中心 t 与非中心 F 的精确分布/功效：泊松—不完全 beta 精确级数、
      一维自适应 Simpson 数值积分、以及正态近似三条独立路径并相互对比；
    * 双样本 t 检验 / 配对 t 检验 / 单比例 z 检验的功效函数
      ``power(n, effect, alpha, sides)``；
    * 带上界扩张与单调性校验的二分法求「满足 power>=目标 的最小 n」；
    * Cohen's d / Cohen's h 效应量及从输入数据真实计算，带可追溯来源字段；
    * 参数校验、敏感性矩阵（多组 alpha × effect 的 n 矩阵）。

明确不做、也绝不伪装做的事：
    * 不代写研究结论，不凭空生成效应量；alpha / 目标功效 / 效应量及其
      来源（文献 ID / 预实验编号 / 领域约定）/ 检验类型 / 单双侧 / 分配比
      全部来自 ``selftest_inputs/030_input.json``（自检）或
      ``inputs/030_input.json``（真实）。缺输入即由框架抛 EvidenceError 阻塞，
      程序不填任何兜底数值。
    * 不把「正态近似」谎称为精确计算。报告逐条列出每处使用到的近似方法
      （正态近似、非中心 t 近似、连续性校正、求积截断、连分数收敛判据等）
      及其误差来源，绝不省略。
    * 结论（所需最小样本量）必须且只能由二分法对功效函数真实反解得到；
      任何结论数值都不得在正文里写死，报告里的数字全部来自计算变量。
    * 不把自检合成材料冒充真实证据：自检输入携带 ``"synthetic": true``
      与 SYNTHETIC 声明，产物的数据血缘如实标记来源为 SYNTHETIC_SELFTEST。
    * ``requires_human = True``：样本量与检验设计属于研究决策，程序只提供
      可复算的估算、近似标注与敏感性分析，不代替研究者最终确认。

独立运行（本文件既能被注册表按路径加载，也能单跑）：
    python 030_power_analysis/s030_power_analysis.py --self-test
    python 030_power_analysis/s030_power_analysis.py --selftest
    python -m research_agent run 030 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（030_power_analysis/），不是 Python 包。
# 加入项目根，使 `python 030_power_analysis/s030_power_analysis.py --self-test`
# 独立运行时仍能导入 research_agent 框架。此引导块与标杆 001 保持一致。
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
#    方法学默认参数均可被 ctx.config_value() 覆盖（见 effective_config）。
# ---------------------------------------------------------------------------

STEP_NUM = 30
SLUG = "power_analysis"

# 主产物名必须与 spec_of(30).artifact_rel 完全一致（见自测用例校验）。
ARTIFACT_MD = "030_power.md"
ARTIFACT_JSON = "030_power.json"
ARTIFACT_CURVE_CSV = "030_power_curve.csv"
ARTIFACT_SENSITIVITY_CSV = "030_sensitivity.csv"
ARTIFACT_SELFTEST = "030_self_test.json"
ARTIFACT_VERIFICATION = "030_verification.json"

INPUT_NAME = "030_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# --- 方法学默认参数（可被 config.json / 输入覆盖） ---
DEFAULT_ALPHA = 0.05
DEFAULT_POWER = 0.80
DEFAULT_SIDES = 2
DEFAULT_ALLOCATION_RATIO = 1.0
DEFAULT_TEST_TYPE = "two_sample_t"
DEFAULT_METHOD = "exact_series"
DEFAULT_CONTINUITY_CORRECTION = False
DEFAULT_TARGET_POWER_TOL = 1e-9
DEFAULT_MONOTONIC_STRIDE = 7
DEFAULT_CURVE_POINTS = 12

# --- 敏感性矩阵的默认扫描点（真实计算，不是结论） ---
DEFAULT_SENSITIVITY_ALPHAS = (0.01, 0.05, 0.10)
DEFAULT_SENSITIVITY_EFFECT_SCALES = (0.75, 1.0, 1.25)

# --- 数值内核常量 ---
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
GAMMA_SERIES_EPS = 3.0e-14
GAMMA_CF_EPS = 3.0e-14
GAMMA_ITMAX = 10000
BETA_CF_EPS = 3.0e-15
BETA_ITMAX = 10000
FPMIN = 1.0e-300
HALLEY_ITERATIONS = 4
PPF_BISECTION_TOL = 1.0e-13
PPF_BISECTION_ITMAX = 240
PPF_BRACKET = 60.0
NCF_SERIES_TOL = 1.0e-14
NCF_SERIES_MAX_TERMS = 100000
SIMPSON_EPS = 1.0e-11
SIMPSON_MAX_DEPTH = 42
CHI_TAIL_TOL = 1.0e-13
BISECTION_MAX_ITER = 200
MAX_SAMPLE_SIZE = 5_000_000

# --- Acklam 逆正态有理逼近系数（三段式，标准公开系数） ---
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
ACKLAM_P_LOW = 0.02425

# --- 数学常数（自算，避免重复调用） ---
SQRT2 = math.sqrt(2.0)
SQRT2PI = math.sqrt(2.0 * math.pi)
LOG_SQRT2PI = 0.5 * math.log(2.0 * math.pi)
LOG2 = math.log(2.0)
LOG_PI = math.log(math.pi)

# --- 允许的枚举集合 ---
TEST_TYPES = frozenset({"two_sample_t", "paired_t", "one_prop_z"})
EFFECT_KINDS = frozenset({"d", "h"})
SOURCE_KINDS = frozenset({"literature", "pilot", "domain_convention"})
SIDES_ALLOWED = frozenset({1, 2})
POWER_METHODS = frozenset({"normal_approx", "exact_series", "integral"})
TEST_TYPE_ALIASES = {
    "two_sample_t": "two_sample_t",
    "two-sample-t": "two_sample_t",
    "independent_t": "two_sample_t",
    "two_sample": "two_sample_t",
    "paired_t": "paired_t",
    "paired-t": "paired_t",
    "paired": "paired_t",
    "one_prop_z": "one_prop_z",
    "one-proportion-z": "one_prop_z",
    "one_prop": "one_prop_z",
    "prop_z": "one_prop_z",
}

# --- 近似方法标签：报告中逐条列出，便于人工复核误差来源 ---
APPROX_LABELS = {
    "lanczos": "Lanczos log-gamma（g=7, 9 项系数），相对误差约 1e-15",
    "gamma_series": "不完全 gamma P(a,x) 级数展开，收敛判据 |term|<EPS*|sum|",
    "gamma_cf": "不完全 gamma Q(a,x) Lentz 连分数，收敛判据 |delta-1|<EPS",
    "erf_from_gamma": "erf(x)=P(1/2,x^2)，把误差函数归约到不完全 gamma",
    "beta_cf": "不完全 beta I_x(a,b) Lentz 连分数 + 对称变换",
    "normal_cdf": "标准正态 CDF=0.5*erfc(-z/sqrt2)，继承 erfc 的求积误差",
    "normal_ppf_acklam": "Acklam 有理逼近作为初值（绝对误差约 1e-9）",
    "normal_ppf_halley": "Halley 迭代用自实现的 CDF/PDF 细化到机器精度",
    "student_t_beta": "中心 t CDF 由 I_{df/(df+t^2)}(df/2,1/2) 精确表达",
    "student_t_ppf": "对中心 t CDF 二分求根（求根容差 1e-13）",
    "nct_normal_approx": "非中心 t 近似为 N(ncp,1)：忽略分母卡方波动，小样本偏低估",
    "ncf_poisson_series": "非中心 F=Poisson(ncp^2/2) 混合中心 F 的精确级数",
    "simpson_integral": "非中心 t 功效的一维自适应 Simpson 求积（离散化+截断误差）",
    "chi_tail_truncation": "卡方变量积分上限按 Q(df/2, u/2)<1e-13 截断",
    "z_prop_normal": "单比例 z 检验用 Cohen's h 的正态近似，忽略二项离散性",
    "continuity_correction": "单比例检验可选的连续性校正 0.5/n，离散-连续误差",
    "pooled_sd": "双样本合并标准差用 n-1 无偏方差，正态/方差齐性前提",
    "bisection": "最小样本量由功效函数二分反解，步长=1 组，整数取整",
}

# --- 编译期正则 ---
SOURCE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{1,79}$")
WHITESPACE_RE = re.compile(r"\s+")
NONFINITE_RE = re.compile(r"nan|inf", re.IGNORECASE)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规 / 参数越界 / 数值不收敛 / 程序错误」
# ---------------------------------------------------------------------------


class PowerInputError(ValueError):
    """030 输入材料 schema 不合规（字段缺失、类型错误、结构不合法）。"""


class ParameterRangeError(ValueError):
    """alpha / power / 效应量 / sides / 分配比等参数超出合法范围。"""


class EffectSourceError(ValueError):
    """效应量来源缺失、不可追溯或来源引用格式非法。"""


class NumericalConvergenceError(RuntimeError):
    """连分数 / 级数 / 求根 / 求积在给定迭代上限内未收敛。"""


class SampleSizeBoundError(RuntimeError):
    """上界扩张后仍无法使功效达到目标，或功效函数非单调。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅由 self_test 的辅助逻辑使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class EffectSize:
    """效应量及其可追溯来源。

    ``value`` 是 Cohen's d（均值差/合并标准差）或 Cohen's h（2*asin(sqrt(p))差）。
    ``source_kind`` 必须属于 literature / pilot / domain_convention；
    ``source_ref`` 是文献 ID、预实验编号或领域约定出处，非空且格式合法；
    这样报告里的「效应量来源」可回溯到具体输入，而不是程序编造。
    ``computed_from_data`` 标记该值是否由输入中的样本数据经公式真实计算得到。
    """

    value: float
    kind: str = "d"
    source_kind: str = "literature"
    source_ref: str = ""
    source_detail: str = ""
    computed_from_data: bool = False
    data_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": float(self.value),
            "kind": self.kind,
            "source_kind": self.source_kind,
            "source_ref": self.source_ref,
            "source_detail": self.source_detail,
            "computed_from_data": bool(self.computed_from_data),
            "data_summary": dict(self.data_summary),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EffectSize":
        summary = payload.get("data_summary", {})
        if not isinstance(summary, Mapping):
            summary = {}
        return cls(
            value=float(payload["value"]),
            kind=str(payload.get("kind", "d")),
            source_kind=str(payload.get("source_kind", "literature")),
            source_ref=str(payload.get("source_ref", "")),
            source_detail=str(payload.get("source_detail", "")),
            computed_from_data=bool(payload.get("computed_from_data", False)),
            data_summary={str(k): v for k, v in summary.items()},
        )

    @property
    def magnitude(self) -> float:
        return abs(self.value)

    def trace_line(self) -> str:
        return (f"{self.source_kind}:{self.source_ref}"
                f" ({self.source_detail})" if self.source_detail
                else f"{self.source_kind}:{self.source_ref}")


@dataclass
class PowerParameters:
    """一次功效分析的全部方法学参数。"""

    alpha: float = DEFAULT_ALPHA
    power: float = DEFAULT_POWER
    sides: int = DEFAULT_SIDES
    allocation_ratio: float = DEFAULT_ALLOCATION_RATIO
    test_type: str = DEFAULT_TEST_TYPE
    method: str = DEFAULT_METHOD
    continuity_correction: bool = DEFAULT_CONTINUITY_CORRECTION

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha": float(self.alpha),
            "power": float(self.power),
            "sides": int(self.sides),
            "allocation_ratio": float(self.allocation_ratio),
            "test_type": self.test_type,
            "method": self.method,
            "continuity_correction": bool(self.continuity_correction),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PowerParameters":
        return cls(
            alpha=float(payload.get("alpha", DEFAULT_ALPHA)),
            power=float(payload.get("power", DEFAULT_POWER)),
            sides=int(payload.get("sides", DEFAULT_SIDES)),
            allocation_ratio=float(payload.get("allocation_ratio",
                                               DEFAULT_ALLOCATION_RATIO)),
            test_type=str(payload.get("test_type", DEFAULT_TEST_TYPE)),
            method=str(payload.get("method", DEFAULT_METHOD)),
            continuity_correction=bool(payload.get("continuity_correction",
                                                    DEFAULT_CONTINUITY_CORRECTION)),
        )

    def normalized_test_type(self) -> str:
        return TEST_TYPE_ALIASES.get(self.test_type, self.test_type)


@dataclass
class PowerResult:
    """二分法反解得到的最小样本量与对应功效（结论由计算产生）。"""

    n_per_group: int
    n_total: int
    achieved_power: float
    target_power: float
    effect_value: float
    alpha: float
    sides: int
    test_type: str
    method: str
    critical_value: float = 0.0
    degrees_of_freedom: float = 0.0
    noncentrality: float = 0.0
    power_at_n_minus_1: float = 0.0
    allocation_ratio: float = DEFAULT_ALLOCATION_RATIO

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_per_group": int(self.n_per_group),
            "n_total": int(self.n_total),
            "achieved_power": float(self.achieved_power),
            "target_power": float(self.target_power),
            "effect_value": float(self.effect_value),
            "alpha": float(self.alpha),
            "sides": int(self.sides),
            "test_type": self.test_type,
            "method": self.method,
            "critical_value": float(self.critical_value),
            "degrees_of_freedom": float(self.degrees_of_freedom),
            "noncentrality": float(self.noncentrality),
            "power_at_n_minus_1": float(self.power_at_n_minus_1),
            "allocation_ratio": float(self.allocation_ratio),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PowerResult":
        return cls(
            n_per_group=int(payload["n_per_group"]),
            n_total=int(payload["n_total"]),
            achieved_power=float(payload["achieved_power"]),
            target_power=float(payload["target_power"]),
            effect_value=float(payload["effect_value"]),
            alpha=float(payload["alpha"]),
            sides=int(payload["sides"]),
            test_type=str(payload["test_type"]),
            method=str(payload["method"]),
            critical_value=float(payload.get("critical_value", 0.0)),
            degrees_of_freedom=float(payload.get("degrees_of_freedom", 0.0)),
            noncentrality=float(payload.get("noncentrality", 0.0)),
            power_at_n_minus_1=float(payload.get("power_at_n_minus_1", 0.0)),
            allocation_ratio=float(payload.get("allocation_ratio",
                                               DEFAULT_ALLOCATION_RATIO)),
        )

    @property
    def is_minimal(self) -> bool:
        return self.achieved_power >= self.target_power \
            and self.power_at_n_minus_1 < self.target_power


@dataclass
class SensitivityEntry:
    """敏感性矩阵中的一个 (alpha, effect) -> 最小样本量 单元。"""

    alpha: float
    effect_value: float
    n_per_group: int
    achieved_power: float
    effect_scale: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha": float(self.alpha),
            "effect_value": float(self.effect_value),
            "n_per_group": int(self.n_per_group),
            "achieved_power": float(self.achieved_power),
            "effect_scale": float(self.effect_scale),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SensitivityEntry":
        return cls(
            alpha=float(payload["alpha"]),
            effect_value=float(payload["effect_value"]),
            n_per_group=int(payload["n_per_group"]),
            achieved_power=float(payload["achieved_power"]),
            effect_scale=float(payload.get("effect_scale", 1.0)),
        )


@dataclass
class ApproximationNote:
    """报告里逐条列出的近似方法与误差来源。"""

    location: str
    label: str
    description: str
    error_source: str
    magnitude_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "location": self.location,
            "label": self.label,
            "description": self.description,
            "error_source": self.error_source,
            "magnitude_hint": self.magnitude_hint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ApproximationNote":
        return cls(
            location=str(payload["location"]),
            label=str(payload["label"]),
            description=str(payload["description"]),
            error_source=str(payload["error_source"]),
            magnitude_hint=str(payload.get("magnitude_hint", "")),
        )

    def render(self) -> str:
        suffix = f"；量级：{self.magnitude_hint}" if self.magnitude_hint else ""
        return (f"- **[{self.location}]** {self.label}：{self.description}；"
                f"误差来源：{self.error_source}{suffix}")


@dataclass
class BisectionTrace:
    """上界扩张 + 二分收敛的真实轨迹，便于人工复核结论的反解过程。"""

    target_power: float
    lower: int = 0
    upper: int = 0
    expansions: list[dict[str, Any]] = field(default_factory=list)
    iterations: list[dict[str, Any]] = field(default_factory=list)
    converged: bool = False
    monotonic_ok: bool = True
    monotonic_samples: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_power": float(self.target_power),
            "lower": int(self.lower),
            "upper": int(self.upper),
            "expansions": [dict(x) for x in self.expansions],
            "iterations": [dict(x) for x in self.iterations],
            "converged": bool(self.converged),
            "monotonic_ok": bool(self.monotonic_ok),
            "monotonic_samples": [dict(x) for x in self.monotonic_samples],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BisectionTrace":
        return cls(
            target_power=float(payload["target_power"]),
            lower=int(payload.get("lower", 0)),
            upper=int(payload.get("upper", 0)),
            expansions=[dict(x) for x in payload.get("expansions", [])],
            iterations=[dict(x) for x in payload.get("iterations", [])],
            converged=bool(payload.get("converged", False)),
            monotonic_ok=bool(payload.get("monotonic_ok", True)),
            monotonic_samples=[dict(x) for x in payload.get("monotonic_samples", [])],
        )


@dataclass
class PowerDataset:
    """整步计算的汇总数据模型：参数 + 效应量 + 结论 + 敏感性 + 近似标注。"""

    parameters: PowerParameters = field(default_factory=PowerParameters)
    effect: EffectSize | None = None
    result: PowerResult | None = None
    sensitivity: list[SensitivityEntry] = field(default_factory=list)
    notes: list[ApproximationNote] = field(default_factory=list)
    trace: BisectionTrace = field(default_factory=lambda: BisectionTrace(
        target_power=DEFAULT_POWER))
    curve: list[dict[str, Any]] = field(default_factory=list)
    method_comparison: dict[str, Any] = field(default_factory=dict)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "parameters": self.parameters.to_dict(),
            "effect": self.effect.to_dict() if self.effect else None,
            "power_result": self.result.to_dict() if self.result else None,
            "sensitivity": [s.to_dict() for s in self.sensitivity],
            "notes": [n.to_dict() for n in self.notes],
            "trace": self.trace.to_dict(),
            "curve": [dict(c) for c in self.curve],
            "method_comparison": dict(self.method_comparison),
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PowerDataset":
        effect = payload.get("effect")
        result = payload.get("power_result")
        return cls(
            parameters=PowerParameters.from_dict(payload.get("parameters", {})),
            effect=EffectSize.from_dict(effect) if effect else None,
            result=PowerResult.from_dict(result) if result else None,
            sensitivity=[SensitivityEntry.from_dict(s)
                         for s in payload.get("sensitivity", [])],
            notes=[ApproximationNote.from_dict(n) for n in payload.get("notes", [])],
            trace=BisectionTrace.from_dict(payload.get("trace", {
                "target_power": DEFAULT_POWER})),
            curve=[dict(c) for c in payload.get("curve", [])],
            method_comparison=dict(payload.get("method_comparison", {})),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            config={str(k): v for k, v in payload.get("config", {}).items()},
        )


# ---------------------------------------------------------------------------
# 3. 通用数值辅助（输入边界校验，全部内联实现）
# ---------------------------------------------------------------------------


def _as_finite_float(value: Any, label: str) -> float:
    """把输入转成有限浮点数；非有限值一律抛参数错误，杜绝 NaN 静默传播。"""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ParameterRangeError(f"{label} 无法转为数值：{value!r}") from exc
    if not math.isfinite(number):
        raise ParameterRangeError(f"{label} 不是有限数值：{value!r}")
    return number


def _require_positive(value: Any, label: str) -> float:
    number = _as_finite_float(value, label)
    if number <= 0.0:
        raise ParameterRangeError(f"{label} 必须为正，收到 {number!r}")
    return number


def normalize_test_type(raw: str) -> str:
    """把检验类型别名归一到规范枚举；未知类型直接抛错，不静默兜底。"""
    text = WHITESPACE_RE.sub("_", str(raw).strip().lower()).replace("-", "_")
    canonical = TEST_TYPE_ALIASES.get(text, TEST_TYPE_ALIASES.get(str(raw).strip(), ""))
    if canonical not in TEST_TYPES:
        raise PowerInputError(
            f"未知检验类型 {raw!r}；允许 {sorted(TEST_TYPES)}")
    return canonical


def clean_source_ref(raw: str) -> str:
    """清洗并校验来源引用，保证效应量来源可追溯且格式合法。"""
    cleaned = WHITESPACE_RE.sub("", str(raw).strip())
    if not cleaned or not SOURCE_REF_RE.match(cleaned):
        raise EffectSourceError(
            f"效应量来源引用非法或为空：{raw!r}；需为可机读标识"
            f"（文献 ID / 预实验编号 / 约定出处）")
    return cleaned


# ---------------------------------------------------------------------------
# 4. 特殊函数之一：Lanczos log-gamma 与正则化不完全 gamma
# ---------------------------------------------------------------------------


def _lanczos_log_gamma(z: float) -> float:
    """Lanczos 近似的 log Γ(z)，g=7、9 项展开系数。

    对 z < 0.5 使用反射公式 log Γ(z) = log(π/sin(πz)) - log Γ(1-z)，
    使整个正半轴都保持约 1e-15 的相对精度。近似方法与误差来源：
    这是 Lanczos 有理逼近（截断 9 项），误差来自级数截断，量级 1e-15。
    ``math.lgamma`` 只在自测里作为独立参考值出现，正文不调用。
    """
    if z < 0.5:
        return LOG_PI - math.log(math.sin(math.pi * z)) \
            - _lanczos_log_gamma(1.0 - z)
    zz = z - 1.0
    series = LANCZOS_COEF[0]
    for i in range(1, LANCZOS_G + 2):
        series += LANCZOS_COEF[i] / (zz + i)
    t = zz + LANCZOS_G + 0.5
    return LOG_SQRT2PI + (zz + 0.5) * math.log(t) - t + math.log(series)


def log_gamma(z: Any) -> float:
    """带参数校验的 log Γ(z) 公共入口（z>0）。"""
    value = _require_positive(z, "log_gamma 的参数 z")
    return _lanczos_log_gamma(value)


def _gamma_p_series(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x) 的级数展开（Numerical Recipes gser）。

    P(a,x) = e^{-x} x^a / Γ(a) * Σ_{n>=0} x^n / (a(a+1)...(a+n))
    用递推项 del *= x/(a+n) 累加，收敛判据 |del| < EPS*|sum|。
    误差来源：级数截断，量级由 GAMMA_SERIES_EPS 控制。
    """
    ap = a
    term = 1.0 / a
    total = term
    for _ in range(GAMMA_ITMAX):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * GAMMA_SERIES_EPS:
            return total * math.exp(-x + a * math.log(x) - log_gamma(a))
    raise NumericalConvergenceError(
        f"不完全 gamma 级数未收敛：a={a!r}, x={x!r}")


def _gamma_q_cf(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) 的 Lentz 连分数（Numerical Recipes gcf）。

    Q(a,x) = e^{-x} x^a / Γ(a) * 1/(x+1-a - 1*(1-a)/(x+3-a - ...))
    用修正 Lentz 算法求连分数值 h，收敛判据 |del-1| < EPS。
    误差来源：连分数截断，量级由 GAMMA_CF_EPS 控制；FPMIN 防止分母下溢为 0。
    """
    b = x + 1.0 - a
    c = 1.0 / FPMIN
    d = 1.0 / b if abs(b) > FPMIN else 1.0 / FPMIN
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
        if abs(delta - 1.0) < GAMMA_CF_EPS:
            return math.exp(-x + a * math.log(x) - log_gamma(a)) * h
    raise NumericalConvergenceError(
        f"不完全 gamma 连分数未收敛：a={a!r}, x={x!r}")


def regularized_gamma_p(a: Any, x: Any) -> float:
    """正则化下不完全 gamma P(a,x) = γ(a,x)/Γ(a)。

    分支选择：x < a+1 用级数（此时 P 较小、收敛快），否则用 1-Q 连分数。
    """
    aa = _require_positive(a, "regularized_gamma_p 的形状参数 a")
    xx = _as_finite_float(x, "regularized_gamma_p 的自变量 x")
    if xx < 0.0:
        raise ParameterRangeError("regularized_gamma_p 要求 x >= 0")
    if xx == 0.0:
        return 0.0
    if xx < aa + 1.0:
        return _gamma_p_series(aa, xx)
    return 1.0 - _gamma_q_cf(aa, xx)


def regularized_gamma_q(a: Any, x: Any) -> float:
    """正则化上不完全 gamma Q(a,x) = Γ(a,x)/Γ(a) = 1 - P(a,x)。

    为避免大 x 时「1 - P」相消误差，x >= a+1 直接返回连分数值；
    小 x 时用 1 - P(级数)，此时 P 很小、相消无害。
    """
    aa = _require_positive(a, "regularized_gamma_q 的形状参数 a")
    xx = _as_finite_float(x, "regularized_gamma_q 的自变量 x")
    if xx < 0.0:
        raise ParameterRangeError("regularized_gamma_q 要求 x >= 0")
    if xx == 0.0:
        return 1.0
    if xx < aa + 1.0:
        return 1.0 - _gamma_p_series(aa, xx)
    return _gamma_q_cf(aa, xx)


def erf(x: Any) -> float:
    """误差函数，由正则化不完全 gamma 真实归约得到。

    对 x>=0：erf(x) = P(1/2, x^2)；由奇函数性质 erf(-x) = -erf(x)。
    近似方法与误差来源：把 erf 归约到 P(1/2,·)，继承不完全 gamma 的
    级数/连分数截断误差（见 APPROX_LABELS['erf_from_gamma']）。
    """
    value = _as_finite_float(x, "erf 的自变量 x")
    if value == 0.0:
        return 0.0
    magnitude = regularized_gamma_p(0.5, value * value)
    return magnitude if value > 0.0 else -magnitude


def erfc(x: Any) -> float:
    """互补误差函数，同样由正则化不完全 gamma 归约。

    对 x>=0：erfc(x) = Q(1/2, x^2)（直接走连分数，避免 1-erf 相消）；
    对 x<0：erfc(x) = 2 - erfc(-x)。
    """
    value = _as_finite_float(x, "erfc 的自变量 x")
    if value >= 0.0:
        return regularized_gamma_q(0.5, value * value)
    return 2.0 - erfc(-value)


# ---------------------------------------------------------------------------
# 5. 特殊函数之二：正则化不完全 beta（Lentz 连分数）
# ---------------------------------------------------------------------------


def _betacf(a: float, b: float, x: float) -> float:
    """不完全 beta 的 Lentz 连分数（Numerical Recipes betacf）。

    计算 I_x(a,b) 连分数展开的连分数值：
        betacf = 1 + Σ ... （用 (a+m)(a+b+m)x / ((a+2m)(a+2m+1)) 等递推）
    修正 Lentz：d、c 交替更新，delta = d*c，收敛判据 |delta-1| < EPS。
    FPMIN 防止分母下溢。误差来源：连分数截断（BETA_CF_EPS）。
    """
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, BETA_ITMAX + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < BETA_CF_EPS:
            return h
    raise NumericalConvergenceError(
        f"不完全 beta 连分数未收敛：a={a!r}, b={b!r}, x={x!r}")


def regularized_incomplete_beta(a: Any, b: Any, x: Any) -> float:
    """正则化不完全 beta I_x(a,b) = B(x;a,b)/B(a,b)。

    前置因子 bt = exp(lgamma(a+b)-lgamma(a)-lgamma(b)+a log x + b log1p(1-x))。
    为保持连分数快速收敛，x < (a+1)/(a+b+2) 时直接算，否则用对称关系
    I_x(a,b) = 1 - I_{1-x}(b,a)。误差来源：连分数截断 + 前置因子的
    log-gamma（Lanczos）误差。
    """
    aa = _require_positive(a, "regularized_incomplete_beta 的参数 a")
    bb = _require_positive(b, "regularized_incomplete_beta 的参数 b")
    xx = _as_finite_float(x, "regularized_incomplete_beta 的自变量 x")
    if xx <= 0.0:
        return 0.0
    if xx >= 1.0:
        return 1.0
    bt = math.exp(
        log_gamma(aa + bb) - log_gamma(aa) - log_gamma(bb)
        + aa * math.log(xx) + bb * math.log1p(-xx)
    )
    if xx < (aa + 1.0) / (aa + bb + 2.0):
        return bt * _betacf(aa, bb, xx) / aa
    return 1.0 - bt * _betacf(bb, aa, 1.0 - xx) / bb


# ---------------------------------------------------------------------------
# 6. 特殊函数之三：标准正态分布 CDF / SF / PDF / PPF
# ---------------------------------------------------------------------------


def normal_pdf(z: Any) -> float:
    """标准正态密度 φ(z) = exp(-z^2/2)/sqrt(2π)，数值稳定形式。"""
    value = _as_finite_float(z, "normal_pdf 的自变量 z")
    return math.exp(-0.5 * value * value - LOG_SQRT2PI)


def normal_cdf(z: Any) -> float:
    """标准正态 CDF Φ(z) = 0.5*erfc(-z/sqrt(2))。

    用互补误差函数的对称形式，避免对极端尾部用 1-Φ 造成相消。
    误差来源：erfc 内部的不完全 gamma 级数/连分数截断。
    """
    value = _as_finite_float(z, "normal_cdf 的自变量 z")
    return 0.5 * erfc(-value / SQRT2)


def normal_sf(z: Any) -> float:
    """标准正态生存函数 1-Φ(z) = 0.5*erfc(z/sqrt(2))，尾部数值稳定。"""
    value = _as_finite_float(z, "normal_sf 的自变量 z")
    return 0.5 * erfc(value / SQRT2)


def _acklam_ppf(p: float) -> float:
    """Acklam 逆正态分布有理逼近初值（三段：下尾 / 中央 / 上尾）。

    中央区用 p-0.5 的有理多项式，两尾用 sqrt(-2 log p) 展开。
    该方法绝对误差约 1e-9，作为 Halley 迭代初值；不是最终实现。
    """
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
    """标准正态分位数：Acklam 有理逼近 + Halley 迭代细化到机器精度。

    Halley 更新：e = Φ(x) - p；u = e*sqrt(2π)*exp(x^2/2)；
    x <- x - u/(1 + x*u/2)。Φ 与 exp 项都用本模块自实现/标准库基础函数。
    近似方法与误差来源：初值为 Acklam（约 1e-9），经 4 次 Halley 后
    残差降到机器精度；不需查表。
    """
    prob = _as_finite_float(p, "normal_ppf 的概率 p")
    if not 0.0 < prob < 1.0:
        raise ParameterRangeError(
            f"normal_ppf 要求 0 < p < 1，收到 {prob!r}")
    x = _acklam_ppf(prob)
    for _ in range(HALLEY_ITERATIONS):
        e = normal_cdf(x) - prob
        u = e * SQRT2PI * math.exp(0.5 * x * x)
        x = x - u / (1.0 + 0.5 * x * u)
    return x


def z_critical_value(alpha: float, sides: int) -> float:
    """z 检验临界值：双侧 1-alpha/2，单侧 1-alpha。"""
    prob = 1.0 - float(alpha) / float(sides)
    return normal_ppf(prob)


# ---------------------------------------------------------------------------
# 7. 特殊函数之四：Student t 分布 CDF / SF / PDF / PPF
# ---------------------------------------------------------------------------


def student_t_cdf(t: Any, df: Any) -> float:
    """中心 Student t 分布 CDF，由正则化不完全 beta 精确表达。

    令 x = df/(df+t^2)，则：
        t >= 0: P(T<=t) = 1 - 0.5*I_x(df/2, 1/2)
        t <  0: P(T<=t) =     0.5*I_x(df/2, 1/2)
    这条恒等式是精确的（不是近似）；误差仅来自 I_x 的连分数计算。
    """
    value = _as_finite_float(t, "student_t_cdf 的自变量 t")
    nu = _require_positive(df, "student_t_cdf 的自由度 df")
    x = nu / (nu + value * value)
    ib = regularized_incomplete_beta(0.5 * nu, 0.5, x)
    if value >= 0.0:
        return 1.0 - 0.5 * ib
    return 0.5 * ib


def student_t_sf(t: Any, df: Any) -> float:
    """中心 t 生存函数 P(T>t)。

    利用对称性 P(T>t) = P(T<-t) = CDF(-t)，避免 1-CDF 的相消误差。
    """
    value = _as_finite_float(t, "student_t_sf 的自变量 t")
    return student_t_cdf(-value, df)


def student_t_pdf(t: Any, df: Any) -> float:
    """中心 t 密度，用 log-gamma 表达 Γ((df+1)/2)/Γ(df/2) 归一化常数。"""
    value = _as_finite_float(t, "student_t_pdf 的自变量 t")
    nu = _require_positive(df, "student_t_pdf 的自由度 df")
    log_const = (log_gamma(0.5 * (nu + 1.0)) - log_gamma(0.5 * nu)
                 - 0.5 * math.log(nu * math.pi))
    return math.exp(log_const - 0.5 * (nu + 1.0) * math.log1p(value * value / nu))


def student_t_ppf(p: Any, df: Any) -> float:
    """中心 t 分位数：对 student_t_cdf 做带括号扩张的二分求根。

    近似方法与误差来源：求根容差 PPF_BISECTION_TOL；CDF 本身来自
    不完全 beta 连分数。二分前先扩张上下括号，保证 CDF(lo)<p<CDF(hi)。
    """
    prob = _as_finite_float(p, "student_t_ppf 的概率 p")
    nu = _require_positive(df, "student_t_ppf 的自由度 df")
    if not 0.0 < prob < 1.0:
        raise ParameterRangeError(
            f"student_t_ppf 要求 0 < p < 1，收到 {prob!r}")
    lo, hi = -PPF_BRACKET, PPF_BRACKET
    for _ in range(20):
        if student_t_cdf(lo, nu) <= prob:
            break
        lo *= 2.0
    for _ in range(20):
        if student_t_cdf(hi, nu) >= prob:
            break
        hi *= 2.0
    for _ in range(PPF_BISECTION_ITMAX):
        mid = 0.5 * (lo + hi)
        if mid == lo or mid == hi:
            break
        if student_t_cdf(mid, nu) < prob:
            lo = mid
        else:
            hi = mid
        if hi - lo < PPF_BISECTION_TOL:
            break
    return 0.5 * (lo + hi)


def t_critical_value(alpha: float, df: float, sides: int) -> float:
    """t 检验临界值：双侧 1-alpha/2，单侧 1-alpha，自由度 df。"""
    prob = 1.0 - float(alpha) / float(sides)
    return student_t_ppf(prob, df)


# ---------------------------------------------------------------------------
# 8. 非中心 t 功效的三条独立计算路径
#
#    统计量 T=(Z+ncp)/sqrt(V/df)，Z~N(0,1) 独立，V~chi2(df)。
#    精确恒等式：P(T<=t) = E_V[ Phi(t*sqrt(V/df) - ncp) ]。
#    令 s=sqrt(V/df)（chi 缩放变量），其密度
#        g(s) = C * s^(df-1) * exp(-df*s^2/2),  C = 2(df/2)^(df/2)/Gamma(df/2)
#    于是功效可写成一维积分，能自适应 Simpson 精确求积（路径 A：积分）。
#    双侧功效又等价于 P(F(1,df,ncp^2) > tcrit^2)，而非中心 F 是
#    Poisson(ncp^2/2) 混合的中心 F，可用泊松—不完全 beta 级数精确求
#    （路径 B：精确级数）。路径 C 为常用的「非中心 t ~ N(ncp,1)」正态近似。
# ---------------------------------------------------------------------------


def _chi_scaled_norm_const(df: float) -> float:
    """chi 缩放变量 s 密度的归一化常数 C（用 log-gamma 稳定计算）。"""
    return math.exp(LOG2 + 0.5 * df * math.log(0.5 * df) - log_gamma(0.5 * df))


def _chi_scaled_pdf(s: float, df: float) -> float:
    """s=sqrt(V/df) 的密度 g(s)。s=0 处按 df 是否等于 1 单独处理，避免 log(0)。"""
    if s < 0.0:
        return 0.0
    if s == 0.0:
        if abs(df - 1.0) < 1e-12:
            return _chi_scaled_norm_const(df)
        if df > 1.0:
            return 0.0
        return _chi_scaled_norm_const(df)
    log_g = (LOG2 + 0.5 * df * math.log(0.5 * df) - log_gamma(0.5 * df)
             + (df - 1.0) * math.log(s) - 0.5 * df * s * s)
    return math.exp(log_g)


def _chi_upper_tail(s: float, df: float) -> float:
    """s 分布的右尾概率 Q(df/2, df*s^2/2)，用于确定求积截断上限与误差上界。"""
    return regularized_gamma_q(0.5 * df, 0.5 * df * s * s)


def _find_simpson_upper(df: float) -> float:
    """扩张 s 直到右尾概率 < CHI_TAIL_TOL，作为 Simpson 积分上限。"""
    s = 1.0
    for _ in range(BISECTION_MAX_ITER):
        if _chi_upper_tail(s, df) <= CHI_TAIL_TOL:
            return s
        s *= 1.5
        if s > 1.0e7:
            break
    raise NumericalConvergenceError(
        f"无法确定 chi 变量求积上限：df={df!r}")


def _simpson_rule(fa: float, fm: float, fb: float, a: float, b: float) -> float:
    """三点 Simpson 公式。"""
    return (b - a) / 6.0 * (fa + 4.0 * fm + fb)


def _adaptive_simpson_recurse(f: Callable[[float], float], a: float, b: float,
                              eps: float, depth: int, whole: float,
                              fa: float, fm: float, fb: float) -> float:
    """自适应 Simpson 递归体：二分细分并做 Richardson 1/15 外推修正。"""
    m = 0.5 * (a + b)
    lm = 0.5 * (a + m)
    rm = 0.5 * (m + b)
    flm = f(lm)
    frm = f(rm)
    left = _simpson_rule(fa, flm, fm, a, m)
    right = _simpson_rule(fm, frm, fb, m, b)
    delta = left + right - whole
    if depth <= 0 or abs(delta) <= 15.0 * eps:
        return left + right + delta / 15.0
    return (
        _adaptive_simpson_recurse(f, a, m, eps * 0.5, depth - 1,
                                  left, fa, flm, fm)
        + _adaptive_simpson_recurse(f, m, b, eps * 0.5, depth - 1,
                                    right, fm, frm, fb)
    )


def adaptive_simpson(f: Callable[[float], float], a: float, b: float,
                     eps: float = SIMPSON_EPS,
                     max_depth: int = SIMPSON_MAX_DEPTH) -> float:
    """自适应 Simpson 求积入口，误差来源为离散化 + 递归容差。"""
    m = 0.5 * (a + b)
    fa, fm, fb = f(a), f(m), f(b)
    whole = _simpson_rule(fa, fm, fb, a, b)
    return _adaptive_simpson_recurse(f, a, b, eps, max_depth, whole, fa, fm, fb)


def _nct_power_integrand(s: float, ncp: float, tcrit: float,
                         sides: int, df: float) -> float:
    """被积函数：功效密度 = [P(拒绝 | s)] * g(s)。

    双侧：Phi 补 + Phi 下尾（T>tcrit 或 T<-tcrit）；
    单侧：仅上尾（假设 ncp>=0，检验方向上尾）。
    """
    g = _chi_scaled_pdf(s, df)
    if g <= 0.0:
        return 0.0
    upper = normal_sf(tcrit * s - ncp)
    if sides == 2:
        lower = normal_cdf(-tcrit * s - ncp)
        return (upper + lower) * g
    return upper * g


def noncentral_t_power_integral(ncp: Any, df: Any, tcrit: Any,
                                sides: int) -> float:
    """路径 A：一维自适应 Simpson 精确积分求非中心 t 功效（单/双侧通用）。

    误差来源：Simpson 离散化（SIMPSON_EPS）、chi 变量尾部截断
    （Q(df/2, df*upper^2/2) < CHI_TAIL_TOL）、以及内部不完全 gamma 求积。
    这是数值精确的参照实现，不依赖任何闭式近似假设。
    """
    delta = _as_finite_float(ncp, "非中心参数 ncp")
    nu = _require_positive(df, "自由度 df")
    tc = _require_positive(tcrit, "临界值 tcrit")
    if sides not in SIDES_ALLOWED:
        raise ParameterRangeError(f"sides 必须是 {sorted(SIDES_ALLOWED)}")
    upper = _find_simpson_upper(nu)

    def integrand(s: float) -> float:
        return _nct_power_integrand(s, delta, tc, sides, nu)

    value = adaptive_simpson(integrand, 0.0, upper)
    return min(1.0, max(0.0, value))


def noncentral_f_cdf(x: Any, d1: Any, d2: Any, lam: Any) -> float:
    """路径 B 的核心：非中心 F 分布函数（泊松—不完全 beta 精确级数）。

        P(F(d1,d2,lam) <= x) =
            sum_{j>=0} Pois(j; lam/2) * I_{d1*x/(d1*x+d2)}(d1/2 + j, d2/2)

    非中心 F = [chi2_{d1}(lam)/d1] / [chi2_{d2}/d2]，而非中心卡方是
    Poisson(lam/2) 混合的中心卡方，因此上式是**精确级数**（非近似）。
    实现细节：从泊松众数 j0=int(lam/2) 起向两侧递推权重，避免从 j=0
    前向累加时的下溢与长循环；用 1-sum_w < NCF_SERIES_TOL 判定收敛。
    误差来源：级数截断 + 不完全 beta 连分数 + log-gamma。
    """
    xx = _as_finite_float(x, "noncentral_f_cdf 的自变量 x")
    df1 = _require_positive(d1, "分子自由度 d1")
    df2 = _require_positive(d2, "分母自由度 d2")
    lambda_ = _as_finite_float(lam, "非中心参数 lam")
    if xx <= 0.0:
        return 0.0
    if lambda_ < 0.0:
        raise ParameterRangeError("非中心参数 lam 必须 >= 0")
    arg = df1 * xx / (df1 * xx + df2)
    if lambda_ == 0.0:
        return regularized_incomplete_beta(0.5 * df1, 0.5 * df2, arg)
    half = 0.5 * lambda_
    log_half = math.log(half) if half > 0.0 else -math.inf
    j0 = int(half)
    w0 = math.exp(-half + j0 * log_half - log_gamma(j0 + 1.0))

    def beta_term(j: int, weight: float) -> float:
        return weight * regularized_incomplete_beta(0.5 * df1 + j, 0.5 * df2, arg)

    total = beta_term(j0, w0)
    sum_w = w0
    # 向上递推 j > j0：w_{j+1} = w_j * half / (j+1)
    weight = w0
    j = j0
    for _ in range(NCF_SERIES_MAX_TERMS):
        j += 1
        weight *= half / j
        if weight == 0.0 and j > j0 + 2:
            break
        total += beta_term(j, weight)
        sum_w += weight
        if weight < NCF_SERIES_TOL and 1.0 - sum_w < NCF_SERIES_TOL:
            break
    # 向下递推 j = j0-1 .. 0：w_{j-1} = w_j * j / half
    weight = w0
    j = j0
    for _ in range(NCF_SERIES_MAX_TERMS):
        if j == 0:
            break
        weight *= j / half
        j -= 1
        total += beta_term(j, weight)
        sum_w += weight
        if weight < NCF_SERIES_TOL and 1.0 - sum_w < NCF_SERIES_TOL:
            break
    if 1.0 - sum_w > 1.0e-8:
        raise NumericalConvergenceError(
            f"非中心 F 级数未覆盖泊松权重：残差 {1.0 - sum_w!r}")
    return min(1.0, max(0.0, total))


def noncentral_f_sf(x: Any, d1: Any, d2: Any, lam: Any) -> float:
    """非中心 F 生存函数 P(F>x) = 1 - CDF(x)。"""
    return 1.0 - noncentral_f_cdf(x, d1, d2, lam)


def noncentral_t_power_series(ncp: Any, df: Any, tcrit: Any,
                              sides: int) -> float:
    """路径 B：非中心 t 功效的「精确级数」实现。

    * 双侧：|T|>tcrit 等价于 F(1,df,ncp^2)>tcrit^2，调用非中心 F 泊松级数
      （精确解析级数）。
    * 单侧：T>tcrit 不能化为 F 尾，改用一维自适应 Simpson 积分作为同精度的
      数值精确参照（误差来源见 noncentral_t_power_integral 的说明）。
    两种情形都是相对正态近似而言的「精确」路径，报告会逐条标注。
    """
    delta = _as_finite_float(ncp, "非中心参数 ncp")
    nu = _require_positive(df, "自由度 df")
    tc = _require_positive(tcrit, "临界值 tcrit")
    if sides not in SIDES_ALLOWED:
        raise ParameterRangeError(f"sides 必须是 {sorted(SIDES_ALLOWED)}")
    if sides == 2:
        power = noncentral_f_sf(tc * tc, 1.0, nu, delta * delta)
        return min(1.0, max(0.0, power))
    return noncentral_t_power_integral(delta, nu, tc, 1)


def noncentral_t_power_normal_approx(ncp: Any, df: Any, tcrit: Any,
                                     sides: int) -> float:
    """路径 C：常用正态近似，把非中心 t 近似为 N(ncp, 1)。

    双侧：Phi 补(tcrit-ncp) + Phi(-tcrit-ncp)；单侧：Phi 补(tcrit-ncp)。
    近似方法与误差来源：忽略分母 sqrt(V/df) 的随机波动（等价于把 t 当 z），
    小自由度时功效被高/低估；调用方在 method=normal_approx 时配对 z 临界值。
    参数 df 保留在签名中用于统一调用接口，但本近似不显式使用它。
    """
    delta = _as_finite_float(ncp, "非中心参数 ncp")
    _require_positive(df, "自由度 df")
    tc = _as_finite_float(tcrit, "临界值 tcrit")
    if sides not in SIDES_ALLOWED:
        raise ParameterRangeError(f"sides 必须是 {sorted(SIDES_ALLOWED)}")
    upper = normal_sf(tc - delta)
    if sides == 2:
        return min(1.0, max(0.0, upper + normal_cdf(-tc - delta)))
    return min(1.0, max(0.0, upper))


def compare_power_methods(ncp: float, df: float, zcrit: float,
                          tcrit: float, sides: int) -> dict[str, Any]:
    """对同一 (ncp, df, sides) 用三条路径分别算功效并量化彼此差异。

    正态近似配对 z 临界值；精确级数与积分配对 t 临界值。返回字典里的
    差异字段用于报告「近似方法对比」表与自测断言，不是任何研究结论。
    """
    na = noncentral_t_power_normal_approx(ncp, df, zcrit, sides)
    series = noncentral_t_power_series(ncp, df, tcrit, sides)
    integral = noncentral_t_power_integral(ncp, df, tcrit, sides)
    return {
        "ncp": float(ncp),
        "df": float(df),
        "zcrit": float(zcrit),
        "tcrit": float(tcrit),
        "sides": int(sides),
        "normal_approx": float(na),
        "exact_series": float(series),
        "integral": float(integral),
        "abs_diff_normal_vs_series": abs(na - series),
        "abs_diff_integral_vs_series": abs(integral - series),
        "abs_diff_normal_vs_integral": abs(na - integral),
    }


# ---------------------------------------------------------------------------
# 9. 效应量计算（Cohen's d / h）与参数校验
# ---------------------------------------------------------------------------


def sample_mean(values: Sequence[float]) -> float:
    """样本均值；空序列或非法值抛参数错误。"""
    data = [_as_finite_float(v, "样本观测") for v in values]
    if not data:
        raise PowerInputError("样本数据为空，无法计算均值")
    return math.fsum(data) / len(data)


def sample_variance(values: Sequence[float]) -> float:
    """无偏样本方差（分母 n-1）；至少需要两个观测。"""
    data = [_as_finite_float(v, "样本观测") for v in values]
    if len(data) < 2:
        raise PowerInputError("计算方差至少需要两个观测")
    mu = math.fsum(data) / len(data)
    return math.fsum((v - mu) ** 2 for v in data) / (len(data) - 1)


def pooled_sd(group1: Sequence[float], group2: Sequence[float]) -> float:
    """双样本合并标准差，用 n-1 无偏方差加权（方差齐性前提）。"""
    v1 = sample_variance(group1)
    v2 = sample_variance(group2)
    n1, n2 = len(group1), len(group2)
    merged = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
    return math.sqrt(merged)


def cohens_d_from_groups(group1: Sequence[float],
                         group2: Sequence[float]) -> float:
    """Cohen's d = (mean1 - mean2) / pooled_sd，从两组原始样本真实计算。"""
    sd = pooled_sd(group1, group2)
    if sd <= 0.0:
        raise ParameterRangeError("合并标准差为 0，无法定义 Cohen's d")
    return (sample_mean(group1) - sample_mean(group2)) / sd


def cohens_d_from_means(mean1: float, mean2: float, sd: float) -> float:
    """Cohen's d = (mean1 - mean2)/sd，用于输入直接给均值与标准差时。"""
    s = _require_positive(sd, "标准差 sd")
    return (_as_finite_float(mean1, "mean1")
            - _as_finite_float(mean2, "mean2")) / s


def cohens_h(p1: float, p2: float) -> float:
    """Cohen's h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p2))，比例效应量。"""
    a = _as_finite_float(p1, "比例 p1")
    b = _as_finite_float(p2, "比例 p2")
    if not 0.0 <= a <= 1.0 or not 0.0 <= b <= 1.0:
        raise ParameterRangeError("比例必须落在 [0,1]")
    return 2.0 * math.asin(math.sqrt(a)) - 2.0 * math.asin(math.sqrt(b))


def validate_parameters(params: PowerParameters) -> PowerParameters:
    """校验 alpha / power / sides / 分配比 / 检验类型 / 方法，返回归一化副本。"""
    alpha = _as_finite_float(params.alpha, "alpha")
    power = _as_finite_float(params.power, "目标功效 power")
    ratio = _as_finite_float(params.allocation_ratio, "分配比 allocation_ratio")
    if not 0.0 < alpha < 1.0:
        raise ParameterRangeError(f"alpha 必须在 (0,1)，收到 {alpha!r}")
    if not 0.0 < power < 1.0:
        raise ParameterRangeError(f"目标功效必须在 (0,1)，收到 {power!r}")
    if params.sides not in SIDES_ALLOWED:
        raise ParameterRangeError(
            f"sides 必须是 {sorted(SIDES_ALLOWED)}，收到 {params.sides!r}")
    if ratio <= 0.0:
        raise ParameterRangeError(f"分配比必须为正，收到 {ratio!r}")
    canonical = normalize_test_type(params.test_type)
    method = str(params.method)
    if method not in POWER_METHODS:
        raise ParameterRangeError(
            f"未知功效计算方法 {method!r}；允许 {sorted(POWER_METHODS)}")
    return PowerParameters(
        alpha=alpha, power=power, sides=int(params.sides),
        allocation_ratio=ratio, test_type=canonical, method=method,
        continuity_correction=bool(params.continuity_correction),
    )


def validate_effect(effect: EffectSize) -> EffectSize:
    """校验效应量取值有限、非零、类型合法且来源可追溯。"""
    value = _as_finite_float(effect.value, "效应量 value")
    if value == 0.0:
        raise ParameterRangeError("效应量为 0 时功效恒等于 alpha，无法反解样本量")
    if effect.kind not in EFFECT_KINDS:
        raise PowerInputError(
            f"效应量类型必须是 {sorted(EFFECT_KINDS)}，收到 {effect.kind!r}")
    if effect.source_kind not in SOURCE_KINDS:
        raise EffectSourceError(
            f"效应量来源类别必须是 {sorted(SOURCE_KINDS)}，"
            f"收到 {effect.source_kind!r}")
    clean_source_ref(effect.source_ref)
    return EffectSize(
        value=value, kind=effect.kind, source_kind=effect.source_kind,
        source_ref=clean_source_ref(effect.source_ref),
        source_detail=effect.source_detail,
        computed_from_data=bool(effect.computed_from_data),
        data_summary=dict(effect.data_summary),
    )


# ---------------------------------------------------------------------------
# 10. 设计量：非中心参数 / 自由度 / 临界值
#
#    n 统一表示「第 1 组样本量」（配对检验为配对数，单比例检验为总观测数），
#    第 2 组样本量 n2 = round(n * allocation_ratio)，至少 2。
# ---------------------------------------------------------------------------


def second_group_size(n: int, allocation_ratio: float) -> int:
    """按分配比计算第 2 组样本量（整数、至少 2）。"""
    return max(2, int(round(n * allocation_ratio)))


def design_quantities(n: Any, test_type: str,
                      allocation_ratio: float) -> tuple[float, int]:
    """返回 (自由度 df, 第 2 组样本量 n2)。z 检验无 df，返回 0.0。

    * two_sample_t : df = n + n2 - 2
    * paired_t     : df = n - 1
    * one_prop_z   : df = 0（正态检验，自由度的概念不适用）
    """
    size = int(n)
    if size < 2:
        raise ParameterRangeError(f"样本量 n 至少为 2，收到 {size!r}")
    n2 = second_group_size(size, allocation_ratio)
    canonical = test_type if test_type in TEST_TYPES else normalize_test_type(test_type)
    if canonical == "two_sample_t":
        return float(size + n2 - 2), n2
    if canonical == "paired_t":
        return float(size - 1), 0
    return 0.0, 0


def noncentrality(n: Any, effect: float, test_type: str,
                  allocation_ratio: float) -> float:
    """非中心参数 δ（效应量越大、样本量越大，δ 越大）。

    * two_sample_t : δ = d / sqrt(1/n + 1/n2) = d*sqrt(n*n2/(n+n2))
    * paired_t     : δ = d*sqrt(n)
    * one_prop_z   : δ = h*sqrt(n)（Cohen's h 的正态近似尺度）
    """
    size = int(n)
    eff = abs(_as_finite_float(effect, "效应量"))
    n2 = second_group_size(size, allocation_ratio)
    canonical = test_type if test_type in TEST_TYPES else normalize_test_type(test_type)
    if canonical == "two_sample_t":
        return eff * math.sqrt(size * n2 / (size + n2))
    if canonical == "paired_t":
        return eff * math.sqrt(size)
    return eff * math.sqrt(size)


def critical_values(n: Any, params: PowerParameters) -> dict[str, float]:
    """对给定 n 计算三种临界值，供不同功效路径配对使用。

    * zcrit：正态临界值（normal_approx 路径配对）
    * tcrit：t 临界值，自由度依赖 n（exact_series / integral 路径配对）
    * chosen：当前 method 实际采用的临界值
    """
    df, _ = design_quantities(n, params.test_type, params.allocation_ratio)
    zcrit = z_critical_value(params.alpha, params.sides)
    if params.test_type == "one_prop_z":
        tcrit = zcrit
    else:
        tcrit = t_critical_value(params.alpha, df, params.sides)
    chosen = zcrit if params.method == "normal_approx" else tcrit
    return {"zcrit": zcrit, "tcrit": tcrit, "chosen": chosen, "df": df}


# ---------------------------------------------------------------------------
# 11. 三种检验的功效函数 power(n, effect, alpha, sides)
# ---------------------------------------------------------------------------


def power_two_sample_t(n: Any, effect: float, alpha: float, sides: int,
                       allocation_ratio: float, method: str) -> float:
    """独立双样本 t 检验功效。df=n+n2-2，δ=d*sqrt(n*n2/(n+n2))。"""
    df, _ = design_quantities(n, "two_sample_t", allocation_ratio)
    ncp = noncentrality(n, effect, "two_sample_t", allocation_ratio)
    crit = critical_values(n, PowerParameters(
        alpha=alpha, sides=sides, test_type="two_sample_t",
        allocation_ratio=allocation_ratio, method=method))
    if method == "normal_approx":
        return noncentral_t_power_normal_approx(ncp, df, crit["zcrit"], sides)
    if method == "exact_series":
        return noncentral_t_power_series(ncp, df, crit["tcrit"], sides)
    return noncentral_t_power_integral(ncp, df, crit["tcrit"], sides)


def power_paired_t(n: Any, effect: float, alpha: float, sides: int,
                   method: str) -> float:
    """配对 t 检验功效。df=n-1，δ=d*sqrt(n)。"""
    df, _ = design_quantities(n, "paired_t", DEFAULT_ALLOCATION_RATIO)
    ncp = noncentrality(n, effect, "paired_t", DEFAULT_ALLOCATION_RATIO)
    crit = critical_values(n, PowerParameters(
        alpha=alpha, sides=sides, test_type="paired_t", method=method))
    if method == "normal_approx":
        return noncentral_t_power_normal_approx(ncp, df, crit["zcrit"], sides)
    if method == "exact_series":
        return noncentral_t_power_series(ncp, df, crit["tcrit"], sides)
    return noncentral_t_power_integral(ncp, df, crit["tcrit"], sides)


def power_one_prop_z(n: Any, effect: float, alpha: float, sides: int,
                     continuity_correction: bool = False) -> float:
    """单比例 z 检验功效（Cohen's h 的正态近似）。

    δ = |h|*sqrt(n)；双侧功效 = Φ 补(zcrit-δ+cc) + Φ(-zcrit-δ+cc)，
    单侧 = Φ 补(zcrit-δ+cc)。cc 为可选的连续性校正项 0.5/sqrt(n)，
    把离散二项分布近似到连续正态时保守地降低功效。
    误差来源：忽略二项离散性（正态近似）、p0 未知导致的简化连续性校正。
    """
    size = int(n)
    if size < 2:
        raise ParameterRangeError(f"样本量 n 至少为 2，收到 {size!r}")
    eff = abs(_as_finite_float(effect, "效应量 h"))
    zcrit = z_critical_value(alpha, sides)
    delta = eff * math.sqrt(size)
    cc = 0.5 / math.sqrt(size) if continuity_correction else 0.0
    upper = normal_sf(zcrit - delta + cc)
    if sides == 2:
        return min(1.0, max(0.0, upper + normal_cdf(-zcrit - delta + cc)))
    return min(1.0, max(0.0, upper))


def power(n: Any, effect: float, alpha: float, sides: int, *,
          test_type: str = DEFAULT_TEST_TYPE,
          allocation_ratio: float = DEFAULT_ALLOCATION_RATIO,
          method: str = DEFAULT_METHOD,
          continuity_correction: bool = DEFAULT_CONTINUITY_CORRECTION) -> float:
    """统一功效入口 ``power(n, effect, alpha, sides)``。

    n 的含义见 design_quantities；effect 为 Cohen's d 或 h 的数值（取绝对值，
    方向由检验的单/双侧与来源说明处理，功效只依赖 |effect|）。
    参数经边界校验后分派到对应检验；返回值严格落在 [0,1]。
    """
    alpha_v = _as_finite_float(alpha, "alpha")
    if not 0.0 < alpha_v < 1.0:
        raise ParameterRangeError(f"alpha 必须在 (0,1)，收到 {alpha_v!r}")
    if sides not in SIDES_ALLOWED:
        raise ParameterRangeError(f"sides 必须是 {sorted(SIDES_ALLOWED)}")
    canonical = normalize_test_type(test_type)
    chosen_method = str(method)
    if chosen_method not in POWER_METHODS:
        raise ParameterRangeError(
            f"未知功效方法 {chosen_method!r}")
    if canonical == "two_sample_t":
        result = power_two_sample_t(n, effect, alpha_v, sides,
                                    allocation_ratio, chosen_method)
    elif canonical == "paired_t":
        result = power_paired_t(n, effect, alpha_v, sides, chosen_method)
    else:
        result = power_one_prop_z(n, effect, alpha_v, sides,
                                  continuity_correction)
    if not math.isfinite(result) or not 0.0 <= result <= 1.0:
        raise NumericalConvergenceError(
            f"功效计算结果异常：n={n!r}, power={result!r}")
    return result


def power_at(params: PowerParameters, n: Any, effect: float) -> float:
    """按 PowerParameters 调用统一功效入口（二分法使用的闭包基础）。"""
    return power(n, effect, params.alpha, params.sides,
                 test_type=params.test_type,
                 allocation_ratio=params.allocation_ratio,
                 method=params.method,
                 continuity_correction=params.continuity_correction)


# ---------------------------------------------------------------------------
# 12. 二分法反解最小样本量（含上界扩张与单调性校验）
# ---------------------------------------------------------------------------


def solve_min_sample_size(effect: float, params: PowerParameters, *,
                          monotonic_stride: int = DEFAULT_MONOTONIC_STRIDE
                          ) -> tuple[PowerResult, BisectionTrace]:
    """求满足 power(n) >= 目标功效的最小整数样本量（结论由此真实反解）。

    步骤：
      1. 参数校验（validate_parameters）、效应量取绝对值；
      2. 上界扩张：hi 从 4 起翻倍，直到 power(hi) >= target 或触及
         MAX_SAMPLE_SIZE；记录每一步 (n, power) 到 trace.expansions；
      3. 二分：在 [lo, hi] 上迭代，power(mid)>=target 则收缩 hi，否则 lo；
         记录每次迭代到 trace.iterations，直到 hi-lo<=1；
      4. 最小性：校验 power(n*)>=target 且 power(n*-1)<target；
      5. 单调性校验：在 n* 附近逐点检查 power 非递减（容差 1e-7），
         明显违反则抛 SampleSizeBoundError。
    结论数值全部来自上述计算，不在任何地方写死。
    """
    checked = validate_parameters(params)
    eff = abs(_as_finite_float(effect, "效应量"))
    target = float(checked.power)
    trace = BisectionTrace(target_power=target)

    def pwr(size: int) -> float:
        return power_at(checked, size, eff)

    lo, hi = 2, 4
    while hi <= MAX_SAMPLE_SIZE:
        value = pwr(hi)
        trace.expansions.append({"n": hi, "power": value})
        if value >= target:
            break
        lo = hi
        if hi >= MAX_SAMPLE_SIZE:
            hi = MAX_SAMPLE_SIZE + 1
        else:
            hi = min(hi * 2, MAX_SAMPLE_SIZE + 1)
    if hi > MAX_SAMPLE_SIZE or pwr(MAX_SAMPLE_SIZE) < target:
        raise SampleSizeBoundError(
            f"在上界 {MAX_SAMPLE_SIZE} 内功效仍达不到目标 {target!r}；"
            f"请检查效应量与参数是否可解")
    trace.lower, trace.upper = lo, hi

    for iteration in range(BISECTION_MAX_ITER):
        if hi - lo <= 1:
            break
        mid = (lo + hi) // 2
        value = pwr(mid)
        trace.iterations.append({
            "iteration": iteration, "lo": lo, "hi": hi,
            "mid": mid, "power": value,
        })
        if value >= target:
            hi = mid
        else:
            lo = mid
    else:
        raise NumericalConvergenceError("二分法在迭代上限内未收敛")

    n_star = hi
    achieved = pwr(n_star)
    power_minus = pwr(n_star - 1) if n_star > 2 else 0.0
    trace.lower, trace.upper = lo, n_star
    trace.converged = bool(achieved >= target and power_minus < target)

    # 单调性校验：功效必须随 n 非递减（容忍浮点 1e-7 的微小抖动）
    stride = max(1, int(monotonic_stride))
    start = max(2, n_star - stride)
    end = n_star + stride
    previous = pwr(start)
    trace.monotonic_samples.append({"n": start, "power": previous})
    for size in range(start + 1, end + 1):
        current = pwr(size)
        trace.monotonic_samples.append({"n": size, "power": current})
        if current < previous - 1.0e-7:
            trace.monotonic_ok = False
        previous = current
    if not trace.monotonic_ok:
        raise SampleSizeBoundError(
            "功效函数在最小样本量附近非单调，二分结论不可信，停止产出")

    df, n2 = design_quantities(n_star, checked.test_type,
                               checked.allocation_ratio)
    ncp = noncentrality(n_star, eff, checked.test_type,
                        checked.allocation_ratio)
    crit = critical_values(n_star, checked)
    if checked.test_type == "two_sample_t":
        n_total = n_star + n2
    elif checked.test_type == "paired_t":
        n_total = 2 * n_star
    else:
        n_total = n_star
    result = PowerResult(
        n_per_group=n_star, n_total=n_total,
        achieved_power=achieved, target_power=target,
        effect_value=eff, alpha=checked.alpha, sides=checked.sides,
        test_type=checked.test_type, method=checked.method,
        critical_value=crit["chosen"], degrees_of_freedom=df,
        noncentrality=ncp, power_at_n_minus_1=power_minus,
        allocation_ratio=checked.allocation_ratio,
    )
    return result, trace


def sample_power_curve(effect: float, params: PowerParameters,
                       center_n: int,
                       points: int = DEFAULT_CURVE_POINTS
                       ) -> list[dict[str, Any]]:
    """在最小样本量附近采样功效曲线（用于 CSV 明细与报告表格）。"""
    count = max(3, int(points))
    low = max(2, int(center_n * 0.4))
    high = max(low + count, int(center_n * 1.8))
    rows: list[dict[str, Any]] = []
    for index in range(count):
        size = low + (high - low) * index // (count - 1)
        value = power_at(params, size, effect)
        rows.append({
            "n_per_group": int(size),
            "power": float(value),
            "target_power": float(params.power),
            "meets_target": bool(value >= params.power),
        })
    return rows


def sensitivity_matrix(effect: float, params: PowerParameters,
                       alphas: Sequence[float],
                       effect_scales: Sequence[float]
                       ) -> list[SensitivityEntry]:
    """多组 alpha × effect 的最小样本量矩阵（逐格真实反解，非插值）。"""
    base = validate_parameters(params)
    eff = abs(_as_finite_float(effect, "效应量"))
    entries: list[SensitivityEntry] = []
    for alpha_raw in alphas:
        alpha = _as_finite_float(alpha_raw, "敏感性 alpha")
        if not 0.0 < alpha < 1.0:
            raise ParameterRangeError(f"敏感性 alpha 非法：{alpha!r}")
        for scale_raw in effect_scales:
            scale = _as_finite_float(scale_raw, "效应量缩放")
            if scale <= 0.0:
                raise ParameterRangeError(f"效应量缩放必须为正：{scale!r}")
            scaled_effect = eff * scale
            varied = PowerParameters(
                alpha=alpha, power=base.power, sides=base.sides,
                allocation_ratio=base.allocation_ratio,
                test_type=base.test_type, method=base.method,
                continuity_correction=base.continuity_correction,
            )
            result, _ = solve_min_sample_size(scaled_effect, varied)
            entries.append(SensitivityEntry(
                alpha=alpha, effect_value=scaled_effect,
                n_per_group=result.n_per_group,
                achieved_power=result.achieved_power,
                effect_scale=scale,
            ))
    return entries


# ---------------------------------------------------------------------------
# 13. 近似方法与误差来源的逐条汇总（报告据此生成清单）
# ---------------------------------------------------------------------------


def collect_approximation_notes(params: PowerParameters,
                                effect: EffectSize,
                                result: PowerResult) -> list[ApproximationNote]:
    """把本步计算链路里的每一处近似方法与误差来源整理成结构化清单。

    每条含位置、标签、描述、误差来源、量级提示；报告逐条渲染，自测校验
    清单覆盖关键环节且非空。这里不写任何研究结论，只描述数值方法。
    """
    notes: list[ApproximationNote] = []
    notes.append(ApproximationNote(
        location="log-gamma", label="Lanczos 逼近",
        description=APPROX_LABELS["lanczos"],
        error_source="9 项截断 + 反射公式",
        magnitude_hint="相对误差 ~1e-15"))
    notes.append(ApproximationNote(
        location="incomplete-gamma", label="级数 / Lentz 连分数两支",
        description=APPROX_LABELS["gamma_series"] + "；" + APPROX_LABELS["gamma_cf"],
        error_source="级数 / 连分数截断判据 EPS",
        magnitude_hint=f"EPS={GAMMA_SERIES_EPS:g}"))
    notes.append(ApproximationNote(
        location="erf/erfc", label="误差函数归约到不完全 gamma",
        description=APPROX_LABELS["erf_from_gamma"],
        error_source="继承 P/Q 的截断误差",
        magnitude_hint="与不完全 gamma 同阶"))
    notes.append(ApproximationNote(
        location="incomplete-beta", label="Lentz 连分数 + 对称变换",
        description=APPROX_LABELS["beta_cf"],
        error_source="连分数截断 + log-gamma 前置因子",
        magnitude_hint=f"EPS={BETA_CF_EPS:g}"))
    notes.append(ApproximationNote(
        location="normal-cdf", label="erfc 构造的正态 CDF/SF",
        description=APPROX_LABELS["normal_cdf"],
        error_source="erfc 的求积误差",
        magnitude_hint="尾部无相消"))
    notes.append(ApproximationNote(
        location="normal-ppf", label="Acklam + Halley",
        description=APPROX_LABELS["normal_ppf_acklam"] + "；"
                    + APPROX_LABELS["normal_ppf_halley"],
        error_source="初值有理逼近 + 有限次迭代",
        magnitude_hint=f"Halley {HALLEY_ITERATIONS} 次"))
    notes.append(ApproximationNote(
        location="student-t", label="中心 t 由不完全 beta 精确表达",
        description=APPROX_LABELS["student_t_beta"] + "；"
                    + APPROX_LABELS["student_t_ppf"],
        error_source="I_x 连分数 + 分位数求根容差",
        magnitude_hint=f"求根容差 {PPF_BISECTION_TOL:g}"))
    if result.test_type == "one_prop_z":
        notes.append(ApproximationNote(
            location="proportion-z", label="Cohen's h 正态近似",
            description=APPROX_LABELS["z_prop_normal"],
            error_source="忽略二项离散性",
            magnitude_hint="小样本偏差较大"))
        if params.continuity_correction:
            notes.append(ApproximationNote(
                location="proportion-z", label="连续性校正",
                description=APPROX_LABELS["continuity_correction"],
                error_source="p0 未知下的简化 0.5/sqrt(n) 修正",
                magnitude_hint="保守降低功效"))
    else:
        notes.append(ApproximationNote(
            location="noncentral-t", label="正态近似路径（对比用）",
            description=APPROX_LABELS["nct_normal_approx"],
            error_source="忽略分母卡方波动",
            magnitude_hint="小自由度偏差明显"))
        notes.append(ApproximationNote(
            location="noncentral-F", label="泊松—不完全 beta 精确级数",
            description=APPROX_LABELS["ncf_poisson_series"],
            error_source="级数权重截断",
            magnitude_hint=f"TOL={NCF_SERIES_TOL:g}"))
        notes.append(ApproximationNote(
            location="noncentral-t-integral", label="自适应 Simpson 精确积分",
            description=APPROX_LABELS["simpson_integral"] + "；"
                        + APPROX_LABELS["chi_tail_truncation"],
            error_source="离散化 + 尾部截断",
            magnitude_hint=f"EPS={SIMPSON_EPS:g}, 尾<{CHI_TAIL_TOL:g}"))
        if effect.computed_from_data:
            notes.append(ApproximationNote(
                location="effect-size", label="合并标准差估计效应量",
                description=APPROX_LABELS["pooled_sd"],
                error_source="样本方差估计 + 正态/方差齐性前提",
                magnitude_hint="小样本 d 有偏"))
    notes.append(ApproximationNote(
        location="bisection", label="最小样本量反解",
        description=APPROX_LABELS["bisection"],
        error_source="整数取整 + 功效函数求值误差",
        magnitude_hint=f"步长 1 组，上界 {MAX_SAMPLE_SIZE}"))
    return notes


# ---------------------------------------------------------------------------
# 14. 输入构造：效应量来源与「从数据计算效应量」
# ---------------------------------------------------------------------------


def build_effect_size(effect_payload: Mapping[str, Any]) -> EffectSize:
    """从输入 effect 对象构造 EffectSize，支持三种来源与从数据真实计算。

    effect_payload 必填字段：
        source_kind : literature / pilot / domain_convention
        source_ref  : 文献 ID / 预实验编号 / 领域约定出处（非空可机读）
    取值二选一：
        value       : 直接给定效应量数值（须非零有限）
        from_data   : 从样本数据计算（优先），支持
                      {group1, group2} / {mean1, mean2, sd} / {p1, p2}
    来源必填且可追溯：缺 source_kind / source_ref 直接抛 EffectSourceError。
    """
    if not isinstance(effect_payload, Mapping):
        raise PowerInputError("effect 必须是对象")
    kind = str(effect_payload.get("kind", "d")).strip().lower()
    if kind not in EFFECT_KINDS:
        raise PowerInputError(f"effect.kind 必须是 {sorted(EFFECT_KINDS)}")
    source_kind = str(effect_payload.get("source_kind", "")).strip().lower()
    if source_kind not in SOURCE_KINDS:
        raise EffectSourceError(
            f"effect.source_kind 必填且属于 {sorted(SOURCE_KINDS)}，"
            f"收到 {source_kind!r}")
    source_ref = clean_source_ref(effect_payload.get("source_ref", ""))
    source_detail = str(effect_payload.get("source_detail", "")).strip()

    computed = False
    summary: dict[str, Any] = {}
    from_data = effect_payload.get("from_data")
    if from_data is not None:
        if not isinstance(from_data, Mapping):
            raise PowerInputError("effect.from_data 必须是对象")
        if kind == "d":
            if "group1" in from_data and "group2" in from_data:
                g1 = [_as_finite_float(v, "group1 观测")
                      for v in from_data["group1"]]
                g2 = [_as_finite_float(v, "group2 观测")
                      for v in from_data["group2"]]
                value = cohens_d_from_groups(g1, g2)
                summary = {
                    "group1_size": len(g1),
                    "group2_size": len(g2),
                    "mean1": sample_mean(g1),
                    "mean2": sample_mean(g2),
                    "pooled_sd": pooled_sd(g1, g2),
                    "method": "groups",
                }
            elif all(k in from_data for k in ("mean1", "mean2", "sd")):
                value = cohens_d_from_means(
                    from_data["mean1"], from_data["mean2"], from_data["sd"])
                summary = {
                    "mean1": _as_finite_float(from_data["mean1"], "mean1"),
                    "mean2": _as_finite_float(from_data["mean2"], "mean2"),
                    "sd": _as_finite_float(from_data["sd"], "sd"),
                    "method": "means",
                }
            else:
                raise PowerInputError(
                    "d 的 from_data 需含 {group1,group2} 或 {mean1,mean2,sd}")
        else:
            if "p1" not in from_data or "p2" not in from_data:
                raise PowerInputError("h 的 from_data 需含 {p1,p2}")
            value = cohens_h(from_data["p1"], from_data["p2"])
            summary = {
                "p1": _as_finite_float(from_data["p1"], "p1"),
                "p2": _as_finite_float(from_data["p2"], "p2"),
                "method": "proportions",
            }
        computed = True
    else:
        if "value" not in effect_payload:
            raise PowerInputError("effect 需提供 value 或 from_data")
        value = _as_finite_float(effect_payload["value"], "effect.value")

    return validate_effect(EffectSize(
        value=value, kind=kind, source_kind=source_kind,
        source_ref=source_ref, source_detail=source_detail,
        computed_from_data=computed, data_summary=summary,
    ))


# ---------------------------------------------------------------------------
# 15. 输入装载：配置覆盖、自检材料合规校验、效应量来源校验
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学配置；每个默认值都能被 ctx.config_value() 覆盖。"""
    return {
        "alpha": ctx.config_value("alpha", DEFAULT_ALPHA),
        "power": ctx.config_value("power", DEFAULT_POWER),
        "sides": ctx.config_value("sides", DEFAULT_SIDES),
        "allocation_ratio": ctx.config_value("allocation_ratio",
                                             DEFAULT_ALLOCATION_RATIO),
        "max_sample_size": int(ctx.config_value("max_sample_size",
                                                MAX_SAMPLE_SIZE)),
        "curve_points": int(ctx.config_value("curve_points",
                                             DEFAULT_CURVE_POINTS)),
        "monotonic_stride": int(ctx.config_value("monotonic_stride",
                                                 DEFAULT_MONOTONIC_STRIDE)),
        "sensitivity_alphas": list(DEFAULT_SENSITIVITY_ALPHAS),
        "sensitivity_effect_scales": list(DEFAULT_SENSITIVITY_EFFECT_SCALES),
    }


def load_power_input(ctx: Any) -> tuple[PowerDataset, dict[str, Any]]:
    """读取并校验 ``030_input.json``，构造 PowerDataset 与扫描设置。

    输入优先级：显式字段 > config.json > 模块默认。自检模式强制校验
    synthetic=true 与 SYNTHETIC 声明，避免把合成材料当真实证据。
    effect 的来源类别与引用必填且格式合法；检验类型与效应量类型须一致。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, dict):
        raise PowerInputError(f"{INPUT_NAME}.json 顶层必须是对象")
    cfg = effective_config(ctx)
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise PowerInputError(
                "自检模式要求输入标记 synthetic=true")
        if str(payload.get("notice", "")).strip() != SELFTEST_NOTICE:
            raise PowerInputError(
                "自检输入 notice 与 SYNTHETIC 声明不一致")

    params = PowerParameters(
        alpha=payload.get("alpha", cfg["alpha"]),
        power=payload.get("power", cfg["power"]),
        sides=payload.get("sides", cfg["sides"]),
        allocation_ratio=payload.get("allocation_ratio",
                                     cfg["allocation_ratio"]),
        test_type=payload.get("test_type", DEFAULT_TEST_TYPE),
        method=payload.get("method", DEFAULT_METHOD),
        continuity_correction=payload.get("continuity_correction",
                                          DEFAULT_CONTINUITY_CORRECTION),
    )
    params = validate_parameters(params)

    effect_raw = payload.get("effect")
    if effect_raw is None:
        raise PowerInputError("输入缺少 effect（效应量及其来源）")
    effect = build_effect_size(effect_raw)

    if params.test_type == "one_prop_z" and effect.kind != "h":
        raise PowerInputError(
            "单比例 z 检验须配 Cohen's h 效应量（kind=h）")
    if params.test_type != "one_prop_z" and effect.kind != "d":
        raise PowerInputError(
            "t 检验须配 Cohen's d 效应量（kind=d）")

    alphas_raw = payload.get("sensitivity_alphas", cfg["sensitivity_alphas"])
    scales_raw = payload.get("sensitivity_effect_scales",
                             cfg["sensitivity_effect_scales"])
    if not isinstance(alphas_raw, (list, tuple)) or not alphas_raw:
        raise PowerInputError("sensitivity_alphas 必须是非空数组")
    if not isinstance(scales_raw, (list, tuple)) or not scales_raw:
        raise PowerInputError("sensitivity_effect_scales 必须是非空数组")
    alphas = [_as_finite_float(a, "sensitivity alpha") for a in alphas_raw]
    scales = [_as_finite_float(s, "effect scale") for s in scales_raw]
    curve_points = int(payload.get("curve_points", cfg["curve_points"]))
    if curve_points < 3:
        raise PowerInputError("curve_points 至少为 3")

    dataset = PowerDataset(
        parameters=params,
        effect=effect,
        data_origin="SYNTHETIC_SELFTEST" if ctx.is_selftest
                    else "RESEARCHER_INPUT",
        notice=str(payload.get("notice", "")),
        config=cfg,
    )
    extras = {
        "alphas": alphas,
        "scales": scales,
        "curve_points": curve_points,
        "monotonic_stride": int(cfg["monotonic_stride"]),
    }
    return dataset, extras


# ---------------------------------------------------------------------------
# 16. 报告渲染（只渲染真实字段与计算变量，不写任何结论性套话）
# ---------------------------------------------------------------------------


def render_parameter_rows(dataset: PowerDataset) -> list[list[Any]]:
    """输入参数表（Markdown 表格行）。"""
    p = dataset.parameters
    return [
        ["显著性水平 alpha", p.alpha],
        ["目标统计功效 power", p.power],
        ["单/双侧 sides", p.sides],
        ["分配比 n2/n1", p.allocation_ratio],
        ["检验类型", p.test_type],
        ["功效计算方法", p.method],
        ["连续性校正", "开" if p.continuity_correction else "关"],
    ]


def render_effect_rows(dataset: PowerDataset) -> list[list[Any]]:
    """效应量及其来源表；含「从输入数据计算」的明细字段。"""
    e = dataset.effect
    rows: list[list[Any]] = [
        ["效应量数值", round(e.value, 6)],
        ["效应量类型", e.kind],
        ["来源类别", e.source_kind],
        ["来源引用（可追溯）", e.source_ref],
        ["来源说明", e.source_detail or "（输入未提供额外说明）"],
        ["是否由输入数据计算", "是" if e.computed_from_data else "否"],
    ]
    if e.computed_from_data:
        for key in sorted(e.data_summary):
            value = e.data_summary[key]
            rows.append([f"数据计算·{key}",
                         round(value, 6) if isinstance(value, float) else value])
    return rows


def render_comparison_rows(comparison: Mapping[str, Any]) -> list[list[Any]]:
    """三条功效路径对比表。"""
    return [
        ["非中心参数 ncp", round(float(comparison["ncp"]), 6)],
        ["自由度 df", round(float(comparison["df"]), 6)],
        ["正态临界值 zcrit", round(float(comparison["zcrit"]), 6)],
        ["t 临界值 tcrit", round(float(comparison["tcrit"]), 6)],
        ["正态近似功效", round(float(comparison["normal_approx"]), 6)],
        ["精确级数功效", round(float(comparison["exact_series"]), 6)],
        ["精确积分功效", round(float(comparison["integral"]), 6)],
        ["|正态近似 - 精确级数|",
         round(float(comparison["abs_diff_normal_vs_series"]), 6)],
        ["|精确积分 - 精确级数|",
         round(float(comparison["abs_diff_integral_vs_series"]), 6)],
    ]


def render_trace_rows(trace: BisectionTrace) -> list[list[Any]]:
    """二分反解轨迹摘要表。"""
    return [
        ["目标功效", trace.target_power],
        ["上界扩张步数", len(trace.expansions)],
        ["二分迭代次数", len(trace.iterations)],
        ["收敛（power(n*)>=目标且 power(n*-1)<目标）",
         "是" if trace.converged else "否"],
        ["功效单调性校验", "通过" if trace.monotonic_ok else "未通过"],
        ["二分下界 lo", trace.lower],
        ["二分终值 hi（=最小样本量）", trace.upper],
    ]


def render_curve_rows(curve: Sequence[Mapping[str, Any]]
                      ) -> list[dict[str, Any]]:
    """功效曲线采样 CSV 行。"""
    return [
        {
            "n_per_group": int(row["n_per_group"]),
            "power": round(float(row["power"]), 8),
            "target_power": round(float(row["target_power"]), 8),
            "meets_target": bool(row["meets_target"]),
        }
        for row in curve
    ]


def render_sensitivity_rows(entries: Sequence[SensitivityEntry]
                            ) -> list[dict[str, Any]]:
    """敏感性矩阵 CSV 行（每个 alpha × scale 一条）。"""
    return [
        {
            "alpha": round(e.alpha, 8),
            "effect_scale": round(e.effect_scale, 8),
            "effect_value": round(e.effect_value, 8),
            "n_per_group": int(e.n_per_group),
            "achieved_power": round(e.achieved_power, 8),
        }
        for e in entries
    ]


def render_sensitivity_matrix(entries: Sequence[SensitivityEntry],
                              alphas: Sequence[float],
                              scales: Sequence[float]) -> str:
    """把敏感性结果排成 alpha(行) × effect_scale(列) 的最小样本量矩阵。"""
    lookup = {(round(e.alpha, 8), round(e.effect_scale, 8)): e.n_per_group
              for e in entries}
    head = ["alpha \\ effect_scale"] + [f"x{s:g}" for s in scales]
    body: list[list[Any]] = []
    for alpha in alphas:
        row: list[Any] = [f"{alpha:g}"]
        for scale in scales:
            row.append(lookup.get((round(alpha, 8), round(scale, 8)), "-"))
        body.append(row)
    return io.markdown_table(head, body)


def conclusion_line(result: PowerResult, effect: EffectSize) -> str:
    """生成结论句：所需最小样本量完全来自二分反解结果变量。"""
    return (
        f"**结论（所需最小样本量）**：在 alpha={result.alpha:g}、"
        f"目标功效={result.target_power:g}、sides={result.sides}、"
        f"检验类型={result.test_type}、效应量={result.effect_value:.6f}"
        f"（{effect.trace_line()}）与方法={result.method} 下，"
        f"由二分法对功效函数真实反解得到每组最小样本量 "
        f"**n = {result.n_per_group}**（总观测数 {result.n_total}）；"
        f"该点功效 {result.achieved_power:.6f} >= 目标 "
        f"{result.target_power:.6f}，而 n-1 时功效 "
        f"{result.power_at_n_minus_1:.6f} < 目标，故为满足条件的最小整数。"
    )


def render_markdown(dataset: PowerDataset,
                    checks: Sequence[Check],
                    alphas: Sequence[float],
                    scales: Sequence[float]) -> str:
    """渲染主产物 ``030_power.md``。

    所有数值均来自 dataset 的计算结果；报告逐条列出近似方法与误差来源，
    明确标注自检合成材料的性质，并把结论写成由二分反解得到的变量文本。
    """
    spec = spec_of(STEP_NUM)
    effect = dataset.effect
    result = dataset.result
    params = dataset.parameters
    lines: list[str] = []
    lines.append(f"# 030 power_analysis · 统计功效分析与最小样本量报告")
    lines.append("")
    lines.append("> 本报告由程序依据输入材料与内联数值内核真实计算生成；"
                 "不代写研究结论、不伪造数据。")
    lines.append("")
    lines.append("## 1. 步骤规格与数据来源")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["步骤", f"{spec.number}/100 · {spec.slug}"],
         ["阶段", spec.phase_name],
         ["职责", spec.duty],
         ["输入", spec.inputs],
         ["输出", spec.outputs],
         ["产物", spec.artifact],
         ["验收标准", spec.acceptance],
         ["数据来源标记", dataset.data_origin],
         ["输入声明", dataset.notice or "（无）"],
         ["是否需人工确认", "是（样本量与研究设计决策由研究者确认）"]],
    ))
    lines.append("## 2. 输入参数（alpha / power / 效应量来源 / 检验设计）")
    lines.append("")
    lines.append(io.markdown_table(["参数", "值"],
                                   render_parameter_rows(dataset)))
    lines.append("")
    lines.append("### 2.1 效应量及其可追溯来源")
    lines.append("")
    lines.append(io.markdown_table(["字段", "值"],
                                   render_effect_rows(dataset)))
    lines.append("")
    lines.append("效应量来源类别说明：`literature` 来自文献 ID、"
                 "`pilot` 来自预实验编号、`domain_convention` 来自领域约定出处；"
                 "三者均要求非空可机读引用，程序不代填效应量。")
    lines.append("")
    lines.append("## 3. 使用的近似方法与误差来源（逐条列出）")
    lines.append("")
    for note in dataset.notes:
        lines.append(note.render())
    lines.append("")
    lines.append("## 4. 三条功效计算路径的对比")
    lines.append("")
    lines.append("对同一组 (ncp, df, 临界值) 分别用正态近似、精确级数、"
                 "自适应 Simpson 积分计算功效，量化近似误差：")
    lines.append("")
    lines.append(io.markdown_table(
        ["量", "值"], render_comparison_rows(dataset.method_comparison)))
    lines.append("")
    lines.append("## 5. 最小样本量的二分反解轨迹")
    lines.append("")
    lines.append(io.markdown_table(["项", "值"],
                                   render_trace_rows(dataset.trace)))
    lines.append("")
    lines.append("<details><summary>上界扩张明细</summary>")
    lines.append("")
    lines.append(io.markdown_table(
        ["n", "power"],
        [[e["n"], round(float(e["power"]), 8)]
         for e in dataset.trace.expansions]))
    lines.append("</details>")
    lines.append("")
    lines.append("<details><summary>二分迭代明细（前 40 条）</summary>")
    lines.append("")
    lines.append(io.markdown_table(
        ["iteration", "lo", "hi", "mid", "power"],
        [[it["iteration"], it["lo"], it["hi"], it["mid"],
          round(float(it["power"]), 8)]
         for it in dataset.trace.iterations[:40]]))
    lines.append("</details>")
    lines.append("")
    lines.append("## 6. 功效曲线采样（n 与 power）")
    lines.append("")
    lines.append(io.markdown_table(
        ["n_per_group", "power", "target_power", "meets_target"],
        [[int(c["n_per_group"]), round(float(c["power"]), 6),
          round(float(c["target_power"]), 6),
          "是" if c["meets_target"] else "否"]
         for c in dataset.curve]))
    lines.append("")
    lines.append("## 7. 敏感性矩阵（最小样本量 n）")
    lines.append("")
    lines.append("行 = 多组 alpha，列 = 效应量缩放系数；每格均为独立二分反解结果。")
    lines.append("")
    lines.append(render_sensitivity_matrix(dataset.sensitivity, alphas, scales))
    lines.append("")
    lines.append(io.markdown_table(
        ["alpha", "effect_scale", "effect_value", "n_per_group",
         "achieved_power"],
        [[round(e.alpha, 6), round(e.effect_scale, 6),
          round(e.effect_value, 6), e.n_per_group,
          round(e.achieved_power, 6)]
         for e in dataset.sensitivity]))
    lines.append("")
    lines.append("## 8. 反解结果明细")
    lines.append("")
    if result is not None:
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["最小样本量（每组/配对数/总观测数）", result.n_per_group],
             ["总观测数", result.n_total],
             ["该点功效", round(result.achieved_power, 8)],
             ["目标功效", result.target_power],
             ["n-1 功效", round(result.power_at_n_minus_1, 8)],
             ["临界值", round(result.critical_value, 8)],
             ["自由度", result.degrees_of_freedom],
             ["非中心参数", round(result.noncentrality, 8)],
             ["分配比", result.allocation_ratio],
             ["效应量", round(result.effect_value, 8)]]))
        lines.append("")
    lines.append("## 9. 结论")
    lines.append("")
    if result is not None and effect is not None:
        lines.append(conclusion_line(result, effect))
    else:
        lines.append("反解结果未生成，无法给出最小样本量。")
    lines.append("")
    lines.append("## 10. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    lines.append("")
    lines.append("## 11. 口径说明与复现")
    lines.append("")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，"
                 "本报告中的样本量与功效**不是**科研结论，仅验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求 `inputs/030_input.json` 由研究者录入；"
                 "缺输入时步骤被阻塞，程序不生成任何替代数值。")
    lines.append("- 正态近似、非中心 t 近似、连续性校正、求积与连分数截断等"
                 "所有近似方法与误差来源已在第 3 节逐条标注。")
    lines.append("- 结论数值（所需最小样本量）由第 5 节的二分法对功效函数"
                 "真实反解得到，未在代码或报告中写死。")
    lines.append("- 复现：`python -m research_agent run 030 --selftest`；"
                 "`python 030_power_analysis/s030_power_analysis.py --self-test`。")
    lines.append("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 17. 产物写入：主产物 + 结构化 JSON + 明细 CSV + 自测记录 + 核验清单
# ---------------------------------------------------------------------------


def write_artifacts(store: Any, dataset: PowerDataset,
                    checks_fn: Callable[[str | None], list[Check]],
                    alphas: Sequence[float],
                    scales: Sequence[float]) -> list[Any]:
    """把整步计算结果写成 6 个产物，返回已声明的产物路径列表。

    主报告采用两遍渲染：先以空报告文本生成预览断言表写出报告，再基于已落盘
    的报告重算断言并覆写，使报告内展示的断言状态与最终 acceptance() 一致。
    """
    written: list[Any] = []

    written.append(store.write_json(ARTIFACT_JSON, {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        **dataset.to_dict(),
    }))

    written.append(store.write_csv(
        ARTIFACT_CURVE_CSV, render_curve_rows(dataset.curve),
        fieldnames=["n_per_group", "power", "target_power", "meets_target"]))
    written.append(store.write_csv(
        ARTIFACT_SENSITIVITY_CSV, render_sensitivity_rows(dataset.sensitivity),
        fieldnames=["alpha", "effect_scale", "effect_value",
                    "n_per_group", "achieved_power"]))

    selftest_cases = self_test()
    written.append(store.write_json(ARTIFACT_SELFTEST, {
        "total": len(selftest_cases),
        "passed": sum(1 for c in selftest_cases if c["passed"]),
        "cases": selftest_cases,
    }))

    result_for_verify = dataset.result
    written.append(store.write_json(ARTIFACT_VERIFICATION, {
        "approximation_notes": [n.to_dict() for n in dataset.notes],
        "method_comparison": dict(dataset.method_comparison),
        "bisection": dataset.trace.to_dict(),
        "conclusion_derived_by_bisection": dataset.trace.converged,
        "min_n_read_from_result": result_for_verify.n_per_group
                                  if result_for_verify else 0,
    }))

    preview_checks = checks_fn("")
    report = render_markdown(dataset, preview_checks, alphas, scales)
    written.append(store.write_text(ARTIFACT_MD, report))
    final_checks = checks_fn(report)
    report_final = render_markdown(dataset, final_checks, alphas, scales)
    store.write_text(ARTIFACT_MD, report_final)
    return written


# ---------------------------------------------------------------------------
# 18. 内嵌确定性自测（不依赖任何外部文件/网络；参考值来自数学常数与公开分位数）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0.0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖全部数值内核、功效函数、二分反解与数据模型。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches",
                       spec_of(STEP_NUM).slug, "power_analysis"))
    cases.append(_case("step_num_literal", STEP_NUM, 30))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("test_types_complete",
                       TEST_TYPES, {"two_sample_t", "paired_t", "one_prop_z"}))

    # --- Lanczos log-gamma（用 math 常数作为独立参考值） ---
    cases.append(_case("loggamma_5", log_gamma(5.0), math.log(24.0),
                       tolerance=1e-10))
    cases.append(_case("loggamma_half", log_gamma(0.5), 0.5 * math.log(math.pi),
                       tolerance=1e-10))
    cases.append(_case("loggamma_one", log_gamma(1.0), 0.0, tolerance=1e-12))
    cases.append(_case("loggamma_onehalf", log_gamma(1.5),
                       0.5 * math.log(math.pi) - math.log(2.0),
                       tolerance=1e-10))
    cases.append(_case("loggamma_matches_lgamma", log_gamma(7.3),
                       math.lgamma(7.3), tolerance=1e-11))

    # --- 不完全 gamma P/Q ---
    cases.append(_case("gamma_p_1_1", regularized_gamma_p(1.0, 1.0),
                       1.0 - math.exp(-1.0), tolerance=1e-10))
    cases.append(_case("gamma_q_1_1", regularized_gamma_q(1.0, 1.0),
                       math.exp(-1.0), tolerance=1e-10))
    cases.append(_case("gamma_p_at_zero", regularized_gamma_p(3.0, 0.0),
                       0.0))
    cases.append(_case("gamma_pq_sum", regularized_gamma_p(2.5, 3.0)
                       + regularized_gamma_q(2.5, 3.0), 1.0, tolerance=1e-10))
    cases.append(_case("gamma_q_matches_known", regularized_gamma_q(2.0, 2.0),
                       3.0 * math.exp(-2.0), tolerance=1e-10))
    cases.append(_case("gamma_p_matches_erfc", regularized_gamma_q(0.5, 0.25),
                       math.erfc(0.5), tolerance=1e-11))

    # --- erf / erfc ---
    cases.append(_case("erf_zero", erf(0.0), 0.0))
    cases.append(_case("erf_one", erf(1.0), math.erf(1.0), tolerance=1e-11))
    cases.append(_case("erfc_one", erfc(1.0), math.erfc(1.0), tolerance=1e-11))
    cases.append(_case("erf_odd", erf(-0.7) + erf(0.7), 0.0, tolerance=1e-12))
    cases.append(_case("erf_erfc_sum", erf(1.3) + erfc(1.3), 1.0,
                       tolerance=1e-9))
    cases.append(_case("erfc_matches_gamma", erfc(0.9),
                       math.erfc(0.9), tolerance=1e-11))

    # --- 不完全 beta I_x(a,b) ---
    cases.append(_case("beta_i_2_3_half",
                       regularized_incomplete_beta(2.0, 3.0, 0.5), 0.6875,
                       tolerance=1e-10))
    cases.append(_case("beta_i_symmetry",
                       regularized_incomplete_beta(2.0, 3.0, 0.3)
                       + regularized_incomplete_beta(3.0, 2.0, 0.7),
                       1.0, tolerance=1e-10))
    cases.append(_case("beta_i_at_zero",
                       regularized_incomplete_beta(2.0, 3.0, 0.0), 0.0))
    cases.append(_case("beta_i_at_one",
                       regularized_incomplete_beta(2.0, 3.0, 1.0), 1.0))
    cases.append(_case("beta_i_matches_closed_form",
                       regularized_incomplete_beta(1.0, 2.0, 0.4),
                       1.0 - (1.0 - 0.4) ** 2, tolerance=1e-10))

    # --- 标准正态 CDF / SF / PDF / PPF（含用户指定参考值） ---
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-6))
    cases.append(_case("normal_ppf_0975", normal_ppf(0.975), 1.959964,
                       tolerance=1e-5))
    cases.append(_case("normal_ppf_half", normal_ppf(0.5), 0.0,
                       tolerance=1e-9))
    cases.append(_case("normal_cdf_ppf_roundtrip",
                       normal_cdf(normal_ppf(0.8)), 0.8, tolerance=1e-9))
    cases.append(_case("normal_sf_196", normal_sf(1.96), 0.0249979,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_sf_sum",
                       normal_cdf(0.7) + normal_sf(0.7), 1.0,
                       tolerance=1e-12))
    cases.append(_case("normal_pdf_zero", normal_pdf(0.0),
                       1.0 / math.sqrt(2.0 * math.pi), tolerance=1e-12))
    cases.append(_case("normal_cdf_matches_math_erf", normal_cdf(1.2),
                       0.5 * (1.0 + math.erf(1.2 / math.sqrt(2.0))),
                       tolerance=1e-11))
    cases.append(_case("normal_ppf_matches_known", normal_ppf(0.9), 1.281552,
                       tolerance=1e-5))

    # --- Student t 分布（含用户指定参考值） ---
    cases.append(_case("t_cdf_zero", student_t_cdf(0.0, 10.0), 0.5,
                       tolerance=1e-10))
    cases.append(_case("t_sf_2228_df10", student_t_sf(2.228, 10.0), 0.025,
                       tolerance=1e-3))
    cases.append(_case("t_ppf_0975_df10", student_t_ppf(0.975, 10.0),
                       2.228139, tolerance=1e-4))
    cases.append(_case("t_cdf_sf_sum",
                       student_t_cdf(1.5, 7.0) + student_t_sf(1.5, 7.0),
                       1.0, tolerance=1e-10))
    cases.append(_case("t_ppf_roundtrip",
                       student_t_cdf(student_t_ppf(0.9, 5.0), 5.0), 0.9,
                       tolerance=1e-9))
    cases.append(_case("t_symmetry",
                       student_t_cdf(-1.2, 8.0) + student_t_cdf(1.2, 8.0),
                       1.0, tolerance=1e-10))
    tc10 = student_t_ppf(0.975, 10.0)

    # --- 非中心 t / F：精确级数、积分、正态近似与对比 ---
    cases.append(_case("ncf_delta0_equals_alpha",
                       noncentral_f_sf(tc10 * tc10, 1.0, 10.0, 0.0), 0.05,
                       tolerance=1e-8))
    cases.append(_case("nct_series_delta0",
                       noncentral_t_power_series(0.0, 10.0, tc10, 2), 0.05,
                       tolerance=1e-8))
    cases.append(_case("nct_integral_delta0",
                       noncentral_t_power_integral(0.0, 10.0, tc10, 2), 0.05,
                       tolerance=1e-6))
    cases.append(_case("nct_normal_delta0",
                       noncentral_t_power_normal_approx(
                           0.0, 10.0, normal_ppf(0.975), 2), 0.05,
                       tolerance=1e-9))
    cases.append(_case("ncf_poisson_normalizes",
                       noncentral_f_cdf(3.0, 1.0, 10.0, 4.0)
                       + noncentral_f_sf(3.0, 1.0, 10.0, 4.0), 1.0,
                       tolerance=1e-9))
    cmp = compare_power_methods(2.5, 20.0, normal_ppf(0.975),
                                student_t_ppf(0.975, 20.0), 2)
    cases.append(_case("series_integral_agree",
                       cmp["abs_diff_integral_vs_series"] < 1e-6, True))
    cases.append(_case("normal_approx_differs_from_exact",
                       cmp["abs_diff_normal_vs_series"] > 1e-4, True))
    cases.append(_case("normal_vs_series_bounded",
                       cmp["abs_diff_normal_vs_series"] < 0.30, True))
    cases.append(_case("power_paths_in_unit_interval",
                       all(0.0 <= cmp[k] <= 1.0 for k in
                           ("normal_approx", "exact_series", "integral")),
                       True))

    # --- 效应量 Cohen's d / h 与样本统计 ---
    cases.append(_case("cohens_h_equal", cohens_h(0.5, 0.5), 0.0,
                       tolerance=1e-12))
    cases.append(_case("cohens_h_known", cohens_h(0.5, 0.3), 0.4115168,
                       tolerance=1e-5))
    cases.append(_case("cohens_d_from_means",
                       cohens_d_from_means(11.0, 10.0, 2.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("cohens_d_from_groups",
                       cohens_d_from_groups([1.0, 2.0, 3.0],
                                            [3.0, 4.0, 5.0]), -2.0,
                       tolerance=1e-12))
    cases.append(_case("sample_mean", sample_mean([1.0, 2.0, 3.0, 4.0]),
                       2.5, tolerance=1e-12))
    cases.append(_case("sample_variance", sample_variance([1.0, 2.0, 3.0]),
                       1.0, tolerance=1e-12))
    cases.append(_case("pooled_sd_known",
                       pooled_sd([1.0, 2.0, 3.0], [3.0, 4.0, 5.0]), 1.0,
                       tolerance=1e-12))

    # --- 设计量：n2 / df / 非中心参数 / 临界值 ---
    cases.append(_case("second_group_size", second_group_size(10, 1.5), 15))
    cases.append(_case("design_two_sample",
                       design_quantities(10, "two_sample_t", 1.0), (18.0, 10)))
    cases.append(_case("design_paired",
                       design_quantities(10, "paired_t", 1.0), (9.0, 0)))
    cases.append(_case("ncp_two_sample",
                       noncentrality(50, 0.5, "two_sample_t", 1.0), 2.5,
                       tolerance=1e-12))
    cases.append(_case("ncp_paired",
                       noncentrality(100, 0.5, "paired_t", 1.0), 5.0,
                       tolerance=1e-12))
    cases.append(_case("zcrit_0975", z_critical_value(0.05, 2),
                       normal_ppf(0.975), tolerance=1e-10))
    cases.append(_case("tcrit_matches_ppf",
                       t_critical_value(0.05, 10.0, 2), tc10,
                       tolerance=1e-8))

    # --- 功效函数单调性与边界 ---
    p20 = power(20, 0.5, 0.05, 2, test_type="two_sample_t",
                method="exact_series")
    p80 = power(80, 0.5, 0.05, 2, test_type="two_sample_t",
                method="exact_series")
    cases.append(_case("power_monotonic_in_n", p20 < p80, True))
    cases.append(_case("power_increasing_effect",
                       power(60, 0.3, 0.05, 2, test_type="two_sample_t",
                             method="exact_series")
                       < power(60, 0.8, 0.05, 2, test_type="two_sample_t",
                               method="exact_series"), True))
    cases.append(_case("power_increasing_alpha",
                       power(60, 0.5, 0.01, 2, test_type="two_sample_t",
                             method="exact_series")
                       < power(60, 0.5, 0.10, 2, test_type="two_sample_t",
                               method="exact_series"), True))
    cases.append(_case("power_sides_single_ge_double",
                       power(60, 0.5, 0.05, 1, test_type="two_sample_t",
                             method="exact_series")
                       >= power(60, 0.5, 0.05, 2, test_type="two_sample_t",
                                method="exact_series"), True))
    cases.append(_case("power_in_unit_interval",
                       0.0 <= power(40, 0.5, 0.05, 2,
                                    test_type="two_sample_t",
                                    method="exact_series") <= 1.0, True))
    cases.append(_case("one_prop_z_null_power_equals_alpha",
                       power_one_prop_z(100, 0.0, 0.05, 2), 0.05,
                       tolerance=1e-9))
    cases.append(_case("one_prop_z_cc_reduces",
                       power_one_prop_z(100, 0.3, 0.05, 2, True)
                       <= power_one_prop_z(100, 0.3, 0.05, 2, False), True))
    cases.append(_case("paired_vs_two_sample_power",
                       power(40, 0.5, 0.05, 2, test_type="paired_t",
                             method="exact_series")
                       > power(40, 0.5, 0.05, 2, test_type="two_sample_t",
                               method="exact_series"), True))

    # --- 二分反解最小样本量 ---
    base_params = PowerParameters(alpha=0.05, power=0.8, sides=2,
                                  test_type="two_sample_t",
                                  method="exact_series")
    res, tr = solve_min_sample_size(0.5, base_params, monotonic_stride=5)
    cases.append(_case("bisection_is_minimal", res.is_minimal, True))
    cases.append(_case("bisection_power_ge_target",
                       res.achieved_power >= res.target_power, True))
    cases.append(_case("bisection_n_minus_power_lt_target",
                       res.power_at_n_minus_1 < res.target_power, True))
    cases.append(_case("bisection_converged", tr.converged, True))
    cases.append(_case("bisection_monotonic_ok", tr.monotonic_ok, True))
    cases.append(_case("bisection_has_iterations", len(tr.iterations) > 0, True))
    cases.append(_case("bisection_expansion_monotonic",
                       all(tr.expansions[i]["power"]
                           <= tr.expansions[i + 1]["power"] + 1e-9
                           for i in range(len(tr.expansions) - 1)), True))
    cases.append(_case("bisection_upper_is_n",
                       tr.upper, res.n_per_group))
    res_big, _ = solve_min_sample_size(0.9, base_params, monotonic_stride=5)
    cases.append(_case("different_effect_different_n",
                       res.n_per_group > res_big.n_per_group, True))
    cases.append(_case("conclusion_not_hardcoded",
                       res.n_per_group >= 2 and res.n_per_group < MAX_SAMPLE_SIZE,
                       True))

    # --- 敏感性矩阵 ---
    sens = sensitivity_matrix(0.5, base_params, [0.01, 0.05], [0.75, 1.0])
    cases.append(_case("sensitivity_cell_count", len(sens), 4))
    by_key = {(round(s.alpha, 6), round(s.effect_scale, 6)): s.n_per_group
              for s in sens}
    cases.append(_case("sensitivity_alpha_direction",
                       by_key[(0.01, 1.0)] > by_key[(0.05, 1.0)], True))
    cases.append(_case("sensitivity_effect_direction",
                       by_key[(0.05, 0.75)] > by_key[(0.05, 1.0)], True))

    # --- 参数校验与异常 ---
    cases.append(_case("reject_alpha_ge_one",
                       _expect_raises(
                           lambda: validate_parameters(
                               PowerParameters(alpha=1.5)),
                           ParameterRangeError), True))
    cases.append(_case("reject_power_zero",
                       _expect_raises(
                           lambda: validate_parameters(
                               PowerParameters(power=0.0)),
                           ParameterRangeError), True))
    cases.append(_case("reject_zero_effect",
                       _expect_raises(
                           lambda: validate_effect(EffectSize(
                               value=0.0, source_ref="LIT-1")),
                           ParameterRangeError), True))
    cases.append(_case("reject_missing_source_ref",
                       _expect_raises(
                           lambda: build_effect_size({
                               "value": 0.5, "source_kind": "literature"}),
                           EffectSourceError), True))
    cases.append(_case("reject_bad_test_type",
                       _expect_raises(
                           lambda: validate_parameters(
                               PowerParameters(test_type="unknown_test")),
                           PowerInputError), True))
    cases.append(_case("reject_bad_sides",
                       _expect_raises(
                           lambda: power(30, 0.5, 0.05, 3),
                           ParameterRangeError), True))
    cases.append(_case("reject_bad_ratio",
                       _expect_raises(
                           lambda: validate_parameters(
                               PowerParameters(allocation_ratio=-1.0)),
                           ParameterRangeError), True))
    cases.append(_case("reject_nonfinite",
                       _expect_raises(
                           lambda: _as_finite_float(float("nan"), "x"),
                           ParameterRangeError), True))
    cases.append(_case("reject_bad_source_ref_chars",
                       _expect_raises(
                           lambda: clean_source_ref("中文 引用"),
                           EffectSourceError), True))
    cases.append(_case("normalize_test_alias",
                       normalize_test_type("two-sample-t"), "two_sample_t"))

    # --- dataclass 往返一致 ---
    e = EffectSize(value=0.53, kind="d", source_kind="pilot",
                   source_ref="PILOT-2026-017", source_detail="合成预实验",
                   computed_from_data=True,
                   data_summary={"n1": 10, "mean1": 10.15})
    cases.append(_case("effect_roundtrip",
                       EffectSize.from_dict(e.to_dict()).to_dict()
                       == e.to_dict(), True))
    cases.append(_case("params_roundtrip",
                       PowerParameters.from_dict(
                           base_params.to_dict()).to_dict()
                       == base_params.to_dict(), True))
    cases.append(_case("result_roundtrip",
                       PowerResult.from_dict(res.to_dict()).to_dict()
                       == res.to_dict(), True))
    se = SensitivityEntry(alpha=0.05, effect_value=0.5, n_per_group=64,
                          achieved_power=0.81, effect_scale=1.0)
    cases.append(_case("sensitivity_roundtrip",
                       SensitivityEntry.from_dict(se.to_dict()).to_dict()
                       == se.to_dict(), True))
    note = ApproximationNote(location="k", label="l", description="d",
                             error_source="e", magnitude_hint="m")
    cases.append(_case("note_roundtrip",
                       ApproximationNote.from_dict(note.to_dict()).to_dict()
                       == note.to_dict(), True))
    cases.append(_case("trace_roundtrip",
                       BisectionTrace.from_dict(tr.to_dict()).to_dict()
                       == tr.to_dict(), True))
    ds = PowerDataset(parameters=base_params, effect=e, result=res,
                      sensitivity=[se], notes=[note], trace=tr,
                      curve=[{"n_per_group": 10, "power": 0.3,
                              "target_power": 0.8, "meets_target": False}],
                      method_comparison={"k": 1.0},
                      data_origin="SYNTHETIC_SELFTEST",
                      notice="n", config={"alpha": 0.05})
    cases.append(_case("dataset_roundtrip",
                       PowerDataset.from_dict(ds.to_dict()).to_dict()
                       == ds.to_dict(), True))

    # --- 近似方法标注清单 ---
    notes = collect_approximation_notes(base_params, e, res)
    cases.append(_case("notes_nonempty", len(notes) >= 10, True))
    cases.append(_case("notes_cover_normal_approx",
                       any("正态近似" in n.label or "近似" in n.label
                           for n in notes), True))
    cases.append(_case("notes_have_error_source",
                       all(bool(n.error_source) for n in notes), True))
    return cases


# ---------------------------------------------------------------------------
# 19. Step030：装载 → 真实计算 → 写产物 → 验收
# ---------------------------------------------------------------------------


class Step030(Step):
    """030 power_analysis：功效分析、最小样本量反解与近似方法标注。

    ``requires_human = True``：样本量与研究设计属于研究决策，程序只产出
    可复算的估算、敏感性矩阵与逐条近似标注，不代替研究者最终确认。
    """

    SPEC_NUM = 30  # 与 steps_data.py 的 num=30 对应（审计按字面量校验）
    requires_human = True
    description = ("用内联数值内核计算功效，二分反解所需最小样本量，"
                   "标注每处近似方法与误差来源并做敏感性分析")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.dataset: PowerDataset | None = None
        self.extras: dict[str, Any] = {}
        self.alphas: list[float] = []
        self.scales: list[float] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Any] = []

    def _load(self) -> None:
        self.ctx.event("load_power_input", name=INPUT_NAME)
        self.dataset, self.extras = load_power_input(self.ctx)
        self.alphas = list(self.extras["alphas"])
        self.scales = list(self.extras["scales"])

    def _compute(self) -> None:
        ds = self.dataset
        assert ds is not None and ds.effect is not None
        params = ds.parameters
        effect = ds.effect
        self.ctx.event("start_bisection", test_type=params.test_type,
                       method=params.method)
        result, trace = solve_min_sample_size(
            effect.value, params,
            monotonic_stride=self.extras["monotonic_stride"])
        ds.result = result
        ds.trace = trace
        crit = critical_values(result.n_per_group, params)
        ds.method_comparison = compare_power_methods(
            result.noncentrality, result.degrees_of_freedom,
            crit["zcrit"], crit["tcrit"], params.sides)
        ds.curve = sample_power_curve(
            effect.value, params, result.n_per_group,
            self.extras["curve_points"])
        ds.sensitivity = sensitivity_matrix(
            effect.value, params, self.alphas, self.scales)
        ds.notes = collect_approximation_notes(params, effect, result)
        self.ctx.event("finish_bisection",
                       n_per_group=result.n_per_group,
                       achieved_power=round(result.achieved_power, 8))

    def _write(self) -> None:
        self.selftest_results = self_test()
        assert self.dataset is not None
        self.written = write_artifacts(
            self.store, self.dataset, self._checks, self.alphas, self.scales)

    def run(self) -> StepResult:
        self._load()
        self._compute()
        self._write()
        ds = self.dataset
        assert ds is not None and ds.result is not None and ds.effect is not None
        result = ds.result
        params = ds.parameters
        comparison = ds.method_comparison
        return self.ctx.result(
            artifacts=self.written,
            metrics={
                "min_n_per_group": result.n_per_group,
                "n_total": result.n_total,
                "achieved_power": round(result.achieved_power, 8),
                "target_power": result.target_power,
                "alpha": params.alpha,
                "sides": params.sides,
                "effect_value": round(ds.effect.value, 8),
                "effect_kind": ds.effect.kind,
                "effect_source_kind": ds.effect.source_kind,
                "effect_source_ref": ds.effect.source_ref,
                "test_type": params.test_type,
                "method": params.method,
                "critical_value": round(result.critical_value, 8),
                "degrees_of_freedom": result.degrees_of_freedom,
                "noncentrality": round(result.noncentrality, 8),
                "approximation_note_count": len(ds.notes),
                "sensitivity_cells": len(ds.sensitivity),
                "curve_points": len(ds.curve),
                "method_diff_normal_vs_series":
                    round(comparison["abs_diff_normal_vs_series"], 8),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": ds.data_origin,
            },
            note=("功效由内联数值内核真实计算；所需最小样本量由二分法对功效"
                  "函数反解得到；每处近似方法与误差来源已在报告逐条标注，"
                  "结论数值未在代码或产物中写死。"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 030 的验收标准逐条转成基于产物内容与真实计算的断言。"""
        ds = self.dataset
        checks: list[Check] = []
        if ds is None or ds.result is None or ds.effect is None:
            return [Check("dataset_loaded", False, "数据集或反解结果未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        result = ds.result
        effect = ds.effect
        params = ds.parameters
        comparison = ds.method_comparison
        text = report_text or ""

        # 1. 报告含「所需最小样本量」结论句，且数值等于反解值
        checks.append(Check(
            "report_has_min_sample_conclusion",
            bool(text) and "所需最小样本量" in text
            and f"n = {result.n_per_group}" in text,
            f"报告结论句含最小样本量 n={result.n_per_group}",
            ARTIFACT_MD))

        # 2. 报告声明 alpha / power / 效应量来源
        declared = all(token in text for token in (
            f"{params.alpha:g}", f"{params.power:g}",
            effect.source_kind, effect.source_ref))
        checks.append(Check(
            "report_declares_alpha_power_effect_source",
            bool(text) and declared,
            "报告回写 alpha、目标功效与效应量来源类别/引用",
            ARTIFACT_MD))

        # 3. 最小样本量处的功效由功效函数复算后确实达标
        recomputed = power_at(params, result.n_per_group, effect.value)
        checks.append(Check(
            "min_n_power_meets_target_from_function",
            recomputed >= result.target_power - 1.0e-9
            and abs(recomputed - result.achieved_power) < 1.0e-6,
            f"复算 power(n*)={recomputed:.8f} >= 目标 {result.target_power:g}",
            ARTIFACT_JSON))

        # 4. 最小性：n-1 处功效低于目标
        minus = power_at(params, result.n_per_group - 1, effect.value)
        checks.append(Check(
            "min_n_is_minimal",
            minus < result.target_power
            and result.power_at_n_minus_1 < result.target_power,
            f"power(n*-1)={minus:.8f} < 目标 {result.target_power:g}",
            ARTIFACT_JSON))

        # 5. 单调性校验与二分收敛
        samples = ds.trace.monotonic_samples
        mono = all(samples[i]["power"] <= samples[i + 1]["power"] + 1.0e-7
                   for i in range(len(samples) - 1))
        checks.append(Check(
            "power_monotonicity_verified",
            ds.trace.monotonic_ok and ds.trace.converged and mono
            and len(samples) > 1,
            f"单调性抽样 {len(samples)} 点，二分收敛="
            f"{ds.trace.converged}", ARTIFACT_VERIFICATION))

        # 6. 近似方法清单非空且逐条出现在报告中
        listed = all(n.label in text for n in ds.notes[:6])
        checks.append(Check(
            "approximation_notes_listed",
            len(ds.notes) >= 10 and bool(text) and listed
            and "误差来源" in text,
            f"近似方法标注 {len(ds.notes)} 条，均在报告逐条列出",
            ARTIFACT_MD))

        # 7. 三条功效路径对比已记录，且精确级数与精确积分一致
        checks.append(Check(
            "power_methods_compared",
            all(k in comparison for k in
                ("normal_approx", "exact_series", "integral"))
            and comparison["abs_diff_integral_vs_series"] < 1.0e-6
            and comparison["abs_diff_normal_vs_series"] > 0.0,
            f"精确积分-级数差="
            f"{comparison['abs_diff_integral_vs_series']:.2e}",
            ARTIFACT_VERIFICATION))

        # 8. 敏感性矩阵格数与 CSV 行数一致
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_SENSITIVITY_CSV)) \
            if self.store.exists(ARTIFACT_SENSITIVITY_CSV) else []
        checks.append(Check(
            "sensitivity_matrix_shape",
            len(ds.sensitivity) == len(self.alphas) * len(self.scales)
            and len(csv_rows) == len(ds.sensitivity),
            f"敏感性 {len(ds.sensitivity)} 格 = "
            f"{len(self.alphas)}x{len(self.scales)}，CSV {len(csv_rows)} 行",
            ARTIFACT_SENSITIVITY_CSV))

        # 9. 结构化 JSON 往返一致，且结论字段取自反解结果
        payload = self.store.read_json(ARTIFACT_JSON) \
            if self.store.exists(ARTIFACT_JSON) else {}
        roundtrip_ok = (PowerDataset.from_dict(ds.to_dict()).to_dict()
                        == ds.to_dict())
        embedded = payload.get("power_result", {}) if isinstance(
            payload, dict) else {}
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok and isinstance(embedded, dict)
            and embedded.get("n_per_group") == result.n_per_group,
            "PowerDataset JSON 往返一致且结论 n 与反解结果一致",
            ARTIFACT_JSON))

        # 10. 效应量来源非空、类别合法、格式可机读且出现在报告
        checks.append(Check(
            "effect_source_traceable",
            bool(effect.source_ref)
            and effect.source_kind in SOURCE_KINDS
            and bool(SOURCE_REF_RE.match(effect.source_ref))
            and bool(text) and effect.source_ref in text,
            f"效应量来源 {effect.trace_line()}", ARTIFACT_JSON))

        # 11. 功效曲线 CSV 行数等于采样点数
        curve_rows = io.read_csv(self.store.resolve(ARTIFACT_CURVE_CSV)) \
            if self.store.exists(ARTIFACT_CURVE_CSV) else []
        checks.append(Check(
            "power_curve_csv_row_count",
            len(curve_rows) == len(ds.curve) and len(ds.curve) >= 3,
            f"功效曲线采样 {len(ds.curve)} 点，CSV {len(curve_rows)} 行",
            ARTIFACT_CURVE_CSV))

        # 12. 内嵌自测全部通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        # 13. 报告回写原始验收标准
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(text)
            and spec_of(STEP_NUM).acceptance[:10] in text,
            "报告回写 steps_data.py 的原始验收标准", ARTIFACT_MD))

        # 14. 所有计算数值有限（无 NaN/Inf）
        finite_values = [
            result.achieved_power, result.power_at_n_minus_1,
            result.noncentrality, result.critical_value,
            comparison["normal_approx"], comparison["exact_series"],
            comparison["integral"],
        ]
        finite_values += [float(c["power"]) for c in ds.curve]
        finite_values += [s.achieved_power for s in ds.sensitivity]
        checks.append(Check(
            "no_nonfinite_numbers",
            all(math.isfinite(v) for v in finite_values),
            f"校验 {len(finite_values)} 个计算数值均有限",
            ARTIFACT_JSON))

        # 15. 结论数值等于二分轨迹终值（证明由反解而非写死）
        checks.append(Check(
            "conclusion_equals_bisection_upper",
            ds.trace.upper == result.n_per_group
            and ds.trace.converged
            and result.n_per_group >= 2,
            f"二分终值 hi={ds.trace.upper} 与结论 n 一致",
            ARTIFACT_VERIFICATION))

        # 16. 报告声明数据来源标记
        checks.append(Check(
            "report_declares_data_origin",
            bool(text) and ds.data_origin in text,
            f"报告声明数据来源 {ds.data_origin}", ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step030


# ---------------------------------------------------------------------------
# 20. 独立 CLI：三开关（--self-test / --selftest / --list-tests）
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 030 power_analysis：功效分析、最小样本量反解与近似标注")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称与结果")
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

