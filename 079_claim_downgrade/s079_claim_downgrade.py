# -*- coding: utf-8 -*-
"""步骤 079/100 · claim_downgrade（按红队意见降级过强主张，补不确定性）。

规格唯一来源：项目根 steps_data.py 的 num=79 记录，本模块不另写一套规格。
    职责  : 按红队意见降级过强主张，补不确定性
    输入  : 078（红队意见清单）
    输出  : 修订稿 + 降级记录
    产物  : outputs/079_downgrade_log.json
    验收  : 每条降级有前后对照；E 级变化在 Claim 记录中留痕
    技能  : A7（主张分级）+ K9（主张强度匹配）

本模块把「按意见降级主张」转成可审计、可复算的状态变更计算，真实完成的工作：

    1. 有序等级模型：主张强度落在 A > B > C > D > E 五个有序等级上（A 最强、
       E 最弱）。等级是方法学枚举，用来描述"这句话主张到哪一层关系"，不是对
       研究价值的评价；等级标签不参与判定，判定只依赖秩。
    2. 逐条执行降级：输入每条红队意见带主张编号、原级别、建议级别、意见类型
       与理由。程序按输入顺序逐条处理，并对同一主张的多次意见做顺序累积
       （后一条的"原级别"必须等于前一条执行后的当前级别，否则登记为等级漂移）。
    3. 反向升级硬拦截：`apply_grade_change()` 要求新级别秩不超过原级别秩，
       一旦建议级别更强立即抛 `UpgradeAttemptError`；分析层捕获后写成阻断记录，
       既保留"程序会拒绝"的事实，也让整批材料可被审计而不是静默跳过。
    4. 前后对照：每条真正执行的降级都生成一条记录，含降级前后等级、降级前后
       表述原文、降档数、理由、来源意见编号、文本相似度、编辑距离与不确定性
       措辞增量。修订表述只能来自输入（作者已改写好的句子），程序不代写句子，
       缺修订表述、修订表述与原文相同、修订表述过短都会被阻断。
    5. E 级留痕：当级别变化跨到最弱级 E 时，在对应 Claim 记录里追加一条
       `E_GRADE_TRACE` 留痕条目，含时间戳、前级、后级、理由、来源意见编号与
       变更日志序号；留痕条目与变更日志、降级记录三方用序号互相对齐。
    6. 追加式变更日志：每次级别变化向日志追加一条带前驱哈希的记录，形成
       SHA-256 哈希链；日志支持"重放"——从降级前状态按日志逐条重放，必须
       精确重建降级后的等级与文本摘要，用来说明日志没有漏记也没有被改写。
    7. 三份独立核验：变更日志链逐条复算；用同一份输入与同一批次时间戳重跑
       完整降级计算，逐字段比对记录、总账、链头与违规清单；再做八个"故意
       破坏"探针（建议升级 / 缺理由 / 原级别漂移 / 修订表述与原文相同 /
       缺修订表述 / 主张编号未知 / 等级非法 / 证据不支持却未降到 E），
       证明拦截器确实会触发，而不是恒返回放行。
    8. 多格式产物：主产物降级记录 JSON（含口径、前后对照、E 级留痕、变更日志、
       总账、核验、血缘与产物哈希）+ 修订稿 Markdown + 前后对照 CSV +
       追加式变更日志 JSONL + 降级后 Claim 记录 JSON + 自测记录 + 核验记录。

它明确不做、也绝不伪装做的事：
    * 不替作者改写论文句子：修订表述必须由输入给出，程序只做级别的可审计变更；
    * 不判断研究本身是否成立，只执行"红队建议的强度下调"并核对材料完整性；
    * 不把"降级记录生成完毕"说成"讨论已通过导师确认"；确认属于第 080 步；
    * 不在代码正文里写死任何研究结论、方向名、p 值、样本量或效应量；
    * 不把合成自检材料当科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把缺失的上游步骤（078）当作失败：可用则纳入交叉核对，不可用如实记因；
    * 不读取编号不小于本步的步骤产物，也不写任何别的步骤目录；
    * 缺输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 079_claim_downgrade/s079_claim_downgrade.py --self-test
    python 079_claim_downgrade/s079_claim_downgrade.py --selftest
    python -m research_agent run 079 --selftest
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
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（079_claim_downgrade/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
# 缺输入一律由框架抛 EvidenceError；此处只是保持与其他步骤一致的导入契约。
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的枚举（方法学阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 79
SLUG = "claim_downgrade"

INPUT_NAME = "079_input"

ARTIFACT_MAIN = "079_downgrade_log.json"
ARTIFACT_MANUSCRIPT = "079_revised_manuscript.md"
ARTIFACT_COMPARE = "079_before_after.csv"
ARTIFACT_CHANGELOG = "079_claim_change_log.jsonl"
ARTIFACT_CLAIMS = "079_claims_after.json"
ARTIFACT_SELFTEST = "079_self_test.json"
ARTIFACT_VERIFICATION = "079_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 主张强度等级：A 最强、E 最弱。顺序元组本身就是等级序，秩由位置决定。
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
    "a": "A", "grade_a": "A", "gradea": "A", "level_a": "A", "leveLa": "A",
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

# 红队意见类型（与 078 的问题分类对齐，并补充"缺不确定性"与"措辞"两类）。
COMMENT_OVERSTATED = "overstated"
COMMENT_UNSUPPORTED = "evidence_unsupported"
COMMENT_UNCERTAINTY = "uncertainty_missing"
COMMENT_EXTRAPOLATION = "extrapolation"
COMMENT_WORDING = "wording"
COMMENT_TYPES = (
    COMMENT_OVERSTATED,
    COMMENT_UNSUPPORTED,
    COMMENT_UNCERTAINTY,
    COMMENT_EXTRAPOLATION,
    COMMENT_WORDING,
)
COMMENT_TYPE_LABELS = {
    COMMENT_OVERSTATED: "表述过强",
    COMMENT_UNSUPPORTED: "证据不支持",
    COMMENT_UNCERTAINTY: "缺不确定性",
    COMMENT_EXTRAPOLATION: "外推过度",
    COMMENT_WORDING: "措辞绝对化",
}
COMMENT_TYPE_ORDER = {name: index for index, name in enumerate(COMMENT_TYPES)}

# 意见处理状态：每条意见都必须落到一个状态，不允许"没处理也没记录"。
STATUS_APPLIED = "applied"
STATUS_NO_CHANGE = "no_change"
STATUS_BLOCKED_UPGRADE = "blocked_upgrade"
STATUS_BLOCKED_INVALID = "blocked_invalid"
OUTCOME_STATUSES = (
    STATUS_APPLIED,
    STATUS_NO_CHANGE,
    STATUS_BLOCKED_UPGRADE,
    STATUS_BLOCKED_INVALID,
)
OUTCOME_STATUS_LABELS = {
    STATUS_APPLIED: "已执行降级",
    STATUS_NO_CHANGE: "级别未变",
    STATUS_BLOCKED_UPGRADE: "拒绝反向升级",
    STATUS_BLOCKED_INVALID: "材料不合规被阻断",
}
STATUS_ORDER = {name: index for index, name in enumerate(OUTCOME_STATUSES)}

SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_ORDER = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# 违规代码（机器可读；渲染、核验与验收都按代码核对）。
CODE_NO_CLAIMS = "NO_CLAIMS"
CODE_CLAIM_ID_INVALID = "CLAIM_ID_INVALID"
CODE_CLAIM_ID_DUPLICATE = "CLAIM_ID_DUPLICATE"
CODE_CLAIM_GRADE_INVALID = "CLAIM_GRADE_INVALID"
CODE_CLAIM_TEXT_EMPTY = "CLAIM_TEXT_EMPTY"
CODE_NO_COMMENTS = "NO_COMMENTS"
CODE_COMMENT_ID_INVALID = "COMMENT_ID_INVALID"
CODE_COMMENT_ID_DUPLICATE = "COMMENT_ID_DUPLICATE"
CODE_COMMENT_CLAIM_UNKNOWN = "COMMENT_CLAIM_UNKNOWN"
CODE_COMMENT_GRADE_INVALID = "COMMENT_GRADE_INVALID"
CODE_COMMENT_TYPE_UNKNOWN = "COMMENT_TYPE_UNKNOWN"
CODE_GRADE_DRIFT = "GRADE_DRIFT"
CODE_UPGRADE_BLOCKED = "UPGRADE_BLOCKED"
CODE_REASON_MISSING = "REASON_MISSING"
CODE_REVISED_TEXT_MISSING = "REVISED_TEXT_MISSING"
CODE_REVISED_TEXT_TOO_SHORT = "REVISED_TEXT_TOO_SHORT"
CODE_REVISED_TEXT_IDENTICAL = "REVISED_TEXT_IDENTICAL"
CODE_HEDGE_MISSING = "HEDGE_MARKER_MISSING"
CODE_POLICY_UNSUPPORTED_ABOVE_E = "POLICY_UNSUPPORTED_ABOVE_E"
CODE_CLAIM_UNUSED = "CLAIM_UNUSED"
CODE_COMMENT_DUPLICATE = "COMMENT_DUPLICATE"
CODE_TEXT_SHRUNK = "REVISED_TEXT_SHRUNK"

DEFAULT_CONFIG: dict[str, Any] = {
    "min_revised_chars": 6,
    "strict_original_grade": True,
    "allow_identical_revised_text": False,
    "require_hedge_marker": True,
    "hedge_required_at_or_below": "C",
    "duplicate_comment_jaccard": 0.95,
    "max_text_shrink_ratio": 0.5,
}

# 报告固定章节（顺序即编号）。
DOC_SECTIONS = (
    "口径与总览",
    "等级口径与前后分布",
    "降级前后对照表",
    "E级留痕清单",
    "未变更与受阻意见",
    "降级后修订稿正文",
    "不确定性与措辞核对",
    "复核与数据血缘",
)

# 不确定性措辞词表：仅用于"是否补了不确定性"的措辞核对，不参与等级判定。
HEDGE_MARKERS = (
    "可能", "提示", "尚不能", "不能排除", "尚未", "仅能", "不确定",
    "有待", "局限", "未验证", "范围内", "不能据此", "或许", "未必",
)

# 变更日志固定字段（扁平存储，便于 JSONL 读写与哈希复算）。
CHANGE_LOG_FIELDS = (
    "seq", "claim_id", "comment_id", "prev_grade", "new_grade",
    "prev_text_sha256", "new_text_sha256", "reason", "ts",
    "prev_hash", "entry_hash",
)

# 前后对照 CSV 的固定表头。
COMPARE_FIELDS = (
    "record_id", "comment_id", "claim_id", "before_grade", "after_grade",
    "drop_units", "before_text", "after_text", "reason", "comment_type",
    "similarity", "edit_distance", "normalized_edit_distance",
    "hedge_added", "e_grade_trace", "change_seq", "ts",
)

# Claim 记录历史的固定字段（E 级留痕条目必须齐全）。
TRACE_FIELDS = (
    "kind", "seq", "claim_id", "source_comment_id", "prev_grade",
    "new_grade", "reason", "ts", "prev_text_sha256", "new_text_sha256",
)

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
WORKSPACE_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")

# 可选上游步骤：本步规格输入为 078，按可选读取。
DEFAULT_UPSTREAM_TARGETS = (78,)


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class DowngradeInputError(ValueError):
    """079_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class GradeScaleError(ValueError):
    """等级模型不成立（等级书写无法解析 / 不在 A..E 内）。"""


class UpgradeAttemptError(ValueError):
    """试图把主张改到更强等级：降级步骤一律拒绝，绝不反向升级。"""

    def __init__(self, prev_grade: str, new_grade: str,
                 message: str = "") -> None:
        self.prev_grade = prev_grade
        self.new_grade = new_grade
        detail = message or (
            f"拒绝把主张从 {prev_grade} 级改到 {new_grade} 级："
            "降级步骤只允许同级或更弱，反向升级必须回到红队审阅重新取证")
        super().__init__(detail)


class RevisionTextError(ValueError):
    """修订表述不可交付（缺失 / 过短 / 与原文相同）。"""


class DowngradeStructureError(RuntimeError):
    """降级批次存在阻断级缺陷，整步判定不合格（携带全部违规记录）。"""

    def __init__(self, message: str,
                 violations: Sequence["Violation"] | None = None) -> None:
        super().__init__(message)
        self.violations: list[Violation] = list(violations or [])

    def codes(self) -> list[str]:
        return sorted({item.code for item in self.violations
                       if item.severity == SEVERITY_BLOCKING})


class RecomputeMismatchError(RuntimeError):
    """独立第二遍重算与首次结果不一致，属于程序错误。"""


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
    """把标量/列表统一成去空白的字符串列表，保持输入顺序。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        return [text] if text else []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def _as_bool(raw: Any, *, default: bool = False) -> bool:
    """宽松布尔解析：只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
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


def _as_history(raw: Any) -> list[dict[str, Any]]:
    """历史条目只能是有键对象；非对象条目直接丢弃以免伪造来源。"""
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, Mapping):
            out.append({str(k): item[k] for k in item})
    return out


def _as_int_map(raw: Any, keys: Sequence[str]) -> dict[str, int]:
    """把 JSON 对象解析成固定键的整数计数表（缺键补 0）。"""
    out: dict[str, int] = {key: 0 for key in keys}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            name = str(key)
            if name in out:
                out[name] = int(_as_optional_int(value) or 0)
    return out


def _as_transition_map(raw: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            name = str(key)
            if "->" not in name:
                continue
            left, _, right = name.partition("->")
            if left in GRADE_RANK and right in GRADE_RANK:
                out[name] = int(_as_optional_int(value) or 0)
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# 3. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class ClaimState:
    """一条主张的当前状态：级别 + 当前表述 + 追加式历史。

    `history` 是只追加列表：解析输入时原样保留作者已有的历史条目，
    本次运行新增的条目一律追加在尾部，绝不改写既有条目。
    """

    claim_id: str
    grade: str = ""
    text: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    source: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "grade": self.grade,
            "grade_label": grade_label(self.grade),
            "grade_rank": grade_rank(self.grade),
            "text": self.text,
            "text_sha256": sha256_text(self.text),
            "text_length": text_length(self.text),
            "evidence_ids": list(self.evidence_ids),
            "history": [dict(item) for item in self.history],
            "history_count": len(self.history),
            "source": self.source,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimState":
        raw_grade = str(payload.get("grade") or "").strip()
        parsed_grade = parse_grade(raw_grade)
        return cls(
            claim_id=str(payload.get("claim_id", "")).strip(),
            grade=parsed_grade if parsed_grade else raw_grade,
            text=str(payload.get("text") or ""),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            history=_as_history(payload.get("history")),
            source=str(payload.get("source") or ""),
            note=str(payload.get("note") or ""),
        )

    def grade_is_valid(self) -> bool:
        return parse_grade(self.grade) is not None

    def canonical_grade(self) -> str:
        parsed = parse_grade(self.grade)
        return parsed if parsed else ""

    def clone(self) -> "ClaimState":
        return ClaimState.from_dict(self.to_dict())

    def trace_entries(self) -> list[dict[str, Any]]:
        return [item for item in self.history
                if str(item.get("kind", "")) == "E_GRADE_TRACE"]


@dataclass
class RedTeamComment:
    """一条红队意见：对哪条主张、从哪级降到哪级、为什么。"""

    comment_id: str
    claim_id: str
    original_grade: str = ""
    suggested_grade: str = ""
    comment_type: str = COMMENT_OVERSTATED
    reason: str = ""
    revised_text: str = ""
    reviewer: str = ""
    issued_at: str = ""
    order_index: int = 0
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "claim_id": self.claim_id,
            "original_grade": self.original_grade,
            "suggested_grade": self.suggested_grade,
            "comment_type": self.comment_type,
            "comment_type_label": COMMENT_TYPE_LABELS.get(
                self.comment_type, "未分类"),
            "reason": self.reason,
            "revised_text": self.revised_text,
            "reviewer": self.reviewer,
            "issued_at": self.issued_at,
            "order_index": int(self.order_index),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RedTeamComment":
        return cls(
            comment_id=str(payload.get("comment_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            original_grade=str(payload.get("original_grade") or "").strip(),
            suggested_grade=str(payload.get("suggested_grade") or "").strip(),
            comment_type=str(payload.get("comment_type")
                             or COMMENT_OVERSTATED).strip(),
            reason=str(payload.get("reason") or ""),
            revised_text=str(payload.get("revised_text") or ""),
            reviewer=str(payload.get("reviewer") or ""),
            issued_at=str(payload.get("issued_at") or ""),
            order_index=int(_as_optional_int(payload.get("order_index")) or 0),
            note=str(payload.get("note") or ""),
        )

    def has_reason(self) -> bool:
        return bool(normalize_text(self.reason))


@dataclass
class DowngradeRecord:
    """一次真实执行的降级：前后等级 + 前后表述 + 派生度量。"""

    record_id: str
    comment_id: str
    claim_id: str
    before_grade: str
    after_grade: str
    drop_units: int
    before_text: str
    after_text: str
    reason: str
    comment_type: str = COMMENT_OVERSTATED
    similarity: float = 0.0
    edit_distance: int = 0
    normalized_edit_distance: float = 0.0
    hedge_before: list[str] = field(default_factory=list)
    hedge_after: list[str] = field(default_factory=list)
    hedge_added: int = 0
    e_grade_trace: bool = False
    change_seq: int = 0
    ts: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "comment_id": self.comment_id,
            "claim_id": self.claim_id,
            "before_grade": self.before_grade,
            "after_grade": self.after_grade,
            "before_grade_label": grade_label(self.before_grade),
            "after_grade_label": grade_label(self.after_grade),
            "drop_units": int(self.drop_units),
            "before_text": self.before_text,
            "after_text": self.after_text,
            "reason": self.reason,
            "comment_type": self.comment_type,
            "comment_type_label": COMMENT_TYPE_LABELS.get(
                self.comment_type, "未分类"),
            "similarity": float(self.similarity),
            "edit_distance": int(self.edit_distance),
            "normalized_edit_distance": float(self.normalized_edit_distance),
            "hedge_before": list(self.hedge_before),
            "hedge_after": list(self.hedge_after),
            "hedge_added": int(self.hedge_added),
            "e_grade_trace": bool(self.e_grade_trace),
            "change_seq": int(self.change_seq),
            "ts": self.ts,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DowngradeRecord":
        return cls(
            record_id=str(payload.get("record_id", "")).strip(),
            comment_id=str(payload.get("comment_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            before_grade=str(payload.get("before_grade") or "").strip(),
            after_grade=str(payload.get("after_grade") or "").strip(),
            drop_units=int(_as_optional_int(payload.get("drop_units")) or 0),
            before_text=str(payload.get("before_text") or ""),
            after_text=str(payload.get("after_text") or ""),
            reason=str(payload.get("reason") or ""),
            comment_type=str(payload.get("comment_type")
                             or COMMENT_OVERSTATED),
            similarity=_as_float(payload.get("similarity")),
            edit_distance=int(_as_optional_int(
                payload.get("edit_distance")) or 0),
            normalized_edit_distance=_as_float(
                payload.get("normalized_edit_distance")),
            hedge_before=_as_str_list(payload.get("hedge_before")),
            hedge_after=_as_str_list(payload.get("hedge_after")),
            hedge_added=int(_as_optional_int(
                payload.get("hedge_added")) or 0),
            e_grade_trace=_as_bool(payload.get("e_grade_trace")),
            change_seq=int(_as_optional_int(payload.get("change_seq")) or 0),
            ts=str(payload.get("ts") or ""),
        )

    def has_comparison(self) -> bool:
        """前后对照是否可用：前后等级合法、前后表述非空且不相等。"""
        return (
            parse_grade(self.before_grade) is not None
            and parse_grade(self.after_grade) is not None
            and bool(normalize_text(self.before_text))
            and bool(normalize_text(self.after_text))
            and normalize_text(self.before_text)
            != normalize_text(self.after_text)
        )

    def is_strict_downgrade(self) -> bool:
        before = parse_grade(self.before_grade)
        after = parse_grade(self.after_grade)
        if before is None or after is None:
            return False
        return GRADE_RANK[after] < GRADE_RANK[before]


@dataclass
class CommentOutcome:
    """一条意见的处理结果：状态 + 代码 + 说明（含被阻断者）。"""

    comment_id: str
    claim_id: str
    status: str = STATUS_BLOCKED_INVALID
    code: str = ""
    detail: str = ""
    record_id: str = ""
    before_grade: str = ""
    after_grade: str = ""
    drop_units: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "claim_id": self.claim_id,
            "status": self.status,
            "status_label": OUTCOME_STATUS_LABELS.get(self.status, "未登记"),
            "code": self.code,
            "detail": self.detail,
            "record_id": self.record_id,
            "before_grade": self.before_grade,
            "after_grade": self.after_grade,
            "drop_units": int(self.drop_units),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommentOutcome":
        return cls(
            comment_id=str(payload.get("comment_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            status=str(payload.get("status") or STATUS_BLOCKED_INVALID),
            code=str(payload.get("code") or ""),
            detail=str(payload.get("detail") or ""),
            record_id=str(payload.get("record_id") or ""),
            before_grade=str(payload.get("before_grade") or ""),
            after_grade=str(payload.get("after_grade") or ""),
            drop_units=int(_as_optional_int(payload.get("drop_units")) or 0),
        )

    def is_applied(self) -> bool:
        return self.status == STATUS_APPLIED

    def is_blocked(self) -> bool:
        return self.status in (STATUS_BLOCKED_UPGRADE, STATUS_BLOCKED_INVALID)


@dataclass
class ChangeLogEntry:
    """追加式变更日志的一条记录（带前驱哈希与自身哈希）。"""

    seq: int
    claim_id: str
    comment_id: str
    prev_grade: str
    new_grade: str
    prev_text_sha256: str
    new_text_sha256: str
    reason: str
    ts: str
    prev_hash: str = ""
    entry_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": int(self.seq),
            "claim_id": self.claim_id,
            "comment_id": self.comment_id,
            "prev_grade": self.prev_grade,
            "new_grade": self.new_grade,
            "prev_text_sha256": self.prev_text_sha256,
            "new_text_sha256": self.new_text_sha256,
            "reason": self.reason,
            "ts": self.ts,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeLogEntry":
        return cls(
            seq=int(_as_optional_int(payload.get("seq")) or 0),
            claim_id=str(payload.get("claim_id", "")).strip(),
            comment_id=str(payload.get("comment_id", "")).strip(),
            prev_grade=str(payload.get("prev_grade") or "").strip(),
            new_grade=str(payload.get("new_grade") or "").strip(),
            prev_text_sha256=str(payload.get("prev_text_sha256") or ""),
            new_text_sha256=str(payload.get("new_text_sha256") or ""),
            reason=str(payload.get("reason") or ""),
            ts=str(payload.get("ts") or ""),
            prev_hash=str(payload.get("prev_hash") or ""),
            entry_hash=str(payload.get("entry_hash") or ""),
        )

    def drop_units(self) -> int:
        before = parse_grade(self.prev_grade)
        after = parse_grade(self.new_grade)
        if before is None or after is None:
            return 0
        return max(0, GRADE_RANK[before] - GRADE_RANK[after])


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
class DowngradeSummary:
    """降级批次总账：每个数字都能从产物记录独立重算。"""

    claim_total: int = 0
    comment_total: int = 0
    outcome_total: int = 0
    applied_total: int = 0
    no_change_total: int = 0
    blocked_total: int = 0
    blocked_upgrade_total: int = 0
    blocked_invalid_total: int = 0
    e_reaching_total: int = 0
    e_trace_total: int = 0
    total_drop_units: int = 0
    mean_drop: float = 0.0
    max_drop: int = 0
    mean_rank_before: float = 0.0
    mean_rank_after: float = 0.0
    mean_overall_drop: float = 0.0
    grade_counts_before: dict[str, int] = field(default_factory=dict)
    grade_counts_after: dict[str, int] = field(default_factory=dict)
    transition_counts: dict[str, int] = field(default_factory=dict)
    claims_changed: int = 0
    claims_unchanged: int = 0
    coverage_claims: int = 0
    coverage_ratio: float = 0.0
    hedge_records: int = 0
    hedge_added_records: int = 0
    hedge_coverage: float = 0.0
    text_changed_total: int = 0
    mean_similarity: float = 0.0
    mean_normalized_edit: float = 0.0
    change_log_length: int = 0
    blocking_count: int = 0
    warning_count: int = 0
    weakest_after_total: int = 0
    accounted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_total": int(self.claim_total),
            "comment_total": int(self.comment_total),
            "outcome_total": int(self.outcome_total),
            "applied_total": int(self.applied_total),
            "no_change_total": int(self.no_change_total),
            "blocked_total": int(self.blocked_total),
            "blocked_upgrade_total": int(self.blocked_upgrade_total),
            "blocked_invalid_total": int(self.blocked_invalid_total),
            "e_reaching_total": int(self.e_reaching_total),
            "e_trace_total": int(self.e_trace_total),
            "total_drop_units": int(self.total_drop_units),
            "mean_drop": float(self.mean_drop),
            "max_drop": int(self.max_drop),
            "mean_rank_before": float(self.mean_rank_before),
            "mean_rank_after": float(self.mean_rank_after),
            "mean_overall_drop": float(self.mean_overall_drop),
            "grade_counts_before": {g: int(self.grade_counts_before.get(g, 0))
                                    for g in GRADE_ORDER},
            "grade_counts_after": {g: int(self.grade_counts_after.get(g, 0))
                                   for g in GRADE_ORDER},
            "transition_counts": dict(sorted(self.transition_counts.items())),
            "claims_changed": int(self.claims_changed),
            "claims_unchanged": int(self.claims_unchanged),
            "coverage_claims": int(self.coverage_claims),
            "coverage_ratio": float(self.coverage_ratio),
            "hedge_records": int(self.hedge_records),
            "hedge_added_records": int(self.hedge_added_records),
            "hedge_coverage": float(self.hedge_coverage),
            "text_changed_total": int(self.text_changed_total),
            "mean_similarity": float(self.mean_similarity),
            "mean_normalized_edit": float(self.mean_normalized_edit),
            "change_log_length": int(self.change_log_length),
            "blocking_count": int(self.blocking_count),
            "warning_count": int(self.warning_count),
            "weakest_after_total": int(self.weakest_after_total),
            "accounted": bool(self.accounted),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DowngradeSummary":
        return cls(
            claim_total=int(_as_optional_int(
                payload.get("claim_total")) or 0),
            comment_total=int(_as_optional_int(
                payload.get("comment_total")) or 0),
            outcome_total=int(_as_optional_int(
                payload.get("outcome_total")) or 0),
            applied_total=int(_as_optional_int(
                payload.get("applied_total")) or 0),
            no_change_total=int(_as_optional_int(
                payload.get("no_change_total")) or 0),
            blocked_total=int(_as_optional_int(
                payload.get("blocked_total")) or 0),
            blocked_upgrade_total=int(_as_optional_int(
                payload.get("blocked_upgrade_total")) or 0),
            blocked_invalid_total=int(_as_optional_int(
                payload.get("blocked_invalid_total")) or 0),
            e_reaching_total=int(_as_optional_int(
                payload.get("e_reaching_total")) or 0),
            e_trace_total=int(_as_optional_int(
                payload.get("e_trace_total")) or 0),
            total_drop_units=int(_as_optional_int(
                payload.get("total_drop_units")) or 0),
            mean_drop=_as_float(payload.get("mean_drop")),
            max_drop=int(_as_optional_int(payload.get("max_drop")) or 0),
            mean_rank_before=_as_float(payload.get("mean_rank_before")),
            mean_rank_after=_as_float(payload.get("mean_rank_after")),
            mean_overall_drop=_as_float(payload.get("mean_overall_drop")),
            grade_counts_before=_as_int_map(
                payload.get("grade_counts_before"), GRADE_ORDER),
            grade_counts_after=_as_int_map(
                payload.get("grade_counts_after"), GRADE_ORDER),
            transition_counts=_as_transition_map(
                payload.get("transition_counts")),
            claims_changed=int(_as_optional_int(
                payload.get("claims_changed")) or 0),
            claims_unchanged=int(_as_optional_int(
                payload.get("claims_unchanged")) or 0),
            coverage_claims=int(_as_optional_int(
                payload.get("coverage_claims")) or 0),
            coverage_ratio=_as_float(payload.get("coverage_ratio")),
            hedge_records=int(_as_optional_int(
                payload.get("hedge_records")) or 0),
            hedge_added_records=int(_as_optional_int(
                payload.get("hedge_added_records")) or 0),
            hedge_coverage=_as_float(payload.get("hedge_coverage")),
            text_changed_total=int(_as_optional_int(
                payload.get("text_changed_total")) or 0),
            mean_similarity=_as_float(payload.get("mean_similarity")),
            mean_normalized_edit=_as_float(
                payload.get("mean_normalized_edit")),
            change_log_length=int(_as_optional_int(
                payload.get("change_log_length")) or 0),
            blocking_count=int(_as_optional_int(
                payload.get("blocking_count")) or 0),
            warning_count=int(_as_optional_int(
                payload.get("warning_count")) or 0),
            weakest_after_total=int(_as_optional_int(
                payload.get("weakest_after_total")) or 0),
            accounted=_as_bool(payload.get("accounted")),
        )


@dataclass
class DowngradeBundle:
    """一次降级批次的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any] = field(default_factory=dict)
    run_ts: str = ""
    claims_before: list[ClaimState] = field(default_factory=list)
    claims_after: list[ClaimState] = field(default_factory=list)
    comments: list[RedTeamComment] = field(default_factory=list)
    outcomes: list[CommentOutcome] = field(default_factory=list)
    records: list[DowngradeRecord] = field(default_factory=list)
    change_log: list[ChangeLogEntry] = field(default_factory=list)
    e_traces: list[dict[str, Any]] = field(default_factory=list)
    summary: DowngradeSummary = field(default_factory=DowngradeSummary)
    violations: list[Violation] = field(default_factory=list)
    chain_check: dict[str, Any] = field(default_factory=dict)
    append_only_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    upstream_check: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "run_ts": self.run_ts,
            "claims_before": [item.to_dict() for item in self.claims_before],
            "claims_after": [item.to_dict() for item in self.claims_after],
            "comments": [item.to_dict() for item in self.comments],
            "outcomes": [item.to_dict() for item in self.outcomes],
            "downgrades": [item.to_dict() for item in self.records],
            "change_log": [item.to_dict() for item in self.change_log],
            "e_grade_traces": [dict(item) for item in self.e_traces],
            "summary": self.summary.to_dict(),
            "violations": [item.to_dict() for item in self.violations],
            "chain_check": dict(self.chain_check),
            "append_only_check": dict(self.append_only_check),
            "recompute_check": dict(self.recompute_check),
            "upstream_check": dict(self.upstream_check),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DowngradeBundle":
        return cls(
            config=dict(payload.get("config", {})),
            run_ts=str(payload.get("run_ts") or ""),
            claims_before=[ClaimState.from_dict(x)
                           for x in payload.get("claims_before", [])
                           if isinstance(x, Mapping)],
            claims_after=[ClaimState.from_dict(x)
                          for x in payload.get("claims_after", [])
                          if isinstance(x, Mapping)],
            comments=[RedTeamComment.from_dict(x)
                      for x in payload.get("comments", [])
                      if isinstance(x, Mapping)],
            outcomes=[CommentOutcome.from_dict(x)
                      for x in payload.get("outcomes", [])
                      if isinstance(x, Mapping)],
            records=[DowngradeRecord.from_dict(x)
                     for x in payload.get("downgrades", [])
                     if isinstance(x, Mapping)],
            change_log=[ChangeLogEntry.from_dict(x)
                        for x in payload.get("change_log", [])
                        if isinstance(x, Mapping)],
            e_traces=[{str(k): v for k, v in item.items()}
                      for item in payload.get("e_grade_traces", [])
                      if isinstance(item, Mapping)],
            summary=DowngradeSummary.from_dict(payload.get("summary", {})),
            violations=[Violation.from_dict(x)
                        for x in payload.get("violations", [])
                        if isinstance(x, Mapping)],
            chain_check=dict(payload.get("chain_check", {})),
            append_only_check=dict(payload.get("append_only_check", {})),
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

    def claim_after(self, claim_id: str) -> ClaimState | None:
        target = normalize_token(claim_id)
        for item in self.claims_after:
            if normalize_token(item.claim_id) == target:
                return item
        return None

    def record_of(self, comment_id: str) -> DowngradeRecord | None:
        target = normalize_token(comment_id)
        for item in self.records:
            if normalize_token(item.comment_id) == target:
                return item
        return None

    def log_head(self) -> str:
        return str(self.chain_check.get("head", ""))

    def genesis(self) -> str:
        return str(self.chain_check.get("genesis", ""))


# ---------------------------------------------------------------------------
# 4. 文本、等级与序列化内核（全部本文件内联实现）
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
    """去空白折叠后的字符数（中文按字计，用于修订表述长度门槛）。"""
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
    """解析主张等级为单个大写字母；无法解析返回 None。

    只接受字母等级、约定别名与中文等级名；数字一律拒绝，避免把"第 3 级"
    与"D 级"混为一谈。非法值由调用方登记违规，不做"猜最近一级"的兜底。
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
    """candidate 是否不高于 reference（即构成降级或同级）。"""
    left = grade_rank(candidate)
    right = grade_rank(reference)
    if left is None or right is None:
        return False
    return left <= right


def is_e_transition(before: Any, after: Any) -> bool:
    """是否触及最弱级 E：新级别为 E，或原级别本来就是 E。"""
    new = parse_grade(after)
    old = parse_grade(before)
    return new == WEAKEST_GRADE or old == WEAKEST_GRADE


def grade_distance(lower: Any, higher: Any) -> int:
    """两个等级之间的档位距离；无法解析返回 0（调用方应先校验）。"""
    left = grade_rank(lower)
    right = grade_rank(higher)
    if left is None or right is None:
        return 0
    return abs(left - right)


def transition_key(before: Any, after: Any) -> str:
    return f"{parse_grade(before) or '?'}->{parse_grade(after) or '?'}"


def hedge_markers_in(text: Any) -> list[str]:
    """返回文本中出现的不确定性措辞（按词表顺序，去重）。"""
    body = normalize_text(text)
    return [marker for marker in HEDGE_MARKERS if marker in body]


def text_similarity(left: Any, right: Any) -> float:
    """两段文本的记号相似度；完全相同返回 1.0，任一侧为空返回 0.0。"""
    a = normalize_text(left)
    b = normalize_text(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return jaccard(a, b)


def normalized_edit_distance(left: Any, right: Any) -> float:
    """编辑距离按较长文本长度归一；两侧皆空返回 0.0。"""
    a = normalize_text(left)
    b = normalize_text(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 0.0
    return levenshtein(a, b) / float(longest)


def describe_grade_scale() -> dict[str, Any]:
    """等级口径的公开描述（渲染与验收共用，避免两处各写一套）。"""
    return {
        "order": list(GRADE_ORDER),
        "rank": {g: GRADE_RANK[g] for g in GRADE_ORDER},
        "labels": {g: GRADE_LABELS[g] for g in GRADE_ORDER},
        "strongest": STRONGEST_GRADE,
        "weakest": WEAKEST_GRADE,
        "policy": "降级只允许同级或更弱；跨到 E 级必须在 Claim 记录中留痕",
    }


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in DEFAULT_CONFIG:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_revised_chars",):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError, OverflowError) as exc:
            raise DowngradeInputError(f"{key} 必须是整数") from exc
    if config["min_revised_chars"] < 1:
        raise DowngradeInputError("min_revised_chars 至少为 1")
    for key in ("strict_original_grade", "allow_identical_revised_text",
                "require_hedge_marker"):
        config[key] = _as_bool(config[key])
    hedge_grade = parse_grade(config.get("hedge_required_at_or_below"))
    if hedge_grade is None:
        raise DowngradeInputError(
            "hedge_required_at_or_below 必须是 A..E 中的等级")
    config["hedge_required_at_or_below"] = hedge_grade
    config["duplicate_comment_jaccard"] = _as_float(
        config.get("duplicate_comment_jaccard"), default=0.95)
    if not (0.0 < config["duplicate_comment_jaccard"] <= 1.0):
        raise DowngradeInputError(
            "duplicate_comment_jaccard 必须位于 (0,1]")
    config["max_text_shrink_ratio"] = _as_float(
        config.get("max_text_shrink_ratio"), default=0.5)
    if not (0.0 < config["max_text_shrink_ratio"] < 1.0):
        raise DowngradeInputError(
            "max_text_shrink_ratio 必须位于 (0,1)")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    overrides = {
        "min_revised_chars": ctx.config_value(
            "claim_downgrade_min_revised_chars", None),
        "strict_original_grade": ctx.config_value(
            "claim_downgrade_strict_original_grade", None),
        "require_hedge_marker": ctx.config_value(
            "claim_downgrade_require_hedge", None),
    }
    for key, value in overrides.items():
        if value is None:
            continue
        if key == "min_revised_chars":
            config[key] = int(value)
        else:
            config[key] = _as_bool(value)
    if config["min_revised_chars"] < 1:
        raise DowngradeInputError("min_revised_chars 至少为 1")
    return config


# ---------------------------------------------------------------------------
# 5. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Mapping[str, Any]]:
    """取一个必填的对象列表；缺字段/类型不符立即抛输入异常。"""
    raw = payload.get(key)
    if raw is None:
        raise DowngradeInputError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise DowngradeInputError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DowngradeInputError(
                f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise DowngradeInputError(f"{where} 编号非法：{value!r}")


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_token(getattr(item, attr))
        if not key:
            raise DowngradeInputError(
                f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise DowngradeInputError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}")
        seen[key] = index


def parse_claims(payload: Mapping[str, Any]) -> list[ClaimState]:
    """解析主张库：编号必填且唯一，正文/等级留到违规检查阶段登记。"""
    rows = _require_list(payload, "claims", where="079_input")
    claims = [ClaimState.from_dict(row) for row in rows]
    for index, item in enumerate(claims):
        _check_identifier(item.claim_id, where=f"主张第 {index + 1} 条")
    _check_unique(claims, "claim_id", where="主张库")
    return claims


def parse_comments(payload: Mapping[str, Any]) -> list[RedTeamComment]:
    """解析红队意见：编号必填且唯一；输入顺序即执行顺序。"""
    rows = _require_list(payload, "comments", where="079_input")
    comments: list[RedTeamComment] = []
    for index, row in enumerate(rows):
        item = RedTeamComment.from_dict(row)
        if not item.order_index:
            item.order_index = index + 1
        comments.append(item)
    for index, item in enumerate(comments):
        _check_identifier(item.comment_id, where=f"意见第 {index + 1} 条")
    _check_unique(comments, "comment_id", where="意见清单")
    return comments


def index_by(items: Iterable[Any], attr: str) -> dict[str, Any]:
    """按规范化编号建索引；调用前应已保证编号唯一。"""
    out: dict[str, Any] = {}
    for item in items:
        out[normalize_token(getattr(item, attr))] = item
    return out


# ---------------------------------------------------------------------------
# 6. 库级结构检查（阻断项与提醒项分开登记）
# ---------------------------------------------------------------------------


def check_claim_library(claims: Sequence[ClaimState]) -> list[Violation]:
    """主张库自身是否可用：非空、等级可解析、正文够长。"""
    violations: list[Violation] = []
    if not claims:
        violations.append(Violation(
            code=CODE_NO_CLAIMS, severity=SEVERITY_BLOCKING,
            subject_id="claims",
            detail="主张库为空，无从执行降级"))
        return violations
    for claim in claims:
        subject = claim.claim_id
        if not claim.grade_is_valid():
            violations.append(Violation(
                code=CODE_CLAIM_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"主张 {subject} 的当前级别 {claim.grade!r} 无法解析为 "
                        f"{'/'.join(GRADE_ORDER)} 之一")))
        if text_length(claim.text) < 4:
            violations.append(Violation(
                code=CODE_CLAIM_TEXT_EMPTY, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"主张 {subject} 的当前表述仅 {text_length(claim.text)}"
                        " 字，无法做前后对照")))
    return violations


def check_comment_library(comments: Sequence[RedTeamComment],
                          config: Mapping[str, Any]) -> list[Violation]:
    """意见清单自身是否可用：非空、类型合法、同主张重复意见提醒。"""
    violations: list[Violation] = []
    if not comments:
        violations.append(Violation(
            code=CODE_NO_COMMENTS, severity=SEVERITY_BLOCKING,
            subject_id="comments",
            detail="红队意见清单为空，降级无依据"))
        return violations
    for comment in comments:
        if comment.comment_type not in COMMENT_TYPES:
            violations.append(Violation(
                code=CODE_COMMENT_TYPE_UNKNOWN, severity=SEVERITY_WARNING,
                subject_id=comment.comment_id,
                detail=(f"意见 {comment.comment_id} 的类型 "
                        f"{comment.comment_type!r} 不在 "
                        f"{list(COMMENT_TYPES)} 内，按未分类处理")))
    threshold = float(config.get("duplicate_comment_jaccard", 0.95))
    for index, current in enumerate(comments):
        for prior in comments[:index]:
            if normalize_token(current.claim_id) \
                    != normalize_token(prior.claim_id):
                continue
            similarity = jaccard(current.reason, prior.reason)
            if similarity >= threshold:
                violations.append(Violation(
                    code=CODE_COMMENT_DUPLICATE, severity=SEVERITY_WARNING,
                    subject_id=current.comment_id,
                    detail=(f"意见 {current.comment_id} 与 {prior.comment_id} "
                            f"针对同一主张且理由相似度 {similarity:.3f}，"
                            "疑似重复录入")))
    return violations


def check_claim_coverage(claims: Sequence[ClaimState],
                         comments: Sequence[RedTeamComment]) \
        -> list[Violation]:
    """从未被任何意见触及的主张登记为提醒，供作者确认是否漏审。"""
    touched = {normalize_token(item.claim_id) for item in comments}
    violations: list[Violation] = []
    for claim in claims:
        if normalize_token(claim.claim_id) not in touched:
            violations.append(Violation(
                code=CODE_CLAIM_UNUSED, severity=SEVERITY_WARNING,
                subject_id=claim.claim_id,
                detail=(f"主张 {claim.claim_id} 未被任何红队意见触及，"
                        "需确认是判定为匹配还是漏审")))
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
# 7. 降级执行内核：等级变更、修订表述校验、留痕条目
# ---------------------------------------------------------------------------


def apply_grade_change(prev_grade: Any, new_grade: Any) -> tuple[str, int]:
    """执行一次等级变更，返回（新等级, 降档数）。

    这是本步骤的硬闸门：
        * 任一等级无法解析 -> GradeScaleError；
        * 新等级强于原等级 -> UpgradeAttemptError（拒绝反向升级）；
        * 同级 -> 降档数 0，由调用方登记为"级别未变"。
    """
    prev = parse_grade(prev_grade)
    new = parse_grade(new_grade)
    if prev is None:
        raise GradeScaleError(f"原级别 {prev_grade!r} 无法解析")
    if new is None:
        raise GradeScaleError(f"建议级别 {new_grade!r} 无法解析")
    if not is_weaker_or_equal(new, prev):
        raise UpgradeAttemptError(prev, new)
    return new, GRADE_RANK[prev] - GRADE_RANK[new]


def validate_revised_text(before_text: Any, revised_text: Any,
                          config: Mapping[str, Any]) -> tuple[bool, str, str]:
    """校验修订表述是否可交付，返回（是否通过, 违规代码, 说明）。"""
    candidate = normalize_text(revised_text)
    if not candidate:
        return False, CODE_REVISED_TEXT_MISSING, (
            "缺少作者修订表述：降级必须同时给出改写后的句子，"
            "程序不代作者写句子")
    minimum = int(config.get("min_revised_chars", 6))
    if len(candidate) < minimum:
        return False, CODE_REVISED_TEXT_TOO_SHORT, (
            f"修订表述仅 {len(candidate)} 字，低于下限 {minimum} 字")
    if normalize_text(before_text) == candidate \
            and not bool(config.get("allow_identical_revised_text")):
        return False, CODE_REVISED_TEXT_IDENTICAL, (
            "修订表述与降级前表述完全相同：只改等级不改句子不构成降级")
    before_len = text_length(before_text)
    shrink = float(config.get("max_text_shrink_ratio", 0.5))
    if before_len > 0 and len(candidate) < before_len * (1.0 - shrink) \
            and len(candidate) < before_len - 8:
        return True, CODE_TEXT_SHRUNK, (
            f"修订表述 {len(candidate)} 字，相比原表述 {before_len} 字"
            f"删减超过 {int(shrink * 100)}%，需确认未丢失必要限定")
    return True, "", ""


def build_trace_entry(seq: int, claim: ClaimState, comment: RedTeamComment,
                      prev_grade: str, new_grade: str, ts: str,
                      prev_text: str, new_text: str) -> dict[str, Any]:
    """构造一条 Claim 历史条目；跨到 E 级时标记为 E_GRADE_TRACE。"""
    kind = ("E_GRADE_TRACE" if is_e_transition(prev_grade, new_grade)
            else "GRADE_CHANGE")
    entry: dict[str, Any] = {
        "kind": kind,
        "seq": int(seq),
        "claim_id": claim.claim_id,
        "source_comment_id": comment.comment_id,
        "prev_grade": parse_grade(prev_grade) or prev_grade,
        "new_grade": parse_grade(new_grade) or new_grade,
        "reason": comment.reason,
        "ts": ts,
        "prev_text_sha256": sha256_text(prev_text),
        "new_text_sha256": sha256_text(new_text),
    }
    missing = [key for key in TRACE_FIELDS if key not in entry]
    if missing:
        raise RevisionTextError(f"留痕条目缺字段 {missing}")
    return entry


def chain_payload(entry: Mapping[str, Any]) -> dict[str, Any]:
    """参与哈希的字段：固定集合，避免渲染标签变化造成链校验误报。"""
    payload: dict[str, Any] = {}
    for key in CHANGE_LOG_FIELDS:
        if key == "entry_hash":
            continue
        payload[key] = entry.get(key, "")
    return payload


def chain_genesis(config: Mapping[str, Any],
                  claims: Sequence[ClaimState],
                  comments: Sequence[RedTeamComment]) -> str:
    """链的起点：由输入内容与配置共同决定，换输入必换链头。"""
    return sha256_obj(round_floats({
        "step": STEP_NUM,
        "config": dict(config),
        "claims": [item.to_dict() for item in claims],
        "comments": [item.to_dict() for item in comments],
    }))


def _mean(values: Sequence[float]) -> float:
    return (sum(values) / float(len(values))) if values else 0.0


def _payload_comment(payload: Mapping[str, Any],
                     comment_id: str) -> dict[str, Any]:
    """在输入副本里按编号定位一条意见（探针用；找不到直接抛 KeyError）。"""
    for row in payload.get("comments", []):
        if isinstance(row, dict) and str(row.get("comment_id", "")) == comment_id:
            return row
    raise KeyError(f"输入中没有意见 {comment_id!r}")


def _payload_claim(payload: Mapping[str, Any],
                   claim_id: str) -> dict[str, Any]:
    for row in payload.get("claims", []):
        if isinstance(row, dict) and str(row.get("claim_id", "")) == claim_id:
            return row
    raise KeyError(f"输入中没有主张 {claim_id!r}")


def plan_downgrades(payload: Mapping[str, Any], *,
                    config: Mapping[str, Any] | None = None,
                    run_ts: str = "",
                    raise_on_blocking: bool = True,
                    with_recompute: bool = True) -> DowngradeBundle:
    """纯函数：按意见逐条执行降级，产出可审计的批次结果。

    同一输入 + 同一批次时间戳两次调用必然得到完全一致的结果（无文件 IO、
    无随机、无网络）。批次时间戳必须由调用方显式给出，避免"两次运行时间不同
    导致哈希链不同"被误判为数据被改写。
    """
    if not isinstance(payload, Mapping):
        raise DowngradeInputError("079_input 顶层必须是对象")
    cfg = (dict(config) if config is not None
           else build_config(payload.get("thresholds", {})))
    ts = str(run_ts or payload.get("generated_at") or "").strip()
    if not ts:
        raise ValueError("plan_downgrades 需要显式的批次时间戳 run_ts")

    claims_before = [claim.clone() for claim in parse_claims(payload)]
    comments = parse_comments(payload)
    state: dict[str, ClaimState] = {
        key: claim.clone()
        for key, claim in index_by(claims_before, "claim_id").items()
    }

    violations: list[Violation] = []
    violations.extend(check_claim_library(claims_before))
    violations.extend(check_comment_library(comments, cfg))
    violations.extend(check_claim_coverage(claims_before, comments))

    genesis = chain_genesis(cfg, claims_before, comments)
    prev_hash = genesis
    seq = 0
    records: list[DowngradeRecord] = []
    outcomes: list[CommentOutcome] = []
    change_log: list[ChangeLogEntry] = []

    for comment in comments:
        key = normalize_token(comment.claim_id)
        claim = state.get(key)
        outcome = CommentOutcome(
            comment_id=comment.comment_id,
            claim_id=comment.claim_id,
            before_grade=(claim.canonical_grade() if claim is not None else ""),
        )

        if claim is None:
            detail = (f"意见 {comment.comment_id} 指向的主张 "
                      f"{comment.claim_id!r} 不在主张库中，无法执行降级")
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_COMMENT_CLAIM_UNKNOWN
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_COMMENT_CLAIM_UNKNOWN, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        original = parse_grade(comment.original_grade)
        suggested = parse_grade(comment.suggested_grade)
        if original is None or suggested is None:
            bad = (comment.original_grade if original is None
                   else comment.suggested_grade)
            detail = (f"意见 {comment.comment_id} 的等级书写 {bad!r} 无法解析为 "
                      f"{'/'.join(GRADE_ORDER)} 之一")
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_COMMENT_GRADE_INVALID
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_COMMENT_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        if not claim.grade_is_valid():
            detail = (f"主张 {claim.claim_id} 的当前级别 {claim.grade!r} 非法，"
                      "无法比较降级方向")
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_CLAIM_GRADE_INVALID
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_CLAIM_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        current = claim.canonical_grade()
        if bool(cfg.get("strict_original_grade")) and original != current:
            detail = (f"意见 {comment.comment_id} 记录的原级别为 {original}，"
                      f"但主张 {claim.claim_id} 的当前级别已是 {current}："
                      "意见与主张状态漂移，需先核对再执行")
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_GRADE_DRIFT
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_GRADE_DRIFT, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        if not comment.has_reason():
            detail = (f"意见 {comment.comment_id} 未给出降级理由："
                      "无理由的降级无法留痕，拒绝执行")
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_REASON_MISSING
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_REASON_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        # 证据不支持类意见按方法学要求应降到最弱级 E：未降到 E 只登记提醒，
        # 因为是否删除该断言由作者决定，程序不代替作者做取舍。
        if comment.comment_type == COMMENT_UNSUPPORTED \
                and GRADE_RANK[suggested] > GRADE_RANK[WEAKEST_GRADE]:
            violations.append(Violation(
                code=CODE_POLICY_UNSUPPORTED_ABOVE_E,
                severity=SEVERITY_WARNING, subject_id=comment.comment_id,
                detail=(f"意见 {comment.comment_id} 判定证据不支持，但建议级别"
                        f"为 {suggested}（未到 {WEAKEST_GRADE} 级）："
                        "需说明保留该强度的依据，否则应删除该断言")))

        try:
            new_grade, drop = apply_grade_change(current, suggested)
        except UpgradeAttemptError as exc:
            detail = (f"意见 {comment.comment_id} 试图把主张 "
                      f"{claim.claim_id} 从 {current} 级升到 {suggested} 级："
                      "本步骤只做降级，反向升级被拒绝")
            outcome.status = STATUS_BLOCKED_UPGRADE
            outcome.code = CODE_UPGRADE_BLOCKED
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_UPGRADE_BLOCKED, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue
        except GradeScaleError as exc:
            detail = f"意见 {comment.comment_id} 等级变更失败：{exc}"
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = CODE_COMMENT_GRADE_INVALID
            outcome.detail = detail
            violations.append(Violation(
                code=CODE_COMMENT_GRADE_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=detail))
            outcomes.append(outcome)
            continue

        if drop == 0:
            outcome.status = STATUS_NO_CHANGE
            outcome.code = ""
            outcome.detail = (
                f"意见 {comment.comment_id} 的建议级别 {new_grade} 与当前级别"
                "相同，无需降级；本次不改动表述")
            outcome.after_grade = new_grade
            outcome.drop_units = 0
            outcomes.append(outcome)
            continue

        text_ok, text_code, text_detail = validate_revised_text(
            claim.text, comment.revised_text, cfg)
        if not text_ok:
            outcome.status = STATUS_BLOCKED_INVALID
            outcome.code = text_code
            outcome.detail = f"意见 {comment.comment_id}：{text_detail}"
            violations.append(Violation(
                code=text_code, severity=SEVERITY_BLOCKING,
                subject_id=comment.comment_id, detail=outcome.detail))
            outcomes.append(outcome)
            continue

        seq += 1
        before_text = claim.text
        after_text = str(comment.revised_text)
        hedge_before = hedge_markers_in(before_text)
        hedge_after = hedge_markers_in(after_text)
        trace_needed = is_e_transition(current, new_grade)
        history_entry = build_trace_entry(
            seq, claim, comment, current, new_grade, ts, before_text, after_text)
        claim.history.append(history_entry)
        claim.grade = new_grade
        claim.text = after_text

        log_entry = ChangeLogEntry(
            seq=seq,
            claim_id=claim.claim_id,
            comment_id=comment.comment_id,
            prev_grade=current,
            new_grade=new_grade,
            prev_text_sha256=sha256_text(before_text),
            new_text_sha256=sha256_text(after_text),
            reason=comment.reason,
            ts=ts,
            prev_hash=prev_hash,
        )
        log_entry.entry_hash = sha256_obj(chain_payload(log_entry.to_dict()))
        prev_hash = log_entry.entry_hash
        change_log.append(log_entry)

        record = DowngradeRecord(
            record_id=f"DG-{len(records) + 1:03d}",
            comment_id=comment.comment_id,
            claim_id=claim.claim_id,
            before_grade=current,
            after_grade=new_grade,
            drop_units=drop,
            before_text=before_text,
            after_text=after_text,
            reason=comment.reason,
            comment_type=comment.comment_type,
            similarity=round(text_similarity(before_text, after_text), 12),
            edit_distance=levenshtein(normalize_text(before_text),
                                      normalize_text(after_text)),
            normalized_edit_distance=round(
                normalized_edit_distance(before_text, after_text), 12),
            hedge_before=hedge_before,
            hedge_after=hedge_after,
            hedge_added=max(0, len(hedge_after) - len(hedge_before)),
            e_grade_trace=trace_needed,
            change_seq=seq,
            ts=ts,
        )
        records.append(record)

        outcome.status = STATUS_APPLIED
        outcome.code = ""
        outcome.detail = (
            f"已按意见 {comment.comment_id} 把主张 {claim.claim_id} 从 "
            f"{current} 级降到 {new_grade} 级（降 {drop} 档）")
        outcome.record_id = record.record_id
        outcome.after_grade = new_grade
        outcome.drop_units = drop
        outcomes.append(outcome)

        if text_code == CODE_TEXT_SHRUNK:
            violations.append(Violation(
                code=CODE_TEXT_SHRUNK, severity=SEVERITY_WARNING,
                subject_id=comment.comment_id,
                detail=f"意见 {comment.comment_id}：{text_detail}"))
        if bool(cfg.get("require_hedge_marker")):
            threshold = parse_grade(cfg.get("hedge_required_at_or_below")) \
                or "C"
            if GRADE_RANK[new_grade] <= GRADE_RANK[threshold] \
                    and not hedge_after:
                violations.append(Violation(
                    code=CODE_HEDGE_MISSING, severity=SEVERITY_WARNING,
                    subject_id=comment.comment_id,
                    detail=(f"意见 {comment.comment_id} 把主张降到 {new_grade}"
                            " 级，但修订表述不含不确定性措辞，"
                            "需补写限定语")))

    claims_after = [state[normalize_token(claim.claim_id)].clone()
                    for claim in claims_before]
    violations = sort_violations(violations)
    e_traces = collect_e_traces(claims_after, records)
    summary = compute_summary(claims_before, claims_after, comments, outcomes,
                             records, change_log, violations)
    chain_check = {
        "ok": True,
        "length": len(change_log),
        "genesis": genesis,
        "head": prev_hash,
    }
    append_only_check = check_append_only(claims_before, claims_after,
                                          change_log)
    if not append_only_check.get("ok") and raise_on_blocking:
        # 日志重放不出降级后的状态说明程序本身写坏了日志，属程序错误，
        # 不能伪装成"材料不合规"继续产出。
        problems = list(append_only_check.get("problems", []))
        raise RecomputeMismatchError(
            "变更日志重放与降级后状态不一致：" + "; ".join(problems[:3]))

    blocking = [item for item in violations
                if item.severity == SEVERITY_BLOCKING]
    if blocking and raise_on_blocking:
        codes = sorted({item.code for item in blocking})
        raise DowngradeStructureError(
            "降级批次存在阻断级缺陷：" + ", ".join(codes)
            + f"（共 {len(blocking)} 条）", blocking)

    bundle = DowngradeBundle(
        config=cfg,
        run_ts=ts,
        claims_before=[claim.clone() for claim in claims_before],
        claims_after=claims_after,
        comments=comments,
        outcomes=outcomes,
        records=records,
        change_log=change_log,
        e_traces=e_traces,
        summary=summary,
        violations=violations,
        chain_check=chain_check,
        append_only_check=append_only_check,
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )
    bundle.recompute_check = (
        recompute_bundle(payload, cfg, bundle, ts)
        if with_recompute else
        {"ok": True, "skipped": True,
         "checked_records": len(records),
         "checked_outcomes": len(outcomes),
         "checked_claims": len(claims_after),
         "mismatches": []})
    return bundle


def collect_e_traces(claims_after: Sequence[ClaimState],
                     records: Sequence[DowngradeRecord]) \
        -> list[dict[str, Any]]:
    """从 Claim 历史里收集 E 级留痕，并与降级记录按日志序号对齐。"""
    by_seq = {record.change_seq: record for record in records}
    traces: list[dict[str, Any]] = []
    for claim in claims_after:
        for index, entry in enumerate(claim.history):
            if str(entry.get("kind", "")) != "E_GRADE_TRACE":
                continue
            seq = int(_as_optional_int(entry.get("seq")) or 0)
            record = by_seq.get(seq)
            matched = bool(
                record is not None
                and record.e_grade_trace
                and normalize_token(record.claim_id)
                == normalize_token(claim.claim_id))
            traces.append({
                "claim_id": claim.claim_id,
                "history_index": index,
                "seq": seq,
                "source_comment_id": str(
                    entry.get("source_comment_id", "")),
                "prev_grade": str(entry.get("prev_grade", "")),
                "new_grade": str(entry.get("new_grade", "")),
                "reason": str(entry.get("reason", "")),
                "ts": str(entry.get("ts", "")),
                "record_id": record.record_id if record is not None else "",
                "matched_record": matched,
            })
    return sorted(traces, key=lambda item: (item["seq"], item["claim_id"]))


def check_append_only(claims_before: Sequence[ClaimState],
                      claims_after: Sequence[ClaimState],
                      change_log: Sequence[ChangeLogEntry]) \
        -> dict[str, Any]:
    """追加式日志的三重核对：序号连续、可重放、历史前缀未被改写。"""
    ordered = sorted(change_log, key=lambda item: item.seq)
    seq_ok = [item.seq for item in ordered] == list(
        range(1, len(ordered) + 1))
    replay = replay_change_log(claims_before, ordered)
    after_index = {normalize_token(item.claim_id): item
                   for item in claims_after}
    grade_match = all(
        after_index.get(normalize_token(claim_id)) is not None
        and after_index[normalize_token(claim_id)].canonical_grade() == grade
        for claim_id, grade in replay["grades"].items())
    text_match = all(
        after_index.get(normalize_token(claim_id)) is not None
        and sha256_text(after_index[normalize_token(claim_id)].text) == digest
        for claim_id, digest in replay["texts"].items())
    prefix_ok = True
    prefix_detail: list[str] = []
    before_index = {normalize_token(item.claim_id): item
                    for item in claims_before}
    for claim in claims_after:
        original = before_index.get(normalize_token(claim.claim_id))
        if original is None:
            prefix_ok = False
            prefix_detail.append(f"{claim.claim_id}: 降级后出现未知主张")
            continue
        keep = len(original.history)
        if claim.history[:keep] != original.history:
            prefix_ok = False
            prefix_detail.append(
                f"{claim.claim_id}: 既有历史条目被改写或删除")
    monotone = all(entry.drop_units() > 0 for entry in ordered)
    problems: list[str] = list(replay["problems"])
    if not seq_ok:
        problems.append("变更日志序号不连续")
    if not monotone:
        problems.append("变更日志存在非降级条目（降档数不大于 0）")
    if not prefix_ok:
        problems.extend(prefix_detail)
    return {
        "ok": seq_ok and monotone and prefix_ok and not replay["problems"]
        and grade_match and text_match,
        "log_length": len(ordered),
        "seq_ok": seq_ok,
        "monotone_drop": monotone,
        "replay_grade_match": grade_match,
        "replay_text_hash_match": text_match,
        "history_prefix_preserved": prefix_ok,
        "problems": problems,
    }


def replay_change_log(claims_before: Sequence[ClaimState],
                      entries: Sequence[ChangeLogEntry]) -> dict[str, Any]:
    """从降级前状态按日志逐条重放，独立重建降级后的等级与文本摘要。"""
    grades: dict[str, str] = {}
    texts: dict[str, str] = {}
    for claim in claims_before:
        key = normalize_token(claim.claim_id)
        grades[key] = claim.canonical_grade()
        texts[key] = sha256_text(claim.text)
    problems: list[str] = []
    for entry in sorted(entries, key=lambda item: item.seq):
        key = normalize_token(entry.claim_id)
        if key not in grades:
            problems.append(
                f"第 {entry.seq} 条日志指向未知主张 {entry.claim_id!r}")
            continue
        if entry.prev_grade != grades[key]:
            problems.append(
                f"第 {entry.seq} 条日志的前级 {entry.prev_grade} 与重放状态 "
                f"{grades[key]} 不一致")
        if entry.drop_units() <= 0:
            problems.append(
                f"第 {entry.seq} 条日志不是降级（"
                f"{entry.prev_grade}->{entry.new_grade}）")
        grades[key] = entry.new_grade
        texts[key] = entry.new_text_sha256
    return {"grades": grades, "texts": texts, "problems": problems}


def verify_change_log(rows: Sequence[Mapping[str, Any]], genesis: str) \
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
        expected = sha256_obj(chain_payload(row))
        if str(row.get("entry_hash", "")) != expected:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）记录哈希不可复算")
        prev = str(row.get("entry_hash", ""))
    seqs = [int(_as_optional_int(row.get("seq")) or 0) for row in ordered]
    return {
        "ok": not mismatches and bool(rows) and seqs == list(
            range(1, len(ordered) + 1)),
        "length": len(ordered),
        "genesis": genesis,
        "head": prev,
        "mismatches": mismatches,
    }


def compute_summary(claims_before: Sequence[ClaimState],
                    claims_after: Sequence[ClaimState],
                    comments: Sequence[RedTeamComment],
                    outcomes: Sequence[CommentOutcome],
                    records: Sequence[DowngradeRecord],
                    change_log: Sequence[ChangeLogEntry],
                    violations: Sequence[Violation]) -> DowngradeSummary:
    """总账：意见处置构成、等级分布、降档量、留痕数、措辞与相似度。"""
    applied = sum(1 for item in outcomes if item.status == STATUS_APPLIED)
    no_change = sum(1 for item in outcomes if item.status == STATUS_NO_CHANGE)
    blocked_upgrade = sum(1 for item in outcomes
                          if item.status == STATUS_BLOCKED_UPGRADE)
    blocked_invalid = sum(1 for item in outcomes
                          if item.status == STATUS_BLOCKED_INVALID)
    blocked = blocked_upgrade + blocked_invalid

    counts_before = {grade: 0 for grade in GRADE_ORDER}
    for claim in claims_before:
        parsed = claim.canonical_grade()
        if parsed:
            counts_before[parsed] += 1
    counts_after = {grade: 0 for grade in GRADE_ORDER}
    for claim in claims_after:
        parsed = claim.canonical_grade()
        if parsed:
            counts_after[parsed] += 1

    ranks_before = [GRADE_RANK[claim.canonical_grade()]
                    for claim in claims_before if claim.canonical_grade()]
    ranks_after = [GRADE_RANK[claim.canonical_grade()]
                   for claim in claims_after if claim.canonical_grade()]

    transitions: dict[str, int] = {}
    for record in records:
        key = transition_key(record.before_grade, record.after_grade)
        transitions[key] = transitions.get(key, 0) + 1

    drops = [record.drop_units for record in records]
    total_drop = sum(drops)
    hedge_records = sum(1 for record in records if record.hedge_after)
    hedge_added_records = sum(1 for record in records
                             if record.hedge_added > 0)
    text_changed = sum(
        1 for record in records
        if normalize_text(record.before_text)
        != normalize_text(record.after_text))
    changed_claims = {normalize_token(record.claim_id) for record in records}
    touched_claims = {normalize_token(item.claim_id) for item in comments}
    trace_total = sum(1 for record in records if record.e_grade_trace)
    weakest_after = counts_after.get(WEAKEST_GRADE, 0)
    mean_rank_before = _mean([float(x) for x in ranks_before])
    mean_rank_after = _mean([float(x) for x in ranks_after])
    blocking_count = sum(1 for item in violations
                         if item.severity == SEVERITY_BLOCKING)
    warning_count = sum(1 for item in violations
                        if item.severity == SEVERITY_WARNING)
    outcome_total = len(outcomes)
    return DowngradeSummary(
        claim_total=len(claims_before),
        comment_total=len(comments),
        outcome_total=outcome_total,
        applied_total=applied,
        no_change_total=no_change,
        blocked_total=blocked,
        blocked_upgrade_total=blocked_upgrade,
        blocked_invalid_total=blocked_invalid,
        e_reaching_total=trace_total,
        e_trace_total=trace_total,
        total_drop_units=total_drop,
        mean_drop=round(safe_ratio(total_drop, len(records)), 12),
        max_drop=(max(drops) if drops else 0),
        mean_rank_before=round(mean_rank_before, 12),
        mean_rank_after=round(mean_rank_after, 12),
        mean_overall_drop=round(mean_rank_before - mean_rank_after, 12),
        grade_counts_before=counts_before,
        grade_counts_after=counts_after,
        transition_counts=dict(sorted(transitions.items())),
        claims_changed=len(changed_claims),
        claims_unchanged=len(claims_before) - len(changed_claims),
        coverage_claims=len(touched_claims & {
            normalize_token(claim.claim_id) for claim in claims_before}),
        coverage_ratio=round(safe_ratio(
            len(touched_claims & {normalize_token(claim.claim_id)
                                  for claim in claims_before}),
            len(claims_before)), 12),
        hedge_records=hedge_records,
        hedge_added_records=hedge_added_records,
        hedge_coverage=round(safe_ratio(hedge_added_records,
                                        len(records)), 12),
        text_changed_total=text_changed,
        mean_similarity=round(_mean([record.similarity
                                     for record in records]), 12),
        mean_normalized_edit=round(_mean(
            [record.normalized_edit_distance for record in records]), 12),
        change_log_length=len(change_log),
        blocking_count=blocking_count,
        warning_count=warning_count,
        weakest_after_total=weakest_after,
        accounted=(applied + no_change + blocked == len(comments)),
    )


def recompute_bundle(payload: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: DowngradeBundle,
                     run_ts: str) -> dict[str, Any]:
    """独立第二遍：同输入同时间戳重跑，逐项比对记录、总账、链头与违规。"""
    fresh = plan_downgrades(payload, config=config, run_ts=run_ts,
                           raise_on_blocking=False, with_recompute=False)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh.records] \
            != [item.to_dict() for item in reference.records]:
        mismatches.append("降级记录与重算不一致")
    if [item.to_dict() for item in fresh.outcomes] \
            != [item.to_dict() for item in reference.outcomes]:
        mismatches.append("意见处置结果与重算不一致")
    if [item.to_dict() for item in fresh.claims_after] \
            != [item.to_dict() for item in reference.claims_after]:
        mismatches.append("降级后 Claim 记录与重算不一致")
    if [item.to_dict() for item in fresh.change_log] \
            != [item.to_dict() for item in reference.change_log]:
        mismatches.append("变更日志与重算不一致")
    if fresh.e_traces != reference.e_traces:
        mismatches.append("E 级留痕清单与重算不一致")
    if round_floats(fresh.summary.to_dict()) \
            != round_floats(reference.summary.to_dict()):
        mismatches.append("总账与重算不一致")
    if fresh.log_head() != reference.log_head():
        mismatches.append("变更日志链头与重算不一致")
    if fresh.genesis() != reference.genesis():
        mismatches.append("变更日志链起点与重算不一致")
    if [item.to_dict() for item in fresh.violations] \
            != [item.to_dict() for item in reference.violations]:
        mismatches.append("违规清单与重算不一致")
    if round_floats(fresh.append_only_check) \
            != round_floats(reference.append_only_check):
        mismatches.append("追加式核对结果与重算不一致")
    return {
        "ok": not mismatches,
        "checked_claims": len(fresh.claims_after),
        "checked_outcomes": len(fresh.outcomes),
        "checked_records": len(fresh.records),
        "checked_log_entries": len(fresh.change_log),
        "mismatches": mismatches,
        "recomputed_head": fresh.log_head(),
    }


# ---------------------------------------------------------------------------
# 8. 破坏性探针：证明拦截器会触发，而不是恒返回放行
# ---------------------------------------------------------------------------


def run_detector_probes(payload: Mapping[str, Any],
                        config: Mapping[str, Any],
                        run_ts: str) -> dict[str, Any]:
    """对输入副本做九处故意破坏，逐项核对期望的违规代码是否出现。"""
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
            probe_bundle = plan_downgrades(
                candidate, config=probe_config, run_ts=run_ts,
                raise_on_blocking=False, with_recompute=False)
        except (DowngradeInputError, ValueError) as exc:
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
        outcome_codes = sorted({item.code for item in probe_bundle.outcomes
                                if item.code})
        observed = sorted(set(blocking_codes) | set(warning_codes)
                          | set(outcome_codes))
        probes.append({
            "probe": name,
            "expected_code": expected_code,
            "fired": expected_code in observed,
            "codes": observed,
            "blocking_codes": blocking_codes,
            "warning_codes": warning_codes,
            "outcome_codes": outcome_codes,
            "blocking_count": len(probe_bundle.blocking()),
            "applied_count": probe_bundle.summary.applied_total,
        })

    def set_upgrade(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC02")
        row["suggested_grade"] = "A"

    def blank_reason(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC04")
        row["reason"] = "   "

    def drift_grade(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC01")
        row["original_grade"] = "B"

    def identical_text(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC04")
        claim = _payload_claim(candidate, str(row["claim_id"]))
        row["revised_text"] = claim["text"]

    def drop_text(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC07")
        row["revised_text"] = ""

    def unknown_claim(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC10")
        row["claim_id"] = "SC404"

    def invalid_grade(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC01")
        row["suggested_grade"] = "Z"

    def unsupported_above_e(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC03")
        row["suggested_grade"] = "D"

    def short_text(candidate: dict[str, Any]) -> None:
        row = _payload_comment(candidate, "RC02")
        row["revised_text"] = "短句"

    add("upgrade_attempt", CODE_UPGRADE_BLOCKED, set_upgrade)
    add("missing_reason", CODE_REASON_MISSING, blank_reason)
    add("grade_drift", CODE_GRADE_DRIFT, drift_grade)
    add("identical_revised_text", CODE_REVISED_TEXT_IDENTICAL, identical_text)
    add("missing_revised_text", CODE_REVISED_TEXT_MISSING, drop_text)
    add("unknown_claim", CODE_COMMENT_CLAIM_UNKNOWN, unknown_claim)
    add("invalid_grade", CODE_COMMENT_GRADE_INVALID, invalid_grade)
    add("unsupported_above_e", CODE_POLICY_UNSUPPORTED_ABOVE_E,
        unsupported_above_e)
    add("short_revised_text", CODE_REVISED_TEXT_TOO_SHORT, short_text)

    fired = sum(1 for item in probes if item["fired"])
    return {
        "probe_count": len(probes),
        "fired_count": fired,
        "all_fired": fired == len(probes) and bool(probes),
        "probes": probes,
    }


# ---------------------------------------------------------------------------
# 9. 输入装载与上游交叉核对（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 079_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise DowngradeInputError("079_input 顶层必须是对象")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return dict(payload), config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """上游 078 产物的可用性摘要：只登记事实，不推断其结论。"""
    files = []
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
        "step": getattr(view, "num", 0),
        "available": True,
        "artifact": artifact,
        "files": sorted(files),
    }


def collect_upstream(ctx: Any, comments: Sequence[RedTeamComment]) \
        -> dict[str, Any]:
    """读取 078 红队意见清单做交叉核对；缺失如实记为不可用，不算失败。"""
    view = ctx.upstream(78, optional=True)
    if view is None:
        return {
            "step": 78,
            "available": False,
            "reason": ("上游 078 产物不存在：本批意见未与红队清单做编号交叉核对，"
                       "仅按 079 输入材料执行降级"),
            "files": [],
            "issue_count": 0,
            "issue_ids": [],
            "issue_claim_ids": [],
            "matched_claim_ids": [],
            "comment_reference_ratio": 0.0,
            "cross_checked": False,
        }
    summary = summarize_upstream(view)
    issue_rows: list[dict[str, Any]] = []
    try:
        issue_rows = view.jsonl("078_issues.jsonl")
    except (MissingInputError, FileNotFoundError, ValueError):
        issue_rows = []
    issue_ids = [str(row.get("issue_id", "")).strip()
                 for row in issue_rows if str(row.get("issue_id", "")).strip()]
    issue_claim_ids = sorted({
        str(row.get("claim_id", "")).strip()
        for row in issue_rows if str(row.get("claim_id", "")).strip()})
    known = {normalize_token(item) for item in issue_claim_ids}
    matched = sorted({
        comment.claim_id for comment in comments
        if normalize_token(comment.claim_id) in known})
    total = len(comments)
    return {
        "step": 78,
        "available": True,
        "artifact": summary["artifact"],
        "files": summary["files"],
        "issue_count": len(issue_rows),
        "issue_ids": sorted(issue_ids),
        "issue_claim_ids": issue_claim_ids,
        "matched_claim_ids": matched,
        "comment_reference_ratio": round(safe_ratio(len(matched), total), 12),
        "cross_checked": bool(issue_rows),
        "reason": ("上游 078 意见明细可用，已按其主张编号做交叉核对"
                   if issue_rows else
                   "上游 078 主产物存在但意见明细不可读，未做编号交叉核对"),
    }


# ---------------------------------------------------------------------------
# 10. 主产物与配套产物渲染（全部由结构化结果驱动，不写结论性文字）
# ---------------------------------------------------------------------------


def render_grade_reference_table() -> str:
    rows = [[grade, GRADE_RANK[grade], GRADE_LABELS[grade], grade_short(grade)]
            for grade in GRADE_ORDER]
    return io.markdown_table(
        ["等级", "秩", "口径", "简称"],
        rows)


def render_distribution_table(bundle: DowngradeBundle) -> str:
    summary = bundle.summary
    rows = []
    for grade in GRADE_ORDER:
        before = summary.grade_counts_before.get(grade, 0)
        after = summary.grade_counts_after.get(grade, 0)
        rows.append([grade, before, after, after - before])
    rows.append(["合计", sum(summary.grade_counts_before.values()),
                 sum(summary.grade_counts_after.values()),
                 sum(summary.grade_counts_after.values())
                 - sum(summary.grade_counts_before.values())])
    return io.markdown_table(["等级", "降级前", "降级后", "变化"], rows)


def render_transition_table(bundle: DowngradeBundle) -> str:
    counts = bundle.summary.transition_counts
    rows = [[key, counts.get(key, 0)] for key in sorted(counts)]
    if not rows:
        return "本批次没有执行任何降级。\n"
    return io.markdown_table(["等级迁移", "条数"], rows)


def render_overview_section(bundle: DowngradeBundle, upstream: Mapping[str, Any],
                            ctx: Any) -> list[str]:
    spec = spec_of(STEP_NUM)
    summary = bundle.summary
    lines: list[str] = []
    lines.append(f"- 步骤：{spec.number}/100 · `{spec.slug}`")
    lines.append(f"- 运行模式：`{getattr(ctx, 'mode', 'offline')}`")
    lines.append(f"- 职责：{spec.duty}")
    lines.append(f"- 输入：{spec.inputs}；本批读取 `{INPUT_NAME}.json`")
    lines.append(f"- 输出：{spec.outputs}")
    lines.append(f"- 验收：{spec.acceptance}")
    lines.append(f"- 批次时间戳：`{bundle.run_ts}`")
    lines.append(
        f"- 数据来源：`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`"
        + (f"（{bundle.notice}）" if bundle.notice else ""))
    lines.append("")
    lines.append(io.markdown_table(
        ["口径项", "数值"],
        [["主张条数", summary.claim_total],
         ["红队意见条数", summary.comment_total],
         ["已执行降级", summary.applied_total],
         ["级别未变", summary.no_change_total],
         ["被阻断意见", summary.blocked_total],
         ["其中反向升级拦截", summary.blocked_upgrade_total],
         ["其中材料阻断", summary.blocked_invalid_total],
         ["E 级留痕条数", summary.e_trace_total],
         ["累计降档数", summary.total_drop_units],
         ["涉及主张条数", summary.claims_changed],
         ["阻断级缺陷", summary.blocking_count],
         ["提醒级缺陷", summary.warning_count]]))
    lines.append("")
    lines.append("本步只执行级别的可审计变更与前后对照：修订表述必须由输入给出，"
                 "程序不代写句子；降级后是否可投稿仍由第 080 步导师确认。")
    lines.append("")
    lines.append(f"上游 078 交叉核对：`{'可用' if upstream.get('available') else '不可用'}`"
                 f" · {upstream.get('reason', '')}")
    return lines


def render_scale_section(bundle: DowngradeBundle) -> list[str]:
    summary = bundle.summary
    lines = [
        "等级是有序枚举，秩越大主张越强；降级只能沿秩减小的方向进行。",
        "",
        render_grade_reference_table(),
        "",
        render_distribution_table(bundle),
        "",
        "平均等级秩：降级前 "
        f"{fmt_number(summary.mean_rank_before)}，降级后 "
        f"{fmt_number(summary.mean_rank_after)}，整体均值下降 "
        f"{fmt_number(summary.mean_overall_drop)}。",
        "",
        "执行过的等级迁移：",
        "",
        render_transition_table(bundle),
        "",
        f"降档总数 {summary.total_drop_units} 档，单条最大降幅 "
        f"{summary.max_drop} 档，平均每条降级 "
        f"{fmt_number(summary.mean_drop)} 档。",
    ]
    return lines


def render_compare_section(bundle: DowngradeBundle) -> list[str]:
    if not bundle.records:
        return ["本批次没有真正执行的降级，故无前后对照记录。\n"]
    rows = []
    for record in bundle.records:
        rows.append([
            record.record_id, record.comment_id, record.claim_id,
            record.before_grade, record.after_grade, record.drop_units,
            display_text(record.before_text), display_text(record.after_text),
            display_text(record.reason),
        ])
    lines = [
        f"共 {len(bundle.records)} 条降级，每条都给出降级前后等级与表述原文；"
        "记录编号与 CSV、JSON 主产物一一对应。",
        "",
        io.markdown_table(
            ["记录", "意见", "主张", "前级", "后级", "降档",
             "降级前表述", "降级后表述", "理由"],
            rows),
    ]
    return lines


def render_e_trace_section(bundle: DowngradeBundle) -> list[str]:
    lines: list[str] = []
    traces = len(bundle.e_traces)
    lines.append(
        f"本批次有 {bundle.summary.e_reaching_total} 条降级落到最弱级 "
        f"{WEAKEST_GRADE}，Claim 记录中对应 {traces} 条 "
        "`E_GRADE_TRACE` 留痕条目。留痕字段固定为 "
        f"{'、'.join(TRACE_FIELDS)}。")
    lines.append("")
    if not bundle.e_traces:
        lines.append("本批次没有跨到 E 级的级别变化，故无留痕条目。")
        lines.append("")
        return lines
    rows = []
    for trace in bundle.e_traces:
        rows.append([
            trace["claim_id"], trace["seq"], trace["source_comment_id"],
            f"{trace['prev_grade']}->{trace['new_grade']}",
            trace["record_id"], display_text(trace["reason"]), trace["ts"],
            "对齐" if trace["matched_record"] else "未对齐",
        ])
    lines.append(io.markdown_table(
        ["主张", "日志序号", "来源意见", "等级变化", "降级记录", "理由",
         "时间戳", "记录对齐"],
        rows))
    return lines


def render_blocked_section(bundle: DowngradeBundle) -> list[str]:
    lines: list[str] = []
    no_change = [item for item in bundle.outcomes
                 if item.status == STATUS_NO_CHANGE]
    blocked = [item for item in bundle.outcomes if item.is_blocked()]
    lines.append(f"级别未变 {len(no_change)} 条，被阻断 {len(blocked)} 条。")
    lines.append("")
    if no_change:
        lines.append(io.markdown_table(
            ["意见", "主张", "状态", "说明"],
            [[item.comment_id, item.claim_id,
              OUTCOME_STATUS_LABELS.get(item.status, ""),
              display_text(item.detail)] for item in no_change]))
        lines.append("")
    if blocked:
        lines.append("被阻断的意见（未改动任何主张状态）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["意见", "主张", "状态", "违规代码", "说明"],
            [[item.comment_id, item.claim_id,
              OUTCOME_STATUS_LABELS.get(item.status, ""),
              item.code, display_text(item.detail)] for item in blocked]))
        lines.append("")
    if not no_change and not blocked:
        lines.append("本批次所有意见都执行了降级。")
        lines.append("")
    return lines


def render_manuscript_section(bundle: DowngradeBundle) -> list[str]:
    lines: list[str] = [
        "以下正文按主张逐条汇总：已降级者使用输入给出的修订表述，未降级者"
        "保留原表述。程序不新增、不改写任何句子。",
        "",
    ]
    changed: dict[str, list[DowngradeRecord]] = {}
    for record in bundle.records:
        changed.setdefault(normalize_token(record.claim_id), []).append(record)
    for claim in bundle.claims_after:
        key = normalize_token(claim.claim_id)
        claim_records = changed.get(key, [])
        lines.append(f"### {claim.claim_id} · {claim.canonical_grade()} 级"
                     f"（{grade_label(claim.canonical_grade())}）")
        lines.append("")
        if claim_records:
            for record in claim_records:
                lines.append(
                    f"- 变更：{record.record_id}（意见 {record.comment_id}），"
                    f"{record.before_grade} -> {record.after_grade}，"
                    f"降 {record.drop_units} 档，日志序号 {record.change_seq}")
        else:
            lines.append("- 变更：本批次未改动该主张")
        lines.append(f"- 当前表述：{display_text(claim.text)}")
        if claim.history:
            lines.append(f"- 历史条目数：{len(claim.history)}")
        lines.append("")
    return lines


def render_hedge_section(bundle: DowngradeBundle) -> list[str]:
    summary = bundle.summary
    lines = [
        "对每条降级比较前后表述的不确定性措辞数量、文本相似度与编辑距离；"
        "这些是书写层面的核对，不构成对主张真假的判断。",
        "",
        f"含不确定性措辞的降级 {summary.hedge_records}/{summary.applied_total} 条，"
        f"措辞净增的降级 {summary.hedge_added_records}/{summary.applied_total} 条，"
        f"覆盖率 {fmt_number(summary.hedge_coverage)}。",
        "",
    ]
    if bundle.records:
        rows = []
        for record in bundle.records:
            rows.append([
                record.record_id, record.claim_id,
                "、".join(record.hedge_before) or "无",
                "、".join(record.hedge_after) or "无",
                record.hedge_added,
                fmt_number(record.similarity),
                record.edit_distance,
                fmt_number(record.normalized_edit_distance),
            ])
        lines.append(io.markdown_table(
            ["记录", "主张", "降级前措辞", "降级后措辞", "净增",
             "相似度", "编辑距离", "归一编辑距离"],
            rows))
    return lines


def render_governance_section(bundle: DowngradeBundle,
                              upstream: Mapping[str, Any],
                              ctx: Any) -> list[str]:
    chain = bundle.chain_check
    append_only = bundle.append_only_check
    recompute = bundle.recompute_check
    lines: list[str] = []
    lines.append("变更日志为追加式：每次级别变化追加一条记录，前驱哈希串成链。")
    lines.append("")
    lines.append(io.markdown_table(
        ["核验项", "结果"],
        [["链起点（genesis）", f"`{chain.get('genesis', '')}`"],
         ["链头（head）", f"`{chain.get('head', '')}`"],
         ["日志条数", chain.get("length", 0)],
         ["序号连续", append_only.get("seq_ok", False)],
         ["逐条严格降级", append_only.get("monotone_drop", False)],
         ["重放等级一致", append_only.get("replay_grade_match", False)],
         ["重放文本摘要一致", append_only.get("replay_text_hash_match", False)],
         ["既有历史前缀保留", append_only.get("history_prefix_preserved", False)],
         ["独立重算", recompute.get("ok", False)],
         ["重算差异项", len(recompute.get("mismatches", []))]]))
    lines.append("")
    lines.append("数据血缘（程序从这些文件读取数据，产物可追溯到具体字节）：")
    lines.append("")
    origins = list(ctx.data_origins)
    if origins:
        lines.append(io.markdown_table(
            ["来源", "路径", "行数", "SHA-256", "类型"],
            [[item.get("name", ""), item.get("path", ""),
              item.get("rows", 0), f"`{item.get('sha256', '')}`",
              item.get("origin", "")] for item in origins]))
    else:
        lines.append("本次运行没有登记任何数据来源，属异常状态。")
    lines.append("")
    lines.append(f"上游 078：`{'可用' if upstream.get('available') else '不可用'}` · "
                 f"{upstream.get('reason', '')}")
    return lines


def render_manuscript_md(bundle: DowngradeBundle,
                         upstream: Mapping[str, Any],
                         ctx: Any) -> str:
    """渲染修订稿 Markdown；章节顺序与 DOC_SECTIONS 严格一致。"""
    sections = [
        ("口径与总览", render_overview_section(bundle, upstream, ctx)),
        ("等级口径与前后分布", render_scale_section(bundle)),
        ("降级前后对照表", render_compare_section(bundle)),
        ("E级留痕清单", render_e_trace_section(bundle)),
        ("未变更与受阻意见", render_blocked_section(bundle)),
        ("降级后修订稿正文", render_manuscript_section(bundle)),
        ("不确定性与措辞核对", render_hedge_section(bundle)),
        ("复核与数据血缘", render_governance_section(bundle, upstream, ctx)),
    ]
    header = [
        f"# 步骤 079 修订稿与降级记录 · {SLUG}",
        "",
        f"> 批次时间戳 `{bundle.run_ts}` · 数据来源 "
        f"`{'SYNTHETIC_SELFTEST' if bundle.synthetic else 'RESEARCHER_INPUT'}`",
        "> 修订表述全部来自输入记录；本文件由程序按结构化结果拼装，不新增句子。",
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


def render_compare_rows(bundle: DowngradeBundle) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in bundle.records:
        rows.append({
            "record_id": record.record_id,
            "comment_id": record.comment_id,
            "claim_id": record.claim_id,
            "before_grade": record.before_grade,
            "after_grade": record.after_grade,
            "drop_units": record.drop_units,
            "before_text": record.before_text,
            "after_text": record.after_text,
            "reason": record.reason,
            "comment_type": record.comment_type,
            "similarity": record.similarity,
            "edit_distance": record.edit_distance,
            "normalized_edit_distance": record.normalized_edit_distance,
            "hedge_added": record.hedge_added,
            "e_grade_trace": int(record.e_grade_trace),
            "change_seq": record.change_seq,
            "ts": record.ts,
        })
    return rows


def render_change_log_rows(bundle: DowngradeBundle) -> list[dict[str, Any]]:
    return [entry.to_dict() for entry in bundle.change_log]


def render_claims_payload(bundle: DowngradeBundle) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "history_fields": list(TRACE_FIELDS),
        "weakest_grade": WEAKEST_GRADE,
        "e_grade_trace_count": len(bundle.e_traces),
        "claims": [item.to_dict() for item in bundle.claims_after],
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
    }


def render_main_payload(bundle: DowngradeBundle,
                        upstream: Mapping[str, Any],
                        ctx: Any,
                        artifact_hashes: Mapping[str, str]) -> dict[str, Any]:
    """主产物：降级记录 JSON（口径 + 前后对照 + 留痕 + 日志 + 总账 + 核验）。"""
    spec = spec_of(STEP_NUM)
    payload = bundle.to_dict()
    payload.update({
        "step": STEP_NUM,
        "slug": SLUG,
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
        "comment_types": list(COMMENT_TYPES),
        "outcome_statuses": list(OUTCOME_STATUSES),
        "trace_fields": list(TRACE_FIELDS),
        "doc_sections": list(DOC_SECTIONS),
        "upstream": dict(upstream),
        "artifact_hashes": {str(k): str(v)
                            for k, v in sorted(artifact_hashes.items())},
        "data_origin": ("SYNTHETIC_SELFTEST" if bundle.synthetic
                        else "RESEARCHER_INPUT"),
        "data_origins": [dict(item) for item in ctx.data_origins],
    })
    return payload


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


def render_verification_payload(bundle: DowngradeBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                probes: Mapping[str, Any],
                                artifact_hashes: Mapping[str, str]) -> \
        dict[str, Any]:
    """核验记录：所有核验项的原始结果，供人工复核与下游追溯。"""
    summary = bundle.summary
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "run_ts": bundle.run_ts,
        "chain_check": dict(bundle.chain_check),
        "append_only_check": dict(bundle.append_only_check),
        "recompute_check": dict(bundle.recompute_check),
        "detector_probes": dict(probes),
        "violation_codes": summarize_violation_codes(bundle.violations),
        "blocking_count": summary.blocking_count,
        "warning_count": summary.warning_count,
        "applied_total": summary.applied_total,
        "e_trace_total": summary.e_trace_total,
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
# 11. 自测辅助：合成材料、断言构造与离线渲染上下文
# ---------------------------------------------------------------------------

SELFTEST_TS = "2020-01-01T00:00:00+00:00"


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


def _violation_codes(bundle: DowngradeBundle) -> set[str]:
    codes = {item.code for item in bundle.violations}
    codes |= {item.code for item in bundle.outcomes if item.code}
    return codes


def _self_test_material() -> dict[str, Any]:
    """自测专用合成材料：结构真实，编号与文本全部为合成，不写入科研产物。

    覆盖：正常降级、连续两次降级同一主张、级别未变、跨到 E 级、
    证据不支持降到 E、从未被触及的主张。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "batch_label": "合成自检批次",
        "thresholds": dict(DEFAULT_CONFIG),
        "claims": [
            {"claim_id": "SC01", "grade": "C",
             "text": "合成表述一：合成分组与合成标记之间存在关联。",
             "evidence_ids": ["SE1"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC02", "grade": "B",
             "text": "合成表述二：合成干预导致合成结局发生变化。",
             "evidence_ids": ["SE2"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC03", "grade": "A",
             "text": "合成表述三：该合成机制可推广到全部合成场景。",
             "evidence_ids": ["SE3"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC04", "grade": "D",
             "text": "合成分组的合成取值高于合成对照。",
             "evidence_ids": ["SE4"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC05", "grade": "C",
             "text": "合成评分与合成等级之间呈单调关系。",
             "evidence_ids": ["SE5"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC06", "grade": "B",
             "text": "合成处理使合成指标升高。",
             "evidence_ids": [], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC07", "grade": "D",
             "text": "合成样本中观察到合成副产物。",
             "evidence_ids": ["SE7"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC08", "grade": "A",
             "text": "合成通路是合成效应的唯一原因。",
             "evidence_ids": ["SE8"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC09", "grade": "C",
             "text": "合成条件改变时合成读数同步变化。",
             "evidence_ids": ["SE9"], "history": [],
             "source": "合成自检材料", "note": ""},
            {"claim_id": "SC10", "grade": "B",
             "text": "合成重复实验给出一致的合成读数。",
             "evidence_ids": ["SE10"],
             "history": [{
                 "kind": "INITIAL_GRADE", "seq": 0, "claim_id": "SC10",
                 "source_comment_id": "", "prev_grade": "", "new_grade": "B",
                 "reason": "合成自检材料的初始登记",
                 "ts": SELFTEST_TS, "prev_text_sha256": "",
                 "new_text_sha256": "",
             }],
             "source": "合成自检材料", "note": ""},
        ],
        "comments": [
            {"comment_id": "RC01", "claim_id": "SC03", "original_grade": "A",
             "suggested_grade": "C", "comment_type": COMMENT_EXTRAPOLATION,
             "reason": "该表述把合成机制外推到全部场景，超出合成子集记录能支持的范围。",
             "revised_text": "在合成子集内，该合成机制可能与合成结局存在关联。",
             "reviewer": "合成审阅人甲", "issued_at": SELFTEST_TS,
             "order_index": 1, "note": ""},
            {"comment_id": "RC02", "claim_id": "SC02", "original_grade": "B",
             "suggested_grade": "D", "comment_type": COMMENT_OVERSTATED,
             "reason": "合成干预与结局的证据为观察性记录，因果方向未被设计支持。",
             "revised_text": "合成干预与合成结局同时出现变化，尚不能判断方向。",
             "reviewer": "合成审阅人甲", "issued_at": SELFTEST_TS,
             "order_index": 2, "note": ""},
            {"comment_id": "RC03", "claim_id": "SC06", "original_grade": "B",
             "suggested_grade": "E", "comment_type": COMMENT_UNSUPPORTED,
             "reason": "该断言无已登记证据，按证据不支持处理，只保留观察记录。",
             "revised_text": "合成处理与合成指标的关系目前仅能作为观察记录，尚未验证。",
             "reviewer": "合成审阅人乙", "issued_at": SELFTEST_TS,
             "order_index": 3, "note": ""},
            {"comment_id": "RC04", "claim_id": "SC01", "original_grade": "C",
             "suggested_grade": "D", "comment_type": COMMENT_OVERSTATED,
             "reason": "合成标记的组间差异未给出方向，关联强度被写成了比较。",
             "revised_text": "合成标记在合成分组中的分布可能不同，差异方向不确定。",
             "reviewer": "合成审阅人乙", "issued_at": SELFTEST_TS,
             "order_index": 4, "note": ""},
            {"comment_id": "RC05", "claim_id": "SC04", "original_grade": "D",
             "suggested_grade": "E", "comment_type": COMMENT_UNCERTAINTY,
             "reason": "合成取值差异仅为记录，缺少不确定性与范围限定。",
             "revised_text": "合成分组的合成取值与合成对照的差异仅为观察记录，不能据此推断。",
             "reviewer": "合成审阅人丙", "issued_at": SELFTEST_TS,
             "order_index": 5, "note": ""},
            {"comment_id": "RC06", "claim_id": "SC05", "original_grade": "C",
             "suggested_grade": "C", "comment_type": COMMENT_WORDING,
             "reason": "复核后认为该表述强度与证据匹配，无需降级。",
             "revised_text": "",
             "reviewer": "合成审阅人丙", "issued_at": SELFTEST_TS,
             "order_index": 6, "note": ""},
            {"comment_id": "RC07", "claim_id": "SC08", "original_grade": "A",
             "suggested_grade": "E", "comment_type": COMMENT_EXTRAPOLATION,
             "reason": "机制断言只来自同时出现的观察，不能支撑通路归因。",
             "revised_text": "合成通路与合成效应可能同时出现，不能排除其他来源，机制尚不能确认。",
             "reviewer": "合成审阅人甲", "issued_at": SELFTEST_TS,
             "order_index": 7, "note": ""},
            {"comment_id": "RC08", "claim_id": "SC10", "original_grade": "B",
             "suggested_grade": "C", "comment_type": COMMENT_OVERSTATED,
             "reason": "第一段合成重复仅支持关联，建议先降到关联级。",
             "revised_text": "合成重复实验的合成读数可能一致，但仅在合成子集内观察到。",
             "reviewer": "合成审阅人乙", "issued_at": SELFTEST_TS,
             "order_index": 8, "note": ""},
            {"comment_id": "RC09", "claim_id": "SC10", "original_grade": "C",
             "suggested_grade": "D", "comment_type": COMMENT_UNCERTAINTY,
             "reason": "同一主张复核显示差异可被合成噪声解释，继续降到描述级。",
             "revised_text": "合成重复实验的合成读数差异可能来自合成噪声，有待更多重复。",
             "reviewer": "合成审阅人丙", "issued_at": SELFTEST_TS,
             "order_index": 9, "note": ""},
            {"comment_id": "RC10", "claim_id": "SC09", "original_grade": "C",
             "suggested_grade": "D", "comment_type": COMMENT_OVERSTATED,
             "reason": "合成读数同步变化缺少方向证据，因果措辞过强。",
             "revised_text": "合成条件改变时合成读数可能同步变化，尚不能确认因果关系。",
             "reviewer": "合成审阅人甲", "issued_at": SELFTEST_TS,
             "order_index": 10, "note": ""},
        ],
    }


def _mutated(payload: Mapping[str, Any],
             comment_id: str, field: str, value: Any) -> dict[str, Any]:
    """返回把某条意见的某个字段改成给定值的深拷贝（自测与探针共用）。"""
    candidate = copy.deepcopy(dict(payload))
    row = _payload_comment(candidate, comment_id)
    row[field] = value
    return candidate


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖等级序、拦截分支、E 级留痕、日志重放与渲染的确定性自测。

    合成材料在本函数体内构造；降级计数、等级分布、留痕条数、链长与渲染
    结果均用人工核算过的已知参考值验证。
    """
    cases: list[dict[str, Any]] = []

    payload = _self_test_material()
    cfg = build_config(payload["thresholds"])
    bundle = plan_downgrades(payload, config=cfg, run_ts=SELFTEST_TS)
    claims_before = [ClaimState.from_dict(row) for row in payload["claims"]]
    comments = [RedTeamComment.from_dict(row) for row in payload["comments"]]
    summary = bundle.summary
    claim_index = {item.claim_id: item for item in bundle.claims_after}

    # --- A. 规格与固定枚举 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 79))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("grade_order_five", list(GRADE_ORDER),
                       ["A", "B", "C", "D", "E"]))
    cases.append(_case("grade_rank_monotone",
                       [GRADE_RANK[g] for g in GRADE_ORDER], [5, 4, 3, 2, 1]))
    cases.append(_case("weakest_grade_is_e", WEAKEST_GRADE, "E"))
    cases.append(_case("doc_sections_count", len(DOC_SECTIONS), 8))
    cases.append(_case("comment_types_count", len(COMMENT_TYPES), 5))
    cases.append(_case("outcome_status_count", len(OUTCOME_STATUSES), 4))
    cases.append(_case("trace_fields_count", len(TRACE_FIELDS), 10))

    # --- B. 等级内核（含已知参考值与异常分支） ---
    cases.append(_case("parse_grade_lower", parse_grade("b"), "B"))
    cases.append(_case("parse_grade_suffix", parse_grade("E级"), "E"))
    cases.append(_case("parse_grade_chinese", parse_grade("关联"), "C"))
    cases.append(_case("parse_grade_invalid", parse_grade("Z"), None))
    cases.append(_case("parse_grade_rejects_number", parse_grade(3), None))
    cases.append(_case("parse_grade_rejects_bool", parse_grade(True), None))
    cases.append(_case("grade_rank_a", grade_rank("A"), 5))
    cases.append(_case("grade_rank_invalid", grade_rank("Q"), None))
    cases.append(_case("weaker_or_equal_true", is_weaker_or_equal("D", "C"),
                       True))
    cases.append(_case("weaker_or_equal_false", is_weaker_or_equal("B", "C"),
                       False))
    cases.append(_case("grade_distance_ae", grade_distance("A", "E"), 4))
    cases.append(_case("e_transition_after", is_e_transition("C", "E"), True))
    cases.append(_case("e_transition_false", is_e_transition("A", "C"), False))
    cases.append(_case("apply_change_known", apply_grade_change("A", "C"),
                       ("C", 2)))
    cases.append(_case("apply_change_same", apply_grade_change("D", "D"),
                       ("D", 0)))
    cases.append(_case(
        "apply_change_upgrade_raises",
        _expect_raises(lambda: apply_grade_change("C", "A"),
                       UpgradeAttemptError), True))
    cases.append(_case(
        "apply_change_invalid_raises",
        _expect_raises(lambda: apply_grade_change("C", "Z"),
                       GradeScaleError), True))
    cases.append(_case("grade_label_e", grade_label("E"),
                       "仅记录或不确定表述"))

    # --- C. 文本与哈希内核（已知参考值） ---
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223"
                       "b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abcd"), 4))
    cases.append(_case("jaccard_known_value",
                       round(jaccard("ab cd", "ab ef"), 6), round(1 / 3, 6)))
    cases.append(_case("normalize_text_collapses_space",
                       normalize_text("  a   b  "), "a b"))
    cases.append(_case("normalize_token_strips_separators",
                       normalize_token(" RT-01 / x "), "rt01x"))
    cases.append(_case("text_length_ignores_space",
                       text_length(" 合成表述 "), 4))
    cases.append(_case("hedge_markers_known",
                       hedge_markers_in("合成分组可能与合成标记相关"), ["可能"]))
    cases.append(_case("hedge_markers_absent",
                       hedge_markers_in("合成分组取值升高"), []))
    cases.append(_case("text_similarity_identical",
                       text_similarity("合成读数", "合成读数"), 1.0))
    cases.append(_case("normalized_edit_distance_quarter",
                       normalized_edit_distance("abcd", "abce"), 0.25))
    cases.append(_case("is_sha256_hex_true",
                       is_sha256_hex(sha256_text("x")), True))
    cases.append(_case("is_sha256_hex_false", is_sha256_hex("xyz"), False))
    cases.append(_case("fmt_number_none", fmt_number(None), "—"))
    cases.append(_case("safe_ratio_known", safe_ratio(1, 4), 0.25))
    cases.append(_case("safe_ratio_zero_denominator", safe_ratio(3, 0), 0.0))
    cases.append(_case("round_floats_removes_noise",
                       round_floats({"x": 0.1 + 0.2}),
                       {"x": round(0.1 + 0.2, 12)}))
    cases.append(_case("validate_revised_text_missing",
                       validate_revised_text("合成读数", "", cfg)[1],
                       CODE_REVISED_TEXT_MISSING))
    cases.append(_case("validate_revised_text_identical",
                       validate_revised_text(
                           "合成读数与合成标记同步变化。",
                           "合成读数与合成标记同步变化。", cfg)[1],
                       CODE_REVISED_TEXT_IDENTICAL))
    cases.append(_case("validate_revised_text_short",
                       validate_revised_text("合成读数", "短句", cfg)[1],
                       CODE_REVISED_TEXT_TOO_SHORT))
    cases.append(_case("validate_revised_text_ok",
                       validate_revised_text(
                           "合成读数升高。",
                           "合成读数可能升高，尚不能确认。", cfg)[:2],
                       (True, "")))

    # --- D. JSON 往返一致 ---
    claim = claims_before[0]
    cases.append(_case("claim_roundtrip",
                       ClaimState.from_dict(claim.to_dict()).to_dict(),
                       claim.to_dict()))
    comment = comments[0]
    cases.append(_case("comment_roundtrip",
                       RedTeamComment.from_dict(comment.to_dict()).to_dict(),
                       comment.to_dict()))
    record = bundle.records[0]
    cases.append(_case("record_roundtrip",
                       DowngradeRecord.from_dict(record.to_dict()).to_dict(),
                       record.to_dict()))
    entry = bundle.change_log[0]
    cases.append(_case("change_log_roundtrip",
                       ChangeLogEntry.from_dict(entry.to_dict()).to_dict(),
                       entry.to_dict()))
    cases.append(_case("summary_roundtrip",
                       DowngradeSummary.from_dict(
                           summary.to_dict()).to_dict(),
                       summary.to_dict()))
    cases.append(_case("bundle_roundtrip",
                       DowngradeBundle.from_dict(
                           bundle.to_dict()).to_dict(),
                       bundle.to_dict()))

    # --- E. 引擎已知参考值 ---
    cases.append(_case("applied_total", summary.applied_total, 9))
    cases.append(_case("no_change_total", summary.no_change_total, 1))
    cases.append(_case("blocked_total", summary.blocked_total, 0))
    cases.append(_case("e_trace_total", summary.e_trace_total, 3))
    cases.append(_case("total_drop_units", summary.total_drop_units, 16))
    cases.append(_case("grade_counts_before", summary.grade_counts_before,
                       {"A": 2, "B": 3, "C": 3, "D": 2, "E": 0}))
    cases.append(_case("grade_counts_after", summary.grade_counts_after,
                       {"A": 0, "B": 0, "C": 2, "D": 5, "E": 3}))
    cases.append(_case("transition_c_to_d",
                       summary.transition_counts.get("C->D", 0), 3))
    cases.append(_case("transition_a_to_e",
                       summary.transition_counts.get("A->E", 0), 1))
    cases.append(_case("mean_rank_before", summary.mean_rank_before, 3.5))
    cases.append(_case("mean_rank_after", summary.mean_rank_after, 1.9))
    cases.append(_case("mean_overall_drop", summary.mean_overall_drop, 1.6))
    cases.append(_case("mean_drop_known", summary.mean_drop,
                       round(16 / 9, 12)))
    cases.append(_case("max_drop", summary.max_drop, 4))
    cases.append(_case("claims_changed", summary.claims_changed, 8))
    cases.append(_case("coverage_ratio", summary.coverage_ratio, 0.9))
    cases.append(_case("change_log_length", len(bundle.change_log), 9))
    cases.append(_case("chain_head_is_sha256",
                       is_sha256_hex(bundle.log_head()), True))
    cases.append(_case("append_only_ok",
                       bundle.append_only_check.get("ok"), True))
    cases.append(_case("history_prefix_preserved",
                       bundle.append_only_check.get(
                           "history_prefix_preserved"), True))
    cases.append(_case("sc10_history_length",
                       len(claim_index["SC10"].history), 3))
    cases.append(_case("sc06_trace_source",
                       [item.get("source_comment_id")
                        for item in claim_index["SC06"].history
                        if item.get("kind") == "E_GRADE_TRACE"], ["RC03"]))
    cases.append(_case("every_record_has_comparison",
                       all(item.has_comparison() for item in bundle.records),
                       True))
    cases.append(_case("every_record_strict_downgrade",
                       all(item.is_strict_downgrade()
                           for item in bundle.records), True))
    cases.append(_case("hedge_records", summary.hedge_records, 9))
    cases.append(_case("blocking_and_warning_counts",
                       (summary.blocking_count, summary.warning_count), (0, 1)))
    cases.append(_case("outcomes_accounted", summary.accounted, True))
    cases.append(_case("outcome_status_tally",
                       [summary.applied_total, summary.no_change_total,
                        summary.blocked_total], [9, 1, 0]))
    cases.append(_case("e_traces_sorted_by_seq",
                       [item["claim_id"] for item in bundle.e_traces],
                       ["SC06", "SC04", "SC08"]))
    cases.append(_case("e_traces_all_matched",
                       all(item["matched_record"] for item in bundle.e_traces),
                       True))

    # --- F. 失败分支与破坏性探针 ---
    probes = run_detector_probes(payload, cfg, SELFTEST_TS)
    by_name = {item["probe"]: item for item in probes["probes"]}
    cases.append(_case("probe_count", probes["probe_count"], 9))
    cases.append(_case("probe_all_fired", probes["all_fired"], True))
    for name, code in (
            ("upgrade_attempt", CODE_UPGRADE_BLOCKED),
            ("missing_reason", CODE_REASON_MISSING),
            ("grade_drift", CODE_GRADE_DRIFT),
            ("identical_revised_text", CODE_REVISED_TEXT_IDENTICAL),
            ("missing_revised_text", CODE_REVISED_TEXT_MISSING),
            ("unknown_claim", CODE_COMMENT_CLAIM_UNKNOWN),
            ("invalid_grade", CODE_COMMENT_GRADE_INVALID),
            ("unsupported_above_e", CODE_POLICY_UNSUPPORTED_ABOVE_E),
            ("short_revised_text", CODE_REVISED_TEXT_TOO_SHORT)):
        item = by_name.get(name, {})
        cases.append(_case(f"probe_{name}_fired",
                           item.get("fired") is True, True))
        cases.append(_case(f"probe_{name}_code",
                           code in item.get("codes", []), True))

    upgrade_payload = _mutated(payload, "RC02", "suggested_grade", "A")
    cases.append(_case(
        "strict_mode_raises_on_upgrade",
        _expect_raises(
            lambda: plan_downgrades(upgrade_payload, config=cfg,
                                    run_ts=SELFTEST_TS),
            DowngradeStructureError), True))
    tolerant = plan_downgrades(upgrade_payload, config=cfg,
                               run_ts=SELFTEST_TS,
                               raise_on_blocking=False,
                               with_recompute=False)
    cases.append(_case("tolerant_mode_reports_upgrade",
                       CODE_UPGRADE_BLOCKED in _violation_codes(tolerant),
                       True))
    cases.append(_case("tolerant_mode_keeps_applied_count",
                       tolerant.summary.applied_total, 8))

    duplicate_payload = copy.deepcopy(dict(payload))
    duplicate_payload["claims"][1]["claim_id"] = \
        duplicate_payload["claims"][0]["claim_id"]
    cases.append(_case(
        "duplicate_claim_ids_raise",
        _expect_raises(lambda: plan_downgrades(
            duplicate_payload, config=cfg, run_ts=SELFTEST_TS,
            with_recompute=False), DowngradeInputError), True))

    empty_comments = copy.deepcopy(dict(payload))
    empty_comments["comments"] = []
    no_comment_bundle = plan_downgrades(
        empty_comments, config=cfg, run_ts=SELFTEST_TS,
        raise_on_blocking=False, with_recompute=False)
    cases.append(_case("empty_comments_blocked",
                       CODE_NO_COMMENTS in _violation_codes(no_comment_bundle),
                       True))
    cases.append(_case(
        "missing_run_ts_raises",
        _expect_raises(lambda: plan_downgrades(payload, config=cfg),
                       ValueError), True))

    # --- G. 渲染产物核对（离线，不写文件） ---
    upstream_stub = {"available": False,
                     "reason": "离线自测不读取上游产物"}
    probe_ctx = _RenderProbe()
    md = render_manuscript_md(bundle, upstream_stub, probe_ctx)
    cases.append(_case("manuscript_sections_complete",
                       all(f"## {index}. {title}" in md
                           for index, title in enumerate(DOC_SECTIONS, 1)),
                       True))
    cases.append(_case("manuscript_lists_claim_ids",
                       all(item.claim_id in md
                           for item in bundle.claims_after), True))
    cases.append(_case("manuscript_lists_after_text",
                       all(display_text(item.after_text) in md
                           for item in bundle.records), True))
    cases.append(_case("manuscript_lists_before_text",
                       all(display_text(item.before_text) in md
                           for item in bundle.records), True))
    compare_rows = render_compare_rows(bundle)
    cases.append(_case("compare_rows_count", len(compare_rows), 9))
    cases.append(_case("compare_rows_fields",
                       set(COMPARE_FIELDS) <= set(compare_rows[0]), True))
    main_payload = render_main_payload(bundle, upstream_stub, probe_ctx,
                                      {"079_before_after.csv": "0" * 64})
    required = ("step", "slug", "grade_scale", "claims_before",
                "claims_after", "comments", "outcomes", "downgrades",
                "e_grade_traces", "change_log", "summary", "violations",
                "chain_check", "append_only_check", "recompute_check",
                "artifact_hashes", "data_origins")
    cases.append(_case("main_payload_schema",
                       all(key in main_payload for key in required), True))
    log_rows = render_change_log_rows(bundle)
    cases.append(_case("rendered_log_chain_ok",
                       verify_change_log(log_rows,
                                         bundle.genesis())["ok"], True))
    selftest_payload = render_self_test_payload(cases[:])
    cases.append(_case("self_test_payload_total",
                       selftest_payload["total"] >= 40, True))
    return cases


# ---------------------------------------------------------------------------
# 13. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step079(Step):
    """079 claim_downgrade：按红队意见执行可审计的主张降级并留痕。"""

    SPEC_NUM = 79  # 与 steps_data.py 的 num=79 对应（审计按字面量校验）
    requires_human = False
    description = ("把红队意见转成有序等级上的降级操作：新级别必须不高于原级别，"
                   "反向升级一律拒绝；每条降级生成降级前后等级与表述的对照，"
                   "跨到 E 级时在 Claim 记录追加带时间戳与来源意见的留痕条目，"
                   "并以追加式哈希链日志记录每次级别变化")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: DowngradeBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.probes: dict[str, Any] = {}
        self.artifact_hashes: dict[str, str] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.bundle = plan_downgrades(self.payload, config=self.config,
                                     run_ts=io.utc_now_iso())
        self.upstream = collect_upstream(self.ctx, self.bundle.comments)
        self.bundle.upstream_check = dict(self.upstream)
        self.cases = self_test()
        self.probes = run_detector_probes(self.payload, self.config,
                                         self.bundle.run_ts)

    def _write(self) -> list[Any]:
        assert self.bundle is not None
        store = self.store
        manuscript = render_manuscript_md(self.bundle, self.upstream, self.ctx)
        compare_rows = render_compare_rows(self.bundle)
        log_rows = render_change_log_rows(self.bundle)
        claims_payload = render_claims_payload(self.bundle)
        path_md = store.write_text(ARTIFACT_MANUSCRIPT, manuscript)
        path_csv = store.write_csv(ARTIFACT_COMPARE, compare_rows,
                                   fieldnames=list(COMPARE_FIELDS))
        path_log = store.write_jsonl(ARTIFACT_CHANGELOG, log_rows)
        path_claims = store.write_json(ARTIFACT_CLAIMS, claims_payload)
        hashes = {
            ARTIFACT_MANUSCRIPT: io.sha256_file(path_md),
            ARTIFACT_COMPARE: io.sha256_file(path_csv),
            ARTIFACT_CHANGELOG: io.sha256_file(path_log),
            ARTIFACT_CLAIMS: io.sha256_file(path_claims),
        }
        self.artifact_hashes = dict(hashes)
        path_main = store.write_json(
            ARTIFACT_MAIN,
            render_main_payload(self.bundle, self.upstream, self.ctx, hashes))
        hashes[ARTIFACT_MAIN] = io.sha256_file(path_main)
        path_self = store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.cases))
        hashes[ARTIFACT_SELFTEST] = io.sha256_file(path_self)
        path_verification = store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.bundle, self.upstream,
                                        self.cases, self.probes, hashes))
        self.artifact_hashes = dict(hashes)
        return [path_main, path_md, path_csv, path_log, path_claims,
                path_self, path_verification]

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstreams=list(DEFAULT_UPSTREAM_TARGETS))
        self._load()
        written = self._write()
        assert self.bundle is not None
        summary = self.bundle.summary
        return self.ctx.result(
            artifacts=written,
            metrics={
                "claim_total": summary.claim_total,
                "comment_total": summary.comment_total,
                "applied_total": summary.applied_total,
                "no_change_total": summary.no_change_total,
                "blocked_total": summary.blocked_total,
                "blocked_upgrade_total": summary.blocked_upgrade_total,
                "e_trace_total": summary.e_trace_total,
                "total_drop_units": summary.total_drop_units,
                "mean_drop": round(summary.mean_drop, 6),
                "mean_rank_before": round(summary.mean_rank_before, 6),
                "mean_rank_after": round(summary.mean_rank_after, 6),
                "claims_changed": summary.claims_changed,
                "coverage_ratio": round(summary.coverage_ratio, 6),
                "hedge_coverage": round(summary.hedge_coverage, 6),
                "change_log_length": summary.change_log_length,
                "chain_ok": self.bundle.chain_check.get("ok", False),
                "append_only_ok": self.bundle.append_only_check.get("ok",
                                                                    False),
                "recompute_ok": self.bundle.recompute_check.get("ok", False),
                "blocking_count": summary.blocking_count,
                "warning_count": summary.warning_count,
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
            note=("每条降级都有降级前后等级与表述对照；跨到 E 级的级别变化在 "
                  "Claim 记录中留下带时间戳、来源意见与理由的留痕；"
                  "修订表述来自输入，程序不代写句子；投稿前仍需 080 导师确认"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main = self.store.read_json(ARTIFACT_MAIN)
        main_text = self.store.read_text(ARTIFACT_MANUSCRIPT)
        compare_rows = io.read_csv(self.store.resolve(ARTIFACT_COMPARE))
        log_rows = io.read_jsonl(self.store.resolve(ARTIFACT_CHANGELOG))
        claims_payload = self.store.read_json(ARTIFACT_CLAIMS)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        selftest_payload = self.store.read_json(ARTIFACT_SELFTEST)

        config = dict(main.get("config", {}))
        claims_before = [ClaimState.from_dict(row)
                         for row in main.get("claims_before", [])]
        claims_after = [ClaimState.from_dict(row)
                        for row in main.get("claims_after", [])]
        comments = [RedTeamComment.from_dict(row)
                    for row in main.get("comments", [])]
        outcomes = [CommentOutcome.from_dict(row)
                    for row in main.get("outcomes", [])]
        records = [DowngradeRecord.from_dict(row)
                   for row in main.get("downgrades", [])]
        log_entries = [ChangeLogEntry.from_dict(row)
                       for row in main.get("change_log", [])]
        e_traces = list(main.get("e_grade_traces", []))
        stored_summary = dict(main.get("summary", {}))
        violations = [Violation.from_dict(row)
                      for row in main.get("violations", [])]
        before_index = {item.claim_id: item for item in claims_before}
        after_index = {item.claim_id: item for item in claims_after}

        # 1. 主产物结构完整
        required_keys = (
            "step", "slug", "grade_scale", "config", "claims_before",
            "claims_after", "comments", "outcomes", "downgrades",
            "e_grade_traces", "change_log", "summary", "violations",
            "chain_check", "append_only_check", "recompute_check",
            "upstream", "artifact_hashes", "data_origins")
        schema_ok = (
            all(key in main for key in required_keys)
            and int(stored_summary.get("applied_total", -1)) == len(records)
            and int(stored_summary.get("comment_total", -1)) == len(comments)
            and int(stored_summary.get("outcome_total", -1)) == len(outcomes)
            and len(claims_after) == len(claims_before)
            and bool(log_entries) and bool(records))
        checks.append(Check(
            "main_artifact_schema_complete",
            schema_ok,
            f"主产物含 {sum(1 for k in required_keys if k in main)}"
            f"/{len(required_keys)} 个必需字段；主张 {len(claims_before)} 条、"
            f"意见 {len(comments)} 条、处置 {len(outcomes)} 条、"
            f"降级 {len(records)} 条、日志 {len(log_entries)} 条",
            ARTIFACT_MAIN))

        # 2. 等级口径公开且有序
        scale = dict(main.get("grade_scale", {}))
        scale_ok = (
            scale.get("order") == list(GRADE_ORDER)
            and scale.get("rank") == {g: GRADE_RANK[g] for g in GRADE_ORDER}
            and scale.get("weakest") == WEAKEST_GRADE
            and scale.get("strongest") == STRONGEST_GRADE
            and "E" in str(scale.get("policy", "")))
        checks.append(Check(
            "grade_scale_declared",
            scale_ok,
            f"公开等级序 {scale.get('order')}、秩 {scale.get('rank')}，"
            f"最弱级 {scale.get('weakest')}，降级方向策略已声明",
            ARTIFACT_MAIN))

        # 3. 每条降级都有前后对照
        comparison_ok = bool(records) and all(
            item.has_comparison() and item.is_strict_downgrade()
            and display_text(item.before_text) in main_text
            and display_text(item.after_text) in main_text
            for item in records)
        checks.append(Check(
            "every_downgrade_has_before_after",
            comparison_ok,
            f"{len(records)} 条降级全部具备前后等级、前后表述且互不相同，"
            f"前后表述均出现在修订稿正文",
            ARTIFACT_MANUSCRIPT))

        # 4. 前后对照 CSV 与 JSON 逐条一致
        csv_ids = [row.get("record_id", "") for row in compare_rows]
        csv_ok = (
            len(compare_rows) == len(records)
            and csv_ids == [item.record_id for item in records]
            and all(
                row.get("before_text", "") == item.before_text
                and row.get("after_text", "") == item.after_text
                and row.get("before_grade", "") == item.before_grade
                and row.get("after_grade", "") == item.after_grade
                and row.get("e_grade_trace", "") == str(
                    int(item.e_grade_trace))
                for row, item in zip(compare_rows, records)))
        checks.append(Check(
            "before_after_csv_matches_json",
            csv_ok,
            f"对照表 {len(compare_rows)} 行与 JSON 降级记录逐条一致="
            f"{csv_ok}",
            ARTIFACT_COMPARE))

        # 5. E 级留痕写入 Claim 记录并与降级记录对齐
        e_records = [item for item in records if item.e_grade_trace]
        trace_ok = bool(e_records) and len(e_records) == len(e_traces) \
            and len(e_traces) == int(stored_summary.get("e_trace_total", -1))
        detail_bits: list[str] = []
        for record in e_records:
            claim = after_index.get(record.claim_id)
            entries = [] if claim is None else [
                item for item in claim.history
                if str(item.get("kind", "")) == "E_GRADE_TRACE"
                and int(_as_optional_int(item.get("seq")) or 0)
                == record.change_seq]
            field_ok = bool(entries) and all(
                str(entries[0].get(key, "")) == expected
                for key, expected in (
                    ("source_comment_id", record.comment_id),
                    ("prev_grade", record.before_grade),
                    ("new_grade", record.after_grade),
                    ("reason", record.reason),
                    ("ts", record.ts),
                    ("claim_id", record.claim_id)))
            trace_ok = trace_ok and len(entries) == 1 and field_ok
            if not field_ok:
                detail_bits.append(record.claim_id)
        trace_ok = trace_ok and all(
            bool(item.get("matched_record")) for item in e_traces) \
            and "## 4. E级留痕清单" in main_text
        checks.append(Check(
            "e_grade_traces_recorded_in_claim_records",
            trace_ok,
            f"跨到 E 级的降级 {len(e_records)} 条，Claim 记录留痕 "
            f"{len(e_traces)} 条，字段与来源意见全部对齐="
            f"{trace_ok}" + (f"；异常 {detail_bits}" if detail_bits else ""),
            ARTIFACT_CLAIMS))

        # 6. 变更日志哈希链可复算
        genesis = str(main.get("chain_check", {}).get("genesis", ""))
        chain = verify_change_log(log_rows, genesis)
        chain_ok = (
            len(log_rows) == len(log_entries) == len(records)
            and chain["ok"]
            and chain["head"] == main.get("chain_check", {}).get("head")
            and chain["length"] == len(records))
        checks.append(Check(
            "change_log_chain_recomputable",
            chain_ok,
            f"变更日志 {chain['length']} 条，链头"
            f"{'一致' if chain['head'] == main.get('chain_check', {}).get('head') else '不一致'}，"
            f"逐条哈希差异 {len(chain['mismatches'])} 项",
            ARTIFACT_CHANGELOG))

        # 7. 追加式校验：重放与历史前缀（现场重算，不只看存储结果）
        fresh_append = check_append_only(claims_before, claims_after,
                                         log_entries)
        stored_append = dict(main.get("append_only_check", {}))
        append_ok = (
            fresh_append.get("ok") is True
            and fresh_append.get("seq_ok") is True
            and fresh_append.get("monotone_drop") is True
            and fresh_append.get("replay_grade_match") is True
            and fresh_append.get("replay_text_hash_match") is True
            and fresh_append.get("history_prefix_preserved") is True
            and stored_append.get("ok") is True
            and int(stored_append.get("log_length", -1)) == len(log_entries))
        checks.append(Check(
            "change_log_append_only_verified",
            append_ok,
            f"从降级前状态重放 {len(log_entries)} 条日志：序号连续="
            f"{fresh_append.get('seq_ok')}、逐条降级="
            f"{fresh_append.get('monotone_drop')}、等级重建="
            f"{fresh_append.get('replay_grade_match')}、文本摘要重建="
            f"{fresh_append.get('replay_text_hash_match')}、历史前缀保留="
            f"{fresh_append.get('history_prefix_preserved')}",
            ARTIFACT_CHANGELOG))

        # 8. 产物内不存在反向升级
        probes = dict(verification.get("detector_probes", {}))
        probe_names = {str(item.get("probe", "")): item
                       for item in probes.get("probes", [])}
        upgrade_probe = probe_names.get("upgrade_attempt", {})
        no_upgrade = (
            all(item.is_strict_downgrade() for item in records)
            and all(int(item.drop_units) > 0 for item in records)
            and all(entry.drop_units() > 0 for entry in log_entries)
            and not any(item.status == STATUS_BLOCKED_UPGRADE
                        for item in outcomes)
            and upgrade_probe.get("fired") is True)
        checks.append(Check(
            "no_upgrade_in_artifact",
            no_upgrade,
            f"全部 {len(records)} 条降级严格减弱、日志降档数均大于 0；"
            f"反向升级探针触发={upgrade_probe.get('fired')}",
            ARTIFACT_MAIN))

        # 9. 每条意见都被处置（执行 / 未变 / 阻断）
        status_ok = (
            len(outcomes) == len(comments)
            and {item.comment_id for item in outcomes}
            == {item.comment_id for item in comments}
            and all(item.status in OUTCOME_STATUSES for item in outcomes)
            and sum(1 for item in outcomes if item.status == STATUS_APPLIED)
            == int(stored_summary.get("applied_total", -1))
            and bool(stored_summary.get("accounted")))
        checks.append(Check(
            "comments_fully_accounted",
            status_ok,
            f"{len(comments)} 条意见全部落到处置状态；已执行 "
            f"{stored_summary.get('applied_total')}、未变 "
            f"{stored_summary.get('no_change_total')}、阻断 "
            f"{stored_summary.get('blocked_total')}",
            ARTIFACT_MAIN))

        # 10. 阻断意见都带代码与说明
        blocked = [item for item in outcomes if item.is_blocked()]
        recorded_codes = summarize_violation_codes(violations)
        blocked_ok = (
            len(blocked) == int(stored_summary.get("blocked_total", -1))
            and all(item.code and item.detail for item in blocked)
            and all(item.code in recorded_codes for item in blocked))
        checks.append(Check(
            "blocked_outcomes_carry_codes",
            blocked_ok,
            f"阻断意见 {len(blocked)} 条，均带违规代码与说明，"
            f"且代码已登记到违规清单",
            ARTIFACT_MAIN))

        # 11. 独立重算：从产物里的降级前状态与意见重跑
        replay_input = {
            "claims": [dict(item) for item in main.get("claims_before", [])],
            "comments": [dict(item) for item in main.get("comments", [])],
            "thresholds": dict(config),
            "synthetic": bool(main.get("synthetic")),
            "notice": str(main.get("notice", "")),
        }
        try:
            fresh = plan_downgrades(replay_input, config=config,
                                    run_ts=str(main.get("run_ts", "")),
                                    with_recompute=False)
            fresh_ok = (
                [item.to_dict() for item in fresh.records]
                == [item.to_dict() for item in records]
                and fresh.log_head() == main.get("chain_check", {}).get("head")
                and round_floats(fresh.summary.to_dict())
                == round_floats(stored_summary))
            fresh_detail = (f"重放 {len(fresh.records)} 条降级，链头一致="
                            f"{fresh.log_head() == main.get('chain_check', {}).get('head')}")
        except (DowngradeInputError, ValueError, GradeScaleError) as exc:
            fresh_ok = False
            fresh_detail = f"重算失败：{type(exc).__name__}: {exc}"
        stored_recompute = dict(main.get("recompute_check", {}))
        recompute_ok = (
            fresh_ok
            and bool(stored_recompute.get("ok"))
            and int(stored_recompute.get("checked_records", -1)) == len(records)
            and int(stored_recompute.get("checked_log_entries", -1))
            == len(log_entries))
        checks.append(Check(
            "independent_recompute_passed",
            recompute_ok,
            f"{fresh_detail}；存储的重算记录核对 {stored_recompute.get('checked_records')} 条降级、"
            f"{stored_recompute.get('checked_log_entries')} 条日志",
            ARTIFACT_MAIN))

        # 12. 破坏性探针全部触发
        probe_list = probes.get("probes", [])
        probes_ok = (
            int(probes.get("probe_count", 0)) >= 8
            and int(probes.get("fired_count", -1)) == len(probe_list)
            and bool(probes.get("all_fired"))
            and all(item.get("fired") is True for item in probe_list))
        checks.append(Check(
            "detector_probes_all_fired",
            probes_ok,
            f"破坏性探针 {probes.get('fired_count')}/{probes.get('probe_count')} "
            f"触发（升级/缺理由/漂移/同文/缺文/未知主张/非法等级/未降到 E/过短）",
            ARTIFACT_VERIFICATION))

        # 13. 修订稿章节齐全
        sections_ok = all(f"## {index}. {title}" in main_text
                          for index, title in enumerate(DOC_SECTIONS, 1))
        checks.append(Check(
            "manuscript_sections_complete",
            sections_ok,
            f"修订稿含 {sum(1 for t in DOC_SECTIONS if t in main_text)}"
            f"/{len(DOC_SECTIONS)} 个规定章节",
            ARTIFACT_MANUSCRIPT))

        # 14. 修订稿逐条列出主张与前后表述
        manuscript_ok = (
            bool(claims_after)
            and all(item.claim_id in main_text for item in claims_after)
            and all(display_text(item.after_text) in main_text
                    for item in records)
            and all(display_text(item.before_text) in main_text
                    for item in records))
        checks.append(Check(
            "manuscript_lists_every_claim_and_text",
            manuscript_ok,
            f"修订稿列出 {len(claims_after)} 条主张编号，"
            f"并包含 {len(records)} 条降级的前后表述原文",
            ARTIFACT_MANUSCRIPT))

        # 15. 不确定性措辞与相似度现场复算
        hedge_ok = True
        for item in records:
            hedge_ok = hedge_ok and hedge_markers_in(
                item.before_text) == list(item.hedge_before) \
                and hedge_markers_in(item.after_text) == list(item.hedge_after) \
                and int(item.hedge_added) == max(
                    0, len(item.hedge_after) - len(item.hedge_before))
        hedge_ok = hedge_ok and int(stored_summary.get("hedge_records", -1)) \
            == sum(1 for item in records if item.hedge_after) \
            and abs(float(stored_summary.get("hedge_coverage", 0.0))
                    - round(safe_ratio(
                        sum(1 for item in records if item.hedge_added > 0),
                        len(records)), 12)) < 1e-12
        checks.append(Check(
            "uncertainty_markers_recomputed",
            hedge_ok,
            f"逐条重算不确定性措辞：含措辞的降级 "
            f"{stored_summary.get('hedge_records')} 条，措辞净增 "
            f"{stored_summary.get('hedge_added_records')} 条，"
            f"覆盖率 {fmt_number(_as_float(stored_summary.get('hedge_coverage')))}",
            ARTIFACT_MAIN))

        # 16. 等级分布与迁移表现场复算
        counts_before = {grade: 0 for grade in GRADE_ORDER}
        for claim in claims_before:
            parsed = claim.canonical_grade()
            if parsed:
                counts_before[parsed] += 1
        counts_after = {grade: 0 for grade in GRADE_ORDER}
        for claim in claims_after:
            parsed = claim.canonical_grade()
            if parsed:
                counts_after[parsed] += 1
        transitions: dict[str, int] = {}
        for item in records:
            key = transition_key(item.before_grade, item.after_grade)
            transitions[key] = transitions.get(key, 0) + 1
        distribution_ok = (
            counts_before == _as_int_map(
                stored_summary.get("grade_counts_before"), GRADE_ORDER)
            and counts_after == _as_int_map(
                stored_summary.get("grade_counts_after"), GRADE_ORDER)
            and dict(sorted(transitions.items()))
            == _as_transition_map(stored_summary.get("transition_counts"))
            and sum(item.drop_units for item in records)
            == int(stored_summary.get("total_drop_units", -1)))
        checks.append(Check(
            "grade_distribution_recomputed",
            distribution_ok,
            f"降级前分布 {counts_before}、降级后 {counts_after}、"
            f"迁移 {len(transitions)} 种、累计降档 "
            f"{sum(item.drop_units for item in records)}",
            ARTIFACT_MAIN))

        # 17. 总账逐字段复算
        fresh_summary = compute_summary(claims_before, claims_after, comments,
                                        outcomes, records, log_entries,
                                        violations)
        summary_ok = round_floats(fresh_summary.to_dict()) \
            == round_floats(stored_summary)
        checks.append(Check(
            "summary_recomputed",
            summary_ok,
            f"从产物记录重算 {len(stored_summary)} 个总账字段，"
            f"与存储总账{'一致' if summary_ok else '不一致'}",
            ARTIFACT_MAIN))

        # 18. Claim 历史前缀未被改写
        prefix_ok = True
        prefix_detail: list[str] = []
        for claim in claims_after:
            original = before_index.get(claim.claim_id)
            if original is None:
                prefix_ok = False
                prefix_detail.append(f"{claim.claim_id}: 降级后出现未知主张")
                continue
            if claim.history[:len(original.history)] != original.history:
                prefix_ok = False
                prefix_detail.append(f"{claim.claim_id}: 既有历史被改写")
        trace_total = sum(
            sum(1 for item in claim.history
                if str(item.get("kind", "")) == "E_GRADE_TRACE")
            for claim in claims_after)
        prefix_ok = prefix_ok and trace_total == len(e_traces)
        checks.append(Check(
            "claim_history_prefix_preserved",
            prefix_ok,
            f"{len(claims_after)} 条主张的既有历史前缀全部保留，"
            f"E 级留痕条目共 {trace_total} 条"
            + (f"；异常 {prefix_detail}" if prefix_detail else ""),
            ARTIFACT_CLAIMS))

        # 19. 上游血缘如实声明
        upstream = dict(main.get("upstream", {}))
        origins = list(main.get("data_origins", []))
        input_origins = [item for item in origins
                         if str(item.get("name", "")) == INPUT_NAME]
        upstream_ok = (
            isinstance(upstream.get("available"), bool)
            and bool(str(upstream.get("reason", "")))
            and bool(input_origins)
            and all(is_sha256_hex(str(item.get("sha256", "")))
                    for item in input_origins)
            and "上游 078" in main_text
            and str(main.get("data_origin", ""))
            == ("SYNTHETIC_SELFTEST" if main.get("synthetic")
                else "RESEARCHER_INPUT"))
        checks.append(Check(
            "upstream_lineage_honest",
            upstream_ok,
            f"上游 078 可用={upstream.get('available')}；"
            f"输入材料血缘 {len(input_origins)} 条且哈希合法="
            f"{bool(input_origins)}；数据来源声明 "
            f"{main.get('data_origin')}",
            ARTIFACT_MAIN))

        # 20. 主产物登记的产物哈希与文件实际字节一致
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
            ARTIFACT_MAIN))

        # 21. 降级后 Claim 记录文件与主产物一致
        claims_file = list(claims_payload.get("claims", []))
        claims_file_ok = (
            claims_file == [item.to_dict() for item in claims_after]
            and int(claims_payload.get("e_grade_trace_count", -1))
            == len(e_traces)
            and claims_payload.get("history_fields") == list(TRACE_FIELDS))
        checks.append(Check(
            "claims_after_payload_matches_main",
            claims_file_ok,
            f"Claim 记录文件 {len(claims_file)} 条与主产物逐条一致，"
            f"留痕计数字段={claims_payload.get('e_grade_trace_count')}",
            ARTIFACT_CLAIMS))

        # 22. 内嵌自测
        selftest_ok = (
            bool(self.cases) and len(self.cases) >= 40
            and all(item["passed"] for item in self.cases)
            and int(selftest_payload.get("total", 0)) == len(self.cases)
            and int(selftest_payload.get("passed", -1)) == len(self.cases))
        checks.append(Check(
            "module_self_test_all_passed",
            selftest_ok,
            f"内嵌自测 {selftest_payload.get('passed')}/"
            f"{selftest_payload.get('total')} 通过（要求 >= 40）",
            ARTIFACT_SELFTEST))

        # 23. 无阻断级缺陷
        blocking = [item for item in violations
                    if item.severity == SEVERITY_BLOCKING]
        warnings = [item for item in violations
                    if item.severity == SEVERITY_WARNING]
        clean_ok = (
            not blocking
            and int(stored_summary.get("blocking_count", -1)) == 0
            and int(stored_summary.get("warning_count", -1)) == len(warnings)
            and int(verification.get("blocking_count", -1)) == 0
            and int(verification.get("warning_count", -1)) == len(warnings))
        checks.append(Check(
            "no_blocking_defects_remain",
            clean_ok,
            f"阻断级缺陷 {len(blocking)} 条、提醒级 {len(warnings)} 条，"
            f"与核验记录计数一致",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step079


# ---------------------------------------------------------------------------
# 14. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 079 claim_downgrade：主张降级与 E 级留痕")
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
        failed = [item for item in cases if not item["passed"]]
        for item in failed:
            print(f"FAIL {item['name']}: actual={item['actual']!r} "
                  f"expected={item['expected']!r}")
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
    import sys as _entry_sys
    _entry_sys.exit(main())

