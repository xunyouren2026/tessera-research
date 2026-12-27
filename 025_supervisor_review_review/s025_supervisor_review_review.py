# -*- coding: utf-8 -*-
"""步骤 025/100 · supervisor_review_review（导师审阅综述并记录意见）。

规格（唯一真实来源是项目根 steps_data.py 的 num=25 条目，本模块不抄一份假规格）：
    职责  : 导师审阅综述，检查矛盾根源理解
    输入  : 024（同时要求研究者录入的评审意见材料 ``025_input.json``）
    输出  : 审阅意见 + 修订版
    产物  : outputs/025_review_notes.md
    验收  : 导师对矛盾根源的理解确认；未解决矛盾进入 075 讨论议程

本模块做一件真实、有限、可验证的软件工作：把「导师逐条评审意见 + 矛盾根源
条目 + 导师对矛盾根源的理解确认标记 + 逐条意见闭环状态 + 未解决矛盾到 075
讨论议程的映射」变成带 schema、带溯源、带闭环状态机、带程序化验收的结构化
记录。所有评审意见、矛盾根源描述、确认人、日期均来自 ``025_input.json``。

它明确不做、也绝不伪装做的事：
    * 不代替导师评审。``requires_human = True``；导师意见、对矛盾根源的理解
      确认、确认人、确认日期必须由输入材料逐字段给出，程序只校验与登记，
      绝不生成「看起来合理」的评审意见或把某条理解自动判为已确认。
    * 不把「确认标记缺失」静默补成已确认。confirmed 布尔 + 确认人 + 日期
      三者缺一即视为未闭环；未闭环的矛盾根源必须进入 075 讨论议程映射表。
    * 不把本地格式/状态校验说成已替导师做出学术判断；报告显式写出
      requires_human，并把「已完成」留给人工，程序只推进到结构化待验证记录。
    * 不把自检合成数据冒充真实材料：selftest 模式产物携带
      data_origin=SYNTHETIC_SELFTEST 标记，且输入文件含显式声明。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外不依赖第三方包（环境无 scipy/statsmodels/pandas/
sklearn/pytest）。文本规范化、相似度、日期解析、状态机、严重度统计、
绑定校验、议程映射/去重/守恒、多格式渲染、自测均在本文件内真实实现，
可直接单跑：

    python 025_supervisor_review_review/s025_supervisor_review_review.py --self-test
    python 025_supervisor_review_review/s025_supervisor_review_review.py --selftest
    python -m research_agent run 025 --selftest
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
from html import escape as html_escape
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（025_supervisor_review_review/），不是 Python 包。
# 加入项目根，使 `python 025_supervisor_review_review/s025_...py --self-test`
# 独立运行时仍能导入 research_agent 框架。以下引导块照抄标杆 001 的写法。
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

STEP_NUM = 25
SLUG = "supervisor_review_review"

# 主产物名以 steps_data.py 的 artifact 为准；Step025 写盘时直接取
# self.spec.artifact_rel（即 spec_of(25).artifact_rel），此处常量用于读取与
# 自检比对，二者一致性在 self_test() 里有真实断言。
ARTIFACT_MD = "025_review_notes.md"
ARTIFACT_JSON = "025_review_notes.json"
ARTIFACT_COMMENTS_CSV = "025_review_comments.csv"
ARTIFACT_ROOTS_CSV = "025_contradiction_roots.csv"
ARTIFACT_AGENDA_CSV = "025_agenda_075.csv"
ARTIFACT_TRANSITIONS = "025_transitions.jsonl"
ARTIFACT_HTML = "025_review_notes.html"
ARTIFACT_SELFTEST = "025_self_test.json"
ARTIFACT_VERIFICATION = "025_verification.json"

INPUT_NAME = "025_input"

# 评审意见严重度分级（由重到轻）与权重（仅用于可复算的优先级/评分，不代替判断）。
SEVERITY_LEVELS = ("blocker", "major", "minor", "suggestion")
SEVERITY_WEIGHTS = {"blocker": 4.0, "major": 3.0, "minor": 2.0, "suggestion": 1.0}

# 逐条意见闭环状态机：pending --acknowledge--> acknowledged --resolve--> resolved。
COMMENT_STATUSES = ("pending", "acknowledged", "resolved")
INITIAL_STATUS = "pending"
TERMINAL_STATUS = "resolved"
TERMINAL_STATES = frozenset({TERMINAL_STATUS})
STATE_ACTIONS = ("acknowledge", "resolve")
TRANSITIONS: dict[tuple[str, str], str] = {
    ("pending", "acknowledge"): "acknowledged",
    ("acknowledged", "resolve"): "resolved",
}

# 075 讨论议程项优先级（由高到低）；严重度到优先级的确定性映射。
PRIORITY_LEVELS = ("P1", "P2", "P3", "P4")
SEVERITY_TO_PRIORITY = {
    "blocker": "P1", "major": "P2", "minor": "P3", "suggestion": "P4",
}
DEFAULT_PRIORITY = "P3"
AGENDA_TARGET_STEP = 75
AGENDA_ID_PREFIX = "AG-075"

DEFAULT_AGENDA_SIMILARITY = 0.92
DEFAULT_MIN_COMMENT_CHARS = 4
DEFAULT_MIN_SUGGESTION_CHARS = 2
DEFAULT_MIN_UNDERSTANDING_CHARS = 4
DEFAULT_REFERENCE_DATE = "2026-11-15"

CONFIRMATION_REASON_FALSE = "confirmed 布尔为假"
CONFIRMATION_REASON_NO_APPROVER = "确认人为空"
CONFIRMATION_REASON_NO_DATE = "确认日期为空"
CONFIRMATION_REASON_BAD_DATE = "确认日期不可解析"
CONFIRMATION_REASON_FUTURE_DATE = "确认日期晚于运行参考日"

VERIFICATION_ORIGINS = (
    "RESEARCHER_INPUT", "SYNTHETIC_SELFTEST", "UPSTREAM_STEP_024",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_PATTERN = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_PATTERN = re.compile(
    r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
ISO_DATETIME_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[T ]")
ISO_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
WHITESPACE_PATTERN = re.compile(r"\s+", re.UNICODE)

STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this", "that",
    "the", "a", "关于", "的", "与", "和", "及", "在", "对", "中", "基于",
    "研究", "方法", "一个", "存在", "可能", "差异",
})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class ReviewSchemaError(ValueError):
    """评审意见 / 会话记录不符合 schema。"""


class ContradictionError(ValueError):
    """矛盾根源条目不符合 schema 或 id 冲突。"""


class StateTransitionError(ValueError):
    """逐条意见闭环状态机的非法迁移或终态拒动作。"""


class AgendaError(ValueError):
    """075 议程映射 / 去重 / 守恒校验失败。"""


class DateParseError(ValueError):
    """日期字段无法解析。"""


class BindingError(ValueError):
    """意见与章节 / 文献引用的绑定校验失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class ReviewComment:
    """一条导师评审意见。

    ``id / severity / section / comment / suggestion / status / reviewer / date``
    是验收要求的评审意见 schema 八字段。``citation_refs`` 是与声明文献清单
    绑定的引用标识；``transitions`` 是该意见经历的闭环动作历史；程序会用
    状态机从初始态重放这段历史，并校验与 ``status`` 一致。
    """

    id: str = ""
    severity: str = "minor"
    section: str = ""
    comment: str = ""
    suggestion: str = ""
    status: str = INITIAL_STATUS
    reviewer: str = ""
    date: str = ""
    citation_refs: list[str] = field(default_factory=list)
    transitions: list[str] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "section": self.section,
            "comment": self.comment,
            "suggestion": self.suggestion,
            "status": self.status,
            "reviewer": self.reviewer,
            "date": self.date,
            "citation_refs": list(self.citation_refs),
            "transitions": list(self.transitions),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewComment":
        refs = payload.get("citation_refs", [])
        if isinstance(refs, str):
            refs = [x.strip() for x in refs.split(",") if x.strip()]
        actions = payload.get("transitions", [])
        if isinstance(actions, str):
            actions = [x.strip() for x in actions.split(",") if x.strip()]
        return cls(
            id=str(payload.get("id", "")),
            severity=str(payload.get("severity", "minor")),
            section=str(payload.get("section", "")),
            comment=str(payload.get("comment", "")),
            suggestion=str(payload.get("suggestion", "")),
            status=str(payload.get("status", INITIAL_STATUS)),
            reviewer=str(payload.get("reviewer", "")),
            date=str(payload.get("date", "")),
            citation_refs=[str(x) for x in refs],
            transitions=[str(x) for x in actions],
            created_at=str(payload.get("created_at", "")),
        )

    @property
    def is_closed(self) -> bool:
        return self.status == TERMINAL_STATUS

    @property
    def severity_weight(self) -> float:
        return SEVERITY_WEIGHTS.get(self.severity, 0.0)

    @property
    def identity_key(self) -> str:
        return normalize_id(self.id)


@dataclass
class ContradictionRoot:
    """一个矛盾根源条目，带导师对「理解」的确认标记。

    闭环条件（缺失即未闭环）：``confirmed`` 为真、``confirmed_by`` 非空、
    ``confirmed_at`` 可解析且不晚于运行参考日。三者由
    :func:`confirmation_status` 统一判定，任何字段缺失都会被列出。
    """

    root_id: str = ""
    contradiction_id: str = ""
    description: str = ""
    understanding: str = ""
    confirmed: bool = False
    confirmed_by: str = ""
    confirmed_at: str = ""
    related_citations: list[str] = field(default_factory=list)
    source_section: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_id": self.root_id,
            "contradiction_id": self.contradiction_id,
            "description": self.description,
            "understanding": self.understanding,
            "confirmed": bool(self.confirmed),
            "confirmed_by": self.confirmed_by,
            "confirmed_at": self.confirmed_at,
            "related_citations": list(self.related_citations),
            "source_section": self.source_section,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContradictionRoot":
        refs = payload.get("related_citations", [])
        if isinstance(refs, str):
            refs = [x.strip() for x in refs.split(",") if x.strip()]
        return cls(
            root_id=str(payload.get("root_id", "")),
            contradiction_id=str(payload.get("contradiction_id", "")),
            description=str(payload.get("description", "")),
            understanding=str(payload.get("understanding", "")),
            confirmed=bool(payload.get("confirmed", False)),
            confirmed_by=str(payload.get("confirmed_by", "")),
            confirmed_at=str(payload.get("confirmed_at", "")),
            related_citations=[str(x) for x in refs],
            source_section=str(payload.get("source_section", "")),
        )

    @property
    def identity_key(self) -> str:
        return normalize_id(self.contradiction_id)


@dataclass
class AgendaItem:
    """未解决矛盾进入 075 讨论议程的映射项。

    ``source_contradiction_id`` 是主来源矛盾 id；``source_contradiction_ids``
    在去重合并后会收纳全部来源 id，以保证守恒（每个未解决矛盾都被覆盖）。
    """

    agenda_id: str = ""
    source_contradiction_id: str = ""
    source_contradiction_ids: list[str] = field(default_factory=list)
    priority: str = DEFAULT_PRIORITY
    title: str = ""
    rationale: str = ""
    linked_comment_ids: list[str] = field(default_factory=list)
    created_at: str = ""
    dedup_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "agenda_id": self.agenda_id,
            "source_contradiction_id": self.source_contradiction_id,
            "source_contradiction_ids": list(self.source_contradiction_ids),
            "priority": self.priority,
            "title": self.title,
            "rationale": self.rationale,
            "linked_comment_ids": list(self.linked_comment_ids),
            "created_at": self.created_at,
            "dedup_key": self.dedup_key,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AgendaItem":
        sources = payload.get("source_contradiction_ids", [])
        if isinstance(sources, str):
            sources = [x.strip() for x in sources.split(",") if x.strip()]
        linked = payload.get("linked_comment_ids", [])
        if isinstance(linked, str):
            linked = [x.strip() for x in linked.split(",") if x.strip()]
        if not sources:
            sources = [str(payload.get("source_contradiction_id", ""))]
        return cls(
            agenda_id=str(payload.get("agenda_id", "")),
            source_contradiction_id=str(payload.get("source_contradiction_id", "")),
            source_contradiction_ids=[str(x) for x in sources],
            priority=str(payload.get("priority", DEFAULT_PRIORITY)),
            title=str(payload.get("title", "")),
            rationale=str(payload.get("rationale", "")),
            linked_comment_ids=[str(x) for x in linked],
            created_at=str(payload.get("created_at", "")),
            dedup_key=str(payload.get("dedup_key", "")),
        )

    @property
    def covers(self) -> frozenset[str]:
        raw = self.source_contradiction_ids or [self.source_contradiction_id]
        return frozenset(normalize_id(x) for x in raw)


@dataclass
class SchemaIssue:
    """一条 schema / 绑定校验问题。"""

    path: str
    message: str
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message,
                "severity": self.severity}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(path=str(payload.get("path", "")),
                   message=str(payload.get("message", "")),
                   severity=str(payload.get("severity", "error")))

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class ReviewStats:
    """严重度分类统计、闭环统计、完整性评分（全部由可复算计数构成）。"""

    comment_count: int = 0
    by_severity: dict[str, int] = field(default_factory=dict)
    by_status: dict[str, int] = field(default_factory=dict)
    unclosed_comment_count: int = 0
    root_count: int = 0
    confirmed_root_count: int = 0
    unresolved_root_count: int = 0
    agenda_count: int = 0
    resolved_ratio: float = 0.0
    confirmed_ratio: float = 0.0
    completeness_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_count": self.comment_count,
            "by_severity": dict(self.by_severity),
            "by_status": dict(self.by_status),
            "unclosed_comment_count": self.unclosed_comment_count,
            "root_count": self.root_count,
            "confirmed_root_count": self.confirmed_root_count,
            "unresolved_root_count": self.unresolved_root_count,
            "agenda_count": self.agenda_count,
            "resolved_ratio": round(self.resolved_ratio, 6),
            "confirmed_ratio": round(self.confirmed_ratio, 6),
            "completeness_score": round(self.completeness_score, 6),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewStats":
        return cls(
            comment_count=int(payload.get("comment_count", 0)),
            by_severity={str(k): int(v) for k, v in
                         dict(payload.get("by_severity", {})).items()},
            by_status={str(k): int(v) for k, v in
                       dict(payload.get("by_status", {})).items()},
            unclosed_comment_count=int(payload.get("unclosed_comment_count", 0)),
            root_count=int(payload.get("root_count", 0)),
            confirmed_root_count=int(payload.get("confirmed_root_count", 0)),
            unresolved_root_count=int(payload.get("unresolved_root_count", 0)),
            agenda_count=int(payload.get("agenda_count", 0)),
            resolved_ratio=float(payload.get("resolved_ratio", 0.0)),
            confirmed_ratio=float(payload.get("confirmed_ratio", 0.0)),
            completeness_score=float(payload.get("completeness_score", 0.0)),
        )


@dataclass
class ReviewSession:
    """一次导师审阅会话的完整结构化记录。"""

    session_id: str = ""
    reviewer: str = ""
    review_date: str = ""
    review_draft_ref: str = ""
    sections: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    comments: list[ReviewComment] = field(default_factory=list)
    roots: list[ContradictionRoot] = field(default_factory=list)
    agenda_items: list[AgendaItem] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    synthetic: bool = False
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "reviewer": self.reviewer,
            "review_date": self.review_date,
            "review_draft_ref": self.review_draft_ref,
            "sections": list(self.sections),
            "citations": list(self.citations),
            "comments": [c.to_dict() for c in self.comments],
            "roots": [r.to_dict() for r in self.roots],
            "agenda_items": [a.to_dict() for a in self.agenda_items],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "synthetic": bool(self.synthetic),
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewSession":
        comments = [ReviewComment.from_dict(x) if isinstance(x, Mapping)
                    else ReviewComment(id=str(x))
                    for x in payload.get("comments", [])]
        roots = [ContradictionRoot.from_dict(x) if isinstance(x, Mapping)
                 else ContradictionRoot(root_id=str(x))
                 for x in payload.get("roots", [])]
        agenda = [AgendaItem.from_dict(x) if isinstance(x, Mapping)
                  else AgendaItem(agenda_id=str(x))
                  for x in payload.get("agenda_items", [])]
        return cls(
            session_id=str(payload.get("session_id", "")),
            reviewer=str(payload.get("reviewer", "")),
            review_date=str(payload.get("review_date", "")),
            review_draft_ref=str(payload.get("review_draft_ref", "")),
            sections=[str(x) for x in payload.get("sections", [])],
            citations=[str(x) for x in payload.get("citations", [])],
            comments=comments,
            roots=roots,
            agenda_items=agenda,
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            synthetic=bool(payload.get("synthetic", False)),
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（Levenshtein / Jaro-Winkler / 指纹，真实实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return WHITESPACE_PATTERN.sub(" ", str(text if text is not None else "")).strip()


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，用于标题/描述指纹比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_title(text: str) -> str:
    """标题/描述指纹：Unicode 折叠 -> 小写 -> 标点转空格 -> 去停用词 -> 排序词元。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    tokens = [t for t in WORD_PATTERN.findall(folded) if t and t not in STOPWORDS]
    return " ".join(sorted(tokens))


def tokenize(text: str) -> list[str]:
    """中英文混合分词：CJK 按字切，拉丁按词切。"""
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


def slugify(text: str, *, max_length: int = 48) -> str:
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def normalize_id(raw: Any) -> str:
    """规范化标识：折叠空白、小写，供判重与守恒比较。"""
    return normalize_whitespace(raw).lower()


def levenshtein(left: str, right: str) -> int:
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


def normalized_similarity(left: str, right: str) -> float:
    """1 - 归一化编辑距离，范围 [0,1]。"""
    a, b = str(left), str(right)
    if not a and not b:
        return 1.0
    distance = levenshtein(a, b)
    return max(0.0, 1.0 - distance / max(len(a), len(b)))


def jaro_similarity(left: str, right: str) -> float:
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
    transpositions = sum(1 for a, b in zip(seq1, seq2) if a != b) / 2.0
    return (matches / len1 + matches / len2 +
            (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对共同前缀加权，前缀最长 4 字符。"""
    jaro = jaro_similarity(left, right)
    prefix = 0
    for a, b in zip(str(left)[:4], str(right)[:4]):
        if a != b:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: str, right: str) -> float:
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def fnv1a_hex(text: str) -> str:
    """FNV-1a 64 位，返回 16 位 16 进制指纹。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def title_fingerprint(text: str) -> str:
    """给标题/描述生成稳定指纹（基于规范化文本）。"""
    return fnv1a_hex(normalize_title(text))


def fingerprint_id(*parts: Any) -> str:
    """由若干字段确定性生成 12 位标识指纹。"""
    joined = "|".join(normalize_id(p) for p in parts)
    return fnv1a_hex(joined)[:12]


# ---------------------------------------------------------------------------
# 4. 日期解析与「确认日期有效」判定
# ---------------------------------------------------------------------------


def parse_date(value: Any) -> date:
    """把常见日期写法解析为 date；不可解析抛 DateParseError。"""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = normalize_whitespace(value)
    if not text:
        raise DateParseError("日期为空")
    if ISO_DATETIME_PATTERN.match(text):
        text = re.split(r"[T ]", text, maxsplit=1)[0]
    patterns: list[tuple[re.Pattern[str], tuple[int, int, int]]] = [
        (ISO_DATE_PATTERN, (1, 2, 3)),
        (SLASH_DATE_PATTERN, (1, 2, 3)),
        (ISO_MONTH_PATTERN, (1, 2, 0)),
        (CN_DATE_PATTERN, (1, 2, 3)),
    ]
    for pattern, order in patterns:
        match = pattern.match(text)
        if not match:
            continue
        year = int(match.group(order[0]))
        month = int(match.group(order[1])) if order[1] else 1
        day = int(match.group(order[2])) if order[2] else 1
        try:
            return date(year, month, day)
        except ValueError as exc:
            raise DateParseError(f"非法日期 {text!r}: {exc}") from exc
    if YEAR_PATTERN.match(text):
        return date(int(text), 1, 1)
    raise DateParseError(
        f"不支持的日期写法 {text!r}；支持 YYYY-MM-DD / YYYY/MM/DD / "
        "YYYY-MM / YYYY / YYYY年M月D日 / ISO datetime"
    )


def is_valid_past_date(raw: str, reference: date) -> tuple[bool, str]:
    """确认日期必须可解析且不晚于运行参考日，返回 (ok, iso_or_empty)。"""
    text = normalize_whitespace(raw)
    if not text:
        return False, ""
    try:
        parsed = parse_date(text)
    except DateParseError:
        return False, ""
    if parsed > reference:
        return False, ""
    return True, parsed.isoformat()


def valid_date_iso(raw: str) -> str:
    """可解析则返回 ISO 日期串，否则返回空串（不抛错，供渲染用）。"""
    try:
        return parse_date(raw).isoformat()
    except DateParseError:
        return ""


# ---------------------------------------------------------------------------
# 5. 逐条意见闭环状态机
# ---------------------------------------------------------------------------


def is_terminal(state: str) -> bool:
    return state in TERMINAL_STATES


def transition(state: str, action: str) -> str:
    """执行一次状态迁移；终态拒动作、非法迁移抛 StateTransitionError。"""
    if state not in COMMENT_STATUSES:
        raise StateTransitionError(f"未知状态 {state!r}")
    if is_terminal(state):
        raise StateTransitionError(
            f"状态 {state!r} 为终态，拒绝动作 {action!r}")
    key = (state, action)
    if key not in TRANSITIONS:
        raise StateTransitionError(
            f"非法状态迁移 {state!r} --{action!r}-->（允许 {STATE_ACTIONS}）")
    return TRANSITIONS[key]


def replay_transitions(actions: Sequence[str],
                       start: str = INITIAL_STATUS) -> tuple[str, list[dict[str, Any]]]:
    """从初始态重放动作历史，返回 (终态, 逐步迁移日志)。"""
    state = start
    log: list[dict[str, Any]] = []
    for index, action in enumerate(actions, 1):
        nxt = transition(state, action)
        log.append({"seq": index, "from": state, "action": action, "to": nxt})
        state = nxt
    return state, log


def replay_comment(comment: ReviewComment) -> dict[str, Any]:
    """重放单条意见的动作历史，给出与声明 status 是否一致的结构化结果。"""
    log: list[dict[str, Any]] = []
    error = ""
    try:
        final, log = replay_transitions(comment.transitions,
                                        start=INITIAL_STATUS)
    except StateTransitionError as exc:
        final = ""
        error = str(exc)
    declared = comment.status
    consistent = (error == "" and final == declared)
    return {
        "comment_id": comment.id,
        "start": INITIAL_STATUS,
        "transitions": list(comment.transitions),
        "replayed_final": final,
        "declared_status": declared,
        "consistent": consistent,
        "terminal_reached": final == TERMINAL_STATUS,
        "error": error,
        "log": log,
    }


def terminal_rejects_action(action: str) -> bool:
    """终态对任意动作都应拒绝；返回是否确实被拒绝（用异常判定）。"""
    try:
        transition(TERMINAL_STATUS, action)
    except StateTransitionError:
        return True
    return False


# ---------------------------------------------------------------------------
# 6. 矛盾根源的导师确认标记（缺失即未闭环）
# ---------------------------------------------------------------------------


def confirmation_status(root: ContradictionRoot,
                        reference: date) -> dict[str, Any]:
    """判定导师对某矛盾根源的理解确认是否闭环。

    闭环要求三者齐全：confirmed 为真、确认人非空、确认日期可解析且不晚于
    运行参考日。任一缺失都会列入 reasons，并标记 complete=False。
    """
    reasons: list[str] = []
    if not bool(root.confirmed):
        reasons.append(CONFIRMATION_REASON_FALSE)
    approver = normalize_whitespace(root.confirmed_by)
    if not approver:
        reasons.append(CONFIRMATION_REASON_NO_APPROVER)
    raw_date = normalize_whitespace(root.confirmed_at)
    iso = ""
    if not raw_date:
        reasons.append(CONFIRMATION_REASON_NO_DATE)
    else:
        try:
            parsed = parse_date(raw_date)
        except DateParseError:
            reasons.append(CONFIRMATION_REASON_BAD_DATE)
        else:
            iso = parsed.isoformat()
            if parsed > reference:
                reasons.append(CONFIRMATION_REASON_FUTURE_DATE)
    return {
        "root_id": root.root_id,
        "contradiction_id": normalize_id(root.contradiction_id),
        "complete": not reasons,
        "confirmed": bool(root.confirmed),
        "confirmed_by": approver,
        "confirmed_at": iso,
        "reasons": list(reasons),
    }


def is_root_resolved(root: ContradictionRoot, reference: date) -> bool:
    return confirmation_status(root, reference)["complete"]


def detect_unresolved_roots(roots: Sequence[ContradictionRoot],
                            reference: date) -> list[ContradictionRoot]:
    """返回确认未闭环（即未解决）的矛盾根源条目。"""
    return [r for r in roots if not is_root_resolved(r, reference)]


def collect_confirmation_statuses(roots: Sequence[ContradictionRoot],
                                  reference: date) -> list[dict[str, Any]]:
    return [confirmation_status(r, reference) for r in roots]


# ---------------------------------------------------------------------------
# 7. Schema 校验（返回全部问题，不遇错即停）
# ---------------------------------------------------------------------------


def validate_comment_schema(comment: ReviewComment, *, index: int,
                            reference: date,
                            min_comment_chars: int,
                            min_suggestion_chars: int) -> list[SchemaIssue]:
    path = f"review_comments[{index}]"
    issues: list[SchemaIssue] = []
    if not comment.id.strip():
        issues.append(SchemaIssue(f"{path}.id", "评审意见编号为空"))
    elif not IDENTIFIER_PATTERN.match(comment.id.strip()):
        issues.append(SchemaIssue(f"{path}.id",
                                  f"编号 {comment.id!r} 含非法字符"))
    if comment.severity not in SEVERITY_LEVELS:
        issues.append(SchemaIssue(
            f"{path}.severity",
            f"严重度 {comment.severity!r} 不在 {list(SEVERITY_LEVELS)}"))
    if comment.status not in COMMENT_STATUSES:
        issues.append(SchemaIssue(
            f"{path}.status",
            f"状态 {comment.status!r} 不在 {list(COMMENT_STATUSES)}"))
    if not comment.section.strip():
        issues.append(SchemaIssue(f"{path}.section", "所属章节为空"))
    if len(comment.comment.strip()) < min_comment_chars:
        issues.append(SchemaIssue(
            f"{path}.comment",
            f"意见正文少于 {min_comment_chars} 字符（不得由程序代写）"))
    if len(comment.suggestion.strip()) < min_suggestion_chars:
        issues.append(SchemaIssue(
            f"{path}.suggestion",
            f"修改建议少于 {min_suggestion_chars} 字符"))
    if not comment.reviewer.strip():
        issues.append(SchemaIssue(f"{path}.reviewer", "审阅人为空"))
    if not comment.date.strip():
        issues.append(SchemaIssue(f"{path}.date", "评审日期为空"))
    else:
        try:
            when = parse_date(comment.date)
            if when > reference:
                issues.append(SchemaIssue(
                    f"{path}.date",
                    f"评审日期 {when.isoformat()} 晚于运行参考日 "
                    f"{reference.isoformat()}"))
        except DateParseError as exc:
            issues.append(SchemaIssue(f"{path}.date", str(exc)))
    for action in comment.transitions:
        if action not in STATE_ACTIONS:
            issues.append(SchemaIssue(
                f"{path}.transitions", f"未知闭环动作 {action!r}"))
    replay = replay_comment(comment)
    if replay["error"]:
        issues.append(SchemaIssue(f"{path}.transitions", replay["error"]))
    elif not replay["consistent"]:
        issues.append(SchemaIssue(
            f"{path}.status",
            f"声明状态 {comment.status!r} 与动作历史重放终态 "
            f"{replay['replayed_final']!r} 不一致"))
    return issues


def validate_root_schema(root: ContradictionRoot, *, index: int) -> list[SchemaIssue]:
    path = f"contradiction_roots[{index}]"
    issues: list[SchemaIssue] = []
    if not root.root_id.strip():
        issues.append(SchemaIssue(f"{path}.root_id", "矛盾根源条目编号为空"))
    if not root.contradiction_id.strip():
        issues.append(SchemaIssue(
            f"{path}.contradiction_id", "矛盾 id 为空（无法映射 075 议程）"))
    if not root.description.strip():
        issues.append(SchemaIssue(f"{path}.description", "矛盾描述为空"))
    if len(root.understanding.strip()) < DEFAULT_MIN_UNDERSTANDING_CHARS:
        issues.append(SchemaIssue(
            f"{path}.understanding",
            "对矛盾根源的理解说明过短（导师确认标记不能凭空生成）"))
    return issues


def validate_bindings(comments: Sequence[ReviewComment],
                      roots: Sequence[ContradictionRoot],
                      sections: Sequence[str],
                      citations: Sequence[str]) -> list[SchemaIssue]:
    """意见与章节 / 文献引用的绑定校验：引用必须落在声明清单内。"""
    issues: list[SchemaIssue] = []
    section_set = {normalize_whitespace(s) for s in sections}
    citation_set = {normalize_whitespace(c) for c in citations}
    for i, comment in enumerate(comments):
        if normalize_whitespace(comment.section) not in section_set:
            issues.append(SchemaIssue(
                f"review_comments[{i}].section",
                f"章节 {comment.section!r} 不在声明章节清单"))
        for ref in comment.citation_refs:
            if normalize_whitespace(ref) not in citation_set:
                issues.append(SchemaIssue(
                    f"review_comments[{i}].citation_refs",
                    f"文献引用 {ref!r} 不在声明文献清单"))
    for j, root in enumerate(roots):
        if root.source_section and \
                normalize_whitespace(root.source_section) not in section_set:
            issues.append(SchemaIssue(
                f"contradiction_roots[{j}].source_section",
                f"来源章节 {root.source_section!r} 不在声明章节清单"))
        for ref in root.related_citations:
            if normalize_whitespace(ref) not in citation_set:
                issues.append(SchemaIssue(
                    f"contradiction_roots[{j}].related_citations",
                    f"关联文献 {ref!r} 不在声明文献清单"))
    return issues


def validate_session(session: ReviewSession, *, reference: date,
                     min_comment_chars: int,
                     min_suggestion_chars: int) -> list[SchemaIssue]:
    """汇总 schema + 绑定 + 唯一性校验，返回全部问题。"""
    issues: list[SchemaIssue] = []
    if not session.session_id.strip():
        issues.append(SchemaIssue("session.session_id", "审阅会话编号为空"))
    if not session.reviewer.strip():
        issues.append(SchemaIssue("session.reviewer", "审阅人为空"))
    if not session.review_date.strip():
        issues.append(SchemaIssue("session.review_date", "审阅日期为空"))
    else:
        try:
            when = parse_date(session.review_date)
            if when > reference:
                issues.append(SchemaIssue(
                    "session.review_date",
                    f"审阅日期 {when.isoformat()} 晚于运行参考日"))
        except DateParseError as exc:
            issues.append(SchemaIssue("session.review_date", str(exc)))
    if not session.sections:
        issues.append(SchemaIssue("session.sections", "声明章节清单为空"))
    if not session.citations:
        issues.append(SchemaIssue("session.citations", "声明文献清单为空"))
    if not session.comments:
        issues.append(SchemaIssue("session.comments", "评审意见清单为空"))
    if not session.roots:
        issues.append(SchemaIssue("session.roots", "矛盾根源清单为空"))

    comment_ids = [c.identity_key for c in session.comments]
    seen_comments: set[str] = set()
    for key in comment_ids:
        if key in seen_comments:
            issues.append(SchemaIssue("session.comments",
                                      f"评审意见编号重复 {key!r}"))
        seen_comments.add(key)

    contradiction_ids = [r.identity_key for r in session.roots]
    seen_contradictions: set[str] = set()
    for key in contradiction_ids:
        if key in seen_contradictions:
            issues.append(SchemaIssue(
                "session.roots",
                f"矛盾 id 重复 {key!r}（议程映射需唯一来源）"))
        seen_contradictions.add(key)

    for i, comment in enumerate(session.comments):
        issues.extend(validate_comment_schema(
            comment, index=i, reference=reference,
            min_comment_chars=min_comment_chars,
            min_suggestion_chars=min_suggestion_chars))
    for j, root in enumerate(session.roots):
        issues.extend(validate_root_schema(root, index=j))
    issues.extend(validate_bindings(
        session.comments, session.roots,
        session.sections, session.citations))
    return issues


# ---------------------------------------------------------------------------
# 8. 严重度分类统计、未闭环检测与完整性评分
# ---------------------------------------------------------------------------


def unclosed_comments(comments: Sequence[ReviewComment]) -> list[ReviewComment]:
    return [c for c in comments if not c.is_closed]


def count_unclosed(comments: Sequence[ReviewComment]) -> int:
    return sum(1 for c in comments if not c.is_closed)


def severity_statistics(comments: Sequence[ReviewComment]) -> dict[str, Any]:
    """按严重度、按状态分类计数，并统计未闭环意见。"""
    by_severity = {level: 0 for level in SEVERITY_LEVELS}
    by_status = {status: 0 for status in COMMENT_STATUSES}
    weight_sum = 0.0
    for comment in comments:
        if comment.severity in by_severity:
            by_severity[comment.severity] += 1
        if comment.status in by_status:
            by_status[comment.status] += 1
        weight_sum += comment.severity_weight
    return {
        "by_severity": by_severity,
        "by_status": by_status,
        "comment_count": len(comments),
        "unclosed_comment_count": count_unclosed(comments),
        "severity_weight_sum": round(weight_sum, 6),
    }


def severity_load(comments: Sequence[ReviewComment]) -> float:
    """严重度负载：权重和经 log1p 饱和后除以「全为 blocker」的参考上限。

    参考上限取 4.0*len(comments)（全部为 blocker 时的权重和），用 log1p
    做饱和以抑制条目数线性放大；结果裁剪到 [0,1] 并四舍五入到 6 位。
    这是可复算的负载指标，不代表任何学术结论。
    """
    if not comments:
        return 0.0
    total = sum(c.severity_weight for c in comments)
    ceiling = 4.0 * len(comments)
    saturation = math.log1p(total) / math.log1p(ceiling)
    return round(min(1.0, max(0.0, saturation)), 6)


def review_completeness(comments: Sequence[ReviewComment],
                        roots: Sequence[ContradictionRoot],
                        reference: date) -> dict[str, Any]:
    """可复算的审阅完整性评分：意见闭环比例与矛盾根源确认比例各占 0.5。"""
    n = len(comments)
    resolved = sum(1 for c in comments if c.is_closed)
    rn = len(roots)
    confirmed = sum(1 for r in roots if is_root_resolved(r, reference))
    resolved_ratio = resolved / n if n else 0.0
    confirmed_ratio = confirmed / rn if rn else 0.0
    score = round(0.5 * resolved_ratio + 0.5 * confirmed_ratio, 6)
    return {
        "comment_count": n,
        "resolved_comment_count": resolved,
        "root_count": rn,
        "confirmed_root_count": confirmed,
        "resolved_ratio": round(resolved_ratio, 6),
        "confirmed_ratio": round(confirmed_ratio, 6),
        "completeness_score": score,
    }


def build_review_stats(session: ReviewSession,
                       reference: date) -> ReviewStats:
    """把会话真实计算成 ReviewStats 数据模型。"""
    sev = severity_statistics(session.comments)
    comp = review_completeness(session.comments, session.roots, reference)
    return ReviewStats(
        comment_count=sev["comment_count"],
        by_severity=sev["by_severity"],
        by_status=sev["by_status"],
        unclosed_comment_count=sev["unclosed_comment_count"],
        root_count=comp["root_count"],
        confirmed_root_count=comp["confirmed_root_count"],
        unresolved_root_count=comp["root_count"] - comp["confirmed_root_count"],
        agenda_count=len(session.agenda_items),
        resolved_ratio=comp["resolved_ratio"],
        confirmed_ratio=comp["confirmed_ratio"],
        completeness_score=comp["completeness_score"],
    )


# ---------------------------------------------------------------------------
# 9. 未解决矛盾 -> 075 讨论议程映射 / 去重 / 守恒
# ---------------------------------------------------------------------------


def comments_for_root(root: ContradictionRoot,
                      comments: Sequence[ReviewComment]) -> list[ReviewComment]:
    """按文献引用交集确定与某矛盾根源相关的评审意见。"""
    refs = {normalize_whitespace(x) for x in root.related_citations}
    if not refs:
        return []
    linked: list[ReviewComment] = []
    for comment in comments:
        c_refs = {normalize_whitespace(x) for x in comment.citation_refs}
        if refs & c_refs:
            linked.append(comment)
    return linked


def priority_for_root(root: ContradictionRoot,
                      comments: Sequence[ReviewComment]) -> str:
    """由相关意见的最高严重度确定性推出议程优先级；无绑定意见用默认级。"""
    linked = comments_for_root(root, comments)
    candidates = [SEVERITY_TO_PRIORITY[c.severity]
                  for c in linked if c.severity in SEVERITY_TO_PRIORITY]
    if not candidates:
        return DEFAULT_PRIORITY
    return min(candidates, key=lambda p: PRIORITY_LEVELS.index(p))


def agenda_rationale(root: ContradictionRoot,
                     status: Mapping[str, Any],
                     linked: Sequence[ReviewComment]) -> str:
    """由输入字段拼出议程理由：不生成结论，只登记未闭环原因与关联意见数。"""
    reasons = "、".join(status.get("reasons", []))
    unclosed_linked = sum(1 for c in linked if not c.is_closed)
    return (f"矛盾根源 {normalize_id(root.contradiction_id)} 的导师理解确认未闭环"
            f"（{reasons or '无'}）；关联评审意见 {len(linked)} 条，"
            f"其中未闭环 {unclosed_linked} 条；按验收要求进入 075 讨论议程")


def build_agenda_items(unresolved: Sequence[ContradictionRoot],
                       comments: Sequence[ReviewComment],
                       reference: date,
                       created_at: str) -> list[AgendaItem]:
    """把每个未解决矛盾映射为一个 075 议程项（议程项编号 / 来源矛盾 ID / 优先级）。"""
    items: list[AgendaItem] = []
    for root in unresolved:
        linked = comments_for_root(root, comments)
        status = confirmation_status(root, reference)
        did = normalize_id(root.contradiction_id)
        title = normalize_whitespace(root.description)
        norm = normalize_title(title) if title else normalize_id(did)
        agenda_id = f"{AGENDA_ID_PREFIX}-{fingerprint_id(did, norm)[:10]}"
        items.append(AgendaItem(
            agenda_id=agenda_id,
            source_contradiction_id=did,
            source_contradiction_ids=[did],
            priority=priority_for_root(root, comments),
            title=title or did,
            rationale=agenda_rationale(root, status, linked),
            linked_comment_ids=[c.id for c in linked],
            created_at=created_at,
            dedup_key=norm,
        ))
    return items


def merge_agenda_items(target: AgendaItem, extra: AgendaItem) -> AgendaItem:
    """把 extra 合并进 target：来源 id / 关联意见去重、优先级取更高者。"""
    sources = list(target.source_contradiction_ids)
    for sid in extra.source_contradiction_ids:
        if sid not in sources:
            sources.append(sid)
    target.source_contradiction_ids = sources
    linked = list(target.linked_comment_ids)
    for cid in extra.linked_comment_ids:
        if cid not in linked:
            linked.append(cid)
    target.linked_comment_ids = linked
    if PRIORITY_LEVELS.index(extra.priority) < \
            PRIORITY_LEVELS.index(target.priority):
        target.priority = extra.priority
    return target


def deduplicate_agenda(items: Sequence[AgendaItem],
                       threshold: float = DEFAULT_AGENDA_SIMILARITY
                       ) -> tuple[list[AgendaItem], list[dict[str, Any]]]:
    """议程项去重：先按来源矛盾 id 精确判重，再按标题指纹 Jaro-Winkler 模糊判重。

    合并时保留全部来源 id，使守恒校验仍能覆盖每个未解决矛盾。返回
    (保留项, 丢弃记录)。
    """
    kept: list[AgendaItem] = []
    removed: list[dict[str, Any]] = []
    exact_seen: dict[str, int] = {}
    for source in items:
        # 在副本上工作：去重合并会修改来源 id 列表，绝不能污染调用方持有的
        # 议程项对象（否则后续守恒校验会读到被合并过的脏数据）。
        item = AgendaItem.from_dict(source.to_dict())
        sid = normalize_id(item.source_contradiction_id)
        if sid and sid in exact_seen:
            target = kept[exact_seen[sid]]
            merge_agenda_items(target, item)
            removed.append({
                "agenda_id": item.agenda_id,
                "reason": "duplicate_source_id",
                "merged_into": target.agenda_id,
                "source_contradiction_id": sid,
            })
            continue
        fuzzy_hit: tuple[int, float] | None = None
        for k, existing in enumerate(kept):
            sim = jaro_winkler(item.dedup_key, existing.dedup_key)
            if sim >= threshold:
                fuzzy_hit = (k, sim)
                break
        if fuzzy_hit is not None:
            k, sim = fuzzy_hit
            target = kept[k]
            merge_agenda_items(target, item)
            removed.append({
                "agenda_id": item.agenda_id,
                "reason": "fuzzy_duplicate",
                "merged_into": target.agenda_id,
                "similarity": round(sim, 6),
            })
            continue
        if sid:
            exact_seen[sid] = len(kept)
        kept.append(item)
    return kept, removed


def agenda_conservation(unresolved_ids: Sequence[str],
                        agenda_items: Sequence[AgendaItem],
                        removed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """议程守恒：每个未解决矛盾 id 都被至少一个议程项覆盖，且无凭空多出。

    dedup 允许减少「项数」，但必须扩充被合并项的 source_contradiction_ids，
    因此覆盖集合应恒等于未解决矛盾 id 集合。
    """
    expected = {normalize_id(x) for x in unresolved_ids}
    covered: set[str] = set()
    for item in agenda_items:
        covered.update(item.covers)
    missing = sorted(expected - covered)
    extra = sorted(covered - expected)
    return {
        "target_step": AGENDA_TARGET_STEP,
        "expected_count": len(expected),
        "produced_item_count": len(agenda_items),
        "covered_count": len(covered),
        "dedup_removed": len(removed),
        "missing": missing,
        "extra": extra,
        "conserved": (not missing and not extra and expected == covered),
    }


def unresolved_ids_of(unresolved: Sequence[ContradictionRoot]) -> list[str]:
    return [normalize_id(r.contradiction_id) for r in unresolved]


# ---------------------------------------------------------------------------
# 10. 配置与输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    return {
        "reference_date": str(ctx.config_value(
            "reference_date", DEFAULT_REFERENCE_DATE)),
        "min_comment_chars": int(ctx.config_value(
            "min_comment_chars", DEFAULT_MIN_COMMENT_CHARS)),
        "min_suggestion_chars": int(ctx.config_value(
            "min_suggestion_chars", DEFAULT_MIN_SUGGESTION_CHARS)),
        "agenda_similarity": float(ctx.config_value(
            "agenda_similarity", DEFAULT_AGENDA_SIMILARITY)),
        "agenda_target_step": AGENDA_TARGET_STEP,
        "severity_levels": list(SEVERITY_LEVELS),
        "comment_statuses": list(COMMENT_STATUSES),
        "transitions": {f"{a}->{b}": c for (a, b), c in TRANSITIONS.items()},
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    raw = str(config.get("reference_date", "")).strip()
    return parse_date(raw) if raw else date.today()


def load_payload(ctx: Any) -> ReviewSession:
    """装载 025_input.json；缺文件由 ctx.require_input 抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise MissingInputError("025_input.json 顶层必须是对象")
    raw_comments = payload.get("review_comments", [])
    raw_roots = payload.get("contradiction_roots", [])
    if not isinstance(raw_comments, list):
        raise ReviewSchemaError("review_comments 必须是数组")
    if not isinstance(raw_roots, list):
        raise ContradictionError("contradiction_roots 必须是数组")
    sections = payload.get("sections", [])
    citations = payload.get("citations", [])
    if isinstance(sections, str):
        sections = [x.strip() for x in sections.split(",") if x.strip()]
    if isinstance(citations, str):
        citations = [x.strip() for x in citations.split(",") if x.strip()]
    session_info = payload.get("session", {})
    if not isinstance(session_info, Mapping):
        raise ReviewSchemaError("session 必须是对象")
    comments = [ReviewComment.from_dict(x) if isinstance(x, Mapping)
                else ReviewComment(id=str(x)) for x in raw_comments]
    roots = [ContradictionRoot.from_dict(x) if isinstance(x, Mapping)
             else ContradictionRoot(root_id=str(x)) for x in raw_roots]
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return ReviewSession(
        session_id=normalize_whitespace(session_info.get("session_id", "")),
        reviewer=normalize_whitespace(session_info.get("reviewer", "")),
        review_date=normalize_whitespace(session_info.get("review_date", "")),
        review_draft_ref=normalize_whitespace(
            session_info.get("review_draft_ref", "")),
        sections=[normalize_whitespace(x) for x in sections],
        citations=[normalize_whitespace(x) for x in citations],
        comments=comments,
        roots=roots,
        data_origin=origin,
        notice=normalize_whitespace(payload.get("notice", "")),
        synthetic=bool(payload.get("synthetic", False)),
    )


def collect_upstream(ctx: Any) -> list[int]:
    """可选读取 019-024 上游产物，存在则纳入数据血缘，缺失不算失败。"""
    used: list[int] = []
    for num in range(19, 25):
        view = ctx.upstream(num, optional=True)
        if view is not None:
            used.append(num)
    return used


# ---------------------------------------------------------------------------
# 11. 产物渲染（多格式：Markdown / JSON / CSV / JSONL / HTML）
# ---------------------------------------------------------------------------


def render_comment_rows(comments: Sequence[ReviewComment]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for comment in comments:
        rows.append({
            "id": comment.id,
            "severity": comment.severity,
            "section": comment.section,
            "comment": comment.comment,
            "suggestion": comment.suggestion,
            "status": comment.status,
            "reviewer": comment.reviewer,
            "date": comment.date,
            "citation_refs": ", ".join(comment.citation_refs),
            "transitions": ", ".join(comment.transitions),
            "is_closed": comment.is_closed,
        })
    return rows


def render_root_rows(roots: Sequence[ContradictionRoot],
                     reference: date) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for root in roots:
        status = confirmation_status(root, reference)
        rows.append({
            "root_id": root.root_id,
            "contradiction_id": root.contradiction_id,
            "description": root.description,
            "understanding": root.understanding,
            "confirmed": root.confirmed,
            "confirmed_by": status["confirmed_by"],
            "confirmed_at": status["confirmed_at"],
            "confirmation_complete": status["complete"],
            "confirmation_reasons": "; ".join(status["reasons"]),
            "related_citations": ", ".join(root.related_citations),
            "source_section": root.source_section,
        })
    return rows


def render_agenda_rows(items: Sequence[AgendaItem]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        rows.append({
            "agenda_id": item.agenda_id,
            "source_contradiction_id": item.source_contradiction_id,
            "source_contradiction_ids": ", ".join(item.source_contradiction_ids),
            "priority": item.priority,
            "title": item.title,
            "rationale": item.rationale,
            "linked_comment_ids": ", ".join(item.linked_comment_ids),
            "created_at": item.created_at,
        })
    return rows


def render_transition_records(
        comments: Sequence[ReviewComment]) -> list[dict[str, Any]]:
    """每条意见一行，记录状态机重放结果，供 JSONL 落盘与逐条闭环追溯。"""
    return [replay_comment(c) for c in comments]


def render_verification(
        session: ReviewSession,
        issues: Sequence[SchemaIssue],
        statuses: Sequence[Mapping[str, Any]],
        replays: Sequence[Mapping[str, Any]],
        conservation: Mapping[str, Any],
        removed: Sequence[Mapping[str, Any]],
        stats: ReviewStats,
        upstream_used: Sequence[int],
        reference: date) -> dict[str, Any]:
    """结构化核验记录：不写结论，只登记校验明细与可复算计数。"""
    return {
        "step": STEP_NUM,
        "requires_human": True,
        "reference_date": reference.isoformat(),
        "data_origin": session.data_origin,
        "synthetic": session.synthetic,
        "notice": session.notice,
        "schema_issues": [i.to_dict() for i in issues],
        "schema_error_count": sum(1 for i in issues if i.severity == "error"),
        "confirmation_statuses": [dict(s) for s in statuses],
        "state_replays": [dict(r) for r in replays],
        "state_replay_consistent": all(r["consistent"] for r in replays),
        "agenda_conservation": dict(conservation),
        "agenda_dedup_removed": [dict(r) for r in removed],
        "severity_load": severity_load(session.comments),
        "statistics": stats.to_dict(),
        "upstream_steps_present": list(upstream_used),
        "statement": "程序仅做记录与校验；导师评审与矛盾根源理解确认由人工给出，"
                     "确认标记缺失即未闭环，未解决矛盾进入 075 讨论议程",
    }


def render_markdown(session: ReviewSession,
                    stats: ReviewStats,
                    issues: Sequence[SchemaIssue],
                    statuses: Sequence[Mapping[str, Any]],
                    replays: Sequence[Mapping[str, Any]],
                    conservation: Mapping[str, Any],
                    removed: Sequence[Mapping[str, Any]],
                    checks: Sequence[Check],
                    config: Mapping[str, Any],
                    reference: date) -> str:
    """主产物 025_review_notes.md：只渲染真实字段，不生成结论性文字。"""
    lines: list[str] = []
    lines.append("# 025 导师审阅综述记录（评审意见 + 矛盾根源确认 + 075 议程）")
    lines.append("")
    lines.append(f"- 会话编号：{session.session_id or '（未提供）'}")
    lines.append(f"- 审阅人：{session.reviewer or '（未提供）'}")
    lines.append(f"- 审阅日期：{session.review_date or '（未提供）'}")
    lines.append(f"- 被审综述稿引用：{session.review_draft_ref or '（未提供）'}")
    lines.append(f"- 判定参考日期：{reference.isoformat()}")
    lines.append(f"- 数据来源：{session.data_origin}")
    lines.append(f"- 是否需要人工参与：是（requires_human=True，程序不代替导师评审）")
    if session.notice:
        lines.append(f"- 数据声明：{session.notice}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append("")
    lines.append("> 本文件由程序渲染。评审意见、矛盾根源描述、导师确认标记、"
                 "确认人、日期均来自输入材料；程序只做结构化、状态机校验、"
                 "议程映射与验收，不代写评审意见，不把格式校验说成学术判断。")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")

    lines.append("## 1. 声明的章节清单与文献清单")
    lines.append("")
    lines.append("**章节清单**：" + ", ".join(session.sections))
    lines.append("")
    lines.append("**文献清单**：" + ", ".join(session.citations))
    lines.append("")

    lines.append("## 2. 导师评审意见（逐条，含闭环状态）")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "严重度", "章节", "意见", "建议", "状态", "审阅人", "日期",
         "文献引用", "闭环动作历史"],
        [[c.id, c.severity, c.section, c.comment, c.suggestion, c.status,
          c.reviewer, c.date, ", ".join(c.citation_refs),
          ", ".join(c.transitions) or "（无）"]
         for c in session.comments],
    ))
    lines.append(f"共 {len(session.comments)} 条意见；未闭环 "
                 f"{stats.unclosed_comment_count} 条。")
    lines.append("")

    lines.append("## 3. 闭环状态机重放（pending→acknowledged→resolved，终态拒动作）")
    lines.append("")
    lines.append(io.markdown_table(
        ["意见编号", "起点", "动作历史", "重放终态", "声明状态", "一致", "错误"],
        [[r["comment_id"], r["start"],
          ", ".join(r["transitions"]) or "（无）",
          r["replayed_final"] or "（异常）", r["declared_status"],
          "是" if r["consistent"] else "否", r["error"] or "无"]
         for r in replays],
    ))
    lines.append("")

    lines.append("## 4. 矛盾根源条目与导师理解确认标记")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目编号", "矛盾 ID", "矛盾描述", "根源理解", "confirmed", "确认人",
         "确认日期", "闭环", "未闭环原因"],
        [[r.root_id, r.contradiction_id, r.description, r.understanding,
          "是" if r.confirmed else "否", r.confirmed_by,
          r.confirmed_at or "（空）",
          "是" if s["complete"] else "否",
          "、".join(s["reasons"]) or "无"]
         for r, s in zip(session.roots, statuses)],
    ))
    lines.append("> 闭环要求 confirmed 为真、确认人非空、确认日期有效且不晚于"
                 "参考日；三者缺一即未闭环，并进入第 6 节 075 讨论议程。")
    lines.append("")

    lines.append("## 5. 严重度分类统计与完整性评分")
    lines.append("")
    lines.append(io.markdown_table(
        ["严重度", "意见数"],
        [[level, stats.by_severity.get(level, 0)] for level in SEVERITY_LEVELS],
    ))
    lines.append(io.markdown_table(
        ["状态", "意见数"],
        [[status, stats.by_status.get(status, 0)]
         for status in COMMENT_STATUSES],
    ))
    lines.append(f"- 意见总数：{stats.comment_count}；未闭环："
                 f"{stats.unclosed_comment_count}")
    lines.append(f"- 矛盾根源总数：{stats.root_count}；已确认："
                 f"{stats.confirmed_root_count}；未解决："
                 f"{stats.unresolved_root_count}")
    lines.append(f"- 意见闭环比例：{stats.resolved_ratio:.4f}；"
                 f"矛盾根源确认比例：{stats.confirmed_ratio:.4f}")
    lines.append(f"- 审阅完整性评分（0.5*闭环比例 + 0.5*确认比例）："
                 f"{stats.completeness_score:.4f}")
    lines.append("")

    lines.append("## 6. 未解决矛盾 -> 075 讨论议程映射表")
    lines.append("")
    if session.agenda_items:
        lines.append(io.markdown_table(
            ["议程项编号", "来源矛盾 ID", "覆盖来源 ID", "优先级", "标题",
             "关联意见", "理由"],
            [[a.agenda_id, a.source_contradiction_id,
              ", ".join(a.source_contradiction_ids), a.priority, a.title,
              ", ".join(a.linked_comment_ids) or "（无）", a.rationale]
             for a in session.agenda_items],
        ))
    else:
        lines.append("（本次无未解决矛盾，未产生 075 议程项）")
    lines.append("")
    lines.append("**议程项去重与守恒**：")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["目标步骤", conservation.get("target_step", AGENDA_TARGET_STEP)],
         ["未解决矛盾数", conservation.get("expected_count", 0)],
         ["议程项数（去重后）", conservation.get("produced_item_count", 0)],
         ["覆盖来源数", conservation.get("covered_count", 0)],
         ["去重合并数", conservation.get("dedup_removed", 0)],
         ["缺失覆盖", ", ".join(conservation.get("missing", [])) or "无"],
         ["多余覆盖", ", ".join(conservation.get("extra", [])) or "无"],
         ["守恒成立", "是" if conservation.get("conserved") else "否"]],
    ))
    if removed:
        lines.append("**去重丢弃记录**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["议程项", "原因", "并入", "相似度"],
            [[r.get("agenda_id", ""), r.get("reason", ""),
              r.get("merged_into", ""), r.get("similarity", "")]
             for r in removed],
        ))
    lines.append("")

    lines.append("## 7. Schema / 绑定校验结果")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无校验问题（评审意见 schema、章节/文献绑定、状态机重放、"
                     "矛盾 id 唯一性均通过）。")
    lines.append("")

    lines.append("## 8. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")

    lines.append("## 9. 严重度与状态枚举说明")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别", "取值", "含义"],
        [["严重度", "blocker", "阻断性意见，须优先处理"],
         ["严重度", "major", "重要意见"],
         ["严重度", "minor", "次要意见"],
         ["严重度", "suggestion", "建议性意见"],
         ["状态", "pending", "待处理（初始态）"],
         ["状态", "acknowledged", "已确认收到"],
         ["状态", "resolved", "已解决（终态，拒动作）"],
         ["优先级", "P1/P2/P3/P4", "由相关意见最高严重度确定性映射"]],
    ))
    lines.append("")
    return "\n".join(lines)


def render_html(session: ReviewSession,
                stats: ReviewStats,
                checks: Sequence[Check],
                conservation: Mapping[str, Any],
                reference: date) -> str:
    """HTML 渲染（多格式之一）：真实字段生成合法 HTML 表格。"""
    esc = html_escape
    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append("<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">")
    parts.append("<title>025 导师审阅记录</title></head><body>")
    parts.append(f"<h1>025 导师审阅综述记录</h1>")
    parts.append(f"<p>会话：{esc(session.session_id)} ｜ 审阅人："
                 f"{esc(session.reviewer)} ｜ 参考日期："
                 f"{esc(reference.isoformat())} ｜ 数据来源："
                 f"{esc(session.data_origin)}</p>")
    parts.append(f"<p>requires_human=True；本页仅为结构化记录，不替代导师评审。</p>")
    parts.append("<h2>评审意见</h2>")
    parts.append("<table border=\"1\"><tr><th>编号</th><th>严重度</th>"
                 "<th>章节</th><th>状态</th><th>审阅人</th><th>日期</th></tr>")
    for c in session.comments:
        parts.append("<tr>" + "".join(
            f"<td>{esc(str(v))}</td>"
            for v in (c.id, c.severity, c.section, c.status,
                      c.reviewer, c.date)) + "</tr>")
    parts.append("</table>")
    parts.append("<h2>075 讨论议程</h2>")
    parts.append("<table border=\"1\"><tr><th>议程项</th><th>来源矛盾</th>"
                 "<th>优先级</th><th>守恒成立</th></tr>")
    for a in session.agenda_items:
        parts.append("<tr>" + "".join(
            f"<td>{esc(str(v))}</td>"
            for v in (a.agenda_id, a.source_contradiction_id, a.priority,
                      conservation.get("conserved", False))) + "</tr>")
    parts.append("</table>")
    parts.append(f"<p>意见 {stats.comment_count} 条，未闭环 "
                 f"{stats.unclosed_comment_count} 条；矛盾根源 "
                 f"{stats.root_count} 个，未解决 "
                 f"{stats.unresolved_root_count} 个；议程项 "
                 f"{stats.agenda_count} 个。</p>")
    parts.append("<h2>验收断言</h2><ul>")
    for c in checks:
        parts.append(f"<li>{esc(c.name)}：{'通过' if c.passed else '未通过'}"
                     f" — {esc(c.detail)}</li>")
    parts.append("</ul></body></html>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测：≥40 个用例，含已知参考值，不依赖外部文件/网络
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


def _raises(fn: Any, exc_type: type[BaseException]) -> bool:
    try:
        fn()
    except exc_type:
        return True
    return False


def self_test() -> list[dict[str, Any]]:
    """确定性用例集合；覆盖本模块全部关键算法，含已知参考值断言。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("severity_levels_len", len(SEVERITY_LEVELS), 4))
    cases.append(_case("statuses_tuple",
                       COMMENT_STATUSES, ("pending", "acknowledged", "resolved")))

    # --- 文本规范化 / 相似度（含已知参考值） ---
    cases.append(_case("normalize_ws",
                       normalize_whitespace("  a \t b\n c  "), "a b c"))
    cases.append(_case("fold_unicode",
                       fold_unicode("Café"), "Cafe"))
    cases.append(_case("normalize_title_stable",
                       normalize_title("A Study, of X!"),
                       normalize_title("a study: of x")))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_winkler_value",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("fnv_stable",
                       fnv1a_hex("hello"), fnv1a_hex("hello")))
    cases.append(_case("title_fingerprint_stable",
                       title_fingerprint("A Study of X"),
                       title_fingerprint("a, study: of X!")))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("normalize_id", normalize_id("  CT-001 "), "ct-001"))
    cases.append(_case("fingerprint_id_len",
                       len(fingerprint_id("CT-001", "title")), 12))
    cases.append(_case("fingerprint_id_deterministic",
                       fingerprint_id("a", "b"), fingerprint_id("a", "b")))
    cases.append(_case("fingerprint_id_distinct",
                       fingerprint_id("a", "b") != fingerprint_id("a", "c"),
                       True))

    # --- 日期解析 ---
    cases.append(_case("date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("date_month", parse_date("2025-03").isoformat(),
                       "2025-03-01"))
    cases.append(_case("date_year", parse_date("2025").isoformat(),
                       "2025-01-01"))
    cases.append(_case("date_cn", parse_date("2025年3月14日").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_datetime",
                       parse_date("2025-03-14T10:11:12Z").isoformat(),
                       "2025-03-14"))
    cases.append(_case("date_invalid_raises",
                       _raises(lambda: parse_date("2025-02-30"),
                               DateParseError), True))
    ref = date(2026, 11, 15)
    cases.append(_case("valid_past_ok",
                       is_valid_past_date("2026-10-20", ref),
                       (True, "2026-10-20")))
    cases.append(_case("valid_past_future_reject",
                       is_valid_past_date("2027-01-01", ref),
                       (False, "")))
    cases.append(_case("valid_date_iso_bad",
                       valid_date_iso("not-a-date"), ""))

    # --- 状态机 ---
    cases.append(_case("transition_pending_ack",
                       transition("pending", "acknowledge"), "acknowledged"))
    cases.append(_case("transition_ack_resolve",
                       transition("acknowledged", "resolve"), "resolved"))
    cases.append(_case("transition_illegal_raises",
                       _raises(lambda: transition("pending", "resolve"),
                               StateTransitionError), True))
    cases.append(_case("terminal_rejects_ack",
                       terminal_rejects_action("acknowledge"), True))
    cases.append(_case("terminal_rejects_resolve",
                       terminal_rejects_action("resolve"), True))
    cases.append(_case("is_terminal_resolved", is_terminal("resolved"), True))
    cases.append(_case("is_terminal_pending", is_terminal("pending"), False))
    final, log = replay_transitions(["acknowledge", "resolve"])
    cases.append(_case("replay_full_final", final, "resolved"))
    cases.append(_case("replay_full_log_len", len(log), 2))
    cases.append(_case("replay_empty_final",
                       replay_transitions([])[0], "pending"))

    # --- 确认标记 ---
    good_root = ContradictionRoot(
        root_id="CR-G", contradiction_id="CT-G",
        description="样本选取口径不一致", understanding="来自不同纳入标准",
        confirmed=True, confirmed_by="审阅人甲", confirmed_at="2026-10-20",
        related_citations=["REF-1"], source_section="矛盾")
    bad_root = ContradictionRoot(
        root_id="CR-B", contradiction_id="CT-B",
        description="测量工具版本不同", understanding="仪器校准差异",
        confirmed=True, confirmed_by="", confirmed_at="",
        related_citations=["REF-2"], source_section="矛盾")
    false_root = ContradictionRoot(
        root_id="CR-F", contradiction_id="CT-F",
        description="随访时长不同", understanding="删失处理差异",
        confirmed=False, confirmed_by="审阅人甲", confirmed_at="2026-10-20",
        related_citations=["REF-3"], source_section="方法")
    cases.append(_case("confirm_complete",
                       confirmation_status(good_root, ref)["complete"], True))
    cases.append(_case("confirm_missing_approver",
                       confirmation_status(bad_root, ref)["complete"], False))
    cases.append(_case("confirm_missing_approver_reasons",
                       len(confirmation_status(bad_root, ref)["reasons"]), 2))
    cases.append(_case("confirm_false_reason",
                       CONFIRMATION_REASON_FALSE in
                       confirmation_status(false_root, ref)["reasons"], True))
    cases.append(_case("is_root_resolved_good",
                       is_root_resolved(good_root, ref), True))
    cases.append(_case("is_root_resolved_bad",
                       is_root_resolved(bad_root, ref), False))
    cases.append(_case("detect_unresolved_count",
                       len(detect_unresolved_roots(
                           [good_root, bad_root, false_root], ref)), 2))

    # --- 状态机重放一致性（构造意见） ---
    c_resolved = ReviewComment(
        id="RC-1", severity="blocker", section="矛盾",
        comment="需明确矛盾根源口径", suggestion="补充纳入标准对照表",
        status="resolved", reviewer="审阅人甲", date="2026-10-21",
        citation_refs=["REF-1"],
        transitions=["acknowledge", "resolve"])
    c_pending = ReviewComment(
        id="RC-2", severity="major", section="共识",
        comment="共识段引用不全", suggestion="补充两篇原始文献",
        status="pending", reviewer="审阅人甲", date="2026-10-21",
        citation_refs=["REF-2"], transitions=[])
    c_ack = ReviewComment(
        id="RC-3", severity="minor", section="空白",
        comment="空白论述偏短", suggestion="扩写一段",
        status="acknowledged", reviewer="审阅人乙", date="2026-10-22",
        citation_refs=["REF-3"], transitions=["acknowledge"])
    c_bad = ReviewComment(
        id="RC-4", severity="suggestion", section="问题",
        comment="措辞可再精简", suggestion="调整措辞",
        status="resolved", reviewer="审阅人甲", date="2026-10-21",
        citation_refs=["REF-1"], transitions=["acknowledge"])
    cases.append(_case("replay_comment_consistent",
                       replay_comment(c_resolved)["consistent"], True))
    cases.append(_case("replay_comment_terminal",
                       replay_comment(c_resolved)["terminal_reached"], True))
    cases.append(_case("replay_comment_mismatch",
                       replay_comment(c_bad)["consistent"], False))
    cases.append(_case("is_closed_resolved", c_resolved.is_closed, True))
    cases.append(_case("is_closed_pending", c_pending.is_closed, False))
    cases.append(_case("severity_weight_blocker",
                       c_resolved.severity_weight, 4.0))

    # --- 统计 / 未闭环 ---
    comments = [c_resolved, c_pending, c_ack]
    sev = severity_statistics(comments)
    cases.append(_case("severity_counts_blocker",
                       sev["by_severity"]["blocker"], 1))
    cases.append(_case("severity_counts_major",
                       sev["by_severity"]["major"], 1))
    cases.append(_case("status_counts_resolved",
                       sev["by_status"]["resolved"], 1))
    cases.append(_case("count_unclosed", count_unclosed(comments), 2))
    cases.append(_case("unclosed_comments_len",
                       len(unclosed_comments(comments)), 2))
    cases.append(_case("severity_weight_sum",
                       sev["severity_weight_sum"], 4.0 + 3.0 + 2.0,
                       tolerance=1e-9))
    cases.append(_case("severity_load_all_blocker",
                       severity_load([c_resolved]), 1.0))
    cases.append(_case("severity_load_empty", severity_load([]), 0.0))
    cases.append(_case("severity_load_bounded",
                       0.0 <= severity_load(comments) <= 1.0, True))
    comp = review_completeness([c_resolved], [good_root, bad_root], ref)
    cases.append(_case("completeness_resolved_ratio",
                       comp["resolved_ratio"], 1.0))
    cases.append(_case("completeness_confirmed_ratio",
                       comp["confirmed_ratio"], 0.5))
    cases.append(_case("completeness_score",
                       comp["completeness_score"], 0.75, tolerance=1e-9))

    # --- 绑定校验 ---
    sections = ["问题", "共识", "矛盾", "空白", "方法"]
    citations = ["REF-1", "REF-2", "REF-3", "REF-4", "REF-5"]
    cases.append(_case("bindings_clean",
                       len(validate_bindings(comments,
                                            [good_root, bad_root, false_root],
                                            sections, citations)), 0))
    bad_section = ReviewComment(
        id="RC-X", severity="minor", section="不存在章节",
        comment="正文内容", suggestion="修改", status="pending",
        reviewer="审阅人甲", date="2026-10-21",
        citation_refs=["REF-1"], transitions=[])
    cases.append(_case("bindings_bad_section_detects",
                       len(validate_bindings([bad_section], [], sections,
                                            citations)), 1))
    bad_cite = ReviewComment(
        id="RC-Y", severity="minor", section="矛盾",
        comment="正文内容", suggestion="修改", status="pending",
        reviewer="审阅人甲", date="2026-10-21",
        citation_refs=["REF-999"], transitions=[])
    cases.append(_case("bindings_bad_citation_detects",
                       len(validate_bindings([bad_cite], [], sections,
                                            citations)), 1))

    # --- schema 校验 ---
    cases.append(_case("comment_schema_clean",
                       len(validate_comment_schema(
                           c_resolved, index=0, reference=ref,
                           min_comment_chars=4,
                           min_suggestion_chars=2)), 0))
    cases.append(_case("comment_schema_bad_status",
                       len(validate_comment_schema(
                           c_bad, index=0, reference=ref,
                           min_comment_chars=4,
                           min_suggestion_chars=2)) > 0, True))
    cases.append(_case("root_schema_clean",
                       len(validate_root_schema(good_root, index=0)), 0))

    # --- 议程映射 / 优先级 / 去重 / 守恒 ---
    linked = comments_for_root(good_root, comments)
    cases.append(_case("comments_for_root_intersection",
                       [c.id for c in linked], ["RC-1"]))
    cases.append(_case("priority_blocker_link",
                       priority_for_root(good_root, [c_resolved]), "P1"))
    orphan_root = ContradictionRoot(
        root_id="CR-O", contradiction_id="CT-O",
        description="无关联意见的矛盾分歧", understanding="关联意见缺失",
        related_citations=[], source_section="矛盾")
    cases.append(_case("priority_no_link_default",
                       priority_for_root(orphan_root, comments), "P3"))
    unresolved = [bad_root, false_root]
    items = build_agenda_items(unresolved, comments, ref, "2026-11-15T00:00:00")
    cases.append(_case("build_agenda_count", len(items), 2))
    cases.append(_case("build_agenda_priority_p2",
                       items[0].priority, "P2"))
    cases.append(_case("build_agenda_id_prefix",
                       items[0].agenda_id.startswith(AGENDA_ID_PREFIX), True))
    dup_exact = AgendaItem(
        agenda_id="AG-DUP", source_contradiction_id="CT-B",
        source_contradiction_ids=["CT-B"], priority="P4",
        title="重复项", dedup_key=normalize_title("重复项"))
    kept, removed = deduplicate_agenda(items + [dup_exact], threshold=0.92)
    cases.append(_case("dedup_exact_kept", len(kept), 2))
    cases.append(_case("dedup_exact_removed_reason",
                       removed[0]["reason"], "duplicate_source_id"))
    cases.append(_case("dedup_exact_merged_sources",
                       len(kept[0].source_contradiction_ids) >= 1, True))
    fuzzy = AgendaItem(
        agenda_id="AG-FUZZY", source_contradiction_id="CT-NEW",
        source_contradiction_ids=["CT-NEW"], priority="P4",
        title=bad_root.description,
        dedup_key=normalize_title(bad_root.description))
    kept2, removed2 = deduplicate_agenda(items + [fuzzy], threshold=0.80)
    cases.append(_case("dedup_fuzzy_merges", len(removed2) >= 1, True))
    cases.append(_case("dedup_fuzzy_conserves",
                       agenda_conservation(
                           ["CT-B", "CT-F", "CT-NEW"], kept2,
                           removed2)["conserved"], True))
    cons = agenda_conservation(["CT-B", "CT-F"], items, [])
    cases.append(_case("conservation_holds", cons["conserved"], True))
    cases.append(_case("conservation_expected",
                       cons["expected_count"], 2))
    cons_missing = agenda_conservation(["CT-B", "CT-F", "CT-Z"], items, [])
    cases.append(_case("conservation_detects_missing",
                       cons_missing["conserved"], False))
    cases.append(_case("conservation_missing_list",
                       cons_missing["missing"], ["ct-z"]))
    cases.append(_case("unresolved_ids_of",
                       unresolved_ids_of(unresolved), ["ct-b", "ct-f"]))

    # --- 会话级聚合与往返 ---
    session = ReviewSession(
        session_id="SESS-025-01", reviewer="审阅人甲",
        review_date="2026-10-22", review_draft_ref="024_review_draft.md",
        sections=sections, citations=citations,
        comments=comments, roots=[good_root, bad_root, false_root],
        agenda_items=items,
        data_origin="SYNTHETIC_SELFTEST", notice=SELFTEST_NOTICE,
        synthetic=True, config={"k": "v"})
    cases.append(_case("session_schema_no_errors",
                       len([i for i in validate_session(
                           session, reference=ref, min_comment_chars=4,
                           min_suggestion_chars=2)
                           if i.severity == "error"]), 0))
    stats = build_review_stats(session, ref)
    cases.append(_case("stats_comment_count", stats.comment_count, 3))
    cases.append(_case("stats_agenda_count", stats.agenda_count, 2))
    cases.append(_case("stats_unresolved_root_count",
                       stats.unresolved_root_count, 2))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_comment",
                       ReviewComment.from_dict(c_resolved.to_dict()).to_dict(),
                       c_resolved.to_dict()))
    cases.append(_case("roundtrip_root",
                       ContradictionRoot.from_dict(good_root.to_dict()).to_dict(),
                       good_root.to_dict()))
    cases.append(_case("roundtrip_agenda",
                       AgendaItem.from_dict(items[0].to_dict()).to_dict(),
                       items[0].to_dict()))
    cases.append(_case("roundtrip_issue",
                       SchemaIssue.from_dict(
                           SchemaIssue("p", "m").to_dict()).to_dict(),
                       SchemaIssue("p", "m").to_dict()))
    cases.append(_case("roundtrip_stats",
                       ReviewStats.from_dict(stats.to_dict()).to_dict(),
                       stats.to_dict()))
    cases.append(_case("roundtrip_session",
                       ReviewSession.from_dict(session.to_dict()).to_dict(),
                       session.to_dict()))

    # --- 渲染 ---
    cases.append(_case("render_comment_rows_len",
                       len(render_comment_rows(comments)), 3))
    cases.append(_case("render_root_rows_len",
                       len(render_root_rows([good_root, bad_root], ref)), 2))
    cases.append(_case("render_root_rows_complete_flag",
                       render_root_rows([good_root, bad_root], ref)[0][
                           "confirmation_complete"], True))
    cases.append(_case("render_agenda_rows_len",
                       len(render_agenda_rows(items)), 2))
    cases.append(_case("render_transition_records_len",
                       len(render_transition_records(comments)), 3))
    statuses = collect_confirmation_statuses(
        [good_root, bad_root, false_root], ref)
    replays = [replay_comment(c) for c in comments]
    empty_checks: list[Check] = []
    md = render_markdown(session, stats, [], statuses, replays, cons, [],
                         empty_checks, effective_config(_ConfigProbe()), ref)
    cases.append(_case("markdown_has_comment_ids",
                       all(c.id in md for c in comments), True))
    cases.append(_case("markdown_has_agenda_ids",
                       all(a.agenda_id in md for a in items), True))
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    cases.append(_case("markdown_declares_origin",
                       session.data_origin in md, True))
    html = render_html(session, stats, empty_checks, cons, ref)
    cases.append(_case("html_has_doctype",
                       html.startswith("<!DOCTYPE html>"), True))
    cases.append(_case("html_has_table", "<table" in html, True))
    cases.append(_case("html_escapes_amp",
                       html_escape("a&b"), "a&amp;b"))
    ver = render_verification(session, [], statuses, replays, cons, [],
                              stats, [24], ref)
    cases.append(_case("verification_conserved",
                       ver["agenda_conservation"]["conserved"], True))
    cases.append(_case("verification_replay_consistent",
                       ver["state_replay_consistent"], True))
    cases.append(_case("effective_config_reference",
                       reference_date_of(
                           effective_config(_ConfigProbe())).isoformat(),
                       "2026-11-15"))
    return cases


class _ConfigProbe:
    """仅 self_test 使用的极简配置读取替身，不参与真实运行路径。"""

    def config_value(self, key: str, default: Any = None) -> Any:
        return {"reference_date": "2026-11-15"}.get(key, default)


# ---------------------------------------------------------------------------
# 13. 步骤实现
# ---------------------------------------------------------------------------


class Step025(Step):
    """025 supervisor_review_review：导师审阅意见登记、矛盾根源确认校验、
    闭环状态机、未解决矛盾进入 075 议程映射与验收。"""

    SPEC_NUM = 25  # 与 steps_data.py 的 num=25 对应（审计按字面量校验）
    requires_human = True
    description = ("登记导师逐条评审意见与矛盾根源理解确认标记，重放闭环状态机，"
                   "把未解决矛盾映射进 075 讨论议程并做去重/守恒/绑定校验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.session: ReviewSession | None = None
        self.issues: list[SchemaIssue] = []
        self.confirmation_statuses: list[dict[str, Any]] = []
        self.replays: list[dict[str, Any]] = []
        self.unresolved: list[ContradictionRoot] = []
        self.removed_agenda: list[dict[str, Any]] = []
        self.conservation: dict[str, Any] = {}
        self.stats: ReviewStats = ReviewStats()
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_used: list[int] = []

    def _load(self) -> None:
        session = load_payload(self.ctx)
        session.config = dict(self.config)
        self.session = session
        self.upstream_used = collect_upstream(self.ctx)

    def _validate(self) -> None:
        assert self.session is not None
        self.issues = validate_session(
            self.session, reference=self.reference,
            min_comment_chars=int(self.config["min_comment_chars"]),
            min_suggestion_chars=int(self.config["min_suggestion_chars"]))
        errors = [i for i in self.issues if i.severity == "error"]
        if errors:
            raise ReviewSchemaError(
                "输入材料不满足 025 评审记录 schema，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in errors[:12]))

    def _analyze(self) -> None:
        assert self.session is not None
        self.confirmation_statuses = collect_confirmation_statuses(
            self.session.roots, self.reference)
        self.replays = [replay_comment(c) for c in self.session.comments]
        self.unresolved = detect_unresolved_roots(
            self.session.roots, self.reference)
        created = io.utc_now_iso()
        raw_items = build_agenda_items(
            self.unresolved, self.session.comments, self.reference, created)
        kept, removed = deduplicate_agenda(
            raw_items, threshold=float(self.config["agenda_similarity"]))
        self.session.agenda_items = kept
        self.removed_agenda = removed
        self.conservation = agenda_conservation(
            unresolved_ids_of(self.unresolved), kept, removed)
        self.stats = build_review_stats(self.session, self.reference)

    def _write(self) -> list[Path]:
        assert self.session is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        # 结构化主产物（JSON）：完整会话记录，可往返。
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "reference_date": self.reference.isoformat(),
            "requires_human": True,
            **self.session.to_dict(),
        }))
        written.append(store.write_csv(
            ARTIFACT_COMMENTS_CSV, render_comment_rows(self.session.comments),
            fieldnames=["id", "severity", "section", "comment", "suggestion",
                        "status", "reviewer", "date", "citation_refs",
                        "transitions", "is_closed"]))
        written.append(store.write_csv(
            ARTIFACT_ROOTS_CSV,
            render_root_rows(self.session.roots, self.reference),
            fieldnames=["root_id", "contradiction_id", "description",
                        "understanding", "confirmed", "confirmed_by",
                        "confirmed_at", "confirmation_complete",
                        "confirmation_reasons", "related_citations",
                        "source_section"]))
        written.append(store.write_csv(
            ARTIFACT_AGENDA_CSV, render_agenda_rows(self.session.agenda_items),
            fieldnames=["agenda_id", "source_contradiction_id",
                        "source_contradiction_ids", "priority", "title",
                        "rationale", "linked_comment_ids", "created_at"]))
        written.append(store.write_jsonl(
            ARTIFACT_TRANSITIONS,
            render_transition_records(self.session.comments)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
            render_verification(
                self.session, self.issues, self.confirmation_statuses,
                self.replays, self.conservation, self.removed_agenda,
                self.stats, self.upstream_used, self.reference)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))

        # 两遍渲染：先以空报告文本生成含验收断言表的报告，再基于已落盘的
        # 报告文本重算断言并覆写，使报告内展示的断言状态与最终实际状态一致。
        preview_checks = self._checks(report_text="")
        report = render_markdown(
            self.session, self.stats, self.issues,
            self.confirmation_statuses, self.replays, self.conservation,
            self.removed_agenda, preview_checks, self.config, self.reference)
        written.append(store.write_text(self.spec.artifact_rel, report))
        html = render_html(
            self.session, self.stats, preview_checks, self.conservation,
            self.reference)
        written.append(store.write_text(ARTIFACT_HTML, html))

        final_checks = self._checks(report_text=report)
        report_final = render_markdown(
            self.session, self.stats, self.issues,
            self.confirmation_statuses, self.replays, self.conservation,
            self.removed_agenda, final_checks, self.config, self.reference)
        store.write_text(self.spec.artifact_rel, report_final)
        html_final = render_html(
            self.session, self.stats, final_checks, self.conservation,
            self.reference)
        store.write_text(ARTIFACT_HTML, html_final)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._validate()
        self._analyze()
        written = self._write()
        assert self.session is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "comment_count": self.stats.comment_count,
                "unclosed_comment_count": self.stats.unclosed_comment_count,
                "root_count": self.stats.root_count,
                "confirmed_root_count": self.stats.confirmed_root_count,
                "unresolved_root_count": self.stats.unresolved_root_count,
                "agenda_item_count": self.stats.agenda_count,
                "agenda_conserved": self.conservation.get("conserved", False),
                "state_replay_consistent": all(
                    r["consistent"] for r in self.replays),
                "completeness_score": self.stats.completeness_score,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_error_count": sum(1 for i in self.issues
                                          if i.severity == "error"),
                "upstream_steps_present": list(self.upstream_used),
                "data_origin": self.session.data_origin,
                "requires_human": True,
            },
            note="导师评审意见、矛盾根源描述、确认标记均来自输入材料；"
                 "程序只做记录、状态机重放、议程映射与验收，不代替导师评审",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 025 验收标准逐条转成基于产物内容/真实计算结果的断言。"""
        session = self.session
        checks: list[Check] = []
        if session is None:
            return [Check("session_loaded", False, "会话记录未装载",
                          ARTIFACT_JSON)]
        if report_text is None:
            try:
                report_text = self.store.read_text(self.spec.artifact_rel)
            except (FileNotFoundError, OSError):
                report_text = ""

        # 1. 评审意见记录非空（基于装载数据）。
        checks.append(Check(
            "review_comments_nonempty",
            len(session.comments) > 0,
            f"实际评审意见 {len(session.comments)} 条", ARTIFACT_JSON))

        # 2. 每条意见 schema 八字段齐全且合法（基于校验结果）。
        checks.append(Check(
            "every_comment_schema_valid",
            not [i for i in self.issues if i.severity == "error"],
            f"schema/绑定错误 {sum(1 for i in self.issues if i.severity == 'error')} 条",
            ARTIFACT_VERIFICATION))

        # 3. 每条意见状态为合法枚举且状态机重放一致（逐条闭环校验）。
        checks.append(Check(
            "comment_state_machine_consistent",
            bool(session.comments) and all(
                c.status in COMMENT_STATUSES and r["consistent"]
                for c, r in zip(session.comments, self.replays)),
            "逐条意见状态合法且动作历史重放终态与声明一致",
            ARTIFACT_TRANSITIONS))

        # 4. 终态拒动作被真实实现（对终态施加两类动作均被拒）。
        checks.append(Check(
            "terminal_state_rejects_actions",
            all(terminal_rejects_action(a) for a in STATE_ACTIONS),
            f"终态 {TERMINAL_STATUS} 对 {list(STATE_ACTIONS)} 均拒绝",
            ARTIFACT_TRANSITIONS))

        # 5. 矛盾根源条目非空。
        checks.append(Check(
            "contradiction_roots_nonempty",
            len(session.roots) > 0,
            f"矛盾根源条目 {len(session.roots)} 个", ARTIFACT_ROOTS_CSV))

        # 6. 导师对矛盾根源的理解确认：每个 confirmed=True 的条目必须带
        #    非空确认人 + 有效确认日期（缺失即未闭环，被如实登记为未解决）。
        confirmed_roots = [r for r in session.roots if r.confirmed]
        checks.append(Check(
            "confirmed_roots_have_full_triple",
            all(normalize_whitespace(r.confirmed_by)
                and bool(valid_date_iso(r.confirmed_at))
                for r in confirmed_roots),
            f"checked {len(confirmed_roots)} 条 confirmed 记录的确认人/日期",
            ARTIFACT_ROOTS_CSV))

        # 7. 至少存在一条完整闭环的导师理解确认（验收标准要求导师确认）。
        checks.append(Check(
            "mentor_understanding_confirmation_present",
            any(s["complete"] for s in self.confirmation_statuses),
            f"完整确认 {sum(1 for s in self.confirmation_statuses if s['complete'])}"
            f"/{len(self.confirmation_statuses)} 条", ARTIFACT_VERIFICATION))

        # 8. 未解决矛盾全部进入 075 议程（守恒：覆盖集合相等、无缺失/多余）。
        checks.append(Check(
            "unresolved_contradictions_enter_075_agenda",
            bool(self.conservation) and bool(self.conservation.get("conserved")),
            f"守恒={self.conservation.get('conserved')}, "
            f"未解决={self.conservation.get('expected_count')}, "
            f"议程项={self.conservation.get('produced_item_count')}",
            ARTIFACT_AGENDA_CSV))

        # 9. 议程项来源矛盾 id 去重（无重复主来源）。
        agenda_sources = [a.source_contradiction_id
                          for a in session.agenda_items]
        checks.append(Check(
            "agenda_items_deduplicated",
            len(agenda_sources) == len(set(agenda_sources)),
            f"议程主来源 {len(agenda_sources)} 个，去重后 {len(set(agenda_sources))} 个",
            ARTIFACT_AGENDA_CSV))

        # 10. 每个议程项有合法优先级与议程项编号。
        checks.append(Check(
            "agenda_items_have_valid_priority",
            bool(session.agenda_items) and all(
                a.priority in PRIORITY_LEVELS
                and a.agenda_id.startswith(AGENDA_ID_PREFIX)
                for a in session.agenda_items),
            "议程项编号与优先级符合枚举", ARTIFACT_AGENDA_CSV))

        # 11. 严重度分类统计总数与意见数一致（基于产物 JSON 重算）。
        checks.append(Check(
            "severity_stats_total_matches_comments",
            sum(self.stats.by_severity.values()) == len(session.comments)
            and sum(self.stats.by_status.values()) == len(session.comments),
            f"严重度合计 {sum(self.stats.by_severity.values())}、"
            f"状态合计 {sum(self.stats.by_status.values())}、"
            f"意见数 {len(session.comments)}", ARTIFACT_JSON))

        # 12. 未闭环检测计数与逐条 is_closed 独立复算一致。
        checks.append(Check(
            "unclosed_detection_count_consistent",
            self.stats.unclosed_comment_count
            == sum(1 for c in session.comments if not c.is_closed),
            f"未闭环 {self.stats.unclosed_comment_count} 条", ARTIFACT_JSON))

        # 13. 未解决矛盾计数与确认标记独立复算一致。
        checks.append(Check(
            "unresolved_root_count_consistent",
            self.stats.unresolved_root_count
            == sum(1 for r in session.roots
                   if not confirmation_status(r, self.reference)["complete"]),
            f"未解决矛盾 {self.stats.unresolved_root_count} 个",
            ARTIFACT_VERIFICATION))

        # 14. 意见与章节/文献引用绑定校验无错误（基于校验结果）。
        binding_errors = [i for i in self.issues
                          if i.severity == "error" and
                          (".section" in i.path or "citation" in i.path
                           or "related_citations" in i.path)]
        checks.append(Check(
            "comment_section_citation_bindings_valid",
            not binding_errors,
            f"绑定错误 {len(binding_errors)} 条", ARTIFACT_VERIFICATION))

        # 15. 结构化 JSON 往返一致（comments/roots/agenda 全部）。
        roundtrip_ok = (
            all(ReviewComment.from_dict(c.to_dict()).to_dict() == c.to_dict()
                for c in session.comments)
            and all(ContradictionRoot.from_dict(r.to_dict()).to_dict()
                    == r.to_dict() for r in session.roots)
            and all(AgendaItem.from_dict(a.to_dict()).to_dict() == a.to_dict()
                    for a in session.agenda_items))
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok, "意见/矛盾根源/议程项 JSON 往返一致", ARTIFACT_JSON))

        # 16. 主产物报告包含全部意见编号与议程项编号（基于产物内容）。
        report_ok = bool(report_text) and all(
            c.id in report_text for c in session.comments) and all(
                a.agenda_id in report_text for a in session.agenda_items)
        checks.append(Check(
            "report_contains_all_ids",
            report_ok, "Markdown 报告含全部意见编号与议程项编号",
            self.spec.artifact_rel))

        # 17. 报告声明数据来源与人工参与（基于产物内容）。
        provenance_ok = (bool(report_text)
                         and session.data_origin in report_text
                         and "requires_human" in report_text)
        checks.append(Check(
            "report_declares_origin_and_human",
            provenance_ok, f"报告声明数据来源 {session.data_origin} 与人工参与",
            self.spec.artifact_rel))

        # 18. 报告回写原始验收标准（基于产物内容）。
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准，便于人工复核", self.spec.artifact_rel))

        # 19. CSV 行数与意见数一致（基于产物内容）。
        csv_count = len(io.read_csv(self.store.resolve(ARTIFACT_COMMENTS_CSV))) \
            if self.store.exists(ARTIFACT_COMMENTS_CSV) else -1
        checks.append(Check(
            "comments_csv_row_count_matches",
            csv_count == len(session.comments),
            f"CSV 行数 {csv_count} 应等于意见数 {len(session.comments)}",
            ARTIFACT_COMMENTS_CSV))

        # 20. 议程 CSV 行数与议程项数一致（基于产物内容）。
        agenda_csv_count = len(
            io.read_csv(self.store.resolve(ARTIFACT_AGENDA_CSV))) \
            if self.store.exists(ARTIFACT_AGENDA_CSV) else -1
        checks.append(Check(
            "agenda_csv_row_count_matches",
            agenda_csv_count == len(session.agenda_items),
            f"议程 CSV 行数 {agenda_csv_count} 应等于议程项数 "
            f"{len(session.agenda_items)}", ARTIFACT_AGENDA_CSV))

        # 21. 内嵌自测全部通过（基于 025_self_test.json 内容）。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))

        # 22. 状态重放 JSONL 记录条数与意见数一致（基于产物内容）。
        replay_count = len(
            io.read_jsonl(self.store.resolve(ARTIFACT_TRANSITIONS))) \
            if self.store.exists(ARTIFACT_TRANSITIONS) else -1
        checks.append(Check(
            "transition_jsonl_count_matches",
            replay_count == len(session.comments),
            f"JSONL 记录 {replay_count} 应等于意见数 {len(session.comments)}",
            ARTIFACT_TRANSITIONS))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step025


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 025 supervisor_review_review：导师审阅意见登记、"
                    "矛盾根源确认校验、闭环状态机、075 议程映射")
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
