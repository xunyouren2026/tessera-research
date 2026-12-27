# -*- coding: utf-8 -*-
"""步骤 037/100 · method_chapter_draft：方法章节初稿。

规格（来自 steps_data.py，不复制假规格）：
    职责   : 写研究设计章节
    输入   : 026-036（本步以 037_input.json 承载结构化章节材料；
             可选读取 035 失败点清单 / 036 设计 v2 作为交叉核对）
    输出   : 方法章节稿
    产物   : outputs/037_method_chapter.md
    验收   : 写到他人可复现；标注哪些决策来自 pilot 失败点

本模块真实做什么
----------------
把研究者录入的结构化方法章节材料（8 个规定章节、方法决策及其 provenance、
文献键、术语表、数字/单位声明、复现命令与环境）转成一份他人可复现的
Markdown 方法章节，并对「可复现性」做逐节、可复算的核查：

    1. 方法章节结构 schema：8 个规定章节齐全且顺序正确；章节编号连续。
    2. 可复现性逐节检查：每节必须同时具备「可操作参数」「来源引用键」
       「可执行的复现步骤」三要素；缺任一即标为不可复现并逐条列出。
    3. 决策溯源：每个方法决策的 provenance 必须绑定到输入溯源库中的
       真实 ID（035/036 失败点 ID 或原始设计 ID）；悬空绑定即判不合格；
       统计「来自失败点的决策占比」。
    4. 术语表一致性、正文引用键 [Rxx] 全部解析到输入文献库、
       数字/单位一致性、版本指纹（对规范化结构求 SHA-256）。
    5. 多格式渲染：Markdown 主产物 + 结构化 JSON + 多个 CSV/JSONL
       明细 + 决策溯源表 + 逐节可复现性表 + 自测记录 + 核验记录。

明确不做什么
------------
* 不代写研究定论、不伪造任何实验数据或文献元数据；
* 不把「键能在输入里找到」说成「文献内容已被外部查证」；
* 不把本地格式/一致性校验说成统计结论已复核；
* 上游 035/036 缺失时如实记录「不可用」，绝不伪造上游产物；
* 不代替人工进行设计审批（那是步骤 038 的职责）。

所有正文内容来自 ``ctx.require_input('037_input', kind='json')``；
可选上游通过 ``ctx.upstream(M, optional=True)`` 读取，缺失不作失败。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（037_method_chapter_draft/），不是 Python 包。
# 加入项目根，使 `python 037_method_chapter_draft/s037_method_chapter_draft.py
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
# 0. 常量、正则与允许的枚举集合
# ---------------------------------------------------------------------------

STEP_NUM = 37
SLUG = "method_chapter_draft"

ARTIFACT_MD = "037_method_chapter.md"
ARTIFACT_JSON = "037_method_chapter.json"
ARTIFACT_PROVENANCE_CSV = "037_decision_provenance.csv"
ARTIFACT_REPRO_CSV = "037_reproducibility.csv"
ARTIFACT_NUMBER_UNIT_CSV = "037_number_units.csv"
ARTIFACT_TRAIL_JSONL = "037_audit_trail.jsonl"
ARTIFACT_SELFTEST = "037_self_test.json"
ARTIFACT_VERIFICATION = "037_verification.json"

INPUT_NAME = "037_input"

# 方法章节的 8 个规定小节，顺序即规定顺序。允许被 config 覆盖。
REQUIRED_SECTION_KEYS = (
    "research_subjects",
    "data_sources",
    "variables_operationalization",
    "metrics_formulas",
    "conditions_randomization",
    "collection_cleaning",
    "analysis_methods",
    "reproduction_environment",
)

# 每个规定小节的中文标题，仅用于渲染参考，不用于匹配（匹配以 key 为准）。
SECTION_LABELS = {
    "research_subjects": "研究对象",
    "data_sources": "数据来源",
    "variables_operationalization": "变量与操作化",
    "metrics_formulas": "指标与公式",
    "conditions_randomization": "条件与随机化",
    "collection_cleaning": "采集与清洗流程",
    "analysis_methods": "分析方法",
    "reproduction_environment": "复现命令与环境",
}

# 决策 provenance 的允许种类：来自失败点，或来自原始设计。
PROVENANCE_KINDS = ("failure_point", "original_design")
FAILURE_POINT_KIND = "failure_point"
ORIGINAL_DESIGN_KIND = "original_design"

# 允许的数字单位集合（数字/单位一致性检查用）。
ALLOWED_UNITS = (
    "条", "名", "轮", "次", "组", "个", "小时", "分钟", "秒", "天", "周",
    "月", "年", "%", "GB", "MB", "KB", "维", "倍", "人", "份", "页",
)
ALLOWED_UNITS_SET = frozenset(ALLOWED_UNITS)

# 可配置的方法学默认参数（均可被 ctx.config_value() 覆盖）。
DEFAULT_CHAPTER_NUMBER = 3
DEFAULT_MIN_PARAMS = 1
DEFAULT_MIN_STEPS = 1
MIN_SELF_TEST_CASES = 40

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# --- 编译期正则 -----------------------------------------------------------
WHITESPACE_RE = re.compile(r"\s+")
PUNCT_SPACE_RE = re.compile(r"[^\w\s]", re.UNICODE)
NON_SLUG_RE = re.compile(r"[^a-z0-9]+")
CITATION_RE = re.compile(r"\[(R\d{2,})\]")
BIB_KEY_RE = re.compile(r"^R\d{2,}$")
SECTION_NUMBER_RE = re.compile(r"^(\d+)\.(\d+)$")

# 单位按长度降序拼接，保证 "小时"/"分钟"/"GB" 优先于可能的短前缀。
_UNIT_ALT = "|".join(
    sorted((re.escape(u) for u in ALLOWED_UNITS), key=len, reverse=True)
)
NUMBER_UNIT_RE = re.compile(
    r"(?<![0-9.])(\d+(?:\.\d+)?)\s*(" + _UNIT_ALT + r")"
)

# 上游失败点 / 设计条目 ID 的宽松抽取式（仅用于「存在则纳入」的交叉核对）。
UPSTREAM_ID_RE = re.compile(r"\b(?:FP-0(?:35|36)-\d+|OD-\d+|D\d{2,})\b")

# 复核清单（名称 + 判定口径），作为静态目录渲染进 Markdown；不含通过与否。
CHECK_CATALOG = (
    ("section_schema_complete", "8 个规定章节齐全且顺序正确、无重复无越界键"),
    ("numbering_continuity", "章节编号同前缀且二级编号 1..N 连续"),
    ("all_sections_reproducible", "每节三要素齐全且来源引用键可解析"),
    ("citation_keys_all_resolved", "正文 [Rxx] 全部解析到文献库且无悬空/未用键"),
    ("provenance_no_dangling", "决策 provenance 与绑定章节 ID 均不悬空"),
    ("failure_point_ratio_recomputed", "失败点决策占比与结构化产物复算一致"),
    ("glossary_consistent", "术语无重复/空定义/别名冲突且均在正文出现"),
    ("number_unit_consistent", "正文数字单位对与声明一致、无未知或漏引"),
    ("version_fingerprint_matches", "版本指纹与规范化结构复算一致"),
    ("main_markdown_contains_all_sections", "主产物包含全部章节标题"),
    ("report_annotates_pilot_decisions", "主产物逐项标注来自失败点的决策"),
    ("structured_json_roundtrip", "数据模型 JSON 往返一致"),
    ("self_test_record_all_passed", "内嵌自测记录全部通过且数量达标"),
    ("provenance_csv_row_count_matches", "溯源表行数等于决策数"),
    ("reproducibility_csv_row_count_matches", "逐节表行数等于章节数"),
    ("upstream_availability_recorded", "035/036 上游可用性如实记录且不伪造"),
    ("verification_record_complete", "核验记录字段齐全"),
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class MethodSchemaError(ValueError):
    """章节结构、编号或内容不满足方法章节 schema。"""


class ProvenanceBindingError(ValueError):
    """决策 provenance 绑定到悬空 ID，或绑定章节不存在。"""


class CitationResolutionError(ValueError):
    """正文引用键无法解析到输入文献库。"""


class ReproducibilityError(ValueError):
    """某节缺少可复现三要素，导致整章不可复现。"""


class NumberUnitError(ValueError):
    """正文数字/单位与声明不一致。"""


class GlossaryError(ValueError):
    """术语表存在重复、空定义或别名冲突。"""


class SelfTestFailure(AssertionError):
    """内嵌自测失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class MethodSection:
    """方法章节的一个小节。

    ``operational_parameters`` 是可操作参数字典；``source_refs`` 是来源引用键；
    ``reproduction_steps`` 是可执行的复现步骤。三者是可复现性的三要素。
    """

    section_id: str = ""
    key: str = ""
    title: str = ""
    number: str = ""
    body: str = ""
    operational_parameters: dict[str, Any] = field(default_factory=dict)
    source_refs: list[str] = field(default_factory=list)
    reproduction_steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.section_id,
            "key": self.key,
            "title": self.title,
            "number": self.number,
            "body": self.body,
            "operational_parameters": dict(self.operational_parameters),
            "source_refs": list(self.source_refs),
            "reproduction_steps": list(self.reproduction_steps),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MethodSection":
        params = payload.get("operational_parameters", {}) or {}
        return cls(
            section_id=str(payload.get("id", payload.get("section_id", ""))),
            key=str(payload.get("key", "")),
            title=str(payload.get("title", "")),
            number=str(payload.get("number", "")),
            body=str(payload.get("body", "")),
            operational_parameters=dict(params),
            source_refs=[str(x) for x in payload.get("source_refs", [])],
            reproduction_steps=[str(x) for x in payload.get("reproduction_steps", [])],
        )


@dataclass
class MethodDecision:
    """一条方法决策及其 provenance。

    provenance 以嵌套对象读写：``{"kind","ref_id","origin_step"}``。
    ``ref_id`` 必须能在 ProvenanceRegistry 中解析，否则视为悬空绑定。
    """

    decision_id: str = ""
    statement: str = ""
    rationale: str = ""
    provenance_kind: str = ""
    ref_id: str = ""
    origin_step: int = 0
    bound_section: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.decision_id,
            "statement": self.statement,
            "rationale": self.rationale,
            "provenance": {
                "kind": self.provenance_kind,
                "ref_id": self.ref_id,
                "origin_step": self.origin_step,
            },
            "bound_section": self.bound_section,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MethodDecision":
        prov = payload.get("provenance") or {}
        return cls(
            decision_id=str(payload.get("id", payload.get("decision_id", ""))),
            statement=str(payload.get("statement", "")),
            rationale=str(payload.get("rationale", "")),
            provenance_kind=str(
                prov.get("kind", payload.get("provenance_kind", ""))
            ),
            ref_id=str(prov.get("ref_id", payload.get("ref_id", ""))),
            origin_step=int(prov.get("origin_step", payload.get("origin_step", 0))),
            bound_section=str(payload.get("bound_section", "")),
        )

    @property
    def is_from_failure_point(self) -> bool:
        return self.provenance_kind == FAILURE_POINT_KIND


@dataclass
class ProvenanceEntry:
    """溯源库中的一条：035/036 失败点，或原始设计条目。"""

    ref_id: str = ""
    origin_step: int = 0
    kind: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.ref_id,
            "origin_step": self.origin_step,
            "kind": self.kind,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProvenanceEntry":
        return cls(
            ref_id=str(payload.get("id", "")),
            origin_step=int(payload.get("origin_step", 0)),
            kind=str(payload.get("kind", "")),
            summary=str(payload.get("summary", "")),
        )


@dataclass
class ProvenanceRegistry:
    """决策 provenance 的可解析 ID 集合。"""

    failure_points: list[ProvenanceEntry] = field(default_factory=list)
    original_designs: list[ProvenanceEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_points": [e.to_dict() for e in self.failure_points],
            "original_designs": [e.to_dict() for e in self.original_designs],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProvenanceRegistry":
        return cls(
            failure_points=[
                ProvenanceEntry.from_dict(x)
                for x in payload.get("failure_points", [])
            ],
            original_designs=[
                ProvenanceEntry.from_dict(x)
                for x in payload.get("original_designs", [])
            ],
        )

    def table_for(self, kind: str) -> dict[str, ProvenanceEntry]:
        rows = (
            self.failure_points
            if kind == FAILURE_POINT_KIND
            else self.original_designs
        )
        return {e.ref_id: e for e in rows}


@dataclass
class BibliographyEntry:
    """输入文献库中的一条，key 形如 R01。"""

    key: str = ""
    title: str = ""
    year: int = 0
    identifier: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "year": self.year,
            "identifier": self.identifier,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BibliographyEntry":
        return cls(
            key=str(payload.get("key", "")),
            title=str(payload.get("title", "")),
            year=int(payload.get("year", 0)),
            identifier=str(payload.get("identifier", "")),
        )


@dataclass
class GlossaryTerm:
    """术语表条目：术语、定义、别名。"""

    term: str = ""
    definition: str = ""
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "term": self.term,
            "definition": self.definition,
            "aliases": list(self.aliases),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GlossaryTerm":
        return cls(
            term=str(payload.get("term", "")),
            definition=str(payload.get("definition", "")),
            aliases=[str(x) for x in payload.get("aliases", [])],
        )


@dataclass
class QuantityDecl:
    """数字/单位声明：名称、数值、单位。"""

    name: str = ""
    value: Any = 0
    unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value, "unit": self.unit}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QuantityDecl":
        return cls(
            name=str(payload.get("name", "")),
            value=payload.get("value", 0),
            unit=str(payload.get("unit", "")),
        )


@dataclass
class ReproIssue:
    """一条核查发现（error 阻塞，warning 仅记录）。"""

    severity: str = "error"
    code: str = ""
    where: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "where": self.where,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReproIssue":
        return cls(
            severity=str(payload.get("severity", "error")),
            code=str(payload.get("code", "")),
            where=str(payload.get("where", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class MethodChapter:
    """方法章节的完整结构化材料（输入 + 计算结果的可序列化载体）。"""

    project_title: str = ""
    version: str = ""
    notice: str = ""
    sections: list[MethodSection] = field(default_factory=list)
    decisions: list[MethodDecision] = field(default_factory=list)
    registry: ProvenanceRegistry = field(default_factory=ProvenanceRegistry)
    bibliography: list[BibliographyEntry] = field(default_factory=list)
    glossary: list[GlossaryTerm] = field(default_factory=list)
    quantities: list[QuantityDecl] = field(default_factory=list)
    environment: dict[str, Any] = field(default_factory=dict)
    data_origin: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "version": self.version,
            "notice": self.notice,
            "sections": [s.to_dict() for s in self.sections],
            "decisions": [d.to_dict() for d in self.decisions],
            "registry": self.registry.to_dict(),
            "bibliography": [b.to_dict() for b in self.bibliography],
            "glossary": [g.to_dict() for g in self.glossary],
            "quantities": [q.to_dict() for q in self.quantities],
            "environment": dict(self.environment),
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MethodChapter":
        return cls(
            project_title=str(payload.get("project_title", "")),
            version=str(payload.get("version", "")),
            notice=str(payload.get("notice", "")),
            sections=[MethodSection.from_dict(x) for x in payload.get("sections", [])],
            decisions=[MethodDecision.from_dict(x) for x in payload.get("decisions", [])],
            registry=ProvenanceRegistry.from_dict(payload.get("registry", {})),
            bibliography=[
                BibliographyEntry.from_dict(x)
                for x in payload.get("bibliography", [])
            ],
            glossary=[GlossaryTerm.from_dict(x) for x in payload.get("glossary", [])],
            quantities=[QuantityDecl.from_dict(x) for x in payload.get("quantities", [])],
            environment=dict(payload.get("environment", {}) or {}),
            data_origin=str(payload.get("data_origin", "")),
        )


@dataclass
class AuditReport:
    """对整章的全部可复算核查结果。"""

    repro_missing: dict[str, list[str]] = field(default_factory=dict)
    non_reproducible: list[str] = field(default_factory=list)
    section_schema: dict[str, Any] = field(default_factory=dict)
    numbering: dict[str, Any] = field(default_factory=dict)
    citations: dict[str, Any] = field(default_factory=dict)
    provenance_issues: list[dict[str, Any]] = field(default_factory=list)
    binding_issues: list[dict[str, Any]] = field(default_factory=list)
    glossary_issues: list[dict[str, Any]] = field(default_factory=list)
    number_unit: dict[str, Any] = field(default_factory=dict)
    failure_point_ratio: float = 0.0
    failure_point_count: int = 0
    decision_count: int = 0
    reproducibility_index: float = 0.0
    version_fingerprint: str = ""
    issues: list[ReproIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repro_missing": {k: list(v) for k, v in self.repro_missing.items()},
            "non_reproducible": list(self.non_reproducible),
            "section_schema": dict(self.section_schema),
            "numbering": dict(self.numbering),
            "citations": dict(self.citations),
            "provenance_issues": [dict(x) for x in self.provenance_issues],
            "binding_issues": [dict(x) for x in self.binding_issues],
            "glossary_issues": [dict(x) for x in self.glossary_issues],
            "number_unit": dict(self.number_unit),
            "failure_point_ratio": self.failure_point_ratio,
            "failure_point_count": self.failure_point_count,
            "decision_count": self.decision_count,
            "reproducibility_index": self.reproducibility_index,
            "version_fingerprint": self.version_fingerprint,
            "issues": [i.to_dict() for i in self.issues],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuditReport":
        return cls(
            repro_missing={
                str(k): [str(x) for x in v]
                for k, v in (payload.get("repro_missing", {}) or {}).items()
            },
            non_reproducible=[str(x) for x in payload.get("non_reproducible", [])],
            section_schema=dict(payload.get("section_schema", {}) or {}),
            numbering=dict(payload.get("numbering", {}) or {}),
            citations=dict(payload.get("citations", {}) or {}),
            provenance_issues=[dict(x) for x in payload.get("provenance_issues", [])],
            binding_issues=[dict(x) for x in payload.get("binding_issues", [])],
            glossary_issues=[dict(x) for x in payload.get("glossary_issues", [])],
            number_unit=dict(payload.get("number_unit", {}) or {}),
            failure_point_ratio=float(payload.get("failure_point_ratio", 0.0)),
            failure_point_count=int(payload.get("failure_point_count", 0)),
            decision_count=int(payload.get("decision_count", 0)),
            reproducibility_index=float(payload.get("reproducibility_index", 0.0)),
            version_fingerprint=str(payload.get("version_fingerprint", "")),
            issues=[ReproIssue.from_dict(x) for x in payload.get("issues", [])],
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法函数（文本规范化、解析、数值内核，全部本文件内实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠任意空白为单个 ASCII 空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: Any) -> str:
    """NFKC 规范化，兼容全角/半角与组合字符差异。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_token(text: Any) -> str:
    """用于术语/键比对的规范化：折叠 + 小写 + 去标点 + 折空白。"""
    folded = fold_unicode(text).lower()
    return normalize_whitespace(PUNCT_SPACE_RE.sub(" ", folded))


def slugify_key(text: Any) -> str:
    """把标题/短语转成下划线分隔的稳定 key。"""
    return NON_SLUG_RE.sub("_", normalize_token(text)).strip("_")


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（动态规划，逐行滚动数组）。

    用于自测的已知参考值：``levenshtein("kitten", "sitting") == 3``。
    """
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ca in enumerate(left, 1):
        current = [i]
        for j, cb in enumerate(right, 1):
            insert = previous[j] + 1
            delete = current[j - 1] + 1
            substitute = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与 numpy 默认 'linear' 口径一致）。

    已知参考值：``percentile([1,2,3,4], 0.5) == 2.5``，
    ``percentile([1,2,3,4], 0.25) == 1.75``。
    """
    if not values:
        raise ValueError("percentile 需要至少一个数值")
    xs = sorted(float(v) for v in values)
    if p <= 0.0:
        return xs[0]
    if p >= 1.0:
        return xs[-1]
    position = p * (len(xs) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return xs[low]
    return xs[low] + (position - low) * (xs[high] - xs[low])


def canonical_number(value: Any) -> str:
    """把数值或数值串归一到稳定字符串，便于跨来源比对。

    整数值去掉小数点（240.0 -> "240"），非整型用 ``%g``（0.80 -> "0.8"）。
    """
    number = float(value)
    if number == int(number):
        return str(int(number))
    return "%g" % number


def extract_citation_keys(texts: Any) -> list[str]:
    """从一段文本或多段文本中抽取 ``[Rxx]`` 形式的正文引用键。

    ``Rxx`` 要求至少两位数字（与 BIB_KEY_RE 一致）；保持出现顺序、保留重复。
    """
    if isinstance(texts, str):
        texts = [texts]
    keys: list[str] = []
    for text in texts:
        if not isinstance(text, str):
            continue
        keys.extend(match.group(1) for match in CITATION_RE.finditer(text))
    return keys


def parse_section_number(raw: Any) -> tuple[int, int] | None:
    """解析 ``X.Y`` 形式的章节号，非法返回 None。"""
    match = SECTION_NUMBER_RE.match(str(raw).strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)))


def extract_number_unit_pairs(text: str) -> list[tuple[str, str]]:
    """抽取正文中 ``(数值, 单位)`` 对，数值归一到 canonical 形式。"""
    pairs: list[tuple[str, str]] = []
    for match in NUMBER_UNIT_RE.finditer(text):
        pairs.append((canonical_number(match.group(1)), match.group(2)))
    return pairs


def validate_section_schema(
    sections: Sequence[MethodSection],
    required_keys: Sequence[str],
) -> dict[str, Any]:
    """章节缺漏与顺序校验。

    返回缺漏键、顺序是否正确、重复键、越界键、以及实际键序列。
    ``order_ok`` 要求实际键序列与规定顺序逐项相等。
    """
    required = list(required_keys)
    keys = [s.key for s in sections]
    missing = [k for k in required if k not in keys]
    duplicates = sorted({k for k in required if keys.count(k) > 1})
    unexpected = [k for k in keys if k not in required]
    order_ok = keys == required
    return {
        "missing": missing,
        "duplicates": duplicates,
        "unexpected": unexpected,
        "order_ok": order_ok,
        "actual_keys": list(keys),
        "required_keys": list(required),
    }


def validate_numbering_continuity(
    sections: Sequence[MethodSection], chapter_number: int
) -> dict[str, Any]:
    """章节编号连续性：同前缀、二级编号恰为 1..N 且严格递增。"""
    parsed = [parse_section_number(s.number) for s in sections]
    malformed = [s.section_id for s, p in zip(sections, parsed) if p is None]
    if malformed:
        return {
            "ok": False,
            "malformed": malformed,
            "prefixes": [],
            "sub_numbers": [],
            "expected_prefix": int(chapter_number),
        }
    prefixes = sorted({int(p[0]) for p in parsed})
    sub_numbers = [int(p[1]) for p in parsed]
    expected = list(range(1, len(sections) + 1))
    prefix_ok = prefixes == [int(chapter_number)]
    continuous = sub_numbers == expected
    return {
        "ok": bool(prefix_ok and continuous),
        "malformed": [],
        "prefixes": prefixes,
        "sub_numbers": sub_numbers,
        "expected_sub_numbers": expected,
        "expected_prefix": int(chapter_number),
    }


def validate_citations(
    bodies: Sequence[str], bibliography: Sequence[BibliographyEntry]
) -> dict[str, Any]:
    """正文引用键 [Rxx] 全部解析到输入文献库。

    检查项：文献键格式合法、无重复键、正文引用全部可解析、文献键均被引用。
    """
    keys = [b.key for b in bibliography]
    valid = set(keys)
    format_ok = all(bool(BIB_KEY_RE.match(k)) for k in keys)
    duplicate_keys = sorted({k for k in keys if keys.count(k) > 1})
    cited = extract_citation_keys(list(bodies))
    unresolved = sorted({k for k in cited if k not in valid})
    unused = sorted(valid - set(cited))
    ok = bool(format_ok and not duplicate_keys and not unresolved and not unused)
    return {
        "ok": ok,
        "format_ok": format_ok,
        "duplicate_keys": duplicate_keys,
        "unresolved": unresolved,
        "unused": unused,
        "cited_unique": sorted(set(cited)),
        "bibliography_keys": sorted(valid),
    }


def check_section_reproducibility(
    section: MethodSection,
    *,
    min_params: int = DEFAULT_MIN_PARAMS,
    min_steps: int = DEFAULT_MIN_STEPS,
    valid_ref_keys: set[str] | None = None,
) -> list[str]:
    """逐节可复现性检查：缺任一三要素即列出其名称。

    三要素 = 可操作参数 / 来源引用键 / 可执行复现步骤。
    当给出 ``valid_ref_keys`` 时，额外要求来源引用键都能解析到文献库。
    """
    missing: list[str] = []
    params = section.operational_parameters
    if not isinstance(params, dict) or len(params) < min_params:
        missing.append("operational_parameters")
    refs = [r for r in section.source_refs if str(r).strip()]
    if not refs:
        missing.append("source_refs")
    elif valid_ref_keys is not None:
        unresolved = [r for r in refs if r not in valid_ref_keys]
        if unresolved:
            missing.append("source_refs_unresolved")
    steps = [s for s in section.reproduction_steps if str(s).strip()]
    if len(steps) < min_steps:
        missing.append("reproduction_steps")
    return missing


def reproducibility_index(
    sections: Sequence[MethodSection],
    *,
    w_params: float = 0.30,
    w_refs: float = 0.30,
    w_steps: float = 0.40,
) -> float:
    """章节可复现性指数：三要素按权重计分后取均值。

    ``[全要素节, 仅参数节]`` 的参考值为 0.65。
    """
    if not sections:
        return 0.0
    total = 0.0
    for section in sections:
        p = 1.0 if section.operational_parameters else 0.0
        r = 1.0 if section.source_refs else 0.0
        t = 1.0 if section.reproduction_steps else 0.0
        total += w_params * p + w_refs * r + w_steps * t
    return round(total / len(sections), 6)


def validate_provenance(
    decisions: Sequence[MethodDecision],
    registry: ProvenanceRegistry,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """决策溯源：provenance kind 合法、ref_id 不悬空、origin_step 一致。

    悬空绑定（ref_id 不在输入溯源库）以 ``dangling_*`` 码返回，调用方
    据此判定整章「不合格」。
    """
    allowed = set(config.get("provenance_kinds", PROVENANCE_KINDS))
    issues: list[dict[str, Any]] = []
    for decision in decisions:
        kind = decision.provenance_kind
        if kind not in allowed:
            issues.append({
                "code": "unknown_provenance_kind",
                "decision_id": decision.decision_id,
                "ref_id": decision.ref_id,
                "detail": kind,
            })
            continue
        table = registry.table_for(kind)
        if decision.ref_id not in table:
            issues.append({
                "code": "dangling_" + kind,
                "decision_id": decision.decision_id,
                "ref_id": decision.ref_id,
                "detail": "绑定 ID 不在输入溯源库中",
            })
            continue
        entry = table[decision.ref_id]
        if int(decision.origin_step) != int(entry.origin_step):
            issues.append({
                "code": "origin_step_mismatch",
                "decision_id": decision.decision_id,
                "ref_id": decision.ref_id,
                "detail": "决策来源步骤与溯源库条目不一致",
            })
    return issues


def validate_decision_bindings(
    decisions: Sequence[MethodDecision],
    sections: Sequence[MethodSection],
) -> list[dict[str, Any]]:
    """每条决策绑定的章节 ID 必须存在于输入章节中。"""
    section_ids = {s.section_id for s in sections}
    issues: list[dict[str, Any]] = []
    for decision in decisions:
        if decision.bound_section not in section_ids:
            issues.append({
                "code": "dangling_bound_section",
                "decision_id": decision.decision_id,
                "ref_id": decision.bound_section,
                "detail": "绑定章节 ID 不存在",
            })
    return issues


def failure_point_ratio(decisions: Sequence[MethodDecision]) -> float:
    """来自 pilot 失败点的决策占比（保留 6 位）。"""
    if not decisions:
        return 0.0
    count = sum(1 for d in decisions if d.is_from_failure_point)
    return round(count / len(decisions), 6)


def validate_glossary(chapter: MethodChapter) -> list[dict[str, Any]]:
    """术语表一致性：无重复术语、定义非空、别名不冲突、术语均在正文出现。"""
    issues: list[dict[str, Any]] = []
    terms = [g.term for g in chapter.glossary]
    term_set = set(terms)
    seen: set[str] = set()
    for term in terms:
        if term in seen:
            issues.append({
                "code": "duplicate_term",
                "where": term,
                "detail": "术语表中出现重复术语",
            })
        seen.add(term)
    aliases: dict[str, str] = {}
    for entry in chapter.glossary:
        if not entry.definition.strip():
            issues.append({
                "code": "empty_definition",
                "where": entry.term,
                "detail": "术语定义为空",
            })
        for alias in entry.aliases:
            if alias in term_set or alias in aliases:
                issues.append({
                    "code": "alias_collision",
                    "where": alias,
                    "detail": "别名与术语或另一别名冲突",
                })
            aliases[alias] = entry.term
    body_text = " ".join(s.body for s in chapter.sections)
    for entry in chapter.glossary:
        if entry.term not in body_text:
            issues.append({
                "code": "term_unused_in_text",
                "where": entry.term,
                "detail": "术语未在任一章节正文中出现",
            })
    return issues


def check_number_unit_consistency(chapter: MethodChapter) -> dict[str, Any]:
    """数字/单位一致性：正文抽取对与声明对一一对应，无冲突/未知/漏引。"""
    declared: dict[tuple[str, str], str] = {}
    value_units: dict[str, set[str]] = {}
    unknown_units: list[str] = []
    for quantity in chapter.quantities:
        canonical = canonical_number(quantity.value)
        unit = quantity.unit
        declared[(canonical, unit)] = quantity.name
        value_units.setdefault(canonical, set()).add(unit)
        if unit not in ALLOWED_UNITS_SET:
            unknown_units.append(unit)
    conflicts = sorted(cv for cv, units in value_units.items() if len(units) > 1)
    extracted: list[tuple[str, str]] = []
    for section in chapter.sections:
        extracted.extend(extract_number_unit_pairs(section.body))
    extracted_set = set(extracted)
    declared_set = set(declared.keys())
    unknown_pairs = sorted(extracted_set - declared_set)
    unreferenced = sorted(declared_set - extracted_set)
    ok = bool(
        not conflicts
        and not unknown_units
        and not unknown_pairs
        and not unreferenced
    )
    return {
        "ok": ok,
        "value_unit_conflicts": conflicts,
        "unknown_units": sorted(set(unknown_units)),
        "unknown_pairs": [list(x) for x in unknown_pairs],
        "unreferenced": [list(x) for x in unreferenced],
        "declared_pairs": [list(x) for x in sorted(declared_set)],
        "extracted_pairs": [list(x) for x in sorted(extracted_set)],
    }


def compute_version_fingerprint(chapter: MethodChapter) -> str:
    """版本指纹：对规范化结构求 SHA-256（确定性、可复算）。

    指纹取自 ``chapter.to_dict()``，不含指纹自身，因此不产生自引用循环。
    """
    return io.sha256_obj(chapter.to_dict())


def collect_blocking_issues(audit: AuditReport) -> list[str]:
    """把 audit 中「判不合格」的项汇总成人可读的阻塞原因列表。"""
    reasons: list[str] = []
    schema = audit.section_schema
    if schema.get("missing"):
        reasons.append("章节缺漏: " + ", ".join(schema["missing"]))
    if not schema.get("order_ok"):
        reasons.append("章节顺序与规定顺序不一致")
    if schema.get("duplicates"):
        reasons.append("章节键重复: " + ", ".join(schema["duplicates"]))
    if schema.get("unexpected"):
        reasons.append("出现越界章节键: " + ", ".join(schema["unexpected"]))
    if not audit.numbering.get("ok"):
        reasons.append("章节编号不连续或前缀不符")
    if audit.non_reproducible:
        reasons.append("不可复现章节: " + ", ".join(audit.non_reproducible))
    citations = audit.citations
    if citations.get("unresolved"):
        reasons.append("正文引用键悬空: " + ", ".join(citations["unresolved"]))
    if not citations.get("format_ok") or citations.get("duplicate_keys"):
        reasons.append("文献键格式非法或重复")
    if citations.get("unused"):
        reasons.append("文献键未被正文引用: " + ", ".join(citations["unused"]))
    if audit.provenance_issues or audit.binding_issues:
        reasons.append("决策 provenance 或绑定章节存在悬空 ID")
    if audit.glossary_issues:
        reasons.append("术语表不一致: " + str(len(audit.glossary_issues)) + " 项")
    if not audit.number_unit.get("ok"):
        reasons.append("数字/单位一致性检查未通过")
    return reasons


def run_audit(chapter: MethodChapter, config: Mapping[str, Any]) -> AuditReport:
    """把整章的结构化材料变成可复算的核查结果（核心计算入口）。"""
    required = list(config["required_section_keys"])
    valid_ref_keys = {b.key for b in chapter.bibliography}

    repro_missing: dict[str, list[str]] = {}
    non_reproducible: list[str] = []
    for section in chapter.sections:
        missing = check_section_reproducibility(
            section,
            min_params=int(config["min_params"]),
            min_steps=int(config["min_steps"]),
            valid_ref_keys=valid_ref_keys,
        )
        repro_missing[section.section_id] = missing
        if missing:
            non_reproducible.append(section.section_id)

    schema = validate_section_schema(chapter.sections, required)
    numbering = validate_numbering_continuity(
        chapter.sections, int(config["chapter_number"])
    )
    citations = validate_citations(
        [s.body for s in chapter.sections], chapter.bibliography
    )
    provenance_issues = validate_provenance(
        chapter.decisions, chapter.registry, config
    )
    binding_issues = validate_decision_bindings(chapter.decisions, chapter.sections)
    glossary_issues = validate_glossary(chapter)
    number_unit = check_number_unit_consistency(chapter)
    ratio = failure_point_ratio(chapter.decisions)
    fp_count = sum(1 for d in chapter.decisions if d.is_from_failure_point)
    index_value = reproducibility_index(chapter.sections)
    fingerprint = compute_version_fingerprint(chapter)

    issues: list[ReproIssue] = []
    for section_id, missing in repro_missing.items():
        for element in missing:
            issues.append(ReproIssue(
                "error", "section_not_reproducible", section_id,
                "缺少可复现要素: " + element,
            ))
    for item in schema["missing"]:
        issues.append(ReproIssue("error", "section_missing", item, "缺规定章节"))
    if not schema["order_ok"]:
        issues.append(ReproIssue("error", "section_order", "chapter", "章节顺序错乱"))
    if not numbering["ok"]:
        issues.append(ReproIssue("error", "numbering", "chapter", "章节编号不连续"))
    for key in citations["unresolved"]:
        issues.append(ReproIssue("error", "citation_unresolved", key, "正文引用键悬空"))
    for key in citations["unused"]:
        issues.append(ReproIssue("warning", "citation_unused", key, "文献键未被引用"))
    for item in provenance_issues + binding_issues:
        issues.append(ReproIssue(
            "error", str(item["code"]), str(item["decision_id"]),
            str(item["detail"]),
        ))
    for item in glossary_issues:
        issues.append(ReproIssue(
            "error", str(item["code"]), str(item["where"]), str(item["detail"])
        ))
    for pair in number_unit["unknown_pairs"]:
        issues.append(ReproIssue(
            "error", "unknown_number_unit", str(pair), "正文出现未声明的数字单位对"
        ))
    for pair in number_unit["unreferenced"]:
        issues.append(ReproIssue(
            "warning", "quantity_unreferenced", str(pair), "声明数量未被正文引用"
        ))

    return AuditReport(
        repro_missing=repro_missing,
        non_reproducible=non_reproducible,
        section_schema=schema,
        numbering=numbering,
        citations=citations,
        provenance_issues=provenance_issues,
        binding_issues=binding_issues,
        glossary_issues=glossary_issues,
        number_unit=number_unit,
        failure_point_ratio=ratio,
        failure_point_count=fp_count,
        decision_count=len(chapter.decisions),
        reproducibility_index=index_value,
        version_fingerprint=fingerprint,
        issues=issues,
    )


# ---------------------------------------------------------------------------
# 4. 配置与输入装载（require_input / upstream 数据血缘）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学默认参数，可被 ``ctx.config_value()`` 覆盖。"""
    return {
        "required_section_keys": tuple(
            ctx.config_value("method_required_sections", REQUIRED_SECTION_KEYS)
        ),
        "chapter_number": int(
            ctx.config_value("method_chapter_number", DEFAULT_CHAPTER_NUMBER)
        ),
        "min_params": int(
            ctx.config_value("method_min_params", DEFAULT_MIN_PARAMS)
        ),
        "min_steps": int(
            ctx.config_value("method_min_steps", DEFAULT_MIN_STEPS)
        ),
        "provenance_kinds": tuple(
            ctx.config_value("method_provenance_kinds", PROVENANCE_KINDS)
        ),
        "allowed_units": frozenset(
            ctx.config_value("method_allowed_units", ALLOWED_UNITS)
        ),
        "min_self_test_cases": MIN_SELF_TEST_CASES,
    }


def load_method_chapter(ctx: Any) -> MethodChapter:
    """读取 ``037_input.json``，严格解析为 MethodChapter。

    缺输入由 ``ctx.require_input`` 抛 EvidenceError 阻塞，绝不兜底造假数据。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, dict):
        raise MethodSchemaError("037_input.json 顶层必须是对象")
    container = payload.get("method_chapter")
    if not isinstance(container, dict):
        raise MethodSchemaError("037_input.json 缺 method_chapter 对象")
    raw_sections = container.get("sections")
    if not isinstance(raw_sections, list) or not raw_sections:
        raise MethodSchemaError("method_chapter.sections 必须是非空数组")
    for index, item in enumerate(raw_sections):
        if not isinstance(item, Mapping):
            raise MethodSchemaError(f"sections[{index}] 不是对象")

    sections = [MethodSection.from_dict(item) for item in raw_sections]
    decisions = [
        MethodDecision.from_dict(item)
        for item in payload.get("decisions", [])
        if isinstance(item, Mapping)
    ]
    registry = ProvenanceRegistry.from_dict(payload.get("provenance_registry", {}))
    bibliography = [
        BibliographyEntry.from_dict(item)
        for item in payload.get("bibliography", [])
        if isinstance(item, Mapping)
    ]
    glossary = [
        GlossaryTerm.from_dict(item)
        for item in payload.get("glossary", [])
        if isinstance(item, Mapping)
    ]
    quantities = [
        QuantityDecl.from_dict(item)
        for item in payload.get("quantities", [])
        if isinstance(item, Mapping)
    ]
    environment = dict(payload.get("environment", {}) or {})
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return MethodChapter(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        version=normalize_whitespace(payload.get("version", "")),
        notice=normalize_whitespace(payload.get("notice", "")),
        sections=sections,
        decisions=decisions,
        registry=registry,
        bibliography=bibliography,
        glossary=glossary,
        quantities=quantities,
        environment=environment,
        data_origin=origin,
    )


def collect_upstream_ids(view: Any) -> list[str]:
    """若上游产物存在，尽力抽取其中的失败点/设计条目 ID。

    不假设具体 schema：只读取文件原始文本并用宽松正则找 ID；读取失败
    时返回空列表由调用方如实记录，不伪造任何 ID。
    """
    if view is None:
        return []
    found: set[str] = set()
    try:
        for path in view.files("*"):
            try:
                text = path.read_text(encoding=io.ENCODING)
            except (OSError, UnicodeDecodeError):
                continue
            found.update(m.group(0) for m in UPSTREAM_ID_RE.finditer(text))
    except Exception:  # noqa: BLE001 - 上游格式未知，读取失败即如实放弃
        return []
    return sorted(found)


def load_upstream_availability(ctx: Any) -> dict[str, dict[str, Any]]:
    """可选读取 035/036 上游；缺失如实记录，不作失败、不伪造。

    返回以 ``upstream_035`` / ``upstream_036`` 为键的记录，每条含
    ``available``、``ids``、``files_read`` 与 ``note``。
    """
    records: dict[str, dict[str, Any]] = {}
    for num in (35, 36):
        view = ctx.upstream(num, optional=True)
        ids = collect_upstream_ids(view)
        files_read = len(view.files("*")) if view is not None else 0
        available = view is not None
        records[f"upstream_{num:03d}"] = {
            "num": num,
            "available": available,
            "ids": ids,
            "files_read": files_read,
            "note": (
                "上游产物存在，已纳入 ID 交叉核对"
                if available
                else "上游产物缺失，未纳入分析（不伪造）"
            ),
        }
    return records


# ---------------------------------------------------------------------------
# 5. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_provenance_rows(chapter: MethodChapter) -> list[dict[str, Any]]:
    """决策溯源表：一行一个方法决策。"""
    rows: list[dict[str, Any]] = []
    for decision in chapter.decisions:
        rows.append({
            "decision_id": decision.decision_id,
            "statement": decision.statement,
            "provenance_kind": decision.provenance_kind,
            "ref_id": decision.ref_id,
            "origin_step": decision.origin_step,
            "bound_section": decision.bound_section,
            "rationale": decision.rationale,
            "from_failure_point": int(decision.is_from_failure_point),
        })
    return rows


def render_reproducibility_rows(
    chapter: MethodChapter, audit: AuditReport
) -> list[dict[str, Any]]:
    """逐节可复现性表：一行一个小节，列出三要素齐备情况与缺项。"""
    rows: list[dict[str, Any]] = []
    for section in chapter.sections:
        missing = audit.repro_missing.get(section.section_id, [])
        rows.append({
            "section_id": section.section_id,
            "section_key": section.key,
            "number": section.number,
            "title": section.title,
            "has_parameters": int(bool(section.operational_parameters)),
            "has_source_refs": int(bool(section.source_refs)),
            "has_repro_steps": int(bool(section.reproduction_steps)),
            "missing_elements": ", ".join(missing) if missing else "",
            "reproducible": int(not missing),
        })
    return rows


def render_number_unit_rows(
    chapter: MethodChapter, audit: AuditReport
) -> list[dict[str, Any]]:
    """数字/单位一致性表：一行一个声明数量。"""
    extracted = {tuple(x) for x in audit.number_unit["extracted_pairs"]}
    rows: list[dict[str, Any]] = []
    for quantity in chapter.quantities:
        canonical = canonical_number(quantity.value)
        referenced = (canonical, quantity.unit) in extracted
        rows.append({
            "name": quantity.name,
            "value": quantity.value,
            "unit": quantity.unit,
            "canonical": canonical,
            "referenced": int(referenced),
            "status": "一致" if referenced else "未被正文引用",
        })
    return rows


def render_audit_trail(
    chapter: MethodChapter, audit: AuditReport
) -> list[dict[str, Any]]:
    """扁平审计轨迹：每条记录对应一次真实核查操作，供 JSONL 落盘。"""
    records: list[dict[str, Any]] = []
    for section in chapter.sections:
        missing = audit.repro_missing.get(section.section_id, [])
        records.append({
            "op": "section_reproducibility",
            "target": section.section_id,
            "status": "reproducible" if not missing else "not_reproducible",
            "missing": list(missing),
            "ref_keys": list(section.source_refs),
        })
    for decision in chapter.decisions:
        records.append({
            "op": "provenance_binding",
            "target": decision.decision_id,
            "status": "checked",
            "kind": decision.provenance_kind,
            "ref_id": decision.ref_id,
            "bound_section": decision.bound_section,
        })
    for key in audit.citations["cited_unique"]:
        records.append({
            "op": "citation_resolution",
            "target": key,
            "status": "resolved" if key in audit.citations["bibliography_keys"]
            else "unresolved",
        })
    for term in chapter.glossary:
        records.append({
            "op": "glossary_consistency",
            "target": term.term,
            "status": "checked",
            "alias_count": len(term.aliases),
        })
    for pair in audit.number_unit["extracted_pairs"]:
        records.append({
            "op": "number_unit_pair",
            "target": str(pair),
            "status": "checked",
        })
    records.append({
        "op": "version_fingerprint",
        "target": "chapter",
        "status": "computed",
        "sha256": audit.version_fingerprint,
    })
    return records


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录载荷。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_structured_payload(
    chapter: MethodChapter,
    audit: AuditReport,
    upstream: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """结构化 JSON 主载荷：章节 + 核查结果 + 指纹 + 上游可用性。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "version_fingerprint": audit.version_fingerprint,
        "failure_point_decision_ratio": audit.failure_point_ratio,
        "failure_point_decision_count": audit.failure_point_count,
        "decision_count": audit.decision_count,
        "reproducibility_index": audit.reproducibility_index,
        "non_reproducible_sections": list(audit.non_reproducible),
        "chapter": chapter.to_dict(),
        "audit": audit.to_dict(),
        "upstream_availability": dict(upstream),
        "environment": dict(chapter.environment),
        "checks_catalog": [list(x) for x in CHECK_CATALOG],
    }


def render_verification_payload(
    chapter: MethodChapter,
    audit: AuditReport,
    upstream: Mapping[str, Any],
    selftest: Mapping[str, Any],
) -> dict[str, Any]:
    """核验记录：逐项列出真实核查结论与统计，不夸大。"""
    return {
        "step": STEP_NUM,
        "section_schema": audit.section_schema,
        "numbering": audit.numbering,
        "citations": audit.citations,
        "repro_missing": audit.repro_missing,
        "non_reproducible_sections": list(audit.non_reproducible),
        "provenance_issues": audit.provenance_issues,
        "binding_issues": audit.binding_issues,
        "glossary_issues": audit.glossary_issues,
        "number_unit": audit.number_unit,
        "failure_point_decision_ratio": audit.failure_point_ratio,
        "failure_point_decision_count": audit.failure_point_count,
        "decision_count": audit.decision_count,
        "reproducibility_index": audit.reproducibility_index,
        "version_fingerprint": audit.version_fingerprint,
        "issues": [i.to_dict() for i in audit.issues],
        "upstream_availability": dict(upstream),
        "self_test_total": selftest["total"],
        "self_test_passed": selftest["passed"],
        "data_origin": chapter.data_origin,
        "statement": (
            "键能在输入里解析不等于文献内容已被外部查证；"
            "本记录只描述本地结构与一致性核查结果"
        ),
    }


def render_markdown(
    chapter: MethodChapter,
    audit: AuditReport,
    upstream: Mapping[str, Any],
    config: Mapping[str, Any],
) -> str:
    """渲染 Markdown 主产物：一份他人可复现的方法章节。

    内容全部取自输入材料与真实核查结果；不补写研究内容、不写定论。
    """
    lines: list[str] = []
    lines.append("# 037 方法章节初稿（研究设计与方法）")
    lines.append("")
    lines.append(f"- 项目：{chapter.project_title or '（未提供）'}")
    lines.append(f"- 版本：{chapter.version or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{chapter.data_origin}")
    if chapter.notice:
        lines.append(f"- 数据声明：{chapter.notice}")
    lines.append(f"- 版本指纹（SHA-256）：`{audit.version_fingerprint}`")
    lines.append(
        f"- 验收标准（原始）：{spec_of(STEP_NUM).acceptance}"
    )
    lines.append("")
    lines.append("> 说明：本稿把研究者的结构化材料编排为可复现的方法章节，"
                 "并逐节核查可复现三要素。程序不代写研究定论、不伪造数据、"
                 "不把本地格式校验说成已查证。")
    lines.append("")

    # --- 方法章节正文 -----------------------------------------------------
    lines.append("## 方法章节正文")
    lines.append("")
    for section in chapter.sections:
        missing = audit.repro_missing.get(section.section_id, [])
        status = "可复现" if not missing else "不可复现（缺 " + ", ".join(missing) + "）"
        lines.append(f"### {section.number} {section.title}")
        lines.append("")
        lines.append(section.body.strip())
        lines.append("")
        lines.append(f"**可复现性判定：{status}**")
        lines.append("")
        param_rows = [
            [str(k), str(v)] for k, v in sorted(section.operational_parameters.items())
        ]
        lines.append("可操作参数：")
        lines.append("")
        lines.append(io.markdown_table(["参数", "取值"], param_rows)
                     if param_rows else "（无）")
        lines.append("")
        lines.append("来源引用键：" + (
            ", ".join(section.source_refs) if section.source_refs else "（无）"
        ))
        lines.append("")
        lines.append("可执行复现步骤：")
        lines.append("")
        if section.reproduction_steps:
            for step in section.reproduction_steps:
                lines.append(f"1. {step}")
        else:
            lines.append("（无）")
        lines.append("")

    # --- 决策溯源表 -------------------------------------------------------
    lines.append("## 方法决策溯源")
    lines.append("")
    fp_decisions = [d for d in chapter.decisions if d.is_from_failure_point]
    lines.append(
        f"本稿共 {audit.decision_count} 项方法决策，其中 "
        f"{audit.failure_point_count} 项来自 pilot 失败点，"
        f"占比 {round(audit.failure_point_ratio * 100, 4)}%。"
    )
    lines.append("")
    prov_rows = []
    for decision in chapter.decisions:
        if decision.is_from_failure_point:
            source = (
                f"pilot 失败点 {decision.ref_id}（步骤 {decision.origin_step:03d}）"
            )
        else:
            source = f"原始设计 {decision.ref_id}"
        prov_rows.append([
            decision.decision_id,
            decision.statement,
            decision.provenance_kind,
            source,
            decision.bound_section,
            decision.rationale,
        ])
    lines.append(io.markdown_table(
        ["决策", "内容", "种类", "来源（provenance）", "绑定章节", "依据"],
        prov_rows,
    ))
    lines.append("")
    lines.append("来自 pilot 失败点的决策清单（逐项标注）：")
    lines.append("")
    if fp_decisions:
        for decision in fp_decisions:
            lines.append(
                f"- {decision.decision_id} {decision.statement} "
                f"← pilot 失败点 {decision.ref_id}（步骤 {decision.origin_step:03d}）"
            )
    else:
        lines.append("- （无）")
    lines.append("")
    lines.append("溯源库登记条目：")
    lines.append("")
    reg_rows = []
    for entry in chapter.registry.failure_points + chapter.registry.original_designs:
        reg_rows.append([entry.ref_id, entry.kind, entry.origin_step, entry.summary])
    lines.append(io.markdown_table(
        ["ID", "种类", "来源步骤", "摘要"], reg_rows,
    ) if reg_rows else "（无）")
    lines.append("")

    # --- 可复现性逐节检查 -------------------------------------------------
    lines.append("## 可复现性逐节检查")
    lines.append("")
    lines.append("判定口径：每节必须同时具备可操作参数、来源引用键、可执行复现步骤；"
                 "来源引用键还须能解析到输入文献库。缺任一即标为不可复现。")
    lines.append("")
    repro_rows = []
    for section in chapter.sections:
        missing = audit.repro_missing.get(section.section_id, [])
        repro_rows.append([
            section.number,
            section.title,
            int(bool(section.operational_parameters)),
            int(bool(section.source_refs)),
            int(bool(section.reproduction_steps)),
            ", ".join(missing) if missing else "（无）",
            "是" if not missing else "否",
        ])
    lines.append(io.markdown_table(
        ["编号", "章节", "参数", "引用键", "复现步骤", "缺项", "可复现"],
        repro_rows,
    ))
    lines.append("")
    lines.append(
        f"可复现性指数：{audit.reproducibility_index}（三要素加权均值，满值 1.0）。"
    )
    lines.append("")
    lines.append("不可复现章节清单：")
    lines.append("")
    if audit.non_reproducible:
        for section_id in audit.non_reproducible:
            lines.append(f"- {section_id}：缺 "
                         + ", ".join(audit.repro_missing.get(section_id, [])))
    else:
        lines.append("- （无：全部章节满足可复现三要素）")
    lines.append("")

    # --- 术语表 -----------------------------------------------------------
    lines.append("## 术语表一致性")
    lines.append("")
    gloss_rows = [
        [g.term, g.definition, ", ".join(g.aliases) if g.aliases else "（无）"]
        for g in chapter.glossary
    ]
    lines.append(io.markdown_table(
        ["术语", "定义", "别名"], gloss_rows,
    ) if gloss_rows else "（无）")
    lines.append("")
    lines.append(
        "一致性核查：重复术语 "
        f"{sum(1 for i in audit.glossary_issues if i['code'] == 'duplicate_term')} 项，"
        "空定义 "
        f"{sum(1 for i in audit.glossary_issues if i['code'] == 'empty_definition')} 项，"
        "别名冲突 "
        f"{sum(1 for i in audit.glossary_issues if i['code'] == 'alias_collision')} 项，"
        "正文未出现 "
        f"{sum(1 for i in audit.glossary_issues if i['code'] == 'term_unused_in_text')} 项。"
    )
    lines.append("")

    # --- 文献库与引用解析 -------------------------------------------------
    lines.append("## 文献库与正文引用键")
    lines.append("")
    bib_rows = [
        [b.key, b.title, b.year, b.identifier] for b in chapter.bibliography
    ]
    lines.append(io.markdown_table(
        ["键", "题名/说明", "年份", "标识"], bib_rows,
    ) if bib_rows else "（无）")
    lines.append("")
    lines.append(
        "正文引用键解析：已引用 "
        + (", ".join(audit.citations["cited_unique"])
           if audit.citations["cited_unique"] else "（无）")
        + "；悬空 "
        + (", ".join(audit.citations["unresolved"])
           if audit.citations["unresolved"] else "（无）")
        + "；未被引用 "
        + (", ".join(audit.citations["unused"])
           if audit.citations["unused"] else "（无）")
        + "。"
    )
    lines.append("")

    # --- 数字/单位一致性 --------------------------------------------------
    lines.append("## 数字/单位一致性")
    lines.append("")
    nu = audit.number_unit
    lines.append(io.markdown_table(
        ["名称", "数值", "单位", "归一值", "正文出现"],
        [[r["name"], r["value"], r["unit"], r["canonical"],
          "是" if r["referenced"] else "否"]
         for r in render_number_unit_rows(chapter, audit)],
    ))
    lines.append("")
    lines.append(
        "一致性判定："
        + ("通过" if nu["ok"] else "未通过")
        + "；未知数字单位对 "
        + str(len(nu["unknown_pairs"]))
        + " 项，未被引用声明 "
        + str(len(nu["unreferenced"]))
        + " 项，单位冲突 "
        + str(len(nu["value_unit_conflicts"]))
        + " 项。"
    )
    lines.append("")

    # --- 复现命令与环境 ---------------------------------------------------
    lines.append("## 复现命令与环境")
    lines.append("")
    env_rows = [[str(k), str(v)] for k, v in sorted(chapter.environment.items())]
    lines.append(io.markdown_table(["字段", "取值"], env_rows)
                 if env_rows else "（无）")
    lines.append("")
    commands = chapter.environment.get("reproduction_commands", [])
    lines.append("复现命令清单：")
    lines.append("")
    if commands:
        for command in commands:
            lines.append(f"1. `{command}`")
    else:
        lines.append("（无）")
    lines.append("")

    # --- 上游可用性 -------------------------------------------------------
    lines.append("## 上游 035/036 可用性（如实记录）")
    lines.append("")
    up_rows = []
    for key in sorted(upstream.keys()):
        rec = upstream[key]
        up_rows.append([
            key,
            "可用" if rec["available"] else "不可用",
            rec["files_read"],
            ", ".join(rec["ids"]) if rec["ids"] else "（无）",
            rec["note"],
        ])
    lines.append(io.markdown_table(
        ["上游", "状态", "读取文件数", "抽取 ID", "说明"], up_rows,
    ))
    lines.append("")

    # --- 复核清单 ---------------------------------------------------------
    lines.append("## 复核清单（验收断言目录）")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "判定口径"], [list(x) for x in CHECK_CATALOG],
    ))
    lines.append("")
    lines.append("## 数据血缘声明")
    lines.append("")
    lines.append(
        f"- 主输入：`selftest_inputs/{INPUT_NAME}.json`（来源 {chapter.data_origin}）。"
    )
    lines.append("- 可选上游：035 失败点清单、036 设计 v2，存在则纳入 ID 交叉核对。")
    lines.append("- 所有结构化字段、决策、文献键、术语与数字声明均来自上述输入；"
                 "版本指纹由规范化结构复算得到。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 6. 内嵌确定性自测（不依赖外部文件或网络）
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
    except Exception:  # noqa: BLE001
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """返回 ≥40 个确定性用例；含编辑距离、分位数、公式结果、往返一致等
    已知参考值断言。全部材料在本函数内构造，不读外部文件/网络。
    """
    cases: list[dict[str, Any]] = []

    def sample_section(**overrides: Any) -> MethodSection:
        base = {
            "section_id": "S1",
            "key": "research_subjects",
            "title": "研究对象",
            "number": "3.1",
            "body": "示例正文 [R01]",
            "operational_parameters": {"frame": "public"},
            "source_refs": ["R01"],
            "reproduction_steps": ["运行脚本导出索引"],
        }
        base.update(overrides)
        return MethodSection(**base)

    def sample_decision(**overrides: Any) -> MethodDecision:
        base = {
            "decision_id": "D01",
            "statement": "采用确定性种子",
            "rationale": "可复现",
            "provenance_kind": "failure_point",
            "ref_id": "FP-035-01",
            "origin_step": 35,
            "bound_section": "S5",
        }
        base.update(overrides)
        return MethodDecision(**base)

    def sample_registry() -> ProvenanceRegistry:
        return ProvenanceRegistry(
            failure_points=[
                ProvenanceEntry("FP-035-01", 35, "failure_point", "边界歧义"),
                ProvenanceEntry("FP-035-02", 35, "failure_point", "种子未固定"),
                ProvenanceEntry("FP-036-01", 36, "failure_point", "脚本混放"),
            ],
            original_designs=[
                ProvenanceEntry("OD-01", 0, "original_design", "公开语料"),
                ProvenanceEntry("OD-02", 0, "original_design", "分层校验"),
            ],
        )

    cfg = {
        "required_section_keys": REQUIRED_SECTION_KEYS,
        "chapter_number": 3,
        "min_params": 1,
        "min_steps": 1,
        "provenance_kinds": PROVENANCE_KINDS,
        "allowed_units": ALLOWED_UNITS_SET,
        "min_self_test_cases": MIN_SELF_TEST_CASES,
    }

    # --- A. 规格与常量 ---------------------------------------------------
    cases.append(_case("spec_num_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("required_section_count", len(REQUIRED_SECTION_KEYS), 8))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))

    # --- B. 文本规范化 ---------------------------------------------------
    cases.append(_case("normalize_whitespace_basic",
                       normalize_whitespace("  a   b \n c "), "a b c"))
    cases.append(_case("normalize_whitespace_empty",
                       normalize_whitespace("   "), ""))
    cases.append(_case("fold_unicode_fullwidth",
                       fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("normalize_token_mixed",
                       normalize_token("  Alpha-BETA "), "alpha beta"))
    cases.append(_case("slugify_key_basic",
                       slugify_key("Research Subjects"), "research_subjects"))
    cases.append(_case("slugify_key_cjk", slugify_key("变量与操作化"), ""))

    # --- C. 编辑距离（已知参考值） ---------------------------------------
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty_left",
                       levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_flaw_lawn",
                       levenshtein("flaw", "lawn"), 2))

    # --- D. 分位数（已知参考值） -----------------------------------------
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_quarter",
                       percentile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case("percentile_single",
                       percentile([5], 0.9), 5))
    cases.append(_case("percentile_low_clamp",
                       percentile([1, 2, 3, 4], 0.0), 1))
    cases.append(_case("percentile_empty_raises",
                       _expect_raises(lambda: percentile([], 0.5), ValueError),
                       True))

    # --- E. 数值归一 -----------------------------------------------------
    cases.append(_case("canonical_number_int_str", canonical_number("240"), "240"))
    cases.append(_case("canonical_number_float_trim",
                       canonical_number("0.80"), "0.8"))
    cases.append(_case("canonical_number_int_obj", canonical_number(3), "3"))
    cases.append(_case("canonical_number_float_obj",
                       canonical_number(240.0), "240"))

    # --- F. 正文引用键抽取与解析 -----------------------------------------
    cases.append(_case("citation_extract_two",
                       extract_citation_keys("[R01] 与 [R02]"), ["R01", "R02"]))
    cases.append(_case("citation_extract_none",
                       extract_citation_keys("无引用"), []))
    cases.append(_case("citation_extract_min_two_digits",
                       extract_citation_keys("[R1] [R02] [R003]"),
                       ["R02", "R003"]))
    bib = [BibliographyEntry("R01", "甲", 2021, "x"),
           BibliographyEntry("R02", "乙", 2022, "y")]
    cases.append(_case("citation_validate_ok",
                       validate_citations(["用 [R01] 与 [R02]"], bib)["ok"], True))
    cases.append(_case("citation_validate_unresolved",
                       validate_citations(["用 [R99]"], bib)["unresolved"], ["R99"]))
    cases.append(_case("citation_validate_unused",
                       validate_citations(["用 [R01]"], bib)["unused"], ["R02"]))

    # --- G. 逐节可复现性检查 --------------------------------------------
    cases.append(_case("repro_full_section",
                       check_section_reproducibility(
                           sample_section(), valid_ref_keys={"R01"}), []))
    cases.append(_case("repro_missing_steps",
                       check_section_reproducibility(
                           sample_section(reproduction_steps=[]),
                           valid_ref_keys={"R01"}), ["reproduction_steps"]))
    cases.append(_case("repro_unresolved_refs",
                       check_section_reproducibility(
                           sample_section(source_refs=["R99"]),
                           valid_ref_keys={"R01"}), ["source_refs_unresolved"]))
    empty_section = sample_section(
        operational_parameters={}, source_refs=[], reproduction_steps=[]
    )
    cases.append(_case("repro_all_three_missing",
                       len(check_section_reproducibility(empty_section)), 3))

    # --- H. 章节 schema 与顺序 ------------------------------------------
    ordered = [sample_section(section_id=f"S{i+1}", key=k,
                              number=f"3.{i+1}")
               for i, k in enumerate(REQUIRED_SECTION_KEYS)]
    schema_ok = validate_section_schema(ordered, REQUIRED_SECTION_KEYS)
    cases.append(_case("schema_all_present", schema_ok["missing"], []))
    cases.append(_case("schema_order_ok", schema_ok["order_ok"], True))
    cases.append(_case("schema_missing_one",
                       validate_section_schema(ordered[:-1],
                                               REQUIRED_SECTION_KEYS)["missing"],
                       ["reproduction_environment"]))
    swapped = list(ordered)
    swapped[0], swapped[1] = swapped[1], swapped[0]
    cases.append(_case("schema_swapped_order",
                       validate_section_schema(swapped,
                                               REQUIRED_SECTION_KEYS)["order_ok"],
                       False))

    # --- I. 章节编号连续性 ----------------------------------------------
    cases.append(_case("numbering_continuity_ok",
                       validate_numbering_continuity(ordered, 3)["ok"], True))
    gap = [sample_section(number="3.1"), sample_section(number="3.3")]
    cases.append(_case("numbering_gap_detected",
                       validate_numbering_continuity(gap, 3)["ok"], False))
    cases.append(_case("numbering_malformed",
                       validate_numbering_continuity(
                           [sample_section(number="三.一")], 3)["malformed"],
                       ["S1"]))
    cases.append(_case("parse_section_number_ok",
                       parse_section_number("3.8"), (3, 8)))
    cases.append(_case("parse_section_number_bad",
                       parse_section_number("abc"), None))

    # --- J. 决策溯源 -----------------------------------------------------
    reg = sample_registry()
    good_decisions = [
        sample_decision(),
        sample_decision(decision_id="D02", provenance_kind="original_design",
                        ref_id="OD-01", origin_step=0, bound_section="S1"),
    ]
    cases.append(_case("provenance_no_dangling",
                       validate_provenance(good_decisions, reg, cfg), []))
    dangling = [sample_decision(ref_id="FP-099-99")]
    cases.append(_case("provenance_dangling_detected",
                       len(validate_provenance(dangling, reg, cfg)), 1))
    cases.append(_case("provenance_dangling_code",
                       validate_provenance(dangling, reg, cfg)[0]["code"],
                       "dangling_failure_point"))
    unknown_kind = [sample_decision(provenance_kind="guess")]
    cases.append(_case("provenance_unknown_kind",
                       validate_provenance(unknown_kind, reg, cfg)[0]["code"],
                       "unknown_provenance_kind"))
    mismatch = [sample_decision(origin_step=99)]
    cases.append(_case("provenance_origin_mismatch",
                       validate_provenance(mismatch, reg, cfg)[0]["code"],
                       "origin_step_mismatch"))

    # --- K. 绑定章节 -----------------------------------------------------
    cases.append(_case("bindings_all_present",
                       validate_decision_bindings(good_decisions, ordered), []))
    cases.append(_case("bindings_dangling",
                       len(validate_decision_bindings(
                           [sample_decision(bound_section="S99")], ordered)), 1))

    # --- L. 失败点决策占比（公式结果） -----------------------------------
    ratio_decisions = [
        sample_decision(decision_id="D1"),
        sample_decision(decision_id="D2", ref_id="FP-035-02"),
        sample_decision(decision_id="D3", provenance_kind="original_design",
                        ref_id="OD-01", origin_step=0),
        sample_decision(decision_id="D4", provenance_kind="original_design",
                        ref_id="OD-02", origin_step=0),
        sample_decision(decision_id="D5", ref_id="FP-036-01", origin_step=36),
    ]
    cases.append(_case("failure_point_ratio_known",
                       failure_point_ratio(ratio_decisions), 0.6))
    cases.append(_case("failure_point_ratio_empty",
                       failure_point_ratio([]), 0.0))
    cases.append(_case("failure_point_ratio_all",
                       failure_point_ratio(
                           [sample_decision(), sample_decision()]), 1.0))

    # --- M. 可复现性指数（公式结果） -------------------------------------
    partial = sample_section(source_refs=[], reproduction_steps=[])
    cases.append(_case("reproducibility_index_mixed",
                       reproducibility_index([sample_section(), partial]), 0.65))
    cases.append(_case("reproducibility_index_full",
                       reproducibility_index([sample_section()]), 1.0))
    cases.append(_case("reproducibility_index_empty",
                       reproducibility_index([]), 0.0))

    # --- N. 数字/单位一致性 ---------------------------------------------
    cases.append(_case("number_unit_extract",
                       extract_number_unit_pairs("240 条 与 6 名"),
                       [("240", "条"), ("6", "名")]))
    nu_chapter = MethodChapter(
        sections=[sample_section(body="样本 240 条")],
        quantities=[QuantityDecl("规模", 240, "条")],
    )
    cases.append(_case("number_unit_consistency_ok",
                       check_number_unit_consistency(nu_chapter)["ok"], True))
    nu_bad = MethodChapter(
        sections=[sample_section(body="样本 240 条 与 7 次")],
        quantities=[QuantityDecl("规模", 240, "条")],
    )
    cases.append(_case("number_unit_unknown_pair",
                       check_number_unit_consistency(nu_bad)["ok"], False))
    cases.append(_case("number_unit_unknown_count",
                       len(check_number_unit_consistency(nu_bad)["unknown_pairs"]),
                       1))

    # --- O. 术语表一致性 -------------------------------------------------
    gloss_chapter = MethodChapter(
        sections=[sample_section(body="依据 标注单元 定义")],
        glossary=[GlossaryTerm("标注单元", "最小文本块", ["标注粒度"])],
    )
    cases.append(_case("glossary_consistent",
                       validate_glossary(gloss_chapter), []))
    dup_gloss = MethodChapter(
        sections=[sample_section(body="出现 标注单元")],
        glossary=[GlossaryTerm("标注单元", "定义甲", []),
                  GlossaryTerm("标注单元", "定义乙", [])],
    )
    cases.append(_case("glossary_duplicate_detected",
                       len(validate_glossary(dup_gloss)), 1))

    # --- P. 版本指纹 -----------------------------------------------------
    fp_chapter = MethodChapter(version="0.3.7", project_title="甲")
    cases.append(_case("fingerprint_deterministic",
                       compute_version_fingerprint(fp_chapter),
                       compute_version_fingerprint(
                           MethodChapter(version="0.3.7", project_title="甲"))))
    other = MethodChapter(version="0.3.8", project_title="甲")
    cases.append(_case("fingerprint_changes",
                       compute_version_fingerprint(fp_chapter)
                       != compute_version_fingerprint(other), True))
    cases.append(_case("fingerprint_length",
                       len(compute_version_fingerprint(fp_chapter)), 64))

    # --- Q. 数据模型 JSON 往返一致 ---------------------------------------
    cases.append(_case("roundtrip_method_section",
                       MethodSection.from_dict(sample_section().to_dict()).to_dict()
                       == sample_section().to_dict(), True))
    cases.append(_case("roundtrip_method_decision",
                       MethodDecision.from_dict(
                           sample_decision().to_dict()).to_dict()
                       == sample_decision().to_dict(), True))
    cases.append(_case("roundtrip_provenance_entry",
                       ProvenanceEntry.from_dict(
                           ProvenanceEntry("FP-035-01", 35, "failure_point", "x")
                           .to_dict()).to_dict()
                       == ProvenanceEntry("FP-035-01", 35, "failure_point", "x")
                       .to_dict(), True))
    cases.append(_case("roundtrip_provenance_registry",
                       ProvenanceRegistry.from_dict(reg.to_dict()).to_dict()
                       == reg.to_dict(), True))
    cases.append(_case("roundtrip_bibliography",
                       BibliographyEntry.from_dict(bib[0].to_dict()).to_dict()
                       == bib[0].to_dict(), True))
    cases.append(_case("roundtrip_glossary_term",
                       GlossaryTerm.from_dict(
                           GlossaryTerm("标注单元", "定义", ["别名"])
                           .to_dict()).to_dict()
                       == GlossaryTerm("标注单元", "定义", ["别名"]).to_dict(),
                       True))
    cases.append(_case("roundtrip_quantity",
                       QuantityDecl.from_dict(
                           QuantityDecl("规模", 240, "条").to_dict()).to_dict()
                       == QuantityDecl("规模", 240, "条").to_dict(), True))
    cases.append(_case("roundtrip_repro_issue",
                       ReproIssue.from_dict(
                           ReproIssue("error", "code", "where", "detail")
                           .to_dict()).to_dict()
                       == ReproIssue("error", "code", "where", "detail")
                       .to_dict(), True))
    clean_bib = [BibliographyEntry("R01", "甲", 2021, "x")]
    full_chapter = MethodChapter(
        project_title="项目", version="0.3.7", notice="声明",
        sections=ordered, decisions=good_decisions, registry=reg,
        bibliography=clean_bib, glossary=[],
        quantities=[],
        environment={"python": "3.13"}, data_origin="SYNTHETIC_SELFTEST",
    )
    cases.append(_case("roundtrip_method_chapter",
                       MethodChapter.from_dict(full_chapter.to_dict()).to_dict()
                       == full_chapter.to_dict(), True))
    audit_sample = run_audit(full_chapter, cfg)
    cases.append(_case("roundtrip_audit_report",
                       AuditReport.from_dict(audit_sample.to_dict()).to_dict()
                       == audit_sample.to_dict(), True))

    # --- R. 审计汇总与渲染辅助 -------------------------------------------
    cases.append(_case("audit_no_blocking_on_good_input",
                       collect_blocking_issues(run_audit(full_chapter, cfg)), []))
    bad_chapter = MethodChapter(
        project_title="项目", version="v", sections=ordered,
        decisions=[sample_decision(ref_id="FP-099-99")], registry=reg,
        bibliography=bib, glossary=gloss_chapter.glossary,
        quantities=[QuantityDecl("规模", 240, "条")],
        environment={}, data_origin="X",
    )
    bad_audit = run_audit(bad_chapter, cfg)
    cases.append(_case("audit_detects_dangling_provenance",
                       len(collect_blocking_issues(bad_audit)) > 0, True))
    cases.append(_case("provenance_rows_count",
                       len(render_provenance_rows(full_chapter)),
                       len(full_chapter.decisions)))
    cases.append(_case("repro_rows_count",
                       len(render_reproducibility_rows(full_chapter,
                                                       audit_sample)),
                       len(full_chapter.sections)))
    cases.append(_case("markdown_table_header",
                       io.markdown_table(["a", "b"], [["1", "2"]])
                       .startswith("| a | b |"), True))
    cases.append(_case("sha256_known_length",
                       len(io.sha256_bytes(b"abc")), 64))
    cases.append(_case("selftest_case_count_ge_40", len(cases) >= 40, True))

    return cases


# ---------------------------------------------------------------------------
# 7. Step 实现：装载 → 真实计算 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step037(Step):
    """037 method_chapter_draft：把结构化材料编排为可复现方法章节并逐节核查。"""

    SPEC_NUM = 37  # 与 steps_data.py 的 num=37 对应（审计按字面量校验）
    requires_human = False
    description = (
        "编排方法章节结构 schema，逐节检查可复现性、决策溯源、引用键、"
        "术语与数字单位一致性，产出多格式可复现稿"
    )

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.chapter: MethodChapter | None = None
        self.audit: AuditReport | None = None
        self.upstream: dict[str, dict[str, Any]] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.chapter = load_method_chapter(self.ctx)

    def _audit(self) -> None:
        assert self.chapter is not None
        self.upstream = load_upstream_availability(self.ctx)
        self.audit = run_audit(self.chapter, self.config)

    def _validate(self) -> None:
        """把「悬空绑定 / 不可复现 / 引用悬空 / 数字单位不一致」判为不合格。"""
        assert self.audit is not None
        reasons = collect_blocking_issues(self.audit)
        if reasons:
            raise MethodSchemaError(
                "输入材料不满足 037 方法章节验收标准，停止产出：\n  - "
                + "\n  - ".join(reasons[:12])
            )

    def _write(self) -> list[Any]:
        assert self.chapter is not None and self.audit is not None
        store = self.store
        self.selftest_results = self_test()
        selftest_payload = render_self_test_payload(self.selftest_results)
        written: list[Any] = []

        structured = render_structured_payload(
            self.chapter, self.audit, self.upstream, self.config
        )
        written.append(store.write_json(ARTIFACT_JSON, structured))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, selftest_payload
        ))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                self.chapter, self.audit, self.upstream, selftest_payload
            ),
        ))
        written.append(store.write_csv(
            ARTIFACT_PROVENANCE_CSV,
            render_provenance_rows(self.chapter),
            fieldnames=["decision_id", "statement", "provenance_kind",
                        "ref_id", "origin_step", "bound_section",
                        "rationale", "from_failure_point"],
        ))
        written.append(store.write_csv(
            ARTIFACT_REPRO_CSV,
            render_reproducibility_rows(self.chapter, self.audit),
            fieldnames=["section_id", "section_key", "number", "title",
                        "has_parameters", "has_source_refs", "has_repro_steps",
                        "missing_elements", "reproducible"],
        ))
        written.append(store.write_csv(
            ARTIFACT_NUMBER_UNIT_CSV,
            render_number_unit_rows(self.chapter, self.audit),
            fieldnames=["name", "value", "unit", "canonical",
                        "referenced", "status"],
        ))
        written.append(store.write_jsonl(
            ARTIFACT_TRAIL_JSONL,
            render_audit_trail(self.chapter, self.audit),
        ))
        report = render_markdown(
            self.chapter, self.audit, self.upstream, self.config
        )
        written.append(store.write_text(ARTIFACT_MD, report))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._audit()
        self._validate()
        written = self._write()
        assert self.chapter is not None and self.audit is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": len(self.chapter.sections),
                "decision_count": self.audit.decision_count,
                "failure_point_decision_count": self.audit.failure_point_count,
                "failure_point_decision_ratio": self.audit.failure_point_ratio,
                "non_reproducible_sections": len(self.audit.non_reproducible),
                "reproducibility_index": self.audit.reproducibility_index,
                "version_fingerprint": self.audit.version_fingerprint,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_035_available": self.upstream["upstream_035"]["available"],
                "upstream_036_available": self.upstream["upstream_036"]["available"],
                "data_origin": self.chapter.data_origin,
            },
            note="章节、决策、文献键、术语与数字声明均来自输入材料；"
                 "程序只做结构化、可复现性核查与验收，不代写研究内容",
        )

    def _checks(self) -> list[Check]:
        """验收断言：全部基于产物内容或真实复算。"""
        checks: list[Check] = []
        try:
            structured = self.store.read_json(ARTIFACT_JSON)
        except (FileNotFoundError, ValueError, OSError):
            structured = {}
        rebuilt = (
            MethodChapter.from_dict(structured["chapter"])
            if "chapter" in structured else self.chapter
        )
        assert rebuilt is not None
        valid_ref_keys = {b.key for b in rebuilt.bibliography}

        # 1. 章节结构 schema
        schema = validate_section_schema(
            rebuilt.sections, self.config["required_section_keys"]
        )
        checks.append(Check(
            "section_schema_complete",
            not schema["missing"] and schema["order_ok"]
            and not schema["duplicates"] and not schema["unexpected"],
            f"缺漏 {schema['missing']}，顺序 "
            f"{'正确' if schema['order_ok'] else '错乱'}，"
            f"重复 {schema['duplicates']}，越界 {schema['unexpected']}",
            ARTIFACT_JSON,
        ))

        # 2. 章节编号连续性
        numbering = validate_numbering_continuity(
            rebuilt.sections, self.config["chapter_number"]
        )
        checks.append(Check(
            "numbering_continuity", numbering["ok"],
            f"前缀 {numbering['prefixes']}，二级编号 {numbering['sub_numbers']}，"
            f"期望 {numbering['expected_sub_numbers']}",
            ARTIFACT_JSON,
        ))

        # 3. 逐节可复现性（重算）
        non_repro = [
            s.section_id for s in rebuilt.sections
            if check_section_reproducibility(
                s,
                min_params=int(self.config["min_params"]),
                min_steps=int(self.config["min_steps"]),
                valid_ref_keys=valid_ref_keys,
            )
        ]
        checks.append(Check(
            "all_sections_reproducible", not non_repro,
            f"不可复现章节 {non_repro}（共 {len(rebuilt.sections)} 节）",
            ARTIFACT_REPRO_CSV,
        ))

        # 4. 正文引用键全解析（重算）
        citations = validate_citations(
            [s.body for s in rebuilt.sections], rebuilt.bibliography
        )
        checks.append(Check(
            "citation_keys_all_resolved", citations["ok"],
            f"已引用 {citations['cited_unique']}，悬空 "
            f"{citations['unresolved']}，未用 {citations['unused']}",
            ARTIFACT_JSON,
        ))

        # 5. 决策 provenance 不悬空（重算）
        provenance = validate_provenance(
            rebuilt.decisions, rebuilt.registry, self.config
        )
        bindings = validate_decision_bindings(
            rebuilt.decisions, rebuilt.sections
        )
        checks.append(Check(
            "provenance_no_dangling", not provenance and not bindings,
            f"provenance 问题 {len(provenance)} 项，绑定问题 {len(bindings)} 项",
            ARTIFACT_PROVENANCE_CSV,
        ))

        # 6. 失败点决策占比复算
        recomputed_ratio = failure_point_ratio(rebuilt.decisions)
        stored_ratio = structured.get("failure_point_decision_ratio")
        ratio_ok = (
            isinstance(stored_ratio, (int, float))
            and abs(float(stored_ratio) - recomputed_ratio) < 1e-9
        )
        checks.append(Check(
            "failure_point_ratio_recomputed", ratio_ok,
            f"复算 {recomputed_ratio}，产物记录 {stored_ratio}",
            ARTIFACT_JSON,
        ))

        # 7. 术语表一致性
        glossary = validate_glossary(rebuilt)
        checks.append(Check(
            "glossary_consistent", not glossary,
            f"术语表问题 {len(glossary)} 项", ARTIFACT_JSON,
        ))

        # 8. 数字/单位一致性
        number_unit = check_number_unit_consistency(rebuilt)
        checks.append(Check(
            "number_unit_consistent", number_unit["ok"],
            f"未知对 {len(number_unit['unknown_pairs'])}，漏引 "
            f"{len(number_unit['unreferenced'])}，冲突 "
            f"{len(number_unit['value_unit_conflicts'])}",
            ARTIFACT_NUMBER_UNIT_CSV,
        ))

        # 9. 版本指纹复算
        recomputed_fp = compute_version_fingerprint(rebuilt)
        checks.append(Check(
            "version_fingerprint_matches",
            structured.get("version_fingerprint") == recomputed_fp,
            f"复算 {recomputed_fp[:16]}…，产物 "
            f"{str(structured.get('version_fingerprint'))[:16]}…",
            ARTIFACT_JSON,
        ))

        # 10. 主产物包含全部章节标题
        try:
            md = self.store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            md = ""
        all_titles = bool(md) and all(
            s.title in md for s in rebuilt.sections
        )
        checks.append(Check(
            "main_markdown_contains_all_sections", all_titles,
            f"主产物 {len(md)} 字符，覆盖 "
            f"{sum(1 for s in rebuilt.sections if s.title in md)}"
            f"/{len(rebuilt.sections)} 个章节标题",
            ARTIFACT_MD,
        ))

        # 11. 主产物标注来自失败点的决策
        fp_decisions = [d for d in rebuilt.decisions
                        if d.is_from_failure_point]
        pilot_ok = (
            bool(md)
            and all(d.ref_id in md for d in fp_decisions)
            and ("pilot 失败点" in md or "失败点" in md)
        )
        checks.append(Check(
            "report_annotates_pilot_decisions", pilot_ok,
            f"失败点决策 {len(fp_decisions)} 项，ID 全部出现在主产物",
            ARTIFACT_MD,
        ))

        # 12. 数据模型往返一致
        checks.append(Check(
            "structured_json_roundtrip",
            rebuilt.to_dict() == structured.get("chapter"),
            "由结构化产物重建后与原文逐字段一致", ARTIFACT_JSON,
        ))

        # 13. 自测记录
        try:
            st = self.store.read_json(ARTIFACT_SELFTEST)
        except (FileNotFoundError, ValueError, OSError):
            st = {}
        st_ok = (
            st.get("total", 0) >= self.config["min_self_test_cases"]
            and st.get("passed") == st.get("total")
        )
        checks.append(Check(
            "self_test_record_all_passed", st_ok,
            f"自测 {st.get('passed')}/{st.get('total')} 通过",
            ARTIFACT_SELFTEST,
        ))

        # 14. 溯源表行数
        rows = io.read_csv(self.store.resolve(ARTIFACT_PROVENANCE_CSV))
        checks.append(Check(
            "provenance_csv_row_count_matches",
            len(rows) == len(rebuilt.decisions),
            f"溯源表 {len(rows)} 行，决策 {len(rebuilt.decisions)} 条",
            ARTIFACT_PROVENANCE_CSV,
        ))

        # 15. 逐节表行数
        repro_rows = io.read_csv(self.store.resolve(ARTIFACT_REPRO_CSV))
        checks.append(Check(
            "reproducibility_csv_row_count_matches",
            len(repro_rows) == len(rebuilt.sections),
            f"逐节表 {len(repro_rows)} 行，章节 {len(rebuilt.sections)} 节",
            ARTIFACT_REPRO_CSV,
        ))

        # 16. 上游可用性如实记录
        honest = bool(self.upstream) and all(
            isinstance(rec.get("available"), bool)
            and (rec["available"] or not rec.get("ids"))
            and isinstance(rec.get("files_read"), int)
            for rec in self.upstream.values()
        )
        checks.append(Check(
            "upstream_availability_recorded", honest,
            f"035 可用 {self.upstream.get('upstream_035', {}).get('available')}，"
            f"036 可用 {self.upstream.get('upstream_036', {}).get('available')}"
            "（缺失不伪造）",
            ARTIFACT_VERIFICATION,
        ))

        # 17. 核验记录字段齐全
        try:
            vr = self.store.read_json(ARTIFACT_VERIFICATION)
        except (FileNotFoundError, ValueError, OSError):
            vr = {}
        required_keys = (
            "section_schema", "numbering", "citations", "repro_missing",
            "provenance_issues", "glossary_issues", "number_unit",
            "version_fingerprint", "upstream_availability",
        )
        checks.append(Check(
            "verification_record_complete",
            all(k in vr for k in required_keys),
            f"核验记录含 {sum(1 for k in required_keys if k in vr)}"
            f"/{len(required_keys)} 个必需字段",
            ARTIFACT_VERIFICATION,
        ))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step037


# ---------------------------------------------------------------------------
# 8. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 037 method_chapter_draft：可复现方法章节与逐节核查"
    )
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不读外部文件）")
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
