# -*- coding: utf-8 -*-
"""步骤 071/100 · assumption_checks（统计前提检验与替代方法闭环）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 检查独立性、样本量、多重比较校正
    输入  : 070（假设检验清单，关联每个检验 ID）
    输出  : 前提检查报告
    产物  : outputs/071_assumptions.json
    验收  : 每条检验的前提有检查结论；不满足时换方法并说明

本模块做的真实、有限、可验证的软件工作：把"每条检验的前提条件"变成
**可复算的数值结论矩阵**，并在前提不满足时给出**可复算的替代方法闭环**：

    1. 数值内核（纯标准库）：Lanczos log-gamma、正则化不完全 gamma 的
       级数与连分式、正则化不完全 beta 的连分式、erf/erfc 标准正态、
       正态/卡方/t/F 四种分布的 CDF 与 SF、Acklam 逆正态 + 二分求分位数。
    2. 正态性：Jarque-Bera（偏度/峰度真实计算，卡方 df=2 上尾求 p），
       并附 Kolmogorov-Smirnov 渐近级数作为交叉印证（近似方法与适用边界
       在报告中显式标注，不冒充精确检验）。
    3. 方差齐性：Levene 检验，支持均值中心与中位数中心（Brown-Forsythe），
       p 值由 F 分布 SF（不完全 beta）求得，并报告 df1/df2 自由度校验。
    4. 独立性：Wald-Wolfowitz 游程检验（中位数分割符号，正态近似 p），
       以及滞后一阶自相关与 Durbin-Watson 统计量。
    5. 离群：IQR 规则（Tukey 1.5×IQR）与 MAD 规则（修正 z 分数 0.6745）。
    6. 样本量与自由度：基于效应量与功效的所需样本量（正态近似，标注）、
       实际每组样本量对比、Levene/残差自由度正值校验。
    7. 多重比较：Holm 逐步下降校正。
    8. 前提矩阵：对输入中每条已做检验（关联 070 检验 ID）逐条列出
       正态性/方差齐性/独立性/样本量/测量层级五类前提，每项给出
       检查方法、统计量、p 值或判据、结论（satisfied / violated /
       insufficient_evidence），缺一项即判不合格。
    9. 替代方法闭环：前提 violated 时，按输入提供的替代映射表给出
       替代方法建议与理由，并如实记录"是否已在 070 结果中改用替代方法"
       （由输入 adopted_method 与建议方法比对，不伪造），未给替代即不合格。

明确不做、也绝不伪装做的事：
    * 不代替研究者判断研究结论是否成立；所有结论字符串来自对输入数据
      的真实数值计算，不写死"显著 / 不显著"等研究结论。
    * 不把"标识符/格式合法"谎称为"结论已证实"。
    * 不把合成自检材料冒充研究证据：selftest 模式输入必须带
      synthetic 标记与 notice，产物如实标注 data_origin。
    * 不依赖 scipy / statsmodels / pandas / numpy：全部数值算法本文件内联。
    * 上游 070 以 optional 方式读取；缺失不作失败，只在产物/指标里如实
      记录可用性，绝不伪造上游检验结果。

自检校验命令：
    python 071_assumption_checks/s071_assumption_checks.py --self-test
    python research_agent 链路：check_step.py 71
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import io as _stdlib_io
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
# 0. 常量、枚举与方法学默认参数（可被 ctx.config_value() 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 71
SLUG = "assumption_checks"

ARTIFACT_JSON = "071_assumptions.json"          # 主产物（= spec.artifact_rel）
ARTIFACT_MD = "071_assumptions.md"
ARTIFACT_MATRIX_CSV = "071_premise_matrix.csv"
ARTIFACT_MATRIX_JSON = "071_premise_matrix.json"
ARTIFACT_SUBSTITUTIONS_CSV = "071_substitutions.csv"
ARTIFACT_SUBSTITUTIONS_JSONL = "071_substitutions.jsonl"
ARTIFACT_DIAGNOSTICS_JSONL = "071_diagnostics.jsonl"
ARTIFACT_SELFTEST = "071_self_test.json"
ARTIFACT_VERIFICATION = "071_verification.json"

INPUT_NAME = "071_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

DEFAULT_ALPHA = 0.05
DEFAULT_TARGET_POWER = 0.80
DEFAULT_IQR_MULTIPLIER = 1.5
DEFAULT_MAD_THRESHOLD = 3.5
MAD_TO_SD_SCALE = 0.6745          # MAD 转标准差的 0.6745 系数
DEFAULT_DW_LOW = 1.5              # Durbin-Watson 经验区间下界
DEFAULT_DW_HIGH = 2.5             # Durbin-Watson 经验区间上界
DEFAULT_MIN_RUNS_LENGTH = 4       # 游程检验所需最短序列

# 前提结论三值枚举（验收口径明确要求）
CONCLUSIONS = ("satisfied", "violated", "insufficient_evidence")

# 每条检验必须逐条列出的五类前提
PREMISE_KEYS = (
    "normality",
    "variance_homogeneity",
    "independence",
    "sample_size",
    "measurement_level",
)

PREMISE_LABELS = dict(zip(
    PREMISE_KEYS,
    ("正态性", "方差齐性", "独立性", "样本量/自由度", "测量层级"),
))

# 测量层级偏序；方法要求的最小层级
LEVEL_ORDER = {"nominal": 0, "ordinal": 1, "interval": 2, "ratio": 3}
VALID_MEASUREMENT_LEVELS = frozenset(LEVEL_ORDER)
MIN_REQUIRED_LEVEL = {
    "independent_t": "interval",
    "paired_t": "interval",
    "one_sample_t": "interval",
    "anova": "interval",
    "welch_t": "interval",
    "mann_whitney_u": "ordinal",
    "wilcoxon_signed_rank": "ordinal",
    "kruskal_wallis": "ordinal",
    "mcnemar_exact": "nominal",
    "chi_square": "nominal",
    "fisher_exact": "nominal",
}
DEFAULT_MIN_LEVEL = "interval"

# 替代映射表每条规则必须具备的字段（用于完整性校验，可复算）
SUBSTITUTION_RULE_FIELDS = (
    "id", "original_method", "trigger", "alternative", "reason",
)
# 映射表至少要覆盖这些触发前提（缺一个则校验不通过）
REQUIRED_TRIGGERS = frozenset(PREMISE_KEYS)

# KS 近似方法与适用边界的显式标注（写入主产物与 Markdown，不冒充精确）
KS_APPROXIMATION_NOTE = (
    "近似方法：Kolmogorov 渐近分布级数 Q(lambda)=2*sum((-1)^(j-1)*exp(-2*j^2*lambda^2))，"
    "并对 D 用 Stephens 有限样本修正 lambda=(sqrt(n)+0.12+0.11/sqrt(n))*D。"
    "适用边界：均值与标准差由同一样本估计，故该 p 值属于 Lilliefors 情形的"
    "保守近似而非精确分布；n>=30 时渐近近似较可靠，n<30 仅作参考，"
    "应优先采用 Jarque-Bera 或置换/精确检验。本步骤明确标注其为近似。"
)

# 数据血缘取值
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_RESEARCHER = "RESEARCHER_INPUT"

# Lanczos log-gamma 系数（g=7, n=9）
_LANCZOS_G = 7.0
_LANCZOS_C = (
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

# Acklam 逆正态有理逼近系数
_ACKLAM_A = (-3.969683028665376e+01, 2.209460984245205e+02,
             -2.759285104469687e+02, 1.383577518672690e+02,
             -3.066479806614716e+01, 2.506628277459239e+00)
_ACKLAM_B = (-5.447609879822406e+01, 1.615858368580409e+02,
             -1.556989798598866e+02, 6.680131188771972e+01,
             -1.328068155288572e+01)
_ACKLAM_C = (-7.784894002430293e-03, -3.223964580411365e-01,
             -2.400758277161838e+00, -2.549732539343734e+00,
             4.374664141464968e+00, 2.938163982698783e+00)
_ACKLAM_D = (7.784695709041462e-03, 3.224671290700398e-01,
             2.445134137142996e+00, 3.754408661907416e+00)
_ACKLAM_PLOW = 0.02425


# ---------------------------------------------------------------------------
# 1. 领域异常（区分输入不合规与程序/数值错误）
# ---------------------------------------------------------------------------


class AssumptionInputError(ValueError):
    """输入材料结构不合规（缺字段、字段类型错、引用不存在）。"""


class StatKernelError(ValueError):
    """数值内核参数非法（自由度非正、分布参数越界、迭代不收敛）。"""


class SampleDataError(ValueError):
    """样本数据不足以完成某项检验（空序列、方差为零、样本量过小）。"""


class PremiseMatrixError(ValueError):
    """前提矩阵构造失败（检验清单空、前提缺项、结论越界）。"""


class SubstitutionMapError(ValueError):
    """替代方法映射表不合规（缺字段、缺触发前提、无法闭环）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过（仅由 main 的 --self-test 使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（6 个 dataclass，均带 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class PremiseCheck:
    """单条前提的检查结论：方法 / 统计量 / p 或判据 / 结论。"""

    assumption: str
    check_method: str
    statistic: float | None
    p_value: float | None
    criterion: str
    conclusion: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "assumption": self.assumption,
            "check_method": self.check_method,
            "statistic": self.statistic,
            "p_value": self.p_value,
            "criterion": self.criterion,
            "conclusion": self.conclusion,
            "detail": self.detail,
        }
        return payload

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "PremiseCheck":
        stat = d.get("statistic")
        pval = d.get("p_value")
        return cls(
            assumption=str(d["assumption"]),
            check_method=str(d["check_method"]),
            statistic=None if stat is None else float(stat),
            p_value=None if pval is None else float(pval),
            criterion=str(d.get("criterion", "")),
            conclusion=str(d["conclusion"]),
            detail=str(d.get("detail", "")),
        )


@dataclass
class TestAssumptionProfile:
    """一条已做检验（关联 070 检验 ID）的完整前提清单。"""

    test_id: str
    method: str
    data_refs: list[str]
    measurement_level: str
    adopted_method: str
    premises: list[PremiseCheck] = field(default_factory=list)
    overall: str = "insufficient_evidence"

    def premise(self, key: str) -> PremiseCheck | None:
        for item in self.premises:
            if item.assumption == key:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "method": self.method,
            "data_refs": list(self.data_refs),
            "measurement_level": self.measurement_level,
            "adopted_method": self.adopted_method,
            "premises": [p.to_dict() for p in self.premises],
            "overall": self.overall,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "TestAssumptionProfile":
        return cls(
            test_id=str(d["test_id"]),
            method=str(d["method"]),
            data_refs=[str(x) for x in d.get("data_refs", [])],
            measurement_level=str(d.get("measurement_level", "")),
            adopted_method=str(d.get("adopted_method", "")),
            premises=[PremiseCheck.from_dict(x) for x in d.get("premises", [])],
            overall=str(d.get("overall", "insufficient_evidence")),
        )


@dataclass
class AlternativeMethod:
    """前提 violated 时的一条替代方法闭环记录。"""

    test_id: str
    trigger_assumption: str
    original_method: str
    alternative: str
    reason: str
    closed: bool
    applied: bool
    result_method: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "trigger_assumption": self.trigger_assumption,
            "original_method": self.original_method,
            "alternative": self.alternative,
            "reason": self.reason,
            "closed": self.closed,
            "applied": self.applied,
            "result_method": self.result_method,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AlternativeMethod":
        return cls(
            test_id=str(d["test_id"]),
            trigger_assumption=str(d["trigger_assumption"]),
            original_method=str(d["original_method"]),
            alternative=str(d.get("alternative", "")),
            reason=str(d.get("reason", "")),
            closed=bool(d.get("closed", False)),
            applied=bool(d.get("applied", False)),
            result_method=str(d.get("result_method", "")),
            detail=str(d.get("detail", "")),
        )


@dataclass
class HolmResult:
    """Holm 逐步下降多重比较校正结果。"""

    raw_p: float
    rank: int
    adjusted_p: float
    significant: bool
    alpha: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_p": self.raw_p,
            "rank": self.rank,
            "adjusted_p": self.adjusted_p,
            "significant": self.significant,
            "alpha": self.alpha,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "HolmResult":
        return cls(
            raw_p=float(d["raw_p"]),
            rank=int(d["rank"]),
            adjusted_p=float(d["adjusted_p"]),
            significant=bool(d["significant"]),
            alpha=float(d["alpha"]),
        )


@dataclass
class GroupSummary:
    """一组数值数据的描述统计与正态性/离群诊断（真实计算）。"""

    name: str
    n: int
    mean: float
    stdev: float
    minimum: float
    q1: float
    median: float
    q3: float
    maximum: float
    iqr: float
    mad: float
    skewness: float
    kurtosis: float
    iqr_outlier_indices: list[int]
    mad_outlier_indices: list[int]
    jb_statistic: float
    jb_p_value: float
    ks_statistic: float
    ks_p_value: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "n": self.n,
            "mean": self.mean,
            "stdev": self.stdev,
            "minimum": self.minimum,
            "q1": self.q1,
            "median": self.median,
            "q3": self.q3,
            "maximum": self.maximum,
            "iqr": self.iqr,
            "mad": self.mad,
            "skewness": self.skewness,
            "kurtosis": self.kurtosis,
            "iqr_outlier_indices": list(self.iqr_outlier_indices),
            "mad_outlier_indices": list(self.mad_outlier_indices),
            "jb_statistic": self.jb_statistic,
            "jb_p_value": self.jb_p_value,
            "ks_statistic": self.ks_statistic,
            "ks_p_value": self.ks_p_value,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "GroupSummary":
        return cls(
            name=str(d["name"]),
            n=int(d["n"]),
            mean=float(d["mean"]),
            stdev=float(d["stdev"]),
            minimum=float(d["minimum"]),
            q1=float(d["q1"]),
            median=float(d["median"]),
            q3=float(d["q3"]),
            maximum=float(d["maximum"]),
            iqr=float(d["iqr"]),
            mad=float(d["mad"]),
            skewness=float(d["skewness"]),
            kurtosis=float(d["kurtosis"]),
            iqr_outlier_indices=[int(i) for i in d.get("iqr_outlier_indices", [])],
            mad_outlier_indices=[int(i) for i in d.get("mad_outlier_indices", [])],
            jb_statistic=float(d["jb_statistic"]),
            jb_p_value=float(d["jb_p_value"]),
            ks_statistic=float(d["ks_statistic"]),
            ks_p_value=float(d["ks_p_value"]),
        )


@dataclass
class AssumptionReport:
    """整体前提检查报告（主产物 071_assumptions.json 的内容）。"""

    step: int
    slug: str
    alpha: float
    target_power: float
    conclusion_levels: list[str]
    premise_keys: list[str]
    acceptance_criteria: str
    assumption_matrix: list[TestAssumptionProfile]
    substitutions: list[AlternativeMethod]
    substitution_map: list[dict[str, Any]]
    substitution_map_sha256: str
    group_summaries: dict[str, dict[str, Any]]
    diagnostics: list[dict[str, Any]]
    multiple_comparison: list[dict[str, Any]]
    sample_size_check: dict[str, Any]
    homogeneity_check: dict[str, Any]
    independence_check: dict[str, Any]
    ks_approximation_note: str
    data_origin: str
    notice: str
    upstream_070_available: bool
    data_provenance: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "slug": self.slug,
            "alpha": self.alpha,
            "target_power": self.target_power,
            "conclusion_levels": list(self.conclusion_levels),
            "premise_keys": list(self.premise_keys),
            "acceptance_criteria": self.acceptance_criteria,
            "assumption_matrix": [p.to_dict() for p in self.assumption_matrix],
            "substitutions": [s.to_dict() for s in self.substitutions],
            "substitution_map": [dict(r) for r in self.substitution_map],
            "substitution_map_sha256": self.substitution_map_sha256,
            "group_summaries": {k: dict(v) for k, v in self.group_summaries.items()},
            "diagnostics": [dict(x) for x in self.diagnostics],
            "multiple_comparison": [dict(x) for x in self.multiple_comparison],
            "sample_size_check": dict(self.sample_size_check),
            "homogeneity_check": dict(self.homogeneity_check),
            "independence_check": dict(self.independence_check),
            "ks_approximation_note": self.ks_approximation_note,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "upstream_070_available": self.upstream_070_available,
            "data_provenance": dict(self.data_provenance),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AssumptionReport":
        return cls(
            step=int(d["step"]),
            slug=str(d["slug"]),
            alpha=float(d["alpha"]),
            target_power=float(d["target_power"]),
            conclusion_levels=[str(x) for x in d.get("conclusion_levels", [])],
            premise_keys=[str(x) for x in d.get("premise_keys", [])],
            acceptance_criteria=str(d.get("acceptance_criteria", "")),
            assumption_matrix=[TestAssumptionProfile.from_dict(x)
                               for x in d.get("assumption_matrix", [])],
            substitutions=[AlternativeMethod.from_dict(x)
                           for x in d.get("substitutions", [])],
            substitution_map=[dict(x) for x in d.get("substitution_map", [])],
            substitution_map_sha256=str(d.get("substitution_map_sha256", "")),
            group_summaries={str(k): dict(v)
                             for k, v in d.get("group_summaries", {}).items()},
            diagnostics=[dict(x) for x in d.get("diagnostics", [])],
            multiple_comparison=[dict(x)
                                 for x in d.get("multiple_comparison", [])],
            sample_size_check=dict(d.get("sample_size_check", {})),
            homogeneity_check=dict(d.get("homogeneity_check", {})),
            independence_check=dict(d.get("independence_check", {})),
            ks_approximation_note=str(d.get("ks_approximation_note", "")),
            data_origin=str(d.get("data_origin", "")),
            notice=str(d.get("notice", "")),
            upstream_070_available=bool(d.get("upstream_070_available", False)),
            data_provenance=dict(d.get("data_provenance", {})),
        )


# ---------------------------------------------------------------------------
# 3. 数值内核：log-gamma / 不完全 gamma / 不完全 beta / 四种分布 CDF-SF-PPF
# ---------------------------------------------------------------------------


def log_gamma(z: float) -> float:
    """Lanczos 近似的 ln(Gamma(z))；z<0.5 用反射公式。"""
    if z < 0.5:
        return math.log(math.pi / math.sin(math.pi * z)) - log_gamma(1.0 - z)
    z -= 1.0
    x = _LANCZOS_C[0]
    for i in range(1, len(_LANCZOS_C)):
        x += _LANCZOS_C[i] / (z + i)
    t = z + _LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi)
            + (z + 0.5) * math.log(t) - t + math.log(x))


def _gamma_p_series(a: float, x: float) -> float:
    """正则化下不完全 Gamma P(a,x) 的级数展开（x < a+1 时使用）。"""
    if x <= 0.0:
        return 0.0
    gln = log_gamma(a)
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1, 500):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-16:
            break
    return total * math.exp(-x + a * math.log(x) - gln)


def _gamma_q_cf(a: float, x: float) -> float:
    """正则化上不完全 Gamma Q(a,x) 的连分式（x >= a+1 时使用，数值稳定）。"""
    gln = log_gamma(a)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def gamma_p(a: float, x: float) -> float:
    """正则化下不完全 Gamma P(a,x) = 1 - Q(a,x)。"""
    if a <= 0.0 or x < 0.0:
        raise StatKernelError(f"gamma_p 参数非法：a={a}, x={x}")
    if x == 0.0:
        return 0.0
    if x < a + 1.0:
        return _gamma_p_series(a, x)
    return 1.0 - _gamma_q_cf(a, x)


def gamma_q(a: float, x: float) -> float:
    """正则化上不完全 Gamma Q(a,x)，优先走连分式避免大 x 时的相消误差。"""
    if a <= 0.0 or x < 0.0:
        raise StatKernelError(f"gamma_q 参数非法：a={a}, x={x}")
    if x == 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_cf(a, x)


def chi2_cdf(x: float, k: float) -> float:
    """卡方分布 CDF P(X<=x)，自由度 k。"""
    if x <= 0.0:
        return 0.0
    if k <= 0.0:
        raise StatKernelError(f"卡方自由度必须为正：{k}")
    return gamma_p(k / 2.0, x / 2.0)


def chi2_sf(x: float, k: float) -> float:
    """卡方分布上尾 P(X>x)，自由度 k（用 Q 连分式，避免 1-P 相消）。"""
    if x <= 0.0:
        return 1.0
    if k <= 0.0:
        raise StatKernelError(f"卡方自由度必须为正：{k}")
    return gamma_q(k / 2.0, x / 2.0)


def normal_pdf(x: float) -> float:
    """标准正态密度 phi(x)。"""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def normal_cdf(x: float) -> float:
    """标准正态 CDF，使用标准库 erf。"""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def normal_sf(x: float) -> float:
    """标准正态上尾，使用 erfc（尾部更稳定）。"""
    return 0.5 * math.erfc(x / math.sqrt(2.0))


def normal_ppf(p: float) -> float:
    """标准正态分位数：Acklam 有理逼近 + 一步 Newton 精炼。"""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a, b, c, d = _ACKLAM_A, _ACKLAM_B, _ACKLAM_C, _ACKLAM_D
    plow = _ACKLAM_PLOW
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) \
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    elif p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) \
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    else:
        q = p - 0.5
        r = q * q
        x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q \
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    # 一步 Newton：把 Acklam 的 ~1e-9 误差压到机器精度附近
    err = normal_cdf(x) - p
    pdf = normal_pdf(x)
    if pdf > 0.0 and abs(err) > 1e-15:
        x -= err / pdf
    return x


def _beta_cf(a: float, b: float, x: float) -> float:
    """不完全 Beta 的 Lentz 连分式（Numerical Recipes betacf）。"""
    tiny = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 500):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return h


def incbeta(a: float, b: float, x: float) -> float:
    """正则化不完全 Beta I_x(a,b)。

    关键正确性：lnB(a,b) = lnGamma(a)+lnGamma(b)-lnGamma(a+b)，
    而本文件 lbeta = lnGamma(a+b)-lnGamma(a)-lnGamma(b) = -lnB(a,b)，
    因此前置因子 bt = exp(lbeta + a*ln(x) + b*ln(1-x)) = x^a(1-x)^b/B(a,b)。
    这里必须是 ``+ lbeta``；写成 ``- lbeta`` 会使 F/t 分布与 Levene 的
    p 值全部错误（这正是本步骤旧实现失败用例的根因）。
    """
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if a <= 0.0 or b <= 0.0:
        raise StatKernelError(f"incbeta 参数非法：a={a}, b={b}")
    lbeta = log_gamma(a + b) - log_gamma(a) - log_gamma(b)
    bt = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _beta_cf(a, b, x) / a
    return 1.0 - bt * _beta_cf(b, a, 1.0 - x) / b


def f_cdf(x: float, df1: float, df2: float) -> float:
    """F 分布 CDF，通过 I_{df1*x/(df1*x+df2)}(df1/2, df2/2)。"""
    if x <= 0.0:
        return 0.0
    if df1 <= 0.0 or df2 <= 0.0:
        raise StatKernelError("F 分布自由度必须为正")
    return incbeta(df1 / 2.0, df2 / 2.0, df1 * x / (df1 * x + df2))


def f_sf(x: float, df1: float, df2: float) -> float:
    """F 分布上尾 P(F>x)，通过 I_{df2/(df2+df1*x)}(df2/2, df1/2)。

    Levene 检验的 p 值即由本函数求得。
    """
    if x <= 0.0:
        return 1.0
    if df1 <= 0.0 or df2 <= 0.0:
        raise StatKernelError("F 分布自由度必须为正")
    return incbeta(df2 / 2.0, df1 / 2.0, df2 / (df2 + df1 * x))


def t_sf(t: float, df: float) -> float:
    """t 分布上尾 P(T>t)（单侧），df 自由度。"""
    if df <= 0.0:
        raise StatKernelError(f"t 分布自由度必须为正：{df}")
    x = df / (df + t * t)
    return 0.5 * incbeta(df / 2.0, 0.5, x)


def t_cdf(t: float, df: float) -> float:
    """t 分布 CDF，利用对称性由 t_sf 组合。"""
    if t >= 0.0:
        return 1.0 - t_sf(t, df)
    return t_sf(-t, df)


def _bisect_cdf(func: Any, target: float, lo: float, hi: float,
                tol: float = 1e-12, max_iter: int = 300) -> float:
    """对单调递增的 CDF 做二分求根 func(x)=target。"""
    f_lo = func(lo)
    f_hi = func(hi)
    if f_lo > target:
        return lo
    if f_hi < target:
        return hi
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        f_mid = func(mid)
        if abs(f_mid - target) < tol or (hi - lo) < tol:
            return mid
        if f_mid < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def chi2_ppf(p: float, k: float) -> float:
    """卡方分位数：二分求根（单调 CDF）。"""
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return math.inf
    hi = max(1.0, k)
    while chi2_cdf(hi, k) < p and hi < 1e9:
        hi *= 2.0
    return _bisect_cdf(lambda x: chi2_cdf(x, k), p, 0.0, hi)


def t_ppf(p: float, df: float) -> float:
    """t 分位数：二分求根（单调 CDF）。"""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    lo, hi = -1.0, 1.0
    while t_cdf(lo, df) > p and lo > -1e9:
        lo *= 2.0
    while t_cdf(hi, df) < p and hi < 1e9:
        hi *= 2.0
    return _bisect_cdf(lambda x: t_cdf(x, df), p, lo, hi)


def f_ppf(p: float, df1: float, df2: float) -> float:
    """F 分位数：二分求根（可选分位数函数，供临界值复算）。"""
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return math.inf
    hi = 1.0
    while f_cdf(hi, df1, df2) < p and hi < 1e9:
        hi *= 2.0
    return _bisect_cdf(lambda x: f_cdf(x, df1, df2), p, 0.0, hi)


# ---------------------------------------------------------------------------
# 4. 描述统计、矩估计、分位数与离群规则
# ---------------------------------------------------------------------------


def mean_of(xs: Sequence[float]) -> float:
    """算术均值；空序列抛输入错误。"""
    if not xs:
        raise SampleDataError("空序列无法求均值")
    return sum(xs) / len(xs)


def variance_of(xs: Sequence[float], ddof: int = 1) -> float:
    """方差；ddof=1 为无偏样本方差。"""
    n = len(xs)
    if n - ddof <= 0:
        raise SampleDataError("样本量不足以估计方差")
    m = mean_of(xs)
    return sum((x - m) ** 2 for x in xs) / (n - ddof)


def stdev_of(xs: Sequence[float], ddof: int = 1) -> float:
    """标准差。"""
    return math.sqrt(variance_of(xs, ddof))


def central_moments(xs: Sequence[float]) -> tuple[float, float, float, float]:
    """返回 (n, m2, m3, m4)，使用 /n 定义的中心矩（JB 检验口径）。"""
    n = len(xs)
    if n < 3:
        raise SampleDataError("矩估计至少需要 3 个观测")
    m = mean_of(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    m3 = sum((x - m) ** 3 for x in xs) / n
    m4 = sum((x - m) ** 4 for x in xs) / n
    return float(n), m2, m3, m4


def skewness_of(xs: Sequence[float]) -> float:
    """偏度 g1 = m3 / m2^(3/2)。"""
    _, m2, m3, _ = central_moments(xs)
    if m2 <= 0.0:
        return 0.0
    return m3 / (m2 ** 1.5)


def kurtosis_of(xs: Sequence[float]) -> float:
    """峰度（Pearson 定义，非超额）b2 = m4 / m2^2；正态分布为 3。"""
    _, m2, _, m4 = central_moments(xs)
    if m2 <= 0.0:
        return 0.0
    return m4 / (m2 ** 2)


def quantile_type7(sorted_xs: Sequence[float], p: float) -> float:
    """线性插值分位数（R/NumPy type-7 口径）。"""
    n = len(sorted_xs)
    if n == 0:
        raise SampleDataError("空序列无法求分位数")
    if n == 1:
        return sorted_xs[0]
    h = (n - 1) * p
    lo = int(math.floor(h))
    hi = min(lo + 1, n - 1)
    frac = h - lo
    return sorted_xs[lo] + frac * (sorted_xs[hi] - sorted_xs[lo])


def iqr_outliers(xs: Sequence[float], k: float = DEFAULT_IQR_MULTIPLIER
                 ) -> list[tuple[int, float, float]]:
    """Tukey IQR 规则离群检测。

    返回 [(索引, 值, 上下界距离)]，仅含落在
    [Q1-k*IQR, Q3+k*IQR] 之外的点。
    """
    if len(xs) < 4:
        raise SampleDataError("IQR 离群检测至少需要 4 个观测")
    s = sorted(xs)
    q1 = quantile_type7(s, 0.25)
    q3 = quantile_type7(s, 0.75)
    spread = q3 - q1
    low = q1 - k * spread
    high = q3 + k * spread
    out: list[tuple[int, float, float]] = []
    for i, x in enumerate(xs):
        if x < low:
            out.append((i, x, low - x))
        elif x > high:
            out.append((i, x, x - high))
    return out


def mad_outliers(xs: Sequence[float], threshold: float = DEFAULT_MAD_THRESHOLD
                 ) -> list[tuple[int, float, float]]:
    """MAD 修正 z 分数离群检测：|0.6745*(x-med)/MAD| > threshold。"""
    if len(xs) < 3:
        raise SampleDataError("MAD 离群检测至少需要 3 个观测")
    med = statistics.median(xs)
    abs_dev = [abs(x - med) for x in xs]
    mad = statistics.median(abs_dev)
    if mad <= 0.0:
        return []
    out: list[tuple[int, float, float]] = []
    for i, x in enumerate(xs):
        mz = MAD_TO_SD_SCALE * (x - med) / mad
        if abs(mz) > threshold:
            out.append((i, x, mz))
    return out


def kolmogorov_q(lam: float) -> float:
    """Kolmogorov 渐近分布上尾 Q(lambda) 的交替级数。"""
    if lam <= 0.0:
        return 1.0
    total = 0.0
    for j in range(1, 201):
        term = math.exp(-2.0 * j * j * lam * lam)
        total += (1.0 if j % 2 == 1 else -1.0) * term
        if term < 1e-18:
            break
    return min(1.0, max(0.0, 2.0 * total))


# ---------------------------------------------------------------------------
# 5. 真实统计检验（正态性 / 方差齐性 / 独立性 / 离群 / 多重比较 / 样本量）
# ---------------------------------------------------------------------------


def jarque_bera(xs: Sequence[float]) -> dict[str, Any]:
    """Jarque-Bera 正态性检验：由偏度/峰度真实计算，卡方 df=2 上尾求 p。"""
    n, m2, m3, m4 = central_moments(xs)
    if m2 <= 0.0:
        raise SampleDataError("方差为 0，无法做 Jarque-Bera 检验")
    g1 = m3 / (m2 ** 1.5)
    g2 = m4 / (m2 ** 2)
    jb = (n / 6.0) * (g1 ** 2 + (g2 - 3.0) ** 2 / 4.0)
    return {
        "n": int(n),
        "skewness": g1,
        "kurtosis": g2,
        "statistic": jb,
        "df": 2,
        "p_value": chi2_sf(jb, 2.0),
        "method": "jarque_bera",
    }


def ks_normal_test(xs: Sequence[float]) -> dict[str, Any]:
    """Kolmogorov-Smirnov 对拟合正态的检验（近似，显式标注边界）。

    D = max(D+, D-) 真实计算；p 用 Kolmogorov 渐近级数近似。参数为样本
    估计，属 Lilliefors 情形的保守近似，见 KS_APPROXIMATION_NOTE。
    """
    n = len(xs)
    if n < 3:
        raise SampleDataError("KS 检验至少需要 3 个观测")
    m = mean_of(xs)
    s = stdev_of(xs, ddof=1)
    if s <= 0.0:
        raise SampleDataError("标准差为 0，无法做 KS 检验")
    z = sorted((x - m) / s for x in xs)
    d_plus = max((i + 1) / n - normal_cdf(z[i]) for i in range(n))
    d_minus = max(normal_cdf(z[i]) - i / n for i in range(n))
    d_stat = max(d_plus, d_minus)
    lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * d_stat
    return {
        "n": n,
        "D_plus": d_plus,
        "D_minus": d_minus,
        "statistic": d_stat,
        "lambda": lam,
        "p_value": kolmogorov_q(lam),
        "method": "kolmogorov_asymptotic_series",
        "approximation": True,
        "estimated_params": True,
        "boundary_note": KS_APPROXIMATION_NOTE,
    }


def levene_test(groups: Mapping[str, Sequence[float]],
                center: str = "median") -> dict[str, Any]:
    """Levene 方差齐性检验。

    center="median" 即 Brown-Forsythe 版本；center="mean" 为原始 Levene。
    p 值由 F 分布 SF（正则化不完全 beta）求得，含 df1=k-1、df2=N-k
    自由度校验。
    """
    if center not in ("median", "mean"):
        raise AssumptionInputError(f"未知 Levene 中心：{center}")
    if len(groups) < 2:
        raise SampleDataError("Levene 至少需要两组")
    z_groups: list[list[float]] = []
    for name, g in groups.items():
        vals = [float(x) for x in g]
        if not vals:
            raise SampleDataError(f"分组 {name} 为空")
        c = statistics.median(vals) if center == "median" else mean_of(vals)
        z_groups.append([abs(x - c) for x in vals])
    n_i = [len(z) for z in z_groups]
    z_bar_i = [mean_of(z) for z in z_groups]
    k = len(z_groups)
    N = sum(n_i)
    if N - k <= 0 or k - 1 <= 0:
        raise SampleDataError("Levene 自由度不足（需 N>k 且 k>=2）")
    z_dot = sum(sum(z) for z in z_groups) / N
    num = sum(n * (zb - z_dot) ** 2 for n, zb in zip(n_i, z_bar_i))
    den = sum(sum((z - zb) ** 2 for z in zg)
              for zg, zb in zip(z_groups, z_bar_i))
    w = ((N - k) / (k - 1)) * (num / den) if den > 0.0 else 0.0
    df1 = k - 1
    df2 = N - k
    return {
        "W": w,
        "p_value": f_sf(w, df1, df2),
        "f_sf_recomputed": f_sf(w, df1, df2),
        "df1": df1,
        "df2": df2,
        "k": k,
        "N": N,
        "center": center,
        "method": "levene_median_brown_forsythe" if center == "median"
                  else "levene_mean",
        "degrees_of_freedom_valid": df1 > 0 and df2 > 0,
    }


def runs_test(values: Sequence[float]) -> dict[str, Any]:
    """Wald-Wolfowitz 游程检验（以中位数分割为 +1/-1 符号）。

    返回游程数 R、期望 E、方差 Var、正态近似 z 与双侧 p。
    方差公式 Var(R)=2*n1*n2*(2*n1*n2-N)/(N^2*(N-1))。
    """
    n = len(values)
    if n < DEFAULT_MIN_RUNS_LENGTH:
        raise SampleDataError("游程检验至少需要 4 个观测")
    med = statistics.median(values)
    signs = [1 if v >= med else -1 for v in values]
    n1 = sum(1 for s in signs if s > 0)
    n2 = sum(1 for s in signs if s < 0)
    if n1 == 0 or n2 == 0:
        raise SampleDataError("游程检验需要两类符号都出现")
    runs = 1 + sum(1 for i in range(1, n) if signs[i] != signs[i - 1])
    N = n1 + n2
    expected = 2.0 * n1 * n2 / N + 1.0
    variance = (2.0 * n1 * n2 * (2.0 * n1 * n2 - N)) / (N * N * (N - 1))
    z = (runs - expected) / math.sqrt(variance) if variance > 0.0 else 0.0
    two_sided_p = 2.0 * normal_sf(abs(z))
    return {
        "runs": runs,
        "expected": expected,
        "variance": variance,
        "z": z,
        "p_value": two_sided_p,
        "n1": n1,
        "n2": n2,
        "N": N,
        "method": "wald_wolfowitz_runs",
    }


def lag1_autocorrelation(xs: Sequence[float]) -> dict[str, Any]:
    """滞后一阶自相关 r1 及其正态近似显著性判据 |r1| <= 1.96/sqrt(n)。"""
    n = len(xs)
    if n < 3:
        raise SampleDataError("自相关至少需要 3 个观测")
    m = mean_of(xs)
    den = sum((x - m) ** 2 for x in xs)
    if den <= 0.0:
        raise SampleDataError("序列方差为 0，无法估计自相关")
    num = sum((xs[i] - m) * (xs[i + 1] - m) for i in range(n - 1))
    r1 = num / den
    bound = 1.96 / math.sqrt(n)
    return {
        "r1": r1,
        "critical_bound": bound,
        "significant": abs(r1) > bound,
        "method": "lag1_autocorrelation",
    }


def durbin_watson(residuals: Sequence[float]) -> float:
    """Durbin-Watson 自相关统计量（理想值约 2）。"""
    if len(residuals) < 3:
        raise SampleDataError("Durbin-Watson 至少需要 3 个残差")
    num = sum((residuals[i] - residuals[i - 1]) ** 2
              for i in range(1, len(residuals)))
    den = sum(r ** 2 for r in residuals)
    if den <= 0.0:
        raise SampleDataError("残差平方和为 0，无法计算 Durbin-Watson")
    return num / den


def holm_correction(pvals: Sequence[float],
                    alpha: float = DEFAULT_ALPHA) -> list[HolmResult]:
    """Holm 逐步下降多重比较校正，按原始顺序返回。"""
    cleaned: list[float] = []
    for p in pvals:
        value = float(p)
        if not (0.0 <= value <= 1.0):
            raise AssumptionInputError(f"p 值越界：{value}")
        cleaned.append(value)
    m = len(cleaned)
    order = sorted(range(m), key=lambda i: cleaned[i])
    adjusted = [0.0] * m
    prev = 0.0
    for rank in range(m):
        i = order[rank]
        value = min(1.0, max((m - rank) * cleaned[i], prev))
        adjusted[i] = value
        prev = value
    rank_of = {idx: rank + 1 for rank, idx in enumerate(order)}
    return [HolmResult(
        raw_p=cleaned[i], rank=rank_of[i], adjusted_p=adjusted[i],
        significant=adjusted[i] < alpha, alpha=alpha,
    ) for i in range(m)]


def required_sample_size(effect_size: float,
                         power: float = DEFAULT_TARGET_POWER,
                         alpha: float = DEFAULT_ALPHA,
                         two_sample: bool = True) -> int:
    """两样本/单样本均数比较每组所需样本量（正态近似，显式标注近似）。"""
    if effect_size == 0.0:
        raise SampleDataError("效应量为 0 时无法估算样本量")
    if not (0.0 < power < 1.0):
        raise SampleDataError(f"功效必须介于 0 与 1：{power}")
    za = normal_ppf(1.0 - alpha / 2.0)
    zb = normal_ppf(power)
    base = (za + zb) ** 2 / (effect_size ** 2)
    return int(math.ceil(2.0 * base if two_sample else base))


# ---------------------------------------------------------------------------
# 6. 输入校验、组摘要、前提矩阵与替代方法闭环
# ---------------------------------------------------------------------------


def _as_float_list(values: Any, where: str) -> list[float]:
    """把输入里的数值序列规范为 float 列表，非法即抛输入错误。"""
    if not isinstance(values, (list, tuple)):
        raise AssumptionInputError(f"{where} 必须是数值数组")
    out: list[float] = []
    for x in values:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise AssumptionInputError(f"{where} 含非数值元素：{x!r}")
        value = float(x)
        if not math.isfinite(value):
            raise AssumptionInputError(f"{where} 含非有限数值：{x!r}")
        out.append(value)
    return out


def load_payload(ctx: Any) -> dict[str, Any]:
    """装载 071_input；selftest 模式强制校验合成标记与字段完整性。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, dict):
        raise AssumptionInputError("071_input 必须是 JSON 对象")
    if ctx.is_selftest:
        if data.get("synthetic") is not True:
            raise AssumptionInputError(
                "自检输入缺少 synthetic=true 标记，疑似被误用为真实数据")
        if data.get("notice") != SELFTEST_NOTICE:
            raise AssumptionInputError("自检输入 notice 与合成材料声明不一致")
    validate_payload(data)
    return data


def validate_payload(data: Mapping[str, Any]) -> None:
    """逐字段校验输入结构，缺项/引用悬空一律抛错（绝不兜底造假数据）。"""
    tests = data.get("tests")
    if not isinstance(tests, list) or not tests:
        raise AssumptionInputError("tests（检验清单）必须是非空数组")
    groups = data.get("groups")
    if not isinstance(groups, dict) or not groups:
        raise AssumptionInputError("groups（各组数值数据）必须是非空对象")
    residuals = data.get("residuals")
    sub_map = data.get("substitution_map")
    if not isinstance(sub_map, list) or not sub_map:
        raise AssumptionInputError("substitution_map（替代映射表）必须是非空数组")

    seen_ids: set[str] = set()
    for index, t in enumerate(tests):
        if not isinstance(t, dict):
            raise AssumptionInputError(f"tests[{index}] 不是对象")
        for key in ("test_id", "method", "data_refs", "measurement_level"):
            if key not in t:
                raise AssumptionInputError(f"tests[{index}] 缺字段 {key}")
        tid = str(t["test_id"])
        if tid in seen_ids:
            raise AssumptionInputError(f"检验 ID 重复：{tid}")
        seen_ids.add(tid)
        refs = t["data_refs"]
        if not isinstance(refs, list) or not refs:
            raise AssumptionInputError(f"tests[{index}].data_refs 必须是非空数组")
        for ref in refs:
            if ref == "residuals":
                if not isinstance(residuals, list):
                    raise AssumptionInputError(
                        f"tests[{index}] 引用 residuals 但未提供该序列")
            elif ref not in groups:
                raise AssumptionInputError(
                    f"tests[{index}] 引用了不存在的分组 {ref!r}")
        level = str(t["measurement_level"])
        if level not in VALID_MEASUREMENT_LEVELS:
            raise AssumptionInputError(f"tests[{index}] 非法测量层级 {level!r}")

    triggers: set[str] = set()
    for index, rule in enumerate(sub_map):
        if not isinstance(rule, dict):
            raise AssumptionInputError(f"substitution_map[{index}] 不是对象")
        for key in SUBSTITUTION_RULE_FIELDS:
            if key not in rule or not str(rule[key]).strip():
                raise AssumptionInputError(
                    f"substitution_map[{index}] 缺字段 {key}")
        triggers.add(str(rule["trigger"]))
    missing_triggers = REQUIRED_TRIGGERS - triggers
    if missing_triggers:
        raise SubstitutionMapError(
            f"替代映射表未覆盖触发前提：{sorted(missing_triggers)}")


def _digest_of(obj: Any) -> str:
    """对可 JSON 序列化对象计算确定性 SHA-256（用于复算校验）。"""
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def describe_group(name: str, xs: Sequence[float]) -> GroupSummary:
    """对一组数据做完整描述统计 + JB/KS + IQR/MAD 离群诊断。"""
    vals = _as_float_list(xs, f"分组 {name}")
    s = sorted(vals)
    q1 = quantile_type7(s, 0.25)
    q3 = quantile_type7(s, 0.75)
    med = statistics.median(vals)
    abs_dev = [abs(x - med) for x in vals]
    mad = statistics.median(abs_dev)
    n, m2, m3, m4 = central_moments(vals)
    g1 = m3 / (m2 ** 1.5) if m2 > 0 else 0.0
    g2 = m4 / (m2 ** 2) if m2 > 0 else 0.0
    jb = (n / 6.0) * (g1 ** 2 + (g2 - 3.0) ** 2 / 4.0) if m2 > 0 else 0.0
    jb_p = chi2_sf(jb, 2.0) if m2 > 0 else 1.0
    try:
        ks = ks_normal_test(vals)
        ks_stat, ks_p = ks["statistic"], ks["p_value"]
    except SampleDataError:
        ks_stat, ks_p = 0.0, 1.0
    try:
        iqr_idx = [i for i, _, _ in iqr_outliers(vals)]
    except SampleDataError:
        iqr_idx = []
    mad_idx = [i for i, _, _ in mad_outliers(vals)] if len(vals) >= 3 else []
    return GroupSummary(
        name=name, n=len(vals), mean=mean_of(vals),
        stdev=stdev_of(vals, ddof=1) if len(vals) >= 2 else 0.0,
        minimum=s[0], q1=q1, median=med, q3=q3, maximum=s[-1],
        iqr=q3 - q1, mad=mad, skewness=g1, kurtosis=g2,
        iqr_outlier_indices=iqr_idx, mad_outlier_indices=mad_idx,
        jb_statistic=jb, jb_p_value=jb_p,
        ks_statistic=ks_stat, ks_p_value=ks_p,
    )


def _verdict_from_p(p: float | None, alpha: float) -> str:
    """由 p 值与显著性水平给出三值结论之一。"""
    if p is None or not math.isfinite(p):
        return "insufficient_evidence"
    return "satisfied" if p >= alpha else "violated"


def _insufficient(check_method: str, detail: str,
                  criterion: str = "无法计算（数据不足）") -> PremiseCheck:
    """构造一个 insufficient_evidence 的前提结论。"""
    return PremiseCheck(
        assumption="", check_method=check_method, statistic=None,
        p_value=None, criterion=criterion,
        conclusion="insufficient_evidence", detail=detail,
    )


def _primary_series(test: Mapping[str, Any], data: Mapping[str, Any]
                    ) -> list[float]:
    """取该检验用于正态性/独立性/离群诊断的主序列。

    配对检验（paired_t / wilcoxon 等且恰好引用两组）用逐对差值；
    其余情形把所有引用分组按顺序拼接；引用 residuals 时直接取残差。
    """
    refs = [str(r) for r in test["data_refs"]]
    method = str(test["method"])
    if len(refs) == 2 and method in ("paired_t", "wilcoxon_signed_rank",
                                     "mcnemar_exact"):
        a = _as_float_list(data["groups"][refs[0]], refs[0])
        b = _as_float_list(data["groups"][refs[1]], refs[1])
        if len(a) != len(b):
            raise AssumptionInputError("配对检验两组长度不一致")
        return [x - y for x, y in zip(a, b)]
    out: list[float] = []
    for ref in refs:
        if ref == "residuals":
            out.extend(_as_float_list(data["residuals"], "residuals"))
        else:
            out.extend(_as_float_list(data["groups"][ref], ref))
    return out


def _groups_for(test: Mapping[str, Any], data: Mapping[str, Any]
                ) -> dict[str, list[float]]:
    """取该检验用于方差齐性检验的分组（排除 residuals 引用）。"""
    refs = [str(r) for r in test["data_refs"]]
    out: dict[str, list[float]] = {}
    for ref in refs:
        if ref == "residuals":
            continue
        out[ref] = _as_float_list(data["groups"][ref], ref)
    return out


def _normality_premise(test: Mapping[str, Any], data: Mapping[str, Any],
                       alpha: float) -> PremiseCheck:
    """正态性前提：主序列 Jarque-Bera（KS 近似作交叉印证）。"""
    try:
        series = _primary_series(test, data)
        jb = jarque_bera(series)
        p = jb["p_value"]
        try:
            ks = ks_normal_test(series)
            ks_detail = f"；KS 近似 D={ks['statistic']:.4f}, p≈{ks['p_value']:.4f}"
        except SampleDataError:
            ks_detail = "；KS 近似因数据不足跳过"
        return PremiseCheck(
            assumption="normality",
            check_method="jarque_bera(+ks_asymptotic_approx)",
            statistic=jb["statistic"], p_value=p,
            criterion=f"Jarque-Bera p >= alpha({alpha})",
            conclusion=_verdict_from_p(p, alpha),
            detail=(f"偏度={jb['skewness']:.4f}, 峰度={jb['kurtosis']:.4f}, "
                    f"JB={jb['statistic']:.4f}, 卡方 df=2 上尾 p={p:.4g}"
                    + ks_detail),
        )
    except (SampleDataError, AssumptionInputError) as exc:
        item = _insufficient("jarque_bera", f"正态性无法判定：{exc}")
        item.assumption = "normality"
        return item


def _homogeneity_premise(test: Mapping[str, Any], data: Mapping[str, Any],
                         alpha: float, cache: dict[str, Any]) -> PremiseCheck:
    """方差齐性前提：>=2 组用 Levene(Brown-Forsythe)，F 分布 SF 求 p。"""
    groups = _groups_for(test, data)
    if len(groups) < 2:
        return PremiseCheck(
            assumption="variance_homogeneity",
            check_method="not_applicable_single_group",
            statistic=0.0, p_value=None,
            criterion="单组/配对检验不依赖组间方差齐性（空满足）",
            conclusion="satisfied",
            detail="该检验仅涉及一组数据，方差齐性前提不构成约束，记为空满足。",
        )
    try:
        res = levene_test(groups, center="median")
        res_mean = levene_test(groups, center="mean")
        by_test = cache.setdefault("levene_by_test", {})
        by_test[str(test["test_id"])] = {"median": res, "mean": res_mean}
        cache["levene"] = res
        cache["levene_mean"] = res_mean
        p = res["p_value"]
        return PremiseCheck(
            assumption="variance_homogeneity",
            check_method="levene_median_brown_forsythe",
            statistic=res["W"], p_value=p,
            criterion=f"Levene W 的 F(df1={res['df1']},df2={res['df2']}) 上尾 p >= alpha({alpha})",
            conclusion=_verdict_from_p(p, alpha),
            detail=(f"Brown-Forsythe W={res['W']:.4f}, p={p:.4g}, "
                    f"df1={res['df1']}, df2={res['df2']}; "
                    f"均值中心 W={cache['levene_mean']['W']:.4f}（对照）"),
        )
    except SampleDataError as exc:
        item = _insufficient("levene_median", f"方差齐性无法判定：{exc}")
        item.assumption = "variance_homogeneity"
        return item


def _independence_premise(test: Mapping[str, Any], data: Mapping[str, Any],
                          alpha: float, cache: dict[str, Any]) -> PremiseCheck:
    """独立性前提：游程检验（主）+ 滞后一阶自相关（辅）。"""
    try:
        series = _primary_series(test, data)
        runs = runs_test(series)
        cache["runs"] = runs
        lag = lag1_autocorrelation(series)
        cache["lag1"] = lag
        p = runs["p_value"]
        return PremiseCheck(
            assumption="independence",
            check_method="wald_wolfowitz_runs(+lag1_autocorr)",
            statistic=runs["z"], p_value=p,
            criterion=f"游程正态近似双侧 p >= alpha({alpha})",
            conclusion=_verdict_from_p(p, alpha),
            detail=(f"游程 R={runs['runs']}(期望{runs['expected']:.2f},"
                    f"方差{runs['variance']:.3f}) z={runs['z']:.3f} p={p:.4g}; "
                    f"滞后一阶自相关 r1={lag['r1']:.4f} "
                    f"(临界 {lag['critical_bound']:.4f})"),
        )
    except (SampleDataError, AssumptionInputError) as exc:
        item = _insufficient("wald_wolfowitz_runs", f"独立性无法判定：{exc}")
        item.assumption = "independence"
        return item


def _sample_size_premise(test: Mapping[str, Any], data: Mapping[str, Any],
                         sample_check: dict[str, Any]) -> PremiseCheck:
    """样本量/自由度前提：实际每组样本量 vs 目标功效所需样本量。"""
    if sample_check.get("available") is not True:
        item = _insufficient(
            "power_based_sample_size",
            "缺少 sample_sizes / cohen_d，无法估算所需样本量")
        item.assumption = "sample_size"
        return item
    required = int(sample_check["required_per_group"])
    per_min = int(sample_check["per_group_min"])
    adequate = bool(sample_check["adequate"])
    return PremiseCheck(
        assumption="sample_size",
        check_method="power_based_required_n(normal_approx)",
        statistic=float(per_min), p_value=None,
        criterion=f"每组最少样本量 per_group_min >= required_per_group({required})",
        conclusion="satisfied" if adequate else "violated",
        detail=(f"实际每组最少 {per_min}，达到 power={sample_check['target_power']} "
                f"所需每组 {required}（正态近似）；残差自由度 "
                f"df={sample_check['df_residual']} "
                f"{'为正' if sample_check['df_valid'] else '非正，需警惕'}"),
    )


def _measurement_premise(test: Mapping[str, Any]) -> PremiseCheck:
    """测量层级前提：实际层级是否达到方法要求的最小层级。"""
    actual = str(test["measurement_level"])
    method = str(test["method"])
    required = MIN_REQUIRED_LEVEL.get(method, DEFAULT_MIN_LEVEL)
    diff = LEVEL_ORDER[actual] - LEVEL_ORDER[required]
    return PremiseCheck(
        assumption="measurement_level",
        check_method="ordinal_level_comparison",
        statistic=float(diff), p_value=None,
        criterion=f"actual_level({actual}) >= required_level({required})",
        conclusion="satisfied" if diff >= 0 else "violated",
        detail=(f"方法 {method} 要求最小层级 {required}，"
                f"输入声明 {actual}，层级差 {diff}"),
    )


def _overall_of(premises: Sequence[PremiseCheck]) -> str:
    """任一 violated 则整体 violated；否则任一 insufficient 则 insufficient。"""
    verdicts = [p.conclusion for p in premises]
    if "violated" in verdicts:
        return "violated"
    if "insufficient_evidence" in verdicts:
        return "insufficient_evidence"
    return "satisfied"


def _find_rule(sub_map: Sequence[Mapping[str, Any]], method: str,
               trigger: str) -> Mapping[str, Any] | None:
    """先按 (method, trigger) 精确匹配，再按 ('*', trigger) 通配匹配。"""
    for rule in sub_map:
        if str(rule["original_method"]) == method and str(rule["trigger"]) == trigger:
            return rule
    for rule in sub_map:
        if str(rule["original_method"]) == "*" and str(rule["trigger"]) == trigger:
            return rule
    return None


def build_substitutions(matrix: Sequence[TestAssumptionProfile],
                        sub_map: Sequence[Mapping[str, Any]]
                        ) -> list[AlternativeMethod]:
    """对每个 violated 前提生成替代方法闭环记录（可复算）。"""
    out: list[AlternativeMethod] = []
    for prof in matrix:
        for pc in prof.premises:
            if pc.conclusion != "violated":
                continue
            rule = _find_rule(sub_map, prof.method, pc.assumption)
            alternative = str(rule["alternative"]) if rule else ""
            reason = str(rule["reason"]) if rule else ""
            closed = bool(alternative and reason)
            applied = closed and prof.adopted_method == alternative
            result_method = prof.adopted_method if applied else prof.method
            if applied:
                detail = (f"070 结果已改用 {alternative}（adopted_method 与建议一致），"
                          f"前提 {pc.assumption} 被违反后的替代方法闭环已生效。")
            elif closed:
                detail = (f"给出替代建议 {alternative} 与理由；070 结果当前方法 "
                          f"{prof.adopted_method or prof.method} 尚未改用，"
                          f"仅记录建议，待研究者确认。")
            else:
                detail = "替代映射表无对应规则，闭环未完成（验收将判不合格）。"
            out.append(AlternativeMethod(
                test_id=prof.test_id,
                trigger_assumption=pc.assumption,
                original_method=prof.method,
                alternative=alternative,
                reason=reason,
                closed=closed,
                applied=applied,
                result_method=result_method,
                detail=detail,
            ))
    return out


def build_report(data: Mapping[str, Any], *, alpha: float | None = None,
                 target_power: float | None = None,
                 upstream_available: bool = False,
                 provenance: Mapping[str, Any] | None = None,
                 data_origin: str | None = None) -> AssumptionReport:
    """执行全部诊断、构造前提矩阵与替代闭环，返回整体报告。"""
    validate_payload(data)
    a = DEFAULT_ALPHA if alpha is None else float(alpha)
    power = DEFAULT_TARGET_POWER if target_power is None else float(target_power)
    if not (0.0 < a < 1.0):
        raise AssumptionInputError(f"alpha 越界：{a}")
    if not (0.0 < power < 1.0):
        raise AssumptionInputError(f"target_power 越界：{power}")

    # (1) 组摘要与全局诊断缓存
    group_summaries: dict[str, dict[str, Any]] = {}
    for name, vals in data["groups"].items():
        group_summaries[str(name)] = describe_group(str(name), vals).to_dict()
    diagnostics: list[dict[str, Any]] = []
    for name, summary in group_summaries.items():
        diagnostics.append({
            "category": "group_summary", "name": name,
            "method": "descriptive", "statistic": summary["n"],
            "p_value": None, "note": f"n={summary['n']}, mean={summary['mean']:.4g}",
        })
        diagnostics.append({
            "category": "normality", "name": name, "method": "jarque_bera",
            "statistic": summary["jb_statistic"], "p_value": summary["jb_p_value"],
            "note": "卡方 df=2 上尾 p",
        })
        diagnostics.append({
            "category": "normality", "name": name,
            "method": "kolmogorov_asymptotic_series",
            "statistic": summary["ks_statistic"], "p_value": summary["ks_p_value"],
            "note": KS_APPROXIMATION_NOTE,
        })
        diagnostics.append({
            "category": "outlier", "name": name, "method": "iqr_rule",
            "statistic": float(len(summary["iqr_outlier_indices"])),
            "p_value": None, "note": "Tukey 1.5*IQR 规则",
        })
        diagnostics.append({
            "category": "outlier", "name": name, "method": "mad_rule",
            "statistic": float(len(summary["mad_outlier_indices"])),
            "p_value": None, "note": "MAD 修正 z 分数规则",
        })

    # (2) 全局样本量/自由度校验
    sizes = data.get("sample_sizes")
    eff = data.get("cohen_d")
    sample_check: dict[str, Any] = {"available": False}
    if isinstance(sizes, dict) and sizes and isinstance(eff, (int, float)) \
            and not isinstance(eff, bool):
        size_vals = {str(k): int(v) for k, v in sizes.items()}
        required = required_sample_size(float(eff), power=power, alpha=a,
                                        two_sample=True)
        per_min = min(size_vals.values())
        total = sum(size_vals.values())
        df_residual = total - len(size_vals)
        sample_check = {
            "available": True,
            "sizes": size_vals,
            "achieved_n_total": total,
            "per_group_min": per_min,
            "effect_size": float(eff),
            "required_per_group": required,
            "target_power": power,
            "adequate": per_min >= required,
            "df_residual": df_residual,
            "df_valid": df_residual > 0,
            "method": "normal_approximation",
            "approximation_note": "两样本均数比较样本量为正态近似估计",
        }
        diagnostics.append({
            "category": "sample_size", "name": "all_groups",
            "method": "power_based_required_n", "statistic": float(required),
            "p_value": None, "note": f"每组所需 {required}，实际最少 {per_min}",
        })

    # (3) 残差级独立性诊断（对 residuals 单独做，用于交叉印证）
    residuals = data.get("residuals")
    independence_check: dict[str, Any] = {"available": False}
    if isinstance(residuals, list) and len(residuals) >= DEFAULT_MIN_RUNS_LENGTH:
        rv = _as_float_list(residuals, "residuals")
        independence_check = {"available": True, "n": len(rv)}
        try:
            independence_check["runs"] = runs_test(rv)
        except SampleDataError as exc:
            independence_check["runs_error"] = str(exc)
        try:
            independence_check["lag1"] = lag1_autocorrelation(rv)
        except SampleDataError as exc:
            independence_check["lag1_error"] = str(exc)
        try:
            independence_check["durbin_watson"] = durbin_watson(rv)
        except SampleDataError as exc:
            independence_check["durbin_watson_error"] = str(exc)
        diagnostics.append({
            "category": "independence", "name": "residuals",
            "method": "wald_wolfowitz_runs",
            "statistic": independence_check.get("runs", {}).get("z"),
            "p_value": independence_check.get("runs", {}).get("p_value"),
            "note": "残差中位数符号游程检验",
        })

    # (4) 逐检验构造前提矩阵
    cache: dict[str, Any] = {}
    matrix: list[TestAssumptionProfile] = []
    for t in data["tests"]:
        prof = TestAssumptionProfile(
            test_id=str(t["test_id"]),
            method=str(t["method"]),
            data_refs=[str(r) for r in t["data_refs"]],
            measurement_level=str(t["measurement_level"]),
            adopted_method=str(t.get("adopted_method", "")),
        )
        prof.premises = [
            _normality_premise(t, data, a),
            _homogeneity_premise(t, data, a, cache),
            _independence_premise(t, data, a, cache),
            _sample_size_premise(t, data, sample_check),
            _measurement_premise(t),
        ]
        keys = [p.assumption for p in prof.premises]
        if sorted(keys) != sorted(PREMISE_KEYS):
            raise PremiseMatrixError(
                f"检验 {prof.test_id} 前提缺项：{sorted(keys)}")
        for p in prof.premises:
            if p.conclusion not in CONCLUSIONS:
                raise PremiseMatrixError(
                    f"检验 {prof.test_id} 前提 {p.assumption} 结论越界：{p.conclusion}")
        prof.overall = _overall_of(prof.premises)
        matrix.append(prof)

    # (5) 方差齐性 / 独立性汇总（供验收复算）
    homogeneity_check: dict[str, Any] = {}
    if "levene" in cache:
        homogeneity_check = {
            "available": True,
            "levene_median": cache["levene"],
            "levene_mean": cache["levene_mean"],
            "levene_by_test": {
                tid: {"levene_median": pair["median"],
                      "levene_mean": pair["mean"]}
                for tid, pair in cache.get("levene_by_test", {}).items()
            },
        }
        diagnostics.append({
            "category": "homogeneity", "name": "all_groups",
            "method": "levene_median_brown_forsythe",
            "statistic": cache["levene"]["W"],
            "p_value": cache["levene"]["p_value"],
            "note": "F 分布 SF 求 p，含 df1/df2 自由度校验",
        })
        diagnostics.append({
            "category": "homogeneity", "name": "all_groups",
            "method": "levene_mean",
            "statistic": cache["levene_mean"]["W"],
            "p_value": cache["levene_mean"]["p_value"],
            "note": "均值中心对照",
        })
    if "runs" in cache:
        diagnostics.append({
            "category": "independence", "name": "primary_series",
            "method": "wald_wolfowitz_runs",
            "statistic": cache["runs"]["z"], "p_value": cache["runs"]["p_value"],
            "note": "前提矩阵所用主序列游程检验",
        })
    if "lag1" in cache:
        diagnostics.append({
            "category": "independence", "name": "primary_series",
            "method": "lag1_autocorrelation",
            "statistic": cache["lag1"]["r1"], "p_value": None,
            "note": f"临界界 {cache['lag1']['critical_bound']:.4f}",
        })

    # (6) Holm 多重比较
    raw_p = data.get("reported_pvalues")
    multiple_comparison: list[dict[str, Any]] = []
    if isinstance(raw_p, list) and raw_p:
        holm = holm_correction([float(p) for p in raw_p], alpha=a)
        multiple_comparison = [h.to_dict() for h in holm]
        diagnostics.append({
            "category": "multiple_comparison", "name": "reported_pvalues",
            "method": "holm", "statistic": float(len(holm)), "p_value": None,
            "note": "逐步下降 Holm 校正",
        })

    # (7) 替代方法闭环
    sub_map = [dict(r) for r in data["substitution_map"]]
    substitutions = build_substitutions(matrix, sub_map)

    origin = data_origin or (DATA_ORIGIN_SYNTHETIC if data.get("synthetic")
                             else DATA_ORIGIN_RESEARCHER)
    return AssumptionReport(
        step=STEP_NUM, slug=SLUG, alpha=a, target_power=power,
        conclusion_levels=list(CONCLUSIONS),
        premise_keys=list(PREMISE_KEYS),
        acceptance_criteria=spec_of(STEP_NUM).acceptance,
        assumption_matrix=matrix,
        substitutions=substitutions,
        substitution_map=sub_map,
        substitution_map_sha256=_digest_of(sub_map),
        group_summaries=group_summaries,
        diagnostics=diagnostics,
        multiple_comparison=multiple_comparison,
        sample_size_check=sample_check,
        homogeneity_check=homogeneity_check,
        independence_check=independence_check,
        ks_approximation_note=KS_APPROXIMATION_NOTE,
        data_origin=origin,
        notice=str(data.get("notice", SELFTEST_NOTICE)),
        upstream_070_available=bool(upstream_available),
        data_provenance=dict(provenance or {}),
    )


# ---------------------------------------------------------------------------
# 7. 多格式渲染（JSON 主产物 / CSV / JSONL / Markdown / 前提矩阵 / 替代表）
# ---------------------------------------------------------------------------


MATRIX_CSV_FIELDS = (
    "test_id", "method", "assumption", "premise_label", "check_method",
    "statistic", "p_value", "criterion", "conclusion", "detail",
)
SUBSTITUTION_CSV_FIELDS = (
    "test_id", "trigger_assumption", "original_method", "alternative",
    "reason", "closed", "applied", "result_method", "detail",
)


def render_premise_matrix_csv(report: AssumptionReport) -> str:
    """前提矩阵 CSV：一行 = 一条检验 × 一类前提。"""
    buf = _stdlib_io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(list(MATRIX_CSV_FIELDS))
    for prof in report.assumption_matrix:
        for pc in prof.premises:
            writer.writerow([
                prof.test_id, prof.method, pc.assumption,
                PREMISE_LABELS.get(pc.assumption, pc.assumption),
                pc.check_method,
                "" if pc.statistic is None else f"{pc.statistic:.10g}",
                "" if pc.p_value is None else f"{pc.p_value:.10g}",
                pc.criterion, pc.conclusion, pc.detail,
            ])
    return buf.getvalue()


def render_premise_matrix_json(report: AssumptionReport) -> dict[str, Any]:
    """结构化前提矩阵：行=检验，列=五类前提，单元格=结论。"""
    rows = []
    for prof in report.assumption_matrix:
        cells = {}
        for key in PREMISE_KEYS:
            pc = prof.premise(key)
            cells[key] = ({"conclusion": pc.conclusion,
                           "check_method": pc.check_method,
                           "statistic": pc.statistic,
                           "p_value": pc.p_value,
                           "criterion": pc.criterion} if pc else None)
        rows.append({
            "test_id": prof.test_id,
            "method": prof.method,
            "overall": prof.overall,
            "cells": cells,
        })
    return {
        "premise_keys": list(PREMISE_KEYS),
        "conclusion_levels": list(CONCLUSIONS),
        "matrix": rows,
        "rows": len(rows),
        "columns": len(PREMISE_KEYS),
    }


def render_substitutions_csv(report: AssumptionReport) -> str:
    """替代方法表 CSV：一行 = 一个被违反前提的替代闭环记录。"""
    buf = _stdlib_io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(list(SUBSTITUTION_CSV_FIELDS))
    for s in report.substitutions:
        writer.writerow([
            s.test_id, s.trigger_assumption, s.original_method,
            s.alternative, s.reason, int(s.closed), int(s.applied),
            s.result_method, s.detail,
        ])
    return buf.getvalue()


def render_substitutions_jsonl(report: AssumptionReport) -> str:
    """替代方法表 JSONL：每条一行，可被标准 JSON 解析器逐行读回。"""
    lines = [json.dumps(s.to_dict(), ensure_ascii=False, sort_keys=True)
             for s in report.substitutions]
    return "\n".join(lines) + ("\n" if lines else "")


def render_diagnostics_jsonl(report: AssumptionReport) -> str:
    """诊断明细 JSONL：一条诊断一行。"""
    lines = [json.dumps(d, ensure_ascii=False, sort_keys=True)
             for d in report.diagnostics]
    return "\n".join(lines) + ("\n" if lines else "")


def _f(value: float | None, digits: int = 4) -> str:
    """格式化数值，None 显示为 '-'。"""
    if value is None:
        return "-"
    return f"{value:.{digits}g}"


def render_markdown(report: AssumptionReport) -> str:
    """完整 Markdown 报告：前提矩阵、替代表、诊断、适用边界、验收口径。"""
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} {SLUG} · 统计前提检查报告",
        "",
        "> 本报告由程序对输入数据做真实数值检验生成；结论字符串仅描述"
        "前提是否满足，不构成研究结论。",
        "",
        f"- 显著性水平 alpha = {report.alpha}",
        f"- 目标功效 target_power = {report.target_power}",
        f"- 数据来源 data_origin = {report.data_origin}",
        f"- 合成自检声明 notice = {report.notice}",
        f"- 上游 070 产物可用 = {report.upstream_070_available}",
        f"- 验收标准（来自 steps_data.py）：{report.acceptance_criteria}",
        "",
        "## 1. 前提矩阵（每条检验 × 五类前提逐条给出结论）",
        "",
        io.markdown_table(
            ["检验 ID", "方法", "前提", "检查方法", "统计量", "p", "判据", "结论"],
            [[prof.test_id, prof.method,
              PREMISE_LABELS.get(p.assumption, p.assumption),
              p.check_method, _f(p.statistic), _f(p.p_value),
              p.criterion, p.conclusion]
             for prof in report.assumption_matrix for p in prof.premises],
        ),
        "",
        "## 2. 各检验整体结论",
        "",
        io.markdown_table(
            ["检验 ID", "原方法", "070 采用方法", "整体前提结论"],
            [[prof.test_id, prof.method, prof.adopted_method or "-", prof.overall]
             for prof in report.assumption_matrix],
        ),
        "",
        "## 3. 替代方法表（前提 violated 时的建议与闭环）",
        "",
    ]
    if report.substitutions:
        lines.append(io.markdown_table(
            ["检验 ID", "触发前提", "原方法", "替代方法", "理由",
             "闭环", "已在结果改用", "结果方法"],
            [[s.test_id, s.trigger_assumption, s.original_method,
              s.alternative or "（缺）", s.reason or "（缺）",
              "是" if s.closed else "否", "是" if s.applied else "否",
              s.result_method]
             for s in report.substitutions],
        ))
        applied = sum(1 for s in report.substitutions if s.applied)
        lines.extend([
            "",
            f"替代闭环统计：共 {len(report.substitutions)} 条，"
            f"其中已在 070 结果改用替代方法 {applied} 条，"
            f"仅给出建议待确认 {len(report.substitutions) - applied} 条。",
            "",
        ])
    else:
        lines.append("本次没有前提被判为 violated，未触发替代方法建议。\n")
    lines.extend([
        "## 4. 替代映射表（输入提供，可复算）",
        "",
        io.markdown_table(
            ["规则", "适用方法", "触发前提", "替代方法", "理由"],
            [[str(r.get("id", "")), str(r.get("original_method", "")),
              str(r.get("trigger", "")), str(r.get("alternative", "")),
              str(r.get("reason", ""))]
             for r in report.substitution_map],
        ),
        f"- 映射表 SHA-256：`{report.substitution_map_sha256}`",
        "",
        "## 5. 各组描述统计与诊断",
        "",
        io.markdown_table(
            ["组", "n", "均值", "标准差", "偏度", "峰度",
             "JB", "JB p", "KS D", "KS p(近似)",
             "IQR 离群数", "MAD 离群数"],
            [[name, g["n"], _f(g["mean"]), _f(g["stdev"]),
              _f(g["skewness"]), _f(g["kurtosis"]),
              _f(g["jb_statistic"]), _f(g["jb_p_value"]),
              _f(g["ks_statistic"]), _f(g["ks_p_value"]),
              len(g["iqr_outlier_indices"]), len(g["mad_outlier_indices"])]
             for name, g in sorted(report.group_summaries.items())],
        ),
        "",
        "## 6. 样本量与自由度校验",
        "",
    ])
    ss = report.sample_size_check
    if ss.get("available"):
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["总样本量", ss["achieved_n_total"]],
             ["每组最少", ss["per_group_min"]],
             ["效应量", ss["effect_size"]],
             ["所需每组", ss["required_per_group"]],
             ["目标功效", ss["target_power"]],
             ["充分", "是" if ss["adequate"] else "否"],
             ["残差自由度", ss["df_residual"]],
             ["自由度为正", "是" if ss["df_valid"] else "否"],
             ["口径", ss["approximation_note"]]],
        ))
    else:
        lines.append("未提供样本量/效应量，样本量前提按 insufficient_evidence 处理。")
    lines.append("")
    lines.extend([
        "## 7. 方差齐性 / 独立性汇总",
        "",
    ])
    hc = report.homogeneity_check
    if hc.get("available"):
        lev = hc["levene_median"]
        lines.append(io.markdown_table(
            ["检验", "W", "p(F 上尾)", "df1", "df2", "中心"],
            [["Levene(Brown-Forsythe)", _f(lev["W"]), _f(lev["p_value"]),
              lev["df1"], lev["df2"], "median"],
             ["Levene(均值中心对照)", _f(hc["levene_mean"]["W"]),
              _f(hc["levene_mean"]["p_value"]),
              hc["levene_mean"]["df1"], hc["levene_mean"]["df2"], "mean"]],
        ))
    else:
        lines.append("未执行方差齐性检验（无多分组检验）。")
    lines.append("")
    ic = report.independence_check
    if ic.get("available") and "runs" in ic:
        runs = ic["runs"]
        lines.append(io.markdown_table(
            ["检验", "统计量", "p", "说明"],
            [["游程检验 z", _f(runs["z"]), _f(runs["p_value"]),
              f"R={runs['runs']}, 期望={runs['expected']:.3f}, "
              f"方差={runs['variance']:.3f}"]],
        ))
    lines.append("")
    lines.extend([
        "## 8. 多重比较校正（Holm）",
        "",
    ])
    if report.multiple_comparison:
        lines.append(io.markdown_table(
            ["原始 p", "秩", "校正 p", "alpha", "显著"],
            [[_f(m["raw_p"]), m["rank"], _f(m["adjusted_p"]),
              _f(m["alpha"]), "是" if m["significant"] else "否"]
             for m in report.multiple_comparison],
        ))
    else:
        lines.append("未提供 p 值列表，跳过多重比较校正。")
    lines.append("")
    lines.extend([
        "## 9. 近似方法标注与适用边界",
        "",
        report.ks_approximation_note,
        "",
        "- Jarque-Bera 的 p 值为卡方 df=2 的渐近分布；小样本下应结合精确/"
        "置换检验复核。",
        "- 游程检验 p 值为正态近似（含中位数分割符号）。",
        "- 样本量估算为正态近似，仅作 planning 口径参考。",
        "",
        "## 10. 验收口径与数据血缘",
        "",
        "- 每条检验的五类前提均逐条给出检查结论；任一 violated 前提"
        "均在替代方法表中给出建议、理由与是否改用的闭环记录。",
        f"- 数据血缘：{json.dumps(report.data_provenance, ensure_ascii=False)}",
        f"- 结论取值集合：{list(report.conclusion_levels)}",
        "",
    ])
    return "\n".join(lines)


def build_verification(report: AssumptionReport,
                       selftest_results: Sequence[Mapping[str, Any]],
                       artifact_hashes: Mapping[str, str]) -> dict[str, Any]:
    """核验记录：自测摘要、闭环统计、映射表复算哈希、产物 SHA-256。"""
    violated = [p for prof in report.assumption_matrix for p in prof.premises
                if p.conclusion == "violated"]
    closed = sum(1 for s in report.substitutions if s.closed)
    applied = sum(1 for s in report.substitutions if s.applied)
    return {
        "step": STEP_NUM,
        "self_test_total": len(selftest_results),
        "self_test_passed": sum(1 for c in selftest_results if c["passed"]),
        "n_tests": len(report.assumption_matrix),
        "n_premise_cells": sum(len(p.premises) for p in report.assumption_matrix),
        "n_violated_premises": len(violated),
        "n_substitutions": len(report.substitutions),
        "n_substitutions_closed": closed,
        "n_substitutions_applied": applied,
        "substitution_loop_complete": closed == len(report.substitutions)
                                      and len(report.substitutions) == len(violated),
        "substitution_map_sha256": report.substitution_map_sha256,
        "artifact_sha256": dict(artifact_hashes),
        "acceptance_criteria": report.acceptance_criteria,
    }


# ---------------------------------------------------------------------------
# 8. 内嵌确定性自测（>=40 用例，含已知参考值 / 往返 / 渲染结构）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；tolerance>0 时对数值做近似比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSON))

    # ---- log-gamma / 正态 CDF-SF-PDF-PPF 已知参考值 ----
    cases.append(_case("log_gamma_5", log_gamma(5.0),
                       3.1780538303479458, tolerance=1e-9))
    cases.append(_case("log_gamma_half", log_gamma(0.5),
                       0.5723649429247001, tolerance=1e-9))
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96),
                       0.9750021048517795, tolerance=1e-12))
    cases.append(_case("normal_cdf_0", normal_cdf(0.0), 0.5, tolerance=1e-15))
    cases.append(_case("normal_sf_1_96", normal_sf(1.96),
                       0.0249978951482205, tolerance=1e-12))
    cases.append(_case("normal_pdf_0", normal_pdf(0.0),
                       0.3989422804014327, tolerance=1e-12))
    cases.append(_case("normal_cdf_sf_sum", normal_cdf(0.7) + normal_sf(0.7),
                       1.0, tolerance=1e-12))
    cases.append(_case("normal_ppf_975", normal_ppf(0.975),
                       1.959963984540054, tolerance=1e-9))
    cases.append(_case("normal_ppf_median", normal_ppf(0.5), 0.0, tolerance=1e-12))
    cases.append(_case("normal_ppf_roundtrip",
                       normal_cdf(normal_ppf(0.31)), 0.31, tolerance=1e-12))

    # ---- 卡方 CDF/SF/PPF ----
    cases.append(_case("chi2_sf_3_841_df1", chi2_sf(3.841458820694124, 1.0),
                       0.05, tolerance=1e-6))
    cases.append(_case("chi2_sf_5_991_df2", chi2_sf(5.991464547107979, 2.0),
                       0.05, tolerance=1e-6))
    cases.append(_case("chi2_cdf_zero", chi2_cdf(0.0, 3.0), 0.0))
    cases.append(_case("chi2_cdf_sf_sum",
                       chi2_cdf(2.3, 4.0) + chi2_sf(2.3, 4.0),
                       1.0, tolerance=1e-10))
    cases.append(_case("chi2_ppf_95_df1", chi2_ppf(0.95, 1.0),
                       3.841458820694124, tolerance=1e-4))
    cases.append(_case("chi2_ppf_roundtrip",
                       chi2_cdf(chi2_ppf(0.9, 3.0), 3.0), 0.9, tolerance=1e-8))

    # ---- 不完全 beta（旧失败用例根因：lbeta 符号） ----
    cases.append(_case("incbeta_1_1_half", incbeta(1.0, 1.0, 0.5),
                       0.5, tolerance=1e-12))
    cases.append(_case("incbeta_2_2_half", incbeta(2.0, 2.0, 0.5),
                       0.5, tolerance=1e-12))
    cases.append(_case("incbeta_a_1_5_b_1", incbeta(1.5, 1.0, 0.25),
                       0.125, tolerance=1e-10))
    cases.append(_case("incbeta_symmetry",
                       incbeta(2.3, 3.7, 0.31) + incbeta(3.7, 2.3, 0.69),
                       1.0, tolerance=1e-10))
    cases.append(_case("incbeta_bounds", (incbeta(2.0, 3.0, 0.0),
                                          incbeta(2.0, 3.0, 1.0)), (0.0, 1.0)))

    # ---- F 分布 CDF/SF/PPF ----
    cases.append(_case("f_sf_1_1_1", f_sf(1.0, 1.0, 1.0), 0.5, tolerance=1e-10))
    cases.append(_case("f_sf_3_2_2", f_sf(3.0, 2.0, 2.0), 0.25, tolerance=1e-10))
    cases.append(_case("f_cdf_3_2_2", f_cdf(3.0, 2.0, 2.0), 0.75, tolerance=1e-10))
    cases.append(_case("f_sf_analytic_2_3", f_sf(9.552235, 2.0, 3.0),
                       0.05, tolerance=1e-4))
    cases.append(_case("f_sf_matches_closed_form",
                       f_sf(4.0, 2.0, 3.0), (3.0 / (3.0 + 8.0)) ** 1.5,
                       tolerance=1e-10))
    cases.append(_case("f_cdf_sf_sum", f_cdf(2.0, 3.0, 5.0) + f_sf(2.0, 3.0, 5.0),
                       1.0, tolerance=1e-10))
    cases.append(_case("f_ppf_roundtrip",
                       f_cdf(f_ppf(0.95, 3.0, 8.0), 3.0, 8.0), 0.95,
                       tolerance=1e-8))

    # ---- t 分布 CDF/SF/PPF ----
    cases.append(_case("t_cdf_1_df1_cauchy", t_cdf(1.0, 1.0), 0.75, tolerance=1e-10))
    cases.append(_case("t_sf_1_df1_cauchy", t_sf(1.0, 1.0), 0.25, tolerance=1e-10))
    cases.append(_case("t_cdf_zero", t_cdf(0.0, 5.0), 0.5, tolerance=1e-10))
    cases.append(_case("t_cdf_symmetry", t_cdf(-1.3, 7.0) + t_cdf(1.3, 7.0),
                       1.0, tolerance=1e-10))
    cases.append(_case("t_ppf_975_df10", t_ppf(0.975, 10.0),
                       2.2281388519649385, tolerance=1e-4))
    cases.append(_case("t_ppf_roundtrip",
                       t_cdf(t_ppf(0.9, 6.0), 6.0), 0.9, tolerance=1e-8))

    # ---- 矩估计 / Jarque-Bera（真实偏度峰度） ----
    cases.append(_case("skewness_symmetric", skewness_of([-1.0, 0.0, 1.0]),
                       0.0, tolerance=1e-15))
    cases.append(_case("kurtosis_symmetric", kurtosis_of([-1.0, 0.0, 1.0]),
                       1.5, tolerance=1e-15))
    jb = jarque_bera([-1.0, 0.0, 1.0])
    cases.append(_case("jarque_bera_stat", jb["statistic"], 0.28125, tolerance=1e-12))
    cases.append(_case("jarque_bera_p_range", 0.0 < jb["p_value"] < 1.0, True))
    cases.append(_case("jarque_bera_p_is_chi2_sf",
                       jb["p_value"], chi2_sf(jb["statistic"], 2.0), tolerance=1e-15))

    # ---- KS 渐近级数（近似方法标注） ----
    cases.append(_case("kolmogorov_q_1", kolmogorov_q(1.0),
                       0.27, tolerance=1e-4))
    cases.append(_case("kolmogorov_q_0", kolmogorov_q(0.0), 1.0))
    ks = ks_normal_test([0.1, -0.2, 0.05, 0.3, -0.1, 0.0, 0.2, -0.05])
    cases.append(_case("ks_p_in_unit", 0.0 <= ks["p_value"] <= 1.0, True))
    cases.append(_case("ks_marked_approx", ks["approximation"], True))
    cases.append(_case("ks_boundary_noted", "适用边界" in ks["boundary_note"], True))
    cases.append(_case("ks_note_in_report_note", "近似" in KS_APPROXIMATION_NOTE, True))

    # ---- Levene（Brown-Forsythe，F 分布 SF 求 p） ----
    lev = levene_test({"g1": [1.0, 3.0], "g2": [10.0, 12.0, 14.0]})
    cases.append(_case("levene_w_hand", lev["W"], 0.15, tolerance=1e-12))
    cases.append(_case("levene_df", (lev["df1"], lev["df2"]), (1, 3)))
    cases.append(_case("levene_k_N", (lev["k"], lev["N"]), (2, 5)))
    cases.append(_case("levene_p_is_f_sf", lev["p_value"],
                       f_sf(lev["W"], lev["df1"], lev["df2"]), tolerance=1e-15))
    cases.append(_case("levene_df_valid", lev["degrees_of_freedom_valid"], True))
    lev_mean = levene_test({"g1": [1.0, 3.0], "g2": [10.0, 12.0, 14.0]},
                           center="mean")
    cases.append(_case("levene_mean_matches_median_here",
                       lev_mean["W"], lev["W"], tolerance=1e-12))

    # ---- 游程检验（修正后的方差参考值 1.2） ----
    runs = runs_test([1.0, -1.0, 1.0, -1.0, 1.0, -1.0])
    cases.append(_case("runs_count", runs["runs"], 6))
    cases.append(_case("runs_expected", runs["expected"], 4.0, tolerance=1e-12))
    cases.append(_case("runs_variance", runs["variance"], 1.2, tolerance=1e-12))
    cases.append(_case("runs_z", runs["z"], 1.8257418583505538, tolerance=1e-12))
    cases.append(_case("runs_p_is_normal_sf",
                       runs["p_value"], 2.0 * normal_sf(abs(runs["z"])),
                       tolerance=1e-15))
    cases.append(_case("runs_need_two_signs",
                       _raises(lambda: runs_test([1.0, 1.0, 1.0, 1.0])), True))

    # ---- 滞后一阶自相关 / Durbin-Watson ----
    lag = lag1_autocorrelation([1.0, -1.0, 1.0, -1.0, 1.0, -1.0])
    cases.append(_case("lag1_alternating", lag["r1"], -5.0 / 6.0, tolerance=1e-12))
    cases.append(_case("lag1_significant", lag["significant"], True))
    cases.append(_case("durbin_watson_alternating",
                       durbin_watson([1.0, -1.0, 1.0, -1.0, 1.0, -1.0]),
                       20.0 / 6.0, tolerance=1e-12))

    # ---- IQR / MAD 离群规则 ----
    cases.append(_case("iqr_outlier_index",
                       [i for i, _, _ in iqr_outliers([1.0, 2.0, 3.0, 4.0, 5.0, 100.0])],
                       [5]))
    cases.append(_case("iqr_no_outlier_clean",
                       len(iqr_outliers([1.0, 2.0, 3.0, 4.0, 5.0])), 0))
    cases.append(_case("mad_outlier_index",
                       [i for i, _, _ in mad_outliers([1.0, 2.0, 3.0, 4.0, 5.0, 100.0])],
                       [5]))
    cases.append(_case("mad_no_outlier_clean",
                       len(mad_outliers([1.0, 2.0, 3.0, 4.0, 5.0])), 0))
    cases.append(_case("quantile_type7_q1",
                       quantile_type7([1.0, 2.0, 3.0, 4.0, 5.0], 0.25),
                       2.0, tolerance=1e-12))
    cases.append(_case("quantile_type7_q3",
                       quantile_type7([1.0, 2.0, 3.0, 4.0, 5.0], 0.75),
                       4.0, tolerance=1e-12))

    # ---- Holm 校正 ----
    holm = holm_correction([0.01, 0.02, 0.04])
    cases.append(_case("holm_adjusted",
                       [round(h.adjusted_p, 4) for h in holm],
                       [0.03, 0.04, 0.04]))
    cases.append(_case("holm_first_significant", holm[0].significant, True))
    cases.append(_case("holm_monotone",
                       all(holm[i + 1].adjusted_p >= holm[i].adjusted_p - 1e-12
                           for i in range(len(holm) - 1)), True))
    cases.append(_case("holm_single", holm_correction([0.04])[0].adjusted_p,
                       0.04, tolerance=1e-12))
    cases.append(_case("holm_empty", len(holm_correction([])), 0))
    cases.append(_case("holm_bad_p", _raises(lambda: holm_correction([1.5])), True))

    # ---- 样本量（正态近似） ----
    cases.append(_case("required_n_two_sample", required_sample_size(0.5), 63))
    cases.append(_case("required_n_one_sample",
                       required_sample_size(0.5, two_sample=False), 32))
    cases.append(_case("required_n_zero_effect",
                       _raises(lambda: required_sample_size(0.0)), True))

    # ---- GroupSummary 往返 + describe_group ----
    gs = describe_group("unit", [1.0, 2.0, 3.0, 4.0, 5.0])
    cases.append(_case("group_summary_n", gs.n, 5))
    cases.append(_case("group_summary_median", gs.median, 3.0, tolerance=1e-12))
    cases.append(_case("group_summary_roundtrip",
                       GroupSummary.from_dict(gs.to_dict()).to_dict(), gs.to_dict()))

    # ---- 各 dataclass 往返一致 ----
    pc = PremiseCheck("normality", "jarque_bera", 1.25, 0.53,
                      "p>=alpha", "satisfied", "detail")
    cases.append(_case("premise_roundtrip",
                       PremiseCheck.from_dict(pc.to_dict()).to_dict(), pc.to_dict()))
    prof = TestAssumptionProfile("T1", "independent_t", ["a", "b"], "interval",
                                 "welch_t", [pc], "satisfied")
    cases.append(_case("profile_roundtrip",
                       TestAssumptionProfile.from_dict(prof.to_dict()).to_dict(),
                       prof.to_dict()))
    alt = AlternativeMethod("T1", "variance_homogeneity", "independent_t",
                            "welch_t", "方差不齐", True, True, "welch_t", "d")
    cases.append(_case("alternative_roundtrip",
                       AlternativeMethod.from_dict(alt.to_dict()).to_dict(),
                       alt.to_dict()))
    hr = HolmResult(0.01, 1, 0.03, True, 0.05)
    cases.append(_case("holm_result_roundtrip",
                       HolmResult.from_dict(hr.to_dict()).to_dict(), hr.to_dict()))

    # ---- 端到端：真实输入构造前提矩阵 + 替代闭环 ----
    sample = {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "alpha": 0.05,
        "target_power": 0.8,
        "groups": {
            "control": [1.95, 2.05, 2.00, 1.98, 2.02, 2.01, 1.99, 2.03],
            "treatment": [1.0, 3.5, 0.5, 4.0, 2.0, 5.5, 1.5, 4.5],
            "paired_a": [5.0, 5.2, 4.9, 5.1, 5.0, 5.3, 4.8, 5.1],
            "paired_b": [5.1, 5.0, 5.2, 4.9, 5.1, 5.2, 5.0, 9.9],
        },
        "residuals": [0.10, -0.21, 0.05, 0.31, -0.12, 0.02,
                      0.19, -0.05, 0.15, -0.18, 0.07, -0.09],
        "sample_sizes": {"control": 8, "treatment": 8},
        "cohen_d": 0.5,
        "tests": [
            {"test_id": "T070_01", "method": "independent_t",
             "data_refs": ["control", "treatment"],
             "measurement_level": "interval", "adopted_method": "welch_t",
             "reported_p": 0.03},
            {"test_id": "T070_02", "method": "paired_t",
             "data_refs": ["paired_a", "paired_b"],
             "measurement_level": "interval",
             "adopted_method": "wilcoxon_signed_rank", "reported_p": 0.04},
        ],
        "substitution_map": [
            {"id": "S1", "original_method": "independent_t",
             "trigger": "variance_homogeneity", "alternative": "welch_t",
             "reason": "方差齐性被违反时合并方差 t 检验失控，Welch 用分离方差校正"},
            {"id": "S2", "original_method": "independent_t",
             "trigger": "normality", "alternative": "mann_whitney_u",
             "reason": "正态性被违反且样本量不足时改用秩和检验"},
            {"id": "S3", "original_method": "paired_t",
             "trigger": "normality", "alternative": "wilcoxon_signed_rank",
             "reason": "配对差非正态时配对 t 分布假设不成立，改用符号秩检验"},
            {"id": "S4", "original_method": "*", "trigger": "normality",
             "alternative": "rank_based_test",
             "reason": "通用：正态性不满足时改用基于秩的方法"},
            {"id": "S5", "original_method": "*", "trigger": "variance_homogeneity",
             "alternative": "welch_t_or_robust",
             "reason": "通用：方差不齐改用 Welch 类或稳健方法"},
            {"id": "S6", "original_method": "*", "trigger": "sample_size",
             "alternative": "exact_test_or_collect_more",
             "reason": "样本量不足时改用精确检验或补充样本并如实报告功效"},
            {"id": "S7", "original_method": "*", "trigger": "independence",
             "alternative": "mixed_model_or_cluster_robust",
             "reason": "独立性被违反时改用混合效应模型或聚类稳健标准误"},
            {"id": "S8", "original_method": "*", "trigger": "measurement_level",
             "alternative": "ordinal_or_categorical_test",
             "reason": "测量层级不足时改用适配该层级的秩/分类检验"},
        ],
        "reported_pvalues": [0.008, 0.021, 0.043],
    }
    rep = build_report(sample)
    cases.append(_case("e2e_matrix_rows", len(rep.assumption_matrix), 2))
    cases.append(_case("e2e_each_test_five_premises",
                       [len(p.premises) for p in rep.assumption_matrix], [5, 5]))
    cases.append(_case("e2e_premise_keys_exact",
                       all(sorted(p.assumption for p in prof.premises)
                           == sorted(PREMISE_KEYS)
                           for prof in rep.assumption_matrix), True))
    cases.append(_case("e2e_all_conclusions_valid",
                       all(p.conclusion in CONCLUSIONS
                           for prof in rep.assumption_matrix
                           for p in prof.premises), True))
    violated = [p for prof in rep.assumption_matrix for p in prof.premises
                if p.conclusion == "violated"]
    cases.append(_case("e2e_has_violated", len(violated) > 0, True))
    cases.append(_case("e2e_variance_violated",
                       rep.assumption_matrix[0].premise(
                           "variance_homogeneity").conclusion, "violated"))
    cases.append(_case("e2e_substitutions_count",
                       len(rep.substitutions), len(violated)))
    cases.append(_case("e2e_all_substitutions_closed",
                       all(s.closed and s.alternative and s.reason
                           for s in rep.substitutions), True))
    cases.append(_case("e2e_substitution_has_applied_flag",
                       any(s.applied for s in rep.substitutions), True))
    cases.append(_case("e2e_welch_applied",
                       any(s.applied and s.alternative == "welch_t"
                           for s in rep.substitutions), True))
    cases.append(_case("e2e_wilcoxon_applied",
                       any(s.applied and s.alternative == "wilcoxon_signed_rank"
                           for s in rep.substitutions), True))
    cases.append(_case("e2e_substitution_map_sha",
                       rep.substitution_map_sha256,
                       _digest_of(rep.substitution_map)))
    cases.append(_case("e2e_holm_present", len(rep.multiple_comparison), 3))
    cases.append(_case("e2e_sample_size_available",
                       rep.sample_size_check.get("available"), True))
    cases.append(_case("e2e_homogeneity_available",
                       rep.homogeneity_check.get("available"), True))
    cases.append(_case("e2e_group_summaries",
                       len(rep.group_summaries), 4))
    cases.append(_case("e2e_report_roundtrip",
                       AssumptionReport.from_dict(rep.to_dict()).to_dict(),
                       rep.to_dict()))
    cases.append(_case("e2e_markdown_has_matrix",
                       "前提矩阵" in render_markdown(rep), True))
    cases.append(_case("e2e_markdown_has_substitution_table",
                       "替代方法表" in render_markdown(rep), True))
    cases.append(_case("e2e_markdown_has_boundary",
                       "适用边界" in render_markdown(rep), True))

    # ---- 渲染产物结构（标准库解析，不落磁盘） ----
    matrix_csv = render_premise_matrix_csv(rep)
    csv_rows = list(csv.reader(matrix_csv.splitlines()))
    cases.append(_case("matrix_csv_header", csv_rows[0], list(MATRIX_CSV_FIELDS)))
    cases.append(_case("matrix_csv_row_count", len(csv_rows) - 1,
                       len(rep.assumption_matrix) * len(PREMISE_KEYS)))
    matrix_json = render_premise_matrix_json(rep)
    cases.append(_case("matrix_json_shape",
                       (matrix_json["rows"], matrix_json["columns"]),
                       (2, len(PREMISE_KEYS))))
    cases.append(_case("matrix_json_cells_complete",
                       all(all(row["cells"][k] is not None for k in PREMISE_KEYS)
                           for row in matrix_json["matrix"]), True))
    sub_csv = render_substitutions_csv(rep)
    sub_rows = list(csv.reader(sub_csv.splitlines()))
    cases.append(_case("substitution_csv_header",
                       sub_rows[0], list(SUBSTITUTION_CSV_FIELDS)))
    cases.append(_case("substitution_csv_rows", len(sub_rows) - 1,
                       len(rep.substitutions)))
    sub_lines = [json.loads(line)
                 for line in render_substitutions_jsonl(rep).splitlines()
                 if line.strip()]
    cases.append(_case("substitution_jsonl_parse", len(sub_lines),
                       len(rep.substitutions)))
    diag_lines = [json.loads(line)
                  for line in render_diagnostics_jsonl(rep).splitlines()
                  if line.strip()]
    cases.append(_case("diagnostics_jsonl_parse", len(diag_lines),
                       len(rep.diagnostics)))
    cases.append(_case("diagnostics_have_iqr_and_mad",
                       any(d["method"] == "iqr_rule" for d in diag_lines)
                       and any(d["method"] == "mad_rule" for d in diag_lines), True))
    cases.append(_case("verification_loop_complete",
                       build_verification(rep, [{"passed": True}], {})[
                           "substitution_loop_complete"], True))

    # ---- 输入校验确实会拦截坏数据 ----
    bad = dict(sample)
    bad["substitution_map"] = [r for r in sample["substitution_map"]
                               if r["trigger"] != "independence"]
    cases.append(_case("validate_missing_trigger_rejected",
                       _raises(lambda: validate_payload(bad)), True))
    bad2 = dict(sample)
    bad2["tests"] = [dict(sample["tests"][0], data_refs=["no_such_group"])]
    cases.append(_case("validate_dangling_ref_rejected",
                       _raises(lambda: validate_payload(bad2)), True))
    return cases


def _raises(fn: Any) -> bool:
    """小工具：返回调用是否抛出异常（供自测断言用）。"""
    try:
        fn()
    except Exception:  # noqa: BLE001 - 自测里需要捕获任意校验异常
        return True
    return False


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step071(Step):
    """步骤 071：统计前提检验与替代方法闭环。"""

    SPEC_NUM = 71
    requires_human = False
    description = ("对 070 的每条检验逐条给出正态性/方差齐性/独立性/样本量/"
                   "测量层级前提结论；violated 前提给出替代方法与闭环记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.report: AssumptionReport | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.payload: dict[str, Any] | None = None
        self.upstream_available = False

    def _resolve_config(self) -> tuple[float, float]:
        alpha = float(self.ctx.config_value("alpha",
                      (self.payload or {}).get("alpha", DEFAULT_ALPHA)))
        power = float(self.ctx.config_value("power",
                      (self.payload or {}).get("target_power",
                                              DEFAULT_TARGET_POWER)))
        return alpha, power

    def _write(self) -> list[Path]:
        assert self.report is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        rep = self.report

        written.append(store.write_json(ARTIFACT_JSON, rep.to_dict()))
        written.append(store.write_text(ARTIFACT_MD, render_markdown(rep)))
        written.append(store.write_text(ARTIFACT_MATRIX_CSV,
                                        render_premise_matrix_csv(rep)))
        written.append(store.write_json(ARTIFACT_MATRIX_JSON,
                                        render_premise_matrix_json(rep)))
        written.append(store.write_text(ARTIFACT_SUBSTITUTIONS_CSV,
                                        render_substitutions_csv(rep)))
        written.append(store.write_text(ARTIFACT_SUBSTITUTIONS_JSONL,
                                        render_substitutions_jsonl(rep)))
        written.append(store.write_text(ARTIFACT_DIAGNOSTICS_JSONL,
                                        render_diagnostics_jsonl(rep)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        hashes = {p.name: io.sha256_file(p) for p in written}
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            build_verification(rep, self.selftest_results, hashes)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.payload = load_payload(self.ctx)

        # 可选上游 070：存在则纳入分析，缺失不作失败，如实记录可用性
        upstream = self.ctx.upstream(70, optional=True)
        self.upstream_available = upstream is not None and upstream.exists
        upstream_ids: list[str] = []
        upstream_note = "上游 070 产物不可用（可选，不影响本步）"
        if self.upstream_available and upstream is not None:
            try:
                doc = upstream.json()
                entries = doc.get("tests", []) if isinstance(doc, dict) else []
                upstream_ids = sorted({
                    str(t.get("hypothesis_id", ""))
                    for t in entries
                    if isinstance(t, dict) and t.get("hypothesis_id")
                })
                upstream_note = (f"上游 070 产物可读，登记 {len(upstream_ids)} 个"
                                 f"检验 ID 并纳入血缘")
            except Exception as exc:  # noqa: BLE001 - 上游结构异常不阻塞本步
                self.ctx.event("upstream_070_read_failed", reason=repr(exc))
                upstream_note = f"上游 070 产物读取失败（如实记录）：{exc!r}"

        linked_ids = [str(t.get("link_070_hypothesis_id", ""))
                      for t in self.payload["tests"]]
        n_linked = sum(1 for x in linked_ids if x and x in upstream_ids)

        alpha, power = self._resolve_config()
        provenance = {
            "required_input": INPUT_NAME,
            "mode": self.ctx.mode,
            "data_origins": [dict(o) for o in self.ctx.data_origins],
            "upstream_070_available": self.upstream_available,
            "upstream_070_hypothesis_ids": upstream_ids,
            "upstream_070_n_tests": len(upstream_ids),
            "linked_070_ids": linked_ids,
            "n_linked_to_070": n_linked,
            "upstream_070_note": upstream_note,
        }
        self.report = build_report(
            self.payload, alpha=alpha, target_power=power,
            upstream_available=self.upstream_available,
            provenance=provenance,
            data_origin=(DATA_ORIGIN_SYNTHETIC if self.ctx.is_selftest
                         else DATA_ORIGIN_RESEARCHER),
        )
        written = self._write()
        assert self.report is not None
        violated = [p.assumption for prof in self.report.assumption_matrix
                    for p in prof.premises if p.conclusion == "violated"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "n_tests": len(self.report.assumption_matrix),
                "n_premise_cells": sum(len(p.premises)
                                       for p in self.report.assumption_matrix),
                "n_violated": len(violated),
                "n_substitutions": len(self.report.substitutions),
                "n_applied": sum(1 for s in self.report.substitutions
                                 if s.applied),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.report.data_origin,
                "upstream_070_available": self.upstream_available,
            },
            note=("前提矩阵逐条给出结论；violated 前提已给出替代方法、理由"
                  "及是否改用的闭环记录"),
        )

    def acceptance(self, result: StepResult) -> list[Check]:
        """全部断言基于真实产物内容或独立复算，非恒真。"""
        checks: list[Check] = []
        assert self.report is not None
        assert self.payload is not None
        rep = self.report
        json_path = self.store.resolve(ARTIFACT_JSON)
        obj: dict[str, Any] = {}
        if json_path.is_file():
            obj = io.read_json(json_path)

        # 1. 主产物可读且结构正确
        checks.append(Check(
            "main_artifact_parses",
            isinstance(obj, dict) and obj.get("step") == STEP_NUM
            and obj.get("slug") == SLUG,
            f"主产物 {ARTIFACT_JSON} 解析为步骤 {STEP_NUM} 报告",
            ARTIFACT_JSON))

        # 2. 每条检验五类前提齐全（缺一项即不合格）
        matrix_rows = obj.get("assumption_matrix", [])
        expected_tests = len(self.payload["tests"])
        full = (len(matrix_rows) == expected_tests and all(
            sorted(cell.get("assumption", "") for cell in row.get("premises", []))
            == sorted(PREMISE_KEYS) for row in matrix_rows))
        checks.append(Check(
            "every_test_has_full_premise_set", full,
            f"{len(matrix_rows)} 条检验，每条 {len(PREMISE_KEYS)} 类前提齐全",
            ARTIFACT_JSON))

        # 3. 每个前提都有结论、方法、统计量或判据
        all_cells = [cell for row in matrix_rows for cell in row.get("premises", [])]
        valid = bool(all_cells) and all(
            cell.get("conclusion") in CONCLUSIONS
            and bool(cell.get("check_method"))
            and (cell.get("statistic") is not None
                 or cell.get("p_value") is not None
                 or bool(cell.get("criterion")))
            for cell in all_cells)
        checks.append(Check(
            "every_premise_has_conclusion_method_and_evidence", valid,
            f"{len(all_cells)} 个前提均有结论/方法/统计量或判据",
            ARTIFACT_JSON))

        # 4. 正态性由 Jarque-Bera 真实计算并给卡方 p
        norm_cells = [c for c in all_cells if c.get("assumption") == "normality"]
        jb_ok = bool(norm_cells) and all(
            "jarque_bera" in str(c.get("check_method", ""))
            and isinstance(c.get("p_value"), (int, float))
            and 0.0 <= float(c.get("p_value", -1)) <= 1.0
            for c in norm_cells)
        checks.append(Check(
            "normality_computed_by_jarque_bera", jb_ok,
            f"{len(norm_cells)} 个正态性前提均由 JB 给出卡方 p",
            ARTIFACT_JSON))

        # 5. 方差齐性由 Levene(Brown-Forsythe) 计算，p 与 F 分布 SF 复算一致
        hom_cells = [c for c in all_cells
                     if c.get("assumption") == "variance_homogeneity"]
        hc = obj.get("homogeneity_check", {})
        lev = hc.get("levene_median", {})
        recomputed_p = f_sf(float(lev.get("W", 0.0)),
                            float(lev.get("df1", 1)), float(lev.get("df2", 1))) \
            if lev else None
        by_test_lev = hc.get("levene_by_test", {})
        all_lev_ok = bool(by_test_lev) and all(
            abs(float(entry["levene_median"]["p_value"]) - f_sf(
                float(entry["levene_median"]["W"]),
                float(entry["levene_median"]["df1"]),
                float(entry["levene_median"]["df2"]))) < 1e-10
            and bool(entry["levene_median"]["degrees_of_freedom_valid"])
            for entry in by_test_lev.values())
        lev_ok = (bool(hom_cells) and hc.get("available") is True
                  and recomputed_p is not None
                  and abs(float(lev["p_value"]) - recomputed_p) < 1e-10
                  and bool(lev.get("degrees_of_freedom_valid"))
                  and float(lev.get("df1", 0)) > 0
                  and float(lev.get("df2", 0)) > 0
                  and all_lev_ok)
        checks.append(Check(
            "homogeneity_levene_f_sf_recomputed", lev_ok,
            f"逐检验复算 {len(by_test_lev)} 条 Levene W/p 与 F 分布 SF 一致，"
            f"自由度有效（汇总 W={lev.get('W')}）",
            ARTIFACT_JSON))

        # 6. 独立性由游程检验计算，方差与正态近似 p 复算一致
        ind_cells = [c for c in all_cells if c.get("assumption") == "independence"]
        ic = obj.get("independence_check", {})
        runs = ic.get("runs", {})
        runs_p = 2.0 * normal_sf(abs(float(runs.get("z", 0.0)))) if runs else None
        runs_ok = (bool(ind_cells) and ic.get("available") is True
                   and runs_p is not None
                   and abs(float(runs["p_value"]) - runs_p) < 1e-10)
        checks.append(Check(
            "independence_runs_recomputed", runs_ok,
            f"游程 R={runs.get('runs')} z={runs.get('z')} p 与正态近似复算一致",
            ARTIFACT_JSON))

        # 7. 离群同时采用 IQR 与 MAD 两种规则
        diag = obj.get("diagnostics", [])
        has_iqr = any(d.get("method") == "iqr_rule" for d in diag)
        has_mad = any(d.get("method") == "mad_rule" for d in diag)
        checks.append(Check(
            "outliers_iqr_and_mad_rules", has_iqr and has_mad,
            "诊断明细同时含 IQR 规则与 MAD 规则",
            ARTIFACT_DIAGNOSTICS_JSONL))

        # 8. 样本量与自由度校验存在且合法
        ss = obj.get("sample_size_check", {})
        ss_ok = (ss.get("available") is True
                 and int(ss.get("required_per_group", 0)) > 0
                 and bool(ss.get("df_valid"))
                 and int(ss.get("df_residual", 0)) > 0)
        checks.append(Check(
            "sample_size_and_df_validated", ss_ok,
            f"所需每组 {ss.get('required_per_group')}，残差自由度 "
            f"{ss.get('df_residual')} 为正",
            ARTIFACT_JSON))

        # 9. 每个 violated 前提都有对应替代闭环记录
        violated_pairs = {(row["test_id"], cell["assumption"])
                          for row in matrix_rows
                          for cell in row.get("premises", [])
                          if cell.get("conclusion") == "violated"}
        subs = obj.get("substitutions", [])
        sub_pairs = {(s["test_id"], s["trigger_assumption"]) for s in subs}
        checks.append(Check(
            "every_violated_premise_has_substitution",
            violated_pairs.issubset(sub_pairs),
            f"{len(violated_pairs)} 个 violated 前提均在替代表中有记录",
            ARTIFACT_JSON))

        # 10. 替代记录全部闭环（建议+理由）且记录是否改用
        closed = bool(subs) and all(
            s.get("closed") is True and bool(s.get("alternative"))
            and bool(s.get("reason")) and isinstance(s.get("applied"), bool)
            and bool(s.get("result_method")) for s in subs)
        checks.append(Check(
            "substitution_records_closed_loop", closed,
            f"{len(subs)} 条替代记录均含建议/理由/是否改用/结果方法",
            ARTIFACT_JSON))

        # 11. 替代映射表可复算（字段齐全 + SHA-256 一致 + 覆盖触发前提）
        smap = obj.get("substitution_map", [])
        smap_ok = (bool(smap) and all(
            all(k in rule and str(rule[k]).strip()
                for k in SUBSTITUTION_RULE_FIELDS) for rule in smap)
            and {str(r["trigger"]) for r in smap} >= set(REQUIRED_TRIGGERS)
            and obj.get("substitution_map_sha256") == _digest_of(smap))
        checks.append(Check(
            "substitution_map_recomputable", smap_ok,
            f"映射表 {len(smap)} 条规则字段齐全，SHA-256 复算一致",
            ARTIFACT_JSON))

        # 12. 结构化前提矩阵形状正确
        mj = self.store.resolve(ARTIFACT_MATRIX_JSON)
        matrix_obj: dict[str, Any] = {}
        if mj.is_file():
            matrix_obj = io.read_json(mj)
        shape_ok = (matrix_obj.get("rows") == expected_tests
                    and matrix_obj.get("columns") == len(PREMISE_KEYS)
                    and all(all(row["cells"][k] is not None for k in PREMISE_KEYS)
                            for row in matrix_obj.get("matrix", [])))
        checks.append(Check(
            "premise_matrix_shape", shape_ok,
            f"前提矩阵 {matrix_obj.get('rows')} 行 × "
            f"{matrix_obj.get('columns')} 列，单元格无缺",
            ARTIFACT_MATRIX_JSON))

        # 13. 多格式产物可被标准解析器读回
        csv_path = self.store.resolve(ARTIFACT_MATRIX_CSV)
        csv_ok = False
        if csv_path.is_file():
            rows = list(csv.reader(csv_path.read_text(encoding="utf-8").splitlines()))
            csv_ok = (rows[0] == list(MATRIX_CSV_FIELDS)
                      and len(rows) - 1 == expected_tests * len(PREMISE_KEYS))
        jsonl_path = self.store.resolve(ARTIFACT_SUBSTITUTIONS_JSONL)
        jsonl_ok = False
        if jsonl_path.is_file():
            parsed = [json.loads(line) for line in
                      jsonl_path.read_text(encoding="utf-8").splitlines()
                      if line.strip()]
            jsonl_ok = len(parsed) == len(subs)
        md_path = self.store.resolve(ARTIFACT_MD)
        md_ok = False
        if md_path.is_file():
            text = md_path.read_text(encoding="utf-8")
            md_ok = ("前提矩阵" in text and "替代方法表" in text
                     and rep.data_origin in text and SELFTEST_NOTICE in text)
        checks.append(Check(
            "multiformat_artifacts_parse", csv_ok and jsonl_ok and md_ok,
            "CSV/JSONL/Markdown 均可被标准解析器读回且内容完整",
            ARTIFACT_MATRIX_CSV))

        # 14. KS 近似方法与适用边界已显式标注
        note = str(obj.get("ks_approximation_note", ""))
        checks.append(Check(
            "ks_approximation_declared",
            "近似" in note and "适用边界" in note and "Lilliefors" in note,
            "KS 近似方法与适用边界在主产物中显式标注",
            ARTIFACT_JSON))

        # 15. 上游 070 可用性与数据血缘如实记录（含 070 检验 ID 链接）
        prov = obj.get("data_provenance", {})
        prov_ok = (isinstance(obj.get("upstream_070_available"), bool)
                   and isinstance(prov, dict)
                   and len(prov.get("linked_070_ids", [])) == expected_tests
                   and isinstance(prov.get("n_linked_to_070"), int)
                   and isinstance(prov.get("upstream_070_n_tests"), int)
                   and obj.get("data_origin") in
                   (DATA_ORIGIN_SYNTHETIC, DATA_ORIGIN_RESEARCHER))
        checks.append(Check(
            "upstream_and_provenance_recorded", prov_ok,
            f"上游 070 可用={obj.get('upstream_070_available')}，"
            f"登记检验 {prov.get('upstream_070_n_tests')} 个，"
            f"关联网 {prov.get('n_linked_to_070')} 条，"
            f"data_origin={obj.get('data_origin')}",
            ARTIFACT_JSON))

        # 16. 多重比较 Holm 校正合法
        mc = obj.get("multiple_comparison", [])
        mc_ok = all(0.0 <= float(m["adjusted_p"]) <= 1.0
                    and float(m["adjusted_p"]) >= float(m["raw_p"]) - 1e-9
                    for m in mc) if mc else True
        checks.append(Check(
            "holm_correction_valid", mc_ok,
            f"Holm 校正 {len(mc)} 个 p 值均合法",
            ARTIFACT_JSON))

        # 17. 内嵌自测全部通过且数量达标
        checks.append(Check(
            "self_test_all_passed",
            bool(self.selftest_results)
            and len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks


STEP_CLASS = Step071


# ---------------------------------------------------------------------------
# 10. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 071 assumption_checks：统计前提检验与替代方法闭环")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置确定性自测")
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
