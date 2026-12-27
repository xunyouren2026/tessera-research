# -*- coding: utf-8 -*-
"""步骤 016/100 · title_abstract_screening（题录/摘要双阶段第一轮筛查）。

规格（来自项目根 steps_data.py，num=16，本模块不复写一份"看起来一样"的假规格）：
    职责  : 第一轮标题摘要筛选，记录纳入/排除理由
    输入  : 015 去重集 + 纳入排除标准
    输出  : 逐篇筛选决定 + 理由
    产物  : outputs/016_screening_ta.csv
    验收  : 每篇有 include/exclude 之一及理由；排除理由可归类统计

本模块做的是真实、有限、可复算的软件工作：把「双人独立标记 + 可解释的
纳入/排除规则引擎 + 题录→摘要两阶段流转 + 仲裁状态机 + PRISMA 计数守恒」
变成带 schema、带逐条理由、带一致性指标、带程序化验收的结构化记录。

两阶段语义（本步骤区别于单阶段筛查的核心）：
    阶段 1（题录 / title）：只用题名文本评估规则。命中排除规则 -> exclude；
        纳入加权分达到阈值 -> include；其余 -> maybe（进入阶段 2）。
    阶段 2（摘要 / abstract）：只有阶段 1 为 maybe 的记录进入，用题名+摘要
        文本再次评估；仍为 maybe 的记录即 PRISMA 意义下的「待定」pending。
    记录绑定：阶段 2 的 record_id 集合必须恰好等于阶段 1 的 maybe 集合，
        一一对应、不重不漏，绑定结果逐条写入产物。

一致性口径：
    Cohen's kappa 由两位筛查员的独立标记 labels 构造 2x2 列联表，
    真实计算观察一致率 po、边缘乘积期望一致率 pe、kappa=(po-pe)/(1-pe)；
    另给百分比一致率、kappa 大样本近似标准误与正态近似置信区间。

它明确不做、也绝不伪装做的事：
    * 不替研究者做语义级主观判断；规则引擎是关键词/字段命中，透明可复算，
      依赖的题名/摘要文本全部来自输入，程序不编造题录。
    * 不伪造双人标记、不代填筛查员标识；这些字段全部来自输入，缺输入即阻塞。
    * 不把「未仲裁分歧」偷偷抹平；状态机如实保留 pending / escalated 并记录。
    * 不把本地格式/计数校验说成已查证文献，不把合成自检材料冒充科研证据。
    * 不代替人工审批（requires_human=True）；程序只把记录推进到可复核状态，
      「已完成」须由研究者确认。

模块自包含：除执行框架 research_agent 外仅用标准库；文本规范化、指纹、
编辑距离、Jaro-Winkler、规则求值、Cohen's kappa、正态 CDF/PPF、PRISMA、
渲染、确定性自测均在本文件内联实现，可直接单跑：

    python 016_title_abstract_screening/s016_title_abstract_screening.py --self-test
    python 016_title_abstract_screening/s016_title_abstract_screening.py --selftest
    python -m research_agent run 016 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（016_title_abstract_screening/），不是包。
# 加入项目根，使 `python 016_title_abstract_screening/sNNN.py --self-test`
# 独立运行时仍能导入 research_agent 框架（与 001 标杆一致）。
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
# ---------------------------------------------------------------------------

STEP_NUM = 16
SLUG = "title_abstract_screening"

# 主产物名必须等于 spec_of(16).artifact_rel；自测里会做等价断言。
ARTIFACT_CSV = "016_screening_ta.csv"
ARTIFACT_JSON = "016_screening_ta.json"
ARTIFACT_REASONS = "016_reasons.json"
ARTIFACT_AGREEMENT = "016_agreement.json"
ARTIFACT_PRISMA = "016_prisma.json"
ARTIFACT_DISAGREEMENTS = "016_disagreements.csv"
ARTIFACT_VERIFICATION = "016_verification.json"
ARTIFACT_REPORT = "016_screening_report.md"
ARTIFACT_SELFTEST = "016_self_test.json"

INPUT_NAME = "016_input"

# 双人标记与终裁的二值集合；阶段判定额外的 maybe；PRISMA 三桶。
DECISIONS = frozenset({"include", "exclude"})
STAGE_DECISIONS = frozenset({"include", "exclude", "maybe"})
PRISMA_BUCKETS = frozenset({"include", "exclude", "pending"})
REVIEWER_LABELS = frozenset({"include", "exclude"})
KINDS = frozenset({"inclusion", "exclusion"})
CRITERION_FIELDS = frozenset({
    "title", "abstract", "any", "source_db", "venue", "doi", "year",
})
OPERATORS = frozenset({
    "contains_any", "contains_all", "not_contains_any", "equals", "in",
    "gte", "lte", "regex", "nonempty",
})

# 仲裁状态机的状态、动作与「未仲裁」态集合。
ADJUDICATION_STATES = ("not_required", "pending", "resolved", "escalated")
ADJUDICATION_ACTIONS = frozenset({"resolve", "escalate", ""})
UNADJUDICATED_STATES = frozenset({"pending", "escalated"})

REASON_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"
RULE_INSUFFICIENT = "RULE_INSUFFICIENT"
DEFAULT_MIN_INCLUSION_HITS = 2
DEFAULT_CONFIDENCE = 0.95
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 主产物 CSV 的固定列序：decision 与 reason 满足「每篇有决定及理由」验收。
CSV_FIELDS = (
    "record_id", "decision", "reason_code", "reason", "matched_criteria",
    "stage1_decision", "stage1_rule_id", "stage2_decision", "stage2_rule_id",
    "stage_binding_ok", "prisma_bucket", "machine_decision",
    "reviewer_a", "reviewer_b", "reviewer_a_id", "reviewer_b_id",
    "reviewer_independent", "agreement", "adjudication_state", "adjudicated",
    "needs_adjudication", "arbiter_id", "hit_explain", "reason_nonempty",
)

NONALNUM_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")
WHITESPACE_RE = re.compile(r"\s+")
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(10\.\d{4,9}/\S+)", re.IGNORECASE)
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
CRITERION_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
REASON_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
REVIEWER_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})

FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
FNV_MASK = 0xFFFFFFFFFFFFFFFF

# 仲裁状态机的合法转移表：终态只接受空动作（幂等），未决态接受三类动作。
_ADJ_TRANSITIONS: dict[str, dict[str, str]] = {
    "pending": {"resolve": "resolved", "escalate": "escalated", "": "pending"},
    "escalated": {"resolve": "resolved", "escalate": "escalated", "": "escalated"},
    "resolved": {"": "resolved"},
    "not_required": {"": "not_required"},
}


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」（6 个）
# ---------------------------------------------------------------------------


class ScreeningSchemaError(ValueError):
    """题录/标记输入结构不合规（记录字段、缺失、重复 id 等）。"""


class CriterionError(ValueError):
    """纳入/排除规则定义不合规（非法 kind/operator/field、空 id 等）。"""


class LabelError(ValueError):
    """双人标记标签非法或两列标签数量不一致。"""


class ReviewerIndependenceError(ValueError):
    """筛查员标识违反独立性约束（同一人/不在名册/标识为空）。"""


class StageTransitionError(ValueError):
    """题录→摘要两阶段流转或记录绑定不合法。"""


class AdjudicationStateError(ValueError):
    """仲裁状态机收到非法状态或非法动作。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证产物可往返
# ---------------------------------------------------------------------------


@dataclass
class Criterion:
    """一条纳入/排除规则。

    ``field_name`` 指定规则读取记录的哪个字段；``operator`` 与 ``terms`` /
    ``expected`` 共同决定命中逻辑；``reason_code`` 是命中后写入逐篇理由的
    可归类代码；``priority`` 越大越优先（排除规则优先于纳入规则）。
    """

    criterion_id: str = ""
    kind: str = "inclusion"
    field_name: str = "title"
    operator: str = "contains_any"
    terms: list[str] = field(default_factory=list)
    expected: str = ""
    weight: int = 0
    priority: int = 0
    reason_code: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "kind": self.kind,
            "field": self.field_name,
            "operator": self.operator,
            "terms": list(self.terms),
            "expected": self.expected,
            "weight": int(self.weight),
            "priority": int(self.priority),
            "reason_code": self.reason_code,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Criterion":
        terms = payload.get("terms", [])
        if isinstance(terms, str):
            terms = [t.strip() for t in terms.split(",") if t.strip()]
        return cls(
            criterion_id=str(payload.get("criterion_id", "")).strip(),
            kind=str(payload.get("kind", "inclusion")).strip().lower(),
            field_name=str(payload.get("field", payload.get("field_name", "title"))).strip().lower(),
            operator=str(payload.get("operator", "contains_any")).strip().lower(),
            terms=[str(t).strip() for t in terms],
            expected=str(payload.get("expected", "")).strip(),
            weight=int(payload.get("weight", 0)),
            priority=int(payload.get("priority", 0)),
            reason_code=str(payload.get("reason_code", "")).strip(),
            description=str(payload.get("description", "")).strip(),
        )

    @property
    def is_exclusion(self) -> bool:
        return self.kind == "exclusion"


@dataclass
class CriterionHit:
    """一次规则命中的可解释明细：命中哪条规则、哪个字段、哪些词、权重多少。"""

    criterion_id: str = ""
    kind: str = ""
    field_name: str = ""
    operator: str = ""
    matched_terms: list[str] = field(default_factory=list)
    weight: int = 0
    priority: int = 0
    reason_code: str = ""
    description: str = ""
    explain: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "kind": self.kind,
            "field_name": self.field_name,
            "operator": self.operator,
            "matched_terms": list(self.matched_terms),
            "weight": int(self.weight),
            "priority": int(self.priority),
            "reason_code": self.reason_code,
            "description": self.description,
            "explain": self.explain,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CriterionHit":
        return cls(
            criterion_id=str(payload.get("criterion_id", "")),
            kind=str(payload.get("kind", "")),
            field_name=str(payload.get("field_name", "")),
            operator=str(payload.get("operator", "")),
            matched_terms=[str(x) for x in payload.get("matched_terms", [])],
            weight=int(payload.get("weight", 0)),
            priority=int(payload.get("priority", 0)),
            reason_code=str(payload.get("reason_code", "")),
            description=str(payload.get("description", "")),
            explain=str(payload.get("explain", "")),
        )


@dataclass
class LiteratureRecord:
    """一篇待筛文献的输入记录。双人标记、筛查员标识、仲裁字段均来自输入。"""

    record_id: str = ""
    title: str = ""
    abstract: str = ""
    doi: str = ""
    year: int = 0
    venue: str = ""
    source_db: str = ""
    reviewer_a: str = ""
    reviewer_b: str = ""
    reviewer_a_id: str = ""
    reviewer_b_id: str = ""
    arbiter_id: str = ""
    adjudication_action: str = ""
    adjudication_note: str = ""
    adjudicated_decision: str = ""
    title_norm: str = ""
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title": self.title,
            "abstract": self.abstract,
            "doi": self.doi,
            "year": int(self.year),
            "venue": self.venue,
            "source_db": self.source_db,
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "reviewer_a_id": self.reviewer_a_id,
            "reviewer_b_id": self.reviewer_b_id,
            "arbiter_id": self.arbiter_id,
            "adjudication_action": self.adjudication_action,
            "adjudication_note": self.adjudication_note,
            "adjudicated_decision": self.adjudicated_decision,
            "title_norm": self.title_norm,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LiteratureRecord":
        raw_year = payload.get("year", 0)
        try:
            year = int(raw_year)
        except (TypeError, ValueError):
            year = 0
        return cls(
            record_id=str(payload.get("record_id", "")).strip(),
            title=str(payload.get("title", "")).strip(),
            abstract=str(payload.get("abstract", "")).strip(),
            doi=str(payload.get("doi", "")).strip(),
            year=year,
            venue=str(payload.get("venue", "")).strip(),
            source_db=str(payload.get("source_db", "")).strip(),
            reviewer_a=str(payload.get("reviewer_a", "")).strip().lower(),
            reviewer_b=str(payload.get("reviewer_b", "")).strip().lower(),
            reviewer_a_id=str(payload.get("reviewer_a_id", "")).strip(),
            reviewer_b_id=str(payload.get("reviewer_b_id", "")).strip(),
            arbiter_id=str(payload.get("arbiter_id", "")).strip(),
            adjudication_action=str(payload.get("adjudication_action", "")).strip().lower(),
            adjudication_note=str(payload.get("adjudication_note", "")).strip(),
            adjudicated_decision=str(payload.get("adjudicated_decision", "")).strip().lower(),
            title_norm=str(payload.get("title_norm", "")),
            fingerprint=str(payload.get("fingerprint", "")),
        )


@dataclass
class StageOutcome:
    """单个阶段（题录或摘要）的规则引擎判定及全部命中明细。"""

    stage: str = ""
    record_id: str = ""
    decision: str = "maybe"
    rule_id: str = ""
    reason_code: str = ""
    reason_text: str = ""
    hits: list[CriterionHit] = field(default_factory=list)
    weighted_inclusion: int = 0
    inclusion_hit_count: int = 0
    exclusion_hit_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "record_id": self.record_id,
            "decision": self.decision,
            "rule_id": self.rule_id,
            "reason_code": self.reason_code,
            "reason_text": self.reason_text,
            "hits": [h.to_dict() for h in self.hits],
            "weighted_inclusion": int(self.weighted_inclusion),
            "inclusion_hit_count": int(self.inclusion_hit_count),
            "exclusion_hit_count": int(self.exclusion_hit_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StageOutcome":
        return cls(
            stage=str(payload.get("stage", "")),
            record_id=str(payload.get("record_id", "")),
            decision=str(payload.get("decision", "maybe")),
            rule_id=str(payload.get("rule_id", "")),
            reason_code=str(payload.get("reason_code", "")),
            reason_text=str(payload.get("reason_text", "")),
            hits=[CriterionHit.from_dict(h) for h in payload.get("hits", [])],
            weighted_inclusion=int(payload.get("weighted_inclusion", 0)),
            inclusion_hit_count=int(payload.get("inclusion_hit_count", 0)),
            exclusion_hit_count=int(payload.get("exclusion_hit_count", 0)),
        )


@dataclass
class ScreeningDecision:
    """一篇文献的完整筛查记录：两阶段、规则桶、双人标记、仲裁、终裁与理由。"""

    record_id: str = ""
    title_stage: StageOutcome | None = None
    abstract_stage: StageOutcome | None = None
    stage_binding_ok: bool = False
    prisma_bucket: str = "pending"
    machine_decision: str = "exclude"
    reviewer_a: str = ""
    reviewer_b: str = ""
    reviewer_a_id: str = ""
    reviewer_b_id: str = ""
    reviewer_independent: bool = False
    agreement: bool = False
    adjudication_state: str = "not_required"
    adjudicated: bool = False
    needs_adjudication: bool = False
    arbiter_id: str = ""
    adjudication_action: str = ""
    adjudication_note: str = ""
    final_decision: str = ""
    reason_code: str = ""
    reason_text: str = ""
    matched_criteria: list[str] = field(default_factory=list)
    hit_explain: str = ""
    reason_nonempty: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title_stage": self.title_stage.to_dict() if self.title_stage else None,
            "abstract_stage": self.abstract_stage.to_dict() if self.abstract_stage else None,
            "stage_binding_ok": bool(self.stage_binding_ok),
            "prisma_bucket": self.prisma_bucket,
            "machine_decision": self.machine_decision,
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "reviewer_a_id": self.reviewer_a_id,
            "reviewer_b_id": self.reviewer_b_id,
            "reviewer_independent": bool(self.reviewer_independent),
            "agreement": bool(self.agreement),
            "adjudication_state": self.adjudication_state,
            "adjudicated": bool(self.adjudicated),
            "needs_adjudication": bool(self.needs_adjudication),
            "arbiter_id": self.arbiter_id,
            "adjudication_action": self.adjudication_action,
            "adjudication_note": self.adjudication_note,
            "final_decision": self.final_decision,
            "reason_code": self.reason_code,
            "reason_text": self.reason_text,
            "matched_criteria": list(self.matched_criteria),
            "hit_explain": self.hit_explain,
            "reason_nonempty": bool(self.reason_nonempty),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningDecision":
        t_raw = payload.get("title_stage")
        a_raw = payload.get("abstract_stage")
        return cls(
            record_id=str(payload.get("record_id", "")),
            title_stage=StageOutcome.from_dict(t_raw) if t_raw else None,
            abstract_stage=StageOutcome.from_dict(a_raw) if a_raw else None,
            stage_binding_ok=bool(payload.get("stage_binding_ok", False)),
            prisma_bucket=str(payload.get("prisma_bucket", "pending")),
            machine_decision=str(payload.get("machine_decision", "exclude")),
            reviewer_a=str(payload.get("reviewer_a", "")),
            reviewer_b=str(payload.get("reviewer_b", "")),
            reviewer_a_id=str(payload.get("reviewer_a_id", "")),
            reviewer_b_id=str(payload.get("reviewer_b_id", "")),
            reviewer_independent=bool(payload.get("reviewer_independent", False)),
            agreement=bool(payload.get("agreement", False)),
            adjudication_state=str(payload.get("adjudication_state", "not_required")),
            adjudicated=bool(payload.get("adjudicated", False)),
            needs_adjudication=bool(payload.get("needs_adjudication", False)),
            arbiter_id=str(payload.get("arbiter_id", "")),
            adjudication_action=str(payload.get("adjudication_action", "")),
            adjudication_note=str(payload.get("adjudication_note", "")),
            final_decision=str(payload.get("final_decision", "")),
            reason_code=str(payload.get("reason_code", "")),
            reason_text=str(payload.get("reason_text", "")),
            matched_criteria=[str(x) for x in payload.get("matched_criteria", [])],
            hit_explain=str(payload.get("hit_explain", "")),
            reason_nonempty=bool(payload.get("reason_nonempty", False)),
        )


@dataclass
class AgreementReport:
    """双人标记一致性：列联表、Cohen's kappa、po/pe、百分比一致率与置信区间。"""

    total: int = 0
    agreement_count: int = 0
    disagreement_count: int = 0
    categories: list[str] = field(default_factory=list)
    confusion: dict[str, dict[str, int]] = field(default_factory=dict)
    cohens_kappa: float = 0.0
    observed_agreement: float = 0.0
    expected_agreement: float = 0.0
    percent_agreement: float = 0.0
    kappa_standard_error: float = 0.0
    ci_low: float = 0.0
    ci_high: float = 0.0
    confidence: float = DEFAULT_CONFIDENCE
    formula: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": int(self.total),
            "agreement_count": int(self.agreement_count),
            "disagreement_count": int(self.disagreement_count),
            "categories": list(self.categories),
            "confusion": {a: dict(b) for a, b in self.confusion.items()},
            "cohens_kappa": float(self.cohens_kappa),
            "observed_agreement": float(self.observed_agreement),
            "expected_agreement": float(self.expected_agreement),
            "percent_agreement": float(self.percent_agreement),
            "kappa_standard_error": float(self.kappa_standard_error),
            "ci_low": float(self.ci_low),
            "ci_high": float(self.ci_high),
            "confidence": float(self.confidence),
            "formula": self.formula,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AgreementReport":
        confusion = {
            str(a): {str(b): int(v) for b, v in row.items()}
            for a, row in dict(payload.get("confusion", {})).items()
        }
        return cls(
            total=int(payload.get("total", 0)),
            agreement_count=int(payload.get("agreement_count", 0)),
            disagreement_count=int(payload.get("disagreement_count", 0)),
            categories=[str(x) for x in payload.get("categories", [])],
            confusion=confusion,
            cohens_kappa=float(payload.get("cohens_kappa", 0.0)),
            observed_agreement=float(payload.get("observed_agreement", 0.0)),
            expected_agreement=float(payload.get("expected_agreement", 0.0)),
            percent_agreement=float(payload.get("percent_agreement", 0.0)),
            kappa_standard_error=float(payload.get("kappa_standard_error", 0.0)),
            ci_low=float(payload.get("ci_low", 0.0)),
            ci_high=float(payload.get("ci_high", 0.0)),
            confidence=float(payload.get("confidence", DEFAULT_CONFIDENCE)),
            formula=str(payload.get("formula", "")),
        )


@dataclass
class PrismaCounts:
    """PRISMA 两阶段计数与三条守恒恒等式的校验结果。"""

    to_screen: int = 0
    stage1_include: int = 0
    stage1_exclude: int = 0
    stage1_maybe: int = 0
    stage2_include: int = 0
    stage2_exclude: int = 0
    stage2_maybe: int = 0
    included: int = 0
    excluded: int = 0
    pending: int = 0
    stage1_ok: bool = False
    stage2_ok: bool = False
    global_ok: bool = False
    conserved: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "to_screen": int(self.to_screen),
            "stage1_include": int(self.stage1_include),
            "stage1_exclude": int(self.stage1_exclude),
            "stage1_maybe": int(self.stage1_maybe),
            "stage2_include": int(self.stage2_include),
            "stage2_exclude": int(self.stage2_exclude),
            "stage2_maybe": int(self.stage2_maybe),
            "included": int(self.included),
            "excluded": int(self.excluded),
            "pending": int(self.pending),
            "stage1_ok": bool(self.stage1_ok),
            "stage2_ok": bool(self.stage2_ok),
            "global_ok": bool(self.global_ok),
            "conserved": bool(self.conserved),
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PrismaCounts":
        return cls(
            to_screen=int(payload.get("to_screen", 0)),
            stage1_include=int(payload.get("stage1_include", 0)),
            stage1_exclude=int(payload.get("stage1_exclude", 0)),
            stage1_maybe=int(payload.get("stage1_maybe", 0)),
            stage2_include=int(payload.get("stage2_include", 0)),
            stage2_exclude=int(payload.get("stage2_exclude", 0)),
            stage2_maybe=int(payload.get("stage2_maybe", 0)),
            included=int(payload.get("included", 0)),
            excluded=int(payload.get("excluded", 0)),
            pending=int(payload.get("pending", 0)),
            stage1_ok=bool(payload.get("stage1_ok", False)),
            stage2_ok=bool(payload.get("stage2_ok", False)),
            global_ok=bool(payload.get("global_ok", False)),
            conserved=bool(payload.get("conserved", False)),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class ScreeningDataset:
    """一次题录/摘要双阶段筛查的完整状态，供渲染与验收从产物复算。"""

    project_title: str = ""
    protocol: str = ""
    reference_date: str = ""
    source_label: str = ""
    reviewer_roster: list[str] = field(default_factory=list)
    min_inclusion_hits: int = DEFAULT_MIN_INCLUSION_HITS
    confidence: float = DEFAULT_CONFIDENCE
    criteria: list[Criterion] = field(default_factory=list)
    records: list[LiteratureRecord] = field(default_factory=list)
    title_outcomes: dict[str, StageOutcome] = field(default_factory=dict)
    abstract_outcomes: dict[str, StageOutcome] = field(default_factory=dict)
    bindings: dict[str, Any] = field(default_factory=dict)
    decisions: list[ScreeningDecision] = field(default_factory=list)
    agreement: AgreementReport | None = None
    prisma: PrismaCounts | None = None
    disagreements: list[dict[str, Any]] = field(default_factory=list)
    unadjudicated: list[dict[str, Any]] = field(default_factory=list)
    reason_categories: dict[str, dict[str, int]] = field(default_factory=dict)
    schema_issues: list[dict[str, str]] = field(default_factory=list)
    reason_violations: list[str] = field(default_factory=list)
    independence_violations: list[dict[str, str]] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    source_file: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "protocol": self.protocol,
            "reference_date": self.reference_date,
            "source_label": self.source_label,
            "reviewer_roster": list(self.reviewer_roster),
            "min_inclusion_hits": int(self.min_inclusion_hits),
            "confidence": float(self.confidence),
            "criteria": [c.to_dict() for c in self.criteria],
            "records": [r.to_dict() for r in self.records],
            "title_outcomes": {k: v.to_dict() for k, v in self.title_outcomes.items()},
            "abstract_outcomes": {k: v.to_dict() for k, v in self.abstract_outcomes.items()},
            "bindings": dict(self.bindings),
            "decisions": [d.to_dict() for d in self.decisions],
            "agreement": self.agreement.to_dict() if self.agreement else None,
            "prisma": self.prisma.to_dict() if self.prisma else None,
            "disagreements": [dict(x) for x in self.disagreements],
            "unadjudicated": [dict(x) for x in self.unadjudicated],
            "reason_categories": {k: dict(v) for k, v in self.reason_categories.items()},
            "schema_issues": [dict(x) for x in self.schema_issues],
            "reason_violations": list(self.reason_violations),
            "independence_violations": [dict(x) for x in self.independence_violations],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "source_file": self.source_file,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningDataset":
        agr = payload.get("agreement")
        pri = payload.get("prisma")
        t_out = {
            str(k): StageOutcome.from_dict(v)
            for k, v in dict(payload.get("title_outcomes", {})).items()
        }
        a_out = {
            str(k): StageOutcome.from_dict(v)
            for k, v in dict(payload.get("abstract_outcomes", {})).items()
        }
        cats = {
            str(k): {str(kk): int(vv) for kk, vv in dict(v).items()}
            for k, v in dict(payload.get("reason_categories", {})).items()
        }
        return cls(
            project_title=str(payload.get("project_title", "")),
            protocol=str(payload.get("protocol", "")),
            reference_date=str(payload.get("reference_date", "")),
            source_label=str(payload.get("source_label", "")),
            reviewer_roster=[str(x) for x in payload.get("reviewer_roster", [])],
            min_inclusion_hits=int(payload.get("min_inclusion_hits", DEFAULT_MIN_INCLUSION_HITS)),
            confidence=float(payload.get("confidence", DEFAULT_CONFIDENCE)),
            criteria=[Criterion.from_dict(c) for c in payload.get("criteria", [])],
            records=[LiteratureRecord.from_dict(r) for r in payload.get("records", [])],
            title_outcomes=t_out,
            abstract_outcomes=a_out,
            bindings=dict(payload.get("bindings", {})),
            decisions=[ScreeningDecision.from_dict(d) for d in payload.get("decisions", [])],
            agreement=AgreementReport.from_dict(agr) if agr else None,
            prisma=PrismaCounts.from_dict(pri) if pri else None,
            disagreements=[dict(x) for x in payload.get("disagreements", [])],
            unadjudicated=[dict(x) for x in payload.get("unadjudicated", [])],
            reason_categories=cats,
            schema_issues=[dict(x) for x in payload.get("schema_issues", [])],
            reason_violations=[str(x) for x in payload.get("reason_violations", [])],
            independence_violations=[dict(x) for x in payload.get("independence_violations", [])],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            source_file=str(payload.get("source_file", "")),
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、指纹与相似度（全部内联真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠任意 Unicode 空白为单个 ASCII 空格。"""
    return WHITESPACE_RE.sub(" ", str(text if text is not None else "")).strip()


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，用于标题指纹比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text: Any) -> str:
    """关键词命中用的规范化：折叠 -> 小写 -> 非字母数字/非 CJK 转空格。"""
    folded = fold_unicode(text).lower()
    return normalize_whitespace(NONALNUM_RE.sub(" ", folded))


def tokenize(text: Any) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按词切。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    buffer: list[str] = []
    for char in folded:
        if CJK_RE.match(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum():
            buffer.append(char)
        elif buffer:
            tokens.append("".join(buffer))
            buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return tokens


def slugify(text: Any, *, max_length: int = 60) -> str:
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def fnv1a_hex(text: Any) -> str:
    """标题/文本的 FNV-1a 64 位十六进制指纹，作为无 DOI 时的稳定判重键。"""
    digest = FNV_OFFSET
    for byte in str(text).encode("utf-8"):
        digest ^= byte
        digest = (digest * FNV_PRIME) & FNV_MASK
    return f"{digest:016x}"


def levenshtein(left: Any, right: Any) -> int:
    """标准动态规划编辑距离，空间优化到 O(min(m,n))。"""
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


def normalized_similarity(left: Any, right: Any) -> float:
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度，匹配窗口为 floor(max_len/2)-1。"""
    s1, s2 = str(left), str(right)
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    if len1 == 0 or len2 == 0:
        return 0.0
    window = max(0, max(len1, len2) // 2 - 1)
    flags1 = [False] * len1
    flags2 = [False] * len2
    matches = 0
    for i, ch in enumerate(s1):
        low = max(0, i - window)
        high = min(i + window + 1, len2)
        for j in range(low, high):
            if not flags2[j] and s2[j] == ch:
                flags1[i] = True
                flags2[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    seq1 = [s1[i] for i in range(len1) if flags1[i]]
    seq2 = [s2[j] for j in range(len2) if flags2[j]]
    transpositions = sum(1 for x, y in zip(seq1, seq2) if x != y) / 2.0
    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: Any, right: Any, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对最长 4 字符共同前缀加权。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for x, y in zip(str(left)[:4], str(right)[:4]):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def parse_doi(raw: Any) -> str:
    """从多种写法抽出规范化 DOI，失败返回空字符串。"""
    text = normalize_whitespace(raw).rstrip(".,;)")
    prefixed = DOI_PREFIX_RE.search(text)
    if prefixed:
        text = prefixed.group(1).rstrip(".,;)")
    if text.lower().startswith("doi:"):
        text = text[4:].strip()
    if DOI_PATTERN.match(text) and not CJK_RE.search(text):
        return text.lower()
    return ""


def normalize_year(value: Any) -> int:
    """把年份字段解析为整数，非法返回 0。"""
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return parsed if YEAR_RE.match(str(parsed)) else 0


def phrase_in_text(phrase: Any, text: Any) -> bool:
    """在规范化文本里做带边界的短语命中，避免 'ner' 命中 'manner'。"""
    needle = normalize_text(phrase)
    haystack = normalize_text(text)
    if not needle or not haystack:
        return False
    padded = f" {haystack} "
    return (f" {needle} " in padded) or (needle == haystack)


def to_number(value: Any) -> float | None:
    """把字段值解析为 float，失败返回 None（用于 gte/lte 规则）。"""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 4. 数值内核：正态 CDF / PPF（纯标准库，二分求逆）
# ---------------------------------------------------------------------------


def normal_cdf(x: float) -> float:
    """标准正态累积分布，用 math.erf 精确实现。"""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def normal_ppf(p: float) -> float:
    """标准正态分位数：在 [-8, 8] 上二分求 normal_cdf 的逆。"""
    if not 0.0 < p < 1.0:
        raise ValueError(f"分位数概率须在 (0,1)，收到 {p!r}")
    low, high = -8.0, 8.0
    for _ in range(80):
        mid = (low + high) / 2.0
        if normal_cdf(mid) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


# ---------------------------------------------------------------------------
# 5. 可解释的纳入/排除规则引擎
# ---------------------------------------------------------------------------


def record_field_values(record: LiteratureRecord, stage: str) -> dict[str, str]:
    """按阶段给出规则可读的字段值。

    阶段 1（题录）强制把 abstract 置空、any 退化为题名，确保「只看题名」；
    阶段 2（摘要）使用完整题名 + 摘要。source_db/venue/doi/year 与阶段无关。
    """
    title = record.title
    abstract = record.abstract if stage == "abstract" else ""
    any_text = normalize_whitespace(title + " " + abstract)
    return {
        "title": title,
        "abstract": abstract,
        "any": any_text,
        "source_db": record.source_db,
        "venue": record.venue,
        "doi": record.doi,
        "year": str(record.year),
    }


def evaluate_criterion(criterion: Criterion,
                       values: Mapping[str, str]) -> CriterionHit | None:
    """对单条规则求值，命中返回可解释明细，未命中返回 None。

    支持 9 种 operator：contains_any / contains_all / not_contains_any /
    equals / in / gte / lte / regex / nonempty。所有命中都记录 matched_terms
    与 explain，保证理由字段可复核。
    """
    text = str(values.get(criterion.field_name, ""))
    terms = [str(t) for t in criterion.terms]
    matched: list[str] = []
    hit = False
    explain = ""

    if criterion.operator == "contains_any":
        matched = [t for t in terms if phrase_in_text(t, text)]
        hit = bool(matched)
        explain = f"任一主题词命中：{', '.join(matched) or '无'}"
    elif criterion.operator == "contains_all":
        every = all(phrase_in_text(t, text) for t in terms) if terms else False
        hit = every
        matched = list(terms) if every else []
        explain = f"全部主题词命中={every}（要求 {terms}）"
    elif criterion.operator == "not_contains_any":
        present = [t for t in terms if phrase_in_text(t, text)]
        hit = not present and bool(terms)
        matched = []
        explain = f"命中词={present or '无'}；不含任一排除词时成立"
    elif criterion.operator == "equals":
        expected = str(criterion.expected).strip()
        hit = normalize_text(text) == normalize_text(expected) and bool(expected)
        matched = [expected] if hit else []
        explain = f"字段值规范化后等于 {expected!r}：{hit}"
    elif criterion.operator == "in":
        lowered = text.strip().lower()
        options = [t.strip().lower() for t in terms]
        hit = bool(lowered) and lowered in options
        matched = [text] if hit else []
        explain = f"字段值 {lowered!r} 属于 {options}：{hit}"
    elif criterion.operator == "gte":
        lhs, rhs = to_number(text), to_number(criterion.expected or (terms[0] if terms else ""))
        hit = lhs is not None and rhs is not None and lhs >= rhs
        matched = [text] if hit else []
        explain = f"数值比较 {text} >= {criterion.expected}：{hit}"
    elif criterion.operator == "lte":
        lhs, rhs = to_number(text), to_number(criterion.expected or (terms[0] if terms else ""))
        hit = lhs is not None and rhs is not None and lhs <= rhs
        matched = [text] if hit else []
        explain = f"数值比较 {text} <= {criterion.expected}：{hit}"
    elif criterion.operator == "regex":
        pattern = criterion.expected or (terms[0] if terms else "")
        try:
            found = re.search(pattern, text, re.IGNORECASE) if pattern else None
        except re.error:
            found = None
        hit = found is not None
        matched = [found.group(0)] if found else []
        explain = f"正则 {pattern!r} 匹配：{hit}"
    elif criterion.operator == "nonempty":
        hit = bool(text.strip())
        matched = [criterion.field_name] if hit else []
        explain = f"字段 {criterion.field_name} 非空：{hit}"
    else:
        raise CriterionError(f"未知 operator {criterion.operator!r}")

    if not hit:
        return None
    return CriterionHit(
        criterion_id=criterion.criterion_id,
        kind=criterion.kind,
        field_name=criterion.field_name,
        operator=criterion.operator,
        matched_terms=matched,
        weight=int(criterion.weight),
        priority=int(criterion.priority),
        reason_code=criterion.reason_code,
        description=criterion.description,
        explain=explain,
    )


def build_stage_reason(stage: str, decision: str, rule_id: str,
                       decisive: CriterionHit | None,
                       all_hits: Sequence[CriterionHit],
                       weighted: int, min_hits: int) -> str:
    """把一次阶段判定展开成人类可读、可复核的理由文字（恒非空）。"""
    parts: list[str] = [f"阶段[{stage}]判定={decision}，决定性规则={rule_id}。"]
    parts.append(f"命中规则清单：{', '.join(h.criterion_id for h in all_hits) or '无'}。")
    for hit in all_hits:
        parts.append(
            f"  - {hit.criterion_id}({hit.kind}/{hit.operator}/{hit.field_name}) "
            f"命中词={hit.matched_terms or '无'} 权重={hit.weight} "
            f"说明={hit.explain}；")
    if decisive is not None:
        parts.append(f"决定性规则 {decisive.criterion_id} 的 reason_code="
                     f"{decisive.reason_code}，依据：{decisive.explain}。")
    parts.append(f"纳入加权分={weighted}，纳入阈值={min_hits}。")
    if decision == "exclude":
        parts.append("排除规则优先级高于纳入规则，故本阶段判为排除。")
    elif decision == "include":
        parts.append("未命中任何排除规则且纳入加权分达到阈值，故本阶段判为纳入。")
    else:
        parts.append("未命中排除规则且纳入证据不足，故判为 maybe（进入下一阶段或待定）。")
    return " ".join(parts)


def decide_stage(criteria: Sequence[Criterion], values: Mapping[str, str],
                 min_hits: int, stage: str, record_id: str) -> StageOutcome:
    """规则引擎核心：评估全部规则 -> 排除优先 -> 纳入阈值 -> 否则 maybe。"""
    hits: list[CriterionHit] = []
    for criterion in criteria:
        outcome = evaluate_criterion(criterion, values)
        if outcome is not None:
            hits.append(outcome)
    exclusion = [h for h in hits if h.kind == "exclusion"]
    inclusion = [h for h in hits if h.kind == "inclusion"]
    weighted = sum(h.weight for h in inclusion)

    if exclusion:
        decisive = sorted(exclusion, key=lambda h: (-h.priority, h.criterion_id))[0]
        decision = "exclude"
        rule_id = decisive.criterion_id
        reason_code = decisive.reason_code
    elif weighted >= min_hits:
        decisive = sorted(inclusion, key=lambda h: (-h.priority, h.criterion_id))[0]
        decision = "include"
        rule_id = decisive.criterion_id
        reason_code = decisive.reason_code
    else:
        decisive = None
        decision = "maybe"
        rule_id = RULE_INSUFFICIENT
        reason_code = REASON_INSUFFICIENT

    reason_text = build_stage_reason(stage, decision, rule_id, decisive,
                                     hits, weighted, min_hits)
    return StageOutcome(
        stage=stage,
        record_id=record_id,
        decision=decision,
        rule_id=rule_id,
        reason_code=reason_code,
        reason_text=reason_text,
        hits=list(hits),
        weighted_inclusion=weighted,
        inclusion_hit_count=len(inclusion),
        exclusion_hit_count=len(exclusion),
    )


# ---------------------------------------------------------------------------
# 6. 两阶段流转与记录绑定
# ---------------------------------------------------------------------------


def screen_title_stage(records: Sequence[LiteratureRecord],
                       criteria: Sequence[Criterion],
                       min_hits: int) -> dict[str, StageOutcome]:
    """阶段 1：逐条用题名文本判定，返回 record_id -> StageOutcome。"""
    outcomes: dict[str, StageOutcome] = {}
    for record in records:
        values = record_field_values(record, "title")
        outcomes[record.record_id] = decide_stage(
            criteria, values, min_hits, "title", record.record_id)
    return outcomes


def screen_abstract_stage(records: Sequence[LiteratureRecord],
                          criteria: Sequence[Criterion], min_hits: int,
                          title_outcomes: Mapping[str, StageOutcome]
                          ) -> dict[str, StageOutcome]:
    """阶段 2：仅阶段 1 判为 maybe 的记录进入，用题名+摘要判定。

    非 maybe 的记录不产生阶段 2 结果，从而在结构上固化「两阶段流转」。
    """
    outcomes: dict[str, StageOutcome] = {}
    for record in records:
        prior = title_outcomes.get(record.record_id)
        if prior is None:
            raise StageTransitionError(
                f"记录 {record.record_id} 缺阶段 1 判定，无法流转到阶段 2")
        if prior.decision != "maybe":
            continue
        values = record_field_values(record, "abstract")
        outcomes[record.record_id] = decide_stage(
            criteria, values, min_hits, "abstract", record.record_id)
    return outcomes


def bind_stages(records: Sequence[LiteratureRecord],
                title_outcomes: Mapping[str, StageOutcome],
                abstract_outcomes: Mapping[str, StageOutcome]
                ) -> dict[str, Any]:
    """记录绑定：阶段 2 集合必须恰好等于阶段 1 maybe 集合，逐条可核对。"""
    maybe_ids = {
        rid for rid, out in title_outcomes.items() if out.decision == "maybe"
    }
    abstract_ids = set(abstract_outcomes)
    all_ids = {r.record_id for r in records}
    violations: list[str] = []
    for rid in sorted(maybe_ids - abstract_ids):
        violations.append(f"阶段1 maybe 记录 {rid} 未进入阶段2")
    for rid in sorted(abstract_ids - maybe_ids):
        violations.append(f"非 maybe 记录 {rid} 违规进入阶段2")
    for rid in sorted(all_ids - set(title_outcomes)):
        violations.append(f"记录 {rid} 缺阶段1判定")
    for rid, out in abstract_outcomes.items():
        if out.record_id != rid:
            violations.append(f"阶段2 键 {rid} 与 outcome.record_id={out.record_id} 不一致")
        if out.stage != "abstract":
            violations.append(f"记录 {rid} 阶段2 stage 标记错误：{out.stage}")
    return {
        "ok": not violations,
        "violations": violations,
        "total_records": len(all_ids),
        "maybe_ids": sorted(maybe_ids),
        "abstract_ids": sorted(abstract_ids),
        "bound_count": len(maybe_ids & abstract_ids),
    }


def prisma_bucket_for(title_outcome: StageOutcome,
                      abstract_outcome: StageOutcome | None) -> str:
    """把两阶段结果映射到 PRISMA 三桶：include / exclude / pending。"""
    if title_outcome.decision == "include":
        return "include"
    if title_outcome.decision == "exclude":
        return "exclude"
    if abstract_outcome is None:
        return "pending"
    if abstract_outcome.decision == "include":
        return "include"
    if abstract_outcome.decision == "exclude":
        return "exclude"
    return "pending"


def machine_decision_for(bucket: str) -> str:
    """规则引擎的二值暂定决定，供未仲裁分歧作可复算兜底。"""
    return "include" if bucket == "include" else "exclude"


# ---------------------------------------------------------------------------
# 7. 双人标记一致性：列联表 / Cohen's kappa / 百分比一致率 / 置信区间
# ---------------------------------------------------------------------------


def confusion_matrix(labels_a: Sequence[str], labels_b: Sequence[str],
                     categories: Sequence[str]) -> dict[str, dict[str, int]]:
    """构造两位筛查员的平方列联表；长度不一致或标签非法直接报错。"""
    if len(labels_a) != len(labels_b):
        raise LabelError("两位筛查员的标记数量不一致")
    matrix = {a: {b: 0 for b in categories} for a in categories}
    for a, b in zip(labels_a, labels_b):
        if a not in matrix or b not in matrix:
            raise LabelError(
                f"标记 {a!r}/{b!r} 不在允许集合 {list(categories)}")
        matrix[a][b] += 1
    return matrix


def matrix_marginals(matrix: Mapping[str, Mapping[str, int]],
                     categories: Sequence[str]) -> tuple[dict[str, int], dict[str, int]]:
    """列联表的行/列边缘计数，用于期望一致率 pe。"""
    row = {c: sum(matrix[c].values()) for c in categories}
    col = {c: sum(matrix[r][c] for r in categories) for c in categories}
    return row, col


def po_pe_from_matrix(matrix: Mapping[str, Mapping[str, int]],
                      categories: Sequence[str]) -> tuple[float, float, int]:
    """观察一致率 po 与边缘乘积期望一致率 pe；返回 (po, pe, n)。"""
    n = sum(sum(row.values()) for row in matrix.values())
    if n == 0:
        return 0.0, 0.0, 0
    row, col = matrix_marginals(matrix, categories)
    po = sum(matrix[c][c] for c in categories) / n
    pe = sum(row[c] * col[c] for c in categories) / (n * n)
    return po, pe, n


def cohens_kappa_from_matrix(matrix: Mapping[str, Mapping[str, int]],
                             categories: Sequence[str]) -> tuple[float, float, float]:
    """从列联表真实计算 (kappa, po, pe)；pe→1 时按约定返回 1 或 0。"""
    po, pe, n = po_pe_from_matrix(matrix, categories)
    if n == 0:
        return 0.0, 0.0, 0.0
    if pe >= 1.0 - 1e-12:
        kappa = 1.0 if po >= 1.0 - 1e-12 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)
    return kappa, po, pe


def cohens_kappa(labels_a: Sequence[str], labels_b: Sequence[str],
                 categories: Sequence[str]) -> tuple[float, float, float]:
    """从双人标记序列计算 Cohen's kappa，返回 (kappa, po, pe)。"""
    matrix = confusion_matrix(labels_a, labels_b, categories)
    return cohens_kappa_from_matrix(matrix, categories)


def percent_agreement(labels_a: Sequence[str], labels_b: Sequence[str]) -> float:
    """百分比一致率：逐条相等的比例。"""
    if len(labels_a) != len(labels_b):
        raise LabelError("两位筛查员的标记数量不一致")
    n = len(labels_a)
    if n == 0:
        return 0.0
    return sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n


def kappa_asymptotic_se(labels_a: Sequence[str], labels_b: Sequence[str],
                        categories: Sequence[str]) -> float:
    """Cohen's kappa 的大样本近似标准误（Flack 简化式，非精确方差）。

    se = sqrt( po*(1-po) / (n*(1-pe)^2) )；pe→1 时返回 0（区间退化）。
    该近似只用于产出一个可复算、如实标注为近似的区间，不冒充精确推断。
    """
    matrix = confusion_matrix(labels_a, labels_b, categories)
    po, pe, n = po_pe_from_matrix(matrix, categories)
    if n == 0 or pe >= 1.0 - 1e-12:
        return 0.0
    variance = po * (1.0 - po) / (n * (1.0 - pe) ** 2)
    return math.sqrt(max(0.0, variance))


def kappa_confidence_interval(kappa: float, se: float,
                              confidence: float = DEFAULT_CONFIDENCE
                              ) -> tuple[float, float]:
    """正态近似的 kappa 置信区间，分位数由 normal_ppf 真实求逆得到。"""
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"置信度须在 (0,1)，收到 {confidence!r}")
    z = normal_ppf(1.0 - (1.0 - confidence) / 2.0)
    return kappa - z * se, kappa + z * se


def agreement_report(records: Sequence[LiteratureRecord],
                     categories: Sequence[str] = ("include", "exclude"),
                     confidence: float = DEFAULT_CONFIDENCE) -> AgreementReport:
    """汇总双人一致性：列联表、kappa、po/pe、百分比一致率、近似区间。"""
    labels_a = [r.reviewer_a for r in records]
    labels_b = [r.reviewer_b for r in records]
    matrix = confusion_matrix(labels_a, labels_b, categories)
    kappa, po, pe = cohens_kappa_from_matrix(matrix, categories)
    pa = percent_agreement(labels_a, labels_b)
    se = kappa_asymptotic_se(labels_a, labels_b, categories)
    lo, hi = kappa_confidence_interval(kappa, se, confidence)
    agree_n = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    return AgreementReport(
        total=len(records),
        agreement_count=agree_n,
        disagreement_count=len(records) - agree_n,
        categories=list(categories),
        confusion={a: dict(row) for a, row in matrix.items()},
        cohens_kappa=round(kappa, 6),
        observed_agreement=round(po, 6),
        expected_agreement=round(pe, 6),
        percent_agreement=round(pa, 6),
        kappa_standard_error=round(se, 6),
        ci_low=round(lo, 6),
        ci_high=round(hi, 6),
        confidence=float(confidence),
        formula="kappa=(po-pe)/(1-pe); po=diag/n; "
                "pe=sum(row[c]*col[c])/n^2; se≈sqrt(po(1-po)/(n(1-pe)^2))",
    )


# ---------------------------------------------------------------------------
# 8. 分歧清单与仲裁状态机（含未仲裁检测）
# ---------------------------------------------------------------------------


def initial_adjudication_state(agreement: bool) -> str:
    """一致 -> not_required；分歧 -> pending（待仲裁）。"""
    return "not_required" if agreement else "pending"


def transition_adjudication_state(current: str, action: str) -> str:
    """状态机合法转移；终态不接受非空动作，未知动作归为保持/待办。"""
    if current not in _ADJ_TRANSITIONS:
        raise AdjudicationStateError(f"未知仲裁状态 {current!r}")
    # 终态判定必须用原始动作：未知动作若先被归一化成空串，
    # 会把「终态收到 escalate」误判为幂等空动作而漏报错。
    if current in ("resolved", "not_required") and action != "":
        raise AdjudicationStateError(
            f"终态 {current!r} 不接受动作 {action!r}")
    table = _ADJ_TRANSITIONS[current]
    normalized = action if action in table else ""
    target = table.get(normalized)
    if target is None:
        raise AdjudicationStateError(
            f"状态 {current!r} 无动作 {normalized!r} 的转移")
    return target


def resolve_disagreement(record: LiteratureRecord, machine_decision: str,
                         roster: Sequence[str]) -> dict[str, Any]:
    """把一条分歧推过状态机，返回终裁、状态、是否闭环等字段。

    只有「resolve 动作 + 合法仲裁员 + 合法仲裁决定」才把状态推进到
    resolved 并视为闭环；否则如实回到 pending / escalated 并标记需人工复核。
    """
    initial = initial_adjudication_state(False)
    action = record.adjudication_action.strip().lower()
    state = transition_adjudication_state(initial, action)
    arbiter_ok = bool(record.arbiter_id) and record.arbiter_id in set(roster)
    decision_ok = record.adjudicated_decision in DECISIONS
    adjudicated = False
    needs = False
    final = machine_decision
    if state == "resolved" and arbiter_ok and decision_ok:
        adjudicated = True
        final = record.adjudicated_decision
    else:
        if state == "resolved":
            state = "pending"
        needs = True
    return {
        "state": state,
        "adjudicated": adjudicated,
        "needs_adjudication": needs,
        "final_decision": final,
        "arbiter_id": record.arbiter_id,
        "action": action,
    }


def build_screening_decision(record: LiteratureRecord,
                             title_outcome: StageOutcome,
                             abstract_outcome: StageOutcome | None,
                             binding_ok: bool,
                             roster: Sequence[str]) -> ScreeningDecision:
    """汇总一条文献的两阶段、规则桶、双人标记、仲裁与逐条可解释理由。"""
    bucket = prisma_bucket_for(title_outcome, abstract_outcome)
    machine = machine_decision_for(bucket)
    agreement = record.reviewer_a == record.reviewer_b
    decisive = title_outcome if title_outcome.decision != "maybe" else (
        abstract_outcome or title_outcome)

    if agreement:
        state = initial_adjudication_state(True)
        adjudicated = False
        needs = False
        final = record.reviewer_a
        arbiter_used = ""
        action_used = ""
    else:
        block = resolve_disagreement(record, machine, roster)
        state = str(block["state"])
        adjudicated = bool(block["adjudicated"])
        needs = bool(block["needs_adjudication"])
        final = str(block["final_decision"])
        arbiter_used = str(block["arbiter_id"])
        action_used = str(block["action"])

    parts = [decisive.reason_text]
    if not agreement:
        parts.append(
            f"双人标记分歧（筛查员A={record.reviewer_a}/筛查员B={record.reviewer_b}）；"
            f"仲裁状态={state}；仲裁员={arbiter_used or '未指定'}；"
            f"动作={action_used or '无'}；终裁={final}；"
            f"仲裁依据={record.adjudication_note or '未提供'}。")
    if bucket == "pending":
        parts.append("规则两阶段仍判为待定（证据不足），该篇计入 PRISMA 待定桶，"
                     "终裁为当前暂定决定，需研究者补充信息后复核。")
    reason_text = " ".join(parts)
    matched = [h.criterion_id for h in decisive.hits]
    return ScreeningDecision(
        record_id=record.record_id,
        title_stage=title_outcome,
        abstract_stage=abstract_outcome,
        stage_binding_ok=bool(binding_ok),
        prisma_bucket=bucket,
        machine_decision=machine,
        reviewer_a=record.reviewer_a,
        reviewer_b=record.reviewer_b,
        reviewer_a_id=record.reviewer_a_id,
        reviewer_b_id=record.reviewer_b_id,
        reviewer_independent=True,
        agreement=agreement,
        adjudication_state=state,
        adjudicated=adjudicated,
        needs_adjudication=needs,
        arbiter_id=arbiter_used,
        adjudication_action=action_used,
        adjudication_note=record.adjudication_note,
        final_decision=final,
        reason_code=decisive.reason_code,
        reason_text=reason_text,
        matched_criteria=matched,
        hit_explain=decisive.reason_text,
        reason_nonempty=bool(reason_text.strip()),
    )


def detect_disagreements(decisions: Sequence[ScreeningDecision]
                         ) -> list[dict[str, Any]]:
    """列出全部双人分歧，含双标签、规则决定、终裁与仲裁状态。"""
    rows: list[dict[str, Any]] = []
    for decision in decisions:
        if decision.agreement:
            continue
        rows.append({
            "record_id": decision.record_id,
            "reviewer_a": decision.reviewer_a,
            "reviewer_b": decision.reviewer_b,
            "reviewer_a_id": decision.reviewer_a_id,
            "reviewer_b_id": decision.reviewer_b_id,
            "machine_decision": decision.machine_decision,
            "prisma_bucket": decision.prisma_bucket,
            "adjudication_state": decision.adjudication_state,
            "adjudicated": decision.adjudicated,
            "needs_adjudication": decision.needs_adjudication,
            "arbiter_id": decision.arbiter_id,
            "final_decision": decision.final_decision,
            "reason_code": decision.reason_code,
        })
    return rows


def find_unadjudicated(decisions: Sequence[ScreeningDecision]
                       ) -> list[dict[str, Any]]:
    """未仲裁检测：状态处于 pending / escalated 的分歧，逐条列出。"""
    rows: list[dict[str, Any]] = []
    for decision in decisions:
        if decision.agreement:
            continue
        if decision.adjudication_state not in UNADJUDICATED_STATES:
            continue
        rows.append({
            "record_id": decision.record_id,
            "adjudication_state": decision.adjudication_state,
            "needs_adjudication": decision.needs_adjudication,
            "final_decision": decision.final_decision,
        })
    return rows


# ---------------------------------------------------------------------------
# 9. schema / 独立性 / 理由非空 / 理由归类校验
# ---------------------------------------------------------------------------


def validate_criteria(criteria: Sequence[Criterion]) -> list[dict[str, str]]:
    """逐条校验规则定义；返回 error/warning 列表，error 会阻塞产出。"""
    issues: list[dict[str, str]] = []
    seen: set[str] = set()
    if not criteria:
        issues.append({"path": "criteria", "severity": "error",
                       "message": "缺少任何纳入/排除规则"})
    for index, criterion in enumerate(criteria):
        path = f"criteria[{index}].{criterion.criterion_id or '?'}"
        if not criterion.criterion_id or not CRITERION_ID_RE.match(criterion.criterion_id):
            issues.append({"path": path, "severity": "error",
                           "message": "规则 id 为空或格式非法"})
        if criterion.criterion_id in seen:
            issues.append({"path": path, "severity": "error",
                           "message": f"规则 id 重复：{criterion.criterion_id}"})
        seen.add(criterion.criterion_id)
        if criterion.kind not in KINDS:
            issues.append({"path": path, "severity": "error",
                           "message": f"非法 kind {criterion.kind!r}"})
        if criterion.field_name not in CRITERION_FIELDS:
            issues.append({"path": path, "severity": "error",
                           "message": f"非法 field {criterion.field_name!r}"})
        if criterion.operator not in OPERATORS:
            issues.append({"path": path, "severity": "error",
                           "message": f"非法 operator {criterion.operator!r}"})
        if not criterion.reason_code or not REASON_CODE_RE.match(criterion.reason_code):
            issues.append({"path": path, "severity": "error",
                           "message": "reason_code 为空或格式非法（须大写下划线）"})
        needs_terms = criterion.operator in {
            "contains_any", "contains_all", "not_contains_any", "in"}
        if needs_terms and not criterion.terms:
            issues.append({"path": path, "severity": "error",
                           "message": f"operator {criterion.operator} 需要非空 terms"})
        needs_expected = criterion.operator in {"equals", "gte", "lte", "regex"}
        if needs_expected and not (criterion.expected or criterion.terms):
            issues.append({"path": path, "severity": "error",
                           "message": f"operator {criterion.operator} 需要 expected 或 terms"})
        if criterion.weight < 0:
            issues.append({"path": path, "severity": "error",
                           "message": "weight 不得为负"})
    return issues


def validate_record_schema(records: Sequence[LiteratureRecord]
                           ) -> list[dict[str, str]]:
    """逐条校验文献记录；返回 error/warning 列表。"""
    issues: list[dict[str, str]] = []
    seen: set[str] = set()
    if not records:
        issues.append({"path": "records", "severity": "error",
                       "message": "缺少任何待筛文献记录"})
    for index, record in enumerate(records):
        path = f"records[{index}].{record.record_id or '?'}"
        if not record.record_id:
            issues.append({"path": path, "severity": "error",
                           "message": "record_id 为空"})
        if record.record_id in seen:
            issues.append({"path": path, "severity": "error",
                           "message": f"record_id 重复：{record.record_id}"})
        seen.add(record.record_id)
        if not record.title.strip():
            issues.append({"path": path, "severity": "error",
                           "message": "题名为空，题录阶段无法判定"})
        if record.reviewer_a not in REVIEWER_LABELS:
            issues.append({"path": path, "severity": "error",
                           "message": f"reviewer_a 非法：{record.reviewer_a!r}"})
        if record.reviewer_b not in REVIEWER_LABELS:
            issues.append({"path": path, "severity": "error",
                           "message": f"reviewer_b 非法：{record.reviewer_b!r}"})
        if record.adjudication_action not in ADJUDICATION_ACTIONS:
            issues.append({"path": path, "severity": "error",
                           "message": f"仲裁动作非法：{record.adjudication_action!r}"})
        if record.year and not YEAR_RE.match(str(record.year)):
            issues.append({"path": path, "severity": "warning",
                           "message": f"年份 {record.year} 非四位年份"})
        if record.doi and not parse_doi(record.doi):
            issues.append({"path": path, "severity": "warning",
                           "message": f"DOI 格式可疑：{record.doi}"})
    return issues


def validate_reviewer_independence(records: Sequence[LiteratureRecord],
                                   roster: Sequence[str]
                                   ) -> list[dict[str, str]]:
    """筛查员标识与独立性校验：两人不同、均在名册、标识合法。"""
    issues: list[dict[str, str]] = []
    allowed = set(roster)
    for record in records:
        path = f"records[{record.record_id}]"
        for label, rid in (("reviewer_a_id", record.reviewer_a_id),
                           ("reviewer_b_id", record.reviewer_b_id)):
            if not rid:
                issues.append({"path": f"{path}.{label}", "severity": "error",
                               "message": "筛查员标识为空"})
            elif not REVIEWER_ID_RE.match(rid):
                issues.append({"path": f"{path}.{label}", "severity": "error",
                               "message": f"筛查员标识格式非法：{rid!r}"})
            elif rid not in allowed:
                issues.append({"path": f"{path}.{label}", "severity": "error",
                               "message": f"筛查员 {rid!r} 不在名册 {sorted(allowed)}"})
        if record.reviewer_a_id and record.reviewer_a_id == record.reviewer_b_id:
            issues.append({"path": path, "severity": "error",
                           "message": "两位筛查员为同一标识，违反独立标记"})
    return issues


def validate_reason_nonempty(decisions: Sequence[ScreeningDecision]) -> list[str]:
    """逐条理由非空校验，返回理由为空的 record_id 列表。"""
    return [d.record_id for d in decisions if not d.reason_text.strip()
            or not d.reason_code.strip()]


def tally_reason_categories(decisions: Sequence[ScreeningDecision]
                            ) -> dict[str, dict[str, int]]:
    """按纳入/排除/待定分组，对 reason_code 做可归类统计。"""
    buckets: dict[str, dict[str, int]] = {
        "include": {}, "exclude": {}, "pending": {},
    }
    for decision in decisions:
        group = decision.final_decision if decision.final_decision in DECISIONS else "pending"
        key = decision.reason_code or "UNCLASSIFIED"
        buckets[group][key] = buckets[group].get(key, 0) + 1
    return buckets


# ---------------------------------------------------------------------------
# 10. PRISMA 阶段计数守恒
# ---------------------------------------------------------------------------


def compute_prisma_conservation(decisions: Sequence[ScreeningDecision]
                                ) -> PrismaCounts:
    """PRISMA 两阶段计数并校验三条守恒恒等式。

    恒等式一（阶段1）：to_screen = s1_include + s1_exclude + s1_maybe
    恒等式二（阶段2）：s1_maybe  = s2_include + s2_exclude + s2_maybe
    恒等式三（全局）  ：to_screen = included + excluded + pending
        其中 included = s1_include + s2_include，
              excluded = s1_exclude + s2_exclude，
              pending  = s2_maybe（两阶段后仍待定）。
    """
    s1_include = sum(1 for d in decisions
                     if d.title_stage and d.title_stage.decision == "include")
    s1_exclude = sum(1 for d in decisions
                     if d.title_stage and d.title_stage.decision == "exclude")
    s1_maybe = sum(1 for d in decisions
                   if d.title_stage and d.title_stage.decision == "maybe")
    s2_include = sum(1 for d in decisions
                     if d.abstract_stage and d.abstract_stage.decision == "include")
    s2_exclude = sum(1 for d in decisions
                     if d.abstract_stage and d.abstract_stage.decision == "exclude")
    s2_maybe = sum(1 for d in decisions
                   if d.abstract_stage and d.abstract_stage.decision == "maybe")
    to_screen = len(decisions)
    included = s1_include + s2_include
    excluded = s1_exclude + s2_exclude
    pending = s2_maybe
    stage1_ok = to_screen == s1_include + s1_exclude + s1_maybe
    stage2_ok = s1_maybe == s2_include + s2_exclude + s2_maybe
    global_ok = to_screen == included + excluded + pending
    detail = (f"to_screen={to_screen}, s1=({s1_include},{s1_exclude},{s1_maybe}), "
              f"s2=({s2_include},{s2_exclude},{s2_maybe}), "
              f"included={included}, excluded={excluded}, pending={pending}")
    return PrismaCounts(
        to_screen=to_screen,
        stage1_include=s1_include, stage1_exclude=s1_exclude, stage1_maybe=s1_maybe,
        stage2_include=s2_include, stage2_exclude=s2_exclude, stage2_maybe=s2_maybe,
        included=included, excluded=excluded, pending=pending,
        stage1_ok=stage1_ok, stage2_ok=stage2_ok, global_ok=global_ok,
        conserved=stage1_ok and stage2_ok and global_ok,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# 11. 输入装载（真实模式缺文件即阻塞，绝不兜底造假数据）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：默认值可被 config.json / ctx.config_value 覆盖。"""
    return {
        "min_inclusion_hits": int(ctx.config_value(
            "screening_min_inclusion_hits", DEFAULT_MIN_INCLUSION_HITS)),
        "confidence": float(ctx.config_value("confidence_level", DEFAULT_CONFIDENCE)),
    }


def load_screening_dataset(ctx: Any, config: Mapping[str, Any]) -> ScreeningDataset:
    """读取 016_input.json，构造严格类型化数据集并做全量 schema 校验。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(raw, dict):
        raise ScreeningSchemaError("016_input.json 顶层必须是对象")

    criteria = [Criterion.from_dict(c) for c in (raw.get("criteria") or [])]
    records = [LiteratureRecord.from_dict(r) for r in (raw.get("records") or [])]
    roster = [str(x).strip() for x in (raw.get("reviewer_roster") or [])]
    if not roster:
        raise ScreeningSchemaError("缺少筛查员名册 reviewer_roster")

    min_hits = int(raw.get("min_inclusion_hits", config["min_inclusion_hits"]))
    if min_hits < 1:
        raise ScreeningSchemaError("min_inclusion_hits 须 >= 1")
    confidence = float(config["confidence"])
    if not 0.0 < confidence < 1.0:
        raise ScreeningSchemaError("置信度须在 (0,1)")

    schema_issues = (
        validate_criteria(criteria)
        + validate_record_schema(records)
        + validate_reviewer_independence(records, roster)
    )
    errors = [i for i in schema_issues if i["severity"] == "error"]
    if errors:
        raise ScreeningSchemaError(
            "输入材料不满足 016 schema，停止产出：\n  - "
            + "\n  - ".join(f"{e['path']}: {e['message']}" for e in errors[:12]))

    for record in records:
        record.title_norm = normalize_text(record.title)
        record.fingerprint = fnv1a_hex(record.title_norm)
        record.doi = parse_doi(record.doi) or record.doi

    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    runtime_config = dict(config)
    runtime_config["min_inclusion_hits"] = min_hits
    return ScreeningDataset(
        project_title=normalize_whitespace(raw.get("project_title", "")),
        protocol=normalize_whitespace(raw.get("protocol", "")),
        reference_date=normalize_whitespace(raw.get("reference_date", "")),
        source_label=normalize_whitespace(raw.get("source_label", "")),
        reviewer_roster=roster,
        min_inclusion_hits=min_hits,
        confidence=confidence,
        criteria=criteria,
        records=records,
        schema_issues=schema_issues,
        independence_violations=[i for i in schema_issues
                                 if "筛查员" in i["message"] or "标识" in i["message"]],
        data_origin=origin,
        notice=normalize_whitespace(raw.get("notice", "")),
        source_file=f"{INPUT_NAME}.json",
        config=runtime_config,
    )


def screen_dataset(dataset: ScreeningDataset) -> None:
    """执行一次完整筛查：两阶段 -> 绑定 -> 逐篇判定 -> 一致性 -> PRISMA。"""
    min_hits = int(dataset.min_inclusion_hits)
    title_outcomes = screen_title_stage(dataset.records, dataset.criteria, min_hits)
    abstract_outcomes = screen_abstract_stage(
        dataset.records, dataset.criteria, min_hits, title_outcomes)
    bindings = bind_stages(dataset.records, title_outcomes, abstract_outcomes)
    if not bindings["ok"]:
        raise StageTransitionError(
            "两阶段记录绑定失败：" + "; ".join(bindings["violations"]))

    decisions: list[ScreeningDecision] = []
    for record in dataset.records:
        t_out = title_outcomes[record.record_id]
        a_out = abstract_outcomes.get(record.record_id)
        per_record_ok = (t_out.decision == "maybe") == (a_out is not None)
        decisions.append(build_screening_decision(
            record, t_out, a_out, per_record_ok, dataset.reviewer_roster))

    agreement = agreement_report(dataset.records, ("include", "exclude"),
                                 dataset.confidence)
    prisma = compute_prisma_conservation(decisions)
    disagreements = detect_disagreements(decisions)
    unadjudicated = find_unadjudicated(decisions)
    reason_violations = validate_reason_nonempty(decisions)
    categories = tally_reason_categories(decisions)

    dataset.title_outcomes = title_outcomes
    dataset.abstract_outcomes = abstract_outcomes
    dataset.bindings = bindings
    dataset.decisions = decisions
    dataset.agreement = agreement
    dataset.prisma = prisma
    dataset.disagreements = disagreements
    dataset.unadjudicated = unadjudicated
    dataset.reason_violations = reason_violations
    dataset.reason_categories = categories


# ---------------------------------------------------------------------------
# 12. 产物渲染（只渲染真实字段，不生成任何结论性文字）
# ---------------------------------------------------------------------------


def render_csv_rows(dataset: ScreeningDataset) -> list[dict[str, Any]]:
    """主产物 016_screening_ta.csv 的行：逐篇决定 + 理由 + 可复算明细。"""
    rows: list[dict[str, Any]] = []
    for decision in dataset.decisions:
        t_out = decision.title_stage
        a_out = decision.abstract_stage
        rows.append({
            "record_id": decision.record_id,
            "decision": decision.final_decision,
            "reason_code": decision.reason_code,
            "reason": decision.reason_text,
            "matched_criteria": "|".join(decision.matched_criteria),
            "stage1_decision": t_out.decision if t_out else "",
            "stage1_rule_id": t_out.rule_id if t_out else "",
            "stage2_decision": a_out.decision if a_out else "not_applicable",
            "stage2_rule_id": a_out.rule_id if a_out else "",
            "stage_binding_ok": int(decision.stage_binding_ok),
            "prisma_bucket": decision.prisma_bucket,
            "machine_decision": decision.machine_decision,
            "reviewer_a": decision.reviewer_a,
            "reviewer_b": decision.reviewer_b,
            "reviewer_a_id": decision.reviewer_a_id,
            "reviewer_b_id": decision.reviewer_b_id,
            "reviewer_independent": int(decision.reviewer_independent),
            "agreement": int(decision.agreement),
            "adjudication_state": decision.adjudication_state,
            "adjudicated": int(decision.adjudicated),
            "needs_adjudication": int(decision.needs_adjudication),
            "arbiter_id": decision.arbiter_id,
            "hit_explain": decision.hit_explain,
            "reason_nonempty": int(decision.reason_nonempty),
        })
    return rows


def render_screening_json(dataset: ScreeningDataset) -> dict[str, Any]:
    payload = dataset.to_dict()
    payload["step"] = STEP_NUM
    payload["slug"] = SLUG
    payload["spec_duty"] = spec_of(STEP_NUM).duty
    payload["spec_acceptance"] = spec_of(STEP_NUM).acceptance
    payload["artifact_rel"] = ARTIFACT_CSV
    payload["generated_at"] = io.utc_now_iso()
    return payload


def render_reasons_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "categories": dataset.reason_categories,
        "reason_nonempty_violations": dataset.reason_violations,
        "reason_code_vocabulary": sorted(
            {c.reason_code for c in dataset.criteria} | {REASON_INSUFFICIENT}),
        "per_record_reasons": [
            {"record_id": d.record_id, "decision": d.final_decision,
             "reason_code": d.reason_code, "reason": d.reason_text,
             "matched_criteria": list(d.matched_criteria),
             "hit_explain": d.hit_explain}
            for d in dataset.decisions
        ],
    }


def render_agreement_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    agr = dataset.agreement
    return {
        "step": STEP_NUM,
        "report": agr.to_dict() if agr else None,
        "recompute_note": "可从主产物 CSV 的 reviewer_a/reviewer_b 两列复算 "
                          "列联表、kappa、po、pe 与百分比一致率",
    }


def render_prisma_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    pri = dataset.prisma
    return {
        "step": STEP_NUM,
        "counts": pri.to_dict() if pri else None,
        "identities": [
            "stage1: to_screen = s1_include + s1_exclude + s1_maybe",
            "stage2: s1_maybe = s2_include + s2_exclude + s2_maybe",
            "global: to_screen = included + excluded + pending",
        ],
        "stage_binding": dataset.bindings,
    }


def render_disagreement_rows(dataset: ScreeningDataset) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in dataset.disagreements:
        rows.append({
            "record_id": item["record_id"],
            "reviewer_a": item["reviewer_a"],
            "reviewer_b": item["reviewer_b"],
            "machine_decision": item["machine_decision"],
            "prisma_bucket": item["prisma_bucket"],
            "adjudication_state": item["adjudication_state"],
            "adjudicated": int(item["adjudicated"]),
            "needs_adjudication": int(item["needs_adjudication"]),
            "arbiter_id": item["arbiter_id"],
            "final_decision": item["final_decision"],
            "reason_code": item["reason_code"],
        })
    if not rows:
        rows.append({
            "record_id": "", "reviewer_a": "", "reviewer_b": "",
            "machine_decision": "", "prisma_bucket": "",
            "adjudication_state": "", "adjudicated": 0,
            "needs_adjudication": 0, "arbiter_id": "",
            "final_decision": "", "reason_code": "",
        })
    return rows


def render_verification_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "schema_issues": dataset.schema_issues,
        "reason_nonempty_violations": dataset.reason_violations,
        "independence_violations": dataset.independence_violations,
        "unadjudicated_count": len(dataset.unadjudicated),
        "unadjudicated_records": dataset.unadjudicated,
        "disagreement_count": len(dataset.disagreements),
        "adjudicated_disagreement_count": sum(
            1 for d in dataset.disagreements if d["adjudicated"]),
        "stage_binding_ok": bool(dataset.bindings.get("ok")),
        "stage_binding_violations": list(dataset.bindings.get("violations", [])),
        "prisma_conserved": bool(dataset.prisma.conserved) if dataset.prisma else False,
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_markdown(dataset: ScreeningDataset,
                    checks: Sequence[Check]) -> str:
    """人可读报告：协议、两阶段、PRISMA、一致性、分歧、理由、断言表。"""
    agr = dataset.agreement
    pri = dataset.prisma
    lines: list[str] = []
    lines.append("# 016 题录/摘要双阶段第一轮筛查记录")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 参考日期：{dataset.reference_date or '（未提供）'}")
    lines.append(f"- 来源：{dataset.source_label or '（未提供）'}")
    lines.append(f"- 数据来源标记：{dataset.data_origin}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 纳入阈值（加权分）：{dataset.min_inclusion_hits}")
    lines.append(f"- 筛查员名册：{', '.join(dataset.reviewer_roster)}")
    lines.append("")
    lines.append("> 本文件由程序渲染；题名、摘要、双人标记、筛查员标识、仲裁字段"
                 "均来自输入材料。规则引擎为关键词/字段命中，可逐条复算。"
                 "程序不代写研究内容，也不代替人工审批。")
    lines.append("")

    lines.append("## 1. 纳入/排除规则清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["规则", "类型", "字段", "算子", "词表/期望", "权重", "优先级", "理由代码"],
        [[c.criterion_id, c.kind, c.field_name, c.operator,
          ", ".join(c.terms) or c.expected, c.weight, c.priority, c.reason_code]
         for c in dataset.criteria],
    ))

    lines.append("## 2. 逐篇筛查决定与理由")
    lines.append("")
    lines.append(io.markdown_table(
        ["记录", "终裁", "理由代码", "阶段1", "阶段2", "PRISMA桶", "筛查员A/B",
         "一致", "仲裁状态", "理由（截断）"],
        [[d.record_id, d.final_decision, d.reason_code,
          d.title_stage.decision if d.title_stage else "",
          d.abstract_stage.decision if d.abstract_stage else "not_applicable",
          d.prisma_bucket, f"{d.reviewer_a}/{d.reviewer_b}",
          "是" if d.agreement else "否", d.adjudication_state,
          d.reason_text[:80]]
         for d in dataset.decisions],
    ))

    lines.append("## 3. 两阶段流转与记录绑定")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["绑定通过", "是" if dataset.bindings.get("ok") else "否"],
         ["待筛记录数", dataset.bindings.get("total_records", 0)],
         ["阶段1 maybe 数", len(dataset.bindings.get("maybe_ids", []))],
         ["进入阶段2 数", len(dataset.bindings.get("abstract_ids", []))],
         ["成功绑定数", dataset.bindings.get("bound_count", 0)],
         ["绑定违规", "; ".join(dataset.bindings.get("violations", [])) or "无"]],
    ))

    lines.append("## 4. PRISMA 阶段计数守恒")
    lines.append("")
    if pri:
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["待筛 to_screen", pri.to_screen],
             ["阶段1 纳入/排除/待定",
              f"{pri.stage1_include}/{pri.stage1_exclude}/{pri.stage1_maybe}"],
             ["阶段2 纳入/排除/待定",
              f"{pri.stage2_include}/{pri.stage2_exclude}/{pri.stage2_maybe}"],
             ["全局 纳入/排除/待定",
              f"{pri.included}/{pri.excluded}/{pri.pending}"],
             ["阶段1 守恒", "是" if pri.stage1_ok else "否"],
             ["阶段2 守恒", "是" if pri.stage2_ok else "否"],
             ["全局守恒", "是" if pri.global_ok else "否"],
             ["总守恒", "是" if pri.conserved else "否"],
             ["明细", pri.detail]],
        ))

    lines.append("## 5. 双人标记一致性")
    lines.append("")
    if agr:
        lines.append(io.markdown_table(
            ["指标", "值"],
            [["样本数 n", agr.total],
             ["一致/分歧", f"{agr.agreement_count}/{agr.disagreement_count}"],
             ["观察一致率 po", agr.observed_agreement],
             ["期望一致率 pe", agr.expected_agreement],
             ["百分比一致率", agr.percent_agreement],
             ["Cohen's kappa", agr.cohens_kappa],
             ["kappa 近似标准误", agr.kappa_standard_error],
             ["近似置信区间", f"[{agr.ci_low}, {agr.ci_high}]"],
             ["公式", agr.formula]],
        ))
        lines.append("")
        lines.append("列联表（行=筛查员A，列=筛查员B）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["A\\B"] + list(agr.categories),
            [[a] + [agr.confusion[a][b] for b in agr.categories]
             for a in agr.categories],
        ))

    lines.append("## 6. 分歧清单与仲裁状态")
    lines.append("")
    if dataset.disagreements:
        lines.append(io.markdown_table(
            ["记录", "A/B", "规则暂定", "仲裁状态", "已闭环", "需复核", "仲裁员", "终裁"],
            [[d["record_id"], f"{d['reviewer_a']}/{d['reviewer_b']}",
              d["machine_decision"], d["adjudication_state"],
              "是" if d["adjudicated"] else "否",
              "是" if d["needs_adjudication"] else "否",
              d["arbiter_id"] or "（无）", d["final_decision"]]
             for d in dataset.disagreements],
        ))
    else:
        lines.append("本次无双人分歧。")
        lines.append("")
    lines.append(f"- 未仲裁（pending/escalated）分歧数：{len(dataset.unadjudicated)}")
    lines.append("")

    lines.append("## 7. 排除/纳入理由归类统计")
    lines.append("")
    cat_rows = []
    for group, mapping in sorted(dataset.reason_categories.items()):
        for code, count in sorted(mapping.items()):
            cat_rows.append([group, code, count])
    lines.append(io.markdown_table(["分组", "理由代码", "篇数"], cat_rows)
                 if cat_rows else "无归类记录。")
    lines.append("")

    lines.append("## 8. 验收标准程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 阶段 1 仅用题名，阶段 2 仅对阶段 1 maybe 的记录补看摘要；"
                 "阶段 2 仍 maybe 即为 PRISMA 待定桶。")
    lines.append("- Cohen's kappa 由 2x2 列联表真实计算；置信区间为正态近似，"
                 "标准误为大样本简化式，均如实标注为近似。")
    lines.append("- 分歧以仲裁状态机记录：resolved 为已闭环，"
                 "pending/escalated 如实保留并列入未仲裁清单。")
    lines.append("- 自检（selftest）使用明确标注 SYNTHETIC 的合成材料，"
                 "其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 13. 内嵌确定性自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type, func: Any, *args: Any, **kwargs: Any) -> bool:
    try:
        func(*args, **kwargs)
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """确定性用例：覆盖常量、文本、数值、规则、两阶段、kappa、PRISMA、
    仲裁、校验、dataclass 往返与渲染，含多个已知参考值断言。"""
    cases: list[dict[str, Any]] = []

    # ---- 规格与常量 ----
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_CSV))
    cases.append(_case("decisions_set", DECISIONS,
                       frozenset({"include", "exclude"})))
    cases.append(_case("stage_decisions", STAGE_DECISIONS,
                       frozenset({"include", "exclude", "maybe"})))
    cases.append(_case("prisma_buckets", PRISMA_BUCKETS,
                       frozenset({"include", "exclude", "pending"})))
    cases.append(_case("reason_insufficient", REASON_INSUFFICIENT,
                       "INSUFFICIENT_EVIDENCE"))
    cases.append(_case("csv_has_decision", "decision" in CSV_FIELDS, True))
    cases.append(_case("csv_has_reason", "reason" in CSV_FIELDS, True))

    # ---- 文本规范化与指纹 ----
    cases.append(_case("normalize_ws", normalize_whitespace(" a  b\t\nc "),
                       "a b c"))
    cases.append(_case("normalize_text", normalize_text("Low-Resource NER!"),
                       "low resource ner"))
    cases.append(_case("normalize_text_cjk", normalize_text("中文，NER 2024"),
                       "中文 ner 2024"))
    cases.append(_case("fold_unicode", fold_unicode("café"), "cafe"))
    cases.append(_case("tokenize_latin", tokenize("Low-Resource NER"),
                       ["low", "resource", "ner"]))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("fnv1a_stable", fnv1a_hex(normalize_text("A Study of X")),
                       fnv1a_hex(normalize_text("a, study: of X!"))))
    cases.append(_case("fnv1a_length", len(fnv1a_hex("abc")), 16))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim", normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_value",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("parse_doi", parse_doi("https://doi.org/10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("parse_doi_cjk", parse_doi("10.1000/中文"), ""))
    cases.append(_case("normalize_year", normalize_year("2021"), 2021))
    cases.append(_case("normalize_year_bad", normalize_year("二零二一"), 0))
    cases.append(_case("phrase_true", phrase_in_text("ner", "we study NER today"), True))
    cases.append(_case("phrase_no_substring",
                       phrase_in_text("ner", "manner of speaking"), False))
    cases.append(_case("phrase_false", phrase_in_text("protein folding",
                                                      "a study of NER"), False))
    cases.append(_case("to_number_ok", to_number("3.5"), 3.5))
    cases.append(_case("to_number_bad", to_number("abc"), None))

    # ---- 数值内核（已知参考值） ----
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-12))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96),
                       0.9750021048517795, tolerance=1e-9))
    cases.append(_case("normal_ppf_975", normal_ppf(0.975),
                       1.959963984540054, tolerance=1e-6))
    cases.append(_case("normal_ppf_median", normal_ppf(0.5), 0.0, tolerance=1e-6))
    cases.append(_case("normal_ppf_bad", _raises(ValueError, normal_ppf, 1.5), True))

    # ---- 规则引擎 ----
    vals = {
        "title": "Large language model for Chinese NER",
        "abstract": "We study named entity recognition under low resource.",
        "any": "Large language model for Chinese NER We study named entity recognition under low resource.",
        "source_db": "PubMed", "venue": "ACL", "doi": "10.1000/x", "year": "2022",
    }
    c_any = Criterion("INC_T", "inclusion", "title", "contains_any",
                      ["ner", "large language model"], weight=2, priority=10,
                      reason_code="TOPIC_TITLE_HIT")
    c_all = Criterion("INC_BOTH", "inclusion", "any", "contains_all",
                      ["ner", "named entity recognition"], weight=1, priority=8,
                      reason_code="TOPIC_ABSTRACT_HIT")
    c_eq = Criterion("EQ", "inclusion", "source_db", "equals", expected="PubMed",
                     weight=1, priority=1, reason_code="SRC_OK")
    c_in = Criterion("IN", "exclusion", "source_db", "in",
                     ["preprint", "biorxiv"], priority=20,
                     reason_code="NOT_PEER_REVIEWED")
    c_gte = Criterion("YGE", "inclusion", "year", "gte", expected="2020",
                      weight=1, priority=1, reason_code="RECENT")
    c_lte = Criterion("YLE", "exclusion", "year", "lte", expected="2015",
                      priority=27, reason_code="OUT_OF_TIME_WINDOW")
    c_regex = Criterion("RE", "inclusion", "title", "regex", expected=r"language\s+model",
                        weight=1, priority=1, reason_code="REGEX_HIT")
    c_nonempty = Criterion("NE", "inclusion", "abstract", "nonempty",
                           weight=1, priority=1, reason_code="HAS_ABSTRACT")
    c_not = Criterion("NOT", "exclusion", "any", "not_contains_any",
                      ["protein folding"], priority=5, reason_code="CLEAN")

    hit_any = evaluate_criterion(c_any, vals)
    cases.append(_case("criterion_contains_any_hit", hit_any is not None, True))
    cases.append(_case("criterion_contains_any_terms",
                       hit_any.matched_terms if hit_any else [],
                       ["ner", "large language model"]))
    cases.append(_case("criterion_contains_all",
                       evaluate_criterion(c_all, vals) is not None, True))
    cases.append(_case("criterion_equals",
                       evaluate_criterion(c_eq, vals) is not None, True))
    cases.append(_case("criterion_in_miss",
                       evaluate_criterion(c_in, vals), None))
    cases.append(_case("criterion_gte",
                       evaluate_criterion(c_gte, vals) is not None, True))
    cases.append(_case("criterion_lte_miss",
                       evaluate_criterion(c_lte, vals), None))
    cases.append(_case("criterion_regex",
                       evaluate_criterion(c_regex, vals) is not None, True))
    cases.append(_case("criterion_nonempty",
                       evaluate_criterion(c_nonempty, vals) is not None, True))
    cases.append(_case("criterion_not_contains",
                       evaluate_criterion(c_not, vals) is not None, True))
    cases.append(_case("criterion_bad_operator_raises",
                       _raises(CriterionError, evaluate_criterion,
                               Criterion("BAD", "inclusion", "title", "unknown"), vals),
                       True))

    stage_rule_set = [c_any, c_all, c_in, c_lte, c_nonempty]
    out_exc = decide_stage(
        [c_any, Criterion("EXC", "exclusion", "title", "contains_any",
                          ["large language model"], priority=30,
                          reason_code="WRONG_TYPE")], vals, 2, "title", "r1")
    cases.append(_case("decide_exclusion_priority", out_exc.decision, "exclude"))
    cases.append(_case("decide_exclusion_code", out_exc.reason_code, "WRONG_TYPE"))
    out_inc = decide_stage(stage_rule_set, vals, 2, "title", "r1")
    cases.append(_case("decide_inclusion", out_inc.decision, "include"))
    out_maybe = decide_stage([c_in, c_lte], vals, 99, "title", "r1")
    cases.append(_case("decide_maybe", out_maybe.decision, "maybe"))
    cases.append(_case("decide_maybe_reason_nonempty",
                       bool(out_maybe.reason_text.strip()), True))
    cases.append(_case("decide_reason_has_rule_id",
                       RULE_INSUFFICIENT in out_maybe.reason_text, True))
    cases.append(_case("build_reason_explain",
                       "纳入加权分" in build_stage_reason(
                           "title", "maybe", RULE_INSUFFICIENT, None, [], 0, 2), True))

    # ---- 两阶段流转与绑定 ----
    records = [
        LiteratureRecord("R1", "Large language model for NER", "named entity recognition", reviewer_a="include", reviewer_b="include", reviewer_a_id="RA", reviewer_b_id="RB"),
        LiteratureRecord("R2", "A survey of methods", "this survey covers", reviewer_a="exclude", reviewer_b="exclude", reviewer_a_id="RA", reviewer_b_id="RB"),
        LiteratureRecord("R3", "Generic title", "we study named entity recognition here", reviewer_a="include", reviewer_b="include", reviewer_a_id="RA", reviewer_b_id="RB"),
        LiteratureRecord("R4", "Another generic title", "general discussion only", reviewer_a="exclude", reviewer_b="exclude", reviewer_a_id="RA", reviewer_b_id="RB"),
    ]
    two_stage_criteria = [
        Criterion("INCT", "inclusion", "title", "contains_any", ["ner", "large language model"], weight=2, priority=10, reason_code="TOPIC_TITLE_HIT"),
        Criterion("INCA", "inclusion", "abstract", "contains_any", ["named entity recognition"], weight=2, priority=9, reason_code="TOPIC_ABSTRACT_HIT"),
        Criterion("EXCT", "exclusion", "any", "contains_any", ["survey"], priority=30, reason_code="WRONG_PUBLICATION_TYPE"),
    ]
    t_out = screen_title_stage(records, two_stage_criteria, 2)
    cases.append(_case("stage1_r1_include", t_out["R1"].decision, "include"))
    cases.append(_case("stage1_r2_exclude", t_out["R2"].decision, "exclude"))
    cases.append(_case("stage1_r3_maybe", t_out["R3"].decision, "maybe"))
    cases.append(_case("stage1_r4_maybe", t_out["R4"].decision, "maybe"))
    a_out = screen_abstract_stage(records, two_stage_criteria, 2, t_out)
    cases.append(_case("stage2_only_maybe", sorted(a_out), ["R3", "R4"]))
    cases.append(_case("stage2_r3_include", a_out["R3"].decision, "include"))
    cases.append(_case("stage2_r4_maybe", a_out["R4"].decision, "maybe"))
    bind = bind_stages(records, t_out, a_out)
    cases.append(_case("bind_ok", bind["ok"], True))
    cases.append(_case("bind_bound_count", bind["bound_count"], 2))
    bad_bind = bind_stages(records, t_out, {"R1": a_out["R3"], "R3": a_out["R3"],
                                            "R4": a_out["R4"]})
    cases.append(_case("bind_detects_violation", bad_bind["ok"], False))
    cases.append(_case("bucket_include", prisma_bucket_for(t_out["R1"], None), "include"))
    cases.append(_case("bucket_exclude", prisma_bucket_for(t_out["R2"], None), "exclude"))
    cases.append(_case("bucket_s2_include", prisma_bucket_for(t_out["R3"], a_out["R3"]), "include"))
    cases.append(_case("bucket_pending", prisma_bucket_for(t_out["R4"], a_out["R4"]), "pending"))
    cases.append(_case("machine_of_pending", machine_decision_for("pending"), "exclude"))
    cases.append(_case("stage_transition_bad_raises",
                       _raises(StageTransitionError, screen_abstract_stage,
                               records, two_stage_criteria, 2, {}), True))

    # ---- 一致性 / kappa（已知参考值） ----
    cats = ("include", "exclude")
    la = ["include"] * 25 + ["exclude"] * 25
    lb = (["include"] * 20 + ["exclude"] * 5 +
          ["include"] * 5 + ["exclude"] * 20)
    matrix = confusion_matrix(la, lb, cats)
    cases.append(_case("confusion_offdiag", matrix["include"]["exclude"], 5))
    cases.append(_case("confusion_total", sum(sum(r.values()) for r in matrix.values()), 50))
    kappa, po, pe = cohens_kappa(la, lb, cats)
    cases.append(_case("kappa_known", kappa, 0.6, tolerance=1e-12))
    cases.append(_case("kappa_po_known", po, 0.8, tolerance=1e-12))
    cases.append(_case("kappa_pe_known", pe, 0.5, tolerance=1e-12))
    cases.append(_case("percent_agreement_known",
                       percent_agreement(la, lb), 0.8, tolerance=1e-12))
    cases.append(_case("kappa_perfect",
                       cohens_kappa(["include"] * 4, ["include"] * 4, cats)[0], 1.0))
    cases.append(_case("kappa_chance",
                       cohens_kappa(["include"] * 4,
                                    ["include", "exclude", "include", "exclude"],
                                    cats)[0], 0.0, tolerance=1e-12))
    classic = {"include": {"include": 20, "exclude": 5},
               "exclude": {"include": 10, "exclude": 65}}
    k2, p2, e2 = cohens_kappa_from_matrix(classic, cats)
    cases.append(_case("kappa_2x2_classic", k2, 0.625, tolerance=1e-12))
    cases.append(_case("kappa_2x2_po", p2, 0.85, tolerance=1e-12))
    cases.append(_case("kappa_2x2_pe", e2, 0.60, tolerance=1e-12))
    cases.append(_case("kappa_empty",
                       cohens_kappa([], [], cats)[0], 0.0))
    cases.append(_case("kappa_bad_label",
                       _raises(LabelError, confusion_matrix, ["x"], ["include"], cats),
                       True))
    cases.append(_case("kappa_length_mismatch",
                       _raises(LabelError, cohens_kappa, ["include"], [], cats), True))
    se = kappa_asymptotic_se(la, lb, cats)
    cases.append(_case("kappa_se_positive", se > 0.0, True))
    lo, hi = kappa_confidence_interval(kappa, se, 0.95)
    cases.append(_case("kappa_ci_contains_point", lo <= kappa <= hi, True))
    rep = agreement_report(records[:2] + records[:2], cats, 0.95)
    cases.append(_case("agreement_report_total", rep.total, 4))
    cases.append(_case("agreement_report_formula", "kappa" in rep.formula, True))

    # ---- 分歧 / 仲裁状态机 / 未仲裁检测 ----
    cases.append(_case("adj_initial_agree", initial_adjudication_state(True),
                       "not_required"))
    cases.append(_case("adj_initial_disagree", initial_adjudication_state(False),
                       "pending"))
    cases.append(_case("adj_resolve", transition_adjudication_state("pending", "resolve"),
                       "resolved"))
    cases.append(_case("adj_escalate", transition_adjudication_state("pending", "escalate"),
                       "escalated"))
    cases.append(_case("adj_no_action", transition_adjudication_state("pending", ""),
                       "pending"))
    cases.append(_case("adj_terminal", transition_adjudication_state("resolved", ""),
                       "resolved"))
    cases.append(_case("adj_terminal_rejects",
                       _raises(AdjudicationStateError,
                               transition_adjudication_state, "resolved", "escalate"),
                       True))
    cases.append(_case("adj_unknown_state",
                       _raises(AdjudicationStateError,
                               transition_adjudication_state, "weird", ""), True))

    dec_list: list[ScreeningDecision] = []
    for rec, t_o, a_o in ((records[0], t_out["R1"], None),
                          (records[2], t_out["R3"], a_out["R3"])):
        dec_list.append(build_screening_decision(rec, t_o, a_o, True, ["RA", "RB", "RC"]))
    split = LiteratureRecord(
        "R5", "Generic split", "general discussion", reviewer_a="include",
        reviewer_b="exclude", reviewer_a_id="RA", reviewer_b_id="RB",
        arbiter_id="RC", adjudication_action="resolve",
        adjudication_note="仲裁纳入", adjudicated_decision="include")
    dec_resolved = build_screening_decision(
        split, t_out["R4"], a_out["R4"], True, ["RA", "RB", "RC"])
    split_pending = LiteratureRecord(
        "R6", "Generic pending", "general discussion", reviewer_a="include",
        reviewer_b="exclude", reviewer_a_id="RA", reviewer_b_id="RB",
        adjudication_action="escalate", adjudication_note="待复核")
    dec_pending = build_screening_decision(
        split_pending, t_out["R4"], a_out["R4"], True, ["RA", "RB", "RC"])
    cases.append(_case("agreement_not_required", dec_list[0].adjudication_state,
                       "not_required"))
    cases.append(_case("resolved_state", dec_resolved.adjudication_state, "resolved"))
    cases.append(_case("resolved_final", dec_resolved.final_decision, "include"))
    cases.append(_case("escalated_state", dec_pending.adjudication_state, "escalated"))
    cases.append(_case("escalated_needs", dec_pending.needs_adjudication, True))
    cases.append(_case("escalated_final_is_machine",
                       dec_pending.final_decision, dec_pending.machine_decision))
    all_dec = dec_list + [dec_resolved, dec_pending]
    cases.append(_case("disagreement_count", len(detect_disagreements(all_dec)), 2))
    cases.append(_case("unadjudicated_count", len(find_unadjudicated(all_dec)), 1))
    cases.append(_case("unadjudicated_record",
                       find_unadjudicated(all_dec)[0]["record_id"], "R6"))
    cases.append(_case("resolve_missing_arbiter_falls_back",
                       build_screening_decision(
                           LiteratureRecord("R7", "x", "y", reviewer_a="include",
                                            reviewer_b="exclude", reviewer_a_id="RA",
                                            reviewer_b_id="RB",
                                            adjudication_action="resolve",
                                            adjudicated_decision="include"),
                           t_out["R4"], a_out["R4"], True, ["RA", "RB", "RC"]
                       ).adjudication_state, "pending"))

    # ---- 校验 ----
    cases.append(_case("validate_criteria_ok",
                       len([i for i in validate_criteria(two_stage_criteria)
                            if i["severity"] == "error"]), 0))
    bad_crit = [Criterion("", "bogus", "nowhere", "unknown", reason_code="")]
    cases.append(_case("validate_criteria_bad",
                       len([i for i in validate_criteria(bad_crit)
                            if i["severity"] == "error"]) >= 4, True))
    cases.append(_case("validate_records_ok",
                       len([i for i in validate_record_schema(records)
                            if i["severity"] == "error"]), 0))
    dup = [records[0], records[0]]
    cases.append(_case("validate_records_duplicate",
                       any("重复" in i["message"]
                           for i in validate_record_schema(dup)), True))
    cases.append(_case("independence_ok",
                       len(validate_reviewer_independence(records, ["RA", "RB"])), 0))
    same = [LiteratureRecord("X", "t", "a", reviewer_a="include",
                             reviewer_b="include", reviewer_a_id="RA",
                             reviewer_b_id="RA")]
    cases.append(_case("independence_same_id",
                       len(validate_reviewer_independence(same, ["RA", "RB"])) >= 1, True))
    off_roster = [LiteratureRecord("Y", "t", "a", reviewer_a="include",
                                   reviewer_b="include", reviewer_a_id="RA",
                                   reviewer_b_id="ZZ")]
    cases.append(_case("independence_off_roster",
                       len(validate_reviewer_independence(off_roster, ["RA", "RB"])) >= 1,
                       True))
    cases.append(_case("reason_nonempty_ok",
                       validate_reason_nonempty(all_dec), []))
    empty_reason = ScreeningDecision("Z", reason_text="", reason_code="")
    cases.append(_case("reason_nonempty_detects",
                       validate_reason_nonempty([empty_reason]), ["Z"]))
    cats_count = tally_reason_categories(all_dec)
    cases.append(_case("reason_categories_has_groups",
                       set(cats_count), {"include", "exclude", "pending"}))
    cases.append(_case("reason_categories_sum",
                       sum(sum(m.values()) for m in cats_count.values()), len(all_dec)))

    # ---- PRISMA 守恒 ----
    four_dec = [
        build_screening_decision(records[0], t_out["R1"], None, True, ["RA", "RB"]),
        build_screening_decision(records[1], t_out["R2"], None, True, ["RA", "RB"]),
        build_screening_decision(records[2], t_out["R3"], a_out["R3"], True, ["RA", "RB"]),
        build_screening_decision(records[3], t_out["R4"], a_out["R4"], True, ["RA", "RB"]),
    ]
    pri = compute_prisma_conservation(four_dec)
    cases.append(_case("prisma_to_screen", pri.to_screen, 4))
    cases.append(_case("prisma_stage1_ok", pri.stage1_ok, True))
    cases.append(_case("prisma_stage2_ok", pri.stage2_ok, True))
    cases.append(_case("prisma_global_ok", pri.global_ok, True))
    cases.append(_case("prisma_conserved", pri.conserved, True))
    cases.append(_case("prisma_included", pri.included, 2))
    cases.append(_case("prisma_excluded", pri.excluded, 1))
    cases.append(_case("prisma_pending", pri.pending, 1))
    broken = ScreeningDecision("BROKEN", title_stage=StageOutcome(decision="maybe"),
                               abstract_stage=None)
    pri_broken = compute_prisma_conservation(four_dec + [broken])
    cases.append(_case("prisma_detects_missing_stage2",
                       pri_broken.stage2_ok, False))

    # ---- dataclass 往返 ----
    cases.append(_case("roundtrip_criterion",
                       Criterion.from_dict(c_any.to_dict()).to_dict(), c_any.to_dict()))
    cases.append(_case("roundtrip_hit",
                       CriterionHit.from_dict(hit_any.to_dict()).to_dict(),
                       hit_any.to_dict()))
    cases.append(_case("roundtrip_record",
                       LiteratureRecord.from_dict(records[0].to_dict()).to_dict(),
                       records[0].to_dict()))
    cases.append(_case("roundtrip_stage",
                       StageOutcome.from_dict(t_out["R1"].to_dict()).to_dict(),
                       t_out["R1"].to_dict()))
    cases.append(_case("roundtrip_decision",
                       ScreeningDecision.from_dict(dec_resolved.to_dict()).to_dict(),
                       dec_resolved.to_dict()))
    cases.append(_case("roundtrip_agreement",
                       AgreementReport.from_dict(rep.to_dict()).to_dict(),
                       rep.to_dict()))
    cases.append(_case("roundtrip_prisma",
                       PrismaCounts.from_dict(pri.to_dict()).to_dict(),
                       pri.to_dict()))

    # ---- 渲染与整数据集往返 ----
    mini = ScreeningDataset(
        project_title="自检", reviewer_roster=["RA", "RB", "RC"],
        min_inclusion_hits=2, confidence=0.95,
        criteria=two_stage_criteria, records=records,
        title_outcomes=t_out, abstract_outcomes=a_out, bindings=bind,
        decisions=four_dec, agreement=rep, prisma=pri,
        disagreements=detect_disagreements(four_dec),
        unadjudicated=find_unadjudicated(four_dec),
        reason_categories=tally_reason_categories(four_dec),
        data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE)
    cases.append(_case("roundtrip_dataset",
                       ScreeningDataset.from_dict(mini.to_dict()).to_dict(),
                       mini.to_dict()))
    csv_rows = render_csv_rows(mini)
    cases.append(_case("render_csv_count", len(csv_rows), 4))
    cases.append(_case("render_csv_decision_valid",
                       all(r["decision"] in DECISIONS for r in csv_rows), True))
    cases.append(_case("render_csv_reason_nonempty",
                       all(str(r["reason"]).strip() for r in csv_rows), True))
    cases.append(_case("render_csv_columns",
                       all(set(CSV_FIELDS).issubset(set(r)) for r in csv_rows), True))
    reasons = render_reasons_payload(mini)
    cases.append(_case("render_reasons_per_record",
                       len(reasons["per_record_reasons"]), 4))
    cases.append(_case("render_reasons_vocab",
                       REASON_INSUFFICIENT in reasons["reason_code_vocabulary"], True))
    agreement_payload = render_agreement_payload(mini)
    cases.append(_case("render_agreement_has_report",
                       agreement_payload["report"] is not None, True))
    prisma_payload = render_prisma_payload(mini)
    cases.append(_case("render_prisma_identities",
                       len(prisma_payload["identities"]), 3))
    verification = render_verification_payload(mini)
    cases.append(_case("render_verification_stage_ok",
                       verification["stage_binding_ok"], True))
    cases.append(_case("render_verification_conserved",
                       verification["prisma_conserved"], True))
    dis_rows = render_disagreement_rows(mini)
    cases.append(_case("render_disagreement_rows_shape",
                       all("record_id" in r for r in dis_rows), True))
    preview_checks = [Check("preview_marker", len(four_dec) == 4, "自测构造",
                            ARTIFACT_JSON)]
    report = render_markdown(mini, preview_checks)
    cases.append(_case("report_has_project", "016" in report, True))
    cases.append(_case("report_has_kappa", "kappa" in report, True))
    cases.append(_case("report_has_prisma", "PRISMA" in report, True))
    cases.append(_case("report_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:8] in report, True))
    cases.append(_case("render_self_test_payload",
                       render_self_test_payload([{"passed": True}])["passed"], 1))
    return cases


# ---------------------------------------------------------------------------
# 14. 步骤实现
# ---------------------------------------------------------------------------


class Step016(Step):
    """016 题录/摘要双阶段第一轮筛查：规则引擎、双人一致性、仲裁与 PRISMA。"""

    SPEC_NUM = 16  # 与 steps_data.py 的 num=16 对应（审计按字面量校验）
    requires_human = True
    description = ("题录→摘要两阶段规则筛查，记录双人独立标记与逐条理由，"
                   "计算 Cohen's kappa、PRISMA 守恒与仲裁状态，产出可复核记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ScreeningDataset | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.report_text: str = ""

    def _load(self) -> None:
        self.dataset = load_screening_dataset(self.ctx, self.config)

    def _screen(self) -> None:
        assert self.dataset is not None
        screen_dataset(self.dataset)

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        dataset = self.dataset
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_csv(
            ARTIFACT_CSV, render_csv_rows(dataset), fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_JSON, render_screening_json(dataset)))
        written.append(store.write_json(
            ARTIFACT_REASONS, render_reasons_payload(dataset)))
        written.append(store.write_json(
            ARTIFACT_AGREEMENT, render_agreement_payload(dataset)))
        written.append(store.write_json(
            ARTIFACT_PRISMA, render_prisma_payload(dataset)))
        written.append(store.write_csv(
            ARTIFACT_DISAGREEMENTS, render_disagreement_rows(dataset),
            fieldnames=["record_id", "reviewer_a", "reviewer_b",
                        "machine_decision", "prisma_bucket", "adjudication_state",
                        "adjudicated", "needs_adjudication", "arbiter_id",
                        "final_decision", "reason_code"]))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(dataset)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        preview = self._checks(report_text="")
        report = render_markdown(dataset, preview)
        written.append(store.write_text(ARTIFACT_REPORT, report))
        final_checks = self._checks(report_text=report)
        report_final = render_markdown(dataset, final_checks)
        store.write_text(ARTIFACT_REPORT, report_final)
        self.report_text = report_final
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._screen()
        written = self._write()
        assert self.dataset is not None
        dataset = self.dataset
        agreement = dataset.agreement
        prisma = dataset.prisma
        return self.ctx.result(
            artifacts=written,
            metrics={
                "records_total": len(dataset.records),
                "decisions_total": len(dataset.decisions),
                "included": prisma.included if prisma else 0,
                "excluded": prisma.excluded if prisma else 0,
                "pending": prisma.pending if prisma else 0,
                "prisma_conserved": bool(prisma.conserved) if prisma else False,
                "stage_binding_ok": bool(dataset.bindings.get("ok")),
                "cohens_kappa": agreement.cohens_kappa if agreement else 0.0,
                "percent_agreement": agreement.percent_agreement if agreement else 0.0,
                "disagreement_count": len(dataset.disagreements),
                "unadjudicated_count": len(dataset.unadjudicated),
                "reason_violations": len(dataset.reason_violations),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": dataset.data_origin,
            },
            note="两阶段规则判定、双人标记、仲裁状态与 PRISMA 计数均由输入真实复算；"
                 "程序不代写研究内容，未仲裁分歧如实保留",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 016 验收标准逐条转成可复核断言，全部基于产物内容或真实计算。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_REPORT)
            except (FileNotFoundError, OSError):
                report_text = ""
        report_text = report_text or ""

        csv_path = self.store.resolve(ARTIFACT_CSV)
        checks.append(Check(
            "main_artifact_is_spec_path",
            csv_path.is_file() and spec_of(STEP_NUM).artifact_rel == ARTIFACT_CSV,
            f"主产物 {ARTIFACT_CSV} 存在且等于 spec artifact_rel",
            ARTIFACT_CSV))

        rows = io.read_csv(csv_path) if csv_path.is_file() else []
        checks.append(Check(
            "csv_row_count_matches_records",
            bool(rows) and len(rows) == len(dataset.records),
            f"CSV 行数 {len(rows)} / 待筛记录 {len(dataset.records)}",
            ARTIFACT_CSV))
        checks.append(Check(
            "every_row_has_valid_decision",
            bool(rows) and all(r.get("decision") in DECISIONS for r in rows),
            f"合法决定 {sum(1 for r in rows if r.get('decision') in DECISIONS)}"
            f"/{len(rows)}", ARTIFACT_CSV))
        checks.append(Check(
            "every_row_has_nonempty_reason",
            bool(rows) and all(str(r.get("reason", "")).strip()
                               and str(r.get("reason_code", "")).strip()
                               for r in rows),
            f"理由非空 {sum(1 for r in rows if str(r.get('reason', '')).strip())}"
            f"/{len(rows)}", ARTIFACT_CSV))
        checks.append(Check(
            "reason_nonempty_internal_check",
            not dataset.reason_violations,
            f"逐条理由校验违规 {len(dataset.reason_violations)} 条",
            ARTIFACT_REASONS))

        vocab = {c.reason_code for c in dataset.criteria} | {REASON_INSUFFICIENT}
        checks.append(Check(
            "exclusion_reasons_categorized",
            all(d.reason_code in vocab for d in dataset.decisions),
            f"理由代码均可归类（词表 {len(vocab)} 项）",
            ARTIFACT_REASONS))

        checks.append(Check(
            "stage_binding_valid",
            bool(dataset.bindings.get("ok")) and all(
                d.stage_binding_ok for d in dataset.decisions),
            f"两阶段绑定成功 {dataset.bindings.get('bound_count', 0)} 条，"
            f"违规 {len(dataset.bindings.get('violations', []))} 条",
            ARTIFACT_PRISMA))

        prisma = dataset.prisma
        checks.append(Check(
            "prisma_conservation_holds",
            bool(prisma) and prisma.conserved and prisma.global_ok,
            f"待筛={prisma.to_screen if prisma else 0} = 纳入"
            f"{prisma.included if prisma else 0} + 排除"
            f"{prisma.excluded if prisma else 0} + 待定"
            f"{prisma.pending if prisma else 0}",
            ARTIFACT_PRISMA))

        agreement = dataset.agreement
        recomputed_kappa = None
        recomputed_pa = None
        if csv_path.is_file() and rows:
            labels_a = [r.get("reviewer_a", "") for r in rows]
            labels_b = [r.get("reviewer_b", "") for r in rows]
            k_val, _, _ = cohens_kappa(labels_a, labels_b,
                                       ("include", "exclude"))
            recomputed_kappa = round(k_val, 6)
            recomputed_pa = round(percent_agreement(labels_a, labels_b), 6)
        checks.append(Check(
            "kappa_recomputable_from_csv",
            bool(agreement) and recomputed_kappa == agreement.cohens_kappa,
            f"从 CSV 双人标记复算 kappa={recomputed_kappa}，"
            f"产物记录 {agreement.cohens_kappa if agreement else 'N/A'}",
            ARTIFACT_AGREEMENT))
        checks.append(Check(
            "percent_agreement_recomputable",
            bool(agreement) and recomputed_pa == agreement.percent_agreement,
            f"复算百分比一致率={recomputed_pa}，"
            f"产物记录 {agreement.percent_agreement if agreement else 'N/A'}",
            ARTIFACT_AGREEMENT))

        checks.append(Check(
            "reviewers_independent",
            not dataset.independence_violations,
            f"筛查员独立性违规 {len(dataset.independence_violations)} 条",
            ARTIFACT_VERIFICATION))
        valid_states = set(ADJUDICATION_STATES)
        checks.append(Check(
            "every_disagreement_has_valid_state",
            all(d["adjudication_state"] in valid_states
                for d in dataset.disagreements),
            f"分歧 {len(dataset.disagreements)} 条，状态均在合法集合",
            ARTIFACT_DISAGREEMENTS))
        csv_pending = sum(1 for r in rows
                          if r.get("adjudication_state") in UNADJUDICATED_STATES)
        checks.append(Check(
            "unadjudicated_detected_and_recorded",
            csv_pending == len(dataset.unadjudicated)
            and len(dataset.unadjudicated) == sum(
                1 for d in dataset.decisions if d.needs_adjudication),
            f"未仲裁检测={len(dataset.unadjudicated)}，CSV 中未决行={csv_pending}",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "structured_json_roundtrip",
            all(ScreeningDecision.from_dict(d.to_dict()).to_dict() == d.to_dict()
                for d in dataset.decisions),
            "逐篇决定 JSON 往返一致", ARTIFACT_JSON))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "report_contains_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "报告回写原始验收标准，便于人工复核", ARTIFACT_REPORT))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"报告声明数据来源 {dataset.data_origin}", ARTIFACT_REPORT))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step016


# ---------------------------------------------------------------------------
# 15. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 016 title_abstract_screening：题录/摘要双阶段第一轮筛查")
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
