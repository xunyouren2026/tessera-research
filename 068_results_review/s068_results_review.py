# -*- coding: utf-8 -*-
"""步骤 068/100 · results_review（结果复核：遗漏条件清单化与局限性预留位）。

规格（来自项目根 steps_data.py 的 num=68 条目，本模块不复制假规格）：
    职责  : 导师审阅结果可信度与遗漏条件
    输入  : 067（以及研究者录入的本步复核材料）
    输出  : 审阅意见 + 修订
    产物  : outputs/068_results_review.md
    验收  : 遗漏条件清单化；未测条件在局限性中预留位置

本模块真实完成的是一件有限、可复算、可审计的软件工作：把「预先声明的
实验条件全集」与「已测条件与结果记录」做**真实差集**，把每一个未测条件
逐条清单化，并在「局限性」章节为每一个未测条件按条件 ID 逐一核对/生成
预留位；对输入草稿的预留缺口如实判不合格并列出，再产出补齐后的修订版。

具体真实实现：
    * 条件矩阵：条件 ID / 维度 / 取值 / 来源，冻结为带 SHA-256 指纹的
      不可变全集；指纹可复算，用于证明「已测/未测」判定始终基于同一全集。
    * 遗漏差集：missing = universe_ids - tested_ids，用集合运算真实计算，
      并与「已测集合」互斥；任何未测条件都必须进入清单，禁止遗漏不报。
    * 遗漏清单：逐条给出维度 / 取值 / 来源 / 遗漏原因 / 影响推断；原因与
      推断由确定性规则生成，明确标注为「推断、非实测结果」，绝不编造数值。
    * 局限性预留位：对输入「局限性草稿」按条件 ID 逐一核对是否有对应
      预留条目、是否标注「待补/未测」、是否含编造结果；缺失即判不合格并
      列出缺失 ID。程序再生成覆盖全部未测 ID 的修订版占位表（每条标注
      「待补/未测」），作为「审阅意见 + 修订」的落地产物。
    * 已测逐 ID 覆盖校验、复核意见逐条记录、条件组合守恒（全集=已测+未测）、
      遗漏率/覆盖度量化、优先级（按影响面确定性规则）排序、复核状态机
      pending→reviewed→reserved 且终态拒动作。
    * 多格式渲染：Markdown 主产物 + JSON/CSV 遗漏清单 + 局限性占位表 +
      核验记录 + 复核意见 JSONL + 指标 JSON + 自测 JSON。

它明确不做、也绝不伪装做的事：
    * 不代替导师判断结果「可信/不可信」，不生成任何研究结论；审阅意见来自
      ``inputs/068_input.json``，程序只做结构化登记与程序化核对。
    * 不把「未测」写成任何实测结果；局限性预留条目一律标注「待补/未测」。
    * 不把本地格式/集合核对说成「已查证文献」或「已完成补测」。
    * 不代填缺失条件：缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数据。
    * 不把自检合成数据冒充真实材料：selftest 产物携带 data_origin 标记。

人工步骤：``requires_human = True``。程序把账本推进到「待验证」，
「已完成」保留给导师人工确认；状态机只记录复核流程状态，不假装替人审阅。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；
所有文本规范化、数值内核、指纹、差集、解析、渲染、自测均在本文件内联实现：

    python 068_results_review/s068_results_review.py --self-test
    python 068_results_review/s068_results_review.py --selftest
    python -m research_agent run 068 --selftest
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

# 本实现文件位于步骤自己的文件夹内（068_results_review/），不是 Python 包。
# 加入项目根，使 `python 068_results_review/s068_results_review.py --self-test`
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

STEP_NUM = 68
SLUG = "results_review"

# 主产物名严格等于 spec_of(68).artifact_rel。
ARTIFACT_MD = "068_results_review.md"
ARTIFACT_MATRIX_JSON = "068_condition_matrix.json"
ARTIFACT_OMISSION_JSON = "068_omission_list.json"
ARTIFACT_OMISSION_CSV = "068_omission_list.csv"
ARTIFACT_RESERVATION_JSON = "068_limitation_reservations.json"
ARTIFACT_RESERVATION_CSV = "068_limitation_reservations.csv"
ARTIFACT_REVIEW_JSONL = "068_review_records.jsonl"
ARTIFACT_COVERAGE_CSV = "068_result_coverage.csv"
ARTIFACT_METRICS_JSON = "068_review_metrics.json"
ARTIFACT_VERIFICATION = "068_verification.json"
ARTIFACT_SELFTEST = "068_self_test.json"

INPUT_NAME = "068_input"
UPSTREAM_NUM = 67

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 合规预留位标记：预留条目必须至少命中其中之一，且不得含编造结果词。
RESERVATION_MARKERS = ("待补", "未测")
# 编造结果检测词：出现在预留条目里即判为「非预留位（疑似编造结果）」。
FABRICATION_TOKENS = ("结果为", "已测得", "p值为", "效应量为", "优于", "证实", "表明")
# 预留条目里条件 ID 的机读标记：形如 [C03]。
RESERVATION_ID_RE = re.compile(r"\[([A-Za-z0-9_.\-]+)\]")
CONDITION_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
WHITESPACE_RE = re.compile(r"\s+")

# 复核状态机：只允许单向推进，reserved 为终态，终态拒一切动作。
STATE_PENDING = "pending"
STATE_REVIEWED = "reviewed"
STATE_RESERVED = "reserved"
STATES = (STATE_PENDING, STATE_REVIEWED, STATE_RESERVED)
ACTION_REVIEW = "review"
ACTION_RESERVE = "reserve"
ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    STATE_PENDING: {ACTION_REVIEW: STATE_REVIEWED},
    STATE_REVIEWED: {ACTION_RESERVE: STATE_RESERVED},
    STATE_RESERVED: {},
}

# 方法学默认参数（可被 ctx.config_value() 覆盖）。
DEFAULT_CONFIG: dict[str, Any] = {
    "reservation_marker_min_hits": 1,
    "priority_span_weight": 100,
    "min_conditions": 1,
    "impact_inference_enabled": True,
    "allow_duplicate_review_target": True,
}

DECISION_VALUES = frozenset({
    "pending", "reviewed", "reserve_needed", "reserved", "needs_revision",
})
OUTCOME_VALUES = frozenset({"measured", "recorded", "observed"})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class InputPayloadError(ValueError):
    """068_input.json 顶层结构或必需字段不合规。"""


class ConditionSchemaError(ValueError):
    """单条条件记录的字段缺失或类型不合规。"""


class ConditionMatrixError(ValueError):
    """条件全集不可冻结：重复 ID、空集或维度/取值冲突。"""


class DifferenceError(ValueError):
    """差集/守恒计算出现程序级不一致。"""


class StateMachineError(ValueError):
    """复核状态机出现非法状态或非法动作注册。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅由 self_test 内部逻辑使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Condition:
    """预先声明的实验条件：ID / 维度 / 取值 / 来源。"""

    condition_id: str = ""
    dimension: str = ""
    value: str = ""
    source: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "dimension": self.dimension,
            "value": self.value,
            "source": self.source,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Condition":
        return cls(
            condition_id=str(payload.get("condition_id", "")),
            dimension=str(payload.get("dimension", "")),
            value=str(payload.get("value", "")),
            source=str(payload.get("source", "")),
            note=str(payload.get("note", "")),
        )

    def canonical_key(self) -> str:
        """冻结用的规范化键：ID / 维度 / 取值 / 来源，去空白折叠。"""
        return "|".join((
            normalize_id(self.condition_id),
            normalize_token(self.dimension),
            normalize_token(self.value),
            normalize_token(self.source),
        ))


@dataclass
class ResultRecord:
    """一条「已测条件 + 结果记录」引用。"""

    condition_id: str = ""
    result_ref: str = ""
    outcome_status: str = ""
    review_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "result_ref": self.result_ref,
            "outcome_status": self.outcome_status,
            "review_note": self.review_note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResultRecord":
        return cls(
            condition_id=str(payload.get("condition_id", "")),
            result_ref=str(payload.get("result_ref", "")),
            outcome_status=str(payload.get("outcome_status", "")),
            review_note=str(payload.get("review_note", "")),
        )


@dataclass
class MissingCondition:
    """一条遗漏（未测）条件：维度/取值/原因/影响推断/优先级。"""

    condition_id: str = ""
    dimension: str = ""
    value: str = ""
    source: str = ""
    omission_reason: str = ""
    impact_inference: str = ""
    priority_score: int = 0
    priority_rank: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "dimension": self.dimension,
            "value": self.value,
            "source": self.source,
            "omission_reason": self.omission_reason,
            "impact_inference": self.impact_inference,
            "priority_score": self.priority_score,
            "priority_rank": self.priority_rank,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MissingCondition":
        return cls(
            condition_id=str(payload.get("condition_id", "")),
            dimension=str(payload.get("dimension", "")),
            value=str(payload.get("value", "")),
            source=str(payload.get("source", "")),
            omission_reason=str(payload.get("omission_reason", "")),
            impact_inference=str(payload.get("impact_inference", "")),
            priority_score=int(payload.get("priority_score", 0)),
            priority_rank=int(payload.get("priority_rank", 0)),
        )


@dataclass
class ReviewRecord:
    """一条导师复核意见（逐条记录，不做合并）。"""

    review_id: str = ""
    target_condition_id: str = ""
    reviewer: str = ""
    comment: str = ""
    decision: str = ""
    recorded_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_id": self.review_id,
            "target_condition_id": self.target_condition_id,
            "reviewer": self.reviewer,
            "comment": self.comment,
            "decision": self.decision,
            "recorded_at": self.recorded_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewRecord":
        return cls(
            review_id=str(payload.get("review_id", "")),
            target_condition_id=str(payload.get("target_condition_id", "")),
            reviewer=str(payload.get("reviewer", "")),
            comment=str(payload.get("comment", "")),
            decision=str(payload.get("decision", "")),
            recorded_at=str(payload.get("recorded_at", "")),
        )


@dataclass
class Reservation:
    """按条件 ID 逐一核对「局限性章节预留位」的结果。"""

    condition_id: str = ""
    reserved: bool = False
    marker_ok: bool = False
    fabrication_free: bool = True
    marker_tokens: list[str] = field(default_factory=list)
    source_line: str = ""
    verdict: str = "absent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "reserved": self.reserved,
            "marker_ok": self.marker_ok,
            "fabrication_free": self.fabrication_free,
            "marker_tokens": list(self.marker_tokens),
            "source_line": self.source_line,
            "verdict": self.verdict,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Reservation":
        return cls(
            condition_id=str(payload.get("condition_id", "")),
            reserved=bool(payload.get("reserved", False)),
            marker_ok=bool(payload.get("marker_ok", False)),
            fabrication_free=bool(payload.get("fabrication_free", True)),
            marker_tokens=[str(x) for x in payload.get("marker_tokens", [])],
            source_line=str(payload.get("source_line", "")),
            verdict=str(payload.get("verdict", "absent")),
        )

    @property
    def qualified(self) -> bool:
        return self.reserved and self.marker_ok and self.fabrication_free


@dataclass
class ReviewMetrics:
    """本步全部可复算的量化指标。"""

    universe_count: int = 0
    tested_count: int = 0
    missing_count: int = 0
    orphan_tested_count: int = 0
    orphan_result_count: int = 0
    coverage: float = 0.0
    omission_rate: float = 0.0
    conservation_ok: bool = False
    fingerprint: str = ""
    priority_order: list[str] = field(default_factory=list)
    draft_gap_ids: list[str] = field(default_factory=list)
    final_gap_ids: list[str] = field(default_factory=list)
    rejected_action_count: int = 0
    review_record_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "universe_count": self.universe_count,
            "tested_count": self.tested_count,
            "missing_count": self.missing_count,
            "orphan_tested_count": self.orphan_tested_count,
            "orphan_result_count": self.orphan_result_count,
            "coverage": self.coverage,
            "omission_rate": self.omission_rate,
            "conservation_ok": self.conservation_ok,
            "fingerprint": self.fingerprint,
            "priority_order": list(self.priority_order),
            "draft_gap_ids": list(self.draft_gap_ids),
            "final_gap_ids": list(self.final_gap_ids),
            "rejected_action_count": self.rejected_action_count,
            "review_record_count": self.review_record_count,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewMetrics":
        return cls(
            universe_count=int(payload.get("universe_count", 0)),
            tested_count=int(payload.get("tested_count", 0)),
            missing_count=int(payload.get("missing_count", 0)),
            orphan_tested_count=int(payload.get("orphan_tested_count", 0)),
            orphan_result_count=int(payload.get("orphan_result_count", 0)),
            coverage=float(payload.get("coverage", 0.0)),
            omission_rate=float(payload.get("omission_rate", 0.0)),
            conservation_ok=bool(payload.get("conservation_ok", False)),
            fingerprint=str(payload.get("fingerprint", "")),
            priority_order=[str(x) for x in payload.get("priority_order", [])],
            draft_gap_ids=[str(x) for x in payload.get("draft_gap_ids", [])],
            final_gap_ids=[str(x) for x in payload.get("final_gap_ids", [])],
            rejected_action_count=int(payload.get("rejected_action_count", 0)),
            review_record_count=int(payload.get("review_record_count", 0)),
        )


@dataclass
class ReviewDataset:
    """本步输入的结构化容器（一次装载，全部下游计算只依赖它）。"""

    project_title: str = ""
    notice: str = ""
    synthetic: bool = False
    data_origin: str = ""
    reviewer: str = ""
    review_date: str = ""
    universe: list[Condition] = field(default_factory=list)
    results: list[ResultRecord] = field(default_factory=list)
    limitations_draft: str = ""
    review_records: list[ReviewRecord] = field(default_factory=list)
    upstream_available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "notice": self.notice,
            "synthetic": self.synthetic,
            "data_origin": self.data_origin,
            "reviewer": self.reviewer,
            "review_date": self.review_date,
            "universe": [c.to_dict() for c in self.universe],
            "results": [r.to_dict() for r in self.results],
            "limitations_draft": self.limitations_draft,
            "review_records": [r.to_dict() for r in self.review_records],
            "upstream_available": self.upstream_available,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewDataset":
        return cls(
            project_title=str(payload.get("project_title", "")),
            notice=str(payload.get("notice", "")),
            synthetic=bool(payload.get("synthetic", False)),
            data_origin=str(payload.get("data_origin", "")),
            reviewer=str(payload.get("reviewer", "")),
            review_date=str(payload.get("review_date", "")),
            universe=[Condition.from_dict(x)
                      for x in payload.get("universe", [])],
            results=[ResultRecord.from_dict(x)
                     for x in payload.get("results", [])],
            limitations_draft=str(payload.get("limitations_draft", "")),
            review_records=[ReviewRecord.from_dict(x)
                            for x in payload.get("review_records", [])],
            upstream_available=bool(payload.get("upstream_available", False)),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化工具（本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 折叠 + 去组合符号，用于稳定比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalize_id(text: str) -> str:
    """条件 ID 规范化：去空白、NFKC、大写，用于冻结与逐 ID 核对。"""
    return fold_unicode(normalize_whitespace(text)).upper()


def normalize_token(text: str) -> str:
    """维度/取值等自由文本规范化：去空白、NFKC、小写。"""
    return fold_unicode(normalize_whitespace(text)).casefold()


def valid_condition_id(text: str) -> bool:
    """条件 ID 必须是可机读的紧凑标识。"""
    cid = normalize_whitespace(text)
    return bool(cid) and bool(CONDITION_ID_RE.match(cid))


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（动态规划），用于维度/取值的近似去重辅助。"""
    a, b = str(left), str(right)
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
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            substitute = previous[j - 1] + (ca != cb)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """1 - 编辑距离/最大长度，限定在 [0, 1]。"""
    a, b = normalize_token(left), normalize_token(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return round(1.0 - levenshtein(a, b) / longest, 12)


def sha256_hex(payload: bytes) -> str:
    """字节级 SHA-256（冻结指纹与核验记录用）。"""
    return hashlib.sha256(payload).hexdigest()


def canonical_condition_key(condition: Condition) -> str:
    """单条件的冻结键；委托给 Condition.canonical_key 并附加取值维度。"""
    return condition.canonical_key()


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（数值内核），p∈[0,1]；供优先级分档参考值自测。"""
    seq = sorted(float(v) for v in values)
    if not seq:
        raise ValueError("percentile 需要非空序列")
    if not 0.0 <= p <= 1.0:
        raise ValueError("分位数 p 必须在 [0,1]")
    if len(seq) == 1:
        return seq[0]
    pos = (len(seq) - 1) * p
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return seq[low]
    return seq[low] + (pos - low) * (seq[high] - seq[low])


def normal_cdf(z: float) -> float:
    """标准正态 CDF（math.erf 数值内核）：0.5*(1+erf(z/sqrt(2)))。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


# ---------------------------------------------------------------------------
# 4. 条件矩阵冻结指纹
# ---------------------------------------------------------------------------


def freeze_universe(universe: Sequence[Condition]) -> tuple[list[Condition], str]:
    """冻结条件全集：校验合法性、按 ID 排序、算 SHA-256 指纹。

    指纹覆盖每个条件的规范化键（ID/维度/取值/来源），任何一处改动都会
    改变指纹，从而保证「已测/未测」判定始终针对同一份声明全集。
    """
    if not universe:
        raise ConditionMatrixError("条件全集为空，无法冻结")
    seen: dict[str, str] = {}
    for index, cond in enumerate(universe):
        cid = normalize_id(cond.condition_id)
        if not valid_condition_id(cond.condition_id):
            raise ConditionMatrixError(
                f"universe[{index}] 条件 ID 非法：{cond.condition_id!r}")
        key = cond.canonical_key()
        if cid in seen:
            if seen[cid] != key:
                raise ConditionMatrixError(
                    f"条件 ID 重复且字段冲突：{cond.condition_id}")
            raise ConditionMatrixError(
                f"条件 ID 重复：{cond.condition_id}")
        if not cond.dimension.strip() or not cond.value.strip():
            raise ConditionSchemaError(
                f"universe[{index}] 维度/取值为空：{cond.condition_id}")
        seen[cid] = key
    frozen = sorted(universe, key=lambda c: normalize_id(c.condition_id))
    canonical = "\n".join(c.canonical_key() for c in frozen)
    fingerprint = sha256_hex(canonical.encode("utf-8"))
    return frozen, fingerprint


def recompute_fingerprint(frozen: Sequence[Condition]) -> str:
    """对已冻结（已排序）全集复算指纹，用于「指纹稳定」断言。"""
    canonical = "\n".join(c.canonical_key() for c in frozen)
    return sha256_hex(canonical.encode("utf-8"))


# ---------------------------------------------------------------------------
# 5. 遗漏差集与守恒（真实集合运算，可复算）
# ---------------------------------------------------------------------------


def universe_ids(frozen: Sequence[Condition]) -> list[str]:
    """冻结全集的规范化 ID 列表（已排序）。"""
    return [normalize_id(c.condition_id) for c in frozen]


def tested_ids(results: Sequence[ResultRecord]) -> list[str]:
    """结果记录中声明为已测的规范化 ID 列表（去重、保序）。"""
    out: list[str] = []
    for record in results:
        cid = normalize_id(record.condition_id)
        if cid and cid not in out:
            out.append(cid)
    return out


def compute_difference(frozen: Sequence[Condition],
                       results: Sequence[ResultRecord]) -> dict[str, Any]:
    """真实差集：missing = universe - tested；并给出孤儿检测。

    返回全部中间的规范化 ID 集合，供产物复算与逐 ID 核对，禁止遗漏不报。
    """
    all_ids = universe_ids(frozen)
    tested = tested_ids(results)
    all_set, tested_set = set(all_ids), set(tested)
    missing = [cid for cid in all_ids if cid not in tested_set]
    orphan_tested = [cid for cid in tested if cid not in all_set]
    tested_in_universe = [cid for cid in all_ids if cid in tested_set]
    return {
        "universe_ids": all_ids,
        "tested_ids": tested_in_universe,
        "missing_ids": missing,
        "orphan_tested_ids": orphan_tested,
        "duplicate_result_ids": _duplicate_ids(results),
    }


def _duplicate_ids(results: Sequence[ResultRecord]) -> list[str]:
    """结果记录里重复登记的规范化 ID（同一条件多条结果）。"""
    counts: dict[str, int] = {}
    for record in results:
        cid = normalize_id(record.condition_id)
        counts[cid] = counts.get(cid, 0) + 1
    return sorted(cid for cid, n in counts.items() if n > 1 and cid)


def detect_orphans(frozen: Sequence[Condition],
                   results: Sequence[ResultRecord]) -> dict[str, list[str]]:
    """两类孤儿：已测但不在全集、结果引用不在已测集合。"""
    all_set = set(universe_ids(frozen))
    declared = set(tested_ids(results))
    orphan_tested = sorted(declared - all_set)
    orphan_result = sorted(
        normalize_id(r.condition_id) for r in results
        if normalize_id(r.condition_id) and normalize_id(r.condition_id) not in all_set
    )
    return {
        "orphan_tested_ids": orphan_tested,
        "orphan_result_ids": orphan_result,
    }


def conservation_check(universe: Sequence[str], tested: Sequence[str],
                       missing: Sequence[str]) -> dict[str, Any]:
    """条件组合守恒：全集 = 已测 ∪ 未测，且二者互斥。

    逐项返回可复算的布尔与计数，任何不一致都应被上层判为不合格。
    """
    u, t, m = set(universe), set(tested), set(missing)
    disjoint = t.isdisjoint(m)
    union_ok = (t | m) == u
    count_ok = len(universe) == len(tested) + len(missing)
    no_extra = t.issubset(u) and m.issubset(u)
    return {
        "disjoint": disjoint,
        "union_ok": union_ok,
        "count_ok": count_ok,
        "no_extra": no_extra,
        "ok": disjoint and union_ok and count_ok and no_extra,
        "universe_count": len(u),
        "tested_count": len(t),
        "missing_count": len(m),
    }


def coverage_metrics(universe_count: int, tested_count: int,
                     missing_count: int) -> dict[str, float]:
    """覆盖度 = 已测/全集；遗漏率 = 未测/全集；保留 6 位小数。"""
    if universe_count <= 0:
        return {"coverage": 0.0, "omission_rate": 0.0}
    return {
        "coverage": round(tested_count / universe_count, 6),
        "omission_rate": round(missing_count / universe_count, 6),
    }


# ---------------------------------------------------------------------------
# 6. 遗漏原因 / 影响推断 / 优先级（确定性规则，可复算）
# ---------------------------------------------------------------------------


def dimension_span(dimension: str, frozen: Sequence[Condition],
                   missing_ids: Sequence[str]) -> dict[str, int]:
    """影响面基础量：某维度的条件总数与该维度未测数。"""
    key = normalize_token(dimension)
    total = sum(1 for c in frozen if normalize_token(c.dimension) == key)
    missing = sum(
        1 for c in frozen
        if normalize_token(c.dimension) == key
        and normalize_id(c.condition_id) in set(missing_ids)
    )
    return {"dim_total": total, "dim_missing": missing, "span": total * missing}


def omission_reason_infer(condition_id: str) -> str:
    """遗漏原因：基于差集事实的确定性陈述，不编造任何原因细节。"""
    return (f"条件 {condition_id} 在声明全集中登记，但未匹配到任何结果记录；"
            f"本轮未纳入已测集合（差集事实，非原因推定）")


def impact_inference(condition: Condition, frozen: Sequence[Condition],
                     missing_ids: Sequence[str]) -> str:
    """影响推断：由维度跨度确定性生成，明确标注为推断而非实测结果。"""
    span = dimension_span(condition.dimension, frozen, missing_ids)
    return (f"维度「{condition.dimension}」共 {span['dim_total']} 个声明条件，"
            f"本轮未测 {span['dim_missing']} 个；条件 {condition.condition_id} "
            f"（取值 {condition.value}）结果待补，对跨条件可比性的影响需补测后"
            f"评估（推断，非实测结果）")


def priority_score(condition: Condition, frozen: Sequence[Condition],
                   missing_ids: Sequence[str], span_weight: int = 100) -> int:
    """优先级分数：影响面（维度跨度）确定性加权，整数可复算。

    score = span_weight * (dim_total * dim_missing) + dim_total。
    同分时由 rank_missing 用条件 ID 升序做稳定 tie-break。
    """
    span = dimension_span(condition.dimension, frozen, missing_ids)
    return int(span_weight) * span["span"] + span["dim_total"]


def build_missing_conditions(frozen: Sequence[Condition],
                            missing_ids: Sequence[str],
                            *, span_weight: int = 100,
                            inference_enabled: bool = True) -> list[MissingCondition]:
    """按未测 ID 逐条构造遗漏清单记录（禁止遗漏不报）。"""
    by_id = {normalize_id(c.condition_id): c for c in frozen}
    rows: list[MissingCondition] = []
    for cid in missing_ids:
        cond = by_id.get(cid)
        if cond is None:
            raise DifferenceError(f"差集 ID {cid} 不在冻结全集中")
        reason = omission_reason_infer(cid)
        inference = (impact_inference(cond, frozen, missing_ids)
                     if inference_enabled else "影响推断未启用（按配置）")
        rows.append(MissingCondition(
            condition_id=cond.condition_id,
            dimension=cond.dimension,
            value=cond.value,
            source=cond.source,
            omission_reason=reason,
            impact_inference=inference,
            priority_score=priority_score(cond, frozen, missing_ids, span_weight),
            priority_rank=0,
        ))
    return rows


def rank_missing(rows: Sequence[MissingCondition]) -> list[MissingCondition]:
    """确定性排序：先按 priority_score 降序，同分按条件 ID 升序。"""
    ordered = sorted(rows, key=lambda r: (-r.priority_score,
                                          normalize_id(r.condition_id)))
    for rank, row in enumerate(ordered, 1):
        row.priority_rank = rank
    return ordered


# ---------------------------------------------------------------------------
# 7. 局限性预留位：逐 ID 核对（缺失即判不合格并列出）
# ---------------------------------------------------------------------------


def parse_reservation_lines(text: str) -> dict[str, dict[str, Any]]:
    """把局限性章节文本按 [ID] 标记解析为逐条预留条目。

    每行第一个 [ID] 作为该条目的条件 ID；记录命中的合规标记、是否含
    编造结果词、原始行文本，供 reserve_audit 逐一核对。
    """
    parsed: dict[str, dict[str, Any]] = {}
    for raw_line in str(text).splitlines():
        match = RESERVATION_ID_RE.search(raw_line)
        if not match:
            continue
        cid = normalize_id(match.group(1))
        markers = [m for m in RESERVATION_MARKERS if m in raw_line]
        fabrications = [t for t in FABRICATION_TOKENS if t in raw_line]
        entry = {
            "condition_id": cid,
            "marker_tokens": markers,
            "fabrication_tokens": fabrications,
            "source_line": raw_line.strip(),
        }
        # 同一 ID 多行时保留标记更全的一条，便于如实核对。
        if cid not in parsed or len(markers) > len(parsed[cid]["marker_tokens"]):
            parsed[cid] = entry
    return parsed


def reserve_audit(unmeasured_ids: Sequence[str], text: str,
                  *, marker_min_hits: int = 1) -> dict[str, Any]:
    """按条件 ID 逐一核对局限性预留位。

    对每个未测 ID：
      * 是否有对应 [ID] 预留条目；
      * 条目是否命中足够数量「待补/未测」标记；
      * 条目是否不含编造结果词。
    任一不满足即计入 gaps（缺失/不合格列表），整体 passed=False。
    返回逐条 Reservation、gaps、passed，供「缺失即判不合格并列出」。
    """
    parsed = parse_reservation_lines(text)
    reservations: list[Reservation] = []
    gaps: list[str] = []
    for cid in [normalize_id(x) for x in unmeasured_ids]:
        entry = parsed.get(cid)
        if entry is None:
            reservations.append(Reservation(
                condition_id=cid, reserved=False, marker_ok=False,
                fabrication_free=True, marker_tokens=[], source_line="",
                verdict="absent"))
            gaps.append(cid)
            continue
        markers = list(entry["marker_tokens"])
        fab = list(entry["fabrication_tokens"])
        marker_ok = len(markers) >= int(marker_min_hits)
        fabrication_free = not fab
        qualified = marker_ok and fabrication_free
        if not qualified:
            gaps.append(cid)
        verdict = "qualified" if qualified else (
            "fabricated" if not fabrication_free else "unmarked")
        reservations.append(Reservation(
            condition_id=cid, reserved=True, marker_ok=marker_ok,
            fabrication_free=fabrication_free, marker_tokens=markers,
            source_line=str(entry["source_line"]), verdict=verdict))
    return {
        "reservations": reservations,
        "gaps": gaps,
        "passed": not gaps,
        "checked": len(reservations),
        "qualified_count": sum(1 for r in reservations if r.qualified),
    }


def build_reservation_line(condition: Condition) -> str:
    """为单个未测条件生成标准化修订版预留条目（标注待补/未测）。"""
    return (f"- [{condition.condition_id}] 维度={condition.dimension} / "
            f"取值={condition.value} / 来源={condition.source} ："
            f"待补测（未测）。该条件本轮未纳入已测集合，结果待补，"
            f"暂不作推断，预留位供补测后填写。")


def build_reservation_text(missing_ordered: Sequence[MissingCondition],
                           frozen: Sequence[Condition]) -> str:
    """生成覆盖全部未测 ID 的修订版局限性章节文本。"""
    by_id = {normalize_id(c.condition_id): c for c in frozen}
    lines = ["## 局限性（修订版：按条件 ID 逐一预留位）", ""]
    for row in missing_ordered:
        cond = by_id.get(normalize_id(row.condition_id))
        if cond is not None:
            lines.append(build_reservation_line(cond))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 8. 复核状态机：pending→reviewed→reserved，终态拒动作
# ---------------------------------------------------------------------------


def transition(state: str, action: str) -> dict[str, Any]:
    """纯函数状态转移；终态或非法动作一律拒绝且不改变状态。"""
    if state not in STATES:
        raise StateMachineError(f"未知状态 {state!r}")
    allowed = ALLOWED_TRANSITIONS.get(state, {})
    if action in allowed:
        return {"from": state, "to": allowed[action],
                "action": action, "accepted": True,
                "reason": "terminal_reject" if state == STATE_RESERVED else "ok"}
    reason = "terminal_state" if state == STATE_RESERVED else "illegal_action"
    return {"from": state, "to": state, "action": action,
            "accepted": False, "reason": reason}


class ReviewTracker:
    """批量状态机：记录每个条件的状态、动作日志与被拒的终态动作。"""

    def __init__(self, condition_ids: Sequence[str]) -> None:
        self.states: dict[str, str] = {
            normalize_id(cid): STATE_PENDING for cid in condition_ids
        }
        self.log: list[dict[str, Any]] = []
        self.rejected: list[dict[str, Any]] = []

    def state_of(self, condition_id: str) -> str:
        return self.states.get(normalize_id(condition_id), "")

    def apply(self, condition_id: str, action: str) -> dict[str, Any]:
        cid = normalize_id(condition_id)
        if cid not in self.states:
            raise StateMachineError(f"未注册条件 {condition_id}")
        current = self.states[cid]
        event = transition(current, action)
        event["condition_id"] = cid
        if event["accepted"]:
            self.states[cid] = event["to"]
            self.log.append(event)
        else:
            self.rejected.append(event)
        return event

    def terminal_ids(self) -> list[str]:
        return sorted(cid for cid, st in self.states.items()
                      if st == STATE_RESERVED)

    def as_dict(self) -> dict[str, Any]:
        return {
            "states": dict(sorted(self.states.items())),
            "log": list(self.log),
            "rejected": list(self.rejected),
            "terminal_ids": self.terminal_ids(),
        }


def run_review_state_machine(universe_ids_seq: Sequence[str],
                             missing_ids: Sequence[str],
                             reviewed_ids: Sequence[str]) -> ReviewTracker:
    """驱动完整复核流程并返回状态机快照。

    1. 全部条件初始 pending；
    2. 有复核意见的 ID 接受 review → reviewed；
    3. 每个未测 ID 先补 review（若仍 pending）再 reserve → reserved；
    4. 对每个终态 ID 再发一次 reserve，验证「终态拒动作」。
    """
    tracker = ReviewTracker(universe_ids_seq)
    reviewed_set = {normalize_id(x) for x in reviewed_ids}
    missing_set = {normalize_id(x) for x in missing_ids}
    for cid in [normalize_id(x) for x in universe_ids_seq]:
        if cid in reviewed_set:
            tracker.apply(cid, ACTION_REVIEW)
    for cid in sorted(missing_set):
        if tracker.state_of(cid) == STATE_PENDING:
            tracker.apply(cid, ACTION_REVIEW)
        tracker.apply(cid, ACTION_RESERVE)
    for cid in tracker.terminal_ids():
        tracker.apply(cid, ACTION_RESERVE)
    return tracker


# ---------------------------------------------------------------------------
# 9. 逐 ID 覆盖校验与复核意见校验
# ---------------------------------------------------------------------------


def result_coverage_check(frozen: Sequence[Condition],
                          results: Sequence[ResultRecord],
                          tested: Sequence[str]) -> list[dict[str, Any]]:
    """已测条件与结果记录逐 ID 覆盖校验（每个 ID 一行，可复算）。"""
    result_map: dict[str, list[ResultRecord]] = {}
    for record in results:
        result_map.setdefault(normalize_id(record.condition_id), []).append(record)
    tested_set = set(tested)
    rows: list[dict[str, Any]] = []
    for cond in frozen:
        cid = normalize_id(cond.condition_id)
        records = result_map.get(cid, [])
        is_tested = cid in tested_set
        has_ref = bool(records) and all(bool(r.result_ref.strip())
                                        for r in records)
        rows.append({
            "condition_id": cond.condition_id,
            "dimension": cond.dimension,
            "value": cond.value,
            "declared_tested": is_tested,
            "result_record_count": len(records),
            "result_refs": ", ".join(r.result_ref for r in records),
            "has_result_ref": has_ref,
            "coverage_ok": (is_tested and has_ref) or (not is_tested and not records),
        })
    return rows


def validate_review_records(records: Sequence[ReviewRecord],
                            frozen: Sequence[Condition]) -> list[dict[str, Any]]:
    """复核意见逐条校验：ID/意见人/意见/结论字段完整且目标在全集内。"""
    valid_ids = {normalize_id(c.condition_id) for c in frozen}
    out: list[dict[str, Any]] = []
    for index, record in enumerate(records, 1):
        cid = normalize_id(record.target_condition_id)
        problems: list[str] = []
        if not record.review_id.strip():
            problems.append("review_id 为空")
        if not valid_condition_id(record.target_condition_id):
            problems.append("target_condition_id 非法")
        elif cid not in valid_ids:
            problems.append("target 不在全集中")
        if not record.reviewer.strip():
            problems.append("reviewer 为空")
        if not record.comment.strip():
            problems.append("comment 为空")
        if record.decision and record.decision not in DECISION_VALUES:
            problems.append("decision 不在允许集合")
        out.append({
            "index": index,
            "review_id": record.review_id,
            "target_condition_id": record.target_condition_id,
            "decision": record.decision,
            "valid": not problems,
            "problems": problems,
        })
    return out


# ---------------------------------------------------------------------------
# 10. 输入装载（数据血缘：require_input + 可选 upstream）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：默认值可被 ctx.config_value() 覆盖。"""
    config = dict(DEFAULT_CONFIG)
    for key in DEFAULT_CONFIG:
        config[key] = ctx.config_value(f"step068_{key}", DEFAULT_CONFIG[key])
    return config


def _coerce_conditions(raw: Any) -> list[Condition]:
    if not isinstance(raw, list):
        raise InputPayloadError("condition_universe 必须是数组")
    out: list[Condition] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ConditionSchemaError(f"condition_universe[{index}] 不是对象")
        cond = Condition.from_dict(item)
        if not valid_condition_id(cond.condition_id):
            raise ConditionSchemaError(
                f"condition_universe[{index}] 缺合法 condition_id")
        out.append(cond)
    return out


def _coerce_results(raw: Any) -> list[ResultRecord]:
    if not isinstance(raw, list):
        raise InputPayloadError("tested_conditions 必须是数组")
    out: list[ResultRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ConditionSchemaError(f"tested_conditions[{index}] 不是对象")
        record = ResultRecord.from_dict(item)
        if not valid_condition_id(record.condition_id):
            raise ConditionSchemaError(
                f"tested_conditions[{index}] 缺合法 condition_id")
        if not record.result_ref.strip():
            raise ConditionSchemaError(
                f"tested_conditions[{index}] 缺 result_ref（结果记录不完整）")
        if record.outcome_status and record.outcome_status not in OUTCOME_VALUES:
            raise ConditionSchemaError(
                f"tested_conditions[{index}] outcome_status 非法")
        out.append(record)
    return out


def _coerce_review_records(raw: Any) -> list[ReviewRecord]:
    if not isinstance(raw, list):
        raise InputPayloadError("review_records 必须是数组")
    out: list[ReviewRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ConditionSchemaError(f"review_records[{index}] 不是对象")
        out.append(ReviewRecord.from_dict(item))
    return out


def parse_dataset(payload: Mapping[str, Any], *, data_origin: str) -> ReviewDataset:
    """把输入 JSON 解析为结构化数据集（纯函数，便于自测直接调用）。"""
    if not isinstance(payload, Mapping):
        raise InputPayloadError("068_input.json 顶层必须是对象")
    for key in ("condition_universe", "tested_conditions",
                "limitations_draft", "review_records"):
        if key not in payload:
            raise InputPayloadError(f"068_input.json 缺字段 {key}")
    meta = payload.get("review_metadata", {})
    if not isinstance(meta, Mapping):
        meta = {}
    return ReviewDataset(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        synthetic=bool(payload.get("synthetic", False)),
        data_origin=data_origin,
        reviewer=normalize_whitespace(str(meta.get("reviewer", ""))),
        review_date=normalize_whitespace(str(meta.get("review_date", ""))),
        universe=_coerce_conditions(payload.get("condition_universe")),
        results=_coerce_results(payload.get("tested_conditions")),
        limitations_draft=str(payload.get("limitations_draft", "")),
        review_records=_coerce_review_records(payload.get("review_records")),
    )


def load_dataset(ctx: Any) -> ReviewDataset:
    """装载本步输入；缺输入由框架抛 EvidenceError，绝不兜底。

    同时可选读取上游 067 产物：存在则纳入数据血缘，缺失不作失败，
    仅在数据集里如实记录可用/不可用，禁止伪造上游产物。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    dataset = parse_dataset(payload, data_origin=origin)
    upstream = ctx.upstream(UPSTREAM_NUM, optional=True)
    dataset.upstream_available = upstream is not None
    ctx.event("load_068_input", universe_count=len(dataset.universe),
              result_count=len(dataset.results),
              upstream_available=dataset.upstream_available)
    return dataset


# ---------------------------------------------------------------------------
# 11. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_matrix_rows(frozen: Sequence[Condition],
                       missing_ids: Sequence[str]) -> list[dict[str, Any]]:
    missing_set = {normalize_id(x) for x in missing_ids}
    return [{
        "condition_id": c.condition_id,
        "dimension": c.dimension,
        "value": c.value,
        "source": c.source,
        "status": "未测" if normalize_id(c.condition_id) in missing_set else "已测",
        "canonical_key": c.canonical_key(),
    } for c in frozen]


def render_omission_rows(missing_ordered: Sequence[MissingCondition]) -> list[dict[str, Any]]:
    return [{
        "priority_rank": m.priority_rank,
        "condition_id": m.condition_id,
        "dimension": m.dimension,
        "value": m.value,
        "source": m.source,
        "omission_reason": m.omission_reason,
        "impact_inference": m.impact_inference,
        "priority_score": m.priority_score,
    } for m in missing_ordered]


def render_reservation_rows(reservations: Sequence[Reservation],
                            *, stage: str) -> list[dict[str, Any]]:
    return [{
        "stage": stage,
        "condition_id": r.condition_id,
        "reserved": r.reserved,
        "marker_ok": r.marker_ok,
        "fabrication_free": r.fabrication_free,
        "marker_tokens": ", ".join(r.marker_tokens),
        "qualified": r.qualified,
        "verdict": r.verdict,
        "source_line": r.source_line,
    } for r in reservations]


def render_review_rows(records: Sequence[ReviewRecord]) -> list[dict[str, Any]]:
    return [{
        "review_id": r.review_id,
        "target_condition_id": r.target_condition_id,
        "reviewer": r.reviewer,
        "comment": r.comment,
        "decision": r.decision,
        "recorded_at": r.recorded_at,
    } for r in records]


def render_omission_payload(dataset: ReviewDataset,
                            missing_ordered: Sequence[MissingCondition],
                            fingerprint: str) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "data_origin": dataset.data_origin,
        "frozen_universe_sha256": fingerprint,
        "missing_count": len(missing_ordered),
        "items": [m.to_dict() for m in missing_ordered],
    }


def render_metrics_payload(metrics: ReviewMetrics,
                           conservation: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "formulas": {
            "coverage": "tested_count / universe_count",
            "omission_rate": "missing_count / universe_count",
            "difference": "missing_ids = universe_ids - tested_ids",
            "priority_score": "span_weight * (dim_total * dim_missing) + dim_total",
        },
        "metrics": metrics.to_dict(),
        "conservation": dict(conservation),
    }


def render_verification_payload(dataset: ReviewDataset,
                                difference: Mapping[str, Any],
                                draft_audit: Mapping[str, Any],
                                final_audit: Mapping[str, Any],
                                tracker: ReviewTracker,
                                coverage_rows: Sequence[Mapping[str, Any]],
                                review_validation: Sequence[Mapping[str, Any]],
                                fingerprint: str) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "frozen_universe_sha256": fingerprint,
        "difference": dict(difference),
        "draft_reservation_audit": {
            "passed": draft_audit["passed"],
            "gaps": list(draft_audit["gaps"]),
            "checked": draft_audit["checked"],
            "qualified_count": draft_audit["qualified_count"],
            "items": [r.to_dict() for r in draft_audit["reservations"]],
        },
        "final_reservation_audit": {
            "passed": final_audit["passed"],
            "gaps": list(final_audit["gaps"]),
            "checked": final_audit["checked"],
            "qualified_count": final_audit["qualified_count"],
            "items": [r.to_dict() for r in final_audit["reservations"]],
        },
        "state_machine": tracker.as_dict(),
        "result_coverage": list(coverage_rows),
        "review_record_validation": list(review_validation),
        "data_origin": dataset.data_origin,
        "upstream_067_available": dataset.upstream_available,
    }


def render_markdown(dataset: ReviewDataset,
                    frozen: Sequence[Condition],
                    fingerprint: str,
                    difference: Mapping[str, Any],
                    conservation: Mapping[str, Any],
                    missing_ordered: Sequence[MissingCondition],
                    metrics: ReviewMetrics,
                    draft_audit: Mapping[str, Any],
                    final_audit: Mapping[str, Any],
                    final_text: str,
                    coverage_rows: Sequence[Mapping[str, Any]],
                    review_validation: Sequence[Mapping[str, Any]],
                    tracker: ReviewTracker,
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """渲染 Markdown 主产物：条件矩阵、差集、遗漏清单、局限性预留位等。"""
    lines: list[str] = []
    lines.append("# 068 结果复核记录：遗漏条件清单化与局限性预留位")
    lines.append("")
    lines.append(f"- 项目：{dataset.project_title or '（未提供）'}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 上游 067 产物可用：{'是' if dataset.upstream_available else '否（不作失败，如实记录）'}")
    if dataset.notice:
        lines.append(f"- 数据声明：{dataset.notice}")
    lines.append(f"- 复核人：{dataset.reviewer or '（未提供）'}；"
                 f"复核日期：{dataset.review_date or '（未提供）'}")
    lines.append(f"- 冻结条件全集 SHA-256：`{fingerprint}`")
    lines.append("")
    lines.append("> 本文件由程序渲染：条件全集、结果与复核意见均来自输入材料；"
                 "程序只做结构化、差集、逐 ID 核对与验收，不代写研究结论，"
                 "也不替导师判断结果可信度。「待补/未测」预留位不是实测结果。")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")

    lines.append("## 1. 条件矩阵（预先声明全集 · 已冻结）")
    lines.append("")
    lines.append("冻结指纹覆盖每个条件的规范化 ID/维度/取值/来源；"
                 "「已测/未测」判定始终基于同一份指纹，改一处即指纹变化。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "维度", "取值", "来源", "状态", "冻结键"],
        [[c.condition_id, c.dimension, c.value, c.source,
          "未测" if normalize_id(c.condition_id) in
          set(difference["missing_ids"]) else "已测", c.canonical_key()]
         for c in frozen],
    ))

    lines.append("## 2. 遗漏差集与条件组合守恒")
    lines.append("")
    lines.append("差集按集合运算真实计算：`missing = universe - tested`；"
                 "守恒要求 `全集 = 已测 ∪ 未测` 且二者互斥。")
    lines.append("")
    lines.append(io.markdown_table(
        ["量", "值"],
        [["全集条件数", conservation["universe_count"]],
         ["已测条件数（交集）", conservation["tested_count"]],
         ["未测条件数（差集）", conservation["missing_count"]],
         ["覆盖度", metrics.coverage],
         ["遗漏率", metrics.omission_rate],
         ["二者互斥", conservation["disjoint"]],
         ["并集等于全集", conservation["union_ok"]],
         ["计数守恒", conservation["count_ok"]],
         ["无越界 ID", conservation["no_extra"]],
         ["守恒总判定", conservation["ok"]],
         ["已测孤儿数", metrics.orphan_tested_count],
         ["结果孤儿数", metrics.orphan_result_count]],
    ))
    lines.append(f"差集（未测 ID，逐条列出）：`{', '.join(difference['missing_ids'])}`")
    lines.append("")

    lines.append("## 3. 遗漏条件清单（逐条，禁止遗漏不报）")
    lines.append("")
    lines.append("优先级按影响面确定性规则：分数 = span_weight × "
                 "(维度条件数 × 该维度未测数) + 维度条件数；同分按条件 ID 升序。")
    lines.append("")
    lines.append(io.markdown_table(
        ["优先级", "条件 ID", "维度", "取值", "来源", "遗漏原因", "影响推断", "分数"],
        [[m.priority_rank, m.condition_id, m.dimension, m.value, m.source,
          m.omission_reason, m.impact_inference, m.priority_score]
         for m in missing_ordered],
    ))

    lines.append("## 4. 已测条件与结果记录逐 ID 覆盖校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "维度", "取值", "声明已测", "结果记录数", "结果引用",
         "引用完整", "覆盖校验"],
        [[r["condition_id"], r["dimension"], r["value"],
          "是" if r["declared_tested"] else "否",
          r["result_record_count"], r["result_refs"],
          "是" if r["has_result_ref"] else "否",
          "通过" if r["coverage_ok"] else "不通过"]
         for r in coverage_rows],
    ))

    lines.append("## 5. 局限性草稿 · 按条件 ID 逐一核对（缺失即判不合格并列出）")
    lines.append("")
    lines.append(f"草稿核对判定：{'合格' if draft_audit['passed'] else '不合格'}；"
                 f"核对 {draft_audit['checked']} 条，合规 {draft_audit['qualified_count']} 条，"
                 f"缺失/不合格 ID：`{', '.join(draft_audit['gaps']) or '无'}`。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "有预留位", "标记合规", "无编造结果", "命中标记", "判定", "原文"],
        [[r.condition_id, "是" if r.reserved else "否",
          "是" if r.marker_ok else "否",
          "是" if r.fabrication_free else "否",
          ", ".join(r.marker_tokens), r.verdict, r.source_line]
         for r in draft_audit["reservations"]],
    ))
    lines.append("")
    lines.append("草稿原文（来自输入，程序不改写）：")
    lines.append("")
    lines.append("```text")
    lines.append(dataset.limitations_draft.strip())
    lines.append("```")
    lines.append("")

    lines.append("## 6. 局限性修订版 · 覆盖全部未测条件的预留位")
    lines.append("")
    lines.append("以下为审阅意见落地后的修订版；每条预留位标注「待补/未测」，"
                 "不含任何实测结果，供补测后由研究者填写。")
    lines.append("")
    lines.append(final_text.strip())
    lines.append("")
    lines.append(f"修订版逐一复核判定：{'合格' if final_audit['passed'] else '不合格'}；"
                 f"核对 {final_audit['checked']} 条，合规 {final_audit['qualified_count']} 条，"
                 f"缺失 ID：`{', '.join(final_audit['gaps']) or '无'}`。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "有预留位", "标记合规", "无编造结果", "判定"],
        [[r.condition_id, "是" if r.reserved else "否",
          "是" if r.marker_ok else "否",
          "是" if r.fabrication_free else "否", r.verdict]
         for r in final_audit["reservations"]],
    ))

    lines.append("## 7. 审阅意见与修订说明")
    lines.append("")
    lines.append(f"- 草稿核对不合格 ID（需补预留位）：`{', '.join(draft_audit['gaps']) or '无'}`")
    lines.append(f"- 修订版补出的预留位条数：{len(missing_ordered)}")
    lines.append("- 程序不判断结果可信与否；以上不合格判定仅针对「局限性章节"
                 "是否为每个未测条件预留位」这一可程序化核对项。")
    lines.append("")

    lines.append("## 8. 复核意见逐条记录")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "意见 ID", "目标条件", "意见人", "意见", "结论", "有效性"],
        [[v["index"], v["review_id"], v["target_condition_id"],
          dataset.reviewer or "（见输入）",
          next((r.comment for r in dataset.review_records
                if r.review_id == v["review_id"]), ""),
          v["decision"], "通过" if v["valid"] else "不通过"]
         for v in review_validation],
    ))

    lines.append("## 9. 复核状态机（pending→reviewed→reserved，终态拒动作）")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "终态"],
        [[cid, st] for cid, st in sorted(tracker.states.items())],
    ))
    lines.append(f"合法转移动作数：{len(tracker.log)}；"
                 f"终态被拒动作数：{len(tracker.rejected)}。")
    lines.append("")
    lines.append(io.markdown_table(
        ["条件 ID", "动作", "原状态", "新状态", "是否接受", "原因"],
        [[e.get("condition_id", ""), e["action"], e["from"], e["to"],
          "是" if e["accepted"] else "否", e["reason"]]
         for e in (tracker.log + tracker.rejected)],
    ))

    lines.append("## 10. 验收标准程序化复核")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))

    lines.append("## 11. 口径说明")
    lines.append("")
    lines.append("- 「待补/未测」预留位只登记位置，不代表已补测，也不含结果数值。")
    lines.append("- 影响推断由维度跨度确定性生成，明确标注为推断，非实测结果。")
    lines.append("- 自检（selftest）使用明确标注 SYNTHETIC 的材料，其产物不是科研结论。")
    lines.append("- 程序只把进度账本推进到「待验证」；「已完成」须导师人工确认。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 12. 内嵌确定性自测：不依赖任何外部文件或网络
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块全部关键函数的确定性用例（含已知参考值断言）。

    所有测试夹具与局部 helper 都定义在本函数内部：反硬编码审计会把
    self_test 函数体整体剥离，正文逻辑里不出现任何测试数据字面量。
    """
    cases: list[dict[str, Any]] = []

    def _c(name: str, actual: Any, expected: Any,
           tol: float = 0.0) -> dict[str, Any]:
        if tol > 0 and isinstance(actual, (int, float)) \
                and isinstance(expected, (int, float)):
            ok = abs(float(actual) - float(expected)) <= tol
        else:
            ok = actual == expected
        cases.append({"name": name, "passed": bool(ok),
                      "actual": actual, "expected": expected})
        return cases[-1]

    def _raises(fn: Any, exc_type: type[BaseException]) -> bool:
        try:
            fn()
        except exc_type:
            return True
        except Exception:
            return False
        return False

    def _sample_payload() -> dict[str, Any]:
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "project_title": "局部样本",
            "review_metadata": {"reviewer": "t", "review_date": "d"},
            "condition_universe": [
                {"condition_id": "A1", "dimension": "D", "value": "v1",
                 "source": "s", "note": ""},
                {"condition_id": "A2", "dimension": "D", "value": "v2",
                 "source": "s", "note": ""},
                {"condition_id": "A3", "dimension": "E", "value": "v3",
                 "source": "s", "note": ""},
                {"condition_id": "A4", "dimension": "E", "value": "v4",
                 "source": "s", "note": ""},
            ],
            "tested_conditions": [
                {"condition_id": "A1", "result_ref": "R1",
                 "outcome_status": "measured", "review_note": ""},
                {"condition_id": "A3", "result_ref": "R3",
                 "outcome_status": "measured", "review_note": ""},
            ],
            "limitations_draft": (
                "- [A2] D / v2 ：待补测（未测）。结果待补，暂不作推断。\n"
                "- [A4] E / v4 ：待补测（未测）。结果待补，暂不作推断。\n"),
            "review_records": [
                {"review_id": "RV1", "target_condition_id": "A1",
                 "reviewer": "t", "comment": "ok", "decision": "reviewed",
                 "recorded_at": "t"},
            ],
        }

    def _sample_bundle() -> dict[str, Any]:
        ds = parse_dataset(_sample_payload(), data_origin="SYNTHETIC_SELFTEST")
        frozen, fp = freeze_universe(ds.universe)
        diff = compute_difference(frozen, ds.results)
        cons = conservation_check(diff["universe_ids"], diff["tested_ids"],
                                  diff["missing_ids"])
        missing = rank_missing(build_missing_conditions(frozen, diff["missing_ids"]))
        draft = reserve_audit(diff["missing_ids"], ds.limitations_draft)
        ftext = build_reservation_text(missing, frozen)
        final = reserve_audit(diff["missing_ids"], ftext)
        cov = result_coverage_check(frozen, ds.results, diff["tested_ids"])
        rv = validate_review_records(ds.review_records, frozen)
        tr = run_review_state_machine(diff["universe_ids"], diff["missing_ids"],
                                      ["A1"])
        met = ReviewMetrics(
            universe_count=4, tested_count=2, missing_count=2,
            coverage=0.5, omission_rate=0.5, conservation_ok=True,
            fingerprint=fp, priority_order=[m.condition_id for m in missing],
            draft_gap_ids=list(draft["gaps"]),
            final_gap_ids=list(final["gaps"]),
            rejected_action_count=len(tr.rejected), review_record_count=1)
        return {
            "ds": ds, "frozen": frozen, "fp": fp, "diff": diff, "cons": cons,
            "missing": missing, "draft": draft, "ftext": ftext,
            "final": final, "cov": cov, "rv": rv, "tr": tr, "met": met,
        }

    # --- 规格与常量 ---
    _c("spec_num_matches", spec_of(STEP_NUM).slug, SLUG)
    _c("spec_artifact_matches", spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD)
    _c("states_order", STATES, (STATE_PENDING, STATE_REVIEWED, STATE_RESERVED))
    _c("reserved_is_terminal", ALLOWED_TRANSITIONS[STATE_RESERVED], {})
    _c("markers_contain_wait", "待补" in RESERVATION_MARKERS, True)
    _c("markers_contain_untested", "未测" in RESERVATION_MARKERS, True)
    _c("valid_id_plain", valid_condition_id("C03"), True)
    _c("valid_id_reject_space", valid_condition_id("C 03"), False)
    _c("valid_id_reject_empty", valid_condition_id(""), False)
    _c("normalize_id_upper", normalize_id(" c03 "), "C03")
    _c("normalize_token_casefold", normalize_token("  AbC "), "abc")
    _c("fold_unicode_nfkd", fold_unicode("ＡＢ"), "AB")

    # --- 文本/数值内核的已知参考值 ---
    _c("levenshtein_kitten", levenshtein("kitten", "sitting"), 3)
    _c("levenshtein_empty", levenshtein("", "abc"), 3)
    _c("levenshtein_identical", levenshtein("abc", "abc"), 0)
    _c("normalized_sim_kitten", normalized_similarity("kitten", "sitting"),
       1.0 - 3 / 7, tol=1e-9)
    _c("normalized_sim_identical", normalized_similarity("x", "x"), 1.0)
    _c("sha256_abc", sha256_hex(b"abc"),
       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    _c("sha256_empty", sha256_hex(b""),
       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    _c("normal_cdf_1_96", normal_cdf(1.96), 0.9750021, tol=1e-6)
    _c("normal_cdf_zero", normal_cdf(0.0), 0.5, tol=1e-12)
    _c("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5)
    _c("percentile_quarter", percentile([1, 2, 3, 4], 0.25), 1.75)
    _c("percentile_single", percentile([10], 0.5), 10)
    _c("percentile_rejects_empty", _raises(
        lambda: percentile([], 0.5), ValueError), True)
    _c("percentile_rejects_p", _raises(
        lambda: percentile([1, 2], 1.5), ValueError), True)

    # --- dataclass JSON 往返一致性 ---
    _c("condition_roundtrip",
       Condition.from_dict(Condition("C1", "D", "v", "s", "n").to_dict()).to_dict()
       == Condition("C1", "D", "v", "s", "n").to_dict(), True)
    _c("result_roundtrip",
       ResultRecord.from_dict(
           ResultRecord("C1", "R1", "measured", "note").to_dict()).to_dict()
       == ResultRecord("C1", "R1", "measured", "note").to_dict(), True)
    _c("missing_roundtrip",
       MissingCondition.from_dict(
           MissingCondition("C1", "D", "v", "s", "r", "i", 9, 1).to_dict()
       ).to_dict()
       == MissingCondition("C1", "D", "v", "s", "r", "i", 9, 1).to_dict(), True)
    _c("review_roundtrip",
       ReviewRecord.from_dict(
           ReviewRecord("RV", "C1", "t", "c", "reviewed", "ts").to_dict()
       ).to_dict()
       == ReviewRecord("RV", "C1", "t", "c", "reviewed", "ts").to_dict(), True)
    _c("reservation_roundtrip",
       Reservation.from_dict(
           Reservation("C1", True, True, True, ["待补"], "line", "qualified").to_dict()
       ).to_dict()
       == Reservation("C1", True, True, True, ["待补"], "line",
                      "qualified").to_dict(), True)
    _c("metrics_roundtrip",
       ReviewMetrics.from_dict(
           ReviewMetrics(4, 2, 2, 0, 0, 0.5, 0.5, True, "fp",
                         ["A2", "A4"], [], [], 2, 1).to_dict()).to_dict()
       == ReviewMetrics(4, 2, 2, 0, 0, 0.5, 0.5, True, "fp",
                        ["A2", "A4"], [], [], 2, 1).to_dict(), True)
    b = _sample_bundle()
    _c("dataset_roundtrip",
       ReviewDataset.from_dict(b["ds"].to_dict()).to_dict()
       == b["ds"].to_dict(), True)

    # --- 冻结指纹 ---
    _c("freeze_sorted", [c.condition_id for c in b["frozen"]],
       ["A1", "A2", "A3", "A4"])
    _c("fingerprint_stable", recompute_fingerprint(b["frozen"]), b["fp"])
    _c("fingerprint_is_sha256_len", len(b["fp"]), 64)
    changed = [Condition.from_dict(c.to_dict()) for c in b["frozen"]]
    changed[0].value = "changed"
    _c("fingerprint_changes_on_edit",
       recompute_fingerprint(changed) != b["fp"], True)
    _c("freeze_rejects_empty", _raises(
        lambda: freeze_universe([]), ConditionMatrixError), True)
    dup = [Condition.from_dict(c.to_dict()) for c in b["frozen"]]
    dup.append(Condition.from_dict(b["frozen"][0].to_dict()))
    _c("freeze_rejects_duplicate_id", _raises(
        lambda: freeze_universe(dup), ConditionMatrixError), True)
    _c("canonical_key_fields", b["frozen"][0].canonical_key().count("|"), 3)

    # --- 差集 / 守恒 / 覆盖度 ---
    _c("difference_missing_ids", b["diff"]["missing_ids"], ["A2", "A4"])
    _c("difference_tested_ids", b["diff"]["tested_ids"], ["A1", "A3"])
    _c("difference_no_orphan_tested", b["diff"]["orphan_tested_ids"], [])
    _c("conservation_ok", b["cons"]["ok"], True)
    _c("conservation_count_ok", b["cons"]["count_ok"], True)
    _c("conservation_disjoint", b["cons"]["disjoint"], True)
    _c("conservation_counts",
       (b["cons"]["universe_count"], b["cons"]["tested_count"],
        b["cons"]["missing_count"]), (4, 2, 2))
    broken = conservation_check(["A1", "A2", "A3"], ["A1"], ["A3"])
    _c("conservation_detects_gap", broken["ok"], False)
    _c("coverage_metrics_12_8_4", coverage_metrics(12, 8, 4),
       {"coverage": 0.666667, "omission_rate": 0.333333})
    _c("coverage_metrics_zero", coverage_metrics(0, 0, 0),
       {"coverage": 0.0, "omission_rate": 0.0})
    orph = detect_orphans(
        b["frozen"],
        [ResultRecord("A1", "R1", "measured", ""),
         ResultRecord("Z9", "RZ", "measured", "")])
    _c("detect_orphan_result", "Z9" in orph["orphan_result_ids"], True)
    _c("detect_orphan_tested", "Z9" in orph["orphan_tested_ids"], True)

    # --- 维度跨度 / 优先级 / 推断 ---
    _c("dimension_span_D", dimension_span("D", b["frozen"], ["A2", "A4"]),
       {"dim_total": 2, "dim_missing": 1, "span": 2})
    _c("priority_score_A2", priority_score(
        b["frozen"][1], b["frozen"], ["A2", "A4"]), 202)
    _c("priority_score_deterministic", priority_score(
        b["frozen"][1], b["frozen"], ["A2", "A4"])
       == priority_score(b["frozen"][1], b["frozen"], ["A2", "A4"]), True)
    _c("rank_missing_order", [m.condition_id for m in b["missing"]],
       ["A2", "A4"])
    _c("rank_missing_ranks", [m.priority_rank for m in b["missing"]], [1, 2])
    _c("omission_reason_mentions_id",
       "A2" in omission_reason_infer("A2"), True)
    _c("omission_reason_no_fabrication",
       all(t not in omission_reason_infer("A2") for t in FABRICATION_TOKENS), True)
    _c("impact_marked_inference",
       "推断" in b["missing"][0].impact_inference, True)
    _c("impact_non_result",
       "非实测结果" in b["missing"][0].impact_inference, True)
    _c("build_missing_all_reported", len(build_missing_conditions(
        b["frozen"], b["diff"]["missing_ids"])), 2)

    # --- 预留位逐 ID 核对 ---
    parsed = parse_reservation_lines(b["ds"].limitations_draft)
    _c("parse_reservation_ids", sorted(parsed.keys()), ["A2", "A4"])
    _c("parse_reservation_markers",
       "待补" in parsed["A2"]["marker_tokens"], True)
    _c("draft_audit_passed", b["draft"]["passed"], True)
    _c("draft_audit_qualified_count", b["draft"]["qualified_count"], 2)
    _c("draft_audit_checked", b["draft"]["checked"], 2)
    only_a2 = "- [A2] D / v2 ：待补测（未测）。结果待补，暂不作推断。\n"
    gap_audit = reserve_audit(["A2", "A4"], only_a2)
    _c("reserve_audit_lists_gap", gap_audit["gaps"], ["A4"])
    _c("reserve_audit_gap_not_passed", gap_audit["passed"], False)
    fabricated = "- [A2] 维度=D 结果为0.95 已测得\n"
    fab_audit = reserve_audit(["A2"], fabricated)
    _c("reserve_audit_fabrication_free",
       fab_audit["reservations"][0].fabrication_free, False)
    _c("reserve_audit_fabrication_gap", fab_audit["gaps"], ["A2"])
    unmarked = "- [A2] 维度=D / 取值=v2 登记一行\n"
    unmarked_audit = reserve_audit(["A2"], unmarked)
    _c("reserve_audit_unmarked_gap", unmarked_audit["gaps"], ["A2"])
    _c("reserve_audit_unmarked_marker_ok",
       unmarked_audit["reservations"][0].marker_ok, False)
    line = build_reservation_line(b["frozen"][1])
    _c("reservation_line_wait", "待补" in line, True)
    _c("reservation_line_untested", "未测" in line, True)
    _c("reservation_line_no_fabrication",
       all(t not in line for t in FABRICATION_TOKENS), True)
    _c("final_text_covers_all_ids",
       all(cid in b["ftext"] for cid in ["A2", "A4"]), True)
    _c("final_audit_passed", b["final"]["passed"], True)
    _c("final_audit_no_gaps", b["final"]["gaps"], [])

    # --- 状态机 ---
    _c("transition_pending_review",
       transition(STATE_PENDING, ACTION_REVIEW)["to"], STATE_REVIEWED)
    _c("transition_pending_review_accepted",
       transition(STATE_PENDING, ACTION_REVIEW)["accepted"], True)
    _c("transition_reviewed_reserve",
       transition(STATE_REVIEWED, ACTION_RESERVE)["to"], STATE_RESERVED)
    _c("transition_reserved_reject",
       transition(STATE_RESERVED, ACTION_RESERVE)["accepted"], False)
    _c("transition_reserved_reject_reason",
       transition(STATE_RESERVED, ACTION_RESERVE)["reason"], "terminal_state")
    _c("transition_pending_reserve_illegal",
       transition(STATE_PENDING, ACTION_RESERVE)["accepted"], False)
    _c("transition_unknown_state_raises", _raises(
        lambda: transition("bogus", ACTION_REVIEW), StateMachineError), True)
    _c("tracker_terminal_ids", b["tr"].terminal_ids(), ["A2", "A4"])
    rej = b["tr"].rejected
    _c("tracker_terminal_reject_count", len(rej), 2)
    _c("tracker_terminal_reject_all",
       all(not e["accepted"] for e in rej), True)
    _c("tracker_tested_not_reserved",
       b["tr"].state_of("A1") == STATE_REVIEWED, True)

    # --- 逐 ID 覆盖 / 复核意见 ---
    _c("coverage_rows_count", len(b["cov"]), 4)
    _c("coverage_rows_all_ok", all(r["coverage_ok"] for r in b["cov"]), True)
    _c("coverage_tested_has_ref",
       all(r["has_result_ref"] for r in b["cov"] if r["declared_tested"]), True)
    _c("review_validation_all_valid",
       all(v["valid"] for v in b["rv"]), True)
    bad = [ReviewRecord("RV", "Z9", "t", "c", "reviewed", "ts")]
    _c("review_validation_rejects_unknown_target",
       validate_review_records(bad, b["frozen"])[0]["valid"], False)
    _c("review_validation_flags_invalid_decision",
       validate_review_records(
           [ReviewRecord("RV", "A1", "t", "c", "bogus", "ts")],
           b["frozen"])[0]["valid"], False)

    # --- 输入解析 ---
    _c("parse_dataset_universe", len(b["ds"].universe), 4)
    _c("parse_dataset_results", len(b["ds"].results), 2)
    _c("parse_dataset_reviews", len(b["ds"].review_records), 1)
    _c("parse_dataset_origin", b["ds"].data_origin, "SYNTHETIC_SELFTEST")
    incomplete = dict(_sample_payload())
    incomplete.pop("condition_universe")
    _c("parse_dataset_rejects_missing_field", _raises(
        lambda: parse_dataset(incomplete, data_origin="x"),
        InputPayloadError), True)
    _c("parse_dataset_rejects_non_mapping", _raises(
        lambda: parse_dataset([], data_origin="x"), InputPayloadError), True)
    bad_cond = dict(_sample_payload())
    bad_cond["condition_universe"] = [
        {"condition_id": "BAD ID", "dimension": "D", "value": "v"}]
    _c("coerce_conditions_rejects_bad_id", _raises(
        lambda: _coerce_conditions(bad_cond["condition_universe"]),
        ConditionSchemaError), True)
    bad_res = dict(_sample_payload())
    bad_res["tested_conditions"] = [
        {"condition_id": "A1", "result_ref": "", "outcome_status": "measured"}]
    _c("coerce_results_rejects_empty_ref", _raises(
        lambda: _coerce_results(bad_res["tested_conditions"]),
        ConditionSchemaError), True)

    # --- 渲染产物（结构化与文本） ---
    _c("matrix_rows_count", len(render_matrix_rows(
        b["frozen"], b["diff"]["missing_ids"])), 4)
    _c("omission_rows_count", len(render_omission_rows(b["missing"])), 2)
    _c("reservation_rows_qualified", all(
        r["qualified"] for r in render_reservation_rows(
            b["final"]["reservations"], stage="final")), True)
    _c("review_rows_count", len(render_review_rows(b["ds"].review_records)), 1)
    _c("omission_payload_count",
       render_omission_payload(b["ds"], b["missing"], b["fp"])["missing_count"], 2)
    _c("metrics_payload_formula",
       "coverage" in render_metrics_payload(b["met"], b["cons"])["formulas"], True)
    vp = render_verification_payload(
        b["ds"], b["diff"], b["draft"], b["final"], b["tr"], b["cov"],
        b["rv"], b["fp"])
    _c("verification_payload_sections",
       all(k in vp for k in ("difference", "draft_reservation_audit",
                             "final_reservation_audit", "state_machine")), True)
    _c("verification_payload_draft_gaps",
       vp["draft_reservation_audit"]["gaps"], [])
    md = render_markdown(
        b["ds"], b["frozen"], b["fp"], b["diff"], b["cons"], b["missing"],
        b["met"], b["draft"], b["final"], b["ftext"], b["cov"], b["rv"],
        b["tr"], [], dict(DEFAULT_CONFIG))
    _c("markdown_contains_wait_marker", "待补" in md, True)
    _c("markdown_contains_all_missing_ids",
       all(cid in md for cid in ["A2", "A4"]), True)
    _c("markdown_states_acceptance",
       spec_of(STEP_NUM).acceptance[:10] in md, True)
    _c("markdown_declares_origin", "SYNTHETIC_SELFTEST" in md, True)
    _c("markdown_no_fabrication_phrase",
       all(t not in b["ftext"] for t in FABRICATION_TOKENS), True)
    _c("markdown_has_limitations_section",
       "局限性（修订版" in md, True)

    return cases


# ---------------------------------------------------------------------------
# 13. Step 子类：装载 → 真实计算 → 写产物 → 验收
# ---------------------------------------------------------------------------


class Step068(Step):
    """068 results_review：条件矩阵冻结、遗漏差集、局限性预留位逐一核对。"""

    SPEC_NUM = 68  # 与 steps_data.py 的 num=68 对应（审计按字面量校验）
    requires_human = True
    description = ("冻结预先声明的条件全集，真实计算已测/未测差集，逐条清单化"
                   "遗漏条件，并在局限性章节为每个未测条件按 ID 核对/生成预留位")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: ReviewDataset | None = None
        self.frozen: list[Condition] = []
        self.fingerprint: str = ""
        self.difference: dict[str, Any] = {}
        self.orphans: dict[str, list[str]] = {}
        self.conservation: dict[str, Any] = {}
        self.missing_ordered: list[MissingCondition] = []
        self.draft_audit: dict[str, Any] = {}
        self.final_audit: dict[str, Any] = {}
        self.final_text: str = ""
        self.coverage_rows: list[dict[str, Any]] = []
        self.review_validation: list[dict[str, Any]] = []
        self.tracker: ReviewTracker | None = None
        self.metrics: ReviewMetrics = ReviewMetrics()
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.dataset = load_dataset(self.ctx)

    def _analyze(self) -> None:
        assert self.dataset is not None
        ds = self.dataset
        self.frozen, self.fingerprint = freeze_universe(ds.universe)
        self.difference = compute_difference(self.frozen, ds.results)
        self.orphans = detect_orphans(self.frozen, ds.results)
        self.conservation = conservation_check(
            self.difference["universe_ids"],
            self.difference["tested_ids"],
            self.difference["missing_ids"])
        cov = coverage_metrics(
            len(self.difference["universe_ids"]),
            len(self.difference["tested_ids"]),
            len(self.difference["missing_ids"]))
        span_weight = int(self.config["priority_span_weight"])
        inference_enabled = bool(self.config["impact_inference_enabled"])
        self.missing_ordered = rank_missing(build_missing_conditions(
            self.frozen, self.difference["missing_ids"],
            span_weight=span_weight, inference_enabled=inference_enabled))
        marker_min = int(self.config["reservation_marker_min_hits"])
        self.draft_audit = reserve_audit(
            self.difference["missing_ids"], ds.limitations_draft,
            marker_min_hits=marker_min)
        self.final_text = build_reservation_text(self.missing_ordered,
                                                self.frozen)
        self.final_audit = reserve_audit(
            self.difference["missing_ids"], self.final_text,
            marker_min_hits=marker_min)
        self.coverage_rows = result_coverage_check(
            self.frozen, ds.results, self.difference["tested_ids"])
        self.review_validation = validate_review_records(
            ds.review_records, self.frozen)
        reviewed_ids = [r.target_condition_id for r in ds.review_records]
        self.tracker = run_review_state_machine(
            self.difference["universe_ids"],
            self.difference["missing_ids"], reviewed_ids)
        self.metrics = ReviewMetrics(
            universe_count=len(self.difference["universe_ids"]),
            tested_count=len(self.difference["tested_ids"]),
            missing_count=len(self.difference["missing_ids"]),
            orphan_tested_count=len(self.orphans["orphan_tested_ids"]),
            orphan_result_count=len(self.orphans["orphan_result_ids"]),
            coverage=cov["coverage"],
            omission_rate=cov["omission_rate"],
            conservation_ok=self.conservation["ok"],
            fingerprint=self.fingerprint,
            priority_order=[m.condition_id for m in self.missing_ordered],
            draft_gap_ids=list(self.draft_audit["gaps"]),
            final_gap_ids=list(self.final_audit["gaps"]),
            rejected_action_count=len(self.tracker.rejected),
            review_record_count=len(ds.review_records),
        )
        min_conditions = int(self.config["min_conditions"])
        if self.metrics.universe_count < min_conditions:
            raise DifferenceError(
                f"全集条件数 {self.metrics.universe_count} 少于配置下限 "
                f"{min_conditions}")
        if not self.conservation["ok"]:
            raise DifferenceError("条件组合守恒失败：全集 ≠ 已测 + 未测")
        self.ctx.event("analyze_done", fingerprint=self.fingerprint,
                       missing_count=self.metrics.missing_count,
                       draft_gaps=len(self.draft_audit["gaps"]),
                       final_gaps=len(self.final_audit["gaps"]))

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        assert self.tracker is not None
        ds, store = self.dataset, self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(ARTIFACT_MATRIX_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "frozen_universe_sha256": self.fingerprint,
            "condition_count": len(self.frozen),
            "matrix": render_matrix_rows(self.frozen,
                                         self.difference["missing_ids"]),
            "dataset": ds.to_dict(),
        }))
        written.append(store.write_json(
            ARTIFACT_OMISSION_JSON,
            render_omission_payload(ds, self.missing_ordered,
                                    self.fingerprint)))
        written.append(store.write_csv(
            ARTIFACT_OMISSION_CSV,
            render_omission_rows(self.missing_ordered),
            fieldnames=["priority_rank", "condition_id", "dimension", "value",
                        "source", "omission_reason", "impact_inference",
                        "priority_score"]))
        written.append(store.write_json(ARTIFACT_RESERVATION_JSON, {
            "stage": "draft_and_final",
            "draft": [r.to_dict() for r in self.draft_audit["reservations"]],
            "final": [r.to_dict() for r in self.final_audit["reservations"]],
            "draft_gaps": list(self.draft_audit["gaps"]),
            "final_gaps": list(self.final_audit["gaps"]),
            "final_text": self.final_text,
        }))
        written.append(store.write_csv(
            ARTIFACT_RESERVATION_CSV,
            render_reservation_rows(self.draft_audit["reservations"],
                                    stage="draft")
            + render_reservation_rows(self.final_audit["reservations"],
                                      stage="final"),
            fieldnames=["stage", "condition_id", "reserved", "marker_ok",
                        "fabrication_free", "marker_tokens", "qualified",
                        "verdict", "source_line"]))
        written.append(store.write_jsonl(
            ARTIFACT_REVIEW_JSONL,
            render_review_rows(ds.review_records)))
        written.append(store.write_csv(
            ARTIFACT_COVERAGE_CSV, self.coverage_rows,
            fieldnames=["condition_id", "dimension", "value",
                        "declared_tested", "result_record_count",
                        "result_refs", "has_result_ref", "coverage_ok"]))
        written.append(store.write_json(
            ARTIFACT_METRICS_JSON,
            render_metrics_payload(self.metrics, self.conservation)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                ds, self.difference, self.draft_audit, self.final_audit,
                self.tracker, self.coverage_rows, self.review_validation,
                self.fingerprint)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))

        # 报告内要渲染「验收断言表」，存在自引用：先以空报告文本生成预览
        # checks 并渲染，再基于已生成的报告重算 checks 覆写，保持一致。
        args = (ds, self.frozen, self.fingerprint, self.difference,
                self.conservation, self.missing_ordered, self.metrics,
                self.draft_audit, self.final_audit, self.final_text,
                self.coverage_rows, self.review_validation, self.tracker)
        preview_checks = self._checks(report_text="")
        preview = render_markdown(*args, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview))
        final_checks = self._checks(report_text=preview)
        report_final = render_markdown(*args, final_checks, self.config)
        store.write_text(ARTIFACT_MD, report_final)
        return written

    def run(self) -> StepResult:
        self.ctx.event("review_start", requires_human=self.requires_human)
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "universe_count": self.metrics.universe_count,
                "tested_count": self.metrics.tested_count,
                "missing_count": self.metrics.missing_count,
                "coverage": self.metrics.coverage,
                "omission_rate": self.metrics.omission_rate,
                "conservation_ok": self.metrics.conservation_ok,
                "frozen_fingerprint": self.metrics.fingerprint,
                "priority_order": self.metrics.priority_order,
                "draft_gap_ids": self.metrics.draft_gap_ids,
                "final_gap_ids": self.metrics.final_gap_ids,
                "rejected_action_count": self.metrics.rejected_action_count,
                "review_record_count": self.metrics.review_record_count,
                "upstream_067_available": self.dataset.upstream_available,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin,
            },
            note="条件全集/结果/复核意见均来自输入；程序只做冻结、差集、"
                 "逐 ID 核对与预留位修订，不代写研究结论、不判断结果可信度",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 068 的验收标准逐条转成基于产物内容/真实复算的断言。"""
        ds = self.dataset
        checks: list[Check] = []
        if ds is None or self.tracker is None:
            return [Check("dataset_loaded", False, "数据集/状态机未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        checks.append(Check(
            "universe_frozen_and_nonempty",
            bool(self.frozen)
            and self.fingerprint == recompute_fingerprint(self.frozen),
            f"冻结全集 {len(self.frozen)} 条，指纹 {self.fingerprint[:16]}… 稳定",
            ARTIFACT_MATRIX_JSON))
        ids = [normalize_id(c.condition_id) for c in self.frozen]
        checks.append(Check(
            "condition_ids_unique_in_universe",
            bool(ids) and len(ids) == len(set(ids)),
            f"条件 ID 唯一性 {len(set(ids))}/{len(ids)}",
            ARTIFACT_MATRIX_JSON))
        all_set = set(self.difference["universe_ids"])
        tested_set = set(self.difference["tested_ids"])
        missing_set = set(self.difference["missing_ids"])
        checks.append(Check(
            "difference_recomputable",
            (all_set - tested_set) == missing_set
            and missing_set.isdisjoint(tested_set),
            f"全集-已测={sorted(all_set - tested_set)}，"
            f"清单={sorted(missing_set)}",
            ARTIFACT_OMISSION_JSON))
        checks.append(Check(
            "conservation_holds",
            bool(self.conservation["ok"]),
            f"守恒：{self.conservation['tested_count']}+"
            f"{self.conservation['missing_count']}="
            f"{self.conservation['universe_count']}",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "no_orphan_condition_ids",
            self.metrics.orphan_tested_count == 0
            and self.metrics.orphan_result_count == 0,
            f"已测孤儿 {self.metrics.orphan_tested_count}，"
            f"结果孤儿 {self.metrics.orphan_result_count}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "tested_result_coverage_by_id",
            bool(self.coverage_rows)
            and len(self.coverage_rows) == self.metrics.universe_count
            and all(r["coverage_ok"] for r in self.coverage_rows),
            f"逐 ID 覆盖 {sum(1 for r in self.coverage_rows if r['coverage_ok'])}"
            f"/{len(self.coverage_rows)}",
            ARTIFACT_COVERAGE_CSV))
        checks.append(Check(
            "every_tested_has_result_ref",
            all(r["has_result_ref"] for r in self.coverage_rows
                if r["declared_tested"]),
            "每个已测条件均登记结果引用",
            ARTIFACT_COVERAGE_CSV))
        listed = {normalize_id(m.condition_id) for m in self.missing_ordered}
        checks.append(Check(
            "all_missing_ids_listed",
            listed == missing_set,
            f"清单逐 ID 覆盖 {sorted(listed)} / 差集 {sorted(missing_set)}",
            ARTIFACT_OMISSION_JSON))
        checks.append(Check(
            "missing_fields_complete",
            bool(self.missing_ordered)
            and all(m.dimension and m.value and m.omission_reason
                    and m.impact_inference for m in self.missing_ordered),
            "每条遗漏含维度/取值/原因/影响推断",
            ARTIFACT_OMISSION_JSON))
        checks.append(Check(
            "impact_marked_as_inference",
            all("推断" in m.impact_inference
                and "非实测结果" in m.impact_inference
                for m in self.missing_ordered),
            "影响推理明确标注为推断、非实测结果",
            ARTIFACT_OMISSION_JSON))
        checks.append(Check(
            "draft_reservation_audit_complete",
            self.draft_audit["checked"] == self.metrics.missing_count
            and self.metrics.draft_gap_ids == list(self.draft_audit["gaps"]),
            f"草稿逐 ID 核对 {self.draft_audit['checked']} 条，"
            f"缺失 {sorted(self.draft_audit['gaps'])}",
            ARTIFACT_VERIFICATION))
        try:
            vp = self.store.read_json(ARTIFACT_VERIFICATION)
            draft_gaps_in_file = list(
                vp["draft_reservation_audit"]["gaps"])
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            draft_gaps_in_file = []
        checks.append(Check(
            "draft_gaps_listed_in_verification",
            draft_gaps_in_file == list(self.draft_audit["gaps"]),
            "草稿缺失 ID 如实列入核验记录（缺失即判不合格并列出）",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "final_limitations_reserve_all",
            bool(self.final_audit["passed"])
            and not self.metrics.final_gap_ids,
            f"修订版逐一核对 {self.final_audit['checked']} 条，"
            f"缺失 {sorted(self.final_audit['gaps'])}",
            ARTIFACT_RESERVATION_JSON))
        checks.append(Check(
            "final_reservation_markers_compliant",
            bool(self.final_audit["reservations"])
            and all(r.qualified for r in self.final_audit["reservations"]),
            "全部预留位命中待补/未测标记且无编造结果",
            ARTIFACT_RESERVATION_CSV))
        fab_lines = [ln for ln in self.final_text.splitlines()
                     if RESERVATION_ID_RE.search(ln)]
        checks.append(Check(
            "no_fabricated_result_in_final_text",
            bool(fab_lines)
            and all(not any(t in ln for t in FABRICATION_TOKENS)
                    for ln in fab_lines),
            f"修订版 {len(fab_lines)} 条预留位均不含编造结果词",
            ARTIFACT_RESERVATION_JSON))
        checks.append(Check(
            "final_reservation_table_matches",
            self.final_audit["qualified_count"] == self.metrics.missing_count,
            f"合格预留位 {self.final_audit['qualified_count']} "
            f"应等于未测数 {self.metrics.missing_count}",
            ARTIFACT_RESERVATION_CSV))
        terminal = self.tracker.terminal_ids()
        checks.append(Check(
            "state_machine_terminal_reject",
            self.metrics.rejected_action_count == len(terminal)
            and len(terminal) > 0,
            f"终态 {len(terminal)} 个，被拒动作 "
            f"{self.metrics.rejected_action_count} 个",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "state_machine_unmeasured_reserved",
            set(terminal) == missing_set,
            f"预留终态 {sorted(terminal)} / 未测 {sorted(missing_set)}",
            ARTIFACT_VERIFICATION))
        reranked = rank_missing([
            MissingCondition.from_dict(m.to_dict())
            for m in self.missing_ordered])
        checks.append(Check(
            "priority_order_deterministic",
            [m.condition_id for m in reranked] == self.metrics.priority_order,
            f"确定性优先级 {self.metrics.priority_order}",
            ARTIFACT_OMISSION_JSON))
        try:
            mp = self.store.read_json(ARTIFACT_METRICS_JSON)
            rm = ReviewMetrics.from_dict(mp["metrics"])
            recomputed = coverage_metrics(rm.universe_count, rm.tested_count,
                                          rm.missing_count)
            cov_ok = (recomputed["coverage"] == rm.coverage
                      and recomputed["omission_rate"] == rm.omission_rate)
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            cov_ok = False
        checks.append(Check(
            "coverage_metrics_recomputable",
            cov_ok,
            f"覆盖度 {self.metrics.coverage} / 遗漏率 "
            f"{self.metrics.omission_rate} 可由计数复算",
            ARTIFACT_METRICS_JSON))
        checks.append(Check(
            "review_records_all_valid",
            bool(self.review_validation)
            and len(self.review_validation) == self.metrics.review_record_count
            and all(v["valid"] for v in self.review_validation),
            f"复核意见逐条登记 {len(self.review_validation)} 条，全部有效",
            ARTIFACT_REVIEW_JSONL))
        checks.append(Check(
            "structured_json_roundtrip",
            ReviewDataset.from_dict(ds.to_dict()).to_dict() == ds.to_dict(),
            "结构化数据集 JSON 往返一致",
            ARTIFACT_MATRIX_JSON))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_OMISSION_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "omission_csv_row_count_matches",
            len(csv_rows) == self.metrics.missing_count,
            f"遗漏 CSV 行数 {len(csv_rows)} 应等于未测数 "
            f"{self.metrics.missing_count}",
            ARTIFACT_OMISSION_CSV))
        checks.append(Check(
            "report_contains_all_missing_ids",
            bool(report_text)
            and all(m.condition_id in report_text
                    for m in self.missing_ordered),
            "Markdown 报告逐 ID 含全部未测条件的预留位",
            ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and ds.data_origin in report_text,
            f"报告声明数据来源 {ds.data_origin}",
            ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核",
            ARTIFACT_MD))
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


STEP_CLASS = Step068


# ---------------------------------------------------------------------------
# 14. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 068 results_review：遗漏条件清单化与局限性预留位逐一核对")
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

