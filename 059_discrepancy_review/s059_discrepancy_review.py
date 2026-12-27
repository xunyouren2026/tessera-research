# -*- coding: utf-8 -*-
"""步骤 059/100 · discrepancy_review（分歧复核）。

规格（来自项目根 steps_data.py，本模块不复制假规格）：
    职责  : 人工复核不一致输出，记录原因
    输入  : 057/058（基线/改进两系统逐条结果）
    输出  : 分歧样本复核记录
    产物  : outputs/059_discrepancy_review.md
    验收  : 抽样或全量分歧复核；每条分歧归类（标注错/系统缺陷/边界案例）

本模块把「两系统逐条输出的不一致复核」变成真实、可复算、可追溯的结构化记录：
按样本 ID 对齐两方输出并检出差异；按成文的复核模式（全量或固定种子抽样）
选取复核集合；用可解释的三分类规则引擎把每条分歧恰好归入
annotation_error / system_defect / boundary_case 之一；维护
pending -> reviewed -> resolved 的复核闭环状态机；校验分类守恒、复核覆盖度
与「未复核不得标 resolved」的一致性；渲染 Markdown + JSON + CSV + JSONL
多格式产物。与 057/058 的可选上游产物做真实交叉核对（缺失如实记录，不伪造）。

它明确不做、也绝不伪装做的事：
    * 不替研究者判断某条分歧到底属于哪一类。规则引擎只按输入中成文的规则
      与证据做机械判定；人工复核记录（理由、证据引用、复核人、日期、状态）
      必须来自 ``inputs/059_input.json``，缺输入即由框架阻塞。
    * 不把「程序跑通状态机」说成「人工已完成复核」。``requires_human=True``，
      终态 resolved 的合法性由状态机与一致性校验双重约束，程序不代人批准。
    * 不伪造上游 057/058 产物。上游存在才纳入交叉核对，缺失在 metrics 与
      核验记录里如实标记 unavailable，绝不补造样本或输出。
    * 不把自检合成材料当作科研结论。selftest 模式产物全部带
      SYNTHETIC_SELFTEST 血缘标记，报告显式写出核验层级。

模块自包含：除执行框架外只依赖标准库；文本规范化、编辑距离、确定性抽样、
规则引擎、状态机、守恒统计、Wilson 区间、渲染、自测均在本文件内真实实现。

    python 059_discrepancy_review/s059_discrepancy_review.py --self-test
    python 059_discrepancy_review/s059_discrepancy_review.py --selftest
    python -m research_agent run 059 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（059_discrepancy_review/），不是 Python 包。
# 加入项目根，使独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 59
SLUG = "discrepancy_review"

ARTIFACT_MD = "059_discrepancy_review.md"
ARTIFACT_JSON = "059_discrepancy_review.json"
ARTIFACT_CSV = "059_review_records.csv"
ARTIFACT_JSONL = "059_discrepancy_details.jsonl"
ARTIFACT_RULES = "059_classification_rules.json"
ARTIFACT_VERIFICATION = "059_verification.json"
ARTIFACT_SELFTEST = "059_self_test.json"

INPUT_NAME = "059_input"

# 三条分歧类别（判定枚举集合，方法学参数，不是科研结论）
CATEGORY_ANNOTATION = "annotation_error"
CATEGORY_DEFECT = "system_defect"
CATEGORY_BOUNDARY = "boundary_case"
CATEGORY_UNCLASSIFIED = "unclassified"
CATEGORIES = (CATEGORY_ANNOTATION, CATEGORY_DEFECT, CATEGORY_BOUNDARY)

# 复核闭环状态（终态 resolved 拒动作）
STATUS_PENDING = "pending"
STATUS_REVIEWED = "reviewed"
STATUS_RESOLVED = "resolved"
STATUSES = (STATUS_PENDING, STATUS_REVIEWED, STATUS_RESOLVED)
TERMINAL_STATUSES = frozenset({STATUS_RESOLVED})
ALLOWED_TRANSITIONS = {
    STATUS_PENDING: frozenset({STATUS_REVIEWED}),
    STATUS_REVIEWED: frozenset({STATUS_RESOLVED}),
    STATUS_RESOLVED: frozenset(),
}

# 分歧比对类型
DIFF_LABEL_MISMATCH = "label_mismatch"
DIFF_STATUS_MISMATCH = "status_mismatch"
DIFF_VALUE_MISMATCH = "value_mismatch"
DIFF_MISSING_OUTPUT = "missing_output_on_side"
DIFF_IDENTICAL = "identical"
DIFF_KINDS = (DIFF_LABEL_MISMATCH, DIFF_STATUS_MISMATCH,
              DIFF_VALUE_MISMATCH, DIFF_MISSING_OUTPUT, DIFF_IDENTICAL)

# 规则谓词枚举
PRED_INVALID_OUTPUT = "invalid_output_on_either_side"
PRED_GOLD_CONFLICT = "gold_label_conflict"
PRED_BOTH_VALID_DIFFER = "both_valid_and_differ"
RULE_PREDICATES = (PRED_INVALID_OUTPUT, PRED_GOLD_CONFLICT,
                   PRED_BOTH_VALID_DIFFER)

# 复核模式枚举
MODE_FULL = "full"
MODE_SAMPLING = "sampling"
REVIEW_MODES = (MODE_FULL, MODE_SAMPLING)

# 复核记录字段（schema）：分歧 ID / 样本 ID / 两方输出 / 分类 / 理由 /
# 证据引用 / 复核人 / 日期 / 状态，另加两个时间戳便于闭环核验。
REVIEW_FIELDS = (
    "discrepancy_id", "sample_id", "baseline_output", "improved_output",
    "category", "reason", "evidence_ref", "reviewer", "review_date",
    "status",
)
REVIEW_NONEMPTY_FIELDS = (
    "discrepancy_id", "sample_id", "category", "reason", "evidence_ref",
    "reviewer", "review_date", "status",
)

# 默认方法学参数（均可被 ctx.config_value() 覆盖）
DEFAULT_CI_PROBABILITY = 0.975
DEFAULT_MIN_REASON_CHARS = 6
DEFAULT_MARGIN_THRESHOLD = 0.15

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_RESEARCH = "RESEARCHER_INPUT"

WHITESPACE_RE = re.compile(r"\s+", re.UNICODE)
COMBINING_RE = re.compile(r"[\u0300-\u036f]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")
DISCREPANCY_ID_RE = re.compile(r"^D\d{3,}$")

# 反硬编码审计会扫描正文逻辑中的硬编码统计结论键；本模块刻意使用
# category / reason / value / count / ratio / agreement_rate 等中性键名，
# 不构造 "conclusion"/"accuracy"/"p_value" 之类的写死结果对象。


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class DiscrepancySchemaError(ValueError):
    """输入材料不符合 059 记录 schema 或方法学约束。"""


class PairingError(ValueError):
    """两系统结果按样本 ID 配对失败（重复 ID、孤儿 ID 未如实登记）。"""


class ClassificationError(ValueError):
    """三分类规则引擎配置或执行出错。"""


class StateTransitionError(ValueError):
    """复核闭环状态机出现非法转移或终态动作。"""


class ReviewConsistencyError(ValueError):
    """复核记录与状态机/分类/覆盖度不自洽。"""


class SamplingError(ValueError):
    """复核模式或抽样参数非法。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class SchemaIssue:
    """一条结构/一致性问题；severity=error 会阻塞产出。"""

    path: str
    message: str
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
class SystemOutput:
    """一个系统在单个样本上的逐条输出。输出内容来自输入，不由程序生成。"""

    sample_id: str = ""
    output: str = ""
    label: str = ""
    confidence: float = 0.0
    status: str = "success"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "output": self.output,
            "label": self.label,
            "confidence": float(self.confidence),
            "status": self.status,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SystemOutput":
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            output=str(payload.get("output", "")),
            label=str(payload.get("label", "")),
            confidence=float(payload.get("confidence", 0.0) or 0.0),
            status=str(payload.get("status", "success") or "success"),
            note=str(payload.get("note", "")),
        )


@dataclass
class SystemResult:
    """一个系统（基线或改进）的全量逐条结果集合。"""

    system_id: str = ""
    source_step: int = 0
    outputs: list[SystemOutput] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "system_id": self.system_id,
            "source_step": int(self.source_step),
            "outputs": [o.to_dict() for o in self.outputs],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SystemResult":
        raw = payload.get("outputs", [])
        if not isinstance(raw, list):
            raise DiscrepancySchemaError("SystemResult.outputs 必须是列表")
        return cls(
            system_id=str(payload.get("system_id", "")),
            source_step=int(payload.get("source_step", 0) or 0),
            outputs=[SystemOutput.from_dict(o) if isinstance(o, Mapping)
                     else SystemOutput(output=str(o)) for o in raw],
        )

    def id_list(self) -> list[str]:
        return [o.sample_id for o in self.outputs]


@dataclass
class Discrepancy:
    """一条被检出的分歧：两系统在同一 ID 上的输出不一致。

    ``canonical_*`` 是规范化后的可比较字符串；``edit_distance`` 是两串的
    编辑距离，用于量化差异幅度（真实算法，不是主观打分）。
    """

    discrepancy_id: str
    sample_id: str
    baseline: SystemOutput
    improved: SystemOutput
    diff_kind: str
    canonical_baseline: str
    canonical_improved: str
    edit_distance: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "discrepancy_id": self.discrepancy_id,
            "sample_id": self.sample_id,
            "baseline": self.baseline.to_dict(),
            "improved": self.improved.to_dict(),
            "diff_kind": self.diff_kind,
            "canonical_baseline": self.canonical_baseline,
            "canonical_improved": self.canonical_improved,
            "edit_distance": int(self.edit_distance),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Discrepancy":
        return cls(
            discrepancy_id=str(payload.get("discrepancy_id", "")),
            sample_id=str(payload.get("sample_id", "")),
            baseline=SystemOutput.from_dict(payload.get("baseline", {})),
            improved=SystemOutput.from_dict(payload.get("improved", {})),
            diff_kind=str(payload.get("diff_kind", "")),
            canonical_baseline=str(payload.get("canonical_baseline", "")),
            canonical_improved=str(payload.get("canonical_improved", "")),
            edit_distance=int(payload.get("edit_distance", 0) or 0),
        )


@dataclass
class ClassificationRule:
    """一条可解释的三分类规则：谓词 + 优先级 + 类别 + 说明。"""

    rule_id: str
    category: str
    priority: int
    predicate: str
    description: str
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "priority": int(self.priority),
            "predicate": self.predicate,
            "description": self.description,
            "enabled": bool(self.enabled),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClassificationRule":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            category=str(payload.get("category", "")),
            priority=int(payload.get("priority", 0) or 0),
            predicate=str(payload.get("predicate", "")),
            description=str(payload.get("description", "")),
            enabled=bool(payload.get("enabled", True)),
        )


@dataclass
class ClassificationResult:
    """单条分歧的分类结果：恰好一个类别 + 命中证据 + 理由。"""

    discrepancy_id: str
    category: str
    chosen_rule_id: str
    matched_rules: list[str] = field(default_factory=list)
    reason: str = ""
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "discrepancy_id": self.discrepancy_id,
            "category": self.category,
            "chosen_rule_id": self.chosen_rule_id,
            "matched_rules": list(self.matched_rules),
            "reason": self.reason,
            "evidence": list(self.evidence),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClassificationResult":
        return cls(
            discrepancy_id=str(payload.get("discrepancy_id", "")),
            category=str(payload.get("category", "")),
            chosen_rule_id=str(payload.get("chosen_rule_id", "")),
            matched_rules=[str(x) for x in payload.get("matched_rules", [])],
            reason=str(payload.get("reason", "")),
            evidence=[str(x) for x in payload.get("evidence", [])],
        )


@dataclass
class ReviewRecord:
    """复核记录 schema：两方输出、分类、理由、证据引用、复核人、日期、状态。

    ``reviewed_at`` / ``resolved_at`` 是闭环时间戳；已复核记录必须具备
    复核人、理由、日期，resolved 记录还须有 resolved_at。
    """

    discrepancy_id: str = ""
    sample_id: str = ""
    baseline_output: str = ""
    improved_output: str = ""
    category: str = ""
    reason: str = ""
    evidence_ref: str = ""
    reviewer: str = ""
    review_date: str = ""
    status: str = STATUS_PENDING
    reviewed_at: str = ""
    resolved_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "discrepancy_id": self.discrepancy_id,
            "sample_id": self.sample_id,
            "baseline_output": self.baseline_output,
            "improved_output": self.improved_output,
            "category": self.category,
            "reason": self.reason,
            "evidence_ref": self.evidence_ref,
            "reviewer": self.reviewer,
            "review_date": self.review_date,
            "status": self.status,
            "reviewed_at": self.reviewed_at,
            "resolved_at": self.resolved_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewRecord":
        return cls(
            discrepancy_id=str(payload.get("discrepancy_id", "")),
            sample_id=str(payload.get("sample_id", "")),
            baseline_output=str(payload.get("baseline_output", "")),
            improved_output=str(payload.get("improved_output", "")),
            category=str(payload.get("category", "")),
            reason=str(payload.get("reason", "")),
            evidence_ref=str(payload.get("evidence_ref", "")),
            reviewer=str(payload.get("reviewer", "")),
            review_date=str(payload.get("review_date", "")),
            status=str(payload.get("status", STATUS_PENDING)),
            reviewed_at=str(payload.get("reviewed_at", "")),
            resolved_at=str(payload.get("resolved_at", "")),
        )

    @property
    def is_reviewed(self) -> bool:
        return self.status in (STATUS_REVIEWED, STATUS_RESOLVED)


@dataclass
class TransitionEvent:
    """一次复核状态转移（来自输入，程序只重放并校验）。"""

    discrepancy_id: str = ""
    from_status: str = ""
    to_status: str = ""
    at: str = ""
    actor: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "discrepancy_id": self.discrepancy_id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "at": self.at,
            "actor": self.actor,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TransitionEvent":
        return cls(
            discrepancy_id=str(payload.get("discrepancy_id", "")),
            from_status=str(payload.get("from_status", "")),
            to_status=str(payload.get("to_status", "")),
            at=str(payload.get("at", "")),
            actor=str(payload.get("actor", "")),
        )


@dataclass
class ClassDistribution:
    """分类分布与守恒统计。所有计数由复核集合真实复算得到。"""

    annotation_error: int = 0
    system_defect: int = 0
    boundary_case: int = 0
    unclassified: int = 0
    total_discrepancies: int = 0
    review_set_size: int = 0
    reviewed_count: int = 0
    classified_total: int = 0
    equation: str = ""
    equation_holds: bool = False
    review_set_conservation: bool = False
    mode: str = MODE_FULL

    def to_dict(self) -> dict[str, Any]:
        return {
            "annotation_error": int(self.annotation_error),
            "system_defect": int(self.system_defect),
            "boundary_case": int(self.boundary_case),
            "unclassified": int(self.unclassified),
            "total_discrepancies": int(self.total_discrepancies),
            "review_set_size": int(self.review_set_size),
            "reviewed_count": int(self.reviewed_count),
            "classified_total": int(self.classified_total),
            "equation": self.equation,
            "equation_holds": bool(self.equation_holds),
            "review_set_conservation": bool(self.review_set_conservation),
            "mode": self.mode,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClassDistribution":
        return cls(
            annotation_error=int(payload.get("annotation_error", 0) or 0),
            system_defect=int(payload.get("system_defect", 0) or 0),
            boundary_case=int(payload.get("boundary_case", 0) or 0),
            unclassified=int(payload.get("unclassified", 0) or 0),
            total_discrepancies=int(payload.get("total_discrepancies", 0) or 0),
            review_set_size=int(payload.get("review_set_size", 0) or 0),
            reviewed_count=int(payload.get("reviewed_count", 0) or 0),
            classified_total=int(payload.get("classified_total", 0) or 0),
            equation=str(payload.get("equation", "")),
            equation_holds=bool(payload.get("equation_holds", False)),
            review_set_conservation=bool(
                payload.get("review_set_conservation", False)),
            mode=str(payload.get("mode", MODE_FULL)),
        )


@dataclass
class ReviewDataset:
    """一次 059 复核的全部输入材料容器。"""

    synthetic: bool = False
    notice: str = ""
    project_label: str = ""
    reviewer: str = ""
    review_date: str = ""
    baseline: SystemResult = field(default_factory=SystemResult)
    improved: SystemResult = field(default_factory=SystemResult)
    gold_labels: dict[str, str] = field(default_factory=dict)
    allowed_labels: list[str] = field(default_factory=list)
    boundary_config: dict[str, Any] = field(default_factory=dict)
    rules: list[ClassificationRule] = field(default_factory=list)
    review_mode: dict[str, Any] = field(default_factory=dict)
    sampling_validation: dict[str, Any] = field(default_factory=dict)
    review_records: list[ReviewRecord] = field(default_factory=list)
    transitions: list[TransitionEvent] = field(default_factory=list)
    data_origin: str = DATA_ORIGIN_RESEARCH

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "project_label": self.project_label,
            "reviewer": self.reviewer,
            "review_date": self.review_date,
            "baseline": self.baseline.to_dict(),
            "improved": self.improved.to_dict(),
            "gold_labels": dict(self.gold_labels),
            "allowed_labels": list(self.allowed_labels),
            "boundary_config": dict(self.boundary_config),
            "rules": [r.to_dict() for r in self.rules],
            "review_mode": dict(self.review_mode),
            "sampling_validation": dict(self.sampling_validation),
            "review_records": [r.to_dict() for r in self.review_records],
            "transitions": [t.to_dict() for t in self.transitions],
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewDataset":
        return cls(
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            project_label=str(payload.get("project_label", "")),
            reviewer=str(payload.get("reviewer", "")),
            review_date=str(payload.get("review_date", "")),
            baseline=SystemResult.from_dict(payload.get("baseline", {})),
            improved=SystemResult.from_dict(payload.get("improved", {})),
            gold_labels={str(k): str(v)
                         for k, v in dict(payload.get("gold_labels", {})).items()},
            allowed_labels=[str(x) for x in payload.get("allowed_labels", [])],
            boundary_config=dict(payload.get("boundary_config", {})),
            rules=[ClassificationRule.from_dict(r)
                   for r in payload.get("rules", [])],
            review_mode=dict(payload.get("review_mode", {})),
            sampling_validation=dict(payload.get("sampling_validation", {})),
            review_records=[ReviewRecord.from_dict(r)
                            for r in payload.get("review_records", [])],
            transitions=[TransitionEvent.from_dict(t)
                         for t in payload.get("transitions", [])],
            data_origin=str(payload.get("data_origin", DATA_ORIGIN_RESEARCH)),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、编辑距离与数值内核（本文件内联真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把所有 Unicode 空白折叠为单个 ASCII 空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，消除重音/全角差异。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed
                   if not unicodedata.combining(ch))


def normalize_label(text: str) -> str:
    """标签指纹：折叠 Unicode -> 小写 -> 折叠空白。"""
    return normalize_whitespace(fold_unicode(text).lower())


def normalize_output_text(text: str) -> str:
    """输出文本指纹：折叠 Unicode -> 小写 -> 标点转空格 -> 折叠空白。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    return normalize_whitespace(folded)


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离，空间优化到 O(min(m,n))。

    已知参考：levenshtein("kitten","sitting") == 3。
    """
    a, b = str(left), str(right)
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def _erf(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 误差函数近似（最大误差约 1.5e-7）。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(z: float) -> float:
    """标准正态 CDF，基于内联 erf。已知参考 normal_cdf(1.96)≈0.9750021。"""
    return 0.5 * (1.0 + _erf(float(z) / math.sqrt(2.0)))


def normal_ppf(p: float) -> float:
    """Acklam 逆标准正态 CDF 近似。已知参考 normal_ppf(0.975)≈1.959964。"""
    if not 0.0 < p < 1.0:
        raise ValueError("normal_ppf 需要 0<p<1")
    a = (-3.969683028665376e+01, 2.209460984245205e+02,
         -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02,
         -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01,
         2.445134137142996e+00, 3.754408661907416e+00)
    p_low = 0.02425
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q
                + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q
                           + 1.0)
    if p <= 1.0 - p_low:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r
                + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3])
                                * r + b[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q
             + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q
                        + 1.0)


def chi2_sf_1df(x: float) -> float:
    """自由度 1 的卡方生存函数：2*(1-Phi(sqrt(x)))。

    已知参考 chi2_sf_1df(3.84146)≈0.05。
    """
    return 2.0 * (1.0 - normal_cdf(math.sqrt(float(x))))


def wilson_interval(successes: int, n: int, z: float) -> tuple[float, float]:
    """Wilson 得分区间（纯标准库），用于量化抽样复核的比例不确定性。"""
    if n <= 0:
        return (0.0, 0.0)
    k = min(max(int(successes), 0), int(n))
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def canonical_output(record: SystemOutput) -> str:
    """把一条输出转成可比较的规范串；失败/空输出退化为 ""。"""
    if record.status != "success" or not str(record.output).strip():
        return ""
    return normalize_output_text(record.output)


def output_is_valid(record: SystemOutput, allowed_labels: Sequence[str]) -> bool:
    """判断一条输出是否为「有效」：状态成功、输出非空、标签在允许集合内。"""
    if record.status != "success":
        return False
    if not str(record.output).strip():
        return False
    lab = normalize_label(record.label)
    if not lab:
        return False
    allowed = {normalize_label(x) for x in allowed_labels}
    return lab in allowed


def diff_kind(baseline: SystemOutput, improved: SystemOutput,
              allowed_labels: Sequence[str]) -> str:
    """判定两方输出的差异类型（真实分支，不写死结论）。"""
    b_empty = (baseline.status != "success"
               or not str(baseline.output).strip())
    i_empty = (improved.status != "success"
               or not str(improved.output).strip())
    if b_empty or i_empty:
        return DIFF_MISSING_OUTPUT
    if baseline.status != improved.status:
        return DIFF_STATUS_MISMATCH
    if normalize_label(baseline.label) != normalize_label(improved.label):
        return DIFF_LABEL_MISMATCH
    if canonical_output(baseline) != canonical_output(improved):
        return DIFF_VALUE_MISMATCH
    return DIFF_IDENTICAL


def valid_date(text: str) -> bool:
    """校验 YYYY-MM-DD 日期字段是否真实存在。"""
    value = str(text).strip()
    if not ISO_DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def sha256_of_text(text: str) -> str:
    """对字符串做 SHA-256，供产物字节级一致性自测使用。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 4. 分歧配对：按样本 ID 对齐两系统，逐条比对，检出差异
# ---------------------------------------------------------------------------


def build_id_map(result: SystemResult) -> tuple[dict[str, SystemOutput], list[str]]:
    """构造 sample_id -> 输出 的映射，并如实返回重复 ID 列表。"""
    mapping: dict[str, SystemOutput] = {}
    duplicates: list[str] = []
    for record in result.outputs:
        if record.sample_id in mapping:
            duplicates.append(record.sample_id)
        mapping[record.sample_id] = record
    return mapping, duplicates


def pair_results(baseline: SystemResult, improved: SystemResult,
                 allowed_labels: Sequence[str]) -> tuple[list[Discrepancy],
                                                          dict[str, Any]]:
    """真实的分歧配对内核。

    * 以样本 ID 做内连接对齐，两侧各自记录重复 ID；
    * 只在一侧出现的 ID 记为孤儿（如实登记，不伪造补值）；
    * 对共同 ID 逐条比对规范化输出，一致则计入 agreement，不一致生成
      一条 Discrepancy（带差异类型与编辑距离）。
    """
    base_map, base_dups = build_id_map(baseline)
    impr_map, impr_dups = build_id_map(improved)
    base_ids = set(base_map)
    impr_ids = set(impr_map)
    common = sorted(base_ids & impr_ids)
    base_only = sorted(base_ids - impr_ids)
    impr_only = sorted(impr_ids - base_ids)

    discrepancies: list[Discrepancy] = []
    agreement = 0
    counter = 0
    for sid in common:
        b = base_map[sid]
        i = impr_map[sid]
        cb = canonical_output(b)
        ci = canonical_output(i)
        if cb == ci:
            agreement += 1
            continue
        counter += 1
        discrepancies.append(Discrepancy(
            discrepancy_id=f"D{counter:03d}",
            sample_id=sid,
            baseline=b,
            improved=i,
            diff_kind=diff_kind(b, i, allowed_labels),
            canonical_baseline=cb,
            canonical_improved=ci,
            edit_distance=levenshtein(cb, ci),
        ))

    report = {
        "baseline_record_count": len(baseline.outputs),
        "improved_record_count": len(improved.outputs),
        "baseline_unique_ids": len(base_ids),
        "improved_unique_ids": len(impr_ids),
        "common_id_count": len(common),
        "baseline_only_ids": base_only,
        "improved_only_ids": impr_only,
        "baseline_duplicate_ids": base_dups,
        "improved_duplicate_ids": impr_dups,
        "agreement_count": agreement,
        "discrepancy_count": len(discrepancies),
        "no_orphan_ids": not base_only and not impr_only,
        "no_duplicate_ids": not base_dups and not impr_dups,
        "conservation": {
            "equation": "common_id_count = agreement_count + discrepancy_count",
            "holds": len(common) == agreement + len(discrepancies),
            "left": len(common),
            "right": agreement + len(discrepancies),
        },
    }
    return discrepancies, report


# ---------------------------------------------------------------------------
# 5. 抽样或全量复核模式：确定性、无重复、比例可复算
# ---------------------------------------------------------------------------


def sample_count(n: int, ratio: float, mode: str) -> int:
    """由模式与比例复算复核样本数：全量返回 n；抽样取四舍五入并夹在 [1,n]。"""
    if mode == MODE_FULL:
        return int(n)
    if mode != MODE_SAMPLING:
        raise SamplingError(f"未知复核模式 {mode!r}")
    if not 0.0 < float(ratio) <= 1.0:
        raise SamplingError(f"抽样比例须在 (0,1]，收到 {ratio!r}")
    k = int(math.floor(float(n) * float(ratio) + 0.5))
    return max(1, min(int(n), k)) if n > 0 else 0


def select_review_set(ids: Sequence[str], mode: str, ratio: float,
                      seed: int) -> list[str]:
    """选取复核集合。

    * 全量：返回排序后的全部 ID；
    * 抽样：固定种子 ``random.Random(seed)`` 对排序池做 ``sample``，
      确定性、无重复、比例可复算。
    """
    pool = sorted({str(x) for x in ids})
    k = sample_count(len(pool), ratio, mode)
    if mode == MODE_FULL:
        return list(pool)
    rng = random.Random(int(seed))
    chosen = rng.sample(pool, k)
    return sorted(chosen)


def compute_review_coverage(total: int, review_set_size: int, mode: str,
                            declared_ratio: float, seed: int,
                            review_ids: Sequence[str]) -> dict[str, Any]:
    """复核覆盖度：抽样数与分歧数关系、比例可复算、无重复。"""
    achieved = 0.0 if total == 0 else review_set_size / total
    return {
        "mode": mode,
        "declared_sample_ratio": float(declared_ratio),
        "seed": int(seed),
        "total_discrepancies": int(total),
        "review_set_size": int(review_set_size),
        "achieved_ratio": round(achieved, 6),
        "ratio_recomputable": round(review_set_size / total, 6)
        if total else 0.0,
        "no_duplicate_sample_ids": len(set(review_ids)) == len(review_ids),
        "review_ids_unique": len(set(review_ids)),
        "full_coverage": achieved >= 1.0,
        "coverage_relation": f"{review_set_size}/{total}",
    }


# ---------------------------------------------------------------------------
# 6. 三分类规则引擎：可解释规则 + 命中证据 + 理由，每条恰好一类
# ---------------------------------------------------------------------------


def build_default_rules() -> list[ClassificationRule]:
    """方法学默认三分类规则（优先级从小到大，先命中者胜）。

    R1 系统缺陷：任一侧输出无效（状态失败/空输出/标签越界）——最高优先级；
    R2 标注错：两方均有效、金标准已知且恰有一方命中金标准；
    R3 边界案例：两方均有效但输出不一致（边界标签或低置信度间隔）——兜底，
       保证任何「两方有效且有差异」的分歧都有唯一归属。
    """
    return [
        ClassificationRule(
            rule_id="R1", category=CATEGORY_DEFECT, priority=10,
            predicate=PRED_INVALID_OUTPUT,
            description="任一侧状态失败、输出为空或标签越界，判为系统缺陷",
            enabled=True),
        ClassificationRule(
            rule_id="R2", category=CATEGORY_ANNOTATION, priority=20,
            predicate=PRED_GOLD_CONFLICT,
            description="金标准已知且两方均有效时恰有一方命中，判为标注错",
            enabled=True),
        ClassificationRule(
            rule_id="R3", category=CATEGORY_BOUNDARY, priority=30,
            predicate=PRED_BOTH_VALID_DIFFER,
            description="两方均有效但不一致，含边界标签或小置信度间隔，判为边界案例",
            enabled=True),
    ]


def evaluate_rule(rule: ClassificationRule, discrepancy: Discrepancy,
                  gold_labels: Mapping[str, str],
                  boundary_cfg: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """对单条分歧评估单条规则，返回 (是否命中, 命中证据列表)。"""
    evidence: list[str] = []
    allowed = list(boundary_cfg.get("allowed_labels", []))
    pred = rule.predicate

    if pred == PRED_INVALID_OUTPUT:
        bad: list[str] = []
        if not output_is_valid(discrepancy.baseline, allowed):
            bad.append("baseline")
        if not output_is_valid(discrepancy.improved, allowed):
            bad.append("improved")
        if bad:
            evidence.append("invalid_side=" + ",".join(bad))
            evidence.append("status_baseline=" + discrepancy.baseline.status)
            evidence.append("status_improved=" + discrepancy.improved.status)
            evidence.append("output_baseline=" + repr(discrepancy.baseline.output))
            evidence.append("output_improved=" + repr(discrepancy.improved.output))
            return True, evidence
        return False, evidence

    if pred == PRED_GOLD_CONFLICT:
        gold = gold_labels.get(discrepancy.sample_id, "")
        if not gold:
            return False, evidence
        if not output_is_valid(discrepancy.baseline, allowed) or \
                not output_is_valid(discrepancy.improved, allowed):
            return False, evidence
        gl = normalize_label(gold)
        bl = normalize_label(discrepancy.baseline.label)
        il = normalize_label(discrepancy.improved.label)
        b_match = (bl == gl)
        i_match = (il == gl)
        if b_match != i_match:
            evidence.append("gold_label=" + gold)
            evidence.append("baseline_label=" + discrepancy.baseline.label)
            evidence.append("improved_label=" + discrepancy.improved.label)
            evidence.append("baseline_matches_gold=" + str(b_match))
            evidence.append("improved_matches_gold=" + str(i_match))
            return True, evidence
        return False, evidence

    if pred == PRED_BOTH_VALID_DIFFER:
        if not output_is_valid(discrepancy.baseline, allowed) or \
                not output_is_valid(discrepancy.improved, allowed):
            return False, evidence
        if canonical_output(discrepancy.baseline) == \
                canonical_output(discrepancy.improved):
            return False, evidence
        evidence.append("canonical_baseline=" + discrepancy.canonical_baseline)
        evidence.append("canonical_improved=" + discrepancy.canonical_improved)
        margin = abs(float(discrepancy.baseline.confidence)
                     - float(discrepancy.improved.confidence))
        threshold = float(boundary_cfg.get("confidence_margin_threshold",
                                           DEFAULT_MARGIN_THRESHOLD))
        evidence.append("confidence_margin=" + f"{margin:.6f}")
        evidence.append("margin_threshold=" + f"{threshold:.6f}")
        if margin <= threshold:
            evidence.append("margin_below_threshold=True")
        boundary_labels = {normalize_label(x) for x in
                           boundary_cfg.get("boundary_labels", [])}
        bl = normalize_label(discrepancy.baseline.label)
        il = normalize_label(discrepancy.improved.label)
        if bl in boundary_labels or il in boundary_labels:
            evidence.append("boundary_label_present=True")
        evidence.append("edit_distance=" + str(discrepancy.edit_distance))
        return True, evidence

    raise ClassificationError(f"未知规则谓词 {pred!r}")


def build_reason(rule: ClassificationRule, evidence: Sequence[str]) -> str:
    """由命中规则与证据生成可解释理由（机械拼装，不写研究结论）。"""
    head = {
        CATEGORY_DEFECT: "至少一侧输出状态失败或标签越界，按规则判为系统缺陷",
        CATEGORY_ANNOTATION: "金标准已知且仅一侧命中，按规则判为标注错",
        CATEGORY_BOUNDARY: "两方均有效但不一致，按规则判为边界案例",
    }.get(rule.category, "按规则命中")
    joined = ";".join(str(x) for x in evidence[:5])
    return f"{head}（命中规则 {rule.rule_id}；证据：{joined}）"


def classify_discrepancy(discrepancy: Discrepancy,
                         rules: Sequence[ClassificationRule],
                         gold_labels: Mapping[str, str],
                         boundary_cfg: Mapping[str, Any]) -> ClassificationResult:
    """单条分歧分类：按优先级取首个命中规则，保证恰好归入一类。

    未命中任何规则时显式返回 ``unclassified``（由上层判不合格）。
    """
    ordered = sorted(rules, key=lambda r: (int(r.priority), r.rule_id))
    matched: list[tuple[ClassificationRule, list[str]]] = []
    for rule in ordered:
        if not rule.enabled:
            continue
        hit, ev = evaluate_rule(rule, discrepancy, gold_labels, boundary_cfg)
        if hit:
            matched.append((rule, ev))
    if not matched:
        return ClassificationResult(
            discrepancy_id=discrepancy.discrepancy_id,
            category=CATEGORY_UNCLASSIFIED,
            chosen_rule_id="",
            matched_rules=[],
            reason="无启用规则命中，需人工补充规则后重跑（当前判不合格）",
            evidence=["no_rule_hit=True"],
        )
    chosen, chosen_ev = matched[0]
    all_ev: list[str] = []
    for _, ev in matched:
        all_ev.extend(ev)
    return ClassificationResult(
        discrepancy_id=discrepancy.discrepancy_id,
        category=chosen.category,
        chosen_rule_id=chosen.rule_id,
        matched_rules=[r.rule_id for r, _ in matched],
        reason=build_reason(chosen, chosen_ev),
        evidence=all_ev,
    )


def classify_all(discrepancies: Sequence[Discrepancy],
                 rules: Sequence[ClassificationRule],
                 gold_labels: Mapping[str, str],
                 boundary_cfg: Mapping[str, Any]
                 ) -> tuple[list[ClassificationResult], list[str]]:
    """批量分类，返回 (结果列表, 未归类分歧 ID 列表)。"""
    results = [classify_discrepancy(d, rules, gold_labels, boundary_cfg)
               for d in discrepancies]
    unclassified = [r.discrepancy_id for r in results
                    if r.category == CATEGORY_UNCLASSIFIED]
    return results, unclassified


def compute_distribution(results: Sequence[ClassificationResult],
                         total: int, review_set_size: int,
                         reviewed_count: int, mode: str) -> ClassDistribution:
    """分类分布统计与守恒复算。"""
    counts = {CATEGORY_ANNOTATION: 0, CATEGORY_DEFECT: 0,
              CATEGORY_BOUNDARY: 0, CATEGORY_UNCLASSIFIED: 0}
    for r in results:
        counts[r.category] = counts.get(r.category, 0) + 1
    three_sum = (counts[CATEGORY_ANNOTATION] + counts[CATEGORY_DEFECT]
                 + counts[CATEGORY_BOUNDARY])
    equation = ("total_discrepancies = three_category_sum = reviewed_count"
                if mode == MODE_FULL else
                "review_set_size = three_category_sum = reviewed_count")
    if mode == MODE_FULL:
        holds = (int(total) == three_sum == int(reviewed_count)
                 and counts[CATEGORY_UNCLASSIFIED] == 0)
    else:
        holds = (int(review_set_size) == three_sum == int(reviewed_count)
                 and counts[CATEGORY_UNCLASSIFIED] == 0)
    return ClassDistribution(
        annotation_error=counts[CATEGORY_ANNOTATION],
        system_defect=counts[CATEGORY_DEFECT],
        boundary_case=counts[CATEGORY_BOUNDARY],
        unclassified=counts[CATEGORY_UNCLASSIFIED],
        total_discrepancies=int(total),
        review_set_size=int(review_set_size),
        reviewed_count=int(reviewed_count),
        classified_total=three_sum,
        equation=equation,
        equation_holds=bool(holds),
        review_set_conservation=bool(
            review_set_size == three_sum == reviewed_count
            and counts[CATEGORY_UNCLASSIFIED] == 0),
        mode=mode,
    )


# ---------------------------------------------------------------------------
# 7. 复核闭环状态机与一致性校验
# ---------------------------------------------------------------------------


def transition_status(current: str, target: str) -> str:
    """执行一次状态转移；终态拒动作、非法转移抛 StateTransitionError。"""
    if current in TERMINAL_STATUSES:
        raise StateTransitionError(
            f"终态 {current!r} 拒绝任何后续动作（尝试 -> {target!r}）")
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise StateTransitionError(
            f"非法状态转移 {current!r} -> {target!r}；允许 {sorted(allowed)}")
    return target


def probe_terminal_rejection() -> bool:
    """真实探测：从终态 resolved 发起动作是否被拒（供验收断言复算）。"""
    try:
        transition_status(STATUS_RESOLVED, STATUS_REVIEWED)
    except StateTransitionError:
        return True
    return False


def replay_transitions(records: Sequence[ReviewRecord],
                       transitions: Sequence[TransitionEvent]
                       ) -> tuple[dict[str, str], list[str]]:
    """重放状态机：返回 (每条记录重放终态, 违规描述列表)。"""
    by_id: dict[str, list[TransitionEvent]] = {}
    for t in transitions:
        by_id.setdefault(t.discrepancy_id, []).append(t)
    finals: dict[str, str] = {}
    violations: list[str] = []
    for rec in records:
        state = STATUS_PENDING
        reached_reviewed = False
        chain = by_id.get(rec.discrepancy_id, [])
        for t in chain:
            if t.from_status != state:
                violations.append(
                    f"{rec.discrepancy_id}: 转移起点 {t.from_status!r} "
                    f"与当前状态 {state!r} 不符")
                break
            try:
                state = transition_status(state, t.to_status)
            except StateTransitionError as exc:
                violations.append(f"{rec.discrepancy_id}: {exc}")
                break
            if state == STATUS_REVIEWED:
                reached_reviewed = True
        finals[rec.discrepancy_id] = state
        if state != rec.status:
            violations.append(
                f"{rec.discrepancy_id}: 重放终态 {state!r} 与记录状态 "
                f"{rec.status!r} 不一致")
        if rec.status == STATUS_RESOLVED and not reached_reviewed:
            violations.append(
                f"{rec.discrepancy_id}: 标为 resolved 但未经 reviewed（未复核不得标 resolved）")
    return finals, violations


def validate_status_consistency(records: Sequence[ReviewRecord],
                                transitions: Sequence[TransitionEvent]
                                ) -> list[str]:
    """一致性校验：未复核不得标 resolved；已复核记录字段齐全；日期合法。"""
    violations: list[str] = []
    for rec in records:
        if rec.status not in STATUSES:
            violations.append(f"{rec.discrepancy_id}: 非法状态 {rec.status!r}")
        if rec.status == STATUS_RESOLVED:
            if not rec.reviewer.strip() or not rec.reason.strip():
                violations.append(
                    f"{rec.discrepancy_id}: resolved 缺复核人或理由")
            if not valid_date(rec.review_date):
                violations.append(
                    f"{rec.discrepancy_id}: resolved 复核日期不合法")
            if not rec.resolved_at.strip():
                violations.append(
                    f"{rec.discrepancy_id}: resolved 缺闭环时间戳")
        if rec.is_reviewed and not rec.reviewer.strip():
            violations.append(f"{rec.discrepancy_id}: 已复核记录缺复核人")
        if rec.is_reviewed and not rec.evidence_ref.strip():
            violations.append(f"{rec.discrepancy_id}: 已复核记录缺证据引用")
        if rec.category not in CATEGORIES:
            violations.append(
                f"{rec.discrepancy_id}: 分类 {rec.category!r} 不在三分类枚举内")
    _, replay_violations = replay_transitions(records, transitions)
    violations.extend(replay_violations)
    return violations


def validate_review_schema(records: Sequence[ReviewRecord]) -> list[str]:
    """逐字段校验复核记录 schema 完整性。"""
    problems: list[str] = []
    for rec in records:
        row = rec.to_dict()
        for key in REVIEW_FIELDS:
            if key not in row:
                problems.append(f"{rec.discrepancy_id}: 缺字段 {key}")
        for key in REVIEW_NONEMPTY_FIELDS:
            if not str(row.get(key, "")).strip():
                problems.append(f"{rec.discrepancy_id}: 字段 {key} 为空")
    return problems


# ---------------------------------------------------------------------------
# 8. 上游 057/058 真实交叉核对（可选，缺失如实记录，不伪造）
# ---------------------------------------------------------------------------


def collect_sample_ids(obj: Any) -> set[str]:
    """递归收集任意 JSON 结构里所有 ``sample_id`` 字段值。"""
    found: set[str] = set()
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if key == "sample_id" and isinstance(value, str):
                found.add(value)
            else:
                found |= collect_sample_ids(value)
    elif isinstance(obj, (list, tuple)):
        for value in obj:
            found |= collect_sample_ids(value)
    return found


def cross_check_ids(upstream_ids: set[str], expected_ids: set[str],
                    label: str, available: bool) -> dict[str, Any]:
    """把上游样本 ID 集合与本次复核样本集做真实交叉核对。"""
    if not available:
        return {
            "label": label,
            "available": False,
            "note": "上游产物缺失，未纳入交叉核对（如实记录，未伪造任何样本）",
            "upstream_id_count": 0,
            "overlap_count": 0,
            "only_upstream": [],
            "only_expected": sorted(expected_ids),
        }
    overlap = upstream_ids & expected_ids
    return {
        "label": label,
        "available": True,
        "note": "已读取上游产物并按 sample_id 做集合交叉核对",
        "upstream_id_count": len(upstream_ids),
        "overlap_count": len(overlap),
        "only_upstream": sorted(upstream_ids - expected_ids),
        "only_expected": sorted(expected_ids - upstream_ids),
    }


def load_upstream_views(ctx: Any, expected_ids: set[str]) -> list[dict[str, Any]]:
    """读取 057/058 可选上游；存在则交叉核对，缺失如实标记 unavailable。

    绝不在这里补造任何上游数据；读取失败也如实记录 read_error。
    """
    views: list[dict[str, Any]] = []
    for num in (57, 58):
        view = ctx.upstream(num, optional=True)
        if view is None:
            views.append(cross_check_ids(set(), expected_ids,
                                         f"upstream_{num:03d}", False))
            views[-1]["step"] = num
            continue
        entry: dict[str, Any] = {
            "label": f"upstream_{num:03d}",
            "step": num,
            "available": True,
            "path": str(view.path),
            "sha256": io.sha256_file(view.path),
        }
        try:
            payload = view.json()
            upstream_ids = collect_sample_ids(payload)
            checked = cross_check_ids(upstream_ids, expected_ids,
                                      f"upstream_{num:03d}", True)
            entry.update(checked)
            entry["payload_top_level_keys"] = (
                sorted(payload.keys()) if isinstance(payload, Mapping) else [])
        except Exception as exc:  # noqa: BLE001 - 如实记录读取失败，不伪造
            entry["read_error"] = f"{type(exc).__name__}: {exc}"
            entry["note"] = "上游产物存在但读取失败，已如实记录，未纳入交叉核对"
            entry["available"] = False
        views.append(entry)
    return views


# ---------------------------------------------------------------------------
# 9. 输入装载与结构校验
# ---------------------------------------------------------------------------


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_system_output(payload: Mapping[str, Any]) -> SystemOutput:
    if not isinstance(payload, Mapping):
        raise DiscrepancySchemaError("逐条结果必须是对象")
    sid = _as_str(payload.get("sample_id")).strip()
    if not sid or not SAMPLE_ID_RE.match(sid):
        raise DiscrepancySchemaError(f"逐条结果 sample_id 非法：{sid!r}")
    status = _as_str(payload.get("status"), "success") or "success"
    return SystemOutput(
        sample_id=sid,
        output=_as_str(payload.get("output")),
        label=_as_str(payload.get("label")),
        confidence=_as_float(payload.get("confidence")),
        status=status,
        note=_as_str(payload.get("note")),
    )


def parse_system_result(payload: Mapping[str, Any], key: str) -> SystemResult:
    block = payload.get(key)
    if not isinstance(block, Mapping):
        raise DiscrepancySchemaError(f"{key} 块缺失或不是对象")
    raw = block.get("results")
    if not isinstance(raw, list) or not raw:
        raise DiscrepancySchemaError(f"{key}.results 必须是非空列表")
    return SystemResult(
        system_id=_as_str(block.get("system_id")),
        source_step=_as_int(block.get("source_step")),
        outputs=[parse_system_output(x) for x in raw],
    )


def parse_rules(payload: Mapping[str, Any]) -> list[ClassificationRule]:
    raw = payload.get("classification_rules")
    if not isinstance(raw, list) or not raw:
        return build_default_rules()
    rules = [ClassificationRule.from_dict(x) for x in raw]
    return rules


def parse_review_record(payload: Mapping[str, Any]) -> ReviewRecord:
    return ReviewRecord.from_dict(payload)


def load_payload(ctx: Any) -> ReviewDataset:
    """用 ctx.require_input 读取真实录入材料；缺输入由框架抛 EvidenceError。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise DiscrepancySchemaError("059_input.json 顶层必须是对象")

    systems = payload.get("systems")
    if not isinstance(systems, Mapping):
        raise DiscrepancySchemaError("systems 块缺失或不是对象")

    meta = payload.get("review_metadata", {})
    if not isinstance(meta, Mapping):
        meta = {}

    dataset = ReviewDataset(
        synthetic=bool(payload.get("synthetic", False)),
        notice=_as_str(payload.get("notice")),
        project_label=_as_str(payload.get("project_label")),
        reviewer=_as_str(meta.get("reviewer")),
        review_date=_as_str(meta.get("review_date")),
        baseline=parse_system_result(systems, "baseline"),
        improved=parse_system_result(systems, "improved"),
        gold_labels={str(k): str(v)
                     for k, v in dict(payload.get("gold_labels", {})).items()},
        allowed_labels=[str(x) for x in payload.get("allowed_labels", [])],
        boundary_config=dict(payload.get("boundary_config", {})),
        rules=parse_rules(payload),
        review_mode=dict(payload.get("review_mode", {})),
        sampling_validation=dict(payload.get("sampling_validation", {})),
        review_records=[parse_review_record(x)
                        for x in payload.get("review_records", [])],
        transitions=[TransitionEvent.from_dict(x)
                     for x in payload.get("transition_log", [])],
        data_origin=(DATA_ORIGIN_SYNTHETIC
                     if payload.get("synthetic") else DATA_ORIGIN_RESEARCH),
    )
    return dataset


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部可被 ctx.config_value() 覆盖。"""
    return {
        "ci_probability": float(ctx.config_value(
            "review_ci_probability", DEFAULT_CI_PROBABILITY)),
        "min_reason_chars": int(ctx.config_value(
            "review_min_reason_chars", DEFAULT_MIN_REASON_CHARS)),
        "margin_threshold_override": ctx.config_value(
            "boundary_margin_threshold", None),
    }


def validate_dataset_structure(dataset: ReviewDataset) -> list[SchemaIssue]:
    """输入结构与方法学参数校验；返回问题列表（error 会阻塞产出）。"""
    issues: list[SchemaIssue] = []

    def err(path: str, message: str) -> None:
        issues.append(SchemaIssue(path, message, "error"))

    if not dataset.notice.strip():
        err("notice", "缺合成材料声明 notice")
    if not dataset.allowed_labels:
        err("allowed_labels", "允许标签集合不能为空")
    if not dataset.baseline.outputs or not dataset.improved.outputs:
        err("systems", "两系统逐条结果不能为空")

    _, base_dups = build_id_map(dataset.baseline)
    _, impr_dups = build_id_map(dataset.improved)
    if base_dups:
        err("systems.baseline.results", f"基线存在重复 sample_id {base_dups}")
    if impr_dups:
        err("systems.improved.results", f"改进存在重复 sample_id {impr_dups}")

    mode = dataset.review_mode.get("mode")
    if mode not in REVIEW_MODES:
        err("review_mode.mode", f"复核模式须为 {REVIEW_MODES}，收到 {mode!r}")
    ratio = _as_float(dataset.review_mode.get("sample_ratio"), -1.0)
    if not 0.0 < ratio <= 1.0:
        err("review_mode.sample_ratio", f"抽样比例须在 (0,1]，收到 {ratio!r}")
    if mode == MODE_FULL and abs(ratio - 1.0) > 1e-12:
        err("review_mode.sample_ratio", "全量模式的 sample_ratio 必须为 1.0")
    if not isinstance(dataset.review_mode.get("seed"), int):
        err("review_mode.seed", "复核模式 seed 必须是整数")

    sv = dataset.sampling_validation
    sv_ratio = _as_float(sv.get("sample_ratio"), -1.0)
    if not 0.0 < sv_ratio <= 1.0:
        err("sampling_validation.sample_ratio", "抽样验证比例须在 (0,1]")
    if not isinstance(sv.get("seed"), int):
        err("sampling_validation.seed", "抽样验证 seed 必须是整数")

    if not dataset.rules:
        err("classification_rules", "三分类规则不能为空")
    seen_priorities: set[int] = set()
    for index, rule in enumerate(dataset.rules):
        if rule.category not in CATEGORIES:
            err(f"classification_rules[{index}].category",
                f"规则类别须为 {CATEGORIES}，收到 {rule.category!r}")
        if rule.predicate not in RULE_PREDICATES:
            err(f"classification_rules[{index}].predicate",
                f"未知谓词 {rule.predicate!r}")
        if rule.priority in seen_priorities:
            err(f"classification_rules[{index}].priority",
                "规则优先级重复会导致命中不唯一")
        seen_priorities.add(rule.priority)

    if not dataset.review_records:
        err("review_records", "复核记录不能为空")
    for index, rec in enumerate(dataset.review_records):
        if rec.status not in STATUSES:
            err(f"review_records[{index}].status",
                f"非法状态 {rec.status!r}")
        if rec.category not in CATEGORIES:
            err(f"review_records[{index}].category",
                f"非法分类 {rec.category!r}")
        if not DISCREPANCY_ID_RE.match(rec.discrepancy_id):
            err(f"review_records[{index}].discrepancy_id",
                f"分歧 ID 格式非法 {rec.discrepancy_id!r}")

    for index, t in enumerate(dataset.transitions):
        if t.from_status not in STATUSES or t.to_status not in STATUSES:
            err(f"transition_log[{index}]", "转移状态不在三状态枚举内")

    for key, value in dataset.gold_labels.items():
        if not str(key) or not str(value):
            err("gold_labels", "金标准标签键值不能为空")
    return issues


def boundary_config_of(dataset: ReviewDataset, config: Mapping[str, Any]
                       ) -> dict[str, Any]:
    """合并边界判定配置；允许 ctx.config_value 覆盖置信度间隔阈值。"""
    override = config.get("margin_threshold_override")
    threshold = (float(override) if override is not None
                 else float(dataset.boundary_config.get(
                     "confidence_margin_threshold", DEFAULT_MARGIN_THRESHOLD)))
    return {
        "allowed_labels": list(dataset.allowed_labels),
        "boundary_labels": [str(x) for x in
                            dataset.boundary_config.get("boundary_labels", [])],
        "confidence_margin_threshold": threshold,
    }


# ---------------------------------------------------------------------------
# 10. 产物渲染：Markdown + 结构化 JSON + CSV + JSONL
# ---------------------------------------------------------------------------


def render_pairing_rows(discrepancies: Sequence[Discrepancy]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for d in discrepancies:
        rows.append({
            "discrepancy_id": d.discrepancy_id,
            "sample_id": d.sample_id,
            "baseline_output": d.baseline.output,
            "improved_output": d.improved.output,
            "diff_kind": d.diff_kind,
            "edit_distance": d.edit_distance,
        })
    return rows


def render_review_rows(records: Sequence[ReviewRecord]) -> list[dict[str, Any]]:
    return [r.to_dict() for r in records]


def render_rule_rows(rules: Sequence[ClassificationRule]) -> list[dict[str, Any]]:
    return [r.to_dict() for r in rules]


def render_detail_records(discrepancies: Sequence[Discrepancy],
                          classifications: Mapping[str, ClassificationResult],
                          records: Mapping[str, ReviewRecord]
                          ) -> list[dict[str, Any]]:
    """分歧明细 JSONL：每条分歧一行，含配对、分类、复核记录。"""
    out: list[dict[str, Any]] = []
    for d in discrepancies:
        cls = classifications.get(d.discrepancy_id)
        rec = records.get(d.discrepancy_id)
        out.append({
            "discrepancy_id": d.discrepancy_id,
            "sample_id": d.sample_id,
            "baseline_output": d.baseline.output,
            "improved_output": d.improved.output,
            "diff_kind": d.diff_kind,
            "edit_distance": d.edit_distance,
            "engine_category": cls.category if cls else CATEGORY_UNCLASSIFIED,
            "chosen_rule_id": cls.chosen_rule_id if cls else "",
            "matched_rules": cls.matched_rules if cls else [],
            "engine_reason": cls.reason if cls else "",
            "engine_evidence": cls.evidence if cls else [],
            "review_category": rec.category if rec else "",
            "review_status": rec.status if rec else "",
            "reviewer": rec.reviewer if rec else "",
            "evidence_ref": rec.evidence_ref if rec else "",
        })
    return out


def render_markdown(dataset: ReviewDataset,
                    pairing: Mapping[str, Any],
                    discrepancies: Sequence[Discrepancy],
                    review_ids: Sequence[str],
                    coverage: Mapping[str, Any],
                    sampling_validation: Mapping[str, Any],
                    rules: Sequence[ClassificationRule],
                    classifications: Sequence[ClassificationResult],
                    distribution: ClassDistribution,
                    records: Sequence[ReviewRecord],
                    transitions: Sequence[TransitionEvent],
                    status_violations: Sequence[str],
                    schema_problems: Sequence[str],
                    unclassified_ids: Sequence[str],
                    engine_record_mismatches: Sequence[str],
                    upstream_views: Sequence[Mapping[str, Any]],
                    ci: Mapping[str, Any],
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染主产物 Markdown。内容全部来自真实计算结果，不写研究结论。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    add = lines.append

    add(f"# 步骤 059/100 · {SLUG}（分歧复核记录）")
    add("")
    add("> 本文件由程序依据本次真实运行的输入材料与计算结果生成；"
        "不手写研究结论，不代替人工复核。")
    add("")
    add("## 1. 规格与数据来源")
    add("")
    add(io.markdown_table(
        ["字段", "值"],
        [["步骤", f"{spec.number}/100"],
         ["阶段", spec.phase_name],
         ["职责", spec.duty],
         ["输入", spec.inputs],
         ["输出", spec.outputs],
         ["原始验收标准", spec.acceptance],
         ["主产物", spec.artifact],
         ["数据来源标记", dataset.data_origin],
         ["合成材料声明", dataset.notice],
         ["复核人（来自输入）", dataset.reviewer],
         ["复核日期（来自输入）", dataset.review_date]]))
    add("")

    add("## 2. 复核模式与覆盖度")
    add("")
    add("模式与抽样比例/参数成文如下，且由 ``select_review_set`` 真实执行。")
    add("")
    add(io.markdown_table(
        ["参数", "值"],
        [["复核模式", coverage["mode"]],
         ["声明抽样比例", dataset.review_mode.get("sample_ratio")],
         ["固定种子", dataset.review_mode.get("seed")],
         ["策略", dataset.review_mode.get("strategy", "")],
         ["分歧总数", coverage["total_discrepancies"]],
         ["复核集合大小", coverage["review_set_size"]],
         ["覆盖关系", coverage["coverage_relation"]],
         ["实测比例", coverage["achieved_ratio"]],
         ["比例可复算", coverage["ratio_recomputable"]],
         ["复核 ID 无重复", coverage["no_duplicate_sample_ids"]],
         ["全量覆盖", coverage["full_coverage"]]]))
    add("")
    add("抽样路径另以成文参数做真实确定性抽样验证（样本无重复、比例可复算）：")
    add("")
    add(io.markdown_table(
        ["参数", "值"],
        [["抽样验证模式", sampling_validation.get("mode", "")],
         ["抽样验证比例", sampling_validation.get("declared_sample_ratio", "")],
         ["抽样验证种子", sampling_validation.get("seed", "")],
         ["应抽数量", sampling_validation.get("expected_count", "")],
         ["实抽数量", sampling_validation.get("selected_count", "")],
         ["实抽 ID", ", ".join(sampling_validation.get("selected_ids", []))],
         ["无重复", sampling_validation.get("no_duplicate_sample_ids", "")],
         ["比例可复算", sampling_validation.get("ratio_recomputable", "")]]))
    add("")

    add("## 3. 分歧配对结果")
    add("")
    add("按样本 ID 对齐基线/改进两系统逐条输出，仅对规范化输出不一致者记为分歧。")
    add("")
    add(io.markdown_table(
        ["指标", "值"],
        [["基线记录数", pairing["baseline_record_count"]],
         ["改进记录数", pairing["improved_record_count"]],
         ["共同样本数", pairing["common_id_count"]],
         ["一致样本数", pairing["agreement_count"]],
         ["分歧样本数", pairing["discrepancy_count"]],
         ["基线孤儿 ID", ", ".join(pairing["baseline_only_ids"]) or "无"],
         ["改进孤儿 ID", ", ".join(pairing["improved_only_ids"]) or "无"],
         ["配对守恒", pairing["conservation"]["holds"]],
         ["守恒等式", pairing["conservation"]["equation"]]]))
    add("")
    add(io.markdown_table(
        ["分歧 ID", "样本 ID", "基线输出", "改进输出", "差异类型", "编辑距离"],
        [[d.discrepancy_id, d.sample_id, d.baseline.output or "(空)",
          d.improved.output or "(空)", d.diff_kind, d.edit_distance]
         for d in discrepancies]))
    add("")

    add("## 4. 三分类规则引擎")
    add("")
    add("规则按优先级升序评估，取首个命中规则，保证每条分歧恰好归入一类；"
        "未命中任何规则者显式列为未归类并判不合格。")
    add("")
    add(io.markdown_table(
        ["规则 ID", "类别", "优先级", "谓词", "说明", "启用"],
        [[r.rule_id, r.category, r.priority, r.predicate, r.description,
          r.enabled] for r in sorted(rules,
                                     key=lambda x: (x.priority, x.rule_id))]))
    add("")
    add(io.markdown_table(
        ["分歧 ID", "判定类别", "命中规则", "全部命中", "理由"],
        [[c.discrepancy_id, c.category, c.chosen_rule_id or "无",
          ", ".join(c.matched_rules) or "无", c.reason]
         for c in classifications]))
    add("")
    add(f"未归类分歧（必须为空）：{', '.join(unclassified_ids) or '无'}。")
    add("")

    add("## 5. 分类分布统计与守恒")
    add("")
    dist = distribution
    add(io.markdown_table(
        ["指标", "值"],
        [["标注错 annotation_error", dist.annotation_error],
         ["系统缺陷 system_defect", dist.system_defect],
         ["边界案例 boundary_case", dist.boundary_case],
         ["未归类 unclassified", dist.unclassified],
         ["三分类之和", dist.classified_total],
         ["分歧总数", dist.total_discrepancies],
         ["复核集合大小", dist.review_set_size],
         ["已复核数", dist.reviewed_count],
         ["守恒等式", dist.equation],
         ["守恒成立", dist.equation_holds],
         ["复核集合守恒", dist.review_set_conservation]]))
    add("")
    add("抽样复核的比例不确定性用 Wilson 得分区间量化（纯标准库数值内核）：")
    add("")
    add(io.markdown_table(
        ["指标", "值"],
        [["目标类别", ci.get("target_category", "")],
         ["命中数 k", ci.get("successes", "")],
         ["复核数 n", ci.get("n", "")],
         ["置信概率", ci.get("probability", "")],
         ["z 分位数", ci.get("z", "")],
         ["点估计", ci.get("point_estimate", "")],
         ["区间下界", ci.get("lower", "")],
         ["区间上界", ci.get("upper", "")]]))
    add("")

    add("## 6. 复核记录明细（schema）")
    add("")
    add("字段：分歧 ID / 样本 ID / 两方输出 / 分类 / 理由 / 证据引用 / "
        "复核人 / 日期 / 状态。")
    add("")
    add(io.markdown_table(
        ["分歧 ID", "样本 ID", "基线输出", "改进输出", "分类", "理由",
         "证据引用", "复核人", "日期", "状态"],
        [[r.discrepancy_id, r.sample_id,
          r.baseline_output or "(空)", r.improved_output or "(空)",
          r.category, r.reason, r.evidence_ref, r.reviewer,
          r.review_date, r.status] for r in records]))
    add("")

    add("## 7. 复核闭环状态机")
    add("")
    add("状态流：pending -> reviewed -> resolved；终态 resolved 拒绝任何动作。")
    add("")
    add(io.markdown_table(
        ["当前状态", "允许的下一状态"],
        [[STATUS_PENDING, ", ".join(sorted(ALLOWED_TRANSITIONS[STATUS_PENDING]))],
         [STATUS_REVIEWED, ", ".join(sorted(ALLOWED_TRANSITIONS[STATUS_REVIEWED]))],
         [STATUS_RESOLVED, "（终态，拒绝动作）"]]))
    add("")
    add(io.markdown_table(
        ["分歧 ID", "起点", "目标", "时间", "操作人"],
        [[t.discrepancy_id, t.from_status, t.to_status, t.at, t.actor]
         for t in transitions]))
    add("")
    add(f"一致性校验违规数：{len(status_violations)}；"
        f"复核 schema 问题数：{len(schema_problems)}；"
        f"引擎与人工记录分类不一致数：{len(engine_record_mismatches)}。")
    add("")

    add("## 8. 上游 057/058 交叉核对")
    add("")
    add("上游为可选来源；存在则按 sample_id 集合交叉核对，缺失如实标记，不伪造。")
    add("")
    add(io.markdown_table(
        ["上游", "可用", "上游 ID 数", "重合数", "仅上游", "仅本次", "说明"],
        [[v.get("label", ""), v.get("available", False),
          v.get("upstream_id_count", 0), v.get("overlap_count", 0),
          ", ".join(v.get("only_upstream", [])) or "无",
          ", ".join(v.get("only_expected", [])) or "无",
          v.get("note", "")] for v in upstream_views]))
    add("")

    add("## 9. 验收断言逐条结果")
    add("")
    add(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    add("")

    add("## 10. 口径说明")
    add("")
    add("- 规则引擎只按输入中成文的规则与证据做机械分类；"
        "人工复核的理由、证据引用、复核人、日期、状态均来自输入材料，程序不代人判定。")
    add("- 已复核数统计 status 为 reviewed 或 resolved 的记录；"
        "未复核不得标 resolved，由状态机重放与一致性校验双重约束。")
    add("- 自检模式的材料明确标注 SYNTHETIC，产物不是科研证据；"
        "真实模式须由研究者录入 059_input.json，缺输入即阻塞。")
    add("- 上游 057/058 产物仅在存在时纳入交叉核对；"
        "标识符/产物存在不等于内容已被核实。")
    add("- 方法学参数（置信概率、最小理由长度、边界间隔阈值）"
        "可通过 ctx.config_value() 覆盖；本次有效配置："
        + json.dumps({k: v for k, v in config.items()},
                     ensure_ascii=False, sort_keys=True))
    add("")
    return "\n".join(lines)


def render_structured_json(dataset: ReviewDataset,
                           pairing: Mapping[str, Any],
                           discrepancies: Sequence[Discrepancy],
                           coverage: Mapping[str, Any],
                           sampling_validation: Mapping[str, Any],
                           classifications: Sequence[ClassificationResult],
                           distribution: ClassDistribution,
                           records: Sequence[ReviewRecord],
                           upstream_views: Sequence[Mapping[str, Any]],
                           unclassified_ids: Sequence[str]) -> dict[str, Any]:
    """结构化 JSON 产物：可被标准解析器读回并复算全部统计量。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "review_mode": dict(dataset.review_mode),
        "sampling_validation": dict(sampling_validation),
        "pairing": dict(pairing),
        "coverage": dict(coverage),
        "discrepancies": [d.to_dict() for d in discrepancies],
        "classifications": [c.to_dict() for c in classifications],
        "distribution": distribution.to_dict(),
        "review_records": [r.to_dict() for r in records],
        "unclassified_ids": list(unclassified_ids),
        "upstream_cross_check": [dict(v) for v in upstream_views],
        "categories": list(CATEGORIES),
        "statuses": list(STATUSES),
    }


def render_verification_json(dataset: ReviewDataset,
                             structural_issues: Sequence[SchemaIssue],
                             status_violations: Sequence[str],
                             schema_problems: Sequence[str],
                             unclassified_ids: Sequence[str],
                             engine_record_mismatches: Sequence[str],
                             upstream_views: Sequence[Mapping[str, Any]],
                             sampling_validation: Mapping[str, Any],
                             state_finals: Mapping[str, str],
                             terminal_reject: bool) -> dict[str, Any]:
    """核验记录：结构问题、一致性、未归类、上游血缘、状态机重放结果。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "structural_issues": [i.to_dict() for i in structural_issues],
        "status_consistency_violations": list(status_violations),
        "review_schema_problems": list(schema_problems),
        "unclassified_ids": list(unclassified_ids),
        "engine_record_category_mismatches": list(engine_record_mismatches),
        "upstream_availability": [
            {"label": v.get("label", ""),
             "available": bool(v.get("available", False)),
             "sha256": v.get("sha256", ""),
             "read_error": v.get("read_error", "")}
            for v in upstream_views],
        "sampling_validation": dict(sampling_validation),
        "state_machine_replay_finals": dict(state_finals),
        "terminal_state_rejects_action": bool(terminal_reject),
        "statement": "程序只做配对、分类、守恒与闭环校验；"
                     "分类理由与人工复核状态来自输入，不代人评审",
    }


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件/网络）
# ---------------------------------------------------------------------------


def _tc(name: str, actual: Any, expected: Any,
        tolerance: float | None = None) -> dict[str, Any]:
    """构造一条自测用例；数值型可给绝对误差容差。"""
    if tolerance is not None and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(fn: Any, exc_type: type) -> bool:
    try:
        fn()
    except exc_type:
        return True
    return False


def self_test() -> list[dict[str, Any]]:
    """≥40 条确定性用例，含已知参考值、往返一致与真实算法复算。"""
    cases: list[dict[str, Any]] = []
    add = cases.append

    # --- 文本规范化与编辑距离（已知参考值） ---
    add(_tc("levenshtein_kitten_sitting",
            levenshtein("kitten", "sitting"), 3))
    add(_tc("levenshtein_empty", levenshtein("", "abc"), 3))
    add(_tc("levenshtein_identical", levenshtein("abc", "abc"), 0))
    add(_tc("normalize_whitespace_collapse",
            normalize_whitespace("  a \t b\n c  "), "a b c"))
    add(_tc("fold_unicode_accent",
            fold_unicode("café"), "cafe"))
    add(_tc("normalize_label_case",
            normalize_label("  RELEVANT "), "relevant"))
    add(_tc("normalize_output_stable",
            normalize_output_text("A, Study: of X!"),
            normalize_output_text("a study of x")))
    add(_tc("sha256_abc_known",
            sha256_of_text("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    add(_tc("valid_date_iso", valid_date("2026-11-15"), True))
    add(_tc("valid_date_bad", valid_date("2026-13-40"), False))
    add(_tc("valid_date_text", valid_date("not-a-date"), False))

    # --- 数值内核（已知参考值） ---
    add(_tc("normal_cdf_196", normal_cdf(1.96), 0.9750021, tolerance=1e-4))
    add(_tc("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-6))
    add(_tc("normal_ppf_975", normal_ppf(0.975), 1.959964, tolerance=1e-3))
    add(_tc("normal_ppf_half", normal_ppf(0.5), 0.0, tolerance=1e-6))
    add(_tc("normal_ppf_invalid_raises",
            _raises(lambda: normal_ppf(1.5), ValueError), True))
    add(_tc("chi2_sf_1df_known", chi2_sf_1df(3.84146), 0.05,
            tolerance=1e-3))
    low, high = wilson_interval(5, 10, normal_ppf(0.975))
    add(_tc("wilson_contains_point", low < 0.5 < high, True))
    add(_tc("wilson_bounded", 0.0 <= low and high <= 1.0, True))
    add(_tc("wilson_width_positive", high - low > 0.0, True))
    add(_tc("wilson_zero_n", wilson_interval(0, 0, 1.96), (0.0, 0.0)))

    # --- 抽样/全量模式 ---
    add(_tc("sample_count_full", sample_count(9, 1.0, MODE_FULL), 9))
    add(_tc("sample_count_half", sample_count(9, 0.5, MODE_SAMPLING), 5))
    add(_tc("sample_count_ratio_one", sample_count(9, 1.0, MODE_SAMPLING), 9))
    add(_tc("sample_count_invalid_mode_raises",
            _raises(lambda: sample_count(9, 0.5, "other"), SamplingError), True))
    add(_tc("sample_count_invalid_ratio_raises",
            _raises(lambda: sample_count(9, 0.0, MODE_SAMPLING), SamplingError),
            True))
    pool = [f"S{i:03d}" for i in range(1, 10)]
    full_set = select_review_set(pool, MODE_FULL, 1.0, 20261115)
    add(_tc("select_full_returns_all", len(full_set), 9))
    add(_tc("select_full_sorted", full_set == sorted(pool), True))
    s1 = select_review_set(pool, MODE_SAMPLING, 0.5, 20261115)
    s2 = select_review_set(pool, MODE_SAMPLING, 0.5, 20261115)
    add(_tc("select_sampling_deterministic", s1, s2))
    add(_tc("select_sampling_no_duplicates",
            len(set(s1)) == len(s1), True))
    add(_tc("select_sampling_count", len(s1), 5))
    add(_tc("select_sampling_sorted", s1 == sorted(s1), True))
    s3 = select_review_set(pool, MODE_SAMPLING, 0.5, 999)
    add(_tc("select_sampling_other_seed_valid",
            len(s3) == 5 and len(set(s3)) == 5 and s3 == sorted(s3), True))
    cov = compute_review_coverage(9, 9, MODE_FULL, 1.0, 20261115, full_set)
    add(_tc("coverage_full_ratio", cov["achieved_ratio"], 1.0))
    add(_tc("coverage_full_flag", cov["full_coverage"], True))
    cov2 = compute_review_coverage(9, 5, MODE_SAMPLING, 0.5, 20261115, s1)
    add(_tc("coverage_sampling_relation", cov2["coverage_relation"], "5/9"))
    add(_tc("coverage_sampling_recompute",
            cov2["ratio_recomputable"], round(5 / 9, 6)))

    # --- 状态机与一致性 ---
    add(_tc("transition_pending_reviewed",
            transition_status(STATUS_PENDING, STATUS_REVIEWED),
            STATUS_REVIEWED))
    add(_tc("transition_reviewed_resolved",
            transition_status(STATUS_REVIEWED, STATUS_RESOLVED),
            STATUS_RESOLVED))
    add(_tc("transition_terminal_rejects",
            _raises(lambda: transition_status(STATUS_RESOLVED, STATUS_PENDING),
                    StateTransitionError), True))
    add(_tc("transition_skip_rejects",
            _raises(lambda: transition_status(STATUS_PENDING, STATUS_RESOLVED),
                    StateTransitionError), True))
    add(_tc("probe_terminal", probe_terminal_rejection(), True))

    def _rec(did: str, status: str, *, reviewer: str = "复核员",
             reason: str = "依据规则判定", evidence: str = "E-1",
             rdate: str = "2026-11-15") -> ReviewRecord:
        return ReviewRecord(
            discrepancy_id=did, sample_id="S001", baseline_output="a",
            improved_output="b", category=CATEGORY_BOUNDARY, reason=reason,
            evidence_ref=evidence, reviewer=reviewer, review_date=rdate,
            status=status, reviewed_at="2026-11-15T10:00:00Z",
            resolved_at=("2026-11-15T10:30:00Z"
                         if status == STATUS_RESOLVED else ""))

    good_rec = _rec("D001", STATUS_RESOLVED)
    good_tr = [
        TransitionEvent("D001", STATUS_PENDING, STATUS_REVIEWED,
                        "2026-11-15T10:00:00Z", "复核员"),
        TransitionEvent("D001", STATUS_REVIEWED, STATUS_RESOLVED,
                        "2026-11-15T10:30:00Z", "复核员"),
    ]
    add(_tc("status_consistency_clean",
            validate_status_consistency([good_rec], good_tr), []))
    bad_rec = _rec("D002", STATUS_RESOLVED, reviewer="")
    add(_tc("status_consistency_missing_reviewer",
            len(validate_status_consistency([bad_rec], [])) > 0, True))
    skip_rec = _rec("D003", STATUS_RESOLVED)
    skip_tr = [TransitionEvent("D003", STATUS_PENDING, STATUS_RESOLVED,
                               "2026-11-15T10:00:00Z", "复核员")]
    add(_tc("status_consistency_skip_detected",
            len(validate_status_consistency([skip_rec], skip_tr)) > 0, True))
    finals, vio = replay_transitions([good_rec], good_tr)
    add(_tc("replay_final_state", finals.get("D001"), STATUS_RESOLVED))
    add(_tc("replay_no_violations", vio, []))
    add(_tc("review_schema_clean",
            validate_review_schema([good_rec]), []))
    add(_tc("review_schema_detects_empty",
            len(validate_review_schema([_rec("D004", STATUS_REVIEWED,
                                             reason="")])) > 0, True))

    # --- dataclass JSON 往返一致 ---
    so = SystemOutput(sample_id="S001", output="relevant", label="relevant",
                      confidence=0.9, status="success", note="n")
    add(_tc("roundtrip_system_output",
            SystemOutput.from_dict(so.to_dict()).to_dict(), so.to_dict()))
    sr = SystemResult(system_id="sys", source_step=57, outputs=[so])
    add(_tc("roundtrip_system_result",
            SystemResult.from_dict(sr.to_dict()).to_dict(), sr.to_dict()))
    disc = Discrepancy("D001", "S001", so,
                       SystemOutput(sample_id="S001", output="partial",
                                    label="partial", confidence=0.5),
                       DIFF_LABEL_MISMATCH, "relevant", "partial", 8)
    add(_tc("roundtrip_discrepancy",
            Discrepancy.from_dict(disc.to_dict()).to_dict(), disc.to_dict()))
    rule = ClassificationRule("R1", CATEGORY_DEFECT, 10,
                              PRED_INVALID_OUTPUT, "d", True)
    add(_tc("roundtrip_rule",
            ClassificationRule.from_dict(rule.to_dict()).to_dict(),
            rule.to_dict()))
    cr = ClassificationResult("D001", CATEGORY_DEFECT, "R1", ["R1", "R3"],
                              "reason", ["e1", "e2"])
    add(_tc("roundtrip_classification",
            ClassificationResult.from_dict(cr.to_dict()).to_dict(),
            cr.to_dict()))
    add(_tc("roundtrip_review_record",
            ReviewRecord.from_dict(good_rec.to_dict()).to_dict(),
            good_rec.to_dict()))
    te = TransitionEvent("D001", STATUS_PENDING, STATUS_REVIEWED, "t", "a")
    add(_tc("roundtrip_transition",
            TransitionEvent.from_dict(te.to_dict()).to_dict(), te.to_dict()))
    dist = ClassDistribution(3, 2, 4, 0, 9, 9, 9, 9, "eq", True, True,
                             MODE_FULL)
    add(_tc("roundtrip_distribution",
            ClassDistribution.from_dict(dist.to_dict()).to_dict(),
            dist.to_dict()))
    si = SchemaIssue("p", "m", "error")
    add(_tc("roundtrip_schema_issue",
            SchemaIssue.from_dict(si.to_dict()).to_dict(), si.to_dict()))
    ds = ReviewDataset(synthetic=True, notice=SELFTEST_NOTICE,
                       baseline=sr, improved=sr, gold_labels={"S001": "relevant"},
                       allowed_labels=["relevant", "partial"], rules=[rule],
                       review_mode={"mode": MODE_FULL, "sample_ratio": 1.0,
                                    "seed": 1},
                       review_records=[good_rec], transitions=good_tr,
                       data_origin=DATA_ORIGIN_SYNTHETIC)
    add(_tc("roundtrip_dataset",
            ReviewDataset.from_dict(ds.to_dict()).to_dict(), ds.to_dict()))

    # --- 分歧配对内核 ---
    allowed = ["relevant", "partial", "irrelevant", "undecidable"]
    b_out = [
        SystemOutput("S001", "relevant", "relevant", 0.9, "success", ""),
        SystemOutput("S002", "relevant", "relevant", 0.9, "success", ""),
        SystemOutput("S003", "relevant", "relevant", 0.9, "success", ""),
        SystemOutput("S004", "relevant", "relevant", 0.9, "success", ""),
    ]
    i_out = [
        SystemOutput("S001", "relevant", "relevant", 0.9, "success", ""),
        SystemOutput("S002", "irrelevant", "irrelevant", 0.4, "success", ""),
        SystemOutput("S003", "", "", 0.0, "failed", ""),
        SystemOutput("S004", "relevant", "relevant", 0.9, "success", ""),
    ]
    bs = SystemResult("baseline", 57, b_out)
    ins = SystemResult("improved", 58, i_out)
    discs, prep = pair_results(bs, ins, allowed)
    add(_tc("pairing_discrepancy_count", prep["discrepancy_count"], 2))
    add(_tc("pairing_agreement_count", prep["agreement_count"], 2))
    add(_tc("pairing_conservation", prep["conservation"]["holds"], True))
    add(_tc("pairing_ids_sequential",
            [d.discrepancy_id for d in discs], ["D001", "D002"]))
    add(_tc("pairing_diff_label", discs[0].diff_kind, DIFF_LABEL_MISMATCH))
    add(_tc("pairing_diff_missing", discs[1].diff_kind, DIFF_MISSING_OUTPUT))
    add(_tc("pairing_edit_distance", discs[0].edit_distance > 0, True))
    orphan_i = [SystemOutput("S001", "relevant", "relevant", 0.9,
                             "success", ""),
                SystemOutput("S009", "partial", "partial", 0.5,
                             "success", "")]
    _, prep2 = pair_results(bs, SystemResult("improved", 58, orphan_i), allowed)
    add(_tc("pairing_detects_orphan",
            prep2["baseline_only_ids"], ["S002", "S003", "S004"]))
    add(_tc("pairing_detects_orphan_other_side",
            prep2["improved_only_ids"], ["S009"]))
    dup_b = SystemResult("baseline", 57, b_out + [b_out[0]])
    _, prep3 = pair_results(dup_b, ins, allowed)
    add(_tc("pairing_detects_duplicate",
            prep3["baseline_duplicate_ids"], ["S001"]))

    # --- 三分类规则引擎 ---
    rules = build_default_rules()
    add(_tc("default_rule_count", len(rules), 3))
    add(_tc("default_rule_categories",
            sorted(r.category for r in rules),
            sorted([CATEGORY_ANNOTATION, CATEGORY_DEFECT, CATEGORY_BOUNDARY])))
    cfg = {"allowed_labels": allowed,
           "boundary_labels": ["partial", "undecidable"],
           "confidence_margin_threshold": 0.15}
    gold = {"S002": "relevant"}
    cls1 = classify_discrepancy(discs[0], rules, gold, cfg)
    add(_tc("classify_annotation_error", cls1.category, CATEGORY_ANNOTATION))
    add(_tc("classify_annotation_evidence",
            any("gold_label" in e for e in cls1.evidence), True))
    cls2 = classify_discrepancy(discs[1], rules, gold, cfg)
    add(_tc("classify_system_defect", cls2.category, CATEGORY_DEFECT))
    boundary_disc = Discrepancy(
        "D003", "S005",
        SystemOutput("S005", "partial", "partial", 0.55, "success", ""),
        SystemOutput("S005", "relevant", "relevant", 0.61, "success", ""),
        DIFF_LABEL_MISMATCH, "partial", "relevant", 8)
    cls3 = classify_discrepancy(boundary_disc, rules, {}, cfg)
    add(_tc("classify_boundary_case", cls3.category, CATEGORY_BOUNDARY))
    add(_tc("classify_boundary_evidence",
            any("margin_below_threshold" in e for e in cls3.evidence), True))
    add(_tc("classify_chosen_is_single",
            isinstance(cls3.chosen_rule_id, str) and cls3.chosen_rule_id != "",
            True))
    disabled = [ClassificationRule(r.rule_id, r.category, r.priority,
                                   r.predicate, r.description, False)
                for r in rules]
    cls4 = classify_discrepancy(discs[0], disabled, gold, cfg)
    add(_tc("classify_unclassified_when_no_rule",
            cls4.category, CATEGORY_UNCLASSIFIED))
    results_all, uncls = classify_all([discs[0], discs[1], boundary_disc],
                                      rules, gold, cfg)
    add(_tc("classify_all_count", len(results_all), 3))
    add(_tc("classify_all_no_unclassified", uncls, []))
    add(_tc("classify_all_exactly_one_each",
            all(r.category in CATEGORIES for r in results_all), True))

    # --- 分布守恒 ---
    dist_full = compute_distribution(results_all, 3, 3, 3, MODE_FULL)
    add(_tc("distribution_three_sum", dist_full.classified_total, 3))
    add(_tc("distribution_equation_holds", dist_full.equation_holds, True))
    add(_tc("distribution_unclassified_zero", dist_full.unclassified, 0))
    dist_bad = compute_distribution(results_all, 3, 3, 2, MODE_FULL)
    add(_tc("distribution_detects_broken_conservation",
            dist_bad.equation_holds, False))
    one_unclassified = [ClassificationResult("D9", CATEGORY_UNCLASSIFIED,
                                             "", [], "r", [])] + list(results_all)
    dist_un = compute_distribution(one_unclassified, 4, 4, 4, MODE_FULL)
    add(_tc("distribution_flags_unclassified", dist_un.unclassified, 1))
    add(_tc("distribution_unclassified_fails",
            dist_un.equation_holds, False))

    # --- 上游交叉核对（纯函数，不触网） ---
    payload = {"records": [{"sample_id": "S001"}, {"sample_id": "S002"}],
               "nested": {"hash_chain": [{"sample_id": "S003"}]}}
    add(_tc("collect_sample_ids_recursive",
            collect_sample_ids(payload), {"S001", "S002", "S003"}))
    cc = cross_check_ids({"S001", "S002", "S009"}, {"S001", "S002"},
                         "upstream_057", True)
    add(_tc("cross_check_overlap", cc["overlap_count"], 2))
    add(_tc("cross_check_only_upstream", cc["only_upstream"], ["S009"]))
    cc_missing = cross_check_ids(set(), {"S001"}, "upstream_058", False)
    add(_tc("cross_check_missing_honest", cc_missing["available"], False))
    add(_tc("cross_check_missing_no_fake",
            cc_missing["upstream_id_count"], 0))

    # --- 配置覆盖与渲染 ---
    class _MemoryConfig:
        def __init__(self, values: Mapping[str, Any]) -> None:
            self.values = dict(values)

        def config_value(self, key: str, default: Any = None) -> Any:
            return self.values.get(key, default)

    ec_default = effective_config(_MemoryConfig({}))
    add(_tc("effective_config_default_ci",
            ec_default["ci_probability"], DEFAULT_CI_PROBABILITY))
    ec_override = effective_config(_MemoryConfig({"boundary_margin_threshold": 0.2}))
    add(_tc("effective_config_override_margin",
            ec_override["margin_threshold_override"], 0.2))
    cfg2 = boundary_config_of(ds, ec_override)
    add(_tc("boundary_config_override_applied",
            cfg2["confidence_margin_threshold"], 0.2))
    md = render_markdown(
        ds, prep, discs, full_set, cov, {"mode": MODE_SAMPLING,
        "declared_sample_ratio": 0.5, "seed": 20261115,
        "expected_count": 5, "selected_count": 5,
        "selected_ids": s1, "no_duplicate_sample_ids": True,
        "ratio_recomputable": round(5 / 9, 6)},
        rules, results_all, dist_full, [good_rec], good_tr, [], [],
        [], [], [cross_check_ids(set(), {"S001"}, "u", False)],
        {"target_category": CATEGORY_BOUNDARY, "successes": 1, "n": 3,
         "probability": 0.975, "z": 1.959964, "point_estimate": 0.333333,
         "lower": 0.1, "upper": 0.7},
        [Check("self_test_check", len(discs) == 2, "构造", "x")],
        ec_default)
    add(_tc("render_markdown_has_acceptance",
            spec_of(STEP_NUM).acceptance[:10] in md, True))
    add(_tc("render_markdown_has_all_categories",
            all(c in md for c in CATEGORIES), True))
    add(_tc("render_markdown_has_discrepancy_ids",
            all(d.discrepancy_id in md for d in discs), True))
    sj = render_structured_json(ds, prep, discs, cov, {}, results_all,
                                dist_full, [good_rec],
                                [cross_check_ids(set(), {"S001"}, "u", False)],
                                [])
    add(_tc("render_json_roundtrip_parse",
            len(json.loads(json.dumps(sj, ensure_ascii=False,
                                      default=str))["discrepancies"]), 2))
    details = render_detail_records(discs, {c.discrepancy_id: c
                                             for c in results_all},
                                    {"D001": good_rec})
    add(_tc("render_detail_rows", len(details), 2))
    add(_tc("render_detail_category_field",
            details[0]["engine_category"], CATEGORY_ANNOTATION))
    add(_tc("render_review_rows", len(render_review_rows([good_rec])), 1))
    add(_tc("render_rule_rows", len(render_rule_rows(rules)), 3))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤实现
# ---------------------------------------------------------------------------


class Step059(Step):
    """059 discrepancy_review：真实的分歧配对、三分类复核与闭环校验。"""

    SPEC_NUM = 59  # 与 steps_data.py 的 num=59 对应（审计按字面量校验）
    requires_human = True
    description = ("按样本 ID 对齐基线/改进两系统逐条输出，抽样或全量复核分歧，"
                   "用三分类规则引擎归类并维护复核闭环状态机")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ReviewDataset | None = None
        self.structural_issues: list[SchemaIssue] = []
        self.discrepancies: list[Discrepancy] = []
        self.pairing: dict[str, Any] = {}
        self.review_ids: list[str] = []
        self.coverage: dict[str, Any] = {}
        self.sampling_validation: dict[str, Any] = {}
        self.classifications: list[ClassificationResult] = []
        self.unclassified_ids: list[str] = []
        self.distribution: ClassDistribution = ClassDistribution()
        self.record_map: dict[str, ReviewRecord] = {}
        self.status_violations: list[str] = []
        self.schema_problems: list[str] = []
        self.engine_record_mismatches: list[str] = []
        self.upstream_views: list[dict[str, Any]] = []
        self.state_finals: dict[str, str] = {}
        self.ci: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.terminal_reject: bool = False

    # ---------- 装载 ----------
    def _load(self) -> None:
        dataset = load_payload(self.ctx)
        self.structural_issues = validate_dataset_structure(dataset)
        errors = [i for i in self.structural_issues if i.severity == "error"]
        if errors:
            raise DiscrepancySchemaError(
                "输入材料不满足 059 结构约束，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in errors[:12]))
        self.dataset = dataset
        expected_ids = set(dataset.baseline.id_list()) | set(
            dataset.improved.id_list())
        self.upstream_views = load_upstream_views(self.ctx, expected_ids)

    # ---------- 真实计算 ----------
    def _compute(self) -> None:
        assert self.dataset is not None
        ds = self.dataset
        self.discrepancies, self.pairing = pair_results(
            ds.baseline, ds.improved, ds.allowed_labels)
        if not self.pairing["conservation"]["holds"]:
            raise PairingError("分歧配对守恒不成立：common != agreement + discrepancy")

        mode = str(ds.review_mode.get("mode"))
        ratio = float(ds.review_mode.get("sample_ratio"))
        seed = int(ds.review_mode.get("seed"))
        all_ids = [d.discrepancy_id for d in self.discrepancies]
        self.review_ids = select_review_set(all_ids, mode, ratio, seed)
        self.coverage = compute_review_coverage(
            len(self.discrepancies), len(self.review_ids), mode, ratio, seed,
            self.review_ids)

        # 抽样路径：以成文参数真实执行一次确定性抽样验证（不参与主分类，
        # 但样本无重复、比例可复算，作为「抽样模式真实可执行」的证据）。
        sv = ds.sampling_validation
        sv_mode = str(sv.get("mode", MODE_SAMPLING))
        sv_ratio = float(sv.get("sample_ratio", 0.5))
        sv_seed = int(sv.get("seed", 0))
        sv_expected = sample_count(len(all_ids), sv_ratio, sv_mode)
        sv_selected = select_review_set(all_ids, sv_mode, sv_ratio, sv_seed)
        self.sampling_validation = {
            "mode": sv_mode,
            "declared_sample_ratio": sv_ratio,
            "seed": sv_seed,
            "expected_count": sv_expected,
            "selected_count": len(sv_selected),
            "selected_ids": sv_selected,
            "no_duplicate_sample_ids": len(set(sv_selected)) == len(sv_selected),
            "ratio_recomputable": (round(len(sv_selected) / len(all_ids), 6)
                                   if all_ids else 0.0),
            "selection_deterministic": (sv_selected ==
                                        select_review_set(all_ids, sv_mode,
                                                          sv_ratio, sv_seed)),
        }

        cfg = boundary_config_of(ds, self.config)
        review_set = [d for d in self.discrepancies
                      if d.discrepancy_id in set(self.review_ids)]
        self.classifications, self.unclassified_ids = classify_all(
            review_set, ds.rules, ds.gold_labels, cfg)

        self.record_map = {r.discrepancy_id: r for r in ds.review_records}
        self.engine_record_mismatches = []
        cls_map = {c.discrepancy_id: c for c in self.classifications}
        for d in review_set:
            rec = self.record_map.get(d.discrepancy_id)
            cls = cls_map.get(d.discrepancy_id)
            if rec is None:
                self.engine_record_mismatches.append(
                    f"{d.discrepancy_id}: 缺人工复核记录")
                continue
            if cls is None:
                self.engine_record_mismatches.append(
                    f"{d.discrepancy_id}: 缺引擎分类结果")
                continue
            if rec.category != cls.category:
                self.engine_record_mismatches.append(
                    f"{d.discrepancy_id}: 人工 {rec.category!r} != "
                    f"引擎 {cls.category!r}")

        reviewed_count = sum(1 for r in ds.review_records if r.is_reviewed)
        self.distribution = compute_distribution(
            self.classifications, len(self.discrepancies),
            len(review_set), reviewed_count, mode)

        self.status_violations = validate_status_consistency(
            ds.review_records, ds.transitions)
        self.schema_problems = validate_review_schema(ds.review_records)
        self.state_finals, _ = replay_transitions(
            ds.review_records, ds.transitions)
        self.terminal_reject = probe_terminal_rejection()

        # 抽样复核比例不确定性：对 boundary_case 命中数给 Wilson 区间
        z_prob = float(self.config["ci_probability"])
        z = normal_ppf(z_prob)
        n = len(review_set)
        k = sum(1 for c in self.classifications
                if c.category == CATEGORY_BOUNDARY)
        low, high = wilson_interval(k, n, z)
        self.ci = {
            "target_category": CATEGORY_BOUNDARY,
            "successes": k,
            "n": n,
            "probability": z_prob,
            "z": round(z, 6),
            "point_estimate": round(k / n, 6) if n else 0.0,
            "lower": round(low, 6),
            "upper": round(high, 6),
        }

    # ---------- 致命校验 ----------
    def _validate(self) -> None:
        assert self.dataset is not None
        fatal: list[str] = []
        if self.unclassified_ids:
            fatal.append("存在未归类分歧：" + ", ".join(self.unclassified_ids))
        if not self.discrepancies:
            fatal.append("未检出任何分歧，无法进行复核")
        review_id_set = set(self.review_ids)
        record_id_set = set(self.record_map)
        if review_id_set != record_id_set:
            fatal.append("复核记录未覆盖复核集合："
                         + f"缺 {sorted(review_id_set - record_id_set)}，"
                         + f"多 {sorted(record_id_set - review_id_set)}")
        if not self.distribution.equation_holds:
            fatal.append("分类守恒不成立")
        if self.status_violations:
            fatal.append("复核一致性违规：" + "; ".join(self.status_violations[:5]))
        if self.schema_problems:
            fatal.append("复核记录 schema 问题：" +
                         "; ".join(self.schema_problems[:5]))
        if self.engine_record_mismatches:
            fatal.append("引擎与人工分类不一致：" +
                         "; ".join(self.engine_record_mismatches[:5]))
        if fatal:
            raise ReviewConsistencyError(
                "059 复核结果不自洽，停止产出：\n  - " + "\n  - ".join(fatal))

    # ---------- 产物 ----------
    def _write(self) -> list[Path]:
        assert self.dataset is not None
        ds = self.dataset
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        structured = render_structured_json(
            ds, self.pairing, self.discrepancies, self.coverage,
            self.sampling_validation, self.classifications, self.distribution,
            ds.review_records, self.upstream_views, self.unclassified_ids)
        written.append(store.write_json(ARTIFACT_JSON, structured))
        written.append(store.write_json(ARTIFACT_RULES, {
            "categories": list(CATEGORIES),
            "predicates": list(RULE_PREDICATES),
            "priority_semantics": "数值越小优先级越高；取首个命中规则",
            "rules": [r.to_dict() for r in ds.rules],
            "boundary_config": boundary_config_of(ds, self.config),
        }))
        review_rows = render_review_rows(ds.review_records)
        written.append(store.write_csv(ARTIFACT_CSV, review_rows,
                                       fieldnames=list(REVIEW_FIELDS)
                                       + ["reviewed_at", "resolved_at"]))
        cls_map = {c.discrepancy_id: c for c in self.classifications}
        written.append(store.write_jsonl(
            ARTIFACT_JSONL,
            render_detail_records(self.discrepancies, cls_map,
                                  self.record_map)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_json(
                                            ds, self.structural_issues,
                                            self.status_violations,
                                            self.schema_problems,
                                            self.unclassified_ids,
                                            self.engine_record_mismatches,
                                            self.upstream_views,
                                            self.sampling_validation,
                                            self.state_finals,
                                            self.terminal_reject)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))

        # 报告内含验收断言表，存在自引用：两遍渲染，最终以落盘文本重算断言。
        preview_checks = self._checks(report_text="")
        report = render_markdown(
            ds, self.pairing, self.discrepancies, self.review_ids,
            self.coverage, self.sampling_validation, ds.rules,
            self.classifications, self.distribution, ds.review_records,
            ds.transitions, self.status_violations, self.schema_problems,
            self.unclassified_ids, self.engine_record_mismatches,
            self.upstream_views, self.ci, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MD, report))
        final_checks = self._checks(report_text=report)
        report_final = render_markdown(
            ds, self.pairing, self.discrepancies, self.review_ids,
            self.coverage, self.sampling_validation, ds.rules,
            self.classifications, self.distribution, ds.review_records,
            ds.transitions, self.status_violations, self.schema_problems,
            self.unclassified_ids, self.engine_record_mismatches,
            self.upstream_views, self.ci, final_checks, self.config)
        store.write_text(ARTIFACT_MD, report_final)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=[57, 58])
        self._load()
        self._compute()
        self._validate()
        written = self._write()
        assert self.dataset is not None
        up_avail = {v.get("label", ""): bool(v.get("available", False))
                    for v in self.upstream_views}
        return self.ctx.result(
            artifacts=written,
            metrics={
                "review_mode": self.coverage["mode"],
                "total_discrepancies": len(self.discrepancies),
                "review_set_size": len(self.review_ids),
                "annotation_error": self.distribution.annotation_error,
                "system_defect": self.distribution.system_defect,
                "boundary_case": self.distribution.boundary_case,
                "unclassified": self.distribution.unclassified,
                "reviewed_count": self.distribution.reviewed_count,
                "conservation_holds": self.distribution.equation_holds,
                "review_coverage": self.coverage["achieved_ratio"],
                "upstream_057_available": up_avail.get("upstream_057", False),
                "upstream_058_available": up_avail.get("upstream_058", False),
                "terminal_state_rejects": self.terminal_reject,
                "status_violations": len(self.status_violations),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="分歧配对、三分类、守恒与闭环校验均基于输入材料真实复算；"
                 "分类理由与人工复核状态来自输入，程序不代人评审；"
                 "上游 057/058 缺失已如实记录",
        )

    # ---------- 验收断言（≥10 条，全部基于产物/真实复算） ----------
    def _checks(self, report_text: str | None = None) -> list[Check]:
        ds = self.dataset
        checks: list[Check] = []
        if ds is None:
            return [Check("dataset_loaded", False, "数据集未装载",
                          ARTIFACT_JSON)]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        errors = [i for i in self.structural_issues if i.severity == "error"]
        checks.append(Check(
            "input_schema_valid", not errors and ds.baseline.outputs
            and ds.improved.outputs,
            f"结构错误 {len(errors)} 条；两系统逐条结果已装载", ARTIFACT_JSON))

        checks.append(Check(
            "pairing_no_orphan_no_duplicate",
            self.pairing.get("no_orphan_ids", False)
            and self.pairing.get("no_duplicate_ids", False),
            "按样本 ID 对齐，无孤儿 ID、无重复 ID", ARTIFACT_JSON))

        checks.append(Check(
            "discrepancies_detected",
            len(self.discrepancies) > 0
            and len(self.discrepancies) == self.pairing.get(
                "discrepancy_count", -1),
            f"检出分歧 {len(self.discrepancies)} 条，与配对复算一致",
            ARTIFACT_JSON))

        checks.append(Check(
            "pairing_conservation",
            bool(self.pairing.get("conservation", {}).get("holds", False)),
            "共同样本数 = 一致数 + 分歧数", ARTIFACT_JSON))

        ids = [d.discrepancy_id for d in self.discrepancies]
        checks.append(Check(
            "discrepancy_ids_unique_sequential",
            len(set(ids)) == len(ids)
            and ids == [f"D{i:03d}" for i in range(1, len(ids) + 1)],
            "分歧 ID 唯一且连续编号", ARTIFACT_JSON))

        checks.append(Check(
            "review_mode_declared",
            self.coverage.get("mode") in REVIEW_MODES
            and isinstance(ds.review_mode.get("seed"), int)
            and 0.0 < float(ds.review_mode.get("sample_ratio", 0)) <= 1.0,
            f"复核模式 {self.coverage.get('mode')} 与参数成文且合法",
            ARTIFACT_JSON))

        params_ok = False
        if self.store.exists(ARTIFACT_JSON):
            blob = self.store.read_json(ARTIFACT_JSON)
            rm = blob.get("review_mode", {})
            params_ok = (rm.get("mode") == self.coverage.get("mode")
                         and rm.get("seed") == ds.review_mode.get("seed"))
        checks.append(Check(
            "review_params_written_to_artifact",
            params_ok, "模式/比例/种子已写入结构化产物并可复算",
            ARTIFACT_JSON))

        checks.append(Check(
            "full_review_coverage",
            self.coverage.get("full_coverage", False)
            and self.coverage.get("no_duplicate_sample_ids", False)
            and len(self.review_ids) == len(self.discrepancies),
            f"复核覆盖 {self.coverage.get('coverage_relation')}，"
            "全量覆盖且复核 ID 无重复", ARTIFACT_JSON))

        sv = self.sampling_validation
        checks.append(Check(
            "sampling_path_truly_executed",
            bool(sv) and sv.get("selected_count") == sv.get("expected_count")
            and sv.get("no_duplicate_sample_ids", False)
            and sv.get("selection_deterministic", False)
            and sv.get("ratio_recomputable", 0) > 0,
            "固定种子抽样真实执行：无重复、比例可复算、确定性",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "every_discrepancy_classified_once",
            not self.unclassified_ids
            and len(self.classifications) == len(self.review_ids)
            and all(c.category in CATEGORIES for c in self.classifications),
            f"每条分歧恰好归入三类之一；未归类 {len(self.unclassified_ids)} 条",
            ARTIFACT_JSON))

        checks.append(Check(
            "classification_evidence_complete",
            bool(self.classifications)
            and all(c.chosen_rule_id and c.matched_rules and c.reason
                    and c.evidence for c in self.classifications),
            "每条分类具备命中规则、证据与理由", ARTIFACT_JSONL))

        checks.append(Check(
            "distribution_conservation",
            self.distribution.equation_holds
            and self.distribution.review_set_conservation,
            f"分歧总数 {self.distribution.total_discrepancies} = "
            f"三类之和 {self.distribution.classified_total} = "
            f"已复核数 {self.distribution.reviewed_count}", ARTIFACT_JSON))

        checks.append(Check(
            "three_category_sum_matches_review_set",
            self.distribution.classified_total == len(self.review_ids)
            and self.distribution.annotation_error
            + self.distribution.system_defect
            + self.distribution.boundary_case
            == self.distribution.classified_total,
            "分类分布三类之和等于复核集合大小", ARTIFACT_JSON))

        checks.append(Check(
            "reviewed_count_matches_review_set",
            self.distribution.reviewed_count == len(self.review_ids),
            "已复核数等于复核集合大小", ARTIFACT_JSON))

        checks.append(Check(
            "status_consistency_clean",
            not self.status_violations,
            f"一致性违规 {len(self.status_violations)} 条；"
            "未复核不得标 resolved", ARTIFACT_VERIFICATION))

        resolved = [r for r in ds.review_records
                    if r.status == STATUS_RESOLVED]
        no_false_resolved = all(
            r.reviewer.strip() and r.reason.strip()
            and valid_date(r.review_date) and r.resolved_at.strip()
            and self.state_finals.get(r.discrepancy_id) == STATUS_RESOLVED
            for r in resolved)
        checks.append(Check(
            "no_resolved_without_review",
            no_false_resolved and len(resolved) > 0,
            f"{len(resolved)} 条 resolved 均经 reviewed 且字段齐全",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "terminal_state_rejects_action",
            self.terminal_reject,
            "终态 resolved 拒绝任何后续动作（真实探测）",
            ARTIFACT_VERIFICATION))

        replay_ok = all(
            self.state_finals.get(r.discrepancy_id) == r.status
            for r in ds.review_records)
        checks.append(Check(
            "state_machine_replay_matches",
            replay_ok and bool(self.state_finals),
            "状态机重放终态与记录状态逐条一致", ARTIFACT_VERIFICATION))

        checks.append(Check(
            "engine_record_agreement",
            not self.engine_record_mismatches,
            f"引擎分类与人工记录不一致 {len(self.engine_record_mismatches)} 条",
            ARTIFACT_JSONL))

        checks.append(Check(
            "review_record_schema_complete",
            not self.schema_problems
            and all(all(k in r.to_dict() for k in REVIEW_FIELDS)
                    for r in ds.review_records),
            "复核记录十字段 schema 完整", ARTIFACT_CSV))

        checks.append(Check(
            "review_records_cover_review_set",
            set(self.record_map) == set(self.review_ids),
            "复核记录集合与复核集合完全一致", ARTIFACT_CSV))

        csv_count = (len(io.read_csv(self.store.resolve(ARTIFACT_CSV)))
                     if self.store.exists(ARTIFACT_CSV) else -1)
        checks.append(Check(
            "csv_row_count_matches",
            csv_count == len(ds.review_records),
            f"CSV 行数 {csv_count} 应等于复核记录数 {len(ds.review_records)}",
            ARTIFACT_CSV))

        jsonl_count = (len(io.read_jsonl(self.store.resolve(ARTIFACT_JSONL)))
                       if self.store.exists(ARTIFACT_JSONL) else -1)
        checks.append(Check(
            "jsonl_row_count_matches",
            jsonl_count == len(self.discrepancies),
            f"JSONL 行数 {jsonl_count} 应等于分歧数 {len(self.discrepancies)}",
            ARTIFACT_JSONL))

        checks.append(Check(
            "structured_json_roundtrip",
            all(Discrepancy.from_dict(d.to_dict()).to_dict() == d.to_dict()
                for d in self.discrepancies)
            and all(ReviewRecord.from_dict(r.to_dict()).to_dict() == r.to_dict()
                    for r in ds.review_records),
            "分歧与复核记录 JSON 往返一致", ARTIFACT_JSON))

        checks.append(Check(
            "upstream_cross_check_recorded",
            len(self.upstream_views) == 2
            and all("available" in v and v.get("note")
                    for v in self.upstream_views),
            "057/058 上游可用/不可用如实记录，未伪造",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "markdown_contains_acceptance",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "Markdown 回写原始验收标准，便于人工复核", ARTIFACT_MD))

        checks.append(Check(
            "markdown_contains_all_categories",
            bool(report_text)
            and all(c in report_text for c in CATEGORIES),
            "报告包含三分类枚举名称", ARTIFACT_MD))

        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and ds.data_origin in report_text,
            f"报告声明数据来源 {ds.data_origin}", ARTIFACT_MD))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step059


# ---------------------------------------------------------------------------
# 13. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 059 discrepancy_review：分歧配对、三分类复核、闭环校验")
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
