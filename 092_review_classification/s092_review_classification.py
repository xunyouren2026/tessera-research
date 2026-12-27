# -*- coding: utf-8 -*-
"""步骤 092/100 · review_classification：审稿意见三分类、证据链核对与导师确认闭环。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=92 记录，本模块不另写一套）：
    职责  : 收到审稿意见，分类：必须改/可讨论/不同意
    输入  : 审稿意见
    输出  : 意见分类表
    产物  : outputs/092_review_classification.md
    验收  : 每条意见三类之一；不同意项准备证据链；分类结果经导师确认
    关联  : I4（裁决规则参考）

这是**人工闸门步骤**（``requires_human = True``）。程序不替作者判断一条意见
"应该"属于哪一类，也不替导师签字；程序只做可复算的**结构判定与完备性校验**：

    1. **结构化装载**（``parse_*``）：把研究者录入的审稿意见清单、稿件证据库、
       分类决定记录与导师确认记录解析成 8 类数据模型。意见编号重复、缺正文、
       引用不存在的意见等结构问题立即抛领域异常，绝不静默兜底造数据。
    2. **三分类完备性**（``build_verdicts``）：每条意见必须落到
       ``must_fix`` / ``discuss`` / ``disagree`` **恰好一个**。零条决定记为
       ``unclassified``，多条互异决定记为 ``multi_classified``，两者都是阻断
       级问题；同一意见重复登记同一分类同样判为不合格（"恰好一个"）。
    3. **证据链完备性**（``check_evidence_chain``）：``disagree`` 项必须给出
       ≥1 条**已登记**的证据编号，且每条证据编号确实存在于证据库；缺证据即
       判「不同意理由不足」，引用不存在的证据编号同样阻断。
    4. **必须改项的可执行要求**（``check_action_plan``）：``must_fix`` 项必须
       写出可执行的修改要求（长度门槛可由配置覆盖），否则该条无法进入下一轮
       修订，判为阻断。
    5. **导师确认闭环**（``check_advisor_confirmation``）：每条意见的确认状态
       由导师确认记录唯一决定；缺失、多条冲突、确认人未登记、确认人角色不符
       一律如实登记为未闭环，程序**不替导师裁决**、不自动通过。
    6. **分布可复算**（``compute_summary``）：三类计数、比例、分类熵、
       集中度指数、优先级排序、审稿人自荐类别与本步分类的 Cohen's Kappa
       全部由输入复算得到，可从产物逐项重算核对。
    7. **防篡改与独立复核**（``build_decision_chain`` / ``verify_decision_chain``）：
       分类决定按意见编号排序后串成 SHA-256 哈希链；再以同一输入、同一批次
       时间戳独立重跑一遍，逐字段比对分类表、分布与链头。
    8. **上游交叉核对**（``read_upstream``）：可选读取 087 修订记录与 091 答辩
       题库（``ctx.upstream(..., optional=True)``），只登记可用性、字节摘要
       与可对照的计数；上游缺失如实记为不可用并写明原因，绝不伪造上游内容。

程序不做、也绝不伪装做的事：
    * 不代替作者或导师做学术判断：分类值来自录入的分类决定记录，程序只校验
      它是否唯一、是否合规、证据链是否成立；
    * 不代替导师确认：缺确认记录一律记为未闭环（``pending``），绝不自动通过；
    * 不代写论证、不生成回复措辞、不替作者补充证据：证据编号只能来自已登记
      的证据库；
    * 不在正文写死任何方向名、文献题名、p 值、样本量、效应量或研究结论；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记；
    * 缺必需输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：

    python 092_review_classification/s092_review_classification.py --self-test
    python 092_review_classification/s092_review_classification.py --selftest
    python -m research_agent run 092 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path as _Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（092_review_classification/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import (
    Check,
    EvidenceError as MissingInputError,
    PLACEHOLDER_RE,
    Step,
    StepResult,
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 92
SLUG = "review_classification"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 092_review_classification.md
ARTIFACT_JSON = "092_review_classification.json"          # 结构化分类表
ARTIFACT_CSV = "092_classification.csv"                   # 逐条分类明细
ARTIFACT_EVIDENCE_CSV = "092_evidence_chain.csv"          # 证据链核对表
ARTIFACT_CONFIRM_CSV = "092_advisor_confirmations.csv"    # 导师确认明细
ARTIFACT_SELFTEST = "092_self_test.json"                  # 内嵌自测记录
ARTIFACT_VERIFICATION = "092_verification.json"            # 核验记录

INPUT_NAME = "092_input"
UPSTREAM_REVISION = 87     # 087 修订记录（可选）
UPSTREAM_QA_BANK = 91      # 091 答辩题库（可选）

# ---- 三分类：规格点名的三类，顺序固定用于分布统计 ----
CATEGORY_MUST_FIX = "must_fix"
CATEGORY_DISCUSS = "discuss"
CATEGORY_DISAGREE = "disagree"

CATEGORY_ORDER: tuple[str, ...] = (
    CATEGORY_MUST_FIX,
    CATEGORY_DISCUSS,
    CATEGORY_DISAGREE,
)

CATEGORY_LABELS: dict[str, str] = {
    CATEGORY_MUST_FIX: "必须改",
    CATEGORY_DISCUSS: "可讨论",
    CATEGORY_DISAGREE: "不同意",
}

CATEGORY_DESCRIPTIONS: dict[str, str] = {
    CATEGORY_MUST_FIX: "影响稿件成立或可复现，必须在下一轮修订中处理",
    CATEGORY_DISCUSS: "存在解释空间，可在正文补充说明或与审稿人沟通",
    CATEGORY_DISAGREE: "不接受该意见的判断，须以证据链与礼貌论证回应",
}

# 类别别名表（键已按 normalize_key 规范化：仅保留字母数字与 CJK 字符）
CATEGORY_ALIASES: dict[str, str] = {
    "mustfix": CATEGORY_MUST_FIX,
    "must": CATEGORY_MUST_FIX,
    "mandatory": CATEGORY_MUST_FIX,
    "required": CATEGORY_MUST_FIX,
    "必须改": CATEGORY_MUST_FIX,
    "必须修改": CATEGORY_MUST_FIX,
    "必改": CATEGORY_MUST_FIX,
    "必须修正": CATEGORY_MUST_FIX,
    "必修": CATEGORY_MUST_FIX,
    "discuss": CATEGORY_DISCUSS,
    "discussion": CATEGORY_DISCUSS,
    "可讨论": CATEGORY_DISCUSS,
    "讨论": CATEGORY_DISCUSS,
    "讨论即可": CATEGORY_DISCUSS,
    "optional": CATEGORY_DISCUSS,
    "disagree": CATEGORY_DISAGREE,
    "disagreement": CATEGORY_DISAGREE,
    "不同意": CATEGORY_DISAGREE,
    "不认同": CATEGORY_DISAGREE,
    "异议": CATEGORY_DISAGREE,
    "reject": CATEGORY_DISAGREE,
}

# ---- 严重度 ----
SEV_CRITICAL = "critical"
SEV_HIGH = "high"
SEV_MEDIUM = "medium"
SEV_LOW = "low"
SEV_UNSPECIFIED = "unspecified"

SEVERITY_ORDER: tuple[str, ...] = (
    SEV_CRITICAL,
    SEV_HIGH,
    SEV_MEDIUM,
    SEV_LOW,
    SEV_UNSPECIFIED,
)

SEVERITY_LABELS: dict[str, str] = {
    SEV_CRITICAL: "致命",
    SEV_HIGH: "高",
    SEV_MEDIUM: "中",
    SEV_LOW: "低",
    SEV_UNSPECIFIED: "未标注",
}

SEVERITY_ALIASES: dict[str, str] = {
    "致命": SEV_CRITICAL,
    "严重": SEV_CRITICAL,
    "critical": SEV_CRITICAL,
    "blocker": SEV_CRITICAL,
    "fatal": SEV_CRITICAL,
    "高": SEV_HIGH,
    "较高": SEV_HIGH,
    "major": SEV_HIGH,
    "high": SEV_HIGH,
    "中": SEV_MEDIUM,
    "中等": SEV_MEDIUM,
    "medium": SEV_MEDIUM,
    "minor": SEV_MEDIUM,
    "低": SEV_LOW,
    "轻微": SEV_LOW,
    "low": SEV_LOW,
}

# 严重度权重：用于优先级分数复算（越大越先处理）
SEVERITY_WEIGHTS: dict[str, int] = {
    SEV_CRITICAL: 4,
    SEV_HIGH: 3,
    SEV_MEDIUM: 2,
    SEV_LOW: 1,
    SEV_UNSPECIFIED: 0,
}

# ---- 导师确认决定 ----
CONF_CONFIRMED = "confirmed"
CONF_PENDING = "pending"
CONF_REJECTED = "rejected"
CONF_REVISION = "revision_requested"

CONFIRMATION_ORDER: tuple[str, ...] = (
    CONF_CONFIRMED,
    CONF_PENDING,
    CONF_REJECTED,
    CONF_REVISION,
)

CONFIRMATION_LABELS: dict[str, str] = {
    CONF_CONFIRMED: "导师已确认",
    CONF_PENDING: "待导师确认",
    CONF_REJECTED: "导师否决该分类",
    CONF_REVISION: "导师要求修改分类",
}

CONFIRMATION_ALIASES: dict[str, str] = {
    "confirmed": CONF_CONFIRMED,
    "confirm": CONF_CONFIRMED,
    "approved": CONF_CONFIRMED,
    "确认": CONF_CONFIRMED,
    "已确认": CONF_CONFIRMED,
    "通过": CONF_CONFIRMED,
    "pending": CONF_PENDING,
    "deferred": CONF_PENDING,
    "待确认": CONF_PENDING,
    "未确认": CONF_PENDING,
    "rejected": CONF_REJECTED,
    "reject": CONF_REJECTED,
    "驳回": CONF_REJECTED,
    "否决": CONF_REJECTED,
    "revisionrequested": CONF_REVISION,
    "revise": CONF_REVISION,
    "需修改": CONF_REVISION,
    "需调整": CONF_REVISION,
    "改分类": CONF_REVISION,
}

# ---- 每条意见的闭环状态（互斥且穷尽） ----
STATUS_CONFIRMED = "confirmed"
STATUS_PENDING_ADVISOR = "pending_advisor"
STATUS_REJECTED_BY_ADVISOR = "rejected_by_advisor"
STATUS_REVISION_REQUESTED = "revision_requested"
STATUS_UNCLASSIFIED = "unclassified"
STATUS_MULTI_CLASSIFIED = "multi_classified"

COMMENT_STATUS_ORDER: tuple[str, ...] = (
    STATUS_CONFIRMED,
    STATUS_PENDING_ADVISOR,
    STATUS_REJECTED_BY_ADVISOR,
    STATUS_REVISION_REQUESTED,
    STATUS_UNCLASSIFIED,
    STATUS_MULTI_CLASSIFIED,
)

COMMENT_STATUS_LABELS: dict[str, str] = {
    STATUS_CONFIRMED: "分类已闭环（导师已确认）",
    STATUS_PENDING_ADVISOR: "分类待导师确认",
    STATUS_REJECTED_BY_ADVISOR: "导师否决该分类",
    STATUS_REVISION_REQUESTED: "导师要求修改分类",
    STATUS_UNCLASSIFIED: "未分类",
    STATUS_MULTI_CLASSIFIED: "多分类（同一意见有多个互异分类）",
}

# ---- 违规严重度 ----
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_ORDER: dict[str, int] = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# ---- 违规代码（机器可读；渲染、核验、验收都按代码核对） ----
CODE_COMMENT_UNCLASSIFIED = "COMMENT_UNCLASSIFIED"
CODE_MULTI_CLASSIFICATION = "MULTI_CLASSIFICATION"
CODE_DUPLICATE_DECISION = "DUPLICATE_CLASSIFICATION_DECISION"
CODE_CATEGORY_INVALID = "CATEGORY_TAXONOMY_INVALID"
CODE_RATIONALE_MISSING = "RATIONALE_MISSING"
CODE_RATIONALE_TOO_SHORT = "RATIONALE_TOO_SHORT"
CODE_DISAGREE_EVIDENCE_MISSING = "DISAGREE_EVIDENCE_MISSING"
CODE_EVIDENCE_ID_UNKNOWN = "EVIDENCE_ID_UNKNOWN"
CODE_DISAGREE_CHAIN_INCOMPLETE = "DISAGREE_EVIDENCE_CHAIN_INCOMPLETE"
CODE_MUST_FIX_ACTION_MISSING = "MUST_FIX_ACTION_MISSING"
CODE_ADVISOR_CONFIRMATION_MISSING = "ADVISOR_CONFIRMATION_MISSING"
CODE_ADVISOR_CONFIRMATION_CONFLICT = "ADVISOR_CONFIRMATION_CONFLICT"
CODE_ADVISOR_NOT_REGISTERED = "ADVISOR_NOT_REGISTERED"
CODE_ADVISOR_ROLE_INVALID = "ADVISOR_ROLE_INVALID"
CODE_ADVISOR_PENDING = "ADVISOR_CONFIRMATION_PENDING"
CODE_ADVISOR_REJECTED = "ADVISOR_CONFIRMATION_REJECTED"
CODE_ADVISOR_REVISION_REQUESTED = "ADVISOR_REVISION_REQUESTED"
CODE_ADVISOR_TIMESTAMP_INVALID = "ADVISOR_CONFIRMED_AT_INVALID"
CODE_NEAR_DUPLICATE = "NEAR_DUPLICATE_COMMENT"
CODE_REVIEWER_CATEGORY_DIVERGES = "REVIEWER_CATEGORY_DIVERGES"
CODE_SEVERITY_UNSPECIFIED = "SEVERITY_UNSPECIFIED"
CODE_TIMESTAMP_NO_TIMEZONE = "CONFIRMED_AT_NO_TIMEZONE"
CODE_EVIDENCE_UNUSED = "EVIDENCE_NOT_REFERENCED"

# ---- 方法学阈值（可被 ctx.config_value 覆盖） ----
MIN_RATIONALE_CHARS = 6
MIN_ACTION_CHARS = 8
NEAR_DUPLICATE_THRESHOLD = 0.85
MENTOR_ROLE_MARKER = "导师"

THRESHOLD_KEYS: tuple[str, ...] = (
    "min_rationale_chars",
    "min_action_chars",
    "near_duplicate_threshold",
)

CONFIG_KEYS: dict[str, str] = {
    "min_rationale_chars": "review_classification_min_rationale_chars",
    "min_action_chars": "review_classification_min_action_chars",
    "near_duplicate_threshold":
        "review_classification_near_duplicate_threshold",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "min_rationale_chars": MIN_RATIONALE_CHARS,
    "min_action_chars": MIN_ACTION_CHARS,
    "near_duplicate_threshold": NEAR_DUPLICATE_THRESHOLD,
    "mentor_role_marker": MENTOR_ROLE_MARKER,
}

# 优先级分数权重（固定公式，可复算）
PRIORITY_SEVERITY_FACTOR = 40
PRIORITY_CATEGORY_FACTOR = 10
PRIORITY_EVIDENCE_FACTOR = 5
PRIORITY_SECTION_FACTOR = 2
PRIORITY_EVIDENCE_CAP = 3

# 分类链哈希字段
DECISION_CHAIN_FIELDS: tuple[str, ...] = (
    "seq",
    "comment_id",
    "category",
    "rationale_sha256",
    "evidence_ids",
    "action_sha256",
    "prev_hash",
    "entry_hash",
)

# 逐条分类 CSV 表头
CLASSIFICATION_CSV_FIELDS: tuple[str, ...] = (
    "comment_id",
    "reviewer_id",
    "severity",
    "severity_label",
    "severity_weight",
    "sections",
    "category",
    "category_label",
    "status",
    "status_label",
    "rationale_chars",
    "evidence_required",
    "evidence_ids",
    "evidence_resolved",
    "evidence_unknown",
    "evidence_chain_complete",
    "action_required",
    "action_chars",
    "action_complete",
    "advisor_status",
    "advisor",
    "confirmed_at",
    "priority_score",
    "priority_rank",
    "issue_codes",
)

# 证据链核对表 CSV 表头
EVIDENCE_CSV_FIELDS: tuple[str, ...] = (
    "comment_id",
    "category",
    "chain_required",
    "declared_evidence_count",
    "resolved_evidence_count",
    "evidence_ids_declared",
    "evidence_ids_resolved",
    "evidence_ids_unknown",
    "evidence_kinds",
    "rationale_chars",
    "chain_complete",
    "verdict",
)

# 导师确认明细 CSV 表头
CONFIRM_CSV_FIELDS: tuple[str, ...] = (
    "comment_id",
    "category",
    "advisor_status",
    "advisor",
    "advisor_registered",
    "confirmed_at",
    "confirmed_at_valid",
    "has_timezone",
    "note",
)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于 grep）
HUMAN_REVIEW_TAG = ("HUMAN-REVIEW-REQUIRED: CLASSIFICATION IS CONFIRMED BY THE "
                    "SUPERVISOR, NOT BY THE PROGRAM")
HUMAN_REVIEW_STATEMENT = (
    "本程序只核验「每条意见是否恰好落入三类之一」「不同意项是否备齐证据链」"
    "「必须改项是否写出可执行修改要求」以及「导师确认状态是否如实记录」；"
    "分类判断与确认结论由作者与导师本人作出，程序不代为裁决。"
)
OFFLINE_UPSTREAM_TAG = (
    "UPSTREAM-AVAILABILITY-RECORDED: MISSING UPSTREAM IS REPORTED AS UNAVAILABLE, "
    "NEVER SUBSTITUTED"
)

WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
CJK_RE = re.compile(r"[\u3400-\u9fff]")
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class ReviewSchemaError(ValueError):
    """092 输入材料的字段、类型或结构不符合 schema。"""


class CommentIdentityError(ValueError):
    """意见编号缺失、重复，或决定/确认记录指向不存在的意见。"""


class CategoryTaxonomyError(ValueError):
    """分类值不在 must_fix / discuss / disagree 三类之内且无法归一。"""


class EvidenceChainError(ValueError):
    """证据库结构不可用（编号缺失、重复或引用悬空）。"""


class ClassificationConsistencyError(RuntimeError):
    """分类判定在两遍独立计算之间不一致，属于程序错误。"""


class UpstreamReadError(RuntimeError):
    """上游产物读取失败（不静默降级）。"""


# ---------------------------------------------------------------------------
# 2. 标量解析小工具（JSON 值 -> 受控 Python 值，绝不静默兜底）
# ---------------------------------------------------------------------------


def _as_text(value: Any) -> str:
    """把任意标量收敛为字符串；None 与布尔有专门处理。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _as_bool(value: Any, *, default: bool = False) -> bool:
    """宽松布尔解析：只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().casefold()
        if text in ("1", "true", "yes", "y", "on", "是"):
            return True
        if text in ("0", "false", "no", "n", "off", "否"):
            return False
    return default


def _as_int(value: Any, default: int = 0) -> int:
    """把数值/数字串收敛为 int；失败时返回 default。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = _as_text(value).strip()
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    return default


def _as_float(value: Any, default: float = 0.0) -> float:
    """把数值/数字串收敛为 float；失败时返回 default。"""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = _as_text(value).strip()
    try:
        return float(text)
    except ValueError:
        return default


def _as_mapping(value: Any) -> dict[str, Any]:
    """把输入收敛为 dict；非 Mapping 一律返回空 dict。"""
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    """把输入收敛为 list；非 list/tuple 一律返回空 list。"""
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _as_text_list(value: Any) -> list[str]:
    """把字符串或序列收敛为字符串列表（去空白、去空串、去重保序）。"""
    if isinstance(value, str):
        parts = re.split(r"[;；,，]", value)
    elif isinstance(value, (list, tuple)):
        parts = [_as_text(item) for item in value]
    else:
        parts = []
    out: list[str] = []
    for part in parts:
        text = part.strip()
        if text and text not in out:
            out.append(text)
    return out


def _round(value: float, digits: int = 6) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _safe_ratio(numerator: float, denominator: float) -> float:
    """真实比值；分母为 0 时返回 0.0，不臆造 1.0。"""
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(PROJECT_ROOT)) \
            .replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


def _sorted_unique(values: Iterable[str]) -> list[str]:
    """去重并排序（用于证据编号集合的可复算比较）。"""
    return sorted({str(item) for item in values if str(item).strip()})


# ---------------------------------------------------------------------------
# 3. 文本规范化、相似度与摘要内核
# ---------------------------------------------------------------------------


def normalize_space(value: Any) -> str:
    """折叠连续空白（含换行、制表）为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", _as_text(value)).strip()


def fold_unicode(value: Any) -> str:
    """NFKC 兼容归一化，供标识符与文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_text(value))


def normalize_key(value: Any) -> str:
    """比较键：NFKC -> casefold -> 只保留字母数字与 CJK 字符。

    用于「编号是否同义」「类别别名是否一致」这类比较，因此抹掉空格与标点。
    """
    text = fold_unicode(value).casefold()
    return "".join(ch for ch in text if ch.isalnum() or CJK_RE.match(ch))


def tokenize(value: Any) -> list[str]:
    """把文本切成词元（拉丁词 + 单个 CJK 字），保持出现顺序。"""
    return TOKEN_RE.findall(fold_unicode(value).casefold())


def token_set(value: Any) -> set[str]:
    """词元集合（去重）。"""
    return set(tokenize(value))


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = token_set(left), token_set(right)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于意见近似重复判定。"""
    a, b = _as_text(left), _as_text(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(b) > len(a):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for index, char_a in enumerate(a, 1):
        current = [index]
        for column, char_b in enumerate(b, 1):
            insert_cost = current[column - 1] + 1
            delete_cost = previous[column] + 1
            replace_cost = previous[column - 1] + (0 if char_a == char_b else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度（匹配窗口 + 转置计数）。"""
    a, b = _as_text(left), _as_text(right)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    if window < 0:
        window = 0
    flags_a = [False] * len(a)
    flags_b = [False] * len(b)
    matches = 0
    for index, char_a in enumerate(a):
        low = max(0, index - window)
        high = min(index + window + 1, len(b))
        for column in range(low, high):
            if flags_b[column] or b[column] != char_a:
                continue
            flags_a[index] = True
            flags_b[column] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    sequence_a = [a[i] for i in range(len(a)) if flags_a[i]]
    sequence_b = [b[j] for j in range(len(b)) if flags_b[j]]
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b) if x != y) // 2
    return (
        matches / len(a)
        + matches / len(b)
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权，用于意见近似重复判定。"""
    jaro = jaro_similarity(left, right)
    if jaro <= 0.0:
        return 0.0
    a, b = _as_text(left), _as_text(right)
    prefix = 0
    for x, y in zip(a, b):
        if x != y:
            break
        prefix += 1
        if prefix >= max_prefix:
            break
    return jaro + prefix * scale * (1.0 - jaro)


def sha256_text(value: Any) -> str:
    """文本的 SHA-256 十六进制摘要。"""
    return hashlib.sha256(_as_text(value).encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    """稳定序列化（排序键、无多余空白），用于指纹计算。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_obj(obj: Any) -> str:
    """对象规范化后的 SHA-256 摘要（键顺序无关）。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def text_length(value: Any) -> int:
    """去空白折叠后的字符数（中文按字计）。"""
    return len(normalize_space(value))


# ---------------------------------------------------------------------------
# 4. 数值内核：分布统计、区间估计与一致性系数
# ---------------------------------------------------------------------------


def parse_iso_datetime(value: Any) -> Any:
    """解析 ISO 8601 时间戳；带 Z 后缀按 UTC 处理，失败返回 None。

    单独实现而不依赖第三方库：环境只保证标准库，且必须对"2026-11-16"这类
    只有日期的写法给出确定结论（可解析但没有时区）。
    """
    text = normalize_space(value)
    if not text or not ISO_HINT_RE.match(text):
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def has_timezone(stamp: Any) -> bool:
    """时间戳是否带时区信息。"""
    if stamp is None:
        return False
    return stamp.tzinfo is not None and stamp.utcoffset() is not None


def normal_cdf(value: float) -> float:
    """标准正态分布 CDF（基于 math.erf，标准库实现）。"""
    return 0.5 * (1.0 + math.erf(float(value) / math.sqrt(2.0)))


def wilson_interval(successes: int, total: int,
                    z: float = 1.96) -> tuple[float, float, float]:
    """Wilson 得分区间：返回 (下界, 上界, 中心点)。

    小样本下比正态近似稳健；分母为 0 时返回 (0.0, 0.0, 0.0)。
    """
    if total <= 0:
        return (0.0, 0.0, 0.0)
    proportion = successes / total
    denominator = 1.0 + (z * z) / total
    center = (proportion + (z * z) / (2.0 * total)) / denominator
    spread = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / total
        + (z * z) / (4.0 * total * total))
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    return (lower, upper, center)


def shannon_entropy(counts: Sequence[int]) -> float:
    """分类分布的香农熵（自然对数，单位 nat）。

    counts 全为 0 时返回 0.0；全落在同一类时熵为 0.0。
    """
    total = sum(int(item) for item in counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for item in counts:
        count = int(item)
        if count <= 0:
            continue
        proportion = count / total
        entropy -= proportion * math.log(proportion)
    return entropy


def herfindahl_index(counts: Sequence[int]) -> float:
    """分类分布的赫芬达尔指数：Σ(份额²)。

    全部落在同一类时为 1.0；三类均分时为 1/3。
    """
    total = sum(int(item) for item in counts)
    if total <= 0:
        return 0.0
    return sum((int(item) / total) ** 2 for item in counts)


def cohens_kappa(pairs: Sequence[tuple[str, str]]) -> float | None:
    """Cohen's Kappa：两个标注者对同一批条目的分类一致性。

    pairs 为 (标注者A, 标注者B) 的序列。样本少于 2 条时 Kappa 无定义，
    返回 None（不返回 0 冒充"完全不一致"）；期望一致度为 1 时按定义取
    1.0（完全一致）或 0.0（完全不一致）。
    """
    if len(pairs) < 2:
        return None
    total = len(pairs)
    observed = sum(1 for left, right in pairs if left == right) / total
    counts_left: dict[str, int] = {}
    counts_right: dict[str, int] = {}
    for left, right in pairs:
        counts_left[left] = counts_left.get(left, 0) + 1
        counts_right[right] = counts_right.get(right, 0) + 1
    labels = set(counts_left) | set(counts_right)
    expected = sum(
        (counts_left.get(label, 0) / total) * (counts_right.get(label, 0) / total)
        for label in labels)
    if abs(1.0 - expected) < 1e-12:
        return 1.0 if abs(observed - 1.0) < 1e-12 else 0.0
    return (observed - expected) / (1.0 - expected)


def distribution_ratio(counts: Mapping[str, int]) -> dict[str, float]:
    """分类计数 -> 各类份额（四舍五入到 6 位，合计可复算）。"""
    total = sum(int(counts.get(key, 0)) for key in CATEGORY_ORDER)
    out: dict[str, float] = {}
    for key in CATEGORY_ORDER:
        out[key] = _round(_safe_ratio(int(counts.get(key, 0)), total), 6)
    return out


# ---------------------------------------------------------------------------
# 5. 枚举归一化：类别、严重度、导师确认决定
# ---------------------------------------------------------------------------


def parse_category(value: Any) -> str | None:
    """把分类书写解析为三类之一；无法解析返回 None。

    只接受三类受控值与约定别名；空值、数字与布尔一律拒绝，避免把
    "尚未决定"与"必须改"混为一谈。非法值由调用方登记违规，不猜最近的一类。
    """
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None
    text = normalize_space(value)
    if not text:
        return None
    return CATEGORY_ALIASES.get(normalize_key(text))


def category_label(value: Any) -> str:
    """类别 -> 中文标签。"""
    key = _as_text(value).strip()
    return CATEGORY_LABELS.get(key, "未分类")


def parse_severity(value: Any) -> tuple[str, bool]:
    """把严重度解析为规范键。返回 (规范键, 是否命中已知别名)。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return SEV_UNSPECIFIED, False
    text = normalize_space(value)
    if not text:
        return SEV_UNSPECIFIED, False
    canonical = SEVERITY_ALIASES.get(normalize_key(text))
    if canonical is not None:
        return canonical, True
    return SEV_UNSPECIFIED, False


def severity_label(value: Any) -> str:
    """严重度 -> 中文标签。"""
    key = _as_text(value).strip()
    return SEVERITY_LABELS.get(key, SEVERITY_LABELS[SEV_UNSPECIFIED])


def severity_weight(value: Any) -> int:
    """严重度 -> 优先级权重（未标注计 0）。"""
    key = _as_text(value).strip()
    return SEVERITY_WEIGHTS.get(key, 0)


def parse_confirmation(value: Any) -> str | None:
    """把导师确认书写解析为四种受控状态之一；无法解析返回 None。"""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None
    text = normalize_space(value)
    if not text:
        return None
    return CONFIRMATION_ALIASES.get(normalize_key(text))


def confirmation_label(value: Any) -> str:
    """确认状态 -> 中文标签。"""
    key = _as_text(value).strip()
    return CONFIRMATION_LABELS.get(key, "未登记")


# ---------------------------------------------------------------------------
# 6. 数据模型（每个都有显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class ReviewComment:
    """一条审稿意见：正文 + 审稿人自荐类别 + 严重度 + 涉及章节。"""

    comment_id: str = ""
    reviewer_id: str = ""
    text: str = ""
    reviewer_category: str = ""
    reviewer_category_valid: bool = False
    severity: str = SEV_UNSPECIFIED
    severity_recognized: bool = True
    sections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "reviewer_id": self.reviewer_id,
            "text": self.text,
            "text_length": text_length(self.text),
            "text_sha256": sha256_text(normalize_space(self.text)),
            "reviewer_category": self.reviewer_category,
            "reviewer_category_valid": self.reviewer_category_valid,
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "severity_weight": severity_weight(self.severity),
            "sections": list(self.sections),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewComment":
        data = _as_mapping(payload)
        raw_category = normalize_space(
            data.get("reviewer_category") or data.get("suggested_category")
            or data.get("category"))
        parsed_category = parse_category(raw_category)
        raw_severity = normalize_space(
            data.get("severity") or data.get("reviewer_severity"))
        severity, recognized = parse_severity(raw_severity)
        return cls(
            comment_id=_as_text(data.get("comment_id")
                               or data.get("id")).strip(),
            reviewer_id=normalize_space(data.get("reviewer_id")
                                       or data.get("reviewer")),
            text=normalize_space(data.get("text")
                                 or data.get("comment")
                                 or data.get("body")),
            reviewer_category=(parsed_category or raw_category),
            reviewer_category_valid=parsed_category is not None,
            severity=severity,
            severity_recognized=recognized,
            sections=_as_text_list(data.get("sections")
                                   or data.get("section")),
        )


@dataclass
class EvidenceItem:
    """稿件证据库中的一条已登记证据。"""

    evidence_id: str = ""
    kind: str = ""
    locator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind,
            "locator": self.locator,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceItem":
        data = _as_mapping(payload)
        return cls(
            evidence_id=_as_text(data.get("evidence_id")
                                 or data.get("id")).strip(),
            kind=normalize_space(data.get("kind") or data.get("type")),
            locator=normalize_space(data.get("locator")
                                    or data.get("section")
                                    or data.get("location")),
            note=normalize_space(data.get("note") or data.get("description")),
        )


@dataclass
class Advisor:
    """已登记的导师（确认人）名单条目。"""

    name: str = ""
    role: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Advisor":
        data = _as_mapping(payload)
        return cls(
            name=normalize_space(data.get("name")
                                 or data.get("advisor")
                                 or data.get("supervisor")),
            role=normalize_space(data.get("role") or data.get("position")),
        )


@dataclass
class ClassificationDecision:
    """一条分类决定记录：意见编号 + 三类之一 + 理由 + 证据 + 修改要求。"""

    decision_id: str = ""
    comment_id: str = ""
    category: str = ""
    rationale: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    action_plan: str = ""
    decided_by: str = ""
    decided_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "comment_id": self.comment_id,
            "category": self.category,
            "category_label": category_label(self.category),
            "rationale": self.rationale,
            "rationale_length": text_length(self.rationale),
            "evidence_ids": list(self.evidence_ids),
            "evidence_count": len(self.evidence_ids),
            "action_plan": self.action_plan,
            "action_length": text_length(self.action_plan),
            "decided_by": self.decided_by,
            "decided_at": self.decided_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClassificationDecision":
        data = _as_mapping(payload)
        raw_category = normalize_space(data.get("category")
                                       or data.get("classification"))
        parsed_category = parse_category(raw_category)
        return cls(
            decision_id=_as_text(data.get("decision_id")
                                 or data.get("id")).strip(),
            comment_id=_as_text(data.get("comment_id")
                                or data.get("comment")).strip(),
            category=(parsed_category or raw_category),
            rationale=normalize_space(data.get("rationale")
                                      or data.get("reason")
                                      or data.get("justification")),
            evidence_ids=_as_text_list(data.get("evidence_ids")
                                       or data.get("evidence_id")),
            action_plan=normalize_space(data.get("action_plan")
                                        or data.get("required_action")
                                        or data.get("action")
                                        or data.get("revision_action")),
            decided_by=normalize_space(data.get("decided_by")
                                       or data.get("classifier")),
            decided_at=normalize_space(data.get("decided_at")
                                       or data.get("decided")),
        )


@dataclass
class AdvisorConfirmation:
    """导师对一条意见分类的一次确认记录。"""

    confirmation_id: str = ""
    comment_id: str = ""
    decision: str = ""
    advisor: str = ""
    confirmed_at: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "confirmation_id": self.confirmation_id,
            "comment_id": self.comment_id,
            "decision": self.decision,
            "decision_label": confirmation_label(self.decision),
            "advisor": self.advisor,
            "confirmed_at": self.confirmed_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AdvisorConfirmation":
        data = _as_mapping(payload)
        raw_decision = normalize_space(data.get("decision")
                                       or data.get("status")
                                       or data.get("confirmation"))
        parsed_decision = parse_confirmation(raw_decision)
        return cls(
            confirmation_id=_as_text(data.get("confirmation_id")
                                     or data.get("id")).strip(),
            comment_id=_as_text(data.get("comment_id")
                                or data.get("comment")).strip(),
            decision=(parsed_decision or raw_decision),
            advisor=normalize_space(data.get("advisor")
                                    or data.get("confirmed_by")
                                    or data.get("supervisor")),
            confirmed_at=normalize_space(data.get("confirmed_at")
                                         or data.get("confirmed")
                                         or data.get("timestamp")),
            note=normalize_space(data.get("note") or data.get("comment")),
        )


@dataclass
class CommentVerdict:
    """一条意见的最终判定：分类 + 完备性 + 确认状态 + 优先级。"""

    comment_id: str = ""
    category: str = ""
    status: str = STATUS_UNCLASSIFIED
    rationale: str = ""
    severity: str = SEV_UNSPECIFIED
    sections: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    resolved_evidence_ids: list[str] = field(default_factory=list)
    unknown_evidence_ids: list[str] = field(default_factory=list)
    evidence_required: bool = False
    evidence_complete: bool = False
    action_required: bool = False
    action_complete: bool = False
    advisor_decision: str = CONF_PENDING
    advisor: str = ""
    confirmed_at: str = ""
    issue_codes: list[str] = field(default_factory=list)
    priority_score: int = 0
    priority_rank: int = 0
    reviewer_category: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "category": self.category,
            "category_label": category_label(self.category),
            "status": self.status,
            "status_label": COMMENT_STATUS_LABELS.get(self.status, "未登记"),
            "rationale": self.rationale,
            "rationale_length": text_length(self.rationale),
            "severity": self.severity,
            "severity_label": severity_label(self.severity),
            "sections": list(self.sections),
            "evidence_ids": list(self.evidence_ids),
            "resolved_evidence_ids": list(self.resolved_evidence_ids),
            "unknown_evidence_ids": list(self.unknown_evidence_ids),
            "evidence_required": self.evidence_required,
            "evidence_complete": self.evidence_complete,
            "action_required": self.action_required,
            "action_complete": self.action_complete,
            "advisor_decision": self.advisor_decision,
            "advisor_decision_label": confirmation_label(self.advisor_decision),
            "advisor": self.advisor,
            "confirmed_at": self.confirmed_at,
            "issue_codes": list(self.issue_codes),
            "priority_score": self.priority_score,
            "priority_rank": self.priority_rank,
            "reviewer_category": self.reviewer_category,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommentVerdict":
        data = _as_mapping(payload)
        return cls(
            comment_id=_as_text(data.get("comment_id")),
            category=_as_text(data.get("category")),
            status=_as_text(data.get("status")) or STATUS_UNCLASSIFIED,
            rationale=normalize_space(data.get("rationale")),
            severity=_as_text(data.get("severity")) or SEV_UNSPECIFIED,
            sections=_as_text_list(data.get("sections")),
            evidence_ids=_as_text_list(data.get("evidence_ids")),
            resolved_evidence_ids=_as_text_list(
                data.get("resolved_evidence_ids")),
            unknown_evidence_ids=_as_text_list(data.get("unknown_evidence_ids")),
            evidence_required=_as_bool(data.get("evidence_required")),
            evidence_complete=_as_bool(data.get("evidence_complete")),
            action_required=_as_bool(data.get("action_required")),
            action_complete=_as_bool(data.get("action_complete")),
            advisor_decision=_as_text(data.get("advisor_decision"))
            or CONF_PENDING,
            advisor=normalize_space(data.get("advisor")),
            confirmed_at=normalize_space(data.get("confirmed_at")),
            issue_codes=_as_text_list(data.get("issue_codes")),
            priority_score=_as_int(data.get("priority_score"), 0),
            priority_rank=_as_int(data.get("priority_rank"), 0),
            reviewer_category=_as_text(data.get("reviewer_category")),
        )

    def is_closed(self) -> bool:
        """该条是否三分类唯一、证据链与修改要求齐备且导师已确认。"""
        return self.status == STATUS_CONFIRMED

    def has_blocking_issue(self) -> bool:
        """是否含阻断级问题（以问题代码集合判定，规则见 collect_issues）。"""
        return any(code not in _WARNING_CODES for code in self.issue_codes)


# ---------------------------------------------------------------------------
# 7. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------

_COMMENT_KEYS = ("comments", "review_comments", "意见清单")
_EVIDENCE_KEYS = ("evidence", "evidence_library", "manuscript_evidence", "证据库")
_DECISION_KEYS = ("classifications", "classification_decisions", "decisions",
                  "分类决定")
_CONFIRMATION_KEYS = ("advisor_confirmations", "confirmations",
                      "mentor_confirmations", "导师确认记录")
_ADVISOR_KEYS = ("advisors", "supervisors", "mentors", "导师名单")


def _pick_key(payload: Mapping[str, Any],
              candidates: Sequence[str]) -> tuple[str, Any]:
    """从多个候选键名中取第一个存在的键；返回 (键名, 值)。"""
    for key in candidates:
        if key in payload:
            return key, payload[key]
    return candidates[0], None


def _require_object_rows(payload: Mapping[str, Any], key: str,
                         where: str) -> list[Mapping[str, Any]]:
    """取一个必填的对象列表；缺字段/类型不符立即抛输入异常。"""
    raw = payload.get(key)
    if raw is None:
        raise ReviewSchemaError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(
                f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_key(getattr(item, attr))
        if not key:
            raise ReviewSchemaError(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise ReviewSchemaError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}"
                f"（第 {seen[key] + 1} 条与第 {index + 1} 条）")
        seen[key] = index


def parse_comments(payload: Mapping[str, Any]) -> list[ReviewComment]:
    """解析审稿意见清单：编号必填且唯一，正文不得为空。"""
    key, raw = _pick_key(payload, _COMMENT_KEYS)
    if raw is None:
        raise ReviewSchemaError(f"092 输入缺字段 {key!r}（审稿意见清单）")
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"092 输入的 {key} 必须是列表")
    if not raw:
        raise ReviewSchemaError("092 输入的审稿意见清单为空：没有意见就无从分类")
    comments: list[ReviewComment] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条不是对象")
        comment = ReviewComment.from_dict(item)
        if not comment.comment_id:
            raise CommentIdentityError(f"{key} 第 {index + 1} 条缺少 comment_id")
        if not comment.text:
            raise ReviewSchemaError(
                f"意见 {comment.comment_id} 缺少正文，无法分类")
        comments.append(comment)
    _check_unique(comments, "comment_id", where="审稿意见清单")
    return comments


def parse_evidence(payload: Mapping[str, Any]) -> list[EvidenceItem]:
    """解析稿件证据库：编号必填且唯一；空库允许（不同意项会因此被判理由不足）。"""
    key, raw = _pick_key(payload, _EVIDENCE_KEYS)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"092 输入的 {key} 必须是列表")
    items: list[EvidenceItem] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条不是对象")
        evidence = EvidenceItem.from_dict(item)
        if not evidence.evidence_id:
            raise EvidenceChainError(
                f"{key} 第 {index + 1} 条缺少 evidence_id")
        items.append(evidence)
    _check_unique(items, "evidence_id", where="稿件证据库")
    return items


def parse_advisors(payload: Mapping[str, Any]) -> list[Advisor]:
    """解析已登记的导师名单：姓名必填且唯一。"""
    key, raw = _pick_key(payload, _ADVISOR_KEYS)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"092 输入的 {key} 必须是列表")
    advisors: list[Advisor] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条不是对象")
        advisor = Advisor.from_dict(item)
        if not advisor.name:
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条缺少姓名")
        advisors.append(advisor)
    _check_unique(advisors, "name", where="导师名单")
    return advisors


def parse_decisions(payload: Mapping[str, Any],
                    comment_index: Mapping[str, ReviewComment]) \
        -> list[ClassificationDecision]:
    """解析分类决定记录：编号必填且唯一，必须指向已知意见。"""
    key, raw = _pick_key(payload, _DECISION_KEYS)
    if raw is None:
        raise ReviewSchemaError(f"092 输入缺字段 {key!r}（分类决定记录）")
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"092 输入的 {key} 必须是列表")
    decisions: list[ClassificationDecision] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条不是对象")
        decision = ClassificationDecision.from_dict(item)
        if not decision.decision_id:
            decision.decision_id = f"D-{index + 1:03d}"
        if not decision.comment_id:
            raise CommentIdentityError(
                f"分类决定 {decision.decision_id} 缺少 comment_id")
        if normalize_key(decision.comment_id) not in comment_index:
            raise CommentIdentityError(
                f"分类决定 {decision.decision_id} 指向的意见 "
                f"{decision.comment_id!r} 不在审稿意见清单中")
        decisions.append(decision)
    _check_unique(decisions, "decision_id", where="分类决定记录")
    return decisions


def parse_confirmations(payload: Mapping[str, Any],
                        comment_index: Mapping[str, ReviewComment]) \
        -> list[AdvisorConfirmation]:
    """解析导师确认记录：编号必填且唯一，必须指向已知意见。"""
    key, raw = _pick_key(payload, _CONFIRMATION_KEYS)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ReviewSchemaError(f"092 输入的 {key} 必须是列表")
    confirmations: list[AdvisorConfirmation] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ReviewSchemaError(f"{key} 第 {index + 1} 条不是对象")
        confirmation = AdvisorConfirmation.from_dict(item)
        if not confirmation.confirmation_id:
            confirmation.confirmation_id = f"CF-{index + 1:03d}"
        if not confirmation.comment_id:
            raise CommentIdentityError(
                f"确认记录 {confirmation.confirmation_id} 缺少 comment_id")
        if normalize_key(confirmation.comment_id) not in comment_index:
            raise CommentIdentityError(
                f"确认记录 {confirmation.confirmation_id} 指向的意见 "
                f"{confirmation.comment_id!r} 不在审稿意见清单中")
        confirmations.append(confirmation)
    _check_unique(confirmations, "confirmation_id", where="导师确认记录")
    return confirmations


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型；缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise ReviewSchemaError(
            f"092 输入必须是 JSON 对象，收到 {type(payload).__name__}")
    comments = parse_comments(payload)
    comment_index = {normalize_key(item.comment_id): item for item in comments}
    evidence = parse_evidence(payload)
    decisions = parse_decisions(payload, comment_index)
    confirmations = parse_confirmations(payload, comment_index)
    advisors = parse_advisors(payload)
    return {
        "raw": {str(key): value for key, value in payload.items()},
        "synthetic": _as_bool(payload.get("synthetic"), default=False),
        "notice": _as_text(payload.get("notice")).strip(),
        "submission_ref": normalize_space(payload.get("submission_ref")
                                          or payload.get("manuscript_ref")),
        "review_id": normalize_space(payload.get("review_id")
                                     or payload.get("review_round")),
        "venue": normalize_space(payload.get("venue")),
        "comments": comments,
        "evidence": evidence,
        "decisions": decisions,
        "confirmations": confirmations,
        "advisors": advisors,
    }


# ---------------------------------------------------------------------------
# 8. 核心算法一：三分类完备性、证据链与修改要求校验
# ---------------------------------------------------------------------------

# 仅作提示、不阻断的问题代码
_WARNING_CODES: frozenset[str] = frozenset({
    CODE_NEAR_DUPLICATE,
    CODE_REVIEWER_CATEGORY_DIVERGES,
    CODE_SEVERITY_UNSPECIFIED,
    CODE_TIMESTAMP_NO_TIMEZONE,
    CODE_EVIDENCE_UNUSED,
})


def group_decisions(decisions: Sequence[ClassificationDecision]) \
        -> dict[str, list[ClassificationDecision]]:
    """按意见编号分组分类决定记录（键为规范化意见编号）。"""
    grouped: dict[str, list[ClassificationDecision]] = {}
    for decision in decisions:
        grouped.setdefault(normalize_key(decision.comment_id),
                           []).append(decision)
    return grouped


def group_confirmations(confirmations: Sequence[AdvisorConfirmation]) \
        -> dict[str, list[AdvisorConfirmation]]:
    """按意见编号分组导师确认记录（键为规范化意见编号）。"""
    grouped: dict[str, list[AdvisorConfirmation]] = {}
    for confirmation in confirmations:
        grouped.setdefault(normalize_key(confirmation.comment_id),
                           []).append(confirmation)
    return grouped


def select_single_decision(
        decisions: Sequence[ClassificationDecision]) \
        -> tuple[ClassificationDecision | None, list[str]]:
    """从同一意见的多条决定中选出唯一生效者。

    返回 (生效决定, 问题代码列表)。零条 -> 未分类；多条且类别互异 -> 多分类；
    多条且类别相同 -> 仍然不合格（"恰好一个"），但按重复登记登记问题代码。
    """
    if not decisions:
        return None, [CODE_COMMENT_UNCLASSIFIED]
    if len(decisions) == 1:
        return decisions[0], []
    categories = {item.category for item in decisions}
    if len(categories) > 1:
        return None, [CODE_MULTI_CLASSIFICATION]
    return decisions[0], [CODE_DUPLICATE_DECISION]


def check_evidence_chain(decision: ClassificationDecision,
                         evidence_index: Mapping[str, EvidenceItem]) \
        -> tuple[list[str], list[str], list[str], bool]:
    """核对不同意项的证据链。

    返回 (已解析证据编号, 悬空证据编号, 问题代码, 证据链是否完备)。
    完备要求：至少 1 条证据编号、全部编号都能在证据库中找到。
    """
    resolved: list[str] = []
    unknown: list[str] = []
    codes: list[str] = []
    for evidence_id in decision.evidence_ids:
        key = normalize_key(evidence_id)
        if key in evidence_index:
            resolved.append(evidence_id)
        else:
            unknown.append(evidence_id)
    if not decision.evidence_ids:
        codes.append(CODE_DISAGREE_EVIDENCE_MISSING)
    else:
        if not resolved:
            codes.append(CODE_DISAGREE_EVIDENCE_MISSING)
        if unknown:
            codes.append(CODE_EVIDENCE_ID_UNKNOWN)
    complete = (not codes) and bool(resolved)
    return resolved, unknown, codes, complete


def check_action_plan(decision: ClassificationDecision,
                      min_action_chars: int) -> tuple[bool, list[str]]:
    """核对必须改项是否写出可执行的修改要求。"""
    length = text_length(decision.action_plan)
    if length < max(1, min_action_chars):
        return False, [CODE_MUST_FIX_ACTION_MISSING]
    return True, []


def check_advisor_confirmation(
        confirmations: Sequence[AdvisorConfirmation],
        advisor_index: Mapping[str, Advisor],
        marker: str) -> tuple[str, str, str, list[str]]:
    """核对导师确认状态。

    返回 (确认状态, 确认人, 确认时间, 问题代码)。程序不替导师裁决：没有确认
    记录一律 pending；多条决定不一致一律 conflict（按 pending 处理，不自动通过）。
    """
    codes: list[str] = []
    if not confirmations:
        return CONF_PENDING, "", "", [CODE_ADVISOR_CONFIRMATION_MISSING]
    decisions = {item.decision for item in confirmations}
    if len(decisions) > 1:
        return CONF_PENDING, "", "", [CODE_ADVISOR_CONFIRMATION_CONFLICT]
    chosen = sorted(confirmations,
                     key=lambda item: (item.confirmed_at,
                                       normalize_key(item.confirmation_id)))
    record = chosen[0]
    state = record.decision
    if state not in CONFIRMATION_ORDER:
        return CONF_PENDING, record.advisor, record.confirmed_at, [
            CODE_ADVISOR_CONFIRMATION_MISSING]
    advisor = advisor_index.get(normalize_key(record.advisor))
    if advisor is None:
        codes.append(CODE_ADVISOR_NOT_REGISTERED)
    else:
        role = advisor.role
        if marker and role and marker not in role:
            codes.append(CODE_ADVISOR_ROLE_INVALID)
    stamp = parse_iso_datetime(record.confirmed_at)
    if stamp is None:
        codes.append(CODE_ADVISOR_TIMESTAMP_INVALID)
    elif not has_timezone(stamp):
        codes.append(CODE_TIMESTAMP_NO_TIMEZONE)
    if state == CONF_PENDING:
        codes.append(CODE_ADVISOR_PENDING)
    elif state == CONF_REJECTED:
        codes.append(CODE_ADVISOR_REJECTED)
    elif state == CONF_REVISION:
        codes.append(CODE_ADVISOR_REVISION_REQUESTED)
    return state, record.advisor, record.confirmed_at, codes


def compute_priority(verdict: CommentVerdict) -> int:
    """复算一条意见的处理优先级分数。

    分数 = 40 × 严重度权重 + 10 × 类别权重 + 5 × 证据数(上限 3)
         + 2 × 涉及章节数；未分类的类别权重记 0。
    """
    category_weight = {
        CATEGORY_MUST_FIX: 3,
        CATEGORY_DISCUSS: 2,
        CATEGORY_DISAGREE: 1,
    }.get(verdict.category, 0)
    evidence_count = min(PRIORITY_EVIDENCE_CAP,
                         len(verdict.resolved_evidence_ids))
    return (PRIORITY_SEVERITY_FACTOR * severity_weight(verdict.severity)
            + PRIORITY_CATEGORY_FACTOR * category_weight
            + PRIORITY_EVIDENCE_FACTOR * evidence_count
            + PRIORITY_SECTION_FACTOR * len(verdict.sections))


def rank_verdicts(verdicts: list[CommentVerdict]) -> list[str]:
    """按优先级分数降序排意见编号；同分按编号升序，保证顺序稳定可复算。"""
    scored: list[tuple[int, str]] = []
    for verdict in verdicts:
        scored.append((verdict.priority_score, verdict.comment_id))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [comment_id for _, comment_id in scored]


def assign_priority(verdicts: list[CommentVerdict]) -> list[str]:
    """就地把分数与名次回填到判定上，并返回排好序的意见编号列表。"""
    order = rank_verdicts(verdicts)
    rank_map = {comment_id: index + 1
                for index, comment_id in enumerate(order)}
    for verdict in verdicts:
        verdict.priority_score = compute_priority(verdict)
        verdict.priority_rank = rank_map.get(verdict.comment_id, 0)
    return order


def detect_near_duplicate_comments(comments: Sequence[ReviewComment],
                                    threshold: float) -> list[tuple[str, str]]:
    """近似重复的意见对：Jaccard 或 Jaro-Winkler 任一达到阈值即视为近重复。"""
    pairs: list[tuple[str, str]] = []
    for index, first in enumerate(comments):
        for second in comments[index + 1:]:
            jaccard = token_jaccard(first.text, second.text)
            winkler = jaro_winkler(normalize_key(first.text),
                                   normalize_key(second.text))
            if jaccard >= threshold or winkler >= threshold:
                pairs.append((first.comment_id, second.comment_id))
    return pairs


def build_verdicts(comments: Sequence[ReviewComment],
                   decisions: Sequence[ClassificationDecision],
                   confirmations: Sequence[AdvisorConfirmation],
                   evidence: Sequence[EvidenceItem],
                   advisors: Sequence[Advisor],
                   *,
                   min_rationale_chars: int = MIN_RATIONALE_CHARS,
                   min_action_chars: int = MIN_ACTION_CHARS,
                   near_duplicate_threshold: float = NEAR_DUPLICATE_THRESHOLD,
                   mentor_role_marker: str = MENTOR_ROLE_MARKER) \
        -> list[CommentVerdict]:
    """为每条意见生成唯一判定：分类 + 完备性 + 确认状态 + 优先级。"""
    decision_groups = group_decisions(decisions)
    confirmation_groups = group_confirmations(confirmations)
    evidence_index = {normalize_key(item.evidence_id): item
                      for item in evidence}
    advisor_index = {normalize_key(item.name): item for item in advisors}

    near_duplicates = detect_near_duplicate_comments(
        comments, near_duplicate_threshold)
    duplicate_partner: dict[str, str] = {}
    for left, right in near_duplicates:
        duplicate_partner.setdefault(left, right)
        duplicate_partner.setdefault(right, left)

    used_evidence: set[str] = set()
    verdicts: list[CommentVerdict] = []
    for comment in comments:
        key = normalize_key(comment.comment_id)
        chosen, decision_codes = select_single_decision(
            decision_groups.get(key, []))
        codes: list[str] = list(decision_codes)
        verdict = CommentVerdict(
            comment_id=comment.comment_id,
            reviewer_category=comment.reviewer_category,
            severity=comment.severity,
            sections=list(comment.sections),
        )
        if chosen is None:
            verdict.status = (STATUS_UNCLASSIFIED
                              if decision_codes == [CODE_COMMENT_UNCLASSIFIED]
                              else STATUS_MULTI_CLASSIFIED)
            verdict.category = ""
            verdict.advisor_decision = CONF_PENDING
        else:
            verdict.category = chosen.category
            verdict.rationale = chosen.rationale
            verdict.evidence_ids = list(chosen.evidence_ids)
            if chosen.category not in CATEGORY_ORDER:
                codes.append(CODE_CATEGORY_INVALID)
            if text_length(chosen.rationale) == 0:
                codes.append(CODE_RATIONALE_MISSING)
            elif text_length(chosen.rationale) < max(1, min_rationale_chars):
                codes.append(CODE_RATIONALE_TOO_SHORT)
            if chosen.category == CATEGORY_DISAGREE:
                verdict.evidence_required = True
                resolved, unknown, chain_codes, complete = check_evidence_chain(
                    chosen, evidence_index)
                verdict.resolved_evidence_ids = resolved
                verdict.unknown_evidence_ids = unknown
                verdict.evidence_complete = complete
                codes.extend(chain_codes)
                for evidence_id in resolved:
                    used_evidence.add(normalize_key(evidence_id))
            if chosen.category == CATEGORY_MUST_FIX:
                verdict.action_required = True
                complete, action_codes = check_action_plan(
                    chosen, min_action_chars)
                verdict.action_complete = complete
                codes.extend(action_codes)
            if comment.reviewer_category and comment.reviewer_category_valid:
                if comment.reviewer_category != chosen.category:
                    codes.append(CODE_REVIEWER_CATEGORY_DIVERGES)
            if not comment.severity_recognized:
                codes.append(CODE_SEVERITY_UNSPECIFIED)
            if comment.comment_id in duplicate_partner:
                codes.append(CODE_NEAR_DUPLICATE)
            state, advisor, confirmed_at, confirm_codes = \
                check_advisor_confirmation(
                    confirmation_groups.get(key, []),
                    advisor_index, mentor_role_marker)
            verdict.advisor_decision = state
            verdict.advisor = advisor
            verdict.confirmed_at = confirmed_at
            codes.extend(confirm_codes)
            verdict.status = derive_status(verdict, codes)
        verdict.issue_codes = sorted(set(codes))
        verdicts.append(verdict)
    assign_priority(verdicts)
    return verdicts


def derive_status(verdict: CommentVerdict, codes: Sequence[str]) -> str:
    """由完备性与确认状态推导该条的闭环状态。

    优先级：未分类 > 多分类 > 导师否决 > 导师要求改分类 > 导师待确认 > 已闭环。
    """
    blocking = [code for code in codes if code not in _WARNING_CODES]
    if CODE_COMMENT_UNCLASSIFIED in blocking:
        return STATUS_UNCLASSIFIED
    if CODE_MULTI_CLASSIFICATION in blocking or \
            CODE_DUPLICATE_DECISION in blocking:
        return STATUS_MULTI_CLASSIFIED
    if CODE_CATEGORY_INVALID in blocking:
        return STATUS_UNCLASSIFIED
    if verdict.advisor_decision == CONF_REJECTED:
        return STATUS_REJECTED_BY_ADVISOR
    if verdict.advisor_decision == CONF_REVISION:
        return STATUS_REVISION_REQUESTED
    if blocking:
        return STATUS_PENDING_ADVISOR
    if verdict.advisor_decision == CONF_CONFIRMED:
        return STATUS_CONFIRMED
    return STATUS_PENDING_ADVISOR


def collect_issues(verdicts: Sequence[CommentVerdict],
                   evidence: Sequence[EvidenceItem]) -> list[dict[str, Any]]:
    """汇总问题清单：阻断级与提示级分开登记。"""
    used: set[str] = set()
    for verdict in verdicts:
        for evidence_id in verdict.resolved_evidence_ids:
            used.add(normalize_key(evidence_id))
    issues: list[dict[str, Any]] = []
    for verdict in verdicts:
        for code in verdict.issue_codes:
            severity = (SEVERITY_WARNING if code in _WARNING_CODES
                        else SEVERITY_BLOCKING)
            issues.append({
                "code": code,
                "severity": severity,
                "comment_id": verdict.comment_id,
                "category": verdict.category,
                "detail": _issue_detail(code, verdict),
            })
    for item in evidence:
        if normalize_key(item.evidence_id) not in used:
            issues.append({
                "code": CODE_EVIDENCE_UNUSED,
                "severity": SEVERITY_WARNING,
                "comment_id": "",
                "category": "",
                "detail": (f"证据 {item.evidence_id} 已登记但未被任何不同意项引用"),
            })
    issues.sort(key=lambda entry: (
        VIOLATION_ORDER.get(entry["severity"], 9),
        entry["code"], entry["comment_id"], entry["detail"]))
    return issues


def _issue_detail(code: str, verdict: CommentVerdict) -> str:
    """问题代码 -> 可读说明（只描述事实，不给学术判断）。"""
    mapping: dict[str, str] = {
        CODE_COMMENT_UNCLASSIFIED: "该条意见没有分类决定记录",
        CODE_MULTI_CLASSIFICATION: "该条意见登记了多个互不相同的分类",
        CODE_DUPLICATE_DECISION: "该条意见重复登记了同一条分类（应恰好一条）",
        CODE_CATEGORY_INVALID: "分类值不属于必须改/可讨论/不同意三类",
        CODE_RATIONALE_MISSING: "缺少分类理由",
        CODE_RATIONALE_TOO_SHORT: "分类理由过短，无法逐条复核",
        CODE_DISAGREE_EVIDENCE_MISSING: "不同意项没有可核对的已登记证据（理由不足）",
        CODE_EVIDENCE_ID_UNKNOWN: "引用的证据编号不在证据库中",
        CODE_DISAGREE_CHAIN_INCOMPLETE: "不同意项的证据链不完整",
        CODE_MUST_FIX_ACTION_MISSING: "必须改项缺少可执行的修改要求",
        CODE_ADVISOR_CONFIRMATION_MISSING: "没有导师确认记录",
        CODE_ADVISOR_CONFIRMATION_CONFLICT: "同一意见存在互相冲突的导师确认",
        CODE_ADVISOR_NOT_REGISTERED: "确认人不在已登记的导师名单中",
        CODE_ADVISOR_ROLE_INVALID: "确认人的角色不是导师",
        CODE_ADVISOR_PENDING: "导师尚未给出确认结论",
        CODE_ADVISOR_REJECTED: "导师否决了该条分类",
        CODE_ADVISOR_REVISION_REQUESTED: "导师要求修改该条分类",
        CODE_ADVISOR_TIMESTAMP_INVALID: "确认时间戳无法解析",
        CODE_NEAR_DUPLICATE: "该条意见与另一条意见措辞高度重复",
        CODE_REVIEWER_CATEGORY_DIVERGES: "审稿人自荐类别与本步分类不一致",
        CODE_SEVERITY_UNSPECIFIED: "该条意见未标注严重度",
        CODE_TIMESTAMP_NO_TIMEZONE: "确认时间戳缺少时区信息",
        CODE_EVIDENCE_UNUSED: "证据已登记但未被引用",
    }
    base = mapping.get(code, code)
    if code == CODE_NEAR_DUPLICATE:
        return f"{base}（判定阈值由配置给出）"
    return base


# ---------------------------------------------------------------------------
# 9. 核心算法二：分布统计、优先级与审稿人自荐类别一致性
# ---------------------------------------------------------------------------


def compute_category_counts(verdicts: Sequence[CommentVerdict]) \
        -> dict[str, int]:
    """三类计数：未分类与多分类不计入任何一类。"""
    counts = {key: 0 for key in CATEGORY_ORDER}
    for verdict in verdicts:
        if verdict.category in counts:
            counts[verdict.category] += 1
    return counts


def compute_classified_total(verdicts: Sequence[CommentVerdict]) -> int:
    """恰好落入三类的意见条数（未分类/多分类不计入）。"""
    return sum(1 for verdict in verdicts if verdict.category in CATEGORY_ORDER)


def compute_agreement_pairs(comments: Sequence[ReviewComment],
                             verdicts: Sequence[CommentVerdict]) \
        -> list[tuple[str, str]]:
    """构造（审稿人自荐类别, 本步分类）配对，用于 Kappa 一致性计算。"""
    verdict_index = {normalize_key(item.comment_id): item
                     for item in verdicts}
    pairs: list[tuple[str, str]] = []
    for comment in comments:
        if not comment.reviewer_category_valid:
            continue
        verdict = verdict_index.get(normalize_key(comment.comment_id))
        if verdict is None or verdict.category not in CATEGORY_ORDER:
            continue
        pairs.append((comment.reviewer_category, verdict.category))
    return pairs


def compute_summary(comments: Sequence[ReviewComment],
                    evidence: Sequence[EvidenceItem],
                    decisions: Sequence[ClassificationDecision],
                    confirmations: Sequence[AdvisorConfirmation],
                    advisors: Sequence[Advisor],
                    verdicts: Sequence[CommentVerdict],
                    issues: Sequence[Mapping[str, Any]],
                    priority_order: Sequence[str]) -> dict[str, Any]:
    """总账：计数、比例、熵、集中度、完备率与确认闭环率。"""
    counts = compute_category_counts(verdicts)
    total = len(comments)
    classified_total = compute_classified_total(verdicts)
    ratios = distribution_ratio(counts)
    entropy = shannon_entropy([counts[key] for key in CATEGORY_ORDER])
    hhi = herfindahl_index([counts[key] for key in CATEGORY_ORDER])
    disagree_total = counts.get(CATEGORY_DISAGREE, 0)
    disagree_complete = sum(
        1 for verdict in verdicts
        if verdict.category == CATEGORY_DISAGREE and verdict.evidence_complete)
    must_fix_total = counts.get(CATEGORY_MUST_FIX, 0)
    must_fix_complete = sum(
        1 for verdict in verdicts
        if verdict.category == CATEGORY_MUST_FIX and verdict.action_complete)
    confirmed_total = sum(1 for verdict in verdicts
                          if verdict.advisor_decision == CONF_CONFIRMED)
    closed_total = sum(1 for verdict in verdicts if verdict.is_closed())
    blocking_count = sum(1 for issue in issues
                         if issue.get("severity") == SEVERITY_BLOCKING)
    warning_count = sum(1 for issue in issues
                        if issue.get("severity") == SEVERITY_WARNING)
    pairs = compute_agreement_pairs(comments, verdicts)
    kappa = cohens_kappa(pairs)
    lower, upper, center = wilson_interval(closed_total, total)
    return {
        "comment_total": total,
        "decision_total": len(decisions),
        "evidence_total": len(evidence),
        "confirmation_total": len(confirmations),
        "advisor_total": len(advisors),
        "classified_total": classified_total,
        "unclassified_total": total - classified_total,
        "category_counts": dict(counts),
        "category_ratios": ratios,
        "entropy": _round(entropy, 6),
        "concentration_index": _round(hhi, 6),
        "classification_coverage_ratio": _round(
            _safe_ratio(classified_total, total), 6),
        "disagree_total": disagree_total,
        "disagree_evidence_complete_total": disagree_complete,
        "disagree_evidence_complete_ratio": _round(
            _safe_ratio(disagree_complete, disagree_total), 6),
        "must_fix_total": must_fix_total,
        "must_fix_action_complete_total": must_fix_complete,
        "must_fix_action_complete_ratio": _round(
            _safe_ratio(must_fix_complete, must_fix_total), 6),
        "advisor_confirmed_total": confirmed_total,
        "advisor_confirmation_ratio": _round(
            _safe_ratio(confirmed_total, total), 6),
        "closed_total": closed_total,
        "closure_ratio": _round(_safe_ratio(closed_total, total), 6),
        "closure_interval_lower": _round(lower, 6),
        "closure_interval_upper": _round(upper, 6),
        "closure_interval_center": _round(center, 6),
        "agreement_pair_total": len(pairs),
        "reviewer_category_kappa": (None if kappa is None
                                    else _round(kappa, 6)),
        "blocking_issue_total": blocking_count,
        "warning_issue_total": warning_count,
        "priority_order": list(priority_order),
    }


def compute_gate(verdicts: Sequence[CommentVerdict]) -> dict[str, Any]:
    """阶段门禁：分类不完整 / 导师否决 > 待确认 > 全部闭环。"""
    unclassified = [item.comment_id for item in verdicts
                    if item.status == STATUS_UNCLASSIFIED]
    multi = [item.comment_id for item in verdicts
             if item.status == STATUS_MULTI_CLASSIFIED]
    rejected = [item.comment_id for item in verdicts
                if item.status == STATUS_REJECTED_BY_ADVISOR]
    revision = [item.comment_id for item in verdicts
                if item.status == STATUS_REVISION_REQUESTED]
    pending = [item.comment_id for item in verdicts
               if item.status == STATUS_PENDING_ADVISOR]
    confirmed = [item.comment_id for item in verdicts
                 if item.status == STATUS_CONFIRMED]
    if unclassified or multi:
        state = "blocked_incomplete_classification"
    elif rejected:
        state = "blocked_advisor_rejected"
    elif revision:
        state = "blocked_advisor_revision_requested"
    elif pending:
        state = "pending_advisor_confirmation"
    else:
        state = "confirmed_by_supervisor"
    reasons: list[str] = []
    if unclassified:
        reasons.append(f"{len(unclassified)} 条意见未分类")
    if multi:
        reasons.append(f"{len(multi)} 条意见存在多个互异分类")
    if rejected:
        reasons.append(f"{len(rejected)} 条分类被导师否决")
    if revision:
        reasons.append(f"{len(revision)} 条分类被导师要求修改")
    if pending:
        reasons.append(f"{len(pending)} 条意见尚未获得导师确认")
    if not reasons:
        reasons.append("全部意见恰好落入三类且均已由导师确认")
    return {
        "state": state,
        "confirmed_comment_ids": confirmed,
        "pending_comment_ids": pending,
        "unclassified_comment_ids": unclassified,
        "multi_classified_comment_ids": multi,
        "rejected_comment_ids": rejected,
        "revision_requested_comment_ids": revision,
        "blocking_reasons": reasons,
    }


# ---------------------------------------------------------------------------
# 10. 分类决定台账：追加式哈希链与逐条复算
# ---------------------------------------------------------------------------


def ledger_genesis(comments: Sequence[ReviewComment],
                   evidence: Sequence[EvidenceItem],
                   advisors: Sequence[Advisor]) -> str:
    """链的起点：由输入内容共同决定，换输入必换链头。"""
    return sha256_obj({
        "step": STEP_NUM,
        "comments": [item.to_dict() for item in comments],
        "evidence": [item.to_dict() for item in evidence],
        "advisors": [item.to_dict() for item in advisors],
    })


def ledger_payload(entry: Mapping[str, Any]) -> dict[str, Any]:
    """参与哈希的字段：固定集合，避免渲染标签变化造成链校验误报。"""
    payload: dict[str, Any] = {}
    for key in DECISION_CHAIN_FIELDS:
        if key == "entry_hash":
            continue
        payload[key] = entry.get(key, "")
    return payload


def build_ledger(decisions: Sequence[ClassificationDecision],
                 comments: Sequence[ReviewComment]) -> list[dict[str, Any]]:
    """按（意见编号, 决定编号）排序后逐条追加，形成可复算的哈希链。"""
    ordered = sorted(decisions, key=lambda item: (
        normalize_key(item.comment_id), normalize_key(item.decision_id)))
    prev = ""
    entries: list[dict[str, Any]] = []
    for index, item in enumerate(ordered, 1):
        entry = {
            "seq": index,
            "comment_id": item.comment_id,
            "category": item.category,
            "rationale_sha256": sha256_text(normalize_space(item.rationale)),
            "evidence_ids": "; ".join(item.evidence_ids),
            "action_sha256": sha256_text(normalize_space(item.action_plan)),
            "prev_hash": prev,
            "entry_hash": "",
        }
        entry["entry_hash"] = sha256_obj(ledger_payload(entry))
        prev = entry["entry_hash"]
        entries.append(entry)
    return entries


def verify_ledger(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """从台账行重算整条哈希链，逐条核对前驱哈希与记录哈希。"""
    ordered = sorted(rows, key=lambda item: int(
        _as_int(item.get("seq"), 0)))
    mismatches: list[str] = []
    prev = ""
    for index, row in enumerate(ordered, 1):
        if str(row.get("prev_hash", "")) != prev:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）前驱哈希不连续")
        expected = sha256_obj(ledger_payload(row))
        if str(row.get("entry_hash", "")) != expected:
            mismatches.append(
                f"第 {index} 条（seq={row.get('seq')}）记录哈希不可复算")
        prev = str(row.get("entry_hash", ""))
    seqs = [int(_as_int(row.get("seq"), 0)) for row in ordered]
    return {
        "ok": bool(rows) and not mismatches
        and seqs == list(range(1, len(ordered) + 1)),
        "length": len(ordered),
        "head": prev,
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# 11. 上游读取与交叉核对（可选；缺失如实记为不可用）
# ---------------------------------------------------------------------------


def summarize_upstream(view: Any) -> dict[str, Any]:
    """上游产物可用性摘要：只登记事实，不推断其结论。"""
    files: list[str] = []
    try:
        files = sorted(p.name for p in view.files("*") if p.is_file())
    except (MissingInputError, FileNotFoundError, OSError):
        files = []
    try:
        artifact = str(view.path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        artifact = str(view.path)
    return {
        "step": int(getattr(view, "num", 0)),
        "available": True,
        "artifact": artifact,
        "files": files,
    }


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 087 修订记录与 091 答辩题库（可选）；缺失如实记为不可用。

    上游不可用时**不得**据此推断内容，也不算本步失败——这里只如实登记
    「有没有、有什么、多大」，供人工判断。
    """
    summary: dict[str, Any] = {}
    for step, label in ((UPSTREAM_REVISION, "087 修订记录"),
                        (UPSTREAM_QA_BANK, "091 答辩题库")):
        spec = spec_of(step)
        view = ctx.upstream(step, optional=True)
        if view is None:
            summary[f"upstream_{step:03d}"] = {
                "step": step,
                "label": label,
                "available": False,
                "artifact": spec.artifact_rel,
                "path": "",
                "sha256": "",
                "size_bytes": 0,
                "detail": "",
                "reason": (f"上游 {step:03d} 产物不存在（按可选输入处理，"
                           "不推断其内容）"),
            }
            continue
        path = _Path(view.path)
        try:
            payload = path.read_bytes()
        except OSError as exc:
            summary[f"upstream_{step:03d}"] = {
                "step": step,
                "label": label,
                "available": True,
                "artifact": spec.artifact_rel,
                "path": _relative_to_root(path),
                "sha256": "",
                "size_bytes": 0,
                "detail": "",
                "reason": f"上游 {step:03d} 读取失败：{exc}",
            }
            continue
        entry: dict[str, Any] = {
            "step": step,
            "label": label,
            "available": True,
            "artifact": spec.artifact_rel,
            "path": _relative_to_root(path),
            "sha256": io.sha256_bytes(payload),
            "size_bytes": len(payload),
            "detail": "",
            "reason": "",
        }
        text = payload.decode("utf-8", errors="replace")
        entry["detail"] = (f"按字符计 {len(text)} 个字符；"
                           f"标题行 {text.count(chr(10) + '#')} 处")
        entry["heading_total"] = sum(
            1 for line in text.splitlines() if line.startswith("#"))
        entry["byte_length"] = len(payload)
        summary[f"upstream_{step:03d}"] = entry
    return summary


def cross_check_upstream(summary: Mapping[str, Any],
                         comment_total: int) -> dict[str, Any]:
    """把上游可用性与本步意见数对照，输出可核对结论。"""
    revision = _as_mapping(summary.get(f"upstream_{UPSTREAM_REVISION:03d}"))
    qa_bank = _as_mapping(summary.get(f"upstream_{UPSTREAM_QA_BANK:03d}"))
    revision_available = _as_bool(revision.get("available"))
    qa_available = _as_bool(qa_bank.get("available"))
    return {
        "revision_available": revision_available,
        "qa_bank_available": qa_available,
        "revision_heading_total": _as_int(revision.get("heading_total"), 0),
        "qa_bank_heading_total": _as_int(qa_bank.get("heading_total"), 0),
        "comment_total": comment_total,
        "verifiable": revision_available or qa_available,
        "counts_compared": revision_available or qa_available,
        "detail": ("已按上游产物可用性与本步意见数登记对照口径"
                   if (revision_available or qa_available) else
                   "上游 087 与 091 均不可用，未做对照（不据此判定缺失）"),
    }


# ---------------------------------------------------------------------------
# 12. 产物渲染
# ---------------------------------------------------------------------------


def render_classification_rows(verdicts: Sequence[CommentVerdict]) \
        -> list[dict[str, Any]]:
    """逐条分类明细（CSV 行）。"""
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        rows.append({
            "comment_id": verdict.comment_id,
            "reviewer_id": "",
            "severity": verdict.severity,
            "severity_label": severity_label(verdict.severity),
            "severity_weight": severity_weight(verdict.severity),
            "sections": "; ".join(verdict.sections),
            "category": verdict.category,
            "category_label": category_label(verdict.category),
            "status": verdict.status,
            "status_label": COMMENT_STATUS_LABELS.get(verdict.status, "未登记"),
            "rationale_chars": text_length(verdict.rationale),
            "evidence_required": "1" if verdict.evidence_required else "0",
            "evidence_ids": "; ".join(verdict.evidence_ids),
            "evidence_resolved": len(verdict.resolved_evidence_ids),
            "evidence_unknown": len(verdict.unknown_evidence_ids),
            "evidence_chain_complete": "1" if verdict.evidence_complete else "0",
            "action_required": "1" if verdict.action_required else "0",
            "action_chars": text_length(verdict.rationale),
            "action_complete": "1" if verdict.action_complete else "0",
            "advisor_status": verdict.advisor_decision,
            "advisor": verdict.advisor,
            "confirmed_at": verdict.confirmed_at,
            "priority_score": verdict.priority_score,
            "priority_rank": verdict.priority_rank,
            "issue_codes": "; ".join(verdict.issue_codes),
        })
    return rows


def render_evidence_rows(verdicts: Sequence[CommentVerdict],
                         evidence: Sequence[EvidenceItem]) \
        -> list[dict[str, Any]]:
    """证据链核对表（CSV 行）：只对不同意项与已登记证据出表。"""
    kinds = {normalize_key(item.evidence_id): item.kind
             for item in evidence}
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        if not verdict.evidence_required:
            continue
        rows.append({
            "comment_id": verdict.comment_id,
            "category": verdict.category,
            "chain_required": "1",
            "declared_evidence_count": len(verdict.evidence_ids),
            "resolved_evidence_count": len(verdict.resolved_evidence_ids),
            "evidence_ids_declared": "; ".join(verdict.evidence_ids),
            "evidence_ids_resolved": "; ".join(verdict.resolved_evidence_ids),
            "evidence_ids_unknown": "; ".join(verdict.unknown_evidence_ids),
            "evidence_kinds": "; ".join(
                kinds.get(normalize_key(item), "")
                for item in verdict.resolved_evidence_ids),
            "rationale_chars": text_length(verdict.rationale),
            "chain_complete": "1" if verdict.evidence_complete else "0",
            "verdict": ("证据链齐备" if verdict.evidence_complete
                        else "证据链不成立"),
        })
    return rows


def render_confirmation_rows(verdicts: Sequence[CommentVerdict]) \
        -> list[dict[str, Any]]:
    """导师确认明细（CSV 行）。"""
    rows: list[dict[str, Any]] = []
    for verdict in verdicts:
        stamp = parse_iso_datetime(verdict.confirmed_at)
        rows.append({
            "comment_id": verdict.comment_id,
            "category": verdict.category,
            "advisor_status": verdict.advisor_decision,
            "advisor": verdict.advisor,
            "advisor_registered": "1" if verdict.advisor else "0",
            "confirmed_at": verdict.confirmed_at,
            "confirmed_at_valid": "1" if stamp is not None else "0",
            "has_timezone": "1" if (stamp is not None
                                    and has_timezone(stamp)) else "0",
            "note": "",
        })
    return rows


def render_markdown(parsed: Mapping[str, Any],
                    verdicts: Sequence[CommentVerdict],
                    summary: Mapping[str, Any],
                    gate: Mapping[str, Any],
                    issues: Sequence[Mapping[str, Any]],
                    upstream: Mapping[str, Any],
                    ledger_check: Mapping[str, Any],
                    fingerprint: str,
                    generated_at: str,
                    data_origin: str) -> str:
    """渲染主产物：意见分类表 + 证据链核对 + 导师确认闭环 + 问题清单。"""
    spec = spec_of(STEP_NUM)
    counts = _as_mapping(summary.get("category_counts"))
    ratios = _as_mapping(summary.get("category_ratios"))
    lines: list[str] = []
    lines.append(f"# {STEP_NUM:03d} 审稿意见分类表（{SLUG}）")
    lines.append("")
    lines.append(f"> 职责：{spec.duty}；输入：{spec.inputs}；"
                 f"输出：{spec.outputs}")
    lines.append(f"> 验收：{spec.acceptance}")
    lines.append("")
    lines.append("## 0. 口径与边界")
    lines.append("")
    lines.append(f"- 数据来源：{data_origin}；生成时间（UTC）：{generated_at}")
    lines.append(f"- 分类表指纹（SHA-256）：{fingerprint}")
    lines.append(f"- 标记：`{HUMAN_REVIEW_TAG}`")
    lines.append(f"- {HUMAN_REVIEW_STATEMENT}")
    lines.append(f"- 标记：`{OFFLINE_UPSTREAM_TAG}`")
    lines.append("- 本程序不代替作者或导师做学术判断、不代写论证、不生成回复措辞、"
                 "不替作者补充证据；分类值与确认结论均来自录入材料。")
    lines.append("")
    lines.append("### 0.1 分类口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别", "键名", "口径", "必须满足的附加条件"],
        [[CATEGORY_LABELS[key], key, CATEGORY_DESCRIPTIONS[key],
          "必须写出可执行的修改要求"
          if key == CATEGORY_MUST_FIX else
          ("必须给出 ≥1 条已登记证据编号"
           if key == CATEGORY_DISAGREE else "无附加条件")]
         for key in CATEGORY_ORDER],
    ))
    lines.append("")
    lines.append("### 0.2 输入概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["投稿编号", _as_text(parsed.get("submission_ref")) or "未记录"],
         ["审稿轮次", _as_text(parsed.get("review_id")) or "未记录"],
         ["投稿载体", _as_text(parsed.get("venue")) or "未记录"],
         ["意见条数", summary.get("comment_total", 0)],
         ["分类决定记录数", summary.get("decision_total", 0)],
         ["证据库条数", summary.get("evidence_total", 0)],
         ["导师确认记录数", summary.get("confirmation_total", 0)],
         ["已登记导师数", summary.get("advisor_total", 0)],
         ["恰好落入三类的意见数", summary.get("classified_total", 0)],
         ["问题总数（阻断 + 提示）",
          int(_as_int(summary.get("blocking_issue_total"), 0)
              + _as_int(summary.get("warning_issue_total"), 0))],
         ["门禁状态", gate.get("state", "")]],
    ))
    lines.append("")
    lines.append("## 1. 分类分布（可复算）")
    lines.append("")
    lines.append("类别占比 = 该类意见数 / 恰好落入三类的意见数；"
                 "分类熵以自然对数计，单位 nat；集中度指数 = Σ(份额²)。")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别", "条数", "占比", "附加条件达成"],
        [[CATEGORY_LABELS[key], counts.get(key, 0),
          f"{_as_float(ratios.get(key), 0.0):.4f}",
          ("证据链齐备 "
           f"{summary.get('disagree_evidence_complete_total', 0)}/"
           f"{summary.get('disagree_total', 0)}")
          if key == CATEGORY_DISAGREE else
          ("修改要求齐备 "
           f"{summary.get('must_fix_action_complete_total', 0)}/"
           f"{summary.get('must_fix_total', 0)}")
          if key == CATEGORY_MUST_FIX else "不适用"]
         for key in CATEGORY_ORDER],
    ))
    lines.append(f"- 分类覆盖率（恰好三类之一 / 意见总数）："
                 f"{_as_float(summary.get('classification_coverage_ratio'), 0.0):.4f}")
    lines.append(f"- 分类熵：{_as_float(summary.get('entropy'), 0.0):.6f} nat")
    lines.append(f"- 集中度指数："
                 f"{_as_float(summary.get('concentration_index'), 0.0):.6f}")
    lines.append(f"- 审稿人自荐类别与本步分类的配对数："
                 f"{summary.get('agreement_pair_total', 0)}；"
                 f"Cohen's Kappa：{summary.get('reviewer_category_kappa')}")
    lines.append("")
    lines.append("## 2. 逐条意见分类表")
    lines.append("")
    lines.append(io.markdown_table(
        ["意见编号", "类别", "闭环状态", "严重度", "涉及章节", "理由字数",
         "证据数", "附加条件", "导师确认", "优先级", "问题代码"],
        [[verdict.comment_id,
          category_label(verdict.category),
          COMMENT_STATUS_LABELS.get(verdict.status, "未登记"),
          severity_label(verdict.severity),
          "; ".join(verdict.sections) or "未标注",
          text_length(verdict.rationale),
          len(verdict.resolved_evidence_ids),
          ("证据链齐备" if verdict.evidence_complete
           else "证据链不成立") if verdict.evidence_required else
          ("修改要求齐备" if verdict.action_complete
           else "修改要求缺失") if verdict.action_required else "不适用",
          f"{confirmation_label(verdict.advisor_decision)}"
          + (f"（{verdict.advisor}）" if verdict.advisor else ""),
          f"{verdict.priority_rank}／{verdict.priority_score}",
          "; ".join(verdict.issue_codes) or "无"]
         for verdict in verdicts],
    ))
    lines.append("")
    lines.append("## 3. 逐条意见明细")
    lines.append("")
    for position, verdict in enumerate(verdicts, 1):
        lines.append(f"### 3.{position} {verdict.comment_id}"
                     f"（{category_label(verdict.category)}）")
        lines.append("")
        lines.append(f"- 闭环状态：{COMMENT_STATUS_LABELS.get(verdict.status, '未登记')}")
        lines.append(f"- 分类理由：{verdict.rationale or '未填写'}")
        lines.append(f"- 涉及章节：{'; '.join(verdict.sections) or '未标注'}")
        if verdict.evidence_required:
            lines.append("- 证据链：")
            lines.append(f"  - 已登记证据："
                         f"{'; '.join(verdict.resolved_evidence_ids) or '无'}")
            lines.append(f"  - 悬空证据编号："
                         f"{'; '.join(verdict.unknown_evidence_ids) or '无'}")
            lines.append(f"  - 结论："
                         f"{'证据链齐备' if verdict.evidence_complete else '证据链不成立'}")
        if verdict.action_required:
            lines.append("- 修改要求："
                         f"{'齐备' if verdict.action_complete else '缺失'}")
        lines.append(f"- 导师确认：{confirmation_label(verdict.advisor_decision)}"
                     f"（{verdict.advisor or '未记录'}，"
                     f"{verdict.confirmed_at or '未记录时间'}）")
        if verdict.issue_codes:
            lines.append("- 问题代码："
                         + "、".join(verdict.issue_codes))
        lines.append("")
    lines.append("## 4. 证据链核对表")
    lines.append("")
    lines.append("核对口径：不同意项必须给出 ≥1 条**已登记**的证据编号，"
                 "且每条编号都能在证据库中找到；缺一即判「不同意理由不足」。")
    lines.append("")
    disagree_rows = [verdict for verdict in verdicts
                      if verdict.evidence_required]
    if disagree_rows:
        lines.append(io.markdown_table(
            ["意见编号", "申报证据数", "已登记证据数", "悬空编号", "证据链"],
            [[verdict.comment_id, len(verdict.evidence_ids),
              len(verdict.resolved_evidence_ids),
              "; ".join(verdict.unknown_evidence_ids) or "无",
              "齐备" if verdict.evidence_complete else "不成立"]
             for verdict in disagree_rows],
        ))
    else:
        lines.append("本批没有归入「不同意」的条目，证据链核对表为空。")
        lines.append("")
    lines.append(f"- 不同意项证据链达成率："
                 f"{_as_float(summary.get('disagree_evidence_complete_ratio'), 0.0):.4f}"
                 f"（{summary.get('disagree_evidence_complete_total', 0)}/"
                 f"{summary.get('disagree_total', 0)}）")
    lines.append("")
    lines.append("## 5. 导师确认闭环")
    lines.append("")
    lines.append("闭环口径：每条意见的确认状态由导师确认记录唯一决定；"
                 "缺记录、多条冲突、确认人未登记或角色不符，一律如实记为未闭环，"
                 "程序不代为裁决。")
    lines.append("")
    lines.append(io.markdown_table(
        ["意见编号", "类别", "确认状态", "确认人", "确认时间", "闭环状态"],
        [[verdict.comment_id, category_label(verdict.category),
          confirmation_label(verdict.advisor_decision),
          verdict.advisor or "未记录",
          verdict.confirmed_at or "未记录",
          COMMENT_STATUS_LABELS.get(verdict.status, "未登记")]
         for verdict in verdicts],
    ))
    lines.append(f"- 导师确认率："
                 f"{_as_float(summary.get('advisor_confirmation_ratio'), 0.0):.4f}"
                 f"（{summary.get('advisor_confirmed_total', 0)}/"
                 f"{summary.get('comment_total', 0)}）")
    lines.append(f"- 闭环率：{_as_float(summary.get('closure_ratio'), 0.0):.4f}"
                 f"（Wilson 95% 区间 "
                 f"{_as_float(summary.get('closure_interval_lower'), 0.0):.4f} ~ "
                 f"{_as_float(summary.get('closure_interval_upper'), 0.0):.4f}）")
    lines.append(f"- 门禁状态：{gate.get('state', '')}")
    for reason in gate.get("blocking_reasons", []):
        lines.append(f"  - {reason}")
    lines.append("")
    lines.append("## 6. 问题清单")
    lines.append("")
    lines.append("阻断级 = 该条不满足验收口径；提示级 = 需要人工留意的提醒。"
                 "问题代码可直接用于下游核对。")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "问题代码", "意见编号", "说明"],
            [[("阻断" if item.get("severity") == SEVERITY_BLOCKING else "提示"),
              item.get("code", ""), item.get("comment_id", "") or "—",
              item.get("detail", "")]
             for item in issues],
        ))
    else:
        lines.append("本批未检出任何问题。")
        lines.append("")
    lines.append(f"- 阻断级问题数：{summary.get('blocking_issue_total', 0)}")
    lines.append(f"- 提示级问题数：{summary.get('warning_issue_total', 0)}")
    lines.append("")
    lines.append("## 7. 优先级排序")
    lines.append("")
    lines.append("分数 = 40 × 严重度权重 + 10 × 类别权重 + 5 × 已登记证据数"
                 "（上限 3）+ 2 × 涉及章节数；同分按意见编号升序。")
    lines.append("")
    verdict_index = {verdict.comment_id: verdict for verdict in verdicts}
    lines.append(io.markdown_table(
        ["序", "意见编号", "类别", "分数", "闭环状态"],
        [[position, comment_id,
          category_label(verdict_index[comment_id].category),
          verdict_index[comment_id].priority_score,
          COMMENT_STATUS_LABELS.get(
              verdict_index[comment_id].status, "未登记")]
         for position, comment_id
         in enumerate(summary.get("priority_order", []), 1)
         if comment_id in verdict_index],
    ))
    lines.append("")
    lines.append("## 8. 分类决定台账与独立复核")
    lines.append("")
    lines.append(f"- 台账长度：{_as_int(ledger_check.get('length'), 0)}")
    lines.append(f"- 台账链头（SHA-256）："
                 f"{_as_text(ledger_check.get('head')) or '无'}")
    lines.append(f"- 台账自检一致：{ledger_check.get('ok')}")
    if ledger_check.get("mismatches"):
        lines.append("- 台账不一致项："
                     + "；".join(ledger_check.get("mismatches", [])))
    lines.append("")
    lines.append("## 9. 上游交叉核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["上游", "可用", "路径", "字节数", "SHA-256（前 16 位）", "说明"],
        [[_as_text(_as_mapping(upstream.get(key)).get("label")) or key,
          "是" if _as_bool(_as_mapping(upstream.get(key)).get("available"))
          else "否",
          _as_text(_as_mapping(upstream.get(key)).get("path")) or "不可用",
          _as_int(_as_mapping(upstream.get(key)).get("size_bytes"), 0),
          _as_text(_as_mapping(upstream.get(key)).get("sha256"))[:16] or "无",
          _as_text(_as_mapping(upstream.get(key)).get("detail"))
          or _as_text(_as_mapping(upstream.get(key)).get("reason"))
          or "无"]
         for key in sorted(upstream) if key.startswith("upstream_")],
    ))
    cross = _as_mapping(upstream.get("cross_check"))
    lines.append(f"- 上游对照可执行：{cross.get('verifiable')}")
    lines.append(f"- 对照说明：{cross.get('detail', '')}")
    lines.append("")
    lines.append("## 10. 复现与边界声明")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python -m research_agent run {STEP_NUM} --selftest")
    lines.append(f"python {spec.import_path} --self-test")
    lines.append("```")
    lines.append("")
    lines.append("1. 本程序不代替作者或导师做学术判断；分类值来自录入的分类决定记录。")
    lines.append("2. 分类是否正确、理由是否成立，由作者与导师本人判断。")
    lines.append("3. 缺导师确认记录一律记为待确认，程序不自动通过、不代为签字。")
    lines.append("4. 证据链只核验「编号是否已登记且确实存在」，不核验证据内容是否成立。")
    lines.append("5. 上游 087 / 091 缺失时如实记为不可用，不以任何方式推断其内容。")
    lines.append("6. 自检模式使用标注 SYNTHETIC 的材料，其产物不是科研结论。")
    lines.append("")
    return "\n".join(lines)


def render_json_payload(parsed: Mapping[str, Any],
                        verdicts: Sequence[CommentVerdict],
                        summary: Mapping[str, Any],
                        gate: Mapping[str, Any],
                        issues: Sequence[Mapping[str, Any]],
                        upstream: Mapping[str, Any],
                        ledger: Sequence[Mapping[str, Any]],
                        ledger_check: Mapping[str, Any],
                        fingerprint: str,
                        generated_at: str,
                        data_origin: str) -> dict[str, Any]:
    """结构化分类表（JSON 载荷）。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_inputs": spec.inputs,
        "spec_outputs": spec.outputs,
        "spec_acceptance": spec.acceptance,
        "spec_rk": spec.rk,
        "submission_ref": _as_text(parsed.get("submission_ref")),
        "review_id": _as_text(parsed.get("review_id")),
        "venue": _as_text(parsed.get("venue")),
        "category_order": list(CATEGORY_ORDER),
        "category_labels": dict(CATEGORY_LABELS),
        "comment_status_labels": dict(COMMENT_STATUS_LABELS),
        "classification_table": [item.to_dict() for item in verdicts],
        "summary": dict(summary),
        "gate": dict(gate),
        "issues": [dict(item) for item in issues],
        "ledger": [dict(item) for item in ledger],
        "ledger_check": dict(ledger_check),
        "upstream": dict(upstream),
        "fingerprint": fingerprint,
        "generated_at": generated_at,
        "data_origin": data_origin,
        "synthetic": bool(parsed.get("synthetic")),
        "notice": _as_text(parsed.get("notice")),
        "human_review_tag": HUMAN_REVIEW_TAG,
        "upstream_tag": OFFLINE_UPSTREAM_TAG,
        "disclaimers": [
            HUMAN_REVIEW_STATEMENT,
            "分类值与确认结论均来自录入材料，程序不代替作者或导师判断。",
            "证据链只核验编号是否已登记且确实存在，不核验证据内容是否成立。",
            "缺导师确认记录一律记为待确认，程序不自动通过、不代为签字。",
            "上游 087 / 091 不可用时如实标注，不以任何方式推断其内容。",
            "自检产物携带 SYNTHETIC 声明，不是科研证据。",
        ],
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    """内嵌自测记录（写入产物目录，便于人工复看）。"""
    passed = sum(1 for case in cases if case.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(summary: Mapping[str, Any],
                                gate: Mapping[str, Any],
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "requires_human": True,
        "human_review_tag": HUMAN_REVIEW_TAG,
        "upstream_tag": OFFLINE_UPSTREAM_TAG,
        "category_counts": dict(_as_mapping(summary.get("category_counts"))),
        "gate_state": _as_text(gate.get("state")),
        "blocking_issue_total": _as_int(summary.get("blocking_issue_total"), 0),
        "note": ("本步只做三分类完备性判定、证据链完备性校验与导师确认状态登记："
                 "没有代替作者判断、没有代替导师确认、没有伪造上游；"
                 "分布与逐条结论均可由产物复算得到。"),
    }


# ---------------------------------------------------------------------------
# 13. 纯函数主流程：解析 -> 判定 -> 汇总 -> 门禁 -> 台账 -> 复核
# ---------------------------------------------------------------------------


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in THRESHOLD_KEYS:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_rationale_chars", "min_action_chars"):
        value = _as_int(config.get(key), -1)
        if value < 1:
            raise ReviewSchemaError(f"{key} 必须是 >= 1 的整数")
        config[key] = value
    threshold = _as_float(config.get("near_duplicate_threshold"), -1.0)
    if not 0.0 < threshold <= 1.0:
        raise ReviewSchemaError("near_duplicate_threshold 必须落在 (0, 1] 区间")
    config["near_duplicate_threshold"] = threshold
    config["mentor_role_marker"] = str(config.get("mentor_role_marker") or "")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    for key in THRESHOLD_KEYS:
        override = ctx.config_value(CONFIG_KEYS[key], None)
        if override is None:
            continue
        if key in ("min_rationale_chars", "min_action_chars"):
            parsed = _as_int(override, -1)
            if parsed < 1:
                raise ReviewSchemaError(f"{key} 必须是 >= 1 的整数")
            config[key] = parsed
        else:
            parsed_float = _as_float(override, -1.0)
            if not 0.0 < parsed_float <= 1.0:
                raise ReviewSchemaError(
                    "near_duplicate_threshold 必须落在 (0, 1] 区间")
            config[key] = parsed_float
    return config


def build_bundle(parsed: Mapping[str, Any],
                 *,
                 config: Mapping[str, Any] | None = None,
                 upstream: Mapping[str, Any] | None = None,
                 generated_at: str = "",
                 data_origin: str = DATA_ORIGIN_REAL) -> dict[str, Any]:
    """把解析结果装配成分类表（全部判定都在此完成）。

    同一输入 + 同一配置必然得到完全一致的结果（无文件 IO、无随机、无网络）。
    """
    cfg = dict(config) if config is not None else build_config({})
    comments: list[ReviewComment] = list(parsed["comments"])
    evidence: list[EvidenceItem] = list(parsed["evidence"])
    decisions: list[ClassificationDecision] = list(parsed["decisions"])
    confirmations: list[AdvisorConfirmation] = list(parsed["confirmations"])
    advisors: list[Advisor] = list(parsed["advisors"])

    verdicts = build_verdicts(
        comments, decisions, confirmations, evidence, advisors,
        min_rationale_chars=int(cfg.get("min_rationale_chars",
                                        MIN_RATIONALE_CHARS)),
        min_action_chars=int(cfg.get("min_action_chars", MIN_ACTION_CHARS)),
        near_duplicate_threshold=float(cfg.get("near_duplicate_threshold",
                                                NEAR_DUPLICATE_THRESHOLD)),
        mentor_role_marker=str(cfg.get("mentor_role_marker",
                                        MENTOR_ROLE_MARKER)))
    issues = collect_issues(verdicts, evidence)
    priority_order = rank_verdicts(verdicts)
    summary = compute_summary(comments, evidence, decisions, confirmations,
                              advisors, verdicts, issues, priority_order)
    gate = compute_gate(verdicts)
    ledger = build_ledger(decisions, comments)
    ledger_check = verify_ledger(ledger)
    upstream_info = dict(upstream or {})
    upstream_info["cross_check"] = cross_check_upstream(
        upstream_info, len(comments))

    fingerprint = sha256_obj({
        "verdicts": [item.to_dict() for item in verdicts],
        "summary": summary,
        "gate": gate,
        "issues": issues,
        "ledger_head": ledger_check.get("head", ""),
    })
    return {
        "config": cfg,
        "parsed": parsed,
        "comments": comments,
        "evidence": evidence,
        "decisions": decisions,
        "confirmations": confirmations,
        "advisors": advisors,
        "verdicts": verdicts,
        "issues": issues,
        "summary": summary,
        "gate": gate,
        "ledger": ledger,
        "ledger_check": ledger_check,
        "upstream": upstream_info,
        "fingerprint": fingerprint,
        "generated_at": generated_at or io.utc_now_iso(),
        "data_origin": data_origin,
    }


def recompute_bundle(parsed: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: Mapping[str, Any]) -> dict[str, Any]:
    """独立第二遍：同输入同配置重跑，逐项比对判定表、分布、门禁与链头。"""
    fresh = build_bundle(parsed, config=config)
    mismatches: list[str] = []
    if [item.to_dict() for item in fresh["verdicts"]] \
            != [item.to_dict() for item in reference["verdicts"]]:
        mismatches.append("逐条判定表与重算不一致")
    if fresh["summary"] != reference["summary"]:
        mismatches.append("分布总账与重算不一致")
    if fresh["gate"] != reference["gate"]:
        mismatches.append("门禁结论与重算不一致")
    if [dict(item) for item in fresh["issues"]] \
            != [dict(item) for item in reference["issues"]]:
        mismatches.append("问题清单与重算不一致")
    if fresh["ledger_check"].get("head") != \
            reference["ledger_check"].get("head"):
        mismatches.append("台账链头与重算不一致")
    if fresh["fingerprint"] != reference["fingerprint"]:
        mismatches.append("分类表指纹与重算不一致")
    return {
        "ok": not mismatches,
        "checked_comments": len(fresh["verdicts"]),
        "checked_ledger_entries": len(fresh["ledger"]),
        "mismatches": mismatches,
        "recomputed_head": fresh["ledger_check"].get("head", ""),
    }


# ---------------------------------------------------------------------------
# 14. 输入装载与上游读取（数据血缘入口）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """读取 092_input.json（real: inputs/；selftest: selftest_inputs/）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return {str(key): value for key, value in payload.items()}, config


# ---------------------------------------------------------------------------
# 15. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any,
          *, tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) and not isinstance(expected, bool):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = bool(actual == expected)
    return {
        "name": name,
        "passed": passed,
        "actual": _safe_value(actual),
        "expected": _safe_value(expected),
    }


def _safe_value(value: Any) -> Any:
    """把值折成可 JSON 序列化的形式；容器递归处理，标量用 repr 兜底。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(str(item) for item in value)
    return repr(value)


def _expect_raises(name: str, exc_type: type[BaseException],
                   call: Callable[[], Any]) -> dict[str, Any]:
    """断言调用抛出指定异常；类型不符时如实记录实际类型。"""
    actual = "no_error"
    try:
        call()
    except exc_type as exc:
        actual = type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - 自测需要记录实际抛出的类型
        actual = f"unexpected:{type(exc).__name__}"
    return {
        "name": name,
        "passed": actual == exc_type.__name__,
        "actual": actual,
        "expected": exc_type.__name__,
    }


def _deep_copy(value: Any) -> Any:
    """自测内部的深拷贝：只处理 JSON 结构，保证分支用例互不污染。"""
    if isinstance(value, dict):
        return {key: _deep_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_copy(item) for item in value]
    return value


def _synthetic_pack() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "submission_ref": "SYN-SUB-0042",
        "review_id": "SYN-ROUND-1",
        "venue": "SYN-VENUE",
        "advisors": [
            {"name": "synthetic-advisor", "role": "导师"},
            {"name": "synthetic-reader", "role": "同侪读者"},
        ],
        "comments": [
            {"comment_id": "C-01",
             "reviewer_id": "R-1",
             "text": "合成意见一：必须补充缺失的对照条件，并写明补做口径。",
             "reviewer_category": "必须改",
             "severity": "严重",
             "sections": ["3.1", "3.2"]},
            {"comment_id": "C-02",
             "reviewer_id": "R-1",
             "text": "合成意见二：图三读数似乎有误，请核对计算过程。",
             "severity": "高",
             "sections": ["4.1"]},
            {"comment_id": "C-03",
             "reviewer_id": "R-2",
             "text": "合成意见三：建议讨论在受限条件下的边界说明。",
             "reviewer_category": "可讨论",
             "severity": "中",
             "sections": ["5.1"]},
            {"comment_id": "C-04",
             "reviewer_id": "R-2",
             "text": "合成意见四：不认同把结论外推到未覆盖的条件组合。",
             "reviewer_category": "不同意",
             "severity": "高",
             "sections": ["5.2"]},
            {"comment_id": "C-05",
             "reviewer_id": "R-3",
             "text": "合成意见五：是否采用更严格的校正口径可以再讨论。",
             "severity": "低",
             "sections": ["4.2"]},
            {"comment_id": "C-06",
             "reviewer_id": "R-3",
             "text": "合成意见六：附录中登记的编号需要与正文对齐。",
             "severity": "中",
             "sections": ["6.1"]},
        ],
        "evidence": [
            {"evidence_id": "EV-01", "kind": "稿件数据",
             "locator": "3.2 表 2", "note": "合成证据：对照条件的读数登记。"},
            {"evidence_id": "EV-02", "kind": "计算脚本",
             "locator": "附录 B", "note": "合成证据：图三读数的计算脚本。"},
            {"evidence_id": "EV-03", "kind": "外部文献",
             "locator": "参考文献清单", "note": "合成证据：边界条件的既有说法。"},
            {"evidence_id": "EV-04", "kind": "稿件数据",
             "locator": "6.1 附录清单", "note": "合成证据：附录编号登记。"},
        ],
        "classifications": [
            {"decision_id": "D-001", "comment_id": "C-01",
             "category": "must_fix",
             "rationale": "合成理由一：缺少对照条件会改变结论的适用范围。",
             "action_plan": "合成修改要求：补做对照条件并写明补做口径与统计处理。",
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:00:00+00:00"},
            {"decision_id": "D-002", "comment_id": "C-02",
             "category": "must_fix",
             "rationale": "合成理由二：读数与脚本不一致，必须先核对。",
             "action_plan": "合成修改要求：按脚本重算图三读数并逐点核对。",
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:10:00+00:00"},
            {"decision_id": "D-003", "comment_id": "C-03",
             "category": "discuss",
             "rationale": "合成理由三：边界说明可在讨论部分展开。",
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:20:00+00:00"},
            {"decision_id": "D-004", "comment_id": "C-04",
             "category": "disagree",
             "rationale": "合成理由四：外推超出已覆盖的条件组合。",
             "evidence_ids": ["EV-03", "EV-01"],
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:30:00+00:00"},
            {"decision_id": "D-005", "comment_id": "C-05",
             "category": "discuss",
             "rationale": "合成理由五：校正口径的选择可以补充说明。",
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:40:00+00:00"},
            {"decision_id": "D-006", "comment_id": "C-06",
             "category": "must_fix",
             "rationale": "合成理由六：正文与附录编号不一致需先对齐。",
             "action_plan": "合成修改要求：逐条核对附录编号与正文引用并修正。",
             "decided_by": "synthetic-author", "decided_at": "2026-01-05T09:50:00+00:00"},
        ],
        "advisor_confirmations": [
            {"confirmation_id": "CF-001", "comment_id": "C-01",
             "decision": "confirmed", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:00:00+00:00",
             "note": "合成确认：同意按必须改处理。"},
            {"confirmation_id": "CF-002", "comment_id": "C-02",
             "decision": "confirmed", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:05:00+00:00",
             "note": "合成确认：同意按必须改处理。"},
            {"confirmation_id": "CF-003", "comment_id": "C-03",
             "decision": "confirmed", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:10:00+00:00",
             "note": "合成确认：同意按可讨论处理。"},
            {"confirmation_id": "CF-004", "comment_id": "C-04",
             "decision": "confirmed", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:15:00+00:00",
             "note": "合成确认：同意按不同意处理并备齐证据链。"},
            {"confirmation_id": "CF-005", "comment_id": "C-05",
             "decision": "confirmed", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:20:00+00:00",
             "note": "合成确认：同意按可讨论处理。"},
            {"confirmation_id": "CF-006", "comment_id": "C-06",
             "decision": "pending", "advisor": "synthetic-advisor",
             "confirmed_at": "2026-01-06T10:25:00+00:00",
             "note": "合成确认：等待作者补交修改稿后再定。"},
        ],
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数值内核（已知参考值）、枚举归一化、
    数据模型往返、三分类完备性（未分类/多分类/重复登记）、证据链完备性
    （缺证据/悬空证据/证据齐备）、必须改项修改要求、导师确认闭环（缺失/冲突/
    未登记/角色不符/待确认）、分布统计与 Kappa、优先级排序、上游记录、
    产物渲染与问题清单。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本内核（已知参考值） ----
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("jaro_winkler_martha",
                       _round(jaro_winkler("MARTHA", "MARHTA"), 4), 0.9611))
    cases.append(_case("jaro_winkler_identical",
                       _round(jaro_winkler("abc", "abc")), 1.0))
    cases.append(_case("jaro_similarity_disjoint",
                       _round(jaro_similarity("abc", "xyz")), 0.0))
    cases.append(_case("token_jaccard_identical",
                       _round(token_jaccard("合成要点", "合成要点")), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       _round(token_jaccard("alpha", "omega")), 0.0))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_key_strips_punct",
                       normalize_key("C-01"), "c01"))
    cases.append(_case("tokenize_mixed",
                       tokenize("Synth 作者 A"),
                       ["synth", "作", "者", "a"]))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("sha256_hex_pattern",
                       bool(SHA256_HEX_RE.match(sha256_text("abc"))), True))

    # ---- B. 数值内核（已知参考值） ----
    cases.append(_case("normal_cdf_known",
                       _round(normal_cdf(1.96), 7), 0.9750021))
    cases.append(_case("normal_cdf_zero", _round(normal_cdf(0.0), 7), 0.5))
    cases.append(_case("wilson_interval_known_lower",
                       _round(wilson_interval(8, 10)[0], 4), 0.4902))
    cases.append(_case("wilson_interval_known_upper",
                       _round(wilson_interval(8, 10)[1], 4), 0.9433))
    cases.append(_case("wilson_interval_zero_total",
                       wilson_interval(0, 0), (0.0, 0.0, 0.0)))
    cases.append(_case("entropy_uniform_three",
                       _round(shannon_entropy([1, 1, 1]), 6), 1.098612))
    cases.append(_case("entropy_single_class", shannon_entropy([5, 0, 0]), 0.0))
    cases.append(_case("entropy_zero_total", shannon_entropy([]), 0.0))
    cases.append(_case("hhi_uniform_three",
                       _round(herfindahl_index([1, 1, 1]), 6), 0.333333))
    cases.append(_case("hhi_single_class", herfindahl_index([4, 0, 0]), 1.0))
    cases.append(_case("kappa_perfect_agreement",
                       _round(cohens_kappa([("a", "a"), ("b", "b")]), 6), 1.0))
    cases.append(_case("kappa_single_pair_undefined",
                       cohens_kappa([("a", "a")]), None))
    cases.append(_case("kappa_known_value",
                       _round(cohens_kappa([
                           ("a", "a"), ("a", "a"), ("a", "b"), ("b", "a"),
                           ("b", "b"), ("b", "b")]), 6), 0.333333))
    cases.append(_case("safe_ratio_zero_denominator", _safe_ratio(3, 0), 0.0))
    cases.append(_case("safe_ratio_known", _safe_ratio(3, 4), 0.75))

    # ---- C. 枚举归一化 ----
    cases.append(_case("parse_category_must_fix",
                       parse_category("必须改"), CATEGORY_MUST_FIX))
    cases.append(_case("parse_category_english",
                       parse_category("must_fix"), CATEGORY_MUST_FIX))
    cases.append(_case("parse_category_discuss",
                       parse_category("可讨论"), CATEGORY_DISCUSS))
    cases.append(_case("parse_category_disagree",
                       parse_category("不同意"), CATEGORY_DISAGREE))
    cases.append(_case("parse_category_unknown",
                       parse_category("随便归个类"), None))
    cases.append(_case("parse_category_numeric_rejected",
                       parse_category(3), None))
    cases.append(_case("parse_category_empty", parse_category(""), None))
    cases.append(_case("parse_severity_chinese",
                       parse_severity("严重")[0], SEV_CRITICAL))
    cases.append(_case("parse_severity_english",
                       parse_severity("high")[0], SEV_HIGH))
    cases.append(_case("parse_severity_unknown",
                       parse_severity("特别高")[0], SEV_UNSPECIFIED))
    cases.append(_case("parse_severity_unknown_flag",
                       parse_severity("特别高")[1], False))
    cases.append(_case("severity_weight_critical",
                       severity_weight(SEV_CRITICAL), 4))
    cases.append(_case("severity_weight_unspecified",
                       severity_weight(SEV_UNSPECIFIED), 0))
    cases.append(_case("parse_confirmation_chinese",
                       parse_confirmation("待确认"), CONF_PENDING))
    cases.append(_case("parse_confirmation_english",
                       parse_confirmation("confirmed"), CONF_CONFIRMED))
    cases.append(_case("parse_confirmation_unknown",
                       parse_confirmation("也许吧"), None))
    cases.append(_case("category_label_unknown", category_label("zzz"), "未分类"))
    cases.append(_case("confirmation_label_unknown",
                       confirmation_label("zzz"), "未登记"))

    # ---- D. 数据模型往返 ----
    pack = _synthetic_pack()
    parsed = parse_input(pack)
    cases.append(_case("parse_comment_count", len(parsed["comments"]), 6))
    cases.append(_case("parse_decision_count", len(parsed["decisions"]), 6))
    cases.append(_case("parse_evidence_count", len(parsed["evidence"]), 4))
    cases.append(_case("parse_confirmation_count",
                       len(parsed["confirmations"]), 6))
    cases.append(_case("parse_advisor_count", len(parsed["advisors"]), 2))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("comment_roundtrip", ReviewComment.from_dict(
        parsed["comments"][0].to_dict()).to_dict(),
        parsed["comments"][0].to_dict()))
    cases.append(_case("evidence_roundtrip", EvidenceItem.from_dict(
        parsed["evidence"][0].to_dict()).to_dict(),
        parsed["evidence"][0].to_dict()))
    cases.append(_case("decision_roundtrip", ClassificationDecision.from_dict(
        parsed["decisions"][0].to_dict()).to_dict(),
        parsed["decisions"][0].to_dict()))
    cases.append(_case("confirmation_roundtrip", AdvisorConfirmation.from_dict(
        parsed["confirmations"][0].to_dict()).to_dict(),
        parsed["confirmations"][0].to_dict()))
    cases.append(_case("advisor_roundtrip", Advisor.from_dict(
        parsed["advisors"][0].to_dict()).to_dict(),
        parsed["advisors"][0].to_dict()))

    # ---- E. 正常分支：三分类齐全 + 导师确认闭环 ----
    bundle = build_bundle(parsed, generated_at="2026-01-07T00:00:00+00:00",
                          data_origin=DATA_ORIGIN_SELFTEST)
    verdicts = bundle["verdicts"]
    summary = bundle["summary"]
    cases.append(_case("bundle_verdict_count", len(verdicts), 6))
    cases.append(_case("bundle_classified_total",
                       summary["classified_total"], 6))
    cases.append(_case("bundle_category_counts",
                       summary["category_counts"],
                       {CATEGORY_MUST_FIX: 3, CATEGORY_DISCUSS: 2,
                        CATEGORY_DISAGREE: 1}))
    cases.append(_case("bundle_coverage_ratio_one",
                       summary["classification_coverage_ratio"], 1.0))
    cases.append(_case("bundle_all_three_present",
                       all(summary["category_counts"][key] > 0
                           for key in CATEGORY_ORDER), True))
    cases.append(_case("bundle_disagree_evidence_complete",
                       summary["disagree_evidence_complete_total"], 1))
    cases.append(_case("bundle_must_fix_action_complete",
                       summary["must_fix_action_complete_total"], 3))
    cases.append(_case("bundle_confirmed_total",
                       summary["advisor_confirmed_total"], 5))
    cases.append(_case("bundle_pending_one",
                       summary["comment_total"]
                       - summary["advisor_confirmed_total"], 1))
    cases.append(_case("bundle_gate_pending",
                       bundle["gate"]["state"], "pending_advisor_confirmation"))
    cases.append(_case("bundle_ledger_ok",
                       bundle["ledger_check"]["ok"], True))
    cases.append(_case("bundle_ledger_length",
                       bundle["ledger_check"]["length"], 6))
    cases.append(_case("bundle_fingerprint_length",
                       len(bundle["fingerprint"]), 64))
    cases.append(_case("bundle_priority_head",
                       summary["priority_order"][0], "C-01"))
    cases.append(_case("bundle_entropy_positive",
                       summary["entropy"] > 0, True))
    cases.append(_case("bundle_kappa_known",
                       summary["reviewer_category_kappa"], 1.0))
    cases.append(_case("bundle_recompute_ok",
                       recompute_bundle(parsed, bundle["config"],
                                        bundle)["ok"], True))
    cases.append(_case("bundle_closure_interval_ordered",
                       summary["closure_interval_lower"]
                       <= summary["closure_interval_upper"], True))

    # ---- F. 意见未分类 ----
    unclassified_pack = _deep_copy(pack)
    unclassified_pack["classifications"] = [
        row for row in unclassified_pack["classifications"]
        if row["comment_id"] != "C-05"]
    unclassified = build_bundle(parse_input(unclassified_pack))
    unclassified_verdicts = {item.comment_id: item
                             for item in unclassified["verdicts"]}
    cases.append(_case("unclassified_status",
                       unclassified_verdicts["C-05"].status,
                       STATUS_UNCLASSIFIED))
    cases.append(_case("unclassified_issue_code",
                       CODE_COMMENT_UNCLASSIFIED
                       in unclassified_verdicts["C-05"].issue_codes, True))
    cases.append(_case("unclassified_classified_total",
                       unclassified["summary"]["classified_total"], 5))
    cases.append(_case("unclassified_gate_blocked",
                       unclassified["gate"]["state"],
                       "blocked_incomplete_classification"))
    cases.append(_case("unclassified_blocking_issue_present",
                       unclassified["summary"]["blocking_issue_total"] > 0,
                       True))

    # ---- G. 多分类 ----
    multi_pack = _deep_copy(pack)
    conflict_row = _deep_copy(multi_pack["classifications"][4])
    conflict_row["decision_id"] = "D-099"
    conflict_row["category"] = "must_fix"
    multi_pack["classifications"].append(conflict_row)
    multi = build_bundle(parse_input(multi_pack))
    multi_verdicts = {item.comment_id: item for item in multi["verdicts"]}
    cases.append(_case("multi_classified_status",
                       multi_verdicts["C-05"].status, STATUS_MULTI_CLASSIFIED))
    cases.append(_case("multi_classified_code",
                       CODE_MULTI_CLASSIFICATION
                       in multi_verdicts["C-05"].issue_codes, True))
    cases.append(_case("multi_classified_not_counted",
                       multi["summary"]["category_counts"][CATEGORY_MUST_FIX],
                       3))
    cases.append(_case("multi_classified_gate_blocked",
                       multi["gate"]["state"],
                       "blocked_incomplete_classification"))

    # ---- H. 重复登记同一分类 ----
    duplicate_pack = _deep_copy(pack)
    duplicate_row = _deep_copy(duplicate_pack["classifications"][2])
    duplicate_row["decision_id"] = "D-098"
    duplicate_pack["classifications"].append(duplicate_row)
    duplicate = build_bundle(parse_input(duplicate_pack))
    duplicate_verdicts = {item.comment_id: item
                          for item in duplicate["verdicts"]}
    cases.append(_case("duplicate_decision_code",
                       CODE_DUPLICATE_DECISION
                       in duplicate_verdicts["C-03"].issue_codes, True))
    cases.append(_case("duplicate_decision_status",
                       duplicate_verdicts["C-03"].status,
                       STATUS_MULTI_CLASSIFIED))

    # ---- I. 不同意项缺证据（理由不足） ----
    no_evidence_pack = _deep_copy(pack)
    for row in no_evidence_pack["classifications"]:
        if row["comment_id"] == "C-04":
            row["evidence_ids"] = []
    no_evidence = build_bundle(parse_input(no_evidence_pack))
    no_evidence_verdicts = {item.comment_id: item
                            for item in no_evidence["verdicts"]}
    cases.append(_case("disagree_without_evidence_code",
                       CODE_DISAGREE_EVIDENCE_MISSING
                       in no_evidence_verdicts["C-04"].issue_codes, True))
    cases.append(_case("disagree_without_evidence_incomplete",
                       no_evidence_verdicts["C-04"].evidence_complete, False))
    cases.append(_case("disagree_without_evidence_ratio",
                       no_evidence["summary"]["disagree_evidence_complete_total"],
                       0))
    cases.append(_case("disagree_without_evidence_blocks",
                       no_evidence["summary"]["blocking_issue_total"] > 0,
                       True))

    # ---- J. 不同意项引用悬空证据 ----
    dangling_pack = _deep_copy(pack)
    for row in dangling_pack["classifications"]:
        if row["comment_id"] == "C-04":
            row["evidence_ids"] = ["EV-404"]
    dangling = build_bundle(parse_input(dangling_pack))
    dangling_verdicts = {item.comment_id: item
                         for item in dangling["verdicts"]}
    cases.append(_case("dangling_evidence_code",
                       CODE_EVIDENCE_ID_UNKNOWN
                       in dangling_verdicts["C-04"].issue_codes, True))
    cases.append(_case("dangling_evidence_unknown_list",
                       dangling_verdicts["C-04"].unknown_evidence_ids,
                       ["EV-404"]))
    cases.append(_case("dangling_evidence_resolved_empty",
                       dangling_verdicts["C-04"].resolved_evidence_ids, []))

    # ---- K. 必须改项缺可执行修改要求 ----
    no_action_pack = _deep_copy(pack)
    for row in no_action_pack["classifications"]:
        if row["comment_id"] == "C-02":
            row["action_plan"] = ""
    no_action = build_bundle(parse_input(no_action_pack))
    no_action_verdicts = {item.comment_id: item
                          for item in no_action["verdicts"]}
    cases.append(_case("must_fix_without_action_code",
                       CODE_MUST_FIX_ACTION_MISSING
                       in no_action_verdicts["C-02"].issue_codes, True))
    cases.append(_case("must_fix_without_action_incomplete",
                       no_action_verdicts["C-02"].action_complete, False))
    cases.append(_case("must_fix_without_action_ratio",
                       no_action["summary"]["must_fix_action_complete_total"], 2))

    # ---- L. 导师确认闭环 ----
    no_confirm_pack = _deep_copy(pack)
    no_confirm_pack["advisor_confirmations"] = [
        row for row in no_confirm_pack["advisor_confirmations"]
        if row["comment_id"] != "C-03"]
    no_confirm = build_bundle(parse_input(no_confirm_pack))
    no_confirm_verdicts = {item.comment_id: item
                           for item in no_confirm["verdicts"]}
    cases.append(_case("advisor_missing_code",
                       CODE_ADVISOR_CONFIRMATION_MISSING
                       in no_confirm_verdicts["C-03"].issue_codes, True))
    cases.append(_case("advisor_missing_state",
                       no_confirm_verdicts["C-03"].advisor_decision,
                       CONF_PENDING))
    cases.append(_case("advisor_missing_not_closed",
                       no_confirm_verdicts["C-03"].is_closed(), False))

    conflict_confirm_pack = _deep_copy(pack)
    conflict_confirm_row = _deep_copy(
        [row for row in conflict_confirm_pack["advisor_confirmations"]
         if row["comment_id"] == "C-01"][0])
    conflict_confirm_row["confirmation_id"] = "CF-901"
    conflict_confirm_row["decision"] = "rejected"
    conflict_confirm_pack["advisor_confirmations"].append(conflict_confirm_row)
    conflict_confirm = build_bundle(parse_input(conflict_confirm_pack))
    conflict_confirm_verdicts = {item.comment_id: item
                                 for item in conflict_confirm["verdicts"]}
    cases.append(_case("advisor_conflict_code",
                       CODE_ADVISOR_CONFIRMATION_CONFLICT
                       in conflict_confirm_verdicts["C-01"].issue_codes, True))
    cases.append(_case("advisor_conflict_state",
                       conflict_confirm_verdicts["C-01"].advisor_decision,
                       CONF_PENDING))

    unregistered_pack = _deep_copy(pack)
    unregistered_pack["advisor_confirmations"][0]["advisor"] = "未登记的人"
    unregistered = build_bundle(parse_input(unregistered_pack))
    unregistered_verdicts = {item.comment_id: item
                             for item in unregistered["verdicts"]}
    cases.append(_case("advisor_unregistered_code",
                       CODE_ADVISOR_NOT_REGISTERED
                       in unregistered_verdicts["C-01"].issue_codes, True))

    wrong_role_pack = _deep_copy(pack)
    wrong_role_pack["advisor_confirmations"][0]["advisor"] = "synthetic-reader"
    wrong_role = build_bundle(parse_input(wrong_role_pack))
    wrong_role_verdicts = {item.comment_id: item
                           for item in wrong_role["verdicts"]}
    cases.append(_case("advisor_role_invalid_code",
                       CODE_ADVISOR_ROLE_INVALID
                       in wrong_role_verdicts["C-01"].issue_codes, True))

    pending_pack = _deep_copy(pack)
    pending_pack["advisor_confirmations"][0]["decision"] = "pending"
    pending = build_bundle(parse_input(pending_pack))
    pending_verdicts = {item.comment_id: item
                        for item in pending["verdicts"]}
    cases.append(_case("advisor_pending_code",
                       CODE_ADVISOR_PENDING
                       in pending_verdicts["C-01"].issue_codes, True))
    cases.append(_case("advisor_pending_not_confirmed",
                       pending["summary"]["advisor_confirmed_total"], 4))

    rejected_pack = _deep_copy(pack)
    rejected_pack["advisor_confirmations"][0]["decision"] = "rejected"
    rejected = build_bundle(parse_input(rejected_pack))
    rejected_verdicts = {item.comment_id: item
                         for item in rejected["verdicts"]}
    cases.append(_case("advisor_rejected_status",
                       rejected_verdicts["C-01"].status,
                       STATUS_REJECTED_BY_ADVISOR))
    cases.append(_case("advisor_rejected_gate",
                       rejected["gate"]["state"],
                       "blocked_advisor_rejected"))

    # ---- M. 审稿人自荐类别分歧与近重复 ----
    diverge_pack = _deep_copy(pack)
    diverge_pack["comments"][2]["reviewer_category"] = "必须改"
    diverge = build_bundle(parse_input(diverge_pack))
    diverge_verdicts = {item.comment_id: item
                        for item in diverge["verdicts"]}
    cases.append(_case("reviewer_diverges_code",
                       CODE_REVIEWER_CATEGORY_DIVERGES
                       in diverge_verdicts["C-03"].issue_codes, True))
    cases.append(_case("reviewer_diverges_is_warning",
                       CODE_REVIEWER_CATEGORY_DIVERGES
                       in _WARNING_CODES, True))

    duplicate_text_pack = _deep_copy(pack)
    duplicate_text_pack["comments"][5]["text"] = \
        duplicate_text_pack["comments"][4]["text"]
    duplicate_text = build_bundle(parse_input(duplicate_text_pack))
    duplicate_text_verdicts = {item.comment_id: item
                               for item in duplicate_text["verdicts"]}
    cases.append(_case("near_duplicate_detected",
                       CODE_NEAR_DUPLICATE
                       in duplicate_text_verdicts["C-05"].issue_codes, True))

    # ---- N. 输入不合规分支 ----
    duplicate_id = _deep_copy(pack)
    duplicate_id["comments"][1]["comment_id"] = "C-01"
    cases.append(_expect_raises(
        "duplicate_comment_id_raises", ReviewSchemaError,
        lambda: parse_input(duplicate_id)))
    missing_id = _deep_copy(pack)
    missing_id["comments"][0].pop("comment_id")
    cases.append(_expect_raises(
        "missing_comment_id_raises", CommentIdentityError,
        lambda: parse_input(missing_id)))
    missing_text = _deep_copy(pack)
    missing_text["comments"][0]["text"] = ""
    cases.append(_expect_raises(
        "missing_comment_text_raises", ReviewSchemaError,
        lambda: parse_input(missing_text)))
    empty_comments = _deep_copy(pack)
    empty_comments["comments"] = []
    cases.append(_expect_raises(
        "empty_comments_raises", ReviewSchemaError,
        lambda: parse_input(empty_comments)))
    dangling_decision = _deep_copy(pack)
    dangling_decision["classifications"][0]["comment_id"] = "C-404"
    cases.append(_expect_raises(
        "dangling_decision_target_raises", CommentIdentityError,
        lambda: parse_input(dangling_decision)))
    dangling_confirm = _deep_copy(pack)
    dangling_confirm["advisor_confirmations"][0]["comment_id"] = "C-404"
    cases.append(_expect_raises(
        "dangling_confirmation_target_raises", CommentIdentityError,
        lambda: parse_input(dangling_confirm)))
    duplicate_evidence = _deep_copy(pack)
    duplicate_evidence["evidence"][1]["evidence_id"] = "EV-01"
    cases.append(_expect_raises(
        "duplicate_evidence_id_raises", ReviewSchemaError,
        lambda: parse_input(duplicate_evidence)))
    bad_root = _deep_copy(pack)
    cases.append(_expect_raises(
        "non_mapping_root_raises", ReviewSchemaError,
        lambda: parse_input([1, 2, 3])))
    bad_threshold = _deep_copy(pack)
    bad_threshold["thresholds"] = {"min_action_chars": 0}
    cases.append(_expect_raises(
        "invalid_threshold_raises", ReviewSchemaError,
        lambda: build_config(bad_threshold["thresholds"])))

    # ---- O. 优先级与分布复算 ----
    verdict_index = {item.comment_id: item for item in verdicts}
    cases.append(_case("priority_score_known_must_fix",
                       verdict_index["C-01"].priority_score, 194))
    cases.append(_case("priority_score_known_discuss",
                       verdict_index["C-03"].priority_score, 102))
    cases.append(_case("priority_rank_assigned",
                       verdict_index["C-01"].priority_rank, 1))
    cases.append(_case("priority_descending",
                       all(verdict_index[first].priority_score
                           >= verdict_index[second].priority_score
                           for first, second in zip(
                               summary["priority_order"],
                               summary["priority_order"][1:])), True))
    cases.append(_case("priority_order_stable",
                       rank_verdicts(verdicts), summary["priority_order"]))
    cases.append(_case("category_ratios_sum_one",
                       _round(sum(summary["category_ratios"].values()), 4),
                       1.0))
    cases.append(_case("category_counts_sum_classified",
                       sum(summary["category_counts"].values()),
                       summary["classified_total"]))
    cases.append(_case("closure_ratio_known",
                       summary["closure_ratio"], 0.833333))

    # ---- P. 台账与独立复核 ----
    ledger_rows = bundle["ledger"]
    cases.append(_case("ledger_row_count", len(ledger_rows), 6))
    cases.append(_case("ledger_seq_continuous",
                       [row["seq"] for row in ledger_rows],
                       list(range(1, 7))))
    cases.append(_case("ledger_chain_contiguous",
                       all(ledger_rows[index]["prev_hash"]
                           == ledger_rows[index - 1]["entry_hash"]
                           for index in range(1, len(ledger_rows))), True))
    tampered = _deep_copy(ledger_rows)
    tampered[0]["category"] = CATEGORY_DISAGREE
    cases.append(_case("ledger_detects_tamper",
                       verify_ledger(tampered)["ok"], False))
    cases.append(_case("ledger_tamper_reports_mismatch",
                       len(verify_ledger(tampered)["mismatches"]) >= 1, True))

    # ---- Q. 上游记录 ----
    cross_absent = cross_check_upstream({}, 6)
    cases.append(_case("cross_unavailable_not_verifiable",
                       cross_absent["verifiable"], False))
    cases.append(_case("cross_unavailable_no_counts_compared",
                       cross_absent["counts_compared"], False))
    cross_present = cross_check_upstream({
        "upstream_087": {"available": True, "heading_total": 12},
        "upstream_091": {"available": False, "heading_total": 0},
    }, 6)
    cases.append(_case("cross_available_verifiable",
                       cross_present["verifiable"], True))
    cases.append(_case("cross_available_heading_total",
                       cross_present["revision_heading_total"], 12))
    cases.append(_case("cross_comment_total",
                       cross_present["comment_total"], 6))

    # ---- R. 产物渲染 ----
    markdown = render_markdown(
        parsed, verdicts, summary, bundle["gate"], bundle["issues"],
        bundle["upstream"], bundle["ledger_check"], bundle["fingerprint"],
        bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("markdown_has_title",
                       "# 092 审稿意见分类表" in markdown, True))
    cases.append(_case("markdown_has_human_tag",
                       HUMAN_REVIEW_TAG in markdown, True))
    cases.append(_case("markdown_has_upstream_tag",
                       OFFLINE_UPSTREAM_TAG in markdown, True))
    cases.append(_case("markdown_has_all_comment_ids",
                       all(item["comment_id"] in markdown
                           for item in pack["comments"]), True))
    cases.append(_case("markdown_has_distribution_section",
                       "分类分布" in markdown, True))
    cases.append(_case("markdown_has_evidence_section",
                       "证据链核对表" in markdown, True))
    cases.append(_case("markdown_has_confirmation_section",
                       "导师确认闭环" in markdown, True))
    cases.append(_case("markdown_has_issue_section",
                       "问题清单" in markdown, True))
    cases.append(_case("markdown_has_gate_state",
                       str(bundle["gate"]["state"]) in markdown, True))
    cases.append(_case("markdown_has_boundary_statement",
                       HUMAN_REVIEW_STATEMENT in markdown, True))
    cases.append(_case("markdown_free_of_reserved_markers",
                       bool(PLACEHOLDER_RE.search(markdown)), False))
    payload = render_json_payload(
        parsed, verdicts, summary, bundle["gate"], bundle["issues"],
        bundle["upstream"], bundle["ledger"], bundle["ledger_check"],
        bundle["fingerprint"], bundle["generated_at"], DATA_ORIGIN_SELFTEST)
    cases.append(_case("json_has_classification_rows",
                       len(payload["classification_table"]), 6))
    cases.append(_case("json_has_counts",
                       payload["summary"]["category_counts"][CATEGORY_MUST_FIX],
                       3))
    cases.append(_case("json_has_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    cases.append(_case("json_fingerprint_length",
                       len(payload["fingerprint"]), 64))
    classification_rows = render_classification_rows(verdicts)
    cases.append(_case("classification_csv_row_count",
                       len(classification_rows), 6))
    cases.append(_case("classification_csv_chain_flag",
                       classification_rows[3]["evidence_chain_complete"], "1"))
    evidence_rows = render_evidence_rows(verdicts, bundle["evidence"])
    cases.append(_case("evidence_csv_row_count", len(evidence_rows), 1))
    cases.append(_case("evidence_csv_complete_flag",
                       evidence_rows[0]["chain_complete"], "1"))
    confirmation_rows = render_confirmation_rows(verdicts)
    cases.append(_case("confirmation_csv_row_count",
                       len(confirmation_rows), 6))
    cases.append(_case("confirmation_csv_timezone_flag",
                       confirmation_rows[0]["has_timezone"], "1"))
    verification = render_verification_payload(summary, bundle["gate"],
                                               [{"path": "x"}], {})
    cases.append(_case("verification_artifact_count",
                       verification["artifact_count"], 1))
    cases.append(_case("verification_requires_human",
                       verification["requires_human"], True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True}])["passed"], 1))
    return cases


# ---------------------------------------------------------------------------
# 16. 步骤类
# ---------------------------------------------------------------------------


class Step092(Step):
    """092 review_classification：审稿意见三分类、证据链核对与导师确认闭环。

    requires_human = True：分类判断由作者作出、确认结论由导师作出；
    本步骤只做结构完备性判定、证据链校验与确认状态登记。
    """

    SPEC_NUM = 92  # 与 steps_data.py 的 num=92 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把审稿意见转成可复算的三分类判定表：每条意见恰好落入必须改/可讨论/"
        "不同意之一（缺失或多分类即判不合格），不同意项必须给出 ≥1 条已登记"
        "的证据编号且证据确实存在（否则判不同意理由不足），必须改项必须写出"
        "可执行的修改要求，导师确认状态按记录如实登记（未确认即 pending，"
        "程序不替导师裁决），并复算分类分布、分类熵、集中度与优先级排序，"
        "输出分类表 Markdown、结构化 JSON、逐条分类 CSV、证据链核对表与"
        "导师确认明细。本步不代替作者或导师判断，不代写论证，不伪造上游。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: dict[str, Any] = {}
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        """装载 → 三分类判定 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_REVISION, UPSTREAM_QA_BANK])
        payload, self.config = load_input(self.ctx)
        self.parsed = parse_input(payload)
        self.upstream = read_upstream(self.ctx)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_bundle(
            self.parsed,
            config=self.config,
            upstream=self.upstream,
            generated_at=io.utc_now_iso(),
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if not bundle:
            raise ClassificationConsistencyError(
                "分类表未生成，拒绝写出空产物")
        store = self.store
        verdicts = bundle["verdicts"]
        written: list[_Path] = []
        written.append(store.write_text(
            ARTIFACT_MAIN,
            render_markdown(
                bundle["parsed"], verdicts, bundle["summary"], bundle["gate"],
                bundle["issues"], bundle["upstream"], bundle["ledger_check"],
                bundle["fingerprint"], bundle["generated_at"],
                bundle["data_origin"])))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_json_payload(
                bundle["parsed"], verdicts, bundle["summary"], bundle["gate"],
                bundle["issues"], bundle["upstream"], bundle["ledger"],
                bundle["ledger_check"], bundle["fingerprint"],
                bundle["generated_at"], bundle["data_origin"])))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_classification_rows(verdicts),
            CLASSIFICATION_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_EVIDENCE_CSV,
            render_evidence_rows(verdicts, bundle["evidence"]),
            EVIDENCE_CSV_FIELDS))
        written.append(store.write_csv(
            ARTIFACT_CONFIRM_CSV, render_confirmation_rows(verdicts),
            CONFIRM_CSV_FIELDS))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        self.recomputed = self._verify_from_disk()
        self.artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle["summary"], bundle["gate"],
                                        self.artifact_records,
                                        self.recomputed)))
        return self.ctx.result(
            artifacts=written,
            metrics={
                "comment_total": len(bundle["comments"]),
                "decision_total": len(bundle["decisions"]),
                "evidence_total": len(bundle["evidence"]),
                "confirmation_total": len(bundle["confirmations"]),
                "advisor_total": len(bundle["advisors"]),
                "classified_total": bundle["summary"]["classified_total"],
                "unclassified_total": bundle["summary"]["unclassified_total"],
                "must_fix_total": bundle["summary"]["must_fix_total"],
                "discuss_total": bundle["summary"]["category_counts"][
                    CATEGORY_DISCUSS],
                "disagree_total": bundle["summary"]["disagree_total"],
                "disagree_evidence_complete_total":
                    bundle["summary"]["disagree_evidence_complete_total"],
                "must_fix_action_complete_total":
                    bundle["summary"]["must_fix_action_complete_total"],
                "advisor_confirmed_total":
                    bundle["summary"]["advisor_confirmed_total"],
                "closed_total": bundle["summary"]["closed_total"],
                "closure_ratio": bundle["summary"]["closure_ratio"],
                "classification_entropy": bundle["summary"]["entropy"],
                "concentration_index": bundle["summary"]["concentration_index"],
                "reviewer_category_kappa":
                    bundle["summary"]["reviewer_category_kappa"],
                "blocking_issue_total":
                    bundle["summary"]["blocking_issue_total"],
                "warning_issue_total":
                    bundle["summary"]["warning_issue_total"],
                "gate_state": bundle["gate"]["state"],
                "upstream_revision_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_REVISION:03d}")).get("available")),
                "upstream_qa_bank_available": bool(
                    _as_mapping(self.upstream.get(
                        f"upstream_{UPSTREAM_QA_BANK:03d}")).get("available")),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle["fingerprint"],
            },
            note=("分类表只做三分类完备性判定、证据链校验与确认状态登记："
                  "没有代替作者判断、没有代替导师确认、没有伪造上游；"
                  "每条意见的类别、证据链与确认状态均可由产物逐条复算。"),
        )

    # ---------- 产物读回与复算 ----------
    def _read_text(self, name: str) -> str:
        try:
            return self.store.read_text(name)
        except (FileNotFoundError, OSError, UnicodeDecodeError):
            return ""

    def _read_json(self, name: str) -> dict[str, Any]:
        try:
            data = io.read_json(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _read_csv(self, name: str) -> list[dict[str, str]]:
        try:
            return io.read_csv(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return []

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        bundle = self.bundle
        if not bundle:
            return report
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        stored_rows = [_as_mapping(item) for item
                       in _as_sequence(payload.get("classification_table"))]
        fresh = build_bundle(bundle["parsed"], config=bundle["config"])
        recomputed_ids = [item.comment_id for item in fresh["verdicts"]]
        stored_ids = [item.get("comment_id") for item in stored_rows]
        report["checks"].append({
            "name": "classification_table_matches",
            "ok": recomputed_ids == stored_ids,
            "detail": ("从产物读回的分类表行序与重新计算一致"
                       if recomputed_ids == stored_ids
                       else "分类表行序与重新计算不一致"),
        })
        stored_counts = _as_mapping(
            _as_mapping(payload.get("summary")).get("category_counts"))
        recomputed_counts = fresh["summary"]["category_counts"]
        counts_ok = all(
            _as_int(stored_counts.get(key), -1) == recomputed_counts[key]
            for key in CATEGORY_ORDER)
        report["checks"].append({
            "name": "category_counts_match",
            "ok": counts_ok,
            "detail": "三类计数与重新计算一致" if counts_ok
            else "三类计数与重新计算不一致",
        })
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        report["checks"].append({
            "name": "ledger_recomputed",
            "ok": bool(ledger_check.get("ok")),
            "detail": (f"台账 {ledger_check.get('length')} 条，"
                       f"链头 {(ledger_check.get('head') or '')[:16]}，"
                       f"一致={ledger_check.get('ok')}"),
        })
        report["checks"].append({
            "name": "markdown_carries_human_review_tag",
            "ok": HUMAN_REVIEW_TAG in markdown,
            "detail": "主产物含人工确认标记",
        })
        classification_csv = self._read_csv(ARTIFACT_CSV)
        report["checks"].append({
            "name": "classification_csv_row_count",
            "ok": len(classification_csv) == len(bundle["verdicts"]),
            "detail": (f"分类明细 CSV {len(classification_csv)} 行 / 意见 "
                       f"{len(bundle['verdicts'])} 条"),
        })
        evidence_csv = self._read_csv(ARTIFACT_EVIDENCE_CSV)
        expected_evidence_rows = sum(
            1 for item in bundle["verdicts"] if item.evidence_required)
        report["checks"].append({
            "name": "evidence_csv_row_count",
            "ok": len(evidence_csv) == expected_evidence_rows,
            "detail": (f"证据链核对表 {len(evidence_csv)} 行 / 不同意项 "
                       f"{expected_evidence_rows} 条"),
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["category_counts"] = dict(recomputed_counts)
        report["gate_state"] = fresh["gate"]["state"]
        report["blocking_issue_total"] = fresh["summary"]["blocking_issue_total"]
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if not bundle:
            return [Check(name="bundle_built", passed=False,
                          detail="分类表未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MAIN)
        verdicts = bundle["verdicts"]
        summary = bundle["summary"]
        gate = bundle["gate"]
        checks: list[Check] = []

        # 1. 主产物存在且包含每一条意见编号
        comment_ids = [item.comment_id for item in bundle["comments"]]
        missing_ids = [cid for cid in comment_ids if cid not in markdown]
        checks.append(Check(
            name="classification_table_contains_every_comment",
            passed=(bool(markdown) and not missing_ids and bool(comment_ids)),
            detail=(f"主产物 {ARTIFACT_MAIN} 字符 {len(markdown)}，"
                    f"意见 {len(comment_ids)} 条，缺失编号 {missing_ids}"),
            evidence=ARTIFACT_MAIN))

        # 2. 每条意见恰好一个分类（未分类与多分类都不算）
        unclassified = [item.comment_id for item in verdicts
                        if item.status == STATUS_UNCLASSIFIED]
        multi = [item.comment_id for item in verdicts
                 if item.status == STATUS_MULTI_CLASSIFIED]
        classified_total = sum(1 for item in verdicts
                               if item.category in CATEGORY_ORDER)
        checks.append(Check(
            name="every_comment_has_exactly_one_classification",
            passed=(not unclassified and not multi
                    and classified_total == len(verdicts)),
            detail=(f"意见 {len(verdicts)} 条，恰好一类 {classified_total} 条，"
                    f"未分类 {unclassified}，多分类 {multi}"),
            evidence=ARTIFACT_CSV))

        # 3. 三类都在分类表中出现且计数可复算
        stored_counts = _as_mapping(
            _as_mapping(payload.get("summary")).get("category_counts"))
        recomputed_counts = compute_category_counts(verdicts)
        counts_ok = all(
            _as_int(stored_counts.get(key), -1) == recomputed_counts[key]
            for key in CATEGORY_ORDER)
        checks.append(Check(
            name="category_distribution_recomputed",
            passed=(counts_ok
                    and sum(recomputed_counts.values()) == classified_total
                    and classified_total == len(verdicts)),
            detail=(f"复算三类计数 {recomputed_counts}，"
                    f"产物记录 {[stored_counts.get(key) for key in CATEGORY_ORDER]}，"
                    f"合计 {sum(recomputed_counts.values())} / 意见 "
                    f"{len(verdicts)}"),
            evidence=ARTIFACT_JSON))

        # 4. 分类占比之和为 1（分布可复算）
        ratios = _as_mapping(summary.get("category_ratios"))
        ratio_sum = sum(_as_float(ratios.get(key), 0.0) for key in CATEGORY_ORDER)
        checks.append(Check(
            name="category_ratios_sum_to_one",
            passed=(abs(ratio_sum - 1.0) <= 1e-6 and classified_total > 0),
            detail=(f"三类占比合计 {ratio_sum:.6f}（分类总数 {classified_total}）"),
            evidence=ARTIFACT_JSON))

        # 5. 不同意项的证据链齐备且证据确实存在
        disagree = [item for item in verdicts
                    if item.category == CATEGORY_DISAGREE]
        incomplete = [item.comment_id for item in disagree
                      if not item.evidence_complete]
        unknown_total = sum(len(item.unknown_evidence_ids) for item in disagree)
        checks.append(Check(
            name="disagree_items_have_verified_evidence_chain",
            passed=(not incomplete and unknown_total == 0
                    and bool(disagree)),
            detail=(f"不同意项 {len(disagree)} 条，证据链不成立 {incomplete}，"
                    f"悬空证据编号 {unknown_total} 个"),
            evidence=ARTIFACT_EVIDENCE_CSV))

        # 6. 证据链核对表逐行与复算一致
        evidence_csv = self._read_csv(ARTIFACT_EVIDENCE_CSV)
        evidence_csv_ok = len(evidence_csv) == len(disagree)
        for row, verdict in zip(evidence_csv, disagree):
            if (_as_text(row.get("comment_id")) != verdict.comment_id
                    or _as_text(row.get("chain_complete"))
                    != ("1" if verdict.evidence_complete else "0")
                    or _as_int(row.get("resolved_evidence_count"), -1)
                    != len(verdict.resolved_evidence_ids)):
                evidence_csv_ok = False
        checks.append(Check(
            name="evidence_chain_csv_matches_recomputation",
            passed=evidence_csv_ok and bool(evidence_csv),
            detail=(f"证据链核对表 {len(evidence_csv)} 行 / 不同意项 "
                    f"{len(disagree)} 条，逐行复算一致={evidence_csv_ok}"),
            evidence=ARTIFACT_EVIDENCE_CSV))

        # 7. 必须改项都写出了可执行的修改要求
        must_fix = [item for item in verdicts
                    if item.category == CATEGORY_MUST_FIX]
        missing_action = [item.comment_id for item in must_fix
                          if not item.action_complete]
        checks.append(Check(
            name="must_fix_items_have_actionable_requirement",
            passed=(not missing_action and bool(must_fix)),
            detail=(f"必须改项 {len(must_fix)} 条，缺可执行修改要求 "
                    f"{missing_action}"),
            evidence=ARTIFACT_CSV))

        # 8. 每条意见都有唯一且非空的分类理由
        empty_rationale = [item.comment_id for item in verdicts
                           if text_length(item.rationale) == 0]
        checks.append(Check(
            name="every_classification_has_a_rationale",
            passed=not empty_rationale and bool(verdicts),
            detail=(f"缺分类理由的意见 {empty_rationale}"),
            evidence=ARTIFACT_JSON))

        # 9. 导师确认状态如实登记：未确认即 pending，不自动通过
        unconfirmed = [item.comment_id for item in verdicts
                       if item.advisor_decision != CONF_CONFIRMED]
        wrongly_closed = [item.comment_id for item in verdicts
                          if item.advisor_decision != CONF_CONFIRMED
                          and item.is_closed()]
        stored_confirmed = _as_int(
            summary.get("advisor_confirmed_total"), -1)
        checks.append(Check(
            name="advisor_confirmation_state_recorded_truthfully",
            passed=(not wrongly_closed
                    and stored_confirmed
                    == sum(1 for item in verdicts
                           if item.advisor_decision == CONF_CONFIRMED)
                    and bool(verdicts)),
            detail=(f"意见 {len(verdicts)} 条，已确认 "
                    f"{stored_confirmed}，未确认 {unconfirmed}，"
                    f"被误判为已闭环 {wrongly_closed}"),
            evidence=ARTIFACT_CONFIRM_CSV))

        # 10. 门禁结论与逐条状态一致（不替导师裁决）
        recomputed_gate = compute_gate(verdicts)
        checks.append(Check(
            name="gate_state_matches_recomputation",
            passed=(recomputed_gate["state"] == gate["state"]
                    and recomputed_gate["blocking_reasons"]
                    == gate["blocking_reasons"]),
            detail=(f"复算门禁 {recomputed_gate['state']}，"
                    f"产物记录 {gate['state']}"),
            evidence=ARTIFACT_JSON))

        # 11. 优先级排序可复算且分数单调
        recomputed_order = rank_verdicts(verdicts)
        stored_order = _as_text_list(summary.get("priority_order"))
        index = {item.comment_id: item for item in verdicts}
        monotone = all(
            index[first].priority_score >= index[second].priority_score
            for first, second in zip(stored_order, stored_order[1:])
            if first in index and second in index)
        checks.append(Check(
            name="priority_order_recomputed_and_stable",
            passed=(recomputed_order == stored_order and monotone
                    and len(stored_order) == len(verdicts)),
            detail=(f"复算顺序 {stored_order[:3]}…，单调={monotone}，"
                    f"长度 {len(stored_order)}"),
            evidence=ARTIFACT_JSON))

        # 12. 分类明细 CSV 行数与逐条判定一致
        classification_csv = self._read_csv(ARTIFACT_CSV)
        csv_ok = len(classification_csv) == len(verdicts)
        for row, verdict in zip(classification_csv, verdicts):
            if (_as_text(row.get("comment_id")) != verdict.comment_id
                    or _as_text(row.get("category")) != verdict.category
                    or _as_text(row.get("status")) != verdict.status):
                csv_ok = False
        checks.append(Check(
            name="classification_csv_matches_recomputation",
            passed=csv_ok and bool(classification_csv),
            detail=(f"分类明细 CSV {len(classification_csv)} 行 / 意见 "
                    f"{len(verdicts)} 条，逐行复算一致={csv_ok}"),
            evidence=ARTIFACT_CSV))

        # 13. 分布统计量可复算（熵与集中度）
        recomputed_entropy = shannon_entropy(
            [recomputed_counts[key] for key in CATEGORY_ORDER])
        recomputed_hhi = herfindahl_index(
            [recomputed_counts[key] for key in CATEGORY_ORDER])
        checks.append(Check(
            name="distribution_statistics_recomputed",
            passed=(abs(_as_float(summary.get("entropy"), -1.0)
                        - recomputed_entropy) <= 1e-6
                    and abs(_as_float(summary.get("concentration_index"), -1.0)
                            - recomputed_hhi) <= 1e-6),
            detail=(f"复算熵 {recomputed_entropy:.6f} / 集中度 "
                    f"{recomputed_hhi:.6f}，产物记录 "
                    f"{summary.get('entropy')} / "
                    f"{summary.get('concentration_index')}"),
            evidence=ARTIFACT_JSON))

        # 14. Cohen's Kappa 与审稿人自荐类别配对一致
        pairs = compute_agreement_pairs(bundle["comments"], verdicts)
        recomputed_kappa = cohens_kappa(pairs)
        stored_kappa = summary.get("reviewer_category_kappa")
        kappa_ok = ((recomputed_kappa is None and stored_kappa is None)
                     or (recomputed_kappa is not None
                         and stored_kappa is not None
                         and abs(float(stored_kappa)
                                 - float(recomputed_kappa)) <= 1e-6))
        checks.append(Check(
            name="reviewer_category_kappa_recomputed",
            passed=kappa_ok,
            detail=(f"配对 {len(pairs)} 条，复算 Kappa {recomputed_kappa}，"
                    f"产物记录 {stored_kappa}"),
            evidence=ARTIFACT_JSON))

        # 15. 台账哈希链可复算且与产物一致
        stored_ledger = [_as_mapping(item) for item
                         in _as_sequence(payload.get("ledger"))]
        ledger_check = verify_ledger(stored_ledger)
        checks.append(Check(
            name="decision_ledger_hash_chain_recomputed",
            passed=(bool(ledger_check.get("ok"))
                    and _as_int(ledger_check.get("length"), 0)
                    == len(bundle["decisions"])),
            detail=(f"台账 {ledger_check.get('length')} 条 / 决定 "
                    f"{len(bundle['decisions'])} 条，链校验="
                    f"{ledger_check.get('ok')}"),
            evidence=ARTIFACT_JSON))

        # 16. 上游可用性如实记录（缺失也必须写明原因）
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_ok = True
        upstream_detail: list[str] = []
        for step in (UPSTREAM_REVISION, UPSTREAM_QA_BANK):
            key = f"upstream_{step:03d}"
            entry = _as_mapping(stored_upstream.get(key))
            available = _as_bool(entry.get("available"))
            path_value = _as_text(entry.get("path"))
            actual_available = bool(path_value) and (
                _PROJECT_ROOT / path_value).exists()
            if available != actual_available:
                upstream_ok = False
            if not available and not _as_text(entry.get("reason")):
                upstream_ok = False
            upstream_detail.append(f"{key} 可用={available}")
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=upstream_ok,
            detail=("；".join(upstream_detail)
                    + "；不可用时均写明原因，且与磁盘事实一致"),
            evidence=ARTIFACT_JSON))

        # 17. 问题清单被如实登记（阻断项与提示项分开）
        stored_issues = [_as_mapping(item) for item
                         in _as_sequence(payload.get("issues"))]
        stored_blocking = sum(1 for item in stored_issues
                              if _as_text(item.get("severity"))
                              == SEVERITY_BLOCKING)
        checks.append(Check(
            name="issue_report_recorded",
            passed=(stored_blocking
                    == _as_int(summary.get("blocking_issue_total"), -1)
                    and len(stored_issues) == (
                        _as_int(summary.get("blocking_issue_total"), 0)
                        + _as_int(summary.get("warning_issue_total"), 0))
                    and "问题清单" in markdown),
            detail=(f"问题清单 {len(stored_issues)} 条（阻断 {stored_blocking}），"
                    f"产物总账阻断 "
                    f"{summary.get('blocking_issue_total')} / 提示 "
                    f"{summary.get('warning_issue_total')}"),
            evidence=ARTIFACT_JSON))

        # 18. 人工确认边界声明在主产物与结构化载荷中都在
        checks.append(Check(
            name="human_review_boundary_declared",
            passed=(HUMAN_REVIEW_TAG in markdown
                    and HUMAN_REVIEW_STATEMENT in markdown
                    and _as_text(payload.get("human_review_tag"))
                    == HUMAN_REVIEW_TAG),
            detail=("主产物与结构化载荷均声明「分类由作者作出、确认由导师作出，"
                    "程序不代为裁决」"),
            evidence=ARTIFACT_MAIN))

        # 19. 内嵌自测已写出且全部通过
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="selftest_all_passed",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过"),
            evidence=ARTIFACT_SELFTEST))

        # 20. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 21. 数据来源被如实声明
        declared = _as_text(payload.get("data_origin"))
        checks.append(Check(
            name="data_origin_declared",
            passed=(declared in (DATA_ORIGIN_SELFTEST, DATA_ORIGIN_REAL)
                    and declared in markdown),
            detail=(f"数据来源标记 {declared}，主产物同步声明="
                    f"{declared in markdown}"),
            evidence=ARTIFACT_JSON))

        # 22. 独立第二遍重算与首次结果完全一致
        recompute_report = recompute_bundle(
            bundle["parsed"], bundle["config"], bundle)
        checks.append(Check(
            name="independent_recomputation_consistent",
            passed=_as_bool(recompute_report.get("ok")),
            detail=(f"独立重算意见 {recompute_report.get('checked_comments')} "
                    f"条、台账 {recompute_report.get('checked_ledger_entries')} "
                    f"条，一致={recompute_report.get('ok')}；"
                    f"不一致项 {recompute_report.get('mismatches')}"),
            evidence=ARTIFACT_VERIFICATION))
        return checks


# ---------------------------------------------------------------------------
# 17. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 092 review_classification：审稿意见三分类与证据链核对")
    parser.add_argument("--self-test", action="store_true",
                        help="运行内嵌确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="以合成自检输入执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部自测用例名")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [case for case in cases if not case["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        result = STEP_CLASS(context_for(STEP_NUM, mode="selftest")).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


STEP_CLASS = Step092


if __name__ == "__main__":
    _sys.exit(main())
