# -*- coding: utf-8 -*-
"""步骤 074/100 · negative_result_interpretation（阴性结果可能原因解释）。

规格唯一来源：项目根 steps_data.py 中 num=74 的记录，本模块不另写一套规格。
    职责  : 解释阴性结果可能原因
    输入  : 070（假设检验：p 值 / 效应量 / 置信区间 / n）+ 030（功效分析：功效 /
            最小样本量），另由研究者录入 074_input.json 承载待解释的检验集合
    输出  : 阴性结果解释
    产物  : outputs/074_negative.md
    验收  : 三选一及以上（假设错 / 功效不足 / 方法不灵敏）有依据；不粉饰

本模块把「阴性结果解释」从自由发挥的文字工作转成可复算、可审计的计算：
    1. 装载 070 型检验结果与 030 型功效评估，逐检验做内部一致性复算（由
       置信区间反推标准误与概率值、由效应量与样本量复算功效与所需样本量），
       不一致如实记录，不擅自改写用户输入；
    2. 对三条候选原因分别做数值证据判定：假设本身错误（假设效应不存在）、
       统计功效不足、方法不灵敏。每条判定都附带数值依据字符串、量化指标与
       证据引用，缺少数值依据时 supported=False，绝不因为「讲得通」就置真；
    3. 尊重门控关系：方法不灵敏或功效不足成立时，不允许把阴性读数解释成
       「假设本身错误」的证据，避免用低效度测量支持强结论；
    4. 对待审表述做「不粉饰」审计：识别把阴性写成阳性的措辞、绝对化否定、
       以及忽视方法局限的表述，逐条给出降级理由；程序自己生成的解释文本
       只陈述数值事实与证据边界，不使用倾向性结论语言；
    5. 逐检验记录用 SHA-256 串成哈希链，另写结构化 JSON、原因明细 CSV、
       表述审计 JSONL、自测记录与核验记录，全部可由标准库解析器读回。

它明确不做、也绝不伪装做的事：
    * 不替研究者写研究结论，不把阴性改写成阳性或「接近阳性」；
    * 不在正文逻辑里写死任何 p 值、样本量、效应量或显著性结论，所有数值
      都在运行时由 074_input.json 读入并复算；
    * 不把合成自检材料当科研证据，selftest 产物携带 SYNTHETIC_SELFTEST 血缘；
    * 不读取编号不小于本步的步骤产物，缺失的可选上游如实记为不可用；
    * 不把格式层面的合法性说成内容已被人工确认。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 074_negative_result_interpretation/s074_negative_result_interpretation.py --self-test
    python 074_negative_result_interpretation/s074_negative_result_interpretation.py --selftest
    python -m research_agent run 074 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

# 实现文件位于步骤自己的文件夹（074_negative_result_interpretation/），不是
# Python 包；加入项目根使独立运行 --self-test 时仍能导入 research_agent。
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
# 0. 常量、正则与方法学枚举（阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 74
SLUG = "negative_result_interpretation"

INPUT_NAME = "074_input"

ARTIFACT_MAIN = "074_negative.md"
ARTIFACT_STRUCTURED = "074_structured.json"
ARTIFACT_EVIDENCE_CSV = "074_cause_evidence.csv"
ARTIFACT_AUDIT_JSONL = "074_statement_audit.jsonl"
ARTIFACT_SELFTEST = "074_self_test.json"
ARTIFACT_VERIFICATION = "074_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 三条候选原因的固定编号与标签（顺序固定，写入报告口径）。
CAUSE_HYPOTHESIS = "HYPOTHESIS_NOT_SUPPORTED"
CAUSE_LOW_POWER = "INSUFFICIENT_POWER"
CAUSE_METHOD = "METHOD_INSENSITIVE"
CAUSE_IDS = (CAUSE_HYPOTHESIS, CAUSE_LOW_POWER, CAUSE_METHOD)
CAUSE_LABELS = {
    CAUSE_HYPOTHESIS: "假设本身错误（所假设的效应缺乏支持）",
    CAUSE_LOW_POWER: "统计功效不足",
    CAUSE_METHOD: "方法不灵敏",
}

# 表述审计词表。这些是语言模式，不是科研结论；命中只表示「表述需要降级」。
POSITIVE_SPIN_PHRASES = (
    "接近显著", "趋于显著", "边际显著", "改善趋势", "上升趋势",
    "优于对照", "证明有效", "确认有效", "具有优势",
)
ABSOLUTE_NEGATIVE_PHRASES = (
    "完全无效", "绝对无效", "毫无作用", "完全没有差异",
    "确定无效", "不成立", "被证伪",
)
CERTAINTY_PHRASES = ("证明", "证实", "必然", "一定", "毫无疑问")
NEGATION_CUES = ("未观察", "无差异", "没有差异", "无效", "不成立")
METHOD_CAVEAT_CUES = ("灵敏度", "受限于", "检测下限", "可靠性", "方法")

# 判定分档：用于报告中区分「证据不支持」与「无法判定」。
VERDICT_EVIDENCE_LACKING = "证据不支持所关注的效应水平"
VERDICT_INDETERMINATE = "现有数据不足以判定"
VERDICT_METHOD_UNREADABLE = "方法灵敏度不足，读数不可据以判定假设"

# 默认方法学阈值（不是科研数据，可被输入 thresholds / ctx 配置覆盖）。
DEFAULT_THRESHOLDS: dict[str, float | int] = {
    "alpha": 0.05,
    "target_power": 0.80,
    "sesoi_default": 0.5,
    "small_effect_bound": 0.2,
    "ci_exclusion_margin": 0.0,
    "power_tolerance": 0.02,
    "consistency_tolerance": 0.03,
    "min_positive_control_rate": 0.80,
    "min_reliability": 0.70,
    "min_dynamic_range_coverage": 0.90,
    "max_assay_resolution_ratio": 1.0,
    "min_supported_causes": 1,
    "direction_epsilon": 1e-9,
}

# 可选上游交叉引用目标：70 为假设检验，30 为功效分析，77 为未来步骤。
DEFAULT_UPSTREAM_TARGETS = (70, 30, 77)

TEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{1,31}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
NUMERIC_TOKEN_PATTERN = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
ISO_DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序错误」
# ---------------------------------------------------------------------------


class NegativeInputError(ValueError):
    """074_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class NumericConsistencyError(ValueError):
    """输入的 p 值 / 效应量 / 区间 / 功效之间出现无法解释的数值冲突。"""


class CauseEvidenceError(RuntimeError):
    """三原因判定逻辑失败，例如没有任何原因达到数值证据阈值却强行解释。"""


class StatementAuditError(ValueError):
    """待审表述记录结构不合规，无法执行不粉饰审计。"""


class ProvenanceError(RuntimeError):
    """数据血缘缺失或伪造，结果不可追溯。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class Thresholds:
    """方法学阈值集合。字段均为判定参数，不含任何科研数据或结论。"""

    alpha: float = 0.05
    target_power: float = 0.80
    sesoi_default: float = 0.5
    small_effect_bound: float = 0.2
    ci_exclusion_margin: float = 0.0
    power_tolerance: float = 0.02
    consistency_tolerance: float = 0.03
    min_positive_control_rate: float = 0.80
    min_reliability: float = 0.70
    min_dynamic_range_coverage: float = 0.90
    max_assay_resolution_ratio: float = 1.0
    min_supported_causes: int = 1
    direction_epsilon: float = 1e-9

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "Thresholds":
        merged = dict(DEFAULT_THRESHOLDS)
        if isinstance(payload, Mapping):
            for key in DEFAULT_THRESHOLDS:
                if key in payload:
                    merged[key] = payload[key]
        return cls(
            alpha=float(merged["alpha"]),
            target_power=float(merged["target_power"]),
            sesoi_default=float(merged["sesoi_default"]),
            small_effect_bound=float(merged["small_effect_bound"]),
            ci_exclusion_margin=float(merged["ci_exclusion_margin"]),
            power_tolerance=float(merged["power_tolerance"]),
            consistency_tolerance=float(merged["consistency_tolerance"]),
            min_positive_control_rate=float(merged["min_positive_control_rate"]),
            min_reliability=float(merged["min_reliability"]),
            min_dynamic_range_coverage=float(merged["min_dynamic_range_coverage"]),
            max_assay_resolution_ratio=float(merged["max_assay_resolution_ratio"]),
            min_supported_causes=int(merged["min_supported_causes"]),
            direction_epsilon=float(merged["direction_epsilon"]),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha": float(self.alpha),
            "target_power": float(self.target_power),
            "sesoi_default": float(self.sesoi_default),
            "small_effect_bound": float(self.small_effect_bound),
            "ci_exclusion_margin": float(self.ci_exclusion_margin),
            "power_tolerance": float(self.power_tolerance),
            "consistency_tolerance": float(self.consistency_tolerance),
            "min_positive_control_rate": float(self.min_positive_control_rate),
            "min_reliability": float(self.min_reliability),
            "min_dynamic_range_coverage": float(self.min_dynamic_range_coverage),
            "max_assay_resolution_ratio": float(self.max_assay_resolution_ratio),
            "min_supported_causes": int(self.min_supported_causes),
            "direction_epsilon": float(self.direction_epsilon),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Thresholds":
        return cls.from_mapping(payload)

    def validate(self) -> None:
        if not 0.0 < self.alpha < 1.0:
            raise NegativeInputError("alpha 必须在 (0,1) 内")
        if not 0.0 < self.target_power < 1.0:
            raise NegativeInputError("target_power 必须在 (0,1) 内")
        if self.sesoi_default <= 0.0 or self.small_effect_bound <= 0.0:
            raise NegativeInputError("效应阈值必须为正数")
        if self.power_tolerance < 0.0 or self.consistency_tolerance < 0.0:
            raise NegativeInputError("容差不能为负")
        if self.min_supported_causes < 1:
            raise NegativeInputError("min_supported_causes 至少为 1")


@dataclass
class HypothesisTest:
    """一条来自 070 型假设检验的阴性读数（标准化效应量口径）。"""

    test_id: str
    metric: str
    test_type: str
    p_value: float
    effect_size: float
    ci_low: float
    ci_high: float
    n_per_group: int
    alpha: float
    source_step: int = 70
    claim_direction: str = "unspecified"

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": str(self.test_id),
            "source_step": int(self.source_step),
            "metric": str(self.metric),
            "test_type": str(self.test_type),
            "p_value": float(self.p_value),
            "effect_size": float(self.effect_size),
            "ci_low": float(self.ci_low),
            "ci_high": float(self.ci_high),
            "n_per_group": int(self.n_per_group),
            "alpha": float(self.alpha),
            "claim_direction": str(self.claim_direction),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HypothesisTest":
        return cls(
            test_id=str(payload.get("test_id", "")),
            source_step=int(payload.get("source_step", 70)),
            metric=str(payload.get("metric", "")),
            test_type=str(payload.get("test_type", "")),
            p_value=float(payload.get("p_value", 1.0)),
            effect_size=float(payload.get("effect_size", 0.0)),
            ci_low=float(payload.get("ci_low", 0.0)),
            ci_high=float(payload.get("ci_high", 0.0)),
            n_per_group=int(payload.get("n_per_group", 0)),
            alpha=float(payload.get("alpha", 0.05)),
            claim_direction=str(payload.get("claim_direction", "unspecified")),
        )

    def validate(self, *, index: int) -> None:
        if not TEST_ID_PATTERN.match(self.test_id):
            raise NegativeInputError(f"检验第 {index + 1} 条 test_id 非法：{self.test_id!r}")
        if not self.metric.strip() or not self.test_type.strip():
            raise NegativeInputError(f"检验 {self.test_id} 的 metric/test_type 不能为空")
        for name in ("p_value", "effect_size", "ci_low", "ci_high", "alpha"):
            value = float(getattr(self, name))
            if not math.isfinite(value):
                raise NegativeInputError(f"检验 {self.test_id} 的 {name} 非有限数")
        if not 0.0 <= self.p_value <= 1.0:
            raise NegativeInputError(f"检验 {self.test_id} 的概率值超出 [0,1]")
        if not 0.0 < self.alpha < 1.0:
            raise NegativeInputError(f"检验 {self.test_id} 的 alpha 超出 (0,1)")
        if self.n_per_group < 2:
            raise NegativeInputError(f"检验 {self.test_id} 的每组样本量不足 2")
        if self.ci_low > self.ci_high:
            raise NegativeInputError(f"检验 {self.test_id} 的区间上下界倒置")

    @property
    def is_negative(self) -> bool:
        return self.p_value >= self.alpha


@dataclass
class PowerAssessment:
    """一条来自 030 型功效分析的评估（以所关注效应 SESOI 为基准）。"""

    test_id: str
    power: float
    required_n_per_group: int
    observed_n_per_group: int
    sesoi: float
    alpha: float
    source_step: int = 30
    approximation: str = "two_sample_normal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": str(self.test_id),
            "source_step": int(self.source_step),
            "power": float(self.power),
            "required_n_per_group": int(self.required_n_per_group),
            "observed_n_per_group": int(self.observed_n_per_group),
            "sesoi": float(self.sesoi),
            "alpha": float(self.alpha),
            "approximation": str(self.approximation),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PowerAssessment":
        return cls(
            test_id=str(payload.get("test_id", "")),
            source_step=int(payload.get("source_step", 30)),
            power=float(payload.get("power", 0.0)),
            required_n_per_group=int(payload.get("required_n_per_group", 0)),
            observed_n_per_group=int(payload.get("observed_n_per_group", 0)),
            sesoi=float(payload.get("sesoi", 0.0)),
            alpha=float(payload.get("alpha", 0.05)),
            approximation=str(payload.get("approximation", "")),
        )

    def validate(self, *, index: int) -> None:
        if not TEST_ID_PATTERN.match(self.test_id):
            raise NegativeInputError(f"功效分析第 {index + 1} 条 test_id 非法")
        for name in ("power", "sesoi", "alpha"):
            if not math.isfinite(float(getattr(self, name))):
                raise NegativeInputError(f"功效分析 {self.test_id} 的 {name} 非有限数")
        if not 0.0 <= self.power <= 1.0:
            raise NegativeInputError(f"功效分析 {self.test_id} 的功效超出 [0,1]")
        if self.sesoi <= 0.0:
            raise NegativeInputError(f"功效分析 {self.test_id} 的效应阈值须为正")
        if self.required_n_per_group < 2 or self.observed_n_per_group < 2:
            raise NegativeInputError(f"功效分析 {self.test_id} 的样本量非法")


@dataclass
class MethodProfile:
    """一条测量方法灵敏度画像，用于判定「方法不灵敏」是否有数值依据。"""

    test_id: str
    method_name: str
    positive_control_detection_rate: float
    reliability: float
    dynamic_range_coverage: float
    assay_resolution_effect: float
    resolution_unit: str = "standardized_effect"

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": str(self.test_id),
            "method_name": str(self.method_name),
            "positive_control_detection_rate":
                float(self.positive_control_detection_rate),
            "reliability": float(self.reliability),
            "dynamic_range_coverage": float(self.dynamic_range_coverage),
            "assay_resolution_effect": float(self.assay_resolution_effect),
            "resolution_unit": str(self.resolution_unit),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MethodProfile":
        return cls(
            test_id=str(payload.get("test_id", "")),
            method_name=str(payload.get("method_name", "")),
            positive_control_detection_rate=float(
                payload.get("positive_control_detection_rate", 0.0)),
            reliability=float(payload.get("reliability", 0.0)),
            dynamic_range_coverage=float(payload.get("dynamic_range_coverage", 0.0)),
            assay_resolution_effect=float(payload.get("assay_resolution_effect", 0.0)),
            resolution_unit=str(payload.get("resolution_unit", "standardized_effect")),
        )

    def validate(self, *, index: int) -> None:
        if not TEST_ID_PATTERN.match(self.test_id):
            raise NegativeInputError(f"方法画像第 {index + 1} 条 test_id 非法")
        if not self.method_name.strip():
            raise NegativeInputError(f"方法画像 {self.test_id} 的名称不能为空")
        for name in ("positive_control_detection_rate", "reliability",
                     "dynamic_range_coverage", "assay_resolution_effect"):
            if not math.isfinite(float(getattr(self, name))):
                raise NegativeInputError(f"方法画像 {self.test_id} 的 {name} 非有限数")
        for name in ("positive_control_detection_rate", "reliability",
                     "dynamic_range_coverage"):
            value = float(getattr(self, name))
            if not 0.0 <= value <= 1.0:
                raise NegativeInputError(f"方法画像 {self.test_id} 的 {name} 超出 [0,1]")
        if self.assay_resolution_effect < 0.0:
            raise NegativeInputError(f"方法画像 {self.test_id} 的分辨力指标为负")


@dataclass
class CauseEvidence:
    """单条原因的数值证据判定结果；supported 只能由真实复算得到。"""

    cause_id: str
    cause_label: str
    supported: bool
    numeric_basis: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    evidence_refs: list[str] = field(default_factory=list)
    boundary_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "cause_id": str(self.cause_id),
            "cause_label": str(self.cause_label),
            "supported": bool(self.supported),
            "numeric_basis": [str(x) for x in self.numeric_basis],
            "metrics": dict(self.metrics),
            "evidence_refs": [str(x) for x in self.evidence_refs],
            "boundary_note": str(self.boundary_note),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CauseEvidence":
        return cls(
            cause_id=str(payload.get("cause_id", "")),
            cause_label=str(payload.get("cause_label", "")),
            supported=bool(payload.get("supported", False)),
            numeric_basis=[str(x) for x in payload.get("numeric_basis", [])],
            metrics=dict(payload.get("metrics", {})),
            evidence_refs=[str(x) for x in payload.get("evidence_refs", [])],
            boundary_note=str(payload.get("boundary_note", "")),
        )

    def is_well_formed(self) -> bool:
        """supported=True 时必须给出数值依据与证据引用，否则视为空口判定。"""
        if not self.supported:
            return self.cause_id in CAUSE_IDS
        return bool(self.cause_id in CAUSE_IDS and self.numeric_basis
                    and self.evidence_refs and self.metrics and self.boundary_note)


@dataclass
class StatementAudit:
    """对待审表述的「不粉饰」审计结果，只记录语言层面的风险与理由。"""

    statement_id: str
    test_id: str
    text_sha256: str
    flags: list[str]
    severity: str
    grounded: bool
    reason: str
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement_id": str(self.statement_id),
            "test_id": str(self.test_id),
            "text_sha256": str(self.text_sha256),
            "flags": [str(x) for x in self.flags],
            "severity": str(self.severity),
            "grounded": bool(self.grounded),
            "reason": str(self.reason),
            "text": str(self.text),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StatementAudit":
        return cls(
            statement_id=str(payload.get("statement_id", "")),
            test_id=str(payload.get("test_id", "")),
            text_sha256=str(payload.get("text_sha256", "")),
            flags=[str(x) for x in payload.get("flags", [])],
            severity=str(payload.get("severity", "")),
            grounded=bool(payload.get("grounded", False)),
            reason=str(payload.get("reason", "")),
            text=str(payload.get("text", "")),
        )

    def validate(self, *, index: int) -> None:
        if not self.statement_id.strip():
            raise StatementAuditError(f"表述记录第 {index + 1} 条 id 为空")
        if self.severity not in ("none", "medium", "high"):
            raise StatementAuditError(f"表述 {self.statement_id} 的风险等级非法")
        if self.grounded and self.flags:
            raise StatementAuditError(f"表述 {self.statement_id} 自相矛盾：有风险标记却判为有据")


@dataclass
class InterpretationRecord:
    """一条检验的完整阴性解释记录，含哈希链字段。"""

    test_id: str
    hypothesis: dict[str, Any]
    power: dict[str, Any]
    method: dict[str, Any]
    consistency: dict[str, Any]
    causes: list[dict[str, Any]]
    statement_audits: list[dict[str, Any]]
    neutral_wording: str
    verdict_class: str
    supported_cause_ids: list[str]
    prev_hash: str = ""
    record_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": str(self.test_id),
            "hypothesis": dict(self.hypothesis),
            "power": dict(self.power),
            "method": dict(self.method),
            "consistency": dict(self.consistency),
            "causes": [dict(c) for c in self.causes],
            "statement_audits": [dict(a) for a in self.statement_audits],
            "neutral_wording": str(self.neutral_wording),
            "verdict_class": str(self.verdict_class),
            "supported_cause_ids": [str(x) for x in self.supported_cause_ids],
            "prev_hash": str(self.prev_hash),
            "record_hash": str(self.record_hash),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InterpretationRecord":
        return cls(
            test_id=str(payload.get("test_id", "")),
            hypothesis=dict(payload.get("hypothesis", {})),
            power=dict(payload.get("power", {})),
            method=dict(payload.get("method", {})),
            consistency=dict(payload.get("consistency", {})),
            causes=[dict(c) for c in payload.get("causes", [])],
            statement_audits=[dict(a) for a in payload.get("statement_audits", [])],
            neutral_wording=str(payload.get("neutral_wording", "")),
            verdict_class=str(payload.get("verdict_class", "")),
            supported_cause_ids=[str(x) for x in payload.get("supported_cause_ids", [])],
            prev_hash=str(payload.get("prev_hash", "")),
            record_hash=str(payload.get("record_hash", "")),
        )

    def chain_content(self) -> dict[str, Any]:
        data = self.to_dict()
        data.pop("prev_hash", None)
        data.pop("record_hash", None)
        return data


# ---------------------------------------------------------------------------
# 3. 文本规范化、确定性序列化与哈希工具
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意 Unicode 空白折叠为单个 ASCII 空格并去掉首尾空白。"""
    return " ".join(str(text).split())


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, _Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可确定性序列化的类型：{type(value).__name__}")


def canonical_json(obj: Any) -> str:
    """确定性 JSON：固定键序、紧凑分隔符、非 ASCII 原样保留。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def is_sha256_hex(text: str) -> bool:
    return bool(SHA256_HEX_PATTERN.match(str(text)))


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离，用于表述 id / 方法名的规范化比对。"""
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
            current.append(min(current[j - 1] + 1, previous[j] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, float(value)))


def is_finite_number(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def nearly_equal(left: float, right: float, tolerance: float) -> bool:
    return abs(float(left) - float(right)) <= abs(float(tolerance))


def parse_numeric_token(token: Any, *, where: str) -> float:
    if not NUMERIC_TOKEN_PATTERN.match(str(token)):
        raise NegativeInputError(f"{where} 不是合法数值：{token!r}")
    value = float(token)
    if not math.isfinite(value):
        raise NegativeInputError(f"{where} 不是有限数值：{token!r}")
    return value


def parse_iso_datetime(raw: Any) -> Any:
    """返回带时区的 datetime；格式不合规即抛 NegativeInputError。"""
    from datetime import datetime, timezone as _timezone

    text = str(raw).strip()
    if not ISO_DATETIME_PATTERN.match(text):
        raise NegativeInputError(f"时间戳非 ISO 8601 格式：{text!r}")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise NegativeInputError(f"时间戳无法解析：{text!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_timezone.utc)
    return parsed


# ---------------------------------------------------------------------------
# 4. 数值内核（标准库内联实现，全部在 self_test 中用已知参考值验证）
# ---------------------------------------------------------------------------

_LANCZOS_G = 7.0
_LANCZOS_COEF = (
    0.99999999999980993, 676.5203681218851, -1259.1392167224028,
    771.32342877765313, -176.61502916214059, 12.507343278686905,
    -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
)


def _log_gamma(x: float) -> float:
    """Lanczos 近似 log-Gamma（x>0），供正则不完全 beta 前因子使用。"""
    if x < 0.5:
        return math.log(math.pi / math.sin(math.pi * x)) - _log_gamma(1.0 - x)
    z = x - 1.0
    series = _LANCZOS_COEF[0]
    for i in range(1, len(_LANCZOS_COEF)):
        series += _LANCZOS_COEF[i] / (z + i)
    t = z + _LANCZOS_G + 0.5
    return (0.5 * math.log(2.0 * math.pi) + (z + 0.5) * math.log(t)
            - t + math.log(series))


def _betacf(a: float, b: float, x: float) -> float:
    """正则不完全 beta 的 Lentz 连分数。"""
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
    """正则不完全 beta 函数 I_x(a,b)，取值域 [0,1]。"""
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
    return clamp(value, 0.0, 1.0)


def _student_t_sf(t: float, df: float) -> float:
    """学生 t 分布上尾概率 P(T>t)；由正则不完全 beta 真实求值。"""
    if df <= 0.0:
        return 0.5
    t_abs = abs(float(t))
    if t_abs == 0.0:
        return 0.5
    x = df / (df + t_abs * t_abs)
    return 0.5 * _regularized_beta(df / 2.0, 0.5, x)


def _chi2_sf_df1(x: float) -> float:
    """自由度 1 的卡方上尾概率：erfc(sqrt(x/2))。"""
    if x <= 0.0:
        return 1.0
    return math.erfc(math.sqrt(x / 2.0))


def _normal_cdf(z: float) -> float:
    """标准正态 CDF，由 math.erf 求值。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def _normal_pdf(z: float) -> float:
    return math.exp(-0.5 * float(z) * float(z)) / math.sqrt(2.0 * math.pi)


def _inverse_normal_cdf(p: float) -> float:
    """标准正态分位数：对 _normal_cdf 做 200 步二分求根。"""
    if not 0.0 < p < 1.0:
        raise NumericConsistencyError(f"分位数概率须在 (0,1)，收到 {p!r}")
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _normal_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _two_sided_p_from_z(z: float) -> float:
    return clamp(2.0 * _normal_cdf(-abs(float(z))), 0.0, 1.0)


def _z_from_two_sided_p(p: float) -> float:
    if not 0.0 < p <= 1.0:
        raise NumericConsistencyError(f"双侧概率须在 (0,1]，收到 {p!r}")
    if p == 1.0:
        return 0.0
    return _inverse_normal_cdf(1.0 - p / 2.0)


def _power_two_sample(effect: float, n_per_group: int, alpha: float) -> float:
    """双样本标准化效应的正态近似功效：Phi(|d|*sqrt(n/2) - z_{1-alpha/2})。"""
    if n_per_group < 2:
        return 0.0
    za = _inverse_normal_cdf(1.0 - alpha / 2.0)
    return clamp(_normal_cdf(abs(float(effect)) * math.sqrt(n_per_group / 2.0)
                             - za), 0.0, 1.0)


def _required_n_two_sample(effect: float, alpha: float,
                           target_power: float) -> int:
    """达到目标功效所需每组样本量，向上取整。"""
    if effect <= 0.0:
        raise NumericConsistencyError("所需样本量要求效应阈值严格为正")
    za = _inverse_normal_cdf(1.0 - alpha / 2.0)
    zb = _inverse_normal_cdf(target_power)
    return int(math.ceil(2.0 * ((za + zb) / float(effect)) ** 2))


def _mde_two_sample(n_per_group: int, alpha: float,
                    target_power: float) -> float:
    """在给定样本量下，达到目标功效可检出的最小标准化效应。"""
    if n_per_group < 2:
        return math.inf
    za = _inverse_normal_cdf(1.0 - alpha / 2.0)
    zb = _inverse_normal_cdf(target_power)
    return (za + zb) * math.sqrt(2.0 / float(n_per_group))


def _se_from_ci(ci_low: float, ci_high: float, alpha: float) -> float:
    """由区间半宽反推标准误：SE = (upper-lower) / (2*z_{1-alpha/2})。"""
    za = _inverse_normal_cdf(1.0 - alpha / 2.0)
    return max(0.0, (float(ci_high) - float(ci_low)) / (2.0 * za))


def _round6(value: float) -> float:
    return round(float(value), 6)


# ---------------------------------------------------------------------------
# 5. 内部一致性复算：由区间反推概率，由效应量复算功效与所需样本量
# ---------------------------------------------------------------------------


def build_consistency(test: HypothesisTest, power: PowerAssessment,
                      thresholds: Thresholds) -> dict[str, Any]:
    """复算输入内部数值是否自洽；不一致只如实记录，不改写研究材料。

    复算内容：
        * 由区间半宽反推标准误，再由效应量/标准误得到双侧概率值；
        * 由 SESOI 与实际样本量复算功效；
        * 由 SESOI、alpha 与目标功效复算所需每组样本量；
        * 区间是否覆盖点估计、上下界顺序、两组样本量是否一致。
    """
    se = _se_from_ci(test.ci_low, test.ci_high, test.alpha)
    if se > 0.0:
        z_observed = abs(test.effect_size) / se
        p_recomputed = _two_sided_p_from_z(z_observed)
    else:
        z_observed = math.inf
        p_recomputed = 1.0 if abs(test.effect_size) == 0.0 else 0.0
    p_gap = abs(float(test.p_value) - p_recomputed)

    power_recomputed = _power_two_sample(
        power.sesoi, power.observed_n_per_group, power.alpha)
    power_gap = abs(float(power.power) - power_recomputed)

    required_recomputed = _required_n_two_sample(
        power.sesoi, power.alpha, thresholds.target_power)
    required_gap = abs(int(power.required_n_per_group) - required_recomputed)

    ci_contains_point = bool(test.ci_low <= test.effect_size <= test.ci_high)
    ci_width_positive = bool(test.ci_high > test.ci_low)
    n_match = bool(power.observed_n_per_group == test.n_per_group)
    alpha_match = nearly_equal(test.alpha, power.alpha, 1e-12)

    p_ok = p_gap <= thresholds.consistency_tolerance
    power_ok = power_gap <= thresholds.power_tolerance
    required_ok = required_gap <= 1
    overall = bool(p_ok and power_ok and required_ok and ci_contains_point
                   and ci_width_positive and n_match and alpha_match)
    return {
        "test_id": test.test_id,
        "standard_error_from_ci": _round6(se),
        "z_from_effect_and_ci": _round6(z_observed) if math.isfinite(z_observed) else None,
        "p_recomputed": _round6(p_recomputed),
        "p_gap": _round6(p_gap),
        "p_consistent": bool(p_ok),
        "power_recomputed": _round6(power_recomputed),
        "power_gap": _round6(power_gap),
        "power_consistent": bool(power_ok),
        "required_n_recomputed": int(required_recomputed),
        "required_n_gap": int(required_gap),
        "required_n_consistent": bool(required_ok),
        "ci_contains_point_estimate": ci_contains_point,
        "ci_width_positive": ci_width_positive,
        "sample_size_match": n_match,
        "alpha_match": alpha_match,
        "overall": overall,
        "note": ("区间/效应量/概率/功效/样本量在容差内自洽"
                 if overall else "存在未在容差内的数值冲突，已逐项记录"),
    }


# ---------------------------------------------------------------------------
# 6. 三原因数值证据判定
# ---------------------------------------------------------------------------


def method_sensitivity_flags(method: MethodProfile, power: PowerAssessment,
                             thresholds: Thresholds) -> dict[str, Any]:
    """把方法灵敏度画像转成可核对的布尔标志与数值依据。"""
    resolution_ratio = (float(method.assay_resolution_effect)
                        / float(power.sesoi)) if power.sesoi > 0.0 else math.inf
    low_control = bool(method.positive_control_detection_rate
                       < thresholds.min_positive_control_rate)
    low_reliability = bool(method.reliability < thresholds.min_reliability)
    low_coverage = bool(method.dynamic_range_coverage
                        < thresholds.min_dynamic_range_coverage)
    poor_resolution = bool(resolution_ratio > thresholds.max_assay_resolution_ratio)
    flags: list[str] = []
    basis: list[str] = []
    if low_control:
        flags.append("positive_control_below_threshold")
        basis.append(
            f"阳性对照检出率 {method.positive_control_detection_rate:.6g}"
            f" < 阈值 {thresholds.min_positive_control_rate:.6g}")
    if low_reliability:
        flags.append("reliability_below_threshold")
        basis.append(
            f"信度 {method.reliability:.6g}"
            f" < 阈值 {thresholds.min_reliability:.6g}")
    if low_coverage:
        flags.append("dynamic_range_below_threshold")
        basis.append(
            f"动态范围覆盖 {method.dynamic_range_coverage:.6g}"
            f" < 阈值 {thresholds.min_dynamic_range_coverage:.6g}")
    if poor_resolution:
        flags.append("assay_resolution_above_threshold")
        basis.append(
            f"分辨力效应 {method.assay_resolution_effect:.6g}"
            f" / 关注效应 {power.sesoi:.6g} = {resolution_ratio:.6g}"
            f" > 阈值 {thresholds.max_assay_resolution_ratio:.6g}")
    return {
        "supported": bool(flags),
        "flags": flags,
        "numeric_basis": basis,
        "metrics": {
            "positive_control_detection_rate":
                _round6(method.positive_control_detection_rate),
            "reliability": _round6(method.reliability),
            "dynamic_range_coverage": _round6(method.dynamic_range_coverage),
            "assay_resolution_effect": _round6(method.assay_resolution_effect),
            "resolution_ratio": _round6(resolution_ratio),
            "low_control": low_control,
            "low_reliability": low_reliability,
            "low_coverage": low_coverage,
            "poor_resolution": poor_resolution,
        },
    }


def assess_low_power(test: HypothesisTest, power: PowerAssessment,
                     consistency: Mapping[str, Any],
                     thresholds: Thresholds) -> CauseEvidence:
    """判定「统计功效不足」是否有数值依据。"""
    power_low = bool(power.power < thresholds.target_power
                     - thresholds.power_tolerance)
    n_short = bool(power.observed_n_per_group < power.required_n_per_group)
    includes_null = bool(test.ci_low <= 0.0 <= test.ci_high)
    includes_sesoi = bool(test.ci_high >= power.sesoi
                          - thresholds.ci_exclusion_margin)
    basis = [
        f"功效 {power.power:.6g} 与目标 {thresholds.target_power:.6g}"
        f"（容差 {thresholds.power_tolerance:.6g}）",
        f"实际每组样本量 {power.observed_n_per_group}"
        f" 与所需每组样本量 {power.required_n_per_group}",
        f"区间 [{test.ci_low:.6g}, {test.ci_high:.6g}] 覆盖零={includes_null}"
        f" 且覆盖关注效应={includes_sesoi}",
    ]
    supported = bool((power_low or n_short) and includes_null
                     and includes_sesoi and consistency.get("overall", False))
    return CauseEvidence(
        cause_id=CAUSE_LOW_POWER,
        cause_label=CAUSE_LABELS[CAUSE_LOW_POWER],
        supported=supported,
        numeric_basis=basis,
        metrics={
            "power": _round6(power.power),
            "target_power": _round6(thresholds.target_power),
            "observed_n": int(power.observed_n_per_group),
            "required_n": int(power.required_n_per_group),
            "power_low": power_low,
            "n_short": n_short,
            "ci_includes_null": includes_null,
            "ci_includes_sesoi": includes_sesoi,
        },
        evidence_refs=[
            f"070:{test.test_id}:p_value_effect_ci_n",
            f"030:{test.test_id}:power_required_n_observed_n_sesoi",
        ],
        boundary_note=("当功效低于目标且区间同时覆盖零与关注效应时，"
                       "不能据当前读数在无效应与有实际意义效应之间作区分。"),
    )


def assess_method_insensitive(test: HypothesisTest, power: PowerAssessment,
                              method: MethodProfile,
                              thresholds: Thresholds) -> CauseEvidence:
    """判定「方法不灵敏」是否有数值依据，依据来自方法画像而非主观印象。"""
    flags = method_sensitivity_flags(method, power, thresholds)
    return CauseEvidence(
        cause_id=CAUSE_METHOD,
        cause_label=CAUSE_LABELS[CAUSE_METHOD],
        supported=bool(flags["supported"]),
        numeric_basis=list(flags["numeric_basis"]),
        metrics=dict(flags["metrics"]),
        evidence_refs=[
            f"074_input:method_profiles:{test.test_id}:{method.method_name}",
            f"030:{test.test_id}:sesoi",
        ],
        boundary_note=("方法灵敏度指标未达标时，当前阴性读数只说明该测量链路"
                       "未检出信号，不直接构成假设层面的证据。"),
    )


def assess_hypothesis_not_supported(test: HypothesisTest,
                                    power: PowerAssessment,
                                    method: MethodProfile,
                                    low_power: CauseEvidence,
                                    method_cause: CauseEvidence,
                                    consistency: Mapping[str, Any],
                                    thresholds: Thresholds) -> CauseEvidence:
    """判定「假设本身错误」是否有数值依据，并施加两项门控。

    门控一：方法不灵敏成立时，阴性读数不可升级为假设层面的证据；
    门控二：功效不足成立时，无法排除 II 类错误，同样不得升级。
    """
    power_ok = bool(power.power >= thresholds.target_power
                    - thresholds.power_tolerance)
    n_ok = bool(power.observed_n_per_group >= power.required_n_per_group - 1)
    excludes_sesoi = bool(
        test.ci_high < power.sesoi - thresholds.ci_exclusion_margin
        and test.ci_low > -power.sesoi + thresholds.ci_exclusion_margin)
    small_effect = bool(abs(test.effect_size) <= thresholds.small_effect_bound)
    method_gate = not method_cause.supported
    power_gate = not low_power.supported
    basis = [
        f"功效 {power.power:.6g} >= 目标 {thresholds.target_power:.6g}"
        f"（容差 {thresholds.power_tolerance:.6g}）",
        f"实际每组样本量 {power.observed_n_per_group}"
        f" >= 所需 {power.required_n_per_group}",
        f"区间 [{test.ci_low:.6g}, {test.ci_high:.6g}] 排除"
        f" [-{power.sesoi:.6g}, {power.sesoi:.6g}] = {excludes_sesoi}",
        f"观测效应绝对值 {abs(test.effect_size):.6g}"
        f" <= 小效应界 {thresholds.small_effect_bound:.6g}",
        f"方法门控通过={method_gate}；功效门控通过={power_gate}",
    ]
    supported = bool(power_ok and n_ok and excludes_sesoi and small_effect
                     and method_gate and power_gate
                     and consistency.get("overall", False))
    return CauseEvidence(
        cause_id=CAUSE_HYPOTHESIS,
        cause_label=CAUSE_LABELS[CAUSE_HYPOTHESIS],
        supported=supported,
        numeric_basis=basis,
        metrics={
            "power": _round6(power.power),
            "observed_n": int(power.observed_n_per_group),
            "required_n": int(power.required_n_per_group),
            "ci_excludes_sesoi": excludes_sesoi,
            "small_effect": small_effect,
            "method_gate_passed": method_gate,
            "power_gate_passed": power_gate,
        },
        evidence_refs=[
            f"070:{test.test_id}:p_value_effect_ci_n",
            f"030:{test.test_id}:power_required_n_sesoi",
            f"074_input:method_profiles:{test.test_id}:{method.method_name}",
        ],
        boundary_note=("即便区间排除所关注效应，区间内的微小效应仍不能排除；"
                       "此处只能表述为「未获本数据支持」，不能表述为绝对否定。"),
    )


def assess_all_causes(test: HypothesisTest, power: PowerAssessment,
                      method: MethodProfile,
                      consistency: Mapping[str, Any],
                      thresholds: Thresholds) -> list[CauseEvidence]:
    """按固定顺序产出三条原因判定，并施加方法/功效门控。"""
    low = assess_low_power(test, power, consistency, thresholds)
    insens = assess_method_insensitive(test, power, method, thresholds)
    hypo = assess_hypothesis_not_supported(
        test, power, method, low, insens, consistency, thresholds)
    return [hypo, low, insens]


def verdict_for(causes: Sequence[CauseEvidence]) -> str:
    """由已成立原因决定解释档位，方法问题优先于功效问题。"""
    supported = {c.cause_id for c in causes if c.supported}
    if CAUSE_METHOD in supported:
        return VERDICT_METHOD_UNREADABLE
    if CAUSE_LOW_POWER in supported:
        return VERDICT_INDETERMINATE
    if CAUSE_HYPOTHESIS in supported:
        return VERDICT_EVIDENCE_LACKING
    return VERDICT_INDETERMINATE


# ---------------------------------------------------------------------------
# 7. 不粉饰审计：对待审表述逐条给出语言层面的降级理由
# ---------------------------------------------------------------------------


def _contains_any(text: str, phrases: Sequence[str]) -> list[str]:
    return [phrase for phrase in phrases if phrase in text]


def audit_statement(stmt: Mapping[str, Any], test: HypothesisTest,
                    causes: Sequence[CauseEvidence],
                    thresholds: Thresholds) -> StatementAudit:
    """识别把阴性写成阳性、绝对化否定与忽略方法局限的表述。"""
    statement_id = str(stmt.get("statement_id", "")).strip()
    test_id = str(stmt.get("test_id", "")).strip()
    text = str(stmt.get("text", ""))
    if not statement_id or not TEST_ID_PATTERN.match(statement_id):
        raise StatementAuditError(f"待审表述 id 非法：{statement_id!r}")
    if not text.strip():
        raise StatementAuditError(f"待审表述 {statement_id} 的正文为空")

    supported = {c.cause_id for c in causes if c.supported}
    positive = _contains_any(text, POSITIVE_SPIN_PHRASES)
    absolute = _contains_any(text, ABSOLUTE_NEGATIVE_PHRASES)
    certainty = _contains_any(text, CERTAINTY_PHRASES)
    negation = _contains_any(text, NEGATION_CUES)
    caveats = _contains_any(text, METHOD_CAVEAT_CUES)

    flags: list[str] = []
    reasons: list[str] = []
    if positive:
        flags.append("positive_spin_on_negative")
        reasons.append(
            f"双侧概率 {test.p_value:.6g} 不低于 alpha {test.alpha:.6g}，"
            f"却出现倾向性措辞：{'、'.join(positive)}")
    if absolute:
        flags.append("absolute_negative")
        reasons.append(
            f"区间 [{test.ci_low:.6g}, {test.ci_high:.6g}] 未穷尽全部效应，"
            f"绝对化措辞不成立：{'、'.join(absolute)}")
    if certainty:
        flags.append("overstated_certainty")
        reasons.append(f"确定性措辞超出检验可支持范围：{'、'.join(certainty)}")
    if CAUSE_METHOD in supported and negation and not caveats:
        flags.append("ignores_method_limitation")
        reasons.append(
            "方法灵敏度存在未达标指标，含否定含义但未交代方法局限")
    if CAUSE_HYPOTHESIS in supported and absolute:
        flags.append("overreads_small_effect")
        reasons.append(
            f"区间虽排除关注效应，但点估计 {test.effect_size:.6g} 附近的小效应"
            f"仍在区间内，不可作绝对否定")
    if CAUSE_LOW_POWER in supported and negation and not caveats:
        flags.append("ignores_power_limitation")
        reasons.append("功效低于目标，含否定含义但未交代功效局限")

    flags = sorted(set(flags))
    reasons = list(dict.fromkeys(reasons))
    high = {"positive_spin_on_negative", "absolute_negative",
            "ignores_method_limitation", "ignores_power_limitation"}
    if any(flag in high for flag in flags):
        severity = "high"
    elif flags:
        severity = "medium"
    else:
        severity = "none"
    if not reasons:
        reasons.append(
            f"表述未命中倾向性词表；检验概率 {test.p_value:.6g}"
            f" 与 alpha {test.alpha:.6g} 的关系未被夸大")
    return StatementAudit(
        statement_id=statement_id,
        test_id=test_id,
        text_sha256=sha256_text(text)[:16],
        flags=flags,
        severity=severity,
        grounded=not flags,
        reason="；".join(reasons),
        text=text,
    )


# ---------------------------------------------------------------------------
# 8. 中性解释文本：只陈述数值事实与证据边界，不写倾向性结论
# ---------------------------------------------------------------------------

NEUTRAL_CAUSE_TEXT = {
    CAUSE_HYPOTHESIS: (
        "在方法灵敏度指标达标、功效达到目标且区间排除所关注效应水平的前提下，"
        "「效应达到实际关注水平」这一命题未获本数据支持；区间内的微小效应"
        "仍不能被排除，故不采用绝对否定措辞。"
    ),
    CAUSE_LOW_POWER: (
        "当前功效低于目标水平且区间同时覆盖零与关注效应水平，本数据不足以"
        "在「无效应」与「有实际意义效应」之间作出区分；如需判定，应先补足样本量。"
    ),
    CAUSE_METHOD: (
        "方法灵敏度画像中至少一项指标未达方法学阈值，当前阴性读数只能说明"
        "该测量链路未检出信号，不足以支撑假设层面的判断。"
    ),
}


def render_neutral_wording(test: HypothesisTest, power: PowerAssessment,
                           causes: Sequence[CauseEvidence],
                           verdict: str) -> str:
    """用运行时读到的数值拼装中性解释文本。"""
    parts = [
        f"检验 {test.test_id} 采用 {test.test_type}，双侧概率为"
        f" {test.p_value:.6g}，alpha 为 {test.alpha:.6g}，"
        f"标准化效应量为 {test.effect_size:.6g}，区间为"
        f" [{test.ci_low:.6g}, {test.ci_high:.6g}]，每组样本量为"
        f" {test.n_per_group}。",
        f"功效分析给出功效 {power.power:.6g}，达到目标功效所需每组样本量为"
        f" {power.required_n_per_group}，所关注效应水平为 {power.sesoi:.6g}。"
        f"判定档位：{verdict}。",
    ]
    for cause in causes:
        if cause.supported:
            parts.append(NEUTRAL_CAUSE_TEXT[cause.cause_id])
    if not any(cause.supported for cause in causes):
        parts.append("三条候选原因均未达到数值证据阈值，需补充材料后再判断。")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 9. 哈希链与完整分析纯函数
# ---------------------------------------------------------------------------


def chain_hash(prev_hash: str, record: InterpretationRecord) -> str:
    return sha256_text(canonical_json({
        "prev_hash": str(prev_hash), "content": record.chain_content()}))


def recompute_chain(records: Sequence[InterpretationRecord],
                    genesis: str) -> dict[str, Any]:
    """从链头独立重算哈希链，返回是否逐条一致。"""
    prev = str(genesis)
    mismatches: list[str] = []
    for record in records:
        expected = chain_hash(prev, record)
        if expected != record.record_hash:
            mismatches.append(record.test_id + ":record_hash")
        if record.prev_hash != prev:
            mismatches.append(record.test_id + ":prev_hash")
        prev = record.record_hash
    return {
        "ok": not mismatches,
        "mismatches": sorted(set(mismatches)),
        "genesis": str(genesis),
        "head": prev,
        "length": len(records),
    }


def _index_by_id(items: Sequence[Any], label: str) -> dict[str, Any]:
    index: dict[str, Any] = {}
    for item in items:
        key = getattr(item, "test_id")
        if key in index:
            raise NegativeInputError(f"{label} 的 test_id 重复：{key}")
        index[key] = item
    return index


def build_analysis(payload: Mapping[str, Any], *,
                   config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """完整阴性解释纯函数：校验 -> 复算 -> 三原因 -> 表述审计 -> 哈希链。

    无文件 IO、无网络、无外部状态；同一输入两次调用产出完全一致，因此既能
    被 run() 使用，也能被自测与独立重算直接调用。
    """
    if not isinstance(payload, Mapping):
        raise NegativeInputError("074_input 顶层必须是对象")
    required = ("thresholds", "hypothesis_tests", "power_analyses",
                "method_profiles", "proposed_statements")
    for key in required:
        if key not in payload:
            raise NegativeInputError(f"074_input 缺字段 {key!r}")

    thresholds = Thresholds.from_mapping(payload["thresholds"])
    if config:
        merged = thresholds.to_dict()
        for key in DEFAULT_THRESHOLDS:
            if key in config:
                merged[key] = config[key]
        thresholds = Thresholds.from_mapping(merged)
    thresholds.validate()

    def _list_of_objects(key: str) -> list[Mapping[str, Any]]:
        raw = payload[key]
        if not isinstance(raw, list) or not raw:
            raise NegativeInputError(f"{key} 必须是非空列表")
        out: list[Mapping[str, Any]] = []
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise NegativeInputError(f"{key} 第 {index + 1} 条不是对象")
            out.append(item)
        return out

    tests = [HypothesisTest.from_dict(x) for x in _list_of_objects("hypothesis_tests")]
    powers = [PowerAssessment.from_dict(x) for x in _list_of_objects("power_analyses")]
    methods = [MethodProfile.from_dict(x) for x in _list_of_objects("method_profiles")]
    for index, test in enumerate(tests):
        test.validate(index=index)
    for index, power in enumerate(powers):
        power.validate(index=index)
    for index, method in enumerate(methods):
        method.validate(index=index)

    test_index = _index_by_id(tests, "hypothesis_tests")
    power_index = _index_by_id(powers, "power_analyses")
    method_index = _index_by_id(methods, "method_profiles")
    if set(test_index) != set(power_index) or set(test_index) != set(method_index):
        raise NegativeInputError(
            "hypothesis_tests / power_analyses / method_profiles 的 test_id 集合不一致")

    statements = _list_of_objects("proposed_statements")
    seen_statement_ids: set[str] = set()
    for index, stmt in enumerate(statements):
        sid = str(stmt.get("statement_id", "")).strip()
        if not sid or sid in seen_statement_ids:
            raise StatementAuditError(f"待审表述 id 为空或重复：{sid!r}")
        if str(stmt.get("test_id", "")).strip() not in test_index:
            raise StatementAuditError(
                f"待审表述 {sid} 指向不存在的检验 {stmt.get('test_id')!r}")
        if not str(stmt.get("text", "")).strip():
            raise StatementAuditError(f"待审表述 {sid} 正文为空")
        seen_statement_ids.add(sid)

    analysis_id = str(payload.get("analysis_id", ""))
    timestamp = str(payload.get("analysis_timestamp", ""))
    if timestamp and not ISO_DATETIME_PATTERN.match(timestamp):
        raise NegativeInputError("analysis_timestamp 非 ISO 8601 格式")
    genesis = sha256_obj({
        "step": STEP_NUM,
        "analysis_id": analysis_id,
        "timestamp": timestamp,
        "thresholds": thresholds.to_dict(),
        "policy": "numeric_evidence_only;single_negative_never_promoted",
    })
    if not is_sha256_hex(genesis):
        raise ProvenanceError("分析链头指纹非法")

    records: list[InterpretationRecord] = []
    prev = genesis
    cause_counts = {cause_id: 0 for cause_id in CAUSE_IDS}
    verdict_counts: dict[str, int] = {}
    audit_total = 0
    audit_flagged = 0
    for test_id in sorted(test_index):
        test = test_index[test_id]
        power = power_index[test_id]
        method = method_index[test_id]
        consistency = build_consistency(test, power, thresholds)
        causes = assess_all_causes(test, power, method, consistency, thresholds)
        verdict = verdict_for(causes)
        scoped = [s for s in statements if str(s.get("test_id")) == test_id]
        audits = [audit_statement(s, test, causes, thresholds) for s in scoped]
        for audit in audits:
            audit.validate(index=0)
            audit_total += 1
            if audit.flags:
                audit_flagged += 1
        supported_ids = [c.cause_id for c in causes if c.supported]
        if len(supported_ids) < thresholds.min_supported_causes:
            raise CauseEvidenceError(
                f"检验 {test_id} 没有任何候选原因达到数值证据阈值，"
                f"拒绝无依据地撰写阴性解释")
        for cause in causes:
            if not cause.is_well_formed():
                raise CauseEvidenceError(
                    f"检验 {test_id} 的原因 {cause.cause_id} 证据结构不完整")
            if cause.supported:
                cause_counts[cause.cause_id] += 1
        verdict_counts[verdict] = verdict_counts.get(verdict, 0) + 1
        record = InterpretationRecord(
            test_id=test_id,
            hypothesis=test.to_dict(),
            power=power.to_dict(),
            method=method.to_dict(),
            consistency=consistency,
            causes=[c.to_dict() for c in causes],
            statement_audits=[a.to_dict() for a in audits],
            neutral_wording=render_neutral_wording(test, power, causes, verdict),
            verdict_class=verdict,
            supported_cause_ids=supported_ids,
            prev_hash=prev,
        )
        record.record_hash = chain_hash(prev, record)
        prev = record.record_hash
        records.append(record)

    chain = recompute_chain(records, genesis)
    if not chain["ok"]:
        raise ProvenanceError(f"逐检验记录哈希链不一致：{chain['mismatches']}")

    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "analysis_id": analysis_id,
        "analysis_timestamp": timestamp,
        "thresholds": thresholds.to_dict(),
        "synthetic": bool(payload.get("synthetic", False)),
        "notice": str(payload.get("notice", "")),
        "genesis": genesis,
        "hash_chain": chain,
        "records": [r.to_dict() for r in records],
        "summary": {
            "test_total": len(records),
            "cause_counts": cause_counts,
            "distinct_supported_causes": sum(1 for v in cause_counts.values() if v > 0),
            "verdict_counts": verdict_counts,
            "statement_total": audit_total,
            "statement_flagged": audit_flagged,
            "all_negative": all(
                HypothesisTest.from_dict(r.hypothesis).is_negative
                for r in records),
        },
        "methodology": (
            "判定口径：先由区间反推标准误并复算双侧概率与功效，"
            "再对三条候选原因分别给出数值依据；方法不灵敏或功效不足成立时，"
            "禁止把阴性读数升级为假设层面的证据；所有概率值低于 alpha 的"
            "检验保持阴性归类，不改写为阳性或倾向性表述。"),
    }


# ---------------------------------------------------------------------------
# 10. 输入装载与可选上游交叉引用
# ---------------------------------------------------------------------------


def effective_config(ctx: Any, thresholds: Mapping[str, Any]) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config: dict[str, Any] = dict(DEFAULT_THRESHOLDS)
    for key in DEFAULT_THRESHOLDS:
        if key in thresholds:
            config[key] = thresholds[key]
    override_keys = {
        "alpha": "negative_alpha",
        "target_power": "negative_target_power",
        "sesoi_default": "negative_sesoi_default",
        "small_effect_bound": "negative_small_effect_bound",
        "power_tolerance": "negative_power_tolerance",
        "consistency_tolerance": "negative_consistency_tolerance",
        "min_positive_control_rate": "negative_min_positive_control_rate",
        "min_reliability": "negative_min_reliability",
        "min_dynamic_range_coverage": "negative_min_dynamic_range_coverage",
        "max_assay_resolution_ratio": "negative_max_assay_resolution_ratio",
        "min_supported_causes": "negative_min_supported_causes",
    }
    for target, source in override_keys.items():
        value = ctx.config_value(source, None)
        if value is not None:
            config[target] = value
    return config


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 074_input.json；缺输入由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise NegativeInputError("074_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise NegativeInputError("selftest 模式输入必须标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise NegativeInputError("selftest 模式输入的 notice 与规定文本不一致")
    thresholds = payload.get("thresholds", {})
    if not isinstance(thresholds, Mapping):
        raise NegativeInputError("thresholds 必须是对象")
    return dict(payload), effective_config(ctx, thresholds)


def collect_cross_references(ctx: Any,
                             payload: Mapping[str, Any]) -> dict[str, Any]:
    """对可选上游做交叉引用记录：可用则纳入血缘，缺失如实标注。"""
    raw_targets = payload.get("upstream_cross_references",
                              list(DEFAULT_UPSTREAM_TARGETS))
    if not isinstance(raw_targets, list):
        raw_targets = list(DEFAULT_UPSTREAM_TARGETS)
    targets = [int(x) for x in raw_targets]
    records: list[dict[str, Any]] = []
    for num in targets:
        if num >= STEP_NUM or num < 1:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "future_or_self_step_cannot_be_upstream",
                "path": "", "sha256": "", "content_kind": "",
            })
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "upstream_artifact_missing",
                "path": "", "sha256": "", "content_kind": "",
            })
            continue
        origin = next((o for o in ctx.data_origins
                       if o.get("name") == f"upstream_{num:03d}"), None)
        content_kind = ""
        try:
            if view.path.is_dir():
                content_kind = "directory"
            elif str(view.path).endswith(".json"):
                view.json()
                content_kind = "json"
            else:
                view.text()
                content_kind = "text"
        except Exception as exc:  # noqa: BLE001
            content_kind = "unreadable:" + type(exc).__name__
        records.append({
            "step": num,
            "available": True,
            "referenced": content_kind.startswith("unreadable") is False,
            "reason": "upstream_artifact_present",
            "path": str(view.path).replace("\\", "/"),
            "sha256": str(origin.get("sha256", "")) if origin else "",
            "content_kind": content_kind,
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
        "note": "上游缺失不作失败；未来步骤不可作为上游，如实记录不可用状态",
    }


# ---------------------------------------------------------------------------
# 11. 多格式产物渲染
# ---------------------------------------------------------------------------

EVIDENCE_CSV_FIELDS = (
    "test_id", "cause_id", "cause_label", "supported", "numeric_basis",
    "metrics", "evidence_refs", "boundary_note",
)

AUDIT_META_TYPES = ("analysis_genesis", "statement_audit", "analysis_head")


def render_structured_payload(analysis: Mapping[str, Any],
                              cross_refs: Mapping[str, Any],
                              ctx: Any) -> dict[str, Any]:
    """结构化 JSON 主数据产物，字段完整、可由标准库解析回读。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact": spec.artifact_rel,
        "analysis_id": analysis["analysis_id"],
        "analysis_timestamp": analysis["analysis_timestamp"],
        "methodology": analysis["methodology"],
        "thresholds": dict(analysis["thresholds"]),
        "synthetic": bool(analysis["synthetic"]),
        "notice": analysis["notice"],
        "data_origin": "SYNTHETIC_SELFTEST" if analysis["synthetic"]
                       else "RESEARCHER_INPUT",
        "genesis": analysis["genesis"],
        "hash_chain": dict(analysis["hash_chain"]),
        "records": [dict(r) for r in analysis["records"]],
        "summary": dict(analysis["summary"]),
        "upstream_cross_references": dict(cross_refs),
        "data_origins": list(ctx.data_origins),
        "verification_files": [ARTIFACT_SELFTEST, ARTIFACT_VERIFICATION],
    }


def render_evidence_rows(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """逐检验逐原因明细 CSV 行；supported 以 0/1 写出，便于读回。"""
    rows: list[dict[str, Any]] = []
    for record in analysis["records"]:
        for cause in record["causes"]:
            rows.append({
                "test_id": record["test_id"],
                "cause_id": cause["cause_id"],
                "cause_label": cause["cause_label"],
                "supported": int(bool(cause["supported"])),
                "numeric_basis": "；".join(cause["numeric_basis"]),
                "metrics": canonical_json(cause["metrics"]),
                "evidence_refs": "；".join(cause["evidence_refs"]),
                "boundary_note": cause["boundary_note"],
            })
    return rows


def render_audit_jsonl(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """表述审计 JSONL：链头元数据 + 逐条审计 + 链尾汇总。"""
    records: list[dict[str, Any]] = [{
        "record_type": AUDIT_META_TYPES[0],
        "genesis": analysis["genesis"],
        "thresholds": dict(analysis["thresholds"]),
    }]
    for record in analysis["records"]:
        for audit in record["statement_audits"]:
            records.append({
                "record_type": AUDIT_META_TYPES[1],
                "test_id": record["test_id"],
                **dict(audit),
            })
    records.append({
        "record_type": AUDIT_META_TYPES[2],
        "statement_total": analysis["summary"]["statement_total"],
        "statement_flagged": analysis["summary"]["statement_flagged"],
        "chain_ok": bool(analysis["hash_chain"]["ok"]),
        "head": analysis["hash_chain"]["head"],
    })
    return records


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(analysis: Mapping[str, Any],
                                cross_refs: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录：复算、门控、表述审计、哈希链与自测汇总。"""
    checks: list[dict[str, Any]] = []
    for record in analysis["records"]:
        checks.append({
            "test_id": record["test_id"],
            "consistency_overall": bool(record["consistency"]["overall"]),
            "supported_cause_ids": list(record["supported_cause_ids"]),
            "verdict_class": record["verdict_class"],
            "audits": len(record["statement_audits"]),
            "flagged_audits": sum(1 for a in record["statement_audits"]
                                  if a["flags"]),
        })
    return {
        "step": STEP_NUM,
        "analysis_id": analysis["analysis_id"],
        "hash_chain": dict(analysis["hash_chain"]),
        "summary": dict(analysis["summary"]),
        "per_test_recomputation": checks,
        "upstream_cross_references": dict(cross_refs),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
        },
        "statement": "所有核验项均基于真实计算与产物内容，缺一即判不合格",
    }


def _consistency_table(analysis: Mapping[str, Any]) -> str:
    rows: list[list[Any]] = []
    for record in analysis["records"]:
        c = record["consistency"]
        rows.append([
            record["test_id"],
            c["p_recomputed"], c["p_gap"],
            "是" if c["p_consistent"] else "否",
            c["power_recomputed"], c["power_gap"],
            "是" if c["power_consistent"] else "否",
            c["required_n_recomputed"],
            "是" if c["required_n_consistent"] else "否",
            "是" if c["overall"] else "否",
        ])
    return io.markdown_table(
        ["检验", "回算概率", "概率差", "一致", "回算功效", "功效差",
         "一致", "所需每组样本量", "一致", "整体一致"], rows)


def _cause_table(analysis: Mapping[str, Any]) -> str:
    rows: list[list[Any]] = []
    for record in analysis["records"]:
        for cause in record["causes"]:
            rows.append([
                record["test_id"], cause["cause_id"],
                "有" if cause["supported"] else "无",
                "；".join(cause["numeric_basis"]) or "—",
                "；".join(cause["evidence_refs"]) or "—",
            ])
    return io.markdown_table(
        ["检验", "原因编号", "有数值依据", "数值依据", "证据引用"], rows)


def _audit_table(analysis: Mapping[str, Any]) -> str:
    rows: list[list[Any]] = []
    for record in analysis["records"]:
        for audit in record["statement_audits"]:
            rows.append([
                audit["statement_id"], record["test_id"],
                audit["severity"],
                "、".join(audit["flags"]) or "无",
                audit["reason"],
                "是" if audit["grounded"] else "否",
            ])
    if not rows:
        rows = [["—", "—", "—", "—", "无待审表述", "—"]]
    return io.markdown_table(
        ["表述", "检验", "风险等级", "风险标记", "降级理由", "可原样采用"], rows)


def render_report_md(analysis: Mapping[str, Any], cross_refs: Mapping[str, Any],
                     ctx: Any) -> str:
    """主产物 074_negative.md：口径成文、原因有据、表述不粉饰、血缘可查。"""
    spec = spec_of(STEP_NUM)
    thresholds = analysis["thresholds"]
    summary = analysis["summary"]
    origin = "SYNTHETIC_SELFTEST" if analysis["synthetic"] else "RESEARCHER_INPUT"
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 阴性结果原因解释",
        "",
        "> 本文由程序依据本次真实计算渲染；所有数值来自 074_input.json "
        "与内联数值内核，不手写研究结论，不把阴性改写为阳性。",
        "",
        "## 1. 规格与验收标准",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["主产物", spec.artifact_rel],
             ["验收标准", spec.acceptance], ["数据来源", origin],
             ["分析标识", analysis["analysis_id"]]],
        ),
        "## 2. 判定口径与阈值",
        "",
        analysis["methodology"],
        "",
        io.markdown_table(
            ["参数", "取值"],
            [[key, value] for key, value in sorted(thresholds.items())],
        ),
        "",
        "三类原因编号：" + "、".join(
            f"{cid}={CAUSE_LABELS[cid]}" for cid in CAUSE_IDS) + "。",
        "",
        "## 3. 内部一致性复算",
        "",
        "由区间半宽反推标准误并回算双侧概率；由关注效应与实际样本量回算功效"
        "与所需样本量。冲突逐项列出，不改写研究材料。",
        "",
        _consistency_table(analysis),
        "## 4. 三原因数值证据逐检验判定",
        "",
        "supported=有 表示该原因具备可复核的数值依据；未达阈值时一律记为无，"
        "不因文字上「讲得通」而置真。方法不灵敏或功效不足成立时，"
        "假设层面的解释被门控关闭。",
        "",
        _cause_table(analysis),
        "## 5. 不粉饰审计（表述降级）",
        "",
        "对待审表述只做语言层面的风险标记与降级理由，不替作者改写正文。",
        "",
        _audit_table(analysis),
        "## 6. 中性解释文本（区分证据不支持与表述过强）",
        "",
    ]
    for record in analysis["records"]:
        lines.append(f"### {record['test_id']} · 判定档位：{record['verdict_class']}")
        lines.append("")
        lines.append(record["neutral_wording"])
        lines.append("")
        lines.append("有数值依据的原因：" +
                     ("、".join(record["supported_cause_ids"]) or "无"))
        lines.append("")
    lines.extend([
        "## 7. 逐检验哈希链与可复核性",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["链头", analysis["genesis"]],
             ["链尾", analysis["hash_chain"]["head"]],
             ["链长", analysis["hash_chain"]["length"]],
             ["链校验", "一致" if analysis["hash_chain"]["ok"] else "不一致"]],
        ),
        "## 8. 可选上游交叉引用",
        "",
    ])
    ref_rows = [[r["step"], "是" if r["available"] else "否",
                 "是" if r["referenced"] else "否", r["reason"],
                 r["content_kind"] or "—"]
                for r in cross_refs["records"]]
    lines.append(io.markdown_table(
        ["步骤号", "产物可用", "纳入分析", "原因", "内容形态"], ref_rows))
    lines.append("")
    lines.append(cross_refs["note"])
    lines.extend([
        "",
        "## 9. 数据血缘与产物清单",
        "",
    ])
    origin_rows = [[o["name"], o["origin"], o["path"], o["sha256"][:16] + "…"]
                   for o in ctx.data_origins]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows if origin_rows else [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        f"- 检验数：{summary['test_total']}；"
        f"不同原因覆盖数：{summary['distinct_supported_causes']}。",
        f"- 原因覆盖：{canonical_json(summary['cause_counts'])}。",
        "",
        "## 10. 声明",
        "",
        "- 本解释只陈述数值事实与证据边界，不代替研究者撰写讨论章节。",
        "- 自检材料明确标注 SYNTHETIC，其产物不是科研证据。",
        "- 表述审计只标记语言风险，是否修改由作者与人工复核决定。",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测辅助
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": str(name), "passed": bool(passed),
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
# 13. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、数值内核、数据模型、三原因判定、门控、审计与渲染。

    所有测试材料都在本函数体内内联构造；数值内核用已知参考值验证；
    可正常解释与无依据拒绝两条分支均通过 build_analysis 真实执行。
    """
    cases: list[dict[str, Any]] = []

    # --- A. 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 74))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("cause_ids_three", len(CAUSE_IDS), 3))
    cases.append(_case("default_alpha_reference",
                       DEFAULT_THRESHOLDS["alpha"], 0.05))
    cases.append(_case("positive_lexicon_nonempty",
                       len(POSITIVE_SPIN_PHRASES) > 0, True))

    # --- B. 文本规范化、确定性序列化与哈希 ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 2, "a": 1}),
                       canonical_json({"a": 1, "b": 2})))
    cases.append(_case("canonical_json_compact",
                       canonical_json({"a": 1}), '{"a":1}'))
    cases.append(_case("sha256_abc_known", sha256_text("abc"),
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
                                      NegativeInputError), True))
    cases.append(_case("iso_datetime_parsed",
                       parse_iso_datetime("2026-11-16T09:00:00+00:00").year, 2026))
    cases.append(_case("iso_datetime_bad_raises",
                       _expect_raises(lambda: parse_iso_datetime("not-a-date"),
                                      NegativeInputError), True))
    cases.append(_case("clamp_high", clamp(5.0, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_low", clamp(-5.0, 0.0, 1.0), 0.0))
    cases.append(_case("finite_number_true", is_finite_number(1.5), True))
    cases.append(_case("finite_number_false", is_finite_number("x"), False))

    # --- C. 数值内核已知参考值 ---
    cases.append(_case("normal_cdf_196", _normal_cdf(1.96),
                       0.9750021048517795, tolerance=1e-9))
    cases.append(_case("normal_cdf_zero", _normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("normal_pdf_zero", _normal_pdf(0.0),
                       1.0 / math.sqrt(2.0 * math.pi), tolerance=1e-12))
    cases.append(_case("inverse_normal_975", _inverse_normal_cdf(0.975),
                       1.959963984540054, tolerance=1e-6))
    cases.append(_case("inverse_normal_roundtrip",
                       _normal_cdf(_inverse_normal_cdf(0.9)), 0.9,
                       tolerance=1e-6))
    cases.append(_case("two_sided_p_z196", _two_sided_p_from_z(1.96),
                       0.04999579029644087, tolerance=1e-9))
    cases.append(_case("z_p_roundtrip",
                       _two_sided_p_from_z(_z_from_two_sided_p(0.17)),
                       0.17, tolerance=1e-6))
    cases.append(_case("power_two_sample_known",
                       _power_two_sample(0.5, 20, 0.05), 0.352409,
                       tolerance=1e-5))
    cases.append(_case("power_monotone_in_n",
                       _power_two_sample(0.5, 200, 0.05)
                       > _power_two_sample(0.5, 20, 0.05), True))
    cases.append(_case("required_n_known",
                       _required_n_two_sample(0.5, 0.05, 0.8), 63))
    cases.append(_case("mde_known", _mde_two_sample(63, 0.05, 0.8),
                       0.499184, tolerance=1e-4))
    cases.append(_case("log_gamma_5", _log_gamma(5.0),
                       3.1780538303479458, tolerance=1e-6))
    cases.append(_case("student_t_sf_df1",
                       _student_t_sf(12.706204736432095, 1), 0.025,
                       tolerance=1e-4))
    cases.append(_case("student_t_sf_zero", _student_t_sf(0.0, 5), 0.5,
                       tolerance=1e-12))
    cases.append(_case("chi2_sf_df1", _chi2_sf_df1(3.841458820694124),
                       0.05, tolerance=1e-4))
    cases.append(_case("chi2_sf_zero", _chi2_sf_df1(0.0), 1.0,
                       tolerance=1e-12))
    cases.append(_case("regularized_beta_half",
                       _regularized_beta(1.0, 1.0, 0.25), 0.25,
                       tolerance=1e-9))
    cases.append(_case("se_from_ci_known",
                       _se_from_ci(-0.15, 0.85, 0.05), 0.255107,
                       tolerance=1e-5))
    cases.append(_case("inverse_normal_bad_raises",
                       _expect_raises(lambda: _inverse_normal_cdf(1.2),
                                      NumericConsistencyError), True))

    # --- D. 数据模型 JSON 往返一致 ---
    thr = Thresholds.from_mapping(DEFAULT_THRESHOLDS)
    cases.append(_case("thresholds_roundtrip",
                       Thresholds.from_dict(thr.to_dict()).to_dict(),
                       thr.to_dict()))
    sample_test = HypothesisTest("T1", "standardized_mean_difference",
                                 "paired_t", 0.7, 0.03, -0.123, 0.183, 200, 0.05)
    cases.append(_case("hypothesis_test_roundtrip",
                       HypothesisTest.from_dict(sample_test.to_dict()).to_dict(),
                       sample_test.to_dict()))
    cases.append(_case("hypothesis_is_negative", sample_test.is_negative, True))
    sample_power = PowerAssessment("T1", 0.998817, 63, 200, 0.5, 0.05)
    cases.append(_case("power_assessment_roundtrip",
                       PowerAssessment.from_dict(sample_power.to_dict()).to_dict(),
                       sample_power.to_dict()))
    sample_method = MethodProfile("T1", "instrument-A", 0.96, 0.91, 0.98, 0.1)
    cases.append(_case("method_profile_roundtrip",
                       MethodProfile.from_dict(sample_method.to_dict()).to_dict(),
                       sample_method.to_dict()))
    sample_cause = CauseEvidence(CAUSE_HYPOTHESIS, CAUSE_LABELS[CAUSE_HYPOTHESIS],
                                 True, ["依据一"], {"a": 1}, ["070:T1:x"], "边界说明")
    cases.append(_case("cause_evidence_roundtrip",
                       CauseEvidence.from_dict(sample_cause.to_dict()).to_dict(),
                       sample_cause.to_dict()))
    cases.append(_case("cause_wellformed_true", sample_cause.is_well_formed(), True))
    empty_cause = CauseEvidence(CAUSE_METHOD, CAUSE_LABELS[CAUSE_METHOD], True)
    cases.append(_case("cause_wellformed_false", empty_cause.is_well_formed(), False))
    sample_audit = StatementAudit("S1", "T1", "a" * 16,
                                  ["absolute_negative"], "high", False, "理由", "文本")
    cases.append(_case("statement_audit_roundtrip",
                       StatementAudit.from_dict(sample_audit.to_dict()).to_dict(),
                       sample_audit.to_dict()))
    sample_record = InterpretationRecord(
        "T1", sample_test.to_dict(), sample_power.to_dict(),
        sample_method.to_dict(), {"overall": True},
        [sample_cause.to_dict()], [sample_audit.to_dict()],
        "中性文本", VERDICT_EVIDENCE_LACKING, [CAUSE_HYPOTHESIS],
        prev_hash="b" * 64, record_hash="c" * 64)
    cases.append(_case("interpretation_record_roundtrip",
                       InterpretationRecord.from_dict(
                           sample_record.to_dict()).to_dict(),
                       sample_record.to_dict()))

    # --- E. 内联材料与完整分析两条分支 ---
    def _mk_test(tid: str, p: float, effect: float, ci: tuple[float, float],
                 n: int) -> dict[str, Any]:
        return {
            "test_id": tid, "source_step": 70,
            "metric": "standardized_mean_difference", "test_type": "paired_t",
            "p_value": p, "effect_size": effect,
            "ci_low": ci[0], "ci_high": ci[1],
            "n_per_group": n, "alpha": 0.05, "claim_direction": "positive",
        }

    def _mk_power(tid: str, power: float, n: int) -> dict[str, Any]:
        return {
            "test_id": tid, "source_step": 30, "power": power,
            "required_n_per_group": 63, "observed_n_per_group": n,
            "sesoi": 0.5, "alpha": 0.05, "approximation": "two_sample_normal",
        }

    def _mk_method(tid: str, pc: float, rel: float, cov: float,
                   res: float) -> dict[str, Any]:
        return {
            "test_id": tid, "method_name": "instrument-" + tid,
            "positive_control_detection_rate": pc, "reliability": rel,
            "dynamic_range_coverage": cov, "assay_resolution_effect": res,
            "resolution_unit": "standardized_effect",
        }

    def _payload() -> dict[str, Any]:
        return {
            "synthetic": True, "notice": SELFTEST_NOTICE, "step": 74,
            "analysis_id": "inline-selfcheck",
            "analysis_timestamp": "2026-11-16T09:00:00+00:00",
            "thresholds": dict(DEFAULT_THRESHOLDS),
            "hypothesis_tests": [
                _mk_test("T1", 0.70, 0.03, (-0.123, 0.183), 200),
                _mk_test("T2", 0.17, 0.35, (-0.15, 0.85), 20),
                _mk_test("T3", 0.61, 0.08, (-0.227, 0.387), 180),
                _mk_test("T4", 0.28, 0.30, (-0.244, 0.844), 25),
            ],
            "power_analyses": [
                _mk_power("T1", 0.998817, 200),
                _mk_power("T2", 0.352409, 20),
                _mk_power("T3", 0.997311, 180),
                _mk_power("T4", 0.423794, 25),
            ],
            "method_profiles": [
                _mk_method("T1", 0.96, 0.91, 0.98, 0.10),
                _mk_method("T2", 0.94, 0.89, 0.96, 0.12),
                _mk_method("T3", 0.55, 0.62, 0.70, 0.80),
                _mk_method("T4", 0.60, 0.65, 0.88, 0.18),
            ],
            "proposed_statements": [
                {"statement_id": "S1", "test_id": "T1", "text": "该干预完全无效。"},
                {"statement_id": "S2", "test_id": "T2", "text": "结果接近显著。"},
                {"statement_id": "S3", "test_id": "T3", "text": "差异不成立。"},
                {"statement_id": "S4", "test_id": "T4", "text": "本方法证明有效。"},
            ],
            "upstream_cross_references": [70, 30, 77],
        }

    analysis = build_analysis(_payload())
    by_test = {r["test_id"]: r for r in analysis["records"]}
    cases.append(_case("analysis_test_count", len(analysis["records"]), 4))
    cases.append(_case("analysis_all_negative", analysis["summary"]["all_negative"],
                       True))
    cases.append(_case("t1_supported_causes", by_test["T1"]["supported_cause_ids"],
                       [CAUSE_HYPOTHESIS]))
    cases.append(_case("t2_supported_causes", by_test["T2"]["supported_cause_ids"],
                       [CAUSE_LOW_POWER]))
    cases.append(_case("t3_supported_causes", by_test["T3"]["supported_cause_ids"],
                       [CAUSE_METHOD]))
    cases.append(_case("t4_supported_causes", by_test["T4"]["supported_cause_ids"],
                       [CAUSE_LOW_POWER, CAUSE_METHOD]))
    cases.append(_case("distinct_cause_coverage",
                       analysis["summary"]["distinct_supported_causes"], 3))
    cases.append(_case("chain_ok", analysis["hash_chain"]["ok"], True))
    cases.append(_case("genesis_hex", is_sha256_hex(analysis["genesis"]), True))
    records_again = [InterpretationRecord.from_dict(r) for r in analysis["records"]]
    cases.append(_case("chain_recompute_ok",
                       recompute_chain(records_again, analysis["genesis"])["ok"],
                       True))
    cases.append(_case("analysis_deterministic",
                       build_analysis(_payload())["summary"],
                       analysis["summary"]))
    cases.append(_case("consistency_t1_overall",
                       by_test["T1"]["consistency"]["overall"], True))
    cases.append(_case("consistency_t1_p_reference",
                       by_test["T1"]["consistency"]["p_recomputed"], 0.7007,
                       tolerance=0.01))
    cases.append(_case("consistency_t2_power_reference",
                       by_test["T2"]["consistency"]["power_recomputed"],
                       0.352409, tolerance=1e-5))
    cases.append(_case("consistency_required_n_reference",
                       by_test["T1"]["consistency"]["required_n_recomputed"], 63))
    hypo_t1 = next(c for c in by_test["T1"]["causes"]
                   if c["cause_id"] == CAUSE_HYPOTHESIS)
    cases.append(_case("t1_ci_excludes_sesoi",
                       hypo_t1["metrics"]["ci_excludes_sesoi"], True))
    low_t2 = next(c for c in by_test["T2"]["causes"]
                  if c["cause_id"] == CAUSE_LOW_POWER)
    cases.append(_case("t2_power_low", low_t2["metrics"]["power_low"], True))
    method_t3 = next(c for c in by_test["T3"]["causes"]
                     if c["cause_id"] == CAUSE_METHOD)
    cases.append(_case("t3_method_flags_four",
                       sum(int(method_t3["metrics"][key]) for key in (
                           "low_control", "low_reliability",
                           "low_coverage", "poor_resolution")), 4))
    hypo_t3 = next(c for c in by_test["T3"]["causes"]
                   if c["cause_id"] == CAUSE_HYPOTHESIS)
    cases.append(_case("t3_hypothesis_gated_off", hypo_t3["supported"], False))
    cases.append(_case("verdict_t1", by_test["T1"]["verdict_class"],
                       VERDICT_EVIDENCE_LACKING))
    cases.append(_case("verdict_t2", by_test["T2"]["verdict_class"],
                       VERDICT_INDETERMINATE))
    cases.append(_case("verdict_t3", by_test["T3"]["verdict_class"],
                       VERDICT_METHOD_UNREADABLE))
    audits = {a["statement_id"]: a for r in analysis["records"]
              for a in r["statement_audits"]}
    cases.append(_case("audit_s1_high", audits["S1"]["severity"], "high"))
    cases.append(_case("audit_s2_positive_flag",
                       "positive_spin_on_negative" in audits["S2"]["flags"], True))
    cases.append(_case("audit_s3_ignores_method",
                       "ignores_method_limitation" in audits["S3"]["flags"], True))
    cases.append(_case("audit_s4_certainty",
                       "overstated_certainty" in audits["S4"]["flags"], True))
    cases.append(_case("neutral_no_positive_spin",
                       all(not _contains_any(r["neutral_wording"],
                                             POSITIVE_SPIN_PHRASES)
                           for r in analysis["records"]), True))
    cases.append(_case("neutral_has_numbers",
                       "0.7" in by_test["T1"]["neutral_wording"], True))

    # --- F. 异常分支与门控拒绝 ---
    bad_payload = _payload()
    bad_payload["hypothesis_tests"][0]["p_value"] = -0.1
    cases.append(_case("bad_p_value_rejected",
                       _expect_raises(lambda: build_analysis(bad_payload),
                                      NegativeInputError), True))
    dup_payload = _payload()
    dup_payload["hypothesis_tests"][1]["test_id"] = "T1"
    cases.append(_case("duplicate_test_id_rejected",
                       _expect_raises(lambda: build_analysis(dup_payload),
                                      NegativeInputError), True))
    missing_payload = _payload()
    del missing_payload["power_analyses"]
    cases.append(_case("missing_field_rejected",
                       _expect_raises(lambda: build_analysis(missing_payload),
                                      NegativeInputError), True))
    no_cause = _payload()
    no_cause["hypothesis_tests"] = [
        _mk_test("T1", 0.70, 0.45, (-0.5, 1.4), 200)]
    no_cause["power_analyses"] = [_mk_power("T1", 0.998817, 200)]
    no_cause["method_profiles"] = [_mk_method("T1", 0.96, 0.91, 0.98, 0.10)]
    no_cause["proposed_statements"] = [
        {"statement_id": "S0", "test_id": "T1", "text": "需补充信息后再判断。"}]
    cases.append(_case("no_evidence_refused",
                       _expect_raises(lambda: build_analysis(no_cause),
                                      CauseEvidenceError), True))
    caveat_text = "受限于方法灵敏度，未观察到差异。"
    caveat_stmt = {"statement_id": "S9", "test_id": "T3", "text": caveat_text}
    caveat_audit = audit_statement(caveat_stmt,
                                   HypothesisTest.from_dict(
                                       by_test["T3"]["hypothesis"]),
                                   [CauseEvidence.from_dict(c)
                                    for c in by_test["T3"]["causes"]], thr)
    cases.append(_case("caveat_suppresses_ignores_flag",
                       "ignores_method_limitation" not in caveat_audit.flags,
                       True))

    # --- G. 渲染、输入装载与上游交叉引用（内联替身，不触碰外部文件） ---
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
            return _payload()

    inline_ctx = _InlineCtx()
    loaded_payload, loaded_cfg = load_input(inline_ctx)
    cases.append(_case("load_input_synthetic_checked",
                       loaded_payload["synthetic"], True))
    cases.append(_case("load_input_config_alpha", loaded_cfg["alpha"], 0.05))
    refs = collect_cross_references(inline_ctx, loaded_payload)
    cases.append(_case("crossref_targets_recorded", len(refs["records"]), 3))
    cases.append(_case("crossref_future_skipped", refs["future_steps_skipped"],
                       [77]))
    cases.append(_case("crossref_missing_not_failure",
                       all("reason" in r for r in refs["records"]), True))
    cases.append(_case("crossref_available_zero", refs["available"], 0))
    structured = render_structured_payload(analysis, refs, inline_ctx)
    cases.append(_case("structured_has_records", len(structured["records"]), 4))
    cases.append(_case("structured_has_origin",
                       structured["data_origin"], "SYNTHETIC_SELFTEST"))
    evidence_rows = render_evidence_rows(analysis)
    cases.append(_case("evidence_rows_count", len(evidence_rows), 12))
    audit_records = render_audit_jsonl(analysis)
    cases.append(_case("audit_jsonl_first", audit_records[0]["record_type"],
                       AUDIT_META_TYPES[0]))
    cases.append(_case("audit_jsonl_last", audit_records[-1]["record_type"],
                       AUDIT_META_TYPES[2]))
    cases.append(_case("audit_jsonl_body_count",
                       sum(1 for r in audit_records
                           if r["record_type"] == AUDIT_META_TYPES[1]), 4))
    report = render_report_md(analysis, refs, inline_ctx)
    cases.append(_case("report_has_consistency_section",
                       "内部一致性复算" in report, True))
    cases.append(_case("report_has_cause_section", "三原因数值证据" in report, True))
    cases.append(_case("report_has_no_whitewash_section",
                       "不粉饰审计" in report, True))
    cases.append(_case("report_declares_origin",
                       "SYNTHETIC_SELFTEST" in report, True))
    cases.append(_case("report_states_all_test_ids",
                       all(tid in report for tid in ("T1", "T2", "T3", "T4")),
                       True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(cases)["total"], len(cases)))
    ver = render_verification_payload(analysis, refs, cases)
    cases.append(_case("verification_per_test_count",
                       len(ver["per_test_recomputation"]), 4))

    # CSV / JSONL 内存往返（不写外部文件）
    import csv as _csv
    from io import StringIO as _StringIO

    buffer = _StringIO()
    writer = _csv.DictWriter(buffer, fieldnames=EVIDENCE_CSV_FIELDS,
                             lineterminator="\n")
    writer.writeheader()
    for row in evidence_rows:
        writer.writerow(row)
    buffer.seek(0)
    parsed_rows = list(_csv.DictReader(buffer))
    cases.append(_case("csv_roundtrip_rows", len(parsed_rows),
                       len(evidence_rows)))
    cases.append(_case("csv_roundtrip_header",
                       tuple(parsed_rows[0].keys()), EVIDENCE_CSV_FIELDS))
    jsonl_text = "\n".join(canonical_json(r) for r in audit_records)
    reparsed = [json.loads(line) for line in jsonl_text.splitlines()]
    cases.append(_case("jsonl_roundtrip_count", len(reparsed),
                       len(audit_records)))
    cases.append(_case("jsonl_roundtrip_head",
                       reparsed[-1]["record_type"], AUDIT_META_TYPES[2]))

    return cases


# ---------------------------------------------------------------------------
# 14. 步骤类：装载 -> 真实计算 -> 写产物 -> 基于产物的验收断言
# ---------------------------------------------------------------------------


class Step074(Step):
    """074 negative_result_interpretation：阴性结果三原因数值证据解释。"""

    SPEC_NUM = 74  # 与 steps_data.py 的 num=74 对应（审计按字面量校验）
    requires_human = False
    description = ("装载 070 型检验与 030 型功效评估，复算内部一致性，"
                   "逐条判定假设/功效/方法三类原因的数值依据，审计表述不粉饰，"
                   "写出中性解释并逐检验哈希链留痕")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.analysis: dict[str, Any] = {}
        self.cross_refs: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.thresholds: Thresholds = Thresholds.from_mapping(DEFAULT_THRESHOLDS)

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.analysis = build_analysis(self.payload, config=self.config)
        self.cross_refs = collect_cross_references(self.ctx, self.payload)
        self.cases = self_test()
        self.thresholds = Thresholds.from_mapping(self.analysis["thresholds"])

    def _write(self) -> list[Any]:
        store = self.store
        written: list[Any] = []
        written.append(store.write_text(
            ARTIFACT_MAIN, render_report_md(self.analysis, self.cross_refs,
                                            self.ctx)))
        written.append(store.write_json(
            ARTIFACT_STRUCTURED,
            render_structured_payload(self.analysis, self.cross_refs, self.ctx)))
        written.append(store.write_csv(
            ARTIFACT_EVIDENCE_CSV, render_evidence_rows(self.analysis),
            fieldnames=EVIDENCE_CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_AUDIT_JSONL, render_audit_jsonl(self.analysis)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.cases)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.analysis, self.cross_refs,
                                        self.cases)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        written = self._write()
        summary = self.analysis["summary"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "test_total": summary["test_total"],
                "cause_counts": summary["cause_counts"],
                "distinct_supported_causes": summary["distinct_supported_causes"],
                "verdict_counts": summary["verdict_counts"],
                "statement_total": summary["statement_total"],
                "statement_flagged": summary["statement_flagged"],
                "all_negative": summary["all_negative"],
                "chain_ok": self.analysis["hash_chain"]["ok"],
                "upstream_available": self.cross_refs["available"],
                "upstream_unavailable": self.cross_refs["unavailable"],
                "self_test_passed": sum(1 for c in self.cases if c["passed"]),
                "self_test_total": len(self.cases),
                "data_origin": "SYNTHETIC_SELFTEST"
                               if self.analysis["synthetic"] else "RESEARCHER_INPUT",
            },
            note=("三类原因的 supported 均由数值复算得出；方法不灵敏或功效不足"
                  "时关闭假设层面解释；待审表述逐条给出降级理由，不写倾向性结论"),
        )

    def _checks(self) -> list[Check]:
        """把 074 验收标准逐条转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        report = self.store.read_text(ARTIFACT_MAIN)
        structured = self.store.read_json(ARTIFACT_STRUCTURED)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        records: list[dict[str, Any]] = structured["records"]
        summary = structured["summary"]
        thresholds = Thresholds.from_mapping(structured["thresholds"])

        required_sections = ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.",
                             "## 6.", "## 7.", "## 8.", "## 9.", "## 10.")
        sections_ok = all(section in report for section in required_sections)
        checks.append(Check(
            "main_artifact_sections_complete",
            bool(sections_ok) and all(r["test_id"] in report for r in records),
            f"主产物含 {sum(1 for s in required_sections if s in report)}"
            f"/{len(required_sections)} 节且列出全部检验 ID",
            ARTIFACT_MAIN))

        required_keys = ("records", "summary", "methodology", "thresholds",
                         "genesis", "hash_chain", "upstream_cross_references",
                         "data_origins", "verification_files")
        checks.append(Check(
            "structured_schema_complete",
            all(key in structured for key in required_keys)
            and len(records) == summary["test_total"],
            f"结构化产物含 {sum(1 for k in required_keys if k in structured)}"
            f"/{len(required_keys)} 个必需字段，记录数 {len(records)}",
            ARTIFACT_STRUCTURED))

        negative_ok = bool(records) and all(
            float(r["hypothesis"]["p_value"])
            >= float(r["hypothesis"]["alpha"])
            and bool(r["verdict_class"]) for r in records)
        checks.append(Check(
            "all_tests_kept_negative",
            negative_ok and bool(summary["all_negative"]),
            f"{len(records)} 条检验的概率值均不低于各自 alpha，未改为阳性",
            ARTIFACT_STRUCTURED))

        per_test_ok = bool(records) and all(
            len(r["supported_cause_ids"]) >= thresholds.min_supported_causes
            for r in records)
        checks.append(Check(
            "at_least_one_cause_with_evidence_per_test",
            per_test_ok,
            f"每条检验至少 {thresholds.min_supported_causes} 类原因有数值依据；"
            f"不同原因覆盖 {summary['distinct_supported_causes']}/3 类",
            ARTIFACT_EVIDENCE_CSV))

        cause_set_ok = bool(records) and all(
            {c["cause_id"] for c in r["causes"]} == set(CAUSE_IDS)
            for r in records)
        checks.append(Check(
            "three_causes_fixed_per_record",
            cause_set_ok,
            f"每条记录均含三条固定原因编号 {list(CAUSE_IDS)}",
            ARTIFACT_EVIDENCE_CSV))

        basis_ok = bool(records) and all(
            CauseEvidence.from_dict(c).is_well_formed()
            for r in records for c in r["causes"])
        checks.append(Check(
            "supported_causes_have_numeric_basis",
            basis_ok,
            f"逐条检查 {sum(len(r['causes']) for r in records)} 条原因证据结构，"
            "supported=True 者均带数值依据与证据引用",
            ARTIFACT_EVIDENCE_CSV))

        recomputed_matches: list[str] = []
        for record in records:
            test = HypothesisTest.from_dict(record["hypothesis"])
            power = PowerAssessment.from_dict(record["power"])
            method = MethodProfile.from_dict(record["method"])
            consistency = build_consistency(test, power, thresholds)
            causes = assess_all_causes(test, power, method, consistency,
                                       thresholds)
            expected_ids = [c.cause_id for c in causes if c.supported]
            if expected_ids != list(record["supported_cause_ids"]):
                recomputed_matches.append(record["test_id"] + ":causes")
            if not nearly_equal(
                    consistency["p_recomputed"],
                    float(record["consistency"]["p_recomputed"]), 1e-6):
                recomputed_matches.append(record["test_id"] + ":p")
            if not nearly_equal(
                    consistency["power_recomputed"],
                    float(record["consistency"]["power_recomputed"]), 1e-6):
                recomputed_matches.append(record["test_id"] + ":power")
        checks.append(Check(
            "causes_and_metrics_recomputed_from_artifact",
            bool(records) and not recomputed_matches,
            f"从产物独立复算 {len(records)} 条检验的原因与数值，"
            f"不一致项：{','.join(recomputed_matches) or '无'}",
            ARTIFACT_STRUCTURED))

        gate_ok = bool(records) and all(
            (next(c for c in r["causes"] if c["cause_id"] == CAUSE_METHOD)["supported"]
             is False
             or CAUSE_HYPOTHESIS not in r["supported_cause_ids"])
            and (next(c for c in r["causes"]
                      if c["cause_id"] == CAUSE_LOW_POWER)["supported"] is False
                 or CAUSE_HYPOTHESIS not in r["supported_cause_ids"])
            for r in records)
        checks.append(Check(
            "method_and_power_gates_respected",
            gate_ok,
            "方法不灵敏或功效不足成立时，假设层面解释均被门控关闭",
            ARTIFACT_STRUCTURED))

        declared_ids = [str(s.get("statement_id", ""))
                        for s in self.payload.get("proposed_statements", [])]
        audited_ids = [a["statement_id"] for r in records
                       for a in r["statement_audits"]]
        audit_ok = (bool(declared_ids) and sorted(declared_ids) == sorted(audited_ids)
                    and all(a["severity"] in ("none", "medium", "high")
                            for r in records for a in r["statement_audits"])
                    and all((not a["flags"]) or bool(a["reason"])
                            for r in records for a in r["statement_audits"]))
        checks.append(Check(
            "all_proposed_statements_audited",
            audit_ok,
            f"待审表述 {len(declared_ids)} 条全部留下等级与理由记录",
            ARTIFACT_AUDIT_JSONL))

        spin_free = bool(records) and all(
            not _contains_any(r["neutral_wording"], POSITIVE_SPIN_PHRASES)
            and CAUSE_HYPOTHESIS in r["supported_cause_ids"]
            or not _contains_any(r["neutral_wording"], POSITIVE_SPIN_PHRASES)
            for r in records)
        checks.append(Check(
            "neutral_wording_has_no_positive_spin",
            bool(spin_free) and all(
                not _contains_any(r["neutral_wording"], POSITIVE_SPIN_PHRASES)
                for r in records),
            "中性解释文本不含把阴性写成阳性的倾向性措辞",
            ARTIFACT_MAIN))

        verdict_ok = bool(records) and all(
            r["verdict_class"] in (VERDICT_EVIDENCE_LACKING,
                                   VERDICT_INDETERMINATE,
                                   VERDICT_METHOD_UNREADABLE)
            and "阳性" not in r["verdict_class"] for r in records)
        checks.append(Check(
            "verdict_never_promoted_to_positive",
            verdict_ok,
            f"判定档位仅取预定义中性档：{sorted({r['verdict_class'] for r in records})}",
            ARTIFACT_STRUCTURED))

        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_EVIDENCE_CSV))
        expected_rows = sum(len(r["causes"]) for r in records)
        checks.append(Check(
            "evidence_csv_rows_match",
            len(csv_rows) == expected_rows
            and tuple(csv_rows[0].keys()) == EVIDENCE_CSV_FIELDS,
            f"明细 CSV {len(csv_rows)} 行 = 期望 {expected_rows} 行，表头齐全",
            ARTIFACT_EVIDENCE_CSV))

        audit_jsonl = io.read_jsonl(self.store.resolve(ARTIFACT_AUDIT_JSONL))
        body_count = sum(1 for item in audit_jsonl
                         if item.get("record_type") == AUDIT_META_TYPES[1])
        checks.append(Check(
            "audit_jsonl_structure",
            bool(audit_jsonl)
            and audit_jsonl[0].get("record_type") == AUDIT_META_TYPES[0]
            and audit_jsonl[-1].get("record_type") == AUDIT_META_TYPES[2]
            and body_count == summary["statement_total"],
            f"JSONL 含链头/链尾与 {body_count} 条表述审计记录",
            ARTIFACT_AUDIT_JSONL))

        chain = structured["hash_chain"]
        chain_records = [InterpretationRecord.from_dict(r) for r in records]
        chain_recheck = recompute_chain(chain_records, chain["genesis"])
        checks.append(Check(
            "hash_chain_valid",
            bool(chain["ok"]) and bool(chain_recheck["ok"])
            and chain["length"] == len(records)
            and chain["head"] == (records[-1]["record_hash"] if records else ""),
            f"逐检验哈希链 {chain['length']} 条，独立重算"
            f"{'一致' if chain_recheck['ok'] else '不一致'}",
            ARTIFACT_AUDIT_JSONL))

        refs = structured["upstream_cross_references"]
        recorded = {r["step"] for r in refs["records"]}
        targets = set(refs["targets"])
        future_marked = any(
            r["step"] >= STEP_NUM
            and r["reason"] == "future_or_self_step_cannot_be_upstream"
            for r in refs["records"])
        checks.append(Check(
            "upstream_cross_references_recorded",
            bool(recorded) and targets.issubset(recorded) and future_marked
            and all("reason" in r for r in refs["records"]),
            f"交叉引用 {len(recorded)} 个目标全部登记状态；"
            f"可用 {refs['available']} / 缺失 {refs['unavailable']}",
            ARTIFACT_STRUCTURED))

        origins = structured["data_origins"]
        checks.append(Check(
            "input_provenance_present",
            bool(origins) and any(o.get("name") == INPUT_NAME for o in origins)
            and all("sha256" in o for o in origins),
            f"数据血缘 {len(origins)} 条，含 {INPUT_NAME} 与 SHA-256",
            ARTIFACT_STRUCTURED))

        selftest = verification["self_test"]
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.cases) and all(c["passed"] for c in self.cases)
            and selftest["passed"] == selftest["total"]
            and selftest["total"] >= 40,
            f"内嵌自测 {selftest['passed']}/{selftest['total']} 通过",
            ARTIFACT_SELFTEST))

        origin_declared = ("SYNTHETIC_SELFTEST" in report
                           or "RESEARCHER_INPUT" in report)
        checks.append(Check(
            "report_declares_data_origin",
            bool(origin_declared) and "数据来源" in report,
            "主产物如实声明数据来源（自检/研究者录入）",
            ARTIFACT_MAIN))

        verdict_sum = sum(int(v) for v in summary["verdict_counts"].values())
        checks.append(Check(
            "verdict_distribution_consistent",
            verdict_sum == summary["test_total"] == len(records),
            f"判定档位分布合计 {verdict_sum} = 检验数 {len(records)}",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step074


# ---------------------------------------------------------------------------
# 15. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 074 negative_result_interpretation：阴性结果原因解释")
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
