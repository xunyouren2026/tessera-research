# -*- coding: utf-8 -*-
"""步骤 076/100 · discussion_chapter（写讨论：发现、与文献关系、机制、假设对应）。

规格唯一来源：项目根 steps_data.py 的 num=76 记录，本模块不另写一套规格。
    职责  : 写讨论：发现、与文献关系、机制、假设对应
    输入  : 069-075（本步另要求研究者录入 076_input.json）
    输出  : 讨论章节稿
    产物  : outputs/076_discussion.md
    验收  : 每个发现回指假设；与文献共识/矛盾的关系显式；机制推测标注为推测

本模块把「讨论章节撰写」转成可校验的论证结构计算，真实完成的工作：

    1. 回指校验：把结构化发现清单中的每条发现，逐条解析回它声称回指的假设
       编号，并核对假设清单里确实存在该编号、发现所引证据确实在证据清单里
       存在。任一条发现缺回指、指向未知假设或引用未知证据，均记为阻断项，
       整步判定不合格，不生成任何"看起来写完"的章节稿。
    2. 文献关系显式化：每条发现必须且只能有一条文献关系记录，关系类型限定
       为「一致 / 矛盾 / 无直接文献」三分类；标为一致或矛盾时必须给出引文键，
       标为无直接文献时不得携带引文键。缺关系、重复关系、关系指向未知发现
       都是阻断项；关系未分类的发现会被逐条写进缺口清单。
    3. 机制推测标注审计：机制性解释必须显式标记为推测，且文本中必须出现
       推测语气词（可能 / 推测 / 尚不能排除 / 有待 / 或可 / 也许 / 潜在 /
       假设 / 若），不得出现断言词（证明 / 表明 / 证实 / 必然 / 无疑 / 显然）。
       未标记、无推测语气、含断言词三种情况都是阻断项；机制缺少依据或缺少
       可检验预测则记为提醒项。
    4. 假设层面的判定：按发现的判定方向与证据强度做加权（强 3 / 中 2 / 弱 1），
       用配置阈值把每个假设的聚合结果分成「支持 / 不支持 / 证据方向不一致 /
       证据不足 / 无发现回指」五类，并保留每条判定所依据的发现编号；程序只
       做结构化聚合，不替研究者下研究结论。
    5. 论证图与覆盖度：把假设、证据、发现、文献关系、机制建成带标签的有向图，
       用并查集算连通分量与孤立节点，用广度优先算从假设出发可达的发现数，
       据此得出回指完整率、关系分类完整率、机制覆盖数、区间覆盖数与证据
       使用率；这些数字全部由输入重算，不写死在代码里。
    6. 三份真实核验：发现记录串成 SHA-256 哈希链并独立重算比对；用同一份
       输入重跑一遍完整分析，逐字段比对条数、判定与链头；另做四个「故意破坏」
       探针（删回指 / 取消推测标记 / 删文献关系 / 给推测文本加断言词），
       证明检测器确实会触发，而不是永远返回"合格"。
    7. 多格式渲染：主产物讨论章节稿（Markdown，分节：主要发现 / 与文献关系 /
       机制推测 / 对假设的回答，另含回指映射表与缺口清单）+ 论证结构 JSON +
       回指映射 CSV + 推测标注审计 JSONL + 自测记录 + 核验记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者写出任何研究发现、文献判断或机制解释；所有陈述性内容都
      来自输入记录，程序只做分类、加权、拓扑与标注审计；
    * 不把推测说成已证实的机制，不把"格式合规"说成"论证成立"；
    * 不在代码正文里写死任何研究发现、数值、文献题名或方向性措辞；
    * 不把合成自检材料当作科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把缺失的上游步骤（069-075）当作失败：可用则登记，不可用如实记因；
    * 不把编号不小于本步的步骤当作上游读取；
    * 缺输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 076_discussion_chapter/s076_discussion_chapter.py --self-test
    python 076_discussion_chapter/s076_discussion_chapter.py --selftest
    python -m research_agent run 076 --selftest
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（076_discussion_chapter/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的枚举（方法学阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 76
SLUG = "discussion_chapter"

INPUT_NAME = "076_input"

ARTIFACT_MAIN = "076_discussion.md"
ARTIFACT_ARGUMENT = "076_argument_structure.json"
ARTIFACT_BACKREF = "076_backref_map.csv"
ARTIFACT_SPECULATION = "076_speculation_audit.jsonl"
ARTIFACT_SELFTEST = "076_self_test.json"
ARTIFACT_VERIFICATION = "076_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 发现对假设的判定方向（枚举，不代表任何研究结论）。
DIRECTIONS = ("supports", "contradicts", "mixed", "inconclusive")
DIRECTION_LABELS = {
    "supports": "支持",
    "contradicts": "不支持",
    "mixed": "方向不一致",
    "inconclusive": "不确定",
}

# 证据强度（方法学分级），权重用于假设层面的聚合。
STRENGTHS = ("strong", "moderate", "weak")
STRENGTH_WEIGHTS = {"strong": 3, "moderate": 2, "weak": 1}
STRENGTH_LABELS = {"strong": "强", "moderate": "中", "weak": "弱"}

# 发现与文献的关系三分类：必须显式，不允许留空。
RELATION_KINDS = ("consistent", "conflicting", "no_direct_literature")
RELATION_LABELS = {
    "consistent": "与文献一致",
    "conflicting": "与文献矛盾",
    "no_direct_literature": "无直接文献",
}
RELATION_WITH_CITATION = frozenset({"consistent", "conflicting"})

# 观测方向与假设预期方向（用于一致性提醒，不阻断）。
OBSERVED_DIRECTIONS = ("increase", "decrease", "no_change", "unknown")
OBSERVED_LABELS = {
    "increase": "升高",
    "decrease": "降低",
    "no_change": "无变化",
    "unknown": "未知",
}
EXPECTED_DIRECTIONS = ("increase", "decrease", "difference", "no_difference",
                       "undirected")
EXPECTED_LABELS = {
    "increase": "预期升高",
    "decrease": "预期降低",
    "difference": "预期存在差异",
    "no_difference": "预期无差异",
    "undirected": "未指定方向",
}

# 假设层面的聚合判定（程序做结构化加权，不赋予研究含义）。
VERDICT_SUPPORTED = "supported"
VERDICT_NOT_SUPPORTED = "not_supported"
VERDICT_MIXED = "mixed_evidence"
VERDICT_INCONCLUSIVE = "inconclusive"
VERDICT_NOT_ADDRESSED = "not_addressed"
VERDICT_VALUES = (
    VERDICT_SUPPORTED,
    VERDICT_NOT_SUPPORTED,
    VERDICT_MIXED,
    VERDICT_INCONCLUSIVE,
    VERDICT_NOT_ADDRESSED,
)
VERDICT_LABELS = {
    VERDICT_SUPPORTED: "支持",
    VERDICT_NOT_SUPPORTED: "不支持",
    VERDICT_MIXED: "证据方向不一致",
    VERDICT_INCONCLUSIVE: "证据不足",
    VERDICT_NOT_ADDRESSED: "无发现回指",
}

# 机制推测的词表：推测语气词必须出现，断言词不得出现。
HEDGE_MARKERS = ("可能", "推测", "尚不能排除", "有待", "或可", "也许",
                 "潜在", "假设", "若")
ASSERTIVE_MARKERS = ("证明", "表明", "证实", "必然", "无疑", "显然")
SPECULATION_PREFIX = "【推测】"

# 违规严重级别：blocking 使整步不合格，warning 只登记不阻断。
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
SEVERITY_RANK = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# 违规代码（机器可读；渲染与验收都按代码核对）。
CODE_NO_FINDINGS = "NO_FINDINGS"
CODE_BACKREF_MISSING = "BACKREF_MISSING"
CODE_HYPOTHESIS_UNKNOWN = "HYPOTHESIS_UNKNOWN"
CODE_EVIDENCE_UNKNOWN = "EVIDENCE_UNKNOWN"
CODE_EVIDENCE_MISSING = "EVIDENCE_MISSING"
CODE_DIRECTION_INVALID = "DIRECTION_INVALID"
CODE_STRENGTH_INVALID = "STRENGTH_INVALID"
CODE_CI_INCOMPLETE = "CI_INCOMPLETE"
CODE_CI_INCONSISTENT = "CI_INCONSISTENT"
CODE_RELATION_MISSING = "RELATION_MISSING"
CODE_RELATION_DUPLICATE = "RELATION_DUPLICATE"
CODE_RELATION_UNKNOWN_FINDING = "RELATION_UNKNOWN_FINDING"
CODE_RELATION_KIND_INVALID = "RELATION_KIND_INVALID"
CODE_RELATION_CITATION_MISSING = "RELATION_CITATION_MISSING"
CODE_RELATION_CITATION_UNEXPECTED = "RELATION_CITATION_UNEXPECTED"
CODE_MECHANISM_UNKNOWN_FINDING = "MECHANISM_UNKNOWN_FINDING"
CODE_MECHANISM_TEXT_EMPTY = "MECHANISM_TEXT_EMPTY"
CODE_SPECULATION_UNLABELED = "SPECULATION_UNLABELED"
CODE_SPECULATION_UNHEDGED = "SPECULATION_UNHEDGED"
CODE_SPECULATION_ASSERTIVE = "SPECULATION_ASSERTIVE"
CODE_SPECULATION_BASIS_MISSING = "SPECULATION_BASIS_MISSING"
CODE_SPECULATION_PREDICTION_MISSING = "SPECULATION_PREDICTION_MISSING"
CODE_DUPLICATE_MECHANISM = "DUPLICATE_MECHANISM"
CODE_HYPOTHESIS_UNANSWERED = "HYPOTHESIS_UNANSWERED"
CODE_FINDING_WITHOUT_MECHANISM = "FINDING_WITHOUT_MECHANISM"
CODE_EVIDENCE_UNUSED = "EVIDENCE_UNUSED"
CODE_EXPECTED_DIRECTION_MISMATCH = "EXPECTED_DIRECTION_MISMATCH"
CODE_COVERAGE_BELOW_TARGET = "COVERAGE_BELOW_TARGET"

DEFAULT_CONFIG: dict[str, Any] = {
    "min_support_weight": 3,
    "min_contradict_weight": 1,
    "min_argument_coverage": 1.0,
    "duplicate_mechanism_jaccard": 0.90,
}

# 报告固定章节（顺序即编号）。
DOC_SECTIONS = (
    "论证结构与口径",
    "主要发现",
    "与文献关系",
    "机制推测",
    "对假设的回答",
    "回指映射表",
    "未回答假设与论证缺口",
    "复核与数据血缘",
)

REQUIRED_DISCUSSION_SECTIONS = ("主要发现", "与文献关系", "机制推测",
                                "对假设的回答")

BACKREF_FIELDS = (
    "finding_id", "hypothesis_id", "evidence_ids", "direction", "strength",
    "observed_direction", "quantity", "estimate", "ci_low", "ci_high",
    "relation_id", "relation", "citation_keys", "mechanism_ids",
    "speculation_labeled",
)

SPECULATION_FIELDS = (
    "mechanism_id", "finding_id", "is_speculative", "label_prefix_present",
    "hedge_markers_found", "hedge_marker_count", "assertive_markers_found",
    "status", "record_hash",
)

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
NUMERIC_TOKEN_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
WORKSPACE_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")

# 可选上游步骤：本步规格输入为 069-075，全部按可选读取。
DEFAULT_UPSTREAM_TARGETS = (69, 70, 71, 72, 73, 74, 75)


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class DiscussionInputError(ValueError):
    """076_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class HypothesisReferenceError(ValueError):
    """发现回指假设的引用关系非法（缺失 / 未知 / 重复）。"""


class LiteratureRelationError(ValueError):
    """文献关系条目非法（缺分类 / 重复 / 引文键与分类不匹配）。"""


class SpeculationLabelError(ValueError):
    """机制推测标注非法（未标记 / 无推测语气 / 含断言词）。"""


class ArgumentStructureError(RuntimeError):
    """论证结构存在阻断级缺陷，整步判定不合格（携带全部违规记录）。"""

    def __init__(self, message: str,
                 violations: Sequence["Violation"] | None = None) -> None:
        super().__init__(message)
        self.violations: list[Violation] = list(violations or [])

    def codes(self) -> list[str]:
        return sorted({v.code for v in self.violations
                       if v.severity == SEVERITY_BLOCKING})


class ArgumentGraphError(RuntimeError):
    """论证图内部不一致（节点/边无法闭合），属于程序错误。"""


class RecomputeMismatchError(RuntimeError):
    """独立第二遍重算与首次结果不一致，属于程序错误。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


def _as_optional_float(raw: Any) -> float | None:
    """把 JSON 可表示的值转为有限浮点或 None（统一走 parse_number 口径）。"""
    return parse_number(raw)


def _as_optional_int(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def _as_str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        return [text] if text else []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


@dataclass
class Hypothesis:
    """一条研究假设（编号 + 陈述 + 预期方向），只由输入提供。"""

    hypothesis_id: str
    statement: str = ""
    expected_direction: str = "undirected"
    source_step: int | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "statement": self.statement,
            "expected_direction": self.expected_direction,
            "source_step": self.source_step,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            hypothesis_id=str(payload.get("hypothesis_id", "")).strip(),
            statement=str(payload.get("statement") or ""),
            expected_direction=str(payload.get("expected_direction")
                                   or "undirected"),
            source_step=_as_optional_int(payload.get("source_step")),
            note=str(payload.get("note") or ""),
        )


@dataclass
class Evidence:
    """一条证据记录：指向某上游步骤产物中的具体位置。"""

    evidence_id: str
    source_step: int | None = None
    locator: str = ""
    kind: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_step": self.source_step,
            "locator": self.locator,
            "kind": self.kind,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Evidence":
        return cls(
            evidence_id=str(payload.get("evidence_id", "")).strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            locator=str(payload.get("locator") or ""),
            kind=str(payload.get("kind") or ""),
            description=str(payload.get("description") or ""),
        )


@dataclass
class Finding:
    """一条结构化发现：必须回指假设、引用证据、给出判定方向与强度。"""

    finding_id: str
    hypothesis_id: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    direction: str = ""
    strength: str = ""
    observed_direction: str = "unknown"
    quantity: str = ""
    estimate: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    source_step: int | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "hypothesis_id": self.hypothesis_id,
            "evidence_ids": list(self.evidence_ids),
            "direction": self.direction,
            "strength": self.strength,
            "observed_direction": self.observed_direction,
            "quantity": self.quantity,
            "estimate": self.estimate,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "source_step": self.source_step,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Finding":
        return cls(
            finding_id=str(payload.get("finding_id", "")).strip(),
            hypothesis_id=str(payload.get("hypothesis_id") or "").strip(),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            direction=str(payload.get("direction") or "").strip(),
            strength=str(payload.get("strength") or "").strip(),
            observed_direction=str(payload.get("observed_direction")
                                   or "unknown").strip(),
            quantity=str(payload.get("quantity") or ""),
            estimate=_as_optional_float(payload.get("estimate")),
            ci_low=_as_optional_float(payload.get("ci_low")),
            ci_high=_as_optional_float(payload.get("ci_high")),
            source_step=_as_optional_int(payload.get("source_step")),
            note=str(payload.get("note") or ""),
        )

    @property
    def has_ci(self) -> bool:
        return (self.estimate is not None and self.ci_low is not None
                and self.ci_high is not None)

    @property
    def ci_partial(self) -> bool:
        provided = [self.estimate is not None, self.ci_low is not None,
                    self.ci_high is not None]
        return any(provided) and not all(provided)

    def weight(self) -> int:
        return int(STRENGTH_WEIGHTS.get(self.strength, 0))


@dataclass
class LiteratureRelation:
    """一条发现与文献的关系记录：三分类之一，引文键按分类核对。"""

    relation_id: str
    finding_id: str = ""
    relation: str = ""
    citation_keys: list[str] = field(default_factory=list)
    statement: str = ""
    scope_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "finding_id": self.finding_id,
            "relation": self.relation,
            "citation_keys": list(self.citation_keys),
            "statement": self.statement,
            "scope_note": self.scope_note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LiteratureRelation":
        return cls(
            relation_id=str(payload.get("relation_id", "")).strip(),
            finding_id=str(payload.get("finding_id") or "").strip(),
            relation=str(payload.get("relation") or "").strip(),
            citation_keys=_as_str_list(payload.get("citation_keys")),
            statement=str(payload.get("statement") or ""),
            scope_note=str(payload.get("scope_note") or ""),
        )


@dataclass
class Mechanism:
    """一条机制性解释：必须标记为推测，并带推测依据与可检验预测。"""

    mechanism_id: str
    finding_id: str = ""
    mechanism_text: str = ""
    is_speculative: bool = False
    basis: str = ""
    testable_prediction: str = ""
    alternative_explanations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mechanism_id": self.mechanism_id,
            "finding_id": self.finding_id,
            "mechanism_text": self.mechanism_text,
            "is_speculative": bool(self.is_speculative),
            "basis": self.basis,
            "testable_prediction": self.testable_prediction,
            "alternative_explanations": list(self.alternative_explanations),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Mechanism":
        return cls(
            mechanism_id=str(payload.get("mechanism_id", "")).strip(),
            finding_id=str(payload.get("finding_id") or "").strip(),
            mechanism_text=str(payload.get("mechanism_text") or ""),
            is_speculative=bool(payload.get("is_speculative", False)),
            basis=str(payload.get("basis") or ""),
            testable_prediction=str(payload.get("testable_prediction") or ""),
            alternative_explanations=_as_str_list(
                payload.get("alternative_explanations")),
        )


@dataclass
class HypothesisVerdict:
    """一个假设的聚合判定（加权结果 + 依据的发现编号）。"""

    hypothesis_id: str
    verdict: str
    support_weight: int = 0
    contradict_weight: int = 0
    mixed_weight: int = 0
    reasoning: str = ""
    supporting_finding_ids: list[str] = field(default_factory=list)
    opposing_finding_ids: list[str] = field(default_factory=list)
    mixed_finding_ids: list[str] = field(default_factory=list)
    inconclusive_finding_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "verdict": self.verdict,
            "verdict_label": VERDICT_LABELS.get(self.verdict, self.verdict),
            "support_weight": int(self.support_weight),
            "contradict_weight": int(self.contradict_weight),
            "mixed_weight": int(self.mixed_weight),
            "reasoning": self.reasoning,
            "supporting_finding_ids": list(self.supporting_finding_ids),
            "opposing_finding_ids": list(self.opposing_finding_ids),
            "mixed_finding_ids": list(self.mixed_finding_ids),
            "inconclusive_finding_ids": list(self.inconclusive_finding_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HypothesisVerdict":
        return cls(
            hypothesis_id=str(payload.get("hypothesis_id", "")),
            verdict=str(payload.get("verdict", "")),
            support_weight=int(payload.get("support_weight", 0) or 0),
            contradict_weight=int(payload.get("contradict_weight", 0) or 0),
            mixed_weight=int(payload.get("mixed_weight", 0) or 0),
            reasoning=str(payload.get("reasoning", "")),
            supporting_finding_ids=_as_str_list(
                payload.get("supporting_finding_ids")),
            opposing_finding_ids=_as_str_list(
                payload.get("opposing_finding_ids")),
            mixed_finding_ids=_as_str_list(payload.get("mixed_finding_ids")),
            inconclusive_finding_ids=_as_str_list(
                payload.get("inconclusive_finding_ids")),
        )


@dataclass
class ArgumentGraph:
    """论证图的节点、边与连通性统计（由输入真实构建）。"""

    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)
    component_count: int = 0
    component_sizes: list[int] = field(default_factory=list)
    largest_component: int = 0
    isolated_node_ids: list[str] = field(default_factory=list)
    reachable_finding_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [dict(n) for n in self.nodes],
            "edges": [dict(e) for e in self.edges],
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "component_count": int(self.component_count),
            "component_sizes": list(self.component_sizes),
            "largest_component": int(self.largest_component),
            "isolated_node_ids": list(self.isolated_node_ids),
            "reachable_finding_count": int(self.reachable_finding_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ArgumentGraph":
        raw_nodes = payload.get("nodes", [])
        raw_edges = payload.get("edges", [])
        return cls(
            nodes=[dict(n) for n in raw_nodes if isinstance(n, Mapping)],
            edges=[dict(e) for e in raw_edges if isinstance(e, Mapping)],
            component_count=int(payload.get("component_count", 0) or 0),
            component_sizes=[int(x) for x in
                             payload.get("component_sizes", [])],
            largest_component=int(payload.get("largest_component", 0) or 0),
            isolated_node_ids=_as_str_list(payload.get("isolated_node_ids")),
            reachable_finding_count=int(
                payload.get("reachable_finding_count", 0) or 0),
        )


@dataclass
class Coverage:
    """论证完整性统计：全部由输入重算，不写死。"""

    finding_count: int = 0
    backref_complete: int = 0
    relation_complete: int = 0
    mechanism_covered: int = 0
    ci_complete: int = 0
    argument_complete: int = 0
    coverage_ratio: float = 0.0
    evidence_total: int = 0
    evidence_used: int = 0
    evidence_utilization: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_count": int(self.finding_count),
            "backref_complete": int(self.backref_complete),
            "relation_complete": int(self.relation_complete),
            "mechanism_covered": int(self.mechanism_covered),
            "ci_complete": int(self.ci_complete),
            "argument_complete": int(self.argument_complete),
            "coverage_ratio": float(self.coverage_ratio),
            "evidence_total": int(self.evidence_total),
            "evidence_used": int(self.evidence_used),
            "evidence_utilization": float(self.evidence_utilization),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Coverage":
        return cls(
            finding_count=int(payload.get("finding_count", 0) or 0),
            backref_complete=int(payload.get("backref_complete", 0) or 0),
            relation_complete=int(payload.get("relation_complete", 0) or 0),
            mechanism_covered=int(payload.get("mechanism_covered", 0) or 0),
            ci_complete=int(payload.get("ci_complete", 0) or 0),
            argument_complete=int(payload.get("argument_complete", 0) or 0),
            coverage_ratio=float(payload.get("coverage_ratio", 0.0) or 0.0),
            evidence_total=int(payload.get("evidence_total", 0) or 0),
            evidence_used=int(payload.get("evidence_used", 0) or 0),
            evidence_utilization=float(
                payload.get("evidence_utilization", 0.0) or 0.0),
        )


@dataclass
class Violation:
    """一条结构缺陷记录：blocking 使整步不合格，warning 只登记。"""

    code: str
    severity: str
    subject_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject_id": self.subject_id,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Violation":
        return cls(
            code=str(payload.get("code", "")),
            severity=str(payload.get("severity", SEVERITY_WARNING)),
            subject_id=str(payload.get("subject_id", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class ArgumentBundle:
    """一次论证结构计算的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any]
    hypotheses: list[Hypothesis] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    relations: list[LiteratureRelation] = field(default_factory=list)
    mechanisms: list[Mechanism] = field(default_factory=list)
    verdicts: list[HypothesisVerdict] = field(default_factory=list)
    graph: ArgumentGraph = field(default_factory=ArgumentGraph)
    coverage: Coverage = field(default_factory=Coverage)
    violations: list[Violation] = field(default_factory=list)
    chain_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "evidence": [e.to_dict() for e in self.evidence],
            "findings": [f.to_dict() for f in self.findings],
            "relations": [r.to_dict() for r in self.relations],
            "mechanisms": [m.to_dict() for m in self.mechanisms],
            "verdicts": [v.to_dict() for v in self.verdicts],
            "graph": self.graph.to_dict(),
            "coverage": self.coverage.to_dict(),
            "violations": [v.to_dict() for v in self.violations],
            "chain_check": dict(self.chain_check),
            "recompute_check": dict(self.recompute_check),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ArgumentBundle":
        return cls(
            config=dict(payload.get("config", {})),
            hypotheses=[Hypothesis.from_dict(x)
                        for x in payload.get("hypotheses", [])
                        if isinstance(x, Mapping)],
            evidence=[Evidence.from_dict(x)
                      for x in payload.get("evidence", [])
                      if isinstance(x, Mapping)],
            findings=[Finding.from_dict(x)
                      for x in payload.get("findings", [])
                      if isinstance(x, Mapping)],
            relations=[LiteratureRelation.from_dict(x)
                       for x in payload.get("relations", [])
                       if isinstance(x, Mapping)],
            mechanisms=[Mechanism.from_dict(x)
                        for x in payload.get("mechanisms", [])
                        if isinstance(x, Mapping)],
            verdicts=[HypothesisVerdict.from_dict(x)
                      for x in payload.get("verdicts", [])
                      if isinstance(x, Mapping)],
            graph=ArgumentGraph.from_dict(payload.get("graph", {})),
            coverage=Coverage.from_dict(payload.get("coverage", {})),
            violations=[Violation.from_dict(x)
                        for x in payload.get("violations", [])
                        if isinstance(x, Mapping)],
            chain_check=dict(payload.get("chain_check", {})),
            recompute_check=dict(payload.get("recompute_check", {})),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
        )

    def blocking(self) -> list[Violation]:
        return [v for v in self.violations
                if v.severity == SEVERITY_BLOCKING]

    def warnings(self) -> list[Violation]:
        return [v for v in self.violations
                if v.severity == SEVERITY_WARNING]


# ---------------------------------------------------------------------------
# 3. 文本、序列化与小型图内核（全部本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_text(text: Any) -> str:
    """空白折叠 + NFKC 归一；只做书写层面的清理，不改动语义。"""
    if text is None:
        return ""
    folded = unicodedata.normalize("NFKC", str(text))
    return " ".join(folded.split())


def normalize_token(text: Any) -> str:
    """编号规范化：去空白与常见分隔符后小写，用于编号比较。"""
    folded = normalize_text(text).lower()
    return WORKSPACE_RE.sub("", folded)


def canonical_json(obj: Any) -> str:
    """固定键序、固定分隔符的确定性 JSON（用于哈希，不用于展示）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(str(x) for x in value)
    if isinstance(value, _Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可规范化序列化的类型: {type(value).__name__}")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def is_sha256_hex(text: str) -> bool:
    return bool(SHA256_HEX_PATTERN.match(str(text)))


def levenshtein(left: str, right: str) -> int:
    """标准 Levenshtein 编辑距离；双缓冲 DP，空间 O(min(len))。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(b) > len(a):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        current = [i]
        for j, char_b in enumerate(b, 1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (0 if char_a == char_b else 1)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def token_set(text: Any) -> set[str]:
    """切成拉丁词与单字中文的记号集合，用于重复度计算。"""
    return {token.lower() for token in TOKEN_RE.findall(str(text or ""))}


def jaccard(left: Any, right: Any) -> float:
    """两段文本的记号 Jaccard 相似度；两侧皆空时返回 0.0。"""
    a = token_set(left)
    b = token_set(right)
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def parse_number(raw: Any) -> float | None:
    """解析有限数值；带百分号的书写按比例折算，非数值返回 None。"""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return value if math.isfinite(value) else None
    text = normalize_text(raw)
    if NUMERIC_TOKEN_RE.match(text):
        value = float(text)
        return value if math.isfinite(value) else None
    if text.endswith("%"):
        stem = text[:-1].strip()
        if NUMERIC_TOKEN_RE.match(stem):
            value = float(stem) / 100.0
            return value if math.isfinite(value) else None
    return None


def ci_is_ordered(finding: Finding) -> bool | None:
    """区间是否低 <= 估计 <= 高；缺值时返回 None，不臆造。"""
    if not finding.has_ci:
        return None
    assert finding.estimate is not None
    assert finding.ci_low is not None
    assert finding.ci_high is not None
    return finding.ci_low <= finding.estimate <= finding.ci_high


def ci_includes_zero(finding: Finding) -> bool | None:
    """区间是否跨零；缺区间时返回 None。"""
    if finding.ci_low is None or finding.ci_high is None:
        return None
    return finding.ci_low <= 0.0 <= finding.ci_high


def hedge_markers_in(text: Any) -> list[str]:
    """返回文本中出现的推测语气词（去重、保持词表顺序）。"""
    body = normalize_text(text)
    return [marker for marker in HEDGE_MARKERS if marker in body]


def assertive_markers_in(text: Any) -> list[str]:
    """返回文本中出现的断言词（去重、保持词表顺序）。"""
    body = normalize_text(text)
    return [marker for marker in ASSERTIVE_MARKERS if marker in body]


def has_speculation_prefix(text: Any) -> bool:
    return normalize_text(text).startswith(SPECULATION_PREFIX)


def strip_speculation_prefix(text: Any) -> str:
    """去掉段首推测前缀后的正文；前缀本身不算推测语气。"""
    body = normalize_text(text)
    while body.startswith(SPECULATION_PREFIX):
        body = body[len(SPECULATION_PREFIX):].strip()
    return body


def ensure_speculation_prefix(text: Any) -> str:
    """保证渲染出的机制段落只带一个推测前缀（重复前缀只保留一个）。"""
    return f"{SPECULATION_PREFIX}{strip_speculation_prefix(text)}"


def count_speculation_paragraphs(text: Any) -> int:
    """统计以推测前缀开头的段落行数（只认段首，不认正文中的提及）。"""
    return sum(1 for line in str(text or "").splitlines()
               if line.strip().startswith(SPECULATION_PREFIX))


def nearest_identifier(target: str, candidates: Iterable[str]) -> str:
    """在候选编号中找编辑距离最小者（用于提示疑似编号笔误）。"""
    best = ""
    best_distance: int | None = None
    for candidate in candidates:
        distance = levenshtein(normalize_token(target),
                               normalize_token(candidate))
        if best_distance is None or distance < best_distance:
            best, best_distance = candidate, distance
    return best if best_distance is not None and best_distance <= 2 else ""


def round_floats(obj: Any, *, digits: int = 12) -> Any:
    """递归四舍五入浮点，消除跨语言序列化造成的哈希抖动。"""
    if isinstance(obj, float):
        return round(obj, digits) if math.isfinite(obj) else None
    if isinstance(obj, Mapping):
        return {str(k): round_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [round_floats(v, digits=digits) for v in obj]
    return obj


class DisjointSet:
    """并查集：路径压缩 + 按秩合并，用于论证图连通分量统计。"""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}
        self._rank: dict[str, int] = {}

    def add(self, item: str) -> None:
        if item not in self._parent:
            self._parent[item] = item
            self._rank[item] = 0

    def find(self, item: str) -> str:
        if item not in self._parent:
            self.add(item)
            return item
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            nxt = self._parent[item]
            self._parent[item] = root
            item = nxt
        return root

    def union(self, left: str, right: str) -> bool:
        root_a = self.find(left)
        root_b = self.find(right)
        if root_a == root_b:
            return False
        rank_a = self._rank.get(root_a, 0)
        rank_b = self._rank.get(root_b, 0)
        if rank_a < rank_b:
            root_a, root_b = root_b, root_a
        self._parent[root_b] = root_a
        if rank_a == rank_b:
            self._rank[root_a] = rank_a + 1
        return True

    def component_count(self) -> int:
        return len({self.find(item) for item in self._parent})

    def component_sizes(self) -> list[int]:
        buckets: dict[str, int] = {}
        for item in self._parent:
            root = self.find(item)
            buckets[root] = buckets.get(root, 0) + 1
        return sorted(buckets.values(), reverse=True)

    def groups(self) -> list[list[str]]:
        buckets: dict[str, list[str]] = {}
        for item in self._parent:
            buckets.setdefault(self.find(item), []).append(item)
        return [sorted(items) for _, items in sorted(buckets.items())]


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in DEFAULT_CONFIG:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    config["min_support_weight"] = int(config["min_support_weight"])
    config["min_contradict_weight"] = int(config["min_contradict_weight"])
    config["min_argument_coverage"] = float(config["min_argument_coverage"])
    config["duplicate_mechanism_jaccard"] = float(
        config["duplicate_mechanism_jaccard"])
    if config["min_support_weight"] < 1:
        raise DiscussionInputError("min_support_weight 至少为 1")
    if config["min_contradict_weight"] < 1:
        raise DiscussionInputError("min_contradict_weight 至少为 1")
    if not (0.0 <= config["min_argument_coverage"] <= 1.0):
        raise DiscussionInputError("min_argument_coverage 必须位于 [0,1]")
    if not (0.0 < config["duplicate_mechanism_jaccard"] <= 1.0):
        raise DiscussionInputError("duplicate_mechanism_jaccard 必须位于 (0,1]")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    overrides = {
        "min_support_weight": ctx.config_value(
            "discussion_min_support_weight", None),
        "min_contradict_weight": ctx.config_value(
            "discussion_min_contradict_weight", None),
        "min_argument_coverage": ctx.config_value(
            "discussion_min_argument_coverage", None),
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
    config["min_support_weight"] = int(config["min_support_weight"])
    config["min_contradict_weight"] = int(config["min_contradict_weight"])
    config["min_argument_coverage"] = float(config["min_argument_coverage"])
    if config["min_support_weight"] < 1:
        raise DiscussionInputError("min_support_weight 至少为 1")
    if config["min_contradict_weight"] < 1:
        raise DiscussionInputError("min_contradict_weight 至少为 1")
    if not (0.0 <= config["min_argument_coverage"] <= 1.0):
        raise DiscussionInputError("min_argument_coverage 必须位于 [0,1]")
    return config


# ---------------------------------------------------------------------------
# 4. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Mapping[str, Any]]:
    raw = payload.get(key)
    if raw is None:
        raise DiscussionInputError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise DiscussionInputError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DiscussionInputError(f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise DiscussionInputError(f"{where} 编号非法：{value!r}")


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_token(getattr(item, attr))
        if not key:
            raise DiscussionInputError(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise DiscussionInputError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}")
        seen[key] = index


def parse_hypotheses(payload: Mapping[str, Any]) -> list[Hypothesis]:
    rows = _require_list(payload, "hypotheses", where="076_input")
    hypotheses = [Hypothesis.from_dict(row) for row in rows]
    for index, item in enumerate(hypotheses):
        _check_identifier(item.hypothesis_id,
                          where=f"假设第 {index + 1} 条")
        if item.expected_direction not in EXPECTED_DIRECTIONS:
            raise DiscussionInputError(
                f"假设 {item.hypothesis_id} 的预期方向非法："
                f"{item.expected_direction!r}")
    _check_unique(hypotheses, "hypothesis_id", where="假设清单")
    return hypotheses


def parse_evidence(payload: Mapping[str, Any]) -> list[Evidence]:
    rows = _require_list(payload, "evidence", where="076_input")
    evidence = [Evidence.from_dict(row) for row in rows]
    for index, item in enumerate(evidence):
        _check_identifier(item.evidence_id, where=f"证据第 {index + 1} 条")
    _check_unique(evidence, "evidence_id", where="证据清单")
    return evidence


def parse_findings(payload: Mapping[str, Any]) -> list[Finding]:
    rows = _require_list(payload, "findings", where="076_input")
    findings = [Finding.from_dict(row) for row in rows]
    for index, item in enumerate(findings):
        _check_identifier(item.finding_id, where=f"发现第 {index + 1} 条")
        if item.observed_direction not in OBSERVED_DIRECTIONS:
            raise DiscussionInputError(
                f"发现 {item.finding_id} 的观测方向非法："
                f"{item.observed_direction!r}")
    _check_unique(findings, "finding_id", where="发现清单")
    return findings


def parse_relations(payload: Mapping[str, Any]) -> list[LiteratureRelation]:
    rows = _require_list(payload, "literature_relations", where="076_input")
    relations = [LiteratureRelation.from_dict(row) for row in rows]
    for index, item in enumerate(relations):
        _check_identifier(item.relation_id, where=f"文献关系第 {index + 1} 条")
    _check_unique(relations, "relation_id", where="文献关系清单")
    return relations


def parse_mechanisms(payload: Mapping[str, Any]) -> list[Mechanism]:
    rows = _require_list(payload, "mechanisms", where="076_input")
    mechanisms = [Mechanism.from_dict(row) for row in rows]
    for index, item in enumerate(mechanisms):
        _check_identifier(item.mechanism_id, where=f"机制第 {index + 1} 条")
    _check_unique(mechanisms, "mechanism_id", where="机制清单")
    return mechanisms


def index_by(items: Iterable[Any], attr: str) -> dict[str, Any]:
    """按规范化编号建索引；调用前应已保证编号唯一。"""
    out: dict[str, Any] = {}
    for item in items:
        out[normalize_token(getattr(item, attr))] = item
    return out


# ---------------------------------------------------------------------------
# 5. 违规检查内核：回指 / 文献关系 / 推测标注 / 数值一致性 / 覆盖缺口
# ---------------------------------------------------------------------------


def check_backreferences(hypotheses: Sequence[Hypothesis],
                         evidence: Sequence[Evidence],
                         findings: Sequence[Finding]) -> list[Violation]:
    """逐条发现核对：是否回指假设、假设是否存在、证据是否存在。"""
    violations: list[Violation] = []
    if not findings:
        violations.append(Violation(
            code=CODE_NO_FINDINGS, severity=SEVERITY_BLOCKING,
            subject_id="findings",
            detail="发现清单为空，讨论章节无任何可回指假设的发现"))
        return violations
    hyp_index = index_by(hypotheses, "hypothesis_id")
    ev_index = index_by(evidence, "evidence_id")
    for finding in findings:
        if not normalize_token(finding.hypothesis_id):
            violations.append(Violation(
                code=CODE_BACKREF_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=f"发现 {finding.finding_id} 未给出回指的假设编号"))
        elif normalize_token(finding.hypothesis_id) not in hyp_index:
            violations.append(Violation(
                code=CODE_HYPOTHESIS_UNKNOWN, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 回指未知假设 "
                        f"{finding.hypothesis_id!r}")))
        if not finding.evidence_ids:
            violations.append(Violation(
                code=CODE_EVIDENCE_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=f"发现 {finding.finding_id} 未引用任何证据"))
        for evidence_id in finding.evidence_ids:
            if normalize_token(evidence_id) not in ev_index:
                violations.append(Violation(
                    code=CODE_EVIDENCE_UNKNOWN, severity=SEVERITY_BLOCKING,
                    subject_id=finding.finding_id,
                    detail=(f"发现 {finding.finding_id} 引用未知证据 "
                            f"{evidence_id!r}")))
        if finding.direction not in DIRECTIONS:
            violations.append(Violation(
                code=CODE_DIRECTION_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 的判定方向非法："
                        f"{finding.direction!r}")))
        if finding.strength not in STRENGTHS:
            violations.append(Violation(
                code=CODE_STRENGTH_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 的证据强度非法："
                        f"{finding.strength!r}")))
    return violations


def check_numeric_consistency(findings: Sequence[Finding]) -> list[Violation]:
    """核对区间三件套：要么全给且有序，要么全不给；半套即阻断。"""
    violations: list[Violation] = []
    for finding in findings:
        if finding.ci_partial:
            violations.append(Violation(
                code=CODE_CI_INCOMPLETE, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 的估计值与区间只给出部分，"
                        "无法复核")))
            continue
        ordered = ci_is_ordered(finding)
        if ordered is False:
            violations.append(Violation(
                code=CODE_CI_INCONSISTENT, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 的区间未包住估计值："
                        f"[{finding.ci_low}, {finding.ci_high}] 不含 "
                        f"{finding.estimate}")))
        expected = finding.observed_direction
        if finding.has_ci and expected in ("increase", "decrease"):
            assert finding.estimate is not None
            actual = ("increase" if finding.estimate > 0 else
                      "decrease" if finding.estimate < 0 else "no_change")
            if actual != expected:
                violations.append(Violation(
                    code=CODE_CI_INCONSISTENT, severity=SEVERITY_BLOCKING,
                    subject_id=finding.finding_id,
                    detail=(f"发现 {finding.finding_id} 的观测方向 "
                            f"{expected!r} 与估计值符号不一致")))
    return violations


def check_literature_relations(findings: Sequence[Finding],
                               relations: Sequence[LiteratureRelation]) \
        -> list[Violation]:
    """核对三分类显式性与引文键：缺分类阻断，引文键与分类不匹配也阻断。"""
    violations: list[Violation] = []
    finding_index = index_by(findings, "finding_id")
    per_finding: dict[str, list[LiteratureRelation]] = {}
    for relation in relations:
        key = normalize_token(relation.finding_id)
        if key not in finding_index:
            hint = nearest_identifier(relation.finding_id,
                                      [f.finding_id for f in findings])
            violations.append(Violation(
                code=CODE_RELATION_UNKNOWN_FINDING, severity=SEVERITY_BLOCKING,
                subject_id=relation.relation_id,
                detail=(f"文献关系 {relation.relation_id} 指向未知发现 "
                        f"{relation.finding_id!r}"
                        + (f"（疑似 {hint} 的编号笔误）" if hint else ""))))
            continue
        per_finding.setdefault(key, []).append(relation)
        if relation.relation not in RELATION_KINDS:
            violations.append(Violation(
                code=CODE_RELATION_KIND_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=relation.relation_id,
                detail=(f"文献关系 {relation.relation_id} 的分类非法："
                        f"{relation.relation!r}")))
            continue
        if relation.relation in RELATION_WITH_CITATION \
                and not relation.citation_keys:
            violations.append(Violation(
                code=CODE_RELATION_CITATION_MISSING,
                severity=SEVERITY_BLOCKING,
                subject_id=relation.relation_id,
                detail=(f"文献关系 {relation.relation_id} 标为 "
                        f"{relation.relation}，但未给出任何引文键")))
        if relation.relation == "no_direct_literature" \
                and relation.citation_keys:
            violations.append(Violation(
                code=CODE_RELATION_CITATION_UNEXPECTED,
                severity=SEVERITY_WARNING,
                subject_id=relation.relation_id,
                detail=(f"文献关系 {relation.relation_id} 标为无直接文献，"
                        "却携带引文键，需人工复核")))
    for finding in findings:
        bucket = per_finding.get(normalize_token(finding.finding_id), [])
        if not bucket:
            violations.append(Violation(
                code=CODE_RELATION_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 未与文献关系建立任何"
                        "显式分类")))
        elif len(bucket) > 1:
            violations.append(Violation(
                code=CODE_RELATION_DUPLICATE, severity=SEVERITY_BLOCKING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 对应 "
                        f"{len(bucket)} 条文献关系，分类不唯一")))
    return violations


def check_speculation(mechanisms: Sequence[Mechanism],
                      findings: Sequence[Finding],
                      config: Mapping[str, Any]) -> list[Violation]:
    """核对机制推测标注：标记、语气词、断言词、依据、预测与重复度。"""
    violations: list[Violation] = []
    finding_index = index_by(findings, "finding_id")
    seen: list[Mechanism] = []
    threshold = float(config.get("duplicate_mechanism_jaccard", 0.90))
    for mechanism in mechanisms:
        if normalize_token(mechanism.finding_id) not in finding_index:
            hint = nearest_identifier(mechanism.finding_id,
                                      [f.finding_id for f in findings])
            violations.append(Violation(
                code=CODE_MECHANISM_UNKNOWN_FINDING,
                severity=SEVERITY_BLOCKING,
                subject_id=mechanism.mechanism_id,
                detail=(f"机制 {mechanism.mechanism_id} 指向未知发现 "
                        f"{mechanism.finding_id!r}"
                        + (f"（疑似 {hint} 的编号笔误）" if hint else ""))))
        text = normalize_text(mechanism.mechanism_text)
        if not text:
            violations.append(Violation(
                code=CODE_MECHANISM_TEXT_EMPTY, severity=SEVERITY_BLOCKING,
                subject_id=mechanism.mechanism_id,
                detail=f"机制 {mechanism.mechanism_id} 的正文为空"))
            continue
        if not mechanism.is_speculative or not has_speculation_prefix(text):
            violations.append(Violation(
                code=CODE_SPECULATION_UNLABELED, severity=SEVERITY_BLOCKING,
                subject_id=mechanism.mechanism_id,
                detail=(f"机制 {mechanism.mechanism_id} 未同时满足"
                        f"is_speculative=true 与 {SPECULATION_PREFIX} 前缀")))
        hedges = hedge_markers_in(strip_speculation_prefix(text))
        if not hedges:
            violations.append(Violation(
                code=CODE_SPECULATION_UNHEDGED, severity=SEVERITY_BLOCKING,
                subject_id=mechanism.mechanism_id,
                detail=(f"机制 {mechanism.mechanism_id} 的文本不含任何推测"
                        "语气词，读起来像确定因果")))
        assertives = assertive_markers_in(strip_speculation_prefix(text))
        if assertives:
            violations.append(Violation(
                code=CODE_SPECULATION_ASSERTIVE, severity=SEVERITY_BLOCKING,
                subject_id=mechanism.mechanism_id,
                detail=(f"机制 {mechanism.mechanism_id} 含断言词 "
                        f"{assertives}，与推测标注冲突")))
        if not normalize_text(mechanism.basis):
            violations.append(Violation(
                code=CODE_SPECULATION_BASIS_MISSING,
                severity=SEVERITY_WARNING,
                subject_id=mechanism.mechanism_id,
                detail=f"机制 {mechanism.mechanism_id} 未写明推测依据"))
        if not normalize_text(mechanism.testable_prediction):
            violations.append(Violation(
                code=CODE_SPECULATION_PREDICTION_MISSING,
                severity=SEVERITY_WARNING,
                subject_id=mechanism.mechanism_id,
                detail=f"机制 {mechanism.mechanism_id} 未给出可检验预测"))
        for prior in seen:
            similarity = jaccard(prior.mechanism_text, mechanism.mechanism_text)
            if similarity >= threshold:
                violations.append(Violation(
                    code=CODE_DUPLICATE_MECHANISM,
                    severity=SEVERITY_WARNING,
                    subject_id=mechanism.mechanism_id,
                    detail=(f"机制 {mechanism.mechanism_id} 与 "
                            f"{prior.mechanism_id} 的文本相似度 "
                            f"{similarity:.3f}，疑似重复")))
        seen.append(mechanism)
    return violations


def check_coverage_gaps(hypotheses: Sequence[Hypothesis],
                        evidence: Sequence[Evidence],
                        findings: Sequence[Finding],
                        mechanisms: Sequence[Mechanism],
                        coverage: Coverage,
                        config: Mapping[str, Any]) -> list[Violation]:
    """登记未回答假设、无机制发现、未使用证据、方向不一致与覆盖不足。"""
    violations: list[Violation] = []
    answered = {normalize_token(f.hypothesis_id) for f in findings}
    for hypothesis in hypotheses:
        if normalize_token(hypothesis.hypothesis_id) not in answered:
            violations.append(Violation(
                code=CODE_HYPOTHESIS_UNANSWERED,
                severity=SEVERITY_WARNING,
                subject_id=hypothesis.hypothesis_id,
                detail=(f"假设 {hypothesis.hypothesis_id} 没有任何发现回指，"
                        "讨论中按未回答登记")))
    with_mechanism = {normalize_token(m.finding_id) for m in mechanisms}
    for finding in findings:
        if normalize_token(finding.finding_id) not in with_mechanism:
            violations.append(Violation(
                code=CODE_FINDING_WITHOUT_MECHANISM,
                severity=SEVERITY_WARNING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 没有机制性解释，"
                        "讨论只能停在描述层面")))
    used = {normalize_token(eid) for f in findings for eid in f.evidence_ids}
    for item in evidence:
        if normalize_token(item.evidence_id) not in used:
            violations.append(Violation(
                code=CODE_EVIDENCE_UNUSED,
                severity=SEVERITY_WARNING,
                subject_id=item.evidence_id,
                detail=f"证据 {item.evidence_id} 未被任何发现引用"))
    for finding in findings:
        expected = finding.observed_direction
        if expected not in ("increase", "decrease"):
            continue
        hypothesis = next((h for h in hypotheses
                           if normalize_token(h.hypothesis_id)
                           == normalize_token(finding.hypothesis_id)), None)
        if hypothesis is None:
            continue
        if hypothesis.expected_direction not in ("increase", "decrease"):
            continue
        if hypothesis.expected_direction != expected:
            violations.append(Violation(
                code=CODE_EXPECTED_DIRECTION_MISMATCH,
                severity=SEVERITY_WARNING,
                subject_id=finding.finding_id,
                detail=(f"发现 {finding.finding_id} 的观测方向 {expected} "
                        f"与假设 {hypothesis.hypothesis_id} 的预期方向 "
                        f"{hypothesis.expected_direction} 不一致")))
    target = float(config.get("min_argument_coverage", 1.0))
    if coverage.coverage_ratio < target:
        violations.append(Violation(
            code=CODE_COVERAGE_BELOW_TARGET, severity=SEVERITY_WARNING,
            subject_id="coverage",
            detail=(f"论证完整率 {coverage.coverage_ratio:.3f} 低于目标 "
                    f"{target:.3f}")))
    return violations


def sort_violations(violations: Sequence[Violation]) -> list[Violation]:
    return sorted(violations,
                  key=lambda v: (SEVERITY_RANK.get(v.severity, 9),
                                 v.code, v.subject_id, v.detail))


# ---------------------------------------------------------------------------
# 6. 聚合判定、覆盖度与论证图（真实计算，无外部依赖）
# ---------------------------------------------------------------------------


def hypothesis_verdict_for(hypothesis: Hypothesis,
                           findings: Sequence[Finding],
                           config: Mapping[str, Any]) -> HypothesisVerdict:
    """按方向与强度权重聚合一个假设；规则固定、阈值可配置。"""
    subset = [f for f in findings
              if normalize_token(f.hypothesis_id)
              == normalize_token(hypothesis.hypothesis_id)]
    supporting = [f for f in subset if f.direction == "supports"]
    opposing = [f for f in subset if f.direction == "contradicts"]
    mixed = [f for f in subset if f.direction == "mixed"]
    unsettled = [f for f in subset if f.direction == "inconclusive"]
    support_weight = sum(f.weight() for f in supporting)
    contradict_weight = sum(f.weight() for f in opposing)
    mixed_weight = sum(f.weight() for f in mixed)
    min_support = int(config.get("min_support_weight", 3))
    min_contradict = int(config.get("min_contradict_weight", 1))

    if not subset:
        verdict = VERDICT_NOT_ADDRESSED
    elif (support_weight >= min_support and contradict_weight == 0
          and mixed_weight == 0):
        verdict = VERDICT_SUPPORTED
    elif (contradict_weight >= min_contradict and support_weight == 0
          and mixed_weight == 0):
        verdict = VERDICT_NOT_SUPPORTED
    elif support_weight > 0 and contradict_weight > 0:
        verdict = VERDICT_MIXED
    elif mixed_weight > 0:
        verdict = VERDICT_MIXED
    else:
        verdict = VERDICT_INCONCLUSIVE

    reasoning = (
        f"支持权重 {support_weight}、反向权重 {contradict_weight}、"
        f"方向不一致权重 {mixed_weight}、不确定发现 {len(unsettled)} 条；"
        f"阈值 min_support_weight={min_support}、"
        f"min_contradict_weight={min_contradict}")
    return HypothesisVerdict(
        hypothesis_id=hypothesis.hypothesis_id,
        verdict=verdict,
        support_weight=support_weight,
        contradict_weight=contradict_weight,
        mixed_weight=mixed_weight,
        reasoning=reasoning,
        supporting_finding_ids=[f.finding_id for f in supporting],
        opposing_finding_ids=[f.finding_id for f in opposing],
        mixed_finding_ids=[f.finding_id for f in mixed],
        inconclusive_finding_ids=[f.finding_id for f in unsettled],
    )


def compute_coverage(findings: Sequence[Finding],
                     evidence: Sequence[Evidence],
                     relations: Sequence[LiteratureRelation],
                     mechanisms: Sequence[Mechanism]) -> Coverage:
    """回指完整率、关系分类完整率、机制覆盖、区间覆盖与证据使用率。"""
    relation_count: dict[str, int] = {}
    for relation in relations:
        key = normalize_token(relation.finding_id)
        relation_count[key] = relation_count.get(key, 0) + 1
    mechanism_ids = {normalize_token(m.finding_id) for m in mechanisms}
    backref_complete = sum(1 for f in findings
                           if normalize_token(f.hypothesis_id))
    relation_complete = sum(
        1 for f in findings
        if relation_count.get(normalize_token(f.finding_id), 0) == 1)
    mechanism_covered = sum(
        1 for f in findings
        if normalize_token(f.finding_id) in mechanism_ids)
    ci_complete = sum(1 for f in findings if f.has_ci)
    argument_complete = sum(
        1 for f in findings
        if normalize_token(f.hypothesis_id)
        and relation_count.get(normalize_token(f.finding_id), 0) == 1)
    total = len(findings)
    used = {normalize_token(eid) for f in findings for eid in f.evidence_ids}
    evidence_used = sum(1 for e in evidence
                        if normalize_token(e.evidence_id) in used)
    return Coverage(
        finding_count=total,
        backref_complete=backref_complete,
        relation_complete=relation_complete,
        mechanism_covered=mechanism_covered,
        ci_complete=ci_complete,
        argument_complete=argument_complete,
        coverage_ratio=(argument_complete / total) if total else 0.0,
        evidence_total=len(evidence),
        evidence_used=evidence_used,
        evidence_utilization=(evidence_used / len(evidence))
        if evidence else 0.0,
    )


def _node(node_type: str, node_id: str, label: str = "") -> dict[str, Any]:
    return {
        "node_id": f"{node_type}:{node_id}",
        "node_type": node_type,
        "label": label or node_id,
    }


def _edge(source: str, target: str, edge_type: str) -> dict[str, str]:
    return {"source": source, "target": target, "edge_type": edge_type}


def build_argument_graph(hypotheses: Sequence[Hypothesis],
                         evidence: Sequence[Evidence],
                         findings: Sequence[Finding],
                         relations: Sequence[LiteratureRelation],
                         mechanisms: Sequence[Mechanism]) -> ArgumentGraph:
    """把五类记录建成带标签的论证图，并用并查集/广度优先算连通性。"""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    for item in hypotheses:
        nodes.append(_node("hypothesis", item.hypothesis_id,
                           item.statement[:40]))
    for item in evidence:
        nodes.append(_node("evidence", item.evidence_id, item.kind))
    for item in findings:
        nodes.append(_node("finding", item.finding_id, item.quantity))
    for item in relations:
        nodes.append(_node("relation", item.relation_id, item.relation))
    for item in mechanisms:
        nodes.append(_node("mechanism", item.mechanism_id,
                           item.mechanism_text[:40]))

    node_ids = {n["node_id"] for n in nodes}
    for item in findings:
        source = f"finding:{item.finding_id}"
        target = f"hypothesis:{item.hypothesis_id}"
        if target in node_ids:
            edges.append(_edge(source, target, "finding_backref_hypothesis"))
        for evidence_id in item.evidence_ids:
            ev_target = f"evidence:{evidence_id}"
            if ev_target in node_ids:
                edges.append(_edge(source, ev_target, "finding_cites_evidence"))
    for item in relations:
        source = f"relation:{item.relation_id}"
        target = f"finding:{item.finding_id}"
        if target in node_ids:
            edges.append(_edge(source, target, "relation_attached_to_finding"))
    for item in mechanisms:
        source = f"mechanism:{item.mechanism_id}"
        target = f"finding:{item.finding_id}"
        if target in node_ids:
            edges.append(_edge(source, target, "mechanism_explains_finding"))

    dsu = DisjointSet()
    for node_id in sorted(node_ids):
        dsu.add(node_id)
    for edge in edges:
        dsu.union(edge["source"], edge["target"])
    sizes = dsu.component_sizes()
    member_count: dict[str, int] = {}
    for node_id in sorted(node_ids):
        root = dsu.find(node_id)
        member_count[root] = member_count.get(root, 0) + 1
    isolated = [node_id for node_id in sorted(node_ids)
                if member_count[dsu.find(node_id)] == 1]

    reachable = _reachable_findings(node_ids, edges)
    return ArgumentGraph(
        nodes=sorted(nodes, key=lambda n: n["node_id"]),
        edges=sorted(edges, key=lambda e: (e["source"], e["target"],
                                           e["edge_type"])),
        component_count=dsu.component_count(),
        component_sizes=sizes,
        largest_component=sizes[0] if sizes else 0,
        isolated_node_ids=isolated,
        reachable_finding_count=reachable,
    )


def _reachable_findings(node_ids: Sequence[str],
                        edges: Sequence[Mapping[str, str]]) -> int:
    """从全部假设节点出发做广度优先，统计可达的发现节点数。"""
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    for edge in edges:
        adjacency.setdefault(edge["source"], set()).add(edge["target"])
        adjacency.setdefault(edge["target"], set()).add(edge["source"])
    queue = [n for n in node_ids if n.startswith("hypothesis:")]
    visited = set(queue)
    while queue:
        current = queue.pop()
        for neighbour in sorted(adjacency.get(current, ())):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(neighbour)
    return sum(1 for node_id in visited if node_id.startswith("finding:"))


def finding_chain_hash(prev_hash: str, finding: Finding) -> str:
    payload = round_floats({"prev_hash": prev_hash,
                            "finding": finding.to_dict()})
    return sha256_obj(payload)


def build_finding_chain(findings: Sequence[Finding], genesis: str) \
        -> tuple[list[dict[str, str]], str]:
    """按发现编号排序串哈希链，返回逐条记录与链尾。"""
    records: list[dict[str, str]] = []
    prev = genesis
    for finding in sorted(findings, key=lambda f: f.finding_id):
        digest = finding_chain_hash(prev, finding)
        records.append({"finding_id": finding.finding_id,
                        "prev_hash": prev, "record_hash": digest})
        prev = digest
    return records, prev


def verify_finding_chain(findings: Sequence[Finding], genesis: str,
                         records: Sequence[Mapping[str, Any]] | None = None) \
        -> dict[str, Any]:
    """从发现记录重算整条链，与产物中的 prev/record 哈希逐条核对。"""
    mismatches: list[str] = []
    ordered = sorted(findings, key=lambda f: f.finding_id)
    stored = {str(r.get("finding_id", "")): r for r in (records or [])}
    if records is not None and len(stored) != len(ordered):
        mismatches.append(
            f"链记录 {len(stored)} 条与发现 {len(ordered)} 条不一致")
    expected_prev = genesis
    for finding in ordered:
        expected = finding_chain_hash(expected_prev, finding)
        record = stored.get(finding.finding_id)
        if record is not None:
            if str(record.get("prev_hash", "")) != expected_prev:
                mismatches.append(f"{finding.finding_id} 前驱哈希不连续")
            if str(record.get("record_hash", "")) != expected:
                mismatches.append(f"{finding.finding_id} 记录哈希不可复算")
        expected_prev = expected
    return {
        "ok": not mismatches and bool(findings),
        "length": len(ordered),
        "genesis": genesis,
        "head": expected_prev,
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# 7. 完整分析：解析 → 违规 → 聚合 → 图 → 覆盖 → 链 → 独立重算
# ---------------------------------------------------------------------------


def analyze_argument(payload: Mapping[str, Any], *,
                     config: Mapping[str, Any] | None = None,
                     raise_on_blocking: bool = True,
                     with_recompute: bool = True) -> ArgumentBundle:
    """纯函数：同一输入两次调用产出完全一致，不含文件 IO 与网络。

    ``with_recompute=False`` 供独立重算内部调用，避免重算再触发重算。
    """
    if not isinstance(payload, Mapping):
        raise DiscussionInputError("076_input 顶层必须是对象")
    cfg = dict(config) if config is not None else build_config(
        payload.get("thresholds", {}))
    hypotheses = parse_hypotheses(payload)
    evidence = parse_evidence(payload)
    findings = parse_findings(payload)
    relations = parse_relations(payload)
    mechanisms = parse_mechanisms(payload)

    coverage = compute_coverage(findings, evidence, relations, mechanisms)
    violations: list[Violation] = []
    violations.extend(check_backreferences(hypotheses, evidence, findings))
    violations.extend(check_numeric_consistency(findings))
    violations.extend(check_literature_relations(findings, relations))
    violations.extend(check_speculation(mechanisms, findings, cfg))
    violations.extend(check_coverage_gaps(hypotheses, evidence, findings,
                                          mechanisms, coverage, cfg))
    violations = sort_violations(violations)

    blocking = [v for v in violations if v.severity == SEVERITY_BLOCKING]
    if blocking and raise_on_blocking:
        codes = sorted({v.code for v in blocking})
        raise ArgumentStructureError(
            "论证结构存在阻断级缺陷：" + ", ".join(codes)
            + f"（共 {len(blocking)} 条）", blocking)

    verdicts = [hypothesis_verdict_for(h, findings, cfg)
                for h in hypotheses]
    graph = build_argument_graph(hypotheses, evidence, findings,
                                 relations, mechanisms)
    genesis_payload = round_floats({
        "step": STEP_NUM,
        "hypotheses": [h.to_dict() for h in hypotheses],
        "evidence": [e.to_dict() for e in evidence],
        "findings": [f.to_dict() for f in findings],
        "relations": [r.to_dict() for r in relations],
        "mechanisms": [m.to_dict() for m in mechanisms],
        "config": cfg,
    })
    genesis = sha256_obj(genesis_payload)
    chain_records, chain_head = build_finding_chain(findings, genesis)
    chain_check = {
        "ok": True,
        "length": len(chain_records),
        "genesis": genesis,
        "head": chain_head,
        "records": chain_records,
    }

    bundle = ArgumentBundle(
        config=cfg,
        hypotheses=hypotheses,
        evidence=evidence,
        findings=findings,
        relations=relations,
        mechanisms=mechanisms,
        verdicts=verdicts,
        graph=graph,
        coverage=coverage,
        violations=violations,
        chain_check=chain_check,
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )
    bundle.recompute_check = (recompute_bundle(payload, cfg, bundle)
                              if with_recompute
                              else {"ok": True, "skipped": True,
                                    "checked_findings": len(findings),
                                    "checked_verdicts": len(verdicts),
                                    "mismatches": []})
    return bundle


def recompute_bundle(payload: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: ArgumentBundle) -> dict[str, Any]:
    """独立第二遍：重跑完整分析，逐项比对条数、判定、覆盖与链头。"""
    fresh = analyze_argument(payload, config=config,
                             raise_on_blocking=False,
                             with_recompute=False)
    mismatches: list[str] = []
    if len(fresh.findings) != len(reference.findings):
        mismatches.append("发现条数不一致")
    if len(fresh.evidence) != len(reference.evidence):
        mismatches.append("证据条数不一致")
    if len(fresh.verdicts) != len(reference.verdicts):
        mismatches.append("假设判定条数不一致")
    left = [(v.hypothesis_id, v.verdict) for v in reference.verdicts]
    right = [(v.hypothesis_id, v.verdict) for v in fresh.verdicts]
    if left != right:
        mismatches.append("假设判定与重算不一致")
    if round_floats(reference.coverage.to_dict()) \
            != round_floats(fresh.coverage.to_dict()):
        mismatches.append("覆盖度与重算不一致")
    if reference.graph.component_count != fresh.graph.component_count:
        mismatches.append("论证图连通分量与重算不一致")
    if reference.chain_check.get("head") != fresh.chain_check.get("head"):
        mismatches.append("发现链链头与重算不一致")
    if [v.to_dict() for v in reference.violations] \
            != [v.to_dict() for v in fresh.violations]:
        mismatches.append("违规清单与重算不一致")
    return {
        "ok": not mismatches,
        "checked_findings": len(fresh.findings),
        "checked_verdicts": len(fresh.verdicts),
        "mismatches": mismatches,
        "recomputed_head": fresh.chain_check.get("head", ""),
    }


def run_detector_probes(payload: Mapping[str, Any],
                        config: Mapping[str, Any]) -> dict[str, Any]:
    """四个故意破坏的副本，证明四类阻断检测器确实会触发。"""
    probes: list[dict[str, Any]] = []

    def add(name: str, expected_code: str,
            mutate: Callable[[dict[str, Any]], None]) -> None:
        candidate = copy.deepcopy(dict(payload))
        try:
            mutate(candidate)
        except (KeyError, IndexError, TypeError) as exc:
            probes.append({"probe": name, "expected_code": expected_code,
                           "fired": False, "codes": [],
                           "error": f"{type(exc).__name__}: {exc}"})
            return
        probe_bundle = analyze_argument(candidate, config=config,
                                        raise_on_blocking=False)
        codes = sorted({v.code for v in probe_bundle.blocking()})
        probes.append({
            "probe": name,
            "expected_code": expected_code,
            "fired": expected_code in codes,
            "codes": codes,
            "blocking_count": len(probe_bundle.blocking()),
        })

    def drop_backref(candidate: dict[str, Any]) -> None:
        candidate["findings"][0].pop("hypothesis_id", None)

    def unlabel_mechanism(candidate: dict[str, Any]) -> None:
        candidate["mechanisms"][0]["is_speculative"] = False

    def drop_relation(candidate: dict[str, Any]) -> None:
        target = candidate["findings"][-1]["finding_id"]
        candidate["literature_relations"] = [
            r for r in candidate["literature_relations"]
            if r.get("finding_id") != target]

    def add_assertive(candidate: dict[str, Any]) -> None:
        candidate["mechanisms"][0]["mechanism_text"] = (
            str(candidate["mechanisms"][0].get("mechanism_text", ""))
            + "，" + ASSERTIVE_MARKERS[-1])

    add("missing_hypothesis_backref", CODE_BACKREF_MISSING, drop_backref)
    add("unlabeled_mechanism", CODE_SPECULATION_UNLABELED, unlabel_mechanism)
    add("unclassified_relation", CODE_RELATION_MISSING, drop_relation)
    add("assertive_speculation", CODE_SPECULATION_ASSERTIVE, add_assertive)
    return {
        "probe_count": len(probes),
        "fired_count": sum(1 for p in probes if p["fired"]),
        "all_fired": all(p["fired"] for p in probes),
        "probes": probes,
    }


# ---------------------------------------------------------------------------
# 8. 输入装载、可选上游与产物渲染
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 076_input.json；缺输入直接抛 EvidenceError 阻塞，不兜底造假。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise DiscussionInputError("076_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise DiscussionInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise DiscussionInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return dict(payload), config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """读取上游产物的形态信息（标题/键数/字节数），不复制其结论。"""
    path = _Path(view.path)
    summary: dict[str, Any] = {"kind": "file", "files": 1, "shape": ""}
    if path.is_dir():
        files = sorted(p for p in path.glob("*") if p.is_file())
        summary["kind"] = "directory"
        summary["files"] = len(files)
        summary["shape"] = ",".join(p.name for p in files[:5])
        return summary
    suffix = path.suffix.lower()
    try:
        text = path.read_text(encoding=io.ENCODING)
    except (OSError, UnicodeDecodeError):
        summary["shape"] = "unreadable"
        return summary
    if suffix == ".json":
        try:
            data = json.loads(text)
            if isinstance(data, Mapping):
                summary["shape"] = f"json_object/{len(data)}_keys"
            elif isinstance(data, list):
                summary["shape"] = f"json_array/{len(data)}_items"
            else:
                summary["shape"] = "json_scalar"
        except json.JSONDecodeError:
            summary["shape"] = "json_invalid"
    elif suffix in (".md", ".txt"):
        first = next((line.strip() for line in text.splitlines()
                      if line.strip()), "")
        summary["shape"] = first[:80]
    elif suffix == ".csv":
        summary["shape"] = f"csv_lines/{len(text.splitlines())}"
    elif suffix == ".jsonl":
        summary["shape"] = f"jsonl_lines/{len(text.splitlines())}"
    return summary


def collect_upstream_refs(ctx: Any, payload: Mapping[str, Any]) \
        -> dict[str, Any]:
    """对可选上游 069-075 逐条登记可用性；缺失如实记因，不算失败。"""
    raw_targets = payload.get("upstream_cross_references",
                              list(DEFAULT_UPSTREAM_TARGETS))
    if not isinstance(raw_targets, list):
        raw_targets = list(DEFAULT_UPSTREAM_TARGETS)
    records: list[dict[str, Any]] = []
    for value in raw_targets:
        try:
            num = int(value)
        except (TypeError, ValueError):
            records.append({"step": str(value), "available": False,
                            "referenced": False,
                            "reason": "target_not_integer", "shape": "",
                            "sha256": ""})
            continue
        if num >= STEP_NUM or num < 1:
            records.append({"step": num, "available": False,
                            "referenced": False,
                            "reason": "future_or_self_step_cannot_be_upstream",
                            "shape": "", "sha256": ""})
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({"step": num, "available": False,
                            "referenced": False,
                            "reason": "upstream_artifact_missing",
                            "shape": "", "sha256": ""})
            continue
        origin = next((o for o in ctx.data_origins
                       if o.get("name") == f"upstream_{num:03d}"), None)
        info = summarize_upstream(view)
        records.append({
            "step": num, "available": True, "referenced": True,
            "reason": "upstream_artifact_present",
            "kind": info["kind"], "files": info["files"],
            "shape": info["shape"],
            "sha256": str(origin.get("sha256", "")) if origin else "",
        })
    available = sum(1 for r in records if r["available"])
    return {
        "targets": [r["step"] for r in records],
        "records": records,
        "available": available,
        "unavailable": len(records) - available,
        "note": ("上游缺失不作失败；未来步骤不可作为上游；"
                 "只登记产物形态与哈希，不复制上游结论"),
    }


def fmt_number(value: float | None, *, digits: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not math.isfinite(value):
        return "—"
    return f"{value:.{digits}g}"


def finding_relation(relations: Sequence[LiteratureRelation],
                     finding_id: str) -> LiteratureRelation | None:
    target = normalize_token(finding_id)
    matches = [r for r in relations if normalize_token(r.finding_id) == target]
    return matches[0] if len(matches) == 1 else None


def findings_for_hypothesis(findings: Sequence[Finding],
                            hypothesis_id: str) -> list[Finding]:
    target = normalize_token(hypothesis_id)
    return [f for f in findings if normalize_token(f.hypothesis_id) == target]


def mechanisms_for_finding(mechanisms: Sequence[Mechanism],
                           finding_id: str) -> list[Mechanism]:
    target = normalize_token(finding_id)
    return [m for m in mechanisms if normalize_token(m.finding_id) == target]


def render_overview_section(bundle: ArgumentBundle) -> list[str]:
    coverage = bundle.coverage
    lines = [
        io.markdown_table(
            ["统计项", "取值"],
            [["假设条数", len(bundle.hypotheses)],
             ["发现条数", coverage.finding_count],
             ["证据条数", coverage.evidence_total],
             ["文献关系条数", len(bundle.relations)],
             ["机制条数", len(bundle.mechanisms)],
             ["回指完整条数", coverage.backref_complete],
             ["关系分类完整条数", coverage.relation_complete],
             ["机制覆盖发现数", coverage.mechanism_covered],
             ["区间完整发现数", coverage.ci_complete],
             ["论证完整率", f"{coverage.coverage_ratio:.3f}"],
             ["证据使用率", f"{coverage.evidence_utilization:.3f}"],
             ["阻断级缺陷", len(bundle.blocking())],
             ["提醒级缺陷", len(bundle.warnings())]]),
        "",
        "口径说明：",
        "",
        "- 每条发现必须回指一个已登记的假设，并引用已登记的证据编号；"
        "任一条缺失即记为阻断级缺陷，整步判定不合格。",
        "- 每条发现必须且只能有一条文献关系，分类限定为三分类；"
        "标为一致或矛盾时必须给出引文键。",
        "- 机制性解释一律标注为推测，文本中必须有推测语气词，且不得出现断言词。",
        "- 假设层面的判定按发现方向与证据强度加权（强 3 / 中 2 / 弱 1），"
        "达到配置阈值才落到对应类别；程序只做聚合，不替研究者下判断。",
        "",
    ]
    return lines


def render_findings_section(bundle: ArgumentBundle) -> list[str]:
    lines: list[str] = []
    if not bundle.findings:
        return ["本次没有任何结构化发现，讨论无法展开。", ""]
    for index, finding in enumerate(bundle.findings, 1):
        hypothesis = next((h for h in bundle.hypotheses
                           if normalize_token(h.hypothesis_id)
                           == normalize_token(finding.hypothesis_id)), None)
        expected = hypothesis.expected_direction if hypothesis else "undirected"
        lines.append(f"### 2.{index} {finding.finding_id} · "
                     f"{finding.quantity or '未命名量'}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["回指假设", finding.hypothesis_id or "（缺失）"],
             ["假设预期方向", EXPECTED_LABELS.get(expected, expected)],
             ["观测方向", OBSERVED_LABELS.get(finding.observed_direction,
                                              finding.observed_direction)],
             ["判定方向", DIRECTION_LABELS.get(finding.direction,
                                               finding.direction)],
             ["证据强度", STRENGTH_LABELS.get(finding.strength,
                                              finding.strength)],
             ["引用证据", "、".join(finding.evidence_ids) or "（缺失）"],
             ["估计值", fmt_number(finding.estimate)],
             ["区间下界", fmt_number(finding.ci_low)],
             ["区间上界", fmt_number(finding.ci_high)],
             ["区间是否跨零",
              "—" if ci_includes_zero(finding) is None
              else ("是" if ci_includes_zero(finding) else "否")],
             ["来源步骤", finding.source_step if finding.source_step is not None
              else "—"]]))
        lines.append("")
        if finding.note:
            lines.append(f"记录备注：{finding.note}")
            lines.append("")
    return lines


def render_relations_section(bundle: ArgumentBundle) -> list[str]:
    lines = [
        "本节逐条给出每条发现与文献的关系；分类由输入显式给出，"
        "程序不做推断。三类关系分别对应一致、矛盾与无直接文献。",
        "",
    ]
    for index, finding in enumerate(bundle.findings, 1):
        relation = finding_relation(bundle.relations, finding.finding_id)
        if relation is None:
            lines.append(f"### 3.{index} {finding.finding_id} · 关系缺失")
            lines.append("")
            lines.append("该发现没有唯一的文献关系记录，已在缺口清单中登记。")
            lines.append("")
            continue
        label = RELATION_LABELS.get(relation.relation, relation.relation)
        citations = "、".join(relation.citation_keys) or "（无引文键）"
        lines.append(f"### 3.{index} {finding.finding_id} · {label}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["关系编号", relation.relation_id],
             ["关系分类", f"{relation.relation}（{label}）"],
             ["引文键", citations],
             ["关系陈述", relation.statement or "—"],
             ["适用范围", relation.scope_note or "—"]]))
        lines.append("")
    return lines


def render_mechanisms_section(bundle: ArgumentBundle) -> list[str]:
    lines = [
        f"本节所有机制性解释均为推测，段首统一标注 {SPECULATION_PREFIX}；"
        "推测不等于已验证的因果机制。",
        "",
    ]
    if not bundle.mechanisms:
        lines.extend(["本次未提供任何机制性解释。", ""])
        return lines
    for index, mechanism in enumerate(bundle.mechanisms, 1):
        hedges = hedge_markers_in(strip_speculation_prefix(
            mechanism.mechanism_text))
        lines.append(f"### 4.{index} {mechanism.mechanism_id} · "
                     f"对应发现 {mechanism.finding_id}")
        lines.append("")
        lines.append(f"{ensure_speculation_prefix(mechanism.mechanism_text)}")
        lines.append("")
        alternatives = "、".join(mechanism.alternative_explanations) or "（未列出）"
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["推测标记", "已标注" if mechanism.is_speculative else "未标注"],
             ["推测语气词", "、".join(hedges) or "（无）"],
             ["推测依据", mechanism.basis or "—"],
             ["可检验预测", mechanism.testable_prediction or "—"],
             ["备择解释", alternatives]]))
        lines.append("")
    return lines


def render_verdicts_section(bundle: ArgumentBundle) -> list[str]:
    lines: list[str] = []
    for index, verdict in enumerate(bundle.verdicts, 1):
        hypothesis = next((h for h in bundle.hypotheses
                           if normalize_token(h.hypothesis_id)
                           == normalize_token(verdict.hypothesis_id)), None)
        statement = hypothesis.statement if hypothesis else ""
        lines.append(f"### 5.{index} {verdict.hypothesis_id} · "
                     f"{VERDICT_LABELS.get(verdict.verdict, verdict.verdict)}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["假设陈述", statement or "—"],
             ["聚合判定", f"{verdict.verdict}"
              f"（{VERDICT_LABELS.get(verdict.verdict, verdict.verdict)}）"],
             ["支持权重", verdict.support_weight],
             ["反向权重", verdict.contradict_weight],
             ["方向不一致权重", verdict.mixed_weight],
             ["支持发现", "、".join(verdict.supporting_finding_ids) or "—"],
             ["反向发现", "、".join(verdict.opposing_finding_ids) or "—"],
             ["方向不一致发现",
              "、".join(verdict.mixed_finding_ids) or "—"],
             ["不确定发现",
              "、".join(verdict.inconclusive_finding_ids) or "—"],
             ["判定算式", verdict.reasoning]]))
        lines.append("")
    return lines


def render_backref_table(bundle: ArgumentBundle) -> list[str]:
    rows: list[list[Any]] = []
    for finding in bundle.findings:
        relation = finding_relation(bundle.relations, finding.finding_id)
        mechanisms = mechanisms_for_finding(bundle.mechanisms,
                                            finding.finding_id)
        rows.append([
            finding.finding_id,
            finding.hypothesis_id or "（缺失）",
            "、".join(finding.evidence_ids) or "—",
            DIRECTION_LABELS.get(finding.direction, finding.direction),
            STRENGTH_LABELS.get(finding.strength, finding.strength),
            OBSERVED_LABELS.get(finding.observed_direction,
                                finding.observed_direction),
            relation.relation if relation else "（缺失）",
            "、".join(relation.citation_keys) if relation else "—",
            "、".join(m.mechanism_id for m in mechanisms) or "—",
            "是" if mechanisms and all(m.is_speculative for m in mechanisms)
            else "否",
        ])
    return [
        io.markdown_table(
            ["发现", "回指假设", "证据", "判定方向", "强度", "观测方向",
             "文献关系", "引文键", "机制", "推测已标注"], rows),
        "",
    ]


def render_gaps_section(bundle: ArgumentBundle) -> list[str]:
    lines: list[str] = []
    unanswered = [v for v in bundle.warnings()
                  if v.code == CODE_HYPOTHESIS_UNANSWERED]
    if unanswered:
        lines.append("未被任何发现回指的假设：")
        lines.append("")
        lines.append(io.markdown_table(
            ["假设编号", "说明"],
            [[v.subject_id, v.detail] for v in unanswered]))
        lines.append("")
    else:
        lines.append("所有假设都至少有一条发现回指。")
        lines.append("")
    others = [v for v in bundle.warnings()
              if v.code != CODE_HYPOTHESIS_UNANSWERED]
    if others:
        lines.append("其他提醒级条目：")
        lines.append("")
        lines.append(io.markdown_table(
            ["代码", "对象", "说明"],
            [[v.code, v.subject_id, v.detail] for v in others]))
        lines.append("")
    return lines


def render_governance_section(bundle: ArgumentBundle,
                              upstream: Mapping[str, Any],
                              ctx: Any) -> list[str]:
    chain = bundle.chain_check
    recompute = bundle.recompute_check
    lines = [
        io.markdown_table(
            ["复核项", "结果"],
            [["发现链长度", chain.get("length", 0)],
             ["发现链链头", chain.get("head", "")],
             ["发现链校验", "一致" if chain.get("ok") else "不一致"],
             ["独立重算发现数", recompute.get("checked_findings", 0)],
             ["独立重算判定数", recompute.get("checked_verdicts", 0)],
             ["独立重算一致性", "一致" if recompute.get("ok") else "不一致"],
             ["重算差异项", "、".join(recompute.get("mismatches", [])) or "无"],
             ["论证图节点数", len(bundle.graph.nodes)],
             ["论证图边数", len(bundle.graph.edges)],
             ["连通分量数", bundle.graph.component_count],
             ["最大连通分量", bundle.graph.largest_component],
             ["孤立节点", "、".join(bundle.graph.isolated_node_ids) or "无"],
             ["假设可达发现数", bundle.graph.reachable_finding_count],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
        "上游产物登记（069-075 全部按可选读取；缺失不影响本步执行）：",
        "",
    ]
    rows = []
    for record in upstream["records"]:
        rows.append([
            record["step"],
            "是" if record["available"] else "否",
            "是" if record["referenced"] else "否",
            record["reason"],
            str(record.get("shape", ""))[:60] or "—",
            (record.get("sha256", "")[:16] + "…")
            if record.get("sha256") else "—",
        ])
    lines.append(io.markdown_table(
        ["步骤", "可用", "纳入血缘", "原因", "形态", "SHA-256(前16位)"],
        rows or [["—", "—", "—", "无目标", "—", "—"]]))
    lines.append("")
    origin_rows = [[o["name"], o["origin"], o["path"],
                    o["sha256"][:16] + "…" if o.get("sha256") else "—"]
                   for o in ctx.data_origins]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows or [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        "- 本稿只做结构化组织与标注审计，不替研究者撰写研究发现、"
        "文献判断或因果机制。",
        "- 机制段落一律标注为推测，程序不声称这些解释已被数据验证。",
        "- 自检模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据。",
        "",
    ])
    return lines


def render_document_md(bundle: ArgumentBundle,
                       upstream: Mapping[str, Any],
                       ctx: Any) -> str:
    """主产物：讨论章节稿，八个固定章节全部由数据渲染。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 讨论章节稿",
        "",
        "> 本稿由程序依据结构化假设、证据、发现、文献关系与机制记录渲染；"
        "所有陈述性内容均来自输入，程序只做分类、加权、拓扑与标注审计。",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["主产物", spec.artifact_rel],
             ["验收标准", "发现回指假设；文献关系显式；机制标注为推测"],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
    ]
    sections = [
        (DOC_SECTIONS[0], render_overview_section(bundle)),
        (DOC_SECTIONS[1], render_findings_section(bundle)),
        (DOC_SECTIONS[2], render_relations_section(bundle)),
        (DOC_SECTIONS[3], render_mechanisms_section(bundle)),
        (DOC_SECTIONS[4], render_verdicts_section(bundle)),
        (DOC_SECTIONS[5], render_backref_table(bundle)),
        (DOC_SECTIONS[6], render_gaps_section(bundle)),
        (DOC_SECTIONS[7], render_governance_section(bundle, upstream, ctx)),
    ]
    for index, (title, body) in enumerate(sections, 1):
        lines.append(f"## {index}. {title}")
        lines.append("")
        lines.extend(body)
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# 9. 结构化产物渲染
# ---------------------------------------------------------------------------


def render_argument_payload(bundle: ArgumentBundle,
                            upstream: Mapping[str, Any],
                            ctx: Any) -> dict[str, Any]:
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "data_origin": "SYNTHETIC_SELFTEST" if bundle.synthetic
                       else "RESEARCHER_INPUT",
        "notice": bundle.notice,
        "synthetic": bool(bundle.synthetic),
        "config": dict(bundle.config),
        "hypotheses": [h.to_dict() for h in bundle.hypotheses],
        "evidence": [e.to_dict() for e in bundle.evidence],
        "findings": [f.to_dict() for f in bundle.findings],
        "relations": [r.to_dict() for r in bundle.relations],
        "mechanisms": [m.to_dict() for m in bundle.mechanisms],
        "hypothesis_verdicts": [v.to_dict() for v in bundle.verdicts],
        "graph": bundle.graph.to_dict(),
        "coverage": bundle.coverage.to_dict(),
        "violations": [v.to_dict() for v in bundle.violations],
        "chain_check": {k: v for k, v in bundle.chain_check.items()
                        if k != "records"},
        "chain_records": bundle.chain_check.get("records", []),
        "recompute_check": dict(bundle.recompute_check),
        "upstream_cross_references": dict(upstream),
        "data_origins": list(ctx.data_origins),
        "section_titles": list(DOC_SECTIONS),
        "required_discussion_sections": list(REQUIRED_DISCUSSION_SECTIONS),
    }


def render_backref_rows(bundle: ArgumentBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for finding in bundle.findings:
        relation = finding_relation(bundle.relations, finding.finding_id)
        mechanisms = mechanisms_for_finding(bundle.mechanisms,
                                            finding.finding_id)
        rows.append({
            "finding_id": finding.finding_id,
            "hypothesis_id": finding.hypothesis_id,
            "evidence_ids": "|".join(finding.evidence_ids),
            "direction": finding.direction,
            "strength": finding.strength,
            "observed_direction": finding.observed_direction,
            "quantity": finding.quantity,
            "estimate": finding.estimate,
            "ci_low": finding.ci_low,
            "ci_high": finding.ci_high,
            "relation_id": relation.relation_id if relation else "",
            "relation": relation.relation if relation else "",
            "citation_keys": "|".join(relation.citation_keys) if relation else "",
            "mechanism_ids": "|".join(m.mechanism_id for m in mechanisms),
            "speculation_labeled": "1" if mechanisms
            and all(m.is_speculative for m in mechanisms) else "0",
        })
    return rows


def render_speculation_records(bundle: ArgumentBundle) \
        -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    prev = bundle.chain_check.get("genesis", "")
    for mechanism in bundle.mechanisms:
        body = strip_speculation_prefix(mechanism.mechanism_text)
        hedges = hedge_markers_in(body)
        assertives = assertive_markers_in(body)
        labeled = bool(mechanism.is_speculative
                       and has_speculation_prefix(mechanism.mechanism_text))
        status = ("labeled_and_hedged"
                  if labeled and hedges and not assertives
                  else "needs_author_revision")
        payload = {
            "mechanism_id": mechanism.mechanism_id,
            "finding_id": mechanism.finding_id,
            "is_speculative": bool(mechanism.is_speculative),
            "label_prefix_present": has_speculation_prefix(
                mechanism.mechanism_text),
            "hedge_markers_found": hedges,
            "hedge_marker_count": len(hedges),
            "assertive_markers_found": assertives,
            "status": status,
        }
        digest = sha256_obj({"prev_hash": prev, "record": payload})
        record = {key: payload[key] for key in SPECULATION_FIELDS
                  if key in payload}
        record["prev_hash"] = prev
        record["record_hash"] = digest
        records.append(record)
        prev = digest
    return records


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(bundle: ArgumentBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                probes: Mapping[str, Any],
                                violation_probe: Mapping[str, Any]) \
        -> dict[str, Any]:
    blocking = bundle.blocking()
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "blocking_count": len(blocking),
        "warning_count": len(bundle.warnings()),
        "blocking_codes": sorted({v.code for v in blocking}),
        "coverage": bundle.coverage.to_dict(),
        "graph": bundle.graph.to_dict(),
        "chain_check": {k: v for k, v in bundle.chain_check.items()
                        if k != "records"},
        "recompute_check": dict(bundle.recompute_check),
        "detector_probes": dict(probes),
        "violation_summary_probe": dict(violation_probe),
        "upstream_cross_references": dict(upstream),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
        },
        "statement": ("回指缺失、文献关系未分类、机制未标注推测，任一出现即阻断；"
                      "核验项全部基于真实计算与产物内容"),
    }


def summarize_violation_codes(bundle: ArgumentBundle) -> dict[str, int]:
    counts: dict[str, int] = {}
    for violation in bundle.violations:
        counts[violation.code] = counts.get(violation.code, 0) + 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------------------
# 10. 自测辅助：确定性用例记录与异常断言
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


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _expect_codes(payload: Mapping[str, Any],
                  config: Mapping[str, Any],
                  expected: Sequence[str]) -> bool:
    """对一份输入运行非阻断分析，核对阻断代码集合是否包含期望项。"""
    try:
        bundle = analyze_argument(payload, config=config,
                                  raise_on_blocking=False)
    except (DiscussionInputError, ArgumentGraphError):
        return False
    codes = {v.code for v in bundle.blocking()}
    return all(code in codes for code in expected)


def _self_test_material() -> dict[str, Any]:
    """自测专用合成材料：结构真实、标识与数值均为合成，不写入科研产物。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "thresholds": {"min_support_weight": 3, "min_contradict_weight": 1,
                       "min_argument_coverage": 1.0},
        "hypotheses": [
            {"hypothesis_id": "SH1", "statement": "自测合成假设一",
             "expected_direction": "increase", "source_step": 70},
            {"hypothesis_id": "SH2", "statement": "自测合成假设二",
             "expected_direction": "decrease", "source_step": 70},
        ],
        "evidence": [
            {"evidence_id": "SE1", "source_step": 70, "locator": "t1/r1",
             "kind": "statistic", "description": "自测合成证据一"},
            {"evidence_id": "SE2", "source_step": 70, "locator": "t1/r2",
             "kind": "statistic", "description": "自测合成证据二"},
            {"evidence_id": "SE3", "source_step": 71, "locator": "t2/r1",
             "kind": "diagnostic", "description": "自测合成证据三（不被引用）"},
        ],
        "findings": [
            {"finding_id": "SF1", "hypothesis_id": "SH1",
             "evidence_ids": ["SE1"], "direction": "supports",
             "strength": "strong", "observed_direction": "increase",
             "quantity": "sq1", "estimate": 0.05, "ci_low": 0.01,
             "ci_high": 0.09, "source_step": 70},
            {"finding_id": "SF2", "hypothesis_id": "SH2",
             "evidence_ids": ["SE2"], "direction": "contradicts",
             "strength": "moderate", "observed_direction": "increase",
             "quantity": "sq2", "estimate": 0.02, "ci_low": -0.01,
             "ci_high": 0.05, "source_step": 70},
        ],
        "literature_relations": [
            {"relation_id": "SR1", "finding_id": "SF1",
             "relation": "consistent", "citation_keys": ["SD1"],
             "statement": "自测合成关系一", "scope_note": "自测范围一"},
            {"relation_id": "SR2", "finding_id": "SF2",
             "relation": "no_direct_literature", "citation_keys": [],
             "statement": "自测合成关系二", "scope_note": "自测范围二"},
        ],
        "mechanisms": [
            {"mechanism_id": "SM1", "finding_id": "SF1",
             "mechanism_text": "【推测】可能的自测合成机制说明。",
             "is_speculative": True, "basis": "自测合成依据",
             "testable_prediction": "自测合成预测",
             "alternative_explanations": ["自测备择一"]},
        ],
    }


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、文本/图内核、数据模型、四类阻断分支与正常闭环。

    所有材料都在本函数体内内联构造；数值内核用已知参考值验证；
    回指缺失 / 未标注推测 / 关系未分类 / 正常四类分支均真实运行覆盖。
    """
    cases: list[dict[str, Any]] = []

    payload = _self_test_material()
    cfg = build_config(payload["thresholds"])
    bundle = analyze_argument(payload, config=cfg)
    findings = [Finding.from_dict(f) for f in payload["findings"]]
    hypotheses = [Hypothesis.from_dict(h) for h in payload["hypotheses"]]
    evidence = [Evidence.from_dict(e) for e in payload["evidence"]]
    relations = [LiteratureRelation.from_dict(r)
                 for r in payload["literature_relations"]]
    mechanisms = [Mechanism.from_dict(m) for m in payload["mechanisms"]]

    # --- A. 规格与常量 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 76))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("three_relation_kinds", len(RELATION_KINDS), 3))
    cases.append(_case("four_directions", len(DIRECTIONS), 4))
    cases.append(_case("five_verdict_values", len(VERDICT_VALUES), 5))
    cases.append(_case("four_required_sections",
                       len(REQUIRED_DISCUSSION_SECTIONS), 4))

    # --- B. 文本与序列化内核（含已知参考值） ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty", levenshtein("", "abcd"), 4))
    cases.append(_case("normalize_text_collapses_space",
                       normalize_text("  a   b  "), "a b"))
    cases.append(_case("normalize_token_strips_separators",
                       normalize_token(" F-01 / x "), "f01x"))
    cases.append(_case("jaccard_known_value",
                       round(jaccard("ab cd", "ab ef"), 6),
                       round(1 / 3, 6)))
    cases.append(_case("jaccard_empty", jaccard("", ""), 0.0))
    cases.append(_case("parse_number_percent", parse_number("12.5%"), 0.125,
                       tolerance=1e-12))
    cases.append(_case("parse_number_invalid", parse_number("n/a"), None))
    cases.append(_case("hedge_marker_found",
                       hedge_markers_in("可能是合成机制"), ["可能"]))
    cases.append(_case("hedge_marker_none",
                       hedge_markers_in("合成机制成立"), []))
    cases.append(_case("assertive_marker_found",
                       assertive_markers_in("该路径必然主导"), ["必然"]))
    cases.append(_case("speculation_prefix_true",
                       has_speculation_prefix("【推测】合成说明"), True))
    cases.append(_case("speculation_prefix_false",
                       has_speculation_prefix("合成说明"), False))
    cases.append(_case("chain_hash_is_sha256",
                       is_sha256_hex(finding_chain_hash("", findings[0])),
                       True))

    # --- C. 并查集与图内核已知参考值 ---
    dsu = DisjointSet()
    for name in ("a", "b", "c", "d"):
        dsu.add(name)
    dsu.union("a", "b")
    dsu.union("c", "d")
    cases.append(_case("dsu_component_count", dsu.component_count(), 2))
    cases.append(_case("dsu_component_sizes", dsu.component_sizes(), [2, 2]))
    cases.append(_case("dsu_union_idempotent", dsu.union("a", "b"), False))
    cases.append(_case("dsu_after_merge", dsu.union("b", "c"), True))
    cases.append(_case("dsu_merged_component_count",
                       dsu.component_count(), 1))

    # --- D. 数据模型 JSON 往返 ---
    for label, model in (("hypothesis", hypotheses[0]),
                         ("evidence", evidence[0]),
                         ("finding", findings[0]),
                         ("relation", relations[0]),
                         ("mechanism", mechanisms[0]),
                         ("verdict", bundle.verdicts[0]),
                         ("graph", bundle.graph),
                         ("coverage", bundle.coverage),
                         ("violation", bundle.violations[0])
                         if bundle.violations else ("violation", None)):
        if model is None:
            cases.append(_case(f"{label}_roundtrip_available", False, True))
            continue
        cases.append(_case(
            f"{label}_roundtrip",
            type(model).from_dict(model.to_dict()).to_dict(),
            model.to_dict()))
    cases.append(_case("bundle_roundtrip",
                       ArgumentBundle.from_dict(bundle.to_dict()).to_dict(),
                       bundle.to_dict()))

    # --- E. 回指、关系与推测标注（四类分支） ---
    cases.append(_case("normal_blocking_count", len(bundle.blocking()), 0))
    cases.append(_case("normal_coverage_ratio",
                       bundle.coverage.coverage_ratio, 1.0))
    cases.append(_case("normal_backref_complete",
                       bundle.coverage.backref_complete, 2))
    cases.append(_case("normal_relation_complete",
                       bundle.coverage.relation_complete, 2))
    cases.append(_case("normal_evidence_utilization",
                       round(bundle.coverage.evidence_utilization, 6),
                       round(2 / 3, 6)))
    cases.append(_case("normal_verdict_supported",
                       bundle.verdicts[0].verdict, VERDICT_SUPPORTED))
    cases.append(_case("normal_verdict_not_supported",
                       bundle.verdicts[1].verdict, VERDICT_NOT_SUPPORTED))
    cases.append(_case("graph_node_count", len(bundle.graph.nodes), 10))
    cases.append(_case("graph_edge_count", len(bundle.graph.edges), 7))
    cases.append(_case("graph_component_count",
                       bundle.graph.component_count, 3))
    cases.append(_case("graph_largest_component",
                       bundle.graph.largest_component, 5))
    cases.append(_case("graph_isolated_nodes",
                       bundle.graph.isolated_node_ids, ["evidence:SE3"]))
    cases.append(_case("graph_reachable_findings",
                       bundle.graph.reachable_finding_count, 2))
    cases.append(_case("chain_length", bundle.chain_check["length"], 2))
    cases.append(_case("chain_head_is_sha256",
                       is_sha256_hex(bundle.chain_check["head"]), True))
    cases.append(_case("recompute_ok", bundle.recompute_check["ok"], True))

    backref_variant = copy.deepcopy(payload)
    backref_variant["findings"][0].pop("hypothesis_id", None)
    cases.append(_case("missing_backref_detected", _expect_codes(
        backref_variant, cfg, [CODE_BACKREF_MISSING]), True))
    cases.append(_case("missing_backref_raises", _expect_raises(
        lambda: analyze_argument(backref_variant, config=cfg),
        ArgumentStructureError), True))

    relation_variant = copy.deepcopy(payload)
    relation_variant["literature_relations"] = [
        r for r in relation_variant["literature_relations"]
        if r["finding_id"] != "SF2"]
    cases.append(_case("unclassified_relation_detected", _expect_codes(
        relation_variant, cfg, [CODE_RELATION_MISSING]), True))
    cases.append(_case("unclassified_relation_raises", _expect_raises(
        lambda: analyze_argument(relation_variant, config=cfg),
        ArgumentStructureError), True))

    label_variant = copy.deepcopy(payload)
    label_variant["mechanisms"][0]["is_speculative"] = False
    cases.append(_case("unlabeled_speculation_detected", _expect_codes(
        label_variant, cfg, [CODE_SPECULATION_UNLABELED]), True))
    cases.append(_case("unlabeled_speculation_raises", _expect_raises(
        lambda: analyze_argument(label_variant, config=cfg),
        ArgumentStructureError), True))

    assertive_variant = copy.deepcopy(payload)
    assertive_variant["mechanisms"][0]["mechanism_text"] = (
        "【推测】可能的合成机制，" + ASSERTIVE_MARKERS[-1])
    cases.append(_case("assertive_speculation_detected", _expect_codes(
        assertive_variant, cfg, [CODE_SPECULATION_ASSERTIVE]), True))

    hedge_variant = copy.deepcopy(payload)
    hedge_variant["mechanisms"][0]["mechanism_text"] = "【推测】合成机制成立。"
    cases.append(_case("unhedged_speculation_detected", _expect_codes(
        hedge_variant, cfg, [CODE_SPECULATION_UNHEDGED]), True))

    unknown_hyp_variant = copy.deepcopy(payload)
    unknown_hyp_variant["findings"][0]["hypothesis_id"] = "SH9"
    cases.append(_case("unknown_hypothesis_detected", _expect_codes(
        unknown_hyp_variant, cfg, [CODE_HYPOTHESIS_UNKNOWN]), True))

    unknown_ev_variant = copy.deepcopy(payload)
    unknown_ev_variant["findings"][0]["evidence_ids"] = ["SE9"]
    cases.append(_case("unknown_evidence_detected", _expect_codes(
        unknown_ev_variant, cfg, [CODE_EVIDENCE_UNKNOWN]), True))

    citation_variant = copy.deepcopy(payload)
    citation_variant["literature_relations"][0]["citation_keys"] = []
    cases.append(_case("citation_missing_detected", _expect_codes(
        citation_variant, cfg, [CODE_RELATION_CITATION_MISSING]), True))

    ci_variant = copy.deepcopy(payload)
    ci_variant["findings"][0]["ci_low"] = 0.08
    ci_variant["findings"][0]["ci_high"] = 0.09
    ci_variant["findings"][0]["estimate"] = 0.01
    cases.append(_case("ci_inconsistent_detected", _expect_codes(
        ci_variant, cfg, [CODE_CI_INCONSISTENT]), True))

    ci_partial_variant = copy.deepcopy(payload)
    ci_partial_variant["findings"][1]["ci_high"] = None
    cases.append(_case("ci_partial_detected", _expect_codes(
        ci_partial_variant, cfg, [CODE_CI_INCOMPLETE]), True))

    empty_variant = copy.deepcopy(payload)
    empty_variant["findings"] = []
    cases.append(_case("no_findings_detected", _expect_codes(
        empty_variant, cfg, [CODE_NO_FINDINGS]), True))

    # --- F. 假设判定五类与阈值行为 ---
    supported = hypothesis_verdict_for(hypotheses[0], findings, cfg)
    cases.append(_case("verdict_supported_weight",
                       supported.support_weight, 3))
    cases.append(_case("verdict_not_supported_weight",
                       bundle.verdicts[1].contradict_weight, 2))
    strict_cfg = dict(cfg)
    strict_cfg["min_support_weight"] = 5
    strict = hypothesis_verdict_for(hypotheses[0], findings, strict_cfg)
    cases.append(_case("verdict_threshold_raises_bar",
                       strict.verdict, VERDICT_INCONCLUSIVE))
    lonely = hypothesis_verdict_for(
        Hypothesis("SH9", "自测合成假设九"), findings, cfg)
    cases.append(_case("verdict_not_addressed",
                       lonely.verdict, VERDICT_NOT_ADDRESSED))
    mixed_bundle = copy.deepcopy(payload)
    mixed_bundle["findings"].append({
        "finding_id": "SF3", "hypothesis_id": "SH1",
        "evidence_ids": ["SE2"], "direction": "contradicts",
        "strength": "moderate", "observed_direction": "decrease",
        "quantity": "sq1", "estimate": -0.02, "ci_low": -0.05,
        "ci_high": -0.01, "source_step": 70})
    mixed_bundle["literature_relations"].append({
        "relation_id": "SR3", "finding_id": "SF3",
        "relation": "conflicting", "citation_keys": ["SD2"],
        "statement": "自测合成关系三", "scope_note": "自测范围三"})
    mixed_analysis = analyze_argument(mixed_bundle, config=cfg)
    cases.append(_case("verdict_mixed_evidence",
                       mixed_analysis.verdicts[0].verdict, VERDICT_MIXED))
    cases.append(_case("verdict_mixed_keeps_both_ids",
                       len(mixed_analysis.verdicts[0].supporting_finding_ids)
                       + len(mixed_analysis.verdicts[0].opposing_finding_ids),
                       2))

    # --- G. 覆盖度、渲染与探针 ---
    cases.append(_case("coverage_ci_complete", bundle.coverage.ci_complete, 2))
    cases.append(_case("coverage_mechanism_covered",
                       bundle.coverage.mechanism_covered, 1))
    cases.append(_case("warnings_present", len(bundle.warnings()) > 0, True))
    markdown = render_document_md(
        bundle, {"records": [], "targets": []},
        argparse.Namespace(data_origins=[]))
    cases.append(_case("document_has_all_sections",
                       all(f"## {i}. {title}" in markdown
                           for i, title in enumerate(DOC_SECTIONS, 1)), True))
    cases.append(_case("document_has_required_sections",
                       all(title in markdown
                           for title in REQUIRED_DISCUSSION_SECTIONS), True))
    cases.append(_case("document_lists_every_finding",
                       all(f.finding_id in markdown for f in findings), True))
    cases.append(_case("document_marks_speculation_once",
                       count_speculation_paragraphs(markdown),
                       len(mechanisms)))
    cases.append(_case("document_states_data_origin",
                       "数据来源" in markdown, True))
    backref_rows = render_backref_rows(bundle)
    cases.append(_case("backref_rows_count", len(backref_rows), 2))
    cases.append(_case("backref_rows_have_hypothesis",
                       all(row["hypothesis_id"] for row in backref_rows), True))
    cases.append(_case("backref_fields_complete",
                       set(BACKREF_FIELDS).issubset(set(backref_rows[0])),
                       True))
    spec_records = render_speculation_records(bundle)
    cases.append(_case("speculation_records_count",
                       len(spec_records), len(mechanisms)))
    cases.append(_case("speculation_records_hedged",
                       all(r["hedge_marker_count"] > 0
                           for r in spec_records), True))
    cases.append(_case("speculation_records_no_assertive",
                       all(not r["assertive_markers_found"]
                           for r in spec_records), True))
    probes = run_detector_probes(payload, cfg)
    cases.append(_case("probes_all_fired", probes["all_fired"], True))
    cases.append(_case("probes_count", probes["probe_count"], 4))
    verify = verify_finding_chain(findings, bundle.chain_check["genesis"],
                                  bundle.chain_check["records"])
    cases.append(_case("chain_verify_ok", verify["ok"], True))
    cases.append(_case("chain_verify_head_matches",
                       verify["head"], bundle.chain_check["head"]))

    # --- H. 输入不合规必须抛错，不返回兜底结果 ---
    cases.append(_case("invalid_threshold_raises", _expect_raises(
        lambda: build_config({"min_support_weight": 0}),
        DiscussionInputError), True))
    cases.append(_case("invalid_coverage_target_raises", _expect_raises(
        lambda: build_config({"min_argument_coverage": 1.5}),
        DiscussionInputError), True))
    bad_expected = copy.deepcopy(payload)
    bad_expected["hypotheses"][0]["expected_direction"] = "sideways"
    cases.append(_case("invalid_expected_direction_raises", _expect_raises(
        lambda: parse_hypotheses(bad_expected), DiscussionInputError), True))
    duplicate_variant = copy.deepcopy(payload)
    duplicate_variant["findings"][1]["finding_id"] = "SF1"
    cases.append(_case("duplicate_finding_raises", _expect_raises(
        lambda: parse_findings(duplicate_variant), DiscussionInputError), True))
    bad_direction = copy.deepcopy(payload)
    bad_direction["findings"][0]["direction"] = "maybe"
    cases.append(_case("invalid_direction_detected", _expect_codes(
        bad_direction, cfg, [CODE_DIRECTION_INVALID]), True))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step076(Step):
    """076 discussion_chapter：讨论章节的论证结构校验与稿件渲染。"""

    SPEC_NUM = 76  # 与 steps_data.py 的 num=76 对应（审计按字面量校验）
    requires_human = True
    description = ("把结构化发现、文献关系与机制条目转成可校验的论证结构："
                   "逐条发现回指假设、文献关系显式三分类、机制推测标注审计，"
                   "并渲染讨论章节稿；稿件仍需作者复核后才可定稿")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: ArgumentBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.probes: dict[str, Any] = {}
        self.violation_probe: dict[str, Any] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.bundle = analyze_argument(self.payload, config=self.config)
        self.upstream = collect_upstream_refs(self.ctx, self.payload)
        self.cases = self_test()
        self.probes = run_detector_probes(self.payload, self.config)
        self.violation_probe = summarize_violation_codes(self.bundle)

    def _write(self) -> list[Any]:
        assert self.bundle is not None
        store = self.store
        written: list[Any] = [
            store.write_text(
                ARTIFACT_MAIN,
                render_document_md(self.bundle, self.upstream, self.ctx)),
            store.write_json(
                ARTIFACT_ARGUMENT,
                render_argument_payload(self.bundle, self.upstream, self.ctx)),
            store.write_csv(
                ARTIFACT_BACKREF,
                render_backref_rows(self.bundle),
                fieldnames=list(BACKREF_FIELDS)),
            store.write_jsonl(
                ARTIFACT_SPECULATION,
                render_speculation_records(self.bundle)),
            store.write_json(ARTIFACT_SELFTEST,
                             render_self_test_payload(self.cases)),
            store.write_json(
                ARTIFACT_VERIFICATION,
                render_verification_payload(self.bundle, self.upstream,
                                            self.cases, self.probes,
                                            self.violation_probe)),
        ]
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstreams=list(DEFAULT_UPSTREAM_TARGETS))
        self._load()
        written = self._write()
        assert self.bundle is not None
        coverage = self.bundle.coverage
        return self.ctx.result(
            artifacts=written,
            metrics={
                "hypothesis_count": len(self.bundle.hypotheses),
                "finding_count": coverage.finding_count,
                "evidence_count": coverage.evidence_total,
                "relation_count": len(self.bundle.relations),
                "mechanism_count": len(self.bundle.mechanisms),
                "backref_complete": coverage.backref_complete,
                "relation_complete": coverage.relation_complete,
                "mechanism_covered": coverage.mechanism_covered,
                "ci_complete": coverage.ci_complete,
                "coverage_ratio": round(coverage.coverage_ratio, 6),
                "evidence_utilization": round(
                    coverage.evidence_utilization, 6),
                "blocking_count": len(self.bundle.blocking()),
                "warning_count": len(self.bundle.warnings()),
                "graph_components": self.bundle.graph.component_count,
                "graph_largest_component":
                    self.bundle.graph.largest_component,
                "chain_ok": self.bundle.chain_check.get("ok", False),
                "recompute_ok": self.bundle.recompute_check.get("ok", False),
                "detector_probes_fired": self.probes.get("all_fired", False),
                "upstream_available": self.upstream["available"],
                "upstream_unavailable": self.upstream["unavailable"],
                "self_test_passed": sum(1 for c in self.cases if c["passed"]),
                "self_test_total": len(self.cases),
                "requires_human_review": True,
                "data_origin": "SYNTHETIC_SELFTEST"
                               if self.bundle.synthetic
                               else "RESEARCHER_INPUT",
            },
            note=("发现必须回指已登记假设、文献关系必须显式三分类、"
                  "机制必须标注为推测；任一条不满足即阻断。"
                  "生成的章节稿仍需作者复核，程序不代写研究判断"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main_text = self.store.read_text(ARTIFACT_MAIN)
        argument = self.store.read_json(ARTIFACT_ARGUMENT)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        backref_rows = io.read_csv(self.store.resolve(ARTIFACT_BACKREF))
        speculation_records = io.read_jsonl(
            self.store.resolve(ARTIFACT_SPECULATION))

        findings = [Finding.from_dict(f) for f in argument["findings"]]
        hypotheses = [Hypothesis.from_dict(h) for h in argument["hypotheses"]]
        evidence = [Evidence.from_dict(e) for e in argument["evidence"]]
        relations = [LiteratureRelation.from_dict(r)
                     for r in argument["relations"]]
        mechanisms = [Mechanism.from_dict(m) for m in argument["mechanisms"]]
        verdicts = [HypothesisVerdict.from_dict(v)
                    for v in argument["hypothesis_verdicts"]]

        required_keys = (
            "config", "hypotheses", "evidence", "findings", "relations",
            "mechanisms", "hypothesis_verdicts", "graph", "coverage",
            "violations", "chain_check", "recompute_check",
            "upstream_cross_references", "data_origins",
        )
        checks.append(Check(
            "argument_json_schema_complete",
            all(key in argument for key in required_keys)
            and len(argument["findings"]) == len(findings),
            f"论证结构 JSON 含 {sum(1 for k in required_keys if k in argument)}"
            f"/{len(required_keys)} 个必需字段，发现 {len(findings)} 条",
            ARTIFACT_ARGUMENT))

        checks.append(Check(
            "discussion_sections_complete",
            all(title in main_text for title in REQUIRED_DISCUSSION_SECTIONS)
            and all(f"## {i}. {title}" in main_text
                    for i, title in enumerate(DOC_SECTIONS, 1)),
            f"章节稿含 {sum(1 for t in DOC_SECTIONS if t in main_text)}"
            f"/{len(DOC_SECTIONS)} 个规定章节（含四类必需章节）",
            ARTIFACT_MAIN))

        hyp_ids = {normalize_token(h.hypothesis_id) for h in hypotheses}
        backref_ok = bool(findings) and all(
            normalize_token(f.hypothesis_id) in hyp_ids for f in findings)
        checks.append(Check(
            "every_finding_backrefs_registered_hypothesis",
            backref_ok and len(backref_rows) == len(findings),
            f"{len(findings)} 条发现全部回指已登记假设（映射表 "
            f"{len(backref_rows)} 行）",
            ARTIFACT_BACKREF))

        row_by_finding = {row["finding_id"]: row for row in backref_rows}
        rows_ok = len(row_by_finding) == len(findings) and all(
            row_by_finding.get(f.finding_id, {}).get("hypothesis_id")
            == f.hypothesis_id
            and row_by_finding.get(f.finding_id, {}).get("direction")
            == f.direction
            for f in findings)
        checks.append(Check(
            "backref_csv_matches_argument_json",
            rows_ok,
            f"回指映射表 {len(row_by_finding)} 行与 JSON 的发现/假设/方向逐条一致",
            ARTIFACT_BACKREF))

        relation_ok = bool(findings) and all(
            len([r for r in relations
                 if normalize_token(r.finding_id)
                 == normalize_token(f.finding_id)]) == 1
            and row_by_finding.get(f.finding_id, {}).get("relation")
            in RELATION_KINDS
            for f in findings)
        checks.append(Check(
            "every_finding_has_explicit_relation_class",
            relation_ok,
            f"{len(findings)} 条发现均恰有一条三分类文献关系",
            ARTIFACT_BACKREF))

        labels_present = all(
            RELATION_LABELS[r.relation] in main_text
            for r in relations if r.relation in RELATION_LABELS)
        checks.append(Check(
            "report_states_relation_relationkind",
            labels_present and "与文献关系" in main_text,
            f"章节稿显式出现 {len({r.relation for r in relations})} 种关系分类标签",
            ARTIFACT_MAIN))

        prefix_count = count_speculation_paragraphs(main_text)
        mechanisms_labeled = all(m.is_speculative for m in mechanisms)
        checks.append(Check(
            "speculation_paragraphs_match_mechanisms",
            prefix_count == len(mechanisms) and mechanisms_labeled,
            f"章节稿推测段落 {prefix_count} 个，机制条目 {len(mechanisms)} 条，"
            f"标记齐全={mechanisms_labeled}",
            ARTIFACT_MAIN))

        spec_ok = len(speculation_records) == len(mechanisms) and all(
            record["is_speculative"] and record["label_prefix_present"]
            and record["hedge_marker_count"] > 0
            and not record["assertive_markers_found"]
            for record in speculation_records)
        checks.append(Check(
            "speculation_audit_jsonl_clean",
            spec_ok and bool(speculation_records),
            f"推测标注审计 {len(speculation_records)} 条全部标记齐全、"
            "含推测语气、无断言词",
            ARTIFACT_SPECULATION))

        recomputed_verdicts = []
        for hypothesis in hypotheses:
            fresh = hypothesis_verdict_for(hypothesis, findings,
                                           argument["config"])
            matched = next((v for v in verdicts
                            if normalize_token(v.hypothesis_id)
                            == normalize_token(hypothesis.hypothesis_id)),
                           None)
            recomputed_verdicts.append(
                matched is not None and matched.verdict == fresh.verdict
                and matched.support_weight == fresh.support_weight
                and matched.contradict_weight == fresh.contradict_weight)
        checks.append(Check(
            "hypothesis_verdicts_recomputed",
            bool(recomputed_verdicts) and all(recomputed_verdicts),
            f"{len(recomputed_verdicts)} 个假设判定由产物记录重算后完全一致",
            ARTIFACT_ARGUMENT))

        fresh_coverage = compute_coverage(findings, evidence, relations,
                                          mechanisms)
        checks.append(Check(
            "coverage_recomputed_from_artifact",
            round(fresh_coverage.coverage_ratio, 9)
            == round(float(argument["coverage"]["coverage_ratio"]), 9)
            and fresh_coverage.argument_complete
            == int(argument["coverage"]["argument_complete"])
            and fresh_coverage.evidence_used
            == int(argument["coverage"]["evidence_used"]),
            f"从产物重算论证完整率 {fresh_coverage.coverage_ratio:.3f}、"
            f"证据使用 {fresh_coverage.evidence_used}/"
            f"{fresh_coverage.evidence_total}",
            ARTIFACT_ARGUMENT))

        checks.append(Check(
            "no_blocking_structural_defects",
            int(argument["coverage"]["finding_count"]) > 0
            and not [v for v in argument["violations"]
                     if v["severity"] == SEVERITY_BLOCKING]
            and int(verification["blocking_count"]) == 0,
            f"阻断级缺陷 {verification['blocking_count']} 条，"
            f"提醒级 {verification['warning_count']} 条",
            ARTIFACT_VERIFICATION))

        probes = verification["detector_probes"]
        checks.append(Check(
            "detector_probes_all_fired",
            int(probes["probe_count"]) >= 4 and bool(probes["all_fired"])
            and all(p["fired"] for p in probes["probes"]),
            f"{probes['fired_count']}/{probes['probe_count']} 个破坏性探针"
            "均触发预期阻断代码",
            ARTIFACT_VERIFICATION))

        fresh_graph = build_argument_graph(hypotheses, evidence, findings,
                                          relations, mechanisms)
        checks.append(Check(
            "argument_graph_recomputed",
            fresh_graph.component_count
            == int(argument["graph"]["component_count"])
            and fresh_graph.largest_component
            == int(argument["graph"]["largest_component"])
            and len(fresh_graph.nodes) == int(argument["graph"]["node_count"]),
            f"从产物重连论证图：{len(fresh_graph.nodes)} 节点、"
            f"{fresh_graph.component_count} 连通分量、最大 "
            f"{fresh_graph.largest_component}",
            ARTIFACT_ARGUMENT))

        chain = argument["chain_check"]
        fresh_chain = verify_finding_chain(findings,
                                          str(chain.get("genesis", "")),
                                          argument.get("chain_records", []))
        checks.append(Check(
            "finding_chain_recomputable",
            bool(chain.get("ok")) and fresh_chain["ok"]
            and fresh_chain["head"] == chain.get("head")
            and fresh_chain["length"] == len(findings),
            f"发现链 {fresh_chain['length']} 条，链头重算"
            f"{'一致' if fresh_chain['head'] == chain.get('head') else '不一致'}",
            ARTIFACT_ARGUMENT))

        recompute = argument["recompute_check"]
        checks.append(Check(
            "independent_recompute_passed",
            bool(recompute.get("ok"))
            and int(recompute.get("checked_findings", 0)) == len(findings)
            and int(recompute.get("checked_verdicts", 0)) == len(hypotheses),
            f"独立重算 {recompute.get('checked_findings', 0)} 条发现、"
            f"{recompute.get('checked_verdicts', 0)} 条假设判定，"
            f"差异 {len(recompute.get('mismatches', []))} 项",
            ARTIFACT_ARGUMENT))

        refs = argument["upstream_cross_references"]
        checks.append(Check(
            "upstream_references_recorded",
            len(refs["records"]) == len(DEFAULT_UPSTREAM_TARGETS)
            and all("reason" in r for r in refs["records"])
            and int(refs["available"]) + int(refs["unavailable"])
            == len(refs["records"]),
            f"上游 {len(refs['records'])} 个目标登记可用 "
            f"{refs['available']} / 不可用 {refs['unavailable']}",
            ARTIFACT_ARGUMENT))

        origin = argument["data_origin"]
        checks.append(Check(
            "report_declares_data_origin",
            origin in main_text and "数据来源" in main_text
            and any(o["origin"] == origin for o in argument["data_origins"]),
            f"章节稿与 JSON 一致声明数据来源 {origin}",
            ARTIFACT_MAIN))

        selftest = verification["self_test"]
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.cases) and all(c["passed"] for c in self.cases)
            and selftest["passed"] == selftest["total"]
            and selftest["total"] >= 40,
            f"内嵌自测 {selftest['passed']}/{selftest['total']} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step076


# ---------------------------------------------------------------------------
# 13. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 076 discussion_chapter：讨论章节论证结构校验与渲染")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要外部文件）")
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
