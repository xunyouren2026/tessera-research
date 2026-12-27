# -*- coding: utf-8 -*-
"""步骤 072/100 · sensitivity_analysis（换口径 / 子集的稳健性分析）。

规格唯一来源：项目根 steps_data.py 的 num=72 记录，本模块不另写一套规格。
    职责  : 换评估口径/子集，检验结论稳健性
    输入  : 070（本步另要求研究者录入 072_input.json 作为待分析材料）
    输出  : 稳健性报告
    产物  : outputs/072_robustness.json
    验收  : 变体预先声明；robustness 量化；<1.0 时必须进局限性

本模块把「预先声明的评估变体 + 真实评估集 + 主实验结论」转成可冻结、
可拦截、可确定性重算、可逐条复核的稳健性记录。真实完成的工作：

    1. 变体预先声明：每个变体含 id / 变更维度 / 取值 / 声明时间；声明
       时间必须严格早于运行时间戳；声明清单计算冻结 SHA-256 指纹；运行期
       任何未出现在冻结清单里的变体，一律由守卫拦截并抛专门异常。
    2. 固定种子确定性运行：在真实评估集上按各变体口径逐条计算主指标，
       配对 t 检验用本文件内联的正则不完全 beta 连分数内核真实求值，
       主指标、显著性、方向、阈值达标全部由评估集算出，不硬编码。
    3. robustness 量化：定义为「保持主结论的变体数 / 变体总数」，同时给出
       指标极差、标准差、变异系数、最坏变体与结论翻转清单；阈值与判定
       口径在报告中成文，可复核。
    4. 局限性闭环：robustness < 目标阈值时，为每个失败 / 翻转变体生成
       局限性议程条目并逐条核对覆盖，缺失即判不合格；等于目标阈值时如实
       标注无需新增条目。两条分支都有内嵌自测覆盖。
    5. 逐变体记录与 SHA-256 哈希链、独立第二遍可复核重算、多格式渲染
       （JSON 主产物 + CSV / JSONL / Markdown + 局限性议程表 + 稳健性报告）。

它明确不做、也绝不伪装做的事：
    * 不替研究者写研究结论，不把格式层面的合法性夸大为内容已核实；
    * 不在正文里写死任何主指标、概率值或方向，全部由评估集真实算出；
    * 不把合成自检材料当科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把编号不小于本步的步骤当作上游读取（如实记为不可引用）；
    * 不代替人工撰写局限性章节，只生成待人工处理的议程条目与证据引用。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 072_sensitivity_analysis/s072_sensitivity_analysis.py --self-test
    python 072_sensitivity_analysis/s072_sensitivity_analysis.py --selftest
    python -m research_agent run 072 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（072_sensitivity_analysis/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的方法学枚举（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 72
SLUG = "sensitivity_analysis"

INPUT_NAME = "072_input"

ARTIFACT_MAIN = "072_robustness.json"
ARTIFACT_DECLARATIONS = "072_variant_declarations.json"
ARTIFACT_VARIANTS_CSV = "072_variants.csv"
ARTIFACT_VARIANTS_JSONL = "072_variants.jsonl"
ARTIFACT_AGENDA_CSV = "072_limitation_agenda.csv"
ARTIFACT_REPORT_MD = "072_robustness_report.md"
ARTIFACT_SELFTEST = "072_self_test.json"
ARTIFACT_VERIFICATION = "072_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 允许的变更维度：一个变体只在一个维度上偏离主实验条件。
VARIANT_DIMENSIONS = frozenset({
    "metric", "subset", "perturbation", "seed", "weighting",
})

# metric 维度允许的聚合口径取值。
METRIC_VALUES = frozenset({
    "mean", "median", "trimmed_mean", "weighted_mean",
})

# subset 维度取值前缀：all / stratum:X / leave_one_out:id / top_fraction:f
SUBSET_PREFIXES = ("all", "stratum:", "leave_one_out:", "top_fraction:")

# perturbation 维度取值前缀：scale:c / shift:c / jitter:seed
PERTURBATION_PREFIXES = ("scale:", "shift:", "jitter:")

# seed 维度取值前缀：seed:N
SEED_PREFIX = "seed:"

# 结论保持判定的三个条件（顺序固定，写入报告口径）。
CONCLUSION_CONDITIONS = ("direction", "significant", "threshold_met")

# 主实验默认条件（当输入未显式给出时用于兜底的**方法学常量**，不是科研结论）。
PRIMARY_DEFAULT_METRIC = "mean"
PRIMARY_DEFAULT_SUBSET = "all"

DEFAULT_THRESHOLDS: dict[str, float | int] = {
    "alpha": 0.05,
    "practical_threshold": 1.0,
    "robustness_target": 1.0,
    "direction_epsilon": 1e-9,
    "trim_fraction": 0.1,
    "bootstrap_replications": 400,
    "min_samples_for_significance": 2,
}

# 可选上游交叉引用的目标步骤号。77 号不小于本步，运行时会被如实识别为
# 不可作为上游引用，不会调用框架的 upstream() 去读取未来步骤产物。
DEFAULT_CROSS_REFERENCE_STEPS = (61, 67, 77)

# 编译期正则。
ISO_DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
VARIANT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,47}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
NUMERIC_TOKEN_PATTERN = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
SAMPLE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
STRATUM_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,32}$")


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「输入材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class RobustnessInputError(ValueError):
    """072_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class DeclarationError(ValueError):
    """变体声明不合规：维度非法、取值无法解析、编号重复或声明时间过晚。"""


class DeclarationTimeError(DeclarationError):
    """变体声明时间未严格早于运行时间戳，违反预先声明约束。"""


class UndeclaredVariantError(RuntimeError):
    """运行期出现未出现在冻结声明清单中的变体，被守卫拦截。"""


class EvaluationError(ValueError):
    """评估集样本不合规或子集选择 / 扰动执行失败。"""


class AgendaClosureError(RuntimeError):
    """局限性议程未覆盖全部失败变体，闭环校验失败。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class EvalSample:
    """评估集中的一条配对观测。

    ``delta`` 由 treatment - baseline 真实算出，不存成写死字段；``weight``
    供加权口径使用，``stratum`` 供子集口径使用。
    """

    id: str
    baseline: float
    treatment: float
    weight: float = 1.0
    stratum: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "baseline": float(self.baseline),
            "treatment": float(self.treatment),
            "weight": float(self.weight),
            "stratum": self.stratum,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalSample":
        return cls(
            id=str(payload.get("id", "")),
            baseline=float(payload.get("baseline", 0.0)),
            treatment=float(payload.get("treatment", 0.0)),
            weight=float(payload.get("weight", 1.0)),
            stratum=str(payload.get("stratum", "")),
        )

    @property
    def delta(self) -> float:
        return self.treatment - self.baseline

    def validate(self, *, index: int) -> None:
        if not SAMPLE_ID_PATTERN.match(self.id):
            raise EvaluationError(f"评估样本第 {index + 1} 条 id 非法：{self.id!r}")
        if not math.isfinite(self.baseline) or not math.isfinite(self.treatment):
            raise EvaluationError(f"评估样本 {self.id} 的观测值非有限数")
        if not math.isfinite(self.weight) or self.weight < 0.0:
            raise EvaluationError(f"评估样本 {self.id} 的权重非法：{self.weight!r}")
        if self.stratum and not STRATUM_PATTERN.match(self.stratum):
            raise EvaluationError(f"评估样本 {self.id} 的分层标记非法")


@dataclass
class VariantDeclaration:
    """一条预先声明的评估变体。

    ``fingerprint`` 为声明内容（id/dimension/value/declared_at）的冻结
    SHA-256 指纹；声明一旦冻结，运行期不得追加或改写。
    """

    variant_id: str
    dimension: str
    value: str
    declared_at: str
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "dimension": self.dimension,
            "value": self.value,
            "declared_at": self.declared_at,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariantDeclaration":
        return cls(
            variant_id=str(payload.get("variant_id", "")),
            dimension=str(payload.get("dimension", "")),
            value=str(payload.get("value", "")),
            declared_at=str(payload.get("declared_at", "")),
            fingerprint=str(payload.get("fingerprint", "")),
        )

    def core(self) -> dict[str, Any]:
        """用于计算指纹的核心字段（不含指纹本身，避免自指）。"""
        return {
            "variant_id": self.variant_id,
            "dimension": self.dimension,
            "value": self.value,
            "declared_at": self.declared_at,
        }

    def computed_fingerprint(self) -> str:
        return sha256_text(canonical_json(self.core()))

    def validate(self, *, index: int) -> None:
        if not VARIANT_ID_PATTERN.match(self.variant_id):
            raise DeclarationError(
                f"变体声明第 {index + 1} 条 id 非法：{self.variant_id!r}")
        if self.dimension not in VARIANT_DIMENSIONS:
            raise DeclarationError(
                f"变体 {self.variant_id} 维度 {self.dimension!r} 不在允许集合")
        if not str(self.value).strip():
            raise DeclarationError(f"变体 {self.variant_id} 的取值为空")
        if not ISO_DATETIME_PATTERN.match(self.declared_at):
            raise DeclarationError(
                f"变体 {self.variant_id} 的声明时间非 ISO 8601：{self.declared_at!r}")


@dataclass
class DeclarationManifest:
    """冻结后的变体声明清单。

    ``manifest_fingerprint`` 为整份清单的 SHA-256 指纹，作为逐变体哈希链
    的链头（genesis）；运行期守卫只认这份冻结清单。
    """

    declarations: list[VariantDeclaration] = field(default_factory=list)
    manifest_fingerprint: str = ""
    frozen_at: str = ""
    policy: str = "declared_before_run_timestamp;sha256_frozen"

    def to_dict(self) -> dict[str, Any]:
        return {
            "declarations": [d.to_dict() for d in self.declarations],
            "manifest_fingerprint": self.manifest_fingerprint,
            "frozen_at": self.frozen_at,
            "policy": self.policy,
            "count": len(self.declarations),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeclarationManifest":
        raw = payload.get("declarations", [])
        if not isinstance(raw, list):
            raise DeclarationError("声明清单 declarations 必须是列表")
        return cls(
            declarations=[VariantDeclaration.from_dict(x)
                          if isinstance(x, Mapping) else VariantDeclaration(str(x), "", "", "")
                          for x in raw],
            manifest_fingerprint=str(payload.get("manifest_fingerprint", "")),
            frozen_at=str(payload.get("frozen_at", "")),
            policy=str(payload.get("policy", "")),
        )

    def index(self) -> dict[str, VariantDeclaration]:
        return {d.variant_id: d for d in self.declarations}

    @property
    def ids(self) -> list[str]:
        return [d.variant_id for d in self.declarations]


@dataclass
class ConditionResult:
    """一次评估的「主结论三条件 + 真实计算得到的量」。

    direction / significant / threshold_met 是与主实验比对是否保持的
    三个条件；effect 为主指标，p_two_sided 为配对 t 双侧概率值。
    """

    effect: float
    direction: str
    significant: bool
    threshold_met: bool
    p_two_sided: float
    t_stat: float
    df: int
    n_samples: int
    significance_testable: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "effect": float(self.effect),
            "direction": self.direction,
            "significant": bool(self.significant),
            "threshold_met": bool(self.threshold_met),
            "p_two_sided": float(self.p_two_sided),
            "t_stat": float(self.t_stat) if math.isfinite(self.t_stat) else None,
            "df": int(self.df),
            "n_samples": int(self.n_samples),
            "significance_testable": bool(self.significance_testable),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionResult":
        t_raw = payload.get("t_stat", 0.0)
        t_stat = float(t_raw) if t_raw is not None else math.inf
        return cls(
            effect=float(payload.get("effect", 0.0)),
            direction=str(payload.get("direction", "0")),
            significant=bool(payload.get("significant", False)),
            threshold_met=bool(payload.get("threshold_met", False)),
            p_two_sided=float(payload.get("p_two_sided", 1.0)),
            t_stat=t_stat,
            df=int(payload.get("df", 0)),
            n_samples=int(payload.get("n_samples", 0)),
            significance_testable=bool(payload.get("significance_testable", False)),
        )

    def conditions(self) -> dict[str, Any]:
        return {
            "direction": self.direction,
            "significant": bool(self.significant),
            "threshold_met": bool(self.threshold_met),
        }


@dataclass
class VariantRecord:
    """一个变体的完整运行记录，含哈希链字段。

    ``prev_hash`` 指向前一条记录的哈希，``record_hash`` = SHA-256(
    前一条哈希 + 本条除哈希外的规范化内容)。``failed_conditions`` 记录
    与主实验三条件不一致的项。
    """

    variant_id: str
    dimension: str
    value: str
    fingerprint: str
    effect: float
    direction: str
    significant: bool
    threshold_met: bool
    p_two_sided: float
    n_samples: int
    conclusion_kept: bool
    failed_conditions: list[str] = field(default_factory=list)
    condition_comparison: dict[str, Any] = field(default_factory=dict)
    applied: dict[str, Any] = field(default_factory=dict)
    seed: int = 0
    prev_hash: str = ""
    record_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "dimension": self.dimension,
            "value": self.value,
            "fingerprint": self.fingerprint,
            "effect": float(self.effect),
            "direction": self.direction,
            "significant": bool(self.significant),
            "threshold_met": bool(self.threshold_met),
            "p_two_sided": float(self.p_two_sided),
            "n_samples": int(self.n_samples),
            "conclusion_kept": bool(self.conclusion_kept),
            "failed_conditions": list(self.failed_conditions),
            "condition_comparison": dict(self.condition_comparison),
            "applied": dict(self.applied),
            "seed": int(self.seed),
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariantRecord":
        return cls(
            variant_id=str(payload.get("variant_id", "")),
            dimension=str(payload.get("dimension", "")),
            value=str(payload.get("value", "")),
            fingerprint=str(payload.get("fingerprint", "")),
            effect=float(payload.get("effect", 0.0)),
            direction=str(payload.get("direction", "0")),
            significant=bool(payload.get("significant", False)),
            threshold_met=bool(payload.get("threshold_met", False)),
            p_two_sided=float(payload.get("p_two_sided", 1.0)),
            n_samples=int(payload.get("n_samples", 0)),
            conclusion_kept=bool(payload.get("conclusion_kept", False)),
            failed_conditions=[str(x) for x in payload.get("failed_conditions", [])],
            condition_comparison=dict(payload.get("condition_comparison", {})),
            applied=dict(payload.get("applied", {})),
            seed=int(payload.get("seed", 0)),
            prev_hash=str(payload.get("prev_hash", "")),
            record_hash=str(payload.get("record_hash", "")),
        )

    def chain_content(self) -> dict[str, Any]:
        """哈希链输入：除两个哈希字段外的全部记录内容（顺序固定）。"""
        data = self.to_dict()
        data.pop("prev_hash", None)
        data.pop("record_hash", None)
        return data


@dataclass
class LimitationEntry:
    """局限性议程中的一条条目，对应一个失败 / 翻转变体。

    只生成待人工处理的议程记录与证据引用，不替研究者撰写研究结论。
    """

    entry_id: str
    variant_id: str
    dimension: str
    value: str
    failed_conditions: list[str] = field(default_factory=list)
    observed: dict[str, Any] = field(default_factory=dict)
    primary: dict[str, Any] = field(default_factory=dict)
    robustness: float = 0.0
    recommended_text: str = ""
    evidence_file: str = ""
    status: str = "open_for_writeup"

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "variant_id": self.variant_id,
            "dimension": self.dimension,
            "value": self.value,
            "failed_conditions": list(self.failed_conditions),
            "observed": dict(self.observed),
            "primary": dict(self.primary),
            "robustness": float(self.robustness),
            "recommended_text": self.recommended_text,
            "evidence_file": self.evidence_file,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LimitationEntry":
        return cls(
            entry_id=str(payload.get("entry_id", "")),
            variant_id=str(payload.get("variant_id", "")),
            dimension=str(payload.get("dimension", "")),
            value=str(payload.get("value", "")),
            failed_conditions=[str(x) for x in payload.get("failed_conditions", [])],
            observed=dict(payload.get("observed", {})),
            primary=dict(payload.get("primary", {})),
            robustness=float(payload.get("robustness", 0.0)),
            recommended_text=str(payload.get("recommended_text", "")),
            evidence_file=str(payload.get("evidence_file", "")),
            status=str(payload.get("status", "")),
        )

    def is_complete(self) -> bool:
        return bool(self.entry_id and self.variant_id and self.failed_conditions
                    and self.recommended_text and self.evidence_file
                    and self.status)


@dataclass
class RobustnessSummary:
    """robustness 量化的完整结果（指标离散度 + 结论翻转清单）。"""

    variant_total: int
    variant_kept: int
    robustness: float
    metric_mean: float
    metric_min: float
    metric_max: float
    metric_range: float
    metric_std: float
    metric_cv: float | None
    worst_variant: str
    worst_abs_deviation: float
    flipped_variant_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_total": int(self.variant_total),
            "variant_kept": int(self.variant_kept),
            "robustness": float(self.robustness),
            "metric_mean": float(self.metric_mean),
            "metric_min": float(self.metric_min),
            "metric_max": float(self.metric_max),
            "metric_range": float(self.metric_range),
            "metric_std": float(self.metric_std),
            "metric_cv": self.metric_cv,
            "worst_variant": self.worst_variant,
            "worst_abs_deviation": float(self.worst_abs_deviation),
            "flipped_variant_ids": list(self.flipped_variant_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RobustnessSummary":
        cv = payload.get("metric_cv", None)
        return cls(
            variant_total=int(payload.get("variant_total", 0)),
            variant_kept=int(payload.get("variant_kept", 0)),
            robustness=float(payload.get("robustness", 0.0)),
            metric_mean=float(payload.get("metric_mean", 0.0)),
            metric_min=float(payload.get("metric_min", 0.0)),
            metric_max=float(payload.get("metric_max", 0.0)),
            metric_range=float(payload.get("metric_range", 0.0)),
            metric_std=float(payload.get("metric_std", 0.0)),
            metric_cv=None if cv is None else float(cv),
            worst_variant=str(payload.get("worst_variant", "")),
            worst_abs_deviation=float(payload.get("worst_abs_deviation", 0.0)),
            flipped_variant_ids=[str(x) for x in
                                 payload.get("flipped_variant_ids", [])],
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、确定性序列化与哈希工具
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意 Unicode 空白折叠为单个 ASCII 空格并去掉首尾空白。"""
    return " ".join(str(text).split())


def canonical_json(obj: Any) -> str:
    """确定性 JSON 序列化：固定键序、紧凑分隔符、不转义非 ASCII。

    用于冻结指纹与哈希链输入，保证同一内容在任何一次运行都得到同一字节串。
    """
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可确定性序列化的类型：{type(value).__name__}")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def is_sha256_hex(text: str) -> bool:
    return bool(SHA256_HEX_PATTERN.match(str(text)))


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离，用于变体 id / 维度取值的规范化比对。"""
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
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def parse_iso_datetime(raw: Any) -> datetime:
    """把 ISO 8601 时间戳解析为带时区的 datetime；不合规即抛异常。"""
    text = str(raw).strip()
    if not ISO_DATETIME_PATTERN.match(text):
        raise DeclarationTimeError(f"时间戳非 ISO 8601 格式：{text!r}")
    normalized = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise DeclarationTimeError(f"时间戳无法解析：{text!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def declaration_precedes_run(declared_at: str, run_timestamp: str) -> bool:
    """声明时间严格早于运行时间戳（预先声明约束）。"""
    declared = parse_iso_datetime(declared_at)
    run = parse_iso_datetime(run_timestamp)
    return declared < run


def parse_numeric_token(token: str, *, where: str) -> float:
    if not NUMERIC_TOKEN_PATTERN.match(str(token)):
        raise DeclarationError(f"{where} 不是合法数值：{token!r}")
    value = float(token)
    if not math.isfinite(value):
        raise DeclarationError(f"{where} 不是有限数值：{token!r}")
    return value


def safe_token(text: str) -> str:
    return normalize_whitespace(text).strip()


# ---------------------------------------------------------------------------
# 4. 数值内核（全部本文件内联实现，标准库 only）
# ---------------------------------------------------------------------------

_LANCZOS_G = 7.0
_LANCZOS_COEF = (
    0.99999999999980993, 676.5203681218851, -1259.1392167224028,
    771.32342877765313, -176.61502916214059, 12.507343278686905,
    -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
)


def _log_gamma(x: float) -> float:
    """Lanczos 近似 log-Gamma（x > 0），用于正则不完全 beta 的前因子。"""
    if x < 0.5:
        return math.log(math.pi / math.sin(math.pi * x)) - _log_gamma(1.0 - x)
    z = x - 1.0
    series = _LANCZOS_COEF[0]
    for i in range(1, len(_LANCZOS_COEF)):
        series += _LANCZOS_COEF[i] / (z + i)
    t = z + _LANCZOS_G + 0.5
    return 0.5 * math.log(2.0 * math.pi) + (z + 0.5) * math.log(t) - t + math.log(series)


def _betacf(a: float, b: float, x: float) -> float:
    """正则不完全 beta 的连分数（Lentz 算法，Numerical Recipes 形式）。"""
    max_iterations = 300
    eps = 3.0e-14
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iterations + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_beta(a: float, b: float, x: float) -> float:
    """正则不完全 beta 函数 I_x(a, b)，取值域 [0, 1]。"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(
        _log_gamma(a + b) - _log_gamma(a) - _log_gamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        value = front * _betacf(a, b, x) / a
    else:
        value = 1.0 - front * _betacf(b, a, 1.0 - x) / b
    return min(1.0, max(0.0, value))


def _student_t_sf(t: float, df: float) -> float:
    """学生 t 分布上尾概率 P(T > t)，t >= 0，df > 0。"""
    if df <= 0.0:
        return 0.5
    t_abs = abs(float(t))
    if t_abs == 0.0:
        return 0.5
    x = df / (df + t_abs * t_abs)
    return 0.5 * _regularized_beta(df / 2.0, 0.5, x)


def _normal_cdf(z: float) -> float:
    """标准正态 CDF，用标准库 math.erf 真实求值。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def _inverse_normal_cdf(p: float) -> float:
    """标准正态分位数，用 [_normal_cdf] 的二分求根（确定、可控精度）。"""
    if not 0.0 < p < 1.0:
        raise EvaluationError(f"分位数概率须在 (0,1)，收到 {p!r}")
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _normal_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _chi2_sf_df1(x: float) -> float:
    """自由度为 1 的卡方分布上尾概率：erfc(sqrt(x/2))。"""
    if x <= 0.0:
        return 1.0
    return math.erfc(math.sqrt(x / 2.0))


def _mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return math.fsum(values) / len(values)


def _median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def _percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（p 在 [0,1]）。"""
    if not values:
        return 0.0
    if p <= 0.0:
        return min(values)
    if p >= 1.0:
        return max(values)
    ordered = sorted(values)
    position = p * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _trimmed_mean(values: Sequence[float], fraction: float) -> float:
    """对称截尾均值：两端各去掉 floor(fraction*n) 个观测后求均值。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    cut = int(math.floor(fraction * len(ordered)))
    core = ordered[cut:len(ordered) - cut] if cut > 0 else ordered
    if not core:
        core = ordered
    return _mean(core)


def _weighted_mean(values: Sequence[float], weights: Sequence[float]) -> float:
    if not values:
        return 0.0
    if len(weights) != len(values):
        raise EvaluationError("加权均值的权重数与样本数不一致")
    total_weight = math.fsum(weights)
    if total_weight <= 0.0:
        return _mean(values)
    return math.fsum(v * w for v, w in zip(values, weights)) / total_weight


def _population_std(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    mu = _mean(values)
    return math.sqrt(math.fsum((v - mu) ** 2 for v in values) / len(values))


def _sample_std(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    mu = _mean(values)
    return math.sqrt(math.fsum((v - mu) ** 2 for v in values) / (len(values) - 1))


def _paired_t_test(deltas: Sequence[float], *,
                   min_samples: int) -> dict[str, Any]:
    """配对差值的双侧 t 检验，返回 t 统计量、自由度与双侧概率值。

    样本不足或方差退化时如实标注 significance_testable=False，不臆造概率。
    """
    n = len(deltas)
    if n < max(2, min_samples):
        return {"t_stat": 0.0, "df": max(0, n - 1),
                "p_two_sided": 1.0, "significance_testable": False,
                "reason": "样本不足以进行显著性检验"}
    mu = _mean(deltas)
    s = _sample_std(deltas)
    if s <= 0.0:
        p = 0.0 if abs(mu) > 0.0 else 1.0
        t_stat = math.inf if abs(mu) > 0.0 else 0.0
        return {"t_stat": t_stat, "df": n - 1,
                "p_two_sided": p, "significance_testable": True,
                "reason": "差值方差为零，退化为确定方向"}
    t_stat = mu / (s / math.sqrt(n))
    p = 2.0 * _student_t_sf(t_stat, n - 1)
    p = min(1.0, max(0.0, p))
    return {"t_stat": float(t_stat), "df": n - 1,
            "p_two_sided": p, "significance_testable": True,
            "reason": "配对 t 检验（双侧）"}


def _bootstrap_mean(values: Sequence[float], *, seed: int,
                    replications: int) -> float:
    """固定种子确定性 bootstrap 重采样均值估计。"""
    if not values:
        return 0.0
    rng = random.Random(int(seed))
    n = len(values)
    accumulator = 0.0
    for _ in range(max(1, int(replications))):
        draw = [values[rng.randrange(n)] for _ in range(n)]
        accumulator += math.fsum(draw) / n
    return accumulator / max(1, int(replications))


def _derive_seed(base_seed: int, variant_id: str) -> int:
    """由基础种子与变体 id 确定性派生运行种子（互不相关、可复算）。"""
    material = canonical_json({"base_seed": int(base_seed),
                               "variant_id": str(variant_id)})
    return int(sha256_text(material)[:16], 16) % (2 ** 31)


# ---------------------------------------------------------------------------
# 5. 变体声明：解析、冻结指纹、时间约束与运行期守卫
# ---------------------------------------------------------------------------


def _parse_declaration_value(decl: VariantDeclaration) -> dict[str, Any]:
    """按维度把变体取值解析为规范化描述，非法取值即抛 DeclarationError。"""
    dimension = decl.dimension
    value = safe_token(decl.value)
    if dimension == "metric":
        if value not in METRIC_VALUES:
            raise DeclarationError(
                f"变体 {decl.variant_id} 的口径 {value!r} 不在 {sorted(METRIC_VALUES)}")
        return {"kind": "metric", "metric": value}
    if dimension == "subset":
        if not any(value.startswith(p) for p in SUBSET_PREFIXES):
            raise DeclarationError(
                f"变体 {decl.variant_id} 的子集取值 {value!r} 前缀非法")
        if value.startswith("stratum:"):
            label = value.split(":", 1)[1]
            if not STRATUM_PATTERN.match(label):
                raise DeclarationError(f"变体 {decl.variant_id} 的分层名非法")
            return {"kind": "subset", "subset": "stratum", "label": label}
        if value.startswith("leave_one_out:"):
            label = value.split(":", 1)[1]
            if not SAMPLE_ID_PATTERN.match(label):
                raise DeclarationError(f"变体 {decl.variant_id} 的留一 id 非法")
            return {"kind": "subset", "subset": "leave_one_out", "label": label}
        if value.startswith("top_fraction:"):
            fraction = parse_numeric_token(value.split(":", 1)[1],
                                           where=f"变体 {decl.variant_id} 的比例")
            if not 0.0 < fraction <= 1.0:
                raise DeclarationError(f"变体 {decl.variant_id} 的比例须在 (0,1]")
            return {"kind": "subset", "subset": "top_fraction",
                    "fraction": fraction}
        return {"kind": "subset", "subset": "all"}
    if dimension == "perturbation":
        if not any(value.startswith(p) for p in PERTURBATION_PREFIXES):
            raise DeclarationError(
                f"变体 {decl.variant_id} 的扰动取值 {value!r} 前缀非法")
        if value.startswith("scale:"):
            scale = parse_numeric_token(value.split(":", 1)[1],
                                        where=f"变体 {decl.variant_id} 的缩放系数")
            return {"kind": "perturbation", "perturbation": "scale",
                    "factor": scale}
        if value.startswith("shift:"):
            shift = parse_numeric_token(value.split(":", 1)[1],
                                        where=f"变体 {decl.variant_id} 的位移")
            return {"kind": "perturbation", "perturbation": "shift",
                    "factor": shift}
        jitter_seed = value.split(":", 1)[1]
        if not NUMERIC_TOKEN_PATTERN.match(jitter_seed):
            raise DeclarationError(f"变体 {decl.variant_id} 的抖动种子非法")
        return {"kind": "perturbation", "perturbation": "jitter",
                "factor": int(float(jitter_seed))}
    if dimension == "seed":
        if not value.startswith(SEED_PREFIX):
            raise DeclarationError(
                f"变体 {decl.variant_id} 的种子取值须以 {SEED_PREFIX} 开头")
        seed_value = parse_numeric_token(value.split(":", 1)[1],
                                         where=f"变体 {decl.variant_id} 的种子")
        return {"kind": "seed", "seed": int(seed_value)}
    if dimension == "weighting":
        if value not in ("uniform", "weight"):
            raise DeclarationError(f"变体 {decl.variant_id} 的权重取值非法")
        return {"kind": "weighting", "weighting": value}
    raise DeclarationError(f"变体 {decl.variant_id} 的维度无法解析：{dimension!r}")


def freeze_declarations(raw: Any, run_timestamp: str) -> DeclarationManifest:
    """把输入的变体声明冻结为不可变清单，计算每条与整份的 SHA-256 指纹。

    校验项：非空、id 唯一、维度合法、取值可解析、声明时间严格早于运行
    时间戳。任何一项不满足即抛 DeclarationError / DeclarationTimeError，
    从而在产出前阻塞，绝不带着不合规声明继续运行。
    """
    if not isinstance(raw, list) or not raw:
        raise DeclarationError("变体声明必须是非空列表")
    run_dt = parse_iso_datetime(run_timestamp)
    declarations: list[VariantDeclaration] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DeclarationError(f"变体声明第 {index + 1} 条不是对象")
        decl = VariantDeclaration.from_dict(item)
        decl.validate(index=index)
        if decl.variant_id in seen:
            raise DeclarationError(f"变体 id 重复：{decl.variant_id}")
        seen.add(decl.variant_id)
        if not declaration_precedes_run(decl.declared_at, run_timestamp):
            raise DeclarationTimeError(
                f"变体 {decl.variant_id} 的声明时间未早于运行时间戳："
                f"{decl.declared_at} >= {run_timestamp}")
        _parse_declaration_value(decl)
        decl.fingerprint = decl.computed_fingerprint()
        if not is_sha256_hex(decl.fingerprint):
            raise DeclarationError(f"变体 {decl.variant_id} 冻结指纹非法")
        declarations.append(decl)
    core_list = [d.core() for d in declarations]
    manifest_fingerprint = sha256_obj({
        "declarations": core_list,
        "run_timestamp": run_timestamp,
        "policy": "declared_before_run_timestamp;sha256_frozen",
    })
    if not is_sha256_hex(manifest_fingerprint):
        raise DeclarationError("声明清单整体冻结指纹非法")
    return DeclarationManifest(
        declarations=declarations,
        manifest_fingerprint=manifest_fingerprint,
        frozen_at=run_dt.isoformat(),
        policy="declared_before_run_timestamp;sha256_frozen",
    )


def guard_variant(variant_id: str, manifest: DeclarationManifest) -> VariantDeclaration:
    """运行期守卫：只放行冻结清单里已声明的变体，否则拦截。

    这是「运行期未声明变体即拦截」的真实执行点。任何外部调用（包括
    运行循环自身）都必须经过这里；未声明的 id 抛 UndeclaredVariantError。
    """
    index = manifest.index()
    target = index.get(str(variant_id))
    if target is None:
        raise UndeclaredVariantError(
            f"运行期拦截：变体 {variant_id!r} 未出现在冻结声明清单 "
            f"（清单含 {manifest.ids}）")
    if target.fingerprint != target.computed_fingerprint():
        raise UndeclaredVariantError(
            f"运行期拦截：变体 {variant_id!r} 的冻结指纹与声明内容不符")
    return target


def recompute_manifest_fingerprint(manifest: DeclarationManifest,
                                   run_timestamp: str) -> str:
    """从清单内容独立重算整体冻结指纹，供可复核性校验。"""
    return sha256_obj({
        "declarations": [d.core() for d in manifest.declarations],
        "run_timestamp": run_timestamp,
        "policy": manifest.policy,
    })


# ---------------------------------------------------------------------------
# 6. 核心算法：子集 / 扰动 / 聚合 / 判定 / 量化 / 议程 / 哈希链 / 重算
# ---------------------------------------------------------------------------


def select_deltas(samples: Sequence[EvalSample], decl: VariantDeclaration,
                  parsed: Mapping[str, Any], *,
                  config: Mapping[str, Any]) -> dict[str, Any]:
    """按变体口径从真实评估集选出配对差值，并施加确定性扰动。

    返回规范化描述：deltas（差值序列）、weights（对齐权重）、applied
    （实际生效的口径与扰动），供逐变体记录与复核重算共用。
    """
    chosen: list[EvalSample] = list(samples)
    applied: dict[str, Any] = {"subset": "all", "perturbation": "none",
                               "metric": PRIMARY_DEFAULT_METRIC,
                               "weighting": "weight"}
    if decl.dimension == "subset":
        mode = parsed.get("subset", "all")
        applied["subset"] = decl.value
        if mode == "stratum":
            label = str(parsed.get("label", ""))
            chosen = [s for s in chosen if s.stratum == label]
            if not chosen:
                raise EvaluationError(
                    f"变体 {decl.variant_id} 的分层 {label!r} 无匹配样本")
        elif mode == "leave_one_out":
            label = str(parsed.get("label", ""))
            remaining = [s for s in chosen if s.id != label]
            if len(remaining) == len(chosen):
                raise EvaluationError(
                    f"变体 {decl.variant_id} 的留一 id {label!r} 不存在")
            chosen = remaining
        elif mode == "top_fraction":
            fraction = float(parsed.get("fraction", 1.0))
            ranked = sorted(chosen, key=lambda s: s.delta, reverse=True)
            keep = max(1, int(math.ceil(fraction * len(ranked))))
            chosen = ranked[:keep]
    if decl.dimension == "weighting":
        applied["weighting"] = str(parsed.get("weighting", "weight"))
    if decl.dimension == "metric":
        applied["metric"] = str(parsed.get("metric", PRIMARY_DEFAULT_METRIC))

    deltas = [s.delta for s in chosen]
    if applied["weighting"] == "uniform":
        weights = [1.0 for _ in chosen]
    else:
        weights = [s.weight for s in chosen]

    if decl.dimension == "perturbation":
        mode = str(parsed.get("perturbation", "none"))
        factor = float(parsed.get("factor", 0.0))
        applied["perturbation"] = decl.value
        if mode == "scale":
            deltas = [d * factor for d in deltas]
        elif mode == "shift":
            deltas = [d + factor for d in deltas]
        elif mode == "jitter":
            rng = random.Random(int(factor))
            magnitude = _mean([abs(d) for d in deltas]) if deltas else 0.0
            amplitude = 0.05 * magnitude
            deltas = [d + rng.uniform(-amplitude, amplitude) for d in deltas]
        else:
            raise EvaluationError(f"未知扰动类型：{mode!r}")
    if not deltas:
        raise EvaluationError(f"变体 {decl.variant_id} 选出的评估集为空")
    return {"deltas": deltas, "weights": weights, "applied": applied,
            "sample_ids": [s.id for s in chosen]}


def aggregate_effect(deltas: Sequence[float], weights: Sequence[float],
                     decl: VariantDeclaration, parsed: Mapping[str, Any],
                     *, config: Mapping[str, Any], seed: int) -> float:
    """按变体口径真实计算主指标（不硬编码，全部由评估集算出）。"""
    trim_fraction = float(config.get("trim_fraction", 0.1))
    replications = int(config.get("bootstrap_replications", 400))
    if decl.dimension == "metric":
        metric = str(parsed.get("metric", "mean"))
        if metric == "mean":
            effect = _mean(deltas)
        elif metric == "median":
            effect = _median(deltas)
        elif metric == "trimmed_mean":
            effect = _trimmed_mean(deltas, trim_fraction)
        elif metric == "weighted_mean":
            effect = _weighted_mean(deltas, weights)
        else:
            raise EvaluationError(f"未知聚合口径：{metric!r}")
    elif decl.dimension == "seed":
        explicit_seed = int(parsed.get("seed", seed))
        effect = _bootstrap_mean(deltas, seed=explicit_seed,
                                 replications=replications)
    else:
        effect = _mean(deltas)
    if not math.isfinite(effect):
        raise EvaluationError(f"变体 {decl.variant_id} 的主指标非有限数")
    return float(effect)


def evaluate_conditions(effect: float, t_result: Mapping[str, Any], *,
                        config: Mapping[str, Any]) -> ConditionResult:
    """把真实指标与 t 检验结果转成三条件结论（方向 / 显著性 / 阈值）。"""
    alpha = float(config.get("alpha", 0.05))
    practical = float(config.get("practical_threshold", 1.0))
    epsilon = float(config.get("direction_epsilon", 1e-9))
    direction = "+" if effect > epsilon else ("-" if effect < -epsilon else "0")
    significant = bool(t_result.get("significance_testable", False)) and \
        float(t_result.get("p_two_sided", 1.0)) < alpha
    threshold_met = abs(effect) >= practical
    t_stat = float(t_result.get("t_stat", 0.0))
    return ConditionResult(
        effect=float(effect), direction=direction,
        significant=bool(significant), threshold_met=bool(threshold_met),
        p_two_sided=float(t_result.get("p_two_sided", 1.0)),
        t_stat=t_stat, df=int(t_result.get("df", 0)),
        n_samples=0,
        significance_testable=bool(t_result.get("significance_testable", False)),
    )


def compare_conditions(primary: ConditionResult,
                       variant: ConditionResult) -> dict[str, Any]:
    """逐项比对三条件，返回是否保持、不一致项与逐条件观测对照。"""
    p = primary.conditions()
    v = variant.conditions()
    failed = [key for key in CONCLUSION_CONDITIONS if p[key] != v[key]]
    comparison = {key: {"primary": p[key], "variant": v[key],
                        "same": p[key] == v[key]}
                  for key in CONCLUSION_CONDITIONS}
    return {"conclusion_kept": not failed, "failed_conditions": failed,
            "condition_comparison": comparison}


def chain_hash(prev_hash: str, record: VariantRecord) -> str:
    """逐变体哈希链的单步：H(前一条哈希 + 本条规范化内容)。"""
    payload = {"prev_hash": prev_hash, "content": record.chain_content()}
    return sha256_text(canonical_json(payload))


def build_variant_record(decl: VariantDeclaration, effect: float,
                         condition: ConditionResult,
                         comparison: Mapping[str, Any],
                         applied: Mapping[str, Any], *, seed: int,
                         prev_hash: str) -> VariantRecord:
    """组装一条完整变体记录并计算其链上哈希。"""
    record = VariantRecord(
        variant_id=decl.variant_id, dimension=decl.dimension,
        value=decl.value, fingerprint=decl.fingerprint,
        effect=float(effect), direction=condition.direction,
        significant=condition.significant,
        threshold_met=condition.threshold_met,
        p_two_sided=condition.p_two_sided,
        n_samples=condition.n_samples,
        conclusion_kept=bool(comparison.get("conclusion_kept", False)),
        failed_conditions=list(comparison.get("failed_conditions", [])),
        condition_comparison=dict(comparison.get("condition_comparison", {})),
        applied=dict(applied), seed=int(seed), prev_hash=prev_hash,
    )
    record.record_hash = chain_hash(prev_hash, record)
    return record


def quantify_robustness(records: Sequence[VariantRecord],
                        primary_effect: float) -> RobustnessSummary:
    """真实计算 robustness 及指标离散度。

    robustness = 保持主结论的变体数 / 变体总数；离散度含极差、总体标准差、
    变异系数（均值近零时记为不可定义）、与主指标偏离最大的最坏变体、
    以及结论翻转清单。
    """
    total = len(records)
    kept = sum(1 for r in records if r.conclusion_kept)
    robustness = (kept / total) if total else 0.0
    metrics = [r.effect for r in records]
    metric_mean = _mean(metrics)
    metric_min = min(metrics) if metrics else 0.0
    metric_max = max(metrics) if metrics else 0.0
    metric_range = metric_max - metric_min
    metric_std = _population_std(metrics)
    metric_cv = (metric_std / abs(metric_mean)) if abs(metric_mean) > 1e-12 else None
    worst = max(records, key=lambda r: abs(r.effect - primary_effect)) \
        if records else None
    worst_id = worst.variant_id if worst else ""
    worst_dev = abs(worst.effect - primary_effect) if worst else 0.0
    flipped = [r.variant_id for r in records if not r.conclusion_kept]
    return RobustnessSummary(
        variant_total=total, variant_kept=kept, robustness=float(robustness),
        metric_mean=float(metric_mean), metric_min=float(metric_min),
        metric_max=float(metric_max), metric_range=float(metric_range),
        metric_std=float(metric_std), metric_cv=metric_cv,
        worst_variant=worst_id, worst_abs_deviation=float(worst_dev),
        flipped_variant_ids=flipped,
    )


def build_limitation_agenda(flips: Sequence[VariantRecord],
                            primary: ConditionResult, robustness: float,
                            *, policy: Mapping[str, Any]) -> list[dict[str, Any]]:
    """为每个失败 / 翻转变体生成一条局限性议程条目。

    措辞保持中性，只陈述「哪个变体、哪个条件、与主实验观测值的差异」，
    不替研究者撰写研究结论，也不夸大或淡化。
    """
    owner = str(policy.get("agenda_owner", "discussion-chapter-owner"))
    status = str(policy.get("status_when_open", "open_for_writeup"))
    entries: list[dict[str, Any]] = []
    for index, record in enumerate(flips, 1):
        failed_text = "、".join(record.failed_conditions)
        recommended = (
            f"变体 {record.variant_id}（维度 {record.dimension}，取值 {record.value}）"
            f"在条件 {failed_text} 上与主实验结论不一致；"
            f"建议于讨论章节局限性部分披露该评估口径及其主指标观测值，"
            f"由 {owner} 复核后闭环。"
        )
        entry = LimitationEntry(
            entry_id=f"LIM-{index:03d}",
            variant_id=record.variant_id,
            dimension=record.dimension,
            value=record.value,
            failed_conditions=list(record.failed_conditions),
            observed={
                "direction": record.direction,
                "significant": record.significant,
                "threshold_met": record.threshold_met,
                "effect": record.effect,
                "p_two_sided": record.p_two_sided,
            },
            primary=primary.conditions(),
            robustness=float(robustness),
            recommended_text=recommended,
            evidence_file=ARTIFACT_VARIANTS_JSONL,
            status=status,
        )
        entries.append(entry.to_dict())
    return entries


def verify_limitation_coverage(flips: Sequence[VariantRecord],
                               agenda: Sequence[Mapping[str, Any]],
                               robustness: float, *,
                               config: Mapping[str, Any]) -> dict[str, Any]:
    """逐条核对局限性议程是否覆盖全部失败变体；缺失即判不合格。

    robustness 达到目标阈值时，要求议程为空并如实标注无需新增条目；
    两条分支都返回结构化核对结果，供验收断言与自测使用。
    """
    target = float(config.get("robustness_target", 1.0))
    required = robustness < target
    needed = [r.variant_id for r in flips]
    if not required:
        return {
            "required": False,
            "ok": len(agenda) == 0 and not flips,
            "missing": [],
            "duplicates": [],
            "field_ok": True,
            "expected_entries": 0,
            "actual_entries": len(agenda),
            "note": "robustness 达到目标阈值，无需新增局限性条目",
        }
    have = [str(e.get("variant_id", "")) for e in agenda]
    duplicates = sorted({x for x in have if have.count(x) > 1})
    missing = sorted(set(needed) - set(have))
    field_ok = True
    for item in agenda:
        entry = LimitationEntry.from_dict(item)
        if not entry.is_complete():
            field_ok = False
    ok = (not missing and not duplicates and field_ok
          and len(agenda) == len(flips) and len(set(have)) == len(flips))
    return {
        "required": True,
        "ok": bool(ok),
        "missing": missing,
        "duplicates": duplicates,
        "field_ok": bool(field_ok),
        "expected_entries": len(flips),
        "actual_entries": len(agenda),
        "note": "逐条核对每个失败 / 翻转变体均有议程条目且字段齐全",
    }


def recompute_chain(records: Sequence[VariantRecord], genesis: str) -> dict[str, Any]:
    """从链头独立重算整条哈希链，返回是否逐条一致。"""
    prev = genesis
    mismatches: list[str] = []
    for record in records:
        expected = chain_hash(prev, record)
        if expected != record.record_hash:
            mismatches.append(record.variant_id)
        if record.prev_hash != prev:
            mismatches.append(record.variant_id + ":prev_hash")
        prev = record.record_hash
    return {"ok": not mismatches, "mismatches": sorted(set(mismatches)),
            "genesis": genesis, "length": len(records), "head": prev}


def recompute_from_records(samples: Sequence[EvalSample],
                           records: Sequence[VariantRecord],
                           primary: ConditionResult, *,
                           config: Mapping[str, Any],
                           base_seed: int) -> dict[str, Any]:
    """可复核重算：独立第二遍用底层内核重算每条记录的指标与三条件。

    不复用 build_analysis 的判定结果，只复用 select_deltas / aggregate /
    t 检验 / 条件判定等内核，从而真正验证产物可复核、可重算。
    """
    mismatches: list[str] = []
    checked = 0
    min_samples = int(config.get("min_samples_for_significance", 2))
    for record in records:
        decl = VariantDeclaration(
            variant_id=record.variant_id, dimension=record.dimension,
            value=record.value, declared_at="", fingerprint=record.fingerprint)
        parsed = _parse_declaration_value(decl)
        selection = select_deltas(samples, decl, parsed, config=config)
        seed = _derive_seed(base_seed, record.variant_id)
        effect = aggregate_effect(selection["deltas"], selection["weights"],
                                  decl, parsed, config=config, seed=seed)
        t_result = _paired_t_test(selection["deltas"], min_samples=min_samples)
        condition = evaluate_conditions(effect, t_result, config=config)
        condition.n_samples = len(selection["deltas"])
        comparison = compare_conditions(primary, condition)
        checked += 1
        if abs(effect - record.effect) > 1e-9:
            mismatches.append(f"{record.variant_id}:effect")
        if condition.direction != record.direction:
            mismatches.append(f"{record.variant_id}:direction")
        if bool(condition.significant) != bool(record.significant):
            mismatches.append(f"{record.variant_id}:significant")
        if bool(condition.threshold_met) != bool(record.threshold_met):
            mismatches.append(f"{record.variant_id}:threshold_met")
        if bool(comparison["conclusion_kept"]) != bool(record.conclusion_kept):
            mismatches.append(f"{record.variant_id}:conclusion_kept")
    return {"ok": not mismatches, "checked": checked,
            "mismatches": sorted(set(mismatches)),
            "note": "独立第二遍重算指标与三条件"}


def effective_config(ctx: Any, payload_thresholds: Mapping[str, Any]) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config: dict[str, Any] = dict(DEFAULT_THRESHOLDS)
    for key in DEFAULT_THRESHOLDS:
        if key in payload_thresholds:
            config[key] = payload_thresholds[key]
    overrides = {
        "alpha": ctx.config_value("robustness_alpha", None),
        "practical_threshold": ctx.config_value("robustness_practical_threshold", None),
        "robustness_target": ctx.config_value("robustness_target", None),
        "direction_epsilon": ctx.config_value("robustness_direction_epsilon", None),
        "trim_fraction": ctx.config_value("robustness_trim_fraction", None),
        "bootstrap_replications": ctx.config_value(
            "robustness_bootstrap_replications", None),
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
    return config


def build_analysis(payload: Mapping[str, Any], *,
                   config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """完整稳健性分析纯函数：装载校验 -> 冻结 -> 运行 -> 量化 -> 议程 -> 校验。

    无文件 IO、无网络、无外部状态；同一输入两次调用产出完全一致，
    因此既可被 run() 使用，也可被自测与独立重算直接调用。
    """
    if not isinstance(payload, Mapping):
        raise RobustnessInputError("072_input 顶层必须是对象")
    for key in ("run_timestamp", "evaluation_set", "primary_experiment",
                "variant_declarations", "thresholds"):
        if key not in payload:
            raise RobustnessInputError(f"072_input 缺字段 {key!r}")
    run_timestamp = str(payload["run_timestamp"])
    raw_samples = payload["evaluation_set"]
    if not isinstance(raw_samples, list) or not raw_samples:
        raise RobustnessInputError("evaluation_set 必须是非空列表")
    samples: list[EvalSample] = []
    for index, item in enumerate(raw_samples):
        if not isinstance(item, Mapping):
            raise RobustnessInputError(f"评估样本第 {index + 1} 条不是对象")
        sample = EvalSample.from_dict(item)
        sample.validate(index=index)
        samples.append(sample)
    ids = [s.id for s in samples]
    if len(set(ids)) != len(ids):
        raise RobustnessInputError("评估集样本 id 重复")
    cfg = dict(config) if config is not None else dict(payload["thresholds"])

    manifest = freeze_declarations(payload["variant_declarations"], run_timestamp)
    base_seed = int(payload.get("seed", 0))

    primary_spec = payload["primary_experiment"]
    if not isinstance(primary_spec, Mapping):
        raise RobustnessInputError("primary_experiment 必须是对象")
    primary_decl = VariantDeclaration(
        variant_id="PRIMARY",
        dimension="metric",
        value=str(primary_spec.get("metric", PRIMARY_DEFAULT_METRIC)),
        declared_at=run_timestamp,
    )
    primary_parsed = _parse_declaration_value(primary_decl)
    primary_selection = select_deltas(samples, primary_decl, primary_parsed,
                                      config=cfg)
    primary_seed = _derive_seed(base_seed, primary_decl.variant_id)
    primary_effect = aggregate_effect(
        primary_selection["deltas"], primary_selection["weights"],
        primary_decl, primary_parsed, config=cfg, seed=primary_seed)
    primary_t = _paired_t_test(
        primary_selection["deltas"],
        min_samples=int(cfg.get("min_samples_for_significance", 2)))
    primary_condition = evaluate_conditions(primary_effect, primary_t, config=cfg)
    primary_condition.n_samples = len(primary_selection["deltas"])

    declared = primary_spec.get("declared_conclusion", {})
    declared_map = declared if isinstance(declared, Mapping) else {}
    discrepancy = {
        key: {"declared": declared_map.get(key),
              "recomputed": primary_condition.conditions().get(key),
              "match": declared_map.get(key) == primary_condition.conditions().get(key)}
        for key in CONCLUSION_CONDITIONS
    }

    records: list[VariantRecord] = []
    prev = manifest.manifest_fingerprint
    for decl in manifest.declarations:
        guarded = guard_variant(decl.variant_id, manifest)
        parsed = _parse_declaration_value(guarded)
        selection = select_deltas(samples, guarded, parsed, config=cfg)
        seed = _derive_seed(base_seed, guarded.variant_id)
        effect = aggregate_effect(selection["deltas"], selection["weights"],
                                  guarded, parsed, config=cfg, seed=seed)
        t_result = _paired_t_test(
            selection["deltas"],
            min_samples=int(cfg.get("min_samples_for_significance", 2)))
        condition = evaluate_conditions(effect, t_result, config=cfg)
        condition.n_samples = len(selection["deltas"])
        comparison = compare_conditions(primary_condition, condition)
        record = build_variant_record(
            guarded, effect, condition, comparison,
            {**selection["applied"], "sample_ids": selection["sample_ids"]},
            seed=seed, prev_hash=prev)
        prev = record.record_hash
        records.append(record)

    summary = quantify_robustness(records, primary_effect)
    required = summary.robustness < float(cfg.get("robustness_target", 1.0))
    flips = [r for r in records if not r.conclusion_kept]
    policy = payload.get("limitation_policy", {})
    policy_map = policy if isinstance(policy, Mapping) else {}
    agenda = build_limitation_agenda(flips, primary_condition,
                                     summary.robustness, policy=policy_map) \
        if required else []
    coverage = verify_limitation_coverage(flips, agenda, summary.robustness,
                                          config=cfg)
    chain = recompute_chain(records, manifest.manifest_fingerprint)
    recompute = recompute_from_records(samples, records, primary_condition,
                                       config=cfg, base_seed=base_seed)
    manifest_recheck = recompute_manifest_fingerprint(manifest, run_timestamp)

    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_timestamp": run_timestamp,
        "base_seed": base_seed,
        "config": dict(cfg),
        "manifest": manifest.to_dict(),
        "manifest_fingerprint_recheck_ok": manifest_recheck == manifest.manifest_fingerprint,
        "evaluation_set": [s.to_dict() for s in samples],
        "primary": {
            "condition": primary_condition.to_dict(),
            "declared_conclusion": dict(declared_map),
            "declaration_check": discrepancy,
            "applied": primary_selection["applied"],
        },
        "records": [r.to_dict() for r in records],
        "robustness": summary.to_dict(),
        "limitations_required": bool(required),
        "limitation_agenda": agenda,
        "limitation_coverage": coverage,
        "hash_chain": chain,
        "recompute_check": recompute,
        "notice": SELFTEST_NOTICE if payload.get("synthetic") else "",
        "synthetic": bool(payload.get("synthetic", False)),
    }


# ---------------------------------------------------------------------------
# 7. 方法学口径（阈值与判定口径成文，写入主产物与报告）
# ---------------------------------------------------------------------------

METHODOLOGY_NOTE = (
    "口径与判定（本段文字与阈值同写入主产物，供人工复核）：\n"
    "1) 评估集：每条观测由基线值 baseline 与处理值 treatment 构成，"
    "逐样本差值 delta = treatment - baseline；主指标为按变体口径聚合后的 "
    "delta 综合值 effect。聚合口径含算术均值 mean、中位数 median、"
    "对称截尾均值 trimmed_mean、加权均值 weighted_mean，以及对固定种子 "
    "bootstrap 重采样均值的估计。\n"
    "2) 变体预先声明：每个变体含唯一 id、单一变更维度、取值、声明时间；"
    "声明时间必须严格早于运行时间戳；声明内容计算冻结 SHA-256 指纹，"
    "整份清单再生成一个清单指纹作为哈希链链头；运行期守卫仅放行清单内变体，"
    "任何未声明变体立即拦截。\n"
    "3) 三条件结论：方向 direction 由 sign(effect) 以 direction_epsilon "
    "判定为正、负或零；显著性 significant 由配对 t 双侧检验，"
    "概率值低于 alpha 判为真，样本不足或方差退化时如实标注不可判定；"
    "阈值达标 threshold_met 由 |effect| 不低于 practical_threshold 判定。\n"
    "4) 结论保持：变体的三条件与主实验重算得到的三条件逐项一致才算保持；"
    "任一条件不一致即记入结论翻转清单，并列出不一致的条件名。\n"
    "5) robustness 量化：定义为保持主结论的变体数除以变体总数；"
    "同时报告主指标极差、总体标准差、变异系数（均值近零时记为不可定义）、"
    "与主实验指标偏离最大的最坏变体。目标阈值为 robustness_target，"
    "当 robustness 低于该目标时，必须为每个失败或翻转变体生成局限性议程条目"
    "并逐条核对覆盖；达到目标时如实标注无需新增条目。\n"
    "6) 可复核：逐变体记录以 SHA-256 串成哈希链，另用底层内核独立第二遍"
    "重算指标与三条件并比对，全部一致才算可复核。\n"
)


def robustness_definition(config: Mapping[str, Any]) -> dict[str, Any]:
    """把 robustness 定义、三条件与阈值整理为结构化对象（口径成文）。"""
    return {
        "robustness_formula": "保持主结论的变体数 / 变体总数",
        "conclusion_conditions": list(CONCLUSION_CONDITIONS),
        "direction_rule": "sign(effect)，以 direction_epsilon 判定正/负/零",
        "significance_rule": "配对 t 双侧检验，概率值 < alpha 判显著",
        "threshold_rule": "|effect| >= practical_threshold 判达标",
        "conclusion_kept_rule": "三条件逐项与主实验重算结果一致",
        "robustness_target": float(config.get("robustness_target", 1.0)),
        "limitation_trigger": "robustness < robustness_target",
        "limitation_closure": "每个失败/翻转变体恰有一条议程条目且字段齐全",
        "dispersion_metrics": ["metric_range", "metric_std", "metric_cv",
                               "worst_variant", "flipped_variant_ids"],
        "alpha": float(config.get("alpha", 0.05)),
        "practical_threshold": float(config.get("practical_threshold", 1.0)),
    }


# ---------------------------------------------------------------------------
# 8. 输入装载与可选上游交叉引用
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 072_input.json 并合并方法学配置。

    缺输入时框架的 require_input 直接抛 EvidenceError 阻塞，绝不兜底造假
    数据；selftest 模式额外校验合成材料标记，防止真实/自检材料混用。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise RobustnessInputError("072_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise RobustnessInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise RobustnessInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    thresholds = payload.get("thresholds", {})
    if not isinstance(thresholds, Mapping):
        raise RobustnessInputError("thresholds 必须是对象")
    config = effective_config(ctx, thresholds)
    return dict(payload), config


def collect_cross_references(ctx: Any,
                             payload: Mapping[str, Any]) -> dict[str, Any]:
    """对可选上游做交叉引用记录：可用则纳入血缘，缺失/未来步骤如实标注。

    只对编号严格小于本步的步骤调用框架 upstream(optional=True)；编号不小于
    本步的记录为「不可作为上游引用」，绝不读取未来步骤产物。所有目标都在
    结果里留下可用/不可用状态与原因，缺失不作失败。
    """
    raw_targets = payload.get("upstream_cross_references",
                              list(DEFAULT_CROSS_REFERENCE_STEPS))
    if not isinstance(raw_targets, list):
        raw_targets = list(DEFAULT_CROSS_REFERENCE_STEPS)
    targets = [int(x) for x in raw_targets]
    records: list[dict[str, Any]] = []
    for num in targets:
        if num >= STEP_NUM or num < 1:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "future_or_self_step_cannot_be_upstream",
                "path": "", "sha256": "",
            })
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "upstream_artifact_missing",
                "path": "", "sha256": "",
            })
            continue
        origin = next((o for o in ctx.data_origins
                       if o.get("name") == f"upstream_{num:03d}"), None)
        records.append({
            "step": num, "available": True, "referenced": True,
            "reason": "upstream_artifact_present",
            "path": str(view.path).replace("\\", "/"),
            "sha256": str(origin.get("sha256", "")) if origin else "",
        })
    available = sum(1 for r in records if r["available"])
    skipped = [r["step"] for r in records
               if r["reason"] == "future_or_self_step_cannot_be_upstream"]
    return {
        "targets": targets,
        "records": records,
        "available": available,
        "unavailable": len(records) - available,
        "future_steps_skipped": skipped,
        "note": "上游缺失不作失败；未来步骤不可作为上游，如实记录不可用",
    }


# ---------------------------------------------------------------------------
# 9. 多格式产物渲染
# ---------------------------------------------------------------------------


def render_main_payload(analysis: Mapping[str, Any], cross_refs: Mapping[str, Any],
                        ctx: Any) -> dict[str, Any]:
    """主产物 072_robustness.json 的完整结构。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "methodology": METHODOLOGY_NOTE,
        "robustness_definition": robustness_definition(analysis["config"]),
        "thresholds": dict(analysis["config"]),
        "data_origin": "SYNTHETIC_SELFTEST" if analysis["synthetic"]
                       else "RESEARCHER_INPUT",
        "notice": analysis["notice"],
        "synthetic": bool(analysis["synthetic"]),
        "run_timestamp": analysis["run_timestamp"],
        "base_seed": analysis["base_seed"],
        "variant_declaration_manifest": analysis["manifest"],
        "manifest_fingerprint_recheck_ok":
            analysis["manifest_fingerprint_recheck_ok"],
        "primary_experiment": analysis["primary"],
        "evaluation_set": analysis["evaluation_set"],
        "variants": analysis["records"],
        "robustness": analysis["robustness"],
        "limitations_required": analysis["limitations_required"],
        "limitation_agenda": analysis["limitation_agenda"],
        "limitation_coverage": analysis["limitation_coverage"],
        "hash_chain": analysis["hash_chain"],
        "recompute_check": analysis["recompute_check"],
        "upstream_cross_references": dict(cross_refs),
        "data_origins": list(ctx.data_origins),
        "verification_files": [ARTIFACT_VERIFICATION, ARTIFACT_SELFTEST],
    }


def render_declarations_payload(analysis: Mapping[str, Any]) -> dict[str, Any]:
    """冻结变体声明清单的独立产物。"""
    manifest = analysis["manifest"]
    return {
        "step": STEP_NUM,
        "policy": manifest["policy"],
        "frozen_at": manifest["frozen_at"],
        "run_timestamp": analysis["run_timestamp"],
        "manifest_fingerprint": manifest["manifest_fingerprint"],
        "manifest_fingerprint_recheck_ok":
            analysis["manifest_fingerprint_recheck_ok"],
        "count": manifest["count"],
        "declarations": manifest["declarations"],
        "pre_declaration_rule": "每条 declared_at 严格早于 run_timestamp",
        "freeze_rule": "声明内容 SHA-256 冻结，运行期守卫仅放行清单内变体",
    }


VARIANT_CSV_FIELDS = (
    "variant_id", "dimension", "value", "fingerprint", "effect", "direction",
    "significant", "threshold_met", "p_two_sided", "n_samples",
    "conclusion_kept", "failed_conditions", "seed", "prev_hash", "record_hash",
)


def render_variant_rows(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """逐变体明细 CSV 行（字段固定，便于解析器读回）。"""
    rows: list[dict[str, Any]] = []
    for record in analysis["records"]:
        rows.append({
            "variant_id": record["variant_id"],
            "dimension": record["dimension"],
            "value": record["value"],
            "fingerprint": record["fingerprint"],
            "effect": round(record["effect"], 9),
            "direction": record["direction"],
            "significant": int(bool(record["significant"])),
            "threshold_met": int(bool(record["threshold_met"])),
            "p_two_sided": round(record["p_two_sided"], 9),
            "n_samples": record["n_samples"],
            "conclusion_kept": int(bool(record["conclusion_kept"])),
            "failed_conditions": ",".join(record["failed_conditions"]),
            "seed": record["seed"],
            "prev_hash": record["prev_hash"],
            "record_hash": record["record_hash"],
        })
    return rows


def render_variant_jsonl(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """逐变体 JSONL 记录，附加链头与链尾两条元数据记录。"""
    records: list[dict[str, Any]] = [{
        "record_type": "chain_genesis",
        "genesis": analysis["hash_chain"]["genesis"],
        "manifest_fingerprint": analysis["manifest"]["manifest_fingerprint"],
    }]
    for item in analysis["records"]:
        records.append({"record_type": "variant", **item})
    records.append({
        "record_type": "chain_head",
        "head": analysis["hash_chain"]["head"],
        "length": analysis["hash_chain"]["length"],
        "chain_ok": analysis["hash_chain"]["ok"],
        "robustness": analysis["robustness"]["robustness"],
    })
    return records


AGENDA_CSV_FIELDS = (
    "entry_id", "variant_id", "dimension", "value", "failed_conditions",
    "robustness", "status", "evidence_file", "recommended_text",
)


def render_agenda_rows(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """局限性议程表 CSV 行；无需新增时返回仅有表头说明的空数据由调用方处理。"""
    rows: list[dict[str, Any]] = []
    for entry in analysis["limitation_agenda"]:
        rows.append({
            "entry_id": entry["entry_id"],
            "variant_id": entry["variant_id"],
            "dimension": entry["dimension"],
            "value": entry["value"],
            "failed_conditions": ",".join(entry["failed_conditions"]),
            "robustness": round(entry["robustness"], 9),
            "status": entry["status"],
            "evidence_file": entry["evidence_file"],
            "recommended_text": entry["recommended_text"],
        })
    return rows


def render_agenda_table_lines(analysis: Mapping[str, Any]) -> list[str]:
    """局限性议程的 Markdown 表格行（含闭环核对状态与空的如实标注分支）。"""
    lines: list[str] = []
    lines.append("## 8. 局限性议程表与闭环核对")
    lines.append("")
    coverage = analysis["limitation_coverage"]
    if not analysis["limitations_required"]:
        lines.append("robustness 达到目标阈值，按口径如实标注："
                     "无需新增局限性条目，议程为空，闭环核对不适用。")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["limitations_required", "否"],
             ["agenda_entries", str(len(analysis["limitation_agenda"]))],
             ["coverage_ok", "是" if coverage["ok"] else "否"],
             ["note", coverage["note"]]],
        ))
        return lines
    rows = [[e["entry_id"], e["variant_id"], e["dimension"], e["value"],
             ",".join(e["failed_conditions"]), round(e["robustness"], 6),
             e["status"], e["evidence_file"]]
            for e in analysis["limitation_agenda"]]
    if not rows:
        rows = [["(缺失)", "", "", "", "", "", "", ""]]
    lines.append(io.markdown_table(
        ["条目", "变体", "维度", "取值", "不一致条件", "robustness",
         "状态", "证据文件"], rows))
    lines.append("")
    lines.append(io.markdown_table(
        ["闭环核对字段", "值"],
        [["required", "是"],
         ["expected_entries", str(coverage["expected_entries"])],
         ["actual_entries", str(coverage["actual_entries"])],
         ["missing", ",".join(coverage["missing"]) or "无"],
         ["duplicates", ",".join(coverage["duplicates"]) or "无"],
         ["field_ok", "是" if coverage["field_ok"] else "否"],
         ["coverage_ok", "是" if coverage["ok"] else "否"]],
    ))
    lines.append("")
    if analysis["limitations_required"]:
        for entry in analysis["limitation_agenda"]:
            lines.append(f"- {entry['entry_id']} · {entry['variant_id']}："
                         f"{entry['recommended_text']}")
    lines.append("")
    return lines


def _declaration_table(analysis: Mapping[str, Any]) -> str:
    manifest = analysis["manifest"]
    rows = [[d["variant_id"], d["dimension"], d["value"], d["declared_at"],
             d["fingerprint"][:16] + "…"]
            for d in manifest["declarations"]]
    return io.markdown_table(
        ["变体 ID", "变更维度", "取值", "声明时间(UTC)", "冻结指纹(前16位)"],
        rows)


def _variant_table(analysis: Mapping[str, Any]) -> str:
    rows = []
    for r in analysis["records"]:
        rows.append([
            r["variant_id"], r["dimension"], r["value"],
            round(r["effect"], 6), r["direction"],
            "是" if r["significant"] else "否",
            "是" if r["threshold_met"] else "否",
            round(r["p_two_sided"], 6), r["n_samples"],
            "保持" if r["conclusion_kept"] else "翻转",
            ",".join(r["failed_conditions"]) or "—",
        ])
    return io.markdown_table(
        ["变体", "维度", "取值", "主指标", "方向", "显著", "达标",
         "双侧概率", "样本数", "结论", "不一致条件"], rows)


def _robustness_table(analysis: Mapping[str, Any]) -> str:
    s = analysis["robustness"]
    cv = s["metric_cv"]
    return io.markdown_table(
        ["量化项", "值"],
        [["变体总数", s["variant_total"]],
         ["保持主结论变体数", s["variant_kept"]],
         ["robustness", round(s["robustness"], 6)],
         ["主指标均值", round(s["metric_mean"], 6)],
         ["主指标最小", round(s["metric_min"], 6)],
         ["主指标最大", round(s["metric_max"], 6)],
         ["指标极差", round(s["metric_range"], 6)],
         ["指标标准差", round(s["metric_std"], 6)],
         ["变异系数", round(cv, 6) if cv is not None else "不可定义(均值近零)"],
         ["最坏变体", s["worst_variant"]],
         ["最坏偏离", round(s["worst_abs_deviation"], 6)],
         ["结论翻转清单", ",".join(s["flipped_variant_ids"]) or "无"]],
    )


def render_report_md(analysis: Mapping[str, Any], cross_refs: Mapping[str, Any],
                     ctx: Any) -> str:
    """稳健性报告 Markdown：口径成文、量化表、议程表、哈希链与血缘。"""
    spec = spec_of(STEP_NUM)
    cfg = analysis["config"]
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 稳健性报告",
        "",
        "> 本文由程序依据本次真实计算结果渲染，不手写研究结论；"
        "数值全部来自评估集与冻结声明。",
        "",
        "## 1. 规格与验收标准",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["主产物", spec.artifact_rel],
             ["验收标准", spec.acceptance],
             ["数据来源", "SYNTHETIC_SELFTEST" if analysis["synthetic"]
              else "RESEARCHER_INPUT"]],
        ),
        "## 2. 口径与阈值（判定口径成文）",
        "",
        METHODOLOGY_NOTE.replace("\n", "\n\n"),
        "",
        io.markdown_table(
            ["阈值项", "取值"],
            [["alpha", cfg.get("alpha")],
             ["practical_threshold", cfg.get("practical_threshold")],
             ["robustness_target", cfg.get("robustness_target")],
             ["direction_epsilon", cfg.get("direction_epsilon")],
             ["trim_fraction", cfg.get("trim_fraction")],
             ["bootstrap_replications", cfg.get("bootstrap_replications")],
             ["min_samples_for_significance",
              cfg.get("min_samples_for_significance")]],
        ),
        "## 3. 变体预先声明（冻结清单）",
        "",
        _declaration_table(analysis),
        "",
        io.markdown_table(
            ["字段", "值"],
            [["清单指纹", analysis["manifest"]["manifest_fingerprint"]],
             ["冻结时间", analysis["manifest"]["frozen_at"]],
             ["运行时间戳", analysis["run_timestamp"]],
             ["指纹重算一致",
              "是" if analysis["manifest_fingerprint_recheck_ok"] else "否"],
             ["声明条数", analysis["manifest"]["count"]],
             ["策略", analysis["manifest"]["policy"]]],
        ),
        "## 4. 主实验重算与声明核对",
        "",
        io.markdown_table(
            ["条件", "输入声明", "重算值", "一致"],
            [[key, str(val["declared"]), str(val["recomputed"]),
              "是" if val["match"] else "否"]
             for key, val in analysis["primary"]["declaration_check"].items()],
        ),
        "",
        io.markdown_table(
            ["字段", "值"],
            [["主实验主指标", round(analysis["primary"]["condition"]["effect"], 6)],
             ["方向", analysis["primary"]["condition"]["direction"]],
             ["双侧概率", round(analysis["primary"]["condition"]["p_two_sided"], 6)],
             ["样本数", analysis["primary"]["condition"]["n_samples"]]],
        ),
        "## 5. 逐变体确定性运行结果",
        "",
        _variant_table(analysis),
        "## 6. robustness 量化",
        "",
        "定义：保持主结论的变体数 / 变体总数；"
        "低于目标阈值时触发局限性议程闭环。",
        "",
        _robustness_table(analysis),
        "## 7. 结论翻转清单",
        "",
    ]
    flips = analysis["robustness"]["flipped_variant_ids"]
    if flips:
        for record in analysis["records"]:
            if record["variant_id"] in flips:
                lines.append(f"- {record['variant_id']}（{record['dimension']}="
                             f"{record['value']}）：不一致条件 "
                             f"{','.join(record['failed_conditions'])}；"
                             f"主指标 {round(record['effect'], 6)}。")
    else:
        lines.append("无结论翻转变体。")
    lines.append("")
    lines.extend(render_agenda_table_lines(analysis))
    chain = analysis["hash_chain"]
    lines.extend([
        "## 9. 逐变体哈希链与可复核重算",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["链头(genesis)", chain["genesis"]],
             ["链尾(head)", chain["head"]],
             ["链长", chain["length"]],
             ["链校验一致", "是" if chain["ok"] else "否"],
             ["不一致项", ",".join(chain["mismatches"]) or "无"],
             ["独立重算条数", analysis["recompute_check"]["checked"]],
             ["独立重算一致", "是" if analysis["recompute_check"]["ok"] else "否"],
             ["重算不一致项",
              ",".join(analysis["recompute_check"]["mismatches"]) or "无"]],
        ),
        "## 10. 可选上游交叉引用",
        "",
    ])
    ref_rows = [[r["step"], "是" if r["available"] else "否",
                 "是" if r["referenced"] else "否", r["reason"],
                 r["sha256"][:16] + "…" if r["sha256"] else "—"]
                for r in cross_refs["records"]]
    lines.append(io.markdown_table(
        ["步骤号", "产物可用", "纳入分析", "原因", "SHA-256(前16位)"],
        ref_rows if ref_rows else [["—", "—", "—", "无目标", "—"]]))
    lines.append("")
    lines.append(cross_refs["note"])
    lines.append("")
    lines.extend([
        "## 11. 数据血缘与产物清单",
        "",
    ])
    origin_rows = [[o["name"], o["origin"], o["path"], o["sha256"][:16] + "…"]
                   for o in ctx.data_origins]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows if origin_rows else [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        "## 12. 声明",
        "",
        "- 本报告只做结构化、真实计算与验收，不代写研究结论，"
        "不把格式层面的合法性说成内容已核实。",
        "- 局限性议程条目为待人工处理状态，由讨论章节负责人在写作阶段闭环。",
        "- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，"
        "其产物不是科研证据，仅用于验证代码路径真实可执行。",
        "",
    ])
    return "\n".join(lines)


def render_verification_payload(analysis: Mapping[str, Any],
                                cross_refs: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                intercept: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：重算、哈希链、议程闭环、守卫拦截、自测与血缘汇总。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "variant_total": len(analysis["records"]),
        "robustness": analysis["robustness"]["robustness"],
        "limitations_required": analysis["limitations_required"],
        "limitation_coverage": analysis["limitation_coverage"],
        "hash_chain": analysis["hash_chain"],
        "recompute_check": analysis["recompute_check"],
        "manifest_fingerprint_recheck_ok":
            analysis["manifest_fingerprint_recheck_ok"],
        "undeclared_variant_intercept": intercept,
        "upstream_cross_references": dict(cross_refs),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
        },
        "statement": "所有核验项均基于真实计算与产物内容，缺一即判不合格",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 10. 自测辅助：确定性用例记录与异常断言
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


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、数值内核、数据模型、冻结守卫、量化、议程与两条分支。

    所有测试材料都在本函数体内内联构造；数值内核用已知参考值验证；
    robustness<1.0 与 =1.0 两条分支都通过 build_analysis 真实运行覆盖。
    """
    cases: list[dict[str, Any]] = []

    # --- A. 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 72))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("dimensions_include_metric", "metric" in VARIANT_DIMENSIONS,
                       True))
    cases.append(_case("conclusion_conditions_three", len(CONCLUSION_CONDITIONS), 3))

    # --- B. 文本规范化、确定性序列化与哈希 ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 2, "a": 1}),
                       canonical_json({"a": 1, "b": 2})))
    cases.append(_case("canonical_json_compact",
                       canonical_json({"a": 1}), '{"a":1}'))
    cases.append(_case("sha256_abc_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_hex_valid", is_sha256_hex(sha256_text("x")), True))
    cases.append(_case("sha256_hex_reject", is_sha256_hex("xyz"), False))
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("whitespace_fold", normalize_whitespace(" a \t b\n c "),
                       "a b c"))
    cases.append(_case("numeric_token_ok", parse_numeric_token("-1.25e2",
                                                              where="t"), -125.0))
    cases.append(_case("numeric_token_bad_raises",
                       _expect_raises(lambda: parse_numeric_token("abc", where="t"),
                                      DeclarationError), True))
    cases.append(_case("iso_datetime_parsed",
                       parse_iso_datetime("2026-11-15T09:00:00+00:00").year, 2026))
    cases.append(_case("iso_datetime_bad_raises",
                       _expect_raises(lambda: parse_iso_datetime("not-a-date"),
                                      DeclarationTimeError), True))
    cases.append(_case("declaration_precedes_true",
                       declaration_precedes_run("2026-11-14T08:00:00+00:00",
                                                "2026-11-15T09:00:00+00:00"),
                       True))
    cases.append(_case("declaration_precedes_false",
                       declaration_precedes_run("2026-11-15T10:00:00+00:00",
                                                "2026-11-15T09:00:00+00:00"),
                       False))

    # --- C. 数值内核：已知参考值 ---
    cases.append(_case("log_gamma_5", _log_gamma(5.0), 3.1780538303479458,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_196", _normal_cdf(1.96), 0.9750021048517795,
                       tolerance=1e-9))
    cases.append(_case("normal_cdf_zero", _normal_cdf(0.0), 0.5, tolerance=1e-12))
    cases.append(_case("inverse_normal_975", _inverse_normal_cdf(0.975),
                       1.959963984540054, tolerance=1e-3))
    cases.append(_case("inverse_normal_roundtrip",
                       _normal_cdf(_inverse_normal_cdf(0.9)), 0.9,
                       tolerance=1e-6))
    cases.append(_case("student_t_sf_df1", _student_t_sf(12.706204736432095, 1),
                       0.025, tolerance=1e-4))
    cases.append(_case("student_t_sf_zero", _student_t_sf(0.0, 5), 0.5,
                       tolerance=1e-12))
    cases.append(_case("chi2_sf_df1", _chi2_sf_df1(3.841458820694124), 0.05,
                       tolerance=1e-4))
    cases.append(_case("chi2_sf_zero", _chi2_sf_df1(0.0), 1.0, tolerance=1e-12))
    cases.append(_case("regularized_beta_half", _regularized_beta(1.0, 1.0, 0.25),
                       0.25, tolerance=1e-9))
    cases.append(_case("mean_known", _mean([1.0, 2.0, 3.0, 4.0]), 2.5))
    cases.append(_case("median_even", _median([1.0, 2.0, 3.0, 4.0]), 2.5))
    cases.append(_case("median_odd", _median([1.0, 2.0, 3.0]), 2.0))
    cases.append(_case("percentile_median", _percentile([1.0, 2.0, 3.0, 4.0],
                                                        0.5), 2.5))
    cases.append(_case("percentile_quarter", _percentile([0.0, 10.0], 0.25), 2.5))
    cases.append(_case("trimmed_mean_known",
                       _trimmed_mean([1.0, 2.0, 3.0, 4.0, 100.0], 0.2), 3.0))
    cases.append(_case("weighted_mean_known",
                       _weighted_mean([1.0, 3.0], [1.0, 3.0]), 2.5))
    cases.append(_case("population_std_known", _population_std([1.0, 3.0]), 1.0))
    cases.append(_case("sample_std_known", _sample_std([1.0, 3.0]),
                       math.sqrt(2.0), tolerance=1e-9))
    cases.append(_case("paired_t_constant", _paired_t_test(
        [2.0, 2.0, 2.0], min_samples=2)["p_two_sided"], 0.0))
    cases.append(_case("paired_t_insufficient", _paired_t_test(
        [1.0], min_samples=2)["significance_testable"], False))
    cases.append(_case("bootstrap_deterministic",
                       _bootstrap_mean([1.0, 2.0, 3.0], seed=7, replications=50),
                       _bootstrap_mean([1.0, 2.0, 3.0], seed=7, replications=50)))
    cases.append(_case("derive_seed_deterministic",
                       _derive_seed(20261115, "V01"),
                       _derive_seed(20261115, "V01")))
    cases.append(_case("derive_seed_varies",
                       _derive_seed(20261115, "V01")
                       != _derive_seed(20261115, "V02"), True))

    # --- D. 数据模型 JSON 往返一致 ---
    sample = EvalSample("e1", 1.0, 3.5, 1.2, "A")
    cases.append(_case("eval_sample_roundtrip",
                       EvalSample.from_dict(sample.to_dict()).to_dict(),
                       sample.to_dict()))
    cases.append(_case("eval_sample_delta", sample.delta, 2.5))
    dec = VariantDeclaration("V1", "metric", "mean",
                             "2026-11-14T08:00:00+00:00")
    dec.fingerprint = dec.computed_fingerprint()
    cases.append(_case("variant_declaration_roundtrip",
                       VariantDeclaration.from_dict(dec.to_dict()).to_dict(),
                       dec.to_dict()))
    cases.append(_case("variant_declaration_fingerprint_stable",
                       dec.computed_fingerprint(), dec.fingerprint))
    manifest_obj = DeclarationManifest(
        declarations=[dec], manifest_fingerprint=sha256_text("m"),
        frozen_at="2026-11-15T09:00:00+00:00")
    cases.append(_case("manifest_roundtrip",
                       DeclarationManifest.from_dict(manifest_obj.to_dict()).to_dict(),
                       manifest_obj.to_dict()))
    condition_obj = ConditionResult(1.5, "+", False, True, 0.2, math.inf, 3, 4, True)
    cases.append(_case("condition_roundtrip",
                       ConditionResult.from_dict(condition_obj.to_dict()).to_dict(),
                       condition_obj.to_dict()))
    record_obj = VariantRecord("V1", "metric", "mean", "a" * 64, 1.5, "+",
                               False, True, 0.2, 4, True,
                               failed_conditions=[], prev_hash="b" * 64,
                               record_hash="c" * 64, seed=11)
    cases.append(_case("variant_record_roundtrip",
                       VariantRecord.from_dict(record_obj.to_dict()).to_dict(),
                       record_obj.to_dict()))
    entry_obj = LimitationEntry("LIM-001", "V1", "subset", "stratum:B",
                                failed_conditions=["direction"],
                                observed={"direction": "-"},
                                primary={"direction": "+"}, robustness=0.5,
                                recommended_text="披露该口径", evidence_file="x.jsonl")
    cases.append(_case("limitation_entry_roundtrip",
                       LimitationEntry.from_dict(entry_obj.to_dict()).to_dict(),
                       entry_obj.to_dict()))
    cases.append(_case("limitation_entry_complete", entry_obj.is_complete(), True))
    summary_obj = RobustnessSummary(2, 1, 0.5, 3.0, 2.0, 4.0, 2.0, 1.0,
                                    1.0 / 3.0, "V2", 1.0, ["V2"])
    cases.append(_case("robustness_summary_roundtrip",
                       RobustnessSummary.from_dict(summary_obj.to_dict()).to_dict(),
                       summary_obj.to_dict()))

    # --- E. 声明冻结、时间约束与运行期守卫 ---
    def _minimal_payload(with_flip: bool) -> dict[str, Any]:
        samples = [
            {"id": "a1", "baseline": 0.0, "treatment": 5.0, "weight": 1.0,
             "stratum": "A"},
            {"id": "a2", "baseline": 0.0, "treatment": 6.0, "weight": 1.0,
             "stratum": "A"},
            {"id": "b1", "baseline": 10.0, "treatment": 8.0, "weight": 1.0,
             "stratum": "B"},
            {"id": "b2", "baseline": 10.0, "treatment": 7.0, "weight": 1.0,
             "stratum": "B"},
        ]
        first = {"variant_id": "M1", "dimension": "metric", "value": "mean",
                 "declared_at": "2026-11-14T08:00:00+00:00"}
        if with_flip:
            second = {"variant_id": "S1", "dimension": "subset",
                      "value": "stratum:B",
                      "declared_at": "2026-11-14T08:05:00+00:00"}
        else:
            second = {"variant_id": "M2", "dimension": "metric",
                      "value": "median",
                      "declared_at": "2026-11-14T08:05:00+00:00"}
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "step": 72,
            "run_timestamp": "2026-11-15T09:00:00+00:00",
            "seed": 12345,
            "thresholds": dict(DEFAULT_THRESHOLDS),
            "evaluation_set": samples,
            "primary_experiment": {
                "metric": "mean", "subset": "all",
                "declared_conclusion": {"direction": "+",
                                        "significant": False,
                                        "threshold_met": True},
            },
            "variant_declarations": [first, second],
            "upstream_cross_references": [61, 67, 77],
            "limitation_policy": {"agenda_owner": "tester",
                                  "status_when_open": "open_for_writeup"},
        }

    good_payload = _minimal_payload(False)
    frozen = freeze_declarations(good_payload["variant_declarations"],
                                 good_payload["run_timestamp"])
    cases.append(_case("freeze_count", len(frozen.declarations), 2))
    cases.append(_case("freeze_fingerprint_valid",
                       is_sha256_hex(frozen.manifest_fingerprint), True))
    cases.append(_case("freeze_recompute_matches",
                       recompute_manifest_fingerprint(
                           frozen, good_payload["run_timestamp"]),
                       frozen.manifest_fingerprint))
    cases.append(_case("guard_allows_declared",
                       guard_variant("M1", frozen).variant_id, "M1"))
    cases.append(_case("guard_intercepts_undeclared",
                       _expect_raises(lambda: guard_variant("GHOST", frozen),
                                      UndeclaredVariantError), True))
    late = [dict(good_payload["variant_declarations"][0]),
            dict(good_payload["variant_declarations"][1])]
    late[0]["declared_at"] = "2026-11-15T10:00:00+00:00"
    cases.append(_case("freeze_late_declaration_blocked",
                       _expect_raises(lambda: freeze_declarations(
                           late, good_payload["run_timestamp"]),
                           DeclarationTimeError), True))
    duplicate = [dict(good_payload["variant_declarations"][0]),
                 dict(good_payload["variant_declarations"][0])]
    cases.append(_case("freeze_duplicate_id_blocked",
                       _expect_raises(lambda: freeze_declarations(
                           duplicate, good_payload["run_timestamp"]),
                           DeclarationError), True))
    bad_dim = [dict(good_payload["variant_declarations"][0])]
    bad_dim[0]["dimension"] = "unknown_dimension"
    cases.append(_case("freeze_bad_dimension_blocked",
                       _expect_raises(lambda: freeze_declarations(
                           bad_dim, good_payload["run_timestamp"]),
                           DeclarationError), True))
    sample_bad = EvalSample("bad id!", 0.0, 1.0)
    cases.append(_case("sample_validate_bad_id_raises",
                       _expect_raises(lambda: sample_bad.validate(index=0),
                                      EvaluationError), True))
    cases.append(_case("parse_value_bad_metric_raises",
                       _expect_raises(lambda: _parse_declaration_value(
                           VariantDeclaration("Z", "metric", "nope", "")),
                           DeclarationError), True))
    cases.append(_case("parse_subset_stratum",
                       _parse_declaration_value(
                           VariantDeclaration("Z", "subset", "stratum:B", ""))["label"],
                       "B"))

    # --- F. 子集 / 扰动 / 聚合真实计算 ---
    eval_samples = [EvalSample.from_dict(x)
                    for x in good_payload["evaluation_set"]]
    cfg = dict(DEFAULT_THRESHOLDS)
    decl_median = VariantDeclaration("Q", "metric", "median", "")
    parsed_median = _parse_declaration_value(decl_median)
    sel_median = select_deltas(eval_samples, decl_median, parsed_median,
                               config=cfg)
    cases.append(_case("select_full_sample_count",
                       len(sel_median["deltas"]), 4))
    cases.append(_case("aggregate_median_value",
                       aggregate_effect(sel_median["deltas"],
                                        sel_median["weights"], decl_median,
                                        parsed_median, config=cfg, seed=1),
                       1.5))
    decl_sub = VariantDeclaration("S", "subset", "stratum:B", "")
    parsed_sub = _parse_declaration_value(decl_sub)
    sel_sub = select_deltas(eval_samples, decl_sub, parsed_sub, config=cfg)
    cases.append(_case("select_stratum_b_count", len(sel_sub["deltas"]), 2))
    cases.append(_case("select_stratum_b_mean", _mean(sel_sub["deltas"]), -2.5))
    decl_scale = VariantDeclaration("P", "perturbation", "scale:0.5", "")
    parsed_scale = _parse_declaration_value(decl_scale)
    sel_scale = select_deltas(eval_samples, decl_scale, parsed_scale, config=cfg)
    cases.append(_case("perturb_scale_halves",
                       _mean(sel_scale["deltas"]), 0.75))
    decl_leave = VariantDeclaration("L", "subset", "leave_one_out:a1", "")
    parsed_leave = _parse_declaration_value(decl_leave)
    sel_leave = select_deltas(eval_samples, decl_leave, parsed_leave, config=cfg)
    cases.append(_case("select_leave_one_out_count",
                       len(sel_leave["deltas"]), 3))
    cases.append(_case("select_missing_leave_id_raises",
                       _expect_raises(lambda: select_deltas(
                           eval_samples,
                           VariantDeclaration("L2", "subset",
                                              "leave_one_out:zzz", ""),
                           _parse_declaration_value(
                               VariantDeclaration("L2", "subset",
                                                  "leave_one_out:zzz", "")),
                           config=cfg), EvaluationError), True))

    # --- G. 三条件判定与比较 ---
    t_res = _paired_t_test([5.0, 6.0, -2.0, -3.0], min_samples=2)
    cond_primary = evaluate_conditions(1.5, t_res, config=cfg)
    cond_primary.n_samples = 4
    cases.append(_case("condition_direction", cond_primary.direction, "+"))
    cases.append(_case("condition_threshold_met", cond_primary.threshold_met, True))
    cond_flip = evaluate_conditions(-2.5, t_res, config=cfg)
    cases.append(_case("condition_flip_direction", cond_flip.direction, "-"))
    comparison = compare_conditions(cond_primary, cond_flip)
    cases.append(_case("compare_failed_conditions",
                       comparison["failed_conditions"], ["direction"]))
    cases.append(_case("compare_not_kept", comparison["conclusion_kept"], False))
    comparison_same = compare_conditions(cond_primary, cond_primary)
    cases.append(_case("compare_same_kept", comparison_same["conclusion_kept"], True))

    def _mk_record(vid: str, effect: float, kept: bool) -> VariantRecord:
        return VariantRecord(
            variant_id=vid, dimension="metric", value="mean",
            fingerprint="a" * 64, effect=effect, direction="+",
            significant=False, threshold_met=True, p_two_sided=0.5,
            n_samples=4, conclusion_kept=kept)

    # --- H. robustness 量化 / 哈希链 / 议程闭环 ---
    rec_a = _mk_record("A", 2.0, True)
    rec_b = _mk_record("B", 4.0, False)
    rec_b.failed_conditions = ["direction"]
    quant = quantify_robustness([rec_a, rec_b], 3.0)
    cases.append(_case("robustness_ratio", quant.robustness, 0.5))
    cases.append(_case("robustness_range", quant.metric_range, 2.0))
    cases.append(_case("robustness_mean", quant.metric_mean, 3.0))
    cases.append(_case("robustness_std", quant.metric_std, 1.0, tolerance=1e-9))
    cases.append(_case("robustness_cv", quant.metric_cv, 1.0 / 3.0,
                       tolerance=1e-9))
    cases.append(_case("robustness_worst_in_set",
                       quant.worst_variant in ("A", "B"), True))
    cases.append(_case("robustness_flip_list", quant.flipped_variant_ids, ["B"]))
    quant_zero = quantify_robustness(
        [_mk_record("A", 0.0, True), _mk_record("B", 0.0, True)], 0.0)
    cases.append(_case("robustness_cv_undefined_when_zero",
                       quant_zero.metric_cv is None, True))

    built = build_variant_record(decl_median, 1.5, cond_primary,
                                 comparison_same, {"subset": "all"},
                                 seed=9, prev_hash="d" * 64)
    cases.append(_case("chain_hash_matches_record",
                       built.record_hash, chain_hash("d" * 64, built)))
    chain_obj = [VariantRecord.from_dict(built.to_dict())]
    chain_ok = recompute_chain(chain_obj, "d" * 64)
    cases.append(_case("chain_recompute_ok", chain_ok["ok"], True))
    tampered = VariantRecord.from_dict(built.to_dict())
    tampered.record_hash = "0" * 64
    cases.append(_case("chain_tamper_detected",
                       recompute_chain([tampered], "d" * 64)["ok"], False))

    agenda = build_limitation_agenda([rec_b], cond_primary, 0.5, policy={})
    cases.append(_case("agenda_entry_count", len(agenda), 1))
    cases.append(_case("agenda_entry_field_complete",
                       LimitationEntry.from_dict(agenda[0]).is_complete(), True))
    cov_ok = verify_limitation_coverage([rec_b], agenda, 0.5, config=cfg)
    cases.append(_case("agenda_coverage_ok", cov_ok["ok"], True))
    cases.append(_case("agenda_missing_detected",
                       verify_limitation_coverage([rec_b], [], 0.5,
                                                  config=cfg)["ok"], False))
    cov_full = verify_limitation_coverage([], [], 1.0, config=cfg)
    cases.append(_case("agenda_full_branch_no_new", cov_full["required"], False))
    cases.append(_case("agenda_full_branch_ok", cov_full["ok"], True))
    cases.append(_case("agenda_full_branch_note",
                       "无需新增" in cov_full["note"], True))

    # --- I. build_analysis 两条分支真实运行 ---
    flip_analysis = build_analysis(_minimal_payload(True))
    full_analysis = build_analysis(_minimal_payload(False))
    cases.append(_case("flip_branch_robustness_lt_one",
                       flip_analysis["robustness"]["robustness"] < 1.0, True))
    cases.append(_case("flip_branch_requires_limitations",
                       flip_analysis["limitations_required"], True))
    cases.append(_case("flip_branch_agenda_matches_flips",
                       len(flip_analysis["limitation_agenda"]),
                       len(flip_analysis["robustness"]["flipped_variant_ids"])))
    cases.append(_case("flip_branch_coverage_ok",
                       flip_analysis["limitation_coverage"]["ok"], True))
    cases.append(_case("flip_branch_chain_ok",
                       flip_analysis["hash_chain"]["ok"], True))
    cases.append(_case("flip_branch_recompute_ok",
                       flip_analysis["recompute_check"]["ok"], True))
    cases.append(_case("full_branch_robustness_one",
                       full_analysis["robustness"]["robustness"], 1.0))
    cases.append(_case("full_branch_no_limitations",
                       full_analysis["limitations_required"], False))
    cases.append(_case("full_branch_agenda_empty",
                       len(full_analysis["limitation_agenda"]), 0))
    cases.append(_case("full_branch_coverage_ok",
                       full_analysis["limitation_coverage"]["ok"], True))
    cases.append(_case("full_branch_coverage_note",
                       "无需新增" in full_analysis["limitation_coverage"]["note"],
                       True))
    cases.append(_case("manifest_recheck_ok",
                       flip_analysis["manifest_fingerprint_recheck_ok"], True))
    cases.append(_case("primary_recompute_recorded",
                       flip_analysis["primary"]["condition"]["n_samples"], 4))
    cases.append(_case("analysis_deterministic",
                       build_analysis(_minimal_payload(True))["robustness"],
                       flip_analysis["robustness"]))

    # --- J. 渲染结构与可选上游交叉引用（内联替身，不触碰外部文件） ---
    class _InlineCtx:
        def __init__(self) -> None:
            self.is_selftest = True
            self.data_origins: list[dict[str, Any]] = []
            self.root = PROJECT_ROOT

        def config_value(self, key: str, default: Any = None) -> Any:
            return default

        def upstream(self, num: int, optional: bool = False) -> Any:
            return None

        def require_input(self, name: str, kind: str = "json") -> Any:
            return _minimal_payload(False)

    inline_ctx = _InlineCtx()
    loaded_payload, loaded_cfg = load_input(inline_ctx)
    cases.append(_case("load_input_synthetic_checked",
                       loaded_payload["synthetic"], True))
    cases.append(_case("load_input_config_alpha", loaded_cfg["alpha"], 0.05))
    refs = collect_cross_references(inline_ctx, loaded_payload)
    cases.append(_case("crossref_future_step_skipped",
                       refs["future_steps_skipped"], [77]))
    cases.append(_case("crossref_all_targets_recorded",
                       len(refs["records"]), 3))
    cases.append(_case("crossref_missing_not_failure",
                       all("reason" in r for r in refs["records"]), True))
    cases.append(_case("crossref_available_zero",
                       refs["available"], 0))
    main_payload = render_main_payload(flip_analysis, refs, inline_ctx)
    cases.append(_case("main_payload_variant_count",
                       len(main_payload["variants"]), 2))
    cases.append(_case("main_payload_robustness",
                       main_payload["robustness"]["robustness"], 0.5))
    cases.append(_case("main_payload_has_methodology",
                       "保持主结论的变体数" in main_payload["methodology"], True))
    rows = render_variant_rows(flip_analysis)
    cases.append(_case("variant_rows_count", len(rows), 2))
    agenda_rows = render_agenda_rows(flip_analysis)
    cases.append(_case("agenda_rows_count", len(agenda_rows), 1))
    jsonl_records = render_variant_jsonl(flip_analysis)
    cases.append(_case("jsonl_genesis_first",
                       jsonl_records[0]["record_type"], "chain_genesis"))
    cases.append(_case("jsonl_head_last",
                       jsonl_records[-1]["record_type"], "chain_head"))
    cases.append(_case("jsonl_variant_count",
                       sum(1 for r in jsonl_records
                           if r["record_type"] == "variant"), 2))
    report = render_report_md(flip_analysis, refs, inline_ctx)
    cases.append(_case("report_methodology_heading", "判定口径成文" in report, True))
    cases.append(_case("report_agenda_heading", "局限性议程表" in report, True))
    cases.append(_case("report_data_origin", "SYNTHETIC_SELFTEST" in report, True))
    full_report = render_report_md(full_analysis, refs, inline_ctx)
    cases.append(_case("report_full_branch_note", "无需新增" in full_report, True))

    # CSV / JSONL 生成函数的内存级解析往返（不写外部文件）
    import csv as _csv
    from io import StringIO as _StringIO
    buffer = _StringIO()
    writer = _csv.DictWriter(buffer, fieldnames=VARIANT_CSV_FIELDS,
                             lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    buffer.seek(0)
    parsed_rows = list(_csv.DictReader(buffer))
    cases.append(_case("csv_roundtrip_rows", len(parsed_rows), len(rows)))
    cases.append(_case("csv_roundtrip_header",
                       tuple(parsed_rows[0].keys()), VARIANT_CSV_FIELDS))
    jsonl_text = "\n".join(canonical_json(r) for r in jsonl_records)
    reparsed = [json.loads(line) for line in jsonl_text.splitlines()]
    cases.append(_case("jsonl_roundtrip_count", len(reparsed), len(jsonl_records)))
    cases.append(_case("jsonl_roundtrip_head",
                       reparsed[-1]["record_type"], "chain_head"))

    return cases


# ---------------------------------------------------------------------------
# 12. 步骤类：装载 -> 真实计算 -> 写产物 -> 基于产物的验收断言
# ---------------------------------------------------------------------------


class Step072(Step):
    """072 sensitivity_analysis：变体预先声明、真实重算与稳健性量化。"""

    SPEC_NUM = 72  # 与 steps_data.py 的 num=72 对应（审计按字面量校验）
    requires_human = False
    description = ("冻结预先声明的评估变体，固定种子确定性重算主指标，"
                   "量化 robustness 并对 <1.0 的失败变体生成局限性议程闭环")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.analysis: dict[str, Any] = {}
        self.cross_refs: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.intercept: dict[str, Any] = {}

    def _probe_undeclared_intercept(self,
                                    manifest: DeclarationManifest) -> dict[str, Any]:
        """真实执行一次运行期守卫拦截自检，把结果写入核验产物。"""
        ghost = "UNDECLARED_GHOST_VARIANT"
        blocked = False
        detail = ""
        try:
            guard_variant(ghost, manifest)
        except UndeclaredVariantError as exc:
            blocked = True
            detail = str(exc)
        return {
            "probe_id": ghost,
            "blocked": bool(blocked),
            "detail": detail,
            "declared_ids": manifest.ids,
        }

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.analysis = build_analysis(self.payload, config=self.config)
        self.cross_refs = collect_cross_references(self.ctx, self.payload)
        self.cases = self_test()
        manifest = DeclarationManifest.from_dict(self.analysis["manifest"])
        self.intercept = self._probe_undeclared_intercept(manifest)

    def _write(self) -> list[Any]:
        store = self.store
        written: list[Any] = []
        written.append(store.write_json(
            ARTIFACT_MAIN, render_main_payload(self.analysis, self.cross_refs,
                                               self.ctx)))
        written.append(store.write_json(
            ARTIFACT_DECLARATIONS, render_declarations_payload(self.analysis)))
        written.append(store.write_csv(
            ARTIFACT_VARIANTS_CSV, render_variant_rows(self.analysis),
            fieldnames=VARIANT_CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_VARIANTS_JSONL, render_variant_jsonl(self.analysis)))
        written.append(store.write_csv(
            ARTIFACT_AGENDA_CSV, render_agenda_rows(self.analysis),
            fieldnames=AGENDA_CSV_FIELDS))
        written.append(store.write_text(
            ARTIFACT_REPORT_MD, render_report_md(self.analysis,
                                                 self.cross_refs, self.ctx)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.cases)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.analysis, self.cross_refs,
                                        self.cases, self.intercept)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        written = self._write()
        summary = self.analysis["robustness"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "variant_total": summary["variant_total"],
                "variant_kept": summary["variant_kept"],
                "robustness": summary["robustness"],
                "flipped_variants": summary["flipped_variant_ids"],
                "limitations_required": self.analysis["limitations_required"],
                "agenda_entries": len(self.analysis["limitation_agenda"]),
                "coverage_ok": self.analysis["limitation_coverage"]["ok"],
                "chain_ok": self.analysis["hash_chain"]["ok"],
                "recompute_ok": self.analysis["recompute_check"]["ok"],
                "undeclared_intercept_blocked": self.intercept["blocked"],
                "upstream_available": self.cross_refs["available"],
                "upstream_unavailable": self.cross_refs["unavailable"],
                "self_test_passed": sum(1 for c in self.cases if c["passed"]),
                "self_test_total": len(self.cases),
                "data_origin": "SYNTHETIC_SELFTEST" if self.analysis["synthetic"]
                               else "RESEARCHER_INPUT",
            },
            note=("变体声明时间先于运行时间戳并冻结 SHA-256 指纹；主指标由评估集"
                  "固定种子真实重算；robustness 量化与局限性议程闭环均基于产物"),
        )

    def _checks(self) -> list[Check]:
        """把 072 验收标准逐条转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main = self.store.read_json(ARTIFACT_MAIN)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        report = self.store.read_text(ARTIFACT_REPORT_MD)
        manifest_dict = main["variant_declaration_manifest"]
        manifest = DeclarationManifest.from_dict(manifest_dict)
        records = [VariantRecord.from_dict(r) for r in main["variants"]]
        decl_index = manifest.index()
        run_ts = main["run_timestamp"]

        required_keys = (
            "variants", "robustness", "limitation_agenda", "hash_chain",
            "recompute_check", "methodology", "robustness_definition",
            "variant_declaration_manifest", "upstream_cross_references",
        )
        checks.append(Check(
            "main_artifact_schema_complete",
            all(k in main for k in required_keys)
            and len(main["variants"]) == manifest_dict["count"],
            f"主产物含 {sum(1 for k in required_keys if k in main)}"
            f"/{len(required_keys)} 个必需字段，变体数 {len(main['variants'])}",
            ARTIFACT_MAIN))

        declared_match = all(
            r.variant_id in decl_index
            and r.fingerprint == decl_index[r.variant_id].fingerprint
            and decl_index[r.variant_id].computed_fingerprint()
            == decl_index[r.variant_id].fingerprint
            for r in records)
        checks.append(Check(
            "all_variants_predeclared_and_frozen",
            bool(records) and declared_match and len(records) == len(decl_index),
            f"{len(records)} 条记录均匹配冻结声明且指纹可重算",
            ARTIFACT_DECLARATIONS))

        times_ok = True
        for decl in manifest.declarations:
            if parse_iso_datetime(decl.declared_at) >= parse_iso_datetime(run_ts):
                times_ok = False
        checks.append(Check(
            "declarations_precede_run_timestamp",
            times_ok and bool(manifest.declarations),
            f"{len(manifest.declarations)} 条声明时间均严格早于 {run_ts}",
            ARTIFACT_DECLARATIONS))

        manifest_hex = is_sha256_hex(manifest.manifest_fingerprint)
        recheck = recompute_manifest_fingerprint(manifest, run_ts)
        checks.append(Check(
            "manifest_fingerprint_valid",
            manifest_hex and recheck == manifest.manifest_fingerprint
            and bool(main["manifest_fingerprint_recheck_ok"]),
            "冻结清单 SHA-256 指纹合法且独立重算一致",
            ARTIFACT_DECLARATIONS))

        intercept = verification["undeclared_variant_intercept"]
        checks.append(Check(
            "undeclared_variant_intercepted",
            bool(intercept["blocked"]) and intercept["probe_id"] not in decl_index,
            "运行期未声明变体被守卫拦截并如实记录",
            ARTIFACT_VERIFICATION))

        samples = [EvalSample.from_dict(x) for x in main["evaluation_set"]]
        primary = ConditionResult.from_dict(main["primary_experiment"]["condition"])
        independent = recompute_from_records(
            samples, records, primary, config=self.config,
            base_seed=int(main["base_seed"]))
        checks.append(Check(
            "metrics_recomputed_from_artifact",
            bool(independent["ok"]) and independent["checked"] == len(records),
            f"从产物独立重算 {independent['checked']} 条，指标与三条件"
            f"{'一致' if independent['ok'] else '不一致'}",
            ARTIFACT_VARIANTS_JSONL))

        kept = sum(1 for r in records if r.conclusion_kept)
        expected_ratio = (kept / len(records)) if records else 0.0
        quant = main["robustness"]
        dispersion_ok = all(k in quant for k in
                            ("metric_range", "metric_std", "metric_cv",
                             "worst_variant", "flipped_variant_ids"))
        checks.append(Check(
            "robustness_formula_matches",
            bool(records) and 0.0 <= quant["robustness"] <= 1.0
            and abs(quant["robustness"] - expected_ratio) <= 1e-9
            and dispersion_ok,
            f"robustness={quant['robustness']:.6f} 与 {kept}/{len(records)}"
            f" 一致，离散度字段齐全",
            ARTIFACT_MAIN))

        conditions_ok = all(
            set(r.condition_comparison.keys()) == set(CONCLUSION_CONDITIONS)
            and set(r.failed_conditions).issubset(set(CONCLUSION_CONDITIONS))
            for r in records)
        checks.append(Check(
            "three_conclusion_conditions_per_variant",
            bool(records) and conditions_ok,
            f"{len(records)} 条记录均含方向/显著性/阈值三条件比对",
            ARTIFACT_VARIANTS_CSV))

        flips = [r for r in records if not r.conclusion_kept]
        agenda = main["limitation_agenda"]
        coverage = main["limitation_coverage"]
        if main["limitations_required"]:
            entry_ids = [e["variant_id"] for e in agenda]
            per_flip_ok = all(
                entry_ids.count(r.variant_id) == 1
                and any(LimitationEntry.from_dict(e).is_complete()
                        for e in agenda if e["variant_id"] == r.variant_id)
                for r in flips)
            closure_ok = (bool(coverage["ok"]) and not coverage["missing"]
                          and len(agenda) == len(flips) and per_flip_ok
                          and quant["robustness"] <
                          main["thresholds"]["robustness_target"])
        else:
            closure_ok = (not agenda and bool(coverage["ok"])
                          and not flips
                          and quant["robustness"] >=
                          main["thresholds"]["robustness_target"])
        checks.append(Check(
            "limitation_agenda_closed_per_flip",
            bool(closure_ok),
            (f"robustness<目标：{len(flips)} 个失败/翻转变体，"
             f"议程 {len(agenda)} 条，逐条核对"
             f"{'通过' if closure_ok else '未通过'}"
             if main["limitations_required"] else
             "robustness 达到目标：如实标注无需新增局限性条目"),
            ARTIFACT_AGENDA_CSV))

        chain = main["hash_chain"]
        chain_recheck = recompute_chain(records, chain["genesis"])
        checks.append(Check(
            "hash_chain_valid",
            bool(chain["ok"]) and bool(chain_recheck["ok"])
            and chain["genesis"] == manifest.manifest_fingerprint
            and chain["head"] == (records[-1].record_hash if records else "")
            and chain["length"] == len(records),
            f"逐变体哈希链 {chain['length']} 条，链头=清单指纹，"
            f"独立重算{'一致' if chain_recheck['ok'] else '不一致'}",
            ARTIFACT_VARIANTS_JSONL))

        recompute = main["recompute_check"]
        checks.append(Check(
            "recompute_check_passed",
            bool(recompute["ok"]) and recompute["checked"] == len(records),
            f"独立第二遍重算 {recompute['checked']} 条全部一致",
            ARTIFACT_VERIFICATION))

        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_VARIANTS_CSV))
        checks.append(Check(
            "variant_csv_rows_match",
            len(csv_rows) == len(records)
            and tuple(csv_rows[0].keys()) == VARIANT_CSV_FIELDS,
            f"CSV {len(csv_rows)} 行 = 变体数 {len(records)}，表头齐全",
            ARTIFACT_VARIANTS_CSV))

        jsonl = io.read_jsonl(self.store.resolve(ARTIFACT_VARIANTS_JSONL))
        jsonl_variants = sum(1 for r in jsonl if r.get("record_type") == "variant")
        checks.append(Check(
            "variant_jsonl_structure",
            bool(jsonl) and jsonl[0].get("record_type") == "chain_genesis"
            and jsonl[-1].get("record_type") == "chain_head"
            and jsonl_variants == len(records),
            f"JSONL 含链头/链尾与 {jsonl_variants} 条逐变体记录",
            ARTIFACT_VARIANTS_JSONL))

        agenda_csv = io.read_csv(self.store.resolve(ARTIFACT_AGENDA_CSV))
        checks.append(Check(
            "agenda_csv_rows_match",
            len(agenda_csv) == len(agenda),
            f"局限性议程表 {len(agenda_csv)} 行 = 议程条目 {len(agenda)}",
            ARTIFACT_AGENDA_CSV))

        checks.append(Check(
            "report_states_methodology_and_thresholds",
            "判定口径成文" in report and "robustness" in report
            and "局限性议程表" in report
            and "保持主结论的变体数" in report,
            "稳健性报告成文写明阈值、判定口径、robustness 定义与议程表",
            ARTIFACT_REPORT_MD))

        checks.append(Check(
            "report_declares_data_origin",
            ("SYNTHETIC_SELFTEST" in report or "RESEARCHER_INPUT" in report)
            and "数据来源" in report,
            "报告如实声明数据来源（自检/研究者录入）",
            ARTIFACT_REPORT_MD))

        refs = main["upstream_cross_references"]
        targets = set(refs["targets"])
        recorded = {r["step"] for r in refs["records"]}
        future_marked = any(
            r["step"] >= STEP_NUM
            and r["reason"] == "future_or_self_step_cannot_be_upstream"
            for r in refs["records"])
        upstream_ok = (bool(recorded) and targets.issubset(recorded)
                       and all("reason" in r for r in refs["records"])
                       and bool(future_marked))
        checks.append(Check(
            "upstream_cross_references_recorded",
            upstream_ok,
            f"交叉引用 {len(recorded)} 个目标全部登记状态，"
            f"未来步骤如实记为不可引用；可用 {refs['available']}"
            f"/缺失 {refs['unavailable']}",
            ARTIFACT_MAIN))

        selftest = verification["self_test"]
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.cases) and all(c["passed"] for c in self.cases)
            and selftest["passed"] == selftest["total"]
            and selftest["total"] >= 40,
            f"内嵌自测 {selftest['passed']}/{selftest['total']} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step072


# ---------------------------------------------------------------------------
# 13. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 072 sensitivity_analysis：变体预先声明与稳健性量化")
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
