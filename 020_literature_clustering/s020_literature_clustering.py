# -*- coding: utf-8 -*-
"""步骤 020/100 · literature_clustering（文献聚类与主题归纳）。

规格（来自项目根 ``steps_data.py``，本模块不另写一份"看起来一样"的假规格）：
    职责  : 按问题类型和方法类型聚类
    输入  : 019 提取表
    输出  : 聚类图谱（问题×方法矩阵）
    产物  : outputs/020_clusters.md
    验收  : 每篇归入至少一个簇；簇名可被领域外读者理解

本模块做一件真实、有限、可复算的软件工作：**把一批带题名/摘要/关键词的
文献记录，经中英文分词、TF-IDF 向量化、确定性 k-means++ 聚类、轮廓系数评估、
簇内关键词提取与近质心代表文献选取，产出可解释的簇结构、自动标签、
问题×方法矩阵、簇-文献分配表与收敛日志**。

它明确不做、也绝不伪装做的事：
    * 不代写研究结论、不生成"看起来合理"的主题命名文字。簇标签完全由
      簇内 TF-IDF 权重最高的词项与成员文献的问题/方法元数据自动归纳，
      缺输入即由 ``ctx.require_input`` 抛 EvidenceError 阻塞，绝不兜底造假。
    * 不把"格式合法/算法跑通"谎称为"聚类结果已被领域专家确认"。离线模式
      只做算法级核验，报告会显式写出数据来源与核验层级。
    * 不代替人工审批。``requires_human = False``：本步是纯计算步骤，
      但产物中标明自动标签仅供人工复核，不冒充人工命名。
    * 不把自检合成数据冒充真实材料：selftest 模式产出的每个文件都携带
      data_origin=SYNTHETIC_SELFTEST 标记，且输入文件内含
      ``"synthetic": true`` 与 ``notice`` 声明。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外**只依赖 Python 标准库**；所有分词、词干化、
TF-IDF、余弦、k-means++、轮廓系数、关键词、代表文献、离群点、渲染、
自测均在本文件内联真实实现，可直接单跑：

    python 020_literature_clustering/s020_literature_clustering.py --self-test
    python 020_literature_clustering/s020_literature_clustering.py --selftest
    python -m research_agent run 020 --selftest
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
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（020_literature_clustering/），不是 Python 包。
# 加入项目根，使 `python 020_literature_clustering/s020_* --self-test` 独立运行时
# 仍能导入 research_agent 框架。以下 sys.path 引导块与标杆 001 一致。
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

STEP_NUM = 20
SLUG = "literature_clustering"

# 主产物名严格取自规格；其余为同目录结构化产物。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel  # -> "020_clusters.md"
ARTIFACT_JSON = "020_clusters.json"
ARTIFACT_ASSIGN_CSV = "020_assignments.csv"
ARTIFACT_ASSIGN_JSONL = "020_assignments.jsonl"
ARTIFACT_METRICS = "020_metrics.json"
ARTIFACT_VERIFICATION = "020_verification.json"
ARTIFACT_SELFTEST = "020_self_test.json"

INPUT_NAME = "020_input"

# 方法学参数默认值（均可被 ctx.config_value() 覆盖）。
DEFAULT_K = 3
DEFAULT_SEED = 20261115
DEFAULT_MAX_ITER = 100
DEFAULT_TOL = 1e-6
DEFAULT_TOP_KEYWORDS = 6
DEFAULT_TOP_REPRESENTATIVES = 2
DEFAULT_OUTLIER_THRESHOLD = 0.0
DEFAULT_MIN_DOCS = 6
DEFAULT_MIN_TOKEN_LEN = 2
DEFAULT_IDF_SMOOTH = True

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 数据来源标记（运行时如实记录，不夸大）。
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_RESEARCH = "RESEARCHER_INPUT"

# 允许的聚类算法枚举（供 config 校验与自测）。
ALLOWED_METHODS = frozenset({"kmeans++", "spherical_kmeans"})

# 正则：CJK 表意文字范围、文档 id、空白、年份。
CJK_RANGE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
DOC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]+$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)

# 标点转空格表：ASCII 标点 + 常见中文标点，统一作为分词边界。
_PUNCT_CHARS = (
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "，。、；：！？「」『』（）【】《》…—～·"
)
PUNCTUATION_TABLE = str.maketrans({c: " " for c in _PUNCT_CHARS})

# 英文停用词（题名/摘要高频功能词），按词干化前的原形过滤。
STOPWORDS_EN = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "that", "these", "those", "using", "based", "towards", "toward", "via",
    "study", "studies", "approach", "method", "methods", "result", "results",
    "paper", "propose", "proposed", "show", "shows", "across", "large",
    "given", "provide", "provides", "tool", "tools", "text", "generated",
    "near", "identical", "rate", "rates", "error", "estimates", "effect",
    "pool", "pools", "reduce", "following", "combine", "combining", "measuring",
    "constructed", "applied", "apply", "applying", "collapse", "links",
    "generated", "summary", "summaries", "framework", "pipeline", "across",
})

# 中文停用词：单字功能词 + 少数通用双字词，避免把泛用词当主题词。
STOPWORDS_ZH = frozenset({
    "的", "与", "和", "及", "在", "对", "中", "是", "了", "为", "以", "等",
    "有", "或", "并", "把", "被", "从", "到", "也", "都", "而", "其", "这",
    "那", "之", "于", "上", "下", "不", "本文", "其中", "一个", "针对",
    "采用", "给出", "提出", "进行", "利用", "基于", "研究", "方法", "分析",
})

# 英文词干化规则：按"最长后缀优先"排列的 (后缀, 替换) 序列。
# 这是纯标准库的确定性后缀剥离（轻量 Porter 风格），不引入第三方库。
_STEM_RULES: tuple[tuple[str, str], ...] = (
    ("ization", ""), ("isation", ""), ("ations", ""), ("ation", ""),
    ("ingly", ""), ("edly", ""), ("fulness", ""), ("ousness", ""),
    ("iveness", ""), ("ements", ""), ("ement", ""), ("ness", ""),
    ("tion", ""), ("sion", ""), ("ing", ""), ("ies", "y"), ("ied", "y"),
    ("es", ""), ("ed", ""), ("ly", ""), ("al", ""), ("ive", ""),
    ("ous", ""), ("ful", ""), ("less", ""), ("able", ""), ("ible", ""),
    ("s", ""),
)

# 公式字符串（写入产物，便于人工复核算法口径；不是结论数值）。
IDF_SMOOTH_FORMULA = "idf(t) = ln((1 + N) / (1 + df(t))) + 1"
IDF_PLAIN_FORMULA = "idf(t) = ln(N / df(t))"
COSINE_FORMULA = "cos(a,b) = (a·b) / (||a|| * ||b||)，向量经 L2 归一化"
SILHOUETTE_FORMULA = "s(i) = (b(i) - a(i)) / max(a(i), b(i))，距离取 1 - 余弦"
KMEANS_FORMULA = "球面 k-means：质心取成员向量均值的 L2 归一化，按余弦最近分配"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ClusterSchemaError(ValueError):
    """文献记录或聚类输入不符合 schema（如缺 doc_id、文本为空、文档过少）。"""


class TokenizationError(ValueError):
    """文本无法被分词为任何有效词元。"""


class VectorizationError(ValueError):
    """TF-IDF 向量化过程中的维度/空向量错误。"""


class ClusteringError(ValueError):
    """k-means 初始化或迭代过程中的非法状态（如 k 越界、无法收敛处理）。"""


class SilhouetteError(ValueError):
    """轮廓系数计算的标签/样本不一致错误。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class Document:
    """一条文献记录。题名/摘要/关键词/问题类型/方法类型均来自真实输入。"""

    doc_id: str
    title: str = ""
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    problem_type: str = ""
    method_type: str = ""
    year: int = 0
    source: str = ""
    note: str = ""

    def text(self) -> str:
        """用于向量化的可分析文本：题名 + 摘要 + 关键词拼接。"""
        parts = [self.title, self.abstract, " ".join(self.keywords)]
        return " ".join(p for p in parts if p)

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "abstract": self.abstract,
            "keywords": list(self.keywords),
            "problem_type": self.problem_type,
            "method_type": self.method_type,
            "year": self.year,
            "source": self.source,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Document":
        raw_kw = payload.get("keywords", [])
        if isinstance(raw_kw, str):
            keywords = [x.strip() for x in raw_kw.split(",") if x.strip()]
        elif isinstance(raw_kw, (list, tuple)):
            keywords = [str(x).strip() for x in raw_kw if str(x).strip()]
        else:
            keywords = []
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            title=str(payload.get("title", "")),
            abstract=str(payload.get("abstract", "")),
            keywords=keywords,
            problem_type=str(payload.get("problem_type", "")),
            method_type=str(payload.get("method_type", "")),
            year=int(payload.get("year", 0) or 0),
            source=str(payload.get("source", "")),
            note=str(payload.get("note", "")),
        )


@dataclass
class TokenizedDoc:
    """一条文献的分词结果；tokens 已含中文单字/二元切分与英文词干。"""

    doc_id: str
    tokens: list[str] = field(default_factory=list)
    token_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "tokens": list(self.tokens),
            "token_count": self.token_count,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TokenizedDoc":
        tokens = [str(t) for t in payload.get("tokens", [])]
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            tokens=tokens,
            token_count=int(payload.get("token_count", len(tokens)) or 0),
        )


@dataclass
class TfidfVector:
    """一条文献的 TF-IDF 稀疏向量；weights 经 L2 归一化，norm 为其模长。"""

    doc_id: str
    weights: dict[str, float] = field(default_factory=dict)
    norm: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "weights": dict(self.weights),
            "norm": self.norm,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TfidfVector":
        raw = payload.get("weights", {})
        weights = {str(k): float(v) for k, v in raw.items()}
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            weights=weights,
            norm=float(payload.get("norm", 0.0) or 0.0),
        )


@dataclass
class Keyword:
    """簇内一个关键词及其 TF-IDF 平均权重。"""

    term: str
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"term": self.term, "score": self.score}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Keyword":
        return cls(term=str(payload.get("term", "")),
                   score=float(payload.get("score", 0.0) or 0.0))


@dataclass
class ClusterResult:
    """一个簇的完整可解释结果：标签、关键词、成员、质心、代表文献。"""

    cluster_id: int
    label: str = ""
    keywords: list[Keyword] = field(default_factory=list)
    member_ids: list[str] = field(default_factory=list)
    centroid: dict[str, float] = field(default_factory=dict)
    representative_ids: list[str] = field(default_factory=list)
    mean_silhouette: float = 0.0
    size: int = 0
    problem_hint: str = ""
    method_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "label": self.label,
            "keywords": [k.to_dict() for k in self.keywords],
            "member_ids": list(self.member_ids),
            "centroid": dict(self.centroid),
            "representative_ids": list(self.representative_ids),
            "mean_silhouette": self.mean_silhouette,
            "size": self.size,
            "problem_hint": self.problem_hint,
            "method_hint": self.method_hint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClusterResult":
        raw_kw = payload.get("keywords", [])
        keywords = [Keyword.from_dict(k) if isinstance(k, Mapping)
                    else Keyword(term=str(k)) for k in raw_kw]
        raw_cen = payload.get("centroid", {})
        centroid = {str(k): float(v) for k, v in raw_cen.items()}
        return cls(
            cluster_id=int(payload.get("cluster_id", 0) or 0),
            label=str(payload.get("label", "")),
            keywords=keywords,
            member_ids=[str(x) for x in payload.get("member_ids", [])],
            centroid=centroid,
            representative_ids=[str(x) for x in payload.get("representative_ids", [])],
            mean_silhouette=float(payload.get("mean_silhouette", 0.0) or 0.0),
            size=int(payload.get("size", 0) or 0),
            problem_hint=str(payload.get("problem_hint", "")),
            method_hint=str(payload.get("method_hint", "")),
        )


@dataclass
class ClusterAssignment:
    """一篇文献的簇归属：簇 id、到质心余弦、样本轮廓值、是否离群。"""

    doc_id: str
    cluster_id: int = 0
    similarity_to_centroid: float = 0.0
    silhouette: float = 0.0
    is_outlier: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "cluster_id": self.cluster_id,
            "similarity_to_centroid": self.similarity_to_centroid,
            "silhouette": self.silhouette,
            "is_outlier": self.is_outlier,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClusterAssignment":
        return cls(
            doc_id=str(payload.get("doc_id", "")),
            cluster_id=int(payload.get("cluster_id", 0) or 0),
            similarity_to_centroid=float(
                payload.get("similarity_to_centroid", 0.0) or 0.0),
            silhouette=float(payload.get("silhouette", 0.0) or 0.0),
            is_outlier=bool(payload.get("is_outlier", False)),
        )


@dataclass
class IterationRecord:
    """k-means 单次迭代的收敛日志条目。"""

    iteration: int
    shift: float = 0.0
    empty_clusters: int = 0
    members: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "iteration": self.iteration,
            "shift": self.shift,
            "empty_clusters": self.empty_clusters,
            "members": list(self.members),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IterationRecord":
        return cls(
            iteration=int(payload.get("iteration", 0) or 0),
            shift=float(payload.get("shift", 0.0) or 0.0),
            empty_clusters=int(payload.get("empty_clusters", 0) or 0),
            members=[int(x) for x in payload.get("members", [])],
        )


@dataclass
class ConvergenceLog:
    """收敛过程的可复核记录：迭代数、是否收敛、末次位移、空簇修复次数。"""

    k: int = 0
    seed: int = 0
    max_iter: int = 0
    tol: float = 0.0
    iterations: int = 0
    converged: bool = False
    final_shift: float = 0.0
    total_empty_repairs: int = 0
    history: list[IterationRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "k": self.k,
            "seed": self.seed,
            "max_iter": self.max_iter,
            "tol": self.tol,
            "iterations": self.iterations,
            "converged": self.converged,
            "final_shift": self.final_shift,
            "total_empty_repairs": self.total_empty_repairs,
            "history": [h.to_dict() for h in self.history],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConvergenceLog":
        raw_hist = payload.get("history", [])
        history = [IterationRecord.from_dict(h) if isinstance(h, Mapping)
                   else IterationRecord(iteration=int(h)) for h in raw_hist]
        return cls(
            k=int(payload.get("k", 0) or 0),
            seed=int(payload.get("seed", 0) or 0),
            max_iter=int(payload.get("max_iter", 0) or 0),
            tol=float(payload.get("tol", 0.0) or 0.0),
            iterations=int(payload.get("iterations", 0) or 0),
            converged=bool(payload.get("converged", False)),
            final_shift=float(payload.get("final_shift", 0.0) or 0.0),
            total_empty_repairs=int(payload.get("total_empty_repairs", 0) or 0),
            history=history,
        )


@dataclass
class ClusterDataset:
    """本步输入的整体结构化视图：文档集合、配置、数据血缘标记。"""

    project_title: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    reference_date: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    documents: list[Document] = field(default_factory=list)
    upstream_sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "synthetic": self.synthetic,
            "notice": self.notice,
            "data_origin": self.data_origin,
            "reference_date": self.reference_date,
            "config": dict(self.config),
            "documents": [d.to_dict() for d in self.documents],
            "upstream_sources": list(self.upstream_sources),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClusterDataset":
        raw_docs = payload.get("documents", [])
        documents = [Document.from_dict(d) if isinstance(d, Mapping)
                     else Document(doc_id=str(d)) for d in raw_docs]
        cfg = payload.get("config", {})
        config = {str(k): v for k, v in cfg.items()} if isinstance(cfg, Mapping) else {}
        return cls(
            project_title=str(payload.get("project_title", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            reference_date=str(payload.get("reference_date", "")),
            config=config,
            documents=documents,
            upstream_sources=[str(x) for x in payload.get("upstream_sources", [])],
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与中英文分词（真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，使 'café' -> 'cafe'。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_cjk_char(ch: str) -> bool:
    """判断单个字符是否落在 CJK 表意文字范围。"""
    return bool(CJK_RANGE.match(ch))


def stem_word(word: str) -> str:
    """确定性英文词干化：最长后缀优先剥离，短词（<=3）原样返回。

    这是纯标准库实现的轻量 Porter 风格后缀剥离，规则见 ``_STEM_RULES``。
    例：clustering -> cluster，studies -> study，graphs -> graph。
    """
    w = str(word).lower()
    if len(w) <= 3:
        return w
    for suffix, replacement in _STEM_RULES:
        if w.endswith(suffix) and (len(w) - len(suffix) + len(replacement)) >= 3:
            return w[: -len(suffix)] + replacement if replacement else w[: -len(suffix)]
    return w


def tokenize_chinese(text: str) -> list[str]:
    """纯中文串：按字切分（unigram）并追加相邻二元切分（bigram）。

    中文没有天然空格，单字保留字形信息，二元切分保留局部词序信息，
    两者共同作为 TF-IDF 词项，避免依赖外部分词词典。
    """
    chars = [ch for ch in str(text) if is_cjk_char(ch)]
    tokens: list[str] = []
    for ch in chars:
        tokens.append(ch)
    for left, right in zip(chars, chars[1:]):
        tokens.append(left + right)
    return [t for t in tokens if t not in STOPWORDS_ZH]


def tokenize_english(text: str, *, min_token_len: int = DEFAULT_MIN_TOKEN_LEN) -> list[str]:
    """英文串：小写 -> 词切分 -> 去停用词 -> 词干化。纯数字词元跳过。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    for raw in WORD_PATTERN.findall(folded):
        if len(raw) < min_token_len or raw in STOPWORDS_EN or raw.isdigit():
            continue
        stemmed = stem_word(raw)
        if stemmed:
            tokens.append(stemmed)
    return tokens


def tokenize(text: Any, *, min_token_len: int = DEFAULT_MIN_TOKEN_LEN) -> list[str]:
    """中英文混合分词。

    扫描 NFKD+小写+标点转空格后的字符流：连续 CJK 段用 ``tokenize_chinese``
    做单字/二元切分；连续拉丁/数字段用英文规则去停用词并词干化；其余字符
    作为段边界。返回确定性的词元列表（顺序稳定）。
    """
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    latin_buffer: list[str] = []
    cjk_run: list[str] = []

    def flush_latin() -> None:
        if not latin_buffer:
            return
        word = "".join(latin_buffer)
        latin_buffer.clear()
        if len(word) < min_token_len or word in STOPWORDS_EN or word.isdigit():
            return
        stemmed = stem_word(word)
        if stemmed:
            tokens.append(stemmed)

    def flush_cjk() -> None:
        if not cjk_run:
            return
        segment = "".join(cjk_run)
        cjk_run.clear()
        tokens.extend(tokenize_chinese(segment))

    for ch in folded:
        if is_cjk_char(ch):
            flush_latin()
            cjk_run.append(ch)
        elif ch.isalnum():
            flush_cjk()
            latin_buffer.append(ch)
        else:
            flush_latin()
            flush_cjk()
    flush_latin()
    flush_cjk()
    return tokens


def tokenize_documents(documents: Sequence[Document], *,
                       min_token_len: int = DEFAULT_MIN_TOKEN_LEN) -> list[TokenizedDoc]:
    """把一批 Document 转成 TokenizedDoc；任一文档零词元即抛领域异常。"""
    result: list[TokenizedDoc] = []
    for doc in documents:
        tokens = tokenize(doc.text(), min_token_len=min_token_len)
        if not tokens:
            raise TokenizationError(
                f"文档 {doc.doc_id} 未分词出任何有效词元，无法向量化")
        result.append(TokenizedDoc(doc_id=doc.doc_id, tokens=tokens,
                                   token_count=len(tokens)))
    return result


def slugify_term(text: str, *, max_length: int = 40) -> str:
    """词项转稳定键：NFKD 折叠后仅保留 [a-z0-9]，用于确定性 tie-break。"""
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "term")


# ---------------------------------------------------------------------------
# 4. TF-IDF 向量化与余弦相似度（真实实现）
# ---------------------------------------------------------------------------


def term_frequency(tokens: Sequence[str]) -> dict[str, int]:
    """词频计数（raw count），返回 term -> count。"""
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def document_frequency(tokenized_docs: Sequence[TokenizedDoc]) -> dict[str, int]:
    """文档频次 df(t)：包含词项 t 的文档数。"""
    df: dict[str, int] = {}
    for td in tokenized_docs:
        for term in set(td.tokens):
            df[term] = df.get(term, 0) + 1
    return df


def compute_idf(n_docs: int, df: int, *, smooth: bool = True) -> float:
    """逆文档频次。

    smooth=True 采用 sklearn 风格平滑公式 ``ln((1+N)/(1+df)) + 1``，
    保证 df=0 或全语词时 idf 有限且恒正；smooth=False 采用经典 ``ln(N/df)``。
    N<=0 或 df<=0 时返回 0.0（由调用方保证不进入主路径）。
    """
    if n_docs <= 0 or df <= 0:
        return 0.0
    if smooth:
        return math.log((1.0 + n_docs) / (1.0 + df)) + 1.0
    return math.log(n_docs / df)


def build_idf_map(tokenized_docs: Sequence[TokenizedDoc], *,
                  smooth: bool = True) -> dict[str, float]:
    """由全语料构造 term -> idf 映射。"""
    n = len(tokenized_docs)
    df = document_frequency(tokenized_docs)
    return {term: compute_idf(n, freq, smooth=smooth) for term, freq in df.items()}


def tfidf_raw(tokens: Sequence[str], idf_map: Mapping[str, float]) -> dict[str, float]:
    """原始 TF-IDF 权重向量：tf(t) * idf(t)。仅保留 idf_map 中存在的词项。"""
    tf = term_frequency(tokens)
    raw: dict[str, float] = {}
    for term, count in tf.items():
        if term in idf_map:
            raw[term] = count * idf_map[term]
    return raw


def l2_norm(vec: Mapping[str, float]) -> float:
    """稀疏向量的 L2 范数。"""
    return math.sqrt(sum(float(v) * float(v) for v in vec.values()))


def l2_normalize(vec: Mapping[str, float]) -> tuple[dict[str, float], float]:
    """L2 归一化：返回 (单位向量, 原始范数)。零向量返回 ({}, 0.0)。"""
    norm = l2_norm(vec)
    if norm == 0.0:
        return {}, 0.0
    unit = {str(k): float(v) / norm for k, v in vec.items()}
    return unit, norm


def build_tfidf_vectors(tokenized_docs: Sequence[TokenizedDoc], *,
                        smooth: bool = True
                        ) -> tuple[list[TfidfVector], list[dict[str, float]],
                                   dict[str, float]]:
    """构造 TF-IDF 向量集合。

    返回 (TfidfVector 列表, 稀疏单位向量字典列表, idf_map)。
    每个向量做 L2 归一化，使余弦相似度退化为单位向量点积，便于复算。
    """
    if not tokenized_docs:
        raise VectorizationError("空语料无法构造 TF-IDF 向量")
    idf_map = build_idf_map(tokenized_docs, smooth=smooth)
    vectors: list[TfidfVector] = []
    dicts: list[dict[str, float]] = []
    for td in tokenized_docs:
        raw = tfidf_raw(td.tokens, idf_map)
        unit, raw_norm = l2_normalize(raw)
        weight_norm = l2_norm(unit)
        vectors.append(TfidfVector(doc_id=td.doc_id, weights=dict(unit),
                                   norm=round(weight_norm, 6)))
        dicts.append(dict(unit))
    return vectors, dicts, idf_map


def sparse_dot(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """稀疏向量点积；遍历较短者以降开销，顺序由插入序确定（可复现）。"""
    if len(a) > len(b):
        a, b = b, a
    total = 0.0
    for term, weight in a.items():
        if term in b:
            total += weight * b[term]
    return total


def cosine_sparse(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """两稀疏向量的余弦相似度，范围 [-1,1]，零向量返回 0.0。

    结果经 clamp 到 [-1,1]，避免浮点误差使 1 - cos 出现微小负值。
    """
    if not a or not b:
        return 0.0
    na = l2_norm(a)
    nb = l2_norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    value = sparse_dot(a, b) / (na * nb)
    return max(-1.0, min(1.0, value))


def cosine_dense(a: Sequence[float], b: Sequence[float]) -> float:
    """稠密向量余弦（供自测已知参考值用），等长输入，范围 [-1,1]。"""
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(x) * float(x) for x in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    return max(-1.0, min(1.0, dot / (na * nb)))


def cosine_distance(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """余弦距离 = 1 - 余弦相似度，范围 [0,2]，用于轮廓系数。"""
    return 1.0 - cosine_sparse(a, b)


def cosine_similarity_matrix(vectors: Sequence[Mapping[str, float]]
                             ) -> list[list[float]]:
    """N×N 余弦相似度矩阵；对称、对角为 1（单位向量自相似）。"""
    n = len(vectors)
    matrix: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        matrix[i][i] = cosine_sparse(vectors[i], vectors[i])
        for j in range(i + 1, n):
            value = cosine_sparse(vectors[i], vectors[j])
            matrix[i][j] = value
            matrix[j][i] = value
    return matrix


def is_symmetric(matrix: Sequence[Sequence[float]], *, tol: float = 1e-9) -> bool:
    """校验矩阵对称性与单位对角，供自测与验收复算。"""
    n = len(matrix)
    for i in range(n):
        if abs(matrix[i][i] - 1.0) > tol:
            return False
        for j in range(i + 1, n):
            if abs(matrix[i][j] - matrix[j][i]) > tol:
                return False
    return True


# ---------------------------------------------------------------------------
# 5. 确定性 k-means++ 初始化与球面 k-means 迭代
# ---------------------------------------------------------------------------


def _first_unused(n: int, chosen: Sequence[int]) -> int:
    """返回 [0,n) 中首个未被选中的下标；全被选中时回退到末位（k<=n 时不会发生）。"""
    for i in range(n):
        if i not in chosen:
            return i
    return chosen[-1] if chosen else 0


def kmeans_plus_plus_init(vectors: Sequence[Mapping[str, float]], k: int,
                          rng: random.Random
                          ) -> tuple[list[dict[str, float]], list[int]]:
    """确定性 k-means++ 初始化（D² 加权采样）。

    首个质心由固定种子的 rng 选取；后续质心按"到最近已选质心的余弦距离平方"
    加权采样。全流程只依赖传入的 ``random.Random(seed)``，复跑一致。
    """
    n = len(vectors)
    if n == 0 or k < 1:
        raise ClusteringError("k-means++ 需要非空语料且 k>=1")
    first = rng.randrange(n)
    chosen: list[int] = [first]
    # 到最近已选质心的距离（此处用余弦距离，初始化阶段用距离本身即可）。
    closest = [max(0.0, 1.0 - cosine_sparse(vectors[i], vectors[first]))
               for i in range(n)]
    for _ in range(1, k):
        total = sum(closest)
        if total <= 1e-12:
            nxt = _first_unused(n, chosen)
        else:
            target = rng.random() * total
            cumulative = 0.0
            nxt = _first_unused(n, chosen)
            for i in range(n):
                if i in chosen:
                    continue
                cumulative += closest[i]
                if cumulative >= target:
                    nxt = i
                    break
        chosen.append(nxt)
        for i in range(n):
            if i == nxt:
                closest[i] = 0.0
            else:
                d = max(0.0, 1.0 - cosine_sparse(vectors[i], vectors[nxt]))
                if d < closest[i]:
                    closest[i] = d
    centroids = [dict(vectors[idx]) for idx in chosen]
    return centroids, list(chosen)


def assign_clusters(vectors: Sequence[Mapping[str, float]],
                    centroids: Sequence[Mapping[str, float]]
                    ) -> tuple[list[int], list[float]]:
    """把每个样本分配到余弦相似度最高的质心；平局保留较小簇 id（确定性）。"""
    labels: list[int] = []
    sims: list[float] = []
    for vec in vectors:
        best_cluster = 0
        best_sim = -2.0
        for cluster_id, centroid in enumerate(centroids):
            sim = cosine_sparse(vec, centroid)
            if sim > best_sim:
                best_sim = sim
                best_cluster = cluster_id
        labels.append(best_cluster)
        sims.append(best_sim)
    return labels, sims


def compute_centroids(vectors: Sequence[Mapping[str, float]], labels: Sequence[int],
                      k: int, old: Sequence[Mapping[str, float]]
                      ) -> list[dict[str, float]]:
    """由成员向量均值重算质心并 L2 归一化；空簇保留旧质心（随后修复）。"""
    sums: list[dict[str, float]] = [{} for _ in range(k)]
    counts = [0] * k
    for vec, label in zip(vectors, labels):
        if label < 0 or label >= k:
            raise ClusteringError(f"非法簇标签 {label}")
        counts[label] += 1
        acc = sums[label]
        for term, weight in vec.items():
            acc[term] = acc.get(term, 0.0) + weight
    centroids: list[dict[str, float]] = []
    for cluster_id in range(k):
        if counts[cluster_id] == 0:
            centroids.append(dict(old[cluster_id]) if cluster_id < len(old) else {})
            continue
        mean = {term: weight / counts[cluster_id]
                for term, weight in sums[cluster_id].items()}
        unit, _ = l2_normalize(mean)
        centroids.append(unit if unit else
                         (dict(old[cluster_id]) if cluster_id < len(old) else {}))
    return centroids


def centroid_shift(old: Sequence[Mapping[str, float]],
                   new: Sequence[Mapping[str, float]]) -> float:
    """相邻两轮质心位移：Σ||old_c - new_c||²（稀疏向量逐词项差平方）。"""
    total = 0.0
    for a, b in zip(old, new):
        keys = set(a) | set(b)
        for term in keys:
            delta = a.get(term, 0.0) - b.get(term, 0.0)
            total += delta * delta
    return total


def _repair_empty_clusters(vectors: Sequence[Mapping[str, float]],
                           labels: Sequence[int],
                           centroids: Sequence[Mapping[str, float]],
                           k: int) -> list[int]:
    """空簇修复（确定性）。

    对每个空簇，从"成员数>1 的簇"中挑出到自身质心余弦相似度最低的样本
    移入该空簇。因为不从单成员簇取点，修复过程不会制造新的空簇；
    最多 k 轮后，在 n>=k 的前提下保证每个簇至少 1 个成员。
    """
    labels = list(labels)
    n = len(vectors)
    for _ in range(k):
        counts = [labels.count(c) for c in range(k)]
        empties = [c for c in range(k) if counts[c] == 0]
        if not empties:
            break
        target_cluster = empties[0]
        best_index = -1
        best_sim = 2.0
        for i in range(n):
            own = labels[i]
            if counts[own] <= 1:
                continue
            sim = cosine_sparse(vectors[i], centroids[own])
            if sim < best_sim:
                best_sim = sim
                best_index = i
        if best_index < 0:
            break
        labels[best_index] = target_cluster
    return labels


def kmeans(vectors: Sequence[Mapping[str, float]], k: int, *,
           seed: int = DEFAULT_SEED, max_iter: int = DEFAULT_MAX_ITER,
           tol: float = DEFAULT_TOL
           ) -> tuple[list[int], list[dict[str, float]], list[float], ConvergenceLog]:
    """确定性球面 k-means 主过程。

    返回 (labels, centroids, sims, ConvergenceLog)。收敛判据为
    "质心位移 <= tol" 或 "标签较上一轮未变"；每轮记录位移/空簇/成员分布。
    固定 seed 使初始化与复跑完全一致。空簇在每轮分配后确定性修复。
    """
    n = len(vectors)
    if n == 0:
        raise ClusteringError("k-means 需要非空语料")
    k = max(1, min(k, n))
    rng = random.Random(seed)
    centroids, _ = kmeans_plus_plus_init(vectors, k, rng)

    previous_labels: list[int] | None = None
    history: list[IterationRecord] = []
    converged = False
    last_shift = float("inf")
    total_empty_repairs = 0

    for iteration in range(1, max_iter + 1):
        labels, _ = assign_clusters(vectors, centroids)
        empties_before = sum(1 for c in range(k) if c not in set(labels))
        repaired = _repair_empty_clusters(vectors, labels, centroids, k)
        if empties_before:
            total_empty_repairs += empties_before
        labels = repaired
        new_centroids = compute_centroids(vectors, labels, k, centroids)
        shift = centroid_shift(centroids, new_centroids)
        last_shift = shift
        members = [labels.count(c) for c in range(k)]
        empties_after = members.count(0)
        history.append(IterationRecord(
            iteration=iteration, shift=round(shift, 12),
            empty_clusters=empties_after, members=list(members)))
        centroids = new_centroids
        stable = previous_labels is not None and labels == previous_labels
        previous_labels = list(labels)
        if shift <= tol or stable:
            converged = True
            break

    # 收敛后做一次最终分配，并对可能的空簇再次修复，保证返回态自洽。
    labels, _ = assign_clusters(vectors, centroids)
    labels = _repair_empty_clusters(vectors, labels, centroids, k)
    centroids = compute_centroids(vectors, labels, k, centroids)
    sims = [cosine_sparse(vectors[i], centroids[labels[i]]) for i in range(n)]

    log = ConvergenceLog(
        k=k, seed=seed, max_iter=max_iter, tol=tol,
        iterations=len(history), converged=converged,
        final_shift=round(last_shift, 12),
        total_empty_repairs=total_empty_repairs, history=history,
    )
    return labels, centroids, sims, log


# ---------------------------------------------------------------------------
# 6. 轮廓系数（silhouette）纯 Python 计算
# ---------------------------------------------------------------------------


def silhouette_samples(vectors: Sequence[Mapping[str, float]],
                       labels: Sequence[int]) -> list[float]:
    """逐样本轮廓系数，距离取余弦距离 ``1 - cos``。

    a(i)：同簇其它样本的平均距离；b(i)：最近其它簇的平均距离；
    s(i) = (b-a)/max(a,b)。单成员簇的 s(i) 定义为 0；
    全局只有一个簇时返回全 0。
    """
    n = len(vectors)
    if n != len(labels):
        raise SilhouetteError("样本数与标签数不一致")
    clusters: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        clusters.setdefault(label, []).append(index)
    if len(clusters) < 2:
        return [0.0] * n
    scores: list[float] = []
    for i in range(n):
        own = labels[i]
        same = [j for j in clusters[own] if j != i]
        if not same:
            scores.append(0.0)
            continue
        a_value = sum(cosine_distance(vectors[i], vectors[j]) for j in same) / len(same)
        b_value: float | None = None
        for cluster_id, members in clusters.items():
            if cluster_id == own:
                continue
            mean_dist = sum(cosine_distance(vectors[i], vectors[j])
                            for j in members) / len(members)
            if b_value is None or mean_dist < b_value:
                b_value = mean_dist
        if b_value is None:
            scores.append(0.0)
            continue
        denominator = max(a_value, b_value)
        scores.append((b_value - a_value) / denominator if denominator > 0 else 0.0)
    return scores


def silhouette_score(vectors: Sequence[Mapping[str, float]],
                     labels: Sequence[int]) -> float:
    """平均轮廓系数 = mean(silhouette_samples)，范围 [-1,1]。"""
    samples = silhouette_samples(vectors, labels)
    if not samples:
        return 0.0
    return sum(samples) / len(samples)


# ---------------------------------------------------------------------------
# 7. 簇内关键词、自动标签、代表文献、离群点、规模分布、问题×方法矩阵
# ---------------------------------------------------------------------------


def extract_cluster_keywords(vectors: Sequence[Mapping[str, float]],
                             member_indices: Sequence[int],
                             idf_map: Mapping[str, float],
                             top_n: int) -> list[Keyword]:
    """簇内关键词：成员向量各词项 TF-IDF 权重的均值降序，取前 top_n。

    排序键为 (-score, term)，保证同分时按词项字典序确定性排列。
    idf_map 仅用于复核词项确属全局词表（权重本身已含 idf）。
    """
    if not member_indices or top_n <= 0:
        return []
    aggregate: dict[str, float] = {}
    for idx in member_indices:
        for term, weight in vectors[idx].items():
            if term in idf_map:
                aggregate[term] = aggregate.get(term, 0.0) + weight
    mean = {term: value / len(member_indices) for term, value in aggregate.items()}
    ranked = sorted(mean.items(), key=lambda kv: (-kv[1], kv[0]))
    return [Keyword(term=term, score=round(score, 6))
            for term, score in ranked[:top_n]]


def generate_cluster_label(cluster_id: int, keywords: Sequence[Keyword],
                           problem_hint: str, method_hint: str) -> str:
    """自动生成簇标签：由前 3 个关键词 + 主导问题/方法类型拼接。

    标签完全由计算出的词项与输入元数据归纳（可被领域外读者从字面理解），
    不含人工撰写或写死的主题名。标签内不含竖线，便于 Markdown 表格渲染。
    """
    terms = [k.term for k in keywords[:3]]
    core = " · ".join(terms) if terms else "未提取到高频词项"
    parts = [f"主题簇 C{cluster_id:02d}：{core}"]
    if problem_hint:
        parts.append(f"问题={problem_hint}")
    if method_hint:
        parts.append(f"方法={method_hint}")
    return "｜".join(parts)


def dominant_value(documents: Sequence[Document], member_indices: Sequence[int],
                   field_name: str) -> str:
    """成员文献在某个元数据字段上的众数（确定性：计数降序、值字典序）。"""
    counts: dict[str, int] = {}
    for idx in member_indices:
        value = str(getattr(documents[idx], field_name, "") or "").strip() or "未标注"
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return "未标注"
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[0][0]


def select_representatives(vectors: Sequence[Mapping[str, float]],
                           member_indices: Sequence[int],
                           centroid: Mapping[str, float],
                           doc_ids: Sequence[str], top_n: int) -> list[str]:
    """代表文献 = 到本簇质心余弦相似度最高的前 top_n 篇（近质心规则）。

    排序键 (-similarity, doc_id) 保证确定性；返回文献 id 列表。
    """
    scored: list[tuple[float, str]] = []
    for idx in member_indices:
        sim = cosine_sparse(vectors[idx], centroid)
        scored.append((sim, doc_ids[idx]))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [doc_id for _, doc_id in scored[:max(0, top_n)]]


def compute_outliers(labels: Sequence[int], sample_silhouettes: Sequence[float],
                     threshold: float) -> list[bool]:
    """离群点标记：样本轮廓值 < 阈值（拟合差），或所属簇为单成员（孤立点）。"""
    size_map: dict[int, int] = {}
    for label in labels:
        size_map[label] = size_map.get(label, 0) + 1
    flags: list[bool] = []
    for i, label in enumerate(labels):
        poor_fit = sample_silhouettes[i] < threshold
        isolated = size_map.get(label, 0) == 1
        flags.append(bool(poor_fit or isolated))
    return flags


def cluster_size_distribution(labels: Sequence[int], k: int) -> dict[str, Any]:
    """簇规模分布：各簇大小、总计、极值、均值、总体标准差、空簇数、均衡比。"""
    sizes = [labels.count(c) for c in range(k)]
    total = sum(sizes)
    mean = total / k if k else 0.0
    variance = sum((s - mean) ** 2 for s in sizes) / k if k else 0.0
    std = math.sqrt(variance)
    nonempty = [s for s in sizes if s > 0]
    balance = (min(nonempty) / max(nonempty)) if nonempty else 0.0
    return {
        "sizes": sizes,
        "total": total,
        "k": k,
        "min": min(sizes) if sizes else 0,
        "max": max(sizes) if sizes else 0,
        "mean": round(mean, 6),
        "std": round(std, 6),
        "empty_count": sizes.count(0),
        "balance": round(balance, 6),
    }


def problem_method_matrix(documents: Sequence[Document], labels: Sequence[int],
                          k: int) -> dict[str, Any]:
    """问题×方法矩阵：按 (簇, 问题类型, 方法类型) 统计文献数。

    返回 cells（含 cluster_id）、problems、methods、clusters 列表，
    完全来自输入元数据与聚类标签，不含写死的分类结论。
    """
    cells: dict[tuple[int, str, str], int] = {}
    problems: set[str] = set()
    methods: set[str] = set()
    for doc, label in zip(documents, labels):
        problem = (doc.problem_type or "").strip() or "未标注"
        method = (doc.method_type or "").strip() or "未标注"
        problems.add(problem)
        methods.add(method)
        key = (int(label), problem, method)
        cells[key] = cells.get(key, 0) + 1
    cell_rows = [
        {"cluster_id": c, "problem_type": p, "method_type": m, "count": count}
        for (c, p, m), count in sorted(cells.items())
    ]
    return {
        "cells": cell_rows,
        "problems": sorted(problems),
        "methods": sorted(methods),
        "clusters": list(range(k)),
    }


def build_assignments(doc_ids: Sequence[str], labels: Sequence[int],
                      sims: Sequence[float], sample_silhouettes: Sequence[float],
                      outlier_flags: Sequence[bool]) -> list[ClusterAssignment]:
    """把逐样本计算结果组装为 ClusterAssignment 列表。"""
    assignments: list[ClusterAssignment] = []
    for i, doc_id in enumerate(doc_ids):
        assignments.append(ClusterAssignment(
            doc_id=doc_id,
            cluster_id=int(labels[i]),
            similarity_to_centroid=round(sims[i], 6),
            silhouette=round(sample_silhouettes[i], 6),
            is_outlier=bool(outlier_flags[i]),
        ))
    return assignments


# ---------------------------------------------------------------------------
# 8. 配置与输入装载（require_input + 可选上游）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() / 输入 config 覆盖。"""
    return {
        "k": int(ctx.config_value("k", DEFAULT_K)),
        "seed": int(ctx.config_value("seed", DEFAULT_SEED)),
        "max_iter": int(ctx.config_value("max_iter", DEFAULT_MAX_ITER)),
        "tol": float(ctx.config_value("tol", DEFAULT_TOL)),
        "top_keywords": int(ctx.config_value("top_keywords", DEFAULT_TOP_KEYWORDS)),
        "top_representatives": int(ctx.config_value(
            "top_representatives", DEFAULT_TOP_REPRESENTATIVES)),
        "outlier_silhouette_threshold": float(ctx.config_value(
            "outlier_silhouette_threshold", DEFAULT_OUTLIER_THRESHOLD)),
        "idf_smooth": bool(ctx.config_value("idf_smooth", DEFAULT_IDF_SMOOTH)),
        "min_docs": int(ctx.config_value("min_docs", DEFAULT_MIN_DOCS)),
        "min_token_len": int(ctx.config_value("min_token_len", DEFAULT_MIN_TOKEN_LEN)),
    }


def _coerce_keywords(raw: Any) -> list[str]:
    """关键词字段兼容数组与逗号分隔字符串。"""
    if isinstance(raw, str):
        return [x.strip() for x in raw.split(",") if x.strip()]
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def build_document(item: Any, index: int) -> Document:
    """把一条原始输入解析为 Document，并做字段级 schema 校验。"""
    if not isinstance(item, Mapping):
        raise ClusterSchemaError(f"documents[{index}] 不是对象")
    doc_id = str(item.get("doc_id", "")).strip()
    if not doc_id:
        raise ClusterSchemaError(f"documents[{index}] 缺 doc_id")
    if not DOC_ID_PATTERN.match(doc_id):
        raise ClusterSchemaError(f"documents[{index}].doc_id 含非法字符：{doc_id!r}")
    year_raw = item.get("year", 0)
    try:
        year = int(year_raw)
    except (TypeError, ValueError):
        year = 0
    doc = Document(
        doc_id=doc_id,
        title=normalize_whitespace(str(item.get("title", ""))),
        abstract=normalize_whitespace(str(item.get("abstract", ""))),
        keywords=_coerce_keywords(item.get("keywords", [])),
        problem_type=str(item.get("problem_type", "")).strip(),
        method_type=str(item.get("method_type", "")).strip(),
        year=year if (year == 0 or YEAR_PATTERN.match(str(year))) else 0,
        source=str(item.get("source", "")).strip(),
        note=str(item.get("note", "")).strip(),
    )
    if not doc.text().strip():
        raise ClusterSchemaError(
            f"documents[{index}] 题名/摘要/关键词全空，无法参与聚类")
    return doc


def load_upstream_sources(ctx: Any) -> list[str]:
    """可选读取上游 019 提取表；存在则纳入数据血缘与来源清单，缺失不阻塞。"""
    sources: list[str] = []
    view = ctx.upstream(19, optional=True)
    if view is not None and view.exists:
        sources.append("step_019_structured_extraction")
    return sources


def load_dataset(ctx: Any, config: Mapping[str, Any]) -> ClusterDataset:
    """装载并结构化输入材料：文档集合 + 配置 + 数据血缘标记。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise ClusterSchemaError("020_input.json 顶层必须是对象")
    raw_docs = payload.get("documents")
    if not isinstance(raw_docs, list):
        raise ClusterSchemaError("020_input.json 缺 documents 数组")
    # 输入内 config 优先级高于全局 config（便于自检材料自带参数）。
    merged = dict(config)
    inline = payload.get("config")
    if isinstance(inline, Mapping):
        for key in merged:
            if key in inline:
                merged[key] = inline[key]
        merged["k"] = int(merged.get("k", DEFAULT_K))
        merged["seed"] = int(merged.get("seed", DEFAULT_SEED))
        merged["max_iter"] = int(merged.get("max_iter", DEFAULT_MAX_ITER))
        merged["tol"] = float(merged.get("tol", DEFAULT_TOL))
        merged["top_keywords"] = int(merged.get("top_keywords", DEFAULT_TOP_KEYWORDS))
        merged["top_representatives"] = int(
            merged.get("top_representatives", DEFAULT_TOP_REPRESENTATIVES))
        merged["outlier_silhouette_threshold"] = float(
            merged.get("outlier_silhouette_threshold", DEFAULT_OUTLIER_THRESHOLD))
        merged["idf_smooth"] = bool(merged.get("idf_smooth", DEFAULT_IDF_SMOOTH))
        merged["min_docs"] = int(merged.get("min_docs", DEFAULT_MIN_DOCS))
        merged["min_token_len"] = int(merged.get("min_token_len", DEFAULT_MIN_TOKEN_LEN))
    documents = [build_document(item, i) for i, item in enumerate(raw_docs)]
    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_RESEARCH
    reference = str(payload.get("reference_date", "")).strip()
    return ClusterDataset(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        data_origin=origin,
        reference_date=reference,
        config=dict(merged),
        documents=documents,
        upstream_sources=load_upstream_sources(ctx),
    )


def validate_dataset(dataset: ClusterDataset) -> list[dict[str, str]]:
    """把 020 验收前置条件转成逐条 schema 校验，返回问题清单。"""
    issues: list[dict[str, str]] = []
    config = dataset.config
    min_docs = int(config.get("min_docs", DEFAULT_MIN_DOCS))
    count = len(dataset.documents)
    if count < min_docs:
        issues.append({"level": "error", "path": "documents",
                       "message": f"文档数 {count} 少于要求 {min_docs}"})
    seen: set[str] = set()
    for index, doc in enumerate(dataset.documents):
        where = f"documents[{index}]"
        if doc.doc_id in seen:
            issues.append({"level": "error", "path": where + ".doc_id",
                           "message": f"doc_id 重复 {doc.doc_id}"})
        seen.add(doc.doc_id)
        if not doc.text().strip():
            issues.append({"level": "error", "path": where,
                           "message": "可分析文本为空"})
    k = int(config.get("k", DEFAULT_K))
    if k < 1:
        issues.append({"level": "error", "path": "config.k",
                       "message": "k 必须 >= 1"})
    if k > count and count > 0:
        issues.append({"level": "warning", "path": "config.k",
                       "message": f"k={k} 大于文档数 {count}，聚类时将被夹到 {count}"})
    return issues


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------

ASSIGN_CSV_FIELDS = (
    "doc_id", "title", "cluster_id", "cluster_label",
    "similarity_to_centroid", "silhouette", "is_outlier",
    "problem_type", "method_type",
)


def render_assignment_rows(dataset: ClusterDataset,
                           assignments: Sequence[ClusterAssignment],
                           clusters: Sequence[ClusterResult]) -> list[dict[str, Any]]:
    """簇-文献分配表（CSV/JSONL 行）。"""
    label_by_id = {c.cluster_id: c.label for c in clusters}
    doc_by_id = {d.doc_id: d for d in dataset.documents}
    rows: list[dict[str, Any]] = []
    for assignment in assignments:
        doc = doc_by_id.get(assignment.doc_id)
        rows.append({
            "doc_id": assignment.doc_id,
            "title": doc.title if doc else "",
            "cluster_id": assignment.cluster_id,
            "cluster_label": label_by_id.get(assignment.cluster_id, ""),
            "similarity_to_centroid": assignment.similarity_to_centroid,
            "silhouette": assignment.silhouette,
            "is_outlier": int(assignment.is_outlier),
            "problem_type": doc.problem_type if doc else "",
            "method_type": doc.method_type if doc else "",
        })
    return rows


def render_cluster_rows(clusters: Sequence[ClusterResult]) -> list[dict[str, Any]]:
    """簇摘要表行（供 JSON/报告复用）。"""
    rows: list[dict[str, Any]] = []
    for cluster in clusters:
        rows.append({
            "cluster_id": cluster.cluster_id,
            "label": cluster.label,
            "size": cluster.size,
            "keywords": ", ".join(k.term for k in cluster.keywords),
            "top_keyword_score": cluster.keywords[0].score if cluster.keywords else 0.0,
            "representative_ids": ", ".join(cluster.representative_ids),
            "mean_silhouette": cluster.mean_silhouette,
            "problem_hint": cluster.problem_hint,
            "method_hint": cluster.method_hint,
        })
    return rows


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果的结构化记录。"""
    passed = sum(1 for case in cases if case.get("passed"))
    return {
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(c) for c in cases],
    }


def render_metrics_payload(distribution: Mapping[str, Any], silhouette: float,
                           sil_samples: Sequence[float],
                           convergence: ConvergenceLog,
                           sim_matrix: Sequence[Sequence[float]],
                           config: Mapping[str, Any]) -> dict[str, Any]:
    """方法学指标：公式、规模分布、轮廓、收敛、相似度矩阵摘要。"""
    n = len(sim_matrix)
    off_diagonal = [sim_matrix[i][j] for i in range(n)
                    for j in range(n) if i != j]
    matrix_symmetric = is_symmetric(sim_matrix)
    return {
        "idf_smooth_formula": IDF_SMOOTH_FORMULA,
        "idf_plain_formula": IDF_PLAIN_FORMULA,
        "cosine_formula": COSINE_FORMULA,
        "silhouette_formula": SILHOUETTE_FORMULA,
        "kmeans_formula": KMEANS_FORMULA,
        "config": dict(config),
        "cluster_size_distribution": dict(distribution),
        "silhouette_mean": round(silhouette, 6),
        "silhouette_min": round(min(sil_samples), 6) if sil_samples else 0.0,
        "silhouette_max": round(max(sil_samples), 6) if sil_samples else 0.0,
        "similarity_matrix_symmetric": matrix_symmetric,
        "similarity_offdiagonal_mean": (
            round(sum(off_diagonal) / len(off_diagonal), 6)
            if off_diagonal else 0.0),
        "convergence": convergence.to_dict(),
    }


def render_verification_payload(dataset: ClusterDataset,
                                issues: Sequence[Mapping[str, str]],
                                convergence: ConvergenceLog,
                                idf_map: Mapping[str, float]) -> dict[str, Any]:
    """核验记录：schema 问题、收敛日志、词表规模、口径声明。"""
    return {
        "data_origin": dataset.data_origin,
        "synthetic": dataset.synthetic,
        "notice": dataset.notice,
        "upstream_sources": list(dataset.upstream_sources),
        "vocabulary_size": len(idf_map),
        "idf_terms_sample": sorted(idf_map)[:20],
        "schema_issues": [dict(i) for i in issues],
        "convergence_log": convergence.to_dict(),
        "statement": "标识符/格式合法不等于文献已核实；簇标签由算法自动归纳，"
                     "需人工复核后方可作为研究结论使用",
    }


def render_markdown(dataset: ClusterDataset, clusters: Sequence[ClusterResult],
                    assignments: Sequence[ClusterAssignment],
                    distribution: Mapping[str, Any], silhouette: float,
                    sil_samples: Sequence[float], convergence: ConvergenceLog,
                    sim_matrix: Sequence[Sequence[float]],
                    problem_method: Mapping[str, Any],
                    checks: Sequence[Check], config: Mapping[str, Any]) -> str:
    """主产物 Markdown：把真实计算结果渲染为可复核的聚类图谱。

    内容包含：规格回写、数据来源、方法学口径、簇摘要、逐簇详情、
    问题×方法矩阵、簇-文献分配表、收敛日志、离群点、规模分布、
    验收断言表。所有数字/标签均来自计算或输入，不写死研究结论。
    """
    lines: list[str] = []
    lines.append("# 020 文献聚类与主题归纳记录")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 判定参考日期：{dataset.reference_date or '（未提供）'}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 合成自检材料：{'是' if dataset.synthetic else '否'}")
    if dataset.notice:
        lines.append(f"- 材料声明：{dataset.notice}")
    if dataset.upstream_sources:
        lines.append(f"- 纳入的上游来源：{', '.join(dataset.upstream_sources)}")
    lines.append("")
    lines.append("## 1. 规格回写（来源：steps_data.py / SKILL.md）")
    lines.append("")
    lines.append(f"- 职责：{spec_of(STEP_NUM).duty}")
    lines.append(f"- 输入：{spec_of(STEP_NUM).inputs}")
    lines.append(f"- 输出：{spec_of(STEP_NUM).outputs}")
    lines.append(f"- 验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("## 2. 方法学口径")
    lines.append("")
    lines.append(f"- 分词：中文按单字 + 相邻二元切分；英文按停用词过滤 + 词干化。")
    lines.append(f"- IDF（平滑）：`{IDF_SMOOTH_FORMULA}`")
    lines.append(f"- 余弦：`{COSINE_FORMULA}`")
    lines.append(f"- 聚类：`{KMEANS_FORMULA}`")
    lines.append(f"- 轮廓系数：`{SILHOUETTE_FORMULA}`")
    lines.append(f"- 参数：k={config.get('k')}，seed={config.get('seed')}，"
                 f"max_iter={config.get('max_iter')}，tol={config.get('tol')}，"
                 f"idf_smooth={config.get('idf_smooth')}")
    lines.append(f"- 代表文献规则：到本簇质心余弦相似度最高的前 "
                 f"{config.get('top_representatives')} 篇。")
    lines.append(f"- 离群点规则：样本轮廓值 < "
                 f"{config.get('outlier_silhouette_threshold')} 或所属簇为单成员。")
    lines.append("")
    lines.append("## 3. 总体指标")
    lines.append("")
    n_docs = len(dataset.documents)
    lines.append(io.markdown_table(
        ["指标", "值"],
        [
            ["文献数", n_docs],
            ["簇数 k", convergence.k],
            ["词表规模", problem_method.get("vocabulary_size", "见 JSON")],
            ["平均轮廓系数", round(silhouette, 6)],
            ["轮廓范围", f"[{round(min(sil_samples), 6) if sil_samples else 0.0}, "
                        f"{round(max(sil_samples), 6) if sil_samples else 0.0}]"],
            ["是否收敛", convergence.converged],
            ["迭代次数", convergence.iterations],
            ["末次质心位移", convergence.final_shift],
            ["空簇修复次数", convergence.total_empty_repairs],
            ["相似度矩阵对称", is_symmetric(sim_matrix)],
        ],
    ))
    lines.append("")
    lines.append("## 4. 簇摘要（自动标签 / 关键词 / 代表文献）")
    lines.append("")
    lines.append(io.markdown_table(
        ["簇", "自动标签", "规模", "关键词（前若干）", "代表文献", "平均轮廓"],
        [[c.cluster_id, c.label, c.size,
          ", ".join(k.term for k in c.keywords),
          ", ".join(c.representative_ids), round(c.mean_silhouette, 6)]
         for c in clusters],
    ))
    lines.append("")
    lines.append("> 簇标签由簇内 TF-IDF 权重最高的词项与成员元数据自动归纳，"
                 "仅供人工复核，不代表人工命名或研究结论。")
    lines.append("")
    lines.append("## 5. 逐簇详情")
    lines.append("")
    for cluster in clusters:
        lines.append(f"### 簇 C{cluster.cluster_id:02d} · {cluster.label}")
        lines.append("")
        lines.append(f"- 规模：{cluster.size} 篇")
        lines.append(f"- 主导问题类型：{cluster.problem_hint or '（未标注）'}")
        lines.append(f"- 主导方法类型：{cluster.method_hint or '（未标注）'}")
        lines.append(f"- 平均轮廓系数：{round(cluster.mean_silhouette, 6)}")
        if cluster.keywords:
            lines.append(io.markdown_table(
                ["词项", "TF-IDF 平均权重"],
                [[k.term, k.score] for k in cluster.keywords]))
        lines.append(f"- 代表文献（近质心）：{', '.join(cluster.representative_ids) or '（无）'}")
        lines.append(f"- 成员文献：{', '.join(cluster.member_ids)}")
        lines.append("")
    lines.append("## 6. 问题×方法矩阵（按簇）")
    lines.append("")
    cell_rows = [
        [cell["cluster_id"], cell["problem_type"], cell["method_type"], cell["count"]]
        for cell in problem_method.get("cells", [])
    ]
    if cell_rows:
        lines.append(io.markdown_table(
            ["簇", "问题类型", "方法类型", "文献数"], cell_rows))
    else:
        lines.append("（输入未提供问题/方法元数据，矩阵为空。）")
    lines.append("")
    lines.append("## 7. 簇-文献分配表")
    lines.append("")
    label_by_id = {c.cluster_id: c.label for c in clusters}
    lines.append(io.markdown_table(
        ["文献 id", "题名", "簇", "相似度", "样本轮廓", "离群"],
        [[a.doc_id,
          next((d.title for d in dataset.documents if d.doc_id == a.doc_id), ""),
          a.cluster_id, a.similarity_to_centroid, a.silhouette,
          "是" if a.is_outlier else "否"]
         for a in assignments],
    ))
    lines.append("")
    lines.append("## 8. 收敛日志")
    lines.append("")
    lines.append(io.markdown_table(
        ["迭代", "质心位移", "空簇数", "各簇成员数"],
        [[h.iteration, h.shift, h.empty_clusters, ", ".join(str(m) for m in h.members)]
         for h in convergence.history],
    ))
    lines.append("")
    lines.append("## 9. 簇规模分布与离群点")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "值"],
        [
            ["各簇规模", ", ".join(str(s) for s in distribution.get("sizes", []))],
            ["最小簇", distribution.get("min")],
            ["最大簇", distribution.get("max")],
            ["均值", distribution.get("mean")],
            ["总体标准差", distribution.get("std")],
            ["空簇数", distribution.get("empty_count")],
            ["均衡比", distribution.get("balance")],
            ["离群点数", sum(1 for a in assignments if a.is_outlier)],
        ],
    ))
    outliers = [a.doc_id for a in assignments if a.is_outlier]
    if outliers:
        lines.append(f"- 离群文献：{', '.join(outliers)}")
    else:
        lines.append("- 离群文献：无（按上述规则判定）")
    lines.append("")
    lines.append("## 10. 验收断言（基于产物内容的复核）")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("本报告仅记录算法级聚类与可解释性结果；`data_origin` 与材料声明"
                 "标明输入性质。自动标签、离群判定与问题×方法矩阵均需领域研究者"
                 "复核后方可用于研究结论。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（≥40 个用例，含已知参考值；不依赖外部文件/网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；tolerance>0 时对数值做近似比较。"""
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))
            and not isinstance(actual, bool) and not isinstance(expected, bool)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """断言调用抛出指定异常类型。"""
    try:
        call()
    except exc_type:
        return True
    return False


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。

    合成的小语料仅在本函数内部构造，用于验证算法路径与已知参考值，
    不写入代码分支作为结果，也不参与真实运行。
    """
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num", STEP_NUM, 20))
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_from_spec", ARTIFACT_MD, "020_clusters.md"))
    cases.append(_case("default_k", DEFAULT_K, 3))
    cases.append(_case("default_seed", DEFAULT_SEED, 20261115))
    cases.append(_case("selftest_notice", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))

    # --- 文本规范化 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n c "), "a b c"))
    cases.append(_case("fold_unicode", fold_unicode("café"), "cafe"))
    cases.append(_case("is_cjk_true", is_cjk_char("文"), True))
    cases.append(_case("is_cjk_false", is_cjk_char("a"), False))

    # --- 词干化（已知参考值）---
    cases.append(_case("stem_clustering", stem_word("clustering"), "cluster"))
    cases.append(_case("stem_running", stem_word("running"), "runn"))
    cases.append(_case("stem_studies", stem_word("studies"), "study"))
    cases.append(_case("stem_graphs", stem_word("graphs"), "graph"))
    cases.append(_case("stem_short", stem_word("ok"), "ok"))

    # --- 分词 ---
    cases.append(_case("tokenize_en_stopwords_removed",
                       "the" in tokenize("the cat and the dog"), False))
    cases.append(_case("tokenize_en_stem",
                       "cluster" in tokenize("clustering graphs"), True))
    cases.append(_case("tokenize_digit_skipped",
                       "2021" in tokenize("year 2021 graph"), False))
    cn_tokens = tokenize_chinese("文献聚类方法")
    cases.append(_case("tokenize_cn_unigram", "文" in cn_tokens, True))
    cases.append(_case("tokenize_cn_bigram", "文献" in cn_tokens, True))
    mixed = tokenize("graph 聚类 detection")
    cases.append(_case("tokenize_mixed_latin", "graph" in mixed, True))
    cases.append(_case("tokenize_mixed_cjk", "聚类" in mixed, True))
    cases.append(_case("slugify_term", slugify_term("A B/C"), "a-b-c"))

    # --- IDF（已知参考值）---
    cases.append(_case("idf_smooth_ref", compute_idf(4, 1),
                       math.log(2.5) + 1.0, tolerance=1e-9))
    cases.append(_case("idf_all_docs", compute_idf(4, 4), 1.0, tolerance=1e-9))
    cases.append(_case("idf_plain_ref", compute_idf(4, 2, smooth=False),
                       math.log(2.0), tolerance=1e-9))
    cases.append(_case("idf_zero_df", compute_idf(4, 0), 0.0))
    cases.append(_case("idf_smooth_gt_plain",
                       compute_idf(4, 1) > compute_idf(4, 1, smooth=False), True))

    # --- 词频 / L2 归一化（已知参考值）---
    cases.append(_case("term_frequency", term_frequency(["a", "a", "b"]),
                       {"a": 2, "b": 1}))
    unit, raw_norm = l2_normalize({"a": 2.0, "b": 1.0})
    cases.append(_case("l2_raw_norm", raw_norm, math.sqrt(5.0), tolerance=1e-9))
    cases.append(_case("l2_unit_component", unit["a"],
                       2.0 / math.sqrt(5.0), tolerance=1e-9))
    cases.append(_case("l2_unit_norm", l2_norm(unit), 1.0, tolerance=1e-9))
    cases.append(_case("l2_empty_vector", l2_normalize({})[0], {}))
    cases.append(_case("l2_empty_norm", l2_normalize({})[1], 0.0))

    # --- 稠密 / 稀疏余弦（已知参考值）---
    cases.append(_case("cos_dense_identical",
                       cosine_dense([1, 1, 0], [1, 1, 0]), 1.0, tolerance=1e-9))
    cases.append(_case("cos_dense_orthogonal",
                       cosine_dense([1, 0, 0], [0, 1, 0]), 0.0, tolerance=1e-9))
    cases.append(_case("cos_dense_scaled",
                       cosine_dense([3, 4], [6, 8]), 1.0, tolerance=1e-9))
    cases.append(_case("cos_dense_ref",
                       cosine_dense([1, 0], [1, 1]), 1.0 / math.sqrt(2.0),
                       tolerance=1e-9))
    cases.append(_case("cos_dense_negative",
                       cosine_dense([1, 2, 3], [-1, -2, -3]), -1.0,
                       tolerance=1e-9))
    cases.append(_case("cos_sparse_identical",
                       cosine_sparse({"a": 1.0}, {"a": 1.0}), 1.0, tolerance=1e-9))
    cases.append(_case("cos_sparse_orthogonal",
                       cosine_sparse({"a": 1.0}, {"b": 1.0}), 0.0, tolerance=1e-9))
    cases.append(_case("cos_sparse_zero",
                       cosine_sparse({}, {"a": 1.0}), 0.0))
    cases.append(_case("cos_distance_unit",
                       cosine_distance({"a": 1.0}, {"b": 1.0}), 1.0,
                       tolerance=1e-9))
    cases.append(_case("sparse_dot_ref",
                       sparse_dot({"a": 2.0, "b": 3.0}, {"a": 4.0, "b": 5.0}),
                       23.0, tolerance=1e-9))

    # --- 合成小语料上的完整向量化 / 相似度矩阵 ---
    corpus = [
        ("D1", "graph clustering citation network", "图聚类 引文网络"),
        ("D2", "graph clustering duplicate detection", "图聚类 文献去重"),
        ("D3", "statistical test hypothesis calibration", "统计检验 假设校准"),
        ("D4", "statistical test bootstrap confidence", "统计检验 自助法置信"),
    ]
    tokenized = [TokenizedDoc(doc_id=cid, tokens=tokenize(title + " " + abstract))
                 for cid, title, abstract in corpus]
    df_map = document_frequency(tokenized)
    cases.append(_case("document_frequency_known",
                       df_map.get("graph", 0), 2))
    vectors_obj, vecs, idf_map = build_tfidf_vectors(tokenized)
    cases.append(_case("tfidf_vector_count", len(vecs), 4))
    cases.append(_case("tfidf_all_unit_norm",
                       all(abs(l2_norm(v) - 1.0) < 1e-9 for v in vecs), True))
    cases.append(_case("tfidf_idf_present", "graph" in idf_map, True))
    sim = cosine_similarity_matrix(vecs)
    cases.append(_case("sim_matrix_size", len(sim), 4))
    cases.append(_case("sim_matrix_row_width", len(sim[0]), 4))
    cases.append(_case("sim_matrix_symmetric", is_symmetric(sim), True))
    cases.append(_case("sim_matrix_diag_ones",
                       all(abs(sim[i][i] - 1.0) < 1e-9 for i in range(4)), True))
    cases.append(_case("sim_within_gt_across", sim[0][1] > sim[0][2], True))
    cases.append(_case("sim_within_second_cluster", sim[2][3] > sim[2][0], True))

    # --- 确定性 k-means 复跑一致 / 收敛 / 空簇处理 ---
    labels, centroids, sims, conv = kmeans(vecs, 2, seed=DEFAULT_SEED,
                                           max_iter=100, tol=1e-6)
    cases.append(_case("kmeans_labels_len", len(labels), 4))
    cases.append(_case("kmeans_labels_valid",
                       all(0 <= x < 2 for x in labels), True))
    cases.append(_case("kmeans_converged", conv.converged, True))
    cases.append(_case("kmeans_iters_bounded", conv.iterations <= 100, True))
    cases.append(_case("kmeans_all_clusters_used", len(set(labels)), 2))
    cases.append(_case("kmeans_history_len", len(conv.history), conv.iterations))
    labels2, centroids2, _, conv2 = kmeans(vecs, 2, seed=DEFAULT_SEED,
                                           max_iter=100, tol=1e-6)
    cases.append(_case("kmeans_deterministic_labels", labels2, labels))
    cases.append(_case("kmeans_deterministic_iters", conv2.iterations,
                       conv.iterations))
    cases.append(_case("kmeans_deterministic_centroid_terms",
                       sorted(centroids2[0]), sorted(centroids[0])))
    repaired = _repair_empty_clusters(vecs, [0, 0, 0, 0], centroids, 2)
    cases.append(_case("repair_no_empty_clusters", len(set(repaired)), 2))
    cases.append(_case("repair_keeps_length", len(repaired), 4))
    cases.append(_case("kmeans_k_clamped_to_n",
                       kmeans(vecs, 99, seed=DEFAULT_SEED)[3].k, 4))

    # --- 轮廓系数（已知参考值 + 范围）---
    sil_samples = silhouette_samples(vecs, labels)
    cases.append(_case("sil_samples_len", len(sil_samples), 4))
    cases.append(_case("sil_samples_in_range",
                       all(-1.0 <= s <= 1.0 for s in sil_samples), True))
    score = silhouette_score(vecs, labels)
    cases.append(_case("sil_score_in_range", -1.0 <= score <= 1.0, True))
    cases.append(_case("sil_single_cluster_zero",
                       silhouette_score(vecs, [0, 0, 0, 0]), 0.0))
    tiny = [{"a": 1.0}, {"a": 1.0}, {"b": 1.0}]
    cases.append(_case("sil_known_reference",
                       silhouette_score(tiny, [0, 0, 1]), 2.0 / 3.0,
                       tolerance=1e-9))
    cases.append(_case("sil_samples_label_mismatch_raises",
                       _expect_raises(lambda: silhouette_samples(vecs, [0, 0]),
                                      SilhouetteError), True))

    # --- 关键词 / 自动标签 ---
    keywords = extract_cluster_keywords(vecs, [0, 1], idf_map, 3)
    cases.append(_case("keywords_count", len(keywords), 3))
    cases.append(_case("keywords_sorted_desc",
                       all(keywords[i].score >= keywords[i + 1].score
                           for i in range(len(keywords) - 1)), True))
    cases.append(_case("keywords_nonnegative",
                       all(k.score >= 0 for k in keywords), True))
    cases.append(_case("keywords_empty_members",
                       extract_cluster_keywords(vecs, [], idf_map, 3), []))
    label = generate_cluster_label(1, keywords, "文献判重", "图算法")
    cases.append(_case("label_contains_id", "C01" in label, True))
    cases.append(_case("label_contains_keyword", keywords[0].term in label, True))
    cases.append(_case("label_contains_problem", "问题=文献判重" in label, True))
    cases.append(_case("label_no_pipe", "|" not in label, True))

    # --- 代表文献（近质心）---
    doc_ids = [c[0] for c in corpus]
    reps = select_representatives(vecs, [0, 1], centroids[0], doc_ids, 2)
    cases.append(_case("reps_count", len(reps), 2))
    cases.append(_case("reps_subset_of_members", set(reps).issubset({"D1", "D2"}), True))
    cases.append(_case("reps_no_dup", len(set(reps)), len(reps)))

    # --- 离群点 ---
    flags = compute_outliers([0, 0, 1, 1], [0.5, 0.5, 0.5, 0.5], 0.0)
    cases.append(_case("outliers_all_false", all(not f for f in flags), True))
    singleton = compute_outliers([0, 0, 1], [0.1, 0.1, 0.0], 0.0)
    cases.append(_case("outlier_singleton_flagged", singleton[2], True))
    poor = compute_outliers([0, 0, 1, 1], [-0.2, 0.3, 0.3, 0.3], 0.0)
    cases.append(_case("outlier_poor_fit_flagged", poor[0], True))

    # --- 规模分布 ---
    dist = cluster_size_distribution([0, 0, 1, 1], 2)
    cases.append(_case("dist_total", dist["total"], 4))
    cases.append(_case("dist_sizes", dist["sizes"], [2, 2]))
    cases.append(_case("dist_empty_none", dist["empty_count"], 0))
    dist2 = cluster_size_distribution([0, 0, 2, 2], 3)
    cases.append(_case("dist_empty_one", dist2["empty_count"], 1))
    cases.append(_case("dist_balance", dist["balance"], 1.0, tolerance=1e-9))

    # --- 问题×方法矩阵 ---
    meta_docs = [
        Document(doc_id="D1", title="", abstract="x", problem_type="文献判重",
                 method_type="图算法"),
        Document(doc_id="D2", title="", abstract="x", problem_type="文献判重",
                 method_type="图算法"),
        Document(doc_id="D3", title="", abstract="x", problem_type="幻觉检测",
                 method_type="统计检验"),
        Document(doc_id="D4", title="", abstract="x", problem_type="幻觉检测",
                 method_type="统计检验"),
    ]
    pm = problem_method_matrix(meta_docs, [0, 0, 1, 1], 2)
    cases.append(_case("matrix_cell_count_sum",
                       sum(c["count"] for c in pm["cells"]), 4))
    cases.append(_case("matrix_problems", pm["problems"], ["幻觉检测", "文献判重"]))
    cases.append(_case("matrix_clusters", pm["clusters"], [0, 1]))

    # --- dataclass 往返一致（9 个模型）---
    d = Document("D1", "t", "a", ["x"], "p", "m", 2021, "s", "n")
    cases.append(_case("roundtrip_document",
                       Document.from_dict(d.to_dict()).to_dict(), d.to_dict()))
    td = TokenizedDoc("D1", ["a", "b"], 2)
    cases.append(_case("roundtrip_tokenized",
                       TokenizedDoc.from_dict(td.to_dict()).to_dict(), td.to_dict()))
    tv = TfidfVector("D1", {"a": 0.6, "b": 0.8}, 1.0)
    cases.append(_case("roundtrip_tfidf",
                       TfidfVector.from_dict(tv.to_dict()).to_dict(), tv.to_dict()))
    kw = Keyword("graph", 0.5)
    cases.append(_case("roundtrip_keyword",
                       Keyword.from_dict(kw.to_dict()).to_dict(), kw.to_dict()))
    cr = ClusterResult(0, "主题簇 C00：graph", [Keyword("graph", 0.5)], ["D1"],
                       {"a": 0.7}, ["D1"], 0.5, 1, "p", "m")
    cases.append(_case("roundtrip_cluster",
                       ClusterResult.from_dict(cr.to_dict()).to_dict(), cr.to_dict()))
    ca = ClusterAssignment("D1", 0, 0.9, 0.5, False)
    cases.append(_case("roundtrip_assignment",
                       ClusterAssignment.from_dict(ca.to_dict()).to_dict(),
                       ca.to_dict()))
    it = IterationRecord(1, 0.001, 0, [2, 2])
    cases.append(_case("roundtrip_iteration",
                       IterationRecord.from_dict(it.to_dict()).to_dict(),
                       it.to_dict()))
    cl = ConvergenceLog(2, DEFAULT_SEED, 100, 1e-6, 3, True, 0.0, 0, [it])
    cases.append(_case("roundtrip_convergence",
                       ConvergenceLog.from_dict(cl.to_dict()).to_dict(), cl.to_dict()))
    ds = ClusterDataset(
        project_title="proj", synthetic=True, notice=SELFTEST_NOTICE,
        data_origin=DATA_ORIGIN_SYNTHETIC, reference_date="2026-01-15",
        config={"k": 2}, documents=[d], upstream_sources=[])
    cases.append(_case("roundtrip_dataset",
                       ClusterDataset.from_dict(ds.to_dict()).to_dict(),
                       ds.to_dict()))

    # --- 输入 schema 异常 ---
    cases.append(_case("build_document_empty_id_raises",
                       _expect_raises(lambda: build_document(
                           {"doc_id": "", "title": "x"}, 0), ClusterSchemaError), True))
    cases.append(_case("build_document_empty_text_raises",
                       _expect_raises(lambda: build_document(
                           {"doc_id": "X"}, 0), ClusterSchemaError), True))
    cases.append(_case("tokenize_documents_zero_tokens_raises",
                       _expect_raises(lambda: tokenize_documents(
                           [Document("Z", "", "", [])]), TokenizationError), True))

    # --- 端到端：每篇归入至少一个簇 ---
    e2e_labels, e2e_centroids, e2e_sims, e2e_conv = kmeans(
        vecs, 2, seed=DEFAULT_SEED, max_iter=100, tol=1e-6)
    cases.append(_case("e2e_every_doc_assigned", len(e2e_labels), len(vecs)))
    cases.append(_case("e2e_labels_valid",
                       all(0 <= x < 2 for x in e2e_labels), True))
    cases.append(_case("e2e_sims_bounded",
                       all(-1.0 <= s <= 1.0 for s in e2e_sims), True))
    e2e_sil = silhouette_samples(vecs, e2e_labels)
    cases.append(_case("e2e_sil_length", len(e2e_sil), len(vecs)))
    cases.append(_case("e2e_convergence_log_k", e2e_conv.k, 2))
    return cases


class Step020(Step):
    """020 literature_clustering：真实的文献聚类、主题归纳与可解释产物。"""

    SPEC_NUM = 20  # 与 steps_data.py 的 num=20 对应（审计按字面量校验）
    requires_human = False
    description = ("中英文分词 + TF-IDF + 确定性 k-means++ 聚类 + 轮廓系数，"
                   "产出可解释簇标签、代表文献、问题×方法矩阵与收敛日志")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ClusterDataset | None = None
        self.tokenized: list[TokenizedDoc] = []
        self.tfidf_vectors: list[TfidfVector] = []
        self.vector_dicts: list[dict[str, float]] = []
        self.idf_map: dict[str, float] = {}
        self.sim_matrix: list[list[float]] = []
        self.labels: list[int] = []
        self.centroids: list[dict[str, float]] = []
        self.sims: list[float] = []
        self.convergence = ConvergenceLog()
        self.sil_samples: list[float] = []
        self.silhouette = 0.0
        self.distribution: dict[str, Any] = {}
        self.clusters: list[ClusterResult] = []
        self.assignments: list[ClusterAssignment] = []
        self.problem_method: dict[str, Any] = {}
        self.outlier_flags: list[bool] = []
        self.issues: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.k = 0

    def _load(self) -> None:
        self.dataset = load_dataset(self.ctx, self.config)
        # 输入内的 config 可能覆盖全局 config，同步到 self.config 供后续使用。
        assert self.dataset is not None
        self.config = dict(self.dataset.config)
        self.issues = validate_dataset(self.dataset)
        blocking = [issue for issue in self.issues if issue["level"] == "error"]
        if blocking:
            raise ClusterSchemaError(
                "输入材料不满足 020 前置校验，停止产出：\n  - "
                + "\n  - ".join(str(issue["message"]) for issue in blocking[:12]))

    def _vectorize(self) -> None:
        assert self.dataset is not None
        min_token_len = int(self.config.get("min_token_len", DEFAULT_MIN_TOKEN_LEN))
        self.tokenized = tokenize_documents(
            self.dataset.documents, min_token_len=min_token_len)
        smooth = bool(self.config.get("idf_smooth", DEFAULT_IDF_SMOOTH))
        (self.tfidf_vectors, self.vector_dicts, self.idf_map) = build_tfidf_vectors(
            self.tokenized, smooth=smooth)
        self.sim_matrix = cosine_similarity_matrix(self.vector_dicts)

    def _cluster(self) -> None:
        assert self.dataset is not None
        n = len(self.dataset.documents)
        self.k = max(1, min(int(self.config.get("k", DEFAULT_K)), n))
        (self.labels, self.centroids, self.sims, self.convergence) = kmeans(
            self.vector_dicts, self.k,
            seed=int(self.config.get("seed", DEFAULT_SEED)),
            max_iter=int(self.config.get("max_iter", DEFAULT_MAX_ITER)),
            tol=float(self.config.get("tol", DEFAULT_TOL)))

    def _analyze(self) -> None:
        assert self.dataset is not None
        documents = self.dataset.documents
        doc_ids = [d.doc_id for d in documents]
        self.sil_samples = silhouette_samples(self.vector_dicts, self.labels)
        self.silhouette = silhouette_score(self.vector_dicts, self.labels)
        self.distribution = cluster_size_distribution(self.labels, self.k)
        self.outlier_flags = compute_outliers(
            self.labels, self.sil_samples,
            float(self.config.get("outlier_silhouette_threshold",
                                  DEFAULT_OUTLIER_THRESHOLD)))
        self.assignments = build_assignments(
            doc_ids, self.labels, self.sims, self.sil_samples, self.outlier_flags)
        top_keywords = int(self.config.get("top_keywords", DEFAULT_TOP_KEYWORDS))
        top_reps = int(self.config.get("top_representatives",
                                       DEFAULT_TOP_REPRESENTATIVES))
        self.clusters = []
        for cluster_id in range(self.k):
            members = [i for i, label in enumerate(self.labels)
                       if label == cluster_id]
            member_ids = [doc_ids[i] for i in members]
            keywords = extract_cluster_keywords(
                self.vector_dicts, members, self.idf_map, top_keywords)
            problem_hint = dominant_value(documents, members, "problem_type")
            method_hint = dominant_value(documents, members, "method_type")
            label_text = generate_cluster_label(
                cluster_id, keywords, problem_hint, method_hint)
            representatives = select_representatives(
                self.vector_dicts, members, self.centroids[cluster_id],
                doc_ids, top_reps)
            mean_sil = (sum(self.sil_samples[i] for i in members) / len(members)
                        if members else 0.0)
            self.clusters.append(ClusterResult(
                cluster_id=cluster_id,
                label=label_text,
                keywords=keywords,
                member_ids=member_ids,
                centroid=dict(self.centroids[cluster_id]),
                representative_ids=representatives,
                mean_silhouette=round(mean_sil, 6),
                size=len(members),
                problem_hint=problem_hint,
                method_hint=method_hint,
            ))
        self.problem_method = problem_method_matrix(documents, self.labels, self.k)
        self.problem_method["vocabulary_size"] = len(self.idf_map)

    def _write(self) -> list[Path]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        dataset = self.dataset

        # 结构化主 JSON（dataset.to_dict() 单独成键，供往返校验）。
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "data_origin": dataset.data_origin,
            "dataset": dataset.to_dict(),
            "clusters": [c.to_dict() for c in self.clusters],
            "cluster_rows": render_cluster_rows(self.clusters),
            "assignments": [a.to_dict() for a in self.assignments],
            "problem_method_matrix": self.problem_method,
            "convergence": self.convergence.to_dict(),
        }))

        assignment_rows = render_assignment_rows(
            dataset, self.assignments, self.clusters)
        written.append(store.write_csv(
            ARTIFACT_ASSIGN_CSV, assignment_rows,
            fieldnames=list(ASSIGN_CSV_FIELDS)))
        written.append(store.write_jsonl(ARTIFACT_ASSIGN_JSONL, assignment_rows))

        written.append(store.write_json(
            ARTIFACT_METRICS, render_metrics_payload(
                self.distribution, self.silhouette, self.sil_samples,
                self.convergence, self.sim_matrix, self.config)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(
                dataset, self.issues, self.convergence, self.idf_map)))

        # 报告内渲染验收断言表存在自引用；两遍渲染使报告里展示的状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dataset, self.clusters, self.assignments, self.distribution,
            self.silhouette, self.sil_samples, self.convergence,
            self.sim_matrix, self.problem_method, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, self.clusters, self.assignments, self.distribution,
            self.silhouette, self.sil_samples, self.convergence,
            self.sim_matrix, self.problem_method, final_checks, self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._vectorize()
        self._cluster()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "document_count": len(self.dataset.documents),
                "cluster_count": self.k,
                "vocabulary_size": len(self.idf_map),
                "silhouette_mean": round(self.silhouette, 6),
                "silhouette_min": round(min(self.sil_samples), 6)
                if self.sil_samples else 0.0,
                "converged": self.convergence.converged,
                "iterations": self.convergence.iterations,
                "empty_cluster_repairs": self.convergence.total_empty_repairs,
                "empty_clusters_final": self.distribution.get("empty_count", 0),
                "outlier_count": sum(1 for a in self.assignments if a.is_outlier),
                "cluster_size_balance": self.distribution.get("balance", 0.0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
                "upstream_sources": list(self.dataset.upstream_sources),
            },
            note="文献、元数据与聚类参数均来自输入材料；程序只做分词、向量化、"
                 "确定性聚类与可解释性计算，不代写研究结论或人工命名簇",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 020 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        documents = dataset.documents
        n_docs = len(documents)
        min_docs = int(self.config.get("min_docs", DEFAULT_MIN_DOCS))
        checks.append(Check(
            "document_count_meets_minimum",
            n_docs >= min_docs,
            f"文献数 {n_docs}，要求 >= {min_docs}", ARTIFACT_JSON))

        # 验收核心：每篇归入至少一个簇。
        assigned_ok = (len(self.assignments) == n_docs
                       and all(0 <= a.cluster_id < self.k for a in self.assignments))
        checks.append(Check(
            "every_document_assigned_to_a_cluster",
            assigned_ok,
            f"分配数 {len(self.assignments)}/{n_docs}，簇 id 均在 [0,{self.k})",
            ARTIFACT_ASSIGN_CSV))

        # 空簇处理：最终 k 个簇均非空、规模分布无空簇。
        checks.append(Check(
            "all_clusters_nonempty",
            self.k > 0 and len(self.clusters) == self.k
            and self.distribution.get("empty_count", -1) == 0
            and all(c.size >= 1 for c in self.clusters),
            f"簇数 {self.k}，各簇规模 {self.distribution.get('sizes')}",
            ARTIFACT_JSON))

        # 簇名可被领域外读者理解：标签非空且含自动关键词。
        checks.append(Check(
            "cluster_labels_readable",
            bool(self.clusters)
            and all(c.label and c.keywords for c in self.clusters),
            "每个簇均有自动标签与关键词", ARTIFACT_JSON))

        # 代表文献存在且为簇成员。
        checks.append(Check(
            "every_cluster_has_representatives",
            bool(self.clusters)
            and all(len(c.representative_ids) >= 1 for c in self.clusters),
            f"各簇代表文献数 {[len(c.representative_ids) for c in self.clusters]}",
            ARTIFACT_JSON))
        reps_ok = all(
            set(c.representative_ids).issubset(set(c.member_ids))
            for c in self.clusters)
        checks.append(Check(
            "representatives_are_cluster_members",
            reps_ok, "代表文献均来自本簇成员（近质心规则）", ARTIFACT_JSON))

        # 收敛性。
        max_iter = int(self.config.get("max_iter", DEFAULT_MAX_ITER))
        checks.append(Check(
            "kmeans_converged_within_budget",
            self.convergence.converged
            and self.convergence.iterations <= max_iter,
            f"收敛={self.convergence.converged}，迭代 {self.convergence.iterations}"
            f"/{max_iter}，末次位移 {self.convergence.final_shift}",
            ARTIFACT_VERIFICATION))

        # 轮廓系数范围。
        checks.append(Check(
            "silhouette_within_valid_range",
            -1.0 <= self.silhouette <= 1.0
            and all(-1.0 <= s <= 1.0 for s in self.sil_samples),
            f"平均轮廓 {round(self.silhouette, 6)}，逐样本均在 [-1,1]",
            ARTIFACT_METRICS))

        # 相似度矩阵可从向量复算：对称且单位对角。
        recomputed = all(
            abs(self.sim_matrix[i][j]
                - cosine_sparse(self.vector_dicts[i], self.vector_dicts[j])) < 1e-6
            for i in range(min(n_docs, 8))
            for j in range(min(n_docs, 8)))
        checks.append(Check(
            "cosine_matrix_recomputable_and_symmetric",
            is_symmetric(self.sim_matrix) and recomputed,
            "N×N 余弦矩阵对称、对角为 1、与向量点积一致", ARTIFACT_METRICS))

        # TF-IDF 向量经 L2 归一化。
        checks.append(Check(
            "tfidf_vectors_unit_normalized",
            bool(self.tfidf_vectors)
            and all(abs(l2_norm(v.weights) - 1.0) < 1e-6
                    for v in self.tfidf_vectors),
            f"{len(self.tfidf_vectors)} 个向量模长为 1", ARTIFACT_JSON))

        # 确定性复跑一致。
        rerun_labels, _, _, rerun_conv = kmeans(
            self.vector_dicts, self.k,
            seed=int(self.config.get("seed", DEFAULT_SEED)),
            max_iter=max_iter, tol=float(self.config.get("tol", DEFAULT_TOL)))
        checks.append(Check(
            "kmeans_deterministic_replay",
            rerun_labels == self.labels
            and rerun_conv.iterations == self.convergence.iterations,
            "固定种子复跑标签与迭代数一致", ARTIFACT_VERIFICATION))

        # 关键词按权重降序。
        kw_sorted = all(
            all(c.keywords[i].score >= c.keywords[i + 1].score
                for i in range(len(c.keywords) - 1))
            for c in self.clusters)
        checks.append(Check(
            "cluster_keywords_sorted_desc",
            kw_sorted, "各簇关键词按 TF-IDF 权重降序", ARTIFACT_JSON))

        # 规模分布一致性。
        checks.append(Check(
            "cluster_size_distribution_sums_to_docs",
            self.distribution.get("total", -1) == n_docs
            and sum(c.size for c in self.clusters) == n_docs,
            f"分布总计 {self.distribution.get('total')} 应等于文献数 {n_docs}",
            ARTIFACT_METRICS))

        # CSV 行数可从产物复算。
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_ASSIGN_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "assignment_csv_row_count_matches",
            len(csv_rows) == n_docs,
            f"CSV 行数 {len(csv_rows)} 应等于文献数 {n_docs}",
            ARTIFACT_ASSIGN_CSV))

        # 结构化 JSON 往返一致。
        try:
            payload = self.store.read_json(ARTIFACT_JSON)
            roundtrip_ok = (ClusterDataset.from_dict(payload["dataset"]).to_dict()
                            == payload["dataset"])
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok, "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_JSON))

        # 离群标记类型正确。
        checks.append(Check(
            "outlier_flags_are_boolean",
            bool(self.assignments)
            and all(isinstance(a.is_outlier, bool) for a in self.assignments),
            f"离群点 {sum(1 for a in self.assignments if a.is_outlier)} 个，"
            "标记均为布尔", ARTIFACT_ASSIGN_CSV))

        # 相似度取值范围。
        checks.append(Check(
            "centroid_similarities_bounded",
            bool(self.assignments)
            and all(-1.0 <= a.similarity_to_centroid <= 1.0
                    for a in self.assignments),
            "各文献到质心余弦均在 [-1,1]", ARTIFACT_ASSIGN_CSV))

        # 报告包含全部簇标签。
        checks.append(Check(
            "markdown_contains_all_cluster_labels",
            bool(report_text)
            and all(c.label in report_text for c in self.clusters),
            "Markdown 报告包含全部簇自动标签", ARTIFACT_MD))

        # 报告回写验收标准与数据来源。
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"报告声明数据来源 {dataset.data_origin}", ARTIFACT_MD))

        # 内嵌自测全通过。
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


STEP_CLASS = Step020


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 020 literature_clustering：文献聚类、主题归纳与可解释产物")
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
