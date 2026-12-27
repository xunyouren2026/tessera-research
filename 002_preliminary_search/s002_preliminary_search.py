# -*- coding: utf-8 -*-
"""步骤 002/100 · preliminary_search（关键词初步检索登记与命中量复算）。

规格（唯一来源：项目根 steps_data.py 的 num=2 条目，本模块不复制假规格）：
    职责  : 3-5 组关键词初步检索，记录检索式与命中量
    输入  : 宽泛方向（本实现从结构化输入读取关键词组与各库命中量记录）
    输出  : 检索式列表 + 各库命中量记录
    产物  : outputs/002_search_log.md
    验收  : 每组关键词记录数据库、检索式、时间窗、命中量；命中量级可支撑判断冷热

本模块做的是一件真实、有限、可验证的软件工作：**把"关键词组 + 布尔检索式
+ 数据库 + 时间窗 + 各库命中量"变成可解析、可规范化、可去重、可复算、带溯源、
带程序化验收的结构化检索日志**。所有命中量都来自输入材料的真实计数，程序只做
解析、统计与渲染，不联网、不臆造命中数、不下达研究判定。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出关键词或检索式。关键词、检索式、时间窗、命中量必须来自
      ``selftest_inputs/002_input.json``（自检）或 ``inputs/002_input.json``
      （真实），缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把"检索式语法合法"谎称为"已在数据库执行过检索"。命中量是录入值，
      程序只做一致性与统计复算，报告显式写出该口径。
    * 不把"命中量高低"包装成研究结论。冷热只输出可复算指标（分位数、对数
      热度、命中占比）与基于阈值的分级标签，需人工判读。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。布尔检索式词法/语法分析、规范化与
去重、数据库标识校验、时间窗解析、命中量统计、多库合并、覆盖度/冷热复算指标、
多格式渲染与确定性自测，全部在本文件内用标准库真实实现。可直接单跑：

    python 002_preliminary_search/s002_preliminary_search.py --self-test
    python 002_preliminary_search/s002_preliminary_search.py --list-tests
    python 002_preliminary_search/s002_preliminary_search.py --selftest
    python -m research_agent run 002 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（002_preliminary_search/），不是 Python 包。
# 加入项目根，使 `python 002_preliminary_search/s002_preliminary_search.py --self-test`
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

STEP_NUM = 2
SLUG = "preliminary_search"

ARTIFACT_MD = "002_search_log.md"
ARTIFACT_QUERIES_JSON = "002_queries.json"
ARTIFACT_QUERIES_CSV = "002_queries.csv"
ARTIFACT_HITS_CSV = "002_hits.csv"
ARTIFACT_HITS_JSONL = "002_hits.jsonl"
ARTIFACT_HIT_TOTALS_JSON = "002_hit_totals.json"
ARTIFACT_METRICS_JSON = "002_metrics.json"
ARTIFACT_SELFTEST = "002_self_test.json"
ARTIFACT_VERIFICATION = "002_verification.json"

INPUT_NAME = "002_input"

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_MIN_GROUPS = 3
DEFAULT_MAX_GROUPS = 5
DEFAULT_HOT_QUANTILE = 0.75
DEFAULT_WARM_QUANTILE = 0.25
DEFAULT_HEAT_LOG_BASE = 10.0
DEFAULT_REFERENCE_WINDOW_YEARS = 10
DEFAULT_MIN_HITS_FOR_COVERAGE = 1
DEFAULT_MIN_QUERY_TERMS = 1

MIN_VALID_YEAR = 1900
MAX_VALID_YEAR = 2100

# 已知数据库标识：规范名集合 + 别名映射（别名全部折叠为小写键）。
CANONICAL_DATABASES = (
    "Semantic Scholar", "OpenAlex", "arXiv", "Crossref", "PubMed", "Scopus",
    "Web of Science", "IEEE Xplore", "ACM Digital Library", "Google Scholar",
    "dblp", "CNKI",
)

_RAW_DATABASE_ALIASES = (
    ("s2", "Semantic Scholar"), ("semanticscholar", "Semantic Scholar"),
    ("semantic scholar", "Semantic Scholar"),
    ("openalex", "OpenAlex"),
    ("arxiv", "arXiv"), ("arxiv.org", "arXiv"),
    ("crossref", "Crossref"),
    ("pubmed", "PubMed"), ("medline", "PubMed"),
    ("scopus", "Scopus"),
    ("wos", "Web of Science"), ("web of science", "Web of Science"),
    ("web of knowledge", "Web of Science"),
    ("ieee", "IEEE Xplore"), ("ieee xplore", "IEEE Xplore"),
    ("acm", "ACM Digital Library"), ("acm dl", "ACM Digital Library"),
    ("acm digital library", "ACM Digital Library"),
    ("gscholar", "Google Scholar"), ("google scholar", "Google Scholar"),
    ("dblp", "dblp"),
    ("cnki", "CNKI"), ("中国知网", "CNKI"),
)


def _build_database_alias_map() -> dict[str, str]:
    """构造别名到规范名的映射，并把规范名自身（小写）也登记进去。

    这样无论输入写别名（s2 / WOS / 中国知网）还是写规范名（Semantic Scholar），
    normalize_database 都能收敛到同一个规范标识，便于跨库合并时判重。
    """
    table: dict[str, str] = {}
    for alias, canonical in _RAW_DATABASE_ALIASES:
        table[alias.strip().lower()] = canonical
    for canonical in CANONICAL_DATABASES:
        table[canonical.lower()] = canonical
    return table


DATABASE_ALIASES = _build_database_alias_map()

# 允许出现在布尔检索式里的字段限定名（覆盖度指标按此集合计算比例）。
FIELD_NAMES = frozenset({
    "title", "abstract", "keywords", "author", "venue", "all",
})
BOOLEAN_OPERATORS = ("AND", "OR", "NOT")
HEAT_BANDS = ("hot", "warm", "cold")

# 覆盖度综合分权重：总和为 1.0，口径固定可复算。
COVERAGE_WEIGHTS = {
    "database": 0.30,
    "field": 0.20,
    "operator": 0.20,
    "term": 0.15,
    "window": 0.15,
}

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 布尔检索式词法单元：空白 / 括号 / 引号短语 / 字段前缀 / 普通词 / 其它字符。
_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<lparen>\()
  | (?P<rparen>\))
  | "(?P<phrase_text>[^"]*)"
  | (?P<field>[A-Za-z_][A-Za-z0-9_]*):
  | (?P<word>[^\s()"':]+)
  | (?P<other>.)
""", re.VERBOSE)

WORD_CLEAN_RE = re.compile(r"\s+")
PURE_INT_RE = re.compile(r"^\d+$")
YEAR_RANGE_RE = re.compile(r"^(\d{4})\s*[-~]\s*(\d{4})$")
SINGLE_YEAR_RE = re.compile(r"^(\d{4})$")
MONTH_RANGE_RE = re.compile(r"^(\d{4})/(\d{1,2})\s*-\s*(\d{4})/(\d{1,2})$")
RELATIVE_WINDOW_RE = re.compile(r"^(?:last|past|recent)\s+(\d{1,2})\s+years?$",
                                re.IGNORECASE)
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")

# AST 节点优先级（数字越大结合越紧）：用于规范化时决定是否补括号。
_PRECEDENCE = {
    "OR": 1, "AND": 2, "NOT": 3,
    "TERM": 4, "PHRASE": 4, "FIELDTERM": 4,
}

HIT_CSV_FIELDS = (
    "group_id", "database", "hit_count", "retrieved_at", "time_window",
    "canonical_query", "note",
)
QUERY_CSV_FIELDS = (
    "group_id", "keywords", "query", "canonical_query", "fingerprint",
    "field_scope", "operator", "time_window", "start_year", "end_year",
    "span_months", "database_count", "total_hits",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class QuerySyntaxError(ValueError):
    """布尔检索式词法或语法不合法（括号不配对、字段前缀缺值、多余 token 等）。"""


class DatabaseIdentifierError(ValueError):
    """数据库标识无法收敛到允许清单内的规范名。"""


class TimeWindowError(ValueError):
    """时间窗字符串无法解析，或起止顺序/取值非法。"""


class HitCountError(ValueError):
    """命中量不是非负整数（布尔值、负数、小数、非数字字符串均不合规）。"""


class SearchSchemaError(ValueError):
    """检索输入材料的整体 schema 不满足本步验收标准，应阻塞产出。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 词法/语法数据模型（Token 与布尔 AST，均带 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Token:
    """一个布尔检索式词法单元。

    ``value`` 对 FIELDTERM 是 dict（field/term/is_phrase），其余为字符串。
    ``position`` 记录该单元在原始串中的起始下标，便于报错定位。
    """

    kind: str = ""
    value: Any = ""
    position: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value,
                "position": self.position}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Token":
        return cls(kind=str(payload.get("kind", "")),
                   value=payload.get("value", ""),
                   position=int(payload.get("position", 0)))


@dataclass
class BoolNode:
    """布尔检索式抽象语法树的节点。

    AND / OR / NOT 为内部节点，children 依次存操作数；TERM / PHRASE /
    FIELDTERM 为叶子，value 存词项或字段限定内容。
    """

    kind: str = "TERM"
    value: Any = None
    children: list["BoolNode"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value,
                "children": [c.to_dict() for c in self.children]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BoolNode":
        raw_children = payload.get("children", [])
        children = [cls.from_dict(c) for c in raw_children] \
            if isinstance(raw_children, list) else []
        return cls(kind=str(payload.get("kind", "TERM")),
                   value=payload.get("value", None),
                   children=children)

    def is_leaf(self) -> bool:
        return self.kind in ("TERM", "PHRASE", "FIELDTERM")


# ---------------------------------------------------------------------------
# 3. 领域数据模型（每个都带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class HitRecord:
    """一条"某数据库在某检索式下的命中量"记录。

    ``database`` 存规范名；``hit_count`` 是输入录入的非负整数；
    ``retrieved_at`` / ``note`` 仅作溯源备注，不参与程序判定。
    """

    database: str = ""
    hit_count: int = 0
    retrieved_at: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"database": self.database, "hit_count": int(self.hit_count),
                "retrieved_at": self.retrieved_at, "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HitRecord":
        return cls(database=str(payload.get("database", "")),
                   hit_count=int(payload.get("hit_count", 0)),
                   retrieved_at=str(payload.get("retrieved_at", "")),
                   note=str(payload.get("note", "")))


@dataclass
class WindowSpec:
    """解析后的时间窗：起止年月、原始串、粒度与覆盖月数。

    ``span_months`` 用闭区间月数计算：(ey-sy)*12 + (em-sm) + 1，
    保证"2020-2026"这类整年区间得到 84 个月（7 年）。
    """

    start_year: int = 0
    start_month: int = 0
    end_year: int = 0
    end_month: int = 0
    raw: str = ""
    granularity: str = ""
    span_months: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"start_year": int(self.start_year),
                "start_month": int(self.start_month),
                "end_year": int(self.end_year),
                "end_month": int(self.end_month),
                "raw": self.raw,
                "granularity": self.granularity,
                "span_months": int(self.span_months)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WindowSpec":
        return cls(start_year=int(payload.get("start_year", 0)),
                   start_month=int(payload.get("start_month", 0)),
                   end_year=int(payload.get("end_year", 0)),
                   end_month=int(payload.get("end_month", 0)),
                   raw=str(payload.get("raw", "")),
                   granularity=str(payload.get("granularity", "")),
                   span_months=int(payload.get("span_months", 0)))

    @property
    def start_label(self) -> str:
        return f"{self.start_year:04d}-{self.start_month:02d}"

    @property
    def end_label(self) -> str:
        return f"{self.end_year:04d}-{self.end_month:02d}"


@dataclass
class QueryGroup:
    """一组关键词的完整检索记录：关键词、检索式、时间窗、各库命中量。"""

    group_id: str = ""
    keywords: list[str] = field(default_factory=list)
    query: str = ""
    canonical_query: str = ""
    fingerprint: str = ""
    field_scope: str = ""
    operator: str = "AND"
    time_window_raw: str = ""
    window: WindowSpec = field(default_factory=WindowSpec)
    hits: list[HitRecord] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"group_id": self.group_id,
                "keywords": list(self.keywords),
                "query": self.query,
                "canonical_query": self.canonical_query,
                "fingerprint": self.fingerprint,
                "field_scope": self.field_scope,
                "operator": self.operator,
                "time_window_raw": self.time_window_raw,
                "window": self.window.to_dict(),
                "hits": [h.to_dict() for h in self.hits],
                "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QueryGroup":
        raw_hits = payload.get("hits", [])
        hits = [HitRecord.from_dict(h) for h in raw_hits] \
            if isinstance(raw_hits, list) else []
        raw_window = payload.get("window", {})
        window = WindowSpec.from_dict(raw_window) \
            if isinstance(raw_window, Mapping) else WindowSpec()
        raw_keywords = payload.get("keywords", [])
        keywords = [str(k) for k in raw_keywords] \
            if isinstance(raw_keywords, list) else []
        return cls(group_id=str(payload.get("group_id", "")),
                   keywords=keywords,
                   query=str(payload.get("query", "")),
                   canonical_query=str(payload.get("canonical_query", "")),
                   fingerprint=str(payload.get("fingerprint", "")),
                   field_scope=str(payload.get("field_scope", "")),
                   operator=str(payload.get("operator", "AND")),
                   time_window_raw=str(payload.get("time_window_raw", "")),
                   window=window,
                   hits=hits,
                   note=str(payload.get("note", "")))

    @property
    def total_hits(self) -> int:
        return sum(h.hit_count for h in self.hits)

    @property
    def databases(self) -> list[str]:
        """本组涉及的规范数据库名（去重、排序）。"""
        return sorted({h.database for h in self.hits})


@dataclass
class CoverageMetrics:
    """查询覆盖度的可复算指标集合。全部由输入检索式与命中记录计算得到。"""

    group_count: int = 0
    distinct_databases: int = 0
    database_coverage_ratio: float = 0.0
    distinct_fields: list[str] = field(default_factory=list)
    field_coverage_ratio: float = 0.0
    operators: list[str] = field(default_factory=list)
    operator_coverage_ratio: float = 0.0
    unique_terms: int = 0
    total_terms: int = 0
    term_uniqueness: float = 0.0
    window_union_years: int = 0
    window_coverage_ratio: float = 0.0
    overall_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"group_count": int(self.group_count),
                "distinct_databases": int(self.distinct_databases),
                "database_coverage_ratio": float(self.database_coverage_ratio),
                "distinct_fields": list(self.distinct_fields),
                "field_coverage_ratio": float(self.field_coverage_ratio),
                "operators": list(self.operators),
                "operator_coverage_ratio": float(self.operator_coverage_ratio),
                "unique_terms": int(self.unique_terms),
                "total_terms": int(self.total_terms),
                "term_uniqueness": float(self.term_uniqueness),
                "window_union_years": int(self.window_union_years),
                "window_coverage_ratio": float(self.window_coverage_ratio),
                "overall_score": float(self.overall_score)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageMetrics":
        return cls(group_count=int(payload.get("group_count", 0)),
                   distinct_databases=int(payload.get("distinct_databases", 0)),
                   database_coverage_ratio=float(payload.get("database_coverage_ratio", 0.0)),
                   distinct_fields=[str(x) for x in payload.get("distinct_fields", [])],
                   field_coverage_ratio=float(payload.get("field_coverage_ratio", 0.0)),
                   operators=[str(x) for x in payload.get("operators", [])],
                   operator_coverage_ratio=float(payload.get("operator_coverage_ratio", 0.0)),
                   unique_terms=int(payload.get("unique_terms", 0)),
                   total_terms=int(payload.get("total_terms", 0)),
                   term_uniqueness=float(payload.get("term_uniqueness", 0.0)),
                   window_union_years=int(payload.get("window_union_years", 0)),
                   window_coverage_ratio=float(payload.get("window_coverage_ratio", 0.0)),
                   overall_score=float(payload.get("overall_score", 0.0)))


@dataclass
class HotColdMetrics:
    """冷热判断的可复算指标：基于输入命中量的分布统计与分位数分级。"""

    grand_total: int = 0
    group_count: int = 0
    mean_hits: float = 0.0
    median_hits: float = 0.0
    p25: float = 0.0
    p75: float = 0.0
    min_hits: int = 0
    max_hits: int = 0
    per_group: list[dict[str, Any]] = field(default_factory=list)
    band_counts: dict[str, int] = field(default_factory=dict)
    thresholds: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"grand_total": int(self.grand_total),
                "group_count": int(self.group_count),
                "mean_hits": float(self.mean_hits),
                "median_hits": float(self.median_hits),
                "p25": float(self.p25),
                "p75": float(self.p75),
                "min_hits": int(self.min_hits),
                "max_hits": int(self.max_hits),
                "per_group": list(self.per_group),
                "band_counts": dict(self.band_counts),
                "thresholds": dict(self.thresholds)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HotColdMetrics":
        return cls(grand_total=int(payload.get("grand_total", 0)),
                   group_count=int(payload.get("group_count", 0)),
                   mean_hits=float(payload.get("mean_hits", 0.0)),
                   median_hits=float(payload.get("median_hits", 0.0)),
                   p25=float(payload.get("p25", 0.0)),
                   p75=float(payload.get("p75", 0.0)),
                   min_hits=int(payload.get("min_hits", 0)),
                   max_hits=int(payload.get("max_hits", 0)),
                   per_group=[dict(x) for x in payload.get("per_group", [])],
                   band_counts={str(k): int(v) for k, v in payload.get("band_counts", {}).items()},
                   thresholds={str(k): float(v) for k, v in payload.get("thresholds", {}).items()})


@dataclass
class SearchDataset:
    """本步输入材料的顶层结构：元信息 + 关键词组列表 + 来源声明。"""

    project_title: str = ""
    reference_date: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    groups: list[QueryGroup] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"project_title": self.project_title,
                "reference_date": self.reference_date,
                "synthetic": bool(self.synthetic),
                "notice": self.notice,
                "data_origin": self.data_origin,
                "groups": [g.to_dict() for g in self.groups],
                "config": dict(self.config)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SearchDataset":
        raw_groups = payload.get("groups", [])
        groups = [QueryGroup.from_dict(g) for g in raw_groups] \
            if isinstance(raw_groups, list) else []
        raw_config = payload.get("config", {})
        config = dict(raw_config) if isinstance(raw_config, Mapping) else {}
        return cls(project_title=str(payload.get("project_title", "")),
                   reference_date=str(payload.get("reference_date", "")),
                   synthetic=bool(payload.get("synthetic", False)),
                   notice=str(payload.get("notice", "")),
                   data_origin=str(payload.get("data_origin", "")),
                   groups=groups,
                   config=config)


# ---------------------------------------------------------------------------
# 4. 文本规范化工具（全部内联，标准库实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格并去首尾。"""
    return WORD_CLEAN_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 折叠：把全角/兼容字符转成等价的 ASCII 形式，便于别名匹配。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_term(text: str) -> str:
    """规范化裸词项：Unicode 折叠 + 去空白 + 小写 + 空白折叠。"""
    return normalize_whitespace(fold_unicode(text).lower())


def normalize_phrase(text: str) -> str:
    """规范化短语内容：与裸词一致，但保留内部单空格（短语整体作为一个词项）。"""
    return normalize_whitespace(fold_unicode(text).lower())


def slugify_term(text: str) -> str:
    """把词项转成仅含字母数字与下划线的稳定键，用于词项集合比较。"""
    folded = fold_unicode(text).lower()
    return "".join(ch if ch.isalnum() else "_" for ch in folded).strip("_")


# ---------------------------------------------------------------------------
# 5. 布尔检索式：词法分析、语法分析、规范化、构造、指纹、去重、相似度
# ---------------------------------------------------------------------------


def tokenize_query(query: str) -> list[Token]:
    """把布尔检索式切分为词法单元序列。

    识别：左右括号、双引号短语、``field:`` 字段前缀（后接短语或裸词）、
    AND/OR/NOT 保留运算符、普通词项、以及任何非法字符（立即报错）。
    相邻词项之间的隐式 AND 由语法分析阶段处理，本函数不插入运算符。
    """
    text = str(query)
    tokens: list[Token] = []
    pending_field: str | None = None
    for match in _TOKEN_RE.finditer(text):
        kind = match.lastgroup
        if kind == "ws":
            continue
        if kind == "other":
            raise QuerySyntaxError(
                f"检索式含非法字符 {match.group()!r}（位置 {match.start()}）")
        if kind in ("lparen", "rparen"):
            if pending_field is not None:
                raise QuerySyntaxError(
                    f"字段前缀 {pending_field!r} 之后缺词项值（位置 {match.start()}）")
            tokens.append(Token(kind.upper(), match.group(), match.start()))
            continue
        if kind == "field":
            if pending_field is not None:
                raise QuerySyntaxError("字段前缀重复出现")
            pending_field = match.group("field").lower()
            continue
        if kind == "phrase_text":
            value = match.group("phrase_text")
            if pending_field is not None:
                tokens.append(Token("FIELDTERM", {
                    "field": pending_field, "term": value, "is_phrase": True,
                }, match.start()))
                pending_field = None
            else:
                tokens.append(Token("PHRASE", value, match.start()))
            continue
        if kind == "word":
            word = match.group("word")
            upper = word.upper()
            if pending_field is not None:
                tokens.append(Token("FIELDTERM", {
                    "field": pending_field, "term": word, "is_phrase": False,
                }, match.start()))
                pending_field = None
            elif upper in BOOLEAN_OPERATORS:
                tokens.append(Token(upper, word, match.start()))
            else:
                tokens.append(Token("TERM", word, match.start()))
            continue
    if pending_field is not None:
        raise QuerySyntaxError(f"字段前缀 {pending_field!r} 之后缺词项值")
    return tokens


class _QueryParser:
    """递归下降解析器：OR < AND < NOT < 原子，括号可提升优先级。

    语法（EBNF 近似）：
        or_expr   := and_expr (OR and_expr)*
        and_expr  := not_expr ((AND | <隐式>) not_expr)*
        not_expr  := NOT not_expr | atom
        atom      := '(' or_expr ')' | TERM | PHRASE | FIELDTERM
    """

    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = list(tokens)
        self.index = 0

    def _peek(self) -> Token | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _advance(self) -> Token:
        token = self.tokens[self.index]
        self.index += 1
        return token

    def parse(self) -> BoolNode:
        if not self.tokens:
            raise QuerySyntaxError("空检索式：没有可解析的词项")
        node = self._parse_or()
        leftover = self._peek()
        if leftover is not None:
            raise QuerySyntaxError(
                f"解析结束后仍有冗余 token {leftover.kind}（位置 {leftover.position}）")
        return node

    def _parse_or(self) -> BoolNode:
        node = self._parse_and()
        while self._peek() is not None and self._peek().kind == "OR":
            self._advance()
            node = BoolNode("OR", children=[node, self._parse_and()])
        return node

    def _parse_and(self) -> BoolNode:
        node = self._parse_not()
        while True:
            token = self._peek()
            if token is None or token.kind in ("OR", "RPAREN"):
                break
            if token.kind == "AND":
                self._advance()
            # 其余情况（NOT/LPAREN/TERM/PHRASE/FIELDTERM）视为隐式 AND。
            node = BoolNode("AND", children=[node, self._parse_not()])
        return node

    def _parse_not(self) -> BoolNode:
        token = self._peek()
        if token is not None and token.kind == "NOT":
            self._advance()
            return BoolNode("NOT", children=[self._parse_not()])
        return self._parse_atom()

    def _parse_atom(self) -> BoolNode:
        token = self._peek()
        if token is None:
            raise QuerySyntaxError("表达式意外结束：缺操作数")
        if token.kind == "LPAREN":
            self._advance()
            node = self._parse_or()
            closing = self._peek()
            if closing is None or closing.kind != "RPAREN":
                raise QuerySyntaxError("括号内表达式缺右括号")
            self._advance()
            return node
        if token.kind == "TERM":
            self._advance()
            return BoolNode("TERM", value=token.value)
        if token.kind == "PHRASE":
            self._advance()
            return BoolNode("PHRASE", value=token.value)
        if token.kind == "FIELDTERM":
            self._advance()
            return BoolNode("FIELDTERM", value=dict(token.value))
        raise QuerySyntaxError(f"意外 token {token.kind}（位置 {token.position}）")


def parse_boolean_query(query: str) -> BoolNode:
    """解析布尔检索式，返回抽象语法树根节点。"""
    return _QueryParser(tokenize_query(query)).parse()


def _flatten(node: BoolNode, operator: str) -> list[BoolNode]:
    """把左深的同运算符二元链展平为子节点列表，规范化输出时减少冗余括号。"""
    if node.kind == operator and len(node.children) == 2:
        return (_flatten(node.children[0], operator)
                + _flatten(node.children[1], operator))
    return [node]


def ast_to_canonical(node: BoolNode, parent_precedence: int = 0) -> str:
    """把 AST 渲染成规范检索式。

    规范化规则：词项与短语转小写、运算符大写、字段前缀小写、按优先级补括号、
    同运算符链展平。该函数是 canonicalize_query 的幂等基础。
    """
    precedence = _PRECEDENCE[node.kind]
    if node.kind == "TERM":
        body = normalize_term(str(node.value))
    elif node.kind == "PHRASE":
        body = '"' + normalize_phrase(str(node.value)) + '"'
    elif node.kind == "FIELDTERM":
        value = node.value if isinstance(node.value, Mapping) else {}
        field = str(value.get("field", "")).lower()
        term = str(value.get("term", ""))
        if bool(value.get("is_phrase", False)):
            inner = '"' + normalize_phrase(term) + '"'
        else:
            inner = normalize_term(term)
        body = field + ":" + inner
    elif node.kind == "NOT":
        body = "NOT " + ast_to_canonical(node.children[0], _PRECEDENCE["NOT"])
    else:
        parts = _flatten(node, node.kind)
        body = (" " + node.kind + " ").join(
            ast_to_canonical(part, precedence) for part in parts)
    if precedence < parent_precedence:
        return "(" + body + ")"
    return body


def canonicalize_query(query: str) -> str:
    """解析并规范化检索式；对规范串再次调用应满足幂等。"""
    return ast_to_canonical(parse_boolean_query(query))


def _collect_terms(node: BoolNode, out: list[str]) -> None:
    if node.kind == "TERM":
        out.append(normalize_term(str(node.value)))
    elif node.kind == "PHRASE":
        out.append(normalize_phrase(str(node.value)))
    elif node.kind == "FIELDTERM":
        value = node.value if isinstance(node.value, Mapping) else {}
        term = str(value.get("term", ""))
        if bool(value.get("is_phrase", False)):
            out.append(normalize_phrase(term))
        else:
            out.append(normalize_term(term))
    for child in node.children:
        _collect_terms(child, out)


def extract_terms(source: Any) -> list[str]:
    """提取检索式（字符串）或 AST 中出现的全部规范化词项（含短语文本）。"""
    node = parse_boolean_query(source) if isinstance(source, str) else source
    out: list[str] = []
    _collect_terms(node, out)
    return out


def collect_operators(source: Any) -> list[str]:
    """收集检索式（字符串）或 AST 中出现的布尔运算符种类（排序去重）。"""
    node = parse_boolean_query(source) if isinstance(source, str) else source
    found: set[str] = set()

    def walk(current: BoolNode) -> None:
        if current.kind in BOOLEAN_OPERATORS:
            found.add(current.kind)
        for child in current.children:
            walk(child)

    walk(node)
    return sorted(found)


def collect_fields(source: Any) -> list[str]:
    """收集检索式（字符串）或 AST 中出现的字段限定名（排序去重）。"""
    node = parse_boolean_query(source) if isinstance(source, str) else source
    found: set[str] = set()

    def walk(current: BoolNode) -> None:
        if current.kind == "FIELDTERM" and isinstance(current.value, Mapping):
            found.add(str(current.value.get("field", "")).lower())
        for child in current.children:
            walk(child)

    walk(node)
    return sorted(found)


def build_query_from_keywords(keywords: Sequence[str], operator: str = "AND",
                              field_scope: str = "") -> str:
    """从关键词列表构造布尔检索式。

    多词关键词视为短语（加引号），单词关键词为裸词；给定字段范围时统一加
    ``field:`` 前缀；operator 仅接受 AND/OR（否则回退 AND）。
    """
    chosen = operator.upper() if str(operator).upper() in ("AND", "OR") else "AND"
    scope = normalize_term(field_scope)
    parts: list[str] = []
    for raw in keywords:
        term = normalize_whitespace(str(raw))
        if not term:
            continue
        if " " in term:
            body = '"' + normalize_phrase(term) + '"'
        else:
            body = normalize_term(term)
        if scope and scope != "all":
            body = scope + ":" + body
        parts.append(body)
    return (" " + chosen + " ").join(parts)


def query_fingerprint(query: str) -> str:
    """检索式稳定指纹：规范化串的 SHA-256 前 16 位十六进制。"""
    digest = hashlib.sha256(canonicalize_query(query).encode("utf-8")).hexdigest()
    return digest[:16]


def dedupe_queries(queries: Sequence[str]) -> dict[str, Any]:
    """按规范化指纹对检索式去重，保留首次出现顺序并记录被移除项。"""
    seen: dict[str, str] = {}
    unique: list[str] = []
    removed: list[dict[str, str]] = []
    for query in queries:
        fingerprint = query_fingerprint(query)
        if fingerprint in seen:
            removed.append({"query": query,
                            "duplicate_of": seen[fingerprint],
                            "fingerprint": fingerprint})
        else:
            seen[fingerprint] = query
            unique.append(query)
    return {"unique": unique,
            "fingerprints": list(seen.keys()),
            "removed": removed,
            "removed_count": len(removed),
            "input_count": len(queries),
            "unique_count": len(unique)}


def jaccard(left: Sequence[Any], right: Sequence[Any]) -> float:
    """两个序列的 Jaccard 相似度（按元素集合，空并集返回 0.0）。"""
    set_left = set(left)
    set_right = set(right)
    union = set_left | set_right
    if not union:
        return 0.0
    return len(set_left & set_right) / len(union)


def token_jaccard(query_a: str, query_b: str) -> float:
    """两条检索式词项集合的 Jaccard 相似度，用于衡量查询冗余。"""
    return jaccard(extract_terms(query_a), extract_terms(query_b))


def levenshtein(left: str, right: str) -> int:
    """经典动态规划编辑距离，纯标准库实现（用于检索式字面相似度复算）。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        current = [i]
        for j, char_b in enumerate(b, 1):
            cost = 0 if char_a == char_b else 1
            current.append(min(previous[j] + 1,
                               current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[len(b)]


# ---------------------------------------------------------------------------
# 6. 数据库标识校验
# ---------------------------------------------------------------------------


def normalize_database(raw: str) -> str:
    """把数据库别名/大小写/全角变体收敛为规范名；未知标识返回空串。"""
    key = normalize_whitespace(fold_unicode(raw).lower())
    return DATABASE_ALIASES.get(key, "")


def validate_database(raw: str) -> bool:
    """数据库标识是否可收敛到允许清单内的规范名。"""
    return bool(normalize_database(raw))


def require_database(raw: str) -> str:
    """返回规范数据库名；无法识别时抛 DatabaseIdentifierError。"""
    canonical = normalize_database(raw)
    if not canonical:
        raise DatabaseIdentifierError(
            f"数据库标识 {raw!r} 不在允许清单内；允许值：{list(CANONICAL_DATABASES)}")
    return canonical


# ---------------------------------------------------------------------------
# 7. 时间窗解析
# ---------------------------------------------------------------------------


def parse_reference_date(raw: Any) -> date:
    """解析参考日期（YYYY-MM-DD 或 YYYY/MM/DD）；空值回退到当天。"""
    text = normalize_whitespace(str(raw)) if raw is not None else ""
    if not text:
        return date.today()
    match = ISO_DATE_RE.match(text) or SLASH_DATE_RE.match(text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)),
                        int(match.group(3)))
        except ValueError as exc:
            raise TimeWindowError(f"非法参考日期 {text!r}") from exc
    raise TimeWindowError(f"参考日期格式无法识别 {text!r}（应为 YYYY-MM-DD）")


def _validate_window(sy: int, sm: int, ey: int, em: int,
                     raw: str, granularity: str) -> WindowSpec:
    """校验年月取值与起止顺序，并计算闭区间覆盖月数。"""
    for year in (sy, ey):
        if not (MIN_VALID_YEAR <= year <= MAX_VALID_YEAR):
            raise TimeWindowError(f"年份 {year} 超出合理范围 {raw!r}")
    for month in (sm, em):
        if not (1 <= month <= 12):
            raise TimeWindowError(f"月份 {month} 非法 {raw!r}")
    if (sy, sm) > (ey, em):
        raise TimeWindowError(f"时间窗起始晚于结束 {raw!r}")
    span = (ey - sy) * 12 + (em - sm) + 1
    return WindowSpec(start_year=sy, start_month=sm, end_year=ey,
                      end_month=em, raw=raw, granularity=granularity,
                      span_months=span)


def parse_time_window(raw: Any, reference: date | None = None) -> WindowSpec:
    """把时间窗字符串解析为 WindowSpec。

    支持：整年区间 ``2020-2026`` / ``2020~2026``、单年 ``2024``、
    月区间 ``2022/01-2026/06``、相对窗口 ``last 5 years``（相对参考年）。
    """
    text = normalize_whitespace(str(raw)) if raw is not None else ""
    if not text:
        raise TimeWindowError("时间窗为空")
    ref = reference or date.today()
    month_match = MONTH_RANGE_RE.match(text)
    if month_match:
        return _validate_window(
            int(month_match.group(1)), int(month_match.group(2)),
            int(month_match.group(3)), int(month_match.group(4)),
            text, "month")
    year_match = YEAR_RANGE_RE.match(text)
    if year_match:
        return _validate_window(
            int(year_match.group(1)), 1, int(year_match.group(2)), 12,
            text, "year")
    single_match = SINGLE_YEAR_RE.match(text)
    if single_match:
        year = int(single_match.group(1))
        return _validate_window(year, 1, year, 12, text, "year")
    relative_match = RELATIVE_WINDOW_RE.match(text)
    if relative_match:
        years = int(relative_match.group(1))
        if years < 1:
            raise TimeWindowError(f"相对窗口年数必须为正 {text!r}")
        return _validate_window(ref.year - years + 1, 1, ref.year, 12,
                                text, "relative")
    raise TimeWindowError(f"时间窗格式无法识别 {text!r}")


def window_span_years(window: WindowSpec) -> float:
    """闭区间覆盖月数换算为年（用于时间覆盖度指标）。"""
    return window.span_months / 12.0


# ---------------------------------------------------------------------------
# 8. 命中量统计、数值内核与多库结果合并
# ---------------------------------------------------------------------------


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（等价于 numpy 默认 type-7 分位数）。

    空序列返回 0.0；p<=0 / p>=1 分别返回最小 / 最大值。
    """
    if not values:
        return 0.0
    data = sorted(float(v) for v in values)
    if len(data) == 1:
        return data[0]
    if p <= 0.0:
        return data[0]
    if p >= 1.0:
        return data[-1]
    rank = p * (len(data) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return data[int(rank)]
    fraction = rank - lower
    return data[lower] + (data[upper] - data[lower]) * fraction


def log_heat(value: float, base: float = 10.0) -> float:
    """对数热度：log(1+value)/log(base)，把跨数量级的命中量压到可比尺度。"""
    if value < 0:
        raise HitCountError("对数热度的输入不能为负")
    if base <= 1.0:
        raise ValueError("对数底必须大于 1")
    return math.log1p(value) / math.log(base)


def parse_hit_count(value: Any) -> int:
    """把命中量解析为非负整数；拒绝布尔值、负数、小数与非数字字符串。"""
    if isinstance(value, bool):
        raise HitCountError("命中量不能是布尔值")
    if isinstance(value, int):
        number = value
    elif isinstance(value, float) and value.is_integer() and value >= 0:
        number = int(value)
    elif isinstance(value, str) and PURE_INT_RE.match(value.strip()):
        number = int(value.strip())
    else:
        raise HitCountError(f"命中量不是非负整数 {value!r}")
    if number < 0:
        raise HitCountError(f"命中量不能为负 {value!r}")
    return number


def summarize_counts(values: Sequence[float]) -> dict[str, Any]:
    """一组数值的描述统计：计数、合计、均值、中位数、极值、四分位数。"""
    data = [float(v) for v in values]
    if not data:
        return {"count": 0, "total": 0.0, "mean": 0.0, "median": 0.0,
                "min": 0.0, "max": 0.0, "p25": 0.0, "p75": 0.0}
    total = sum(data)
    return {"count": len(data), "total": total, "mean": total / len(data),
            "median": percentile(data, 0.5), "min": min(data),
            "max": max(data), "p25": percentile(data, 0.25),
            "p75": percentile(data, 0.75)}


def aggregate_hits(hits: Sequence[HitRecord]) -> dict[str, Any]:
    """对一组命中记录做统计，并按规范库名分组累加命中量。"""
    counts = [h.hit_count for h in hits]
    summary = summarize_counts(counts)
    per_database: dict[str, int] = {}
    for hit in hits:
        per_database[hit.database] = per_database.get(hit.database, 0) + hit.hit_count
    summary["per_database"] = dict(sorted(per_database.items()))
    return summary


def merge_multi_database_results(groups: Sequence[QueryGroup]) -> dict[str, Any]:
    """跨关键词组、跨数据库合并命中量。

    - 组内：同库多条记录累加（真实去重合并）；
    - 跨组：按规范库名累计各库出现过的命中总量；
    - 产出每组合计、每库合计、总命中量、涉及的库数量与组数量。
    """
    per_group: list[dict[str, Any]] = []
    per_database: dict[str, int] = {}
    grand_total = 0
    for group in groups:
        by_database: dict[str, int] = {}
        for hit in group.hits:
            by_database[hit.database] = by_database.get(hit.database, 0) + hit.hit_count
            per_database[hit.database] = per_database.get(hit.database, 0) + hit.hit_count
            grand_total += hit.hit_count
        per_group.append({
            "group_id": group.group_id,
            "total_hits": sum(by_database.values()),
            "database_count": len(by_database),
            "per_database": dict(sorted(by_database.items())),
        })
    return {"per_group": per_group,
            "per_database": dict(sorted(per_database.items())),
            "grand_total": grand_total,
            "database_count": len(per_database),
            "group_count": len(groups)}


# ---------------------------------------------------------------------------
# 9. 查询覆盖度 / 冷热判断的可复算指标
# ---------------------------------------------------------------------------


def compute_coverage_metrics(groups: Sequence[QueryGroup],
                             config: Mapping[str, Any]) -> CoverageMetrics:
    """由检索式与命中记录计算查询覆盖度，全部数值可复算。

    database_coverage_ratio : 用到的规范库数 / 已知库清单大小
    field_coverage_ratio    : 用到的字段数 / 允许字段数
    operator_coverage_ratio : 用到的布尔运算符数 / 3
    term_uniqueness         : 唯一词项数 / 词项出现总次数
    window_coverage_ratio   : 时间窗并集年数 / 参考窗口年数（上限 1）
    overall_score           : 上述五项按 COVERAGE_WEIGHTS 加权求和
    """
    all_terms: list[str] = []
    operators: set[str] = set()
    fields: set[str] = set()
    databases: set[str] = set()
    years: list[int] = []
    for group in groups:
        node = parse_boolean_query(group.canonical_query)
        all_terms.extend(extract_terms(node))
        operators.update(collect_operators(node))
        fields.update(collect_fields(node))
        for hit in group.hits:
            databases.add(hit.database)
        if group.window.span_months > 0:
            years.append(group.window.start_year)
            years.append(group.window.end_year)

    distinct_terms = len(set(all_terms))
    total_terms = len(all_terms)
    database_ratio = (len(databases) / len(CANONICAL_DATABASES)
                      if CANONICAL_DATABASES else 0.0)
    known_fields = fields & FIELD_NAMES
    field_ratio = len(known_fields) / len(FIELD_NAMES) if FIELD_NAMES else 0.0
    operator_ratio = len(operators) / len(BOOLEAN_OPERATORS)
    term_uniqueness = distinct_terms / total_terms if total_terms else 0.0
    window_union = (max(years) - min(years) + 1) if years else 0
    reference_window = int(config.get("reference_window_years",
                                      DEFAULT_REFERENCE_WINDOW_YEARS))
    window_ratio = (min(1.0, window_union / reference_window)
                    if reference_window > 0 else 0.0)
    overall = (COVERAGE_WEIGHTS["database"] * database_ratio
               + COVERAGE_WEIGHTS["field"] * field_ratio
               + COVERAGE_WEIGHTS["operator"] * operator_ratio
               + COVERAGE_WEIGHTS["term"] * term_uniqueness
               + COVERAGE_WEIGHTS["window"] * window_ratio)
    return CoverageMetrics(
        group_count=len(groups),
        distinct_databases=len(databases),
        database_coverage_ratio=round(database_ratio, 6),
        distinct_fields=sorted(known_fields),
        field_coverage_ratio=round(field_ratio, 6),
        operators=sorted(operators),
        operator_coverage_ratio=round(operator_ratio, 6),
        unique_terms=distinct_terms,
        total_terms=total_terms,
        term_uniqueness=round(term_uniqueness, 6),
        window_union_years=window_union,
        window_coverage_ratio=round(window_ratio, 6),
        overall_score=round(overall, 6),
    )


def compute_hot_cold_metrics(groups: Sequence[QueryGroup],
                             config: Mapping[str, Any]) -> HotColdMetrics:
    """由各组命中量计算冷热可复算指标与分位数分级。

    hot/warm/cold 仅是基于输入命中量分布（p75 / p25 阈值）的可复算标签，
    不是研究判定；阈值、分位数、对数热度、命中占比全部随输入复算。
    """
    totals = [group.total_hits for group in groups]
    summary = summarize_counts(totals)
    p25 = summary["p25"]
    p75 = summary["p75"]
    base = float(config.get("log_base", DEFAULT_HEAT_LOG_BASE))
    grand_total = int(summary["total"])
    per_group: list[dict[str, Any]] = []
    band_counts = {band: 0 for band in HEAT_BANDS}
    for group, total in zip(groups, totals):
        if total >= p75:
            band = "hot"
        elif total >= p25:
            band = "warm"
        else:
            band = "cold"
        band_counts[band] += 1
        share = total / grand_total if grand_total else 0.0
        per_group.append({
            "group_id": group.group_id,
            "total_hits": total,
            "log_heat": round(log_heat(total, base), 6),
            "hit_share": round(share, 6),
            "heat_band": band,
        })
    return HotColdMetrics(
        grand_total=grand_total,
        group_count=len(groups),
        mean_hits=round(summary["mean"], 6),
        median_hits=round(summary["median"], 6),
        p25=round(p25, 6),
        p75=round(p75, 6),
        min_hits=int(summary["min"]) if totals else 0,
        max_hits=int(summary["max"]) if totals else 0,
        per_group=per_group,
        band_counts=band_counts,
        thresholds={"p25": round(p25, 6), "p75": round(p75, 6),
                    "log_base": base},
    )


# ---------------------------------------------------------------------------
# 10. 配置、输入装载与 schema 校验
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "min_groups": int(ctx.config_value("min_keyword_groups", DEFAULT_MIN_GROUPS)),
        "max_groups": int(ctx.config_value("max_keyword_groups", DEFAULT_MAX_GROUPS)),
        "hot_quantile": float(ctx.config_value("hot_hit_quantile", DEFAULT_HOT_QUANTILE)),
        "warm_quantile": float(ctx.config_value("warm_hit_quantile", DEFAULT_WARM_QUANTILE)),
        "log_base": float(ctx.config_value("heat_log_base", DEFAULT_HEAT_LOG_BASE)),
        "reference_window_years": int(ctx.config_value(
            "reference_window_years", DEFAULT_REFERENCE_WINDOW_YEARS)),
        "min_hits_for_coverage": int(ctx.config_value(
            "min_hits_for_coverage", DEFAULT_MIN_HITS_FOR_COVERAGE)),
        "min_query_terms": int(ctx.config_value(
            "min_query_terms", DEFAULT_MIN_QUERY_TERMS)),
    }


def _coerce_keywords(raw: Any, where: str) -> list[str]:
    """把关键词字段（数组或逗号分隔字符串）统一为字符串列表。"""
    if isinstance(raw, str):
        return [part.strip() for part in raw.split(",") if part.strip()]
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    raise SearchSchemaError(f"{where}.keywords 必须是字符串或数组")


def _coerce_hits(item: Mapping[str, Any], where: str) -> list[HitRecord]:
    """把命中量字段解析为 HitRecord 列表，兼容多库数组与单库单值两种录入。"""
    raw_hits = item.get("hits")
    records: list[HitRecord] = []
    if isinstance(raw_hits, list):
        for index, entry in enumerate(raw_hits):
            if not isinstance(entry, Mapping):
                raise SearchSchemaError(f"{where}.hits[{index}] 不是对象")
            database = require_database(str(entry.get("database", "")))
            hit_count = parse_hit_count(entry.get("hit_count", 0))
            records.append(HitRecord(
                database=database, hit_count=hit_count,
                retrieved_at=str(entry.get("retrieved_at", "")),
                note=str(entry.get("note", "")),
            ))
        return records
    if "hit_count" in item:
        database = require_database(str(item.get("database", "")))
        hit_count = parse_hit_count(item.get("hit_count"))
        records.append(HitRecord(
            database=database, hit_count=hit_count,
            retrieved_at=str(item.get("retrieved_at", "")),
            note="",
        ))
    return records


def load_search_dataset(ctx: Any, config: Mapping[str, Any]) -> SearchDataset:
    """装载并结构化输入材料：关键词组、检索式、时间窗、各库命中量。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise SearchSchemaError("002_input.json 顶层必须是对象")
    raw_groups = payload.get("keyword_groups")
    if not isinstance(raw_groups, list):
        raise SearchSchemaError("002_input.json 缺 keyword_groups 数组")
    reference = parse_reference_date(payload.get("reference_date", ""))
    groups: list[QueryGroup] = []
    for index, item in enumerate(raw_groups):
        where = f"keyword_groups[{index}]"
        if not isinstance(item, Mapping):
            raise SearchSchemaError(f"{where} 不是对象")
        query = str(item.get("query", "")).strip()
        canonical = canonicalize_query(query) if query else ""
        fingerprint = query_fingerprint(query) if query else ""
        window_raw = str(item.get("time_window", ""))
        window = parse_time_window(window_raw, reference)
        groups.append(QueryGroup(
            group_id=str(item.get("group_id", "")).strip(),
            keywords=_coerce_keywords(item.get("keywords", []), where),
            query=query,
            canonical_query=canonical,
            fingerprint=fingerprint,
            field_scope=str(item.get("field_scope", "")),
            operator=str(item.get("operator", "AND")),
            time_window_raw=window_raw,
            window=window,
            hits=_coerce_hits(item, where),
            note=str(item.get("note", "")),
        ))
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return SearchDataset(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        reference_date=reference.isoformat(),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        data_origin=origin,
        groups=groups,
        config=dict(config),
    )


def validate_dataset(dataset: SearchDataset,
                     config: Mapping[str, Any]) -> list[dict[str, str]]:
    """把 002 验收标准转成逐条 schema 校验，返回问题清单（error 级会阻塞）。"""
    issues: list[dict[str, str]] = []
    min_groups = int(config.get("min_groups", DEFAULT_MIN_GROUPS))
    max_groups = int(config.get("max_groups", DEFAULT_MAX_GROUPS))
    min_hits = int(config.get("min_hits_for_coverage",
                              DEFAULT_MIN_HITS_FOR_COVERAGE))
    min_terms = int(config.get("min_query_terms", DEFAULT_MIN_QUERY_TERMS))
    count = len(dataset.groups)
    if not (min_groups <= count <= max_groups):
        issues.append({"level": "error", "path": "keyword_groups",
                       "message": f"关键词组数 {count} 不在 {min_groups}-{max_groups}"})
    seen_ids: set[str] = set()
    for index, group in enumerate(dataset.groups):
        where = f"keyword_groups[{index}]"
        if not group.group_id:
            issues.append({"level": "error", "path": where + ".group_id",
                           "message": "缺 group_id"})
        elif group.group_id in seen_ids:
            issues.append({"level": "error", "path": where + ".group_id",
                           "message": f"group_id 重复 {group.group_id}"})
        seen_ids.add(group.group_id)
        if not group.query or not group.canonical_query:
            issues.append({"level": "error", "path": where + ".query",
                           "message": "检索式为空"})
        else:
            try:
                node = parse_boolean_query(group.query)
                if len(extract_terms(node)) < min_terms:
                    issues.append({"level": "error", "path": where + ".query",
                                   "message": "检索式不含有效词项"})
            except QuerySyntaxError as exc:
                issues.append({"level": "error", "path": where + ".query",
                               "message": f"检索式无法解析：{exc}"})
        if group.window.span_months <= 0:
            issues.append({"level": "error", "path": where + ".time_window",
                           "message": "时间窗无效或覆盖月数非正"})
        if len(group.hits) < min_hits:
            issues.append({"level": "error", "path": where + ".hits",
                           "message": f"命中量记录少于 {min_hits} 条"})
        for hit in group.hits:
            if hit.hit_count < 0:
                issues.append({"level": "error", "path": where + ".hits",
                               "message": "命中量为负"})
            if not validate_database(hit.database):
                issues.append({"level": "error", "path": where + ".hits",
                               "message": f"数据库标识非法 {hit.database!r}"})
    return issues


# ---------------------------------------------------------------------------
# 11. 产物渲染（主报告 + 结构化 JSON + CSV/JSONL + 核验/自测记录）
# ---------------------------------------------------------------------------


def render_hit_rows(dataset: SearchDataset) -> list[dict[str, Any]]:
    """把每条命中量记录渲染为一行明细（CSV / JSONL 共用）。"""
    rows: list[dict[str, Any]] = []
    for group in dataset.groups:
        for hit in group.hits:
            rows.append({
                "group_id": group.group_id,
                "database": hit.database,
                "hit_count": hit.hit_count,
                "retrieved_at": hit.retrieved_at,
                "time_window": group.time_window_raw,
                "canonical_query": group.canonical_query,
                "note": hit.note,
            })
    return rows


def render_query_rows(dataset: SearchDataset,
                      merge: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把每个关键词组渲染为一行检索式清单（含解析与统计结果）。"""
    totals = {row["group_id"]: row["total_hits"]
              for row in merge.get("per_group", [])}
    rows: list[dict[str, Any]] = []
    for group in dataset.groups:
        rows.append({
            "group_id": group.group_id,
            "keywords": ", ".join(group.keywords),
            "query": group.query,
            "canonical_query": group.canonical_query,
            "fingerprint": group.fingerprint,
            "field_scope": group.field_scope,
            "operator": group.operator,
            "time_window": group.time_window_raw,
            "start_year": group.window.start_year,
            "end_year": group.window.end_year,
            "span_months": group.window.span_months,
            "database_count": len(group.databases),
            "total_hits": totals.get(group.group_id, group.total_hits),
        })
    return rows


def render_markdown(dataset: SearchDataset, coverage: CoverageMetrics,
                    hotcold: HotColdMetrics, merge: Mapping[str, Any],
                    dedupe: Mapping[str, Any],
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染主产物 002_search_log.md：只呈现真实字段与可复算指标。"""
    min_groups = int(config.get("min_groups", DEFAULT_MIN_GROUPS))
    max_groups = int(config.get("max_groups", DEFAULT_MAX_GROUPS))
    lines: list[str] = []
    lines.append("# 002 关键词初步检索记录")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 判定参考日期：{dataset.reference_date}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 合成自检材料：{'是' if dataset.synthetic else '否'}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 关键词组数：{len(dataset.groups)}（要求 "
                 f"{min_groups}-{max_groups}）")
    lines.append(f"- 已知数据库清单大小：{len(CANONICAL_DATABASES)}")
    lines.append("")
    lines.append("> 本文件由程序渲染。关键词、检索式、时间窗、命中量均来自输入材料；"
                 "程序只做解析、规范化、复算与登记，不代为执行检索、不臆造命中数。")
    lines.append("> 冷热分级为基于输入命中量分位数的可复算标签，需人工判读。")
    lines.append("")

    lines.append("## 1. 关键词组与检索式清单")
    lines.append("")
    for group in dataset.groups:
        lines.append(f"### {group.group_id}")
        lines.append("")
        lines.append(f"**关键词**：{', '.join(group.keywords) if group.keywords else '（未提供）'}")
        lines.append("")
        lines.append(f"**原始检索式**：`{group.query}`")
        lines.append("")
        lines.append(f"**规范化检索式**：`{group.canonical_query}`")
        lines.append("")
        lines.append(f"**检索式指纹**：`{group.fingerprint}`  "
                     f"**字段范围**：{group.field_scope or '（未提供）'}  "
                     f"**主运算符**：{group.operator}")
        lines.append("")
        lines.append(f"**时间窗**：{group.time_window_raw} → "
                     f"{group.window.start_label} ~ {group.window.end_label} "
                     f"（{group.window.granularity}，覆盖 {group.window.span_months} 个月）")
        lines.append("")
        operators = collect_operators(group.canonical_query)
        fields = collect_fields(group.canonical_query)
        terms = extract_terms(group.canonical_query)
        lines.append(f"**解析结果**：运算符 {operators or '（无）'}；"
                     f"字段 {fields or '（无）'}；词项 {terms}")
        lines.append("")
        lines.append("**各数据库命中量**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["数据库（规范名）", "命中量", "录入日期", "备注"],
            [[h.database, h.hit_count, h.retrieved_at or "（未提供）",
              h.note or "（无）"] for h in group.hits],
        ))
        lines.append(f"**本组合计命中量**：{group.total_hits}；"
                     f"涉及数据库 {len(group.databases)} 个："
                     f"{', '.join(group.databases) if group.databases else '（无）'}")
        lines.append("")

    lines.append("## 2. 检索式规范化与去重")
    lines.append("")
    lines.append(f"- 输入检索式 {dedupe.get('input_count', 0)} 条，"
                 f"规范化后唯一 {dedupe.get('unique_count', 0)} 条，"
                 f"移除重复 {dedupe.get('removed_count', 0)} 条。")
    lines.append("")
    lines.append(io.markdown_table(
        ["规范化检索式", "指纹"],
        [[q, query_fingerprint(q)] for q in dedupe.get("unique", [])],
    ))
    if dedupe.get("removed"):
        lines.append("被判定为重复的检索式：")
        lines.append("")
        lines.append(io.markdown_table(
            ["检索式", "重复于", "指纹"],
            [[r["query"], r["duplicate_of"], r["fingerprint"]]
             for r in dedupe["removed"]],
        ))

    lines.append("## 3. 多库命中量合并")
    lines.append("")
    lines.append(io.markdown_table(
        ["关键词组", "涉及库数", "合计命中量", "各库明细"],
        [[row["group_id"], row["database_count"], row["total_hits"],
          json.dumps(row["per_database"], ensure_ascii=False, sort_keys=True)]
         for row in merge.get("per_group", [])],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["数据库（规范名）", "跨组合计命中量"],
        [[db, count] for db, count in merge.get("per_database", {}).items()],
    ))
    lines.append("")
    lines.append(f"**总命中量（全部组合计）**：{merge.get('grand_total', 0)}；"
                 f"涉及数据库 {merge.get('database_count', 0)} 个，"
                 f"关键词组 {merge.get('group_count', 0)} 组。")
    lines.append("")

    lines.append("## 4. 查询覆盖度可复算指标")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "取值", "口径"],
        [["group_count", coverage.group_count, "关键词组数"],
         ["distinct_databases", coverage.distinct_databases, "用到的规范库数"],
         ["database_coverage_ratio", coverage.database_coverage_ratio,
          "规范库数 / 已知库清单大小"],
         ["distinct_fields", ", ".join(coverage.distinct_fields) or "（无）",
          "检索式中出现的字段限定"],
         ["field_coverage_ratio", coverage.field_coverage_ratio,
          "字段数 / 允许字段数"],
         ["operators", ", ".join(coverage.operators) or "（无）",
          "检索式中出现的布尔运算符"],
         ["operator_coverage_ratio", coverage.operator_coverage_ratio,
          "运算符数 / 3"],
         ["unique_terms", coverage.unique_terms, "唯一词项数"],
         ["total_terms", coverage.total_terms, "词项出现总次数"],
         ["term_uniqueness", coverage.term_uniqueness,
          "唯一词项数 / 词项总次数"],
         ["window_union_years", coverage.window_union_years,
          "时间窗并集覆盖年数"],
         ["window_coverage_ratio", coverage.window_coverage_ratio,
          "并集年数 / 参考窗口年数（上限 1）"],
         ["overall_score", coverage.overall_score,
          "五项按固定权重加权"]],
    ))
    lines.append("")

    lines.append("## 5. 冷热判断可复算指标")
    lines.append("")
    lines.append(io.markdown_table(
        ["统计量", "取值"],
        [["grand_total", hotcold.grand_total],
         ["group_count", hotcold.group_count],
         ["mean_hits", hotcold.mean_hits],
         ["median_hits", hotcold.median_hits],
         ["p25", hotcold.p25],
         ["p75", hotcold.p75],
         ["min_hits", hotcold.min_hits],
         ["max_hits", hotcold.max_hits],
         ["band_counts", json.dumps(hotcold.band_counts, ensure_ascii=False, sort_keys=True)]],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["关键词组", "合计命中量", "对数热度", "命中占比", "分级标签"],
        [[row["group_id"], row["total_hits"], row["log_heat"],
          row["hit_share"], row["heat_band"]]
         for row in hotcold.per_group],
    ))
    lines.append("")
    lines.append("> 分级阈值来自输入命中量的 p25 / p75 分位数；对数热度以 "
                 f"{hotcold.thresholds.get('log_base', DEFAULT_HEAT_LOG_BASE)} 为底。"
                 "这些是随输入复算的指标，需人工判读冷热。")
    lines.append("")

    lines.append("## 6. 验收标准程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")

    lines.append("## 7. 口径说明")
    lines.append("")
    lines.append("- 命中量全部来自输入材料中的录入值，程序仅做解析、跨库合并与统计复算，"
                 "不联网查询、不生成任何替代数值。")
    lines.append("- 检索式规范化遵循固定规则：词项小写、运算符大写、字段前缀小写、"
                 "按优先级补括号、同运算符链展平；规范串可重复解析且幂等。")
    lines.append("- 数据库标识经别名映射收敛为规范名后再合并，避免同一库的不同写法被重复计数。")
    lines.append("- 冷热分级、覆盖度、分位数、对数热度均为可复算指标，需人工判读，"
                 "程序不代为给出方向取舍。")
    lines.append(f"- 自检模式使用明确标注 {SELFTEST_NOTICE} 的合成材料，"
                 "其产物不作为科研证据。")
    lines.append("")
    return "\n".join(lines)


def render_verification_payload(dataset: SearchDataset,
                                issues: Sequence[Mapping[str, str]],
                                dedupe: Mapping[str, Any]) -> dict[str, Any]:
    """组装 002_verification.json：schema 问题、指纹、时间窗、库映射明细。"""
    return {
        "schema_issues": [dict(issue) for issue in issues],
        "query_fingerprints": [
            {"group_id": g.group_id, "fingerprint": g.fingerprint,
             "canonical_query": g.canonical_query}
            for g in dataset.groups
        ],
        "time_windows": [
            {"group_id": g.group_id, "raw": g.time_window_raw,
             "window": g.window.to_dict()}
            for g in dataset.groups
        ],
        "database_normalization": [
            {"group_id": g.group_id, "databases": g.databases}
            for g in dataset.groups
        ],
        "canonical_databases": list(CANONICAL_DATABASES),
        "dedupe": dict(dedupe),
        "statement": "命中量来自输入录入值；检索式仅做语法解析与规范化，"
                     "不代表已在数据库执行；分级为可复算指标，需人工判读。",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """组装 002_self_test.json：内嵌确定性自测的逐条结果。"""
    return {"total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
            "cases": [dict(c) for c in cases]}


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（不依赖外部文件或网络）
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


def _selftest_groups() -> list[QueryGroup]:
    """构造两组最小可复算数据，供指标函数的确定性用例使用。"""
    ref = date(2026, 1, 15)
    window_a = parse_time_window("2020-2021", ref)
    window_b = parse_time_window("2021-2022", ref)
    group_a = QueryGroup(
        group_id="T1", keywords=["a", "graph neural"],
        query='a AND "graph neural"',
        canonical_query='a AND "graph neural"',
        field_scope="all", operator="AND", time_window_raw="2020-2021",
        window=window_a,
        hits=[HitRecord("OpenAlex", 10, "", ""),
              HitRecord("arXiv", 20, "", "")],
    )
    group_b = QueryGroup(
        group_id="T2", keywords=["c", "d"], query="c OR d",
        canonical_query="c OR d", field_scope="all", operator="OR",
        time_window_raw="2021-2022", window=window_b,
        hits=[HitRecord("PubMed", 30, "", "")],
    )
    return [group_a, group_b]


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 2))
    cases.append(_case("artifact_md_name", ARTIFACT_MD, "002_search_log.md"))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))

    # --- 文本规范化 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("normalize_term_case", normalize_term("  Graph-Neural "),
                       "graph-neural"))
    cases.append(_case("normalize_phrase_spaces", normalize_phrase("Graph  Neural"),
                       "graph neural"))
    cases.append(_case("slugify_term", slugify_term("Graph Neural!"),
                       "graph_neural"))

    # --- 词法分析 ---
    cases.append(_case("tokenize_and", [t.kind for t in tokenize_query("a AND b")],
                       ["TERM", "AND", "TERM"]))
    cases.append(_case("tokenize_mixed_ops",
                       [t.kind for t in tokenize_query("a OR b NOT c")],
                       ["TERM", "OR", "TERM", "NOT", "TERM"]))
    cases.append(_case("tokenize_phrase",
                       [t.kind for t in tokenize_query('"graph neural" AND agent')],
                       ["PHRASE", "AND", "TERM"]))
    cases.append(_case("tokenize_field_phrase",
                       [t.kind for t in tokenize_query('title:"graph neural"')],
                       ["FIELDTERM"]))
    field_token = tokenize_query('Abstract:verification')[0]
    cases.append(_case("tokenize_field_value", field_token.value["field"],
                       "abstract"))
    cases.append(_case("tokenize_field_is_phrase",
                       tokenize_query('title:"x y"')[0].value["is_phrase"], True))
    cases.append(_case("tokenize_parens",
                       [t.kind for t in tokenize_query("(a OR b) AND c")],
                       ["LPAREN", "TERM", "OR", "TERM", "RPAREN", "AND", "TERM"]))
    cases.append(_case("tokenize_unclosed_quote",
                       _expect_raises(lambda: tokenize_query('"abc'),
                                      QuerySyntaxError), True))
    cases.append(_case("tokenize_stray_colon",
                       _expect_raises(lambda: tokenize_query("a : b"),
                                      QuerySyntaxError), True))

    # --- 语法分析与优先级 ---
    cases.append(_case("parse_and_root", parse_boolean_query("a AND b").kind, "AND"))
    cases.append(_case("parse_or_vs_and_precedence",
                       parse_boolean_query("a OR b AND c").children[1].kind, "AND"))
    cases.append(_case("parse_parens_precedence",
                       parse_boolean_query("(a OR b) AND c").kind, "AND"))
    cases.append(_case("parse_parens_left_child",
                       parse_boolean_query("(a OR b) AND c").children[0].kind, "OR"))
    cases.append(_case("parse_not_root", parse_boolean_query("NOT a").kind, "NOT"))
    cases.append(_case("parse_not_precedence",
                       parse_boolean_query("a AND NOT b").children[1].kind, "NOT"))
    cases.append(_case("parse_implicit_and",
                       parse_boolean_query('"a" "b"').kind, "AND"))
    cases.append(_case("parse_empty_raises",
                       _expect_raises(lambda: parse_boolean_query(""),
                                      QuerySyntaxError), True))
    cases.append(_case("parse_unbalanced_paren_raises",
                       _expect_raises(lambda: parse_boolean_query("(a OR b"),
                                      QuerySyntaxError), True))
    cases.append(_case("parse_trailing_operator_raises",
                       _expect_raises(lambda: parse_boolean_query("a AND"),
                                      QuerySyntaxError), True))

    # --- 规范化与幂等 ---
    cases.append(_case("canonical_simple", canonicalize_query("a AND b"), "a AND b"))
    cases.append(_case("canonical_case_fold", canonicalize_query("A and B"),
                       "a AND b"))
    cases.append(_case("canonical_phrase", canonicalize_query('"Graph Neural"'),
                       '"graph neural"'))
    cases.append(_case("canonical_field", canonicalize_query('TITLE:"Graph Neural"'),
                       'title:"graph neural"'))
    cases.append(_case("canonical_field_word", canonicalize_query("ABSTRACT:Verification"),
                       "abstract:verification"))
    cases.append(_case("canonical_parens", canonicalize_query("(a OR b) AND c"),
                       "(a OR b) AND c"))
    cases.append(_case("canonical_not_parens", canonicalize_query("NOT (a OR b)"),
                       "NOT (a OR b)"))
    cases.append(_case("canonical_implicit", canonicalize_query('"a" "b"'),
                       '"a" AND "b"'))
    idempotent_inputs = [
        '(title:x OR abstract:y) AND NOT survey',
        '"systematic review" OR "evidence synthesis"',
        'NOT (a OR b) AND c',
        'title:"large language model" AND abstract:"fact checking" NOT (survey OR review)',
    ]
    for index, sample in enumerate(idempotent_inputs):
        once = canonicalize_query(sample)
        twice = canonicalize_query(once)
        cases.append(_case(f"canonical_idempotent_{index + 1}", twice, once))

    # --- 词项/运算符/字段提取 ---
    terms = set(extract_terms('a AND "b c" AND title:d'))
    cases.append(_case("extract_terms_set", sorted(terms), ["a", "b c", "d"]))
    cases.append(_case("collect_operators",
                       collect_operators("a AND (b OR NOT c)"),
                       ["AND", "NOT", "OR"]))
    cases.append(_case("collect_fields",
                       collect_fields('title:x AND abstract:"y z"'),
                       ["abstract", "title"]))

    # --- 构造、指纹、去重、相似度 ---
    cases.append(_case("build_query_and",
                       build_query_from_keywords(["a", "graph neural"], "AND"),
                       'a AND "graph neural"'))
    cases.append(_case("build_query_or_field",
                       build_query_from_keywords(["graph neural", "agent"],
                                                "OR", "title"),
                       'title:"graph neural" OR title:agent'))
    cases.append(_case("build_query_empty",
                       build_query_from_keywords([], "AND"), ""))
    cases.append(_case("fingerprint_stable",
                       query_fingerprint("A AND B") == query_fingerprint("a and b"),
                       True))
    cases.append(_case("fingerprint_differs",
                       query_fingerprint("a AND b") != query_fingerprint("a OR b"),
                       True))
    dedup = dedupe_queries(["a AND b", "A and B", "a OR c"])
    cases.append(_case("dedupe_unique_count", dedup["unique_count"], 2))
    cases.append(_case("dedupe_removed_count", dedup["removed_count"], 1))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a AND b", "b AND a"), 1.0, tolerance=1e-9))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a AND b", "c AND d"), 0.0, tolerance=1e-9))
    cases.append(_case("token_jaccard_partial",
                       token_jaccard("a AND b", "b AND c"), 1.0 / 3.0,
                       tolerance=1e-9))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))

    # --- 数据库标识校验 ---
    cases.append(_case("normalize_db_s2", normalize_database("s2"),
                       "Semantic Scholar"))
    cases.append(_case("normalize_db_wos", normalize_database("WOS"),
                       "Web of Science"))
    cases.append(_case("normalize_db_cnki", normalize_database("中国知网"), "CNKI"))
    cases.append(_case("normalize_db_canonical", normalize_database("Semantic Scholar"),
                       "Semantic Scholar"))
    cases.append(_case("normalize_db_fullwidth", normalize_database("ＷＯＳ"),
                       "Web of Science"))
    cases.append(_case("validate_db_good", validate_database("arxiv"), True))
    cases.append(_case("validate_db_bad", validate_database("unknown_db_xyz"), False))
    cases.append(_case("normalize_db_unknown", normalize_database("unknown_db_xyz"), ""))
    cases.append(_case("require_db_raises",
                       _expect_raises(lambda: require_database("???"),
                                      DatabaseIdentifierError), True))

    # --- 参考日期与时间窗 ---
    cases.append(_case("reference_date_iso",
                       parse_reference_date("2026-01-15").isoformat(), "2026-01-15"))
    ref = date(2026, 1, 15)
    cases.append(_case("window_year_range_span",
                       parse_time_window("2020-2026", ref).span_months, 84))
    cases.append(_case("window_year_range_2",
                       parse_time_window("2018-2025", ref).span_months, 96))
    cases.append(_case("window_month_range",
                       parse_time_window("2022/01-2026/06", ref).span_months, 54))
    cases.append(_case("window_single_year",
                       parse_time_window("2024", ref).span_months, 12))
    cases.append(_case("window_relative",
                       parse_time_window("last 5 years", ref).span_months, 60))
    cases.append(_case("window_bounds",
                       (parse_time_window("2020-2026", ref).start_year,
                        parse_time_window("2020-2026", ref).end_year),
                       (2020, 2026)))
    cases.append(_case("window_start_label",
                       parse_time_window("2022/01-2026/06", ref).start_label,
                       "2022-01"))
    cases.append(_case("window_span_years",
                       window_span_years(parse_time_window("2020-2026", ref)),
                       7.0, tolerance=1e-9))
    cases.append(_case("window_bad_order_raises",
                       _expect_raises(lambda: parse_time_window("2026-2020", ref),
                                      TimeWindowError), True))
    cases.append(_case("window_bad_text_raises",
                       _expect_raises(lambda: parse_time_window("sometime", ref),
                                      TimeWindowError), True))

    # --- 命中量解析、数值内核 ---
    cases.append(_case("hit_count_int", parse_hit_count(42), 42))
    cases.append(_case("hit_count_str", parse_hit_count("100"), 100))
    cases.append(_case("hit_count_negative_raises",
                       _expect_raises(lambda: parse_hit_count(-1),
                                      HitCountError), True))
    cases.append(_case("hit_count_bool_raises",
                       _expect_raises(lambda: parse_hit_count(True),
                                      HitCountError), True))
    cases.append(_case("hit_count_float_raises",
                       _expect_raises(lambda: parse_hit_count("12.5"),
                                      HitCountError), True))
    cases.append(_case("percentile_median_even", percentile([1, 2, 3, 4], 0.5),
                       2.5, tolerance=1e-9))
    cases.append(_case("percentile_quartile", percentile([1, 2, 3, 4, 5], 0.25),
                       2.0, tolerance=1e-9))
    cases.append(_case("percentile_single", percentile([7], 0.5), 7.0,
                       tolerance=1e-9))
    cases.append(_case("percentile_empty", percentile([], 0.5), 0.0,
                       tolerance=1e-9))
    cases.append(_case("percentile_p75", percentile([10, 20, 30], 0.75), 25.0,
                       tolerance=1e-9))
    cases.append(_case("log_heat_9", log_heat(9), 1.0, tolerance=1e-9))
    cases.append(_case("log_heat_0", log_heat(0), 0.0, tolerance=1e-9))
    cases.append(_case("log_heat_99", log_heat(99), 2.0, tolerance=1e-9))

    # --- 统计、合并、覆盖度、冷热指标（使用内联最小数据） ---
    sample_hits = [HitRecord("OpenAlex", 10, "", ""),
                   HitRecord("arXiv", 20, "", ""),
                   HitRecord("PubMed", 30, "", "")]
    aggregate = aggregate_hits(sample_hits)
    cases.append(_case("aggregate_total", aggregate["total"], 60.0, tolerance=1e-9))
    cases.append(_case("aggregate_mean", aggregate["mean"], 20.0, tolerance=1e-9))
    cases.append(_case("aggregate_median", aggregate["median"], 20.0, tolerance=1e-9))
    cases.append(_case("aggregate_per_db", aggregate["per_database"],
                       {"arXiv": 20, "OpenAlex": 10, "PubMed": 30}))
    tiny_groups = _selftest_groups()
    merge = merge_multi_database_results(tiny_groups)
    cases.append(_case("merge_grand_total", merge["grand_total"], 60))
    cases.append(_case("merge_per_db", merge["per_database"],
                       {"arXiv": 20, "OpenAlex": 10, "PubMed": 30}))
    cases.append(_case("merge_group_totals",
                       [row["total_hits"] for row in merge["per_group"]],
                       [30, 30]))
    config = {
        "min_groups": DEFAULT_MIN_GROUPS,
        "max_groups": DEFAULT_MAX_GROUPS,
        "reference_window_years": DEFAULT_REFERENCE_WINDOW_YEARS,
        "log_base": DEFAULT_HEAT_LOG_BASE,
        "min_hits_for_coverage": DEFAULT_MIN_HITS_FOR_COVERAGE,
        "min_query_terms": DEFAULT_MIN_QUERY_TERMS,
    }
    coverage = compute_coverage_metrics(tiny_groups, config)
    cases.append(_case("coverage_group_count", coverage.group_count, 2))
    cases.append(_case("coverage_distinct_databases", coverage.distinct_databases, 3))
    cases.append(_case("coverage_db_ratio", coverage.database_coverage_ratio,
                       0.25, tolerance=1e-9))
    cases.append(_case("coverage_operator_ratio", coverage.operator_coverage_ratio,
                       2.0 / 3.0, tolerance=1e-6))
    cases.append(_case("coverage_term_uniqueness", coverage.term_uniqueness,
                       1.0, tolerance=1e-9))
    hotcold = compute_hot_cold_metrics(tiny_groups, config)
    cases.append(_case("hotcold_grand_total", hotcold.grand_total, 60))
    cases.append(_case("hotcold_mean", hotcold.mean_hits, 30.0, tolerance=1e-9))
    cases.append(_case("hotcold_p25", hotcold.p25, 30.0, tolerance=1e-9))
    cases.append(_case("hotcold_band", hotcold.per_group[0]["heat_band"], "hot"))
    cases.append(_case("hotcold_band_counts", hotcold.band_counts.get("hot", 0), 2))

    # --- 数据模型 JSON 往返 ---
    token = Token("FIELDTERM", {"field": "title", "term": "x y",
                                "is_phrase": True}, 7)
    cases.append(_case("roundtrip_token",
                       Token.from_dict(token.to_dict()).to_dict(), token.to_dict()))
    node = parse_boolean_query('(a OR b) AND NOT "c d"')
    cases.append(_case("roundtrip_boolnode",
                       BoolNode.from_dict(node.to_dict()).to_dict(), node.to_dict()))
    hit = HitRecord("arXiv", 12, "2026-01-01", "n")
    cases.append(_case("roundtrip_hitrecord",
                       HitRecord.from_dict(hit.to_dict()).to_dict(), hit.to_dict()))
    window = parse_time_window("2020-2026", ref)
    cases.append(_case("roundtrip_windowspec",
                       WindowSpec.from_dict(window.to_dict()).to_dict(),
                       window.to_dict()))
    group = tiny_groups[0]
    cases.append(_case("roundtrip_querygroup",
                       QueryGroup.from_dict(group.to_dict()).to_dict(),
                       group.to_dict()))
    cases.append(_case("roundtrip_coveragemetrics",
                       CoverageMetrics.from_dict(coverage.to_dict()).to_dict(),
                       coverage.to_dict()))
    cases.append(_case("roundtrip_hotcoldmetrics",
                       HotColdMetrics.from_dict(hotcold.to_dict()).to_dict(),
                       hotcold.to_dict()))
    dataset = SearchDataset(project_title="T", reference_date="2026-01-15",
                            synthetic=True, notice="n", data_origin="SYNTHETIC_SELFTEST",
                            groups=tiny_groups, config=dict(config))
    cases.append(_case("roundtrip_searchdataset",
                       SearchDataset.from_dict(dataset.to_dict()).to_dict(),
                       dataset.to_dict()))

    # --- 渲染结构 ---
    rows = render_hit_rows(dataset)
    cases.append(_case("render_hit_rows_count", len(rows), 3))
    qrows = render_query_rows(dataset, merge)
    cases.append(_case("render_query_rows_count", len(qrows), 2))
    markdown = render_markdown(dataset, coverage, hotcold, merge,
                               dedupe_queries([g.canonical_query
                                               for g in tiny_groups]),
                               [], config)
    cases.append(_case("render_markdown_title", markdown.startswith("# 002 "), True))
    cases.append(_case("render_markdown_has_group",
                       "T1" in markdown and "T2" in markdown, True))
    verify = render_verification_payload(dataset, [], {})
    cases.append(_case("render_verification_keys",
                       "schema_issues" in verify and "time_windows" in verify, True))
    selftest_payload = render_self_test_payload([{"passed": True}, {"passed": False}])
    cases.append(_case("render_selftest_counts",
                       (selftest_payload["total"], selftest_payload["passed"]),
                       (2, 1)))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤主体
# ---------------------------------------------------------------------------


class Step002(Step):
    """002 preliminary_search：检索日志登记、规范化去重与命中量复算。"""

    SPEC_NUM = 2  # 与 steps_data.py 的 num=2 对应（审计按字面量校验）
    requires_human = False
    description = ("登记 3-5 组关键词的检索式/数据库/时间窗/命中量，"
                   "做布尔规范化去重、多库合并与覆盖度冷热复算")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: SearchDataset | None = None
        self.merge: dict[str, Any] = {}
        self.coverage = CoverageMetrics()
        self.hotcold = HotColdMetrics()
        self.dedupe: dict[str, Any] = {}
        self.issues: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _analyze(self) -> None:
        assert self.dataset is not None
        groups = self.dataset.groups
        self.merge = merge_multi_database_results(groups)
        self.coverage = compute_coverage_metrics(groups, self.config)
        self.hotcold = compute_hot_cold_metrics(groups, self.config)
        self.dedupe = dedupe_queries([g.canonical_query for g in groups])

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        dataset = self.dataset
        written: list[Any] = []

        written.append(store.write_json(ARTIFACT_QUERIES_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "dataset": dataset.to_dict(),
        }))

        hit_rows = render_hit_rows(dataset)
        written.append(store.write_csv(ARTIFACT_HITS_CSV, hit_rows,
                                       fieldnames=list(HIT_CSV_FIELDS)))
        written.append(store.write_jsonl(ARTIFACT_HITS_JSONL, hit_rows))
        written.append(store.write_csv(
            ARTIFACT_QUERIES_CSV,
            render_query_rows(dataset, self.merge),
            fieldnames=list(QUERY_CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_HIT_TOTALS_JSON, {
            "merge": self.merge,
            "group_totals": {g.group_id: g.total_hits for g in dataset.groups},
            "database_totals": self.merge.get("per_database", {}),
        }))
        written.append(store.write_json(ARTIFACT_METRICS_JSON, {
            "coverage_formula": "0.30*db_ratio + 0.20*field_ratio + "
                                "0.20*operator_ratio + 0.15*term_uniqueness + "
                                "0.15*window_ratio",
            "coverage": self.coverage.to_dict(),
            "hot_cold": self.hotcold.to_dict(),
            "hot_cold_bands": list(HEAT_BANDS),
            "weights": dict(COVERAGE_WEIGHTS),
        }))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(
                                            dataset, self.issues, self.dedupe)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dataset, self.coverage, self.hotcold, self.merge, self.dedupe,
            preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, self.coverage, self.hotcold, self.merge, self.dedupe,
            final_checks, self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.dataset = load_search_dataset(self.ctx, self.config)
        self.issues = validate_dataset(self.dataset, self.config)
        blocking = [issue for issue in self.issues if issue["level"] == "error"]
        if blocking:
            raise SearchSchemaError(
                "输入材料不满足 002 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(issue["message"]) for issue in blocking[:12]))
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "keyword_group_count": len(self.dataset.groups),
                "hit_record_count": sum(len(g.hits) for g in self.dataset.groups),
                "distinct_databases": self.coverage.distinct_databases,
                "grand_total_hits": self.merge.get("grand_total", 0),
                "dedupe_removed": self.dedupe.get("removed_count", 0),
                "coverage_overall_score": self.coverage.overall_score,
                "hot_cold_p75": self.hotcold.p75,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_error_count": len(blocking),
                "data_origin": self.dataset.data_origin,
            },
            note="关键词、检索式、时间窗、命中量均来自输入材料；程序只做解析、"
                 "规范化去重、多库合并与复算，不代为执行检索或判定冷热",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 002 的验收标准逐条转成基于产物内容/真实结果的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        groups = dataset.groups
        min_groups = int(self.config["min_groups"])
        max_groups = int(self.config["max_groups"])
        all_hits = [h for g in groups for h in g.hits]

        checks.append(Check(
            "keyword_group_count_within_spec",
            min_groups <= len(groups) <= max_groups,
            f"关键词组数 {len(groups)}，要求 {min_groups}-{max_groups}",
            ARTIFACT_QUERIES_JSON))
        checks.append(Check(
            "every_group_has_database",
            bool(groups) and all(len(g.hits) > 0 for g in groups),
            f"每组命中记录数 {[len(g.hits) for g in groups]}",
            ARTIFACT_HITS_CSV))
        checks.append(Check(
            "every_group_has_query",
            bool(groups) and all(bool(g.query.strip()) and bool(g.canonical_query)
                                for g in groups),
            "每组均登记原始检索式与规范化检索式", ARTIFACT_QUERIES_JSON))
        parseable: list[bool] = []
        for group in groups:
            try:
                node = parse_boolean_query(group.query)
                parseable.append(bool(extract_terms(node)))
            except QuerySyntaxError:
                parseable.append(False)
        checks.append(Check(
            "every_query_parseable",
            bool(parseable) and all(parseable),
            f"{sum(parseable)}/{len(parseable)} 条检索式可解析出词项",
            ARTIFACT_QUERIES_JSON))
        stable = [canonicalize_query(g.canonical_query) == g.canonical_query
                  for g in groups]
        checks.append(Check(
            "canonical_queries_stable",
            bool(stable) and all(stable),
            f"{sum(stable)}/{len(stable)} 条规范式满足幂等",
            ARTIFACT_QUERIES_JSON))
        checks.append(Check(
            "every_group_has_valid_window",
            bool(groups) and all(g.window.span_months > 0 for g in groups),
            f"各时间窗覆盖月数 {[g.window.span_months for g in groups]}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_group_has_nonneg_hits",
            bool(all_hits) and all(h.hit_count >= 0 for h in all_hits),
            f"命中记录 {len(all_hits)} 条，全部非负",
            ARTIFACT_HITS_CSV))
        checks.append(Check(
            "all_databases_valid",
            bool(all_hits) and all(validate_database(h.database) for h in all_hits),
            f"{sum(1 for h in all_hits if validate_database(h.database))}"
            f"/{len(all_hits)} 条数据库标识合法",
            ARTIFACT_VERIFICATION))
        ids = [g.group_id for g in groups]
        checks.append(Check(
            "no_duplicate_group_ids",
            bool(ids) and len(ids) == len(set(ids)) and all(ids),
            f"group_id 唯一性 {len(set(ids))}/{len(ids)}",
            ARTIFACT_QUERIES_JSON))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_HITS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "csv_row_count_matches",
            len(csv_rows) == len(all_hits),
            f"CSV 行数 {len(csv_rows)} 应等于命中记录数 {len(all_hits)}",
            ARTIFACT_HITS_CSV))
        recomputed_total = sum(
            int(row["hit_count"]) for row in csv_rows
            if str(row.get("hit_count", "")).strip().isdigit())
        checks.append(Check(
            "hit_totals_recomputable_from_csv",
            recomputed_total == self.merge.get("grand_total", -1),
            f"从 CSV 复算合计 {recomputed_total}，"
            f"合并结果 {self.merge.get('grand_total', -1)}",
            ARTIFACT_HITS_CSV))
        try:
            queries_payload = self.store.read_json(ARTIFACT_QUERIES_JSON)
            rebuilt = SearchDataset.from_dict(queries_payload["dataset"])
            roundtrip_ok = rebuilt.to_dict() == queries_payload["dataset"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_QUERIES_JSON))
        checks.append(Check(
            "markdown_contains_all_groups",
            bool(report_text) and all(g.group_id in report_text for g in groups),
            "Markdown 报告包含全部关键词组 id", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text) and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"报告声明数据来源 {dataset.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "coverage_metrics_complete",
            self.coverage.group_count == len(groups)
            and 0.0 <= self.coverage.overall_score <= 1.0,
            f"覆盖度组数 {self.coverage.group_count}，"
            f"综合分 {self.coverage.overall_score}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "hot_cold_recomputable",
            self.hotcold.grand_total == self.merge.get("grand_total", -1),
            f"冷热指标总命中量 {self.hotcold.grand_total} 与合并结果一致",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [issue for issue in self.issues if issue["level"] == "error"],
            f"schema 错误 {sum(1 for i in self.issues if i['level'] == 'error')} 条",
            ARTIFACT_VERIFICATION))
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


STEP_CLASS = Step002


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 002 preliminary_search：检索日志登记、规范化去重与命中量复算")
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
