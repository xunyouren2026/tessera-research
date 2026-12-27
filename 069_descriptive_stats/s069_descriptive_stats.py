# -*- coding: utf-8 -*-
"""步骤 069/100 · descriptive_stats（描述统计）。

规格（唯一来源：项目根 steps_data.py 的 num=69 条目，本模块不复制假规格）：
    职责  : 描述统计：准确率 / 召回率 / 拒答率 / 幻觉率
    输入  : 057 / 058（本实现从 ``069_input.json`` 读取逐观测数值材料）
    输出  : 描述统计表
    产物  : outputs/069_descriptive.csv
    验收  : 主指标 + 分布同报；样本量透明；不选择性报告子集

本模块做的是一件真实、有限、可验证的软件工作：**把"多分组 / 多指标 /
逐观测数值（含缺失值）"转成一套纯标准库计算、可复算、可追溯、带程序化
验收的描述统计表**。对每个"分组 × 指标"单元、以及每个指标的"整体"单元，
程序计算中心趋势、离散、分布形态、异常值明细、正态性统计量与均值置信区间，
并把点估计与分布描述写在同一行，同时逐行声明样本量。

三条验收标准如何被程序化落实（而非口号）：
    * 主指标 + 分布同报：每个报告单元必须同时具备点估计列（mean / median）
      与一整组分布描述列（极值、分位数、IQR、方差/标准差、MAD、偏度、
      峰度、超额峰度、两类异常值计数、Jarque-Bera、bootstrap CI）。
      ``distribution_completeness_audit()`` 逐行核对这些列是否齐全且非空，
      任一单元缺任一分布字段即判该单元不合格，并列出缺失字段。
    * 样本量透明：每行给出 N / 有效 N / 缺失数，``conservation_audit()``
      逐行复算 N == 有效 N + 缺失数，且有效 N > 0。
    * 不选择性报告子集：``coverage_audit()`` 把"输入里实际出现的全部
      分组 × 指标组合、全部分组、全部指标"与"产物里实际报告的集合"做集合
      差集比对；差集非空即判不合格并逐条列出被隐藏项。程序结构上无条件
      遍历全部输入单元，不做任何"只报 favorable 子集"的过滤。

本模块明确不做、也绝不伪装做的事：
    * 不替研究者挑选"好看"的指标或分组。输入有几个 (分组, 指标) 组合就报几个。
    * 不写死任何统计量或研究结论。所有数值由 ``selftest_inputs/069_input.json``
      （自检）/ ``inputs/069_input.json``（真实）逐观测实时算出；缺输入即由
      框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把"格式合法"说成"已查证"，不把合成自检材料说成科研证据；报告显式
      写出数据来源（SYNTHETIC_SELFTEST / RESEARCHER_INPUT）。
    * 不代替假设检验（那是步骤 070 的职责），本步只做描述与分布刻画。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外只依赖 Python 标准库。分位数（type-7 线性插值）、
总体/样本方差、偏度/峰度（含无偏调整）、MAD、IQR、变异系数、两类异常值检测、
Lanczos log-gamma / 正则化不完全 gamma / erf / 正态 CDF / 卡方生存函数、
Jarque-Bera 统计量与 p 值、固定种子 bootstrap 均值置信区间、集合覆盖审计、
多格式渲染与确定性自测，全部在本文件内真实实现，可直接单跑：

    python 069_descriptive_stats/s069_descriptive_stats.py --self-test
    python 069_descriptive_stats/s069_descriptive_stats.py --list-tests
    python 069_descriptive_stats/s069_descriptive_stats.py --selftest
    python -m research_agent run 069 --selftest
"""
from __future__ import annotations

import argparse
import csv
import io as _io
import json
import math
import random
import re
import sys
import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（069_descriptive_stats/），不是 Python 包。
# 加入项目根，使 `python 069_descriptive_stats/s069_descriptive_stats.py --self-test`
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
# 0. 常量、编译期正则与方法学默认参数
#    所有方法学参数都能被 ctx.config_value(key, default) 覆盖，允许枚举集合。
# ---------------------------------------------------------------------------

STEP_NUM = 69
SLUG = "descriptive_stats"

ARTIFACT_CSV = "069_descriptive.csv"
ARTIFACT_JSON = "069_descriptive.json"
ARTIFACT_JSONL = "069_descriptive.jsonl"
ARTIFACT_MD = "069_distribution_report.md"
ARTIFACT_VERIFICATION = "069_verification.json"
ARTIFACT_SELFTEST = "069_self_test.json"

INPUT_NAME = "069_input"

# 方法学默认参数（可被配置覆盖）
DEFAULT_IQR_OUTLIER_K = 1.5
DEFAULT_MAD_OUTLIER_K = 3.0
DEFAULT_MAD_SCALE_FACTOR = 1.4826
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_BOOTSTRAP_REPLICATIONS = 2000
DEFAULT_OVERALL_LABEL = "__OVERALL__"
DEFAULT_MIN_VALID_OBS = 4
DEFAULT_MISSING_TOKENS = ("", "na", "n/a", "null", "none", "nan", "-", "--", ".")
DEFAULT_PERCENTILE_PROBS = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
DEFAULT_QUANTILE_KIND = "type7_linear"
DEFAULT_OUTLIER_RULES = ("iqr_1.5x", "mad_3x")
DEFAULT_NORMALITY_METHOD = "jarque_bera"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 允许的枚举集合（供输入校验与配置校验）
SCOPE_VALUES = frozenset({"by_group", "overall"})
QUANTILE_KINDS = frozenset({"type7_linear"})
NORMALITY_METHODS = frozenset({"jarque_bera"})
OUTLIER_RULE_NAMES = frozenset({"iqr_1.5x", "mad_3x"})

# 数值容差
EPS = 1e-12
FLOAT_TOL = 1e-9

# 缺失标记字符串编译成一个查找集合由 effective_config 构造，这里保留正则用于
# 识别"看起来像缺失"的文本（例如带空白的 NA）。
MISSING_TEXT_RE = re.compile(r"^\s*(?:na|n/?a|null|none|nan|-+|--|\.)\s*$", re.I)

# CSV 列：基础样本量列 + 统计量列
BASE_FIELDS: tuple[str, ...] = (
    "scope", "group", "metric", "n_total", "n_valid", "n_missing",
)
CSV_STAT_FIELDS: tuple[str, ...] = (
    # 点估计（中心趋势）
    "mean", "median",
    # 分布位置与分位数（type-7 线性插值；p10/p90 演示任意百分位）
    "min", "p05", "p10", "q1", "q3", "p90", "p95", "max",
    # 分布离散
    "range_val", "iqr", "var_pop", "var_sample", "sd_pop", "sd_sample", "cv",
    "mad", "mad_scaled",
    # 分布形态（含超额峰度与无偏调整）
    "skewness", "kurtosis", "excess_kurtosis", "skew_adjusted",
    "kurt_adjusted_excess",
    # 两类异常值规则明细
    "iqr_outlier_count", "iqr_outlier_values",
    "mad_outlier_count", "mad_outlier_values",
    # 正态性统计量（Jarque-Bera）与 p 值
    "jarque_bera", "jarque_bera_p",
    # 固定种子 bootstrap 均值置信区间
    "ci_lower", "ci_upper", "ci_level", "bootstrap_replications",
)
CSV_FIELDS: tuple[str, ...] = BASE_FIELDS + CSV_STAT_FIELDS

# "主指标点估计"字段：每个单元必须给出。
POINT_FIELDS: tuple[str, ...] = ("mean", "median")
# "分布描述"字段：每个单元必须给出（缺任一即判不合格）。
# 仅收录永远有定义、永远为有限数值的描述量；异常值明细字符串允许为空（无异常时）。
DISTRIBUTION_FIELDS: tuple[str, ...] = (
    "min", "p05", "p10", "q1", "q3", "p90", "p95", "max",
    "range_val", "iqr", "var_pop", "var_sample", "sd_pop", "sd_sample", "cv",
    "mad", "mad_scaled", "skewness", "kurtosis", "excess_kurtosis",
    "skew_adjusted", "kurt_adjusted_excess",
    "iqr_outlier_count", "mad_outlier_count",
    "jarque_bera", "jarque_bera_p", "ci_lower", "ci_upper",
)

# Lanczos (g=7, n=9) 系数，用于纯标准库 log-gamma。
_LANCZOS_G = 7.0
_LANCZOS_COEF: tuple[float, ...] = (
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


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规 / 研究材料缺失"与"程序/数值错误"
# ---------------------------------------------------------------------------


class InputSchemaError(ValueError):
    """069_input.json 结构或字段不满足描述统计输入契约。"""


class SampleShapeError(ValueError):
    """某个取值序列无法计算所需统计量（如有效观测过少）。"""


class NumericKernelError(ValueError):
    """数值内核（分位数/矩/gamma 等）遇到非法参数。"""


class CoverageError(ValueError):
    """输入集合与报告集合不一致，存在被隐藏/多报的单元。"""


class RenderError(ValueError):
    """产物渲染阶段数据不完整或格式不合法。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅由 self_test 使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证产物可 JSON 往返
# ---------------------------------------------------------------------------


@dataclass
class SampleVector:
    """一个原始取值序列解析后的结果。

    ``values`` 只保留有效数值（按原始顺序）；缺失标记计入 ``n_missing``，
    并在 ``missing_indices`` 里记录原始下标。守恒式：
    ``n_total == n_valid + n_missing`` 恒成立。
    """

    values: list[float] = field(default_factory=list)
    n_total: int = 0
    n_valid: int = 0
    n_missing: int = 0
    missing_indices: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "values": list(self.values),
            "n_total": int(self.n_total),
            "n_valid": int(self.n_valid),
            "n_missing": int(self.n_missing),
            "missing_indices": list(self.missing_indices),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SampleVector":
        return cls(
            values=[float(v) for v in payload.get("values", [])],
            n_total=int(payload.get("n_total", 0)),
            n_valid=int(payload.get("n_valid", 0)),
            n_missing=int(payload.get("n_missing", 0)),
            missing_indices=[int(i) for i in payload.get("missing_indices", [])],
        )

    @property
    def conserved(self) -> bool:
        return self.n_total == self.n_valid + self.n_missing


@dataclass
class NormalityStatistic:
    """Jarque-Bera 正态性统计量及其卡方(2) p 值。"""

    statistic: float = 0.0
    p_value: float = 1.0
    df: int = 2
    method: str = DEFAULT_NORMALITY_METHOD
    n: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "statistic": float(self.statistic),
            "p_value": float(self.p_value),
            "df": int(self.df),
            "method": str(self.method),
            "n": int(self.n),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "NormalityStatistic":
        return cls(
            statistic=float(payload.get("statistic", 0.0)),
            p_value=float(payload.get("p_value", 1.0)),
            df=int(payload.get("df", 2)),
            method=str(payload.get("method", DEFAULT_NORMALITY_METHOD)),
            n=int(payload.get("n", 0)),
        )


@dataclass
class BootstrapCI:
    """固定种子、百分位法 bootstrap 均值置信区间。"""

    lower: float = 0.0
    upper: float = 0.0
    level: float = DEFAULT_CONFIDENCE_LEVEL
    replications: int = DEFAULT_BOOTSTRAP_REPLICATIONS
    seed: int = 0
    mean_of_bootstrap_means: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "lower": float(self.lower),
            "upper": float(self.upper),
            "level": float(self.level),
            "replications": int(self.replications),
            "seed": int(self.seed),
            "mean_of_bootstrap_means": float(self.mean_of_bootstrap_means),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BootstrapCI":
        return cls(
            lower=float(payload.get("lower", 0.0)),
            upper=float(payload.get("upper", 0.0)),
            level=float(payload.get("level", DEFAULT_CONFIDENCE_LEVEL)),
            replications=int(payload.get("replications",
                                         DEFAULT_BOOTSTRAP_REPLICATIONS)),
            seed=int(payload.get("seed", 0)),
            mean_of_bootstrap_means=float(
                payload.get("mean_of_bootstrap_means", 0.0)),
        )

    @property
    def ordered(self) -> bool:
        return self.lower <= self.upper + EPS


@dataclass
class DescriptiveUnit:
    """一个报告单元（一个 分组×指标 组合，或一个指标的 overall 合并）。

    ``stats`` 保存全部统计量：既有点估计也有分布描述、异常值明细、正态性与
    置信区间。 ``to_row()`` 把 ``CSV_STAT_FIELDS`` 抽出渲染成 CSV 行，列表型
    字段（异常值明细）在此转为分号分隔字符串。
    """

    scope: str = "by_group"
    group: str = ""
    metric: str = ""
    n_total: int = 0
    n_valid: int = 0
    n_missing: int = 0
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": str(self.scope),
            "group": str(self.group),
            "metric": str(self.metric),
            "n_total": int(self.n_total),
            "n_valid": int(self.n_valid),
            "n_missing": int(self.n_missing),
            "stats": dict(self.stats),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DescriptiveUnit":
        return cls(
            scope=str(payload.get("scope", "by_group")),
            group=str(payload.get("group", "")),
            metric=str(payload.get("metric", "")),
            n_total=int(payload.get("n_total", 0)),
            n_valid=int(payload.get("n_valid", 0)),
            n_missing=int(payload.get("n_missing", 0)),
            stats=dict(payload.get("stats", {})),
        )

    def cell_key(self) -> str:
        return cell_key(self.group, self.metric)

    @property
    def conserved(self) -> bool:
        return self.n_total == self.n_valid + self.n_missing

    def to_row(self) -> dict[str, Any]:
        row: dict[str, Any] = {
            "scope": self.scope,
            "group": self.group,
            "metric": self.metric,
            "n_total": self.n_total,
            "n_valid": self.n_valid,
            "n_missing": self.n_missing,
        }
        for key in CSV_STAT_FIELDS:
            value = self.stats.get(key)
            if isinstance(value, (list, tuple)):
                row[key] = ";".join(_fmt_number(float(v)) for v in value)
            elif isinstance(value, bool):
                row[key] = int(value)
            elif isinstance(value, float):
                row[key] = round(value, 6)
            else:
                row[key] = value
        return row


@dataclass
class CoverageAudit:
    """输入全集与报告全集的集合差集比对结果（不选择性报告子集的复核）。"""

    expected_cells: list[str] = field(default_factory=list)
    reported_cells: list[str] = field(default_factory=list)
    hidden_cells: list[str] = field(default_factory=list)
    extra_cells: list[str] = field(default_factory=list)
    expected_groups: list[str] = field(default_factory=list)
    reported_groups: list[str] = field(default_factory=list)
    hidden_groups: list[str] = field(default_factory=list)
    expected_metrics: list[str] = field(default_factory=list)
    reported_metrics: list[str] = field(default_factory=list)
    hidden_metrics: list[str] = field(default_factory=list)
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "expected_cells": list(self.expected_cells),
            "reported_cells": list(self.reported_cells),
            "hidden_cells": list(self.hidden_cells),
            "extra_cells": list(self.extra_cells),
            "expected_groups": list(self.expected_groups),
            "reported_groups": list(self.reported_groups),
            "hidden_groups": list(self.hidden_groups),
            "expected_metrics": list(self.expected_metrics),
            "reported_metrics": list(self.reported_metrics),
            "hidden_metrics": list(self.hidden_metrics),
            "passed": bool(self.passed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageAudit":
        return cls(
            expected_cells=list(payload.get("expected_cells", [])),
            reported_cells=list(payload.get("reported_cells", [])),
            hidden_cells=list(payload.get("hidden_cells", [])),
            extra_cells=list(payload.get("extra_cells", [])),
            expected_groups=list(payload.get("expected_groups", [])),
            reported_groups=list(payload.get("reported_groups", [])),
            hidden_groups=list(payload.get("hidden_groups", [])),
            expected_metrics=list(payload.get("expected_metrics", [])),
            reported_metrics=list(payload.get("reported_metrics", [])),
            hidden_metrics=list(payload.get("hidden_metrics", [])),
            passed=bool(payload.get("passed", False)),
        )

    @property
    def hidden_items(self) -> list[str]:
        return sorted(set(self.hidden_cells) | set(self.hidden_groups)
                      | set(self.hidden_metrics))


@dataclass
class DistributionCompleteness:
    """逐行核对"点估计 + 分布描述"是否同报。"""

    required_point: list[str] = field(default_factory=list)
    required_distribution: list[str] = field(default_factory=list)
    missing_by_row: dict[str, list[str]] = field(default_factory=dict)
    checked_rows: int = 0
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "required_point": list(self.required_point),
            "required_distribution": list(self.required_distribution),
            "missing_by_row": {k: list(v)
                               for k, v in self.missing_by_row.items()},
            "checked_rows": int(self.checked_rows),
            "passed": bool(self.passed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DistributionCompleteness":
        raw = payload.get("missing_by_row", {})
        return cls(
            required_point=list(payload.get("required_point", [])),
            required_distribution=list(payload.get("required_distribution", [])),
            missing_by_row={str(k): list(v) for k, v in raw.items()},
            checked_rows=int(payload.get("checked_rows", 0)),
            passed=bool(payload.get("passed", False)),
        )


@dataclass
class ConservationAudit:
    """逐行核对 N == 有效 N + 缺失数 的守恒关系。"""

    checked_rows: int = 0
    violations: list[dict[str, Any]] = field(default_factory=list)
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "checked_rows": int(self.checked_rows),
            "violations": [dict(v) for v in self.violations],
            "passed": bool(self.passed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConservationAudit":
        return cls(
            checked_rows=int(payload.get("checked_rows", 0)),
            violations=[dict(v) for v in payload.get("violations", [])],
            passed=bool(payload.get("passed", False)),
        )


@dataclass
class ParsedInput:
    """从 069_input.json 解析出的结构化输入（不含任何统计量）。"""

    study_label: str = ""
    description: str = ""
    synthetic: bool = False
    notice: str = ""
    primary_metrics: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    group_metrics: dict[str, dict[str, list[Any]]] = field(default_factory=dict)
    all_metrics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "study_label": str(self.study_label),
            "description": str(self.description),
            "synthetic": bool(self.synthetic),
            "notice": str(self.notice),
            "primary_metrics": list(self.primary_metrics),
            "groups": list(self.groups),
            "group_metrics": {g: {m: list(v) for m, v in md.items()}
                              for g, md in self.group_metrics.items()},
            "all_metrics": list(self.all_metrics),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        raw_gm = payload.get("group_metrics", {})
        group_metrics: dict[str, dict[str, list[Any]]] = {}
        for g, md in raw_gm.items():
            group_metrics[str(g)] = {str(m): list(v) for m, v in md.items()}
        return cls(
            study_label=str(payload.get("study_label", "")),
            description=str(payload.get("description", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            primary_metrics=list(payload.get("primary_metrics", [])),
            groups=list(payload.get("groups", [])),
            group_metrics=group_metrics,
            all_metrics=list(payload.get("all_metrics", [])),
        )


@dataclass
class DescriptiveReport:
    """整份描述统计报告：单元、三类审计、配置、样本量账本与来源声明。"""

    units: list[DescriptiveUnit] = field(default_factory=list)
    coverage: CoverageAudit = field(default_factory=CoverageAudit)
    completeness: DistributionCompleteness = field(
        default_factory=DistributionCompleteness)
    conservation: ConservationAudit = field(default_factory=ConservationAudit)
    config: dict[str, Any] = field(default_factory=dict)
    n_ledger: list[dict[str, Any]] = field(default_factory=list)
    synthetic: bool = False
    notice: str = ""
    spec_duty: str = ""
    spec_acceptance: str = ""
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "units": [u.to_dict() for u in self.units],
            "coverage": self.coverage.to_dict(),
            "completeness": self.completeness.to_dict(),
            "conservation": self.conservation.to_dict(),
            "config": dict(self.config),
            "n_ledger": [dict(r) for r in self.n_ledger],
            "synthetic": bool(self.synthetic),
            "notice": str(self.notice),
            "spec_duty": str(self.spec_duty),
            "spec_acceptance": str(self.spec_acceptance),
            "generated_at": str(self.generated_at),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DescriptiveReport":
        return cls(
            units=[DescriptiveUnit.from_dict(u)
                   for u in payload.get("units", [])],
            coverage=CoverageAudit.from_dict(payload.get("coverage", {})),
            completeness=DistributionCompleteness.from_dict(
                payload.get("completeness", {})),
            conservation=ConservationAudit.from_dict(
                payload.get("conservation", {})),
            config=dict(payload.get("config", {})),
            n_ledger=[dict(r) for r in payload.get("n_ledger", [])],
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            spec_duty=str(payload.get("spec_duty", "")),
            spec_acceptance=str(payload.get("spec_acceptance", "")),
            generated_at=str(payload.get("generated_at", "")),
        )


# ---------------------------------------------------------------------------
# 3. 数值内核 A：Lanczos log-gamma / 正则化不完全 gamma / erf / CDF / chi2
#    全部纯标准库实现，供 Jarque-Bera p 值与已知参考值自测使用。
# ---------------------------------------------------------------------------


def log_gamma(x: float) -> float:
    """Lanczos 近似计算 log(Gamma(x))，x>0；x<0.5 用反射公式。"""
    if x <= 0.0:
        raise NumericKernelError("log_gamma 要求 x>0")
    if x < 0.5:
        return (math.log(math.pi / math.sin(math.pi * x))
                - log_gamma(1.0 - x))
    z = x - 1.0
    acc = _LANCZOS_COEF[0]
    for i in range(1, len(_LANCZOS_COEF)):
        acc += _LANCZOS_COEF[i] / (z + i)
    t = z + _LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi)
            + (z + 0.5) * math.log(t) - t + math.log(acc))


def _gamma_series(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x) 的级数展开（x < a+1 时收敛快）。"""
    if x <= 0.0:
        return 0.0
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(1000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - log_gamma(a))


def _gamma_cf(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) 的连分数展开（x >= a+1 时收敛快）。"""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - log_gamma(a)) * h


def lower_gamma_reg(a: float, x: float) -> float:
    """正则化下不完全 gamma P(a,x) = gamma(a,x)/Gamma(a)。"""
    if a <= 0.0 or x < 0.0:
        raise NumericKernelError("lower_gamma_reg 要求 a>0 且 x>=0")
    if x == 0.0:
        return 0.0
    if x < a + 1.0:
        return _gamma_series(a, x)
    return 1.0 - _gamma_cf(a, x)


def upper_gamma_reg(a: float, x: float) -> float:
    """正则化上不完全 gamma Q(a,x) = 1 - P(a,x)。"""
    if a <= 0.0 or x < 0.0:
        raise NumericKernelError("upper_gamma_reg 要求 a>0 且 x>=0")
    if x == 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def erf(x: float) -> float:
    """误差函数，用正则化下不完全 gamma P(1/2, x^2) 实现。"""
    if x < 0.0:
        return -lower_gamma_reg(0.5, x * x)
    return lower_gamma_reg(0.5, x * x)


def normal_cdf(z: float) -> float:
    """标准正态 CDF，Phi(z) = 0.5*(1+erf(z/sqrt(2)))。"""
    return 0.5 * (1.0 + erf(z / math.sqrt(2.0)))


def chi2_sf(x: float, df: int) -> float:
    """卡方分布生存函数 P(X > x)，X ~ chi2(df)。"""
    if x < 0.0 or df <= 0:
        raise NumericKernelError("chi2_sf 要求 x>=0 且 df>0")
    if x == 0.0:
        return 1.0
    return upper_gamma_reg(df / 2.0, x / 2.0)


# ---------------------------------------------------------------------------
# 4. 数值内核 B：描述统计（纯标准库、可复算）
# ---------------------------------------------------------------------------


def coerce_number(value: Any, missing_tokens: frozenset[str]) -> float | None:
    """把单个原始值转成 float，或识别为缺失返回 None。

    bool 不是测量值，一律按缺失处理；非有限数值（NaN/Inf）也按缺失处理；
    字符串先查缺失标记集合，再尝试 float() 解析。
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        if not math.isfinite(f):
            return None
        return f
    if isinstance(value, str):
        s = value.strip()
        if s.lower() in missing_tokens or MISSING_TEXT_RE.match(s):
            return None
        try:
            f = float(s)
        except ValueError:
            return None
        if not math.isfinite(f):
            return None
        return f
    return None


def parse_sample(raw: Sequence[Any],
                 missing_tokens: frozenset[str]) -> SampleVector:
    """把原始序列解析为 SampleVector，逐位置记录缺失下标。"""
    values: list[float] = []
    missing_indices: list[int] = []
    for index, item in enumerate(raw):
        number = coerce_number(item, missing_tokens)
        if number is None:
            missing_indices.append(index)
        else:
            values.append(number)
    vector = SampleVector(
        values=values,
        n_total=len(raw),
        n_valid=len(values),
        n_missing=len(missing_indices),
        missing_indices=missing_indices,
    )
    if not vector.conserved:
        raise SampleShapeError("解析后样本量守恒式被破坏（程序错误）")
    return vector


def arithmetic_mean(xs: Sequence[float]) -> float:
    """算术均值。"""
    if not xs:
        raise SampleShapeError("空序列不能求均值")
    return sum(xs) / len(xs)


def linear_quantile(sorted_xs: Sequence[float], p: float) -> float:
    """type-7 线性插值分位数：位置 = 1 + (n-1)*p（1-based）。

    与 R / numpy(linear) / Excel PERCENTILE.INC 一致。p 必须在 [0,1]。
    """
    n = len(sorted_xs)
    if n == 0:
        raise SampleShapeError("空序列无法计算分位数")
    if p < 0.0 or p > 1.0:
        raise NumericKernelError("分位概率须在 [0,1]")
    if n == 1:
        return float(sorted_xs[0])
    pos = 1.0 + (n - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_xs[lo - 1])
    frac = pos - lo
    lower = float(sorted_xs[lo - 1])
    upper = float(sorted_xs[hi - 1])
    return lower + frac * (upper - lower)


def median_value(sorted_xs: Sequence[float]) -> float:
    """中位数 = p=0.5 的 type-7 分位数。"""
    return linear_quantile(sorted_xs, 0.5)


def _central_moments(xs: Sequence[float]) -> tuple[float, float, float, float]:
    """返回 (mean, m2, m3, m4)，其中 mk 为 k 阶总体中心矩（除以 n）。"""
    n = len(xs)
    if n == 0:
        raise SampleShapeError("空序列不能求中心矩")
    m = arithmetic_mean(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    m3 = sum((x - m) ** 3 for x in xs) / n
    m4 = sum((x - m) ** 4 for x in xs) / n
    return m, m2, m3, m4


def population_variance(xs: Sequence[float]) -> float:
    """总体方差（除以 n）。"""
    if not xs:
        raise SampleShapeError("空序列不能求方差")
    return _central_moments(xs)[1]


def sample_variance(xs: Sequence[float]) -> float:
    """样本方差（除以 n-1，无偏）。"""
    n = len(xs)
    if n < 2:
        raise SampleShapeError("样本方差至少需要 2 个观测")
    m = arithmetic_mean(xs)
    return sum((x - m) ** 2 for x in xs) / (n - 1)


def population_sd(xs: Sequence[float]) -> float:
    """总体标准差。"""
    return math.sqrt(population_variance(xs))


def sample_sd(xs: Sequence[float]) -> float:
    """样本标准差。"""
    return math.sqrt(sample_variance(xs))


def skewness_g1(xs: Sequence[float]) -> float:
    """总体偏度 g1 = m3 / m2^1.5（对称分布理论值为 0）。"""
    n = len(xs)
    if n < 3:
        return 0.0
    _, m2, m3, _ = _central_moments(xs)
    if m2 <= 0.0:
        return 0.0
    return m3 / (m2 ** 1.5)


def skewness_adjusted(xs: Sequence[float]) -> float:
    """样本调整偏度（Fisher-Pearson adjusted g1）。"""
    n = len(xs)
    if n < 3:
        return 0.0
    g1 = skewness_g1(xs)
    return g1 * math.sqrt(n * (n - 1)) / (n - 2)


def kurtosis_pearson(xs: Sequence[float]) -> float:
    """Pearson 峰度 = m4 / m2^2（正态分布理论值为 3）。"""
    n = len(xs)
    if n < 4:
        return 3.0
    _, m2, _, m4 = _central_moments(xs)
    if m2 <= 0.0:
        return 3.0
    return m4 / (m2 ** 2)


def excess_kurtosis(xs: Sequence[float]) -> float:
    """超额峰度 = 峰度 - 3（正态分布理论值为 0）。"""
    return kurtosis_pearson(xs) - 3.0


def excess_kurtosis_adjusted(xs: Sequence[float]) -> float:
    """无偏（样本调整）超额峰度 G2（scipy bias=False / Excel KURT 口径）。"""
    n = len(xs)
    if n < 4:
        return 0.0
    m = arithmetic_mean(xs)
    s2 = sample_variance(xs)
    s = math.sqrt(s2)
    if s <= 0.0:
        return 0.0
    m4_sum = sum((x - m) ** 4 for x in xs)
    coef = n * (n + 1) / ((n - 1) * (n - 2) * (n - 3))
    adjust = 3.0 * (n - 1) ** 2 / ((n - 2) * (n - 3))
    return coef * (m4_sum / (s ** 4)) - adjust


def median_absolute_deviation(xs: Sequence[float]) -> float:
    """MAD：中位数绝对偏差（未缩放）。"""
    med = median_value(sorted(xs))
    deviations = sorted(abs(x - med) for x in xs)
    return median_value(deviations)


def interquartile_range(sorted_xs: Sequence[float]) -> float:
    """IQR = Q3 - Q1（type-7 线性插值）。"""
    return (linear_quantile(sorted_xs, 0.75)
            - linear_quantile(sorted_xs, 0.25))


def value_range(sorted_xs: Sequence[float]) -> float:
    """极差 = 最大值 - 最小值。"""
    if not sorted_xs:
        raise SampleShapeError("空序列不能求极差")
    return float(sorted_xs[-1]) - float(sorted_xs[0])


def coefficient_of_variation(sd: float, mean: float) -> float:
    """变异系数 = 样本标准差 / |均值|。

    均值近零时该系数不可解释，按约定返回 0.0（报告口径里显式标注），
    以保证产物里每个分布描述字段都有有限数值。
    """
    if abs(mean) < 1e-12:
        return 0.0
    return sd / abs(mean)


def detect_outliers_iqr(sorted_xs: Sequence[float], *, k: float,
                        q1: float, q3: float) -> tuple[list[float], float, float]:
    """1.5×IQR（可配 k）规则：返回 (异常值明细, 下栅栏, 上栅栏)。"""
    span = q3 - q1
    lower_fence = q1 - k * span
    upper_fence = q3 + k * span
    outliers = [float(x) for x in sorted_xs
                if x < lower_fence or x > upper_fence]
    return outliers, lower_fence, upper_fence


def detect_outliers_mad(sorted_xs: Sequence[float], *, median: float,
                        mad_raw: float, k: float) -> tuple[list[float], float]:
    """3×MAD（可配 k）规则：|x - median| > k*MAD 视为异常。

    返回 (异常值明细, 阈值)。使用未缩放 MAD，忠实于"3×MAD"字面口径。
    """
    threshold = k * mad_raw
    outliers = [float(x) for x in sorted_xs
                if abs(x - median) > threshold]
    return outliers, threshold


def jarque_bera_statistic(skewness: float, kurtosis: float,
                          n: int) -> NormalityStatistic:
    """Jarque-Bera 统计量 JB = n/6*(S^2 + (K-3)^2/4)，渐近服从 chi2(2)。

    p 值用本文件实现的 chi2_sf(JB, 2) 计算。
    """
    if n <= 0:
        raise NumericKernelError("Jarque-Bera 需要 n>0")
    jb = (n / 6.0) * (skewness ** 2 + (kurtosis - 3.0) ** 2 / 4.0)
    p_value = chi2_sf(jb, 2)
    return NormalityStatistic(
        statistic=jb, p_value=p_value, df=2,
        method=DEFAULT_NORMALITY_METHOD, n=n)


def bootstrap_mean_ci(values: Sequence[float], *, replications: int,
                      level: float, seed: int) -> BootstrapCI:
    """固定种子、有放回重采样的百分位法 bootstrap 均值置信区间。

    相同 (values, replications, level, seed) 必然得到逐位一致的结果。
    """
    if not values:
        raise SampleShapeError("bootstrap 需要非空样本")
    if replications < 1:
        raise NumericKernelError("bootstrap 重采样次数须 >= 1")
    if level <= 0.0 or level >= 1.0:
        raise NumericKernelError("置信水平须在 (0,1)")
    rng = random.Random(int(seed))
    n = len(values)
    means: list[float] = []
    for _ in range(replications):
        resample = rng.choices(values, k=n)
        means.append(sum(resample) / n)
    means.sort()
    alpha = (1.0 - level) / 2.0
    lower = linear_quantile(means, alpha)
    upper = linear_quantile(means, 1.0 - alpha)
    return BootstrapCI(
        lower=lower, upper=upper, level=level,
        replications=replications, seed=int(seed),
        mean_of_bootstrap_means=sum(means) / len(means),
    )


def describe_vector(values: Sequence[float],
                    config: Mapping[str, Any]) -> dict[str, Any]:
    """对一个有效数值序列计算全部描述统计量，返回扁平 stats 字典。

    这是"主指标与分布同报"的核心：一次算出点估计、完整分布描述、两类
    异常值明细、Jarque-Bera 与 bootstrap CI，绝不挑子集。
    """
    xs = sorted(float(v) for v in values)
    n = len(xs)
    min_valid = int(config["min_valid_obs"])
    if n < min_valid:
        raise SampleShapeError(
            f"有效观测 {n} 少于要求的 {min_valid} 个，无法完整描述分布")
    mean = arithmetic_mean(xs)
    median = median_value(xs)
    q1 = linear_quantile(xs, 0.25)
    q3 = linear_quantile(xs, 0.75)
    p05 = linear_quantile(xs, 0.05)
    p10 = linear_quantile(xs, 0.10)
    p90 = linear_quantile(xs, 0.90)
    p95 = linear_quantile(xs, 0.95)
    vmin = float(xs[0])
    vmax = float(xs[-1])

    var_pop = population_variance(xs)
    var_smp = sample_variance(xs)
    sd_pop = math.sqrt(var_pop)
    sd_smp = math.sqrt(var_smp)
    mad_raw = median_absolute_deviation(xs)
    mad_scaled = mad_raw * float(config["mad_scale_factor"])
    iqr_val = interquartile_range(xs)
    rng_val = value_range(xs)
    cv = coefficient_of_variation(sd_smp, mean)

    skew_g1 = skewness_g1(xs)
    skew_adj = skewness_adjusted(xs)
    kurt = kurtosis_pearson(xs)
    excess = excess_kurtosis(xs)
    kurt_adj_excess = excess_kurtosis_adjusted(xs)

    iqr_outliers, lo_fence, hi_fence = detect_outliers_iqr(
        xs, k=float(config["iqr_outlier_k"]), q1=q1, q3=q3)
    mad_outliers, mad_threshold = detect_outliers_mad(
        xs, median=median, mad_raw=mad_raw,
        k=float(config["mad_outlier_k"]))

    stats: dict[str, Any] = {
        "mean": mean,
        "median": median,
        "min": vmin,
        "p05": p05,
        "p10": p10,
        "q1": q1,
        "q3": q3,
        "p90": p90,
        "p95": p95,
        "max": vmax,
        "range_val": rng_val,
        "iqr": iqr_val,
        "var_pop": var_pop,
        "var_sample": var_smp,
        "sd_pop": sd_pop,
        "sd_sample": sd_smp,
        "cv": cv,
        "mad": mad_raw,
        "mad_scaled": mad_scaled,
        "skewness": skew_g1,
        "kurtosis": kurt,
        "excess_kurtosis": excess,
        "skew_adjusted": skew_adj,
        "kurt_adjusted_excess": kurt_adj_excess,
        "iqr_outlier_count": len(iqr_outliers),
        "iqr_outlier_values": iqr_outliers,
        "mad_outlier_count": len(mad_outliers),
        "mad_outlier_values": mad_outliers,
        "iqr_lower_fence": lo_fence,
        "iqr_upper_fence": hi_fence,
        "mad_threshold": mad_threshold,
        "quantile_kind": config["quantile_kind"],
        "percentile_probs": list(config["percentile_probs"]),
        "min_valid_obs": min_valid,
    }
    return stats


# ---------------------------------------------------------------------------
# 5. 集合与审计工具
# ---------------------------------------------------------------------------


def cell_key(group: str, metric: str) -> str:
    """(分组, 指标) 组合的稳定字符串键。"""
    return f"{group}||{metric}"


def seed_for(scope: str, group: str, metric: str,
             config: Mapping[str, Any]) -> int:
    """为每个单元推导确定性的 bootstrap 种子（不依赖进程内 hash 随机化）。"""
    label = f"{scope}|{group}|{metric}"
    salt = zlib.crc32(label.encode("utf-8"))
    return int(config["seed"]) + STEP_NUM * 1009 + salt


def coverage_audit(expected_cells: Iterable[str],
                   expected_groups: Iterable[str],
                   expected_metrics: Iterable[str],
                   reported_cells: Iterable[str],
                   reported_groups: Iterable[str],
                   reported_metrics: Iterable[str]) -> CoverageAudit:
    """比对输入全集与报告全集，差集非空即判不合格并列出被隐藏项。

    reported_cells 少于 expected_cells 意味着只报告了（可能是 favorable 的）
    子集，属于选择性报告，hidden_cells 会逐条列出被隐藏的 (分组, 指标)。
    """
    ec = set(expected_cells)
    rc = set(reported_cells)
    eg = set(expected_groups)
    rg = set(reported_groups)
    em = set(expected_metrics)
    rm = set(reported_metrics)
    hidden_cells = sorted(ec - rc)
    extra_cells = sorted(rc - ec)
    hidden_groups = sorted(eg - rg)
    hidden_metrics = sorted(em - rm)
    passed = (not hidden_cells and not extra_cells
              and not hidden_groups and not hidden_metrics
              and bool(ec))
    return CoverageAudit(
        expected_cells=sorted(ec),
        reported_cells=sorted(rc),
        hidden_cells=hidden_cells,
        extra_cells=extra_cells,
        expected_groups=sorted(eg),
        reported_groups=sorted(rg),
        hidden_groups=hidden_groups,
        expected_metrics=sorted(em),
        reported_metrics=sorted(rm),
        hidden_metrics=hidden_metrics,
        passed=passed,
    )


def distribution_completeness_audit(
        rows: Sequence[Mapping[str, Any]],
        *, point_fields: Sequence[str] = POINT_FIELDS,
        distribution_fields: Sequence[str] = DISTRIBUTION_FIELDS
) -> DistributionCompleteness:
    """逐行核对：点估计字段 + 分布描述字段是否全部存在且非空。

    任何一行缺任一分布字段即视为"缺分布"，该单元判不合格，并在
    missing_by_row 里按 "scope|group|metric" 记录缺失字段清单。
    """
    required = list(point_fields) + list(distribution_fields)
    missing_by_row: dict[str, list[str]] = {}
    for row in rows:
        key = "|".join(str(row.get(k, "")) for k in BASE_FIELDS[:3])
        missing = [f for f in required
                   if row.get(f) is None or str(row.get(f)).strip() == ""]
        if missing:
            missing_by_row[key] = missing
    passed = bool(rows) and not missing_by_row
    return DistributionCompleteness(
        required_point=list(point_fields),
        required_distribution=list(distribution_fields),
        missing_by_row=missing_by_row,
        checked_rows=len(rows),
        passed=passed,
    )


def conservation_audit(rows: Sequence[Mapping[str, Any]]) -> ConservationAudit:
    """逐行复算 N == 有效 N + 缺失数，且有效 N > 0。"""
    violations: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        try:
            nt = int(row["n_total"])
            nv = int(row["n_valid"])
            nm = int(row["n_missing"])
        except (KeyError, TypeError, ValueError):
            violations.append({"row": index, "reason": "counts_missing_or_bad"})
            continue
        if nv <= 0 or nm < 0 or nt != nv + nm:
            violations.append({
                "row": index, "n_total": nt, "n_valid": nv, "n_missing": nm,
            })
    passed = bool(rows) and not violations
    return ConservationAudit(
        checked_rows=len(rows), violations=violations, passed=passed)


def _fmt_number(value: float) -> str:
    """把浮点格式化为紧凑字符串（用于异常值明细列）。"""
    return f"{value:.6g}"


# ---------------------------------------------------------------------------
# 6. 输入装载与配置
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总方法学参数，全部可由 ctx.config_value(key, default) 覆盖。"""
    raw_tokens = ctx.config_value("missing_tokens", None)
    if raw_tokens is None:
        tokens = frozenset(DEFAULT_MISSING_TOKENS)
    else:
        tokens = frozenset(str(t).strip().lower() for t in raw_tokens)
    raw_probs = ctx.config_value("percentile_probs", None)
    if raw_probs is None:
        probs = tuple(float(p) for p in DEFAULT_PERCENTILE_PROBS)
    else:
        probs = tuple(float(p) for p in raw_probs)
    for p in probs:
        if p < 0.0 or p > 1.0:
            raise InputSchemaError("percentile_probs 必须落在 [0,1]")
    return {
        "iqr_outlier_k": float(ctx.config_value(
            "iqr_outlier_k", DEFAULT_IQR_OUTLIER_K)),
        "mad_outlier_k": float(ctx.config_value(
            "mad_outlier_k", DEFAULT_MAD_OUTLIER_K)),
        "mad_scale_factor": float(ctx.config_value(
            "mad_scale_factor", DEFAULT_MAD_SCALE_FACTOR)),
        "confidence_level": float(ctx.config_value(
            "confidence_level", DEFAULT_CONFIDENCE_LEVEL)),
        "bootstrap_replications": int(ctx.config_value(
            "bootstrap_replications", DEFAULT_BOOTSTRAP_REPLICATIONS)),
        "seed": int(ctx.seed),
        "min_valid_obs": int(ctx.config_value(
            "min_valid_obs", DEFAULT_MIN_VALID_OBS)),
        "overall_label": str(ctx.config_value(
            "overall_label", DEFAULT_OVERALL_LABEL)),
        "missing_tokens": tokens,
        "percentile_probs": probs,
        "quantile_kind": str(ctx.config_value(
            "quantile_kind", DEFAULT_QUANTILE_KIND)),
        "normality_method": str(ctx.config_value(
            "normality_method", DEFAULT_NORMALITY_METHOD)),
    }


def load_input(ctx: Any) -> dict[str, Any]:
    """读取 069_input.json；缺输入由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, dict):
        raise InputSchemaError("069_input.json 顶层必须是对象")
    return payload


def parse_input(payload: Mapping[str, Any],
                config: Mapping[str, Any]) -> ParsedInput:
    """把输入 JSON 解析为 ParsedInput 并做严格 schema 校验。"""
    groups_raw = payload.get("groups")
    if not isinstance(groups_raw, list) or not groups_raw:
        raise InputSchemaError("069_input.json 必须含非空 groups 列表")
    group_names: list[str] = []
    group_metrics: dict[str, dict[str, list[Any]]] = {}
    metric_union: set[str] = set()
    for index, entry in enumerate(groups_raw):
        if not isinstance(entry, dict):
            raise InputSchemaError(f"groups 第 {index + 1} 项不是对象")
        gname = str(entry.get("group", "")).strip()
        if not gname:
            raise InputSchemaError(f"groups 第 {index + 1} 项缺 group 名称")
        if gname in group_names:
            raise InputSchemaError(f"分组名重复：{gname}")
        if gname == config["overall_label"]:
            raise InputSchemaError(
                f"输入分组名 {gname} 与 overall_label 冲突")
        metrics = entry.get("metrics")
        if not isinstance(metrics, dict) or not metrics:
            raise InputSchemaError(f"分组 {gname} 的 metrics 必须是非空对象")
        gmd: dict[str, list[Any]] = {}
        for mname, raw_values in metrics.items():
            mkey = str(mname).strip()
            if not mkey:
                raise InputSchemaError(f"分组 {gname} 存在空指标名")
            if not isinstance(raw_values, (list, tuple)):
                raise InputSchemaError(
                    f"分组 {gname} 指标 {mkey} 的取值须为序列")
            gmd[mkey] = list(raw_values)
            metric_union.add(mkey)
        group_names.append(gname)
        group_metrics[gname] = gmd

    primary = payload.get("primary_metrics")
    if primary is None:
        primary_metrics = sorted(metric_union)
    elif isinstance(primary, list):
        primary_metrics = [str(m).strip() for m in primary]
        unknown = [m for m in primary_metrics if m not in metric_union]
        if unknown:
            raise InputSchemaError(f"primary_metrics 含未知指标：{unknown}")
    else:
        raise InputSchemaError("primary_metrics 须为列表或省略")

    parsed = ParsedInput(
        study_label=str(payload.get("study_label", "")),
        description=str(payload.get("description", "")),
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
        primary_metrics=primary_metrics,
        groups=group_names,
        group_metrics=group_metrics,
        all_metrics=sorted(metric_union),
    )
    for g in parsed.groups:
        for m, raw in parsed.group_metrics[g].items():
            sv = parse_sample(raw, config["missing_tokens"])
            if sv.n_valid < int(config["min_valid_obs"]):
                raise InputSchemaError(
                    f"分组 {g} 指标 {m} 有效观测 {sv.n_valid} 少于 "
                    f"{config['min_valid_obs']}，无法完整描述分布")
    return parsed


def sets_from_input(parsed: ParsedInput) -> tuple[set[str], set[str], set[str]]:
    """从输入推导期望的 (cells, groups, metrics) 全集。"""
    cells = {cell_key(g, m)
             for g in parsed.groups for m in parsed.group_metrics[g]}
    return cells, set(parsed.groups), set(parsed.all_metrics)


def sets_from_units(units: Sequence[DescriptiveUnit],
                    overall_label: str) -> tuple[set[str], set[str], set[str]]:
    """从已生成的报告单元推导实际报告的集合。"""
    cells: set[str] = set()
    groups: set[str] = set()
    overall_metrics: set[str] = set()
    for unit in units:
        if unit.scope == "by_group":
            cells.add(unit.cell_key())
            groups.add(unit.group)
        else:
            overall_metrics.add(unit.metric)
    return cells, groups, overall_metrics


def recompute_reported_sets_from_rows(
        rows: Sequence[Mapping[str, Any]]
) -> tuple[set[str], set[str], set[str]]:
    """从读回的 CSV 行重建报告集合（供 acceptance 真实复算）。"""
    cells: set[str] = set()
    groups: set[str] = set()
    overall_metrics: set[str] = set()
    for row in rows:
        scope = str(row.get("scope", ""))
        group = str(row.get("group", ""))
        metric = str(row.get("metric", ""))
        if scope == "by_group":
            cells.add(cell_key(group, metric))
            groups.add(group)
        elif scope == "overall":
            overall_metrics.add(metric)
    return cells, groups, overall_metrics


def build_units(parsed: ParsedInput,
                config: Mapping[str, Any]) -> list[DescriptiveUnit]:
    """无条件为输入里的每个 (分组, 指标) 组合、以及每个指标的整体生成单元。"""
    units: list[DescriptiveUnit] = []
    for g in parsed.groups:
        for m in sorted(parsed.group_metrics[g]):
            raw = parsed.group_metrics[g][m]
            sv = parse_sample(raw, config["missing_tokens"])
            units.append(_make_unit("by_group", g, m, sv, config))
    for m in parsed.all_metrics:
        merged: list[Any] = []
        for g in parsed.groups:
            merged.extend(parsed.group_metrics[g].get(m, []))
        sv = parse_sample(merged, config["missing_tokens"])
        units.append(_make_unit("overall", config["overall_label"], m,
                                sv, config))
    return units


def _make_unit(scope: str, group: str, metric: str, sv: SampleVector,
               config: Mapping[str, Any]) -> DescriptiveUnit:
    """计算单个单元的全部统计量，组装 DescriptiveUnit。"""
    stats = describe_vector(sv.values, config)
    normality = jarque_bera_statistic(
        stats["skewness"], stats["kurtosis"], sv.n_valid)
    boot = bootstrap_mean_ci(
        sv.values,
        replications=int(config["bootstrap_replications"]),
        level=float(config["confidence_level"]),
        seed=seed_for(scope, group, metric, config),
    )
    stats["jarque_bera"] = normality.statistic
    stats["jarque_bera_p"] = normality.p_value
    stats["normality_method"] = normality.method
    stats["normality_df"] = normality.df
    stats["ci_lower"] = boot.lower
    stats["ci_upper"] = boot.upper
    stats["ci_level"] = boot.level
    stats["bootstrap_replications"] = boot.replications
    stats["bootstrap_seed"] = boot.seed
    stats["bootstrap_mean_of_means"] = boot.mean_of_bootstrap_means
    return DescriptiveUnit(
        scope=scope, group=group, metric=metric,
        n_total=sv.n_total, n_valid=sv.n_valid, n_missing=sv.n_missing,
        stats=stats,
    )


def build_ledger(units: Sequence[DescriptiveUnit]) -> list[dict[str, Any]]:
    """样本量账本：逐单元列出 N / 有效 N / 缺失数及守恒标记。"""
    ledger: list[dict[str, Any]] = []
    for unit in units:
        ledger.append({
            "scope": unit.scope,
            "group": unit.group,
            "metric": unit.metric,
            "n_total": unit.n_total,
            "n_valid": unit.n_valid,
            "n_missing": unit.n_missing,
            "conserved": unit.conserved,
        })
    return ledger


# ---------------------------------------------------------------------------
# 7. 产物渲染（CSV / JSON / JSONL / Markdown / 核验）
# ---------------------------------------------------------------------------


def render_csv_rows(units: Sequence[DescriptiveUnit]) -> list[dict[str, Any]]:
    """把报告单元渲染成 CSV 行（每行同时含点估计、分布描述与样本量）。"""
    return [unit.to_row() for unit in units]


def render_json_payload(report: DescriptiveReport) -> dict[str, Any]:
    """结构化 JSON 载荷（与主产物 CSV 同源、可往返）。"""
    return report.to_dict()


def render_jsonl_records(
        units: Sequence[DescriptiveUnit]) -> list[dict[str, Any]]:
    """JSONL 明细：每个单元一行。"""
    records: list[dict[str, Any]] = []
    for unit in units:
        records.append({
            "scope": unit.scope,
            "group": unit.group,
            "metric": unit.metric,
            "n_total": unit.n_total,
            "n_valid": unit.n_valid,
            "n_missing": unit.n_missing,
            "stats": dict(unit.stats),
        })
    return records


def render_markdown_report(report: DescriptiveReport,
                           config: Mapping[str, Any],
                           spec: Any) -> str:
    """分布报告（Markdown）：点估计 + 分布 + 样本量 + 覆盖/守恒审计 + 口径。"""
    cov = report.coverage
    comp = report.completeness
    cons = report.conservation
    lines: list[str] = []
    lines.append("# 步骤 069 · 描述统计分布报告")
    lines.append("")
    lines.append("> 本文件由程序依据 069_input.json 逐观测实时计算生成；"
                 "不手写任何研究结论。")
    lines.append("")
    origin = ("SYNTHETIC_SELFTEST" if report.synthetic
              else "RESEARCHER_INPUT")
    lines.append(f"- 数据来源：`{origin}`")
    lines.append(f"- 合成声明：{report.notice or '（无）'}")
    lines.append(f"- 生成时间(UTC)：{report.generated_at}")
    lines.append(f"- 规格职责：{spec.duty}")
    lines.append(f"- 规格验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 1. 主指标与分布同报（逐单元）")
    lines.append("")
    overview_rows: list[list[Any]] = []
    for u in report.units:
        s = u.stats
        overview_rows.append([
            u.scope, u.group, u.metric,
            u.n_total, u.n_valid, u.n_missing,
            round(s["mean"], 6), round(s["median"], 6),
            round(s["sd_sample"], 6), round(s["min"], 6),
            round(s["q1"], 6), round(s["q3"], 6), round(s["max"], 6),
            round(s["skewness"], 6), round(s["excess_kurtosis"], 6),
            s["iqr_outlier_count"], s["mad_outlier_count"],
            round(s["jarque_bera_p"], 6),
            round(s["ci_lower"], 6), round(s["ci_upper"], 6),
        ])
    lines.append(io.markdown_table(
        ["scope", "group", "metric", "N", "有效N", "缺失N",
         "mean", "median", "sd", "min", "Q1", "Q3", "max",
         "偏度", "超额峰度", "IQR异常", "MAD异常", "JB_p",
         "CI下", "CI上"],
        overview_rows))
    lines.append("每一行都同时给出点估计（mean / median）与完整分布描述"
                 "（分位数、离散、形态、异常值、正态性、置信区间）。")
    lines.append("")

    lines.append("## 2. 分布描述全字段（每个单元）")
    lines.append("")
    dist_rows: list[list[Any]] = []
    for u in report.units:
        s = u.stats
        dist_rows.append([
            u.group, u.metric,
            round(s["p05"], 6), round(s["p10"], 6),
            round(s["q1"], 6), round(s["median"], 6), round(s["q3"], 6),
            round(s["p90"], 6), round(s["p95"], 6),
            round(s["range_val"], 6), round(s["iqr"], 6),
            round(s["var_pop"], 6), round(s["var_sample"], 6),
            round(s["mad"], 6), round(s["mad_scaled"], 6),
            round(s["cv"], 6), round(s["skew_adjusted"], 6),
            round(s["kurt_adjusted_excess"], 6),
        ])
    lines.append(io.markdown_table(
        ["group", "metric", "p05", "p10", "Q1", "median", "Q3",
         "p90", "p95", "极差", "IQR", "总体方差", "样本方差",
         "MAD", "MAD缩放", "CV", "调整偏度", "调整超额峰度"],
        dist_rows))
    lines.append("")

    lines.append("## 3. 异常值明细（两种规则）")
    lines.append("")
    out_rows: list[list[Any]] = []
    for u in report.units:
        s = u.stats
        iqr_vals = ";".join(_fmt_number(v)
                            for v in s["iqr_outlier_values"]) or "无"
        mad_vals = ";".join(_fmt_number(v)
                            for v in s["mad_outlier_values"]) or "无"
        out_rows.append([
            u.group, u.metric, s["iqr_outlier_count"], iqr_vals,
            s["mad_outlier_count"], mad_vals,
            round(s["iqr_lower_fence"], 6), round(s["iqr_upper_fence"], 6),
            round(s["mad_threshold"], 6),
        ])
    lines.append(io.markdown_table(
        ["group", "metric", "IQR异常数", "IQR异常值",
         "MAD异常数", "MAD异常值", "IQR下栅栏", "IQR上栅栏", "MAD阈值"],
        out_rows))
    lines.append("")

    lines.append("## 4. 不选择性报告子集（输入全集 vs 报告全集）")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "输入集合大小", "报告集合大小", "被隐藏项", "多报项"],
        [["分组×指标单元", len(cov.expected_cells), len(cov.reported_cells),
          ";".join(cov.hidden_cells) or "无", ";".join(cov.extra_cells) or "无"],
         ["分组", len(cov.expected_groups), len(cov.reported_groups),
          ";".join(cov.hidden_groups) or "无", "—"],
         ["指标(整体)", len(cov.expected_metrics),
          len(cov.reported_metrics), ";".join(cov.hidden_metrics) or "无", "—"]]))
    lines.append(f"覆盖审计通过：{'是' if cov.passed else '否'}。"
                 "程序无条件遍历全部输入单元，不做任何 favorable 子集过滤。")
    lines.append("")

    lines.append("## 5. 样本量透明与守恒")
    lines.append("")
    lines.append(io.markdown_table(
        ["scope", "group", "metric", "N", "有效N", "缺失N", "守恒"],
        [[r["scope"], r["group"], r["metric"], r["n_total"],
          r["n_valid"], r["n_missing"], "是" if r["conserved"] else "否"]
         for r in report.n_ledger]))
    lines.append(f"守恒审计：检查 {cons.checked_rows} 行，"
                 f"违规 {len(cons.violations)} 行，"
                 f"通过：{'是' if cons.passed else '否'}。")
    lines.append("")

    lines.append("## 6. 分布同报完整性审计")
    lines.append("")
    lines.append(f"- 必报点估计字段：{', '.join(comp.required_point)}")
    lines.append(f"- 必报分布字段（{len(comp.required_distribution)} 项）："
                 f"{', '.join(comp.required_distribution)}")
    lines.append(f"- 检查行数：{comp.checked_rows}；"
                 f"缺分布的行：{len(comp.missing_by_row)}；"
                 f"通过：{'是' if comp.passed else '否'}。")
    lines.append("")

    lines.append("## 7. 口径说明")
    lines.append("")
    lines.append(f"- 分位数：{config['quantile_kind']}（位置 1+(n-1)p，"
                 "R/numpy linear 口径）。")
    lines.append("- 方差：同时报总体方差(/n)与样本方差(/n-1)；"
                 "标准差为对应平方根。")
    lines.append(f"- 异常值：1.5×IQR（k={config['iqr_outlier_k']}）与 "
                 f"3×MAD（k={config['mad_outlier_k']}，未缩放 MAD）；"
                 "两种规则分别列明细。")
    lines.append(f"- MAD 缩放因子：{config['mad_scale_factor']}（正态一致性，"
                 "仅作参考列，异常值规则使用未缩放 MAD）。")
    lines.append(f"- 正态性：{config['normality_method']}（Jarque-Bera，"
                 "p 值来自 chi2(2) 生存函数，本文件内实现）。")
    lines.append(f"- 均值置信区间：固定种子百分位 bootstrap，"
                 f"B={config['bootstrap_replications']}，"
                 f"置信水平={config['confidence_level']}。")
    lines.append("- 变异系数 CV = 样本标准差 / |均值|；均值近零时按约定记 0，"
                 "该单元的 CV 不可解释。")
    lines.append("- 本报告是描述统计，不是假设检验；不构成任何显著性或因果结论。")
    lines.append("")
    return "\n".join(lines)


def render_verification(report: DescriptiveReport,
                        config: Mapping[str, Any],
                        spec: Any,
                        selftest_cases: Sequence[Mapping[str, Any]]
                        ) -> dict[str, Any]:
    """核验记录：三条验收标准的程序化复核结果与口径。"""
    cov = report.coverage
    comp = report.completeness
    cons = report.conservation
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "artifact": spec.artifact,
        "spec_acceptance": spec.acceptance,
        "criteria": {
            "point_and_distribution_co_reported": comp.passed,
            "sample_size_transparent": cons.passed,
            "no_selective_subset_reporting": cov.passed,
        },
        "point_fields": list(comp.required_point),
        "distribution_fields": list(comp.required_distribution),
        "distribution_missing_by_row": dict(comp.missing_by_row),
        "coverage": cov.to_dict(),
        "hidden_items": cov.hidden_items,
        "conservation": cons.to_dict(),
        "n_ledger": report.n_ledger,
        "outlier_rules": {
            "iqr_k": config["iqr_outlier_k"],
            "mad_k": config["mad_outlier_k"],
            "mad_scale_factor": config["mad_scale_factor"],
            "rules": list(DEFAULT_OUTLIER_RULES),
        },
        "normality": {
            "method": config["normality_method"],
            "df": 2,
        },
        "bootstrap": {
            "replications": config["bootstrap_replications"],
            "confidence_level": config["confidence_level"],
            "seed_base": config["seed"],
        },
        "quantile_kind": config["quantile_kind"],
        "percentile_probs": list(config["percentile_probs"]),
        "input_declaration": {
            "synthetic": report.synthetic,
            "notice": report.notice,
        },
        "self_test": {
            "total": len(selftest_cases),
            "passed": sum(1 for c in selftest_cases if c.get("passed")),
        },
        "generated_at": report.generated_at,
    }


def write_all_artifacts(store: Any, report: DescriptiveReport,
                        config: Mapping[str, Any], spec: Any,
                        selftest_cases: Sequence[Mapping[str, Any]]
                        ) -> list[str]:
    """把报告渲染成多格式产物并写盘，返回声明的相对路径清单。"""
    rows = render_csv_rows(report.units)
    store.write_csv(ARTIFACT_CSV, rows, fieldnames=list(CSV_FIELDS))
    store.write_json(ARTIFACT_JSON, render_json_payload(report))
    store.write_jsonl(ARTIFACT_JSONL, render_jsonl_records(report.units))
    store.write_text(ARTIFACT_MD,
                     render_markdown_report(report, config, spec))
    store.write_json(ARTIFACT_SELFTEST, {
        "total": len(selftest_cases),
        "passed": sum(1 for c in selftest_cases if c.get("passed")),
        "cases": list(selftest_cases),
    })
    store.write_json(ARTIFACT_VERIFICATION,
                     render_verification(report, config, spec,
                                         selftest_cases))
    return [
        ARTIFACT_CSV, ARTIFACT_JSON, ARTIFACT_JSONL, ARTIFACT_MD,
        ARTIFACT_SELFTEST, ARTIFACT_VERIFICATION,
    ]


# ---------------------------------------------------------------------------
# 8. self_test：≥40 个确定性用例，含已知参考值断言
#    不依赖任何外部文件、不联网；仅用本文件内的纯函数与内嵌数据。
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；浮点可给绝对容差。"""
    if tolerance > 0.0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) \
            and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(name: str, fn: Any, exc_type: type) -> dict[str, Any]:
    """验证某调用会抛出指定异常（不使用裸 pass）。"""
    outcome = "no_error"
    try:
        fn()
    except exc_type:
        outcome = "raised"
    except Exception as exc:  # noqa: BLE001
        outcome = f"wrong_error:{type(exc).__name__}"
    return {"name": name, "passed": outcome == "raised",
            "actual": outcome, "expected": "raised"}


def self_test() -> list[dict[str, Any]]:
    """返回 >=40 个确定性用例，全部应为 passed=True。"""
    cases: list[dict[str, Any]] = []
    add = cases.append

    # ---- 规格与契约 ----
    add(_case("spec_num_69_slug", spec_of(STEP_NUM).slug, SLUG))
    add(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
              ARTIFACT_CSV))
    add(_case("acceptance_text_matches",
              "主指标" in spec_of(STEP_NUM).acceptance, True))
    add(_case("csv_fields_start_with_base",
              tuple(CSV_FIELDS[:6]), BASE_FIELDS))
    add(_case("distribution_fields_in_csv",
              all(f in CSV_FIELDS for f in DISTRIBUTION_FIELDS), True))

    # ---- 数值内核：已知参考值 ----
    add(_case("log_gamma_5", log_gamma(5.0), math.log(24.0), tolerance=1e-9))
    add(_case("log_gamma_1", log_gamma(1.0), 0.0, tolerance=1e-9))
    add(_case("erf_zero", erf(0.0), 0.0, tolerance=1e-12))
    add(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-12))
    add(_case("normal_cdf_1p96", normal_cdf(1.96), 0.9750021,
              tolerance=1e-5))
    add(_case("normal_cdf_neg1p96", normal_cdf(-1.96), 0.0249979,
              tolerance=1e-5))
    add(_case("chi2_sf_df1_3p84146", chi2_sf(3.84146, 1), 0.05,
              tolerance=1e-4))
    add(_case("chi2_sf_df2_5p99146", chi2_sf(5.99146, 2), 0.05,
              tolerance=1e-4))
    add(_case("chi2_sf_df2_exp", chi2_sf(1.0, 2), math.exp(-0.5),
              tolerance=1e-9))

    # ---- 分位数（type-7 线性插值）已知参考值 ----
    base = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    sbase = sorted(base)
    add(_case("quantile_p0", linear_quantile(sbase, 0.0), 1.0))
    add(_case("quantile_p1", linear_quantile(sbase, 1.0), 10.0))
    add(_case("quantile_q1_1_to_10", linear_quantile(sbase, 0.25), 3.25,
              tolerance=1e-12))
    add(_case("quantile_q3_1_to_10", linear_quantile(sbase, 0.75), 7.75,
              tolerance=1e-12))
    add(_case("quantile_p50_1_to_10", linear_quantile(sbase, 0.5), 5.5,
              tolerance=1e-12))
    add(_case("quantile_p90_1_to_10", linear_quantile(sbase, 0.9), 9.1,
              tolerance=1e-12))
    add(_case("quantile_even_four_p50",
              linear_quantile([1.0, 2.0, 3.0, 4.0], 0.5), 2.5,
              tolerance=1e-12))
    add(_case("quantile_singleton", linear_quantile([7.0], 0.37), 7.0))
    add(_case("quantile_bad_p_raises",
              _expect_raises("qbad", lambda: linear_quantile(sbase, 1.5),
                             NumericKernelError)["passed"], True))

    # ---- 中心趋势 / 离散 / 形态 已知参考值 ----
    add(_case("mean_1_to_10", arithmetic_mean(base), 5.5))
    add(_case("median_1_to_10", median_value(sbase), 5.5))
    add(_case("var_pop_1_to_10", population_variance(base), 8.25,
              tolerance=1e-12))
    add(_case("var_sample_1_to_10", sample_variance(base), 82.5 / 9.0,
              tolerance=1e-12))
    add(_case("sd_pop_1_to_10", population_sd(base), math.sqrt(8.25),
              tolerance=1e-12))
    add(_case("sd_sample_1_to_10", sample_sd(base), math.sqrt(82.5 / 9.0),
              tolerance=1e-12))
    add(_case("mad_1_to_10", median_absolute_deviation(base), 2.5,
              tolerance=1e-12))
    add(_case("iqr_1_to_10", interquartile_range(sbase), 4.5,
              tolerance=1e-12))
    add(_case("range_1_to_10", value_range(sbase), 9.0))
    add(_case("cv_1_to_10",
              coefficient_of_variation(math.sqrt(82.5 / 9.0), 5.5),
              math.sqrt(82.5 / 9.0) / 5.5, tolerance=1e-12))
    add(_case("cv_mean_zero_guard", coefficient_of_variation(2.0, 0.0), 0.0))
    add(_case("skewness_symmetric_zero", skewness_g1(base), 0.0,
              tolerance=1e-12))
    add(_case("skew_adjusted_symmetric_zero", skewness_adjusted(base), 0.0,
              tolerance=1e-12))
    add(_case("kurtosis_1_to_10", kurtosis_pearson(base), 293.0 / 165.0,
              tolerance=1e-9))
    add(_case("excess_kurtosis_1_to_10", excess_kurtosis(base),
              -202.0 / 165.0, tolerance=1e-9))
    add(_case("excess_kurtosis_adjusted_1_to_10",
              excess_kurtosis_adjusted(base), -1.2, tolerance=1e-9))
    right = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 100.0]
    left = [1.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0,
            100.0, 100.0]
    add(_case("right_skew_positive", skewness_g1(right) > 0.0, True))
    add(_case("left_skew_negative", skewness_g1(left) < 0.0, True))
    add(_case("degenerate_kurtosis", kurtosis_pearson([5.0] * 6), 3.0))
    add(_case("degenerate_excess", excess_kurtosis([5.0] * 6), 0.0))

    # ---- 异常值检测（两种规则） ----
    add(_case("iqr_outliers_none", detect_outliers_iqr(
        sbase, k=1.5, q1=3.25, q3=7.75)[0], []))
    with_out = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0]
    add(_case("iqr_outliers_100", detect_outliers_iqr(
        sorted(with_out), k=1.5,
        q1=linear_quantile(sorted(with_out), 0.25),
        q3=linear_quantile(sorted(with_out), 0.75))[0], [100.0]))
    add(_case("mad_outliers_100", detect_outliers_mad(
        sorted(with_out), median=5.5, mad_raw=2.5, k=3.0)[0], [100.0]))
    add(_case("mad_outliers_none_constant", detect_outliers_mad(
        sorted([5.0] * 8), median=5.0, mad_raw=0.0, k=3.0)[0], []))

    # ---- Jarque-Bera 与 p 值 ----
    jb = jarque_bera_statistic(skewness_g1(base), kurtosis_pearson(base),
                               len(base))
    expected_jb = (10.0 / 6.0) * ((293.0 / 165.0 - 3.0) ** 2 / 4.0)
    add(_case("jarque_bera_formula", jb.statistic, expected_jb,
              tolerance=1e-9))
    add(_case("jarque_bera_symmetric_value", jb.statistic, 0.6244873,
              tolerance=1e-4))
    add(_case("jarque_bera_df2", jb.df, 2))
    add(_case("jarque_bera_p_exp", jb.p_value,
              math.exp(-jb.statistic / 2.0), tolerance=1e-9))

    # ---- bootstrap 均值 CI（固定种子、确定性） ----
    b1 = bootstrap_mean_ci(base, replications=400, level=0.95, seed=12345)
    b2 = bootstrap_mean_ci(base, replications=400, level=0.95, seed=12345)
    add(_case("bootstrap_reproducible", (b1.lower, b1.upper),
              (b2.lower, b2.upper)))
    add(_case("bootstrap_ordered", b1.ordered, True))
    add(_case("bootstrap_contains_mean",
              b1.lower <= 5.5 + 1e-9 and b1.upper >= 5.5 - 1e-9, True))
    bc = bootstrap_mean_ci([5.0] * 8, replications=100, level=0.9,
                           seed=7)
    add(_case("bootstrap_constant_lower", bc.lower, 5.0, tolerance=1e-9))
    add(_case("bootstrap_constant_upper", bc.upper, 5.0, tolerance=1e-9))

    # ---- 解析与守恒 ----
    tokens = frozenset(DEFAULT_MISSING_TOKENS)
    add(_case("coerce_float_string", coerce_number("3.5", tokens), 3.5))
    add(_case("coerce_none", coerce_number(None, tokens), None))
    add(_case("coerce_na", coerce_number("NA", tokens), None))
    add(_case("coerce_bool_is_missing", coerce_number(True, tokens), None))
    add(_case("coerce_nan_is_missing", coerce_number(float("nan"), tokens),
              None))
    sv = parse_sample([1.0, 2.0, None, "NA", 3.0], tokens)
    add(_case("parse_sample_n_total", sv.n_total, 5))
    add(_case("parse_sample_n_valid", sv.n_valid, 3))
    add(_case("parse_sample_n_missing", sv.n_missing, 2))
    add(_case("parse_sample_values", sv.values, [1.0, 2.0, 3.0]))
    add(_case("parse_sample_conserved", sv.conserved, True))
    add(_case("parse_sample_missing_indices", sv.missing_indices, [2, 3]))

    # ---- 覆盖审计（不选择性报告子集） ----
    full_cov = coverage_audit(
        {"g1||m1", "g1||m2", "g2||m1", "g2||m2"},
        {"g1", "g2"}, {"m1", "m2"},
        {"g1||m1", "g1||m2", "g2||m1", "g2||m2"},
        {"g1", "g2"}, {"m1", "m2"})
    add(_case("coverage_full_pass", full_cov.passed, True))
    add(_case("coverage_full_no_hidden", full_cov.hidden_items, []))
    selective = coverage_audit(
        {"g1||m1", "g1||m2", "g2||m1", "g2||m2"},
        {"g1", "g2"}, {"m1", "m2"},
        {"g1||m1", "g2||m2"},
        {"g1", "g2"}, {"m1", "m2"})
    add(_case("coverage_detects_hidden", selective.passed, False))
    add(_case("coverage_hidden_lists_two", len(selective.hidden_cells), 2))
    add(_case("coverage_hidden_item_present",
              "g1||m2" in selective.hidden_items, True))

    # ---- 分布同报完整性审计 ----
    complete_row = {f: 0.5 for f in CSV_STAT_FIELDS}
    complete_row.update({"scope": "by_group", "group": "g",
                         "metric": "m", "n_total": 5,
                         "n_valid": 4, "n_missing": 1})
    comp_ok = distribution_completeness_audit([complete_row])
    add(_case("completeness_full_pass", comp_ok.passed, True))
    add(_case("completeness_checked_rows", comp_ok.checked_rows, 1))
    incomplete_row = dict(complete_row)
    incomplete_row.pop("excess_kurtosis")
    comp_bad = distribution_completeness_audit([incomplete_row])
    add(_case("completeness_detects_missing_distribution",
              comp_bad.passed, False))
    add(_case("completeness_missing_field_named",
              "excess_kurtosis" in comp_bad.missing_by_row.get(
                  "by_group|g|m", []), True))
    cons_ok = conservation_audit([complete_row])
    add(_case("conservation_full_pass", cons_ok.passed, True))
    bad_cons = dict(complete_row)
    bad_cons["n_total"] = 99
    add(_case("conservation_detects_violation",
              conservation_audit([bad_cons]).passed, False))

    # ---- describe_vector 全字段 ----
    cfg = {
        "min_valid_obs": DEFAULT_MIN_VALID_OBS,
        "mad_scale_factor": DEFAULT_MAD_SCALE_FACTOR,
        "iqr_outlier_k": DEFAULT_IQR_OUTLIER_K,
        "mad_outlier_k": DEFAULT_MAD_OUTLIER_K,
        "quantile_kind": DEFAULT_QUANTILE_KIND,
        "percentile_probs": DEFAULT_PERCENTILE_PROBS,
    }
    bundle = describe_vector(base, cfg)
    add(_case("describe_mean", bundle["mean"], 5.5, tolerance=1e-12))
    add(_case("describe_q1", bundle["q1"], 3.25, tolerance=1e-12))
    add(_case("describe_excess_kurtosis", bundle["excess_kurtosis"],
              -202.0 / 165.0, tolerance=1e-9))
    add(_case("describe_has_all_csv_stat_fields",
              all(f in bundle for f in CSV_STAT_FIELDS
                  if f not in ("jarque_bera", "jarque_bera_p",
                               "ci_lower", "ci_upper", "ci_level",
                               "bootstrap_replications")), True))
    add(_case("describe_empty_raises",
              _expect_raises("de", lambda: describe_vector([], cfg),
                             SampleShapeError)["passed"], True))
    add(_case("describe_too_few_raises",
              _expect_raises("dtf", lambda: describe_vector([1.0, 2.0], cfg),
                             SampleShapeError)["passed"], True))

    # ---- 数据模型 JSON 往返一致 ----
    # 真实 run() 由 _make_unit 补齐正态性与置信区间字段；这里手工补齐，
    # 使 demo 单元与真实产物列集合一致，CSV 往返完整性断言才有意义。
    full_stats = dict(bundle)
    full_stats["jarque_bera"] = jb.statistic
    full_stats["jarque_bera_p"] = jb.p_value
    full_stats["ci_lower"] = b1.lower
    full_stats["ci_upper"] = b1.upper
    full_stats["ci_level"] = b1.level
    full_stats["bootstrap_replications"] = b1.replications
    unit = DescriptiveUnit(
        scope="by_group", group="g", metric="m",
        n_total=5, n_valid=4, n_missing=1, stats=full_stats)
    add(_case("roundtrip_sample_vector",
              SampleVector.from_dict(sv.to_dict()).to_dict(), sv.to_dict()))
    add(_case("roundtrip_normality",
              NormalityStatistic.from_dict(jb.to_dict()).to_dict(),
              jb.to_dict()))
    add(_case("roundtrip_bootstrap",
              BootstrapCI.from_dict(b1.to_dict()).to_dict(), b1.to_dict()))
    add(_case("roundtrip_unit",
              DescriptiveUnit.from_dict(unit.to_dict()).to_dict(),
              unit.to_dict()))
    add(_case("roundtrip_coverage",
              CoverageAudit.from_dict(full_cov.to_dict()).to_dict(),
              full_cov.to_dict()))
    add(_case("roundtrip_completeness",
              DistributionCompleteness.from_dict(
                  comp_ok.to_dict()).to_dict(), comp_ok.to_dict()))
    add(_case("roundtrip_conservation",
              ConservationAudit.from_dict(cons_ok.to_dict()).to_dict(),
              cons_ok.to_dict()))

    parsed_demo = ParsedInput(
        study_label="demo", description="d", synthetic=True,
        notice=SELFTEST_NOTICE, primary_metrics=["m"],
        groups=["g"], group_metrics={"g": {"m": [1.0, 2.0, None]}},
        all_metrics=["m"])
    add(_case("roundtrip_parsed_input",
              ParsedInput.from_dict(parsed_demo.to_dict()).to_dict(),
              parsed_demo.to_dict()))

    report_demo = DescriptiveReport(
        units=[unit], coverage=full_cov, completeness=comp_ok,
        conservation=cons_ok, config={"seed": 1},
        n_ledger=[{"scope": "by_group", "group": "g", "metric": "m",
                   "n_total": 5, "n_valid": 4, "n_missing": 1,
                   "conserved": True}],
        synthetic=True, notice=SELFTEST_NOTICE,
        spec_duty="d", spec_acceptance="a", generated_at="t")
    add(_case("roundtrip_report",
              DescriptiveReport.from_dict(report_demo.to_dict()).to_dict(),
              report_demo.to_dict()))

    # ---- 渲染与 CSV 往返复算（纯内存 StringIO，不依赖外部文件） ----
    rows = render_csv_rows([unit])
    add(_case("render_csv_row_count", len(rows), 1))
    add(_case("render_csv_all_fields", all(f in rows[0] for f in CSV_FIELDS),
              True))
    buf = _io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(CSV_FIELDS),
                            lineterminator="\n")
    writer.writeheader()
    writer.writerow(rows[0])
    buf.seek(0)
    reader = csv.DictReader(buf)
    read_rows = [dict(r) for r in reader]
    add(_case("csv_roundtrip_row_count", len(read_rows), 1))
    add(_case("csv_roundtrip_mean_value",
              float(read_rows[0]["mean"]), round(bundle["mean"], 6),
              tolerance=1e-9))
    add(_case("csv_roundtrip_conservation",
              int(read_rows[0]["n_total"]),
              int(read_rows[0]["n_valid"]) + int(read_rows[0]["n_missing"])))
    add(_case("csv_roundtrip_completeness",
              distribution_completeness_audit(read_rows).passed, True))
    add(_case("render_jsonl_count", len(render_jsonl_records([unit])), 1))
    add(_case("jsonl_record_has_stats",
              "stats" in render_jsonl_records([unit])[0], True))

    # ---- sets 与集合键 ----
    add(_case("cell_key_format", cell_key("g", "m"), "g||m"))
    add(_case("seed_for_deterministic",
              seed_for("by_group", "g", "m", {"seed": 0}),
              seed_for("by_group", "g", "m", {"seed": 0})))
    add(_case("sets_from_units_scopes",
              sets_from_units([unit, DescriptiveUnit(
                  scope="overall", group="__OVERALL__", metric="m",
                  n_total=5, n_valid=4, n_missing=1, stats={})],
                  "__OVERALL__")[2], {"m"}))

    return cases


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step069(Step):
    """069 descriptive_stats：纯标准库描述统计与三条验收标准的程序化复核。"""

    SPEC_NUM = 69  # 与 steps_data.py 的 num=69 对应（审计按字面量校验）
    requires_human = False
    description = ("逐组/整体计算描述统计，主指标与分布同报、样本量透明、"
                   "程序化比对输入全集与报告全集以防选择性报告")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.units: list[DescriptiveUnit] = []
        self.report: DescriptiveReport | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.input_sets: tuple[set[str], set[str], set[str]] = (
            set(), set(), set())

    def run(self) -> StepResult:
        ctx = self.ctx
        ctx.event("load_inputs", inputs=[INPUT_NAME])
        payload = load_input(ctx)
        self.config = effective_config(ctx)
        self.parsed = parse_input(payload, self.config)
        assert self.parsed is not None
        self.units = build_units(self.parsed, self.config)

        self.input_sets = sets_from_input(self.parsed)
        reported = sets_from_units(self.units, self.config["overall_label"])
        coverage = coverage_audit(
            self.input_sets[0], self.input_sets[1], self.input_sets[2],
            reported[0], reported[1], reported[2])
        if not coverage.passed:
            raise CoverageError(
                "输入全集与报告全集不一致，存在被隐藏项："
                + ", ".join(coverage.hidden_items))

        rows = render_csv_rows(self.units)
        completeness = distribution_completeness_audit(rows)
        conservation = conservation_audit(rows)
        ledger = build_ledger(self.units)
        spec = spec_of(STEP_NUM)
        self.selftest_results = self_test()

        self.report = DescriptiveReport(
            units=self.units,
            coverage=coverage,
            completeness=completeness,
            conservation=conservation,
            config=_serializable_config(self.config),
            n_ledger=ledger,
            synthetic=self.parsed.synthetic,
            notice=self.parsed.notice,
            spec_duty=spec.duty,
            spec_acceptance=spec.acceptance,
            generated_at=io.utc_now_iso(),
        )
        written = write_all_artifacts(
            self.store, self.report, self.config, spec,
            self.selftest_results)

        return ctx.result(
            artifacts=written,
            metrics={
                "n_units": len(self.units),
                "n_by_group_units": sum(1 for u in self.units
                                        if u.scope == "by_group"),
                "n_overall_units": sum(1 for u in self.units
                                       if u.scope == "overall"),
                "n_expected_cells": len(self.input_sets[0]),
                "hidden_items_count": len(coverage.hidden_items),
                "distribution_fields_required":
                    len(completeness.required_distribution),
                "completeness_passed": completeness.passed,
                "conservation_passed": conservation.passed,
                "coverage_passed": coverage.passed,
                "selftest_passed": sum(1 for c in self.selftest_results
                                       if c.get("passed")),
                "selftest_total": len(self.selftest_results),
                "total_iqr_outliers": sum(
                    int(u.stats["iqr_outlier_count"]) for u in self.units),
                "total_mad_outliers": sum(
                    int(u.stats["mad_outlier_count"]) for u in self.units),
                "data_origin": ("SYNTHETIC_SELFTEST"
                                if self.parsed.synthetic
                                else "RESEARCHER_INPUT"),
            },
            note=("逐观测实时计算描述统计；每个单元同报点估计与分布、逐行"
                  "声明样本量、程序化比对输入与报告全集，不做选择性报告"),
        )

    def _checks(self) -> list[Check]:
        """基于读回产物内容做真实复算的验收断言（>=10 条）。"""
        checks: list[Check] = []
        store = self.store
        assert self.report is not None and self.parsed is not None
        spec = spec_of(STEP_NUM)

        csv_path = store.resolve(ARTIFACT_CSV)
        json_path = store.resolve(ARTIFACT_JSON)
        md_path = store.resolve(ARTIFACT_MD)
        verification_path = store.resolve(ARTIFACT_VERIFICATION)

        checks.append(Check(
            "main_csv_artifact_exists",
            csv_path.is_file(),
            f"主产物 {ARTIFACT_CSV} {'存在' if csv_path.is_file() else '缺失'}",
            ARTIFACT_CSV))

        rows: list[dict[str, Any]] = []
        if csv_path.is_file():
            rows = io.read_csv(csv_path)
        checks.append(Check(
            "csv_readable_by_stdlib",
            bool(rows) and all(f in rows[0] for f in CSV_FIELDS),
            f"读回 {len(rows)} 行，表头字段 {len(CSV_FIELDS)} 个",
            ARTIFACT_CSV))

        checks.append(Check(
            "csv_row_count_matches_units",
            bool(rows) and len(rows) == len(self.units),
            f"CSV 行数 {len(rows)} 应等于报告单元数 {len(self.units)}",
            ARTIFACT_CSV))

        recomputed_completeness = distribution_completeness_audit(rows)
        checks.append(Check(
            "point_and_distribution_co_reported_all_rows",
            recomputed_completeness.passed,
            f"逐行核对点估计+{len(recomputed_completeness.required_distribution)}"
            f" 项分布描述，缺失行数 {len(recomputed_completeness.missing_by_row)}",
            ARTIFACT_CSV))

        header = set(rows[0].keys()) if rows else set()
        dist_in_header = all(f in header for f in DISTRIBUTION_FIELDS)
        checks.append(Check(
            "distribution_fields_present_in_header",
            dist_in_header,
            f"分布描述字段 {len(DISTRIBUTION_FIELDS)} 项均在表头",
            ARTIFACT_CSV))

        recomputed_conservation = conservation_audit(rows)
        checks.append(Check(
            "sample_size_conservation_all_rows",
            recomputed_conservation.passed,
            f"逐行复算 N=有效N+缺失N，违规 "
            f"{len(recomputed_conservation.violations)} 行",
            ARTIFACT_CSV))

        n_columns_ok = bool(rows) and all(
            f in header for f in ("n_total", "n_valid", "n_missing"))
        positive_valid = bool(rows) and all(
            int(r["n_valid"]) > 0 for r in rows)
        checks.append(Check(
            "sample_size_columns_present_and_positive",
            n_columns_ok and positive_valid,
            "每行列明 N/有效N/缺失数且有效N>0",
            ARTIFACT_CSV))

        reported_from_csv = recompute_reported_sets_from_rows(rows)
        recomputed_coverage = coverage_audit(
            self.input_sets[0], self.input_sets[1], self.input_sets[2],
            reported_from_csv[0], reported_from_csv[1],
            reported_from_csv[2])
        checks.append(Check(
            "no_hidden_input_cells",
            not recomputed_coverage.hidden_cells,
            f"输入单元 {len(self.input_sets[0])} 个，报告单元 "
            f"{len(reported_from_csv[0])} 个，被隐藏 "
            f"{len(recomputed_coverage.hidden_cells)} 个",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "no_hidden_metrics_or_groups",
            not recomputed_coverage.hidden_metrics
            and not recomputed_coverage.hidden_groups,
            f"隐藏指标 {len(recomputed_coverage.hidden_metrics)} 个，"
            f"隐藏分组 {len(recomputed_coverage.hidden_groups)} 个",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "reported_cells_equal_expected_no_selective_subset",
            recomputed_coverage.passed
            and set(recomputed_coverage.reported_cells)
            == set(recomputed_coverage.expected_cells)
            and not recomputed_coverage.extra_cells,
            "报告集合与输入全集严格相等（既无隐藏也无多报）",
            ARTIFACT_VERIFICATION))

        by_group_rows = [r for r in rows if r.get("scope") == "by_group"]
        overall_rows = [r for r in rows if r.get("scope") == "overall"]
        checks.append(Check(
            "overall_unit_for_every_metric",
            len(overall_rows) == len(self.parsed.all_metrics)
            and {r["metric"] for r in overall_rows}
            == set(self.parsed.all_metrics),
            f"整体单元 {len(overall_rows)} 个覆盖 "
            f"{len(self.parsed.all_metrics)} 个指标",
            ARTIFACT_CSV))

        checks.append(Check(
            "by_group_unit_for_every_input_cell",
            len(by_group_rows) == len(self.input_sets[0]),
            f"逐组单元 {len(by_group_rows)} 行 = 输入组合 "
            f"{len(self.input_sets[0])} 个",
            ARTIFACT_CSV))

        ci_ordered = bool(rows) and all(
            float(r["ci_lower"]) <= float(r["ci_upper"]) + EPS
            for r in rows)
        checks.append(Check(
            "bootstrap_ci_ordered_all_rows",
            ci_ordered,
            "每行 bootstrap 均值置信区间下界 <= 上界",
            ARTIFACT_CSV))

        jb_finite = bool(rows) and all(
            math.isfinite(float(r["jarque_bera"]))
            and float(r["jarque_bera"]) >= 0.0
            and 0.0 <= float(r["jarque_bera_p"]) <= 1.0
            for r in rows)
        checks.append(Check(
            "jarque_bera_finite_and_p_bounded",
            jb_finite,
            "每行 Jarque-Bera 统计量有限且 p 值在 [0,1]",
            ARTIFACT_CSV))

        both_rules = bool(rows) and all(
            f in header for f in ("iqr_outlier_count", "mad_outlier_count",
                                  "iqr_outlier_values", "mad_outlier_values"))
        checks.append(Check(
            "both_outlier_rules_reported_with_details",
            both_rules,
            "1.5×IQR 与 3×MAD 两种规则均列计数与明细",
            ARTIFACT_CSV))

        json_obj: dict[str, Any] = {}
        if json_path.is_file():
            json_obj = io.read_json(json_path)
        rebuilt = DescriptiveReport.from_dict(json_obj) if json_obj else None
        checks.append(Check(
            "structured_json_roundtrip",
            rebuilt is not None and rebuilt.to_dict() == json_obj,
            "结构化 JSON 可重建为等价报告对象",
            ARTIFACT_JSON))

        verification_obj: dict[str, Any] = {}
        if verification_path.is_file():
            verification_obj = io.read_json(verification_path)
        criteria = verification_obj.get("criteria", {})
        checks.append(Check(
            "verification_declares_three_criteria",
            all(criteria.get(k) is True for k in (
                "point_and_distribution_co_reported",
                "sample_size_transparent",
                "no_selective_subset_reporting"))
            and spec.acceptance in verification_obj.get(
                "spec_acceptance", ""),
            "核验记录逐条声明三条验收标准结论与原始验收文字",
            ARTIFACT_VERIFICATION))

        md_text = md_path.read_text(encoding=io.ENCODING) \
            if md_path.is_file() else ""
        checks.append(Check(
            "markdown_report_contains_all_metrics_and_criterion",
            bool(md_text) and all(m in md_text
                                  for m in self.parsed.all_metrics)
            and spec.acceptance in md_text,
            "分布报告包含全部指标名与原始验收标准文字",
            ARTIFACT_MD))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c.get("passed") for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c.get('passed'))}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        selftest_declaration_ok = (not self.ctx.is_selftest) or (
            self.parsed.synthetic
            and self.parsed.notice == SELFTEST_NOTICE)
        checks.append(Check(
            "selftest_material_declared_synthetic",
            selftest_declaration_ok,
            "自检模式输入显式声明 synthetic 与合成材料声明",
            ARTIFACT_VERIFICATION))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


def _serializable_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """把配置里的 frozenset/tuple 转成可 JSON 序列化的 list。"""
    out: dict[str, Any] = {}
    for key, value in config.items():
        if isinstance(value, (frozenset, set)):
            out[key] = sorted(str(v) for v in value)
        elif isinstance(value, tuple):
            out[key] = list(value)
        else:
            out[key] = value
    return out


STEP_CLASS = Step069


# ---------------------------------------------------------------------------
# 10. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 069 descriptive_stats：纯标准库描述统计与验收复核")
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
        failed = [c for c in cases if not c.get("passed")]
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
    sys.exit(main())
