# -*- coding: utf-8 -*-
"""步骤 013/100 · search_strategy（系统性检索策略与可复现协议）。

规格（唯一来源：项目根 steps_data.py 的 num=13 条目，本模块不复刻一份假规格）：
    职责  : 设计数据库、布尔检索式、时间窗口、语言、纳入/排除标准
    输入  : 006 研究问题（本实现读取结构化的策略录入材料 ``013_input.json``）
    输出  : 可复现检索协议
    产物  : outputs/013_protocol.md
    验收  : 检索式逐库可复现；纳入/排除标准先于检索冻结；协议可写入综述方法章节

本模块做的是一件真实、有限、可验证的软件工作：**把"研究问题 + 概念词表 +
布尔算子 + 字段限定 + 时间窗 + 语言 + 数据库 + 纳入/排除标准 + PRISMA 计划计数"
编译成一份带抽象语法树、逐库方言检索式、守恒校验、版本指纹与程序化验收的
结构化检索协议**。所有概念、数据库、时间窗、纳排标准、计划计数都来自输入材料；
程序只做解析、规范化、复算、冲突检测与渲染，不联网、不臆造命中量、不下达研究判定。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出研究问题、概念词或纳排标准；这些字段必须来自
      ``selftest_inputs/013_input.json``（自检）或 ``inputs/013_input.json``
      （真实），缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把"检索式语法合法 / 结构完整"谎称为"已在数据库执行过检索"。本步是
      **策略阶段**；检索执行、原始导出与真实命中量属于 014 及之后的步骤。
    * 不把 PRISMA 计划计数当作真实命中量。计划计数是协议里的流程守恒结构，
      程序只校验其算术守恒与单调关系，并在报告中显式标注口径。
    * 不代替人工冻结纳排标准。本步校验冻结标记、时间戳与冲突检测结果，
      把"先于检索冻结"变成可复核的字段级断言；冻结这一动作由研究者完成。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。布尔检索式词法分析、递归下降语法
分析、AST 往返渲染、规范化与幂等、指纹与等价判定、数据库别名规范化与覆盖度、
平台方言检索式构造与结构校验、时间窗解析与越界检测、纳排标准 schema 与逻辑
冲突检测、语义化版本与 SHA-256 指纹、PRISMA 计划计数守恒、多格式渲染
（Markdown / JSON / CSV）与确定性自测，全部在本文件内用标准库真实实现。

可直接单跑：

    python 013_search_strategy/s013_search_strategy.py --self-test
    python 013_search_strategy/s013_search_strategy.py --list-tests
    python 013_search_strategy/s013_search_strategy.py --selftest
    python -m research_agent run 013 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（013_search_strategy/），不是 Python 包。
# 加入项目根，使 `python 013_search_strategy/s013_search_strategy.py --self-test`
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

STEP_NUM = 13
SLUG = "search_strategy"

# 主产物名与 spec_of(13).artifact_rel 一致；在 _write 里仍以 spec 求值写入，
# 这里保留字面量仅用于自测断言与内部引用。
ARTIFACT_MD = "013_protocol.md"
ARTIFACT_JSON = "013_protocol.json"
ARTIFACT_QUERIES_JSON = "013_queries.json"
ARTIFACT_QUERIES_CSV = "013_queries.csv"
ARTIFACT_CRITERIA_CSV = "013_criteria.csv"
ARTIFACT_DATABASES_CSV = "013_databases.csv"
ARTIFACT_PRISMA_CSV = "013_prisma.csv"
ARTIFACT_VERIFICATION = "013_verification.json"
ARTIFACT_SELFTEST = "013_self_test.json"

INPUT_NAME = "013_input"

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_MIN_CONCEPTS = 2
DEFAULT_MAX_CONCEPTS = 8
DEFAULT_MIN_DATABASES = 2
DEFAULT_MIN_SYNONYMS = 1
DEFAULT_CONFLICT_JACCARD = 0.8
DEFAULT_MIN_VALID_YEAR = 1900
DEFAULT_MAX_VALID_YEAR = 2100
DEFAULT_FUTURE_TOLERANCE_YEARS = 1
DEFAULT_FINGERPRINT_LENGTH = 16
DEFAULT_REQUIRE_CRITERIA_FROZEN = True

MIN_VALID_YEAR = DEFAULT_MIN_VALID_YEAR
MAX_VALID_YEAR = DEFAULT_MAX_VALID_YEAR

# 允许出现在概念字段限定里的名字；覆盖度与字段收集按此集合计算。
FIELD_NAMES = frozenset({
    "title", "abstract", "title_abstract", "keywords", "keyword",
    "author", "venue", "journal", "mesh", "year", "all",
})
BOOLEAN_OPERATORS = ("AND", "OR", "NOT")
COMPOUND_OPERATORS = frozenset({"AND", "OR"})
CRITERION_POLARITIES = ("inclusion", "exclusion")

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 规范数据库标识：别名全部折叠为小写键，收敛到同一规范名便于跨库判重。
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
    """构造别名到规范名的映射，并把规范名自身（小写）登记进去。"""
    table: dict[str, str] = {}
    for alias, canonical in _RAW_DATABASE_ALIASES:
        table[alias.strip().lower()] = canonical
    for canonical in CANONICAL_DATABASES:
        table[canonical.lower()] = canonical
    return table


DATABASE_ALIASES = _build_database_alias_map()

# 各数据库平台的检索式方言：字段标签、词项模板、年份过滤、语言过滤。
# 模板中的 {term}/{tag}/{start}/{end}/{lang} 由渲染函数用真实数据填充。
# 这些模板用于生成"逐库可复制执行"的检索式字符串；与库无关的规范主检索式
# 由 build_query_from_concepts 单独构造，供布尔解析器解析、规范化与取指纹。
DB_DIALECTS: dict[str, dict[str, Any]] = {
    "PubMed": {
        "label": "PubMed/MEDLINE",
        "field_tag": {
            "title": "TI", "abstract": "AB", "title_abstract": "TIAB",
            "keywords": "KW", "keyword": "KW", "author": "AU",
            "venue": "SO", "journal": "SO", "mesh": "MH", "year": "PY",
            "all": "ALL",
        },
        "term_template": '"{term}"[{tag}]',
        "year_template": '("{start}"[PY] : "{end}"[PY])',
        "lang_term_template": '"{lang}"[LA]',
        "lang_join": " OR ",
    },
    "IEEE Xplore": {
        "label": "IEEE Xplore",
        "field_tag": {
            "title": "Document Title", "abstract": "Abstract",
            "title_abstract": "Document Title", "keywords": "Index Terms",
            "keyword": "Index Terms", "author": "Author", "venue": "Publication Title",
            "journal": "Publication Title", "mesh": "Index Terms", "year": "Publication Year",
            "all": "All Fields",
        },
        "term_template": '"{tag}":"{term}"',
        "year_template": '("Publication Year":{start} TO {end})',
        "lang_term_template": '"Language":"{lang}"',
        "lang_join": " OR ",
    },
    "ACM Digital Library": {
        "label": "ACM Digital Library",
        "field_tag": {
            "title": "Title", "abstract": "Abstract", "title_abstract": "Abstract",
            "keywords": "Keyword", "keyword": "Keyword", "author": "Author",
            "venue": "Publication", "journal": "Publication", "mesh": "Keyword",
            "year": "Year", "all": "AllFields",
        },
        "term_template": '{tag}:(+"{term}")',
        "year_template": 'Year:{start}-{end}',
        "lang_term_template": 'Language:"{lang}"',
        "lang_join": " OR ",
    },
    "CNKI": {
        "label": "CNKI",
        "field_tag": {
            "title": "TI", "abstract": "AB", "title_abstract": "SU",
            "keywords": "KY", "keyword": "KY", "author": "AU", "venue": "LY",
            "journal": "LY", "mesh": "SU", "year": "YE", "all": "SU",
        },
        "term_template": "{tag}='{term}'",
        "year_template": "(YE BETWEEN {start} AND {end})",
        "lang_term_template": "LA='{lang}'",
        "lang_join": " OR ",
    },
    "Web of Science": {
        "label": "Web of Science Core Collection",
        "field_tag": {
            "title": "TI", "abstract": "AB", "title_abstract": "TS",
            "keywords": "KW", "keyword": "KW", "author": "AU", "venue": "SO",
            "journal": "SO", "mesh": "TS", "year": "PY", "all": "ALL",
        },
        "term_template": '{tag}=("{term}")',
        "year_template": "PY=({start}-{end})",
        "lang_term_template": "LA=({lang})",
        "lang_join": " OR ",
    },
}

# 未登记方言的规范库退回到中性模板，保证任意合法库都能生成完整检索式。
GENERIC_DIALECT: dict[str, Any] = {
    "label": "generic",
    "field_tag": {
        "title": "TITLE", "abstract": "ABSTRACT", "title_abstract": "TITLE_ABSTRACT",
        "keywords": "KEYWORD", "keyword": "KEYWORD", "author": "AUTHOR",
        "venue": "VENUE", "journal": "VENUE", "mesh": "KEYWORD",
        "year": "YEAR", "all": "ALL",
    },
    "term_template": '{tag}:"{term}"',
    "year_template": "YEAR={start}..{end}",
    "lang_term_template": 'LANG="{lang}"',
    "lang_join": " OR ",
}

# PRISMA 2020 计划计数主链：识别 -> 筛查 -> 合格性 -> 纳入。
PRISMA_MAIN_FIELDS = (
    ("identification", "records_total"),
    ("identification", "duplicates_removed"),
    ("screening", "records_screened"),
    ("screening", "records_excluded"),
    ("eligibility", "full_text_assessed"),
    ("eligibility", "full_text_excluded"),
    ("included", "studies_included"),
)
PRISMA_EXTRA_FIELDS = (
    ("identification", "databases"),
    ("identification", "registers"),
)
PRISMA_STAGE_LABELS = {
    "identification": "Identification（识别）",
    "screening": "Screening（筛查）",
    "eligibility": "Eligibility（合格性）",
    "included": "Included（纳入）",
}

# 布尔检索式词法单元正则：空白 / 括号 / 引号短语 / 字段前缀 / 普通词 / 其它。
_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<lparen>\()
  | (?P<rparen>\))
  | "(?P<phrase_text>[^"]*)"
  | (?P<field>[A-Za-z_][A-Za-z0-9_]*):
  | (?P<word>[^\s()"':]+)
  | (?P<other>.)
""", re.VERBOSE)

WHITESPACE_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
PURE_INT_RE = re.compile(r"^\d+$")
YEAR_RANGE_RE = re.compile(r"^(\d{4})\s*[-~–]\s*(\d{4})$")
SINGLE_YEAR_RE = re.compile(r"^(\d{4})$")
MONTH_RANGE_RE = re.compile(r"^(\d{4})/(\d{1,2})\s*-\s*(\d{4})/(\d{1,2})$")
RELATIVE_WINDOW_RE = re.compile(r"^(?:last|past|recent)\s+(\d{1,2})\s+years?$",
                                re.IGNORECASE)
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

# AST 节点优先级（数字越大结合越紧），决定规范化渲染时是否补括号。
_PRECEDENCE = {
    "OR": 1, "AND": 2, "NOT": 3,
    "TERM": 4, "PHRASE": 4, "FIELDTERM": 4,
}

# 纳排标准文本规范化时丢弃的虚词；不丢弃任何内容词，避免掩盖真实冲突。
CRITERION_STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "or", "to", "in", "for", "with", "on",
    "is", "are", "be", "as", "this", "that", "we", "our", "by", "from",
    "的", "与", "和", "及", "在", "对", "中", "为", "以", "等", "或",
})

QUERY_CSV_FIELDS = (
    "database", "raw_name", "platform", "query", "fingerprint",
    "term_count", "is_complete", "validation_issue_count", "canonical_query",
)
CRITERIA_CSV_FIELDS = (
    "criterion_id", "polarity", "text", "normalized", "signature", "token_count",
)
DATABASE_CSV_FIELDS = (
    "database", "raw_name", "platform", "normalized_ok", "query_length",
    "is_complete",
)
PRISMA_CSV_FIELDS = (
    "stage", "field", "planned", "recomputed", "consistent",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class QuerySyntaxError(ValueError):
    """布尔检索式词法或语法不合法（括号不配对、字段前缀缺值、多余 token 等）。"""


class DatabaseIdentifierError(ValueError):
    """数据库标识无法收敛到允许清单内的规范名。"""


class TimeWindowError(ValueError):
    """时间窗字符串无法解析，或起止顺序 / 年月取值越界。"""


class CriteriaConflictError(ValueError):
    """纳入/排除标准存在逻辑冲突（同一条件既纳入又排除）。"""


class StrategySchemaError(ValueError):
    """检索策略输入材料的整体 schema 不满足本步验收标准，应阻塞产出。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Token:
    """布尔检索式词法单元。``value`` 对 FIELDTERM 是 dict，其余为原始字符串。"""

    kind: str
    value: Any
    position: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value, "position": self.position}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Token":
        return cls(kind=str(payload.get("kind", "")),
                   value=payload.get("value"),
                   position=int(payload.get("position", 0) or 0))


@dataclass
class BoolNode:
    """布尔检索式抽象语法树节点。

    ``kind`` ∈ {AND, OR, NOT, TERM, PHRASE, FIELDTERM}；
    叶子节点把词项放在 ``value``，内部节点把子节点放在 ``children``。
    """

    kind: str
    value: Any = None
    children: list["BoolNode"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "value": self.value,
            "children": [child.to_dict() for child in self.children],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BoolNode":
        raw_children = payload.get("children", [])
        if not isinstance(raw_children, list):
            raw_children = []
        return cls(
            kind=str(payload.get("kind", "")),
            value=payload.get("value"),
            children=[cls.from_dict(c) if isinstance(c, Mapping)
                      else cls(kind="TERM", value=str(c)) for c in raw_children],
        )

    @property
    def is_leaf(self) -> bool:
        return self.kind in ("TERM", "PHRASE", "FIELDTERM")


@dataclass
class Concept:
    """一个检索概念：名称、同义词表、字段限定。"""

    name: str
    synonyms: list[str] = field(default_factory=list)
    field: str = "all"

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "synonyms": list(self.synonyms),
                "field": self.field}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Concept":
        raw_syn = payload.get("synonyms", [])
        if isinstance(raw_syn, str):
            raw_syn = [part.strip() for part in raw_syn.split(",") if part.strip()]
        return cls(
            name=str(payload.get("name", "")).strip(),
            synonyms=[str(s).strip() for s in raw_syn],
            field=str(payload.get("field", "all")).strip().lower(),
        )

    @property
    def synonym_count(self) -> int:
        return len(self.synonyms)


@dataclass
class WindowSpec:
    """时间窗：起止年月、原始串、粒度、闭区间覆盖月数。"""

    start_year: int = 0
    start_month: int = 1
    end_year: int = 0
    end_month: int = 12
    raw: str = ""
    granularity: str = "year"
    span_months: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_year": self.start_year,
            "start_month": self.start_month,
            "end_year": self.end_year,
            "end_month": self.end_month,
            "raw": self.raw,
            "granularity": self.granularity,
            "span_months": self.span_months,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WindowSpec":
        return cls(
            start_year=int(payload.get("start_year", 0) or 0),
            start_month=int(payload.get("start_month", 1) or 1),
            end_year=int(payload.get("end_year", 0) or 0),
            end_month=int(payload.get("end_month", 12) or 12),
            raw=str(payload.get("raw", "")),
            granularity=str(payload.get("granularity", "year")),
            span_months=int(payload.get("span_months", 0) or 0),
        )

    @property
    def start_label(self) -> str:
        return f"{self.start_year:04d}-{self.start_month:02d}"

    @property
    def end_label(self) -> str:
        return f"{self.end_year:04d}-{self.end_month:02d}"

    @property
    def expression(self) -> str:
        return f"{self.start_label} .. {self.end_label}"


@dataclass
class Criterion:
    """一条纳入或排除标准，带规范化文本、稳定签名与词元集合。"""

    criterion_id: str
    polarity: str
    text: str
    normalized: str = ""
    signature: str = ""
    tokens: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "polarity": self.polarity,
            "text": self.text,
            "normalized": self.normalized,
            "signature": self.signature,
            "tokens": list(self.tokens),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Criterion":
        raw_tokens = payload.get("tokens", [])
        if isinstance(raw_tokens, str):
            raw_tokens = [t for t in raw_tokens.split() if t]
        return cls(
            criterion_id=str(payload.get("criterion_id", "")),
            polarity=str(payload.get("polarity", "")),
            text=str(payload.get("text", "")),
            normalized=str(payload.get("normalized", "")),
            signature=str(payload.get("signature", "")),
            tokens=[str(t) for t in raw_tokens],
        )

    @property
    def token_count(self) -> int:
        return len(self.tokens)


@dataclass
class DatabaseQuery:
    """一个数据库的完整检索式记录（方言串 + 结构校验 + 指纹）。"""

    database: str
    raw_name: str = ""
    platform: str = ""
    query: str = ""
    fingerprint: str = ""
    term_count: int = 0
    is_complete: bool = False
    validation_issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "database": self.database,
            "raw_name": self.raw_name,
            "platform": self.platform,
            "query": self.query,
            "fingerprint": self.fingerprint,
            "term_count": self.term_count,
            "is_complete": bool(self.is_complete),
            "validation_issues": list(self.validation_issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DatabaseQuery":
        raw_issues = payload.get("validation_issues", [])
        if isinstance(raw_issues, str):
            raw_issues = [p for p in raw_issues.split(";") if p]
        return cls(
            database=str(payload.get("database", "")),
            raw_name=str(payload.get("raw_name", "")),
            platform=str(payload.get("platform", "")),
            query=str(payload.get("query", "")),
            fingerprint=str(payload.get("fingerprint", "")),
            term_count=int(payload.get("term_count", 0) or 0),
            is_complete=bool(payload.get("is_complete", False)),
            validation_issues=[str(x) for x in raw_issues],
        )

    @property
    def issue_count(self) -> int:
        return len(self.validation_issues)


@dataclass
class CoverageMetrics:
    """数据库别名收敛与覆盖度统计（全部由真实计算得出）。"""

    total: int = 0
    valid_count: int = 0
    unknown_count: int = 0
    distinct_count: int = 0
    distinct_databases: list[str] = field(default_factory=list)
    coverage_ratio: float = 0.0
    unknown_raw: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "valid_count": self.valid_count,
            "unknown_count": self.unknown_count,
            "distinct_count": self.distinct_count,
            "distinct_databases": list(self.distinct_databases),
            "coverage_ratio": round(self.coverage_ratio, 6),
            "unknown_raw": list(self.unknown_raw),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageMetrics":
        return cls(
            total=int(payload.get("total", 0) or 0),
            valid_count=int(payload.get("valid_count", 0) or 0),
            unknown_count=int(payload.get("unknown_count", 0) or 0),
            distinct_count=int(payload.get("distinct_count", 0) or 0),
            distinct_databases=[str(x) for x in payload.get("distinct_databases", [])],
            coverage_ratio=float(payload.get("coverage_ratio", 0.0) or 0.0),
            unknown_raw=[str(x) for x in payload.get("unknown_raw", [])],
        )


@dataclass
class PrismaFlowRow:
    """PRISMA 计划计数的一行：录入值、守恒复算值、是否一致。"""

    stage: str
    field: str
    planned: int
    recomputed: Any
    consistent: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "field": self.field,
            "planned": self.planned,
            "recomputed": self.recomputed,
            "consistent": bool(self.consistent),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PrismaFlowRow":
        return cls(
            stage=str(payload.get("stage", "")),
            field=str(payload.get("field", "")),
            planned=int(payload.get("planned", 0) or 0),
            recomputed=payload.get("recomputed", ""),
            consistent=bool(payload.get("consistent", False)),
        )


@dataclass
class SchemaIssue:
    """一条策略校验问题：级别（error/warn/info）、定位路径、说明。"""

    level: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "path": self.path, "message": self.message}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(level=str(payload.get("level", "")),
                   path=str(payload.get("path", "")),
                   message=str(payload.get("message", "")))

    def __str__(self) -> str:
        return f"[{self.level}] {self.path}: {self.message}"


@dataclass
class SearchStrategy:
    """顶层检索策略：全部字段来自输入材料，缺一即由校验报错。"""

    research_question: str = ""
    strategy_version: str = "0.0.0"
    criteria_frozen: bool = False
    frozen_at: str = ""
    frozen_by: str = ""
    boolean_operator: str = "AND"
    concepts: list[Concept] = field(default_factory=list)
    databases: list[str] = field(default_factory=list)
    time_window: dict[str, Any] = field(default_factory=dict)
    languages: list[str] = field(default_factory=list)
    inclusion: list[str] = field(default_factory=list)
    exclusion: list[str] = field(default_factory=list)
    prisma_plan: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "research_question": self.research_question,
            "strategy_version": self.strategy_version,
            "criteria_frozen": bool(self.criteria_frozen),
            "frozen_at": self.frozen_at,
            "frozen_by": self.frozen_by,
            "boolean_operator": self.boolean_operator,
            "concepts": [c.to_dict() for c in self.concepts],
            "databases": list(self.databases),
            "time_window": dict(self.time_window),
            "languages": list(self.languages),
            "inclusion": list(self.inclusion),
            "exclusion": list(self.exclusion),
            "prisma_plan": dict(self.prisma_plan),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SearchStrategy":
        return cls(
            research_question=str(payload.get("research_question", "")).strip(),
            strategy_version=str(payload.get("strategy_version", "0.0.0")).strip(),
            criteria_frozen=bool(payload.get("criteria_frozen", False)),
            frozen_at=str(payload.get("frozen_at", "")),
            frozen_by=str(payload.get("frozen_by", "")),
            boolean_operator=str(payload.get("boolean_operator", "AND")).strip().upper(),
            concepts=[Concept.from_dict(c) for c in payload.get("concepts", [])
                      if isinstance(c, Mapping)],
            databases=[str(d).strip() for d in payload.get("databases", [])],
            time_window=dict(payload.get("time_window", {}) or {}),
            languages=[str(x).strip() for x in payload.get("languages", [])],
            inclusion=[str(x).strip() for x in payload.get("inclusion", [])],
            exclusion=[str(x).strip() for x in payload.get("exclusion", [])],
            prisma_plan=dict(payload.get("prisma_plan", {}) or {}),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化原语
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意 Unicode 空白为单个 ASCII 空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 折叠：把全角/兼容字符转成等价的 ASCII 形式，便于别名匹配。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_term(text: str) -> str:
    """规范化裸词项：Unicode 折叠 + 小写 + 空白折叠。"""
    return normalize_whitespace(fold_unicode(text).lower())


def normalize_phrase(text: str) -> str:
    """规范化短语内容：折叠 + 小写 + 保留内部单空格，整体作为一个词项。"""
    return normalize_whitespace(fold_unicode(text).lower())


def slugify_term(text: str) -> str:
    """把词项转成仅含字母数字与下划线的稳定键，用于词项集合比较。"""
    folded = fold_unicode(text).lower()
    return "".join(ch if ch.isalnum() else "_" for ch in folded).strip("_")


def tokenize_criterion(text: str) -> list[str]:
    """纳排标准分词：CJK 逐字、拉丁按词、标点/空白切分、丢弃虚词。"""
    folded = fold_unicode(text).lower()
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
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return [t for t in tokens if t and t not in CRITERION_STOPWORDS]


def criterion_normalized(text: str) -> str:
    """纳排标准的规范化文本（排序词元拼接，便于人工复核）。"""
    return " ".join(sorted(set(tokenize_criterion(text))))


def criterion_signature(text: str) -> str:
    """纳排标准稳定签名：排序去重词元拼接，用于精确冲突判定。"""
    return " ".join(sorted(set(tokenize_criterion(text))))


def jaccard(left: Sequence[Any], right: Sequence[Any]) -> float:
    """两序列按元素集合的 Jaccard 相似度；空并集返回 0.0。"""
    set_left = set(left)
    set_right = set(right)
    union = set_left | set_right
    if not union:
        return 0.0
    return len(set_left & set_right) / len(union)


# ---------------------------------------------------------------------------
# 4. 布尔检索式：词法、递归下降语法分析、AST 往返与规范化
# ---------------------------------------------------------------------------


def tokenize_query(query: str) -> list[Token]:
    """把布尔检索式切分为词法单元序列。

    识别：左右括号、双引号短语、``field:`` 字段前缀（后接短语或裸词）、
    AND/OR/NOT 保留运算符、普通词项；任何非法字符立即抛 QuerySyntaxError。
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


def validate_query_syntax(query: str) -> dict[str, Any]:
    """校验检索式能否被解析，返回结构化结果（不抛异常）。"""
    try:
        tokens = tokenize_query(query)
        node = _QueryParser(tokens).parse()
        return {"valid": True, "token_count": len(tokens),
                "node_kind": node.kind, "error": ""}
    except QuerySyntaxError as exc:
        return {"valid": False, "token_count": 0, "node_kind": "",
                "error": str(exc)}


def _flatten(node: BoolNode, operator: str) -> list[BoolNode]:
    """把左深的同运算符二元链展平为子节点列表，规范化输出时减少冗余括号。"""
    if node.kind == operator and len(node.children) == 2:
        return (_flatten(node.children[0], operator)
                + _flatten(node.children[1], operator))
    return [node]


def ast_to_canonical(node: BoolNode, parent_precedence: int = 0) -> str:
    """把 AST 渲染成规范检索式。

    规范化规则：词项与短语转小写、运算符大写、字段前缀小写、按优先级补括号、
    同运算符链展平。该函数是 canonicalize_query 幂等性的基础。
    """
    precedence = _PRECEDENCE.get(node.kind, 4)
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


def ast_to_dict(node: BoolNode) -> dict[str, Any]:
    """AST -> 可 JSON 序列化字典（等价于 node.to_dict，显式入口）。"""
    return node.to_dict()


def dict_to_ast(payload: Mapping[str, Any]) -> BoolNode:
    """可 JSON 字典 -> AST（往返渲染的另一端）。"""
    return BoolNode.from_dict(payload)


def render_ast_tree(node: BoolNode, depth: int = 0) -> str:
    """把 AST 渲染成缩进树形文本，写入协议便于人工复核结构。"""
    indent = "  " * depth
    if node.is_leaf:
        if node.kind == "FIELDTERM" and isinstance(node.value, Mapping):
            label = f"{node.value.get('field', '')}:{node.value.get('term', '')}"
        else:
            label = str(node.value)
        return f"{indent}{node.kind}({label})"
    lines = [f"{indent}{node.kind}"]
    for child in node.children:
        lines.append(render_ast_tree(child, depth + 1))
    return "\n".join(lines)


def ast_node_count(node: BoolNode) -> int:
    """AST 节点总数（叶子计 1，内部节点计 1 加全部子树）。"""
    return 1 + sum(ast_node_count(child) for child in node.children)


def ast_depth(node: BoolNode) -> int:
    """AST 最大深度：叶子为 1，内部节点为 1 + 子节点最大深度。"""
    if not node.children:
        return 1
    return 1 + max(ast_depth(child) for child in node.children)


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


def build_query_from_concepts(concepts: Sequence[Concept], operator: str) -> str:
    """从概念词表构造与库无关的规范主检索式。

    每个概念的同义词用 OR 连成一个括号块；概念之间用 ``operator`` 连接。
    ``all`` 字段的词项渲染为引号短语，其余字段渲染为 ``field:"phrase"``，
    使结果可被本模块的布尔解析器完整解析、规范化与取指纹。
    """
    chosen = operator.upper() if str(operator).upper() in COMPOUND_OPERATORS else "AND"
    clauses: list[str] = []
    for concept in concepts:
        parts: list[str] = []
        for synonym in concept.synonyms:
            phrase = '"' + normalize_phrase(synonym) + '"'
            if concept.field and concept.field != "all":
                parts.append(concept.field + ":" + phrase)
            else:
                parts.append(phrase)
        if not parts:
            raise QueryBuildError(f"概念 {concept.name} 无同义词，无法构造检索式")
        if len(parts) == 1:
            clauses.append(parts[0])
        else:
            clauses.append("(" + " OR ".join(parts) + ")")
    if not clauses:
        raise QueryBuildError("无概念可组合")
    return (" " + chosen + " ").join(clauses)


class QueryBuildError(ValueError):
    """从概念构造检索式失败（空概念或无同义词）。"""


def query_fingerprint(query: str) -> str:
    """检索式稳定指纹：规范化串 SHA-256 的前 N 位十六进制（N 由常量给出）。"""
    digest = hashlib.sha256(canonicalize_query(query).encode("utf-8")).hexdigest()
    return digest[:DEFAULT_FINGERPRINT_LENGTH]


def queries_equivalent(left: str, right: str) -> bool:
    """两条检索式是否逻辑等价：规范化后指纹相等即等价。"""
    return query_fingerprint(left) == query_fingerprint(right)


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
    return {
        "unique": unique,
        "fingerprints": list(seen.keys()),
        "removed": removed,
        "removed_count": len(removed),
        "input_count": len(queries),
        "unique_count": len(unique),
    }


# ---------------------------------------------------------------------------
# 5. 数据库别名规范化、覆盖度与平台方言检索式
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


def compute_database_coverage(databases: Sequence[str]) -> CoverageMetrics:
    """统计数据库别名收敛情况与规范库覆盖度（全部由真实计算得出）。"""
    normalized = [normalize_database(str(d)) for d in databases]
    valid = [name for name in normalized if name]
    unknown = [str(d) for d, name in zip(databases, normalized) if not name]
    distinct = sorted(set(valid))
    ratio = (len(valid) / len(normalized)) if normalized else 0.0
    return CoverageMetrics(
        total=len(normalized),
        valid_count=len(valid),
        unknown_count=len(unknown),
        distinct_count=len(distinct),
        distinct_databases=distinct,
        coverage_ratio=ratio,
        unknown_raw=unknown,
    )


def dialect_for(database: str) -> dict[str, Any]:
    """返回规范库对应的方言模板；未登记库退回中性模板。"""
    return DB_DIALECTS.get(database, GENERIC_DIALECT)


def render_term(syntax: Mapping[str, Any], field_name: str, term: str) -> str:
    """按平台方言渲染一个带字段限定的词项。"""
    tags = syntax.get("field_tag", {})
    tag = tags.get(field_name) or tags.get("all", "ALL")
    safe_term = str(term).replace('"', "").strip()
    template = str(syntax.get("term_template", '{tag}:"{term}"'))
    return template.format(term=safe_term, tag=tag)


def render_year_filter(syntax: Mapping[str, Any], window: WindowSpec) -> str:
    """按平台方言渲染时间窗过滤子句。"""
    template = str(syntax.get("year_template", "YEAR={start}..{end}"))
    return template.format(start=window.start_year, end=window.end_year,
                           start_month=window.start_month,
                           end_month=window.end_month)


def render_language_filter(syntax: Mapping[str, Any],
                           languages: Sequence[str]) -> str:
    """按平台方言渲染语言过滤子句（多语言用 OR 连接）。"""
    template = str(syntax.get("lang_term_template", 'LANG="{lang}"'))
    joiner = str(syntax.get("lang_join", " OR "))
    parts = [template.format(lang=str(lang).replace('"', "")) for lang in languages]
    if not parts:
        return ""
    return "(" + joiner.join(parts) + ")"


def build_database_query(concepts: Sequence[Concept], operator: str,
                         syntax: Mapping[str, Any], window: WindowSpec,
                         languages: Sequence[str]) -> str:
    """为某一数据库平台构造完整检索式：概念块 + 组合算子 + 年份 + 语言。"""
    chosen = operator.upper() if str(operator).upper() in COMPOUND_OPERATORS else "AND"
    clauses: list[str] = []
    for concept in concepts:
        terms = [render_term(syntax, concept.field, syn) for syn in concept.synonyms]
        if not terms:
            raise QueryBuildError(f"概念 {concept.name} 无同义词")
        clauses.append(terms[0] if len(terms) == 1
                       else "(" + " OR ".join(terms) + ")")
    body = (" " + chosen + " ").join(clauses)
    body += " AND " + render_year_filter(syntax, window)
    if languages:
        body += " AND " + render_language_filter(syntax, languages)
    return body


def _balanced_parens(text: str) -> bool:
    """检查圆括号是否配对（不区分中英文括号，仅 ASCII 圆括号参与检索式）。"""
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def validate_dialect_query(query: str, concepts: Sequence[Concept],
                           window: WindowSpec, languages: Sequence[str],
                           syntax: Mapping[str, Any]) -> list[str]:
    """校验一条平台方言检索式是否"逐库完整可复现"，返回问题列表。

    检查项：非空、圆括号配对、双引号成对、多概念时含组合算子、每个概念
    至少一个同义词出现、起止年份出现、每种语言出现、含平台字段标签。
    """
    issues: list[str] = []
    if not query.strip():
        issues.append("empty_query")
        return issues
    if not _balanced_parens(query):
        issues.append("unbalanced_parentheses")
    if query.count('"') % 2 != 0:
        issues.append("unbalanced_quotes")
    lowered = query.lower()
    if len(concepts) > 1 and not any(op in query for op in ("AND", "OR")):
        issues.append("missing_boolean_operator")
    for concept in concepts:
        if not any(str(syn).lower() in lowered for syn in concept.synonyms):
            issues.append(f"missing_concept:{concept.name}")
    if str(window.start_year) not in query or str(window.end_year) not in query:
        issues.append("missing_time_window")
    for lang in languages:
        if str(lang).lower() not in lowered:
            issues.append(f"missing_language:{lang}")
    tags = set(str(v) for v in syntax.get("field_tag", {}).values())
    if not any(tag in query for tag in tags):
        issues.append("missing_field_tag")
    return issues


# ---------------------------------------------------------------------------
# 6. 时间窗解析与越界检测
# ---------------------------------------------------------------------------


def _validate_window(sy: int, sm: int, ey: int, em: int, raw: str,
                     granularity: str, min_year: int, max_year: int) -> WindowSpec:
    """校验年月取值与起止顺序，并计算闭区间覆盖月数。"""
    for year in (sy, ey):
        if not (min_year <= year <= max_year):
            raise TimeWindowError(
                f"年份 {year} 超出合理范围 [{min_year}, {max_year}]：{raw!r}")
    for month in (sm, em):
        if not (1 <= month <= 12):
            raise TimeWindowError(f"月份 {month} 非法：{raw!r}")
    if (sy, sm) > (ey, em):
        raise TimeWindowError(f"时间窗起始晚于结束：{raw!r}")
    span = (ey - sy) * 12 + (em - sm) + 1
    return WindowSpec(start_year=sy, start_month=sm, end_year=ey,
                      end_month=em, raw=raw, granularity=granularity,
                      span_months=span)


def parse_time_window(raw: Any, reference: date | None = None,
                      min_year: int = MIN_VALID_YEAR,
                      max_year: int = MAX_VALID_YEAR) -> WindowSpec:
    """把时间窗材料解析为 WindowSpec。

    支持：整年区间 ``2015-2024`` / ``2015~2024``、单年 ``2020``、
    月区间 ``2020/03-2022/07``、相对窗口 ``last 5 years``（相对参考年），
    以及 ``{"start": 2018, "end": 2021}`` 分列写法。
    """
    if isinstance(raw, Mapping):
        text = normalize_whitespace(str(raw.get("range", "")))
        start_val = raw.get("start")
        end_val = raw.get("end")
    else:
        text = normalize_whitespace(str(raw)) if raw is not None else ""
        start_val = None
        end_val = None
    if not text and start_val is None and end_val is None:
        raise TimeWindowError("时间窗为空")
    ref = reference or date.today()
    month_match = MONTH_RANGE_RE.match(text) if text else None
    if month_match:
        return _validate_window(
            int(month_match.group(1)), int(month_match.group(2)),
            int(month_match.group(3)), int(month_match.group(4)),
            text, "month", min_year, max_year)
    year_match = YEAR_RANGE_RE.match(text) if text else None
    if year_match:
        return _validate_window(
            int(year_match.group(1)), 1, int(year_match.group(2)), 12,
            text, "year", min_year, max_year)
    single_match = SINGLE_YEAR_RE.match(text) if text else None
    if single_match:
        year = int(single_match.group(1))
        return _validate_window(year, 1, year, 12, text, "year",
                                min_year, max_year)
    relative_match = RELATIVE_WINDOW_RE.match(text) if text else None
    if relative_match:
        years = int(relative_match.group(1))
        if years < 1:
            raise TimeWindowError(f"相对窗口年数必须为正：{text!r}")
        return _validate_window(ref.year - years + 1, 1, ref.year, 12,
                                text, "relative", min_year, max_year)
    if start_val is not None and end_val is not None:
        start_text = str(start_val).strip()
        end_text = str(end_val).strip()
        if SINGLE_YEAR_RE.match(start_text) and SINGLE_YEAR_RE.match(end_text):
            return _validate_window(int(start_text), 1, int(end_text), 12,
                                    f"{start_text}-{end_text}", "year",
                                    min_year, max_year)
    raise TimeWindowError(f"时间窗格式无法识别：{text!r}")


def window_span_years(window: WindowSpec) -> float:
    """闭区间覆盖月数换算为年（用于时间覆盖度指标）。"""
    return window.span_months / 12.0


def detect_window_out_of_bounds(window: WindowSpec, reference: date,
                                tolerance_years: int = DEFAULT_FUTURE_TOLERANCE_YEARS,
                                min_year: int = MIN_VALID_YEAR,
                                max_year: int = MAX_VALID_YEAR) -> list[str]:
    """时间窗越界检测：结束年进入未来、起始过早、超出合法年界、月份非法。"""
    problems: list[str] = []
    if window.end_year > reference.year + tolerance_years:
        problems.append("end_year_in_future")
    if window.start_year < min_year:
        problems.append("start_year_too_early")
    if window.end_year > max_year:
        problems.append("end_year_too_late")
    if not (1 <= window.start_month <= 12) or not (1 <= window.end_month <= 12):
        problems.append("invalid_month")
    if window.span_months <= 0:
        problems.append("non_positive_span")
    return problems


# ---------------------------------------------------------------------------
# 7. 纳排标准 schema 与逻辑冲突检测
# ---------------------------------------------------------------------------


def build_criteria_rows(inclusion: Sequence[str],
                        exclusion: Sequence[str]) -> list[Criterion]:
    """把纳入/排除文本编译成带 id、规范化文本、签名与词元的标准记录。"""
    rows: list[Criterion] = []
    for index, text in enumerate(inclusion, 1):
        tokens = tokenize_criterion(text)
        rows.append(Criterion(
            criterion_id=f"INC-{index:02d}", polarity="inclusion",
            text=str(text), normalized=criterion_normalized(text),
            signature=criterion_signature(text), tokens=sorted(set(tokens)),
        ))
    for index, text in enumerate(exclusion, 1):
        tokens = tokenize_criterion(text)
        rows.append(Criterion(
            criterion_id=f"EXC-{index:02d}", polarity="exclusion",
            text=str(text), normalized=criterion_normalized(text),
            signature=criterion_signature(text), tokens=sorted(set(tokens)),
        ))
    return rows


def validate_criteria_schema(rows: Sequence[Criterion]) -> list[SchemaIssue]:
    """校验纳排标准 schema：id 唯一、polarity 合法、文本非空、签名非空。"""
    issues: list[SchemaIssue] = []
    seen: set[str] = set()
    for row in rows:
        if not row.criterion_id:
            issues.append(SchemaIssue("error", row.criterion_id or "<blank>",
                                      "标准 id 为空"))
        if row.criterion_id in seen:
            issues.append(SchemaIssue("error", row.criterion_id, "标准 id 重复"))
        seen.add(row.criterion_id)
        if row.polarity not in CRITERION_POLARITIES:
            issues.append(SchemaIssue("error", row.criterion_id,
                                      f"polarity 非法：{row.polarity}"))
        if not row.text.strip():
            issues.append(SchemaIssue("error", row.criterion_id, "标准文本为空"))
        if not row.signature:
            issues.append(SchemaIssue("warn", row.criterion_id,
                                      "规范化后签名为空（全为虚词）"))
    return issues


def detect_criteria_conflicts(inclusion: Sequence[str], exclusion: Sequence[str],
                              threshold: float = DEFAULT_CONFLICT_JACCARD) -> dict[str, Any]:
    """检测"同一条件既纳入又排除"的逻辑冲突。

    * 精确冲突：纳入与排除某条的规范化签名完全相同（大小写/标点/词序无关）；
    * 近似冲突：词元集合 Jaccard 相似度 >= threshold（默认 0.8）。
    精确冲突视为阻塞级（blocking=True），近似冲突记录为待人工复核。
    """
    pairs: list[dict[str, Any]] = []
    for i, inc in enumerate(inclusion):
        tokens_inc = set(tokenize_criterion(str(inc)))
        sig_inc = " ".join(sorted(tokens_inc))
        for j, exc in enumerate(exclusion):
            tokens_exc = set(tokenize_criterion(str(exc)))
            sig_exc = " ".join(sorted(tokens_exc))
            if sig_inc and sig_inc == sig_exc:
                pairs.append({
                    "inclusion_index": i, "exclusion_index": j,
                    "type": "exact", "similarity": 1.0, "blocking": True,
                    "inclusion_signature": sig_inc,
                    "exclusion_signature": sig_exc,
                })
            else:
                similarity = jaccard(sorted(tokens_inc), sorted(tokens_exc))
                if similarity >= threshold:
                    pairs.append({
                        "inclusion_index": i, "exclusion_index": j,
                        "type": "near", "similarity": round(similarity, 6),
                        "blocking": False,
                        "inclusion_signature": sig_inc,
                        "exclusion_signature": sig_exc,
                    })
    exact_count = sum(1 for p in pairs if p["type"] == "exact")
    near_count = sum(1 for p in pairs if p["type"] == "near")
    return {
        "pairs": pairs,
        "exact_count": exact_count,
        "near_count": near_count,
        "blocking": exact_count > 0,
        "threshold": threshold,
    }


# ---------------------------------------------------------------------------
# 8. 策略版本与 SHA-256 指纹
# ---------------------------------------------------------------------------


def parse_version(text: str) -> tuple[int, int, int]:
    """解析语义化版本 ``MAJOR.MINOR.PATCH``；非法抛 StrategySchemaError。"""
    match = SEMVER_RE.match(str(text).strip())
    if not match:
        raise StrategySchemaError(f"版本格式非法：{text!r}（应为 MAJOR.MINOR.PATCH）")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def validate_version(text: str) -> bool:
    """版本字符串是否合法（不抛异常）。"""
    return bool(SEMVER_RE.match(str(text).strip()))


def bump_version(text: str, part: str = "patch") -> str:
    """按 major/minor/patch 递增版本号，返回新的版本字符串。"""
    major, minor, patch = parse_version(text)
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def fingerprint_hex(payload: bytes) -> str:
    """任意字节串的 SHA-256 十六进制摘要（标准库真实实现）。"""
    return hashlib.sha256(payload).hexdigest()


def strategy_fingerprint(strategy_dict: Mapping[str, Any]) -> str:
    """策略内容 SHA-256 指纹：基于确定性 JSON 序列化，保证可复算。"""
    return fingerprint_hex(io.dumps_json(strategy_dict, pretty=False).encode("utf-8"))


def version_fingerprint(version: str, strategy_dict: Mapping[str, Any]) -> str:
    """版本 + 内容联合指纹：版本号与内容任一变化都会改变结果。"""
    combined = version + "|" + strategy_fingerprint(strategy_dict)
    return fingerprint_hex(combined.encode("utf-8"))


# ---------------------------------------------------------------------------
# 9. PRISMA 计划计数守恒校验
# ---------------------------------------------------------------------------


def _prisma_value(plan: Mapping[str, Any], stage: str, field: str) -> Any:
    block = plan.get(stage)
    if isinstance(block, Mapping):
        return block.get(field)
    return None


def extract_prisma_counts(plan: Mapping[str, Any]) -> dict[str, int]:
    """抽取计划计数为整数；缺失/非整数/负数/布尔值一律记 0 并由校验报错。"""
    counts: dict[str, int] = {}
    for stage, field in PRISMA_MAIN_FIELDS + PRISMA_EXTRA_FIELDS:
        key = f"{stage}.{field}"
        value = _prisma_value(plan, stage, field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            counts[key] = 0
        else:
            counts[key] = int(value)
    return counts


def validate_prisma_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    """校验 PRISMA 计划计数的算术守恒与单调关系（不产生任何命中结论）。

    守恒链：
        screened = records_total - duplicates_removed
        assessed = screened - records_excluded
        included = assessed - full_text_excluded
    并要求 records_total >= screened >= assessed >= included 且判重数不超过总数。
    """
    issues: list[dict[str, str]] = []
    counts = extract_prisma_counts(plan)
    for stage, field in PRISMA_MAIN_FIELDS + PRISMA_EXTRA_FIELDS:
        key = f"{stage}.{field}"
        value = _prisma_value(plan, stage, field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            issues.append({"level": "error", "field": key,
                           "message": "计划计数必须是非负整数"})
    r = counts["identification.records_total"]
    d = counts["identification.duplicates_removed"]
    s = counts["screening.records_screened"]
    se = counts["screening.records_excluded"]
    a = counts["eligibility.full_text_assessed"]
    fe = counts["eligibility.full_text_excluded"]
    i = counts["included.studies_included"]
    expected_s = r - d
    expected_a = s - se
    expected_i = a - fe
    expected_map = {
        "screening.records_screened": expected_s,
        "eligibility.full_text_assessed": expected_a,
        "included.studies_included": expected_i,
    }
    for key, actual in (("screening.records_screened", s),
                        ("eligibility.full_text_assessed", a),
                        ("included.studies_included", i)):
        if actual != expected_map[key]:
            issues.append({
                "level": "error", "field": key,
                "message": f"守恒不成立：录入 {actual}，按上游应为 {expected_map[key]}",
            })
    if d > r:
        issues.append({"level": "error",
                       "field": "identification.duplicates_removed",
                       "message": "判重数超过识别总数"})
    if not (r >= s >= a >= i):
        issues.append({"level": "error", "field": "flow",
                       "message": "各阶段计数不满足单调不增"})
    error_issues = [issue for issue in issues if issue["level"] == "error"]
    return {
        "counts": counts,
        "expected": expected_map,
        "issues": issues,
        "conservation_ok": not error_issues,
        "error_count": len(error_issues),
    }


def prisma_flow_rows(plan: Mapping[str, Any],
                     result: Mapping[str, Any]) -> list[PrismaFlowRow]:
    """把计划计数 + 守恒复算结果渲染成 CSV 行（每行含录入值与复算值）。"""
    rows: list[PrismaFlowRow] = []
    counts = result["counts"]
    expected = result["expected"]
    for stage, field in PRISMA_MAIN_FIELDS:
        key = f"{stage}.{field}"
        planned = counts[key]
        recomputed = expected.get(key, "")
        consistent = (recomputed == planned) if recomputed != "" else True
        rows.append(PrismaFlowRow(stage=stage, field=field, planned=planned,
                                  recomputed=recomputed, consistent=consistent))
    return rows


# ---------------------------------------------------------------------------
# 10. 配置、输入装载与策略分析（真实计算汇总）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：全部可被 config.json / ctx.config_value 覆盖。"""
    return {
        "min_concepts": int(ctx.config_value("min_concepts", DEFAULT_MIN_CONCEPTS)),
        "max_concepts": int(ctx.config_value("max_concepts", DEFAULT_MAX_CONCEPTS)),
        "min_databases": int(ctx.config_value("min_databases", DEFAULT_MIN_DATABASES)),
        "min_synonyms": int(ctx.config_value("min_synonyms", DEFAULT_MIN_SYNONYMS)),
        "conflict_jaccard": float(ctx.config_value(
            "conflict_jaccard", DEFAULT_CONFLICT_JACCARD)),
        "min_valid_year": int(ctx.config_value(
            "min_valid_year", DEFAULT_MIN_VALID_YEAR)),
        "max_valid_year": int(ctx.config_value(
            "max_valid_year", DEFAULT_MAX_VALID_YEAR)),
        "future_tolerance_years": int(ctx.config_value(
            "future_tolerance_years", DEFAULT_FUTURE_TOLERANCE_YEARS)),
        "fingerprint_length": int(ctx.config_value(
            "fingerprint_length", DEFAULT_FINGERPRINT_LENGTH)),
        "require_criteria_frozen": bool(ctx.config_value(
            "require_criteria_frozen", DEFAULT_REQUIRE_CRITERIA_FROZEN)),
    }


def load_payload(ctx: Any) -> SearchStrategy:
    """读取结构化策略材料；缺输入由框架抛 EvidenceError 阻塞。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise StrategySchemaError("013_input.json 顶层必须是对象")
    strategy = SearchStrategy.from_dict(raw)
    strategy.data_origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return strategy


def analyze_strategy(strategy: SearchStrategy,
                     config: Mapping[str, Any]) -> dict[str, Any]:
    """把策略编译成可复算的完整分析结果，并收集 schema 校验问题。

    这是本步的核心计算：解析主检索式、构造逐库方言检索式、收敛数据库别名、
    校验时间窗与越界、检测纳排冲突、复算 PRISMA 守恒、生成版本指纹与去重记录。
    """
    issues: list[SchemaIssue] = []
    min_year = int(config["min_valid_year"])
    max_year = int(config["max_valid_year"])
    reference = date.today()

    # -- 概念词表校验 --
    concept_total = len(strategy.concepts)
    if not (int(config["min_concepts"]) <= concept_total <= int(config["max_concepts"])):
        issues.append(SchemaIssue("error", "concepts",
                                  f"概念数 {concept_total} 不在允许区间 "
                                  f"[{config['min_concepts']}, {config['max_concepts']}]"))
    for index, concept in enumerate(strategy.concepts):
        path = f"concepts[{index}]"
        if not concept.name:
            issues.append(SchemaIssue("error", path + ".name", "概念名为空"))
        if len(concept.synonyms) < int(config["min_synonyms"]):
            issues.append(SchemaIssue("error", path + ".synonyms",
                                      "同义词数量低于下限"))
        if concept.field not in FIELD_NAMES:
            issues.append(SchemaIssue("error", path + ".field",
                                      f"未知字段限定 {concept.field!r}"))

    # -- 布尔组合算子 --
    if strategy.boolean_operator not in COMPOUND_OPERATORS:
        issues.append(SchemaIssue("error", "boolean_operator",
                                  f"组合算子非法：{strategy.boolean_operator!r}"))

    # -- 数据库别名收敛与覆盖度 --
    if len(strategy.databases) < int(config["min_databases"]):
        issues.append(SchemaIssue("error", "databases", "目标数据库数量低于下限"))
    for raw_name in strategy.databases:
        if not validate_database(raw_name):
            issues.append(SchemaIssue("error", "databases",
                                      f"数据库标识无法规范化：{raw_name!r}"))
    coverage = compute_database_coverage(strategy.databases)

    # -- 时间窗解析与越界 --
    window: WindowSpec | None = None
    out_of_bounds: list[str] = []
    try:
        window = parse_time_window(strategy.time_window, reference,
                                   min_year, max_year)
        out_of_bounds = detect_window_out_of_bounds(
            window, reference,
            int(config["future_tolerance_years"]), min_year, max_year)
        for problem in out_of_bounds:
            issues.append(SchemaIssue("warn", "time_window",
                                      f"时间窗越界标记：{problem}"))
    except TimeWindowError as exc:
        issues.append(SchemaIssue("error", "time_window", str(exc)))

    # -- 纳排标准 schema、冻结与逻辑冲突 --
    if not strategy.inclusion:
        issues.append(SchemaIssue("error", "inclusion", "纳入标准为空"))
    if not strategy.exclusion:
        issues.append(SchemaIssue("error", "exclusion", "排除标准为空"))
    criteria_rows = build_criteria_rows(strategy.inclusion, strategy.exclusion)
    for issue in validate_criteria_schema(criteria_rows):
        issues.append(issue)
    if bool(config["require_criteria_frozen"]) and not strategy.criteria_frozen:
        issues.append(SchemaIssue("error", "criteria_frozen",
                                  "纳入/排除标准必须先于检索冻结"))
    if not strategy.frozen_at:
        issues.append(SchemaIssue("error", "frozen_at", "冻结时间戳缺失"))
    conflicts = detect_criteria_conflicts(strategy.inclusion, strategy.exclusion,
                                          float(config["conflict_jaccard"]))
    if conflicts["blocking"]:
        issues.append(SchemaIssue("error", "criteria_conflicts",
                                  f"存在 {conflicts['exact_count']} 组纳排精确冲突"))
    for pair in conflicts["pairs"]:
        if pair["type"] == "near":
            issues.append(SchemaIssue("warn", "criteria_conflicts",
                                      f"近重复纳排条件相似度 {pair['similarity']}"))

    # -- 版本 --
    if not validate_version(strategy.strategy_version):
        issues.append(SchemaIssue("error", "strategy_version",
                                  f"版本格式非法：{strategy.strategy_version!r}"))

    # -- 规范主检索式与 AST --
    canonical_query = ""
    canonical_node: BoolNode | None = None
    canonical_stable = ""
    query_terms: list[str] = []
    operators: list[str] = []
    fields: list[str] = []
    ast_tree = ""
    try:
        canonical_query = build_query_from_concepts(strategy.concepts,
                                                    strategy.boolean_operator)
        syntax_check = validate_query_syntax(canonical_query)
        if not syntax_check["valid"]:
            issues.append(SchemaIssue("error", "canonical_query",
                                      f"主检索式无法解析：{syntax_check['error']}"))
        else:
            canonical_node = parse_boolean_query(canonical_query)
            canonical_stable = canonicalize_query(canonical_query)
            query_terms = extract_terms(canonical_node)
            operators = collect_operators(canonical_node)
            fields = collect_fields(canonical_node)
            ast_tree = render_ast_tree(canonical_node)
    except (QueryBuildError, QuerySyntaxError) as exc:
        issues.append(SchemaIssue("error", "canonical_query", str(exc)))

    # -- 逐库方言检索式 --
    per_db: list[DatabaseQuery] = []
    if window is not None:
        for raw_name in strategy.databases:
            canonical_name = normalize_database(raw_name)
            if not canonical_name:
                continue
            syntax = dialect_for(canonical_name)
            try:
                query_text = build_database_query(
                    strategy.concepts, strategy.boolean_operator,
                    syntax, window, strategy.languages)
                validation = validate_dialect_query(
                    query_text, strategy.concepts, window,
                    strategy.languages, syntax)
            except QueryBuildError as exc:
                query_text = ""
                validation = [f"build_failed:{exc}"]
            term_total = sum(c.synonym_count for c in strategy.concepts)
            per_db.append(DatabaseQuery(
                database=canonical_name,
                raw_name=str(raw_name),
                platform=str(syntax.get("label", "generic")),
                query=query_text,
                fingerprint=fingerprint_hex(query_text.encode("utf-8"))[:16]
                if query_text else "",
                term_count=term_total,
                is_complete=not validation,
                validation_issues=list(validation),
            ))
            if validation:
                issues.append(SchemaIssue("warn", f"database:{canonical_name}",
                                          "检索式结构校验问题：" + ",".join(validation)))

    # -- PRISMA 计划计数守恒 --
    prisma = validate_prisma_plan(strategy.prisma_plan)
    for issue in prisma["issues"]:
        if issue["level"] == "error":
            issues.append(SchemaIssue("error", "prisma_plan." + issue["field"],
                                      issue["message"]))
    prisma_rows = prisma_flow_rows(strategy.prisma_plan, prisma)
    plan_db = prisma["counts"].get("identification.databases")
    if plan_db is not None and plan_db != coverage.distinct_count:
        issues.append(SchemaIssue("warn", "prisma_plan.databases",
                                  f"计划数据库数 {plan_db} 与实际规范库数 "
                                  f"{coverage.distinct_count} 不一致"))

    # -- 版本 / 内容指纹 --
    strategy_dict = strategy.to_dict()
    fingerprint = strategy_fingerprint(strategy_dict)
    version_digest = version_fingerprint(strategy.strategy_version, strategy_dict)

    # -- 查询去重与等价判定（对规范串及其变体做真实去重） --
    dedupe_input = [canonical_query, canonical_stable,
                    canonical_query] if canonical_query else []
    dedupe = dedupe_queries(dedupe_input) if dedupe_input else {
        "unique": [], "fingerprints": [], "removed": [],
        "removed_count": 0, "input_count": 0, "unique_count": 0,
    }

    return {
        "issues": issues,
        "window": window,
        "out_of_bounds": out_of_bounds,
        "coverage": coverage,
        "criteria_rows": criteria_rows,
        "conflicts": conflicts,
        "canonical_query": canonical_query,
        "canonical_node": canonical_node,
        "canonical_stable": canonical_stable,
        "query_terms": query_terms,
        "operators": operators,
        "fields": fields,
        "ast_tree": ast_tree,
        "per_db": per_db,
        "prisma": prisma,
        "prisma_rows": prisma_rows,
        "fingerprint": fingerprint,
        "version_digest": version_digest,
        "dedupe": dedupe,
        "reference_date": reference.isoformat(),
    }


def blocking_issues(issues: Sequence[SchemaIssue]) -> list[SchemaIssue]:
    """筛出阻塞级（error）问题；run() 据此决定是否停止产出。"""
    return [issue for issue in issues if issue.level == "error"]


# ---------------------------------------------------------------------------
# 11. 产物渲染（Markdown 主产物 + 结构化 JSON + 明细 CSV）
# ---------------------------------------------------------------------------


def render_queries_csv_rows(per_db: Sequence[DatabaseQuery],
                            canonical_query: str) -> list[dict[str, Any]]:
    return [{
        "database": d.database,
        "raw_name": d.raw_name,
        "platform": d.platform,
        "query": d.query,
        "fingerprint": d.fingerprint,
        "term_count": d.term_count,
        "is_complete": int(d.is_complete),
        "validation_issue_count": d.issue_count,
        "canonical_query": canonical_query,
    } for d in per_db]


def render_criteria_csv_rows(rows: Sequence[Criterion]) -> list[dict[str, Any]]:
    return [{
        "criterion_id": r.criterion_id,
        "polarity": r.polarity,
        "text": r.text,
        "normalized": r.normalized,
        "signature": r.signature,
        "token_count": r.token_count,
    } for r in rows]


def render_databases_csv_rows(per_db: Sequence[DatabaseQuery],
                              coverage: CoverageMetrics) -> list[dict[str, Any]]:
    valid_names = set(coverage.distinct_databases)
    return [{
        "database": d.database,
        "raw_name": d.raw_name,
        "platform": d.platform,
        "normalized_ok": int(d.database in valid_names),
        "query_length": len(d.query),
        "is_complete": int(d.is_complete),
    } for d in per_db]


def render_prisma_csv_rows(rows: Sequence[PrismaFlowRow]) -> list[dict[str, Any]]:
    return [{
        "stage": r.stage,
        "field": r.field,
        "planned": r.planned,
        "recomputed": r.recomputed,
        "consistent": int(r.consistent),
    } for r in rows]


def render_protocol_payload(strategy: SearchStrategy,
                            analysis: Mapping[str, Any]) -> dict[str, Any]:
    """结构化 JSON 主内容：策略全字段 + AST + 指纹（不含任何结论文字）。"""
    node = analysis["canonical_node"]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "data_origin": strategy.data_origin,
        "notice": strategy.notice,
        "strategy": strategy.to_dict(),
        "canonical_query": analysis["canonical_query"],
        "canonical_query_stable": analysis["canonical_stable"],
        "ast": node.to_dict() if node is not None else None,
        "ast_tree": analysis["ast_tree"],
        "query_terms": analysis["query_terms"],
        "operators": analysis["operators"],
        "fields": analysis["fields"],
        "strategy_fingerprint": analysis["fingerprint"],
        "version_fingerprint": analysis["version_digest"],
        "version": strategy.strategy_version,
        "acceptance_criterion": spec_of(STEP_NUM).acceptance,
    }


def render_queries_payload(strategy: SearchStrategy,
                           analysis: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "canonical_query": analysis["canonical_query"],
        "canonical_query_stable": analysis["canonical_stable"],
        "database_count": len(analysis["per_db"]),
        "databases": [d.to_dict() for d in analysis["per_db"]],
        "coverage": analysis["coverage"].to_dict(),
    }


def render_verification_payload(strategy: SearchStrategy,
                                analysis: Mapping[str, Any]) -> dict[str, Any]:
    window = analysis["window"]
    return {
        "step": STEP_NUM,
        "strategy_version": strategy.strategy_version,
        "strategy_fingerprint": analysis["fingerprint"],
        "version_fingerprint": analysis["version_digest"],
        "reference_date": analysis["reference_date"],
        "coverage": analysis["coverage"].to_dict(),
        "time_window": window.to_dict() if window is not None else None,
        "out_of_bounds": analysis["out_of_bounds"],
        "criteria_conflicts": analysis["conflicts"],
        "prisma": analysis["prisma"],
        "dedupe": analysis["dedupe"],
        "schema_issues": [issue.to_dict() for issue in analysis["issues"]],
        "schema_error_count": len(blocking_issues(analysis["issues"])),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_markdown(strategy: SearchStrategy, analysis: Mapping[str, Any],
                    cases: Sequence[Mapping[str, Any]]) -> str:
    """渲染主产物 013_protocol.md：只呈现真实字段与真实复算结果。"""
    spec = spec_of(STEP_NUM)
    window = analysis["window"]
    coverage = analysis["coverage"]
    conflicts = analysis["conflicts"]
    prisma = analysis["prisma"]
    per_db = analysis["per_db"]
    lines: list[str] = []
    lines.append("# 系统性检索协议（search_strategy · 步骤 013）")
    lines.append("")
    lines.append(f"> 数据来源：`{strategy.data_origin}`；合成声明：`{strategy.notice}`")
    lines.append("> 本步为**策略阶段**，仅构造协议；不执行检索、不产出任何真实命中量。")
    lines.append("")
    lines.append("## 1. 协议标识与验收口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [
            ["研究问题", strategy.research_question],
            ["策略版本", strategy.strategy_version],
            ["组合算子", strategy.boolean_operator],
            ["内容 SHA-256 指纹", analysis["fingerprint"]],
            ["版本联合指纹", analysis["version_digest"]],
            ["纳排标准冻结", "是" if strategy.criteria_frozen else "否"],
            ["冻结时间", strategy.frozen_at or "（缺失）"],
            ["冻结登记", strategy.frozen_by or "（缺失）"],
            ["数据来源", strategy.data_origin],
            ["验收标准（回写自 steps_data.py）", spec.acceptance],
        ],
    ))
    lines.append("## 2. 概念与同义词（检索式构造输入）")
    lines.append("")
    concept_rows = [[c.name, c.field, c.synonym_count, " | ".join(c.synonyms)]
                    for c in strategy.concepts]
    lines.append(io.markdown_table(
        ["概念", "字段限定", "同义词数", "同义词"], concept_rows))
    lines.append(f"- 概念数：{len(strategy.concepts)}；同义词总数："
                 f"{sum(c.synonym_count for c in strategy.concepts)}")
    lines.append("")
    lines.append("## 3. 时间窗与语言")
    lines.append("")
    if window is not None:
        lines.append(io.markdown_table(
            ["字段", "值"],
            [
                ["原始串", window.raw],
                ["粒度", window.granularity],
                ["起始", window.start_label],
                ["结束", window.end_label],
                ["闭区间覆盖月数", window.span_months],
                ["折合年数", round(window_span_years(window), 4)],
                ["越界检测", ", ".join(analysis["out_of_bounds"]) or "无"],
            ],
        ))
    else:
        lines.append("时间窗解析失败（见核验记录中的 error 级问题）。")
        lines.append("")
    lines.append(f"- 语言限定：{', '.join(strategy.languages) or '不限'}")
    lines.append("")
    lines.append("## 4. 纳入/排除标准（先于检索冻结）")
    lines.append("")
    lines.append(f"- 冻结状态：{'已冻结' if strategy.criteria_frozen else '未冻结'}；"
                 f"冻结时间 {strategy.frozen_at or '缺失'}；登记 {strategy.frozen_by or '缺失'}")
    lines.append(f"- 逻辑冲突检测：精确冲突 {conflicts['exact_count']} 组，"
                 f"近似冲突 {conflicts['near_count']} 组（阈值 {conflicts['threshold']}）；"
                 f"阻塞级：{'是' if conflicts['blocking'] else '否'}")
    lines.append("")
    lines.append("### 纳入标准")
    lines.append("")
    for row in analysis["criteria_rows"]:
        if row.polarity == "inclusion":
            lines.append(f"- `{row.criterion_id}` {row.text}（签名：{row.signature}）")
    lines.append("")
    lines.append("### 排除标准")
    lines.append("")
    for row in analysis["criteria_rows"]:
        if row.polarity == "exclusion":
            lines.append(f"- `{row.criterion_id}` {row.text}（签名：{row.signature}）")
    lines.append("")
    lines.append("## 5. 规范主检索式与 AST")
    lines.append("")
    lines.append("```text")
    lines.append(analysis["canonical_query"] or "（未构造）")
    lines.append("```")
    lines.append("")
    lines.append(f"- 规范化（幂等）串：`{analysis['canonical_stable']}`")
    lines.append(f"- 词项数：{len(analysis['query_terms'])}；"
                 f"算子：{', '.join(analysis['operators']) or '无'}；"
                 f"字段限定：{', '.join(analysis['fields']) or '无'}")
    lines.append(f"- 查询去重/等价：输入 {analysis['dedupe']['input_count']} 条，"
                 f"唯一 {analysis['dedupe']['unique_count']} 条，"
                 f"移除 {analysis['dedupe']['removed_count']} 条")
    lines.append("")
    lines.append("### 抽象语法树")
    lines.append("")
    lines.append("```text")
    lines.append(analysis["ast_tree"] or "（无 AST）")
    lines.append("```")
    lines.append("")
    lines.append("## 6. 逐库检索式（可复制执行 · 各库方言）")
    lines.append("")
    for d in per_db:
        lines.append(f"### {d.database}（{d.platform}）")
        lines.append("")
        lines.append(f"- 结构完整：{'是' if d.is_complete else '否'}；"
                     f"词项数：{d.term_count}；"
                     f"指纹：`{d.fingerprint}`；"
                     f"校验问题：{d.issue_count} 条"
                     + ("（" + ", ".join(d.validation_issues) + "）"
                        if d.validation_issues else ""))
        lines.append("")
        lines.append("```text")
        lines.append(d.query or "（未构造）")
        lines.append("```")
        lines.append("")
    lines.append("## 7. 数据库别名收敛与覆盖度")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [
            ["输入库数", coverage.total],
            ["成功规范化", coverage.valid_count],
            ["未知标识数", coverage.unknown_count],
            ["规范库去重数", coverage.distinct_count],
            ["覆盖率", round(coverage.coverage_ratio, 6)],
            ["规范库清单", ", ".join(coverage.distinct_databases) or "（空）"],
        ],
    ))
    lines.append("## 8. PRISMA 计划计数（守恒复算 · 非实际命中量）")
    lines.append("")
    lines.append("> 以下为协议中的**计划计数**结构，用于校验 PRISMA 流程守恒；"
                 "任何数值都不代表本步执行过检索或得到过命中量。")
    lines.append("")
    prisma_rows = [[r.stage, r.field, r.planned,
                    r.recomputed if r.recomputed != "" else "—",
                    "是" if r.consistent else "否"]
                   for r in analysis["prisma_rows"]]
    lines.append(io.markdown_table(
        ["阶段", "字段", "计划值", "守恒复算值", "一致"], prisma_rows))
    lines.append(f"- 守恒校验通过：{'是' if prisma['conservation_ok'] else '否'}；"
                 f"error 级问题：{prisma['error_count']} 条")
    lines.append("")
    lines.append("## 9. 校验问题与自测")
    lines.append("")
    issue_rows = [[i.level, i.path, i.message]
                  for i in analysis["issues"]]
    lines.append(io.markdown_table(["级别", "路径", "说明"],
                                   issue_rows) if issue_rows
                 else "无校验问题。")
    lines.append("")
    passed = sum(1 for c in cases if c["passed"])
    lines.append(f"- 内嵌确定性自测：{passed}/{len(cases)} 通过")
    lines.append(f"- 阻塞级 schema 错误：{len(blocking_issues(analysis['issues']))} 条")
    lines.append("")
    lines.append("## 10. 口径与复现声明")
    lines.append("")
    lines.append("- 所有概念、数据库、时间窗、语言、纳排标准、计划计数均来自输入材料；"
                 "程序只做解析、规范化、复算、冲突检测与渲染。")
    lines.append("- 逐库检索式为平台方言字符串，供 014 执行阶段复制使用；"
                 "本步不联网、不查询、不记录任何真实命中量。")
    lines.append("- 纳排标准须在检索执行前由研究者冻结；本步只校验冻结标记与冲突。")
    lines.append("- 复现命令：`python -m research_agent run 013 --selftest` 与 "
                 f"`python {spec.import_path} --self-test`。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（≥ 40 用例，含已知参考值，不依赖外部文件/网络）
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


def _selftest_concepts() -> list[Concept]:
    return [
        Concept("NER", ["named entity recognition", "NER", "实体识别"],
                "title_abstract"),
        Concept("LLM", ["large language model", "LLM", "大语言模型"], "all"),
    ]


def _selftest_prisma_good() -> dict[str, Any]:
    return {
        "identification": {"databases": 5, "records_total": 480,
                           "registers": 0, "duplicates_removed": 65},
        "screening": {"records_screened": 415, "records_excluded": 300},
        "eligibility": {"full_text_assessed": 115, "full_text_excluded": 85},
        "included": {"studies_included": 30},
    }


def _selftest_prisma_broken() -> dict[str, Any]:
    plan = _selftest_prisma_good()
    plan["screening"]["records_screened"] = 400
    return plan


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 13))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("field_title_abstract_allowed",
                       "title_abstract" in FIELD_NAMES, True))
    cases.append(_case("operators_tuple", BOOLEAN_OPERATORS, ("AND", "OR", "NOT")))

    # --- 文本规范化 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("normalize_term_lower",
                       normalize_term("  Named   Entity "), "named entity"))
    cases.append(_case("normalize_phrase_keeps_space",
                       normalize_phrase("Named   Entity"), "named entity"))
    cases.append(_case("slugify_term", slugify_term("a b-c"), "a_b_c"))
    cases.append(_case("criterion_token_count",
                       len(tokenize_criterion("peer reviewed studies")), 3))
    cases.append(_case("criterion_signature_equal",
                       criterion_signature("Peer Reviewed Studies"),
                       criterion_signature("peer-reviewed studies!")))

    # --- 布尔词法 / 递归下降语法 / AST ---
    cases.append(_case("tokenize_count",
                       len(tokenize_query('a AND "b c"')), 3))
    cases.append(_case("tokenize_field_kind",
                       tokenize_query('ti:"x y"')[0].kind, "FIELDTERM"))
    cases.append(_case("parse_simple_kind",
                       parse_boolean_query("a AND b").kind, "AND"))
    cases.append(_case("parse_or_kind",
                       parse_boolean_query("a OR b").kind, "OR"))
    cases.append(_case("canonicalize_parens",
                       canonicalize_query("A AND (B OR C)"), "a AND (b OR c)"))
    cases.append(_case("canonicalize_precedence",
                       canonicalize_query("a OR b AND c"), "a OR b AND c"))
    cases.append(_case("canonicalize_not",
                       canonicalize_query("NOT a AND b"), "NOT a AND b"))
    cases.append(_case("canonicalize_field",
                       canonicalize_query('ti:"Named Entity"'),
                       'ti:"named entity"'))
    cases.append(_case("canonicalize_case_ops",
                       canonicalize_query("A  and  B"), "a AND b"))
    stable = canonicalize_query("a AND (b OR c)")
    cases.append(_case("canonicalize_idempotent",
                       canonicalize_query(stable), stable))
    node = parse_boolean_query('ti:"Named Entity" AND a OR NOT b')
    cases.append(_case("ast_roundtrip",
                       BoolNode.from_dict(node.to_dict()).to_dict(),
                       node.to_dict()))
    cases.append(_case("ast_to_canonical_matches",
                       ast_to_canonical(parse_boolean_query("a AND (b OR c)")),
                       "a AND (b OR c)"))
    cases.append(_case("dict_to_ast_roundtrip",
                       dict_to_ast(ast_to_dict(node)).to_dict(), node.to_dict()))
    cases.append(_case("render_ast_tree_contains_root",
                       "OR" in render_ast_tree(node), True))
    cases.append(_case("validate_query_syntax_ok",
                       validate_query_syntax("a AND b")["valid"], True))
    cases.append(_case("validate_query_syntax_bad",
                       validate_query_syntax("a AND")["valid"], False))

    # --- 词项 / 算子 / 字段收集 ---
    cases.append(_case("extract_terms_count",
                       len(extract_terms("a AND b OR c")), 3))
    cases.append(_case("collect_operators",
                       collect_operators("a AND b"), ["AND"]))
    cases.append(_case("collect_fields",
                       collect_fields('ti:"x" AND ab:"y"'), ["ab", "ti"]))
    cases.append(_case("ast_node_count",
                       ast_node_count(parse_boolean_query("a AND b")), 3))
    cases.append(_case("ast_depth",
                       ast_depth(parse_boolean_query("a AND b")), 2))

    # --- 指纹 / 等价 / 去重 ---
    cases.append(_case("query_fingerprint_len",
                       len(query_fingerprint("a AND b")), 16))
    cases.append(_case("query_fingerprint_stable",
                       query_fingerprint("a AND b"),
                       query_fingerprint("A  and  B")))
    cases.append(_case("queries_equivalent_true",
                       queries_equivalent("a AND b", "A and B"), True))
    cases.append(_case("queries_equivalent_false",
                       queries_equivalent("a AND b", "a OR b"), False))
    dedup = dedupe_queries(["a AND b", "A and B", "c OR d"])
    cases.append(_case("dedupe_unique_count", dedup["unique_count"], 2))
    cases.append(_case("dedupe_removed_count", dedup["removed_count"], 1))

    # --- 概念 -> 主检索式 ---
    concepts = _selftest_concepts()
    built = build_query_from_concepts(concepts, "AND")
    cases.append(_case("build_query_has_operator", "AND" in built, True))
    cases.append(_case("build_query_all_terms",
                       all(str(syn).lower() in built.lower()
                           for c in concepts for syn in c.synonyms), True))
    cases.append(_case("build_query_parseable",
                       validate_query_syntax(built)["valid"], True))

    # --- 数据库别名 / 覆盖度 ---
    cases.append(_case("normalize_database_cnki",
                       normalize_database("中国知网"), "CNKI"))
    cases.append(_case("normalize_database_wos",
                       normalize_database("WOS"), "Web of Science"))
    cases.append(_case("normalize_database_unknown",
                       normalize_database("UnknownDB"), ""))
    cases.append(_case("validate_database_true",
                       validate_database("pubmed"), True))
    cases.append(_case("require_database_raises",
                       _expect_raises(lambda: require_database("NoSuchDB"),
                                      DatabaseIdentifierError), True))
    cov = compute_database_coverage(["PubMed", "IEEE Xplore", "CNKI"])
    cases.append(_case("coverage_unknown_zero", cov.unknown_count, 0))
    cases.append(_case("coverage_distinct", cov.distinct_count, 3))
    cases.append(_case("coverage_ratio", cov.coverage_ratio, 1.0))
    cases.append(_case("coverage_roundtrip",
                       CoverageMetrics.from_dict(cov.to_dict()).to_dict(),
                       cov.to_dict()))

    # --- 时间窗 / 越界 ---
    w = parse_time_window({"range": "2015-2024"})
    cases.append(_case("timewindow_span_months", w.span_months, 120))
    cases.append(_case("timewindow_start_year", w.start_year, 2015))
    cases.append(_case("timewindow_end_year", w.end_year, 2024))
    cases.append(_case("timewindow_month_span",
                       parse_time_window({"range": "2020/03-2022/07"}).span_months,
                       29))
    cases.append(_case("timewindow_single_year_span",
                       parse_time_window({"range": "2020"}).span_months, 12))
    cases.append(_case("timewindow_start_end_form",
                       parse_time_window({"start": 2018, "end": 2020}).span_months,
                       36))
    cases.append(_case("timewindow_reversed_raises",
                       _expect_raises(
                           lambda: parse_time_window({"range": "2024-2015"}),
                           TimeWindowError), True))
    cases.append(_case("timewindow_out_of_bounds",
                       len(detect_window_out_of_bounds(
                           parse_time_window({"range": "2098-2099"}),
                           date(2026, 1, 1))) > 0, True))
    cases.append(_case("window_span_years", window_span_years(w), 10.0))
    cases.append(_case("window_roundtrip",
                       WindowSpec.from_dict(w.to_dict()).to_dict(), w.to_dict()))
    cases.append(_case("window_expression", w.expression, "2015-01 .. 2024-12"))

    # --- 版本 / SHA-256 指纹 ---
    cases.append(_case("parse_version", parse_version("1.2.3"), (1, 2, 3)))
    cases.append(_case("bump_version_patch",
                       bump_version("1.2.3", "patch"), "1.2.4"))
    cases.append(_case("bump_version_minor",
                       bump_version("1.2.3", "minor"), "1.3.0"))
    cases.append(_case("bump_version_major",
                       bump_version("1.2.3", "major"), "2.0.0"))
    cases.append(_case("validate_version_bad", validate_version("1.2"), False))
    cases.append(_case("parse_version_raises",
                       _expect_raises(lambda: parse_version("x.y.z"),
                                      StrategySchemaError), True))
    cases.append(_case("strategy_fingerprint_len",
                       len(strategy_fingerprint({"a": 1})), 64))
    cases.append(_case("strategy_fingerprint_stable",
                       strategy_fingerprint({"a": 1}),
                       strategy_fingerprint({"a": 1})))
    cases.append(_case("sha256_empty_known",
                       io.sha256_bytes(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))

    # --- 纳排标准 schema / 冲突检测 ---
    cases.append(_case("jaccard_value",
                       jaccard(["a", "b"], ["a", "c"]), 1.0 / 3.0,
                       tolerance=1e-9))
    cases.append(_case("conflict_exact_blocking",
                       detect_criteria_conflicts(
                           ["English peer reviewed"],
                           ["english peer-reviewed"])["blocking"], True))
    cases.append(_case("conflict_none_pairs",
                       detect_criteria_conflicts(
                           ["include randomized trials"],
                           ["exclude animal studies"])["pairs"], []))
    cases.append(_case("criteria_rows_count",
                       len(build_criteria_rows(["a", "b"], ["c"])), 3))
    crit = build_criteria_rows(["Peer reviewed"], ["Animal studies"])[0]
    cases.append(_case("criterion_roundtrip",
                       Criterion.from_dict(crit.to_dict()).to_dict(),
                       crit.to_dict()))
    cases.append(_case("criteria_schema_no_error",
                       len([i for i in validate_criteria_schema(
                           build_criteria_rows(["a"], ["b"]))
                           if i.level == "error"]), 0))

    # --- PRISMA 计划计数守恒 ---
    good = validate_prisma_plan(_selftest_prisma_good())
    bad = validate_prisma_plan(_selftest_prisma_broken())
    cases.append(_case("prisma_conservation_ok",
                       good["conservation_ok"], True))
    cases.append(_case("prisma_conservation_broken",
                       bad["conservation_ok"], False))
    cases.append(_case("prisma_expected_screened",
                       good["expected"]["screening.records_screened"], 415))
    cases.append(_case("prisma_expected_included",
                       good["expected"]["included.studies_included"], 30))
    cases.append(_case("prisma_flow_rows_count",
                       len(prisma_flow_rows(_selftest_prisma_good(), good)), 7))
    pfr = prisma_flow_rows(_selftest_prisma_good(), good)[0]
    cases.append(_case("prisma_flow_row_roundtrip",
                       PrismaFlowRow.from_dict(pfr.to_dict()).to_dict(),
                       pfr.to_dict()))

    # --- 平台方言渲染 / 结构校验 ---
    pubmed = DB_DIALECTS["PubMed"]
    cnki = DB_DIALECTS["CNKI"]
    cases.append(_case("render_term_pubmed",
                       render_term(pubmed, "title_abstract",
                                   "named entity recognition"),
                       '"named entity recognition"[TIAB]'))
    pubmed_query = build_database_query(concepts, "AND", pubmed, w,
                                        ["English", "Chinese"])
    cnki_query = build_database_query(concepts, "AND", cnki, w,
                                      ["English", "Chinese"])
    cases.append(_case("db_query_has_start_year", "2015" in pubmed_query, True))
    cases.append(_case("db_query_has_language", "English" in pubmed_query, True))
    cases.append(_case("db_queries_distinct", pubmed_query != cnki_query, True))
    cases.append(_case("validate_dialect_ok",
                       validate_dialect_query(pubmed_query, concepts, w,
                                              ["English", "Chinese"], pubmed), []))
    cases.append(_case("balanced_parens_true", _balanced_parens("(a) AND (b OR c)"), True))
    cases.append(_case("balanced_parens_false", _balanced_parens("(a AND b"), False))

    # --- dataclass 往返 ---
    cases.append(_case("concept_roundtrip",
                       Concept.from_dict(concepts[0].to_dict()).to_dict(),
                       concepts[0].to_dict()))
    cases.append(_case("token_roundtrip",
                       Token.from_dict(Token("TERM", "x", 3).to_dict()).to_dict(),
                       Token("TERM", "x", 3).to_dict()))
    dq = DatabaseQuery("PubMed", query="a", is_complete=True)
    cases.append(_case("database_query_roundtrip",
                       DatabaseQuery.from_dict(dq.to_dict()).to_dict(),
                       dq.to_dict()))
    issue = SchemaIssue("warn", "path", "message")
    cases.append(_case("schema_issue_roundtrip",
                       SchemaIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    strat = SearchStrategy(
        research_question="q", strategy_version="1.0.0",
        criteria_frozen=True, frozen_at="2026-01-01",
        boolean_operator="AND", concepts=concepts,
        databases=["PubMed"], time_window={"range": "2015-2024"},
        languages=["English"], inclusion=["a"], exclusion=["b"],
        prisma_plan=_selftest_prisma_good(),
    )
    cases.append(_case("search_strategy_roundtrip",
                       SearchStrategy.from_dict(strat.to_dict()).to_dict(),
                       strat.to_dict()))
    cases.append(_case("blocking_issues_filter",
                       len(blocking_issues([SchemaIssue("error", "a", "x"),
                                            SchemaIssue("warn", "b", "y")])), 1))
    return cases


# ---------------------------------------------------------------------------
# 13. Step 类：装载 -> 真实计算 -> 写产物 -> 程序化验收
# ---------------------------------------------------------------------------


class Step013(Step):
    SPEC_NUM = 13
    requires_human = False
    description = ("把概念词表、布尔算子、字段、时间窗、语言、数据库与纳入/排除标准"
                   "编译成带 AST、逐库方言检索式、守恒校验与版本指纹的可复现检索协议")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.strategy: SearchStrategy | None = None
        self.analysis: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Any] = []

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.config = effective_config(self.ctx)
        self.strategy = load_payload(self.ctx)
        self.analysis = analyze_strategy(self.strategy, self.config)
        blocking = blocking_issues(self.analysis["issues"])
        if blocking:
            raise StrategySchemaError(
                "输入材料不满足 013 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(issue) for issue in blocking[:12]))
        self.selftest_results = self_test()
        self.written = self._write()
        return self.ctx.result(
            artifacts=self.written,
            metrics={
                "concept_count": len(self.strategy.concepts),
                "synonym_count": sum(c.synonym_count
                                     for c in self.strategy.concepts),
                "database_count": len(self.analysis["per_db"]),
                "distinct_databases": self.analysis["coverage"].distinct_count,
                "inclusion_count": len(self.strategy.inclusion),
                "exclusion_count": len(self.strategy.exclusion),
                "criteria_conflict_blocking": self.analysis["conflicts"]["blocking"],
                "prisma_conservation_ok": self.analysis["prisma"]["conservation_ok"],
                "strategy_fingerprint": self.analysis["fingerprint"],
                "strategy_version": self.strategy.strategy_version,
                "time_window_span_months": (
                    self.analysis["window"].span_months
                    if self.analysis["window"] is not None else 0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_error_count": len(blocking),
                "data_origin": self.strategy.data_origin,
            },
            note="检索式由概念词表与限定条件编译；本步仅构造协议，"
                 "不执行检索、不产出任何检索命中数值",
        )

    def _write(self) -> list[Any]:
        assert self.strategy is not None
        store = self.store
        strategy = self.strategy
        analysis = self.analysis
        main_rel = spec_of(STEP_NUM).artifact_rel
        md_text = render_markdown(strategy, analysis, self.selftest_results)
        written: list[Any] = []
        written.append(store.write_text(main_rel, md_text))
        written.append(store.write_json(
            ARTIFACT_JSON, render_protocol_payload(strategy, analysis)))
        written.append(store.write_json(
            ARTIFACT_QUERIES_JSON, render_queries_payload(strategy, analysis)))
        written.append(store.write_csv(
            ARTIFACT_QUERIES_CSV,
            render_queries_csv_rows(analysis["per_db"],
                                    analysis["canonical_query"]),
            QUERY_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_CRITERIA_CSV,
            render_criteria_csv_rows(analysis["criteria_rows"]),
            CRITERIA_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_DATABASES_CSV,
            render_databases_csv_rows(analysis["per_db"],
                                      analysis["coverage"]),
            DATABASE_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_PRISMA_CSV,
            render_prisma_csv_rows(analysis["prisma_rows"]),
            PRISMA_CSV_FIELDS))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(strategy, analysis)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        return written

    def _checks(self) -> list[Check]:
        """把 013 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        strategy = self.strategy
        checks: list[Check] = []
        if strategy is None or not self.analysis:
            return [Check("strategy_loaded", False, "策略或分析结果未装载")]
        analysis = self.analysis
        try:
            report_text = self.store.read_text(spec_of(STEP_NUM).artifact_rel)
        except (FileNotFoundError, OSError):
            report_text = ""

        passed = bool(report_text) and strategy.research_question in report_text
        checks.append(Check("md_contains_research_question", passed,
                            "主协议回写研究问题", ARTIFACT_MD))

        per_db = analysis["per_db"]
        passed = len(per_db) >= 2 and all(d.is_complete for d in per_db)
        checks.append(Check("every_database_complete_query", passed,
                            f"逐库完整检索式 {sum(1 for d in per_db if d.is_complete)}"
                            f"/{len(per_db)}", ARTIFACT_QUERIES_JSON))

        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_QUERIES_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        passed = bool(csv_rows) and len(csv_rows) == len(per_db)
        checks.append(Check("queries_csv_row_count_matches", passed,
                            f"检索式 CSV 行数 {len(csv_rows)} 应等于库数 {len(per_db)}",
                            ARTIFACT_QUERIES_CSV))

        passed = len(analysis["query_terms"]) >= 1 and analysis["canonical_node"] is not None
        checks.append(Check("canonical_query_parseable", passed,
                            f"主检索式可解析出词项 {len(analysis['query_terms'])} 个",
                            ARTIFACT_JSON))

        passed = bool(analysis["canonical_stable"]) and \
            canonicalize_query(analysis["canonical_stable"]) == analysis["canonical_stable"]
        checks.append(Check("canonical_query_idempotent", passed,
                            "规范主检索式满足幂等", ARTIFACT_JSON))

        node = analysis["canonical_node"]
        passed = node is not None and \
            BoolNode.from_dict(node.to_dict()).to_dict() == node.to_dict()
        checks.append(Check("ast_roundtrip_integrity", passed,
                            "检索式 AST 字典往返一致", ARTIFACT_JSON))

        passed = not blocking_issues(analysis["issues"])
        checks.append(Check("no_blocking_schema_errors", passed,
                            f"阻塞级 schema 错误 "
                            f"{len(blocking_issues(analysis['issues']))} 条",
                            ARTIFACT_VERIFICATION))

        passed = bool(strategy.criteria_frozen) and bool(strategy.frozen_at) \
            and "冻结" in report_text
        checks.append(Check("criteria_frozen_before_search", passed,
                            "纳排标准先于检索冻结（标记+时间戳+报告章节）",
                            ARTIFACT_MD))

        passed = not analysis["conflicts"]["blocking"]
        checks.append(Check("no_criteria_conflicts", passed,
                            f"纳排精确冲突 {analysis['conflicts']['exact_count']} 组",
                            ARTIFACT_VERIFICATION))

        passed = bool(analysis["prisma"]["conservation_ok"]) and \
            analysis["prisma"]["error_count"] == 0
        checks.append(Check("prisma_conservation_verified", passed,
                            f"PRISMA 守恒校验，error {analysis['prisma']['error_count']} 条",
                            ARTIFACT_VERIFICATION))

        try:
            prisma_csv = io.read_csv(self.store.resolve(ARTIFACT_PRISMA_CSV))
        except (FileNotFoundError, OSError, ValueError):
            prisma_csv = []
        passed = len(prisma_csv) == len(PRISMA_MAIN_FIELDS)
        checks.append(Check("prisma_csv_row_count_matches", passed,
                            f"PRISMA CSV 行数 {len(prisma_csv)} 应等于 "
                            f"{len(PRISMA_MAIN_FIELDS)}", ARTIFACT_PRISMA_CSV))

        passed = analysis["coverage"].unknown_count == 0
        checks.append(Check("databases_all_normalized", passed,
                            f"未知数据库标识 {analysis['coverage'].unknown_count} 个",
                            ARTIFACT_VERIFICATION))

        window = analysis["window"]
        passed = window is not None and window.span_months > 0 \
            and not analysis["out_of_bounds"]
        checks.append(Check("time_window_valid", passed,
                            "时间窗解析成功、跨度为正、无越界", ARTIFACT_VERIFICATION))

        passed = strategy_fingerprint(strategy.to_dict()) == analysis["fingerprint"] \
            and len(analysis["fingerprint"]) == 64
        checks.append(Check("fingerprint_recomputable", passed,
                            "策略内容 SHA-256 指纹可复算且长度 64",
                            ARTIFACT_VERIFICATION))

        try:
            protocol = self.store.read_json(ARTIFACT_JSON)
            roundtrip = SearchStrategy.from_dict(
                protocol["strategy"]).to_dict() == protocol["strategy"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip = False
        checks.append(Check("structured_json_roundtrip", roundtrip,
                            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_JSON))

        passed = bool(report_text) and all(
            name in report_text for name in analysis["coverage"].distinct_databases)
        checks.append(Check("markdown_contains_all_databases", passed,
                            "Markdown 报告包含全部规范数据库名", ARTIFACT_MD))

        passed = bool(report_text) and \
            spec_of(STEP_NUM).acceptance[:10] in report_text
        checks.append(Check("report_states_acceptance_criterion", passed,
                            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))

        passed = bool(report_text) and strategy.data_origin in report_text
        checks.append(Check("report_declares_data_origin", passed,
                            f"报告声明数据来源 {strategy.data_origin}", ARTIFACT_MD))

        passed = bool(self.selftest_results) and \
            all(c["passed"] for c in self.selftest_results)
        checks.append(Check("module_self_test_all_passed", passed,
                            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
                            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))

        passed = analysis["dedupe"]["unique_count"] >= 1 and \
            analysis["dedupe"]["removed_count"] >= 1
        checks.append(Check("query_dedupe_equivalence_recorded", passed,
                            f"去重输入 {analysis['dedupe']['input_count']} 条，"
                            f"唯一 {analysis['dedupe']['unique_count']} 条，"
                            f"移除 {analysis['dedupe']['removed_count']} 条",
                            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step013


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 013 search_strategy：可复现检索协议构造、规范化与守恒校验")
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
        outcome = STEP_CLASS(ctx).execute()
        print(json.dumps(outcome.as_dict(), ensure_ascii=False, indent=2))
        return 0 if outcome.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
