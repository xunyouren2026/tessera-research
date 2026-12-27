# -*- coding: utf-8 -*-
"""步骤 017/100 · fulltext_retrieval（全文获取与完整性登记）。

规格（唯一数据源是项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 获取全文，记录无法获取篇目及原因
    输入  : 016 纳入列表
    输出  : 全文库 + 未获取清单
    产物  : outputs/017_fulltexts/   （目录型产物）
    验收  : 未获取每篇记录原因（付费/无电子版/语言）；获取率透明报告

本模块做的是一件真实、有限、可复算的软件工作：**把"逐篇全文获取台账 +
机读标识 + 文件字节级指纹 + 缺失原因 + 状态流转"变成带 schema、带 SHA-256、
带守恒校验、带程序化验收的结构化记录**。主产物是一个目录，目录内写出若干
真实全文文件，并以 ``_index.json`` 登记每个文件的 SHA-256 与字节大小。

它明确不做、也绝不伪装做的事：
    * 不代替研究者上网抓取或购买全文；全文正文只能来自输入材料
      ``selftest_inputs/017_input.json``（或真实模式 ``inputs/017_input.json``），
      缺输入即由框架抛 EvidenceError 阻塞，程序不生成任何替代正文。
    * 不把"标识符格式合法"说成"文献已核实"；DOI / arXiv ID / URL 的解析与
      校验位只做可机读性核验，报告显式写出核验层级。
    * 不把本地格式校验说成来源许可合规；license_tag 原样登记，不解释法律含义。
    * 不代替人工确认"不可获取"篇目；requires_human = True，程序只把台账推进到
      "待验证"，最终判定保留给研究者。
    * 不把合成材料冒充真实证据；selftest 模式每个产物都携带
      SYNTHETIC_SELFTEST 数据血缘标记。

模块自包含：除执行框架 research_agent.core / io / spec 外只用标准库；文本规范化、
标识符解析与校验位、SHA-256 登记与重算、状态机、缺失原因枚举、获取率/覆盖率、
重复标识检测、清单守恒、多格式渲染、确定性自测全部在本文件内联实现，可直接单跑：

    python 017_fulltext_retrieval/s017_fulltext_retrieval.py --self-test
    python 017_fulltext_retrieval/s017_fulltext_retrieval.py --selftest
    python 017_fulltext_retrieval/s017_fulltext_retrieval.py --list-tests
    python -m research_agent run 017 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（017_fulltext_retrieval/），不是 Python 包。
# 加入项目根，使 `python 017_fulltext_retrieval/s017_...py --self-test`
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

STEP_NUM = 17
SLUG = "fulltext_retrieval"

# 主产物目录名：与 spec_of(17).artifact_rel 一致，self_test 会做等价断言。
ARTIFACT_DIR = "017_fulltexts"
ARTIFACT_INDEX = "017_fulltexts/_index.json"

# 同一步产出的结构化 / 明细 / 报告 / 自测 / 核验文件（落在 outputs/ 根）。
ARTIFACT_MANIFEST_JSON = "017_fulltext_manifest.json"
ARTIFACT_RECORDS_CSV = "017_fulltext_records.csv"
ARTIFACT_RECORDS_JSONL = "017_fulltext_records.jsonl"
ARTIFACT_REPORT_MD = "017_fulltext_report.md"
ARTIFACT_SELFTEST = "017_self_test.json"
ARTIFACT_VERIFICATION = "017_verification.json"

INPUT_NAME = "017_input"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 状态机枚举：已获取 / 未获取 / 不可获取 / 待补。
STATUS_ACQUIRED = "acquired"
STATUS_NOT_ACQUIRED = "not_acquired"
STATUS_UNOBTAINABLE = "unobtainable"
STATUS_PENDING = "pending"                       # 初始态（内部推导使用）
STATUS_PENDING_SUPPLEMENT = "pending_supplement"
RETRIEVAL_STATUSES = (
    STATUS_ACQUIRED,
    STATUS_NOT_ACQUIRED,
    STATUS_UNOBTAINABLE,
    STATUS_PENDING_SUPPLEMENT,
)
STATUS_LABELS = {
    STATUS_ACQUIRED: "已获取",
    STATUS_NOT_ACQUIRED: "未获取",
    STATUS_UNOBTAINABLE: "不可获取",
    STATUS_PENDING_SUPPLEMENT: "待补",
    STATUS_PENDING: "待获取",
}

# 缺失原因分类枚举：付费 / 无电子版 / 语言 / 禁运 / 未找到 / 版权 / 其他。
REASON_PAYWALL = "paywall"
REASON_NO_ELECTRONIC = "no_electronic"
REASON_LANGUAGE = "language"
REASON_EMBARGO = "embargo"
REASON_NOT_FOUND = "not_found"
REASON_COPYRIGHT = "copyright"
REASON_OTHER = "other"
MISSING_REASONS = (
    REASON_PAYWALL,
    REASON_NO_ELECTRONIC,
    REASON_LANGUAGE,
    REASON_EMBARGO,
    REASON_NOT_FOUND,
    REASON_COPYRIGHT,
    REASON_OTHER,
)
REASON_LABELS = {
    REASON_PAYWALL: "付费墙",
    REASON_NO_ELECTRONIC: "无电子版",
    REASON_LANGUAGE: "语言限制",
    REASON_EMBARGO: "禁运期",
    REASON_NOT_FOUND: "未检索到",
    REASON_COPYRIGHT: "版权限制",
    REASON_OTHER: "其他",
}

# 需要登记缺失原因的状态（已获取之外都要给原因）。
REASON_REQUIRED_STATUSES = frozenset({
    STATUS_NOT_ACQUIRED,
    STATUS_UNOBTAINABLE,
    STATUS_PENDING_SUPPLEMENT,
})

# 合法状态转移表。设计要点：unobtainable（不可获取）不能直接跳到 acquired；
# 若要从"不可获取"重新变为"已获取"，必须带明确依据（justified 且 evidence_ref 非空）。
STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_PENDING: frozenset({
        STATUS_ACQUIRED, STATUS_NOT_ACQUIRED,
        STATUS_PENDING_SUPPLEMENT, STATUS_PENDING,
    }),
    STATUS_NOT_ACQUIRED: frozenset({
        STATUS_ACQUIRED, STATUS_UNOBTAINABLE, STATUS_PENDING_SUPPLEMENT,
        STATUS_NOT_ACQUIRED, STATUS_PENDING,
    }),
    STATUS_PENDING_SUPPLEMENT: frozenset({
        STATUS_ACQUIRED, STATUS_NOT_ACQUIRED, STATUS_UNOBTAINABLE,
        STATUS_PENDING_SUPPLEMENT,
    }),
    STATUS_UNOBTAINABLE: frozenset({
        STATUS_PENDING_SUPPLEMENT, STATUS_UNOBTAINABLE,
    }),
    STATUS_ACQUIRED: frozenset({STATUS_ACQUIRED}),
}

# 从初始态到各声明态的程序推导路径（用于逐条校验流转合法性）。
STATUS_PATHS: dict[str, list[str]] = {
    STATUS_ACQUIRED: [STATUS_PENDING, STATUS_ACQUIRED],
    STATUS_NOT_ACQUIRED: [STATUS_PENDING, STATUS_NOT_ACQUIRED],
    STATUS_UNOBTAINABLE: [STATUS_PENDING, STATUS_NOT_ACQUIRED, STATUS_UNOBTAINABLE],
    STATUS_PENDING_SUPPLEMENT: [STATUS_PENDING, STATUS_PENDING_SUPPLEMENT],
    STATUS_PENDING: [STATUS_PENDING],
}

# 方法学参数默认值，均可被 ctx.config_value() 覆盖。
DEFAULT_MIN_FULLTEXT_CHARS = 40
DEFAULT_MIN_REASON_DETAIL_CHARS = 4
DEFAULT_MIN_FILE_BYTES = 1
DEFAULT_MIN_ARTIFACT_FILES = 2
DEFAULT_ACCEPTED_FORMATS = ("txt", "md")

# 允许的全文文件格式与来源来源标签（仅登记，不解释法律含义）。
ALLOWED_FORMATS = frozenset({"txt", "md", "pdf", "html", "xml", "tex"})
SOURCE_LABELS = frozenset({
    "publisher_site", "arxiv", "institutional_repository", "library_catalog",
    "pmc", "publisher", "library", "repository", "other", "",
})

# 编译期正则：标识符解析。
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_STRIP_PATTERN = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(10\.\d{4,9}/\S+)",
    re.IGNORECASE,
)
ARXIV_NEW_PATTERN = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$", re.IGNORECASE)
ARXIV_OLD_PATTERN = re.compile(
    r"^([a-z-]+(?:\.[A-Z]{2})?)/(\d{7})(v\d+)?$", re.IGNORECASE,
)
ARXIV_STRIP_PATTERN = re.compile(
    r"(?:https?://arxiv\.org/abs/|arxiv:\s*)([^\s]+)", re.IGNORECASE,
)
URL_PATTERN = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
URL_SCHEME_PATTERN = re.compile(r"^https?://", re.IGNORECASE)
HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
WHITESPACE_PATTERN = re.compile(r"\s")
NON_ISBN_PATTERN = re.compile(r"[^0-9Xx]")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")

# 标题指纹与规范化。
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "that", "using", "based", "via", "study", "studies", "with",
})

# URL 规范化时剔除的常见追踪参数。
TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "ref", "ref_src", "mc_cid", "mc_eid",
})

# CSV 明细列顺序（渲染与验收都按此顺序）。
CSV_FIELDNAMES = (
    "record_id", "title", "status", "status_label", "doi", "arxiv_id",
    "canonical_url", "identifier_kind", "identifier_key", "machine_readable",
    "reason_code", "reason_label", "reason_detail", "retryable", "source",
    "license_tag", "format", "local_file", "sha256", "size_bytes",
    "file_verified", "retrieved_at", "note",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class FulltextSchemaError(ValueError):
    """全文台账记录不符合 schema（缺字段、状态非法、格式不支持等）。"""


class IdentifierError(ValueError):
    """标识符无法解析为可机读形式，或校验位不闭合。"""


class ChecksumMismatchError(ValueError):
    """声明的 SHA-256 / 字节大小与磁盘实际字节不一致。"""


class IllegalTransitionError(ValueError):
    """状态流转非法，典型为"不可获取 -> 已获取"且无依据。"""


class MissingReasonError(ValueError):
    """未获取 / 不可获取 / 待补篇目缺失原因未登记或不合法。"""


class ManifestConservationError(ValueError):
    """清单守恒被破坏：记录数、引用文件数、磁盘文件数不自洽。"""


# ---------------------------------------------------------------------------
# 2. dataclass 数据模型（每个都实现 to_dict / from_dict 往返）
# ---------------------------------------------------------------------------


@dataclass
class StatusTransition:
    """状态机中的一次流转记录，带是否具备依据与证据引用。"""

    src: str = ""
    dst: str = ""
    justified: bool = False
    evidence_ref: str = ""
    at: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "src": self.src,
            "dst": self.dst,
            "justified": bool(self.justified),
            "evidence_ref": self.evidence_ref,
            "at": self.at,
        }
        return d

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StatusTransition":
        return cls(
            src=str(payload.get("src", "")),
            dst=str(payload.get("dst", "")),
            justified=bool(payload.get("justified", False)),
            evidence_ref=str(payload.get("evidence_ref", "")),
            at=str(payload.get("at", "")),
        )

    @property
    def has_evidence(self) -> bool:
        return bool(self.evidence_ref.strip())


@dataclass
class SchemaIssue:
    """一条校验问题，severity 为 error 时会阻塞产出。"""

    path: str = ""
    message: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        d = {"path": self.path, "message": self.message,
             "severity": self.severity}
        return d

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
class FileRegistration:
    """一个真实全文文件的字节级登记：写入后计算，再重算复核。"""

    rel_path: str = ""
    path: str = ""
    sha256: str = ""
    size_bytes: int = 0
    recheck_sha256: str = ""
    recheck_bytes: int = 0
    digest_match: bool = False
    size_match: bool = False
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = {
            "rel_path": self.rel_path,
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": int(self.size_bytes),
            "recheck_sha256": self.recheck_sha256,
            "recheck_bytes": int(self.recheck_bytes),
            "digest_match": bool(self.digest_match),
            "size_match": bool(self.size_match),
            "verified": bool(self.verified),
        }
        return d

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FileRegistration":
        return cls(
            rel_path=str(payload.get("rel_path", "")),
            path=str(payload.get("path", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
            recheck_sha256=str(payload.get("recheck_sha256", "")),
            recheck_bytes=int(payload.get("recheck_bytes", 0)),
            digest_match=bool(payload.get("digest_match", False)),
            size_match=bool(payload.get("size_match", False)),
            verified=bool(payload.get("verified", False)),
        )


@dataclass
class FulltextRecord:
    """一篇文献的全文获取台账记录。

    输入字段（来自 017_input.json）与派生字段（由本模块真实算法计算）分开命名，
    ``to_dict`` 会把两者一起序列化，``from_dict`` 完整还原，保证 JSON 往返一致。
    """

    # 输入字段
    record_id: str = ""
    title: str = ""
    doi_raw: str = ""
    arxiv_raw: str = ""
    url_raw: str = ""
    status: str = ""
    format: str = ""
    source: str = ""
    license_tag: str = ""
    retrieved_at: str = ""
    fulltext_content: str = ""
    reason_code: str = ""
    reason_detail: str = ""
    retryable: bool = False
    note: str = ""
    # 派生字段
    doi: str = ""
    arxiv_id: str = ""
    canonical_url: str = ""
    identifier_kind: str = ""
    identifier_value: str = ""
    identifier_key: str = ""
    machine_readable: bool = False
    local_file: str = ""
    sha256: str = ""
    size_bytes: int = 0
    file_verified: bool = False
    status_path: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = {
            "record_id": self.record_id,
            "title": self.title,
            "doi_raw": self.doi_raw,
            "arxiv_raw": self.arxiv_raw,
            "url_raw": self.url_raw,
            "status": self.status,
            "format": self.format,
            "source": self.source,
            "license_tag": self.license_tag,
            "retrieved_at": self.retrieved_at,
            "fulltext_content": self.fulltext_content,
            "reason_code": self.reason_code,
            "reason_detail": self.reason_detail,
            "retryable": bool(self.retryable),
            "note": self.note,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "canonical_url": self.canonical_url,
            "identifier_kind": self.identifier_kind,
            "identifier_value": self.identifier_value,
            "identifier_key": self.identifier_key,
            "machine_readable": bool(self.machine_readable),
            "local_file": self.local_file,
            "sha256": self.sha256,
            "size_bytes": int(self.size_bytes),
            "file_verified": bool(self.file_verified),
            "status_path": list(self.status_path),
            "issues": list(self.issues),
        }
        return d

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FulltextRecord":
        path = payload.get("status_path", [])
        if not isinstance(path, list):
            path = []
        issues = payload.get("issues", [])
        if not isinstance(issues, list):
            issues = []
        return cls(
            record_id=str(payload.get("record_id", "")),
            title=str(payload.get("title", "")),
            doi_raw=str(payload.get("doi_raw", "")),
            arxiv_raw=str(payload.get("arxiv_raw", "")),
            url_raw=str(payload.get("url_raw", "")),
            status=str(payload.get("status", "")),
            format=str(payload.get("format", "")),
            source=str(payload.get("source", "")),
            license_tag=str(payload.get("license_tag", "")),
            retrieved_at=str(payload.get("retrieved_at", "")),
            fulltext_content=str(payload.get("fulltext_content", "")),
            reason_code=str(payload.get("reason_code", "")),
            reason_detail=str(payload.get("reason_detail", "")),
            retryable=bool(payload.get("retryable", False)),
            note=str(payload.get("note", "")),
            doi=str(payload.get("doi", "")),
            arxiv_id=str(payload.get("arxiv_id", "")),
            canonical_url=str(payload.get("canonical_url", "")),
            identifier_kind=str(payload.get("identifier_kind", "")),
            identifier_value=str(payload.get("identifier_value", "")),
            identifier_key=str(payload.get("identifier_key", "")),
            machine_readable=bool(payload.get("machine_readable", False)),
            local_file=str(payload.get("local_file", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
            file_verified=bool(payload.get("file_verified", False)),
            status_path=[str(x) for x in path],
            issues=[str(x) for x in issues],
        )

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def reason_label(self) -> str:
        return REASON_LABELS.get(self.reason_code, self.reason_code)

    @property
    def is_acquired(self) -> bool:
        return self.status == STATUS_ACQUIRED


@dataclass
class RetrievalRates:
    """获取率与覆盖率的可复算统计结果。"""

    total_records: int = 0
    status_counts: dict[str, int] = field(default_factory=dict)
    acquired_count: int = 0
    verified_file_count: int = 0
    unobtainable_count: int = 0
    eligible_count: int = 0
    acquisition_rate: float = 0.0
    verified_acquisition_rate: float = 0.0
    eligible_coverage: float = 0.0
    unobtainable_rate: float = 0.0
    missing_reason_distribution: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = {
            "total_records": int(self.total_records),
            "status_counts": dict(self.status_counts),
            "acquired_count": int(self.acquired_count),
            "verified_file_count": int(self.verified_file_count),
            "unobtainable_count": int(self.unobtainable_count),
            "eligible_count": int(self.eligible_count),
            "acquisition_rate": round(self.acquisition_rate, 6),
            "verified_acquisition_rate": round(self.verified_acquisition_rate, 6),
            "eligible_coverage": round(self.eligible_coverage, 6),
            "unobtainable_rate": round(self.unobtainable_rate, 6),
            "missing_reason_distribution": dict(self.missing_reason_distribution),
        }
        return d

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RetrievalRates":
        counts = payload.get("status_counts", {})
        dist = payload.get("missing_reason_distribution", {})
        return cls(
            total_records=int(payload.get("total_records", 0)),
            status_counts={str(k): int(v) for k, v in dict(counts).items()},
            acquired_count=int(payload.get("acquired_count", 0)),
            verified_file_count=int(payload.get("verified_file_count", 0)),
            unobtainable_count=int(payload.get("unobtainable_count", 0)),
            eligible_count=int(payload.get("eligible_count", 0)),
            acquisition_rate=float(payload.get("acquisition_rate", 0.0)),
            verified_acquisition_rate=float(
                payload.get("verified_acquisition_rate", 0.0)),
            eligible_coverage=float(payload.get("eligible_coverage", 0.0)),
            unobtainable_rate=float(payload.get("unobtainable_rate", 0.0)),
            missing_reason_distribution={
                str(k): int(v) for k, v in dict(dist).items()},
        )


@dataclass
class FulltextManifest:
    """整步台账容器：记录、文件登记、哈希清单、率、守恒、重复、问题、配置。"""

    project_title: str = ""
    reference_date: str = ""
    source_label: str = ""
    data_origin: str = ""
    notice: str = ""
    records: list[FulltextRecord] = field(default_factory=list)
    files: list[FileRegistration] = field(default_factory=list)
    index: dict[str, Any] = field(default_factory=dict)
    rates: dict[str, Any] = field(default_factory=dict)
    reconciliation: dict[str, Any] = field(default_factory=dict)
    duplicates: list[dict[str, Any]] = field(default_factory=list)
    issues: list[SchemaIssue] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = {
            "step": STEP_NUM,
            "slug": SLUG,
            "project_title": self.project_title,
            "reference_date": self.reference_date,
            "source_label": self.source_label,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "record_count": len(self.records),
            "records": [r.to_dict() for r in self.records],
            "file_count": len(self.files),
            "files": [f.to_dict() for f in self.files],
            "index": dict(self.index),
            "rates": dict(self.rates),
            "reconciliation": dict(self.reconciliation),
            "duplicates": list(self.duplicates),
            "issues": [i.to_dict() for i in self.issues],
            "config": dict(self.config),
        }
        return d

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FulltextManifest":
        raw_records = payload.get("records", [])
        raw_files = payload.get("files", [])
        raw_issues = payload.get("issues", [])
        raw_dups = payload.get("duplicates", [])
        return cls(
            project_title=str(payload.get("project_title", "")),
            reference_date=str(payload.get("reference_date", "")),
            source_label=str(payload.get("source_label", "")),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            records=[FulltextRecord.from_dict(r) for r in raw_records
                     if isinstance(r, Mapping)],
            files=[FileRegistration.from_dict(f) for f in raw_files
                   if isinstance(f, Mapping)],
            index=dict(payload.get("index", {})),
            rates=dict(payload.get("rates", {})),
            reconciliation=dict(payload.get("reconciliation", {})),
            duplicates=[dict(x) for x in raw_dups if isinstance(x, Mapping)],
            issues=[SchemaIssue.from_dict(i) for i in raw_issues
                    if isinstance(i, Mapping)],
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与指纹（Levenshtein / 标题指纹 / Unicode 折叠）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """把任意 Unicode 空白折叠为单个 ASCII 空格，并去掉首尾空白。"""
    return " ".join(str(text).split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，便于跨语言标题比较。"""
    normalized = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_title(text: Any) -> str:
    """标题规范化：折叠变音、转小写、标点转空格、折叠空白。"""
    lowered = fold_unicode(text).lower()
    translated = lowered.translate(PUNCTUATION_TABLE)
    return " ".join(translated.split())


def tokenize(text: Any) -> list[str]:
    """按词切分并去掉停用词与单字符噪声，用于标题指纹。"""
    tokens = WORD_PATTERN.findall(normalize_title(text))
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def title_fingerprint(text: Any) -> str:
    """把标题映射成稳定 SHA-256 指纹：词集合排序后用竖线连接再哈希。"""
    joined = "|".join(sorted(set(tokenize(text))))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（仅用标准库，行列滚动优化到 O(min(m,n)) 空间）。"""
    a = str(left)
    b = str(right)
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[len(b)]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度，值域 [0, 1]；两空串定义为 1.0。"""
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    longest = max(len(a), len(b))
    return 1.0 - levenshtein(a, b) / longest


# ---------------------------------------------------------------------------
# 4. 标识符解析与校验位（DOI / arXiv / URL / ISBN）
# ---------------------------------------------------------------------------


def parse_doi(raw: Any) -> str | None:
    """从裸 DOI、doi: 前缀或 doi.org 链接中解析并规范化 DOI（小写、仅 ASCII）。"""
    text = normalize_whitespace(raw)
    matched = DOI_STRIP_PATTERN.search(text)
    if matched:
        text = matched.group(1)
    cleaned = text.strip().rstrip(".,;)")
    if not cleaned.isascii():
        return None
    if DOI_PATTERN.match(cleaned):
        return cleaned.lower()
    return None


def validate_doi(doi: str) -> bool:
    """DOI 正则校验（前缀 10. + 4..9 位登记号 + 非空后缀）。"""
    candidate = str(doi).strip()
    return bool(candidate.isascii() and DOI_PATTERN.match(candidate))


def doi_parts(doi: str) -> tuple[str, str, str]:
    """把 DOI 拆为 (前缀, 登记号, 后缀)，例如 10.1000/182 -> ('10.1000','1000','182')。"""
    prefix, _, suffix = str(doi).partition("/")
    registrant = prefix[3:] if prefix.startswith("10.") else prefix
    return (prefix, registrant, suffix)


def parse_arxiv_id(raw: Any) -> str | None:
    """从新式 / 老式 arXiv ID 或 arxiv.org 链接中解析并规范化（小写）。"""
    text = normalize_whitespace(raw)
    matched = ARXIV_STRIP_PATTERN.search(text)
    if matched:
        text = matched.group(1)
    cleaned = text.strip().rstrip(".,;)")
    if ARXIV_NEW_PATTERN.match(cleaned) or ARXIV_OLD_PATTERN.match(cleaned):
        return cleaned.lower()
    return None


def validate_arxiv_id(arxiv_id: str) -> bool:
    """arXiv ID 校验：除正则外，还校验 YYMM 中的月份落在 01..12。"""
    candidate = str(arxiv_id)
    new_match = ARXIV_NEW_PATTERN.match(candidate)
    if new_match:
        ym = new_match.group(1).split(".")[0]
        return len(ym) == 4 and 1 <= int(ym[2:]) <= 12
    old_match = ARXIV_OLD_PATTERN.match(candidate)
    if old_match:
        seq = old_match.group(2)
        return len(seq) == 7 and 1 <= int(seq[2:4]) <= 12
    return False


def normalize_url(raw: Any) -> str | None:
    """URL 规范化：补 https、小写主机、去 www、去追踪参数、去 fragment、去尾斜杠。"""
    text = normalize_whitespace(raw)
    if not text or WHITESPACE_PATTERN.search(text):
        return None
    if not URL_SCHEME_PATTERN.match(text):
        text = "https://" + text
    parts = urllib.parse.urlsplit(text)
    if not parts.hostname:
        return None
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    try:
        port = parts.port
    except ValueError:
        return None
    kept = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query)
            if k.lower() not in TRACKING_PARAMS]
    path = (parts.path or "/").rstrip("/") or "/"
    query = urllib.parse.urlencode(kept)
    netloc = host + (f":{port}" if port else "")
    canonical = urllib.parse.urlunsplit(("https", netloc, path, query, ""))
    return canonical if URL_PATTERN.match(canonical) else None


def isbn10_check_digit(first_nine: str) -> str:
    """ISBN-10 校验位：加权和 mod 11，10 记为 'X'。"""
    total = sum((10 - i) * int(d) for i, d in enumerate(first_nine))
    remainder = (11 - (total % 11)) % 11
    return "X" if remainder == 10 else str(remainder)


def isbn13_check_digit(first_twelve: str) -> str:
    """ISBN-13 校验位：1/3 交替加权和 mod 10。"""
    total = sum((1 if i % 2 == 0 else 3) * int(d)
                for i, d in enumerate(first_twelve))
    return str((10 - (total % 10)) % 10)


def parse_isbn(raw: Any) -> str | None:
    """ISBN 解析 + 校验位验证，返回去分隔符的规范串；校验失败返回 None。"""
    digits = NON_ISBN_PATTERN.sub("", str(raw).strip()).upper()
    if len(digits) == 10 and isbn10_check_digit(digits[:9]) == digits[9]:
        return digits
    if len(digits) == 13 and isbn13_check_digit(digits[:12]) == digits[12]:
        return digits
    return None


def identifier_checksum(normalized: str) -> int:
    """机读标识校验和：对字母数字序列做位置加权和再 mod 97。

    这不是外部机构的权威校验，而是本地完整性校验位：同一个规范化标识恒得到
    同一校验码，可据此发现标识在传输/转写过程中被篡改或截断。
    """
    compact = "".join(ch for ch in str(normalized).lower() if ch.isalnum())
    total = sum((i + 1) * (ord(ch) % 31) for i, ch in enumerate(compact))
    return total % 97


def checksum_code(value: int) -> str:
    """把 0..96 的校验和编码为两位十进制字符，便于人读与拼接。"""
    return f"{int(value) % 100:02d}"


def identifier_key(kind: str, normalized: str) -> str:
    """判重稳定键：种类 + 规范化标识 + 校验码，例如 doi:10.1000/182#82。"""
    code = checksum_code(identifier_checksum(normalized))
    return f"{kind}:{normalized}#{code}"


def classify_identifier(raw: Any) -> tuple[str, str]:
    """把一段原文分类为 (doi|arxiv|isbn|url|unknown, 规范化值)。

    URL 分支仅在原文确实以 http(s) 开头时启用，避免把普通文本误判为链接。
    """
    text = str(raw).strip()
    for parser, kind in (
        (parse_doi, "doi"),
        (parse_arxiv_id, "arxiv"),
        (parse_isbn, "isbn"),
    ):
        value = parser(text)
        if value:
            return (kind, value)
    if URL_SCHEME_PATTERN.match(text):
        canonical = normalize_url(text)
        if canonical:
            return ("url", canonical)
    return ("unknown", "")


# ---------------------------------------------------------------------------
# 5. 文件 SHA-256 与字节大小登记 / 复核
# ---------------------------------------------------------------------------


def sha256_hex(payload: bytes) -> str:
    """对字节串计算 SHA-256，返回小写十六进制串。"""
    return hashlib.sha256(payload).hexdigest()


def is_valid_sha256(text: Any) -> bool:
    """校验一个字符串是否为合法的 64 位小写十六进制 SHA-256。"""
    return bool(HEX64_PATTERN.match(str(text).strip().lower()))


def verify_declared_hash(declared: Any, actual: str) -> bool:
    """比对声明哈希与实际哈希：声明必须格式合法且逐字节相等。"""
    return is_valid_sha256(declared) and \
        str(declared).strip().lower() == str(actual).strip().lower()


def register_fulltext_file(store: Any, rel_path: str) -> FileRegistration:
    """登记一个已写入磁盘的全文文件：读取真实字节并计算 SHA-256 与字节数。"""
    resolved = store.resolve(rel_path)
    payload = resolved.read_bytes()
    digest = sha256_hex(payload)
    size = len(payload)
    return FileRegistration(
        rel_path=rel_path,
        path=resolved.name,
        sha256=digest,
        size_bytes=size,
    )


def recheck_file_registration(store: Any,
                              registration: FileRegistration) -> FileRegistration:
    """复核登记：重新从磁盘读字节计算哈希与大小，与登记值比对并回填结果。"""
    resolved = store.resolve(registration.rel_path)
    payload = resolved.read_bytes()
    registration.recheck_sha256 = sha256_hex(payload)
    registration.recheck_bytes = len(payload)
    registration.digest_match = (
        is_valid_sha256(registration.sha256)
        and registration.recheck_sha256 == registration.sha256
    )
    registration.size_match = registration.recheck_bytes == registration.size_bytes
    registration.verified = (
        registration.digest_match
        and registration.size_match
        and registration.size_bytes >= DEFAULT_MIN_FILE_BYTES
    )
    return registration


def scan_fulltext_dir(store: Any) -> list[FileRegistration]:
    """扫描主产物目录，登记并复核除 _index.json 外的全部真实文件。"""
    directory = store.resolve(ARTIFACT_DIR)
    registrations: list[FileRegistration] = []
    if not directory.is_dir():
        return registrations
    for entry in sorted(directory.iterdir(), key=lambda p: p.name):
        if not entry.is_file() or entry.name == "_index.json":
            continue
        if entry.name.startswith("."):
            continue
        rel = f"{ARTIFACT_DIR}/{entry.name}"
        registration = register_fulltext_file(store, rel)
        recheck_file_registration(store, registration)
        registrations.append(registration)
    return registrations


def build_index(registrations: Sequence[FileRegistration], *,
                generated_at: str) -> dict[str, Any]:
    """构造 _index.json：完整哈希清单 + 哈希之哈希聚合校验。

    ``digest_of_digests`` 把清单里所有文件 SHA-256 按路径顺序拼接后再哈希，
    用于一步式发现"清单被改动但单项哈希没变"的情况。
    """
    entries = []
    for reg in sorted(registrations, key=lambda r: r.path):
        entries.append({
            "path": reg.path,
            "rel_path": reg.rel_path,
            "sha256": reg.sha256,
            "size_bytes": int(reg.size_bytes),
            "verified": bool(reg.verified),
            "digest_match": bool(reg.digest_match),
            "size_match": bool(reg.size_match),
        })
    concat = "".join(e["sha256"] for e in entries)
    d = {
        "artifact_dir": ARTIFACT_DIR,
        "index_version": "1.0",
        "generated_at": generated_at,
        "file_count": len(entries),
        "total_bytes": sum(e["size_bytes"] for e in entries),
        "files": entries,
        "digest_of_digests": sha256_hex(concat.encode("ascii")),
        "note": "哈希清单覆盖目录内全部全文文件；_index.json 自身不列入以避免自引用",
    }
    return d


def index_digest_recompute(index: Mapping[str, Any]) -> str:
    """从一份 _index.json 的 files 字段独立重算 digest_of_digests。"""
    files = sorted(index.get("files", []), key=lambda e: e.get("path", ""))
    concat = "".join(str(e.get("sha256", "")) for e in files)
    return sha256_hex(concat.encode("ascii"))


# ---------------------------------------------------------------------------
# 6. 状态机、缺失原因、获取率、判重、守恒（核心科研职责）
# ---------------------------------------------------------------------------


def is_valid_transition(src: str, dst: str, *, justified: bool = False,
                        has_evidence: bool = False) -> bool:
    """判断一次状态流转是否合法。

    特别规则：``unobtainable -> acquired``（不可获取 -> 已获取）默认禁止，
    只有在同时具备 justified 依据与 evidence_ref 证据引用时才放行，
    从而杜绝"无依据跳转"。
    """
    if src not in STATUS_TRANSITIONS or dst not in RETRIEVAL_STATUSES:
        if dst == STATUS_PENDING and src in STATUS_TRANSITIONS:
            return dst in STATUS_TRANSITIONS[src]
        return False
    if src == STATUS_UNOBTAINABLE and dst == STATUS_ACQUIRED:
        return bool(justified and has_evidence)
    return dst in STATUS_TRANSITIONS[src]


def assert_legal_transition(src: str, dst: str, *, justified: bool = False,
                            has_evidence: bool = False) -> bool:
    """非法流转直接抛 IllegalTransitionError，供流程与自测共同使用。"""
    if not is_valid_transition(src, dst, justified=justified,
                               has_evidence=has_evidence):
        raise IllegalTransitionError(
            f"非法状态流转：{src} -> {dst}（无依据的不可获取->已获取被禁止）"
        )
    return True


def validate_transition_path(path: Sequence[str]) -> list[str]:
    """校验一条状态路径：首态必须为 pending，逐对相邻流转都要合法。"""
    issues: list[str] = []
    steps = list(path)
    if not steps:
        return ["empty_status_path"]
    if steps[0] != STATUS_PENDING:
        issues.append("path_does_not_start_at_pending")
    for index in range(len(steps) - 1):
        src, dst = steps[index], steps[index + 1]
        if not is_valid_transition(src, dst):
            issues.append(f"illegal_step_{index}:{src}->{dst}")
    return issues


def derive_status_path(status: str) -> list[str]:
    """根据声明状态推导一条从初始态出发的合法路径（查表，确定性）。"""
    return list(STATUS_PATHS.get(status, [STATUS_PENDING]))


def validate_status_claim(record: FulltextRecord) -> list[str]:
    """校验单篇记录的状态声明是否自洽（正文/原因/可重试标记不矛盾）。"""
    issues: list[str] = []
    if record.status not in RETRIEVAL_STATUSES:
        issues.append("status_out_of_enum")
        return issues
    if record.is_acquired:
        if not record.fulltext_content.strip():
            issues.append("acquired_without_fulltext_content")
        if not record.format:
            issues.append("acquired_without_format")
        if record.reason_code:
            issues.append("acquired_has_missing_reason")
        if record.reason_detail.strip():
            issues.append("acquired_has_missing_detail")
    else:
        if record.fulltext_content.strip():
            issues.append("non_acquired_has_fulltext_content")
        if record.local_file:
            issues.append("non_acquired_has_local_file")
    if record.status == STATUS_UNOBTAINABLE and record.retryable:
        issues.append("unobtainable_marked_retryable")
    if record.status == STATUS_PENDING_SUPPLEMENT and not record.retryable:
        issues.append("pending_supplement_not_retryable")
    return issues


def validate_missing_reason(status: str, reason_code: str,
                            reason_detail: str) -> list[str]:
    """缺失原因必填校验：非已获取篇目必须给合法原因与非空细节。"""
    issues: list[str] = []
    detail = str(reason_detail).strip()
    if status in REASON_REQUIRED_STATUSES:
        if not reason_code or reason_code not in MISSING_REASONS:
            issues.append("missing_reason_invalid")
        if len(detail) < DEFAULT_MIN_REASON_DETAIL_CHARS:
            issues.append("missing_detail_invalid")
    if status == STATUS_ACQUIRED:
        if reason_code:
            issues.append("acquired_has_reason")
        if detail:
            issues.append("acquired_has_detail")
    return issues


def compute_retrieval_rates(records: Sequence[FulltextRecord]) -> dict[str, Any]:
    """透明计算获取率与覆盖率（分母口径都显式写出，绝不隐藏）。"""
    total = len(records)
    counts = {status: 0 for status in RETRIEVAL_STATUSES}
    for record in records:
        if record.status in counts:
            counts[record.status] += 1
    acquired = counts[STATUS_ACQUIRED]
    unobtainable = counts[STATUS_UNOBTAINABLE]
    verified = sum(1 for r in records if r.is_acquired and r.file_verified)
    eligible = total - unobtainable
    d = {
        "total_records": total,
        "status_counts": counts,
        "acquired_count": acquired,
        "verified_file_count": verified,
        "unobtainable_count": unobtainable,
        "eligible_count": eligible,
        "acquisition_rate": round(acquired / total, 6) if total else 0.0,
        "verified_acquisition_rate": round(verified / total, 6) if total else 0.0,
        "eligible_coverage": round(acquired / eligible, 6) if eligible else 0.0,
        "unobtainable_rate": round(unobtainable / total, 6) if total else 0.0,
        "missing_reason_distribution": missing_reason_breakdown(records),
    }
    return d


def missing_reason_breakdown(records: Sequence[FulltextRecord]) -> dict[str, int]:
    """统计各缺失原因出现次数（只统计非已获取篇目）。"""
    distribution: dict[str, int] = {}
    for record in records:
        if record.is_acquired or not record.reason_code:
            continue
        distribution[record.reason_code] = \
            distribution.get(record.reason_code, 0) + 1
    return dict(sorted(distribution.items()))


def attempt_statistics(records: Sequence[FulltextRecord]) -> dict[str, Any]:
    """按状态汇总篇目数与可重试篇目数，供报告透明呈现待补工作量。"""
    by_status: dict[str, int] = {}
    retryable = 0
    for record in records:
        by_status[record.status] = by_status.get(record.status, 0) + 1
        if record.retryable:
            retryable += 1
    d = {
        "by_status": dict(sorted(by_status.items())),
        "retryable_count": retryable,
        "status_labels": {k: STATUS_LABELS.get(k, k) for k in by_status},
    }
    return d


def identity_keys(record: FulltextRecord) -> set[str]:
    """为一篇记录生成判重键集合：机读标识键（含校验码）+ 标题指纹键。"""
    keys: set[str] = set()
    if record.doi:
        keys.add(identifier_key("doi", record.doi))
    if record.arxiv_id:
        keys.add(identifier_key("arxiv", record.arxiv_id))
    if record.canonical_url:
        keys.add(identifier_key("url", record.canonical_url))
    if record.title.strip():
        keys.add("titlefp:" + title_fingerprint(record.title))
    return keys


def detect_duplicate_identifiers(
        records: Sequence[FulltextRecord]) -> list[dict[str, Any]]:
    """重复文献标识检测：把共享同一标识键的多篇记录聚为一组。

    返回按 key 排序的组列表，每组给出 key 与涉及的全部 record_id。
    """
    buckets: dict[str, list[str]] = {}
    for record in records:
        for key in identity_keys(record):
            buckets.setdefault(key, []).append(record.record_id)
    groups: list[dict[str, Any]] = []
    for key in sorted(buckets):
        ids = sorted(set(buckets[key]))
        if len(ids) > 1:
            groups.append({"key": key, "record_ids": ids})
    return groups


def reconcile_manifest(records: Sequence[FulltextRecord],
                       registrations: Sequence[FileRegistration]) -> dict[str, Any]:
    """清单守恒校验：记录数、唯一 id、引用文件、磁盘文件、校验通过数自洽。"""
    ids = [r.record_id for r in records]
    unique_ids = set(ids)
    acquired = [r for r in records if r.is_acquired]
    verified = [r for r in acquired if r.file_verified]
    referenced = {r.local_file for r in acquired if r.local_file}
    present = {g.path for g in registrations}
    missing_files = sorted(referenced - present)
    orphan_files = sorted(present - referenced)
    conserved = (
        len(ids) == len(unique_ids)
        and not missing_files
        and not orphan_files
        and len(verified) == len(acquired)
        and len(acquired) == len(referenced)
    )
    d = {
        "record_count": len(records),
        "unique_record_ids": len(unique_ids),
        "duplicate_id_count": len(ids) - len(unique_ids),
        "acquired_record_count": len(acquired),
        "referenced_file_count": len(referenced),
        "registered_file_count": len(registrations),
        "verified_acquired_count": len(verified),
        "missing_files": missing_files,
        "orphan_files": orphan_files,
        "is_conserved": bool(conserved),
    }
    return d


# ---------------------------------------------------------------------------
# 7. 输入装载与配置
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可由 config_value 覆盖的方法学参数（默认值来自本文件常量）。"""
    return {
        "min_fulltext_chars": int(ctx.config_value(
            "fulltext_min_chars", DEFAULT_MIN_FULLTEXT_CHARS)),
        "min_reason_detail_chars": int(ctx.config_value(
            "fulltext_min_reason_detail", DEFAULT_MIN_REASON_DETAIL_CHARS)),
        "min_artifact_files": int(ctx.config_value(
            "fulltext_min_files", DEFAULT_MIN_ARTIFACT_FILES)),
        "accepted_formats": tuple(DEFAULT_ACCEPTED_FORMATS),
    }


def reference_date_of(payload: Mapping[str, Any]) -> str:
    """取输入声明的参考日期；缺省则用 UTC 当天（仅用于展示，不参与结论）。"""
    raw = str(payload.get("reference_date", "")).strip()
    if raw and YEAR_PATTERN.match(raw[:4]):
        return raw
    return datetime.now(timezone.utc).date().isoformat()


def load_payload(ctx: Any) -> FulltextManifest:
    """装载 017_input.json，做合成材料标记校验与逐篇 schema 校验。

    real 模式读 inputs/，selftest 模式读 selftest_inputs/；缺输入由框架抛
    EvidenceError 阻塞。合成标记只在自检模式强制要求，避免误伤真实录入材料。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise FulltextSchemaError("017_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if raw.get("synthetic") is not True:
            raise MissingInputError(
                "自检材料缺少 synthetic=true 标记，拒绝把未标注材料当作自检数据")
        if str(raw.get("notice", "")) != SELFTEST_NOTICE:
            raise MissingInputError(
                "自检材料的 notice 与约定不符，拒绝载入未声明来源的材料")
    raw_records = raw.get("records", [])
    if not isinstance(raw_records, list) or not raw_records:
        raise FulltextSchemaError("017_input.json 的 records 必须是非空列表")
    ctx.require_fields(
        raw_records, ("record_id", "title", "status"),
        where="017_input.records",
    )
    records: list[FulltextRecord] = []
    for index, item in enumerate(raw_records):
        if not isinstance(item, Mapping):
            raise FulltextSchemaError(f"records[{index}] 不是对象")
        records.append(FulltextRecord(
            record_id=str(item.get("record_id", "")).strip(),
            title=str(item.get("title", "")).strip(),
            doi_raw=str(item.get("doi", "")),
            arxiv_raw=str(item.get("arxiv", "")),
            url_raw=str(item.get("url", "")),
            status=str(item.get("status", "")).strip(),
            format=str(item.get("format", "")).strip(),
            source=str(item.get("source", "")).strip(),
            license_tag=str(item.get("license_tag", "")).strip(),
            retrieved_at=str(item.get("retrieved_at", "")).strip(),
            fulltext_content=str(item.get("fulltext_content", "")),
            reason_code=str(item.get("reason_code", "")).strip(),
            reason_detail=str(item.get("reason_detail", "")).strip(),
            retryable=bool(item.get("retryable", False)),
            note=str(item.get("note", "")).strip(),
        ))
    manifest = FulltextManifest(
        project_title=str(raw.get("project_title", "")).strip(),
        reference_date=reference_date_of(raw),
        source_label=str(raw.get("source_label", "")).strip(),
        data_origin="SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT",
        notice=str(raw.get("notice", "")).strip(),
        records=records,
    )
    return manifest


# ---------------------------------------------------------------------------
# 8. 逐篇分析：标识解析、文件写出与登记、状态校验、率与判重
# ---------------------------------------------------------------------------


def enrich_identifiers(record: FulltextRecord) -> FulltextRecord:
    """解析并规范化篇目的 DOI / arXiv ID / URL，选出主标识并计算校验码键。"""
    parsed_doi = parse_doi(record.doi_raw) if record.doi_raw.strip() else None
    parsed_arxiv = parse_arxiv_id(record.arxiv_raw) \
        if record.arxiv_raw.strip() else None
    parsed_url = normalize_url(record.url_raw) if record.url_raw.strip() else None
    record.doi = parsed_doi or ""
    record.arxiv_id = parsed_arxiv or ""
    record.canonical_url = parsed_url or ""
    candidates = [
        ("doi", record.doi, parsed_doi is not None and validate_doi(record.doi)),
        ("arxiv", record.arxiv_id,
         parsed_arxiv is not None and validate_arxiv_id(record.arxiv_id)),
        ("url", record.canonical_url, parsed_url is not None),
    ]
    chosen_kind, chosen_value = "unknown", ""
    for kind, value, ok in candidates:
        if ok and value:
            chosen_kind, chosen_value = kind, value
            break
    record.identifier_kind = chosen_kind
    record.identifier_value = chosen_value
    record.machine_readable = bool(chosen_value)
    record.identifier_key = (
        identifier_key(chosen_kind, chosen_value) if chosen_value else ""
    )
    return record


def analyze_dataset(store: Any, manifest: FulltextManifest,
                    config: Mapping[str, Any]) -> FulltextManifest:
    """执行整步真实计算：写全文文件、登记哈希、逐篇校验、算率、判重、守恒。

    这是把"获取全文"职责变成可复算账本的核心：正文只来自输入，程序只做
    写出、字节级登记、合法性校验与统计，不生成任何研究内容。
    """
    written_names: set[str] = set()
    for record in manifest.records:
        enrich_identifiers(record)
        if record.is_acquired and record.fulltext_content:
            suffix = record.format if record.format in ALLOWED_FORMATS else "txt"
            file_name = f"{record.record_id}.{suffix}"
            if file_name in written_names:
                raise ManifestConservationError(
                    f"全文文件名冲突：{file_name}（record_id 重复或格式冲突）")
            written_names.add(file_name)
            rel = f"{ARTIFACT_DIR}/{file_name}"
            store.write_text(rel, record.fulltext_content)
            record.local_file = file_name

    registrations = scan_fulltext_dir(store)
    by_path = {reg.path: reg for reg in registrations}
    for record in manifest.records:
        if record.local_file and record.local_file in by_path:
            reg = by_path[record.local_file]
            record.sha256 = reg.sha256
            record.size_bytes = reg.size_bytes
            record.file_verified = reg.verified

    # 逐篇状态 / 缺失原因 / 路径校验，汇总为 SchemaIssue。
    issues: list[SchemaIssue] = []
    for record in manifest.records:
        record.status_path = derive_status_path(record.status)
        record.issues = (
            validate_status_claim(record)
            + validate_missing_reason(
                record.status, record.reason_code, record.reason_detail)
            + validate_transition_path(record.status_path)
        )
        if record.is_acquired and not record.file_verified:
            record.issues.append("acquired_file_not_verified")
        for issue in record.issues:
            issues.append(SchemaIssue(
                path=f"records/{record.record_id}",
                message=issue,
                severity="error" if issue in (
                    "status_out_of_enum", "acquired_without_fulltext_content",
                    "acquired_has_missing_reason", "non_acquired_has_fulltext_content",
                    "non_acquired_has_local_file", "acquired_file_not_verified",
                    "unobtainable_marked_retryable",
                ) else "warning",
            ))

    manifest.files = registrations
    manifest.index = build_index(
        registrations, generated_at=io.utc_now_iso())
    manifest.rates = compute_retrieval_rates(manifest.records)
    manifest.reconciliation = reconcile_manifest(
        manifest.records, registrations)
    manifest.duplicates = detect_duplicate_identifiers(manifest.records)
    manifest.issues = issues
    manifest.config = dict(config)
    return manifest


# ---------------------------------------------------------------------------
# 9. 多格式渲染：Markdown 报告 / CSV / JSONL / 结构化 JSON
# ---------------------------------------------------------------------------


def render_manifest_rows(manifest: FulltextManifest) -> list[dict[str, Any]]:
    """把逐篇台账渲染成 CSV 行（不写全文正文，避免明细文件重复承载正文）。"""
    rows: list[dict[str, Any]] = []
    for record in manifest.records:
        rows.append({
            "record_id": record.record_id,
            "title": record.title,
            "status": record.status,
            "status_label": record.status_label,
            "doi": record.doi,
            "arxiv_id": record.arxiv_id,
            "canonical_url": record.canonical_url,
            "identifier_kind": record.identifier_kind,
            "identifier_key": record.identifier_key,
            "machine_readable": int(record.machine_readable),
            "reason_code": record.reason_code,
            "reason_label": record.reason_label,
            "reason_detail": record.reason_detail,
            "retryable": int(record.retryable),
            "source": record.source,
            "license_tag": record.license_tag,
            "format": record.format,
            "local_file": record.local_file,
            "sha256": record.sha256,
            "size_bytes": record.size_bytes,
            "file_verified": int(record.file_verified),
            "retrieved_at": record.retrieved_at,
            "note": record.note,
        })
    return rows


def render_jsonl_records(manifest: FulltextManifest) -> list[dict[str, Any]]:
    """把逐篇台账渲染成 JSONL 记录；剔除大段正文，仅保留元数据与派生字段。"""
    records: list[dict[str, Any]] = []
    for record in manifest.records:
        row = record.to_dict()
        row.pop("fulltext_content", None)
        records.append(row)
    return records


def render_markdown(manifest: FulltextManifest) -> str:
    """渲染人类可读的全文获取台账报告（多张表格，数据全部来自真实记录）。

    报告回写规格中的验收标准原文并声明数据来源；标识符格式核验与来源许可
    原样登记，报告不替研究者下"已合规/已核实"的判断。
    """
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    lines.append(f"# {spec.number} {spec.slug} · 全文获取与完整性登记报告")
    lines.append("")
    lines.append("> 本报告由程序依据本次输入材料与磁盘真实字节生成，"
                 "不手写研究结论；自检产物不是科研证据。")
    lines.append("")
    lines.append("## 1. 步骤规格与数据来源")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["步骤", f"{spec.number}/100"],
            ["职责", spec.duty],
            ["输入", spec.inputs],
            ["输出", spec.outputs],
            ["主产物", spec.artifact],
            ["验收标准", spec.acceptance],
            ["数据来源", manifest.data_origin],
            ["来源标签", manifest.source_label],
            ["参考日期", manifest.reference_date],
            ["材料声明", manifest.notice],
        ],
    ))
    lines.append("## 2. 逐篇获取台账")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "标题", "状态", "原因", "机读标识", "全文文件", "SHA-256(前12)", "字节", "校验"],
        [
            [
                r.record_id,
                r.title,
                r.status_label,
                (r.reason_label or "-") if not r.is_acquired else "-",
                (r.identifier_key or "-"),
                (r.local_file or "-"),
                (r.sha256[:12] if r.sha256 else "-"),
                r.size_bytes if r.local_file else "-",
                "通过" if r.file_verified else ("不适用" if not r.is_acquired else "未通过"),
            ]
            for r in manifest.records
        ],
    ))
    lines.append("## 3. 获取率与覆盖率（分母口径透明）")
    lines.append("")
    rates = manifest.rates
    lines.append(io.markdown_table(
        ["指标", "口径", "数值"],
        [
            ["篇目总数", "全部记录", rates.get("total_records", 0)],
            ["已获取篇目", "status=acquired", rates.get("acquired_count", 0)],
            ["哈希校验通过篇目", "已获取且文件校验通过",
             rates.get("verified_file_count", 0)],
            ["获取率", "已获取 / 篇目总数", rates.get("acquisition_rate", 0.0)],
            ["校验获取率", "校验通过篇目 / 篇目总数",
             rates.get("verified_acquisition_rate", 0.0)],
            ["应获取口径篇目", "总数 - 不可获取", rates.get("eligible_count", 0)],
            ["应获取覆盖率", "已获取 / 应获取口径篇目",
             rates.get("eligible_coverage", 0.0)],
            ["不可获取率", "不可获取 / 篇目总数",
             rates.get("unobtainable_rate", 0.0)],
        ],
    ))
    lines.append("## 4. 缺失原因分布")
    lines.append("")
    distribution = rates.get("missing_reason_distribution", {})
    dist_rows = [[code, REASON_LABELS.get(code, code), count]
                 for code, count in sorted(distribution.items())]
    lines.append(io.markdown_table(
        ["原因码", "含义", "篇数"], dist_rows if dist_rows else [["无", "-", 0]],
    ))
    lines.append("## 5. 重复文献标识检测")
    lines.append("")
    dup_rows = [[d.get("key", ""), ", ".join(d.get("record_ids", []))]
                for d in manifest.duplicates]
    lines.append(io.markdown_table(
        ["共享标识键", "涉及编号"],
        dup_rows if dup_rows else [["未发现重复", "-"]],
    ))
    lines.append("## 6. 清单守恒复核")
    lines.append("")
    recon = manifest.reconciliation
    lines.append(io.markdown_table(
        ["检查项", "值"],
        [
            ["记录数", recon.get("record_count", 0)],
            ["唯一编号数", recon.get("unique_record_ids", 0)],
            ["已获取篇目", recon.get("acquired_record_count", 0)],
            ["被引用文件数", recon.get("referenced_file_count", 0)],
            ["磁盘登记文件数", recon.get("registered_file_count", 0)],
            ["校验通过篇目", recon.get("verified_acquired_count", 0)],
            ["缺失引用", ", ".join(recon.get("missing_files", [])) or "无"],
            ["孤儿文件", ", ".join(recon.get("orphan_files", [])) or "无"],
            ["是否守恒", "是" if recon.get("is_conserved") else "否"],
        ],
    ))
    lines.append("## 7. 文件哈希清单（来自 _index.json）")
    lines.append("")
    index_files = manifest.index.get("files", [])
    lines.append(io.markdown_table(
        ["文件", "SHA-256", "字节", "复核"],
        [
            [e.get("path", ""), e.get("sha256", ""),
             e.get("size_bytes", 0),
             "通过" if e.get("verified") else "未通过"]
            for e in index_files
        ] if index_files else [["无", "-", 0, "-"]],
    ))
    lines.append("")
    lines.append(f"- 哈希之哈希（digest_of_digests）："
                 f"`{manifest.index.get('digest_of_digests', '')}`")
    lines.append("")
    lines.append("## 8. 验收标准原文与口径说明")
    lines.append("")
    lines.append(f"- 验收标准原文：{spec.acceptance}")
    lines.append("- 标识符解析与校验位只证明该标识可机读，不等于文献元数据已联网核实。")
    lines.append("- 来源许可标签（license_tag）原样登记，程序不解释其法律含义。")
    lines.append("- 不可获取篇目的最终判定、付费采购与馆际互借由研究者完成；"
                 "程序只把台账推进到待验证。")
    lines.append("- 自检模式产物携带 SYNTHETIC_SELFTEST 血缘标记，不作为科研结论。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 确定性自测（不依赖外部文件 / 网络，含已知参考值断言）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；数值型可给容差，其余要求严格相等。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _mini_record(status: str, **kwargs: Any) -> FulltextRecord:
    """自测内部构造最小记录（仅由 self_test 使用，不写入任何产物）。"""
    record = FulltextRecord(record_id=str(kwargs.get("record_id", "X")),
                            title=str(kwargs.get("title", "Sample Title")),
                            status=status)
    for key, value in kwargs.items():
        if hasattr(record, key):
            setattr(record, key, value)
    return record


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # 规格一致性
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("spec_artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))

    # SHA-256 已知参考值（权威常量）
    cases.append(_case(
        "sha256_empty_bytes", sha256_hex(b""),
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case(
        "sha256_abc", sha256_hex(b"abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case(
        "sha256_fulltext_retrieval", sha256_hex(b"fulltext-retrieval"),
        "dca22bd4c7524ee120705e83053ef7ff01e86ec5e2433fa7b10e02a20f96c71d"))
    cases.append(_case("is_valid_sha256_good",
                       is_valid_sha256("a" * 64), True))
    cases.append(_case("is_valid_sha256_bad",
                       is_valid_sha256("xyz"), False))
    cases.append(_case("verify_declared_hash_match",
                       verify_declared_hash(sha256_hex(b"abc"),
                                           sha256_hex(b"abc")), True))
    cases.append(_case("verify_declared_hash_mismatch",
                       verify_declared_hash("0" * 64, sha256_hex(b"abc")),
                       False))
    cases.append(_case("verify_declared_hash_invalid",
                       verify_declared_hash("xyz", sha256_hex(b"abc")),
                       False))

    # DOI 解析与校验
    cases.append(_case("parse_doi_bare",
                       parse_doi("10.1000/182"), "10.1000/182"))
    cases.append(_case("parse_doi_url",
                       parse_doi("https://doi.org/10.1000/182"),
                       "10.1000/182"))
    cases.append(_case("parse_doi_dx",
                       parse_doi("http://dx.doi.org/10.5555/XYZ.1"),
                       "10.5555/xyz.1"))
    cases.append(_case("parse_doi_prefixed",
                       parse_doi("DOI: 10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("parse_doi_reject_short",
                       parse_doi("10.12/abc"), None))
    cases.append(_case("parse_doi_reject_cjk",
                       parse_doi("10.1000/中文"), None))
    cases.append(_case("validate_doi_good",
                       validate_doi("10.1000/182"), True))
    cases.append(_case("validate_doi_bad",
                       validate_doi("10.12/abc"), False))
    cases.append(_case("doi_parts_split",
                       doi_parts("10.1000/182"),
                       ("10.1000", "1000", "182")))

    # arXiv 解析与校验（含月份校验位）
    cases.append(_case("parse_arxiv_new",
                       parse_arxiv_id("arXiv:2401.01234v2"),
                       "2401.01234v2"))
    cases.append(_case("parse_arxiv_abs_url",
                       parse_arxiv_id("https://arxiv.org/abs/2305.12345"),
                       "2305.12345"))
    cases.append(_case("parse_arxiv_old",
                       parse_arxiv_id("cs.LG/0101001"), "cs.lg/0101001"))
    cases.append(_case("parse_arxiv_invalid",
                       parse_arxiv_id("not-an-id"), None))
    cases.append(_case("validate_arxiv_month_ok",
                       validate_arxiv_id("2401.01234"), True))
    cases.append(_case("validate_arxiv_month_bad",
                       validate_arxiv_id("2413.01234"), False))

    # URL 规范化
    cases.append(_case("normalize_url_strip_tracking",
                       normalize_url("Example.COM/path/?utm_source=x#frag"),
                       "https://example.com/path"))
    cases.append(_case("normalize_url_adds_scheme",
                       normalize_url("example.org/a"),
                       "https://example.org/a"))
    cases.append(_case("normalize_url_reject_spaces",
                       normalize_url("not a url"), None))

    # ISBN 校验位（已知参考值）
    cases.append(_case("isbn10_check_digit",
                       isbn10_check_digit("030640615"), "2"))
    cases.append(_case("isbn13_check_digit",
                       isbn13_check_digit("978316148410"), "0"))
    cases.append(_case("parse_isbn10_valid",
                       parse_isbn("0-306-40615-2"), "0306406152"))
    cases.append(_case("parse_isbn10_invalid",
                       parse_isbn("0-306-40615-3"), None))
    cases.append(_case("parse_isbn13_valid",
                       parse_isbn("978-3-16-148410-0"), "9783161484100"))

    # 标识校验和与判重键（已知参考值）
    cases.append(_case("identifier_checksum_known",
                       identifier_checksum("10.1000/182"), 82))
    cases.append(_case("checksum_code_known",
                       checksum_code(identifier_checksum("10.1000/182")),
                       "82"))
    cases.append(_case("identifier_checksum_arxiv",
                       identifier_checksum("2401.01234v2"), 57))
    cases.append(_case("checksum_code_zero",
                       checksum_code(0), "00"))
    cases.append(_case("identifier_key_known",
                       identifier_key("doi", "10.1000/182"),
                       "doi:10.1000/182#82"))

    # 标识分类
    cases.append(_case("classify_doi",
                       classify_identifier("10.1000/182"),
                       ("doi", "10.1000/182")))
    cases.append(_case("classify_arxiv",
                       classify_identifier("arXiv:2401.01234v2")[0],
                       "arxiv"))
    cases.append(_case("classify_url",
                       classify_identifier("https://example.org/a")[0],
                       "url"))
    cases.append(_case("classify_unknown",
                       classify_identifier(""), ("unknown", "")))

    # 文本规范化与相似度
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("a  b\t c"), "a b c"))
    cases.append(_case("fold_unicode", fold_unicode("é"), "e"))
    cases.append(_case("normalize_title",
                       normalize_title("A Study, of Full-Text!"),
                       "a study of full text"))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty",
                       levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_identity",
                       normalized_similarity("abc", "abc"), 1.0))
    fingerprint_a = title_fingerprint("A Study of Full-Text Retrieval Systems")
    fingerprint_b = title_fingerprint("Completely Different Topic")
    cases.append(_case("title_fingerprint_length", len(fingerprint_a), 64))
    cases.append(_case("title_fingerprint_deterministic",
                       fingerprint_a,
                       title_fingerprint("A Study of Full-Text Retrieval Systems")))
    cases.append(_case("title_fingerprint_distinct",
                       fingerprint_a == fingerprint_b, False))

    # 状态机
    cases.append(_case("transition_pending_acquired",
                       is_valid_transition(STATUS_PENDING, STATUS_ACQUIRED),
                       True))
    cases.append(_case("transition_unobtainable_acquired_no_evidence",
                       is_valid_transition(STATUS_UNOBTAINABLE,
                                           STATUS_ACQUIRED), False))
    cases.append(_case("transition_unobtainable_acquired_with_evidence",
                       is_valid_transition(STATUS_UNOBTAINABLE,
                                           STATUS_ACQUIRED,
                                           justified=True,
                                           has_evidence=True), True))
    cases.append(_case("transition_acquired_unobtainable",
                       is_valid_transition(STATUS_ACQUIRED,
                                           STATUS_UNOBTAINABLE), False))
    cases.append(_case("transition_bogus",
                       is_valid_transition("bogus", STATUS_ACQUIRED), False))
    raised = False
    try:
        assert_legal_transition(STATUS_UNOBTAINABLE, STATUS_ACQUIRED)
    except IllegalTransitionError:
        raised = True
    cases.append(_case("assert_illegal_transition_raises", raised, True))
    cases.append(_case("validate_transition_path_legal",
                       validate_transition_path(
                           [STATUS_PENDING, STATUS_NOT_ACQUIRED,
                            STATUS_UNOBTAINABLE]), []))
    illegal_path = validate_transition_path(
        [STATUS_PENDING, STATUS_NOT_ACQUIRED, STATUS_UNOBTAINABLE,
         STATUS_ACQUIRED])
    cases.append(_case("validate_transition_path_illegal",
                       bool(illegal_path), True))
    cases.append(_case("derive_status_path_unobtainable",
                       derive_status_path(STATUS_UNOBTAINABLE),
                       [STATUS_PENDING, STATUS_NOT_ACQUIRED,
                        STATUS_UNOBTAINABLE]))

    # 状态声明与缺失原因校验
    cases.append(_case("validate_status_claim_acquired_ok",
                       validate_status_claim(_mini_record(
                           STATUS_ACQUIRED, fulltext_content="body text here",
                           format="txt")), []))
    cases.append(_case("validate_status_claim_acquired_no_body",
                       "acquired_without_fulltext_content"
                       in validate_status_claim(_mini_record(STATUS_ACQUIRED)),
                       True))
    cases.append(_case("validate_missing_reason_ok",
                       validate_missing_reason(
                           STATUS_NOT_ACQUIRED, REASON_PAYWALL,
                           "Publisher paywall"), []))
    cases.append(_case("validate_missing_reason_missing",
                       "missing_reason_invalid" in validate_missing_reason(
                           STATUS_NOT_ACQUIRED, "", ""), True))
    cases.append(_case("validate_missing_reason_bad_enum",
                       "missing_reason_invalid" in validate_missing_reason(
                           STATUS_PENDING_SUPPLEMENT, "bogus", "detail"),
                       True))
    cases.append(_case("validate_missing_reason_acquired_with_reason",
                       "acquired_has_reason" in validate_missing_reason(
                           STATUS_ACQUIRED, REASON_PAYWALL, "detail"),
                       True))

    # 获取率 / 覆盖率（构造内存记录真实复算）
    sample = [
        _mini_record(STATUS_ACQUIRED, record_id="A", file_verified=True),
        _mini_record(STATUS_NOT_ACQUIRED, record_id="B",
                     reason_code=REASON_PAYWALL),
        _mini_record(STATUS_UNOBTAINABLE, record_id="C",
                     reason_code=REASON_NO_ELECTRONIC),
        _mini_record(STATUS_PENDING_SUPPLEMENT, record_id="D",
                     reason_code=REASON_EMBARGO),
    ]
    rates = compute_retrieval_rates(sample)
    cases.append(_case("acquisition_rate_recompute",
                       rates["acquisition_rate"], 0.25, tolerance=1e-9))
    cases.append(_case("eligible_coverage_recompute",
                       rates["eligible_coverage"], 1.0 / 3.0, tolerance=1e-6))
    cases.append(_case("eligible_count_recompute",
                       rates["eligible_count"], 3))
    cases.append(_case("missing_reason_breakdown",
                       missing_reason_breakdown(sample),
                       {"embargo": 1, "no_electronic": 1, "paywall": 1}))
    cases.append(_case("attempt_statistics_retryable",
                       attempt_statistics([
                           _mini_record(STATUS_PENDING_SUPPLEMENT,
                                        retryable=True),
                           _mini_record(STATUS_UNOBTAINABLE, retryable=False),
                       ])["retryable_count"], 1))

    # 重复标识检测
    dup_records = [
        _mini_record(STATUS_ACQUIRED, record_id="A", title="Alpha One",
                     doi="10.1000/182"),
        _mini_record(STATUS_NOT_ACQUIRED, record_id="B", title="Beta Two",
                     doi="10.1000/182"),
    ]
    cases.append(_case("detect_duplicate_identifiers",
                       len(detect_duplicate_identifiers(dup_records)), 1))
    cases.append(_case("detect_duplicate_none",
                       len(detect_duplicate_identifiers([
                           _mini_record(STATUS_ACQUIRED, record_id="A",
                                        title="Alpha", doi="10.1000/1"),
                           _mini_record(STATUS_ACQUIRED, record_id="B",
                                        title="Beta", doi="10.1000/2"),
                       ])), 0))

    # 清单守恒
    reg_ok = FileRegistration(rel_path="017_fulltexts/FT001.md",
                              path="FT001.md", sha256="a" * 64,
                              size_bytes=10, verified=True)
    conserved_records = [
        _mini_record(STATUS_ACQUIRED, record_id="A", local_file="FT001.md",
                     file_verified=True),
    ]
    recon = reconcile_manifest(conserved_records, [reg_ok])
    cases.append(_case("reconcile_manifest_conserved",
                       recon["is_conserved"], True))
    broken = reconcile_manifest(
        [_mini_record(STATUS_ACQUIRED, record_id="A",
                      local_file="MISSING.md", file_verified=True)],
        [reg_ok])
    cases.append(_case("reconcile_manifest_detects_gap",
                       broken["is_conserved"], False))

    # 哈希清单聚合
    idx = build_index(
        [FileRegistration(path="b.txt", sha256=sha256_hex(b"b"),
                          size_bytes=1, verified=True),
         FileRegistration(path="a.txt", sha256=sha256_hex(b"a"),
                          size_bytes=1, verified=True)],
        generated_at="2026-01-01T00:00:00+00:00")
    cases.append(_case("index_file_count", idx["file_count"], 2))
    cases.append(_case("index_total_bytes", idx["total_bytes"], 2))
    cases.append(_case("index_digest_of_digests_recompute",
                       index_digest_recompute(idx),
                       idx["digest_of_digests"]))
    cases.append(_case("index_first_path_sorted",
                       idx["files"][0]["path"], "a.txt"))

    # dataclass JSON 往返一致
    record = FulltextRecord(
        record_id="FTX", title="Round Trip", doi="10.1000/182",
        status=STATUS_ACQUIRED, machine_readable=True,
        status_path=[STATUS_PENDING, STATUS_ACQUIRED],
        issues=["warning_demo"], sha256=sha256_hex(b"abc"), size_bytes=3,
        file_verified=True, retryable=False,
    )
    cases.append(_case("fulltext_record_roundtrip",
                       FulltextRecord.from_dict(record.to_dict()).to_dict(),
                       record.to_dict()))
    freg = FileRegistration(rel_path="017_fulltexts/FTX.md", path="FTX.md",
                            sha256=sha256_hex(b"x"), size_bytes=1,
                            recheck_sha256=sha256_hex(b"x"), recheck_bytes=1,
                            digest_match=True, size_match=True, verified=True)
    cases.append(_case("file_registration_roundtrip",
                       FileRegistration.from_dict(freg.to_dict()).to_dict(),
                       freg.to_dict()))
    transition = StatusTransition(src=STATUS_PENDING, dst=STATUS_ACQUIRED,
                                  justified=True, evidence_ref="FTX.md",
                                  at="2026-01-10")
    cases.append(_case("status_transition_roundtrip",
                       StatusTransition.from_dict(transition.to_dict()).to_dict(),
                       transition.to_dict()))
    rates_obj = RetrievalRates.from_dict(rates)
    cases.append(_case("retrieval_rates_roundtrip",
                       rates_obj.to_dict()["acquisition_rate"],
                       rates["acquisition_rate"], tolerance=1e-9))
    issue = SchemaIssue(path="records/A", message="demo", severity="warning")
    cases.append(_case("schema_issue_roundtrip",
                       SchemaIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    manifest = FulltextManifest(
        project_title="t", data_origin="SYNTHETIC_SELFTEST",
        records=[record], files=[freg], rates=rates,
        reconciliation=recon, duplicates=[{"key": "k", "record_ids": ["A"]}],
        issues=[issue], config={"k": 1},
    )
    restored = FulltextManifest.from_dict(manifest.to_dict())
    cases.append(_case("fulltext_manifest_roundtrip_records",
                       len(restored.records), 1))
    cases.append(_case("fulltext_manifest_roundtrip_files",
                       len(restored.files), 1))

    # 多格式渲染（纯内存，不落盘）
    rows = render_manifest_rows(manifest)
    cases.append(_case("render_manifest_rows_count", len(rows), 1))
    cases.append(_case("render_manifest_rows_status_label",
                       rows[0]["status_label"], "已获取"))
    jsonl = render_jsonl_records(manifest)
    cases.append(_case("render_jsonl_count", len(jsonl), 1))
    cases.append(_case("render_jsonl_strips_fulltext",
                       "fulltext_content" in jsonl[0], False))
    report = render_markdown(manifest)
    cases.append(_case("render_markdown_contains_record_id",
                       "FTX" in report, True))
    cases.append(_case("render_markdown_restates_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))

    return cases


# ---------------------------------------------------------------------------
# 11. Step017：真实执行、产物写出与程序化验收
# ---------------------------------------------------------------------------


class Step017(Step):
    """017 fulltext_retrieval：全文获取台账、哈希登记、状态机与守恒验收。"""

    SPEC_NUM = 17  # 与 steps_data.py 的 num=17 对应（审计按字面量校验）
    requires_human = True
    description = ("登记逐篇全文获取状态、缺失原因与文件 SHA-256，"
                   "复算获取率/覆盖率并做清单守恒与状态流转校验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: FulltextManifest | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Path] = []

    def _load(self) -> None:
        self.dataset = load_payload(self.ctx)
        self.dataset.config = dict(self.config)

    def _analyze(self) -> None:
        if self.dataset is None:
            raise FulltextSchemaError("台账未装载，无法分析")
        self.dataset = analyze_dataset(self.store, self.dataset, self.config)
        blocking = [i for i in self.dataset.issues if i.severity == "error"]
        if blocking:
            raise FulltextSchemaError(
                "输入材料不满足 017 状态/缺失原因/文件校验要求，停止产出：\n  - "
                + "\n  - ".join(str(i) for i in blocking[:12]))

    def _write(self) -> list[Path]:
        if self.dataset is None:
            raise FulltextSchemaError("台账未分析，无法写出产物")
        store = self.store
        dataset = self.dataset
        self.selftest_results = self_test()
        written: list[Path] = []

        # 主产物目录内的哈希清单（含完整 SHA-256 与字节大小）。
        written.append(store.write_json(ARTIFACT_INDEX, dataset.index))
        # 结构化 JSON 台账。
        written.append(store.write_json(ARTIFACT_MANIFEST_JSON,
                                        dataset.to_dict()))
        # 逐篇 CSV 明细。
        written.append(store.write_csv(
            ARTIFACT_RECORDS_CSV, render_manifest_rows(dataset),
            fieldnames=list(CSV_FIELDNAMES)))
        # 逐篇 JSONL 明细。
        written.append(store.write_jsonl(
            ARTIFACT_RECORDS_JSONL, render_jsonl_records(dataset)))
        # 人类可读报告。
        written.append(store.write_text(ARTIFACT_REPORT_MD,
                                        render_markdown(dataset)))
        # 内嵌自测记录。
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        # 核验汇总（率、守恒、重复、问题、哈希清单摘要）。
        written.append(store.write_json(ARTIFACT_VERIFICATION, {
            "generated_at": io.utc_now_iso(),
            "status_enum": list(RETRIEVAL_STATUSES),
            "missing_reason_enum": list(MISSING_REASONS),
            "rates": dataset.rates,
            "reconciliation": dataset.reconciliation,
            "duplicate_groups": dataset.duplicates,
            "issue_count": len(dataset.issues),
            "schema_issues": [i.to_dict() for i in dataset.issues],
            "index_file_count": dataset.index.get("file_count", 0),
            "index_digest_of_digests": dataset.index.get(
                "digest_of_digests", ""),
            "statement": "标识符格式校验不等于文献已核实；"
                         "文件 SHA-256 复核证明磁盘字节与登记一致，"
                         "不证明来源许可合法",
        }))
        # 目录内真实全文文件也在声明产物清单里。
        for reg in dataset.files:
            written.append(store.resolve(reg.rel_path))
        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        if self.dataset is None:
            raise FulltextSchemaError("台账丢失")
        return self.ctx.result(
            artifacts=written,
            metrics={
                "record_count": len(self.dataset.records),
                "acquired_count": self.dataset.rates.get("acquired_count", 0),
                "verified_file_count": self.dataset.rates.get(
                    "verified_file_count", 0),
                "acquisition_rate": self.dataset.rates.get(
                    "acquisition_rate", 0.0),
                "eligible_coverage": self.dataset.rates.get(
                    "eligible_coverage", 0.0),
                "index_file_count": self.dataset.index.get("file_count", 0),
                "duplicate_group_count": len(self.dataset.duplicates),
                "manifest_conserved": self.dataset.reconciliation.get(
                    "is_conserved", False),
                "schema_issue_count": len(self.dataset.issues),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="全文正文、获取状态与缺失原因均来自输入材料；程序只做写出、"
                 "字节级登记、状态机与守恒校验，不代写研究内容或替人判定不可获取",
        )

    def _read_json_safe(self, rel: str) -> dict[str, Any] | None:
        """读取一份 JSON 产物；缺失或损坏返回 None（由断言判失败，不兜底）。"""
        try:
            value = self.store.read_json(rel)
            return value if isinstance(value, dict) else None
        except (FileNotFoundError, OSError, ValueError):
            return None

    def _read_text_safe(self, rel: str) -> str:
        try:
            return self.store.read_text(rel)
        except (FileNotFoundError, OSError):
            return ""

    def _checks(self) -> list[Check]:
        """把 017 验收标准逐条转成基于产物内容 / 真实复算的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "台账未装载")]

        index = self._read_json_safe(ARTIFACT_INDEX)
        manifest_json = self._read_json_safe(ARTIFACT_MANIFEST_JSON)
        selftest_json = self._read_json_safe(ARTIFACT_SELFTEST)
        verification_json = self._read_json_safe(ARTIFACT_VERIFICATION)
        report_text = self._read_text_safe(ARTIFACT_REPORT_MD)
        dir_path = self.store.resolve(ARTIFACT_DIR)
        disk_files = sorted(
            (p for p in dir_path.iterdir()
             if p.is_file() and p.name != "_index.json"
             and not p.name.startswith(".")),
            key=lambda p: p.name,
        ) if dir_path.is_dir() else []

        # 1. 目录型产物内至少两个真实全文文件。
        min_files = int(self.config["min_artifact_files"])
        checks.append(Check(
            "artifact_dir_has_min_files",
            len(disk_files) >= min_files,
            f"目录内真实全文文件 {len(disk_files)} 个，要求 >= {min_files}",
            ARTIFACT_INDEX))

        # 2. _index.json 覆盖磁盘上每一个全文文件。
        index_paths = sorted(e.get("path", "") for e in index.get("files", [])) \
            if index else []
        disk_names = sorted(p.name for p in disk_files)
        checks.append(Check(
            "index_lists_every_disk_file",
            bool(index) and index.get("file_count") == len(disk_files)
            and index_paths == disk_names,
            f"清单文件 {len(index_paths)} / 磁盘文件 {len(disk_names)}",
            ARTIFACT_INDEX))

        # 3. 逐个文件把 _index.json 的 SHA-256 与磁盘重算值比对。
        recomputed_ok = False
        if index and disk_files:
            by_name = {p.name: p for p in disk_files}
            recomputed_ok = all(
                e.get("path", "") in by_name
                and io.sha256_file(by_name[e.get("path", "")]) == e.get("sha256")
                for e in index.get("files", [])
            )
        checks.append(Check(
            "index_sha256_matches_disk",
            recomputed_ok,
            "清单每项 SHA-256 与磁盘字节重算一致",
            ARTIFACT_INDEX))

        # 4. 逐个文件把 _index.json 的字节大小与磁盘 st_size 比对。
        size_ok = False
        if index and disk_files:
            by_name = {p.name: p for p in disk_files}
            size_ok = all(
                e.get("path", "") in by_name
                and by_name[e.get("path", "")].stat().st_size
                == e.get("size_bytes")
                for e in index.get("files", [])
            )
        checks.append(Check(
            "index_size_matches_disk",
            size_ok,
            "清单每项字节大小与磁盘 st_size 一致",
            ARTIFACT_INDEX))

        # 5. 清单里所有文件都通过登记/复核。
        checks.append(Check(
            "index_all_entries_verified",
            bool(index) and bool(index.get("files"))
            and all(e.get("verified") for e in index.get("files", [])),
            "清单内每个文件 verified 均为真",
            ARTIFACT_INDEX))

        # 6. 哈希之哈希与从清单独立重算一致。
        checks.append(Check(
            "index_digest_of_digests_consistent",
            bool(index) and index.get("digest_of_digests")
            == index_digest_recompute(index),
            "digest_of_digests 与清单单项哈希聚合重算一致",
            ARTIFACT_INDEX))

        # 7. 结构化台账的记录数与输入记录数守恒。
        checks.append(Check(
            "manifest_record_count_conserved",
            bool(manifest_json)
            and manifest_json.get("record_count") == len(dataset.records)
            and len(manifest_json.get("records", [])) == len(dataset.records),
            f"台账记录 {manifest_json.get('record_count') if manifest_json else 'NA'}"
            f" / 输入 {len(dataset.records)}",
            ARTIFACT_MANIFEST_JSON))

        # 8. CSV 行数与台账记录数一致。
        csv_rows = []
        if self.store.exists(ARTIFACT_RECORDS_CSV):
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RECORDS_CSV))
        checks.append(Check(
            "csv_row_count_matches_records",
            len(csv_rows) == len(dataset.records),
            f"CSV 行 {len(csv_rows)} / 记录 {len(dataset.records)}",
            ARTIFACT_RECORDS_CSV))

        # 9. JSONL 行数与台账记录数一致。
        jsonl_rows = []
        if self.store.exists(ARTIFACT_RECORDS_JSONL):
            jsonl_rows = io.read_jsonl(
                self.store.resolve(ARTIFACT_RECORDS_JSONL))
        checks.append(Check(
            "jsonl_row_count_matches_records",
            len(jsonl_rows) == len(dataset.records),
            f"JSONL 行 {len(jsonl_rows)} / 记录 {len(dataset.records)}",
            ARTIFACT_RECORDS_JSONL))

        # 10. 每条已获取记录都有被引用且校验通过的真实文件。
        index_verified_paths = {
            e.get("path") for e in index.get("files", [])
            if e.get("verified")
        } if index else set()
        acquired = [r for r in dataset.records if r.is_acquired]
        checks.append(Check(
            "acquired_records_have_verified_file",
            bool(acquired)
            and all(r.local_file in index_verified_paths and r.file_verified
                    for r in acquired),
            f"{sum(1 for r in acquired if r.local_file in index_verified_paths)}"
            f"/{len(acquired)} 已获取篇目具备校验通过的全文文件",
            ARTIFACT_INDEX))

        # 11. 每条非已获取篇目都有合法缺失原因与非空原因细节。
        non_acquired = [r for r in dataset.records if not r.is_acquired]
        checks.append(Check(
            "missing_reason_required_for_non_acquired",
            bool(non_acquired)
            and all(r.reason_code in MISSING_REASONS
                    and len(r.reason_detail.strip())
                    >= DEFAULT_MIN_REASON_DETAIL_CHARS
                    for r in non_acquired),
            f"{sum(1 for r in non_acquired if r.reason_code in MISSING_REASONS)}"
            f"/{len(non_acquired)} 非已获取篇目登记了合法原因",
            ARTIFACT_RECORDS_CSV))

        # 12. 全部状态都在枚举内。
        checks.append(Check(
            "status_enum_all_valid",
            bool(dataset.records)
            and all(r.status in RETRIEVAL_STATUSES for r in dataset.records),
            "全部篇目状态属于四态枚举",
            ARTIFACT_MANIFEST_JSON))

        # 13. 不存在"无依据的不可获取->已获取"跳转，且不可获取篇目无正文。
        unobtainable = [r for r in dataset.records
                        if r.status == STATUS_UNOBTAINABLE]
        checks.append(Check(
            "no_unjustified_unobtainable_to_acquired",
            not is_valid_transition(STATUS_UNOBTAINABLE, STATUS_ACQUIRED)
            and all(not r.fulltext_content.strip() and not r.local_file
                    for r in unobtainable),
            "状态机禁止无依据跳转，且不可获取篇目未附全文",
            ARTIFACT_VERIFICATION))

        # 14. 每条记录的程序推导状态路径逐对相邻流转合法。
        checks.append(Check(
            "status_paths_all_legal",
            bool(dataset.records)
            and all(not validate_transition_path(r.status_path)
                    for r in dataset.records),
            "全部篇目状态路径通过合法性复算",
            ARTIFACT_MANIFEST_JSON))

        # 15. 重复标识检测结果与产物记录一致。
        recompute_dups = detect_duplicate_identifiers(dataset.records)
        checks.append(Check(
            "duplicate_detection_consistent",
            bool(manifest_json)
            and len(manifest_json.get("duplicates", [])) == len(recompute_dups),
            f"产物重复组 {len(manifest_json.get('duplicates', [])) if manifest_json else 'NA'}"
            f" / 重算 {len(recompute_dups)}",
            ARTIFACT_MANIFEST_JSON))

        # 16. 清单守恒成立且与独立重算一致。
        recompute_recon = reconcile_manifest(dataset.records, dataset.files)
        checks.append(Check(
            "manifest_conservation_holds",
            bool(manifest_json)
            and manifest_json.get("reconciliation", {}).get("is_conserved")
            is True
            and recompute_recon["is_conserved"] is True,
            "记录数、引用文件、磁盘文件、校验通过数守恒",
            ARTIFACT_VERIFICATION))

        # 17. 获取率与覆盖率与从记录重算一致。
        recompute_rates = compute_retrieval_rates(dataset.records)
        checks.append(Check(
            "acquisition_rate_matches_recompute",
            bool(verification_json)
            and verification_json.get("rates", {}).get("acquisition_rate")
            == recompute_rates["acquisition_rate"]
            and manifest_json.get("rates", {}).get("acquisition_rate")
            == recompute_rates["acquisition_rate"]
            if manifest_json else False,
            "产物获取率与逐篇重算一致",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "coverage_matches_recompute",
            bool(verification_json)
            and verification_json.get("rates", {}).get("eligible_coverage")
            == recompute_rates["eligible_coverage"]
            if verification_json else False,
            "产物应获取覆盖率与逐篇重算一致",
            ARTIFACT_VERIFICATION))

        # 18. 内嵌自测全部通过且用例数达标。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(selftest_json)
            and selftest_json.get("total", 0) >= 40
            and selftest_json.get("passed") == selftest_json.get("total"),
            f"内嵌自测 {selftest_json.get('passed') if selftest_json else 'NA'}"
            f"/{selftest_json.get('total') if selftest_json else 'NA'} 通过",
            ARTIFACT_SELFTEST))

        # 19. 报告包含全部编号并回写验收标准原文。
        checks.append(Check(
            "report_contains_all_record_ids",
            bool(report_text)
            and all(r.record_id in report_text for r in dataset.records),
            "Markdown 报告包含全部篇目编号",
            ARTIFACT_REPORT_MD))
        checks.append(Check(
            "report_restates_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核",
            ARTIFACT_REPORT_MD))

        # 20. 结构化记录 JSON 往返一致。
        checks.append(Check(
            "structured_json_roundtrip",
            bool(dataset.records)
            and all(FulltextRecord.from_dict(r.to_dict()).to_dict()
                    == r.to_dict() for r in dataset.records),
            "逐篇记录 to_dict/from_dict 往返一致",
            ARTIFACT_MANIFEST_JSON))

        # 21. 无阻塞级 schema 错误。
        checks.append(Check(
            "no_blocking_schema_errors",
            not [i for i in dataset.issues if i.severity == "error"],
            f"阻塞级问题 {sum(1 for i in dataset.issues if i.severity == 'error')} 条",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step017


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检 / 整步 / 列出用例
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 017 fulltext_retrieval：全文台账、哈希登记与守恒验收")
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
