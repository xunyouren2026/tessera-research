# -*- coding: utf-8 -*-
"""步骤 043/100 · index_building（倒排索引构建与 BM25 检索）。

规格（唯一来源：项目根 steps_data.py 的 num=43 条目，本模块不复制假规格）：
    职责  : 构建检索/索引（关键词+向量）
    输入  : 042
    输出  : 索引产物 + 构建参数
    产物  : outputs/043_index/   （目录型产物）
    验收  : 索引可复现（参数+版本登记）；抽样查询验证可用

本模块做的是一件真实、有限、可验证的软件工作：**把一个文档集变成带词频与
位置的倒排索引，用 Okapi BM25（平滑 IDF、可调 k1/b）对布尔 AND/OR/NOT 查询
打分排序，并把「构建参数 + 分词器版本 + 源码/语料 SHA-256」登记下来，通过
固定种子下的两次独立重建做逐字节一致性比对；最后真实执行若干抽样查询，
逐条记录 top-k 文档与分数，并断言至少一条查询命中预期文档**。

它明确不做、也绝不伪装做的事：
    * 不代替研究者准备语料。文档集、构建参数、抽样查询与预期命中均来自
      ``selftest_inputs/043_input.json``（自检）或 ``inputs/043_input.json``
      （真实）；缺输入即由框架抛 EvidenceError 阻塞，程序不兜底造数。
    * 不把「本地倒排索引」谎称为「生产级向量检索」。本步只实现纯标准库的
      关键词倒排索引 + BM25 打分；没有引入 FAISS / Elasticsearch / pgvector，
      也不联网、不调用任何外部服务。SKILL.md 里列出的现成工具仅作背景说明，
      并非本实现依赖。
    * 不把「逐字节一致」说成「科研结论已被复核」。可复现性只证明：在同一
      参数、同一分词器版本、同一语料、固定种子下，索引构建的规范化字节序列
      完全一致；它与数据真实性、结论有效性无关。
    * 不把合成自检材料冒充真实证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。
    * 不代写研究内容、不臆造命中量、不下达「冷热/优劣」判定。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包。分词、词项规范化、倒排 postings、
文档长度/平均长度、平滑 IDF、BM25 内核、布尔查询词法与递归下降语法分析、
确定性排序、统计守恒、SHA-256 复现登记、多格式渲染、确定性自测全部在本文件
内用标准库真实实现。可直接单跑：

    python 043_index_building/s043_index_building.py --self-test
    python 043_index_building/s043_index_building.py --list-tests
    python 043_index_building/s043_index_building.py --selftest
    python -m research_agent run 043 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（043_index_building/），不是 Python 包。
# 加入项目根，使 `python 043_index_building/s043_index_building.py --self-test`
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

STEP_NUM = 43
SLUG = "index_building"

# 主产物是目录型：outputs/043_index/。目录内写多个真实文件 + _index.json。
ARTIFACT_DIR = "043_index"
ARTIFACT_POSTINGS = "043_index/postings.json"
ARTIFACT_DOC_STATS = "043_index/doc_stats.csv"
ARTIFACT_LEXICON = "043_index/lexicon.jsonl"
ARTIFACT_BUILD_PARAMS = "043_index/build_params.json"
ARTIFACT_STATISTICS = "043_index/index_statistics.json"
ARTIFACT_QUERY_LOG = "043_index/query_validation.jsonl"
ARTIFACT_REPRO = "043_index/reproducibility.json"
ARTIFACT_README = "043_index/README.md"
ARTIFACT_INDEX = "043_index/_index.json"
# 步骤级产物（写在 outputs/ 根下）。
ARTIFACT_SELFTEST = "043_self_test.json"
ARTIFACT_VERIFICATION = "043_verification.json"

INPUT_NAME = "043_input"

# 版本登记：分词器、BM25 公式、索引序列化格式各有一个显式版本号。
# 这些版本字符串会被写进 build_params.json / reproducibility.json，供复现比对。
TOKENIZER_VERSION = "tok-1.0-cjk-char-latin-word"
BM25_FORMULA_VERSION = "bm25-okapi-smoothed-idf-1.0"
INDEX_FORMAT_VERSION = "inverted-index-postings-1.0"

# 方法学参数默认值：均可被 ctx.config_value(key, default) 覆盖。
DEFAULT_K1 = 1.5
DEFAULT_B = 0.75
DEFAULT_IDF_SMOOTHING = "lucene"
DEFAULT_TOP_K = 5
DEFAULT_SEED = 20261115
DEFAULT_REMOVE_STOPWORDS = True
DEFAULT_LOWERCASE = True

# 允许的 IDF 平滑方式枚举（config_value 覆盖时必须是集合内成员）。
IDF_SMOOTHINGS = frozenset({"lucene", "classic", "robertson", "none"})
# BM25 参数的合法范围（校验输入不合规，属于数据问题而非程序 bug）。
BM25_K1_MIN, BM25_K1_MAX = 0.0, 10.0
BM25_B_MIN, BM25_B_MAX = 0.0, 1.0
BM25_TOP_K_MIN = 1
BM25_TOP_K_MAX = 100

# 布尔查询操作符（大写比较，词法分析阶段大小写不敏感）。
BOOL_OPERATORS = frozenset({"AND", "OR", "NOT"})
BOOL_TOKEN_KINDS = frozenset({"TERM", "AND", "OR", "NOT", "LP", "RP", "EOF"})

# 停用词表：英文功能词 + 少量中文功能字。分词后按词元精确匹配移除。
# 注意不要把 index / term / postings / query / bm25 / ranking / frequency 等
# 本步关注的检索词放进停用词，否则会破坏抽样查询的可命中性。
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "that", "using", "based", "via", "its", "it", "can", "into", "per",
    "their", "these", "those", "over", "under", "both", "each", "how",
    "many", "appear", "appearing", "support", "supports", "evaluated",
    "的", "与", "和", "及", "在", "对", "中", "是", "为", "把", "被", "了",
    "这", "那", "一", "个", "到",
})

# 编译期正则：CJK 逐字切分范围、拉丁/数字词元、空白折叠、标点转空格表。
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 目录内需要在 _index.json 中登记（并计算 SHA-256）的真实文件清单。
# _index.json 自身不列入，避免自引用导致哈希循环。
INDEX_MANIFEST_FILES = (
    ARTIFACT_POSTINGS,
    ARTIFACT_DOC_STATS,
    ARTIFACT_LEXICON,
    ARTIFACT_BUILD_PARAMS,
    ARTIFACT_STATISTICS,
    ARTIFACT_QUERY_LOG,
    ARTIFACT_REPRO,
    ARTIFACT_README,
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class IndexBuildError(ValueError):
    """索引构建领域根异常。"""


class CorpusSchemaError(IndexBuildError):
    """文档集 / 抽样查询输入不符合 schema。"""


class TokenizationError(IndexBuildError):
    """分词或词项规范化过程出现不合规输入。"""


class QuerySyntaxError(IndexBuildError):
    """布尔查询词法或语法不合法。"""


class ReproducibilityError(IndexBuildError):
    """索引重建的规范化字节不一致，复现性校验失败。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Document:
    """一个待索引文档。

    ``tokens`` 与 ``length`` 是分词后的派生字段；``doc_id`` 必须非空且在
    语料内唯一，作为确定性排序的稳定键。
    """

    doc_id: str
    text: str
    tokens: list[str] = field(default_factory=list)
    length: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "text": self.text,
            "tokens": list(self.tokens),
            "length": int(self.length),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Document":
        tokens = payload.get("tokens", [])
        if isinstance(tokens, str):
            tokens = [t for t in tokens.split(",") if t]
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            text=str(payload.get("text", "")),
            tokens=[str(t) for t in tokens],
            length=int(payload.get("length", 0)),
        )

    def with_tokens(self, tokens: Sequence[str]) -> "Document":
        return Document(doc_id=self.doc_id, text=self.text,
                        tokens=list(tokens), length=len(tokens))


@dataclass
class Posting:
    """倒排表里的一条记录：某词项在某文档中的词频与出现位置。

    位置 ``positions`` 是该词元在文档「索引词元序列」中的 0 基下标；
    因此恒有 ``term_frequency == len(positions)``，供统计守恒校验。
    """

    doc_id: str
    term_frequency: int = 0
    positions: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "term_frequency": int(self.term_frequency),
            "positions": [int(p) for p in self.positions],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Posting":
        raw_positions = payload.get("positions", [])
        if not isinstance(raw_positions, (list, tuple)):
            raise CorpusSchemaError("Posting.positions 必须是列表")
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            term_frequency=int(payload.get("term_frequency", 0)),
            positions=[int(p) for p in raw_positions],
        )

    @property
    def position_count(self) -> int:
        return len(self.positions)


@dataclass
class PostingsList:
    """一个词项的完整倒排链。

    ``document_frequency``（df）与 ``collection_frequency``（cf）是派生量，
    保证 ``cf == sum(len(positions))``；postings 按 doc_id 升序存放，保证
    序列化确定性。
    """

    term: str
    postings: list[Posting] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "term": self.term,
            "postings": [p.to_dict() for p in self.postings],
            "document_frequency": self.document_frequency,
            "collection_frequency": self.collection_frequency,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PostingsList":
        raw_postings = payload.get("postings", [])
        if not isinstance(raw_postings, (list, tuple)):
            raise CorpusSchemaError("PostingsList.postings 必须是列表")
        postings = [
            Posting.from_dict(p) if isinstance(p, Mapping)
            else Posting(doc_id=str(p))
            for p in raw_postings
        ]
        return cls(term=str(payload.get("term", "")), postings=postings)

    @property
    def document_frequency(self) -> int:
        return len(self.postings)

    @property
    def collection_frequency(self) -> int:
        return sum(p.term_frequency for p in self.postings)

    def sorted_copy(self) -> "PostingsList":
        return PostingsList(
            term=self.term,
            postings=sorted(self.postings, key=lambda p: p.doc_id),
        )


@dataclass
class DocStats:
    """单文档统计：索引词元数、唯一词项数，供 BM25 长度归一化与守恒。"""

    doc_id: str
    indexed_length: int = 0
    unique_terms: int = 0
    position_total: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "indexed_length": int(self.indexed_length),
            "unique_terms": int(self.unique_terms),
            "position_total": int(self.position_total),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DocStats":
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            indexed_length=int(payload.get("indexed_length", 0)),
            unique_terms=int(payload.get("unique_terms", 0)),
            position_total=int(payload.get("position_total", 0)),
        )


@dataclass
class SampledQuery:
    """一条抽样查询定义：布尔查询式、预期命中文档、top-k。"""

    query_id: str
    query_text: str
    expected_doc_ids: list[str] = field(default_factory=list)
    top_k: int = DEFAULT_TOP_K
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "query_id": self.query_id,
            "query_text": self.query_text,
            "expected_doc_ids": list(self.expected_doc_ids),
            "top_k": int(self.top_k),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SampledQuery":
        expected = payload.get("expected_doc_ids", [])
        if isinstance(expected, str):
            expected = [e.strip() for e in expected.split(",") if e.strip()]
        return cls(
            query_id=str(payload.get("query_id", "")),
            query_text=str(payload.get("query_text", "")),
            expected_doc_ids=[str(e) for e in expected],
            top_k=int(payload.get("top_k", DEFAULT_TOP_K)),
            note=str(payload.get("note", "")),
        )


@dataclass
class BuildParams:
    """索引构建参数 + 版本 + 完整性登记。

    ``source_sha256`` / ``corpus_sha256`` 由 run() 真实计算后回填，不来自输入。
    """

    k1: float = DEFAULT_K1
    b: float = DEFAULT_B
    idf_smoothing: str = DEFAULT_IDF_SMOOTHING
    remove_stopwords: bool = DEFAULT_REMOVE_STOPWORDS
    lowercase: bool = DEFAULT_LOWERCASE
    seed: int = DEFAULT_SEED
    top_k_default: int = DEFAULT_TOP_K
    tokenizer_version: str = TOKENIZER_VERSION
    bm25_formula_version: str = BM25_FORMULA_VERSION
    index_format_version: str = INDEX_FORMAT_VERSION
    source_sha256: str = ""
    corpus_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "k1": float(self.k1),
            "b": float(self.b),
            "idf_smoothing": self.idf_smoothing,
            "remove_stopwords": bool(self.remove_stopwords),
            "lowercase": bool(self.lowercase),
            "seed": int(self.seed),
            "top_k_default": int(self.top_k_default),
            "tokenizer_version": self.tokenizer_version,
            "bm25_formula_version": self.bm25_formula_version,
            "index_format_version": self.index_format_version,
            "source_sha256": self.source_sha256,
            "corpus_sha256": self.corpus_sha256,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BuildParams":
        return cls(
            k1=float(payload.get("k1", DEFAULT_K1)),
            b=float(payload.get("b", DEFAULT_B)),
            idf_smoothing=str(payload.get("idf_smoothing", DEFAULT_IDF_SMOOTHING)),
            remove_stopwords=bool(payload.get("remove_stopwords", DEFAULT_REMOVE_STOPWORDS)),
            lowercase=bool(payload.get("lowercase", DEFAULT_LOWERCASE)),
            seed=int(payload.get("seed", DEFAULT_SEED)),
            top_k_default=int(payload.get("top_k_default", DEFAULT_TOP_K)),
            tokenizer_version=str(payload.get("tokenizer_version", TOKENIZER_VERSION)),
            bm25_formula_version=str(payload.get("bm25_formula_version", BM25_FORMULA_VERSION)),
            index_format_version=str(payload.get("index_format_version", INDEX_FORMAT_VERSION)),
            source_sha256=str(payload.get("source_sha256", "")),
            corpus_sha256=str(payload.get("corpus_sha256", "")),
        )


@dataclass
class QueryOutcome:
    """一条抽样查询的真实执行结果。

    ``ranked`` 是按 (-score, doc_id) 稳定排序后的完整候选打分列表；
    取前 ``top_k`` 条用于命中判定。``coverage`` 是正向词项在词表中的覆盖率。
    """

    query_id: str
    query_text: str
    positive_terms: list[str] = field(default_factory=list)
    negative_terms: list[str] = field(default_factory=list)
    candidate_count: int = 0
    ranked: list[dict[str, Any]] = field(default_factory=list)
    top_k: int = DEFAULT_TOP_K
    coverage: float = 0.0
    expected_doc_ids: list[str] = field(default_factory=list)
    expected_hit: bool = False
    ast_dict: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query_id": self.query_id,
            "query_text": self.query_text,
            "positive_terms": list(self.positive_terms),
            "negative_terms": list(self.negative_terms),
            "candidate_count": int(self.candidate_count),
            "ranked": [
                {
                    "doc_id": str(r.get("doc_id", "")),
                    "score": round(float(r.get("score", 0.0)), 12),
                    "rank": int(r.get("rank", 0)),
                }
                for r in self.ranked
            ],
            "top_k": int(self.top_k),
            "coverage": round(float(self.coverage), 6),
            "expected_doc_ids": list(self.expected_doc_ids),
            "expected_hit": bool(self.expected_hit),
            "ast_dict": dict(self.ast_dict),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QueryOutcome":
        ranked = payload.get("ranked", [])
        if not isinstance(ranked, (list, tuple)):
            raise CorpusSchemaError("QueryOutcome.ranked 必须是列表")
        return cls(
            query_id=str(payload.get("query_id", "")),
            query_text=str(payload.get("query_text", "")),
            positive_terms=[str(t) for t in payload.get("positive_terms", [])],
            negative_terms=[str(t) for t in payload.get("negative_terms", [])],
            candidate_count=int(payload.get("candidate_count", 0)),
            ranked=[dict(r) for r in ranked],
            top_k=int(payload.get("top_k", DEFAULT_TOP_K)),
            coverage=float(payload.get("coverage", 0.0)),
            expected_doc_ids=[str(e) for e in payload.get("expected_doc_ids", [])],
            expected_hit=bool(payload.get("expected_hit", False)),
            ast_dict=dict(payload.get("ast_dict", {})),
        )

    @property
    def top_doc_ids(self) -> list[str]:
        return [str(r.get("doc_id", "")) for r in self.ranked[: self.top_k]]


# ---------------------------------------------------------------------------
# 3. 文本 / 词项规范化与分词（全部本文件内联，纯标准库）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，用于词项规范化。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_cjk_char(ch: str) -> bool:
    """单字符是否落在 CJK 统一表意文字范围。"""
    return len(ch) == 1 and bool(CJK_RE.match(ch))


def normalize_term(raw: str, *, lowercase: bool = True) -> str:
    """把单个词元规范化：Unicode 折叠 -> 可选小写 -> 去标点 -> 去内部空白。

    CJK 连字在此阶段保持连写（切分交给 ``tokenize_with_positions``），
    拉丁词元折叠为紧凑小写形式。查词项规范化与建索引使用同一函数，保证
    查询词项能与索引词项对齐。
    """
    text = fold_unicode(str(raw)).strip()
    if lowercase:
        text = text.lower()
    text = text.translate(PUNCTUATION_TABLE)
    text = re.sub(r"\s+", "", text)
    return text


def is_stopword(term: str) -> bool:
    """词元是否命中停用词表。"""
    return term in STOPWORDS


def tokenize_with_positions(text: str, *, remove_stopwords: bool = True,
                            lowercase: bool = True) -> list[str]:
    """中英混合分词，返回「索引词元序列」。

    * CJK 逐字切分；拉丁/数字按连续字母数字成词；标点作分隔符；
    * 每个词元经 normalize_term 规范化；
    * 停用词与空串被剔除；
    * 返回列表的下标即为该词元在文档中的位置（0 基，连续）。

    位置连续是整个统计守恒（词频 == 位置数 == 文档长度）成立的前提。
    """
    if text is None:
        raise TokenizationError("分词输入为 None")
    folded = fold_unicode(str(text))
    if lowercase:
        folded = folded.lower()
    folded = folded.translate(PUNCTUATION_TABLE)

    raw_tokens: list[str] = []
    buffer: list[str] = []
    for ch in folded:
        if is_cjk_char(ch):
            if buffer:
                raw_tokens.append("".join(buffer))
                buffer = []
            raw_tokens.append(ch)
        elif ch.isalnum():
            buffer.append(ch)
        else:
            if buffer:
                raw_tokens.append("".join(buffer))
                buffer = []
    if buffer:
        raw_tokens.append("".join(buffer))

    tokens: list[str] = []
    for raw in raw_tokens:
        term = normalize_term(raw, lowercase=lowercase)
        if not term:
            continue
        if remove_stopwords and is_stopword(term):
            continue
        tokens.append(term)
    return tokens


def token_positions(tokens: Sequence[str]) -> dict[str, list[int]]:
    """把词元序列折叠为 {term: [positions...]}，词频即位置数。"""
    positions: dict[str, list[int]] = {}
    for index, term in enumerate(tokens):
        positions.setdefault(term, []).append(index)
    return positions


# ---------------------------------------------------------------------------
# 4. 倒排索引构建与统计守恒
# ---------------------------------------------------------------------------


def build_document_postings(text: str, *, remove_stopwords: bool = True,
                            lowercase: bool = True) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """对单文档分词并产出 {term: {tf, positions}}，同时返回词元序列。"""
    tokens = tokenize_with_positions(
        text, remove_stopwords=remove_stopwords, lowercase=lowercase
    )
    raw_positions = token_positions(tokens)
    term_map: dict[str, dict[str, Any]] = {}
    for term in sorted(raw_positions):
        positions = list(raw_positions[term])
        term_map[term] = {
            "tf": len(positions),
            "positions": positions,
        }
    return tokens, term_map


def build_inverted_index(
    documents: Sequence[Document],
    *,
    remove_stopwords: bool = True,
    lowercase: bool = True,
) -> tuple[dict[str, PostingsList], list[Document], dict[str, int], dict[str, int]]:
    """构建倒排索引。

    返回 ``(index, tokenized_documents, doc_lengths, doc_unique)``。
    索引中词项按字典序、每条 postings 按 doc_id 升序排列，因此结果与输入
    文档顺序无关，这是「固定种子下重建逐字节一致」的结构基础。
    """
    if not documents:
        raise CorpusSchemaError("文档集为空，无法构建倒排索引")
    seen_ids: set[str] = set()
    for doc in documents:
        if not doc.doc_id:
            raise CorpusSchemaError("存在空 doc_id")
        if doc.doc_id in seen_ids:
            raise CorpusSchemaError(f"doc_id 重复：{doc.doc_id}")
        seen_ids.add(doc.doc_id)

    inverted: dict[str, list[Posting]] = {}
    doc_lengths: dict[str, int] = {}
    doc_unique: dict[str, int] = {}
    tokenized: list[Document] = []
    for doc in documents:
        tokens, term_map = build_document_postings(
            doc.text, remove_stopwords=remove_stopwords, lowercase=lowercase
        )
        tokenized.append(doc.with_tokens(tokens))
        doc_lengths[doc.doc_id] = len(tokens)
        doc_unique[doc.doc_id] = len(term_map)
        for term in sorted(term_map):
            info = term_map[term]
            inverted.setdefault(term, []).append(
                Posting(
                    doc_id=doc.doc_id,
                    term_frequency=info["tf"],
                    positions=info["positions"],
                )
            )
    index: dict[str, PostingsList] = {}
    for term in sorted(inverted):
        index[term] = PostingsList(
            term=term,
            postings=sorted(inverted[term], key=lambda p: p.doc_id),
        )
    return index, tokenized, doc_lengths, doc_unique


def compute_doc_stats(doc_lengths: Mapping[str, int],
                      doc_unique: Mapping[str, int]) -> list[DocStats]:
    """按 doc_id 升序产出文档统计表。"""
    stats: list[DocStats] = []
    for doc_id in sorted(doc_lengths):
        length = int(doc_lengths[doc_id])
        stats.append(DocStats(
            doc_id=doc_id,
            indexed_length=length,
            unique_terms=int(doc_unique.get(doc_id, 0)),
            position_total=length,
        ))
    return stats


def average_doc_length(stats: Sequence[DocStats]) -> float:
    """平均文档长度 avgdl（按索引词元数）。空集返回 0。"""
    if not stats:
        return 0.0
    return sum(s.indexed_length for s in stats) / len(stats)


def index_statistics(index: Mapping[str, PostingsList],
                     stats: Sequence[DocStats]) -> dict[str, Any]:
    """索引统计与守恒校验。

    真实守恒关系：
      * ``position_sum == tf_sum == total_indexed_length``；
      * ``postings_total == sum(unique_terms)``（每篇文档贡献其唯一词项数）；
      * 每条 posting 满足 ``tf == len(positions)``；
      * 每个词项满足 ``cf == sum(len(positions))`` 且 ``df == len(postings)``。
    """
    term_count = len(index)
    doc_count = len(stats)
    postings_total = sum(pl.document_frequency for pl in index.values())
    tf_sum = sum(pl.collection_frequency for pl in index.values())
    position_sum = sum(
        len(p.positions) for pl in index.values() for p in pl.postings
    )
    total_indexed_length = sum(s.indexed_length for s in stats)
    unique_sum = sum(s.unique_terms for s in stats)
    avgdl = average_doc_length(stats)

    per_posting_ok = all(
        p.term_frequency == len(p.positions)
        for pl in index.values() for p in pl.postings
    )
    per_term_ok = all(
        pl.collection_frequency == sum(len(p.positions) for p in pl.postings)
        and pl.document_frequency == len(pl.postings)
        for pl in index.values()
    )
    conservation_ok = bool(
        position_sum == tf_sum == total_indexed_length
        and postings_total == unique_sum
        and per_posting_ok
        and per_term_ok
    )
    return {
        "document_count": doc_count,
        "term_count": term_count,
        "postings_total": postings_total,
        "collection_frequency_sum": tf_sum,
        "position_sum": position_sum,
        "total_indexed_length": total_indexed_length,
        "unique_terms_sum": unique_sum,
        "average_document_length": round(avgdl, 6),
        "per_posting_tf_equals_positions": per_posting_ok,
        "per_term_conservation": per_term_ok,
        "conservation_ok": conservation_ok,
    }


def build_lexicon(index: Mapping[str, PostingsList],
                  idf_map: Mapping[str, float]) -> list[dict[str, Any]]:
    """词项表：按词项字典序，含 df / cf / idf。"""
    records: list[dict[str, Any]] = []
    for term in sorted(index):
        pl = index[term]
        records.append({
            "term": term,
            "document_frequency": pl.document_frequency,
            "collection_frequency": pl.collection_frequency,
            "idf": round(float(idf_map.get(term, 0.0)), 6),
        })
    return records


def reconstruct_index(terms_payload: Sequence[Mapping[str, Any]]) -> dict[str, PostingsList]:
    """从 postings.json 的 terms 数组重建索引对象（供基于产物的复算使用）。"""
    rebuilt: dict[str, PostingsList] = {}
    for item in terms_payload:
        pl = PostingsList.from_dict(item)
        rebuilt[pl.term] = pl
    return rebuilt


# ---------------------------------------------------------------------------
# 5. 平滑 IDF 与 Okapi BM25 数值内核
# ---------------------------------------------------------------------------


def compute_idf(df: int, total_docs: int, smoothing: str) -> float:
    """计算词项 IDF，支持 4 种平滑口径。

    * lucene    : ln(1 + (N - df + 0.5)/(df + 0.5))  —— 恒为正，默认值；
    * classic   : ln((N - df + 0.5)/(df + 0.5))      —— 可能为负；
    * robertson : ln((N + 1)/(df + 0.5))；
    * none      : ln(N / df)                          —— 经典无平滑。
    """
    if smoothing not in IDF_SMOOTHINGS:
        raise IndexBuildError(f"未知 IDF 平滑口径：{smoothing!r}")
    if total_docs <= 0:
        raise IndexBuildError("文档总数必须为正")
    df_eff = float(df)
    n_eff = float(total_docs)
    if smoothing == "lucene":
        return math.log(1.0 + (n_eff - df_eff + 0.5) / (df_eff + 0.5))
    if smoothing == "classic":
        return math.log((n_eff - df_eff + 0.5) / (df_eff + 0.5))
    if smoothing == "robertson":
        return math.log((n_eff + 1.0) / (df_eff + 0.5))
    if df_eff <= 0:
        return 0.0
    return math.log(n_eff / df_eff)


def idf_table(index: Mapping[str, PostingsList], total_docs: int,
              smoothing: str) -> dict[str, float]:
    """为词表中每个词项计算 IDF。"""
    return {
        term: compute_idf(pl.document_frequency, total_docs, smoothing)
        for term, pl in index.items()
    }


def bm25_term_component(tf: int, doc_len: int, avgdl: float, df: int,
                        total_docs: int, k1: float, b: float,
                        smoothing: str) -> float:
    """单个查询词项对单篇文档的 BM25 分量。

    ``idf * tf*(k1+1) / (tf + k1*(1 - b + b*|D|/avgdl))``
    其中 ``avgdl`` 为平均文档长度；``df`` 用于计算平滑 IDF。
    """
    if tf <= 0:
        return 0.0
    idf = compute_idf(df, total_docs, smoothing)
    if avgdl > 0.0:
        length_norm = 1.0 - b + b * (float(doc_len) / avgdl)
    else:
        length_norm = 1.0
    denominator = float(tf) + k1 * length_norm
    if denominator <= 0.0:
        return 0.0
    return idf * (float(tf) * (k1 + 1.0)) / denominator


def bm25_score(terms: Sequence[str], doc_id: str,
               index: Mapping[str, PostingsList], doc_len: int, avgdl: float,
               total_docs: int, k1: float, b: float,
               smoothing: str) -> float:
    """Okapi BM25：把各正向查询词项的分量累加。

    只对出现在该文档 postings 里的词项累加；未登录词项贡献为 0。
    """
    total = 0.0
    for term in dict.fromkeys(terms):
        pl = index.get(term)
        if pl is None:
            continue
        tf = 0
        for posting in pl.postings:
            if posting.doc_id == doc_id:
                tf = posting.term_frequency
                break
        if tf <= 0:
            continue
        total += bm25_term_component(
            tf, doc_len, avgdl, pl.document_frequency, total_docs,
            k1, b, smoothing,
        )
    return total


def score_documents(terms: Sequence[str], candidate_ids: Sequence[str],
                    index: Mapping[str, PostingsList],
                    doc_lengths: Mapping[str, int], avgdl: float,
                    total_docs: int, k1: float, b: float,
                    smoothing: str) -> dict[str, float]:
    """对候选文档集合逐一打分，返回 {doc_id: score}。"""
    scored: dict[str, float] = {}
    for doc_id in candidate_ids:
        scored[doc_id] = bm25_score(
            terms, doc_id, index, int(doc_lengths.get(doc_id, 0)), avgdl,
            total_docs, k1, b, smoothing,
        )
    return scored


# ---------------------------------------------------------------------------
# 6. 布尔 AND / OR / NOT 查询：词法 + 递归下降语法分析 + 求值
# ---------------------------------------------------------------------------


def lex_boolean_query(text: str, *, lowercase: bool = True) -> list[tuple[str, str]]:
    """把查询式切成 (kind, value) 词法单元。

    支持大写/小写 AND/OR/NOT、圆括号、引号短语，以及隐式 AND（相邻词项）。
    词项经 normalize_term 规范化，与索引词项对齐。
    """
    if not isinstance(text, str):
        raise QuerySyntaxError("查询式必须是字符串")
    raw = text.strip()
    tokens: list[tuple[str, str]] = []
    index = 0
    length = len(raw)
    while index < length:
        ch = raw[index]
        if ch.isspace():
            index += 1
            continue
        if ch == "(":
            tokens.append(("LP", "("))
            index += 1
            continue
        if ch == ")":
            tokens.append(("RP", ")"))
            index += 1
            continue
        if ch in ("\"", "'"):
            quote = ch
            index += 1
            buffer: list[str] = []
            while index < length and raw[index] != quote:
                buffer.append(raw[index])
                index += 1
            index += 1
            term = normalize_term("".join(buffer), lowercase=lowercase)
            if term:
                tokens.append(("TERM", term))
            continue
        end = index
        while end < length and not raw[end].isspace() and raw[end] not in "()":
            end += 1
        word = raw[index:end]
        index = end
        upper = word.upper()
        if upper in BOOL_OPERATORS:
            tokens.append((upper, upper))
            continue
        term = normalize_term(word, lowercase=lowercase)
        if term:
            tokens.append(("TERM", term))
    return tokens


class BooleanQueryParser:
    """布尔查询递归下降解析器。

    文法（优先级由低到高）：
        expr    := or_expr
        or_expr := and_expr (OR and_expr)*
        and_expr:= not_expr ((AND)? not_expr)*      # 支持隐式 AND
        not_expr:= NOT not_expr | primary
        primary := '(' expr ')' | TERM

    AST 节点用元组表示：
        ("TERM", term) / ("AND", l, r) / ("OR", l, r) / ("NOT", child)
    """

    def __init__(self, tokens: Sequence[tuple[str, str]]) -> None:
        self.tokens = list(tokens)
        self.pos = 0

    def peek(self) -> str:
        if self.pos >= len(self.tokens):
            return "EOF"
        return self.tokens[self.pos][0]

    def take(self) -> tuple[str, str]:
        if self.pos >= len(self.tokens):
            raise QuerySyntaxError("查询式意外结束")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self) -> tuple:
        if not self.tokens:
            raise QuerySyntaxError("空查询式")
        node = self.parse_or()
        if self.peek() != "EOF":
            raise QuerySyntaxError(f"查询式尾部有无法解析的 token：{self.peek()}")
        return node

    def parse_or(self) -> tuple:
        node = self.parse_and()
        while self.peek() == "OR":
            self.take()
            rhs = self.parse_and()
            node = ("OR", node, rhs)
        return node

    def parse_and(self) -> tuple:
        node = self.parse_not()
        while self.peek() in ("AND", "TERM", "LP", "NOT"):
            if self.peek() == "AND":
                self.take()
            rhs = self.parse_not()
            node = ("AND", node, rhs)
        return node

    def parse_not(self) -> tuple:
        if self.peek() == "NOT":
            self.take()
            child = self.parse_not()
            return ("NOT", child)
        return self.parse_primary()

    def parse_primary(self) -> tuple:
        kind = self.peek()
        if kind == "LP":
            self.take()
            node = self.parse_or()
            if self.peek() != "RP":
                raise QuerySyntaxError("缺少右括号")
            self.take()
            return node
        if kind == "TERM":
            _, value = self.take()
            return ("TERM", value)
        raise QuerySyntaxError(f"意外的 token：{kind}")


def parse_boolean_query(tokens: Sequence[tuple[str, str]]) -> tuple:
    """词法单元序列 -> AST。"""
    return BooleanQueryParser(tokens).parse()


def boolean_ast_to_dict(node: tuple) -> dict[str, Any]:
    """AST -> 可 JSON 序列化字典。"""
    kind = node[0]
    if kind == "TERM":
        return {"op": "TERM", "term": node[1]}
    if kind in ("AND", "OR"):
        return {
            "op": kind,
            "left": boolean_ast_to_dict(node[1]),
            "right": boolean_ast_to_dict(node[2]),
        }
    if kind == "NOT":
        return {"op": "NOT", "child": boolean_ast_to_dict(node[1])}
    raise QuerySyntaxError(f"未知 AST 节点：{kind}")


def boolean_ast_from_dict(payload: Mapping[str, Any]) -> tuple:
    """字典 -> AST（boolean_ast_to_dict 的逆，写进自测做往返一致）。"""
    op = payload.get("op")
    if op == "TERM":
        return ("TERM", str(payload.get("term", "")))
    if op in ("AND", "OR"):
        return (op,
                boolean_ast_from_dict(payload.get("left", {})),
                boolean_ast_from_dict(payload.get("right", {})))
    if op == "NOT":
        return ("NOT", boolean_ast_from_dict(payload.get("child", {})))
    raise QuerySyntaxError(f"未知 AST 字典 op：{op}")


def collect_query_terms(node: tuple) -> tuple[list[str], list[str]]:
    """从 AST 抽取 (正向词项, 负向词项)。

    NOT 子树翻转符号；BM25 打分只用正向词项，负向词项仅参与布尔过滤。
    """
    positive: list[str] = []
    negative: list[str] = []

    def walk(current: tuple, sign: int) -> None:
        kind = current[0]
        if kind == "TERM":
            (positive if sign > 0 else negative).append(current[1])
        elif kind in ("AND", "OR"):
            walk(current[1], sign)
            walk(current[2], sign)
        elif kind == "NOT":
            walk(current[1], -sign)
        else:
            raise QuerySyntaxError(f"未知 AST 节点：{kind}")

    walk(node, 1)
    return list(dict.fromkeys(positive)), list(dict.fromkeys(negative))


def collect_ast_ops(payload: Mapping[str, Any]) -> set[str]:
    """收集 AST 字典里出现过的所有操作符（供验收断言使用）。"""
    ops: set[str] = set()
    op = payload.get("op")
    if op is None:
        return ops
    ops.add(str(op))
    if op in ("AND", "OR"):
        ops |= collect_ast_ops(payload.get("left", {}))
        ops |= collect_ast_ops(payload.get("right", {}))
    elif op == "NOT":
        ops |= collect_ast_ops(payload.get("child", {}))
    return ops


def evaluate_boolean(node: tuple, index: Mapping[str, PostingsList],
                     all_doc_ids: Sequence[str]) -> set[str]:
    """对 AST 求值，返回匹配文档 id 集合。"""
    universe = set(all_doc_ids)

    def docs_of(term: str) -> set[str]:
        pl = index.get(term)
        if pl is None:
            return set()
        return {p.doc_id for p in pl.postings}

    def evaluate(current: tuple) -> set[str]:
        kind = current[0]
        if kind == "TERM":
            return docs_of(current[1])
        if kind == "AND":
            return evaluate(current[1]) & evaluate(current[2])
        if kind == "OR":
            return evaluate(current[1]) | evaluate(current[2])
        if kind == "NOT":
            return universe - evaluate(current[1])
        raise QuerySyntaxError(f"未知 AST 节点：{kind}")

    return evaluate(node)


# ---------------------------------------------------------------------------
# 7. 查询执行、确定性排序、覆盖度
# ---------------------------------------------------------------------------


def rank_scored(scored: Mapping[str, float]) -> list[dict[str, Any]]:
    """确定性排序：分数降序，同分按 doc_id 升序。

    排序键为 ``(-round(score, 12), doc_id)``；把分数先舍入到 12 位可消除
    纯浮点噪声造成的「假同分/假不同分」，让结果在任何一次重建下都稳定。
    """
    ordered = sorted(
        scored.items(),
        key=lambda item: (-round(float(item[1]), 12), str(item[0])),
    )
    return [
        {"doc_id": str(doc_id), "score": float(score), "rank": rank}
        for rank, (doc_id, score) in enumerate(ordered, 1)
    ]


def query_coverage(positive_terms: Sequence[str],
                   index: Mapping[str, PostingsList]) -> float:
    """查询覆盖度：正向词项中有多少出现在索引词表里。"""
    if not positive_terms:
        return 1.0
    covered = sum(1 for term in positive_terms if term in index)
    return covered / len(positive_terms)


def execute_query(query_id: str, query_text: str,
                  expected_doc_ids: Sequence[str], top_k: int,
                  *, index: Mapping[str, PostingsList],
                  doc_stats: Sequence[DocStats], idf_map: Mapping[str, float],
                  all_doc_ids: Sequence[str], total_docs: int,
                  params: BuildParams) -> QueryOutcome:
    """真实执行一条查询：词法 -> 语法 -> 布尔过滤 -> BM25 打分 -> 稳定排序。"""
    tokens = lex_boolean_query(query_text, lowercase=params.lowercase)
    ast = parse_boolean_query(tokens)
    candidates = evaluate_boolean(ast, index, all_doc_ids)
    positive_terms, negative_terms = collect_query_terms(ast)

    avgdl = average_doc_length(doc_stats)
    doc_lengths = {s.doc_id: s.indexed_length for s in doc_stats}
    scored = score_documents(
        positive_terms, sorted(candidates), index, doc_lengths, avgdl,
        total_docs, params.k1, params.b, params.idf_smoothing,
    )
    ranked = rank_scored(scored)
    coverage = query_coverage(positive_terms, index)
    top_ids = [r["doc_id"] for r in ranked[:top_k]]
    if expected_doc_ids:
        expected_hit = any(e in top_ids for e in expected_doc_ids)
    else:
        expected_hit = len(top_ids) == 0

    return QueryOutcome(
        query_id=query_id,
        query_text=query_text,
        positive_terms=positive_terms,
        negative_terms=negative_terms,
        candidate_count=len(candidates),
        ranked=ranked,
        top_k=top_k,
        coverage=coverage,
        expected_doc_ids=list(expected_doc_ids),
        expected_hit=expected_hit,
        ast_dict=boolean_ast_to_dict(ast),
    )


def verify_sampled_queries(queries: Sequence[SampledQuery],
                           *, index: Mapping[str, PostingsList],
                           doc_stats: Sequence[DocStats],
                           idf_map: Mapping[str, float],
                           all_doc_ids: Sequence[str], total_docs: int,
                           params: BuildParams) -> tuple[list[QueryOutcome], int]:
    """逐条执行抽样查询，返回 (结果列表, 命中预期文档的查询条数)。

    命中计数只对 ``expected_doc_ids`` 非空的查询累加，覆盖度探针（预期空
    命中）不计入。
    """
    outcomes: list[QueryOutcome] = []
    hit_count = 0
    for query in queries:
        outcome = execute_query(
            query.query_id, query.query_text, query.expected_doc_ids,
            query.top_k, index=index, doc_stats=doc_stats, idf_map=idf_map,
            all_doc_ids=all_doc_ids, total_docs=total_docs, params=params,
        )
        outcomes.append(outcome)
        if query.expected_doc_ids and outcome.expected_hit:
            hit_count += 1
    return outcomes, hit_count


# ---------------------------------------------------------------------------
# 8. 索引可复现性：参数/版本/SHA-256 登记 + 固定种子逐字节重建比对
# ---------------------------------------------------------------------------


def canonical_index_payload(index: Mapping[str, PostingsList],
                            doc_stats: Sequence[DocStats],
                            params: BuildParams) -> dict[str, Any]:
    """构造用于哈希的规范化索引载荷（不含时间戳、不含源码哈希，避免自引用）。

    所有列表按稳定键排序，所有数值为原生 int/float，交由 io.dumps_json
    （sort_keys + 固定缩进）序列化，保证同输入产出逐字节一致的字节串。
    """
    return {
        "index_format_version": params.index_format_version,
        "tokenizer_version": params.tokenizer_version,
        "bm25_formula_version": params.bm25_formula_version,
        "params": {
            "k1": float(params.k1),
            "b": float(params.b),
            "idf_smoothing": params.idf_smoothing,
            "remove_stopwords": bool(params.remove_stopwords),
            "lowercase": bool(params.lowercase),
            "seed": int(params.seed),
        },
        "doc_stats": [s.to_dict() for s in doc_stats],
        "postings": [index[term].to_dict() for term in sorted(index)],
    }


def canonical_index_bytes(payload: Mapping[str, Any]) -> bytes:
    """规范化载荷 -> 确定性字节串。"""
    return io.dumps_json(payload, pretty=False).encode(io.ENCODING)


def sha256_hex(payload: bytes) -> str:
    """封装 SHA-256，返回 64 位小写十六进制。"""
    return io.sha256_bytes(payload)


def source_sha256() -> str:
    """本实现文件源码的 SHA-256（字节级，随代码版本变化）。"""
    return io.sha256_file(_Path(__file__).resolve())


def corpus_sha256(documents: Sequence[Document]) -> str:
    """规范化文档集 (id, text) 列表的 SHA-256。"""
    payload = [{"doc_id": d.doc_id, "text": d.text} for d in documents]
    return io.sha256_obj(payload)


def rebuild_and_compare(documents: Sequence[Document],
                        params: BuildParams,
                        index: Mapping[str, PostingsList],
                        doc_stats: Sequence[DocStats]) -> dict[str, Any]:
    """固定种子下两次独立重建索引并做逐字节一致性比对。

    * 重建 A：与原始完全相同的输入顺序；
    * 重建 B：用 ``random.Random(seed)`` 打乱文档顺序后再构建。
    由于索引按词项/doc_id 排序，两者应与原始索引的规范化字节完全一致。
    """
    payload_a = canonical_index_payload(index, doc_stats, params)
    bytes_a = canonical_index_bytes(payload_a)
    hash_a = sha256_hex(bytes_a)

    index_b, _, lengths_b, unique_b = build_inverted_index(
        documents,
        remove_stopwords=params.remove_stopwords,
        lowercase=params.lowercase,
    )
    stats_b = compute_doc_stats(lengths_b, unique_b)
    bytes_b = canonical_index_bytes(
        canonical_index_payload(index_b, stats_b, params)
    )
    hash_b = sha256_hex(bytes_b)

    rng = random.Random(int(params.seed))
    shuffled = list(documents)
    rng.shuffle(shuffled)
    index_c, _, lengths_c, unique_c = build_inverted_index(
        shuffled,
        remove_stopwords=params.remove_stopwords,
        lowercase=params.lowercase,
    )
    stats_c = compute_doc_stats(lengths_c, unique_c)
    bytes_c = canonical_index_bytes(
        canonical_index_payload(index_c, stats_c, params)
    )
    hash_c = sha256_hex(bytes_c)

    return {
        "seed": int(params.seed),
        "canonical_index_sha256": hash_a,
        "rebuild_same_order_sha256": hash_b,
        "rebuild_shuffled_order_sha256": hash_c,
        "canonical_byte_length": len(bytes_a),
        "same_order_identical": bytes_a == bytes_b,
        "shuffled_order_identical": bytes_a == bytes_c,
        "all_identical": bytes_a == bytes_b == bytes_c,
        "shuffled_document_order": [d.doc_id for d in shuffled],
    }


def build_repro_record(params: BuildParams, compare: Mapping[str, Any],
                       src_sha: str, corp_sha: str) -> dict[str, Any]:
    """汇总「参数 + 版本 + 源码/语料 SHA-256」登记与复现比对结果。"""
    record = {
        "index_format_version": params.index_format_version,
        "tokenizer_version": params.tokenizer_version,
        "bm25_formula_version": params.bm25_formula_version,
        "build_params": params.to_dict(),
        "source_sha256": src_sha,
        "corpus_sha256": corp_sha,
        "statement": "可复现性仅证明同参数/同版本/同语料/固定种子下索引规范化字节一致，"
                     "与数据真实性或结论有效性无关",
    }
    record.update(dict(compare))
    return record


# ---------------------------------------------------------------------------
# 9. 输入装载（缺输入交给框架抛 EvidenceError，绝不兜底造数）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """从 ctx.config_value 读取可被覆盖的方法学参数默认值。"""
    return {
        "k1": float(ctx.config_value("bm25_k1", DEFAULT_K1)),
        "b": float(ctx.config_value("bm25_b", DEFAULT_B)),
        "idf_smoothing": str(ctx.config_value("idf_smoothing", DEFAULT_IDF_SMOOTHING)),
        "remove_stopwords": bool(ctx.config_value("index_remove_stopwords",
                                                  DEFAULT_REMOVE_STOPWORDS)),
        "lowercase": bool(ctx.config_value("index_lowercase", DEFAULT_LOWERCASE)),
        "seed": int(ctx.config_value("seed", DEFAULT_SEED)),
        "top_k_default": int(ctx.config_value("index_top_k", DEFAULT_TOP_K)),
    }


def validate_params(params: BuildParams) -> None:
    """校验构建参数合法性（不合规属输入问题，抛领域异常）。"""
    if not (BM25_K1_MIN <= params.k1 <= BM25_K1_MAX):
        raise CorpusSchemaError(f"k1 超出 [{BM25_K1_MIN}, {BM25_K1_MAX}]")
    if not (BM25_B_MIN <= params.b <= BM25_B_MAX):
        raise CorpusSchemaError(f"b 超出 [{BM25_B_MIN}, {BM25_B_MAX}]")
    if params.idf_smoothing not in IDF_SMOOTHINGS:
        raise CorpusSchemaError(f"idf_smoothing 非法：{params.idf_smoothing!r}")
    if not (BM25_TOP_K_MIN <= params.top_k_default <= BM25_TOP_K_MAX):
        raise CorpusSchemaError("top_k_default 超出合法范围")


def parse_documents(raw: Any) -> list[Document]:
    """解析并校验 corpus 数组。"""
    if not isinstance(raw, list) or not raw:
        raise CorpusSchemaError("043_input.corpus 必须是非空数组")
    documents: list[Document] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise CorpusSchemaError(f"corpus[{index}] 不是对象")
        doc_id = str(item.get("id", "")).strip()
        text = str(item.get("text", ""))
        if not doc_id:
            raise CorpusSchemaError(f"corpus[{index}] 缺 id")
        if not text.strip():
            raise CorpusSchemaError(f"corpus[{index}] 缺 text")
        documents.append(Document(doc_id=doc_id, text=text))
    return documents


def parse_sampled_queries(raw: Any, default_top_k: int) -> list[SampledQuery]:
    """解析并校验 sampled_queries 数组。"""
    if not isinstance(raw, list) or not raw:
        raise CorpusSchemaError("043_input.sampled_queries 必须是非空数组")
    queries: list[SampledQuery] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise CorpusSchemaError(f"sampled_queries[{index}] 不是对象")
        query_text = str(item.get("query", "")).strip()
        if not query_text:
            raise CorpusSchemaError(f"sampled_queries[{index}] 缺 query")
        expected = item.get("expected_doc_ids", [])
        if not isinstance(expected, list):
            raise CorpusSchemaError(
                f"sampled_queries[{index}].expected_doc_ids 必须是数组")
        top_k = int(item.get("top_k", default_top_k))
        if not (BM25_TOP_K_MIN <= top_k <= BM25_TOP_K_MAX):
            raise CorpusSchemaError(f"sampled_queries[{index}].top_k 非法")
        queries.append(SampledQuery(
            query_id=str(item.get("id", f"q{index + 1}")),
            query_text=query_text,
            expected_doc_ids=[str(e) for e in expected],
            top_k=top_k,
            note=str(item.get("note", "")),
        ))
    return queries


def load_input(ctx: Any) -> tuple[list[Document], BuildParams,
                                  list[SampledQuery], dict[str, Any]]:
    """装载 043_input：文档集、构建参数、抽样查询。

    配置值作为默认值，输入里的 build_params 可逐字段覆盖；缺输入时
    require_input 会抛 EvidenceError，程序不生成任何替代内容。
    """
    data = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(data, dict):
        raise CorpusSchemaError("043_input 顶层必须是对象")

    config = effective_config(ctx)
    raw_params = data.get("build_params", {})
    if raw_params is None:
        raw_params = {}
    if not isinstance(raw_params, dict):
        raise CorpusSchemaError("043_input.build_params 必须是对象")
    merged: dict[str, Any] = dict(config)
    merged.update(raw_params)
    params = BuildParams.from_dict(merged)
    validate_params(params)

    documents = parse_documents(data.get("corpus"))
    queries = parse_sampled_queries(data.get("sampled_queries"),
                                    params.top_k_default)
    return documents, params, queries, config


# ---------------------------------------------------------------------------
# 10. 产物渲染（多格式 JSON / JSONL / CSV / Markdown，只渲染真实字段）
# ---------------------------------------------------------------------------


def render_postings_payload(index: Mapping[str, PostingsList],
                            params: BuildParams,
                            doc_stats: Sequence[DocStats]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "index_format_version": params.index_format_version,
        "tokenizer_version": params.tokenizer_version,
        "bm25_formula_version": params.bm25_formula_version,
        "document_count": len(doc_stats),
        "term_count": len(index),
        "terms": [index[term].to_dict() for term in sorted(index)],
    }


def render_doc_stats_rows(doc_stats: Sequence[DocStats],
                          avgdl: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for stat in doc_stats:
        ratio = stat.indexed_length / avgdl if avgdl > 0 else 0.0
        rows.append({
            "doc_id": stat.doc_id,
            "indexed_length": stat.indexed_length,
            "unique_terms": stat.unique_terms,
            "position_total": stat.position_total,
            "length_ratio_to_avgdl": round(ratio, 6),
        })
    return rows


def render_lexicon_records(index: Mapping[str, PostingsList],
                           idf_map: Mapping[str, float]) -> list[dict[str, Any]]:
    return build_lexicon(index, idf_map)


def render_build_params_payload(params: BuildParams,
                                src_sha: str, corp_sha: str) -> dict[str, Any]:
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "registration_kind": "parameters_plus_versions_plus_sha256",
        "versions": {
            "tokenizer_version": params.tokenizer_version,
            "bm25_formula_version": params.bm25_formula_version,
            "index_format_version": params.index_format_version,
        },
        "parameters": params.to_dict(),
        "source_sha256": src_sha,
        "corpus_sha256": corp_sha,
    }
    return payload


def render_repro_payload(repro: Mapping[str, Any]) -> dict[str, Any]:
    return dict(repro)


def render_query_log(outcomes: Sequence[QueryOutcome]) -> list[dict[str, Any]]:
    return [outcome.to_dict() for outcome in outcomes]


def render_verification_payload(hit_count: int, total_queries: int,
                                outcomes: Sequence[QueryOutcome],
                                params: BuildParams) -> dict[str, Any]:
    """步骤级核验记录：逐条查询命中/覆盖/排序的真实汇总。"""
    per_query = []
    for outcome in outcomes:
        per_query.append({
            "query_id": outcome.query_id,
            "query_text": outcome.query_text,
            "candidate_count": outcome.candidate_count,
            "top_doc_ids": outcome.top_doc_ids,
            "coverage": round(outcome.coverage, 6),
            "expected_hit": outcome.expected_hit,
            "ops": sorted(collect_ast_ops(outcome.ast_dict)),
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "sampled_query_count": total_queries,
        "queries_hitting_expected": hit_count,
        "at_least_one_expected_hit": hit_count >= 1,
        "idf_smoothing": params.idf_smoothing,
        "per_query": per_query,
        "statement": "抽样查询由布尔解析 + BM25 打分真实执行；命中判定基于 top-k 文档 id",
    }


def render_readme(payload: Mapping[str, Any], params: BuildParams,
                  statistics: Mapping[str, Any],
                  repro: Mapping[str, Any],
                  outcomes: Sequence[QueryOutcome],
                  checks: Sequence[Check]) -> str:
    """目录内 README.md：人类可读的构建说明与结果表（不下达研究判定）。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = []
    lines.append("# 043 倒排索引与 BM25 检索 · 构建记录")
    lines.append("")
    lines.append(f"- 步骤：{spec.number}/100 · {spec.slug}")
    lines.append(f"- 职责：{spec.duty}")
    lines.append(f"- 验收标准：{spec.acceptance}")
    lines.append(f"- 主产物目录：outputs/{ARTIFACT_DIR}/（目录型产物）")
    lines.append(f"- 分词器版本：{params.tokenizer_version}")
    lines.append(f"- BM25 公式版本：{params.bm25_formula_version}")
    lines.append(f"- 索引格式版本：{params.index_format_version}")
    lines.append(f"- 数据来源：{payload.get('data_origin', '')}")
    lines.append("")
    lines.append("## 1. 构建参数与版本登记")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "值"],
        [
            ["k1", params.k1],
            ["b", params.b],
            ["idf_smoothing", params.idf_smoothing],
            ["remove_stopwords", params.remove_stopwords],
            ["lowercase", params.lowercase],
            ["seed", params.seed],
            ["tokenizer_version", params.tokenizer_version],
            ["bm25_formula_version", params.bm25_formula_version],
            ["source_sha256", params.source_sha256],
            ["corpus_sha256", params.corpus_sha256],
        ],
    ))
    lines.append("## 2. 索引统计与守恒")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [
            ["document_count", statistics.get("document_count")],
            ["term_count", statistics.get("term_count")],
            ["postings_total", statistics.get("postings_total")],
            ["collection_frequency_sum", statistics.get("collection_frequency_sum")],
            ["position_sum", statistics.get("position_sum")],
            ["total_indexed_length", statistics.get("total_indexed_length")],
            ["average_document_length", statistics.get("average_document_length")],
            ["conservation_ok", statistics.get("conservation_ok")],
        ],
    ))
    lines.append("## 3. 可复现性（固定种子逐字节重建比对）")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [
            ["seed", repro.get("seed")],
            ["canonical_index_sha256", repro.get("canonical_index_sha256")],
            ["rebuild_same_order_sha256", repro.get("rebuild_same_order_sha256")],
            ["rebuild_shuffled_order_sha256", repro.get("rebuild_shuffled_order_sha256")],
            ["canonical_byte_length", repro.get("canonical_byte_length")],
            ["same_order_identical", repro.get("same_order_identical")],
            ["shuffled_order_identical", repro.get("shuffled_order_identical")],
            ["all_identical", repro.get("all_identical")],
        ],
    ))
    lines.append("## 4. 抽样查询验证（top-k 文档与分数）")
    lines.append("")
    query_rows = []
    for outcome in outcomes:
        top = ", ".join(
            f"{r['doc_id']}({round(float(r['score']), 4)})"
            for r in outcome.ranked[: outcome.top_k]
        ) or "（无命中）"
        query_rows.append([
            outcome.query_id,
            outcome.query_text,
            outcome.candidate_count,
            round(outcome.coverage, 3),
            outcome.expected_hit,
            top,
        ])
    lines.append(io.markdown_table(
        ["查询", "查询式", "候选数", "覆盖度", "命中预期", "top-k（文档(分数)）"],
        query_rows,
    ))
    lines.append("## 5. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail] for c in checks],
    ))
    lines.append("")
    lines.append("> 自检（selftest）模式的材料标注为 SYNTHETIC，产物不是科研证据；"
                 "真实模式要求 inputs/ 中由研究者录入的材料。")
    lines.append("")
    return "\n".join(lines)


def build_index_manifest(store: Any,
                         filenames: Sequence[str]) -> dict[str, Any]:
    """为目录型产物生成 _index.json：逐文件登记 SHA-256 与字节数。"""
    records: list[dict[str, Any]] = []
    for name in filenames:
        path = store.resolve(name)
        if path.is_file():
            records.append({
                "file": name,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
    return {
        "generated_at": io.utc_now_iso(),
        "artifact_dir": ARTIFACT_DIR,
        "index_format_version": INDEX_FORMAT_VERSION,
        "file_count": len(records),
        "files": records,
    }


# ---------------------------------------------------------------------------
# 11. 确定性自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；数值型允许绝对容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件/网络的确定性自测，覆盖本模块全部关键函数。

    含已知参考值：IDF 闭式值、BM25 分量公式结果、avgdl 分数、dataclass
    往返一致、逐字节复现一致、布尔语法与求值、排序确定性、统计守恒。
    """
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_is_dir", spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("artifact_rel", spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("self_test_notice", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))

    # --- 文本规范化 / 分词 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n  c "), "a b c"))
    cases.append(_case("fold_unicode_accent",
                       fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_term_basic",
                       normalize_term("Hello,"), "hello"))
    cases.append(_case("normalize_term_punct",
                       normalize_term("BM25!"), "bm25"))
    cases.append(_case("normalize_term_keeps_cjk",
                       normalize_term("倒排"), "倒排"))
    cases.append(_case("is_cjk_char_true", is_cjk_char("索"), True))
    cases.append(_case("is_cjk_char_false", is_cjk_char("a"), False))
    cases.append(_case("is_stopword_the", is_stopword("the"), True))
    cases.append(_case("is_stopword_index", is_stopword("index"), False))

    tokens_en = tokenize_with_positions(
        "Inverted index maps each term to a postings list",
        remove_stopwords=True, lowercase=True,
    )
    cases.append(_case("tokenize_no_stopwords", "the" in tokens_en, False))
    cases.append(_case("tokenize_inverted", "inverted" in tokens_en, True))
    en_positions = token_positions(tokens_en)
    cases.append(_case("tokenize_positions_total",
                       sum(len(v) for v in en_positions.values()),
                       len(tokens_en)))
    cases.append(_case("tokenize_cjk_char_split",
                       tokenize_with_positions("倒排索引", remove_stopwords=False),
                       ["倒", "排", "索", "引"]))

    # --- 单文档 postings ---
    toy_docs = [
        Document(doc_id="d_a", text="the quick brown fox"),
        Document(doc_id="d_b", text="the quick blue fox"),
        Document(doc_id="d_c", text="the lazy dog"),
    ]
    _, tmap_a = build_document_postings(toy_docs[0].text)
    cases.append(_case("doc_postings_quick_tf", tmap_a["quick"]["tf"], 1))
    cases.append(_case("doc_postings_positions_sorted",
                       tmap_a["fox"]["positions"] == sorted(tmap_a["fox"]["positions"]),
                       True))
    repeated_tokens, repeated_map = build_document_postings(
        "quick quick fox", remove_stopwords=False, lowercase=True)
    cases.append(_case("doc_postings_repeated_tf", repeated_map["quick"]["tf"], 2))
    cases.append(_case("doc_postings_repeated_positions",
                       repeated_map["quick"]["positions"], [0, 1]))
    repeated_positions = token_positions(repeated_tokens)
    cases.append(_case("token_positions_tf_equals_count",
                       all(len(v) == repeated_map[k]["tf"]
                           for k, v in repeated_positions.items()), True))

    # --- 倒排索引 ---
    toy_index, _, toy_lengths, toy_unique = build_inverted_index(toy_docs)
    cases.append(_case("inverted_df_quick", toy_index["quick"].document_frequency, 2))
    cases.append(_case("inverted_cf_quick", toy_index["quick"].collection_frequency, 2))
    cases.append(_case("inverted_postings_sorted",
                       [p.doc_id for p in toy_index["quick"].postings],
                       ["d_a", "d_b"]))
    cases.append(_case("inverted_terms_sorted",
                       list(toy_index.keys()), sorted(toy_index.keys())))
    cases.append(_case("doc_lengths", [toy_lengths[k] for k in sorted(toy_lengths)],
                       [3, 3, 2]))
    toy_stats = compute_doc_stats(toy_lengths, toy_unique)
    cases.append(_case("avgdl_fraction", average_doc_length(toy_stats), 8 / 3,
                       tolerance=1e-12))
    cases.append(_case("doc_stats_sorted",
                       [s.doc_id for s in toy_stats], ["d_a", "d_b", "d_c"]))

    # --- 统计守恒 ---
    toy_stat_result = index_statistics(toy_index, toy_stats)
    cases.append(_case("statistics_conservation_ok",
                       toy_stat_result["conservation_ok"], True))
    cases.append(_case("statistics_tf_equals_positions",
                       toy_stat_result["collection_frequency_sum"]
                       == toy_stat_result["position_sum"], True))
    cases.append(_case("statistics_postings_equals_unique",
                       toy_stat_result["postings_total"]
                       == toy_stat_result["unique_terms_sum"], True))

    # --- IDF 已知闭式值 ---
    idf_lucene_2 = compute_idf(2, 3, "lucene")
    cases.append(_case("idf_lucene_df2", idf_lucene_2, math.log(1.6),
                       tolerance=1e-12))
    idf_lucene_1 = compute_idf(1, 3, "lucene")
    cases.append(_case("idf_lucene_df1", idf_lucene_1,
                       math.log(1.0 + 2.5 / 1.5), tolerance=1e-12))
    cases.append(_case("idf_none_df1", compute_idf(1, 4, "none"), math.log(4),
                       tolerance=1e-12))
    cases.append(_case("idf_robertson", compute_idf(1, 3, "robertson"),
                       math.log(4.0 / 1.5), tolerance=1e-12))
    idf_bad_ok = False
    try:
        compute_idf(1, 3, "unknown_smoothing")
    except IndexBuildError:
        idf_bad_ok = True
    cases.append(_case("idf_unknown_raises", idf_bad_ok, True))
    idf_map = idf_table(toy_index, 3, "lucene")
    cases.append(_case("idf_table_all_positive",
                       all(v > 0 for v in idf_map.values()), True))

    # --- BM25 分量与打分（已知公式结果 + 独立参考实现交叉验证） ---
    def _ref_term(tf: int, doc_len: int, avgdl: float, df: int,
                  total_docs: int, k1: float, b: float) -> float:
        ref_idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))
        norm = 1.0 - b + b * (doc_len / avgdl)
        return ref_idf * (tf * (k1 + 1.0)) / (tf + k1 * norm)

    component = bm25_term_component(1, 3, 8 / 3, 2, 3, 1.5, 0.75, "lucene")
    cases.append(_case("bm25_component_formula", component,
                       2.5 / (1 + 1.5 * (0.25 + 0.75 * 3 / (8 / 3))) * math.log(1.6),
                       tolerance=1e-12))
    cases.append(_case("bm25_component_matches_ref", component,
                       _ref_term(1, 3, 8 / 3, 2, 3, 1.5, 0.75), tolerance=1e-12))

    score_a = bm25_score(["quick"], "d_a", toy_index, 3, 8 / 3, 3,
                         1.5, 0.75, "lucene")
    cases.append(_case("bm25_score_single_term", score_a,
                       _ref_term(1, 3, 8 / 3, 2, 3, 1.5, 0.75), tolerance=1e-12))
    cases.append(_case("bm25_score_absent_term",
                       bm25_score(["zebra"], "d_a", toy_index, 3, 8 / 3, 3,
                                  1.5, 0.75, "lucene"), 0.0))
    score_multi = bm25_score(["quick", "fox"], "d_a", toy_index, 3, 8 / 3, 3,
                             1.5, 0.75, "lucene")
    expected_multi = (
        _ref_term(1, 3, 8 / 3, 2, 3, 1.5, 0.75)
        + _ref_term(1, 3, 8 / 3, 2, 3, 1.5, 0.75)
    )
    cases.append(_case("bm25_score_two_terms", score_multi, expected_multi,
                       tolerance=1e-12))

    # --- 词法 / 语法 / AST 往返 ---
    lex_and = lex_boolean_query("inverted AND index")
    cases.append(_case("lex_and_kinds", [t[0] for t in lex_and],
                       ["TERM", "AND", "TERM"]))
    cases.append(_case("lex_case_insensitive",
                       [t[0] for t in lex_boolean_query("a or b not c")],
                       ["TERM", "OR", "TERM", "NOT", "TERM"]))
    cases.append(_case("lex_parens",
                       [t[0] for t in lex_boolean_query("(a OR b)")],
                       ["LP", "TERM", "OR", "TERM", "RP"]))
    cases.append(_case("lex_quoted_phrase",
                       lex_boolean_query('"full text"'), [("TERM", "fulltext")]))
    cases.append(_case("lex_normalizes_term",
                       lex_boolean_query("BM25,"), [("TERM", "bm25")]))

    ast_term = parse_boolean_query(lex_boolean_query("fox"))
    cases.append(_case("ast_single_term", ast_term, ("TERM", "fox")))
    ast_and = parse_boolean_query(lex_boolean_query("a AND b"))
    cases.append(_case("ast_and", ast_and[0], "AND"))
    ast_prec = parse_boolean_query(lex_boolean_query("a OR b AND c"))
    cases.append(_case("ast_precedence_or_root", ast_prec[0], "OR"))
    cases.append(_case("ast_precedence_and_child", ast_prec[2][0], "AND"))
    ast_not = parse_boolean_query(lex_boolean_query("index AND NOT boolean"))
    cases.append(_case("ast_not_child", ast_not[2][0], "NOT"))
    ast_paren = parse_boolean_query(lex_boolean_query("(a OR b) AND c"))
    cases.append(_case("ast_paren_root", ast_paren[0], "AND"))
    ast_roundtrip = boolean_ast_from_dict(boolean_ast_to_dict(ast_paren))
    cases.append(_case("ast_dict_roundtrip", ast_roundtrip, ast_paren))
    paren_bad_ok = False
    try:
        parse_boolean_query(lex_boolean_query("(a OR b"))
    except QuerySyntaxError:
        paren_bad_ok = True
    cases.append(_case("parse_unmatched_paren_raises", paren_bad_ok, True))

    # --- 词项收集与布尔求值 ---
    pos, neg = collect_query_terms(ast_not)
    cases.append(_case("collect_positive", pos, ["index"]))
    cases.append(_case("collect_negative", neg, ["boolean"]))
    all_ids = ["d_a", "d_b", "d_c"]
    eval_and = evaluate_boolean(
        parse_boolean_query(lex_boolean_query("quick AND fox")), toy_index, all_ids)
    cases.append(_case("eval_and", sorted(eval_and), ["d_a", "d_b"]))
    eval_or = evaluate_boolean(
        parse_boolean_query(lex_boolean_query("brown OR lazy")), toy_index, all_ids)
    cases.append(_case("eval_or", sorted(eval_or), ["d_a", "d_c"]))
    eval_not = evaluate_boolean(
        parse_boolean_query(lex_boolean_query("fox AND NOT brown")),
        toy_index, all_ids)
    cases.append(_case("eval_not", sorted(eval_not), ["d_b"]))

    # --- 排序确定性 ---
    tied = {"d_b": 1.0, "d_a": 1.0, "d_c": 1.0}
    cases.append(_case("rank_tie_break_by_id",
                       [r["doc_id"] for r in rank_scored(tied)],
                       ["d_a", "d_b", "d_c"]))
    varied = {"d_a": 1.0, "d_b": 3.0, "d_c": 2.0}
    cases.append(_case("rank_score_desc",
                       [r["doc_id"] for r in rank_scored(varied)],
                       ["d_b", "d_c", "d_a"]))
    cases.append(_case("rank_rank_numbers",
                       [r["rank"] for r in rank_scored(varied)], [1, 2, 3]))

    # --- 覆盖度 ---
    cases.append(_case("coverage_all_present",
                       query_coverage(["quick", "fox"], toy_index), 1.0))
    cases.append(_case("coverage_none_present",
                       query_coverage(["zebra"], toy_index), 0.0))
    cases.append(_case("coverage_empty_terms", query_coverage([], toy_index), 1.0))

    # --- 完整查询执行 ---
    params = BuildParams(k1=1.5, b=0.75, idf_smoothing="lucene",
                         seed=7, top_k_default=5)
    outcome = execute_query(
        "q_test", "quick AND fox", ["d_a"], 3,
        index=toy_index, doc_stats=toy_stats, idf_map=idf_map,
        all_doc_ids=all_ids, total_docs=3, params=params,
    )
    cases.append(_case("execute_candidate_count", outcome.candidate_count, 2))
    cases.append(_case("execute_expected_hit", outcome.expected_hit, True))
    cases.append(_case("execute_top_ranked_positive",
                       all(r["score"] > 0 for r in outcome.ranked), True))
    cases.append(_case("execute_coverage", outcome.coverage, 1.0))
    cases.append(_case("execute_ast_ops",
                       sorted(collect_ast_ops(outcome.ast_dict)), ["AND", "TERM"]))

    # --- 复现性：规范化字节 + 固定种子重建 ---
    payload_a = canonical_index_payload(toy_index, toy_stats, params)
    bytes_a = canonical_index_bytes(payload_a)
    payload_b = canonical_index_payload(
        build_inverted_index(toy_docs)[0], toy_stats, params)
    # 用哈希字符串比较逐字节确定性，保持用例值可被 JSON 序列化。
    cases.append(_case("canonical_bytes_deterministic",
                       sha256_hex(canonical_index_bytes(payload_b)),
                       sha256_hex(bytes_a)))
    cases.append(_case("sha256_hex_length",
                       len(sha256_hex(bytes_a)), 64))
    cases.append(_case("sha256_hex_is_hex",
                       bool(HEX64_RE.match(sha256_hex(bytes_a))), True))
    compare = rebuild_and_compare(toy_docs, params, toy_index, toy_stats)
    cases.append(_case("rebuild_same_order_identical",
                       compare["same_order_identical"], True))
    cases.append(_case("rebuild_shuffled_identical",
                       compare["shuffled_order_identical"], True))
    cases.append(_case("rebuild_all_identical",
                       compare["all_identical"], True))
    cases.append(_case("rebuild_hashes_equal",
                       compare["canonical_index_sha256"]
                       == compare["rebuild_shuffled_order_sha256"], True))
    corpus_hash_1 = corpus_sha256(toy_docs)
    corpus_hash_2 = corpus_sha256(list(reversed(toy_docs)))
    cases.append(_case("corpus_sha256_order_sensitive",
                       corpus_hash_1 != corpus_hash_2, True))
    cases.append(_case("corpus_sha256_stable",
                       corpus_sha256(toy_docs), corpus_hash_1))
    cases.append(_case("source_sha256_is_hex",
                       bool(HEX64_RE.match(source_sha256())), True))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_document",
                       Document.from_dict(toy_docs[0].to_dict()).to_dict()
                       == toy_docs[0].to_dict(), True))
    posting = Posting(doc_id="d_a", term_frequency=2, positions=[0, 3])
    cases.append(_case("roundtrip_posting",
                       Posting.from_dict(posting.to_dict()).to_dict()
                       == posting.to_dict(), True))
    plist = PostingsList(term="quick", postings=[posting])
    cases.append(_case("roundtrip_postings_list",
                       PostingsList.from_dict(plist.to_dict()).to_dict()
                       == plist.to_dict(), True))
    cases.append(_case("roundtrip_doc_stats",
                       DocStats.from_dict(toy_stats[0].to_dict()).to_dict()
                       == toy_stats[0].to_dict(), True))
    sampled = SampledQuery(query_id="q1", query_text="a AND b",
                           expected_doc_ids=["d_a"], top_k=3, note="probe")
    cases.append(_case("roundtrip_sampled_query",
                       SampledQuery.from_dict(sampled.to_dict()).to_dict()
                       == sampled.to_dict(), True))
    cases.append(_case("roundtrip_build_params",
                       BuildParams.from_dict(params.to_dict()).to_dict()
                       == params.to_dict(), True))
    cases.append(_case("roundtrip_query_outcome",
                       QueryOutcome.from_dict(outcome.to_dict()).to_dict()
                       == outcome.to_dict(), True))

    # --- 抽样查询批量验证 ---
    sampled_queries = [
        SampledQuery("q1", "quick AND fox", ["d_a"], 3),
        SampledQuery("q2", "brown OR lazy", ["d_a", "d_c"], 3),
        SampledQuery("q3", "zebra", [], 3),
    ]
    outcomes, hits = verify_sampled_queries(
        sampled_queries, index=toy_index, doc_stats=toy_stats, idf_map=idf_map,
        all_doc_ids=all_ids, total_docs=3, params=params,
    )
    cases.append(_case("sampled_outcome_count", len(outcomes), 3))
    cases.append(_case("sampled_hit_count", hits, 2))
    cases.append(_case("sampled_at_least_one_hit", hits >= 1, True))
    cases.append(_case("sampled_probe_no_candidates",
                       outcomes[2].candidate_count, 0))

    # --- 索引重建（从产物 payload 复算） ---
    reconstructed = reconstruct_index(
        render_postings_payload(toy_index, params, toy_stats)["terms"])
    cases.append(_case("reconstruct_term_count", len(reconstructed),
                       len(toy_index)))
    cases.append(_case("reconstruct_df_quick",
                       reconstructed["quick"].document_frequency, 2))

    return cases


# ---------------------------------------------------------------------------
# 12. Step043：装载 -> 真实计算 -> 写产物 -> 验收
# ---------------------------------------------------------------------------


class Step043(Step):
    """043 index_building：倒排索引 + BM25 + 可复现性 + 抽样查询验证。"""

    SPEC_NUM = 43  # 与 steps_data.py 的 num=43 对应（审计按字面量校验）
    requires_human = False
    description = ("构建倒排索引与 BM25 打分，登记构建参数/版本/SHA-256 并做固定"
                   "种子逐字节重建比对，真实执行抽样查询验证 top-k 命中")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.documents: list[Document] = []
        self.params: BuildParams | None = None
        self.queries: list[SampledQuery] = []
        self.config: dict[str, Any] = {}
        self.index: dict[str, PostingsList] = {}
        self.doc_stats: list[DocStats] = []
        self.idf_map: dict[str, float] = {}
        self.all_doc_ids: list[str] = []
        self.statistics: dict[str, Any] = {}
        self.repro: dict[str, Any] = {}
        self.outcomes: list[QueryOutcome] = []
        self.hit_count: int = 0
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_042_available: bool = False

    def _load(self) -> None:
        self.documents, self.params, self.queries, self.config = \
            load_input(self.ctx)
        assert self.params is not None
        # 可选上游 042：存在则纳入数据血缘，缺失不作失败，如实记录可用性。
        view = self.ctx.upstream(42, optional=True)
        self.upstream_042_available = bool(view is not None and view.exists)
        origin = "SYNTHETIC_SELFTEST" if self.ctx.is_selftest else "RESEARCHER_INPUT"
        self.ctx.event("index_inputs_loaded",
                       documents=len(self.documents), queries=len(self.queries),
                       upstream_042_available=self.upstream_042_available,
                       data_origin=origin)

    def _build(self) -> None:
        assert self.params is not None
        self.index, tokenized, lengths, unique = build_inverted_index(
            self.documents,
            remove_stopwords=self.params.remove_stopwords,
            lowercase=self.params.lowercase,
        )
        self.documents = tokenized
        self.doc_stats = compute_doc_stats(lengths, unique)
        self.all_doc_ids = [s.doc_id for s in self.doc_stats]
        total_docs = len(self.doc_stats)
        self.idf_map = idf_table(self.index, total_docs,
                                 self.params.idf_smoothing)
        self.statistics = index_statistics(self.index, self.doc_stats)

        src_sha = source_sha256()
        corp_sha = corpus_sha256(self.documents)
        self.params.source_sha256 = src_sha
        self.params.corpus_sha256 = corp_sha
        compare = rebuild_and_compare(
            self.documents, self.params, self.index, self.doc_stats)
        self.repro = build_repro_record(self.params, compare, src_sha, corp_sha)
        if not compare["all_identical"]:
            raise ReproducibilityError("固定种子下索引重建逐字节不一致")

    def _run_queries(self) -> None:
        assert self.params is not None
        self.outcomes, self.hit_count = verify_sampled_queries(
            self.queries, index=self.index, doc_stats=self.doc_stats,
            idf_map=self.idf_map, all_doc_ids=self.all_doc_ids,
            total_docs=len(self.doc_stats), params=self.params,
        )
        self.ctx.event("sampled_queries_executed",
                       count=len(self.outcomes), hits=self.hit_count)

    def _write(self) -> list[str]:
        assert self.params is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[str] = []

        # --- 目录内多格式真实文件 ---
        postings_payload = render_postings_payload(
            self.index, self.params, self.doc_stats)
        store.write_json(ARTIFACT_POSTINGS, postings_payload)
        written.append(ARTIFACT_POSTINGS)

        avgdl = average_doc_length(self.doc_stats)
        store.write_csv(
            ARTIFACT_DOC_STATS,
            render_doc_stats_rows(self.doc_stats, avgdl),
            fieldnames=["doc_id", "indexed_length", "unique_terms",
                        "position_total", "length_ratio_to_avgdl"],
        )
        written.append(ARTIFACT_DOC_STATS)

        store.write_jsonl(
            ARTIFACT_LEXICON,
            render_lexicon_records(self.index, self.idf_map),
        )
        written.append(ARTIFACT_LEXICON)

        store.write_json(
            ARTIFACT_BUILD_PARAMS,
            render_build_params_payload(
                self.params, self.params.source_sha256,
                self.params.corpus_sha256),
        )
        written.append(ARTIFACT_BUILD_PARAMS)

        store.write_json(ARTIFACT_STATISTICS, dict(self.statistics))
        written.append(ARTIFACT_STATISTICS)

        store.write_jsonl(ARTIFACT_QUERY_LOG,
                          render_query_log(self.outcomes))
        written.append(ARTIFACT_QUERY_LOG)

        store.write_json(ARTIFACT_REPRO,
                         render_repro_payload(self.repro))
        written.append(ARTIFACT_REPRO)

        store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                self.hit_count, len(self.queries), self.outcomes, self.params),
        )
        # verification 是步骤级产物，也纳入声明清单。
        written.append(ARTIFACT_VERIFICATION)

        store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        written.append(ARTIFACT_SELFTEST)

        # 先落一次目录清单（此时 README 尚未写，build_index_manifest 会跳过
        # 不存在的文件），使随后 _checks() 能完整读取 _index.json、对真实产物
        # 逐条复算，而不是因缺文件走进降级分支。README 写完后会再生成最终清单。
        store.write_json(ARTIFACT_INDEX,
                         build_index_manifest(store, INDEX_MANIFEST_FILES))

        # README.md 两遍渲染：先基于预览断言生成，再基于最终断言覆写，
        # 使报告内展示的断言状态与实际一致。
        preview_checks = self._checks(readme_text="")
        origin = "SYNTHETIC_SELFTEST" if self.ctx.is_selftest else "RESEARCHER_INPUT"
        readme = render_readme(
            {"data_origin": origin}, self.params, self.statistics,
            self.repro, self.outcomes, preview_checks,
        )
        store.write_text(ARTIFACT_README, readme)
        written.append(ARTIFACT_README)
        final_checks = self._checks(readme_text=readme)
        readme_final = render_readme(
            {"data_origin": origin}, self.params, self.statistics,
            self.repro, self.outcomes, final_checks,
        )
        store.write_text(ARTIFACT_README, readme_final)

        # --- _index.json 最后写：逐文件登记 SHA-256 ---
        manifest = build_index_manifest(store, INDEX_MANIFEST_FILES)
        store.write_json(ARTIFACT_INDEX, manifest)
        written.append(ARTIFACT_INDEX)
        return written

    def run(self) -> StepResult:
        self._load()
        self._build()
        self._run_queries()
        written = self._write()
        assert self.params is not None
        origin = "SYNTHETIC_SELFTEST" if self.ctx.is_selftest else "RESEARCHER_INPUT"
        return self.ctx.result(
            artifacts=written,
            metrics={
                "document_count": len(self.doc_stats),
                "term_count": self.statistics.get("term_count", 0),
                "postings_total": self.statistics.get("postings_total", 0),
                "average_document_length": self.statistics.get(
                    "average_document_length", 0.0),
                "conservation_ok": self.statistics.get("conservation_ok", False),
                "idf_smoothing": self.params.idf_smoothing,
                "bm25_k1": self.params.k1,
                "bm25_b": self.params.b,
                "tokenizer_version": self.params.tokenizer_version,
                "canonical_index_sha256": self.repro.get(
                    "canonical_index_sha256", ""),
                "rebuild_all_identical": self.repro.get("all_identical", False),
                "sampled_query_count": len(self.queries),
                "queries_hitting_expected": self.hit_count,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_042_available": self.upstream_042_available,
                "data_origin": origin,
            },
            note="文档集、参数、抽样查询与预期命中均来自输入材料；程序只做"
                 "索引构建、BM25 打分、可复现性比对与抽样验证，不代写研究内容",
        )

    def _checks(self, readme_text: str | None = None) -> list[Check]:
        """把 043 的验收标准逐条转成基于产物内容/真实复算的断言。"""
        checks: list[Check] = []
        store = self.store

        # 允许在 README 尚未落盘时直接对渲染字符串做断言。
        if readme_text is None:
            try:
                readme_text = store.read_text(ARTIFACT_README)
            except (FileNotFoundError, OSError):
                readme_text = ""

        # 1. 主产物目录与 postings.json 存在。
        postings_path = store.resolve(ARTIFACT_POSTINGS)
        checks.append(Check(
            "postings_json_exists",
            postings_path.is_file(),
            f"倒排索引主文件 {ARTIFACT_POSTINGS} "
            f"{'存在' if postings_path.is_file() else '缺失'}",
            ARTIFACT_POSTINGS))

        # 2. 目录型产物含 _index.json。
        index_path = store.resolve(ARTIFACT_INDEX)
        checks.append(Check(
            "index_json_present",
            index_path.is_file(),
            "目录型产物含 _index.json", ARTIFACT_INDEX))

        # 读取产物（若不可读则给出失败断言而非恒真）。
        try:
            postings_payload = store.read_json(ARTIFACT_POSTINGS)
            index_payload = store.read_json(ARTIFACT_INDEX)
            stats_payload = store.read_json(ARTIFACT_STATISTICS)
            params_payload = store.read_json(ARTIFACT_BUILD_PARAMS)
            repro_payload = store.read_json(ARTIFACT_REPRO)
            verification_payload = store.read_json(ARTIFACT_VERIFICATION)
            doc_stats_rows = io.read_csv(store.resolve(ARTIFACT_DOC_STATS))
            lexicon_rows = io.read_jsonl(store.resolve(ARTIFACT_LEXICON))
            query_rows = io.read_jsonl(store.resolve(ARTIFACT_QUERY_LOG))
        except (FileNotFoundError, OSError, ValueError, KeyError) as exc:
            checks.append(Check("artifacts_readable", False,
                                f"产物不可读：{type(exc).__name__}", ARTIFACT_INDEX))
            return checks

        files = index_payload.get("files", [])

        # 3. _index.json 登记 >= 2 个真实文件。
        checks.append(Check(
            "index_lists_min_files",
            len(files) >= 2,
            f"_index.json 登记 {len(files)} 个文件（要求 >= 2）",
            ARTIFACT_INDEX))

        # 4. 每个登记项都带 64 位十六进制 SHA-256。
        checks.append(Check(
            "index_sha256_fields_valid",
            bool(files) and all(
                bool(HEX64_RE.match(str(f.get("sha256", "")))) for f in files),
            "每个登记文件均含合法 SHA-256", ARTIFACT_INDEX))

        # 5. 逐个重算 SHA-256 与登记值一致（字节级完整性复核）。
        sha_match = True
        for record in files:
            rel = str(record.get("file", ""))
            path = store.resolve(rel)
            if not path.is_file() or io.sha256_file(path) != record.get("sha256"):
                sha_match = False
                break
        checks.append(Check(
            "index_sha256_all_match",
            bool(files) and sha_match,
            "逐文件重算 SHA-256 与登记值一致" if sha_match
            else "存在 SHA-256 不一致的文件",
            ARTIFACT_INDEX))

        # 6. 词项数守恒：postings / statistics / lexicon 三处一致。
        term_count_postings = len(postings_payload.get("terms", []))
        term_count_stats = int(stats_payload.get("term_count", -1))
        checks.append(Check(
            "term_count_consistent",
            term_count_postings == term_count_stats == len(lexicon_rows) > 0,
            f"postings={term_count_postings} statistics={term_count_stats} "
            f"lexicon={len(lexicon_rows)}",
            ARTIFACT_STATISTICS))

        # 7. 统计守恒（真实复算）：postings_total == unique_sum，tf == positions。
        checks.append(Check(
            "statistics_conservation_ok",
            bool(stats_payload.get("conservation_ok", False)),
            f"守恒校验 {stats_payload.get('conservation_ok')}；"
            f"postings_total={stats_payload.get('postings_total')} "
            f"position_sum={stats_payload.get('position_sum')}",
            ARTIFACT_STATISTICS))

        # 8. 文档数守恒：doc_stats.csv 行数 == 输入文档数 == statistics。
        checks.append(Check(
            "document_count_consistent",
            len(doc_stats_rows) == len(self.documents)
            == int(stats_payload.get("document_count", -1)) > 0,
            f"csv={len(doc_stats_rows)} input={len(self.documents)} "
            f"statistics={stats_payload.get('document_count')}",
            ARTIFACT_DOC_STATS))

        # 9. avgdl 可从 doc_stats.csv 复算。
        recomputed_avgdl = (
            sum(int(r["indexed_length"]) for r in doc_stats_rows)
            / len(doc_stats_rows)
        ) if doc_stats_rows else 0.0
        stored_avgdl = float(stats_payload.get("average_document_length", -1.0))
        checks.append(Check(
            "avgdl_recomputable",
            abs(recomputed_avgdl - stored_avgdl) <= 1e-5,
            f"复算 avgdl={round(recomputed_avgdl, 6)} 登记={stored_avgdl}",
            ARTIFACT_STATISTICS))

        # 10. 平滑 IDF 全部为正（默认 lucene 口径）。
        checks.append(Check(
            "idf_all_positive",
            bool(lexicon_rows) and all(
                float(r.get("idf", 0.0)) > 0.0 for r in lexicon_rows),
            f"词项 {len(lexicon_rows)} 个，IDF 均为正",
            ARTIFACT_LEXICON))

        # 11. BM25 可复算：从 postings.json 重建索引，重算某查询 top 文档分数。
        bm25_recompute_ok = False
        bm25_detail = "无可复算的候选结果"
        if query_rows and doc_stats_rows:
            rebuilt_index = reconstruct_index(postings_payload.get("terms", []))
            dl_map = {str(r["doc_id"]): int(r["indexed_length"])
                      for r in doc_stats_rows}
            total_docs = len(doc_stats_rows)
            chosen = None
            for row in query_rows:
                if row.get("ranked"):
                    chosen = row
                    break
            if chosen is not None and self.params is not None:
                top = chosen["ranked"][0]
                recomputed = bm25_score(
                    chosen.get("positive_terms", []),
                    str(top.get("doc_id", "")), rebuilt_index,
                    int(dl_map.get(str(top.get("doc_id", "")), 0)),
                    recomputed_avgdl, total_docs, self.params.k1,
                    self.params.b, self.params.idf_smoothing,
                )
                delta = abs(recomputed - float(top.get("score", 0.0)))
                bm25_recompute_ok = delta <= 1e-6
                bm25_detail = (f"查询 {chosen.get('query_id')} top 文档 "
                               f"复算分数差 {delta:.2e}")
        checks.append(Check(
            "bm25_score_recomputable",
            bm25_recompute_ok, bm25_detail, ARTIFACT_QUERY_LOG))

        # 12. 可复现性：固定种子两次重建逐字节一致。
        checks.append(Check(
            "rebuild_byte_identical",
            bool(repro_payload.get("all_identical", False))
            and bool(repro_payload.get("same_order_identical", False))
            and bool(repro_payload.get("shuffled_order_identical", False)),
            f"canonical={repro_payload.get('canonical_index_sha256')} "
            f"same={repro_payload.get('same_order_identical')} "
            f"shuffled={repro_payload.get('shuffled_order_identical')}",
            ARTIFACT_REPRO))

        # 13. 构建参数 + 版本 + SHA-256 均已登记。
        params_body = params_payload.get("parameters", {})
        checks.append(Check(
            "build_params_registered",
            bool(HEX64_RE.match(str(params_body.get("source_sha256", ""))))
            and bool(HEX64_RE.match(str(params_body.get("corpus_sha256", ""))))
            and bool(params_payload.get("versions", {}).get("tokenizer_version"))
            and isinstance(params_body.get("seed"), int)
            and isinstance(params_body.get("k1"), (int, float))
            and isinstance(params_body.get("b"), (int, float)),
            "参数 + 分词器版本 + 源码/语料 SHA-256 均已登记",
            ARTIFACT_BUILD_PARAMS))

        # 14. 抽样查询：至少一条命中预期文档。
        checks.append(Check(
            "sampled_query_expected_hit",
            int(verification_payload.get("queries_hitting_expected", 0)) >= 1
            and bool(verification_payload.get("at_least_one_expected_hit", False)),
            f"命中预期文档的查询 {verification_payload.get('queries_hitting_expected')}"
            f"/{verification_payload.get('sampled_query_count')} 条",
            ARTIFACT_VERIFICATION))

        # 15. 查询逐条记录完整：日志行数 == 抽样查询数。
        checks.append(Check(
            "query_log_complete",
            len(query_rows) == len(self.queries) > 0,
            f"查询日志 {len(query_rows)} 条 / 抽样查询 {len(self.queries)} 条",
            ARTIFACT_QUERY_LOG))

        # 16. 结果排序确定性：每条 ranked 按 (-round(score,12), doc_id)。
        ranking_ok = True
        for row in query_rows:
            ranked = row.get("ranked", [])
            keys = [(-round(float(r.get("score", 0.0)), 12),
                     str(r.get("doc_id", ""))) for r in ranked]
            if keys != sorted(keys):
                ranking_ok = False
                break
        checks.append(Check(
            "ranking_deterministic",
            bool(query_rows) and ranking_ok,
            "所有查询结果按分数降序、同分按文档 id 稳定排序",
            ARTIFACT_QUERY_LOG))

        # 17. 布尔 AND / OR / NOT 三种操作符均被真实解析执行。
        ops_seen: set[str] = set()
        for row in query_rows:
            ops_seen |= collect_ast_ops(row.get("ast_dict", {}))
        checks.append(Check(
            "boolean_and_or_not_exercised",
            {"AND", "OR", "NOT"}.issubset(ops_seen),
            f"已执行操作符 {sorted(ops_seen)}", ARTIFACT_QUERY_LOG))

        # 18. 查询覆盖度字段合法（[0,1] 且逐条记录）。
        coverage_ok = bool(query_rows) and all(
            0.0 <= float(r.get("coverage", -1.0)) <= 1.0 for r in query_rows)
        checks.append(Check(
            "query_coverage_recorded",
            coverage_ok,
            f"{len(query_rows)} 条查询覆盖度均在 [0,1]",
            ARTIFACT_QUERY_LOG))

        # 19. 内嵌自测全部通过。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        # 20. README 回写原始验收标准与数据来源（可被人工复核）。
        acceptance_head = spec_of(STEP_NUM).acceptance[:10]
        origin_marker = ("SYNTHETIC_SELFTEST" if self.ctx.is_selftest
                         else "RESEARCHER_INPUT")
        checks.append(Check(
            "readme_declares_acceptance",
            bool(readme_text) and acceptance_head in readme_text
            and origin_marker in readme_text,
            "README 回写验收标准与数据来源标记", ARTIFACT_README))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step043


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 043 index_building：倒排索引 + BM25 + 可复现性 + 抽样查询验证")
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
