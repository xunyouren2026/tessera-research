# -*- coding: utf-8 -*-
"""步骤 009/100 · proposal_draft_v1（开题报告初稿）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 写开题报告初稿（问题/假设/方法/贡献/时间线）
    输入  : 005-008 全部输出（本步以研究者已录入的五要素材料为输入）
    输出  : 2-5 页开题报告
    产物  : outputs/009_proposal_v1.pdf
    验收  : 五要素齐全；时间线按月分解；贡献声明与 gap 一一对应

本模块做的是一件真实、有限、可复算的软件工作：把"已经由研究者录入的
开题五要素材料"转成带 schema 校验、带时间线跨度复算、带贡献-空白映射、
带合法版式产物、带字节级自校验、带程序化验收的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不代替研究者提出研究问题、假设、方法或贡献。五要素正文必须来自
      ``selftest_inputs/009_input.json``（real 模式为 ``inputs/009_input.json``），
      缺输入即由框架抛 EvidenceError 阻塞，程序不生成任何替代内容。
    * 不把"文本改名"冒充 PDF。``outputs/009_proposal_v1.pdf`` 由本模块内联的
      纯标准库 PDF 1.4 写入器真实构造：Catalog / Pages / Page / Contents /
      Font(Helvetica) 对象、内容流文本转义、ASCII 转写、正确的字节偏移
      xref 表、trailer、startxref 与 ``%%EOF``。
    * 不谎称中文在 Helvetica/WinAnsi 下可直接显示。非 ASCII 字符以确定性的
      ``[U+XXXX]`` 形式转写进 PDF 内容流（可逆、可复算），完整中文全文另存
      同名 ``.md`` 供人工复核；这一取舍在产物里显式写明。
    * 不把本地格式校验说成"内容已被核实"，不把合成自检材料冒充科研结论；
      selftest 产出的每个文件都携带 data_origin=SYNTHETIC_SELFTEST 标记。
    * 不替导师审批。本步只产出初稿与校验记录，评审留给 010（人工步骤）。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖任何第三方包。所有文本规范化、ASCII 转写、
PDF 对象装配、字节偏移计算与校验、日期/月份算法、Levenshtein/Jaccard、
schema 校验、映射覆盖率、渲染与自测均在本文件内真实实现，可直接单跑：

    python 009_proposal_draft_v1/s009_proposal_draft_v1.py --self-test
    python 009_proposal_draft_v1/s009_proposal_draft_v1.py --selftest
    python -m research_agent run 009 --selftest
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（009_proposal_draft_v1/），不是 Python 包。
# 加入项目根，使本文件独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 9
SLUG = "proposal_draft_v1"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 009_proposal_v1.pdf
ARTIFACT_MD = "009_proposal_v1.md"                       # 同名全文（中文）
ARTIFACT_JSON = "009_proposal_v1.json"                   # 结构化全文
ARTIFACT_TIMELINE_CSV = "009_timeline.csv"               # 时间线按月明细
ARTIFACT_GAPMAP_CSV = "009_gap_map.csv"                  # 贡献-空白映射明细
ARTIFACT_LAYOUT = "009_pdf_layout.json"                  # PDF 对象布局与偏移
ARTIFACT_VERIFICATION = "009_verification.json"          # 校验记录
ARTIFACT_SELFTEST = "009_self_test.json"                 # 内嵌自测记录

INPUT_NAME = "009_input"

# 五要素：开题报告必须有且可逐项校验的顶层字段。
FIVE_ELEMENTS = ("problem", "hypotheses", "methods", "contributions", "timeline")
PROBLEM_REQUIRED_KEYS = ("statement", "background", "scope")

MIN_STATEMENT_CHARS = 8
MIN_HYPOTHESES = 1
MIN_METHODS = 1
MIN_GAPS = 1
MIN_CONTRIBUTIONS = 1
MIN_TIMELINE_MONTHS = 2
DEFAULT_RECENT_WINDOW_MONTHS = 24

# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）。
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 11
PDF_LEADING = 14
PDF_MARGIN = 60
PDF_LINE_WIDTH = 88
PDF_LINES_PER_PAGE = 46
PDF_FONT_RESOURCE = b"/F1"
PDF_BASE_FONT = b"Helvetica"

# PDF 固定对象体（全部 ASCII，便于字节级偏移复算）。
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = b"% stdlib-pdf-1.4 ascii-transliterated content; see companion .md\n"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,31}$")
MONTH_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_PATTERN = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_PATTERN = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
ISO_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_PATTERN = re.compile(r"[\u3400-\u9fff]")
UNICODE_TAG_PATTERN = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
STARTXREF_LINE = re.compile(rb"startxref\s+(\d+)\s+%%EOF")
SIZE_PATTERN = re.compile(rb"/Size\s+(\d+)")
ROOT_PATTERN = re.compile(rb"/Root\s+(\d+)\s+(\d+)\s+R")
XREF_ENTRY_PATTERN = re.compile(rb"^(\d{10})\s(\d{5})\s([nf])\s$")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ProposalSchemaError(ValueError):
    """开题五要素的字段、类型或引用不符合 schema。"""


class DateParseError(ValueError):
    """日期或年月字段无法按受支持的格式解析。"""


class GapMappingError(ValueError):
    """贡献声明与研究空白的映射存在孤儿、重复或未知引用。"""


class PDFBuildError(ValueError):
    """PDF 对象装配或内容流构造失败（程序侧问题）。"""


class PDFValidationError(ValueError):
    """PDF 字节结构与 xref 偏移不一致，产物不合格。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


def _as_list(value: Any) -> list[Any]:
    """把输入字段安全地收敛为列表；非列表一律视为空，交由 schema 校验报错。"""
    if isinstance(value, list):
        return list(value)
    return []


def _as_str(value: Any) -> str:
    """把标量收敛为字符串；None 视为空串。"""
    return "" if value is None else str(value)


def _as_str_list(value: Any) -> list[str]:
    """把字符串或列表收敛为字符串列表。"""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [_as_str(x) for x in value]
    return []


@dataclass
class Hypothesis:
    """一条研究假设。statement 必须来自输入材料，程序不代写。"""

    id: str = ""
    statement: str = ""
    rationale: str = ""
    testable: bool = False
    linked_methods: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "statement": self.statement,
            "rationale": self.rationale,
            "testable": bool(self.testable),
            "linked_methods": list(self.linked_methods),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            id=_as_str(payload.get("id")),
            statement=_as_str(payload.get("statement")),
            rationale=_as_str(payload.get("rationale")),
            testable=bool(payload.get("testable", False)),
            linked_methods=_as_str_list(payload.get("linked_methods")),
        )

    @property
    def statement_length(self) -> int:
        return len(self.statement.strip())

    @property
    def reference_count(self) -> int:
        return len(self.linked_methods)


@dataclass
class Method:
    """一条研究方法。procedure 描述可复算的步骤，不写结论。"""

    id: str = ""
    name: str = ""
    procedure: str = ""
    data_source: str = ""
    linked_hypotheses: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "procedure": self.procedure,
            "data_source": self.data_source,
            "linked_hypotheses": list(self.linked_hypotheses),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Method":
        return cls(
            id=_as_str(payload.get("id")),
            name=_as_str(payload.get("name")),
            procedure=_as_str(payload.get("procedure")),
            data_source=_as_str(payload.get("data_source")),
            linked_hypotheses=_as_str_list(payload.get("linked_hypotheses")),
        )

    @property
    def procedure_length(self) -> int:
        return len(self.procedure.strip())


@dataclass
class Gap:
    """一条研究空白，作为贡献声明的主键来源。"""

    id: str = ""
    description: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Gap":
        return cls(
            id=_as_str(payload.get("id")),
            description=_as_str(payload.get("description")),
            source=_as_str(payload.get("source")),
        )

    @property
    def normalized_description(self) -> str:
        return normalize_whitespace(fold_unicode(self.description))


@dataclass
class Contribution:
    """一条贡献声明；gap_id 指向唯一的研究空白。"""

    id: str = ""
    statement: str = ""
    gap_id: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "statement": self.statement,
            "gap_id": self.gap_id,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Contribution":
        return cls(
            id=_as_str(payload.get("id")),
            statement=_as_str(payload.get("statement")),
            gap_id=_as_str(payload.get("gap_id")),
            evidence=_as_str(payload.get("evidence")),
        )

    @property
    def has_gap(self) -> bool:
        return bool(self.gap_id.strip())


@dataclass
class TimelineEntry:
    """时间线中的一个月条目。month 必须是严格的 YYYY-MM。"""

    month: str = ""
    task: str = ""
    milestone: str = ""
    deliverable: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "task": self.task,
            "milestone": self.milestone,
            "deliverable": self.deliverable,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TimelineEntry":
        return cls(
            month=_as_str(payload.get("month")),
            task=_as_str(payload.get("task")),
            milestone=_as_str(payload.get("milestone")),
            deliverable=_as_str(payload.get("deliverable")),
        )

    @property
    def absolute_month(self) -> int:
        return month_index_of(self.month)


@dataclass
class SchemaIssue:
    """一条可定位的校验问题；severity 为 error 或 warning。"""

    path: str = ""
    message: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "message": self.message,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            path=_as_str(payload.get("path")),
            message=_as_str(payload.get("message")),
            severity=_as_str(payload.get("severity")) or "error",
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class Proposal:
    """开题报告初稿的顶层聚合。problem 是自由字段字典，正文来自输入。"""

    project_title: str = ""
    version: str = ""
    draft_date: str = ""
    problem: dict[str, Any] = field(default_factory=dict)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    methods: list[Method] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)
    contributions: list[Contribution] = field(default_factory=list)
    timeline: list[TimelineEntry] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "version": self.version,
            "draft_date": self.draft_date,
            "problem": dict(self.problem),
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "methods": [m.to_dict() for m in self.methods],
            "gaps": [g.to_dict() for g in self.gaps],
            "contributions": [c.to_dict() for c in self.contributions],
            "timeline": [t.to_dict() for t in self.timeline],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Proposal":
        raw_problem = payload.get("problem", {})
        problem = dict(raw_problem) if isinstance(raw_problem, Mapping) else {}
        return cls(
            project_title=_as_str(payload.get("project_title")),
            version=_as_str(payload.get("version")),
            draft_date=_as_str(payload.get("draft_date")),
            problem=problem,
            hypotheses=[Hypothesis.from_dict(x) for x in _as_list(payload.get("hypotheses"))],
            methods=[Method.from_dict(x) for x in _as_list(payload.get("methods"))],
            gaps=[Gap.from_dict(x) for x in _as_list(payload.get("gaps"))],
            contributions=[Contribution.from_dict(x) for x in _as_list(payload.get("contributions"))],
            timeline=[TimelineEntry.from_dict(x) for x in _as_list(payload.get("timeline"))],
            data_origin=_as_str(payload.get("data_origin")),
            notice=_as_str(payload.get("notice")),
            config=dict(payload.get("config", {})) if isinstance(payload.get("config"), Mapping) else {},
        )

    @property
    def gap_ids(self) -> list[str]:
        return [g.id for g in self.gaps]

    @property
    def contribution_ids(self) -> list[str]:
        return [c.id for c in self.contributions]

    @property
    def hypothesis_ids(self) -> list[str]:
        return [h.id for h in self.hypotheses]

    @property
    def method_ids(self) -> list[str]:
        return [m.id for m in self.methods]

    @property
    def timeline_months(self) -> list[str]:
        return [t.month for t in self.timeline]


@dataclass
class TimelineResult:
    """时间线按月复算的真实结果：跨度、连续性、缺口、重复与顺序。"""

    months: list[str] = field(default_factory=list)
    sorted_months: list[str] = field(default_factory=list)
    first_month: str = ""
    last_month: str = ""
    span_months: int = 0
    month_count: int = 0
    expected_month_count: int = 0
    contiguous: bool = False
    ordered: bool = False
    gaps: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    invalid_months: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "months": list(self.months),
            "sorted_months": list(self.sorted_months),
            "first_month": self.first_month,
            "last_month": self.last_month,
            "span_months": self.span_months,
            "month_count": self.month_count,
            "expected_month_count": self.expected_month_count,
            "contiguous": bool(self.contiguous),
            "ordered": bool(self.ordered),
            "gaps": list(self.gaps),
            "duplicates": list(self.duplicates),
            "invalid_months": list(self.invalid_months),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TimelineResult":
        return cls(
            months=_as_str_list(payload.get("months")),
            sorted_months=_as_str_list(payload.get("sorted_months")),
            first_month=_as_str(payload.get("first_month")),
            last_month=_as_str(payload.get("last_month")),
            span_months=int(payload.get("span_months", 0)),
            month_count=int(payload.get("month_count", 0)),
            expected_month_count=int(payload.get("expected_month_count", 0)),
            contiguous=bool(payload.get("contiguous", False)),
            ordered=bool(payload.get("ordered", False)),
            gaps=_as_str_list(payload.get("gaps")),
            duplicates=_as_str_list(payload.get("duplicates")),
            invalid_months=_as_str_list(payload.get("invalid_months")),
        )


@dataclass
class GapMapResult:
    """贡献声明与研究空白的映射结果（一一对应与覆盖率）。"""

    rows: list[dict[str, Any]] = field(default_factory=list)
    mapped: dict[str, str] = field(default_factory=dict)
    orphan_contributions: list[str] = field(default_factory=list)
    uncovered_gaps: list[str] = field(default_factory=list)
    unknown_gap_refs: list[dict[str, str]] = field(default_factory=list)
    duplicate_bindings: list[dict[str, str]] = field(default_factory=list)
    coverage: float = 0.0
    one_to_one: bool = False
    gap_count: int = 0
    contribution_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": [dict(r) for r in self.rows],
            "mapped": dict(self.mapped),
            "orphan_contributions": list(self.orphan_contributions),
            "uncovered_gaps": list(self.uncovered_gaps),
            "unknown_gap_refs": [dict(x) for x in self.unknown_gap_refs],
            "duplicate_bindings": [dict(x) for x in self.duplicate_bindings],
            "coverage": round(self.coverage, 6),
            "one_to_one": bool(self.one_to_one),
            "gap_count": self.gap_count,
            "contribution_count": self.contribution_count,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GapMapResult":
        return cls(
            rows=[dict(x) for x in _as_list(payload.get("rows")) if isinstance(x, Mapping)],
            mapped={_as_str(k): _as_str(v) for k, v in dict(payload.get("mapped", {})).items()},
            orphan_contributions=_as_str_list(payload.get("orphan_contributions")),
            uncovered_gaps=_as_str_list(payload.get("uncovered_gaps")),
            unknown_gap_refs=[dict(x) for x in _as_list(payload.get("unknown_gap_refs")) if isinstance(x, Mapping)],
            duplicate_bindings=[dict(x) for x in _as_list(payload.get("duplicate_bindings")) if isinstance(x, Mapping)],
            coverage=float(payload.get("coverage", 0.0)),
            one_to_one=bool(payload.get("one_to_one", False)),
            gap_count=int(payload.get("gap_count", 0)),
            contribution_count=int(payload.get("contribution_count", 0)),
        )


@dataclass
class PDFDocument:
    """一次 PDF 装配的结果；payload 为真实字节，其余为可复算的布局信息。"""

    payload: bytes = b""
    object_offsets: dict[int, int] = field(default_factory=dict)
    xref_offset: int = 0
    object_count: int = 0
    size: int = 0
    root_id: int = 1
    info_id: int = 0
    page_count: int = 0
    title: str = ""
    author: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "payload_b64": base64.b64encode(self.payload).decode("ascii"),
            "object_offsets": {str(k): int(v) for k, v in sorted(self.object_offsets.items())},
            "xref_offset": self.xref_offset,
            "object_count": self.object_count,
            "size": self.size,
            "root_id": self.root_id,
            "info_id": self.info_id,
            "page_count": self.page_count,
            "title": self.title,
            "author": self.author,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PDFDocument":
        offsets = {int(k): int(v) for k, v in dict(payload.get("object_offsets", {})).items()}
        return cls(
            payload=base64.b64decode(_as_str(payload.get("payload_b64")).encode("ascii")),
            object_offsets=offsets,
            xref_offset=int(payload.get("xref_offset", 0)),
            object_count=int(payload.get("object_count", 0)),
            size=int(payload.get("size", 0)),
            root_id=int(payload.get("root_id", 1)),
            info_id=int(payload.get("info_id", 0)),
            page_count=int(payload.get("page_count", 0)),
            title=_as_str(payload.get("title")),
            author=_as_str(payload.get("author")),
        )

    @property
    def byte_length(self) -> int:
        return len(self.payload)


# ---------------------------------------------------------------------------
# 3. 文本规范化、ASCII 转写与相似度
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意连续空白（含换行、制表符）折叠为单个空格并去首尾。"""
    return re.sub(r"\s+", " ", _as_str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 兼容归一化，供标识符/文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def tokenize(text: str) -> list[str]:
    """按 Unicode 词字符切词并小写；用于 Jaccard 与可执行性辅助判断。"""
    return [tok.lower() for tok in WORD_PATTERN.findall(fold_unicode(text))]


def slugify(text: str, *, max_length: int = 60) -> str:
    """把文本收敛为可机读的 slug；非字母数字折叠为连字符。"""
    lowered = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return cleaned[:max_length].rstrip("-")


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（完整 DP 矩阵），用于标题/意见文本的相似度复算。"""
    a, b = _as_str(left), _as_str(right)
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


def normalized_similarity(left: str, right: str) -> float:
    """1 - 编辑距离/较长串长度；两者皆空时定义为 1.0。"""
    a, b = _as_str(left), _as_str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def token_jaccard(left: str, right: str) -> float:
    """词集合 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = set(tokenize(left)), set(tokenize(right))
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def text_fingerprint(text: str) -> str:
    """文本归一化后的 SHA-256 前 12 位十六进制，供内容一致性比对。"""
    digest = hashlib.sha256(fold_unicode(text).encode("utf-8")).hexdigest()
    return digest[:12]


def ascii_transliterate(text: str) -> str:
    """把非 ASCII 字符确定性转写为 ``[U+XXXX]`` / ``[U+XXXXXXXX]``。

    Helvetica/WinAnsi 无法直接呈现 CJK，因此 PDF 内容流只承载 ASCII。
    该转写是一一映射、可逆的（见 ascii_restore），不是省略、截断或占位：
    每个原始字符都能在转写串里找到一个确定片段。
    """
    out: list[str] = []
    for ch in _as_str(text):
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            out.append(ch)
        elif code <= 0xFFFF:
            out.append(f"[U+{code:04X}]")
        else:
            out.append(f"[U+{code:08X}]")
    return "".join(out)


def ascii_restore(text: str) -> str:
    """ascii_transliterate 的逆运算，供自测验证往返一致。"""
    return UNICODE_TAG_PATTERN.sub(lambda m: chr(int(m.group(1), 16)), _as_str(text))


def pdf_escape(text: str) -> str:
    """把单个字符串转成 PDF 文本串的安全内容。

    * ``\\`` ``(`` ``)`` 分别转义为 ``\\\\`` ``\\(`` ``\\)``；
    * 可打印 ASCII 原样保留；
    * 非 ASCII / 控制字符写成可逆的 unicode 标记；
    * 换行等控制字符不直接进入 Tj 串（由 wrap_for_pdf 分行处理）。
    """
    out: list[str] = []
    for ch in _as_str(text):
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "(":
            out.append("\\(")
        elif ch == ")":
            out.append("\\)")
        elif 0x20 <= code <= 0x7E:
            out.append(ch)
        elif code <= 0xFFFF:
            out.append(f"[U+{code:04X}]")
        else:
            out.append(f"[U+{code:08X}]")
    return "".join(out)


def wrap_for_pdf(text: str, width: int) -> list[str]:
    """按 PDF 安全字符数把一段逻辑文本折成多行。

    逐字符取 ``pdf_escape(ch)`` 作为不可再分的最小片段，累加到 width 为止，
    保证 ``\\(`` 或 ``[U+4E2D]`` 这类多字符片段不会在中间被切开。
    返回每行都可直接放进 ``(...) Tj``。
    """
    if width < 1:
        raise PDFBuildError(f"折行宽度必须为正整数，收到 {width}")
    tokens = [pdf_escape(ch) for ch in _as_str(text)]
    lines: list[str] = []
    current = ""
    for token in tokens:
        if current and len(current) + len(token) > width:
            lines.append(current)
            current = token
        else:
            current += token
    lines.append(current)
    return lines


# ---------------------------------------------------------------------------
# 4. 日期与"按月"时间线算法
# ---------------------------------------------------------------------------


def _make_date(year: int, month: int, day: int) -> date:
    """构造 date 并把非法日期统一转成 DateParseError。"""
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise DateParseError(f"非法日期 {year:04d}-{month:02d}-{day:02d}: {exc}") from exc


def parse_date(value: Any) -> date:
    """解析受支持的日期写法：ISO / 斜杠 / 中文 / 年月 / 年份 / ISO datetime。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = _as_str(value).strip()
    if not raw:
        raise DateParseError("空日期字段")
    match = ISO_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = SLASH_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = CN_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = ISO_MONTH_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), 1)
    match = YEAR_PATTERN.match(raw)
    if match:
        return _make_date(int(raw), 1, 1)
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        return _make_date(int(raw[0:4]), int(raw[5:7]), int(raw[8:10]))
    raise DateParseError(f"无法解析日期：{raw!r}")


def parse_month(value: Any) -> tuple[int, int]:
    """严格解析 ``YYYY-MM``，月份必须是 01..12 的两位数。"""
    match = MONTH_PATTERN.match(_as_str(value).strip())
    if not match:
        raise DateParseError(f"月份必须是严格 YYYY-MM，收到 {value!r}")
    return int(match.group(1)), int(match.group(2))


def month_index(year: int, month: int) -> int:
    """把年月映射为绝对月序号，便于用整数算术复算跨度。"""
    if not 1 <= month <= 12:
        raise DateParseError(f"月份越界：{month}")
    return year * 12 + month - 1


def month_index_of(value: Any) -> int:
    year, month = parse_month(value)
    return month_index(year, month)


def month_label(index: int) -> str:
    """month_index 的反函数，返回规范的 YYYY-MM 字符串。"""
    year, remainder = divmod(index, 12)
    return f"{year:04d}-{remainder + 1:02d}"


def months_between(earlier: Any, later: Any) -> int:
    """两个年月之间的绝对月差（later - earlier，可为负）。"""
    return month_index_of(later) - month_index_of(earlier)


def expand_month_range(start: Any, end: Any) -> list[str]:
    """展开 [start, end] 之间（含端点）的连续年月标签。"""
    first, last = month_index_of(start), month_index_of(end)
    if last < first:
        raise DateParseError(f"区间终点 {end!r} 早于起点 {start!r}")
    return [month_label(i) for i in range(first, last + 1)]


def analyze_timeline(entries: Sequence[TimelineEntry]) -> TimelineResult:
    """把时间线条目复算成跨度、连续性、缺口、重复与顺序的结构化结果。

    真实计算：逐条把 YYYY-MM 转成绝对月序号；以最小/最大序号构造期望的
    连续区间；缺口 = 期望区间内未登记的月份；重复 = 序号出现多次；
    ordered = 输入顺序是否与按序号升序一致。
    """
    months: list[str] = []
    indices: list[tuple[str, int]] = []
    invalid: list[str] = []
    for entry in entries:
        months.append(entry.month)
        try:
            indices.append((entry.month, month_index_of(entry.month)))
        except DateParseError:
            invalid.append(entry.month)
    result = TimelineResult(months=list(months), invalid_months=list(invalid))
    result.month_count = len(entries)
    if not indices:
        return result
    ordered_pairs = sorted(indices, key=lambda pair: pair[1])
    result.sorted_months = [label for label, _ in ordered_pairs]
    result.first_month = month_label(ordered_pairs[0][1])
    result.last_month = month_label(ordered_pairs[-1][1])
    first_index, last_index = ordered_pairs[0][1], ordered_pairs[-1][1]
    result.span_months = last_index - first_index
    result.expected_month_count = last_index - first_index + 1
    seen: dict[int, str] = {}
    duplicates: list[str] = []
    for label, index in indices:
        if index in seen:
            duplicates.append(label)
        else:
            seen[index] = label
    result.duplicates = duplicates
    present = set(seen)
    result.gaps = [month_label(i) for i in range(first_index, last_index + 1)
                   if i not in present]
    result.ordered = months == result.sorted_months
    result.contiguous = (not result.gaps and not result.duplicates
                         and not invalid
                         and result.month_count == result.expected_month_count)
    return result


def timeline_span_months(entries: Sequence[TimelineEntry]) -> int:
    """便捷入口：时间线首尾的绝对月差。"""
    return analyze_timeline(entries).span_months


# ---------------------------------------------------------------------------
# 5. 五要素 schema 校验（真实逐字段核验，不生成内容）
# ---------------------------------------------------------------------------


def _unique_id_issues(rows: Sequence[Any], field_name: str,
                      label: str) -> list[SchemaIssue]:
    """检查一组记录是否 id 非空、格式合法且互不重复。"""
    issues: list[SchemaIssue] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        ident = getattr(row, "id", "")
        path = f"{field_name}[{index}].id"
        if not ident.strip():
            issues.append(SchemaIssue(path, f"{label} 编号为空", "error"))
            continue
        if not ID_PATTERN.match(ident):
            issues.append(SchemaIssue(path, f"{label} 编号格式不合规：{ident!r}", "error"))
        if ident in seen:
            issues.append(SchemaIssue(path, f"{label} 编号重复：{ident}", "error"))
        seen.add(ident)
    return issues


def validate_five_elements(proposal: Proposal,
                           *, min_statement_chars: int = MIN_STATEMENT_CHARS,
                           min_timeline_months: int = MIN_TIMELINE_MONTHS) -> list[SchemaIssue]:
    """逐要素校验：字段存在性、类型、非空、最小长度、id 唯一、年月可解析。"""
    issues: list[SchemaIssue] = []
    problem = proposal.problem
    if not isinstance(problem, dict) or not problem:
        issues.append(SchemaIssue("problem", "问题要素缺失或不是对象", "error"))
    else:
        for key in PROBLEM_REQUIRED_KEYS:
            value = _as_str(problem.get(key, "")).strip()
            if len(value) < min_statement_chars:
                issues.append(SchemaIssue(
                    f"problem.{key}",
                    f"问题字段 {key} 内容过短或缺失（需 ≥ {min_statement_chars} 字）",
                    "error"))
        keywords = problem.get("keywords", [])
        if not isinstance(keywords, (list, tuple, str)):
            issues.append(SchemaIssue("problem.keywords", "关键词须为数组或字符串", "error"))

    if len(proposal.hypotheses) < MIN_HYPOTHESES:
        issues.append(SchemaIssue("hypotheses", "假设要素至少需要一条", "error"))
    issues.extend(_unique_id_issues(proposal.hypotheses, "hypotheses", "假设"))
    for index, item in enumerate(proposal.hypotheses):
        if len(item.statement.strip()) < min_statement_chars:
            issues.append(SchemaIssue(
                f"hypotheses[{index}].statement", "假设陈述过短或缺失", "error"))
        if not isinstance(item.testable, bool):
            issues.append(SchemaIssue(
                f"hypotheses[{index}].testable", "testable 必须是布尔值", "error"))

    if len(proposal.methods) < MIN_METHODS:
        issues.append(SchemaIssue("methods", "方法要素至少需要一条", "error"))
    issues.extend(_unique_id_issues(proposal.methods, "methods", "方法"))
    for index, item in enumerate(proposal.methods):
        if len(item.procedure.strip()) < min_statement_chars:
            issues.append(SchemaIssue(
                f"methods[{index}].procedure", "方法步骤描述过短或缺失", "error"))

    if len(proposal.gaps) < MIN_GAPS:
        issues.append(SchemaIssue("gaps", "研究空白至少需要一条", "error"))
    issues.extend(_unique_id_issues(proposal.gaps, "gaps", "空白"))
    for index, item in enumerate(proposal.gaps):
        if not item.description.strip():
            issues.append(SchemaIssue(
                f"gaps[{index}].description", "空白描述为空", "error"))

    if len(proposal.contributions) < MIN_CONTRIBUTIONS:
        issues.append(SchemaIssue("contributions", "贡献声明至少需要一条", "error"))
    issues.extend(_unique_id_issues(proposal.contributions, "contributions", "贡献"))
    for index, item in enumerate(proposal.contributions):
        if len(item.statement.strip()) < min_statement_chars:
            issues.append(SchemaIssue(
                f"contributions[{index}].statement", "贡献声明过短或缺失", "error"))
        if not item.gap_id.strip():
            issues.append(SchemaIssue(
                f"contributions[{index}].gap_id", "贡献声明未绑定空白编号", "error"))

    if len(proposal.timeline) < max(MIN_TIMELINE_MONTHS, min_timeline_months):
        issues.append(SchemaIssue(
            "timeline", f"时间线至少需要 {min_timeline_months} 个月条目", "error"))
    for index, item in enumerate(proposal.timeline):
        try:
            parse_month(item.month)
        except DateParseError as exc:
            issues.append(SchemaIssue(
                f"timeline[{index}].month", f"月份不可解析：{exc}", "error"))
        if not item.task.strip():
            issues.append(SchemaIssue(
                f"timeline[{index}].task", "时间线任务为空", "error"))
    return issues


def validate_link_references(proposal: Proposal) -> list[SchemaIssue]:
    """交叉引用完整性：假设↔方法、贡献→空白的 id 必须真实存在。"""
    issues: list[SchemaIssue] = []
    hypothesis_ids = set(proposal.hypothesis_ids)
    method_ids = set(proposal.method_ids)
    gap_ids = set(proposal.gap_ids)
    for index, item in enumerate(proposal.hypotheses):
        for ref in item.linked_methods:
            if ref not in method_ids:
                issues.append(SchemaIssue(
                    f"hypotheses[{index}].linked_methods",
                    f"引用了不存在的方法编号 {ref!r}", "error"))
    for index, item in enumerate(proposal.methods):
        for ref in item.linked_hypotheses:
            if ref not in hypothesis_ids:
                issues.append(SchemaIssue(
                    f"methods[{index}].linked_hypotheses",
                    f"引用了不存在的假设编号 {ref!r}", "error"))
    for index, item in enumerate(proposal.contributions):
        if item.gap_id and item.gap_id not in gap_ids:
            issues.append(SchemaIssue(
                f"contributions[{index}].gap_id",
                f"引用了不存在的空白编号 {item.gap_id!r}", "error"))
    return issues


def collect_all_issues(proposal: Proposal,
                       *, min_statement_chars: int = MIN_STATEMENT_CHARS,
                       min_timeline_months: int = MIN_TIMELINE_MONTHS) -> list[SchemaIssue]:
    """汇总五要素校验与引用校验，保持稳定的顺序便于复算。"""
    return (validate_five_elements(
        proposal, min_statement_chars=min_statement_chars,
        min_timeline_months=min_timeline_months)
        + validate_link_references(proposal))


def has_blocking_errors(issues: Sequence[SchemaIssue]) -> bool:
    """是否存在 error 级问题；warning 不阻断产出。"""
    return any(issue.severity == "error" for issue in issues)


# ---------------------------------------------------------------------------
# 6. 贡献声明 ↔ 研究空白映射与覆盖率
# ---------------------------------------------------------------------------


def gap_similarity_scores(proposal: Proposal,
                          gap_map: "GapMapResult") -> dict[str, float]:
    """对每条映射用 token_jaccard 复算贡献文本与空白描述的词面相似度。

    相似度只是可复算的辅助量，不用于判定"科学上是否对应"，也不写结论；
    一一对应的判定完全由编号绑定关系决定。
    """
    descriptions = {g.id: g.description for g in proposal.gaps}
    statements = {c.id: c.statement for c in proposal.contributions}
    scores: dict[str, float] = {}
    for row in gap_map.rows:
        cid = _as_str(row.get("contribution_id"))
        gid = _as_str(row.get("gap_id"))
        scores[cid] = round(token_jaccard(statements.get(cid, ""),
                                          descriptions.get(gid, "")), 6)
    return scores


def build_gap_map(proposal: Proposal) -> GapMapResult:
    """建立贡献→空白映射，复算一一对应、孤儿、未知引用、重复绑定与覆盖率。"""
    gap_ids = proposal.gap_ids
    gap_set = set(gap_ids)
    descriptions = {g.id: g.description for g in proposal.gaps}
    mapped: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    orphan_contributions: list[str] = []
    uncovered_gaps: list[str] = []
    unknown_gap_refs: list[dict[str, str]] = []
    duplicate_bindings: list[dict[str, str]] = []
    for contribution in proposal.contributions:
        gap_id = contribution.gap_id.strip()
        if not gap_id:
            orphan_contributions.append(contribution.id)
            rows.append({
                "contribution_id": contribution.id,
                "gap_id": "",
                "mapping_status": "orphan_contribution",
                "statement": contribution.statement,
                "evidence": contribution.evidence,
            })
            continue
        if gap_id not in gap_set:
            unknown_gap_refs.append({"contribution_id": contribution.id,
                                     "gap_id": gap_id})
            rows.append({
                "contribution_id": contribution.id,
                "gap_id": gap_id,
                "mapping_status": "unknown_gap_ref",
                "statement": contribution.statement,
                "evidence": contribution.evidence,
            })
            continue
        status = "mapped"
        if gap_id in mapped:
            status = "duplicate_binding"
            duplicate_bindings.append({"contribution_id": contribution.id,
                                       "gap_id": gap_id,
                                       "first_contribution_id": mapped[gap_id]})
        else:
            mapped[gap_id] = contribution.id
        rows.append({
            "contribution_id": contribution.id,
            "gap_id": gap_id,
            "gap_description": descriptions.get(gap_id, ""),
            "mapping_status": status,
            "statement": contribution.statement,
            "evidence": contribution.evidence,
        })
    uncovered_gaps = [gid for gid in gap_ids if gid not in mapped]
    coverage = len(mapped) / len(gap_ids) if gap_ids else 0.0
    one_to_one = (not orphan_contributions and not unknown_gap_refs
                  and not duplicate_bindings and not uncovered_gaps
                  and len(mapped) == len(gap_ids) == len(proposal.contributions))
    return GapMapResult(
        rows=rows,
        mapped=mapped,
        orphan_contributions=orphan_contributions,
        uncovered_gaps=uncovered_gaps,
        unknown_gap_refs=unknown_gap_refs,
        duplicate_bindings=duplicate_bindings,
        coverage=coverage,
        one_to_one=one_to_one,
        gap_count=len(gap_ids),
        contribution_count=len(proposal.contributions),
    )


def gap_coverage(proposal: Proposal) -> float:
    """便捷入口：被贡献覆盖的空白比例。"""
    return build_gap_map(proposal).coverage


def detect_orphan_contributions(proposal: Proposal) -> list[str]:
    """未绑定空白编号的贡献声明 id 列表。"""
    return build_gap_map(proposal).orphan_contributions


def detect_uncovered_gaps(proposal: Proposal) -> list[str]:
    """没有任何贡献声明覆盖的空白 id 列表。"""
    return build_gap_map(proposal).uncovered_gaps


def one_to_one_check(gap_map: GapMapResult) -> dict[str, Any]:
    """把一一对应拆成可逐项复核的布尔分量，便于验收断言取证。"""
    return {
        "no_orphan_contributions": not gap_map.orphan_contributions,
        "no_unknown_gap_refs": not gap_map.unknown_gap_refs,
        "no_duplicate_bindings": not gap_map.duplicate_bindings,
        "no_uncovered_gaps": not gap_map.uncovered_gaps,
        "counts_equal": gap_map.gap_count == gap_map.contribution_count == len(gap_map.mapped),
        "coverage_is_full": abs(gap_map.coverage - 1.0) < 1e-12,
        "one_to_one": gap_map.one_to_one,
    }


# ---------------------------------------------------------------------------
# 7. 纯标准库 PDF 1.4 写入器（Catalog/Pages/Page/Contents/Font + xref）
# ---------------------------------------------------------------------------


def build_content_stream(lines: Sequence[str], *, font_size: int,
                         leading: int, margin: int) -> bytes:
    """把一页的 PDF 安全行装配成内容流字节。

    结构：``BT`` 起文本，``/F1 <size> Tf`` 选 Helvetica，``<leading> TL``
    设行距，``<margin> <top> Td`` 定位起点，每行 ``(...) Tj`` 后用 ``T*``
    换行，``ET`` 收尾。所有 ``(``/``)``/``\\`` 已由 wrap_for_pdf 转义。
    """
    if font_size < 1 or leading < 1:
        raise PDFBuildError("字号与行距必须为正整数")
    top = PDF_PAGE_HEIGHT - margin
    parts: list[str] = [
        "BT",
        f"{PDF_FONT_RESOURCE.decode('ascii')} {font_size} Tf",
        f"{leading} TL",
        f"{margin} {top} Td",
    ]
    count = len(lines)
    for index, line in enumerate(lines):
        parts.append(f"({line}) Tj")
        if index < count - 1:
            parts.append("T*")
    parts.append("ET")
    return "\n".join(parts).encode("ascii")


def paginate_lines(lines: Sequence[str], per_page: int) -> list[list[str]]:
    """按每页行数切分物理行；空输入返回单页空列表。"""
    if per_page < 1:
        raise PDFBuildError(f"每页行数必须为正整数，收到 {per_page}")
    source = list(lines)
    if not source:
        return [[]]
    return [source[i:i + per_page] for i in range(0, len(source), per_page)]


def assemble_pdf(bodies: Mapping[int, bytes], total_objects: int,
                 *, root_id: int, info_id: int, title: str,
                 author: str, page_count: int) -> PDFDocument:
    """把各对象体装配成完整 PDF 字节，并计算真实字节偏移 xref 表。

    字节布局：
        %PDF-1.4
        % 注释行
        1 0 obj ... endobj
        ...
        xref
        0 <N+1>
        0000000000 65535 f
        <10位偏移> 00000 n
        ...
        trailer << /Size N+1 /Root 1 0 R /Info M 0 R >>
        startxref
        <xref 起始偏移>
        %%EOF
    每个对象的偏移在写入前用 ``len(buf)`` 精确记录，保证 xref 与字节一致。
    """
    if total_objects < 4:
        raise PDFBuildError(f"对象数不足：{total_objects}")
    if any(oid not in bodies for oid in range(1, total_objects + 1)):
        raise PDFBuildError("对象体字典缺号")
    buf = bytearray()
    buf += PDF_HEADER
    buf += PDF_COMMENT
    offsets: dict[int, int] = {}
    for oid in range(1, total_objects + 1):
        offsets[oid] = len(buf)
        buf += f"{oid} 0 obj\n".encode("ascii")
        buf += bodies[oid]
        buf += b"\nendobj\n"
    xref_offset = len(buf)
    buf += f"xref\n0 {total_objects + 1}\n".encode("ascii")
    buf += b"0000000000 65535 f \n"
    for oid in range(1, total_objects + 1):
        buf += f"{offsets[oid]:010d} 00000 n \n".encode("ascii")
    buf += b"trailer\n"
    trailer = f"<< /Size {total_objects + 1} /Root {root_id} 0 R"
    if info_id:
        trailer += f" /Info {info_id} 0 R"
    trailer += " >>\n"
    buf += trailer.encode("ascii")
    buf += b"startxref\n"
    buf += f"{xref_offset}\n".encode("ascii")
    buf += b"%%EOF\n"
    return PDFDocument(
        payload=bytes(buf),
        object_offsets=offsets,
        xref_offset=xref_offset,
        object_count=total_objects,
        size=total_objects + 1,
        root_id=root_id,
        info_id=info_id,
        page_count=page_count,
        title=title,
        author=author,
    )


def build_pdf_document(logical_lines: Sequence[str], *, title: str,
                       author: str,
                       line_width: int = PDF_LINE_WIDTH,
                       lines_per_page: int = PDF_LINES_PER_PAGE,
                       font_size: int = PDF_FONT_SIZE,
                       leading: int = PDF_LEADING,
                       margin: int = PDF_MARGIN) -> PDFDocument:
    """从报告逻辑行生成完整合法 PDF 1.4 文档。

    真实步骤：逐逻辑行转写与折行 → 按页切分 → 分配对象号 → 构造
    Catalog/Pages/Font/Page/Contents/Info 对象体 → assemble_pdf 装配字节。
    """
    if not logical_lines:
        raise PDFBuildError("报告逻辑行为空，拒绝生成空壳 PDF")
    physical: list[str] = []
    for logical in logical_lines:
        physical.extend(wrap_for_pdf(logical, line_width))
    pages = paginate_lines(physical, lines_per_page)
    page_count = len(pages)
    catalog_id, pages_id, font_id = 1, 2, 3
    page_ids = [4 + i for i in range(page_count)]
    content_ids = [4 + page_count + i for i in range(page_count)]
    info_id = 4 + 2 * page_count
    total_objects = 4 + 2 * page_count

    bodies: dict[int, bytes] = {}
    bodies[catalog_id] = PDF_CATALOG_BODY
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    bodies[pages_id] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>"
    ).encode("ascii")
    bodies[font_id] = PDF_FONT_BODY
    for index, page_id in enumerate(page_ids):
        content_id = content_ids[index]
        bodies[page_id] = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PDF_PAGE_WIDTH} {PDF_PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        stream = build_content_stream(pages[index], font_size=font_size,
                                      leading=leading, margin=margin)
        bodies[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream + b"\nendstream"
        )
    safe_title = pdf_escape(title)
    safe_author = pdf_escape(author)
    bodies[info_id] = (
        f"<< /Title ({safe_title}) /Author ({safe_author}) "
        f"/Producer (PureStdlibPDFWriter-1.4) /Creator (Step009) >>"
    ).encode("ascii")
    return assemble_pdf(bodies, total_objects, root_id=catalog_id,
                        info_id=info_id, title=title, author=author,
                        page_count=page_count)


def pdf_object_offsets(payload: bytes) -> dict[int, int]:
    """从 PDF 字节里解析 xref 表，返回 {对象号: 字节偏移}。"""
    offsets: dict[int, int] = {}
    match = STARTXREF_LINE.search(payload)
    if not match:
        return offsets
    start = int(match.group(1))
    if start >= len(payload) or payload[start:start + 4] != b"xref":
        return offsets
    segment = payload[start:].split(b"\n")
    if len(segment) < 3 or segment[0].strip() != b"xref":
        return offsets
    head = segment[1].split()
    if len(head) != 2:
        return offsets
    first, count = int(head[0]), int(head[1])
    for index in range(count):
        position = 2 + index
        if position >= len(segment):
            break
        parts = segment[position].split()
        if len(parts) >= 3 and parts[2] == b"n":
            offsets[first + index] = int(parts[0])
    return offsets


def validate_pdf_bytes(payload: bytes) -> dict[str, Any]:
    """字节级校验 PDF 合法性：头、xref、trailer、startxref、偏移、Size、EOF。

    断言是真实可失败的：若任一对象偏移写错，``all_offsets_match`` 为 False；
    若 startxref 指错位置，``xref_offset_matches`` 为 False。自测里有负例。
    """
    result: dict[str, Any] = {
        "header_ok": payload.startswith(PDF_HEADER.rstrip(b"\n")),
        "comment_line_ok": PDF_COMMENT in payload,
        "eof_ok": payload.rstrip(b"\r\n \t").endswith(b"%%EOF"),
        "xref_keyword_present": b"\nxref\n" in payload,
        "trailer_present": b"trailer\n" in payload,
        "startxref_present": b"startxref\n" in payload,
        "root_present": bool(ROOT_PATTERN.search(payload)),
        "size_present": bool(SIZE_PATTERN.search(payload)),
        "catalog_present": b"/Type /Catalog" in payload,
        "pages_present": b"/Type /Pages" in payload,
        "page_present": b"/Type /Page" in payload and b"/Type /Pages" in payload,
        "font_present": b"/BaseFont /Helvetica" in payload,
        "stream_present": b"stream\n" in payload and b"endstream" in payload,
        "startxref_value": -1,
        "xref_offset_matches": False,
        "object_offsets": {},
        "declared_size": -1,
        "trailer_size": -1,
        "size_matches": False,
        "all_offsets_match": False,
        "ascii_decodable": False,
    }
    try:
        payload.decode("ascii")
        result["ascii_decodable"] = True
    except UnicodeDecodeError:
        result["ascii_decodable"] = False
    match = STARTXREF_LINE.search(payload)
    if match:
        value = int(match.group(1))
        result["startxref_value"] = value
        result["xref_offset_matches"] = (
            0 <= value < len(payload) and payload[value:value + 4] == b"xref")
    offsets = pdf_object_offsets(payload)
    result["object_offsets"] = {str(k): v for k, v in sorted(offsets.items())}
    if result["xref_offset_matches"]:
        segment = payload[result["startxref_value"]:].split(b"\n")
        head = segment[1].split() if len(segment) >= 2 else []
        if len(head) == 2:
            result["declared_size"] = int(head[1])
        if offsets:
            all_match = True
            for oid, offset in offsets.items():
                marker = f"{oid} 0 obj".encode("ascii")
                if not (0 <= offset < len(payload)
                        and payload[offset:offset + len(marker)] == marker):
                    all_match = False
                    break
            result["all_offsets_match"] = all_match
            result["size_matches"] = (result["declared_size"] == max(offsets) + 1)
    size_match = SIZE_PATTERN.search(payload)
    if size_match:
        result["trailer_size"] = int(size_match.group(1))
        result["size_matches"] = (result["size_matches"]
                                  and result["trailer_size"] == result["declared_size"])
    required = (
        "header_ok", "comment_line_ok", "eof_ok", "xref_keyword_present",
        "trailer_present", "startxref_present", "root_present", "size_present",
        "catalog_present", "pages_present", "page_present", "font_present",
        "stream_present", "xref_offset_matches", "all_offsets_match",
        "size_matches", "ascii_decodable",
    )
    result["all_ok"] = all(bool(result[key]) for key in required)
    return result


def pdf_layout_record(document: PDFDocument,
                      validation: Mapping[str, Any]) -> dict[str, Any]:
    """生成可供人工/程序复核的 PDF 布局记录（不含大段 base64 正文）。"""
    return {
        "byte_length": document.byte_length,
        "page_count": document.page_count,
        "object_count": document.object_count,
        "size": document.size,
        "root_id": document.root_id,
        "info_id": document.info_id,
        "xref_offset": document.xref_offset,
        "object_offsets": {str(k): v for k, v in sorted(document.object_offsets.items())},
        "title": document.title,
        "author": document.author,
        "validation": dict(validation),
        "statement": (
            "PDF 由纯标准库装配；非 ASCII 正文以可逆 [U+XXXX] 转写进内容流，"
            "完整中文全文见同名 .md；xref 偏移由写入前字节长度精确计算。"
        ),
    }


# ---------------------------------------------------------------------------
# 8. 报告逻辑行与多格式渲染（PDF 正文 / md 全文 / JSON / CSV）
# ---------------------------------------------------------------------------


def page_lines_from_proposal(proposal: Proposal, gap_map: GapMapResult,
                             timeline_result: TimelineResult,
                             issues: Sequence[SchemaIssue]) -> list[str]:
    """把五要素、时间线、映射、校验记录转成 PDF 的逻辑行序列。

    这些行含中文，随后由 wrap_for_pdf 做 ASCII 转写与折行；PDF 因此承载
    报告本体的可复算转写，而完整中文全文在同名 .md 中。
    """
    lines: list[str] = []
    lines.append(f"[009] {proposal.project_title}")
    lines.append(f"Version {proposal.version} | Draft {proposal.draft_date}")
    lines.append(f"Data origin: {proposal.data_origin}")
    lines.append(f"Notice: {proposal.notice}")
    lines.append(f"Source: {INPUT_NAME}.json (researcher-entered five elements)")
    lines.append("")
    lines.append("1. PROBLEM / 问题陈述")
    problem = proposal.problem
    for key, label in (("statement", "陈述"), ("background", "背景"), ("scope", "范围")):
        lines.append(f"  ({label}) {_as_str(problem.get(key, ''))}")
    keywords = problem.get("keywords", [])
    lines.append(f"  keywords: {', '.join(_as_str_list(keywords))}")
    lines.append("")
    lines.append("2. HYPOTHESES / 研究假设")
    for hypothesis in proposal.hypotheses:
        flag = "testable" if hypothesis.testable else "not-testable"
        lines.append(f"  {hypothesis.id} [{flag}] {hypothesis.statement}")
        lines.append(f"      rationale: {hypothesis.rationale}")
        lines.append(f"      linked methods: {', '.join(hypothesis.linked_methods)}")
    lines.append("")
    lines.append("3. METHODS / 研究方法")
    for method in proposal.methods:
        lines.append(f"  {method.id} {method.name}")
        lines.append(f"      procedure: {method.procedure}")
        lines.append(f"      data source: {method.data_source}")
        lines.append(f"      linked hypotheses: {', '.join(method.linked_hypotheses)}")
    lines.append("")
    lines.append("4. GAPS / 研究空白")
    for gap in proposal.gaps:
        lines.append(f"  {gap.id}: {gap.description}")
        lines.append(f"      source: {gap.source}")
    lines.append("")
    lines.append("5. CONTRIBUTIONS / 贡献声明")
    for contribution in proposal.contributions:
        lines.append(f"  {contribution.id} -> {contribution.gap_id}: {contribution.statement}")
        lines.append(f"      evidence: {contribution.evidence}")
    lines.append("")
    lines.append("6. TIMELINE / 时间线(按月分解)")
    for entry in proposal.timeline:
        lines.append(f"  {entry.month} | {entry.task} | {entry.milestone} | {entry.deliverable}")
    lines.append(f"  span_months={timeline_result.span_months} "
                 f"month_count={timeline_result.month_count} "
                 f"contiguous={timeline_result.contiguous}")
    lines.append("")
    lines.append("7. CONTRIBUTION-GAP MAP / 贡献与空白对应")
    for row in gap_map.rows:
        lines.append(f"  {_as_str(row.get('contribution_id'))} -> "
                     f"{_as_str(row.get('gap_id'))} "
                     f"[{_as_str(row.get('mapping_status'))}]")
    lines.append(f"  coverage={gap_map.coverage:.6f} one_to_one={gap_map.one_to_one}")
    lines.append("")
    lines.append("8. SCHEMA VALIDATION / 结构校验")
    if issues:
        for issue in issues:
            lines.append(f"  [{issue.severity}] {issue.path}: {issue.message}")
    else:
        lines.append("  no schema issues recorded")
    lines.append("")
    lines.append("End of proposal v1 (ASCII-transliterated body; full text in .md)")
    return lines


def render_timeline_rows(proposal: Proposal,
                         timeline_result: TimelineResult) -> list[dict[str, Any]]:
    """时间线按月分解的 CSV 明细，含绝对月序号与是否命中缺口。"""
    gap_set = set(timeline_result.gaps)
    rows: list[dict[str, Any]] = []
    for position, entry in enumerate(proposal.timeline, 1):
        try:
            index = month_index_of(entry.month)
        except DateParseError:
            index = -1
        rows.append({
            "position": position,
            "month": entry.month,
            "absolute_month_index": index,
            "task": entry.task,
            "milestone": entry.milestone,
            "deliverable": entry.deliverable,
            "is_missing_neighbor": entry.month in gap_set,
            "is_ordered": timeline_result.ordered,
        })
    return rows


def render_gap_map_rows(proposal: Proposal,
                        gap_map: GapMapResult) -> list[dict[str, Any]]:
    """贡献-空白映射的 CSV 明细，含词面相似度与映射状态。"""
    scores = gap_similarity_scores(proposal, gap_map)
    rows: list[dict[str, Any]] = []
    for row in gap_map.rows:
        cid = _as_str(row.get("contribution_id"))
        rows.append({
            "contribution_id": cid,
            "gap_id": _as_str(row.get("gap_id")),
            "gap_description": _as_str(row.get("gap_description")),
            "contribution_statement": _as_str(row.get("statement")),
            "evidence": _as_str(row.get("evidence")),
            "mapping_status": _as_str(row.get("mapping_status")),
            "token_similarity": scores.get(cid, 0.0),
        })
    return rows


def render_structure_json(proposal: Proposal, gap_map: GapMapResult,
                          timeline_result: TimelineResult,
                          issues: Sequence[SchemaIssue],
                          config: Mapping[str, Any]) -> dict[str, Any]:
    """结构化全文：五要素 + 映射 + 时间线 + 校验 + 配置 + 规格溯源。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "spec_artifact": spec_of(STEP_NUM).artifact_rel,
        "generated_at": io.utc_now_iso(),
        "config": dict(config),
        "proposal": proposal.to_dict(),
        "gap_map": gap_map.to_dict(),
        "gap_similarity": gap_similarity_scores(proposal, gap_map),
        "timeline_analysis": timeline_result.to_dict(),
        "schema_issues": [issue.to_dict() for issue in issues],
        "one_to_one_check": one_to_one_check(gap_map),
    }


def render_verification_payload(proposal: Proposal, gap_map: GapMapResult,
                                timeline_result: TimelineResult,
                                issues: Sequence[SchemaIssue],
                                validation: Mapping[str, Any],
                                config: Mapping[str, Any]) -> dict[str, Any]:
    """如实的核验记录：层级、来源、缺口、PDF 校验，不夸大任何结论。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "data_origin": proposal.data_origin,
        "notice": proposal.notice,
        "config": dict(config),
        "five_elements": list(FIVE_ELEMENTS),
        "element_counts": {
            "problem": 1 if proposal.problem else 0,
            "hypotheses": len(proposal.hypotheses),
            "methods": len(proposal.methods),
            "contributions": len(proposal.contributions),
            "timeline": len(proposal.timeline),
        },
        "schema_issues": [issue.to_dict() for issue in issues],
        "blocking_errors": sum(1 for i in issues if i.severity == "error"),
        "timeline": timeline_result.to_dict(),
        "gap_map": {
            "coverage": round(gap_map.coverage, 6),
            "one_to_one": gap_map.one_to_one,
            "uncovered_gaps": gap_map.uncovered_gaps,
            "orphan_contributions": gap_map.orphan_contributions,
            "unknown_gap_refs": gap_map.unknown_gap_refs,
            "duplicate_bindings": gap_map.duplicate_bindings,
        },
        "pdf_validation": dict(validation),
        "verification_level": "local_structural_only",
        "statement": (
            "本步只做字段、映射、时间线与 PDF 字节结构的本地校验；"
            "不联网核实文献，不代替研究者撰写结论，不代替导师审批。"
        ),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测的落盘记录。"""
    return {
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def render_markdown(proposal: Proposal, gap_map: GapMapResult,
                    timeline_result: TimelineResult,
                    issues: Sequence[SchemaIssue],
                    checks: Sequence[Check],
                    config: Mapping[str, Any],
                    validation: Mapping[str, Any]) -> str:
    """完整中文全文 .md：五要素逐章、时间线按月表、贡献-gap 表、验收断言。"""
    lines: list[str] = []
    lines.append("# 009 开题报告初稿（v1）")
    lines.append("")
    lines.append(f"- 项目：{proposal.project_title or '（未提供）'}")
    lines.append(f"- 版本：{proposal.version or '（未提供）'}")
    lines.append(f"- 起草日期：{proposal.draft_date or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{proposal.data_origin}")
    lines.append(f"- 数据声明：{proposal.notice}")
    lines.append(f"- 规格验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append(f"- 主产物：{ARTIFACT_MAIN}（合法 PDF 1.4）；本文件为中文全文")
    lines.append("")
    lines.append("> 五要素正文全部来自输入材料，程序只做 schema 校验、时间线复算、"
                 "贡献映射、版式渲染与验收，不代写研究内容。PDF 内容流中的中文以"
                 "可逆的 `[U+XXXX]` ASCII 转写呈现，完整中文全文即本文件。")
    lines.append("")
    lines.append("## 1. 问题陈述")
    lines.append("")
    problem = proposal.problem
    label_map = {"statement": "核心问题", "background": "背景", "scope": "范围界定"}
    lines.append(io.markdown_table(
        ["字段", "内容"],
        [[label_map.get(key, key), _as_str(problem.get(key, ""))]
         for key in PROBLEM_REQUIRED_KEYS],
    ))
    keywords = _as_str_list(problem.get("keywords", []))
    lines.append(f"**关键词**：{', '.join(keywords) if keywords else '（未提供）'}")
    lines.append("")
    lines.append("## 2. 研究假设")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "假设陈述", "依据", "可检验", "关联方法"],
        [[h.id, h.statement, h.rationale, "是" if h.testable else "否",
          ", ".join(h.linked_methods)] for h in proposal.hypotheses],
    ))
    lines.append("")
    lines.append("## 3. 研究方法")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "名称", "步骤", "数据来源", "关联假设"],
        [[m.id, m.name, m.procedure, m.data_source,
          ", ".join(m.linked_hypotheses)] for m in proposal.methods],
    ))
    lines.append("")
    lines.append("## 4. 研究空白")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "描述", "来源"],
        [[g.id, g.description, g.source] for g in proposal.gaps],
    ))
    lines.append("")
    lines.append("## 5. 贡献声明")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "贡献声明", "对应空白", "佐证"],
        [[c.id, c.statement, c.gap_id, c.evidence] for c in proposal.contributions],
    ))
    lines.append("")
    lines.append("## 6. 时间线（按月分解）")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "年月", "任务", "里程碑", "交付物"],
        [[index, t.month, t.task, t.milestone, t.deliverable]
         for index, t in enumerate(proposal.timeline, 1)],
    ))
    lines.append(f"- 首月：{timeline_result.first_month or '（无）'}；"
                 f"末月：{timeline_result.last_month or '（无）'}")
    lines.append(f"- 跨度（绝对月差）：{timeline_result.span_months}；"
                 f"登记月数：{timeline_result.month_count}；"
                 f"期望连续月数：{timeline_result.expected_month_count}")
    lines.append(f"- 是否连续无缺口：{'是' if timeline_result.contiguous else '否'}；"
                 f"缺口月份：{', '.join(timeline_result.gaps) or '（无）'}")
    lines.append(f"- 重复登记：{', '.join(timeline_result.duplicates) or '（无）'}；"
                 f"输入是否有序：{'是' if timeline_result.ordered else '否'}")
    lines.append("")
    lines.append("## 7. 贡献声明与 gap 一一对应")
    lines.append("")
    lines.append(io.markdown_table(
        ["贡献编号", "空白编号", "映射状态", "词面相似度"],
        [[_as_str(r.get("contribution_id")), _as_str(r.get("gap_id")),
          _as_str(r.get("mapping_status")),
          f"{gap_similarity_scores(proposal, gap_map).get(_as_str(r.get('contribution_id')), 0.0):.4f}"]
         for r in gap_map.rows],
    ))
    check = one_to_one_check(gap_map)
    lines.append(f"- 覆盖率：{gap_map.coverage:.6f}；一一对应："
                 f"{'是' if gap_map.one_to_one else '否'}")
    lines.append(f"- 无孤儿贡献：{'是' if check['no_orphan_contributions'] else '否'}；"
                 f"无未覆盖空白：{'是' if check['no_uncovered_gaps'] else '否'}；"
                 f"无重复绑定：{'是' if check['no_duplicate_bindings'] else '否'}")
    lines.append("")
    lines.append("## 8. Schema 校验结果")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无校验问题。")
    lines.append("")
    lines.append("## 9. PDF 字节级校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验项", "结果"],
        [[key, "通过" if bool(value) else "未通过"]
         for key, value in sorted(validation.items())
         if isinstance(value, bool)],
    ))
    lines.append("")
    lines.append("## 10. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 11. 口径说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用 `selftest_inputs/` 中标注 SYNTHETIC 的材料，"
                 "其产物仅验证代码路径可执行，不是科研结论。")
    lines.append("- 真实（real）模式要求 `inputs/` 中由研究者录入的五要素材料；"
                 "缺输入时步骤被阻塞，程序不生成任何替代内容。")
    lines.append("- PDF 使用 Helvetica 标准字体；中文以可逆 ASCII 转写呈现，"
                 "中文全文以本 `.md` 为准，不以格式合法冒充内容已核实。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可由 config.json 覆盖的方法学参数，全部给出确定性默认值。"""
    return {
        "min_statement_chars": int(ctx.config_value(
            "min_statement_chars", MIN_STATEMENT_CHARS)),
        "min_timeline_months": int(ctx.config_value(
            "min_timeline_months", MIN_TIMELINE_MONTHS)),
        "pdf_line_width": int(ctx.config_value(
            "pdf_line_width", PDF_LINE_WIDTH)),
        "pdf_lines_per_page": int(ctx.config_value(
            "pdf_lines_per_page", PDF_LINES_PER_PAGE)),
        "pdf_font_size": int(ctx.config_value(
            "pdf_font_size", PDF_FONT_SIZE)),
        "reference_date": _as_str(ctx.config_value("reference_date", "")),
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    raw = _as_str(config.get("reference_date", "")).strip()
    return parse_date(raw) if raw else date.today()


def load_proposal(ctx: Any) -> Proposal:
    """从 require_input 装载五要素材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise ProposalSchemaError("009_input.json 顶层必须是对象")
    for element in FIVE_ELEMENTS:
        if element not in payload:
            raise ProposalSchemaError(f"009_input.json 缺五要素字段 {element!r}")
    if bool(payload.get("synthetic")) is False and ctx.is_selftest:
        raise ProposalSchemaError("自检材料必须显式标注 synthetic=true")
    proposal = Proposal.from_dict(payload)
    proposal.data_origin = DATA_ORIGIN_SELFTEST if ctx.is_selftest else DATA_ORIGIN_REAL
    proposal.notice = normalize_whitespace(proposal.notice)
    return proposal


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（≥40 用例，含已知参考值；不依赖任何外部文件/网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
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


def _selftest_proposal() -> Proposal:
    """仅在 self_test() 内使用的合成开题材料，不参与真实运行路径。"""
    return Proposal(
        project_title="自检课题",
        version="v1",
        draft_date="2026-01-15",
        problem={
            "statement": "如何以可机读方式把研究空白与贡献声明对齐",
            "background": "前期材料口径不一，需要统一字段约定",
            "scope": "限定在流程与数据结构层面，不涉及实测样本",
            "keywords": ["结构化", "可追溯"],
        },
        hypotheses=[
            Hypothesis("H1", "显式绑定可让对应关系被完整枚举", "字段层可检测", True, ["M1"]),
            Hypothesis("H2", "按月登记可让跨度用整数算术复算", "年月映射为整数", True, ["M2"]),
        ],
        methods=[
            Method("M1", "映射计算", "以空白编号为主键建立一对一映射", "输入材料", ["H1"]),
            Method("M2", "时间线复算", "把年月解析为绝对月序号并求跨度", "输入材料", ["H2"]),
        ],
        gaps=[
            Gap("G1", "缺少空白与贡献的绑定约定", "材料整理记录"),
            Gap("G2", "缺少按月跨度复算", "材料整理记录"),
        ],
        contributions=[
            Contribution("C1", "提出一对一绑定结构", "G1", "映射表"),
            Contribution("C2", "给出按月跨度复算算法", "G2", "跨度记录"),
        ],
        timeline=[
            TimelineEntry("2026-01", "确定字段", "字段表定稿", "字段文档"),
            TimelineEntry("2026-02", "实现校验", "校验器可运行", "校验脚本"),
            TimelineEntry("2026-03", "复算跨度", "跨度通过", "复算记录"),
        ],
        data_origin=DATA_ORIGIN_SELFTEST,
        notice=SELFTEST_NOTICE,
    )


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact", spec_of(STEP_NUM).artifact_rel,
                       "009_proposal_v1.pdf"))
    cases.append(_case("artifact_main_matches_spec", ARTIFACT_MAIN,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("five_elements_tuple", list(FIVE_ELEMENTS),
                       ["problem", "hypotheses", "methods", "contributions", "timeline"]))
    cases.append(_case("normalize_whitespace", normalize_whitespace("  a \n b  "), "a b"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("tokenize", tokenize("A B, c!"), ["a", "b", "c"]))
    cases.append(_case("slugify", slugify("Hello, World! 2025"), "hello-world-2025"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("normalized_similarity_both_empty",
                       normalized_similarity("", ""), 1.0))
    cases.append(_case("jaccard_identical", token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("fingerprint_length", len(text_fingerprint("abc")), 12))
    cases.append(_case("fingerprint_stable",
                       text_fingerprint("ＡＢＣ"), text_fingerprint("ABC")))
    cases.append(_case("ascii_transliterate_cjk",
                       ascii_transliterate("中A"), "[U+4E2D]A"))
    cases.append(_case("ascii_transliterate_emoji",
                       ascii_transliterate("\U0001f600"), "[U+0001F600]"))
    cases.append(_case("ascii_roundtrip",
                       ascii_restore(ascii_transliterate("中文A😀(x)")),
                       "中文A😀(x)"))
    cases.append(_case("pdf_escape_parens", pdf_escape("a(b)\\c"),
                       r"a\(b\)\\c"))
    cases.append(_case("pdf_escape_cjk", pdf_escape("中"), "[U+4E2D]"))
    cases.append(_case("pdf_escape_ascii_idempotent_fragment",
                       pdf_escape("(") + pdf_escape("a"), r"\(a"))
    cases.append(_case("wrap_for_pdf_exact", wrap_for_pdf("abcdef", 3),
                       ["abc", "def"]))
    cases.append(_case("wrap_for_pdf_empty", wrap_for_pdf("", 5), [""]))
    cases.append(_case("wrap_for_pdf_no_break_tag",
                       all("[U+4E2D]" in "".join(wrap_for_pdf("中", 200))
                           for _ in range(1)), True))
    cases.append(_case("wrap_bad_width_raises",
                       _expect_raises(lambda: wrap_for_pdf("x", 0), PDFBuildError), True))
    cases.append(_case("parse_date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("parse_date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("parse_date_cn", parse_date("2025年3月14日").isoformat(),
                       "2025-03-14"))
    cases.append(_case("parse_date_month", parse_date("2025-03").isoformat(),
                       "2025-03-01"))
    cases.append(_case("parse_date_year", parse_date("2025").isoformat(),
                       "2025-01-01"))
    cases.append(_case("parse_date_datetime",
                       parse_date("2025-03-14T10:11:12Z").isoformat(), "2025-03-14"))
    cases.append(_case("parse_date_invalid_raises",
                       _expect_raises(lambda: parse_date("2025-02-30"), DateParseError), True))
    cases.append(_case("parse_month_ok", parse_month("2026-01"), (2026, 1)))
    cases.append(_case("parse_month_bad_month_raises",
                       _expect_raises(lambda: parse_month("2026-13"), DateParseError), True))
    cases.append(_case("parse_month_bad_format_raises",
                       _expect_raises(lambda: parse_month("2026-1"), DateParseError), True))
    cases.append(_case("month_index_jan", month_index(2026, 1), 2026 * 12))
    cases.append(_case("month_index_feb", month_index(2026, 2), 2026 * 12 + 1))
    cases.append(_case("month_label_roundtrip",
                       month_label(month_index(2026, 5)), "2026-05"))
    cases.append(_case("months_between", months_between("2026-01", "2026-05"), 4))
    cases.append(_case("expand_month_range",
                       expand_month_range("2026-01", "2026-03"),
                       ["2026-01", "2026-02", "2026-03"]))
    cases.append(_case("expand_reverse_raises",
                       _expect_raises(lambda: expand_month_range("2026-05", "2026-01"),
                                      DateParseError), True))

    proposal = _selftest_proposal()
    timeline = analyze_timeline(proposal.timeline)
    cases.append(_case("timeline_span", timeline.span_months, 2))
    cases.append(_case("timeline_month_count", timeline.month_count, 3))
    cases.append(_case("timeline_expected_count", timeline.expected_month_count, 3))
    cases.append(_case("timeline_contiguous", timeline.contiguous, True))
    cases.append(_case("timeline_ordered", timeline.ordered, True))
    cases.append(_case("timeline_no_gaps", timeline.gaps, []))
    cases.append(_case("timeline_first", timeline.first_month, "2026-01"))
    cases.append(_case("timeline_last", timeline.last_month, "2026-03"))
    gap_entries = [TimelineEntry("2026-01", "a", "m", "d"),
                   TimelineEntry("2026-03", "b", "m", "d")]
    gap_result = analyze_timeline(gap_entries)
    cases.append(_case("timeline_gap_detected", gap_result.gaps, ["2026-02"]))
    cases.append(_case("timeline_gap_not_contiguous", gap_result.contiguous, False))
    dup_result = analyze_timeline([
        TimelineEntry("2026-01", "a", "m", "d"),
        TimelineEntry("2026-01", "b", "m", "d"),
    ])
    cases.append(_case("timeline_duplicate_detected", dup_result.duplicates, ["2026-01"]))
    cases.append(_case("timeline_span_helper", timeline_span_months(proposal.timeline), 2))

    issues = collect_all_issues(proposal)
    cases.append(_case("schema_no_errors",
                       [i for i in issues if i.severity == "error"], []))
    cases.append(_case("schema_no_issues", len(issues), 0))
    broken = _selftest_proposal()
    broken.problem["statement"] = ""
    cases.append(_case("schema_detects_missing_statement",
                       has_blocking_errors(collect_all_issues(broken)), True))

    gap_map = build_gap_map(proposal)
    cases.append(_case("gap_map_coverage", gap_map.coverage, 1.0))
    cases.append(_case("gap_map_one_to_one", gap_map.one_to_one, True))
    cases.append(_case("gap_map_mapped_size", len(gap_map.mapped), 2))
    cases.append(_case("gap_map_uncovered", gap_map.uncovered_gaps, []))
    cases.append(_case("gap_map_orphans", gap_map.orphan_contributions, []))
    cases.append(_case("gap_map_rows", len(gap_map.rows), 2))
    cases.append(_case("gap_map_helper", gap_coverage(proposal), 1.0))
    cases.append(_case("gap_map_scores_bounded",
                       all(0.0 <= v <= 1.0 for v in
                           gap_similarity_scores(proposal, gap_map).values()), True))
    cases.append(_case("one_to_one_all_components",
                       all(v for k, v in one_to_one_check(gap_map).items()), True))
    partial = _selftest_proposal()
    partial.contributions = [Contribution("C1", "只覆盖一个空白", "G1", "e")]
    partial_map = build_gap_map(partial)
    cases.append(_case("gap_map_partial_coverage", partial_map.coverage, 0.5))
    cases.append(_case("gap_map_partial_uncovered", partial_map.uncovered_gaps, ["G2"]))
    cases.append(_case("gap_map_partial_not_one_to_one", partial_map.one_to_one, False))
    cases.append(_case("detect_uncovered_gaps", detect_uncovered_gaps(partial), ["G2"]))
    orphan = _selftest_proposal()
    orphan.contributions[1].gap_id = ""
    cases.append(_case("detect_orphan_contributions",
                       detect_orphan_contributions(orphan), ["C2"]))

    cases.append(_case("roundtrip_hypothesis",
                       Hypothesis.from_dict(proposal.hypotheses[0].to_dict()).to_dict(),
                       proposal.hypotheses[0].to_dict()))
    cases.append(_case("roundtrip_method",
                       Method.from_dict(proposal.methods[0].to_dict()).to_dict(),
                       proposal.methods[0].to_dict()))
    cases.append(_case("roundtrip_gap",
                       Gap.from_dict(proposal.gaps[0].to_dict()).to_dict(),
                       proposal.gaps[0].to_dict()))
    cases.append(_case("roundtrip_contribution",
                       Contribution.from_dict(proposal.contributions[0].to_dict()).to_dict(),
                       proposal.contributions[0].to_dict()))
    cases.append(_case("roundtrip_timeline_entry",
                       TimelineEntry.from_dict(proposal.timeline[0].to_dict()).to_dict(),
                       proposal.timeline[0].to_dict()))
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(SchemaIssue("p", "m", "warning").to_dict()).to_dict(),
                       SchemaIssue("p", "m", "warning").to_dict()))
    cases.append(_case("roundtrip_proposal",
                       Proposal.from_dict(proposal.to_dict()).to_dict(),
                       proposal.to_dict()))
    cases.append(_case("roundtrip_timeline_result",
                       TimelineResult.from_dict(timeline.to_dict()).to_dict(),
                       timeline.to_dict()))
    cases.append(_case("roundtrip_gap_map_result",
                       GapMapResult.from_dict(gap_map.to_dict()).to_dict(),
                       gap_map.to_dict()))

    logical = page_lines_from_proposal(proposal, gap_map, timeline, issues)
    cases.append(_case("logical_lines_nonempty", len(logical) > 20, True))
    cases.append(_case("logical_lines_have_five_sections",
                       sum(1 for line in logical if re.match(r"^\d\. ", line)), 8))
    cases.append(_case("paginate_lines",
                       [len(p) for p in paginate_lines(list(range(10)), 4)],
                       [4, 4, 2]))
    cases.append(_case("paginate_empty", paginate_lines([], 4), [[]]))
    cases.append(_case("paginate_bad_raises",
                       _expect_raises(lambda: paginate_lines(["x"], 0), PDFBuildError), True))

    document = build_pdf_document(
        logical, title=proposal.project_title, author="selftest")
    cases.append(_case("pdf_starts_header", document.payload.startswith(b"%PDF-1.4"), True))
    cases.append(_case("pdf_ends_eof", document.payload.rstrip().endswith(b"%%EOF"), True))
    cases.append(_case("pdf_has_xref", b"\nxref\n" in document.payload, True))
    cases.append(_case("pdf_has_catalog", b"/Type /Catalog" in document.payload, True))
    cases.append(_case("pdf_has_pages", b"/Type /Pages" in document.payload, True))
    cases.append(_case("pdf_has_font", b"/BaseFont /Helvetica" in document.payload, True))
    cases.append(_case("pdf_has_content_stream", b"stream\n" in document.payload, True))
    cases.append(_case("pdf_trailing_ascii", document.payload.decode("ascii") is not None, True))
    cases.append(_case("pdf_page_count_positive", document.page_count >= 1, True))
    cases.append(_case("pdf_object_count_formula",
                       document.object_count, 4 + 2 * document.page_count))
    cases.append(_case("pdf_size_formula", document.size, document.object_count + 1))
    validation = validate_pdf_bytes(document.payload)
    cases.append(_case("pdf_validation_all_ok", validation["all_ok"], True))
    cases.append(_case("pdf_validation_header", validation["header_ok"], True))
    cases.append(_case("pdf_validation_xref_offset", validation["xref_offset_matches"], True))
    cases.append(_case("pdf_validation_offsets_match", validation["all_offsets_match"], True))
    cases.append(_case("pdf_validation_size_match", validation["size_matches"], True))
    cases.append(_case("pdf_validation_startxref_value",
                       validation["startxref_value"], document.xref_offset))
    cases.append(_case("pdf_object_offsets_equals_recorded",
                       pdf_object_offsets(document.payload), document.object_offsets))
    tampered = re.sub(rb"(startxref\n)(\d+)", rb"\g<1>1", document.payload, count=1)
    bad_validation = validate_pdf_bytes(tampered)
    cases.append(_case("pdf_validation_detects_bad_startxref",
                       bad_validation["all_ok"], False))
    broken_offset = document.payload.replace(
        f"{document.object_offsets[1]:010d} 00000 n".encode("ascii"),
        f"{document.object_offsets[1] + 5:010d} 00000 n".encode("ascii"), 1)
    cases.append(_case("pdf_validation_detects_bad_object_offset",
                       validate_pdf_bytes(broken_offset)["all_offsets_match"], False))
    restored = PDFDocument.from_dict(document.to_dict()).to_dict()
    cases.append(_case("roundtrip_pdf_document_payload",
                       PDFDocument.from_dict(document.to_dict()).payload
                       == document.payload, True))
    cases.append(_case("roundtrip_pdf_document_fields",
                       {k: v for k, v in restored.items() if k != "payload_b64"}
                       == {k: v for k, v in document.to_dict().items()
                           if k != "payload_b64"}, True))
    layout = pdf_layout_record(document, validation)
    cases.append(_case("pdf_layout_page_count", layout["page_count"], document.page_count))
    cases.append(_case("pdf_layout_offsets", layout["object_offsets"],
                       {str(k): v for k, v in sorted(document.object_offsets.items())}))

    timeline_rows = render_timeline_rows(proposal, timeline)
    cases.append(_case("timeline_rows_count", len(timeline_rows), 3))
    cases.append(_case("timeline_rows_first_month", timeline_rows[0]["month"], "2026-01"))
    gap_rows = render_gap_map_rows(proposal, gap_map)
    cases.append(_case("gap_map_rows_count", len(gap_rows), 2))
    structure = render_structure_json(proposal, gap_map, timeline, issues, {})
    cases.append(_case("structure_has_five_elements",
                       [structure["proposal"][k] is not None for k in FIVE_ELEMENTS],
                       [True] * len(FIVE_ELEMENTS)))
    report = render_markdown(proposal, gap_map, timeline, issues,
                             [Check("selftest_check", validation["all_ok"], "自测构造")],
                             {}, validation)
    cases.append(_case("markdown_has_five_sections",
                       all(marker in report for marker in
                           ("## 1. 问题陈述", "## 2. 研究假设", "## 3. 研究方法",
                            "## 5. 贡献声明", "## 6. 时间线")), True))
    cases.append(_case("markdown_acceptance_criterion",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("verification_payload_level",
                       render_verification_payload(proposal, gap_map, timeline,
                                                   issues, validation, {})["verification_level"],
                       "local_structural_only"))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload([{"passed": True}, {"passed": False}])["passed"],
                       1))
    return cases


# ---------------------------------------------------------------------------
# 11. Step009：编排装载 → 真实计算 → 写产物 → 程序化验收
# ---------------------------------------------------------------------------


class Step009(Step):
    """009 proposal_draft_v1：五要素校验、时间线复算、映射、合法 PDF 渲染。"""

    SPEC_NUM = 9  # 与 steps_data.py 的 num=9 对应（审计按字面量校验）
    requires_human = False
    description = ("把已录入的开题五要素结构化：schema 校验、按月跨度复算、"
                   "贡献-空白一一对应、纯标准库合法 PDF 1.4 与中文全文")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.proposal: Proposal | None = None
        self.issues: list[SchemaIssue] = []
        self.gap_map: GapMapResult | None = None
        self.timeline_result: TimelineResult | None = None
        self.document: PDFDocument | None = None
        self.pdf_validation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.checks_cache: list[Check] = []

    def _load(self) -> None:
        self.proposal = load_proposal(self.ctx)
        self.proposal.config = dict(self.config)

    def _compute(self) -> None:
        assert self.proposal is not None
        proposal = self.proposal
        self.issues = collect_all_issues(
            proposal,
            min_statement_chars=self.config["min_statement_chars"],
            min_timeline_months=self.config["min_timeline_months"])
        if has_blocking_errors(self.issues):
            raise ProposalSchemaError(
                "输入材料不满足 009 五要素验收标准，停止产出：\n  - "
                + "\n  - ".join(str(i) for i in self.issues[:12]
                               if i.severity == "error"))
        self.timeline_result = analyze_timeline(proposal.timeline)
        self.gap_map = build_gap_map(proposal)
        logical = page_lines_from_proposal(
            proposal, self.gap_map, self.timeline_result, self.issues)
        self.document = build_pdf_document(
            logical,
            title=proposal.project_title,
            author="Step009/std-lib-writer",
            line_width=self.config["pdf_line_width"],
            lines_per_page=self.config["pdf_lines_per_page"],
            font_size=self.config["pdf_font_size"],
            leading=PDF_LEADING,
            margin=PDF_MARGIN,
        )
        self.pdf_validation = validate_pdf_bytes(self.document.payload)
        if not self.pdf_validation["all_ok"]:
            raise PDFValidationError(
                "PDF 字节级校验未通过："
                + ", ".join(k for k, v in self.pdf_validation.items()
                            if isinstance(v, bool) and not v))
        self.selftest_results = self_test()

    def _write(self) -> list[Path]:
        assert self.proposal is not None
        assert self.gap_map is not None
        assert self.timeline_result is not None
        assert self.document is not None
        store = self.store
        proposal = self.proposal
        written: list[Path] = []
        written.append(store.write_bytes(ARTIFACT_MAIN, self.document.payload))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_structure_json(proposal, self.gap_map, self.timeline_result,
                                  self.issues, self.config)))
        written.append(store.write_csv(
            ARTIFACT_TIMELINE_CSV,
            render_timeline_rows(proposal, self.timeline_result),
            fieldnames=["position", "month", "absolute_month_index", "task",
                        "milestone", "deliverable", "is_missing_neighbor",
                        "is_ordered"]))
        written.append(store.write_csv(
            ARTIFACT_GAPMAP_CSV,
            render_gap_map_rows(proposal, self.gap_map),
            fieldnames=["contribution_id", "gap_id", "gap_description",
                        "contribution_statement", "evidence", "mapping_status",
                        "token_similarity"]))
        written.append(store.write_json(
            ARTIFACT_LAYOUT,
            pdf_layout_record(self.document, self.pdf_validation)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(proposal, self.gap_map,
                                        self.timeline_result, self.issues,
                                        self.pdf_validation, self.config)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        # 两遍渲染：先写除 md 外的全部产物，再用真实产物重算断言，
        # 使 .md 里展示的断言状态与 execute() 最终验收状态一致。
        preview_checks = self._checks(report_text="")
        preview_md = render_markdown(proposal, self.gap_map,
                                     self.timeline_result, self.issues,
                                     preview_checks, self.config,
                                     self.pdf_validation)
        written.append(store.write_text(ARTIFACT_MD, preview_md))
        final_checks = self._checks(report_text=preview_md)
        final_md = render_markdown(proposal, self.gap_map,
                                   self.timeline_result, self.issues,
                                   final_checks, self.config,
                                   self.pdf_validation)
        store.write_text(ARTIFACT_MD, final_md)
        self.checks_cache = final_checks
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._compute()
        written = self._write()
        assert self.proposal is not None
        assert self.gap_map is not None
        assert self.timeline_result is not None
        assert self.document is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "five_elements": list(FIVE_ELEMENTS),
                "hypothesis_count": len(self.proposal.hypotheses),
                "method_count": len(self.proposal.methods),
                "gap_count": len(self.proposal.gaps),
                "contribution_count": len(self.proposal.contributions),
                "timeline_month_count": self.timeline_result.month_count,
                "timeline_span_months": self.timeline_result.span_months,
                "timeline_contiguous": self.timeline_result.contiguous,
                "gap_coverage": self.gap_map.coverage,
                "gap_one_to_one": self.gap_map.one_to_one,
                "schema_error_count": sum(1 for i in self.issues
                                          if i.severity == "error"),
                "pdf_page_count": self.document.page_count,
                "pdf_object_count": self.document.object_count,
                "pdf_byte_length": self.document.byte_length,
                "pdf_validation_all_ok": self.pdf_validation["all_ok"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.proposal.data_origin,
                "requires_human": self.requires_human,
            },
            note=("五要素正文来自输入材料；程序只做校验、复算、映射、"
                  "合法 PDF 渲染与验收，不代写研究内容、不替导师审批"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 009 验收标准逐条转成可复核断言（全部基于真实产物/计算）。

        ``report_text`` 允许在 md 未落盘时直接对渲染字符串做断言，使
        落盘报告里展示的断言状态与最终实际验收状态一致（两遍渲染）。
        """
        proposal = self.proposal
        gap_map = self.gap_map
        timeline = self.timeline_result
        document = self.document
        validation = self.pdf_validation
        checks: list[Check] = []
        if proposal is None or gap_map is None or timeline is None or document is None:
            return [Check("dataset_loaded", False, "数据集未装载", ARTIFACT_JSON)]

        issue_errors = [i for i in self.issues if i.severity == "error"]
        checks.append(Check(
            "five_elements_schema_no_errors",
            not issue_errors,
            f"五要素与交叉引用校验 error 级问题 {len(issue_errors)} 条",
            ARTIFACT_VERIFICATION))
        stored = None
        try:
            stored = self.store.read_json(ARTIFACT_JSON)
        except (FileNotFoundError, OSError, ValueError):
            stored = None
        element_present = bool(stored) and all(
            key in stored.get("proposal", {}) and stored["proposal"][key] not in (None, "", [], {})
            for key in FIVE_ELEMENTS)
        checks.append(Check(
            "five_elements_all_present",
            element_present,
            "结构化产物中五要素均存在且非空",
            ARTIFACT_JSON))
        checks.append(Check(
            "timeline_months_all_parseable",
            bool(proposal.timeline) and all(
                MONTH_PATTERN.match(entry.month) for entry in proposal.timeline),
            f"时间线 {len(proposal.timeline)} 条，均为严格 YYYY-MM",
            ARTIFACT_TIMELINE_CSV))
        checks.append(Check(
            "timeline_monthly_expansion",
            timeline.expected_month_count == timeline.span_months + 1,
            f"按月展开期望 {timeline.expected_month_count} 个月 = 跨度 "
            f"{timeline.span_months} + 1",
            ARTIFACT_TIMELINE_CSV))
        checks.append(Check(
            "timeline_contiguous_no_gaps",
            timeline.contiguous and not timeline.duplicates,
            f"缺口 {timeline.gaps}，重复 {timeline.duplicates}，"
            f"连续={timeline.contiguous}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "timeline_span_matches_recompute",
            timeline.span_months == (month_index_of(timeline.last_month)
                                     - month_index_of(timeline.first_month))
            if timeline.first_month else False,
            f"跨度 {timeline.span_months} 与首尾月序号差一致",
            ARTIFACT_TIMELINE_CSV))
        one_to_one = one_to_one_check(gap_map)
        checks.append(Check(
            "contribution_gap_one_to_one",
            gap_map.one_to_one and all(one_to_one.values()),
            f"一一对应分量 {one_to_one}",
            ARTIFACT_GAPMAP_CSV))
        checks.append(Check(
            "gap_coverage_complete",
            abs(gap_map.coverage - 1.0) < 1e-12 and not gap_map.uncovered_gaps,
            f"覆盖率 {gap_map.coverage:.6f}，未覆盖 {gap_map.uncovered_gaps}",
            ARTIFACT_GAPMAP_CSV))
        checks.append(Check(
            "no_orphan_or_unknown_bindings",
            not gap_map.orphan_contributions and not gap_map.unknown_gap_refs
            and not gap_map.duplicate_bindings,
            f"孤儿 {gap_map.orphan_contributions}，"
            f"未知引用 {len(gap_map.unknown_gap_refs)}，"
            f"重复绑定 {len(gap_map.duplicate_bindings)}",
            ARTIFACT_GAPMAP_CSV))
        checks.append(Check(
            "pdf_bytes_valid",
            bool(validation.get("all_ok")),
            f"PDF 字节级校验 all_ok={validation.get('all_ok')}",
            ARTIFACT_LAYOUT))
        checks.append(Check(
            "pdf_header_xref_eof",
            bool(validation.get("header_ok"))
            and bool(validation.get("xref_keyword_present"))
            and bool(validation.get("eof_ok")),
            "PDF 含 %PDF- 头、xref 段与 %%EOF 结尾",
            ARTIFACT_MAIN))
        checks.append(Check(
            "pdf_xref_offsets_consistent",
            bool(validation.get("xref_offset_matches"))
            and bool(validation.get("all_offsets_match"))
            and bool(validation.get("size_matches")),
            "xref 偏移与实际字节位置、Size 一致",
            ARTIFACT_LAYOUT))
        checks.append(Check(
            "pdf_objects_complete",
            bool(validation.get("catalog_present"))
            and bool(validation.get("pages_present"))
            and bool(validation.get("page_present"))
            and bool(validation.get("font_present"))
            and bool(validation.get("stream_present")),
            "含 Catalog/Pages/Page/Contents/Font 对象与内容流",
            ARTIFACT_LAYOUT))
        checks.append(Check(
            "pdf_page_count_plausible",
            1 <= document.page_count <= 8,
            f"PDF 页数 {document.page_count}（合法装配且规模受控）",
            ARTIFACT_LAYOUT))
        if report_text is None:
            try:
                md_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                md_text = ""
        else:
            md_text = report_text
        checks.append(Check(
            "markdown_full_text_has_five_sections",
            bool(md_text) and all(
                marker in md_text for marker in
                ("## 1. 问题陈述", "## 2. 研究假设", "## 3. 研究方法",
                 "## 5. 贡献声明", "## 6. 时间线")),
            "中文全文 .md 含五要素章节",
            ARTIFACT_MD))
        checks.append(Check(
            "markdown_declares_data_origin",
            bool(md_text) and proposal.data_origin in md_text,
            f"全文声明数据来源 {proposal.data_origin}",
            ARTIFACT_MD))
        checks.append(Check(
            "structured_json_roundtrip",
            Proposal.from_dict(proposal.to_dict()).to_dict() == proposal.to_dict(),
            "顶层聚合 JSON 往返一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "pdf_document_roundtrip",
            PDFDocument.from_dict(document.to_dict()).to_dict() == document.to_dict(),
            "PDFDocument 布局记录 JSON 往返一致",
            ARTIFACT_LAYOUT))
        checks.append(Check(
            "timeline_csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_TIMELINE_CSV)))
            == len(proposal.timeline)
            if self.store.exists(ARTIFACT_TIMELINE_CSV) else False,
            f"时间线 CSV 行数应等于 {len(proposal.timeline)}",
            ARTIFACT_TIMELINE_CSV))
        checks.append(Check(
            "gapmap_csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_GAPMAP_CSV)))
            == len(gap_map.rows)
            if self.store.exists(ARTIFACT_GAPMAP_CSV) else False,
            f"映射 CSV 行数应等于 {len(gap_map.rows)}",
            ARTIFACT_GAPMAP_CSV))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step009


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 009 proposal_draft_v1：开题五要素校验与合法 PDF 渲染")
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
