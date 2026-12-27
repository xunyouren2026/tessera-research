# -*- coding: utf-8 -*-
"""步骤 080/100 · discussion_approval（导师确认结论强度匹配证据强度）。

规格唯一来源：项目根 steps_data.py 的 num=80 记录，本模块不另写一套规格。
    职责  : 导师确认结论强度匹配证据强度
    输入  : 079（降级记录）
    输出  : 讨论确认记录
    产物  : outputs/080_approval.md
    验收  : 导师逐条确认主张-证据匹配；未匹配项不进投稿稿
    技能  : I1 claim_evidence_audit

这是**人工闸门步骤**（requires_human=True）。程序绝不代替导师批准任何主张，
只做四件真实可复算的事：

    1. 录入与规范化：读取待确认主张清单（每条含主张编号、079 降级后的当前强度、
       证据编号）与导师逐条确认记录（decision / 确认人 / 确认时间 / 理由 /
       已核对证据），把自由书写的等级与决定解析成受控枚举；解析失败即登记
       阻断级缺陷，不做"猜一个最接近的值"的兜底。
    2. 主张-证据匹配复算：每条主张的可支撑上限 = 其全部证据项可支撑强度的
       最小值（最弱证据决定上限）。批准项必须满足 rank(当前强度) <=
       rank(上限)，否则登记 APPROVED_ABOVE_EVIDENCE 并将其排除出投稿稿。
       证据缺失、核对证据编号不属于该主张、缺少核对记录同样阻断批准。
    3. 逐条闭环状态机：每条主张必须落到且只落到一个状态——已批准且匹配 /
       批准但强度超证据 / 已驳回 / 需返修 / 待确认 / 同轮多次决定冲突 /
       决定材料不合规。零条决定如实标记 pending（绝不自动通过），同一轮出现
       两条决定标记 conflict 并同时记录两条决定编号；只有"已批准且匹配"进入
       放行清单，其余全部进入"不进投稿稿"清单并生成待办行动项。
    4. 防篡改与独立复核：确认台账按（轮次,决定编号）排序后串成 SHA-256 哈希链，
       可从产物行逐条复算；台账可重放——重放出的每条主张的当前决定必须与状态表
       一致；再用同一输入、同一批次时间戳独立重跑一遍，逐字段比对状态表、放行
       清单、门禁结论与总账；最后跑九个"故意破坏"探针（重复决定 / 缺决定 /
       批准超证据 / 核对证据不属于该主张 / 缺理由 / 非法决定词 / 未知主张 /
       时间戳早于开审 / 确认人未登记），证明拦截器确实会触发。

产物（全部由结构化结果驱动，程序不新增任何研究句子）：
    * 主产物 `080_approval.md`：口径、确认人与轮次、逐条匹配表、未匹配排除
      清单、放行清单、待办与返修、台账核验、数据血缘、人工职责声明；
    * `080_approval_record.json`：完整结构化记录（主张、证据、决定、状态表、
      门禁、总账、台账、违规、核验、上游交叉核对）；
    * `080_claim_decisions.csv`：逐条状态表（下游与导师复核直接可用）；
    * `080_confirmation_ledger.jsonl`：追加式确认台账（含前驱哈希与自身哈希）；
    * `080_pending_actions.json`：未放行项的待办行动项；
    * `080_self_test.json` / `080_verification.json`：自测与核验记录。

它明确不做、也绝不伪装做的事：
    * 不代替导师做任何确认：缺确认记录一律 pending，不自动放行、不推断意图；
    * 不替作者改写主张、不判定研究本身是否成立，只核对"强度是否超过证据上限"；
    * 不把"确认记录已生成"说成"论文可以投稿"，投稿放行由人工在门禁结论上签字；
    * 不在正文写死任何方向名、文献题名、p 值、样本量、效应量或研究结论；
    * 不把合成自检材料当科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把缺失的上游 079 当作失败：可用则做强度交叉核对，不可用如实记因；
    * 不读取编号不小于本步的产物，也不写任何别的步骤目录；
    * 缺必需输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 080_discussion_approval/s080_discussion_approval.py --self-test
    python 080_discussion_approval/s080_discussion_approval.py --selftest
    python -m research_agent run 080 --selftest
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（080_discussion_approval/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
# 缺输入一律由框架抛 EvidenceError；此导入保持与其他步骤一致的契约。
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的枚举（方法学阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 80
SLUG = "discussion_approval"

INPUT_NAME = "080_input"

ARTIFACT_MD = "080_approval.md"
ARTIFACT_RECORD = "080_approval_record.json"
ARTIFACT_DECISIONS = "080_claim_decisions.csv"
ARTIFACT_LEDGER = "080_confirmation_ledger.jsonl"
ARTIFACT_PENDING = "080_pending_actions.json"
ARTIFACT_SELFTEST = "080_self_test.json"
ARTIFACT_VERIFICATION = "080_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 主张强度等级：A 最强、E 最弱。等级是方法学枚举，用来描述"这句话主张到哪一层
# 关系"，不是对研究价值的评价；判定只依赖秩，不依赖标签文字。
GRADE_ORDER = ("A", "B", "C", "D", "E")
GRADE_RANK = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
STRONGEST_GRADE = GRADE_ORDER[0]
WEAKEST_GRADE = GRADE_ORDER[-1]
MAX_GRADE_RANK = GRADE_RANK[STRONGEST_GRADE]
MIN_GRADE_RANK = GRADE_RANK[WEAKEST_GRADE]

GRADE_LABELS = {
    "A": "强断言级（因果或普适）",
    "B": "比较级断言",
    "C": "关联级断言",
    "D": "描述级断言",
    "E": "仅记录或不确定表述",
}
GRADE_SHORT = {
    "A": "强断言", "B": "比较", "C": "关联", "D": "描述", "E": "仅记录",
}

# 输入里允许的等级书写别名（解析后统一成单个大写字母）。
GRADE_ALIASES = {
    "a": "A", "grade_a": "A", "gradea": "A", "level_a": "A",
    "强断言": "A", "强断言级": "A", "a级": "A",
    "b": "B", "grade_b": "B", "gradeb": "B", "level_b": "B",
    "比较": "B", "比较级": "B", "b级": "B",
    "c": "C", "grade_c": "C", "gradec": "C", "level_c": "C",
    "关联": "C", "关联级": "C", "c级": "C",
    "d": "D", "grade_d": "D", "graded": "D", "level_d": "D",
    "描述": "D", "描述级": "D", "d级": "D",
    "e": "E", "grade_e": "E", "gradee": "E", "level_e": "E",
    "仅记录": "E", "不确定": "E", "e级": "E", "weakest": "E",
}

# 导师决定：三选一，不接受"默认通过"或空值。
DECISION_APPROVED = "approved"
DECISION_REJECTED = "rejected"
DECISION_NEEDS_REVISION = "needs_revision"
DECISION_KINDS = (DECISION_APPROVED, DECISION_REJECTED, DECISION_NEEDS_REVISION)
DECISION_LABELS = {
    DECISION_APPROVED: "确认通过",
    DECISION_REJECTED: "驳回",
    DECISION_NEEDS_REVISION: "需返修",
}
DECISION_ORDER = {name: index for index, name in enumerate(DECISION_KINDS)}
DECISION_ALIASES = {
    "approved": DECISION_APPROVED, "approve": DECISION_APPROVED,
    "pass": DECISION_APPROVED, "ok": DECISION_APPROVED,
    "通过": DECISION_APPROVED, "确认通过": DECISION_APPROVED,
    "同意": DECISION_APPROVED, "批准": DECISION_APPROVED,
    "rejected": DECISION_REJECTED, "reject": DECISION_REJECTED,
    "denied": DECISION_REJECTED, "驳回": DECISION_REJECTED,
    "不通过": DECISION_REJECTED, "拒绝": DECISION_REJECTED,
    "needs_revision": DECISION_NEEDS_REVISION,
    "revision": DECISION_NEEDS_REVISION, "revise": DECISION_NEEDS_REVISION,
    "需返修": DECISION_NEEDS_REVISION, "待修订": DECISION_NEEDS_REVISION,
    "需修改": DECISION_NEEDS_REVISION,
}

# 主张在本次确认中的状态（互斥且穷尽，合计必须等于主张总数）。
STATUS_MATCHED = "approved_matched"
STATUS_ABOVE_EVIDENCE = "approved_above_evidence"
STATUS_REJECTED = "rejected"
STATUS_NEEDS_REVISION = "needs_revision"
STATUS_PENDING = "pending"
STATUS_CONFLICT = "conflict"
STATUS_INVALID = "invalid"
VERDICT_STATUSES = (
    STATUS_MATCHED,
    STATUS_ABOVE_EVIDENCE,
    STATUS_REJECTED,
    STATUS_NEEDS_REVISION,
    STATUS_PENDING,
    STATUS_CONFLICT,
    STATUS_INVALID,
)
STATUS_LABELS = {
    STATUS_MATCHED: "已批准且强度匹配",
    STATUS_ABOVE_EVIDENCE: "批准但强度超证据",
    STATUS_REJECTED: "已驳回",
    STATUS_NEEDS_REVISION: "需返修",
    STATUS_PENDING: "待导师确认",
    STATUS_CONFLICT: "同轮决定冲突",
    STATUS_INVALID: "决定材料不合规",
}
STATUS_ORDER = {name: index for index, name in enumerate(VERDICT_STATUSES)}

# 阶段门禁状态：只有 ready 才表示"放行清单已可用于投稿稿整合"。
GATE_READY = "ready_for_manuscript"
GATE_PENDING = "pending_confirmation"
GATE_REVISION = "revision_required"
GATE_MISMATCH = "evidence_mismatch"
GATE_INVALID = "record_invalid"
GATE_EMPTY = "empty_manuscript"
GATE_STATES = (
    GATE_READY, GATE_PENDING, GATE_REVISION, GATE_MISMATCH, GATE_INVALID,
    GATE_EMPTY,
)
GATE_LABELS = {
    GATE_READY: "全部决定闭环且强度匹配，放行清单可用于投稿稿",
    GATE_PENDING: "仍有主张未获导师确认，投稿稿不得定稿",
    GATE_REVISION: "存在需返修主张，返修后须重新确认",
    GATE_MISMATCH: "存在批准但强度超过证据上限的主张，必须先降级或撤回",
    GATE_INVALID: "决定记录存在冲突或材料不合规，须重录后重跑",
    GATE_EMPTY: "全部主张均未获放行，当前没有可进投稿稿的内容",
}

SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_ORDER = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# 违规代码（机器可读；渲染、核验、验收都按代码核对）。
CODE_NO_CLAIMS = "NO_CLAIMS"
CODE_NO_EVIDENCE = "NO_EVIDENCE"
CODE_NO_DECISIONS = "NO_DECISIONS"
CODE_NO_APPROVERS = "NO_APPROVERS"
CODE_CLAIM_ID_INVALID = "CLAIM_ID_INVALID"
CODE_CLAIM_ID_DUPLICATE = "CLAIM_ID_DUPLICATE"
CODE_CLAIM_GRADE_INVALID = "CLAIM_GRADE_INVALID"
CODE_CLAIM_TEXT_EMPTY = "CLAIM_TEXT_EMPTY"
CODE_EVIDENCE_ID_INVALID = "EVIDENCE_ID_INVALID"
CODE_EVIDENCE_ID_DUPLICATE = "EVIDENCE_ID_DUPLICATE"
CODE_EVIDENCE_GRADE_INVALID = "EVIDENCE_GRADE_INVALID"
CODE_EVIDENCE_MISSING = "CLAIM_EVIDENCE_MISSING"
CODE_EVIDENCE_REF_UNKNOWN = "EVIDENCE_REF_UNKNOWN"
CODE_DECISION_ID_INVALID = "DECISION_ID_INVALID"
CODE_DECISION_ID_DUPLICATE = "DECISION_ID_DUPLICATE"
CODE_DECISION_CLAIM_UNKNOWN = "DECISION_CLAIM_UNKNOWN"
CODE_DECISION_TOKEN_INVALID = "DECISION_TOKEN_INVALID"
CODE_DECISION_DUPLICATE = "DECISION_DUPLICATE_IN_ROUND"
CODE_CLAIM_PENDING = "CLAIM_PENDING_CONFIRMATION"
CODE_CONFIRMER_UNKNOWN = "CONFIRMER_NOT_REGISTERED"
CODE_CONFIRMER_ROLE_INVALID = "CONFIRMER_ROLE_INVALID"
CODE_TIMESTAMP_INVALID = "CONFIRMED_AT_INVALID"
CODE_TIMESTAMP_NO_TZ = "CONFIRMED_AT_NO_TIMEZONE"
CODE_TIMESTAMP_BEFORE_SESSION = "CONFIRMED_BEFORE_SESSION"
CODE_TIMESTAMP_AFTER_DEADLINE = "CONFIRMED_AFTER_DEADLINE"
CODE_RATIONALE_MISSING = "RATIONALE_MISSING"
CODE_RATIONALE_TOO_SHORT = "RATIONALE_TOO_SHORT"
CODE_EVIDENCE_NOT_CHECKED = "EVIDENCE_NOT_CHECKED"
CODE_EVIDENCE_CHECK_UNKNOWN = "CHECKED_EVIDENCE_UNKNOWN"
CODE_APPROVED_ABOVE_EVIDENCE = "APPROVED_ABOVE_EVIDENCE"
CODE_MISSING_REQUESTED_CHANGE = "MISSING_REQUESTED_CHANGE"
CODE_ROUND_INVALID = "DECISION_ROUND_INVALID"
CODE_GRADE_MISMATCH_UPSTREAM = "CLAIM_GRADE_MISMATCH_VS_079"
CODE_EVIDENCE_CEILING_UNDEFINED = "EVIDENCE_CEILING_UNDEFINED"

DEFAULT_CONFIG: dict[str, Any] = {
    "min_rationale_chars": 8,
    "min_claim_text_chars": 4,
    "require_rationale": True,
    "require_checked_evidence_for_approval": True,
    "require_timezone": True,
    "allow_empty_checked_evidence_for_rejection": True,
    "approval_round": 1,
    "allowed_roles": ["导师", "supervisor", "mentor"],
    "mentor_role_marker": "导师",
    "max_decision_per_claim_per_round": 1,
}

# 主报告固定章节（顺序即编号）。
DOC_SECTIONS = (
    "口径与总览",
    "确认人、轮次与时间窗",
    "主张-证据逐条匹配表",
    "未匹配项与不进投稿稿清单",
    "可进投稿稿清单",
    "待确认与返修办事项",
    "确认台账与独立复核",
    "数据血缘与上游交叉核对",
    "人工职责声明",
)

# 确认台账固定字段（扁平存储，便于 JSONL 读写与哈希复算）。
LEDGER_FIELDS = (
    "seq", "decision_id", "claim_id", "round_no", "decision",
    "confirmer", "confirmed_at", "claim_grade", "evidence_ceiling",
    "rationale_sha256", "prev_hash", "entry_hash",
)

# 逐条状态表 CSV 的固定表头。
DECISION_FIELDS = (
    "claim_id", "claim_grade", "evidence_ceiling", "strength_margin",
    "evidence_count", "status", "decision", "decision_id", "confirmer",
    "confirmed_at", "checked_evidence_ids", "rationale",
    "included_in_manuscript", "exclusion_code", "issue_codes",
)

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
WORKSPACE_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")
ISO_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")

# 可选上游步骤：本步规格输入为 079，按可选读取（缺失不算失败）。
DEFAULT_UPSTREAM_TARGETS = (79,)

# 待办行动项的固定动作类型（由状态直接映射，不做模糊措辞）。
ACTION_PENDING = "request_mentor_decision"
ACTION_REVISION = "author_revise_then_reconfirm"
ACTION_CONFLICT = "mentor_rerecord_single_decision"
ACTION_ABOVE = "downgrade_or_withdraw_claim"
ACTION_INVALID = "fix_invalid_decision_record"
ACTION_WITHDRAW = "withdraw_rejected_claim"
ACTION_LABELS = {
    ACTION_PENDING: "请导师逐条录入确认决定",
    ACTION_REVISION: "按返修要求修改主张后重新提交确认",
    ACTION_CONFLICT: "同一轮只保留一条决定，重录冲突项",
    ACTION_ABOVE: "把主张降到证据上限以内或撤回该主张",
    ACTION_INVALID: "修复不合规的决定材料后重跑本步",
    ACTION_WITHDRAW: "接受驳回结论，该主张不写入投稿稿",
}


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class ApprovalInputError(ValueError):
    """080_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class GradeScaleError(ValueError):
    """等级模型不成立（等级书写无法解析 / 不在 A..E 内）。"""


class DecisionRecordError(ValueError):
    """单条确认记录不可用（缺确认人 / 时间 / 理由 / 决定词非法）。"""


class ApprovalStructureError(RuntimeError):
    """确认批次存在阻断级缺陷，整步判定不合格（携带全部违规记录）。"""

    def __init__(self, message: str,
                 violations: Sequence["Violation"] | None = None) -> None:
        super().__init__(message)
        self.violations: list[Violation] = list(violations or [])

    def codes(self) -> list[str]:
        return sorted({item.code for item in self.violations
                       if item.severity == SEVERITY_BLOCKING})


class RecomputeMismatchError(RuntimeError):
    """独立第二遍重算与首次结果不一致，属于程序错误。"""


class GateBlockedError(RuntimeError):
    """门禁未就绪时试图把内容并入投稿稿：一律拒绝并说明原因。"""


# ---------------------------------------------------------------------------
# 2. 标量解析小工具（JSON 值 -> 受控 Python 值，绝不静默兜底）
# ---------------------------------------------------------------------------


def _as_optional_int(raw: Any) -> int | None:
    """把 JSON 可表示的值转为整数或 None；布尔与不可解析值一律视为缺失。"""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def _as_str_list(raw: Any) -> list[str]:
    """把标量/列表统一成去空白的字符串列表，保持输入顺序并去重。"""
    if raw is None:
        return []
    items: list[str] = []
    if isinstance(raw, str):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = item.strip()
        if not text:
            continue
        key = normalize_token(text)
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def _as_bool(raw: Any, *, default: bool = False) -> bool:
    """宽松布尔解析：只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in ("1", "true", "yes", "y", "on", "是", "启用"):
            return True
        if text in ("0", "false", "no", "n", "off", "否", "关闭"):
            return False
    return default


def _as_float(raw: Any, *, default: float = 0.0) -> float:
    if raw is None or isinstance(raw, bool):
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return default
    return value if math.isfinite(value) else default


def _as_mapping_list(raw: Any) -> list[dict[str, Any]]:
    """只保留有键对象；非对象条目丢弃，避免把伪造来源带进产物。"""
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, Mapping):
            out.append({str(key): item[key] for key in item})
    return out


def _as_count_map(raw: Any, keys: Sequence[str]) -> dict[str, int]:
    """把 JSON 对象解析成固定键的整数计数表（缺键补 0）。"""
    out: dict[str, int] = {key: 0 for key in keys}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            name = str(key)
            if name in out:
                out[name] = int(_as_optional_int(value) or 0)
    return out


# ---------------------------------------------------------------------------
# 3. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class EvidenceItem:
    """一条证据项：它是判断"主张强度上限"的唯一依据。"""

    evidence_id: str
    max_supported_grade: str = ""
    design: str = ""
    source: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "max_supported_grade": self.max_supported_grade,
            "max_supported_rank": grade_rank(self.max_supported_grade),
            "design": self.design,
            "source": self.source,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceItem":
        raw_grade = str(payload.get("max_supported_grade") or "").strip()
        parsed = parse_grade(raw_grade)
        return cls(
            evidence_id=str(payload.get("evidence_id", "")).strip(),
            max_supported_grade=parsed if parsed else raw_grade,
            design=str(payload.get("design") or ""),
            source=str(payload.get("source") or ""),
            note=str(payload.get("note") or ""),
        )

    def grade_is_valid(self) -> bool:
        return parse_grade(self.max_supported_grade) is not None

    def canonical_grade(self) -> str:
        parsed = parse_grade(self.max_supported_grade)
        return parsed if parsed else ""


@dataclass
class ClaimItem:
    """一条待确认主张：当前强度 + 证据编号清单 + 正文。"""

    claim_id: str
    claim_grade: str = ""
    text: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    section: str = ""
    downgraded_by: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "claim_grade": self.claim_grade,
            "claim_grade_label": grade_label(self.claim_grade),
            "claim_rank": grade_rank(self.claim_grade),
            "text": self.text,
            "text_sha256": sha256_text(self.text),
            "text_length": text_length(self.text),
            "evidence_ids": list(self.evidence_ids),
            "evidence_count": len(self.evidence_ids),
            "section": self.section,
            "downgraded_by": self.downgraded_by,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimItem":
        raw_grade = str(payload.get("claim_grade")
                        or payload.get("grade") or "").strip()
        parsed = parse_grade(raw_grade)
        return cls(
            claim_id=str(payload.get("claim_id", "")).strip(),
            claim_grade=parsed if parsed else raw_grade,
            text=str(payload.get("text") or ""),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            section=str(payload.get("section") or ""),
            downgraded_by=str(payload.get("downgraded_by") or ""),
            note=str(payload.get("note") or ""),
        )

    def grade_is_valid(self) -> bool:
        return parse_grade(self.claim_grade) is not None

    def canonical_grade(self) -> str:
        parsed = parse_grade(self.claim_grade)
        return parsed if parsed else ""

    def clone(self) -> "ClaimItem":
        return ClaimItem.from_dict(self.to_dict())


@dataclass
class ConfirmationDecision:
    """导师对一条主张的一次确认记录：决定 + 确认人 + 时间 + 理由 + 核对证据。"""

    decision_id: str
    claim_id: str
    decision: str = ""
    confirmer: str = ""
    confirmer_role: str = ""
    confirmed_at: str = ""
    rationale: str = ""
    checked_evidence_ids: list[str] = field(default_factory=list)
    requested_change: str = ""
    round_no: int = 1
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "claim_id": self.claim_id,
            "decision": self.decision,
            "decision_label": DECISION_LABELS.get(self.decision, "未识别"),
            "confirmer": self.confirmer,
            "confirmer_role": self.confirmer_role,
            "confirmed_at": self.confirmed_at,
            "rationale": self.rationale,
            "rationale_sha256": sha256_text(normalize_text(self.rationale)),
            "checked_evidence_ids": list(self.checked_evidence_ids),
            "requested_change": self.requested_change,
            "round_no": int(self.round_no),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfirmationDecision":
        raw = str(payload.get("decision") or "").strip()
        parsed = parse_decision(raw)
        return cls(
            decision_id=str(payload.get("decision_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            decision=parsed if parsed else raw,
            confirmer=str(payload.get("confirmer") or ""),
            confirmer_role=str(payload.get("confirmer_role") or ""),
            confirmed_at=str(payload.get("confirmed_at") or ""),
            rationale=str(payload.get("rationale") or ""),
            checked_evidence_ids=_as_str_list(
                payload.get("checked_evidence_ids")),
            requested_change=str(payload.get("requested_change") or ""),
            round_no=int(_as_optional_int(payload.get("round_no")) or 1),
            note=str(payload.get("note") or ""),
        )

    def decision_is_valid(self) -> bool:
        return parse_decision(self.decision) is not None

    def canonical_decision(self) -> str:
        parsed = parse_decision(self.decision)
        return parsed if parsed else ""

    def has_rationale(self, minimum: int = 1) -> bool:
        return text_length(self.rationale) >= max(1, minimum)

    def clone(self) -> "ConfirmationDecision":
        return ConfirmationDecision.from_dict(self.to_dict())


@dataclass
class LedgerEntry:
    """确认台账的一条记录（带前驱哈希与自身哈希，可复算）。"""

    seq: int
    decision_id: str
    claim_id: str
    round_no: int
    decision: str
    confirmer: str
    confirmed_at: str
    claim_grade: str
    evidence_ceiling: str
    rationale_sha256: str
    prev_hash: str = ""
    entry_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": int(self.seq),
            "decision_id": self.decision_id,
            "claim_id": self.claim_id,
            "round_no": int(self.round_no),
            "decision": self.decision,
            "confirmer": self.confirmer,
            "confirmed_at": self.confirmed_at,
            "claim_grade": self.claim_grade,
            "evidence_ceiling": self.evidence_ceiling,
            "rationale_sha256": self.rationale_sha256,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LedgerEntry":
        return cls(
            seq=int(_as_optional_int(payload.get("seq")) or 0),
            decision_id=str(payload.get("decision_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            round_no=int(_as_optional_int(payload.get("round_no")) or 0),
            decision=str(payload.get("decision") or ""),
            confirmer=str(payload.get("confirmer") or ""),
            confirmed_at=str(payload.get("confirmed_at") or ""),
            claim_grade=str(payload.get("claim_grade") or ""),
            evidence_ceiling=str(payload.get("evidence_ceiling") or ""),
            rationale_sha256=str(payload.get("rationale_sha256") or ""),
            prev_hash=str(payload.get("prev_hash") or ""),
            entry_hash=str(payload.get("entry_hash") or ""),
        )


@dataclass
class ClaimVerdict:
    """一条主张在本次确认中的判定：状态 + 决定 + 是否放行 + 原因代码。"""

    claim_id: str
    claim_grade: str = ""
    evidence_ceiling: str = ""
    strength_margin: int = 0
    evidence_count: int = 0
    evidence_missing: list[str] = field(default_factory=list)
    status: str = STATUS_PENDING
    decision_id: str = ""
    decision: str = ""
    confirmer: str = ""
    confirmed_at: str = ""
    rationale: str = ""
    checked_evidence_ids: list[str] = field(default_factory=list)
    requested_change: str = ""
    included: bool = False
    exclusion_code: str = ""
    issue_codes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "claim_grade": self.claim_grade,
            "claim_grade_label": grade_label(self.claim_grade),
            "evidence_ceiling": self.evidence_ceiling,
            "evidence_ceiling_label": grade_label(self.evidence_ceiling),
            "strength_margin": int(self.strength_margin),
            "evidence_count": int(self.evidence_count),
            "evidence_missing": list(self.evidence_missing),
            "status": self.status,
            "status_label": STATUS_LABELS.get(self.status, "未登记"),
            "decision_id": self.decision_id,
            "decision": self.decision,
            "decision_label": DECISION_LABELS.get(self.decision, "未登记"),
            "confirmer": self.confirmer,
            "confirmed_at": self.confirmed_at,
            "rationale": self.rationale,
            "checked_evidence_ids": list(self.checked_evidence_ids),
            "requested_change": self.requested_change,
            "included_in_manuscript": bool(self.included),
            "exclusion_code": self.exclusion_code,
            "issue_codes": list(self.issue_codes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimVerdict":
        return cls(
            claim_id=str(payload.get("claim_id", "")).strip(),
            claim_grade=str(payload.get("claim_grade") or ""),
            evidence_ceiling=str(payload.get("evidence_ceiling") or ""),
            strength_margin=int(_as_optional_int(
                payload.get("strength_margin")) or 0),
            evidence_count=int(_as_optional_int(
                payload.get("evidence_count")) or 0),
            evidence_missing=_as_str_list(payload.get("evidence_missing")),
            status=str(payload.get("status") or STATUS_PENDING),
            decision_id=str(payload.get("decision_id") or ""),
            decision=str(payload.get("decision") or ""),
            confirmer=str(payload.get("confirmer") or ""),
            confirmed_at=str(payload.get("confirmed_at") or ""),
            rationale=str(payload.get("rationale") or ""),
            checked_evidence_ids=_as_str_list(
                payload.get("checked_evidence_ids")),
            requested_change=str(payload.get("requested_change") or ""),
            included=bool(payload.get("included_in_manuscript", False)),
            exclusion_code=str(payload.get("exclusion_code") or ""),
            issue_codes=_as_str_list(payload.get("issue_codes")),
        )

    def is_released(self) -> bool:
        return self.included and self.status == STATUS_MATCHED


@dataclass
class GateDecision:
    """阶段门禁：状态 + 放行清单 + 排除清单 + 阻断原因。"""

    state: str = GATE_INVALID
    manuscript_claim_ids: list[str] = field(default_factory=list)
    excluded_claim_ids: list[str] = field(default_factory=list)
    blocking_reasons: list[str] = field(default_factory=list)
    status_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "state_label": GATE_LABELS.get(self.state, "未登记"),
            "manuscript_claim_ids": list(self.manuscript_claim_ids),
            "manuscript_claim_count": len(self.manuscript_claim_ids),
            "excluded_claim_ids": list(self.excluded_claim_ids),
            "excluded_claim_count": len(self.excluded_claim_ids),
            "blocking_reasons": list(self.blocking_reasons),
            "status_counts": {status: int(self.status_counts.get(status, 0))
                              for status in VERDICT_STATUSES},
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GateDecision":
        return cls(
            state=str(payload.get("state") or GATE_INVALID),
            manuscript_claim_ids=_as_str_list(
                payload.get("manuscript_claim_ids")),
            excluded_claim_ids=_as_str_list(payload.get("excluded_claim_ids")),
            blocking_reasons=_as_str_list(payload.get("blocking_reasons")),
            status_counts=_as_count_map(payload.get("status_counts"),
                                        VERDICT_STATUSES),
        )

    def allow_manuscript(self) -> bool:
        if self.state != GATE_READY:
            raise GateBlockedError(
                f"门禁状态 {self.state}（{GATE_LABELS.get(self.state, '')}）："
                f"放行清单暂不可并入投稿稿；阻断原因："
                f"{'；'.join(self.blocking_reasons[:3]) or '未登记'}")
        return True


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
class PendingAction:
    """未放行项对应的待办行动项（谁做什么，来自真实状态而非模板）。"""

    action_id: str
    claim_id: str
    action: str
    owner: str
    reason_code: str
    detail: str
    due: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "claim_id": self.claim_id,
            "action": self.action,
            "action_label": ACTION_LABELS.get(self.action, "未登记动作"),
            "owner": self.owner,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "due": self.due,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PendingAction":
        return cls(
            action_id=str(payload.get("action_id", "")),
            claim_id=str(payload.get("claim_id", "")),
            action=str(payload.get("action", "")),
            owner=str(payload.get("owner", "")),
            reason_code=str(payload.get("reason_code", "")),
            detail=str(payload.get("detail", "")),
            due=str(payload.get("due", "")),
        )


@dataclass
class ApprovalSummary:
    """确认批次总账：每个数字都能从产物记录独立重算。"""

    claim_total: int = 0
    evidence_total: int = 0
    decision_total: int = 0
    approver_total: int = 0
    current_round: int = 1
    current_decisions: int = 0
    superseded_decisions: int = 0
    matched_total: int = 0
    above_evidence_total: int = 0
    rejected_total: int = 0
    needs_revision_total: int = 0
    pending_total: int = 0
    conflict_total: int = 0
    invalid_total: int = 0
    decided_total: int = 0
    includable_total: int = 0
    excluded_total: int = 0
    coverage_ratio: float = 0.0
    match_ratio: float = 0.0
    release_ratio: float = 0.0
    mean_margin: float = 0.0
    ledger_length: int = 0
    ledger_head: str = ""
    blocking_count: int = 0
    warning_count: int = 0
    action_total: int = 0
    gate_state: str = GATE_INVALID
    accounted: bool = False
    status_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_total": int(self.claim_total),
            "evidence_total": int(self.evidence_total),
            "decision_total": int(self.decision_total),
            "approver_total": int(self.approver_total),
            "current_round": int(self.current_round),
            "current_decisions": int(self.current_decisions),
            "superseded_decisions": int(self.superseded_decisions),
            "matched_total": int(self.matched_total),
            "above_evidence_total": int(self.above_evidence_total),
            "rejected_total": int(self.rejected_total),
            "needs_revision_total": int(self.needs_revision_total),
            "pending_total": int(self.pending_total),
            "conflict_total": int(self.conflict_total),
            "invalid_total": int(self.invalid_total),
            "decided_total": int(self.decided_total),
            "includable_total": int(self.includable_total),
            "excluded_total": int(self.excluded_total),
            "coverage_ratio": float(self.coverage_ratio),
            "match_ratio": float(self.match_ratio),
            "release_ratio": float(self.release_ratio),
            "mean_margin": float(self.mean_margin),
            "ledger_length": int(self.ledger_length),
            "ledger_head": self.ledger_head,
            "blocking_count": int(self.blocking_count),
            "warning_count": int(self.warning_count),
            "action_total": int(self.action_total),
            "gate_state": self.gate_state,
            "status_counts": {status: int(self.status_counts.get(status, 0))
                              for status in VERDICT_STATUSES},
            "accounted": bool(self.accounted),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ApprovalSummary":
        return cls(
            claim_total=int(_as_optional_int(payload.get("claim_total")) or 0),
            evidence_total=int(_as_optional_int(
                payload.get("evidence_total")) or 0),
            decision_total=int(_as_optional_int(
                payload.get("decision_total")) or 0),
            approver_total=int(_as_optional_int(
                payload.get("approver_total")) or 0),
            current_round=int(_as_optional_int(
                payload.get("current_round")) or 1),
            current_decisions=int(_as_optional_int(
                payload.get("current_decisions")) or 0),
            superseded_decisions=int(_as_optional_int(
                payload.get("superseded_decisions")) or 0),
            matched_total=int(_as_optional_int(
                payload.get("matched_total")) or 0),
            above_evidence_total=int(_as_optional_int(
                payload.get("above_evidence_total")) or 0),
            rejected_total=int(_as_optional_int(
                payload.get("rejected_total")) or 0),
            needs_revision_total=int(_as_optional_int(
                payload.get("needs_revision_total")) or 0),
            pending_total=int(_as_optional_int(
                payload.get("pending_total")) or 0),
            conflict_total=int(_as_optional_int(
                payload.get("conflict_total")) or 0),
            invalid_total=int(_as_optional_int(
                payload.get("invalid_total")) or 0),
            decided_total=int(_as_optional_int(
                payload.get("decided_total")) or 0),
            includable_total=int(_as_optional_int(
                payload.get("includable_total")) or 0),
            excluded_total=int(_as_optional_int(
                payload.get("excluded_total")) or 0),
            coverage_ratio=_as_float(payload.get("coverage_ratio")),
            match_ratio=_as_float(payload.get("match_ratio")),
            release_ratio=_as_float(payload.get("release_ratio")),
            mean_margin=_as_float(payload.get("mean_margin")),
            ledger_length=int(_as_optional_int(
                payload.get("ledger_length")) or 0),
            ledger_head=str(payload.get("ledger_head") or ""),
            blocking_count=int(_as_optional_int(
                payload.get("blocking_count")) or 0),
            warning_count=int(_as_optional_int(
                payload.get("warning_count")) or 0),
            action_total=int(_as_optional_int(
                payload.get("action_total")) or 0),
            gate_state=str(payload.get("gate_state") or GATE_INVALID),
            status_counts=_as_count_map(payload.get("status_counts"),
                                        VERDICT_STATUSES),
            accounted=_as_bool(payload.get("accounted")),
        )


@dataclass
class ApprovalBundle:
    """一次确认批次的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any] = field(default_factory=dict)
    run_ts: str = ""
    approval_round: int = 1
    session: dict[str, Any] = field(default_factory=dict)
    approvers: list[dict[str, Any]] = field(default_factory=list)
    claims: list[ClaimItem] = field(default_factory=list)
    evidence: list[EvidenceItem] = field(default_factory=list)
    decisions: list[ConfirmationDecision] = field(default_factory=list)
    verdicts: list[ClaimVerdict] = field(default_factory=list)
    gate: GateDecision = field(default_factory=GateDecision)
    summary: ApprovalSummary = field(default_factory=ApprovalSummary)
    ledger: list[LedgerEntry] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    actions: list[PendingAction] = field(default_factory=list)
    ledger_check: dict[str, Any] = field(default_factory=dict)
    replay_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    upstream_check: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "run_ts": self.run_ts,
            "approval_round": int(self.approval_round),
            "session": dict(self.session),
            "approvers": [dict(item) for item in self.approvers],
            "claims": [item.to_dict() for item in self.claims],
            "evidence": [item.to_dict() for item in self.evidence],
            "decisions": [item.to_dict() for item in self.decisions],
            "verdicts": [item.to_dict() for item in self.verdicts],
            "gate": self.gate.to_dict(),
            "summary": self.summary.to_dict(),
            "ledger": [item.to_dict() for item in self.ledger],
            "violations": [item.to_dict() for item in self.violations],
            "actions": [item.to_dict() for item in self.actions],
            "ledger_check": dict(self.ledger_check),
            "replay_check": dict(self.replay_check),
            "recompute_check": dict(self.recompute_check),
            "upstream_check": dict(self.upstream_check),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ApprovalBundle":
        return cls(
            config=dict(payload.get("config", {})),
            run_ts=str(payload.get("run_ts") or ""),
            approval_round=int(_as_optional_int(
                payload.get("approval_round")) or 1),
            session={str(k): v for k, v in
                     dict(payload.get("session", {})).items()},
            approvers=_as_mapping_list(payload.get("approvers")),
            claims=[ClaimItem.from_dict(x)
                    for x in payload.get("claims", [])
                    if isinstance(x, Mapping)],
            evidence=[EvidenceItem.from_dict(x)
                      for x in payload.get("evidence", [])
                      if isinstance(x, Mapping)],
            decisions=[ConfirmationDecision.from_dict(x)
                       for x in payload.get("decisions", [])
                       if isinstance(x, Mapping)],
            verdicts=[ClaimVerdict.from_dict(x)
                      for x in payload.get("verdicts", [])
                      if isinstance(x, Mapping)],
            gate=GateDecision.from_dict(payload.get("gate", {})),
            summary=ApprovalSummary.from_dict(payload.get("summary", {})),
            ledger=[LedgerEntry.from_dict(x)
                    for x in payload.get("ledger", [])
                    if isinstance(x, Mapping)],
            violations=[Violation.from_dict(x)
                        for x in payload.get("violations", [])
                        if isinstance(x, Mapping)],
            actions=[PendingAction.from_dict(x)
                     for x in payload.get("actions", [])
                     if isinstance(x, Mapping)],
            ledger_check=dict(payload.get("ledger_check", {})),
            replay_check=dict(payload.get("replay_check", {})),
            recompute_check=dict(payload.get("recompute_check", {})),
            upstream_check=dict(payload.get("upstream_check", {})),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice") or ""),
        )

    def blocking(self) -> list[Violation]:
        return [item for item in self.violations
                if item.severity == SEVERITY_BLOCKING]

    def warnings(self) -> list[Violation]:
        return [item for item in self.violations
                if item.severity == SEVERITY_WARNING]

    def verdict_of(self, claim_id: str) -> ClaimVerdict | None:
        target = normalize_token(claim_id)
        for item in self.verdicts:
            if normalize_token(item.claim_id) == target:
                return item
        return None

    def released(self) -> list[ClaimVerdict]:
        return [item for item in self.verdicts if item.is_released()]

    def excluded(self) -> list[ClaimVerdict]:
        return [item for item in self.verdicts if not item.included]

    def ledger_head(self) -> str:
        return str(self.ledger_check.get("head", ""))

    def genesis(self) -> str:
        return str(self.ledger_check.get("genesis", ""))


# ---------------------------------------------------------------------------
# 4. 文本、等级、时间与序列化内核（全部本文件内联实现）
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


def display_text(text: Any) -> str:
    """展示用清理：只折叠空白，不做 NFKC，避免把中文标点改写成半角。"""
    if text is None:
        return ""
    return " ".join(str(text).split())


def text_length(text: Any) -> int:
    """去空白折叠后的字符数（中文按字计，用于理由与正文长度门槛）。"""
    return len(normalize_text(text))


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
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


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
    """切成拉丁词与单字中文的记号集合，用于文本相似度计算。"""
    return {token.lower() for token in TOKEN_RE.findall(str(text or ""))}


def jaccard(left: Any, right: Any) -> float:
    """两段文本的记号 Jaccard 相似度；两侧皆空时返回 0.0。"""
    a = token_set(left)
    b = token_set(right)
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def safe_ratio(numerator: int, denominator: int) -> float:
    """真实比值；分母为 0 时返回 0.0，不臆造 1.0。"""
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def round_floats(obj: Any, *, digits: int = 12) -> Any:
    """递归四舍五入浮点，消除跨语言序列化造成的哈希抖动。"""
    if isinstance(obj, float):
        return round(obj, digits) if math.isfinite(obj) else None
    if isinstance(obj, Mapping):
        return {str(k): round_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [round_floats(v, digits=digits) for v in obj]
    return obj


def fmt_number(value: float | None, *, digits: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not math.isfinite(value):
        return "—"
    return f"{value:.{digits}g}"


def parse_grade(raw: Any) -> str | None:
    """解析主张/证据强度为单个大写字母；无法解析返回 None。

    只接受字母等级、约定别名与中文等级名；数字与布尔一律拒绝，避免把
    "第 3 级"与"C 级"混为一谈。非法值由调用方登记违规，不做"猜最近一级"。
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return None
    text = normalize_text(raw)
    if not text:
        return None
    upper = text.upper()
    if upper in GRADE_RANK:
        return upper
    return GRADE_ALIASES.get(text.lower())


def grade_rank(level: Any) -> int | None:
    """等级秩：A=5 … E=1；无法解析返回 None（不返回 0 冒充最弱级）。"""
    parsed = parse_grade(level)
    return GRADE_RANK[parsed] if parsed else None


def grade_label(level: Any) -> str:
    parsed = parse_grade(level)
    return GRADE_LABELS.get(parsed, "未分级") if parsed else "未分级"


def grade_short(level: Any) -> str:
    parsed = parse_grade(level)
    return GRADE_SHORT.get(parsed, "未分级") if parsed else "未分级"


def is_weaker_or_equal(candidate: Any, reference: Any) -> bool:
    """candidate 是否不高于 reference（强度不超过上限）。"""
    left = grade_rank(candidate)
    right = grade_rank(reference)
    if left is None or right is None:
        return False
    return left <= right


def grade_distance(lower: Any, higher: Any) -> int:
    """两个等级之间的档位距离；无法解析返回 0（调用方应先校验）。"""
    left = grade_rank(lower)
    right = grade_rank(higher)
    if left is None or right is None:
        return 0
    return abs(left - right)


def parse_decision(raw: Any) -> str | None:
    """解析导师决定为三种受控值之一；无法解析返回 None。"""
    if raw is None or isinstance(raw, (bool, int, float)):
        return None
    text = normalize_text(raw)
    if not text:
        return None
    lowered = text.lower()
    if lowered in DECISION_ALIASES:
        return DECISION_ALIASES[lowered]
    if text in DECISION_ALIASES:
        return DECISION_ALIASES[text]
    return None


def decision_label(value: Any) -> str:
    parsed = parse_decision(value)
    return DECISION_LABELS.get(parsed, "未识别") if parsed else "未识别"


def parse_iso_datetime(raw: Any) -> datetime | None:
    """解析 ISO 8601 时间戳；带 Z 后缀按 UTC 处理，失败返回 None。

    单独实现而不是依赖 dateutil：环境只保证标准库，且必须对"2020-01-01"
    这类只有日期的写法给出确定结论（可解析但没有时区）。
    """
    text = normalize_text(raw)
    if not text or not ISO_HINT_RE.match(text):
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def has_timezone(value: datetime | None) -> bool:
    if value is None:
        return False
    return value.tzinfo is not None and value.utcoffset() is not None


def comparable(left: datetime | None, right: datetime | None) -> bool:
    """两个时间是否可比较：都存在，且时区信息一致（都有或都没有）。"""
    if left is None or right is None:
        return False
    return has_timezone(left) == has_timezone(right)


def describe_grade_scale() -> dict[str, Any]:
    """等级口径的公开描述（渲染与验收共用，避免两处各写一套）。"""
    return {
        "order": list(GRADE_ORDER),
        "rank": {g: GRADE_RANK[g] for g in GRADE_ORDER},
        "labels": {g: GRADE_LABELS[g] for g in GRADE_ORDER},
        "strongest": STRONGEST_GRADE,
        "weakest": WEAKEST_GRADE,
        "ceiling_rule": "主张可支撑上限 = 其全部证据项可支撑强度的最小值",
        "approval_rule": "批准项必须满足 rank(主张强度) <= rank(证据上限)",
    }


def describe_decision_kinds() -> dict[str, Any]:
    return {
        "kinds": list(DECISION_KINDS),
        "labels": {k: DECISION_LABELS[k] for k in DECISION_KINDS},
        "policy": "每条主张在每个确认轮次必须有且仅有一条决定；缺记录即 pending",
    }


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in DEFAULT_CONFIG:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_rationale_chars", "min_claim_text_chars", "approval_round",
                "max_decision_per_claim_per_round"):
        value = _as_optional_int(config.get(key))
        if value is None:
            raise ApprovalInputError(f"{key} 必须是整数")
        if value < 1:
            raise ApprovalInputError(f"{key} 至少为 1")
        config[key] = value
    for key in ("require_rationale", "require_checked_evidence_for_approval",
                "require_timezone",
                "allow_empty_checked_evidence_for_rejection"):
        config[key] = _as_bool(config[key])
    roles = _as_str_list(config.get("allowed_roles"))
    if not roles:
        raise ApprovalInputError("allowed_roles 不能为空")
    config["allowed_roles"] = roles
    config["mentor_role_marker"] = str(config.get("mentor_role_marker") or "")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    overrides = {
        "min_rationale_chars": ctx.config_value(
            "discussion_approval_min_rationale_chars", None),
        "require_checked_evidence_for_approval": ctx.config_value(
            "discussion_approval_require_checked_evidence", None),
        "approval_round": ctx.config_value(
            "discussion_approval_round", None),
    }
    for key, value in overrides.items():
        if value is None:
            continue
        if key in ("min_rationale_chars", "approval_round"):
            parsed = _as_optional_int(value)
            if parsed is None or parsed < 1:
                raise ApprovalInputError(f"{key} 必须是正整数")
            config[key] = parsed
        else:
            config[key] = _as_bool(value)
    return config


# ---------------------------------------------------------------------------
# 5. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Mapping[str, Any]]:
    """取一个必填的对象列表；缺字段/类型不符立即抛输入异常。"""
    raw = payload.get(key)
    if raw is None:
        raise ApprovalInputError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise ApprovalInputError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ApprovalInputError(
                f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise ApprovalInputError(f"{where} 编号非法：{value!r}")


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_token(getattr(item, attr))
        if not key:
            raise ApprovalInputError(
                f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise ApprovalInputError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}")
        seen[key] = index


def parse_evidence(payload: Mapping[str, Any]) -> list[EvidenceItem]:
    """解析证据库：编号必填且唯一；强度书写留到结构检查阶段登记。"""
    rows = _require_list(payload, "evidence", where="080_input")
    items = [EvidenceItem.from_dict(row) for row in rows]
    for index, item in enumerate(items):
        _check_identifier(item.evidence_id, where=f"证据第 {index + 1} 条")
    _check_unique(items, "evidence_id", where="证据库")
    return items


def parse_claims(payload: Mapping[str, Any]) -> list[ClaimItem]:
    """解析待确认主张：编号必填且唯一；正文/等级留到结构检查阶段登记。"""
    rows = _require_list(payload, "claims", where="080_input")
    claims = [ClaimItem.from_dict(row) for row in rows]
    for index, item in enumerate(claims):
        _check_identifier(item.claim_id, where=f"主张第 {index + 1} 条")
    _check_unique(claims, "claim_id", where="主张清单")
    return claims


def parse_decisions(payload: Mapping[str, Any]) -> list[ConfirmationDecision]:
    """解析确认记录：编号必填且唯一；轮次缺省取 1。"""
    rows = _require_list(payload, "decisions", where="080_input")
    decisions: list[ConfirmationDecision] = []
    for row in rows:
        decisions.append(ConfirmationDecision.from_dict(row))
    for index, item in enumerate(decisions):
        _check_identifier(item.decision_id, where=f"决定第 {index + 1} 条")
    _check_unique(decisions, "decision_id", where="确认记录")
    return decisions


def parse_approvers(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """解析已登记的确认人名单（姓名 + 角色）；空名单无法核对身份。"""
    raw = payload.get("approvers")
    if raw is None:
        return []
    rows = _require_list(payload, "approvers", where="080_input")
    approvers: list[dict[str, Any]] = []
    for row in rows:
        name = normalize_text(row.get("name") or row.get("approver") or "")
        role = normalize_text(row.get("role") or "")
        if not name:
            raise ApprovalInputError("approvers 中存在空姓名")
        approvers.append({
            "name": name,
            "role": role,
            "affiliation": normalize_text(row.get("affiliation") or ""),
        })
    seen: dict[str, int] = {}
    for index, item in enumerate(approvers):
        key = normalize_token(item["name"])
        if key in seen:
            raise ApprovalInputError(
                f"确认人名单姓名重复：{item['name']!r}")
        seen[key] = index
    return approvers


def parse_session(payload: Mapping[str, Any]) -> dict[str, Any]:
    """解析确认会话窗口：开审时间、截止时间、会话编号；缺省如实留空。"""
    raw = payload.get("session")
    session: dict[str, Any] = {
        "session_id": "",
        "session_name": "",
        "started_at": "",
        "deadline": "",
        "location": "",
    }
    if isinstance(raw, Mapping):
        for key in ("session_id", "session_name", "started_at", "deadline",
                    "location"):
            session[key] = normalize_text(raw.get(key) or "")
    elif raw is not None:
        raise ApprovalInputError("session 必须是对象")
    return session


def index_by(items: Iterable[Any], attr: str) -> dict[str, Any]:
    """按规范化编号建索引；调用前应已保证编号唯一。"""
    out: dict[str, Any] = {}
    for item in items:
        out[normalize_token(getattr(item, attr))] = item
    return out


# ---------------------------------------------------------------------------
# 6. 库级结构检查（阻断项与提醒项分开登记）
# ---------------------------------------------------------------------------


def check_evidence_library(evidence: Sequence[EvidenceItem]) \
        -> list[Violation]:
    """证据库自身是否可用：非空、强度可解析。"""
    violations: list[Violation] = []
    if not evidence:
        violations.append(Violation(
            code=CODE_NO_EVIDENCE, severity=SEVERITY_BLOCKING,
            subject_id="evidence",
            detail="证据库为空：没有证据上限就无法核对主张强度是否匹配"))
        return violations
    for item in evidence:
        if not item.grade_is_valid():
            violations.append(Violation(
                code=CODE_EVIDENCE_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=item.evidence_id,
                detail=(f"证据 {item.evidence_id} 的可支撑强度 "
                        f"{item.max_supported_grade!r} 无法解析为 "
                        f"{'/'.join(GRADE_ORDER)} 之一")))
    return violations


def check_claim_library(claims: Sequence[ClaimItem],
                        evidence_index: Mapping[str, EvidenceItem],
                        config: Mapping[str, Any]) -> list[Violation]:
    """主张库自身是否可用：非空、强度可解析、正文够长、证据编号可解析。"""
    violations: list[Violation] = []
    if not claims:
        violations.append(Violation(
            code=CODE_NO_CLAIMS, severity=SEVERITY_BLOCKING,
            subject_id="claims",
            detail="待确认主张清单为空，确认环节无对象"))
        return violations
    minimum = int(config.get("min_claim_text_chars", 4))
    for claim in claims:
        subject = claim.claim_id
        if not claim.grade_is_valid():
            violations.append(Violation(
                code=CODE_CLAIM_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"主张 {subject} 的当前强度 {claim.claim_grade!r} "
                        f"无法解析为 {'/'.join(GRADE_ORDER)} 之一")))
        if text_length(claim.text) < minimum:
            violations.append(Violation(
                code=CODE_CLAIM_TEXT_EMPTY, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"主张 {subject} 的正文仅 {text_length(claim.text)} 字，"
                        f"低于下限 {minimum} 字，无法逐条核对")))
        for evidence_id in claim.evidence_ids:
            if normalize_token(evidence_id) not in evidence_index:
                violations.append(Violation(
                    code=CODE_EVIDENCE_REF_UNKNOWN,
                    severity=SEVERITY_BLOCKING, subject_id=subject,
                    detail=(f"主张 {subject} 引用的证据 {evidence_id} "
                            "不在证据库中，无法确定强度上限")))
    return violations


def check_decision_library(decisions: Sequence[ConfirmationDecision],
                           claim_index: Mapping[str, ClaimItem],
                           approvers: Sequence[Mapping[str, Any]],
                           config: Mapping[str, Any]) -> list[Violation]:
    """确认记录自身是否可用：非空、指向已知主张、轮次合法、确认人已登记。"""
    violations: list[Violation] = []
    if not decisions:
        violations.append(Violation(
            code=CODE_NO_DECISIONS, severity=SEVERITY_BLOCKING,
            subject_id="decisions",
            detail="确认记录为空：没有任何导师决定，全部主张只能是待确认状态"))
        return violations
    if not approvers:
        violations.append(Violation(
            code=CODE_NO_APPROVERS, severity=SEVERITY_BLOCKING,
            subject_id="approvers",
            detail="未登记任何确认人，无法核对决定是否来自有资格的导师"))
        return violations
    names = {normalize_token(item.get("name", "")) for item in approvers}
    for item in decisions:
        if normalize_token(item.claim_id) not in claim_index:
            violations.append(Violation(
                code=CODE_DECISION_CLAIM_UNKNOWN, severity=SEVERITY_BLOCKING,
                subject_id=item.decision_id,
                detail=(f"决定 {item.decision_id} 指向的主张 "
                        f"{item.claim_id!r} 不在待确认清单中")))
        if int(item.round_no) < 1:
            violations.append(Violation(
                code=CODE_ROUND_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=item.decision_id,
                detail=(f"决定 {item.decision_id} 的轮次 "
                        f"{item.round_no} 非法（必须 >= 1）")))
        if normalize_token(item.confirmer) not in names and item.confirmer:
            violations.append(Violation(
                code=CODE_CONFIRMER_UNKNOWN, severity=SEVERITY_BLOCKING,
                subject_id=item.decision_id,
                detail=(f"决定 {item.decision_id} 的确认人 "
                        f"{item.confirmer!r} 不在已登记名单中")))
    marker = str(config.get("mentor_role_marker") or "")
    if marker and approvers:
        roles = {normalize_text(item.get("role", "")) for item in approvers}
        if not any(marker in role for role in roles):
            violations.append(Violation(
                code=CODE_CONFIRMER_ROLE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id="approvers",
                detail=(f"确认人名单中没有任何角色含 {marker!r}："
                        "本步要求由导师本人确认，助研或同侪代签不具效力")))
    return violations


def sort_violations(violations: Sequence[Violation]) -> list[Violation]:
    return sorted(violations,
                  key=lambda v: (VIOLATION_ORDER.get(v.severity, 9),
                                 v.code, v.subject_id, v.detail))


def summarize_violation_codes(violations: Sequence[Violation]) \
        -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in violations:
        counts[item.code] = counts.get(item.code, 0) + 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------------------
# 7. 主张-证据匹配内核：上限计算、单条判定、门禁、总账
# ---------------------------------------------------------------------------


def evidence_ceiling(claim: ClaimItem,
                     evidence_index: Mapping[str, EvidenceItem]) \
        -> tuple[str, list[str], list[str]]:
    """计算一条主张的证据上限，返回（上限等级, 缺失证据编号, 非法证据编号）。

    上限 = 全部证据项可支撑强度的最小值。只要有一条证据缺失或强度非法，
    上限就不成立（返回空串），因为"缺一项证据"不能当作"这项证据支持强断言"。
    这种保守取向正是人工闸门要的效果：证据不全就不允许批准。
    """
    missing: list[str] = []
    invalid: list[str] = []
    ranks: list[int] = []
    for evidence_id in claim.evidence_ids:
        item = evidence_index.get(normalize_token(evidence_id))
        if item is None:
            missing.append(evidence_id)
            continue
        parsed = item.canonical_grade()
        if not parsed:
            invalid.append(evidence_id)
            continue
        ranks.append(GRADE_RANK[parsed])
    if missing or invalid or not ranks:
        return "", missing, invalid
    weakest_rank = min(ranks)
    for grade in GRADE_ORDER:
        if GRADE_RANK[grade] == weakest_rank:
            return grade, missing, invalid
    return "", missing, invalid


def check_window(confirmed_at: str, session: Mapping[str, Any],
                 config: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """核对确认时间是否落在会话窗口内，返回（阻断代码, 提醒代码）。"""
    blocking: list[str] = []
    warning: list[str] = []
    stamp = parse_iso_datetime(confirmed_at)
    if stamp is None:
        return [CODE_TIMESTAMP_INVALID], warning
    if bool(config.get("require_timezone")) and not has_timezone(stamp):
        warning.append(CODE_TIMESTAMP_NO_TZ)
    started = parse_iso_datetime(session.get("started_at"))
    if comparable(stamp, started) and stamp < started:  # type: ignore[operator]
        blocking.append(CODE_TIMESTAMP_BEFORE_SESSION)
    deadline = parse_iso_datetime(session.get("deadline"))
    if comparable(stamp, deadline) and stamp > deadline:  # type: ignore[operator]
        blocking.append(CODE_TIMESTAMP_AFTER_DEADLINE)
    return blocking, warning


def evaluate_decision(claim: ClaimItem, decision: ConfirmationDecision,
                      ceiling: str, approvers: Mapping[str, Mapping[str, Any]],
                      config: Mapping[str, Any],
                      session: Mapping[str, Any]) -> ClaimVerdict:
    """判定一条决定是否成立，并给出该主张的状态与放行结论。

    判定顺序是先"材料合规"后"强度匹配"：材料不合规（决定词非法、确认人
    不在名单、时间戳非法、理由缺失、核对证据不属于该主张）一律 invalid，
    即使它写着 approved 也不放行。
    """
    verdict = ClaimVerdict(
        claim_id=claim.claim_id,
        claim_grade=claim.canonical_grade() or claim.claim_grade,
        evidence_ceiling=ceiling,
        evidence_count=len(claim.evidence_ids),
        decision_id=decision.decision_id,
        decision=decision.canonical_decision() or decision.decision,
        confirmer=decision.confirmer,
        confirmed_at=decision.confirmed_at,
        rationale=decision.rationale,
        checked_evidence_ids=list(decision.checked_evidence_ids),
        requested_change=decision.requested_change,
    )
    issues: list[str] = []
    blocking = False

    token = decision.canonical_decision()
    if not token:
        # 决定词不在三种受控值内：直接判材料不合规，不做"默认通过"兜底。
        issues.append(CODE_DECISION_TOKEN_INVALID)
        blocking = True

    approver = approvers.get(normalize_token(decision.confirmer))
    if approver is None:
        issues.append(CODE_CONFIRMER_UNKNOWN)
        blocking = True
    else:
        role = normalize_text(approver.get("role", ""))
        allowed = [normalize_text(x) for x in config.get("allowed_roles", [])]
        if role and allowed and not any(role == x for x in allowed):
            issues.append(CODE_CONFIRMER_ROLE_INVALID)
            blocking = True

    window_blocking, window_warning = check_window(
        decision.confirmed_at, session, config)
    issues.extend(window_blocking)
    issues.extend(window_warning)
    if window_blocking:
        blocking = True

    minimum = int(config.get("min_rationale_chars", 8))
    if bool(config.get("require_rationale", True)) \
            and text_length(decision.rationale) == 0:
        issues.append(CODE_RATIONALE_MISSING)
        blocking = True
    elif text_length(decision.rationale) < minimum:
        issues.append(CODE_RATIONALE_TOO_SHORT)
        blocking = True

    claim_evidence = {normalize_token(x) for x in claim.evidence_ids}
    for evidence_id in decision.checked_evidence_ids:
        if normalize_token(evidence_id) not in claim_evidence:
            issues.append(CODE_EVIDENCE_CHECK_UNKNOWN)
            blocking = True

    if token == DECISION_APPROVED:
        if bool(config.get("require_checked_evidence_for_approval", True)) \
                and not decision.checked_evidence_ids:
            issues.append(CODE_EVIDENCE_NOT_CHECKED)
            blocking = True
        if not claim.evidence_ids:
            issues.append(CODE_EVIDENCE_MISSING)
            blocking = True
        if not ceiling:
            issues.append(CODE_EVIDENCE_CEILING_UNDEFINED)
            blocking = True

    if token == DECISION_NEEDS_REVISION \
            and text_length(decision.requested_change) == 0:
        issues.append(CODE_MISSING_REQUESTED_CHANGE)
        blocking = True

    above_evidence = False
    if token == DECISION_APPROVED and ceiling and claim.grade_is_valid():
        margin = int(GRADE_RANK[ceiling]) - int(GRADE_RANK[
            claim.canonical_grade()])
        verdict.strength_margin = margin
        if margin < 0:
            # 批准但强度超证据：单独一种状态，不算"材料不合规"。
            # 这样门禁能区分"需要降级或撤回"和"需要重录决定"。
            above_evidence = True
            issues.append(CODE_APPROVED_ABOVE_EVIDENCE)

    if blocking:
        verdict.status = STATUS_INVALID
        verdict.included = False
        verdict.exclusion_code = (sorted(issues)[0] if issues
                                  else CODE_DECISION_TOKEN_INVALID)
    elif token == DECISION_APPROVED and above_evidence:
        verdict.status = STATUS_ABOVE_EVIDENCE
        verdict.included = False
        verdict.exclusion_code = CODE_APPROVED_ABOVE_EVIDENCE
    elif token == DECISION_APPROVED:
        verdict.status = STATUS_MATCHED
        verdict.included = True
        verdict.exclusion_code = ""
    elif token == DECISION_REJECTED:
        verdict.status = STATUS_REJECTED
        verdict.included = False
        verdict.exclusion_code = "mentor_rejected"
    else:
        verdict.status = STATUS_NEEDS_REVISION
        verdict.included = False
        verdict.exclusion_code = "revision_requested"
    verdict.issue_codes = sorted(set(issues))
    return verdict


def build_verdicts(claims: Sequence[ClaimItem],
                   decisions: Sequence[ConfirmationDecision],
                   evidence_index: Mapping[str, EvidenceItem],
                   approvers: Sequence[Mapping[str, Any]],
                   config: Mapping[str, Any],
                   session: Mapping[str, Any],
                   violations: list[Violation]) -> list[ClaimVerdict]:
    """为每条主张生成唯一状态；同一轮多条决定判为冲突，零条判为待确认。"""
    round_no = int(config.get("approval_round", 1))
    approver_index = {normalize_token(item.get("name", "")): item
                      for item in approvers}
    grouped: dict[str, list[ConfirmationDecision]] = {}
    for item in decisions:
        grouped.setdefault(normalize_token(item.claim_id), []).append(item)

    verdicts: list[ClaimVerdict] = []
    for claim in claims:
        key = normalize_token(claim.claim_id)
        ceiling, missing, invalid_evidence = evidence_ceiling(
            claim, evidence_index)
        current = [item for item in grouped.get(key, [])
                   if int(item.round_no) == round_no]
        for evidence_id in missing:
            violations.append(Violation(
                code=CODE_EVIDENCE_REF_UNKNOWN, severity=SEVERITY_BLOCKING,
                subject_id=claim.claim_id,
                detail=(f"主张 {claim.claim_id} 引用的证据 {evidence_id} "
                        "在证据库中不存在，强度上限无法成立")))
        for evidence_id in invalid_evidence:
            violations.append(Violation(
                code=CODE_EVIDENCE_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=claim.claim_id,
                detail=(f"主张 {claim.claim_id} 引用的证据 {evidence_id} "
                        "强度书写非法，强度上限无法成立")))

        if len(current) > int(config.get("max_decision_per_claim_per_round", 1)):
            ids = sorted(item.decision_id for item in current)
            detail = (f"主张 {claim.claim_id} 在第 {round_no} 轮出现 "
                      f"{len(current)} 条决定（{', '.join(ids)}）："
                      "同一轮必须只有一条决定，否则无法判断以哪条为准")
            violations.append(Violation(
                code=CODE_DECISION_DUPLICATE, severity=SEVERITY_BLOCKING,
                subject_id=claim.claim_id, detail=detail))
            verdicts.append(ClaimVerdict(
                claim_id=claim.claim_id,
                claim_grade=claim.canonical_grade() or claim.claim_grade,
                evidence_ceiling=ceiling,
                evidence_count=len(claim.evidence_ids),
                evidence_missing=missing,
                status=STATUS_CONFLICT,
                decision_id="",
                decision="",
                included=False,
                exclusion_code=CODE_DECISION_DUPLICATE,
                issue_codes=[CODE_DECISION_DUPLICATE],
            ))
            continue

        if not current:
            detail = (f"主张 {claim.claim_id} 在第 {round_no} 轮没有确认记录："
                      "如实标记待确认，不自动放行")
            violations.append(Violation(
                code=CODE_CLAIM_PENDING, severity=SEVERITY_WARNING,
                subject_id=claim.claim_id, detail=detail))
            verdicts.append(ClaimVerdict(
                claim_id=claim.claim_id,
                claim_grade=claim.canonical_grade() or claim.claim_grade,
                evidence_ceiling=ceiling,
                evidence_count=len(claim.evidence_ids),
                evidence_missing=missing,
                status=STATUS_PENDING,
                included=False,
                exclusion_code="not_confirmed",
                issue_codes=[CODE_CLAIM_PENDING],
            ))
            continue

        item = current[0]
        verdict = evaluate_decision(claim, item, ceiling, approver_index,
                                    config, session)
        verdict.evidence_missing = missing
        verdicts.append(verdict)
        for code in verdict.issue_codes:
            severity = (SEVERITY_WARNING if code == CODE_TIMESTAMP_NO_TZ
                        else SEVERITY_BLOCKING)
            violations.append(Violation(
                code=code, severity=severity,
                subject_id=f"{claim.claim_id}/{item.decision_id}",
                detail=(f"主张 {claim.claim_id} 的决定 {item.decision_id} 存在 "
                        f"{code}：状态判定为 "
                        f"{STATUS_LABELS.get(verdict.status, '')}")))
    return verdicts


def compute_gate(verdicts: Sequence[ClaimVerdict],
                 config: Mapping[str, Any]) -> GateDecision:
    """由状态表推导门禁结论：冲突/不合规 > 强度超证据 > 待确认 > 需返修。"""
    counts = {status: 0 for status in VERDICT_STATUSES}
    for item in verdicts:
        counts[item.status] = counts.get(item.status, 0) + 1
    released = [item.claim_id for item in verdicts if item.is_released()]
    excluded = [item.claim_id for item in verdicts if not item.included]
    reasons: list[str] = []
    if counts.get(STATUS_CONFLICT, 0) or counts.get(STATUS_INVALID, 0):
        state = GATE_INVALID
        if counts.get(STATUS_CONFLICT, 0):
            reasons.append(
                f"{counts[STATUS_CONFLICT]} 条主张在同一轮出现多条决定")
        if counts.get(STATUS_INVALID, 0):
            reasons.append(
                f"{counts[STATUS_INVALID]} 条决定的材料不合规")
    elif counts.get(STATUS_ABOVE_EVIDENCE, 0):
        state = GATE_MISMATCH
        reasons.append(
            f"{counts[STATUS_ABOVE_EVIDENCE]} 条主张被批准但其强度高于证据上限")
    elif counts.get(STATUS_PENDING, 0):
        state = GATE_PENDING
        reasons.append(
            f"{counts[STATUS_PENDING]} 条主张尚无导师确认记录")
    elif counts.get(STATUS_NEEDS_REVISION, 0):
        state = GATE_REVISION
        reasons.append(
            f"{counts[STATUS_NEEDS_REVISION]} 条主张被要求返修")
    elif not released:
        state = GATE_EMPTY
        reasons.append("全部主张均未获放行，当前没有可进投稿稿的内容")
    else:
        state = GATE_READY
        reasons.append(
            f"{len(released)} 条主张已获导师确认且强度不超过证据上限")
    if int(config.get("approval_round", 1)) < 1:
        reasons.append("确认轮次非法")
    return GateDecision(
        state=state,
        manuscript_claim_ids=released,
        excluded_claim_ids=excluded,
        blocking_reasons=reasons,
        status_counts=counts,
    )


def build_pending_actions(verdicts: Sequence[ClaimVerdict],
                          session: Mapping[str, Any]) -> list[PendingAction]:
    """按状态生成待办行动项：只覆盖未放行项，动作与责任人都由状态决定。"""
    due = str(session.get("deadline") or "")
    actions: list[PendingAction] = []
    for verdict in verdicts:
        if verdict.included:
            continue
        if verdict.status == STATUS_PENDING:
            action, owner = ACTION_PENDING, "导师"
        elif verdict.status == STATUS_NEEDS_REVISION:
            action, owner = ACTION_REVISION, "作者"
        elif verdict.status == STATUS_CONFLICT:
            action, owner = ACTION_CONFLICT, "导师"
        elif verdict.status == STATUS_ABOVE_EVIDENCE:
            action, owner = ACTION_ABOVE, "作者"
        elif verdict.status == STATUS_REJECTED:
            action, owner = ACTION_WITHDRAW, "作者"
        elif verdict.status == STATUS_INVALID:
            action, owner = ACTION_INVALID, "导师"
        else:
            action, owner = ACTION_INVALID, "作者"
        detail = (f"状态 {verdict.status}"
                  f"（{STATUS_LABELS.get(verdict.status, '')}）；"
                  f"当前强度 {verdict.claim_grade or '未登记'}、"
                  f"证据上限 {verdict.evidence_ceiling or '未成立'}、"
                  f"原因代码 {verdict.exclusion_code or '无'}")
        if verdict.requested_change:
            detail = detail + f"；返修要求：{display_text(verdict.requested_change)}"
        actions.append(PendingAction(
            action_id=f"PA-{len(actions) + 1:03d}",
            claim_id=verdict.claim_id,
            action=action,
            owner=owner,
            reason_code=verdict.exclusion_code,
            detail=detail,
            due=due,
        ))
    return actions


def compute_summary(claims: Sequence[ClaimItem],
                    evidence: Sequence[EvidenceItem],
                    decisions: Sequence[ConfirmationDecision],
                    approvers: Sequence[Mapping[str, Any]],
                    verdicts: Sequence[ClaimVerdict],
                    gate: GateDecision,
                    ledger: Sequence[LedgerEntry],
                    actions: Sequence[PendingAction],
                    violations: Sequence[Violation],
                    config: Mapping[str, Any]) -> ApprovalSummary:
    """总账：状态构成、覆盖率、放行率、平均余量、台账长度与缺陷计数。"""
    counts = {status: 0 for status in VERDICT_STATUSES}
    for item in verdicts:
        counts[item.status] = counts.get(item.status, 0) + 1
    round_no = int(config.get("approval_round", 1))
    current = sum(1 for item in decisions if int(item.round_no) == round_no)
    superseded = len(decisions) - current
    approved = counts.get(STATUS_MATCHED, 0) + counts.get(
        STATUS_ABOVE_EVIDENCE, 0)
    decided = sum(counts.get(status, 0) for status in (
        STATUS_MATCHED, STATUS_ABOVE_EVIDENCE, STATUS_REJECTED,
        STATUS_NEEDS_REVISION, STATUS_INVALID, STATUS_CONFLICT))
    included = sum(1 for item in verdicts if item.included)
    margins = [float(item.strength_margin) for item in verdicts
               if item.status == STATUS_MATCHED]
    blocking_count = sum(1 for item in violations
                         if item.severity == SEVERITY_BLOCKING)
    warning_count = sum(1 for item in violations
                        if item.severity == SEVERITY_WARNING)
    return ApprovalSummary(
        claim_total=len(claims),
        evidence_total=len(evidence),
        decision_total=len(decisions),
        approver_total=len(approvers),
        current_round=round_no,
        current_decisions=current,
        superseded_decisions=superseded,
        matched_total=counts.get(STATUS_MATCHED, 0),
        above_evidence_total=counts.get(STATUS_ABOVE_EVIDENCE, 0),
        rejected_total=counts.get(STATUS_REJECTED, 0),
        needs_revision_total=counts.get(STATUS_NEEDS_REVISION, 0),
        pending_total=counts.get(STATUS_PENDING, 0),
        conflict_total=counts.get(STATUS_CONFLICT, 0),
        invalid_total=counts.get(STATUS_INVALID, 0),
        decided_total=decided,
        includable_total=included,
        excluded_total=len(verdicts) - included,
        coverage_ratio=round(safe_ratio(decided, len(claims)), 12),
        match_ratio=round(safe_ratio(counts.get(STATUS_MATCHED, 0), approved),
                          12),
        release_ratio=round(safe_ratio(included, len(claims)), 12),
        mean_margin=round((sum(margins) / float(len(margins)))
                          if margins else 0.0, 12),
        ledger_length=len(ledger),
        ledger_head=(ledger[-1].entry_hash if ledger else ""),
        blocking_count=blocking_count,
        warning_count=warning_count,
        action_total=len(actions),
        gate_state=gate.state,
        status_counts=counts,
        accounted=(sum(counts.values()) == len(claims)
                   and decided + counts.get(STATUS_PENDING, 0) == len(claims)),
    )


# ---------------------------------------------------------------------------
# 8. 确认台账：追加式哈希链、逐条复算与重放
# ---------------------------------------------------------------------------


def ledger_genesis(config: Mapping[str, Any],
                   claims: Sequence[ClaimItem],
                   evidence: Sequence[EvidenceItem],
                   approvers: Sequence[Mapping[str, Any]]) -> str:
    """链的起点：由输入内容与配置共同决定，换输入必换链头。"""
    return sha256_obj(round_floats({
        "step": STEP_NUM,
        "config": dict(config),
        "claims": [item.to_dict() for item in claims],
        "evidence": [item.to_dict() for item in evidence],
        "approvers": [dict(item) for item in approvers],
    }))


def ledger_payload(entry: Mapping[str, Any]) -> dict[str, Any]:
    """参与哈希的字段：固定集合，避免渲染标签变化造成链校验误报。"""
    payload: dict[str, Any] = {}
    for key in LEDGER_FIELDS:
        if key == "entry_hash":
            continue
        payload[key] = entry.get(key, "")
    return payload


def build_ledger(decisions: Sequence[ConfirmationDecision],
                 claims: Mapping[str, ClaimItem],
                 evidence_index: Mapping[str, EvidenceItem],
                 genesis: str) -> list[LedgerEntry]:
    """按（轮次, 决定编号）排序后逐条追加，形成可复算的哈希链。

    台账记录**全部轮次**的决定（含已被新轮次取代的旧决定），因为确认历史
    本身是审计对象：只有保留旧记录，才能说明"本轮改判"确实发生过。
    """
    ordered = sorted(decisions, key=lambda item: (
        int(item.round_no), normalize_token(item.decision_id)))
    prev = genesis
    entries: list[LedgerEntry] = []
    for index, item in enumerate(ordered, 1):
        claim = claims.get(normalize_token(item.claim_id))
        ceiling = ""
        if claim is not None:
            ceiling, _missing, _invalid = evidence_ceiling(claim,
                                                          evidence_index)
        entry = LedgerEntry(
            seq=index,
            decision_id=item.decision_id,
            claim_id=item.claim_id,
            round_no=int(item.round_no),
            decision=item.canonical_decision() or item.decision,
            confirmer=item.confirmer,
            confirmed_at=item.confirmed_at,
            claim_grade=(claim.canonical_grade() if claim else ""),
            evidence_ceiling=ceiling,
            rationale_sha256=sha256_text(normalize_text(item.rationale)),
            prev_hash=prev,
        )
        entry.entry_hash = sha256_obj(ledger_payload(entry.to_dict()))
        prev = entry.entry_hash
        entries.append(entry)
    return entries


def verify_ledger(rows: Sequence[Mapping[str, Any]], genesis: str) \
        -> dict[str, Any]:
    """从产物行重算整条哈希链，逐条核对前驱哈希与记录哈希。"""
    ordered = sorted(rows, key=lambda item: int(
        _as_optional_int(item.get("seq")) or 0))
    mismatches: list[str] = []
    prev = genesis
    for index, row in enumerate(ordered, 1):
        if str(row.get("prev_hash", "")) != prev:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）前驱哈希不连续")
        expected = sha256_obj(ledger_payload(row))
        if str(row.get("entry_hash", "")) != expected:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）记录哈希不可复算")
        prev = str(row.get("entry_hash", ""))
    seqs = [int(_as_optional_int(row.get("seq")) or 0) for row in ordered]
    return {
        "ok": bool(rows) and not mismatches
        and seqs == list(range(1, len(ordered) + 1)),
        "length": len(ordered),
        "genesis": genesis,
        "head": prev,
        "mismatches": mismatches,
    }


def replay_ledger(decisions: Sequence[ConfirmationDecision],
                  config: Mapping[str, Any]) -> dict[str, Any]:
    """从确认记录独立重放当前轮次：重建每条主张的当前决定编号。

    重放只看（主张, 轮次, 决定编号）三元组，不读状态表；因此它是一次
    真正的独立核对：若状态表里出现了重放不出来的决定，说明台账与状态表脱节。
    """
    round_no = int(config.get("approval_round", 1))
    latest: dict[str, list[str]] = {}
    for item in decisions:
        if int(item.round_no) != round_no:
            continue
        latest.setdefault(normalize_token(item.claim_id), []).append(
            item.decision_id)
    return {
        "round": round_no,
        "decisions": {key: sorted(value) for key, value in latest.items()},
        "conflict_claims": sorted(key for key, value in latest.items()
                                  if len(value) > 1),
        "replayed_decision_total": sum(len(value) for value in latest.values()),
    }


def check_replay(verdicts: Sequence[ClaimVerdict],
                 decisions: Sequence[ConfirmationDecision],
                 config: Mapping[str, Any]) -> dict[str, Any]:
    """核对状态表的决定编号与重放结果逐条一致。"""
    replay = replay_ledger(decisions, config)
    mismatches: list[str] = []
    for verdict in verdicts:
        key = normalize_token(verdict.claim_id)
        expected = replay["decisions"].get(key, [])
        if verdict.status == STATUS_CONFLICT:
            if len(expected) <= 1:
                mismatches.append(
                    f"{verdict.claim_id}: 状态表标记冲突但重放只有 "
                    f"{len(expected)} 条决定")
            continue
        if verdict.status == STATUS_PENDING:
            if expected:
                mismatches.append(
                    f"{verdict.claim_id}: 状态表标记待确认但重放有 "
                    f"{len(expected)} 条决定")
            continue
        if verdict.decision_id not in expected:
            mismatches.append(
                f"{verdict.claim_id}: 状态表的决定 {verdict.decision_id!r} "
                f"不在重放结果 {expected} 中")
    return {
        "ok": not mismatches,
        "round": replay["round"],
        "replayed_claims": len(replay["decisions"]),
        "conflict_claims": replay["conflict_claims"],
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# 9. 纯函数主流程：解析 -> 结构检查 -> 判定 -> 门禁 -> 总账 -> 复核
# ---------------------------------------------------------------------------


def _payload_claim(payload: Mapping[str, Any],
                   claim_id: str) -> dict[str, Any]:
    """在输入副本里按编号定位一条主张（探针用；找不到直接抛 KeyError）。"""
    for row in payload.get("claims", []):
        if isinstance(row, dict) and str(row.get("claim_id", "")) == claim_id:
            return row
    raise KeyError(f"输入中没有主张 {claim_id!r}")


def _payload_decision(payload: Mapping[str, Any],
                      decision_id: str) -> dict[str, Any]:
    for row in payload.get("decisions", []):
        if isinstance(row, dict) \
                and str(row.get("decision_id", "")) == decision_id:
            return row
    raise KeyError(f"输入中没有决定 {decision_id!r}")


def plan_approval(payload: Mapping[str, Any], *,
                  config: Mapping[str, Any] | None = None,
                  run_ts: str = "",
                  raise_on_blocking: bool = False,
                  with_recompute: bool = True) -> ApprovalBundle:
    """纯函数：把"逐条确认"算成可审计的状态表与放行清单。

    同一输入 + 同一批次时间戳两次调用必然得到完全一致的结果（无文件 IO、
    无随机、无网络）。批次时间戳必须由调用方显式给出，避免"两次运行时间不同
    导致哈希不同"被误判为记录被改写。
    """
    if not isinstance(payload, Mapping):
        raise ApprovalInputError("080_input 顶层必须是对象")
    cfg = (dict(config) if config is not None
           else build_config(payload.get("thresholds", {})))
    ts = str(run_ts or payload.get("generated_at") or "").strip()
    if not ts:
        raise ValueError("plan_approval 需要显式的批次时间戳 run_ts")

    claims = parse_claims(payload)
    evidence = parse_evidence(payload)
    decisions = parse_decisions(payload)
    approvers = parse_approvers(payload)
    session = parse_session(payload)

    claim_index = index_by(claims, "claim_id")
    evidence_index = index_by(evidence, "evidence_id")

    violations: list[Violation] = []
    violations.extend(check_evidence_library(evidence))
    violations.extend(check_claim_library(claims, evidence_index, cfg))
    violations.extend(check_decision_library(decisions, claim_index,
                                             approvers, cfg))

    verdicts = build_verdicts(claims, decisions, evidence_index, approvers,
                              cfg, session, violations)
    gate = compute_gate(verdicts, cfg)
    genesis = ledger_genesis(cfg, claims, evidence, approvers)
    ledger = build_ledger(decisions, claim_index, evidence_index, genesis)
    ledger_check = verify_ledger([item.to_dict() for item in ledger], genesis)
    replay_check = check_replay(verdicts, decisions, cfg)
    actions = build_pending_actions(verdicts, session)
    violations = sort_violations(violations)
    summary = compute_summary(claims, evidence, decisions, approvers, verdicts,
                              gate, ledger, actions, violations, cfg)

    blocking = [item for item in violations
                if item.severity == SEVERITY_BLOCKING]
    if blocking and raise_on_blocking:
        codes = sorted({item.code for item in blocking})
        raise ApprovalStructureError(
            "确认批次存在阻断级缺陷：" + ", ".join(codes)
            + f"（共 {len(blocking)} 条）", blocking)

    bundle = ApprovalBundle(
        config=cfg,
        run_ts=ts,
        approval_round=int(cfg.get("approval_round", 1)),
        session=session,
        approvers=[dict(item) for item in approvers],
        claims=[item.clone() for item in claims],
        evidence=[EvidenceItem.from_dict(item.to_dict()) for item in evidence],
        decisions=[item.clone() for item in decisions],
        verdicts=verdicts,
        gate=gate,
        summary=summary,
        ledger=ledger,
        violations=violations,
        actions=actions,
        ledger_check=ledger_check,
        replay_check=replay_check,
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )
    bundle.recompute_check = (
        recompute_bundle(payload, cfg, bundle, ts)
        if with_recompute else
        {"ok": True, "skipped": True,
         "checked_claims": len(verdicts),
         "checked_decisions": len(decisions),
         "mismatches": []})
    return bundle


def recompute_bundle(payload: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: ApprovalBundle,
                     run_ts: str) -> dict[str, Any]:
    """独立第二遍：同输入同时间戳重跑，逐项比对状态表、门禁、总账与链头。"""
    fresh = plan_approval(payload, config=config, run_ts=run_ts,
                          raise_on_blocking=False, with_recompute=False)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh.verdicts] \
            != [item.to_dict() for item in reference.verdicts]:
        mismatches.append("逐条状态表与重算不一致")
    if fresh.gate.to_dict() != reference.gate.to_dict():
        mismatches.append("门禁结论与重算不一致")
    if round_floats(fresh.summary.to_dict()) \
            != round_floats(reference.summary.to_dict()):
        mismatches.append("总账与重算不一致")
    if [item.to_dict() for item in fresh.ledger] \
            != [item.to_dict() for item in reference.ledger]:
        mismatches.append("确认台账与重算不一致")
    if fresh.ledger_check.get("head") != reference.ledger_check.get("head"):
        mismatches.append("台账链头与重算不一致")
    if fresh.ledger_check.get("genesis") \
            != reference.ledger_check.get("genesis"):
        mismatches.append("台账链起点与重算不一致")
    if [item.to_dict() for item in fresh.actions] \
            != [item.to_dict() for item in reference.actions]:
        mismatches.append("待办行动项与重算不一致")
    if [item.to_dict() for item in fresh.violations] \
            != [item.to_dict() for item in reference.violations]:
        mismatches.append("违规清单与重算不一致")
    if round_floats(fresh.replay_check) != round_floats(reference.replay_check):
        mismatches.append("重放核对结果与重算不一致")
    return {
        "ok": not mismatches,
        "checked_claims": len(fresh.verdicts),
        "checked_decisions": len(fresh.decisions),
        "checked_ledger_entries": len(fresh.ledger),
        "mismatches": mismatches,
        "recomputed_head": fresh.ledger_head(),
    }


# ---------------------------------------------------------------------------
# 10. 破坏性探针：证明拦截器会触发，而不是恒返回放行
# ---------------------------------------------------------------------------


def _probe_decision_row(payload: Mapping[str, Any], index: int) \
        -> dict[str, Any]:
    """按位置取一条决定（探针对目标编号不做假设，适配任意输入材料）。"""
    rows = [row for row in payload.get("decisions", [])
            if isinstance(row, dict)]
    if not rows:
        raise KeyError("输入中没有可用于探针的确认记录")
    return rows[index % len(rows)]


def _probe_weak_ceiling_claim(payload: Mapping[str, Any]) -> str:
    """找一条证据上限弱于最强级的主张，用于构造"批准超证据"探针。"""
    grades: dict[str, str] = {}
    for row in payload.get("evidence", []):
        if not isinstance(row, dict):
            continue
        parsed = parse_grade(row.get("max_supported_grade"))
        if parsed:
            grades[normalize_token(row.get("evidence_id", ""))] = parsed
    rows = [row for row in payload.get("claims", [])
            if isinstance(row, dict)]
    fallback = str(rows[0].get("claim_id", "")) if rows else ""
    for row in rows:
        ranks = [GRADE_RANK[grades[key]]
                 for key in (normalize_token(x) for x in
                             _as_str_list(row.get("evidence_ids")))
                 if key in grades]
        if ranks and min(ranks) < MAX_GRADE_RANK:
            return str(row.get("claim_id", ""))
    return fallback


def run_detector_probes(payload: Mapping[str, Any],
                        config: Mapping[str, Any],
                        run_ts: str) -> dict[str, Any]:
    """对输入副本做九处故意破坏，逐项核对期望的违规代码是否出现。

    探针目标是按位置从输入里取的，不写死任何编号：同一套探针既能跑合成
    自检材料，也能跑研究者真实录入的材料。
    """
    probes: list[dict[str, Any]] = []

    def add(name: str, expected_code: str,
            mutate: Callable[[dict[str, Any]], None],
            override: Mapping[str, Any] | None = None) -> None:
        candidate = copy.deepcopy(dict(payload))
        probe_config = dict(config)
        if override:
            probe_config.update(dict(override))
        try:
            mutate(candidate)
        except (KeyError, IndexError, TypeError) as exc:
            probes.append({
                "probe": name,
                "expected_code": expected_code,
                "fired": False,
                "codes": [],
                "error": f"{type(exc).__name__}: {exc}",
            })
            return
        try:
            probe_bundle = plan_approval(
                candidate, config=probe_config, run_ts=run_ts,
                raise_on_blocking=False, with_recompute=False)
        except (ApprovalInputError, ValueError) as exc:
            probes.append({
                "probe": name,
                "expected_code": expected_code,
                "fired": False,
                "codes": [],
                "error": f"{type(exc).__name__}: {exc}",
            })
            return
        blocking_codes = sorted({item.code for item in probe_bundle.blocking()})
        warning_codes = sorted({item.code for item in probe_bundle.warnings()})
        verdict_codes = sorted({
            code for item in probe_bundle.verdicts for code in item.issue_codes})
        observed = sorted(set(blocking_codes) | set(warning_codes)
                          | set(verdict_codes))
        probes.append({
            "probe": name,
            "expected_code": expected_code,
            "fired": expected_code in observed,
            "codes": observed,
            "blocking_codes": blocking_codes,
            "warning_codes": warning_codes,
            "verdict_codes": verdict_codes,
            "blocking_count": len(probe_bundle.blocking()),
            "released_count": probe_bundle.summary.includable_total,
            "gate_state": probe_bundle.gate.state,
        })

    def duplicate_decision(candidate: dict[str, Any]) -> None:
        row = copy.deepcopy(_probe_decision_row(candidate, 0))
        row["decision_id"] = f"{row.get('decision_id', 'D')}X1"
        candidate["decisions"].append(row)

    def drop_decision(candidate: dict[str, Any]) -> None:
        victim = str(_probe_decision_row(candidate, 1).get("decision_id", ""))
        candidate["decisions"] = [
            row for row in candidate["decisions"]
            if str(row.get("decision_id", "")) != victim]

    def approve_above_evidence(candidate: dict[str, Any]) -> None:
        row = _payload_claim(candidate, _probe_weak_ceiling_claim(candidate))
        row["claim_grade"] = STRONGEST_GRADE

    def unknown_checked_evidence(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 0)
        row["checked_evidence_ids"] = ["UNKNOWN_EVIDENCE_REF_404"]

    def blank_rationale(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 2)
        row["rationale"] = "   "

    def invalid_token(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 3)
        row["decision"] = "maybe"

    def unknown_claim(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 5)
        row["claim_id"] = "UNKNOWN_CLAIM_404"

    def early_timestamp(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 4)
        row["confirmed_at"] = "1990-01-01T00:00:00+00:00"

    def unregistered_confirmer(candidate: dict[str, Any]) -> None:
        row = _probe_decision_row(candidate, 7)
        row["confirmer"] = "未登记的代签人"

    add("duplicate_decision", CODE_DECISION_DUPLICATE, duplicate_decision)
    add("missing_decision", CODE_CLAIM_PENDING, drop_decision)
    add("approved_above_evidence", CODE_APPROVED_ABOVE_EVIDENCE,
        approve_above_evidence)
    add("unknown_checked_evidence", CODE_EVIDENCE_CHECK_UNKNOWN,
        unknown_checked_evidence)
    add("missing_rationale", CODE_RATIONALE_MISSING, blank_rationale)
    add("invalid_decision_token", CODE_DECISION_TOKEN_INVALID, invalid_token)
    add("unknown_claim", CODE_DECISION_CLAIM_UNKNOWN, unknown_claim)
    add("timestamp_before_session", CODE_TIMESTAMP_BEFORE_SESSION,
        early_timestamp)
    add("unregistered_confirmer", CODE_CONFIRMER_UNKNOWN,
        unregistered_confirmer)

    fired = sum(1 for item in probes if item["fired"])
    return {
        "probe_count": len(probes),
        "fired_count": fired,
        "all_fired": fired == len(probes) and bool(probes),
        "probes": probes,
    }


# ---------------------------------------------------------------------------
# 11. 输入装载与上游 079 交叉核对（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 080_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise ApprovalInputError("080_input 顶层必须是对象")
    config = effective_config(ctx, payload.get("thresholds", {}))
    raw_round = payload.get("approval_round")
    if raw_round is not None:
        parsed_round = _as_optional_int(raw_round)
        if parsed_round is None or parsed_round < 1:
            raise ApprovalInputError("approval_round 必须是 >= 1 的整数")
        config["approval_round"] = parsed_round
    return dict(payload), config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """上游 079 产物的可用性摘要：只登记事实，不推断其结论。"""
    files: list[str] = []
    try:
        files = [p.name for p in view.files("*") if p.is_file()]
    except MissingInputError:
        files = []
    artifact = ""
    try:
        artifact = str(view.path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        artifact = str(view.path)
    return {
        "step": int(getattr(view, "num", 0)),
        "available": True,
        "artifact": artifact,
        "files": sorted(files),
    }


def collect_upstream(ctx: Any, claims: Sequence[ClaimItem]) \
        -> dict[str, Any]:
    """读取 079 降级记录做强度交叉核对；缺失如实记为不可用，不算失败。"""
    view = ctx.upstream(79, optional=True)
    if view is None:
        return {
            "step": 79,
            "available": False,
            "reason": ("上游 079 产物不存在：本批主张强度未与降级记录做交叉核对，"
                       "仅按 080 输入材料自身的强度字段核对证据上限"),
            "files": [],
            "downgrade_count": 0,
            "upstream_claim_ids": [],
            "overlap_claim_ids": [],
            "grade_mismatches": [],
            "cross_checked": False,
        }
    summary = summarize_upstream(view)
    payload: Any = {}
    try:
        payload = view.json()
    except (MissingInputError, FileNotFoundError, ValueError):
        payload = {}
    claims_after = []
    if isinstance(payload, Mapping):
        raw = payload.get("claims_after")
        if isinstance(raw, list):
            claims_after = [row for row in raw if isinstance(row, Mapping)]
    upstream_index: dict[str, str] = {}
    for row in claims_after:
        claim_id = str(row.get("claim_id", "")).strip()
        grade = str(row.get("grade", "")).strip()
        if claim_id:
            upstream_index[normalize_token(claim_id)] = grade
    overlaps: list[str] = []
    mismatches: list[dict[str, str]] = []
    for claim in claims:
        key = normalize_token(claim.claim_id)
        if key not in upstream_index:
            continue
        overlaps.append(claim.claim_id)
        upstream_grade = parse_grade(upstream_index[key])
        local_grade = claim.canonical_grade()
        if upstream_grade and local_grade and upstream_grade != local_grade:
            mismatches.append({
                "claim_id": claim.claim_id,
                "input_grade": local_grade,
                "upstream_grade": upstream_grade,
            })
    downgrades = 0
    if isinstance(payload, Mapping):
        raw_records = payload.get("downgrades")
        if isinstance(raw_records, list):
            downgrades = len(raw_records)
    if not upstream_index:
        reason = "上游 079 主产物存在但不可解析出主张状态，未做强度交叉核对"
    elif not overlaps:
        reason = ("上游 079 降级记录可用，但与本批主张编号无重叠，"
                  "未发生实际强度比对")
    else:
        reason = (f"上游 079 降级记录可用，已对 {len(overlaps)} 条同编号主张"
                  "核对输入强度")
    return {
        "step": 79,
        "available": True,
        "artifact": summary["artifact"],
        "files": summary["files"],
        "downgrade_count": downgrades,
        "upstream_claim_ids": sorted(upstream_index),
        "overlap_claim_ids": sorted(overlaps),
        "grade_mismatches": mismatches,
        "cross_checked": bool(upstream_index),
        "reason": reason,
    }


def apply_upstream_check(bundle: ApprovalBundle,
                         upstream: Mapping[str, Any]) -> list[Violation]:
    """把与 079 的强度不一致写成阻断级违规（输入自相矛盾时不允许放行）。"""
    extra: list[Violation] = []
    for item in upstream.get("grade_mismatches", []):
        extra.append(Violation(
            code=CODE_GRADE_MISMATCH_UPSTREAM, severity=SEVERITY_BLOCKING,
            subject_id=str(item.get("claim_id", "")),
            detail=(f"主张 {item.get('claim_id')} 在 080 输入中的强度为 "
                    f"{item.get('input_grade')}，而 079 降级记录为 "
                    f"{item.get('upstream_grade')}：两份材料不一致，"
                    "须先确认以哪份为准")))
    if extra:
        bundle.violations = sort_violations(
            list(bundle.violations) + extra)
    return extra


# ---------------------------------------------------------------------------
# 12. 主产物与配套产物渲染（全部由结构化结果驱动，不写结论性文字）
# ---------------------------------------------------------------------------


def render_grade_reference_table() -> str:
    rows = [[grade, GRADE_RANK[grade], GRADE_LABELS[grade], grade_short(grade)]
            for grade in GRADE_ORDER]
    return io.markdown_table(["等级", "秩", "口径", "简称"], rows)


def render_status_distribution(bundle: ApprovalBundle) -> str:
    rows = []
    for status in VERDICT_STATUSES:
        count = bundle.summary.status_counts.get(status, 0)
        if count == 0:
            continue
        rows.append([status, STATUS_LABELS.get(status, ""), count])
    rows.append(["合计", "全部主张", sum(bundle.summary.status_counts.values())])
    return io.markdown_table(["状态", "含义", "条数"], rows)


def render_overview_section(bundle: ApprovalBundle,
                            upstream: Mapping[str, Any],
                            ctx: Any) -> list[str]:
    spec = spec_of(STEP_NUM)
    summary = bundle.summary
    lines: list[str] = []
    lines.append(f"- 步骤：{spec.number}/100 · `{spec.slug}`（人工闸门）")
    lines.append(f"- 运行模式：`{getattr(ctx, 'mode', 'offline')}`")
    lines.append(f"- 职责：{spec.duty}")
    lines.append(f"- 输入：{spec.inputs}；本批读取 `{INPUT_NAME}.json`")
    lines.append(f"- 输出：{spec.outputs}")
    lines.append(f"- 验收：{spec.acceptance}")
    lines.append(f"- 批次时间戳：`{bundle.run_ts}`")
    lines.append(f"- 确认轮次：第 {bundle.approval_round} 轮")
    lines.append(
        f"- 数据来源：`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`"
        + (f"（{bundle.notice}）" if bundle.notice else ""))
    lines.append("")
    lines.append(io.markdown_table(
        ["口径项", "数值"],
        [["待确认主张", summary.claim_total],
         ["证据项", summary.evidence_total],
         ["确认记录（全部轮次）", summary.decision_total],
         ["本轮确认记录", summary.current_decisions],
         ["历史轮次记录", summary.superseded_decisions],
         ["已批准且匹配", summary.matched_total],
         ["批准但强度超证据", summary.above_evidence_total],
         ["已驳回", summary.rejected_total],
         ["需返修", summary.needs_revision_total],
         ["待确认", summary.pending_total],
         ["同轮冲突", summary.conflict_total],
         ["材料不合规", summary.invalid_total],
         ["可进投稿稿", summary.includable_total],
         ["不进投稿稿", summary.excluded_total],
         ["待办行动项", summary.action_total],
         ["阻断级缺陷", summary.blocking_count],
         ["提醒级缺陷", summary.warning_count]]))
    lines.append("")
    lines.append(io.markdown_table(
        ["比率", "数值", "口径"],
        [["确认覆盖率", fmt_number(summary.coverage_ratio),
          "已闭环主张 / 待确认主张（含冲突与不合规）"],
         ["批准匹配率", fmt_number(summary.match_ratio),
          "已批准且匹配 / 全部批准"],
         ["放行率", fmt_number(summary.release_ratio),
          "可进投稿稿 / 待确认主张"],
         ["平均强度余量", fmt_number(summary.mean_margin),
          "证据上限秩 - 主张强度秩（仅统计已批准且匹配项）"]]))
    lines.append("")
    lines.append(f"门禁状态：`{bundle.gate.state}` — "
                 f"{GATE_LABELS.get(bundle.gate.state, '')}")
    for reason in bundle.gate.blocking_reasons:
        lines.append(f"- {reason}")
    lines.append("")
    lines.append(f"上游 079 交叉核对："
                 f"`{'可用' if upstream.get('available') else '不可用'}`"
                 f" · {upstream.get('reason', '')}")
    lines.append("")
    return lines


def render_session_section(bundle: ApprovalBundle) -> list[str]:
    session = bundle.session
    lines: list[str] = []
    lines.append(io.markdown_table(
        ["会话项", "值"],
        [["会话编号", session.get("session_id") or "未登记"],
         ["会话名称", session.get("session_name") or "未登记"],
         ["开审时间", session.get("started_at") or "未登记"],
         ["确认截止", session.get("deadline") or "未登记"],
         ["地点/方式", session.get("location") or "未登记"],
         ["本轮轮次", bundle.approval_round]]))
    lines.append("")
    if bundle.approvers:
        lines.append("已登记的确认人（只有名单内且角色合规的决定才被采信）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["确认人", "角色", "单位"],
            [[item.get("name", ""), item.get("role", "") or "未登记",
              item.get("affiliation", "") or "未登记"]
             for item in bundle.approvers]))
    else:
        lines.append("本批未登记任何确认人：所有决定都会被判为身份不可核。")
    lines.append("")
    lines.append("决定词只接受三种受控值："
                 + "、".join(f"`{k}`（{DECISION_LABELS[k]}）"
                            for k in DECISION_KINDS) + "。")
    lines.append("")
    lines.append("时间窗核验规则：确认时间必须落在开审时间与确认截止之间；"
                 "缺少时区只登记提醒（不同地区书面确认可能不带时区），"
                 "时间戳无法解析或早于开审一律阻断。")
    lines.append("")
    return lines


def render_match_table_section(bundle: ApprovalBundle) -> list[str]:
    lines: list[str] = [
        "下表逐条列出主张强度、证据上限、导师决定与匹配结论。"
        "上限取该主张全部证据项可支撑强度的最小值（最弱证据决定上限）。",
        "",
        render_grade_reference_table(),
        "",
    ]
    if not bundle.verdicts:
        lines.append("本批没有任何主张，无法逐条核对。")
        lines.append("")
        return lines
    rows = []
    for verdict in bundle.verdicts:
        rows.append([
            verdict.claim_id,
            verdict.claim_grade or "未登记",
            verdict.evidence_ceiling or "未成立",
            verdict.strength_margin,
            verdict.evidence_count,
            DECISION_LABELS.get(verdict.decision, "未登记"),
            verdict.confirmer or "—",
            verdict.confirmed_at or "—",
            STATUS_LABELS.get(verdict.status, "未登记"),
            "是" if verdict.included else "否",
        ])
    lines.append(io.markdown_table(
        ["主张", "当前强度", "证据上限", "强度余量", "证据数",
         "导师决定", "确认人", "确认时间", "状态", "进投稿稿"],
        rows))
    lines.append("")
    lines.append("状态构成：")
    lines.append("")
    lines.append(render_status_distribution(bundle))
    lines.append("")
    return lines


def render_excluded_section(bundle: ApprovalBundle) -> list[str]:
    lines: list[str] = []
    excluded = bundle.excluded()
    lines.append(
        f"共 {len(excluded)} 条主张不进入投稿稿。按验收要求，未匹配项必须显式"
        "列名并给出原因代码，不允许留在稿子里等读者发现。")
    lines.append("")
    if not excluded:
        lines.append("本批全部主张均获放行，无排除项。")
        lines.append("")
        return lines
    rows = []
    for verdict in excluded:
        reason = verdict.exclusion_code or "未登记原因"
        detail = {
            STATUS_ABOVE_EVIDENCE: "批准强度高于证据可支撑上限",
            STATUS_PENDING: "本轮没有导师确认记录",
            STATUS_CONFLICT: "同一轮出现多条决定，无法判断以哪条为准",
            STATUS_INVALID: "决定材料不合规（见违规清单）",
            STATUS_REJECTED: "导师驳回",
            STATUS_NEEDS_REVISION: "导师要求返修后重新确认",
        }.get(verdict.status, "状态未登记")
        rows.append([
            verdict.claim_id,
            verdict.claim_grade or "未登记",
            verdict.evidence_ceiling or "未成立",
            STATUS_LABELS.get(verdict.status, ""),
            reason,
            detail,
            verdict.decision_id or "—",
        ])
    lines.append(io.markdown_table(
        ["主张", "当前强度", "证据上限", "状态", "原因代码", "说明", "决定编号"],
        rows))
    lines.append("")
    lines.append("排除清单编号：" + "、".join(
        verdict.claim_id for verdict in excluded))
    lines.append("")
    return lines


def render_included_section(bundle: ApprovalBundle) -> list[str]:
    lines: list[str] = []
    released = bundle.released()
    lines.append(
        f"共 {len(released)} 条主张获导师确认且强度不超过证据上限，"
        "可进入投稿稿。程序只输出清单，最终定稿仍由作者与导师签字。")
    lines.append("")
    if not released:
        lines.append("本批没有可放行的主张，放行清单为空。")
        lines.append("")
        return lines
    rows = []
    for verdict in released:
        claim = next((item for item in bundle.claims
                      if normalize_token(item.claim_id)
                      == normalize_token(verdict.claim_id)), None)
        rows.append([
            verdict.claim_id,
            verdict.claim_grade,
            verdict.evidence_ceiling,
            verdict.strength_margin,
            "、".join(verdict.checked_evidence_ids) or "—",
            verdict.confirmer,
            verdict.confirmed_at,
            display_text(claim.text if claim else ""),
        ])
    lines.append(io.markdown_table(
        ["主张", "强度", "证据上限", "余量", "已核对证据", "确认人",
         "确认时间", "主张正文"],
        rows))
    lines.append("")
    lines.append("放行清单编号：" + "、".join(
        verdict.claim_id for verdict in released))
    lines.append("")
    return lines


def render_actions_section(bundle: ApprovalBundle) -> list[str]:
    lines: list[str] = []
    lines.append(
        f"未放行项共生成 {len(bundle.actions)} 条待办行动项。"
        "行动项由状态直接映射，责任人与动作类型不做模糊措辞。")
    lines.append("")
    if not bundle.actions:
        lines.append("本批无需后续处理的动作项。")
        lines.append("")
        return lines
    lines.append(io.markdown_table(
        ["行动项", "主张", "动作", "责任人", "原因代码", "截止", "说明"],
        [[item.action_id, item.claim_id,
          ACTION_LABELS.get(item.action, item.action), item.owner,
          item.reason_code or "—", item.due or "未登记",
          display_text(item.detail)] for item in bundle.actions]))
    lines.append("")
    revision = [item for item in bundle.verdicts
                if item.status == STATUS_NEEDS_REVISION]
    if revision:
        lines.append("返修要求原文（来自导师确认记录，程序不改写）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["主张", "决定编号", "返修要求"],
            [[item.claim_id, item.decision_id,
              display_text(item.requested_change)] for item in revision]))
        lines.append("")
    return lines


def render_governance_section(bundle: ApprovalBundle,
                              upstream: Mapping[str, Any],
                              ctx: Any) -> list[str]:
    ledger = bundle.ledger_check
    replay = bundle.replay_check
    recompute = bundle.recompute_check
    lines: list[str] = []
    lines.append("确认台账按（轮次, 决定编号）排序后逐条串成 SHA-256 哈希链："
                 "任何一条记录被改写，其自身哈希与后继前驱哈希都会对不上。")
    lines.append("")
    lines.append(io.markdown_table(
        ["核验项", "结果"],
        [["链起点（genesis）", f"`{ledger.get('genesis', '')}`"],
         ["链头（head）", f"`{ledger.get('head', '')}`"],
         ["台账条数", ledger.get("length", 0)],
         ["逐条哈希复算", ledger.get("ok", False)],
         ["哈希不连续条数", len(ledger.get("mismatches", []))],
         ["台账重放", replay.get("ok", False)],
         ["重放差异条数", len(replay.get("mismatches", []))],
         ["独立重算", recompute.get("ok", False)],
         ["重算差异条数", len(recompute.get("mismatches", []))],
         ["重算核对主张数", recompute.get("checked_claims", 0)]]))
    lines.append("")
    if bundle.ledger:
        lines.append("台账明细（前 12 条；完整记录见 JSONL 产物）：")
        lines.append("")
        rows = []
        for entry in bundle.ledger[:12]:
            rows.append([
                entry.seq, entry.decision_id, entry.claim_id,
                entry.round_no, DECISION_LABELS.get(entry.decision, "未识别"),
                entry.confirmer, entry.confirmed_at,
                entry.claim_grade or "—", entry.evidence_ceiling or "—",
                entry.entry_hash[:12] + "…",
            ])
        lines.append(io.markdown_table(
            ["序号", "决定", "主张", "轮次", "判定", "确认人", "确认时间",
             "强度", "上限", "记录哈希"], rows))
    else:
        lines.append("本批没有确认记录，台账为空。")
    lines.append("")
    blocking = bundle.blocking()
    if blocking:
        lines.append(f"阻断级缺陷 {len(blocking)} 条（须处理后重跑本步）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["代码", "对象", "说明"],
            [[item.code, item.subject_id, display_text(item.detail)]
             for item in blocking[:20]]))
    else:
        lines.append("本批没有阻断级缺陷记录。")
    lines.append("")
    return lines


def render_lineage_section(bundle: ApprovalBundle,
                           upstream: Mapping[str, Any],
                           ctx: Any) -> list[str]:
    lines: list[str] = []
    lines.append("数据血缘（程序从这些文件读取数据，产物可追溯到具体字节）：")
    lines.append("")
    origins = list(getattr(ctx, "data_origins", []))
    if origins:
        lines.append(io.markdown_table(
            ["来源", "路径", "行数", "SHA-256", "类型"],
            [[item.get("name", ""), item.get("path", ""),
              item.get("rows", 0), f"`{item.get('sha256', '')}`",
              item.get("origin", "")] for item in origins]))
    else:
        lines.append("本次运行没有登记任何数据来源，属异常状态。")
    lines.append("")
    lines.append(io.markdown_table(
        ["上游项", "值"],
        [["步骤", upstream.get("step", 79)],
         ["可用", upstream.get("available", False)],
         ["产物路径", upstream.get("artifact", "") or "未读取"],
         ["降级记录条数", upstream.get("downgrade_count", 0)],
         ["与输入重叠主张", len(upstream.get("overlap_claim_ids", []))],
         ["强度不一致主张", len(upstream.get("grade_mismatches", []))],
         ["说明", upstream.get("reason", "")]]))
    lines.append("")
    if upstream.get("grade_mismatches"):
        lines.append("与 079 降级记录强度不一致的主张（阻断级，须先对齐）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["主张", "080 输入强度", "079 记录强度"],
            [[item.get("claim_id", ""), item.get("input_grade", ""),
              item.get("upstream_grade", "")]
             for item in upstream.get("grade_mismatches", [])]))
        lines.append("")
    return lines


def render_human_duty_section(bundle: ApprovalBundle) -> list[str]:
    lines: list[str] = []
    lines.append(
        "本步骤是人工闸门（`requires_human=True`）。程序做的是记录、核对与闭环，"
        "不是审批本身。具体边界如下：")
    lines.append("")
    lines.append(io.markdown_table(
        ["事项", "由谁完成", "说明"],
        [["逐条确认主张-证据匹配", "导师本人",
          "程序只读取确认记录，缺记录一律标记待确认，不推断意图"],
         ["判断证据可支撑到哪一强度", "导师与作者",
          "程序只按证据项的 max_supported_grade 复算上限并核对，不评估研究质量"],
         ["决定驳回与返修", "导师本人",
          "程序原样登记并要求给出理由与返修要求，不代写意见"],
         ["未匹配项不进投稿稿", "程序执行 + 作者遵守",
          "排除清单与放行清单由程序生成，作者只能使用放行清单"],
         ["最终定稿签字", "作者与导师",
          "门禁 ready 只表示放行清单可用，不代表论文已获准投稿"]]))
    lines.append("")
    lines.append(
        f"本批门禁状态为 `{bundle.gate.state}`。"
        + ("放行清单可用于投稿稿整合。" if bundle.gate.state == GATE_READY
           else "投稿稿不得定稿：请先处理阻断原因与待办行动项。"))
    lines.append("")
    return lines


def render_approval_md(bundle: ApprovalBundle,
                       upstream: Mapping[str, Any],
                       ctx: Any) -> str:
    """渲染主产物 Markdown；章节顺序与 DOC_SECTIONS 严格一致。"""
    sections = [
        ("口径与总览", render_overview_section(bundle, upstream, ctx)),
        ("确认人、轮次与时间窗", render_session_section(bundle)),
        ("主张-证据逐条匹配表", render_match_table_section(bundle)),
        ("未匹配项与不进投稿稿清单", render_excluded_section(bundle)),
        ("可进投稿稿清单", render_included_section(bundle)),
        ("待确认与返修办事项", render_actions_section(bundle)),
        ("确认台账与独立复核", render_governance_section(bundle, upstream,
                                                          ctx)),
        ("数据血缘与上游交叉核对", render_lineage_section(bundle, upstream,
                                                          ctx)),
        ("人工职责声明", render_human_duty_section(bundle)),
    ]
    header = [
        f"# 步骤 080 讨论确认记录 · {SLUG}",
        "",
        f"> 批次时间戳 `{bundle.run_ts}` · 数据来源 "
        f"`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`",
        "> 本文件由程序按结构化结果拼装：确认人与决定全部来自录入材料，"
        "程序不新增任何研究句子，也不代替导师批准。",
        "",
    ]
    body: list[str] = []
    for index, (title, lines) in enumerate(sections, 1):
        body.append(f"## {index}. {title}")
        body.append("")
        body.extend(str(line) for line in lines)
        body.append("")
    compact: list[str] = []
    for line in header + body:
        text = str(line).rstrip("\n")
        if text == "" and compact and compact[-1] == "":
            continue
        compact.append(text)
    return "\n".join(compact).rstrip("\n") + "\n"


def render_decision_rows(bundle: ApprovalBundle) -> list[dict[str, Any]]:
    """逐条状态表 CSV 行：字段与 DECISION_FIELDS 严格对应。"""
    rows: list[dict[str, Any]] = []
    for verdict in bundle.verdicts:
        rows.append({
            "claim_id": verdict.claim_id,
            "claim_grade": verdict.claim_grade,
            "evidence_ceiling": verdict.evidence_ceiling,
            "strength_margin": verdict.strength_margin,
            "evidence_count": verdict.evidence_count,
            "status": verdict.status,
            "decision": verdict.decision,
            "decision_id": verdict.decision_id,
            "confirmer": verdict.confirmer,
            "confirmed_at": verdict.confirmed_at,
            "checked_evidence_ids": "、".join(verdict.checked_evidence_ids),
            "rationale": verdict.rationale,
            "included_in_manuscript": int(verdict.included),
            "exclusion_code": verdict.exclusion_code,
            "issue_codes": "、".join(verdict.issue_codes),
        })
    return rows


def render_ledger_rows(bundle: ApprovalBundle) -> list[dict[str, Any]]:
    return [entry.to_dict() for entry in bundle.ledger]


def render_main_payload(bundle: ApprovalBundle,
                        upstream: Mapping[str, Any],
                        ctx: Any,
                        artifact_hashes: Mapping[str, str]) -> dict[str, Any]:
    """主结构化产物：口径 + 输入 + 状态表 + 门禁 + 总账 + 台账 + 核验。"""
    spec = spec_of(STEP_NUM)
    payload = bundle.to_dict()
    payload.update({
        "step": STEP_NUM,
        "slug": SLUG,
        "requires_human": True,
        "generated_at": io.utc_now_iso(),
        "spec": {
            "number": spec.number,
            "duty": spec.duty,
            "inputs": spec.inputs,
            "outputs": spec.outputs,
            "acceptance": spec.acceptance,
            "artifact": spec.artifact,
            "rk": spec.rk,
        },
        "grade_scale": describe_grade_scale(),
        "decision_kinds": describe_decision_kinds(),
        "verdict_statuses": list(VERDICT_STATUSES),
        "gate_states": list(GATE_STATES),
        "ledger_fields": list(LEDGER_FIELDS),
        "decision_fields": list(DECISION_FIELDS),
        "doc_sections": list(DOC_SECTIONS),
        "upstream": dict(upstream),
        "artifact_hashes": {str(k): str(v)
                            for k, v in sorted(artifact_hashes.items())},
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
        "data_origins": [dict(item) for item in
                         getattr(ctx, "data_origins", [])],
    })
    return payload


def render_pending_payload(bundle: ApprovalBundle) -> dict[str, Any]:
    """待办行动项产物：谁要做什么、为什么、截止到什么时候。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "approval_round": bundle.approval_round,
        "gate_state": bundle.gate.state,
        "excluded_claim_ids": list(bundle.gate.excluded_claim_ids),
        "manuscript_claim_ids": list(bundle.gate.manuscript_claim_ids),
        "action_total": len(bundle.actions),
        "actions": [item.to_dict() for item in bundle.actions],
        "requires_human": True,
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    passed = sum(1 for item in cases if item.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(item) for item in cases],
    }


def render_verification_payload(bundle: ApprovalBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                probes: Mapping[str, Any],
                                artifact_hashes: Mapping[str, str]) -> \
        dict[str, Any]:
    """核验记录：所有核验项的原始结果，供人工复核与下游追溯。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "ledger_check": dict(bundle.ledger_check),
        "replay_check": dict(bundle.replay_check),
        "recompute_check": dict(bundle.recompute_check),
        "detector_probes": dict(probes),
        "violation_codes": summarize_violation_codes(bundle.violations),
        "blocking_count": bundle.summary.blocking_count,
        "warning_count": bundle.summary.warning_count,
        "matched_total": bundle.summary.matched_total,
        "excluded_total": bundle.summary.excluded_total,
        "gate_state": bundle.gate.state,
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for item in cases if item.get("passed")),
        },
        "upstream": dict(upstream),
        "artifact_hashes": {str(k): str(v)
                            for k, v in sorted(artifact_hashes.items())},
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
    }


# ---------------------------------------------------------------------------
# 13. 自测辅助：合成材料、断言构造与离线渲染上下文
# ---------------------------------------------------------------------------

SELFTEST_TS = "2020-01-01T00:00:00+00:00"
SELFTEST_START = "2020-01-01T00:00:00+00:00"
SELFTEST_DEADLINE = "2020-02-01T00:00:00+00:00"
SELFTEST_CONFIRMED = "2020-01-10T09:00:00+00:00"


class _RenderProbe:
    """离线渲染用的最小上下文：只提供 data_origins，不提供任何研究数据。"""

    def __init__(self, origins: Sequence[Mapping[str, Any]] = ()) -> None:
        self.data_origins = [dict(item) for item in origins]


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测记录；数值比较可给容差，其余按相等判定。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    """断言调用抛出指定异常；抛其他异常或未抛出都算失败。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _violation_codes(bundle: ApprovalBundle) -> set[str]:
    codes = {item.code for item in bundle.violations}
    for verdict in bundle.verdicts:
        codes |= set(verdict.issue_codes)
    return codes


def _self_test_material() -> dict[str, Any]:
    """自测专用合成材料：结构真实，编号与文字全部为合成，不写入科研产物。

    覆盖：批准且匹配 / 批准超证据 / 驳回 / 需返修 / 待确认 / 同轮冲突 /
    决定材料不合规（核对证据不属于该主张）/ 无证据仍被批准 / 历史轮次被取代。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "batch_label": "合成自检批次",
        "approval_round": 2,
        "thresholds": {
            "min_rationale_chars": 8,
            "min_claim_text_chars": 4,
            "require_rationale": True,
            "require_checked_evidence_for_approval": True,
            "require_timezone": True,
            "allow_empty_checked_evidence_for_rejection": True,
            "approval_round": 2,
            "allowed_roles": ["导师", "supervisor"],
            "mentor_role_marker": "导师",
            "max_decision_per_claim_per_round": 1,
        },
        "session": {
            "session_id": "SS-080",
            "session_name": "合成自检确认会",
            "started_at": SELFTEST_START,
            "deadline": SELFTEST_DEADLINE,
            "location": "合成自检会议室",
        },
        "approvers": [
            {"name": "合成导师甲", "role": "导师", "affiliation": "合成自检单位"},
            {"name": "合成导师乙", "role": "导师", "affiliation": "合成自检单位"},
        ],
        "evidence": [
            {"evidence_id": "AE01", "max_supported_grade": "C",
             "design": "合成观察性记录", "source": "合成自检材料"},
            {"evidence_id": "AE02", "max_supported_grade": "B",
             "design": "合成对照记录", "source": "合成自检材料"},
            {"evidence_id": "AE03", "max_supported_grade": "D",
             "design": "合成描述记录", "source": "合成自检材料"},
            {"evidence_id": "AE04", "max_supported_grade": "C",
             "design": "合成重复观察", "source": "合成自检材料"},
            {"evidence_id": "AE05", "max_supported_grade": "E",
             "design": "合成单例记录", "source": "合成自检材料"},
            {"evidence_id": "AE06", "max_supported_grade": "B",
             "design": "合成对照观察", "source": "合成自检材料"},
            {"evidence_id": "AE07", "max_supported_grade": "A",
             "design": "合成设计性记录", "source": "合成自检材料"},
            {"evidence_id": "AE08", "max_supported_grade": "C",
             "design": "合成重复测量", "source": "合成自检材料"},
        ],
        "claims": [
            {"claim_id": "AC01", "claim_grade": "C",
             "text": "合成表述一：合成分组与合成标记之间可能存在关联。",
             "evidence_ids": ["AE01", "AE04"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC02", "claim_grade": "A",
             "text": "合成表述二：合成处理必然导致合成结局改变。",
             "evidence_ids": ["AE04"], "section": "合成讨论段",
             "downgraded_by": ""},
            {"claim_id": "AC03", "claim_grade": "B",
             "text": "合成表述三：合成分组的合成读数高于合成对照。",
             "evidence_ids": ["AE02"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC04", "claim_grade": "C",
             "text": "合成表述四：合成指标与合成分组呈单调关系。",
             "evidence_ids": ["AE06"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC05", "claim_grade": "D",
             "text": "合成表述五：合成样本中观察到合成副产物。",
             "evidence_ids": ["AE03"], "section": "合成讨论段",
             "downgraded_by": ""},
            {"claim_id": "AC06", "claim_grade": "D",
             "text": "合成表述六：合成读数在合成重复间可能不同。",
             "evidence_ids": ["AE06", "AE02"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC07", "claim_grade": "C",
             "text": "合成表述七：合成条件改变时合成读数同步变化。",
             "evidence_ids": ["AE01"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC08", "claim_grade": "C",
             "text": "合成表述八：合成标记与合成评分存在关联。",
             "evidence_ids": ["AE01"], "section": "合成讨论段",
             "downgraded_by": "079"},
            {"claim_id": "AC09", "claim_grade": "B",
             "text": "合成表述九：合成处理使合成指标升高。",
             "evidence_ids": [], "section": "合成讨论段",
             "downgraded_by": ""},
            {"claim_id": "AC10", "claim_grade": "C",
             "text": "合成表述十：合成重复实验给出一致的合成读数。",
             "evidence_ids": ["AE08"], "section": "合成讨论段",
             "downgraded_by": "079"},
        ],
        "decisions": [
            {"decision_id": "AD01", "claim_id": "AC01", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：主张强度与合成观察记录的上限一致。",
             "checked_evidence_ids": ["AE01", "AE04"], "round_no": 2},
            {"decision_id": "AD02", "claim_id": "AC02", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：记录照录，用于核对超证据拦截是否生效。",
             "checked_evidence_ids": ["AE04"], "round_no": 2},
            {"decision_id": "AD03", "claim_id": "AC03", "decision": "rejected",
             "confirmer": "合成导师乙", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：合成对照记录不支持方向性比较。",
             "checked_evidence_ids": ["AE02"], "round_no": 2},
            {"decision_id": "AD04", "claim_id": "AC04", "decision":
             "needs_revision", "confirmer": "合成导师乙",
             "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：合成关联的措辞需要补充范围限定。",
             "checked_evidence_ids": ["AE06"],
             "requested_change": "补写合成子集范围与不确定性限定后重新提交。",
             "round_no": 2},
            {"decision_id": "AD05", "claim_id": "AC06", "decision": "approved",
             "confirmer": "合成导师乙", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：主张弱于合成对照记录可支撑的上限。",
             "checked_evidence_ids": ["AE06"], "round_no": 2},
            {"decision_id": "AD06", "claim_id": "AC07", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：第一条同轮记录，用于核对冲突判定。",
             "checked_evidence_ids": ["AE01"], "round_no": 2},
            {"decision_id": "AD07", "claim_id": "AC07", "decision": "rejected",
             "confirmer": "合成导师乙", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：第二条同轮记录，与上一条冲突。",
             "checked_evidence_ids": ["AE01"], "round_no": 2},
            {"decision_id": "AD08", "claim_id": "AC08", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：核对证据编号写错，用于核对引用校验。",
             "checked_evidence_ids": ["AE404"], "round_no": 2},
            {"decision_id": "AD09", "claim_id": "AC09", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：该主张没有登记证据，用于核对上限成立性。",
             "checked_evidence_ids": [], "round_no": 2},
            {"decision_id": "AD10", "claim_id": "AC10", "decision": "rejected",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": "2020-01-05T09:00:00+00:00",
             "rationale": "合成自检理由：第一轮记录，已被第二轮取代。",
             "checked_evidence_ids": ["AE08"], "round_no": 1},
            {"decision_id": "AD11", "claim_id": "AC10", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：复测后合成重复记录可支撑该强度。",
             "checked_evidence_ids": ["AE08"], "round_no": 2},
        ],
    }


def _clean_material() -> dict[str, Any]:
    """门禁 ready 分支的最小合成材料：三条全部批准且强度不超过上限。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "batch_label": "合成自检就绪批",
        "approval_round": 1,
        "thresholds": {
            "min_rationale_chars": 8,
            "require_rationale": True,
            "require_checked_evidence_for_approval": True,
            "require_timezone": True,
            "approval_round": 1,
            "allowed_roles": ["导师"],
            "mentor_role_marker": "导师",
        },
        "session": {
            "session_id": "SS-080-CLEAN",
            "session_name": "合成自检就绪会",
            "started_at": SELFTEST_START,
            "deadline": SELFTEST_DEADLINE,
        },
        "approvers": [
            {"name": "合成导师甲", "role": "导师", "affiliation": "合成自检单位"},
        ],
        "evidence": [
            {"evidence_id": "CE01", "max_supported_grade": "C",
             "design": "合成观察性记录", "source": "合成自检材料"},
            {"evidence_id": "CE02", "max_supported_grade": "B",
             "design": "合成对照记录", "source": "合成自检材料"},
            {"evidence_id": "CE03", "max_supported_grade": "B",
             "design": "合成重复记录", "source": "合成自检材料"},
        ],
        "claims": [
            {"claim_id": "CC01", "claim_grade": "C",
             "text": "合成表述甲：合成分组与合成标记可能存在关联。",
             "evidence_ids": ["CE01"], "section": "合成讨论段"},
            {"claim_id": "CC02", "claim_grade": "D",
             "text": "合成表述乙：合成读数在合成分组间可能不同。",
             "evidence_ids": ["CE02"], "section": "合成讨论段"},
            {"claim_id": "CC03", "claim_grade": "E",
             "text": "合成表述丙：合成副产物目前仅作观察记录。",
             "evidence_ids": ["CE03"], "section": "合成讨论段"},
        ],
        "decisions": [
            {"decision_id": "CD01", "claim_id": "CC01", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：主张强度与合成观察记录上限一致。",
             "checked_evidence_ids": ["CE01"], "round_no": 1},
            {"decision_id": "CD02", "claim_id": "CC02", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：主张弱于合成对照记录可支撑上限。",
             "checked_evidence_ids": ["CE02"], "round_no": 1},
            {"decision_id": "CD03", "claim_id": "CC03", "decision": "approved",
             "confirmer": "合成导师甲", "confirmer_role": "导师",
             "confirmed_at": SELFTEST_CONFIRMED,
             "rationale": "合成自检理由：仅记录级表述与合成重复记录相符。",
             "checked_evidence_ids": ["CE03"], "round_no": 1},
        ],
    }


def _mutated_decision(payload: Mapping[str, Any], decision_id: str,
                      field_name: str, value: Any) -> dict[str, Any]:
    """返回把某条决定某字段改成给定值的深拷贝（自测与探针共用）。"""
    candidate = copy.deepcopy(dict(payload))
    row = _payload_decision(candidate, decision_id)
    row[field_name] = value
    return candidate


def _mutated_claim(payload: Mapping[str, Any], claim_id: str,
                   field_name: str, value: Any) -> dict[str, Any]:
    candidate = copy.deepcopy(dict(payload))
    row = _payload_claim(candidate, claim_id)
    row[field_name] = value
    return candidate


def _tamper_ledger_row(rows: Sequence[Mapping[str, Any]],
                       index: int) -> list[dict[str, Any]]:
    """篡改台账中的一条理由摘要，用于验证哈希链确实能发现改写。"""
    copied = [dict(row) for row in rows]
    if 0 <= index < len(copied):
        copied[index]["rationale_sha256"] = "0" * 64
    return copied


# ---------------------------------------------------------------------------
# 14. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖等级/决定解析、上限复算、五类正常分支、门禁与台账的确定性自测。

    合成材料在本函数体内构造；状态计数、余量、门禁状态、台账长度与渲染
    结果均用人工核算过的已知参考值验证。
    """
    cases: list[dict[str, Any]] = []

    payload = _self_test_material()
    cfg = build_config(payload["thresholds"])
    bundle = plan_approval(payload, config=cfg, run_ts=SELFTEST_TS)
    summary = bundle.summary
    verdict_index = {item.claim_id: item for item in bundle.verdicts}

    # --- A. 规格与固定枚举 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MD))
    cases.append(_case("step_num_literal", STEP_NUM, 80))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("grade_order_five", list(GRADE_ORDER),
                       ["A", "B", "C", "D", "E"]))
    cases.append(_case("grade_rank_monotone",
                       [GRADE_RANK[g] for g in GRADE_ORDER], [5, 4, 3, 2, 1]))
    cases.append(_case("decision_kinds_count", len(DECISION_KINDS), 3))
    cases.append(_case("verdict_status_count", len(VERDICT_STATUSES), 7))
    cases.append(_case("gate_states_count", len(GATE_STATES), 6))
    cases.append(_case("doc_sections_count", len(DOC_SECTIONS), 9))
    cases.append(_case("ledger_fields_count", len(LEDGER_FIELDS), 12))
    cases.append(_case("decision_fields_count", len(DECISION_FIELDS), 15))

    # --- B. 等级与决定解析（含已知参考值与异常分支） ---
    cases.append(_case("parse_grade_lower", parse_grade("b"), "B"))
    cases.append(_case("parse_grade_suffix", parse_grade("C级"), "C"))
    cases.append(_case("parse_grade_chinese", parse_grade("关联"), "C"))
    cases.append(_case("parse_grade_strongest", parse_grade("强断言"), "A"))
    cases.append(_case("parse_grade_invalid", parse_grade("Z"), None))
    cases.append(_case("parse_grade_rejects_number", parse_grade(3), None))
    cases.append(_case("parse_grade_rejects_bool", parse_grade(True), None))
    cases.append(_case("grade_rank_a", grade_rank("A"), 5))
    cases.append(_case("grade_rank_invalid", grade_rank("Q"), None))
    cases.append(_case("grade_distance_ae", grade_distance("A", "E"), 4))
    cases.append(_case("weaker_or_equal_true", is_weaker_or_equal("D", "B"),
                       True))
    cases.append(_case("weaker_or_equal_false", is_weaker_or_equal("A", "B"),
                       False))
    cases.append(_case("parse_decision_approved", parse_decision("通过"),
                       DECISION_APPROVED))
    cases.append(_case("parse_decision_needs_revision",
                       parse_decision("needs_revision"),
                       DECISION_NEEDS_REVISION))
    cases.append(_case("parse_decision_invalid", parse_decision("maybe"), None))
    cases.append(_case("parse_decision_rejects_number", parse_decision(1), None))

    # --- C. 文本/哈希/时间内核（已知参考值） ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_same", levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("jaccard_identical", jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("jaccard_disjoint", jaccard("a b", "c d"), 0.0))
    cases.append(_case("safe_ratio_zero_denominator", safe_ratio(3, 0), 0.0))
    cases.append(_case("safe_ratio_normal", safe_ratio(3, 6), 0.5))
    cases.append(_case(
        "sha256_known_abc", sha256_text("abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("canonical_json_sorted",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("normalize_token_strips",
                       normalize_token(" AC-01 "), "ac01"))
    cases.append(_case("text_length_chinese", text_length(" 合成表述 "), 4))
    stamp = parse_iso_datetime("2020-01-10T09:00:00Z")
    cases.append(_case("parse_iso_z", stamp.isoformat() if stamp else "",
                       "2020-01-10T09:00:00+00:00"))
    cases.append(_case("parse_iso_invalid",
                       parse_iso_datetime("not-a-date"), None))
    naive = parse_iso_datetime("2020-01-10")
    cases.append(_case("parse_iso_date_only", naive is not None, True))
    cases.append(_case("has_timezone_false", has_timezone(naive), False))
    cases.append(_case("has_timezone_true", has_timezone(stamp), True))
    cases.append(_case("comparable_mixed",
                       comparable(naive, stamp), False))

    # --- D. 证据上限与单条判定 ---
    evidence_index = index_by(
        [EvidenceItem.from_dict(row) for row in payload["evidence"]],
        "evidence_id")
    claims = [ClaimItem.from_dict(row) for row in payload["claims"]]
    claim_index = index_by(claims, "claim_id")
    ceiling_ac01, missing_a, invalid_a = evidence_ceiling(
        claim_index["ac01"], evidence_index)
    cases.append(_case("ceiling_min_two_evidence", ceiling_ac01, "C"))
    cases.append(_case("ceiling_no_missing", missing_a, []))
    cases.append(_case("ceiling_no_invalid", invalid_a, []))
    ceiling_ac05, _m5, _i5 = evidence_ceiling(claim_index["ac05"],
                                              evidence_index)
    cases.append(_case("ceiling_single_evidence", ceiling_ac05, "D"))
    ceiling_ac09, missing_ac09, _i9 = evidence_ceiling(
        claim_index["ac09"], evidence_index)
    cases.append(_case("ceiling_empty_evidence", ceiling_ac09, ""))
    cases.append(_case("ceiling_empty_missing_list", missing_ac09, []))

    # --- E. 状态机五类正常分支 + 三类异常分支 ---
    cases.append(_case("claim_total", summary.claim_total, 10))
    cases.append(_case("matched_total", summary.matched_total, 3))
    cases.append(_case("above_evidence_total", summary.above_evidence_total, 1))
    cases.append(_case("rejected_total", summary.rejected_total, 1))
    cases.append(_case("needs_revision_total", summary.needs_revision_total, 1))
    cases.append(_case("pending_total", summary.pending_total, 1))
    cases.append(_case("conflict_total", summary.conflict_total, 1))
    cases.append(_case("invalid_total", summary.invalid_total, 2))
    cases.append(_case("includable_total", summary.includable_total, 3))
    cases.append(_case("excluded_total", summary.excluded_total, 7))
    cases.append(_case("decision_total", summary.decision_total, 11))
    cases.append(_case("current_decisions", summary.current_decisions, 10))
    cases.append(_case("superseded_decisions",
                       summary.superseded_decisions, 1))
    cases.append(_case("approval_round_is_two", summary.current_round, 2))
    cases.append(_case("status_accounted", summary.accounted, True))
    cases.append(_case("coverage_ratio", round(summary.coverage_ratio, 6), 0.9))
    cases.append(_case("match_ratio", round(summary.match_ratio, 6), 0.75))
    cases.append(_case("release_ratio", round(summary.release_ratio, 6), 0.3))
    cases.append(_case("gate_state_invalid", bundle.gate.state, GATE_INVALID))
    cases.append(_case("verdict_ac01_matched",
                       verdict_index["AC01"].status, STATUS_MATCHED))
    cases.append(_case("verdict_ac01_included",
                       verdict_index["AC01"].included, True))
    cases.append(_case("verdict_ac01_margin",
                       verdict_index["AC01"].strength_margin, 0))
    cases.append(_case("verdict_ac02_above",
                       verdict_index["AC02"].status, STATUS_ABOVE_EVIDENCE))
    cases.append(_case("verdict_ac02_margin",
                       verdict_index["AC02"].strength_margin, -2))
    cases.append(_case("verdict_ac02_excluded",
                       verdict_index["AC02"].included, False))
    cases.append(_case("verdict_ac03_rejected",
                       verdict_index["AC03"].status, STATUS_REJECTED))
    cases.append(_case("verdict_ac04_revision",
                       verdict_index["AC04"].status, STATUS_NEEDS_REVISION))
    cases.append(_case("verdict_ac05_pending",
                       verdict_index["AC05"].status, STATUS_PENDING))
    cases.append(_case("verdict_ac06_margin",
                       verdict_index["AC06"].strength_margin, 2))
    cases.append(_case("verdict_ac07_conflict",
                       verdict_index["AC07"].status, STATUS_CONFLICT))
    cases.append(_case("verdict_ac08_invalid",
                       verdict_index["AC08"].status, STATUS_INVALID))
    cases.append(_case("verdict_ac08_issue",
                       CODE_EVIDENCE_CHECK_UNKNOWN
                       in verdict_index["AC08"].issue_codes, True))
    cases.append(_case("verdict_ac09_issue",
                       CODE_EVIDENCE_MISSING
                       in verdict_index["AC09"].issue_codes, True))
    cases.append(_case("verdict_ac10_uses_round_two",
                       verdict_index["AC10"].decision_id, "AD11"))
    cases.append(_case("verdict_ac10_included",
                       verdict_index["AC10"].included, True))
    cases.append(_case("released_ids",
                       [item.claim_id for item in bundle.released()],
                       ["AC01", "AC06", "AC10"]))
    cases.append(_case("excluded_ids_count",
                       len(bundle.gate.excluded_claim_ids), 7))

    # --- F. 待办行动项 ---
    cases.append(_case("action_total", len(bundle.actions), 7))
    cases.append(_case("action_ids_sequential",
                       [item.action_id for item in bundle.actions],
                       ["PA-001", "PA-002", "PA-003", "PA-004", "PA-005",
                        "PA-006", "PA-007"]))
    action_by_claim = {item.claim_id: item for item in bundle.actions}
    cases.append(_case("action_pending_kind",
                       action_by_claim["AC05"].action, ACTION_PENDING))
    cases.append(_case("action_revision_owner",
                       action_by_claim["AC04"].owner, "作者"))
    cases.append(_case("action_above_kind",
                       action_by_claim["AC02"].action, ACTION_ABOVE))
    cases.append(_case("action_due_from_session",
                       action_by_claim["AC05"].due, SELFTEST_DEADLINE))

    # --- G. 台账哈希链与重放 ---
    cases.append(_case("ledger_length", len(bundle.ledger), 11))
    cases.append(_case("ledger_seq_contiguous",
                       [item.seq for item in bundle.ledger],
                       list(range(1, 12))))
    cases.append(_case("ledger_check_ok", bundle.ledger_check.get("ok"), True))
    cases.append(_case("ledger_head_matches",
                       summary.ledger_head, bundle.ledger[-1].entry_hash))
    ledger_rows = [item.to_dict() for item in bundle.ledger]
    cases.append(_case("verify_ledger_recomputed",
                       verify_ledger(ledger_rows,
                                     bundle.genesis())["ok"], True))
    tampered = _tamper_ledger_row(ledger_rows, 2)
    cases.append(_case("verify_ledger_detects_tamper",
                       verify_ledger(tampered, bundle.genesis())["ok"], False))
    cases.append(_case("tamper_mismatch_count",
                       len(verify_ledger(tampered,
                                         bundle.genesis())["mismatches"]) >= 1,
                       True))
    cases.append(_case("replay_ok", bundle.replay_check.get("ok"), True))
    cases.append(_case("replay_round", bundle.replay_check.get("round"), 2))
    cases.append(_case("replay_conflict_claim",
                       bundle.replay_check.get("conflict_claims"), ["ac07"]))

    # --- H. 独立重算与探针 ---
    cases.append(_case("recompute_ok", bundle.recompute_check.get("ok"), True))
    cases.append(_case("recompute_checked_claims",
                       bundle.recompute_check.get("checked_claims"), 10))
    probes = run_detector_probes(payload, cfg, SELFTEST_TS)
    cases.append(_case("probe_count", probes["probe_count"], 9))
    cases.append(_case("probes_all_fired", probes["all_fired"], True))
    cases.append(_case("probes_fired_count", probes["fired_count"], 9))

    # --- I. 五类门禁分支（全部由合成材料派生，不写死结论） ---
    clean = _clean_material()
    clean_cfg = build_config(clean["thresholds"])
    clean_bundle = plan_approval(clean, config=clean_cfg, run_ts=SELFTEST_TS)
    cases.append(_case("clean_gate_ready", clean_bundle.gate.state, GATE_READY))
    cases.append(_case("clean_released_count",
                       clean_bundle.summary.includable_total, 3))
    cases.append(_case("clean_margin_min",
                       min(item.strength_margin
                           for item in clean_bundle.verdicts), 0))
    cases.append(_case("clean_gate_allows",
                       clean_bundle.gate.allow_manuscript(), True))
    cases.append(_case("clean_ledger_ok",
                       clean_bundle.ledger_check.get("ok"), True))

    pending_payload = copy.deepcopy(clean)
    pending_payload["decisions"] = [
        row for row in pending_payload["decisions"]
        if row["decision_id"] != "CD02"]
    pending_bundle = plan_approval(pending_payload, config=clean_cfg,
                                   run_ts=SELFTEST_TS)
    cases.append(_case("pending_gate", pending_bundle.gate.state, GATE_PENDING))
    cases.append(_case("pending_not_released",
                       pending_bundle.summary.includable_total, 2))
    cases.append(_case("pending_gate_blocks",
                       _expect_raises(
                           lambda: pending_bundle.gate.allow_manuscript(),
                           GateBlockedError), True))

    mismatch_payload = _mutated_claim(clean, "CC01", "claim_grade", "A")
    mismatch_bundle = plan_approval(mismatch_payload, config=clean_cfg,
                                    run_ts=SELFTEST_TS)
    cases.append(_case("mismatch_gate", mismatch_bundle.gate.state,
                       GATE_MISMATCH))
    cases.append(_case("mismatch_claim_status",
                       mismatch_bundle.verdict_of("CC01").status,
                       STATUS_ABOVE_EVIDENCE))
    cases.append(_case("mismatch_not_released",
                       mismatch_bundle.summary.includable_total, 2))

    revision_payload = _mutated_decision(
        clean, "CD02", "decision", "needs_revision")
    revision_payload = _mutated_decision(
        revision_payload, "CD02", "requested_change",
        "补写合成范围限定后重新提交。")
    revision_bundle = plan_approval(revision_payload, config=clean_cfg,
                                    run_ts=SELFTEST_TS)
    cases.append(_case("revision_gate", revision_bundle.gate.state,
                       GATE_REVISION))
    cases.append(_case("revision_action_count",
                       len(revision_bundle.actions), 1))

    conflict_payload = copy.deepcopy(clean)
    extra = copy.deepcopy(conflict_payload["decisions"][0])
    extra["decision_id"] = "CD09"
    conflict_payload["decisions"].append(extra)
    conflict_bundle = plan_approval(conflict_payload, config=clean_cfg,
                                    run_ts=SELFTEST_TS)
    cases.append(_case("conflict_gate", conflict_bundle.gate.state,
                       GATE_INVALID))
    cases.append(_case("conflict_claim_count",
                       conflict_bundle.summary.conflict_total, 1))

    empty_payload = copy.deepcopy(clean)
    for row in empty_payload["decisions"]:
        row["decision"] = "rejected"
    empty_bundle = plan_approval(empty_payload, config=clean_cfg,
                                 run_ts=SELFTEST_TS)
    cases.append(_case("empty_gate", empty_bundle.gate.state, GATE_EMPTY))
    cases.append(_case("empty_released_count",
                       empty_bundle.summary.includable_total, 0))

    # --- J. 输入不合规的阻断分支 ---
    blank_claims = copy.deepcopy(clean)
    blank_claims["claims"] = []
    no_claim_bundle = plan_approval(blank_claims, config=clean_cfg,
                                    run_ts=SELFTEST_TS)
    cases.append(_case("empty_claims_blocked",
                       CODE_NO_CLAIMS in _violation_codes(no_claim_bundle),
                       True))
    early = _mutated_decision(clean, "CD01", "confirmed_at",
                              "2019-06-01T09:00:00+00:00")
    early_bundle = plan_approval(early, config=clean_cfg, run_ts=SELFTEST_TS)
    cases.append(_case("early_timestamp_blocked",
                       CODE_TIMESTAMP_BEFORE_SESSION
                       in _violation_codes(early_bundle), True))
    unknown_confirmer = _mutated_decision(clean, "CD01", "confirmer",
                                          "合成代签人")
    unknown_bundle = plan_approval(unknown_confirmer, config=clean_cfg,
                                   run_ts=SELFTEST_TS)
    cases.append(_case("unknown_confirmer_blocked",
                       CODE_CONFIRMER_UNKNOWN
                       in _violation_codes(unknown_bundle), True))
    short_reason = _mutated_decision(clean, "CD01", "rationale", "短")
    short_bundle = plan_approval(short_reason, config=clean_cfg,
                                 run_ts=SELFTEST_TS)
    cases.append(_case("short_rationale_blocked",
                       CODE_RATIONALE_TOO_SHORT
                       in _violation_codes(short_bundle), True))
    cases.append(_case("missing_run_ts_raises",
                       _expect_raises(
                           lambda: plan_approval(clean, config=clean_cfg),
                           ValueError), True))
    cases.append(_case("bad_threshold_raises",
                       _expect_raises(
                           lambda: build_config({"approval_round": 0}),
                           ApprovalInputError), True))

    # --- K. 数据模型 JSON 往返一致 ---
    claim_round = ClaimItem.from_dict(claims[0].to_dict())
    cases.append(_case("claim_roundtrip", claim_round.to_dict(),
                       claims[0].to_dict()))
    evidence_round = EvidenceItem.from_dict(bundle.evidence[0].to_dict())
    cases.append(_case("evidence_roundtrip", evidence_round.to_dict(),
                       bundle.evidence[0].to_dict()))
    decision_round = ConfirmationDecision.from_dict(
        bundle.decisions[0].to_dict())
    cases.append(_case("decision_roundtrip", decision_round.to_dict(),
                       bundle.decisions[0].to_dict()))
    verdict_round = ClaimVerdict.from_dict(verdict_index["AC02"].to_dict())
    cases.append(_case("verdict_roundtrip", verdict_round.to_dict(),
                       verdict_index["AC02"].to_dict()))
    gate_round = GateDecision.from_dict(bundle.gate.to_dict())
    cases.append(_case("gate_roundtrip", gate_round.to_dict(),
                       bundle.gate.to_dict()))
    summary_round = ApprovalSummary.from_dict(summary.to_dict())
    cases.append(_case("summary_roundtrip", summary_round.to_dict(),
                       summary.to_dict()))
    ledger_round = LedgerEntry.from_dict(bundle.ledger[0].to_dict())
    cases.append(_case("ledger_roundtrip", ledger_round.to_dict(),
                       bundle.ledger[0].to_dict()))
    action_round = PendingAction.from_dict(bundle.actions[0].to_dict())
    cases.append(_case("action_roundtrip", action_round.to_dict(),
                       bundle.actions[0].to_dict()))
    bundle_round = ApprovalBundle.from_dict(bundle.to_dict())
    cases.append(_case("bundle_roundtrip_summary",
                       bundle_round.summary.to_dict(), summary.to_dict()))
    cases.append(_case("bundle_roundtrip_verdicts",
                       [item.to_dict() for item in bundle_round.verdicts],
                       [item.to_dict() for item in bundle.verdicts]))

    # --- L. 渲染产物核对（离线，不写文件） ---
    upstream_stub = {"available": False,
                     "reason": "离线自测不读取上游产物"}
    probe_ctx = _RenderProbe()
    md = render_approval_md(bundle, upstream_stub, probe_ctx)
    cases.append(_case("md_sections_complete",
                       all(f"## {index}. {title}" in md
                           for index, title in enumerate(DOC_SECTIONS, 1)),
                       True))
    cases.append(_case("md_lists_released_ids",
                       all(item.claim_id in md for item in bundle.released()),
                       True))
    cases.append(_case("md_lists_excluded_ids",
                       all(item.claim_id in md for item in bundle.excluded()),
                       True))
    cases.append(_case("md_no_empty_heading", "## \n" not in md, True))
    decision_rows = render_decision_rows(bundle)
    cases.append(_case("decision_rows_count", len(decision_rows), 10))
    cases.append(_case("decision_rows_fields",
                       set(DECISION_FIELDS) <= set(decision_rows[0]), True))
    main_payload = render_main_payload(bundle, upstream_stub, probe_ctx,
                                       {ARTIFACT_DECISIONS: "0" * 64})
    required = ("step", "slug", "claims", "evidence", "decisions", "verdicts",
                "gate", "summary", "ledger", "violations", "actions",
                "ledger_check", "replay_check", "recompute_check",
                "artifact_hashes", "data_origins", "requires_human")
    cases.append(_case("main_payload_schema",
                       all(key in main_payload for key in required), True))
    pending_out = render_pending_payload(bundle)
    cases.append(_case("pending_payload_actions",
                       pending_out["action_total"], 7))
    cases.append(_case("pending_payload_excluded",
                       len(pending_out["excluded_claim_ids"]), 7))
    selftest_payload = render_self_test_payload(cases[:])
    cases.append(_case("self_test_payload_total",
                       selftest_payload["total"] >= 40, True))
    return cases


# ---------------------------------------------------------------------------
# 15. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step080(Step):
    """080 discussion_approval：导师逐条确认主张强度与证据强度是否匹配。"""

    SPEC_NUM = 80  # 与 steps_data.py 的 num=80 对应（审计按字面量校验）
    requires_human = True
    description = ("把导师逐条确认记录转成可审计的状态表：每条主张只允许一条"
                   "当前轮决定，批准项的强度不得超过其证据可支撑上限，"
                   "未确认、被驳回、需返修与强度超证据的主张全部进入"
                   "「不进投稿稿」清单并生成待办，确认台账以哈希链防改写")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: ApprovalBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.probes: dict[str, Any] = {}
        self.artifact_hashes: dict[str, str] = {}

    def _load(self) -> None:
        """装载输入并完成全部真实计算；上游 079 只做交叉核对，缺失不算失败。"""
        self.payload, self.config = load_input(self.ctx)
        self.bundle = plan_approval(self.payload, config=self.config,
                                    run_ts=io.utc_now_iso())
        self.upstream = collect_upstream(self.ctx, self.bundle.claims)
        self.bundle.upstream_check = dict(self.upstream)
        apply_upstream_check(self.bundle, self.upstream)
        self.bundle.summary = compute_summary(
            self.bundle.claims, self.bundle.evidence, self.bundle.decisions,
            self.bundle.approvers, self.bundle.verdicts, self.bundle.gate,
            self.bundle.ledger, self.bundle.actions, self.bundle.violations,
            self.config)
        self.cases = self_test()
        self.probes = run_detector_probes(self.payload, self.config,
                                          self.bundle.run_ts)

    def _write(self) -> list[Any]:
        """写出主 Markdown 与结构化产物；哈希在主产物中登记。"""
        assert self.bundle is not None
        store = self.store
        report = render_approval_md(self.bundle, self.upstream, self.ctx)
        decision_rows = render_decision_rows(self.bundle)
        ledger_rows = render_ledger_rows(self.bundle)
        pending_payload = render_pending_payload(self.bundle)
        path_md = store.write_text(ARTIFACT_MD, report)
        path_csv = store.write_csv(ARTIFACT_DECISIONS, decision_rows,
                                   fieldnames=list(DECISION_FIELDS))
        path_ledger = store.write_jsonl(ARTIFACT_LEDGER, ledger_rows)
        path_pending = store.write_json(ARTIFACT_PENDING, pending_payload)
        hashes = {
            ARTIFACT_MD: io.sha256_file(path_md),
            ARTIFACT_DECISIONS: io.sha256_file(path_csv),
            ARTIFACT_LEDGER: io.sha256_file(path_ledger),
            ARTIFACT_PENDING: io.sha256_file(path_pending),
        }
        self.artifact_hashes = dict(hashes)
        path_record = store.write_json(
            ARTIFACT_RECORD,
            render_main_payload(self.bundle, self.upstream, self.ctx, hashes))
        hashes[ARTIFACT_RECORD] = io.sha256_file(path_record)
        path_self = store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.cases))
        hashes[ARTIFACT_SELFTEST] = io.sha256_file(path_self)
        path_verification = store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.bundle, self.upstream,
                                        self.cases, self.probes, hashes))
        self.artifact_hashes = dict(hashes)
        return [path_md, path_record, path_csv, path_ledger, path_pending,
                path_self, path_verification]

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstreams=list(DEFAULT_UPSTREAM_TARGETS),
                       requires_human=True)
        self._load()
        written = self._write()
        assert self.bundle is not None
        summary = self.bundle.summary
        return self.ctx.result(
            artifacts=written,
            metrics={
                "claim_total": summary.claim_total,
                "evidence_total": summary.evidence_total,
                "decision_total": summary.decision_total,
                "current_decisions": summary.current_decisions,
                "matched_total": summary.matched_total,
                "above_evidence_total": summary.above_evidence_total,
                "rejected_total": summary.rejected_total,
                "needs_revision_total": summary.needs_revision_total,
                "pending_total": summary.pending_total,
                "conflict_total": summary.conflict_total,
                "invalid_total": summary.invalid_total,
                "includable_total": summary.includable_total,
                "excluded_total": summary.excluded_total,
                "coverage_ratio": round(summary.coverage_ratio, 6),
                "match_ratio": round(summary.match_ratio, 6),
                "release_ratio": round(summary.release_ratio, 6),
                "gate_state": summary.gate_state,
                "ledger_length": summary.ledger_length,
                "ledger_ok": self.bundle.ledger_check.get("ok", False),
                "replay_ok": self.bundle.replay_check.get("ok", False),
                "recompute_ok": self.bundle.recompute_check.get("ok", False),
                "blocking_count": summary.blocking_count,
                "warning_count": summary.warning_count,
                "action_total": summary.action_total,
                "probe_count": self.probes.get("probe_count", 0),
                "probes_all_fired": self.probes.get("all_fired", False),
                "upstream_available": bool(self.upstream.get("available")),
                "upstream_cross_checked": bool(
                    self.upstream.get("cross_checked")),
                "self_test_passed": sum(1 for item in self.cases
                                        if item["passed"]),
                "self_test_total": len(self.cases),
                "requires_human_review": True,
                "data_origin": ("SYNTHETIC_SELFTEST"
                                if self.bundle.synthetic
                                else "RESEARCHER_INPUT"),
            },
            note=("导师逐条确认记录由录入材料提供，程序只做上限复算、状态机闭环、"
                  "台账哈希链与独立重算；缺记录如实标记待确认，不自动放行；"
                  "只有「已批准且强度不超过证据上限」的主张进入放行清单"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main = self.store.read_json(ARTIFACT_RECORD)
        md = self.store.read_text(ARTIFACT_MD)
        decision_rows = io.read_csv(self.store.resolve(ARTIFACT_DECISIONS))
        ledger_rows = io.read_jsonl(self.store.resolve(ARTIFACT_LEDGER))
        pending_payload = self.store.read_json(ARTIFACT_PENDING)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        selftest_payload = self.store.read_json(ARTIFACT_SELFTEST)

        config = dict(main.get("config", {}))
        claims = [ClaimItem.from_dict(row)
                  for row in main.get("claims", [])]
        evidence = [EvidenceItem.from_dict(row)
                    for row in main.get("evidence", [])]
        decisions = [ConfirmationDecision.from_dict(row)
                     for row in main.get("decisions", [])]
        verdicts = [ClaimVerdict.from_dict(row)
                    for row in main.get("verdicts", [])]
        stored_gate = GateDecision.from_dict(main.get("gate", {}))
        stored_summary = ApprovalSummary.from_dict(main.get("summary", {}))
        violations = [Violation.from_dict(row)
                      for row in main.get("violations", [])]
        actions = [PendingAction.from_dict(row)
                   for row in main.get("actions", [])]
        evidence_index = index_by(evidence, "evidence_id")

        # 1. 主产物结构完整
        required_keys = (
            "step", "slug", "requires_human", "grade_scale", "config",
            "session", "approvers", "claims", "evidence", "decisions",
            "verdicts", "gate", "summary", "ledger", "violations", "actions",
            "ledger_check", "replay_check", "recompute_check", "upstream",
            "artifact_hashes", "data_origins")
        schema_ok = (
            all(key in main for key in required_keys)
            and int(main.get("step", -1)) == STEP_NUM
            and len(verdicts) == len(claims)
            and len(main.get("ledger", [])) == len(decisions)
            and len(decision_rows) == len(claims))
        checks.append(Check(
            "main_artifact_schema_complete",
            schema_ok,
            f"主产物含 {sum(1 for k in required_keys if k in main)}"
            f"/{len(required_keys)} 个必需字段；主张 {len(claims)} 条、"
            f"证据 {len(evidence)} 项、决定 {len(decisions)} 条、"
            f"状态表 {len(verdicts)} 条、台账 {len(main.get('ledger', []))} 条",
            ARTIFACT_RECORD))

        # 2. 等级口径公开且有序
        scale = dict(main.get("grade_scale", {}))
        scale_ok = (
            scale.get("order") == list(GRADE_ORDER)
            and scale.get("rank") == {g: GRADE_RANK[g] for g in GRADE_ORDER}
            and scale.get("strongest") == STRONGEST_GRADE
            and scale.get("weakest") == WEAKEST_GRADE
            and "最小值" in str(scale.get("ceiling_rule", ""))
            and "rank" in str(scale.get("approval_rule", "")))
        checks.append(Check(
            "grade_scale_declared",
            scale_ok,
            f"公开等级序 {scale.get('order')}、秩 {scale.get('rank')}，"
            f"上限规则与批准规则均已声明",
            ARTIFACT_RECORD))

        # 3. 人工闸门如实声明（类属性 + 产物 + 正文三处一致）
        human_ok = (
            bool(self.requires_human)
            and bool(main.get("requires_human"))
            and bool(pending_payload.get("requires_human"))
            and "requires_human=True" in md
            and "人工闸门" in md
            and f"## {len(DOC_SECTIONS)}. {DOC_SECTIONS[-1]}" in md)
        checks.append(Check(
            "human_gate_declared",
            human_ok,
            f"类属性 requires_human={self.requires_human}；主产物与待办产物"
            f"均声明 requires_human；正文含人工职责声明章节",
            ARTIFACT_MD))

        # 4. 状态计数与状态表现场复算
        counts = {status: 0 for status in VERDICT_STATUSES}
        for item in verdicts:
            counts[item.status] = counts.get(item.status, 0) + 1
        counts_ok = (
            counts == stored_summary.status_counts
            and sum(counts.values()) == len(claims)
            and int(stored_summary.claim_total) == len(claims))
        checks.append(Check(
            "verdict_status_counts_recomputed",
            counts_ok,
            f"从 {len(verdicts)} 条状态表现场复算状态计数 {counts}，"
            f"与存储总账一致={counts == stored_summary.status_counts}",
            ARTIFACT_RECORD))

        # 5. 每条主张最多一条当前决定，缺记录/冲突显式标记
        ids = [item.decision_id for item in verdicts if item.decision_id]
        conflict_ids = [item.claim_id for item in verdicts
                        if item.status == STATUS_CONFLICT]
        pending_ids = [item.claim_id for item in verdicts
                       if item.status == STATUS_PENDING]
        single_ok = (
            len(ids) == len(set(ids))
            and len(ids) + len(conflict_ids) + len(pending_ids) == len(claims)
            and all(not item.decision_id for item in verdicts
                    if item.status in (STATUS_CONFLICT, STATUS_PENDING))
            and len(conflict_ids) == int(stored_summary.conflict_total))
        checks.append(Check(
            "single_decision_per_claim",
            single_ok,
            f"带决定编号的主张 {len(ids)} 条且编号互不重复；冲突 "
            f"{len(conflict_ids)} 条、待确认 {len(pending_ids)} 条，"
            f"合计等于主张总数 {len(claims)}",
            ARTIFACT_DECISIONS))

        # 6. 批准强度不超过证据上限（核心验收）
        released = [item for item in verdicts if item.included]
        over_ok = True
        over_detail: list[str] = []
        for item in released:
            claim_rank = grade_rank(item.claim_grade)
            ceiling_rank = grade_rank(item.evidence_ceiling)
            if claim_rank is None or ceiling_rank is None \
                    or claim_rank > ceiling_rank:
                over_ok = False
                over_detail.append(item.claim_id)
        above = [item for item in verdicts
                 if item.status == STATUS_ABOVE_EVIDENCE]
        above_ok = all(item.strength_margin < 0 and not item.included
                       for item in above)
        matched_margins = [item.strength_margin for item in verdicts
                           if item.status == STATUS_MATCHED]
        margin_ok = all(value >= 0 for value in matched_margins)
        strength_ok = (
            bool(verdicts) and over_ok and above_ok and margin_ok
            and len(above) == int(stored_summary.above_evidence_total)
            and len(released) == int(stored_summary.includable_total))
        checks.append(Check(
            "approved_strength_within_evidence",
            strength_ok,
            f"放行 {len(released)} 条全部满足强度秩 <= 证据上限秩="
            f"{over_ok}；批准超证据 {len(above)} 条余量均为负={above_ok}；"
            f"匹配项余量非负={margin_ok}"
            + (f"；异常 {over_detail}" if over_detail else ""),
            ARTIFACT_DECISIONS))

        # 7. 未匹配项在正文显式列名并标注"不进投稿稿"
        excluded = [item for item in verdicts if not item.included]
        excluded_missing = [item.claim_id for item in excluded
                            if item.claim_id not in md
                            or (item.exclusion_code
                                and item.exclusion_code not in md)]
        excluded_ok = (
            len(excluded) == int(stored_summary.excluded_total)
            and not excluded_missing
            and f"## 4. {DOC_SECTIONS[3]}" in md
            and "不进入投稿稿" in md)
        checks.append(Check(
            "excluded_claims_listed_in_report",
            excluded_ok,
            f"{len(excluded)} 条未放行主张全部在正文排除清单中列名并带原因代码="
            f"{not excluded_missing}"
            + (f"；缺 {excluded_missing}" if excluded_missing else ""),
            ARTIFACT_MD))

        # 8. 放行清单与状态表一致且写在正文
        included_missing = [item.claim_id for item in released
                            if item.claim_id not in md]
        included_ok = (
            bool(released)
            and not included_missing
            and f"## 5. {DOC_SECTIONS[4]}" in md
            and stored_gate.manuscript_claim_ids
            == [item.claim_id for item in released])
        checks.append(Check(
            "released_claims_listed_in_report",
            included_ok,
            f"{len(released)} 条放行主张全部出现在正文放行清单="
            f"{not included_missing}；门禁放行清单与状态表一致="
            f"{stored_gate.manuscript_claim_ids == [i.claim_id for i in released]}",
            ARTIFACT_MD))

        # 9. 待确认项绝不进入放行清单
        pending_safe = (
            not (set(pending_ids) & set(stored_gate.manuscript_claim_ids))
            and set(stored_gate.manuscript_claim_ids)
            == {item.claim_id for item in released}
            and all(not item.included for item in verdicts
                    if item.status == STATUS_PENDING))
        checks.append(Check(
            "unconfirmed_claims_never_released",
            pending_safe,
            f"待确认 {len(pending_ids)} 条与放行清单交集为空="
            f"{not (set(pending_ids) & set(stored_gate.manuscript_claim_ids))}",
            ARTIFACT_RECORD))

        # 10. CSV 与 JSON 状态表逐条一致
        csv_ok = len(decision_rows) == len(verdicts) and all(
            row.get("claim_id", "") == item.claim_id
            and row.get("claim_grade", "") == item.claim_grade
            and row.get("evidence_ceiling", "") == item.evidence_ceiling
            and row.get("status", "") == item.status
            and row.get("decision_id", "") == item.decision_id
            and row.get("included_in_manuscript", "")
            == str(int(item.included))
            for row, item in zip(decision_rows, verdicts))
        checks.append(Check(
            "decision_csv_matches_json",
            csv_ok,
            f"逐条状态表 {len(decision_rows)} 行与 JSON 状态表字段一致={csv_ok}",
            ARTIFACT_DECISIONS))

        # 11. 确认台账哈希链可复算
        genesis = str(main.get("ledger_check", {}).get("genesis", ""))
        chain = verify_ledger(ledger_rows, genesis)
        chain_ok = (
            chain["ok"]
            and chain["length"] == len(ledger_rows) == len(decisions)
            and chain["head"] == main.get("ledger_check", {}).get("head")
            and int(stored_summary.ledger_length) == len(ledger_rows))
        checks.append(Check(
            "confirmation_ledger_chain_recomputable",
            chain_ok,
            f"台账 {chain['length']} 条逐条复算通过={chain['ok']}，"
            f"链头一致={chain['head'] == main.get('ledger_check', {}).get('head')}，"
            f"哈希差异 {len(chain['mismatches'])} 项",
            ARTIFACT_LEDGER))

        # 12. 台账重放与状态表一致（现场重算，不只看存储结果）
        fresh_replay = check_replay(verdicts, decisions, config)
        replay_ok = (
            fresh_replay.get("ok") is True
            and bool(main.get("replay_check", {}).get("ok"))
            and fresh_replay.get("conflict_claims")
            == main.get("replay_check", {}).get("conflict_claims"))
        checks.append(Check(
            "ledger_replay_matches_verdicts",
            replay_ok,
            f"从 {len(decisions)} 条决定重放第 {fresh_replay.get('round')} 轮："
            f"差异 {len(fresh_replay.get('mismatches', []))} 项，"
            f"冲突主张 {fresh_replay.get('conflict_claims')}",
            ARTIFACT_LEDGER))

        # 13. 独立重算：用产物中的输入重跑完整判定
        replay_input = {
            "claims": [dict(item) for item in main.get("claims", [])],
            "evidence": [dict(item) for item in main.get("evidence", [])],
            "decisions": [dict(item) for item in main.get("decisions", [])],
            "approvers": [dict(item) for item in main.get("approvers", [])],
            "session": dict(main.get("session", {})),
            "config": dict(config),
            "synthetic": bool(main.get("synthetic")),
            "notice": str(main.get("notice", "")),
            "approval_round": int(main.get("approval_round", 1)),
        }
        try:
            fresh = plan_approval(replay_input, config=config,
                                  run_ts=str(main.get("run_ts", "")),
                                  with_recompute=False)
            fresh_ok = (
                [item.to_dict() for item in fresh.verdicts]
                == [item.to_dict() for item in verdicts]
                and fresh.gate.to_dict() == stored_gate.to_dict()
                and fresh.ledger_head()
                == main.get("ledger_check", {}).get("head"))
            fresh_detail = (f"重算 {len(fresh.verdicts)} 条状态，"
                            f"门禁 {fresh.gate.state}，"
                            f"链头一致="
                            f"{fresh.ledger_head() == main.get('ledger_check', {}).get('head')}")
        except (ApprovalInputError, ValueError, GradeScaleError) as exc:
            fresh_ok = False
            fresh_detail = f"重算失败：{type(exc).__name__}: {exc}"
        stored_recompute = dict(main.get("recompute_check", {}))
        recompute_ok = (
            fresh_ok
            and bool(stored_recompute.get("ok"))
            and int(stored_recompute.get("checked_claims", -1)) == len(claims)
            and int(stored_recompute.get("checked_decisions", -1))
            == len(decisions))
        checks.append(Check(
            "independent_recompute_passed",
            recompute_ok,
            f"{fresh_detail}；存储的重算记录核对 "
            f"{stored_recompute.get('checked_claims')} 条主张、"
            f"{stored_recompute.get('checked_decisions')} 条决定",
            ARTIFACT_RECORD))

        # 14. 破坏性探针全部触发
        probes = dict(verification.get("detector_probes", {}))
        probe_list = probes.get("probes", [])
        probes_ok = (
            int(probes.get("probe_count", 0)) >= 9
            and int(probes.get("fired_count", -1)) == len(probe_list)
            and bool(probes.get("all_fired"))
            and all(item.get("fired") is True for item in probe_list))
        checks.append(Check(
            "detector_probes_all_fired",
            probes_ok,
            f"破坏性探针 {probes.get('fired_count')}/"
            f"{probes.get('probe_count')} 触发（重复决定/缺决定/超证据/"
            f"证据引用/缺理由/非法决定词/未知主张/早于开审/未登记确认人）",
            ARTIFACT_VERIFICATION))

        # 15. 总账由产物记录现场复算
        fresh_summary = compute_summary(
            claims, evidence, decisions, main.get("approvers", []), verdicts,
            stored_gate, [LedgerEntry.from_dict(row) for row in ledger_rows],
            actions, violations, config)
        summary_ok = (
            fresh_summary.status_counts == stored_summary.status_counts
            and fresh_summary.matched_total == stored_summary.matched_total
            and fresh_summary.above_evidence_total
            == stored_summary.above_evidence_total
            and fresh_summary.includable_total
            == stored_summary.includable_total
            and fresh_summary.excluded_total
            == stored_summary.excluded_total
            and abs(fresh_summary.coverage_ratio
                    - stored_summary.coverage_ratio) < 1e-12
            and abs(fresh_summary.release_ratio
                    - stored_summary.release_ratio) < 1e-12
            and bool(fresh_summary.accounted) == bool(stored_summary.accounted))
        checks.append(Check(
            "summary_recomputed",
            summary_ok,
            f"从产物重算总账：放行 {fresh_summary.includable_total}、"
            f"排除 {fresh_summary.excluded_total}、覆盖率 "
            f"{fmt_number(fresh_summary.coverage_ratio)}，与存储一致={summary_ok}",
            ARTIFACT_RECORD))

        # 16. 门禁状态由状态表现场复算
        fresh_gate = compute_gate(verdicts, config)
        gate_ok = (
            fresh_gate.to_dict() == stored_gate.to_dict()
            and fresh_gate.state in GATE_STATES
            and bool(fresh_gate.blocking_reasons))
        checks.append(Check(
            "gate_state_recomputed",
            gate_ok,
            f"现场复算门禁 {fresh_gate.state}"
            f"（{GATE_LABELS.get(fresh_gate.state, '')}），"
            f"与存储门禁一致={fresh_gate.to_dict() == stored_gate.to_dict()}",
            ARTIFACT_RECORD))

        # 17. 待办行动项覆盖且只覆盖未放行项
        action_claims = [item.claim_id for item in actions]
        excluded_ids = [item.claim_id for item in verdicts if not item.included]
        actions_ok = (
            sorted(action_claims) == sorted(excluded_ids)
            and len(actions) == int(stored_summary.action_total)
            and int(pending_payload.get("action_total", -1)) == len(actions)
            and sorted(pending_payload.get("excluded_claim_ids", []))
            == sorted(excluded_ids)
            and all(item.owner and item.action in ACTION_LABELS
                    for item in actions))
        checks.append(Check(
            "actions_cover_every_unreleased_claim",
            actions_ok,
            f"{len(actions)} 条行动项与 {len(excluded_ids)} 条未放行主张一一对应，"
            f"责任人与动作类型均已登记={actions_ok}",
            ARTIFACT_PENDING))

        # 18. 数据血缘与上游交叉核对如实登记
        upstream = dict(main.get("upstream", {}))
        origins = list(main.get("data_origins", []))
        input_origins = [item for item in origins
                         if str(item.get("name", "")) == INPUT_NAME]
        lineage_ok = (
            isinstance(upstream.get("available"), bool)
            and bool(str(upstream.get("reason", "")))
            and str(upstream.get("step", 0)) == "79"
            and bool(input_origins)
            and all(is_sha256_hex(str(item.get("sha256", "")))
                    for item in input_origins)
            and "上游 079" in md
            and str(main.get("data_origin", ""))
            == ("SYNTHETIC_SELFTEST" if main.get("synthetic")
                else "RESEARCHER_INPUT"))
        checks.append(Check(
            "upstream_lineage_honest",
            lineage_ok,
            f"上游 079 可用={upstream.get('available')}，"
            f"交叉核对主张 {len(upstream.get('overlap_claim_ids', []))} 条，"
            f"强度不一致 {len(upstream.get('grade_mismatches', []))} 条；"
            f"输入材料血缘 {len(input_origins)} 条且哈希合法",
            ARTIFACT_RECORD))

        # 19. 主产物登记的产物哈希与磁盘字节一致
        hashes = dict(main.get("artifact_hashes", {}))
        hash_ok = bool(hashes) and all(
            self.store.resolve(name).is_file()
            and io.sha256_file(self.store.resolve(name)) == digest
            for name, digest in hashes.items())
        checks.append(Check(
            "artifact_hashes_match_files",
            hash_ok,
            f"主产物登记 {len(hashes)} 个配套产物哈希，"
            f"全部与磁盘字节一致={hash_ok}",
            ARTIFACT_RECORD))

        # 20. 每条台账记录都带确认人与可解析时间戳
        identity_ok = bool(ledger_rows) and all(
            str(row.get("confirmer", "")).strip()
            and parse_iso_datetime(row.get("confirmed_at")) is not None
            and str(row.get("decision", "")) in DECISION_KINDS
            and is_sha256_hex(str(row.get("rationale_sha256", "")))
            for row in ledger_rows)
        checks.append(Check(
            "ledger_entries_carry_identity_and_time",
            identity_ok,
            f"{len(ledger_rows)} 条台账记录均带确认人、可解析时间戳、"
            f"受控决定词与理由摘要哈希",
            ARTIFACT_LEDGER))

        # 21. 阻断级缺陷全部显式列出（不隐瞒、不美化）
        blocking = [item for item in violations
                    if item.severity == SEVERITY_BLOCKING]
        blocking_missing = [item.code for item in blocking
                            if item.code not in md]
        blocking_ok = (
            len(blocking) == int(stored_summary.blocking_count)
            and int(verification.get("blocking_count", -1)) == len(blocking)
            and not blocking_missing
            and (not blocking or "阻断级缺陷" in md))
        checks.append(Check(
            "blocking_defects_enumerated",
            blocking_ok,
            f"阻断级缺陷 {len(blocking)} 条、提醒级 "
            f"{len([i for i in violations if i.severity == SEVERITY_WARNING])}"
            f" 条，全部在正文与核验记录中登记；未登记代码 {blocking_missing}",
            ARTIFACT_VERIFICATION))

        # 22. 证据上限由证据库现场复算
        ceiling_ok = True
        ceiling_detail: list[str] = []
        for verdict in verdicts:
            claim = next((item for item in claims
                          if normalize_token(item.claim_id)
                          == normalize_token(verdict.claim_id)), None)
            if claim is None:
                ceiling_ok = False
                ceiling_detail.append(f"{verdict.claim_id}: 状态表中出现未知主张")
                continue
            fresh_ceiling, _missing, _invalid = evidence_ceiling(
                claim, evidence_index)
            if fresh_ceiling != verdict.evidence_ceiling:
                ceiling_ok = False
                ceiling_detail.append(
                    f"{verdict.claim_id}: {verdict.evidence_ceiling}"
                    f" != {fresh_ceiling}")
        checks.append(Check(
            "evidence_ceiling_recomputed",
            ceiling_ok,
            f"{len(verdicts)} 条主张的证据上限全部由证据库复算一致="
            f"{ceiling_ok}"
            + (f"；异常 {ceiling_detail[:3]}" if ceiling_detail else ""),
            ARTIFACT_RECORD))

        # 23. 轮次口径：本轮决定 + 历史决定 = 台账总数
        round_no = int(config.get("approval_round", 1))
        current = sum(1 for item in decisions if int(item.round_no) == round_no)
        superseded = len(decisions) - current
        round_ok = (
            current == int(stored_summary.current_decisions)
            and superseded == int(stored_summary.superseded_decisions)
            and current + superseded == len(ledger_rows)
            == int(stored_summary.decision_total))
        checks.append(Check(
            "decision_round_scope_closed",
            round_ok,
            f"第 {round_no} 轮决定 {current} 条、历史 {superseded} 条，"
            f"合计等于台账 {len(ledger_rows)} 条",
            ARTIFACT_RECORD))

        # 24. 内嵌自测
        selftest_ok = (
            bool(selftest_payload.get("cases"))
            and int(selftest_payload.get("total", 0)) >= 40
            and int(selftest_payload.get("passed", -1))
            == int(selftest_payload.get("total", -2))
            and all(item.get("passed")
                    for item in selftest_payload.get("cases", [])))
        checks.append(Check(
            "module_self_test_all_passed",
            selftest_ok,
            f"内嵌自测 {selftest_payload.get('passed')}/"
            f"{selftest_payload.get('total')} 通过（要求 >= 40）",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step080


# ---------------------------------------------------------------------------
# 16. 命令行入口：独立自测与单步运行
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """支持 --self-test / --selftest / --list-tests 三个离线入口。"""
    parser = argparse.ArgumentParser(
        description="步骤 080 discussion_approval：导师逐条确认主张-证据匹配")
    parser.add_argument("--self-test", "--selftest", dest="self_test",
                        action="store_true",
                        help="运行内嵌确定性自测（不读写任何产物）")
    parser.add_argument("--list-tests", dest="list_tests",
                        action="store_true",
                        help="列出全部自测用例名称")
    parser.add_argument("--run", dest="run_step", action="store_true",
                        help="在 selftest 模式下执行整步并写出产物")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.list_tests:
        for index, item in enumerate(self_test(), 1):
            print(f"{index:03d} {item['name']} -> "
                  f"{'PASS' if item['passed'] else 'FAIL'}")
        return 0

    if args.self_test:
        cases = self_test()
        passed = sum(1 for item in cases if item["passed"])
        for item in cases:
            if not item["passed"]:
                print(f"[FAIL] {item['name']}: actual={item['actual']!r} "
                      f"expected={item['expected']!r}")
        print(f"self_test {passed}/{len(cases)} passed")
        return 0 if passed == len(cases) else 1

    if args.run_step:
        from research_agent.core import context_for
        result = STEP_CLASS(context_for(STEP_NUM, mode="selftest")).execute()
        print(f"step {STEP_NUM}: passed={result.passed} "
              f"checks={len(result.checks)} artifacts={len(result.artifacts)} "
              f"error={result.error or 'none'}")
        for check in result.checks:
            if not check.passed:
                print(f"[FAIL] {check.name}: {check.detail}")
        return 0 if result.passed else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    _sys.exit(main(_sys.argv[1:]))
