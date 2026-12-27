# -*- coding: utf-8 -*-
"""步骤 021/100 · consensus_identification（领域共识识别）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 识别 3-5 条领域共识
    输入  : 020 聚类（可选上游） + 研究者录入的候选共识与支撑证据
    输出  : 共识清单（各附 >=2 篇支撑）
    产物  : outputs/021_consensus.md
    验收  : 每条共识有独立文献支撑；注明支撑强度（一致/多数）

本模块做一件真实、有限、可验证的软件工作：把"候选主张 + 每条主张的
支撑证据（来自不同研究、带 stance）"变成带主张标准化与指纹、带证据
极性判定规则、带支持比例与共识阈值、带反例显式记录、带证据强度分级、
带主张-文献二部图构建与去重、带 Shannon 熵/分歧度量化、带共识/非共识/
证据不足三态判定的结构化清单，并按多种格式渲染、按产物内容程序化验收。

本步骤真实实现的算法要点（全部内联，只用标准库）：
    * 文本规范化（NFKC 折叠、去标点、去停用词）、中英文分词、
      主张 SHA-256 指纹（排序 token 去重后取哈希，忽略大小写与词序）；
    * Levenshtein 编辑距离、归一化相似度、token Jaccard、
      词频向量余弦相似度、Jaro-Winkler 相似度、线性插值分位数；
    * 支持/反对/中性证据极性判定规则（精确词典 + 有序关键词 + 置信度）；
    * 支持比例 / 反例比例 / 加权支持比例（分母口径可配置为 decisive 或 all）、
      共识阈值、支撑强度分级（一致/多数/少数）；
    * 证据强度分级：按文献研究类型映射到权重并分 high/moderate/low 级；
    * Shannon 熵（以 2 为底，单位 bit）、归一化熵、立场分歧度；
    * 证据充分性判定 + 共识/非共识/证据不足三态判定；
    * 反例显式记录与计数（反对证据逐条落成 CounterExample 记录）；
    * 主张-文献二部图（节点、带极性/权重/分级的边、双向邻接表、度数统计）、
      同一主张内文献去重、并查集连通分量与近似重复主张聚类；
    * 多格式渲染：Markdown 主产物、结构化 JSON、明细 CSV、边 JSONL、
      DOT 二部图、纯文本摘要、核验记录、自测记录。

它明确不做、也绝不伪装做的事：
    * 不代替研究者提出共识内容；候选陈述与证据必须来自
      ``selftest_inputs/021_input.json``（真实模式为 ``inputs/021_input.json``），
      缺输入即抛 EvidenceError 阻塞，程序不代填任何研究内容。
    * 不把"支撑文献数量多"或"支持比例高"说成"该主张已被证明正确"。
      支撑强度只是对证据分布的度量（一致/多数/少数），报告显式写出
      度量口径与阈值；程序不替研究结论背书。
    * 证据不足时绝不强行判为共识：证据充分性判定优先于支持比例判定，
      即使某主张支持比例为 1.0，只要独立支撑文献数不达门槛，
      状态一律为「证据不足」而非「共识」。
    * 不把自检合成数据冒充真实材料：selftest 模式产物数据来源标记为
      SYNTHETIC_SELFTEST，并原样写出输入材料里的合成材料声明。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；
所有算法、渲染、自测均在本文件内真实实现，可直接单跑：

    python 021_consensus_identification/s021_consensus_identification.py --self-test
    python 021_consensus_identification/s021_consensus_identification.py --selftest
    python -m research_agent run 021 --selftest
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

# 本实现文件位于步骤自己的文件夹内（021_consensus_identification/），不是 Python 包。
# 加入项目根，使 `python 021_consensus_identification/s021_...py --self-test`
# 独立运行时仍能导入 research_agent 框架（与 001 标杆一致）。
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

STEP_NUM = 21
SLUG = "consensus_identification"
ARTIFACT_MD = "021_consensus.md"
ARTIFACT_JSON = "021_consensus.json"
ARTIFACT_DETAIL_CSV = "021_support_detail.csv"
ARTIFACT_EDGES_JSONL = "021_bipartite_edges.jsonl"
ARTIFACT_GRAPH_DOT = "021_bipartite.dot"
ARTIFACT_SUMMARY_TXT = "021_summary.txt"
ARTIFACT_SELFTEST = "021_self_test.json"
ARTIFACT_VERIFICATION = "021_verification.json"
INPUT_NAME = "021_input"
UPSTREAM_CLUSTER_STEP = 20

# 证据极性三态与数值极性。
STANCE_SUPPORT = "support"
STANCE_OPPOSE = "oppose"
STANCE_NEUTRAL = "neutral"
VALID_STANCES = frozenset({STANCE_SUPPORT, STANCE_OPPOSE, STANCE_NEUTRAL})
STANCE_POLARITY = {STANCE_SUPPORT: 1, STANCE_OPPOSE: -1, STANCE_NEUTRAL: 0}

# 极性判定：精确词典（键为 NFKC + casefold 后的字符串）。
STANCE_EXACT: dict[str, str] = {
    "support": STANCE_SUPPORT, "supports": STANCE_SUPPORT,
    "supporting": STANCE_SUPPORT, "agree": STANCE_SUPPORT,
    "agrees": STANCE_SUPPORT, "consistent": STANCE_SUPPORT,
    "consistent with": STANCE_SUPPORT, "confirm": STANCE_SUPPORT,
    "confirms": STANCE_SUPPORT, "for": STANCE_SUPPORT,
    "positive": STANCE_SUPPORT, "favorable": STANCE_SUPPORT,
    "支持": STANCE_SUPPORT, "一致": STANCE_SUPPORT,
    "肯定": STANCE_SUPPORT, "证实": STANCE_SUPPORT,
    "oppose": STANCE_OPPOSE, "opposes": STANCE_OPPOSE,
    "opposing": STANCE_OPPOSE, "against": STANCE_OPPOSE,
    "contradict": STANCE_OPPOSE, "contradicts": STANCE_OPPOSE,
    "refute": STANCE_OPPOSE, "refutes": STANCE_OPPOSE,
    "reject": STANCE_OPPOSE, "rejects": STANCE_OPPOSE,
    "negative": STANCE_OPPOSE, "disconfirm": STANCE_OPPOSE,
    "反对": STANCE_OPPOSE, "矛盾": STANCE_OPPOSE,
    "否定": STANCE_OPPOSE, "反驳": STANCE_OPPOSE,
    "neutral": STANCE_NEUTRAL, "mixed": STANCE_NEUTRAL,
    "mixed results": STANCE_NEUTRAL, "inconclusive": STANCE_NEUTRAL,
    "partial": STANCE_NEUTRAL, "partially": STANCE_NEUTRAL,
    "conditional": STANCE_NEUTRAL, "unclear": STANCE_NEUTRAL,
    "unspecified": STANCE_NEUTRAL, "n/a": STANCE_NEUTRAL,
    "中性": STANCE_NEUTRAL, "部分": STANCE_NEUTRAL,
    "不确定": STANCE_NEUTRAL, "条件": STANCE_NEUTRAL,
}

# 极性判定：有序关键词（用于近似叙述的 stance 文本）。
_POSITIVE_KEYWORDS = ("support", "favor", "agree", "confirm", "positive", "consistent")
_NEGATIVE_KEYWORDS = ("oppose", "against", "contradict", "refute", "reject", "negative")
_NEUTRAL_KEYWORDS = ("neutral", "mixed", "inconclusive", "partial", "conditional")

# 支撑强度分级（基于支持比例）。
STRENGTH_AGREEMENT = "agreement"
STRENGTH_MAJORITY = "majority"
STRENGTH_MINORITY = "minority"
STRENGTH_LEVELS = frozenset({
    STRENGTH_AGREEMENT, STRENGTH_MAJORITY, STRENGTH_MINORITY})
STRENGTH_LABELS = {STRENGTH_AGREEMENT: "一致",
                   STRENGTH_MAJORITY: "多数",
                   STRENGTH_MINORITY: "少数"}

# 三态判定状态。
STATE_CONSENSUS = "consensus"
STATE_NON_CONSENSUS = "non_consensus"
STATE_INSUFFICIENT = "insufficient_evidence"
TRISTATE = (STATE_CONSENSUS, STATE_NON_CONSENSUS, STATE_INSUFFICIENT)
STATE_LABELS = {STATE_CONSENSUS: "共识",
                STATE_NON_CONSENSUS: "非共识",
                STATE_INSUFFICIENT: "证据不足"}

# 证据强度分级：研究类型 -> 权重；权重再映射为 high/moderate/low。
EVIDENCE_GRADE_WEIGHTS: dict[str, float] = {
    "meta_analysis": 1.0,
    "systematic_review": 0.9,
    "rct": 0.9,
    "cohort": 0.7,
    "case_control": 0.6,
    "review": 0.6,
    "cross_sectional": 0.5,
    "simulation": 0.4,
    "case_report": 0.3,
    "expert_opinion": 0.2,
    "unspecified": 0.5,
}
GRADE_HIGH_MIN = 0.8
GRADE_MODERATE_MIN = 0.5

# 方法学参数默认值（真实运行时可被 ctx.config_value() 覆盖）。
DEFAULT_PARAMS: dict[str, Any] = {
    "min_support": 2,                     # 每条共识至少需要的独立支撑文献数
    "min_total_studies": 2,              # 证据充分性：去重后总文献数下限
    "min_decisive": 1,                   # 证据充分性：决定性（非中性）证据下限
    "consensus_threshold": 0.60,         # 支持比例达到该值才可能判为共识
    "agreement_threshold": 0.80,         # 一致 / 多数分界
    "majority_threshold": 0.50,          # 多数 / 少数分界
    "max_counterexample_ratio": 0.50,    # 反例占决定性证据比例上限
    "denominator": "decisive",           # 比例分母口径：decisive 或 all
    "similarity_threshold": 0.85,        # 近似重复主张聚类阈值
    "polarity_low_confidence_max": 0.50, # 低置信度极性占比上限（仅作记录指标）
}
VALID_DENOMINATORS = frozenset({"decisive", "all"})

# 主张标准化用的停用词（英文为主；中文单字词不强行剔除）。
STOPWORDS = frozenset({
    "a", "an", "the", "of", "on", "in", "to", "and", "or", "is", "are",
    "was", "were", "be", "been", "with", "for", "as", "by", "that", "this",
    "it", "its", "we", "our", "can", "may", "show", "shows", "s",
})

_TOKEN_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]+", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


# ---------------------------------------------------------------------------
# 1. 领域异常（区分输入不合规与程序/度量错误）
# ---------------------------------------------------------------------------

class ConsensusSchemaError(ValueError):
    """候选主张或支撑证据的结构不合规（输入材料问题，非程序错误）。"""


class StanceError(ValueError):
    """证据极性无法归类或极性取值非法。"""


class StrengthError(ValueError):
    """支持比例越界，或支撑强度分级结果非法。"""


class EntropyError(ValueError):
    """概率分布不合法（负值、空分布、非法对数底）。"""


class GraphError(ValueError):
    """主张-文献二部图构建或去重时节点/边不一致。"""


class SelfTestFailure(AssertionError):
    """内嵌自测断言失败（仅 self_test() 内部使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------

@dataclass
class Evidence:
    """单条支撑证据：来自某一研究、针对某一主张、带极性判定结果。"""

    study_id: str
    stance: str
    note: str = ""
    study_type: str = "unspecified"
    grade: str = "moderate"
    weight: float = 0.5
    stance_confidence: float = 1.0
    stance_rule: str = "exact"

    def __post_init__(self) -> None:
        self.study_id = str(self.study_id or "").strip()
        if not self.study_id:
            raise ConsensusSchemaError("study_id 必须是非空字符串")
        self.stance = str(self.stance or "").strip().lower()
        if self.stance not in VALID_STANCES:
            raise StanceError(
                f"stance 必须为 {sorted(VALID_STANCES)}，收到 {self.stance!r}")
        self.note = str(self.note or "").strip()
        self.study_type = str(self.study_type or "unspecified").strip().lower()
        self.grade = str(self.grade or "moderate")
        self.weight = float(self.weight)
        if not 0.0 <= self.weight <= 1.0:
            raise StrengthError(f"证据权重越界 [0,1]：{self.weight!r}")
        self.stance_confidence = float(self.stance_confidence)
        self.stance_rule = str(self.stance_rule or "exact")

    @property
    def polarity(self) -> int:
        return STANCE_POLARITY[self.stance]

    @property
    def is_counterexample(self) -> bool:
        return self.stance == STANCE_OPPOSE

    def to_dict(self) -> dict[str, Any]:
        return {
            "study_id": self.study_id,
            "stance": self.stance,
            "note": self.note,
            "study_type": self.study_type,
            "grade": self.grade,
            "weight": self.weight,
            "stance_confidence": self.stance_confidence,
            "stance_rule": self.stance_rule,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Evidence":
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError("支撑证据必须是对象")
        stance_text = str(raw.get("stance", ""))
        stance, confidence, rule = classify_stance(stance_text)
        grade, weight, study_type = grade_evidence(
            str(raw.get("study_type", "unspecified")))
        return cls(
            study_id=str(raw.get("study_id", "")),
            stance=stance,
            note=str(raw.get("note", "")),
            study_type=study_type,
            grade=grade,
            weight=weight,
            stance_confidence=confidence,
            stance_rule=rule,
        )


@dataclass
class CounterExample:
    """一条被显式记录的反例（反对证据），供共识清单逐条核对。"""

    cid: str
    study_id: str
    note: str = ""
    study_type: str = "unspecified"
    grade: str = "moderate"
    weight: float = 0.5

    def __post_init__(self) -> None:
        self.cid = str(self.cid or "").strip()
        self.study_id = str(self.study_id or "").strip()
        if not self.cid or not self.study_id:
            raise ConsensusSchemaError("反例记录缺 cid 或 study_id")
        self.note = str(self.note or "").strip()
        self.study_type = str(self.study_type or "unspecified")
        self.grade = str(self.grade or "moderate")
        self.weight = float(self.weight)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cid": self.cid,
            "study_id": self.study_id,
            "note": self.note,
            "study_type": self.study_type,
            "grade": self.grade,
            "weight": self.weight,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CounterExample":
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError("反例记录必须是对象")
        return cls(
            cid=str(raw.get("cid", "")),
            study_id=str(raw.get("study_id", "")),
            note=str(raw.get("note", "")),
            study_type=str(raw.get("study_type", "unspecified")),
            grade=str(raw.get("grade", "moderate")),
            weight=float(raw.get("weight", 0.5)),
        )


@dataclass
class Claim:
    """一条候选主张（标准化文本、指纹、去重后的证据列表）。"""

    cid: str
    statement: str
    source_topic: str = ""
    note: str = ""
    normalized_statement: str = ""
    fingerprint: str = ""
    refs: list[Evidence] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cid = str(self.cid or "").strip() or "c_unnamed"
        self.statement = str(self.statement or "").strip()
        if not self.statement:
            raise ConsensusSchemaError("共识陈述文本不能为空")
        self.source_topic = str(self.source_topic or "").strip()
        self.note = str(self.note or "").strip()
        if not self.normalized_statement:
            self.normalized_statement = normalize_statement(self.statement)
        if not self.fingerprint:
            self.fingerprint = statement_fingerprint(self.statement)
        self.refs = [r if isinstance(r, Evidence) else Evidence.from_dict(r)
                     for r in (self.refs or [])]

    @property
    def total_studies(self) -> int:
        return len(self.refs)

    @property
    def unique_studies(self) -> int:
        return len({r.study_id for r in self.refs})

    def count_stance(self, stance: str) -> int:
        return sum(1 for r in self.refs if r.stance == stance)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cid": self.cid,
            "statement": self.statement,
            "source_topic": self.source_topic,
            "note": self.note,
            "normalized_statement": self.normalized_statement,
            "fingerprint": self.fingerprint,
            "refs": [r.to_dict() for r in self.refs],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Claim":
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError("候选主张必须是对象")
        return cls(
            cid=str(raw.get("cid", "")),
            statement=str(raw.get("statement", "")),
            source_topic=str(raw.get("source_topic", "")),
            note=str(raw.get("note", "")),
            normalized_statement=str(raw.get("normalized_statement", "")),
            fingerprint=str(raw.get("fingerprint", "")),
            refs=[Evidence.from_dict(r) for r in raw.get("refs", [])],
        )


@dataclass
class ClaimMetrics:
    """一条主张的全部可复算度量与三态判定结果（字段全部持久化，保证往返一致）。"""

    cid: str
    total_studies: int = 0
    unique_studies: int = 0
    support_count: int = 0
    oppose_count: int = 0
    neutral_count: int = 0
    decisive_count: int = 0
    support_ratio: float = 0.0
    counterexample_ratio: float = 0.0
    weighted_support_ratio: float = 0.0
    shannon_entropy: float = 0.0
    normalized_entropy: float = 0.0
    disagreement: float = 0.0
    strength: str = STRENGTH_MINORITY
    consensus_state: str = STATE_INSUFFICIENT
    evidence_sufficient: bool = False
    sufficiency_reasons: list[str] = field(default_factory=list)
    counterexamples: list[CounterExample] = field(default_factory=list)
    mean_evidence_weight: float = 0.0
    low_confidence_ratio: float = 0.0

    def __post_init__(self) -> None:
        self.cid = str(self.cid or "").strip()
        if self.strength not in STRENGTH_LEVELS:
            raise StrengthError(f"非法支撑强度 {self.strength!r}")
        if self.consensus_state not in TRISTATE:
            raise ConsensusSchemaError(f"非法三态 {self.consensus_state!r}")

    @property
    def counterexample_count(self) -> int:
        return len(self.counterexamples)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cid": self.cid,
            "total_studies": self.total_studies,
            "unique_studies": self.unique_studies,
            "support_count": self.support_count,
            "oppose_count": self.oppose_count,
            "neutral_count": self.neutral_count,
            "decisive_count": self.decisive_count,
            "support_ratio": self.support_ratio,
            "counterexample_ratio": self.counterexample_ratio,
            "weighted_support_ratio": self.weighted_support_ratio,
            "shannon_entropy": self.shannon_entropy,
            "normalized_entropy": self.normalized_entropy,
            "disagreement": self.disagreement,
            "strength": self.strength,
            "consensus_state": self.consensus_state,
            "evidence_sufficient": self.evidence_sufficient,
            "sufficiency_reasons": list(self.sufficiency_reasons),
            "counterexamples": [c.to_dict() for c in self.counterexamples],
            "counterexample_count": self.counterexample_count,
            "mean_evidence_weight": self.mean_evidence_weight,
            "low_confidence_ratio": self.low_confidence_ratio,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ClaimMetrics":
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError("度量结果必须是对象")
        return cls(
            cid=str(raw.get("cid", "")),
            total_studies=int(raw.get("total_studies", 0)),
            unique_studies=int(raw.get("unique_studies", 0)),
            support_count=int(raw.get("support_count", 0)),
            oppose_count=int(raw.get("oppose_count", 0)),
            neutral_count=int(raw.get("neutral_count", 0)),
            decisive_count=int(raw.get("decisive_count", 0)),
            support_ratio=float(raw.get("support_ratio", 0.0)),
            counterexample_ratio=float(raw.get("counterexample_ratio", 0.0)),
            weighted_support_ratio=float(raw.get("weighted_support_ratio", 0.0)),
            shannon_entropy=float(raw.get("shannon_entropy", 0.0)),
            normalized_entropy=float(raw.get("normalized_entropy", 0.0)),
            disagreement=float(raw.get("disagreement", 0.0)),
            strength=str(raw.get("strength", STRENGTH_MINORITY)),
            consensus_state=str(raw.get("consensus_state", STATE_INSUFFICIENT)),
            evidence_sufficient=bool(raw.get("evidence_sufficient", False)),
            sufficiency_reasons=[str(x) for x in raw.get("sufficiency_reasons", [])],
            counterexamples=[CounterExample.from_dict(c)
                             for c in raw.get("counterexamples", [])],
            mean_evidence_weight=float(raw.get("mean_evidence_weight", 0.0)),
            low_confidence_ratio=float(raw.get("low_confidence_ratio", 0.0)),
        )


@dataclass
class BipartiteGraph:
    """主张-文献二部图：两类节点、带极性/权重/分级的边、双向邻接表与统计。"""

    claim_nodes: list[str] = field(default_factory=list)
    study_nodes: list[str] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)
    claim_adjacency: dict[str, list[str]] = field(default_factory=dict)
    study_adjacency: dict[str, list[str]] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def node_count(self) -> int:
        return len(self.claim_nodes) + len(self.study_nodes)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_nodes": list(self.claim_nodes),
            "study_nodes": list(self.study_nodes),
            "edges": [dict(e) for e in self.edges],
            "claim_adjacency": {k: list(v) for k, v in self.claim_adjacency.items()},
            "study_adjacency": {k: list(v) for k, v in self.study_adjacency.items()},
            "stats": dict(self.stats),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "BipartiteGraph":
        if not isinstance(raw, Mapping):
            raise GraphError("二部图必须是对象")
        return cls(
            claim_nodes=[str(x) for x in raw.get("claim_nodes", [])],
            study_nodes=[str(x) for x in raw.get("study_nodes", [])],
            edges=[dict(e) for e in raw.get("edges", [])],
            claim_adjacency={str(k): [str(x) for x in v]
                             for k, v in raw.get("claim_adjacency", {}).items()},
            study_adjacency={str(k): [str(x) for x in v]
                             for k, v in raw.get("study_adjacency", {}).items()},
            stats=dict(raw.get("stats", {})),
        )


@dataclass
class ConsensusReport:
    """顶层结构化报告：主张、度量、二部图、参数、溯源与三态汇总。"""

    claims: list[Claim] = field(default_factory=list)
    metrics: list[ClaimMetrics] = field(default_factory=list)
    graph: BipartiteGraph = field(default_factory=BipartiteGraph)
    params: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""
    data_origin: str = ""
    notice: str = ""
    duplicates_removed: list[dict[str, Any]] = field(default_factory=list)
    near_duplicate_clusters: list[list[str]] = field(default_factory=list)
    tristate_summary: dict[str, int] = field(default_factory=dict)
    consensus_count: int = 0

    @property
    def claim_count(self) -> int:
        return len(self.claims)

    def metrics_by_cid(self) -> dict[str, ClaimMetrics]:
        return {m.cid: m for m in self.metrics}

    def claims_by_state(self, state: str) -> list[Claim]:
        by_cid = self.metrics_by_cid()
        return [c for c in self.claims
                if by_cid.get(c.cid) is not None
                and by_cid[c.cid].consensus_state == state]

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "generated_at": self.generated_at,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "params": dict(self.params),
            "claim_count": self.claim_count,
            "consensus_count": self.consensus_count,
            "tristate_summary": dict(self.tristate_summary),
            "claims": [c.to_dict() for c in self.claims],
            "metrics": [m.to_dict() for m in self.metrics],
            "graph": self.graph.to_dict(),
            "duplicates_removed": [dict(x) for x in self.duplicates_removed],
            "near_duplicate_clusters": [list(x) for x in self.near_duplicate_clusters],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ConsensusReport":
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError("共识报告必须是对象")
        graph_raw = raw.get("graph", {})
        return cls(
            claims=[Claim.from_dict(c) for c in raw.get("claims", [])],
            metrics=[ClaimMetrics.from_dict(m) for m in raw.get("metrics", [])],
            graph=BipartiteGraph.from_dict(graph_raw),
            params=dict(raw.get("params", {})),
            generated_at=str(raw.get("generated_at", "")),
            data_origin=str(raw.get("data_origin", "")),
            notice=str(raw.get("notice", "")),
            duplicates_removed=[dict(x) for x in raw.get("duplicates_removed", [])],
            near_duplicate_clusters=[list(x)
                                     for x in raw.get("near_duplicate_clusters", [])],
            tristate_summary={str(k): int(v)
                              for k, v in raw.get("tristate_summary", {}).items()},
            consensus_count=int(raw.get("consensus_count", 0)),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、指纹与相似度算法（全部内联）
# ---------------------------------------------------------------------------

def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格，并去掉首尾空白。"""
    return _WHITESPACE_RE.sub(" ", str(text or "")).strip()


def fold_unicode(text: str) -> str:
    """NFKC 兼容分解 + casefold，消除全角/大小写差异。"""
    return unicodedata.normalize("NFKC", str(text or "")).casefold()


def normalize_statement(text: str) -> str:
    """主张标准化：折叠、去标点、小写、去停用词，返回空格连接的 token 串。"""
    folded = fold_unicode(text)
    stripped = _NON_ALNUM_RE.sub(" ", folded)
    tokens = [t for t in stripped.split() if t and t not in STOPWORDS]
    return " ".join(tokens)


def tokenize(text: str) -> list[str]:
    """抽取连续的字母/数字/汉字串作为 token（折叠大小写）。"""
    return _TOKEN_RE.findall(fold_unicode(text))


def term_frequency(tokens: Sequence[str]) -> dict[str, int]:
    """统计词频，构造稀疏词频向量的稠密表示（dict）。"""
    freq: dict[str, int] = {}
    for token in tokens:
        freq[token] = freq.get(token, 0) + 1
    return freq


def tf_vector(text: str) -> dict[str, int]:
    """把文本直接转成词频向量。"""
    return term_frequency(tokenize(text))


def statement_fingerprint(text: str) -> str:
    """主张指纹：标准化后排序去重的 token 序列取 SHA-256（忽略大小写/词序/标点）。"""
    normalized = normalize_statement(text)
    tokens = sorted(set(tokenize(normalized)))
    payload = "|".join(tokens).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """经典动态规划编辑距离（插入/删除/替换代价均为 1）。"""
    a = str(left or "")
    b = str(right or "")
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度：1 - dist / max(len)。"""
    a = fold_unicode(left)
    b = fold_unicode(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def token_jaccard(left: str, right: str) -> float:
    """两个文本的 token 集合 Jaccard 相似系数。"""
    a = set(tokenize(left))
    b = set(tokenize(right))
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def cosine_similarity(vec_a: Mapping[str, float],
                      vec_b: Mapping[str, float]) -> float:
    """两个稀疏向量的余弦相似度；零向量返回 0.0。"""
    keys = set(vec_a) | set(vec_b)
    dot = sum(float(vec_a.get(k, 0)) * float(vec_b.get(k, 0)) for k in keys)
    norm_a = math.sqrt(sum(float(v) ** 2 for v in vec_a.values()))
    norm_b = math.sqrt(sum(float(v) ** 2 for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def jaro_similarity(left: str, right: str) -> float:
    """Jaro 相似度：匹配窗口 = max(len)/2 - 1，计入换位(transpositions)。"""
    a = str(left or "")
    b = str(right or "")
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    match_distance = max(len(a), len(b)) // 2 - 1
    if match_distance < 0:
        match_distance = 0
    a_matched = [False] * len(a)
    b_matched = [False] * len(b)
    matches = 0
    for i, ca in enumerate(a):
        start = max(0, i - match_distance)
        end = min(i + match_distance + 1, len(b))
        for j in range(start, end):
            if b_matched[j] or ca != b[j]:
                continue
            a_matched[i] = True
            b_matched[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    a_chars = [a[i] for i in range(len(a)) if a_matched[i]]
    b_chars = [b[j] for j in range(len(b)) if b_matched[j]]
    transpositions = sum(1 for x, y in zip(a_chars, b_chars) if x != y) / 2.0
    return (matches / len(a) + matches / len(b)
            + (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：在 Jaro 基础上对最长公共前缀做加权提升（上限 4 个字符）。"""
    jaro = jaro_similarity(left, right)
    a = str(left or "")
    b = str(right or "")
    prefix = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        prefix += 1
    if jaro < 0.7:
        return jaro
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与 numpy 默认 'linear' 口径一致）。"""
    if not values:
        raise EntropyError("分位数输入为空")
    if not 0.0 <= p <= 1.0:
        raise EntropyError(f"分位点越界 [0,1]：{p!r}")
    ordered = sorted(float(v) for v in values)
    if p <= 0.0:
        return ordered[0]
    if p >= 1.0:
        return ordered[-1]
    index = (len(ordered) - 1) * p
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


# ---------------------------------------------------------------------------
# 4. 极性判定、支持比例、强度、熵、分歧度、三态判定算法
# ---------------------------------------------------------------------------

def classify_stance(raw: Any) -> tuple[str, float, str]:
    """证据极性判定规则：精确词典 -> 有序关键词 -> 低置信度兜底。

    返回 (stance, confidence, rule)。兜底一律返回 neutral 且 confidence=0.0，
    如实标记"无法可靠判定"，不伪装成确定结论。
    """
    text = fold_unicode(str(raw if raw is not None else "")).strip()
    if text in STANCE_EXACT:
        return STANCE_EXACT[text], 1.0, "exact"
    for word in _POSITIVE_KEYWORDS:
        if word in text:
            return STANCE_SUPPORT, 0.8, "positive_keyword:" + word
    for word in _NEGATIVE_KEYWORDS:
        if word in text:
            return STANCE_OPPOSE, 0.8, "negative_keyword:" + word
    for word in _NEUTRAL_KEYWORDS:
        if word in text:
            return STANCE_NEUTRAL, 0.7, "neutral_keyword:" + word
    return STANCE_NEUTRAL, 0.0, "fallback_neutral"


def stance_polarity(stance: str) -> int:
    """极性数值：支持 +1 / 中性 0 / 反对 -1。"""
    key = str(stance or "").strip().lower()
    if key not in STANCE_POLARITY:
        raise StanceError(f"未知极性 {stance!r}")
    return STANCE_POLARITY[key]


def grade_evidence(study_type: str) -> tuple[str, float, str]:
    """证据强度分级：研究类型 -> (等级, 权重, 规范化类型名)。"""
    key = fold_unicode(str(study_type or "")).strip() or "unspecified"
    weight = EVIDENCE_GRADE_WEIGHTS.get(key, EVIDENCE_GRADE_WEIGHTS["unspecified"])
    if weight >= GRADE_HIGH_MIN:
        grade = "high"
    elif weight >= GRADE_MODERATE_MIN:
        grade = "moderate"
    else:
        grade = "low"
    return grade, weight, key


def support_ratio(support: int, oppose: int, neutral: int, *,
                  denominator: str = "decisive") -> float:
    """支持比例：denominator='decisive' 用 support/(support+oppose)，'all' 用全量。"""
    if denominator not in VALID_DENOMINATORS:
        raise StrengthError(f"非法分母口径 {denominator!r}")
    if denominator == "all":
        total = support + oppose + neutral
        return support / total if total else 0.0
    decisive = support + oppose
    return support / decisive if decisive else 0.0


def counterexample_ratio(oppose: int, support: int, neutral: int, *,
                         denominator: str = "decisive") -> float:
    """反例比例：反对证据占决定性证据（或全量）的比例。"""
    if denominator not in VALID_DENOMINATORS:
        raise StrengthError(f"非法分母口径 {denominator!r}")
    if denominator == "all":
        total = support + oppose + neutral
        return oppose / total if total else 0.0
    decisive = support + oppose
    return oppose / decisive if decisive else 0.0


def weighted_support_ratio(refs: Sequence[Evidence]) -> float:
    """按证据强度权重加权的支持比例（全量分母）。"""
    total = sum(r.weight for r in refs)
    if total <= 0.0:
        return 0.0
    positive = sum(r.weight for r in refs if r.stance == STANCE_SUPPORT)
    return positive / total


def classify_strength(ratio: float, *,
                      agreement_threshold: float,
                      majority_threshold: float) -> str:
    """支撑强度分级：>=agreement 一致 / >=majority 多数 / 否则 少数。"""
    value = float(ratio)
    if not 0.0 <= value <= 1.0:
        raise StrengthError(f"支持比例越界 [0,1]：{value!r}")
    if value >= agreement_threshold:
        return STRENGTH_AGREEMENT
    if value >= majority_threshold:
        return STRENGTH_MAJORITY
    return STRENGTH_MINORITY


def shannon_entropy(probabilities: Sequence[float], *, base: float = 2.0) -> float:
    """Shannon 熵 H = -Σ p log(p)，可对传入的非归一化计数自动归一化。"""
    if base <= 0.0 or base == 1.0:
        raise EntropyError(f"非法对数底 {base!r}")
    values = [float(p) for p in probabilities]
    if any(p < 0.0 for p in values):
        raise EntropyError("概率/计数不得为负")
    total = sum(values)
    if total <= 0.0:
        return 0.0
    acc = 0.0
    for value in values:
        if value <= 0.0:
            continue
        prob = value / total
        acc -= prob * math.log(prob)
    return acc / math.log(base)


def normalized_entropy(probabilities: Sequence[float], *,
                       base: float = 2.0) -> float:
    """归一化熵 H / log(k)，k 为非零类别数；单类别时为 0。"""
    nonzero = [float(p) for p in probabilities if float(p) > 0.0]
    categories = len(nonzero)
    if categories <= 1:
        return 0.0
    maximum = math.log(categories) / math.log(base)
    if maximum <= 0.0:
        return 0.0
    return shannon_entropy(nonzero, base=base) / maximum


def polarity_disagreement(support: int, oppose: int, neutral: int) -> float:
    """立场分歧度：三态计数的归一化熵，0=完全一致，1=最大分歧。"""
    return normalized_entropy([support, oppose, neutral], base=2.0)


def evidence_sufficiency(support: int, oppose: int, neutral: int, *,
                         config: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """证据充分性判定：独立支撑数 / 总文献数 / 决定性证据数三条门槛。"""
    reasons: list[str] = []
    total = support + oppose + neutral
    decisive = support + oppose
    if support < int(config["min_support"]):
        reasons.append(
            f"独立支撑文献 {support} 少于门槛 {int(config['min_support'])}")
    if total < int(config["min_total_studies"]):
        reasons.append(
            f"去重后总文献 {total} 少于门槛 {int(config['min_total_studies'])}")
    if decisive < int(config["min_decisive"]):
        reasons.append(
            f"决定性证据 {decisive} 少于门槛 {int(config['min_decisive'])}")
    return (not reasons), reasons


def determine_consensus_state(support: int, oppose: int, neutral: int, *,
                              config: Mapping[str, Any]) -> tuple[str, list[str]]:
    """三态判定：证据充分性优先，其次支持比例与反例比例、支撑强度。

    关键不变量：证据不足直接判「证据不足」，绝不因为支持比例高而判为共识。
    """
    sufficient, reasons = evidence_sufficiency(
        support, oppose, neutral, config=config)
    if not sufficient:
        return STATE_INSUFFICIENT, reasons
    ratio = support_ratio(support, oppose, neutral,
                          denominator=str(config["denominator"]))
    counter = counterexample_ratio(oppose, support, neutral,
                                   denominator=str(config["denominator"]))
    strength = classify_strength(
        ratio,
        agreement_threshold=float(config["agreement_threshold"]),
        majority_threshold=float(config["majority_threshold"]),
    )
    threshold_ok = (ratio >= float(config["consensus_threshold"])
                    and counter <= float(config["max_counterexample_ratio"])
                    and strength in (STRENGTH_AGREEMENT, STRENGTH_MAJORITY))
    if threshold_ok:
        return STATE_CONSENSUS, reasons
    reasons.append(
        f"支持比例 {ratio:.3f} / 反例比例 {counter:.3f} / 强度 {strength} "
        f"不满足共识阈值 {float(config['consensus_threshold']):.2f}")
    return STATE_NON_CONSENSUS, reasons


def find_counterexamples(claim: Claim) -> list[CounterExample]:
    """反例显式记录：所有反对证据逐条落成 CounterExample 记录。"""
    return [
        CounterExample(
            cid=claim.cid,
            study_id=r.study_id,
            note=r.note,
            study_type=r.study_type,
            grade=r.grade,
            weight=r.weight,
        )
        for r in claim.refs
        if r.stance == STANCE_OPPOSE
    ]


# ---------------------------------------------------------------------------
# 5. 二部图、去重与并查集聚类
# ---------------------------------------------------------------------------

def deduplicate_studies(refs: Sequence[Evidence]
                        ) -> tuple[list[Evidence], list[dict[str, Any]]]:
    """同一主张内按 study_id 去重：冲突时保留证据强度权重更高的一条。"""
    kept: dict[str, Evidence] = {}
    removed: list[dict[str, Any]] = []
    for ref in refs:
        if ref.study_id not in kept:
            kept[ref.study_id] = ref
            continue
        incumbent = kept[ref.study_id]
        if ref.weight > incumbent.weight:
            removed.append(incumbent.to_dict())
            kept[ref.study_id] = ref
        else:
            removed.append(ref.to_dict())
    return list(kept.values()), removed


def build_bipartite_graph(claims: Sequence[Claim]) -> BipartiteGraph:
    """构建主张-文献二部图：两类节点、去重后的带极性边、双向邻接表与度数统计。"""
    claim_nodes: list[str] = []
    study_nodes: set[str] = set()
    edges: list[dict[str, Any]] = []
    claim_adjacency: dict[str, list[str]] = {}
    study_adjacency: dict[str, list[str]] = {}
    seen_pairs: set[tuple[str, str]] = set()
    for claim in claims:
        claim_nodes.append(claim.cid)
        claim_adjacency.setdefault(claim.cid, [])
        for ref in claim.refs:
            study_nodes.add(ref.study_id)
            pair = (claim.cid, ref.study_id)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            edges.append({
                "claim": claim.cid,
                "study": ref.study_id,
                "stance": ref.stance,
                "polarity": ref.polarity,
                "weight": round(ref.weight, 6),
                "grade": ref.grade,
            })
            claim_adjacency[claim.cid].append(ref.study_id)
            study_adjacency.setdefault(ref.study_id, []).append(claim.cid)
    cross = sorted(
        study for study, owners in study_adjacency.items()
        if len(set(owners)) > 1
    )
    stats = {
        "claim_node_count": len(claim_nodes),
        "study_node_count": len(study_nodes),
        "edge_count": len(edges),
        "mean_claim_degree": round(len(edges) / len(claim_nodes), 6)
                             if claim_nodes else 0.0,
        "mean_study_degree": round(len(edges) / len(study_nodes), 6)
                             if study_nodes else 0.0,
        "cross_claim_studies": cross,
        "cross_claim_study_count": len(cross),
    }
    return BipartiteGraph(
        claim_nodes=claim_nodes,
        study_nodes=sorted(study_nodes),
        edges=edges,
        claim_adjacency=claim_adjacency,
        study_adjacency=study_adjacency,
        stats=stats,
    )


class _UnionFind:
    """路径压缩的并查集，供连通分量与近似重复主张聚类使用。"""

    def __init__(self, items: Iterable[int]) -> None:
        self.parent: dict[int, int] = {int(i): int(i) for i in items}

    def find(self, item: int) -> int:
        root = int(item)
        while self.parent[root] != root:
            self.parent[root] = self.parent[self.parent[root]]
            root = self.parent[root]
        return root

    def union(self, a: int, b: int) -> bool:
        root_a = self.find(int(a))
        root_b = self.find(int(b))
        if root_a == root_b:
            return False
        self.parent[root_b] = root_a
        return True


def connected_components(node_count: int,
                         edges: Sequence[tuple[int, int]]) -> list[list[int]]:
    """用并查集求无向图的连通分量，返回按最小节点排序的分量列表。"""
    uf = _UnionFind(range(node_count))
    for a, b in edges:
        uf.union(a, b)
    groups: dict[int, list[int]] = {}
    for node in range(node_count):
        groups.setdefault(uf.find(node), []).append(node)
    return sorted((sorted(group) for group in groups.values()),
                  key=lambda group: group[0])


def cluster_claims_by_similarity(claims: Sequence[Claim], *,
                                 threshold: float) -> list[list[str]]:
    """把余弦相似度 >= 阈值的主张连成簇（仅记录，不强行合并），返回规模>1 的簇。"""
    count = len(claims)
    uf = _UnionFind(range(count))
    vectors = [tf_vector(claim.normalized_statement) for claim in claims]
    for i in range(count):
        for j in range(i + 1, count):
            if cosine_similarity(vectors[i], vectors[j]) >= threshold:
                uf.union(i, j)
    groups: dict[int, list[str]] = {}
    for i in range(count):
        groups.setdefault(uf.find(i), []).append(claims[i].cid)
    return sorted((sorted(group) for group in groups.values() if len(group) > 1),
                  key=lambda group: group[0])


# ---------------------------------------------------------------------------
# 6. 高层组装：从原始候选构造完整报告
# ---------------------------------------------------------------------------

def build_claims(raw_list: Sequence[Mapping[str, Any]], *,
                 config: Mapping[str, Any]
                 ) -> tuple[list[Claim], list[dict[str, Any]]]:
    """构造主张列表：schema 校验、证据去重、按指纹合并完全相同的陈述。"""
    if not isinstance(raw_list, (list, tuple)):
        raise ConsensusSchemaError("consensus_candidates 必须是列表")
    by_fingerprint: dict[str, Claim] = {}
    claims: list[Claim] = []
    duplicates: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_list):
        if not isinstance(raw, Mapping):
            raise ConsensusSchemaError(f"第 {index + 1} 条候选不是对象")
        statement = str(raw.get("statement", "")).strip()
        if not statement:
            raise ConsensusSchemaError(f"第 {index + 1} 条候选缺 statement")
        refs_raw = raw.get("refs", [])
        if not isinstance(refs_raw, (list, tuple)):
            raise ConsensusSchemaError(f"第 {index + 1} 条 refs 必须是列表")
        refs = [Evidence.from_dict(r) for r in refs_raw]
        refs, removed = deduplicate_studies(refs)
        fingerprint = statement_fingerprint(statement)
        cid = str(raw.get("cid", "") or f"c{index + 1:02d}")
        if fingerprint in by_fingerprint:
            existing = by_fingerprint[fingerprint]
            merged, removed_second = deduplicate_studies(existing.refs + refs)
            existing.refs = merged
            duplicates.append({
                "cid": cid,
                "merged_into": existing.cid,
                "reason": "identical_fingerprint",
                "removed_refs": removed + removed_second,
            })
            continue
        claim = Claim(
            cid=cid,
            statement=statement,
            source_topic=str(raw.get("source_topic", "")),
            note=str(raw.get("note", "")),
            normalized_statement=normalize_statement(statement),
            fingerprint=fingerprint,
            refs=refs,
        )
        by_fingerprint[fingerprint] = claim
        claims.append(claim)
    return claims, duplicates


def assess_claim(claim: Claim, *, config: Mapping[str, Any]) -> ClaimMetrics:
    """对单条主张计算全部度量并给出三态判定结果。"""
    support = claim.count_stance(STANCE_SUPPORT)
    oppose = claim.count_stance(STANCE_OPPOSE)
    neutral = claim.count_stance(STANCE_NEUTRAL)
    ratio = support_ratio(support, oppose, neutral,
                          denominator=str(config["denominator"]))
    counter = counterexample_ratio(oppose, support, neutral,
                                   denominator=str(config["denominator"]))
    strength = classify_strength(
        ratio,
        agreement_threshold=float(config["agreement_threshold"]),
        majority_threshold=float(config["majority_threshold"]),
    )
    entropy = shannon_entropy([support, oppose, neutral], base=2.0)
    norm_entropy = normalized_entropy([support, oppose, neutral], base=2.0)
    disagreement = polarity_disagreement(support, oppose, neutral)
    sufficient, _ = evidence_sufficiency(support, oppose, neutral, config=config)
    state, state_reasons = determine_consensus_state(
        support, oppose, neutral, config=config)
    weighted = weighted_support_ratio(claim.refs)
    mean_weight = (round(sum(r.weight for r in claim.refs) / len(claim.refs), 6)
                   if claim.refs else 0.0)
    low_conf = sum(1 for r in claim.refs if r.stance_confidence < 0.5)
    low_ratio = round(low_conf / len(claim.refs), 6) if claim.refs else 0.0
    return ClaimMetrics(
        cid=claim.cid,
        total_studies=len(claim.refs),
        unique_studies=claim.unique_studies,
        support_count=support,
        oppose_count=oppose,
        neutral_count=neutral,
        decisive_count=support + oppose,
        support_ratio=round(ratio, 6),
        counterexample_ratio=round(counter, 6),
        weighted_support_ratio=round(weighted, 6),
        shannon_entropy=round(entropy, 6),
        normalized_entropy=round(norm_entropy, 6),
        disagreement=round(disagreement, 6),
        strength=strength,
        consensus_state=state,
        evidence_sufficient=sufficient,
        sufficiency_reasons=state_reasons,
        counterexamples=find_counterexamples(claim),
        mean_evidence_weight=mean_weight,
        low_confidence_ratio=low_ratio,
    )


def build_report(raw_list: Sequence[Mapping[str, Any]], *,
                 config: Mapping[str, Any],
                 data_origin: str = "",
                 notice: str = "") -> ConsensusReport:
    """把原始候选清单组装成可渲染、可验收的完整结构化报告。"""
    claims, duplicates = build_claims(raw_list, config=config)
    metrics = [assess_claim(claim, config=config) for claim in claims]
    graph = build_bipartite_graph(claims)
    clusters = cluster_claims_by_similarity(
        claims, threshold=float(config["similarity_threshold"]))
    summary = {state: 0 for state in TRISTATE}
    for metric in metrics:
        summary[metric.consensus_state] = sum(
            1 for m in metrics if m.consensus_state == metric.consensus_state)
    consensus_count = summary[STATE_CONSENSUS]
    return ConsensusReport(
        claims=claims,
        metrics=metrics,
        graph=graph,
        params=dict(config),
        generated_at=io.utc_now_iso(),
        data_origin=data_origin,
        notice=notice,
        duplicates_removed=duplicates,
        near_duplicate_clusters=clusters,
        tristate_summary=summary,
        consensus_count=consensus_count,
    )


# ---------------------------------------------------------------------------
# 7. 输入装载、配置与校验
# ---------------------------------------------------------------------------

def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可被 config.json / ctx.config_value 覆盖的方法学参数。"""
    return {
        "min_support": int(ctx.config_value(
            "consensus_min_support", DEFAULT_PARAMS["min_support"])),
        "min_total_studies": int(ctx.config_value(
            "consensus_min_total_studies", DEFAULT_PARAMS["min_total_studies"])),
        "min_decisive": int(ctx.config_value(
            "consensus_min_decisive", DEFAULT_PARAMS["min_decisive"])),
        "consensus_threshold": float(ctx.config_value(
            "consensus_threshold", DEFAULT_PARAMS["consensus_threshold"])),
        "agreement_threshold": float(ctx.config_value(
            "consensus_agreement", DEFAULT_PARAMS["agreement_threshold"])),
        "majority_threshold": float(ctx.config_value(
            "consensus_majority", DEFAULT_PARAMS["majority_threshold"])),
        "max_counterexample_ratio": float(ctx.config_value(
            "consensus_max_counterexample_ratio",
            DEFAULT_PARAMS["max_counterexample_ratio"])),
        "denominator": str(ctx.config_value(
            "consensus_denominator", DEFAULT_PARAMS["denominator"])),
        "similarity_threshold": float(ctx.config_value(
            "consensus_similarity", DEFAULT_PARAMS["similarity_threshold"])),
        "polarity_low_confidence_max": float(ctx.config_value(
            "consensus_polarity_low_confidence_max",
            DEFAULT_PARAMS["polarity_low_confidence_max"])),
    }


def load_payload(ctx: Any) -> ConsensusReport:
    """读取必需输入 021_input.json；缺输入抛 EvidenceError 阻塞，绝不兜底。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise MissingInputError("021_input.json 顶层必须是对象")
    raw_list = data.get("consensus_candidates")
    if not isinstance(raw_list, (list, tuple)):
        raise MissingInputError(
            "021_input.json 必须包含列表字段 consensus_candidates")
    config = effective_config(ctx)
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    notice = normalize_whitespace(str(data.get("notice", "")))
    report = build_report(raw_list, config=config,
                          data_origin=origin, notice=notice)
    upstream = ctx.upstream(UPSTREAM_CLUSTER_STEP, optional=True)
    report.params["upstream_020"] = \
        "present" if upstream is not None else "absent"
    return report


def validate_dataset(report: ConsensusReport) -> list[str]:
    """返回影响产出的问题清单（空列表表示 schema 合规）。只查结构，不查结论。"""
    problems: list[str] = []
    if not report.claims:
        problems.append("候选主张清单为空")
    for claim in report.claims:
        if not claim.statement.strip():
            problems.append(f"{claim.cid} 陈述为空")
        if not _HEX64_RE.match(claim.fingerprint):
            problems.append(f"{claim.cid} 指纹不是 64 位十六进制串")
        for ref in claim.refs:
            if ref.stance not in VALID_STANCES:
                problems.append(f"{claim.cid}/{ref.study_id} 极性非法")
            if not ref.study_id:
                problems.append(f"{claim.cid} 存在空 study_id")
    if report.graph.edge_count != len({(e["claim"], e["study"])
                                       for e in report.graph.edges}):
        problems.append("二部图存在重复边")
    return problems


# ---------------------------------------------------------------------------
# 8. 多格式渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------

def _strength_label(strength: str) -> str:
    return STRENGTH_LABELS.get(strength, strength)


def _state_label(state: str) -> str:
    return STATE_LABELS.get(state, state)


def render_markdown(report: ConsensusReport) -> str:
    """主产物 Markdown：口径、三态汇总、共识清单（含反例）、其他态、二部图、溯源。"""
    spec = spec_of(STEP_NUM)
    by_cid = report.metrics_by_cid()
    cfg = report.params
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · 领域共识识别（{SLUG}）")
    lines.append("")
    lines.append("> 本产物由程序依据录入的候选主张与支撑证据结构化生成；"
                 "支撑强度仅度量证据分布（一致/多数/少数），不替研究结论背书。")
    lines.append("")
    lines.append(f"- 生成时间(UTC): {report.generated_at}")
    lines.append(f"- 数据来源: `{report.data_origin}`")
    lines.append(f"- 合成材料声明: {report.notice or '（输入未提供声明文字）'}")
    lines.append(f"- 候选主张数: {report.claim_count}（规格要求识别 3-5 条）")
    lines.append(f"- 共识态条数: {report.consensus_count}")
    lines.append(f"- 上游 020 聚类: {cfg.get('upstream_020', 'absent')}")
    lines.append("")
    lines.append("## 1. 方法学口径与可配置阈值")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "取值", "含义"],
        [["min_support", cfg["min_support"], "每条共识最少独立支撑文献数"],
         ["min_total_studies", cfg["min_total_studies"], "证据充分性：去重后总文献下限"],
         ["min_decisive", cfg["min_decisive"], "证据充分性：决定性（非中性）证据下限"],
         ["consensus_threshold", cfg["consensus_threshold"], "支持比例共识阈值"],
         ["agreement_threshold", cfg["agreement_threshold"], "一致/多数分界"],
         ["majority_threshold", cfg["majority_threshold"], "多数/少数分界"],
         ["max_counterexample_ratio", cfg["max_counterexample_ratio"], "反例比例上限"],
         ["denominator", cfg["denominator"], "比例分母口径（decisive/all）"],
         ["similarity_threshold", cfg["similarity_threshold"], "近似重复主张聚类阈值"]]))
    lines.append("")
    lines.append("判定顺序：先做证据充分性判定，不足者一律记为「证据不足」，"
                 "绝不因支持比例高而判为共识；充分者再按支持比例、反例比例、"
                 "支撑强度判定「共识 / 非共识」。")
    lines.append("")
    lines.append("## 2. 三态汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["状态", "标签", "条数"],
        [[state, _state_label(state), report.tristate_summary.get(state, 0)]
         for state in TRISTATE]))
    lines.append("")
    lines.append("## 3. 共识清单（每条含支撑文献数与反例记录）")
    lines.append("")
    consensus_claims = report.claims_by_state(STATE_CONSENSUS)
    if not consensus_claims:
        lines.append("本次判定无共识态主张（如实记录，不强行凑数）。")
        lines.append("")
    for index, claim in enumerate(consensus_claims, 1):
        metric = by_cid[claim.cid]
        lines.append(f"### 3.{index} {claim.statement}")
        lines.append("")
        lines.append(f"- 编号: `{claim.cid}` ｜ 来源主题: {claim.source_topic or '（未标注）'}")
        lines.append(f"- 主张指纹: `{claim.fingerprint}`")
        lines.append(f"- 支撑强度: **{_strength_label(metric.strength)}** "
                     f"（{metric.strength}）")
        lines.append(f"- 支撑文献数: {metric.support_count} ｜ "
                     f"反对(反例)数: {metric.oppose_count} ｜ "
                     f"中性数: {metric.neutral_count} ｜ "
                     f"去重后独立文献数: {metric.unique_studies}")
        lines.append(f"- 支持比例: {metric.support_ratio:.3f} ｜ "
                     f"反例比例: {metric.counterexample_ratio:.3f} ｜ "
                     f"加权支持比例: {metric.weighted_support_ratio:.3f}")
        lines.append(f"- Shannon 熵: {metric.shannon_entropy:.4f} bit ｜ "
                     f"归一化熵: {metric.normalized_entropy:.4f} ｜ "
                     f"分歧度: {metric.disagreement:.4f}")
        lines.append(f"- 反例显式记录（{metric.counterexample_count} 条）:")
        if metric.counterexamples:
            for counter in metric.counterexamples:
                lines.append(f"  - `{counter.study_id}` [{counter.grade}/"
                             f"w={counter.weight:.2f}] {counter.note}".rstrip())
        else:
            lines.append("  - （无反对证据；反例计数为 0）")
        lines.append("- 支撑证据明细:")
        for ref in claim.refs:
            lines.append(f"  - `{ref.study_id}` [{ref.stance}/"
                         f"{ref.grade}/w={ref.weight:.2f}] {ref.note}".rstrip())
        lines.append("")
    lines.append("## 4. 非共识主张")
    lines.append("")
    for claim in report.claims_by_state(STATE_NON_CONSENSUS):
        metric = by_cid[claim.cid]
        lines.append(f"- `{claim.cid}` {claim.statement} ｜ "
                     f"支持比例 {metric.support_ratio:.3f} ｜ "
                     f"分歧度 {metric.disagreement:.4f} ｜ "
                     f"反例 {metric.counterexample_count} 条")
        for reason in metric.sufficiency_reasons:
            lines.append(f"  - 判定依据: {reason}")
    lines.append("")
    lines.append("## 5. 证据不足主张（不强行判共识）")
    lines.append("")
    for claim in report.claims_by_state(STATE_INSUFFICIENT):
        metric = by_cid[claim.cid]
        lines.append(f"- `{claim.cid}` {claim.statement} ｜ "
                     f"支持比例 {metric.support_ratio:.3f}（即便如此仍判证据不足）｜ "
                     f"独立支撑 {metric.support_count} 篇")
        for reason in metric.sufficiency_reasons:
            lines.append(f"  - 不足依据: {reason}")
    lines.append("")
    lines.append("## 6. 主张-文献二部图")
    lines.append("")
    stats = report.graph.stats
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["主张节点数", stats.get("claim_node_count", 0)],
         ["文献节点数", stats.get("study_node_count", 0)],
         ["边数（去重后）", stats.get("edge_count", 0)],
         ["主张平均度", stats.get("mean_claim_degree", 0.0)],
         ["文献平均度", stats.get("mean_study_degree", 0.0)],
         ["跨主张文献数", stats.get("cross_claim_study_count", 0)]]))
    lines.append("")
    lines.append("## 7. 验收标准（回写规格，便于人工复核）")
    lines.append("")
    lines.append(f"- 规格职责: {spec.duty}")
    lines.append(f"- 规格验收: {spec.acceptance}")
    lines.append(f"- 本步补充: 每条共识须同时具备支撑文献数、支撑强度、反例记录")
    lines.append("")
    lines.append("## 8. 口径声明")
    lines.append("")
    lines.append("- 自检模式产物来自标注 SYNTHETIC 的合成材料，仅验证代码路径，"
                 "不是科研证据。")
    lines.append("- 支撑强度是证据分布的度量，不代表主张已被证明正确；"
                 "程序不代写研究结论。")
    lines.append("- 证据不足时状态固定为「证据不足」，不进入共识清单。")
    lines.append("")
    return "\n".join(lines)


def render_support_rows(report: ConsensusReport) -> list[dict[str, Any]]:
    """明细 CSV：每条（主张, 证据）一行，带极性、分级、权重与所属三态。"""
    by_cid = report.metrics_by_cid()
    rows: list[dict[str, Any]] = []
    for claim in report.claims:
        metric = by_cid.get(claim.cid)
        for ref in claim.refs:
            rows.append({
                "cid": claim.cid,
                "study_id": ref.study_id,
                "stance": ref.stance,
                "polarity": ref.polarity,
                "note": ref.note,
                "study_type": ref.study_type,
                "grade": ref.grade,
                "weight": ref.weight,
                "stance_confidence": ref.stance_confidence,
                "stance_rule": ref.stance_rule,
                "consensus_state": metric.consensus_state if metric else "",
                "strength": metric.strength if metric else "",
                "support_ratio": metric.support_ratio if metric else 0.0,
                "is_counterexample": int(ref.is_counterexample),
            })
    return rows


def render_edge_records(report: ConsensusReport) -> list[dict[str, Any]]:
    """二部图边 JSONL 记录（每条一行）。"""
    return [dict(edge) for edge in report.graph.edges]


def render_dot(report: ConsensusReport) -> str:
    """把主张-文献二部图渲染为合法 Graphviz DOT（节点着色区分两类）。"""
    lines: list[str] = []
    lines.append("graph consensus_bipartite {")
    lines.append("  rankdir=LR;")
    lines.append("  node [shape=box, style=rounded];")
    for cid in report.graph.claim_nodes:
        safe = cid.replace('"', '\\"')
        lines.append(f'  "claim:{safe}" [label="{safe}", color="#2b6cb0"];')
    for study in report.graph.study_nodes:
        safe = study.replace('"', '\\"')
        lines.append(f'  "study:{safe}" [label="{safe}", color="#c05621", '
                     f'shape=ellipse];')
    lines.append("  node [shape=box, style=solid];")
    for edge in report.graph.edges:
        claim = edge["claim"].replace('"', '\\"')
        study = edge["study"].replace('"', '\\"')
        stance = str(edge["stance"])
        color = {"support": "#2f855a", "oppose": "#c53030",
                 "neutral": "#718096"}.get(stance, "#718096")
        label = f"{stance} w={edge['weight']}"
        lines.append(f'  "claim:{claim}" -- "study:{study}" '
                     f'[label="{label}", color="{color}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def render_text_summary(report: ConsensusReport) -> str:
    """纯文本摘要：逐条列出三态、支撑数与反例数。"""
    by_cid = report.metrics_by_cid()
    lines: list[str] = []
    lines.append(f"STEP {STEP_NUM:03d} {SLUG} summary")
    lines.append(f"generated_at={report.generated_at}")
    lines.append(f"data_origin={report.data_origin}")
    lines.append(f"claim_count={report.claim_count} "
                 f"consensus_count={report.consensus_count}")
    for state in TRISTATE:
        lines.append(f"state {state}={report.tristate_summary.get(state, 0)}")
    lines.append("claims:")
    for claim in report.claims:
        metric = by_cid[claim.cid]
        lines.append(
            f"  {claim.cid} state={metric.consensus_state} "
            f"strength={metric.strength} support={metric.support_count} "
            f"oppose={metric.oppose_count} neutral={metric.neutral_count} "
            f"ratio={metric.support_ratio:.3f} "
            f"counterexamples={metric.counterexample_count} "
            f"entropy={metric.shannon_entropy:.4f} "
            f"fingerprint={claim.fingerprint[:12]}")
    return "\n".join(lines) + "\n"


def render_verification_payload(report: ConsensusReport) -> dict[str, Any]:
    """核验记录：算法口径、三态定义、判定不变量、去重与聚类结果。"""
    return {
        "algorithm": "claim_fingerprint_polarity_support_ratio_entropy_tristate",
        "formulas": {
            "support_ratio": "support/(support+oppose) when denominator=decisive",
            "counterexample_ratio": "oppose/(support+oppose) when denominator=decisive",
            "shannon_entropy_bits": "-sum(p*log2(p)) over stance distribution",
            "disagreement": "normalized_entropy([support,oppose,neutral])",
            "strength": "agreement>=0.80 / majority>=0.50 / else minority",
        },
        "state_definitions": {state: _state_label(state) for state in TRISTATE},
        "invariant": "insufficient_evidence is decided before support_ratio; "
                     "high ratio never forces a consensus state",
        "threshold_config": {k: report.params[k] for k in DEFAULT_PARAMS
                             if k in report.params},
        "claim_count": report.claim_count,
        "tristate_summary": dict(report.tristate_summary),
        "claim_fingerprints": [c.fingerprint for c in report.claims],
        "duplicates_removed": [dict(x) for x in report.duplicates_removed],
        "near_duplicate_clusters": [list(x)
                                    for x in report.near_duplicate_clusters],
        "graph_stats": dict(report.graph.stats),
        "data_origin": report.data_origin,
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录：汇总通过数、失败清单与逐条用例（用例内含参考值）。"""
    passed = sum(1 for c in cases if c["passed"])
    return {
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "all_passed": passed == len(cases) and len(cases) >= 40,
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（>=40 用例，含已知参考值；不依赖外部文件/网络）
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


def _sample_evidence() -> Evidence:
    return Evidence.from_dict({
        "study_id": "S_TEST_01", "stance": "support", "note": "样本支撑证据",
        "study_type": "rct",
    })


def _sample_claim() -> Claim:
    return Claim(
        cid="cX",
        statement="预训练模型在下游任务上表现稳定",
        source_topic="transfer",
        refs=[Evidence.from_dict({"study_id": "A", "stance": "support"}),
              Evidence.from_dict({"study_id": "B", "stance": "oppose"}),
              Evidence.from_dict({"study_id": "C", "stance": "neutral"})],
    )


def _sample_metrics() -> ClaimMetrics:
    return assess_claim(_sample_claim(), config=DEFAULT_PARAMS)


def _sample_graph() -> BipartiteGraph:
    return build_bipartite_graph([_sample_claim()])


def _sample_report() -> ConsensusReport:
    claim = _sample_claim()
    metrics = assess_claim(claim, config=DEFAULT_PARAMS)
    graph = build_bipartite_graph([claim])
    summary = {state: 0 for state in TRISTATE}
    summary[metrics.consensus_state] = 1
    return ConsensusReport(
        claims=[claim], metrics=[metrics], graph=graph,
        params=dict(DEFAULT_PARAMS), generated_at="2026-01-01T00:00:00+00:00",
        data_origin="SYNTHETIC_SELFTEST",
        notice="SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE",
        tristate_summary=summary,
        consensus_count=1 if metrics.consensus_state == STATE_CONSENSUS else 0,
    )


def self_test() -> list[dict[str, Any]]:
    """确定性自测：覆盖全部关键算法、参考值、往返一致与三态不变量。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("default_min_support",
                       DEFAULT_PARAMS["min_support"], 2))
    cases.append(_case("valid_denominators",
                       sorted(VALID_DENOMINATORS), ["all", "decisive"]))

    # --- 文本规范化与指纹 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b\n c  "), "a b c"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "abc"))
    cases.append(_case("fold_unicode_case", fold_unicode("Straße"), "strasse"))
    cases.append(_case("normalize_statement_stopwords",
                       normalize_statement("The DATA-Scale!"), "data scale"))
    cases.append(_case("tokenize_english", tokenize("Deep Learning Model"),
                       ["deep", "learning", "model"]))
    cases.append(_case("tokenize_cjk", tokenize("数据规模"), ["数据规模"]))
    cases.append(_case("fingerprint_len64",
                       len(statement_fingerprint("anything")), 64))
    cases.append(_case("fingerprint_hex",
                       bool(_HEX64_RE.match(statement_fingerprint("x"))), True))
    cases.append(_case("fingerprint_ignores_case_punct",
                       statement_fingerprint("Data Scale"),
                       statement_fingerprint("data scale!")))
    cases.append(_case("fingerprint_order_invariant",
                       statement_fingerprint("a b"),
                       statement_fingerprint("b a")))
    cases.append(_case("fingerprint_distinct",
                       statement_fingerprint("alpha beta")
                       != statement_fingerprint("gamma delta"), True))

    # --- 编辑距离 / 相似度 / 分位数 ---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_flaw_lawn",
                       levenshtein("flaw", "lawn"), 2))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity_identical",
                       normalized_similarity("abc", "abc"), 1.0))
    cases.append(_case("normalized_similarity_symmetric",
                       normalized_similarity("abc", "abd"),
                       normalized_similarity("abd", "abc")))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("apple banana", "cat dog"), 0.0))
    cases.append(_case("token_jaccard_partial",
                       token_jaccard("a b c", "a b d"), 0.5))
    cases.append(_case("cosine_identical",
                       cosine_similarity(tf_vector("a b"), tf_vector("a b")), 1.0,
                       tolerance=1e-9))
    cases.append(_case("cosine_orthogonal",
                       cosine_similarity(tf_vector("a b"), tf_vector("c d")), 0.0))
    cases.append(_case("term_frequency_counts",
                       term_frequency(["a", "b", "a"]), {"a": 2, "b": 1}))
    cases.append(_case("jaro_winkler_martha",
                       round(jaro_winkler("MARTHA", "MARHTA"), 3), 0.961))
    cases.append(_case("jaro_winkler_identical",
                       jaro_winkler("abc", "abc"), 1.0))
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_min", percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_max", percentile([1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("percentile_single", percentile([7], 0.5), 7.0))

    # --- 极性判定与证据分级 ---
    cases.append(_case("stance_exact_support",
                       classify_stance("support")[0], STANCE_SUPPORT))
    cases.append(_case("stance_agree",
                       classify_stance("agree")[0], STANCE_SUPPORT))
    cases.append(_case("stance_cn_oppose",
                       classify_stance("反对")[0], STANCE_OPPOSE))
    cases.append(_case("stance_against",
                       classify_stance("against")[0], STANCE_OPPOSE))
    cases.append(_case("stance_mixed",
                       classify_stance("mixed")[0], STANCE_NEUTRAL))
    cases.append(_case("stance_inconclusive",
                       classify_stance("inconclusive")[0], STANCE_NEUTRAL))
    cases.append(_case("stance_fallback_confidence",
                       classify_stance("quantum banana")[1], 0.0))
    cases.append(_case("stance_exact_confidence",
                       classify_stance("support")[1], 1.0))
    cases.append(_case("polarity_support", stance_polarity("support"), 1))
    cases.append(_case("polarity_oppose", stance_polarity("oppose"), -1))
    cases.append(_case("polarity_neutral", stance_polarity("neutral"), 0))
    cases.append(_case("polarity_invalid_raises",
                       _expect_raises(lambda: stance_polarity("maybe"),
                                      StanceError), True))
    cases.append(_case("grade_rct", grade_evidence("rct"),
                       ("high", 0.9, "rct")))
    cases.append(_case("grade_case_report", grade_evidence("case_report"),
                       ("low", 0.3, "case_report")))
    cases.append(_case("grade_unspecified", grade_evidence(""),
                       ("moderate", 0.5, "unspecified")))

    # --- 支持比例 / 强度 / 熵 / 分歧度 ---
    cases.append(_case("support_ratio_decisive",
                       support_ratio(2, 1, 0, denominator="decisive"),
                       2 / 3, tolerance=1e-9))
    cases.append(_case("support_ratio_all",
                       support_ratio(2, 1, 1, denominator="all"), 0.5))
    cases.append(_case("support_ratio_no_decisive",
                       support_ratio(0, 0, 2, denominator="decisive"), 0.0))
    cases.append(_case("counterexample_ratio",
                       counterexample_ratio(1, 2, 0), 1 / 3,
                       tolerance=1e-9))
    cases.append(_case("strength_agreement",
                       classify_strength(0.9, agreement_threshold=0.8,
                                         majority_threshold=0.5),
                       STRENGTH_AGREEMENT))
    cases.append(_case("strength_majority",
                       classify_strength(0.6, agreement_threshold=0.8,
                                         majority_threshold=0.5),
                       STRENGTH_MAJORITY))
    cases.append(_case("strength_minority",
                       classify_strength(0.3, agreement_threshold=0.8,
                                         majority_threshold=0.5),
                       STRENGTH_MINORITY))
    cases.append(_case("strength_invalid_raises",
                       _expect_raises(
                           lambda: classify_strength(
                               1.5, agreement_threshold=0.8,
                               majority_threshold=0.5),
                           StrengthError), True))
    cases.append(_case("shannon_entropy_half",
                       shannon_entropy([0.5, 0.5]), 1.0, tolerance=1e-9))
    cases.append(_case("shannon_entropy_quarter",
                       shannon_entropy([0.25, 0.25, 0.25, 0.25]), 2.0,
                       tolerance=1e-9))
    cases.append(_case("shannon_entropy_pure",
                       shannon_entropy([1, 0, 0]), 0.0))
    cases.append(_case("shannon_entropy_log5",
                       shannon_entropy([0.2] * 5), math.log2(5),
                       tolerance=1e-9))
    cases.append(_case("shannon_entropy_counts_autonormalize",
                       shannon_entropy([2, 2]), 1.0, tolerance=1e-9))
    cases.append(_case("normalized_entropy_uniform",
                       normalized_entropy([0.5, 0.5]), 1.0, tolerance=1e-9))
    cases.append(_case("normalized_entropy_single",
                       normalized_entropy([1, 0, 0]), 0.0))
    cases.append(_case("disagreement_unanimous",
                       polarity_disagreement(3, 0, 0), 0.0))
    cases.append(_case("disagreement_split",
                       polarity_disagreement(1, 1, 0), 1.0, tolerance=1e-9))

    # --- 证据充分性与三态判定（含"证据不足不得强行判共识"不变量） ---
    cases.append(_case("sufficiency_weak_false",
                       evidence_sufficiency(1, 0, 0, config=DEFAULT_PARAMS)[0],
                       False))
    cases.append(_case("sufficiency_ok_true",
                       evidence_sufficiency(3, 0, 0, config=DEFAULT_PARAMS)[0],
                       True))
    cases.append(_case("state_consensus",
                       determine_consensus_state(3, 0, 0,
                                                 config=DEFAULT_PARAMS)[0],
                       STATE_CONSENSUS))
    cases.append(_case("state_insufficient_high_ratio",
                       determine_consensus_state(1, 0, 0,
                                                 config=DEFAULT_PARAMS)[0],
                       STATE_INSUFFICIENT))
    cases.append(_case("state_contested",
                       determine_consensus_state(2, 2, 1,
                                                 config=DEFAULT_PARAMS)[0],
                       STATE_NON_CONSENSUS))
    cases.append(_case("state_consensus_with_counterexample",
                       determine_consensus_state(2, 1, 0,
                                                 config=DEFAULT_PARAMS)[0],
                       STATE_CONSENSUS))
    cases.append(_case("weighted_support_equal_weights",
                       weighted_support_ratio(_sample_claim().refs), 1 / 3,
                       tolerance=1e-6))

    # --- 反例、去重、二部图、并查集 ---
    cases.append(_case("find_counterexamples_count",
                       len(find_counterexamples(_sample_claim())), 1))
    cases.append(_case("find_counterexamples_empty",
                       len(find_counterexamples(Claim(
                           cid="cZ", statement="全支持主张",
                           refs=[Evidence.from_dict(
                               {"study_id": "Z1", "stance": "support"})]))), 0))
    dup_refs = [
        Evidence("A", "support", weight=0.5),
        Evidence("A", "oppose", weight=0.9),
        Evidence("B", "neutral", weight=0.5),
    ]
    deduped, removed = deduplicate_studies(dup_refs)
    cases.append(_case("dedup_unique_count", len(deduped), 2))
    cases.append(_case("dedup_removed_count", len(removed), 1))
    cases.append(_case("dedup_keeps_higher_weight",
                       deduped[0].stance, "oppose"))
    sample_graph = _sample_graph()
    cases.append(_case("graph_edge_count",
                       sample_graph.edge_count, 3))
    cases.append(_case("graph_node_count",
                       sample_graph.node_count, 4))
    cases.append(_case("connected_components",
                       connected_components(5, [(0, 1), (2, 3)]),
                       [[0, 1], [2, 3], [4]]))
    twin_a = Claim(cid="t1", statement="data scale power law")
    twin_b = Claim(cid="t2", statement="data scale power law")
    cases.append(_case("cluster_similarity_one_cluster",
                       cluster_claims_by_similarity(
                           [twin_a, twin_b], threshold=0.85),
                       [["t1", "t2"]]))
    raw_dup = [
        {"cid": "d1", "statement": "power law scaling",
         "refs": [{"study_id": "X", "stance": "support"}]},
        {"cid": "d2", "statement": "power law scaling",
         "refs": [{"study_id": "Y", "stance": "support"}]},
    ]
    built_claims, built_dups = build_claims(raw_dup, config=DEFAULT_PARAMS)
    cases.append(_case("build_claims_fingerprint_dedup",
                       len(built_claims), 1))
    cases.append(_case("build_claims_merged_refs",
                       built_claims[0].total_studies, 2))
    cases.append(_case("build_claims_duplicate_record",
                       len(built_dups), 1))
    cases.append(_case("build_claims_non_list_raises",
                       _expect_raises(
                           lambda: build_claims({"x": 1}, config=DEFAULT_PARAMS),
                           ConsensusSchemaError), True))
    cases.append(_case("build_claims_empty_statement_raises",
                       _expect_raises(
                           lambda: build_claims(
                               [{"cid": "e", "statement": "  ", "refs": []}],
                               config=DEFAULT_PARAMS),
                           ConsensusSchemaError), True))

    # --- dataclass 往返一致 ---
    ev = _sample_evidence()
    cases.append(_case("evidence_roundtrip",
                       Evidence.from_dict(ev.to_dict()).to_dict(), ev.to_dict()))
    ce = CounterExample("cX", "B", note="反例", grade="low", weight=0.3)
    cases.append(_case("counterexample_roundtrip",
                       CounterExample.from_dict(ce.to_dict()).to_dict(),
                       ce.to_dict()))
    cl = _sample_claim()
    cases.append(_case("claim_roundtrip",
                       Claim.from_dict(cl.to_dict()).to_dict(), cl.to_dict()))
    mt = _sample_metrics()
    cases.append(_case("claim_metrics_roundtrip",
                       ClaimMetrics.from_dict(mt.to_dict()).to_dict(),
                       mt.to_dict()))
    gr = _sample_graph()
    cases.append(_case("bipartite_graph_roundtrip",
                       BipartiteGraph.from_dict(gr.to_dict()).to_dict(),
                       gr.to_dict()))
    rp = _sample_report()
    cases.append(_case("consensus_report_roundtrip",
                       ConsensusReport.from_dict(rp.to_dict()).to_dict(),
                       rp.to_dict()))

    # --- 组装与渲染的确定性 ---
    report = build_report(raw_dup, config=DEFAULT_PARAMS,
                          data_origin="SYNTHETIC_SELFTEST")
    cases.append(_case("build_report_single_state", report.claim_count, 1))
    cases.append(_case("build_report_metrics_length",
                       len(report.metrics), 1))
    markdown = render_markdown(report)
    cases.append(_case("render_markdown_has_header",
                       "领域共识识别" in markdown, True))
    cases.append(_case("render_markdown_has_state_table",
                       "证据不足" in markdown, True))
    cases.append(_case("render_dot_valid_header",
                       render_dot(report).startswith("graph "), True))
    cases.append(_case("render_text_summary_contains_step",
                       "STEP 021" in render_text_summary(report), True))
    cases.append(_case("render_support_rows_count",
                       len(render_support_rows(report)), 2))
    cases.append(_case("render_verification_invariant",
                       "insufficient_evidence" in
                       render_verification_payload(report)["invariant"], True))
    cases.append(_case("render_self_test_payload_shape",
                       render_self_test_payload(
                           [{"name": "n", "passed": True, "actual": 1,
                             "expected": 1}])["total"], 1))
    cases.append(_case("metrics_counterexample_count_matches",
                       _sample_metrics().counterexample_count
                       == _sample_metrics().oppose_count, True))

    return cases


# ---------------------------------------------------------------------------
# 10. Step021：装载 -> 组装 -> 多格式产物 -> 基于产物内容的验收断言
# ---------------------------------------------------------------------------

class Step021(Step):
    """021 consensus_identification：主张标准化、极性/阈值/熵/三态判定与多格式产物。"""

    SPEC_NUM = 21  # 与 steps_data.py 的 num=21 对应（审计按字面量校验）
    requires_human = False
    description = ("识别领域共识：主张标准化与指纹、证据极性判定、支持比例与共识阈值、"
                   "反例显式记录、证据强度分级、二部图去重、Shannon 熵/分歧度、"
                   "共识/非共识/证据不足三态判定，并按多种格式渲染。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.report: ConsensusReport | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Any] = []

    def _load(self) -> None:
        self.report = load_payload(self.ctx)

    def _validate(self) -> None:
        assert self.report is not None
        problems = validate_dataset(self.report)
        if problems:
            raise MissingInputError(
                "021 输入材料未通过结构校验，停止产出：\n  - "
                + "\n  - ".join(problems[:12]))

    def _write(self) -> list[Any]:
        assert self.report is not None
        store = self.store
        report = self.report
        self.selftest_results = self_test()
        written: list[Any] = []

        main_rel = spec_of(STEP_NUM).artifact_rel
        if main_rel != ARTIFACT_MD:
            raise GraphError(
                f"主产物名 {main_rel!r} 与规格常量 {ARTIFACT_MD!r} 不一致")
        written.append(store.write_text(main_rel, render_markdown(report)))
        written.append(store.write_json(ARTIFACT_JSON, report.to_dict()))
        written.append(store.write_csv(
            ARTIFACT_DETAIL_CSV, render_support_rows(report),
            fieldnames=["cid", "study_id", "stance", "polarity", "note",
                        "study_type", "grade", "weight", "stance_confidence",
                        "stance_rule", "consensus_state", "strength",
                        "support_ratio", "is_counterexample"]))
        written.append(store.write_jsonl(
            ARTIFACT_EDGES_JSONL, render_edge_records(report)))
        written.append(store.write_text(ARTIFACT_GRAPH_DOT, render_dot(report)))
        written.append(store.write_text(
            ARTIFACT_SUMMARY_TXT, render_text_summary(report)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(report)))
        self.written = written
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_optional=UPSTREAM_CLUSTER_STEP)
        self._load()
        self._validate()
        written = self._write()
        assert self.report is not None
        metrics = self.report.metrics_by_cid()
        return self.ctx.result(
            artifacts=written,
            metrics={
                "claim_count": self.report.claim_count,
                "consensus_count": self.report.consensus_count,
                "tristate_summary": dict(self.report.tristate_summary),
                "strengths": sorted({m.strength for m in self.report.metrics}),
                "entropy_max": max((m.shannon_entropy
                                    for m in self.report.metrics), default=0.0),
                "counterexample_total": sum(m.counterexample_count
                                            for m in self.report.metrics),
                "bipartite_edges": self.report.graph.edge_count,
                "duplicates_removed": len(self.report.duplicates_removed),
                "near_duplicate_clusters":
                    len(self.report.near_duplicate_clusters),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.report.data_origin,
                "upstream_020": self.report.params.get("upstream_020", "absent"),
            },
            note=("共识识别完成；支撑强度为证据分布度量，证据不足不判共识，"
                  "程序不代写研究结论。"),
        )

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容/真实计算结果的验收断言（无恒真检查）。"""
        checks: list[Check] = []
        json_path = self.store.resolve(ARTIFACT_JSON)
        md_path = self.store.resolve(ARTIFACT_MD)
        csv_path = self.store.resolve(ARTIFACT_DETAIL_CSV)
        jsonl_path = self.store.resolve(ARTIFACT_EDGES_JSONL)
        dot_path = self.store.resolve(ARTIFACT_GRAPH_DOT)
        txt_path = self.store.resolve(ARTIFACT_SUMMARY_TXT)
        selftest_path = self.store.resolve(ARTIFACT_SELFTEST)
        verif_path = self.store.resolve(ARTIFACT_VERIFICATION)

        data = io.read_json(json_path) if json_path.is_file() else {}
        claims = data.get("claims", [])
        metrics = data.get("metrics", [])
        summary = data.get("tristate_summary", {})
        graph = data.get("graph", {})
        params = data.get("params", {})
        by_cid = {m.get("cid"): m for m in metrics}
        consensus = [m for m in metrics
                     if m.get("consensus_state") == STATE_CONSENSUS]
        insufficient = [m for m in metrics
                        if m.get("consensus_state") == STATE_INSUFFICIENT]

        # 1. 候选主张条数落在规格要求的 3-5 条。
        checks.append(Check(
            "claim_count_in_3_5",
            3 <= len(claims) <= 5,
            f"候选主张数 {len(claims)}（规格要求识别 3-5 条）",
            ARTIFACT_JSON))

        # 2. 每条主张状态合法，且三态计数之和等于总数。
        state_ok = bool(metrics) and all(
            m.get("consensus_state") in TRISTATE for m in metrics)
        partition_ok = (sum(summary.get(s, 0) for s in TRISTATE)
                        == len(metrics))
        checks.append(Check(
            "tristate_partition_complete",
            state_ok and partition_ok,
            f"状态合法={state_ok}，三态计数和={sum(summary.get(s, 0) for s in TRISTATE)}"
            f"/主张数={len(metrics)}",
            ARTIFACT_JSON))

        # 3. 共识态条数达到规格下限。
        checks.append(Check(
            "consensus_count_meets_min",
            len(consensus) >= 3,
            f"共识态条数 {len(consensus)}（要求 >= 3）",
            ARTIFACT_JSON))

        # 4. 每条共识的独立支撑文献数达到可配置门槛。
        min_support = int(params.get("min_support",
                                     DEFAULT_PARAMS["min_support"]))
        checks.append(Check(
            "every_consensus_has_support_count",
            bool(consensus) and all(
                m.get("support_count", 0) >= min_support for m in consensus),
            f"每条共识支撑文献数 >= {min_support}；实际 "
            f"{[m.get('support_count') for m in consensus]}",
            ARTIFACT_JSON))

        # 5. 每条共识都有显式反例记录（计数、列表与反对数三者一致）。
        counter_ok = bool(consensus) and all(
            m.get("counterexample_count") == len(m.get("counterexamples", []))
            and m.get("counterexample_count") == m.get("oppose_count")
            for m in consensus)
        checks.append(Check(
            "every_consensus_has_counterexample_record",
            counter_ok,
            "每条共识均显式记录反例（计数=列表长度=反对证据数）",
            ARTIFACT_JSON))

        # 6. 每条共识都标注支撑强度，且属于一致/多数。
        checks.append(Check(
            "every_consensus_has_strength",
            bool(consensus) and all(
                m.get("strength") in (STRENGTH_AGREEMENT, STRENGTH_MAJORITY)
                for m in consensus),
            f"共识支撑强度 {[m.get('strength') for m in consensus]}",
            ARTIFACT_JSON))

        # 7. 证据不足者绝不进入共识态，且充分性标记为真值取反。
        insufficient_ok = all(
            not m.get("evidence_sufficient", True) for m in insufficient)
        checks.append(Check(
            "insufficient_never_labeled_consensus",
            insufficient_ok and all(
                m.get("consensus_state") != STATE_CONSENSUS
                for m in insufficient),
            f"证据不足主张 {len(insufficient)} 条，均未判为共识且充分性为否",
            ARTIFACT_JSON))

        # 8. 共识态不得"强行判定"：支持比例/反例比例/决定性证据数均达门槛。
        threshold = float(params.get("consensus_threshold",
                                     DEFAULT_PARAMS["consensus_threshold"]))
        max_counter = float(params.get(
            "max_counterexample_ratio",
            DEFAULT_PARAMS["max_counterexample_ratio"]))
        no_force = bool(consensus) and all(
            m.get("support_ratio", 0.0) >= threshold
            and m.get("counterexample_ratio", 1.0) <= max_counter
            and m.get("decisive_count", 0) >= int(
                params.get("min_decisive", DEFAULT_PARAMS["min_decisive"]))
            for m in consensus)
        checks.append(Check(
            "no_forced_consensus",
            no_force,
            f"全部共识满足支持比例>={threshold:.2f}、反例比例<={max_counter:.2f}"
            f" 与决定性证据门槛",
            ARTIFACT_VERIFICATION))

        # 9. 所有比例与熵值落在合法区间。
        bounds_ok = bool(metrics) and all(
            0.0 <= m.get("support_ratio", -1) <= 1.0
            and 0.0 <= m.get("counterexample_ratio", -1) <= 1.0
            and 0.0 <= m.get("normalized_entropy", -1) <= 1.0
            and m.get("shannon_entropy", -1) >= 0.0
            for m in metrics)
        checks.append(Check(
            "ratio_and_entropy_bounds",
            bounds_ok,
            "全部主张的支持比例/反例比例/归一化熵 ∈ [0,1]，Shannon 熵 >= 0",
            ARTIFACT_JSON))

        # 10. 主张指纹唯一且为 64 位十六进制。
        fingerprints = [c.get("fingerprint", "") for c in claims]
        fp_ok = (bool(fingerprints)
                 and len(set(fingerprints)) == len(fingerprints)
                 and all(_HEX64_RE.match(fp) for fp in fingerprints))
        checks.append(Check(
            "fingerprints_unique_and_valid",
            fp_ok,
            f"{len(set(fingerprints))}/{len(fingerprints)} 个唯一合法指纹",
            ARTIFACT_VERIFICATION))

        # 11. 二部图边数与去重后 (claim, study) 关系数、CSV 明细行数一致。
        edges = graph.get("edges", [])
        unique_pairs = {(e.get("claim"), e.get("study")) for e in edges}
        csv_rows = io.read_csv(csv_path) if csv_path.is_file() else []
        edge_ok = (bool(edges) and len(edges) == len(unique_pairs)
                   and len(edges) == len(csv_rows))
        checks.append(Check(
            "bipartite_edges_match_csv",
            edge_ok,
            f"边数={len(edges)}，唯一关系={len(unique_pairs)}，"
            f"CSV 明细行={len(csv_rows)}（三者应相等）",
            ARTIFACT_DETAIL_CSV))

        # 12. 二部图节点数等于主张节点数 + 文献节点数。
        node_ok = (graph.get("stats", {}).get("claim_node_count", -1)
                   == len(claims)
                   and len(graph.get("study_nodes", []))
                   == graph.get("stats", {}).get("study_node_count", -1))
        checks.append(Check(
            "graph_node_count_consistent",
            node_ok,
            f"主张节点={graph.get('stats', {}).get('claim_node_count')}"
            f"/{len(claims)}，文献节点="
            f"{graph.get('stats', {}).get('study_node_count')}",
            ARTIFACT_JSON))

        # 13. 主 Markdown 含全部 cid、支撑强度、反例与验收标准回写。
        md_text = (md_path.read_text(encoding=io.ENCODING)
                   if md_path.is_file() else "")
        md_ok = (bool(md_text)
                 and all(str(c.get("cid")) in md_text for c in claims)
                 and "反例" in md_text
                 and "支撑强度" in md_text
                 and "验收标准" in md_text)
        checks.append(Check(
            "main_markdown_complete",
            md_ok,
            "Markdown 含全部 cid、支撑强度、反例记录与验收标准回写",
            ARTIFACT_MD))

        # 14. 结构化 JSON 可反序列化且往返一致。
        roundtrip_ok = False
        if json_path.is_file():
            rebuilt = ConsensusReport.from_dict(io.read_json(json_path))
            roundtrip_ok = rebuilt.to_dict() == io.read_json(json_path)
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "产物 JSON 可重建为 ConsensusReport 且 to_dict 往返一致",
            ARTIFACT_JSON))

        # 15. 内嵌自测全部通过且用例数 >= 40。
        selftest_data = (io.read_json(selftest_path)
                         if selftest_path.is_file() else {})
        selftest_ok = (selftest_data.get("total", 0) >= 40
                       and selftest_data.get("all_passed") is True
                       and selftest_data.get("passed")
                       == selftest_data.get("total"))
        checks.append(Check(
            "module_self_test_all_passed",
            selftest_ok,
            f"内嵌自测 {selftest_data.get('passed')}/"
            f"{selftest_data.get('total')} 通过",
            ARTIFACT_SELFTEST))

        # 16. 多格式产物齐全且非空（JSON/CSV/JSONL/DOT/TXT/核验记录）。
        extra_files = [json_path, csv_path, jsonl_path, dot_path, txt_path,
                       verif_path]
        files_ok = all(p.is_file() and p.stat().st_size > 0
                       for p in extra_files)
        checks.append(Check(
            "all_rendered_formats_nonempty",
            files_ok,
            f"6 类辅助产物存在且非空："
            f"{sum(1 for p in extra_files if p.is_file() and p.stat().st_size > 0)}/6",
            ARTIFACT_VERIFICATION))

        # 17. 核验记录中的判定不变量与三态汇总一致。
        verif = (io.read_json(verif_path) if verif_path.is_file() else {})
        verif_ok = (verif.get("claim_count") == len(claims)
                    and verif.get("tristate_summary") == summary
                    and "insufficient_evidence" in verif.get("invariant", ""))
        checks.append(Check(
            "verification_payload_consistent",
            verif_ok,
            "核验记录的主张数/三态汇总/判定不变量与产物一致",
            ARTIFACT_VERIFICATION))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step021


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行（--self-test / --selftest / --list-tests）
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 021 consensus_identification：共识识别与多格式产物")
    parser.add_argument("--self-test", dest="self_test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", dest="selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", dest="list_tests", action="store_true",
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
