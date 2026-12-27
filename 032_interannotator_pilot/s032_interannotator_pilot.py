# -*- coding: utf-8 -*-
"""步骤 032/100 · interannotator_pilot（标注者间一致性试点）。

规格（来自 steps_data.py 的 num=32 条目，本模块不复制、不改写规格）：
    职责  : 2 人预标注，计算 Cohen's kappa
    输入  : 031 手册 + 抽样数据
    输出  : 一致性报告
    产物  : outputs/032_kappa.json
    验收  : kappa 达标（领域惯例，如 >=0.7）或不达标有修订计划

本模块把「标注一致性」变成一组**纯 Python 标准库**、可复算的统计量：

    1. Cohen's kappa（2 位标注者、2 类及以上）：显式给出观察一致率 po、
       期望一致率 pe、行/列边际分布，并按 (po-pe)/(1-pe) 计算；
    2. Fleiss' kappa（>=3 位标注者）：逐项目 P_i、P_i 均值 P_bar、
       类别边际 p_j、P_bar_e，按 (P_bar-P_bar_e)/(1-P_bar_e) 计算；
    3. 加权 kappa：线性 / 二次分歧权重矩阵，按有序类别计算，
       同时提供「分歧权重形式 1-Do/De」与「相似权重形式 (po_w-pe_w)/(1-pe_w)」
       两种等价实现并互相校验；
    4. Krippendorff alpha：重合矩阵（coincidence matrix）+ 名义/序数/区间
       距离度量，允许单元内标注数不等（显式缺失值），按 1-Do/De 计算；
    5. 逐标签（one-vs-rest）kappa、混淆矩阵、百分比一致率；
    6. 大样本近似标准误与 Wald 95% CI：本文件自实现的 erf / normal_cdf /
       normal_ppf（Acklam 逆正态 + Halley 修正）/ Lanczos log-gamma /
       正则化不完全 gamma / chi2 生存函数；
    7. bootstrap 百分位 CI：固定种子的确定性有放回重抽样；
    8. McNemar 边际同质性检验（借用上面的 chi2 内核）用于发现标注者偏移；
    9. 达标判定（阈值可被 ctx.config_value 覆盖）、未达标修订计划的
       「必填 + 与低一致标签绑定 + 证据逐条闭环」校验；
   10. 标注矩阵 schema 校验（缺失值必须显式声明，绝不静默丢弃）。

明确**不做**的事：
    * 不代替研究者设定达标线：阈值来自输入材料 / 可选覆盖文件 / 全局配置，
      仅在三者都缺时使用领域惯例默认值；
    * 不把「计算出的数值」说成「已通过人工评审」：程序只报告 kappa 与
      是否达成阈值，并校验修订计划的结构完整性，不批准、不评审、不投稿；
    * 不使用 sklearn / statsmodels / scipy / pandas 等环境未安装的包；
    * 自检合成材料只放在 selftest_inputs/，绝不写进代码分支冒充研究结果；
    * 缺输入就让框架抛 EvidenceError 阻塞，不兜底造假数据。

独立运行：

    python 032_interannotator_pilot/s032_interannotator_pilot.py --self-test
    python 032_interannotator_pilot/s032_interannotator_pilot.py --list-tests
    python 032_interannotator_pilot/s032_interannotator_pilot.py --selftest
    python -m research_agent run 32 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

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

# ===========================================================================
# 0. 常量、正则、可覆盖的方法学默认参数
# ===========================================================================

STEP_NUM = 32
SLUG = "interannotator_pilot"

# 主产物名必须等于 spec_of(32).artifact_rel，写到 self.store（outputs/）。
ARTIFACT_JSON = "032_kappa.json"
ARTIFACT_MD = "032_kappa_report.md"
ARTIFACT_SUMMARY_TXT = "032_summary.txt"
ARTIFACT_CONFUSION_CSV = "032_confusion.csv"
ARTIFACT_WEIGHTS_CSV = "032_weights.csv"
ARTIFACT_DISAGREEMENTS_JSONL = "032_disagreements.jsonl"
ARTIFACT_SELFTEST = "032_self_test.json"
ARTIFACT_VERIFICATION = "032_verification.json"

INPUT_NAME = "032_input"
OPTIONAL_THRESHOLD_NAME = "032_threshold_override"
UPSTREAM_MANUAL_NUM = 31
SCHEMA_VERSION = "032.1"

# 方法学默认参数：全部可被 RunContext.config_value() 覆盖。
DEFAULT_TARGET_KAPPA = 0.7
DEFAULT_CI_LEVEL = 0.95
DEFAULT_BOOTSTRAP_REPLICATIONS = 2000
DEFAULT_BOOTSTRAP_SEED = 20261115
DEFAULT_ALPHA_METRIC = "nominal"

MIN_ITEMS = 2
MIN_RATERS_FOR_FLEISS = 3
MIN_CATEGORIES = 2

WEIGHT_KINDS = ("linear", "quadratic")
ALPHA_METRICS = ("nominal", "ordinal", "interval")
REVISION_STATUSES = ("open", "in_review", "closed")
MISSING_POLICIES = ("explicit",)

# 显式缺失标记：JSON null 之外，这些字符串也视为「声明过的缺失」。
MISSING_MARKERS = frozenset({
    "", "na", "n/a", "null", "none", "nan", "<missing>", "?", "-",
})
LABEL_RE = re.compile(r"^[^\s]+$")
ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")

# 数值内核精度参数。
_GAMMA_EPS = 1.0e-14
_GAMMA_FPMIN = 1.0e-300
_GAMMA_ITMAX = 1000
_LANCZOS_G = 7.0
_LANCZOS_COEF = (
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

# Acklam 逆正态 CDF 有理逼近系数（中心区 / 尾部）。
_PPF_A = (
    -3.969683028665376e+01, 2.209460984245205e+02,
    -2.759285104469687e+02, 1.383577518672690e+02,
    -3.066479806614716e+01, 2.506628277459239e+00,
)
_PPF_B = (
    -5.447609879822406e+01, 1.615858368580409e+02,
    -1.556989798598866e+02, 6.680131188771972e+01,
    -1.328068155288572e+01,
)
_PPF_C = (
    -7.784894002430293e-03, -3.223964580411365e-01,
    -2.400758277161838e+00, -2.549732539343734e+00,
    4.374664141464968e+00, 2.938163982698783e+00,
)
_PPF_D = (
    7.784695709041462e-03, 3.224671290700398e-01,
    2.445134137142996e+00, 3.754408661907416e+00,
)
_PPF_LOW = 0.02425
_SQRT_2PI = math.sqrt(2.0 * math.pi)


# ===========================================================================
# 1. 领域异常类（区分「输入不合规」与「程序/数值错误」）
# ===========================================================================


class AnnotationSchemaError(ValueError):
    """标注矩阵不合规：缺列、重复 item_id、未知标签、缺失未声明等。"""


class KappaInputError(ValueError):
    """统计量输入不合规：矩阵非方阵、行列和不等、样本数不一致。"""


class KappaNumericalError(ValueError):
    """统计量数值未定义：分母为零、pe==1 且 po<1、De==0 等。"""


class ThresholdConfigError(ValueError):
    """达标阈值非法（不在 (0,1] 或置信水平不在 (0,1)）。"""


class RevisionPlanError(ValueError):
    """未达标却缺少修订计划，或计划未绑定到低一致标签、证据未闭环。"""


class BootstrapError(ValueError):
    """重抽样失败：样本为空或全部重抽样统计量未定义。"""


# ===========================================================================
# 2. 数据模型（7 个 dataclass，全部具备 to_dict / from_dict，JSON 往返一致）
# ===========================================================================


@dataclass
class AnnotationItem:
    """一条被标注样本。labels 的值 None 表示**显式声明的缺失**。"""

    item_id: str
    labels: dict[str, str | None] = field(default_factory=dict)
    source: str = "input"

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "labels": dict(self.labels),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationItem":
        raw = payload.get("labels", {})
        labels: dict[str, str | None] = {}
        for key, value in dict(raw).items():
            labels[str(key)] = None if value is None else str(value)
        return cls(
            item_id=str(payload.get("item_id", "")),
            labels=labels,
            source=str(payload.get("source", "input")),
        )

    def present_labels(self) -> list[tuple[str, str]]:
        """返回 (标注者, 标签) 列表，跳过缺失。"""
        return [(rater, value) for rater, value in sorted(self.labels.items())
                if value is not None]

    def missing_raters(self) -> list[str]:
        return [rater for rater, value in sorted(self.labels.items())
                if value is None]

    def is_complete_for(self, raters: Sequence[str]) -> bool:
        return all(self.labels.get(r) is not None for r in raters)

    def label_set(self) -> set[str]:
        return {value for _, value in self.present_labels()}


@dataclass
class AnnotationDataset:
    """经 schema 校验后的完整标注矩阵。"""

    pilot_id: str
    categories: list[str]
    raters: list[str]
    items: list[AnnotationItem]
    missing_policy: str = "explicit"
    category_values: dict[str, float] = field(default_factory=dict)
    manual_reference: str = ""
    data_origin: str = "RESEARCHER_INPUT"

    def to_dict(self) -> dict[str, Any]:
        return {
            "pilot_id": self.pilot_id,
            "categories": list(self.categories),
            "raters": list(self.raters),
            "items": [item.to_dict() for item in self.items],
            "missing_policy": self.missing_policy,
            "category_values": dict(self.category_values),
            "manual_reference": self.manual_reference,
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationDataset":
        return cls(
            pilot_id=str(payload.get("pilot_id", "")),
            categories=[str(x) for x in payload.get("categories", [])],
            raters=[str(x) for x in payload.get("raters", [])],
            items=[AnnotationItem.from_dict(x)
                   for x in payload.get("items", [])],
            missing_policy=str(payload.get("missing_policy", "explicit")),
            category_values={str(k): float(v)
                             for k, v in dict(payload.get("category_values", {})).items()},
            manual_reference=str(payload.get("manual_reference", "")),
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
        )

    def n_items(self) -> int:
        return len(self.items)

    def n_missing(self) -> int:
        return sum(len(item.missing_raters()) for item in self.items)

    def item_index(self) -> dict[str, AnnotationItem]:
        return {item.item_id: item for item in self.items}


@dataclass
class ConfusionMatrix:
    """两位标注者的 k×k 混淆矩阵。cells[i][j] = A 判 i 且 B 判 j 的次数。"""

    categories: list[str]
    cells: list[list[int]]
    rater_a: str = "rater_a"
    rater_b: str = "rater_b"

    def to_dict(self) -> dict[str, Any]:
        return {
            "categories": list(self.categories),
            "cells": [list(row) for row in self.cells],
            "rater_a": self.rater_a,
            "rater_b": self.rater_b,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfusionMatrix":
        return cls(
            categories=[str(x) for x in payload.get("categories", [])],
            cells=[[int(x) for x in row] for row in payload.get("cells", [])],
            rater_a=str(payload.get("rater_a", "rater_a")),
            rater_b=str(payload.get("rater_b", "rater_b")),
        )

    def validate(self) -> None:
        k = len(self.categories)
        if k < MIN_CATEGORIES:
            raise KappaInputError("混淆矩阵至少需要 2 个类别")
        if len(self.cells) != k:
            raise KappaInputError("混淆矩阵行数与类别数不一致")
        for row in self.cells:
            if len(row) != k:
                raise KappaInputError("混淆矩阵必须为方阵")
            if any(int(x) < 0 for x in row):
                raise KappaInputError("混淆矩阵不得含负计数")

    def total(self) -> int:
        return sum(sum(row) for row in self.cells)

    def row_sums(self) -> list[int]:
        return [sum(row) for row in self.cells]

    def col_sums(self) -> list[int]:
        k = len(self.categories)
        return [sum(self.cells[i][j] for i in range(k)) for j in range(k)]

    def diagonal(self) -> list[int]:
        return [self.cells[i][i] for i in range(len(self.categories))]


@dataclass
class KappaStatistic:
    """一个一致性统计量的完整可复算结果。"""

    method: str
    value: float = 0.0
    po: float = 0.0
    pe: float = 0.0
    se: float = 0.0
    z_critical: float = 0.0
    wald_low: float = 0.0
    wald_high: float = 0.0
    bootstrap_low: float = 0.0
    bootstrap_high: float = 0.0
    n_items: int = 0
    n_raters: int = 0
    n_categories: int = 0
    auxiliary: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "value": self.value,
            "po": self.po,
            "pe": self.pe,
            "se": self.se,
            "z_critical": self.z_critical,
            "wald_low": self.wald_low,
            "wald_high": self.wald_high,
            "bootstrap_low": self.bootstrap_low,
            "bootstrap_high": self.bootstrap_high,
            "n_items": self.n_items,
            "n_raters": self.n_raters,
            "n_categories": self.n_categories,
            "auxiliary": dict(self.auxiliary),
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "KappaStatistic":
        return cls(
            method=str(payload.get("method", "")),
            value=float(payload.get("value", 0.0)),
            po=float(payload.get("po", 0.0)),
            pe=float(payload.get("pe", 0.0)),
            se=float(payload.get("se", 0.0)),
            z_critical=float(payload.get("z_critical", 0.0)),
            wald_low=float(payload.get("wald_low", 0.0)),
            wald_high=float(payload.get("wald_high", 0.0)),
            bootstrap_low=float(payload.get("bootstrap_low", 0.0)),
            bootstrap_high=float(payload.get("bootstrap_high", 0.0)),
            n_items=int(payload.get("n_items", 0)),
            n_raters=int(payload.get("n_raters", 0)),
            n_categories=int(payload.get("n_categories", 0)),
            auxiliary=dict(payload.get("auxiliary", {})),
            notes=str(payload.get("notes", "")),
        )

    def ci_low(self) -> float:
        return self.wald_low

    def ci_high(self) -> float:
        return self.wald_high


@dataclass
class PerLabelKappa:
    """逐标签 one-vs-rest kappa 及其 2x2 二值混淆矩阵。"""

    label: str
    value: float = 0.0
    support: int = 0
    binary_matrix: list[list[int]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "value": self.value,
            "support": self.support,
            "binary_matrix": [list(row) for row in self.binary_matrix],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PerLabelKappa":
        return cls(
            label=str(payload.get("label", "")),
            value=float(payload.get("value", 0.0)),
            support=int(payload.get("support", 0)),
            binary_matrix=[[int(x) for x in row]
                           for row in payload.get("binary_matrix", [])],
        )


@dataclass
class RevisionAction:
    """修订计划中的一条动作：绑定标签、证据、责任人、状态与时间戳。

    程序只校验结构完整性与证据闭环，**不批准**该动作；status 的推进
    需要人工在后续步骤（033 修订手册）完成。
    """

    action_id: str
    target_label: str
    issue: str
    proposed_rule: str
    evidence_item_ids: list[str]
    owner: str
    status: str = "open"
    created_at: str = ""
    reviewer: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "target_label": self.target_label,
            "issue": self.issue,
            "proposed_rule": self.proposed_rule,
            "evidence_item_ids": list(self.evidence_item_ids),
            "owner": self.owner,
            "status": self.status,
            "created_at": self.created_at,
            "reviewer": self.reviewer,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionAction":
        return cls(
            action_id=str(payload.get("action_id", "")),
            target_label=str(payload.get("target_label", "")),
            issue=str(payload.get("issue", "")),
            proposed_rule=str(payload.get("proposed_rule", "")),
            evidence_item_ids=[str(x) for x in payload.get("evidence_item_ids", [])],
            owner=str(payload.get("owner", "")),
            status=str(payload.get("status", "open")),
            created_at=str(payload.get("created_at", "")),
            reviewer=str(payload.get("reviewer", "")),
        )


@dataclass
class AgreementReport:
    """本步的完整结果对象；to_dict() 直接作为主产物 032_kappa.json 的内容。"""

    step: int = STEP_NUM
    slug: str = SLUG
    schema_version: str = SCHEMA_VERSION
    spec_duty: str = ""
    spec_acceptance: str = ""
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = "RESEARCHER_INPUT"
    upstream_manual_available: bool = False
    input: dict[str, Any] = field(default_factory=dict)
    cohen: KappaStatistic | None = None
    weighted_linear: KappaStatistic | None = None
    weighted_quadratic: KappaStatistic | None = None
    fleiss: KappaStatistic | None = None
    krippendorff: KappaStatistic | None = None
    percent_agreement: float = 0.0
    confusion: ConfusionMatrix | None = None
    per_label: list[PerLabelKappa] = field(default_factory=list)
    threshold: dict[str, Any] = field(default_factory=dict)
    decision: dict[str, Any] = field(default_factory=dict)
    revision_plan: dict[str, Any] = field(default_factory=dict)
    human_review: dict[str, Any] = field(default_factory=dict)
    self_test: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "slug": self.slug,
            "schema_version": self.schema_version,
            "spec_duty": self.spec_duty,
            "spec_acceptance": self.spec_acceptance,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "upstream_manual_available": self.upstream_manual_available,
            "input": dict(self.input),
            "cohen": self.cohen.to_dict() if self.cohen else None,
            "weighted_linear": self.weighted_linear.to_dict()
            if self.weighted_linear else None,
            "weighted_quadratic": self.weighted_quadratic.to_dict()
            if self.weighted_quadratic else None,
            "fleiss": self.fleiss.to_dict() if self.fleiss else None,
            "krippendorff": self.krippendorff.to_dict()
            if self.krippendorff else None,
            "percent_agreement": self.percent_agreement,
            "confusion": self.confusion.to_dict() if self.confusion else None,
            "per_label": [p.to_dict() for p in self.per_label],
            "threshold": dict(self.threshold),
            "decision": dict(self.decision),
            "revision_plan": dict(self.revision_plan),
            "human_review": dict(self.human_review),
            "self_test": dict(self.self_test),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AgreementReport":
        def stat(key: str) -> KappaStatistic | None:
            value = payload.get(key)
            return KappaStatistic.from_dict(value) if isinstance(value, dict) else None

        confusion_raw = payload.get("confusion")
        return cls(
            step=int(payload.get("step", STEP_NUM)),
            slug=str(payload.get("slug", SLUG)),
            schema_version=str(payload.get("schema_version", SCHEMA_VERSION)),
            spec_duty=str(payload.get("spec_duty", "")),
            spec_acceptance=str(payload.get("spec_acceptance", "")),
            generated_at=str(payload.get("generated_at", "")),
            mode=str(payload.get("mode", "real")),
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
            upstream_manual_available=bool(payload.get("upstream_manual_available", False)),
            input=dict(payload.get("input", {})),
            cohen=stat("cohen"),
            weighted_linear=stat("weighted_linear"),
            weighted_quadratic=stat("weighted_quadratic"),
            fleiss=stat("fleiss"),
            krippendorff=stat("krippendorff"),
            percent_agreement=float(payload.get("percent_agreement", 0.0)),
            confusion=ConfusionMatrix.from_dict(confusion_raw)
            if isinstance(confusion_raw, dict) else None,
            per_label=[PerLabelKappa.from_dict(x)
                       for x in payload.get("per_label", [])],
            threshold=dict(payload.get("threshold", {})),
            decision=dict(payload.get("decision", {})),
            revision_plan=dict(payload.get("revision_plan", {})),
            human_review=dict(payload.get("human_review", {})),
            self_test=dict(payload.get("self_test", {})),
        )


# ===========================================================================
# 3. 数值内核：全部在本文件内联实现，不依赖任何第三方数值库
# ===========================================================================


def log_gamma(z: float) -> float:
    """Lanczos 近似的 log Γ(z)，z>0；z<0.5 用反射公式。

    已知参考：log_gamma(5)=log(24)=3.1780538303479458，
              log_gamma(0.5)=log(sqrt(pi))=0.5723649429247001。
    """
    z = float(z)
    if z <= 0.0:
        raise KappaNumericalError("log_gamma 要求正数参数")
    if z < 0.5:
        return math.log(math.pi / math.sin(math.pi * z)) - log_gamma(1.0 - z)
    z -= 1.0
    series = _LANCZOS_COEF[0]
    for i in range(1, len(_LANCZOS_COEF)):
        series += _LANCZOS_COEF[i] / (z + i)
    t = z + _LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi)
            + (z + 0.5) * math.log(t) - t + math.log(series))


def _gamma_series_p(a: float, x: float, gln: float) -> float:
    """下不完全 gamma 的级数展开，返回 P(a,x)。"""
    ap = a
    acc = 1.0 / a
    delta = acc
    for _ in range(_GAMMA_ITMAX):
        ap += 1.0
        delta *= x / ap
        acc += delta
        if abs(delta) < abs(acc) * _GAMMA_EPS:
            break
    return acc * math.exp(-x + a * math.log(x) - gln)


def _gamma_cf_q(a: float, x: float, gln: float) -> float:
    """上不完全 gamma 的连分数展开，返回 Q(a,x)=1-P(a,x)。"""
    b = x + 1.0 - a
    c = 1.0 / _GAMMA_FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _GAMMA_ITMAX + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _GAMMA_FPMIN:
            d = _GAMMA_FPMIN
        c = b + an / c
        if abs(c) < _GAMMA_FPMIN:
            c = _GAMMA_FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _GAMMA_EPS:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def regularized_gamma(a: float, x: float, *, upper: bool = False) -> float:
    """正则化不完全 gamma：upper=False 给 P(a,x)，upper=True 给 Q(a,x)。

    直接计算所需的那一支，避免 1-P 在尾部造成有效数字损失。
    """
    a = float(a)
    x = float(x)
    if a <= 0.0 or x < 0.0:
        raise KappaNumericalError("regularized_gamma 要求 a>0 且 x>=0")
    if x == 0.0:
        return 1.0 if upper else 0.0
    gln = log_gamma(a)
    if x < a + 1.0:
        p = _gamma_series_p(a, x, gln)
        return (1.0 - p) if upper else p
    q = _gamma_cf_q(a, x, gln)
    return q if upper else (1.0 - q)


def erf(x: float) -> float:
    """误差函数 erf(x)=P(1/2, x^2)（x>=0），奇函数延拓到负数。"""
    x = float(x)
    value = regularized_gamma(0.5, x * x, upper=False)
    return -value if x < 0.0 else value


def normal_cdf(z: float) -> float:
    """标准正态 CDF：0.5*(1+erf(z/sqrt(2)))。

    已知参考：normal_cdf(1.96)=0.9750021048517795，
              normal_cdf(0)=0.5，normal_cdf(-1.96)=0.024997895148220435。
    """
    return 0.5 * (1.0 + erf(float(z) / math.sqrt(2.0)))


def normal_ppf(p: float) -> float:
    """标准正态分位数：Acklam 有理逼近 + 一次 Halley 精修。

    已知参考：normal_ppf(0.975)=1.959963984540054，
              normal_ppf(0.5)=0，normal_ppf(0.025)=-1.959963984540054。
    """
    p = float(p)
    if not 0.0 < p < 1.0:
        raise KappaNumericalError("normal_ppf 要求 0<p<1")
    if p < _PPF_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        num = ((((_PPF_C[0] * q + _PPF_C[1]) * q + _PPF_C[2]) * q
                + _PPF_C[3]) * q + _PPF_C[4]) * q + _PPF_C[5]
        den = (((_PPF_D[0] * q + _PPF_D[1]) * q + _PPF_D[2]) * q
               + _PPF_D[3]) * q + 1.0
        x = num / den
    elif p > 1.0 - _PPF_LOW:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        num = ((((_PPF_C[0] * q + _PPF_C[1]) * q + _PPF_C[2]) * q
                + _PPF_C[3]) * q + _PPF_C[4]) * q + _PPF_C[5]
        den = (((_PPF_D[0] * q + _PPF_D[1]) * q + _PPF_D[2]) * q
               + _PPF_D[3]) * q + 1.0
        x = -num / den
    else:
        q = p - 0.5
        r = q * q
        num = (((((_PPF_A[0] * r + _PPF_A[1]) * r + _PPF_A[2]) * r
                 + _PPF_A[3]) * r + _PPF_A[4]) * r + _PPF_A[5]) * q
        den = ((((_PPF_B[0] * r + _PPF_B[1]) * r + _PPF_B[2]) * r
                + _PPF_B[3]) * r + _PPF_B[4]) * r + 1.0
        x = num / den
    # Halley 精修：用自实现的 normal_cdf 迭代一次，精度提升到 ~1e-15。
    e = normal_cdf(x) - p
    u = e * _SQRT_2PI * math.exp(x * x / 2.0)
    return x - u / (1.0 + x * u / 2.0)


def chi2_sf(x: float, df: int) -> float:
    """卡方生存函数 Q(df/2, x/2)。

    已知参考：chi2_sf(3.841458820694124, 1)=0.05，
              chi2_sf(1.0, 1)=0.31731050786291415。
    """
    if x <= 0.0:
        return 1.0
    return regularized_gamma(float(df) / 2.0, float(x) / 2.0, upper=True)


def mcnemar(b: int, c: int) -> dict[str, float]:
    """带连续性校正的 McNemar 检验：用于发现两位标注者的边际偏移。

    已知参考：b=5, c=10 时 chi2=(|5-10|-1)^2/15=16/15。
    """
    b = int(b)
    c = int(c)
    if b < 0 or c < 0:
        raise KappaInputError("McNemar 的 b/c 必须非负")
    total = b + c
    if total == 0:
        chi2 = 0.0
        p_value = 1.0
    else:
        corrected = max(0.0, abs(b - c) - 1.0)
        chi2 = corrected * corrected / total
        p_value = chi2_sf(chi2, 1)
    return {
        "b": float(b),
        "c": float(c),
        "chi2": chi2,
        "p_value": p_value,
    }


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """线性插值百分位数（输入必须已升序）。

    已知参考：percentile([0,10], 0.25)=2.5，
              percentile([0,1,2,3,4], 0.5)=2.0。
    """
    if not sorted_values:
        raise KappaInputError("百分位数输入为空")
    q = float(q)
    if q <= 0.0:
        return float(sorted_values[0])
    if q >= 1.0:
        return float(sorted_values[-1])
    pos = q * (len(sorted_values) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_values[lo])
    frac = pos - lo
    return float(sorted_values[lo]) * (1.0 - frac) \
        + float(sorted_values[hi]) * frac


# ===========================================================================
# 4. 权重矩阵、混淆矩阵与标注矩阵 schema 校验
# ===========================================================================


def linear_disagreement_weights(k: int) -> list[list[float]]:
    """线性分歧权重 w_ij=|i-j|/(k-1)，对角线为 0。"""
    if k < MIN_CATEGORIES:
        raise KappaInputError("权重矩阵至少需要 2 个有序类别")
    denom = k - 1
    return [[abs(i - j) / denom for j in range(k)] for i in range(k)]


def quadratic_disagreement_weights(k: int) -> list[list[float]]:
    """二次分歧权重 w_ij=(i-j)^2/(k-1)^2，对角线为 0。"""
    if k < MIN_CATEGORIES:
        raise KappaInputError("权重矩阵至少需要 2 个有序类别")
    denom = (k - 1) ** 2
    return [[(i - j) ** 2 / denom for j in range(k)] for i in range(k)]


def disagreement_weights(k: int, kind: str) -> list[list[float]]:
    """按名称取分歧权重矩阵；kind 必须属于 WEIGHT_KINDS。"""
    if kind not in WEIGHT_KINDS:
        raise KappaInputError(f"未知权重类型 {kind!r}，可选 {WEIGHT_KINDS}")
    if kind == "linear":
        return linear_disagreement_weights(k)
    return quadratic_disagreement_weights(k)


def similarity_weights(k: int, kind: str) -> list[list[float]]:
    """相似权重 s_ij = 1 - w_ij；对角线恒为 1。"""
    w = disagreement_weights(k, kind)
    return [[1.0 - w[i][j] for j in range(k)] for i in range(k)]


def build_confusion_matrix(labels_a: Sequence[str], labels_b: Sequence[str],
                           categories: Sequence[str],
                           *, rater_a: str = "rater_a",
                           rater_b: str = "rater_b") -> ConfusionMatrix:
    """由两段标签构造**固定类别顺序**的 k×k 混淆矩阵。

    固定 categories 顺序很重要：bootstrap 重抽样中某个类别可能整批缺席，
    若按标签集合动态建矩阵会改变维度，导致加权 kappa 的权重含义漂移。
    """
    if len(labels_a) != len(labels_b):
        raise KappaInputError(
            f"两位标注者样本数不一致：{len(labels_a)} != {len(labels_b)}")
    cats = list(categories)
    if len(cats) < MIN_CATEGORIES:
        raise KappaInputError("至少 2 个类别")
    if len(set(cats)) != len(cats):
        raise KappaInputError("类别列表含重复项")
    index = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    cells = [[0] * k for _ in range(k)]
    for a, b in zip(labels_a, labels_b):
        if a is None or b is None:
            raise AnnotationSchemaError("混淆矩阵不接受缺失标签（请先剔除不完整配对）")
        if a not in index or b not in index:
            raise AnnotationSchemaError(f"标签 {a!r}/{b!r} 不在类别表中")
        cells[index[a]][index[b]] += 1
    matrix = ConfusionMatrix(categories=cats, cells=cells,
                             rater_a=rater_a, rater_b=rater_b)
    matrix.validate()
    return matrix


def pair_labels(items: Sequence[AnnotationItem], rater_a: str,
                rater_b: str) -> tuple[list[str], list[str], list[str]]:
    """抽取两位标注者的完整配对，返回 (labels_a, labels_b, 被剔除的 item_id)。"""
    la: list[str] = []
    lb: list[str] = []
    dropped: list[str] = []
    for item in items:
        a = item.labels.get(rater_a)
        b = item.labels.get(rater_b)
        if a is None or b is None:
            dropped.append(item.item_id)
            continue
        la.append(a)
        lb.append(b)
    return la, lb, dropped


def _normalize_label(value: Any) -> str | None:
    """把输入标签规范化：None / 显式缺失标记 -> None，其余去空白。"""
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in MISSING_MARKERS:
        return None
    return text


def validate_annotation_matrix(raw: Any) -> AnnotationDataset:
    """校验标注矩阵 schema，并显式统计缺失值。

    严格规则：
      * 顶层必须是对象；categories/raters 必须是非空、去重、合法的字符串列表；
      * items 非空，item_id 唯一且合法；labels 必须是「标注者 -> 标签」对象；
      * labels 的键必须是 raters 的子集（不许凭空多出标注者）；
      * 非缺失标签必须属于 categories（拼写错误当作数据错误，不静默改名）；
      * missing_policy 必须显式声明为 "explicit"；
      * 缺失值（null 或缺失标记）保留为 None，并在结果里如实计数。
    """
    if not isinstance(raw, Mapping):
        raise AnnotationSchemaError("032_input 顶层必须是 JSON 对象")
    if "synthetic" in raw and not isinstance(raw["synthetic"], bool):
        raise AnnotationSchemaError("synthetic 字段必须是布尔值")

    categories_raw = raw.get("categories")
    raters_raw = raw.get("raters")
    items_raw = raw.get("items")
    if not isinstance(categories_raw, list) or not categories_raw:
        raise AnnotationSchemaError("categories 必须是非空列表")
    if not isinstance(raters_raw, list) or len(raters_raw) < 2:
        raise AnnotationSchemaError("raters 至少 2 位")
    if not isinstance(items_raw, list) or len(items_raw) < MIN_ITEMS:
        raise AnnotationSchemaError(f"items 至少 {MIN_ITEMS} 条")

    categories = [str(x) for x in categories_raw]
    raters = [str(x) for x in raters_raw]
    if len(set(categories)) != len(categories):
        raise AnnotationSchemaError("categories 含重复类别")
    if len(set(raters)) != len(raters):
        raise AnnotationSchemaError("raters 含重复标注者")
    if len(categories) < MIN_CATEGORIES:
        raise AnnotationSchemaError("类别数至少 2")
    for cat in categories:
        if not cat or not LABEL_RE.match(cat):
            raise AnnotationSchemaError(f"非法类别名 {cat!r}")
    for rater in raters:
        if not rater or not LABEL_RE.match(rater):
            raise AnnotationSchemaError(f"非法标注者名 {rater!r}")

    policy = str(raw.get("missing_policy", "")).strip()
    if policy not in MISSING_POLICIES:
        raise AnnotationSchemaError("missing_policy 必须显式声明为 'explicit'")

    values_raw = raw.get("category_values", {})
    if not isinstance(values_raw, Mapping):
        raise AnnotationSchemaError("category_values 必须是对象")
    category_values: dict[str, float] = {}
    for key, value in values_raw.items():
        if str(key) not in categories:
            raise AnnotationSchemaError(f"category_values 含未知类别 {key!r}")
        try:
            category_values[str(key)] = float(value)
        except (TypeError, ValueError) as exc:
            raise AnnotationSchemaError(
                f"category_values[{key!r}] 不是数值") from exc

    category_set = set(categories)
    rater_set = set(raters)
    seen_ids: set[str] = set()
    items: list[AnnotationItem] = []
    for position, entry in enumerate(items_raw, 1):
        if not isinstance(entry, Mapping):
            raise AnnotationSchemaError(f"第 {position} 条 items 不是对象")
        item_id = str(entry.get("item_id", ""))
        if not item_id or not ITEM_ID_RE.match(item_id):
            raise AnnotationSchemaError(f"第 {position} 条 item_id 非法：{item_id!r}")
        if item_id in seen_ids:
            raise AnnotationSchemaError(f"item_id 重复：{item_id!r}")
        seen_ids.add(item_id)
        labels_raw = entry.get("labels")
        if not isinstance(labels_raw, Mapping):
            raise AnnotationSchemaError(f"{item_id} 的 labels 必须是对象")
        labels: dict[str, str | None] = {}
        for key, value in labels_raw.items():
            name = str(key)
            if name not in rater_set:
                raise AnnotationSchemaError(f"{item_id} 含未知标注者 {name!r}")
            normalized = _normalize_label(value)
            if normalized is not None and normalized not in category_set:
                raise AnnotationSchemaError(
                    f"{item_id}/{name} 的标签 {normalized!r} 不在类别表中")
            labels[name] = normalized
        for rater in raters:
            labels.setdefault(rater, None)
        items.append(AnnotationItem(item_id=item_id, labels=labels,
                                    source=str(entry.get("source", "input"))))

    return AnnotationDataset(
        pilot_id=str(raw.get("pilot_id", "")),
        categories=categories,
        raters=raters,
        items=items,
        missing_policy=policy,
        category_values=category_values,
        manual_reference=str(raw.get("annotation_manual_ref", "")),
        data_origin="RESEARCHER_INPUT",
    )


# ===========================================================================
# 5. 核心一致性算法（全部真实计算，含分量与边际）
# ===========================================================================


def cohen_components(matrix: ConfusionMatrix) -> dict[str, Any]:
    """Cohen's kappa 的全部分量：po、pe、行边际、列边际、总数、离对角和。"""
    matrix.validate()
    n = matrix.total()
    if n == 0:
        raise KappaInputError("混淆矩阵为空")
    k = len(matrix.categories)
    row_sums = matrix.row_sums()
    col_sums = matrix.col_sums()
    po = sum(matrix.diagonal()) / n
    pe = sum(row_sums[j] * col_sums[j] for j in range(k)) / (n * n)
    off_diagonal = n - sum(matrix.diagonal())
    return {
        "n": n,
        "k": k,
        "po": po,
        "pe": pe,
        "row_sums": row_sums,
        "col_sums": col_sums,
        "row_props": [x / n for x in row_sums],
        "col_props": [x / n for x in col_sums],
        "off_diagonal": off_diagonal,
        "cell_props": [[matrix.cells[i][j] / n for j in range(k)]
                       for i in range(k)],
    }


def cohen_kappa_from_matrix(matrix: ConfusionMatrix) -> float:
    """未加权 Cohen's kappa = (po - pe)/(1 - pe)。

    已知参考：经典 2x2 列联表 [[20,5],[10,65]] -> 0.625。
    """
    c = cohen_components(matrix)
    po, pe = c["po"], c["pe"]
    if abs(1.0 - pe) < 1e-12:
        if abs(po - 1.0) < 1e-12:
            return 1.0
        raise KappaNumericalError("pe==1 且 po<1，kappa 未定义")
    return (po - pe) / (1.0 - pe)


def cohen_kappa(labels_a: Sequence[str], labels_b: Sequence[str],
                categories: Sequence[str]) -> float:
    """由两段标签直接算 Cohen's kappa（固定类别顺序）。"""
    return cohen_kappa_from_matrix(
        build_confusion_matrix(labels_a, labels_b, categories))


def weighted_kappa_disagreement(matrix: ConfusionMatrix, kind: str) -> float:
    """加权 kappa（分歧权重形式）：kappa_w = 1 - Do/De。

    Do = Σ w_ij n_ij / n；De = Σ w_ij (row_i * col_j) / n^2。
    """
    c = cohen_components(matrix)
    n = c["n"]
    k = c["k"]
    w = disagreement_weights(k, kind)
    cells = matrix.cells
    do = sum(w[i][j] * cells[i][j] for i in range(k) for j in range(k)) / n
    de = sum(w[i][j] * c["row_sums"][i] * c["col_sums"][j]
             for i in range(k) for j in range(k)) / (n * n)
    if de <= 0.0:
        if do <= 0.0:
            return 1.0
        raise KappaNumericalError("加权 kappa 的期望分歧 De==0 而 Do>0")
    return 1.0 - do / de


def weighted_kappa_similarity(matrix: ConfusionMatrix, kind: str) -> float:
    """加权 kappa（相似权重形式）：(po_w - pe_w)/(1 - pe_w)。

    与分歧权重形式在数学上等价，用作独立实现的互相校验。
    """
    c = cohen_components(matrix)
    n = c["n"]
    k = c["k"]
    s = similarity_weights(k, kind)
    cells = matrix.cells
    po_w = sum(s[i][j] * cells[i][j] for i in range(k) for j in range(k)) / n
    pe_w = sum(s[i][j] * c["row_sums"][i] * c["col_sums"][j]
               for i in range(k) for j in range(k)) / (n * n)
    if abs(1.0 - pe_w) < 1e-12:
        if abs(po_w - 1.0) < 1e-12:
            return 1.0
        raise KappaNumericalError("pe_w==1，加权 kappa 未定义")
    return (po_w - pe_w) / (1.0 - pe_w)


def weighted_kappa_from_matrix(matrix: ConfusionMatrix, kind: str) -> float:
    """对外统一入口：用分歧权重形式计算加权 kappa。"""
    return weighted_kappa_disagreement(matrix, kind)


def percent_agreement(matrix: ConfusionMatrix) -> float:
    """百分比一致率 = 对角线计数 / 总数。"""
    c = cohen_components(matrix)
    return c["po"]


def per_label_kappas(matrix: ConfusionMatrix) -> list[PerLabelKappa]:
    """逐标签 one-vs-rest kappa：每个类别折叠成 2x2 二值混淆矩阵。"""
    c = cohen_components(matrix)
    n = c["n"]
    k = c["k"]
    row_sums = c["row_sums"]
    col_sums = c["col_sums"]
    out: list[PerLabelKappa] = []
    for idx in range(k):
        a = matrix.cells[idx][idx]
        b = row_sums[idx] - a
        cc = col_sums[idx] - a
        d = n - a - b - cc
        binary = [[a, b], [cc, d]]
        value = cohen_kappa_from_matrix(
            ConfusionMatrix(categories=["this", "other"], cells=binary))
        out.append(PerLabelKappa(
            label=matrix.categories[idx],
            value=value,
            support=row_sums[idx] + col_sums[idx],
            binary_matrix=binary,
        ))
    return out


def fleiss_counts_from_items(items: Sequence[AnnotationItem],
                             categories: Sequence[str],
                             raters: Sequence[str]) -> tuple[list[list[int]], list[str]]:
    """由标注明细构造 Fleiss 计数矩阵；含缺失的单元显式列入 excluded。

    矩阵第 i 行第 j 列 = 第 i 个样本被判为第 j 类的标注者人数；
    被纳入的单元每行之和恒等于 len(raters)。
    """
    cats = list(categories)
    index = {c: i for i, c in enumerate(cats)}
    counts: list[list[int]] = []
    excluded: list[str] = []
    for item in items:
        if not item.is_complete_for(raters):
            excluded.append(item.item_id)
            continue
        row = [0] * len(cats)
        for rater in raters:
            value = item.labels.get(rater)
            if value is None or value not in index:
                raise AnnotationSchemaError(
                    f"{item.item_id}/{rater} 标签非法：{value!r}")
            row[index[value]] += 1
        counts.append(row)
    if not counts:
        raise KappaInputError("没有可用于 Fleiss' kappa 的完整单元")
    return counts, excluded


def fleiss_components(counts: Sequence[Sequence[int]]) -> dict[str, Any]:
    """Fleiss' kappa 的全部分量：逐项目 P_i、P_bar、p_j、P_bar_e。

    已知参考：[[3,0],[1,2]]（2 单元、3 标注者、2 类）-> kappa=0.25，
              P_i=[1, 1/3]，P_bar=2/3，p_j=[2/3, 1/3]，P_bar_e=5/9。
    """
    matrix = [[int(x) for x in row] for row in counts]
    n_subjects = len(matrix)
    if n_subjects == 0:
        raise KappaInputError("Fleiss 计数矩阵为空")
    k = len(matrix[0])
    if k < MIN_CATEGORIES:
        raise KappaInputError("Fleiss 至少 2 个类别")
    n = sum(matrix[0])
    if n < 2:
        raise KappaInputError("Fleiss 每单元标注者数至少 2")
    for row in matrix:
        if len(row) != k:
            raise KappaInputError("Fleiss 每行类别数须一致")
        if sum(row) != n:
            raise KappaInputError("Fleiss 每行标注者数须相等")
        if any(x < 0 for x in row):
            raise KappaInputError("Fleiss 计数不得为负")

    p_i: list[float] = []
    for row in matrix:
        sum_sq = sum(x * x for x in row)
        p_i.append((sum_sq - n) / (n * (n - 1)))
    p_bar = sum(p_i) / n_subjects
    total = n_subjects * n
    col_totals = [sum(matrix[i][j] for i in range(n_subjects)) for j in range(k)]
    p_j = [x / total for x in col_totals]
    p_bar_e = sum(x * x for x in p_j)
    if abs(1.0 - p_bar_e) < 1e-12:
        if abs(p_bar - 1.0) < 1e-12:
            value = 1.0
        else:
            raise KappaNumericalError("P_bar_e==1，Fleiss kappa 未定义")
    else:
        value = (p_bar - p_bar_e) / (1.0 - p_bar_e)
    return {
        "value": value,
        "p_i": p_i,
        "p_bar": p_bar,
        "p_j": p_j,
        "p_bar_e": p_bar_e,
        "col_totals": col_totals,
        "n_subjects": n_subjects,
        "n_raters": n,
        "n_categories": k,
    }


def fleiss_kappa_from_counts(counts: Sequence[Sequence[int]]) -> float:
    """Fleiss' kappa 标量值。"""
    return fleiss_components(counts)["value"]


def fleiss_pairwise_pbar(counts: Sequence[Sequence[int]]) -> float:
    """独立实现：显式枚举「同一单元内标注者两两一致」的比例，得到 P_i 均值。

    对第 i 单元，P_i = (一致的标注者对数) / C(n,2)；
    该枚举不复用 fleiss_components 的 (Σx²-n)/(n(n-1)) 闭式，
    用于交叉验证闭式实现的正确性。
    """
    out: list[float] = []
    for row in counts:
        n = sum(row)
        agreeing_pairs = sum(x * (x - 1) / 2.0 for x in row)
        total_pairs = n * (n - 1) / 2.0
        if total_pairs <= 0:
            raise KappaInputError("单元内标注者数不足")
        out.append(agreeing_pairs / total_pairs)
    return sum(out) / len(out)


def _alpha_delta_matrix(n_c: Sequence[float], metric: str,
                        categories: Sequence[str],
                        category_values: Mapping[str, float]) -> list[list[float]]:
    """Krippendorff 的距离平方矩阵 delta^2_ck。

    名义：c!=k -> 1；区间：(x_c-x_k)^2；
    序数：Krippendorff 的基于重合频数的 ordinal 度量。
    """
    k = len(n_c)
    if metric not in ALPHA_METRICS:
        raise KappaInputError(f"未知 alpha 度量 {metric!r}，可选 {ALPHA_METRICS}")
    if metric == "interval":
        for cat in categories:
            if cat not in category_values:
                raise AnnotationSchemaError(
                    f"区间度量缺少类别 {cat!r} 的数值")
        values = [float(category_values[cat]) for cat in categories]
        return [[(values[c] - values[d]) ** 2 for d in range(k)]
                for c in range(k)]
    if metric == "nominal":
        return [[0.0 if c == d else 1.0 for d in range(k)]
                for c in range(k)]
    # ordinal：delta^2_ck = ( Σ_{g=min(c,d)}^{max(c,d)} n_g - (n_c+n_d)/2 )^2
    matrix: list[list[float]] = []
    for c in range(k):
        row: list[float] = []
        for d in range(k):
            if c == d:
                row.append(0.0)
                continue
            lo, hi = min(c, d), max(c, d)
            pooled = sum(n_c[g] for g in range(lo, hi + 1))
            delta = pooled - (n_c[c] + n_c[d]) / 2.0
            row.append(delta * delta)
        matrix.append(row)
    return matrix


def krippendorff_alpha(items: Sequence[AnnotationItem],
                       categories: Sequence[str],
                       metric: str = DEFAULT_ALPHA_METRIC,
                       category_values: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Krippendorff alpha（允许单元内标注数不等 / 显式缺失）。

    重合矩阵 o_ck：对单元 u 中每一对不同的取值实例 (i,j)，
    给 o[v_i][v_j] 增加 1/(m_u-1)；n_c 为行和；n=Σ n_c。
    Do = (1/n) Σ o_ck δ²_ck；
    De = 1/(n(n-1)) Σ_{c!=d} n_c n_d δ²_ck；
    alpha = 1 - Do/De。

    已知参考（名义、2 标注者、4 单元 (0,0),(1,1),(0,1),(1,0)）：
        n_0=n_1=4, n=8, Do=0.5, De=32/56 -> alpha=0.125；
    全部错开 (0,1),(1,0),(0,1),(1,0) -> alpha=-0.75。
    """
    cats = list(categories)
    index = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    if k < MIN_CATEGORIES:
        raise KappaInputError("alpha 至少 2 个类别")
    values = dict(category_values or {})
    units: list[tuple[str, list[int]]] = []
    excluded: list[str] = []
    for item in items:
        vals: list[int] = []
        for rater in sorted(item.labels):
            value = item.labels[rater]
            if value is None:
                continue
            if value not in index:
                raise AnnotationSchemaError(
                    f"{item.item_id} 的标签 {value!r} 不在类别表中")
            vals.append(index[value])
        if len(vals) >= 2:
            units.append((item.item_id, vals))
        else:
            excluded.append(item.item_id)
    if not units:
        raise KappaInputError("没有标注数 >=2 的单元，alpha 无法计算")

    o = [[0.0] * k for _ in range(k)]
    for _, vals in units:
        m = len(vals)
        for i in range(m):
            for j in range(m):
                if i == j:
                    continue
                o[vals[i]][vals[j]] += 1.0 / (m - 1)
    n_c = [sum(o[c][d] for d in range(k)) for c in range(k)]
    n = sum(n_c)
    if n <= 1.0:
        raise KappaNumericalError("alpha 的有效取值数不足")
    delta2 = _alpha_delta_matrix(n_c, metric, cats, values)
    do = sum(o[c][d] * delta2[c][d] for c in range(k) for d in range(k)) / n
    de = sum((n_c[c] * n_c[d] - (n_c[c] if c == d else 0.0)) * delta2[c][d]
             for c in range(k) for d in range(k)) / (n * (n - 1.0))
    if de <= 0.0:
        if do <= 0.0:
            value = 1.0
        else:
            raise KappaNumericalError("De==0 且 Do>0，alpha 未定义")
    else:
        value = 1.0 - do / de
    return {
        "value": value,
        "do": do,
        "de": de,
        "n": n,
        "n_c": n_c,
        "coincidence": o,
        "units_used": len(units),
        "units_excluded": excluded,
        "metric": metric,
        "categories": cats,
    }


# ===========================================================================
# 6. 标准误、Wald CI 与确定性 bootstrap 百分位 CI
# ===========================================================================


def kappa_standard_error(matrix: ConfusionMatrix) -> float:
    """Cohen's kappa 的大样本近似标准误（delta method，自实现）。

    把 kappa 视为多项比例向量 p_ij 的光滑函数 f(p)=(po-pe)/(1-pe)。
    对单元 (a,b)：
        d f / d p_ab = [ I(a==b)*(1-pe) - (Q_a + P_b)*(1-po) ] / (1-pe)^2
    其中 P_a 为行边际比例、Q_b 为列边际比例。多项分布下：
        Var(f) = (1/n) [ Σ p_ab g_ab^2 - (Σ p_ab g_ab)^2 ]。

    已知参考（经典 2x2 [[20,5],[10,65]]，n=100）：
        g = [127/64, -63/64, -57/64, 73/64]，
        Σ p g = 1，Σ p g² = 144260/81920，
        Var = 0.00760986328125，SE = 0.0872345303262991...
    完全一致时 po=1 -> SE=0。
    """
    c = cohen_components(matrix)
    n = c["n"]
    k = c["k"]
    po, pe = c["po"], c["pe"]
    if abs(1.0 - pe) < 1e-12:
        return 0.0
    d = 1.0 - pe
    row = c["row_props"]
    col = c["col_props"]
    one_minus_po = 1.0 - po
    gradients: list[list[float]] = []
    for a in range(k):
        line: list[float] = []
        for b in range(k):
            indicator = 1.0 if a == b else 0.0
            line.append((indicator * d - (col[a] + row[b]) * one_minus_po) / (d * d))
        gradients.append(line)
    p = c["cell_props"]
    first = sum(p[a][b] * gradients[a][b] ** 2
                for a in range(k) for b in range(k))
    mean_g = sum(p[a][b] * gradients[a][b]
                 for a in range(k) for b in range(k))
    var = (first - mean_g ** 2) / n
    return math.sqrt(max(var, 0.0))


def wald_ci(value: float, se: float, z_critical: float) -> tuple[float, float]:
    """Wald 区间 [value - z*se, value + z*se]。"""
    return value - z_critical * se, value + z_critical * se


def make_statistic(kind: str,
                   categories: Sequence[str]) -> Callable[[list[str], list[str]], float]:
    """构造 bootstrap 用的统计量函数：cohen / linear / quadratic。"""
    cats = list(categories)

    def cohen_stat(sa: list[str], sb: list[str]) -> float:
        return cohen_kappa_from_matrix(
            build_confusion_matrix(sa, sb, cats))

    def weighted_stat(weight_kind: str) -> Callable[[list[str], list[str]], float]:
        def inner(sa: list[str], sb: list[str]) -> float:
            return weighted_kappa_disagreement(
                build_confusion_matrix(sa, sb, cats), weight_kind)
        return inner

    if kind == "cohen":
        return cohen_stat
    if kind == "linear":
        return weighted_stat("linear")
    if kind == "quadratic":
        return weighted_stat("quadratic")
    raise KappaInputError(f"未知 bootstrap 统计量 {kind!r}")


def bootstrap_ci(labels_a: Sequence[str], labels_b: Sequence[str],
                 statistic: Callable[[list[str], list[str]], float],
                 *, replications: int, seed: int,
                 level: float = DEFAULT_CI_LEVEL) -> dict[str, Any]:
    """固定种子的确定性有放回重抽样，返回百分位 CI。

    每次重抽对**样本索引**有放回抽取 n 个，两位标注者同步取同样的索引，
    保持配对结构。未定义的重抽样（pe==1 且 po<1）跳过并如实计数。
    """
    a = list(labels_a)
    b = list(labels_b)
    n = len(a)
    if n == 0 or n != len(b):
        raise BootstrapError("bootstrap 需要等长且非空的配对标签")
    if replications < 1:
        raise BootstrapError("bootstrap 次数必须为正")
    if not 0.0 < level < 1.0:
        raise BootstrapError("置信水平须在 (0,1)")
    rng = random.Random(int(seed))
    point = statistic(a, b)
    values: list[float] = []
    skipped = 0
    for _ in range(replications):
        idxs = [rng.randrange(n) for _ in range(n)]
        sa = [a[i] for i in idxs]
        sb = [b[i] for i in idxs]
        try:
            values.append(statistic(sa, sb))
        except KappaNumericalError:
            skipped += 1
    if not values:
        raise BootstrapError("全部重抽样统计量未定义")
    values.sort()
    alpha = 1.0 - level
    lo = percentile(values, alpha / 2.0)
    hi = percentile(values, 1.0 - alpha / 2.0)
    return {
        "point": point,
        "low": lo,
        "high": hi,
        "replications": replications,
        "valid": len(values),
        "skipped": skipped,
        "seed": int(seed),
        "level": level,
        "min": values[0],
        "max": values[-1],
    }


def z_for_level(level: float) -> float:
    """双侧置信水平对应的标准正态临界值。"""
    if not 0.0 < level < 1.0:
        raise ThresholdConfigError("置信水平须在 (0,1)")
    return normal_ppf(1.0 - (1.0 - level) / 2.0)


# ===========================================================================
# 7. 阈值判定、低一致标签识别与修订计划闭环校验
# ===========================================================================


def validate_threshold(target: float, level: float = DEFAULT_CI_LEVEL) -> None:
    """阈值必须在 (0,1]；置信水平必须在 (0,1)。"""
    if not 0.0 < float(target) <= 1.0:
        raise ThresholdConfigError(f"目标 kappa 阈值非法：{target!r}（须在 (0,1]）")
    if not 0.0 < float(level) < 1.0:
        raise ThresholdConfigError(f"置信水平非法：{level!r}")


def effective_settings(ctx: Any, raw: Mapping[str, Any]) -> dict[str, Any]:
    """解析有效参数：优先级 config.json > 可选覆盖输入 > 主输入 > 默认值。

    这一步让阈值「可被 ctx.config_value 覆盖」，同时把来源如实记录，
    便于人工复核达标线不是程序私自设定的。
    """
    configured = ctx.config_value("kappa_target_kappa", None)
    if configured is not None:
        target = float(configured)
        source = "config.json:kappa_target_kappa"
    else:
        override = ctx.optional_input(OPTIONAL_THRESHOLD_NAME, kind="json")
        if isinstance(override, Mapping) and override.get("target_kappa") is not None:
            target = float(override["target_kappa"])
            source = "optional_input:032_threshold_override.json"
        elif raw.get("target_kappa") is not None:
            target = float(raw["target_kappa"])
            source = "input:target_kappa"
        else:
            target = DEFAULT_TARGET_KAPPA
            source = "default:domain_convention"
    level = float(ctx.config_value("confidence_level", DEFAULT_CI_LEVEL))
    replications = int(ctx.config_value(
        "bootstrap_replications", DEFAULT_BOOTSTRAP_REPLICATIONS))
    base_seed = int(ctx.config_value("seed", DEFAULT_BOOTSTRAP_SEED))
    seed = base_seed + STEP_NUM * 1009
    alpha_metric = str(ctx.config_value("alpha_metric", DEFAULT_ALPHA_METRIC))
    if alpha_metric not in ALPHA_METRICS:
        alpha_metric = DEFAULT_ALPHA_METRIC
    validate_threshold(target, level)
    if replications < 1:
        raise ThresholdConfigError("bootstrap_replications 必须为正")
    return {
        "target_kappa": target,
        "threshold_source": source,
        "confidence_level": level,
        "bootstrap_replications": replications,
        "bootstrap_seed": seed,
        "alpha_metric": alpha_metric,
        "z_critical": z_for_level(level),
    }


def identify_low_agreement_labels(per_label: Sequence[PerLabelKappa],
                                  target: float) -> list[str]:
    """逐标签 kappa 低于阈值的类别 = 低一致标签（修订计划必须绑定它们）。"""
    return [p.label for p in per_label if p.value < target - 1e-12]


def parse_revision_actions(raw: Any) -> tuple[str, list[RevisionAction]]:
    """把输入里的修订计划解析成 (摘要, 动作列表)；不代写任何内容。"""
    if raw is None:
        return "", []
    if not isinstance(raw, Mapping):
        raise RevisionPlanError("revision_plan 必须是对象")
    summary = str(raw.get("summary", ""))
    actions_raw = raw.get("actions", [])
    if not isinstance(actions_raw, list):
        raise RevisionPlanError("revision_plan.actions 必须是列表")
    actions = [RevisionAction.from_dict(x) if isinstance(x, Mapping)
               else RevisionAction(action_id="", target_label="")
               for x in actions_raw]
    return summary, actions


def disagreement_records(dataset: AnnotationDataset) -> list[dict[str, Any]]:
    """逐条分歧记录：标注者两两不一致的单元，及其涉及的标签。"""
    records: list[dict[str, Any]] = []
    for item in dataset.items:
        present = item.present_labels()
        distinct = {value for _, value in present}
        if len(distinct) <= 1:
            continue
        records.append({
            "item_id": item.item_id,
            "labels": dict(item.labels),
            "n_raters_with_label": len(present),
            "n_missing": len(item.missing_raters()),
            "distinct_labels": sorted(distinct),
            "disagreeing_pairs": [
                [a, b] for i, (ra, a) in enumerate(present)
                for rb, b in present[i + 1:] if a != b
            ],
            "source": item.source,
        })
    return records


def validate_revision_plan(actions: Sequence[RevisionAction],
                           low_labels: Sequence[str],
                           dataset: AnnotationDataset) -> list[str]:
    """修订计划闭环校验，返回问题清单（空列表表示通过）。

    检查项：
      * 未超标时计划可为空；未达标时计划不得为空；
      * 每个低一致标签至少有一条绑定动作；
      * 动作字段完整（标签合法、问题/规则/责任人/时间戳/状态非空）；
      * 每条证据 item_id 必须存在、确实是分歧单元、且该标签在其中出现。
    """
    problems: list[str] = []
    index = dataset.item_index()
    categories = set(dataset.categories)
    disagreement_ids = {rec["item_id"] for rec in disagreement_records(dataset)}
    if not actions:
        problems.append("修订计划为空（未达标时必须提供）")
    for label in low_labels:
        if not any(action.target_label == label for action in actions):
            problems.append(f"低一致标签 {label!r} 没有绑定的修订动作")
    seen_action_ids: set[str] = set()
    for action in actions:
        tag = action.action_id or "<无编号>"
        if action.action_id in seen_action_ids:
            problems.append(f"动作编号重复：{tag!r}")
        seen_action_ids.add(action.action_id)
        if action.target_label not in categories:
            problems.append(f"{tag} 的目标标签 {action.target_label!r} 不在类别表中")
        if not action.issue.strip():
            problems.append(f"{tag} 缺少分歧问题描述")
        if not action.proposed_rule.strip():
            problems.append(f"{tag} 缺少拟修订规则")
        if not action.owner.strip():
            problems.append(f"{tag} 缺少责任人")
        if action.status not in REVISION_STATUSES:
            problems.append(f"{tag} 的状态 {action.status!r} 非法")
        if not action.created_at.strip():
            problems.append(f"{tag} 缺少录入时间戳")
        if not action.evidence_item_ids:
            problems.append(f"{tag} 缺少分歧证据 item_id")
        for item_id in action.evidence_item_ids:
            if item_id not in index:
                problems.append(f"{tag} 引用了不存在的 item_id {item_id!r}")
                continue
            if item_id not in disagreement_ids:
                problems.append(f"{tag} 引用的 {item_id!r} 不是分歧单元")
                continue
            if action.target_label not in index[item_id].label_set():
                problems.append(
                    f"{tag} 引用的 {item_id!r} 未出现标签 {action.target_label!r}")
    return problems


# ===========================================================================
# 8. 输入装载与整步计算
# ===========================================================================


def load_pilot_data(ctx: Any) -> dict[str, Any]:
    """装载真实录入材料；缺文件让框架抛 EvidenceError，绝不兜底。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise MissingInputError(f"{INPUT_NAME} 顶层必须是对象")
    return dict(raw)


def compute_agreement_report(dataset: AnnotationDataset,
                             raw: Mapping[str, Any],
                             settings: Mapping[str, Any],
                             *, mode: str,
                             upstream_manual_available: bool,
                             self_test_summary: Mapping[str, Any]) -> AgreementReport:
    """把标注矩阵变成完整的可复算一致性报告（不写任何研究结论）。"""
    categories = list(dataset.categories)
    raters = list(dataset.raters)
    k = len(categories)
    rater_a, rater_b = raters[0], raters[1]

    la, lb, dropped_pairs = pair_labels(dataset.items, rater_a, rater_b)
    if not la:
        raise KappaInputError("两位主标注者没有任何完整配对")
    matrix = build_confusion_matrix(la, lb, categories,
                                    rater_a=rater_a, rater_b=rater_b)
    components = cohen_components(matrix)
    n = components["n"]

    cohen_value = cohen_kappa_from_matrix(matrix)
    se = kappa_standard_error(matrix)
    z = float(settings["z_critical"])
    wald_low, wald_high = wald_ci(cohen_value, se, z)
    boot = bootstrap_ci(
        la, lb, make_statistic("cohen", categories),
        replications=int(settings["bootstrap_replications"]),
        seed=int(settings["bootstrap_seed"]),
        level=float(settings["confidence_level"]))
    mcnemar_result = mcnemar(matrix.cells[0][1], matrix.cells[1][0]) \
        if k == 2 else None

    cohen = KappaStatistic(
        method="cohen",
        value=cohen_value,
        po=components["po"],
        pe=components["pe"],
        se=se,
        z_critical=z,
        wald_low=wald_low,
        wald_high=wald_high,
        bootstrap_low=boot["low"],
        bootstrap_high=boot["high"],
        n_items=n,
        n_raters=2,
        n_categories=k,
        auxiliary={
            "row_sums": components["row_sums"],
            "col_sums": components["col_sums"],
            "row_props": components["row_props"],
            "col_props": components["col_props"],
            "off_diagonal": components["off_diagonal"],
            "bootstrap_valid": boot["valid"],
            "bootstrap_skipped": boot["skipped"],
            "bootstrap_seed": boot["seed"],
            "bootstrap_replications": boot["replications"],
            "dropped_pairs": dropped_pairs,
            "mcnemar": mcnemar_result,
        },
        notes="po/pe 与行列边际均来自输入标注矩阵；SE 为 delta-method 大样本近似",
    )

    def weighted_stat(kind: str) -> KappaStatistic:
        value = weighted_kappa_disagreement(matrix, kind)
        cross = weighted_kappa_similarity(matrix, kind)
        w = disagreement_weights(k, kind)
        boot_w = bootstrap_ci(
            la, lb, make_statistic(kind, categories),
            replications=int(settings["bootstrap_replications"]),
            seed=int(settings["bootstrap_seed"]) + (1 if kind == "quadratic" else 2),
            level=float(settings["confidence_level"]))
        return KappaStatistic(
            method=f"weighted_{kind}",
            value=value,
            po=components["po"],
            pe=components["pe"],
            z_critical=z,
            wald_low=value,
            wald_high=value,
            bootstrap_low=boot_w["low"],
            bootstrap_high=boot_w["high"],
            n_items=n,
            n_raters=2,
            n_categories=k,
            auxiliary={
                "weights": w,
                "similarity_form_check": cross,
                "form_gap": abs(value - cross),
                "bootstrap_valid": boot_w["valid"],
                "bootstrap_seed": boot_w["seed"],
            },
            notes="线性/二次分歧权重；两种等价实现互为交叉校验",
        )

    weighted_linear = weighted_stat("linear")
    weighted_quadratic = weighted_stat("quadratic")

    fleiss = None
    fleiss_excluded: list[str] = []
    if len(raters) >= MIN_RATERS_FOR_FLEISS:
        counts, fleiss_excluded = fleiss_counts_from_items(
            dataset.items, categories, raters)
        fc = fleiss_components(counts)
        pairwise = fleiss_pairwise_pbar(counts)
        fleiss = KappaStatistic(
            method="fleiss",
            value=fc["value"],
            po=fc["p_bar"],
            pe=fc["p_bar_e"],
            n_items=fc["n_subjects"],
            n_raters=fc["n_raters"],
            n_categories=fc["n_categories"],
            auxiliary={
                "p_i": fc["p_i"],
                "p_j": fc["p_j"],
                "p_bar_pairwise_enumeration": pairwise,
                "counts": counts,
                "col_totals": fc["col_totals"],
                "excluded_items": fleiss_excluded,
            },
            notes="逐项目 P_i 与均值 P_bar 由计数矩阵真实计算",
        )

    metric = str(settings["alpha_metric"])
    alpha = krippendorff_alpha(dataset.items, categories,
                               metric=metric,
                               category_values=dataset.category_values)
    krippendorff = KappaStatistic(
        method=f"krippendorff_{metric}",
        value=alpha["value"],
        po=alpha["do"],
        pe=alpha["de"],
        n_items=alpha["units_used"],
        n_raters=len(raters),
        n_categories=k,
        auxiliary={
            "do": alpha["do"],
            "de": alpha["de"],
            "n": alpha["n"],
            "n_c": alpha["n_c"],
            "coincidence": alpha["coincidence"],
            "units_excluded": alpha["units_excluded"],
            "metric": metric,
        },
        notes="重合矩阵 + 名义/序数/区间距离；单元内标注数可不等（显式缺失）",
    )

    per_label = per_label_kappas(matrix)
    target = float(settings["target_kappa"])
    met_target = bool(cohen_value >= target - 1e-12)
    low_labels = identify_low_agreement_labels(per_label, target)
    summary, actions = parse_revision_actions(raw.get("revision_plan"))
    problems = validate_revision_plan(actions, low_labels, dataset) \
        if not met_target else []
    if not met_target and problems:
        raise RevisionPlanError(
            "Cohen's kappa 未达阈值且修订计划未通过闭环校验：\n  - "
            + "\n  - ".join(problems[:12]))

    spec = spec_of(STEP_NUM)
    report = AgreementReport(
        step=STEP_NUM,
        slug=SLUG,
        schema_version=SCHEMA_VERSION,
        spec_duty=spec.duty,
        spec_acceptance=spec.acceptance,
        generated_at=io.utc_now_iso(),
        mode=mode,
        data_origin=dataset.data_origin,
        upstream_manual_available=upstream_manual_available,
        input={
            "pilot_id": dataset.pilot_id,
            "categories": categories,
            "category_values": dict(dataset.category_values),
            "raters": raters,
            "missing_policy": dataset.missing_policy,
            "manual_reference": dataset.manual_reference,
            "n_items": dataset.n_items(),
            "n_missing": dataset.n_missing(),
            "n_categories": k,
            "n_raters": len(raters),
            "items": [item.to_dict() for item in dataset.items],
        },
        cohen=cohen,
        weighted_linear=weighted_linear,
        weighted_quadratic=weighted_quadratic,
        fleiss=fleiss,
        krippendorff=krippendorff,
        percent_agreement=percent_agreement(matrix),
        confusion=matrix,
        per_label=per_label,
        threshold={
            "target_kappa": target,
            "threshold_source": str(settings["threshold_source"]),
            "confidence_level": float(settings["confidence_level"]),
            "z_critical": z,
            "bootstrap_replications": int(settings["bootstrap_replications"]),
            "bootstrap_seed": int(settings["bootstrap_seed"]),
            "alpha_metric": metric,
        },
        decision={
            "primary_statistic": "cohen",
            "met_target": met_target,
            "comparison": f"{cohen_value:.6f} vs {target:.6f}",
            "low_agreement_labels": low_labels,
            "revision_required": not met_target,
        },
        revision_plan={
            "summary": summary,
            "actions": [a.to_dict() for a in actions],
            "validation_problems": problems,
            "low_agreement_labels": low_labels,
        },
        human_review={
            "requires_human": True,
            "program_role": "compute_statistics_and_validate_plan_structure",
            "signoff_state": "pending_human_confirmation",
            "statement": "程序不批准修订计划、不替人评审；达标结论仅供人工复核",
        },
        self_test=dict(self_test_summary),
    )
    return report


# ===========================================================================
# 9. 多格式产物渲染（JSON / Markdown / TXT / CSV / JSONL）
# ===========================================================================


def _fmt(value: float) -> str:
    return f"{value:.6f}"


def render_markdown(report: AgreementReport) -> str:
    """一致性报告（Markdown）：只渲染真实计算值与输入内容，不写结论。"""
    lines: list[str] = [
        "# 步骤 032 · 标注者间一致性试点报告",
        "",
        f"> 步骤规格：{report.spec_duty}",
        f"> 验收标准：{report.spec_acceptance}",
        f"> 数据来源：{report.data_origin}（合成自检材料不代表研究结论）",
        f"> 生成时间(UTC)：{report.generated_at}；模式：{report.mode}",
        f"> 上游 031 手册产物可用：{'是' if report.upstream_manual_available else '否'}",
        "",
        "## 1. 输入概览",
        "",
    ]
    inp = report.input
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["pilot_id", inp.get("pilot_id", "")],
         ["类别（有序）", ", ".join(inp.get("categories", []))],
         ["标注者", ", ".join(inp.get("raters", []))],
         ["单元数", inp.get("n_items", 0)],
         ["显式缺失标注数", inp.get("n_missing", 0)],
         ["缺失处理策略", inp.get("missing_policy", "")],
         ["标注手册引用", inp.get("manual_reference", "")]]))
    lines.append("")
    lines.append("## 2. 主结果：Cohen's kappa（双标注者）")
    lines.append("")
    c = report.cohen
    if c is not None:
        lines.append(io.markdown_table(
            ["量", "值"],
            [["观察一致率 po", _fmt(c.po)],
             ["期望一致率 pe", _fmt(c.pe)],
             ["Cohen's kappa", _fmt(c.value)],
             ["大样本近似 SE", _fmt(c.se)],
             ["z 临界值", _fmt(c.z_critical)],
             ["Wald 95% CI 下界", _fmt(c.wald_low)],
             ["Wald 95% CI 上界", _fmt(c.wald_high)],
             ["bootstrap CI 下界", _fmt(c.bootstrap_low)],
             ["bootstrap CI 上界", _fmt(c.bootstrap_high)],
             ["样本数", c.n_items],
             ["类别数", c.n_categories]]))
        lines.append("")
        lines.append("行边际：" + ", ".join(
            str(x) for x in c.auxiliary.get("row_sums", [])))
        lines.append("")
        lines.append("列边际：" + ", ".join(
            str(x) for x in c.auxiliary.get("col_sums", [])))
        lines.append("")
        mcn = c.auxiliary.get("mcnemar")
        if isinstance(mcn, Mapping):
            lines.append("McNemar 边际同质性检验（仅 2 类时计算）："
                         f"chi2={_fmt(float(mcn['chi2']))}，"
                         f"p={_fmt(float(mcn['p_value']))}")
            lines.append("")
    else:
        lines.append("未提供双标注者完整配对。")
        lines.append("")

    lines.append("## 3. 加权 kappa（有序类别）")
    lines.append("")
    wrows = []
    for stat in (report.weighted_linear, report.weighted_quadratic):
        if stat is None:
            continue
        wrows.append([stat.method, _fmt(stat.value),
                      _fmt(stat.bootstrap_low), _fmt(stat.bootstrap_high),
                      _fmt(float(stat.auxiliary.get("form_gap", 0.0)))])
    lines.append(io.markdown_table(
        ["方法", "kappa", "bootstrap 下界", "bootstrap 上界", "两实现之差"],
        wrows if wrows else [["-", "-", "-", "-", "-"]]))
    lines.append("")
    lines.append("线性分歧权重矩阵：" + str(
        (report.weighted_linear.auxiliary.get("weights", [])
         if report.weighted_linear else [])))
    lines.append("")
    lines.append("二次分歧权重矩阵：" + str(
        (report.weighted_quadratic.auxiliary.get("weights", [])
         if report.weighted_quadratic else [])))
    lines.append("")

    lines.append("## 4. Fleiss' kappa（>=3 标注者）与 Krippendorff alpha")
    lines.append("")
    arows: list[list[Any]] = []
    if report.fleiss is not None:
        f = report.fleiss
        arows.append(["fleiss", _fmt(f.value), _fmt(f.po), _fmt(f.pe),
                      f.n_items, f.n_raters])
        p_i = f.auxiliary.get("p_i", [])
        lines.append("逐项目 P_i：" + ", ".join(_fmt(float(x)) for x in p_i))
        lines.append("")
        lines.append("P_i 均值（闭式）：" + _fmt(f.po)
                     + "；P_i 均值（两两枚举交叉验证）："
                     + _fmt(float(f.auxiliary.get("p_bar_pairwise_enumeration", 0.0))))
        lines.append("")
        lines.append("类别边际 p_j：" + ", ".join(
            _fmt(float(x)) for x in f.auxiliary.get("p_j", [])))
        lines.append("")
        lines.append("因缺失被排除出 Fleiss 的单元：" + str(
            f.auxiliary.get("excluded_items", [])))
        lines.append("")
    if report.krippendorff is not None:
        a = report.krippendorff
        arows.append([a.method, _fmt(a.value), _fmt(a.po), _fmt(a.pe),
                      a.n_items, a.n_raters])
    lines.append(io.markdown_table(
        ["方法", "值", "观察量/Do/P_bar", "期望量/De/P_bar_e", "单元数", "标注者数"],
        arows if arows else [["-", "-", "-", "-", 0, 0]]))
    lines.append("")

    lines.append("## 5. 混淆矩阵、百分比一致率与逐标签 kappa")
    lines.append("")
    if report.confusion is not None:
        cm = report.confusion
        head = ["A \\ B"] + list(cm.categories) + ["行和"]
        body = []
        for i, row in enumerate(cm.cells):
            body.append([cm.categories[i]] + list(row) + [sum(row)])
        body.append(["列和"] + cm.col_sums() + [cm.total()])
        lines.append(io.markdown_table(head, body))
        lines.append("")
    lines.append("百分比一致率：" + _fmt(report.percent_agreement))
    lines.append("")
    lines.append(io.markdown_table(
        ["标签", "one-vs-rest kappa", "支持数", "2x2 二值矩阵"],
        [[p.label, _fmt(p.value), p.support, str(p.binary_matrix)]
         for p in report.per_label]))
    lines.append("")

    lines.append("## 6. 达标判定与修订计划")
    lines.append("")
    th = report.threshold
    dec = report.decision
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["目标 kappa 阈值", _fmt(float(th.get("target_kappa", 0.0)))],
         ["阈值来源", th.get("threshold_source", "")],
         ["置信水平", _fmt(float(th.get("confidence_level", 0.0)))],
         ["bootstrap 次数", th.get("bootstrap_replications", 0)],
         ["固定种子", th.get("bootstrap_seed", 0)],
         ["比较", dec.get("comparison", "")],
         ["是否达标", "是" if dec.get("met_target") else "否"],
         ["低一致标签", ", ".join(dec.get("low_agreement_labels", [])) or "（无）"]]))
    lines.append("")
    plan = report.revision_plan
    lines.append("修订计划摘要：" + str(plan.get("summary", "") or "（未提供）"))
    lines.append("")
    actions = plan.get("actions", [])
    if actions:
        lines.append(io.markdown_table(
            ["编号", "绑定标签", "问题描述", "拟修订规则", "证据 item_id",
             "责任人", "状态", "时间戳"],
            [[a.get("action_id", ""), a.get("target_label", ""),
              a.get("issue", ""), a.get("proposed_rule", ""),
              ", ".join(a.get("evidence_item_ids", [])),
              a.get("owner", ""), a.get("status", ""),
              a.get("created_at", "")] for a in actions]))
    else:
        lines.append("修订计划动作：无（仅当达标时允许为空）。")
    lines.append("")
    lines.append("修订计划闭环校验问题：" + str(plan.get("validation_problems", [])))
    lines.append("")
    lines.append("## 7. 数据血缘与人工复核声明")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["数据来源", report.data_origin],
         ["上游 031 手册可用", str(report.upstream_manual_available)],
         ["人工参与", str(report.human_review.get("requires_human", True))],
         ["程序角色", report.human_review.get("program_role", "")],
         ["签核状态", report.human_review.get("signoff_state", "")],
         ["声明", report.human_review.get("statement", "")]]))
    lines.append("")
    lines.append("## 8. 口径说明")
    lines.append("")
    lines.append("- kappa 数值与置信区间均由本模块纯标准库实现计算；"
                 "自检合成材料仅用于验证代码路径，不构成科研证据。")
    lines.append("- 程序只把结果推进到「待人工复核」，达标结论与修订计划"
                 "均需研究者在后续步骤确认。")
    lines.append("")
    return "\n".join(lines)


def render_summary_text(report: AgreementReport) -> str:
    """纯文本摘要，便于终端/邮件快速查看。"""
    c = report.cohen
    lines = [
        "STEP 032 interannotator_pilot - agreement summary",
        f"pilot_id: {report.input.get('pilot_id', '')}",
        f"mode: {report.mode}  origin: {report.data_origin}",
        f"items: {report.input.get('n_items', 0)}  "
        f"missing_labels: {report.input.get('n_missing', 0)}  "
        f"categories: {','.join(report.input.get('categories', []))}",
    ]
    if c is not None:
        lines.extend([
            f"cohen_kappa: {_fmt(c.value)}  po: {_fmt(c.po)}  pe: {_fmt(c.pe)}",
            f"se: {_fmt(c.se)}  wald_ci: [{_fmt(c.wald_low)}, {_fmt(c.wald_high)}]",
            f"bootstrap_ci: [{_fmt(c.bootstrap_low)}, {_fmt(c.bootstrap_high)}]",
        ])
    for stat in (report.weighted_linear, report.weighted_quadratic,
                 report.fleiss, report.krippendorff):
        if stat is not None:
            lines.append(f"{stat.method}: {_fmt(stat.value)}")
    lines.append(f"percent_agreement: {_fmt(report.percent_agreement)}")
    lines.append(f"target_kappa: {_fmt(float(report.threshold.get('target_kappa', 0.0)))}"
                 f"  source: {report.threshold.get('threshold_source', '')}")
    lines.append(f"met_target: {report.decision.get('met_target', False)}")
    lines.append("low_agreement_labels: "
                 + ",".join(report.decision.get("low_agreement_labels", [])))
    lines.append("revision_plan_validation_problems: "
                 + str(report.revision_plan.get("validation_problems", [])))
    lines.append("human_signoff: "
                 + str(report.human_review.get("signoff_state", "")))
    return "\n".join(lines) + "\n"


def render_confusion_rows(report: AgreementReport) -> list[dict[str, Any]]:
    """混淆矩阵 + 边际 + 逐标签 kappa 的 CSV 行。"""
    rows: list[dict[str, Any]] = []
    if report.confusion is None:
        return rows
    cm = report.confusion
    k = len(cm.categories)
    for i in range(k):
        for j in range(k):
            rows.append({
                "record_type": "cell",
                "row_label": cm.categories[i],
                "col_label": cm.categories[j],
                "count": cm.cells[i][j],
                "metric": "",
                "value": "",
                "rater_a": cm.rater_a,
                "rater_b": cm.rater_b,
            })
    for i, value in enumerate(cm.row_sums()):
        rows.append({
            "record_type": "row_marginal", "row_label": cm.categories[i],
            "col_label": "", "count": value, "metric": "row_sum",
            "value": value, "rater_a": cm.rater_a, "rater_b": cm.rater_b,
        })
    for j, value in enumerate(cm.col_sums()):
        rows.append({
            "record_type": "col_marginal", "row_label": "",
            "col_label": cm.categories[j], "count": value, "metric": "col_sum",
            "value": value, "rater_a": cm.rater_a, "rater_b": cm.rater_b,
        })
    for p in report.per_label:
        rows.append({
            "record_type": "per_label_kappa",
            "row_label": p.label, "col_label": "one_vs_rest",
            "count": p.support, "metric": "kappa",
            "value": round(p.value, 12), "rater_a": cm.rater_a,
            "rater_b": cm.rater_b,
        })
    return rows


def render_weight_rows(report: AgreementReport) -> list[dict[str, Any]]:
    """线性/二次分歧权重矩阵的逐元素 CSV 行。"""
    rows: list[dict[str, Any]] = []
    if report.confusion is None:
        return rows
    cats = report.confusion.categories
    k = len(cats)
    linear = linear_disagreement_weights(k)
    quadratic = quadratic_disagreement_weights(k)
    for i in range(k):
        for j in range(k):
            rows.append({
                "row_label": cats[i],
                "col_label": cats[j],
                "row_index": i,
                "col_index": j,
                "linear_weight": round(linear[i][j], 12),
                "quadratic_weight": round(quadratic[i][j], 12),
                "similarity_linear": round(1.0 - linear[i][j], 12),
                "similarity_quadratic": round(1.0 - quadratic[i][j], 12),
            })
    return rows


def render_disagreement_records(dataset: AnnotationDataset) -> list[dict[str, Any]]:
    """分歧清单（JSONL）：逐条记录标签、分歧对与缺失数量。"""
    return disagreement_records(dataset)


def build_verification_record(report: AgreementReport) -> dict[str, Any]:
    """独立复算记录：从主产物的原始标注重建统计量并与产出值比对。

    该函数不读取主产物文件，只使用报告对象里的输入明细，
    因此可作为「换一条代码路径重算」的核验材料。
    """
    payload = report.to_dict()
    inp = payload["input"]
    categories = [str(x) for x in inp["categories"]]
    raters = [str(x) for x in inp["raters"]]
    items = [AnnotationItem.from_dict(x) for x in inp["items"]]
    la, lb, _ = pair_labels(items, raters[0], raters[1])
    matrix = build_confusion_matrix(la, lb, categories,
                                    rater_a=raters[0], rater_b=raters[1])
    recomputed_cohen = cohen_kappa_from_matrix(matrix)
    recomputed_po = cohen_components(matrix)["po"]
    recomputed_linear = weighted_kappa_disagreement(matrix, "linear")
    recomputed_quadratic = weighted_kappa_disagreement(matrix, "quadratic")
    recomputed_percent = percent_agreement(matrix)
    stored = payload["cohen"] or {}
    checks = {
        "cohen_matches": abs(recomputed_cohen - float(stored.get("value", 0.0))) < 1e-9,
        "po_matches": abs(recomputed_po - float(stored.get("po", 0.0))) < 1e-9,
        "weighted_linear_matches": abs(
            recomputed_linear
            - float((payload["weighted_linear"] or {}).get("value", 0.0))) < 1e-9,
        "weighted_quadratic_matches": abs(
            recomputed_quadratic
            - float((payload["weighted_quadratic"] or {}).get("value", 0.0))) < 1e-9,
        "percent_agreement_matches": abs(
            recomputed_percent - float(payload["percent_agreement"])) < 1e-9,
        "confusion_total_matches": matrix.total() == len(la),
    }
    return {
        "generated_at": io.utc_now_iso(),
        "method": "recompute_from_raw_items_in_report",
        "recomputed": {
            "cohen": recomputed_cohen,
            "po": recomputed_po,
            "weighted_linear": recomputed_linear,
            "weighted_quadratic": recomputed_quadratic,
            "percent_agreement": recomputed_percent,
            "confusion_total": matrix.total(),
            "n_pairs": len(la),
        },
        "checks": checks,
        "all_checks_passed": all(checks.values()),
    }


# ===========================================================================
# 10. 内嵌确定性自测（>=40 用例，含已知参考值）
# ===========================================================================


def _case(name: str, actual: Any, expected: Any,
          *, tolerance: float = 1e-9) -> dict[str, Any]:
    """构造一条自测用例；数值用容差比较，其余用精确比较。"""
    if (isinstance(actual, (int, float)) and not isinstance(actual, bool)
            and isinstance(expected, (int, float)) and not isinstance(expected, bool)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(fn: Callable[[], Any], exc_type: type[BaseException]) -> bool:
    try:
        fn()
    except exc_type:
        return True
    return False


class _ThresholdProbe:
    """自测专用的最小上下文替身：只暴露 config_value / optional_input。"""

    def __init__(self, mapping: Mapping[str, Any] | None = None,
                 override: Any = None) -> None:
        self.mapping = dict(mapping or {})
        self.override = override

    def config_value(self, key: str, default: Any = None) -> Any:
        return self.mapping.get(key, default)

    def optional_input(self, name: str, *, kind: str = "json") -> Any:
        return self.override


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件/网络的确定性用例；参考值均在注释中给出推导。"""
    cases: list[dict[str, Any]] = []

    # ---- 规格与常量 ----
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSON))
    cases.append(_case("default_target", DEFAULT_TARGET_KAPPA, 0.7))
    cases.append(_case("weight_kinds", list(WEIGHT_KINDS),
                       ["linear", "quadratic"]))
    cases.append(_case("alpha_metrics", list(ALPHA_METRICS),
                       ["nominal", "ordinal", "interval"]))

    # ---- 数值内核：已知参考值 ----
    cases.append(_case("log_gamma_5", log_gamma(5.0),
                       math.log(24.0), tolerance=1e-12))
    cases.append(_case("log_gamma_half", log_gamma(0.5),
                       0.5 * math.log(math.pi), tolerance=1e-12))
    cases.append(_case("gamma_p_1_1", regularized_gamma(1.0, 1.0),
                       1.0 - math.exp(-1.0), tolerance=1e-12))
    cases.append(_case("erf_zero", erf(0.0), 0.0, tolerance=1e-12))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96),
                       0.9750021048517795, tolerance=1e-11))
    cases.append(_case("normal_cdf_neg196", normal_cdf(-1.96),
                       0.024997895148220435, tolerance=1e-11))
    cases.append(_case("normal_cdf_16448536", normal_cdf(1.6448536269514722),
                       0.95, tolerance=1e-10))
    cases.append(_case("normal_ppf_975", normal_ppf(0.975),
                       1.959963984540054, tolerance=1e-10))
    cases.append(_case("normal_ppf_025", normal_ppf(0.025),
                       -1.959963984540054, tolerance=1e-10))
    cases.append(_case("normal_ppf_half", normal_ppf(0.5), 0.0,
                       tolerance=1e-12))
    cases.append(_case("normal_ppf_cdf_roundtrip",
                       normal_ppf(normal_cdf(0.7)), 0.7, tolerance=1e-10))
    cases.append(_case("chi2_sf_critical", chi2_sf(3.841458820694124, 1),
                       0.05, tolerance=1e-10))
    cases.append(_case("chi2_sf_one", chi2_sf(1.0, 1),
                       0.31731050786291415, tolerance=1e-10))
    cases.append(_case("chi2_sf_zero", chi2_sf(0.0, 1), 1.0,
                       tolerance=1e-12))
    cases.append(_case("chi2_df1_identity", chi2_sf(2.0, 1),
                       2.0 * normal_cdf(-math.sqrt(2.0)), tolerance=1e-9))
    mcn = mcnemar(5, 10)
    cases.append(_case("mcnemar_chi2", mcn["chi2"], 16.0 / 15.0,
                       tolerance=1e-12))
    cases.append(_case("mcnemar_p_identity", mcn["p_value"],
                       chi2_sf(16.0 / 15.0, 1), tolerance=1e-12))
    cases.append(_case("mcnemar_p_range",
                       0.29 < mcn["p_value"] < 0.32, True))
    cases.append(_case("percentile_mid", percentile([0, 1, 2, 3, 4], 0.5),
                       2.0, tolerance=1e-12))
    cases.append(_case("percentile_interp", percentile([0, 10], 0.25),
                       2.5, tolerance=1e-12))
    cases.append(_case("percentile_low_edge", percentile([0, 10], 0.0), 0.0))
    cases.append(_case("percentile_high_edge", percentile([0, 10], 1.0), 10.0))

    # ---- 权重矩阵：已知参考值 ----
    cases.append(_case("linear_weights_row0", linear_disagreement_weights(3)[0],
                       [0.0, 0.5, 1.0]))
    cases.append(_case("quadratic_weights_row0",
                       quadratic_disagreement_weights(3)[0],
                       [0.0, 0.25, 1.0]))
    q4 = quadratic_disagreement_weights(4)
    cases.append(_case("weights_diag_zero",
                       all(q4[i][i] == 0.0 for i in range(4)), True))
    cases.append(_case("weights_symmetric",
                       all(q4[i][j] == q4[j][i]
                           for i in range(4) for j in range(4)), True))
    cases.append(_case("similarity_diag_one",
                       similarity_weights(3, "linear")[2][2], 1.0))
    cases.append(_case("weights_unknown_kind_raises",
                       _raises(lambda: disagreement_weights(3, "cubic"),
                               KappaInputError), True))

    # ---- Cohen's kappa：经典 2x2 已知参考值 ----
    classic = ConfusionMatrix(categories=["0", "1"],
                              cells=[[20, 5], [10, 65]])
    cc = cohen_components(classic)
    cases.append(_case("cohen_classic_2x2", cohen_kappa_from_matrix(classic),
                       0.625, tolerance=1e-12))
    cases.append(_case("cohen_classic_po", cc["po"], 0.85, tolerance=1e-12))
    cases.append(_case("cohen_classic_pe", cc["pe"], 0.6, tolerance=1e-12))
    cases.append(_case("cohen_classic_row_sums", cc["row_sums"], [25, 75]))
    cases.append(_case("cohen_classic_col_sums", cc["col_sums"], [30, 70]))
    # 精确重建 [[20,5],[10,65]]：20 个 (0,0)、5 个 (0,1)、
    # 10 个 (1,0)、65 个 (1,1)；b 中 0 共 30 个、1 共 70 个。
    la = [0] * 25 + [1] * 75
    lb = ([0] * 20 + [1] * 5 + [0] * 10 + [1] * 65)
    cats2 = ["0", "1"]
    la_s = [cats2[x] for x in la]
    lb_s = [cats2[x] for x in lb]
    cases.append(_case("cohen_from_labels", cohen_kappa(la_s, lb_s, cats2),
                       0.625, tolerance=1e-12))
    cases.append(_case("cohen_perfect",
                       cohen_kappa(["0", "1", "1", "0"],
                                   ["0", "1", "1", "0"], cats2), 1.0,
                       tolerance=1e-12))
    # A 全 0、B 一半 0 一半 1：矩阵 [[2,2],[0,0]] -> po=0.5, pe=0.5 -> kappa=0
    chance = ConfusionMatrix(categories=cats2, cells=[[2, 2], [0, 0]])
    cases.append(_case("cohen_chance_zero", cohen_kappa_from_matrix(chance),
                       0.0, tolerance=1e-12))
    inverse = ConfusionMatrix(categories=cats2, cells=[[0, 5], [5, 0]])
    cases.append(_case("cohen_negative_one", cohen_kappa_from_matrix(inverse),
                       -1.0, tolerance=1e-12))
    degenerate = ConfusionMatrix(categories=cats2, cells=[[5, 0], [0, 5]])
    cases.append(_case("cohen_degenerate_one",
                       cohen_kappa_from_matrix(degenerate), 1.0,
                       tolerance=1e-12))
    cases.append(_case("cohen_nonsquare_raises",
                       _raises(lambda: cohen_kappa_from_matrix(
                           ConfusionMatrix(categories=["0", "1"],
                                           cells=[[1, 2, 3], [4, 5, 6]])),
                               KappaInputError), True))

    # ---- 3x3 手工推导参考值 ----
    # 矩阵 [[10,2,0],[1,8,1],[0,2,6]]：n=30，行和 [12,10,8]，列和 [11,12,7]
    # po=24/30，pe=308/900 -> kappa=(720-308)/(900-308)=412/592=103/148
    # 线性：Do=3/30，De=382/900 -> kappa=1-90/382=146/191
    # 二次：Do=1.5/30，De=277/900 -> kappa=1-45/277=232/277
    m3 = ConfusionMatrix(categories=["a", "b", "c"],
                         cells=[[10, 2, 0], [1, 8, 1], [0, 2, 6]])
    cases.append(_case("cohen_3x3_unweighted",
                       cohen_kappa_from_matrix(m3), 103.0 / 148.0,
                       tolerance=1e-12))
    cases.append(_case("weighted_linear_3x3",
                       weighted_kappa_disagreement(m3, "linear"),
                       146.0 / 191.0, tolerance=1e-12))
    cases.append(_case("weighted_quadratic_3x3",
                       weighted_kappa_disagreement(m3, "quadratic"),
                       232.0 / 277.0, tolerance=1e-12))
    cases.append(_case("weighted_linear_2x2_equals_cohen",
                       weighted_kappa_disagreement(classic, "linear"),
                       0.625, tolerance=1e-12))
    cases.append(_case("weighted_quadratic_2x2_equals_cohen",
                       weighted_kappa_disagreement(classic, "quadratic"),
                       0.625, tolerance=1e-12))
    cases.append(_case("weighted_form_linear_equivalent",
                       weighted_kappa_disagreement(m3, "linear"),
                       weighted_kappa_similarity(m3, "linear"),
                       tolerance=1e-12))
    cases.append(_case("weighted_form_quadratic_equivalent",
                       weighted_kappa_disagreement(m3, "quadratic"),
                       weighted_kappa_similarity(m3, "quadratic"),
                       tolerance=1e-12))

    # ---- Fleiss' kappa：教科书式闭式参考值 ----
    # [[3,0],[1,2]]：P_i=[1,1/3]，P_bar=2/3，p_j=[2/3,1/3]，P_bar_e=5/9
    # kappa=(2/3-5/9)/(1-5/9)=0.25
    fm = [[3, 0], [1, 2]]
    fc = fleiss_components(fm)
    cases.append(_case("fleiss_known_025", fleiss_kappa_from_counts(fm),
                       0.25, tolerance=1e-12))
    cases.append(_case("fleiss_p_i", fc["p_i"],
                       [1.0, 1.0 / 3.0], tolerance=1e-12))
    cases.append(_case("fleiss_p_bar", fc["p_bar"], 2.0 / 3.0,
                       tolerance=1e-12))
    cases.append(_case("fleiss_p_j", fc["p_j"],
                       [2.0 / 3.0, 1.0 / 3.0], tolerance=1e-12))
    cases.append(_case("fleiss_p_bar_e", fc["p_bar_e"], 5.0 / 9.0,
                       tolerance=1e-12))
    cases.append(_case("fleiss_pairwise_pbar_matches",
                       fleiss_pairwise_pbar(fm), fc["p_bar"],
                       tolerance=1e-12))
    cases.append(_case("fleiss_perfect",
                       fleiss_kappa_from_counts([[3, 0], [0, 3]]), 1.0,
                       tolerance=1e-12))
    cases.append(_case("fleiss_balanced_negative",
                       fleiss_kappa_from_counts([[1, 1, 1], [1, 1, 1]]),
                       -0.5, tolerance=1e-12))
    cases.append(_case("fleiss_row_sum_mismatch_raises",
                       _raises(lambda: fleiss_kappa_from_counts([[3, 0], [1, 1]]),
                               KappaInputError), True))

    # ---- Krippendorff alpha：手工推导参考值 ----
    def unit(item_id: str, *labels: str) -> AnnotationItem:
        return AnnotationItem(item_id=item_id,
                              labels={f"r{i + 1}": v
                                      for i, v in enumerate(labels)})

    alpha_cats = ["0", "1", "2"]
    perfect_items = [unit("U1", "0", "0"), unit("U2", "1", "1"),
                     unit("U3", "2", "2")]
    cases.append(_case("alpha_perfect",
                       krippendorff_alpha(perfect_items, alpha_cats)["value"],
                       1.0, tolerance=1e-12))
    mixed_items = [unit("U1", "0", "0"), unit("U2", "1", "1"),
                   unit("U3", "0", "1"), unit("U4", "1", "0")]
    mixed = krippendorff_alpha(mixed_items, ["0", "1"])
    cases.append(_case("alpha_mixed_0125", mixed["value"], 0.125,
                       tolerance=1e-12))
    cases.append(_case("alpha_mixed_do", mixed["do"], 0.5,
                       tolerance=1e-12))
    cases.append(_case("alpha_mixed_de", mixed["de"], 32.0 / 56.0,
                       tolerance=1e-12))
    all_off = [unit("U1", "0", "1"), unit("U2", "1", "0"),
               unit("U3", "0", "1"), unit("U4", "1", "0")]
    cases.append(_case("alpha_all_disagree",
                       krippendorff_alpha(all_off, ["0", "1"])["value"],
                       -0.75, tolerance=1e-12))
    # 三类别：名义 vs 区间度量不同（区间把 (0,2) 的距离记为 4）
    # 单元 (0,1),(1,0),(0,2),(2,0)：名义 alpha=-2/5，区间 alpha=-13/22
    spread = [unit("U1", "0", "1"), unit("U2", "1", "0"),
              unit("U3", "0", "2"), unit("U4", "2", "0")]
    val_map = {"0": 0.0, "1": 1.0, "2": 2.0}
    nominal_spread = krippendorff_alpha(spread, alpha_cats, "nominal")["value"]
    interval_spread = krippendorff_alpha(
        spread, alpha_cats, "interval", val_map)["value"]
    ordinal_spread = krippendorff_alpha(
        spread, alpha_cats, "ordinal", val_map)["value"]
    cases.append(_case("alpha_nominal_spread", nominal_spread, -2.0 / 5.0,
                       tolerance=1e-12))
    cases.append(_case("alpha_interval_spread", interval_spread,
                       -13.0 / 22.0, tolerance=1e-12))
    cases.append(_case("alpha_ordinal_in_range",
                       -1.0 - 1e-9 <= ordinal_spread <= 1.0 + 1e-9, True))
    # 单值单元应被排除（不参与重合矩阵）
    with_missing = mixed_items + [unit("U5", "0", None)]
    alpha_missing = krippendorff_alpha(with_missing, ["0", "1"])
    cases.append(_case("alpha_excludes_single_value_unit",
                       "U5" in alpha_missing["units_excluded"], True))

    # ---- 逐标签 kappa、百分比一致率、混淆矩阵 ----
    cases.append(_case("percent_agreement_classic",
                       percent_agreement(classic), 0.85, tolerance=1e-12))
    pl = per_label_kappas(classic)
    cases.append(_case("per_label_count", len(pl), 2))
    cases.append(_case("per_label_2x2_first", pl[0].value, 0.625,
                       tolerance=1e-12))
    cases.append(_case("per_label_2x2_second", pl[1].value, 0.625,
                       tolerance=1e-12))
    cases.append(_case("per_label_binary_sums",
                       sum(sum(row) for row in pl[0].binary_matrix), 100))
    cases.append(_case("confusion_total", classic.total(), 100))
    cases.append(_case("confusion_row_col_consistent",
                       sum(classic.row_sums()) == sum(classic.col_sums()),
                       True))

    # ---- SE / Wald CI：delta method 手工推导参考值 ----
    cases.append(_case("se_classic", kappa_standard_error(classic),
                       math.sqrt(0.00760986328125), tolerance=1e-11))
    perfect = ConfusionMatrix(categories=cats2, cells=[[20, 0], [0, 30]])
    cases.append(_case("se_perfect_zero", kappa_standard_error(perfect),
                       0.0, tolerance=1e-12))
    low, high = wald_ci(0.625, math.sqrt(0.00760986328125),
                        normal_ppf(0.975))
    cases.append(_case("wald_ci_contains_point", low <= 0.625 <= high, True))
    cases.append(_case("wald_ci_width",
                       high - low,
                       2.0 * normal_ppf(0.975)
                       * math.sqrt(0.00760986328125), tolerance=1e-11))
    cases.append(_case("z_critical_95", z_for_level(0.95),
                       1.959963984540054, tolerance=1e-10))

    # ---- bootstrap：确定性与覆盖性 ----
    ba = [cats2[0]] * 10 + [cats2[1]] * 10
    bb = ([cats2[0]] * 8 + [cats2[1]] * 2
          + [cats2[0]] * 2 + [cats2[1]] * 8)
    stat = make_statistic("cohen", cats2)
    b1 = bootstrap_ci(ba, bb, stat, replications=400, seed=7, level=0.95)
    b2 = bootstrap_ci(ba, bb, stat, replications=400, seed=7, level=0.95)
    cases.append(_case("bootstrap_deterministic_low", b1["low"], b2["low"],
                       tolerance=1e-12))
    cases.append(_case("bootstrap_deterministic_high", b1["high"], b2["high"],
                       tolerance=1e-12))
    cases.append(_case("bootstrap_contains_point",
                       b1["low"] <= b1["point"] <= b1["high"], True))
    cases.append(_case("bootstrap_has_width", b1["high"] > b1["low"], True))
    cases.append(_case("bootstrap_valid_count",
                       b1["valid"] + b1["skipped"], 400))
    identical = bootstrap_ci(["0"] * 8, ["0"] * 8, stat,
                             replications=50, seed=11)
    cases.append(_case("bootstrap_all_identical", identical["low"], 1.0,
                       tolerance=1e-12))

    # ---- 阈值与修订计划 ----
    cases.append(_case("threshold_valid", validate_threshold(0.7), None))
    cases.append(_case("threshold_zero_raises",
                       _raises(lambda: validate_threshold(0.0),
                               ThresholdConfigError), True))
    cases.append(_case("threshold_above_one_raises",
                       _raises(lambda: validate_threshold(1.2),
                               ThresholdConfigError), True))
    probe = _ThresholdProbe({"seed": 100, "bootstrap_replications": 300,
                             "confidence_level": 0.9,
                             "kappa_target_kappa": 0.75})
    settings = effective_settings(probe, {"target_kappa": 0.6})
    cases.append(_case("config_override_wins", settings["target_kappa"], 0.75))
    cases.append(_case("config_override_source",
                       settings["threshold_source"],
                       "config.json:kappa_target_kappa"))
    cases.append(_case("config_override_seed",
                       settings["bootstrap_seed"], 100 + STEP_NUM * 1009))
    probe2 = _ThresholdProbe({"seed": 5, "bootstrap_replications": 10},
                             override={"target_kappa": 0.65})
    cases.append(_case("optional_override_used",
                       effective_settings(probe2, {})["target_kappa"], 0.65))
    cases.append(_case("input_target_used",
                       effective_settings(_ThresholdProbe(),
                                          {"target_kappa": 0.6})["target_kappa"],
                       0.6))
    cases.append(_case("default_target_used",
                       effective_settings(_ThresholdProbe(), {})["target_kappa"],
                       0.7))
    low_labels = identify_low_agreement_labels(
        [PerLabelKappa("a", 0.5), PerLabelKappa("b", 0.9)], 0.7)
    cases.append(_case("low_labels_identified", low_labels, ["a"]))

    # ---- schema 校验 ----
    good_raw = {
        "synthetic": True,
        "notice": "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE",
        "categories": ["x", "y"],
        "raters": ["r1", "r2"],
        "missing_policy": "explicit",
        "items": [
            {"item_id": "A1", "labels": {"r1": "x", "r2": "x"}},
            {"item_id": "A2", "labels": {"r1": "y", "r2": None}},
        ],
    }
    ds = validate_annotation_matrix(good_raw)
    cases.append(_case("schema_valid_dataset", ds.n_items(), 2))
    cases.append(_case("schema_explicit_missing", ds.n_missing(), 1))
    cases.append(_case("schema_missing_marker",
                       _normalize_label("N/A") is None, True))
    bad_label = json.loads(json.dumps(good_raw))
    bad_label["items"][0]["labels"]["r1"] = "unknown"
    cases.append(_case("schema_unknown_label_raises",
                       _raises(lambda: validate_annotation_matrix(bad_label),
                               AnnotationSchemaError), True))
    dup = json.loads(json.dumps(good_raw))
    dup["items"][1]["item_id"] = "A1"
    cases.append(_case("schema_duplicate_id_raises",
                       _raises(lambda: validate_annotation_matrix(dup),
                               AnnotationSchemaError), True))
    no_policy = json.loads(json.dumps(good_raw))
    no_policy.pop("missing_policy")
    cases.append(_case("schema_missing_policy_raises",
                       _raises(lambda: validate_annotation_matrix(no_policy),
                               AnnotationSchemaError), True))

    # ---- 修订计划闭环 ----
    plan_ds = AnnotationDataset(
        pilot_id="P", categories=["x", "y"], raters=["r1", "r2"],
        items=[AnnotationItem("A1", {"r1": "x", "r2": "y"}),
               AnnotationItem("A2", {"r1": "x", "r2": "x"})])
    good_action = RevisionAction(
        action_id="R1", target_label="x", issue="边界不清",
        proposed_rule="明确 x 的判定边界", evidence_item_ids=["A1"],
        owner="标注负责人", status="open", created_at="2026-11-15")
    cases.append(_case("plan_valid", validate_revision_plan(
        [good_action], ["x"], plan_ds), []))
    cases.append(_case("plan_empty_not_met", bool(validate_revision_plan(
        [], ["x"], plan_ds)), True))
    cases.append(_case("plan_unbound_label", bool(validate_revision_plan(
        [good_action], ["y"], plan_ds)), True))
    bad_evidence = RevisionAction.from_dict(good_action.to_dict())
    bad_evidence.evidence_item_ids = ["A2"]
    cases.append(_case("plan_evidence_not_disagreement",
                       any("不是分歧单元" in p for p in
                           validate_revision_plan([bad_evidence], ["x"], plan_ds)),
                       True))

    # ---- dataclass JSON 往返一致（7 个模型） ----
    cases.append(_case("roundtrip_annotation_item",
                       AnnotationItem.from_dict(ds.items[1].to_dict()).to_dict(),
                       ds.items[1].to_dict()))
    cases.append(_case("roundtrip_annotation_dataset",
                       AnnotationDataset.from_dict(ds.to_dict()).to_dict(),
                       ds.to_dict()))
    cases.append(_case("roundtrip_confusion",
                       ConfusionMatrix.from_dict(classic.to_dict()).to_dict(),
                       classic.to_dict()))
    kstat = KappaStatistic(method="cohen", value=0.625, po=0.85, pe=0.6,
                           se=0.0872, auxiliary={"row_sums": [25, 75]})
    cases.append(_case("roundtrip_kappa_statistic",
                       KappaStatistic.from_dict(kstat.to_dict()).to_dict(),
                       kstat.to_dict()))
    cases.append(_case("roundtrip_per_label",
                       PerLabelKappa.from_dict(pl[0].to_dict()).to_dict(),
                       pl[0].to_dict()))
    cases.append(_case("roundtrip_revision_action",
                       RevisionAction.from_dict(good_action.to_dict()).to_dict(),
                       good_action.to_dict()))
    full = AgreementReport(
        cohen=kstat, confusion=classic, per_label=pl,
        threshold={"target_kappa": 0.7},
        decision={"met_target": False},
        revision_plan={"actions": [good_action.to_dict()]},
        self_test={"total": 3, "passed": 3})
    cases.append(_case("roundtrip_agreement_report",
                       AgreementReport.from_dict(full.to_dict()).to_dict(),
                       full.to_dict()))
    cases.append(_case("json_text_roundtrip",
                       json.loads(json.dumps(full.to_dict(), ensure_ascii=False)),
                       full.to_dict()))

    # ---- 渲染函数 ----
    md = render_markdown(full)
    cases.append(_case("markdown_has_cohen_value",
                       "0.625000" in md, True))
    cases.append(_case("markdown_has_acceptance",
                       "验收标准" in md, True))
    txt = render_summary_text(full)
    cases.append(_case("summary_text_has_kappa",
                       "cohen_kappa" in txt, True))
    csv_rows = render_confusion_rows(full)
    cases.append(_case("confusion_csv_rows", len(csv_rows),
                       4 + 2 + 2 + 2))
    weight_rows = render_weight_rows(full)
    cases.append(_case("weight_csv_rows", len(weight_rows), 4))
    dis = render_disagreement_records(plan_ds)
    cases.append(_case("disagreement_records_count", len(dis), 1))
    cases.append(_case("disagreement_pair",
                       dis[0]["disagreeing_pairs"], [["x", "y"]]))

    # ---- 完整报告对象（用自测内置小矩阵） ----
    small_raw = {
        "categories": ["x", "y"],
        "raters": ["r1", "r2"],
        "missing_policy": "explicit",
        "items": [
            {"item_id": f"S{i}", "labels": {"r1": a, "r2": b}}
            for i, (a, b) in enumerate(
                zip(["x"] * 6 + ["y"] * 4, ["x"] * 5 + ["y"] * 5), 1)
        ],
        "target_kappa": 0.7,
        "revision_plan": {
            "summary": "达到阈值，无需修订",
            "actions": [],
        },
    }
    small_ds = validate_annotation_matrix(small_raw)
    small_settings = effective_settings(_ThresholdProbe(), small_raw)
    small_report = compute_agreement_report(
        small_ds, small_raw, small_settings, mode="selftest",
        upstream_manual_available=False,
        self_test_summary={"total": 3, "passed": 3})
    cases.append(_case("small_report_met_target",
                       small_report.decision["met_target"], True))
    cases.append(_case("small_report_cohen_in_range",
                       -1.0 <= small_report.cohen.value <= 1.0, True))
    verify = build_verification_record(small_report)
    cases.append(_case("verification_all_passed",
                       verify["all_checks_passed"], True))
    cases.append(_case("verification_recomputed_cohen",
                       verify["recomputed"]["cohen"],
                       small_report.cohen.value, tolerance=1e-12))
    cases.append(_case("report_roundtrip_full",
                       AgreementReport.from_dict(
                           small_report.to_dict()).to_dict(),
                       small_report.to_dict()))

    return cases


# ===========================================================================
# 11. 步骤实现：Step032
# ===========================================================================


class Step032(Step):
    """032 interannotator_pilot：真实计算标注者间一致性并校验修订计划。"""

    SPEC_NUM = 32  # 与 steps_data.py 的 num=32 对应（审计按字面量校验）
    requires_human = True
    description = ("从标注矩阵真实计算 Cohen's / Fleiss / 加权 kappa、"
                   "Krippendorff alpha、置信区间与逐标签一致性，"
                   "并按阈值给出达标判定与修订计划闭环校验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.raw: dict[str, Any] = {}
        self.dataset: AnnotationDataset | None = None
        self.settings: dict[str, Any] = {}
        self.report: AgreementReport | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_manual_available = False

    def _load(self) -> None:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.raw = load_pilot_data(self.ctx)
        self.dataset = validate_annotation_matrix(self.raw)
        self.dataset.data_origin = ("SYNTHETIC_SELFTEST"
                                    if self.ctx.is_selftest
                                    else "RESEARCHER_INPUT")
        # 可选上游：031 标注手册。缺失不作失败，只如实记录可用性。
        manual = self.ctx.upstream(UPSTREAM_MANUAL_NUM, optional=True)
        self.upstream_manual_available = manual is not None
        self.settings = effective_settings(self.ctx, self.raw)

    def _compute(self) -> None:
        assert self.dataset is not None
        self.selftest_results = self_test()
        self.report = compute_agreement_report(
            self.dataset, self.raw, self.settings,
            mode=self.ctx.mode,
            upstream_manual_available=self.upstream_manual_available,
            self_test_summary={
                "total": len(self.selftest_results),
                "passed": sum(1 for c in self.selftest_results if c["passed"]),
            })

    def _write(self) -> list[Path]:
        assert self.report is not None
        assert self.dataset is not None
        store = self.store
        written: list[Path] = []
        payload = self.report.to_dict()
        written.append(store.write_json(ARTIFACT_JSON, payload))
        written.append(store.write_text(ARTIFACT_MD,
                                        render_markdown(self.report)))
        written.append(store.write_text(ARTIFACT_SUMMARY_TXT,
                                        render_summary_text(self.report)))
        written.append(store.write_csv(
            ARTIFACT_CONFUSION_CSV, render_confusion_rows(self.report),
            fieldnames=["record_type", "row_label", "col_label", "count",
                        "metric", "value", "rater_a", "rater_b"]))
        written.append(store.write_csv(
            ARTIFACT_WEIGHTS_CSV, render_weight_rows(self.report),
            fieldnames=["row_label", "col_label", "row_index", "col_index",
                        "linear_weight", "quadratic_weight",
                        "similarity_linear", "similarity_quadratic"]))
        written.append(store.write_jsonl(
            ARTIFACT_DISAGREEMENTS_JSONL,
            render_disagreement_records(self.dataset)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, build_verification_record(self.report)))
        return written

    def run(self) -> StepResult:
        self._load()
        self._compute()
        written = self._write()
        assert self.report is not None
        report = self.report
        cohen = report.cohen
        return self.ctx.result(
            artifacts=written,
            metrics={
                "cohen_kappa": cohen.value if cohen else None,
                "weighted_linear_kappa": (report.weighted_linear.value
                                          if report.weighted_linear else None),
                "weighted_quadratic_kappa": (report.weighted_quadratic.value
                                             if report.weighted_quadratic else None),
                "fleiss_kappa": (report.fleiss.value
                                 if report.fleiss else None),
                "krippendorff_alpha": (report.krippendorff.value
                                       if report.krippendorff else None),
                "percent_agreement": report.percent_agreement,
                "target_kappa": report.threshold.get("target_kappa"),
                "met_target": report.decision.get("met_target"),
                "low_agreement_labels": report.decision.get(
                    "low_agreement_labels", []),
                "n_items": report.input.get("n_items", 0),
                "n_missing": report.input.get("n_missing", 0),
                "self_test_passed": report.self_test.get("passed", 0),
                "self_test_total": report.self_test.get("total", 0),
                "upstream_031_available": report.upstream_manual_available,
                "data_origin": report.data_origin,
            },
            note=("一致性统计由纯标准库真实计算；达标判定基于输入/配置阈值，"
                  "未达标时校验修订计划与低一致标签绑定；结论待人工复核"),
        )

    def _checks(self) -> list[Check]:
        """把 032 的验收标准逐条转成基于产物内容的复核断言。"""
        checks: list[Check] = []
        main_path = self.store.resolve(ARTIFACT_JSON)
        if not main_path.is_file():
            return [Check("main_artifact_readable", False,
                          "主产物 032_kappa.json 不存在", ARTIFACT_JSON)]
        payload = io.read_json(main_path)
        checks.append(Check(
            "main_artifact_readable",
            isinstance(payload, Mapping)
            and int(payload.get("step", 0)) == STEP_NUM
            and str(payload.get("slug", "")) == SLUG,
            "主产物可解析且步骤编号/标识正确", ARTIFACT_JSON))

        inp = payload.get("input", {})
        categories = [str(x) for x in inp.get("categories", [])]
        raters = [str(x) for x in inp.get("raters", [])]
        items = [AnnotationItem.from_dict(x) for x in inp.get("items", [])]
        checks.append(Check(
            "raw_items_present_for_recompute",
            len(items) >= MIN_ITEMS and len(categories) >= MIN_CATEGORIES
            and len(raters) >= 2,
            f"产物内保留 {len(items)} 条原始标注供独立复算", ARTIFACT_JSON))

        la, lb, dropped = pair_labels(items, raters[0], raters[1])
        matrix = build_confusion_matrix(la, lb, categories,
                                        rater_a=raters[0], rater_b=raters[1])
        comp = cohen_components(matrix)
        cohen_payload = payload.get("cohen") or {}
        recomputed = cohen_kappa_from_matrix(matrix)
        checks.append(Check(
            "cohen_recomputed_matches_artifact",
            abs(recomputed - float(cohen_payload.get("value", 0.0))) < 1e-9,
            f"独立复算 kappa={recomputed:.6f}，产物记录 "
            f"{float(cohen_payload.get('value', 0.0)):.6f}", ARTIFACT_JSON))
        checks.append(Check(
            "cohen_po_pe_consistent",
            abs(comp["po"] - float(cohen_payload.get("po", 0.0))) < 1e-9
            and abs(comp["pe"] - float(cohen_payload.get("pe", 0.0))) < 1e-9
            and abs(recomputed - (comp["po"] - comp["pe"])
                    / (1.0 - comp["pe"])) < 1e-9,
            f"po={comp['po']:.6f}, pe={comp['pe']:.6f} 与 (po-pe)/(1-pe) 自洽",
            ARTIFACT_JSON))
        checks.append(Check(
            "cohen_in_valid_range",
            -1.0 - 1e-9 <= recomputed <= 1.0 + 1e-9,
            f"kappa 处于 [-1,1]：{recomputed:.6f}", ARTIFACT_JSON))
        checks.append(Check(
            "marginals_consistent",
            comp["row_sums"] == list(cohen_payload.get(
                "auxiliary", {}).get("row_sums", []))
            and comp["col_sums"] == list(cohen_payload.get(
                "auxiliary", {}).get("col_sums", []))
            and matrix.total() == len(la),
            f"行和 {comp['row_sums']} 列和 {comp['col_sums']} 总数 "
            f"{matrix.total()}", ARTIFACT_CONFUSION_CSV))

        lin_key = "weighted_linear"
        quad_key = "weighted_quadratic"
        lin_val = weighted_kappa_disagreement(matrix, "linear")
        quad_val = weighted_kappa_disagreement(matrix, "quadratic")
        lin_payload = payload.get(lin_key) or {}
        quad_payload = payload.get(quad_key) or {}
        checks.append(Check(
            "weighted_kappas_recomputed",
            bool(lin_payload) and bool(quad_payload)
            and abs(lin_val - float(lin_payload.get("value", 0.0))) < 1e-9
            and abs(quad_val - float(quad_payload.get("value", 0.0))) < 1e-9
            and -1.0 - 1e-9 <= lin_val <= 1.0 + 1e-9
            and -1.0 - 1e-9 <= quad_val <= 1.0 + 1e-9,
            f"线性 {lin_val:.6f} / 二次 {quad_val:.6f} 复算一致",
            ARTIFACT_WEIGHTS_CSV))
        checks.append(Check(
            "weighted_two_forms_agree",
            abs(lin_val - float(lin_payload.get(
                "auxiliary", {}).get("similarity_form_check", 0.0))) < 1e-9
            and abs(quad_val - float(quad_payload.get(
                "auxiliary", {}).get("similarity_form_check", 0.0))) < 1e-9,
            "分歧权重形式与相似权重形式互相校验通过", ARTIFACT_JSON))

        fleiss_payload = payload.get("fleiss")
        if isinstance(fleiss_payload, Mapping):
            counts = fleiss_payload.get("auxiliary", {}).get("counts", [])
            fc = fleiss_components(counts)
            checks.append(Check(
                "fleiss_components_consistent",
                len(fc["p_i"]) == int(fleiss_payload.get("n_items", 0))
                and abs(fc["p_bar"] - float(fleiss_payload.get("po", 0.0))) < 1e-9
                and abs(fc["p_bar_e"] - float(fleiss_payload.get("pe", 0.0))) < 1e-9
                and abs(fc["value"] - float(fleiss_payload.get("value", 0.0))) < 1e-9
                and -1.0 - 1e-9 <= fc["value"] <= 1.0 + 1e-9
                and abs(fc["p_bar"] - fleiss_pairwise_pbar(counts)) < 1e-9,
                f"Fleiss kappa={fc['value']:.6f}，P_i 共 {len(fc['p_i'])} 项",
                ARTIFACT_JSON))
        else:
            checks.append(Check(
                "fleiss_components_consistent",
                len(raters) < MIN_RATERS_FOR_FLEISS,
                "标注者不足 3 人，按设计不计算 Fleiss kappa", ARTIFACT_JSON))

        alpha_payload = payload.get("krippendorff") or {}
        alpha_aux = alpha_payload.get("auxiliary", {})
        do = float(alpha_aux.get("do", 0.0))
        de = float(alpha_aux.get("de", 0.0))
        checks.append(Check(
            "krippendorff_recomputed_from_do_de",
            bool(alpha_payload)
            and abs(float(alpha_payload.get("value", 0.0))
                    - (1.0 - do / de if de > 0 else 1.0)) < 1e-9
            and -1.0 - 1e-9 <= float(alpha_payload.get("value", 0.0)) <= 1.0 + 1e-9,
            f"alpha 由 Do={do:.6f} / De={de:.6f} 复算一致", ARTIFACT_JSON))

        checks.append(Check(
            "percent_agreement_matches_diagonal",
            abs(float(payload.get("percent_agreement", 0.0))
                - comp["po"]) < 1e-9,
            f"百分比一致率 {comp['po']:.6f} 等于对角线比例",
            ARTIFACT_CONFUSION_CSV))
        per_label_payload = payload.get("per_label", [])
        checks.append(Check(
            "per_label_complete_and_valid",
            len(per_label_payload) == len(categories)
            and all(-1.0 - 1e-9 <= float(p.get("value", 0.0)) <= 1.0 + 1e-9
                    for p in per_label_payload)
            and all(sum(sum(row) for row in p.get("binary_matrix", []))
                    == matrix.total() for p in per_label_payload),
            f"逐标签 kappa 共 {len(per_label_payload)} 项，均与类别数一致",
            ARTIFACT_CONFUSION_CSV))

        se = float(cohen_payload.get("se", 0.0))
        z = float(cohen_payload.get("z_critical", 0.0))
        value = float(cohen_payload.get("value", 0.0))
        wald_low = float(cohen_payload.get("wald_low", 0.0))
        wald_high = float(cohen_payload.get("wald_high", 0.0))
        checks.append(Check(
            "se_and_wald_ci_valid",
            se >= 0.0
            and abs(wald_low - (value - z * se)) < 1e-9
            and abs(wald_high - (value + z * se)) < 1e-9
            and wald_low <= value <= wald_high
            and wald_high > wald_low,
            f"SE={se:.6f}，Wald CI [{wald_low:.6f}, {wald_high:.6f}]",
            ARTIFACT_JSON))
        checks.append(Check(
            "se_recomputed_matches_artifact",
            abs(kappa_standard_error(matrix) - se) < 1e-9,
            "delta-method 标准误独立复算一致", ARTIFACT_JSON))

        threshold = payload.get("threshold", {})
        seed = int(threshold.get("bootstrap_seed", 0))
        reps = int(threshold.get("bootstrap_replications", 0))
        level = float(threshold.get("confidence_level", 0.95))
        boot = bootstrap_ci(la, lb, make_statistic("cohen", categories),
                            replications=reps, seed=seed, level=level)
        boot_low = float(cohen_payload.get("bootstrap_low", 0.0))
        boot_high = float(cohen_payload.get("bootstrap_high", 0.0))
        checks.append(Check(
            "bootstrap_ci_deterministic",
            abs(boot["low"] - boot_low) < 1e-9
            and abs(boot["high"] - boot_high) < 1e-9,
            f"固定种子 {seed} 重抽 {reps} 次，百分位 CI 复算一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "bootstrap_ci_contains_point",
            boot_low <= value <= boot_high and boot_high > boot_low,
            f"bootstrap CI [{boot_low:.6f}, {boot_high:.6f}] 覆盖点估计",
            ARTIFACT_JSON))

        target = float(threshold.get("target_kappa", 0.0))
        checks.append(Check(
            "threshold_recorded_and_valid",
            0.0 < target <= 1.0
            and bool(threshold.get("threshold_source", ""))
            and 0.0 < level < 1.0 and reps >= 1,
            f"阈值 {target:.4f}，来源 {threshold.get('threshold_source', '')}",
            ARTIFACT_JSON))
        decision = payload.get("decision", {})
        met = bool(decision.get("met_target", False))
        checks.append(Check(
            "decision_consistent_with_threshold",
            met == (value >= target - 1e-12),
            f"判定 met_target={met}，比较 {decision.get('comparison', '')}",
            ARTIFACT_JSON))

        plan = payload.get("revision_plan", {})
        actions = plan.get("actions", [])
        problems = plan.get("validation_problems", [])
        low_labels = list(decision.get("low_agreement_labels", []))
        if met:
            plan_ok = bool(problems) is False
        else:
            bound = {a.get("target_label", "") for a in actions}
            plan_ok = (bool(actions) and not problems
                       and all(label in bound for label in low_labels))
        checks.append(Check(
            "revision_plan_binding_valid",
            plan_ok,
            ("达标：无需修订计划且无校验问题" if met else
             f"未达标：{len(actions)} 条动作绑定 {len(low_labels)} 个低一致标签，"
             f"校验问题 {len(problems)} 条"),
            ARTIFACT_JSON))
        evidence_ok = True
        index = {item.item_id: item for item in items}
        disagree_ids = {rec["item_id"]
                        for rec in render_disagreement_records(
                            AnnotationDataset(pilot_id="", categories=categories,
                                              raters=raters, items=items))}
        for action in actions:
            for item_id in action.get("evidence_item_ids", []):
                if item_id not in index or item_id not in disagree_ids:
                    evidence_ok = False
        checks.append(Check(
            "revision_evidence_closed_loop",
            evidence_ok and (met or bool(actions)),
            "每条修订证据均指向真实存在的分歧单元",
            ARTIFACT_DISAGREEMENTS_JSONL))

        declared_missing = int(inp.get("n_missing", 0))
        actual_missing = sum(len(item.missing_raters()) for item in items)
        checks.append(Check(
            "missing_values_explicitly_accounted",
            declared_missing == actual_missing,
            f"显式缺失 {declared_missing} 个，逐条清点 {actual_missing} 个",
            ARTIFACT_JSON))
        checks.append(Check(
            "dropped_pairs_recorded",
            list(cohen_payload.get("auxiliary", {}).get("dropped_pairs", []))
            == dropped,
            f"不完整配对 {len(dropped)} 条已如实记录", ARTIFACT_JSON))

        aux_paths = [ARTIFACT_MD, ARTIFACT_SUMMARY_TXT,
                     ARTIFACT_CONFUSION_CSV, ARTIFACT_WEIGHTS_CSV,
                     ARTIFACT_DISAGREEMENTS_JSONL, ARTIFACT_SELFTEST,
                     ARTIFACT_VERIFICATION]
        existing = [name for name in aux_paths if self.store.exists(name)]
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CONFUSION_CSV)) \
            if self.store.exists(ARTIFACT_CONFUSION_CSV) else []
        weight_rows = io.read_csv(self.store.resolve(ARTIFACT_WEIGHTS_CSV)) \
            if self.store.exists(ARTIFACT_WEIGHTS_CSV) else []
        jsonl_rows = io.read_jsonl(
            self.store.resolve(ARTIFACT_DISAGREEMENTS_JSONL)) \
            if self.store.exists(ARTIFACT_DISAGREEMENTS_JSONL) else []
        checks.append(Check(
            "multiformat_artifacts_parseable",
            len(existing) == len(aux_paths)
            and len(csv_rows) > 0
            and len(weight_rows) == len(categories) ** 2
            and isinstance(jsonl_rows, list),
            f"7 个辅助产物齐全且 CSV/JSONL 可解析："
            f"混淆 {len(csv_rows)} 行 / 权重 {len(weight_rows)} 行",
            ARTIFACT_CONFUSION_CSV))

        selftest_payload = io.read_json(
            self.store.resolve(ARTIFACT_SELFTEST)) \
            if self.store.exists(ARTIFACT_SELFTEST) else {}
        checks.append(Check(
            "self_test_all_passed",
            int(selftest_payload.get("total", 0)) >= 40
            and int(selftest_payload.get("passed", 0))
            == int(selftest_payload.get("total", 0)),
            f"内嵌自测 {selftest_payload.get('passed', 0)}"
            f"/{selftest_payload.get('total', 0)} 通过",
            ARTIFACT_SELFTEST))
        verification = io.read_json(
            self.store.resolve(ARTIFACT_VERIFICATION)) \
            if self.store.exists(ARTIFACT_VERIFICATION) else {}
        checks.append(Check(
            "verification_recompute_all_passed",
            bool(verification.get("all_checks_passed", False))
            and all(bool(x) for x in verification.get("checks", {}).values()),
            "独立复算记录全部通过", ARTIFACT_VERIFICATION))
        md_text = self.store.read_text(ARTIFACT_MD) \
            if self.store.exists(ARTIFACT_MD) else ""
        checks.append(Check(
            "report_contains_all_key_values",
            bool(md_text)
            and f"{value:.6f}" in md_text
            and (f"{float((payload.get('fleiss') or {}).get('value', 0.0)):.6f}"
                 in md_text)
            and f"{target:.6f}" in md_text
            and report_acceptance_text() in md_text,
            "Markdown 报告含 kappa 数值与原始验收标准", ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


def report_acceptance_text() -> str:
    """返回规格中的验收标准文本，供报告渲染与断言共用。"""
    return spec_of(STEP_NUM).acceptance


STEP_CLASS = Step032


# ===========================================================================
# 12. 独立 CLI
# ===========================================================================


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 032 interannotator_pilot：标注一致性统计与达标判定")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测及其通过状态")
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
