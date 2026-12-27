# -*- coding: utf-8 -*-
"""步骤 001/100 · topic_scoping（选题方向界定）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 与导师/自己梳理 2-3 个宽泛方向，各附一句为什么现在值得做
    输入  : 个人兴趣、导师方向、领域动态
    输出  : 2-3 个宽泛方向及动机说明
    产物  : outputs/001_directions.md
    验收  : 每个方向有可查证的近期文献或事件支撑；导师口头/书面确认进入预检索

本模块做的是一件真实、有限、可验证的软件工作：**把"方向候选 + 支撑证据
+ 导师确认"变成带 schema、带溯源、带核验状态、带程序化验收的结构化记录**。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出研究方向，不生成"看起来合理"的动机文字；
      方向标题与动机必须来自 ``inputs/001_directions.json``，缺输入即阻塞。
    * 不把"DOI 格式合法"谎称为"文献已查证"。离线模式只做标识符级核验，
      报告会显式写出核验层级；只有开启 online 且 Crossref 真正返回 200，
      才把 metadata_verified 置为 True。
    * 不代替导师确认。``requires_human = True``，确认记录必须来自
      ``inputs/001_supervisor_confirmation.json``，且逐字段校验。
    * 不把自检合成数据冒充真实材料：selftest 模式产出的每个文件都携带
      data_origin=SYNTHETIC_SELFTEST 标记。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包；所有文本规范化、标识符解析、
日期时间窗、评分、渲染、自测均在本文件内真实实现，可直接单跑：

    python 001_topic_scoping/s001_topic_scoping.py --self-test
    python 001_topic_scoping/s001_topic_scoping.py --selftest
    python -m research_agent run 001 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（001_topic_scoping/），不是 Python 包。
# 加入项目根，使 `python 001_topic_scoping/s001_topic_scoping.py --self-test`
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

STEP_NUM = 1
SLUG = "topic_scoping"
ARTIFACT_MD = "001_directions.md"
ARTIFACT_JSON = "001_directions.json"
ARTIFACT_EVIDENCE_CSV = "001_evidence.csv"
ARTIFACT_SCORES = "001_scores.json"
ARTIFACT_VERIFICATION = "001_verification.json"
ARTIFACT_SELFTEST = "001_self_test.json"

INPUT_DIRECTIONS = "001_directions"
INPUT_CONFIRMATION = "001_supervisor_confirmation"

MIN_DIRECTIONS = 2
MAX_DIRECTIONS = 3
MIN_MOTIVATION_CHARS = 8
MIN_EVIDENCE_PER_DIRECTION = 1
DEFAULT_RECENT_WINDOW_MONTHS = 24
DEFAULT_FUTURE_TOLERANCE_MONTHS = 3
DEFAULT_CROSSREF_TIMEOUT = 5.0
CROSSREF_ENDPOINT = "https://api.crossref.org/works/"

CONFIRMATION_METHODS = frozenset({
    "口头", "书面", "邮件", "会议纪要", "签名表", "oral", "written", "email",
})
EVIDENCE_KINDS = frozenset({
    "doi", "arxiv", "url", "isbn", "event", "report", "unknown",
})
VERIFICATION_LEVELS = (
    "identifier_only",       # 只有可解析标识，未联网
    "format_valid_local",    # 标识格式通过本地规则
    "crossref_verified",     # 联网拿到 Crossref 元数据
    "network_unavailable",   # 尝试联网但失败（如实记录）
    "not_found",             # 联网返回 404
    "unverifiable",          # 无可机读标识
)

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_PATTERN = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*|DOI:\s*)(10\.\d{4,9}/\S+)",
    re.IGNORECASE,
)
ARXIV_NEW_PATTERN = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$", re.IGNORECASE)
ARXIV_OLD_PATTERN = re.compile(r"^([a-z-]+(?:\.[A-Z]{2})?)/\d{7}(v\d+)?$",
                               re.IGNORECASE)
ARXIV_PREFIX_PATTERN = re.compile(
    r"(?:https?://arxiv\.org/abs/|arxiv:\s*|arXiv:\s*)([^\s]+)",
    re.IGNORECASE,
)
ISBN_PATTERN = re.compile(r"^(?:97[89][- ]?)?\d{1,5}[- ]?\d{1,7}[- ]?\d{1,7}[- ]?[\dX]$",
                          re.IGNORECASE)
URL_PATTERN = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
CN_DATE_PATTERN = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
ISO_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})$")
SLASH_DATE_PATTERN = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")

WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")

STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "using", "based", "towards", "toward", "via", "study", "studies",
    "的", "与", "和", "及", "在", "对", "中", "基于", "研究", "方法", "一个",
})

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class DirectionSchemaError(ValueError):
    """方向记录不符合 schema。"""


class EvidenceSchemaError(ValueError):
    """证据记录不符合 schema。"""


class IdentifierError(ValueError):
    """标识符无法解析为可机读形式。"""


class DateParseError(ValueError):
    """日期字段无法解析。"""


class ConfirmationError(ValueError):
    """导师确认记录不完整或不自洽。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class Evidence:
    """一条支撑证据。

    ``identifier`` 是可机读标识（规范化 DOI / arXiv ID / URL ...）；
    ``verification_level`` 只描述程序实际做到的核验层级，不夸大。
    """

    raw: str
    kind: str = "unknown"
    identifier: str = ""
    title: str = ""
    venue: str = ""
    date: str = ""
    url: str = ""
    note: str = ""
    verification_level: str = "unverifiable"
    metadata_verified: bool = False
    verification_detail: str = ""
    direction_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "kind": self.kind,
            "identifier": self.identifier,
            "title": self.title,
            "venue": self.venue,
            "date": self.date,
            "url": self.url,
            "note": self.note,
            "verification_level": self.verification_level,
            "metadata_verified": self.metadata_verified,
            "verification_detail": self.verification_detail,
            "direction_id": self.direction_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Evidence":
        return cls(
            raw=str(payload.get("raw", "")),
            kind=str(payload.get("kind", "unknown")),
            identifier=str(payload.get("identifier", "")),
            title=str(payload.get("title", "")),
            venue=str(payload.get("venue", "")),
            date=str(payload.get("date", "")),
            url=str(payload.get("url", "")),
            note=str(payload.get("note", "")),
            verification_level=str(payload.get("verification_level", "unverifiable")),
            metadata_verified=bool(payload.get("metadata_verified", False)),
            verification_detail=str(payload.get("verification_detail", "")),
            direction_id=str(payload.get("direction_id", "")),
        )

    @property
    def has_identifier(self) -> bool:
        return bool(self.identifier) and self.kind in {
            "doi", "arxiv", "url", "isbn", "event", "report"
        }

    @property
    def identity_key(self) -> str:
        """用于判重的稳定键；无标识时退化到规范化原文。"""
        return self.identifier or normalize_title(self.raw)


@dataclass
class SupervisorConfirmation:
    """导师（或自导模式下的研究者本人）书面/口头确认记录。"""

    approver: str = ""
    method: str = ""
    confirmed_at: str = ""
    statement: str = ""
    covered_direction_ids: list[str] = field(default_factory=list)
    evidence_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "approver": self.approver,
            "method": self.method,
            "confirmed_at": self.confirmed_at,
            "statement": self.statement,
            "covered_direction_ids": list(self.covered_direction_ids),
            "evidence_ref": self.evidence_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupervisorConfirmation":
        covered = payload.get("covered_direction_ids", [])
        if isinstance(covered, str):
            covered = [part.strip() for part in covered.split(",") if part.strip()]
        return cls(
            approver=str(payload.get("approver", "")),
            method=str(payload.get("method", "")),
            confirmed_at=str(payload.get("confirmed_at", "")),
            statement=str(payload.get("statement", "")),
            covered_direction_ids=[str(x) for x in covered],
            evidence_ref=str(payload.get("evidence_ref", "")),
        )


@dataclass
class Direction:
    """一个宽泛研究方向。标题与动机必须来自真实输入。"""

    id: str
    title: str
    motivation: str
    keywords: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "motivation": self.motivation,
            "keywords": list(self.keywords),
            "evidence": [e.to_dict() for e in self.evidence],
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Direction":
        raw_evidence = payload.get("evidence", [])
        if not isinstance(raw_evidence, list):
            raise DirectionSchemaError("evidence 必须是列表")
        keywords = payload.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        return cls(
            id=str(payload.get("id", "")),
            title=str(payload.get("title", "")),
            motivation=str(payload.get("motivation", "")),
            keywords=[str(k) for k in keywords],
            evidence=[Evidence.from_dict(e) if isinstance(e, Mapping) else
                      Evidence(raw=str(e)) for e in raw_evidence],
            created_at=str(payload.get("created_at", "")),
        )


@dataclass
class SchemaIssue:
    path: str
    message: str
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message,
                "severity": self.severity}

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class DirectionScore:
    """证据充分度的真实量化结果（不是主观打分）。"""

    direction_id: str
    evidence_count: int
    recent_count: int
    identifier_valid_count: int
    metadata_verified_count: int
    kind_diversity: int
    invalid_date_count: int
    recent_ratio: float
    identifier_ratio: float
    coverage_score: float
    rank: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "direction_id": self.direction_id,
            "evidence_count": self.evidence_count,
            "recent_count": self.recent_count,
            "identifier_valid_count": self.identifier_valid_count,
            "metadata_verified_count": self.metadata_verified_count,
            "kind_diversity": self.kind_diversity,
            "invalid_date_count": self.invalid_date_count,
            "recent_ratio": round(self.recent_ratio, 6),
            "identifier_ratio": round(self.identifier_ratio, 6),
            "coverage_score": round(self.coverage_score, 6),
            "rank": self.rank,
        }


@dataclass
class DirectionSet:
    project_title: str = ""
    directions: list[Direction] = field(default_factory=list)
    confirmation: SupervisorConfirmation | None = None
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "directions": [d.to_dict() for d in self.directions],
            "confirmation": self.confirmation.to_dict() if self.confirmation else None,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（Levenshtein / Jaro-Winkler / Jaccard 真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，用于标题指纹比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_title(text: str) -> str:
    """标题指纹：Unicode 折叠 -> 小写 -> 标点转空格 -> 去停用词 -> 排序词元。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens = [t for t in WORD_PATTERN.findall(folded) if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


def tokenize(text: str) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按词切。"""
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


def slugify(text: str, *, max_length: int = 60) -> str:
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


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


def normalized_similarity(left: str, right: str) -> float:
    """1 - 归一化编辑距离，范围 [0,1]。"""
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def jaro_similarity(left: str, right: str) -> float:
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
    transpositions = sum(1 for a, b in zip(seq1, seq2) if a != b) / 2.0
    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对共同前缀加权，前缀最长 4 字符。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for a, b in zip(str(left)[:4], str(right)[:4]):
        if a != b:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: str, right: str) -> float:
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def title_fingerprint(text: str) -> str:
    """给标题生成 16 进制指纹（FNV-1a 64 位），用于稳定判重键。"""
    normalized = normalize_title(text)
    h = 0xCBF29CE484222325
    for byte in normalized.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


# ---------------------------------------------------------------------------
# 4. 可机读标识符解析（DOI / arXiv / ISBN / URL / 事件）
# ---------------------------------------------------------------------------


def parse_doi(raw: str) -> str | None:
    """从多种写法中抽出规范化 DOI，失败返回 None。"""
    text = normalize_whitespace(raw).strip().rstrip(".,;)")
    prefixed = DOI_PREFIX_PATTERN.search(text)
    if prefixed:
        text = prefixed.group(1).rstrip(".,;)")
    if text.lower().startswith("doi:"):
        text = text[4:].strip()
    if DOI_PATTERN.match(text) and not CJK_RANGE.search(text):
        return text.lower()
    return None


def validate_doi(doi: str) -> bool:
    """本地格式校验。注意：格式合法 != 文献真实存在。"""
    if not isinstance(doi, str) or not doi:
        return False
    if not DOI_PATTERN.match(doi):
        return False
    prefix, _, suffix = doi.partition("/")
    registrant = prefix[3:]
    return registrant.isdigit() and 4 <= len(registrant) <= 9 and bool(suffix.strip())


def doi_resolve_url(doi: str) -> str:
    return "https://doi.org/" + urllib.parse.quote(doi, safe="/")


def parse_arxiv_id(raw: str) -> str | None:
    text = normalize_whitespace(raw).strip().rstrip(".,;)")
    prefixed = ARXIV_PREFIX_PATTERN.search(text)
    if prefixed:
        text = prefixed.group(1).rstrip(".,;)")
    if text.lower().startswith("arxiv:"):
        text = text[6:].strip()
    new_style = ARXIV_NEW_PATTERN.match(text)
    if new_style:
        return text.lower()
    if ARXIV_OLD_PATTERN.match(text):
        return text.lower()
    return None


def normalize_url(raw: str) -> str | None:
    """规范化 URL：补 scheme、去 fragment、去常见跟踪参数、小写域名。"""
    text = normalize_whitespace(raw)
    if not text:
        return None
    if not text.startswith(("http://", "https://")):
        candidate = "https://" + text
    else:
        candidate = text
    if not URL_PATTERN.match(candidate):
        return None
    parsed = urllib.parse.urlsplit(candidate)
    if not parsed.netloc or "." not in parsed.netloc:
        return None
    query_pairs = [
        (k, v) for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in {"utm_source", "utm_medium", "utm_campaign",
                             "utm_term", "utm_content", "fbclid", "gclid"}
    ]
    query = urllib.parse.urlencode(query_pairs)
    return urllib.parse.urlunsplit((
        parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"),
        query, "",
    ))


def parse_isbn(raw: str) -> str | None:
    text = normalize_whitespace(raw)
    if text.lower().startswith("isbn:"):
        text = text[5:].strip()
    if not ISBN_PATTERN.match(text):
        return None
    digits = "".join(ch for ch in text if ch.isdigit() or ch.upper() == "X")
    if len(digits) == 10:
        total = sum((10 - i) * (10 if ch.upper() == "X" else int(ch))
                    for i, ch in enumerate(digits))
        return digits if total % 11 == 0 else None
    if len(digits) == 13:
        total = sum((1 if i % 2 == 0 else 3) * int(ch)
                    for i, ch in enumerate(digits[:12]))
        check = (10 - total % 10) % 10
        return digits if check == int(digits[12]) else None
    return None


def classify_identifier(raw: str) -> tuple[str, str]:
    """返回 (kind, normalized_identifier)。无法解析时 kind=unknown。

    对事件类证据，允许以 ``event:<slug>|<日期>`` 形式提供可解析标识，
    这样"会议/政策/发布事件"也能进入程序化核验而不是被当成空字符串。
    """
    text = normalize_whitespace(raw)
    if not text:
        raise IdentifierError("标识符为空")
    lower = text.lower()
    if lower.startswith("event:"):
        body = text[6:].strip()
        if "|" not in body:
            raise IdentifierError("event 标识需为 event:<名称>|<YYYY-MM-DD>")
        name, _, when = body.partition("|")
        name = name.strip()
        when = when.strip()
        if not name:
            raise IdentifierError("event 名称为空")
        try:
            parsed = parse_date(when)
        except DateParseError as exc:
            raise IdentifierError(f"event 日期不可解析: {exc}") from exc
        return "event", f"event:{slugify(name, max_length=48)}|{parsed.isoformat()}"
    doi = parse_doi(text)
    if doi:
        return "doi", doi
    arxiv = parse_arxiv_id(text)
    if arxiv:
        return "arxiv", arxiv
    isbn = parse_isbn(text)
    if isbn:
        return "isbn", isbn
    url = normalize_url(text)
    if url:
        return "url", url
    raise IdentifierError(
        f"无法解析为可机读标识（DOI/arXiv/ISBN/URL/event）: {text[:80]!r}"
    )


def identifier_key(kind: str, identifier: str) -> str:
    return f"{kind}:{identifier.strip().lower()}"


# ---------------------------------------------------------------------------
# 5. 日期解析与"近期"判定
# ---------------------------------------------------------------------------


def parse_date(value: Any) -> date:
    """把常见日期写法解析为 date；缺月/缺日按 1 补齐并记录在调用方。"""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = normalize_whitespace(str(value or ""))
    if not text:
        raise DateParseError("日期为空")
    if text[:4].isdigit() and text[4:5] == "-" and "T" in text:
        text = text.split("T", 1)[0]
    patterns: list[tuple[re.Pattern[str], tuple[int, int, int]]] = [
        (ISO_DATE_PATTERN, (1, 2, 3)),
        (SLASH_DATE_PATTERN, (1, 2, 3)),
        (ISO_MONTH_PATTERN, (1, 2, 0)),
        (CN_DATE_PATTERN, (1, 2, 3)),
    ]
    for pattern, order in patterns:
        match = pattern.match(text)
        if not match:
            continue
        year = int(match.group(order[0]))
        month = int(match.group(order[1])) if order[1] else 1
        day = int(match.group(order[2])) if order[2] else 1
        try:
            return date(year, month, day)
        except ValueError as exc:
            raise DateParseError(f"非法日期 {text!r}: {exc}") from exc
    if YEAR_PATTERN.match(text):
        return date(int(text), 1, 1)
    raise DateParseError(
        f"不支持的日期写法 {text!r}；支持 YYYY-MM-DD / YYYY/MM/DD / "
        "YYYY-MM / YYYY / YYYY年M月D日 / ISO datetime"
    )


def months_between(earlier: date, reference: date) -> int:
    """从 earlier 到 reference 的整月数，可按日微调。"""
    months = (reference.year - earlier.year) * 12 + (reference.month - earlier.month)
    if reference.day < earlier.day:
        months -= 1
    return months


def is_recent(candidate: date, reference: date, *,
              window_months: int = DEFAULT_RECENT_WINDOW_MONTHS,
              future_tolerance: int = DEFAULT_FUTURE_TOLERANCE_MONTHS) -> bool:
    """近期 = 不早于窗口、且不晚于参考日超过未来容差。"""
    delta = months_between(candidate, reference)
    return -future_tolerance <= delta <= window_months


def summarize_dates(dates: Sequence[date], reference: date) -> dict[str, Any]:
    if not dates:
        return {"count": 0, "earliest": None, "latest": None, "span_months": 0}
    ordered = sorted(dates)
    return {
        "count": len(ordered),
        "earliest": ordered[0].isoformat(),
        "latest": ordered[-1].isoformat(),
        "span_months": months_between(ordered[0], ordered[-1]),
        "median_age_months": months_between(
            ordered[len(ordered) // 2], reference),
    }


# ---------------------------------------------------------------------------
# 6. 证据构建、离线核验、可选在线核验
# ---------------------------------------------------------------------------


def build_evidence(raw: Any, *, direction_id: str = "",
                   index: int = 0) -> Evidence:
    """把输入里的一条证据（字符串或对象）转成严格类型化的 Evidence。

    不补写任何缺失的标题/日期；缺日期会直接抛错，因为"近期支撑"
    是该步骤验收标准的一部分，无法靠猜测满足。
    """
    if isinstance(raw, str):
        payload: dict[str, Any] = {"raw": raw}
    elif isinstance(raw, Mapping):
        payload = dict(raw)
    else:
        raise EvidenceSchemaError(
            f"方向 {direction_id} 第 {index + 1} 条证据必须是字符串或对象，"
            f"实际为 {type(raw).__name__}"
        )
    text = normalize_whitespace(str(payload.get("raw", "")))
    explicit_identifier = normalize_whitespace(str(payload.get("identifier", "")))
    source = explicit_identifier or text
    if not source:
        raise EvidenceSchemaError(f"方向 {direction_id} 第 {index + 1} 条证据为空")
    try:
        kind, normalized = classify_identifier(source)
    except IdentifierError:
        kind, normalized = "unknown", ""
    date_text = normalize_whitespace(str(payload.get("date", "")))
    if not date_text:
        raise EvidenceSchemaError(
            f"方向 {direction_id} 第 {index + 1} 条证据缺 date 字段"
            "（验收要求『近期』，无法无日期判定）"
        )
    parsed = parse_date(date_text)
    return Evidence(
        raw=text or normalized,
        kind=kind,
        identifier=normalized,
        title=normalize_whitespace(str(payload.get("title", ""))),
        venue=normalize_whitespace(str(payload.get("venue", ""))),
        date=parsed.isoformat(),
        url=normalize_whitespace(str(payload.get("url", ""))),
        note=normalize_whitespace(str(payload.get("note", ""))),
        verification_level="unverifiable" if kind == "unknown" else "identifier_only",
        verification_detail="尚未执行核验",
        direction_id=direction_id,
    )


def verify_offline(evidence: Evidence) -> Evidence:
    """本地规则核验：只判定标识格式，不声称文献真实存在。"""
    evidence.metadata_verified = False
    if evidence.kind == "doi":
        ok = validate_doi(evidence.identifier)
        evidence.verification_level = "format_valid_local" if ok else "unverifiable"
        evidence.verification_detail = (
            "DOI 语法与注册者前缀规则通过；仅本地格式校验，未联网核对元数据"
            if ok else "DOI 格式不合规"
        )
        evidence.url = evidence.url or doi_resolve_url(evidence.identifier)
    elif evidence.kind == "arxiv":
        ok = bool(ARXIV_NEW_PATTERN.match(evidence.identifier) or
                  ARXIV_OLD_PATTERN.match(evidence.identifier))
        evidence.verification_level = "format_valid_local" if ok else "unverifiable"
        evidence.verification_detail = "arXiv ID 语法通过；未联网核对元数据" if ok \
            else "arXiv ID 格式不合规"
        evidence.url = evidence.url or f"https://arxiv.org/abs/{evidence.identifier}"
    elif evidence.kind == "isbn":
        evidence.verification_level = "format_valid_local"
        evidence.verification_detail = "ISBN 校验位通过；未联网核对书目"
    elif evidence.kind == "url":
        evidence.verification_level = "format_valid_local"
        evidence.verification_detail = "URL 语法通过；未联网抓取内容"
        evidence.url = evidence.url or evidence.identifier
    elif evidence.kind == "event":
        evidence.verification_level = "format_valid_local"
        evidence.verification_detail = "事件标识含名称与日期；需人工附件佐证"
    else:
        evidence.verification_level = "unverifiable"
        evidence.verification_detail = "无可机读标识，无法程序化核验"
    return evidence


def verify_doi_crossref(doi: str, *, timeout: float = DEFAULT_CROSSREF_TIMEOUT,
                        opener: Any = None) -> dict[str, Any]:
    """真实调用 Crossref REST API 核对 DOI 元数据。

    网络失败/超时/404 一律如实记录，绝不返回"已验证"的假结果。
    ``opener`` 可注入用于自测的假 opener（仅测试用，生产路径为 urllib）。
    """
    if not validate_doi(doi):
        return {"status": "unverifiable", "reason": "DOI 格式不合规",
                "http_status": None}
    url = CROSSREF_ENDPOINT + urllib.parse.quote(doi, safe="/")
    request = urllib.request.Request(
        url, headers={"User-Agent": "research-agent/1.0 (mailto:unused@example.org)"})
    try:
        if opener is not None:
            response = opener.open(request, timeout=timeout)
        else:
            response = urllib.request.urlopen(request, timeout=timeout)
        with response:
            status = getattr(response, "status", 200)
            body = response.read().decode("utf-8", errors="replace")
        if status != 200:
            return {"status": "not_found", "http_status": status,
                    "reason": f"Crossref 返回 HTTP {status}"}
        payload = json.loads(body)
        message = payload.get("message", {})
        title = message.get("title") or []
        issued = message.get("issued", {}).get("date-parts", [[None]])[0]
        return {
            "status": "crossref_verified",
            "http_status": 200,
            "title": title[0] if title else "",
            "container": (message.get("container-title") or [""])[0],
            "issued_year": issued[0] if issued else None,
            "doi": message.get("DOI", doi),
            "type": message.get("type", ""),
        }
    except urllib.error.HTTPError as exc:
        return {"status": "not_found", "http_status": exc.code,
                "reason": f"Crossref HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"status": "network_unavailable", "http_status": None,
                "reason": f"网络不可用: {type(exc).__name__}"}
    except (json.JSONDecodeError, KeyError, TypeError, IndexError) as exc:
        return {"status": "network_unavailable", "http_status": None,
                "reason": f"Crossref 响应无法解析: {type(exc).__name__}"}


def verify_evidence(evidence: Evidence, *, online: bool = False,
                    timeout: float = DEFAULT_CROSSREF_TIMEOUT,
                    opener: Any = None) -> Evidence:
    evidence = verify_offline(evidence)
    if not online or evidence.kind != "doi":
        return evidence
    result = verify_doi_crossref(evidence.identifier, timeout=timeout, opener=opener)
    evidence.verification_level = result["status"]
    evidence.verification_detail = result.get("reason", "Crossref 元数据已返回")
    if result["status"] == "crossref_verified":
        evidence.metadata_verified = True
        evidence.title = evidence.title or str(result.get("title", ""))
        evidence.venue = evidence.venue or str(result.get("container", ""))
        evidence.url = evidence.url or doi_resolve_url(evidence.identifier)
    return evidence


def deduplicate_evidence(rows: Sequence[Evidence],
                         *, threshold: float = 0.90) -> tuple[list[Evidence], list[dict[str, Any]]]:
    """按标识键判重，再对无标识项做标题相似度判重，返回 (保留, 丢弃记录)。"""
    kept: list[Evidence] = []
    removed: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for evidence in rows:
        key = identifier_key(evidence.kind, evidence.identifier) \
            if evidence.identifier else ""
        if key and key in seen:
            removed.append({"raw": evidence.raw, "reason": "duplicate_identifier",
                            "duplicate_of": kept[seen[key]].raw,
                            "key": key})
            continue
        fuzzy_hit: tuple[int, float] | None = None
        if not key:
            for i, existing in enumerate(kept):
                if existing.identifier:
                    continue
                sim = jaro_winkler(normalize_title(evidence.raw),
                                   normalize_title(existing.raw))
                if sim >= threshold:
                    fuzzy_hit = (i, sim)
                    break
        if fuzzy_hit:
            i, sim = fuzzy_hit
            removed.append({"raw": evidence.raw, "reason": "fuzzy_duplicate",
                            "duplicate_of": kept[i].raw,
                            "similarity": round(sim, 6)})
            continue
        if key:
            seen[key] = len(kept)
        kept.append(evidence)
    return kept, removed


def find_conflicting_evidence(rows: Sequence[Evidence]) -> list[dict[str, Any]]:
    """同一标识出现互相矛盾的日期时列出冲突，不静默覆盖。"""
    by_key: dict[str, list[Evidence]] = {}
    for evidence in rows:
        if evidence.identifier:
            by_key.setdefault(identifier_key(evidence.kind, evidence.identifier),
                              []).append(evidence)
    conflicts = []
    for key, group in by_key.items():
        dates = {e.date for e in group if e.date}
        if len(dates) > 1:
            conflicts.append({"key": key, "dates": sorted(dates),
                              "count": len(group)})
    return conflicts


# ---------------------------------------------------------------------------
# 7. Schema 校验（返回全部问题，不遇错即停）
# ---------------------------------------------------------------------------


def validate_evidence(evidence: Evidence, *, path: str,
                      reference: date,
                      window_months: int,
                      future_tolerance: int) -> list[SchemaIssue]:
    issues: list[SchemaIssue] = []
    if not evidence.raw and not evidence.identifier:
        issues.append(SchemaIssue(path, "证据原文与标识均为空"))
    if not evidence.identifier:
        issues.append(SchemaIssue(path, "缺少可机读标识，无法查证"))
    if evidence.kind not in EVIDENCE_KINDS:
        issues.append(SchemaIssue(path, f"未知证据类型 {evidence.kind!r}"))
    if not evidence.date:
        issues.append(SchemaIssue(path, "缺日期"))
    else:
        try:
            parsed = parse_date(evidence.date)
            if not is_recent(parsed, reference, window_months=window_months,
                             future_tolerance=future_tolerance):
                issues.append(SchemaIssue(
                    path, f"日期 {parsed.isoformat()} 不在近期窗口内", "warning"))
        except DateParseError as exc:
            issues.append(SchemaIssue(path, str(exc)))
    if evidence.kind == "doi" and evidence.identifier and not validate_doi(evidence.identifier):
        issues.append(SchemaIssue(path, f"DOI 格式不合规: {evidence.identifier}"))
    if evidence.verification_level not in VERIFICATION_LEVELS:
        issues.append(SchemaIssue(path,
                                  f"非法核验层级 {evidence.verification_level!r}"))
    return issues


def validate_direction(direction: Direction, *, index: int,
                       reference: date,
                       window_months: int,
                       future_tolerance: int) -> list[SchemaIssue]:
    path = f"directions[{index}]"
    issues: list[SchemaIssue] = []
    if not direction.id.strip():
        issues.append(SchemaIssue(f"{path}.id", "方向 id 为空"))
    if not direction.title.strip():
        issues.append(SchemaIssue(f"{path}.title", "方向标题为空"))
    if len(direction.motivation.strip()) < MIN_MOTIVATION_CHARS:
        issues.append(SchemaIssue(
            f"{path}.motivation",
            f"动机说明少于 {MIN_MOTIVATION_CHARS} 字符（必须说明为什么现在值得做）"))
    if len(direction.evidence) < MIN_EVIDENCE_PER_DIRECTION:
        issues.append(SchemaIssue(
            f"{path}.evidence",
            f"支撑证据不足 {MIN_EVIDENCE_PER_DIRECTION} 条"))
    for j, evidence in enumerate(direction.evidence):
        issues.extend(validate_evidence(
            evidence, path=f"{path}.evidence[{j}]", reference=reference,
            window_months=window_months, future_tolerance=future_tolerance))
    return issues


def validate_direction_set(dataset: DirectionSet, *,
                           reference: date,
                           window_months: int,
                           future_tolerance: int) -> list[SchemaIssue]:
    issues: list[SchemaIssue] = []
    count = len(dataset.directions)
    if not MIN_DIRECTIONS <= count <= MAX_DIRECTIONS:
        issues.append(SchemaIssue(
            "directions", f"方向数 {count} 不在 [{MIN_DIRECTIONS},{MAX_DIRECTIONS}] 区间"))
    ids = [d.id for d in dataset.directions]
    if len(set(ids)) != len(ids):
        issues.append(SchemaIssue("directions[].id", "方向 id 重复"))
    for i, direction in enumerate(dataset.directions):
        issues.extend(validate_direction(
            direction, index=i, reference=reference,
            window_months=window_months, future_tolerance=future_tolerance))
    titles = [normalize_title(d.title) for d in dataset.directions]
    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            sim = token_jaccard(titles[i], titles[j])
            if sim >= 0.85:
                issues.append(SchemaIssue(
                    f"directions[{i},{j}]",
                    f"两个方向标题词元重合度 {sim:.3f}，疑似重复", "warning"))
    return issues


def validate_confirmation(confirmation: SupervisorConfirmation | None,
                          dataset: DirectionSet, *,
                          reference: date) -> list[SchemaIssue]:
    """导师确认的逐字段校验；任何一项不满足都不得进入预检索。"""
    issues: list[SchemaIssue] = []
    if confirmation is None:
        return [SchemaIssue("supervisor_confirmation", "缺少导师确认记录")]
    if not confirmation.approver.strip():
        issues.append(SchemaIssue("supervisor_confirmation.approver", "确认人为空"))
    if confirmation.method.strip() not in CONFIRMATION_METHODS:
        issues.append(SchemaIssue(
            "supervisor_confirmation.method",
            f"确认方式 {confirmation.method!r} 不在 {sorted(CONFIRMATION_METHODS)}"))
    if not confirmation.statement.strip():
        issues.append(SchemaIssue("supervisor_confirmation.statement", "确认意见为空"))
    if not confirmation.confirmed_at.strip():
        issues.append(SchemaIssue("supervisor_confirmation.confirmed_at", "确认日期为空"))
    else:
        try:
            when = parse_date(confirmation.confirmed_at)
            if when > reference:
                issues.append(SchemaIssue(
                    "supervisor_confirmation.confirmed_at",
                    f"确认日期 {when.isoformat()} 晚于运行日期 {reference.isoformat()}"))
        except DateParseError as exc:
            issues.append(SchemaIssue("supervisor_confirmation.confirmed_at", str(exc)))
    expected = {d.id for d in dataset.directions}
    covered = set(confirmation.covered_direction_ids)
    missing = expected - covered
    if missing:
        issues.append(SchemaIssue(
            "supervisor_confirmation.covered_direction_ids",
            f"确认未覆盖方向 {sorted(missing)}"))
    extra = covered - expected
    if extra:
        issues.append(SchemaIssue(
            "supervisor_confirmation.covered_direction_ids",
            f"确认包含不存在的方向 {sorted(extra)}"))
    return issues


# ---------------------------------------------------------------------------
# 8. 证据充分度评分（完全由可复算的计数构成）
# ---------------------------------------------------------------------------


def score_direction(direction: Direction, *, reference: date,
                    window_months: int,
                    future_tolerance: int) -> DirectionScore:
    rows = direction.evidence
    recent = 0
    valid_identifier = 0
    metadata_verified = 0
    invalid_dates = 0
    kinds: set[str] = set()
    for evidence in rows:
        if evidence.identifier and evidence.kind != "unknown":
            valid_identifier += 1
            kinds.add(evidence.kind)
        if evidence.metadata_verified:
            metadata_verified += 1
        if evidence.date:
            try:
                if is_recent(parse_date(evidence.date), reference,
                             window_months=window_months,
                             future_tolerance=future_tolerance):
                    recent += 1
            except DateParseError:
                # 不静默吞掉：计入无效日期数并写入评分产物，
                # schema 校验会另外把它作为错误列出。
                invalid_dates += 1
    n = len(rows)
    recent_ratio = recent / n if n else 0.0
    identifier_ratio = valid_identifier / n if n else 0.0
    diversity = len(kinds)
    # 评分公式（公开、可复算）：0.40 标识合规 + 0.35 近期比例
    # + 0.15 来源种类 + 0.10 元数据已核验比例；数量用饱和项单独计入标识合规。
    saturation = 0.0 if n == 0 else min(1.0, math.log1p(n) / math.log1p(4))
    coverage = (0.40 * identifier_ratio * (0.5 + 0.5 * saturation)
                + 0.35 * recent_ratio
                + 0.15 * min(1.0, diversity / 3.0)
                + 0.10 * (metadata_verified / n if n else 0.0))
    return DirectionScore(
        direction_id=direction.id,
        evidence_count=n,
        recent_count=recent,
        identifier_valid_count=valid_identifier,
        metadata_verified_count=metadata_verified,
        kind_diversity=diversity,
        invalid_date_count=invalid_dates,
        recent_ratio=recent_ratio,
        identifier_ratio=identifier_ratio,
        coverage_score=coverage,
    )


def rank_directions(scores: Sequence[DirectionScore]) -> list[DirectionScore]:
    ordered = sorted(scores,
                     key=lambda s: (-s.coverage_score, -s.evidence_count,
                                    s.direction_id))
    for rank, score in enumerate(ordered, 1):
        score.rank = rank
    return list(ordered)


def score_summary(scores: Sequence[DirectionScore]) -> dict[str, Any]:
    if not scores:
        return {"count": 0, "mean": 0.0, "min": 0.0, "max": 0.0}
    values = [s.coverage_score for s in scores]
    return {
        "count": len(values),
        "mean": round(sum(values) / len(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
        "total_evidence": sum(s.evidence_count for s in scores),
        "total_recent": sum(s.recent_count for s in scores),
        "total_metadata_verified": sum(s.metadata_verified_count for s in scores),
    }


# ---------------------------------------------------------------------------
# 9. 输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    return {
        "recent_window_months": int(ctx.config_value(
            "recent_window_months", DEFAULT_RECENT_WINDOW_MONTHS)),
        "future_tolerance_months": int(ctx.config_value(
            "future_tolerance_months", DEFAULT_FUTURE_TOLERANCE_MONTHS)),
        "verify_doi_online": bool(ctx.config_value("verify_doi_online", False)),
        "crossref_timeout": float(ctx.config_value(
            "crossref_timeout", DEFAULT_CROSSREF_TIMEOUT)),
        "reference_date": str(ctx.config_value("reference_date", "")),
        "min_directions": MIN_DIRECTIONS,
        "max_directions": MAX_DIRECTIONS,
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    raw = str(config.get("reference_date", "")).strip()
    return parse_date(raw) if raw else date.today()


def load_payload(ctx: Any) -> DirectionSet:
    payload = ctx.require_input(INPUT_DIRECTIONS, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise DirectionSchemaError("001_directions.json 顶层必须是对象")
    raw_directions = payload.get("directions")
    if not isinstance(raw_directions, list):
        raise DirectionSchemaError("001_directions.json 缺 directions 数组")
    directions: list[Direction] = []
    for index, item in enumerate(raw_directions):
        if not isinstance(item, Mapping):
            raise DirectionSchemaError(f"directions[{index}] 不是对象")
        raw_keywords = item.get("keywords", [])
        if isinstance(raw_keywords, str):
            keywords = [k.strip() for k in raw_keywords.split(",") if k.strip()]
        elif isinstance(raw_keywords, list):
            keywords = [str(k) for k in raw_keywords]
        else:
            raise DirectionSchemaError(
                f"directions[{index}].keywords 必须是字符串或数组")
        raw_evidence = item.get("evidence", [])
        if not isinstance(raw_evidence, list):
            raise DirectionSchemaError(
                f"directions[{index}].evidence 必须是数组")
        # 关键：把"原始输入"交给 build_evidence 解析，不要先经
        # Direction.from_dict 转成 Evidence 再解析一次（会丢失 raw/date 语义）。
        built: list[Evidence] = [
            build_evidence(raw, direction_id=str(item.get("id", "")), index=j)
            for j, raw in enumerate(raw_evidence)
        ]
        directions.append(Direction(
            id=str(item.get("id", "")),
            title=str(item.get("title", "")),
            motivation=str(item.get("motivation", "")),
            keywords=keywords,
            evidence=built,
            created_at=str(item.get("created_at", "")),
        ))
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return DirectionSet(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        directions=directions,
        data_origin=origin,
        notice=normalize_whitespace(str(payload.get("notice", ""))),
    )


def load_confirmation(ctx: Any) -> SupervisorConfirmation:
    payload = ctx.require_input(INPUT_CONFIRMATION, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise ConfirmationError("001_supervisor_confirmation.json 顶层必须是对象")
    if bool(payload.get("confirmed")) is False:
        raise ConfirmationError("输入明确标注 confirmed=false，不得进入预检索")
    return SupervisorConfirmation.from_dict(payload)


# ---------------------------------------------------------------------------
# 10. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_evidence_rows(dataset: DirectionSet) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for direction in dataset.directions:
        for evidence in direction.evidence:
            rows.append({
                "direction_id": direction.id,
                "kind": evidence.kind,
                "identifier": evidence.identifier,
                "date": evidence.date,
                "title": evidence.title,
                "venue": evidence.venue,
                "url": evidence.url,
                "verification_level": evidence.verification_level,
                "metadata_verified": evidence.metadata_verified,
                "verification_detail": evidence.verification_detail,
                "raw": evidence.raw,
            })
    return rows


def render_direction_rows(dataset: DirectionSet,
                          scores: Mapping[str, DirectionScore]) -> list[dict[str, Any]]:
    rows = []
    for direction in dataset.directions:
        score = scores.get(direction.id)
        rows.append({
            "id": direction.id,
            "title": direction.title,
            "motivation": direction.motivation,
            "keywords": ", ".join(direction.keywords),
            "evidence_count": len(direction.evidence),
            "coverage_score": round(score.coverage_score, 6) if score else 0.0,
            "rank": score.rank if score else 0,
        })
    return rows


def render_markdown(dataset: DirectionSet,
                    scores: Sequence[DirectionScore],
                    issues: Sequence[SchemaIssue],
                    checks: Sequence[Check],
                    config: Mapping[str, Any],
                    reference: date) -> str:
    by_id = {s.direction_id: s for s in scores}
    lines: list[str] = []
    lines.append("# 001 选题方向界定记录")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 判定参考日期：{reference.isoformat()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 近期窗口：{config['recent_window_months']} 个月；"
                 f"未来容差：{config['future_tolerance_months']} 个月")
    lines.append(f"- DOI 在线核验：{'开启' if config['verify_doi_online'] else '关闭（仅本地格式核验）'}")
    lines.append("")
    lines.append("> 本文件由程序渲染，方向标题、动机、证据均来自输入材料；"
                 "程序不代写研究内容。标识符格式通过不等于文献已核实。")
    lines.append("")
    lines.append("## 1. 方向清单")
    lines.append("")
    for direction in dataset.directions:
        score = by_id.get(direction.id)
        lines.append(f"### {direction.id} · {direction.title}")
        lines.append("")
        lines.append(f"**为什么现在值得做**：{direction.motivation}")
        lines.append("")
        if direction.keywords:
            lines.append(f"**关键词**：{', '.join(direction.keywords)}")
            lines.append("")
        lines.append("**支撑证据**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["标识类型", "标识", "日期", "题名/说明", "核验层级", "元数据已核实"],
            [[e.kind, e.identifier or "（无可机读标识）", e.date,
              e.title or e.raw[:60], e.verification_level,
              "是" if e.metadata_verified else "否"]
             for e in direction.evidence],
        ))
        if score:
            lines.append(f"**证据充分度**：{score.coverage_score:.4f} "
                         f"（证据 {score.evidence_count} 条，近期 {score.recent_count} 条，"
                         f"标识合规 {score.identifier_valid_count} 条，"
                         f"来源种类 {score.kind_diversity} 类，"
                         f"元数据已核实 {score.metadata_verified_count} 条，"
                         f"排序第 {score.rank}）")
            lines.append("")
    lines.append("## 2. 导师确认")
    lines.append("")
    if dataset.confirmation:
        c = dataset.confirmation
        lines.append(io.markdown_table(
            ["字段", "值"],
            [["确认人", c.approver], ["方式", c.method],
             ["日期", c.confirmed_at], ["覆盖方向", ", ".join(c.covered_direction_ids)],
             ["意见", c.statement], ["佐证引用", c.evidence_ref or "（无）"]],
        ))
    else:
        lines.append("（无确认记录）")
    lines.append("")
    lines.append("## 3. 证据充分度汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["方向", "证据数", "近期数", "标识合规", "元数据已核实", "来源种类",
         "近期比例", "标识比例", "充分度", "排序"],
        [[s.direction_id, s.evidence_count, s.recent_count,
          s.identifier_valid_count, s.metadata_verified_count,
          s.kind_diversity, f"{s.recent_ratio:.3f}",
          f"{s.identifier_ratio:.3f}", f"{s.coverage_score:.4f}", s.rank]
         for s in scores],
    ))
    lines.append("")
    lines.append("## 4. Schema 校验结果")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无校验问题。")
    lines.append("")
    lines.append("## 5. 验收标准程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail or c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 6. 核验层级说明")
    lines.append("")
    lines.append(io.markdown_table(
        ["层级", "含义"],
        [["identifier_only", "存在可机读标识，尚未执行核验"],
         ["format_valid_local", "本地语法/校验位通过，未联网核对元数据"],
         ["crossref_verified", "Crossref 返回 200 且解析出元数据"],
         ["network_unavailable", "尝试联网失败，如实记录"],
         ["not_found", "在线服务返回 404"],
         ["unverifiable", "无可机读标识，需人工补充"]],
    ))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测：每个文件都自带真实可运行测试
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("doi_from_url",
                       parse_doi("https://doi.org/10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("doi_prefixed", parse_doi("DOI: 10.5555/xyz_1"),
                       "10.5555/xyz_1"))
    cases.append(_case("doi_bare", parse_doi("10.1000/182"), "10.1000/182"))
    cases.append(_case("doi_reject_cjk", parse_doi("10.1000/中文"), None))
    cases.append(_case("doi_validate_good", validate_doi("10.1234/abc"), True))
    cases.append(_case("doi_validate_bad", validate_doi("10.12/abc"), False))
    cases.append(_case("doi_resolve_url", doi_resolve_url("10.1000/182"),
                       "https://doi.org/10.1000/182"))
    cases.append(_case("arxiv_new", parse_arxiv_id("arXiv:2401.01234v2"),
                       "2401.01234v2"))
    cases.append(_case("arxiv_abs_url",
                       parse_arxiv_id("https://arxiv.org/abs/2305.12345"),
                       "2305.12345"))
    cases.append(_case("arxiv_old", parse_arxiv_id("cs.LG/0101001"),
                       "cs.lg/0101001"))
    cases.append(_case("arxiv_invalid", parse_arxiv_id("not-an-id"), None))
    cases.append(_case("url_normalize",
                       normalize_url("Example.COM/path/?utm_source=x#frag"),
                       "https://example.com/path"))
    cases.append(_case("url_invalid", normalize_url("not a url with spaces"), None))
    cases.append(_case("isbn10_valid", parse_isbn("0-306-40615-2"),
                       "0306406152"))
    cases.append(_case("isbn10_invalid", parse_isbn("0-306-40615-3"), None))
    cases.append(_case("isbn13_valid", parse_isbn("978-3-16-148410-0"),
                       "9783161484100"))
    cases.append(_case("classify_doi", classify_identifier("10.1000/182")[0], "doi"))
    cases.append(_case("classify_event",
                       classify_identifier("event:NeurIPS 2025|2025-12-02")[0],
                       "event"))
    event_bad_ok = False
    try:
        classify_identifier("event:NoDate")
    except IdentifierError:
        event_bad_ok = True
    cases.append(_case("classify_event_bad_raises", event_bad_ok, True))
    cases.append(_case("date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("date_month", parse_date("2025-03").isoformat(),
                       "2025-03-01"))
    cases.append(_case("date_year", parse_date("2025").isoformat(), "2025-01-01"))
    cases.append(_case("date_cn", parse_date("2025年3月14日").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_datetime",
                       parse_date("2025-03-14T10:11:12Z").isoformat(),
                       "2025-03-14"))
    date_bad_ok = False
    try:
        parse_date("2025-02-30")
    except DateParseError:
        date_bad_ok = True
    cases.append(_case("date_invalid_raises", date_bad_ok, True))
    ref = date(2026, 1, 1)
    cases.append(_case("months_between", months_between(date(2025, 1, 1), ref), 12))
    cases.append(_case("months_between_partial",
                       months_between(date(2025, 1, 31), date(2026, 1, 15)), 11))
    cases.append(_case("recent_true", is_recent(date(2025, 6, 1), ref), True))
    cases.append(_case("recent_false", is_recent(date(2020, 1, 1), ref), False))
    cases.append(_case("recent_future_tolerance",
                       is_recent(date(2026, 2, 1), ref, future_tolerance=3), True))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("jaro_winkler_value",
                       jaro_winkler("MARTHA", "MARHTA"), 0.9611111111111111,
                       tolerance=1e-9))
    cases.append(_case("jaccard_identical", token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("title_fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("slugify", slugify("Hello, World! 2025"), "hello-world-2025"))
    e1 = build_evidence({"raw": "10.1000/182", "date": "2025-06-01"},
                        direction_id="D1", index=0)
    cases.append(_case("build_evidence_kind", e1.kind, "doi"))
    cases.append(_case("build_evidence_date", e1.date, "2025-06-01"))
    cases.append(_case("build_evidence_no_verify_yet",
                       e1.metadata_verified, False))
    e1 = verify_offline(e1)
    cases.append(_case("offline_level", e1.verification_level,
                       "format_valid_local"))
    cases.append(_case("offline_no_metadata_claim", e1.metadata_verified, False))
    cases.append(_case("offline_url", e1.url, "https://doi.org/10.1000/182"))
    build_missing_date_ok = False
    try:
        build_evidence({"raw": "10.1000/182"}, direction_id="D1", index=0)
    except EvidenceSchemaError:
        build_missing_date_ok = True
    cases.append(_case("build_evidence_requires_date",
                       build_missing_date_ok, True))
    duplicate = build_evidence({"raw": "DOI:10.1000/182", "date": "2025-06-01"},
                               direction_id="D1", index=1)
    kept, removed = deduplicate_evidence([e1, duplicate])
    cases.append(_case("dedup_keeps_one", len(kept), 1))
    cases.append(_case("dedup_reason", removed[0]["reason"],
                       "duplicate_identifier"))
    noid_a = build_evidence({"raw": "某内部技术报告", "date": "2025-01-01"})
    noid_b = build_evidence({"raw": "某内部技术报告", "date": "2025-01-01"})
    kept2, removed2 = deduplicate_evidence([noid_a, noid_b])
    cases.append(_case("dedup_fuzzy", len(kept2), 1))
    cases.append(_case("dedup_fuzzy_reason", removed2[0]["reason"],
                       "fuzzy_duplicate"))
    conflict_a = build_evidence({"raw": "10.1000/182", "date": "2025-01-01"})
    conflict_b = build_evidence({"raw": "10.1000/182", "date": "2024-01-01"})
    cases.append(_case("conflict_detected",
                       len(find_conflicting_evidence([conflict_a, conflict_b])), 1))
    d = Direction(id="D1", title="可信科研智能体",
                  motivation="因为近年出现可核验的方法学缺口，值得现在研究",
                  evidence=[e1,
                            build_evidence({"raw": "arXiv:2401.01234",
                                            "date": "2025-09-01"},
                                           direction_id="D1", index=1)])
    d2 = Direction(id="D2", title="文献判重算法",
                   motivation="因为多库导出重复率居高不下，值得现在研究",
                   evidence=[build_evidence({"raw": "10.5555/dedup",
                                             "date": "2025-11-01"},
                                            direction_id="D2", index=0)])
    for direction in (d, d2):
        direction.evidence = [verify_offline(x) for x in direction.evidence]
    dataset = DirectionSet(project_title="自检项目", directions=[d, d2],
                           data_origin="SYNTHETIC_SELFTEST",
                           notice=SELFTEST_NOTICE)
    dataset.confirmation = SupervisorConfirmation(
        approver="测试导师", method="书面", confirmed_at="2025-12-01",
        statement="同意进入预检索",
        covered_direction_ids=["D1", "D2"])
    issues = validate_direction_set(
        dataset, reference=ref, window_months=24, future_tolerance=3)
    errors = [i for i in issues if i.severity == "error"]
    cases.append(_case("schema_no_errors", len(errors), 0))
    conf_issues = validate_confirmation(dataset.confirmation, dataset,
                                        reference=ref)
    cases.append(_case("confirmation_valid", len(conf_issues), 0))
    bad_conf = SupervisorConfirmation(
        approver="", method="未知方式", confirmed_at="", statement="",
        covered_direction_ids=["D1"])
    cases.append(_case("confirmation_invalid_detected",
                       len(validate_confirmation(bad_conf, dataset,
                                                 reference=ref)) >= 5, True))
    scored = rank_directions([
        score_direction(d, reference=ref, window_months=24,
                        future_tolerance=3),
        score_direction(d2, reference=ref, window_months=24,
                        future_tolerance=3),
    ])
    cases.append(_case("score_two", len(scored), 2))
    cases.append(_case("score_ranked_first", scored[0].rank, 1))
    cases.append(_case("score_bounded",
                       all(0.0 <= s.coverage_score <= 1.0 for s in scored), True))
    cases.append(_case("score_more_evidence_higher",
                       next(s.coverage_score for s in scored
                            if s.direction_id == "D1") >
                       next(s.coverage_score for s in scored
                            if s.direction_id == "D2"), True))
    cases.append(_case("score_summary_total",
                       score_summary(scored)["total_evidence"], 3))
    cases.append(_case("render_evidence_rows", len(render_evidence_rows(dataset)), 3))
    cases.append(_case("render_direction_rows",
                       len(render_direction_rows(dataset,
                                                 {s.direction_id: s for s in scored})), 2))
    report = render_markdown(
        dataset, scored, issues,
        [Check("self_test_check", True, "自测构造")],
        {"recent_window_months": 24, "future_tolerance_months": 3,
         "verify_doi_online": False}, ref)
    cases.append(_case("report_has_both_directions",
                       all(x in report for x in ("D1", "D2")), True))
    cases.append(_case("report_has_verification_levels",
                       "format_valid_local" in report, True))
    cases.append(_case("report_has_acceptance_criterion",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("roundtrip_direction",
                       Direction.from_dict(d.to_dict()).to_dict(), d.to_dict()))
    cases.append(_case("roundtrip_evidence",
                       Evidence.from_dict(e1.to_dict()).to_dict(), e1.to_dict()))
    cases.append(_case("identifier_key_stable",
                       identifier_key("doi", "10.1000/182"),
                       "doi:10.1000/182"))
    cases.append(_case("summarize_dates",
                       summarize_dates([date(2025, 1, 1), date(2025, 6, 1)],
                                       ref)["count"], 2))
    fake_verified = verify_doi_crossref(
        "10.1000/182", opener=_FakeCrossrefOpener(mode="ok"))
    cases.append(_case("crossref_fake_ok", fake_verified["status"],
                       "crossref_verified"))
    cases.append(_case("crossref_fake_metadata",
                       fake_verified["title"], "A Real Title"))
    fake_fail = verify_doi_crossref(
        "10.1000/182", opener=_FakeCrossrefOpener(mode="error"))
    cases.append(_case("crossref_network_error", fake_fail["status"],
                       "network_unavailable"))
    cases.append(_case("crossref_never_fakes_verified",
                       fake_fail.get("metadata_verified", False), False))
    cases.append(_case("crossref_bad_doi_no_network",
                       verify_doi_crossref("not-a-doi")["status"],
                       "unverifiable"))
    online_e = verify_evidence(
        build_evidence({"raw": "10.1000/182", "date": "2025-06-01"}),
        online=True, opener=_FakeCrossrefOpener(mode="ok"))
    cases.append(_case("online_sets_metadata_verified",
                       online_e.metadata_verified, True))
    cases.append(_case("online_level", online_e.verification_level,
                       "crossref_verified"))
    return cases


class _FakeCrossrefOpener:
    """仅用于 self_test 注入的离线响应，不参与真实运行路径。"""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode

    def open(self, request: Any, timeout: float = 5.0) -> Any:
        if self.mode == "error":
            raise urllib.error.URLError("offline self-test")
        payload = {
            "message": {
                "title": ["A Real Title"],
                "container-title": ["Journal of Self Test"],
                "issued": {"date-parts": [[2025, 6, 1]]},
                "DOI": "10.1000/182",
                "type": "journal-article",
            }
        }
        return _FakeResponse(json.dumps(payload).encode("utf-8"))


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.status = 200

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


# ---------------------------------------------------------------------------
# 12. 步骤实现
# ---------------------------------------------------------------------------


class Step001(Step):
    """001 topic_scoping：真实的方向登记、证据核验与导师确认校验。"""

    SPEC_NUM = 1  # 与 steps_data.py 的 num=1 对应（审计按字面量校验）
    requires_human = True
    description = "登记 2-3 个宽泛方向，校验近期可查证证据与导师确认，产出可追溯记录"

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.dataset: DirectionSet | None = None
        self.scores: list[DirectionScore] = []
        self.issues: list[SchemaIssue] = []
        self.confirmation_issues: list[SchemaIssue] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.removed_evidence: list[dict[str, Any]] = []
        self.conflicts: list[dict[str, Any]] = []
        self.online_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        dataset = load_payload(self.ctx)
        dataset.config = dict(self.config)
        confirmation = load_confirmation(self.ctx)
        dataset.confirmation = confirmation
        self.dataset = dataset

    def _verify_evidence(self) -> None:
        assert self.dataset is not None
        online = bool(self.config["verify_doi_online"])
        timeout = float(self.config["crossref_timeout"])
        all_rows: list[Evidence] = []
        for direction in self.dataset.directions:
            verified: list[Evidence] = []
            for evidence in direction.evidence:
                result = verify_evidence(evidence, online=online, timeout=timeout)
                verified.append(result)
                if online and evidence.kind == "doi":
                    self.online_results.append({
                        "doi": evidence.identifier,
                        "status": result.verification_level,
                        "detail": result.verification_detail,
                    })
            kept, removed = deduplicate_evidence(verified)
            direction.evidence = kept
            self.removed_evidence.extend(removed)
            all_rows.extend(kept)
        self.conflicts = find_conflicting_evidence(all_rows)

    def _validate(self) -> None:
        assert self.dataset is not None
        self.issues = validate_direction_set(
            self.dataset, reference=self.reference,
            window_months=int(self.config["recent_window_months"]),
            future_tolerance=int(self.config["future_tolerance_months"]))
        self.confirmation_issues = validate_confirmation(
            self.dataset.confirmation, self.dataset, reference=self.reference)
        errors = [i for i in self.issues + self.confirmation_issues
                  if i.severity == "error"]
        if errors:
            raise DirectionSchemaError(
                "输入材料不满足 001 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in errors[:12])
            )
        self.scores = rank_directions([
            score_direction(d, reference=self.reference,
                            window_months=int(self.config["recent_window_months"]),
                            future_tolerance=int(self.config["future_tolerance_months"]))
            for d in self.dataset.directions
        ])

    def _write(self) -> list[Path]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        score_map = {s.direction_id: s for s in self.scores}
        written: list[Path] = []
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "reference_date": self.reference.isoformat(),
            **self.dataset.to_dict(),
        }))
        written.append(store.write_csv(
            ARTIFACT_EVIDENCE_CSV, render_evidence_rows(self.dataset),
            fieldnames=["direction_id", "kind", "identifier", "date", "title",
                        "venue", "url", "verification_level", "metadata_verified",
                        "verification_detail", "raw"]))
        written.append(store.write_json(ARTIFACT_SCORES, {
            "formula": "0.40*identifier_ratio*(0.5+0.5*log1p(n)/log1p(4)) "
                       "+ 0.35*recent_ratio + 0.15*min(1,kinds/3) "
                       "+ 0.10*metadata_verified_ratio",
            "reference_date": self.reference.isoformat(),
            "summary": score_summary(self.scores),
            "scores": [s.to_dict() for s in self.scores],
        }))
        written.append(store.write_json(ARTIFACT_VERIFICATION, {
            "online_enabled": bool(self.config["verify_doi_online"]),
            "online_results": self.online_results,
            "removed_duplicates": self.removed_evidence,
            "conflicts": self.conflicts,
            "schema_issues": [i.to_dict() for i in self.issues],
            "confirmation_issues": [i.to_dict() for i in self.confirmation_issues],
            "verification_levels": list(VERIFICATION_LEVELS),
            "statement": "标识符格式通过不等于文献已核实；"
                         "metadata_verified 仅在在线服务真实返回元数据时为真",
        }))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        # 报告里要渲染"验收断言表"，存在自引用。做法是两遍渲染：
        # 第一遍用不含报告文本的 checks 生成报告，第二遍基于已生成的报告
        # 重算 checks 并覆写，使报告内展示的断言状态与最终实际状态一致。
        preview_checks = self._checks(report_text="")
        report = render_markdown(
            self.dataset, self.scores,
            self.issues + self.confirmation_issues,
            preview_checks, self.config, self.reference)
        written.append(store.write_text(ARTIFACT_MD, report))
        final_checks = self._checks(report_text=report)
        report_final = render_markdown(
            self.dataset, self.scores,
            self.issues + self.confirmation_issues,
            final_checks, self.config, self.reference)
        store.write_text(ARTIFACT_MD, report_final)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_DIRECTIONS,
                                              INPUT_CONFIRMATION])
        self._load()
        self._verify_evidence()
        self._validate()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "direction_count": len(self.dataset.directions),
                "evidence_count": sum(len(d.evidence)
                                      for d in self.dataset.directions),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_warnings": sum(1 for i in self.issues
                                       if i.severity == "warning"),
                "online_verifications": len(self.online_results),
                "duplicates_removed": len(self.removed_evidence),
                "coverage_mean": score_summary(self.scores)["mean"],
                "data_origin": self.dataset.data_origin,
            },
            note="方向、动机、证据、导师确认均来自输入材料；程序只做结构化、"
                 "核验与验收，不代写研究内容",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 001 的验收标准逐条转成可复核断言。

        ``report_text`` 允许在报告尚未落盘时直接对渲染字符串做断言，
        避免"读不到刚生成的文件"造成假失败。
        """
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        checks.append(Check(
            "direction_count_in_2_3",
            MIN_DIRECTIONS <= len(dataset.directions) <= MAX_DIRECTIONS,
            f"实际方向数 {len(dataset.directions)}", ARTIFACT_JSON))
        checks.append(Check(
            "every_direction_has_motivation",
            all(len(d.motivation.strip()) >= MIN_MOTIVATION_CHARS
                for d in dataset.directions),
            "每个方向均有说明为什么现在值得做的动机文字", ARTIFACT_JSON))
        checks.append(Check(
            "every_direction_has_evidence",
            all(len(d.evidence) >= MIN_EVIDENCE_PER_DIRECTION
                for d in dataset.directions),
            f"证据数 {[len(d.evidence) for d in dataset.directions]}",
            ARTIFACT_EVIDENCE_CSV))
        all_evidence = [e for d in dataset.directions for e in d.evidence]
        checks.append(Check(
            "every_evidence_has_machine_readable_identifier",
            bool(all_evidence) and all(e.has_identifier for e in all_evidence),
            f"{sum(1 for e in all_evidence if e.has_identifier)}"
            f"/{len(all_evidence)} 条证据具备可机读标识",
            ARTIFACT_EVIDENCE_CSV))
        ref = self.reference
        window = int(self.config["recent_window_months"])
        future = int(self.config["future_tolerance_months"])
        recent_flags = []
        for e in all_evidence:
            try:
                recent_flags.append(is_recent(parse_date(e.date), ref,
                                              window_months=window,
                                              future_tolerance=future))
            except DateParseError:
                recent_flags.append(False)
        checks.append(Check(
            "every_evidence_within_recent_window",
            bool(recent_flags) and all(recent_flags),
            f"{sum(recent_flags)}/{len(recent_flags)} 条证据在 "
            f"{window} 个月窗口内（参考日 {ref.isoformat()}）",
            ARTIFACT_EVIDENCE_CSV))
        checks.append(Check(
            "all_identifiers_format_valid",
            bool(all_evidence) and all(
                e.verification_level in {"format_valid_local",
                                        "crossref_verified"}
                for e in all_evidence),
            "全部标识符通过本地格式规则（不等于元数据已核实）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_false_metadata_verification_claim",
            all(not e.metadata_verified or
                e.verification_level == "crossref_verified"
                for e in all_evidence),
            "metadata_verified 仅在 Crossref 真实返回时置真",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "supervisor_confirmation_complete",
            not self.confirmation_issues and dataset.confirmation is not None,
            f"导师确认校验问题 {len(self.confirmation_issues)} 条",
            ARTIFACT_JSON))
        covered = set(dataset.confirmation.covered_direction_ids) \
            if dataset.confirmation else set()
        expected = {d.id for d in dataset.directions}
        checks.append(Check(
            "confirmation_covers_all_directions",
            bool(expected) and expected.issubset(covered),
            f"覆盖 {sorted(covered)} / 需要 {sorted(expected)}",
            ARTIFACT_JSON))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [i for i in self.issues if i.severity == "error"],
            f"schema 错误 {sum(1 for i in self.issues if i.severity == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_duplicate_or_conflicting_evidence",
            not self.conflicts,
            f"冲突 {len(self.conflicts)} 组，判重移除 {len(self.removed_evidence)} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and
            all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "structured_json_roundtrip",
            all(Direction.from_dict(d.to_dict()).to_dict() == d.to_dict()
                for d in dataset.directions),
            "方向记录 JSON 往返一致", ARTIFACT_JSON))
        report_ok = bool(report_text) and all(
            d.id in report_text and d.title in report_text
            for d in dataset.directions
        )
        provenance_ok = bool(report_text) and dataset.data_origin in report_text
        checks.append(Check(
            "report_contains_all_directions",
            report_ok, "Markdown 报告包含全部方向标题与 id", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            provenance_ok, f"报告声明数据来源 {dataset.data_origin}",
            ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text) and
            spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准，便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "evidence_csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_EVIDENCE_CSV)))
            == len(all_evidence)
            if self.store.exists(ARTIFACT_EVIDENCE_CSV) else False,
            f"CSV 行数应等于证据数 {len(all_evidence)}",
            ARTIFACT_EVIDENCE_CSV))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step001


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 001 topic_scoping：方向登记、证据核验、导师确认校验")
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
