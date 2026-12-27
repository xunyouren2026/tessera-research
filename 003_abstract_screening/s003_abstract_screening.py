# -*- coding: utf-8 -*-
"""步骤 003/100 · abstract_screening（摘要筛查与三档相关性标记）。

规格（唯一来源是项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 扫读 30-50 篇摘要，标记相关/可能相关/不相关
    输入  : 002 检索结果
    输出  : 带相关性标记的摘要清单
    产物  : outputs/003_abstract_screening.csv
    验收  : 每篇有三档标记之一；相关+可能相关合计 >= 10 篇

本模块把"摘要清单 + 主题关键词 + 双人独立标记"变成一份可复算、可追溯、
带显式理由的筛查记录。真实实现的内容：

    * 摘要记录 schema：每篇带 id / 标题 / 摘要 / DOI / 年份 / 来源库 / 两位
      标记员的独立三档标签；DOI 与标题都做规范化，产出稳定判重键。
    * 三档判定规则引擎：对每个主题关键词在标题/摘要中的命中做加权计分，
      按可配置阈值落入 relevant / possibly / irrelevant，逐篇生成可解释的
      理由字段（规则号、命中词及所在字段、加权分、阈值、档位含义）。
    * 判重：规范化 DOI 精确匹配 + 标题指纹的 Jaro-Winkler / 词元 Jaccard
      模糊匹配，用并查集求连通分量，保留簇内首条，记录重复簇与移除原因。
    * 双人标记与分歧检测：校验标签合法性，构造混淆矩阵，真实计算 Cohen's
      kappa（含 po / pe 与边缘期望），列出全部分歧，分歧以可复算规则引擎
      结果仲裁并记录 adjudicated 标记。
    * 计数与比例统计：三档计数、纳入数、三档比例、一致率、规则与终裁对齐率。
    * PRISMA 前置计数：identified / duplicates_removed / screened / excluded /
      included，并校验两条守恒恒等式是否成立。
    * 多格式渲染：主 CSV、结构化 JSON、判定明细 JSON、重复簇 JSON、一致性
      JSON、PRISMA JSON、统计 JSON、核验 JSON、自测 JSON、Markdown 报告。

明确不做、也绝不伪装做的事：
    * 不代研究者通读全文做语义判断；关键词命中是透明启发式，报告会写出
      所用关键词、权重与阈值，并把"机器判定"与"人工标记"分列保存。
    * 不把"DOI 格式合法"说成"文献已查证"；本步只做标识符规范化。
    * 不凭空生成三档标记或合成结论；摘要、主题词、双人标签均来自
      ``selftest_inputs/003_input.json``（自检）或 ``inputs/003_input.json``
      （真实），缺输入即由框架抛 EvidenceError 阻塞。
    * 不把合成自检产物当科研证据：自检模式每个产物都声明 SYNTHETIC。

模块自包含：除执行框架外只用标准库；所有规范化、相似度、规则引擎、
并查集、kappa、PRISMA、渲染、自测均在本文件内联实现，可直接单跑：

    python 003_abstract_screening/s003_abstract_screening.py --self-test
    python 003_abstract_screening/s003_abstract_screening.py --selftest
    python -m research_agent run 003 --selftest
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

# 本实现文件位于步骤自己的文件夹内（003_abstract_screening/），不是 Python 包。
# 加入项目根，使 `python 003_abstract_screening/s003_abstract_screening.py`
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

STEP_NUM = 3
SLUG = "abstract_screening"

# 主产物名与 steps_data.py 中 artifact 去掉 outputs/ 前缀后完全一致；
# _write() 会再用 spec_of(STEP_NUM).artifact_rel 取一次，确保二者恒等。
ARTIFACT_CSV = "003_abstract_screening.csv"
ARTIFACT_JSON = "003_abstract_screening.json"
ARTIFACT_DECISIONS = "003_decisions.json"
ARTIFACT_DUPLICATES = "003_duplicates.json"
ARTIFACT_AGREEMENT = "003_agreement.json"
ARTIFACT_PRISMA = "003_prisma.json"
ARTIFACT_STATS = "003_stats.json"
ARTIFACT_VERIFICATION = "003_verification.json"
ARTIFACT_SELFTEST = "003_self_test.json"
ARTIFACT_MARKDOWN = "003_screening.md"

INPUT_NAME = "003_input"

# 三档标记：顺序固定，供混淆矩阵与 kappa 使用。
TIERS = ("relevant", "possibly", "irrelevant")
DECISIONS = frozenset(TIERS)
DECISION_LABELS = {
    "relevant": "相关",
    "possibly": "可能相关",
    "irrelevant": "不相关",
}

# 规则号：R1 达到相关阈值；R2 达到可能相关阈值；R3 两者都未达到。
RULE_RELEVANT = "R1"
RULE_POSSIBLE = "R2"
RULE_IRRELEVANT = "R3"

# 方法学默认参数，均可被 ctx.config_value() / config.json 覆盖。
DEFAULT_RELEVANT_MIN = 6       # 加权分 >= 6 -> relevant
DEFAULT_POSSIBLE_MIN = 2       # 加权分 >= 2 -> possibly
DEFAULT_MIN_INCLUDE = 10       # 相关 + 可能相关 下限（core 默认同值）
DEFAULT_TITLE_SIM = 0.88       # 标题 Jaro-Winkler 判重阈值（core 默认同值）
DEFAULT_TITLE_JACCARD_MIN = 0.85
TITLE_WEIGHT = 3               # 标题命中一个主题词的权重
ABSTRACT_WEIGHT = 1            # 摘要命中一个主题词的权重
MIN_ABSTRACTS = 30             # 职责要求扫读 30-50 篇
MAX_ABSTRACTS = 50
MIN_KEYWORD_CHARS = 2

REVIEWER_KEYS = ("reviewer_a", "reviewer_b")
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_PATTERN = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*|DOI:\s*)(10\.\d{4,9}/\S+)",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"(?:19|20)\d{2}")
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
    "record_id", "doi_normalized", "title", "title_normalized", "year",
    "venue", "source_db", "hit_count", "weighted_score", "matched_keywords",
    "title_hits", "abstract_hits", "machine_decision", "rule_id", "reason",
    "reviewer_a", "reviewer_b", "agreement", "final_decision", "adjudicated",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ScreeningSchemaError(ValueError):
    """摘要记录或整体输入不符合本步骤 schema。"""


class DecisionError(ValueError):
    """三档标记值非法，或决策记录自相矛盾。"""


class ThresholdError(ValueError):
    """三档判定阈值配置非法（例如相关阈值不大于可能相关阈值）。"""


class DuplicateError(ValueError):
    """判重输入或重复簇构造失败。"""


class LabelError(ValueError):
    """双人标记字段缺失、非法或长度不匹配。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class KeywordHit:
    """一个主题关键词在某条摘要中的命中明细。

    ``field`` 取 "title" / "abstract"；``weight`` 是该字段对应的加权分。
    同一关键词只计一次，优先取标题（权重更高），保证可复算。
    """

    keyword: str = ""
    field: str = ""
    weight: int = 0

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "keyword": self.keyword,
            "field": self.field,
            "weight": int(self.weight),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "KeywordHit":
        return cls(
            keyword=str(payload.get("keyword", "")),
            field=str(payload.get("field", "")),
            weight=int(payload.get("weight", 0)),
        )


@dataclass
class AbstractRecord:
    """一篇待筛查摘要的规范化记录。

    ``doi`` 是规范化后的 DOI（无前缀、小写）；``title_norm`` 是标题指纹；
    ``fingerprint`` 是标题指纹的 FNV-1a 十六进制值，作为无 DOI 时的判重键。
    ``reviewer_a`` / ``reviewer_b`` 来自研究者录入，程序不代填。
    """

    record_id: str = ""
    title: str = ""
    abstract: str = ""
    doi_raw: str = ""
    doi: str = ""
    year: int = 0
    venue: str = ""
    source_db: str = ""
    title_norm: str = ""
    fingerprint: str = ""
    reviewer_a: str = ""
    reviewer_b: str = ""
    missing_fields: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "record_id": self.record_id,
            "title": self.title,
            "abstract": self.abstract,
            "doi_raw": self.doi_raw,
            "doi": self.doi,
            "year": int(self.year),
            "venue": self.venue,
            "source_db": self.source_db,
            "title_norm": self.title_norm,
            "fingerprint": self.fingerprint,
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "missing_fields": list(self.missing_fields),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AbstractRecord":
        return cls(
            record_id=str(payload.get("record_id", "")),
            title=str(payload.get("title", "")),
            abstract=str(payload.get("abstract", "")),
            doi_raw=str(payload.get("doi_raw", "")),
            doi=str(payload.get("doi", "")),
            year=int(payload.get("year", 0)),
            venue=str(payload.get("venue", "")),
            source_db=str(payload.get("source_db", "")),
            title_norm=str(payload.get("title_norm", "")),
            fingerprint=str(payload.get("fingerprint", "")),
            reviewer_a=str(payload.get("reviewer_a", "")),
            reviewer_b=str(payload.get("reviewer_b", "")),
            missing_fields=[str(x) for x in payload.get("missing_fields", [])],
        )

    @property
    def identity_key(self) -> str:
        """判重稳定键：有 DOI 用 DOI，否则退化到标题指纹。"""
        if self.doi:
            return "doi:" + self.doi
        return "ti:" + self.fingerprint


@dataclass
class ScreeningDecision:
    """一条三档判定：机器规则结果、双人标记、分歧仲裁与可解释理由。"""

    record_id: str = ""
    matched_keywords: list[str] = field(default_factory=list)
    title_hits: int = 0
    abstract_hits: int = 0
    hit_count: int = 0
    weighted_score: int = 0
    machine_decision: str = ""
    rule_id: str = ""
    reason: str = ""
    reviewer_a: str = ""
    reviewer_b: str = ""
    agreement: bool = False
    final_decision: str = ""
    adjudicated: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "record_id": self.record_id,
            "matched_keywords": list(self.matched_keywords),
            "title_hits": int(self.title_hits),
            "abstract_hits": int(self.abstract_hits),
            "hit_count": int(self.hit_count),
            "weighted_score": int(self.weighted_score),
            "machine_decision": self.machine_decision,
            "rule_id": self.rule_id,
            "reason": self.reason,
            "reviewer_a": self.reviewer_a,
            "reviewer_b": self.reviewer_b,
            "agreement": bool(self.agreement),
            "final_decision": self.final_decision,
            "adjudicated": bool(self.adjudicated),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningDecision":
        return cls(
            record_id=str(payload.get("record_id", "")),
            matched_keywords=[str(x) for x in payload.get("matched_keywords", [])],
            title_hits=int(payload.get("title_hits", 0)),
            abstract_hits=int(payload.get("abstract_hits", 0)),
            hit_count=int(payload.get("hit_count", 0)),
            weighted_score=int(payload.get("weighted_score", 0)),
            machine_decision=str(payload.get("machine_decision", "")),
            rule_id=str(payload.get("rule_id", "")),
            reason=str(payload.get("reason", "")),
            reviewer_a=str(payload.get("reviewer_a", "")),
            reviewer_b=str(payload.get("reviewer_b", "")),
            agreement=bool(payload.get("agreement", False)),
            final_decision=str(payload.get("final_decision", "")),
            adjudicated=bool(payload.get("adjudicated", False)),
        )


@dataclass
class DuplicateCluster:
    """一个重复连通分量：保留首条，其余为被判重移除的记录。"""

    canonical_id: str = ""
    member_ids: list[str] = field(default_factory=list)
    removed_ids: list[str] = field(default_factory=list)
    basis: str = ""
    similarity: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "canonical_id": self.canonical_id,
            "member_ids": list(self.member_ids),
            "removed_ids": list(self.removed_ids),
            "basis": self.basis,
            "similarity": float(self.similarity),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateCluster":
        return cls(
            canonical_id=str(payload.get("canonical_id", "")),
            member_ids=[str(x) for x in payload.get("member_ids", [])],
            removed_ids=[str(x) for x in payload.get("removed_ids", [])],
            basis=str(payload.get("basis", "")),
            similarity=float(payload.get("similarity", 0.0)),
        )


@dataclass
class ScreeningStats:
    """计数、比例与双人一致性的真实量化结果。"""

    total: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    include_count: int = 0
    ratios: dict[str, float] = field(default_factory=dict)
    cohens_kappa: float = 0.0
    observed_agreement: float = 0.0
    expected_agreement: float = 0.0
    agreement_rate: float = 0.0
    disagreement_count: int = 0
    adjudicated_count: int = 0
    machine_final_alignment: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "total": int(self.total),
            "counts": dict(self.counts),
            "include_count": int(self.include_count),
            "ratios": dict(self.ratios),
            "cohens_kappa": float(self.cohens_kappa),
            "observed_agreement": float(self.observed_agreement),
            "expected_agreement": float(self.expected_agreement),
            "agreement_rate": float(self.agreement_rate),
            "disagreement_count": int(self.disagreement_count),
            "adjudicated_count": int(self.adjudicated_count),
            "machine_final_alignment": float(self.machine_final_alignment),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningStats":
        return cls(
            total=int(payload.get("total", 0)),
            counts={str(k): int(v) for k, v in payload.get("counts", {}).items()},
            include_count=int(payload.get("include_count", 0)),
            ratios={str(k): float(v) for k, v in payload.get("ratios", {}).items()},
            cohens_kappa=float(payload.get("cohens_kappa", 0.0)),
            observed_agreement=float(payload.get("observed_agreement", 0.0)),
            expected_agreement=float(payload.get("expected_agreement", 0.0)),
            agreement_rate=float(payload.get("agreement_rate", 0.0)),
            disagreement_count=int(payload.get("disagreement_count", 0)),
            adjudicated_count=int(payload.get("adjudicated_count", 0)),
            machine_final_alignment=float(payload.get("machine_final_alignment", 0.0)),
        )


@dataclass
class PrismaCounts:
    """PRISMA 前置（识别 -> 筛查 -> 纳入）计数与守恒校验。"""

    identified: int = 0
    duplicates_removed: int = 0
    screened: int = 0
    excluded: int = 0
    included: int = 0
    identity_ok: bool = False
    balance_ok: bool = False
    identity_detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "identified": int(self.identified),
            "duplicates_removed": int(self.duplicates_removed),
            "screened": int(self.screened),
            "excluded": int(self.excluded),
            "included": int(self.included),
            "identity_ok": bool(self.identity_ok),
            "balance_ok": bool(self.balance_ok),
            "identity_detail": self.identity_detail,
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PrismaCounts":
        return cls(
            identified=int(payload.get("identified", 0)),
            duplicates_removed=int(payload.get("duplicates_removed", 0)),
            screened=int(payload.get("screened", 0)),
            excluded=int(payload.get("excluded", 0)),
            included=int(payload.get("included", 0)),
            identity_ok=bool(payload.get("identity_ok", False)),
            balance_ok=bool(payload.get("balance_ok", False)),
            identity_detail=str(payload.get("identity_detail", "")),
        )


@dataclass
class ScreeningDataset:
    """一次摘要筛查的完整状态：输入、去重结果、判定、统计、PRISMA。"""

    project_title: str = ""
    protocol: str = ""
    reference_date: str = ""
    topic_keywords: list[str] = field(default_factory=list)
    identified_count: int = 0
    reviewers: list[str] = field(default_factory=list)
    records: list[AbstractRecord] = field(default_factory=list)
    removed_records: list[AbstractRecord] = field(default_factory=list)
    decisions: list[ScreeningDecision] = field(default_factory=list)
    duplicates: list[DuplicateCluster] = field(default_factory=list)
    disagreements: list[dict[str, Any]] = field(default_factory=list)
    stats: ScreeningStats | None = None
    prisma: PrismaCounts | None = None
    issues: list[dict[str, str]] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    source_file: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "project_title": self.project_title,
            "protocol": self.protocol,
            "reference_date": self.reference_date,
            "topic_keywords": list(self.topic_keywords),
            "identified_count": int(self.identified_count),
            "reviewers": list(self.reviewers),
            "records": [r.to_dict() for r in self.records],
            "removed_records": [r.to_dict() for r in self.removed_records],
            "decisions": [d.to_dict() for d in self.decisions],
            "duplicates": [c.to_dict() for c in self.duplicates],
            "disagreements": [dict(x) for x in self.disagreements],
            "stats": self.stats.to_dict() if self.stats else None,
            "prisma": self.prisma.to_dict() if self.prisma else None,
            "issues": [dict(x) for x in self.issues],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "source_file": self.source_file,
            "config": dict(self.config),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ScreeningDataset":
        stats_raw = payload.get("stats")
        prisma_raw = payload.get("prisma")
        return cls(
            project_title=str(payload.get("project_title", "")),
            protocol=str(payload.get("protocol", "")),
            reference_date=str(payload.get("reference_date", "")),
            topic_keywords=[str(x) for x in payload.get("topic_keywords", [])],
            identified_count=int(payload.get("identified_count", 0)),
            reviewers=[str(x) for x in payload.get("reviewers", [])],
            records=[AbstractRecord.from_dict(r) for r in payload.get("records", [])],
            removed_records=[AbstractRecord.from_dict(r)
                             for r in payload.get("removed_records", [])],
            decisions=[ScreeningDecision.from_dict(d)
                       for d in payload.get("decisions", [])],
            duplicates=[DuplicateCluster.from_dict(c)
                        for c in payload.get("duplicates", [])],
            disagreements=[dict(x) for x in payload.get("disagreements", [])],
            stats=ScreeningStats.from_dict(stats_raw) if stats_raw else None,
            prisma=PrismaCounts.from_dict(prisma_raw) if prisma_raw else None,
            issues=[dict(x) for x in payload.get("issues", [])],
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
    """NFKD 分解并去掉组合符号，使带重音字符可与 ASCII 比较。"""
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


def slugify(text: Any, *, max_length: int = 60) -> str:
    """把任意文本转成稳定的 ASCII slug。"""
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return cleaned[:max_length].rstrip("-") or "unnamed"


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
    """给标题生成 16 位十六进制 FNV-1a 64 位指纹，用作稳定判重键。"""
    normalized = normalize_title(text)
    h = 0xCBF29CE484222325
    for byte in normalized.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


# ---------------------------------------------------------------------------
# 4. 标识符规范化（DOI / 年份）
# ---------------------------------------------------------------------------


def parse_doi(raw: Any) -> str:
    """从 DOI 的多种写法中抽出小写裸 DOI，失败返回空串。"""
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
    """本地 DOI 语法校验。注意：格式合法不等于文献真实存在。"""
    if not isinstance(doi, str) or not doi:
        return False
    if not DOI_PATTERN.match(doi):
        return False
    prefix, _, suffix = doi.partition("/")
    registrant = prefix[3:]
    return registrant.isdigit() and 4 <= len(registrant) <= 9 and bool(suffix.strip())


def normalize_doi(raw: Any) -> str:
    """规范化 DOI：解析 + 语法校验；不合规返回空串（显式缺失）。"""
    doi = parse_doi(raw)
    return doi if doi and validate_doi(doi) else ""


def normalize_year(value: Any) -> int:
    """把多种年份写法解析为四位整数；无法解析返回 0（显式缺失）。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if 1900 <= value <= 2100 else 0
    text = normalize_whitespace(value)
    if not text:
        return 0
    match = YEAR_PATTERN.search(text)
    if match:
        parsed = int(match.group(0))
        return parsed if 1900 <= parsed <= 2100 else 0
    return 0


def phrase_in_text(phrase: Any, text: Any) -> bool:
    """判断主题词是否出现在文本中：短语/中文走子串，英文单词走词边界。"""
    p = fold_unicode(phrase).strip().lower()
    t = fold_unicode(text).lower()
    if not p or not t:
        return False
    if " " in p or CJK_RANGE.search(p):
        return p in t
    return re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", t) is not None


# ---------------------------------------------------------------------------
# 5. 三档判定规则引擎（可解释规则 + 理由字段）
# ---------------------------------------------------------------------------


def compute_relevance_score(title: Any, abstract: Any,
                            keywords: Sequence[str]) -> tuple[int, int, list[KeywordHit], int, int]:
    """对一条摘要按主题关键词加权计分。

    返回 ``(weighted_score, hit_count, details, title_hits, abstract_hits)``。
    同一关键词只计一次，标题命中优先（权重 3），否则摘要命中（权重 1）。
    计分完全由命中明细构成，可用 details 逐项复算。
    """
    details: list[KeywordHit] = []
    seen: set[str] = set()
    for raw_keyword in keywords:
        keyword = normalize_whitespace(raw_keyword)
        if len(keyword) < MIN_KEYWORD_CHARS or keyword in seen:
            continue
        seen.add(keyword)
        if phrase_in_text(keyword, title):
            details.append(KeywordHit(keyword, "title", TITLE_WEIGHT))
        elif phrase_in_text(keyword, abstract):
            details.append(KeywordHit(keyword, "abstract", ABSTRACT_WEIGHT))
    weighted = sum(hit.weight for hit in details)
    title_hits = sum(1 for hit in details if hit.field == "title")
    abstract_hits = sum(1 for hit in details if hit.field == "abstract")
    return weighted, len(details), details, title_hits, abstract_hits


def validate_thresholds(relevant_min: int, possible_min: int) -> dict[str, int]:
    """校验阈值：相关阈值必须严格大于可能相关阈值，且均非负。"""
    if not isinstance(relevant_min, int) or not isinstance(possible_min, int):
        raise ThresholdError("三档阈值必须是整数")
    if possible_min < 0 or relevant_min <= possible_min:
        raise ThresholdError("需满足 relevant_min > possible_min >= 0")
    checked = {"relevant_min": relevant_min, "possible_min": possible_min}
    return checked


def build_rule_reason(rule_id: str, decision: str, weighted: int,
                      hit_count: int, details: Sequence[KeywordHit],
                      relevant_min: int, possible_min: int,
                      abstract_present: bool) -> str:
    """把一次判定展开成人类可读、可复核的理由文字。"""
    title_words = [h.keyword for h in details if h.field == "title"]
    abstract_words = [h.keyword for h in details if h.field == "abstract"]
    parts = [f"规则 {rule_id}："]
    parts.append(f"标题命中 {len(title_words)} 词（{', '.join(title_words) or '无'}），")
    parts.append(f"摘要命中 {len(abstract_words)} 词（{', '.join(abstract_words) or '无'}）；")
    parts.append(f"加权分 {weighted}（标题词×{TITLE_WEIGHT}、摘要词×{ABSTRACT_WEIGHT}），")
    parts.append(f"命中词数 {hit_count}；")
    parts.append(f"阈值 相关≥{relevant_min} / 可能相关≥{possible_min}，")
    parts.append(f"故判为{DECISION_LABELS.get(decision, decision)}。")
    if not abstract_present:
        parts.append("注意：该记录摘要缺失，仅依据标题判定。")
    return "".join(parts)


def decide_tier(weighted: int, hit_count: int, details: Sequence[KeywordHit], *,
                relevant_min: int, possible_min: int,
                abstract_present: bool = True) -> tuple[str, str, str]:
    """三档规则引擎：R1 相关 / R2 可能相关 / R3 不相关，并返回理由。"""
    validate_thresholds(relevant_min, possible_min)
    if weighted >= relevant_min:
        decision, rule_id = "relevant", RULE_RELEVANT
    elif weighted >= possible_min:
        decision, rule_id = "possibly", RULE_POSSIBLE
    else:
        decision, rule_id = "irrelevant", RULE_IRRELEVANT
    reason = build_rule_reason(rule_id, decision, weighted, hit_count, details,
                               relevant_min, possible_min, abstract_present)
    return decision, rule_id, reason


# ---------------------------------------------------------------------------
# 6. 判重：并查集连通分量（DOI 精确 + 标题模糊）
# ---------------------------------------------------------------------------


def deduplicate_records(records: Sequence[AbstractRecord], *,
                        sim_threshold: float = DEFAULT_TITLE_SIM,
                        jaccard_min: float = DEFAULT_TITLE_JACCARD_MIN
                        ) -> tuple[list[AbstractRecord], list[DuplicateCluster],
                                   list[AbstractRecord]]:
    """返回 ``(保留记录, 重复簇, 被移除记录)``。

    先用规范化 DOI 精确合并，再对尚未同簇的记录对做标题指纹
    Jaro-Winkler 与词元 Jaccard 双阈值合并；每个连通分量保留输入顺序
    最靠前的一条，其余记录显式移除并记录重复簇。
    """
    n = len(records)
    if n == 0:
        return [], [], []
    parent = list(range(n))
    basis = [""] * n
    similarity: dict[int, float] = {}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int, why: str, sim: float) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ra > rb:
            ra, rb = rb, ra
        parent[rb] = ra
        if not basis[ra]:
            basis[ra] = why
        similarity[ra] = max(similarity.get(ra, 0.0), sim)

    doi_index: dict[str, int] = {}
    for i, record in enumerate(records):
        key = "doi:" + record.doi if record.doi else ""
        if not key:
            continue
        if key in doi_index:
            union(i, doi_index[key], "doi_exact", 1.0)
        else:
            doi_index[key] = i

    for i in range(n):
        for j in range(i + 1, n):
            if find(i) == find(j):
                continue
            sim = jaro_winkler(records[i].title_norm, records[j].title_norm)
            if sim < sim_threshold:
                continue
            jac = token_jaccard(records[i].title, records[j].title)
            if jac < jaccard_min:
                continue
            union(i, j, "title_fuzzy", max(sim, jac))

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    kept: list[AbstractRecord] = []
    clusters: list[DuplicateCluster] = []
    removed: list[AbstractRecord] = []
    for root in sorted(groups):
        indices = groups[root]
        canonical = records[indices[0]]
        kept.append(canonical)
        member_ids = [records[i].record_id for i in indices]
        if len(indices) > 1:
            clusters.append(DuplicateCluster(
                canonical_id=canonical.record_id,
                member_ids=member_ids,
                removed_ids=member_ids[1:],
                basis=basis[root] or "title_fuzzy",
                similarity=round(similarity.get(root, 1.0), 6),
            ))
            for i in indices[1:]:
                removed.append(records[i])
    return kept, clusters, removed


# ---------------------------------------------------------------------------
# 7. 双人标记一致性：混淆矩阵 / Cohen's kappa / 分歧 / 仲裁
# ---------------------------------------------------------------------------


def confusion_matrix(labels_a: Sequence[str], labels_b: Sequence[str],
                     categories: Sequence[str]) -> dict[str, dict[str, int]]:
    """构造两位标记员的平方混淆矩阵；长度不一致或标签非法直接报错。"""
    if len(labels_a) != len(labels_b):
        raise LabelError("两位标记员的标签数量不一致")
    matrix = {a: {b: 0 for b in categories} for a in categories}
    for a, b in zip(labels_a, labels_b):
        if a not in matrix or b not in matrix:
            raise LabelError(f"标签 {a!r}/{b!r} 不在允许集合 {list(categories)}")
        matrix[a][b] += 1
    return matrix


def cohens_kappa(labels_a: Sequence[str], labels_b: Sequence[str],
                 categories: Sequence[str]) -> tuple[float, float, float]:
    """真实计算 Cohen's kappa，返回 ``(kappa, po, pe)``。

    po 为观察一致率，pe 为边缘分布乘积给出的期望一致率；当 pe→1
    （边缘完全退化）时按约定返回 1.0（完全一致）或 0.0。
    """
    matrix = confusion_matrix(labels_a, labels_b, categories)
    n = len(labels_a)
    if n == 0:
        return 0.0, 0.0, 0.0
    po = sum(matrix[c][c] for c in categories) / n
    row = {c: sum(matrix[c].values()) for c in categories}
    col = {c: sum(matrix[r][c] for r in categories) for c in categories}
    pe = sum(row[c] * col[c] for c in categories) / (n * n)
    if pe >= 1.0 - 1e-12:
        kappa = 1.0 if po >= 1.0 - 1e-12 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)
    return kappa, po, pe


def adjudicate(machine: str, reviewer_a: str, reviewer_b: str) -> tuple[str, bool]:
    """一致取一致值；分歧以可复算规则引擎结果仲裁并返回 adjudicated=True。"""
    if machine not in DECISIONS:
        raise DecisionError(f"机器判定值非法: {machine!r}")
    for label in (reviewer_a, reviewer_b):
        if label not in DECISIONS:
            raise DecisionError(f"双人标记值非法: {label!r}")
    if reviewer_a == reviewer_b:
        return reviewer_a, False
    return machine, True


def detect_disagreements(decisions: Sequence[ScreeningDecision]) -> list[dict[str, Any]]:
    """列出全部分歧记录，含双标签、机器判定、终裁与所用规则号。"""
    rows: list[dict[str, Any]] = []
    for decision in decisions:
        if decision.agreement:
            continue
        row = {
            "record_id": decision.record_id,
            "reviewer_a": decision.reviewer_a,
            "reviewer_b": decision.reviewer_b,
            "machine_decision": decision.machine_decision,
            "final_decision": decision.final_decision,
            "rule_id": decision.rule_id,
            "adjudicated": decision.adjudicated,
        }
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 8. 计数 / 比例 / PRISMA / 统计汇总
# ---------------------------------------------------------------------------


def tally_decisions(decisions: Sequence[ScreeningDecision]) -> dict[str, int]:
    """按终裁三档计数，键集合固定为 TIERS。"""
    counts = {tier: 0 for tier in TIERS}
    for decision in decisions:
        if decision.final_decision not in counts:
            raise DecisionError(f"终裁值非法: {decision.final_decision!r}")
        counts[decision.final_decision] += 1
    return counts


def compute_ratios(counts: Mapping[str, int]) -> dict[str, float]:
    """三档比例，保留 6 位小数；总数为 0 时全部为 0。"""
    total = sum(counts.values())
    if total == 0:
        return {tier: 0.0 for tier in TIERS}
    return {tier: round(counts.get(tier, 0) / total, 6) for tier in TIERS}


def compute_prisma_counts(identified: int, duplicates_removed: int,
                          decisions: Sequence[ScreeningDecision],
                          counts: Mapping[str, int]) -> PrismaCounts:
    """PRISMA 前置计数并校验两条守恒恒等式。

    恒等式一：identified = screened + duplicates_removed
    恒等式二：screened  = excluded(不相关) + included(相关+可能相关)
    """
    screened = len(decisions)
    excluded = counts.get("irrelevant", 0)
    included = counts.get("relevant", 0) + counts.get("possibly", 0)
    identity_ok = identified == screened + duplicates_removed
    balance_ok = screened == excluded + included
    detail = (f"identified={identified}, screened={screened}, "
              f"removed={duplicates_removed}, excluded={excluded}, "
              f"included={included}")
    return PrismaCounts(
        identified=identified, duplicates_removed=duplicates_removed,
        screened=screened, excluded=excluded, included=included,
        identity_ok=identity_ok, balance_ok=balance_ok,
        identity_detail=detail,
    )


def compute_stats(decisions: Sequence[ScreeningDecision],
                  counts: Mapping[str, int],
                  ratios: Mapping[str, float],
                  records: Sequence[AbstractRecord],
                  disagreements: Sequence[Mapping[str, Any]]) -> ScreeningStats:
    """汇总计数、比例、kappa 与一致性指标。"""
    labels_a = [r.reviewer_a for r in records]
    labels_b = [r.reviewer_b for r in records]
    kappa, po, pe = cohens_kappa(labels_a, labels_b, TIERS)
    total = len(decisions)
    agreement_count = sum(1 for d in decisions if d.agreement)
    adjudicated = sum(1 for d in decisions if d.adjudicated)
    aligned = sum(1 for d in decisions
                  if d.machine_decision == d.final_decision)
    return ScreeningStats(
        total=total,
        counts=dict(counts),
        include_count=counts.get("relevant", 0) + counts.get("possibly", 0),
        ratios=dict(ratios),
        cohens_kappa=round(kappa, 6),
        observed_agreement=round(po, 6),
        expected_agreement=round(pe, 6),
        agreement_rate=round(agreement_count / total, 6) if total else 0.0,
        disagreement_count=len(disagreements),
        adjudicated_count=adjudicated,
        machine_final_alignment=round(aligned / total, 6) if total else 0.0,
    )


# ---------------------------------------------------------------------------
# 9. schema 校验（返回全部问题，不遇错即停）
# ---------------------------------------------------------------------------


def validate_record_schema(records: Sequence[AbstractRecord]) -> list[dict[str, str]]:
    """逐条校验摘要记录；返回 error/warning 列表，error 会阻塞产出。"""
    issues: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    if not MIN_ABSTRACTS <= len(records) <= MAX_ABSTRACTS:
        issues.append({
            "level": "error",
            "path": "abstracts",
            "message": f"输入摘要 {len(records)} 篇，不在 [{MIN_ABSTRACTS},{MAX_ABSTRACTS}] 区间",
        })
    for index, record in enumerate(records):
        path = f"abstracts[{index}]"
        if not record.record_id.strip():
            issues.append({"level": "error", "path": f"{path}.id",
                           "message": "记录 id 为空"})
        if record.record_id in seen_ids:
            issues.append({"level": "error", "path": f"{path}.id",
                           "message": f"记录 id 重复 {record.record_id!r}"})
        seen_ids.add(record.record_id)
        if not record.title.strip():
            issues.append({"level": "error", "path": f"{path}.title",
                           "message": "标题为空"})
        if not record.abstract.strip():
            issues.append({"level": "warning", "path": f"{path}.abstract",
                           "message": "摘要为空，仅按标题判定"})
        if record.doi_raw.strip() and not record.doi:
            issues.append({"level": "warning", "path": f"{path}.doi",
                           "message": "DOI 原始值非空但无法规范化"})
        if record.doi and not validate_doi(record.doi):
            issues.append({"level": "error", "path": f"{path}.doi",
                           "message": "规范化 DOI 仍不合规"})
        if record.year == 0:
            issues.append({"level": "warning", "path": f"{path}.year",
                           "message": "年份无法解析，记为 0"})
        for key in REVIEWER_KEYS:
            label = getattr(record, key)
            if label not in DECISIONS:
                issues.append({"level": "error", "path": f"{path}.{key}",
                               "message": f"标记 {label!r} 不在三档集合"})
    return issues


def validate_keywords(keywords: Sequence[str]) -> list[str]:
    """清洗主题关键词并校验集合非空、无过短词。"""
    cleaned: list[str] = []
    for raw in keywords:
        keyword = normalize_whitespace(raw)
        if len(keyword) >= MIN_KEYWORD_CHARS and keyword not in cleaned:
            cleaned.append(keyword)
    if not cleaned:
        raise ScreeningSchemaError("主题关键词集合为空或全部过短")
    return cleaned


# ---------------------------------------------------------------------------
# 10. 配置与输入装载（真实模式缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """把所有方法学参数集中，且每个都能被 ctx.config_value() 覆盖。"""
    relevant_min = int(ctx.config_value("screen_relevant_min", DEFAULT_RELEVANT_MIN))
    possible_min = int(ctx.config_value("screen_possible_min", DEFAULT_POSSIBLE_MIN))
    validate_thresholds(relevant_min, possible_min)
    config = {
        "relevant_min": relevant_min,
        "possible_min": possible_min,
        "min_include": int(ctx.config_value("screening_relevant_min",
                                             DEFAULT_MIN_INCLUDE)),
        "title_sim_threshold": float(ctx.config_value("title_similarity_threshold",
                                                       DEFAULT_TITLE_SIM)),
        "title_jaccard_min": float(ctx.config_value("screen_title_jaccard_min",
                                                    DEFAULT_TITLE_JACCARD_MIN)),
        "min_abstracts": MIN_ABSTRACTS,
        "max_abstracts": MAX_ABSTRACTS,
        "title_weight": TITLE_WEIGHT,
        "abstract_weight": ABSTRACT_WEIGHT,
    }
    return config


def load_screening_dataset(ctx: Any, config: Mapping[str, Any]) -> ScreeningDataset:
    """从 NNN_input.json 装载摘要、主题词、双人标记与 PRISMA 基数。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise ScreeningSchemaError("003_input.json 顶层必须是对象")
    abstracts = raw.get("abstracts")
    if not isinstance(abstracts, list) or not abstracts:
        raise ScreeningSchemaError("abstracts 必须是非空数组")
    keywords = validate_keywords(list(raw.get("topic_keywords") or []))
    identified = int(raw.get("identified_count", len(abstracts)))
    reviewers = [str(x) for x in raw.get("reviewers", list(REVIEWER_KEYS))]
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    dataset = ScreeningDataset(
        project_title=normalize_whitespace(raw.get("project_title", "")),
        protocol=normalize_whitespace(raw.get("screening_protocol", "")),
        reference_date=normalize_whitespace(raw.get("reference_date", "")),
        topic_keywords=keywords,
        identified_count=identified,
        reviewers=reviewers,
        data_origin=origin,
        notice=normalize_whitespace(raw.get("notice", "")),
        source_file=INPUT_NAME,
        config=dict(config),
    )
    for index, item in enumerate(abstracts, 1):
        if not isinstance(item, Mapping):
            raise ScreeningSchemaError(f"abstracts[{index - 1}] 不是对象")
        title = normalize_whitespace(item.get("title", ""))
        abstract = normalize_whitespace(item.get("abstract", ""))
        doi_raw = normalize_whitespace(item.get("doi", ""))
        record = AbstractRecord(
            record_id=normalize_whitespace(item.get("id", f"A{index:02d}")),
            title=title,
            abstract=abstract,
            doi_raw=doi_raw,
            doi=normalize_doi(doi_raw),
            year=normalize_year(item.get("year")),
            venue=normalize_whitespace(item.get("venue", "")),
            source_db=normalize_whitespace(item.get("source_db", "")),
            title_norm=normalize_title(title),
            fingerprint=title_fingerprint(title),
            reviewer_a=str(item.get("reviewer_a", "")),
            reviewer_b=str(item.get("reviewer_b", "")),
        )
        dataset.records.append(record)
    dataset.issues = validate_record_schema(dataset.records)
    return dataset


def screen_dataset(dataset: ScreeningDataset,
                   config: Mapping[str, Any]) -> ScreeningDataset:
    """执行判重 -> 规则引擎 -> 双人一致性 -> 计数 -> PRISMA 的完整分析。"""
    kept, clusters, removed = deduplicate_records(
        dataset.records,
        sim_threshold=float(config["title_sim_threshold"]),
        jaccard_min=float(config["title_jaccard_min"]),
    )
    dataset.records = kept
    dataset.removed_records = removed
    dataset.duplicates = clusters

    decisions: list[ScreeningDecision] = []
    for record in kept:
        weighted, hit_count, details, title_hits, abstract_hits = \
            compute_relevance_score(record.title, record.abstract,
                                    dataset.topic_keywords)
        machine, rule_id, reason = decide_tier(
            weighted, hit_count, details,
            relevant_min=int(config["relevant_min"]),
            possible_min=int(config["possible_min"]),
            abstract_present=bool(record.abstract.strip()),
        )
        final, was_adjudicated = adjudicate(
            machine, record.reviewer_a, record.reviewer_b)
        decisions.append(ScreeningDecision(
            record_id=record.record_id,
            matched_keywords=[h.keyword for h in details],
            title_hits=title_hits,
            abstract_hits=abstract_hits,
            hit_count=hit_count,
            weighted_score=weighted,
            machine_decision=machine,
            rule_id=rule_id,
            reason=reason,
            reviewer_a=record.reviewer_a,
            reviewer_b=record.reviewer_b,
            agreement=record.reviewer_a == record.reviewer_b,
            final_decision=final,
            adjudicated=was_adjudicated,
        ))
    dataset.decisions = decisions
    dataset.disagreements = detect_disagreements(decisions)
    counts = tally_decisions(decisions)
    ratios = compute_ratios(counts)
    dataset.stats = compute_stats(decisions, counts, ratios, kept,
                                  dataset.disagreements)
    dataset.prisma = compute_prisma_counts(
        dataset.identified_count, len(removed), decisions, counts)
    return dataset


# ---------------------------------------------------------------------------
# 11. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_csv_rows(dataset: ScreeningDataset) -> list[dict[str, Any]]:
    """主产物 CSV 行：每篇去重后记录一行，含机器判定、双人标记与终裁。"""
    by_id = {d.record_id: d for d in dataset.decisions}
    rows: list[dict[str, Any]] = []
    for record in dataset.records:
        decision = by_id.get(record.record_id)
        if decision is None:
            raise DecisionError(f"记录 {record.record_id!r} 缺判定")
        row = {
            "record_id": record.record_id,
            "doi_normalized": record.doi,
            "title": record.title,
            "title_normalized": record.title_norm,
            "year": record.year,
            "venue": record.venue,
            "source_db": record.source_db,
            "hit_count": decision.hit_count,
            "weighted_score": decision.weighted_score,
            "matched_keywords": ";".join(decision.matched_keywords),
            "title_hits": decision.title_hits,
            "abstract_hits": decision.abstract_hits,
            "machine_decision": decision.machine_decision,
            "rule_id": decision.rule_id,
            "reason": decision.reason,
            "reviewer_a": decision.reviewer_a,
            "reviewer_b": decision.reviewer_b,
            "agreement": int(decision.agreement),
            "final_decision": decision.final_decision,
            "adjudicated": int(decision.adjudicated),
        }
        rows.append(row)
    return rows


def render_decision_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    """规则引擎明细：命中词按字段展开，便于逐条复算加权分。"""
    details: list[dict[str, Any]] = []
    for decision in dataset.decisions:
        entry = {
            "record_id": decision.record_id,
            "rule_id": decision.rule_id,
            "machine_decision": decision.machine_decision,
            "final_decision": decision.final_decision,
            "weighted_score": decision.weighted_score,
            "hit_count": decision.hit_count,
            "matched_keywords": list(decision.matched_keywords),
            "title_hits": decision.title_hits,
            "abstract_hits": decision.abstract_hits,
            "reason": decision.reason,
        }
        details.append(entry)
    payload = {
        "rule_weights": {"title": TITLE_WEIGHT, "abstract": ABSTRACT_WEIGHT},
        "thresholds": {
            "relevant_min": int(dataset.config.get("relevant_min", DEFAULT_RELEVANT_MIN)),
            "possible_min": int(dataset.config.get("possible_min", DEFAULT_POSSIBLE_MIN)),
        },
        "rules": [RULE_RELEVANT, RULE_POSSIBLE, RULE_IRRELEVANT],
        "decision_count": len(details),
        "decisions": details,
    }
    return payload


def render_duplicate_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    payload = {
        "duplicate_cluster_count": len(dataset.duplicates),
        "removed_record_count": len(dataset.removed_records),
        "removed_ids": [r.record_id for r in dataset.removed_records],
        "clusters": [c.to_dict() for c in dataset.duplicates],
    }
    return payload


def render_agreement_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    labels_a = [r.reviewer_a for r in dataset.records]
    labels_b = [r.reviewer_b for r in dataset.records]
    matrix = confusion_matrix(labels_a, labels_b, TIERS)
    payload = {
        "categories": list(TIERS),
        "cohens_kappa": dataset.stats.cohens_kappa if dataset.stats else 0.0,
        "observed_agreement": dataset.stats.observed_agreement if dataset.stats else 0.0,
        "expected_agreement": dataset.stats.expected_agreement if dataset.stats else 0.0,
        "agreement_rate": dataset.stats.agreement_rate if dataset.stats else 0.0,
        "confusion_matrix": matrix,
        "disagreement_count": len(dataset.disagreements),
        "disagreements": [dict(x) for x in dataset.disagreements],
        "formula": "kappa = (po - pe) / (1 - pe); pe = sum(row[c]*col[c])/n^2",
    }
    return payload


def render_stats_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    payload = {
        "stats": dataset.stats.to_dict() if dataset.stats else None,
        "topic_keywords": list(dataset.topic_keywords),
        "identified_count": dataset.identified_count,
        "screened_count": len(dataset.records),
    }
    return payload


def render_prisma_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    payload = {
        "stage": "identification_to_screening",
        "counts": dataset.prisma.to_dict() if dataset.prisma else None,
        "identities": [
            "identified = screened + duplicates_removed",
            "screened = excluded + included",
        ],
    }
    return payload


def render_verification_payload(dataset: ScreeningDataset) -> dict[str, Any]:
    payload = {
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "source_file": dataset.source_file,
        "schema_issues": [dict(x) for x in dataset.issues],
        "schema_error_count": sum(1 for x in dataset.issues if x["level"] == "error"),
        "schema_warning_count": sum(1 for x in dataset.issues if x["level"] == "warning"),
        "verification_level": "identifier_normalization_only",
        "statement": "DOI 规范化与关键词命中均为本地规则；不等同于元数据已核实或全文语义判断",
        "config": dict(dataset.config),
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    payload = {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }
    return payload


def render_markdown(dataset: ScreeningDataset,
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染人可读报告：协议、计数、PRISMA、kappa、样例理由、断言表。"""
    lines: list[str] = []
    lines.append("# 003 摘要筛查记录（三档相关性标记）")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 参考日期：{dataset.reference_date or '（未提供）'}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 筛查协议：{dataset.protocol or '（未提供）'}")
    lines.append(f"- 主题关键词：{', '.join(dataset.topic_keywords)}")
    lines.append(f"- 计分权重：标题词×{TITLE_WEIGHT}，摘要词×{ABSTRACT_WEIGHT}；"
                 f"阈值 相关≥{config['relevant_min']}，可能相关≥{config['possible_min']}")
    lines.append(f"- 双人标记员：{', '.join(dataset.reviewers) or '（未提供）'}")
    lines.append("")
    lines.append("> 本文件由程序渲染；摘要、主题词、双人标记均来自输入材料。"
                 "关键词命中是透明启发式，不等于全文语义判断；"
                 "DOI 规范化不等于文献已核实。")
    lines.append("")
    lines.append("## 1. 三档计数与比例")
    lines.append("")
    stats = dataset.stats
    if stats:
        lines.append(io.markdown_table(
            ["档位", "中文", "计数", "比例"],
            [[tier, DECISION_LABELS[tier], stats.counts.get(tier, 0),
              f"{stats.ratios.get(tier, 0.0):.4f}"] for tier in TIERS],
        ))
        lines.append("")
        lines.append(f"- 纳入（相关+可能相关）：{stats.include_count} 篇，"
                     f"下限 {config['min_include']} 篇")
        lines.append(f"- 一致率：{stats.agreement_rate:.4f}；"
                     f"Cohen's kappa：{stats.cohens_kappa:.4f} "
                     f"（po={stats.observed_agreement:.4f}, "
                     f"pe={stats.expected_agreement:.4f}）")
        lines.append(f"- 分歧 {stats.disagreement_count} 条，"
                     f"经规则引擎仲裁 {stats.adjudicated_count} 条；"
                     f"机器与终裁对齐率 {stats.machine_final_alignment:.4f}")
    lines.append("")
    lines.append("## 2. PRISMA 前置计数")
    lines.append("")
    if dataset.prisma:
        p = dataset.prisma
        lines.append(io.markdown_table(
            ["阶段", "计数"],
            [["identified（识别）", p.identified],
             ["duplicates_removed（判重移除）", p.duplicates_removed],
             ["screened（扫读）", p.screened],
             ["excluded（不相关排除）", p.excluded],
             ["included（纳入）", p.included]],
        ))
        lines.append("")
        lines.append(f"- 恒等式一 identified = screened + removed："
                     f"{'成立' if p.identity_ok else '不成立'}")
        lines.append(f"- 恒等式二 screened = excluded + included："
                     f"{'成立' if p.balance_ok else '不成立'}")
    lines.append("")
    lines.append("## 3. 判重簇")
    lines.append("")
    if dataset.duplicates:
        lines.append(io.markdown_table(
            ["保留 id", "成员 id", "依据", "相似度"],
            [[c.canonical_id, ", ".join(c.member_ids), c.basis,
              f"{c.similarity:.4f}"] for c in dataset.duplicates],
        ))
    else:
        lines.append("未检出重复记录。")
    lines.append("")
    lines.append("## 4. 规则引擎理由样例（前 3 条）")
    lines.append("")
    for decision in dataset.decisions[:3]:
        lines.append(f"- **{decision.record_id}**（{decision.rule_id} -> "
                     f"{decision.machine_decision}）：{decision.reason}")
    lines.append("")
    lines.append("## 5. 分歧与仲裁清单")
    lines.append("")
    if dataset.disagreements:
        lines.append(io.markdown_table(
            ["记录", "标记员 A", "标记员 B", "机器判定", "终裁", "规则"],
            [[d["record_id"], d["reviewer_a"], d["reviewer_b"],
              d["machine_decision"], d["final_decision"], d["rule_id"]]
             for d in dataset.disagreements],
        ))
    else:
        lines.append("两位标记员无分歧。")
    lines.append("")
    lines.append("## 6. 验收标准与程序化断言")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail or c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 7. 口径说明")
    lines.append("")
    lines.append("- 一致时终裁取双人共同标记；分歧时终裁取可复算规则引擎结果并标记 adjudicated。")
    lines.append("- 自检（selftest）模式产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式缺输入时步骤被阻塞，程序不生成任何替代内容。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（不依赖任何外部文件或网络）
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


def _probe_records() -> list[AbstractRecord]:
    """自测专用的内存摘要记录；不读取任何外部文件。"""
    rows: list[AbstractRecord] = []
    for i in range(12):
        if i < 10:
            title = f"Hallucination and citation verification study number {i}"
            abstract = "Evidence retrieval supports claim checking in research agents."
            label_a, label_b = "relevant", "relevant"
        else:
            title = f"Sourdough baking kinetics trial number {i}"
            abstract = "We measure oven temperature and dough acidity over time."
            label_a, label_b = "irrelevant", "irrelevant"
        rows.append(AbstractRecord(
            record_id=f"S{i:02d}", title=title, abstract=abstract,
            doi_raw="", doi="", year=2024, venue="Self Test Venue",
            source_db="memory", title_norm=normalize_title(title),
            fingerprint=title_fingerprint(title),
            reviewer_a=label_a, reviewer_b=label_b,
        ))
    return rows


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性测试，含多个已知参考值。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_CSV))
    cases.append(_case("tiers_order", list(TIERS),
                       ["relevant", "possibly", "irrelevant"]))

    # 文本规范化与相似度
    cases.append(_case("whitespace_fold", normalize_whitespace("  a\t b \n c  "),
                       "a b c"))
    cases.append(_case("unicode_fold", fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_title_stable",
                       normalize_title("A, Study: of X!"),
                       normalize_title("a study of x")))
    cases.append(_case("tokenize_cjk", "文" in tokenize("中文abc"), True))
    cases.append(_case("tokenize_latin", "abc" in tokenize("中文abc"), True))
    cases.append(_case("slugify", slugify("Hello, World! 2025"), "hello-world-2025"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim", normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_martha",
                       jaro_winkler("MARTHA", "MARHTA"), 0.9611111111111111,
                       tolerance=1e-9))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("jaccard_identical", token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("fingerprint_length",
                       len(title_fingerprint("anything")), 16))

    # DOI / 年份 / 短语匹配
    cases.append(_case("doi_bare", parse_doi("10.1000/182"), "10.1000/182"))
    cases.append(_case("doi_from_url",
                       parse_doi("https://doi.org/10.1234/ABC.2025"),
                       "10.1234/abc.2025"))
    cases.append(_case("doi_prefixed",
                       normalize_doi("DOI: 10.5555/XYZ_1"), "10.5555/xyz_1"))
    cases.append(_case("doi_reject_cjk", parse_doi("10.1000/中文"), ""))
    cases.append(_case("doi_validate_good", validate_doi("10.1234/abc"), True))
    cases.append(_case("doi_validate_bad", validate_doi("10.12/abc"), False))
    cases.append(_case("doi_normalize_invalid", normalize_doi("not-a-doi"), ""))
    cases.append(_case("year_int", normalize_year(2024), 2024))
    cases.append(_case("year_str", normalize_year("2023"), 2023))
    cases.append(_case("year_slash", normalize_year("2022/06"), 2022))
    cases.append(_case("year_bad", normalize_year("no year here"), 0))
    cases.append(_case("phrase_substring",
                       phrase_in_text("research agent", "Research Agents for QA"), True))
    cases.append(_case("phrase_word_boundary",
                       phrase_in_text("claim", "claims are common"), False))
    cases.append(_case("phrase_word_hit",
                       phrase_in_text("claim", "a claim verification task"), True))
    cases.append(_case("phrase_cjk", phrase_in_text("证据", "基于证据的核验"), True))

    # 规则引擎
    keywords = ["research agent", "hallucination", "citation", "evidence"]
    weighted, hit_count, details, th, ah = compute_relevance_score(
        "Hallucination Detection in Research Agents",
        "We verify citation links against retrieved evidence.", keywords)
    cases.append(_case("score_weighted", weighted, 3 + 3 + 1 + 1))
    cases.append(_case("score_hit_count", hit_count, 4))
    cases.append(_case("score_title_hits", th, 2))
    cases.append(_case("score_abstract_hits", ah, 2))
    cases.append(_case("score_details_recompute",
                       sum(h.weight for h in details), weighted))
    decision, rule_id, reason = decide_tier(
        weighted, hit_count, details, relevant_min=6, possible_min=2)
    cases.append(_case("decide_relevant", decision, "relevant"))
    cases.append(_case("decide_rule_id", rule_id, RULE_RELEVANT))
    cases.append(_case("decide_reason_explainable",
                       all(x in reason for x in ("R1", "加权分", "标题命中")), True))
    cases.append(_case("decide_possibly",
                       decide_tier(3, 1, details[:1], relevant_min=6,
                                   possible_min=2)[0], "possibly"))
    cases.append(_case("decide_irrelevant",
                       decide_tier(0, 0, [], relevant_min=6, possible_min=2)[0],
                       "irrelevant"))
    cases.append(_case("decide_bad_threshold",
                       _raises(ThresholdError, decide_tier, 5, 1, [],
                               relevant_min=1, possible_min=2), True))
    cases.append(_case("threshold_validate_ok",
                       validate_thresholds(6, 2),
                       {"relevant_min": 6, "possible_min": 2}))
    cases.append(_case("threshold_rejects_equal",
                       _raises(ThresholdError, validate_thresholds, 2, 2), True))

    # 判重
    a1 = AbstractRecord(record_id="X1", title="Citation Evidence Study",
                        title_norm=normalize_title("Citation Evidence Study"),
                        fingerprint=title_fingerprint("Citation Evidence Study"),
                        doi="10.1000/same")
    a2 = AbstractRecord(record_id="X2", title="Citation Evidence Study Extended",
                        title_norm=normalize_title("Citation Evidence Study Extended"),
                        fingerprint=title_fingerprint("Citation Evidence Study Extended"),
                        doi="10.1000/same")
    kept, clusters, removed = deduplicate_records([a1, a2])
    cases.append(_case("dedup_by_doi_kept", len(kept), 1))
    cases.append(_case("dedup_by_doi_basis", clusters[0].basis, "doi_exact"))
    cases.append(_case("dedup_removed_count", len(removed), 1))
    t1 = AbstractRecord(record_id="Y1", title="Evidence Verification in Agents",
                        title_norm=normalize_title("Evidence Verification in Agents"),
                        fingerprint=title_fingerprint("Evidence Verification in Agents"))
    t2 = AbstractRecord(record_id="Y2", title="Evidence Verification in Agents!",
                        title_norm=normalize_title("Evidence Verification in Agents!"),
                        fingerprint=title_fingerprint("Evidence Verification in Agents!"))
    kept2, clusters2, _ = deduplicate_records([t1, t2])
    cases.append(_case("dedup_by_title_kept", len(kept2), 1))
    cases.append(_case("dedup_by_title_basis", clusters2[0].basis, "title_fuzzy"))
    d1 = AbstractRecord(record_id="Z1", title="Sourdough Bread Baking",
                        title_norm=normalize_title("Sourdough Bread Baking"),
                        fingerprint=title_fingerprint("Sourdough Bread Baking"))
    d2 = AbstractRecord(record_id="Z2", title="Asteroid Photometry Survey",
                        title_norm=normalize_title("Asteroid Photometry Survey"),
                        fingerprint=title_fingerprint("Asteroid Photometry Survey"))
    kept3, clusters3, _ = deduplicate_records([d1, d2])
    cases.append(_case("dedup_distinct_kept", len(kept3), 2))
    cases.append(_case("dedup_distinct_no_cluster", len(clusters3), 0))
    cases.append(_case("dedup_empty", deduplicate_records([])[0], []))

    # 双人一致性与 kappa
    categories = ("relevant", "irrelevant")
    la = ["relevant"] * 25 + ["irrelevant"] * 25
    lb = (["relevant"] * 20 + ["irrelevant"] * 5 +
          ["relevant"] * 5 + ["irrelevant"] * 20)
    matrix = confusion_matrix(la, lb, categories)
    cases.append(_case("confusion_offdiag", matrix["relevant"]["irrelevant"], 5))
    kappa, po, pe = cohens_kappa(la, lb, categories)
    cases.append(_case("kappa_known", kappa, 0.6, tolerance=1e-12))
    cases.append(_case("kappa_po_known", po, 0.8, tolerance=1e-12))
    cases.append(_case("kappa_pe_known", pe, 0.5, tolerance=1e-12))
    cases.append(_case("kappa_perfect",
                       cohens_kappa(["relevant"] * 4, ["relevant"] * 4,
                                    categories)[0], 1.0))
    cases.append(_case("kappa_empty",
                       cohens_kappa([], [], categories)[0], 0.0))
    cases.append(_case("kappa_bad_label",
                       _raises(LabelError, confusion_matrix, ["x"], ["relevant"],
                               categories), True))
    cases.append(_case("adjudicate_agree",
                       adjudicate("possibly", "relevant", "relevant"),
                       ("relevant", False)))
    cases.append(_case("adjudicate_disagree",
                       adjudicate("possibly", "relevant", "irrelevant"),
                       ("possibly", True)))
    cases.append(_case("adjudicate_bad_machine",
                       _raises(DecisionError, adjudicate, "unknown",
                               "relevant", "relevant"), True))

    # 计数 / 比例 / PRISMA
    dec_rows = [
        ScreeningDecision("p1", final_decision="relevant"),
        ScreeningDecision("p2", final_decision="possibly"),
        ScreeningDecision("p3", final_decision="irrelevant"),
        ScreeningDecision("p4", final_decision="relevant"),
    ]
    counts = tally_decisions(dec_rows)
    cases.append(_case("tally_three",
                       counts, {"relevant": 2, "possibly": 1, "irrelevant": 1}))
    ratios = compute_ratios(counts)
    cases.append(_case("ratios_sum", round(sum(ratios.values()), 6), 1.0))
    prisma = compute_prisma_counts(6, 2, dec_rows, counts)
    cases.append(_case("prisma_identity_ok", prisma.identity_ok, True))
    cases.append(_case("prisma_balance_ok", prisma.balance_ok, True))
    cases.append(_case("prisma_included", prisma.included, 3))
    cases.append(_case("prisma_excluded", prisma.excluded, 1))

    # schema 校验
    bad_label = AbstractRecord(record_id="B1", title="T", abstract="A",
                               reviewer_a="unknown", reviewer_b="relevant",
                               year=0)
    bad_issues = validate_record_schema([bad_label])
    cases.append(_case("schema_detects_bad_label",
                       any(x["level"] == "error" for x in bad_issues), True))
    cases.append(_case("schema_detects_count_range",
                       any(x["path"] == "abstracts" for x in bad_issues), True))
    cases.append(_case("keywords_clean",
                       validate_keywords(["  citation ", "evidence", "x", "citation"]),
                       ["citation", "evidence"]))

    # 各 dataclass 往返
    hit = KeywordHit("citation", "title", TITLE_WEIGHT)
    cases.append(_case("roundtrip_keywordhit",
                       KeywordHit.from_dict(hit.to_dict()).to_dict(), hit.to_dict()))
    rec = AbstractRecord(record_id="R1", title="Evidence Study",
                         abstract="We verify claims.", doi="10.1000/x", year=2024,
                         title_norm=normalize_title("Evidence Study"),
                         fingerprint=title_fingerprint("Evidence Study"),
                         reviewer_a="relevant", reviewer_b="possibly",
                         missing_fields=["venue"])
    cases.append(_case("roundtrip_abstractrecord",
                       AbstractRecord.from_dict(rec.to_dict()).to_dict(),
                       rec.to_dict()))
    dec = ScreeningDecision(record_id="R1", matched_keywords=["citation"],
                            title_hits=1, abstract_hits=0, hit_count=1,
                            weighted_score=3, machine_decision="possibly",
                            rule_id=RULE_POSSIBLE, reason="规则 R2：标题命中 1 词",
                            reviewer_a="relevant", reviewer_b="possibly",
                            agreement=False, final_decision="possibly",
                            adjudicated=True)
    cases.append(_case("roundtrip_decision",
                       ScreeningDecision.from_dict(dec.to_dict()).to_dict(),
                       dec.to_dict()))
    cluster = DuplicateCluster(canonical_id="R1", member_ids=["R1", "R2"],
                               removed_ids=["R2"], basis="doi_exact",
                               similarity=1.0)
    cases.append(_case("roundtrip_cluster",
                       DuplicateCluster.from_dict(cluster.to_dict()).to_dict(),
                       cluster.to_dict()))
    stats = compute_stats(dec_rows, counts, ratios, _probe_records()[:4], [])
    cases.append(_case("roundtrip_stats",
                       ScreeningStats.from_dict(stats.to_dict()).to_dict(),
                       stats.to_dict()))
    cases.append(_case("roundtrip_prisma",
                       PrismaCounts.from_dict(prisma.to_dict()).to_dict(),
                       prisma.to_dict()))

    # 端到端（全部内存数据）
    probe = ScreeningDataset(
        project_title="自检", topic_keywords=["hallucination", "citation",
                                              "evidence", "verification"],
        identified_count=12, reviewers=list(REVIEWER_KEYS),
        records=_probe_records(),
        config={"relevant_min": 6, "possible_min": 2, "min_include": 10,
                "title_sim_threshold": 0.88, "title_jaccard_min": 0.85},
    )
    screened = screen_dataset(probe, probe.config)
    cases.append(_case("e2e_decision_count", len(screened.decisions), 12))
    cases.append(_case("e2e_all_valid_tiers",
                       all(d.final_decision in DECISIONS
                           for d in screened.decisions), True))
    cases.append(_case("e2e_include_count",
                       screened.stats.include_count, 10))
    cases.append(_case("e2e_prisma_balance", screened.prisma.balance_ok, True))
    cases.append(_case("e2e_no_duplicates", len(screened.duplicates), 0))
    cases.append(_case("e2e_reasons_nonempty",
                       all(d.reason.strip() for d in screened.decisions), True))

    rows = render_csv_rows(screened)
    cases.append(_case("render_csv_row_count", len(rows), 12))
    cases.append(_case("render_csv_fields",
                       all(k in rows[0] for k in CSV_FIELDS), True))
    cases.append(_case("roundtrip_dataset",
                       ScreeningDataset.from_dict(screened.to_dict()).to_dict(),
                       screened.to_dict()))
    report = render_markdown(screened, [], screened.config)
    cases.append(_case("report_states_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("report_has_prisma", "PRISMA" in report, True))
    cases.append(_case("report_has_kappa", "kappa" in report, True))
    cases.append(_case("self_test_payload_total",
                       render_self_test_payload(cases)["total"], len(cases)))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤实现
# ---------------------------------------------------------------------------


class Step003(Step):
    """003 abstract_screening：登记、判重、三档规则判定与双人一致性复核。"""

    SPEC_NUM = 3  # 与 steps_data.py 的 num=3 对应（审计按字面量校验）
    requires_human = True
    description = ("扫读 30-50 篇摘要，做 DOI/标题规范化与判重，用可解释规则引擎"
                   "产生三档标记，复核双人标记分歧与 Cohen's kappa，产出 PRISMA 前置计数")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ScreeningDataset | None = None
        self.selftest_results: list[dict[str, Any]] = []

    def _load_and_analyze(self) -> None:
        dataset = load_screening_dataset(self.ctx, self.config)
        blocking = [x for x in dataset.issues if x["level"] == "error"]
        if blocking:
            raise ScreeningSchemaError(
                "输入材料不满足 003 schema，停止产出：\n  - "
                + "\n  - ".join(x["message"] for x in blocking[:12]))
        self.dataset = screen_dataset(dataset, self.config)

    def _write(self) -> list[Path]:
        assert self.dataset is not None
        dataset = self.dataset
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        main_rel = spec_of(STEP_NUM).artifact_rel

        written.append(store.write_csv(
            main_rel, render_csv_rows(dataset), fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "dataset": dataset.to_dict(),
        }))
        written.append(store.write_json(ARTIFACT_DECISIONS,
                                        render_decision_payload(dataset)))
        written.append(store.write_json(ARTIFACT_DUPLICATES,
                                        render_duplicate_payload(dataset)))
        written.append(store.write_json(ARTIFACT_AGREEMENT,
                                        render_agreement_payload(dataset)))
        written.append(store.write_json(ARTIFACT_PRISMA,
                                        render_prisma_payload(dataset)))
        written.append(store.write_json(ARTIFACT_STATS,
                                        render_stats_payload(dataset)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(dataset)))
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(
                                            self.selftest_results)))

        # 报告内要渲染断言表，存在自引用；两遍渲染使报告内断言状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(dataset, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MARKDOWN, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(dataset, final_checks, self.config)
        store.write_text(ARTIFACT_MARKDOWN, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load_and_analyze()
        written = self._write()
        assert self.dataset is not None
        stats = self.dataset.stats
        prisma = self.dataset.prisma
        return self.ctx.result(
            artifacts=written,
            metrics={
                "identified_count": self.dataset.identified_count,
                "screened_count": len(self.dataset.records),
                "duplicates_removed": len(self.dataset.removed_records),
                "decision_count": len(self.dataset.decisions),
                "counts": stats.counts if stats else {},
                "include_count": stats.include_count if stats else 0,
                "cohens_kappa": stats.cohens_kappa if stats else 0.0,
                "disagreement_count": len(self.dataset.disagreements),
                "prisma_identity_ok": prisma.identity_ok if prisma else False,
                "prisma_balance_ok": prisma.balance_ok if prisma else False,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="摘要、主题词与双人标记均来自输入材料；程序只做规范化、判重、"
                 "可解释规则判定、一致性与 PRISMA 复算，不代写研究结论",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 003 验收标准逐条转成基于产物内容/复算结果的复核断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "筛查数据集未装载")]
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
        decisions = dataset.decisions
        counts = tally_decisions(decisions)

        checks.append(Check(
            "screened_count_within_30_50",
            int(self.config["min_abstracts"]) <= len(csv_rows)
            <= int(self.config["max_abstracts"]),
            f"实际扫读并写入 CSV 的记录 {len(csv_rows)} 篇，"
            f"要求 [{self.config['min_abstracts']},{self.config['max_abstracts']}]",
            main_rel))
        checks.append(Check(
            "every_row_has_valid_tier",
            bool(csv_rows) and all(
                str(row.get("final_decision", "")) in DECISIONS
                for row in csv_rows),
            f"{sum(1 for row in csv_rows if str(row.get('final_decision','')) in DECISIONS)}"
            f"/{len(csv_rows)} 行终裁值属于三档",
            main_rel))
        included = counts.get("relevant", 0) + counts.get("possibly", 0)
        checks.append(Check(
            "included_count_at_least_min",
            included >= int(self.config["min_include"]),
            f"相关+可能相关合计 {included}（要求 >= {self.config['min_include']}）",
            main_rel))
        csv_included = sum(1 for row in csv_rows
                           if str(row.get("final_decision", "")) in
                           ("relevant", "possibly"))
        checks.append(Check(
            "included_recomputable_from_csv",
            csv_included == included,
            f"从 CSV 复算纳入 {csv_included}，统计结果 {included}",
            main_rel))
        checks.append(Check(
            "csv_row_count_matches_decisions",
            len(csv_rows) == len(decisions),
            f"CSV 行数 {len(csv_rows)} 应等于判定数 {len(decisions)}",
            main_rel))
        try:
            decision_payload = self.store.read_json(ARTIFACT_DECISIONS)
            detail_rows = decision_payload.get("decisions", [])
        except (FileNotFoundError, OSError, ValueError, KeyError):
            detail_rows = []
        checks.append(Check(
            "every_decision_has_explainable_reason",
            bool(detail_rows) and all(
                str(x.get("reason", "")).strip()
                and str(x.get("rule_id", "")).strip()
                and "加权分" in str(x.get("reason", ""))
                for x in detail_rows),
            f"{sum(1 for x in detail_rows if '加权分' in str(x.get('reason','')))}"
            f"/{len(detail_rows)} 条判定含可解释理由与规则号",
            ARTIFACT_DECISIONS))
        bad_doi = [row.get("doi_normalized", "") for row in csv_rows
                   if str(row.get("doi_normalized", ""))
                   and (not validate_doi(str(row.get("doi_normalized", "")))
                        or "https://" in str(row.get("doi_normalized", "")))]
        checks.append(Check(
            "doi_normalization_clean",
            not bad_doi,
            f"规范化后不合规 DOI {len(bad_doi)} 条",
            main_rel))
        try:
            duplicate_payload = self.store.read_json(ARTIFACT_DUPLICATES)
            removed_count = int(duplicate_payload.get("removed_record_count", -1))
            cluster_count = int(duplicate_payload.get("duplicate_cluster_count", -1))
        except (FileNotFoundError, OSError, ValueError):
            removed_count, cluster_count = -1, -1
        checks.append(Check(
            "duplicates_resolved_consistently",
            removed_count == len(dataset.removed_records)
            and cluster_count == len(dataset.duplicates)
            and dataset.identified_count == len(csv_rows) + removed_count,
            f"判重移除 {removed_count} 条、簇 {cluster_count} 个；"
            f"identified={dataset.identified_count}, screened={len(csv_rows)}",
            ARTIFACT_DUPLICATES))
        prisma = dataset.prisma
        checks.append(Check(
            "prisma_identities_hold",
            bool(prisma) and prisma.identity_ok and prisma.balance_ok,
            prisma.identity_detail if prisma else "PRISMA 计数缺失",
            ARTIFACT_PRISMA))
        labels_a = [str(row.get("reviewer_a", "")) for row in csv_rows]
        labels_b = [str(row.get("reviewer_b", "")) for row in csv_rows]
        try:
            kappa_recomputed, _, _ = cohens_kappa(labels_a, labels_b, TIERS)
            agreement_payload = self.store.read_json(ARTIFACT_AGREEMENT)
            stored_kappa = float(agreement_payload.get("cohens_kappa", -1.0))
        except (FileNotFoundError, OSError, ValueError, LabelError):
            kappa_recomputed, stored_kappa = -1.0, -1.0
        checks.append(Check(
            "kappa_recomputable_from_csv",
            abs(kappa_recomputed - stored_kappa) <= 1e-6,
            f"从 CSV 双人标记复算 kappa={round(kappa_recomputed, 6)}，"
            f"产物记录 {stored_kappa}",
            ARTIFACT_AGREEMENT))
        csv_disagreements = sum(1 for a, b in zip(labels_a, labels_b) if a != b)
        adjudication_ok = all(bool(x.get("adjudicated", False))
                              for x in dataset.disagreements)
        checks.append(Check(
            "disagreements_all_listed",
            csv_disagreements == len(dataset.disagreements) and adjudication_ok,
            f"CSV 分歧 {csv_disagreements} 条，清单 {len(dataset.disagreements)} 条；"
            f"分歧全部经仲裁 {adjudication_ok}",
            ARTIFACT_AGREEMENT))
        try:
            stats_payload = self.store.read_json(ARTIFACT_STATS)
            stored_counts = stats_payload.get("stats", {}).get("counts", {})
            stored_ratios = stats_payload.get("stats", {}).get("ratios", {})
        except (FileNotFoundError, OSError, ValueError):
            stored_counts, stored_ratios = {}, {}
        checks.append(Check(
            "tally_and_ratios_recomputable",
            stored_counts == {k: v for k, v in counts.items()}
            and abs(sum(float(v) for v in stored_ratios.values()) - 1.0) <= 1e-5,
            f"计数 {counts}；比例和 {sum(float(v) for v in stored_ratios.values()):.6f}",
            ARTIFACT_STATS))
        try:
            structured = self.store.read_json(ARTIFACT_JSON)
            rebuilt = ScreeningDataset.from_dict(structured["dataset"])
            roundtrip_ok = rebuilt.to_dict() == structured["dataset"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容逐字段一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [x for x in dataset.issues if x["level"] == "error"],
            f"schema 错误 {sum(1 for x in dataset.issues if x['level'] == 'error')} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "markdown_declares_origin_and_criterion",
            bool(report_text)
            and dataset.data_origin in report_text
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "Markdown 报告声明数据来源并回写原始验收标准",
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


STEP_CLASS = Step003


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 003 abstract_screening：摘要判重、三档规则判定与双人一致性复核")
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
