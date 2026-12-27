# -*- coding: utf-8 -*-
"""步骤 038/100 · design_approval（设计审批）。

规格（来源 steps_data.py / SKILL.md，不复制假规格）:
- 职责: 导师确认设计能回答研究问题。
- 输入: 037 方法章节稿（可选读取）；研究者录入的设计审批材料 038_input.json。
- 输出: 设计确认记录。
- 产物: outputs/038_approval.md。
- 验收: 导师书面确认；未确认项列待办；通过 038 才进入阶段四。

本模块真实做什么:
1. 把审批材料解析成带 schema 的审批项（编号 / 类别 / 内容 / 证据引用 /
   导师确认布尔 / 确认人 / 确认日期 / 书面意见）；
2. 对"书面确认"做四要素强校验：确认布尔 + 确认人 + 有效日期 + 意见文本，
   缺一即判为未确认，程序绝不代替导师把未确认项改成已确认；
3. 实现阶段三到阶段四的门禁状态机：仅当全部必审项都通过书面确认才放行
   gate=OPEN，否则 gate=BLOCKED，并用程序化断言拦截任何阶段四动作；
4. 为未确认项自动生成整改行动项（编号 / 责任 / 优先级 / 来源审批项），
   并实现行动项闭环状态机（终态拒绝任何后续动作）；
5. 逐条记录导师意见并按严重度分类；记录审批轮次与版本指纹；
6. 校验审批人身份（角色 / 工号 / 邮箱）与确认日期格式；
7. 多格式渲染：Markdown 主报告 + 结构化 JSON + CSV 明细 + 行动项 JSONL。

明确不做什么:
- 不替导师做"批准"这一决定，confirmed 布尔一律来自录入材料；
- 不伪造 037 上游产物，缺失只如实记录；
- 不生成任何研究结论，不把本地格式校验说成已查证；
- 不写死任何合成数据到代码分支（自检材料只在 selftest_inputs/）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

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
# 1. 常量、枚举与正则（方法学默认参数可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 38
SLUG = "design_approval"

APPROVAL_INPUT = "038_input"

ARTIFACT_MD = "038_approval.md"
ARTIFACT_JSON = "038_approval.json"
ARTIFACT_ITEMS_CSV = "038_items.csv"
ARTIFACT_OPINIONS_CSV = "038_opinions.csv"
ARTIFACT_TASKS_JSONL = "038_tasks.jsonl"
ARTIFACT_GATE_JSON = "038_gate.json"
ARTIFACT_VERIFICATION = "038_verification.json"
ARTIFACT_SELFTEST = "038_self_test.json"

# 门禁状态机的两个稳定取值。BLOCKED 表示阶段四动作一律被拦截。
GATE_OPEN = "OPEN"
GATE_BLOCKED = "BLOCKED"
GATE_STATES = frozenset({GATE_OPEN, GATE_BLOCKED})

# 审批人角色白名单；可由 config_value("allowed_roles") 覆盖。
ALLOWED_ROLES = frozenset({
    "advisor", "co_advisor", "committee_chair", "principal_investigator",
})

# 意见严重度分级：从提示到阻断，顺序即排序权重。
SEVERITY_LEVELS = ("info", "minor", "major", "blocking")
SEVERITY_WEIGHT = {"info": 0.0, "minor": 1.0, "major": 2.5, "blocking": 4.0}
SEVERITY_PRIORITY = {"info": "P3", "minor": "P2", "major": "P1", "blocking": "P0"}

# 行动项闭环状态机：OPEN -> IN_PROGRESS -> RESOLVED/CLOSED。
TASK_OPEN = "OPEN"
TASK_IN_PROGRESS = "IN_PROGRESS"
TASK_RESOLVED = "RESOLVED"
TASK_CLOSED = "CLOSED"
TASK_STATES = frozenset({TASK_OPEN, TASK_IN_PROGRESS, TASK_RESOLVED, TASK_CLOSED})
TERMINAL_TASK_STATES = frozenset({TASK_RESOLVED, TASK_CLOSED})
TASK_TRANSITIONS = {
    TASK_OPEN: (TASK_IN_PROGRESS, TASK_CLOSED),
    TASK_IN_PROGRESS: (TASK_RESOLVED, TASK_OPEN, TASK_CLOSED),
    TASK_RESOLVED: (),
    TASK_CLOSED: (),
}

# 书面确认四要素的内部标签；强校验逐要素核对，缺一即降级为未确认。
CONFIRM_ELEMENTS = ("确认布尔", "确认人", "有效日期", "意见文本")

DEFAULT_REFERENCE_DATE = "2026-11-15"
DEFAULT_MIN_OPINION_CHARS = 4
DEFAULT_TASK_OWNER = "研究生（待导师指派）"

# 日期 / 身份 / 编号的编译期正则。
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
STAFF_ID_RE = re.compile(r"^[A-Z]{2,5}-\d{3,6}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ITEM_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")
OPINION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
PUNCT_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 阶段四动作标签（用于在门禁 BLOCKED 时生成拦截记录，不执行任何动作）。
PHASE4_ACTION_LABELS = (
    "进入阶段四：原始数据收集",
    "进入阶段四：系统实现",
    "进入阶段四：数据字典登记",
)


# ---------------------------------------------------------------------------
# 2. 领域异常类（区分输入不合规与程序错误）
# ---------------------------------------------------------------------------


class ApprovalSchemaError(ValueError):
    """审批材料的结构或字段不满足 schema，属于录入不合规。"""


class ConfirmationError(ValueError):
    """书面确认记录不合规（四要素缺失或自相矛盾）。"""


class IdentityError(ValueError):
    """审批人身份字段（角色/工号/邮箱）不合规。"""


class DateFormatError(ValueError):
    """确认日期不是严格有效的 YYYY-MM-DD 日历日期。"""


class GateBlockedError(RuntimeError):
    """门禁处于 BLOCKED 时尝试执行阶段四动作，被状态机拦截。"""


class TaskStateError(RuntimeError):
    """行动项闭环状态机拒绝非法或针对终态的状态转换。"""


# ---------------------------------------------------------------------------
# 3. 数据模型（dataclass，全部 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class ReviewerIdentity:
    """审批人（导师）身份记录。

    role 必须落在允许的角色集合内；staff_id 与 email 走格式校验；
    name 与 affiliation 只要求非空，不做任何身份真实性断言——程序不查证
    现实世界身份，只做录入层面的结构与格式校验。
    """

    name: str = ""
    role: str = ""
    staff_id: str = ""
    email: str = ""
    affiliation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "staff_id": self.staff_id,
            "email": self.email,
            "affiliation": self.affiliation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewerIdentity":
        return cls(
            name=str(payload.get("name", "")),
            role=str(payload.get("role", "")),
            staff_id=str(payload.get("staff_id", "")),
            email=str(payload.get("email", "")),
            affiliation=str(payload.get("affiliation", "")),
        )

    @property
    def is_named(self) -> bool:
        return bool(self.name.strip())


@dataclass
class WrittenConfirmation:
    """导师书面确认的三个文本要素（确认布尔单独存于 ApprovalItem）。

    四要素 = ApprovalItem.confirmed + confirmed_by + confirmed_on +
    written_opinion。本类只承载后三项，强校验函数负责合并判定。
    """

    confirmed_by: str = ""
    confirmed_on: str = ""
    written_opinion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "confirmed_by": self.confirmed_by,
            "confirmed_on": self.confirmed_on,
            "written_opinion": self.written_opinion,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WrittenConfirmation":
        return cls(
            confirmed_by=str(payload.get("confirmed_by", "")),
            confirmed_on=str(payload.get("confirmed_on", "")),
            written_opinion=str(payload.get("written_opinion", "")),
        )

    @property
    def opinion_length(self) -> int:
        return len(self.written_opinion.strip())


@dataclass
class ApprovalItem:
    """一条审批项：编号 / 类别 / 内容 / 证据引用 / 确认布尔 / 书面确认。

    confirmed 是导师确认布尔的原始录入值，程序只读不写；
    is_confirmed 是派生属性，等于"四要素强校验"通过与否。
    """

    item_id: str = ""
    category: str = ""
    content: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    mandatory: bool = True
    confirmed: bool = False
    confirmation: WrittenConfirmation = field(default_factory=WrittenConfirmation)
    severity_hint: str = "info"

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "category": self.category,
            "content": self.content,
            "evidence_refs": list(self.evidence_refs),
            "mandatory": self.mandatory,
            "confirmed": self.confirmed,
            "confirmation": self.confirmation.to_dict(),
            "severity_hint": self.severity_hint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ApprovalItem":
        raw_refs = payload.get("evidence_refs", [])
        refs = [str(x) for x in raw_refs] if isinstance(raw_refs, (list, tuple)) else []
        raw_conf = payload.get("confirmation", {})
        conf = (WrittenConfirmation.from_dict(raw_conf)
                if isinstance(raw_conf, Mapping) else WrittenConfirmation())
        return cls(
            item_id=str(payload.get("item_id", "")),
            category=str(payload.get("category", "")),
            content=str(payload.get("content", "")),
            evidence_refs=refs,
            mandatory=bool(payload.get("mandatory", True)),
            confirmed=bool(payload.get("confirmed", False)),
            confirmation=conf,
            severity_hint=str(payload.get("severity_hint", "info")),
        )

    @property
    def is_confirmed(self) -> bool:
        """四要素强校验：确认布尔 + 确认人 + 有效日期 + 意见文本。"""
        return (
            self.confirmed
            and bool(self.confirmation.confirmed_by.strip())
            and is_valid_iso_date(self.confirmation.confirmed_on)
            and bool(self.confirmation.written_opinion.strip())
        )

    @property
    def evidence_count(self) -> int:
        return len(self.evidence_refs)


@dataclass
class ConfirmationVerdict:
    """对某审批项的书面确认强校验结果，逐条列出缺失要素。"""

    item_id: str = ""
    effectively_confirmed: bool = False
    missing_fields: list[str] = field(default_factory=list)
    date_valid: bool = False
    opinion_chars: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "effectively_confirmed": self.effectively_confirmed,
            "missing_fields": list(self.missing_fields),
            "date_valid": self.date_valid,
            "opinion_chars": self.opinion_chars,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfirmationVerdict":
        raw_missing = payload.get("missing_fields", [])
        missing = ([str(x) for x in raw_missing]
                   if isinstance(raw_missing, (list, tuple)) else [])
        return cls(
            item_id=str(payload.get("item_id", "")),
            effectively_confirmed=bool(payload.get("effectively_confirmed", False)),
            missing_fields=missing,
            date_valid=bool(payload.get("date_valid", False)),
            opinion_chars=int(payload.get("opinion_chars", 0)),
        )

    @property
    def missing_count(self) -> int:
        return len(self.missing_fields)


@dataclass
class Opinion:
    """逐条导师意见：关联审批项、文本、严重度、提出人、提出日期。"""

    opinion_id: str = ""
    item_id: str = ""
    text: str = ""
    severity: str = "info"
    author: str = ""
    raised_on: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "opinion_id": self.opinion_id,
            "item_id": self.item_id,
            "text": self.text,
            "severity": self.severity,
            "author": self.author,
            "raised_on": self.raised_on,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Opinion":
        return cls(
            opinion_id=str(payload.get("opinion_id", "")),
            item_id=str(payload.get("item_id", "")),
            text=str(payload.get("text", "")),
            severity=str(payload.get("severity", "info")),
            author=str(payload.get("author", "")),
            raised_on=str(payload.get("raised_on", "")),
        )

    @property
    def weight(self) -> float:
        return SEVERITY_WEIGHT.get(self.severity, 0.0)


@dataclass
class ActionTask:
    """未确认项生成的整改行动项（即验收标准里的"待办"）。

    字段: 编号 / 责任 / 优先级 / 来源审批项 / 状态 / 开启日期 / 成因。
    state 受闭环状态机约束，终态拒绝任何后续动作。
    """

    task_id: str = ""
    owner: str = ""
    priority: str = "P3"
    source_item_id: str = ""
    state: str = TASK_OPEN
    opened_on: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "owner": self.owner,
            "priority": self.priority,
            "source_item_id": self.source_item_id,
            "state": self.state,
            "opened_on": self.opened_on,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ActionTask":
        return cls(
            task_id=str(payload.get("task_id", "")),
            owner=str(payload.get("owner", "")),
            priority=str(payload.get("priority", "P3")),
            source_item_id=str(payload.get("source_item_id", "")),
            state=str(payload.get("state", TASK_OPEN)),
            opened_on=str(payload.get("opened_on", "")),
            reason=str(payload.get("reason", "")),
        )

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL_TASK_STATES


@dataclass
class GateDecision:
    """阶段三到阶段四的门禁判定。

    state=OPEN 仅当全部必审项 effectively_confirmed；否则 BLOCKED。
    blocked_actions 记录被程序化断言拦截的阶段四动作标签。
    """

    state: str = GATE_BLOCKED
    round_no: int = 0
    mandatory_total: int = 0
    confirmed_count: int = 0
    unconfirmed_ids: list[str] = field(default_factory=list)
    fingerprint: str = ""
    evaluated_at: str = ""
    blocked_actions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "round_no": self.round_no,
            "mandatory_total": self.mandatory_total,
            "confirmed_count": self.confirmed_count,
            "unconfirmed_ids": list(self.unconfirmed_ids),
            "fingerprint": self.fingerprint,
            "evaluated_at": self.evaluated_at,
            "blocked_actions": list(self.blocked_actions),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GateDecision":
        raw_ids = payload.get("unconfirmed_ids", [])
        ids = [str(x) for x in raw_ids] if isinstance(raw_ids, (list, tuple)) else []
        raw_actions = payload.get("blocked_actions", [])
        actions = ([str(x) for x in raw_actions]
                   if isinstance(raw_actions, (list, tuple)) else [])
        return cls(
            state=str(payload.get("state", GATE_BLOCKED)),
            round_no=int(payload.get("round_no", 0)),
            mandatory_total=int(payload.get("mandatory_total", 0)),
            confirmed_count=int(payload.get("confirmed_count", 0)),
            unconfirmed_ids=ids,
            fingerprint=str(payload.get("fingerprint", "")),
            evaluated_at=str(payload.get("evaluated_at", "")),
            blocked_actions=actions,
        )

    @property
    def is_open(self) -> bool:
        return self.state == GATE_OPEN

    @property
    def coverage(self) -> float:
        if self.mandatory_total == 0:
            return 0.0
        return self.confirmed_count / self.mandatory_total


@dataclass
class ApprovalRecord:
    """顶层审批记录聚合：项目 / 轮次 / 审批人 / 审批项 / 意见 / 上游状态。"""

    project_title: str = ""
    round_no: int = 0
    prior_fingerprint: str = ""
    reviewer: ReviewerIdentity = field(default_factory=ReviewerIdentity)
    items: list[ApprovalItem] = field(default_factory=list)
    opinions: list[Opinion] = field(default_factory=list)
    review_policy: dict[str, Any] = field(default_factory=dict)
    upstream_available: bool = False
    upstream_origin: str = ""
    data_origin: str = ""
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "round_no": self.round_no,
            "prior_fingerprint": self.prior_fingerprint,
            "reviewer": self.reviewer.to_dict(),
            "items": [x.to_dict() for x in self.items],
            "opinions": [x.to_dict() for x in self.opinions],
            "review_policy": dict(self.review_policy),
            "upstream_available": self.upstream_available,
            "upstream_origin": self.upstream_origin,
            "data_origin": self.data_origin,
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ApprovalRecord":
        raw_reviewer = payload.get("reviewer", {})
        reviewer = (ReviewerIdentity.from_dict(raw_reviewer)
                    if isinstance(raw_reviewer, Mapping) else ReviewerIdentity())
        raw_items = payload.get("items", [])
        items = ([ApprovalItem.from_dict(x) for x in raw_items]
                 if isinstance(raw_items, (list, tuple)) else [])
        raw_opinions = payload.get("opinions", [])
        opinions = ([Opinion.from_dict(x) for x in raw_opinions]
                    if isinstance(raw_opinions, (list, tuple)) else [])
        raw_policy = payload.get("review_policy", {})
        policy = dict(raw_policy) if isinstance(raw_policy, Mapping) else {}
        return cls(
            project_title=str(payload.get("project_title", "")),
            round_no=int(payload.get("round_no", 0)),
            prior_fingerprint=str(payload.get("prior_fingerprint", "")),
            reviewer=reviewer,
            items=items,
            opinions=opinions,
            review_policy=policy,
            upstream_available=bool(payload.get("upstream_available", False)),
            upstream_origin=str(payload.get("upstream_origin", "")),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
        )

    def item_by_id(self, item_id: str) -> ApprovalItem | None:
        for item in self.items:
            if item.item_id == item_id:
                return item
        return None


# ---------------------------------------------------------------------------
# 4. 内联工具函数（文本规范化 / 日期 / 身份 / 指纹 / 数值内核）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠连续空白为单个空格，并去掉首尾空白。"""
    return " ".join(str(text).split())


def fold_text(text: str) -> str:
    """NFKC 规范化 + 转小写，用于稳定的文本比对。"""
    return unicodedata.normalize("NFKC", str(text)).strip().lower()


def normalize_title(text: str) -> str:
    """标题/内容指纹：去标点、折叠空白、NFKC 小写。"""
    folded = unicodedata.normalize("NFKC", str(text)).lower()
    return normalize_whitespace(folded.translate(PUNCT_TABLE))


def tokenize(text: str) -> list[str]:
    """按非单词字符切词，返回小写词元列表（含 CJK 连续串）。"""
    return [t.lower() for t in WORD_RE.findall(unicodedata.normalize("NFKC", str(text)))]


def token_jaccard(left: str, right: str) -> float:
    """两个文本的词元 Jaccard 相似度，用于意见去重判定。"""
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def slugify(text: str, *, max_length: int = 48) -> str:
    """把任意文本转成稳定的短标识（ASCII 字母数字与连字符）。"""
    folded = unicodedata.normalize("NFKD", str(text))
    ascii_text = folded.encode("ascii", "ignore").decode("ascii").lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def truncate(text: str, limit: int) -> str:
    """截断长文本用于表格单元，超出部分以省略号标注。"""
    value = str(text)
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


def is_leap_year(year: int) -> bool:
    """公历闰年判定：能被 4 整除且（不能被 100 整除或能被 400 整除）。"""
    return (year % 4 == 0 and year % 100 != 0) or year % 400 == 0


def days_in_month(year: int, month: int) -> int:
    """返回某年某月的实际天数；非法月份返回 0。"""
    if month < 1 or month > 12:
        return 0
    lengths = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if month == 2 and is_leap_year(year):
        return 29
    return lengths[month - 1]


def is_valid_iso_date(value: Any) -> bool:
    """严格校验 YYYY-MM-DD：正则格式 + 真实存在的日历日期。"""
    if not isinstance(value, str):
        return False
    match = ISO_DATE_RE.match(value.strip())
    if match is None:
        return False
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if year < 1 or month < 1 or month > 12:
        return False
    return 1 <= day <= days_in_month(year, month)


def parse_iso_date(value: Any) -> date:
    """把严格 YYYY-MM-DD 解析为 date；不合规抛 DateFormatError。"""
    if not is_valid_iso_date(value):
        raise DateFormatError(f"确认日期不是有效 YYYY-MM-DD：{value!r}")
    match = ISO_DATE_RE.match(str(value).strip())
    assert match is not None
    return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))


def date_not_after(value: str, reference: date) -> bool:
    """确认日期是否不晚于参考日（用于口径提示，不单独阻断门禁）。"""
    try:
        return parse_iso_date(value) <= reference
    except DateFormatError:
        return False


def validate_reviewer_role(role: str, allowed: Iterable[str] = ALLOWED_ROLES) -> bool:
    """审批人角色是否落在允许集合内。"""
    return str(role).strip() in set(allowed)


def validate_staff_id(staff_id: str) -> bool:
    """工号格式：2-5 位大写字母 + 连字符 + 3-6 位数字。"""
    return bool(STAFF_ID_RE.match(str(staff_id).strip()))


def validate_email(email: str) -> bool:
    """邮箱的轻量格式校验（不声称邮箱真实存在）。"""
    return bool(EMAIL_RE.match(str(email).strip()))


def validate_item_id(item_id: str) -> bool:
    """审批项编号格式：字母数字开头，允许 . _ -，长度 2..32。"""
    return bool(ITEM_ID_RE.match(str(item_id).strip()))


def canonical_json(obj: Any) -> str:
    """稳定序列化：排序键、紧凑分隔、非 ASCII 保留，保证指纹确定性。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_hex(payload: bytes) -> str:
    """对字节串计算 SHA-256 十六进制摘要（内联数值内核入口）。"""
    return hashlib.sha256(payload).hexdigest()


def version_fingerprint(items: Sequence[ApprovalItem], round_no: int) -> str:
    """审批轮次的版本指纹：由审批项内容与轮次号稳定派生。

    任一审批项的编号/类别/内容/证据引用/确认状态改变，指纹都会变化，
    用于在报告里标注"本轮记录是否与上一轮一致"。
    """
    surface = [
        {
            "item_id": x.item_id,
            "category": x.category,
            "content": normalize_title(x.content),
            "evidence_refs": sorted(normalize_whitespace(r) for r in x.evidence_refs),
            "mandatory": x.mandatory,
            "confirmed": x.confirmed,
            "confirmed_by": normalize_whitespace(x.confirmation.confirmed_by),
            "confirmed_on": x.confirmation.confirmed_on,
            "opinion": normalize_title(x.confirmation.written_opinion),
            "severity_hint": x.severity_hint,
        }
        for x in items
    ]
    document = {"round_no": int(round_no), "items": surface}
    return sha256_hex(canonical_json(document).encode("utf-8"))


def levenshtein(left: str, right: str) -> int:
    """标准编辑距离（动态规划），用于意见文本近似去重。"""
    a, b = str(left), str(right)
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
    """由编辑距离归一化的相似度 1 - dist/max(len)。"""
    a, b = str(left), str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def erf(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 误差函数近似（最大误差约 1.5e-7）。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    approx = 1.0 - poly * math.exp(-ax * ax)
    return sign * approx


def normal_cdf(x: float) -> float:
    """标准正态 CDF：0.5*(1+erf(x/sqrt(2)))，标注为近似方法。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def classify_severity(text: str, hint: str = "") -> str:
    """意见严重度分类：优先采用显式 hint，否则按文本关键词映射。

    返回一定落在 SEVERITY_LEVELS 内，便于统计与优先级派生。
    """
    explicit = str(hint).strip().lower()
    if explicit in SEVERITY_LEVELS:
        return explicit
    folded = fold_text(text)
    if any(k in folded for k in ("阻断", "不得", "禁止进入", "blocking", "reject")):
        return "blocking"
    if any(k in folded for k in ("重大", "必须", "严重", "major", "critical")):
        return "major"
    if any(k in folded for k in ("补充", "建议", "轻微", "minor", "格式")):
        return "minor"
    return "info"


def derive_priority(severity: str) -> str:
    """由严重度派生整改优先级 P0..P3。"""
    return SEVERITY_PRIORITY.get(str(severity).strip().lower(), "P3")


def severity_rank(severity: str) -> int:
    """严重度序号，便于排序（info=0 .. blocking=3）。"""
    try:
        return SEVERITY_LEVELS.index(str(severity).strip().lower())
    except ValueError:
        return 0


def state_is_terminal(state: str) -> bool:
    """行动项状态是否为终态。"""
    return state in TERMINAL_TASK_STATES


def allowed_task_transitions(state: str) -> tuple[str, ...]:
    """返回某状态允许转换到的目标状态集合。"""
    return TASK_TRANSITIONS.get(state, ())


def make_task_id(index: int) -> str:
    """生成稳定的行动项编号：TASK-038-NNN。"""
    return f"TASK-{STEP_NUM:03d}-{int(index):03d}"


def make_item_key(item_id: str) -> str:
    """审批项标识的规范化键（NFKC + 小写）。"""
    return fold_text(item_id)


def normalize_evidence_ref(ref: str) -> str:
    """证据引用规范化：折叠空白并去掉常见包裹符。"""
    cleaned = normalize_whitespace(ref).strip().strip("<>[]()")
    return cleaned


# ---------------------------------------------------------------------------
# 5. 构建与校验函数（把录入材料解析成数据模型，做真实校验）
# ---------------------------------------------------------------------------


def build_reviewer(raw: Any) -> ReviewerIdentity:
    """从录入材料构造审批人身份；顶层非对象抛 ApprovalSchemaError。"""
    if not isinstance(raw, Mapping):
        raise ApprovalSchemaError("reviewer 必须是对象")
    return ReviewerIdentity(
        name=normalize_whitespace(raw.get("name", "")),
        role=normalize_whitespace(raw.get("role", "")),
        staff_id=normalize_whitespace(raw.get("staff_id", "")),
        email=normalize_whitespace(raw.get("email", "")),
        affiliation=normalize_whitespace(raw.get("affiliation", "")),
    )


def build_written_confirmation(raw: Any) -> WrittenConfirmation:
    """构造书面确认三要素；缺失字段按空串处理，由强校验判定不合格。"""
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ConfirmationError("confirmation 必须是对象")
    return WrittenConfirmation(
        confirmed_by=normalize_whitespace(raw.get("confirmed_by", "")),
        confirmed_on=normalize_whitespace(raw.get("confirmed_on", "")),
        written_opinion=normalize_whitespace(raw.get("written_opinion", "")),
    )


def build_approval_item(raw: Any, index: int) -> ApprovalItem:
    """解析一条审批项并做 schema 校验。

    关键约束：confirmed 布尔完全来自录入材料，程序不在此处做任何提升；
    若条目缺 id / 类别 / 内容 / 证据引用，抛 ApprovalSchemaError 停止产出。
    """
    if not isinstance(raw, Mapping):
        raise ApprovalSchemaError(f"approval_items[{index}] 必须是对象")
    item_id = normalize_whitespace(raw.get("item_id", ""))
    category = normalize_whitespace(raw.get("category", ""))
    content = normalize_whitespace(raw.get("content", ""))
    if not item_id:
        raise ApprovalSchemaError(f"approval_items[{index}] 缺 item_id")
    if not validate_item_id(item_id):
        raise ApprovalSchemaError(f"approval_items[{index}] item_id 格式不合规: {item_id!r}")
    if not category or not content:
        raise ApprovalSchemaError(f"approval_items[{index}] 缺 category 或 content")
    raw_refs = raw.get("evidence_refs", [])
    if not isinstance(raw_refs, (list, tuple)) or not raw_refs:
        raise ApprovalSchemaError(f"approval_items[{index}] 缺 evidence_refs")
    refs = [normalize_evidence_ref(str(x)) for x in raw_refs if str(x).strip()]
    if not refs:
        raise ApprovalSchemaError(f"approval_items[{index}] evidence_refs 全为空")
    hint = normalize_whitespace(raw.get("severity_hint", "info")).lower()
    if hint not in SEVERITY_LEVELS:
        hint = "info"
    return ApprovalItem(
        item_id=item_id,
        category=category,
        content=content,
        evidence_refs=refs,
        mandatory=bool(raw.get("mandatory", True)),
        confirmed=bool(raw.get("confirmed", False)),
        confirmation=build_written_confirmation(raw.get("confirmation", {})),
        severity_hint=hint,
    )


def build_opinion(raw: Any, index: int) -> Opinion:
    """解析一条导师意见，严重度经分类函数归一到枚举内。"""
    if not isinstance(raw, Mapping):
        raise ApprovalSchemaError(f"opinions[{index}] 必须是对象")
    opinion_id = normalize_whitespace(raw.get("opinion_id", ""))
    if not opinion_id:
        raise ApprovalSchemaError(f"opinions[{index}] 缺 opinion_id")
    severity = classify_severity(
        str(raw.get("text", "")), str(raw.get("severity", "")))
    return Opinion(
        opinion_id=opinion_id,
        item_id=normalize_whitespace(raw.get("item_id", "")),
        text=normalize_whitespace(raw.get("text", "")),
        severity=severity,
        author=normalize_whitespace(raw.get("author", "")),
        raised_on=normalize_whitespace(raw.get("raised_on", "")),
    )


def verify_identity(reviewer: ReviewerIdentity,
                    allowed: Iterable[str] = ALLOWED_ROLES) -> list[str]:
    """审批人身份校验，返回问题列表（空列表表示全部通过）。

    只做录入层面的角色/工号/邮箱/姓名/单位格式校验，不查证现实身份。
    """
    issues: list[str] = []
    if not reviewer.is_named:
        issues.append("审批人姓名为空")
    if not validate_reviewer_role(reviewer.role, allowed):
        issues.append(f"角色 {reviewer.role!r} 不在允许集合")
    if not validate_staff_id(reviewer.staff_id):
        issues.append(f"工号 {reviewer.staff_id!r} 格式不合规")
    if not validate_email(reviewer.email):
        issues.append(f"邮箱 {reviewer.email!r} 格式不合规")
    if not reviewer.affiliation.strip():
        issues.append("审批人单位为空")
    return issues


def strong_verify_written_confirmation(item: ApprovalItem) -> ConfirmationVerdict:
    """书面确认四要素强校验，缺一即 effectively_confirmed=False。

    四要素: 确认布尔 / 确认人 / 有效日期 / 意见文本。
    逐要素记录缺失标签，供未确认项行动项生成时作为成因。
    """
    missing: list[str] = []
    if not item.confirmed:
        missing.append(CONFIRM_ELEMENTS[0])
    if not item.confirmation.confirmed_by.strip():
        missing.append(CONFIRM_ELEMENTS[1])
    date_ok = is_valid_iso_date(item.confirmation.confirmed_on)
    if not date_ok:
        missing.append(CONFIRM_ELEMENTS[2])
    opinion_chars = item.confirmation.opinion_length
    if opinion_chars <= 0:
        missing.append(CONFIRM_ELEMENTS[3])
    return ConfirmationVerdict(
        item_id=item.item_id,
        effectively_confirmed=not missing,
        missing_fields=missing,
        date_valid=date_ok,
        opinion_chars=opinion_chars,
    )


def assemble_record(payload: Mapping[str, Any], *,
                    data_origin: str,
                    upstream_available: bool,
                    upstream_origin: str) -> ApprovalRecord:
    """把 require_input 得到的顶层对象装配成 ApprovalRecord。"""
    if not isinstance(payload, Mapping):
        raise ApprovalSchemaError("038_input.json 顶层必须是对象")
    raw_items = payload.get("approval_items", [])
    if not isinstance(raw_items, (list, tuple)) or not raw_items:
        raise ApprovalSchemaError("038_input.json 缺 approval_items 数组")
    items = [build_approval_item(x, i) for i, x in enumerate(raw_items)]
    seen: set[str] = set()
    for item in items:
        key = make_item_key(item.item_id)
        if key in seen:
            raise ApprovalSchemaError(f"审批项编号重复: {item.item_id}")
        seen.add(key)
    raw_opinions = payload.get("opinions", [])
    opinions = ([build_opinion(x, i) for i, x in enumerate(raw_opinions)]
                if isinstance(raw_opinions, (list, tuple)) else [])
    reviewer = build_reviewer(payload.get("reviewer", {}))
    raw_policy = payload.get("review_policy", {})
    policy = dict(raw_policy) if isinstance(raw_policy, Mapping) else {}
    return ApprovalRecord(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        round_no=int(payload.get("approval_round", 1)),
        prior_fingerprint=str(payload.get("prior_version_fingerprint", "")),
        reviewer=reviewer,
        items=items,
        opinions=opinions,
        review_policy=policy,
        upstream_available=upstream_available,
        upstream_origin=upstream_origin,
        data_origin=data_origin,
        notice=normalize_whitespace(payload.get("notice", "")),
    )


# ---------------------------------------------------------------------------
# 6. 核心算法：门禁状态机 / 行动项 / 意见统计 / 分支覆盖自检
# ---------------------------------------------------------------------------


def evaluate_gate(items: Sequence[ApprovalItem], round_no: int,
                  reference: date) -> GateDecision:
    """门禁状态机核心：阶段三到阶段四的放行判定。

    规则: 取全部 mandatory 项，仅当每一项都通过书面确认四要素强校验，
    gate=OPEN；否则 gate=BLOCKED，并把被拦截的阶段四动作登记下来。
    非必审项不参与放行判定（但仍会生成未确认项行动项）。
    """
    mandatory = [x for x in items if x.mandatory]
    verdicts = {x.item_id: strong_verify_written_confirmation(x) for x in mandatory}
    confirmed_ids = [x.item_id for x in mandatory
                     if verdicts[x.item_id].effectively_confirmed]
    unconfirmed_ids = [x.item_id for x in mandatory
                       if not verdicts[x.item_id].effectively_confirmed]
    all_confirmed = bool(mandatory) and len(confirmed_ids) == len(mandatory)
    state = GATE_OPEN if all_confirmed else GATE_BLOCKED
    blocked_actions = [] if state == GATE_OPEN else list(PHASE4_ACTION_LABELS)
    fingerprint = version_fingerprint(items, round_no)
    return GateDecision(
        state=state,
        round_no=int(round_no),
        mandatory_total=len(mandatory),
        confirmed_count=len(confirmed_ids),
        unconfirmed_ids=unconfirmed_ids,
        fingerprint=fingerprint,
        evaluated_at=reference.isoformat(),
        blocked_actions=blocked_actions,
    )


def assert_phase4_action(gate: GateDecision, action: str) -> bool:
    """程序化断言拦截：门禁 BLOCKED 时任何阶段四动作都被拒绝。

    这是"通过 038 才进入阶段四"的可执行约束，而不是一句文字说明：
    gate 非 OPEN 时直接抛 GateBlockedError，调用方无法继续。
    """
    if gate.state != GATE_OPEN:
        raise GateBlockedError(
            f"门禁 {gate.state}，阶段四动作被拦截：{action}；"
            f"仍有 {len(gate.unconfirmed_ids)} 项必审未确认"
        )
    return True


def all_verdicts(items: Sequence[ApprovalItem]) -> list[ConfirmationVerdict]:
    """对全部审批项逐一做书面确认强校验，返回逐条判定。"""
    return [strong_verify_written_confirmation(x) for x in items]


def generate_action_tasks(items: Sequence[ApprovalItem],
                          verdicts: Sequence[ConfirmationVerdict],
                          reviewer: ReviewerIdentity,
                          reference: date,
                          default_owner: str = DEFAULT_TASK_OWNER) -> list[ActionTask]:
    """为所有未确认项生成整改行动项（编号/责任/优先级/来源审批项）。

    责任优先取审批人姓名，缺失时退回默认责任人；优先级由该审批项的
    严重度派生；成因写明书面确认缺失的具体要素。
    """
    verdict_map = {v.item_id: v for v in verdicts}
    owner = reviewer.name.strip() or default_owner
    tasks: list[ActionTask] = []
    counter = 0
    for item in items:
        verdict = verdict_map.get(item.item_id)
        if verdict is None or verdict.effectively_confirmed:
            continue
        counter += 1
        reason = "书面确认缺要素: " + "、".join(verdict.missing_fields)
        tasks.append(ActionTask(
            task_id=make_task_id(counter),
            owner=owner,
            priority=derive_priority(item.severity_hint),
            source_item_id=item.item_id,
            state=TASK_OPEN,
            opened_on=reference.isoformat(),
            reason=reason,
        ))
    return tasks


def task_transition(task: ActionTask, target_state: str) -> ActionTask:
    """行动项闭环状态机：终态拒动作，非法转换拒动作。

    返回状态已更新的新对象（原对象不变），便于核对转换前后字节。
    """
    if state_is_terminal(task.state):
        raise TaskStateError(
            f"行动项 {task.task_id} 已处于终态 {task.state}，拒绝任何后续动作")
    if target_state not in TASK_STATES:
        raise TaskStateError(f"未知目标状态: {target_state!r}")
    allowed = allowed_task_transitions(task.state)
    if target_state not in allowed:
        raise TaskStateError(
            f"非法状态转换: {task.state} -> {target_state}"
            f"（允许: {list(allowed)}）")
    return replace(task, state=target_state)


def summarize_severity(opinions: Sequence[Opinion]) -> dict[str, Any]:
    """逐条意见的严重度分布与加权风险指数，结果可复算。"""
    counts = {level: 0 for level in SEVERITY_LEVELS}
    for opinion in opinions:
        if opinion.severity in counts:
            counts[opinion.severity] += 1
    total = len(opinions)
    weight_sum = sum(o.weight for o in opinions)
    max_weight = total * SEVERITY_WEIGHT["blocking"]
    risk_ratio = weight_sum / max_weight if max_weight > 0 else 0.0
    return {
        "total": total,
        "counts": counts,
        "weight_sum": round(weight_sum, 6),
        "risk_ratio": round(risk_ratio, 6),
        "risk_percentile_approx": round(normal_cdf(2.0 * risk_ratio - 1.0), 6),
    }


def detect_duplicate_opinions(opinions: Sequence[Opinion],
                              threshold: float = 0.92) -> list[dict[str, Any]]:
    """用归一化编辑相似度找出近似重复的意见文本。"""
    duplicates: list[dict[str, Any]] = []
    for i in range(len(opinions)):
        for j in range(i + 1, len(opinions)):
            a, b = opinions[i], opinions[j]
            if not a.text or not b.text:
                continue
            sim = normalized_similarity(normalize_title(a.text), normalize_title(b.text))
            if sim >= threshold:
                duplicates.append({
                    "left": a.opinion_id,
                    "right": b.opinion_id,
                    "similarity": round(sim, 6),
                })
    return duplicates


def branch_coverage_check(items: Sequence[ApprovalItem], round_no: int,
                          reference: date) -> dict[str, Any]:
    """反事实分支自检：验证 evaluate_gate 的 OPEN 分支确实可达。

    构造一份"假设所有必审项四要素齐全"的副本（仅在本函数内存在，不写回
    真实记录、不写进任何产物），调用同一 evaluate_gate，确认返回 OPEN。
    这是纯计算校验，真实门禁仍以原始录入材料为准。
    """
    patched: list[ApprovalItem] = []
    for item in items:
        patched.append(ApprovalItem(
            item_id=item.item_id,
            category=item.category,
            content=item.content,
            evidence_refs=list(item.evidence_refs),
            mandatory=item.mandatory,
            confirmed=True,
            confirmation=WrittenConfirmation(
                confirmed_by="branch-probe",
                confirmed_on=reference.isoformat(),
                written_opinion="branch-probe-opinion"),
            severity_hint=item.severity_hint,
        ))
    probe_gate = evaluate_gate(patched, round_no, reference)
    return {
        "all_confirmed_state": probe_gate.state,
        "all_confirmed_open": probe_gate.state == GATE_OPEN,
        "probe_mandatory_total": probe_gate.mandatory_total,
        "note": "反事实分支自检：仅验证门禁 OPEN 逻辑，不是真实门禁判定",
    }


# ---------------------------------------------------------------------------
# 7. 输入装载（require_input + 可选上游 037，缺失让框架阻塞/如实记录）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，允许 ctx.config_value 覆盖默认值。"""
    raw_roles = ctx.config_value("allowed_roles", None)
    if raw_roles is None:
        roles = set(ALLOWED_ROLES)
    elif isinstance(raw_roles, str):
        roles = {x.strip() for x in raw_roles.split(",") if x.strip()}
    else:
        roles = {str(x) for x in raw_roles}
    reference_raw = str(ctx.config_value("reference_date", "")).strip()
    return {
        "reference_date": reference_raw or DEFAULT_REFERENCE_DATE,
        "min_opinion_chars": int(ctx.config_value(
            "min_opinion_chars", DEFAULT_MIN_OPINION_CHARS)),
        "default_task_owner": str(ctx.config_value(
            "default_task_owner", DEFAULT_TASK_OWNER)),
        "allowed_roles": sorted(roles),
        "opinion_duplicate_threshold": float(ctx.config_value(
            "opinion_duplicate_threshold", 0.92)),
    }


def reference_date_of(config: Mapping[str, Any]) -> date:
    """解析参考日期；不合规时退回默认值，保证门禁计算始终可复现。"""
    try:
        return parse_iso_date(config.get("reference_date", ""))
    except DateFormatError:
        return parse_iso_date(DEFAULT_REFERENCE_DATE)


def load_approval_input(ctx: Any) -> ApprovalRecord:
    """装载 038 审批材料，并可选读取上游 037。

    - 主输入用 ctx.require_input('038_input', kind='json')；selftest 模式
      读 selftest_inputs/038_input.json，缺文件由框架抛 EvidenceError 阻塞，
      程序绝不兜底造数据。
    - 上游 037 用 ctx.upstream(37, optional=True)；存在则纳入数据血缘，
      缺失只如实记录 available=False，不伪造任何上游产物。
    """
    payload = ctx.require_input(APPROVAL_INPUT, kind="json", min_rows=0)
    upstream_view = ctx.upstream(37, optional=True)
    upstream_available = upstream_view is not None
    if upstream_available:
        upstream_origin = f"UPSTREAM_STEP_037:{spec_of(37).artifact_rel}"
    else:
        upstream_origin = "UPSTREAM_STEP_037:UNAVAILABLE"
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return assemble_record(
        payload,
        data_origin=origin,
        upstream_available=upstream_available,
        upstream_origin=upstream_origin,
    )


# ---------------------------------------------------------------------------
# 8. 产物渲染（Markdown + JSON + CSV + JSONL，全部按真实格式写）
# ---------------------------------------------------------------------------


def render_items_csv_rows(items: Sequence[ApprovalItem],
                          verdicts: Sequence[ConfirmationVerdict]) -> list[dict[str, Any]]:
    """审批项明细 CSV 行：含原始确认布尔与四要素强校验结论。"""
    verdict_map = {v.item_id: v for v in verdicts}
    rows: list[dict[str, Any]] = []
    for item in items:
        verdict = verdict_map.get(item.item_id)
        rows.append({
            "item_id": item.item_id,
            "category": item.category,
            "content_excerpt": truncate(item.content, 40),
            "evidence_refs": "|".join(item.evidence_refs),
            "evidence_count": item.evidence_count,
            "mandatory": int(item.mandatory),
            "confirmed_raw": int(item.confirmed),
            "confirmed_by": item.confirmation.confirmed_by,
            "confirmed_on": item.confirmation.confirmed_on,
            "opinion_excerpt": truncate(item.confirmation.written_opinion, 40),
            "effectively_confirmed": int(verdict.effectively_confirmed) if verdict else 0,
            "missing_fields": "|".join(verdict.missing_fields) if verdict else "",
            "severity_hint": item.severity_hint,
        })
    return rows


def render_opinions_csv_rows(opinions: Sequence[Opinion]) -> list[dict[str, Any]]:
    """逐条意见 CSV 行：含严重度分类与权重。"""
    rows: list[dict[str, Any]] = []
    for opinion in sorted(opinions, key=lambda o: (-severity_rank(o.severity),
                                                   o.opinion_id)):
        rows.append({
            "opinion_id": opinion.opinion_id,
            "item_id": opinion.item_id,
            "severity": opinion.severity,
            "severity_weight": opinion.weight,
            "author": opinion.author,
            "raised_on": opinion.raised_on,
            "text": truncate(opinion.text, 60),
        })
    return rows


def render_task_records(tasks: Sequence[ActionTask]) -> list[dict[str, Any]]:
    """整改行动项 JSONL 记录（一行一条，字段齐全）。"""
    return [t.to_dict() for t in tasks]


def render_approval_json(record: ApprovalRecord, gate: GateDecision,
                         verdicts: Sequence[ConfirmationVerdict],
                         tasks: Sequence[ActionTask],
                         severity_summary: Mapping[str, Any]) -> dict[str, Any]:
    """结构化 JSON 产物：完整记录 + 门禁 + 强校验 + 行动项 + 意见统计。"""
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "record": record.to_dict(),
        "gate": gate.to_dict(),
        "confirmation_verdicts": [v.to_dict() for v in verdicts],
        "action_tasks": [t.to_dict() for t in tasks],
        "severity_summary": dict(severity_summary),
        "statement": "程序只做书面确认四要素校验与门禁判定，不代替导师批准；"
                     "confirmed 布尔全部来自录入材料",
    }
    return payload


def render_gate_json(gate: GateDecision,
                     branch_check: Mapping[str, Any]) -> dict[str, Any]:
    """门禁专项 JSON：状态、被拦截动作、以及 OPEN/BLOCKED 分支覆盖自检。"""
    payload = {
        "gate": gate.to_dict(),
        "semantics": {
            GATE_OPEN: "全部必审项书面确认齐全，允许进入阶段四",
            GATE_BLOCKED: "存在未确认必审项，任何阶段四动作被程序化断言拦截",
        },
        "branch_coverage": dict(branch_check),
        "current_is_real_gate": True,
    }
    return payload


def render_verification_json(record: ApprovalRecord,
                             identity_issues: Sequence[str],
                             date_issues: Sequence[str],
                             branch_check: Mapping[str, Any],
                             duplicates: Sequence[Mapping[str, Any]],
                             config: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：身份/日期问题、分支覆盖、意见去重、口径参数。"""
    payload = {
        "identity_issues": list(identity_issues),
        "identity_ok": not identity_issues,
        "date_issues": list(date_issues),
        "date_format": "YYYY-MM-DD（严格日历有效性）",
        "branch_coverage": dict(branch_check),
        "duplicate_opinions": list(duplicates),
        "config": dict(config),
        "upstream_037_available": record.upstream_available,
        "upstream_037_origin": record.upstream_origin,
        "normal_cdf_note": "risk_percentile_approx 采用 Abramowitz-Stegun erf 近似，"
                           "仅为数值校准，不代替导师判断",
    }
    return payload


def _section(title: str, body: str) -> str:
    """渲染一个 Markdown 小节。"""
    return f"## {title}\n\n{body.strip()}\n"


def render_markdown(record: ApprovalRecord, gate: GateDecision,
                    verdicts: Sequence[ConfirmationVerdict],
                    tasks: Sequence[ActionTask],
                    severity_summary: Mapping[str, Any],
                    checks: Sequence[Check],
                    identity_issues: Sequence[str],
                    config: Mapping[str, Any]) -> str:
    """主产物 038_approval.md：逐节回写规格、判定、清单与验收断言。"""
    verdict_map = {v.item_id: v for v in verdicts}
    lines: list[str] = [
        f"# {STEP_NUM:03d} 设计审批记录（design_approval）",
        "",
        f"- 生成时间(UTC): {io.utc_now_iso()}",
        f"- 执行模式: {record.data_origin}",
        f"- 数据来源声明: {record.notice or '（材料未声明 notice）'}",
        f"- 是否人工步骤: 是（requires_human=True，导师书面确认由人完成）",
        "",
        "> 口径声明：本程序只解析录入材料、校验书面确认四要素、计算门禁状态，"
        "不代替导师批准，不生成研究结论，不把本地格式校验说成已查证。",
        "",
    ]

    spec = spec_of(STEP_NUM)
    lines.append(_section("1. 规格与验收标准", "\n".join([
        f"- 职责: {spec.duty}",
        f"- 产物: {spec.artifact}",
        f"- 验收: {spec.acceptance}",
        f"- 阶段: {spec.phase_name}",
    ])))

    changed = gate.fingerprint != record.prior_fingerprint
    lines.append(_section("2. 审批轮次与版本指纹", io.markdown_table(
        ["字段", "值"],
        [["审批轮次", record.round_no],
         ["本轮版本指纹", gate.fingerprint],
         ["上一轮指纹", record.prior_fingerprint or "（未提供）"],
         ["指纹是否变化", "是" if changed else "否"],
         ["参考日期", config.get("reference_date", "")]])))

    lines.append(_section("3. 审批人身份", io.markdown_table(
        ["字段", "值"],
        [["姓名", record.reviewer.name],
         ["角色", record.reviewer.role],
         ["工号", record.reviewer.staff_id],
         ["邮箱", record.reviewer.email],
         ["单位", record.reviewer.affiliation],
         ["身份校验问题", "；".join(identity_issues) if identity_issues else "无"]])))

    gate_text = "\n".join([
        f"门禁状态: **{gate.state}**",
        "",
        f"- 必审项总数: {gate.mandatory_total}",
        f"- 通过书面确认四要素的必审项: {gate.confirmed_count}",
        f"- 未确认必审项编号: {', '.join(gate.unconfirmed_ids) or '无'}",
        f"- 放行覆盖率: {gate.coverage:.4f}",
        "",
        "判定规则: 仅当全部必审项均通过书面确认四要素（确认布尔+确认人+有效日期"
        "+意见文本）才放行 gate=OPEN；否则 gate=BLOCKED。",
    ])
    if gate.state == GATE_BLOCKED:
        gate_text += "\n\n被程序化断言拦截的阶段四动作:\n" + "\n".join(
            f"- {a}" for a in gate.blocked_actions)
        gate_text += ("\n\n**未通过 038，不得进入阶段四**；任何阶段四动作在调用 "
                      "`assert_phase4_action` 时均抛 GateBlockedError。")
    else:
        gate_text += "\n\n全部必审项已确认，门禁放行，允许进入阶段四。"
    lines.append(_section("4. 阶段三到阶段四门禁状态机", gate_text))

    item_rows = []
    for item in record.items:
        verdict = verdict_map.get(item.item_id)
        item_rows.append([
            item.item_id, item.category, truncate(item.content, 28),
            item.evidence_count, "是" if item.mandatory else "否",
            "是" if item.confirmed else "否",
            "是" if (verdict and verdict.effectively_confirmed) else "否",
        ])
    lines.append(_section("5. 审批项清单", io.markdown_table(
        ["编号", "类别", "内容", "证据引用数", "必审", "确认布尔", "四要素确认"],
        item_rows)))

    verdict_rows = []
    for item in record.items:
        verdict = verdict_map.get(item.item_id)
        if verdict is None:
            continue
        verdict_rows.append([
            item.item_id,
            "是" if verdict.effectively_confirmed else "否",
            "；".join(verdict.missing_fields) or "无",
            "是" if verdict.date_valid else "否",
            verdict.opinion_chars,
        ])
    lines.append(_section("6. 书面确认四要素强校验", "\n".join([
        "四要素 = 确认布尔 + 确认人 + 有效日期 + 意见文本；缺一即判未确认。",
        "",
        io.markdown_table(
            ["编号", "四要素确认", "缺失要素", "日期有效", "意见字数"],
            verdict_rows),
    ])))

    if tasks:
        task_rows = [
            [t.task_id, t.owner, t.priority, t.source_item_id, t.state, t.reason]
            for t in tasks
        ]
        lines.append(_section("7. 未确认项整改行动项（待办清单）", "\n".join([
            "每个未确认项自动生成一条整改行动项：编号 / 责任 / 优先级 / 来源审批项。",
            "",
            io.markdown_table(
                ["编号", "责任", "优先级", "来源审批项", "状态", "成因"], task_rows),
        ])))
    else:
        lines.append(_section("7. 未确认项整改行动项（待办清单）",
                              "本轮无未确认项，无需生成整改行动项。"))

    opinion_rows = [
        [o.opinion_id, o.item_id, o.severity, o.author, o.raised_on,
         truncate(o.text, 36)]
        for o in sorted(record.opinions,
                        key=lambda x: (-severity_rank(x.severity), x.opinion_id))
    ]
    counts = severity_summary.get("counts", {})
    lines.append(_section("8. 逐条意见与严重度分类", "\n".join([
        io.markdown_table(
            ["意见编号", "来源审批项", "严重度", "提出人", "日期", "内容"],
            opinion_rows) if opinion_rows else "本轮无逐条意见记录。",
        "",
        "严重度分布: " + "，".join(
            f"{k}={counts.get(k, 0)}" for k in SEVERITY_LEVELS),
        f"加权风险指数: {severity_summary.get('risk_ratio', 0.0)}",
        f"风险校准分位(近似): {severity_summary.get('risk_percentile_approx', 0.0)}",
    ])))

    lines.append(_section("9. 行动项闭环状态机", "\n".join([
        "状态: OPEN -> IN_PROGRESS -> RESOLVED / CLOSED。",
        "终态（RESOLVED、CLOSED）拒绝任何后续状态转换；非法转换亦被拒绝，"
        "由 `task_transition` 抛 TaskStateError。",
        "",
        io.markdown_table(
            ["当前状态", "允许目标状态"],
            [[s, "、".join(allowed_task_transitions(s)) or "（终态，拒绝动作）"]
             for s in (TASK_OPEN, TASK_IN_PROGRESS, TASK_RESOLVED, TASK_CLOSED)]),
    ])))

    upstream_note = (
        f"上游 037 产物可用，来源 {record.upstream_origin}; 已纳入数据血缘。"
        if record.upstream_available else
        f"上游 037 产物缺失（{record.upstream_origin}）; 按可选上游处理，"
        "如实记录且未伪造任何上游内容。"
    )
    lines.append(_section("10. 上游 037 记录", upstream_note))

    check_rows = [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
                  for c in checks]
    lines.append(_section("11. 验收断言逐条结果",
                          io.markdown_table(["断言", "通过", "依据", "证据文件"],
                                            check_rows) if check_rows
                          else "本次执行未产生验收断言。"))

    lines.append(_section("12. 数据血缘与声明", "\n".join([
        f"- 数据来源: {record.data_origin}",
        f"- 上游 037: {'可用' if record.upstream_available else '缺失'}",
        "- 程序只能把账本推进到「待验证」；「已完成」保留给人工确认。",
        "- 自检材料明确标注 SYNTHETIC，其产物不是科研结论。",
    ])))

    lines.append(_section("13. 复现命令", "\n".join([
        "```bash",
        f"python -m research_agent run {STEP_NUM} --selftest",
        f"python {spec.import_path} --self-test",
        "```",
    ])))

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 9. 自测辅助
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个确定性自测用例；数值可选容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(fn: Any, exc_type: type) -> bool:
    """判定调用 fn() 是否抛出指定类型异常（自测内部使用）。"""
    try:
        fn()
    except exc_type:
        return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# 10. self_test()：确定性用例，不依赖任何外部文件或网络
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性自测，含已知参考值断言。

    重点覆盖门禁 OPEN / BLOCKED 两条分支、书面确认四要素强校验、
    行动项闭环状态机终态拒动作、身份/日期格式校验、JSON 往返一致、
    版本指纹确定性、数值内核参考值。
    """
    cases: list[dict[str, Any]] = []

    # -- 规格 / 常量 --
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("gate_states_two", sorted(GATE_STATES),
                       [GATE_BLOCKED, GATE_OPEN]))
    cases.append(_case("severity_order", list(SEVERITY_LEVELS),
                       ["info", "minor", "major", "blocking"]))
    cases.append(_case("terminal_states", sorted(TERMINAL_TASK_STATES),
                       [TASK_CLOSED, TASK_RESOLVED]))

    # -- 文本工具 --
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a  \t b\n c "), "a b c"))
    cases.append(_case("fold_text_nfkc",
                       fold_text(" ＡＢＣ "), "abc"))
    cases.append(_case("normalize_title",
                       normalize_title("A, Study: of X!"), "a study of x"))
    cases.append(_case("tokenize_cjk", tokenize("设计 审批"), ["设计", "审批"]))
    cases.append(_case("jaccard_identical", token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("slugify", slugify("Hello, World! 2026"),
                       "hello-world-2026"))
    cases.append(_case("truncate_short", truncate("abc", 10), "abc"))
    cases.append(_case("truncate_long_len", len(truncate("abcdef", 4)), 4))

    # -- 日期内核（含已知参考值）--
    cases.append(_case("leap_2024", is_leap_year(2024), True))
    cases.append(_case("leap_1900", is_leap_year(1900), False))
    cases.append(_case("leap_2000", is_leap_year(2000), True))
    cases.append(_case("days_feb_leap", days_in_month(2024, 2), 29))
    cases.append(_case("days_feb_common", days_in_month(2023, 2), 28))
    cases.append(_case("days_apr", days_in_month(2026, 4), 30))
    cases.append(_case("days_invalid_month", days_in_month(2026, 13), 0))
    cases.append(_case("date_valid", is_valid_iso_date("2026-10-20"), True))
    cases.append(_case("date_pad", is_valid_iso_date("2026-02-09"), True))
    cases.append(_case("date_bad_month", is_valid_iso_date("2026-13-40"), False))
    cases.append(_case("date_bad_day", is_valid_iso_date("2026-02-30"), False))
    cases.append(_case("date_noleap", is_valid_iso_date("2023-02-29"), False))
    cases.append(_case("date_no_pad", is_valid_iso_date("2026-2-9"), False))
    cases.append(_case("date_junk", is_valid_iso_date("2026/10/20"), False))
    cases.append(_case("date_none", is_valid_iso_date(None), False))
    cases.append(_case("parse_iso",
                       parse_iso_date("2026-03-14").isoformat(), "2026-03-14"))
    cases.append(_case("parse_raises",
                       _raises(lambda: parse_iso_date("2026-02-30"),
                               DateFormatError), True))
    cases.append(_case("date_not_after_true",
                       date_not_after("2026-10-20", date(2026, 11, 15)), True))
    cases.append(_case("date_not_after_false",
                       date_not_after("2026-12-20", date(2026, 11, 15)), False))

    # -- 身份校验 --
    cases.append(_case("role_advisor_ok",
                       validate_reviewer_role("advisor"), True))
    cases.append(_case("role_bad", validate_reviewer_role("student"), False))
    cases.append(_case("staff_id_ok", validate_staff_id("SUP-0001"), True))
    cases.append(_case("staff_id_bad", validate_staff_id("sup0001"), False))
    cases.append(_case("email_ok", validate_email("advisor@example.edu"), True))
    cases.append(_case("email_bad", validate_email("advisor@@x"), False))
    cases.append(_case("item_id_ok", validate_item_id("APR-001"), True))
    cases.append(_case("item_id_bad_space", validate_item_id("APR 001"), False))
    good_reviewer = ReviewerIdentity(
        name="甲", role="advisor", staff_id="SUP-0001",
        email="a@example.edu", affiliation="院")
    cases.append(_case("identity_all_ok", verify_identity(good_reviewer), []))
    bad_reviewer = ReviewerIdentity(name="", role="student",
                                    staff_id="x", email="bad", affiliation="")
    cases.append(_case("identity_flags_problems",
                       len(verify_identity(bad_reviewer)) >= 4, True))

    # -- 数值内核（已知参考值）--
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_same", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_sim",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("sha256_empty",
                       sha256_hex(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc",
                       sha256_hex(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("normal_cdf_0", normal_cdf(0.0), 0.5, tolerance=1e-9))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-5))
    cases.append(_case("normal_cdf_neg196", normal_cdf(-1.96), 0.0249979,
                       tolerance=1e-5))
    cases.append(_case("erf_symmetry", erf(0.5) + erf(-0.5), 0.0,
                       tolerance=1e-12))

    # -- 严重度 / 优先级 --
    cases.append(_case("severity_explicit",
                       classify_severity("任意文本", "blocking"), "blocking"))
    cases.append(_case("severity_keyword",
                       classify_severity("这是重大缺陷必须修正", ""), "major"))
    cases.append(_case("severity_default",
                       classify_severity("一般说明", ""), "info"))
    cases.append(_case("priority_blocking", derive_priority("blocking"), "P0"))
    cases.append(_case("priority_info", derive_priority("info"), "P3"))
    cases.append(_case("severity_rank", severity_rank("major"), 2))
    cases.append(_case("task_id_format", make_task_id(7), "TASK-038-007"))
    cases.append(_case("state_terminal_resolved",
                       state_is_terminal(TASK_RESOLVED), True))
    cases.append(_case("state_terminal_open",
                       state_is_terminal(TASK_OPEN), False))
    cases.append(_case("transitions_open",
                       allowed_task_transitions(TASK_OPEN),
                       (TASK_IN_PROGRESS, TASK_CLOSED)))
    cases.append(_case("transitions_resolved",
                       allowed_task_transitions(TASK_RESOLVED), ()))

    # -- dataclass 往返一致 --
    wc = WrittenConfirmation(confirmed_by="甲", confirmed_on="2026-10-20",
                             written_opinion="同意方案")
    cases.append(_case("written_conf_roundtrip",
                       WrittenConfirmation.from_dict(wc.to_dict()).to_dict(),
                       wc.to_dict()))
    sample_item = ApprovalItem(
        item_id="APR-001", category="研究问题", content="问题表述",
        evidence_refs=["037#s1", "matrix#r1"], mandatory=True, confirmed=True,
        confirmation=wc, severity_hint="info")
    cases.append(_case("approval_item_roundtrip",
                       ApprovalItem.from_dict(sample_item.to_dict()).to_dict(),
                       sample_item.to_dict()))
    cases.append(_case("item_strong_confirmed_true", sample_item.is_confirmed, True))
    verdict = ConfirmationVerdict(item_id="APR-001",
                                  effectively_confirmed=False,
                                  missing_fields=["意见文本"], date_valid=True,
                                  opinion_chars=0)
    cases.append(_case("verdict_roundtrip",
                       ConfirmationVerdict.from_dict(verdict.to_dict()).to_dict(),
                       verdict.to_dict()))
    opinion = Opinion(opinion_id="OP-1", item_id="APR-001", text="意见",
                      severity="major", author="甲", raised_on="2026-10-20")
    cases.append(_case("opinion_roundtrip",
                       Opinion.from_dict(opinion.to_dict()).to_dict(),
                       opinion.to_dict()))
    task = ActionTask(task_id="TASK-038-001", owner="甲", priority="P1",
                      source_item_id="APR-003", state=TASK_OPEN,
                      opened_on="2026-11-15", reason="缺意见")
    cases.append(_case("task_roundtrip",
                       ActionTask.from_dict(task.to_dict()).to_dict(),
                       task.to_dict()))
    gate = GateDecision(state=GATE_BLOCKED, round_no=2, mandatory_total=3,
                        confirmed_count=1, unconfirmed_ids=["APR-003", "APR-004"],
                        fingerprint="abc", evaluated_at="2026-11-15",
                        blocked_actions=["进入阶段四：系统实现"])
    cases.append(_case("gate_roundtrip",
                       GateDecision.from_dict(gate.to_dict()).to_dict(),
                       gate.to_dict()))
    cases.append(_case("gate_coverage", gate.coverage, 1 / 3, tolerance=1e-12))
    record = ApprovalRecord(
        project_title="P", round_no=2, prior_fingerprint="x",
        reviewer=good_reviewer, items=[sample_item], opinions=[opinion],
        review_policy={"date_format": "YYYY-MM-DD"},
        upstream_available=False, upstream_origin="UNAVAILABLE",
        data_origin="SYNTHETIC_SELFTEST", notice="n")
    cases.append(_case("record_roundtrip",
                       ApprovalRecord.from_dict(record.to_dict()).to_dict(),
                       record.to_dict()))
    cases.append(_case("record_lookup",
                       record.item_by_id("APR-001").item_id
                       if record.item_by_id("APR-001") else "", "APR-001"))

    # -- 构建函数与强校验四要素 --
    built = build_approval_item({
        "item_id": "APR-002", "category": "样本", "content": "样本框架",
        "evidence_refs": ["037#s3"], "mandatory": True, "confirmed": True,
        "confirmation": {"confirmed_by": "甲", "confirmed_on": "2026-10-21",
                         "written_opinion": "同意"},
        "severity_hint": "info",
    }, 0)
    cases.append(_case("build_item_id", built.item_id, "APR-002"))
    cases.append(_case("build_item_confirmed", built.is_confirmed, True))
    cases.append(_case("build_missing_id_raises",
                       _raises(lambda: build_approval_item(
                           {"category": "x", "content": "y",
                            "evidence_refs": ["r"]}, 0),
                           ApprovalSchemaError), True))
    cases.append(_case("build_missing_refs_raises",
                       _raises(lambda: build_approval_item(
                           {"item_id": "APR-9", "category": "x",
                            "content": "y"}, 0),
                           ApprovalSchemaError), True))
    full_conf = WrittenConfirmation("甲", "2026-10-20", "同意该设计")
    cases.append(_case("quad_all_present",
                       strong_verify_written_confirmation(ApprovalItem(
                           item_id="A", category="c", content="x",
                           evidence_refs=["r"], confirmed=True,
                           confirmation=full_conf)).effectively_confirmed, True))
    no_bool = strong_verify_written_confirmation(ApprovalItem(
        item_id="A", category="c", content="x", evidence_refs=["r"],
        confirmed=False, confirmation=full_conf))
    cases.append(_case("quad_missing_bool", no_bool.missing_fields, ["确认布尔"]))
    no_by = strong_verify_written_confirmation(ApprovalItem(
        item_id="A", category="c", content="x", evidence_refs=["r"],
        confirmed=True,
        confirmation=WrittenConfirmation("", "2026-10-20", "意见")))
    cases.append(_case("quad_missing_by", no_by.missing_fields, ["确认人"]))
    no_date = strong_verify_written_confirmation(ApprovalItem(
        item_id="A", category="c", content="x", evidence_refs=["r"],
        confirmed=True,
        confirmation=WrittenConfirmation("甲", "2026-13-40", "意见")))
    cases.append(_case("quad_missing_date", no_date.missing_fields, ["有效日期"]))
    no_opinion = strong_verify_written_confirmation(ApprovalItem(
        item_id="A", category="c", content="x", evidence_refs=["r"],
        confirmed=True,
        confirmation=WrittenConfirmation("甲", "2026-10-20", "")))
    cases.append(_case("quad_missing_opinion",
                       no_opinion.missing_fields, ["意见文本"]))
    none_conf = strong_verify_written_confirmation(ApprovalItem(
        item_id="A", category="c", content="x", evidence_refs=["r"],
        confirmed=False,
        confirmation=WrittenConfirmation("", "", "")))
    cases.append(_case("quad_all_missing_count", none_conf.missing_count, 4))
    cases.append(_case("quad_all_missing_confirmed",
                       none_conf.effectively_confirmed, False))

    # -- 指纹确定性 --
    fp1 = version_fingerprint([sample_item, built], 2)
    fp2 = version_fingerprint([sample_item, built], 2)
    cases.append(_case("fingerprint_stable", fp1, fp2))
    cases.append(_case("fingerprint_len", len(fp1), 64))
    cases.append(_case("fingerprint_round_sensitive",
                       version_fingerprint([sample_item], 2)
                       != version_fingerprint([sample_item], 3), True))
    changed_item = replace(sample_item, content="改写后的内容")
    cases.append(_case("fingerprint_content_sensitive",
                       fp1 != version_fingerprint([changed_item, built], 2),
                       True))
    cases.append(_case("canonical_json_sorted",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))

    # -- 门禁状态机：BLOCKED 分支 --
    ref = date(2026, 11, 15)
    ok_item = ApprovalItem(item_id="M1", category="c", content="x",
                           evidence_refs=["r"], mandatory=True, confirmed=True,
                           confirmation=full_conf)
    bad_item = ApprovalItem(item_id="M2", category="c", content="y",
                            evidence_refs=["r"], mandatory=True, confirmed=True,
                            confirmation=WrittenConfirmation("甲", "2026-10-20", ""))
    optional_bad = ApprovalItem(item_id="O1", category="c", content="z",
                                evidence_refs=["r"], mandatory=False,
                                confirmed=False,
                                confirmation=WrittenConfirmation("", "", ""))
    blocked_gate = evaluate_gate([ok_item, bad_item, optional_bad], 2, ref)
    cases.append(_case("gate_blocked_state", blocked_gate.state, GATE_BLOCKED))
    cases.append(_case("gate_blocked_mandatory", blocked_gate.mandatory_total, 2))
    cases.append(_case("gate_blocked_confirmed", blocked_gate.confirmed_count, 1))
    cases.append(_case("gate_blocked_unconfirmed",
                       blocked_gate.unconfirmed_ids, ["M2"]))
    cases.append(_case("gate_blocked_actions_nonempty",
                       len(blocked_gate.blocked_actions) > 0, True))
    cases.append(_case("gate_blocked_is_open_false", blocked_gate.is_open, False))
    cases.append(_case("gate_blocked_intercept",
                       _raises(lambda: assert_phase4_action(
                           blocked_gate, "进入阶段四：系统实现"),
                           GateBlockedError), True))

    # -- 门禁状态机：OPEN 分支 --
    open_gate = evaluate_gate([ok_item, replace(ok_item, item_id="M2")], 2, ref)
    cases.append(_case("gate_open_state", open_gate.state, GATE_OPEN))
    cases.append(_case("gate_open_confirmed_all",
                       open_gate.confirmed_count == open_gate.mandatory_total, True))
    cases.append(_case("gate_open_no_unconfirmed", open_gate.unconfirmed_ids, []))
    cases.append(_case("gate_open_no_blocked_actions",
                       open_gate.blocked_actions, []))
    cases.append(_case("gate_open_is_open", open_gate.is_open, True))
    cases.append(_case("gate_open_allows_action",
                       assert_phase4_action(open_gate, "进入阶段四：数据收集"), True))
    cases.append(_case("gate_open_coverage_one", open_gate.coverage, 1.0,
                       tolerance=1e-12))
    # 非必审未确认不阻断：只有必审全确认即 OPEN
    open_with_optional = evaluate_gate([ok_item, optional_bad], 2, ref)
    cases.append(_case("gate_optional_does_not_block",
                       open_with_optional.state, GATE_OPEN))
    # 空必审集合不得放行
    empty_gate = evaluate_gate([optional_bad], 2, ref)
    cases.append(_case("gate_no_mandatory_blocked",
                       empty_gate.state, GATE_BLOCKED))

    # -- 分支覆盖自检（反事实）--
    branch = branch_coverage_check([ok_item, bad_item, optional_bad], 2, ref)
    cases.append(_case("branch_open_reachable", branch["all_confirmed_open"], True))
    cases.append(_case("branch_open_state", branch["all_confirmed_state"], GATE_OPEN))
    cases.append(_case("branch_does_not_mutate_real",
                       bad_item.is_confirmed, False))

    # -- 行动项生成与闭环状态机 --
    verdicts = all_verdicts([ok_item, bad_item, optional_bad])
    tasks = generate_action_tasks([ok_item, bad_item, optional_bad],
                                  verdicts, good_reviewer, ref)
    cases.append(_case("tasks_count", len(tasks), 2))
    cases.append(_case("tasks_sources",
                       sorted(t.source_item_id for t in tasks),
                       ["M2", "O1"]))
    cases.append(_case("tasks_all_open",
                       all(t.state == TASK_OPEN for t in tasks), True))
    cases.append(_case("tasks_have_owner",
                       all(bool(t.owner) for t in tasks), True))
    cases.append(_case("task_priority_from_severity",
                       derive_priority(bad_item.severity_hint), "P3"))
    blocking_item = replace(bad_item, item_id="M3", severity_hint="blocking",
                            mandatory=True)
    blocking_tasks = generate_action_tasks(
        [blocking_item], all_verdicts([blocking_item]), good_reviewer, ref)
    cases.append(_case("task_priority_p0",
                       blocking_tasks[0].priority, "P0"))
    t0 = tasks[0]
    t1 = task_transition(t0, TASK_IN_PROGRESS)
    cases.append(_case("transition_open_to_progress", t1.state, TASK_IN_PROGRESS))
    t2 = task_transition(t1, TASK_RESOLVED)
    cases.append(_case("transition_progress_to_resolved",
                       t2.state, TASK_RESOLVED))
    cases.append(_case("transition_terminal_is_terminal", t2.is_terminal, True))
    cases.append(_case("transition_terminal_rejects",
                       _raises(lambda: task_transition(t2, TASK_OPEN),
                               TaskStateError), True))
    cases.append(_case("transition_illegal_jump",
                       _raises(lambda: task_transition(t0, TASK_RESOLVED),
                               TaskStateError), True))
    cases.append(_case("transition_unknown_state",
                       _raises(lambda: task_transition(t0, "NOPE"),
                               TaskStateError), True))
    cases.append(_case("transition_original_unchanged",
                       t0.state, TASK_OPEN))
    cases.append(_case("transition_return_to_open",
                       task_transition(t1, TASK_OPEN).state, TASK_OPEN))

    # -- 意见统计与去重 --
    op_list = [
        Opinion("OP1", "M1", "说明", "info", "甲", "2026-10-20"),
        Opinion("OP2", "M2", "重要", "blocking", "甲", "2026-10-21"),
        Opinion("OP3", "M2", "重要", "blocking", "甲", "2026-10-21"),
    ]
    summary = summarize_severity(op_list)
    cases.append(_case("severity_total", summary["total"], 3))
    cases.append(_case("severity_counts", summary["counts"],
                       {"info": 1, "minor": 0, "major": 0, "blocking": 2}))
    cases.append(_case("severity_risk_ratio", summary["risk_ratio"],
                       round(8.0 / 12.0, 6), tolerance=1e-6))
    dup = detect_duplicate_opinions(op_list)
    cases.append(_case("duplicate_opinions_found", len(dup) >= 1, True))
    cases.append(_case("duplicate_ids",
                       sorted([dup[0]["left"], dup[0]["right"]]),
                       ["OP2", "OP3"]))

    # -- 渲染函数（结构级断言）--
    csv_rows = render_items_csv_rows([ok_item, bad_item], all_verdicts([ok_item, bad_item]))
    cases.append(_case("items_csv_row_count", len(csv_rows), 2))
    cases.append(_case("items_csv_effectively_confirmed",
                       [r["effectively_confirmed"] for r in csv_rows], [1, 0]))
    op_rows = render_opinions_csv_rows(op_list)
    cases.append(_case("opinions_csv_sorted_desc",
                       [r["severity"] for r in op_rows][0], "blocking"))
    task_records = render_task_records(tasks)
    cases.append(_case("task_records_count", len(task_records), len(tasks)))
    cases.append(_case("task_record_keys",
                       "source_item_id" in task_records[0], True))
    gjson = render_gate_json(blocked_gate, branch)
    cases.append(_case("gate_json_state", gjson["gate"]["state"], GATE_BLOCKED))
    cases.append(_case("gate_json_current_real",
                       gjson["current_is_real_gate"], True))
    app_json = render_approval_json(record, blocked_gate, verdicts,
                                    tasks, summary)
    cases.append(_case("approval_json_step", app_json["step"], STEP_NUM))
    cases.append(_case("approval_json_has_gate", "gate" in app_json, True))
    ver_json = render_verification_json(record, [], [], branch, dup, {})
    cases.append(_case("verification_identity_ok", ver_json["identity_ok"], True))
    md = render_markdown(record, blocked_gate, verdicts, tasks, summary,
                         [], [], {"reference_date": "2026-11-15"})
    cases.append(_case("markdown_has_gate_state", GATE_BLOCKED in md, True))
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    cases.append(_case("markdown_has_task_heading", "整改行动项" in md, True))
    cases.append(_case("markdown_states_written_quad",
                       "书面确认四要素" in md, True))

    # -- 自测自身完整性 --
    cases.append(_case("selftest_case_count_ge_40", len(cases) >= 40, True))
    return cases


# ---------------------------------------------------------------------------
# 11. Step038：装载 -> 真实计算 -> 写产物 -> 返回结果
# ---------------------------------------------------------------------------


class Step038(Step):
    """038 design_approval：设计审批书面确认校验与阶段三到阶段四门禁。"""

    SPEC_NUM = 38  # 与 steps_data.py 的 num=38 对应（审计按字面量校验）
    requires_human = True
    description = ("校验导师书面确认四要素，按必审项确认情况放行/拦截阶段四门禁，"
                   "为未确认项生成整改行动项，产出可追溯的设计审批记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.reference = reference_date_of(self.config)
        self.record: ApprovalRecord | None = None
        self.verdicts: list[ConfirmationVerdict] = []
        self.gate: GateDecision | None = None
        self.tasks: list[ActionTask] = []
        self.severity_summary: dict[str, Any] = {}
        self.identity_issues: list[str] = []
        self.date_issues: list[str] = []
        self.branch_check: dict[str, Any] = {}
        self.duplicate_opinions: list[dict[str, Any]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.raw_confirmed_flags: dict[str, bool] = {}

    def _compute(self) -> None:
        """执行本步全部真实计算，填充实例状态。"""
        record = self.record
        assert record is not None
        allowed_roles = self.config.get("allowed_roles", sorted(ALLOWED_ROLES))
        self.identity_issues = verify_identity(record.reviewer, allowed_roles)
        self.raw_confirmed_flags = {x.item_id: x.confirmed for x in record.items}
        self.verdicts = all_verdicts(record.items)
        self.date_issues = [
            f"{v.item_id}: 确认日期无效 {record.item_by_id(v.item_id).confirmation.confirmed_on!r}"
            for v in self.verdicts
            if not v.date_valid and record.item_by_id(v.item_id) is not None
        ]
        self.gate = evaluate_gate(record.items, record.round_no, self.reference)
        self.tasks = generate_action_tasks(
            record.items, self.verdicts, record.reviewer, self.reference,
            self.config.get("default_task_owner", DEFAULT_TASK_OWNER))
        self.severity_summary = summarize_severity(record.opinions)
        self.duplicate_opinions = detect_duplicate_opinions(
            record.opinions,
            float(self.config.get("opinion_duplicate_threshold", 0.92)))
        self.branch_check = branch_coverage_check(
            record.items, record.round_no, self.reference)

    def _write(self) -> list[Path]:
        """渲染并写出全部产物（主报告 + 结构化 JSON + CSV + JSONL + 核验）。"""
        record = self.record
        gate = self.gate
        assert record is not None and gate is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_approval_json(record, gate, self.verdicts, self.tasks,
                                 self.severity_summary)))
        written.append(store.write_csv(
            ARTIFACT_ITEMS_CSV,
            render_items_csv_rows(record.items, self.verdicts),
            fieldnames=["item_id", "category", "content_excerpt",
                        "evidence_refs", "evidence_count", "mandatory",
                        "confirmed_raw", "confirmed_by", "confirmed_on",
                        "opinion_excerpt", "effectively_confirmed",
                        "missing_fields", "severity_hint"]))
        written.append(store.write_csv(
            ARTIFACT_OPINIONS_CSV,
            render_opinions_csv_rows(record.opinions),
            fieldnames=["opinion_id", "item_id", "severity", "severity_weight",
                        "author", "raised_on", "text"]))
        written.append(store.write_jsonl(
            ARTIFACT_TASKS_JSONL, render_task_records(self.tasks)))
        written.append(store.write_json(
            ARTIFACT_GATE_JSON, render_gate_json(gate, self.branch_check)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_json(record, self.identity_issues,
                                     self.date_issues, self.branch_check,
                                     self.duplicate_opinions, self.config)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            {"total": len(self.selftest_results),
             "passed": sum(1 for c in self.selftest_results if c["passed"]),
             "cases": self.selftest_results}))

        # 报告内嵌验收断言表，存在自引用：两遍渲染使展示状态与最终一致。
        preview_checks = self._checks(report_text="")
        report = render_markdown(record, gate, self.verdicts, self.tasks,
                                 self.severity_summary, preview_checks,
                                 self.identity_issues, self.config)
        written.append(store.write_text(ARTIFACT_MD, report))
        final_checks = self._checks(report_text=report)
        report_final = render_markdown(record, gate, self.verdicts, self.tasks,
                                       self.severity_summary, final_checks,
                                       self.identity_issues, self.config)
        store.write_text(ARTIFACT_MD, report_final)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[APPROVAL_INPUT],
                       optional_upstream=37)
        self.record = load_approval_input(self.ctx)
        self._compute()
        written = self._write()
        gate = self.gate
        record = self.record
        assert gate is not None and record is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "approval_item_count": len(record.items),
                "mandatory_item_count": gate.mandatory_total,
                "confirmed_mandatory_count": gate.confirmed_count,
                "unconfirmed_mandatory_count": len(gate.unconfirmed_ids),
                "gate_state": gate.state,
                "phase4_blocked_actions": len(gate.blocked_actions),
                "action_task_count": len(self.tasks),
                "opinion_count": len(record.opinions),
                "identity_issue_count": len(self.identity_issues),
                "date_issue_count": len(self.date_issues),
                "branch_open_reachable": bool(self.branch_check.get(
                    "all_confirmed_open", False)),
                "version_fingerprint": gate.fingerprint,
                "approval_round": record.round_no,
                "upstream_037_available": record.upstream_available,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": record.data_origin,
            },
            note="审批项、确认布尔、书面意见全部来自录入材料；程序只做四要素"
                 "强校验、门禁状态机、整改行动项生成与多格式渲染，不代替导师批准",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 038 验收标准逐条转成基于产物/真实计算的断言。"""
        record = self.record
        gate = self.gate
        checks: list[Check] = []
        if record is None or gate is None:
            return [Check("record_loaded", False, "审批记录或门禁未计算")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        checks.append(Check(
            "approval_items_nonempty",
            bool(record.items) and all(
                x.item_id and x.category and x.content and x.evidence_refs
                for x in record.items),
            f"审批项 {len(record.items)} 条，schema 字段齐备",
            ARTIFACT_JSON))

        checks.append(Check(
            "evidence_refs_present",
            all(x.evidence_count >= 1 for x in record.items),
            f"证据引用数 {[x.evidence_count for x in record.items]}",
            ARTIFACT_ITEMS_CSV))

        effectively = {v.item_id: v.effectively_confirmed for v in self.verdicts}
        checks.append(Check(
            "written_confirmation_quad_enforced",
            all(effectively.get(x.item_id, False) == x.is_confirmed
                for x in record.items),
            "四要素强校验结论与审批项 is_confirmed 一致",
            ARTIFACT_VERIFICATION))

        unconfirmed = [v for v in self.verdicts if not v.effectively_confirmed]
        checks.append(Check(
            "unconfirmed_items_have_defects",
            all(v.missing_count >= 1 for v in unconfirmed),
            f"未确认项 {len(unconfirmed)} 条均登记缺失要素",
            ARTIFACT_VERIFICATION))

        recomputed_mandatory = [x for x in record.items if x.mandatory]
        recomputed_confirmed = sum(1 for x in recomputed_mandatory
                                   if effectively.get(x.item_id, False))
        expected_state = (GATE_OPEN if recomputed_mandatory
                          and recomputed_confirmed == len(recomputed_mandatory)
                          else GATE_BLOCKED)
        checks.append(Check(
            "gate_state_recomputed_consistent",
            gate.state == expected_state
            and gate.confirmed_count == recomputed_confirmed
            and gate.mandatory_total == len(recomputed_mandatory),
            f"门禁 {gate.state}，确认 {recomputed_confirmed}/"
            f"{len(recomputed_mandatory)}",
            ARTIFACT_GATE_JSON))

        if gate.state == GATE_BLOCKED:
            intercepted = _raises(
                lambda: assert_phase4_action(gate, "进入阶段四：系统实现"),
                GateBlockedError)
            phase4_ok = intercepted and bool(gate.blocked_actions)
        else:
            phase4_ok = assert_phase4_action(gate, "进入阶段四：系统实现") \
                and not gate.blocked_actions
        checks.append(Check(
            "phase4_action_gate_intercept",
            phase4_ok,
            ("BLOCKED：阶段四动作被 GateBlockedError 拦截" if gate.state == GATE_BLOCKED
             else "OPEN：阶段四动作放行"),
            ARTIFACT_GATE_JSON))

        checks.append(Check(
            "branch_coverage_both_reachable",
            bool(self.branch_check.get("all_confirmed_open", False))
            and self.branch_check.get("all_confirmed_state") == GATE_OPEN,
            "反事实自检确认 OPEN 分支可达，真实门禁仍以录入材料为准",
            ARTIFACT_GATE_JSON))

        checks.append(Check(
            "action_tasks_match_unconfirmed",
            len(self.tasks) == len(unconfirmed)
            and sorted(t.source_item_id for t in self.tasks)
            == sorted(v.item_id for v in unconfirmed),
            f"整改行动项 {len(self.tasks)} 条，逐一对应未确认项",
            ARTIFACT_TASKS_JSONL))

        checks.append(Check(
            "action_tasks_fields_complete",
            all(t.task_id and t.owner and t.priority and t.source_item_id
                and t.state == TASK_OPEN for t in self.tasks),
            "每条行动项含编号/责任/优先级/来源审批项/初始状态",
            ARTIFACT_TASKS_JSONL))

        if self.tasks:
            terminal_rejects = _raises(
                lambda: task_transition(
                    replace(self.tasks[0], state=TASK_RESOLVED), TASK_OPEN),
                TaskStateError)
        else:
            terminal_rejects = _raises(
                lambda: task_transition(
                    ActionTask(task_id="probe", state=TASK_CLOSED), TASK_OPEN),
                TaskStateError)
        checks.append(Check(
            "task_terminal_state_rejects_action",
            terminal_rejects,
            "行动项终态拒绝任何后续状态转换（闭环状态机）",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "opinions_severity_classified",
            all(o.severity in SEVERITY_LEVELS for o in record.opinions)
            and self.severity_summary.get("total") == len(record.opinions),
            f"意见 {len(record.opinions)} 条，严重度分布可复算",
            ARTIFACT_OPINIONS_CSV))

        checks.append(Check(
            "reviewer_identity_valid",
            self.identity_issues == [],
            f"审批人身份校验问题 {len(self.identity_issues)} 条",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "confirmation_dates_format_checked",
            all(is_valid_iso_date(x.confirmation.confirmed_on) == v.date_valid
                for x, v in zip([x for x in record.items], self.verdicts)),
            f"确认日期逐条校验，非法日期 {len(self.date_issues)} 条已登记",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "version_fingerprint_stable",
            gate.fingerprint == version_fingerprint(record.items, record.round_no)
            and len(gate.fingerprint) == 64,
            f"轮次 {record.round_no} 版本指纹可复算",
            ARTIFACT_JSON))

        checks.append(Check(
            "no_program_approval",
            all(x.confirmed == self.raw_confirmed_flags.get(x.item_id, False)
                for x in record.items)
            and all(effectively.get(x.item_id, False) <= x.confirmed
                    for x in record.items),
            "程序未把任何确认布尔从否提升为是（不代替导师批准）",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "structured_json_roundtrip",
            ApprovalRecord.from_dict(record.to_dict()).to_dict() == record.to_dict()
            and GateDecision.from_dict(gate.to_dict()).to_dict() == gate.to_dict(),
            "审批记录与门禁判定 JSON 往返一致",
            ARTIFACT_JSON))

        checks.append(Check(
            "items_csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_ITEMS_CSV)))
            == len(record.items)
            if self.store.exists(ARTIFACT_ITEMS_CSV) else False,
            f"CSV 行数等于审批项数 {len(record.items)}",
            ARTIFACT_ITEMS_CSV))

        checks.append(Check(
            "tasks_jsonl_line_count_matches",
            len(io.read_jsonl(self.store.resolve(ARTIFACT_TASKS_JSONL)))
            == len(self.tasks)
            if self.store.exists(ARTIFACT_TASKS_JSONL) else False,
            f"JSONL 行数等于行动项数 {len(self.tasks)}",
            ARTIFACT_TASKS_JSONL))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        report_ok = bool(report_text) and all(
            x.item_id in report_text for x in record.items)
        checks.append(Check(
            "report_contains_all_items",
            report_ok and gate.state in report_text,
            "Markdown 报告含全部审批项编号与门禁状态",
            ARTIFACT_MD))

        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准，便于人工复核",
            ARTIFACT_MD))

        checks.append(Check(
            "report_declares_no_program_approval",
            bool(report_text) and "不代替导师批准" in report_text,
            "报告明确声明程序不代替导师批准",
            ARTIFACT_MD))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step038


# ---------------------------------------------------------------------------
# 12. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 038 design_approval：书面确认强校验与阶段四门禁状态机")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置确定性自测（不依赖外部文件）")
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
