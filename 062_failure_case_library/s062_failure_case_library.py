# -*- coding: utf-8 -*-
"""步骤 062/100 · failure_case_library（失败案例库）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 记录所有失败案例
    输入  : 057-061
    输出  : 失败案例库
    产物  : outputs/062_failure_cases.jsonl
    验收  : 失败案例只增不减；每条含输入 / 期望 / 实际 / 环境引用

本模块做的是一件真实、有限、可复算的软件工作：把"一批失败案例候选"
变成带 schema、带四要素必填校验、带环境引用解析、带内容指纹判重、
带 SHA-256 哈希链、带来源步骤 / 运行引用可追溯、带分类统计与近似聚类的
**append-only 失败案例库**。主产物 ``062_failure_cases.jsonl`` 只允许逐行
追加，绝不允许整体重写覆盖；每次追加前后都做历史行字节不变性与计数
单调性复核；同一批候选连续执行两次时第二次必须零追加、文件字节不变。

案例 schema 覆盖十个字段：案例 ID、输入快照、期望、实际、环境引用 ID、
来源步骤、失败类别、严重度、时间、证据引用，另加内容指纹与链字段。
四要素（输入 / 期望 / 实际 / 环境引用）缺一即判不合格；环境引用必须能
解析到输入文件中的环境登记，悬空引用同样判不合格。不合格候选不会被
写进主库，而是连同具体判定原因落到独立的不合格明细产物里。

哈希链采用 prev_hash + record_hash 的 SHA-256 串联结构：每条记录的
record_hash 由"序号 + 前一条哈希 + 本条核心字段的规范 JSON"重算得到，
首条以全零的创世哈希为前驱。读取既有库时强制逐行复核，断链即抛
ChainIntegrityError，并提供可逐行重算的复核记录产物（不修改历史行）。

判重与聚类：内容指纹对四要素规范化文本做 SHA-256，同指纹候选只追加
第一条、历史行保留不删除；近似判重用规范化编辑距离 + Jaro-Winkler 度量，
以并查集连通分量把同指纹 / 近似指纹的案例聚成簇。分类统计给出严重度、
失败类别、来源步骤、环境引用的计数与占比，并计算实际结果文本长度与
严重度权重的线性插值分位数。

本模块明确不做、也绝不伪装做的事：
    * 不替研究者删改、压缩或重排历史失败案例；只追加，不覆盖既有记录含义。
    * 不把"格式合法"说成"失败已复核"；程序只做结构化与一致性校验。
    * 不写死任何失败结论；缺输入即由框架抛 EvidenceError 阻塞。
    * 不把自检合成数据冒充真实材料，输入标记如实写入汇总产物。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外只依赖 Python 标准库。可直接单跑：

    python 062_failure_case_library/s062_failure_case_library.py --self-test
    python 062_failure_case_library/s062_failure_case_library.py --selftest
    python -m research_agent run 062 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（062_failure_case_library/），不是 Python 包。
# 加入项目根，使 `python 062_failure_case_library/s062_failure_case_library.py
# --self-test` 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 62
SLUG = "failure_case_library"
INPUT_NAME = "062_input"

ARTIFACT_JSONL = "062_failure_cases.jsonl"
ARTIFACT_LIBRARY_JSON = "062_failure_library.json"
ARTIFACT_CSV = "062_failure_cases.csv"
ARTIFACT_MARKDOWN = "062_failure_cases.md"
ARTIFACT_CHAIN = "062_chain_verification.json"
ARTIFACT_CLUSTERS = "062_clusters.json"
ARTIFACT_REJECTED = "062_rejected_cases.json"
ARTIFACT_APPEND_LOG = "062_append_log.json"
ARTIFACT_IDEMPOTENCY = "062_idempotency.json"
ARTIFACT_TRACEABILITY = "062_traceability.json"
ARTIFACT_SELFTEST = "062_self_test.json"
ARTIFACT_VERIFICATION = "062_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
TIMESTAMP_UNKNOWN = "1970-01-01T00:00:00+00:00"
GENESIS_HASH = "0" * 64

# 四要素：输入 / 期望 / 实际 / 环境引用。缺一即不合格。
FOUR_ELEMENTS = ("input_snapshot", "expected", "actual", "env_ref")
# 环境引用必须解析到输入的环境登记；悬空引用单独判不合格。
SEVERITIES = ("low", "medium", "high", "critical")
SEVERITY_WEIGHTS = {"low": 1, "medium": 2, "high": 3, "critical": 4}
ALLOWED_SOURCE_STEPS = (57, 58, 59, 60, 61)
FAILURE_CATEGORIES = (
    "timeout", "crash", "assertion_mismatch", "data_missing",
    "numeric_divergence", "io_error", "config_error", "dependency_error",
)

DEFAULT_NEAR_DUPLICATE_THRESHOLD = 0.88
DEFAULT_CLUSTER_TEXT_FIELD = "actual"
QUANTILE_POINTS = (0.0, 0.25, 0.5, 0.75, 1.0)

# 哈希链的核心字段：record_hash 只由这些字段 + seq + prev_hash 决定，
# 复核时从文件读回同一组字段即可重算，record_hash 自身不参与计算。
CHAIN_CORE_FIELDS = (
    "case_id", "input", "input_snapshot", "expected", "actual", "env_ref",
    "source_step", "run_ref", "failure_category", "severity", "timestamp",
    "evidence_ref", "content_fingerprint",
)
CSV_FIELDS = (
    "seq", "case_id", "input", "input_snapshot", "expected", "actual",
    "env_ref", "source_step", "run_ref", "failure_category", "severity",
    "timestamp", "evidence_ref", "content_fingerprint", "prev_hash",
    "record_hash",
)
CHAIN_FIELDS = CSV_FIELDS

HASH_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
CASE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
ENV_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
ISO_TS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\+00:00|Z)?$")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
PUNCT_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序/完整性错误"
# ---------------------------------------------------------------------------


class CaseSchemaError(ValueError):
    """失败案例不符合本步骤 schema（结构、字段或枚举不合规）。"""


class EnvironmentReferenceError(ValueError):
    """环境登记不合法，或案例的环境引用无法解析到登记。"""


class LibraryInvariantError(RuntimeError):
    """违反"只增不减"或计数单调性不变式。"""


class ChainIntegrityError(RuntimeError):
    """哈希链断裂、行损坏或 record_hash 复核不一致。"""


class AppendIntegrityError(RuntimeError):
    """追加写破坏了历史行字节不变性，或行数增量与追加数不符。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class EnvironmentRecord:
    """一条环境登记：案例的 env_ref 必须解析到这里的 env_id。"""

    env_id: str
    os: str = ""
    runtime: str = ""
    python_version: str = ""
    seed: int = 0
    config_digest: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "env_id": self.env_id,
            "os": self.os,
            "runtime": self.runtime,
            "python_version": self.python_version,
            "seed": int(self.seed),
            "config_digest": self.config_digest,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "EnvironmentRecord":
        return cls(
            env_id=str(d.get("env_id", "")),
            os=str(d.get("os", "")),
            runtime=str(d.get("runtime", "")),
            python_version=str(d.get("python_version", "")),
            seed=_coerce_int(d.get("seed"), 0),
            config_digest=str(d.get("config_digest", "")),
            note=str(d.get("note", "")),
        )

    def digest(self) -> str:
        """环境登记的规范 JSON 摘要，供可追溯产物引用。"""
        return sha256_obj(self.to_dict())


@dataclass
class FailureCase:
    """一条失败案例核心记录（不含链字段）。

    ``input`` 是输入快照的规范化可读文本；``input_snapshot`` 保留原始结构化
    快照（字典 / 列表 / 字符串），二者同时落库，避免丢失原始输入语义。
    """

    case_id: str
    input: str
    input_snapshot: Any
    expected: str
    actual: str
    env_ref: str
    source_step: int = 0
    run_ref: str = ""
    failure_category: str = ""
    severity: str = "medium"
    timestamp: str = ""
    evidence_ref: str = ""
    content_fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "input": self.input,
            "input_snapshot": self.input_snapshot,
            "expected": self.expected,
            "actual": self.actual,
            "env_ref": self.env_ref,
            "source_step": int(self.source_step),
            "run_ref": self.run_ref,
            "failure_category": self.failure_category,
            "severity": self.severity,
            "timestamp": self.timestamp,
            "evidence_ref": self.evidence_ref,
            "content_fingerprint": self.content_fingerprint,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "FailureCase":
        return cls(
            case_id=str(d.get("case_id", "")),
            input=str(d.get("input", "")),
            input_snapshot=d.get("input_snapshot", d.get("input", "")),
            expected=str(d.get("expected", "")),
            actual=str(d.get("actual", "")),
            env_ref=str(d.get("env_ref", "")),
            source_step=_coerce_int(d.get("source_step"), 0),
            run_ref=str(d.get("run_ref", "")),
            failure_category=str(d.get("failure_category", "")),
            severity=str(d.get("severity", "medium")),
            timestamp=str(d.get("timestamp", "")),
            evidence_ref=str(d.get("evidence_ref", "")),
            content_fingerprint=str(d.get("content_fingerprint", "")),
        )


@dataclass
class ChainRecord:
    """入库记录：案例核心 + 序号 + 前驱哈希 + 本条记录哈希。"""

    seq: int
    case: FailureCase
    prev_hash: str
    record_hash: str

    def to_dict(self) -> dict[str, Any]:
        data = self.case.to_dict()
        data["seq"] = int(self.seq)
        data["prev_hash"] = self.prev_hash
        data["record_hash"] = self.record_hash
        return data

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ChainRecord":
        return cls(
            seq=_coerce_int(d.get("seq"), 0),
            case=FailureCase.from_dict(d),
            prev_hash=str(d.get("prev_hash", "")),
            record_hash=str(d.get("record_hash", "")),
        )


@dataclass
class CaseValidation:
    """单条候选的校验结果：是否合格、具体原因、环境是否解析、内容指纹。"""

    case_id: str
    valid: bool
    issues: list[str] = field(default_factory=list)
    env_resolved: bool = False
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "valid": bool(self.valid),
            "issues": list(self.issues),
            "env_resolved": bool(self.env_resolved),
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CaseValidation":
        return cls(
            case_id=str(d.get("case_id", "")),
            valid=bool(d.get("valid", False)),
            issues=[str(x) for x in d.get("issues", [])],
            env_resolved=bool(d.get("env_resolved", False)),
            fingerprint=str(d.get("fingerprint", "")),
        )


@dataclass
class AppendReport:
    """一次 append-only 追加前后可复核的全部计数与字节不变性结论。"""

    before_rows: int = 0
    after_rows: int = 0
    appended_count: int = 0
    duplicate_count: int = 0
    before_bytes: int = 0
    after_bytes: int = 0
    history_bytes_unchanged: bool = False
    count_monotonic: bool = False
    head_hash_before: str = ""
    head_hash_after: str = ""
    chain_valid: bool = False
    written_line_hashes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "before_rows": int(self.before_rows),
            "after_rows": int(self.after_rows),
            "appended_count": int(self.appended_count),
            "duplicate_count": int(self.duplicate_count),
            "before_bytes": int(self.before_bytes),
            "after_bytes": int(self.after_bytes),
            "history_bytes_unchanged": bool(self.history_bytes_unchanged),
            "count_monotonic": bool(self.count_monotonic),
            "head_hash_before": self.head_hash_before,
            "head_hash_after": self.head_hash_after,
            "chain_valid": bool(self.chain_valid),
            "written_line_hashes": list(self.written_line_hashes),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AppendReport":
        return cls(
            before_rows=_coerce_int(d.get("before_rows"), 0),
            after_rows=_coerce_int(d.get("after_rows"), 0),
            appended_count=_coerce_int(d.get("appended_count"), 0),
            duplicate_count=_coerce_int(d.get("duplicate_count"), 0),
            before_bytes=_coerce_int(d.get("before_bytes"), 0),
            after_bytes=_coerce_int(d.get("after_bytes"), 0),
            history_bytes_unchanged=bool(d.get("history_bytes_unchanged", False)),
            count_monotonic=bool(d.get("count_monotonic", False)),
            head_hash_before=str(d.get("head_hash_before", "")),
            head_hash_after=str(d.get("head_hash_after", "")),
            chain_valid=bool(d.get("chain_valid", False)),
            written_line_hashes=[str(x) for x in d.get("written_line_hashes", [])],
        )


@dataclass
class ClusterInfo:
    """一个同指纹 / 近似指纹簇。"""

    cluster_id: int
    representative_case_id: str
    representative_fingerprint: str
    member_case_ids: list[str] = field(default_factory=list)
    size: int = 0
    max_similarity: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": int(self.cluster_id),
            "representative_case_id": self.representative_case_id,
            "representative_fingerprint": self.representative_fingerprint,
            "member_case_ids": list(self.member_case_ids),
            "size": int(self.size),
            "max_similarity": float(self.max_similarity),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ClusterInfo":
        return cls(
            cluster_id=_coerce_int(d.get("cluster_id"), 0),
            representative_case_id=str(d.get("representative_case_id", "")),
            representative_fingerprint=str(d.get("representative_fingerprint", "")),
            member_case_ids=[str(x) for x in d.get("member_case_ids", [])],
            size=_coerce_int(d.get("size"), 0),
            max_similarity=float(d.get("max_similarity", 0.0)),
        )


@dataclass
class ChainVerification:
    """逐行哈希链复核记录：定位断链、给出重算值，不修改任何历史行。"""

    row_count: int = 0
    all_valid: bool = False
    broken_indices: list[int] = field(default_factory=list)
    head_hash: str = ""
    tail_hash: str = ""
    rows: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_count": int(self.row_count),
            "all_valid": bool(self.all_valid),
            "broken_indices": list(self.broken_indices),
            "head_hash": self.head_hash,
            "tail_hash": self.tail_hash,
            "rows": list(self.rows),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ChainVerification":
        return cls(
            row_count=_coerce_int(d.get("row_count"), 0),
            all_valid=bool(d.get("all_valid", False)),
            broken_indices=[_coerce_int(x, 0) for x in d.get("broken_indices", [])],
            head_hash=str(d.get("head_hash", "")),
            tail_hash=str(d.get("tail_hash", "")),
            rows=[dict(x) for x in d.get("rows", [])],
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、规范 JSON 与 SHA-256 内核
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格，并去掉首尾空白。"""
    return " ".join(str(text).split())


def fold_text(text: str) -> str:
    """NFKC 折叠 -> 小写 -> 标点转空格 -> 空白折叠，用于指纹与近似比较。"""
    folded = unicodedata.normalize("NFKC", str(text)).lower()
    return normalize_whitespace(folded.translate(PUNCT_TABLE))


def tokenize(text: str) -> list[str]:
    """按 Unicode 词元切分规范化文本，供 Jaccard / 词元统计使用。"""
    return WORD_RE.findall(fold_text(text))


def _json_fallback(value: Any) -> Any:
    """规范 JSON 的兜底序列化：容器与路径统一转成稳定字符串。"""
    if isinstance(value, (set, frozenset)):
        return sorted(str(x) for x in value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    return str(value)


def canonical_json(obj: Any) -> str:
    """键排序 + 紧凑分隔符 + 不转义非 ASCII 的规范 JSON 串。

    同一对象在不同执行里得到完全相同的字节串，是内容指纹、记录哈希与
    JSONL 行可复核的前提。
    """
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def sha256_text(text: str) -> str:
    """UTF-8 文本的 SHA-256 十六进制摘要。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    """任意对象的 SHA-256：先转规范 JSON，再对文本取摘要。"""
    return sha256_text(canonical_json(obj))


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


def normalized_edit_similarity(left: str, right: str) -> float:
    """1 - 归一化编辑距离，先做文本规范化，范围 [0,1]。"""
    a, b = fold_text(left), fold_text(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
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
    """词元集合 Jaccard 相似度，作为编辑距离之外的补充度量。"""
    a, b = set(tokenize(left)), set(tokenize(right))
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


# ---------------------------------------------------------------------------
# 4. 数值内核：分位数与分布
# ---------------------------------------------------------------------------


def percentile(values: Sequence[float], q: float) -> float:
    """线性插值分位数（type-7 定义），空序列返回 0.0。"""
    data = sorted(float(v) for v in values)
    if not data:
        return 0.0
    if not 0.0 <= q <= 1.0:
        raise ValueError("分位数 q 必须在 [0,1] 区间内")
    if len(data) == 1:
        return data[0]
    position = (len(data) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return data[lower]
    fraction = position - lower
    return data[lower] + (data[upper] - data[lower]) * fraction


def distribution(rows: Sequence[Mapping[str, Any]], key: str,
                 *, allowed: Sequence[Any] | None = None) -> dict[str, Any]:
    """对某字段做计数与占比分布；allowed 用于补齐显式零计数类别。"""
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row.get(key, ""))
        counts[value] = counts.get(value, 0) + 1
    if allowed is not None:
        for value in allowed:
            counts.setdefault(str(value), 0)
    total = len(rows)
    shares = {k: (round(c / total, 6) if total else 0.0)
              for k, c in counts.items()}
    return {"key": key, "total": total, "counts": counts, "shares": shares}


def _coerce_int(value: Any, default: int) -> int:
    """把输入稳妥转成 int，失败返回默认值，不吞掉其它类型错误。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# 5. 案例校验、环境引用解析与内容指纹
# ---------------------------------------------------------------------------


def parse_timestamp(value: Any) -> str:
    """解析 ISO 时间戳并规范成 UTC 字符串；无法解析返回空串。"""
    text = normalize_whitespace(str(value or ""))
    if not text:
        return ""
    if ISO_TS_RE.match(text):
        return text
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")
    except ValueError:
        return ""


def _snapshot_text(snapshot: Any) -> str:
    """输入快照转规范文本：容器走规范 JSON，标量走空白折叠。"""
    if isinstance(snapshot, (dict, list, tuple)):
        return canonical_json(snapshot)
    return normalize_whitespace(str(snapshot))


def content_fingerprint(case: FailureCase) -> str:
    """案例内容指纹：四要素规范化 + 来源 / 类别 / 严重度的规范 JSON 摘要。

    不含 case_id、时间、运行引用、证据引用等元数据，因此"同一失败内容、
    不同案例编号"会落到同一指纹，从而被判重；改一个字符即得到不同指纹，
    由近似聚类再处理。
    """
    core = {
        "input": fold_text(case.input),
        "input_snapshot": canonical_json(case.input_snapshot),
        "expected": fold_text(case.expected),
        "actual": fold_text(case.actual),
        "env_ref": case.env_ref,
        "source_step": int(case.source_step),
        "failure_category": case.failure_category,
        "severity": case.severity,
    }
    return sha256_obj(core)


def build_env_index(env_rows: Sequence[Any]) -> dict[str, EnvironmentRecord]:
    """把输入的环境登记列表构建成 env_id -> 环境记录 的索引。

    登记为空、env_id 非法或重复都抛 EnvironmentReferenceError；这是"环境
    引用必须解析到输入的环境登记"的基准数据集。
    """
    index: dict[str, EnvironmentRecord] = {}
    for position, raw in enumerate(env_rows):
        if not isinstance(raw, Mapping):
            raise EnvironmentReferenceError(
                f"环境登记第 {position + 1} 条不是对象")
        record = EnvironmentRecord.from_dict(raw)
        if not ENV_ID_RE.match(record.env_id):
            raise EnvironmentReferenceError(
                f"环境登记第 {position + 1} 条 env_id 不合规：{record.env_id!r}")
        if record.env_id in index:
            raise EnvironmentReferenceError(
                f"环境登记 env_id 重复：{record.env_id!r}")
        index[record.env_id] = record
    if not index:
        raise EnvironmentReferenceError("输入未登记任何环境，无法解析环境引用")
    return index


def validate_case(raw: Mapping[str, Any],
                  env_index: Mapping[str, EnvironmentRecord],
                  config: Mapping[str, Any]
                  ) -> tuple[FailureCase | None, CaseValidation]:
    """对单条候选做四要素必填校验 + 环境引用解析 + 枚举校验。

    返回 (合格案例或 None, 校验结果)。任何硬性问题都只体现在校验结果里，
    不抛异常，从而让一批候选可以逐条判定、不合格者单独记录。
    """
    problems: list[str] = []
    case_id = normalize_whitespace(str(raw.get("case_id", "")))
    if not case_id or not CASE_ID_RE.match(case_id):
        problems.append("invalid_case_id")

    for name in FOUR_ELEMENTS:
        if name not in raw:
            problems.append("missing_" + name)
            continue
        value = raw[name]
        if value is None:
            problems.append("missing_" + name)
        elif isinstance(value, str) and not value.strip():
            problems.append("missing_" + name)
        elif isinstance(value, (dict, list, tuple)) and len(value) == 0:
            problems.append("missing_" + name)

    env_ref = normalize_whitespace(str(raw.get("env_ref", "")))
    env_resolved = bool(env_ref) and env_ref in env_index
    if "missing_env_ref" not in problems and not env_resolved:
        problems.append("dangling_env_ref")

    source_step = _coerce_int(raw.get("source_step"), -1)
    if source_step not in config["allowed_source_steps"]:
        problems.append("invalid_source_step")
    category = normalize_whitespace(str(raw.get("failure_category", "")))
    if category not in config["failure_categories"]:
        problems.append("invalid_failure_category")
    severity = normalize_whitespace(str(raw.get("severity", ""))).lower()
    if severity not in config["severities"]:
        problems.append("invalid_severity")

    snapshot = raw.get("input_snapshot", raw.get("input", ""))
    input_text = _snapshot_text(snapshot)
    expected = normalize_whitespace(str(raw.get("expected", "")))
    actual = normalize_whitespace(str(raw.get("actual", "")))
    run_ref = normalize_whitespace(str(raw.get("run_ref", "")))
    evidence_ref = normalize_whitespace(str(raw.get("evidence_ref", "")))
    timestamp = parse_timestamp(raw.get("timestamp", "")) or TIMESTAMP_UNKNOWN

    if problems:
        return None, CaseValidation(
            case_id=case_id or "INDEX-UNKNOWN",
            valid=False,
            issues=problems,
            env_resolved=env_resolved,
            fingerprint="",
        )
    case = FailureCase(
        case_id=case_id,
        input=input_text,
        input_snapshot=snapshot,
        expected=expected,
        actual=actual,
        env_ref=env_ref,
        source_step=source_step,
        run_ref=run_ref,
        failure_category=category,
        severity=severity,
        timestamp=timestamp,
        evidence_ref=evidence_ref,
        content_fingerprint="",
    )
    case.content_fingerprint = content_fingerprint(case)
    return case, CaseValidation(
        case_id=case_id,
        valid=True,
        issues=[],
        env_resolved=True,
        fingerprint=case.content_fingerprint,
    )


def screen_candidates(raw_cases: Sequence[Any],
                      env_index: Mapping[str, EnvironmentRecord],
                      config: Mapping[str, Any]
                      ) -> tuple[list[FailureCase], list[CaseValidation]]:
    """逐条校验一整批候选，拆成"合格可入库"与"全部校验结果"。

    同一批次内 case_id 重复的合格候选会被判为不合规格（保留先出现者），
    内容指纹重复则留给 append_cases 处理（历史保留、不删除）。
    """
    valid_cases: list[FailureCase] = []
    validations: list[CaseValidation] = []
    seen_ids: set[str] = set()
    for position, raw in enumerate(raw_cases):
        if not isinstance(raw, Mapping):
            validations.append(CaseValidation(
                case_id=f"INDEX-{position}", valid=False,
                issues=["not_a_mapping"], env_resolved=False, fingerprint=""))
            continue
        case, validation = validate_case(raw, env_index, config)
        if validation.valid and case is not None:
            if case.case_id in seen_ids:
                validation.valid = False
                validation.issues.append("duplicate_case_id_in_batch")
                case = None
            else:
                seen_ids.add(case.case_id)
        validations.append(validation)
        if case is not None:
            valid_cases.append(case)
    return valid_cases, validations


def _case_text(case: FailureCase, field_name: str) -> str:
    """取案例某字段的比较文本，容器走规范 JSON。"""
    value = getattr(case, field_name, "")
    if isinstance(value, (dict, list, tuple)):
        return canonical_json(value)
    return str(value)


# ---------------------------------------------------------------------------
# 6. 哈希链：记录哈希、断链检测、逐行复核、既有库读取
# ---------------------------------------------------------------------------


def compute_record_hash(row: Mapping[str, Any]) -> str:
    """由 seq + prev_hash + 核心字段规范 JSON 重算本条 record_hash。"""
    core = {k: row.get(k) for k in CHAIN_CORE_FIELDS}
    payload = {
        "seq": row.get("seq"),
        "prev_hash": row.get("prev_hash"),
        "core": core,
    }
    return sha256_obj(payload)


def verify_hash_chain(rows: Sequence[Mapping[str, Any]]) -> None:
    """逐行强制复核哈希链：序号连续、前驱衔接、记录哈希一致。

    任一行不满足即抛 ChainIntegrityError，绝不返回"看起来没问题"的假通过。
    """
    for index, row in enumerate(rows):
        expected_prev = (GENESIS_HASH if index == 0
                         else str(rows[index - 1].get("record_hash", "")))
        if str(row.get("prev_hash", "")) != expected_prev:
            raise ChainIntegrityError(
                f"第 {index} 行 prev_hash 与前一条 record_hash 不衔接")
        if _coerce_int(row.get("seq"), -1) != index + 1:
            raise ChainIntegrityError(f"第 {index} 行 seq 不连续")
        if compute_record_hash(row) != str(row.get("record_hash", "")):
            raise ChainIntegrityError(f"第 {index} 行 record_hash 复核不一致")


def recompute_chain(rows: Sequence[Mapping[str, Any]]) -> ChainVerification:
    """可复核版链检查：逐行给出存储值、期望前驱、重算哈希与有效性。

    不抛异常、不修改任何行，专门供断链定位与链校验记录产物使用。
    """
    details: list[dict[str, Any]] = []
    broken: list[int] = []
    for index, row in enumerate(rows):
        expected_prev = (GENESIS_HASH if index == 0
                         else str(rows[index - 1].get("record_hash", "")))
        recomputed = compute_record_hash(row)
        stored_prev = str(row.get("prev_hash", ""))
        stored_hash = str(row.get("record_hash", ""))
        valid = (stored_prev == expected_prev
                 and _coerce_int(row.get("seq"), -1) == index + 1
                 and recomputed == stored_hash)
        if not valid:
            broken.append(index)
        details.append({
            "index": index,
            "seq": row.get("seq"),
            "stored_prev_hash": stored_prev,
            "expected_prev_hash": expected_prev,
            "stored_record_hash": stored_hash,
            "recomputed_record_hash": recomputed,
            "valid": valid,
        })
    head = GENESIS_HASH if not rows else str(rows[0].get("prev_hash", ""))
    tail = "" if not rows else str(rows[-1].get("record_hash", ""))
    return ChainVerification(
        row_count=len(rows),
        all_valid=not broken,
        broken_indices=broken,
        head_hash=head,
        tail_hash=tail,
        rows=details,
    )


def read_existing_library(path: Path) -> tuple[list[dict[str, Any]], bytes,
                                               list[bytes]]:
    """读取既有 JSONL 库并强制校验哈希链，返回 (行字典, 原始字节, 逐行字节)。

    文件不存在时视为空库；任何坏行 / 断链都抛 ChainIntegrityError，
    从而在追加之前就阻止把新行写入一个已损坏的历史文件。
    """
    if not path.is_file():
        return [], b"", []
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ChainIntegrityError(f"主产物不是合法 UTF-8：{exc}") from exc
    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ChainIntegrityError(
                f"主产物第 {lineno} 行不是合法 JSON：{exc.msg}") from exc
        if not isinstance(value, dict):
            raise ChainIntegrityError(f"主产物第 {lineno} 行不是对象")
        rows.append(value)
    verify_hash_chain(rows)
    history_lines = raw.splitlines(keepends=True)
    return rows, raw, history_lines


# ---------------------------------------------------------------------------
# 7. append-only 追加写、指纹判重、聚类与分类统计
# ---------------------------------------------------------------------------


def append_cases(path: Path, screened: Sequence[FailureCase],
                 config: Mapping[str, Any]) -> AppendReport:
    """把合格案例 append-only 追加到 JSONL 主产物，并做全套不变性复核。

    流程：读既有库（含链校验）-> 按内容指纹判重 -> 逐行构造带链字段的记录
    -> 用 open(path, "a") 逐行写入并逐行 flush -> 重读文件，逐字节比对历史
    行、核对行数增量、重新校验整条哈希链 -> 返回可复核报告。

    整体重写覆盖被明确禁止：本函数从不调用 write_text / write_bytes /
    write_jsonl 之类的全量写，只做追加。
    """
    rows, before_raw, history_lines = read_existing_library(path)
    existing_fingerprints = {str(r.get("content_fingerprint", ""))
                             for r in rows}
    seen_fingerprints = set(existing_fingerprints)
    tail_hash = (str(rows[-1].get("record_hash", ""))
                 if rows else GENESIS_HASH)
    next_seq = len(rows) + 1

    new_lines: list[str] = []
    appended = 0
    duplicates = 0
    for case in screened:
        fingerprint = case.content_fingerprint
        if fingerprint in seen_fingerprints:
            duplicates += 1
            continue
        seen_fingerprints.add(fingerprint)
        record = dict(case.to_dict())
        record["seq"] = next_seq
        record["prev_hash"] = tail_hash
        record["record_hash"] = compute_record_hash(record)
        new_lines.append(canonical_json(record))
        tail_hash = record["record_hash"]
        next_seq += 1
        appended += 1

    if new_lines:
        if before_raw and not before_raw.endswith(b"\n"):
            raise AppendIntegrityError(
                "历史文件末行缺换行符，追加会改变历史行字节，拒绝写入")
        io.ensure_dir(path.parent)
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            for line in new_lines:
                handle.write(line + "\n")
                handle.flush()

    after_raw = path.read_bytes() if path.is_file() else b""
    after_lines = after_raw.splitlines(keepends=True)
    history_unchanged = (len(after_lines) >= len(history_lines)
                         and after_lines[:len(history_lines)] == history_lines)
    if not history_unchanged:
        raise AppendIntegrityError("追加后历史行字节发生变化，违反只增不减")

    final_rows, _, _ = read_existing_library(path)
    if len(final_rows) < len(rows):
        raise LibraryInvariantError("追加后案例数下降，违反只增不减")
    if len(final_rows) != len(rows) + appended:
        raise AppendIntegrityError(
            "最终行数增量与实际追加条数不一致")

    head_before = (str(rows[0].get("prev_hash", ""))
                   if rows else GENESIS_HASH)
    head_after = (str(final_rows[0].get("prev_hash", ""))
                  if final_rows else GENESIS_HASH)
    return AppendReport(
        before_rows=len(rows),
        after_rows=len(final_rows),
        appended_count=appended,
        duplicate_count=duplicates,
        before_bytes=len(before_raw),
        after_bytes=len(after_raw),
        history_bytes_unchanged=history_unchanged,
        count_monotonic=len(final_rows) >= len(rows),
        head_hash_before=head_before,
        head_hash_after=head_after,
        chain_valid=True,
        written_line_hashes=[sha256_text(line) for line in new_lines],
    )


def cluster_cases(cases: Sequence[FailureCase], *, threshold: float,
                  text_field: str = DEFAULT_CLUSTER_TEXT_FIELD
                  ) -> list[ClusterInfo]:
    """同指纹 / 近似指纹聚类：并查集连通分量 + 规范化编辑距离。

    同内容指纹直接并簇；否则对 text_field 计算规范化编辑相似度，
    达到阈值即并簇。簇内最大相似度由成员两两复算得出。
    """
    size = len(cases)
    parent = list(range(size))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[max(root_left, root_right)] = min(root_left, root_right)

    for i in range(size):
        for j in range(i + 1, size):
            if cases[i].content_fingerprint == cases[j].content_fingerprint:
                union(i, j)
            else:
                similarity = normalized_edit_similarity(
                    _case_text(cases[i], text_field),
                    _case_text(cases[j], text_field))
                if similarity >= threshold:
                    union(i, j)

    groups: dict[int, list[int]] = {}
    for index in range(size):
        groups.setdefault(find(index), []).append(index)

    clusters: list[ClusterInfo] = []
    for cluster_id, root in enumerate(sorted(groups), 1):
        members = groups[root]
        representative = min(members)
        max_similarity = 0.0
        for a in members:
            for b in members:
                if a >= b:
                    continue
                if cases[a].content_fingerprint == cases[b].content_fingerprint:
                    similarity = 1.0
                else:
                    similarity = normalized_edit_similarity(
                        _case_text(cases[a], text_field),
                        _case_text(cases[b], text_field))
                max_similarity = max(max_similarity, similarity)
        clusters.append(ClusterInfo(
            cluster_id=cluster_id,
            representative_case_id=cases[representative].case_id,
            representative_fingerprint=cases[representative].content_fingerprint,
            member_case_ids=[cases[i].case_id for i in members],
            size=len(members),
            max_similarity=round(max_similarity, 6),
        ))
    return clusters


def classify_stats(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """分类统计与分布：四个维度计数 / 占比 + 文本长度与严重度权重分位数。"""
    lengths = [len(str(r.get("actual", ""))) for r in rows]
    weights = [SEVERITY_WEIGHTS.get(str(r.get("severity", "")), 0)
               for r in rows]
    length_quantiles = {
        f"q{int(q * 100)}": round(percentile(lengths, q), 6)
        for q in QUANTILE_POINTS
    }
    weight_quantiles = {
        f"q{int(q * 100)}": round(percentile(weights, q), 6)
        for q in QUANTILE_POINTS
    }
    mean_weight = round(sum(weights) / len(weights), 6) if weights else 0.0
    return {
        "count": len(rows),
        "by_severity": distribution(rows, "severity", allowed=SEVERITIES),
        "by_failure_category": distribution(rows, "failure_category",
                                            allowed=FAILURE_CATEGORIES),
        "by_source_step": distribution(rows, "source_step",
                                       allowed=ALLOWED_SOURCE_STEPS),
        "by_env_ref": distribution(rows, "env_ref"),
        "actual_length_quantiles": length_quantiles,
        "severity_weight_quantiles": weight_quantiles,
        "severity_weight_mean": mean_weight,
    }


# ---------------------------------------------------------------------------
# 8. 配置与输入装载
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数：默认值可被 ctx.config_value() 覆盖，枚举集合固定。"""
    return {
        "near_duplicate_threshold": float(ctx.config_value(
            "near_duplicate_threshold", DEFAULT_NEAR_DUPLICATE_THRESHOLD)),
        "cluster_text_field": str(ctx.config_value(
            "cluster_text_field", DEFAULT_CLUSTER_TEXT_FIELD)),
        "allowed_source_steps": ALLOWED_SOURCE_STEPS,
        "severities": SEVERITIES,
        "failure_categories": FAILURE_CATEGORIES,
        "genesis_hash": GENESIS_HASH,
        "quantile_points": QUANTILE_POINTS,
    }


def load_input(ctx: Any) -> Any:
    """装载 062_input.json；缺文件由框架抛 EvidenceError 阻塞，不兜底。"""
    return ctx.require_input(INPUT_NAME, kind="json", min_rows=0)


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_csv_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把入库行摊平成固定表头的 CSV 行。"""
    return [{name: row.get(name, "") for name in CSV_FIELDS} for row in rows]


def render_library_summary(rows: Sequence[Mapping[str, Any]],
                           chain: ChainVerification,
                           clusters: Sequence[ClusterInfo],
                           stats: Mapping[str, Any],
                           env_index: Mapping[str, EnvironmentRecord],
                           validations: Sequence[CaseValidation],
                           first: AppendReport, second: AppendReport,
                           idempotent: bool, main_path: Path,
                           input_markers: Mapping[str, Any],
                           upstream_status: Mapping[int, bool]
                           ) -> dict[str, Any]:
    """结构化 JSON 汇总：规格、主产物哈希、链、统计、聚类、追加与血缘。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "artifact": ARTIFACT_JSONL,
        "generated_at": io.utc_now_iso(),
        "main_artifact": {
            "path": ARTIFACT_JSONL,
            "sha256": io.sha256_file(main_path) if main_path.is_file() else "",
            "size_bytes": main_path.stat().st_size if main_path.is_file() else 0,
            "rows": len(rows),
        },
        "input_markers": dict(input_markers),
        "environments": [e.to_dict() for e in env_index.values()],
        "environment_digests": {k: e.digest() for k, e in env_index.items()},
        "chain": chain.to_dict(),
        "statistics": dict(stats),
        "clusters": [c.to_dict() for c in clusters],
        "candidate_validation": [v.to_dict() for v in validations],
        "append": {
            "first_pass": first.to_dict(),
            "second_pass": second.to_dict(),
            "idempotent": bool(idempotent),
        },
        "traceability": render_traceability(rows, env_index),
        "upstream_availability": {
            str(k): bool(v) for k, v in sorted(upstream_status.items())
        },
        "four_elements": list(FOUR_ELEMENTS),
        "severity_levels": list(SEVERITIES),
        "failure_categories": list(FAILURE_CATEGORIES),
        "allowed_source_steps": list(ALLOWED_SOURCE_STEPS),
    }


def render_chain_verification(chain: ChainVerification) -> dict[str, Any]:
    """链校验记录：逐行重算结果、断链索引、头尾哈希。"""
    payload = chain.to_dict()
    payload["algorithm"] = ("record_hash = SHA256(canonical_json({seq, "
                            "prev_hash, core}))；prev_hash 衔接前一条")
    payload["genesis_hash"] = GENESIS_HASH
    return payload


def render_clusters(clusters: Sequence[ClusterInfo],
                    threshold: float) -> dict[str, Any]:
    """聚类产物：阈值、簇数、各簇成员与代表指纹。"""
    return {
        "near_duplicate_threshold": threshold,
        "cluster_count": len(clusters),
        "clusters": [c.to_dict() for c in clusters],
    }


def render_rejected(validations: Sequence[CaseValidation]) -> dict[str, Any]:
    """不合格候选明细：每条都带具体判定原因，主库不含这些案例。"""
    rejected = [v.to_dict() for v in validations if not v.valid]
    issue_counts: dict[str, int] = {}
    for item in rejected:
        for reason in item["issues"]:
            issue_counts[reason] = issue_counts.get(reason, 0) + 1
    return {
        "candidate_count": len(validations),
        "accepted_count": sum(1 for v in validations if v.valid),
        "rejected_count": len(rejected),
        "issue_counts": issue_counts,
        "validations": [v.to_dict() for v in validations],
        "rejected": rejected,
    }


def render_append_log(first: AppendReport, second: AppendReport,
                      idempotent: bool) -> dict[str, Any]:
    """两次追加日志：逐次记录前后行数 / 字节 / 追加数 / 判重数。"""
    return {
        "first_pass": first.to_dict(),
        "second_pass": second.to_dict(),
        "idempotent": bool(idempotent),
        "proof": {
            "second_appended_count": second.appended_count,
            "first_after_bytes": first.after_bytes,
            "second_before_bytes": second.before_bytes,
            "second_after_bytes": second.after_bytes,
            "bytes_equal": (first.after_bytes == second.before_bytes
                            == second.after_bytes),
            "row_count_equal": (first.after_rows == second.before_rows
                                == second.after_rows),
            "history_bytes_unchanged": (first.history_bytes_unchanged
                                        and second.history_bytes_unchanged),
        },
    }


def render_idempotency(first: AppendReport, second: AppendReport,
                       idempotent: bool, main_path: Path) -> dict[str, Any]:
    """幂等证明：第二次零追加、主产物字节不变、行数不增。"""
    return {
        "first_pass": first.to_dict(),
        "second_pass": second.to_dict(),
        "idempotent": bool(idempotent),
        "checks": {
            "second_appended_count_is_zero": second.appended_count == 0,
            "main_artifact_bytes_unchanged": (first.after_bytes
                                              == second.after_bytes),
            "row_count_unchanged": first.after_rows == second.after_rows,
            "main_artifact_sha256": (io.sha256_file(main_path)
                                     if main_path.is_file() else ""),
        },
        "statement": ("同一批候选连续追加两次，第二次不得产生任何新行，"
                      "主产物字节必须与第一次结束后完全一致"),
    }


def render_traceability(rows: Sequence[Mapping[str, Any]],
                        env_index: Mapping[str, EnvironmentRecord]
                        ) -> dict[str, Any]:
    """可追溯映射：每条案例的来源步骤 / 运行引用 / 证据 / 环境摘要哈希。"""
    entries: list[dict[str, Any]] = []
    for row in rows:
        env_ref = str(row.get("env_ref", ""))
        environment = env_index.get(env_ref)
        entries.append({
            "seq": row.get("seq"),
            "case_id": row.get("case_id"),
            "source_step": row.get("source_step"),
            "run_ref": row.get("run_ref"),
            "evidence_ref": row.get("evidence_ref"),
            "env_ref": env_ref,
            "env_resolved": environment is not None,
            "env_digest": environment.digest() if environment else "",
            "content_fingerprint": row.get("content_fingerprint"),
            "record_hash": row.get("record_hash"),
        })
    return {
        "count": len(entries),
        "all_env_resolved": all(e["env_resolved"] for e in entries),
        "entries": entries,
    }


def render_verification(chain: ChainVerification,
                        first: AppendReport, second: AppendReport,
                        self_test_rows: Sequence[Mapping[str, Any]]
                        ) -> dict[str, Any]:
    """核验记录：链、追加证明、内嵌自测计数、schema 口径。"""
    return {
        "chain": chain.to_dict(),
        "append_proof": render_append_log(first, second, True)["proof"],
        "self_test": {
            "total": len(self_test_rows),
            "passed": sum(1 for c in self_test_rows if c.get("passed")),
        },
        "four_elements": list(FOUR_ELEMENTS),
        "severity_levels": list(SEVERITIES),
        "failure_categories": list(FAILURE_CATEGORIES),
        "allowed_source_steps": list(ALLOWED_SOURCE_STEPS),
        "genesis_hash": GENESIS_HASH,
    }


def render_markdown(rows: Sequence[Mapping[str, Any]],
                    chain: ChainVerification,
                    clusters: Sequence[ClusterInfo],
                    stats: Mapping[str, Any],
                    env_index: Mapping[str, EnvironmentRecord],
                    validations: Sequence[CaseValidation],
                    first: AppendReport, second: AppendReport,
                    idempotent: bool) -> str:
    """Markdown 报告：案例表、环境登记、分布、哈希链、聚类、幂等证明。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# {spec.number} {spec.slug} · 失败案例库",
        "",
        "> 本报告由步骤程序按本次真实产物渲染；不含任何研究结论性文字。",
        "",
        "## 1. 规格",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["产物", spec.artifact],
             ["验收标准", spec.acceptance], ["主产物", ARTIFACT_JSONL]],
        ),
        "## 2. 四要素校验口径",
        "",
        "四要素为 " + " / ".join(FOUR_ELEMENTS) + "；缺一即判不合格。"
        "环境引用必须解析到输入的环境登记，悬空引用同样判不合格。"
        "不合格候选不进入主库，仅在 `062_rejected_cases.json` 中登记原因。",
        "",
        "## 3. 环境登记",
        "",
    ]
    env_rows = [[e.env_id, e.os, e.runtime, e.python_version, str(e.seed),
                 e.digest()[:12]] for e in env_index.values()]
    lines.append(io.markdown_table(
        ["env_id", "os", "runtime", "python", "seed", "digest(12)"], env_rows))
    lines.extend(["", "## 4. 入库案例", ""])
    case_rows = [
        [str(r.get("seq", "")), str(r.get("case_id", "")),
         str(r.get("env_ref", "")), str(r.get("source_step", "")),
         str(r.get("failure_category", "")), str(r.get("severity", "")),
         str(r.get("record_hash", ""))[:12]]
        for r in rows
    ]
    lines.append(io.markdown_table(
        ["seq", "case_id", "env_ref", "src", "category", "severity",
         "hash(12)"], case_rows))
    lines.extend(["", "## 5. 分类分布", ""])
    sev = stats["by_severity"]["counts"]
    cat = stats["by_failure_category"]["counts"]
    src = stats["by_source_step"]["counts"]
    lines.append(io.markdown_table(
        ["severity", "count"], [[k, str(v)] for k, v in sorted(sev.items())]))
    lines.append(io.markdown_table(
        ["category", "count"], [[k, str(v)] for k, v in sorted(cat.items())]))
    lines.append(io.markdown_table(
        ["source_step", "count"], [[k, str(v)] for k, v in sorted(src.items())]))
    lines.extend(["", "## 6. 哈希链", ""])
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["行数", str(chain.row_count)], ["全部有效", str(chain.all_valid)],
         ["断链索引", str(chain.broken_indices)],
         ["头哈希前驱", chain.head_hash[:16]],
         ["尾哈希", chain.tail_hash[:16]],
         ["record_hash 口径", "SHA256(规范 JSON: seq + prev_hash + core)"]],
        ))
    lines.extend(["", "## 7. 近似聚类", ""])
    cluster_rows = [
        [str(c.cluster_id), str(c.size), c.representative_case_id,
         ", ".join(c.member_case_ids), f"{c.max_similarity:.6f}"]
        for c in clusters
    ]
    lines.append(io.markdown_table(
        ["cluster", "size", "representative", "members", "max_sim"],
        cluster_rows))
    lines.extend(["", "## 8. 只增不减与幂等证明", ""])
    lines.append(io.markdown_table(
        ["指标", "第一次", "第二次"],
        [["追加前行数", str(first.before_rows), str(second.before_rows)],
         ["追加后行数", str(first.after_rows), str(second.after_rows)],
         ["本次追加", str(first.appended_count), str(second.appended_count)],
         ["指纹判重跳过", str(first.duplicate_count),
          str(second.duplicate_count)],
         ["追加前字节", str(first.before_bytes), str(second.before_bytes)],
         ["追加后字节", str(first.after_bytes), str(second.after_bytes)],
         ["历史行字节不变", str(first.history_bytes_unchanged),
          str(second.history_bytes_unchanged)],
         ["计数单调不减", str(first.count_monotonic),
          str(second.count_monotonic)]],
        ))
    lines.extend([
        "",
        f"第二次追加 appended_count = {second.appended_count}，"
        f"主产物字节不变 = {first.after_bytes == second.after_bytes}，"
        f"整体幂等 = {idempotent}。",
        "",
        "## 9. 不合格候选",
        "",
    ])
    rejected_rows = [
        [v.case_id, ", ".join(v.issues)]
        for v in validations if not v.valid
    ]
    if rejected_rows:
        lines.append(io.markdown_table(["case_id", "issues"], rejected_rows))
    else:
        lines.append("本批次无不合格候选。")
    lines.extend([
        "",
        "## 10. 口径说明",
        "",
        "- 主产物仅以 open(path, 'a') 逐行追加并逐行 flush，禁止整体重写覆盖。",
        "- 历史行字节逐行比对、计数单调不减、哈希链逐行复核均可由"
        " `062_append_log.json` / `062_chain_verification.json` 复算。",
        "- 自检模式输入来自 selftest_inputs/ 中标注 SYNTHETIC 的材料，"
        "其产物不是科研结论。",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（不依赖项目外部数据文件与网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；浮点比较支持绝对容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """确定性自测：覆盖全部内核、校验、链、追加、聚类、统计、渲染、往返。"""
    cases: list[dict[str, Any]] = []

    def add(name: str, actual: Any, expected: Any, *,
            tolerance: float = 0.0) -> None:
        cases.append(_case(name, actual, expected, tolerance=tolerance))

    def good_raw(**overrides: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "case_id": "FC-T1",
            "input_snapshot": {"query": "alpha", "params": {"k": 3}},
            "expected": "returns a numeric vector",
            "actual": "returns an empty vector",
            "env_ref": "ENV-A",
            "source_step": 57,
            "run_ref": "RUN-T",
            "failure_category": "data_missing",
            "severity": "high",
            "timestamp": "2026-11-10T09:00:00+00:00",
            "evidence_ref": "057_run_log.jsonl#L12",
        }
        base.update(overrides)
        return base

    config = {
        "allowed_source_steps": ALLOWED_SOURCE_STEPS,
        "severities": SEVERITIES,
        "failure_categories": FAILURE_CATEGORIES,
        "genesis_hash": GENESIS_HASH,
        "near_duplicate_threshold": DEFAULT_NEAR_DUPLICATE_THRESHOLD,
        "cluster_text_field": DEFAULT_CLUSTER_TEXT_FIELD,
        "quantile_points": QUANTILE_POINTS,
    }
    env_index = {
        "ENV-A": EnvironmentRecord(env_id="ENV-A", os="probe-os",
                                   runtime="CPython", seed=20261115),
        "ENV-B": EnvironmentRecord(env_id="ENV-B", os="probe-os-2",
                                   runtime="CPython", seed=20261116),
    }

    # --- 规格与常量 ---
    add("spec_num_matches", spec_of(STEP_NUM).slug, SLUG)
    add("spec_artifact_matches", spec_of(STEP_NUM).artifact_rel,
        ARTIFACT_JSONL)
    add("spec_acceptance_mentions_invariant",
        "只增不减" in spec_of(STEP_NUM).acceptance, True)
    add("four_elements_tuple", FOUR_ELEMENTS,
        ("input_snapshot", "expected", "actual", "env_ref"))
    add("genesis_hash_length", len(GENESIS_HASH), 64)
    add("genesis_hash_zero", set(GENESIS_HASH), {"0"})
    add("genesis_hash_matches_regex", bool(HASH_HEX_RE.match(GENESIS_HASH)),
        True)

    # --- SHA-256 已知参考值 ---
    add("sha256_empty",
        sha256_text(""),
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    add("sha256_abc",
        sha256_text("abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    add("sha256_obj_sorted",
        sha256_obj({"b": 1, "a": 2}), sha256_obj({"a": 2, "b": 1}))

    # --- 文本规范化 ---
    add("normalize_whitespace", normalize_whitespace("  a \t b\n c  "),
        "a b c")
    add("fold_text", fold_text("A, B! C."), "a b c")
    add("fold_text_idempotent", fold_text(fold_text(" A, B! ")),
        fold_text(" A, B! "))
    add("tokenize", tokenize("Alpha, beta GAMMA"),
        ["alpha", "beta", "gamma"])
    add("canonical_json_sorted",
        canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}')
    add("canonical_json_compact",
        canonical_json({"x": [1, 2]}), '{"x":[1,2]}')

    # --- 编辑距离与相似度已知参考值 ---
    add("levenshtein_kitten", levenshtein("kitten", "sitting"), 3)
    add("levenshtein_empty", levenshtein("", "abc"), 3)
    add("levenshtein_identical", levenshtein("abc", "abc"), 0)
    add("normalized_edit_similarity",
        normalized_edit_similarity("kitten", "sitting"), 1.0 - 3 / 7,
        tolerance=1e-12)
    add("normalized_edit_similarity_empty",
        normalized_edit_similarity("", ""), 1.0)
    add("jaro_identical", jaro_similarity("abc", "abc"), 1.0)
    add("jaro_winkler_value", jaro_winkler("MARTHA", "MARHTA"),
        0.9611111111111111, tolerance=1e-9)
    add("jaro_winkler_ge_jaro",
        jaro_winkler("MARTHA", "MARHTA") >=
        jaro_similarity("MARTHA", "MARHTA"), True)
    add("token_jaccard_identical", token_jaccard("a b c", "a b c"), 1.0)
    add("token_jaccard_disjoint", token_jaccard("a b", "c d"), 0.0)

    # --- 分位数与分布已知参考值 ---
    add("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5)
    add("percentile_quartile", percentile([1, 2, 3, 4, 5], 0.25), 2.0)
    add("percentile_min", percentile([1, 2, 3, 4], 0.0), 1.0)
    add("percentile_max", percentile([1, 2, 3, 4], 1.0), 4.0)
    add("percentile_single", percentile([7], 0.9), 7.0)
    add("percentile_empty", percentile([], 0.5), 0.0)
    add("distribution_counts",
        distribution([{"s": "high"}, {"s": "high"}, {"s": "low"}],
                     "s")["counts"], {"high": 2, "low": 1})
    add("distribution_shares",
        distribution([{"s": "high"}, {"s": "low"}], "s")["shares"],
        {"high": 0.5, "low": 0.5})
    add("distribution_allowed_zeros",
        distribution([], "severity", allowed=SEVERITIES)["counts"]["critical"],
        0)

    # --- 内容指纹 ---
    valid_a, checks_a = screen_candidates([good_raw()], env_index, config)
    add("screen_one_valid", len(valid_a), 1)
    add("screen_validation_valid", checks_a[0].valid, True)
    add("fingerprint_length", len(valid_a[0].content_fingerprint), 64)
    valid_b, checks_b = screen_candidates(
        [good_raw(case_id="FC-T2")], env_index, config)
    add("same_content_same_fingerprint",
        valid_a[0].content_fingerprint, valid_b[0].content_fingerprint)
    valid_c, checks_c = screen_candidates(
        [good_raw(case_id="FC-T3", actual="returns a null vector")],
        env_index, config)
    add("changed_content_diff_fingerprint",
        valid_a[0].content_fingerprint != valid_c[0].content_fingerprint, True)
    add("fingerprint_recompute_stable",
        content_fingerprint(FailureCase.from_dict(valid_a[0].to_dict())),
        valid_a[0].content_fingerprint)

    # --- 环境登记与四要素校验 ---
    add("build_env_index_count", len(build_env_index(
        [e.to_dict() for e in env_index.values()])), 2)
    dup_raised = False
    try:
        build_env_index([{"env_id": "ENV-A"}, {"env_id": "ENV-A"}])
    except EnvironmentReferenceError:
        dup_raised = True
    add("build_env_index_duplicate_raises", dup_raised, True)
    empty_raised = False
    try:
        build_env_index([])
    except EnvironmentReferenceError:
        empty_raised = True
    add("build_env_index_empty_raises", empty_raised, True)
    bad_case, bad_check = validate_case(
        good_raw(expected=""), env_index, config)
    add("missing_expected_invalid", bad_check.valid, False)
    add("missing_expected_reason", "missing_expected" in bad_check.issues,
        True)
    add("missing_expected_no_case", bad_case is None, True)
    _, dangling = validate_case(
        good_raw(env_ref="ENV-MISSING"), env_index, config)
    add("dangling_env_invalid", dangling.valid, False)
    add("dangling_env_reason", "dangling_env_ref" in dangling.issues, True)
    add("dangling_env_not_resolved", dangling.env_resolved, False)
    _, bad_sev = validate_case(good_raw(severity="urgent"), env_index, config)
    add("bad_severity_reason", "invalid_severity" in bad_sev.issues, True)
    _, bad_src = validate_case(good_raw(source_step=999), env_index, config)
    add("bad_source_reason", "invalid_source_step" in bad_src.issues, True)
    _, bad_cat = validate_case(
        good_raw(failure_category="unknown_kind"), env_index, config)
    add("bad_category_reason",
        "invalid_failure_category" in bad_cat.issues, True)
    _, good_check = validate_case(good_raw(), env_index, config)
    add("good_env_resolved", good_check.env_resolved, True)
    add("parse_timestamp_iso",
        parse_timestamp("2026-11-10T09:00:00+00:00"),
        "2026-11-10T09:00:00+00:00")
    add("parse_timestamp_bad", parse_timestamp("not-a-time"), "")

    # --- 数据模型 JSON 往返一致 ---
    env_rt = EnvironmentRecord.from_dict(
        EnvironmentRecord(env_id="ENV-X", seed=5).to_dict())
    add("roundtrip_environment", env_rt.to_dict(),
        EnvironmentRecord(env_id="ENV-X", seed=5).to_dict())
    add("roundtrip_case", FailureCase.from_dict(valid_a[0].to_dict()).to_dict(),
        valid_a[0].to_dict())
    chain_sample = dict(valid_a[0].to_dict())
    chain_sample["seq"] = 1
    chain_sample["prev_hash"] = GENESIS_HASH
    chain_sample["record_hash"] = compute_record_hash(chain_sample)
    add("roundtrip_chain_record",
        ChainRecord.from_dict(chain_sample).to_dict(), chain_sample)
    add("roundtrip_validation",
        CaseValidation.from_dict(checks_a[0].to_dict()).to_dict(),
        checks_a[0].to_dict())
    append_sample = AppendReport(before_rows=0, after_rows=1,
                                 appended_count=1, written_line_hashes=["ab"])
    add("roundtrip_append_report",
        AppendReport.from_dict(append_sample.to_dict()).to_dict(),
        append_sample.to_dict())
    cluster_sample = ClusterInfo(cluster_id=1,
                                 representative_case_id="FC-T1",
                                 representative_fingerprint="fp",
                                 member_case_ids=["FC-T1", "FC-T2"], size=2,
                                 max_similarity=0.9)
    add("roundtrip_cluster",
        ClusterInfo.from_dict(cluster_sample.to_dict()).to_dict(),
        cluster_sample.to_dict())
    verification_sample = recompute_chain([chain_sample])
    add("roundtrip_chain_verification",
        ChainVerification.from_dict(verification_sample.to_dict()).to_dict(),
        verification_sample.to_dict())

    # --- 哈希链公式结果、断链检测、逐行复核 ---
    manual_payload = {
        "seq": 1,
        "prev_hash": GENESIS_HASH,
        "core": {k: chain_sample.get(k) for k in CHAIN_CORE_FIELDS},
    }
    add("record_hash_formula", compute_record_hash(chain_sample),
        sha256_obj(manual_payload))
    chained = [dict(chain_sample)]
    for step in (2, 3):
        nxt = dict(valid_a[0].to_dict())
        nxt["case_id"] = f"FC-CHAIN-{step}"
        nxt["content_fingerprint"] = sha256_text(f"fp-{step}")
        nxt["seq"] = step
        nxt["prev_hash"] = chained[-1]["record_hash"]
        nxt["record_hash"] = compute_record_hash(nxt)
        chained.append(nxt)
    chain_ok = True
    try:
        verify_hash_chain(chained)
    except ChainIntegrityError:
        chain_ok = False
    add("verify_hash_chain_ok", chain_ok, True)
    add("recompute_chain_all_valid", recompute_chain(chained).all_valid, True)
    tampered = [dict(r) for r in chained]
    tampered[1]["prev_hash"] = GENESIS_HASH
    broken_raised = False
    try:
        verify_hash_chain(tampered)
    except ChainIntegrityError:
        broken_raised = True
    add("verify_hash_chain_broken_raises", broken_raised, True)
    add("recompute_chain_locates_break",
        recompute_chain(tampered).broken_indices, [1])
    tampered_hash = [dict(r) for r in chained]
    tampered_hash[2]["record_hash"] = GENESIS_HASH
    add("recompute_chain_detects_bad_hash",
        recompute_chain(tampered_hash).all_valid, False)

    # --- append-only 追加、判重、幂等（自造临时文件，不依赖项目输入） ---
    with tempfile.TemporaryDirectory() as tmp_dir:
        probe_path = Path(tmp_dir) / "cases.jsonl"
        first = append_cases(probe_path, valid_a, config)
        add("append_first_appended", first.appended_count, 1)
        add("append_first_rows", first.after_rows, 1)
        add("append_first_bytes_increase",
            first.after_bytes > first.before_bytes, True)
        add("append_first_history_unchanged",
            first.history_bytes_unchanged, True)
        add("append_first_monotonic", first.count_monotonic, True)
        add("append_first_head_is_genesis", first.head_hash_before,
            GENESIS_HASH)
        add("append_first_chain_valid", first.chain_valid, True)
        second = append_cases(probe_path, valid_a, config)
        add("append_second_noop", second.appended_count, 0)
        add("append_second_duplicate", second.duplicate_count, 1)
        add("append_second_bytes_unchanged",
            second.before_bytes == first.after_bytes
            and second.after_bytes == first.after_bytes, True)
        add("append_second_rows_unchanged", second.after_rows, first.after_rows)
        add("append_line_increment_matches",
            first.after_rows - first.before_rows, first.appended_count)
        disk_rows = io.read_jsonl(probe_path)
        add("append_jsonl_parseable_rows", len(disk_rows), 1)
        add("append_disk_four_elements",
            all(all(k in r and str(r[k]).strip()
                    for k in ("input", "expected", "actual", "env_ref"))
                for r in disk_rows), True)
        add("append_disk_hash_recompute",
            compute_record_hash(disk_rows[0]) == disk_rows[0]["record_hash"],
            True)

        dup_path = Path(tmp_dir) / "dup.jsonl"
        dup_valid, dup_checks = screen_candidates(
            [good_raw(case_id="FC-D1"), good_raw(case_id="FC-D2")],
            env_index, config)
        dup_report = append_cases(dup_path, dup_valid, config)
        add("screen_two_distinct_ids", len(dup_valid), 2)
        add("duplicate_fingerprint_appends_one",
            dup_report.appended_count, 1)
        add("duplicate_fingerprint_skips_one",
            dup_report.duplicate_count, 1)
        add("duplicate_history_preserved",
            len(io.read_jsonl(dup_path)), 1)

        broken_path = Path(tmp_dir) / "broken.jsonl"
        broken_path.write_bytes(canonical_json(chain_sample).encode("utf-8"))
        guard_raised = False
        try:
            append_cases(broken_path, valid_c, config)
        except AppendIntegrityError:
            guard_raised = True
        add("append_guard_missing_final_newline", guard_raised, True)

    # --- 近似聚类（编辑距离 + 同指纹连通分量） ---
    cluster_seed = [
        good_raw(case_id="FC-K1", actual="timeout after 30s"),
        good_raw(case_id="FC-K2", actual="timeout after 30s"),
        good_raw(case_id="FC-K3", actual="timeout after 31s"),
        good_raw(case_id="FC-K4", actual="connection refused"),
    ]
    cluster_valid, cluster_checks = screen_candidates(
        cluster_seed, env_index, config)
    clusters = cluster_cases(cluster_valid, threshold=0.88)
    add("cluster_seed_all_valid", len(cluster_valid), 4)
    add("cluster_count", len(clusters), 2)
    add("cluster_largest_size", max(c.size for c in clusters), 3)
    add("cluster_exact_duplicate_same_group",
        any("FC-K1" in c.member_case_ids and "FC-K2" in c.member_case_ids
            for c in clusters), True)
    add("cluster_near_duplicate_same_group",
        any("FC-K1" in c.member_case_ids and "FC-K3" in c.member_case_ids
            for c in clusters), True)
    add("cluster_count_bounded", len(clusters) <= len(cluster_valid), True)

    # --- 分类统计与分位数 ---
    stat_rows = [
        {"actual": "short", "severity": "low", "failure_category": "timeout",
         "source_step": 57, "env_ref": "ENV-A"},
        {"actual": "medium-length-text", "severity": "high",
         "failure_category": "crash", "source_step": 58,
         "env_ref": "ENV-B"},
        {"actual": "a-considerably-longer-result-string",
         "severity": "critical", "failure_category": "timeout",
         "source_step": 59, "env_ref": "ENV-A"},
    ]
    stats = classify_stats(stat_rows)
    add("stats_count", stats["count"], 3)
    add("stats_severity_sum",
        sum(stats["by_severity"]["counts"].values()), 3)
    add("stats_severity_weight_sum",
        sum(SEVERITY_WEIGHTS[r["severity"]] for r in stat_rows), 8)
    add("stats_category_timeout",
        stats["by_failure_category"]["counts"]["timeout"], 2)
    add("stats_source_allowed_zero",
        stats["by_source_step"]["counts"]["61"], 0)
    add("stats_length_median",
        stats["actual_length_quantiles"]["q50"],
        percentile([len(r["actual"]) for r in stat_rows], 0.5))

    # --- 渲染函数 ---
    add("render_csv_rows_count", len(render_csv_rows([chain_sample])), 1)
    add("render_csv_fields",
        list(render_csv_rows([chain_sample])[0].keys()), list(CSV_FIELDS))
    md = render_markdown([chain_sample], recompute_chain([chain_sample]),
                         clusters, stats, env_index,
                         [checks_a[0]], first, second, True)
    add("render_markdown_has_artifact", ARTIFACT_JSONL in md, True)
    add("render_markdown_has_acceptance",
        spec_of(STEP_NUM).acceptance[:8] in md, True)
    add("render_markdown_has_chain", "record_hash" in md, True)
    trace = render_traceability([chain_sample], env_index)
    add("render_traceability_count", trace["count"], 1)
    add("render_traceability_env_resolved", trace["all_env_resolved"], True)
    rejected = render_rejected(checks_a + [dangling])
    add("render_rejected_count", rejected["rejected_count"], 1)
    add("render_rejected_has_reason",
        "dangling_env_ref" in rejected["issue_counts"], True)
    append_log = render_append_log(first, second, True)
    add("render_append_log_bytes_equal",
        append_log["proof"]["bytes_equal"], True)
    add("render_chain_verification_rows",
        len(render_chain_verification(
            recompute_chain([chain_sample]))["rows"]), 1)
    add("render_clusters_count",
        render_clusters(clusters, 0.88)["cluster_count"], len(clusters))
    add("render_idempotency_zero",
        render_idempotency(first, second, True,
                           Path(tempfile.gettempdir()) / "absent.jsonl")
        ["checks"]["second_appended_count_is_zero"], True)
    add("render_verification_self_test_total",
        render_verification(recompute_chain([chain_sample]), first, second,
                            [{"passed": True}])["self_test"]["total"], 1)

    return cases


# ---------------------------------------------------------------------------
# 11. 步骤实现
# ---------------------------------------------------------------------------


class Step062(Step):
    """062 failure_case_library：append-only 失败案例库的真实实现。"""

    SPEC_NUM = 62
    requires_human = False
    description = ("失败案例库：四要素校验、环境引用解析、append-only 哈希链、"
                   "指纹判重聚类、分类统计与两次幂等证明")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.env_index: dict[str, EnvironmentRecord] = {}
        self.valid_cases: list[FailureCase] = []
        self.validations: list[CaseValidation] = []
        self.first_append: AppendReport | None = None
        self.second_append: AppendReport | None = None
        self.idempotent = False
        self.chain: ChainVerification | None = None
        self.clusters: list[ClusterInfo] = []
        self.stats: dict[str, Any] = {}
        self.rows: list[dict[str, Any]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.input_markers: dict[str, Any] = {}
        self.upstream_status: dict[int, bool] = {}
        self.artifacts: list[Path] = []

    def _load(self) -> None:
        """装载输入、构建环境索引、逐条校验候选、登记可选上游可用性。"""
        payload = load_input(self.ctx)
        if not isinstance(payload, dict):
            raise CaseSchemaError("062_input.json 顶层必须是对象")
        self.input_markers = {
            "synthetic": bool(payload.get("synthetic", False)),
            "notice": normalize_whitespace(str(payload.get("notice", ""))),
            "run_ref": normalize_whitespace(str(payload.get("run_ref", ""))),
        }
        env_rows = payload.get("environments", [])
        if not isinstance(env_rows, list):
            raise CaseSchemaError("062_input.json 的 environments 必须是数组")
        self.env_index = build_env_index(env_rows)
        raw_cases = payload.get("cases", [])
        if not isinstance(raw_cases, list) or not raw_cases:
            raise MissingInputError(
                "062_input.json 需含非空 cases 数组（缺输入即阻塞）")
        self.valid_cases, self.validations = screen_candidates(
            raw_cases, self.env_index, self.config)
        for num in ALLOWED_SOURCE_STEPS:
            view = self.ctx.upstream(num, optional=True)
            self.upstream_status[num] = view is not None

    def _append_twice(self) -> None:
        """连续两次调用同一追加逻辑，真实证明第二次零追加、字节不变。"""
        main_path = self.store.resolve(ARTIFACT_JSONL)
        self.first_append = append_cases(main_path, self.valid_cases,
                                         self.config)
        self.second_append = append_cases(main_path, self.valid_cases,
                                          self.config)
        first = self.first_append
        second = self.second_append
        self.idempotent = bool(
            second.appended_count == 0
            and second.before_bytes == first.after_bytes
            and second.after_bytes == first.after_bytes
            and second.after_rows == first.after_rows
            and second.history_bytes_unchanged
        )
        # 仅把主产物登记进产物仓库清单，不重写内容（append-only 约束）。
        self.store._record(main_path)

    def _analyze(self) -> None:
        """从最终库重读全部行，做链复核、聚类与分类统计。"""
        main_path = self.store.resolve(ARTIFACT_JSONL)
        self.rows, _, _ = read_existing_library(main_path)
        self.chain = recompute_chain(self.rows)
        library_cases = [FailureCase.from_dict(r) for r in self.rows]
        self.clusters = cluster_cases(
            library_cases,
            threshold=float(self.config["near_duplicate_threshold"]),
            text_field=str(self.config["cluster_text_field"]),
        )
        self.stats = classify_stats(self.rows)

    def _write(self) -> None:
        """渲染并写出 JSONL 主产物之外的全部结构化 / 表格 / 报告产物。"""
        store = self.store
        self.selftest_results = self_test()
        assert self.first_append is not None
        assert self.second_append is not None
        assert self.chain is not None
        main_path = store.resolve(ARTIFACT_JSONL)
        first = self.first_append
        second = self.second_append
        chain = self.chain

        paths: list[Path] = []
        paths.append(store.write_json(
            ARTIFACT_LIBRARY_JSON,
            render_library_summary(
                self.rows, chain, self.clusters, self.stats, self.env_index,
                self.validations, first, second, self.idempotent, main_path,
                self.input_markers, self.upstream_status)))
        paths.append(store.write_csv(
            ARTIFACT_CSV, render_csv_rows(self.rows),
            fieldnames=list(CSV_FIELDS)))
        paths.append(store.write_text(
            ARTIFACT_MARKDOWN,
            render_markdown(
                self.rows, chain, self.clusters, self.stats, self.env_index,
                self.validations, first, second, self.idempotent)))
        paths.append(store.write_json(
            ARTIFACT_CHAIN, render_chain_verification(chain)))
        paths.append(store.write_json(
            ARTIFACT_CLUSTERS,
            render_clusters(self.clusters,
                            float(self.config["near_duplicate_threshold"]))))
        paths.append(store.write_json(
            ARTIFACT_REJECTED, render_rejected(self.validations)))
        paths.append(store.write_json(
            ARTIFACT_APPEND_LOG,
            render_append_log(first, second, self.idempotent)))
        paths.append(store.write_json(
            ARTIFACT_IDEMPOTENCY,
            render_idempotency(first, second, self.idempotent, main_path)))
        paths.append(store.write_json(
            ARTIFACT_TRACEABILITY,
            render_traceability(self.rows, self.env_index)))
        paths.append(store.write_json(
            ARTIFACT_SELFTEST, {
                "total": len(self.selftest_results),
                "passed": sum(1 for c in self.selftest_results
                              if c["passed"]),
                "cases": self.selftest_results,
            }))
        paths.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification(chain, first, second,
                                self.selftest_results)))
        self.artifacts = [main_path] + paths

    def run(self) -> StepResult:
        """装载 -> 两次追加 -> 复核分析 -> 写产物 -> 返回结果。"""
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._append_twice()
        self._analyze()
        self._write()
        assert self.first_append is not None
        assert self.second_append is not None
        assert self.chain is not None
        rejected_count = sum(1 for v in self.validations if not v.valid)
        return self.ctx.result(
            artifacts=self.artifacts,
            metrics={
                "case_count": len(self.rows),
                "candidate_count": len(self.validations),
                "accepted_count": len(self.valid_cases),
                "rejected_count": rejected_count,
                "appended_count_first": self.first_append.appended_count,
                "appended_count_second": self.second_append.appended_count,
                "duplicate_count_first": self.first_append.duplicate_count,
                "idempotent": self.idempotent,
                "chain_valid": self.chain.all_valid,
                "chain_rows": self.chain.row_count,
                "cluster_count": len(self.clusters),
                "severity_distribution": self.stats["by_severity"]["counts"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_available": [n for n, ok
                                       in sorted(self.upstream_status.items())
                                       if ok],
                "upstream_unavailable": [n for n, ok
                                         in sorted(self.upstream_status.items())
                                         if not ok],
                "data_origin": ("SYNTHETIC_SELFTEST" if self.ctx.is_selftest
                                else "RESEARCHER_INPUT"),
            },
            note=("失败案例库 append-only 追加；四要素校验与环境引用解析；"
                  "SHA-256 哈希链；同批候选两次追加幂等证明"),
        )

    def _checks(self) -> list[Check]:
        """把 062 验收标准逐条转成基于产物内容 / 真实复算的断言。"""
        checks: list[Check] = []
        rows = self.rows
        main_path = self.store.resolve(ARTIFACT_JSONL)
        assert self.first_append is not None
        assert self.second_append is not None
        assert self.chain is not None
        first = self.first_append
        second = self.second_append
        chain = self.chain

        checks.append(Check(
            "main_artifact_exists", main_path.is_file(),
            f"主产物 {ARTIFACT_JSONL} 存在且为文件", ARTIFACT_JSONL))

        four_ok = bool(rows) and all(
            all(k in r and str(r[k]).strip() != ""
                for k in ("input", "expected", "actual", "env_ref"))
            for r in rows)
        checks.append(Check(
            "every_case_has_four_elements", four_ok,
            f"全部 {len(rows)} 条均含输入/期望/实际/环境引用四要素",
            ARTIFACT_JSONL))

        env_ok = bool(rows) and all(
            str(r.get("env_ref", "")) in self.env_index for r in rows)
        checks.append(Check(
            "every_env_ref_resolves_to_registry", env_ok,
            f"{sum(1 for r in rows if str(r.get('env_ref','')) in self.env_index)}"
            f"/{len(rows)} 条环境引用解析到输入登记", ARTIFACT_TRACEABILITY))

        checks.append(Check(
            "library_only_increases",
            first.count_monotonic and second.count_monotonic,
            f"第一次 {first.before_rows}->{first.after_rows}、"
            f"第二次 {second.before_rows}->{second.after_rows} 均单调不减",
            ARTIFACT_APPEND_LOG))

        checks.append(Check(
            "history_lines_byte_identical",
            first.history_bytes_unchanged and second.history_bytes_unchanged,
            "追加前后历史行字节逐行一致（未整体重写覆盖）",
            ARTIFACT_APPEND_LOG))

        increment_ok = (first.after_rows - first.before_rows
                        == first.appended_count)
        checks.append(Check(
            "row_increment_matches_appended", increment_ok,
            f"行数增量 {first.after_rows - first.before_rows} "
            f"等于追加数 {first.appended_count}", ARTIFACT_APPEND_LOG))

        checks.append(Check(
            "hash_chain_intact",
            chain.all_valid and not chain.broken_indices,
            f"哈希链 {chain.row_count} 行全部有效，断链索引 "
            f"{chain.broken_indices}", ARTIFACT_CHAIN))

        recompute_ok = bool(rows) and all(
            compute_record_hash(r) == str(r.get("record_hash", ""))
            for r in rows)
        checks.append(Check(
            "record_hash_recomputable", recompute_ok,
            "每行 record_hash 均可由 seq+prev_hash+核心字段重算复现",
            ARTIFACT_CHAIN))

        fingerprint_ok = bool(rows) and all(
            content_fingerprint(FailureCase.from_dict(r))
            == str(r.get("content_fingerprint", "")) for r in rows)
        checks.append(Check(
            "content_fingerprint_recomputable", fingerprint_ok,
            "每行内容指纹均可由记录字段重算复现", ARTIFACT_LIBRARY_JSON))

        checks.append(Check(
            "second_append_is_noop", second.appended_count == 0,
            f"第二次追加 appended_count={second.appended_count}",
            ARTIFACT_IDEMPOTENCY))

        bytes_ok = (second.before_bytes == first.after_bytes
                    and second.after_bytes == first.after_bytes)
        checks.append(Check(
            "main_artifact_bytes_unchanged_on_second", bytes_ok,
            f"第一次结束 {first.after_bytes} 字节，第二次前后 "
            f"{second.before_bytes}/{second.after_bytes} 字节不变",
            ARTIFACT_IDEMPOTENCY))

        rejected = [v for v in self.validations if not v.valid]
        reasons_ok = all(bool(v.issues) for v in rejected)
        checks.append(Check(
            "invalid_candidates_rejected_with_reasons", reasons_ok,
            f"{len(rejected)} 条不合格候选均登记具体判定原因",
            ARTIFACT_REJECTED))

        legal = bool(rows) and all(
            str(r.get("severity", "")) in SEVERITIES
            and str(r.get("failure_category", "")) in FAILURE_CATEGORIES
            and _coerce_int(r.get("source_step"), -1)
            in ALLOWED_SOURCE_STEPS
            for r in rows)
        checks.append(Check(
            "library_contains_only_valid_cases", legal,
            "主库每条的严重度/类别/来源步骤均落在允许枚举内",
            ARTIFACT_LIBRARY_JSON))

        csv_path = self.store.resolve(ARTIFACT_CSV)
        csv_rows = io.read_csv(csv_path) if csv_path.is_file() else []
        checks.append(Check(
            "csv_row_count_matches_library", len(csv_rows) == len(rows),
            f"CSV {len(csv_rows)} 行 == 主库 {len(rows)} 行", ARTIFACT_CSV))

        checks.append(Check(
            "chain_verification_row_count", chain.row_count == len(rows),
            f"链校验记录 {chain.row_count} 行 == 主库 {len(rows)} 行",
            ARTIFACT_CHAIN))

        bounded = 0 < len(self.clusters) <= max(1, len(self.rows))
        checks.append(Check(
            "cluster_count_bounded", bounded,
            f"聚类 {len(self.clusters)} 簇，主库 {len(self.rows)} 条",
            ARTIFACT_CLUSTERS))

        md_path = self.store.resolve(ARTIFACT_MARKDOWN)
        md_text = (md_path.read_text(encoding="utf-8")
                   if md_path.is_file() else "")
        checks.append(Check(
            "markdown_states_artifact_and_criterion",
            bool(md_text) and ARTIFACT_JSONL in md_text
            and spec_of(STEP_NUM).acceptance[:8] in md_text,
            "Markdown 报告回写主产物名与原始验收标准", ARTIFACT_MARKDOWN))

        sev_sum = sum(self.stats["by_severity"]["counts"].values())
        checks.append(Check(
            "severity_distribution_sums_to_rows", sev_sum == len(rows),
            f"严重度分布合计 {sev_sum} == 主库 {len(rows)}",
            ARTIFACT_LIBRARY_JSON))

        roundtrip_ok = bool(rows) and all(
            ChainRecord.from_dict(r).to_dict() == r for r in rows)
        checks.append(Check(
            "chain_records_roundtrip", roundtrip_ok,
            "每行均可由 ChainRecord.from_dict/to_dict 无损往返",
            ARTIFACT_LIBRARY_JSON))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step062


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 062 failure_case_library：append-only 失败案例库")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不读项目输入）")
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
