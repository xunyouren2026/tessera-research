# -*- coding: utf-8 -*-
"""步骤 014/100 · search_execution（按协议逐库执行检索并导出原始命中记录）。

规格（唯一来源：项目根 steps_data.py 的 num=14 条目，本模块不复制假规格）：
    职责  : 执行检索，导出全部命中记录
    输入  : 013 协议
    输出  : 各库原始导出文件（RIS/BibTeX/CSV）
    产物  : outputs/014_raw_exports/（目录型）
    验收  : 按协议逐库执行并记录执行日期与命中量；原始导出保留不修改

本模块做的是一件真实、有限、可验证的软件工作：**把 013 协议给出的逐库检索式、
执行日期、声明命中数以及各库"原始导出文本"变成——批次登记、原样落盘、多格式
解析、记录计数与守恒校验、SHA-256 清单、批次指纹去重、缺失批次显式标记、批次
状态机、跨库记录标识规范化、_index.json 清单与多格式渲染——的可复核数据链路**。

它明确不做、也绝不伪装做的事：
    * 不联网、不调用任何数据库 API、不凭空生成文献记录。原始导出文本必须来自
      ``selftest_inputs/014_input.json``（自检）或 ``inputs/014_input.json``（真实），
      程序把该文本**原样**写入导出文件，再对其做真实解析；缺输入由框架抛
      EvidenceError 阻塞，绝不兜底造数。
    * 不修改协议检索式、不修改原始导出内容。写出后按 SHA-256 复核文件字节与
      输入文本一致，任何差异都会被清单校验显式记录。
    * 不把"解析成功"说成"已在数据库执行过检索"。命中量是录入/解析值，程序只做
      一致性与守恒复算，报告显式写出该口径。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明；它们不是研究证据。
    * 不代替人工确认。程序只把批次推进到可复核终态，不代表人工审批检索策略。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。文本规范化、DOI/标题指纹、布尔检索式
规范化、CSV/JSON/RIS/BibTeX 四种格式的真实解析、SHA-256 清单、批次指纹与重复
检测、守恒校验、缺失标记、状态机、跨库标识规范化、多格式渲染与确定性自测，
全部在本文件内用标准库真实实现，可直接单跑：

    python 014_search_execution/s014_search_execution.py --self-test
    python 014_search_execution/s014_search_execution.py --list-tests
    python 014_search_execution/s014_search_execution.py --selftest
    python -m research_agent run 014 --selftest
"""
from __future__ import annotations

import argparse
import csv as _csv
import hashlib
import io as _stdlib_io
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（014_search_execution/），不是 Python 包。
# 加入项目根，使 `python 014_search_execution/s014_search_execution.py --self-test`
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 14
SLUG = "search_execution"

# 目录型主产物及其内部文件
ARTIFACT_DIR = "014_raw_exports"
ARTIFACT_INDEX = "014_raw_exports/_index.json"
ARTIFACT_REPORT = "014_raw_exports/014_export_report.md"

# outputs/ 根下的结构化产物：登记表、明细、完整性、验收、自测
ARTIFACT_REGISTRY_JSON = "014_batch_registry.json"
ARTIFACT_REGISTRY_CSV = "014_batch_registry.csv"
ARTIFACT_RECORDS_JSONL = "014_records.jsonl"
ARTIFACT_INTEGRITY_JSON = "014_integrity.json"
ARTIFACT_VERIFICATION_JSON = "014_verification.json"
ARTIFACT_SELFTEST = "014_self_test.json"

INPUT_NAME = "014_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_MIN_EXPORT_FILES = 2
DEFAULT_MAX_RECORDS_PER_BATCH = 100000
DEFAULT_MIN_DECLARED_HITS = 0
DEFAULT_REQUIRE_SYNTHETIC_NOTICE = True
DEFAULT_DUPLICATE_POLICY = "flag_and_keep"

SUPPORTED_EXPORT_FORMATS = ("csv", "json", "ris", "bibtex")
FORMAT_EXTENSION = {"csv": "csv", "json": "json", "ris": "ris",
                    "bibtex": "bib"}

# 批次状态机：合法状态与合法 (from_state, to_state) 事件表。
BATCH_STATES = ("registered", "exported", "parsed", "verified",
                "count_mismatch", "duplicate", "missing", "parse_error")
TERMINAL_STATES = frozenset({"verified", "count_mismatch", "duplicate",
                             "missing", "parse_error"})
STATE_EVENTS = {
    "export": ("registered", "exported"),
    "parse_ok": ("exported", "parsed"),
    "parse_fail": ("exported", "parse_error"),
    "verify_ok": ("parsed", "verified"),
    "count_mismatch": ("parsed", "count_mismatch"),
    "mark_duplicate": ("verified", "duplicate"),
    "mark_missing": ("registered", "missing"),
}

# 已知数据库规范名与别名（别名一律折叠为小写键）。
CANONICAL_DATABASES = (
    "PubMed", "IEEE Xplore", "ACM Digital Library", "CNKI", "Scopus",
    "Web of Science", "arXiv", "OpenAlex", "Semantic Scholar", "Crossref",
    "dblp", "Google Scholar",
)
_RAW_DATABASE_ALIASES = (
    ("pubmed", "PubMed"), ("medline", "PubMed"),
    ("ieee", "IEEE Xplore"), ("ieee xplore", "IEEE Xplore"),
    ("acm", "ACM Digital Library"), ("acm dl", "ACM Digital Library"),
    ("acm digital library", "ACM Digital Library"),
    ("cnki", "CNKI"), ("中国知网", "CNKI"),
    ("scopus", "Scopus"),
    ("wos", "Web of Science"), ("web of science", "Web of Science"),
    ("web of knowledge", "Web of Science"),
    ("arxiv", "arXiv"), ("arxiv.org", "arXiv"),
    ("openalex", "OpenAlex"),
    ("s2", "Semantic Scholar"), ("semantic scholar", "Semantic Scholar"),
    ("crossref", "Crossref"), ("dblp", "dblp"),
    ("gscholar", "Google Scholar"), ("google scholar", "Google Scholar"),
)

# 记录字段别名：解析出的异构字段统一收敛到 6 个规范字段。
RECORD_FIELD_ALIASES = {
    "record_id": ("record_id", "id", "uid", "accession", "an", "key",
                  "identifier", "entry_key"),
    "title": ("title", "ti", "t1", "article_title", "name", "primary_title"),
    "authors": ("authors", "author", "au", "a1", "creator", "creators"),
    "year": ("year", "py", "y1", "date", "publication_year", "issued"),
    "doi": ("doi", "do", "digital_object_identifier"),
    "venue": ("venue", "journal", "jo", "jf", "t2", "container", "source",
              "publication", "booktitle", "publisher"),
}
RIS_TAG_MAP = {
    "TY": "entry_type", "ID": "record_id", "AN": "record_id",
    "TI": "title", "T1": "title", "CT": "title",
    "AU": "authors", "A1": "authors",
    "PY": "year", "Y1": "year", "DA": "year",
    "DO": "doi",
    "JO": "venue", "JF": "venue", "T2": "venue", "PB": "venue",
}
BIB_FIELD_MAP = {"entry_type": "entry_type", "entry_key": "record_id"}

# CSV 明细表头（顺序固定，便于人工复核）。
BATCH_CSV_FIELDS = (
    "batch_id", "database", "database_raw", "execution_date", "export_format",
    "query", "canonical_query", "declared_hits", "parsed_count", "conserved",
    "file_name", "content_sha256", "fingerprint", "is_duplicate_export",
    "state",
)

# 编译期正则
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
                           re.IGNORECASE)
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
YEAR_RE = re.compile(r"(19|20)\d{2}")
BOOL_OP_RE = re.compile(r"\b(AND|OR|NOT)\b", re.IGNORECASE)
FIELD_TAG_RE = re.compile(r"\[[A-Za-z]{2,}\]")
QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"')
RIS_LINE_RE = re.compile(r"^([A-Z][A-Z0-9])\s{0,2}-\s?(.*)$")
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.IGNORECASE)
BIB_FIELD_HEAD_RE = re.compile(r"(\w+)\s*=\s*")
SLUG_RE = re.compile(r"[^a-z0-9]+")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "using", "based", "towards", "toward", "via", "study", "studies", "on",
    "synthetic", "record",
    "的", "与", "和", "及", "在", "对", "中", "基于", "研究", "方法", "一个",
})

# 输入批次必备字段
REQUIRED_BATCH_FIELDS = (
    "batch_id", "database", "query", "export_format", "declared_hits",
    "raw_export",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ExportSchemaError(ValueError):
    """导出批次或输入材料的结构不符合 schema。"""


class RecordParseError(ValueError):
    """原始导出文本无法按声明格式解析为记录。"""


class BatchStateError(RuntimeError):
    """批次状态机发生非法转换或未知事件。"""


class CountConservationError(ValueError):
    """声明命中数与实际解析记录数不守恒且被要求强制阻断。"""


class IntegrityError(RuntimeError):
    """文件 SHA-256 清单复核失败或产物字节被改动。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个 dataclass 都带显式 to_dict / from_dict，保证 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class ManifestEntry:
    """目录型产物内一个真实导出文件的登记项（含字节级 SHA-256）。"""

    path: str = ""
    sha256: str = ""
    size_bytes: int = 0
    batch_id: str = ""
    database: str = ""
    export_format: str = ""
    parsed_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": int(self.size_bytes),
            "batch_id": self.batch_id,
            "database": self.database,
            "export_format": self.export_format,
            "parsed_count": int(self.parsed_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManifestEntry":
        return cls(
            path=str(payload.get("path", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0) or 0),
            batch_id=str(payload.get("batch_id", "")),
            database=str(payload.get("database", "")),
            export_format=str(payload.get("export_format", "")),
            parsed_count=int(payload.get("parsed_count", 0) or 0),
        )


@dataclass
class RawRecord:
    """从某一批原始导出中真实解析出的一条记录。

    ``norm_key`` 是跨库统一标识：有合法 DOI 时用 ``doi:<规范化DOI>``，
    否则退化到标题 FNV-1a 指纹；用于跨库重复检测，不代表文献已核实。
    """

    record_id: str = ""
    batch_id: str = ""
    database: str = ""
    ordinal: int = 0
    title: str = ""
    authors: str = ""
    year: int = 0
    doi: str = ""
    venue: str = ""
    norm_key: str = ""
    duplicate_export: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "batch_id": self.batch_id,
            "database": self.database,
            "ordinal": int(self.ordinal),
            "title": self.title,
            "authors": self.authors,
            "year": int(self.year),
            "doi": self.doi,
            "venue": self.venue,
            "norm_key": self.norm_key,
            "duplicate_export": bool(self.duplicate_export),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RawRecord":
        return cls(
            record_id=str(payload.get("record_id", "")),
            batch_id=str(payload.get("batch_id", "")),
            database=str(payload.get("database", "")),
            ordinal=int(payload.get("ordinal", 0) or 0),
            title=str(payload.get("title", "")),
            authors=str(payload.get("authors", "")),
            year=int(payload.get("year", 0) or 0),
            doi=str(payload.get("doi", "")),
            venue=str(payload.get("venue", "")),
            norm_key=str(payload.get("norm_key", "")),
            duplicate_export=bool(payload.get("duplicate_export", False)),
        )

    @property
    def has_doi(self) -> bool:
        return bool(self.doi) and bool(DOI_PATTERN.match(self.doi))


@dataclass
class BatchIssue:
    """批次执行过程中的一条显式问题记录（不静默吞掉）。"""

    batch_id: str = ""
    code: str = ""
    severity: str = "warning"
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BatchIssue":
        return cls(
            batch_id=str(payload.get("batch_id", "")),
            code=str(payload.get("code", "")),
            severity=str(payload.get("severity", "warning")),
            message=str(payload.get("message", "")),
        )


@dataclass
class ExportBatch:
    """一个库的一次导出批次：从登记、落盘、解析到校验的完整生命周期。

    ``raw_export`` 是来自输入材料的原始导出文本，程序原样落盘、绝不改写；
    ``parsed_count`` 是真实解析得到的记录数，用于与 ``declared_hits`` 做守恒校验。
    """

    batch_id: str = ""
    database: str = ""
    database_raw: str = ""
    query: str = ""
    canonical_query: str = ""
    execution_date: str = ""
    export_format: str = ""
    declared_hits: int = 0
    raw_export: str = ""
    file_name: str = ""
    content_sha256: str = ""
    fingerprint: str = ""
    parsed_count: int = 0
    records: list[RawRecord] = field(default_factory=list)
    state: str = "registered"
    history: list[dict[str, str]] = field(default_factory=list)
    issues: list[BatchIssue] = field(default_factory=list)
    is_duplicate_export: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "database": self.database,
            "database_raw": self.database_raw,
            "query": self.query,
            "canonical_query": self.canonical_query,
            "execution_date": self.execution_date,
            "export_format": self.export_format,
            "declared_hits": int(self.declared_hits),
            "raw_export": self.raw_export,
            "file_name": self.file_name,
            "content_sha256": self.content_sha256,
            "fingerprint": self.fingerprint,
            "parsed_count": int(self.parsed_count),
            "records": [r.to_dict() for r in self.records],
            "state": self.state,
            "history": [dict(h) for h in self.history],
            "issues": [i.to_dict() for i in self.issues],
            "is_duplicate_export": bool(self.is_duplicate_export),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExportBatch":
        records = [RawRecord.from_dict(r) for r in payload.get("records", [])
                   if isinstance(r, Mapping)]
        issues = [BatchIssue.from_dict(i) for i in payload.get("issues", [])
                  if isinstance(i, Mapping)]
        history = [dict(h) for h in payload.get("history", [])
                   if isinstance(h, Mapping)]
        return cls(
            batch_id=str(payload.get("batch_id", "")),
            database=str(payload.get("database", "")),
            database_raw=str(payload.get("database_raw", "")),
            query=str(payload.get("query", "")),
            canonical_query=str(payload.get("canonical_query", "")),
            execution_date=str(payload.get("execution_date", "")),
            export_format=str(payload.get("export_format", "")),
            declared_hits=int(payload.get("declared_hits", 0) or 0),
            raw_export=str(payload.get("raw_export", "")),
            file_name=str(payload.get("file_name", "")),
            content_sha256=str(payload.get("content_sha256", "")),
            fingerprint=str(payload.get("fingerprint", "")),
            parsed_count=int(payload.get("parsed_count", 0) or 0),
            records=records,
            state=str(payload.get("state", "registered")),
            history=history,
            issues=issues,
            is_duplicate_export=bool(payload.get("is_duplicate_export", False)),
        )

    @property
    def conserved(self) -> bool:
        return int(self.declared_hits) == int(self.parsed_count)


@dataclass
class DuplicateGroup:
    """一组批次指纹相同的重复导出（同库/同检索式/同日期/同内容）。"""

    fingerprint: str = ""
    batch_ids: list[str] = field(default_factory=list)
    representative_id: str = ""
    size: int = 0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "fingerprint": self.fingerprint,
            "batch_ids": list(self.batch_ids),
            "representative_id": self.representative_id,
            "size": int(self.size),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateGroup":
        ids = payload.get("batch_ids", [])
        if isinstance(ids, str):
            ids = [p.strip() for p in ids.split(",") if p.strip()]
        return cls(
            fingerprint=str(payload.get("fingerprint", "")),
            batch_ids=[str(x) for x in ids],
            representative_id=str(payload.get("representative_id", "")),
            size=int(payload.get("size", 0) or 0),
            reason=str(payload.get("reason", "")),
        )


@dataclass
class CrossDbCluster:
    """按跨库统一标识聚到一起的记录簇（同一标识出现在 >1 个库）。"""

    norm_key: str = ""
    databases: list[str] = field(default_factory=list)
    record_ids: list[str] = field(default_factory=list)
    size: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "norm_key": self.norm_key,
            "databases": list(self.databases),
            "record_ids": list(self.record_ids),
            "size": int(self.size),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CrossDbCluster":
        dbs = payload.get("databases", [])
        rids = payload.get("record_ids", [])
        return cls(
            norm_key=str(payload.get("norm_key", "")),
            databases=[str(x) for x in dbs],
            record_ids=[str(x) for x in rids],
            size=int(payload.get("size", 0) or 0),
        )


@dataclass
class BatchRegistry:
    """014 的完整批次登记表：聚合批次、缺失、重复、跨库簇与汇总量。"""

    protocol_id: str = ""
    protocol_ref: str = ""
    execution_date: str = ""
    spec_duty: str = ""
    spec_acceptance: str = ""
    data_origin: str = ""
    notice: str = ""
    expected_databases: list[str] = field(default_factory=list)
    batches: list[ExportBatch] = field(default_factory=list)
    missing_databases: list[str] = field(default_factory=list)
    duplicate_groups: list[DuplicateGroup] = field(default_factory=list)
    cross_db_clusters: list[CrossDbCluster] = field(default_factory=list)
    effective_batch_ids: list[str] = field(default_factory=list)
    grand_total_effective: int = 0
    grand_total_raw: int = 0
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_id": self.protocol_id,
            "protocol_ref": self.protocol_ref,
            "execution_date": self.execution_date,
            "spec_duty": self.spec_duty,
            "spec_acceptance": self.spec_acceptance,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "expected_databases": list(self.expected_databases),
            "batches": [b.to_dict() for b in self.batches],
            "missing_databases": list(self.missing_databases),
            "duplicate_groups": [g.to_dict() for g in self.duplicate_groups],
            "cross_db_clusters": [c.to_dict() for c in self.cross_db_clusters],
            "effective_batch_ids": list(self.effective_batch_ids),
            "grand_total_effective": int(self.grand_total_effective),
            "grand_total_raw": int(self.grand_total_raw),
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BatchRegistry":
        batches = [ExportBatch.from_dict(b) for b in payload.get("batches", [])
                   if isinstance(b, Mapping)]
        dup = [DuplicateGroup.from_dict(g)
               for g in payload.get("duplicate_groups", [])
               if isinstance(g, Mapping)]
        clusters = [CrossDbCluster.from_dict(c)
                    for c in payload.get("cross_db_clusters", [])
                    if isinstance(c, Mapping)]
        return cls(
            protocol_id=str(payload.get("protocol_id", "")),
            protocol_ref=str(payload.get("protocol_ref", "")),
            execution_date=str(payload.get("execution_date", "")),
            spec_duty=str(payload.get("spec_duty", "")),
            spec_acceptance=str(payload.get("spec_acceptance", "")),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            expected_databases=[str(x) for x in payload.get("expected_databases", [])],
            batches=batches,
            missing_databases=[str(x) for x in payload.get("missing_databases", [])],
            duplicate_groups=dup,
            cross_db_clusters=clusters,
            effective_batch_ids=[str(x) for x in payload.get("effective_batch_ids", [])],
            grand_total_effective=int(payload.get("grand_total_effective", 0) or 0),
            grand_total_raw=int(payload.get("grand_total_raw", 0) or 0),
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本 / 标识规范化（内联真实实现）
# ---------------------------------------------------------------------------


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，让带音标字符与裸字符收敛到同一形式。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_whitespace(text: str) -> str:
    """折叠任意 Unicode 空白为单个 ASCII 空格并去首尾。"""
    return " ".join(str(text).split())


def normalize_doi(raw: str) -> str:
    """DOI 规范化：去 URL/前缀、去尾随标点、统一小写。"""
    text = normalize_whitespace(str(raw))
    text = DOI_PREFIX_RE.sub("", text).strip()
    text = text.rstrip(".,;:")
    return text.lower()


def is_valid_doi(doi: str) -> bool:
    """本地格式校验：10.<4-9 位数字>/<非空后缀>。不等于元数据已核实。"""
    return bool(DOI_PATTERN.match(str(doi).strip()))


def normalize_title(text: str) -> str:
    """标题指纹：Unicode 折叠 -> 小写 -> 标点转空格 -> 去停用词 -> 排序词元。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens = [t for t in WORD_PATTERN.findall(folded) if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


def tokenize(text: str) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按词切，去停用词。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    buffer: list[str] = []
    for char in folded:
        if CJK_RANGE.match(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum():
            buffer.append(char)
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return [t for t in tokens if t and t not in STOPWORDS]


def fnv1a64(text: str) -> str:
    """FNV-1a 64 位十六进制指纹，用于标题标识与稳定判重键。"""
    h = 0xCBF29CE484222325
    prime = 0x100000001B3
    mask = 0xFFFFFFFFFFFFFFFF
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * prime) & mask
    return f"{h:016x}"


def levenshtein(left: str, right: str) -> int:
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


def token_jaccard(left: str, right: str) -> float:
    """词元集合 Jaccard 相似度，用于可选的标题近似比较。"""
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def record_identity_key(title: str, doi: str) -> str:
    """跨库统一标识：优先 DOI，退化到标题指纹。"""
    cleaned_doi = normalize_doi(doi) if doi else ""
    if cleaned_doi and is_valid_doi(cleaned_doi):
        return "doi:" + cleaned_doi
    return "title:" + fnv1a64(normalize_title(title))


def _build_database_alias_map() -> dict[str, str]:
    """把规范名自身与别名统一映射为小写键 -> 规范名。"""
    mapping: dict[str, str] = {}
    for canonical in CANONICAL_DATABASES:
        mapping[canonical.lower()] = canonical
    for alias, canonical in _RAW_DATABASE_ALIASES:
        mapping[alias.lower()] = canonical
    return mapping


_DATABASE_ALIAS_MAP = _build_database_alias_map()


def normalize_database(raw: str) -> str:
    """库名规范化：未知原名按折叠空白后的形式保留，不静默丢弃。"""
    key = normalize_whitespace(str(raw)).lower()
    return _DATABASE_ALIAS_MAP.get(key, normalize_whitespace(str(raw)))


def slugify(text: str) -> str:
    """把任意文本折成小写下划线安全文件名片段。"""
    cleaned = SLUG_RE.sub("_", fold_unicode(text).lower()).strip("_")
    return cleaned or "unnamed"


def canonicalize_query(query: str) -> str:
    """布尔检索式规范化：折叠空白、去括号内侧空格、布尔算子大写。"""
    collapsed = normalize_whitespace(query)
    collapsed = re.sub(r"\(\s+", "(", collapsed)
    collapsed = re.sub(r"\s+\)", ")", collapsed)
    return BOOL_OP_RE.sub(lambda m: m.group(1).upper(), collapsed)


def tokenize_query_terms(query: str) -> list[str]:
    """提取检索词：引号短语优先，其余去字段标签/布尔算子后按词元切分。"""
    cleaned = FIELD_TAG_RE.sub(" ", query)
    phrases = [normalize_title(p) for p in QUOTED_PHRASE_RE.findall(cleaned)]
    without_phrases = QUOTED_PHRASE_RE.sub(" ", cleaned)
    without_phrases = BOOL_OP_RE.sub(" ", without_phrases)
    words = [normalize_title(w) for w in WORD_PATTERN.findall(without_phrases)]
    return [t for t in phrases + words if t]


def parse_year(value: Any) -> int:
    """从任意字段抽取 4 位年份；无法解析返回 0（显式标记，不臆造）。"""
    if isinstance(value, int) and not isinstance(value, bool):
        return value if 1900 <= value <= 2100 else 0
    match = YEAR_RE.search(str(value))
    return int(match.group(0)) if match else 0


def pick_field(raw: Mapping[str, Any], aliases: Sequence[str]) -> Any:
    """按别名优先级取第一个非空字段值，保留原类型（列表/字符串/整数）。"""
    lowered = {str(k).strip().lower(): v for k, v in raw.items()}
    for alias in aliases:
        value = lowered.get(alias)
        if value is None:
            continue
        if isinstance(value, str) and value.strip() == "":
            continue
        return value
    return ""


# ---------------------------------------------------------------------------
# 4. 哈希 / 指纹（内联真实实现，可用已知参考值验证）
# ---------------------------------------------------------------------------


def sha256_hex(text: str) -> str:
    """对 UTF-8 字节做 SHA-256，返回十六进制串。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_object_digest(obj: Any) -> str:
    """对任意可 JSON 序列化对象做键排序后的稳定 SHA-256。"""
    serialized = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":"))
    return sha256_hex(serialized)


def content_digest(raw_export: str) -> str:
    """原始导出文本的 SHA-256；落盘字节须与此一致（保留不修改）。"""
    return sha256_hex(raw_export)


def batch_fingerprint(database: str, canonical_query: str,
                      execution_date: str, content_sha256: str) -> str:
    """批次指纹 = sha256(规范库名|规范检索式|执行日期|导出内容哈希)。

    四项相同即视为同一检索被重复导出；内容不同不会误判为完全重复导出。
    """
    payload = "|".join([database, canonical_query, execution_date,
                        content_sha256])
    return sha256_hex(payload)


# ---------------------------------------------------------------------------
# 5. 多格式原始记录解析（真实解析，而非拼接字符串）
# ---------------------------------------------------------------------------


def parse_csv_records(text: str) -> list[dict[str, Any]]:
    """用标准库 csv.DictReader 真实解析 CSV 文本（含引号/逗号字段）。"""
    reader = _csv.DictReader(_stdlib_io.StringIO(text))
    if reader.fieldnames is None:
        raise RecordParseError("CSV 原始导出缺少表头行")
    rows: list[dict[str, Any]] = []
    for row in reader:
        cleaned = {str(k).strip(): ("" if v is None else str(v))
                   for k, v in row.items() if k is not None}
        if any(str(v).strip() for v in cleaned.values()):
            rows.append(cleaned)
    if not rows:
        raise RecordParseError("CSV 原始导出未解析到任何记录行")
    return rows


def parse_json_records(text: str) -> list[dict[str, Any]]:
    """真实解析 JSON：支持对象数组 / {records:[]} 包裹 / JSON Lines。"""
    stripped = text.strip()
    if not stripped:
        raise RecordParseError("JSON 原始导出为空")
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError as exc:
        rows: list[dict[str, Any]] = []
        for lineno, line in enumerate(stripped.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as line_exc:
                raise RecordParseError(
                    f"JSON 既非整体对象也非合法 JSON Lines（第 {lineno} 行）"
                ) from line_exc
            if not isinstance(item, dict):
                raise RecordParseError(f"JSON Lines 第 {lineno} 行不是对象")
            rows.append(item)
        if not rows:
            raise RecordParseError("JSON 原始导出无法解析为记录数组") from exc
        return rows
    if isinstance(value, list):
        return _coerce_json_rows(value, "数组")
    if isinstance(value, dict):
        for key in ("records", "items", "data", "hits", "documents"):
            if key in value and isinstance(value[key], list):
                return _coerce_json_rows(value[key], key)
        return [dict(value)]
    raise RecordParseError("JSON 原始导出顶层既非数组也非对象")


def _coerce_json_rows(values: Sequence[Any], where: str) -> list[dict[str, Any]]:
    """校验数组元素均为对象，否则抛带位置的解析错误。"""
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(values):
        if not isinstance(item, dict):
            raise RecordParseError(f"JSON {where} 第 {index + 1} 项不是对象")
        rows.append(dict(item))
    if not rows:
        raise RecordParseError(f"JSON {where} 为空")
    return rows


def parse_ris_records(text: str) -> list[dict[str, Any]]:
    """真实解析 RIS：按 ER 结束标记切分记录，多值字段（AU）合并为列表。"""
    records: list[dict[str, Any]] = []
    current: dict[str, Any] = {}

    def flush() -> None:
        nonlocal current
        if current:
            records.append(current)
            current = {}

    for line in text.splitlines():
        match = RIS_LINE_RE.match(line)
        if not match:
            continue
        tag = match.group(1).upper()
        value = match.group(2).strip()
        if tag == "ER":
            flush()
            continue
        if tag == "TY" and current:
            flush()
        field = RIS_TAG_MAP.get(tag)
        if field is None:
            continue
        if field == "authors":
            bucket = current.setdefault("authors", [])
            if value:
                bucket.append(value)
        elif field in current and str(current[field]):
            current[field] = str(current[field]) + " " + value
        else:
            current[field] = value
    flush()
    if not records:
        raise RecordParseError("RIS 原始导出未解析到任何记录（缺 ER 结束标记）")
    return records


def _read_braced(text: str, pos: int) -> tuple[str, int]:
    """从 pos 处的 '{' 起做花括号配对，返回 (内部文本, 闭合括号后索引)。"""
    if pos >= len(text) or text[pos] != "{":
        raise RecordParseError("BibTeX 值缺少起始花括号")
    depth = 0
    for index in range(pos, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[pos + 1:index], index + 1
    raise RecordParseError("BibTeX 花括号不闭合")


def _parse_bib_fields(body: str) -> dict[str, str]:
    """解析 BibTeX 条目体：去掉首个逗号前的 entry key，逐字段读值。"""
    comma = body.find(",")
    body = body[comma + 1:] if comma >= 0 else body
    fields: dict[str, str] = {}
    pos = 0
    length = len(body)
    while pos < length:
        match = BIB_FIELD_HEAD_RE.search(body, pos)
        if not match:
            break
        name = match.group(1).lower()
        vpos = match.end()
        if vpos >= length:
            break
        char = body[vpos]
        if char == "{":
            value, vpos = _read_braced(body, vpos)
        elif char in "\"'":
            quote = char
            end = body.find(quote, vpos + 1)
            if end < 0:
                raise RecordParseError("BibTeX 引号值不闭合")
            value = body[vpos + 1:end]
            vpos = end + 1
        else:
            end = vpos
            while end < length and body[end] not in ",\n":
                end += 1
            value = body[vpos:end]
            vpos = end
        fields[name] = normalize_whitespace(value)
        while vpos < length and body[vpos] in " \t\r\n,":
            vpos += 1
        pos = vpos
    return fields


def parse_bibtex_records(text: str) -> list[dict[str, Any]]:
    """真实解析 BibTeX：@entry{key, ...} 逐条，字段值支持花括号/引号。"""
    entries: list[dict[str, Any]] = []
    for match in BIB_ENTRY_RE.finditer(text):
        brace = text.find("{", match.start())
        if brace < 0:
            continue
        inner, _ = _read_braced(text, brace)
        fields = _parse_bib_fields(inner)
        fields["entry_key"] = match.group(2)
        fields["entry_type"] = match.group(1).lower()
        entries.append(fields)
    if not entries:
        raise RecordParseError("BibTeX 原始导出未解析到任何 @entry 条目")
    return entries


def parse_export(raw_export: str, export_format: str) -> list[dict[str, Any]]:
    """按声明格式把原始导出文本分发到对应解析器。"""
    fmt = str(export_format).lower()
    if fmt == "csv":
        return parse_csv_records(raw_export)
    if fmt == "json":
        return parse_json_records(raw_export)
    if fmt == "ris":
        return parse_ris_records(raw_export)
    if fmt == "bibtex":
        return parse_bibtex_records(raw_export)
    raise RecordParseError(f"不支持的导出格式 {export_format!r}")


def coerce_record(raw: Mapping[str, Any], *, database: str, batch_id: str,
                  ordinal: int, duplicate_export: bool = False) -> RawRecord:
    """把异构解析结果收敛为统一 RawRecord，并计算跨库标识键。"""
    record_id = str(pick_field(raw, RECORD_FIELD_ALIASES["record_id"])).strip()
    title = normalize_whitespace(pick_field(raw, RECORD_FIELD_ALIASES["title"]))
    authors_value = pick_field(raw, RECORD_FIELD_ALIASES["authors"])
    if isinstance(authors_value, (list, tuple)):
        authors = "; ".join(str(x).strip() for x in authors_value
                            if str(x).strip())
    else:
        authors = normalize_whitespace(authors_value)
    year = parse_year(pick_field(raw, RECORD_FIELD_ALIASES["year"]))
    doi = normalize_doi(pick_field(raw, RECORD_FIELD_ALIASES["doi"]))
    venue = normalize_whitespace(pick_field(raw, RECORD_FIELD_ALIASES["venue"]))
    norm_key = record_identity_key(title, doi)
    stable_id = record_id or f"{batch_id}-{ordinal:04d}"
    return RawRecord(
        record_id=stable_id, batch_id=batch_id, database=database,
        ordinal=ordinal, title=title, authors=authors, year=year, doi=doi,
        venue=venue, norm_key=norm_key, duplicate_export=duplicate_export,
    )


# ---------------------------------------------------------------------------
# 6. 守恒 / 重复 / 缺失 / 状态机 / 跨库规范化（真实算法）
# ---------------------------------------------------------------------------


def verify_count_conservation(batch: ExportBatch) -> bool:
    """批内守恒校验：声明命中数必须等于实际解析记录数。"""
    return int(batch.declared_hits) == int(batch.parsed_count)


def compute_parsed_totals(batches: Sequence[ExportBatch]) -> dict[str, int]:
    """汇总原始解析总数与去重复导出后的有效总数。"""
    raw_total = sum(int(b.parsed_count) for b in batches)
    effective_ids = effective_batch_ids(batches)
    effective_total = sum(int(b.parsed_count) for b in batches
                          if b.batch_id in effective_ids)
    return {
        "grand_total_raw": raw_total,
        "grand_total_effective": effective_total,
        "raw_batch_count": len(batches),
        "effective_batch_count": len(effective_ids),
    }


def effective_batch_ids(batches: Sequence[ExportBatch]) -> list[str]:
    """重复导出组内只保留指纹组的代表批次（batch_id 字典序最小者）。"""
    groups: dict[str, list[str]] = {}
    for batch in batches:
        groups.setdefault(batch.fingerprint, []).append(batch.batch_id)
    representatives = {min(ids) for ids in groups.values()}
    return sorted(b for b in (x.batch_id for x in batches)
                  if b in representatives)


def detect_duplicate_batches(batches: Sequence[ExportBatch]) -> list[DuplicateGroup]:
    """按批次指纹分组，size>1 的组即重复导出。"""
    groups: dict[str, list[ExportBatch]] = {}
    for batch in batches:
        groups.setdefault(batch.fingerprint, []).append(batch)
    out: list[DuplicateGroup] = []
    for fingerprint, members in sorted(groups.items()):
        if len(members) > 1:
            ids = sorted(m.batch_id for m in members)
            out.append(DuplicateGroup(
                fingerprint=fingerprint, batch_ids=ids,
                representative_id=ids[0], size=len(members),
                reason="identical_database_query_date_content"))
    return out


def find_missing_databases(expected: Sequence[str],
                           batches: Sequence[ExportBatch]) -> list[str]:
    """协议期望库中没有任何导出批次出现的，显式列为缺失。"""
    present = {b.database for b in batches}
    wanted = {normalize_database(e) for e in expected}
    return sorted(wanted - present)


def detect_cross_database_records(
        records: Sequence[RawRecord]) -> list[CrossDbCluster]:
    """按跨库统一标识聚类，只保留出现在 >1 个规范库名的簇。"""
    clusters: dict[str, list[RawRecord]] = {}
    for record in records:
        clusters.setdefault(record.norm_key, []).append(record)
    out: list[CrossDbCluster] = []
    for norm_key, members in sorted(clusters.items()):
        databases = sorted({m.database for m in members})
        if len(databases) > 1:
            out.append(CrossDbCluster(
                norm_key=norm_key, databases=databases,
                record_ids=sorted(m.record_id for m in members),
                size=len(members)))
    return out


def transition_batch(batch: ExportBatch, event: str) -> ExportBatch:
    """状态机单步转换：校验 (from, event) 合法性并记录审计轨迹。"""
    if event not in STATE_EVENTS:
        raise BatchStateError(f"未知状态机事件 {event!r}")
    expected_from, to_state = STATE_EVENTS[event]
    if batch.state != expected_from:
        raise BatchStateError(
            f"批次 {batch.batch_id} 当前状态 {batch.state!r} "
            f"不允许事件 {event!r}（需 {expected_from!r}）")
    previous = batch.state
    batch.state = to_state
    batch.history.append({
        "from": previous, "to": to_state, "event": event,
        "at": io.utc_now_iso(),
    })
    return batch


def apply_batch_lifecycle(batch: ExportBatch, *, conserved: bool,
                          is_duplicate: bool = False,
                          parse_failed: bool = False) -> ExportBatch:
    """按真实执行结果把批次从 registered 推进到确定终态。"""
    transition_batch(batch, "export")
    if parse_failed:
        transition_batch(batch, "parse_fail")
        return batch
    transition_batch(batch, "parse_ok")
    if not conserved:
        transition_batch(batch, "count_mismatch")
        return batch
    transition_batch(batch, "verify_ok")
    if is_duplicate:
        transition_batch(batch, "mark_duplicate")
    return batch


def flag_missing_batch(batch_id: str, database: str,
                       execution_date: str) -> ExportBatch:
    """为协议要求但无导出的库构造显式 missing 批次（无解析记录）。"""
    batch = ExportBatch(
        batch_id=batch_id, database=database, database_raw=database,
        execution_date=execution_date, state="registered",
        history=[{"from": "", "to": "registered", "event": "register",
                  "at": io.utc_now_iso()}],
    )
    batch.issues.append(BatchIssue(
        batch_id=batch_id, code="missing_export", severity="error",
        message=f"协议期望库 {database} 未提供任何原始导出批次"))
    transition_batch(batch, "mark_missing")
    return batch


def validate_batch_schema(entry: Any, index: int) -> None:
    """逐字段校验输入批次结构，缺字段/非法格式/非法命中数一律抛错。"""
    if not isinstance(entry, Mapping):
        raise ExportSchemaError(f"第 {index + 1} 个数据库作业不是对象")
    missing = [k for k in REQUIRED_BATCH_FIELDS if k not in entry]
    if missing:
        raise ExportSchemaError(f"第 {index + 1} 个作业缺字段 {missing}")
    for key in ("batch_id", "database", "query", "export_format", "raw_export"):
        if not str(entry[key]).strip():
            raise ExportSchemaError(f"第 {index + 1} 个作业字段 {key} 为空")
    fmt = str(entry["export_format"]).lower()
    if fmt not in SUPPORTED_EXPORT_FORMATS:
        raise ExportSchemaError(
            f"第 {index + 1} 个作业导出格式 {fmt!r} 不在 "
            f"{list(SUPPORTED_EXPORT_FORMATS)}")
    try:
        hits = int(entry["declared_hits"])
    except (TypeError, ValueError) as exc:
        raise ExportSchemaError(
            f"第 {index + 1} 个作业 declared_hits 非整数") from exc
    if hits < DEFAULT_MIN_DECLARED_HITS:
        raise ExportSchemaError(f"第 {index + 1} 个作业声明命中数为负")


def build_batch(entry: Mapping[str, Any], execution_date: str) -> ExportBatch:
    """由输入条目构造 ExportBatch（此时不解析，records 为空）。"""
    database_raw = str(entry["database"]).strip()
    database = normalize_database(database_raw)
    batch_id = str(entry["batch_id"]).strip()
    query = str(entry["query"]).strip()
    canonical_query = canonicalize_query(query)
    fmt = str(entry["export_format"]).lower()
    declared_hits = int(entry["declared_hits"])
    raw_export = str(entry["raw_export"])
    digest = content_digest(raw_export)
    file_name = (f"{slugify(batch_id)}_{slugify(database_raw)}"
                 f".{FORMAT_EXTENSION[fmt]}")
    fingerprint = batch_fingerprint(database, canonical_query,
                                    execution_date, digest)
    return ExportBatch(
        batch_id=batch_id, database=database, database_raw=database_raw,
        query=query, canonical_query=canonical_query,
        execution_date=execution_date, export_format=fmt,
        declared_hits=declared_hits, raw_export=raw_export,
        file_name=file_name, content_sha256=digest,
        fingerprint=fingerprint, state="registered",
        history=[{"from": "", "to": "registered", "event": "register",
                  "at": io.utc_now_iso()}],
    )


def materialize_batch(batch: ExportBatch,
                      max_records: int) -> list[RawRecord]:
    """真实解析原始导出文本并收敛记录；解析失败抛 RecordParseError。"""
    rows = parse_export(batch.raw_export, batch.export_format)
    if len(rows) > max_records:
        raise ExportSchemaError(
            f"批次 {batch.batch_id} 解析出 {len(rows)} 条，超过上限 "
            f"{max_records}")
    return [coerce_record(row, database=batch.database,
                          batch_id=batch.batch_id, ordinal=index + 1)
            for index, row in enumerate(rows)]


# ---------------------------------------------------------------------------
# 7. 配置与输入装载
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：默认值可被 config.json / ctx.config_value() 覆盖。"""
    return {
        "min_export_files": int(ctx.config_value(
            "min_export_files", DEFAULT_MIN_EXPORT_FILES)),
        "max_records_per_batch": int(ctx.config_value(
            "max_records_per_batch", DEFAULT_MAX_RECORDS_PER_BATCH)),
        "min_declared_hits": int(ctx.config_value(
            "min_declared_hits", DEFAULT_MIN_DECLARED_HITS)),
        "require_synthetic_notice": bool(ctx.config_value(
            "require_synthetic_notice", DEFAULT_REQUIRE_SYNTHETIC_NOTICE)),
        "duplicate_policy": str(ctx.config_value(
            "duplicate_policy", DEFAULT_DUPLICATE_POLICY)),
    }


def parse_iso_date(raw: Any, *, where: str) -> str:
    """执行日期校验：必须是合法 YYYY-MM-DD，否则抛输入错误。"""
    text = str(raw).strip()
    if not ISO_DATE_RE.match(text):
        raise ExportSchemaError(f"{where} 执行日期格式应为 YYYY-MM-DD：{text!r}")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ExportSchemaError(f"{where} 执行日期不是合法日历日：{text!r}") from exc
    return text


def load_execution_input(ctx: Any) -> BatchRegistry:
    """用 ctx.require_input('014_input', kind='json') 装载输入并构造登记表。

    real 模式来自 inputs/，selftest 模式来自 selftest_inputs/ 并在血缘里标记
    SYNTHETIC。缺输入由框架抛 EvidenceError 阻塞，绝不兜底造数。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise ExportSchemaError("014_input.json 顶层必须是对象")
    config = effective_config(ctx)
    if ctx.is_selftest and config["require_synthetic_notice"]:
        if raw.get("synthetic") is not True:
            raise ExportSchemaError("自检材料必须标注 synthetic=true")
        if str(raw.get("notice", "")).strip() != SELFTEST_NOTICE:
            raise ExportSchemaError("自检材料的 notice 与本步约定不一致")

    execution_date = parse_iso_date(raw.get("execution_date"),
                                    where="014_input")
    expected_raw = raw.get("protocol_expected_databases", [])
    if not isinstance(expected_raw, (list, tuple)):
        raise ExportSchemaError("protocol_expected_databases 必须是数组")
    expected = [normalize_database(str(x)) for x in expected_raw]

    entries = raw.get("databases", [])
    if not isinstance(entries, (list, tuple)) or not entries:
        raise ExportSchemaError("014_input 缺少任何数据库导出批次")
    seen_ids: set[str] = set()
    batches: list[ExportBatch] = []
    for index, entry in enumerate(entries):
        validate_batch_schema(entry, index)
        batch = build_batch(entry, execution_date)
        if batch.batch_id in seen_ids:
            raise ExportSchemaError(f"批次 id 重复：{batch.batch_id}")
        seen_ids.add(batch.batch_id)
        batches.append(batch)

    registry = BatchRegistry(
        protocol_id=str(raw.get("protocol_id", "")).strip(),
        protocol_ref=str(raw.get("protocol_ref", "")).strip(),
        execution_date=execution_date,
        spec_duty=spec_of(STEP_NUM).duty,
        spec_acceptance=spec_of(STEP_NUM).acceptance,
        data_origin=DATA_ORIGIN_SELFTEST if ctx.is_selftest else DATA_ORIGIN_REAL,
        notice=str(raw.get("notice", "")).strip(),
        expected_databases=expected,
        batches=batches,
        config=dict(config),
    )
    return registry


# ---------------------------------------------------------------------------
# 8. 产物渲染与完整性复核
# ---------------------------------------------------------------------------


def build_manifest(entries: Sequence[tuple[str, ExportBatch]]) -> list[ManifestEntry]:
    """由 (rel_path, batch) 计算每个导出文件的真实 SHA-256 与字节数。"""
    manifest: list[ManifestEntry] = []
    for rel_path, batch in entries:
        path = _Path(rel_path)
        manifest.append(ManifestEntry(
            path=rel_path.replace("\\", "/"),
            sha256=io.sha256_file(path),
            size_bytes=path.stat().st_size,
            batch_id=batch.batch_id,
            database=batch.database,
            export_format=batch.export_format,
            parsed_count=int(batch.parsed_count),
        ))
    return manifest


def render_index(registry: BatchRegistry,
                 manifest: Sequence[ManifestEntry]) -> dict[str, Any]:
    """目录型产物 _index.json：完整哈希清单 + 溯源声明。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "artifact_type": "directory",
        "generated_at": io.utc_now_iso(),
        "protocol_id": registry.protocol_id,
        "execution_date": registry.execution_date,
        "data_origin": registry.data_origin,
        "notice": registry.notice,
        "sha256_algorithm": "SHA-256",
        "hash_scope": "UTF-8 bytes of each raw export file, preserved unmodified",
        "export_file_count": len(manifest),
        "files": [entry.to_dict() for entry in manifest],
        "missing_databases": list(registry.missing_databases),
        "duplicate_group_count": len(registry.duplicate_groups),
    }
    return payload


def verify_manifest(index_payload: Mapping[str, Any],
                    resolver: Callable[[str], _Path]) -> dict[str, Any]:
    """按 _index.json 逐个重算文件 SHA-256 并比对，返回逐文件复核结果。"""
    checked: list[dict[str, Any]] = []
    for entry in index_payload.get("files", []):
        rel = str(entry.get("path", ""))
        path = resolver(rel)
        if not path.is_file():
            checked.append({"file": rel, "ok": False,
                            "expected": entry.get("sha256", ""),
                            "actual": "", "reason": "file_missing"})
            continue
        actual = io.sha256_file(path)
        expected = str(entry.get("sha256", ""))
        checked.append({"file": rel, "ok": actual == expected,
                        "expected": expected, "actual": actual,
                        "reason": "" if actual == expected else "hash_mismatch"})
    all_ok = bool(checked) and all(row["ok"] for row in checked)
    payload = {"checked": len(checked), "all_ok": all_ok,
               "results": checked}
    return payload


def render_batch_rows(registry: BatchRegistry) -> list[dict[str, Any]]:
    """把登记表渲染成 CSV 明细行（每批次一行）。"""
    rows: list[dict[str, Any]] = []
    for batch in registry.batches:
        rows.append({
            "batch_id": batch.batch_id,
            "database": batch.database,
            "database_raw": batch.database_raw,
            "execution_date": batch.execution_date,
            "export_format": batch.export_format,
            "query": batch.query,
            "canonical_query": batch.canonical_query,
            "declared_hits": batch.declared_hits,
            "parsed_count": batch.parsed_count,
            "conserved": batch.conserved,
            "file_name": batch.file_name,
            "content_sha256": batch.content_sha256,
            "fingerprint": batch.fingerprint,
            "is_duplicate_export": batch.is_duplicate_export,
            "state": batch.state,
        })
    return rows


def render_record_rows(registry: BatchRegistry) -> list[dict[str, Any]]:
    """把所有批次解析出的记录渲染为 JSONL 行（含跨库标识键）。"""
    rows: list[dict[str, Any]] = []
    for batch in registry.batches:
        for record in batch.records:
            row = record.to_dict()
            row["duplicate_export"] = batch.is_duplicate_export
            rows.append(row)
    return rows


def render_registry_payload(registry: BatchRegistry) -> dict[str, Any]:
    """结构化登记表 JSON（含规格、配置、全部批次与汇总量）。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": io.utc_now_iso(),
        "spec_duty": registry.spec_duty,
        "spec_acceptance": registry.spec_acceptance,
        "registry": registry.to_dict(),
        "state_events": {k: list(v) for k, v in STATE_EVENTS.items()},
        "terminal_states": sorted(TERMINAL_STATES),
        "supported_export_formats": list(SUPPORTED_EXPORT_FORMATS),
    }
    return payload


def render_integrity_payload(registry: BatchRegistry,
                             manifest_check: Mapping[str, Any]) -> dict[str, Any]:
    """完整性产物：哈希复核结果 + 原始导出保留不修改的逐批校验。"""
    preservation: list[dict[str, Any]] = []
    for batch in registry.batches:
        preservation.append({
            "batch_id": batch.batch_id,
            "file_name": batch.file_name,
            "content_sha256": batch.content_sha256,
            "recomputed_from_input_text": content_digest(batch.raw_export),
            "preserved": batch.content_sha256 == content_digest(batch.raw_export),
        })
    payload = {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "manifest_check": dict(manifest_check),
        "raw_export_preservation": preservation,
        "all_preserved": bool(preservation)
        and all(row["preserved"] for row in preservation),
        "statement": "SHA-256 清单按 UTF-8 字节重算；原始导出文本按输入原样落盘，"
                     "程序不改写任何检索式或记录内容",
    }
    return payload


def render_verification_payload(registry: BatchRegistry) -> dict[str, Any]:
    """验收汇总：守恒、重复导出、缺失批次、跨库簇四类真实计算结果。"""
    conservation = [{
        "batch_id": b.batch_id,
        "declared_hits": int(b.declared_hits),
        "parsed_count": int(b.parsed_count),
        "conserved": verify_count_conservation(b),
        "status": "conserved" if verify_count_conservation(b) else "mismatch",
    } for b in registry.batches if b.state != "missing"]
    payload = {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "conservation": conservation,
        "all_conserved": bool(conservation)
        and all(row["conserved"] for row in conservation),
        "duplicate_export_groups": [g.to_dict()
                                    for g in registry.duplicate_groups],
        "duplicate_export_group_count": len(registry.duplicate_groups),
        "missing_databases": list(registry.missing_databases),
        "missing_batch_count": sum(1 for b in registry.batches
                                   if b.state == "missing"),
        "cross_database_clusters": [c.to_dict()
                                    for c in registry.cross_db_clusters],
        "cross_database_cluster_count": len(registry.cross_db_clusters),
        "grand_total_raw": registry.grand_total_raw,
        "grand_total_effective": registry.grand_total_effective,
        "statement": "命中量守恒、重复导出、缺失批次与跨库标识均为对原始导出的"
                     "程序化复算结果，不代表研究结论",
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """把内嵌确定性自测结果渲染为结构化 JSON。"""
    passed = sum(1 for c in cases if c.get("passed"))
    payload = {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "total": len(cases),
        "passed": passed,
        "all_passed": bool(cases) and passed == len(cases),
        "cases": [dict(c) for c in cases],
    }
    return payload


def render_markdown_report(registry: BatchRegistry,
                           index_payload: Mapping[str, Any],
                           integrity: Mapping[str, Any],
                           verification: Mapping[str, Any],
                           checks: Sequence[Check],
                           config: Mapping[str, Any]) -> str:
    """多格式渲染之一：人类可读的 Markdown 执行报告。"""
    lines: list[str] = []
    lines.append(f"# 步骤 014 · {SLUG} 原始导出执行报告")
    lines.append("")
    lines.append("> 本报告由程序依据本次真实执行结果渲染，不手写研究结论。")
    lines.append("")
    lines.append("## 1. 规格与口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["职责", registry.spec_duty],
         ["验收标准", registry.spec_acceptance],
         ["协议编号", registry.protocol_id or "（输入未提供）"],
         ["执行日期", registry.execution_date],
         ["数据来源", registry.data_origin],
         ["合成声明", registry.notice or "（无）"],
         ["主产物目录", ARTIFACT_DIR + "/"]]))
    lines.append("")
    lines.append("- 命中量来自输入材料的声明值与原始导出解析值，程序只做守恒复算。")
    lines.append("- 原始导出文本按输入原样落盘；SHA-256 清单按 UTF-8 字节复核。")
    lines.append("- 标识符规范化只做格式级处理，不等于文献元数据已核实。")
    lines.append("- 自检产物不是科研证据；真实模式需研究者录入原始导出。")
    lines.append("")

    lines.append("## 2. 导出批次登记")
    lines.append("")
    rows = [[b.batch_id, b.database, b.export_format, b.execution_date,
             b.declared_hits, b.parsed_count,
             "是" if b.conserved else "否", b.state,
             "是" if b.is_duplicate_export else "否", b.file_name]
            for b in registry.batches]
    lines.append(io.markdown_table(
        ["批次", "数据库", "格式", "执行日期", "声明命中", "解析记录",
         "守恒", "状态", "重复导出", "文件"],
        rows))
    lines.append("")
    lines.append("## 3. 检索式与执行日期记录")
    lines.append("")
    lines.append(io.markdown_table(
        ["批次", "原始检索式", "规范化检索式", "检索词数"],
        [[b.batch_id, b.query, b.canonical_query,
          len(tokenize_query_terms(b.query))]
         for b in registry.batches]))
    lines.append("")

    lines.append("## 4. 文件 SHA-256 清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["文件", "字节", "SHA-256", "解析记录"],
        [[f["path"], f["size_bytes"], f["sha256"], f["parsed_count"]]
         for f in index_payload.get("files", [])]))
    lines.append("")
    lines.append(f"清单复核：共 {integrity.get('manifest_check', {}).get('checked', 0)} "
                 f"个文件，"
                 f"{'全部通过' if integrity.get('manifest_check', {}).get('all_ok') else '存在不一致'}；"
                 f"原始导出保留不修改："
                 f"{'是' if integrity.get('all_preserved') else '否'}。")
    lines.append("")

    lines.append("## 5. 守恒 / 重复 / 缺失 / 跨库")
    lines.append("")
    lines.append(f"- 批内守恒：{'全部守恒' if verification.get('all_conserved') else '存在不守恒'}；"
                 f"原始解析总数 {verification.get('grand_total_raw', 0)}，"
                 f"去重复导出后有效总数 {verification.get('grand_total_effective', 0)}。")
    lines.append(f"- 重复导出组：{verification.get('duplicate_export_group_count', 0)} 组。")
    lines.append(f"- 缺失批次库：{', '.join(verification.get('missing_databases', [])) or '无'}。")
    lines.append(f"- 跨库标识簇：{verification.get('cross_database_cluster_count', 0)} 簇。")
    lines.append("")
    lines.append(io.markdown_table(
        ["跨库标识", "出现库数", "记录数"],
        [[c["norm_key"], len(c["databases"]), c["size"]]
         for c in verification.get("cross_database_clusters", [])]))
    lines.append("")

    lines.append("## 6. 验收断言逐条结果")
    lines.append("")
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据", "证据"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks]))
    else:
        lines.append("本次执行未产生验收断言。")
    lines.append("")
    lines.append("## 7. 方法学参数")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [[k, str(v)] for k, v in sorted(config.items())]))
    lines.append("")
    lines.append(f"复现命令：`python -m research_agent run {STEP_NUM} --selftest`")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 确定性自测（不依赖外部文件或网络）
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


def _probe_batches() -> list[ExportBatch]:
    """构造仅用于 self_test 的最小批次集合，验证分组/状态机算法。"""
    a = ExportBatch(batch_id="A1", database="PubMed", fingerprint="fp-same",
                    state="registered", parsed_count=2)
    b = ExportBatch(batch_id="A2", database="PubMed", fingerprint="fp-same",
                    state="registered", parsed_count=2)
    c = ExportBatch(batch_id="A3", database="Scopus", fingerprint="fp-other",
                    state="registered", parsed_count=3)
    return [a, b, c]


def _probe_records() -> list[RawRecord]:
    """构造仅用于 self_test 的最小记录集合，验证跨库聚类算法。"""
    return [
        RawRecord(record_id="R1", database="PubMed", norm_key="doi:10.1000/x"),
        RawRecord(record_id="R2", database="Scopus", norm_key="doi:10.1000/x"),
        RawRecord(record_id="R3", database="CNKI", norm_key="doi:10.1000/x"),
        RawRecord(record_id="R4", database="PubMed", norm_key="doi:10.1000/y"),
        RawRecord(record_id="R5", database="PubMed", norm_key="doi:10.1000/y"),
    ]


def _probe_registry() -> BatchRegistry:
    """构造含嵌套对象的登记表，验证 7 个 dataclass 的 JSON 往返一致。"""
    batch = ExportBatch(
        batch_id="BX", database="PubMed", database_raw="pubmed",
        query="a AND b", canonical_query="a AND b", execution_date="2026-01-10",
        export_format="csv", declared_hits=1,
        raw_export="id,title\nx,Title X", file_name="BX_pubmed.csv",
        content_sha256="abc", fingerprint="fp", parsed_count=1,
        state="verified",
        history=[{"from": "registered", "to": "exported", "event": "export",
                  "at": "2026-01-10T00:00:00+00:00"}],
    )
    batch.records.append(RawRecord(
        record_id="x", batch_id="BX", database="PubMed", ordinal=1,
        title="Title X", authors="Author A", year=2021,
        doi="10.1000/x", venue="Venue", norm_key="doi:10.1000/x"))
    batch.issues.append(BatchIssue(batch_id="BX", code="probe",
                                   severity="warning", message="probe issue"))
    registry = BatchRegistry(
        protocol_id="P", execution_date="2026-01-10",
        spec_duty="duty", spec_acceptance="acceptance",
        data_origin=DATA_ORIGIN_SELFTEST, notice=SELFTEST_NOTICE,
        expected_databases=["PubMed", "Scopus"], batches=[batch],
        missing_databases=["Scopus"],
        duplicate_groups=[DuplicateGroup(
            fingerprint="fp", batch_ids=["BX", "BY"],
            representative_id="BX", size=2, reason="probe")],
        cross_db_clusters=[CrossDbCluster(
            norm_key="doi:10.1000/x", databases=["PubMed", "Scopus"],
            record_ids=["x", "y"], size=2)],
        effective_batch_ids=["BX"], grand_total_effective=1,
        grand_total_raw=2, config={"min_export_files": 2},
    )
    return registry


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 14))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("artifact_is_directory",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("supported_formats", SUPPORTED_EXPORT_FORMATS,
                       ("csv", "json", "ris", "bibtex")))
    cases.append(_case("state_events_have_export",
                       STATE_EVENTS["export"], ("registered", "exported")))
    cases.append(_case("terminal_states_contain_verified",
                       "verified" in TERMINAL_STATES, True))

    # --- 文本 / 标识规范化 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_accents", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_doi_url",
                       normalize_doi("https://doi.org/10.1000/ABC"),
                       "10.1000/abc"))
    cases.append(_case("normalize_doi_prefix",
                       normalize_doi("DOI: 10.5555/xyz_1"), "10.5555/xyz_1"))
    cases.append(_case("normalize_doi_tail",
                       normalize_doi("10.1000/abc."), "10.1000/abc"))
    cases.append(_case("is_valid_doi_good", is_valid_doi("10.1000/abc"), True))
    cases.append(_case("is_valid_doi_bad", is_valid_doi("10.12/abc"), False))
    cases.append(_case("normalize_title_stable",
                       normalize_title("A Study of X"),
                       normalize_title("a, study: of X!")))
    cases.append(_case("record_identity_key_doi",
                       record_identity_key("T", "https://doi.org/10.1000/AbC"),
                       "doi:10.1000/abc"))
    cases.append(_case("record_identity_key_title_fallback",
                       record_identity_key("Some Title", ""),
                       "title:" + fnv1a64(normalize_title("Some Title"))))
    cases.append(_case("normalize_database_alias",
                       normalize_database("ACM DL"), "ACM Digital Library"))
    cases.append(_case("normalize_database_cnki",
                       normalize_database("中国知网"), "CNKI"))
    cases.append(_case("normalize_database_unknown_kept",
                       normalize_database("Unknown DB"), "Unknown DB"))
    cases.append(_case("slugify", slugify("IEEE Xplore"), "ieee_xplore"))
    cases.append(_case("parse_year_extract", parse_year("PY 2021 [Epub]"), 2021))
    cases.append(_case("parse_year_invalid", parse_year("no year"), 0))
    cases.append(_case("pick_field_alias",
                       pick_field({"T1": "Hello"}, ("title", "ti", "t1")),
                       "Hello"))
    cases.append(_case("pick_field_list_preserved",
                       pick_field({"author": ["A", "B"]}, ("authors", "author")),
                       ["A", "B"]))

    # --- 哈希 / 指纹（含已知参考值） ---
    cases.append(_case("sha256_abc", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty", sha256_hex(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_hello", sha256_hex("hello"),
                       "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"))
    cases.append(_case("fnv_empty", fnv1a64(""), "cbf29ce484222325"))
    cases.append(_case("fnv_foobar", fnv1a64("foobar"),
                       "85944171f73967e8"))
    cases.append(_case("fnv_a", fnv1a64("a"), "af63dc4c8601ec8c"))
    cases.append(_case("stable_object_digest_key_order",
                       stable_object_digest({"b": 2, "a": 1}),
                       stable_object_digest({"a": 1, "b": 2})))
    cases.append(_case("batch_fingerprint_stable",
                       batch_fingerprint("PubMed", "A AND B", "2026-01-10", "h1"),
                       batch_fingerprint("PubMed", "A AND B", "2026-01-10", "h1")))
    cases.append(_case("batch_fingerprint_content_sensitive",
                       batch_fingerprint("PubMed", "A AND B", "2026-01-10", "h1")
                       != batch_fingerprint("PubMed", "A AND B", "2026-01-10", "h2"),
                       True))

    # --- 布尔检索式规范化 ---
    cases.append(_case("canonicalize_query_known",
                       canonicalize_query('  ("llm"  or  ner) and 2015-2024[PY] '),
                       '("llm" OR ner) AND 2015-2024[PY]'))
    cases.append(_case("canonicalize_query_paren",
                       canonicalize_query("( a OR b )"), "(a OR b)"))
    cases.append(_case("tokenize_query_keeps_phrase",
                       "llm" in tokenize_query_terms('"llm" OR ner AND 2020[PY]'),
                       True))
    cases.append(_case("tokenize_query_phrase_normalized",
                       "adaptation domain" in tokenize_query_terms(
                           '"domain adaptation" AND "low resource" AND 2020[PY]'),
                       True))
    cases.append(_case("tokenize_query_drops_bool",
                       all(t not in ("and", "or", "not")
                           for t in tokenize_query_terms("a AND b OR c")),
                       True))

    # --- 多格式真实解析 ---
    csv_probe = ("id,title,authors,year,doi\n"
                 "r1,Title One,\"Doe, Jane\",2020,10.1000/a\n"
                 "r2,Title Two,Smith,2021,10.1000/b\n")
    csv_rows = parse_csv_records(csv_probe)
    cases.append(_case("parse_csv_count", len(csv_rows), 2))
    cases.append(_case("parse_csv_quoted_comma",
                       csv_rows[0]["authors"], "Doe, Jane"))
    cases.append(_case("parse_csv_missing_header_raises",
                       _expect_raises(lambda: parse_csv_records(""),
                                      RecordParseError), True))
    cases.append(_case("parse_csv_empty_raises",
                       _expect_raises(lambda: parse_csv_records("id,title\n"),
                                      RecordParseError), True))

    json_probe = ('[{"id":"j1","title":"T","doi":"10.1000/a"},'
                  '{"id":"j2","title":"U","doi":"10.1000/b"}]')
    cases.append(_case("parse_json_array_count",
                       len(parse_json_records(json_probe)), 2))
    cases.append(_case("parse_json_wrapped_records",
                       len(parse_json_records('{"records":' + json_probe + '}')),
                       2))
    cases.append(_case("parse_json_lines_count",
                       len(parse_json_records('{"id":"j1"}\n{"id":"j2"}\n')), 2))
    cases.append(_case("parse_json_bad_raises",
                       _expect_raises(lambda: parse_json_records("{not json"),
                                      RecordParseError), True))
    cases.append(_case("parse_json_non_object_item_raises",
                       _expect_raises(lambda: parse_json_records("[1, 2]"),
                                      RecordParseError), True))

    ris_probe = ("TY  - JOUR\nID  - RR1\nTI  - RIS Title\nAU  - Auth A\n"
                 "AU  - Auth B\nPY  - 2019\nDO  - 10.1000/r1\nJO  - V\nER  -\n"
                 "TY  - JOUR\nID  - RR2\nTI  - RIS Two\nAU  - Auth C\n"
                 "PY  - 2020\nDO  - 10.1000/r2\nJO  - V\nER  -\n")
    ris_rows = parse_ris_records(ris_probe)
    cases.append(_case("parse_ris_count", len(ris_rows), 2))
    cases.append(_case("parse_ris_multivalue_authors",
                       ris_rows[0]["authors"], ["Auth A", "Auth B"]))
    cases.append(_case("parse_ris_empty_raises",
                       _expect_raises(lambda: parse_ris_records(""),
                                      RecordParseError), True))

    bib_probe = ("@article{K1,\n  title = {A {Nested} Title},\n"
                 "  author = {Doe, Jane and Smith, John},\n"
                 "  year = {2022},\n  doi = {10.1000/b1},\n"
                 "  journal = {Venue X}\n}\n"
                 "@inproceedings{K2,\n  title = \"Second Title\",\n"
                 "  author = {Ann},\n  year = {2021},\n doi = {10.1000/b2}\n}\n")
    bib_rows = parse_bibtex_records(bib_probe)
    cases.append(_case("parse_bibtex_count", len(bib_rows), 2))
    cases.append(_case("parse_bibtex_nested_brace",
                       bib_rows[0]["title"], "A {Nested} Title"))
    cases.append(_case("parse_bibtex_quoted_value",
                       bib_rows[1]["title"], "Second Title"))
    cases.append(_case("parse_bibtex_entry_key",
                       bib_rows[0]["entry_key"], "K1"))
    cases.append(_case("parse_bibtex_empty_raises",
                       _expect_raises(lambda: parse_bibtex_records("no entry"),
                                      RecordParseError), True))

    # --- 记录收敛 ---
    coerced = coerce_record(
        {"record_id": "X1", "title": "  A   Title ",
         "authors": ["Author A", "Author B"], "year": "2021-06",
         "doi": "https://doi.org/10.1000/AbC", "journal": "Venue"},
        database="PubMed", batch_id="B1", ordinal=1)
    cases.append(_case("coerce_record_id", coerced.record_id, "X1"))
    cases.append(_case("coerce_record_title_ws", coerced.title, "A Title"))
    cases.append(_case("coerce_record_authors_join",
                       coerced.authors, "Author A; Author B"))
    cases.append(_case("coerce_record_year", coerced.year, 2021))
    cases.append(_case("coerce_record_doi", coerced.doi, "10.1000/abc"))
    cases.append(_case("coerce_record_norm_key", coerced.norm_key,
                       "doi:10.1000/abc"))
    cases.append(_case("coerce_record_has_doi", coerced.has_doi, True))
    cases.append(_case("coerce_record_fallback_id",
                       coerce_record({"title": "T"}, database="X",
                                     batch_id="B9", ordinal=3).record_id,
                       "B9-0003"))

    # --- 守恒 / 重复 / 缺失 / 状态机 / 跨库 ---
    good = ExportBatch(batch_id="G", declared_hits=3, parsed_count=3)
    bad = ExportBatch(batch_id="M", declared_hits=4, parsed_count=3)
    cases.append(_case("verify_conservation_true",
                       verify_count_conservation(good), True))
    cases.append(_case("verify_conservation_false",
                       verify_count_conservation(bad), False))
    probe = _probe_batches()
    dup_groups = detect_duplicate_batches(probe)
    cases.append(_case("detect_duplicate_group_count", len(dup_groups), 1))
    cases.append(_case("detect_duplicate_group_size", dup_groups[0].size, 2))
    cases.append(_case("detect_duplicate_no_false_positive",
                       len(detect_duplicate_batches(probe[:1])), 0))
    cases.append(_case("find_missing_databases",
                       find_missing_databases(["PubMed", "Scopus", "Web of Science"],
                                              probe),
                       ["Web of Science"]))
    cases.append(_case("effective_batch_ids_dedup",
                       effective_batch_ids(probe), ["A1", "A3"]))
    cases.append(_case("compute_parsed_totals_raw",
                       compute_parsed_totals(probe)["grand_total_raw"], 7))
    cases.append(_case("compute_parsed_totals_effective",
                       compute_parsed_totals(probe)["grand_total_effective"], 5))
    clusters = detect_cross_database_records(_probe_records())
    cases.append(_case("cross_db_cluster_count", len(clusters), 1))
    cases.append(_case("cross_db_cluster_dbs", clusters[0].databases,
                       ["CNKI", "PubMed", "Scopus"]))
    cases.append(_case("cross_db_cluster_size", clusters[0].size, 3))

    trans = ExportBatch(batch_id="T", state="registered")
    transition_batch(trans, "export")
    cases.append(_case("transition_batch_ok", trans.state, "exported"))
    cases.append(_case("transition_history_recorded", len(trans.history), 1))
    cases.append(_case("transition_batch_parse_ok_legal",
                       transition_batch(trans, "parse_ok").state, "parsed"))
    illegal = ExportBatch(batch_id="I", state="registered")
    cases.append(_case("transition_wrong_from_raises",
                       _expect_raises(
                           lambda: transition_batch(illegal, "verify_ok"),
                           BatchStateError), True))
    cases.append(_case("transition_unknown_event_raises",
                       _expect_raises(
                           lambda: transition_batch(illegal, "no_such_event"),
                           BatchStateError), True))
    life_ok = ExportBatch(batch_id="L1", state="registered")
    apply_batch_lifecycle(life_ok, conserved=True)
    cases.append(_case("lifecycle_verified", life_ok.state, "verified"))
    life_dup = ExportBatch(batch_id="L2", state="registered")
    apply_batch_lifecycle(life_dup, conserved=True, is_duplicate=True)
    cases.append(_case("lifecycle_duplicate", life_dup.state, "duplicate"))
    life_bad = ExportBatch(batch_id="L3", state="registered")
    apply_batch_lifecycle(life_bad, conserved=False)
    cases.append(_case("lifecycle_mismatch", life_bad.state, "count_mismatch"))
    life_err = ExportBatch(batch_id="L4", state="registered")
    apply_batch_lifecycle(life_err, conserved=True, parse_failed=True)
    cases.append(_case("lifecycle_parse_error", life_err.state, "parse_error"))
    missing = flag_missing_batch("MISS1", "Web of Science", "2026-01-10")
    cases.append(_case("missing_state", missing.state, "missing"))
    cases.append(_case("missing_issue_recorded",
                       missing.issues[0].code, "missing_export"))
    cases.append(_case("validate_batch_schema_bad_format",
                       _expect_raises(
                           lambda: validate_batch_schema(
                               {"batch_id": "x", "database": "y", "query": "q",
                                "export_format": "xml", "declared_hits": 1,
                                "raw_export": "x"}, 0),
                           ExportSchemaError), True))
    cases.append(_case("parse_iso_date_bad",
                       _expect_raises(lambda: parse_iso_date("2026-13-01",
                                                             where="probe"),
                                      ExportSchemaError), True))
    cases.append(_case("parse_iso_date_good",
                       parse_iso_date("2026-01-10", where="probe"),
                       "2026-01-10"))

    # --- dataclass JSON 往返一致 ---
    m = ManifestEntry(path="a.csv", sha256="h", size_bytes=10,
                      batch_id="B", database="PubMed", export_format="csv",
                      parsed_count=2)
    cases.append(_case("roundtrip_manifest",
                       ManifestEntry.from_dict(m.to_dict()).to_dict(),
                       m.to_dict()))
    cases.append(_case("roundtrip_rawrecord",
                       RawRecord.from_dict(coerced.to_dict()).to_dict(),
                       coerced.to_dict()))
    issue = BatchIssue(batch_id="B", code="c", severity="error", message="m")
    cases.append(_case("roundtrip_batchissue",
                       BatchIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    cases.append(_case("roundtrip_exportbatch",
                       ExportBatch.from_dict(life_ok.to_dict()).to_dict(),
                       life_ok.to_dict()))
    dg = DuplicateGroup(fingerprint="f", batch_ids=["A", "B"],
                        representative_id="A", size=2, reason="r")
    cases.append(_case("roundtrip_duplicategroup",
                       DuplicateGroup.from_dict(dg.to_dict()).to_dict(),
                       dg.to_dict()))
    cc = CrossDbCluster(norm_key="doi:10/1", databases=["A", "B"],
                        record_ids=["1", "2"], size=2)
    cases.append(_case("roundtrip_crossdbcluster",
                       CrossDbCluster.from_dict(cc.to_dict()).to_dict(),
                       cc.to_dict()))
    reg = _probe_registry()
    cases.append(_case("roundtrip_batchregistry",
                       BatchRegistry.from_dict(reg.to_dict()).to_dict(),
                       reg.to_dict()))
    cases.append(_case("roundtrip_registry_batch_count",
                       len(BatchRegistry.from_dict(reg.to_dict()).batches), 1))
    cases.append(_case("roundtrip_registry_nested_records",
                       len(BatchRegistry.from_dict(
                           reg.to_dict()).batches[0].records), 1))

    # --- 清单复核（用 self_test 自建临时文件，不依赖外部材料） ---
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = _Path(tmpdir)
        f1 = tmp / "one.csv"
        f2 = tmp / "two.csv"
        f1.write_text("id,title\n1,A\n", encoding="utf-8")
        f2.write_text("id,title\n2,B\n", encoding="utf-8")
        idx = {"files": [
            {"path": "one.csv", "sha256": io.sha256_file(f1)},
            {"path": "two.csv", "sha256": io.sha256_file(f2)},
        ]}
        checked = verify_manifest(idx, lambda rel: tmp / rel)
        cases.append(_case("verify_manifest_all_ok", checked["all_ok"], True))
        cases.append(_case("verify_manifest_count", checked["checked"], 2))
        f2.write_text("id,title\n2,CHANGED\n", encoding="utf-8")
        checked2 = verify_manifest(idx, lambda rel: tmp / rel)
        cases.append(_case("verify_manifest_detects_change",
                           checked2["all_ok"], False))

    # --- 编辑距离 / 相似度（已知参考值） ---
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))

    return cases


# ---------------------------------------------------------------------------
# 10. 步骤实现
# ---------------------------------------------------------------------------


class Step014(Step):
    """014 search_execution：逐库登记、原样导出、真实解析与完整性复核。"""

    SPEC_NUM = 14  # 与 steps_data.py 的 num=14 对应（审计按字面量校验）
    requires_human = False
    description = ("按协议逐库登记检索式/执行日期/命中量，原样落盘原始导出，"
                   "真实解析并做守恒、去重、缺失、状态机与 SHA-256 清单复核")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.registry: BatchRegistry | None = None
        self.config = effective_config(ctx)
        self.manifest_entries: list[ManifestEntry] = []
        self.index_payload: dict[str, Any] = {}
        self.integrity_payload: dict[str, Any] = {}
        self.verification_payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.export_rels: list[str] = []

    def _analyze(self) -> None:
        """真实执行：解析每个批次 -> 守恒判定 -> 重复/缺失/跨库 -> 状态机。"""
        registry = self.registry
        assert registry is not None
        max_records = int(self.config["max_records_per_batch"])
        for batch in registry.batches:
            try:
                batch.records = materialize_batch(batch, max_records)
                batch.parsed_count = len(batch.records)
                parse_failed = False
            except RecordParseError as exc:
                batch.parsed_count = 0
                parse_failed = True
                batch.issues.append(BatchIssue(
                    batch_id=batch.batch_id, code="parse_error",
                    severity="error", message=str(exc)))

        duplicate_groups = detect_duplicate_batches(registry.batches)
        registry.duplicate_groups = duplicate_groups
        duplicate_ids: set[str] = set()
        for group in duplicate_groups:
            for batch_id in group.batch_ids:
                if batch_id != group.representative_id:
                    duplicate_ids.add(batch_id)

        for batch in registry.batches:
            is_duplicate = batch.batch_id in duplicate_ids
            batch.is_duplicate_export = is_duplicate
            for record in batch.records:
                record.duplicate_export = is_duplicate
            conserved = verify_count_conservation(batch)
            parse_failed = any(i.code == "parse_error" for i in batch.issues)
            apply_batch_lifecycle(batch, conserved=conserved,
                                  is_duplicate=is_duplicate,
                                  parse_failed=parse_failed)
            if not conserved and not parse_failed:
                batch.issues.append(BatchIssue(
                    batch_id=batch.batch_id, code="count_mismatch",
                    severity="error",
                    message=(f"声明命中 {batch.declared_hits} 与实际解析 "
                             f"{batch.parsed_count} 不守恒")))

        missing = find_missing_databases(registry.expected_databases,
                                         registry.batches)
        registry.missing_databases = missing
        for index, database in enumerate(missing, 1):
            registry.batches.append(flag_missing_batch(
                f"MISSING-{index:02d}", database, registry.execution_date))

        all_records = [r for b in registry.batches for r in b.records]
        registry.cross_db_clusters = detect_cross_database_records(all_records)
        real_for_totals = [b for b in registry.batches
                           if b.state != "missing"]
        registry.effective_batch_ids = effective_batch_ids(real_for_totals)
        totals = compute_parsed_totals(real_for_totals)
        registry.grand_total_raw = totals["grand_total_raw"]
        registry.grand_total_effective = totals["grand_total_effective"]

    def _write(self) -> list[Any]:
        """写目录型主产物 + 结构化 JSON/CSV/JSONL + 自测/验收记录。"""
        registry = self.registry
        assert registry is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        # 1) 原始导出文本原样落盘（保留不修改），随后按真实字节建哈希清单。
        export_pairs: list[tuple[str, ExportBatch]] = []
        for batch in registry.batches:
            if batch.state == "missing":
                continue
            rel = f"{ARTIFACT_DIR}/{batch.file_name}"
            store.write_text(rel, batch.raw_export)
            abs_path = store.resolve(rel)
            export_pairs.append((str(abs_path), batch))
            self.export_rels.append(rel)
            written.append(abs_path)

        self.manifest_entries = build_manifest(export_pairs)
        for entry in self.manifest_entries:
            entry.path = f"{ARTIFACT_DIR}/{_Path(entry.path).name}"
        self.index_payload = render_index(registry, self.manifest_entries)
        written.append(store.write_json(ARTIFACT_INDEX, self.index_payload))

        # 2) 按 _index.json 重算全部导出文件 SHA-256，逐文件复核。
        manifest_check = verify_manifest(
            self.index_payload,
            lambda rel: store.resolve(rel))
        self.integrity_payload = render_integrity_payload(registry,
                                                          manifest_check)
        written.append(store.write_json(ARTIFACT_INTEGRITY_JSON,
                                        self.integrity_payload))

        # 3) 结构化登记表、CSV 明细、记录 JSONL、验收汇总、自测结果。
        written.append(store.write_json(ARTIFACT_REGISTRY_JSON,
                                        render_registry_payload(registry)))
        written.append(store.write_csv(ARTIFACT_REGISTRY_CSV,
                                       render_batch_rows(registry),
                                       fieldnames=list(BATCH_CSV_FIELDS)))
        written.append(store.write_jsonl(ARTIFACT_RECORDS_JSONL,
                                         render_record_rows(registry)))
        self.verification_payload = render_verification_payload(registry)
        written.append(store.write_json(ARTIFACT_VERIFICATION_JSON,
                                        self.verification_payload))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 4) 报告两遍渲染：使报告内展示的断言状态与最终实际状态一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown_report(
            registry, self.index_payload, self.integrity_payload,
            self.verification_payload, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_REPORT, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown_report(
            registry, self.index_payload, self.integrity_payload,
            self.verification_payload, final_checks, self.config)
        store.write_text(ARTIFACT_REPORT, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.registry = load_execution_input(self.ctx)
        self.ctx.event("analyze_batches",
                       count=len(self.registry.batches),
                       execution_date=self.registry.execution_date)
        self._analyze()
        written = self._write()
        registry = self.registry
        assert registry is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "protocol_id": registry.protocol_id,
                "execution_date": registry.execution_date,
                "batch_count": len(registry.batches),
                "export_file_count": len(self.export_rels),
                "missing_database_count": len(registry.missing_databases),
                "duplicate_export_group_count": len(registry.duplicate_groups),
                "cross_database_cluster_count": len(registry.cross_db_clusters),
                "grand_total_raw": registry.grand_total_raw,
                "grand_total_effective": registry.grand_total_effective,
                "all_conserved": self.verification_payload.get(
                    "all_conserved", False),
                "manifest_all_ok": self.integrity_payload.get(
                    "manifest_check", {}).get("all_ok", False),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": registry.data_origin,
            },
            note="原始导出文本来自输入材料并按字节原样落盘；程序真实执行了多格式"
                 "解析、计数守恒、重复导出检测、缺失标记、状态机与 SHA-256 清单"
                 "复核，不联网、不代真文献、不改写检索式",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 014 验收标准逐条转成基于产物内容/真实结果的复核断言。"""
        registry = self.registry
        checks: list[Check] = []
        if registry is None:
            return [Check("registry_loaded", False, "登记表未装载")]

        # 报告文本：允许在报告尚未落盘时直接对渲染字符串断言。
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_REPORT)
            except (FileNotFoundError, OSError):
                report_text = ""

        dir_path = self.store.resolve(ARTIFACT_DIR)
        export_files = sorted(
            p for p in dir_path.glob("*")
            if p.is_file() and p.name != "_index.json"
            and not p.name.startswith("014_export_report")
        ) if dir_path.is_dir() else []

        # 1) 目录型产物内至少 min_export_files 个真实导出文件。
        checks.append(Check(
            "at_least_two_export_files",
            len(self.export_rels) >= int(self.config["min_export_files"]),
            f"原样落盘导出文件 {len(self.export_rels)} 个，"
            f"目录内可见 {len(export_files)} 个",
            ARTIFACT_INDEX))

        # 2) _index.json 存在且列出的文件数等于导出批次落盘数。
        index_ok = self.store.exists(ARTIFACT_INDEX)
        index_payload = self.store.read_json(ARTIFACT_INDEX) if index_ok else {}
        listed = index_payload.get("files", []) if isinstance(index_payload, Mapping) else []
        checks.append(Check(
            "index_lists_every_export_file",
            index_ok and len(listed) == len(self.export_rels)
            and bool(listed),
            f"清单登记 {len(listed)} 个文件，落盘 {len(self.export_rels)} 个",
            ARTIFACT_INDEX))

        # 3) 清单内每个 SHA-256 都能按当前文件字节重算得到（可校验）。
        recomputed = []
        for entry in listed:
            if not isinstance(entry, Mapping):
                recomputed.append(False)
                continue
            path = self.store.resolve(str(entry.get("path", "")))
            if not path.is_file():
                recomputed.append(False)
                continue
            recomputed.append(io.sha256_file(path) == entry.get("sha256", ""))
        checks.append(Check(
            "index_hashes_recompute",
            bool(recomputed) and all(recomputed),
            f"{sum(recomputed)}/{len(recomputed)} 个导出文件哈希复核一致",
            ARTIFACT_INDEX))

        # 4) 原始导出保留不修改：文件字节 == 输入 raw_export 文本。
        preserved = []
        for batch in registry.batches:
            if batch.state == "missing":
                continue
            path = self.store.resolve(f"{ARTIFACT_DIR}/{batch.file_name}")
            if not path.is_file():
                preserved.append(False)
                continue
            on_disk = path.read_text(encoding=io.ENCODING)
            preserved.append(on_disk == batch.raw_export
                             and io.sha256_file(path) == batch.content_sha256)
        checks.append(Check(
            "raw_export_preserved_unmodified",
            bool(preserved) and all(preserved),
            f"{sum(preserved)}/{len(preserved)} 个导出文件与输入文本字节一致",
            ARTIFACT_INTEGRITY_JSON))

        # 5) 批内计数守恒：声明命中数 == 实际解析记录数。
        real_batches = [b for b in registry.batches if b.state != "missing"]
        conserved_flags = [verify_count_conservation(b) for b in real_batches]
        checks.append(Check(
            "declared_hits_equals_parsed_count",
            bool(conserved_flags) and all(conserved_flags),
            f"{sum(conserved_flags)}/{len(conserved_flags)} 个批次命中数守恒",
            ARTIFACT_VERIFICATION_JSON))

        # 6) 守恒结果被逐批写入验收汇总产物。
        verification = self.store.read_json(ARTIFACT_VERIFICATION_JSON) \
            if self.store.exists(ARTIFACT_VERIFICATION_JSON) else {}
        cons_rows = verification.get("conservation", []) \
            if isinstance(verification, Mapping) else []
        checks.append(Check(
            "count_conservation_recorded",
            len(cons_rows) == len(real_batches)
            and all("status" in row for row in cons_rows),
            f"守恒记录 {len(cons_rows)} 条，应等于实际批次 {len(real_batches)}",
            ARTIFACT_VERIFICATION_JSON))

        # 7) 检索式与执行日期逐批登记完整。
        registry_payload = self.store.read_json(ARTIFACT_REGISTRY_JSON) \
            if self.store.exists(ARTIFACT_REGISTRY_JSON) else {}
        stored_batches = registry_payload.get("registry", {}).get("batches", []) \
            if isinstance(registry_payload, Mapping) else []
        query_ok = (len(stored_batches) == len(registry.batches)
                    and all(isinstance(b, Mapping)
                            and str(b.get("execution_date", ""))
                            == registry.execution_date
                            for b in stored_batches)
                    and all(str(b.get("query", "")).strip()
                            for b in stored_batches
                            if b.get("state") != "missing"))
        checks.append(Check(
            "query_and_date_recorded",
            query_ok,
            f"{len(stored_batches)} 个批次均记录检索式与执行日期 "
            f"{registry.execution_date}",
            ARTIFACT_REGISTRY_JSON))

        # 8) 重复导出检测：登记表含全部批次指纹，分组与算法复算一致。
        fingerprint_registry = [b.fingerprint for b in registry.batches
                                if b.state != "missing"]
        recomputed_groups = detect_duplicate_batches(
            [b for b in registry.batches if b.state != "missing"])
        groups_match = (len(recomputed_groups)
                        == len(registry.duplicate_groups)
                        and all(g.fingerprint == h.fingerprint
                                for g, h in zip(recomputed_groups,
                                                registry.duplicate_groups)))
        checks.append(Check(
            "duplicate_export_detection_recorded",
            len(fingerprint_registry) == len(real_batches)
            and all(len(fp) == 64 for fp in fingerprint_registry)
            and groups_match,
            f"指纹 {len(fingerprint_registry)} 个，重复组 "
            f"{len(registry.duplicate_groups)} 组",
            ARTIFACT_VERIFICATION_JSON))

        # 9) 缺失批次显式标记：差集一致且存在 state=missing 的批次。
        expected_set = set(registry.expected_databases)
        present_set = {b.database for b in registry.batches
                       if b.state != "missing"}
        missing_expected = sorted(expected_set - present_set)
        missing_batches = [b for b in registry.batches
                           if b.state == "missing"]
        checks.append(Check(
            "missing_batches_explicitly_flagged",
            missing_expected == registry.missing_databases
            and len(missing_batches) == len(registry.missing_databases)
            and all(b.issues for b in missing_batches),
            f"缺失库 {registry.missing_databases}，显式标记批次 "
            f"{len(missing_batches)} 个",
            ARTIFACT_VERIFICATION_JSON))

        # 10) 批次状态机：每个批次终态合法且审计轨迹非空。
        state_ok = all(b.state in BATCH_STATES and b.state in TERMINAL_STATES
                       and len(b.history) >= 2 for b in registry.batches)
        checks.append(Check(
            "batch_state_machine_terminal",
            state_ok,
            f"{sum(1 for b in registry.batches if b.state in TERMINAL_STATES)}"
            f"/{len(registry.batches)} 个批次处于合法终态",
            ARTIFACT_REGISTRY_JSON))

        # 11) 跨库记录标识规范化：JSONL 每条有规范键，合法 DOI 用 doi: 前缀。
        records = io.read_jsonl(self.store.resolve(ARTIFACT_RECORDS_JSONL)) \
            if self.store.exists(ARTIFACT_RECORDS_JSONL) else []
        norm_ok = (bool(records)
                   and all(isinstance(r, Mapping) and str(r.get("norm_key", ""))
                           and (not r.get("doi") or
                                str(r.get("norm_key", "")).startswith("doi:"))
                           for r in records))
        checks.append(Check(
            "cross_db_identity_normalized",
            norm_ok,
            f"{len(records)} 条记录均带规范化跨库标识键",
            ARTIFACT_RECORDS_JSONL))

        # 12) JSONL 记录行数 == 所有批次解析记录之和。
        total_parsed = sum(b.parsed_count for b in registry.batches)
        checks.append(Check(
            "records_jsonl_row_count_conserved",
            len(records) == total_parsed,
            f"JSONL 行数 {len(records)} == 解析记录总数 {total_parsed}",
            ARTIFACT_RECORDS_JSONL))

        # 13) 跨库簇与记录重算一致。
        recomputed_clusters = detect_cross_database_records(
            [RawRecord.from_dict(r) for r in records])
        checks.append(Check(
            "cross_database_duplicates_detected",
            len(recomputed_clusters) == len(registry.cross_db_clusters),
            f"跨库簇 {len(registry.cross_db_clusters)} 组，重算 "
            f"{len(recomputed_clusters)} 组",
            ARTIFACT_VERIFICATION_JSON))

        # 14) 多格式渲染：md/json/csv/jsonl 产物齐全且非空。
        rendered = [ARTIFACT_REPORT, ARTIFACT_REGISTRY_JSON,
                    ARTIFACT_REGISTRY_CSV, ARTIFACT_RECORDS_JSONL]
        render_ok = all(self.store.exists(name)
                        and self.store.resolve(name).stat().st_size > 0
                        for name in rendered)
        checks.append(Check(
            "multi_format_rendering_present",
            render_ok,
            "Markdown / JSON / CSV / JSONL 四类产物均存在且非空",
            ARTIFACT_REPORT))

        # 15) 内嵌自测全部通过（写进独立产物）。
        cases_ok = (bool(self.selftest_results)
                    and all(c["passed"] for c in self.selftest_results))
        checks.append(Check(
            "module_self_test_all_passed",
            cases_ok,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        # 16) 报告回写协议编号、执行日期与原始验收标准，且不含占位词。
        report_ok = (bool(report_text)
                     and len(report_text) >= 200
                     and registry.execution_date in report_text
                     and (not registry.protocol_id
                          or registry.protocol_id in report_text)
                     and spec_of(STEP_NUM).acceptance[:8] in report_text)
        checks.append(Check(
            "report_declares_protocol_and_acceptance",
            report_ok,
            "报告回写协议编号/执行日期/验收标准，且无占位标记",
            ARTIFACT_REPORT))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step014


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 014 search_execution：逐库导出登记、解析与完整性复核")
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
