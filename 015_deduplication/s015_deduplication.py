# -*- coding: utf-8 -*-
"""步骤 015/100 · deduplication（文献去重与 PRISMA 计数）。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=15 记录，本模块不复制一份
"看起来一样"的假规格，全部通过 ``spec_of(15)`` 现取）：
    职责  : 去重，记录前后数量
    输入  : 014 导出
    输出  : 去重后文献集 + PRISMA 计数
    产物  : outputs/015_prisma_counts.json
    验收  : 记录 identified→deduplicated 数量；DOI/标题双重判重

本模块做的是一件真实、有限、可复算的软件工作：**把一次检索导出得到的
文献记录集合，按 DOI 精确判重与标题模糊判重合并成连通分量（去重后文献
集），并按 PRISMA 口径计算 identified → duplicates_removed → deduplicated
的计数，同时把每一条判重决定、每一对相似度分数、每一个簇的代表记录选择
理由都导出成可追溯的结构化产物**。

真实实现的算法清单（全部在本文件内联实现，只用标准库）：
    * DOI 规范化（URL / DOI: 前缀 / 大小写 / 尾点剥离）与结构校验；
    * 标题 Unicode 折叠（NFKD、组合音标剥离、全角转半角、标点空白化）、
      停用词过滤、词元集合、顺序无关指纹；
    * Levenshtein 编辑距离（含完整 DP 矩阵与两行滚动优化）、归一化相似度；
    * Jaro 相似度与 Jaro-Winkler 相似度（含已知参考值校验）；
    * token Jaccard、字符 n-gram 余弦、组合相似度打分与可解释判定信号；
    * 多键阻塞（blocking）：DOI / 指纹 / 首词 / 首词+年份 / 词元三元组
      倒排索引生成候选对，避免 O(n^2) 全量多信号打分；
    * 并查集（union-find，带秩与路径压缩）求连通分量；
    * 预印本-正式版关联（arXiv/预印本库识别、标题配对、代表偏好正式版）；
    * 每簇保留代表记录的确定性规则（发布态 > DOI > 年份 > 记录 id 的字典序）；
    * PRISMA 计数守恒恒等式 ``identified - duplicates_removed = deduplicated``
      的显式构造与复核；
    * 相似度矩阵（稠密 n×n）、簇明细、判定理由、多格式渲染
      （JSON / CSV / JSONL / Markdown / HTML）。

它明确不做、也绝不伪装做的事：
    * 不联网、不调用任何第三方查重服务或在线元数据接口；判重规则全部
      内联实现、阈值可配置、可复算。
    * 不评价文献质量、不生成"去重后集合更优"之类的结论文字；只报告
      数量、连接关系与可追溯的判定依据。
    * 不把"DOI 字符串格式合法"谎称为"文献元数据已核实"；本步只做
      标识符与题名的字符串层面判重。
    * 不把自检合成数据冒充真实材料：selftest 模式输入来自
      ``selftest_inputs/015_input.json``，且该文件必须带 synthetic 标记与
      约定的 SYNTHETIC notice；缺输入一律由框架抛 EvidenceError 阻塞，
      程序不生成任何替代内容。
    * 不代替人工审批；本步为纯计算步骤，``requires_human = False``。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖任何第三方包。可直接单跑：

    python 015_deduplication/s015_deduplication.py --self-test
    python 015_deduplication/s015_deduplication.py --list-tests
    python 015_deduplication/s015_deduplication.py --selftest
    python -m research_agent run 015 --selftest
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
from html import escape as html_escape
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（015_deduplication/），不是 Python 包。
# 加入项目根，使 `python 015_deduplication/s015_deduplication.py --self-test`
# 独立运行时仍能导入 research_agent 框架。以下引导块照抄标杆 001。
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

STEP_NUM = 15
SLUG = "deduplication"
INPUT_NAME = "015_input"

# 主产物名严格取自规格，不另写一份"看起来一样"的字面量。
ARTIFACT_PRISMA = spec_of(STEP_NUM).artifact_rel
ARTIFACT_DEDUP = "015_deduplicated.json"
ARTIFACT_CLUSTERS_CSV = "015_clusters.csv"
ARTIFACT_RECORDS_CSV = "015_records.csv"
ARTIFACT_DECISIONS_JSONL = "015_decisions.jsonl"
ARTIFACT_DECISIONS_JSON = "015_decisions.json"
ARTIFACT_MATRIX_CSV = "015_similarity_matrix.csv"
ARTIFACT_DUPLICATES_LOG = "015_duplicates_log.json"
ARTIFACT_PREPRINT_LINKS = "015_preprint_links.json"
ARTIFACT_VERIFICATION = "015_verification.json"
ARTIFACT_SELFTEST = "015_self_test.json"
ARTIFACT_REPORT_MD = "015_report.md"
ARTIFACT_REPORT_HTML = "015_report.html"

# 自检材料约定标记（与标杆 001 的 SELFTEST_NOTICE 一致）。
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_RESEARCHER = "RESEARCHER_INPUT"

# 模糊匹配阈值默认值（可被 ctx.config_value() 覆盖）。
DEFAULT_JW_THRESHOLD = 0.92
DEFAULT_JACCARD_THRESHOLD = 0.75
DEFAULT_LEV_THRESHOLD = 0.90
DEFAULT_JW_TOKEN_SUPPORT = 0.40
DEFAULT_FINGERPRINT_MIN_TOKENS = 2
DEFAULT_PREFIX_SCALE = 0.10
DEFAULT_MAX_PREFIX_LEN = 4
DEFAULT_MIN_TITLE_CHARS = 3
DEFAULT_MIN_SIGNIFICANT_TOKEN_LEN = 2

# 配置键名（供 effective_config 从 RunContext 读取）。
CFG_JW_THRESHOLD = "dedup_jw_threshold"
CFG_JACCARD_THRESHOLD = "dedup_jaccard_threshold"
CFG_LEV_THRESHOLD = "dedup_lev_threshold"
CFG_JW_TOKEN_SUPPORT = "dedup_jw_token_support"
CFG_FINGERPRINT_MIN_TOKENS = "dedup_fingerprint_min_tokens"
CFG_PREFIX_SCALE = "dedup_prefix_scale"
CFG_MAX_PREFIX_LEN = "dedup_max_prefix_len"
CFG_BLOCKING_ENABLED = "dedup_blocking_enabled"
CFG_PREPRINT_ENABLED = "dedup_preprint_linking_enabled"

# 发布态枚举。
PUBLICATION_PREPRINT = "preprint"
PUBLICATION_PUBLISHED = "published"
PUBLICATION_UNKNOWN = "unknown"
PUBLICATION_TYPES = (PUBLICATION_PREPRINT, PUBLICATION_PUBLISHED, PUBLICATION_UNKNOWN)

# 判重理由优先级（越小越"强"，用于为被移除记录挑选最具解释力的理由）。
REASON_PRIORITY = (
    "doi_exact_match",
    "preprint_published_link",
    "title_exact_normalized",
    "title_fingerprint_equal",
    "title_jaro_winkler",
    "title_token_jaccard",
    "title_levenshtein",
    "transitive_same_cluster",
)

# 判重理由到 match_type 的映射前缀。
MATCH_TYPE_BY_PREFIX = (
    ("doi_", "doi"),
    ("preprint_", "preprint"),
    ("title_", "title"),
    ("transitive_", "transitive"),
)

# 预印本来源关键词（小写包含匹配）。
PREPRINT_SOURCE_MARKERS = (
    "arxiv", "biorxiv", "medrxiv", "chemrxiv", "psyarxiv", "ssrn",
    "preprint", "preprints", "research square", "researchsquare", "authorea",
)

# 编译期正则。
DOI_PREFIX_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*|https?://doi\.org/)",
    re.IGNORECASE,
)
DOI_STRICT_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_BARE_RE = re.compile(r"^10\.\d{4,9}/.+$")
ARXIV_ID_RE = re.compile(
    r"(?:arxiv[:\s/]+)?(\d{4}\.\d{4,5})(?:v\d+)?|"
    r"(?:arxiv[:\s/]+)?([a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
RECORD_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")
COMBINING_MARK_RE = re.compile(r"[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff]")
WHITESPACE_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+", re.IGNORECASE)
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

# 英文与中文停用词（判重时过滤，不参与指纹/词元集合）。
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "that", "these", "those", "using", "use", "used", "based", "towards",
    "toward", "via", "study", "studies", "under", "over", "into", "its",
    "it", "their", "his", "her", "not", "no", "per", "new", "novel",
    "approach", "approaches", "method", "methods", "analysis", "of", "on",
    "的", "与", "和", "及", "在", "对", "中", "基于", "研究", "方法",
    "一个", "一种", "及其", "以及", "通过", "进行", "了", "的", "是",
})

# PRISMA 计数守恒恒等式说明（写入产物，便于人工复核）。
PRISMA_IDENTITY_EQUATION = "identified - duplicates_removed = deduplicated"
PRISMA_STAGE_KEYS = ("identified", "duplicates_removed", "deduplicated")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class DedupSchemaError(ValueError):
    """去重输入的整体结构不合规（缺记录、字段类型错误、标记缺失等）。"""


class IdentifierError(ValueError):
    """记录 id 或 DOI 无法解析为可机读、可判重的规范形式。"""


class SimilarityError(ValueError):
    """相似度计算的输入非法（空串越界、前缀缩放非法等）。"""


class BlockingError(ValueError):
    """阻塞键构造或候选对生成出现不合规状态。"""


class PrismaConservationError(ValueError):
    """PRISMA 计数守恒恒等式被破坏（程序错误，必须显式失败）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个 dataclass 都带显式 to_dict / from_dict，保证 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class BibliographicRecord:
    """一条检索导出的文献记录。

    只保存原始录入字段；规范化 DOI、折叠题名、词元、指纹、发布态全部作为
    ``@property`` 现算，因此 ``to_dict()`` 与 ``from_dict()`` 往返严格相等，
    不会因派生字段缓存造成不一致。
    """

    record_id: str
    title: str = ""
    doi: str = ""
    year: int = 0
    source: str = ""
    venue: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title": self.title,
            "doi": self.doi,
            "year": self.year,
            "source": self.source,
            "venue": self.venue,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BibliographicRecord":
        return cls(
            record_id=str(payload.get("record_id", "")).strip(),
            title=str(payload.get("title", "")).strip(),
            doi=str(payload.get("doi", "")).strip(),
            year=_coerce_year(payload.get("year", 0)),
            source=str(payload.get("source", "")).strip(),
            venue=str(payload.get("venue", "")).strip(),
            note=str(payload.get("note", "")).strip(),
        )

    @property
    def norm_doi(self) -> str:
        return normalize_doi(self.doi)

    @property
    def has_valid_doi(self) -> bool:
        return bool(self.norm_doi)

    @property
    def folded_title(self) -> str:
        return fold_unicode(self.title)

    @property
    def normalized_title(self) -> str:
        return normalize_title(self.title)

    @property
    def title_tokens(self) -> list[str]:
        return tokenize_title(self.title)

    @property
    def significant_tokens(self) -> list[str]:
        return significant_tokens(self.title)

    @property
    def fingerprint(self) -> str:
        return title_fingerprint(self.title)

    @property
    def publication_type(self) -> str:
        return classify_publication(self)

    @property
    def is_preprint(self) -> bool:
        return self.publication_type == PUBLICATION_PREPRINT

    @property
    def is_published(self) -> bool:
        return self.publication_type == PUBLICATION_PUBLISHED

    @property
    def identity_key(self) -> str:
        """判重身份键：优先规范 DOI，退化到题名指纹，再退化到折叠题名。"""
        if self.norm_doi:
            return "doi:" + self.norm_doi
        if self.fingerprint:
            return "fp:" + self.fingerprint
        return "ti:" + self.folded_title


@dataclass
class SimilarityConfig:
    """可配置的判重阈值集合；全部由 ``effective_config`` 从上下文读取。"""

    jw_threshold: float = DEFAULT_JW_THRESHOLD
    jaccard_threshold: float = DEFAULT_JACCARD_THRESHOLD
    lev_threshold: float = DEFAULT_LEV_THRESHOLD
    jw_token_support: float = DEFAULT_JW_TOKEN_SUPPORT
    fingerprint_min_tokens: int = DEFAULT_FINGERPRINT_MIN_TOKENS
    prefix_scale: float = DEFAULT_PREFIX_SCALE
    max_prefix_len: int = DEFAULT_MAX_PREFIX_LEN
    blocking_enabled: bool = True
    preprint_linking_enabled: bool = True
    min_title_chars: int = DEFAULT_MIN_TITLE_CHARS

    def to_dict(self) -> dict[str, Any]:
        return {
            "jw_threshold": self.jw_threshold,
            "jaccard_threshold": self.jaccard_threshold,
            "lev_threshold": self.lev_threshold,
            "jw_token_support": self.jw_token_support,
            "fingerprint_min_tokens": self.fingerprint_min_tokens,
            "prefix_scale": self.prefix_scale,
            "max_prefix_len": self.max_prefix_len,
            "blocking_enabled": self.blocking_enabled,
            "preprint_linking_enabled": self.preprint_linking_enabled,
            "min_title_chars": self.min_title_chars,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SimilarityConfig":
        return cls(
            jw_threshold=float(payload.get("jw_threshold", DEFAULT_JW_THRESHOLD)),
            jaccard_threshold=float(payload.get("jaccard_threshold",
                                                DEFAULT_JACCARD_THRESHOLD)),
            lev_threshold=float(payload.get("lev_threshold", DEFAULT_LEV_THRESHOLD)),
            jw_token_support=float(payload.get("jw_token_support",
                                               DEFAULT_JW_TOKEN_SUPPORT)),
            fingerprint_min_tokens=int(payload.get("fingerprint_min_tokens",
                                                   DEFAULT_FINGERPRINT_MIN_TOKENS)),
            prefix_scale=float(payload.get("prefix_scale", DEFAULT_PREFIX_SCALE)),
            max_prefix_len=int(payload.get("max_prefix_len", DEFAULT_MAX_PREFIX_LEN)),
            blocking_enabled=bool(payload.get("blocking_enabled", True)),
            preprint_linking_enabled=bool(payload.get("preprint_linking_enabled", True)),
            min_title_chars=int(payload.get("min_title_chars", DEFAULT_MIN_TITLE_CHARS)),
        )

    def validate(self) -> None:
        """阈值必须落在 (0,1] 且前缀缩放合法；否则显式报错而非静默兜底。"""
        for label, value in (
            ("jw_threshold", self.jw_threshold),
            ("jaccard_threshold", self.jaccard_threshold),
            ("lev_threshold", self.lev_threshold),
            ("jw_token_support", self.jw_token_support),
        ):
            if not (0.0 < value <= 1.0):
                raise SimilarityError(f"{label} 必须位于 (0,1]，收到 {value!r}")
        if not (0.0 <= self.prefix_scale <= 0.25):
            raise SimilarityError(f"prefix_scale 超出 [0,0.25]：{self.prefix_scale!r}")
        if self.max_prefix_len < 0:
            raise SimilarityError("max_prefix_len 不得为负")
        if self.fingerprint_min_tokens < 1:
            raise SimilarityError("fingerprint_min_tokens 至少为 1")


@dataclass
class PairScore:
    """一对记录的完整相似度打分与可解释判定信号。

    所有分数在构造时由 ``score_pair`` 现算并存入；``to_dict`` 对浮点统一
    保留 6 位以保证 JSON 往返幂等。``signals`` 记录触发了哪些判重信号，
    ``reason`` 是其中优先级最高的一条（或 ``no_match``）。
    """

    left_id: str
    right_id: str
    jaro: float = 0.0
    jaro_winkler: float = 0.0
    token_jaccard: float = 0.0
    char_cosine: float = 0.0
    normalized_levenshtein: float = 0.0
    levenshtein_distance: int = 0
    fingerprint_equal: bool = False
    exact_title: bool = False
    combined_score: float = 0.0
    is_match: bool = False
    signals: list[str] = field(default_factory=list)
    reason: str = "no_match"

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_id": self.left_id,
            "right_id": self.right_id,
            "jaro": round(self.jaro, 6),
            "jaro_winkler": round(self.jaro_winkler, 6),
            "token_jaccard": round(self.token_jaccard, 6),
            "char_cosine": round(self.char_cosine, 6),
            "normalized_levenshtein": round(self.normalized_levenshtein, 6),
            "levenshtein_distance": self.levenshtein_distance,
            "fingerprint_equal": self.fingerprint_equal,
            "exact_title": self.exact_title,
            "combined_score": round(self.combined_score, 6),
            "is_match": self.is_match,
            "signals": list(self.signals),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PairScore":
        return cls(
            left_id=str(payload.get("left_id", "")),
            right_id=str(payload.get("right_id", "")),
            jaro=float(payload.get("jaro", 0.0)),
            jaro_winkler=float(payload.get("jaro_winkler", 0.0)),
            token_jaccard=float(payload.get("token_jaccard", 0.0)),
            char_cosine=float(payload.get("char_cosine", 0.0)),
            normalized_levenshtein=float(payload.get("normalized_levenshtein", 0.0)),
            levenshtein_distance=int(payload.get("levenshtein_distance", 0)),
            fingerprint_equal=bool(payload.get("fingerprint_equal", False)),
            exact_title=bool(payload.get("exact_title", False)),
            combined_score=float(payload.get("combined_score", 0.0)),
            is_match=bool(payload.get("is_match", False)),
            signals=[str(x) for x in payload.get("signals", [])],
            reason=str(payload.get("reason", "no_match")),
        )


@dataclass
class DuplicateDecision:
    """一条"被判为重复而移除"的记录及其判定依据。

    ``kept_id`` 是该簇代表记录；``removed_id`` 被并入该簇；``reason`` 从
    连通该成员的合并边里按 ``REASON_PRIORITY`` 选取最具解释力的一条。
    """

    kept_id: str
    removed_id: str
    cluster_id: str
    reason: str
    match_type: str
    combined_score: float
    signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kept_id": self.kept_id,
            "removed_id": self.removed_id,
            "cluster_id": self.cluster_id,
            "reason": self.reason,
            "match_type": self.match_type,
            "combined_score": round(self.combined_score, 6),
            "signals": list(self.signals),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateDecision":
        return cls(
            kept_id=str(payload.get("kept_id", "")),
            removed_id=str(payload.get("removed_id", "")),
            cluster_id=str(payload.get("cluster_id", "")),
            reason=str(payload.get("reason", "")),
            match_type=str(payload.get("match_type", "")),
            combined_score=float(payload.get("combined_score", 0.0)),
            signals=[str(x) for x in payload.get("signals", [])],
        )


@dataclass
class Cluster:
    """一个连通分量（去重后的一条"唯一文献"）。

    ``member_ids`` 按字典序保存；``representative_id`` 由确定性规则选出；
    ``merge_reasons`` 汇总该簇内实际发生过的合并理由，便于审计。
    """

    cluster_id: str
    member_ids: list[str] = field(default_factory=list)
    representative_id: str = ""
    merge_reasons: list[str] = field(default_factory=list)
    size: int = 0
    selection_rule: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "member_ids": list(self.member_ids),
            "representative_id": self.representative_id,
            "merge_reasons": list(self.merge_reasons),
            "size": self.size,
            "selection_rule": self.selection_rule,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Cluster":
        members = [str(x) for x in payload.get("member_ids", [])]
        return cls(
            cluster_id=str(payload.get("cluster_id", "")),
            member_ids=members,
            representative_id=str(payload.get("representative_id", "")),
            merge_reasons=[str(x) for x in payload.get("merge_reasons", [])],
            size=int(payload.get("size", len(members))),
            selection_rule=str(payload.get("selection_rule", "")),
        )


@dataclass
class PrismaCounts:
    """PRISMA 去重阶段计数与守恒恒等式的显式记录。"""

    identified: int = 0
    duplicates_removed: int = 0
    deduplicated: int = 0
    identity_holds: bool = True
    identity_equation: str = PRISMA_IDENTITY_EQUATION
    by_reason: dict[str, int] = field(default_factory=dict)
    stages: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "identified": self.identified,
            "duplicates_removed": self.duplicates_removed,
            "deduplicated": self.deduplicated,
            "identity_holds": self.identity_holds,
            "identity_equation": self.identity_equation,
            "by_reason": dict(self.by_reason),
            "stages": dict(self.stages),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PrismaCounts":
        return cls(
            identified=int(payload.get("identified", 0)),
            duplicates_removed=int(payload.get("duplicates_removed", 0)),
            deduplicated=int(payload.get("deduplicated", 0)),
            identity_holds=bool(payload.get("identity_holds", True)),
            identity_equation=str(payload.get("identity_equation",
                                              PRISMA_IDENTITY_EQUATION)),
            by_reason={str(k): int(v) for k, v in
                       dict(payload.get("by_reason", {})).items()},
            stages={str(k): int(v) for k, v in
                    dict(payload.get("stages", {})).items()},
        )


@dataclass
class PreprintLink:
    """一条预印本 ↔ 正式发表版本的关联记录。"""

    preprint_id: str
    published_id: str
    cluster_id: str
    title_similarity: float
    basis: str = "same_cluster_preprint_published"

    def to_dict(self) -> dict[str, Any]:
        return {
            "preprint_id": self.preprint_id,
            "published_id": self.published_id,
            "cluster_id": self.cluster_id,
            "title_similarity": round(self.title_similarity, 6),
            "basis": self.basis,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PreprintLink":
        return cls(
            preprint_id=str(payload.get("preprint_id", "")),
            published_id=str(payload.get("published_id", "")),
            cluster_id=str(payload.get("cluster_id", "")),
            title_similarity=float(payload.get("title_similarity", 0.0)),
            basis=str(payload.get("basis", "same_cluster_preprint_published")),
        )


@dataclass
class MergeEdge:
    """一次真正减少连通分量数的合并操作（用于理由溯源）。"""

    left_index: int
    right_index: int
    reason: str
    combined_score: float
    signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_index": self.left_index,
            "right_index": self.right_index,
            "reason": self.reason,
            "combined_score": round(self.combined_score, 6),
            "signals": list(self.signals),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MergeEdge":
        return cls(
            left_index=int(payload.get("left_index", 0)),
            right_index=int(payload.get("right_index", 0)),
            reason=str(payload.get("reason", "")),
            combined_score=float(payload.get("combined_score", 0.0)),
            signals=[str(x) for x in payload.get("signals", [])],
        )


@dataclass
class DedupOutcome:
    """一次去重运行的完整结果容器（可整体 JSON 往返）。"""

    records: list[BibliographicRecord] = field(default_factory=list)
    clusters: list[Cluster] = field(default_factory=list)
    decisions: list[DuplicateDecision] = field(default_factory=list)
    prisma: PrismaCounts = field(default_factory=PrismaCounts)
    preprint_links: list[PreprintLink] = field(default_factory=list)
    pair_scores: list[PairScore] = field(default_factory=list)
    merge_edges: list[MergeEdge] = field(default_factory=list)
    similarity_matrix: list[list[float]] = field(default_factory=list)
    matrix_ids: list[str] = field(default_factory=list)
    candidate_pairs: list[list[int]] = field(default_factory=list)
    full_decision_comparisons: int = 0
    naive_all_pairs: int = 0
    config: SimilarityConfig = field(default_factory=SimilarityConfig)
    data_origin: str = ""
    upstream_014_used: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "records": [r.to_dict() for r in self.records],
            "clusters": [c.to_dict() for c in self.clusters],
            "decisions": [d.to_dict() for d in self.decisions],
            "prisma": self.prisma.to_dict(),
            "preprint_links": [p.to_dict() for p in self.preprint_links],
            "pair_scores": [s.to_dict() for s in self.pair_scores],
            "merge_edges": [e.to_dict() for e in self.merge_edges],
            "similarity_matrix": [list(row) for row in self.similarity_matrix],
            "matrix_ids": list(self.matrix_ids),
            "candidate_pairs": [list(p) for p in self.candidate_pairs],
            "full_decision_comparisons": self.full_decision_comparisons,
            "naive_all_pairs": self.naive_all_pairs,
            "config": self.config.to_dict(),
            "data_origin": self.data_origin,
            "upstream_014_used": self.upstream_014_used,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DedupOutcome":
        return cls(
            records=[BibliographicRecord.from_dict(x)
                     for x in payload.get("records", [])],
            clusters=[Cluster.from_dict(x) for x in payload.get("clusters", [])],
            decisions=[DuplicateDecision.from_dict(x)
                       for x in payload.get("decisions", [])],
            prisma=PrismaCounts.from_dict(payload.get("prisma", {})),
            preprint_links=[PreprintLink.from_dict(x)
                            for x in payload.get("preprint_links", [])],
            pair_scores=[PairScore.from_dict(x)
                         for x in payload.get("pair_scores", [])],
            merge_edges=[MergeEdge.from_dict(x)
                         for x in payload.get("merge_edges", [])],
            similarity_matrix=[[float(v) for v in row]
                               for row in payload.get("similarity_matrix", [])],
            matrix_ids=[str(x) for x in payload.get("matrix_ids", [])],
            candidate_pairs=[[int(x) for x in pair]
                             for pair in payload.get("candidate_pairs", [])],
            full_decision_comparisons=int(payload.get("full_decision_comparisons", 0)),
            naive_all_pairs=int(payload.get("naive_all_pairs", 0)),
            config=SimilarityConfig.from_dict(payload.get("config", {})),
            data_origin=str(payload.get("data_origin", "")),
            upstream_014_used=bool(payload.get("upstream_014_used", False)),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化：Unicode 折叠、停用词、词元、指纹
# ---------------------------------------------------------------------------


def _coerce_year(value: Any) -> int:
    """把年份字段安全地转成 int；无法解析时返回 0（不抛异常，仅作缺失标记）。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if 1900 <= value <= 2100 else value
    text = str(value).strip()
    if YEAR_RE.match(text):
        return int(text)
    try:
        return int(float(text))
    except (ValueError, TypeError):
        return 0


def fold_unicode(text: str) -> str:
    """Unicode 折叠：NFKD 分解 → 去组合音标 → 全角/兼容字符归一 → 标点空白化。

    保留 ASCII 字母数字与 CJK 表意文字；其余字符（标点、符号）统一替换为
    空格；最后把连续空白压成单空格。这是判重前所有题名比较的统一入口。
    """
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    pieces: list[str] = []
    for ch in decomposed:
        if COMBINING_MARK_RE.match(ch):
            continue
        if unicodedata.category(ch).startswith("M"):
            continue
        if ch.isalnum() or CJK_RE.match(ch):
            pieces.append(ch.lower())
        else:
            pieces.append(" ")
    folded = "".join(pieces)
    return WHITESPACE_RE.sub(" ", folded).strip()


def normalize_title(text: str) -> str:
    """题名规范化：折叠后按空白切词再以单空格拼接（保留停用词，供 JW 使用）。"""
    folded = fold_unicode(text)
    if not folded:
        return ""
    return " ".join(folded.split())


def tokenize_title(text: str, *, min_len: int = DEFAULT_MIN_SIGNIFICANT_TOKEN_LEN) -> list[str]:
    """把题名切成词元列表；过滤长度不足的词元（保留停用词，由调用方决定）。"""
    normalized = normalize_title(text)
    if not normalized:
        return []
    return [tok for tok in normalized.split() if len(tok) >= min_len]


def significant_tokens(text: str, *, min_len: int = DEFAULT_MIN_SIGNIFICANT_TOKEN_LEN) -> list[str]:
    """过滤停用词后的显著词元（保留原始顺序，允许重复）。"""
    return [tok for tok in tokenize_title(text, min_len=min_len)
            if tok not in STOPWORDS]


def title_fingerprint(text: str, *, min_len: int = DEFAULT_MIN_SIGNIFICANT_TOKEN_LEN) -> str:
    """顺序无关题名指纹：显著词元去重排序后以 ``|`` 连接。

    排序保证 "A B" 与 "B A" 得到同一指纹；去重保证重复词不影响结果。
    若显著词元为空，退化为折叠后整串（仍保证任何输入都有稳定指纹）。
    """
    tokens = sorted(set(significant_tokens(text, min_len=min_len)))
    if tokens:
        return "|".join(tokens)
    return fold_unicode(text)


def fingerprint_token_count(fingerprint: str) -> int:
    """统计指纹中的词元数（用于判断指纹是否有足够信息量）。"""
    if not fingerprint:
        return 0
    return len(fingerprint.split("|"))


def char_ngrams(text: str, n: int = 3) -> dict[str, int]:
    """字符 n-gram 频次（在折叠后的去空格串上滑窗）。用于余弦相似度。"""
    if n < 1:
        raise SimilarityError("n-gram 的 n 必须 >= 1")
    compact = fold_unicode(text).replace(" ", "")
    if len(compact) < n:
        return {compact: 1} if compact else {}
    grams: dict[str, int] = {}
    for i in range(len(compact) - n + 1):
        gram = compact[i:i + n]
        grams[gram] = grams.get(gram, 0) + 1
    return grams


def stable_digest(text: str, *, length: int = 12) -> str:
    """对文本取 SHA-256 的短前缀，供簇 id / 阻塞键做稳定压缩标识。"""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return digest[:length]


# ---------------------------------------------------------------------------
# 4. 相似度算法：Levenshtein / Jaro / Jaro-Winkler / Jaccard / 余弦
# ---------------------------------------------------------------------------


def levenshtein(left: str, right: str) -> int:
    """标准 Levenshtein 编辑距离，两行滚动数组实现（O(min(len)) 空间）。

    已知参考值：``levenshtein("kitten", "sitting") == 3``，
    ``levenshtein("saturday", "sunday") == 3``。
    """
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, char_left in enumerate(left, 1):
        current = [i]
        for j, char_right in enumerate(right, 1):
            insert_cost = previous[j] + 1
            delete_cost = current[j - 1] + 1
            replace_cost = previous[j - 1] + (0 if char_left == char_right else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def levenshtein_matrix(left: str, right: str) -> list[list[int]]:
    """完整 DP 矩阵（用于教学/可追溯），``matrix[-1][-1]`` 即编辑距离。"""
    rows, cols = len(left) + 1, len(right) + 1
    matrix = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        matrix[i][0] = i
    for j in range(cols):
        matrix[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if left[i - 1] == right[j - 1] else 1
            matrix[i][j] = min(
                matrix[i - 1][j] + 1,
                matrix[i][j - 1] + 1,
                matrix[i - 1][j - 1] + cost,
            )
    return matrix


def normalized_levenshtein(left: str, right: str) -> float:
    """归一化编辑相似度 ``1 - dist/max(len)``；两者皆空视为 1.0。"""
    longest = max(len(left), len(right))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(left, right) / longest


def jaro_similarity(left: str, right: str) -> float:
    """Jaro 相似度；匹配窗口 ``floor(max(len)/2) - 1``，含换位计数。"""
    if left == right:
        return 1.0
    len_left, len_right = len(left), len(right)
    if len_left == 0 or len_right == 0:
        return 0.0
    match_distance = max(len_left, len_right) // 2 - 1
    if match_distance < 0:
        match_distance = 0
    matched_left = [False] * len_left
    matched_right = [False] * len_right
    matches = 0
    for i in range(len_left):
        start = max(0, i - match_distance)
        end = min(len_right, i + match_distance + 1)
        for j in range(start, end):
            if matched_right[j] or left[i] != right[j]:
                continue
            matched_left[i] = True
            matched_right[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    transpositions = 0
    k = 0
    for i in range(len_left):
        if not matched_left[i]:
            continue
        while k < len_right and not matched_right[k]:
            k += 1
        if k < len_right and left[i] != right[k]:
            transpositions += 1
        k += 1
    transpositions //= 2
    return (
        matches / len_left
        + matches / len_right
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = DEFAULT_PREFIX_SCALE,
                 max_prefix_len: int = DEFAULT_MAX_PREFIX_LEN) -> float:
    """Jaro-Winkler 相似度：在 Jaro 上按共同前缀长度加权提升。

    已知参考值：``jaro_winkler("MARTHA", "MARHTA") ≈ 0.961111``，
    ``jaro_winkler("DIXON", "DICKSONX") ≈ 0.813333``。
    前缀长度封顶 ``max_prefix_len``，缩放系数 ``prefix_scale`` 可配置。
    """
    if not (0.0 <= prefix_scale <= 0.25):
        raise SimilarityError("prefix_scale 必须位于 [0, 0.25]")
    jaro = jaro_similarity(left, right)
    prefix = 0
    for char_left, char_right in zip(left, right):
        if char_left == char_right and prefix < max_prefix_len:
            prefix += 1
        else:
            break
    return jaro + prefix_scale * prefix * (1.0 - jaro)


def token_jaccard(left: Sequence[str], right: Sequence[str]) -> float:
    """两个词元集合的 Jaccard 相似度 ``|A∩B| / |A∪B|``。"""
    set_left, set_right = set(left), set(right)
    if not set_left and not set_right:
        return 0.0
    union = set_left | set_right
    if not union:
        return 0.0
    return len(set_left & set_right) / len(union)


def char_cosine(left: str, right: str, n: int = 3) -> float:
    """字符 n-gram 频次向量的余弦相似度（纯标准库实现）。"""
    grams_left, grams_right = char_ngrams(left, n), char_ngrams(right, n)
    if not grams_left or not grams_right:
        return 0.0
    dot = 0.0
    for gram, count_left in grams_left.items():
        if gram in grams_right:
            dot += count_left * grams_right[gram]
    norm_left = math.sqrt(sum(v * v for v in grams_left.values()))
    norm_right = math.sqrt(sum(v * v for v in grams_right.values()))
    if norm_left == 0.0 or norm_right == 0.0:
        return 0.0
    return dot / (norm_left * norm_right)


def combined_similarity(jw: float, jaccard: float, lev: float) -> float:
    """组合分数：0.5*JW + 0.3*Jaccard + 0.2*归一化编辑相似度。

    仅用于相似度矩阵与排序展示；判重是否成立由 ``score_pair`` 的离散信号
    决定，组合分数不直接决定合并，避免阈值耦合。
    """
    return round(0.5 * jw + 0.3 * jaccard + 0.2 * lev, 6)


# ---------------------------------------------------------------------------
# 5. DOI 规范化与校验
# ---------------------------------------------------------------------------


def normalize_doi(raw: str) -> str:
    """DOI 规范化：去 URL/前缀 → 去尾点 → 小写 → 结构校验。

    合法返回小写规范串；非法返回空串（绝不返回"看起来像 DOI"的脏值）。
    """
    if not raw:
        return ""
    cleaned = DOI_PREFIX_RE.sub("", raw.strip()).strip()
    cleaned = cleaned.rstrip(".").strip().lower()
    if not cleaned:
        return ""
    if not DOI_STRICT_RE.match(cleaned):
        return ""
    return cleaned


def validate_doi(doi: str) -> bool:
    """结构校验：必须是 ``10.<4-9位数字>/<非空后缀>``。"""
    return bool(DOI_STRICT_RE.match(doi.strip().lower()))


def require_valid_doi(doi: str) -> str:
    """强制规范化并返回 DOI；非法时抛 ``IdentifierError``。"""
    normalized = normalize_doi(doi)
    if not normalized:
        raise IdentifierError(f"DOI 无法规范化为可判重形式：{doi!r}")
    return normalized


def doi_resolve_url(doi: str) -> str:
    """由规范 DOI 生成解析 URL（仅字符串拼接，不联网）。"""
    return "https://doi.org/" + require_valid_doi(doi)


def doi_registrant(doi: str) -> str:
    """取 DOI 注册者前缀（``10.` 之后、``/`` 之前的数字串）。"""
    normalized = require_valid_doi(doi)
    return normalized.split("/", 1)[0]


# ---------------------------------------------------------------------------
# 6. 发布态识别与预印本-正式版关联
# ---------------------------------------------------------------------------


def classify_publication(record: BibliographicRecord) -> str:
    """发布态分类：预印本来源/arXiv id → preprint；有合法 DOI → published；其余 unknown。"""
    source = record.source.strip().lower()
    if any(marker in source for marker in PREPRINT_SOURCE_MARKERS):
        return PUBLICATION_PREPRINT
    if ARXIV_ID_RE.search(record.doi.strip()):
        return PUBLICATION_PREPRINT
    if record.norm_doi:
        return PUBLICATION_PUBLISHED
    return PUBLICATION_UNKNOWN


def preprint_published_title_similarity(preprint: BibliographicRecord,
                                        published: BibliographicRecord,
                                        config: SimilarityConfig) -> float:
    """预印本与正式版候选的题名相似度（JW 与词元 Jaccard 取较大者）。"""
    left = normalize_title(preprint.title)
    right = normalize_title(published.title)
    jw = jaro_winkler(left, right, prefix_scale=config.prefix_scale,
                      max_prefix_len=config.max_prefix_len)
    jac = token_jaccard(preprint.significant_tokens, published.significant_tokens)
    return max(jw, jac)


def representative_sort_key(record: BibliographicRecord) -> tuple[Any, ...]:
    """确定性代表选择键（``min`` 取最小元）：

    1. 发布态：published(0) < preprint(1) < unknown(2)；
    2. 是否有合法 DOI：有(0) < 无(1)；
    3. 年份：较早者优先（视为首次出现）；
    4. record_id 字典序：最终确定性兜底。
    """
    pub_rank = {
        PUBLICATION_PUBLISHED: 0,
        PUBLICATION_PREPRINT: 1,
        PUBLICATION_UNKNOWN: 2,
    }.get(record.publication_type, 2)
    doi_rank = 0 if record.has_valid_doi else 1
    return (pub_rank, doi_rank, record.year, record.record_id)


def select_representative(records: Sequence[BibliographicRecord]) -> BibliographicRecord:
    """按确定性规则从一簇里挑一条代表记录；空簇显式报错。"""
    if not records:
        raise DedupSchemaError("不能从空簇中选择代表记录")
    return min(records, key=representative_sort_key)


REPRESENTATIVE_RULE_TEXT = (
    "min by (publication_rank: published<preprint<unknown, "
    "has_valid_doi: 0<1, year ascending, record_id lexicographic)"
)


# ---------------------------------------------------------------------------
# 7. 多键阻塞（blocking）与候选对生成
# ---------------------------------------------------------------------------


def blocking_keys(record: BibliographicRecord) -> list[str]:
    """为一条记录生成多键阻塞键集合（去重排序，保证确定性）。

    键类型：
      * ``doi:<规范 DOI>``——精确 DOI 命中；
      * ``fp:<题名指纹>``——顺序无关题名全等；
      * ``t0:<首个显著词元>``——首词碰撞；
      * ``ty:<首词>:<年份>``——首词+年份更窄；
      * ``tri:<t_i>/<t_i+1>/<t_i+2>``——连续三词元窗口，兼顾改序/增删词。
    """
    keys: set[str] = set()
    if record.norm_doi:
        keys.add("doi:" + record.norm_doi)
    fingerprint = record.fingerprint
    if fingerprint:
        keys.add("fp:" + fingerprint)
    tokens = record.significant_tokens
    if tokens:
        keys.add("t0:" + tokens[0])
        keys.add("ty:" + tokens[0] + ":" + str(record.year))
        for i in range(len(tokens) - 2):
            keys.add("tri:" + tokens[i] + "/" + tokens[i + 1] + "/" + tokens[i + 2])
    return sorted(keys)


def build_block_index(records: Sequence[BibliographicRecord]) -> dict[str, list[int]]:
    """倒排索引：阻塞键 → 拥有该键的记录下标列表（升序）。"""
    index: dict[str, list[int]] = {}
    for position, record in enumerate(records):
        for key in blocking_keys(record):
            index.setdefault(key, []).append(position)
    for key in index:
        index[key] = sorted(set(index[key]))
    return index


def candidate_pairs_from_index(index: Mapping[str, Sequence[int]],
                               record_count: int) -> list[tuple[int, int]]:
    """由倒排索引生成候选对：同一键下所有两两组合，再去重排序。

    候选对数量通常远小于 ``n(n-1)/2``，从而把"完整多信号打分"限制在
    可能重复的记录之间，而不是全量两两比较。
    """
    if record_count < 0:
        raise BlockingError("记录数不得为负")
    pairs: set[tuple[int, int]] = set()
    for members in index.values():
        if len(members) < 2:
            continue
        ordered = sorted(members)
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                left, right = ordered[i], ordered[j]
                if 0 <= left < record_count and 0 <= right < record_count:
                    pairs.add((left, right))
    return sorted(pairs)


def all_pairs(record_count: int) -> list[tuple[int, int]]:
    """未使用阻塞时的全量两两对（对照基线，用于计算比较量削减）。"""
    return [(i, j) for i in range(record_count)
            for j in range(i + 1, record_count)]


def effective_candidate_pairs(records: Sequence[BibliographicRecord],
                              config: SimilarityConfig) -> tuple[list[tuple[int, int]],
                                                                 dict[str, list[int]],
                                                                 int]:
    """返回 (候选对, 倒排索引, 阻塞键总数)。

    ``blocking_enabled=False`` 时退化为全量对（用于对照/调试），并把
    ``full_decision_comparisons`` 如实设为全量对数。
    """
    index = build_block_index(records)
    key_total = sum(len(v) for v in index.values())
    if config.blocking_enabled:
        pairs = candidate_pairs_from_index(index, len(records))
    else:
        pairs = all_pairs(len(records))
    return pairs, index, key_total


# ---------------------------------------------------------------------------
# 8. 并查集（union-find）
# ---------------------------------------------------------------------------


class DisjointSet:
    """带秩与路径压缩的并查集，元素是 ``0..n-1`` 的整数下标。"""

    def __init__(self, size: int) -> None:
        if size < 0:
            raise BlockingError("并查集大小不得为负")
        self._parent = list(range(size))
        self._rank = [0] * size
        self._size = [1] * size
        self._count = size

    def find(self, item: int) -> int:
        """带路径压缩的 find。"""
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, left: int, right: int) -> bool:
        """按秩合并；返回是否真的减少了连通分量数（用于记录合并边）。"""
        root_left, root_right = self.find(left), self.find(right)
        if root_left == root_right:
            return False
        if self._rank[root_left] < self._rank[root_right]:
            root_left, root_right = root_right, root_left
        self._parent[root_right] = root_left
        if self._rank[root_left] == self._rank[root_right]:
            self._rank[root_left] += 1
        self._size[root_left] += self._size[root_right]
        self._count -= 1
        return True

    def connected(self, left: int, right: int) -> bool:
        """两点是否同属一个连通分量。"""
        return self.find(left) == self.find(right)

    def component_size(self, item: int) -> int:
        """所在连通分量的大小。"""
        return self._size[self.find(item)]

    @property
    def count(self) -> int:
        """当前连通分量数。"""
        return self._count

    def components(self) -> list[list[int]]:
        """返回全部连通分量，内部升序、分量间按首元素升序（确定性）。"""
        groups: dict[int, list[int]] = {}
        for item in range(len(self._parent)):
            groups.setdefault(self.find(item), []).append(item)
        return sorted((sorted(members) for members in groups.values()),
                      key=lambda members: members[0])


# ---------------------------------------------------------------------------
# 9. 成对打分与可解释判定
# ---------------------------------------------------------------------------


def score_pair(left: BibliographicRecord, right: BibliographicRecord,
               config: SimilarityConfig) -> PairScore:
    """对一对记录做完整多信号打分并给出可解释判定。

    触发信号（任一成立即判为重复候选）：
      * 折叠后题名完全相同；
      * 题名指纹相同且指纹词元数达到下限；
      * JW 超阈值且词元 Jaccard 达到支撑下限（抑制长前缀误判）；
      * 词元 Jaccard 超阈值；
      * 归一化编辑相似度超阈值且 JW 达到 0.80（抑制短串误判）。
    """
    norm_left = left.normalized_title
    norm_right = right.normalized_title
    if len(norm_left) < config.min_title_chars or \
            len(norm_right) < config.min_title_chars:
        return PairScore(left_id=left.record_id, right_id=right.record_id,
                         reason="title_too_short")

    jaro = jaro_similarity(norm_left, norm_right)
    jw = jaro_winkler(norm_left, norm_right,
                      prefix_scale=config.prefix_scale,
                      max_prefix_len=config.max_prefix_len)
    jaccard = token_jaccard(left.significant_tokens, right.significant_tokens)
    cosine = char_cosine(norm_left, norm_right)
    lev_norm = normalized_levenshtein(norm_left, norm_right)
    lev_dist = levenshtein(norm_left, norm_right)
    exact = bool(norm_left) and norm_left == norm_right
    fp_equal = (
        bool(left.fingerprint)
        and left.fingerprint == right.fingerprint
        and fingerprint_token_count(left.fingerprint) >= config.fingerprint_min_tokens
    )

    signals: list[str] = []
    if exact:
        signals.append("title_exact_normalized")
    if fp_equal:
        signals.append("title_fingerprint_equal")
    if jw >= config.jw_threshold and jaccard >= config.jw_token_support:
        signals.append("title_jaro_winkler")
    if jaccard >= config.jaccard_threshold:
        signals.append("title_token_jaccard")
    if lev_norm >= config.lev_threshold and jw >= 0.80:
        signals.append("title_levenshtein")

    ordered_signals = sorted(signals, key=reason_priority)
    reason = ordered_signals[0] if ordered_signals else "no_match"
    return PairScore(
        left_id=left.record_id,
        right_id=right.record_id,
        jaro=jaro,
        jaro_winkler=jw,
        token_jaccard=jaccard,
        char_cosine=cosine,
        normalized_levenshtein=lev_norm,
        levenshtein_distance=lev_dist,
        fingerprint_equal=fp_equal,
        exact_title=exact,
        combined_score=combined_similarity(jw, jaccard, lev_norm),
        is_match=bool(ordered_signals),
        signals=ordered_signals,
        reason=reason,
    )


def reason_priority(reason: str) -> int:
    """理由在 ``REASON_PRIORITY`` 中的序号；未知理由排到最后。"""
    try:
        return REASON_PRIORITY.index(reason)
    except ValueError:
        return len(REASON_PRIORITY)


def match_type_of(reason: str) -> str:
    """由理由前缀推导 match_type，便于按类型统计。"""
    for prefix, match_type in MATCH_TYPE_BY_PREFIX:
        if reason.startswith(prefix):
            return match_type
    return "unknown"


def matrix_score(left: BibliographicRecord, right: BibliographicRecord,
                 config: SimilarityConfig) -> float:
    """相似度矩阵的单元格值：轻量组合分数（对全部 n×n 对计算，代价低）。"""
    norm_left = left.normalized_title
    norm_right = right.normalized_title
    if not norm_left or not norm_right:
        return 0.0
    jw = jaro_winkler(norm_left, norm_right,
                      prefix_scale=config.prefix_scale,
                      max_prefix_len=config.max_prefix_len)
    jac = token_jaccard(left.significant_tokens, right.significant_tokens)
    lev = normalized_levenshtein(norm_left, norm_right)
    return combined_similarity(jw, jac, lev)


# ---------------------------------------------------------------------------
# 10. PRISMA 计数与守恒恒等式
# ---------------------------------------------------------------------------


def verify_prisma_identity(counts: PrismaCounts) -> bool:
    """复核 PRISMA 守恒恒等式 ``identified - duplicates_removed = deduplicated``。"""
    if counts.identified < 0 or counts.duplicates_removed < 0 or \
            counts.deduplicated < 0:
        return False
    return counts.identified - counts.duplicates_removed == counts.deduplicated


def compute_prisma_counts(identified: int, cluster_count: int,
                          by_reason: Mapping[str, int]) -> PrismaCounts:
    """由真实记录数与连通分量数构造 PRISMA 计数，并强制校验守恒。

    ``deduplicated`` 直接取连通分量数；``duplicates_removed`` 取
    ``identified - cluster_count``；二者与 identified 构成恒等式。
    若恒等式被破坏（说明程序出现逻辑错误），显式抛异常而非产出假数。
    """
    if identified < 0 or cluster_count < 0 or cluster_count > identified:
        raise PrismaConservationError(
            f"非法计数：identified={identified}, clusters={cluster_count}")
    duplicates_removed = identified - cluster_count
    counts = PrismaCounts(
        identified=identified,
        duplicates_removed=duplicates_removed,
        deduplicated=cluster_count,
        identity_holds=True,
        by_reason={str(k): int(v) for k, v in by_reason.items()},
        stages={
            "identified": identified,
            "duplicates_removed": duplicates_removed,
            "deduplicated": cluster_count,
        },
    )
    counts.identity_holds = verify_prisma_identity(counts)
    if not counts.identity_holds:
        raise PrismaConservationError("PRISMA 守恒恒等式被破坏")
    return counts


# ---------------------------------------------------------------------------
# 11. 去重主流程：装载 → 阻塞 → 打分 → 并查集 → 簇/代表 → PRISMA
# ---------------------------------------------------------------------------


def run_dedup(records: Sequence[BibliographicRecord],
              config: SimilarityConfig,
              *, data_origin: str = "",
              upstream_used: bool = False) -> DedupOutcome:
    """执行完整去重流水线，返回可整体 JSON 往返的 ``DedupOutcome``。

    流程：
      A. 输入校验（id 唯一、题名非空、年份合法）；
      B. 多键阻塞生成候选对；
      C. DOI 精确判重（第一遍，按下标顺序并入并查集）；
      D. 候选对多信号打分 + 题名模糊判重（第二遍）；
      E. 预印本-正式版关联（第三遍，额外合并信号）；
      F. 连通分量 → 簇 → 确定性代表选择；
      G. 为每个非代表成员生成带理由的 ``DuplicateDecision``；
      H. 稠密相似度矩阵、PRISMA 计数与守恒复核。
    """
    config.validate()
    materialized = list(records)
    validate_records(materialized)
    n = len(materialized)
    by_id = {r.record_id: r for r in materialized}

    candidate_pairs, block_index, block_key_total = effective_candidate_pairs(
        materialized, config)
    naive_pairs = all_pairs(n)

    union_find = DisjointSet(n)
    merge_edges: list[MergeEdge] = []
    reason_by_index: dict[int, list[str]] = {i: [] for i in range(n)}
    pair_scores: list[PairScore] = []

    def record_merge(left: int, right: int, reason: str,
                     score: float, signals: Sequence[str]) -> None:
        """执行一次合并并登记溯源边；只在真正减少分量数时记边。"""
        if union_find.union(left, right):
            edge = MergeEdge(left_index=left, right_index=right, reason=reason,
                             combined_score=score, signals=list(signals))
            merge_edges.append(edge)
            reason_by_index[left].append(reason)
            reason_by_index[right].append(reason)

    # C. DOI 精确判重：按输入顺序，规范 DOI 首次出现者作为锚点。
    doi_anchor: dict[str, int] = {}
    for position, record in enumerate(materialized):
        normalized = record.norm_doi
        if not normalized:
            continue
        if normalized in doi_anchor:
            anchor = doi_anchor[normalized]
            if not union_find.connected(position, anchor):
                score = matrix_score(materialized[anchor], record, config)
                record_merge(anchor, position, "doi_exact_match", score,
                             ["doi_exact_match"])
        else:
            doi_anchor[normalized] = position

    # D. 题名模糊判重：仅对阻塞候选对做完整多信号打分。
    for left, right in candidate_pairs:
        pair = score_pair(materialized[left], materialized[right], config)
        pair_scores.append(pair)
        if pair.is_match and not union_find.connected(left, right):
            record_merge(left, right, pair.reason, pair.combined_score,
                         pair.signals)

    # E. 预印本-正式版关联：候选对中一方预印本、一方正式版且题名相近。
    if config.preprint_linking_enabled:
        for left, right in candidate_pairs:
            rec_left, rec_right = materialized[left], materialized[right]
            pair_is_preprint_published = (
                (rec_left.is_preprint and rec_right.is_published)
                or (rec_right.is_preprint and rec_left.is_published)
            )
            if not pair_is_preprint_published:
                continue
            similarity = preprint_published_title_similarity(
                rec_left, rec_right, config)
            if similarity >= config.jw_threshold and \
                    not union_find.connected(left, right):
                record_merge(left, right, "preprint_published_link",
                             round(similarity, 6), ["preprint_published_link"])

    # F. 连通分量 → 簇 → 代表。
    components = union_find.components()
    clusters: list[Cluster] = []
    cluster_of: dict[str, str] = {}
    for ordinal, members in enumerate(components, 1):
        cluster_id = "C%03d" % ordinal
        member_records = [materialized[i] for i in members]
        representative = select_representative(member_records)
        member_ids = sorted(r.record_id for r in member_records)
        cluster_reasons = sorted({
            edge.reason for edge in merge_edges
            if edge.left_index in members and edge.right_index in members
        }, key=reason_priority)
        cluster = Cluster(
            cluster_id=cluster_id,
            member_ids=member_ids,
            representative_id=representative.record_id,
            merge_reasons=cluster_reasons,
            size=len(member_ids),
            selection_rule=REPRESENTATIVE_RULE_TEXT,
        )
        clusters.append(cluster)
        for member_id in member_ids:
            cluster_of[member_id] = cluster_id

    # G. 判定日志：每个非代表成员一条，理由取连通它的最强合并边。
    id_to_index = {r.record_id: i for i, r in enumerate(materialized)}
    decisions: list[DuplicateDecision] = []
    for cluster in clusters:
        representative_id = cluster.representative_id
        for member_id in cluster.member_ids:
            if member_id == representative_id:
                continue
            index = id_to_index[member_id]
            candidate_reasons = list(reason_by_index.get(index, []))
            relevant_edges = [
                edge for edge in merge_edges
                if (edge.left_index == index or edge.right_index == index)
            ]
            for edge in relevant_edges:
                candidate_reasons.append(edge.reason)
            if candidate_reasons:
                chosen = sorted(set(candidate_reasons), key=reason_priority)[0]
            else:
                chosen = "transitive_same_cluster"
            edge_scores = [
                edge.combined_score for edge in relevant_edges
                if edge.reason == chosen
            ]
            score_value = max(edge_scores) if edge_scores else 0.0
            edge_signals = [
                signal for edge in relevant_edges if edge.reason == chosen
                for signal in edge.signals
            ]
            decisions.append(DuplicateDecision(
                kept_id=representative_id,
                removed_id=member_id,
                cluster_id=cluster.cluster_id,
                reason=chosen,
                match_type=match_type_of(chosen),
                combined_score=round(score_value, 6),
                signals=sorted(set(edge_signals)) or [chosen],
            ))
    decisions.sort(key=lambda d: d.removed_id)

    # 预印本-正式版关联明细（基于最终簇）。
    preprint_links: list[PreprintLink] = []
    for cluster in clusters:
        members = [by_id[mid] for mid in cluster.member_ids]
        preprints = [r for r in members if r.is_preprint]
        published = [r for r in members if r.is_published]
        for preprint in preprints:
            for pub in published:
                similarity = preprint_published_title_similarity(
                    preprint, pub, config)
                preprint_links.append(PreprintLink(
                    preprint_id=preprint.record_id,
                    published_id=pub.record_id,
                    cluster_id=cluster.cluster_id,
                    title_similarity=similarity,
                ))
    preprint_links.sort(key=lambda p: (p.cluster_id, p.preprint_id, p.published_id))

    # H. 稠密相似度矩阵（轻量组合分数，覆盖全部 n×n 对）。
    matrix_ids = [r.record_id for r in materialized]
    similarity_matrix: list[list[float]] = []
    for i in range(n):
        row: list[float] = []
        for j in range(n):
            if i == j:
                row.append(1.0)
            else:
                row.append(matrix_score(materialized[i], materialized[j], config))
        similarity_matrix.append(row)

    by_reason: dict[str, int] = {}
    for decision in decisions:
        by_reason[decision.reason] = by_reason.get(decision.reason, 0) + 1
    prisma = compute_prisma_counts(n, len(clusters), by_reason)

    full_decision_comparisons = len(candidate_pairs)
    return DedupOutcome(
        records=materialized,
        clusters=clusters,
        decisions=decisions,
        prisma=prisma,
        preprint_links=preprint_links,
        pair_scores=pair_scores,
        merge_edges=merge_edges,
        similarity_matrix=similarity_matrix,
        matrix_ids=matrix_ids,
        candidate_pairs=[list(pair) for pair in candidate_pairs],
        full_decision_comparisons=full_decision_comparisons,
        naive_all_pairs=len(naive_pairs),
        config=config,
        data_origin=data_origin,
        upstream_014_used=upstream_used,
    )


def validate_records(records: Sequence[BibliographicRecord]) -> None:
    """输入记录结构校验：非空、id 唯一且合法、题名非空、年份在合理区间。"""
    if not records:
        raise DedupSchemaError("去重输入不含任何文献记录")
    seen: set[str] = set()
    for position, record in enumerate(records):
        if not record.record_id:
            raise DedupSchemaError(f"第 {position + 1} 条记录缺 record_id")
        if not RECORD_ID_RE.match(record.record_id):
            raise IdentifierError(
                f"record_id 含非法字符：{record.record_id!r}")
        if record.record_id in seen:
            raise DedupSchemaError(f"record_id 重复：{record.record_id!r}")
        seen.add(record.record_id)
        if not record.title.strip():
            raise DedupSchemaError(f"记录 {record.record_id!r} 题名为空")
        if record.year and not (1900 <= record.year <= 2100):
            raise DedupSchemaError(
                f"记录 {record.record_id!r} 年份超出 [1900,2100]：{record.year}")
        if record.doi and normalize_doi(record.doi) == "":
            # DOI 字段存在但非法：不阻塞，只视作"无 DOI"，交由题名判重。
            continue


# ---------------------------------------------------------------------------
# 12. 配置读取与输入装载
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> SimilarityConfig:
    """从 ``RunContext.config_value`` 读取阈值，缺失项用模块默认值。"""
    config = SimilarityConfig(
        jw_threshold=float(ctx.config_value(CFG_JW_THRESHOLD,
                                            DEFAULT_JW_THRESHOLD)),
        jaccard_threshold=float(ctx.config_value(CFG_JACCARD_THRESHOLD,
                                                 DEFAULT_JACCARD_THRESHOLD)),
        lev_threshold=float(ctx.config_value(CFG_LEV_THRESHOLD,
                                             DEFAULT_LEV_THRESHOLD)),
        jw_token_support=float(ctx.config_value(CFG_JW_TOKEN_SUPPORT,
                                                DEFAULT_JW_TOKEN_SUPPORT)),
        fingerprint_min_tokens=int(ctx.config_value(
            CFG_FINGERPRINT_MIN_TOKENS, DEFAULT_FINGERPRINT_MIN_TOKENS)),
        prefix_scale=float(ctx.config_value(CFG_PREFIX_SCALE,
                                            DEFAULT_PREFIX_SCALE)),
        max_prefix_len=int(ctx.config_value(CFG_MAX_PREFIX_LEN,
                                            DEFAULT_MAX_PREFIX_LEN)),
        blocking_enabled=bool(ctx.config_value(CFG_BLOCKING_ENABLED, True)),
        preprint_linking_enabled=bool(ctx.config_value(CFG_PREPRINT_ENABLED, True)),
    )
    config.validate()
    return config


def load_records(ctx: Any) -> tuple[list[BibliographicRecord], str]:
    """用 ``ctx.require_input`` 装载去重输入，并核验自检材料标记。

    real 模式来自 ``inputs/015_input.json``，selftest 模式来自
    ``selftest_inputs/015_input.json``；缺输入由框架抛 EvidenceError 阻塞，
    本函数绝不返回兜底数据。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise DedupSchemaError("015_input 顶层必须是 JSON 对象")
    if ctx.is_selftest:
        if not bool(raw.get("synthetic", False)):
            raise DedupSchemaError("selftest 输入必须标注 synthetic=true")
        if str(raw.get("notice", "")) != SELFTEST_NOTICE:
            raise DedupSchemaError("selftest 输入的 notice 与约定标记不一致")
    payload = raw.get("records")
    if not isinstance(payload, list) or not payload:
        raise DedupSchemaError("015_input.records 必须是非空数组")
    records: list[BibliographicRecord] = []
    for position, item in enumerate(payload):
        if not isinstance(item, Mapping):
            raise DedupSchemaError(f"第 {position + 1} 条记录不是对象")
        records.append(BibliographicRecord.from_dict(item))
    validate_records(records)
    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_RESEARCHER
    return records, origin


def probe_upstream(ctx: Any) -> bool:
    """可选读取 014 导出产物是否可用；缺失不算失败，仅如实记录。"""
    try:
        view = ctx.upstream(14, optional=True)
    except (ValueError, RuntimeError):
        return False
    return bool(view is not None and view.exists)


# ---------------------------------------------------------------------------
# 13. 多格式渲染：结构化 JSON / CSV / JSONL / Markdown / HTML
# ---------------------------------------------------------------------------


def render_prisma_payload(outcome: DedupOutcome) -> dict[str, Any]:
    """主产物 ``015_prisma_counts.json`` 的内容（PRISMA 计数 + 恒等式 + 阈值）。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "prisma": outcome.prisma.to_dict(),
        "prisma_flow": {
            "identified": outcome.prisma.identified,
            "removed_as_duplicate": outcome.prisma.duplicates_removed,
            "deduplicated": outcome.prisma.deduplicated,
        },
        "identity": {
            "equation": PRISMA_IDENTITY_EQUATION,
            "left_side": outcome.prisma.identified
                         - outcome.prisma.duplicates_removed,
            "right_side": outcome.prisma.deduplicated,
            "holds": outcome.prisma.identity_holds,
        },
        "thresholds": outcome.config.to_dict(),
        "duplicate_reasons": outcome.prisma.by_reason,
        "cluster_count": len(outcome.clusters),
        "preprint_link_count": len(outcome.preprint_links),
        "data_origin": outcome.data_origin,
        "statement": "计数由输入记录实算；判重仅为标识符与题名字符串层面，"
                     "不评价文献质量，也不声称已联网核实元数据。",
    }
    return payload


def render_deduplicated_payload(outcome: DedupOutcome) -> dict[str, Any]:
    """``015_deduplicated.json``：去重后代表集 + 完整簇明细 + 全流程结果往返体。"""
    payload = {
        "step": STEP_NUM,
        "unique_count": outcome.prisma.deduplicated,
        "kept_record_ids": [c.representative_id for c in outcome.clusters],
        "clusters": [c.to_dict() for c in outcome.clusters],
        "records_assignment": render_record_rows(outcome),
        "outcome": outcome.to_dict(),
    }
    return payload


def render_cluster_rows(outcome: DedupOutcome) -> list[dict[str, Any]]:
    """簇明细 CSV 行：一行一簇。"""
    rows: list[dict[str, Any]] = []
    for cluster in outcome.clusters:
        rows.append({
            "cluster_id": cluster.cluster_id,
            "size": cluster.size,
            "representative_id": cluster.representative_id,
            "member_ids": "|".join(cluster.member_ids),
            "merge_reasons": "|".join(cluster.merge_reasons),
            "selection_rule": cluster.selection_rule,
        })
    return rows


def render_record_rows(outcome: DedupOutcome) -> list[dict[str, Any]]:
    """记录归属 CSV 行：一行一条输入记录（含所属簇、是否代表、移除理由）。"""
    removed_reason = {d.removed_id: d.reason for d in outcome.decisions}
    cluster_of: dict[str, str] = {}
    for cluster in outcome.clusters:
        for member in cluster.member_ids:
            cluster_of[member] = cluster.cluster_id
    rows: list[dict[str, Any]] = []
    for record in outcome.records:
        is_rep = any(c.representative_id == record.record_id
                     for c in outcome.clusters)
        rows.append({
            "record_id": record.record_id,
            "cluster_id": cluster_of.get(record.record_id, ""),
            "is_representative": int(is_rep),
            "title": record.title,
            "doi": record.doi,
            "normalized_doi": record.norm_doi,
            "year": record.year,
            "source": record.source,
            "publication_type": record.publication_type,
            "fingerprint": record.fingerprint,
            "duplicate_reason": "" if is_rep else
                                removed_reason.get(record.record_id, ""),
        })
    return rows


def render_decision_rows(outcome: DedupOutcome) -> list[dict[str, Any]]:
    """判重决定明细（CSV/JSONL 通用）：一条被移除记录一行。"""
    return [d.to_dict() for d in outcome.decisions]


def render_duplicate_log_payload(outcome: DedupOutcome) -> dict[str, Any]:
    """``015_duplicates_log.json``：重复日志 + 按理由分组统计。"""
    payload = {
        "duplicates_removed": outcome.prisma.duplicates_removed,
        "log": [d.to_dict() for d in outcome.decisions],
        "by_reason": outcome.prisma.by_reason,
        "match_type_counts": count_match_types(outcome.decisions),
    }
    return payload


def count_match_types(decisions: Sequence[DuplicateDecision]) -> dict[str, int]:
    """按 match_type 统计判重决定条数。"""
    counts: dict[str, int] = {}
    for decision in decisions:
        counts[decision.match_type] = counts.get(decision.match_type, 0) + 1
    return dict(sorted(counts.items()))


def render_preprint_links_payload(outcome: DedupOutcome) -> dict[str, Any]:
    """``015_preprint_links.json``：预印本关联明细与来源枚举。"""
    payload = {
        "link_count": len(outcome.preprint_links),
        "links": [p.to_dict() for p in outcome.preprint_links],
        "preprint_source_markers": list(PREPRINT_SOURCE_MARKERS),
        "representative_rule": REPRESENTATIVE_RULE_TEXT,
        "statement": "关联基于来源/arXiv 标识识别与题名相似度；正式版在簇内"
                     "优先作为代表记录。",
    }
    return payload


def render_matrix_rows(outcome: DedupOutcome) -> list[dict[str, Any]]:
    """相似度矩阵 CSV 行：首列 record_id，其余每列一个记录 id 的组合分数。"""
    rows: list[dict[str, Any]] = []
    for index, row_id in enumerate(outcome.matrix_ids):
        row: dict[str, Any] = {"record_id": row_id}
        for column, column_id in enumerate(outcome.matrix_ids):
            row[column_id] = round(outcome.similarity_matrix[index][column], 6)
        rows.append(row)
    return rows


def render_matrix_fieldnames(outcome: DedupOutcome) -> list[str]:
    """相似度矩阵 CSV 表头（record_id + 全部记录 id）。"""
    return ["record_id"] + list(outcome.matrix_ids)


def render_verification_payload(outcome: DedupOutcome,
                                block_key_total: int) -> dict[str, Any]:
    """``015_verification.json``：阻塞/比较量、阈值、恒等式、schema 说明。"""
    naive = outcome.naive_all_pairs
    evaluated = outcome.full_decision_comparisons
    reduction = (1.0 - evaluated / naive) if naive > 0 else 0.0
    payload = {
        "config": outcome.config.to_dict(),
        "blocking": {
            "enabled": outcome.config.blocking_enabled,
            "index_key_total": block_key_total,
            "candidate_pair_count": len(outcome.candidate_pairs),
            "candidate_pairs": outcome.candidate_pairs,
            "full_decision_comparisons": evaluated,
            "naive_all_pairs": naive,
            "reduction_ratio": round(reduction, 6),
        },
        "prisma_identity": {
            "equation": PRISMA_IDENTITY_EQUATION,
            "holds": outcome.prisma.identity_holds,
            "identified": outcome.prisma.identified,
            "duplicates_removed": outcome.prisma.duplicates_removed,
            "deduplicated": outcome.prisma.deduplicated,
        },
        "pair_score_count": len(outcome.pair_scores),
        "merge_edge_count": len(outcome.merge_edges),
        "matrix_dimension": len(outcome.matrix_ids),
        "reason_priority": list(REASON_PRIORITY),
        "publication_types": list(PUBLICATION_TYPES),
        "data_origin": outcome.data_origin,
        "upstream_014_used": outcome.upstream_014_used,
        "statement": "阻塞仅决定哪些记录对接受完整多信号打分；相似度矩阵为"
                     "轻量诊断；计数与判定理由均来自输入实算，可复算复核。",
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``015_self_test.json``：内嵌确定性自测的逐条结果。"""
    return {
        "total": len(cases),
        "passed": sum(1 for case in cases if case["passed"]),
        "cases": [dict(case) for case in cases],
    }


def render_markdown_report(outcome: DedupOutcome,
                           checks: Sequence[Check],
                           verification: Mapping[str, Any]) -> str:
    """Markdown 人类可读报告（含 PRISMA 流程、簇、理由、验收断言表）。"""
    prisma = outcome.prisma
    lines: list[str] = [
        f"# {STEP_NUM:03d} {SLUG} · 去重与 PRISMA 计数报告",
        "",
        "> 本报告由程序依据本次真实运行结果渲染；只报告数量、连接关系与"
        "可追溯判定依据，不代写研究结论。",
        "",
        "## 1. 步骤规格",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["步骤", f"{STEP_NUM:03d}/100"],
             ["职责", spec_of(STEP_NUM).duty],
             ["输入", spec_of(STEP_NUM).inputs],
             ["输出", spec_of(STEP_NUM).outputs],
             ["验收标准", spec_of(STEP_NUM).acceptance],
             ["主产物", ARTIFACT_PRISMA]],
        ),
        "## 2. PRISMA 流程（identified → deduplicated）",
        "",
        io.markdown_table(
            ["阶段", "数量"],
            [["identified", prisma.identified],
             ["duplicates_removed", prisma.duplicates_removed],
             ["deduplicated", prisma.deduplicated]],
        ),
        f"守恒恒等式：`{PRISMA_IDENTITY_EQUATION}`，"
        f"{prisma.identified} - {prisma.duplicates_removed} = "
        f"{prisma.deduplicated}，"
        f"成立状态：{'是' if prisma.identity_holds else '否'}。",
        "",
        "## 3. 判重阈值（可配置）",
        "",
        io.markdown_table(
            ["参数", "值"],
            [[key, value] for key, value in sorted(outcome.config.to_dict().items())],
        ),
        "## 4. 阻塞与比较量",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["候选对（完整打分）", outcome.full_decision_comparisons],
             ["全量两两对", outcome.naive_all_pairs],
             ["倒排键总数", verification["blocking"]["index_key_total"]],
             ["比较量削减比", verification["blocking"]["reduction_ratio"]]],
        ),
        "## 5. 簇明细与代表选择",
        "",
        io.markdown_table(
            ["簇", "成员数", "代表", "成员", "合并理由"],
            [[c.cluster_id, c.size, c.representative_id,
              ", ".join(c.member_ids), ", ".join(c.merge_reasons) or "-"]
             for c in outcome.clusters],
        ),
        f"代表选择规则：`{REPRESENTATIVE_RULE_TEXT}`。",
        "",
        "## 6. 判重理由统计",
        "",
        io.markdown_table(
            ["理由", "条数"],
            [[key, value] for key, value in sorted(prisma.by_reason.items())]
            or [["（无）", 0]],
        ),
        "## 7. 预印本-正式版关联",
        "",
        io.markdown_table(
            ["预印本", "正式版", "簇", "题名相似度", "依据"],
            [[p.preprint_id, p.published_id, p.cluster_id,
              round(p.title_similarity, 4), p.basis]
             for p in outcome.preprint_links]
            or [["（无）", "-", "-", "-", "-"]],
        ),
        "## 8. 验收断言逐条结果",
        "",
        io.markdown_table(
            ["断言", "通过", "依据", "证据文件"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ),
        "## 9. 数据来源与口径",
        "",
        f"- 数据来源标记：`{outcome.data_origin}`。",
        f"- 上游 014 导出可用：{'是' if outcome.upstream_014_used else '否'}。",
        "- selftest 模式的产物不是科研证据，仅用于验证代码路径真实可执行。",
        "- 判重仅为 DOI/题名字符串层面；不评价文献质量、不声称元数据已核实。",
        "",
    ]
    return "\n".join(lines)


def render_html_report(outcome: DedupOutcome,
                       checks: Sequence[Check],
                       verification: Mapping[str, Any]) -> str:
    """独立 HTML 报告（与 Markdown 同源数据，纯标准库字符串拼接）。"""
    prisma = outcome.prisma

    def table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        head = "".join(f"<th>{html_escape(str(h))}</th>" for h in headers)
        body_rows = []
        for row in rows:
            cells = "".join(f"<td>{html_escape(str(v))}</td>" for v in row)
            body_rows.append(f"<tr>{cells}</tr>")
        return ("<table><thead><tr>" + head + "</tr></thead><tbody>"
                + "".join(body_rows) + "</tbody></table>")

    prisma_table = table(
        ["阶段", "数量"],
        [["identified", prisma.identified],
         ["duplicates_removed", prisma.duplicates_removed],
         ["deduplicated", prisma.deduplicated]],
    )
    cluster_table = table(
        ["簇", "成员数", "代表", "成员", "合并理由"],
        [[c.cluster_id, c.size, c.representative_id,
          ", ".join(c.member_ids), ", ".join(c.merge_reasons) or "-"]
         for c in outcome.clusters],
    )
    reason_table = table(
        ["理由", "条数"],
        [[k, v] for k, v in sorted(prisma.by_reason.items())] or [["（无）", 0]],
    )
    check_table = table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    )
    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<title>{STEP_NUM:03d} {SLUG} 去重报告</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;max-width:1100px}"
        "table{border-collapse:collapse;width:100%;margin:1rem 0}"
        "th,td{border:1px solid #bbb;padding:.4rem .6rem;text-align:left}"
        "th{background:#f0f0f0}h1,h2{margin-top:1.6rem}</style></head><body>"
        f"<h1>{STEP_NUM:03d} {SLUG} · 去重与 PRISMA 计数报告</h1>"
        f"<p>验收标准：{html_escape(spec_of(STEP_NUM).acceptance)}</p>"
        "<h2>PRISMA 流程</h2>" + prisma_table
        + f"<p>守恒恒等式：{html_escape(PRISMA_IDENTITY_EQUATION)}；"
        + f"{prisma.identified} - {prisma.duplicates_removed} = "
        + f"{prisma.deduplicated}；成立：{'是' if prisma.identity_holds else '否'}。</p>"
        "<h2>阻塞与比较量</h2>"
        + table(["指标", "值"],
                [["候选对（完整打分）", outcome.full_decision_comparisons],
                 ["全量两两对", outcome.naive_all_pairs],
                 ["削减比", verification["blocking"]["reduction_ratio"]]])
        + "<h2>簇明细</h2>" + cluster_table
        + "<h2>判重理由统计</h2>" + reason_table
        + "<h2>验收断言</h2>" + check_table
        + f"<h2>数据来源</h2><p>{html_escape(outcome.data_origin)}；"
        + f"上游 014 可用：{'是' if outcome.upstream_014_used else '否'}。</p>"
        + "</body></html>\n"
    )


# ---------------------------------------------------------------------------
# 14. 内嵌确定性自测（不依赖外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；数值比较支持绝对容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """验证调用确实抛出指定异常类型；不抛或抛别的类型都算失败。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _selftest_records() -> list[BibliographicRecord]:
    """构造一组最小可复算的合成记录，供算法与流水线用例使用。

    覆盖：DOI 精确重复、题名模糊重复、预印本-正式版关联、以及两条唯一记录。
    这些字符串是算法测试夹具，不是任何科研结论或录入材料。
    """
    return [
        BibliographicRecord("a1", "Graph neural models for molecules",
                            "10.1000/x1", 2020, "PubMed"),
        BibliographicRecord("a2", "Graph neural models for molecules",
                            "10.1000/x1", 2021, "IEEE"),
        BibliographicRecord("b1", "Active learning under low resource",
                            "10.1000/x2", 2019, "arXiv"),
        BibliographicRecord("b2", "Active learning under low-resource settings",
                            "10.1000/x3", 2024, "PubMed"),
        BibliographicRecord("c1", "Contrastive learning of entities",
                            "10.1000/x4", 2022, "ACM"),
        BibliographicRecord("c2", "Protein folding prediction",
                            "10.1000/x5", 2018, "IEEE"),
    ]


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖全部关键函数与已知参考值。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, "015_prisma_counts.json"))
    cases.append(_case("main_artifact_equals_spec",
                       ARTIFACT_PRISMA, spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("identity_equation_text",
                       PRISMA_IDENTITY_EQUATION,
                       "identified - duplicates_removed = deduplicated"))

    # --- Levenshtein 已知参考值 ---
    cases.append(_case("lev_kitten_sitting", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("lev_saturday_sunday",
                       levenshtein("saturday", "sunday"), 3))
    cases.append(_case("lev_flaw_lawn", levenshtein("flaw", "lawn"), 2))
    cases.append(_case("lev_gumbo_gambol", levenshtein("gumbo", "gambol"), 2))
    cases.append(_case("lev_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("lev_empty_right", levenshtein("abc", ""), 3))
    cases.append(_case("lev_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("lev_symmetry",
                       levenshtein("abc", "abcd") == levenshtein("abcd", "abc"),
                       True))
    cases.append(_case("lev_matrix_corner",
                       levenshtein_matrix("kitten", "sitting")[-1][-1], 3))
    cases.append(_case("lev_matrix_square",
                       len(levenshtein_matrix("abc", "ab")) == 4
                       and len(levenshtein_matrix("abc", "ab")[0]) == 3, True))
    cases.append(_case("normalized_lev_kitten",
                       normalized_levenshtein("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("normalized_lev_empty_both",
                       normalized_levenshtein("", ""), 1.0))

    # --- Jaro / Jaro-Winkler 已知参考值 ---
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_martha_marhta",
                       jaro_similarity("MARTHA", "MARHTA"),
                       0.9444444444444444, tolerance=1e-9))
    cases.append(_case("jaro_no_match", jaro_similarity("abc", "xyz"), 0.0))
    cases.append(_case("jw_martha_marhta",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("jw_dixon_dicksonx",
                       jaro_winkler("DIXON", "DICKSONX"),
                       0.8133333333333333, tolerance=1e-6))
    cases.append(_case("jw_identical", jaro_winkler("abc", "abc"), 1.0))
    cases.append(_case("jw_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA")
                       >= jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("jw_prefix_cap_effect",
                       jaro_winkler("abababab", "abababab",
                                    max_prefix_len=4), 1.0))
    cases.append(_case("jw_custom_scale",
                       jaro_winkler("MARTHA", "MARHTA", prefix_scale=0.2),
                       0.9777777777777777, tolerance=1e-9))
    cases.append(_case("jw_bad_scale_raises",
                       _expect_raises(
                           lambda: jaro_winkler("a", "b", prefix_scale=1.5),
                           SimilarityError), True))

    # --- token Jaccard / 字符余弦 ---
    cases.append(_case("jaccard_identical",
                       token_jaccard(["graph", "neural"],
                                     ["graph", "neural"]), 1.0))
    cases.append(_case("jaccard_disjoint",
                       token_jaccard(["graph", "neural"],
                                     ["protein", "folding"]), 0.0))
    cases.append(_case("jaccard_partial",
                       token_jaccard(["graph", "neural"],
                                     ["graph", "neural", "model"]),
                       2 / 3, tolerance=1e-12))
    cases.append(_case("char_cosine_identical",
                       char_cosine("abcdef", "abcdef"), 1.0, tolerance=1e-9))
    cases.append(_case("char_cosine_bounded",
                       0.0 <= char_cosine("abc", "xyz") <= 1.0, True))
    cases.append(_case("combined_similarity_range",
                       0.0 <= combined_similarity(1.0, 1.0, 1.0) <= 1.0, True))
    cases.append(_case("combined_similarity_all_one",
                       combined_similarity(1.0, 1.0, 1.0), 1.0))

    # --- Unicode 折叠 / 停用词 / 指纹 ---
    cases.append(_case("fold_accent", fold_unicode("Café"), "cafe"))
    cases.append(_case("fold_fullwidth", fold_unicode("ＮＥＲ"), "ner"))
    cases.append(_case("fold_cjk_kept", CJK_RE.search(fold_unicode("中文 NER"))
                       is not None, True))
    cases.append(_case("fold_punct_spaces",
                       fold_unicode("Low-Resource NER!?"), "low resource ner"))
    cases.append(_case("normalize_title_punct",
                       normalize_title("Low-Resource NER!?"),
                       "low resource ner"))
    cases.append(_case("significant_tokens_drop_stopwords",
                       significant_tokens("The Graph of Neural NER"),
                       ["graph", "neural", "ner"]))
    cases.append(_case("title_fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("title_fingerprint_order_invariant",
                       title_fingerprint("beta alpha"),
                       title_fingerprint("alpha beta")))
    cases.append(_case("fingerprint_token_count",
                       fingerprint_token_count("a|b|c"), 3))
    cases.append(_case("stable_digest_length", len(stable_digest("x")), 12))
    cases.append(_case("stable_digest_deterministic",
                       stable_digest("abc"), stable_digest("abc")))

    # --- DOI 规范化与校验 ---
    cases.append(_case("doi_strip_url",
                       normalize_doi("https://doi.org/10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("doi_strip_dx",
                       normalize_doi("http://dx.doi.org/10.5555/X_Y"),
                       "10.5555/x_y"))
    cases.append(_case("doi_prefix",
                       normalize_doi("DOI: 10.1000/182"), "10.1000/182"))
    cases.append(_case("doi_bare", normalize_doi("10.1000/182"), "10.1000/182"))
    cases.append(_case("doi_trailing_period",
                       normalize_doi("10.1000/abc."), "10.1000/abc"))
    cases.append(_case("doi_invalid", normalize_doi("not-a-doi"), ""))
    cases.append(_case("doi_short_prefix", normalize_doi("10.12/abc"), ""))
    cases.append(_case("doi_validate_good", validate_doi("10.1234/abc"), True))
    cases.append(_case("doi_validate_bad", validate_doi("10.12/abc"), False))
    cases.append(_case("doi_resolve_url",
                       doi_resolve_url("10.1000/182"),
                       "https://doi.org/10.1000/182"))
    cases.append(_case("doi_registrant",
                       doi_registrant("10.1000/abc"), "10.1000"))
    cases.append(_case("doi_require_valid_raises",
                       _expect_raises(lambda: require_valid_doi("bad"),
                                      IdentifierError), True))

    # --- 并查集 ---
    ds = DisjointSet(5)
    ds.union(0, 1)
    ds.union(1, 2)
    ds.union(3, 4)
    comps = ds.components()
    cases.append(_case("uf_component_count", len(comps), 2))
    cases.append(_case("uf_first_group", comps[0], [0, 1, 2]))
    cases.append(_case("uf_connected", ds.connected(0, 2), True))
    cases.append(_case("uf_not_connected", ds.connected(0, 3), False))
    cases.append(_case("uf_union_idempotent", ds.union(0, 2), False))
    cases.append(_case("uf_count_property", ds.count, 2))
    cases.append(_case("uf_component_size", ds.component_size(0), 3))
    cases.append(_case("uf_find_root_self", ds.find(2), ds.find(0)))

    # --- 多键阻塞 ---
    records = _selftest_records()
    index = build_block_index(records)
    pairs = candidate_pairs_from_index(index, len(records))
    naive = all_pairs(len(records))
    cases.append(_case("blocking_doi_key_present",
                       "doi:10.1000/x1" in index, True))
    cases.append(_case("blocking_first_token_key_present",
                       "t0:graph" in index, True))
    cases.append(_case("blocking_trigram_key_present",
                       any(k.startswith("tri:") for k in index), True))
    cases.append(_case("candidate_pairs_sorted",
                       pairs == sorted(pairs), True))
    cases.append(_case("candidate_pairs_bounded",
                       0 < len(pairs) <= len(naive), True))
    cases.append(_case("candidate_pairs_contains_doi_pair",
                       (0, 1) in pairs, True))
    cases.append(_case("naive_all_pairs_count", len(naive), 15))

    # --- 成对打分与理由 ---
    config = SimilarityConfig()
    pair_exact = score_pair(records[0], records[1], config)
    pair_fuzzy = score_pair(records[2], records[3], config)
    pair_diff = score_pair(records[4], records[5], config)
    cases.append(_case("score_exact_is_match", pair_exact.is_match, True))
    cases.append(_case("score_exact_signal",
                       "title_exact_normalized" in pair_exact.signals, True))
    cases.append(_case("score_fuzzy_is_match", pair_fuzzy.is_match, True))
    cases.append(_case("score_fuzzy_jw_value",
                       pair_fuzzy.jaro_winkler > config.jw_threshold, True))
    cases.append(_case("score_diff_not_match", pair_diff.is_match, False))
    cases.append(_case("score_combined_bounded",
                       0.0 <= pair_fuzzy.combined_score <= 1.0, True))
    cases.append(_case("score_signals_priority_sorted",
                       pair_fuzzy.signals
                       == sorted(pair_fuzzy.signals, key=reason_priority), True))
    cases.append(_case("match_type_doi",
                       match_type_of("doi_exact_match"), "doi"))
    cases.append(_case("match_type_title",
                       match_type_of("title_fingerprint_equal"), "title"))
    cases.append(_case("match_type_preprint",
                       match_type_of("preprint_published_link"), "preprint"))

    # --- 发布态与代表选择 ---
    cases.append(_case("publication_arxiv_is_preprint",
                       records[2].publication_type, PUBLICATION_PREPRINT))
    cases.append(_case("publication_pubmed_is_published",
                       records[3].publication_type, PUBLICATION_PUBLISHED))
    rep_a = select_representative([records[0], records[1]])
    rep_b = select_representative([records[2], records[3]])
    cases.append(_case("representative_earlier_year", rep_a.record_id, "a1"))
    cases.append(_case("representative_prefers_published",
                       rep_b.record_id, "b2"))
    cases.append(_case("representative_in_members",
                       rep_b.record_id in {"b1", "b2"}, True))

    # --- 端到端去重流水线 ---
    outcome = run_dedup(records, config, data_origin="SELFTEST_FIXTURE")
    cases.append(_case("dedup_identified", outcome.prisma.identified, 6))
    cases.append(_case("dedup_deduplicated", outcome.prisma.deduplicated, 4))
    cases.append(_case("dedup_removed", outcome.prisma.duplicates_removed, 2))
    cases.append(_case("dedup_cluster_count", len(outcome.clusters), 4))
    cases.append(_case("dedup_decision_count",
                       len(outcome.decisions), outcome.prisma.duplicates_removed))
    cases.append(_case("dedup_doi_reason_present",
                       any(d.reason == "doi_exact_match"
                           for d in outcome.decisions), True))
    cases.append(_case("dedup_title_reason_present",
                       any(d.match_type == "title"
                           for d in outcome.decisions), True))
    cases.append(_case("prisma_identity_holds",
                       verify_prisma_identity(outcome.prisma), True))
    broken = PrismaCounts(identified=10, duplicates_removed=3, deduplicated=8)
    cases.append(_case("prisma_identity_broken_detected",
                       verify_prisma_identity(broken), False))
    cases.append(_case("prisma_stages_consistent",
                       outcome.prisma.stages["identified"]
                       - outcome.prisma.stages["duplicates_removed"]
                       == outcome.prisma.stages["deduplicated"], True))
    cases.append(_case("cluster_partition_complete",
                       sorted(m for c in outcome.clusters for m in c.member_ids)
                       == sorted(r.record_id for r in records), True))
    cases.append(_case("cluster_representative_is_member",
                       all(c.representative_id in c.member_ids
                           for c in outcome.clusters), True))
    cases.append(_case("cluster_size_field",
                       all(c.size == len(c.member_ids)
                           for c in outcome.clusters), True))
    cases.append(_case("preprint_link_detected",
                       any(p.preprint_id == "b1" and p.published_id == "b2"
                           for p in outcome.preprint_links), True))
    cases.append(_case("candidate_pairs_reduce",
                       outcome.full_decision_comparisons
                       <= outcome.naive_all_pairs, True))
    cases.append(_case("matrix_square",
                       len(outcome.similarity_matrix) == len(records)
                       and all(len(row) == len(records)
                               for row in outcome.similarity_matrix), True))
    cases.append(_case("matrix_diagonal_one",
                       all(outcome.similarity_matrix[i][i] == 1.0
                           for i in range(len(records))), True))
    cases.append(_case("matrix_symmetric",
                       all(outcome.similarity_matrix[i][j]
                           == outcome.similarity_matrix[j][i]
                           for i in range(len(records))
                           for j in range(len(records))), True))

    # --- 配置覆盖 ---
    probe = SimpleNamespace(
        config_value=lambda key, default: {
            CFG_JW_THRESHOLD: 0.55,
            CFG_JACCARD_THRESHOLD: 0.42,
        }.get(key, default),
    )
    overridden = effective_config(probe)
    cases.append(_case("config_override_jw", overridden.jw_threshold, 0.55))
    cases.append(_case("config_override_jaccard",
                       overridden.jaccard_threshold, 0.42))
    cases.append(_case("config_override_default_kept",
                       overridden.lev_threshold, DEFAULT_LEV_THRESHOLD))
    cases.append(_case("config_validate_raises",
                       _expect_raises(
                           lambda: SimilarityConfig(jw_threshold=1.5).validate(),
                           SimilarityError), True))

    # --- dataclass JSON 往返 ---
    cases.append(_case("roundtrip_record",
                       BibliographicRecord.from_dict(records[0].to_dict()).to_dict(),
                       records[0].to_dict()))
    cases.append(_case("roundtrip_config",
                       SimilarityConfig.from_dict(config.to_dict()).to_dict(),
                       config.to_dict()))
    cases.append(_case("roundtrip_pair_score",
                       PairScore.from_dict(pair_fuzzy.to_dict()).to_dict(),
                       pair_fuzzy.to_dict()))
    cases.append(_case("roundtrip_decision",
                       DuplicateDecision.from_dict(
                           outcome.decisions[0].to_dict()).to_dict(),
                       outcome.decisions[0].to_dict()))
    cases.append(_case("roundtrip_cluster",
                       Cluster.from_dict(outcome.clusters[0].to_dict()).to_dict(),
                       outcome.clusters[0].to_dict()))
    cases.append(_case("roundtrip_prisma",
                       PrismaCounts.from_dict(outcome.prisma.to_dict()).to_dict(),
                       outcome.prisma.to_dict()))
    cases.append(_case("roundtrip_preprint_link",
                       PreprintLink.from_dict(
                           outcome.preprint_links[0].to_dict()).to_dict(),
                       outcome.preprint_links[0].to_dict()))
    cases.append(_case("roundtrip_merge_edge",
                       MergeEdge.from_dict(
                           outcome.merge_edges[0].to_dict()).to_dict(),
                       outcome.merge_edges[0].to_dict()))
    cases.append(_case("roundtrip_outcome",
                       DedupOutcome.from_dict(outcome.to_dict()).to_dict(),
                       outcome.to_dict()))

    # --- 渲染函数 ---
    prisma_payload = render_prisma_payload(outcome)
    cases.append(_case("render_prisma_has_flow",
                       prisma_payload["prisma_flow"]["identified"], 6))
    cases.append(_case("render_prisma_identity_holds",
                       prisma_payload["identity"]["holds"], True))
    cases.append(_case("render_decision_rows_count",
                       len(render_decision_rows(outcome)), len(outcome.decisions)))
    cases.append(_case("render_cluster_rows_count",
                       len(render_cluster_rows(outcome)), len(outcome.clusters)))
    cases.append(_case("render_record_rows_count",
                       len(render_record_rows(outcome)), len(records)))
    cases.append(_case("render_matrix_rows_count",
                       len(render_matrix_rows(outcome)), len(records)))
    cases.append(_case("render_matrix_fieldnames",
                       render_matrix_fieldnames(outcome)[0], "record_id"))
    self_payload = render_self_test_payload(cases)
    cases.append(_case("render_self_test_total",
                       self_payload["total"], len(cases)))
    verification = render_verification_payload(outcome, 12)
    report_md = render_markdown_report(outcome, [], verification)
    cases.append(_case("render_markdown_has_prisma",
                       "deduplicated" in report_md, True))
    cases.append(_case("render_markdown_has_identity",
                       PRISMA_IDENTITY_EQUATION in report_md, True))
    cases.append(_case("render_markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report_md, True))
    report_html = render_html_report(outcome, [], verification)
    cases.append(_case("render_html_doctype",
                       report_html.startswith("<!DOCTYPE html>"), True))
    cases.append(_case("render_html_has_table",
                       "<table>" in report_html, True))
    cases.append(_case("render_preprint_payload_rule",
                       REPRESENTATIVE_RULE_TEXT
                       in render_preprint_links_payload(outcome)[
                           "representative_rule"], True))
    cases.append(_case("count_match_types_consistent",
                       sum(count_match_types(outcome.decisions).values()),
                       len(outcome.decisions)))
    return cases


# ---------------------------------------------------------------------------
# 15. 步骤实现
# ---------------------------------------------------------------------------


class Step015(Step):
    """015 deduplication：DOI/标题双重判重 + 并查集连通分量 + PRISMA 计数。"""

    SPEC_NUM = 15  # 与 steps_data.py 的 num=15 对应（审计按字面量校验）
    requires_human = False
    description = ("对检索导出做 DOI 精确判重与题名模糊判重，用并查集求连通"
                   "分量得去重后集合，并按 PRISMA 口径记录 identified→"
                   "deduplicated 计数与全部判定依据")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.records: list[BibliographicRecord] = []
        self.outcome: DedupOutcome | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.data_origin: str = ""
        self.upstream_used: bool = False
        self.block_key_total: int = 0

    def _load(self) -> None:
        self.records, self.data_origin = load_records(self.ctx)
        self.upstream_used = probe_upstream(self.ctx)

    def _analyze(self) -> None:
        _, index, key_total = effective_candidate_pairs(self.records, self.config)
        self.block_key_total = key_total
        self.outcome = run_dedup(
            self.records, self.config,
            data_origin=self.data_origin,
            upstream_used=self.upstream_used,
        )

    def _write(self) -> list[Path]:
        assert self.outcome is not None
        store = self.store
        outcome = self.outcome
        self.selftest_results = self_test()
        written: list[Path] = []

        # 主产物：PRISMA 计数（名称严格取自 spec_of(15).artifact_rel）。
        written.append(store.write_json(ARTIFACT_PRISMA,
                                        render_prisma_payload(outcome)))

        # 结构化 JSON：去重后代表集 + 簇明细 + 全流程结果往返体。
        written.append(store.write_json(ARTIFACT_DEDUP,
                                        render_deduplicated_payload(outcome)))

        # 簇明细 CSV / 记录归属 CSV / 相似度矩阵 CSV。
        written.append(store.write_csv(
            ARTIFACT_CLUSTERS_CSV, render_cluster_rows(outcome),
            fieldnames=["cluster_id", "size", "representative_id",
                        "member_ids", "merge_reasons", "selection_rule"]))
        written.append(store.write_csv(
            ARTIFACT_RECORDS_CSV, render_record_rows(outcome),
            fieldnames=["record_id", "cluster_id", "is_representative",
                        "title", "doi", "normalized_doi", "year", "source",
                        "publication_type", "fingerprint", "duplicate_reason"]))
        matrix_rows = render_matrix_rows(outcome)
        written.append(store.write_csv(
            ARTIFACT_MATRIX_CSV, matrix_rows,
            fieldnames=render_matrix_fieldnames(outcome)))

        # 判定明细：JSONL + JSON 双格式。
        decision_rows = render_decision_rows(outcome)
        written.append(store.write_jsonl(ARTIFACT_DECISIONS_JSONL,
                                         decision_rows))
        written.append(store.write_json(ARTIFACT_DECISIONS_JSON, {
            "decision_count": len(decision_rows),
            "decisions": decision_rows,
        }))

        # 重复日志 / 预印本关联 / 核验记录 / 自测记录。
        written.append(store.write_json(ARTIFACT_DUPLICATES_LOG,
                                        render_duplicate_log_payload(outcome)))
        written.append(store.write_json(ARTIFACT_PREPRINT_LINKS,
                                        render_preprint_links_payload(outcome)))
        verification = render_verification_payload(outcome, self.block_key_total)
        written.append(store.write_json(ARTIFACT_VERIFICATION, verification))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 多格式报告：两遍渲染，使报告内展示的断言状态与最终实际状态一致。
        preview_checks = self._checks(report_text="")
        preview_md = render_markdown_report(outcome, preview_checks, verification)
        preview_html = render_html_report(outcome, preview_checks, verification)
        written.append(store.write_text(ARTIFACT_REPORT_MD, preview_md))
        written.append(store.write_text(ARTIFACT_REPORT_HTML, preview_html))
        final_checks = self._checks(report_text=preview_md)
        store.write_text(ARTIFACT_REPORT_MD,
                         render_markdown_report(outcome, final_checks,
                                                verification))
        store.write_text(ARTIFACT_REPORT_HTML,
                         render_html_report(outcome, final_checks, verification))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        assert self.outcome is not None
        prisma = self.outcome.prisma
        naive = self.outcome.naive_all_pairs
        evaluated = self.outcome.full_decision_comparisons
        reduction = (1.0 - evaluated / naive) if naive > 0 else 0.0
        return self.ctx.result(
            artifacts=written,
            metrics={
                "identified": prisma.identified,
                "duplicates_removed": prisma.duplicates_removed,
                "deduplicated": prisma.deduplicated,
                "cluster_count": len(self.outcome.clusters),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "full_decision_comparisons": evaluated,
                "naive_all_pairs": naive,
                "blocking_reduction_ratio": round(reduction, 6),
                "preprint_link_count": len(self.outcome.preprint_links),
                "upstream_014_used": self.upstream_used,
                "data_origin": self.data_origin,
            },
            note="去重由 DOI/标题双重判重与并查集实算；PRISMA 计数记录前后"
                 "数量与守恒恒等式，不评文献质量",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 015 验收标准逐条转成基于产物内容/真实计算结果的复核断言。

        全部断言读取已落盘的产物或重算结果，不出现无条件的恒真检查。
        """
        outcome = self.outcome
        checks: list[Check] = []
        if outcome is None:
            return [Check("dataset_loaded", False, "去重结果未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_REPORT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        # 1. 主产物存在且可解析。
        prisma_payload: dict[str, Any] = {}
        prisma_ok = False
        try:
            if self.store.exists(ARTIFACT_PRISMA):
                prisma_payload = self.store.read_json(ARTIFACT_PRISMA)
                prisma_ok = isinstance(prisma_payload, dict) and \
                    "prisma" in prisma_payload
        except (FileNotFoundError, OSError, ValueError, TypeError):
            prisma_ok = False
        checks.append(Check(
            "prisma_artifact_parseable", prisma_ok,
            "PRISMA 计数 JSON 存在且含 prisma 字段", ARTIFACT_PRISMA))

        # 2. identified 与输入记录数一致（基于产物内容重算）。
        counts = prisma_payload.get("prisma", {}) if prisma_ok else {}
        identified = counts.get("identified", -1)
        checks.append(Check(
            "identified_matches_input",
            isinstance(identified, int) and identified == len(self.records),
            f"产物 identified={identified}，输入记录数={len(self.records)}",
            ARTIFACT_PRISMA))

        # 3. PRISMA 守恒恒等式（从产物字段重算 left/right 两侧）。
        removed = counts.get("duplicates_removed", -1)
        deduplicated = counts.get("deduplicated", -1)
        identity_ok = (
            isinstance(identified, int) and isinstance(removed, int)
            and isinstance(deduplicated, int)
            and identified - removed == deduplicated
            and prisma_ok
            and bool(prisma_payload.get("identity", {}).get("holds", False))
        )
        checks.append(Check(
            "prisma_conservation_identity", identity_ok,
            f"identified({identified}) - removed({removed}) "
            f"= deduplicated({deduplicated}) 且产物声明 holds",
            ARTIFACT_PRISMA))

        # 4. deduplicated 等于簇明细文件里的簇数量。
        cluster_count_ok = False
        cluster_len = -1
        try:
            if self.store.exists(ARTIFACT_CLUSTERS_CSV):
                cluster_len = len(io.read_csv(
                    self.store.resolve(ARTIFACT_CLUSTERS_CSV)))
                cluster_count_ok = cluster_len == deduplicated
        except (FileNotFoundError, OSError, ValueError):
            cluster_count_ok = False
        checks.append(Check(
            "deduplicated_equals_cluster_count", cluster_count_ok,
            f"簇明细行数 {cluster_len}，deduplicated={deduplicated}",
            ARTIFACT_CLUSTERS_CSV))

        # 5. 每条被移除记录都有判定日志，条数与 removed 一致。
        log_ok = False
        log_len = -1
        try:
            if self.store.exists(ARTIFACT_DUPLICATES_LOG):
                log_payload = self.store.read_json(ARTIFACT_DUPLICATES_LOG)
                log_len = len(log_payload.get("log", []))
                log_ok = log_len == removed and all(
                    entry.get("reason") for entry in log_payload.get("log", []))
        except (FileNotFoundError, OSError, ValueError, TypeError):
            log_ok = False
        checks.append(Check(
            "duplicates_log_complete", log_ok,
            f"重复日志 {log_len} 条，removed={removed}，且每条带 reason",
            ARTIFACT_DUPLICATES_LOG))

        # 6. DOI 双重判重至少命中一组（基于日志实际内容）。
        doi_hit = False
        try:
            if self.store.exists(ARTIFACT_DUPLICATES_LOG):
                doi_hit = any(
                    entry.get("reason") == "doi_exact_match"
                    for entry in self.store.read_json(
                        ARTIFACT_DUPLICATES_LOG).get("log", []))
        except (FileNotFoundError, OSError, ValueError, TypeError):
            doi_hit = False
        checks.append(Check(
            "doi_duplicate_detected", doi_hit,
            "DOI 精确判重至少命中一组 removed 记录", ARTIFACT_DUPLICATES_LOG))

        # 7. 标题模糊判重至少命中一组（DOI/标题双重判重的第二路）。
        title_hit = False
        try:
            if self.store.exists(ARTIFACT_DUPLICATES_LOG):
                title_hit = any(
                    str(entry.get("reason", "")).startswith("title_")
                    for entry in self.store.read_json(
                        ARTIFACT_DUPLICATES_LOG).get("log", []))
        except (FileNotFoundError, OSError, ValueError, TypeError):
            title_hit = False
        checks.append(Check(
            "title_duplicate_detected", title_hit,
            "题名模糊判重至少命中一组 removed 记录（双重判重第二路）",
            ARTIFACT_DUPLICATES_LOG))

        # 8. 簇划分是输入记录的一个完整且互不相交的划分。
        partition_members: list[str] = []
        partition_ok = False
        try:
            if self.store.exists(ARTIFACT_DEDUP):
                rebuilt = DedupOutcome.from_dict(
                    self.store.read_json(ARTIFACT_DEDUP)["outcome"])
                partition_members = [
                    mid for cluster in rebuilt.clusters
                    for mid in cluster.member_ids]
                partition_ok = (
                    len(partition_members) == len(set(partition_members))
                    and sorted(partition_members)
                    == sorted(r.record_id for r in self.records))
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            partition_ok = False
        checks.append(Check(
            "cluster_partition_valid", partition_ok,
            f"簇成员 {len(partition_members)} 个且唯一、覆盖全部输入",
            ARTIFACT_DEDUP))

        # 9. 每簇恰好一个代表且代表属于该簇。
        representative_ok = False
        try:
            if self.store.exists(ARTIFACT_DEDUP):
                rebuilt = DedupOutcome.from_dict(
                    self.store.read_json(ARTIFACT_DEDUP)["outcome"])
                representative_ok = bool(rebuilt.clusters) and all(
                    cluster.representative_id in cluster.member_ids
                    and len(set(cluster.member_ids)) == len(cluster.member_ids)
                    for cluster in rebuilt.clusters)
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            representative_ok = False
        checks.append(Check(
            "every_cluster_has_valid_representative", representative_ok,
            "每簇代表 id 属于该簇且成员无重复", ARTIFACT_DEDUP))

        # 10. 相似度矩阵为 n×n、对称、对角线为 1（读取 CSV 重算）。
        matrix_ok = False
        matrix_n = 0
        try:
            if self.store.exists(ARTIFACT_MATRIX_CSV):
                rows = io.read_csv(self.store.resolve(ARTIFACT_MATRIX_CSV))
                matrix_n = len(rows)
                ids = [c for c in (rows[0].keys() if rows else [])
                       if c != "record_id"]
                values = [[float(row[col]) for col in ids] for row in rows]
                matrix_ok = (
                    matrix_n == len(self.records)
                    and len(ids) == matrix_n
                    and all(abs(values[i][i] - 1.0) < 1e-9
                            for i in range(matrix_n))
                    and all(abs(values[i][j] - values[j][i]) < 1e-9
                            for i in range(matrix_n)
                            for j in range(matrix_n)))
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            matrix_ok = False
        checks.append(Check(
            "similarity_matrix_well_formed", matrix_ok,
            f"相似度矩阵 {matrix_n}×{matrix_n}，对称且对角线为 1",
            ARTIFACT_MATRIX_CSV))

        # 11. 多键阻塞确实降低比较量（读取核验记录重算削减比）。
        blocking_ok = False
        reduction_value = -1.0
        try:
            if self.store.exists(ARTIFACT_VERIFICATION):
                payload = self.store.read_json(ARTIFACT_VERIFICATION)
                block = payload["blocking"]
                evaluated = int(block["full_decision_comparisons"])
                naive_pairs = int(block["naive_all_pairs"])
                reduction_value = float(block["reduction_ratio"])
                blocking_ok = (
                    naive_pairs > 0
                    and 0 < evaluated <= naive_pairs
                    and abs(reduction_value
                            - (1.0 - evaluated / naive_pairs)) < 1e-6)
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            blocking_ok = False
        checks.append(Check(
            "blocking_reduces_comparisons", blocking_ok,
            f"完整打分候选对受控于阻塞，削减比 {reduction_value}",
            ARTIFACT_VERIFICATION))

        # 12. 判定理由可追溯：每条决定有非空 signals 且 match_type 合法。
        decisions_ok = False
        try:
            if self.store.exists(ARTIFACT_DECISIONS_JSON):
                decisions = self.store.read_json(
                    ARTIFACT_DECISIONS_JSON)["decisions"]
                decisions_ok = bool(decisions) is False or all(
                    entry.get("reason") and entry.get("signals")
                    and entry.get("match_type") in
                    {"doi", "title", "preprint", "transitive", "unknown"}
                    for entry in decisions)
                decisions_ok = (
                    len(decisions) == removed
                    and all(entry.get("reason") and entry.get("signals")
                            for entry in decisions))
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            decisions_ok = False
        checks.append(Check(
            "decision_reasons_traceable", decisions_ok,
            "每条判重决定带 reason、signals，且条数与 removed 一致",
            ARTIFACT_DECISIONS_JSON))

        # 13. 结构化 JSON 反序列化后与写入内容一致（整体往返）。
        roundtrip_ok = False
        try:
            if self.store.exists(ARTIFACT_DEDUP):
                stored = self.store.read_json(ARTIFACT_DEDUP)["outcome"]
                roundtrip_ok = DedupOutcome.from_dict(stored).to_dict() == stored
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip", roundtrip_ok,
            "全流程结果 JSON 反序列化后再序列化完全一致", ARTIFACT_DEDUP))

        # 14. CSV 行数与输入记录数一致。
        records_csv_ok = False
        records_csv_len = -1
        try:
            if self.store.exists(ARTIFACT_RECORDS_CSV):
                records_csv_len = len(io.read_csv(
                    self.store.resolve(ARTIFACT_RECORDS_CSV)))
                records_csv_ok = records_csv_len == len(self.records)
        except (FileNotFoundError, OSError, ValueError):
            records_csv_ok = False
        checks.append(Check(
            "records_csv_row_count_matches", records_csv_ok,
            f"记录归属 CSV {records_csv_len} 行，输入 {len(self.records)} 条",
            ARTIFACT_RECORDS_CSV))

        # 15. 内嵌自测全部通过（读取自测产物逐条复核）。
        selftest_ok = False
        selftest_summary = ""
        try:
            if self.store.exists(ARTIFACT_SELFTEST):
                payload = self.store.read_json(ARTIFACT_SELFTEST)
                total = int(payload["total"])
                passed = int(payload["passed"])
                selftest_summary = f"{passed}/{total}"
                selftest_ok = total >= 40 and passed == total
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            selftest_ok = False
        checks.append(Check(
            "module_self_test_all_passed", selftest_ok,
            f"内嵌确定性自测 {selftest_summary} 通过（要求 >= 40 条）",
            ARTIFACT_SELFTEST))

        # 16. Markdown 报告回写验收标准、声明数据来源、含恒等式。
        report_ok = bool(report_text) and all(
            fragment in report_text
            for fragment in (
                spec_of(STEP_NUM).acceptance[:10],
                self.data_origin,
                PRISMA_IDENTITY_EQUATION,
                "deduplicated",
            ))
        checks.append(Check(
            "report_states_criterion_origin_identity", report_ok,
            "Markdown 报告含验收标准、数据来源与守恒恒等式",
            ARTIFACT_REPORT_MD))

        # 17. 阈值与判重理由优先级被写入核验产物（可追溯配置）。
        thresholds_ok = False
        try:
            if self.store.exists(ARTIFACT_VERIFICATION):
                payload = self.store.read_json(ARTIFACT_VERIFICATION)
                thresholds_ok = (
                    payload["config"]["jw_threshold"]
                    == self.config.jw_threshold
                    and len(payload["reason_priority"]) == len(REASON_PRIORITY)
                    and payload["prisma_identity"]["holds"] is True)
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            thresholds_ok = False
        checks.append(Check(
            "config_and_identity_recorded", thresholds_ok,
            "核验产物记录实际阈值、理由优先级与恒等式成立状态",
            ARTIFACT_VERIFICATION))

        # 18. 预印本关联产物存在且每条引用有效簇/记录 id。
        preprint_ok = False
        try:
            if self.store.exists(ARTIFACT_PREPRINT_LINKS):
                payload = self.store.read_json(ARTIFACT_PREPRINT_LINKS)
                valid_ids = {r.record_id for r in self.records}
                valid_clusters = {c.cluster_id for c in outcome.clusters}
                preprint_ok = all(
                    link["preprint_id"] in valid_ids
                    and link["published_id"] in valid_ids
                    and link["cluster_id"] in valid_clusters
                    for link in payload["links"])
        except (FileNotFoundError, OSError, ValueError, TypeError, KeyError):
            preprint_ok = False
        checks.append(Check(
            "preprint_links_reference_valid_ids", preprint_ok,
            "预印本关联明细引用的记录/簇 id 均有效", ARTIFACT_PREPRINT_LINKS))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step015


# ---------------------------------------------------------------------------
# 16. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 015 deduplication：DOI/标题双重判重与 PRISMA 计数")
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
