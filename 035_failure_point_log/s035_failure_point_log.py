# -*- coding: utf-8 -*-
"""步骤 035/100 · failure_point_log（预实验失败点日志）。

规格（来自 steps_data.py，本模块不复制、不臆造规格）：
    职责  : 记录预实验失败点
    输入  : 034 日志
    输出  : 失败点清单
    产物  : outputs/035_failures.jsonl
    验收  : 每个失败点有时间/原因/影响面；只追加不删除

本模块把"记录失败点"落实为一条可复核、append-only 的证据链，而不是一段
说明文字。真实实现的能力如下：

  1. 失败点 schema：ID / UTC 时间 / 来源步骤 / 阶段 / 原因分类 / 详细描述 /
     影响面枚举 / 严重度 / 证据引用 / 状态，外加链式字段与重复标记。
  2. 三要素必填校验：时间必须是可解析的 ISO8601（带时区）、原因描述非空且
     原因分类合法、影响面必须落在允许枚举集合内；任一不满足即拒绝录入。
  3. JSONL 真正追加写：主产物以 ``open(path, "a")`` 追加模式逐行写入并逐行
     ``flush()``，绝不调用整体重写接口覆盖已有行，也绝不删除任何历史行。
  4. 追加前后不变性校验：记录追加前的全部字节、逐行字节与行数；追加后校验
     "前 N 行的字节与追加前完全一致"，并校验行数 = 追加前行数 + 新行数。
  5. 哈希链：每条记录带 ``prev_hash`` 与 ``record_hash``，链式 SHA-256 可逐条
     复算；任一环的 prev_hash 与上一行不符、或 record_hash 与内容重算不符，
     立即抛 :class:`HashChainError`（断链即报错）。
  6. "只追加不删除"的可验证断言：历史行计数单调不减、历史行内容哈希不变，
     二者都写入追加审计产物并作为验收断言复核。
  7. 重复失败点检测：按内容指纹识别同指纹观测，登记为重复清单并标记
     ``duplicate_of``；重复观测不新增数据行，历史行一律保留、绝不删除。
  8. 分类统计与影响面分布：原因分类 / 影响面 / 严重度 / 状态 / 阶段多维计数，
     并用线性插值分位数描述严重度分布。
  9. 状态机：open -> acknowledged -> resolved，终态拒绝任何后续动作；非法或
     终态转换被拒绝并登记拒绝原因，不改变任何已落盘记录。
 10. 多格式渲染：JSONL 主产物 + JSON 汇总 + CSV 明细 + Markdown 报告 + 追加
     审计 JSON + 核验记录 JSON + 自测记录 JSON，全部可被标准解析器读回。

明确不做的事：
    * 不代替研究者判断失败原因、不臆造失败点；观察全部来自输入材料，缺输入
      即由框架抛 EvidenceError 阻塞，绝不兜底补数据。
    * 不把"已记录"说成"已解决"：状态字段只反映录入状态，闭环留给后续步骤。
    * 不把本地格式校验说成已完成人工复核；自检合成材料不冒充真实实验记录。
    * 不因判重而删除、覆盖或改写任何历史行（只追加不删除是本步硬约束）。

可直接单跑：

    python 035_failure_point_log/s035_failure_point_log.py --self-test
    python 035_failure_point_log/s035_failure_point_log.py --list-tests
    python 035_failure_point_log/s035_failure_point_log.py --selftest
    python -m research_agent run 35 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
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
# 0. 常量、枚举与正则
#
# 方法学默认参数集中在 effective_config()，允许 config.json 通过
# ctx.config_value() 覆盖；枚举集合为硬约束，不允许配置放宽。
# ---------------------------------------------------------------------------

STEP_NUM = 35
SLUG = "failure_point_log"
UPSTREAM_NUM = 34

# 主产物：append-only JSONL。其余为派生的只读渲染结果。
ARTIFACT_JSONL = "035_failures.jsonl"
ARTIFACT_SUMMARY = "035_summary.json"
ARTIFACT_CSV = "035_failures.csv"
ARTIFACT_MD = "035_failures.md"
ARTIFACT_APPEND_AUDIT = "035_append_audit.json"
ARTIFACT_VERIFICATION = "035_verification.json"
ARTIFACT_SELFTEST = "035_self_test.json"

INPUT_NAME = "035_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 影响面枚举：预实验失败点按影响维度分级（安全 / 数据完整性 / 科学性 / 运维 /
# 进度 / 资源）。验收要求"影响面属于允许集合"，此集合即为允许集合。
IMPACT_ENUM = frozenset({
    "safety",
    "data_integrity",
    "scientific_validity",
    "operational",
    "schedule",
    "resource",
})

# 原因分类枚举：把失败原因归入可统计的类别，与自由文本描述分离。
CAUSE_CATEGORY_ENUM = frozenset({
    "protocol_deviation",
    "instrument",
    "environment",
    "data_loss",
    "encoding",
    "software",
    "human_error",
    "calibration",
    "sampling",
    "unknown",
})

# 阶段枚举：失败发生在预实验的哪个环节。
PHASE_ENUM = frozenset({
    "pilot_setup",
    "pilot_run",
    "pilot_analysis",
    "pilot_report",
    "pilot_review",
})

SEVERITY_ENUM = ("low", "medium", "high", "critical")
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}

# 影响面 -> 基础严重度；是否阻塞下游会把严重度抬到至少 high。
IMPACT_BASE_SEVERITY = {
    "safety": "critical",
    "data_integrity": "high",
    "scientific_validity": "high",
    "operational": "low",
    "schedule": "medium",
    "resource": "medium",
}

# 状态机：open -> acknowledged -> resolved；resolved 为终态，拒绝任何动作。
STATUS_ENUM = ("open", "acknowledged", "resolved")
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"acknowledged"}),
    "acknowledged": frozenset({"resolved"}),
    "resolved": frozenset(),
}

# 哈希链创世值：全零 64 位十六进制，第一条记录的 prev_hash 必须等于它。
GENESIS_HASH = "0" * 64
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

# 追加写模式标记，写入审计产物，供验收断言复核"真正以 a 模式追加"。
APPEND_MODE = "a"
RECORD_HASH_ALGORITHM = "sha256(prev_hash + canonical_json(record_without_record_hash))"
FINGERPRINT_ALGORITHM = "sha256(normalized{step,phase,cause_category,description,impact})"

# 原因描述归一化：折叠空白、全角转半角、去除标点，仅用于指纹与相似度。
WHITESPACE_RE = re.compile(r"\s+", re.UNICODE)
CAUSE_PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff\s]", re.UNICODE)
ISO_TZ_SUFFIX_RE = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$", re.IGNORECASE)

# FailurePoint.to_dict() 的固定字段集合；CSV 列顺序与哈希链内容均以此为准。
RECORD_FIELDS = (
    "id",
    "timestamp_utc",
    "source_step",
    "phase",
    "cause_category",
    "description",
    "impact",
    "severity",
    "evidence_ref",
    "status",
    "sequence",
    "fingerprint",
    "prev_hash",
    "record_hash",
    "duplicate",
    "duplicate_of",
)
CSV_FIELDS = RECORD_FIELDS

# 参与"三要素"校验的字段名，写入核验产物便于人工复核。
TRIPLET_FIELDS = ("timestamp_utc", "cause_category", "description", "impact")


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分"输入/结构不合规"与"程序/完整性错误"）
# ---------------------------------------------------------------------------


class FailureSchemaError(ValueError):
    """失败点不满足 schema、三要素或枚举约束。属于输入材料不合规。"""


class AppendIntegrityError(RuntimeError):
    """追加操作破坏了只追加不删除约束（行数或前缀字节发生变化）。"""


class HashChainError(RuntimeError):
    """哈希链断裂：prev_hash 不连续或 record_hash 与内容重算不符。"""


class StateTransitionError(ValueError):
    """状态机非法转换，或对终态发起动作被拒绝。"""


class ConfigError(ValueError):
    """config.json 覆盖的方法学参数不在合法范围内。"""


class RenderError(RuntimeError):
    """多格式渲染结果无法被标准解析器读回。"""


# ---------------------------------------------------------------------------
# 2. dataclass 数据模型
#
# 每个模型都实现 to_dict()/from_dict()，保证 JSON 往返一致；往返一致性写入
# self_test() 的确定性用例。
# ---------------------------------------------------------------------------


@dataclass
class FailurePoint:
    """一条预实验失败点记录，含链式字段与重复标记。

    ``sequence`` 与 JSONL 行号一一对应（从 1 开始），使链复核可以定位到行；
    ``prev_hash`` 指向上一行 ``record_hash``，第一条指向 GENESIS_HASH；
    ``record_hash`` 由除自身外全部字段确定性重算得到。
    """

    id: str = ""
    timestamp_utc: str = ""
    source_step: str = ""
    phase: str = ""
    cause_category: str = "unknown"
    description: str = ""
    impact: str = ""
    severity: str = "low"
    evidence_ref: str = ""
    status: str = "open"
    sequence: int = 0
    fingerprint: str = ""
    prev_hash: str = ""
    record_hash: str = ""
    duplicate: bool = False
    duplicate_of: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp_utc": self.timestamp_utc,
            "source_step": self.source_step,
            "phase": self.phase,
            "cause_category": self.cause_category,
            "description": self.description,
            "impact": self.impact,
            "severity": self.severity,
            "evidence_ref": self.evidence_ref,
            "status": self.status,
            "sequence": int(self.sequence),
            "fingerprint": self.fingerprint,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
            "duplicate": bool(self.duplicate),
            "duplicate_of": self.duplicate_of,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailurePoint":
        return cls(
            id=str(payload.get("id", "")),
            timestamp_utc=str(payload.get("timestamp_utc", "")),
            source_step=str(payload.get("source_step", "")),
            phase=str(payload.get("phase", "")),
            cause_category=str(payload.get("cause_category", "unknown")),
            description=str(payload.get("description", "")),
            impact=str(payload.get("impact", "")),
            severity=str(payload.get("severity", "low")),
            evidence_ref=str(payload.get("evidence_ref", "")),
            status=str(payload.get("status", "open")),
            sequence=int(payload.get("sequence", 0) or 0),
            fingerprint=str(payload.get("fingerprint", "")),
            prev_hash=str(payload.get("prev_hash", "")),
            record_hash=str(payload.get("record_hash", "")),
            duplicate=bool(payload.get("duplicate", False)),
            duplicate_of=str(payload.get("duplicate_of", "")),
        )

    def triplet_ok(self) -> bool:
        """三要素是否齐全：时间可解析、原因非空且分类合法、影响面在枚举内。"""
        return not validate_triplet(self)


@dataclass
class AppendAudit:
    """一次追加操作的完整审计，是"只追加不删除"的可验证证据。"""

    initial_lines: int = 0
    final_lines: int = 0
    appended_count: int = 0
    prefix_sha256_before: str = ""
    prefix_sha256_after: str = ""
    prefix_line_matches: bool = False
    history_count_monotonic: bool = False
    history_content_hash_unchanged: bool = False
    chain_valid: bool = False
    chain_length: int = 0
    chain_tail_hash: str = ""
    duplicate_count: int = 0
    append_mode: str = APPEND_MODE
    record_hash_algorithm: str = RECORD_HASH_ALGORITHM

    def to_dict(self) -> dict[str, Any]:
        return {
            "initial_lines": int(self.initial_lines),
            "final_lines": int(self.final_lines),
            "appended_count": int(self.appended_count),
            "prefix_sha256_before": self.prefix_sha256_before,
            "prefix_sha256_after": self.prefix_sha256_after,
            "prefix_line_matches": bool(self.prefix_line_matches),
            "history_count_monotonic": bool(self.history_count_monotonic),
            "history_content_hash_unchanged": bool(self.history_content_hash_unchanged),
            "chain_valid": bool(self.chain_valid),
            "chain_length": int(self.chain_length),
            "chain_tail_hash": self.chain_tail_hash,
            "duplicate_count": int(self.duplicate_count),
            "append_mode": self.append_mode,
            "record_hash_algorithm": self.record_hash_algorithm,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AppendAudit":
        return cls(
            initial_lines=int(payload.get("initial_lines", 0) or 0),
            final_lines=int(payload.get("final_lines", 0) or 0),
            appended_count=int(payload.get("appended_count", 0) or 0),
            prefix_sha256_before=str(payload.get("prefix_sha256_before", "")),
            prefix_sha256_after=str(payload.get("prefix_sha256_after", "")),
            prefix_line_matches=bool(payload.get("prefix_line_matches", False)),
            history_count_monotonic=bool(payload.get("history_count_monotonic", False)),
            history_content_hash_unchanged=bool(
                payload.get("history_content_hash_unchanged", False)),
            chain_valid=bool(payload.get("chain_valid", False)),
            chain_length=int(payload.get("chain_length", 0) or 0),
            chain_tail_hash=str(payload.get("chain_tail_hash", "")),
            duplicate_count=int(payload.get("duplicate_count", 0) or 0),
            append_mode=str(payload.get("append_mode", APPEND_MODE)),
            record_hash_algorithm=str(
                payload.get("record_hash_algorithm", RECORD_HASH_ALGORITHM)),
        )


@dataclass
class Distribution:
    """失败点的分类统计与影响面分布。"""

    total: int = 0
    by_cause_category: dict[str, int] = field(default_factory=dict)
    by_impact: dict[str, int] = field(default_factory=dict)
    by_severity: dict[str, int] = field(default_factory=dict)
    by_status: dict[str, int] = field(default_factory=dict)
    by_phase: dict[str, int] = field(default_factory=dict)
    severity_percentiles: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": int(self.total),
            "by_cause_category": dict(self.by_cause_category),
            "by_impact": dict(self.by_impact),
            "by_severity": dict(self.by_severity),
            "by_status": dict(self.by_status),
            "by_phase": dict(self.by_phase),
            "severity_percentiles": dict(self.severity_percentiles),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Distribution":
        return cls(
            total=int(payload.get("total", 0) or 0),
            by_cause_category=dict(payload.get("by_cause_category", {})),
            by_impact=dict(payload.get("by_impact", {})),
            by_severity=dict(payload.get("by_severity", {})),
            by_status=dict(payload.get("by_status", {})),
            by_phase=dict(payload.get("by_phase", {})),
            severity_percentiles=dict(payload.get("severity_percentiles", {})),
        )


@dataclass
class StatusEvent:
    """一次状态推进动作的登记；终态/非法动作以 accepted=False 记录拒绝原因。"""

    target_id: str = ""
    from_status: str = ""
    to_status: str = ""
    accepted: bool = False
    reason: str = ""
    event_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "accepted": bool(self.accepted),
            "reason": self.reason,
            "event_index": int(self.event_index),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StatusEvent":
        return cls(
            target_id=str(payload.get("target_id", "")),
            from_status=str(payload.get("from_status", "")),
            to_status=str(payload.get("to_status", "")),
            accepted=bool(payload.get("accepted", False)),
            reason=str(payload.get("reason", "")),
            event_index=int(payload.get("event_index", 0) or 0),
        )


@dataclass
class DuplicateRecord:
    """同指纹重复观测的标记记录；历史行保留、不删除、不改写。"""

    incoming_id: str = ""
    fingerprint: str = ""
    matched_id: str = ""
    impact: str = ""
    cause_category: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "incoming_id": self.incoming_id,
            "fingerprint": self.fingerprint,
            "matched_id": self.matched_id,
            "impact": self.impact,
            "cause_category": self.cause_category,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateRecord":
        return cls(
            incoming_id=str(payload.get("incoming_id", "")),
            fingerprint=str(payload.get("fingerprint", "")),
            matched_id=str(payload.get("matched_id", "")),
            impact=str(payload.get("impact", "")),
            cause_category=str(payload.get("cause_category", "")),
        )


@dataclass
class FailureLogView:
    """一次运行的完整只读视图：全部记录 + 审计 + 分布 + 重复/状态事件 + 血缘。"""

    points: list[FailurePoint] = field(default_factory=list)
    audit: AppendAudit = field(default_factory=AppendAudit)
    distribution: Distribution = field(default_factory=Distribution)
    duplicates: list[DuplicateRecord] = field(default_factory=list)
    status_events: list[StatusEvent] = field(default_factory=list)
    data_origin: str = "RESEARCHER_INPUT"
    upstream_034_available: bool = False
    upstream_034_evidence_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "points": [p.to_dict() for p in self.points],
            "audit": self.audit.to_dict(),
            "distribution": self.distribution.to_dict(),
            "duplicates": [d.to_dict() for d in self.duplicates],
            "status_events": [e.to_dict() for e in self.status_events],
            "data_origin": self.data_origin,
            "upstream_034_available": bool(self.upstream_034_available),
            "upstream_034_evidence_refs": list(self.upstream_034_evidence_refs),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailureLogView":
        return cls(
            points=[FailurePoint.from_dict(p) for p in payload.get("points", [])],
            audit=AppendAudit.from_dict(payload.get("audit", {})),
            distribution=Distribution.from_dict(payload.get("distribution", {})),
            duplicates=[DuplicateRecord.from_dict(d)
                        for d in payload.get("duplicates", [])],
            status_events=[StatusEvent.from_dict(e)
                           for e in payload.get("status_events", [])],
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
            upstream_034_available=bool(payload.get("upstream_034_available", False)),
            upstream_034_evidence_refs=list(payload.get("upstream_034_evidence_refs", [])),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法函数（文本规范化 / 解析 / 数值 / 哈希 / 追加 / 状态机）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: Any) -> str:
    """折叠任意空白为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_case(text: Any) -> str:
    """全角 ASCII 转半角、全角空格转半角空格，再整体转小写。"""
    out: list[str] = []
    for ch in str(text):
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out).lower()


def normalize_cause(text: Any) -> str:
    """原因描述归一化：折叠空白、全角半角统一、小写、去标点。仅用于指纹。"""
    lowered = fold_case(text)
    collapsed = normalize_whitespace(lowered)
    return CAUSE_PUNCT_RE.sub("", collapsed).strip()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离；用于原因描述的近似相似度（不参与删除判定）。"""
    a = str(left)
    b = str(right)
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


def cause_similarity(left: str, right: str) -> float:
    """归一化原因描述的相似度：1 - 编辑距离 / 最大长度，落在 [0, 1]。"""
    a = normalize_cause(left)
    b = normalize_cause(right)
    longest = max(len(a), len(b), 1)
    return 1.0 - levenshtein(a, b) / longest


def parse_iso8601(value: Any) -> datetime:
    """严格解析 ISO8601 UTC 时间；缺时区或非法格式抛 FailureSchemaError。

    兼容结尾 ``Z``、``+08:00``、``+0800`` 及小数秒；返回 UTC 的 aware datetime。
    """
    if not isinstance(value, str) or not value.strip():
        raise FailureSchemaError("时间为空，必须是带时区的 ISO8601 字符串")
    text = value.strip()
    normalized = text
    if normalized.endswith("Z") or normalized.endswith("z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise FailureSchemaError(f"时间不是可解析的 ISO8601：{text!r}") from exc
    if parsed.tzinfo is None:
        raise FailureSchemaError(f"时间缺少时区信息（要求 UTC）：{text!r}")
    return parsed.astimezone(timezone.utc)


def is_valid_iso8601(value: Any) -> bool:
    """时间是否满足"ISO8601 可解析且带时区"这一三要素要求。"""
    try:
        parse_iso8601(value)
    except FailureSchemaError:
        return False
    return True


def sha256_hex(payload: bytes) -> str:
    """本文件内联的 SHA-256 十六进制摘要（标准库 hashlib，确定性）。"""
    return hashlib.sha256(payload).hexdigest()


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与 002 同口径）；用于严重度分布描述。"""
    if not values:
        return 0.0
    if not 0.0 <= p <= 1.0:
        raise ValueError("分位数 p 必须落在 [0, 1]")
    ordered = sorted(float(v) for v in values)
    position = (len(ordered) - 1) * p
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def severity_of(impact: str, blocks_downstream: bool) -> str:
    """依据影响面给基础严重度；阻塞下游则至少抬到 high。"""
    base = IMPACT_BASE_SEVERITY.get(impact, "low")
    if blocks_downstream and SEVERITY_RANK[base] < SEVERITY_RANK["high"]:
        return "high"
    return base


def compute_fingerprint(point: FailurePoint) -> str:
    """内容指纹：归一化后的来源/阶段/原因分类/描述/影响面的 SHA-256。"""
    key = {
        "source_step": normalize_whitespace(point.source_step.lower()),
        "phase": point.phase,
        "cause_category": point.cause_category,
        "description": normalize_cause(point.description),
        "impact": point.impact,
    }
    return sha256_hex(io.dumps_json(key, pretty=False).encode(io.ENCODING))


def canonical_for_hash(record: Mapping[str, Any]) -> str:
    """哈希链内容：除 record_hash 自身外的全部字段，按固定排序键序列化。"""
    payload = {k: v for k, v in record.items() if k != "record_hash"}
    return io.dumps_json(payload, pretty=False)


def recompute_record_hash(record: Mapping[str, Any]) -> str:
    """从记录内容重算 record_hash；链复核时与落盘值逐字节比对。"""
    return sha256_hex(canonical_for_hash(record).encode(io.ENCODING))


def chain_record(point: FailurePoint, prev_hash: str) -> FailurePoint:
    """给记录接上哈希链：设置 prev_hash 并重算 record_hash 后返回新对象。"""
    data = point.to_dict()
    data["prev_hash"] = prev_hash
    data["record_hash"] = ""
    data["record_hash"] = recompute_record_hash(data)
    return FailurePoint.from_dict(data)


def split_jsonl_line_bytes(payload: bytes) -> list[bytes]:
    """按 \\n 切分非空行，保留每行的原始字节（不含换行），用于字节级比对。"""
    return [line for line in payload.split(b"\n") if line.strip()]


def parse_records_from_bytes(payload: bytes) -> list[dict[str, Any]]:
    """从 JSONL 字节串解析出记录列表；损坏行或非对象立即抛错，不静默跳过。"""
    records: list[dict[str, Any]] = []
    for index, line in enumerate(split_jsonl_line_bytes(payload), 1):
        try:
            value = json.loads(line.decode(io.ENCODING))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HashChainError(f"JSONL 第 {index} 行无法解析：{exc!r}") from exc
        if not isinstance(value, dict):
            raise HashChainError(f"JSONL 第 {index} 行不是对象")
        records.append(value)
    return records


def verify_hash_chain(records: Sequence[Mapping[str, Any]]) -> str:
    """逐条复核哈希链，断链即抛 HashChainError；成功返回链尾 record_hash。

    校验三件事：哈希字段为 64 位十六进制；prev_hash 等于上一行 record_hash
    （第一行为 GENESIS_HASH）；record_hash 等于内容重算值。
    """
    previous = GENESIS_HASH
    for index, record in enumerate(records, 1):
        prev_hash = str(record.get("prev_hash", ""))
        rec_hash = str(record.get("record_hash", ""))
        if not HEX64_RE.match(prev_hash) or not HEX64_RE.match(rec_hash):
            raise HashChainError(f"第 {index} 行哈希字段不是 64 位十六进制")
        if prev_hash != previous:
            raise HashChainError(
                f"第 {index} 行断链：prev_hash 与上一行 record_hash 不符")
        if rec_hash != recompute_record_hash(record):
            raise HashChainError(f"第 {index} 行 record_hash 与内容重算不符")
        previous = rec_hash
    return previous


def chain_report(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """非抛出版的链复核报告，供汇总/核验产物与验收断言使用。"""
    try:
        tail = verify_hash_chain(records)
        return {
            "ok": True,
            "length": len(records),
            "tail_hash": tail,
            "broken_at": None,
        }
    except HashChainError as exc:
        return {
            "ok": False,
            "length": len(records),
            "tail_hash": "",
            "broken_at": str(exc),
        }


def render_jsonl_lines(points: Sequence[FailurePoint]) -> list[str]:
    """把失败点渲染为 JSONL 行（紧凑、排序键固定、无尾随换行）。"""
    return [io.dumps_json(point.to_dict(), pretty=False) for point in points]


def append_jsonl_records(path: Any, lines: Sequence[str]) -> int:
    """真正追加写：以 ``"a"`` 模式打开，逐行写入并逐行 flush。

    ``newline=""`` 禁止文本层把 ``\\n`` 转成 ``\\r\\n``，确保历史行的字节在
    追加前后完全一致；绝不调用任何整体重写接口，也绝不删除已有行。
    """
    target = _Path(path) if not isinstance(path, _Path) else path
    io.ensure_dir(target.parent)
    written = 0
    with target.open(APPEND_MODE, encoding=io.ENCODING, newline="") as handle:
        for line in lines:
            handle.write(line.rstrip("\n") + "\n")
            handle.flush()
            written += 1
    return written


def append_only_write(
    path: Any,
    new_points: Sequence[FailurePoint],
    *,
    prefix_bytes: bytes,
    prefix_line_bytes: Sequence[bytes],
    history_records: Sequence[Mapping[str, Any]],
) -> tuple[list[FailurePoint], AppendAudit, list[dict[str, Any]]]:
    """append-only 核心：追加 -> 追加前后不变性校验 -> 哈希链复核。

    步骤：
      1. 追加前快照：行数、逐行字节、前缀 SHA-256、链尾 hash；
      2. 给每个新点接链（sequence 顺延、prev_hash 接上一行）；
      3. 以 "a" 模式逐行 flush 追加；
      4. 追加后校验行数 = 初始行数 + 新行数、前 N 行字节完全一致、
         历史内容哈希不变、计数单调不减；
      5. 对全部记录复核哈希链，断链即抛 HashChainError。
    返回（新增的已接链记录, 追加审计, 追加后的全部记录）。
    """
    target = _Path(path) if not isinstance(path, _Path) else path
    initial_lines = len(history_records)
    last_hash = (str(history_records[-1].get("record_hash", GENESIS_HASH))
                 if history_records else GENESIS_HASH)

    chained: list[FailurePoint] = []
    for offset, point in enumerate(new_points):
        point.sequence = initial_lines + offset + 1
        linked = chain_record(point, last_hash)
        chained.append(linked)
        last_hash = linked.record_hash

    lines = render_jsonl_lines(chained)
    appended_count = append_jsonl_records(target, lines)

    after_bytes = target.read_bytes() if target.is_file() else b""
    after_line_bytes = split_jsonl_line_bytes(after_bytes)
    final_lines = len(after_line_bytes)
    if final_lines != initial_lines + appended_count:
        raise AppendIntegrityError(
            f"追加后行数 {final_lines} != 初始 {initial_lines} + 新增 {appended_count}")

    prefix_line_matches = (list(after_line_bytes[:initial_lines])
                           == list(prefix_line_bytes))
    if not prefix_line_matches:
        raise AppendIntegrityError("追加后前 N 行字节与追加前不一致（违反只追加不删除）")

    # 口径统一为"逐行字节拼接（不含换行）"，使追加前后历史内容可直接比对。
    prefix_sha_before = sha256_hex(b"".join(prefix_line_bytes))
    prefix_sha_after = sha256_hex(b"".join(after_line_bytes[:initial_lines]))
    all_records = parse_records_from_bytes(after_bytes)
    tail = verify_hash_chain(all_records)

    audit = AppendAudit(
        initial_lines=initial_lines,
        final_lines=final_lines,
        appended_count=appended_count,
        prefix_sha256_before=prefix_sha_before,
        prefix_sha256_after=prefix_sha_after,
        prefix_line_matches=prefix_line_matches,
        history_count_monotonic=final_lines >= initial_lines,
        history_content_hash_unchanged=(prefix_sha_before == prefix_sha_after),
        chain_valid=True,
        chain_length=len(all_records),
        chain_tail_hash=tail,
    )
    return chained, audit, all_records


def validate_triplet(point: FailurePoint) -> list[str]:
    """三要素必填校验，返回问题列表（空列表表示通过）。"""
    problems: list[str] = []
    if not is_valid_iso8601(point.timestamp_utc):
        problems.append("timestamp_utc 不是可解析的 ISO8601 带时区时间")
    if not str(point.description).strip():
        problems.append("description 原因描述为空")
    if point.cause_category not in CAUSE_CATEGORY_ENUM:
        problems.append(f"cause_category 不在允许分类集合：{point.cause_category!r}")
    if point.impact not in IMPACT_ENUM:
        problems.append(f"impact 影响面不在允许集合：{point.impact!r}")
    return problems


def validate_point_schema(point: FailurePoint) -> None:
    """完整 schema 校验；任一字段不合规即抛 FailureSchemaError。"""
    if not point.id.strip():
        raise FailureSchemaError("失败点缺少 id")
    triplet = validate_triplet(point)
    if triplet:
        raise FailureSchemaError(f"失败点 {point.id} 三要素不合规：" + "; ".join(triplet))
    if point.phase not in PHASE_ENUM:
        raise FailureSchemaError(f"失败点 {point.id} 阶段非法：{point.phase!r}")
    if point.severity not in SEVERITY_RANK:
        raise FailureSchemaError(f"失败点 {point.id} 严重度非法：{point.severity!r}")
    if point.status not in STATUS_ENUM:
        raise FailureSchemaError(f"失败点 {point.id} 状态非法：{point.status!r}")
    if not HEX64_RE.match(point.fingerprint):
        raise FailureSchemaError(f"失败点 {point.id} 指纹不是 64 位十六进制")
    if int(point.sequence) < 0:
        raise FailureSchemaError(f"失败点 {point.id} sequence 为负")


def build_failure_point(
    observation: Mapping[str, Any],
    index: int,
    *,
    default_source_step: str,
    default_phase: str,
) -> FailurePoint:
    """把一条输入观察转成合规的 FailurePoint（不含链字段）。"""
    obs = dict(observation)
    point_id = str(obs.get("id", "")).strip() or f"FP-{index + 1:04d}"
    timestamp = str(obs.get("timestamp_utc", obs.get("timestamp", "")))
    description = str(obs.get("description", obs.get("cause", "")))
    impact = str(obs.get("impact", ""))
    phase = str(obs.get("phase", default_phase))
    cause_category = str(obs.get("cause_category", "unknown"))
    blocks = bool(obs.get("blocks_downstream", False))
    severity = str(obs.get("severity", "")).strip()
    if severity not in SEVERITY_RANK:
        severity = severity_of(impact, blocks)
    status = str(obs.get("status", "open")).strip() or "open"

    point = FailurePoint(
        id=point_id,
        timestamp_utc=timestamp,
        source_step=str(obs.get("source_step", default_source_step)),
        phase=phase,
        cause_category=cause_category,
        description=description,
        impact=impact,
        severity=severity,
        evidence_ref=str(obs.get("evidence_ref", "")),
        status=status,
        sequence=0,
        fingerprint="",
        prev_hash="",
        record_hash="",
        duplicate=False,
        duplicate_of="",
    )
    point.fingerprint = compute_fingerprint(point)
    validate_point_schema(point)
    return point


def detect_duplicates(
    candidates: Sequence[FailurePoint],
    history: Sequence[FailurePoint],
) -> tuple[list[FailurePoint], list[DuplicateRecord]]:
    """同指纹重复检测：标记重复但保留历史、不删任何行。

    ``seen`` 先装载历史指纹；批次内先出现者登记指纹，后出现者判为重复。
    重复观测登记为 DuplicateRecord（含 matched_id），不加入待追加列表。
    """
    seen: dict[str, str] = {p.fingerprint: p.id for p in history if p.fingerprint}
    kept: list[FailurePoint] = []
    duplicates: list[DuplicateRecord] = []
    for point in candidates:
        if point.fingerprint in seen:
            point.duplicate = True
            point.duplicate_of = seen[point.fingerprint]
            duplicates.append(DuplicateRecord(
                incoming_id=point.id,
                fingerprint=point.fingerprint,
                matched_id=point.duplicate_of,
                impact=point.impact,
                cause_category=point.cause_category,
            ))
            continue
        seen[point.fingerprint] = point.id
        kept.append(point)
    return kept, duplicates


def compute_distribution(points: Sequence[FailurePoint]) -> Distribution:
    """多维分类统计 + 影响面分布 + 严重度分位数。"""
    by_impact = {key: 0 for key in sorted(IMPACT_ENUM)}
    by_severity = {key: 0 for key in SEVERITY_ENUM}
    by_status = {key: 0 for key in STATUS_ENUM}
    by_phase = {key: 0 for key in sorted(PHASE_ENUM)}
    by_cause: dict[str, int] = {}
    scores: list[float] = []
    for point in points:
        by_cause[point.cause_category] = by_cause.get(point.cause_category, 0) + 1
        by_impact[point.impact] = by_impact.get(point.impact, 0) + 1
        by_severity[point.severity] = by_severity.get(point.severity, 0) + 1
        by_status[point.status] = by_status.get(point.status, 0) + 1
        by_phase[point.phase] = by_phase.get(point.phase, 0) + 1
        scores.append(float(SEVERITY_RANK.get(point.severity, 0)))
    percentiles = {
        "p25": percentile(scores, 0.25),
        "p50": percentile(scores, 0.50),
        "p75": percentile(scores, 0.75),
    }
    return Distribution(
        total=len(points),
        by_cause_category=by_cause,
        by_impact=by_impact,
        by_severity=by_severity,
        by_status=by_status,
        by_phase=by_phase,
        severity_percentiles=percentiles,
    )


def transition_status(current: str, target: str) -> str:
    """状态机纯函数：仅允许 open->acknowledged->resolved；终态拒绝动作。"""
    if current not in STATUS_ENUM:
        raise StateTransitionError(f"未知当前状态：{current!r}")
    if target not in STATUS_ENUM:
        raise StateTransitionError(f"未知目标状态：{target!r}")
    allowed = ALLOWED_TRANSITIONS[current]
    if not allowed:
        raise StateTransitionError(f"终态 {current!r} 拒绝任何后续动作")
    if target not in allowed:
        raise StateTransitionError(f"非法状态转换：{current!r} -> {target!r}")
    return target


def apply_status_updates(
    points: Sequence[FailurePoint],
    updates: Sequence[Mapping[str, Any]] | None,
) -> list[StatusEvent]:
    """应用状态推进动作；非法/终态动作登记为 accepted=False，不改变任何记录。"""
    by_id = {point.id: point for point in points}
    events: list[StatusEvent] = []
    for index, item in enumerate(updates or [], 1):
        if not isinstance(item, dict):
            events.append(StatusEvent(
                to_status="", accepted=False,
                reason="状态更新条目不是对象", event_index=index))
            continue
        target_id = str(item.get("id", ""))
        target = str(item.get("target_status", ""))
        point = by_id.get(target_id)
        if point is None:
            events.append(StatusEvent(
                target_id=target_id, to_status=target, accepted=False,
                reason="目标 id 不在当前记录中", event_index=index))
            continue
        try:
            transition_status(point.status, target)
            events.append(StatusEvent(
                target_id=target_id, from_status=point.status, to_status=target,
                accepted=True, reason="", event_index=index))
        except StateTransitionError as exc:
            events.append(StatusEvent(
                target_id=target_id, from_status=point.status, to_status=target,
                accepted=False, reason=str(exc), event_index=index))
    return events


# ---------------------------------------------------------------------------
# 4. 配置、输入装载与上游血缘
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学默认参数，可被 config.json 通过 ctx.config_value() 覆盖。"""
    config = {
        "default_source_step": str(
            ctx.config_value("035_default_source_step", "034_pilot_experiment")),
        "default_phase": str(
            ctx.config_value("035_default_phase", "pilot_run")),
        "min_failures": int(ctx.config_value("035_min_failures", 1)),
        "duplicate_similarity_threshold": float(
            ctx.config_value("035_duplicate_similarity_threshold", 0.92)),
    }
    if config["default_phase"] not in PHASE_ENUM:
        raise ConfigError(f"默认阶段不在枚举内：{config['default_phase']!r}")
    if config["min_failures"] < 1:
        raise ConfigError("min_failures 必须 >= 1")
    if not 0.0 <= config["duplicate_similarity_threshold"] <= 1.0:
        raise ConfigError("duplicate_similarity_threshold 必须落在 [0, 1]")
    return config


def load_observations(ctx: Any) -> dict[str, Any]:
    """装载输入材料；缺输入/字段不全/合成标注缺失一律抛 EvidenceError 阻塞。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise MissingInputError(f"{INPUT_NAME} 必须是 JSON 对象")
    if ctx.is_selftest:
        if raw.get("synthetic") is not True or \
                "SYNTHETIC" not in str(raw.get("notice", "")):
            raise MissingInputError(
                "自检材料缺少 synthetic=true 或 SYNTHETIC 标注，拒绝执行")
    failures = raw.get("failures")
    if not isinstance(failures, list) or not failures:
        raise MissingInputError(f"{INPUT_NAME} 必须提供非空 failures 列表")
    ctx.require_fields(failures, list(TRIPLET_FIELDS), where=INPUT_NAME)
    return raw


# ---------------------------------------------------------------------------
# 5. 多格式渲染（结构化 JSON / CSV / Markdown / 核验 / 自测）
# ---------------------------------------------------------------------------


def render_csv_rows(points: Sequence[FailurePoint]) -> list[dict[str, Any]]:
    """CSV 明细行：每条失败点的全部字段（io.write_csv 按 CSV_FIELDS 取列）。"""
    return [point.to_dict() for point in points]


def render_summary_payload(view: FailureLogView) -> dict[str, Any]:
    """JSON 汇总：规格、总数、分布、追加审计、重复清单、状态事件、血缘。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "total": len(view.points),
        "distribution": view.distribution.to_dict(),
        "append_audit": view.audit.to_dict(),
        "duplicates": [d.to_dict() for d in view.duplicates],
        "status_events": [e.to_dict() for e in view.status_events],
        "chain_tail_hash": view.audit.chain_tail_hash,
        "data_origin": view.data_origin,
        "upstream_034_available": view.upstream_034_available,
        "upstream_034_evidence_refs": list(view.upstream_034_evidence_refs),
    }


def render_verification_payload(view: FailureLogView) -> dict[str, Any]:
    """核验记录：schema、枚举、三要素规则、链复核、状态机、追加/判重策略。"""
    records = [p.to_dict() for p in view.points]
    return {
        "step": STEP_NUM,
        "schema_fields": list(RECORD_FIELDS),
        "triplet_fields": list(TRIPLET_FIELDS),
        "impact_enum": sorted(IMPACT_ENUM),
        "cause_category_enum": sorted(CAUSE_CATEGORY_ENUM),
        "phase_enum": sorted(PHASE_ENUM),
        "severity_enum": list(SEVERITY_ENUM),
        "status_enum": list(STATUS_ENUM),
        "allowed_transitions": {k: sorted(v) for k, v in ALLOWED_TRANSITIONS.items()},
        "fingerprint_algorithm": FINGERPRINT_ALGORITHM,
        "record_hash_algorithm": RECORD_HASH_ALGORITHM,
        "genesis_hash": GENESIS_HASH,
        "append_policy": "open('a') 逐行 flush；禁止整体重写与删除历史行",
        "duplicate_policy": "同指纹标记 duplicate_of，保留历史、不删不改、不新增数据行",
        "chain_report": chain_report(records),
        "append_audit": view.audit.to_dict(),
        "state_machine": "open -> acknowledged -> resolved；resolved 为终态拒动作",
    }


def render_selftest_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录：总数、通过数、逐条用例。"""
    return {
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def render_markdown(view: FailureLogView) -> str:
    """Markdown 报告：规格、验收标准、审计、分布、明细、重复/状态事件、血缘。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# {spec.number} {spec.slug} · 预实验失败点清单",
        "",
        "> 本文件由结构化记录渲染，仅回写输入材料中的观察，不代写研究结论。",
        "",
        "## 1. 规格与验收标准",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["主产物", spec.artifact],
             ["验收标准", spec.acceptance],
             ["数据来源", view.data_origin]],
        ),
        "## 2. 只追加不删除 · 追加审计",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["追加前行数", view.audit.initial_lines],
             ["追加后行数", view.audit.final_lines],
             ["本次新增行数", view.audit.appended_count],
             ["前 N 行字节一致", view.audit.prefix_line_matches],
             ["历史内容哈希不变", view.audit.history_content_hash_unchanged],
             ["历史计数单调不减", view.audit.history_count_monotonic],
             ["哈希链复核", view.audit.chain_valid],
             ["链长度", view.audit.chain_length],
             ["链尾哈希", view.audit.chain_tail_hash],
             ["追加模式", view.audit.append_mode],
             ["重复观测数", view.audit.duplicate_count]],
        ),
        "## 3. 分类统计与影响面分布",
        "",
        io.markdown_table(
            ["影响面", "数量"],
            [[key, value] for key, value in sorted(view.distribution.by_impact.items())],
        ),
        io.markdown_table(
            ["原因分类", "数量"],
            [[key, value]
             for key, value in sorted(view.distribution.by_cause_category.items())],
        ),
        io.markdown_table(
            ["严重度", "数量"],
            [[key, value] for key, value in view.distribution.by_severity.items()],
        ),
        "## 4. 失败点明细",
        "",
    ]
    rows = [
        [p.id, p.timestamp_utc, p.source_step, p.phase, p.cause_category,
         p.impact, p.severity, p.status, p.sequence, p.record_hash[:12],
         p.evidence_ref, p.description]
        for p in view.points
    ]
    lines.append(io.markdown_table(
        ["ID", "UTC 时间", "来源步骤", "阶段", "原因分类", "影响面",
         "严重度", "状态", "行号", "记录哈希(前12)", "证据引用", "详细描述"],
        rows,
    ))
    lines.extend(["## 5. 重复观测（标记但保留历史，不删）", ""])
    if view.duplicates:
        lines.append(io.markdown_table(
            ["新观测 ID", "同指纹历史 ID", "影响面", "原因分类"],
            [[d.incoming_id, d.matched_id, d.impact, d.cause_category]
             for d in view.duplicates],
        ))
    else:
        lines.append("本次未检测到同指纹重复观测。")
        lines.append("")
    lines.extend(["## 6. 状态推进事件", ""])
    if view.status_events:
        lines.append(io.markdown_table(
            ["目标 ID", "原状态", "目标状态", "接受", "原因"],
            [[e.target_id, e.from_status, e.to_status, e.accepted, e.reason]
             for e in view.status_events],
        ))
    else:
        lines.append("本次输入未提供状态推进动作。")
        lines.append("")
    lines.extend([
        "## 7. 口径说明",
        "",
        "- 每个失败点均记录 UTC 时间、原因（分类 + 描述）与影响面枚举，"
        "三要素由程序逐条校验。",
        "- 主产物以追加模式逐行 flush 写入，历史行不删不改；哈希链逐条可复核，"
        "断链即报错。",
        "- 状态机仅约束状态推进动作，不改变任何已落盘记录。",
        f"- 数据来源：{view.data_origin}；上游 034 日志可用："
        f"{view.upstream_034_available}。",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 6. 确定性自测（不依赖外部文件/网络；临时文件由 tempfile 进程内自建自删）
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


def _sample_point(**overrides: Any) -> FailurePoint:
    """构造一条合规的最小失败点，供自测复用（非外部数据）。"""
    data = {
        "id": "FP-SELF-01",
        "timestamp_utc": "2026-11-10T08:15:00Z",
        "source_step": "034_pilot_experiment",
        "phase": "pilot_run",
        "cause_category": "encoding",
        "description": "CSV 导入编码声明与实际字节不一致导致解析中断",
        "impact": "data_integrity",
        "severity": "high",
        "evidence_ref": "034_pilot_logs/run_01.csv:line_12",
        "status": "open",
        "sequence": 0,
        "fingerprint": "",
        "prev_hash": "",
        "record_hash": "",
        "duplicate": False,
        "duplicate_of": "",
    }
    data.update(overrides)
    point = FailurePoint.from_dict(data)
    point.fingerprint = compute_fingerprint(point)
    return point


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖全部关键函数与已知参考值。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 35))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSONL))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("impact_enum_has_six", len(IMPACT_ENUM), 6))
    cases.append(_case("status_enum_exact", list(STATUS_ENUM),
                       ["open", "acknowledged", "resolved"]))
    cases.append(_case("genesis_hash_is_hex64",
                       bool(HEX64_RE.match(GENESIS_HASH)), True))

    # --- 文本规范化与编辑距离（含已知参考值） ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b\t c  "), "a b c"))
    cases.append(_case("fold_case_fullwidth", fold_case("ＡＢＣ"), "abc"))
    cases.append(_case("fold_case_ideographic_space",
                       fold_case("A\u3000B"), "a b"))
    cases.append(_case("normalize_cause_collapse",
                       normalize_cause("  CSV，导入！失败  "),
                       "csv导入失败"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("cause_similarity_identical",
                       cause_similarity("编码不一致", "编码不一致"), 1.0))
    cases.append(_case("cause_similarity_bounded",
                       0.0 <= cause_similarity("abc", "xyz") <= 1.0, True))

    # --- ISO8601 时间解析（三要素之一） ---
    cases.append(_case("iso_parse_z",
                       parse_iso8601("2026-11-10T08:15:00Z").isoformat(),
                       "2026-11-10T08:15:00+00:00"))
    cases.append(_case("iso_parse_offset",
                       parse_iso8601("2026-11-10T16:15:00+08:00").hour, 8))
    cases.append(_case("iso_valid_good", is_valid_iso8601("2026-01-02T03:04:05Z"), True))
    cases.append(_case("iso_valid_no_tz", is_valid_iso8601("2026-01-02T03:04:05"), False))
    cases.append(_case("iso_valid_garbage", is_valid_iso8601("not-a-date"), False))
    cases.append(_case("iso_valid_empty", is_valid_iso8601(""), False))
    cases.append(_case("iso_parse_bad_raises",
                       _expect_raises(lambda: parse_iso8601("2026-02-30T00:00:00Z"),
                                      FailureSchemaError), True))

    # --- SHA-256 与分位数（已知参考值 / 分布分位数） ---
    cases.append(_case("sha256_abc_reference", sha256_hex(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty_reference", sha256_hex(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_matches_io",
                       sha256_hex(b"035"), io.sha256_bytes(b"035")))
    cases.append(_case("percentile_p75", percentile([1, 2, 3, 4], 0.75), 3.25,
                       tolerance=1e-12))
    cases.append(_case("percentile_p50", percentile([1, 2, 3, 4], 0.50), 2.5,
                       tolerance=1e-12))
    cases.append(_case("percentile_single", percentile([7], 0.9), 7.0,
                       tolerance=1e-12))
    cases.append(_case("percentile_empty", percentile([], 0.5), 0.0))

    # --- 指纹与记录哈希 ---
    p1 = _sample_point()
    p2 = _sample_point(description="完全不同的另一处失败", impact="safety")
    cases.append(_case("fingerprint_deterministic",
                       compute_fingerprint(p1), compute_fingerprint(p1)))
    cases.append(_case("fingerprint_differs",
                       compute_fingerprint(p1) != compute_fingerprint(p2), True))
    cases.append(_case("fingerprint_hex64",
                       bool(HEX64_RE.match(compute_fingerprint(p1))), True))
    cases.append(_case("canonical_excludes_record_hash",
                       "record_hash" in canonical_for_hash({"record_hash": "x"}), False))
    linked = chain_record(p1, GENESIS_HASH)
    cases.append(_case("record_hash_hex64",
                       bool(HEX64_RE.match(linked.record_hash)), True))
    cases.append(_case("record_hash_recompute_stable",
                       recompute_record_hash(linked.to_dict()), linked.record_hash))
    cases.append(_case("chain_prev_is_genesis", linked.prev_hash, GENESIS_HASH))

    # --- 哈希链（断链即报错） ---
    single = [linked.to_dict()]
    two = [linked.to_dict(), chain_record(p2, linked.record_hash).to_dict()]
    cases.append(_case("chain_single_genesis", verify_hash_chain(single),
                       linked.record_hash))
    cases.append(_case("chain_two_linked",
                       verify_hash_chain(two), two[-1]["record_hash"]))
    cases.append(_case("chain_report_ok", chain_report(two)["ok"], True))
    tampered_prev = [dict(two[0]), dict(two[1])]
    tampered_prev[1]["prev_hash"] = GENESIS_HASH
    cases.append(_case("chain_tamper_prev_raises",
                       _expect_raises(lambda: verify_hash_chain(tampered_prev),
                                      HashChainError), True))
    tampered_hash = [dict(two[0]), dict(two[1])]
    tampered_hash[1]["record_hash"] = "a" * 64
    cases.append(_case("chain_tamper_hash_raises",
                       _expect_raises(lambda: verify_hash_chain(tampered_hash),
                                      HashChainError), True))
    cases.append(_case("chain_report_broken_flag",
                       chain_report(tampered_prev)["ok"], False))

    # --- 真正追加写 + 追加前后不变性（tempfile 进程内自建自删） ---
    with tempfile.TemporaryDirectory(prefix="s035_selftest_") as tmp:
        tmp_path = _Path(tmp) / "failures.jsonl"
        b1 = _sample_point(id="FP-A")
        b1.sequence = 1
        l1 = chain_record(b1, GENESIS_HASH)
        line1 = io.dumps_json(l1.to_dict(), pretty=False)
        cases.append(_case("append_creates_file",
                           append_jsonl_records(tmp_path, [line1]), 1))
        cases.append(_case("append_file_exists", tmp_path.is_file(), True))
        first_bytes = tmp_path.read_bytes()
        cases.append(_case("append_line_count",
                           len(split_jsonl_line_bytes(first_bytes)), 1))
        b2 = _sample_point(id="FP-B", description="第二处独立失败")
        b2.sequence = 2
        l2 = chain_record(b2, l1.record_hash)
        line2 = io.dumps_json(l2.to_dict(), pretty=False)
        written2 = append_jsonl_records(tmp_path, [line2])
        second_bytes = tmp_path.read_bytes()
        cases.append(_case("append_returns_written_count", written2, 1))
        cases.append(_case("append_prefix_bytes_unchanged",
                           second_bytes.startswith(first_bytes), True))
        cases.append(_case("append_second_batch_line_count",
                           len(split_jsonl_line_bytes(second_bytes)), 2))
        cases.append(_case("append_no_crlf", b"\r\n" in second_bytes, False))

        # append_only_write 组合校验（在已有 2 行基础上再追加 1 行）
        prefix_bytes = second_bytes
        prefix_lines = split_jsonl_line_bytes(prefix_bytes)
        history = parse_records_from_bytes(prefix_bytes)
        b3 = _sample_point(id="FP-C", description="第三处独立失败")
        chained, audit, all_records = append_only_write(
            tmp_path, [b3], prefix_bytes=prefix_bytes,
            prefix_line_bytes=prefix_lines, history_records=history)
        cases.append(_case("append_only_write_initial_final",
                           (audit.initial_lines, audit.final_lines,
                            audit.appended_count), (2, 3, 1)))
        cases.append(_case("append_only_write_prefix_matches",
                           audit.prefix_line_matches, True))
        cases.append(_case("append_only_write_chain_valid",
                           audit.chain_valid, True))
        cases.append(_case("append_only_write_monotonic",
                           audit.history_count_monotonic, True))
        cases.append(_case("append_only_write_history_hash_unchanged",
                           audit.history_content_hash_unchanged, True))
        cases.append(_case("append_only_write_chain_linked",
                           chained[0].prev_hash, history[-1]["record_hash"]))
        cases.append(_case("append_only_write_all_records",
                           len(all_records), 3))

    # --- 三要素必填校验 ---
    cases.append(_case("triplet_ok", validate_triplet(_sample_point()), []))
    cases.append(_case("triplet_bad_time",
                       "timestamp_utc" in " ".join(
                           validate_triplet(_sample_point(timestamp_utc="bad"))), True))
    cases.append(_case("triplet_empty_cause",
                       any("description" in x for x in
                           validate_triplet(_sample_point(description="  "))), True))
    cases.append(_case("triplet_bad_cause_category",
                       any("cause_category" in x for x in
                           validate_triplet(_sample_point(cause_category="nope"))), True))
    cases.append(_case("triplet_bad_impact",
                       any("impact" in x for x in
                           validate_triplet(_sample_point(impact="unknown_impact"))), True))
    cases.append(_case("triplet_impact_in_enum",
                       _sample_point(impact="schedule").impact in IMPACT_ENUM, True))
    cases.append(_case("triplet_three_problems",
                       len(validate_triplet(_sample_point(
                           timestamp_utc="x", description="",
                           cause_category="z", impact="q"))), 4))

    # --- 观察构造与 schema ---
    observation = {
        "id": "FP-0009", "timestamp_utc": "2026-11-11T09:30:00Z",
        "source_step": "034_pilot_experiment", "phase": "pilot_analysis",
        "cause_category": "calibration", "description": "天平未预热导致读数漂移",
        "impact": "scientific_validity", "evidence_ref": "034_logs/balance.txt:3",
        "blocks_downstream": False,
    }
    built = build_failure_point(observation, 8,
                                default_source_step="034_pilot_experiment",
                                default_phase="pilot_run")
    cases.append(_case("build_fields_complete",
                       all(k in built.to_dict() for k in RECORD_FIELDS), True))
    cases.append(_case("build_severity", built.severity, "high"))
    cases.append(_case("build_status_default_open", built.status, "open"))
    cases.append(_case("build_fingerprint_hex64",
                       bool(HEX64_RE.match(built.fingerprint)), True))
    auto = build_failure_point(
        {"timestamp_utc": "2026-11-11T09:30:00Z", "cause_category": "software",
         "description": "自动编号", "impact": "operational"},
        2, default_source_step="034_pilot_experiment", default_phase="pilot_run")
    cases.append(_case("build_auto_id", auto.id, "FP-0003"))
    cases.append(_case("validate_schema_bad_status_raises",
                       _expect_raises(
                           lambda: validate_point_schema(_sample_point(status="bogus")),
                           FailureSchemaError), True))

    # --- 重复指纹检测（标记但保留历史，不删） ---
    h1 = _sample_point(id="FP-H1")
    h1.fingerprint = compute_fingerprint(h1)
    new_only = _sample_point(id="FP-N1", description="全新独立失败")
    new_only.fingerprint = compute_fingerprint(new_only)
    kept_a, dups_a = detect_duplicates([new_only], [h1])
    cases.append(_case("dedup_no_duplicate", (len(kept_a), len(dups_a)), (1, 0)))
    same = _sample_point(id="FP-N2")
    same.fingerprint = compute_fingerprint(same)
    history_before = [h1]
    kept_b, dups_b = detect_duplicates([same], history_before)
    cases.append(_case("dedup_marks_duplicate", len(dups_b), 1))
    cases.append(_case("dedup_duplicate_of_points_to_original",
                       dups_b[0].matched_id, "FP-H1"))
    cases.append(_case("dedup_history_list_untouched",
                       len(history_before) == 1
                       and history_before[0].id == "FP-H1", True))
    cases.append(_case("dedup_duplicate_not_appended", len(kept_b), 0))
    batch_dup = _sample_point(id="FP-N3", description="批次内重复")
    batch_dup.fingerprint = compute_fingerprint(batch_dup)
    batch_dup2 = _sample_point(id="FP-N4", description="批次内重复")
    batch_dup2.fingerprint = compute_fingerprint(batch_dup2)
    kept_c, dups_c = detect_duplicates([batch_dup, batch_dup2], [])
    cases.append(_case("dedup_inbatch_duplicate",
                       (len(kept_c), len(dups_c)), (1, 1)))
    cases.append(_case("dedup_inbatch_matched_first",
                       dups_c[0].matched_id, "FP-N3"))

    # --- 分类统计与影响面分布 ---
    stat_points = [
        _sample_point(id="S1", impact="data_integrity", cause_category="encoding",
                      severity="high", status="open"),
        _sample_point(id="S2", impact="safety", cause_category="calibration",
                      severity="critical", status="resolved"),
        _sample_point(id="S3", impact="data_integrity", cause_category="software",
                      severity="high", status="acknowledged"),
    ]
    dist = compute_distribution(stat_points)
    cases.append(_case("distribution_total", dist.total, 3))
    cases.append(_case("distribution_impact_all_keys",
                       set(dist.by_impact) == set(IMPACT_ENUM), True))
    cases.append(_case("distribution_impact_sum",
                       sum(dist.by_impact.values()), 3))
    cases.append(_case("distribution_cause_counts",
                       dist.by_cause_category.get("encoding", 0), 1))
    cases.append(_case("distribution_percentiles_p75",
                       dist.severity_percentiles["p75"], 3.5, tolerance=1e-12))
    cases.append(_case("severity_of_blocks",
                       severity_of("operational", True), "high"))
    cases.append(_case("severity_of_safety",
                       severity_of("safety", False), "critical"))

    # --- 状态机（终态拒动作） ---
    cases.append(_case("transition_open_to_ack",
                       transition_status("open", "acknowledged"), "acknowledged"))
    cases.append(_case("transition_ack_to_resolved",
                       transition_status("acknowledged", "resolved"), "resolved"))
    cases.append(_case("transition_terminal_rejected",
                       _expect_raises(
                           lambda: transition_status("resolved", "open"),
                           StateTransitionError), True))
    cases.append(_case("transition_open_to_resolved_rejected",
                       _expect_raises(
                           lambda: transition_status("open", "resolved"),
                           StateTransitionError), True))
    cases.append(_case("transition_unknown_status_raises",
                       _expect_raises(
                           lambda: transition_status("open", "bogus"),
                           StateTransitionError), True))
    ev_ok = apply_status_updates(
        [_sample_point(id="E1", status="open")],
        [{"id": "E1", "target_status": "acknowledged"}])
    cases.append(_case("apply_updates_accepted", ev_ok[0].accepted, True))
    ev_terminal = apply_status_updates(
        [_sample_point(id="E2", status="resolved")],
        [{"id": "E2", "target_status": "acknowledged"}])
    cases.append(_case("apply_updates_terminal_rejected",
                       ev_terminal[0].accepted, False))
    ev_missing = apply_status_updates(
        [], [{"id": "MISS", "target_status": "acknowledged"}])
    cases.append(_case("apply_updates_missing_id",
                       ev_missing[0].accepted, False))

    # --- dataclass JSON 往返一致 ---
    rt_point = linked
    cases.append(_case("roundtrip_failure_point",
                       FailurePoint.from_dict(rt_point.to_dict()).to_dict(),
                       rt_point.to_dict()))
    rt_audit = AppendAudit(initial_lines=2, final_lines=3, appended_count=1,
                           chain_valid=True, chain_tail_hash="b" * 64)
    cases.append(_case("roundtrip_append_audit",
                       AppendAudit.from_dict(rt_audit.to_dict()).to_dict(),
                       rt_audit.to_dict()))
    cases.append(_case("roundtrip_distribution",
                       Distribution.from_dict(dist.to_dict()).to_dict(),
                       dist.to_dict()))
    rt_event = StatusEvent(target_id="E1", from_status="open",
                           to_status="acknowledged", accepted=True, event_index=1)
    cases.append(_case("roundtrip_status_event",
                       StatusEvent.from_dict(rt_event.to_dict()).to_dict(),
                       rt_event.to_dict()))
    rt_dup = DuplicateRecord(incoming_id="X", fingerprint="c" * 64,
                             matched_id="H", impact="safety",
                             cause_category="instrument")
    cases.append(_case("roundtrip_duplicate_record",
                       DuplicateRecord.from_dict(rt_dup.to_dict()).to_dict(),
                       rt_dup.to_dict()))
    view = FailureLogView(
        points=[rt_point], audit=rt_audit, distribution=dist,
        duplicates=[rt_dup], status_events=[rt_event],
        data_origin="SYNTHETIC_SELFTEST", upstream_034_available=False,
        upstream_034_evidence_refs=["034_logs/run_01.jsonl"])
    cases.append(_case("roundtrip_log_view",
                       FailureLogView.from_dict(view.to_dict()).to_dict(),
                       view.to_dict()))

    # --- 多格式渲染（标准解析器可回读） ---
    csv_rows = render_csv_rows([rt_point, linked])
    cases.append(_case("csv_rows_count", len(csv_rows), 2))
    with tempfile.TemporaryDirectory(prefix="s035_render_") as tmp:
        tmp_path = _Path(tmp)
        csv_path = tmp_path / "rows.csv"
        io.write_csv(csv_path, csv_rows, fieldnames=CSV_FIELDS)
        read_back = io.read_csv(csv_path)
        cases.append(_case("csv_roundtrip_via_io", len(read_back), 2))
        cases.append(_case("csv_header_complete",
                           list(read_back[0].keys()) == list(CSV_FIELDS), True))
        summary_path = tmp_path / "summary.json"
        io.write_json(summary_path, render_summary_payload(view))
        summary = io.read_json(summary_path)
        cases.append(_case("summary_payload_total", summary["total"], 1))
        md = render_markdown(view)
        cases.append(_case("markdown_contains_ids",
                           all(p.id in md for p in view.points), True))
        cases.append(_case("markdown_declares_origin",
                           view.data_origin in md, True))
        cases.append(_case("markdown_states_acceptance",
                           spec_of(STEP_NUM).acceptance[:10] in md, True))
        verification = render_verification_payload(view)
        cases.append(_case("verification_payload_structure",
                           all(k in verification for k in
                               ("schema_fields", "chain_report", "allowed_transitions",
                                "append_policy", "duplicate_policy")), True))
        cases.append(_case("verification_chain_report_ok",
                           verification["chain_report"]["ok"], True))
        jsonl_lines = render_jsonl_lines([rt_point])
        cases.append(_case("jsonl_line_parseable",
                           isinstance(json.loads(jsonl_lines[0]), dict), True))
        selftest_payload = render_selftest_payload(cases)
        cases.append(_case("selftest_payload_counts",
                           (selftest_payload["total"],
                            selftest_payload["passed"]),
                           (len(cases), len(cases))))

    # --- 综合 ---
    cases.append(_case("selftest_case_count_ge_40", len(cases) >= 40, True))
    cases.append(_case("all_cases_passed",
                       all(c["passed"] for c in cases), True))
    return cases


# ---------------------------------------------------------------------------
# 7. 步骤实现
# ---------------------------------------------------------------------------


class Step035(Step):
    """035 failure_point_log：把预实验失败点写成 append-only 的可复核证据链。"""

    SPEC_NUM = 35  # 与 steps_data.py 的 num=35 对应（审计按字面量校验）
    requires_human = False
    description = ("校验失败点三要素，做真正追加写、哈希链复核与只追加不删除断言，"
                   "输出 JSONL/JSON/CSV/Markdown 多格式产物")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.raw_input: dict[str, Any] = {}
        self.view: FailureLogView | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_available: bool = False
        self.upstream_evidence_refs: list[str] = []

    def _load(self) -> None:
        """装载输入材料，并如实记录可选上游 034 日志是否可用。"""
        self.config = effective_config(self.ctx)
        self.raw_input = load_observations(self.ctx)
        view = self.ctx.upstream(UPSTREAM_NUM, optional=True)
        self.upstream_available = view is not None
        self.upstream_evidence_refs = []
        if view is not None:
            try:
                self.upstream_evidence_refs = [
                    f.name for f in view.files("*.jsonl")[:5]
                ]
            except MissingInputError:
                self.upstream_evidence_refs = []

    def _build(self) -> None:
        """构造失败点、判重、真正追加、链复核、分布统计，组装视图。"""
        main_path = self.store.resolve(ARTIFACT_JSONL)
        prefix_bytes = main_path.read_bytes() if main_path.is_file() else b""
        prefix_line_bytes = split_jsonl_line_bytes(prefix_bytes)
        history_records = parse_records_from_bytes(prefix_bytes)
        if history_records:
            verify_hash_chain(history_records)

        history_points = [FailurePoint.from_dict(r) for r in history_records]
        observations = self.raw_input["failures"]
        min_failures = int(self.config["min_failures"])
        if len(observations) < min_failures:
            raise MissingInputError(
                f"输入失败点 {len(observations)} 条，少于要求的 {min_failures} 条")

        candidates = [
            build_failure_point(
                obs, index,
                default_source_step=str(self.config["default_source_step"]),
                default_phase=str(self.config["default_phase"]))
            for index, obs in enumerate(observations)
        ]
        kept, duplicates = detect_duplicates(candidates, history_points)

        chained, audit, all_records = append_only_write(
            main_path, kept,
            prefix_bytes=prefix_bytes,
            prefix_line_bytes=prefix_line_bytes,
            history_records=history_records,
        )
        audit.duplicate_count = len(duplicates)
        points = [FailurePoint.from_dict(r) for r in all_records]
        distribution = compute_distribution(points)
        status_events = apply_status_updates(
            points, self.raw_input.get("status_updates", []))

        data_origin = ("SYNTHETIC_SELFTEST" if self.ctx.is_selftest
                       else "RESEARCHER_INPUT")
        self.view = FailureLogView(
            points=points,
            audit=audit,
            distribution=distribution,
            duplicates=duplicates,
            status_events=status_events,
            data_origin=data_origin,
            upstream_034_available=self.upstream_available,
            upstream_034_evidence_refs=self.upstream_evidence_refs,
        )

    def _write(self) -> list[Any]:
        """写多格式产物；主产物已由 append_only_write 以追加模式落盘。"""
        store = self.store
        self.selftest_results = self_test()
        assert self.view is not None
        view = self.view
        written: list[Any] = []

        # 主产物登记进产物仓库（manifest 与 IMPLEMENTATION.md 可见），
        # 但内容早已由 open('a') 追加写就，绝不在此整体重写。
        main_path = store.resolve(ARTIFACT_JSONL)
        store._record(main_path)
        written.append(main_path)

        written.append(store.write_json(
            ARTIFACT_SUMMARY, render_summary_payload(view)))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_csv_rows(view.points), fieldnames=CSV_FIELDS))
        written.append(store.write_text(ARTIFACT_MD, render_markdown(view)))
        written.append(store.write_json(
            ARTIFACT_APPEND_AUDIT, view.audit.to_dict()))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(view)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_selftest_payload(self.selftest_results)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=UPSTREAM_NUM)
        self._load()
        self._build()
        written = self._write()
        assert self.view is not None
        view = self.view
        return self.ctx.result(
            artifacts=written,
            metrics={
                "failure_count": len(view.points),
                "appended_count": view.audit.appended_count,
                "initial_lines": view.audit.initial_lines,
                "final_lines": view.audit.final_lines,
                "chain_valid": view.audit.chain_valid,
                "chain_tail_hash": view.audit.chain_tail_hash,
                "duplicate_count": len(view.duplicates),
                "prefix_line_matches": view.audit.prefix_line_matches,
                "history_count_monotonic": view.audit.history_count_monotonic,
                "history_content_hash_unchanged":
                    view.audit.history_content_hash_unchanged,
                "distribution": view.distribution.to_dict(),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_034_available": self.upstream_available,
                "upstream_034_evidence_refs": self.upstream_evidence_refs,
                "data_origin": view.data_origin,
            },
            note="失败点三要素逐条校验；主产物 open('a') 逐行 flush 追加，"
                 "历史行不删不改，哈希链逐条可复核，断链即报错",
        )

    def _checks(self) -> list[Check]:
        """把 035 验收标准逐条转成基于产物内容/真实复算的复核断言。"""
        checks: list[Check] = []
        view = self.view
        if view is None:
            return [Check("view_built", False, "失败点视图未构建")]

        main_path = self.store.resolve(ARTIFACT_JSONL)
        records: list[dict[str, Any]] = []
        if main_path.is_file():
            records = parse_records_from_bytes(main_path.read_bytes())

        checks.append(Check(
            "main_jsonl_nonempty",
            bool(records) and main_path.is_file(),
            f"主产物 JSONL 记录数 {len(records)}", ARTIFACT_JSONL))
        checks.append(Check(
            "every_record_has_full_schema",
            bool(records) and all(
                set(RECORD_FIELDS).issubset(set(r)) for r in records),
            "每条记录含 ID/UTC 时间/来源步骤/阶段/原因分类/描述/影响面/"
            "严重度/证据引用/状态及链字段", ARTIFACT_JSONL))
        checks.append(Check(
            "every_failure_has_parsable_time",
            bool(records) and all(is_valid_iso8601(r.get("timestamp_utc", ""))
                                  for r in records),
            "每个失败点时间均为可解析的 ISO8601 带时区时间", ARTIFACT_JSONL))
        checks.append(Check(
            "every_failure_has_cause",
            bool(records) and all(
                str(r.get("description", "")).strip()
                and r.get("cause_category", "") in CAUSE_CATEGORY_ENUM
                for r in records),
            "每个失败点原因描述非空且原因分类合法", ARTIFACT_JSONL))
        checks.append(Check(
            "every_failure_has_impact_in_enum",
            bool(records) and all(r.get("impact", "") in IMPACT_ENUM
                                  for r in records),
            "每个失败点影响面属于允许枚举集合", ARTIFACT_JSONL))
        checks.append(Check(
            "every_record_hash_fields_hex64",
            bool(records) and all(
                bool(HEX64_RE.match(str(r.get("prev_hash", ""))))
                and bool(HEX64_RE.match(str(r.get("record_hash", ""))))
                for r in records),
            "每条 prev_hash/record_hash 均为 64 位十六进制", ARTIFACT_JSONL))

        chain = chain_report(records)
        checks.append(Check(
            "hash_chain_intact",
            chain["ok"],
            f"哈希链复核长度 {chain['length']}，"
            f"断链信息 {chain['broken_at']}", ARTIFACT_JSONL))

        audit_payload = self.store.read_json(ARTIFACT_APPEND_AUDIT)
        audit = AppendAudit.from_dict(audit_payload)
        checks.append(Check(
            "append_final_equals_initial_plus_new",
            audit.final_lines == audit.initial_lines + audit.appended_count,
            f"追加后 {audit.final_lines} = 追加前 {audit.initial_lines} "
            f"+ 新增 {audit.appended_count}", ARTIFACT_APPEND_AUDIT))
        checks.append(Check(
            "append_prefix_lines_byte_identical",
            audit.prefix_line_matches and audit.history_content_hash_unchanged,
            "前 N 行字节完全一致、历史内容哈希不变", ARTIFACT_APPEND_AUDIT))
        checks.append(Check(
            "append_history_count_monotonic",
            audit.history_count_monotonic and len(records) >= audit.initial_lines,
            "历史行计数单调不减（只追加不删除）", ARTIFACT_APPEND_AUDIT))
        checks.append(Check(
            "append_uses_true_append_mode",
            audit.append_mode == APPEND_MODE,
            "主产物以 open('a') 逐行 flush 追加，未整体重写覆盖",
            ARTIFACT_APPEND_AUDIT))
        checks.append(Check(
            "append_audit_chain_valid",
            audit.chain_valid and audit.chain_length == len(records),
            f"审计记录链有效，链长 {audit.chain_length}",
            ARTIFACT_APPEND_AUDIT))
        checks.append(Check(
            "history_rows_never_removed",
            len(records) == audit.final_lines
            and audit.prefix_sha256_before == audit.prefix_sha256_after,
            "读回行数与审计一致，历史前缀 SHA-256 前后相同",
            ARTIFACT_APPEND_AUDIT))

        summary = self.store.read_json(ARTIFACT_SUMMARY)
        duplicate_rows = summary.get("duplicates", [])
        checks.append(Check(
            "duplicates_marked_not_deleted",
            bool(duplicate_rows) and all(
                bool(d.get("duplicate_of") or d.get("matched_id"))
                for d in duplicate_rows),
            f"重复观测 {len(duplicate_rows)} 条均标记 duplicate_of 且历史保留",
            ARTIFACT_SUMMARY))
        checks.append(Check(
            "no_duplicate_data_rows_in_jsonl",
            len({r.get("fingerprint", "") for r in records}) == len(records),
            "主产物无同指纹重复数据行（重复只登记不追加）", ARTIFACT_JSONL))

        distribution = Distribution.from_dict(summary["distribution"])
        checks.append(Check(
            "impact_distribution_sums_to_total",
            sum(distribution.by_impact.values()) == distribution.total
            == len(records),
            f"影响面分布合计 {sum(distribution.by_impact.values())} "
            f"等于记录数 {len(records)}", ARTIFACT_SUMMARY))
        checks.append(Check(
            "cause_distribution_sums_to_total",
            sum(distribution.by_cause_category.values()) == len(records),
            "原因分类统计合计等于记录数", ARTIFACT_SUMMARY))

        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "csv_row_count_matches_jsonl",
            len(csv_rows) == len(records),
            f"CSV 行数 {len(csv_rows)} 应等于 JSONL 记录数 {len(records)}",
            ARTIFACT_CSV))

        try:
            report_text = self.store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            report_text = ""
        checks.append(Check(
            "markdown_contains_all_ids_and_origin",
            bool(report_text)
            and all(p.id in report_text for p in view.points)
            and view.data_origin in report_text,
            "Markdown 报告含全部失败点 ID 与数据来源", ARTIFACT_MD))
        checks.append(Check(
            "markdown_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))

        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        checks.append(Check(
            "verification_chain_report_ok",
            bool(verification.get("chain_report", {}).get("ok", False))
            and "allowed_transitions" in verification,
            "核验记录声明链复核通过并登记状态机", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "status_machine_terminal_rejects",
            ALLOWED_TRANSITIONS["resolved"] == frozenset()
            and bool(_expect_raises(
                lambda: transition_status("resolved", "open"),
                StateTransitionError)),
            "resolved 为终态，拒绝任何后续动作", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step035


# ---------------------------------------------------------------------------
# 8. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 035 failure_point_log：失败点 append-only 证据链")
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
