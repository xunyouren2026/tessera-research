# -*- coding: utf-8 -*-
"""步骤 056/100 · experiment_protocol（实验协议冻结、复算与完整性守卫）。

规格（唯一来源：项目根 steps_data.py 的 num=56 条目，本模块不复制假规格）：
    职责  : 确认实验协议：轮次、条件、重试规则
    输入  : 055（本实现从结构化输入 056_input.json 读取协议条目与记录）
    输出  : 实验协议（冻结版）
    产物  : outputs/056_protocol.md
    验收  : 协议先于执行冻结；重试/失败规则成文；协议变更需记录理由

本模块做的是一件真实、有限、可验证的软件工作：把「协议 schema + 冻结
时间戳 + 执行记录时间戳 + 重试/失败规则 + 变更记录 + 冻结后观测状态」
变成可解析、可规范化、可复算、可拦截、带 SHA-256 指纹、带程序化验收的
冻结协议。核心是四条硬约束的程序化实现：

    1. 协议先于执行冻结：冻结时刻必须【严格早于】所有执行记录时间戳。
       所有时间戳经 ISO8601 解析 + 时区规范化（折算到 UTC 的 unix 秒）后再比较，
       任何一条执行记录不晚于冻结时刻即抛 FreezeOrderViolation，判不合格。
    2. 重试/失败规则成文：最大重试次数、退避策略、可重试/不可重试错误类别、
       失败记录格式、是否继续后续样本等字段全部必填校验并做逻辑一致性检查，
       退避调度与重试决策可逐条复算。
    3. 协议变更需记录理由：变更记录（变更 ID / 前后值 / 理由 / 申请人 / 审批 /
       时间）中理由非空且审批存在才允许；冻结后缺理由或缺审批的变更一律被
       检测并【拦截】（不生效、登记拦截原因、不推进状态机）。
    4. 冻结内容 SHA-256 指纹 + 冻结后篡改检测：冻结载荷计算指纹，冻结后的
       任何字段改动若没有一条「已受理」变更记录覆盖，即判定为篡改并拦截
       （有效协议回退到 冻结载荷 + 已受理变更 的重构结果）。

它明确不做、也绝不伪装做的事：
    * 不代替研究者制定实验方案、轮次或参数。所有条目来自
      ``selftest_inputs/056_input.json``（自检）或 ``inputs/056_input.json``（真实），
      缺输入即由框架抛 EvidenceError 阻塞，绝不兜底造数。
    * 不把「格式/时序/指纹自洽」谎称为「实验已被真实执行」。执行记录时间戳
      是录入值，程序只做解析、规范化、比较与复算。
    * 不假装程序能替人审批。变更的「审批」是录入字段，程序只校验其存在性，
      不判断审批是否恰当；缺审批即拦截。
    * 不把合成自检材料冒充科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外不依赖第三方包。ISO8601 解析、时区规范化、编辑距离、
分位数、受限算术表达式求值、字段路径读写、指纹哈希链、篡改差分、状态机、
多格式渲染与确定性自测，全部在本文件内用标准库真实实现。可直接单跑：

    python 056_experiment_protocol/s056_experiment_protocol.py --self-test
    python 056_experiment_protocol/s056_experiment_protocol.py --list-tests
    python 056_experiment_protocol/s056_experiment_protocol.py --selftest
    python -m research_agent run 056 --selftest
"""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（056_experiment_protocol/），不是 Python 包。
# 加入项目根，使 `python 056_experiment_protocol/s056_experiment_protocol.py --self-test`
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

STEP_NUM = 56
SLUG = "experiment_protocol"

ARTIFACT_MD = "056_protocol.md"
ARTIFACT_PROTOCOL_JSON = "056_protocol.json"
ARTIFACT_PARAMS_CSV = "056_parameters.csv"
ARTIFACT_EXEC_CSV = "056_execution_records.csv"
ARTIFACT_CHANGES_JSONL = "056_changes.jsonl"
ARTIFACT_FREEZE_JSON = "056_freeze_record.json"
ARTIFACT_FINGERPRINT_JSONL = "056_fingerprint_chain.jsonl"
ARTIFACT_STATE_JSONL = "056_state_transitions.jsonl"
ARTIFACT_INTEGRITY_JSON = "056_integrity.json"
ARTIFACT_SELFTEST = "056_self_test.json"
ARTIFACT_VERIFICATION = "056_verification.json"

INPUT_NAME = "056_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
UPSTREAM_NUM = 55

# 方法学参数默认值：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_MAX_RETRIES_CAP = 20
DEFAULT_MIN_SECTIONS = 9
DEFAULT_MIN_PARAMS = 1
DEFAULT_MIN_EXEC_RECORDS = 1
DEFAULT_MIN_CHANGE_RECORDS = 1
DEFAULT_MIN_FAILURE_FIELDS = 6
DEFAULT_STRICT_FREEZE = True
DEFAULT_DURATION_P95 = 0.95

# 协议 schema 的 9 个必填组件（对应「版本/冻结时间戳/数据集与划分/参数/
# 种子/评价指标/系统清单/运行顺序/停止条件」）。
SCHEMA_COMPONENTS = (
    "version", "freeze_timestamp", "dataset_and_split", "parameters",
    "seed", "evaluation_metrics", "system_inventory", "run_order",
    "stopping_conditions",
)

# 允许的退避策略（确定性、可复算）。
BACKOFF_STRATEGIES = ("constant", "linear", "exponential", "exponential_jitter")

# 受控错误类别枚举：可重试/不可重试类别必须取自该集合，且互不相交。
KNOWN_ERROR_CATEGORIES = (
    "timeout", "rate_limit", "transient_network", "resource_busy",
    "invalid_input", "schema_mismatch", "permission_denied",
    "out_of_memory", "assertion_failed", "parse_error",
)

# 失败记录格式必须包含的最小字段集合。
MANDATORY_FAILURE_FIELDS = (
    "record_id", "timestamp", "sample_id", "attempt", "error_category", "status",
)

# 状态机：允许的迁移表与终态集合。
ALLOWED_TRANSITIONS: dict[tuple[str, str], str] = {
    ("draft", "freeze"): "frozen",
    ("frozen", "amend"): "amended",
    ("amended", "amend"): "amended",
    ("frozen", "seal"): "sealed",
    ("amended", "seal"): "sealed",
}
TERMINAL_STATES = ("sealed",)
STATE_NAMES = ("draft", "frozen", "amended", "sealed")

# ISO8601 时间戳正则：日期 + T/空格 + 时分秒 + 可选小数秒 + 可选时区。
_ISO_RE = re.compile(
    r"^\s*(\d{4})-(\d{2})-(\d{2})[Tt ](\d{2}):(\d{2}):(\d{2})"
    r"(?:\.(\d{1,6}))?\s*(Z|z|[+-]\d{2}:?\d{2})?\s*$"
)
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_PATH_PART_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$|^\d+$")

PARAM_CSV_FIELDS = (
    "key", "declared_value", "derivation", "unit", "recomputed_value",
    "recompute_match", "recompute_error",
)
EXEC_CSV_FIELDS = (
    "record_id", "sample_id", "started_at_raw", "ended_at_raw",
    "started_at_utc", "ended_at_utc", "offset_minutes", "explicit_tz",
    "duration_seconds", "status", "attempt", "error_category", "retry_class",
)
CHANGE_JSONL_FIELDS = (
    "change_id", "field", "before_value", "after_value", "reason",
    "applicant", "approver", "approved_at", "timestamp", "status",
    "intercept_reason", "change_magnitude",
)

# ---------------------------------------------------------------------------
# 1. 领域异常类（区分「输入不合规」与「程序/完整性错误」）
# ---------------------------------------------------------------------------


class ProtocolSchemaError(RuntimeError):
    """协议 schema / 时间戳 / 参数推导等输入不合规。不是程序 bug。"""


class FreezeOrderViolation(RuntimeError):
    """冻结时刻未严格早于所有执行记录时间戳——协议先于执行冻结被违反。"""


class RetryRuleError(RuntimeError):
    """重试/失败规则字段缺失或逻辑不一致。"""


class ChangeRecordError(RuntimeError):
    """变更记录结构不合规（用于显式构造拦截路径时的防御性异常）。"""


class TamperDetected(RuntimeError):
    """冻结后存在未被已受理变更覆盖的字段改动——完整性被破坏。"""


class StateMachineError(RuntimeError):
    """非法状态迁移，或在终态上尝试动作。"""


# ---------------------------------------------------------------------------
# 2. 领域数据模型（每个带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class TimestampSpec:
    """一个经 ISO8601 解析 + 时区规范化后的时间戳。

    ``unix_seconds`` 是折算到 UTC 后的绝对秒数，是比较冻结时序的唯一基准；
    ``offset_minutes`` 记录原始时区偏移，``explicit_tz`` 标记是否显式带时区。
    """

    raw: str = ""
    utc_iso: str = ""
    offset_minutes: int = 0
    explicit_tz: bool = False
    unix_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "utc_iso": self.utc_iso,
            "offset_minutes": int(self.offset_minutes),
            "explicit_tz": bool(self.explicit_tz),
            "unix_seconds": float(self.unix_seconds),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TimestampSpec":
        return cls(
            raw=str(payload.get("raw", "")),
            utc_iso=str(payload.get("utc_iso", "")),
            offset_minutes=int(payload.get("offset_minutes", 0)),
            explicit_tz=bool(payload.get("explicit_tz", False)),
            unix_seconds=float(payload.get("unix_seconds", 0.0)),
        )


@dataclass
class ParameterSpec:
    """一条可复算参数：声明值、推导表达式、单位、复算值。"""

    key: str = ""
    value: Any = 0
    derivation: str = ""
    unit: str = ""
    recomputed: Any = None
    recompute_error: str = ""
    recompute_match: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "derivation": self.derivation,
            "unit": self.unit,
            "recomputed": self.recomputed,
            "recompute_error": self.recompute_error,
            "recompute_match": bool(self.recompute_match),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParameterSpec":
        return cls(
            key=str(payload.get("key", "")),
            value=payload.get("value", 0),
            derivation=str(payload.get("derivation", "")),
            unit=str(payload.get("unit", "")),
            recomputed=payload.get("recomputed", None),
            recompute_error=str(payload.get("recompute_error", "")),
            recompute_match=bool(payload.get("recompute_match", False)),
        )


@dataclass
class RetryPolicy:
    """重试/失败规则成文后的结构化对象。"""

    max_retries: int = 0
    backoff_strategy: str = "constant"
    backoff_base_seconds: float = 1.0
    backoff_multiplier: float = 2.0
    retryable_categories: list[str] = field(default_factory=list)
    non_retryable_categories: list[str] = field(default_factory=list)
    failure_record_fields: list[str] = field(default_factory=list)
    continue_on_failure: bool = True
    max_total_attempts: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_retries": int(self.max_retries),
            "backoff_strategy": self.backoff_strategy,
            "backoff_base_seconds": float(self.backoff_base_seconds),
            "backoff_multiplier": float(self.backoff_multiplier),
            "retryable_categories": list(self.retryable_categories),
            "non_retryable_categories": list(self.non_retryable_categories),
            "failure_record_fields": list(self.failure_record_fields),
            "continue_on_failure": bool(self.continue_on_failure),
            "max_total_attempts": int(self.max_total_attempts),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RetryPolicy":
        return cls(
            max_retries=int(payload.get("max_retries", 0)),
            backoff_strategy=str(payload.get("backoff_strategy", "constant")),
            backoff_base_seconds=float(payload.get("backoff_base_seconds", 1.0)),
            backoff_multiplier=float(payload.get("backoff_multiplier", 2.0)),
            retryable_categories=[str(x) for x in payload.get("retryable_categories", [])],
            non_retryable_categories=[str(x) for x in payload.get("non_retryable_categories", [])],
            failure_record_fields=[str(x) for x in payload.get("failure_record_fields", [])],
            continue_on_failure=bool(payload.get("continue_on_failure", True)),
            max_total_attempts=int(payload.get("max_total_attempts", 1)),
        )


@dataclass
class ChangeRecord:
    """一条协议变更记录（含受理/拦截状态与拦截原因）。"""

    change_id: str = ""
    field: str = ""
    before_value: Any = None
    after_value: Any = None
    reason: str = ""
    applicant: str = ""
    approver: str = ""
    approved_at: str = ""
    timestamp: str = ""
    status: str = "pending"
    intercept_reason: str = ""
    change_magnitude: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "field": self.field,
            "before_value": self.before_value,
            "after_value": self.after_value,
            "reason": self.reason,
            "applicant": self.applicant,
            "approver": self.approver,
            "approved_at": self.approved_at,
            "timestamp": self.timestamp,
            "status": self.status,
            "intercept_reason": self.intercept_reason,
            "change_magnitude": int(self.change_magnitude),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeRecord":
        return cls(
            change_id=str(payload.get("change_id", "")),
            field=str(payload.get("field", "")),
            before_value=payload.get("before_value", None),
            after_value=payload.get("after_value", None),
            reason=str(payload.get("reason", "")),
            applicant=str(payload.get("applicant", "")),
            approver=str(payload.get("approver", "")),
            approved_at=str(payload.get("approved_at", "")),
            timestamp=str(payload.get("timestamp", "")),
            status=str(payload.get("status", "pending")),
            intercept_reason=str(payload.get("intercept_reason", "")),
            change_magnitude=int(payload.get("change_magnitude", 0)),
        )


@dataclass
class ExecutionRecord:
    """一条执行记录：原始时间戳 + 规范化 UTC 时间戳 + 时长与错误分类。"""

    record_id: str = ""
    sample_id: str = ""
    started_at_raw: str = ""
    ended_at_raw: str = ""
    started_at_utc: str = ""
    ended_at_utc: str = ""
    offset_minutes: int = 0
    explicit_tz: bool = False
    duration_seconds: float = 0.0
    status: str = ""
    attempt: int = 1
    error_category: str = ""
    retry_class: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "sample_id": self.sample_id,
            "started_at_raw": self.started_at_raw,
            "ended_at_raw": self.ended_at_raw,
            "started_at_utc": self.started_at_utc,
            "ended_at_utc": self.ended_at_utc,
            "offset_minutes": int(self.offset_minutes),
            "explicit_tz": bool(self.explicit_tz),
            "duration_seconds": float(self.duration_seconds),
            "status": self.status,
            "attempt": int(self.attempt),
            "error_category": self.error_category,
            "retry_class": self.retry_class,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExecutionRecord":
        return cls(
            record_id=str(payload.get("record_id", "")),
            sample_id=str(payload.get("sample_id", "")),
            started_at_raw=str(payload.get("started_at_raw", "")),
            ended_at_raw=str(payload.get("ended_at_raw", "")),
            started_at_utc=str(payload.get("started_at_utc", "")),
            ended_at_utc=str(payload.get("ended_at_utc", "")),
            offset_minutes=int(payload.get("offset_minutes", 0)),
            explicit_tz=bool(payload.get("explicit_tz", False)),
            duration_seconds=float(payload.get("duration_seconds", 0.0)),
            status=str(payload.get("status", "")),
            attempt=int(payload.get("attempt", 1)),
            error_category=str(payload.get("error_category", "")),
            retry_class=str(payload.get("retry_class", "unknown")),
        )


@dataclass
class FreezeRecord:
    """冻结记录：版本、冻结时刻（原始/UTC）、内容指纹、状态与条目计数。"""

    version: str = ""
    frozen_at_raw: str = ""
    frozen_at_utc: str = ""
    fingerprint_sha256: str = ""
    content_sha256: str = ""
    state: str = "draft"
    section_count: int = 0
    entry_count: int = 0
    strict_order: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "frozen_at_raw": self.frozen_at_raw,
            "frozen_at_utc": self.frozen_at_utc,
            "fingerprint_sha256": self.fingerprint_sha256,
            "content_sha256": self.content_sha256,
            "state": self.state,
            "section_count": int(self.section_count),
            "entry_count": int(self.entry_count),
            "strict_order": bool(self.strict_order),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FreezeRecord":
        return cls(
            version=str(payload.get("version", "")),
            frozen_at_raw=str(payload.get("frozen_at_raw", "")),
            frozen_at_utc=str(payload.get("frozen_at_utc", "")),
            fingerprint_sha256=str(payload.get("fingerprint_sha256", "")),
            content_sha256=str(payload.get("content_sha256", "")),
            state=str(payload.get("state", "draft")),
            section_count=int(payload.get("section_count", 0)),
            entry_count=int(payload.get("entry_count", 0)),
            strict_order=bool(payload.get("strict_order", True)),
        )


@dataclass
class IntegrityReport:
    """冻结后完整性报告：三份指纹、已记录/未记录改动、篡改判定与拦截字段。"""

    frozen_sha256: str = ""
    reconstructed_sha256: str = ""
    observed_sha256: str = ""
    documented_changes: list[str] = field(default_factory=list)
    undocumented_changes: list[str] = field(default_factory=list)
    tamper_detected: bool = False
    blocked_fields: list[str] = field(default_factory=list)
    clean: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "frozen_sha256": self.frozen_sha256,
            "reconstructed_sha256": self.reconstructed_sha256,
            "observed_sha256": self.observed_sha256,
            "documented_changes": list(self.documented_changes),
            "undocumented_changes": list(self.undocumented_changes),
            "tamper_detected": bool(self.tamper_detected),
            "blocked_fields": list(self.blocked_fields),
            "clean": bool(self.clean),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrityReport":
        return cls(
            frozen_sha256=str(payload.get("frozen_sha256", "")),
            reconstructed_sha256=str(payload.get("reconstructed_sha256", "")),
            observed_sha256=str(payload.get("observed_sha256", "")),
            documented_changes=[str(x) for x in payload.get("documented_changes", [])],
            undocumented_changes=[str(x) for x in payload.get("undocumented_changes", [])],
            tamper_detected=bool(payload.get("tamper_detected", False)),
            blocked_fields=[str(x) for x in payload.get("blocked_fields", [])],
            clean=bool(payload.get("clean", True)),
        )


@dataclass
class ProtocolDocument:
    """协议文档聚合：原始条目 + 结构化对象 + 数据来源声明。"""

    version: str = ""
    frozen_at: str = ""
    data_origin: str = ""
    inputs_notice: str = ""
    entries: dict[str, Any] = field(default_factory=dict)
    params: list[ParameterSpec] = field(default_factory=list)
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    executions: list[ExecutionRecord] = field(default_factory=list)
    changes: list[ChangeRecord] = field(default_factory=list)
    sections_present: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "frozen_at": self.frozen_at,
            "data_origin": self.data_origin,
            "inputs_notice": self.inputs_notice,
            "entries": copy.deepcopy(self.entries),
            "params": [p.to_dict() for p in self.params],
            "retry": self.retry.to_dict(),
            "executions": [e.to_dict() for e in self.executions],
            "changes": [c.to_dict() for c in self.changes],
            "sections_present": list(self.sections_present),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProtocolDocument":
        return cls(
            version=str(payload.get("version", "")),
            frozen_at=str(payload.get("frozen_at", "")),
            data_origin=str(payload.get("data_origin", "")),
            inputs_notice=str(payload.get("inputs_notice", "")),
            entries=copy.deepcopy(dict(payload.get("entries", {}))),
            params=[ParameterSpec.from_dict(p) for p in payload.get("params", [])],
            retry=RetryPolicy.from_dict(payload.get("retry", {})),
            executions=[ExecutionRecord.from_dict(e) for e in payload.get("executions", [])],
            changes=[ChangeRecord.from_dict(c) for c in payload.get("changes", [])],
            sections_present=[str(x) for x in payload.get("sections_present", [])],
        )


# ---------------------------------------------------------------------------
# 3. 文本与结构工具（全部本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有空白为单个空格并去除首尾空白。"""
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """全角/兼容字符折叠为 NFKC 规范形式，用于标识比较。"""
    return unicodedata.normalize("NFKC", str(text))


def sha256_hex(text: str) -> str:
    """对字符串做 SHA-256，返回 64 位小写十六进制（用于已知参考值复算）。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint(obj: Any) -> str:
    """对任意 JSON 可序列化对象做确定性 SHA-256（键排序，浮点规范）。"""
    return io.sha256_obj(copy.deepcopy(obj))


def is_hex64(text: str) -> bool:
    """判断是否为合法 64 位小写十六进制 SHA-256。"""
    return bool(_HEX64_RE.match(str(text)))


def flatten_paths(obj: Any, prefix: str = "") -> dict[str, Any]:
    """把嵌套 dict/list 展平成 ``点路径 -> 标量值`` 的字典。

    用于冻结载荷与冻结后观测状态的逐字段差分；列表下标作为一段路径。
    """
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for key in sorted(obj.keys(), key=lambda k: str(k)):
            path = f"{prefix}.{key}" if prefix else str(key)
            out.update(flatten_paths(obj[key], path))
    elif isinstance(obj, (list, tuple)):
        for index, item in enumerate(obj):
            path = f"{prefix}.{index}" if prefix else str(index)
            out.update(flatten_paths(item, path))
    else:
        out[prefix] = obj
    return out


def get_path(obj: Any, path: str) -> Any:
    """按点路径读取嵌套值；列表下标用整数解析。"""
    parts = str(path).split(".")
    cur = obj
    for part in parts:
        if isinstance(cur, dict):
            if part not in cur:
                raise ProtocolSchemaError(f"字段路径不存在：{path}")
            cur = cur[part]
        elif isinstance(cur, (list, tuple)):
            if not part.isdigit() or int(part) >= len(cur):
                raise ProtocolSchemaError(f"字段路径下标非法：{path}")
            cur = cur[int(part)]
        else:
            raise ProtocolSchemaError(f"字段路径越过标量：{path}")
    return cur


def set_path(obj: Any, path: str, value: Any) -> None:
    """按点路径写入嵌套值（就地修改）；要求中间路径已存在。"""
    parts = str(path).split(".")
    cur = obj
    for part in parts[:-1]:
        if isinstance(cur, dict):
            if part not in cur:
                raise ProtocolSchemaError(f"字段路径不存在：{path}")
            cur = cur[part]
        elif isinstance(cur, (list, tuple)):
            if not part.isdigit() or int(part) >= len(cur):
                raise ProtocolSchemaError(f"字段路径下标非法：{path}")
            cur = cur[int(part)]
        else:
            raise ProtocolSchemaError(f"字段路径越过标量：{path}")
    last = parts[-1]
    if isinstance(cur, dict):
        cur[last] = value
    elif isinstance(cur, (list, tuple)):
        if not last.isdigit() or int(last) >= len(cur):
            raise ProtocolSchemaError(f"字段路径下标非法：{path}")
        cur[int(last)] = value
    else:
        raise ProtocolSchemaError(f"字段路径终点非法：{path}")


def valid_field_path(path: str) -> bool:
    """校验字段路径每一段是标识符或数字下标。"""
    parts = str(path).split(".")
    return bool(parts) and all(_PATH_PART_RE.match(p) for p in parts)


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离；用于度量变更前后值的差异量级。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            substitute_cost = previous[j - 1] + (1 if ca != cb else 0)
            current.append(min(insert_cost, delete_cost, substitute_cost))
        previous = current
    return previous[-1]


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（p∈[0,1]）；用于执行时长分布的可复算指标。"""
    if not values:
        raise ProtocolSchemaError("分位数输入为空")
    xs = sorted(float(v) for v in values)
    if p <= 0.0:
        return xs[0]
    if p >= 1.0:
        return xs[-1]
    position = p * (len(xs) - 1)
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return xs[low]
    fraction = position - low
    return xs[low] + fraction * (xs[high] - xs[low])


# ---------------------------------------------------------------------------
# 4. ISO8601 解析与时区规范化
# ---------------------------------------------------------------------------


def parse_timestamp(raw: Any) -> TimestampSpec:
    """解析 ISO8601 时间戳并规范化到 UTC。

    支持：``Z``/``z``、``+08:00``/``-05:30``、紧凑 ``+0800``、小数秒、
    以及不带时区的「朴素」时间（按 UTC 处理并标记 explicit_tz=False）。
    非法格式一律抛 ProtocolSchemaError，绝不返回猜测值。
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ProtocolSchemaError(f"时间戳必须是非空字符串：{raw!r}")
    match = _ISO_RE.match(raw)
    if not match:
        raise ProtocolSchemaError(f"非法 ISO8601 时间戳：{raw!r}")
    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))
    hour = int(match.group(4))
    minute = int(match.group(5))
    second = int(match.group(6))
    fraction = match.group(7) or ""
    microsecond = int((fraction + "000000")[:6]) if fraction else 0
    tz_token = match.group(8)

    explicit_tz = False
    offset_minutes = 0
    if tz_token in (None, ""):
        offset_minutes = 0
    elif tz_token in ("Z", "z"):
        offset_minutes = 0
        explicit_tz = True
    else:
        sign = 1 if tz_token[0] == "+" else -1
        body = tz_token[1:].replace(":", "")
        offset_hours = int(body[:2])
        offset_mins = int(body[2:4])
        if offset_hours > 23 or offset_mins > 59:
            raise ProtocolSchemaError(f"时区偏移越界：{raw!r}")
        offset_minutes = sign * (offset_hours * 60 + offset_mins)
        explicit_tz = True

    try:
        local = datetime(year, month, day, hour, minute, second,
                         microsecond, tzinfo=timezone(timedelta(minutes=offset_minutes)))
    except ValueError as exc:
        raise ProtocolSchemaError(f"非法日期时间：{raw!r}（{exc}）") from exc
    utc = local.astimezone(timezone.utc)
    return TimestampSpec(
        raw=raw,
        utc_iso=utc.isoformat(),
        offset_minutes=offset_minutes,
        explicit_tz=explicit_tz,
        unix_seconds=utc.timestamp(),
    )


def canonical_utc(raw: Any) -> str:
    """便捷函数：返回规范化后的 UTC ISO8601 串。"""
    return parse_timestamp(raw).utc_iso


# ---------------------------------------------------------------------------
# 5. 受限算术表达式求值（逐条参数可复算；不使用 eval/exec）
# ---------------------------------------------------------------------------

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)


def _eval_node(node: ast.AST, variables: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("表达式只允许数值常量")
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise ValueError(f"表达式引用了未知变量：{node.id}")
        return variables[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = _eval_node(node.operand, variables)
        return +operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
        left = _eval_node(node.left, variables)
        right = _eval_node(node.right, variables)
        op = node.op
        if isinstance(op, ast.Add):
            return left + right
        if isinstance(op, ast.Sub):
            return left - right
        if isinstance(op, ast.Mult):
            return left * right
        if isinstance(op, ast.Div):
            return left / right
        if isinstance(op, ast.FloorDiv):
            return left // right
        if isinstance(op, ast.Mod):
            return left % right
        if isinstance(op, ast.Pow):
            return left ** right
    raise ValueError("表达式包含不被允许的结点类型")


def safe_eval(expr: str, variables: Mapping[str, Any]) -> Any:
    """对受限算术表达式求值：仅数值常量、白名单变量、四则与幂、一元正负。

    任何函数调用、属性访问、下标、字符串、布尔、比较等结点都会被拒绝，
    从而避免执行任意代码，同时保证参数推导式可复算、可审计。
    """
    tree = ast.parse(str(expr), mode="eval")
    return _eval_node(tree, variables)


def recompute_parameters(parameters: Mapping[str, Any]) -> list[ParameterSpec]:
    """把 parameters 段的每条声明值用其 derivation 表达式复算一遍。

    ``variables`` 为参数名到声明值的映射，使推导式可引用其它参数（如
    ``rounds * conditions * samples_per_condition``）。复算失败记录到
    ``recompute_error``，不静默吞掉。
    """
    variables: dict[str, Any] = {}
    for key, spec in parameters.items():
        if isinstance(spec, Mapping):
            variables[key] = spec.get("value", 0)
        else:
            variables[key] = spec
    results: list[ParameterSpec] = []
    for key, spec in parameters.items():
        if isinstance(spec, Mapping):
            value = spec.get("value", 0)
            derivation = str(spec.get("derivation", ""))
            unit = str(spec.get("unit", ""))
        else:
            value = spec
            derivation = ""
            unit = ""
        item = ParameterSpec(key=key, value=value, derivation=derivation, unit=unit)
        try:
            item.recomputed = safe_eval(derivation, variables)
            numeric_declared = float(value)
            numeric_recomputed = float(item.recomputed)
            item.recompute_match = abs(numeric_declared - numeric_recomputed) <= 1e-9
        except (ValueError, ZeroDivisionError, SyntaxError, TypeError, OverflowError) as exc:
            item.recompute_error = f"{type(exc).__name__}: {exc}"
            item.recompute_match = False
        results.append(item)
    return results


# ---------------------------------------------------------------------------
# 6. 协议 schema 完整性校验
# ---------------------------------------------------------------------------


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict)):
        return len(value) > 0
    return True


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学默认值，可被 ctx.config_value(key, default) 覆盖。"""
    return {
        "max_retries_cap": int(ctx.config_value("protocol_max_retries_cap",
                                                DEFAULT_MAX_RETRIES_CAP)),
        "min_sections": int(ctx.config_value("protocol_min_sections",
                                             DEFAULT_MIN_SECTIONS)),
        "min_params": int(ctx.config_value("protocol_min_params",
                                           DEFAULT_MIN_PARAMS)),
        "min_exec_records": int(ctx.config_value("protocol_min_exec_records",
                                                 DEFAULT_MIN_EXEC_RECORDS)),
        "min_change_records": int(ctx.config_value("protocol_min_change_records",
                                                   DEFAULT_MIN_CHANGE_RECORDS)),
        "min_failure_fields": int(ctx.config_value("protocol_min_failure_fields",
                                                   DEFAULT_MIN_FAILURE_FIELDS)),
        "strict_freeze": bool(ctx.config_value("protocol_strict_freeze",
                                               DEFAULT_STRICT_FREEZE)),
        "duration_p95": float(ctx.config_value("protocol_duration_p95",
                                               DEFAULT_DURATION_P95)),
    }


def validate_completeness(entries: Mapping[str, Any], frozen_at: str,
                          config: Mapping[str, Any]) -> list[dict[str, str]]:
    """逐项校验 9 个 schema 组件齐备，并返回问题清单（error 级阻断）。"""
    issues: list[dict[str, str]] = []
    for component in SCHEMA_COMPONENTS:
        if component == "freeze_timestamp":
            try:
                ok = _present(frozen_at) and bool(parse_timestamp(frozen_at).utc_iso)
            except ProtocolSchemaError:
                ok = False
        else:
            ok = component in entries and _present(entries.get(component))
        if not ok:
            issues.append({"level": "error", "field": component,
                           "message": f"协议 schema 缺必填组件：{component}"})

    sections = [c for c in SCHEMA_COMPONENTS
                if c != "freeze_timestamp" and c in entries and _present(entries.get(c))]
    if len(sections) + (1 if _present(frozen_at) else 0) < int(config["min_sections"]):
        issues.append({"level": "error", "field": "schema_sections",
                       "message": "schema 组件数低于下限"})

    parameters = entries.get("parameters", {})
    if isinstance(parameters, Mapping) and len(parameters) < int(config["min_params"]):
        issues.append({"level": "error", "field": "parameters",
                       "message": "参数条目数低于下限"})
    for key, spec in (parameters.items() if isinstance(parameters, Mapping) else []):
        if not isinstance(spec, Mapping):
            issues.append({"level": "error", "field": f"parameters.{key}",
                           "message": "参数条目缺 value/derivation/unit 结构"})
            continue
        for sub in ("value", "derivation", "unit"):
            if sub not in spec:
                issues.append({"level": "error", "field": f"parameters.{key}.{sub}",
                               "message": "参数条目缺子字段"})

    run_order = entries.get("run_order", [])
    if isinstance(run_order, (list, tuple)):
        if len(run_order) != len(set(str(x) for x in run_order)):
            issues.append({"level": "error", "field": "run_order",
                           "message": "运行顺序存在重复步骤标识"})
    metrics = entries.get("evaluation_metrics", [])
    if isinstance(metrics, (list, tuple)) and len(metrics) != len(set(str(x) for x in metrics)):
        issues.append({"level": "warning", "field": "evaluation_metrics",
                       "message": "评价指标存在重复项"})
    splits = entries.get("dataset_and_split", {})
    if isinstance(splits, Mapping):
        ratio_sum = 0.0
        for name, spec in splits.items():
            if isinstance(spec, Mapping) and "ratio" in spec:
                try:
                    ratio_sum += float(spec["ratio"])
                except (TypeError, ValueError):
                    issues.append({"level": "error", "field": f"dataset_and_split.{name}",
                                   "message": "划分比例非数值"})
        if splits and abs(ratio_sum - 1.0) > 1e-6:
            issues.append({"level": "warning", "field": "dataset_and_split",
                           "message": "数据集划分比例之和不为 1"})
    return issues


def sections_present(entries: Mapping[str, Any], frozen_at: str) -> list[str]:
    """返回实际齐备的 schema 组件名（含由 frozen_at 派生的 freeze_timestamp）。"""
    present: list[str] = []
    for component in SCHEMA_COMPONENTS:
        if component == "freeze_timestamp":
            if _present(frozen_at):
                present.append(component)
        elif component in entries and _present(entries.get(component)):
            present.append(component)
    return present


# ---------------------------------------------------------------------------
# 7. 重试/失败规则：校验、退避调度、错误分类与重试决策
# ---------------------------------------------------------------------------


def build_retry_policy(raw: Any) -> RetryPolicy:
    """从输入字典构造 RetryPolicy；缺字段保留默认以便校验器逐一报错。"""
    if not isinstance(raw, Mapping):
        raise RetryRuleError("重试/失败规则必须是对象")
    return RetryPolicy.from_dict(raw)


def validate_retry_policy(policy: RetryPolicy,
                          config: Mapping[str, Any]) -> list[dict[str, str]]:
    """逐字段必填校验 + 逻辑一致性检查，返回问题清单。"""
    issues: list[dict[str, str]] = []
    cap = int(config["max_retries_cap"])
    if policy.max_retries < 0 or policy.max_retries > cap:
        issues.append({"level": "error", "field": "max_retries",
                       "message": f"max_retries 应在 0..{cap}"})
    if policy.backoff_strategy not in BACKOFF_STRATEGIES:
        issues.append({"level": "error", "field": "backoff_strategy",
                       "message": "退避策略不在允许枚举内"})
    if policy.backoff_base_seconds <= 0:
        issues.append({"level": "error", "field": "backoff_base_seconds",
                       "message": "退避基数必须为正数"})
    if policy.backoff_multiplier < 1:
        issues.append({"level": "error", "field": "backoff_multiplier",
                       "message": "退避倍数不得小于 1"})
    if not policy.retryable_categories:
        issues.append({"level": "error", "field": "retryable_categories",
                       "message": "可重试错误类别不可为空"})
    if not policy.non_retryable_categories:
        issues.append({"level": "error", "field": "non_retryable_categories",
                       "message": "不可重试错误类别不可为空"})
    overlap = set(policy.retryable_categories) & set(policy.non_retryable_categories)
    if overlap:
        issues.append({"level": "error", "field": "category_overlap",
                       "message": "同一错误类别既可重试又不可重试"})
    unknown = (set(policy.retryable_categories) | set(policy.non_retryable_categories)) \
        - set(KNOWN_ERROR_CATEGORIES)
    if unknown:
        issues.append({"level": "error", "field": "unknown_categories",
                       "message": "错误类别不在受控枚举内"})
    for mandatory in MANDATORY_FAILURE_FIELDS:
        if mandatory not in policy.failure_record_fields:
            issues.append({"level": "error", "field": "failure_record_fields",
                           "message": f"失败记录格式缺字段 {mandatory}"})
    if len(policy.failure_record_fields) < int(config["min_failure_fields"]):
        issues.append({"level": "error", "field": "failure_record_fields",
                       "message": "失败记录格式字段数低于下限"})
    if not isinstance(policy.continue_on_failure, bool):
        issues.append({"level": "error", "field": "continue_on_failure",
                       "message": "是否继续后续样本必须是布尔值"})
    if policy.max_total_attempts != policy.max_retries + 1:
        issues.append({"level": "error", "field": "max_total_attempts",
                       "message": "最大总尝试次数应等于 max_retries + 1"})
    return issues


def compute_backoff_schedule(policy: RetryPolicy) -> list[float]:
    """按策略复算每次重试的退避秒数（确定性，无随机源）。"""
    schedule: list[float] = []
    for attempt in range(1, policy.max_retries + 1):
        if policy.backoff_strategy == "constant":
            delay = policy.backoff_base_seconds
        elif policy.backoff_strategy == "linear":
            delay = policy.backoff_base_seconds * attempt
        elif policy.backoff_strategy == "exponential":
            delay = policy.backoff_base_seconds * (policy.backoff_multiplier ** (attempt - 1))
        elif policy.backoff_strategy == "exponential_jitter":
            # 确定性抖动：用尝试序号构造固定分数，保证可复算、无随机性。
            jitter = 1.0 + 0.1 * ((attempt - 1) % 3)
            delay = policy.backoff_base_seconds * (policy.backoff_multiplier ** (attempt - 1)) * jitter
        else:
            raise RetryRuleError(f"未知退避策略：{policy.backoff_strategy}")
        schedule.append(round(float(delay), 6))
    return schedule


def classify_error(category: str, policy: RetryPolicy) -> str:
    """把错误类别判为 retryable / non_retryable / unknown。"""
    if category in policy.retryable_categories:
        return "retryable"
    if category in policy.non_retryable_categories:
        return "non_retryable"
    return "unknown"


def decide_retry(attempts_done: int, category: str, policy: RetryPolicy) -> bool:
    """给定已尝试次数与错误类别，复算是否还应重试。"""
    if classify_error(category, policy) != "retryable":
        return False
    return attempts_done <= policy.max_retries


# ---------------------------------------------------------------------------
# 8. 执行记录装载 + 冻结先于执行校验（程序化、违反即判不合格）
# ---------------------------------------------------------------------------


def build_execution_records(raw_records: Any, policy: RetryPolicy) -> list[ExecutionRecord]:
    """把录入的执行记录解析为规范化对象，并复算时长与错误分类。"""
    if not isinstance(raw_records, (list, tuple)):
        raise ProtocolSchemaError("execution_records 必须是列表")
    records: list[ExecutionRecord] = []
    for item in raw_records:
        if not isinstance(item, Mapping):
            raise ProtocolSchemaError("执行记录必须是对象")
        started = parse_timestamp(item.get("started_at"))
        ended = parse_timestamp(item.get("ended_at"))
        duration = ended.unix_seconds - started.unix_seconds
        if duration < 0:
            raise ProtocolSchemaError(
                f"执行记录 {item.get('record_id')} 结束早于开始")
        category = str(item.get("error_category", ""))
        records.append(ExecutionRecord(
            record_id=str(item.get("record_id", "")),
            sample_id=str(item.get("sample_id", "")),
            started_at_raw=str(item.get("started_at", "")),
            ended_at_raw=str(item.get("ended_at", "")),
            started_at_utc=started.utc_iso,
            ended_at_utc=ended.utc_iso,
            offset_minutes=started.offset_minutes,
            explicit_tz=started.explicit_tz,
            duration_seconds=round(duration, 6),
            status=str(item.get("status", "")),
            attempt=int(item.get("attempt", 1)),
            error_category=category,
            retry_class=classify_error(category, policy),
        ))
    return records


def validate_freeze_order(frozen_at: str,
                          execution_records: Sequence[ExecutionRecord]) -> dict[str, Any]:
    """协议先于执行冻结：冻结时刻必须严格早于所有执行记录时间戳。

    比较基准是经时区规范化后的 UTC unix 秒。任一执行记录的 started_at 或
    ended_at 不晚于（<=）冻结时刻，即抛 FreezeOrderViolation（判不合格）。
    """
    freeze = parse_timestamp(frozen_at)
    freeze_unix = freeze.unix_seconds
    violations: list[dict[str, Any]] = []
    checked = 0
    for record in execution_records:
        for label, raw in (("started_at", record.started_at_raw),
                           ("ended_at", record.ended_at_raw)):
            ts = parse_timestamp(raw)
            checked += 1
            if ts.unix_seconds <= freeze_unix:
                violations.append({
                    "record_id": record.record_id,
                    "which": label,
                    "raw": raw,
                    "utc": ts.utc_iso,
                    "unix_seconds": ts.unix_seconds,
                    "freeze_unix_seconds": freeze_unix,
                })
    if violations:
        detail = "; ".join(
            f"{v['record_id']}.{v['which']}={v['utc']} 不晚于冻结 {freeze.utc_iso}"
            for v in violations[:8])
        raise FreezeOrderViolation(
            "协议未先于执行冻结（冻结时刻必须严格早于所有执行记录）：" + detail)
    return {
        "ok": True,
        "freeze_unix_seconds": freeze_unix,
        "freeze_utc": freeze.utc_iso,
        "checked_timestamps": checked,
        "record_count": len(execution_records),
        "violations": violations,
    }


def duration_metrics(records: Sequence[ExecutionRecord], p95: float) -> dict[str, Any]:
    """执行时长分布的可复算指标（中位数、p95、最大、最小）。"""
    durations = [r.duration_seconds for r in records]
    if not durations:
        return {"count": 0}
    return {
        "count": len(durations),
        "min_seconds": min(durations),
        "median_seconds": percentile(durations, 0.5),
        "p95_seconds": percentile(durations, p95),
        "max_seconds": max(durations),
        "sum_seconds": sum(durations),
    }


# ---------------------------------------------------------------------------
# 9. 变更记录评估：理由/审批/时序校验，缺理由即拦截
# ---------------------------------------------------------------------------


def evaluate_change_records(raw_records: Any,
                            frozen_unix: float) -> tuple[list[ChangeRecord],
                                                         list[ChangeRecord]]:
    """把变更记录分为「已受理」与「被拦截」两组。

    受理条件（全部满足）：理由非空、审批人+审批时间存在、前后值齐备、
    变更时间严格晚于冻结时刻、字段路径合法。任一不满足即被【拦截】：
    不生效、记录拦截原因、不推进状态机。本函数不抛异常，拦截是预期行为。
    """
    if not isinstance(raw_records, (list, tuple)):
        raise ChangeRecordError("change_records 必须是列表")
    accepted: list[ChangeRecord] = []
    intercepted: list[ChangeRecord] = []
    for item in raw_records:
        if not isinstance(item, Mapping):
            raise ChangeRecordError("变更记录必须是对象")
        record = ChangeRecord.from_dict(item)
        record.change_magnitude = levenshtein(str(record.before_value),
                                              str(record.after_value))
        reasons: list[str] = []
        if not normalize_whitespace(record.reason):
            reasons.append("missing_reason")
        if not normalize_whitespace(record.approver) or \
                not normalize_whitespace(record.approved_at):
            reasons.append("missing_approval")
        if record.before_value is None or record.after_value is None:
            reasons.append("missing_before_or_after")
        if not normalize_whitespace(record.applicant):
            reasons.append("missing_applicant")
        if not valid_field_path(record.field):
            reasons.append("invalid_field_path")
        try:
            change_unix = parse_timestamp(record.timestamp).unix_seconds
        except ProtocolSchemaError:
            reasons.append("invalid_timestamp")
            change_unix = float("-inf")
        if change_unix <= frozen_unix:
            reasons.append("change_not_after_freeze")
        if reasons:
            record.status = "intercepted"
            record.intercept_reason = ";".join(reasons)
            intercepted.append(record)
        else:
            record.status = "accepted"
            record.intercept_reason = ""
            accepted.append(record)
    return accepted, intercepted


# ---------------------------------------------------------------------------
# 10. 冻结内容指纹、哈希链、冻结后篡改检测
# ---------------------------------------------------------------------------


def apply_accepted_changes(frozen_payload: Mapping[str, Any],
                           accepted: Sequence[ChangeRecord]) -> dict[str, Any]:
    """重构有效协议：从冻结载荷出发，仅应用已受理变更的 after_value。"""
    payload = copy.deepcopy(dict(frozen_payload))
    for change in accepted:
        set_path(payload, change.field, change.after_value)
    return payload


def build_fingerprint_chain(frozen_payload: Mapping[str, Any],
                            accepted: Sequence[ChangeRecord]) -> list[dict[str, Any]]:
    """构造 SHA-256 哈希链：每个已受理变更产生一环 before/after 指纹。"""
    payload = copy.deepcopy(dict(frozen_payload))
    previous = fingerprint(payload)
    chain: list[dict[str, Any]] = [{
        "index": 0,
        "change_id": "FREEZE",
        "field": "",
        "before_sha256": previous,
        "after_sha256": previous,
    }]
    for index, change in enumerate(accepted, 1):
        set_path(payload, change.field, change.after_value)
        current = fingerprint(payload)
        chain.append({
            "index": index,
            "change_id": change.change_id,
            "field": change.field,
            "before_sha256": previous,
            "after_sha256": current,
        })
        previous = current
    return chain


def verify_chain(chain: Sequence[Mapping[str, Any]],
                 final_payload: Mapping[str, Any]) -> bool:
    """复核哈希链：逐环首尾相接，且末环指纹等于最终载荷指纹。"""
    if not chain:
        return False
    previous = chain[0].get("after_sha256")
    if chain[0].get("before_sha256") != previous:
        return False
    for link in chain[1:]:
        if link.get("before_sha256") != previous:
            return False
        previous = link.get("after_sha256")
    return previous == fingerprint(final_payload)


def diff_payloads(frozen_payload: Mapping[str, Any],
                  observed: Mapping[str, Any]) -> dict[str, list[Any]]:
    """逐字段差分：返回 {路径: [冻结值, 观测值]}，含新增/删除字段。"""
    frozen_flat = flatten_paths(frozen_payload)
    observed_flat = flatten_paths(observed)
    changed: dict[str, list[Any]] = {}
    for path, value in observed_flat.items():
        if path not in frozen_flat or frozen_flat[path] != value:
            changed[path] = [frozen_flat.get(path), value]
    for path, value in frozen_flat.items():
        if path not in observed_flat:
            changed[path] = [value, None]
    return changed


def verify_post_freeze(frozen_payload: Mapping[str, Any],
                       observed: Mapping[str, Any],
                       accepted: Sequence[ChangeRecord]) -> tuple[IntegrityReport, dict[str, Any]]:
    """冻结后篡改检测 + 有效协议重构。

    「已记录改动」= 观测中发生变化的字段 且 有已受理变更覆盖；其余变化字段
    即「未记录改动」（篡改），一律拦截并回退。有效协议 = 冻结载荷 + 已受理变更。
    返回 (完整性报告, 有效协议载荷)。
    """
    reconstructed = apply_accepted_changes(frozen_payload, accepted)
    changed = diff_payloads(frozen_payload, observed)
    accepted_fields = {c.field for c in accepted}
    documented = sorted(p for p in changed if p in accepted_fields)
    undocumented = sorted(p for p in changed if p not in accepted_fields)
    report = IntegrityReport(
        frozen_sha256=fingerprint(frozen_payload),
        reconstructed_sha256=fingerprint(reconstructed),
        observed_sha256=fingerprint(observed),
        documented_changes=documented,
        undocumented_changes=undocumented,
        tamper_detected=bool(undocumented),
        blocked_fields=list(undocumented),
        clean=not undocumented,
    )
    return report, reconstructed


# ---------------------------------------------------------------------------
# 11. 状态机：draft -> frozen -> amended（终态拒动作）
# ---------------------------------------------------------------------------


def transition(state: str, action: str) -> str:
    """执行一次状态迁移；终态或非法迁移抛 StateMachineError。"""
    if state in TERMINAL_STATES:
        raise StateMachineError(f"终态 {state} 拒绝任何动作（{action}）")
    key = (state, action)
    if key not in ALLOWED_TRANSITIONS:
        raise StateMachineError(f"非法迁移：{state} --{action}--> ?")
    return ALLOWED_TRANSITIONS[key]


def run_state_machine(accepted: Sequence[ChangeRecord],
                      frozen_at_utc: str) -> tuple[list[dict[str, Any]], bool, str]:
    """按 冻结 -> 逐条受理变更 -> 封存 推进状态机，并验证终态拒动作。"""
    state = "draft"
    transitions: list[dict[str, Any]] = []
    state = transition(state, "freeze")
    transitions.append({"from": "draft", "to": state, "action": "freeze",
                        "change_id": "", "at": frozen_at_utc, "ok": True})
    for change in accepted:
        before = state
        state = transition(state, "amend")
        transitions.append({"from": before, "to": state, "action": "amend",
                            "change_id": change.change_id, "at": change.timestamp, "ok": True})
    before = state
    state = transition(state, "seal")
    transitions.append({"from": before, "to": state, "action": "seal",
                        "change_id": "", "at": frozen_at_utc, "ok": True})
    terminal_rejected = False
    try:
        transition(state, "amend")
    except StateMachineError:
        terminal_rejected = True
    transitions.append({"from": state, "to": state, "action": "amend",
                        "change_id": "", "at": frozen_at_utc, "ok": False,
                        "rejected": terminal_rejected,
                        "reason": "terminal_state_rejects_actions"})
    return transitions, terminal_rejected, state


# ---------------------------------------------------------------------------
# 12. 输入装载（唯一数据入口：ctx.require_input，缺输入即阻塞）
# ---------------------------------------------------------------------------


def load_protocol_dataset(ctx: Any, config: Mapping[str, Any]) -> tuple[ProtocolDocument, dict[str, Any]]:
    """读取 056_input.json，构造 ProtocolDocument 与冻结载荷。

    真实模式来自 inputs/，自检模式来自 selftest_inputs/；缺输入由
    ctx.require_input 抛 EvidenceError 阻塞，绝不兜底造假数据。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise ProtocolSchemaError("056_input 必须是 JSON 对象")

    notice = str(raw.get("notice", ""))
    synthetic = bool(raw.get("synthetic", False))
    data_origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"

    entries = raw.get("protocol_entries", {})
    if not isinstance(entries, Mapping):
        raise ProtocolSchemaError("protocol_entries 必须是对象")
    frozen_at = str(raw.get("frozen_at", ""))

    issues = validate_completeness(entries, frozen_at, config)
    errors = [i for i in issues if i["level"] == "error"]
    if errors:
        raise ProtocolSchemaError(
            "输入材料不满足 056 协议 schema，停止产出：\n  - "
            + "\n  - ".join(str(i["message"]) for i in errors[:12]))

    retry_raw = raw.get("retry_policy", {})
    retry = build_retry_policy(retry_raw)
    retry_issues = validate_retry_policy(retry, config)
    retry_errors = [i for i in retry_issues if i["level"] == "error"]
    if retry_errors:
        raise RetryRuleError(
            "重试/失败规则不合规，停止产出：\n  - "
            + "\n  - ".join(str(i["message"]) for i in retry_errors[:12]))

    executions = build_execution_records(raw.get("execution_records", []), retry)
    if len(executions) < int(config["min_exec_records"]):
        raise ProtocolSchemaError("执行记录条数低于下限")

    change_records = raw.get("change_records", [])
    if not isinstance(change_records, (list, tuple)) or \
            len(change_records) < int(config["min_change_records"]):
        raise ProtocolSchemaError("变更记录条数低于下限或格式错误")

    params = recompute_parameters(entries.get("parameters", {}))
    param_errors = [p for p in params if not p.recompute_match]
    if param_errors:
        raise ProtocolSchemaError(
            "逐条参数不可复算，停止产出："
            + ", ".join(f"{p.key}:{p.recompute_error or '值不符'}" for p in param_errors[:8]))

    version = str(entries.get("version", ""))
    doc = ProtocolDocument(
        version=version,
        frozen_at=frozen_at,
        data_origin=data_origin,
        inputs_notice=notice,
        entries=copy.deepcopy(dict(entries)),
        params=params,
        retry=retry,
        executions=executions,
        changes=[ChangeRecord.from_dict(c) for c in change_records],
        sections_present=sections_present(entries, frozen_at),
    )
    frozen_payload = copy.deepcopy(dict(entries))
    aux = {
        "frozen_payload": frozen_payload,
        "observation": copy.deepcopy(dict(raw.get("post_freeze_observation", {}))),
        "notice": notice,
        "synthetic": synthetic,
        "completeness_issues": issues,
        "retry_issues": retry_issues,
    }
    return doc, aux


# ---------------------------------------------------------------------------
# 13. 多格式渲染
# ---------------------------------------------------------------------------


def render_param_rows(params: Sequence[ParameterSpec]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in params:
        rows.append({
            "key": p.key,
            "declared_value": p.value,
            "derivation": p.derivation,
            "unit": p.unit,
            "recomputed_value": p.recomputed if p.recomputed is not None else "",
            "recompute_match": int(p.recompute_match),
            "recompute_error": p.recompute_error,
        })
    return rows


def render_exec_rows(records: Sequence[ExecutionRecord]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for r in records:
        rows.append({
            "record_id": r.record_id,
            "sample_id": r.sample_id,
            "started_at_raw": r.started_at_raw,
            "ended_at_raw": r.ended_at_raw,
            "started_at_utc": r.started_at_utc,
            "ended_at_utc": r.ended_at_utc,
            "offset_minutes": r.offset_minutes,
            "explicit_tz": int(r.explicit_tz),
            "duration_seconds": r.duration_seconds,
            "status": r.status,
            "attempt": r.attempt,
            "error_category": r.error_category,
            "retry_class": r.retry_class,
        })
    return rows


def render_change_rows(accepted: Sequence[ChangeRecord],
                       intercepted: Sequence[ChangeRecord]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in list(accepted) + list(intercepted):
        rows.append(record.to_dict())
    return rows


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "all_passed": bool(cases) and all(c.get("passed") for c in cases),
        "cases": [{"name": str(c.get("name")), "passed": bool(c.get("passed"))}
                  for c in cases],
    }


def render_verification_payload(doc: ProtocolDocument, issues: Sequence[Mapping[str, Any]],
                                freeze_report: Mapping[str, Any],
                                integrity: IntegrityReport,
                                accepted_count: int, intercepted_count: int,
                                terminal_rejected: bool) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "data_origin": doc.data_origin,
        "synthetic_notice": doc.inputs_notice,
        "freeze_order": dict(freeze_report),
        "retry_issues": [dict(i) for i in issues],
        "integrity": integrity.to_dict(),
        "accepted_change_count": accepted_count,
        "intercepted_change_count": intercepted_count,
        "terminal_state_rejects_actions": bool(terminal_rejected),
        "schema_sections_present": list(doc.sections_present),
        "generated_at": io.utc_now_iso(),
    }


def render_markdown(bundle: Mapping[str, Any]) -> str:
    """渲染 Markdown 主产物：协议冻结版（含全部可复算证据与验收断言表）。"""
    doc: ProtocolDocument = bundle["doc"]
    lines: list[str] = []
    add = lines.append

    add(f"# 056 实验协议（冻结版）· {doc.version}")
    add("")
    add(f"> 数据来源：`{doc.data_origin}` ｜ 合成声明：{doc.inputs_notice}")
    add("> 本文件由程序依据输入材料真实复算生成；不手写研究结论，不代替人工审批。")
    add("")
    add(f"- 规格职责：{spec_of(STEP_NUM).duty}")
    add(f"- 规格验收：{spec_of(STEP_NUM).acceptance}")
    add(f"- 冻结时刻（原始）：`{doc.frozen_at}`")
    add(f"- 冻结时刻（UTC）：`{bundle['freeze_utc']}`")
    add(f"- 协议状态（终态）：`{bundle['final_state']}`")
    add("")

    add("## 1. 协议 schema 组件齐备性")
    add("")
    add(io.markdown_table(
        ["组件", "是否齐备", "说明"],
        [[c, "是" if c in doc.sections_present else "否",
          "冻结时间戳由 frozen_at 派生" if c == "freeze_timestamp" else "来自 protocol_entries"]
         for c in SCHEMA_COMPONENTS],
    ))
    add(f"齐备组件数：{len(doc.sections_present)} / {len(SCHEMA_COMPONENTS)}。")
    add("")

    add("## 2. 版本 / 数据集与划分 / 种子")
    add("")
    splits = doc.entries.get("dataset_and_split", {})
    split_rows = []
    for name, spec in (splits.items() if isinstance(splits, Mapping) else []):
        if isinstance(spec, Mapping):
            split_rows.append([name, spec.get("path", ""), spec.get("ratio", ""),
                               spec.get("seed", "")])
    add(io.markdown_table(["划分", "路径/引用", "比例", "种子"], split_rows))
    add(f"- 协议版本：`{doc.entries.get('version', '')}`")
    add(f"- 全局随机种子：`{doc.entries.get('seed', '')}`")
    add("")

    add("## 3. 逐条参数可复算")
    add("")
    add("每条参数的声明值由 derivation 表达式（受限算术求值）复算，二者必须一致。")
    add("")
    add(io.markdown_table(
        ["参数", "声明值", "推导式", "单位", "复算值", "一致"],
        [[p.key, p.value, f"`{p.derivation}`", p.unit,
          p.recomputed if p.recomputed is not None else "—",
          "是" if p.recompute_match else "否"] for p in doc.params],
    ))
    add("")

    add("## 4. 评价指标 / 系统清单 / 运行顺序 / 停止条件")
    add("")
    add("评价指标：" + ", ".join(str(x) for x in doc.entries.get("evaluation_metrics", [])))
    add("")
    inventory = doc.entries.get("system_inventory", [])
    add(io.markdown_table(
        ["组件", "版本"],
        [[str(x.get("component", "")), str(x.get("version", ""))]
         for x in inventory if isinstance(x, Mapping)],
    ))
    add("运行顺序：" + " -> ".join(str(x) for x in doc.entries.get("run_order", [])))
    add("")
    stops = doc.entries.get("stopping_conditions", [])
    add(io.markdown_table(
        ["停止条件", "阈值字段", "阈值"],
        [[str(x.get("condition", "")),
          ", ".join(k for k in x if k != "condition"),
          ", ".join(f"{k}={v}" for k, v in x.items() if k != "condition")]
         for x in stops if isinstance(x, Mapping)],
    ))

    add("## 5. 协议先于执行冻结（程序化校验）")
    add("")
    fr = bundle["freeze_report"]
    add(f"校验结论：**{'通过' if fr.get('ok') else '不合格'}**。"
        f"冻结 UTC unix 秒 = `{fr.get('freeze_unix_seconds')}`，"
        f"核对执行时间戳 {fr.get('checked_timestamps')} 个（含 started_at/ended_at），"
        f"违反条数 {len(fr.get('violations', []))}。")
    add("")
    add("所有时间戳先经 ISO8601 解析 + 时区规范化折算到 UTC 再比较；"
        "冻结时刻必须严格早于每一条执行记录时间戳，含时区等价折算（如 +08:00 与 Z）。")
    add("")
    add(io.markdown_table(
        ["记录", "样本", "开始(原始)", "开始(UTC)", "结束(UTC)", "时区偏移(分)",
         "显式时区", "时长(秒)", "状态", "尝试", "错误类别", "重试分类"],
        [[r["record_id"], r["sample_id"], r["started_at_raw"], r["started_at_utc"],
          r["ended_at_utc"], r["offset_minutes"], r["explicit_tz"],
          r["duration_seconds"], r["status"], r["attempt"], r["error_category"],
          r["retry_class"]] for r in bundle["exec_rows"]],
    ))
    dm = bundle["duration_metrics"]
    add(f"执行时长分布（可复算）：样本 {dm.get('count', 0)}，"
        f"中位数 {dm.get('median_seconds', '—')}s，"
        f"p95 {dm.get('p95_seconds', '—')}s。")
    add("")

    add("## 6. 重试 / 失败规则（成文）")
    add("")
    rp = doc.retry
    add(io.markdown_table(
        ["字段", "值"],
        [["最大重试次数 max_retries", rp.max_retries],
         ["最大总尝试次数", rp.max_total_attempts],
         ["退避策略", rp.backoff_strategy],
         ["退避基数(秒)", rp.backoff_base_seconds],
         ["退避倍数", rp.backoff_multiplier],
         ["可重试错误类别", ", ".join(rp.retryable_categories)],
         ["不可重试错误类别", ", ".join(rp.non_retryable_categories)],
         ["失败记录格式字段", ", ".join(rp.failure_record_fields)],
         ["失败后是否继续后续样本", "是" if rp.continue_on_failure else "否"]],
    ))
    add("退避调度（逐次复算，秒）：" + ", ".join(str(x) for x in bundle["backoff_schedule"]))
    add("")
    add(f"规则校验问题数：{len(bundle['retry_issues'])}（error 级为 0 方可冻结）。")
    add("")

    add("## 7. 协议变更需记录理由（受理 / 拦截）")
    add("")
    add("变更记录含：变更 ID、字段路径、前后值、理由、申请人、审批人、审批时间、时间。"
        "理由非空且审批存在、时间晚于冻结时刻方予受理；否则一律拦截，不生效。")
    add("")
    accepted = bundle["accepted"]
    intercepted = bundle["intercepted"]
    change_display = []
    for r in list(accepted) + list(intercepted):
        change_display.append([
            r.change_id, r.field, str(r.before_value), str(r.after_value),
            (r.reason[:40] + "…") if len(r.reason) > 40 else (r.reason or "（空）"),
            r.applicant, r.approver, r.status,
            r.intercept_reason or "—", r.change_magnitude,
        ])
    add(io.markdown_table(
        ["变更ID", "字段", "前值", "后值", "理由", "申请人", "审批", "状态", "拦截原因", "差异量"],
        change_display,
    ))
    add(f"已受理 {len(accepted)} 条；被拦截 {len(intercepted)} 条"
        f"（其中缺理由拦截 {bundle['missing_reason_intercepts']} 条）。")
    add("")

    add("## 8. 状态机（draft -> frozen -> amended，终态拒动作）")
    add("")
    add(io.markdown_table(
        ["序号", "原状态", "动作", "新状态", "变更ID", "成功", "被拒", "说明"],
        [[t.get("index", i + 1), t.get("from"), t.get("action"), t.get("to"),
          t.get("change_id", ""), "是" if t.get("ok") else "否",
          "是" if t.get("rejected") else "否", t.get("reason", "")]
         for i, t in enumerate(bundle["transitions"])],
    ))
    add(f"终态 `{bundle['final_state']}` 拒绝后续动作："
        f"**{'已验证' if bundle['terminal_rejected'] else '未验证'}**。")
    add("")

    add("## 9. 冻结内容 SHA-256 指纹 / 哈希链 / 篡改检测")
    add("")
    frz: FreezeRecord = bundle["freeze_record"]
    add(io.markdown_table(
        ["项目", "值"],
        [["冻结载荷指纹 frozen_sha256", frz.fingerprint_sha256],
         ["冻结记录内容指纹 content_sha256", frz.content_sha256],
         ["有效协议指纹 reconstructed_sha256",
          bundle["integrity"].reconstructed_sha256],
         ["观测状态指纹 observed_sha256", bundle["integrity"].observed_sha256]],
    ))
    add("")
    add("SHA-256 指纹链（逐受理变更一环）：")
    add("")
    add(io.markdown_table(
        ["环", "变更ID", "字段", "前指纹(前12)", "后指纹(前12)"],
        [[c["index"], c["change_id"], c["field"] or "—",
          c["before_sha256"][:12], c["after_sha256"][:12]]
         for c in bundle["chain"]],
    ))
    integ: IntegrityReport = bundle["integrity"]
    add(f"哈希链复核：**{'通过' if bundle['chain_verified'] else '失败'}**。")
    add("")
    add(f"- 已记录改动（有受理变更覆盖）：{', '.join(integ.documented_changes) or '无'}")
    add(f"- 未记录改动（判定为篡改并拦截）：{', '.join(integ.undocumented_changes) or '无'}")
    add(f"- 篡改判定：{'检测到并已拦截' if integ.tamper_detected else '未检测到'}")
    add(f"- 有效协议回退：{'是（丢弃未记录改动）' if integ.tamper_detected else '否'}")
    add("")
    add(f"完整性与规则校验问题总数：{len(bundle['issues'])}。")
    add("")

    add("## 10. 验收断言逐条结果（基于产物内容 / 真实复算）")
    add("")
    add(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail]
         for c in bundle["checks"]],
    ))
    add("")

    add("## 11. 口径说明")
    add("")
    add("- 自检（selftest）模式使用 selftest_inputs/ 中标注 SYNTHETIC 的材料，"
        "其产物不是科研结论，仅用于验证代码路径真实可执行。")
    add("- 真实（real）模式要求 inputs/ 中由研究者录入的材料；缺输入时步骤被阻塞，"
        "程序不生成任何替代内容。")
    add("- 程序只校验审批字段存在性，不判断审批是否恰当；不代替人工审批。")
    add("- 程序只做格式/时序/指纹复算，不代执行实验、不下达研究判定。")
    add("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 14. 确定性自测（不依赖外部文件 / 网络）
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


def _mk_policy(**overrides: Any) -> RetryPolicy:
    base = RetryPolicy(
        max_retries=3,
        backoff_strategy="exponential",
        backoff_base_seconds=2.0,
        backoff_multiplier=2.0,
        retryable_categories=["timeout", "rate_limit", "transient_network"],
        non_retryable_categories=["invalid_input", "schema_mismatch"],
        failure_record_fields=list(MANDATORY_FAILURE_FIELDS) + ["message"],
        continue_on_failure=True,
        max_total_attempts=4,
    )
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def _mk_change(**overrides: Any) -> dict[str, Any]:
    record = {
        "change_id": "CHG-T1",
        "field": "parameters.learning_rate.value",
        "before_value": "0.001",
        "after_value": "0.0005",
        "reason": "依据预实验记录下调学习率以稳定收敛",
        "applicant": "researcher_a",
        "approver": "pi_chen",
        "approved_at": "2026-11-11T10:00:00Z",
        "timestamp": "2026-11-11T10:05:00Z",
    }
    record.update(overrides)
    return record


def _config_stub() -> dict[str, Any]:
    return {
        "max_retries_cap": DEFAULT_MAX_RETRIES_CAP,
        "min_sections": DEFAULT_MIN_SECTIONS,
        "min_params": DEFAULT_MIN_PARAMS,
        "min_exec_records": DEFAULT_MIN_EXEC_RECORDS,
        "min_change_records": DEFAULT_MIN_CHANGE_RECORDS,
        "min_failure_fields": DEFAULT_MIN_FAILURE_FIELDS,
        "strict_freeze": DEFAULT_STRICT_FREEZE,
        "duration_p95": DEFAULT_DURATION_P95,
    }


def _full_entries() -> dict[str, Any]:
    return {
        "version": "1.0.0",
        "dataset_and_split": {
            "train": {"path": "data/train", "ratio": 0.7, "seed": 1},
            "val": {"path": "data/val", "ratio": 0.2, "seed": 1},
            "test": {"path": "data/test", "ratio": 0.1, "seed": 1},
        },
        "parameters": {
            "learning_rate": {"value": 0.001, "derivation": "0.001", "unit": "-"},
            "batch_size": {"value": 32, "derivation": "32", "unit": "samples"},
            "rounds": {"value": 5, "derivation": "5", "unit": "count"},
            "conditions": {"value": 3, "derivation": "3", "unit": "count"},
            "samples_per_condition": {"value": 100, "derivation": "100", "unit": "count"},
            "total_runs": {"value": 1500,
                           "derivation": "rounds * conditions * samples_per_condition",
                           "unit": "count"},
            "max_attempts_per_sample": {"value": 4, "derivation": "3 + 1", "unit": "count"},
        },
        "seed": 20261115,
        "evaluation_metrics": ["exact_match", "f1", "latency_ms"],
        "system_inventory": [
            {"component": "runner", "version": "2.4.1"},
            {"component": "model", "version": "0.9.3"},
        ],
        "run_order": ["load_dataset", "init_seed", "warmup", "run_condition", "finalize"],
        "stopping_conditions": [
            {"condition": "max_rounds_reached", "threshold": 5},
            {"condition": "wall_clock_budget", "threshold_minutes": 180},
        ],
    }


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    cfg = _config_stub()

    # --- 规格与常量 ---
    cases.append(_case("step_num_literal", STEP_NUM, 56))
    cases.append(_case("slug_matches_spec", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("schema_components_count", len(SCHEMA_COMPONENTS), 9))
    cases.append(_case("backoff_strategies_count", len(BACKOFF_STRATEGIES), 4))

    # --- ISO8601 解析与时区规范化 ---
    cases.append(_case("iso_utc_equivalence",
                       parse_timestamp("2026-01-15T10:00:00+08:00").unix_seconds,
                       parse_timestamp("2026-01-15T02:00:00Z").unix_seconds,
                       tolerance=1e-6))
    cases.append(_case("iso_epoch_zero",
                       parse_timestamp("1970-01-01T00:00:00Z").unix_seconds, 0.0,
                       tolerance=1e-6))
    cases.append(_case("iso_offset_plus_eight",
                       parse_timestamp("2026-01-15T08:00:00+08:00").offset_minutes, 480))
    cases.append(_case("iso_offset_negative",
                       parse_timestamp("2026-01-15T00:00:00-05:30").offset_minutes, -330))
    cases.append(_case("iso_naive_not_explicit",
                       parse_timestamp("2026-01-15T00:00:00").explicit_tz, False))
    cases.append(_case("iso_z_explicit",
                       parse_timestamp("2026-01-15T00:00:00Z").explicit_tz, True))
    cases.append(_case("iso_utc_iso_string",
                       parse_timestamp("2026-01-15T00:00:00Z").utc_iso,
                       "2026-01-15T00:00:00+00:00"))
    cases.append(_case("iso_fractional_seconds",
                       parse_timestamp("2026-01-15T00:00:00.5Z").unix_seconds
                       - parse_timestamp("2026-01-15T00:00:00Z").unix_seconds,
                       0.5, tolerance=1e-6))
    cases.append(_case("iso_compact_offset",
                       parse_timestamp("2026-01-15T08:00:00+0800").offset_minutes, 480))
    cases.append(_case("iso_invalid_raises",
                       _expect_raises(lambda: parse_timestamp("not-a-date"),
                                      ProtocolSchemaError), True))
    cases.append(_case("canonical_utc_offset",
                       canonical_utc("2026-01-15T10:00:00+08:00"),
                       "2026-01-15T02:00:00+00:00"))

    # --- 数值内核（已知参考值）---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_quartile", percentile([0, 10], 0.25), 2.5))
    cases.append(_case("percentile_min", percentile([5, 7, 9], 0.0), 5.0))
    cases.append(_case("percentile_max", percentile([5, 7, 9], 1.0), 9.0))
    cases.append(_case("safe_eval_precedence", safe_eval("2+3*4", {}), 14))
    cases.append(_case("safe_eval_variables",
                       safe_eval("rounds * conditions", {"rounds": 5, "conditions": 3}), 15))
    cases.append(_case("safe_eval_unary_pow", safe_eval("-2**3", {}), -8))
    cases.append(_case("safe_eval_reject_call",
                       _expect_raises(lambda: safe_eval("__import__('os')", {}),
                                      ValueError), True))
    cases.append(_case("safe_eval_reject_name",
                       _expect_raises(lambda: safe_eval("unknown", {}), ValueError), True))
    cases.append(_case("sha256_known_reference", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("hex64_valid", is_hex64(sha256_hex("abc")), True))
    cases.append(_case("hex64_invalid", is_hex64("xyz"), False))

    # --- 文本 / 结构工具 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("flatten_paths_nested",
                       flatten_paths({"a": {"b": 1}}), {"a.b": 1}))
    cases.append(_case("flatten_paths_list",
                       flatten_paths({"x": [1, 2]}), {"x.0": 1, "x.1": 2}))
    cases.append(_case("get_path_dict", get_path({"a": {"b": 7}}, "a.b"), 7))
    cases.append(_case("get_path_list", get_path({"x": [10, 20]}, "x.1"), 20))
    probe = {"a": {"b": 1}}
    set_path(probe, "a.b", 9)
    cases.append(_case("set_path_roundtrip", get_path(probe, "a.b"), 9))
    cases.append(_case("valid_field_path_ok", valid_field_path("a.0.b"), True))
    cases.append(_case("valid_field_path_bad", valid_field_path("a..b"), False))
    cases.append(_case("fingerprint_sort_stable",
                       fingerprint({"a": 1, "b": 2}), fingerprint({"b": 2, "a": 1})))
    cases.append(_case("fingerprint_changes",
                       fingerprint({"a": 1}) != fingerprint({"a": 2}), True))
    cases.append(_case("diff_payloads_detects",
                       diff_payloads({"a": 1, "b": 2}, {"a": 1, "b": 3}),
                       {"b": [2, 3]}))

    # --- 重试/失败规则 ---
    pol = _mk_policy()
    cases.append(_case("backoff_exponential",
                       compute_backoff_schedule(pol), [2.0, 4.0, 8.0]))
    cases.append(_case("backoff_linear",
                       compute_backoff_schedule(_mk_policy(backoff_strategy="linear")),
                       [2.0, 4.0, 6.0]))
    cases.append(_case("backoff_constant",
                       compute_backoff_schedule(_mk_policy(backoff_strategy="constant")),
                       [2.0, 2.0, 2.0]))
    cases.append(_case("classify_retryable", classify_error("timeout", pol), "retryable"))
    cases.append(_case("classify_non_retryable",
                       classify_error("invalid_input", pol), "non_retryable"))
    cases.append(_case("classify_unknown", classify_error("weird", pol), "unknown"))
    cases.append(_case("decide_retry_with_budget", decide_retry(1, "timeout", pol), True))
    cases.append(_case("decide_retry_budget_exhausted",
                       decide_retry(4, "timeout", pol), False))
    cases.append(_case("decide_retry_non_retryable",
                       decide_retry(1, "invalid_input", pol), False))
    cases.append(_case("valid_policy_no_issues", len(validate_retry_policy(pol, cfg)), 0))
    overlap = _mk_policy(non_retryable_categories=["timeout", "schema_mismatch"])
    cases.append(_case("policy_overlap_detected",
                       len(validate_retry_policy(overlap, cfg)) > 0, True))
    cases.append(_case("policy_zero_base_detected",
                       len(validate_retry_policy(_mk_policy(backoff_base_seconds=0), cfg)) > 0,
                       True))

    # --- 冻结先于执行（含时区规范化 + 严格性）---
    valid_execs = build_execution_records([
        {"record_id": "E1", "sample_id": "S1",
         "started_at": "2026-11-10T10:00:00Z", "ended_at": "2026-11-10T10:05:00Z",
         "status": "ok", "attempt": 1, "error_category": ""},
        {"record_id": "E2", "sample_id": "S2",
         "started_at": "2026-11-10T18:30:00+08:00",
         "ended_at": "2026-11-10T18:35:00+08:00",
         "status": "failed", "attempt": 1, "error_category": "timeout"},
    ], pol)
    cases.append(_case("freeze_order_valid",
                       validate_freeze_order("2026-11-10T09:00:00Z", valid_execs)["ok"], True))
    cases.append(_case("freeze_order_violation_raises",
                       _expect_raises(
                           lambda: validate_freeze_order(
                               "2026-11-11T00:00:00Z", valid_execs),
                           FreezeOrderViolation), True))
    equal_execs = build_execution_records([
        {"record_id": "E9", "sample_id": "S9",
         "started_at": "2026-01-15T08:00:00+08:00",
         "ended_at": "2026-01-15T08:01:00+08:00",
         "status": "ok", "attempt": 1, "error_category": ""},
    ], pol)
    cases.append(_case("freeze_order_strict_equality_rejected",
                       _expect_raises(
                           lambda: validate_freeze_order(
                               "2026-01-15T00:00:00Z", equal_execs),
                           FreezeOrderViolation), True))
    cases.append(_case("exec_tz_normalized_utc",
                       valid_execs[1].started_at_utc, "2026-11-10T10:30:00+00:00"))
    cases.append(_case("exec_duration_recomputed",
                       valid_execs[0].duration_seconds, 300.0))
    cases.append(_case("duration_metrics_median",
                       duration_metrics(valid_execs, 0.95)["median_seconds"], 300.0))

    # --- 变更记录：缺理由 / 缺审批拦截 ---
    frozen_unix = parse_timestamp("2026-11-10T09:00:00Z").unix_seconds
    accepted1, intercepted1 = evaluate_change_records([_mk_change()], frozen_unix)
    cases.append(_case("change_valid_accepted",
                       (len(accepted1), len(intercepted1)), (1, 0)))
    missing_reason = _mk_change(reason="   ")
    accepted2, intercepted2 = evaluate_change_records([missing_reason], frozen_unix)
    cases.append(_case("change_missing_reason_intercepted",
                       (len(accepted2), len(intercepted2)), (0, 1)))
    cases.append(_case("change_missing_reason_cause",
                       "missing_reason" in intercepted2[0].intercept_reason, True))
    missing_approval = _mk_change(approver="")
    accepted3, intercepted3 = evaluate_change_records([missing_approval], frozen_unix)
    cases.append(_case("change_missing_approval_intercepted",
                       (len(accepted3), len(intercepted3)), (0, 1)))
    cases.append(_case("change_missing_approval_cause",
                       "missing_approval" in intercepted3[0].intercept_reason, True))
    cases.append(_case("change_magnitude_computed",
                       accepted1[0].change_magnitude > 0, True))

    # --- 完整性：指纹链 + 冻结后篡改检测 ---
    frozen_payload = {"seed": 1, "parameters": {"lr": 0.1}}
    accepted_change = ChangeRecord(change_id="C1", field="parameters.lr",
                                   before_value=0.1, after_value=0.05,
                                   status="accepted")
    clean_obs = {"seed": 1, "parameters": {"lr": 0.05}}
    integ_clean, recon_clean = verify_post_freeze(frozen_payload, clean_obs,
                                                  [accepted_change])
    cases.append(_case("integrity_clean_no_tamper", integ_clean.tamper_detected, False))
    cases.append(_case("integrity_clean_reconstructed",
                       recon_clean, clean_obs))
    tampered_obs = {"seed": 999, "parameters": {"lr": 0.05}}
    integ_bad, recon_bad = verify_post_freeze(frozen_payload, tampered_obs,
                                              [accepted_change])
    cases.append(_case("integrity_tamper_detected", integ_bad.tamper_detected, True))
    cases.append(_case("integrity_undocumented_field",
                       integ_bad.undocumented_changes, ["seed"]))
    cases.append(_case("integrity_blocked_field", integ_bad.blocked_fields, ["seed"]))
    cases.append(_case("integrity_revert_to_frozen_seed", recon_bad["seed"], 1))
    chain = build_fingerprint_chain(frozen_payload, [accepted_change])
    cases.append(_case("chain_length", len(chain), 2))
    cases.append(_case("chain_verifies", verify_chain(chain, clean_obs), True))
    cases.append(_case("chain_broken_detected",
                       verify_chain(chain, tampered_obs), False))

    # --- 状态机 ---
    cases.append(_case("sm_draft_freeze", transition("draft", "freeze"), "frozen"))
    cases.append(_case("sm_frozen_amend", transition("frozen", "amend"), "amended"))
    cases.append(_case("sm_amended_amend", transition("amended", "amend"), "amended"))
    cases.append(_case("sm_amended_seal", transition("amended", "seal"), "sealed"))
    cases.append(_case("sm_terminal_rejects",
                       _expect_raises(lambda: transition("sealed", "amend"),
                                      StateMachineError), True))
    cases.append(_case("sm_draft_cannot_amend",
                       _expect_raises(lambda: transition("draft", "amend"),
                                      StateMachineError), True))
    sm_trans, sm_rejected, sm_final = run_state_machine([accepted_change],
                                                        "2026-11-10T09:00:00Z")
    cases.append(_case("sm_run_final_state", sm_final, "sealed"))
    cases.append(_case("sm_run_terminal_rejected", sm_rejected, True))
    cases.append(_case("sm_run_transition_count", len(sm_trans), 4))

    # --- schema 完整性 ---
    cases.append(_case("completeness_full_ok",
                       len([i for i in validate_completeness(
                           _full_entries(), "2026-11-10T09:00:00Z", cfg)
                           if i["level"] == "error"]), 0))
    broken_entries = _full_entries()
    broken_entries.pop("seed")
    cases.append(_case("completeness_missing_section",
                       len([i for i in validate_completeness(
                           broken_entries, "2026-11-10T09:00:00Z", cfg)
                           if i["level"] == "error"]) > 0, True))
    cases.append(_case("sections_present_count",
                       len(sections_present(_full_entries(), "2026-11-10T09:00:00Z")), 9))
    cases.append(_case("recompute_params_all_match",
                       all(p.recompute_match for p in
                           recompute_parameters(_full_entries()["parameters"])), True))

    # --- dataclass JSON 往返一致性 ---
    ts = parse_timestamp("2026-01-15T10:00:00+08:00")
    cases.append(_case("roundtrip_timestamp",
                       TimestampSpec.from_dict(ts.to_dict()).to_dict(), ts.to_dict()))
    ps = ParameterSpec(key="k", value=4, derivation="2+2", unit="u",
                       recomputed=4, recompute_match=True)
    cases.append(_case("roundtrip_parameter",
                       ParameterSpec.from_dict(ps.to_dict()).to_dict(), ps.to_dict()))
    cases.append(_case("roundtrip_retry_policy",
                       RetryPolicy.from_dict(pol.to_dict()).to_dict(), pol.to_dict()))
    cr = ChangeRecord.from_dict(_mk_change())
    cases.append(_case("roundtrip_change_record",
                       ChangeRecord.from_dict(cr.to_dict()).to_dict(), cr.to_dict()))
    er = valid_execs[0]
    cases.append(_case("roundtrip_execution_record",
                       ExecutionRecord.from_dict(er.to_dict()).to_dict(), er.to_dict()))
    fr = FreezeRecord(version="1.0", frozen_at_utc="2026-01-15T00:00:00+00:00",
                      fingerprint_sha256=sha256_hex("x"), state="frozen",
                      section_count=9, entry_count=7)
    cases.append(_case("roundtrip_freeze_record",
                       FreezeRecord.from_dict(fr.to_dict()).to_dict(), fr.to_dict()))
    cases.append(_case("roundtrip_integrity_report",
                       IntegrityReport.from_dict(integ_bad.to_dict()).to_dict(),
                       integ_bad.to_dict()))
    doc = ProtocolDocument(version="1.0", frozen_at="2026-11-10T09:00:00Z",
                           data_origin="SYNTHETIC_SELFTEST", inputs_notice=SELFTEST_NOTICE,
                           entries=_full_entries(), params=[ps], retry=pol,
                           executions=[er], changes=[cr],
                           sections_present=list(SCHEMA_COMPONENTS))
    cases.append(_case("roundtrip_protocol_document",
                       ProtocolDocument.from_dict(doc.to_dict()).to_dict(), doc.to_dict()))
    return cases


# ---------------------------------------------------------------------------
# 15. Step 类：装载 -> 真实计算 -> 写产物 -> 验收
# ---------------------------------------------------------------------------


class Step056(Step):
    """056 experiment_protocol：协议冻结、时序守卫、变更拦截与完整性复算。"""

    SPEC_NUM = 56  # 与 steps_data.py 的 num=56 对应（审计按字面量校验）
    requires_human = False
    description = ("冻结实验协议并程序化校验：协议先于执行冻结、重试/失败规则成文、"
                   "协议变更需记录理由；含 SHA-256 指纹与篡改检测")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.doc: ProtocolDocument | None = None
        self.aux: dict[str, Any] = {}
        self.freeze_report: dict[str, Any] = {}
        self.freeze_record: FreezeRecord = FreezeRecord()
        self.accepted: list[ChangeRecord] = []
        self.intercepted: list[ChangeRecord] = []
        self.transitions: list[dict[str, Any]] = []
        self.terminal_rejected: bool = False
        self.final_state: str = "draft"
        self.chain: list[dict[str, Any]] = []
        self.chain_verified: bool = False
        self.integrity: IntegrityReport = IntegrityReport()
        self.effective_payload: dict[str, Any] = {}
        self.backoff_schedule: list[float] = []
        self.duration: dict[str, Any] = {}
        self.exec_rows: list[dict[str, Any]] = []
        self.issues: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_available: bool = False

    def _analyze(self) -> None:
        assert self.doc is not None
        doc = self.doc
        frozen_payload = self.aux["frozen_payload"]
        observation = self.aux["observation"]

        # (1) 协议先于执行冻结：违反即抛 FreezeOrderViolation（判不合格）。
        self.freeze_report = validate_freeze_order(doc.frozen_at, doc.executions)
        freeze_unix = float(self.freeze_report["freeze_unix_seconds"])

        # (2) 冻结内容 SHA-256 指纹。
        canonical = frozen_payload
        fp = fingerprint(canonical)
        record_payload = {
            "version": doc.version,
            "frozen_at_raw": doc.frozen_at,
            "frozen_at_utc": parse_timestamp(doc.frozen_at).utc_iso,
            "fingerprint_sha256": fp,
            "content_sha256": fingerprint(canonical),
            "state": "frozen",
            "section_count": len(doc.sections_present),
            "entry_count": len(flatten_paths(canonical)),
        }
        self.freeze_record = FreezeRecord.from_dict(record_payload)

        # (3) 重试规则复算。
        self.backoff_schedule = compute_backoff_schedule(doc.retry)
        self.duration = duration_metrics(doc.executions, self.config["duration_p95"])
        self.exec_rows = render_exec_rows(doc.executions)

        # (4) 变更记录评估：缺理由/缺审批即拦截。
        self.accepted, self.intercepted = evaluate_change_records(
            [c.to_dict() for c in doc.changes], freeze_unix)

        # (5) 冻结后篡改检测 + 有效协议重构。
        self.integrity, self.effective_payload = verify_post_freeze(
            frozen_payload, observation, self.accepted)
        self.chain = build_fingerprint_chain(frozen_payload, self.accepted)
        self.chain_verified = verify_chain(self.chain, self.effective_payload)

        # (6) 状态机推进（仅已受理变更生效），并验证终态拒动作。
        self.transitions, self.terminal_rejected, self.final_state = run_state_machine(
            self.accepted, self.freeze_record.frozen_at_utc)

        # (7) 汇总问题清单（合规性错误与完整性告警）。
        self.issues = []
        for issue in self.aux["completeness_issues"]:
            self.issues.append({"level": issue["level"], "field": issue["field"],
                                "message": issue["message"]})
        for issue in self.aux["retry_issues"]:
            self.issues.append({"level": issue["level"], "field": issue["field"],
                                "message": issue["message"]})

        # (8) 可选上游 055：存在则纳入血缘，缺失不作失败，如实记录。
        upstream = self.ctx.upstream(UPSTREAM_NUM, optional=True)
        self.upstream_available = upstream is not None and upstream.exists

    def _build_bundle(self, report_text: str | None) -> dict[str, Any]:
        assert self.doc is not None
        for index, trans in enumerate(self.transitions, 1):
            trans.setdefault("index", index)
        return {
            "doc": self.doc,
            "freeze_utc": self.freeze_report.get("freeze_utc", ""),
            "freeze_report": self.freeze_report,
            "freeze_record": self.freeze_record,
            "exec_rows": self.exec_rows,
            "duration_metrics": self.duration,
            "backoff_schedule": self.backoff_schedule,
            "retry_issues": self.aux["retry_issues"],
            "accepted": self.accepted,
            "intercepted": self.intercepted,
            "missing_reason_intercepts": sum(
                1 for c in self.intercepted if "missing_reason" in c.intercept_reason),
            "transitions": self.transitions,
            "terminal_rejected": self.terminal_rejected,
            "final_state": self.final_state,
            "chain": self.chain,
            "chain_verified": self.chain_verified,
            "integrity": self.integrity,
            "issues": self.issues,
            "checks": self._checks(report_text=report_text),
        }

    def _write(self) -> list[Any]:
        assert self.doc is not None
        store = self.store
        self.selftest_results = self_test()
        doc = self.doc
        written: list[Any] = []

        # 结构化 JSON：整份协议文档（可反序列化回 dataclass）。
        written.append(store.write_json(ARTIFACT_PROTOCOL_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "frozen_payload": self.aux["frozen_payload"],
            "effective_payload": self.effective_payload,
            "observation": self.aux["observation"],
            "dataset": doc.to_dict(),
        }))

        # CSV：逐条参数可复算 + 执行记录（含 UTC 规范化时间戳）。
        written.append(store.write_csv(ARTIFACT_PARAMS_CSV,
                                       render_param_rows(doc.params),
                                       fieldnames=list(PARAM_CSV_FIELDS)))
        written.append(store.write_csv(ARTIFACT_EXEC_CSV, self.exec_rows,
                                       fieldnames=list(EXEC_CSV_FIELDS)))

        # JSONL：变更记录（受理 + 拦截）、指纹链、状态机迁移。
        written.append(store.write_jsonl(ARTIFACT_CHANGES_JSONL,
                                         render_change_rows(self.accepted, self.intercepted)))
        written.append(store.write_jsonl(ARTIFACT_FINGERPRINT_JSONL, self.chain))
        written.append(store.write_jsonl(ARTIFACT_STATE_JSONL, self.transitions))

        # 冻结记录 + 完整性报告。
        written.append(store.write_json(ARTIFACT_FREEZE_JSON,
                                        self.freeze_record.to_dict()))
        written.append(store.write_json(ARTIFACT_INTEGRITY_JSON, {
            "integrity": self.integrity.to_dict(),
            "chain_verified": self.chain_verified,
            "effective_payload": self.effective_payload,
            "duration_metrics": self.duration,
            "backoff_schedule": self.backoff_schedule,
        }))

        # 自测与核验记录。
        written.append(store.write_json(ARTIFACT_SELFTEST,
                                        render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        render_verification_payload(
                                            doc, self.issues, self.freeze_report,
                                            self.integrity, len(self.accepted),
                                            len(self.intercepted),
                                            self.terminal_rejected)))

        # 主产物两遍渲染，使报告内嵌的验收断言表与最终状态一致。
        preview_bundle = self._build_bundle(report_text="")
        preview_report = render_markdown(preview_bundle)
        preview_bundle["checks"] = self._checks(report_text=preview_report)
        final_report = render_markdown(preview_bundle)
        written.append(store.write_text(ARTIFACT_MD, final_report))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.doc, self.aux = load_protocol_dataset(self.ctx, self.config)
        self._analyze()
        written = self._write()
        assert self.doc is not None
        doc = self.doc
        return self.ctx.result(
            artifacts=written,
            metrics={
                "schema_sections_present": len(doc.sections_present),
                "schema_sections_required": len(SCHEMA_COMPONENTS),
                "parameter_count": len(doc.params),
                "parameters_recomputable": sum(1 for p in doc.params if p.recompute_match),
                "execution_record_count": len(doc.executions),
                "freeze_order_checked_timestamps": self.freeze_report.get(
                    "checked_timestamps", 0),
                "freeze_order_violations": len(self.freeze_report.get("violations", [])),
                "accepted_change_count": len(self.accepted),
                "intercepted_change_count": len(self.intercepted),
                "missing_reason_intercepts": sum(
                    1 for c in self.intercepted if "missing_reason" in c.intercept_reason),
                "tamper_detected": self.integrity.tamper_detected,
                "undocumented_changes": len(self.integrity.undocumented_changes),
                "fingerprint": self.freeze_record.fingerprint_sha256,
                "chain_verified": self.chain_verified,
                "terminal_state_rejects_actions": self.terminal_rejected,
                "final_state": self.final_state,
                "self_test_passed": sum(1 for c in self.selftest_results if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_055_available": self.upstream_available,
                "data_origin": doc.data_origin,
            },
            note="协议条目、冻结/执行时间戳、重试规则、变更记录与观测状态均来自输入材料；"
                 "程序只做解析、时区规范化、逐条复算、时序守卫、缺理由拦截、指纹与篡改检测，"
                 "不代执行实验、不代替人工审批",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 056 验收标准逐条转成基于产物内容 / 真实复算的断言。"""
        doc = self.doc
        checks: list[Check] = []
        if doc is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        # 1. schema 组件齐备
        checks.append(Check(
            "schema_sections_complete",
            len(doc.sections_present) == len(SCHEMA_COMPONENTS),
            f"齐备组件 {len(doc.sections_present)}/{len(SCHEMA_COMPONENTS)}",
            ARTIFACT_PROTOCOL_JSON))

        # 2. 协议先于执行冻结：从结构化 JSON 重新解析并复算 UTC 比较
        try:
            payload = self.store.read_json(ARTIFACT_PROTOCOL_JSON)
            rebuilt = ProtocolDocument.from_dict(payload["dataset"])
            recomputed = validate_freeze_order(rebuilt.frozen_at, rebuilt.executions)
            order_ok = bool(recomputed.get("ok")) and not recomputed.get("violations")
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError,
                FreezeOrderViolation, ProtocolSchemaError):
            order_ok = False
        checks.append(Check(
            "freeze_strictly_before_all_executions",
            order_ok,
            "从结构化 JSON 反序列化后复算：冻结严格早于所有执行记录时间戳",
            ARTIFACT_PROTOCOL_JSON))

        # 3. 时区规范化确实生效（存在显式非 UTC 偏移且折算正确）
        normalized_ok = any(
            r.explicit_tz and r.offset_minutes != 0
            and canonical_utc(r.started_at_raw) == r.started_at_utc
            for r in doc.executions)
        checks.append(Check(
            "timezone_normalization_applied",
            normalized_ok,
            "至少一条执行记录带非 UTC 偏移且 UTC 折算可复算一致",
            ARTIFACT_EXEC_CSV))

        # 4. 重试规则字段成文（结构化 JSON 存在且字段齐全）
        checks.append(Check(
            "retry_policy_written",
            bool(doc.retry.backoff_strategy) and bool(doc.retry.failure_record_fields)
            and bool(doc.retry.retryable_categories)
            and bool(doc.retry.non_retryable_categories),
            f"策略={doc.retry.backoff_strategy}，失败格式字段 "
            f"{len(doc.retry.failure_record_fields)} 个",
            ARTIFACT_PROTOCOL_JSON))

        # 5. 重试规则逻辑一致性 + 退避调度可复算
        retry_errors = [i for i in self.aux["retry_issues"] if i["level"] == "error"]
        schedule_ok = self.backoff_schedule == compute_backoff_schedule(doc.retry)
        checks.append(Check(
            "retry_policy_logically_consistent",
            not retry_errors and schedule_ok,
            f"规则错误 {len(retry_errors)} 条，退避调度复算一致={schedule_ok}",
            ARTIFACT_INTEGRITY_JSON))

        # 6. 已受理变更均理由非空且审批存在
        accepted_ok = bool(self.accepted) and all(
            normalize_whitespace(c.reason)
            and normalize_whitespace(c.approver)
            and normalize_whitespace(c.approved_at)
            for c in self.accepted)
        checks.append(Check(
            "accepted_changes_have_reason_and_approval",
            accepted_ok,
            f"已受理 {len(self.accepted)} 条，全部含非空理由与审批",
            ARTIFACT_CHANGES_JSONL))

        # 7. 缺理由变更被拦截（自检材料刻意含一条缺理由变更）
        missing = [c for c in self.intercepted if "missing_reason" in c.intercept_reason]
        checks.append(Check(
            "missing_reason_changes_intercepted",
            len(missing) >= 1 and len(self.accepted) + len(self.intercepted)
            == len(doc.changes),
            f"缺理由拦截 {len(missing)} 条；受理+拦截={len(self.accepted)+len(self.intercepted)}"
            f" 应等于输入变更 {len(doc.changes)}",
            ARTIFACT_CHANGES_JSONL))

        # 8. 冻结记录含合法 SHA-256 指纹
        checks.append(Check(
            "freeze_fingerprint_present",
            is_hex64(self.freeze_record.fingerprint_sha256)
            and self.freeze_record.fingerprint_sha256 == fingerprint(
                self.aux["frozen_payload"]),
            f"冻结指纹 {self.freeze_record.fingerprint_sha256[:12]}… 与载荷复算一致",
            ARTIFACT_FREEZE_JSON))

        # 9. 冻结后篡改检测有效（自检材料刻意含一处未记录改动）
        checks.append(Check(
            "post_freeze_tamper_detected_and_blocked",
            self.integrity.tamper_detected
            and bool(self.integrity.undocumented_changes)
            and self.integrity.blocked_fields == self.integrity.undocumented_changes,
            f"未记录改动 {len(self.integrity.undocumented_changes)} 处并已全部拦截",
            ARTIFACT_INTEGRITY_JSON))

        # 10. SHA-256 哈希链复核通过
        checks.append(Check(
            "fingerprint_chain_verified",
            self.chain_verified and len(self.chain) == len(self.accepted) + 1,
            f"哈希链 {len(self.chain)} 环，末环与有效协议指纹一致",
            ARTIFACT_FINGERPRINT_JSONL))

        # 11. 状态机终态拒动作
        checks.append(Check(
            "state_machine_terminal_rejects_actions",
            self.terminal_rejected and self.final_state == "sealed",
            f"终态 {self.final_state} 拒绝后续动作={self.terminal_rejected}",
            ARTIFACT_STATE_JSONL))

        # 12. 状态迁移序列合法
        valid_transitions = all(
            t.get("ok") or t.get("rejected")
            for t in self.transitions) and len(self.transitions) >= 3
        checks.append(Check(
            "state_transitions_valid",
            valid_transitions,
            f"记录迁移 {len(self.transitions)} 条，均合法或为终态拒绝",
            ARTIFACT_STATE_JSONL))

        # 13. 逐条参数可复算
        checks.append(Check(
            "parameters_all_recomputable",
            bool(doc.params) and all(p.recompute_match for p in doc.params),
            f"{sum(1 for p in doc.params if p.recompute_match)}/{len(doc.params)}"
            " 条参数声明值与推导式复算一致",
            ARTIFACT_PARAMS_CSV))

        # 14. 结构化 JSON 往返一致
        try:
            payload = self.store.read_json(ARTIFACT_PROTOCOL_JSON)
            roundtrip = ProtocolDocument.from_dict(payload["dataset"]).to_dict()
            roundtrip_ok = roundtrip == payload["dataset"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容逐字段一致",
            ARTIFACT_PROTOCOL_JSON))

        # 15. CSV 行数与参数/执行记录数一致
        try:
            param_rows = io.read_csv(self.store.resolve(ARTIFACT_PARAMS_CSV))
            exec_rows = io.read_csv(self.store.resolve(ARTIFACT_EXEC_CSV))
            csv_ok = len(param_rows) == len(doc.params) \
                and len(exec_rows) == len(doc.executions)
        except (FileNotFoundError, OSError, ValueError):
            csv_ok = False
        checks.append(Check(
            "csv_row_counts_match",
            csv_ok,
            f"参数 CSV 行={len(doc.params)}，执行 CSV 行={len(doc.executions)}",
            ARTIFACT_PARAMS_CSV))

        # 16. 变更 JSONL 条数与输入一致
        try:
            change_rows = io.read_jsonl(self.store.resolve(ARTIFACT_CHANGES_JSONL))
            jsonl_ok = len(change_rows) == len(doc.changes)
        except (FileNotFoundError, OSError, ValueError):
            jsonl_ok = False
        checks.append(Check(
            "changes_jsonl_count_matches",
            jsonl_ok,
            f"变更 JSONL 行={len(doc.changes)}（受理+拦截全覆盖）",
            ARTIFACT_CHANGES_JSONL))

        # 17. 主产物含全部 schema 小节与数据来源声明
        headings_ok = bool(report_text) and all(
            f"## {i}." in report_text for i in range(1, 12))
        checks.append(Check(
            "markdown_contains_all_sections",
            headings_ok,
            "Markdown 报告含 1..11 全部小节",
            ARTIFACT_MD))

        # 18. 报告回写原始验收标准与数据来源
        checks.append(Check(
            "report_declares_origin_and_acceptance",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:8] in report_text
            and doc.data_origin in report_text,
            "报告回写规格验收标准并声明数据来源",
            ARTIFACT_MD))

        # 19. 无阻断级 schema / 规则错误
        blocking = [i for i in self.issues if i["level"] == "error"]
        checks.append(Check(
            "no_blocking_validation_errors",
            not blocking,
            f"阻断级错误 {len(blocking)} 条",
            ARTIFACT_VERIFICATION))

        # 20. 内嵌自测全部通过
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


STEP_CLASS = Step056


# ---------------------------------------------------------------------------
# 16. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 056 experiment_protocol：协议冻结、时序守卫与完整性复算")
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
