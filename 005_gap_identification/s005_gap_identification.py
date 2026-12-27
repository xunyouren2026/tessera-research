# -*- coding: utf-8 -*-
"""步骤 005/100 · gap_identification（三类研究缺口归纳）。

规格（唯一真实来源：项目根 steps_data.py 的 num=5 条目，本模块不复制假规格）：
    职责  : 归纳三类 gap：没人做过/做过有缺陷/新场景未验证
    输入  : 004 文献矩阵（本实现以结构化录入材料承载文献池与 gap 候选）
    输出  : gap 清单（类型+支撑文献+理由）
    产物  : outputs/005_gap_list.json
    验收  : 每条 gap 有支撑文献或明确的空白论证；三类中至少覆盖两类

本模块做的是一件真实、有限、可验证的软件工作：**把"gap 候选 + 文献池 +
类型声明 + 支撑文献 + 空白论证"变成可分类、可绑定、可复算、带溯源、
带程序化验收的结构化缺口清单**。所有 gap 陈述、支撑文献标识、空白论证
都来自录入材料，程序只做分类、校验、统计与渲染，不替研究者发明缺口。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出研究缺口；gap 的 statement、类型声明、支撑文献、
      空白论证必须来自 ``selftest_inputs/005_input.json``（自检）或
      ``inputs/005_input.json``（真实），缺输入即由框架抛 EvidenceError 阻塞。
    * 不把"类型被归类"说成"缺口已被实证确认"。分类只是规则引擎的归一，
      报告显式写出核验层级与分类依据。
    * 不把"标识符格式合法"说成"文献已查证"。本步骤只做标识符存在性绑定：
      支撑文献标识必须能在文献池里找到对应条目，悬空引用会被如实列出。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

真实实现的算法（全部在本文件内联，仅用标准库）：
    * gap 类型分类规则引擎：中英文别名归一 + statement 特征词评分 + 声明/
      建议一致性标注；
    * 证据条目绑定与标识符校验：文献 id 规范化/格式校验、支撑引用绑定、
      悬空引用检测；
    * 空白论证充分性检查：长度、缺口否定词、依据信号、文献引用、
      与 gap 陈述的词元重合，多信号加权评分；
    * 类别覆盖度计算：三类分布、覆盖类数、覆盖比例、Shannon 熵与归一熵；
    * gap 与支撑文献的多对多关系：二部索引、gap/ref 度数、分摊权重与
      文献支撑强度；
    * 重复/矛盾检测：gap id 重复、陈述相似度判重、跨类引用张力、
      高置信无证据冲突；
    * 多格式渲染：主产物 JSON、Markdown 报告、CSV 明细、JSONL 关系、
      指标/核验/自测记录。

可独立运行：
    python 005_gap_identification/s005_gap_identification.py --self-test
    python 005_gap_identification/s005_gap_identification.py --list-tests
    python 005_gap_identification/s005_gap_identification.py --selftest
    python -m research_agent run 005 --selftest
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
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（005_gap_identification/），不是 Python 包。
# 加入项目根，使独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 5
SLUG = "gap_identification"

ARTIFACT_JSON = "005_gap_list.json"
ARTIFACT_REPORT_MD = "005_gap_report.md"
ARTIFACT_GAP_CSV = "005_gap_rows.csv"
ARTIFACT_LINK_JSONL = "005_evidence_links.jsonl"
ARTIFACT_METRICS_JSON = "005_metrics.json"
ARTIFACT_VERIFICATION = "005_verification.json"
ARTIFACT_SELFTEST = "005_self_test.json"

INPUT_NAME = "005_input"
UPSTREAM_STEP = 4

# 三类 gap 的规范标识与展示名。
GAP_TYPE_UNEXPLORED = "unexplored"
GAP_TYPE_FLAWED = "flawed"
GAP_TYPE_NEW_SCENARIO = "new_scenario"
GAP_TYPES: tuple[str, str, str] = (
    GAP_TYPE_UNEXPLORED, GAP_TYPE_FLAWED, GAP_TYPE_NEW_SCENARIO,
)
GAP_TYPE_SET = frozenset(GAP_TYPES)
GAP_TYPE_LABELS = {
    GAP_TYPE_UNEXPLORED: "没人做过",
    GAP_TYPE_FLAWED: "做过有缺陷",
    GAP_TYPE_NEW_SCENARIO: "新场景未验证",
}

# 中英文别名到规范类型的映射。键统一为「去空白 + 纯 ASCII 时小写」。
_GAP_TYPE_ALIAS_PAIRS: tuple[tuple[str, str], ...] = (
    ("unexplored", GAP_TYPE_UNEXPLORED), ("no_prior", GAP_TYPE_UNEXPLORED),
    ("nobody", GAP_TYPE_UNEXPLORED), ("none", GAP_TYPE_UNEXPLORED),
    ("gap", GAP_TYPE_UNEXPLORED), ("novel", GAP_TYPE_UNEXPLORED),
    ("没人做过", GAP_TYPE_UNEXPLORED), ("尚无人做", GAP_TYPE_UNEXPLORED),
    ("未探索", GAP_TYPE_UNEXPLORED), ("无人研究", GAP_TYPE_UNEXPLORED),
    ("研究空白", GAP_TYPE_UNEXPLORED), ("空白", GAP_TYPE_UNEXPLORED),
    ("flawed", GAP_TYPE_FLAWED), ("defective", GAP_TYPE_FLAWED),
    ("limitation", GAP_TYPE_FLAWED), ("limited", GAP_TYPE_FLAWED),
    ("weakness", GAP_TYPE_FLAWED), ("有缺陷", GAP_TYPE_FLAWED),
    ("做过有缺陷", GAP_TYPE_FLAWED), ("存在缺陷", GAP_TYPE_FLAWED),
    ("方法有缺陷", GAP_TYPE_FLAWED), ("不足", GAP_TYPE_FLAWED),
    ("new_scenario", GAP_TYPE_NEW_SCENARIO),
    ("new_context", GAP_TYPE_NEW_SCENARIO),
    ("unverified", GAP_TYPE_NEW_SCENARIO), ("unvalidated", GAP_TYPE_NEW_SCENARIO),
    ("transfer", GAP_TYPE_NEW_SCENARIO), ("generalization", GAP_TYPE_NEW_SCENARIO),
    ("新场景", GAP_TYPE_NEW_SCENARIO), ("新场景未验证", GAP_TYPE_NEW_SCENARIO),
    ("未验证场景", GAP_TYPE_NEW_SCENARIO), ("迁移", GAP_TYPE_NEW_SCENARIO),
    ("泛化", GAP_TYPE_NEW_SCENARIO),
)


def _alias_key(raw: str) -> str:
    """别名表键：折叠空白；纯 ASCII 串小写，含非 ASCII 时保留原样。"""
    text = " ".join(str(raw).split())
    return text.lower() if text.isascii() else text


GAP_TYPE_ALIASES: dict[str, str] = {
    _alias_key(alias): canonical for alias, canonical in _GAP_TYPE_ALIAS_PAIRS
}
for _canonical in GAP_TYPES:
    GAP_TYPE_ALIASES.setdefault(_alias_key(_canonical), _canonical)

# 每类的 statement 特征词（规则引擎的判定依据，不是研究结论）。
TYPE_FEATURE_TERMS: dict[str, tuple[str, ...]] = {
    GAP_TYPE_UNEXPLORED: (
        "尚缺", "缺乏", "未见", "尚无", "没有", "空白", "未覆盖", "无人",
        "首次", "未涉及", "鲜有", "少见", "研究不足", "尚无研究",
    ),
    GAP_TYPE_FLAWED: (
        "局限", "缺陷", "不足", "主观", "偏差", "依赖", "未量化", "不一致",
        "规模较小", "假设过强", "缺乏一致性", "未被量化", "未被评估", "不稳定",
    ),
    GAP_TYPE_NEW_SCENARIO: (
        "新场景", "跨领域", "多智能体", "非英文", "迁移", "泛化", "尚未验证",
        "新条件", "其他领域", "未在", "新设置", "跨库",
    ),
}

# 空白论证充分性的信号词表。
BLANK_NEGATION_TERMS: tuple[str, ...] = (
    "未", "无", "缺", "尚", "没有", "不存在", "不足", "缺乏", "有限",
    "空白", "尚未", "鲜有", "少见", "未被", "未公开", "缺少",
)
BLANK_BASIS_TERMS: tuple[str, ...] = (
    "研究", "方法", "评测", "基准", "协议", "数据集", "实验", "评估",
    "工作", "现有", "已有", "文献", "指标", "基线", "设置", "标注",
)
BLANK_CITATION_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9._-]*\d[A-Za-z0-9._-]*\b")

# 置信度枚举与权重。
CONFIDENCE_LEVELS = frozenset({"high", "medium", "low"})
CONFIDENCE_WEIGHTS = {"high": 1.0, "medium": 0.6, "low": 0.3}

# 方法学阈值：均可通过 ctx.config_value(key, default) 覆盖。
MIN_TYPE_COVERAGE = 2
DEFAULT_MIN_STATEMENT_CHARS = 8
DEFAULT_MIN_BLANK_CHARS = 12
DEFAULT_BLANK_SCORE_THRESHOLD = 0.5
DEFAULT_DUPLICATE_SIMILARITY = 0.85
DEFAULT_MIN_SUPPORT_REFS = 1

# 空白论证评分权重（公开、可复算，总和 1.0）。
BLANK_SCORE_WEIGHTS = {
    "negation": 0.30,
    "basis": 0.25,
    "citation": 0.20,
    "length": 0.15,
    "overlap": 0.10,
}
# gap 证据充分度评分权重（公开、可复算，总和 1.0）。
EVIDENCE_SCORE_WEIGHTS = {
    "support": 0.45,
    "blank": 0.30,
    "confidence": 0.15,
    "density": 0.10,
}

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 文本/标识符正则。
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
REFERENCE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]*$")
INLINE_REF_RE = re.compile(r"\bP\d+\b")
STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "的", "与", "和", "及", "在", "对", "中", "基于", "一个", "其", "了",
})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class GapSchemaError(ValueError):
    """gap 记录或整体清单不符合 schema。"""


class GapClassificationError(ValueError):
    """gap 类型无法归一到三类之一。"""


class EvidenceBindingError(ValueError):
    """支撑文献标识无法绑定或文献池不自洽。"""


class BlankArgumentError(ValueError):
    """空白论证评估输入不合法。"""


class CoverageError(ValueError):
    """类别覆盖度计算输入不合法。"""


class DuplicateConflictError(ValueError):
    """重复/矛盾检测输入不合法。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅用于 CLI 汇总提示）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Reference:
    """文献池中的一条可被引用的文献条目。"""

    ref_id: str = ""
    title: str = ""
    year: int = 0
    venue: str = ""
    doi: str = ""
    source_page: str = ""
    tags: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref_id": self.ref_id,
            "title": self.title,
            "year": int(self.year),
            "venue": self.venue,
            "doi": self.doi,
            "source_page": self.source_page,
            "tags": list(self.tags),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Reference":
        tags = payload.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        return cls(
            ref_id=str(payload.get("ref_id", "")),
            title=str(payload.get("title", "")),
            year=int(payload.get("year", 0) or 0),
            venue=str(payload.get("venue", "")),
            doi=str(payload.get("doi", "")),
            source_page=str(payload.get("source_page", "")),
            tags=[str(t) for t in tags],
            note=str(payload.get("note", "")),
        )


@dataclass
class Gap:
    """一条研究缺口候选；陈述与证据均来自录入材料。"""

    gap_id: str = ""
    raw_type: str = ""
    gap_type: str = ""
    statement: str = ""
    supporting_refs: list[str] = field(default_factory=list)
    blank_argument: str = ""
    confidence: str = "medium"
    rationale: str = ""
    keywords: list[str] = field(default_factory=list)
    classification_source: str = ""
    keyword_scores: dict[str, int] = field(default_factory=dict)
    type_tension: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "raw_type": self.raw_type,
            "gap_type": self.gap_type,
            "statement": self.statement,
            "supporting_refs": list(self.supporting_refs),
            "blank_argument": self.blank_argument,
            "confidence": self.confidence,
            "rationale": self.rationale,
            "keywords": list(self.keywords),
            "classification_source": self.classification_source,
            "keyword_scores": dict(self.keyword_scores),
            "type_tension": bool(self.type_tension),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Gap":
        refs = payload.get("supporting_refs", [])
        if isinstance(refs, str):
            refs = [r.strip() for r in refs.split(",") if r.strip()]
        keywords = payload.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        scores = payload.get("keyword_scores", {})
        return cls(
            gap_id=str(payload.get("gap_id", "")),
            raw_type=str(payload.get("raw_type", "")),
            gap_type=str(payload.get("gap_type", "")),
            statement=str(payload.get("statement", "")),
            supporting_refs=[str(r) for r in refs],
            blank_argument=str(payload.get("blank_argument", "")),
            confidence=str(payload.get("confidence", "medium")),
            rationale=str(payload.get("rationale", "")),
            keywords=[str(k) for k in keywords],
            classification_source=str(payload.get("classification_source", "")),
            keyword_scores={str(k): int(v) for k, v in dict(scores).items()},
            type_tension=bool(payload.get("type_tension", False)),
        )

    @property
    def has_support(self) -> bool:
        return bool(self.supporting_refs)

    @property
    def has_blank(self) -> bool:
        return bool(self.blank_argument.strip())


@dataclass
class EvidenceLink:
    """gap 与支撑文献之间的一条多对多关系边。"""

    gap_id: str = ""
    ref_id: str = ""
    kind: str = "support"
    valid: bool = True
    weight: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "ref_id": self.ref_id,
            "kind": self.kind,
            "valid": bool(self.valid),
            "weight": round(float(self.weight), 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceLink":
        return cls(
            gap_id=str(payload.get("gap_id", "")),
            ref_id=str(payload.get("ref_id", "")),
            kind=str(payload.get("kind", "support")),
            valid=bool(payload.get("valid", True)),
            weight=float(payload.get("weight", 0.0) or 0.0),
        )


@dataclass
class BlankArgumentAssessment:
    """一条空白论证的充分性评估（多信号加权，可复算）。"""

    gap_id: str = ""
    char_length: int = 0
    negation_hits: list[str] = field(default_factory=list)
    basis_hits: list[str] = field(default_factory=list)
    has_citation: bool = False
    statement_overlap: float = 0.0
    score: float = 0.0
    sufficient: bool = False
    missing_signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "char_length": int(self.char_length),
            "negation_hits": list(self.negation_hits),
            "basis_hits": list(self.basis_hits),
            "has_citation": bool(self.has_citation),
            "statement_overlap": round(float(self.statement_overlap), 6),
            "score": round(float(self.score), 6),
            "sufficient": bool(self.sufficient),
            "missing_signals": list(self.missing_signals),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BlankArgumentAssessment":
        return cls(
            gap_id=str(payload.get("gap_id", "")),
            char_length=int(payload.get("char_length", 0) or 0),
            negation_hits=[str(x) for x in payload.get("negation_hits", [])],
            basis_hits=[str(x) for x in payload.get("basis_hits", [])],
            has_citation=bool(payload.get("has_citation", False)),
            statement_overlap=float(payload.get("statement_overlap", 0.0) or 0.0),
            score=float(payload.get("score", 0.0) or 0.0),
            sufficient=bool(payload.get("sufficient", False)),
            missing_signals=[str(x) for x in payload.get("missing_signals", [])],
        )


@dataclass
class CoverageMetrics:
    """三类 gap 的覆盖度与分布均衡度。"""

    type_counts: dict[str, int] = field(default_factory=dict)
    coverage_count: int = 0
    coverage_ratio: float = 0.0
    entropy: float = 0.0
    normalized_entropy: float = 0.0
    min_coverage_met: bool = False
    dominant_type: str = ""
    rare_type: str = ""
    gap_total: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "type_counts": dict(self.type_counts),
            "coverage_count": int(self.coverage_count),
            "coverage_ratio": round(float(self.coverage_ratio), 6),
            "entropy": round(float(self.entropy), 6),
            "normalized_entropy": round(float(self.normalized_entropy), 6),
            "min_coverage_met": bool(self.min_coverage_met),
            "dominant_type": self.dominant_type,
            "rare_type": self.rare_type,
            "gap_total": int(self.gap_total),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageMetrics":
        counts = payload.get("type_counts", {})
        return cls(
            type_counts={str(k): int(v) for k, v in dict(counts).items()},
            coverage_count=int(payload.get("coverage_count", 0) or 0),
            coverage_ratio=float(payload.get("coverage_ratio", 0.0) or 0.0),
            entropy=float(payload.get("entropy", 0.0) or 0.0),
            normalized_entropy=float(payload.get("normalized_entropy", 0.0) or 0.0),
            min_coverage_met=bool(payload.get("min_coverage_met", False)),
            dominant_type=str(payload.get("dominant_type", "")),
            rare_type=str(payload.get("rare_type", "")),
            gap_total=int(payload.get("gap_total", 0) or 0),
        )


@dataclass
class GapDataset:
    """顶层容器：文献池 + gap 候选 + 溯源与配置。"""

    project_title: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    references: list[Reference] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "references": [r.to_dict() for r in self.references],
            "gaps": [g.to_dict() for g in self.gaps],
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GapDataset":
        refs = payload.get("references", [])
        gaps = payload.get("gaps", [])
        return cls(
            project_title=str(payload.get("project_title", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            references=[Reference.from_dict(r) for r in refs],
            gaps=[Gap.from_dict(g) for g in gaps],
            config=dict(payload.get("config", {})),
        )

    @property
    def reference_ids(self) -> list[str]:
        return [r.ref_id for r in self.references]


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（真实实现，供分类/判重/词元重叠复用）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text if text is not None else "").split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解并去掉组合符号，用于跨写法比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text: Any) -> str:
    """比较用规范串：Unicode 折叠 -> 小写 -> 标点转空格 -> 折叠空白。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    return " ".join(folded.split())


def tokenize(text: Any) -> list[str]:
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


def normalize_title(text: Any) -> str:
    """标题指纹预处理：去停用词后按字典序排序词元。"""
    tokens = [t for t in WORD_PATTERN.findall(fold_unicode(text).lower().translate(PUNCTUATION_TABLE))
              if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


def slugify(text: Any, *, max_length: int = 48) -> str:
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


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
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def jaro_similarity(left: Any, right: Any) -> float:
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
    jaro = jaro_similarity(left, right)
    prefix = 0
    for x, y in zip(str(left)[:4], str(right)[:4]):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: Any, right: Any) -> float:
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def title_fingerprint(text: Any) -> str:
    """FNV-1a 64 位指纹，用于稳定判重键。"""
    normalized = normalize_title(text)
    h = 0xCBF29CE484222325
    for byte in normalized.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def sha256_text(text: Any) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 4. gap 类型分类规则引擎
# ---------------------------------------------------------------------------


def normalize_gap_type(raw: Any) -> str:
    """把中英文别名/规范名归一为三类之一；无法归一时抛领域异常。"""
    key = _alias_key(normalize_whitespace(raw))
    if key in GAP_TYPE_ALIASES:
        return GAP_TYPE_ALIASES[key]
    raise GapClassificationError(
        f"无法把类型 {raw!r} 归一到 {list(GAP_TYPES)}；"
        "请使用规范名或已登记的别名"
    )


def count_feature_hits(statement: Any, gap_type: str) -> int:
    """统计 statement 中命中某类特征词的个数（按词种去重计数）。"""
    if gap_type not in TYPE_FEATURE_TERMS:
        raise GapClassificationError(f"未知特征词组 {gap_type!r}")
    text = normalize_whitespace(statement)
    return sum(1 for term in TYPE_FEATURE_TERMS[gap_type] if term in text)


def score_type_by_keywords(statement: Any) -> dict[str, int]:
    """规则引擎：对三类分别给出特征词命中数。"""
    return {t: count_feature_hits(statement, t) for t in GAP_TYPES}


def suggest_type_from_statement(statement: Any) -> tuple[str, dict[str, int], bool]:
    """返回 (建议类型, 三类得分, 是否并列)。得分全为 0 时建议为空串。"""
    scores = score_type_by_keywords(statement)
    best = max(scores.values())
    if best <= 0:
        return "", scores, False
    winners = [t for t in GAP_TYPES if scores[t] == best]
    return winners[0], scores, len(winners) > 1


def classify_gap(raw_type: Any, statement: Any) -> tuple[str, str, dict[str, int], bool]:
    """综合分类：输入声明优先，关键词建议作为一致性标注。

    返回 (规范类型, 分类来源, 关键词得分, 声明与建议是否张力)。
    声明优先是为了不擅自改写研究者录入的类型；张力只做提示，不阻塞。
    """
    declared = normalize_gap_type(raw_type)
    suggested, scores, _tie = suggest_type_from_statement(statement)
    tension = bool(suggested) and suggested != declared
    source = "declared_with_tension" if tension else "declared"
    return declared, source, scores, tension


def type_label(gap_type: str) -> str:
    """规范类型 -> 中文展示名；未知类型如实返回带前缀的标记。"""
    return GAP_TYPE_LABELS.get(gap_type, f"未登记类型:{gap_type}")


# ---------------------------------------------------------------------------
# 5. 证据绑定与标识符校验、gap↔文献多对多关系
# ---------------------------------------------------------------------------


def normalize_reference_id(raw: Any) -> str:
    """文献 id 规范化：折叠空白；形如 p01 的纯小写编号首字母大写。"""
    text = normalize_whitespace(raw)
    if re.fullmatch(r"[a-z]\d+", text):
        return text[0].upper() + text[1:]
    return text


def validate_reference_id(raw: Any) -> bool:
    """文献 id 格式校验：首字符为字母，其余为字母/数字/._-。"""
    text = normalize_whitespace(raw)
    return bool(text) and bool(REFERENCE_ID_RE.match(text))


def build_reference_index(references: Sequence[Reference]) -> dict[str, Reference]:
    """按规范化 id 建文献索引；重复 id 且元数据冲突时抛领域异常。"""
    index: dict[str, Reference] = {}
    for ref in references:
        key = normalize_reference_id(ref.ref_id)
        if not validate_reference_id(key):
            raise EvidenceBindingError(f"文献 id 格式不合规：{ref.ref_id!r}")
        if key in index:
            previous = index[key]
            if previous.to_dict() != ref.to_dict():
                raise EvidenceBindingError(
                    f"文献 id {key} 重复且元数据不一致")
            continue
        index[key] = ref
    return index


def bind_evidence(gaps: Sequence[Gap],
                  reference_index: Mapping[str, Reference]) -> tuple[list[EvidenceLink], list[dict[str, Any]]]:
    """把每条 gap 的支撑引用绑定到文献池，返回 (关系边, 悬空引用记录)。"""
    links: list[EvidenceLink] = []
    dangling: list[dict[str, Any]] = []
    for gap in gaps:
        for raw_ref in gap.supporting_refs:
            key = normalize_reference_id(raw_ref)
            if key in reference_index and validate_reference_id(key):
                links.append(EvidenceLink(gap_id=gap.gap_id, ref_id=key,
                                          kind="support", valid=True))
            else:
                links.append(EvidenceLink(gap_id=gap.gap_id, ref_id=key,
                                          kind="support", valid=False))
                dangling.append({
                    "gap_id": gap.gap_id,
                    "ref_id": key,
                    "reason": "not_in_reference_pool",
                })
    return links, dangling


def build_bipartite_index(links: Sequence[EvidenceLink]) -> dict[str, Any]:
    """构造 gap↔文献二部图索引（仅纳入有效边），体现多对多关系。"""
    valid = [link for link in links if link.valid]
    by_gap: dict[str, list[str]] = {}
    by_ref: dict[str, list[str]] = {}
    for link in valid:
        by_gap.setdefault(link.gap_id, [])
        by_ref.setdefault(link.ref_id, [])
        if link.ref_id not in by_gap[link.gap_id]:
            by_gap[link.gap_id].append(link.ref_id)
        if link.gap_id not in by_ref[link.ref_id]:
            by_ref[link.ref_id].append(link.gap_id)
    return {
        "by_gap": {k: sorted(v) for k, v in by_gap.items()},
        "by_ref": {k: sorted(v) for k, v in by_ref.items()},
        "gap_degree": {k: len(v) for k, v in by_gap.items()},
        "ref_degree": {k: len(v) for k, v in by_ref.items()},
        "edge_count": len(valid),
        "multi_supported_gaps": sorted(k for k, v in by_gap.items() if len(v) >= 2),
        "multi_gap_refs": sorted(k for k, v in by_ref.items() if len(v) >= 2),
    }


def compute_link_weights(links: Sequence[EvidenceLink]) -> dict[str, Any]:
    """每条有效边按所属 gap 的支撑数分摊权重；统计文献支撑强度。"""
    valid = [link for link in links if link.valid]
    per_gap: dict[str, int] = {}
    for link in valid:
        per_gap[link.gap_id] = per_gap.get(link.gap_id, 0) + 1
    strength: dict[str, float] = {}
    for link in valid:
        link.weight = 1.0 / per_gap[link.gap_id]
        strength[link.ref_id] = strength.get(link.ref_id, 0.0) + link.weight
    by_gap_total: dict[str, float] = {}
    for link in valid:
        by_gap_total[link.gap_id] = by_gap_total.get(link.gap_id, 0.0) + link.weight
    return {
        "per_gap_total": {k: round(v, 6) for k, v in by_gap_total.items()},
        "reference_strength": {k: round(v, 6) for k, v in strength.items()},
        "weighted_edge_count": len(valid),
    }


# ---------------------------------------------------------------------------
# 6. 空白论证充分性检查
# ---------------------------------------------------------------------------


def collect_signal_hits(text: Any, terms: Sequence[str]) -> list[str]:
    """返回文本中命中的信号词（按词表顺序去重）。"""
    body = normalize_whitespace(text)
    return [term for term in terms if term in body]


def detect_inline_citation(text: Any,
                           reference_index: Mapping[str, Reference]) -> bool:
    """空白论证是否显式引用了文献池中的标识或形如 P01 的行内编号。"""
    body = normalize_whitespace(text)
    for match in INLINE_REF_RE.findall(body):
        if normalize_reference_id(match) in reference_index:
            return True
    for key in reference_index:
        if key and key in body:
            return True
    return bool(BLANK_CITATION_RE.search(body) and INLINE_REF_RE.search(body))


def assess_blank_argument(gap_id: str, blank: Any, statement: Any,
                          reference_index: Mapping[str, Reference],
                          *, min_chars: int,
                          threshold: float) -> BlankArgumentAssessment:
    """多信号加权评估空白论证是否充分（缺口否定词/依据/引用/长度/词元重合）。"""
    body = normalize_whitespace(blank)
    negation = collect_signal_hits(body, BLANK_NEGATION_TERMS)
    basis = collect_signal_hits(body, BLANK_BASIS_TERMS)
    citation = detect_inline_citation(body, reference_index)
    overlap = token_jaccard(body, statement)
    length_factor = min(1.0, len(body) / 40.0) if body else 0.0
    overlap_factor = min(1.0, overlap * 3.0)
    score = (BLANK_SCORE_WEIGHTS["negation"] * (1.0 if negation else 0.0)
             + BLANK_SCORE_WEIGHTS["basis"] * (1.0 if basis else 0.0)
             + BLANK_SCORE_WEIGHTS["citation"] * (1.0 if citation else 0.0)
             + BLANK_SCORE_WEIGHTS["length"] * length_factor
             + BLANK_SCORE_WEIGHTS["overlap"] * overlap_factor)
    missing: list[str] = []
    if len(body) < min_chars:
        missing.append(f"length_below_{min_chars}")
    if not negation:
        missing.append("no_gap_negation_term")
    if not basis:
        missing.append("no_basis_term")
    if not citation:
        missing.append("no_reference_citation")
    sufficient = (len(body) >= min_chars and bool(negation)
                  and score >= threshold)
    return BlankArgumentAssessment(
        gap_id=gap_id,
        char_length=len(body),
        negation_hits=negation,
        basis_hits=basis,
        has_citation=citation,
        statement_overlap=round(overlap, 6),
        score=round(score, 6),
        sufficient=sufficient,
        missing_signals=missing,
    )


def gap_evidence_sufficient(gap: Gap, valid_support: int,
                            blank_assessment: BlankArgumentAssessment | None) -> bool:
    """验收口径：至少一条有效支撑文献，或一条充分的空白论证。"""
    return valid_support >= DEFAULT_MIN_SUPPORT_REFS or bool(
        blank_assessment and blank_assessment.sufficient)


# ---------------------------------------------------------------------------
# 7. 类别覆盖度计算（含 Shannon 熵）
# ---------------------------------------------------------------------------


def shannon_entropy(counts: Sequence[float]) -> float:
    """以 2 为底的 Shannon 熵；非正计数忽略。"""
    total = sum(float(c) for c in counts)
    if total <= 0:
        return 0.0
    value = 0.0
    for c in counts:
        p = float(c) / total
        if p > 0:
            value -= p * math.log2(p)
    return value


def type_distribution(gaps: Sequence[Gap]) -> dict[str, int]:
    counts = {t: 0 for t in GAP_TYPES}
    for gap in gaps:
        if gap.gap_type in counts:
            counts[gap.gap_type] += 1
    return counts


def compute_coverage(gaps: Sequence[Gap], *, min_types: int) -> CoverageMetrics:
    """计算三类覆盖度、覆盖比例、熵与归一熵，并给出最小覆盖判定。"""
    if min_types < 1 or min_types > len(GAP_TYPES):
        raise CoverageError(f"最小覆盖类数 {min_types} 非法")
    counts = type_distribution(gaps)
    present = [t for t in GAP_TYPES if counts[t] > 0]
    coverage_count = len(present)
    entropy = shannon_entropy([counts[t] for t in GAP_TYPES])
    max_entropy = math.log2(len(GAP_TYPES)) if len(GAP_TYPES) > 1 else 1.0
    normalized = entropy / max_entropy if max_entropy > 0 else 0.0
    dominant = max(GAP_TYPES, key=lambda t: (counts[t], -GAP_TYPES.index(t)))
    rare = min((t for t in GAP_TYPES if counts[t] > 0),
               key=lambda t: (counts[t], GAP_TYPES.index(t)), default="")
    return CoverageMetrics(
        type_counts=counts,
        coverage_count=coverage_count,
        coverage_ratio=coverage_count / len(GAP_TYPES),
        entropy=entropy,
        normalized_entropy=normalized,
        min_coverage_met=coverage_count >= min_types,
        dominant_type=dominant if counts[dominant] > 0 else "",
        rare_type=rare,
        gap_total=len(gaps),
    )


# ---------------------------------------------------------------------------
# 8. 重复 / 矛盾检测
# ---------------------------------------------------------------------------


def statement_similarity(left: Any, right: Any) -> float:
    """陈述相似度：词元 Jaccard 与 Jaro-Winkler 的较大值。"""
    a, b = normalize_text(left), normalize_text(right)
    return max(token_jaccard(a, b), jaro_winkler(a, b))


def detect_duplicate_gaps(gaps: Sequence[Gap], *,
                          threshold: float) -> list[dict[str, Any]]:
    """指纹相等或相似度达阈值的 gap 两两判重。"""
    records: list[dict[str, Any]] = []
    fingerprints: dict[str, str] = {}
    for gap in gaps:
        fp = title_fingerprint(gap.statement)
        if fp in fingerprints:
            records.append({
                "gap_id": gap.gap_id,
                "duplicate_of": fingerprints[fp],
                "reason": "identical_fingerprint",
                "similarity": 1.0,
            })
        else:
            fingerprints[fp] = gap.gap_id
    for i in range(len(gaps)):
        for j in range(i + 1, len(gaps)):
            sim = statement_similarity(gaps[i].statement, gaps[j].statement)
            if sim >= threshold:
                records.append({
                    "gap_id": gaps[j].gap_id,
                    "duplicate_of": gaps[i].gap_id,
                    "reason": "high_statement_similarity",
                    "similarity": round(sim, 6),
                })
    return records


def detect_contradictions(gaps: Sequence[Gap],
                          bipartite: Mapping[str, Any],
                          valid_support: Mapping[str, int],
                          blank_map: Mapping[str, BlankArgumentAssessment]) -> list[dict[str, Any]]:
    """检测四类矛盾：重复 id、相似陈述跨类、同文献跨类支撑、高置信无证据。"""
    records: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    for index, gap in enumerate(gaps):
        if gap.gap_id in seen_ids:
            records.append({
                "kind": "duplicate_gap_id",
                "gap_id": gap.gap_id,
                "detail": f"与第 {seen_ids[gap.gap_id] + 1} 条重复",
            })
        else:
            seen_ids[gap.gap_id] = index
    for i in range(len(gaps)):
        for j in range(i + 1, len(gaps)):
            sim = statement_similarity(gaps[i].statement, gaps[j].statement)
            if sim >= DEFAULT_DUPLICATE_SIMILARITY and \
                    gaps[i].gap_type != gaps[j].gap_type:
                records.append({
                    "kind": "similar_statement_different_type",
                    "gap_id": gaps[j].gap_id,
                    "other_gap_id": gaps[i].gap_id,
                    "similarity": round(sim, 6),
                })
    by_ref = bipartite.get("by_ref", {})
    type_by_gap = {g.gap_id: g.gap_type for g in gaps}
    for ref_id, gap_ids in by_ref.items():
        types = {type_by_gap.get(gid) for gid in gap_ids}
        types.discard(None)
        if len(types) > 1:
            records.append({
                "kind": "cross_type_support_on_same_reference",
                "ref_id": ref_id,
                "gap_ids": sorted(gap_ids),
                "types": sorted(t for t in types if t),
            })
    for gap in gaps:
        if gap.confidence == "high":
            has_blank = gap.gap_id in blank_map and blank_map[gap.gap_id].sufficient
            if valid_support.get(gap.gap_id, 0) == 0 and not has_blank:
                records.append({
                    "kind": "high_confidence_without_evidence",
                    "gap_id": gap.gap_id,
                    "detail": "声明 high 置信但既无有效支撑文献也无充分空白论证",
                })
    return records


# ---------------------------------------------------------------------------
# 9. schema 校验与证据充分度评分
# ---------------------------------------------------------------------------


def validate_reference(ref: Reference, *, index: int) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    where = f"references[{index}]"
    if not validate_reference_id(ref.ref_id):
        issues.append({"level": "error", "path": where + ".ref_id",
                       "message": f"文献 id 格式不合规 {ref.ref_id!r}"})
    if not ref.title.strip():
        issues.append({"level": "warning", "path": where + ".title",
                       "message": "文献题名为空"})
    return issues


def validate_gap(gap: Gap, *, index: int, min_statement_chars: int,
                 valid_support: int,
                 blank_assessment: BlankArgumentAssessment | None,
                 dangling_for_gap: int) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    where = f"gaps[{index}]"
    if not gap.gap_id.strip():
        issues.append({"level": "error", "path": where + ".gap_id",
                       "message": "gap_id 为空"})
    if gap.gap_type not in GAP_TYPE_SET:
        issues.append({"level": "error", "path": where + ".gap_type",
                       "message": f"类型 {gap.gap_type!r} 不在三类中"})
    if len(gap.statement.strip()) < min_statement_chars:
        issues.append({"level": "error", "path": where + ".statement",
                       "message": f"陈述少于 {min_statement_chars} 字符"})
    if gap.confidence not in CONFIDENCE_LEVELS:
        issues.append({"level": "error", "path": where + ".confidence",
                       "message": f"置信度 {gap.confidence!r} 非法"})
    if not gap_evidence_sufficient(gap, valid_support, blank_assessment):
        issues.append({"level": "error", "path": where + ".evidence",
                       "message": "既无有效支撑文献也无充分空白论证（无源 gap）"})
    if dangling_for_gap > 0:
        issues.append({"level": "warning", "path": where + ".supporting_refs",
                       "message": f"{dangling_for_gap} 条支撑引用在文献池中不存在"})
    if gap.has_blank and blank_assessment is not None \
            and not blank_assessment.sufficient:
        issues.append({"level": "warning", "path": where + ".blank_argument",
                       "message": "空白论证未达充分性阈值，已如实记录"})
    if gap.type_tension:
        issues.append({"level": "warning", "path": where + ".raw_type",
                       "message": "类型声明与陈述特征词建议不一致，采用录入声明"})
    return issues


def score_gap(gap: Gap, *, valid_support: int,
              blank_assessment: BlankArgumentAssessment | None) -> dict[str, Any]:
    """证据充分度评分：支撑数、空白论证分、置信度、引用密度的加权和。"""
    blank_score = blank_assessment.score if blank_assessment else 0.0
    support_term = min(1.0, valid_support / 2.0)
    confidence_term = CONFIDENCE_WEIGHTS.get(gap.confidence, 0.0)
    declared = max(1, len(gap.supporting_refs))
    density = valid_support / declared if gap.supporting_refs else 0.0
    value = (EVIDENCE_SCORE_WEIGHTS["support"] * support_term
             + EVIDENCE_SCORE_WEIGHTS["blank"] * blank_score
             + EVIDENCE_SCORE_WEIGHTS["confidence"] * confidence_term
             + EVIDENCE_SCORE_WEIGHTS["density"] * density)
    return {
        "gap_id": gap.gap_id,
        "valid_support": valid_support,
        "blank_score": round(blank_score, 6),
        "confidence_term": round(confidence_term, 6),
        "density": round(density, 6),
        "evidence_score": round(value, 6),
        "rank": 0,
    }


def rank_gap_scores(scores: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(scores,
                     key=lambda s: (-s["evidence_score"], -s["valid_support"],
                                    s["gap_id"]))
    for rank, item in enumerate(ordered, 1):
        item["rank"] = rank
    return list(ordered)


def score_summary(scores: Sequence[dict[str, Any]]) -> dict[str, Any]:
    if not scores:
        return {"count": 0, "mean": 0.0, "min": 0.0, "max": 0.0}
    values = [float(s["evidence_score"]) for s in scores]
    return {
        "count": len(values),
        "mean": round(sum(values) / len(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
    }


# ---------------------------------------------------------------------------
# 10. 输入装载（真实模式缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    return {
        "min_type_coverage": int(ctx.config_value(
            "min_type_coverage", MIN_TYPE_COVERAGE)),
        "min_statement_chars": int(ctx.config_value(
            "min_statement_chars", DEFAULT_MIN_STATEMENT_CHARS)),
        "min_blank_chars": int(ctx.config_value(
            "min_blank_chars", DEFAULT_MIN_BLANK_CHARS)),
        "blank_score_threshold": float(ctx.config_value(
            "blank_score_threshold", DEFAULT_BLANK_SCORE_THRESHOLD)),
        "duplicate_similarity": float(ctx.config_value(
            "duplicate_similarity", DEFAULT_DUPLICATE_SIMILARITY)),
    }


def _coerce_string_list(raw: Any, where: str) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [part.strip() for part in raw.split(",") if part.strip()]
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    raise GapSchemaError(f"{where} 必须是字符串或数组")


def load_payload(ctx: Any, config: Mapping[str, Any]) -> GapDataset:
    """装载文献池与 gap 候选；逐条做类型归一与引用规范化。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise GapSchemaError("005_input.json 顶层必须是对象")
    raw_refs = payload.get("references")
    raw_gaps = payload.get("gaps")
    if not isinstance(raw_refs, list):
        raise GapSchemaError("005_input.json 缺 references 数组（文献池）")
    if not isinstance(raw_gaps, list):
        raise GapSchemaError("005_input.json 缺 gaps 数组")

    references: list[Reference] = []
    for index, item in enumerate(raw_refs):
        if not isinstance(item, Mapping):
            raise GapSchemaError(f"references[{index}] 不是对象")
        references.append(Reference.from_dict(item))

    gaps: list[Gap] = []
    for index, item in enumerate(raw_gaps):
        if not isinstance(item, Mapping):
            raise GapSchemaError(f"gaps[{index}] 不是对象")
        raw_type = str(item.get("type", item.get("gap_type", "")))
        statement = normalize_whitespace(item.get("statement", ""))
        try:
            gap_type, source, scores, tension = classify_gap(raw_type, statement)
        except GapClassificationError as exc:
            raise GapSchemaError(f"gaps[{index}].type 不可归一：{exc}") from exc
        gaps.append(Gap(
            gap_id=str(item.get("gap_id", "")).strip(),
            raw_type=raw_type,
            gap_type=gap_type,
            statement=statement,
            supporting_refs=_coerce_string_list(
                item.get("supporting_literature", item.get("supporting_refs", [])),
                f"gaps[{index}].supporting_literature"),
            blank_argument=normalize_whitespace(item.get("blank_argument", "")),
            confidence=str(item.get("confidence", "medium")).strip().lower(),
            rationale=normalize_whitespace(item.get("rationale", "")),
            keywords=_coerce_string_list(item.get("keywords", []),
                                         f"gaps[{index}].keywords"),
            classification_source=source,
            keyword_scores=scores,
            type_tension=tension,
        ))

    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return GapDataset(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(payload.get("notice", "")),
        data_origin=origin,
        references=references,
        gaps=gaps,
        config=dict(config),
    )


def probe_upstream(ctx: Any, reference_index: Mapping[str, Reference]) -> dict[str, Any]:
    """可选读取 004 文献矩阵做交叉核验；缺失或结构不符都不当失败。"""
    record: dict[str, Any] = {"used": False, "cross_count": 0, "note": ""}
    try:
        view = ctx.upstream(UPSTREAM_STEP, optional=True)
    except (ValueError, RuntimeError, OSError) as exc:
        record["note"] = f"upstream_probe_skipped: {type(exc).__name__}"
        return record
    if view is None:
        record["note"] = "upstream_004_absent_optional"
        return record
    try:
        rows = view.csv()
        ids = {
            normalize_reference_id(row.get("paper_id") or row.get("ref_id")
                                   or row.get("id") or "")
            for row in rows
        }
        ids.discard("")
        record["used"] = True
        record["cross_count"] = len(ids & set(reference_index))
        record["note"] = f"upstream_004_rows={len(rows)}"
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        record["note"] = f"upstream_004_unparsed: {type(exc).__name__}"
    return record


# ---------------------------------------------------------------------------
# 11. 产物渲染
# ---------------------------------------------------------------------------


def render_gap_rows(gaps: Sequence[Gap], links: Sequence[EvidenceLink],
                    dangling: Sequence[Mapping[str, Any]],
                    blank_map: Mapping[str, BlankArgumentAssessment],
                    scores: Mapping[str, dict[str, Any]]) -> list[dict[str, Any]]:
    valid_by_gap: dict[str, list[str]] = {}
    for link in links:
        if link.valid:
            valid_by_gap.setdefault(link.gap_id, []).append(link.ref_id)
    dangling_by_gap: dict[str, int] = {}
    for item in dangling:
        dangling_by_gap[item["gap_id"]] = dangling_by_gap.get(item["gap_id"], 0) + 1
    rows: list[dict[str, Any]] = []
    for gap in gaps:
        blank = blank_map.get(gap.gap_id)
        score = scores.get(gap.gap_id, {})
        rows.append({
            "gap_id": gap.gap_id,
            "gap_type": gap.gap_type,
            "type_label": type_label(gap.gap_type),
            "raw_type": gap.raw_type,
            "statement": gap.statement,
            "supporting_refs": ",".join(gap.supporting_refs),
            "valid_support_refs": ",".join(sorted(valid_by_gap.get(gap.gap_id, []))),
            "n_valid_support": len(valid_by_gap.get(gap.gap_id, [])),
            "dangling_refs": dangling_by_gap.get(gap.gap_id, 0),
            "has_blank": int(bool(gap.has_blank)),
            "blank_score": blank.score if blank else 0.0,
            "blank_sufficient": int(bool(blank and blank.sufficient)),
            "confidence": gap.confidence,
            "evidence_score": score.get("evidence_score", 0.0),
            "rank": score.get("rank", 0),
            "classification_source": gap.classification_source,
        })
    return rows


def render_link_rows(links: Sequence[EvidenceLink]) -> list[dict[str, Any]]:
    return [link.to_dict() for link in links]


def render_main_payload(dataset: GapDataset, coverage: CoverageMetrics,
                        links: Sequence[EvidenceLink],
                        dangling: Sequence[Mapping[str, Any]],
                        blank_map: Mapping[str, BlankArgumentAssessment],
                        scores: Sequence[dict[str, Any]],
                        duplicates: Sequence[Mapping[str, Any]],
                        contradictions: Sequence[Mapping[str, Any]],
                        bipartite: Mapping[str, Any]) -> dict[str, Any]:
    score_by_id = {s["gap_id"]: s for s in scores}
    valid_by_gap: dict[str, list[str]] = {}
    for link in links:
        if link.valid:
            valid_by_gap.setdefault(link.gap_id, []).append(link.ref_id)
    gap_payload: list[dict[str, Any]] = []
    for gap in gaps_sorted(dataset.gaps, score_by_id):
        blank = blank_map.get(gap.gap_id)
        gap_payload.append({
            "gap_id": gap.gap_id,
            "gap_type": gap.gap_type,
            "type_label": type_label(gap.gap_type),
            "raw_type": gap.raw_type,
            "statement": gap.statement,
            "supporting_refs": list(gap.supporting_refs),
            "valid_support_refs": sorted(valid_by_gap.get(gap.gap_id, [])),
            "blank_argument": gap.blank_argument,
            "blank_assessment": blank.to_dict() if blank else None,
            "confidence": gap.confidence,
            "classification_source": gap.classification_source,
            "keyword_scores": dict(gap.keyword_scores),
            "type_tension": gap.type_tension,
            "evidence_sufficient": gap_evidence_sufficient(
                gap, len(valid_by_gap.get(gap.gap_id, [])), blank),
            "evidence_score": score_by_id.get(gap.gap_id, {}).get("evidence_score", 0.0),
            "rank": score_by_id.get(gap.gap_id, {}).get("rank", 0),
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "data_origin": dataset.data_origin,
        "synthetic": dataset.synthetic,
        "notice": dataset.notice,
        "project_title": dataset.project_title,
        "gap_types": list(GAP_TYPES),
        "gap_type_labels": dict(GAP_TYPE_LABELS),
        "coverage": coverage.to_dict(),
        "gaps": gap_payload,
        "references": [r.to_dict() for r in dataset.references],
        "evidence_links": [link.to_dict() for link in links],
        "bipartite_index": dict(bipartite),
        "dangling_references": [dict(x) for x in dangling],
        "duplicate_records": [dict(x) for x in duplicates],
        "contradiction_records": [dict(x) for x in contradictions],
        "blank_assessments": [a.to_dict() for a in blank_map.values()],
        "dataset_roundtrip": dataset.to_dict(),
    }


def gaps_sorted(gaps: Sequence[Gap],
                score_by_id: Mapping[str, dict[str, Any]]) -> list[Gap]:
    return sorted(gaps,
                  key=lambda g: (score_by_id.get(g.gap_id, {}).get("rank", 9999),
                                 g.gap_id))


def render_markdown(dataset: GapDataset, coverage: CoverageMetrics,
                    rows: Sequence[Mapping[str, Any]],
                    bipartite: Mapping[str, Any],
                    link_weights: Mapping[str, Any],
                    duplicates: Sequence[Mapping[str, Any]],
                    contradictions: Sequence[Mapping[str, Any]],
                    dangling: Sequence[Mapping[str, Any]],
                    issues: Sequence[Mapping[str, str]],
                    checks: Sequence[Check], config: Mapping[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# 005 研究缺口（gap）清单与核验报告")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 合成自检材料：{'是' if dataset.synthetic else '否'}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 文献池条目：{len(dataset.references)}；gap 候选：{len(dataset.gaps)}")
    lines.append("")
    lines.append("> 本文件由程序渲染。gap 陈述、类型声明、支撑文献与空白论证均来自"
                 "输入材料；程序只做分类、绑定、校验、统计与渲染，不代写研究内容。"
                 "标识符存在性绑定不等于文献已查证。")
    lines.append("")
    lines.append("## 1. 验收标准（回写规格，便于人工复核）")
    lines.append("")
    lines.append(f"{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("## 2. 类别覆盖度")
    lines.append("")
    lines.append(io.markdown_table(
        ["类型", "展示名", "gap 数"],
        [[t, GAP_TYPE_LABELS[t], coverage.type_counts.get(t, 0)]
         for t in GAP_TYPES],
    ))
    lines.append(f"- 覆盖类数：{coverage.coverage_count}/{len(GAP_TYPES)}；"
                 f"覆盖比例：{coverage.coverage_ratio:.4f}")
    lines.append(f"- Shannon 熵：{coverage.entropy:.4f}；"
                 f"归一熵：{coverage.normalized_entropy:.4f}")
    lines.append(f"- 最小覆盖要求（{config['min_type_coverage']} 类）："
                 f"{'满足' if coverage.min_coverage_met else '不满足'}")
    lines.append(f"- 主导类型：{type_label(coverage.dominant_type) if coverage.dominant_type else '无'}；"
                 f"最稀缺类型：{type_label(coverage.rare_type) if coverage.rare_type else '无'}")
    lines.append("")
    lines.append("## 3. gap 清单（按证据充分度排序）")
    lines.append("")
    lines.append(io.markdown_table(
        ["gap_id", "类型", "陈述", "有效支撑文献", "空白论证充分", "置信度", "证据分", "排名"],
        [[r["gap_id"], r["type_label"], r["statement"],
          r["valid_support_refs"] or "（无）",
          "是" if r["blank_sufficient"] else "否",
          r["confidence"], f"{float(r['evidence_score']):.4f}", r["rank"]]
         for r in rows],
    ))
    lines.append("")
    lines.append("### 3.1 逐条空白论证与分类依据")
    lines.append("")
    for gap in dataset.gaps:
        lines.append(f"#### {gap.gap_id} · {type_label(gap.gap_type)}")
        lines.append("")
        lines.append(f"- 陈述：{gap.statement}")
        lines.append(f"- 录入类型：{gap.raw_type} -> 规范类型：{gap.gap_type}"
                     f"（来源 {gap.classification_source}）")
        lines.append(f"- 特征词命中：{dict(gap.keyword_scores)}")
        lines.append(f"- 支撑引用：{', '.join(gap.supporting_refs) or '（无）'}")
        if gap.blank_argument:
            lines.append(f"- 空白论证：{gap.blank_argument}")
        else:
            lines.append("- 空白论证：（未提供，以支撑文献作为证据）")
        lines.append("")
    lines.append("## 4. gap 与支撑文献的多对多关系")
    lines.append("")
    lines.append(io.markdown_table(
        ["gap_id", "有效支撑文献", "度数"],
        [[gid, ", ".join(refs), len(refs)]
         for gid, refs in sorted(bipartite.get("by_gap", {}).items())],
    ))
    lines.append(io.markdown_table(
        ["文献 id", "支撑的 gap", "度数"],
        [[rid, ", ".join(gids), len(gids)]
         for rid, gids in sorted(bipartite.get("by_ref", {}).items())],
    ))
    lines.append(f"- 有效关系边：{bipartite.get('edge_count', 0)}；"
                 f"多条文献支撑的 gap：{', '.join(bipartite.get('multi_supported_gaps', [])) or '（无）'}；"
                 f"支撑多条 gap 的文献：{', '.join(bipartite.get('multi_gap_refs', [])) or '（无）'}")
    lines.append(f"- 文献支撑强度（分摊权重和）：{link_weights.get('reference_strength', {})}")
    lines.append("")
    lines.append("## 5. 重复 / 矛盾 / 悬空引用核验")
    lines.append("")
    lines.append(f"- 重复记录：{len(duplicates)} 条")
    lines.append(f"- 矛盾记录：{len(contradictions)} 条")
    lines.append(f"- 悬空引用：{len(dangling)} 条")
    if duplicates:
        lines.append(io.markdown_table(
            ["gap_id", "重复于", "原因", "相似度"],
            [[d.get("gap_id"), d.get("duplicate_of"), d.get("reason"),
              d.get("similarity")] for d in duplicates],
        ))
    if contradictions:
        lines.append(io.markdown_table(
            ["类型", "对象", "说明"],
            [[c.get("kind"), c.get("gap_id") or c.get("ref_id"),
              c.get("detail") or c.get("types") or c.get("gap_ids")]
             for c in contradictions],
        ))
    if dangling:
        lines.append(io.markdown_table(
            ["gap_id", "悬空标识", "原因"],
            [[d.get("gap_id"), d.get("ref_id"), d.get("reason")]
             for d in dangling],
        ))
    lines.append("")
    lines.append("## 6. Schema 校验问题")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.get("level"), i.get("path"), i.get("message")] for i in issues],
        ))
    else:
        lines.append("无校验问题。")
    lines.append("")
    lines.append("## 7. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 8. 口径说明")
    lines.append("")
    lines.append("- 类型归一采用「录入声明优先、特征词建议仅作一致性提示」的规则，"
                 "不擅自改写研究者录入的分类。")
    lines.append("- 空白论证充分性 = 长度达标 + 含缺口否定词 + 多信号加权分达到阈值。")
    lines.append("- 类别覆盖度含三类分布、覆盖类数与 Shannon 熵，全部由计数复算。")
    lines.append("- 自检（selftest）产物不是科研结论；真实模式缺输入会被阻塞。")
    lines.append("")
    return "\n".join(lines)


def render_metrics_payload(coverage: CoverageMetrics,
                           bipartite: Mapping[str, Any],
                           link_weights: Mapping[str, Any],
                           scores: Sequence[dict[str, Any]],
                           duplicates: Sequence[Mapping[str, Any]],
                           contradictions: Sequence[Mapping[str, Any]],
                           dangling: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "coverage_formula": "type_distribution -> coverage_count/len(GAP_TYPES) "
                            "-> Shannon_entropy(log2) / log2(3)",
        "blank_score_formula": "0.30*negation + 0.25*basis + 0.20*citation "
                               "+ 0.15*min(1,len/40) + 0.10*min(1,overlap*3)",
        "evidence_score_formula": "0.45*min(1,support/2) + 0.30*blank_score "
                                  "+ 0.15*confidence_weight + 0.10*density",
        "coverage": coverage.to_dict(),
        "bipartite": dict(bipartite),
        "link_weights": dict(link_weights),
        "score_summary": score_summary(scores),
        "scores": list(scores),
        "counts": {
            "gap_count": sum(coverage.type_counts.values()),
            "reference_count": len(bipartite.get("by_ref", {})),
            "edge_count": bipartite.get("edge_count", 0),
            "duplicate_count": len(duplicates),
            "contradiction_count": len(contradictions),
            "dangling_count": len(dangling),
        },
    }


def render_verification_payload(issues: Sequence[Mapping[str, str]],
                                duplicates: Sequence[Mapping[str, Any]],
                                contradictions: Sequence[Mapping[str, Any]],
                                dangling: Sequence[Mapping[str, Any]],
                                blank_map: Mapping[str, BlankArgumentAssessment],
                                upstream: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_issues": [dict(i) for i in issues],
        "error_count": sum(1 for i in issues if i.get("level") == "error"),
        "warning_count": sum(1 for i in issues if i.get("level") == "warning"),
        "duplicate_records": [dict(d) for d in duplicates],
        "contradiction_records": [dict(c) for c in contradictions],
        "dangling_references": [dict(d) for d in dangling],
        "blank_assessments": [a.to_dict() for a in blank_map.values()],
        "upstream_probe": dict(upstream),
        "verification_scope": "标识符存在性绑定与格式校验；不声称文献元数据已核实",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（不依赖任何外部文件或网络）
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


def _expect_raises(exc_type: type[BaseException], func: Any,
                   *args: Any, **kwargs: Any) -> bool:
    try:
        func(*args, **kwargs)
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _selftest_references() -> list[Reference]:
    return [
        Reference("P01", "Hallucination Detection", 2024, "V1",
                  "10.1000/p01", "p.3", ["hallucination"]),
        Reference("P02", "Factuality Metrics", 2023, "V2",
                  "10.1000/p02", "p.6", ["metric"]),
        Reference("P03", "Long-Form Generation", 2025, "V1",
                  "10.1000/p03", "p.9", ["longform"]),
        Reference("P04", "Citation Deduplication", 2021, "V3",
                  "10.1000/p04", "p.4", ["dedup"]),
    ]


def _selftest_gaps() -> list[Gap]:
    g1 = Gap(gap_id="G1", raw_type="unexplored", gap_type="unexplored",
             statement="针对长文本幻觉分布尚缺统一评测基准",
             supporting_refs=["P01", "P03"], confidence="high")
    g2 = Gap(gap_id="G2", raw_type="flawed", gap_type="flawed",
             statement="现有事实性度量依赖人工拆分，主观性未被量化",
             supporting_refs=["P02"],
             blank_argument="现有原子事实方法（P02）未评估标注者一致性，主观性缺乏量化依据",
             confidence="medium")
    g3 = Gap(gap_id="G3", raw_type="new_scenario", gap_type="new_scenario",
             statement="多智能体协作产出的溯源协议尚未在新场景验证",
             blank_argument="尚无针对多智能体协作场景的溯源评测集，现有协议仅在单智能体设置下验证",
             confidence="medium")
    return [g1, g2, g3]


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性用例，含已知参考值。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 5))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSON))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("gap_types_cardinality", len(GAP_TYPES), 3))
    cases.append(_case("min_type_coverage_value", MIN_TYPE_COVERAGE, 2))
    cases.append(_case("confidence_weights_sum",
                       sum(CONFIDENCE_WEIGHTS.values()), 1.9, tolerance=1e-9))
    cases.append(_case("blank_weights_sum",
                       sum(BLANK_SCORE_WEIGHTS.values()), 1.0, tolerance=1e-9))
    cases.append(_case("evidence_weights_sum",
                       sum(EVIDENCE_SCORE_WEIGHTS.values()), 1.0, tolerance=1e-9))

    # --- 文本规范化与相似度 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_accent", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_text_punct",
                       normalize_text("A, Study: of X!"), "a study of x"))
    cases.append(_case("tokenize_cjk", tokenize("科研智能体"),
                       ["科", "研", "智", "能", "体"]))
    cases.append(_case("tokenize_mixed", tokenize("agent 检索"),
                       ["agent", "检", "索"]))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity_kitten",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_classic",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("title_fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("slugify_basic",
                       slugify("Hello, World! 2025"), "hello-world-2025"))
    cases.append(_case("sha256_length", len(sha256_text("abc")), 64))

    # --- 类型分类规则引擎 ---
    cases.append(_case("normalize_type_en", normalize_gap_type("UNEXPLORED"),
                       GAP_TYPE_UNEXPLORED))
    cases.append(_case("normalize_type_cn", normalize_gap_type("没人做过"),
                       GAP_TYPE_UNEXPLORED))
    cases.append(_case("normalize_type_flawed_cn",
                       normalize_gap_type("做过有缺陷"), GAP_TYPE_FLAWED))
    cases.append(_case("normalize_type_new_cn",
                       normalize_gap_type("新场景未验证"), GAP_TYPE_NEW_SCENARIO))
    cases.append(_case("normalize_type_alias_defective",
                       normalize_gap_type("defective"), GAP_TYPE_FLAWED))
    cases.append(_case("normalize_type_alias_transfer",
                       normalize_gap_type("transfer"), GAP_TYPE_NEW_SCENARIO))
    cases.append(_case("normalize_type_bad_raises",
                       _expect_raises(GapClassificationError,
                                      normalize_gap_type, "??unknown??"), True))
    cases.append(_case("feature_hits_unexplored",
                       count_feature_hits("尚缺统一评测基准，未见相关研究",
                                          GAP_TYPE_UNEXPLORED) >= 2, True))
    cases.append(_case("suggest_type_unexplored",
                       suggest_type_from_statement("尚缺统一评测基准，未见相关研究")[0],
                       GAP_TYPE_UNEXPLORED))
    cases.append(_case("suggest_type_flawed",
                       suggest_type_from_statement("现有方法存在局限与主观性偏差")[0],
                       GAP_TYPE_FLAWED))
    cases.append(_case("suggest_type_newscenario",
                       suggest_type_from_statement("多智能体协作这一新场景尚未验证")[0],
                       GAP_TYPE_NEW_SCENARIO))
    cases.append(_case("suggest_type_empty_when_no_signal",
                       suggest_type_from_statement("一个中性的技术描述")[0], ""))
    cases.append(_case("classify_uses_declared",
                       classify_gap("flawed", "尚缺统一评测基准")[0],
                       GAP_TYPE_FLAWED))
    cases.append(_case("classify_tension_flag",
                       classify_gap("flawed", "尚缺统一评测基准")[3], True))
    cases.append(_case("classify_scores_dict_keys",
                       sorted(classify_gap("unexplored", "无信号")[2].keys()),
                       sorted(GAP_TYPES)))
    cases.append(_case("type_label_cn",
                       type_label(GAP_TYPE_FLAWED), GAP_TYPE_LABELS[GAP_TYPE_FLAWED]))

    # --- 标识符校验与证据绑定 ---
    cases.append(_case("normalize_ref_id_padded",
                       normalize_reference_id("  p01 "), "P01"))
    cases.append(_case("normalize_ref_id_plain",
                       normalize_reference_id("P01"), "P01"))
    cases.append(_case("validate_ref_id_good", validate_reference_id("P01"), True))
    cases.append(_case("validate_ref_id_digits", validate_reference_id("123"), False))
    cases.append(_case("validate_ref_id_spaced",
                       validate_reference_id("P 0 1"), False))
    refs = _selftest_references()
    index = build_reference_index(refs)
    cases.append(_case("reference_index_size", len(index), 4))
    cases.append(_case("reference_index_has_p01", "P01" in index, True))
    bad_refs = [Reference("P01", "A", 2020), Reference("P01", "B", 2021)]
    cases.append(_case("reference_index_conflict_raises",
                       _expect_raises(EvidenceBindingError,
                                      build_reference_index, bad_refs), True))
    gaps = _selftest_gaps()
    links, dangling = bind_evidence(gaps, index)
    cases.append(_case("bind_total_links", len(links), 3))
    cases.append(_case("bind_valid_links",
                       sum(1 for link in links if link.valid), 3))
    cases.append(_case("bind_no_dangling_clean", len(dangling), 0))
    g_dangle = Gap(gap_id="GX", raw_type="flawed", gap_type="flawed",
                   statement="某项方法存在明显局限",
                   supporting_refs=["PZZ"], confidence="low")
    links_x, dangling_x = bind_evidence([g_dangle], index)
    cases.append(_case("bind_dangling_detected", len(dangling_x), 1))
    cases.append(_case("bind_dangling_reason",
                       dangling_x[0]["reason"], "not_in_reference_pool"))
    cases.append(_case("bind_invalid_link_flag",
                       any(not link.valid for link in links_x), True))
    bip = build_bipartite_index(links)
    cases.append(_case("bipartite_edge_count", bip["edge_count"], 3))
    cases.append(_case("bipartite_g1_degree", bip["gap_degree"].get("G1"), 2))
    cases.append(_case("bipartite_by_ref_p01",
                       bip["by_ref"].get("P01"), ["G1"]))
    cases.append(_case("bipartite_multi_supported",
                       "G1" in bip["multi_supported_gaps"], True))
    weights = compute_link_weights(links)
    cases.append(_case("link_weight_g1_total",
                       weights["per_gap_total"].get("G1"), 1.0, tolerance=1e-9))
    cases.append(_case("link_strength_p01",
                       weights["reference_strength"].get("P01", 0.0) > 0.0, True))

    # --- 空白论证充分性 ---
    min_chars = DEFAULT_MIN_BLANK_CHARS
    thr = DEFAULT_BLANK_SCORE_THRESHOLD
    good_blank = "尚无针对多智能体协作场景的溯源评测集，现有协议仅在单智能体设置下验证"
    a_good = assess_blank_argument("G3", good_blank,
                                   "多智能体协作产出的溯源协议尚未在新场景验证",
                                   index, min_chars=min_chars, threshold=thr)
    cases.append(_case("blank_good_sufficient", a_good.sufficient, True))
    cases.append(_case("blank_good_has_negation", len(a_good.negation_hits) >= 1, True))
    cases.append(_case("blank_good_score_bounded",
                       0.0 <= a_good.score <= 1.0, True))
    a_short = assess_blank_argument("GS", "无", "某项方法缺乏验证",
                                    index, min_chars=min_chars, threshold=thr)
    cases.append(_case("blank_short_not_sufficient", a_short.sufficient, False))
    cases.append(_case("blank_short_missing_length",
                       "length_below_12" in a_short.missing_signals, True))
    cases.append(_case("inline_citation_detected",
                       detect_inline_citation("现有方法（P02）未评估一致性", index), True))
    cases.append(_case("inline_citation_absent",
                       detect_inline_citation("尚无相关研究", index), False))
    a_again = assess_blank_argument("G3", good_blank,
                                    "多智能体协作产出的溯源协议尚未在新场景验证",
                                    index, min_chars=min_chars, threshold=thr)
    cases.append(_case("blank_deterministic",
                       a_good.to_dict(), a_again.to_dict()))
    cases.append(_case("signal_hits_order",
                       collect_signal_hits("缺乏量化依据", ("缺乏", "依据")),
                       ["缺乏", "依据"]))

    # --- 覆盖度与熵 ---
    cases.append(_case("entropy_pair", shannon_entropy([1, 1]), 1.0,
                       tolerance=1e-9))
    cases.append(_case("entropy_single", shannon_entropy([4, 0, 0]), 0.0,
                       tolerance=1e-9))
    cases.append(_case("entropy_three", shannon_entropy([1, 1, 2]), 1.5,
                       tolerance=1e-9))
    cov = compute_coverage(gaps, min_types=MIN_TYPE_COVERAGE)
    cases.append(_case("coverage_all_three", cov.coverage_count, 3))
    cases.append(_case("coverage_ratio_full", cov.coverage_ratio, 1.0,
                       tolerance=1e-9))
    cases.append(_case("coverage_min_met", cov.min_coverage_met, True))
    cases.append(_case("coverage_gap_total", cov.gap_total, 3))
    cov_two = compute_coverage([gaps[0], gaps[1]], min_types=MIN_TYPE_COVERAGE)
    cases.append(_case("coverage_two_types", cov_two.coverage_count, 2))
    cases.append(_case("coverage_two_ratio", cov_two.coverage_ratio, 2 / 3,
                       tolerance=1e-9))
    cov_one = compute_coverage([gaps[0]], min_types=MIN_TYPE_COVERAGE)
    cases.append(_case("coverage_single_not_met", cov_one.min_coverage_met, False))
    cases.append(_case("coverage_entropy_bounded",
                       0.0 <= cov.normalized_entropy <= 1.0, True))
    cases.append(_case("coverage_bad_min_raises",
                       _expect_raises(CoverageError, compute_coverage, gaps,
                                      min_types=9), True))

    # --- 重复 / 矛盾检测 ---
    dup_gaps = [
        Gap(gap_id="D1", gap_type="unexplored", statement="跨领域幻觉尚缺统一评测基准"),
        Gap(gap_id="D2", gap_type="unexplored", statement="跨领域幻觉尚缺统一评测基准"),
    ]
    cases.append(_case("duplicate_identical_detected",
                       len(detect_duplicate_gaps(dup_gaps,
                                                 threshold=DEFAULT_DUPLICATE_SIMILARITY)) >= 1, True))
    cases.append(_case("duplicate_distinct_none",
                       len(detect_duplicate_gaps(gaps,
                                                 threshold=0.99)), 0))
    dup_id_gaps = [gaps[0], Gap(gap_id="G1", gap_type="flawed",
                                statement="另一项完全不同的陈述内容")]
    bip_clean = build_bipartite_index(links)
    valid_map = {"G1": 2, "G2": 1, "G3": 0}
    blank_map = {"G3": a_good}
    cases.append(_case("contradiction_dup_id",
                       any(c["kind"] == "duplicate_gap_id"
                           for c in detect_contradictions(
                               dup_id_gaps, bip_clean, valid_map, blank_map)), True))
    high_no_ev = [Gap(gap_id="H1", gap_type="unexplored",
                      statement="某方向尚无研究", confidence="high")]
    cases.append(_case("contradiction_high_no_evidence",
                       any(c["kind"] == "high_confidence_without_evidence"
                           for c in detect_contradictions(
                               high_no_ev, {"by_ref": {}}, {}, {})), True))
    cases.append(_case("contradiction_clean_none",
                       len(detect_contradictions(gaps, bip_clean,
                                                 valid_map, blank_map)), 0))
    cases.append(_case("statement_similarity_identical",
                       statement_similarity("a b c", "a b c"), 1.0,
                       tolerance=1e-9))

    # --- schema 校验与评分 ---
    issues_clean = []
    for i, g in enumerate(gaps):
        issues_clean.extend(validate_gap(
            g, index=i, min_statement_chars=DEFAULT_MIN_STATEMENT_CHARS,
            valid_support=valid_map.get(g.gap_id, 0),
            blank_assessment=blank_map.get(g.gap_id), dangling_for_gap=0))
    cases.append(_case("validate_clean_no_errors",
                       sum(1 for x in issues_clean if x["level"] == "error"), 0))
    no_ev = Gap(gap_id="NE", gap_type="unexplored", statement="某方向尚无研究",
                confidence="low")
    issues_ne = validate_gap(no_ev, index=0,
                             min_statement_chars=DEFAULT_MIN_STATEMENT_CHARS,
                             valid_support=0, blank_assessment=None,
                             dangling_for_gap=0)
    cases.append(_case("validate_no_source_gap_error",
                       any(x["level"] == "error" and "无源" in x["message"]
                           for x in issues_ne), True))
    s_g1 = score_gap(gaps[0], valid_support=2, blank_assessment=None)
    s_g2 = score_gap(gaps[1], valid_support=1, blank_assessment=a_good)
    cases.append(_case("score_bounded_g1", 0.0 <= s_g1["evidence_score"] <= 1.0, True))
    cases.append(_case("score_more_support_higher",
                       s_g1["evidence_score"] > score_gap(
                           Gap(gap_id="Z", confidence="high"),
                           valid_support=0, blank_assessment=None)["evidence_score"],
                       True))
    ranked = rank_gap_scores([s_g1, s_g2])
    cases.append(_case("rank_first_is_one", ranked[0]["rank"], 1))
    cases.append(_case("score_summary_count",
                       score_summary(ranked)["count"], 2))

    # --- 数据模型往返 ---
    cases.append(_case("roundtrip_reference",
                       Reference.from_dict(refs[0].to_dict()).to_dict(),
                       refs[0].to_dict()))
    cases.append(_case("roundtrip_gap",
                       Gap.from_dict(gaps[1].to_dict()).to_dict(), gaps[1].to_dict()))
    cases.append(_case("roundtrip_link",
                       EvidenceLink.from_dict(links[0].to_dict()).to_dict(),
                       links[0].to_dict()))
    cases.append(_case("roundtrip_blank",
                       BlankArgumentAssessment.from_dict(a_good.to_dict()).to_dict(),
                       a_good.to_dict()))
    cases.append(_case("roundtrip_coverage",
                       CoverageMetrics.from_dict(cov.to_dict()).to_dict(),
                       cov.to_dict()))
    dataset = GapDataset(project_title="自检", synthetic=True,
                         notice=SELFTEST_NOTICE, data_origin="SYNTHETIC_SELFTEST",
                         references=refs, gaps=gaps,
                         config={"min_type_coverage": MIN_TYPE_COVERAGE, "k": 1})
    cases.append(_case("roundtrip_dataset",
                       GapDataset.from_dict(dataset.to_dict()).to_dict(),
                       dataset.to_dict()))

    # --- 渲染 ---
    rows = render_gap_rows(gaps, links, dangling, blank_map,
                           {s["gap_id"]: s for s in ranked})
    cases.append(_case("render_gap_rows_count", len(rows), 3))
    cases.append(_case("render_link_rows_count", len(render_link_rows(links)), 3))
    report = render_markdown(dataset, cov, rows, bip_clean, weights,
                             [], [], [], issues_clean,
                             [Check("self_test_check", True, "自测构造")],
                             dataset.config)
    cases.append(_case("render_report_has_gap_ids",
                       all(g.gap_id in report for g in gaps), True))
    cases.append(_case("render_report_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:8] in report, True))
    cases.append(_case("render_report_has_coverage",
                       "覆盖类数" in report, True))
    metrics = render_metrics_payload(cov, bip_clean, weights, ranked, [], [], [])
    cases.append(_case("render_metrics_keys",
                       all(k in metrics for k in ("coverage", "scores", "counts")), True))
    ver = render_verification_payload(issues_clean, [], [], [], blank_map, {})
    cases.append(_case("render_verification_error_zero",
                       ver["error_count"], 0))
    cases.append(_case("render_selftest_payload",
                       render_self_test_payload([{"passed": True}])["total"], 1))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤实现
# ---------------------------------------------------------------------------


class Step005(Step):
    """005 gap_identification：三类缺口分类、证据绑定、覆盖度与关系核验。"""

    SPEC_NUM = 5  # 与 steps_data.py 的 num=5 对应（审计按字面量校验）
    requires_human = False
    description = ("归纳三类研究缺口，校验每条 gap 的支撑文献或空白论证，"
                   "计算类别覆盖度与 gap↔文献多对多关系")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: GapDataset | None = None
        self.reference_index: dict[str, Reference] = {}
        self.links: list[EvidenceLink] = []
        self.dangling: list[dict[str, Any]] = []
        self.bipartite: dict[str, Any] = {}
        self.link_weights: dict[str, Any] = {}
        self.blank_map: dict[str, BlankArgumentAssessment] = {}
        self.valid_support: dict[str, int] = {}
        self.scores: list[dict[str, Any]] = []
        self.coverage = CoverageMetrics()
        self.duplicates: list[dict[str, Any]] = []
        self.contradictions: list[dict[str, Any]] = []
        self.issues: list[dict[str, str]] = []
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.dataset = load_payload(self.ctx, self.config)
        self.reference_index = build_reference_index(self.dataset.references)
        self.upstream = probe_upstream(self.ctx, self.reference_index)

    def _analyze(self) -> None:
        assert self.dataset is not None
        gaps = self.dataset.gaps
        self.links, self.dangling = bind_evidence(gaps, self.reference_index)
        self.bipartite = build_bipartite_index(self.links)
        self.link_weights = compute_link_weights(self.links)
        for link in self.links:
            if link.valid:
                self.valid_support[link.gap_id] = \
                    self.valid_support.get(link.gap_id, 0) + 1
        for gap in gaps:
            if gap.has_blank:
                self.blank_map[gap.gap_id] = assess_blank_argument(
                    gap.gap_id, gap.blank_argument, gap.statement,
                    self.reference_index,
                    min_chars=int(self.config["min_blank_chars"]),
                    threshold=float(self.config["blank_score_threshold"]))
        self.coverage = compute_coverage(
            gaps, min_types=int(self.config["min_type_coverage"]))
        self.duplicates = detect_duplicate_gaps(
            gaps, threshold=float(self.config["duplicate_similarity"]))
        self.contradictions = detect_contradictions(
            gaps, self.bipartite, self.valid_support, self.blank_map)
        dangling_by_gap: dict[str, int] = {}
        for item in self.dangling:
            dangling_by_gap[item["gap_id"]] = \
                dangling_by_gap.get(item["gap_id"], 0) + 1
        self.issues = []
        for i, ref in enumerate(self.dataset.references):
            self.issues.extend(validate_reference(ref, index=i))
        for i, gap in enumerate(gaps):
            self.issues.extend(validate_gap(
                gap, index=i,
                min_statement_chars=int(self.config["min_statement_chars"]),
                valid_support=self.valid_support.get(gap.gap_id, 0),
                blank_assessment=self.blank_map.get(gap.gap_id),
                dangling_for_gap=dangling_by_gap.get(gap.gap_id, 0)))
        errors = [issue for issue in self.issues if issue["level"] == "error"]
        if errors:
            raise GapSchemaError(
                "输入材料不满足 005 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e["message"]) for e in errors[:12]))
        self.scores = rank_gap_scores([
            score_gap(gap,
                      valid_support=self.valid_support.get(gap.gap_id, 0),
                      blank_assessment=self.blank_map.get(gap.gap_id))
            for gap in gaps
        ])

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        rows = render_gap_rows(self.dataset.gaps, self.links, self.dangling,
                               self.blank_map,
                               {s["gap_id"]: s for s in self.scores})
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_main_payload(self.dataset, self.coverage, self.links,
                                self.dangling, self.blank_map, self.scores,
                                self.duplicates, self.contradictions,
                                self.bipartite)))
        written.append(store.write_csv(
            ARTIFACT_GAP_CSV, rows,
            fieldnames=["gap_id", "gap_type", "type_label", "raw_type",
                        "statement", "supporting_refs", "valid_support_refs",
                        "n_valid_support", "dangling_refs", "has_blank",
                        "blank_score", "blank_sufficient", "confidence",
                        "evidence_score", "rank", "classification_source"]))
        written.append(store.write_jsonl(
            ARTIFACT_LINK_JSONL, render_link_rows(self.links)))
        written.append(store.write_json(
            ARTIFACT_METRICS_JSON,
            render_metrics_payload(self.coverage, self.bipartite,
                                   self.link_weights, self.scores,
                                   self.duplicates, self.contradictions,
                                   self.dangling)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.issues, self.duplicates,
                                        self.contradictions, self.dangling,
                                        self.blank_map, self.upstream)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 报告内渲染验收断言表存在自引用：两遍渲染使表内状态与最终一致。
        preview = self._checks(report_text="")
        preview_report = render_markdown(
            self.dataset, self.coverage, rows, self.bipartite,
            self.link_weights, self.duplicates, self.contradictions,
            self.dangling, self.issues, preview, self.config)
        written.append(store.write_text(ARTIFACT_REPORT_MD, preview_report))
        final = self._checks(report_text=preview_report)
        final_report = render_markdown(
            self.dataset, self.coverage, rows, self.bipartite,
            self.link_weights, self.duplicates, self.contradictions,
            self.dangling, self.issues, final, self.config)
        store.write_text(ARTIFACT_REPORT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_optional=UPSTREAM_STEP)
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "gap_count": len(self.dataset.gaps),
                "reference_count": len(self.dataset.references),
                "coverage_count": self.coverage.coverage_count,
                "coverage_ratio": round(self.coverage.coverage_ratio, 6),
                "coverage_entropy": round(self.coverage.entropy, 6),
                "min_coverage_met": self.coverage.min_coverage_met,
                "valid_link_count": self.bipartite.get("edge_count", 0),
                "dangling_count": len(self.dangling),
                "duplicate_count": len(self.duplicates),
                "contradiction_count": len(self.contradictions),
                "blank_assessment_count": len(self.blank_map),
                "schema_warning_count": sum(1 for i in self.issues
                                            if i["level"] == "warning"),
                "upstream_used": self.upstream.get("used", False),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="gap 陈述、类型、支撑文献、空白论证均来自输入材料；程序只做"
                 "分类、绑定、充分性/覆盖度/多对多关系计算与渲染，不代写研究内容",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 005 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_REPORT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        gaps = dataset.gaps

        checks.append(Check(
            "gap_count_positive", len(gaps) > 0,
            f"gap 候选数 {len(gaps)}", ARTIFACT_JSON))
        checks.append(Check(
            "all_gaps_have_valid_type",
            bool(gaps) and all(g.gap_type in GAP_TYPE_SET for g in gaps),
            f"合法类型 {sum(1 for g in gaps if g.gap_type in GAP_TYPE_SET)}/{len(gaps)}",
            ARTIFACT_JSON))
        checks.append(Check(
            "every_gap_has_evidence_or_blank",
            bool(gaps) and all(gap_evidence_sufficient(
                g, self.valid_support.get(g.gap_id, 0),
                self.blank_map.get(g.gap_id)) for g in gaps),
            "每条 gap 至少有一条有效支撑文献或一条充分的空白论证",
            ARTIFACT_JSON))
        checks.append(Check(
            "blank_arguments_sufficient",
            all(a.sufficient for a in self.blank_map.values()),
            f"空白论证充分 {sum(1 for a in self.blank_map.values() if a.sufficient)}"
            f"/{len(self.blank_map)}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "coverage_at_least_two_types",
            self.coverage.coverage_count >= int(self.config["min_type_coverage"]),
            f"覆盖类数 {self.coverage.coverage_count}，"
            f"要求 >= {self.config['min_type_coverage']}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "coverage_metrics_recomputable",
            compute_coverage(gaps,
                             min_types=int(self.config["min_type_coverage"])).to_dict()
            == self.coverage.to_dict(),
            "从 gap 清单重算覆盖度与写入值一致", ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "evidence_links_bound_to_pool",
            all(link.ref_id in self.reference_index
                for link in self.links if link.valid),
            "全部有效关系边指向文献池内条目", ARTIFACT_LINK_JSONL))
        checks.append(Check(
            "no_dangling_references", not self.dangling,
            f"悬空引用 {len(self.dangling)} 条", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_unresolved_duplicates", not self.duplicates,
            f"重复记录 {len(self.duplicates)} 条", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_unresolved_contradictions", not self.contradictions,
            f"矛盾记录 {len(self.contradictions)} 条", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "multi_to_multi_relation_present",
            bool(self.bipartite.get("multi_supported_gaps")) or
            bool(self.bipartite.get("multi_gap_refs")),
            f"多支撑 gap {len(self.bipartite.get('multi_supported_gaps', []))}，"
            f"多 gap 文献 {len(self.bipartite.get('multi_gap_refs', []))}",
            ARTIFACT_JSON))
        checks.append(Check(
            "structured_json_roundtrip",
            GapDataset.from_dict(
                self.store.read_json(ARTIFACT_JSON)["dataset_roundtrip"]).to_dict()
            == self.store.read_json(ARTIFACT_JSON)["dataset_roundtrip"],
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_JSON))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_GAP_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "csv_row_count_matches", len(csv_rows) == len(gaps),
            f"CSV 行数 {len(csv_rows)} 应等于 gap 数 {len(gaps)}",
            ARTIFACT_GAP_CSV))
        checks.append(Check(
            "link_jsonl_row_count_matches",
            len(io.read_jsonl(self.store.resolve(ARTIFACT_LINK_JSONL)))
            == len(self.links),
            f"关系 JSONL 行数应等于关系边数 {len(self.links)}",
            ARTIFACT_LINK_JSONL))
        checks.append(Check(
            "markdown_contains_all_gap_ids",
            bool(report_text) and all(g.gap_id in report_text for g in gaps),
            "Markdown 报告包含全部 gap_id", ARTIFACT_REPORT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text) and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_REPORT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"报告声明数据来源 {dataset.data_origin}", ARTIFACT_REPORT_MD))
        checks.append(Check(
            "coverage_entropy_bounded",
            0.0 <= self.coverage.normalized_entropy <= 1.0,
            f"归一熵 {self.coverage.normalized_entropy:.4f}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and
            all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step005


# ---------------------------------------------------------------------------
# 14. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 005 gap_identification：三类缺口分类、证据绑定与覆盖度核验")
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
