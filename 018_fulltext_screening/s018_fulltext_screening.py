# -*- coding: utf-8 -*-
"""步骤 018/100 · fulltext_screening（第二轮全文资格筛查）。

规格来源为项目根 ``steps_data.py`` 的 num=18 记录，本模块不复制另一份
"看起来一样"的假规格， duty / inputs / outputs / artifact / acceptance
一律在运行时通过 ``spec_of(18)`` 取用：

    职责  : 第二轮全文筛选
    输入  : 017 全文
    输出  : 最终纳入集 + 排除理由
    产物  : outputs/018_screening_ft.csv
    验收  : 全文级排除必须给段落级证据；与 016 结论冲突的篇目单独复核

本模块做的是一件真实、有限、可复算的软件工作：把「资格条件 + 逐篇全文
判定 + 排除理由 + 段落级证据 + 双人标记 + 复核状态」变成带规则引擎、
带可解释命中/未命中、带计数守恒、带 PRISMA 衔接、带程序化验收的结构化
记录。所有科研内容（条件、逐篇取值、人工判定、理由、引文）必须来自
``inputs/018_input.json``（自检模式来自 ``selftest_inputs/018_input.json``），
程序不代为想出条件、不代为判定纳入、不代为撰写排除理由。

它明确不做、也绝不伪装做的事：

* 不把规则引擎的机器判定凌驾于人工判定之上。``final_decision`` 采用研究者
  录入的 ``human_decision``；机器判定 ``machine_decision`` 只作为对照，二者
  不一致时显式登记 ``rule_human_disagreement`` 并推入复核队列。
* 不伪造复核。分歧篇目若未录入 ``adjudicator`` / ``adjudication_date`` /
  ``adjudication_decision``，状态如实记为 ``pending``（待人工复核）；
  程序绝不代填复核人或日期，也不把待复核说成已复核。
* 不伪造上游。``ctx.upstream(16, optional=True)`` / ``ctx.upstream(17,
  optional=True)`` 存在才读取；缺失、解析失败一律在 ``018_prisma_link.json``
  与上游衔接清单中如实记录为 missing / parse_error，绝不补造全文正文或
  PRISMA 计数。017 目录型产物缺失时，段落级证据完全来自输入录入这一事实
  会被显式写出。
* 不补齐 PRISMA 差额。输入自带的 ``prisma_upstream`` 声明与本批次实际评估
  篇数之间的缺口，只做恒等式复算与差额记录，程序不臆造其余全文篇目的判定。
* 不把合成自检材料当科研证据。selftest 模式每个产物都携带
  data_origin=SYNTHETIC_SELFTEST 标记与 notice 声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外只用标准库。全部文本规范化、布尔表达式解析、
条件求值、一致性度量、计数守恒、渲染、内嵌自测均在本文件内联实现，
可直接单跑：

    python 018_fulltext_screening/s018_fulltext_screening.py --self-test
    python 018_fulltext_screening/s018_fulltext_screening.py --selftest
    python -m research_agent run 018 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（018_fulltext_screening/），不是 Python 包。
# 加入项目根，使 `python 018_fulltext_screening/s018_fulltext_screening.py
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
# 0. 常量、编译期正则、允许枚举与排除理由分类体系
# ---------------------------------------------------------------------------

STEP_NUM = 18
SLUG = "fulltext_screening"

# 主产物名严格取 spec_of(18).artifact_rel，避免文档/代码/账本三者口径漂移。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel
ARTIFACT_STRUCTURED = "018_screening_ft.json"
ARTIFACT_RULE_ASSESSMENT = "018_rule_assessment.json"
ARTIFACT_EXCLUSION_REASONS = "018_exclusion_reasons.json"
ARTIFACT_PRISMA_LINK = "018_prisma_link.json"
ARTIFACT_ADJUDICATION = "018_adjudication.json"
ARTIFACT_PRIOR_CONFLICTS = "018_prior_conflicts.json"
ARTIFACT_VERIFICATION = "018_verification.json"
ARTIFACT_SELFTEST = "018_self_test.json"
ARTIFACT_REPORT = "018_screening_report.md"

INPUT_NAME = "018_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 方法学参数默认值，全部允许被 ctx.config_value() 覆盖（见 effective_config）。
DEFAULT_MIN_REASON_DETAIL_CHARS = 4
DEFAULT_MIN_QUOTE_CHARS = 10
DEFAULT_MIN_REVIEWER_ID_CHARS = 1
DEFAULT_MAX_REVIEWER_ID_CHARS = 40
DEFAULT_KAPPA_DEGENERATE_EPSILON = 1e-12
DEFAULT_ALLOW_HUMAN_OVERRIDE = True
DEFAULT_REQUIRE_PARAGRAPH_EVIDENCE = True
DEFAULT_REFERENCE_DATE_FALLBACK = ""  # 空值表示必须由输入提供，不兜底造假

# 允许的决策取值。空串表示"未录入"，仅用于上游/先前判定等可缺省字段。
DECISION_INCLUDE = "include"
DECISION_EXCLUDE = "exclude"
DECISION_EMPTY = ""
DECISIONS = frozenset({DECISION_INCLUDE, DECISION_EXCLUDE})
DECISIONS_OPTIONAL = frozenset({DECISION_INCLUDE, DECISION_EXCLUDE, DECISION_EMPTY})

# 条件运算符全集；规则引擎按此分派，未知运算符一律抛异常，绝不静默放过。
OPERATORS = frozenset({
    "eq", "ne", "in", "not_in", "gte", "gt", "lte", "lt",
    "contains", "not_contains", "is_true", "is_false",
})
NUMERIC_OPERATORS = frozenset({"gte", "gt", "lte", "lt"})
MEMBERSHIP_OPERATORS = frozenset({"in", "not_in"})
TEXT_OPERATORS = frozenset({"contains", "not_contains"})
BOOLEAN_OPERATORS = frozenset({"is_true", "is_false"})

# 复核状态机的合法状态与事件。
ADJ_STATE_NOT_REQUIRED = "not_required"
ADJ_STATE_PENDING = "pending"
ADJ_STATE_RESOLVED = "resolved"
ADJ_STATE_INVALID = "invalid"
ADJ_STATES = (
    ADJ_STATE_NOT_REQUIRED, ADJ_STATE_PENDING, ADJ_STATE_RESOLVED, ADJ_STATE_INVALID,
)
ADJ_EVENT_FLAG = "flag"
ADJ_EVENT_PROVIDE = "provide_review"
ADJ_EVENT_CONFIRM = "confirm"
ADJ_EVENT_REJECT = "reject"
ADJ_EVENT_REOPEN = "reopen"

# 排除理由分类体系。每条排除理由都必须落在本体系内；human_override=True
# 的类目表示"人工判定与规则引擎不一致"或"主题层面"理由，不要求绑定某条
# 未命中的资格条件，但必须伴随显式的分歧/复核标记。
REASON_TAXONOMY: dict[str, dict[str, Any]] = {
    "WRONG_STUDY_DESIGN": {
        "label": "研究设计不符", "category": "design",
        "human_override": False, "severity": "primary",
    },
    "WRONG_POPULATION": {
        "label": "研究对象不符", "category": "population",
        "human_override": False, "severity": "primary",
    },
    "WRONG_INTERVENTION": {
        "label": "干预措施不符", "category": "intervention",
        "human_override": False, "severity": "primary",
    },
    "WRONG_OUTCOME": {
        "label": "结局指标不符", "category": "outcome",
        "human_override": False, "severity": "primary",
    },
    "INSUFFICIENT_DATA": {
        "label": "数据不足", "category": "data",
        "human_override": False, "severity": "primary",
    },
    "NOT_PEER_REVIEWED": {
        "label": "非同行评审", "category": "publication",
        "human_override": False, "severity": "primary",
    },
    "LANGUAGE": {
        "label": "语种限制", "category": "language",
        "human_override": False, "severity": "primary",
    },
    "DUPLICATE": {
        "label": "重复发表", "category": "integrity",
        "human_override": False, "severity": "primary",
    },
    "NO_FULLTEXT": {
        "label": "全文不可获取", "category": "availability",
        "human_override": False, "severity": "primary",
    },
    "RETRACTED": {
        "label": "已撤稿", "category": "integrity",
        "human_override": False, "severity": "primary",
    },
    "OUT_OF_SCOPE": {
        "label": "主题超出范围", "category": "scope",
        "human_override": True, "severity": "override",
    },
    "REVIEWER_OVERRIDE": {
        "label": "复核人裁决覆盖", "category": "scope",
        "human_override": True, "severity": "override",
    },
    "OTHER": {
        "label": "其他需说明原因", "category": "other",
        "human_override": True, "severity": "override",
    },
}
REASON_CODES = frozenset(REASON_TAXONOMY)

# PRISMA 桶：把本步逐篇判定映射到可向上游计数表回接的分类。
PRISMA_BUCKET_INCLUDED = "fulltext_included"
PRISMA_BUCKET_EXCLUDED = "fulltext_excluded"

# 证据 section 允许取值（章节名）；用于段落级证据的形式校验。
EVIDENCE_SECTION_RE = re.compile(r"^[A-Za-z][A-Za-z ]{1,40}$")
# 证据 locator 形如 "p.3 para1" / "p.1 footnote" / "p.2 para3"。
EVIDENCE_LOCATOR_RE = re.compile(r"^p\.?\s*\d+\b", re.IGNORECASE)
REVIEWER_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
CRITERION_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_RE = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
WHITESPACE_RE = re.compile(r"\s+")
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
# 布尔表达式词法：AND/OR/NOT（大小写不敏感）、括号、变量名。
EXPR_TOKEN_RE = re.compile(
    r"\s*(AND|OR|NOT|\(|\)|[A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)

# 主产物 CSV 固定字段顺序；写 CSV 时按此顺序，便于下游按列解析。
CSV_FIELDS: tuple[str, ...] = (
    "record_id", "title", "machine_decision", "final_decision",
    "decision_source", "decision_expression", "expression_value",
    "expression_trace", "hit_conditions", "miss_conditions",
    "reason_code", "reason_label", "reason_category", "reason_detail",
    "reason_binding", "reason_required_ok", "evidence_ok",
    "evidence_section", "evidence_locator", "evidence_quote",
    "reviewer_a", "reviewer_b", "reviewer_agreement",
    "prior_016_decision", "conflicts_with_016", "rule_human_disagreement",
    "needs_adjudication", "adjudication_state", "adjudicator",
    "adjudication_date", "adjudication_valid", "prisma_bucket", "issues",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入材料不合规"与"程序错误"
# ---------------------------------------------------------------------------


class CriteriaSchemaError(ValueError):
    """资格条件定义不合规：缺字段、运算符非法、id 重复或理由码未登记。"""


class RecordSchemaError(ValueError):
    """逐篇记录不合规：缺字段、决策值越界、record_id 重复或类型错误。"""


class ReasonValidationError(ValueError):
    """排除理由/段落级证据必填校验失败，或理由与未命中条件绑定不自洽。"""


class ExpressionError(ValueError):
    """条件组合表达式语法错误、变量未定义或求值失败。"""


class CountConservationError(ValueError):
    """纳入/排除计数不守恒，或 PRISMA 上游恒等式不成立。"""


class AdjudicationError(ValueError):
    """复核状态转移非法、复核人/日期/裁决字段不合规。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class Criterion:
    """一条资格条件。expected 可为标量或列表，取决于 operator。"""

    criterion_id: str = ""
    field: str = ""
    operator: str = "eq"
    expected: Any = None
    required: bool = True
    reason_code: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "field": self.field,
            "operator": self.operator,
            "expected": self.expected,
            "required": bool(self.required),
            "reason_code": self.reason_code,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Criterion":
        expected = payload.get("expected")
        if isinstance(expected, list):
            expected = list(expected)
        return cls(
            criterion_id=str(payload.get("criterion_id", "")),
            field=str(payload.get("field", "")),
            operator=str(payload.get("operator", "eq")),
            expected=expected,
            required=bool(payload.get("required", True)),
            reason_code=str(payload.get("reason_code", "")),
            description=str(payload.get("description", "")),
        )

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not CRITERION_ID_RE.match(self.criterion_id):
            issues.append(f"条件 id 非法：{self.criterion_id!r}")
        if not str(self.field).strip():
            issues.append(f"条件 {self.criterion_id} 缺 field")
        if self.operator not in OPERATORS:
            issues.append(f"条件 {self.criterion_id} 运算符 {self.operator!r} 未登记")
        if self.expected is None:
            issues.append(f"条件 {self.criterion_id} 缺 expected")
        if self.reason_code and self.reason_code not in REASON_CODES:
            issues.append(f"条件 {self.criterion_id} 理由码 {self.reason_code!r} 不在分类体系")
        return issues


@dataclass
class CriterionResult:
    """单条资格条件对某篇记录的求值结果与可解释说明。"""

    criterion_id: str = ""
    field: str = ""
    operator: str = ""
    expected: Any = None
    actual: Any = None
    hit: bool = False
    explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "field": self.field,
            "operator": self.operator,
            "expected": self.expected,
            "actual": self.actual,
            "hit": bool(self.hit),
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CriterionResult":
        return cls(
            criterion_id=str(payload.get("criterion_id", "")),
            field=str(payload.get("field", "")),
            operator=str(payload.get("operator", "")),
            expected=payload.get("expected"),
            actual=payload.get("actual"),
            hit=bool(payload.get("hit", False)),
            explanation=str(payload.get("explanation", "")),
        )


@dataclass
class ParagraphEvidence:
    """全文级排除所需的段落级证据：章节 + 定位 + 原文引句。"""

    section: str = ""
    locator: str = ""
    quote: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "locator": self.locator,
            "quote": self.quote,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParagraphEvidence":
        return cls(
            section=str(payload.get("section", "") or ""),
            locator=str(payload.get("locator", "") or ""),
            quote=str(payload.get("quote", "") or ""),
        )

    @property
    def is_structurally_complete(self) -> bool:
        return bool(self.section.strip() and self.locator.strip()
                    and self.quote.strip())


@dataclass
class FulltextRecord:
    """一篇进入全文评估的记录。人工判定与理由必须由输入提供。"""

    record_id: str = ""
    title: str = ""
    criteria_values: dict[str, Any] = field(default_factory=dict)
    human_decision: str = ""
    reason_code: str = ""
    reason_detail: str = ""
    paragraph_evidence: ParagraphEvidence = field(default_factory=ParagraphEvidence)
    reviewer_a: str = ""
    reviewer_b: str = ""
    prior_016_decision: str = ""
    adjudicator: str = ""
    adjudication_date: str = ""
    adjudication_decision: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title": self.title,
            "criteria_values": dict(self.criteria_values),
            "human_decision": self.human_decision,
            "reason_code": self.reason_code,
            "reason_detail": self.reason_detail,
            "paragraph_evidence": self.paragraph_evidence.to_dict(),
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "prior_016_decision": self.prior_016_decision,
            "adjudicator": self.adjudicator,
            "adjudication_date": self.adjudication_date,
            "adjudication_decision": self.adjudication_decision,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FulltextRecord":
        raw_evidence = payload.get("paragraph_evidence", {})
        if isinstance(raw_evidence, ParagraphEvidence):
            evidence = raw_evidence
        elif isinstance(raw_evidence, Mapping):
            evidence = ParagraphEvidence.from_dict(raw_evidence)
        else:
            evidence = ParagraphEvidence()
        raw_values = payload.get("criteria_values", {})
        values = dict(raw_values) if isinstance(raw_values, Mapping) else {}
        return cls(
            record_id=str(payload.get("record_id", "")),
            title=str(payload.get("title", "")),
            criteria_values=values,
            human_decision=str(payload.get("human_decision", "")),
            reason_code=str(payload.get("reason_code", "") or ""),
            reason_detail=str(payload.get("reason_detail", "") or ""),
            paragraph_evidence=evidence,
            reviewer_a=str(payload.get("reviewer_a", "") or ""),
            reviewer_b=str(payload.get("reviewer_b", "") or ""),
            prior_016_decision=str(payload.get("prior_016_decision", "") or ""),
            adjudicator=str(payload.get("adjudicator", "") or ""),
            adjudication_date=str(payload.get("adjudication_date", "") or ""),
            adjudication_decision=str(payload.get("adjudication_decision", "") or ""),
            note=str(payload.get("note", "") or ""),
        )


@dataclass
class RuleOutcome:
    """规则引擎对单篇记录的完整求值输出：逐条件结果 + 组合表达式求值。"""

    criterion_results: list[CriterionResult] = field(default_factory=list)
    variables: dict[str, bool] = field(default_factory=dict)
    expression: str = ""
    expression_value: bool = False
    expression_trace: str = ""
    machine_decision: str = ""
    hit_ids: list[str] = field(default_factory=list)
    miss_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_results": [r.to_dict() for r in self.criterion_results],
            "variables": dict(self.variables),
            "expression": self.expression,
            "expression_value": bool(self.expression_value),
            "expression_trace": self.expression_trace,
            "machine_decision": self.machine_decision,
            "hit_ids": list(self.hit_ids),
            "miss_ids": list(self.miss_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleOutcome":
        raw_results = payload.get("criterion_results", [])
        results = [CriterionResult.from_dict(r) if isinstance(r, Mapping)
                   else CriterionResult() for r in raw_results]
        raw_vars = payload.get("variables", {})
        variables = {str(k): bool(v) for k, v in raw_vars.items()} \
            if isinstance(raw_vars, Mapping) else {}
        return cls(
            criterion_results=results,
            variables=variables,
            expression=str(payload.get("expression", "")),
            expression_value=bool(payload.get("expression_value", False)),
            expression_trace=str(payload.get("expression_trace", "")),
            machine_decision=str(payload.get("machine_decision", "")),
            hit_ids=[str(x) for x in payload.get("hit_ids", [])],
            miss_ids=[str(x) for x in payload.get("miss_ids", [])],
        )


@dataclass
class ScreeningVerdict:
    """逐篇判定：机器判定、最终判定、理由绑定、证据、分歧、复核状态。"""

    record_id: str = ""
    title: str = ""
    machine_decision: str = ""
    final_decision: str = ""
    decision_source: str = ""
    decision_expression: str = ""
    expression_value: bool = False
    expression_trace: str = ""
    hit_conditions: list[str] = field(default_factory=list)
    miss_conditions: list[str] = field(default_factory=list)
    reason_code: str = ""
    reason_label: str = ""
    reason_category: str = ""
    reason_detail: str = ""
    reason_binding: str = ""
    reason_required_ok: bool = False
    evidence_ok: bool = False
    evidence_section: str = ""
    evidence_locator: str = ""
    evidence_quote: str = ""
    reviewer_a: str = ""
    reviewer_b: str = ""
    reviewer_agreement: bool = False
    prior_016_decision: str = ""
    conflicts_with_016: bool = False
    rule_human_disagreement: bool = False
    needs_adjudication: bool = False
    adjudication_state: str = ADJ_STATE_NOT_REQUIRED
    adjudicator: str = ""
    adjudication_date: str = ""
    adjudication_valid: bool = False
    prisma_bucket: str = ""
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title": self.title,
            "machine_decision": self.machine_decision,
            "final_decision": self.final_decision,
            "decision_source": self.decision_source,
            "decision_expression": self.decision_expression,
            "expression_value": bool(self.expression_value),
            "expression_trace": self.expression_trace,
            "hit_conditions": list(self.hit_conditions),
            "miss_conditions": list(self.miss_conditions),
            "reason_code": self.reason_code,
            "reason_label": self.reason_label,
            "reason_category": self.reason_category,
            "reason_detail": self.reason_detail,
            "reason_binding": self.reason_binding,
            "reason_required_ok": bool(self.reason_required_ok),
            "evidence_ok": bool(self.evidence_ok),
            "evidence_section": self.evidence_section,
            "evidence_locator": self.evidence_locator,
            "evidence_quote": self.evidence_quote,
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "reviewer_agreement": bool(self.reviewer_agreement),
            "prior_016_decision": self.prior_016_decision,
            "conflicts_with_016": bool(self.conflicts_with_016),
            "rule_human_disagreement": bool(self.rule_human_disagreement),
            "needs_adjudication": bool(self.needs_adjudication),
            "adjudication_state": self.adjudication_state,
            "adjudicator": self.adjudicator,
            "adjudication_date": self.adjudication_date,
            "adjudication_valid": bool(self.adjudication_valid),
            "prisma_bucket": self.prisma_bucket,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningVerdict":
        return cls(
            record_id=str(payload.get("record_id", "")),
            title=str(payload.get("title", "")),
            machine_decision=str(payload.get("machine_decision", "")),
            final_decision=str(payload.get("final_decision", "")),
            decision_source=str(payload.get("decision_source", "")),
            decision_expression=str(payload.get("decision_expression", "")),
            expression_value=bool(payload.get("expression_value", False)),
            expression_trace=str(payload.get("expression_trace", "")),
            hit_conditions=[str(x) for x in payload.get("hit_conditions", [])],
            miss_conditions=[str(x) for x in payload.get("miss_conditions", [])],
            reason_code=str(payload.get("reason_code", "")),
            reason_label=str(payload.get("reason_label", "")),
            reason_category=str(payload.get("reason_category", "")),
            reason_detail=str(payload.get("reason_detail", "")),
            reason_binding=str(payload.get("reason_binding", "")),
            reason_required_ok=bool(payload.get("reason_required_ok", False)),
            evidence_ok=bool(payload.get("evidence_ok", False)),
            evidence_section=str(payload.get("evidence_section", "")),
            evidence_locator=str(payload.get("evidence_locator", "")),
            evidence_quote=str(payload.get("evidence_quote", "")),
            reviewer_a=str(payload.get("reviewer_a", "")),
            reviewer_b=str(payload.get("reviewer_b", "")),
            reviewer_agreement=bool(payload.get("reviewer_agreement", False)),
            prior_016_decision=str(payload.get("prior_016_decision", "")),
            conflicts_with_016=bool(payload.get("conflicts_with_016", False)),
            rule_human_disagreement=bool(payload.get("rule_human_disagreement", False)),
            needs_adjudication=bool(payload.get("needs_adjudication", False)),
            adjudication_state=str(payload.get("adjudication_state", ADJ_STATE_NOT_REQUIRED)),
            adjudicator=str(payload.get("adjudicator", "")),
            adjudication_date=str(payload.get("adjudication_date", "")),
            adjudication_valid=bool(payload.get("adjudication_valid", False)),
            prisma_bucket=str(payload.get("prisma_bucket", "")),
            issues=[str(x) for x in payload.get("issues", [])],
        )


@dataclass
class ScreeningSummary:
    """全批次真实复算出的汇总计数与守恒结果，供 PRISMA 衔接与验收断言使用。"""

    assessed: int = 0
    included: int = 0
    excluded: int = 0
    undecided: int = 0
    conserved: bool = False
    machine_included: int = 0
    machine_excluded: int = 0
    rule_human_disagreement_count: int = 0
    reviewer_disagreement_count: int = 0
    prior_016_conflict_count: int = 0
    needs_adjudication_count: int = 0
    resolved_count: int = 0
    pending_count: int = 0
    invalid_count: int = 0
    exclusion_with_reason_count: int = 0
    exclusion_with_evidence_count: int = 0
    reason_code_counts: dict[str, int] = field(default_factory=dict)
    reviewer_agreement_value: float = 0.0
    cohens_kappa_value: float = 0.0
    prisma_all_hold: bool = False
    upstream_available_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "assessed": int(self.assessed),
            "included": int(self.included),
            "excluded": int(self.excluded),
            "undecided": int(self.undecided),
            "conserved": bool(self.conserved),
            "machine_included": int(self.machine_included),
            "machine_excluded": int(self.machine_excluded),
            "rule_human_disagreement_count": int(self.rule_human_disagreement_count),
            "reviewer_disagreement_count": int(self.reviewer_disagreement_count),
            "prior_016_conflict_count": int(self.prior_016_conflict_count),
            "needs_adjudication_count": int(self.needs_adjudication_count),
            "resolved_count": int(self.resolved_count),
            "pending_count": int(self.pending_count),
            "invalid_count": int(self.invalid_count),
            "exclusion_with_reason_count": int(self.exclusion_with_reason_count),
            "exclusion_with_evidence_count": int(self.exclusion_with_evidence_count),
            "reason_code_counts": dict(self.reason_code_counts),
            "reviewer_agreement_value": round(self.reviewer_agreement_value, 6),
            "cohens_kappa_value": round(self.cohens_kappa_value, 6),
            "prisma_all_hold": bool(self.prisma_all_hold),
            "upstream_available_count": int(self.upstream_available_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningSummary":
        raw_counts = payload.get("reason_code_counts", {})
        counts = {str(k): int(v) for k, v in raw_counts.items()} \
            if isinstance(raw_counts, Mapping) else {}
        return cls(
            assessed=int(payload.get("assessed", 0)),
            included=int(payload.get("included", 0)),
            excluded=int(payload.get("excluded", 0)),
            undecided=int(payload.get("undecided", 0)),
            conserved=bool(payload.get("conserved", False)),
            machine_included=int(payload.get("machine_included", 0)),
            machine_excluded=int(payload.get("machine_excluded", 0)),
            rule_human_disagreement_count=int(payload.get("rule_human_disagreement_count", 0)),
            reviewer_disagreement_count=int(payload.get("reviewer_disagreement_count", 0)),
            prior_016_conflict_count=int(payload.get("prior_016_conflict_count", 0)),
            needs_adjudication_count=int(payload.get("needs_adjudication_count", 0)),
            resolved_count=int(payload.get("resolved_count", 0)),
            pending_count=int(payload.get("pending_count", 0)),
            invalid_count=int(payload.get("invalid_count", 0)),
            exclusion_with_reason_count=int(payload.get("exclusion_with_reason_count", 0)),
            exclusion_with_evidence_count=int(payload.get("exclusion_with_evidence_count", 0)),
            reason_code_counts=counts,
            reviewer_agreement_value=float(payload.get("reviewer_agreement_value", 0.0)),
            cohens_kappa_value=float(payload.get("cohens_kappa_value", 0.0)),
            prisma_all_hold=bool(payload.get("prisma_all_hold", False)),
            upstream_available_count=int(payload.get("upstream_available_count", 0)),
        )


@dataclass
class UpstreamLink:
    """一步上游衔接的如实记录：可用/缺失/解析失败都在本结构里落地。"""

    step: int = 0
    available: bool = False
    artifact: str = ""
    kind: str = ""
    row_count: int = 0
    parse_error: str = ""
    detail: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": int(self.step),
            "available": bool(self.available),
            "artifact": self.artifact,
            "kind": self.kind,
            "row_count": int(self.row_count),
            "parse_error": self.parse_error,
            "detail": self.detail,
            "metrics": dict(self.metrics),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UpstreamLink":
        raw_metrics = payload.get("metrics", {})
        metrics = dict(raw_metrics) if isinstance(raw_metrics, Mapping) else {}
        return cls(
            step=int(payload.get("step", 0)),
            available=bool(payload.get("available", False)),
            artifact=str(payload.get("artifact", "")),
            kind=str(payload.get("kind", "")),
            row_count=int(payload.get("row_count", 0)),
            parse_error=str(payload.get("parse_error", "")),
            detail=str(payload.get("detail", "")),
            metrics=metrics,
        )


@dataclass
class ScreeningDataset:
    """本步全部输入材料的结构化容器。所有内容来自 require_input 的 JSON。"""

    project_title: str = ""
    reference_date: str = ""
    source_label: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    prisma_upstream: dict[str, Any] = field(default_factory=dict)
    criteria: list[Criterion] = field(default_factory=list)
    records: list[FulltextRecord] = field(default_factory=list)
    decision_expression: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "reference_date": self.reference_date,
            "source_label": self.source_label,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "prisma_upstream": dict(self.prisma_upstream),
            "criteria": [c.to_dict() for c in self.criteria],
            "records": [r.to_dict() for r in self.records],
            "decision_expression": self.decision_expression,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningDataset":
        raw_prisma = payload.get("prisma_upstream", {})
        prisma = dict(raw_prisma) if isinstance(raw_prisma, Mapping) else {}
        raw_criteria = payload.get("criteria", [])
        criteria = [Criterion.from_dict(c) if isinstance(c, Mapping) else Criterion()
                    for c in raw_criteria]
        raw_records = payload.get("records", [])
        records = [FulltextRecord.from_dict(r) if isinstance(r, Mapping)
                   else FulltextRecord() for r in raw_records]
        raw_config = payload.get("config", {})
        config = dict(raw_config) if isinstance(raw_config, Mapping) else {}
        return cls(
            project_title=str(payload.get("project_title", "")),
            reference_date=str(payload.get("reference_date", "")),
            source_label=str(payload.get("source_label", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            prisma_upstream=prisma,
            criteria=criteria,
            records=records,
            decision_expression=str(payload.get("decision_expression", "")),
            config=config,
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、类型归一、日期解析（内联真实算法）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意空白折叠为单空格并去首尾；None/非字符串退化为安全空串。"""
    if text is None:
        return ""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解后去掉组合记号，用于大小写无关的宽松比较。"""
    if text is None:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_token(text: str) -> str:
    """去标点、折叠空白、Unicode 归一、小写，得到稳定比较键。"""
    if text is None:
        return ""
    cleaned = str(text).translate(PUNCTUATION_TABLE)
    return fold_unicode(normalize_whitespace(cleaned)).casefold()


def to_bool(value: Any) -> bool:
    """把常见布尔录入（bool / 数值 / 中英文字符串）归一为 bool。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().casefold()
    if text in {"true", "1", "yes", "y", "t", "是", "真"}:
        return True
    if text in {"false", "0", "no", "n", "f", "否", "假", ""}:
        return False
    return bool(text)


def loose_equal(left: Any, right: Any) -> bool:
    """跨类型宽松相等：布尔按布尔比、数值按数值比、其余按归一化字符串比。"""
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, bool) or isinstance(right, bool):
        return to_bool(left) == to_bool(right)
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    if isinstance(left, (int, float)) and isinstance(right, str):
        try:
            return float(left) == float(right.strip())
        except (TypeError, ValueError):
            return False
    if isinstance(left, str) and isinstance(right, (int, float)):
        try:
            return float(left.strip()) == float(right)
        except (TypeError, ValueError):
            return False
    return normalize_token(left) == normalize_token(right)


def as_number(value: Any) -> float:
    """把录入值转成 float；布尔按 1/0，失败抛 ValueError。"""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        raise ValueError("空字符串无法转为数值")
    return float(text)


def coerce_expected_list(expected: Any) -> list[Any]:
    """把 in/not_in 的 expected 归一为列表：数组原样，逗号字符串切分。"""
    if isinstance(expected, (list, tuple, set, frozenset)):
        return list(expected)
    if isinstance(expected, str):
        return [part.strip() for part in expected.split(",") if part.strip()]
    return [expected]


def parse_reference_date(raw: Any) -> date:
    """解析 ISO / 斜杠 / 中文日期为 date；缺材料或非法一律抛 RecordSchemaError。"""
    text = normalize_whitespace(raw)
    if not text:
        raise RecordSchemaError("reference_date 缺失，必须由输入材料提供（程序不代填日期）")
    for pattern in (ISO_DATE_RE, SLASH_DATE_RE, CN_DATE_RE):
        match = pattern.match(text)
        if match:
            year, month, day = (int(match.group(i)) for i in (1, 2, 3))
            try:
                return date(year, month, day)
            except ValueError as exc:
                raise RecordSchemaError(f"reference_date 非法：{text!r}") from exc
    raise RecordSchemaError(f"reference_date 无法解析：{text!r}")


def parse_adjudication_date(raw: Any, reference: date) -> tuple[bool, str, str]:
    """校验复核日期：可解析、不晚于参考日；返回 (ok, iso, message)。"""
    text = normalize_whitespace(raw)
    if not text:
        return False, "", "复核日期为空"
    parsed: date | None = None
    for pattern in (ISO_DATE_RE, SLASH_DATE_RE, CN_DATE_RE):
        match = pattern.match(text)
        if match:
            year, month, day = (int(match.group(i)) for i in (1, 2, 3))
            try:
                parsed = date(year, month, day)
            except ValueError:
                return False, "", f"复核日期非法：{text!r}"
            break
    if parsed is None:
        return False, "", f"复核日期格式无法解析：{text!r}"
    if parsed > reference:
        return False, parsed.isoformat(), "复核日期晚于参考日，不合规"
    return True, parsed.isoformat(), "复核日期合规"


def validate_reviewer_id(raw: Any, *, min_chars: int, max_chars: int) -> tuple[bool, str]:
    """校验复核人标识：长度区间 + 允许字符集；返回 (ok, message)。"""
    text = normalize_whitespace(raw)
    if not text:
        return False, "复核人标识为空"
    if not (min_chars <= len(text) <= max_chars):
        return False, f"复核人标识长度 {len(text)} 越界（{min_chars}..{max_chars}）"
    if not REVIEWER_ID_RE.match(text):
        return False, f"复核人标识含非法字符：{text!r}"
    return True, "复核人标识合规"


# ---------------------------------------------------------------------------
# 4. 资格条件规则引擎：单条件求值 + AND/OR/NOT 组合表达式求值
# ---------------------------------------------------------------------------


def operator_matches(operator: str, actual: Any, expected: Any) -> tuple[bool, str]:
    """按运算符对 (actual, expected) 求值，返回 (是否命中, 可解释说明)。"""
    if operator not in OPERATORS:
        raise CriteriaSchemaError(f"未登记的运算符：{operator!r}")
    if operator in NUMERIC_OPERATORS:
        try:
            left = as_number(actual)
            right = as_number(expected)
        except (TypeError, ValueError) as exc:
            return False, f"数值比较失败：{exc}"
        if operator == "gte":
            return left >= right, f"{left:g} >= {right:g}"
        if operator == "gt":
            return left > right, f"{left:g} > {right:g}"
        if operator == "lte":
            return left <= right, f"{left:g} <= {right:g}"
        return left < right, f"{left:g} < {right:g}"
    if operator in MEMBERSHIP_OPERATORS:
        members = coerce_expected_list(expected)
        hit = any(loose_equal(actual, member) for member in members)
        if operator == "not_in":
            hit = not hit
        rendered = ", ".join(str(m) for m in members)
        return hit, f"{actual!r} {'in' if operator == 'in' else 'not_in'} [{rendered}]"
    if operator in TEXT_OPERATORS:
        haystack = normalize_token(actual)
        needle = normalize_token(expected)
        hit = needle in haystack if needle else False
        if operator == "not_contains":
            hit = not hit
        return hit, f"contains({haystack!r}, {needle!r})={hit}"
    if operator in BOOLEAN_OPERATORS:
        value = to_bool(actual)
        hit = value if operator == "is_true" else not value
        return hit, f"bool({actual!r})={value}"
    if operator == "ne":
        return (not loose_equal(actual, expected)), f"{actual!r} != {expected!r}"
    return loose_equal(actual, expected), f"{actual!r} == {expected!r}"


def evaluate_criterion(criterion: Criterion,
                       values: Mapping[str, Any]) -> CriterionResult:
    """对单篇记录求一条资格条件，产出可解释的命中/未命中结果。"""
    if criterion.field not in values:
        actual = None
        present = False
    else:
        actual = values.get(criterion.field)
        present = True
    if not present:
        hit = False
        explanation = (f"{criterion.criterion_id}: 字段 {criterion.field!r} 未提供取值，"
                       f"按未命中处理")
    else:
        hit, detail = operator_matches(criterion.operator, actual, criterion.expected)
        explanation = (
            f"{criterion.criterion_id}: field={criterion.field} "
            f"operator={criterion.operator} expected={criterion.expected!r} "
            f"actual={actual!r} -> {detail} -> {'命中' if hit else '未命中'}"
        )
    return CriterionResult(
        criterion_id=criterion.criterion_id,
        field=criterion.field,
        operator=criterion.operator,
        expected=criterion.expected,
        actual=actual,
        hit=bool(hit),
        explanation=explanation,
    )


def tokenize_expression(text: str) -> list[tuple[str, str]]:
    """把布尔表达式切成 (token_kind, token_text) 序列；非法字符抛 ExpressionError。"""
    if not str(text).strip():
        raise ExpressionError("组合表达式为空")
    tokens: list[tuple[str, str]] = []
    position = 0
    source = str(text)
    while position < len(source):
        if source[position].isspace():
            position += 1
            continue
        match = EXPR_TOKEN_RE.match(source, position)
        if match is None:
            raise ExpressionError(
                f"组合表达式在位置 {position} 含非法字符：{source[position:position+8]!r}")
        raw = match.group(1)
        upper = raw.upper()
        if raw == "(":
            tokens.append(("LP", raw))
        elif raw == ")":
            tokens.append(("RP", raw))
        elif upper in {"AND", "OR", "NOT"}:
            tokens.append((upper, upper))
        else:
            tokens.append(("IDENT", raw))
        position = match.end()
    return tokens


class _ExpressionParser:
    """递归下降解析器：OR < AND < NOT < 括号/变量，返回 AST 元组。"""

    def __init__(self, tokens: Sequence[tuple[str, str]]) -> None:
        self.tokens = list(tokens)
        self.index = 0

    def peek(self) -> str:
        if self.index >= len(self.tokens):
            return "EOF"
        return self.tokens[self.index][0]

    def take(self) -> tuple[str, str]:
        token = self.tokens[self.index]
        self.index += 1
        return token

    def parse(self) -> tuple[Any, ...]:
        node = self.parse_or()
        if self.peek() != "EOF":
            raise ExpressionError(f"组合表达式尾部有多余记号：{self.peek()}")
        return node

    def parse_or(self) -> tuple[Any, ...]:
        node = self.parse_and()
        while self.peek() == "OR":
            self.take()
            right = self.parse_and()
            node = ("OR", node, right)
        return node

    def parse_and(self) -> tuple[Any, ...]:
        node = self.parse_not()
        while self.peek() == "AND":
            self.take()
            right = self.parse_not()
            node = ("AND", node, right)
        return node

    def parse_not(self) -> tuple[Any, ...]:
        kind = self.peek()
        if kind == "NOT":
            self.take()
            return ("NOT", self.parse_not())
        if kind == "LP":
            self.take()
            node = self.parse_or()
            if self.peek() != "RP":
                raise ExpressionError("组合表达式缺右括号")
            self.take()
            return node
        if kind == "IDENT":
            return ("VAR", self.take()[1])
        raise ExpressionError(f"组合表达式出现意外记号：{kind}")


def parse_expression(text: str) -> tuple[Any, ...]:
    """解析 AND/OR/NOT 组合表达式为 AST；语法错误抛 ExpressionError。"""
    return _ExpressionParser(tokenize_expression(text)).parse()


def eval_expression(node: tuple[Any, ...], variables: Mapping[str, bool],
                    trace: list[str] | None = None) -> tuple[bool, list[str]]:
    """对 AST 求值，返回 (布尔值, 逐步 trace)。变量未定义抛 ExpressionError。"""
    steps: list[str] = [] if trace is None else trace
    kind = node[0]
    if kind == "VAR":
        name = str(node[1])
        if name not in variables:
            raise ExpressionError(f"组合表达式引用了未定义的条件变量：{name!r}")
        value = bool(variables[name])
        steps.append(f"{name}={int(value)}")
        return value, steps
    if kind == "NOT":
        inner, steps = eval_expression(node[1], variables, steps)
        value = not inner
        steps.append(f"NOT->{int(value)}")
        return value, steps
    if kind in {"AND", "OR"}:
        left, steps = eval_expression(node[1], variables, steps)
        right, steps = eval_expression(node[2], variables, steps)
        value = (left and right) if kind == "AND" else (left or right)
        steps.append(f"{kind}({int(left)},{int(right)})->{int(value)}")
        return value, steps
    raise ExpressionError(f"无法求值的 AST 节点：{kind!r}")


def build_default_expression(criteria: Sequence[Criterion]) -> str:
    """无显式表达式时构造默认式：所有 required 条件 AND，非 required 条件 NOT。"""
    required_ids = [c.criterion_id for c in criteria if c.required]
    if not required_ids:
        raise CriteriaSchemaError("没有 required=True 的资格条件，无法构造默认判定式")
    expression = " AND ".join(required_ids)
    for criterion in criteria:
        if not criterion.required:
            expression = f"{expression} AND NOT {criterion.criterion_id}"
    return expression


def evaluate_record_rules(record: FulltextRecord, criteria: Sequence[Criterion],
                          expression: str) -> RuleOutcome:
    """对单篇记录求全部条件 + 组合表达式，得到机器判定与可解释 trace。"""
    results = [evaluate_criterion(c, record.criteria_values) for c in criteria]
    variables = {r.criterion_id: bool(r.hit) for r in results}
    value, steps = eval_expression(parse_expression(expression), variables)
    outcome = RuleOutcome(
        criterion_results=results,
        variables=variables,
        expression=expression,
        expression_value=bool(value),
        expression_trace=" | ".join(steps),
        machine_decision=DECISION_INCLUDE if value else DECISION_EXCLUDE,
        hit_ids=[r.criterion_id for r in results if r.hit],
        miss_ids=[r.criterion_id for r in results if not r.hit],
    )
    return outcome


def classify_reason(reason_code: str) -> dict[str, Any]:
    """返回理由码在分类体系中的登记信息；未登记返回统一的 unknown 描述。"""
    if reason_code in REASON_TAXONOMY:
        return dict(REASON_TAXONOMY[reason_code])
    return {
        "label": "未登记理由码", "category": "unknown",
        "human_override": False, "severity": "unknown",
    }


# ---------------------------------------------------------------------------
# 5. 必填校验、分歧/复核状态机、一致性度量、计数守恒、PRISMA 衔接
# ---------------------------------------------------------------------------


def validate_paragraph_evidence(evidence: ParagraphEvidence, *,
                                min_quote_chars: int,
                                required: bool) -> tuple[bool, list[str]]:
    """段落级证据校验：三字段齐全 + section 形式 + locator 形式 + 引句长度。"""
    issues: list[str] = []
    if not required:
        return True, issues
    if not evidence.is_structurally_complete:
        issues.append("段落级证据三字段(section/locator/quote)不齐全")
        return False, issues
    if not EVIDENCE_SECTION_RE.match(evidence.section.strip()):
        issues.append(f"证据 section 形式不合规：{evidence.section!r}")
    if not EVIDENCE_LOCATOR_RE.match(evidence.locator.strip()):
        issues.append(f"证据 locator 形式不合规：{evidence.locator!r}")
    if len(evidence.quote.strip()) < min_quote_chars:
        issues.append(f"证据引句长度 {len(evidence.quote.strip())} < {min_quote_chars}")
    return (not issues), issues


def validate_criteria(criteria: Sequence[Criterion]) -> list[str]:
    """校验资格条件集合：非空、逐条合法、id 唯一、理由码互异且已登记。"""
    issues: list[str] = []
    if not criteria:
        return ["资格条件列表为空"]
    seen: set[str] = set()
    reason_owner: dict[str, str] = {}
    for index, criterion in enumerate(criteria):
        where = f"criteria[{index}]"
        issues.extend(f"{where}: {msg}" for msg in criterion.validate())
        if criterion.criterion_id in seen:
            issues.append(f"{where}: 条件 id 重复 {criterion.criterion_id!r}")
        seen.add(criterion.criterion_id)
        code = criterion.reason_code
        if code:
            if code in reason_owner and criterion.required:
                issues.append(f"{where}: 理由码 {code!r} 被多条 required 条件复用")
            reason_owner.setdefault(code, criterion.criterion_id)
    return issues


def validate_record_schema(record: FulltextRecord, *,
                           criteria_fields: Sequence[str]) -> list[str]:
    """逐篇记录 schema 校验：id、决策值、双人标记、先前判定、条件字段覆盖。"""
    issues: list[str] = []
    if not record.record_id.strip():
        issues.append("record_id 为空")
    if record.human_decision not in DECISIONS:
        issues.append(f"human_decision 非法：{record.human_decision!r}")
    if record.reviewer_a and record.reviewer_a not in DECISIONS:
        issues.append(f"reviewer_a 非法：{record.reviewer_a!r}")
    if record.reviewer_b and record.reviewer_b not in DECISIONS:
        issues.append(f"reviewer_b 非法：{record.reviewer_b!r}")
    if record.prior_016_decision not in DECISIONS_OPTIONAL:
        issues.append(f"prior_016_decision 非法：{record.prior_016_decision!r}")
    if record.adjudication_decision and record.adjudication_decision not in DECISIONS:
        issues.append(f"adjudication_decision 非法：{record.adjudication_decision!r}")
    missing_fields = [f for f in criteria_fields if f not in record.criteria_values]
    if missing_fields:
        issues.append(f"criteria_values 缺字段 {missing_fields}")
    return issues


def validate_reason_binding(record: FulltextRecord, outcome: RuleOutcome,
                            criteria: Sequence[Criterion], *,
                            min_detail_chars: int,
                            min_quote_chars: int,
                            require_evidence: bool,
                            allow_human_override: bool,
                            rule_human_disagreement: bool,
                            conflicts_with_016: bool) -> tuple[bool, str, bool, list[str]]:
    """排除理由必填 + 分类 + 绑定校验。

    返回 (reason_required_ok, binding_kind, evidence_ok, issues)。
    纳入篇目不要求排除理由，直接判定为通过（binding_kind=not_applicable）。
    """
    issues: list[str] = []
    if record.human_decision == DECISION_INCLUDE:
        return True, "not_applicable", True, issues

    code = record.reason_code.strip()
    if not code:
        issues.append("排除篇目缺 reason_code")
    elif code not in REASON_CODES:
        issues.append(f"排除理由码 {code!r} 不在分类体系内")
    detail = record.reason_detail.strip()
    if len(detail) < min_detail_chars:
        issues.append(f"排除理由明细长度 {len(detail)} < {min_detail_chars}")
    evidence_ok, evidence_issues = validate_paragraph_evidence(
        record.paragraph_evidence, min_quote_chars=min_quote_chars,
        required=require_evidence)
    issues.extend(evidence_issues)

    taxonomy = classify_reason(code)
    binding = "unbound"
    if code in REASON_CODES and taxonomy.get("human_override"):
        if not allow_human_override:
            issues.append(f"人工覆盖类理由 {code!r} 被配置禁用")
        if not (rule_human_disagreement or conflicts_with_016):
            issues.append(f"人工覆盖类理由 {code!r} 缺少规则/人工分歧或 016 冲突标记")
        binding = "human_override"
    else:
        # 理由码必须对应某条未命中的 required 资格条件的 reason_code。
        miss_required_reason_codes = {
            c.reason_code for c in criteria
            if c.required and c.criterion_id in outcome.miss_ids
        }
        if code in miss_required_reason_codes:
            binding = "criterion_miss"
        elif code in REASON_CODES:
            issues.append(
                f"排除理由码 {code!r} 未绑定任何未命中的 required 条件"
                f"（未命中条件={sorted(outcome.miss_ids)}）")
            binding = "mismatch"
    ok = not issues
    return ok, binding, evidence_ok, issues


def transition_adjudication(current: str, event: str) -> str:
    """复核状态机转移；非法 (状态, 事件) 组合抛 AdjudicationError。"""
    if current not in ADJ_STATES:
        raise AdjudicationError(f"非法复核状态：{current!r}")
    table: dict[tuple[str, str], str] = {
        (ADJ_STATE_NOT_REQUIRED, ADJ_EVENT_FLAG): ADJ_STATE_PENDING,
        (ADJ_STATE_PENDING, ADJ_EVENT_PROVIDE): ADJ_STATE_RESOLVED,
        (ADJ_STATE_PENDING, ADJ_EVENT_REJECT): ADJ_STATE_INVALID,
        (ADJ_STATE_RESOLVED, ADJ_EVENT_CONFIRM): ADJ_STATE_RESOLVED,
        (ADJ_STATE_RESOLVED, ADJ_EVENT_REOPEN): ADJ_STATE_PENDING,
        (ADJ_STATE_INVALID, ADJ_EVENT_REOPEN): ADJ_STATE_PENDING,
    }
    key = (current, event)
    if key not in table:
        raise AdjudicationError(f"非法复核状态转移：{current!r} --{event}-->")
    return table[key]


def resolve_adjudication(record: FulltextRecord, *,
                         reviewer_disagreement: bool,
                         rule_human_disagreement: bool,
                         conflicts_with_016: bool,
                         reference: date,
                         min_reviewer_chars: int,
                         max_reviewer_chars: int) -> dict[str, Any]:
    """把分歧三来源映射为复核状态；缺复核材料一律 pending，绝不代填。"""
    needs = bool(reviewer_disagreement or rule_human_disagreement
                 or conflicts_with_016)
    if not needs:
        return {
            "needs_adjudication": False,
            "state": ADJ_STATE_NOT_REQUIRED,
            "adjudicator": "",
            "adjudication_date": "",
            "valid": True,
            "reasons": [],
            "detail": "无分歧来源，无需复核",
        }
    reasons: list[str] = []
    if reviewer_disagreement:
        reasons.append("reviewer_disagreement")
    if rule_human_disagreement:
        reasons.append("rule_human_disagreement")
    if conflicts_with_016:
        reasons.append("prior_016_conflict")
    has_material = bool(record.adjudicator.strip() and record.adjudication_date.strip()
                        and record.adjudication_decision.strip())
    if not has_material:
        return {
            "needs_adjudication": True,
            "state": ADJ_STATE_PENDING,
            "adjudicator": "",
            "adjudication_date": "",
            "valid": False,
            "reasons": reasons,
            "detail": "存在分歧但未录入复核人/日期/裁决，状态为待人工复核（程序不代填）",
        }
    reviewer_ok, reviewer_msg = validate_reviewer_id(
        record.adjudicator, min_chars=min_reviewer_chars,
        max_chars=max_reviewer_chars)
    date_ok, iso_date, date_msg = parse_adjudication_date(
        record.adjudication_date, reference)
    decision_ok = record.adjudication_decision == record.human_decision
    valid = reviewer_ok and date_ok and decision_ok
    state = ADJ_STATE_RESOLVED if valid else ADJ_STATE_INVALID
    detail_parts = [reviewer_msg, date_msg,
                    "裁决与最终判定一致" if decision_ok else "裁决与最终判定不一致"]
    return {
        "needs_adjudication": True,
        "state": state,
        "adjudicator": record.adjudicator.strip(),
        "adjudication_date": iso_date if date_ok else record.adjudication_date.strip(),
        "valid": bool(valid),
        "reasons": reasons,
        "detail": "；".join(detail_parts),
    }


def cohens_kappa(labels_a: Sequence[str], labels_b: Sequence[str],
                 categories: Sequence[str], *, epsilon: float) -> float:
    """真实 Cohen's kappa：(po - pe) / (1 - pe)，退化(pe≈1)时返回 0。"""
    if len(labels_a) != len(labels_b):
        raise AdjudicationError("两位标记员标签序列长度不一致")
    n = len(labels_a)
    if n == 0:
        return 0.0
    observed = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    count_a = Counter(labels_a)
    count_b = Counter(labels_b)
    expected = sum((count_a.get(c, 0) / n) * (count_b.get(c, 0) / n)
                   for c in categories)
    denominator = 1.0 - expected
    if abs(denominator) < epsilon:
        return 0.0
    return (observed - expected) / denominator


def reviewer_agreement_ratio(labels_a: Sequence[str],
                             labels_b: Sequence[str]) -> float:
    """两位标记员逐条一致比例。"""
    if len(labels_a) != len(labels_b) or not labels_a:
        return 0.0
    return sum(1 for a, b in zip(labels_a, labels_b) if a == b) / len(labels_a)


def check_prisma_identities(prisma: Mapping[str, Any]) -> dict[str, Any]:
    """复算 PRISMA 上游恒等式，返回逐条 holds 与整体 all_hold。"""
    def get_int(key: str) -> int | None:
        value = prisma.get(key)
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return int(value)
        return None

    identified = get_int("records_identified")
    duplicates = get_int("duplicates_removed")
    screened_ta = get_int("records_screened_ta")
    excluded_ta = get_int("records_excluded_ta")
    sought_ft = get_int("records_sought_fulltext")
    identities: list[dict[str, Any]] = []

    def add(name: str, lhs: int | None, rhs: int | None) -> None:
        holds = lhs is not None and rhs is not None and lhs == rhs
        identities.append({
            "name": name,
            "lhs": lhs,
            "rhs": rhs,
            "holds": bool(holds),
        })

    add("identified_minus_duplicates_equals_screened_ta",
        (identified - duplicates) if identified is not None and duplicates is not None else None,
        screened_ta)
    add("screened_ta_minus_excluded_ta_equals_sought_fulltext",
        (screened_ta - excluded_ta) if screened_ta is not None and excluded_ta is not None else None,
        sought_ft)
    add("sought_fulltext_nonnegative",
        sought_ft if sought_ft is not None else None,
        abs(sought_ft) if sought_ft is not None else None)
    all_hold = bool(identities) and all(item["holds"] for item in identities)
    return {
        "identities": identities,
        "all_hold": all_hold,
        "detail": "; ".join(
            f"{item['name']}:{item['lhs']}=={item['rhs']}={int(item['holds'])}"
            for item in identities),
    }


def verify_count_conservation(verdicts: Sequence[ScreeningVerdict]) -> dict[str, Any]:
    """全文评估数 = 纳入 + 排除（+ 未决，必须为 0），并复算机器判定计数。"""
    assessed = len(verdicts)
    included = sum(1 for v in verdicts if v.final_decision == DECISION_INCLUDE)
    excluded = sum(1 for v in verdicts if v.final_decision == DECISION_EXCLUDE)
    undecided = assessed - included - excluded
    machine_included = sum(1 for v in verdicts
                           if v.machine_decision == DECISION_INCLUDE)
    machine_excluded = sum(1 for v in verdicts
                           if v.machine_decision == DECISION_EXCLUDE)
    conserved = (undecided == 0 and included + excluded == assessed)
    return {
        "assessed": assessed,
        "included": included,
        "excluded": excluded,
        "undecided": undecided,
        "conserved": bool(conserved),
        "machine_included": machine_included,
        "machine_excluded": machine_excluded,
        "detail": (f"assessed={assessed}, included={included}, excluded={excluded}, "
                   f"undecided={undecided}"),
    }


def build_summary(verdicts: Sequence[ScreeningVerdict], *,
                  prisma_all_hold: bool,
                  upstream_available_count: int,
                  kappa_epsilon: float) -> ScreeningSummary:
    """从逐篇判定聚合出全批次汇总（全部数值来自真实复算）。"""
    conservation = verify_count_conservation(verdicts)
    reason_counter: Counter[str] = Counter()
    for verdict in verdicts:
        if verdict.final_decision == DECISION_EXCLUDE and verdict.reason_code:
            reason_counter[verdict.reason_code] += 1
    labels_a = [v.reviewer_a for v in verdicts if v.reviewer_a in DECISIONS]
    labels_b = [v.reviewer_b for v in verdicts if v.reviewer_b in DECISIONS]
    paired = [(v.reviewer_a, v.reviewer_b) for v in verdicts
              if v.reviewer_a in DECISIONS and v.reviewer_b in DECISIONS]
    agreement = reviewer_agreement_ratio([a for a, _ in paired],
                                         [b for _, b in paired])
    kappa = cohens_kappa([a for a, _ in paired], [b for _, b in paired],
                         sorted(DECISIONS), epsilon=kappa_epsilon)
    summary = ScreeningSummary(
        assessed=int(conservation["assessed"]),
        included=int(conservation["included"]),
        excluded=int(conservation["excluded"]),
        undecided=int(conservation["undecided"]),
        conserved=bool(conservation["conserved"]),
        machine_included=int(conservation["machine_included"]),
        machine_excluded=int(conservation["machine_excluded"]),
        rule_human_disagreement_count=sum(
            1 for v in verdicts if v.rule_human_disagreement),
        reviewer_disagreement_count=sum(
            1 for v in verdicts if v.reviewer_a in DECISIONS
            and v.reviewer_b in DECISIONS and v.reviewer_a != v.reviewer_b),
        prior_016_conflict_count=sum(1 for v in verdicts if v.conflicts_with_016),
        needs_adjudication_count=sum(1 for v in verdicts if v.needs_adjudication),
        resolved_count=sum(1 for v in verdicts
                           if v.adjudication_state == ADJ_STATE_RESOLVED),
        pending_count=sum(1 for v in verdicts
                          if v.adjudication_state == ADJ_STATE_PENDING),
        invalid_count=sum(1 for v in verdicts
                          if v.adjudication_state == ADJ_STATE_INVALID),
        exclusion_with_reason_count=sum(
            1 for v in verdicts
            if v.final_decision == DECISION_EXCLUDE and v.reason_code),
        exclusion_with_evidence_count=sum(
            1 for v in verdicts
            if v.final_decision == DECISION_EXCLUDE and v.evidence_ok),
        reason_code_counts=dict(reason_counter),
        reviewer_agreement_value=float(agreement),
        cohens_kappa_value=float(kappa),
        prisma_all_hold=bool(prisma_all_hold),
        upstream_available_count=int(upstream_available_count),
    )
    # labels_a/labels_b 在无配对时为 0，避免未使用变量告警（真实计算占位）。
    _ = (len(labels_a), len(labels_b))
    return summary


def build_conflict_review_list(verdicts: Sequence[ScreeningVerdict]) -> list[dict[str, Any]]:
    """与 016 先前判定冲突的篇目单独复核清单（验收要求）。"""
    reviews: list[dict[str, Any]] = []
    for verdict in verdicts:
        if not verdict.conflicts_with_016:
            continue
        reviews.append({
            "record_id": verdict.record_id,
            "title": verdict.title,
            "prior_016_decision": verdict.prior_016_decision,
            "final_decision": verdict.final_decision,
            "machine_decision": verdict.machine_decision,
            "needs_adjudication": bool(verdict.needs_adjudication),
            "adjudication_state": verdict.adjudication_state,
            "review_scope": "单独复核：与 016 标题摘要阶段判定不一致",
        })
    return reviews


# ---------------------------------------------------------------------------
# 6. 输入装载 + 016/017 上游可选衔接 + PRISMA 交叉核对
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "min_reason_detail_chars": int(ctx.config_value(
            "min_reason_detail_chars", DEFAULT_MIN_REASON_DETAIL_CHARS)),
        "min_quote_chars": int(ctx.config_value(
            "min_quote_chars", DEFAULT_MIN_QUOTE_CHARS)),
        "min_reviewer_id_chars": int(ctx.config_value(
            "min_reviewer_id_chars", DEFAULT_MIN_REVIEWER_ID_CHARS)),
        "max_reviewer_id_chars": int(ctx.config_value(
            "max_reviewer_id_chars", DEFAULT_MAX_REVIEWER_ID_CHARS)),
        "kappa_degenerate_epsilon": float(ctx.config_value(
            "kappa_degenerate_epsilon", DEFAULT_KAPPA_DEGENERATE_EPSILON)),
        "allow_human_override": bool(ctx.config_value(
            "allow_human_override", DEFAULT_ALLOW_HUMAN_OVERRIDE)),
        "require_paragraph_evidence": bool(ctx.config_value(
            "require_paragraph_evidence", DEFAULT_REQUIRE_PARAGRAPH_EVIDENCE)),
        "reference_date_fallback": str(ctx.config_value(
            "reference_date_fallback", DEFAULT_REFERENCE_DATE_FALLBACK)),
    }


def load_screening_dataset(ctx: Any, config: Mapping[str, Any]) -> ScreeningDataset:
    """装载并结构化输入材料：资格条件、逐篇记录、PRISMA 声明、组合表达式。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise RecordSchemaError("018_input.json 顶层必须是对象")

    raw_criteria = payload.get("criteria")
    if not isinstance(raw_criteria, list):
        raise CriteriaSchemaError("018_input.json 缺 criteria 数组")
    criteria = [Criterion.from_dict(c) if isinstance(c, Mapping) else Criterion()
                for c in raw_criteria]

    raw_records = payload.get("records")
    if not isinstance(raw_records, list):
        raise RecordSchemaError("018_input.json 缺 records 数组")
    records = [FulltextRecord.from_dict(r) if isinstance(r, Mapping)
               else FulltextRecord() for r in raw_records]

    raw_prisma = payload.get("prisma_upstream", {})
    prisma = dict(raw_prisma) if isinstance(raw_prisma, Mapping) else {}

    expression = normalize_whitespace(str(payload.get("decision_expression", "") or ""))
    if not expression:
        expression = build_default_expression(criteria)

    reference_raw = payload.get("reference_date", "")
    if not normalize_whitespace(reference_raw):
        reference_raw = config.get("reference_date_fallback", "")
    reference = parse_reference_date(reference_raw)

    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    dataset = ScreeningDataset(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        reference_date=reference.isoformat(),
        source_label=normalize_whitespace(str(payload.get("source_label", ""))),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        data_origin=origin,
        prisma_upstream=prisma,
        criteria=criteria,
        records=records,
        decision_expression=expression,
        config=dict(config),
    )
    return dataset


def validate_dataset(dataset: ScreeningDataset) -> list[str]:
    """把载入后的整体材料做一次阻断级校验；返回问题清单（非空即停止产出）。"""
    issues: list[str] = []
    issues.extend(validate_criteria(dataset.criteria))
    criteria_fields = [c.field for c in dataset.criteria]
    seen_ids: set[str] = set()
    if not dataset.records:
        issues.append("records 为空，没有可全文评估的篇目")
    for index, record in enumerate(dataset.records):
        where = f"records[{index}]"
        issues.extend(f"{where}({record.record_id}): {msg}"
                      for msg in validate_record_schema(
                          record, criteria_fields=criteria_fields))
        if record.record_id in seen_ids:
            issues.append(f"{where}: record_id 重复 {record.record_id!r}")
        seen_ids.add(record.record_id)
    try:
        parse_expression(dataset.decision_expression)
    except ExpressionError as exc:
        issues.append(f"decision_expression 非法：{exc}")
    # 表达式引用的变量必须都是已定义的条件 id。
    defined = {c.criterion_id for c in dataset.criteria}
    for kind, text in tokenize_expression(dataset.decision_expression):
        if kind == "IDENT" and text not in defined:
            issues.append(f"decision_expression 引用未定义条件变量：{text!r}")
    return issues


def _probe_016(view: Any) -> UpstreamLink:
    """可选读取 016 主产物 CSV 与 PRISMA 计数，异常一律如实记录。"""
    link = UpstreamLink(step=16, artifact="016_screening_ta.csv",
                        kind="title_abstract_screening")
    if view is None:
        link.available = False
        link.detail = ("016 产物缺失（可选衔接，未读取）；PRISMA 衔接改用输入自带 "
                       "prisma_upstream 声明，不补造上游计数")
        return link
    link.available = True
    try:
        rows = view.csv()
        link.row_count = len(rows)
        decisions = Counter(str(row.get("decision", "")) for row in rows)
        link.metrics["decision_counts"] = dict(decisions)
        link.detail = "已读取 016 主产物 CSV 的决策分布"
    except Exception as exc:  # noqa: BLE001
        link.parse_error = f"016_csv: {type(exc).__name__}: {exc}"
        link.detail = "016 主产物读取失败，已如实记录"
    try:
        prisma_payload = view.json(name="016_prisma.json")
        if isinstance(prisma_payload, Mapping):
            link.metrics["prisma_payload"] = dict(prisma_payload)
    except Exception as exc:  # noqa: BLE001
        suffix = f"016_prisma: {type(exc).__name__}: {exc}"
        link.parse_error = f"{link.parse_error}; {suffix}" if link.parse_error else suffix
    return link


def _probe_017(view: Any) -> UpstreamLink:
    """可选读取 017 目录型全文产物；缺失时如实说明段落证据来自输入。"""
    link = UpstreamLink(step=17, artifact="017_fulltexts", kind="fulltext_retrieval")
    if view is None:
        link.available = False
        link.detail = ("017 目录型产物 017_fulltexts/ 缺失（如实记录）；全文正文未读取，"
                       "段落级证据完全来自输入录入，程序不补造全文正文")
        return link
    link.available = True
    try:
        files = view.files()
        link.row_count = len(files)
        link.metrics["artifact_file_count"] = len(files)
        link.detail = "已读取 017 全文产物目录文件清单"
    except Exception as exc:  # noqa: BLE001
        link.parse_error = f"017_files: {type(exc).__name__}: {exc}"
        link.detail = "017 全文目录读取失败，已如实记录"
    return link


def probe_upstream(ctx: Any) -> list[UpstreamLink]:
    """对 016 / 017 做可选衔接，返回两条如实记录（含缺失分支）。"""
    links: list[UpstreamLink] = []
    view_016 = ctx.upstream(16, optional=True)
    links.append(_probe_016(view_016))
    view_017 = ctx.upstream(17, optional=True)
    links.append(_probe_017(view_017))
    return links


def reconcile_prisma(prisma_upstream: Mapping[str, Any],
                     links: Sequence[UpstreamLink],
                     assessed: int) -> dict[str, Any]:
    """PRISMA 衔接：输入恒等式复算 + 与 016 产物交叉核对 + 本批次差额记录。"""
    identities = check_prisma_identities(prisma_upstream)
    sought = prisma_upstream.get("records_sought_fulltext")
    sought_int = int(sought) if isinstance(sought, (int, float)) and not isinstance(sought, bool) else None
    gap = (sought_int - assessed) if sought_int is not None else None
    cross_checks: list[dict[str, Any]] = []
    for link in links:
        if link.step != 16:
            continue
        if not link.available:
            cross_checks.append({
                "source": "upstream_016",
                "status": "missing",
                "detail": "016 产物缺失，无法与输入 prisma_upstream 交叉核对",
            })
            continue
        payload = link.metrics.get("prisma_payload")
        if not isinstance(payload, Mapping):
            cross_checks.append({
                "source": "upstream_016",
                "status": "no_payload",
                "detail": "016 产物可读但未提供 prisma 计数字段，无法交叉核对",
            })
            continue
        counts = payload.get("counts") if isinstance(payload.get("counts"), Mapping) else payload
        for key in ("records_identified", "records_screened_ta",
                    "records_excluded_ta"):
            if key in counts and key in prisma_upstream:
                upstream_value = counts.get(key)
                input_value = prisma_upstream.get(key)
                cross_checks.append({
                    "source": "upstream_016",
                    "status": "compared",
                    "field": key,
                    "upstream_value": upstream_value,
                    "input_value": input_value,
                    "consistent": bool(upstream_value == input_value),
                })
    return {
        "input_prisma": dict(prisma_upstream),
        "identities": identities["identities"],
        "identities_all_hold": bool(identities["all_hold"]),
        "identity_detail": identities["detail"],
        "upstream_cross_checks": cross_checks,
        "batch_assessed": int(assessed),
        "declared_sought_fulltext": sought_int,
        "batch_vs_declared_gap": gap,
        "gap_note": ("本批次为自检/录入子集，与上游声明的全文获取数存在差额；"
                     "差额需人工核对，程序不补齐其余篇目的判定"),
        "batch_within_declared": bool(
            gap is not None and gap >= 0),
        "upstream_links": [link.to_dict() for link in links],
    }


# ---------------------------------------------------------------------------
# 7. 逐篇判定装配（把规则引擎、理由校验、状态机、分歧绑定成 verdict）
# ---------------------------------------------------------------------------


def build_verdict(record: FulltextRecord, dataset: ScreeningDataset,
                  config: Mapping[str, Any]) -> ScreeningVerdict:
    """对单篇记录装配完整判定：机器判定、最终判定、理由绑定、复核状态。"""
    outcome = evaluate_record_rules(record, dataset.criteria,
                                    dataset.decision_expression)
    reviewer_disagreement = bool(
        record.reviewer_a in DECISIONS and record.reviewer_b in DECISIONS
        and record.reviewer_a != record.reviewer_b)
    rule_human_disagreement = bool(outcome.machine_decision != record.human_decision)
    conflicts_with_016 = bool(
        record.prior_016_decision in DECISIONS
        and record.prior_016_decision != record.human_decision)

    ok, binding, evidence_ok, reason_issues = validate_reason_binding(
        record, outcome, dataset.criteria,
        min_detail_chars=int(config["min_reason_detail_chars"]),
        min_quote_chars=int(config["min_quote_chars"]),
        require_evidence=bool(config["require_paragraph_evidence"]),
        allow_human_override=bool(config["allow_human_override"]),
        rule_human_disagreement=rule_human_disagreement,
        conflicts_with_016=conflicts_with_016)

    reference = parse_reference_date(dataset.reference_date)
    adjudication = resolve_adjudication(
        record,
        reviewer_disagreement=reviewer_disagreement,
        rule_human_disagreement=rule_human_disagreement,
        conflicts_with_016=conflicts_with_016,
        reference=reference,
        min_reviewer_chars=int(config["min_reviewer_id_chars"]),
        max_reviewer_chars=int(config["max_reviewer_id_chars"]),
    )

    taxonomy = classify_reason(record.reason_code.strip())
    evidence = record.paragraph_evidence
    verdict = ScreeningVerdict(
        record_id=record.record_id,
        title=record.title,
        machine_decision=outcome.machine_decision,
        final_decision=record.human_decision,
        decision_source="human",
        decision_expression=outcome.expression,
        expression_value=bool(outcome.expression_value),
        expression_trace=outcome.expression_trace,
        hit_conditions=list(outcome.hit_ids),
        miss_conditions=list(outcome.miss_ids),
        reason_code=record.reason_code.strip(),
        reason_label=str(taxonomy.get("label", "")),
        reason_category=str(taxonomy.get("category", "unknown")),
        reason_detail=record.reason_detail.strip(),
        reason_binding=binding,
        reason_required_ok=bool(ok),
        evidence_ok=bool(evidence_ok),
        evidence_section=evidence.section.strip(),
        evidence_locator=evidence.locator.strip(),
        evidence_quote=evidence.quote.strip(),
        reviewer_a=record.reviewer_a,
        reviewer_b=record.reviewer_b,
        reviewer_agreement=bool(not reviewer_disagreement),
        prior_016_decision=record.prior_016_decision,
        conflicts_with_016=bool(conflicts_with_016),
        rule_human_disagreement=bool(rule_human_disagreement),
        needs_adjudication=bool(adjudication["needs_adjudication"]),
        adjudication_state=str(adjudication["state"]),
        adjudicator=str(adjudication["adjudicator"]),
        adjudication_date=str(adjudication["adjudication_date"]),
        adjudication_valid=bool(adjudication["valid"]),
        prisma_bucket=(PRISMA_BUCKET_INCLUDED if record.human_decision == DECISION_INCLUDE
                       else PRISMA_BUCKET_EXCLUDED),
        issues=list(reason_issues),
    )
    return verdict


# ---------------------------------------------------------------------------
# 8. 渲染：CSV / 结构化 JSON / Markdown 报告 / 自测与核验记录
# ---------------------------------------------------------------------------


def render_csv_rows(verdicts: Sequence[ScreeningVerdict]) -> list[dict[str, Any]]:
    """把逐篇判定渲染成主产物 CSV 的行；字段固定为 CSV_FIELDS 顺序。"""
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        row = verdict.to_dict()
        row["issues"] = list(verdict.issues)
        rows.append({key: row.get(key, "") for key in CSV_FIELDS})
    return rows


def render_rule_assessment(verdicts: Sequence[ScreeningVerdict],
                           dataset: ScreeningDataset) -> dict[str, Any]:
    """逐篇规则引擎明细：命中/未命中条件 + 组合表达式求值 trace。"""
    entries: list[dict[str, Any]] = []
    for record, verdict in zip(dataset.records, verdicts):
        outcome = evaluate_record_rules(record, dataset.criteria,
                                        dataset.decision_expression)
        entries.append({
            "record_id": record.record_id,
            "decision_expression": outcome.expression,
            "variables": outcome.variables,
            "criterion_results": [r.to_dict() for r in outcome.criterion_results],
            "expression_trace": outcome.expression_trace,
            "expression_value": outcome.expression_value,
            "machine_decision": outcome.machine_decision,
            "hit_ids": outcome.hit_ids,
            "miss_ids": outcome.miss_ids,
            "final_decision": verdict.final_decision,
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "default_expression_note": ("显式 decision_expression 优先；缺省时由 "
                                    "required 条件 AND、非 required 条件 NOT 构造"),
        "criteria": [c.to_dict() for c in dataset.criteria],
        "expression": dataset.decision_expression,
        "entries": entries,
    }


def render_exclusion_reasons(verdicts: Sequence[ScreeningVerdict],
                             dataset: ScreeningDataset,
                             config: Mapping[str, Any]) -> dict[str, Any]:
    """排除理由分类统计 + 逐篇必填校验回执。"""
    excluded = [v for v in verdicts if v.final_decision == DECISION_EXCLUDE]
    per_record: list[dict[str, Any]] = []
    criteria = dataset.criteria
    for record, verdict in zip(dataset.records, verdicts):
        if verdict.final_decision != DECISION_EXCLUDE:
            continue
        outcome = evaluate_record_rules(record, criteria, dataset.decision_expression)
        ok, binding, evidence_ok, issues = validate_reason_binding(
            record, outcome, criteria,
            min_detail_chars=int(config["min_reason_detail_chars"]),
            min_quote_chars=int(config["min_quote_chars"]),
            require_evidence=bool(config["require_paragraph_evidence"]),
            allow_human_override=bool(config["allow_human_override"]),
            rule_human_disagreement=verdict.rule_human_disagreement,
            conflicts_with_016=verdict.conflicts_with_016)
        per_record.append({
            "record_id": verdict.record_id,
            "reason_code": verdict.reason_code,
            "reason_label": verdict.reason_label,
            "reason_category": verdict.reason_category,
            "reason_binding": binding,
            "reason_required_ok": bool(ok),
            "evidence_ok": bool(evidence_ok),
            "evidence_section": verdict.evidence_section,
            "evidence_locator": verdict.evidence_locator,
            "evidence_quote": verdict.evidence_quote,
            "issues": issues,
        })
    reason_counts = Counter(v.reason_code for v in excluded if v.reason_code)
    return {
        "step": STEP_NUM,
        "taxonomy": {code: dict(info) for code, info in REASON_TAXONOMY.items()},
        "excluded_count": len(excluded),
        "reason_code_counts": dict(reason_counts),
        "min_reason_detail_chars": int(config["min_reason_detail_chars"]),
        "min_quote_chars": int(config["min_quote_chars"]),
        "require_paragraph_evidence": bool(config["require_paragraph_evidence"]),
        "per_record": per_record,
    }


def render_adjudication(verdicts: Sequence[ScreeningVerdict]) -> dict[str, Any]:
    """分歧与复核状态机明细：三来源分歧 + 状态 + 复核材料回执。"""
    queue: list[dict[str, Any]] = []
    for verdict in verdicts:
        queue.append({
            "record_id": verdict.record_id,
            "reviewer_a": verdict.reviewer_a,
            "reviewer_b": verdict.reviewer_b,
            "reviewer_agreement": bool(verdict.reviewer_agreement),
            "rule_human_disagreement": bool(verdict.rule_human_disagreement),
            "prior_016_decision": verdict.prior_016_decision,
            "conflicts_with_016": bool(verdict.conflicts_with_016),
            "needs_adjudication": bool(verdict.needs_adjudication),
            "adjudication_state": verdict.adjudication_state,
            "adjudicator": verdict.adjudicator,
            "adjudication_date": verdict.adjudication_date,
            "adjudication_valid": bool(verdict.adjudication_valid),
        })
    return {
        "step": STEP_NUM,
        "states": list(ADJ_STATES),
        "events": [ADJ_EVENT_FLAG, ADJ_EVENT_PROVIDE, ADJ_EVENT_CONFIRM,
                   ADJ_EVENT_REJECT, ADJ_EVENT_REOPEN],
        "transition_note": "not_required --flag--> pending --provide--> resolved；"
                           "缺复核材料保持 pending，程序不代填复核人/日期",
        "queue": queue,
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """把 self_test() 结果写成结构化记录。"""
    passed = sum(1 for c in cases if c.get("passed"))
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "all_passed": bool(cases) and passed == len(cases),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(dataset: ScreeningDataset,
                                issues: Sequence[str],
                                verdicts: Sequence[ScreeningVerdict],
                                summary: ScreeningSummary,
                                prisma_link: Mapping[str, Any]) -> dict[str, Any]:
    """验收核验汇总：阻断级问题、逐篇问题、守恒、PRISMA 恒等式、血缘声明。"""
    per_record_issues = [
        {"record_id": v.record_id, "issues": list(v.issues)}
        for v in verdicts if v.issues
    ]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "data_origin": dataset.data_origin,
        "synthetic": bool(dataset.synthetic),
        "notice": dataset.notice,
        "blocking_schema_issues": list(issues),
        "per_record_issues": per_record_issues,
        "reason_required_failure_count": sum(
            1 for v in verdicts if not v.reason_required_ok),
        "evidence_failure_count": sum(
            1 for v in verdicts if v.final_decision == DECISION_EXCLUDE
            and not v.evidence_ok),
        "count_conservation": {
            "assessed": summary.assessed,
            "included": summary.included,
            "excluded": summary.excluded,
            "conserved": bool(summary.conserved),
        },
        "prisma_identities_all_hold": bool(prisma_link.get("identities_all_hold", False)),
        "statement": ("程序只做规则求值、必填校验、计数复算与状态记录；"
                      "不代写研究判定，不伪造复核，不补齐上游缺失数据"),
    }


def render_markdown(dataset: ScreeningDataset,
                    verdicts: Sequence[ScreeningVerdict],
                    summary: ScreeningSummary,
                    prisma_link: Mapping[str, Any],
                    conflicts: Sequence[Mapping[str, Any]],
                    checks: Sequence[Check]) -> str:
    """Markdown 报告：规格、逐篇表、计数守恒、PRISMA 衔接、复核队列、断言表。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# {spec.number} {spec.slug} · 全文资格筛查报告",
        "",
        "> 本报告由程序依据本次真实输入复算生成；所有判定值来自录入材料，"
        "程序不代写研究内容，不伪造上游缺失数据。",
        "",
        "## 1. 规格与来源",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["主产物", spec.artifact],
             ["验收标准", spec.acceptance],
             ["数据来源", dataset.data_origin],
             ["来源标签", dataset.source_label],
             ["参考日期", dataset.reference_date],
             ["合成标记", str(bool(dataset.synthetic))],
             ["notice", dataset.notice]],
        ),
        "## 2. 资格条件与组合表达式",
        "",
        io.markdown_table(
            ["条件", "字段", "运算符", "期望", "必需", "理由码", "说明"],
            [[c.criterion_id, c.field, c.operator, str(c.expected),
              str(bool(c.required)), c.reason_code, c.description]
             for c in dataset.criteria],
        ),
        "",
        f"判定表达式：`{dataset.decision_expression}`",
        "",
        "## 3. 逐篇判定",
        "",
        io.markdown_table(
            ["篇目", "机器判定", "最终判定", "命中", "未命中", "理由码",
             "绑定", "证据", "复核状态"],
            [[v.record_id, v.machine_decision, v.final_decision,
              ",".join(v.hit_conditions), ",".join(v.miss_conditions),
              v.reason_code or "-", v.reason_binding,
              "齐全" if v.evidence_ok else "缺失", v.adjudication_state]
             for v in verdicts],
        ),
        "## 4. 纳入/排除计数守恒",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["全文评估数", summary.assessed],
             ["纳入", summary.included],
             ["排除", summary.excluded],
             ["未决", summary.undecided],
             ["守恒(评估=纳入+排除)", str(bool(summary.conserved))],
             ["机器纳入", summary.machine_included],
             ["机器排除", summary.machine_excluded],
             ["规则/人工分歧", summary.rule_human_disagreement_count],
             ["双人标记分歧", summary.reviewer_disagreement_count],
             ["与 016 冲突", summary.prior_016_conflict_count],
             ["待复核", summary.pending_count],
             ["已复核", summary.resolved_count],
             ["双人一致比例", round(summary.reviewer_agreement_value, 6)],
             ["一致性度量", round(summary.cohens_kappa_value, 6)]],
        ),
        "## 5. PRISMA 计数衔接",
        "",
        io.markdown_table(
            ["恒等式", "左值", "右值", "成立"],
            [[item["name"], str(item["lhs"]), str(item["rhs"]),
              str(bool(item["holds"]))]
             for item in prisma_link.get("identities", [])],
        ),
        "",
        f"上游声明全文获取数：`{prisma_link.get('declared_sought_fulltext')}`；"
        f"本批次评估数：`{prisma_link.get('batch_assessed')}`；"
        f"差额：`{prisma_link.get('batch_vs_declared_gap')}`。"
        f" {prisma_link.get('gap_note', '')}",
        "",
        "## 6. 上游衔接状态（存在才读，缺失如实记录）",
        "",
        io.markdown_table(
            ["步骤", "可用", "产物", "读取行数", "解析错误", "说明"],
            [[link["step"], str(bool(link["available"])), link["artifact"],
              link["row_count"], link["parse_error"] or "-", link["detail"]]
             for link in prisma_link.get("upstream_links", [])],
        ),
        "## 7. 与 016 判定冲突篇目（单独复核）",
        "",
        io.markdown_table(
            ["篇目", "016 判定", "最终判定", "机器判定", "需复核", "状态"],
            [[c["record_id"], c["prior_016_decision"], c["final_decision"],
              c["machine_decision"], str(bool(c["needs_adjudication"])),
              c["adjudication_state"]]
             for c in conflicts] or [["无", "-", "-", "-", "-", "-"]],
        ),
        "## 8. 验收断言",
        "",
        io.markdown_table(
            ["断言", "通过", "依据"],
            [[c.name, "是" if c.passed else "否", c.detail] for c in checks],
        ),
        "## 9. 口径说明",
        "",
        "- 最终判定采用录入的人工判定；机器判定仅作对照，不一致时登记分歧并复核。",
        "- 全文级排除要求理由码在分类体系内、理由明细非空、段落级证据齐全。",
        "- 分歧篇目缺复核人/日期/裁决时状态为 pending，程序不代填、不谎称已复核。",
        "- 上游产物缺失或解析失败在衔接清单中如实记录，程序不补齐 PRISMA 差额。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（不依赖任何外部文件或网络）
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


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _sample_criteria() -> list[Criterion]:
    """自测专用的最小条件集（仅由 self_test 使用，不是正文科研数据）。"""
    return [
        Criterion(criterion_id="A", field="design", operator="in",
                  expected=["rct", "controlled"], required=True,
                  reason_code="WRONG_STUDY_DESIGN", description="设计条件"),
        Criterion(criterion_id="B", field="size", operator="gte",
                  expected=30, required=True,
                  reason_code="INSUFFICIENT_DATA", description="样本量条件"),
        Criterion(criterion_id="C", field="preprint", operator="eq",
                  expected=True, required=False,
                  reason_code="NOT_PEER_REVIEWED", description="预印本命中即排除"),
    ]


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，含已知参考值；覆盖全部关键算法与数据模型往返。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与骨架 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches", spec_of(STEP_NUM).artifact_rel,
                       "018_screening_ft.csv"))
    cases.append(_case("artifact_is_file", spec_of(STEP_NUM).artifact_is_dir, False))
    cases.append(_case("csv_field_count", len(CSV_FIELDS), 33))
    cases.append(_case("taxonomy_code_count", len(REASON_CODES), 13))

    # --- 文本与类型归一 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n c  "), "a b c"))
    cases.append(_case("normalize_token_punct",
                       normalize_token("Randomized, Controlled!"),
                       "randomized controlled"))
    cases.append(_case("to_bool_true_str", to_bool("YES"), True))
    cases.append(_case("to_bool_false_str", to_bool("0"), False))
    cases.append(_case("to_bool_cn_true", to_bool("是"), True))
    cases.append(_case("loose_equal_bool", loose_equal(True, "true"), True))
    cases.append(_case("loose_equal_casefold", loose_equal("RCT", "rct"), True))
    cases.append(_case("loose_equal_numeric_str", loose_equal(30, "30"), True))
    cases.append(_case("loose_equal_none", loose_equal(None, None), True))
    cases.append(_case("as_number_bool", as_number(True), 1.0))
    cases.append(_case("coerce_expected_csv",
                       coerce_expected_list("en, zh"), ["en", "zh"]))
    cases.append(_case("coerce_expected_list",
                       coerce_expected_list(["a", "b"]), ["a", "b"]))

    # --- 日期解析与校验 ---
    cases.append(_case("parse_date_iso", parse_reference_date("2026-11-15").isoformat(),
                       "2026-11-15"))
    cases.append(_case("parse_date_slash", parse_reference_date("2026/3/4").isoformat(),
                       "2026-03-04"))
    cases.append(_case("parse_date_cn", parse_reference_date("2026年3月4日").isoformat(),
                       "2026-03-04"))
    cases.append(_case("parse_date_bad_raises",
                       _expect_raises(lambda: parse_reference_date("2026-02-30"),
                                      RecordSchemaError), True))
    ref = parse_reference_date("2026-11-15")
    cases.append(_case("adj_date_valid",
                       parse_adjudication_date("2026-11-10", ref)[0], True))
    cases.append(_case("adj_date_future",
                       parse_adjudication_date("2026-12-01", ref)[0], False))
    cases.append(_case("adj_date_badfmt",
                       parse_adjudication_date("not-a-date", ref)[0], False))
    cases.append(_case("reviewer_id_valid",
                       validate_reviewer_id("R9", min_chars=1, max_chars=40)[0], True))
    cases.append(_case("reviewer_id_bad",
                       validate_reviewer_id("bad id!", min_chars=1, max_chars=40)[0], False))

    # --- 单条件求值（已知参考值） ---
    cases.append(_case("op_eq_true", operator_matches("eq", True, True)[0], True))
    cases.append(_case("op_eq_false", operator_matches("eq", False, True)[0], False))
    cases.append(_case("op_ne", operator_matches("ne", "x", "y")[0], True))
    cases.append(_case("op_in_hit", operator_matches("in", "rct", ["rct", "controlled"])[0], True))
    cases.append(_case("op_in_miss",
                       operator_matches("in", "cohort", ["rct", "controlled"])[0], False))
    cases.append(_case("op_not_in", operator_matches("not_in", "fr", ["en", "zh"])[0], True))
    cases.append(_case("op_gte_true", operator_matches("gte", 64, 30)[0], True))
    cases.append(_case("op_gte_false", operator_matches("gte", 18, 30)[0], False))
    cases.append(_case("op_lt", operator_matches("lt", 2, 5)[0], True))
    cases.append(_case("op_contains", operator_matches("contains", "Randomized Trial", "trial")[0], True))
    cases.append(_case("op_is_false", operator_matches("is_false", False, None)[0], True))
    cases.append(_case("op_unknown_raises",
                       _expect_raises(lambda: operator_matches("zzz", 1, 1),
                                      CriteriaSchemaError), True))
    crit_b = _sample_criteria()[1]
    cases.append(_case("eval_criterion_hit",
                       evaluate_criterion(crit_b, {"size": 64}).hit, True))
    cases.append(_case("eval_criterion_miss",
                       evaluate_criterion(crit_b, {"size": 18}).hit, False))
    cases.append(_case("eval_criterion_missing_field",
                       evaluate_criterion(crit_b, {}).hit, False))
    cases.append(_case("eval_criterion_explain_contains",
                       "未命中" in evaluate_criterion(crit_b, {"size": 18}).explanation, True))

    # --- 组合表达式 tokenize / parse / eval（AND/OR/NOT 与优先级） ---
    cases.append(_case("tokenize_count",
                       len(tokenize_expression("A AND NOT (B OR C)")), 8))
    cases.append(_case("parse_root_or",
                       parse_expression("A OR B")[0], "OR"))
    cases.append(_case("parse_precedence",
                       parse_expression("A AND B OR C")[0], "OR"))
    cases.append(_case("parse_not_wrap",
                       parse_expression("NOT A")[0], "NOT"))
    cases.append(_case("eval_and_tt",
                       eval_expression(parse_expression("A AND B"),
                                       {"A": True, "B": True})[0], True))
    cases.append(_case("eval_and_tf",
                       eval_expression(parse_expression("A AND B"),
                                       {"A": True, "B": False})[0], False))
    cases.append(_case("eval_or_ft",
                       eval_expression(parse_expression("A OR B"),
                                       {"A": False, "B": True})[0], True))
    cases.append(_case("eval_not",
                       eval_expression(parse_expression("NOT A"), {"A": False})[0], True))
    cases.append(_case("eval_compound",
                       eval_expression(parse_expression("(A OR B) AND NOT C"),
                                       {"A": False, "B": True, "C": False})[0], True))
    cases.append(_case("eval_compound_blocked",
                       eval_expression(parse_expression("(A OR B) AND NOT C"),
                                       {"A": False, "B": True, "C": True})[0], False))
    cases.append(_case("eval_precedence_value",
                       eval_expression(parse_expression("A AND B OR C"),
                                       {"A": True, "B": False, "C": True})[0], True))
    cases.append(_case("eval_unknown_var_raises",
                       _expect_raises(
                           lambda: eval_expression(parse_expression("A AND Z"),
                                                   {"A": True}), ExpressionError), True))
    cases.append(_case("parse_bad_syntax_raises",
                       _expect_raises(lambda: parse_expression("A AND"),
                                      ExpressionError), True))
    cases.append(_case("parse_empty_raises",
                       _expect_raises(lambda: parse_expression(""),
                                      ExpressionError), True))
    cases.append(_case("eval_trace_nonempty",
                       bool(eval_expression(parse_expression("A AND B"),
                                           {"A": True, "B": False})[1]), True))
    cases.append(_case("build_default_expression",
                       build_default_expression(_sample_criteria()),
                       "A AND B AND NOT C"))
    cases.append(_case("build_default_no_required",
                       _expect_raises(
                           lambda: build_default_expression(
                               [Criterion(criterion_id="X", required=False)]),
                           CriteriaSchemaError), True))

    # --- 规则引擎整篇求值 ---
    sample = _sample_criteria()
    rec_ok = FulltextRecord(record_id="S1", human_decision="include",
                            criteria_values={"design": "rct", "size": 64, "preprint": False})
    rec_bad = FulltextRecord(record_id="S2", human_decision="exclude",
                             criteria_values={"design": "cohort", "size": 18, "preprint": False})
    rec_preprint = FulltextRecord(
        record_id="S2b", human_decision="exclude",
        criteria_values={"design": "rct", "size": 64, "preprint": True})
    outcome_ok = evaluate_record_rules(rec_ok, sample, "A AND B AND NOT C")
    outcome_bad = evaluate_record_rules(rec_bad, sample, "A AND B AND NOT C")
    outcome_preprint = evaluate_record_rules(rec_preprint, sample, "A AND B AND NOT C")
    cases.append(_case("rules_machine_include", outcome_ok.machine_decision, "include"))
    cases.append(_case("rules_machine_exclude", outcome_bad.machine_decision, "exclude"))
    cases.append(_case("rules_hit_ids", outcome_ok.hit_ids, ["A", "B"]))
    cases.append(_case("rules_miss_ids", outcome_bad.miss_ids, ["A", "B", "C"]))
    cases.append(_case("rules_expression_value", outcome_ok.expression_value, True))
    cases.append(_case("rules_optional_hit_excludes",
                       outcome_preprint.expression_value, False))

    # --- 段落证据与理由绑定 ---
    good_ev = ParagraphEvidence(section="Methods", locator="p.3 para1",
                                quote="Participants were randomly allocated to arms.")
    cases.append(_case("evidence_good",
                       validate_paragraph_evidence(good_ev, min_quote_chars=10,
                                                   required=True)[0], True))
    cases.append(_case("evidence_missing_quote",
                       validate_paragraph_evidence(
                           ParagraphEvidence(section="Methods", locator="p.1", quote=""),
                           min_quote_chars=10, required=True)[0], False))
    cases.append(_case("evidence_bad_locator",
                       validate_paragraph_evidence(
                           ParagraphEvidence(section="Methods", locator="nowhere",
                                             quote="A sufficiently long quote here."),
                           min_quote_chars=10, required=True)[0], False))
    cases.append(_case("evidence_not_required",
                       validate_paragraph_evidence(ParagraphEvidence(),
                                                   min_quote_chars=10,
                                                   required=False)[0], True))
    bound_rec = FulltextRecord(
        record_id="S3", human_decision="exclude", reason_code="INSUFFICIENT_DATA",
        reason_detail="样本量低于下限。", paragraph_evidence=good_ev,
        criteria_values={"design": "rct", "size": 18, "preprint": False})
    bound_outcome = evaluate_record_rules(bound_rec, sample, "A AND B AND NOT C")
    bound_ok, bound_kind, _, bound_issues = validate_reason_binding(
        bound_rec, bound_outcome, sample, min_detail_chars=4, min_quote_chars=10,
        require_evidence=True, allow_human_override=True,
        rule_human_disagreement=False, conflicts_with_016=False)
    cases.append(_case("reason_bound_ok", bound_ok, True))
    cases.append(_case("reason_bound_kind", bound_kind, "criterion_miss"))
    cases.append(_case("reason_bound_no_issues", len(bound_issues), 0))
    override_rec = FulltextRecord(
        record_id="S4", human_decision="exclude", reason_code="OUT_OF_SCOPE",
        reason_detail="主题超出范围，人工判定排除。", paragraph_evidence=good_ev,
        criteria_values={"design": "rct", "size": 64, "preprint": False})
    override_outcome = evaluate_record_rules(override_rec, sample, "A AND B AND NOT C")
    ov_ok, ov_kind, _, _ = validate_reason_binding(
        override_rec, override_outcome, sample, min_detail_chars=4,
        min_quote_chars=10, require_evidence=True, allow_human_override=True,
        rule_human_disagreement=True, conflicts_with_016=False)
    cases.append(_case("reason_override_ok", ov_ok, True))
    cases.append(_case("reason_override_kind", ov_kind, "human_override"))
    ov_bad, _, _, ov_bad_issues = validate_reason_binding(
        override_rec, override_outcome, sample, min_detail_chars=4,
        min_quote_chars=10, require_evidence=True, allow_human_override=True,
        rule_human_disagreement=False, conflicts_with_016=False)
    cases.append(_case("reason_override_requires_disagreement", ov_bad, False))
    cases.append(_case("reason_override_issue_recorded", len(ov_bad_issues) > 0, True))
    cases.append(_case("classify_reason_known",
                       classify_reason("LANGUAGE")["category"], "language"))
    cases.append(_case("classify_reason_unknown",
                       classify_reason("NOPE")["category"], "unknown"))

    # --- 复核状态机 ---
    cases.append(_case("adj_transition_flag",
                       transition_adjudication(ADJ_STATE_NOT_REQUIRED, ADJ_EVENT_FLAG),
                       ADJ_STATE_PENDING))
    cases.append(_case("adj_transition_resolve",
                       transition_adjudication(ADJ_STATE_PENDING, ADJ_EVENT_PROVIDE),
                       ADJ_STATE_RESOLVED))
    cases.append(_case("adj_transition_reopen",
                       transition_adjudication(ADJ_STATE_RESOLVED, ADJ_EVENT_REOPEN),
                       ADJ_STATE_PENDING))
    cases.append(_case("adj_transition_illegal_raises",
                       _expect_raises(
                           lambda: transition_adjudication(ADJ_STATE_NOT_REQUIRED,
                                                           ADJ_EVENT_CONFIRM),
                           AdjudicationError), True))
    pending = resolve_adjudication(
        FulltextRecord(record_id="S5", human_decision="include"),
        reviewer_disagreement=True, rule_human_disagreement=False,
        conflicts_with_016=False, reference=ref,
        min_reviewer_chars=1, max_reviewer_chars=40)
    cases.append(_case("adj_pending_no_material", pending["state"], ADJ_STATE_PENDING))
    cases.append(_case("adj_pending_not_forged", pending["adjudicator"], ""))
    resolved = resolve_adjudication(
        FulltextRecord(record_id="S6", human_decision="include",
                       adjudicator="R1", adjudication_date="2026-11-10",
                       adjudication_decision="include"),
        reviewer_disagreement=True, rule_human_disagreement=False,
        conflicts_with_016=False, reference=ref,
        min_reviewer_chars=1, max_reviewer_chars=40)
    cases.append(_case("adj_resolved_with_material", resolved["state"], ADJ_STATE_RESOLVED))
    cases.append(_case("adj_resolved_valid", resolved["valid"], True))
    bad_decision = resolve_adjudication(
        FulltextRecord(record_id="S7", human_decision="include",
                       adjudicator="R1", adjudication_date="2026-11-10",
                       adjudication_decision="exclude"),
        reviewer_disagreement=True, rule_human_disagreement=False,
        conflicts_with_016=False, reference=ref,
        min_reviewer_chars=1, max_reviewer_chars=40)
    cases.append(_case("adj_invalid_decision", bad_decision["state"], ADJ_STATE_INVALID))

    # --- 一致性度量（已知参考值） ---
    a1 = ["include", "include", "exclude", "exclude"]
    b1 = ["include", "include", "exclude", "exclude"]
    cases.append(_case("kappa_perfect", cohens_kappa(a1, b1, ["include", "exclude"],
                                                     epsilon=1e-12), 1.0, tolerance=1e-9))
    a2 = ["include", "include", "exclude", "exclude"]
    b2 = ["include", "exclude", "include", "exclude"]
    cases.append(_case("kappa_chance", cohens_kappa(a2, b2, ["include", "exclude"],
                                                    epsilon=1e-12), 0.0, tolerance=1e-9))
    cases.append(_case("kappa_mismatch_len_raises",
                       _expect_raises(
                           lambda: cohens_kappa(["include"], [], ["include", "exclude"],
                                                epsilon=1e-12), AdjudicationError), True))
    cases.append(_case("agreement_ratio", reviewer_agreement_ratio(a2, b2), 0.5))

    # --- PRISMA 恒等式与计数守恒（已知参考值） ---
    prisma_ok = {"records_identified": 240, "duplicates_removed": 36,
                 "records_screened_ta": 204, "records_excluded_ta": 168,
                 "records_sought_fulltext": 36}
    prisma_bad = dict(prisma_ok, records_screened_ta=203)
    cases.append(_case("prisma_ok_all_hold",
                       check_prisma_identities(prisma_ok)["all_hold"], True))
    cases.append(_case("prisma_identity_1",
                       check_prisma_identities(prisma_ok)["identities"][0]["holds"], True))
    cases.append(_case("prisma_identity_2",
                       check_prisma_identities(prisma_ok)["identities"][1]["holds"], True))
    cases.append(_case("prisma_broken",
                       check_prisma_identities(prisma_bad)["all_hold"], False))
    v_include = ScreeningVerdict(record_id="V1", final_decision="include",
                                 machine_decision="include")
    v_exclude = ScreeningVerdict(record_id="V2", final_decision="exclude",
                                 machine_decision="exclude")
    cons = verify_count_conservation([v_include, v_exclude, v_exclude])
    cases.append(_case("conservation_ok", cons["conserved"], True))
    cases.append(_case("conservation_included", cons["included"], 1))
    cases.append(_case("conservation_excluded", cons["excluded"], 2))
    cases.append(_case("conservation_undecided_zero", cons["undecided"], 0))
    broken = ScreeningVerdict(record_id="V3", final_decision="maybe",
                              machine_decision="include")
    cases.append(_case("conservation_broken",
                       verify_count_conservation([v_include, broken])["conserved"], False))

    # --- 冲突复核清单 ---
    v_conflict = ScreeningVerdict(
        record_id="V9", final_decision="include", machine_decision="include",
        prior_016_decision="exclude", conflicts_with_016=True,
        needs_adjudication=True, adjudication_state=ADJ_STATE_PENDING)
    conflict_list = build_conflict_review_list([v_include, v_conflict])
    cases.append(_case("conflict_list_size", len(conflict_list), 1))
    cases.append(_case("conflict_list_id", conflict_list[0]["record_id"], "V9"))

    # --- dataclass 往返一致（to_dict -> from_dict -> to_dict） ---
    c_obj = Criterion(criterion_id="C1", field="study_design", operator="in",
                      expected=["rct", "controlled"], required=True,
                      reason_code="WRONG_STUDY_DESIGN", description="设计")
    cases.append(_case("roundtrip_criterion",
                       Criterion.from_dict(c_obj.to_dict()).to_dict() == c_obj.to_dict(), True))
    cr_obj = CriterionResult(criterion_id="C1", field="size", operator="gte",
                             expected=30, actual=64, hit=True, explanation="命中")
    cases.append(_case("roundtrip_criterion_result",
                       CriterionResult.from_dict(cr_obj.to_dict()).to_dict()
                       == cr_obj.to_dict(), True))
    pe_obj = ParagraphEvidence(section="Methods", locator="p.2 para3",
                                quote="A controlled comparison was prespecified.")
    cases.append(_case("roundtrip_paragraph_evidence",
                       ParagraphEvidence.from_dict(pe_obj.to_dict()).to_dict()
                       == pe_obj.to_dict(), True))
    fr_obj = FulltextRecord(
        record_id="FT1", title="T", criteria_values={"size": 64, "design": "rct"},
        human_decision="include", reviewer_a="include", reviewer_b="include",
        paragraph_evidence=pe_obj, note="ok")
    cases.append(_case("roundtrip_fulltext_record",
                       FulltextRecord.from_dict(fr_obj.to_dict()).to_dict()
                       == fr_obj.to_dict(), True))
    ro_obj = RuleOutcome(
        criterion_results=[cr_obj], variables={"C1": True},
        expression="C1", expression_value=True, expression_trace="C1=1",
        machine_decision="include", hit_ids=["C1"], miss_ids=[])
    cases.append(_case("roundtrip_rule_outcome",
                       RuleOutcome.from_dict(ro_obj.to_dict()).to_dict()
                       == ro_obj.to_dict(), True))
    sv_obj = ScreeningVerdict(
        record_id="FT1", title="T", machine_decision="include",
        final_decision="include", reason_binding="not_applicable",
        hit_conditions=["C1"], miss_conditions=[], reason_required_ok=True,
        evidence_ok=True, reviewer_a="include", reviewer_b="include",
        reviewer_agreement=True, needs_adjudication=False,
        adjudication_state=ADJ_STATE_NOT_REQUIRED, adjudication_valid=True,
        prisma_bucket=PRISMA_BUCKET_INCLUDED, issues=[])
    cases.append(_case("roundtrip_screening_verdict",
                       ScreeningVerdict.from_dict(sv_obj.to_dict()).to_dict()
                       == sv_obj.to_dict(), True))
    ss_obj = ScreeningSummary(
        assessed=10, included=3, excluded=7, conserved=True,
        reason_code_counts={"LANGUAGE": 1}, reviewer_agreement_value=0.8,
        cohens_kappa_value=0.6, prisma_all_hold=True, upstream_available_count=1)
    cases.append(_case("roundtrip_screening_summary",
                       ScreeningSummary.from_dict(ss_obj.to_dict()).to_dict()
                       == ss_obj.to_dict(), True))
    ul_obj = UpstreamLink(step=16, available=False, artifact="016_screening_ta.csv",
                          kind="ta", detail="缺失如实记录", metrics={"x": 1})
    cases.append(_case("roundtrip_upstream_link",
                       UpstreamLink.from_dict(ul_obj.to_dict()).to_dict()
                       == ul_obj.to_dict(), True))
    ds_obj = ScreeningDataset(
        project_title="P", reference_date="2026-11-15", source_label="017 全文库",
        synthetic=True, notice=SELFTEST_NOTICE, data_origin="SYNTHETIC_SELFTEST",
        prisma_upstream=prisma_ok, criteria=[c_obj], records=[fr_obj],
        decision_expression="C1", config={"min_quote_chars": 10})
    cases.append(_case("roundtrip_screening_dataset",
                       ScreeningDataset.from_dict(ds_obj.to_dict()).to_dict()
                       == ds_obj.to_dict(), True))

    # --- 渲染函数 ---
    csv_rows = render_csv_rows([sv_obj])
    cases.append(_case("csv_row_count", len(csv_rows), 1))
    cases.append(_case("csv_row_has_all_fields",
                       all(key in csv_rows[0] for key in CSV_FIELDS), True))
    selftest_payload = render_self_test_payload([{"name": "x", "passed": True}])
    cases.append(_case("selftest_payload_all_passed",
                       selftest_payload["all_passed"], True))
    ds_min = ScreeningDataset(criteria=[c_obj], records=[fr_obj],
                              decision_expression="C1", reference_date="2026-11-15")
    assessment = render_rule_assessment([sv_obj], ds_min)
    cases.append(_case("assessment_entry_count", len(assessment["entries"]), 1))
    reasons_payload = render_exclusion_reasons(
        [sv_obj], ds_min,
        {"min_reason_detail_chars": 4, "min_quote_chars": 10,
         "require_paragraph_evidence": True, "allow_human_override": True})
    cases.append(_case("reasons_taxonomy_rendered",
                       "LANGUAGE" in reasons_payload["taxonomy"], True))
    adj_payload = render_adjudication([sv_obj])
    cases.append(_case("adjudication_queue_size", len(adj_payload["queue"]), 1))

    # --- 条件集合校验 ---
    cases.append(_case("validate_criteria_ok",
                       len(validate_criteria(_sample_criteria())), 0))
    dup_criteria = [Criterion(criterion_id="A", field="x", operator="eq", expected=1,
                              reason_code="LANGUAGE"),
                    Criterion(criterion_id="A", field="y", operator="eq", expected=2,
                              reason_code="LANGUAGE")]
    cases.append(_case("validate_criteria_dup_id",
                       len(validate_criteria(dup_criteria)) > 0, True))
    cases.append(_case("validate_record_ok",
                       len(validate_record_schema(
                           FulltextRecord(record_id="R", human_decision="include",
                                          criteria_values={"design": "rct", "size": 64,
                                                           "preprint": False}),
                           criteria_fields=["design", "size", "preprint"])), 0))
    cases.append(_case("validate_record_missing_field",
                       len(validate_record_schema(
                           FulltextRecord(record_id="R", human_decision="include",
                                          criteria_values={"design": "rct"}),
                           criteria_fields=["design", "size", "preprint"])) > 0, True))
    cases.append(_case("validate_dataset_expression_ok",
                       len(validate_dataset(
                           ScreeningDataset(criteria=_sample_criteria(),
                                            records=[rec_ok, rec_bad],
                                            decision_expression="A AND B AND NOT C",
                                            reference_date="2026-11-15"))), 0))
    return cases


# ---------------------------------------------------------------------------
# 10. Step018 类：装载 → 真实计算 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step018(Step):
    """018 fulltext_screening：全文资格筛查、理由必填校验、计数守恒与复核闭环。"""

    SPEC_NUM = 18  # 与 steps_data.py 的 num=18 对应（审计按字面量校验）
    requires_human = True
    description = ("逐篇全文资格判定、排除理由与段落级证据必填校验、"
                   "纳入/排除计数守恒、016/017 可选衔接与分歧复核状态机")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ScreeningDataset | None = None
        self.verdicts: list[ScreeningVerdict] = []
        self.summary = ScreeningSummary()
        self.links: list[UpstreamLink] = []
        self.prisma_link: dict[str, Any] = {}
        self.conflicts: list[dict[str, Any]] = []
        self.issues: list[str] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.dataset = load_screening_dataset(self.ctx, self.config)
        self.links = probe_upstream(self.ctx)

    def _analyze(self) -> None:
        assert self.dataset is not None
        dataset = self.dataset
        self.issues = validate_dataset(dataset)
        blocking = list(self.issues)
        if blocking:
            raise RecordSchemaError(
                "输入材料不满足 018 验收标准，停止产出：\n  - "
                + "\n  - ".join(blocking[:12]))
        reference = parse_reference_date(dataset.reference_date)
        _ = reference
        self.verdicts = [build_verdict(record, dataset, self.config)
                         for record in dataset.records]
        # 逐篇理由校验问题（非阻断级，如实登记到 verdict.issues 与核验文件）。
        per_record_issues = sum(len(v.issues) for v in self.verdicts)
        if per_record_issues:
            self.ctx.event("reason_validation_issues",
                           count=per_record_issues)
        assessed = len(self.verdicts)
        self.prisma_link = reconcile_prisma(
            dataset.prisma_upstream, self.links, assessed)
        self.conflicts = build_conflict_review_list(self.verdicts)
        available = sum(1 for link in self.links if link.available)
        self.summary = build_summary(
            self.verdicts,
            prisma_all_hold=bool(self.prisma_link.get("identities_all_hold", False)),
            upstream_available_count=available,
            kappa_epsilon=float(self.config["kappa_degenerate_epsilon"]),
        )
        if not self.summary.conserved:
            raise CountConservationError(
                "纳入/排除计数不守恒：" + verify_count_conservation(self.verdicts)["detail"])

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        dataset = self.dataset
        written: list[Any] = []

        csv_rows = render_csv_rows(self.verdicts)
        written.append(store.write_csv(ARTIFACT_MAIN, csv_rows,
                                       fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_STRUCTURED, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "dataset": dataset.to_dict(),
            "verdicts": [v.to_dict() for v in self.verdicts],
            "summary": self.summary.to_dict(),
        }))
        written.append(store.write_json(
            ARTIFACT_RULE_ASSESSMENT,
            render_rule_assessment(self.verdicts, dataset)))
        written.append(store.write_json(
            ARTIFACT_EXCLUSION_REASONS,
            render_exclusion_reasons(self.verdicts, dataset, self.config)))
        written.append(store.write_json(ARTIFACT_PRISMA_LINK, self.prisma_link))
        written.append(store.write_json(
            ARTIFACT_ADJUDICATION, render_adjudication(self.verdicts)))
        written.append(store.write_json(ARTIFACT_PRIOR_CONFLICTS, {
            "step": STEP_NUM,
            "acceptance": spec_of(STEP_NUM).acceptance,
            "conflict_count": len(self.conflicts),
            "reviews": self.conflicts,
        }))
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(dataset, self.issues, self.verdicts,
                                        self.summary, self.prisma_link)))

        # 报告需渲染验收断言表，存在自引用；两遍渲染使报告内断言状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dataset, self.verdicts, self.summary, self.prisma_link,
            self.conflicts, preview_checks)
        written.append(store.write_text(ARTIFACT_REPORT, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, self.verdicts, self.summary, self.prisma_link,
            self.conflicts, final_checks)
        store.write_text(ARTIFACT_REPORT, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "records_assessed": self.summary.assessed,
                "records_included": self.summary.included,
                "records_excluded": self.summary.excluded,
                "count_conserved": self.summary.conserved,
                "rule_human_disagreement_count": self.summary.rule_human_disagreement_count,
                "reviewer_disagreement_count": self.summary.reviewer_disagreement_count,
                "prior_016_conflict_count": self.summary.prior_016_conflict_count,
                "needs_adjudication_count": self.summary.needs_adjudication_count,
                "pending_adjudication_count": self.summary.pending_count,
                "resolved_adjudication_count": self.summary.resolved_count,
                "reviewer_agreement_value": self.summary.reviewer_agreement_value,
                "cohens_kappa_value": self.summary.cohens_kappa_value,
                "prisma_identities_all_hold": self.summary.prisma_all_hold,
                "upstream_available_count": self.summary.upstream_available_count,
                "upstream_missing_count": sum(
                    1 for link in self.links if not link.available),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_error_count": len(self.issues),
                "data_origin": self.dataset.data_origin,
            },
            note="资格条件、逐篇人工判定、排除理由与段落证据均来自输入材料；"
                 "程序只做规则求值、必填校验、计数复算与复核状态记录，"
                 "不代写判定、不伪造复核、不补齐上游缺失数据",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 018 验收标准逐条转成基于产物内容/真实计算结果的断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_REPORT)
            except (FileNotFoundError, OSError):
                report_text = ""

        # 1. 主产物 CSV 行数 == 逐篇判定数。
        csv_path = self.store.resolve(ARTIFACT_MAIN)
        csv_rows = io.read_csv(csv_path) if csv_path.is_file() else []
        checks.append(Check(
            "main_csv_row_count_matches",
            len(csv_rows) == len(self.verdicts),
            f"主产物 CSV {len(csv_rows)} 行，逐篇判定 {len(self.verdicts)} 篇",
            ARTIFACT_MAIN))
        # 2. 计数守恒：全文评估数 = 纳入 + 排除。
        checks.append(Check(
            "count_conservation_holds",
            self.summary.conserved and
            self.summary.assessed == self.summary.included + self.summary.excluded,
            f"评估={self.summary.assessed} 纳入={self.summary.included} "
            f"排除={self.summary.excluded} 未决={self.summary.undecided}",
            ARTIFACT_STRUCTURED))
        # 3. 每条排除都有登记在分类体系内的理由码。
        excluded = [v for v in self.verdicts
                    if v.final_decision == DECISION_EXCLUDE]
        checks.append(Check(
            "every_exclusion_has_registered_reason",
            bool(excluded) and all(v.reason_code in REASON_CODES for v in excluded),
            f"{sum(1 for v in excluded if v.reason_code in REASON_CODES)}"
            f"/{len(excluded)} 条排除理由码已登记",
            ARTIFACT_EXCLUSION_REASONS))
        # 4. 每条排除理由明细非空且达到配置下限。
        min_detail = int(self.config["min_reason_detail_chars"])
        checks.append(Check(
            "every_exclusion_reason_detail_nonempty",
            all(len(v.reason_detail) >= min_detail for v in excluded),
            f"排除理由明细均 >= {min_detail} 字",
            ARTIFACT_EXCLUSION_REASONS))
        # 5. 全文级排除必须给段落级证据（三字段齐全 + 形式校验通过）。
        checks.append(Check(
            "every_exclusion_has_paragraph_evidence",
            bool(excluded) and all(v.evidence_ok for v in excluded),
            f"{sum(1 for v in excluded if v.evidence_ok)}/{len(excluded)} "
            f"条排除具备合格段落级证据",
            ARTIFACT_EXCLUSION_REASONS))
        # 6. 排除理由与未命中条件绑定自洽（或为合规的人工覆盖类分歧）。
        checks.append(Check(
            "reason_binding_consistent",
            all(v.reason_required_ok for v in self.verdicts),
            f"理由必填/绑定失败 {sum(1 for v in self.verdicts if not v.reason_required_ok)} 篇",
            ARTIFACT_VERIFICATION))
        # 7. 每篇都经过组合表达式真实求值，机器判定非空。
        checks.append(Check(
            "every_record_expression_evaluated",
            bool(self.verdicts) and all(
                v.decision_expression and v.machine_decision in DECISIONS
                for v in self.verdicts),
            f"已求值 {sum(1 for v in self.verdicts if v.decision_expression)}"
            f"/{len(self.verdicts)} 篇",
            ARTIFACT_RULE_ASSESSMENT))
        # 8. 表达式值与机器判定一致（include 当且仅当表达式为真）。
        checks.append(Check(
            "expression_value_matches_machine_decision",
            all((v.expression_value and v.machine_decision == DECISION_INCLUDE)
                or (not v.expression_value and v.machine_decision == DECISION_EXCLUDE)
                for v in self.verdicts),
            "组合表达式求值结果与机器判定逐篇一致",
            ARTIFACT_RULE_ASSESSMENT))
        # 9. 无阻断级 schema 错误。
        checks.append(Check(
            "no_blocking_schema_errors",
            not self.issues,
            f"阻断级 schema 问题 {len(self.issues)} 条",
            ARTIFACT_VERIFICATION))
        # 10. 全部复核状态合法，resolved 状态必须带通过校验的复核人/日期。
        checks.append(Check(
            "adjudication_states_valid",
            all(v.adjudication_state in ADJ_STATES for v in self.verdicts)
            and all(v.adjudication_valid and v.adjudicator and v.adjudication_date
                    for v in self.verdicts
                    if v.adjudication_state == ADJ_STATE_RESOLVED),
            f"状态分布：pending={self.summary.pending_count} "
            f"resolved={self.summary.resolved_count} "
            f"invalid={self.summary.invalid_count}",
            ARTIFACT_ADJUDICATION))
        # 11. 分歧篇目全部显式登记 needs_adjudication，不隐藏。
        needs_flags = sum(1 for v in self.verdicts
                          if v.rule_human_disagreement
                          or v.conflicts_with_016
                          or (v.reviewer_a in DECISIONS and v.reviewer_b in DECISIONS
                              and v.reviewer_a != v.reviewer_b))
        checks.append(Check(
            "all_disagreements_flagged_for_review",
            needs_flags == self.summary.needs_adjudication_count,
            f"分歧来源 {needs_flags} 篇，标记需复核 "
            f"{self.summary.needs_adjudication_count} 篇",
            ARTIFACT_ADJUDICATION))
        # 12. 与 016 判定冲突篇目单独复核清单完整。
        conflict_ids = {v.record_id for v in self.verdicts if v.conflicts_with_016}
        listed_ids = {c["record_id"] for c in self.conflicts}
        checks.append(Check(
            "prior_016_conflicts_separately_reviewed",
            conflict_ids == listed_ids
            and all(c["needs_adjudication"] for c in self.conflicts),
            f"016 冲突 {len(conflict_ids)} 篇，单独复核清单 {len(listed_ids)} 篇",
            ARTIFACT_PRIOR_CONFLICTS))
        # 13. PRISMA 上游恒等式全部成立。
        checks.append(Check(
            "prisma_upstream_identities_hold",
            bool(self.prisma_link.get("identities_all_hold", False)),
            str(self.prisma_link.get("identity_detail", "")),
            ARTIFACT_PRISMA_LINK))
        # 14. 本批次评估数不超过上游声明的全文获取数（不臆造超出部分）。
        checks.append(Check(
            "batch_within_declared_fulltext",
            bool(self.prisma_link.get("batch_within_declared", False)),
            f"本批次 {len(self.verdicts)} 篇，上游声明 "
            f"{self.prisma_link.get('declared_sought_fulltext')} 篇，"
            f"差额 {self.prisma_link.get('batch_vs_declared_gap')} 篇需人工核对",
            ARTIFACT_PRISMA_LINK))
        # 15. 016/017 上游衔接如实记录（两条都有可用/缺失说明）。
        checks.append(Check(
            "upstream_links_recorded_honestly",
            len(self.links) == 2 and all(
                link.step in (16, 17) and (link.available or link.detail)
                for link in self.links),
            f"衔接记录 {len(self.links)} 条，可用 "
            f"{sum(1 for l in self.links if l.available)} 条，缺失如实说明",
            ARTIFACT_PRISMA_LINK))
        # 16. 结构化 JSON 的判定数与 CSV 行数、汇总数一致且可往返。
        roundtrip_ok = all(
            ScreeningVerdict.from_dict(v.to_dict()).to_dict() == v.to_dict()
            for v in self.verdicts)
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok and self.summary.assessed == len(self.verdicts),
            "逐篇判定 JSON 往返一致且汇总数与判定数相符",
            ARTIFACT_STRUCTURED))
        # 17. 内嵌确定性自测全部通过。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        # 18. Markdown 报告回写守恒计数、验收标准与数据来源。
        checks.append(Check(
            "report_contains_counts_and_origin",
            bool(report_text)
            and str(self.summary.assessed) in report_text
            and dataset.data_origin in report_text
            and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "报告含评估计数、数据来源与原验收标准文本",
            ARTIFACT_REPORT))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step018


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 018 fulltext_screening：全文资格筛查、理由校验与计数守恒")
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
