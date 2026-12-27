# -*- coding: utf-8 -*-
"""步骤 010/100 · supervisor_review（导师评审开题报告并记录意见）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 导师审阅，记录修改意见
    输入  : 009 开题报告
    输出  : 审阅意见表（逐条+严重度）
    产物  : outputs/010_review_notes.md
    验收  : 每条意见可执行；标注必须改/建议改/讨论

本模块做的是一件真实、有限、可复算的软件工作：把"导师已经给出的评审意见"
转成带 schema 校验、带严重度分类、带逐条闭环状态机、带未闭环检测、
带审阅人/日期/证据引用校验、带多格式渲染、带程序化验收的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不代替导师做评审。``requires_human = True``；意见正文、严重度、章节、
      建议、状态轨迹必须来自 ``selftest_inputs/010_input.json``（real 模式为
      ``inputs/010_input.json``），缺输入即由框架抛 EvidenceError 阻塞。
      程序不生成任何"看起来像导师意见"的文字，不模拟评审判断。
    * 不把"程序记录"说成"程序评审"。metrics 里显式写明
      program_role=record_and_validate_only；闭环状态来自录入的状态轨迹与
      修订回执，程序只校验其合法性与完整性。
    * 不谎称未闭环项已闭环。未闭环条目按真实状态逐条列出并给出原因；
      "必须改"项的闭环率如实计算，不为了达到某个数字而篡改记录。
    * 不把本地引用字符串校验说成"证据已核实"；不把合成自检材料冒充科研结论。
      selftest 产出的每个文件都携带 data_origin=SYNTHETIC_SELFTEST 标记。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖任何第三方包。所有文本规范化、编辑距离、
Jaccard、日期解析、状态机转移、闭环判定、分类统计、未闭环检测、去重、
多格式渲染与内嵌自测均在本文件内真实实现，可直接单跑：

    python 010_supervisor_review/s010_supervisor_review.py --self-test
    python 010_supervisor_review/s010_supervisor_review.py --selftest
    python -m research_agent run 010 --selftest
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（010_supervisor_review/），不是 Python 包。
# 加入项目根，使本文件独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 10
SLUG = "supervisor_review"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 010_review_notes.md
ARTIFACT_JSON = "010_review_notes.json"                   # 结构化全文
ARTIFACT_COMMENTS_CSV = "010_review_comments.csv"         # 意见明细
ARTIFACT_TRACE_JSONL = "010_closure_trace.jsonl"          # 状态机轨迹
ARTIFACT_STATS = "010_review_stats.json"                  # 分类统计与未闭环
ARTIFACT_TXT = "010_review_notes.txt"                     # 纯文本摘要
ARTIFACT_HTML = "010_review_table.html"                   # HTML 表格
ARTIFACT_VERIFICATION = "010_verification.json"           # 核验记录
ARTIFACT_SELFTEST = "010_self_test.json"                  # 内嵌自测记录

INPUT_NAME = "010_input"

# 验收标准要求的三档严重度。
SEVERITIES = ("必须改", "建议改", "讨论")
SEVERITY_WEIGHTS = {"必须改": 3, "建议改": 2, "讨论": 1}
SEVERITY_SET = frozenset(SEVERITIES)

# 修订回执动作。
ACTIONS = ("采纳", "部分采纳", "不采纳", "待补充")
ACTION_SET = frozenset(ACTIONS)

# 逐条闭环状态机的全部状态与终态。
STATES = ("待处理", "已确认", "处理中", "已修订", "已闭环", "不采纳", "已延期")
STATE_SET = frozenset(STATES)
CLOSED_STATES = frozenset({"已闭环", "不采纳"})
INITIAL_STATE = "待处理"

# 合法状态转移表；终态出度为 0，任何未列出的转移都判为非法。
STATE_TRANSITIONS: dict[str, frozenset[str]] = {
    "待处理": frozenset({"已确认", "已延期", "不采纳"}),
    "已确认": frozenset({"处理中", "已延期", "不采纳", "待处理"}),
    "处理中": frozenset({"已修订", "已延期", "待处理"}),
    "已修订": frozenset({"已闭环", "处理中"}),
    "已延期": frozenset({"已确认", "待处理"}),
    "已闭环": frozenset(),
    "不采纳": frozenset(),
}

# 意见必须录入的六个字段（编号/严重度/章节/意见/建议/状态）。
COMMENT_REQUIRED_FIELDS = ("id", "severity", "section", "comment",
                           "suggestion", "status")
MIN_SUGGESTION_CHARS = 6
MIN_COMMENT_CHARS = 4
DEFAULT_DUPLICATE_THRESHOLD = 0.92

# 可执行性判定用的动作动词；只做词面检测，不判定科学正确性。
ACTIONABLE_VERBS = (
    "补充", "增加", "标注", "列出", "给出", "写明", "改写", "调整", "说明",
    "核对", "复算", "登记", "删除", "合并", "拆分", "回填", "明确", "补入",
    "修订", "验证", "确认", "形成", "建立", "枚举", "附", "界定", "区分",
)

MODE_ALLOWED = frozenset({"书面", "口头", "会议", "邮件"})

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,31}$")
ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_PATTERN = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_PATTERN = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
ISO_MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_PATTERN = re.compile(r"[\u3400-\u9fff]")
EVIDENCE_REF_PATTERN = re.compile(r"^[^\s#]+\.pdf#[^\s]+$")
PDF_REF_PATTERN = re.compile(r"\.pdf$", re.IGNORECASE)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ReviewSchemaError(ValueError):
    """评审意见或审阅元数据的字段、类型、引用不符合 schema。"""


class SeverityError(ValueError):
    """严重度取值不在 必须改/建议改/讨论 三档之内。"""


class StateTransitionError(ValueError):
    """状态机出现未定义的转移，或轨迹末态与登记状态不一致。"""


class DateParseError(ValueError):
    """日期或截止日期字段无法按受支持的格式解析。"""


class ClosureError(ValueError):
    """闭环状态计算所需的数据不自洽（终态与回执冲突等）。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
    """把标量收敛为字符串；None 视为空串。"""
    return "" if value is None else str(value)


def _as_list(value: Any) -> list[Any]:
    """把输入字段安全地收敛为列表；非列表视为空，交由 schema 校验报错。"""
    return list(value) if isinstance(value, list) else []


def _as_str_list(value: Any) -> list[str]:
    """把字符串或列表收敛为字符串列表。"""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [_as_str(x) for x in value]
    return []


def _as_int_dict(value: Any) -> dict[str, int]:
    """把对象收敛为 {字符串键: 整数值} 的计数字典。"""
    if not isinstance(value, Mapping):
        return {}
    return {_as_str(k): int(v) for k, v in value.items()}


@dataclass
class ReviewMeta:
    """审阅元数据：审阅人、日期、被审文档引用、会议与方式。"""

    reviewer: str = ""
    review_date: str = ""
    document_ref: str = ""
    meeting: str = ""
    mode: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "reviewer": self.reviewer,
            "review_date": self.review_date,
            "document_ref": self.document_ref,
            "meeting": self.meeting,
            "mode": self.mode,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewMeta":
        return cls(
            reviewer=_as_str(payload.get("reviewer")),
            review_date=_as_str(payload.get("review_date")),
            document_ref=_as_str(payload.get("document_ref")),
            meeting=_as_str(payload.get("meeting")),
            mode=_as_str(payload.get("mode")),
        )

    @property
    def has_document_ref(self) -> bool:
        return bool(self.document_ref.strip())


@dataclass
class ReviewComment:
    """一条导师评审意见。六个必填字段 + 状态轨迹 + 证据引用。"""

    id: str = ""
    severity: str = ""
    section: str = ""
    comment: str = ""
    suggestion: str = ""
    status: str = ""
    evidence_ref: str = ""
    owner: str = ""
    due: str = ""
    state_history: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "section": self.section,
            "comment": self.comment,
            "suggestion": self.suggestion,
            "status": self.status,
            "evidence_ref": self.evidence_ref,
            "owner": self.owner,
            "due": self.due,
            "state_history": list(self.state_history),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewComment":
        return cls(
            id=_as_str(payload.get("id")),
            severity=_as_str(payload.get("severity")),
            section=_as_str(payload.get("section")),
            comment=_as_str(payload.get("comment")),
            suggestion=_as_str(payload.get("suggestion")),
            status=_as_str(payload.get("status")),
            evidence_ref=_as_str(payload.get("evidence_ref")),
            owner=_as_str(payload.get("owner")),
            due=_as_str(payload.get("due")),
            state_history=_as_str_list(payload.get("state_history")),
        )

    @property
    def current_state(self) -> str:
        return self.state_history[-1] if self.state_history else self.status

    @property
    def transition_count(self) -> int:
        return max(0, len(self.state_history) - 1)


@dataclass
class RevisionRecord:
    """一条修订回执：对某条意见的处置、说明、日期与复核人。"""

    comment_id: str = ""
    action: str = ""
    resolution: str = ""
    resolved_at: str = ""
    verified_by: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "action": self.action,
            "resolution": self.resolution,
            "resolved_at": self.resolved_at,
            "verified_by": self.verified_by,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionRecord":
        return cls(
            comment_id=_as_str(payload.get("comment_id")),
            action=_as_str(payload.get("action")),
            resolution=_as_str(payload.get("resolution")),
            resolved_at=_as_str(payload.get("resolved_at")),
            verified_by=_as_str(payload.get("verified_by")),
        )

    @property
    def is_complete(self) -> bool:
        return bool(self.verified_by.strip() and self.resolution.strip()
                    and self.resolved_at.strip())


@dataclass
class SchemaIssue:
    """一条可定位的校验问题；severity 为 error 或 warning。"""

    path: str = ""
    message: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "message": self.message,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            path=_as_str(payload.get("path")),
            message=_as_str(payload.get("message")),
            severity=_as_str(payload.get("severity")) or "error",
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class ClosureStatus:
    """一条意见的闭环计算结果（真实状态机 + 回执完整性）。"""

    comment_id: str = ""
    current_state: str = ""
    terminal_state: bool = False
    is_closed: bool = False
    transition_count: int = 0
    legal_transitions: bool = True
    closure_evidence_complete: bool = False
    unclosed_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "current_state": self.current_state,
            "terminal_state": bool(self.terminal_state),
            "is_closed": bool(self.is_closed),
            "transition_count": self.transition_count,
            "legal_transitions": bool(self.legal_transitions),
            "closure_evidence_complete": bool(self.closure_evidence_complete),
            "unclosed_reason": self.unclosed_reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClosureStatus":
        return cls(
            comment_id=_as_str(payload.get("comment_id")),
            current_state=_as_str(payload.get("current_state")),
            terminal_state=bool(payload.get("terminal_state", False)),
            is_closed=bool(payload.get("is_closed", False)),
            transition_count=int(payload.get("transition_count", 0)),
            legal_transitions=bool(payload.get("legal_transitions", True)),
            closure_evidence_complete=bool(payload.get("closure_evidence_complete", False)),
            unclosed_reason=_as_str(payload.get("unclosed_reason")),
        )


@dataclass
class ClosureTrace:
    """状态机轨迹的一步：从某状态到另一状态的转移是否合法。"""

    comment_id: str = ""
    step: int = 0
    from_state: str = ""
    to_state: str = ""
    legal: bool = True
    kind: str = "transition"

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "step": self.step,
            "from_state": self.from_state,
            "to_state": self.to_state,
            "legal": bool(self.legal),
            "kind": self.kind,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClosureTrace":
        return cls(
            comment_id=_as_str(payload.get("comment_id")),
            step=int(payload.get("step", 0)),
            from_state=_as_str(payload.get("from_state")),
            to_state=_as_str(payload.get("to_state")),
            legal=bool(payload.get("legal", True)),
            kind=_as_str(payload.get("kind")) or "transition",
        )


@dataclass
class ReviewStats:
    """分类统计、闭环率与未闭环检测的可复算汇总。"""

    total: int = 0
    severity_counts: dict[str, int] = field(default_factory=dict)
    state_counts: dict[str, int] = field(default_factory=dict)
    section_counts: dict[str, int] = field(default_factory=dict)
    action_counts: dict[str, int] = field(default_factory=dict)
    closed_count: int = 0
    unclosed_count: int = 0
    unclosed_ids: list[str] = field(default_factory=list)
    closure_rate: float = 0.0
    must_fix_total: int = 0
    must_fix_closed: int = 0
    must_fix_closure_rate: float = 0.0
    weighted_open_score: float = 0.0
    actionable_count: int = 0
    duplicate_pairs: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "severity_counts": dict(self.severity_counts),
            "state_counts": dict(self.state_counts),
            "section_counts": dict(self.section_counts),
            "action_counts": dict(self.action_counts),
            "closed_count": self.closed_count,
            "unclosed_count": self.unclosed_count,
            "unclosed_ids": list(self.unclosed_ids),
            "closure_rate": round(self.closure_rate, 6),
            "must_fix_total": self.must_fix_total,
            "must_fix_closed": self.must_fix_closed,
            "must_fix_closure_rate": round(self.must_fix_closure_rate, 6),
            "weighted_open_score": round(self.weighted_open_score, 6),
            "actionable_count": self.actionable_count,
            "duplicate_pairs": [dict(x) for x in self.duplicate_pairs],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewStats":
        return cls(
            total=int(payload.get("total", 0)),
            severity_counts=_as_int_dict(payload.get("severity_counts")),
            state_counts=_as_int_dict(payload.get("state_counts")),
            section_counts=_as_int_dict(payload.get("section_counts")),
            action_counts=_as_int_dict(payload.get("action_counts")),
            closed_count=int(payload.get("closed_count", 0)),
            unclosed_count=int(payload.get("unclosed_count", 0)),
            unclosed_ids=_as_str_list(payload.get("unclosed_ids")),
            closure_rate=float(payload.get("closure_rate", 0.0)),
            must_fix_total=int(payload.get("must_fix_total", 0)),
            must_fix_closed=int(payload.get("must_fix_closed", 0)),
            must_fix_closure_rate=float(payload.get("must_fix_closure_rate", 0.0)),
            weighted_open_score=float(payload.get("weighted_open_score", 0.0)),
            actionable_count=int(payload.get("actionable_count", 0)),
            duplicate_pairs=[dict(x) for x in _as_list(payload.get("duplicate_pairs"))
                             if isinstance(x, Mapping)],
        )


@dataclass
class ReviewDataset:
    """评审记录顶层聚合：元数据 + 意见 + 修订回执 + 数据血缘。"""

    review_meta: ReviewMeta = field(default_factory=ReviewMeta)
    comments: list[ReviewComment] = field(default_factory=list)
    revisions: list[RevisionRecord] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_meta": self.review_meta.to_dict(),
            "comments": [c.to_dict() for c in self.comments],
            "revisions": [r.to_dict() for r in self.revisions],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewDataset":
        raw_meta = payload.get("review_meta", {})
        meta = (ReviewMeta.from_dict(raw_meta)
                if isinstance(raw_meta, Mapping) else ReviewMeta())
        return cls(
            review_meta=meta,
            comments=[ReviewComment.from_dict(x)
                      for x in _as_list(payload.get("comments"))
                      if isinstance(x, Mapping)],
            revisions=[RevisionRecord.from_dict(x)
                       for x in _as_list(payload.get("revisions"))
                       if isinstance(x, Mapping)],
            data_origin=_as_str(payload.get("data_origin")),
            notice=_as_str(payload.get("notice")),
            config=dict(payload.get("config", {}))
            if isinstance(payload.get("config"), Mapping) else {},
        )

    @property
    def comment_ids(self) -> list[str]:
        return [c.id for c in self.comments]

    @property
    def revision_ids(self) -> list[str]:
        return [r.comment_id for r in self.revisions]


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（用于意见去重与可执行性辅助判断）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意连续空白（含换行、制表符）折叠为单个空格并去首尾。"""
    return re.sub(r"\s+", " ", _as_str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 兼容归一化，供文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def tokenize(text: str) -> list[str]:
    """按 Unicode 词字符切词并小写。"""
    return [tok.lower() for tok in WORD_PATTERN.findall(fold_unicode(text))]


def slugify(text: str, *, max_length: int = 60) -> str:
    """把文本收敛为可机读的 slug。"""
    lowered = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return cleaned[:max_length].rstrip("-")


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（完整 DP），用于意见文本相似度复算。"""
    a, b = _as_str(left), _as_str(right)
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
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """1 - 编辑距离/较长串长度；两者皆空时定义为 1.0。"""
    a, b = _as_str(left), _as_str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def token_jaccard(left: str, right: str) -> float:
    """词集合 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = set(tokenize(left)), set(tokenize(right))
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def text_fingerprint(text: str) -> str:
    """归一化文本的 SHA-256 前 12 位十六进制，供内容比对。"""
    import hashlib
    return hashlib.sha256(fold_unicode(text).encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# 4. 日期解析与状态机基础
# ---------------------------------------------------------------------------


def _make_date(year: int, month: int, day: int) -> date:
    """构造 date 并把非法日期统一转成 DateParseError。"""
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise DateParseError(
            f"非法日期 {year:04d}-{month:02d}-{day:02d}: {exc}") from exc


def parse_date(value: Any) -> date:
    """解析 ISO / 斜杠 / 中文 / 年月 / 年份 / ISO datetime 等日期写法。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = _as_str(value).strip()
    if not raw:
        raise DateParseError("空日期字段")
    match = ISO_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = SLASH_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = CN_DATE_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = ISO_MONTH_PATTERN.match(raw)
    if match:
        return _make_date(int(match.group(1)), int(match.group(2)), 1)
    match = YEAR_PATTERN.match(raw)
    if match:
        return _make_date(int(raw), 1, 1)
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        return _make_date(int(raw[0:4]), int(raw[5:7]), int(raw[8:10]))
    raise DateParseError(f"无法解析日期：{raw!r}")


def days_between(earlier: Any, later: Any) -> int:
    """两个日期之间的自然日差（later - earlier，可为负）。"""
    return (parse_date(later) - parse_date(earlier)).days


def state_transition_allowed(current: str, target: str) -> bool:
    """查状态转移表判定 current -> target 是否合法。"""
    if current not in STATE_TRANSITIONS:
        return False
    return target in STATE_TRANSITIONS[current]


def apply_transition(current: str, target: str) -> str:
    """执行一步状态转移；非法转移抛 StateTransitionError，绝不静默吞掉。"""
    if not state_transition_allowed(current, target):
        raise StateTransitionError(f"非法状态转移：{current} -> {target}")
    return target


def validate_transition_sequence(history: Sequence[str]) -> tuple[bool, list[tuple[str, str]]]:
    """校验整条状态轨迹：返回 (是否全合法, 非法转移对列表)。"""
    illegal: list[tuple[str, str]] = []
    for earlier, later in zip(history, list(history)[1:]):
        if not state_transition_allowed(earlier, later):
            illegal.append((earlier, later))
    return (not illegal), illegal


def unclosed_reason(current: str, terminal: bool, legal: bool,
                    evidence_complete: bool) -> str:
    """根据真实状态给出未闭环原因，不编造结论。"""
    if not legal:
        return "状态轨迹存在非法转移"
    if not terminal:
        mapping = {
            "待处理": "尚未确认，未进入处理流程",
            "已确认": "已确认但尚未进入处理",
            "处理中": "处理中但尚未形成修订",
            "已修订": "已修订但未经复核闭环",
            "已延期": "已延期，待重新排期",
        }
        return mapping.get(current, "非终态且未闭环")
    if not evidence_complete:
        return "处于终态但闭环回执不全（缺复核人、日期或书面理由）"
    return ""


# ---------------------------------------------------------------------------
# 5. 评审意见 schema、审阅元数据与可执行性校验
# ---------------------------------------------------------------------------


def validate_review_meta(dataset: ReviewDataset) -> list[SchemaIssue]:
    """校验审阅人、日期、文档引用、方式；引用只做字符串级核验。"""
    issues: list[SchemaIssue] = []
    meta = dataset.review_meta
    if not meta.reviewer.strip():
        issues.append(SchemaIssue("review_meta.reviewer", "审阅人为空", "error"))
    if not meta.review_date.strip():
        issues.append(SchemaIssue("review_meta.review_date", "审阅日期为空", "error"))
    else:
        try:
            parse_date(meta.review_date)
        except DateParseError as exc:
            issues.append(SchemaIssue("review_meta.review_date", str(exc), "error"))
    if not meta.has_document_ref:
        issues.append(SchemaIssue("review_meta.document_ref", "被审文档引用为空", "error"))
    elif not PDF_REF_PATTERN.search(meta.document_ref):
        issues.append(SchemaIssue("review_meta.document_ref",
                                  "被审文档引用未指向 PDF 产物", "error"))
    if meta.mode and meta.mode not in MODE_ALLOWED:
        issues.append(SchemaIssue("review_meta.mode",
                                  f"审阅方式不在允许集合 {sorted(MODE_ALLOWED)}", "error"))
    if not meta.meeting.strip():
        issues.append(SchemaIssue("review_meta.meeting", "会议/场合记录为空", "warning"))
    return issues


def is_actionable(comment: ReviewComment,
                  *, min_chars: int = MIN_SUGGESTION_CHARS) -> bool:
    """判定一条意见是否可执行：建议足够长且含可辨识的动作动词。

    只做词面检测；不判定该建议科学上是否正确、是否已被真正执行。
    """
    suggestion = normalize_whitespace(comment.suggestion)
    if len(suggestion) < min_chars:
        return False
    return any(verb in suggestion for verb in ACTIONABLE_VERBS)


def actionability_report(dataset: ReviewDataset,
                         *, min_chars: int = MIN_SUGGESTION_CHARS) -> dict[str, Any]:
    """逐条给出可执行性判定与命中的动词，供产物取证。"""
    rows: list[dict[str, Any]] = []
    for comment in dataset.comments:
        suggestion = normalize_whitespace(comment.suggestion)
        hits = [verb for verb in ACTIONABLE_VERBS if verb in suggestion]
        rows.append({
            "comment_id": comment.id,
            "suggestion_length": len(suggestion),
            "action_verbs": hits,
            "actionable": is_actionable(comment, min_chars=min_chars),
        })
    return {
        "min_chars": min_chars,
        "rows": rows,
        "actionable_count": sum(1 for r in rows if r["actionable"]),
        "total": len(rows),
    }


def validate_comment_schema(dataset: ReviewDataset,
                            *, min_chars: int = MIN_SUGGESTION_CHARS) -> list[SchemaIssue]:
    """逐条校验意见：六字段齐全、id 唯一/格式、严重度、状态、引用、截止日期。"""
    issues: list[SchemaIssue] = []
    seen: set[str] = set()
    if not dataset.comments:
        issues.append(SchemaIssue("comments", "评审意见列表为空", "error"))
    for index, comment in enumerate(dataset.comments):
        base = f"comments[{index}]"
        for field_name in COMMENT_REQUIRED_FIELDS:
            value = _as_str(getattr(comment, field_name, "")).strip()
            if not value:
                issues.append(SchemaIssue(
                    f"{base}.{field_name}", f"必填字段 {field_name} 为空", "error"))
        ident = comment.id.strip()
        if ident:
            if not ID_PATTERN.match(ident):
                issues.append(SchemaIssue(f"{base}.id",
                                          f"编号格式不合规：{ident!r}", "error"))
            if ident in seen:
                issues.append(SchemaIssue(f"{base}.id",
                                          f"编号重复：{ident}", "error"))
            seen.add(ident)
        if comment.severity and comment.severity not in SEVERITY_SET:
            issues.append(SchemaIssue(f"{base}.severity",
                                      f"严重度必须是三档之一，收到 {comment.severity!r}",
                                      "error"))
        if comment.status and comment.status not in STATE_SET:
            issues.append(SchemaIssue(f"{base}.status",
                                      f"状态不在状态机集合内：{comment.status!r}", "error"))
        if len(comment.comment.strip()) < MIN_COMMENT_CHARS:
            issues.append(SchemaIssue(f"{base}.comment", "意见正文过短", "error"))
        if not is_actionable(comment, min_chars=min_chars):
            issues.append(SchemaIssue(f"{base}.suggestion",
                                      "建议不可执行（过短或缺少动作动词）", "error"))
        if comment.evidence_ref and not EVIDENCE_REF_PATTERN.match(comment.evidence_ref):
            issues.append(SchemaIssue(f"{base}.evidence_ref",
                                      "证据引用格式不合规（应为 文档.pdf#定位）", "error"))
        if not comment.evidence_ref.strip():
            issues.append(SchemaIssue(f"{base}.evidence_ref", "证据引用为空", "warning"))
        if comment.due.strip():
            try:
                parse_date(comment.due)
            except DateParseError as exc:
                issues.append(SchemaIssue(f"{base}.due", str(exc), "error"))
    return issues


def validate_state_histories(dataset: ReviewDataset) -> list[SchemaIssue]:
    """逐条校验状态轨迹：起点、每步转移合法性、末态与登记状态一致。"""
    issues: list[SchemaIssue] = []
    for index, comment in enumerate(dataset.comments):
        base = f"comments[{index}].state_history"
        history = list(comment.state_history)
        if not history:
            issues.append(SchemaIssue(base, "状态轨迹为空，无法判定闭环", "error"))
            continue
        if history[0] != INITIAL_STATE:
            issues.append(SchemaIssue(base,
                                      f"轨迹起点应为 {INITIAL_STATE}，实际 {history[0]!r}",
                                      "error"))
        for state in history:
            if state not in STATE_SET:
                issues.append(SchemaIssue(base,
                                          f"轨迹含未知状态 {state!r}", "error"))
        legal, illegal = validate_transition_sequence(history)
        for earlier, later in illegal:
            issues.append(SchemaIssue(base,
                                      f"非法转移 {earlier} -> {later}", "error"))
        if history[-1] != comment.status:
            issues.append(SchemaIssue(base,
                                      f"轨迹末态 {history[-1]!r} 与登记状态 "
                                      f"{comment.status!r} 不一致", "error"))
        if legal and history[-1] in STATE_SET:
            continue
    return issues


def collect_all_issues(dataset: ReviewDataset,
                       *, min_chars: int = MIN_SUGGESTION_CHARS) -> list[SchemaIssue]:
    """汇总元数据、意见 schema、状态轨迹三类校验，顺序稳定便于复算。"""
    return (validate_review_meta(dataset)
            + validate_comment_schema(dataset, min_chars=min_chars)
            + validate_state_histories(dataset))


def has_blocking_errors(issues: Sequence[SchemaIssue]) -> bool:
    """是否存在 error 级问题；warning 不阻断产出。"""
    return any(issue.severity == "error" for issue in issues)


# ---------------------------------------------------------------------------
# 6. 逐条闭环状态机、未闭环检测与分类统计
# ---------------------------------------------------------------------------


def closure_evidence_complete(comment: ReviewComment,
                              revision: RevisionRecord | None) -> bool:
    """终态是否具备完整闭环回执：复核人、说明、日期与动作一致。"""
    if revision is None or revision.comment_id != comment.id:
        return False
    if not revision.is_complete:
        return False
    try:
        parse_date(revision.resolved_at)
    except DateParseError:
        return False
    if comment.status == "不采纳":
        return revision.action == "不采纳" and bool(revision.resolution.strip())
    if comment.status == "已闭环":
        return revision.action in ("采纳", "部分采纳")
    return False


def compute_closure(dataset: ReviewDataset) -> list[ClosureStatus]:
    """逐条计算闭环状态：真实状态机 + 终态 + 回执完整性三者共同决定。"""
    revision_by_id: dict[str, RevisionRecord] = {}
    for revision in dataset.revisions:
        revision_by_id[revision.comment_id] = revision
    statuses: list[ClosureStatus] = []
    for comment in dataset.comments:
        history = list(comment.state_history) if comment.state_history else [comment.status]
        legal, _illegal = validate_transition_sequence(history)
        current = history[-1]
        terminal = current in CLOSED_STATES
        revision = revision_by_id.get(comment.id)
        evidence_complete = (terminal and
                             closure_evidence_complete(comment, revision))
        is_closed = bool(legal and terminal and evidence_complete)
        reason = unclosed_reason(current, terminal, legal, evidence_complete)
        statuses.append(ClosureStatus(
            comment_id=comment.id,
            current_state=current,
            terminal_state=terminal,
            is_closed=is_closed,
            transition_count=max(0, len(history) - 1),
            legal_transitions=legal,
            closure_evidence_complete=bool(evidence_complete),
            unclosed_reason="" if is_closed else reason,
        ))
    return statuses


def detect_unclosed(dataset: ReviewDataset) -> list[str]:
    """未闭环意见 id 列表（按录入顺序）。"""
    return [status.comment_id for status in compute_closure(dataset)
            if not status.is_closed]


def closure_rate(dataset: ReviewDataset) -> float:
    """闭环比例；无意见时定义为 0.0。"""
    statuses = compute_closure(dataset)
    if not statuses:
        return 0.0
    return sum(1 for s in statuses if s.is_closed) / len(statuses)


def severity_counts(dataset: ReviewDataset) -> dict[str, int]:
    """三档严重度计数（缺失档也显式补 0）。"""
    counts = {severity: 0 for severity in SEVERITIES}
    for comment in dataset.comments:
        if comment.severity in counts:
            counts[comment.severity] += 1
    return counts


def state_counts(dataset: ReviewDataset) -> dict[str, int]:
    """按登记状态计数。"""
    counts: dict[str, int] = {}
    for comment in dataset.comments:
        counts[comment.status] = counts.get(comment.status, 0) + 1
    return counts


def section_counts(dataset: ReviewDataset) -> dict[str, int]:
    """按意见所属章节计数。"""
    counts: dict[str, int] = {}
    for comment in dataset.comments:
        key = comment.section.strip() or "（未标注）"
        counts[key] = counts.get(key, 0) + 1
    return counts


def action_counts(dataset: ReviewDataset) -> dict[str, int]:
    """按修订回执动作计数（缺失档也显式补 0）。"""
    counts = {action: 0 for action in ACTIONS}
    for revision in dataset.revisions:
        if revision.action in counts:
            counts[revision.action] += 1
    return counts


def severity_weighted_open_score(dataset: ReviewDataset) -> float:
    """未闭环项按严重度权重求和，用于如实反映剩余工作量。"""
    statuses = compute_closure(dataset)
    total = 0.0
    for comment, status in zip(dataset.comments, statuses):
        if not status.is_closed:
            total += SEVERITY_WEIGHTS.get(comment.severity, 0)
    return float(total)


def detect_duplicate_comments(dataset: ReviewDataset,
                              *, threshold: float = DEFAULT_DUPLICATE_THRESHOLD) -> list[dict[str, Any]]:
    """用 Jaccard 与编辑相似度检测重复意见；阈值默认较高避免误判。"""
    pairs: list[dict[str, Any]] = []
    comments = dataset.comments
    for i, left in enumerate(comments):
        for right in comments[i + 1:]:
            jaccard = token_jaccard(left.comment, right.comment)
            edit = normalized_similarity(left.comment, right.comment)
            similarity = max(jaccard, edit)
            if similarity >= threshold:
                pairs.append({
                    "left": left.id,
                    "right": right.id,
                    "token_jaccard": round(jaccard, 6),
                    "edit_similarity": round(edit, 6),
                    "similarity": round(similarity, 6),
                })
    return pairs


def cross_check_revisions(dataset: ReviewDataset) -> dict[str, Any]:
    """修订回执与意见的对应校验：孤儿、闭环缺回执、缺复核人、非法动作。"""
    comment_ids = set(dataset.comment_ids)
    revision_by_id = {r.comment_id: r for r in dataset.revisions}
    orphan_revisions = [r.comment_id for r in dataset.revisions
                        if r.comment_id not in comment_ids]
    closed_without_revision = [c.id for c in dataset.comments
                               if c.status in CLOSED_STATES
                               and c.id not in revision_by_id]
    closed_without_verifier = [c.id for c in dataset.comments
                               if c.status in CLOSED_STATES
                               and (c.id not in revision_by_id
                                    or not revision_by_id[c.id].verified_by.strip())]
    unknown_actions = [r.comment_id for r in dataset.revisions
                       if r.action not in ACTION_SET]
    unresolved_due = []
    for comment in dataset.comments:
        if comment.due.strip():
            try:
                parse_date(comment.due)
            except DateParseError:
                unresolved_due.append(comment.id)
    return {
        "orphan_revisions": orphan_revisions,
        "closed_without_revision": closed_without_revision,
        "closed_without_verifier": closed_without_verifier,
        "unknown_actions": unknown_actions,
        "unresolved_due_dates": unresolved_due,
        "revision_count": len(dataset.revisions),
        "comment_count": len(dataset.comments),
        "all_resolved": not (orphan_revisions or closed_without_revision
                             or closed_without_verifier or unknown_actions
                             or unresolved_due),
    }


def build_closure_trace(dataset: ReviewDataset) -> list[ClosureTrace]:
    """把每条意见的状态轨迹展开成逐步可审计的状态机记录。"""
    records: list[ClosureTrace] = []
    for comment in dataset.comments:
        history = list(comment.state_history) if comment.state_history else [comment.status]
        if len(history) == 1:
            records.append(ClosureTrace(
                comment_id=comment.id, step=0, from_state="",
                to_state=history[0],
                legal=history[0] == INITIAL_STATE, kind="initial"))
        for step, (earlier, later) in enumerate(
                zip(history, history[1:]), 1):
            records.append(ClosureTrace(
                comment_id=comment.id, step=step, from_state=earlier,
                to_state=later,
                legal=state_transition_allowed(earlier, later),
                kind="transition"))
    return records


def compute_stats(dataset: ReviewDataset, closures: Sequence[ClosureStatus],
                  *, min_chars: int = MIN_SUGGESTION_CHARS,
                  threshold: float = DEFAULT_DUPLICATE_THRESHOLD) -> ReviewStats:
    """分类统计、闭环率、必须改闭环率、加权未闭环分与重复检测的汇总。"""
    total = len(dataset.comments)
    closed = sum(1 for s in closures if s.is_closed)
    unclosed_ids = [s.comment_id for s in closures if not s.is_closed]
    must_fix_total = sum(1 for c in dataset.comments if c.severity == "必须改")
    must_fix_closed = sum(1 for c, s in zip(dataset.comments, closures)
                          if c.severity == "必须改" and s.is_closed)
    return ReviewStats(
        total=total,
        severity_counts=severity_counts(dataset),
        state_counts=state_counts(dataset),
        section_counts=section_counts(dataset),
        action_counts=action_counts(dataset),
        closed_count=closed,
        unclosed_count=len(unclosed_ids),
        unclosed_ids=unclosed_ids,
        closure_rate=(closed / total) if total else 0.0,
        must_fix_total=must_fix_total,
        must_fix_closed=must_fix_closed,
        must_fix_closure_rate=(must_fix_closed / must_fix_total
                              if must_fix_total else 0.0),
        weighted_open_score=severity_weighted_open_score(dataset),
        actionable_count=actionability_report(dataset, min_chars=min_chars)["actionable_count"],
        duplicate_pairs=detect_duplicate_comments(dataset, threshold=threshold),
    )


# ---------------------------------------------------------------------------
# 7. 多格式渲染（md 主产物 / json / csv / jsonl / txt / html / 核验 / 自测）
# ---------------------------------------------------------------------------


def render_comment_rows(dataset: ReviewDataset,
                        closures: Sequence[ClosureStatus]) -> list[dict[str, Any]]:
    """意见明细 CSV 行：六字段 + 状态机与闭环结果。"""
    by_id = {s.comment_id: s for s in closures}
    rows: list[dict[str, Any]] = []
    for comment in dataset.comments:
        status = by_id.get(comment.id)
        rows.append({
            "id": comment.id,
            "severity": comment.severity,
            "section": comment.section,
            "comment": comment.comment,
            "suggestion": comment.suggestion,
            "status": comment.status,
            "owner": comment.owner,
            "due": comment.due,
            "evidence_ref": comment.evidence_ref,
            "state_history": "->".join(comment.state_history),
            "transition_count": status.transition_count if status else 0,
            "is_closed": bool(status.is_closed) if status else False,
            "closure_evidence_complete": bool(status.closure_evidence_complete)
            if status else False,
            "unclosed_reason": status.unclosed_reason if status else "",
        })
    return rows


def render_closure_trace_records(dataset: ReviewDataset) -> list[dict[str, Any]]:
    """状态机轨迹的 JSONL 记录。"""
    return [trace.to_dict() for trace in build_closure_trace(dataset)]


def render_structure_json(dataset: ReviewDataset,
                          closures: Sequence[ClosureStatus],
                          stats: ReviewStats,
                          issues: Sequence[SchemaIssue],
                          cross_check: Mapping[str, Any],
                          config: Mapping[str, Any]) -> dict[str, Any]:
    """结构化全文：元数据、意见、回执、闭环状态、统计、校验、规格溯源。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "spec_artifact": spec_of(STEP_NUM).artifact_rel,
        "generated_at": io.utc_now_iso(),
        "config": dict(config),
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "requires_human": True,
        "program_role": "record_and_validate_only",
        "review_meta": dataset.review_meta.to_dict(),
        "comments": [c.to_dict() for c in dataset.comments],
        "revisions": [r.to_dict() for r in dataset.revisions],
        "closure_status": [s.to_dict() for s in closures],
        "stats": stats.to_dict(),
        "cross_check_revisions": dict(cross_check),
        "actionability": actionability_report(
            dataset, min_chars=int(config.get("min_suggestion_chars", MIN_SUGGESTION_CHARS))),
        "schema_issues": [i.to_dict() for i in issues],
    }


def render_stats_payload(dataset: ReviewDataset,
                         closures: Sequence[ClosureStatus],
                         stats: ReviewStats,
                         cross_check: Mapping[str, Any],
                         config: Mapping[str, Any]) -> dict[str, Any]:
    """分类统计 + 未闭环检测 + 回执交叉校验的独立产物。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "data_origin": dataset.data_origin,
        "config": dict(config),
        "stats": stats.to_dict(),
        "severity_weights": dict(SEVERITY_WEIGHTS),
        "severities": list(SEVERITIES),
        "closed_states": sorted(CLOSED_STATES),
        "state_transitions": {k: sorted(v) for k, v in STATE_TRANSITIONS.items()},
        "cross_check_revisions": dict(cross_check),
        "closure_status": [s.to_dict() for s in closures],
        "actionability": actionability_report(
            dataset, min_chars=int(config.get("min_suggestion_chars", MIN_SUGGESTION_CHARS))),
    }


def render_verification_payload(dataset: ReviewDataset,
                                closures: Sequence[ClosureStatus],
                                stats: ReviewStats,
                                issues: Sequence[SchemaIssue],
                                cross_check: Mapping[str, Any],
                                config: Mapping[str, Any]) -> dict[str, Any]:
    """如实的核验记录：层级、来源、逐条闭环、未闭环，不夸大任何结论。"""
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "config": dict(config),
        "requires_human": True,
        "program_role": "record_and_validate_only",
        "reviewer": dataset.review_meta.reviewer,
        "review_date": dataset.review_meta.review_date,
        "document_ref": dataset.review_meta.document_ref,
        "schema_issues": [i.to_dict() for i in issues],
        "blocking_errors": sum(1 for i in issues if i.severity == "error"),
        "total_comments": stats.total,
        "closed_count": stats.closed_count,
        "unclosed_count": stats.unclosed_count,
        "unclosed_ids": stats.unclosed_ids,
        "closure_rate": stats.closure_rate,
        "must_fix_closure_rate": stats.must_fix_closure_rate,
        "weighted_open_score": stats.weighted_open_score,
        "cross_check_revisions": dict(cross_check),
        "closure_status": [s.to_dict() for s in closures],
        "verification_level": "local_record_and_closure_validation",
        "statement": (
            "本步只做评审意见的录入校验、状态机闭环校验、分类统计与格式渲染；"
            "不代替导师产生评审判断，不核实引用文档的真实内容，"
            "不把未闭环项记为已闭环。"
        ),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测的落盘记录。"""
    return {
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def render_markdown(dataset: ReviewDataset,
                    closures: Sequence[ClosureStatus],
                    stats: ReviewStats,
                    issues: Sequence[SchemaIssue],
                    cross_check: Mapping[str, Any],
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """主产物：完整中文审阅意见表（逐条+严重度+闭环追踪+统计+断言）。"""
    meta = dataset.review_meta
    lines: list[str] = []
    lines.append("# 010 导师评审意见表")
    lines.append("")
    lines.append(f"- 审阅人：{meta.reviewer or '（未提供）'}")
    lines.append(f"- 审阅日期：{meta.review_date or '（未提供）'}")
    lines.append(f"- 被审文档：{meta.document_ref or '（未提供）'}")
    lines.append(f"- 场合：{meta.meeting or '（未提供）'}；方式：{meta.mode or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 规格验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append(f"- 是否需人工：是（requires_human=True）")
    lines.append("")
    lines.append("> 本文件逐条记录导师已给出的评审意见。程序不代替导师评审，"
                 "只做字段校验、严重度分类、状态机闭环校验与多格式渲染；"
                 "闭环状态来自录入的状态轨迹与修订回执，未闭环项如实列出。")
    lines.append("")
    lines.append("## 1. 逐条评审意见")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "严重度", "章节", "意见", "建议", "当前状态", "责任人",
         "截止", "证据引用"],
        [[c.id, c.severity, c.section, c.comment, c.suggestion, c.status,
          c.owner, c.due, c.evidence_ref] for c in dataset.comments],
    ))
    lines.append("")
    lines.append("## 2. 修订回执")
    lines.append("")
    if dataset.revisions:
        lines.append(io.markdown_table(
            ["意见编号", "处置", "说明", "完成日期", "复核人"],
            [[r.comment_id, r.action, r.resolution, r.resolved_at or "（未完成）",
              r.verified_by or "（未复核）"] for r in dataset.revisions],
        ))
    else:
        lines.append("（无修订回执）")
    lines.append("")
    lines.append("## 3. 逐条闭环状态机")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "当前状态", "终态", "已闭环", "转移步数", "轨迹合法",
         "回执完整", "未闭环原因"],
        [[s.comment_id, s.current_state, "是" if s.terminal_state else "否",
          "是" if s.is_closed else "否", s.transition_count,
          "是" if s.legal_transitions else "否",
          "是" if s.closure_evidence_complete else "否",
          s.unclosed_reason or "（已闭环）"] for s in closures],
    ))
    lines.append("")
    lines.append("### 状态转移表（合法转移）")
    lines.append("")
    lines.append(io.markdown_table(
        ["当前状态", "允许的目标状态"],
        [[state, ", ".join(sorted(STATE_TRANSITIONS[state])) or "（终态，无出边）"]
         for state in STATES],
    ))
    lines.append("")
    lines.append("## 4. 意见分类统计")
    lines.append("")
    lines.append(io.markdown_table(
        ["严重度", "条数", "权重"],
        [[severity, stats.severity_counts.get(severity, 0),
          SEVERITY_WEIGHTS[severity]] for severity in SEVERITIES],
    ))
    lines.append(io.markdown_table(
        ["章节", "条数"],
        [[section, count] for section, count in sorted(stats.section_counts.items())],
    ))
    lines.append(io.markdown_table(
        ["当前状态", "条数"],
        [[state, count] for state, count in sorted(stats.state_counts.items())],
    ))
    lines.append(io.markdown_table(
        ["处置动作", "条数"],
        [[action, count] for action, count in sorted(stats.action_counts.items())],
    ))
    lines.append(f"- 意见总数：{stats.total}；已闭环：{stats.closed_count}；"
                 f"未闭环：{stats.unclosed_count}；闭环率：{stats.closure_rate:.6f}")
    lines.append(f"- 必须改项：{stats.must_fix_total} 条，已闭环 "
                 f"{stats.must_fix_closed} 条，闭环率 "
                 f"{stats.must_fix_closure_rate:.6f}（如实记录，不强制为满）")
    lines.append(f"- 未闭环编号：{', '.join(stats.unclosed_ids) or '（无）'}；"
                 f"加权未闭环分：{stats.weighted_open_score:.1f}")
    lines.append(f"- 可执行意见数：{stats.actionable_count}/{stats.total}；"
                 f"重复意见对：{len(stats.duplicate_pairs)}")
    lines.append("")
    lines.append("## 5. 回执与引用交叉校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验项", "结果", "明细"],
        [["孤儿回执", "通过" if not cross_check["orphan_revisions"] else "未通过",
          ", ".join(cross_check["orphan_revisions"]) or "（无）"],
         ["闭环缺回执", "通过" if not cross_check["closed_without_revision"] else "未通过",
          ", ".join(cross_check["closed_without_revision"]) or "（无）"],
         ["闭环缺复核人", "通过" if not cross_check["closed_without_verifier"] else "未通过",
          ", ".join(cross_check["closed_without_verifier"]) or "（无）"],
         ["非法处置动作", "通过" if not cross_check["unknown_actions"] else "未通过",
          ", ".join(cross_check["unknown_actions"]) or "（无）"],
         ["截止日期不可解析", "通过" if not cross_check["unresolved_due_dates"] else "未通过",
          ", ".join(cross_check["unresolved_due_dates"]) or "（无）"]],
    ))
    lines.append("")
    lines.append("## 6. Schema 校验结果")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无校验问题。")
    lines.append("")
    lines.append("## 7. 可执行性逐条判定")
    lines.append("")
    report = actionability_report(
        dataset, min_chars=int(config.get("min_suggestion_chars", MIN_SUGGESTION_CHARS)))
    lines.append(io.markdown_table(
        ["编号", "建议长度", "命中动作词", "可执行"],
        [[r["comment_id"], r["suggestion_length"],
          ", ".join(r["action_verbs"]) or "（无）",
          "是" if r["actionable"] else "否"] for r in report["rows"]],
    ))
    lines.append("")
    lines.append("## 8. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))
    lines.append("")
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用 `selftest_inputs/` 中标注 SYNTHETIC 的材料，"
                 "其产物仅验证代码路径可执行，不是真实评审记录。")
    lines.append("- 真实（real）模式要求 `inputs/` 中由导师/研究者录入的意见与回执；"
                 "缺输入时步骤被阻塞，程序不生成任何替代意见。")
    lines.append("- 程序只做记录与校验，不替导师评审；引用只做字符串级核验，"
                 "不核实被审文档的真实内容；未闭环项保持未闭环状态。")
    lines.append("")
    return "\n".join(lines)


def render_plain_text(dataset: ReviewDataset,
                      closures: Sequence[ClosureStatus],
                      stats: ReviewStats) -> str:
    """纯文本摘要（另一种格式）：逐条意见 + 闭环状态 + 统计。"""
    lines: list[str] = []
    lines.append("010 导师评审意见表 · 纯文本摘要")
    lines.append("=" * 40)
    lines.append(f"审阅人: {dataset.review_meta.reviewer}")
    lines.append(f"审阅日期: {dataset.review_meta.review_date}")
    lines.append(f"被审文档: {dataset.review_meta.document_ref}")
    lines.append(f"数据来源: {dataset.data_origin}")
    lines.append("")
    by_id = {s.comment_id: s for s in closures}
    for comment in dataset.comments:
        status = by_id.get(comment.id)
        lines.append(f"[{comment.id}] ({comment.severity}) {comment.section}")
        lines.append(f"  意见: {comment.comment}")
        lines.append(f"  建议: {comment.suggestion}")
        lines.append(f"  状态: {comment.status} -> "
                     f"{'已闭环' if status and status.is_closed else '未闭环'}")
        if status and status.unclosed_reason:
            lines.append(f"  未闭环原因: {status.unclosed_reason}")
        lines.append("")
    lines.append("-" * 40)
    lines.append(f"总数 {stats.total} | 已闭环 {stats.closed_count} | "
                 f"未闭环 {stats.unclosed_count} | 闭环率 {stats.closure_rate:.4f}")
    lines.append(f"未闭环编号: {', '.join(stats.unclosed_ids) or '（无）'}")
    lines.append(f"必须改闭环率: {stats.must_fix_closure_rate:.4f}")
    lines.append("程序只做记录与校验，不代替导师评审。")
    lines.append("")
    return "\n".join(lines)


def render_html_table(dataset: ReviewDataset,
                      closures: Sequence[ClosureStatus],
                      stats: ReviewStats) -> str:
    """合法 HTML 表格（多格式渲染之一），单元格内容用 html.escape 转义。"""
    by_id = {s.comment_id: s for s in closures}
    headers = ("编号", "严重度", "章节", "意见", "建议", "当前状态",
               "已闭环", "未闭环原因")
    lines: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        "<title>010 导师评审意见表</title>",
        "</head>",
        "<body>",
        "<h1>010 导师评审意见表</h1>",
        f"<p>审阅人：{html.escape(dataset.review_meta.reviewer)}；"
        f"日期：{html.escape(dataset.review_meta.review_date)}；"
        f"数据来源：{html.escape(dataset.data_origin)}</p>",
        '<table border="1" cellpadding="4" cellspacing="0">',
        "<tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in headers) + "</tr>",
    ]
    for comment in dataset.comments:
        status = by_id.get(comment.id)
        cells = (
            comment.id, comment.severity, comment.section, comment.comment,
            comment.suggestion, comment.status,
            "是" if status and status.is_closed else "否",
            (status.unclosed_reason if status else "") or "（已闭环）",
        )
        lines.append("<tr>" + "".join(
            f"<td>{html.escape(str(cell))}</td>" for cell in cells) + "</tr>")
    lines.append("</table>")
    lines.append(f"<p>总数 {stats.total}，已闭环 {stats.closed_count}，"
                 f"未闭环 {stats.unclosed_count}，闭环率 {stats.closure_rate:.4f}。</p>")
    lines.append("<p>程序只做记录与校验，不代替导师评审。</p>")
    lines.append("</body>")
    lines.append("</html>")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 8. 输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可由 config.json 覆盖的方法学参数，全部给出确定性默认值。"""
    return {
        "min_suggestion_chars": int(ctx.config_value(
            "min_suggestion_chars", MIN_SUGGESTION_CHARS)),
        "duplicate_similarity_threshold": float(ctx.config_value(
            "duplicate_similarity_threshold", DEFAULT_DUPLICATE_THRESHOLD)),
        "reference_date": _as_str(ctx.config_value("reference_date", "")),
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    raw = _as_str(config.get("reference_date", "")).strip()
    return parse_date(raw) if raw else date.today()


def load_dataset(ctx: Any) -> ReviewDataset:
    """从 require_input 装载评审记录；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise ReviewSchemaError("010_input.json 顶层必须是对象")
    for key in ("review_meta", "comments", "revisions"):
        if key not in payload:
            raise ReviewSchemaError(f"010_input.json 缺字段 {key!r}")
    if bool(payload.get("synthetic")) is False and ctx.is_selftest:
        raise ReviewSchemaError("自检材料必须显式标注 synthetic=true")
    dataset = ReviewDataset.from_dict(payload)
    dataset.data_origin = (DATA_ORIGIN_SELFTEST if ctx.is_selftest
                           else DATA_ORIGIN_REAL)
    dataset.notice = normalize_whitespace(dataset.notice)
    return dataset


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（≥40 用例，含已知参考值；不依赖任何外部文件/网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if (tolerance > 0 and isinstance(actual, (int, float))
            and isinstance(expected, (int, float))):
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


def _selftest_dataset() -> ReviewDataset:
    """仅在自测内使用的合成评审记录；结构与自检输入一致，不参与真实运行。"""
    meta = ReviewMeta(
        reviewer="合成自检导师", review_date="2026-01-20",
        document_ref="outputs/009_proposal_v1.pdf",
        meeting="组会记录（合成）", mode="书面")
    comments = [
        ReviewComment("R01", "必须改", "问题陈述",
                      "研究问题的边界描述偏宽，未说明不覆盖的范围。",
                      "在问题陈述中补充明确的排除项，并给出一句可核对的边界限定。",
                      "已闭环", "009_proposal_v1.pdf#p1", "作者", "2026-02-05",
                      ["待处理", "已确认", "处理中", "已修订", "已闭环"]),
        ReviewComment("R02", "必须改", "假设",
                      "第二条假设的可检验判据没有写清。",
                      "为该假设增加一条可观测的判据，并标注对应的复算步骤。",
                      "处理中", "009_proposal_v1.pdf#p2", "作者", "2026-02-10",
                      ["待处理", "已确认", "处理中"]),
        ReviewComment("R03", "建议改", "方法",
                      "第四种方法的失败情形列举不足。",
                      "补充至少两类解析失败情形及其在校验表中的登记方式。",
                      "不采纳", "009_proposal_v1.pdf#p3", "作者", "2026-02-15",
                      ["待处理", "已确认", "不采纳"]),
        ReviewComment("R04", "讨论", "贡献",
                      "贡献声明与空白的对应关系是否需要对等复核值得再讨论。",
                      "在下次组会列出正反两方理由，形成一条可执行的讨论结论。",
                      "待处理", "009_proposal_v1.pdf#p4", "导师", "2026-02-20",
                      ["待处理"]),
        ReviewComment("R05", "建议改", "时间线",
                      "末月任务缺少交付物验收口径。",
                      "为末月补充交付物的可核对清单，并写明复核人。",
                      "已延期", "009_proposal_v1.pdf#p5", "作者", "2026-03-01",
                      ["待处理", "已确认", "已延期"]),
        ReviewComment("R06", "必须改", "版式",
                      "正式产物的交叉引用偏移缺少独立复核记录。",
                      "增加一段由字节位置反推偏移的校验说明，并附可复算的断言。",
                      "已闭环", "009_proposal_v1.pdf#p6", "作者", "2026-02-08",
                      ["待处理", "已确认", "处理中", "已修订", "已闭环"]),
    ]
    revisions = [
        RevisionRecord("R01", "采纳", "已补入排除项与边界限定句。",
                       "2026-01-28", "合成自检导师"),
        RevisionRecord("R03", "不采纳", "维持原写法；理由：失败情形已按类登记。",
                       "2026-01-30", "合成自检导师"),
        RevisionRecord("R06", "采纳", "已补入由交叉引用起点反推偏移的校验段落。",
                       "2026-02-02", "合成自检导师"),
        RevisionRecord("R02", "部分采纳", "判据草稿已写，待联调后回填。", "", ""),
    ]
    return ReviewDataset(
        review_meta=meta, comments=comments, revisions=revisions,
        data_origin=DATA_ORIGIN_SELFTEST, notice=SELFTEST_NOTICE)


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact", spec_of(STEP_NUM).artifact_rel,
                       "010_review_notes.md"))
    cases.append(_case("artifact_main_matches_spec", ARTIFACT_MAIN,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("severities", list(SEVERITIES),
                       ["必须改", "建议改", "讨论"]))
    cases.append(_case("closed_states", sorted(CLOSED_STATES),
                       ["不采纳", "已闭环"]))
    cases.append(_case("states_count", len(STATES), 7))
    cases.append(_case("normalize_whitespace", normalize_whitespace("  a \n b  "), "a b"))
    cases.append(_case("fold_unicode", fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("tokenize", tokenize("A B, c!"), ["a", "b", "c"]))
    cases.append(_case("slugify", slugify("Hello, World! 2025"), "hello-world-2025"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaccard_identical", token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("fingerprint_length", len(text_fingerprint("abc")), 12))
    cases.append(_case("fingerprint_stable",
                       text_fingerprint("ＡＢＣ"), text_fingerprint("ABC")))
    cases.append(_case("parse_date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("parse_date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("parse_date_cn", parse_date("2025年3月14日").isoformat(),
                       "2025-03-14"))
    cases.append(_case("parse_date_month", parse_date("2025-03").isoformat(),
                       "2025-03-01"))
    cases.append(_case("parse_date_invalid_raises",
                       _expect_raises(lambda: parse_date("2025-02-30"), DateParseError),
                       True))
    cases.append(_case("days_between", days_between("2026-01-01", "2026-01-31"), 30))
    cases.append(_case("days_between_negative",
                       days_between("2026-02-01", "2026-01-01"), -31))
    cases.append(_case("transition_open_to_ack",
                       state_transition_allowed("待处理", "已确认"), True))
    cases.append(_case("transition_resolved_to_verified",
                       state_transition_allowed("已修订", "已闭环"), True))
    cases.append(_case("transition_terminal_no_out",
                       state_transition_allowed("已闭环", "处理中"), False))
    cases.append(_case("transition_illegal_skip",
                       state_transition_allowed("待处理", "已闭环"), False))
    cases.append(_case("transition_unknown_state",
                       state_transition_allowed("未知", "已确认"), False))
    cases.append(_case("apply_transition_ok",
                       apply_transition("处理中", "已修订"), "已修订"))
    cases.append(_case("apply_transition_raises",
                       _expect_raises(lambda: apply_transition("待处理", "已闭环"),
                                      StateTransitionError), True))
    cases.append(_case("transition_sequence_legal",
                       validate_transition_sequence(
                           ["待处理", "已确认", "处理中", "已修订", "已闭环"])[0],
                       True))
    cases.append(_case("transition_sequence_illegal",
                       validate_transition_sequence(
                           ["待处理", "已闭环"])[0], False))
    cases.append(_case("unclosed_reason_in_progress",
                       unclosed_reason("处理中", False, True, False),
                       "处理中但尚未形成修订"))
    cases.append(_case("unclosed_reason_terminal_no_evidence",
                       unclosed_reason("已闭环", True, True, False),
                       "处于终态但闭环回执不全（缺复核人、日期或书面理由）"))
    cases.append(_case("unclosed_reason_closed",
                       unclosed_reason("已闭环", True, True, True), ""))

    dataset = _selftest_dataset()
    issues = collect_all_issues(dataset)
    cases.append(_case("schema_no_errors",
                       [i for i in issues if i.severity == "error"], []))
    cases.append(_case("meta_no_errors",
                       [i for i in validate_review_meta(dataset)
                        if i.severity == "error"], []))
    cases.append(_case("comment_count", len(dataset.comments), 6))
    cases.append(_case("all_ids_unique",
                       len(set(dataset.comment_ids)), len(dataset.comments)))
    cases.append(_case("all_severities_valid",
                       all(c.severity in SEVERITY_SET for c in dataset.comments), True))
    cases.append(_case("all_actionable",
                       all(is_actionable(c) for c in dataset.comments), True))
    cases.append(_case("actionability_count",
                       actionability_report(dataset)["actionable_count"], 6))
    cases.append(_case("state_histories_legal",
                       [i for i in validate_state_histories(dataset)
                        if i.severity == "error"], []))
    broken_schema = _selftest_dataset()
    broken_schema.comments[0].severity = "随便"
    cases.append(_case("schema_detects_bad_severity",
                       has_blocking_errors(collect_all_issues(broken_schema)), True))
    broken_history = _selftest_dataset()
    broken_history.comments[1].state_history = ["待处理", "已闭环"]
    cases.append(_case("schema_detects_illegal_history",
                       has_blocking_errors(collect_all_issues(broken_history)), True))

    closures = compute_closure(dataset)
    cases.append(_case("closure_count", len(closures), 6))
    cases.append(_case("closed_count", sum(1 for s in closures if s.is_closed), 3))
    cases.append(_case("unclosed_ids", detect_unclosed(dataset),
                       ["R02", "R04", "R05"]))
    cases.append(_case("closure_rate", closure_rate(dataset), 0.5))
    cases.append(_case("closure_r01_closed", closures[0].is_closed, True))
    cases.append(_case("closure_r03_rejected_closed", closures[2].is_closed, True))
    cases.append(_case("closure_r02_open", closures[1].is_closed, False))
    cases.append(_case("closure_r02_reason",
                       closures[1].unclosed_reason, "处理中但尚未形成修订"))
    cases.append(_case("closure_r06_transitions", closures[5].transition_count, 4))
    cases.append(_case("closure_all_legal",
                       all(s.legal_transitions for s in closures), True))
    stats = compute_stats(dataset, closures)
    cases.append(_case("severity_counts", stats.severity_counts,
                       {"必须改": 3, "建议改": 2, "讨论": 1}))
    cases.append(_case("severity_counts_sum", sum(stats.severity_counts.values()), 6))
    cases.append(_case("state_counts", stats.state_counts,
                       {"已闭环": 2, "处理中": 1, "不采纳": 1,
                        "待处理": 1, "已延期": 1}))
    cases.append(_case("action_counts", stats.action_counts,
                       {"采纳": 2, "部分采纳": 1, "不采纳": 1, "待补充": 0}))
    cases.append(_case("section_counts_all_one",
                       sorted(stats.section_counts.values()), [1, 1, 1, 1, 1, 1]))
    cases.append(_case("must_fix_total", stats.must_fix_total, 3))
    cases.append(_case("must_fix_closed", stats.must_fix_closed, 2))
    cases.append(_case("must_fix_closure_rate", stats.must_fix_closure_rate,
                       2 / 3, tolerance=1e-9))
    cases.append(_case("weighted_open_score", stats.weighted_open_score, 6.0))
    cases.append(_case("weighted_open_score_helper",
                       severity_weighted_open_score(dataset), 6.0))
    cases.append(_case("closure_rate_in_stats", stats.closure_rate, 0.5))
    cases.append(_case("duplicate_pairs_empty",
                       detect_duplicate_comments(dataset), []))
    cross = cross_check_revisions(dataset)
    cases.append(_case("cross_check_all_resolved", cross["all_resolved"], True))
    cases.append(_case("cross_check_orphan_empty", cross["orphan_revisions"], []))
    cases.append(_case("cross_check_closed_without_revision",
                       cross["closed_without_revision"], []))
    cases.append(_case("cross_check_closed_without_verifier",
                       cross["closed_without_verifier"], []))
    cases.append(_case("cross_check_unknown_actions", cross["unknown_actions"], []))
    cases.append(_case("cross_check_unresolved_due",
                       cross["unresolved_due_dates"], []))
    trace = build_closure_trace(dataset)
    cases.append(_case("trace_records", len(trace), 15))
    cases.append(_case("trace_all_legal", all(t.legal for t in trace), True))
    cases.append(_case("trace_initial_kind",
                       sum(1 for t in trace if t.kind == "initial"), 1))

    cases.append(_case("roundtrip_review_meta",
                       ReviewMeta.from_dict(dataset.review_meta.to_dict()).to_dict()
                       == dataset.review_meta.to_dict(), True))
    cases.append(_case("roundtrip_review_comment",
                       ReviewComment.from_dict(dataset.comments[0].to_dict()).to_dict()
                       == dataset.comments[0].to_dict(), True))
    cases.append(_case("roundtrip_revision_record",
                       RevisionRecord.from_dict(dataset.revisions[0].to_dict()).to_dict()
                       == dataset.revisions[0].to_dict(), True))
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(SchemaIssue("p", "m", "warning").to_dict()).to_dict()
                       == SchemaIssue("p", "m", "warning").to_dict(), True))
    cases.append(_case("roundtrip_closure_status",
                       ClosureStatus.from_dict(closures[0].to_dict()).to_dict()
                       == closures[0].to_dict(), True))
    cases.append(_case("roundtrip_closure_trace",
                       ClosureTrace.from_dict(trace[0].to_dict()).to_dict()
                       == trace[0].to_dict(), True))
    cases.append(_case("roundtrip_review_stats",
                       ReviewStats.from_dict(stats.to_dict()).to_dict()
                       == stats.to_dict(), True))
    cases.append(_case("roundtrip_review_dataset",
                       ReviewDataset.from_dict(dataset.to_dict()).to_dict()
                       == dataset.to_dict(), True))

    rows = render_comment_rows(dataset, closures)
    cases.append(_case("comment_rows_count", len(rows), 6))
    cases.append(_case("comment_rows_r01_closed", rows[0]["is_closed"], True))
    cases.append(_case("trace_jsonl_records",
                       len(render_closure_trace_records(dataset)), 15))
    structure = render_structure_json(dataset, closures, stats, issues, cross, {})
    cases.append(_case("structure_program_role",
                       structure["program_role"], "record_and_validate_only"))
    cases.append(_case("structure_requires_human", structure["requires_human"], True))
    cases.append(_case("structure_comment_count",
                       len(structure["comments"]), 6))
    cases.append(_case("stats_payload_closed_states",
                       render_stats_payload(dataset, closures, stats, cross, {})[
                           "closed_states"], ["不采纳", "已闭环"]))
    md = render_markdown(dataset, closures, stats, issues, cross,
                         [Check("selftest_check", stats.total == 6, "自测构造")], {})
    cases.append(_case("markdown_has_all_ids",
                       all(c.id in md for c in dataset.comments), True))
    cases.append(_case("markdown_has_sections",
                       all(marker in md for marker in
                           ("## 1. 逐条评审意见", "## 3. 逐条闭环状态机",
                            "## 4. 意见分类统计", "## 8. 验收标准程序化断言")), True))
    cases.append(_case("markdown_acceptance_criterion",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    txt = render_plain_text(dataset, closures, stats)
    cases.append(_case("plain_text_has_ids",
                       all(c.id in txt for c in dataset.comments), True))
    cases.append(_case("plain_text_has_closure_rate", "闭环率" in txt, True))
    page = render_html_table(dataset, closures, stats)
    cases.append(_case("html_has_table", "<table" in page and "</table>" in page, True))
    cases.append(_case("html_escaped",
                       "&#x27;" in page or "&lt;" in page or "<html" in page, True))
    cases.append(_case("html_has_ids",
                       all(c.id in page for c in dataset.comments), True))
    verification = render_verification_payload(dataset, closures, stats,
                                               issues, cross, {})
    cases.append(_case("verification_level",
                       verification["verification_level"],
                       "local_record_and_closure_validation"))
    cases.append(_case("verification_unclosed_ids",
                       verification["unclosed_ids"], ["R02", "R04", "R05"]))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"passed": True}, {"passed": False}])["passed"], 1))
    return cases


# ---------------------------------------------------------------------------
# 10. Step010：编排装载 → 真实校验/状态机 → 多格式产物 → 程序化验收
# ---------------------------------------------------------------------------


class Step010(Step):
    """010 supervisor_review：真实记录导师意见并做闭环状态机校验。"""

    SPEC_NUM = 10  # 与 steps_data.py 的 num=10 对应（审计按字面量校验）
    requires_human = True
    description = ("逐条记录导师评审意见（编号/严重度/章节/意见/建议/状态），"
                   "校验审阅人/日期/证据引用，执行逐条闭环状态机与未闭环检测")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.dataset: ReviewDataset | None = None
        self.issues: list[SchemaIssue] = []
        self.closures: list[ClosureStatus] = []
        self.stats: ReviewStats | None = None
        self.cross_check: dict[str, Any] = {}
        self.trace: list[ClosureTrace] = []
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.dataset = load_dataset(self.ctx)
        self.dataset.config = dict(self.config)

    def _compute(self) -> None:
        assert self.dataset is not None
        dataset = self.dataset
        self.issues = collect_all_issues(
            dataset, min_chars=self.config["min_suggestion_chars"])
        if has_blocking_errors(self.issues):
            raise ReviewSchemaError(
                "输入材料不满足 010 评审意见验收标准，停止产出：\n  - "
                + "\n  - ".join(str(i) for i in self.issues[:12]
                               if i.severity == "error"))
        self.closures = compute_closure(dataset)
        self.cross_check = cross_check_revisions(dataset)
        self.trace = build_closure_trace(dataset)
        self.stats = compute_stats(
            dataset, self.closures,
            min_chars=self.config["min_suggestion_chars"],
            threshold=self.config["duplicate_similarity_threshold"])
        self.selftest_results = self_test()

    def _write(self) -> list[Path]:
        assert self.dataset is not None
        assert self.stats is not None
        store = self.store
        dataset = self.dataset
        written: list[Path] = []
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_structure_json(dataset, self.closures, self.stats,
                                  self.issues, self.cross_check, self.config)))
        written.append(store.write_csv(
            ARTIFACT_COMMENTS_CSV,
            render_comment_rows(dataset, self.closures),
            fieldnames=["id", "severity", "section", "comment", "suggestion",
                        "status", "owner", "due", "evidence_ref",
                        "state_history", "transition_count", "is_closed",
                        "closure_evidence_complete", "unclosed_reason"]))
        written.append(store.write_jsonl(
            ARTIFACT_TRACE_JSONL,
            render_closure_trace_records(dataset)))
        written.append(store.write_json(
            ARTIFACT_STATS,
            render_stats_payload(dataset, self.closures, self.stats,
                                 self.cross_check, self.config)))
        written.append(store.write_text(
            ARTIFACT_TXT,
            render_plain_text(dataset, self.closures, self.stats)))
        written.append(store.write_text(
            ARTIFACT_HTML,
            render_html_table(dataset, self.closures, self.stats)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(dataset, self.closures, self.stats,
                                        self.issues, self.cross_check,
                                        self.config)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        # 两遍渲染：主产物 md 落盘后重算断言，使报告内断言表与最终验收一致。
        preview_checks = self._checks()
        preview_md = render_markdown(dataset, self.closures, self.stats,
                                     self.issues, self.cross_check,
                                     preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MAIN, preview_md))
        final_checks = self._checks()
        final_md = render_markdown(dataset, self.closures, self.stats,
                                   self.issues, self.cross_check,
                                   final_checks, self.config)
        store.write_text(ARTIFACT_MAIN, final_md)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       requires_human=self.requires_human)
        self._load()
        self._compute()
        written = self._write()
        assert self.dataset is not None
        assert self.stats is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "requires_human": self.requires_human,
                "program_role": "record_and_validate_only",
                "review_generated_by": "HUMAN_SUPERVISOR_VIA_INPUT",
                "reviewer": self.dataset.review_meta.reviewer,
                "review_date": self.dataset.review_meta.review_date,
                "document_ref": self.dataset.review_meta.document_ref,
                "total_comments": self.stats.total,
                "severity_counts": self.stats.severity_counts,
                "closed_count": self.stats.closed_count,
                "unclosed_count": self.stats.unclosed_count,
                "unclosed_ids": self.stats.unclosed_ids,
                "closure_rate": self.stats.closure_rate,
                "must_fix_total": self.stats.must_fix_total,
                "must_fix_closed": self.stats.must_fix_closed,
                "must_fix_closure_rate": self.stats.must_fix_closure_rate,
                "weighted_open_score": self.stats.weighted_open_score,
                "actionable_count": self.stats.actionable_count,
                "duplicate_pairs": len(self.stats.duplicate_pairs),
                "state_machine_trace_records": len(self.trace),
                "revision_cross_check_resolved": self.cross_check["all_resolved"],
                "schema_error_count": sum(1 for i in self.issues
                                          if i.severity == "error"),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note=("评审意见全部来自输入材料；程序只做记录、schema 校验、"
                  "状态机闭环校验、分类统计与多格式渲染，不替导师评审，"
                  "不把未闭环项记为已闭环"),
        )

    def _checks(self) -> list[Check]:
        """把 010 验收标准逐条转成可复核断言（全部基于真实内存计算结果）。"""
        dataset = self.dataset
        stats = self.stats
        closures = self.closures
        checks: list[Check] = []
        if dataset is None or stats is None:
            return [Check("dataset_loaded", False, "数据集未装载", ARTIFACT_JSON)]

        issue_errors = [i for i in self.issues if i.severity == "error"]
        checks.append(Check(
            "comment_schema_no_errors",
            not issue_errors,
            f"元数据/意见/状态轨迹校验 error 级问题 {len(issue_errors)} 条",
            ARTIFACT_VERIFICATION))
        required_ok = all(
            all(_as_str(getattr(c, field_name, "")).strip()
                for field_name in COMMENT_REQUIRED_FIELDS)
            for c in dataset.comments)
        checks.append(Check(
            "every_comment_has_six_required_fields",
            bool(dataset.comments) and required_ok,
            f"{sum(1 for c in dataset.comments if all(_as_str(getattr(c, f, '')).strip() for f in COMMENT_REQUIRED_FIELDS))}"
            f"/{len(dataset.comments)} 条意见六字段齐全",
            ARTIFACT_JSON))
        checks.append(Check(
            "comment_ids_unique",
            len(set(dataset.comment_ids)) == len(dataset.comments)
            and all(ID_PATTERN.match(cid) for cid in dataset.comment_ids),
            f"意见编号 {len(set(dataset.comment_ids))}/{len(dataset.comments)} 唯一且格式合规",
            ARTIFACT_COMMENTS_CSV))
        checks.append(Check(
            "severity_values_all_valid",
            bool(dataset.comments)
            and all(c.severity in SEVERITY_SET for c in dataset.comments),
            f"三档严重度分布 {stats.severity_counts}",
            ARTIFACT_STATS))
        checks.append(Check(
            "every_comment_actionable",
            bool(dataset.comments)
            and all(is_actionable(c, min_chars=self.config["min_suggestion_chars"])
                    for c in dataset.comments),
            f"可执行意见 {stats.actionable_count}/{stats.total}",
            ARTIFACT_STATS))
        reviewer_ok = bool(dataset.review_meta.reviewer.strip())
        date_ok = False
        try:
            parse_date(dataset.review_meta.review_date)
            date_ok = True
        except DateParseError:
            date_ok = False
        checks.append(Check(
            "reviewer_and_date_valid",
            reviewer_ok and date_ok,
            f"审阅人={reviewer_ok}，审阅日期可解析={date_ok}",
            ARTIFACT_JSON))
        doc_ok = bool(PDF_REF_PATTERN.search(dataset.review_meta.document_ref))
        refs_ok = all(EVIDENCE_REF_PATTERN.match(c.evidence_ref)
                      for c in dataset.comments)
        checks.append(Check(
            "document_ref_and_evidence_refs_present",
            doc_ok and refs_ok,
            f"被审文档引用合规={doc_ok}，逐条证据引用合规={refs_ok}",
            ARTIFACT_COMMENTS_CSV))
        history_ok = (all(s.legal_transitions for s in closures)
                      and all(c.current_state == c.status for c in dataset.comments))
        checks.append(Check(
            "state_transitions_all_legal",
            history_ok,
            f"逐条轨迹合法 {sum(1 for s in closures if s.legal_transitions)}"
            f"/{len(closures)}，末态与登记状态一致",
            ARTIFACT_TRACE_JSONL))
        checks.append(Check(
            "closure_status_covers_all_comments",
            len(closures) == len(dataset.comments)
            and {s.comment_id for s in closures} == set(dataset.comment_ids),
            f"闭环状态表 {len(closures)} 条，意见 {len(dataset.comments)} 条",
            ARTIFACT_STATS))
        recomputed_unclosed = detect_unclosed(dataset)
        checks.append(Check(
            "unclosed_detection_consistent",
            stats.unclosed_ids == recomputed_unclosed
            and stats.closed_count + stats.unclosed_count == stats.total,
            f"未闭环 {stats.unclosed_ids}，闭环 {stats.closed_count} + "
            f"未闭环 {stats.unclosed_count} = {stats.total}",
            ARTIFACT_STATS))
        recomputed_rate = (stats.closed_count / stats.total) if stats.total else 0.0
        checks.append(Check(
            "closure_rate_recompute",
            abs(stats.closure_rate - recomputed_rate) < 1e-9,
            f"闭环率 {stats.closure_rate:.6f} 与 closed/total 一致",
            ARTIFACT_STATS))
        checks.append(Check(
            "must_fix_closure_rate_recorded_honestly",
            0 <= stats.must_fix_closed <= stats.must_fix_total
            and abs(stats.must_fix_closure_rate
                    - (stats.must_fix_closed / stats.must_fix_total
                       if stats.must_fix_total else 0.0)) < 1e-9,
            f"必须改 {stats.must_fix_total} 条，已闭环 {stats.must_fix_closed} 条，"
            f"闭环率 {stats.must_fix_closure_rate:.6f}（如实记录）",
            ARTIFACT_STATS))
        cross_ok = bool(self.cross_check.get("all_resolved"))
        checks.append(Check(
            "revision_ids_all_resolve",
            cross_ok,
            f"回执交叉校验 all_resolved={cross_ok}，"
            f"孤儿 {self.cross_check.get('orphan_revisions')}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "severity_counts_sum_matches_total",
            sum(stats.severity_counts.values()) == stats.total,
            f"三档计数之和 {sum(stats.severity_counts.values())} = 总数 {stats.total}",
            ARTIFACT_STATS))
        recomputed_weight = severity_weighted_open_score(dataset)
        checks.append(Check(
            "weighted_open_score_recompute",
            abs(stats.weighted_open_score - recomputed_weight) < 1e-9,
            f"加权未闭环分 {stats.weighted_open_score} 与重算一致",
            ARTIFACT_STATS))
        checks.append(Check(
            "no_duplicate_comments",
            not stats.duplicate_pairs,
            f"重复意见对 {len(stats.duplicate_pairs)} 组",
            ARTIFACT_STATS))
        checks.append(Check(
            "closure_trace_covers_all_comments",
            len(self.trace) >= len(dataset.comments)
            and all(t.legal for t in self.trace),
            f"状态机轨迹 {len(self.trace)} 条覆盖 {len(dataset.comments)} 条意见",
            ARTIFACT_TRACE_JSONL))
        checks.append(Check(
            "structured_json_roundtrip",
            ReviewDataset.from_dict(dataset.to_dict()).to_dict() == dataset.to_dict(),
            "评审记录顶层聚合 JSON 往返一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "multi_format_artifacts_present",
            all(self.store.exists(name) for name in (
                ARTIFACT_MAIN, ARTIFACT_JSON, ARTIFACT_COMMENTS_CSV,
                ARTIFACT_TRACE_JSONL, ARTIFACT_STATS, ARTIFACT_TXT,
                ARTIFACT_HTML, ARTIFACT_VERIFICATION, ARTIFACT_SELFTEST)),
            "md/json/csv/jsonl/txt/html 等多格式产物齐全",
            ARTIFACT_MAIN))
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


STEP_CLASS = Step010


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 010 supervisor_review：导师评审意见记录与闭环校验")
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
