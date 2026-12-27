# -*- coding: utf-8 -*-
"""步骤 024/100 · review_synthesis（四段式综述综合）。

规格（唯一真实来源是项目根 ``steps_data.py``，本模块不复制一份"看起来一样"
的假规格）：
    职责  : 按「问题—共识—矛盾—空白」组织综述
    输入  : 019-023（可选上游） + 研究者按四段式录入的综述章节
    输出  : 综述地图 / 章节稿
    产物  : outputs/024_review_draft.md
    验收  : 四段结构齐全；不按作者罗列；每段可回溯到具体文献

本模块做一件真实、有限、可验证的软件工作：把研究者录入的「问题—共识—
矛盾—空白」四段式综述，变成**带 schema、带引用绑定、带可回溯校验、带极性
与强度标注、带主张去重聚类、带交叉引用一致性、带目录编号、带程序化验收**
的结构化章节稿。围绕三条验收标准，程序真实做以下计算：

    * 四段结构齐全：把四段键固化为 schema，逐段校验标题、正文、主张数、
      段落长度、主题覆盖度，并生成连续编号与目录；
    * 不按作者罗列：对每段正文计算「作者姓名密度」（作者姓氏提及 token 数 /
      段落 token 数）并识别「枚举句式」（分号并列的作者+报道动词句式、
      括号作者年份句式、et al. 句式、作者式小标题），任一超阈值即判违规；
    * 每段可回溯到具体文献：把每条主张的声明引用与正文内联引用标记一起
      绑定到输入文献库中的真实文献 ID，列出悬空引用；引用必须落在输入里
      真实存在的文献 ID 上，程序绝不生成文献条目。

它明确不做、也绝不伪装做的事：
    * 不替研究者撰写综述正文、不生成论断文字、不推断领域结论；
      章节标题、主题、主张文本、引用全部来自 ``inputs/024_input.json``。
    * 不编造文献。文献库 ``references`` 由输入提供；任何引用标识若不在
      该库中即判为悬空引用并阻塞，绝不补一条"看起来合理"的文献。
    * 不把"引用格式合法"说成"内容已核实"。本步只做标识符级绑定与结构
      校验，离线，不联网核对元数据。
    * 不替人工完成审阅。``requires_human = True``；录入状态（authorship）
      逐字段登记，程序把账本推进到结构化草稿，不把 drafted 改成 reviewed。
    * 不把自检合成数据冒充真实材料：selftest 模式的每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与 notice 声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外只用标准库；文本规范化、编辑距离、Jaro-Winkler、
Jaccard/余弦、作者密度、引用绑定、并查集聚类、覆盖度、目录生成、渲染与
自测均在本文件内联实现，可直接单跑：

    python 024_review_synthesis/s024_review_synthesis.py --self-test
    python 024_review_synthesis/s024_review_synthesis.py --selftest
    python -m research_agent run 024 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（024_review_synthesis/），不是 Python 包。
# 加入项目根，使 `python 024_review_synthesis/s024_review_synthesis.py` 独立
# 运行时仍能导入 research_agent 框架（照抄 001 的 sys.path 引导块）。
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

STEP_NUM = 24
SLUG = "review_synthesis"

# 主产物名严格取自步骤规格（spec_of(24).artifact_rel == "024_review_draft.md"），
# 避免"文档写一套、代码写另一套"的口径漂移。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel
ARTIFACT_STRUCTURE = "024_review_structure.json"
ARTIFACT_CLAIMS_CSV = "024_claims.csv"
ARTIFACT_CITATIONS_CSV = "024_citations.csv"
ARTIFACT_REFERENCES_CSV = "024_references.csv"
ARTIFACT_METRICS_JSON = "024_metrics.json"
ARTIFACT_SELFTEST = "024_self_test.json"
ARTIFACT_VERIFICATION = "024_verification.json"

INPUT_NAME = "024_input"

# 四段结构（严格按 SKILL.md 职责「问题—共识—矛盾—空白」）。
SECTION_QUESTION = "question"
SECTION_CONSENSUS = "consensus"
SECTION_CONTRADICTION = "contradiction"
SECTION_GAP = "gap"
REQUIRED_SECTIONS: tuple[str, ...] = (
    SECTION_QUESTION, SECTION_CONSENSUS, SECTION_CONTRADICTION, SECTION_GAP,
)
SECTION_TITLES: dict[str, str] = {
    SECTION_QUESTION: "研究问题与分析脉络",
    SECTION_CONSENSUS: "领域共识",
    SECTION_CONTRADICTION: "矛盾与分歧",
    SECTION_GAP: "研究空白",
}
SECTION_INDEX: dict[str, int] = {
    key: index for index, key in enumerate(REQUIRED_SECTIONS, 1)
}

# 证据极性 / 强度：允许枚举集合，均须能被 config_value 覆盖阈值。
POLARITIES: tuple[str, ...] = ("support", "contradict", "neutral", "mixed")
STRENGTHS: tuple[str, ...] = ("strong", "moderate", "weak")
POLARITY_SIGN: dict[str, float] = {
    "support": 1.0, "contradict": -1.0, "neutral": 0.0, "mixed": 0.0,
}
STRENGTH_RANK: dict[str, int] = {"strong": 3, "moderate": 2, "weak": 1}
AUTHORSHIP_STATUSES: tuple[str, ...] = ("drafted", "reviewed", "approved")
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

# 方法学默认阈值（effective_config 会用 payload.config 与 ctx.config_value
# 两级覆盖；这些是"缺省值"，不是任何研究结论数值）。
DEFAULT_MIN_CLAIM_CHARS = 10
DEFAULT_MIN_SECTION_CHARS = 60
DEFAULT_MIN_CLAIMS_PER_SECTION = 2
DEFAULT_MIN_REFERENCES = 4
DEFAULT_MIN_CITATIONS_PER_CLAIM = 1
DEFAULT_AUTHOR_DENSITY_MAX = 0.25
DEFAULT_AUTHOR_ENUMERATION_MAX = 1
DEFAULT_DEDUPE_SIMILARITY = 0.90
DEFAULT_CLUSTER_JACCARD = 0.45
DEFAULT_MIN_TOPIC_COVERAGE = 0.50
DEFAULT_CITATION_SPAN = 24
DEFAULT_TOC_ANCHOR_BASE = "sec"

# 编译期正则。
INLINE_CITATION_RE = re.compile(r"\[([^\[\]]{1,24})\]")
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
SENTENCE_SPLIT_RE = re.compile(r"[。；;！!？?\.]+")
SEMICOLON_RE = re.compile(r"[；;]")
AUTHOR_YEAR_RE = re.compile(
    r"\(([A-Z][a-z]+)(?:,\s*|\s+)((?:19|20)\d{2})\)")
ET_AL_RE = re.compile(r"\bet\s+al\.?", re.IGNORECASE)
CAPITALIZED_NAME_RE = re.compile(r"\b[A-Z][a-z]{2,}\b")
AUTHOR_HEADING_EN_RE = re.compile(
    r"^[A-Z][a-z]+(?:\s+[A-Z]\.?)?(?:\s+[A-Z][a-z]+)?\b.*\d{4}")
REPORTING_VERB_RE = re.compile(
    r"(?:指出|认为|发现|提出|报告|报道|主张|表明|observe|report|argue|"
    r"claim|show|find|suggest|state|note|describe)", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")

# 报道动词集合（供枚举句式识别的辅助判定，是语言线索不是科研结论）。
REPORTING_VERBS: tuple[str, ...] = (
    "指出", "认为", "发现", "提出", "报告", "报道", "主张", "表明",
    "observe", "report", "argue", "claim", "show", "find", "suggest",
    "state", "note", "describe",
)

_PUNCT_CHARS = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~，。、；：？！（）【】《》"
PUNCTUATION_TABLE = str.maketrans({c: " " for c in _PUNCT_CHARS})

# 主张指纹去停用词（中英混合），用于去重与聚类的文本规范化。
STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "that", "using", "based", "towards", "toward", "via", "study",
    "studies", "the", "their", "it", "its", "these", "those",
    "的", "与", "和", "及", "在", "对", "中", "基于", "研究", "一个",
    "被", "将", "把", "使", "让", "并", "或", "则", "而", "其", "该",
    "这", "那", "是", "有", "为", "以", "所", "也", "均", "各", "上",
    "下", "之间", "如何", "是否", "尚未", "得到", "给出", "来", "时",
})

# CSV 列定义（顺序固定，保证同输入产出字节级一致）。
CLAIM_CSV_FIELDS: tuple[str, ...] = (
    "section_key", "section_index", "claim_id", "topic", "polarity",
    "strength", "citation_count", "citations", "relates_to", "char_count",
    "cluster_id", "text",
)
CITATION_CSV_FIELDS: tuple[str, ...] = (
    "claim_id", "section_key", "ref_id", "source", "bound",
    "reference_title", "reference_year",
)
REFERENCE_CSV_FIELDS: tuple[str, ...] = (
    "id", "year", "title", "venue", "doi", "authors",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class SynthesisSchemaError(ValueError):
    """综述整体结构不合规（顶层字段、四段集合、文献库规模等）。"""


class SectionSchemaError(ValueError):
    """单个章节不合规（键、标题、主题、主张列表）。"""


class CitationBindingError(ValueError):
    """引用无法绑定到输入文献库中的真实文献 ID。"""


class AuthorListingError(ValueError):
    """章节被判定为按作者罗列（密度或枚举句式超阈值）。"""


class CrossReferenceError(ValueError):
    """共识—矛盾—空白之间的交叉引用指向不存在或错误段落的主张。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Reference:
    """输入文献库中的一条文献。

    ``id`` 是可回溯的稳定标识；正文内联引用标记与主张声明引用都必须落到
    某个真实存在的 ``id`` 上。程序不生成、不补全任何文献条目。
    """

    id: str
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int = 0
    venue: str = ""
    doi: str = ""

    def __post_init__(self) -> None:
        self.id = str(self.id).strip()
        self.title = str(self.title).strip()
        self.authors = [str(a).strip() for a in self.authors if str(a).strip()]
        self.year = int(self.year) if str(self.year).strip().isdigit() else 0
        self.venue = str(self.venue).strip()
        self.doi = str(self.doi).strip()

    @property
    def surnames(self) -> list[str]:
        """从作者串提取姓氏（末位词），供作者姓名密度检测使用。"""
        out: list[str] = []
        for author in self.authors:
            parts = WORD_PATTERN.findall(author)
            if parts:
                out.append(parts[-1].lower())
        return out

    @property
    def label(self) -> str:
        return "[" + self.id + "]"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "venue": self.venue,
            "doi": self.doi,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Reference":
        return cls(
            id=str(payload.get("id", "")),
            title=str(payload.get("title", "")),
            authors=list(payload.get("authors", [])),
            year=payload.get("year", 0),
            venue=str(payload.get("venue", "")),
            doi=str(payload.get("doi", "")),
        )


@dataclass
class Claim:
    """一条综述主张。

    ``citations`` 是声明的文献 ID 列表；``text`` 里的 ``[Rxx]`` 内联标记
    ``citation_markers`` 必须与声明引用一致，二者都会参与绑定校验。
    ``polarity`` / ``strength`` 是证据极性 / 强度标注，取固定枚举。
    ``relates_to`` 是交叉引用，指向其它段落中真实存在的主张 id。
    """

    id: str
    text: str = ""
    citations: list[str] = field(default_factory=list)
    polarity: str = "neutral"
    strength: str = "moderate"
    topic: str = ""
    relates_to: list[str] = field(default_factory=list)
    cluster_id: int = 0

    def __post_init__(self) -> None:
        self.id = str(self.id).strip()
        self.text = str(self.text).strip()
        self.citations = [str(c).strip() for c in self.citations
                          if str(c).strip()]
        self.polarity = str(self.polarity).strip().lower()
        self.strength = str(self.strength).strip().lower()
        self.topic = str(self.topic).strip()
        self.relates_to = [str(r).strip() for r in self.relates_to
                           if str(r).strip()]
        self.cluster_id = int(self.cluster_id)

    @property
    def char_count(self) -> int:
        return len(self.text)

    @property
    def normalized_text(self) -> str:
        return WHITESPACE_RE.sub(" ", self.text).strip().lower()

    @property
    def citation_markers(self) -> list[str]:
        """正文中 ``[...]`` 内联引用标记（去重保序）。"""
        seen: list[str] = []
        for raw in INLINE_CITATION_RE.findall(self.text):
            token = raw.strip()
            if token and token not in seen:
                seen.append(token)
        return seen

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "citations": list(self.citations),
            "polarity": self.polarity,
            "strength": self.strength,
            "topic": self.topic,
            "relates_to": list(self.relates_to),
            "cluster_id": self.cluster_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Claim":
        return cls(
            id=str(payload.get("id", "")),
            text=str(payload.get("text", "")),
            citations=list(payload.get("citations", [])),
            polarity=str(payload.get("polarity", "neutral")),
            strength=str(payload.get("strength", "moderate")),
            topic=str(payload.get("topic", "")),
            relates_to=list(payload.get("relates_to", [])),
            cluster_id=payload.get("cluster_id", 0),
        )


@dataclass
class Section:
    """四段式综述中的一段。"""

    key: str
    title: str = ""
    theme: list[str] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.key = str(self.key).strip()
        if self.key not in REQUIRED_SECTIONS:
            raise SectionSchemaError(
                f"非法章节键 {self.key!r}，允许 {list(REQUIRED_SECTIONS)}")
        self.title = str(self.title).strip()
        self.theme = [str(t).strip() for t in self.theme if str(t).strip()]
        self.claims = list(self.claims)

    @property
    def index(self) -> int:
        return SECTION_INDEX[self.key]

    @property
    def default_title(self) -> str:
        return SECTION_TITLES[self.key]

    @property
    def body_text(self) -> str:
        return " ".join(claim.text for claim in self.claims)

    @property
    def claim_count(self) -> int:
        return len(self.claims)

    @property
    def citation_count(self) -> int:
        return sum(len(claim.citations) for claim in self.claims)

    @property
    def distinct_topics(self) -> list[str]:
        seen: list[str] = []
        for claim in self.claims:
            if claim.topic and claim.topic not in seen:
                seen.append(claim.topic)
        return seen

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "theme": list(self.theme),
            "claims": [claim.to_dict() for claim in self.claims],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Section":
        claims = [Claim.from_dict(c) for c in payload.get("claims", [])]
        return cls(
            key=str(payload.get("key", "")),
            title=str(payload.get("title", "")),
            theme=list(payload.get("theme", [])),
            claims=claims,
        )


@dataclass
class ValidationIssue:
    """一条校验问题：级别 + 机器码 + 定位 + 说明。"""

    level: str = SEVERITY_WARNING
    code: str = ""
    path: str = ""
    message: str = ""

    def __post_init__(self) -> None:
        self.level = str(self.level).strip()
        self.code = str(self.code).strip()
        self.path = str(self.path).strip()
        self.message = str(self.message).strip()

    @property
    def is_error(self) -> bool:
        return self.level == SEVERITY_ERROR

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ValidationIssue":
        return cls(
            level=str(payload.get("level", SEVERITY_WARNING)),
            code=str(payload.get("code", "")),
            path=str(payload.get("path", "")),
            message=str(payload.get("message", "")),
        )


@dataclass
class CitationBinding:
    """一条主张的引用绑定结果。

    ``declared`` 是主张声明的文献 ID；``inline`` 是正文中 ``[Rxx]`` 标记；
    ``bound`` 是二者并集中真实落在输入文献库里的 ID；``dangling`` 是未在
    文献库中找到的 ID（悬空引用）。``consistent`` 表示声明与内联标记一致，
    ``traceable`` 表示至少有一个已绑定引用且无悬空引用。
    """

    claim_id: str = ""
    section_key: str = ""
    declared: list[str] = field(default_factory=list)
    inline: list[str] = field(default_factory=list)
    bound: list[str] = field(default_factory=list)
    dangling: list[str] = field(default_factory=list)
    consistent: bool = True
    traceable: bool = True

    def __post_init__(self) -> None:
        self.claim_id = str(self.claim_id).strip()
        self.section_key = str(self.section_key).strip()
        self.declared = [str(x).strip() for x in self.declared if str(x).strip()]
        self.inline = [str(x).strip() for x in self.inline if str(x).strip()]
        self.bound = [str(x).strip() for x in self.bound if str(x).strip()]
        self.dangling = [str(x).strip() for x in self.dangling if str(x).strip()]
        self.consistent = bool(self.consistent)
        self.traceable = bool(self.traceable)

    @property
    def bound_count(self) -> int:
        return len(self.bound)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "section_key": self.section_key,
            "declared": list(self.declared),
            "inline": list(self.inline),
            "bound": list(self.bound),
            "dangling": list(self.dangling),
            "consistent": self.consistent,
            "traceable": self.traceable,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CitationBinding":
        return cls(
            claim_id=str(payload.get("claim_id", "")),
            section_key=str(payload.get("section_key", "")),
            declared=list(payload.get("declared", [])),
            inline=list(payload.get("inline", [])),
            bound=list(payload.get("bound", [])),
            dangling=list(payload.get("dangling", [])),
            consistent=bool(payload.get("consistent", True)),
            traceable=bool(payload.get("traceable", True)),
        )


@dataclass
class ClaimCluster:
    """主张聚类的一个簇（按 token Jaccard 阈值的确定性贪心聚类）。"""

    cluster_id: int = 0
    claim_ids: list[str] = field(default_factory=list)
    section_keys: list[str] = field(default_factory=list)
    size: int = 0
    centroid_term: str = ""
    representative_id: str = ""

    def __post_init__(self) -> None:
        self.cluster_id = int(self.cluster_id)
        self.claim_ids = [str(x) for x in self.claim_ids]
        self.section_keys = [str(x) for x in self.section_keys]
        self.size = int(self.size)
        self.centroid_term = str(self.centroid_term)
        self.representative_id = str(self.representative_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "claim_ids": list(self.claim_ids),
            "section_keys": list(self.section_keys),
            "size": self.size,
            "centroid_term": self.centroid_term,
            "representative_id": self.representative_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimCluster":
        return cls(
            cluster_id=payload.get("cluster_id", 0),
            claim_ids=list(payload.get("claim_ids", [])),
            section_keys=list(payload.get("section_keys", [])),
            size=payload.get("size", 0),
            centroid_term=str(payload.get("centroid_term", "")),
            representative_id=str(payload.get("representative_id", "")),
        )


@dataclass
class SectionMetrics:
    """一段综述的可复算指标：长度、作者密度、主题覆盖、极性/强度均值。"""

    section_key: str = ""
    section_index: int = 0
    char_count: int = 0
    token_count: int = 0
    sentence_count: int = 0
    claim_count: int = 0
    citation_count: int = 0
    author_mention_count: int = 0
    author_density: float = 0.0
    enumeration_count: int = 0
    author_heading_flag: bool = False
    is_author_listing: bool = False
    topic_coverage: float = 0.0
    theme_terms_hit: int = 0
    theme_terms_total: int = 0
    distinct_topics: int = 0
    mean_polarity_score: float = 0.0
    mean_strength_rank: float = 0.0

    def __post_init__(self) -> None:
        self.section_key = str(self.section_key)
        self.section_index = int(self.section_index)
        self.char_count = int(self.char_count)
        self.token_count = int(self.token_count)
        self.sentence_count = int(self.sentence_count)
        self.claim_count = int(self.claim_count)
        self.citation_count = int(self.citation_count)
        self.author_mention_count = int(self.author_mention_count)
        self.author_density = float(self.author_density)
        self.enumeration_count = int(self.enumeration_count)
        self.author_heading_flag = bool(self.author_heading_flag)
        self.is_author_listing = bool(self.is_author_listing)
        self.topic_coverage = float(self.topic_coverage)
        self.theme_terms_hit = int(self.theme_terms_hit)
        self.theme_terms_total = int(self.theme_terms_total)
        self.distinct_topics = int(self.distinct_topics)
        self.mean_polarity_score = float(self.mean_polarity_score)
        self.mean_strength_rank = float(self.mean_strength_rank)

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_key": self.section_key,
            "section_index": self.section_index,
            "char_count": self.char_count,
            "token_count": self.token_count,
            "sentence_count": self.sentence_count,
            "claim_count": self.claim_count,
            "citation_count": self.citation_count,
            "author_mention_count": self.author_mention_count,
            "author_density": self.author_density,
            "enumeration_count": self.enumeration_count,
            "author_heading_flag": self.author_heading_flag,
            "is_author_listing": self.is_author_listing,
            "topic_coverage": self.topic_coverage,
            "theme_terms_hit": self.theme_terms_hit,
            "theme_terms_total": self.theme_terms_total,
            "distinct_topics": self.distinct_topics,
            "mean_polarity_score": self.mean_polarity_score,
            "mean_strength_rank": self.mean_strength_rank,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SectionMetrics":
        return cls(
            section_key=str(payload.get("section_key", "")),
            section_index=payload.get("section_index", 0),
            char_count=payload.get("char_count", 0),
            token_count=payload.get("token_count", 0),
            sentence_count=payload.get("sentence_count", 0),
            claim_count=payload.get("claim_count", 0),
            citation_count=payload.get("citation_count", 0),
            author_mention_count=payload.get("author_mention_count", 0),
            author_density=payload.get("author_density", 0.0),
            enumeration_count=payload.get("enumeration_count", 0),
            author_heading_flag=bool(payload.get("author_heading_flag", False)),
            is_author_listing=bool(payload.get("is_author_listing", False)),
            topic_coverage=payload.get("topic_coverage", 0.0),
            theme_terms_hit=payload.get("theme_terms_hit", 0),
            theme_terms_total=payload.get("theme_terms_total", 0),
            distinct_topics=payload.get("distinct_topics", 0),
            mean_polarity_score=payload.get("mean_polarity_score", 0.0),
            mean_strength_rank=payload.get("mean_strength_rank", 0.0),
        )


@dataclass
class ReviewSynthesis:
    """综述整体：文献库 + 四段 + 录入状态 + 数据血缘。"""

    project_title: str = ""
    form_version: str = ""
    notice: str = ""
    data_origin: str = ""
    generated_at: str = ""
    authorship: dict[str, Any] = field(default_factory=dict)
    config_overrides: dict[str, Any] = field(default_factory=dict)
    references: list[Reference] = field(default_factory=list)
    sections: dict[str, Section] = field(default_factory=dict)
    upstream_present: list[int] = field(default_factory=list)

    @property
    def known_reference_ids(self) -> list[str]:
        return [ref.id for ref in self.references]

    @property
    def reference_by_id(self) -> dict[str, Reference]:
        return {ref.id: ref for ref in self.references}

    @property
    def all_surnames(self) -> list[str]:
        out: list[str] = []
        for ref in self.references:
            out.extend(ref.surnames)
        return out

    @property
    def all_claims(self) -> list[tuple[str, Claim]]:
        pairs: list[tuple[str, Claim]] = []
        for key in REQUIRED_SECTIONS:
            section = self.sections.get(key)
            if section is None:
                continue
            for claim in section.claims:
                pairs.append((key, claim))
        return pairs

    @property
    def total_claims(self) -> int:
        return len(self.all_claims)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "form_version": self.form_version,
            "notice": self.notice,
            "data_origin": self.data_origin,
            "generated_at": self.generated_at,
            "authorship": dict(self.authorship),
            "config_overrides": dict(self.config_overrides),
            "references": [ref.to_dict() for ref in self.references],
            "sections": {key: sec.to_dict()
                         for key, sec in self.sections.items()},
            "upstream_present": list(self.upstream_present),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewSynthesis":
        references = [Reference.from_dict(r)
                      for r in payload.get("references", [])]
        sections = {str(k): Section.from_dict(v)
                    for k, v in payload.get("sections", {}).items()}
        return cls(
            project_title=str(payload.get("project_title", "")),
            form_version=str(payload.get("form_version", "")),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            generated_at=str(payload.get("generated_at", "")),
            authorship=dict(payload.get("authorship", {})),
            config_overrides=dict(payload.get("config_overrides", {})),
            references=references,
            sections=sections,
            upstream_present=[int(x) for x in
                              payload.get("upstream_present", [])],
        )


# ---------------------------------------------------------------------------
# 3. 基础文本 / 数值算法（全部在本文件内联实现，只用标准库）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解并丢弃组合符，用于跨语种文本规范化。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: str) -> list[str]:
    """中英混合分词：连续 ASCII 字母数字成词，CJK 逐字成 token。"""
    lowered = str(text).lower()
    tokens: list[str] = []
    buffer: list[str] = []
    for char in lowered:
        if CJK_CHAR_RE.match(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum() or char == "_":
            buffer.append(char)
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return tokens


def slugify(text: str, *, max_length: int = 48) -> str:
    """把标题转成目录锚点用的稳定短标识。"""
    folded = fold_unicode(str(text)).lower()
    parts = WORD_PATTERN.findall(folded)
    slug = "-".join(parts)
    if CJK_CHAR_RE.search(folded):
        cjk = "".join(ch for ch in folded if CJK_CHAR_RE.match(ch))
        slug = (slug + "-" + cjk) if slug else cjk
    cleaned = "".join(ch if ch.isalnum() or ch == "-" else "-"
                      for ch in slug)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return cleaned[:max_length] or "section"


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（插入/删除/替换代价均为 1）。"""
    a, b = str(left), str(right)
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
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度：1 - dist / max(len)。"""
    a, b = str(left), str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def jaro_similarity(left: str, right: str) -> float:
    """Jaro 相似度（供跨语种短文本近重复判断的数值内核）。"""
    s1, s2 = str(left), str(right)
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    if len1 == 0 or len2 == 0:
        return 0.0
    match_distance = max(len1, len2) // 2 - 1
    if match_distance < 0:
        match_distance = 0
    matched1 = [False] * len1
    matched2 = [False] * len2
    matches = 0
    for i in range(len1):
        start = max(0, i - match_distance)
        end = min(i + match_distance + 1, len2)
        for j in range(start, end):
            if matched2[j] or s1[i] != s2[j]:
                continue
            matched1[i] = True
            matched2[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    transpositions = 0
    pointer = 0
    for i in range(len1):
        if not matched1[i]:
            continue
        while not matched2[pointer]:
            pointer += 1
        if s1[i] != s2[pointer]:
            transpositions += 1
        pointer += 1
    transpositions //= 2
    return (matches / len1 + matches / len2
            + (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对公共前缀加权，前缀上限 4。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for ca, cb in zip(str(left), str(right)):
        if ca != cb or prefix >= 4:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_set(text: str) -> set[str]:
    """去停用词后的 token 集合，用于 Jaccard。"""
    return {t for t in tokenize(text) if t not in STOPWORDS and len(t) > 0}


def token_jaccard(left: str, right: str) -> float:
    """两个文本的 token 集合 Jaccard 相似度。"""
    set_a, set_b = token_set(left), token_set(right)
    if not set_a and not set_b:
        return 1.0
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def term_frequency(text: str) -> dict[str, int]:
    """词频向量（去停用词），供余弦相似度使用。"""
    vector: dict[str, int] = {}
    for token in tokenize(text):
        if token in STOPWORDS or not token:
            continue
        vector[token] = vector.get(token, 0) + 1
    return vector


def cosine_similarity(vec_a: Mapping[str, float],
                      vec_b: Mapping[str, float]) -> float:
    """两个稀疏词频向量的余弦相似度。"""
    keys = set(vec_a) | set(vec_b)
    if not keys:
        return 0.0
    dot = sum(float(vec_a.get(k, 0)) * float(vec_b.get(k, 0)) for k in keys)
    norm_a = math.sqrt(sum(float(v) ** 2 for v in vec_a.values()))
    norm_b = math.sqrt(sum(float(v) ** 2 for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值百分位数（p 取 0..1）；供分布汇总与自测参考值使用。"""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if p <= 0.0:
        return ordered[0]
    if p >= 1.0:
        return ordered[-1]
    position = (len(ordered) - 1) * p
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def remove_inline_citations(text: str) -> str:
    """去掉 ``[Rxx]`` 内联引用标记，保留其余文本用于内容相似度。"""
    return INLINE_CITATION_RE.sub(" ", str(text))


def normalize_claim_text(text: str) -> str:
    """主张文本规范化：去引用标记、标点转空格、折叠空白、小写。"""
    stripped = remove_inline_citations(str(text))
    translated = stripped.translate(PUNCTUATION_TABLE)
    return normalize_whitespace(fold_unicode(translated).lower())


def claim_fingerprint(text: str) -> str:
    """主张内容指纹：规范化后去停用词 token 集合的排序拼接。

    指纹相等 = 内容级精确重复；近重复另由 normalized_similarity 判定。
    """
    tokens = sorted({t for t in tokenize(normalize_claim_text(text))
                     if t not in STOPWORDS})
    return "|".join(tokens)


# 子句切分（不含分号）：用于枚举句式识别，保留分号作为并列线索。
CLAUSE_SPLIT_RE = re.compile(r"[。！!？?\.\n]+")

# 交叉引用允许的目标段落：矛盾针对共识，空白针对矛盾或共识。
CROSS_REF_TARGETS: dict[str, frozenset[str]] = {
    SECTION_CONTRADICTION: frozenset({SECTION_CONSENSUS}),
    SECTION_GAP: frozenset({SECTION_CONTRADICTION, SECTION_CONSENSUS}),
}


# ---------------------------------------------------------------------------
# 4. 按作者罗列检测：作者姓名密度 + 枚举句式 + 作者式小标题
# ---------------------------------------------------------------------------


def detect_author_mentions(text: str, surnames: Sequence[str]) -> list[str]:
    """返回正文中命中的作者姓氏（去重、稳定排序）。

    姓氏来自输入文献库 ``references.authors``，程序不凭空猜姓名。
    """
    lowered = str(text).lower()
    candidates = {str(s).lower() for s in surnames if len(str(s)) >= 3}
    hits = [s for s in sorted(candidates) if s in lowered]
    for surname, _year in AUTHOR_YEAR_RE.findall(str(text)):
        token = surname.lower()
        if token not in hits:
            hits.append(token)
    return sorted(hits)


def count_author_mentions(text: str, surnames: Sequence[str]) -> int:
    """段落中作者姓名提及次数（供密度分子）。"""
    lowered = str(text).lower()
    candidates = {str(s).lower() for s in surnames if len(str(s)) >= 3}
    count = sum(lowered.count(s) for s in candidates)
    count += len(AUTHOR_YEAR_RE.findall(str(text)))
    count += len(ET_AL_RE.findall(str(text)))
    return count


def detect_author_year_citations(text: str) -> list[tuple[str, str]]:
    """括号作者年份句式 ``(Surname, 2020)`` 命中列表。"""
    return [(str(name), str(year))
            for name, year in AUTHOR_YEAR_RE.findall(str(text))]


def detect_enumeration_sentences(text: str,
                                 surnames: Sequence[str]) -> list[str]:
    """识别"按作者逐条罗列"的枚举句式，返回命中子句。

    线索：作者姓氏 / 括号作者年份 / et al. / 报道动词；分号并列或
    多个作者-年份并列时判为枚举。综述若通篇是"X 指出…；Y 认为…"，
    即可被此函数稳定命中。
    """
    candidate_surnames = {str(s).lower() for s in surnames
                          if len(str(s)) >= 3}
    hits: list[str] = []
    for clause in CLAUSE_SPLIT_RE.split(str(text)):
        if not clause.strip():
            continue
        lowered = clause.lower()
        name_hits = sum(1 for s in candidate_surnames if s in lowered)
        year_hits = len(AUTHOR_YEAR_RE.findall(clause))
        et_hits = len(ET_AL_RE.findall(clause))
        verb_hits = len(REPORTING_VERB_RE.findall(clause))
        signals = name_hits + year_hits + et_hits
        has_semicolon = bool(SEMICOLON_RE.search(clause))
        enumerated = (
            (has_semicolon and signals >= 2 and verb_hits >= 1)
            or (signals >= 3 and verb_hits >= 1)
            or (year_hits + et_hits >= 2 and verb_hits >= 1)
        )
        if enumerated:
            hits.append(clause.strip())
    return hits


def author_density(text: str, surnames: Sequence[str]) -> float:
    """作者姓名密度 = 作者提及次数 / 段落 token 数。"""
    tokens = tokenize(text)
    if not tokens:
        return 0.0
    return count_author_mentions(text, surnames) / len(tokens)


def is_author_heading(title: str) -> bool:
    """章节标题是否疑似"作者 + 年份"式罗列小标题。"""
    raw = str(title).strip()
    if not raw:
        return False
    if AUTHOR_HEADING_EN_RE.match(raw):
        return bool(re.search(r"(19|20)\d{2}", raw))
    if AUTHOR_YEAR_RE.search(raw):
        return True
    cn_heading = re.match(r"^[\u4e00-\u9fff]{2,4}\s*(?:19|20)\d{2}", raw)
    return cn_heading is not None


def author_listing_signals(section: Section, surnames: Sequence[str],
                           config: Mapping[str, Any]) -> dict[str, Any]:
    """汇总一段的全部"按作者罗列"信号，结果可 JSON 序列化。"""
    body = section.body_text
    density = author_density(body, surnames)
    density_max = float(config["author_density_max"])
    enumeration_max = int(config["author_enumeration_max"])
    author_year_hits = len(detect_author_year_citations(body))
    et_hits = len(ET_AL_RE.findall(body))
    enumeration = detect_enumeration_sentences(body, surnames)
    heading = is_author_heading(section.title)
    density_exceeded = density > density_max
    enumeration_exceeded = len(enumeration) >= enumeration_max \
        and len(enumeration) > 0
    flagged = (density_exceeded or enumeration_exceeded or heading
               or author_year_hits >= 2)
    return {
        "section_key": section.key,
        "token_count": len(tokenize(body)),
        "author_mention_count": count_author_mentions(body, surnames),
        "author_density": round(density, 6),
        "author_year_hits": author_year_hits,
        "et_al_hits": et_hits,
        "enumeration_count": len(enumeration),
        "enumeration_samples": enumeration[:3],
        "author_heading_flag": heading,
        "density_exceeded": density_exceeded,
        "enumeration_exceeded": enumeration_exceeded,
        "is_author_listing": bool(flagged),
    }


def is_author_listing(section: Section, surnames: Sequence[str],
                      config: Mapping[str, Any]) -> bool:
    """按作者罗列综合判定（供验收断言直接调用）。"""
    return bool(author_listing_signals(section, surnames, config)
                ["is_author_listing"])


# ---------------------------------------------------------------------------
# 5. 引用绑定与可回溯性：引用必须落在输入里真实存在的文献 ID
# ---------------------------------------------------------------------------


def extract_inline_citation_markers(text: str) -> list[str]:
    """正文中 ``[...]`` 内联引用标记，去重保序。"""
    seen: list[str] = []
    for raw in INLINE_CITATION_RE.findall(str(text)):
        token = raw.strip()
        if token and token not in seen:
            seen.append(token)
    return seen


def bind_claim_citations(claim: Claim, section_key: str,
                         known_ids: Sequence[str]) -> CitationBinding:
    """把一条主张的声明引用与内联标记一起绑定到真实文献 ID。

    ``dangling`` 非空 => 存在引用未落在输入文献库，属"编造/悬空引用"。
    ``consistent`` 要求声明引用集合与内联标记集合一致，避免"正文写了
    一个引用但声明里没有"或反之造成不可回溯。
    """
    declared = list(claim.citations)
    inline = extract_inline_citation_markers(claim.text)
    combined: list[str] = []
    for ref in declared + inline:
        if ref not in combined:
            combined.append(ref)
    known = set(known_ids)
    bound = [ref for ref in combined if ref in known]
    dangling = [ref for ref in combined if ref not in known]
    consistent = set(declared) == set(inline)
    traceable = bool(bound) and not dangling and consistent
    return CitationBinding(
        claim_id=claim.id, section_key=section_key,
        declared=declared, inline=inline, bound=bound,
        dangling=dangling, consistent=consistent, traceable=traceable,
    )


def bind_all_citations(synthesis: ReviewSynthesis) -> list[CitationBinding]:
    """对全文每条主张做引用绑定。"""
    known = synthesis.known_reference_ids
    return [bind_claim_citations(claim, key, known)
            for key, claim in synthesis.all_claims]


def dangling_citation_ids(bindings: Sequence[CitationBinding]) -> list[str]:
    """汇总全部悬空引用（去重保序）。"""
    out: list[str] = []
    for binding in bindings:
        for ref in binding.dangling:
            if ref not in out:
                out.append(ref)
    return out


def validate_references(synthesis: ReviewSynthesis,
                        config: Mapping[str, Any]) -> list[ValidationIssue]:
    """文献库自身校验：非空、ID 唯一、数量达标、DOI 格式（若给出）。"""
    issues: list[ValidationIssue] = []
    ids = synthesis.known_reference_ids
    if len(ids) < int(config["min_references"]):
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "too_few_references", "references",
            f"文献库仅 {len(ids)} 条，要求 >= {config['min_references']}"))
    seen: set[str] = set()
    for ref in synthesis.references:
        if not ref.id:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "empty_reference_id", "references",
                "存在空文献 ID"))
        elif ref.id in seen:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "duplicate_reference_id",
                f"references/{ref.id}", f"文献 ID 重复：{ref.id}"))
        seen.add(ref.id)
        if ref.doi and not DOI_PATTERN.match(ref.doi):
            issues.append(ValidationIssue(
                SEVERITY_WARNING, "doi_format", f"references/{ref.id}/doi",
                f"DOI 未通过本地格式规则：{ref.doi}"))
    return issues


def validate_traceability(bindings: Sequence[CitationBinding],
                          config: Mapping[str, Any]) -> list[ValidationIssue]:
    """把"每段可回溯到具体文献"转成逐条真实断言。"""
    issues: list[ValidationIssue] = []
    min_cites = int(config["min_citations_per_claim"])
    for binding in bindings:
        path = f"{binding.section_key}/{binding.claim_id}"
        if binding.dangling:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "dangling_citation", path,
                "引用未落在输入文献库：" + ", ".join(binding.dangling)))
        if not binding.consistent:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "inconsistent_citation", path,
                f"声明引用 {binding.declared} 与内联标记 {binding.inline} 不一致"))
        if binding.bound_count < min_cites:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "insufficient_citation", path,
                f"已绑定引用 {binding.bound_count} 条，要求 >= {min_cites}"))
    return issues


# ---------------------------------------------------------------------------
# 6. 主张去重与聚类
# ---------------------------------------------------------------------------


def find_near_duplicate_pairs(claims: Sequence[Claim],
                              threshold: float) -> list[dict[str, Any]]:
    """两两比较主张：精确指纹相同或规范化文本相似度 >= 阈值即记为近重复。"""
    normalized = [normalize_claim_text(c.text) for c in claims]
    fingerprints = [claim_fingerprint(c.text) for c in claims]
    pairs: list[dict[str, Any]] = []
    for i in range(len(claims)):
        for j in range(i + 1, len(claims)):
            exact = bool(fingerprints[i]) and fingerprints[i] == fingerprints[j]
            similarity = normalized_similarity(normalized[i], normalized[j])
            if exact or similarity >= threshold:
                pairs.append({
                    "left": claims[i].id,
                    "right": claims[j].id,
                    "similarity": round(similarity, 6),
                    "exact": exact,
                })
    return pairs


def deduplicate_claims(claims: Sequence[Claim],
                       threshold: float) -> tuple[list[Claim], list[dict[str, Any]]]:
    """确定性去重：近重复对中保留 id 字典序较小者，移除另一个。

    返回 (保留列表, 移除记录)。移除记录用于 verification 产物，如实说明
    哪些主张被合并，不静默丢弃。
    """
    pairs = find_near_duplicate_pairs(claims, threshold)
    drop_to_keep: dict[str, str] = {}
    for pair in pairs:
        keep, drop = sorted([pair["left"], pair["right"]])
        if drop not in drop_to_keep:
            drop_to_keep[drop] = keep
    kept = [c for c in claims if c.id not in drop_to_keep]
    removed = [
        {"claim_id": c.id, "duplicate_of": drop_to_keep[c.id],
         "reason": "near_duplicate_or_exact_fingerprint"}
        for c in claims if c.id in drop_to_keep
    ]
    return kept, removed


def cluster_claims(pairs: Sequence[tuple[str, Claim]],
                   jaccard_threshold: float) -> list[ClaimCluster]:
    """按 token Jaccard 连通分量对主张确定性聚类（并查集实现）。"""
    size = len(pairs)
    parent = list(range(size))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left: int, right: int) -> None:
        root_a, root_b = find(left), find(right)
        if root_a != root_b:
            parent[root_b] = root_a

    for i in range(size):
        for j in range(i + 1, size):
            if token_jaccard(pairs[i][1].text, pairs[j][1].text) \
                    >= jaccard_threshold:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for index in range(size):
        groups.setdefault(find(index), []).append(index)

    clusters: list[ClaimCluster] = []
    for cluster_id, root in enumerate(sorted(groups), 1):
        members = groups[root]
        claim_ids = [pairs[m][1].id for m in members]
        section_keys = sorted({pairs[m][0] for m in members})
        frequencies: dict[str, int] = {}
        for member in members:
            for token, count in term_frequency(
                    pairs[member][1].text).items():
                frequencies[token] = frequencies.get(token, 0) + count
        centroid = max(frequencies, key=lambda k: (frequencies[k], k)) \
            if frequencies else ""
        clusters.append(ClaimCluster(
            cluster_id=cluster_id, claim_ids=claim_ids,
            section_keys=section_keys, size=len(members),
            centroid_term=centroid, representative_id=claim_ids[0],
        ))
    return clusters


def assign_cluster_ids(clusters: Sequence[ClaimCluster],
                       claims: Sequence[Claim]) -> dict[str, int]:
    """把聚类编号写回主张对象（原地设置 cluster_id），返回 id→簇 映射。"""
    mapping: dict[str, int] = {}
    for cluster in clusters:
        for claim_id in cluster.claim_ids:
            mapping[claim_id] = cluster.cluster_id
    for claim in claims:
        claim.cluster_id = mapping.get(claim.id, 0)
    return mapping


# ---------------------------------------------------------------------------
# 7. 极性/强度、交叉引用、段落长度、主题覆盖、章节编号与目录
# ---------------------------------------------------------------------------


def validate_annotations(synthesis: ReviewSynthesis) -> list[ValidationIssue]:
    """证据极性/强度标注的合法性与段落语义一致性。"""
    issues: list[ValidationIssue] = []
    for key, claim in synthesis.all_claims:
        path = f"{key}/{claim.id}"
        if claim.polarity not in POLARITIES:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "invalid_polarity", path,
                f"极性 {claim.polarity!r} 不在 {list(POLARITIES)}"))
        if claim.strength not in STRENGTHS:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "invalid_strength", path,
                f"强度 {claim.strength!r} 不在 {list(STRENGTHS)}"))
        if not claim.topic:
            issues.append(ValidationIssue(
                SEVERITY_WARNING, "missing_topic", path, "主张未标注主题"))
    consensus = synthesis.sections.get(SECTION_CONSENSUS)
    if consensus is not None and consensus.claims:
        if not any(c.polarity == "support" for c in consensus.claims):
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "consensus_without_support",
                SECTION_CONSENSUS, "共识段未含 support 极性主张"))
    contradiction = synthesis.sections.get(SECTION_CONTRADICTION)
    if contradiction is not None and contradiction.claims:
        if not any(c.polarity in ("contradict", "mixed")
                   for c in contradiction.claims):
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "contradiction_without_conflict",
                SECTION_CONTRADICTION, "矛盾段未含 contradict/mixed 极性主张"))
    return issues


def polarity_distribution(synthesis: ReviewSynthesis) -> dict[str, Any]:
    """全局与分段的极性/强度计数分布（真实统计，不写死结果）。"""
    global_polarity = {p: 0 for p in POLARITIES}
    global_strength = {s: 0 for s in STRENGTHS}
    per_section: dict[str, dict[str, Any]] = {}
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        local_polarity = {p: 0 for p in POLARITIES}
        local_strength = {s: 0 for s in STRENGTHS}
        for claim in section.claims:
            if claim.polarity in global_polarity:
                global_polarity[claim.polarity] += 1
                local_polarity[claim.polarity] += 1
            if claim.strength in global_strength:
                global_strength[claim.strength] += 1
                local_strength[claim.strength] += 1
        per_section[key] = {
            "polarity": local_polarity, "strength": local_strength,
            "claim_count": section.claim_count,
        }
    return {
        "global_polarity": global_polarity,
        "global_strength": global_strength,
        "per_section": per_section,
        "polarity_sign": dict(POLARITY_SIGN),
        "strength_rank": dict(STRENGTH_RANK),
    }


def cross_reference_consistency(
        synthesis: ReviewSynthesis) -> tuple[list[ValidationIssue],
                                            list[dict[str, Any]]]:
    """共识—矛盾—空白交叉引用一致性：目标真实存在且指向允许段落。"""
    claim_index: dict[str, tuple[str, Claim]] = {
        claim.id: (key, claim) for key, claim in synthesis.all_claims
    }
    issues: list[ValidationIssue] = []
    edges: list[dict[str, Any]] = []
    for key, claim in synthesis.all_claims:
        for target in claim.relates_to:
            path = f"{key}/{claim.id}->{target}"
            if target not in claim_index:
                issues.append(ValidationIssue(
                    SEVERITY_ERROR, "dangling_cross_reference", path,
                    f"交叉引用目标主张 {target} 不存在"))
                edges.append({"src": claim.id, "src_section": key,
                              "dst": target, "dst_section": "",
                              "valid": False})
                continue
            target_key, _ = claim_index[target]
            allowed = CROSS_REF_TARGETS.get(key)
            valid = allowed is None or target_key in allowed
            if not valid and allowed is not None:
                issues.append(ValidationIssue(
                    SEVERITY_ERROR, "wrong_cross_reference_section", path,
                    f"{key} 段主张不应指向 {target_key} 段"
                    f"（允许 {sorted(allowed)}）"))
            edges.append({"src": claim.id, "src_section": key,
                          "dst": target, "dst_section": target_key,
                          "valid": valid})
    return issues, edges


def topic_coverage(section: Section) -> tuple[float, int, int]:
    """主题覆盖度：段主题词在正文中的命中比例。"""
    body = normalize_claim_text(section.body_text).lower()
    total = len(section.theme)
    if total == 0:
        return 0.0, 0, 0
    hit = 0
    for term in section.theme:
        if term and term.lower() in body:
            hit += 1
    return hit / total, hit, total


def section_length_metrics(section: Section, surnames: Sequence[str],
                           config: Mapping[str, Any]) -> SectionMetrics:
    """一段综述的全部可复算指标。"""
    body = section.body_text
    signals = author_listing_signals(section, surnames, config)
    coverage, hit, total = topic_coverage(section)
    sentences = [s for s in SENTENCE_SPLIT_RE.split(body) if s.strip()]
    polarity_scores = [POLARITY_SIGN.get(c.polarity, 0.0)
                       for c in section.claims]
    strength_ranks = [STRENGTH_RANK.get(c.strength, 0)
                      for c in section.claims]
    mean_polarity = (sum(polarity_scores) / len(polarity_scores)
                     if polarity_scores else 0.0)
    mean_strength = (sum(strength_ranks) / len(strength_ranks)
                     if strength_ranks else 0.0)
    return SectionMetrics(
        section_key=section.key,
        section_index=section.index,
        char_count=len(body),
        token_count=len(tokenize(body)),
        sentence_count=len(sentences),
        claim_count=section.claim_count,
        citation_count=section.citation_count,
        author_mention_count=signals["author_mention_count"],
        author_density=signals["author_density"],
        enumeration_count=signals["enumeration_count"],
        author_heading_flag=signals["author_heading_flag"],
        is_author_listing=signals["is_author_listing"],
        topic_coverage=round(coverage, 6),
        theme_terms_hit=hit,
        theme_terms_total=total,
        distinct_topics=len(section.distinct_topics),
        mean_polarity_score=round(mean_polarity, 6),
        mean_strength_rank=round(mean_strength, 6),
    )


def compute_all_metrics(synthesis: ReviewSynthesis,
                        config: Mapping[str, Any]) -> dict[str, SectionMetrics]:
    """四段指标字典（键顺序固定为 REQUIRED_SECTIONS）。"""
    surnames = synthesis.all_surnames
    return {
        key: section_length_metrics(section, surnames, config)
        for key, section in synthesis.sections.items()
        if key in REQUIRED_SECTIONS
    }


def numbered_heading(section: Section) -> str:
    """生成 ``N. 标题`` 形式的章节编号标题。"""
    title = section.title or section.default_title
    return f"{section.index}. {title}"


def build_table_of_contents(
        synthesis: ReviewSynthesis) -> list[dict[str, Any]]:
    """按四段规范顺序生成目录条目（编号连续、含锚点与计数）。"""
    toc: list[dict[str, Any]] = []
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        title = section.title or section.default_title
        toc.append({
            "index": section.index,
            "key": key,
            "title": title,
            "anchor": (f"{DEFAULT_TOC_ANCHOR_BASE}-{section.index}-"
                       f"{slugify(title)}"),
            "numbered_heading": numbered_heading(section),
            "claim_count": section.claim_count,
            "citation_count": section.citation_count,
        })
    return toc


def validate_toc(toc: Sequence[Mapping[str, Any]],
                 section_count: int) -> list[ValidationIssue]:
    """目录校验：条目数、编号连续性、锚点唯一性。"""
    issues: list[ValidationIssue] = []
    if len(toc) != section_count:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "toc_count", "toc",
            f"目录 {len(toc)} 条，段落 {section_count} 段"))
    indices = [int(item["index"]) for item in toc]
    if indices != list(range(1, len(toc) + 1)):
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "toc_numbering", "toc",
            f"章节编号不连续：{indices}"))
    anchors = [str(item["anchor"]) for item in toc]
    if len(anchors) != len(set(anchors)):
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "toc_anchor_duplicate", "toc",
            "目录锚点重复"))
    return issues


# ---------------------------------------------------------------------------
# 8. 配置、输入装载、schema 校验与分析聚合
# ---------------------------------------------------------------------------


def safe_int(value: Any, default: int) -> int:
    """把外部值稳健转成 int（输入边界处的显式校验）。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float) -> float:
    """把外部值稳健转成 float（输入边界处的显式校验）。"""
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def effective_config(ctx: Any,
                     overrides: Mapping[str, Any]) -> dict[str, Any]:
    """方法学参数：默认值 <- payload.config <- ctx.config_value（优先级最高）。

    所有阈值都能被 ``ctx.config_value()`` 覆盖，且不被写死在算法里。
    """
    def pick(key: str, default: Any) -> Any:
        base = overrides.get(key, default)
        return ctx.config_value(key, base)

    return {
        "min_claim_chars": safe_int(
            pick("min_claim_chars", DEFAULT_MIN_CLAIM_CHARS),
            DEFAULT_MIN_CLAIM_CHARS),
        "min_section_chars": safe_int(
            pick("min_section_chars", DEFAULT_MIN_SECTION_CHARS),
            DEFAULT_MIN_SECTION_CHARS),
        "min_claims_per_section": safe_int(
            pick("min_claims_per_section", DEFAULT_MIN_CLAIMS_PER_SECTION),
            DEFAULT_MIN_CLAIMS_PER_SECTION),
        "min_references": safe_int(
            pick("min_references", DEFAULT_MIN_REFERENCES),
            DEFAULT_MIN_REFERENCES),
        "min_citations_per_claim": safe_int(
            pick("min_citations_per_claim", DEFAULT_MIN_CITATIONS_PER_CLAIM),
            DEFAULT_MIN_CITATIONS_PER_CLAIM),
        "author_density_max": safe_float(
            pick("author_density_max", DEFAULT_AUTHOR_DENSITY_MAX),
            DEFAULT_AUTHOR_DENSITY_MAX),
        "author_enumeration_max": safe_int(
            pick("author_enumeration_max", DEFAULT_AUTHOR_ENUMERATION_MAX),
            DEFAULT_AUTHOR_ENUMERATION_MAX),
        "dedupe_similarity": safe_float(
            pick("dedupe_similarity", DEFAULT_DEDUPE_SIMILARITY),
            DEFAULT_DEDUPE_SIMILARITY),
        "cluster_jaccard": safe_float(
            pick("cluster_jaccard", DEFAULT_CLUSTER_JACCARD),
            DEFAULT_CLUSTER_JACCARD),
        "min_topic_coverage": safe_float(
            pick("min_topic_coverage", DEFAULT_MIN_TOPIC_COVERAGE),
            DEFAULT_MIN_TOPIC_COVERAGE),
    }


def validate_authorship(authorship: Mapping[str, Any]) -> list[ValidationIssue]:
    """人工录入状态逐字段校验（requires_human=True 的闭环登记）。

    程序只登记并校验字段，绝不把 ``drafted`` 状态改成 ``reviewed``。
    """
    issues: list[ValidationIssue] = []
    author = str(authorship.get("author", "")).strip()
    status = str(authorship.get("status", "")).strip()
    evidence_ref = str(authorship.get("evidence_ref", "")).strip()
    recorded_at = str(authorship.get("recorded_at", "")).strip()
    if not author:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "authorship_author_missing", "authorship/author",
            "录入人字段为空"))
    if status not in AUTHORSHIP_STATUSES:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "authorship_bad_status", "authorship/status",
            f"状态 {status!r} 不在 {list(AUTHORSHIP_STATUSES)}"))
    if not evidence_ref:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "authorship_no_evidence", "authorship/evidence_ref",
            "录入佐证引用字段为空"))
    if not recorded_at:
        issues.append(ValidationIssue(
            SEVERITY_WARNING, "authorship_no_timestamp",
            "authorship/recorded_at", "录入时间字段为空"))
    else:
        try:
            datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
        except ValueError:
            issues.append(ValidationIssue(
                SEVERITY_WARNING, "authorship_bad_timestamp",
                "authorship/recorded_at",
                f"录入时间 {recorded_at!r} 非 ISO 格式"))
    return issues


def coerce_reference(raw: Any, index: int) -> Reference:
    """把一条原始文献字典转成 Reference（边界处做类型校验）。"""
    if not isinstance(raw, Mapping):
        raise SynthesisSchemaError(f"references[{index}] 不是对象")
    authors = raw.get("authors", [])
    if isinstance(authors, str):
        authors = [a.strip() for a in authors.split(",") if a.strip()]
    elif isinstance(authors, (list, tuple)):
        authors = [str(a) for a in authors]
    else:
        raise SynthesisSchemaError(
            f"references[{index}].authors 必须是字符串或数组")
    return Reference(
        id=str(raw.get("id", "")),
        title=str(raw.get("title", "")),
        authors=list(authors),
        year=raw.get("year", 0),
        venue=str(raw.get("venue", "")),
        doi=str(raw.get("doi", "")),
    )


def coerce_claim(raw: Any, index: int) -> Claim:
    """把一条原始主张字典转成 Claim（边界处做类型校验）。"""
    if not isinstance(raw, Mapping):
        raise SectionSchemaError(f"claims[{index}] 不是对象")
    citations = raw.get("citations", [])
    if isinstance(citations, str):
        citations = [c.strip() for c in citations.split(",") if c.strip()]
    elif isinstance(citations, (list, tuple)):
        citations = [str(c) for c in citations]
    else:
        citations = []
    relates = raw.get("relates_to", [])
    if isinstance(relates, str):
        relates = [r.strip() for r in relates.split(",") if r.strip()]
    elif isinstance(relates, (list, tuple)):
        relates = [str(r) for r in relates]
    else:
        relates = []
    return Claim(
        id=str(raw.get("id", "")),
        text=str(raw.get("text", "")),
        citations=list(citations),
        polarity=str(raw.get("polarity", "neutral")),
        strength=str(raw.get("strength", "moderate")),
        topic=str(raw.get("topic", "")),
        relates_to=list(relates),
    )


def coerce_section(key: str, raw: Any) -> Section:
    """把一段原始章节字典转成 Section。"""
    if not isinstance(raw, Mapping):
        raise SectionSchemaError(f"sections[{key}] 不是对象")
    theme = raw.get("theme", [])
    if isinstance(theme, str):
        theme = [t.strip() for t in theme.split(",") if t.strip()]
    elif isinstance(theme, (list, tuple)):
        theme = [str(t) for t in theme]
    else:
        theme = []
    claims_raw = raw.get("claims", [])
    if not isinstance(claims_raw, (list, tuple)):
        raise SectionSchemaError(f"sections[{key}].claims 必须是数组")
    claims = [coerce_claim(c, i) for i, c in enumerate(claims_raw)]
    return Section(
        key=key,
        title=str(raw.get("title", "")),
        theme=list(theme),
        claims=claims,
    )


def build_synthesis(payload: Mapping[str, Any], *,
                    data_origin: str) -> ReviewSynthesis:
    """从输入 payload 构造 ReviewSynthesis（不读取任何外部文件）。"""
    if not isinstance(payload, Mapping):
        raise SynthesisSchemaError("024_input.json 顶层必须是对象")
    references_raw = payload.get("references")
    if not isinstance(references_raw, (list, tuple)):
        raise SynthesisSchemaError("输入缺 references 数组（文献库）")
    references = [coerce_reference(r, i)
                  for i, r in enumerate(references_raw)]
    sections_raw = payload.get("sections")
    if not isinstance(sections_raw, Mapping):
        raise SynthesisSchemaError("输入缺 sections 对象（四段章节）")
    unknown = [str(k) for k in sections_raw
               if str(k) not in REQUIRED_SECTIONS]
    if unknown:
        raise SynthesisSchemaError(
            f"未知章节键 {unknown}，允许 {list(REQUIRED_SECTIONS)}")
    sections: dict[str, Section] = {}
    for key in REQUIRED_SECTIONS:
        if key in sections_raw:
            sections[key] = coerce_section(key, sections_raw[key])
    overrides = payload.get("config", {})
    if not isinstance(overrides, Mapping):
        overrides = {}
    authorship = payload.get("authorship", {})
    if not isinstance(authorship, Mapping):
        authorship = {}
    return ReviewSynthesis(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        form_version=str(payload.get("form_version", "")).strip(),
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        data_origin=data_origin,
        generated_at=io.utc_now_iso(),
        authorship=dict(authorship),
        config_overrides=dict(overrides),
        references=references,
        sections=sections,
        upstream_present=[],
    )


def load_payload(ctx: Any) -> ReviewSynthesis:
    """装载输入材料：必需输入用 require_input；上游 019-023 仅如实记录存在性。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError("024_input.json 顶层必须是对象")
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    synthesis = build_synthesis(payload, data_origin=origin)
    present: list[int] = []
    for num in range(19, 24):
        view = ctx.upstream(num, optional=True)
        if view is not None:
            present.append(num)
    synthesis.upstream_present = present
    return synthesis


def validate_synthesis(synthesis: ReviewSynthesis,
                       config: Mapping[str, Any]) -> list[ValidationIssue]:
    """四段结构齐全 / 段落字段 / 文献库 / 人工录入状态的基础校验。"""
    issues: list[ValidationIssue] = []
    missing = [key for key in REQUIRED_SECTIONS
               if key not in synthesis.sections]
    if missing:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "missing_sections", "sections",
            f"缺必需章节 {missing}（要求 {list(REQUIRED_SECTIONS)}）"))
    extra = [key for key in synthesis.sections
             if key not in REQUIRED_SECTIONS]
    if extra:
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "unexpected_sections", "sections",
            f"出现非四段结构章节 {extra}"))
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        if not section.title:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "missing_section_title", f"sections/{key}/title",
                "章节缺标题"))
        if not section.theme:
            issues.append(ValidationIssue(
                SEVERITY_WARNING, "missing_section_theme",
                f"sections/{key}/theme", "章节未标注主题词"))
        if not section.claims:
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "empty_section", f"sections/{key}/claims",
                "章节无主张"))
        local_ids = [c.id for c in section.claims]
        if any(not cid for cid in local_ids):
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "empty_claim_id", f"sections/{key}/claims",
                "存在空主张 id"))
        if len(local_ids) != len(set(local_ids)):
            issues.append(ValidationIssue(
                SEVERITY_ERROR, "duplicate_claim_id",
                f"sections/{key}/claims", "段内主张 id 重复"))
        for claim in section.claims:
            if not claim.text:
                issues.append(ValidationIssue(
                    SEVERITY_ERROR, "empty_claim_text",
                    f"sections/{key}/{claim.id}/text", "主张正文为空"))
    all_ids = [claim.id for _, claim in synthesis.all_claims]
    if len(all_ids) != len(set(all_ids)):
        issues.append(ValidationIssue(
            SEVERITY_ERROR, "duplicate_global_claim_id", "sections",
            "跨段主张 id 重复（会破坏交叉引用可回溯性）"))
    issues.extend(validate_references(synthesis, config))
    issues.extend(validate_authorship(synthesis.authorship))
    return issues


def analyze(synthesis: ReviewSynthesis,
            config: Mapping[str, Any]) -> dict[str, Any]:
    """把三条验收标准变成可复算的分析结果（会就地完成去重与聚类编号）。

    返回结构全部由真实计算得出：引用绑定、指标、聚类、去重记录、交叉
    引用边、目录、分布、按作者罗列信号、校验问题清单。
    """
    removed_records: list[dict[str, Any]] = []
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        kept, removed = deduplicate_claims(
            section.claims, float(config["dedupe_similarity"]))
        section.claims = kept
        for record in removed:
            record["section_key"] = key
        removed_records.extend(removed)

    xref_issues, edges = cross_reference_consistency(synthesis)
    bindings = bind_all_citations(synthesis)
    trace_issues = validate_traceability(bindings, config)
    annotation_issues = validate_annotations(synthesis)
    distribution = polarity_distribution(synthesis)

    pairs = synthesis.all_claims
    clusters = cluster_claims(pairs, float(config["cluster_jaccard"]))
    assign_cluster_ids(clusters, [claim for _, claim in pairs])

    metrics = compute_all_metrics(synthesis, config)
    surnames = synthesis.all_surnames
    signals: dict[str, dict[str, Any]] = {}
    listing_issues: list[ValidationIssue] = []
    length_issues: list[ValidationIssue] = []
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        signal = author_listing_signals(section, surnames, config)
        signals[key] = signal
        metric = metrics.get(key)
        if signal["is_author_listing"]:
            listing_issues.append(ValidationIssue(
                SEVERITY_ERROR, "author_listing", f"sections/{key}",
                f"作者姓名密度 {signal['author_density']}、枚举句 "
                f"{signal['enumeration_count']} 触发按作者罗列判定"))
        if metric is None:
            continue
        if metric.char_count < int(config["min_section_chars"]):
            length_issues.append(ValidationIssue(
                SEVERITY_ERROR, "section_too_short", f"sections/{key}",
                f"正文 {metric.char_count} 字符，要求 >= "
                f"{config['min_section_chars']}"))
        if metric.claim_count < int(config["min_claims_per_section"]):
            length_issues.append(ValidationIssue(
                SEVERITY_ERROR, "too_few_claims", f"sections/{key}",
                f"去重后主张 {metric.claim_count} 条，要求 >= "
                f"{config['min_claims_per_section']}"))
        if metric.topic_coverage < float(config["min_topic_coverage"]):
            length_issues.append(ValidationIssue(
                SEVERITY_ERROR, "topic_coverage_low", f"sections/{key}",
                f"主题覆盖度 {metric.topic_coverage}，要求 >= "
                f"{config['min_topic_coverage']}"))
        for claim in section.claims:
            if claim.char_count < int(config["min_claim_chars"]):
                length_issues.append(ValidationIssue(
                    SEVERITY_ERROR, "claim_too_short",
                    f"sections/{key}/{claim.id}",
                    f"主张 {claim.char_count} 字符，要求 >= "
                    f"{config['min_claim_chars']}"))

    toc = build_table_of_contents(synthesis)
    present_sections = [k for k in REQUIRED_SECTIONS
                        if k in synthesis.sections]
    toc_issues = validate_toc(toc, len(present_sections))

    issues: list[ValidationIssue] = []
    issues.extend(trace_issues)
    issues.extend(annotation_issues)
    issues.extend(xref_issues)
    issues.extend(listing_issues)
    issues.extend(length_issues)
    issues.extend(toc_issues)
    return {
        "bindings": bindings,
        "metrics": metrics,
        "clusters": clusters,
        "removed_claims": removed_records,
        "cross_edges": edges,
        "toc": toc,
        "distribution": distribution,
        "signals": signals,
        "issues": issues,
        "dangling": dangling_citation_ids(bindings),
    }


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段与真实计算结果，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_claim_rows(synthesis: ReviewSynthesis) -> list[dict[str, Any]]:
    """主张明细 CSV 行（去重、聚类后的最终主张集）。"""
    rows: list[dict[str, Any]] = []
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            continue
        for claim in section.claims:
            rows.append({
                "section_key": key,
                "section_index": section.index,
                "claim_id": claim.id,
                "topic": claim.topic,
                "polarity": claim.polarity,
                "strength": claim.strength,
                "citation_count": len(claim.citations),
                "citations": ",".join(claim.citations),
                "relates_to": ",".join(claim.relates_to),
                "char_count": claim.char_count,
                "cluster_id": claim.cluster_id,
                "text": claim.text,
            })
    return rows


def render_citation_rows(bindings: Sequence[CitationBinding],
                         synthesis: ReviewSynthesis) -> list[dict[str, Any]]:
    """引用绑定明细 CSV 行（每条主张的每个引用一行，含是否成功绑定）。"""
    ref_map = synthesis.reference_by_id
    rows: list[dict[str, Any]] = []
    for binding in bindings:
        combined: list[str] = []
        for ref in binding.bound + binding.dangling:
            if ref not in combined:
                combined.append(ref)
        for ref_id in combined:
            reference = ref_map.get(ref_id)
            rows.append({
                "claim_id": binding.claim_id,
                "section_key": binding.section_key,
                "ref_id": ref_id,
                "source": "declared+inline",
                "bound": ref_id in binding.bound,
                "reference_title": reference.title if reference else "",
                "reference_year": reference.year if reference else "",
            })
    return rows


def render_reference_rows(synthesis: ReviewSynthesis) -> list[dict[str, Any]]:
    """输入文献库 CSV 行（只回写真实录入的文献，程序不新增条目）。"""
    return [{
        "id": ref.id,
        "year": ref.year,
        "title": ref.title,
        "venue": ref.venue,
        "doi": ref.doi,
        "authors": ",".join(ref.authors),
    } for ref in synthesis.references]


def render_toc_lines(toc: Sequence[Mapping[str, Any]]) -> list[str]:
    """目录 Markdown 行：编号、锚点、主张/引用计数。"""
    lines: list[str] = []
    for item in toc:
        lines.append(
            f"{item['index']}. [{item['title']}](#{item['anchor']}) "
            f"· 主张 {item['claim_count']} 条 / 引用 {item['citation_count']} 处")
    return lines


def render_markdown(synthesis: ReviewSynthesis, analysis: Mapping[str, Any],
                    checks: Sequence[Check], config: Mapping[str, Any],
                    toc: Sequence[Mapping[str, Any]]) -> str:
    """主产物 ``024_review_draft.md``：四段正文 + 全部可回溯结构。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · 四段式综述稿（问题—共识—矛盾—空白）")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["项目", synthesis.project_title or "（未提供）"],
         ["生成时间（UTC）", synthesis.generated_at],
         ["数据来源", synthesis.data_origin],
         ["录入状态", str(synthesis.authorship.get("status", ""))],
         ["录入人", str(synthesis.authorship.get("author", ""))],
         ["上游存在（019-023）",
          ", ".join(f"{n:03d}" for n in synthesis.upstream_present)
          or "无（可选上游，缺失不作为失败）"],
         ["文献库条数", len(synthesis.references)],
         ["主张条数（去重后）", synthesis.total_claims],
         ["四段顺序", " → ".join(SECTION_TITLES[k] for k in REQUIRED_SECTIONS)],
         ["去重相似度阈值", config["dedupe_similarity"]],
         ["聚类 Jaccard 阈值", config["cluster_jaccard"]]],
    ))
    if synthesis.notice:
        lines.append(f"> 数据声明：{synthesis.notice}")
        lines.append("")
    lines.append("> 本产物由程序依据录入的四段式章节结构化生成。章节标题、主题、"
                 "主张文本、文献条目与引用全部来自输入材料；程序不代写正文、"
                 "不新增文献、不把标识符级绑定说成内容已核实。")
    lines.append("")
    lines.append("## 目录")
    lines.append("")
    lines.extend(render_toc_lines(toc))
    lines.append("")

    binding_map = {
        (binding.section_key, binding.claim_id): binding
        for binding in analysis["bindings"]
    }
    metrics_map = analysis["metrics"]
    signals_map = analysis["signals"]
    for key in REQUIRED_SECTIONS:
        section = synthesis.sections.get(key)
        if section is None:
            lines.append(f"## {SECTION_INDEX[key]}. {SECTION_TITLES[key]}（缺失）")
            lines.append("")
            continue
        heading = numbered_heading(section)
        anchor = next((item["anchor"] for item in toc
                       if item["key"] == key),
                      f"{DEFAULT_TOC_ANCHOR_BASE}-{section.index}")
        lines.append(f'<a id="{anchor}"></a>')
        lines.append("")
        lines.append(f"## {heading}")
        lines.append("")
        lines.append(f"**主题词**：{', '.join(section.theme) or '（未标注）'}")
        lines.append("")
        lines.append(f"### {section.index}.1 主张清单")
        lines.append("")
        for claim in section.claims:
            lines.append(
                f"- **{claim.id}**（主题：{claim.topic}；极性：{claim.polarity}；"
                f"强度：{claim.strength}；簇：{claim.cluster_id}）")
            lines.append(f"  {claim.text}")
            if claim.relates_to:
                lines.append(f"  交叉引用主张：{', '.join(claim.relates_to)}")
            lines.append("")
        lines.append(f"### {section.index}.2 回溯文献（引用绑定）")
        lines.append("")
        binding_rows = []
        for claim in section.claims:
            binding = binding_map.get((key, claim.id))
            if binding is None:
                continue
            binding_rows.append([
                binding.claim_id,
                ", ".join(binding.declared) or "（无）",
                ", ".join(binding.inline) or "（无）",
                ", ".join(binding.bound) or "（无）",
                ", ".join(binding.dangling) or "无",
                "是" if binding.traceable else "否",
            ])
        lines.append(io.markdown_table(
            ["主张", "声明引用", "内联标记", "已绑定文献 ID", "悬空引用", "可回溯"],
            binding_rows,
        ))
        ref_rows = []
        for claim in section.claims:
            for ref_id in claim.citations:
                reference = synthesis.reference_by_id.get(ref_id)
                if reference is not None:
                    ref_rows.append([ref_id, reference.year,
                                     reference.title, reference.doi])
        lines.append("**本段涉及的文献（输入库原样回写）**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["文献 ID", "年份", "题名", "DOI"], ref_rows))
        lines.append(f"### {section.index}.3 段落指标")
        lines.append("")
        metric = metrics_map.get(key)
        signal = signals_map.get(key, {})
        if metric is not None:
            lines.append(io.markdown_table(
                ["指标", "值"],
                [["正文字符数", metric.char_count],
                 ["token 数", metric.token_count],
                 ["句子数", metric.sentence_count],
                 ["主张数（去重后）", metric.claim_count],
                 ["引用处数", metric.citation_count],
                 ["作者姓名提及数", metric.author_mention_count],
                 ["作者姓名密度", metric.author_density],
                 ["枚举句式命中数", metric.enumeration_count],
                 ["作者式小标题", "是" if metric.author_heading_flag else "否"],
                 ["按作者罗列判定", "是（违规）" if metric.is_author_listing
                  else "否（合规）"],
                 ["主题覆盖度", metric.topic_coverage],
                 ["主题命中/总数",
                  f"{metric.theme_terms_hit}/{metric.theme_terms_total}"],
                 ["不同主题数", metric.distinct_topics],
                 ["平均极性分值", metric.mean_polarity_score],
                 ["平均强度等级", metric.mean_strength_rank]],
            ))
        lines.append(f"> 作者姓名密度上限 {config['author_density_max']}；"
                     f"枚举句式命中上限 {config['author_enumeration_max']}；"
                     f"本段枚举线索：{signal.get('author_year_hits', 0)} 个作者年份式、"
                     f"{signal.get('et_al_hits', 0)} 个 et al. 式。")
        lines.append("")

    lines.append("## 5. 引用绑定汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["主张", "段落", "声明引用", "内联标记", "已绑定", "悬空", "一致", "可回溯"],
        [[b.claim_id, b.section_key, ", ".join(b.declared),
          ", ".join(b.inline), ", ".join(b.bound),
          ", ".join(b.dangling) or "无", "是" if b.consistent else "否",
          "是" if b.traceable else "否"]
         for b in analysis["bindings"]],
    ))
    lines.append("")
    lines.append("## 6. 主张去重与聚类")
    lines.append("")
    if analysis["removed_claims"]:
        lines.append(io.markdown_table(
            ["被合并主张", "段落", "并入", "原因"],
            [[r["claim_id"], r.get("section_key", ""), r["duplicate_of"],
              r["reason"]] for r in analysis["removed_claims"]],
        ))
    else:
        lines.append("本次未发现近重复主张。")
    lines.append("")
    lines.append(io.markdown_table(
        ["簇", "主张数", "代表主张", "中心词", "涉及段落", "主张 ID"],
        [[c.cluster_id, c.size, c.representative_id, c.centroid_term,
          ", ".join(c.section_keys), ", ".join(c.claim_ids)]
         for c in analysis["clusters"]],
    ))
    lines.append("")
    lines.append("## 7. 共识—矛盾—空白交叉引用")
    lines.append("")
    if analysis["cross_edges"]:
        lines.append(io.markdown_table(
            ["起点主张", "起点段落", "指向主张", "目标段落", "合法"],
            [[e["src"], e["src_section"], e["dst"], e["dst_section"],
              "是" if e["valid"] else "否"]
             for e in analysis["cross_edges"]],
        ))
    else:
        lines.append("本次未登记交叉引用。")
    lines.append("")
    lines.append("## 8. 证据极性与强度分布")
    lines.append("")
    distribution = analysis["distribution"]
    lines.append(io.markdown_table(
        ["极性", "全局计数"],
        [[k, v] for k, v in distribution["global_polarity"].items()],
    ))
    lines.append(io.markdown_table(
        ["强度", "全局计数"],
        [[k, v] for k, v in distribution["global_strength"].items()],
    ))
    lines.append("")
    lines.append("## 9. 按作者罗列检测汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["段落", "token 数", "作者提及", "密度", "枚举句", "作者式标题", "判定"],
        [[k, s["token_count"], s["author_mention_count"], s["author_density"],
          s["enumeration_count"],
          "是" if s["author_heading_flag"] else "否",
          "违规" if s["is_author_listing"] else "合规"]
         for k, s in signals_map.items()],
    ))
    lines.append("")
    lines.append("## 10. 段落长度与主题覆盖度")
    lines.append("")
    lines.append(io.markdown_table(
        ["段落", "字符", "词", "句", "主张", "引用", "主题覆盖", "平均极性", "平均强度"],
        [[k, m.char_count, m.token_count, m.sentence_count, m.claim_count,
          m.citation_count, m.topic_coverage, m.mean_polarity_score,
          m.mean_strength_rank]
         for k, m in metrics_map.items()],
    ))
    lines.append("")
    lines.append("## 11. 文献库（输入原样回写）")
    lines.append("")
    lines.append(io.markdown_table(
        ["ID", "年份", "题名", "来源", "DOI", "作者"],
        [[r.id, r.year, r.title, r.venue, r.doi, ", ".join(r.authors)]
         for r in synthesis.references],
    ))
    lines.append("")
    lines.append("## 12. 验收标准程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail or c.evidence,
          c.evidence] for c in checks],
    ))
    lines.append("")
    lines.append("## 13. 口径与数据血缘")
    lines.append("")
    lines.append("- 四段结构按「问题—共识—矛盾—空白」固定顺序编号，目录锚点与编号由"
                 "段落内容生成。")
    lines.append("- 每条主张的声明引用与正文内联标记共同绑定到输入文献库 ID；"
                 "悬空引用会被列为违规，程序不补全任何文献。")
    lines.append("- 按作者罗列由作者姓名密度、枚举句式、作者式小标题三类信号判定；"
                 "阈值来自配置，可被 config_value 覆盖。")
    lines.append("- 标识符级绑定是离线结构校验，不等于文献内容已核实；人工审阅"
                 "状态保持输入录入值，程序不代为推进。")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，"
                 "其产物不是科研结论；真实模式要求研究者录入材料，缺输入即阻塞。")
    lines.append("")
    return "\n".join(lines)


def render_structure_payload(synthesis: ReviewSynthesis,
                             analysis: Mapping[str, Any],
                             config: Mapping[str, Any]) -> dict[str, Any]:
    """结构化 JSON：数据集 + 全部分析结果（可 JSON 往返）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "config": dict(config),
        "dataset": synthesis.to_dict(),
        "analysis": {
            "bindings": [b.to_dict() for b in analysis["bindings"]],
            "metrics": {k: m.to_dict()
                        for k, m in analysis["metrics"].items()},
            "clusters": [c.to_dict() for c in analysis["clusters"]],
            "removed_claims": analysis["removed_claims"],
            "cross_edges": analysis["cross_edges"],
            "toc": analysis["toc"],
            "distribution": analysis["distribution"],
            "signals": analysis["signals"],
            "dangling": analysis["dangling"],
            "issues": [i.to_dict() for i in analysis["issues"]],
        },
    }


def render_metrics_payload(analysis: Mapping[str, Any]) -> dict[str, Any]:
    """指标 JSON：分段指标 + 分布百分位（真实计算，不写死结果）。"""
    metrics = analysis["metrics"]
    coverages = [m.topic_coverage for m in metrics.values()]
    densities = [m.author_density for m in metrics.values()]
    char_counts = [float(m.char_count) for m in metrics.values()]
    return {
        "per_section": {k: m.to_dict() for k, m in metrics.items()},
        "distribution": analysis["distribution"],
        "cluster_count": len(analysis["clusters"]),
        "cluster_sizes": [c.size for c in analysis["clusters"]],
        "total_claims": sum(m.claim_count for m in metrics.values()),
        "total_bound_citations": sum(
            b.bound_count for b in analysis["bindings"]),
        "dangling_citations": analysis["dangling"],
        "author_listing_sections": [k for k, m in metrics.items()
                                    if m.is_author_listing],
        "topic_coverages": {k: m.topic_coverage for k, m in metrics.items()},
        "coverage_percentiles": {
            "p25": round(percentile(coverages, 0.25), 6),
            "p50": round(percentile(coverages, 0.50), 6),
            "p75": round(percentile(coverages, 0.75), 6),
        },
        "author_density_percentiles": {
            "p50": round(percentile(densities, 0.50), 6),
            "p100": round(percentile(densities, 1.0), 6),
        },
        "char_count_percentiles": {
            "p50": round(percentile(char_counts, 0.50), 6),
            "p100": round(percentile(char_counts, 1.0), 6),
        },
        "percentile_method": "linear_interpolation",
    }


def render_verification_payload(analysis: Mapping[str, Any],
                                issues: Sequence[ValidationIssue]) -> dict[str, Any]:
    """核验 JSON：算法标识、问题清单、去重/悬空/交叉引用/目录/信号明细。"""
    error_count = sum(1 for i in issues if i.is_error)
    warning_count = sum(1 for i in issues if i.level == SEVERITY_WARNING)
    return {
        "algorithm": "four_section_review_synthesis",
        "section_order": list(REQUIRED_SECTIONS),
        "polarity_enum": list(POLARITIES),
        "strength_enum": list(STRENGTHS),
        "authorship_status_enum": list(AUTHORSHIP_STATUSES),
        "issue_counts": {"error": error_count, "warning": warning_count},
        "issues": [i.to_dict() for i in issues],
        "removed_claims": analysis["removed_claims"],
        "dangling_citations": analysis["dangling"],
        "cross_edges": analysis["cross_edges"],
        "toc": analysis["toc"],
        "author_listing_signals": analysis["signals"],
        "statement": "引用绑定为离线标识符级校验，不等于内容已核实；"
                     "程序不新增文献、不代写正文、不推进人工审阅状态",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录 JSON。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测：不依赖任何外部文件或网络
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；数值型可给容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """断言某调用抛出指定异常，返回是否命中。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性用例，含已知参考值断言。"""
    cases: list[dict[str, Any]] = []

    def _mini_payload() -> dict[str, Any]:
        return {
            "project_title": "mini",
            "notice": SELFTEST_NOTICE,
            "authorship": {
                "author": "tester", "status": "drafted",
                "evidence_ref": "mini.json",
                "recorded_at": "2026-01-01T00:00:00Z",
            },
            "references": [
                {"id": "R01", "authors": ["A. Alvarez"], "year": 2018,
                 "title": "t1", "venue": "v", "doi": "10.0000/a"},
                {"id": "R02", "authors": ["B. Borges"], "year": 2019,
                 "title": "t2", "venue": "v", "doi": "10.0000/b"},
                {"id": "R03", "authors": ["C. Chen"], "year": 2020,
                 "title": "t3", "venue": "v", "doi": "10.0000/c"},
                {"id": "R04", "authors": ["D. Dubois"], "year": 2021,
                 "title": "t4", "venue": "v", "doi": "10.0000/d"},
            ],
            "sections": {
                "question": {
                    "title": "研究问题", "theme": ["测量", "基线"],
                    "claims": [
                        {"id": "Q1", "text": "本段关注测量口径与基线设定之间的关系如何在来源间被澄清 [R01]。",
                         "citations": ["R01"], "polarity": "neutral",
                         "strength": "moderate", "topic": "测量", "relates_to": []},
                        {"id": "Q2", "text": "基线设定的差异会改变论断方向的表达，需在统一前提下讨论 [R02]。",
                         "citations": ["R02"], "polarity": "neutral",
                         "strength": "weak", "topic": "基线", "relates_to": []},
                    ]},
                "consensus": {
                    "title": "领域共识", "theme": ["一致", "口径"],
                    "claims": [
                        {"id": "C1", "text": "测量口径的定义在多数来源间保持一致，用于组织主论断 [R01][R03]。",
                         "citations": ["R01", "R03"], "polarity": "support",
                         "strength": "strong", "topic": "口径", "relates_to": []},
                        {"id": "C1D", "text": "测量口径的定义在多数来源间基本保持一致，用于组织主论断 [R01][R03]。",
                         "citations": ["R01", "R03"], "polarity": "support",
                         "strength": "strong", "topic": "口径", "relates_to": []},
                        {"id": "C2", "text": "数据前提被显式记录时论断的可复核性得到普遍承认 [R04]。",
                         "citations": ["R04"], "polarity": "support",
                         "strength": "moderate", "topic": "记录", "relates_to": []},
                    ]},
                "contradiction": {
                    "title": "矛盾与分歧", "theme": ["分歧", "方向"],
                    "claims": [
                        {"id": "X1", "text": "关于测量口径是否应统一，不同来源存在分歧且方向相反 [R02][R04]。",
                         "citations": ["R02", "R04"], "polarity": "contradict",
                         "strength": "moderate", "topic": "口径", "relates_to": ["C1"]},
                        {"id": "X2", "text": "基线设定变化对论断方向的影响在来源间并不一致 [R03]。",
                         "citations": ["R03"], "polarity": "mixed",
                         "strength": "weak", "topic": "基线", "relates_to": ["C1"]},
                    ]},
                "gap": {
                    "title": "研究空白", "theme": ["空白", "复核"],
                    "claims": [
                        {"id": "G1", "text": "上述分歧尚未在统一口径下被系统复核，构成一处研究空白 [R04]。",
                         "citations": ["R04"], "polarity": "neutral",
                         "strength": "weak", "topic": "口径", "relates_to": ["X1"]},
                        {"id": "G2", "text": "基线设定记录缺少可共享的复核清单，留待后续整理 [R02]。",
                         "citations": ["R02"], "polarity": "neutral",
                         "strength": "weak", "topic": "基线", "relates_to": ["X2"]},
                    ]},
            },
        }

    def _mini_config() -> dict[str, Any]:
        return {
            "min_claim_chars": DEFAULT_MIN_CLAIM_CHARS,
            "min_section_chars": 40,
            "min_claims_per_section": 2,
            "min_references": DEFAULT_MIN_REFERENCES,
            "min_citations_per_claim": DEFAULT_MIN_CITATIONS_PER_CLAIM,
            "author_density_max": DEFAULT_AUTHOR_DENSITY_MAX,
            "author_enumeration_max": DEFAULT_AUTHOR_ENUMERATION_MAX,
            "dedupe_similarity": DEFAULT_DEDUPE_SIMILARITY,
            "cluster_jaccard": DEFAULT_CLUSTER_JACCARD,
            "min_topic_coverage": DEFAULT_MIN_TOPIC_COVERAGE,
        }

    fresh_syn = build_synthesis(_mini_payload(), data_origin="SYNTHETIC_SELFTEST")
    cfg = _mini_config()
    analysis = analyze(fresh_syn, cfg)

    # --- A. 规格与常量 ---
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_value", ARTIFACT_MD, "024_review_draft.md"))
    cases.append(_case("required_sections", list(REQUIRED_SECTIONS),
                       ["question", "consensus", "contradiction", "gap"]))
    cases.append(_case("section_index_gap", SECTION_INDEX[SECTION_GAP], 4))

    # --- B. 基础文本 / 数值算法（已知参考值） ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a  b\n c "), "a b c"))
    cases.append(_case("fold_unicode", fold_unicode("café"), "cafe"))
    cases.append(_case("tokenize_mixed", tokenize("测量 ab 口径"),
                       ["测", "量", "ab", "口", "径"]))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-9))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_reference",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-6))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA")
                       >= jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("token_jaccard_half",
                       token_jaccard("测量 口径 基线", "测量 口径 分歧"),
                       0.5, tolerance=1e-12))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("测量 口径", "测量 口径"), 1.0))
    cases.append(_case("cosine_identical",
                       cosine_similarity({"a": 1, "b": 2}, {"a": 1, "b": 2}),
                       1.0, tolerance=1e-12))
    cases.append(_case("cosine_orthogonal",
                       cosine_similarity({"a": 1}, {"b": 1}), 0.0))
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_min",
                       percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_max",
                       percentile([1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("slugify_en",
                       slugify("Hello, World! 2025"), "hello-world-2025"))
    cases.append(_case("claim_fingerprint_stable",
                       claim_fingerprint("A Study of X [R1]"),
                       claim_fingerprint("a, study: of X! [R1]")))
    cases.append(_case("claim_fingerprint_cjk_stable",
                       claim_fingerprint("测量口径基线 [R1]"),
                       claim_fingerprint("测量，口径、基线！[R1]")))
    cases.append(_case("normalize_claim_text",
                       normalize_claim_text("测量 [R01] 口径！"), "测量 口径"))
    cases.append(_case("remove_inline_citations",
                       normalize_whitespace(
                           remove_inline_citations("甲 [R01] 乙")), "甲 乙"))

    # --- C. 引用绑定与可回溯性 ---
    cases.append(_case("extract_inline_markers",
                       extract_inline_citation_markers(
                           "a [R01] b [R02] c [R01]"), ["R01", "R02"]))
    good_claim = Claim("G", "测量口径 [R01]。", ["R01"])
    good_bind = bind_claim_citations(good_claim, "question", ["R01", "R02"])
    cases.append(_case("bind_traceable", good_bind.traceable, True))
    cases.append(_case("bind_bound_ids", good_bind.bound, ["R01"]))
    dangling_claim = Claim("D", "未知引用 [R99]。", ["R99"])
    dangling_bind = bind_claim_citations(dangling_claim, "gap", ["R01"])
    cases.append(_case("bind_dangling", dangling_bind.dangling, ["R99"]))
    cases.append(_case("bind_dangling_not_traceable",
                       dangling_bind.traceable, False))
    inconsistent = bind_claim_citations(
        Claim("I", "正文 [R02]。", ["R01"]), "gap", ["R01", "R02"])
    cases.append(_case("bind_inconsistent", inconsistent.consistent, False))
    cases.append(_case("bind_all_count",
                       len(bind_all_citations(fresh_syn)), fresh_syn.total_claims))
    cases.append(_case("dangling_aggregate",
                       dangling_citation_ids([good_bind, dangling_bind,
                                             dangling_bind]), ["R99"]))

    # --- D. 按作者罗列检测 ---
    cases.append(_case("author_density_zero",
                       author_density("测量口径的基线设定", ["Alvarez"]), 0.0))
    cases.append(_case("author_density_positive",
                       author_density("alvarez borges", ["Alvarez"]), 0.5))
    cases.append(_case("detect_author_mentions",
                       detect_author_mentions("Alvarez 与 Borges 讨论",
                                              ["Alvarez", "Borges"]),
                       ["alvarez", "borges"]))
    cases.append(_case("detect_author_year",
                       len(detect_author_year_citations(
                           "(Smith, 2020) 与 (Jones, 2021)")), 2))
    cases.append(_case("enumeration_clean",
                       detect_enumeration_sentences(
                           "测量口径与基线设定的关系 [R01]。", ["Alvarez"]), []))
    cases.append(_case("enumeration_flagged",
                       len(detect_enumeration_sentences(
                           "Alvarez 指出甲；Borges 认为乙；Chen 发现丙。",
                           ["Alvarez", "Borges", "Chen"])) >= 1, True))
    cases.append(_case("is_author_heading_normal",
                       is_author_heading("领域共识"), False))
    cases.append(_case("is_author_heading_author",
                       is_author_heading("Smith 2020"), True))
    cases.append(_case("is_author_listing_clean",
                       is_author_listing(
                           fresh_syn.sections["question"],
                           fresh_syn.all_surnames, cfg), False))
    bad_section = Section("consensus", "Smith 2020", ["口径"], [
        Claim("B1", "Alvarez 指出甲；Borges 认为乙；Chen 发现丙 [R01]。",
              ["R01"], "support", "strong", "口径")])
    cases.append(_case("is_author_listing_flagged",
                       is_author_listing(bad_section, ["Alvarez", "Borges",
                                                       "Chen"], cfg), True))

    # --- E. 去重与聚类 ---
    c_a = Claim("A", "在给定基线设定下口径保持一致 [R01]。", ["R01"])
    c_b = Claim("B", "在给定基线设定下口径基本保持一致 [R01]。", ["R01"])
    c_c = Claim("C", "完全不同的论断方向与分层记录 [R02]。", ["R02"])
    cases.append(_case("find_duplicate_pairs",
                       len(find_near_duplicate_pairs([c_a, c_b], 0.85)), 1))
    kept, removed = deduplicate_claims([c_a, c_b], 0.85)
    cases.append(_case("deduplicate_kept", len(kept), 1))
    cases.append(_case("deduplicate_removed", len(removed), 1))
    cases.append(_case("deduplicate_keeps_smaller_id", kept[0].id, "A"))
    kept2, removed2 = deduplicate_claims([c_a, c_c], 0.85)
    cases.append(_case("deduplicate_distinct_kept", len(kept2), 2))
    cases.append(_case("deduplicate_distinct_removed", len(removed2), 0))
    mini_pairs = fresh_syn.all_claims
    clusters = cluster_claims(mini_pairs, 0.45)
    cases.append(_case("cluster_size_sum",
                       sum(c.size for c in clusters), len(mini_pairs)))
    cases.append(_case("cluster_at_least_one", len(clusters) >= 1, True))

    # --- F. 交叉引用 / 目录 / 覆盖 / 标注 ---
    fresh2 = build_synthesis(_mini_payload(), data_origin="SYNTHETIC_SELFTEST")
    xref_issues, xref_edges = cross_reference_consistency(fresh2)
    cases.append(_case("cross_ref_no_error", len(xref_issues), 0))
    cases.append(_case("cross_ref_edges_present", len(xref_edges) >= 1, True))
    fresh2.sections["gap"].claims[0].relates_to = ["MISSING"]
    bad_xref, _ = cross_reference_consistency(fresh2)
    cases.append(_case("cross_ref_dangling_flagged", len(bad_xref) >= 1, True))
    coverage, hit, total = topic_coverage(fresh_syn.sections["question"])
    cases.append(_case("topic_coverage_full", (coverage, hit, total),
                       (1.0, 2, 2)))
    toc = build_table_of_contents(fresh_syn)
    cases.append(_case("toc_entry_count", len(toc), 4))
    cases.append(_case("toc_numbering",
                       [item["index"] for item in toc], [1, 2, 3, 4]))
    cases.append(_case("validate_toc_clean",
                       [i.code for i in validate_toc(toc, 4)], []))
    cases.append(_case("validate_toc_broken_count",
                       len(validate_toc(toc[:2], 4)) >= 1, True))
    cases.append(_case("numbered_heading_consensus",
                       numbered_heading(fresh_syn.sections["consensus"]),
                       "2. 领域共识"))
    dist = polarity_distribution(fresh_syn)
    cases.append(_case("polarity_has_support",
                       dist["global_polarity"]["support"] >= 1, True))
    cases.append(_case("annotation_issues_none",
                       len(validate_annotations(fresh_syn)), 0))

    # --- G. dataclass JSON 往返（8 个模型） ---
    ref_obj = Reference("R01", "t", ["A. Alvarez"], 2020, "v", "10.0000/a")
    claim_obj = Claim("Q1", "文本 [R01]。", ["R01"], "neutral",
                      "moderate", "测量", ["X1"], 3)
    section_obj = Section("question", "研究问题", ["测量"], [claim_obj])
    issue_obj = ValidationIssue(SEVERITY_ERROR, "code_x", "a/b", "说明")
    binding_obj = CitationBinding("Q1", "question", ["R01"], ["R01"],
                                  ["R01"], [], True, True)
    cluster_obj = ClaimCluster(1, ["Q1", "Q2"], ["question"], 2, "测量", "Q1")
    metric_obj = SectionMetrics("question", 1, 120, 60, 3, 2, 3, 0, 0.0,
                                0, False, False, 1.0, 2, 2, 1, 0.0, 2.0)
    cases.append(_case("reference_roundtrip",
                       Reference.from_dict(ref_obj.to_dict()).to_dict(),
                       ref_obj.to_dict()))
    cases.append(_case("claim_roundtrip",
                       Claim.from_dict(claim_obj.to_dict()).to_dict(),
                       claim_obj.to_dict()))
    cases.append(_case("section_roundtrip",
                       Section.from_dict(section_obj.to_dict()).to_dict(),
                       section_obj.to_dict()))
    cases.append(_case("validation_issue_roundtrip",
                       ValidationIssue.from_dict(issue_obj.to_dict()).to_dict(),
                       issue_obj.to_dict()))
    cases.append(_case("citation_binding_roundtrip",
                       CitationBinding.from_dict(
                           binding_obj.to_dict()).to_dict(),
                       binding_obj.to_dict()))
    cases.append(_case("claim_cluster_roundtrip",
                       ClaimCluster.from_dict(cluster_obj.to_dict()).to_dict(),
                       cluster_obj.to_dict()))
    cases.append(_case("section_metrics_roundtrip",
                       SectionMetrics.from_dict(
                           metric_obj.to_dict()).to_dict(),
                       metric_obj.to_dict()))
    cases.append(_case("review_synthesis_roundtrip",
                       ReviewSynthesis.from_dict(
                           fresh_syn.to_dict()).to_dict(),
                       fresh_syn.to_dict()))
    cases.append(_case("reference_surnames",
                       ref_obj.surnames, ["alvarez"]))
    cases.append(_case("claim_citation_markers",
                       claim_obj.citation_markers, ["R01"]))

    # --- H. 渲染与集成 ---
    cases.append(_case("claim_rows_count",
                       len(render_claim_rows(fresh_syn)), fresh_syn.total_claims))
    cases.append(_case("reference_rows_count",
                       len(render_reference_rows(fresh_syn)), 4))
    single_bind = bind_claim_citations(
        Claim("S", "甲 [R01] 乙 [R02]", ["R01", "R02"]),
        "question", ["R01", "R02"])
    cases.append(_case("citation_rows_count",
                       len(render_citation_rows([single_bind], fresh_syn)), 2))
    report = render_markdown(fresh_syn, analysis, [], cfg, toc)
    cases.append(_case("markdown_has_all_titles",
                       all(sec["title"] in report
                           for sec in _mini_payload()["sections"].values()),
                       True))
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("markdown_has_data_origin",
                       fresh_syn.data_origin in report, True))
    structure = render_structure_payload(fresh_syn, analysis, cfg)
    cases.append(_case("structure_json_serializable",
                       isinstance(json.dumps(structure, ensure_ascii=False,
                                             default=str), str), True))
    cases.append(_case("structure_has_dataset",
                       "dataset" in structure and "analysis" in structure, True))
    metrics_payload = render_metrics_payload(analysis)
    cases.append(_case("metrics_coverage_p50",
                       metrics_payload["coverage_percentiles"]["p50"],
                       1.0, tolerance=1e-9))
    cases.append(_case("self_test_payload_count",
                       render_self_test_payload(cases)["total"], len(cases)))
    cases.append(_case("verification_payload_sections",
                       render_verification_payload(
                           analysis, [])["section_order"],
                       list(REQUIRED_SECTIONS)))

    # --- I. 异常与边界 ---
    cases.append(_case("invalid_section_key_raises",
                       _expect_raises(
                           lambda: Section("bogus", "x", [], []),
                           SectionSchemaError), True))
    cases.append(_case("unknown_section_raises",
                       _expect_raises(
                           lambda: build_synthesis(
                               {"references": [], "sections": {"extra": {}}},
                               data_origin="X"),
                           SynthesisSchemaError), True))
    cases.append(_case("safe_int_bad", safe_int("not-a-number", 7), 7))
    cases.append(_case("safe_float_bad", safe_float("nan", 0.5), 0.5))
    cases.append(_case("authorship_bad_status",
                       len(validate_authorship(
                           {"author": "a", "status": "unknown",
                            "evidence_ref": "e", "recorded_at": ""})) >= 1,
                       True))
    class _CfgCtx:
        def __init__(self, values: dict[str, Any]) -> None:
            self.values = values

        def config_value(self, key: str, default: Any = None) -> Any:
            return self.values.get(key, default)

    overridden = effective_config(
        _CfgCtx({"min_section_chars": 123, "author_density_max": 0.9}), {})
    cases.append(_case("effective_config_ctx_override",
                       overridden["min_section_chars"], 123))
    cases.append(_case("effective_config_default_kept",
                       overridden["min_claim_chars"],
                       DEFAULT_MIN_CLAIM_CHARS))
    cases.append(_case("effective_config_payload_override",
                       effective_config(
                           _CfgCtx({}),
                           {"cluster_jaccard": 0.77})["cluster_jaccard"],
                       0.77))
    cases.append(_case("effective_config_ctx_beats_payload",
                       effective_config(
                           _CfgCtx({"cluster_jaccard": 0.33}),
                           {"cluster_jaccard": 0.77})["cluster_jaccard"],
                       0.33))
    return cases


# ---------------------------------------------------------------------------
# 11. 步骤主体
# ---------------------------------------------------------------------------


class Step024(Step):
    """024 review_synthesis：四段式综述综合、引用绑定与按作者罗列校验。"""

    SPEC_NUM = 24  # 与 steps_data.py 的 num=24 对应（审计按字面量校验）
    requires_human = True
    description = ("按问题—共识—矛盾—空白组织综述，校验四段齐全、不按作者罗列、"
                   "每段主张可回溯到输入文献库中的真实文献 ID")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.synthesis: ReviewSynthesis | None = None
        self.analysis: dict[str, Any] = {}
        self.structural_issues: list[ValidationIssue] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.synthesis = load_payload(self.ctx)
        assert self.synthesis is not None
        self.config = effective_config(self.ctx,
                                       self.synthesis.config_overrides)

    def _analyze(self) -> None:
        assert self.synthesis is not None
        self.structural_issues = validate_synthesis(self.synthesis,
                                                    self.config)
        self.analysis = analyze(self.synthesis, self.config)
        errors = [issue for issue in
                  (self.structural_issues + self.analysis["issues"])
                  if issue.is_error]
        if errors:
            raise MissingInputError(
                "综述材料未通过 024 验收标准，停止产出：\n  - "
                + "\n  - ".join(f"[{e.code}] {e.message}" for e in errors[:12]))

    def _write(self) -> list[Path]:
        assert self.synthesis is not None
        store = self.store
        syn = self.synthesis
        analysis = self.analysis
        config = self.config
        self.selftest_results = self_test()
        written: list[Path] = []

        written.append(store.write_json(
            ARTIFACT_STRUCTURE,
            render_structure_payload(syn, analysis, config)))
        written.append(store.write_csv(
            ARTIFACT_CLAIMS_CSV, render_claim_rows(syn),
            fieldnames=list(CLAIM_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_CITATIONS_CSV,
            render_citation_rows(analysis["bindings"], syn),
            fieldnames=list(CITATION_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_REFERENCES_CSV, render_reference_rows(syn),
            fieldnames=list(REFERENCE_CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_METRICS_JSON, render_metrics_payload(analysis)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        all_issues = self.structural_issues + analysis["issues"]
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(analysis, all_issues)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态
        # 与最终实际状态一致（照 001/002 的做法）。
        toc = analysis["toc"]
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(syn, analysis, preview_checks,
                                         config, toc)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(syn, analysis, final_checks,
                                       config, toc)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        assert self.synthesis is not None
        syn = self.synthesis
        analysis = self.analysis
        all_issues = self.structural_issues + analysis["issues"]
        metrics = analysis["metrics"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": len(syn.sections),
                "reference_count": len(syn.references),
                "claim_count_after_dedup": syn.total_claims,
                "dangling_citation_count": len(analysis["dangling"]),
                "duplicate_claims_removed": len(analysis["removed_claims"]),
                "cluster_count": len(analysis["clusters"]),
                "cross_reference_edges": len(analysis["cross_edges"]),
                "author_listing_sections": [k for k, m in metrics.items()
                                            if m.is_author_listing],
                "toc_entries": len(analysis["toc"]),
                "mean_topic_coverage": (
                    sum(m.topic_coverage for m in metrics.values())
                    / len(metrics) if metrics else 0.0),
                "error_count": sum(1 for i in all_issues if i.is_error),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": syn.data_origin,
                "upstream_present": list(syn.upstream_present),
            },
            note="章节、主张、文献与引用均来自输入材料；程序只做结构化、"
                 "引用绑定、按作者罗列检测与验收，不代写正文、不新增文献",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 024 三条验收标准逐条转成基于产物内容/真实结果的复核断言。"""
        syn = self.synthesis
        if syn is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        try:
            structure = self.store.read_json(ARTIFACT_STRUCTURE)
        except (FileNotFoundError, OSError, ValueError):
            structure = {}
        dataset = structure.get("dataset", {})
        ana = structure.get("analysis", {})
        sections = dataset.get("sections", {})
        bindings = ana.get("bindings", [])
        known_ids = {r.get("id", "") for r in dataset.get("references", [])}
        signals = ana.get("signals", {})
        metrics = ana.get("metrics", {})
        toc = ana.get("toc", [])
        try:
            verification = self.store.read_json(ARTIFACT_VERIFICATION)
        except (FileNotFoundError, OSError, ValueError):
            verification = {}

        checks: list[Check] = []

        # 验收一：四段结构齐全
        checks.append(Check(
            "four_sections_present",
            all(key in sections for key in REQUIRED_SECTIONS)
            and len(sections) == len(REQUIRED_SECTIONS),
            f"产物含 {len(sections)} 段：{sorted(sections)}，要求四段齐全",
            ARTIFACT_STRUCTURE))
        checks.append(Check(
            "sections_in_canonical_order",
            [item.get("key") for item in toc] == list(REQUIRED_SECTIONS),
            "目录章节顺序为 问题→共识→矛盾→空白", ARTIFACT_STRUCTURE))
        checks.append(Check(
            "every_section_has_title_body_claims",
            bool(sections) and all(
                str(sec.get("title", "")).strip()
                and bool(sec.get("claims"))
                and all(str(c.get("text", "")).strip()
                        for c in sec.get("claims", []))
                for sec in sections.values()),
            "每段均有标题、主张与正文", ARTIFACT_STRUCTURE))
        checks.append(Check(
            "toc_numbering_continuous",
            [item.get("index") for item in toc]
            == list(range(1, len(REQUIRED_SECTIONS) + 1)),
            f"章节编号 {[item.get('index') for item in toc]}",
            ARTIFACT_METRICS_JSON))

        # 验收二：不按作者罗列
        checks.append(Check(
            "no_author_listing_in_sections",
            bool(signals) and all(
                not s.get("is_author_listing") for s in signals.values()),
            "各段作者姓名密度/枚举句式/作者式标题均未触发按作者罗列",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "author_density_below_threshold",
            bool(signals) and all(
                float(s.get("author_density", 1.0))
                <= float(self.config["author_density_max"])
                for s in signals.values()),
            f"作者姓名密度上限 {self.config['author_density_max']}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "no_author_enumeration_sentences",
            bool(signals) and all(
                int(s.get("enumeration_count", 1))
                < int(self.config["author_enumeration_max"])
                or int(s.get("enumeration_count", 1)) == 0
                for s in signals.values()),
            "各段枚举句式命中数未超阈值", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_author_style_headings",
            all(not is_author_heading(str(sec.get("title", "")))
                for sec in sections.values()),
            "章节标题均非作者+年份式小标题", ARTIFACT_STRUCTURE))

        # 验收三：每段可回溯到具体文献
        checks.append(Check(
            "all_citations_bound_to_real_references",
            bool(bindings) and not ana.get("dangling")
            and all(set(b.get("bound", [])).issubset(known_ids)
                    and not b.get("dangling") for b in bindings),
            f"全部引用落在输入文献库 {sorted(known_ids)}，悬空 "
            f"{len(ana.get('dangling', []))} 个", ARTIFACT_CITATIONS_CSV))
        checks.append(Check(
            "every_claim_traceable",
            bool(bindings) and all(b.get("traceable") for b in bindings),
            f"{sum(1 for b in bindings if b.get('traceable'))}"
            f"/{len(bindings)} 条主张引用可回溯", ARTIFACT_STRUCTURE))
        checks.append(Check(
            "citation_declared_inline_consistent",
            bool(bindings) and all(b.get("consistent") for b in bindings),
            "每条主张的声明引用与内联标记一致", ARTIFACT_STRUCTURE))
        per_section_trace: dict[str, list[bool]] = {}
        for binding in bindings:
            per_section_trace.setdefault(binding.get("section_key", ""), []) \
                .append(bool(binding.get("traceable")))
        checks.append(Check(
            "every_section_traceable",
            all(per_section_trace.get(key)
                and all(per_section_trace[key]) for key in REQUIRED_SECTIONS),
            f"各段可回溯主张数 "
            f"{ {k: sum(per_section_trace.get(k, [])) for k in REQUIRED_SECTIONS} }",
            ARTIFACT_CITATIONS_CSV))
        rebuilt_claims = [Claim.from_dict(c)
                          for sec in sections.values()
                          for c in sec.get("claims", [])]
        duplicate_pairs = find_near_duplicate_pairs(
            rebuilt_claims, float(self.config["dedupe_similarity"]))
        checks.append(Check(
            "claims_deduplicated",
            not duplicate_pairs,
            f"去重后残留近重复主张对 {len(duplicate_pairs)} 组",
            ARTIFACT_VERIFICATION))
        all_rebuilt = rebuilt_claims
        checks.append(Check(
            "polarity_and_strength_valid",
            bool(all_rebuilt) and all(
                c.polarity in POLARITIES and c.strength in STRENGTHS
                for c in all_rebuilt),
            "证据极性与强度标注均取合法枚举", ARTIFACT_CLAIMS_CSV))
        edges = ana.get("cross_edges", [])
        checks.append(Check(
            "cross_reference_consistent",
            bool(edges) and all(e.get("valid") for e in edges),
            f"共识—矛盾—空白交叉引用 {len(edges)} 条全部合法",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "topic_coverage_adequate",
            bool(metrics) and all(
                float(m.get("topic_coverage", 0.0))
                >= float(self.config["min_topic_coverage"])
                for m in metrics.values()),
            f"主题覆盖度下限 {self.config['min_topic_coverage']}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "section_length_adequate",
            bool(metrics) and all(
                int(m.get("char_count", 0))
                >= int(self.config["min_section_chars"])
                for m in metrics.values()),
            f"段落正文长度下限 {self.config['min_section_chars']} 字符",
            ARTIFACT_METRICS_JSON))

        # 产物内容 / 一致性 / 自测
        try:
            roundtrip_ok = (
                ReviewSynthesis.from_dict(dataset).to_dict() == dataset)
        except (SectionSchemaError, SynthesisSchemaError, TypeError,
                ValueError, KeyError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip", roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_STRUCTURE))
        try:
            claim_csv = io.read_csv(self.store.resolve(ARTIFACT_CLAIMS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            claim_csv = []
        checks.append(Check(
            "claim_csv_row_count_matches",
            len(claim_csv) == syn.total_claims,
            f"主张 CSV {len(claim_csv)} 行 == 去重后主张 {syn.total_claims}",
            ARTIFACT_CLAIMS_CSV))
        try:
            citation_csv = io.read_csv(
                self.store.resolve(ARTIFACT_CITATIONS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            citation_csv = []
        expected_citation_rows = len(render_citation_rows(
            self.analysis["bindings"], syn))
        checks.append(Check(
            "citation_csv_row_count_matches",
            len(citation_csv) == expected_citation_rows,
            f"引用绑定 CSV {len(citation_csv)} 行 == 复算 "
            f"{expected_citation_rows}", ARTIFACT_CITATIONS_CSV))
        try:
            reference_csv = io.read_csv(
                self.store.resolve(ARTIFACT_REFERENCES_CSV))
        except (FileNotFoundError, OSError, ValueError):
            reference_csv = []
        checks.append(Check(
            "reference_csv_row_count_matches",
            len(reference_csv) == len(syn.references),
            f"文献库 CSV {len(reference_csv)} 行 == 输入文献 "
            f"{len(syn.references)} 条", ARTIFACT_REFERENCES_CSV))
        section_titles = [str(sec.get("title", ""))
                          for sec in sections.values()]
        checks.append(Check(
            "markdown_contains_all_section_titles",
            bool(report_text) and all(t in report_text
                                      for t in section_titles),
            "Markdown 报告含全部四段标题", ARTIFACT_MD))
        checks.append(Check(
            "markdown_contains_all_claim_ids",
            bool(report_text) and all(
                claim.id in report_text for _, claim in syn.all_claims),
            "Markdown 报告含全部主张 id（便于逐条回溯）", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and syn.data_origin in report_text,
            f"报告声明数据来源 {syn.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "no_blocking_schema_errors",
            verification.get("issue_counts", {}).get("error", 1) == 0,
            f"阻断性校验错误 "
            f"{verification.get('issue_counts', {}).get('error', -1)} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 "
            f"{sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step024


# ---------------------------------------------------------------------------
# 12. 独立 CLI：--self-test / --selftest / --list-tests
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 024 review_synthesis：四段式综述综合与可回溯校验")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不依赖任何外部文件）")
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

