# -*- coding: utf-8 -*-
"""步骤 004/100 · deep_read_matrix（精读四列矩阵与局限来源追溯）。

规格（唯一来源是项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 精读 10-15 篇，提取问题-方法-结论-局限四列矩阵
    输入  : 003 的相关文献
    输出  : 文献矩阵（每篇一行四列）
    产物  : outputs/004_read_matrix.csv
    验收  : 矩阵行数 >= 10；每行四列非空；局限列来自原文而非推测

本模块把"逐篇精读笔记"变成一份强校验、可追溯、缺失显式标记的结构化矩阵。
真实实现的内容：

    * 四列 schema 强校验：问题 / 方法 / 结论 / 局限四列逐列检查非空、非占位、
      最小长度；任何缺失用 ``__MISSING__`` 显式标记，绝不静默填空或推测补齐。
    * 局限来源绑定与可追溯性校验：每条局限必须绑定页码（p.4 / pp.5-6）、
      段落号、章节名与原文引句；核心校验是"原文引句必须逐字出现在该篇的
      原文摘录中"，并复算局限与引句的词元重合度。绑定不全的记录被显式
      排除出主矩阵并写进缺失清单，不冒充"局限来自原文"。
    * 文献标识规范化：DOI 抽前缀、小写化、语法校验；无 DOI 时退化到标题
      FNV-1a 指纹生成稳定 literature_id，并检测重复标识。
    * 矩阵一致性检查：四列两两不复制、结论与局限不雷同、标识与编号唯一、
      年份合法；区分 error 与 warning 级别并逐条记录。
    * 多格式渲染：主 CSV、结构化 JSON、可追溯性 JSON、缺失标记 JSON、
      一致性 JSON、统计/核验 JSON、自测 JSON、Markdown 报告。

明确不做、也绝不伪装做的事：
    * 不代研究者精读、不替原文写"局限"；四列内容、页码、引句、摘录全部来自
      ``selftest_inputs/004_input.json``（自检）或 ``inputs/004_input.json``
      （真实），缺输入即由框架抛 EvidenceError 阻塞。
    * 不把"局限里有文字"当作"局限来自原文"；只有引句能在原文摘录中逐字
      定位、且页码/章节/段落齐全，才把 limitation_verified 置为真。
    * 不对绑定不全的记录做合理猜测或补齐；它们被显式排除并列出原因。
    * 不把合成自检产物当科研证据：自检模式每个产物都声明 SYNTHETIC。

模块自包含：除执行框架外只用标准库；所有规范化、相似度、页码解析、
可追溯性校验、一致性检查、渲染、自测均在本文件内联实现，可直接单跑：

    python 004_deep_read_matrix/s004_deep_read_matrix.py --self-test
    python 004_deep_read_matrix/s004_deep_read_matrix.py --selftest
    python -m research_agent run 004 --selftest
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（004_deep_read_matrix/），不是 Python 包。
# 加入项目根，使 `python 004_deep_read_matrix/s004_deep_read_matrix.py`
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

STEP_NUM = 4
SLUG = "deep_read_matrix"

ARTIFACT_CSV = "004_read_matrix.csv"
ARTIFACT_JSON = "004_read_matrix.json"
ARTIFACT_TRACE = "004_traceability.json"
ARTIFACT_MISSING = "004_missing.json"
ARTIFACT_CONSISTENCY = "004_consistency.json"
ARTIFACT_STATS = "004_stats.json"
ARTIFACT_VERIFICATION = "004_verification.json"
ARTIFACT_SELFTEST = "004_self_test.json"
ARTIFACT_MARKDOWN = "004_read_matrix.md"

INPUT_NAME = "004_input"

# 四列矩阵：顺序固定，所有校验与渲染都以此为准。
FOUR_COLUMNS = ("question", "method", "conclusion", "limitation")
FOUR_COLUMN_LABELS = {
    FOUR_COLUMNS[0]: "问题",
    FOUR_COLUMNS[1]: "方法",
    FOUR_COLUMNS[2]: "结论",
    FOUR_COLUMNS[3]: "局限",
}

# 缺失显式标记：任何必填内容缺失都写这个值，而不是空串或推测文本。
MISSING_TOKEN = "__MISSING__"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

DEFAULT_MIN_ROWS = 10          # 与 core.DEFAULT_CONFIG.deep_read_min 一致
DEFAULT_MAX_ROWS = 15          # 职责要求精读 10-15 篇
DEFAULT_MIN_COLUMN_CHARS = 4   # 单列最小字符数
DEFAULT_COPY_THRESHOLD = 0.90  # 四列两两词元重合度超过此值视为复制
DEFAULT_OVERLAP_MIN = 0.0      # 局限与引句的最低词元重合参考值
MIN_VALID_YEAR = 1900
MAX_VALID_YEAR = 2100

# 来源绑定的五个必需组件与失败原因映射。
TRACE_COMPONENTS = (
    "page_valid", "section_present", "paragraph_positive",
    "quote_present", "quote_traceable",
)
COMPONENT_REASONS = {
    "page_valid": "source_page_invalid",
    "section_present": "source_section_missing",
    "paragraph_positive": "source_paragraph_missing",
    "quote_present": "source_quote_missing",
    "quote_traceable": "quote_not_in_excerpt",
}

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_PATTERN = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*|DOI:\s*)(10\.\d{4,9}/\S+)",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"(?:19|20)\d{2}")
PAGE_PATTERN = re.compile(
    r"^(?:pp?\.?\s*)?(\d{1,4})(?:\s*[-\u2013]\s*(\d{1,4}))?$",
    re.IGNORECASE,
)
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "using", "based", "towards", "toward", "via", "study", "studies",
    "的", "与", "和", "及", "在", "对", "中", "基于", "研究", "方法", "一个",
})

CSV_FIELDS = (
    "paper_id", "doi_normalized", "literature_id", "title", "title_normalized",
    "year", "venue", "question", "method", "conclusion", "limitation",
    "source_page", "source_section", "source_paragraph", "source_quote",
    "limitation_verified", "trace_score", "limitation_quote_overlap",
    "consistency_flag_count",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class MatrixSpecError(ValueError):
    """精读矩阵输入不符合本步骤 schema。"""


class FieldCompletenessError(ValueError):
    """四列矩阵存在必填内容缺失或占位标记。"""


class TraceabilityError(ValueError):
    """局限来源绑定或引句可追溯性校验失败。"""


class IdentifierError(ValueError):
    """文献标识无法规范化或出现重复。"""


class ConsistencyError(ValueError):
    """矩阵一致性检查构造失败。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class SourceAnchor:
    """一条局限在原文中的定位锚点。

    ``quote`` 必须是 ``fulltext_excerpt`` 中的逐字连续子串，这是"局限来自
    原文而非推测"的可计算证据；``excerpt_ref`` 记录摘录定位标签。
    """

    page: str = ""
    section: str = ""
    paragraph: int = 0
    quote: str = ""
    excerpt_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "page": self.page,
            "section": self.section,
            "paragraph": int(self.paragraph),
            "quote": self.quote,
            "excerpt_ref": self.excerpt_ref,
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceAnchor":
        return cls(
            page=str(payload.get("page", "")),
            section=str(payload.get("section", "")),
            paragraph=int(payload.get("paragraph", 0)),
            quote=str(payload.get("quote", "")),
            excerpt_ref=str(payload.get("excerpt_ref", "")),
        )


@dataclass
class MatrixRow:
    """矩阵的一行：一篇文献的四列提取与来源追溯结果。

    ``doi`` / ``norm_id`` / ``title_norm`` 是规范化后的标识；
    ``limitation_verified`` 只有五个来源组件全部通过才为真；
    ``trace_components`` 逐项记录每个组件是否通过，便于复核。
    """

    paper_id: str = ""
    title: str = ""
    doi_raw: str = ""
    doi: str = ""
    norm_id: str = ""
    title_norm: str = ""
    year: int = 0
    venue: str = ""
    question: str = ""
    method: str = ""
    conclusion: str = ""
    limitation: str = ""
    anchor: SourceAnchor = field(default_factory=SourceAnchor)
    fulltext_excerpt: str = ""
    missing_fields: list[str] = field(default_factory=list)
    limitation_verified: bool = False
    trace_score: float = 0.0
    limitation_quote_overlap: float = 0.0
    trace_components: dict[str, bool] = field(default_factory=dict)
    consistency_flags: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "paper_id": self.paper_id,
            "title": self.title,
            "doi_raw": self.doi_raw,
            "doi": self.doi,
            "norm_id": self.norm_id,
            "title_norm": self.title_norm,
            "year": int(self.year),
            "venue": self.venue,
            "question": self.question,
            "method": self.method,
            "conclusion": self.conclusion,
            "limitation": self.limitation,
            "anchor": self.anchor.to_dict(),
            "fulltext_excerpt": self.fulltext_excerpt,
            "missing_fields": list(self.missing_fields),
            "limitation_verified": bool(self.limitation_verified),
            "trace_score": float(self.trace_score),
            "limitation_quote_overlap": float(self.limitation_quote_overlap),
            "trace_components": dict(self.trace_components),
            "consistency_flags": [dict(x) for x in self.consistency_flags],
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MatrixRow":
        anchor_raw = payload.get("anchor", {})
        return cls(
            paper_id=str(payload.get("paper_id", "")),
            title=str(payload.get("title", "")),
            doi_raw=str(payload.get("doi_raw", "")),
            doi=str(payload.get("doi", "")),
            norm_id=str(payload.get("norm_id", "")),
            title_norm=str(payload.get("title_norm", "")),
            year=int(payload.get("year", 0)),
            venue=str(payload.get("venue", "")),
            question=str(payload.get("question", "")),
            method=str(payload.get("method", "")),
            conclusion=str(payload.get("conclusion", "")),
            limitation=str(payload.get("limitation", "")),
            anchor=SourceAnchor.from_dict(anchor_raw)
            if isinstance(anchor_raw, Mapping) else SourceAnchor(),
            fulltext_excerpt=str(payload.get("fulltext_excerpt", "")),
            missing_fields=[str(x) for x in payload.get("missing_fields", [])],
            limitation_verified=bool(payload.get("limitation_verified", False)),
            trace_score=float(payload.get("trace_score", 0.0)),
            limitation_quote_overlap=float(
                payload.get("limitation_quote_overlap", 0.0)),
            trace_components={
                str(k): bool(v)
                for k, v in payload.get("trace_components", {}).items()},
            consistency_flags=[dict(x)
                               for x in payload.get("consistency_flags", [])],
        )

    def column_values(self) -> dict[str, str]:
        """按 FOUR_COLUMNS 顺序返回四列文本，供一致性检查使用。"""
        values = {
            "question": self.question,
            "method": self.method,
            "conclusion": self.conclusion,
            "limitation": self.limitation,
        }
        return values


@dataclass
class SchemaIssue:
    """一条 schema / 一致性问题：级别、位置、字段名、说明。"""

    path: str = ""
    message: str = ""
    severity: str = "error"
    field: str = ""

    def to_dict(self) -> dict[str, str]:
        payload = {
            "path": self.path,
            "message": self.message,
            "severity": self.severity,
            "field": self.field,
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            path=str(payload.get("path", "")),
            message=str(payload.get("message", "")),
            severity=str(payload.get("severity", "error")),
            field=str(payload.get("field", "")),
        )


@dataclass
class MatrixStats:
    """精读矩阵的统计汇总，全部由可复算的计数与均值构成。"""

    total_papers: int = 0
    row_count: int = 0
    four_column_complete_count: int = 0
    limitation_verified_count: int = 0
    excluded_count: int = 0
    missing_field_total: int = 0
    trace_score_mean: float = 0.0
    limitation_quote_overlap_mean: float = 0.0
    duplicate_ids: list[str] = field(default_factory=list)
    error_flag_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "total_papers": int(self.total_papers),
            "row_count": int(self.row_count),
            "four_column_complete_count": int(self.four_column_complete_count),
            "limitation_verified_count": int(self.limitation_verified_count),
            "excluded_count": int(self.excluded_count),
            "missing_field_total": int(self.missing_field_total),
            "trace_score_mean": float(self.trace_score_mean),
            "limitation_quote_overlap_mean": float(
                self.limitation_quote_overlap_mean),
            "duplicate_ids": list(self.duplicate_ids),
            "error_flag_count": int(self.error_flag_count),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MatrixStats":
        return cls(
            total_papers=int(payload.get("total_papers", 0)),
            row_count=int(payload.get("row_count", 0)),
            four_column_complete_count=int(
                payload.get("four_column_complete_count", 0)),
            limitation_verified_count=int(
                payload.get("limitation_verified_count", 0)),
            excluded_count=int(payload.get("excluded_count", 0)),
            missing_field_total=int(payload.get("missing_field_total", 0)),
            trace_score_mean=float(payload.get("trace_score_mean", 0.0)),
            limitation_quote_overlap_mean=float(
                payload.get("limitation_quote_overlap_mean", 0.0)),
            duplicate_ids=[str(x) for x in payload.get("duplicate_ids", [])],
            error_flag_count=int(payload.get("error_flag_count", 0)),
        )


@dataclass
class ReadMatrix:
    """一次精读矩阵的完整状态：全部论文、合格行、排除清单、统计、问题。"""

    project_title: str = ""
    reading_protocol: str = ""
    reference_date: str = ""
    four_columns: list[str] = field(default_factory=list)
    all_rows: list[MatrixRow] = field(default_factory=list)
    rows: list[MatrixRow] = field(default_factory=list)
    excluded: list[dict[str, Any]] = field(default_factory=list)
    consistency_flags: list[dict[str, str]] = field(default_factory=list)
    stats: MatrixStats | None = None
    issues: list[SchemaIssue] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    source_file: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "project_title": self.project_title,
            "reading_protocol": self.reading_protocol,
            "reference_date": self.reference_date,
            "four_columns": list(self.four_columns),
            "all_rows": [r.to_dict() for r in self.all_rows],
            "rows": [r.to_dict() for r in self.rows],
            "excluded": [dict(x) for x in self.excluded],
            "consistency_flags": [dict(x) for x in self.consistency_flags],
            "stats": self.stats.to_dict() if self.stats else None,
            "issues": [i.to_dict() for i in self.issues],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "source_file": self.source_file,
            "config": dict(self.config),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReadMatrix":
        stats_raw = payload.get("stats")
        return cls(
            project_title=str(payload.get("project_title", "")),
            reading_protocol=str(payload.get("reading_protocol", "")),
            reference_date=str(payload.get("reference_date", "")),
            four_columns=[str(x) for x in payload.get("four_columns", [])],
            all_rows=[MatrixRow.from_dict(r) for r in payload.get("all_rows", [])],
            rows=[MatrixRow.from_dict(r) for r in payload.get("rows", [])],
            excluded=[dict(x) for x in payload.get("excluded", [])],
            consistency_flags=[dict(x)
                               for x in payload.get("consistency_flags", [])],
            stats=MatrixStats.from_dict(stats_raw) if stats_raw else None,
            issues=[SchemaIssue.from_dict(i) for i in payload.get("issues", [])],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            source_file=str(payload.get("source_file", "")),
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（全部内联真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，用于跨字符比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: Any) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按连续字母数字切，去停用词。"""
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


def normalize_title(text: Any) -> str:
    """标题指纹：Unicode 折叠 -> 小写 -> 标点转空格 -> 去停用词 -> 排序词元。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens = [t for t in WORD_PATTERN.findall(folded) if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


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
    """1 - 归一化编辑距离，范围 [0,1]。"""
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
    """Jaro-Winkler：对共同前缀加权，前缀最长 4 字符。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for x, y in zip(str(left)[:4], str(right)[:4]):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: Any, right: Any) -> float:
    """两组词元的 Jaccard 相似度。"""
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def title_fingerprint(text: Any) -> str:
    """给标题生成 16 位十六进制 FNV-1a 64 位指纹，用作稳定标识。"""
    normalized = normalize_title(text)
    h = 0xCBF29CE484222325
    for byte in normalized.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


# ---------------------------------------------------------------------------
# 4. 文献标识规范化（DOI / 年份 / literature_id）
# ---------------------------------------------------------------------------


def parse_doi(raw: Any) -> str:
    """从多种写法中抽出小写裸 DOI，失败返回空串。"""
    text = normalize_whitespace(raw).strip().rstrip(".,;)")
    prefixed = DOI_PREFIX_PATTERN.search(text)
    if prefixed:
        text = prefixed.group(1).rstrip(".,;)")
    if text.lower().startswith("doi:"):
        text = text[4:].strip()
    if DOI_PATTERN.match(text) and not CJK_RANGE.search(text):
        return text.lower()
    return ""


def validate_doi(doi: Any) -> bool:
    """本地 DOI 语法校验；格式合法不等于文献已核实。"""
    if not isinstance(doi, str) or not doi:
        return False
    if not DOI_PATTERN.match(doi):
        return False
    prefix, _, suffix = doi.partition("/")
    registrant = prefix[3:]
    return registrant.isdigit() and 4 <= len(registrant) <= 9 and bool(suffix.strip())


def normalize_doi(raw: Any) -> str:
    """规范化 DOI：解析 + 语法校验，不合规返回空串。"""
    doi = parse_doi(raw)
    return doi if doi and validate_doi(doi) else ""


def normalize_year(value: Any) -> int:
    """把多种年份写法解析为四位整数；无法解析返回 0。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if MIN_VALID_YEAR <= value <= MAX_VALID_YEAR else 0
    text = normalize_whitespace(value)
    if not text:
        return 0
    match = YEAR_PATTERN.search(text)
    if match:
        parsed = int(match.group(0))
        return parsed if MIN_VALID_YEAR <= parsed <= MAX_VALID_YEAR else 0
    return 0


def normalize_literature_id(doi_raw: Any, title: Any) -> tuple[str, str]:
    """返回 ``(规范化 DOI, 稳定 literature_id)``。

    有合法 DOI 时用 ``doi:<规范化 DOI>``；否则退化到 ``ti:<标题指纹>``，
    保证没有 DOI 的文献也有稳定且可比较的标识。
    """
    doi = normalize_doi(doi_raw)
    if doi:
        return doi, "doi:" + doi
    fingerprint = title_fingerprint(title)
    return "", "ti:" + fingerprint


def parse_page_range(page: Any) -> tuple[int, int]:
    """解析页码写法 p.4 / pp.5-6 / 4-5，返回 (起页, 止页)；非法返回 (0,0)。"""
    text = normalize_whitespace(page)
    if not text:
        return 0, 0
    match = PAGE_PATTERN.match(text)
    if not match:
        return 0, 0
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else start
    if start <= 0 or end < start:
        return 0, 0
    return start, end


# ---------------------------------------------------------------------------
# 5. 局限来源绑定与可追溯性校验
# ---------------------------------------------------------------------------


def quote_in_excerpt(quote: Any, excerpt: Any) -> bool:
    """核心可追溯校验：引句是否为原文摘录的逐字连续子串。

    比较前做 Unicode 折叠、空白折叠与大小写折叠，容忍重音与空白差异，
    但不容忍"摘录里根本没有这句话"的情形。
    """
    q = normalize_whitespace(fold_unicode(quote)).casefold()
    e = normalize_whitespace(fold_unicode(excerpt)).casefold()
    if not q or not e:
        return False
    return q in e


def limitation_quote_overlap(limitation: Any, quote: Any) -> float:
    """局限转述与原文引句的词元重合度，作为转述关联的可复算参考值。"""
    return round(token_jaccard(limitation, quote), 6)


def bind_limitation_source(row: MatrixRow) -> tuple[bool, float, dict[str, bool], float]:
    """校验一条局限的来源绑定，返回 ``(verified, trace_score, components, overlap)``。

    五个组件：页码合法、章节非空、段落号为正、引句非空、引句可在摘录中
    逐字定位。全部通过才把 ``verified`` 置真；``trace_score`` 是满足比例。
    """
    anchor = row.anchor
    start, end = parse_page_range(anchor.page)
    components = {
        "page_valid": start > 0 and end >= start,
        "section_present": bool(anchor.section.strip()),
        "paragraph_positive": int(anchor.paragraph) > 0,
        "quote_present": bool(anchor.quote.strip()),
        "quote_traceable": quote_in_excerpt(anchor.quote, row.fulltext_excerpt),
    }
    verified = all(components.values())
    trace_score = round(sum(1 for v in components.values() if v) /
                        len(TRACE_COMPONENTS), 6)
    overlap = limitation_quote_overlap(row.limitation, anchor.quote)
    return verified, trace_score, components, overlap


def first_failed_component(components: Mapping[str, bool]) -> str:
    """返回第一个失败组件对应的排除原因；全通过时返回固定说明。"""
    for key in TRACE_COMPONENTS:
        if not components.get(key, False):
            return COMPONENT_REASONS[key]
    return "four_column_incomplete"


# ---------------------------------------------------------------------------
# 6. 四列 schema 强校验与缺失显式标记
# ---------------------------------------------------------------------------


def mark_missing(value: Any, token: str = MISSING_TOKEN) -> str:
    """空值显式替换为缺失标记；非空值折叠空白后原样保留，绝不推测补齐。"""
    text = normalize_whitespace(value)
    return text if text else token


def validate_four_columns(row: MatrixRow, *, min_chars: int,
                          token: str = MISSING_TOKEN) -> list[str]:
    """返回四列中不合格的列名：空、占位标记或长度不足。"""
    missing: list[str] = []
    for column in FOUR_COLUMNS:
        value = getattr(row, column, "")
        text = normalize_whitespace(value)
        if not text or text == token or len(text) < min_chars:
            missing.append(column)
    return missing


def validate_row_schema(row: MatrixRow, *, index: int,
                        min_chars: int,
                        token: str = MISSING_TOKEN) -> list[SchemaIssue]:
    """逐行 schema 校验：标识、四列、来源锚点、年份。"""
    path = f"papers[{index}]"
    issues: list[SchemaIssue] = []
    if not row.paper_id.strip():
        issues.append(SchemaIssue(f"{path}.paper_id", "文献编号为空", "error",
                                  "paper_id"))
    if not row.title.strip():
        issues.append(SchemaIssue(f"{path}.title", "题名为空", "error", "title"))
    if not row.norm_id:
        issues.append(SchemaIssue(f"{path}.norm_id", "文献标识无法规范化",
                                  "error", "norm_id"))
    for column in FOUR_COLUMNS:
        text = normalize_whitespace(getattr(row, column, ""))
        if not text or text == token:
            issues.append(SchemaIssue(f"{path}.{column}", "四列存在缺失或占位标记",
                                      "error", column))
        elif len(text) < min_chars:
            issues.append(SchemaIssue(f"{path}.{column}", "列内容过短",
                                      "warning", column))
    if not row.fulltext_excerpt.strip():
        issues.append(SchemaIssue(f"{path}.fulltext_excerpt", "原文摘录为空",
                                  "error", "fulltext_excerpt"))
    if not MIN_VALID_YEAR <= row.year <= MAX_VALID_YEAR:
        issues.append(SchemaIssue(f"{path}.year", "年份无法解析或越界",
                                  "warning", "year"))
    return issues


# ---------------------------------------------------------------------------
# 7. 矩阵一致性检查
# ---------------------------------------------------------------------------


def detect_duplicate_ids(rows: Sequence[MatrixRow]) -> list[str]:
    """返回重复的 literature_id 与 paper_id 列表（升序、去重）。"""
    seen_ids: set[str] = set()
    duplicates: set[str] = set()
    for row in rows:
        for key in (row.paper_id, row.norm_id):
            if not key:
                continue
            if key in seen_ids:
                duplicates.add(key)
            seen_ids.add(key)
    return sorted(duplicates)


def check_cross_column_copy(row: MatrixRow, *,
                            threshold: float) -> list[dict[str, str]]:
    """检查一行内四列两两是否高度雷同（疑似复制粘贴或列错位）。"""
    flags: list[dict[str, str]] = []
    values = row.column_values()
    columns = list(FOUR_COLUMNS)
    for i in range(len(columns)):
        for j in range(i + 1, len(columns)):
            left, right = columns[i], columns[j]
            similarity = token_jaccard(values[left], values[right])
            if similarity >= threshold:
                flags.append({
                    "row_id": row.paper_id,
                    "level": "error",
                    "code": "cross_column_duplicate",
                    "detail": f"{left}/{right} 词元重合 {similarity:.4f}",
                })
    return flags


def check_matrix_consistency(rows: Sequence[MatrixRow], *,
                             copy_threshold: float) -> list[dict[str, str]]:
    """全矩阵一致性检查，返回逐条 flag（含 error 与 warning）。"""
    flags: list[dict[str, str]] = []
    for key in detect_duplicate_ids(rows):
        flags.append({
            "row_id": key,
            "level": "error",
            "code": "duplicate_literature_identifier",
            "detail": f"文献标识或编号重复 {key}",
        })
    for row in rows:
        flags.extend(check_cross_column_copy(row, threshold=copy_threshold))
        if normalize_whitespace(row.conclusion) == normalize_whitespace(row.limitation):
            flags.append({
                "row_id": row.paper_id,
                "level": "error",
                "code": "conclusion_limitation_identical",
                "detail": "结论列与局限列文本完全相同，疑似未区分",
            })
        if token_jaccard(row.question, row.method) == 0.0:
            flags.append({
                "row_id": row.paper_id,
                "level": "warning",
                "code": "weak_question_method_link",
                "detail": "问题列与方法列无共享词元，需人工确认提取准确性",
            })
        if not MIN_VALID_YEAR <= row.year <= MAX_VALID_YEAR:
            flags.append({
                "row_id": row.paper_id,
                "level": "warning",
                "code": "year_out_of_range",
                "detail": f"年份 {row.year} 不在合理区间",
            })
    return flags


# ---------------------------------------------------------------------------
# 8. 配置、输入装载与合格行筛选
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """集中所有方法学参数，且每个都能被 ctx.config_value() 覆盖。"""
    min_rows = int(ctx.config_value("deep_read_min", DEFAULT_MIN_ROWS))
    max_rows = int(ctx.config_value("matrix_max_rows", DEFAULT_MAX_ROWS))
    min_chars = int(ctx.config_value("matrix_min_column_chars",
                                     DEFAULT_MIN_COLUMN_CHARS))
    if min_rows < 1 or max_rows < min_rows or min_chars < 1:
        raise MatrixSpecError("矩阵行数/列长参数非法")
    config = {
        "min_rows": min_rows,
        "max_rows": max_rows,
        "min_column_chars": min_chars,
        "copy_threshold": float(ctx.config_value("matrix_copy_threshold",
                                                  DEFAULT_COPY_THRESHOLD)),
        "overlap_min": float(ctx.config_value("matrix_overlap_min",
                                              DEFAULT_OVERLAP_MIN)),
        "missing_token": str(ctx.config_value("missing_token", MISSING_TOKEN)),
    }
    return config


def load_read_matrix(ctx: Any, config: Mapping[str, Any]) -> ReadMatrix:
    """从 004_input.json 装载全部精读笔记，做规范化与显式缺失标记。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise MatrixSpecError("004_input.json 顶层必须是对象")
    papers = raw.get("papers")
    if not isinstance(papers, list) or not papers:
        raise MatrixSpecError("papers 必须是非空数组")
    token = str(config["missing_token"])
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    matrix = ReadMatrix(
        project_title=normalize_whitespace(raw.get("project_title", "")),
        reading_protocol=normalize_whitespace(raw.get("reading_protocol", "")),
        reference_date=normalize_whitespace(raw.get("reference_date", "")),
        four_columns=list(FOUR_COLUMNS),
        data_origin=origin,
        notice=normalize_whitespace(raw.get("notice", "")),
        source_file=INPUT_NAME,
        config=dict(config),
    )
    # 输入若声明了自己的缺失标记，与生效配置不一致时记为不一致，不静默忽略。
    declared_token = normalize_whitespace(raw.get("missing_token", ""))
    if declared_token and declared_token != token:
        matrix.issues.append(SchemaIssue(
            "missing_token",
            f"输入声明的缺失标记 {declared_token!r} 与配置 {token!r} 不一致",
            "warning", "missing_token"))

    for index, paper in enumerate(papers, 1):
        if not isinstance(paper, Mapping):
            raise MatrixSpecError(f"papers[{index - 1}] 不是对象")
        title = normalize_whitespace(paper.get("title", ""))
        doi_raw = normalize_whitespace(paper.get("doi", ""))
        doi, norm_id = normalize_literature_id(doi_raw, title)
        source = paper.get("source", {})
        if not isinstance(source, Mapping):
            source = {}
        quote = normalize_whitespace(source.get("quote", ""))
        paragraph = source.get("paragraph", 0)
        try:
            paragraph_int = int(paragraph)
        except (TypeError, ValueError):
            paragraph_int = 0
        anchor = SourceAnchor(
            page=normalize_whitespace(source.get("page", "")),
            section=normalize_whitespace(source.get("section", "")),
            paragraph=paragraph_int,
            quote=quote,
            excerpt_ref=f"{normalize_whitespace(paper.get('paper_id', f'P{index:02d}'))}"
                        f"#para{paragraph_int}",
        )
        row = MatrixRow(
            paper_id=normalize_whitespace(paper.get("paper_id", f"P{index:02d}")),
            title=title,
            doi_raw=doi_raw,
            doi=doi,
            norm_id=norm_id,
            title_norm=normalize_title(title),
            year=normalize_year(paper.get("year")),
            venue=normalize_whitespace(paper.get("venue", "")),
            question=mark_missing(paper.get("question", ""), token),
            method=mark_missing(paper.get("method", ""), token),
            conclusion=mark_missing(paper.get("conclusion", ""), token),
            limitation=mark_missing(paper.get("limitation", ""), token),
            anchor=anchor,
            fulltext_excerpt=normalize_whitespace(paper.get("fulltext_excerpt", "")),
        )
        matrix.all_rows.append(row)
    return matrix


def split_eligible_rows(matrix: ReadMatrix) -> None:
    """按来源绑定与四列完整性筛选合格行，其余显式排除并记录原因。

    绝不猜测：引句缺失或无法在原文摘录中定位的记录不进入主矩阵，
    而是带排除原因、组件状态与显式缺失标记写入 ``matrix.excluded``。
    """
    token = str(matrix.config["missing_token"])
    min_chars = int(matrix.config["min_column_chars"])
    eligible: list[MatrixRow] = []
    excluded: list[dict[str, Any]] = []
    for row in matrix.all_rows:
        verified, trace, components, overlap = bind_limitation_source(row)
        row.limitation_verified = verified
        row.trace_score = trace
        row.limitation_quote_overlap = overlap
        row.trace_components = dict(components)
        four_missing = validate_four_columns(row, min_chars=min_chars, token=token)
        row.missing_fields = list(four_missing)
        if verified and not four_missing:
            eligible.append(row)
            continue
        reason = (first_failed_component(components) if not verified
                  else "four_column_incomplete")
        markers: dict[str, str] = {}
        for key, passed in components.items():
            if not passed:
                markers[key] = token
        for column in four_missing:
            markers[column] = token
        excluded.append({
            "paper_id": row.paper_id,
            "title": row.title,
            "norm_id": row.norm_id,
            "reason": reason,
            "trace_components": dict(components),
            "missing_fields": list(four_missing),
            "explicit_markers": markers,
            "limitation_verified": bool(verified),
            "trace_score": float(trace),
        })
    matrix.rows = eligible
    matrix.excluded = excluded


def validate_matrix_schema(matrix: ReadMatrix) -> list[SchemaIssue]:
    """对合格行做全量 schema 校验；行数不足或来源未绑定均为 error。"""
    issues = list(matrix.issues)
    min_chars = int(matrix.config["min_column_chars"])
    token = str(matrix.config["missing_token"])
    if len(matrix.rows) < int(matrix.config["min_rows"]):
        issues.append(SchemaIssue(
            "rows", f"合格矩阵行数 {len(matrix.rows)} 少于下限 "
            f"{matrix.config['min_rows']}", "error", "rows"))
    for index, row in enumerate(matrix.rows):
        issues.extend(validate_row_schema(
            row, index=index, min_chars=min_chars, token=token))
        if not row.limitation_verified:
            issues.append(SchemaIssue(
                f"rows[{index}].limitation_verified",
                "局限来源绑定未通过却进入了主矩阵", "error", "limitation"))
    return issues


def compute_matrix_stats(matrix: ReadMatrix) -> MatrixStats:
    """由合格行、排除清单与一致性 flag 复算全部统计指标。"""
    rows = matrix.rows
    complete = sum(1 for r in rows
                   if not r.missing_fields)
    verified = sum(1 for r in rows if r.limitation_verified)
    missing_total = sum(len(r.missing_fields) for r in rows)
    missing_total += sum(len(x.get("missing_fields", [])) for x in matrix.excluded)
    trace_mean = (round(sum(r.trace_score for r in rows) / len(rows), 6)
                  if rows else 0.0)
    overlap_mean = (round(sum(r.limitation_quote_overlap for r in rows) /
                          len(rows), 6) if rows else 0.0)
    error_flags = sum(1 for f in matrix.consistency_flags
                      if f.get("level") == "error")
    return MatrixStats(
        total_papers=len(matrix.all_rows),
        row_count=len(rows),
        four_column_complete_count=complete,
        limitation_verified_count=verified,
        excluded_count=len(matrix.excluded),
        missing_field_total=missing_total,
        trace_score_mean=trace_mean,
        limitation_quote_overlap_mean=overlap_mean,
        duplicate_ids=detect_duplicate_ids(rows),
        error_flag_count=error_flags,
    )


def analyze_matrix(matrix: ReadMatrix) -> ReadMatrix:
    """执行筛选 -> 一致性检查 -> schema 校验 -> 统计的完整分析。"""
    split_eligible_rows(matrix)
    matrix.consistency_flags = check_matrix_consistency(
        matrix.rows, copy_threshold=float(matrix.config["copy_threshold"]))
    matrix.issues = validate_matrix_schema(matrix)
    matrix.stats = compute_matrix_stats(matrix)
    return matrix


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_csv_rows(matrix: ReadMatrix) -> list[dict[str, Any]]:
    """主产物 CSV 行：每篇合格文献一行，四列 + 来源绑定 + 可追溯指标。"""
    rows: list[dict[str, Any]] = []
    for row in matrix.rows:
        record = {
            "paper_id": row.paper_id,
            "doi_normalized": row.doi,
            "literature_id": row.norm_id,
            "title": row.title,
            "title_normalized": row.title_norm,
            "year": row.year,
            "venue": row.venue,
            "question": row.question,
            "method": row.method,
            "conclusion": row.conclusion,
            "limitation": row.limitation,
            "source_page": row.anchor.page,
            "source_section": row.anchor.section,
            "source_paragraph": row.anchor.paragraph,
            "source_quote": row.anchor.quote,
            "limitation_verified": int(row.limitation_verified),
            "trace_score": round(row.trace_score, 6),
            "limitation_quote_overlap": round(row.limitation_quote_overlap, 6),
            "consistency_flag_count": len(row.consistency_flags),
        }
        rows.append(record)
    return rows


def render_traceability_payload(matrix: ReadMatrix) -> dict[str, Any]:
    """逐行记录来源绑定的五个组件与可追溯复算结果。"""
    entries: list[dict[str, Any]] = []
    for row in matrix.rows:
        start, end = parse_page_range(row.anchor.page)
        entry = {
            "paper_id": row.paper_id,
            "literature_id": row.norm_id,
            "page": row.anchor.page,
            "page_range": [start, end],
            "section": row.anchor.section,
            "paragraph": row.anchor.paragraph,
            "excerpt_ref": row.anchor.excerpt_ref,
            "quote": row.anchor.quote,
            "quote_length": len(row.anchor.quote),
            "quote_in_excerpt": quote_in_excerpt(row.anchor.quote,
                                                  row.fulltext_excerpt),
            "limitation": row.limitation,
            "limitation_quote_overlap": row.limitation_quote_overlap,
            "trace_components": dict(row.trace_components),
            "trace_score": row.trace_score,
            "limitation_verified": bool(row.limitation_verified),
        }
        entries.append(entry)
    payload = {
        "trace_components": list(TRACE_COMPONENTS),
        "component_reasons": dict(COMPONENT_REASONS),
        "checked_rows": len(entries),
        "verified_rows": sum(1 for e in entries if e["limitation_verified"]),
        "entries": entries,
    }
    return payload


def render_missing_payload(matrix: ReadMatrix) -> dict[str, Any]:
    payload = {
        "missing_token": str(matrix.config["missing_token"]),
        "excluded_count": len(matrix.excluded),
        "policy": "来源绑定不全或四列缺失的记录显式排除，不推测补齐、不进入主矩阵",
        "excluded": [dict(x) for x in matrix.excluded],
    }
    return payload


def render_consistency_payload(matrix: ReadMatrix) -> dict[str, Any]:
    payload = {
        "copy_threshold": float(matrix.config["copy_threshold"]),
        "four_columns": list(FOUR_COLUMNS),
        "checked_rows": len(matrix.rows),
        "error_flag_count": sum(1 for f in matrix.consistency_flags
                                if f.get("level") == "error"),
        "warning_flag_count": sum(1 for f in matrix.consistency_flags
                                  if f.get("level") == "warning"),
        "flags": [dict(x) for x in matrix.consistency_flags],
    }
    return payload


def render_stats_payload(matrix: ReadMatrix) -> dict[str, Any]:
    payload = {
        "stats": matrix.stats.to_dict() if matrix.stats else None,
        "four_columns": list(FOUR_COLUMNS),
        "trace_components": list(TRACE_COMPONENTS),
    }
    return payload


def render_verification_payload(matrix: ReadMatrix) -> dict[str, Any]:
    payload = {
        "data_origin": matrix.data_origin,
        "notice": matrix.notice,
        "source_file": matrix.source_file,
        "schema_issues": [i.to_dict() for i in matrix.issues],
        "schema_error_count": sum(1 for i in matrix.issues
                                  if i.severity == "error"),
        "schema_warning_count": sum(1 for i in matrix.issues
                                    if i.severity == "warning"),
        "verification_level": "quote_to_excerpt_traceability",
        "statement": "局限列只有在引句可逐字定位于原文摘录、且页码/章节/段落齐全时"
                     "才标记为来自原文；绑定不全者显式排除",
        "config": dict(matrix.config),
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    payload = {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }
    return payload


def render_markdown(matrix: ReadMatrix, checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染人可读报告：四列矩阵、来源绑定、一致性、排除清单、断言表。"""
    lines: list[str] = []
    lines.append("# 004 精读矩阵（问题-方法-结论-局限）")
    lines.append("")
    lines.append(f"- 项目：{matrix.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 参考日期：{matrix.reference_date or '（未提供）'}")
    lines.append(f"- 数据来源：{matrix.data_origin}")
    if matrix.notice:
        lines.append(f"- 数据声明：{matrix.notice}")
    lines.append(f"- 精读协议：{matrix.reading_protocol or '（未提供）'}")
    lines.append(f"- 合格行数：{len(matrix.rows)}（要求 >= {config['min_rows']}）")
    lines.append(f"- 缺失显式标记：{config['missing_token']}")
    lines.append("")
    lines.append("> 本文件由程序渲染；四列内容、页码、引句、原文摘录均来自输入材料。"
                 "程序不代写局限，绑定不全者显式排除，不推测补齐。")
    lines.append("")
    lines.append("## 1. 四列矩阵")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "题名", FOUR_COLUMN_LABELS["question"],
         FOUR_COLUMN_LABELS["method"], FOUR_COLUMN_LABELS["conclusion"],
         FOUR_COLUMN_LABELS["limitation"]],
        [[r.paper_id, r.title, r.question, r.method, r.conclusion, r.limitation]
         for r in matrix.rows],
    ))
    lines.append("## 2. 局限来源绑定（可追溯性）")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "页码", "章节", "段落", "原文引句", "引句可定位", "绑定分", "词元重合"],
        [[r.paper_id, r.anchor.page, r.anchor.section, r.anchor.paragraph,
          r.anchor.quote,
          "是" if r.trace_components.get("quote_traceable") else "否",
          f"{r.trace_score:.3f}", f"{r.limitation_quote_overlap:.3f}"]
         for r in matrix.rows],
    ))
    lines.append("## 3. 被显式排除的记录")
    lines.append("")
    if matrix.excluded:
        lines.append(io.markdown_table(
            ["编号", "排除原因", "缺失字段", "显式标记"],
            [[x["paper_id"], x["reason"], ", ".join(x["missing_fields"]) or "（无）",
              ", ".join(f"{k}={v}" for k, v in x["explicit_markers"].items())]
             for x in matrix.excluded],
        ))
    else:
        lines.append("无被排除记录。")
    lines.append("")
    lines.append("## 4. 矩阵一致性检查")
    lines.append("")
    if matrix.consistency_flags:
        lines.append(io.markdown_table(
            ["对象", "级别", "代码", "说明"],
            [[f["row_id"], f["level"], f["code"], f["detail"]]
             for f in matrix.consistency_flags],
        ))
    else:
        lines.append("未产生一致性问题标记。")
    lines.append("")
    lines.append("## 5. 验收标准与程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail or c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 6. 口径说明")
    lines.append("")
    lines.append("- 局限列是否『来自原文』由引句在原文摘录中的逐字定位证明，非语义推测。")
    lines.append("- 页码支持 p.4 / pp.5-6 / 4-5；年份与 DOI 只做规范化，不等于元数据核实。")
    lines.append("- 自检（selftest）模式产物不是科研结论；真实模式缺输入时步骤被阻塞。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个确定性用例；数值型可给绝对误差容限。"""
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type, func: Any, *args: Any, **kwargs: Any) -> bool:
    """断言调用抛出指定异常类型。"""
    try:
        func(*args, **kwargs)
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _probe_rows(count: int = 12) -> list[MatrixRow]:
    """自测专用的内存精读行；不读取任何外部文件。"""
    rows: list[MatrixRow] = []
    for i in range(count):
        quote = f"本实验局限编号为 {i} 的样本范围与语料覆盖"
        excerpt = (f"第1段：结果与讨论。{quote}，因此结论需谨慎外推。"
                   f"我们在编号为 {i} 的集合上完成了评估。")
        title = f"Evidence study number {i}"
        doi, norm_id = normalize_literature_id(f"10.6000/probe{i}", title)
        rows.append(MatrixRow(
            paper_id=f"Q{i:02d}", title=title, doi_raw=f"10.6000/probe{i}",
            doi=doi, norm_id=norm_id, title_norm=normalize_title(title),
            year=2024, venue="Self Test Venue",
            question=f"研究问题编号 {i} 如何界定",
            method=f"研究方法编号 {i} 的流程设计",
            conclusion=f"研究结论编号 {i} 的观测结果",
            limitation=f"研究局限编号 {i} 样本范围与语料覆盖",
            anchor=SourceAnchor(page="p.2", section="讨论", paragraph=1,
                                quote=quote, excerpt_ref=f"Q{i:02d}#para1"),
            fulltext_excerpt=excerpt,
        ))
    return rows


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性测试，含多个已知参考值。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_CSV))
    cases.append(_case("four_columns_order", list(FOUR_COLUMNS),
                       ["question", "method", "conclusion", "limitation"]))
    cases.append(_case("missing_token_literal", MISSING_TOKEN, "__MISSING__"))

    # 文本规范化与相似度
    cases.append(_case("whitespace_fold",
                       normalize_whitespace("  a\t b \n c  "), "a b c"))
    cases.append(_case("unicode_fold", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_title_stable",
                       normalize_title("A, Study: of X!"),
                       normalize_title("a study of x")))
    cases.append(_case("tokenize_cjk", "文" in tokenize("中文abc"), True))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_sim",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_winkler_martha",
                       jaro_winkler("MARTHA", "MARHTA"), 0.9611111111111111,
                       tolerance=1e-9))
    cases.append(_case("jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("fingerprint_length",
                       len(title_fingerprint("anything")), 16))

    # 标识符 / 年份 / 页码
    cases.append(_case("doi_bare", parse_doi("10.1000/182"), "10.1000/182"))
    cases.append(_case("doi_from_url",
                       parse_doi("https://doi.org/10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("doi_prefixed",
                       normalize_doi("DOI: 10.5555/XYZ_1"), "10.5555/xyz_1"))
    cases.append(_case("doi_validate_good", validate_doi("10.1234/abc"), True))
    cases.append(_case("doi_validate_bad", validate_doi("10.12/abc"), False))
    cases.append(_case("year_int", normalize_year(2024), 2024))
    cases.append(_case("year_str", normalize_year("2023"), 2023))
    cases.append(_case("year_slash", normalize_year("2022/06"), 2022))
    cases.append(_case("year_bad", normalize_year("no year here"), 0))
    doi_val, norm_id = normalize_literature_id("10.6000/x", "Some Title")
    cases.append(_case("norm_id_doi", norm_id, "doi:10.6000/x"))
    cases.append(_case("norm_id_doi_value", doi_val, "10.6000/x"))
    empty_doi, fallback_id = normalize_literature_id("", "Some Title")
    cases.append(_case("norm_id_fallback_empty_doi", empty_doi, ""))
    cases.append(_case("norm_id_fallback_ti",
                       fallback_id, "ti:" + title_fingerprint("Some Title")))
    cases.append(_case("page_single", parse_page_range("p.4"), (4, 4)))
    cases.append(_case("page_multi", parse_page_range("pp.5-6"), (5, 6)))
    cases.append(_case("page_plain_range", parse_page_range("4-5"), (4, 5)))
    cases.append(_case("page_double_digit", parse_page_range("p.10"), (10, 10)))
    cases.append(_case("page_bad_text", parse_page_range("chapter 3"), (0, 0)))
    cases.append(_case("page_bad_order", parse_page_range("9-3"), (0, 0)))
    cases.append(_case("page_empty", parse_page_range(""), (0, 0)))

    # 引句可追溯与来源绑定
    excerpt = "第3段：本实验仅在英文摘要集合上完成，尚未覆盖全文与多语种材料，结论受限。"
    quote_ok = "本实验仅在英文摘要集合上完成，尚未覆盖全文与多语种材料"
    quote_fake = "该方法在极低资源语言上完全失效且无任何补救措施"
    cases.append(_case("quote_in_excerpt_true",
                       quote_in_excerpt(quote_ok, excerpt), True))
    cases.append(_case("quote_in_excerpt_false",
                       quote_in_excerpt(quote_fake, excerpt), False))
    cases.append(_case("quote_in_excerpt_empty",
                       quote_in_excerpt("", excerpt), False))
    cases.append(_case("quote_case_fold",
                       quote_in_excerpt("CAFE", "We drank CAFE today."), True))
    overlap = limitation_quote_overlap(
        "实验仅在英文摘要集合上完成，未覆盖全文与多语种材料", quote_ok)
    cases.append(_case("limitation_quote_overlap_positive", overlap > 0.0, True))
    good_anchor = SourceAnchor(page="p.4", section="讨论与局限", paragraph=3,
                               quote=quote_ok, excerpt_ref="P01#para3")
    good_row = MatrixRow(
        paper_id="P01", title="T", doi="10.6000/x",
        norm_id="doi:10.6000/x", year=2024,
        question="研究问题如何界定",
        method="基于证据审计的方法流程", conclusion="观测到覆盖率变化",
        limitation="实验仅在英文摘要集合上完成，未覆盖全文与多语种材料",
        anchor=good_anchor, fulltext_excerpt=excerpt)
    verified, trace, components, ov = bind_limitation_source(good_row)
    cases.append(_case("bind_complete_verified", verified, True))
    cases.append(_case("bind_complete_trace", trace, 1.0))
    cases.append(_case("bind_complete_components",
                       sum(1 for v in components.values() if v), 5))
    cases.append(_case("bind_complete_overlap", ov > 0.0, True))
    no_quote = MatrixRow(
        paper_id="P02", title="T", question="研究问题如何界定",
        method="基于证据审计的方法流程", conclusion="观测到覆盖率变化",
        limitation="缺少可定位的局限引句",
        anchor=SourceAnchor(page="p.2", section="讨论", paragraph=2, quote=""),
        fulltext_excerpt=excerpt)
    v2, t2, c2, _ = bind_limitation_source(no_quote)
    cases.append(_case("bind_missing_quote_verified", v2, False))
    cases.append(_case("bind_missing_quote_component",
                       c2["quote_present"], False))
    cases.append(_case("bind_missing_quote_trace_lt_one", t2 < 1.0, True))
    bad_trace = MatrixRow(
        paper_id="P03", title="T", question="研究问题如何界定",
        method="基于证据审计的方法流程", conclusion="观测到覆盖率变化",
        limitation="原文摘录中并不存在所填引句",
        anchor=SourceAnchor(page="p.6", section="局限", paragraph=3,
                            quote=quote_fake),
        fulltext_excerpt=excerpt)
    v3, _, c3, _ = bind_limitation_source(bad_trace)
    cases.append(_case("bind_untraceable_verified", v3, False))
    cases.append(_case("bind_untraceable_component",
                       c3["quote_traceable"], False))
    cases.append(_case("first_failed_reason",
                       first_failed_component(c3), "quote_not_in_excerpt"))

    # 四列校验与缺失标记
    cases.append(_case("mark_missing_empty", mark_missing("  "), MISSING_TOKEN))
    cases.append(_case("mark_missing_keeps", mark_missing("  证据链  "), "证据链"))
    cases.append(_case("four_columns_complete",
                       validate_four_columns(good_row, min_chars=4), []))
    partial = MatrixRow(paper_id="P04", title="T", question="研究问题如何界定",
                        method="基于证据审计的方法流程", conclusion="观测到覆盖率变化",
                        limitation=MISSING_TOKEN)
    cases.append(_case("four_columns_missing_limitation",
                       validate_four_columns(partial, min_chars=4),
                       ["limitation"]))
    short = MatrixRow(paper_id="P05", title="T", question="短",
                      method="基于证据审计的方法流程", conclusion="观测到覆盖率变化",
                      limitation="样本范围受限")
    cases.append(_case("four_columns_short_column",
                       "question" in validate_four_columns(short, min_chars=4),
                       True))
    row_issues = validate_row_schema(good_row, index=0, min_chars=4)
    cases.append(_case("row_schema_no_error",
                       any(i.severity == "error" for i in row_issues), False))

    # 一致性检查
    flags_clean = check_matrix_consistency([good_row], copy_threshold=0.90)
    cases.append(_case("consistency_clean_no_error",
                       any(f["level"] == "error" for f in flags_clean), False))
    copied = MatrixRow(
        paper_id="P06", title="T", question="同一段文本重复出现在两列",
        method="同一段文本重复出现在两列", conclusion="观测到覆盖率变化",
        limitation="样本范围受限")
    flags_copy = check_cross_column_copy(copied, threshold=0.90)
    cases.append(_case("consistency_detects_copy",
                       any(f["code"] == "cross_column_duplicate"
                           for f in flags_copy), True))
    dup_rows = [good_row, MatrixRow(paper_id="P01", title="T2",
                                    norm_id=good_row.norm_id or "doi:10.6000/x")]
    cases.append(_case("detect_duplicate_ids",
                       len(detect_duplicate_ids(dup_rows)) > 0, True))

    # 各 dataclass 往返
    cases.append(_case("roundtrip_sourceanchor",
                       SourceAnchor.from_dict(good_anchor.to_dict()).to_dict(),
                       good_anchor.to_dict()))
    good_row.norm_id = "doi:10.6000/x"
    good_row.trace_components = dict(components)
    cases.append(_case("roundtrip_matrixrow",
                       MatrixRow.from_dict(good_row.to_dict()).to_dict(),
                       good_row.to_dict()))
    issue = SchemaIssue("papers[0].limitation", "来源绑定缺失", "error", "limitation")
    cases.append(_case("roundtrip_schemaissue",
                       SchemaIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    stats = MatrixStats(total_papers=12, row_count=12,
                        four_column_complete_count=12, limitation_verified_count=12,
                        excluded_count=0, missing_field_total=0,
                        trace_score_mean=1.0, limitation_quote_overlap_mean=0.5,
                        duplicate_ids=[], error_flag_count=0)
    cases.append(_case("roundtrip_matrixstats",
                       MatrixStats.from_dict(stats.to_dict()).to_dict(),
                       stats.to_dict()))

    # 端到端（全部内存数据）
    probe = ReadMatrix(
        project_title="自检", reading_protocol="局限须绑定原文引句",
        four_columns=list(FOUR_COLUMNS), all_rows=_probe_rows(12),
        data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE,
        config={"min_rows": 10, "max_rows": 15, "min_column_chars": 4,
                "copy_threshold": 0.90, "overlap_min": 0.0,
                "missing_token": MISSING_TOKEN},
    )
    analyzed = analyze_matrix(probe)
    cases.append(_case("e2e_row_count", len(analyzed.rows), 12))
    cases.append(_case("e2e_no_excluded", len(analyzed.excluded), 0))
    cases.append(_case("e2e_all_verified",
                       all(r.limitation_verified for r in analyzed.rows), True))
    cases.append(_case("e2e_no_error_flags",
                       analyzed.stats.error_flag_count if analyzed.stats else 1, 0))
    cases.append(_case("e2e_trace_mean_one",
                       analyzed.stats.trace_score_mean if analyzed.stats else 0.0,
                       1.0))
    cases.append(_case("e2e_roundtrip",
                       ReadMatrix.from_dict(analyzed.to_dict()).to_dict(),
                       analyzed.to_dict()))

    csv_rows = render_csv_rows(analyzed)
    cases.append(_case("render_csv_row_count", len(csv_rows), 12))
    cases.append(_case("render_csv_fields",
                       all(k in csv_rows[0] for k in CSV_FIELDS), True))
    trace_payload = render_traceability_payload(analyzed)
    cases.append(_case("trace_payload_verified_rows",
                       trace_payload["verified_rows"], 12))
    missing_payload = render_missing_payload(analyzed)
    cases.append(_case("missing_payload_excluded",
                       missing_payload["excluded_count"], 0))
    report = render_markdown(analyzed, [], analyzed.config)
    cases.append(_case("report_states_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("report_has_traceability", "可追溯性" in report, True))
    cases.append(_case("self_test_payload_total",
                       render_self_test_payload(cases)["total"], len(cases)))
    return cases


# ---------------------------------------------------------------------------
# 11. 步骤实现
# ---------------------------------------------------------------------------


class Step004(Step):
    """004 deep_read_matrix：四列强校验、局限来源追溯与一致性复核。"""

    SPEC_NUM = 4  # 与 steps_data.py 的 num=4 对应（审计按字面量校验）
    requires_human = True
    description = ("精读 10-15 篇并提取问题/方法/结论/局限四列矩阵，校验局限来源"
                   "（页码/段落/原文引句）可追溯性，缺失显式标记，做标识规范化与一致性检查")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.matrix: ReadMatrix | None = None
        self.selftest_results: list[dict[str, Any]] = []

    def _load_and_analyze(self) -> None:
        matrix = load_read_matrix(self.ctx, self.config)
        matrix = analyze_matrix(matrix)
        blocking = [i for i in matrix.issues if i.severity == "error"]
        if blocking:
            raise MatrixSpecError(
                "输入材料不满足 004 验收标准，停止产出：\n  - "
                + "\n  - ".join(i.message for i in blocking[:12]))
        self.matrix = matrix

    def _write(self) -> list[Path]:
        assert self.matrix is not None
        matrix = self.matrix
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        main_rel = spec_of(STEP_NUM).artifact_rel

        written.append(store.write_csv(
            main_rel, render_csv_rows(matrix), fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "matrix": matrix.to_dict(),
        }))
        written.append(store.write_json(ARTIFACT_TRACE,
                                        render_traceability_payload(matrix)))
        written.append(store.write_json(ARTIFACT_MISSING,
                                        render_missing_payload(matrix)))
        written.append(store.write_json(ARTIFACT_CONSISTENCY,
                                        render_consistency_payload(matrix)))
        written.append(store.write_json(ARTIFACT_STATS,
                                        render_stats_payload(matrix)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(matrix)))
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(
                                            self.selftest_results)))

        # 报告内要渲染断言表，存在自引用；两遍渲染使报告内断言状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(matrix, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MARKDOWN, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(matrix, final_checks, self.config)
        store.write_text(ARTIFACT_MARKDOWN, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load_and_analyze()
        written = self._write()
        assert self.matrix is not None
        stats = self.matrix.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "total_papers": len(self.matrix.all_rows),
                "row_count": len(self.matrix.rows),
                "excluded_count": len(self.matrix.excluded),
                "four_column_complete_count":
                    stats.four_column_complete_count if stats else 0,
                "limitation_verified_count":
                    stats.limitation_verified_count if stats else 0,
                "error_flag_count": stats.error_flag_count if stats else 0,
                "trace_score_mean": stats.trace_score_mean if stats else 0.0,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.matrix.data_origin,
            },
            note="四列内容、页码、引句与原文摘录均来自输入材料；程序只做规范化、"
                 "可追溯性校验、一致性检查与显式缺失标记，不代写研究内容",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 004 验收标准逐条转成基于产物内容/复算结果的复核断言。"""
        matrix = self.matrix
        checks: list[Check] = []
        if matrix is None:
            return [Check("matrix_loaded", False, "精读矩阵未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MARKDOWN)
            except (FileNotFoundError, OSError):
                report_text = ""
        main_rel = spec_of(STEP_NUM).artifact_rel
        try:
            csv_rows = io.read_csv(self.store.resolve(main_rel))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        token = str(self.config["missing_token"])
        min_chars = int(self.config["min_column_chars"])

        checks.append(Check(
            "matrix_row_count_ge_min",
            int(self.config["min_rows"]) <= len(csv_rows)
            <= int(self.config["max_rows"]),
            f"主矩阵 CSV 行数 {len(csv_rows)}，要求 "
            f"[{self.config['min_rows']},{self.config['max_rows']}]",
            main_rel))
        four_ok = [
            row for row in csv_rows
            if all(str(row.get(col, "")).strip()
                   and str(row.get(col, "")).strip() != token
                   and len(str(row.get(col, "")).strip()) >= min_chars
                   for col in FOUR_COLUMNS)
        ]
        checks.append(Check(
            "four_columns_all_nonempty",
            bool(csv_rows) and len(four_ok) == len(csv_rows),
            f"四列均非空且非占位标记的行 {len(four_ok)}/{len(csv_rows)}",
            main_rel))
        verified_rows = sum(1 for row in csv_rows
                            if str(row.get("limitation_verified", "")) == "1")
        checks.append(Check(
            "limitation_source_bound_for_all",
            bool(csv_rows) and verified_rows == len(csv_rows),
            f"局限来源绑定通过 {verified_rows}/{len(csv_rows)} 行",
            main_rel))
        try:
            trace_payload = self.store.read_json(ARTIFACT_TRACE)
            trace_entries = trace_payload.get("entries", [])
        except (FileNotFoundError, OSError, ValueError):
            trace_entries = []
        quote_ok = sum(1 for e in trace_entries
                       if bool(e.get("quote_in_excerpt"))
                       and bool(e.get("limitation_verified"))
                       and all(e.get("trace_components", {}).get(k, False)
                               for k in TRACE_COMPONENTS))
        checks.append(Check(
            "quote_traceable_to_excerpt",
            bool(trace_entries) and quote_ok == len(csv_rows),
            f"引句可逐字定位且五组件齐全 {quote_ok}/{len(csv_rows)} 行",
            ARTIFACT_TRACE))
        bad_pages = [row.get("source_page", "") for row in csv_rows
                     if parse_page_range(row.get("source_page", "")) == (0, 0)]
        checks.append(Check(
            "page_format_valid",
            bool(csv_rows) and not bad_pages,
            f"页码解析失败 {len(bad_pages)} 行",
            main_rel))
        norm_ids = [str(row.get("literature_id", "")) for row in csv_rows]
        id_ok = (bool(norm_ids)
                 and all(x.startswith(("doi:", "ti:")) for x in norm_ids)
                 and len(norm_ids) == len(set(norm_ids)))
        checks.append(Check(
            "literature_ids_normalized_and_unique",
            id_ok,
            f"规范化标识 {len(set(norm_ids))}/{len(norm_ids)} 唯一",
            main_rel))
        try:
            consistency_payload = self.store.read_json(ARTIFACT_CONSISTENCY)
            error_flags = int(consistency_payload.get("error_flag_count", -1))
        except (FileNotFoundError, OSError, ValueError):
            error_flags = -1
        checks.append(Check(
            "no_error_consistency_flags",
            error_flags == 0,
            f"error 级一致性标记 {error_flags} 条",
            ARTIFACT_CONSISTENCY))
        checks.append(Check(
            "csv_row_count_matches_stats",
            len(csv_rows) == (matrix.stats.row_count if matrix.stats else -1),
            f"CSV 行数 {len(csv_rows)}，统计记录 "
            f"{matrix.stats.row_count if matrix.stats else -1}",
            ARTIFACT_STATS))
        try:
            missing_payload = self.store.read_json(ARTIFACT_MISSING)
            excluded = missing_payload.get("excluded", [])
            excluded_count = int(missing_payload.get("excluded_count", -1))
        except (FileNotFoundError, OSError, ValueError):
            excluded, excluded_count = [], -1
        documented = (
            excluded_count == len(matrix.excluded)
            and len(matrix.all_rows) == len(csv_rows) + excluded_count
            and all(str(x.get("reason", "")).strip()
                    and any(v == token for v in x.get("explicit_markers", {}).values())
                    for x in excluded)
        )
        checks.append(Check(
            "excluded_rows_explicitly_documented",
            documented,
            f"总论文 {len(matrix.all_rows)} = 合格 {len(csv_rows)} + 排除 "
            f"{excluded_count}；全部排除记录带原因与显式标记",
            ARTIFACT_MISSING))
        try:
            overlap_values = [float(row.get("limitation_quote_overlap", -1.0))
                              for row in csv_rows]
            overlap_ok = bool(overlap_values) and all(
                v >= float(self.config["overlap_min"]) for v in overlap_values)
        except (TypeError, ValueError):
            overlap_ok = False
        checks.append(Check(
            "limitation_quote_overlap_nonnegative",
            overlap_ok,
            "局限与原文引句的词元重合度均达到参考下限",
            ARTIFACT_TRACE))
        try:
            trace_scores = [float(row.get("trace_score", -1.0))
                            for row in csv_rows]
            bounded = bool(trace_scores) and all(0.0 <= v <= 1.0
                                                 for v in trace_scores)
            recomputed_mean = (round(sum(trace_scores) / len(trace_scores), 6)
                               if trace_scores else -1.0)
            stored_mean = (matrix.stats.trace_score_mean
                           if matrix.stats else -2.0)
        except (TypeError, ValueError):
            bounded, recomputed_mean, stored_mean = False, -1.0, -2.0
        checks.append(Check(
            "trace_score_bounded_and_mean_recomputable",
            bounded and abs(recomputed_mean - stored_mean) <= 1e-6,
            f"绑定分均值复算 {recomputed_mean}，产物 {stored_mean}",
            ARTIFACT_STATS))
        try:
            structured = self.store.read_json(ARTIFACT_JSON)
            rebuilt = ReadMatrix.from_dict(structured["matrix"])
            roundtrip_ok = rebuilt.to_dict() == structured["matrix"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容逐字段一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [i for i in matrix.issues if i.severity == "error"],
            f"schema 错误 {sum(1 for i in matrix.issues if i.severity == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "markdown_contains_all_rows_and_criterion",
            bool(report_text)
            and all(r.paper_id in report_text for r in matrix.rows)
            and spec_of(STEP_NUM).acceptance[:10] in report_text
            and matrix.data_origin in report_text,
            "Markdown 报告含全部编号、数据来源与原始验收标准",
            ARTIFACT_MARKDOWN))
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


STEP_CLASS = Step004


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 004 deep_read_matrix：四列精读矩阵、局限来源追溯与一致性校验")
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
