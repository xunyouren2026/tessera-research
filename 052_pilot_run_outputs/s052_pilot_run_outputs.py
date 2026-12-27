# -*- coding: utf-8 -*-
"""步骤 052/100 · pilot_run_outputs（试点运行输出）。

规格（来自项目根 ``steps_data.py`` 的 num=52 条目，本模块不复制一份假规格）：
    职责  : 基线与改进各跑一遍，记录原始输出
    输入  : 051 + 044 + 046（可选上游）；本步另读 ``052_input.json``
    输出  : 原始运行输出（两系统）
    产物  : outputs/052_run_outputs/            （目录型主产物）
    验收  : 同评估集同环境；原始输出不筛选不修饰；含运行元数据

本模块做的是一件真实、有限、可复算的软件工作：把「固定评估集 + 固定环境
配置 + 固定种子 + 两套系统参数」变成一次**确定性系统运行**，对评估集中
**每一条**样本逐条真实计算并落盘原始输出，再用可复核的哈希/守恒/指纹校验
证明输出既没有被筛选丢弃，也没有被改写修饰。

它明确不做、也绝不伪装做的事：
    * 不代替研究者做科研结论：程序只登记两系统的原始输出，不对「基线/改进」
      孰优孰劣下任何判断，也不写任何结论性文字。
    * 不筛选、不修饰、不丢弃任何样本：低分样本、异常样本、超时样本全部
      逐条落盘，失败样本显式计数，绝不为「好看」而删除或改写。
    * 不伪造「同评估集同环境」：基线/改进两次运行各自独立重新读取评估集
      与环境配置并计算 SHA-256 指纹；任一不一致即显式拦截并判不合格。
    * 不伪造可复现性：两次独立运行的原始输出记录必须字节级一致，否则拦截。
    * 不把自检合成数据冒充科研证据：selftest 模式使用
      ``selftest_inputs/052_input.json``（含 SYNTHETIC 标记），产物不是结论。
    * 缺输入即由框架抛 EvidenceError 阻塞，绝不兜底编造评估集或系统参数。

真实实现要点：
    1. 固定的评估集与系统配置 + 固定种子；每条样本的确定性计算由
       ``seed | system_id | sample_id | env_fingerprint`` 派生的 SHA-256 抖动
       驱动，改变种子/环境/样本都会改变输出，故抖动种子被真实使用。
    2. 「同评估集同环境校验」：两次运行独立计算评估集指纹与环境配置指纹，
       ``verify_common_basis`` 逐项比对，任一不一致返回 blocked=True。
    3. 「原始输出不筛选不修饰」：以「输入样本数 = 输出记录数」守恒断言 +
       ``verify_no_tamper``（用系统函数对每条落盘记录直接重算比对）+ 落盘
       内容哈希与直接计算值哈希三重比对共同证明。
    4. 「含运行元数据」：Python 版本/平台/架构/种子/评估集 SHA-256/环境快照
       引用与哈希/源码 SHA-256/运行起止时间戳/全部参数逐项登记。
    5. 目录型主产物 ``052_run_outputs/`` 内写 ≥2 个真实文件 +
       ``_index.json``（含每个文件 SHA-256）；多格式渲染 JSONL/JSON/CSV/
       Markdown/TXT。

模块自包含：除 ``research_agent.core/io/spec`` 外只用 Python 标准库，所有
文本规范化、哈希、数值内核、渲染、自测均在本文件内联实现，可直接单跑：

    python 052_pilot_run_outputs/s052_pilot_run_outputs.py --self-test
    python 052_pilot_run_outputs/s052_pilot_run_outputs.py --selftest
    python -m research_agent run 052 --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from io import StringIO as _StringIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（052_pilot_run_outputs/），不是 Python 包。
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
# 0. 常量、编译期正则与允许的枚举集合
# ---------------------------------------------------------------------------

STEP_NUM = 52
SLUG = "pilot_run_outputs"
ARTIFACT_DIR = "052_run_outputs"
ARTIFACT_INDEX = "_index.json"
ARTIFACT_SELFTEST = "052_self_test.json"
ARTIFACT_VERIFICATION = "052_verification.json"

INPUT_NAME = "052_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 目录型主产物内的真实文件清单（不含 _index.json 自身）。
BUNDLE_RAW_JSONL = "raw_outputs.jsonl"
BUNDLE_RAW_CSV = "raw_outputs.csv"
BUNDLE_RAW_JSON = "raw_outputs.json"
BUNDLE_METADATA = "run_metadata.json"
BUNDLE_ENVIRONMENT = "environment.json"
BUNDLE_DETERMINISM = "determinism_report.json"
BUNDLE_README = "README.md"
BUNDLE_REPORT_TXT = "report.txt"

DIR_FILES = (
    BUNDLE_RAW_JSONL,
    BUNDLE_RAW_CSV,
    BUNDLE_RAW_JSON,
    BUNDLE_METADATA,
    BUNDLE_ENVIRONMENT,
    BUNDLE_DETERMINISM,
    BUNDLE_README,
    BUNDLE_REPORT_TXT,
)

CSV_FIELDS = (
    "sample_id",
    "system_id",
    "raw_output",
    "score",
    "duration_ms",
    "status",
    "detail",
    "output_sha256",
)

STATUS_OK = "ok"
STATUS_LOW = "low_score"
STATUS_ERROR = "error"
STATUS_FAILURE = "failure"
STATUSES = (STATUS_OK, STATUS_LOW, STATUS_ERROR, STATUS_FAILURE)

TRIGGER_NONE = "none"
TRIGGER_ERROR = "error"
TRIGGER_TIMEOUT = "timeout"
TRIGGERS = (TRIGGER_NONE, TRIGGER_ERROR, TRIGGER_TIMEOUT)

# 方法学默认参数（可被 ctx.config_value("pilot_<key>") 覆盖）。
DEFAULT_JITTER_SCALE = 0.02
DEFAULT_LOW_SCORE_THRESHOLD = 0.6
DEFAULT_COST_UNIT_MS = 0.35
PARAM_KEYS = ("jitter_scale", "low_score_threshold", "cost_unit_ms")
DEFAULT_PARAMS = {
    "jitter_scale": DEFAULT_JITTER_SCALE,
    "low_score_threshold": DEFAULT_LOW_SCORE_THRESHOLD,
    "cost_unit_ms": DEFAULT_COST_UNIT_MS,
}

UPSTREAM_NUMS = (51, 44, 46)
MIN_SYSTEMS = 2
MIN_SAMPLES = 1
FLOAT_DIGITS = 10
COST_DIGITS = 6

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)

METADATA_REQUIRED_FIELDS = (
    "python_version",
    "platform",
    "machine",
    "seed",
    "eval_set_sha256",
    "env_snapshot_ref",
    "env_snapshot_sha256",
    "source_sha256",
    "started_at",
    "finished_at",
    "parameters",
)


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分输入不合规与程序/确定性错误）
# ---------------------------------------------------------------------------


class PilotInputSchemaError(ValueError):
    """``052_input.json`` 结构或字段不合规（评估集/系统/环境/种子）。"""


class EvalSetMismatchError(RuntimeError):
    """两次运行读取到的评估集指纹不一致，试点运行必须被拦截。"""


class EnvironmentMismatchError(RuntimeError):
    """两次运行读取到的环境配置/运行时指纹不一致，试点运行必须被拦截。"""


class DeterminismError(RuntimeError):
    """同一系统两次独立运行的原始输出记录字节不一致。"""


class OutputTamperError(RuntimeError):
    """输入样本数与输出记录数不守恒，或落盘输出与直接计算值不符。"""


class SelfTestFailure(AssertionError):
    """内嵌自测出现未通过用例（仅由 self_test 使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（dataclass，均实现 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Sample:
    """评估集中的一条样本。``trigger`` 只用于声明系统运行时会发生的真实异常。"""

    sample_id: str
    features: list[float] = field(default_factory=list)
    expected: float | None = None
    tag: str = ""
    trigger: str = TRIGGER_NONE

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "features": [float(x) for x in self.features],
            "expected": None if self.expected is None else float(self.expected),
            "tag": self.tag,
            "trigger": self.trigger,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Sample":
        expected = payload.get("expected", None)
        return cls(
            sample_id=str(payload["sample_id"]),
            features=[float(x) for x in payload.get("features", [])],
            expected=None if expected is None else float(expected),
            tag=str(payload.get("tag", "")),
            trigger=str(payload.get("trigger", TRIGGER_NONE)),
        )

    @property
    def feature_count(self) -> int:
        return len(self.features)


@dataclass
class SystemConfig:
    """一套系统的确定性参数（权重/偏置/复杂度）。"""

    system_id: str
    weights: list[float] = field(default_factory=list)
    bias: float = 0.0
    complexity: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "system_id": self.system_id,
            "weights": [float(x) for x in self.weights],
            "bias": float(self.bias),
            "complexity": float(self.complexity),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SystemConfig":
        return cls(
            system_id=str(payload["system_id"]),
            weights=[float(x) for x in payload.get("weights", [])],
            bias=float(payload.get("bias", 0.0)),
            complexity=float(payload.get("complexity", 1.0)),
        )

    @property
    def dim(self) -> int:
        return len(self.weights)


@dataclass
class EnvironmentConfig:
    """固定的环境配置声明；其 SHA-256 用于「同环境」校验。"""

    python_version: str = ""
    platform: str = ""
    os_name: str = ""
    machine: str = ""
    notes: str = ""
    seed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "python_version": self.python_version,
            "platform": self.platform,
            "os_name": self.os_name,
            "machine": self.machine,
            "notes": self.notes,
            "seed": int(self.seed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EnvironmentConfig":
        return cls(
            python_version=str(payload.get("python_version", "")),
            platform=str(payload.get("platform", "")),
            os_name=str(payload.get("os_name", "")),
            machine=str(payload.get("machine", "")),
            notes=str(payload.get("notes", "")),
            seed=int(payload.get("seed", 0)),
        )


@dataclass
class RawRecord:
    """一条原始输出记录：样本 ID / 原始输出 / 分数 / 耗时 / 状态 / 系统 ID。"""

    sample_id: str
    system_id: str
    raw_output: float | None
    score: float
    duration_ms: float
    status: str
    detail: str
    output_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "system_id": self.system_id,
            "raw_output": None if self.raw_output is None else float(self.raw_output),
            "score": float(self.score),
            "duration_ms": float(self.duration_ms),
            "status": self.status,
            "detail": self.detail,
            "output_sha256": self.output_sha256,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RawRecord":
        raw = payload.get("raw_output", None)
        return cls(
            sample_id=str(payload["sample_id"]),
            system_id=str(payload["system_id"]),
            raw_output=None if raw is None else float(raw),
            score=float(payload.get("score", 0.0)),
            duration_ms=float(payload.get("duration_ms", 0.0)),
            status=str(payload.get("status", "")),
            detail=str(payload.get("detail", "")),
            output_sha256=str(payload.get("output_sha256", "")),
        )


@dataclass
class RunSession:
    """一次系统运行的聚合结果（含本次运行独立计算的评估集/环境指纹）。"""

    system_id: str
    eval_fingerprint: str
    env_fingerprint: str
    python_version: str
    platform: str
    records: list[RawRecord] = field(default_factory=list)
    status_counts: dict[str, int] = field(default_factory=dict)
    canonical_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "system_id": self.system_id,
            "eval_fingerprint": self.eval_fingerprint,
            "env_fingerprint": self.env_fingerprint,
            "python_version": self.python_version,
            "platform": self.platform,
            "records": [r.to_dict() for r in self.records],
            "status_counts": dict(self.status_counts),
            "canonical_sha256": self.canonical_sha256,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunSession":
        return cls(
            system_id=str(payload["system_id"]),
            eval_fingerprint=str(payload.get("eval_fingerprint", "")),
            env_fingerprint=str(payload.get("env_fingerprint", "")),
            python_version=str(payload.get("python_version", "")),
            platform=str(payload.get("platform", "")),
            records=[RawRecord.from_dict(x) for x in payload.get("records", [])],
            status_counts={str(k): int(v)
                           for k, v in payload.get("status_counts", {}).items()},
            canonical_sha256=str(payload.get("canonical_sha256", "")),
        )

    @property
    def record_count(self) -> int:
        return len(self.records)

    @property
    def failure_count(self) -> int:
        return self.record_count - self.status_counts.get(STATUS_OK, 0)


@dataclass
class RunMetadata:
    """运行元数据：可复现一次试点运行所需的全部环境/来源/时间/参数信息。"""

    python_version: str = ""
    platform: str = ""
    machine: str = ""
    seed: int = 0
    eval_set_sha256: str = ""
    env_snapshot_ref: str = ""
    env_snapshot_sha256: str = ""
    source_sha256: str = ""
    started_at: str = ""
    finished_at: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "python_version": self.python_version,
            "platform": self.platform,
            "machine": self.machine,
            "seed": int(self.seed),
            "eval_set_sha256": self.eval_set_sha256,
            "env_snapshot_ref": self.env_snapshot_ref,
            "env_snapshot_sha256": self.env_snapshot_sha256,
            "source_sha256": self.source_sha256,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "parameters": dict(self.parameters),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunMetadata":
        return cls(
            python_version=str(payload.get("python_version", "")),
            platform=str(payload.get("platform", "")),
            machine=str(payload.get("machine", "")),
            seed=int(payload.get("seed", 0)),
            eval_set_sha256=str(payload.get("eval_set_sha256", "")),
            env_snapshot_ref=str(payload.get("env_snapshot_ref", "")),
            env_snapshot_sha256=str(payload.get("env_snapshot_sha256", "")),
            source_sha256=str(payload.get("source_sha256", "")),
            started_at=str(payload.get("started_at", "")),
            finished_at=str(payload.get("finished_at", "")),
            parameters={str(k): v for k, v
                        in payload.get("parameters", {}).items()},
        )


@dataclass
class ComparisonVerdict:
    """「同评估集同环境」校验结论。"""

    eval_match: bool = False
    env_match: bool = False
    python_match: bool = False
    platform_match: bool = False
    blocked: bool = True
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "eval_match": bool(self.eval_match),
            "env_match": bool(self.env_match),
            "python_match": bool(self.python_match),
            "platform_match": bool(self.platform_match),
            "blocked": bool(self.blocked),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComparisonVerdict":
        return cls(
            eval_match=bool(payload.get("eval_match", False)),
            env_match=bool(payload.get("env_match", False)),
            python_match=bool(payload.get("python_match", False)),
            platform_match=bool(payload.get("platform_match", False)),
            blocked=bool(payload.get("blocked", True)),
            reason=str(payload.get("reason", "")),
        )

    @property
    def ok(self) -> bool:
        return (not self.blocked and self.eval_match and self.env_match
                and self.python_match and self.platform_match)


# ---------------------------------------------------------------------------
# 3. 基础工具函数（哈希、规范化、数值内核，全部本文件内联实现）
# ---------------------------------------------------------------------------


def sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_hex(str(text).encode("utf-8"))


def fnv1a_64(text: str) -> int:
    """64-bit FNV-1a，作为样本 ID 的稳定整数派生（非安全用途）。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def canonical_bytes(obj: Any) -> bytes:
    """确定性紧凑序列化：排序键、最小分隔符，用于字节级一致性校验。"""
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), default=str,
    ).encode("utf-8")


def canonical_sha256(obj: Any) -> str:
    return sha256_hex(canonical_bytes(obj))


def levenshtein(left: str, right: str) -> int:
    """编辑距离（完整 DP），用于样本 ID 近重复检测与已知参考值自测。"""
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


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    return unicodedata.normalize("NFKC", str(text))


def normalize_text(text: str) -> str:
    """标点折叠 + Unicode 规范化 + 小写，用于稳定文本指纹。"""
    folded = fold_unicode(text).lower().translate(PUNCTUATION_TABLE)
    return normalize_whitespace(folded)


def tokenize(text: str) -> list[str]:
    return WORD_PATTERN.findall(normalize_text(text))


def clip(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


def round_fixed(value: float, digits: int = FLOAT_DIGITS) -> float:
    """定点舍入，消除浮点表示差异，保证字节级可复现。"""
    return round(float(value), digits)


def sigmoid(x: float) -> float:
    """数值稳定的 logistic 函数。"""
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def normal_cdf(z: float) -> float:
    """标准正态 CDF（用标准库 math.erf），供分位数参考值自测。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def stable_unit_float(key: str) -> float:
    """由 SHA-256 前 8 字节派生的 [0,1) 确定性浮点。种子进入 key。"""
    digest = hashlib.sha256(str(key).encode("utf-8")).digest()
    integer = int.from_bytes(digest[:8], "big")
    return integer / float(1 << 64)


def source_file_sha256() -> str:
    """本实现文件自身的 SHA-256（源码指纹，非产物）。"""
    return io.sha256_file(Path(__file__).resolve())


def collect_runtime() -> dict[str, str]:
    """真实采集运行时环境，供「同环境」校验与运行元数据登记。"""
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


# ---------------------------------------------------------------------------
# 4. 指纹、参数与输入装载
# ---------------------------------------------------------------------------


def eval_set_fingerprint(samples: Sequence[Sample]) -> str:
    """评估集内容指纹：对全部样本规范化字典的确定性序列化取 SHA-256。"""
    return canonical_sha256([s.to_dict() for s in samples])


def environment_fingerprint(env: EnvironmentConfig) -> str:
    """环境配置指纹：对固定声明（含种子）取 SHA-256。"""
    return canonical_sha256(env.to_dict())


def system_config_fingerprint(system: SystemConfig) -> str:
    return canonical_sha256(system.to_dict())


def effective_params(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """方法学参数：默认值 -> 输入声明 -> ctx.config_value 覆盖（后者优先）。"""
    params = dict(DEFAULT_PARAMS)
    declared = payload.get("parameters", {})
    if isinstance(declared, dict):
        for key in PARAM_KEYS:
            if key in declared:
                params[key] = declared[key]
    for key in PARAM_KEYS:
        try:
            override = ctx.config_value("pilot_" + key, None)
        except (AttributeError, TypeError):
            override = None
        if override is not None:
            params[key] = override
    params["jitter_scale"] = float(params["jitter_scale"])
    params["low_score_threshold"] = float(params["low_score_threshold"])
    params["cost_unit_ms"] = float(params["cost_unit_ms"])
    return params


def effective_seed(ctx: Any, payload: Mapping[str, Any]) -> int:
    """固定种子：输入声明优先，可被 ctx.config_value("pilot_seed") 覆盖。"""
    raw = payload.get("seed", None)
    seed = int(raw) if raw is not None else int(getattr(ctx, "seed", 0))
    try:
        override = ctx.config_value("pilot_seed", None)
    except (AttributeError, TypeError):
        override = None
    if override is not None:
        seed = int(override)
    return seed


def validate_payload(payload: Any) -> None:
    """严格校验 ``052_input.json`` 结构；不合规抛 PilotInputSchemaError。"""
    if not isinstance(payload, dict):
        raise PilotInputSchemaError("052_input 顶层必须是对象")
    if not bool(payload.get("synthetic", False)):
        raise PilotInputSchemaError("自检材料必须显式声明 synthetic=true")
    if str(payload.get("notice", "")) != SELFTEST_NOTICE:
        raise PilotInputSchemaError("自检材料缺少规定的 SYNTHETIC notice 文本")
    eval_set = payload.get("eval_set", None)
    if not isinstance(eval_set, dict):
        raise PilotInputSchemaError("缺评估集 eval_set 对象")
    raw_samples = eval_set.get("samples", None)
    if not isinstance(raw_samples, list) or len(raw_samples) < MIN_SAMPLES:
        raise PilotInputSchemaError("评估集 samples 必须是非空数组")
    seen_ids: set[str] = set()
    for index, row in enumerate(raw_samples):
        if not isinstance(row, dict):
            raise PilotInputSchemaError(f"第 {index + 1} 条样本不是对象")
        sid = str(row.get("sample_id", ""))
        if not sid or not SAMPLE_ID_RE.match(sid):
            raise PilotInputSchemaError(f"第 {index + 1} 条样本 ID 非法：{sid!r}")
        if sid in seen_ids:
            raise PilotInputSchemaError(f"评估集样本 ID 重复：{sid}")
        seen_ids.add(sid)
        feats = row.get("features", None)
        if not isinstance(feats, list) or not feats:
            raise PilotInputSchemaError(f"样本 {sid} 缺特征向量 features")
        for value in feats:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PilotInputSchemaError(f"样本 {sid} 特征含非数值：{value!r}")
        if "expected" not in row or row["expected"] is None:
            raise PilotInputSchemaError(f"样本 {sid} 缺参考值 expected")
        trigger = str(row.get("trigger", TRIGGER_NONE))
        if trigger not in TRIGGERS:
            raise PilotInputSchemaError(f"样本 {sid} 的 trigger 非法：{trigger!r}")
    raw_systems = payload.get("systems", None)
    if not isinstance(raw_systems, list) or len(raw_systems) < MIN_SYSTEMS:
        raise PilotInputSchemaError("systems 至少需两套（基线/改进）")
    system_ids: set[str] = set()
    for index, row in enumerate(raw_systems):
        if not isinstance(row, dict):
            raise PilotInputSchemaError(f"第 {index + 1} 个系统不是对象")
        sid = str(row.get("system_id", ""))
        if not sid or sid in system_ids:
            raise PilotInputSchemaError(f"系统 ID 缺失或重复：{sid!r}")
        system_ids.add(sid)
        weights = row.get("weights", None)
        if not isinstance(weights, list) or not weights:
            raise PilotInputSchemaError(f"系统 {sid} 缺权重 weights")
        for value in weights:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PilotInputSchemaError(f"系统 {sid} 权重含非数值：{value!r}")
    env = payload.get("environment", None)
    if not isinstance(env, dict) or not str(env.get("platform", "")).strip():
        raise PilotInputSchemaError("缺环境配置 environment.platform")


def load_pilot_input(ctx: Any) -> dict[str, Any]:
    """用 ``ctx.require_input('052_input', kind='json')`` 装载并结构化输入。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    validate_payload(payload)
    seed = effective_seed(ctx, payload)
    params = effective_params(ctx, payload)
    eval_set = payload["eval_set"]
    samples = [
        Sample(
            sample_id=str(row["sample_id"]),
            features=[float(x) for x in row["features"]],
            expected=float(row["expected"]),
            tag=str(row.get("tag", "")),
            trigger=str(row.get("trigger", TRIGGER_NONE)),
        )
        for row in eval_set["samples"]
    ]
    systems = {
        str(row["system_id"]): SystemConfig(
            system_id=str(row["system_id"]),
            weights=[float(x) for x in row["weights"]],
            bias=float(row.get("bias", 0.0)),
            complexity=float(row.get("complexity", 1.0)),
        )
        for row in payload["systems"]
    }
    env_raw = payload["environment"]
    environment = EnvironmentConfig(
        python_version=str(env_raw.get("python_version", "")),
        platform=str(env_raw.get("platform", "")),
        os_name=str(env_raw.get("os_name", "")),
        machine=str(env_raw.get("machine", "")),
        notes=str(env_raw.get("notes", "")),
        seed=int(seed),
    )
    return {
        "samples": samples,
        "systems": systems,
        "system_ids": [str(row["system_id"]) for row in payload["systems"]],
        "environment": environment,
        "seed": seed,
        "params": params,
        "eval_set_name": str(eval_set.get("name", "")),
        "eval_set_version": str(eval_set.get("version", "")),
        "data_origin": "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT",
    }


def probe_upstreams(ctx: Any) -> dict[str, Any]:
    """可选读取 051/044/046 上游；缺失不作失败，仅如实登记可用性。"""
    result: dict[str, Any] = {}
    for num in UPSTREAM_NUMS:
        available = False
        file_count = 0
        try:
            view = ctx.upstream(num, optional=True)
            available = view is not None and view.exists
            if available:
                file_count = len(view.files())
        except Exception:  # noqa: BLE001 - 上游不可用如实记不可用，不阻塞
            available = False
            file_count = 0
        result[f"upstream_{num:03d}_available"] = bool(available)
        result[f"upstream_{num:03d}_file_count"] = int(file_count)
    return result


# ---------------------------------------------------------------------------
# 5. 核心确定性计算（逐条真实计算并产出原始输出）
# ---------------------------------------------------------------------------


def linear_combination(features: Sequence[float],
                       weights: Sequence[float], bias: float) -> float:
    """特征/权重逐维乘加 + 偏置；长度不等时截到较短维度。"""
    return sum(float(f) * float(w)
               for f, w in zip(features, weights)) + float(bias)


def score_of(raw: float, expected: float | None) -> float:
    """原始输出与参考值的贴近度分数，落在 [0,1]。"""
    if expected is None:
        return 0.0
    return clip(1.0 - abs(float(raw) - float(expected)), 0.0, 1.0)


def deterministic_cost_ms(sample: Sample, system: SystemConfig,
                          params: Mapping[str, Any], jitter: float) -> float:
    """确定性计算耗时（归一化成本代理，非 wall-clock）。

    用「特征数 x 权重数 x 复杂度」估计操作数，叠加哈希派生的稳定抖动。
    选它而非真实时钟，是因为 wall-clock 会破坏两次运行的字节级可复现性；
    该值随样本/系统/种子确定，可被下游逐条复核。
    """
    ops = (len(sample.features) * len(system.weights)
           * max(1, int(round(float(system.complexity) * 10))))
    unit = float(params["cost_unit_ms"])
    cost = ops * unit * 0.01 + jitter * unit
    return round_fixed(cost, COST_DIGITS)


def classify_status(trigger: str, score: float,
                    params: Mapping[str, Any]) -> tuple[str, str]:
    """状态分类：异常/超时/低分/正常。低分由真实分数自然判定，不改写输出。"""
    if trigger == TRIGGER_ERROR:
        return STATUS_ERROR, "system_raised_error"
    if trigger == TRIGGER_TIMEOUT:
        return STATUS_FAILURE, "system_timeout"
    if float(score) < float(params["low_score_threshold"]):
        return STATUS_LOW, "score_below_threshold"
    return STATUS_OK, ""


def record_core(rec: RawRecord) -> dict[str, Any]:
    """输出内容哈希覆盖的确定性字段（排除哈希自身，避免循环）。"""
    return {
        "sample_id": rec.sample_id,
        "system_id": rec.system_id,
        "raw_output": rec.raw_output,
        "score": rec.score,
        "duration_ms": rec.duration_ms,
        "status": rec.status,
        "detail": rec.detail,
    }


def record_core_digest(rec: RawRecord) -> str:
    return sha256_hex(canonical_bytes(record_core(rec)))


def compute_raw_output(sample: Sample, system: SystemConfig, env_fp: str,
                       seed: int, params: Mapping[str, Any]) -> RawRecord:
    """对一条样本做确定性系统计算，返回一条原始输出记录。

    抖动由 ``seed|system_id|sample_id|env_fp`` 的 SHA-256 派生，故固定种子、
    同一评估集、同一环境下逐条可复算；异常/超时样本如实记录为无有效输出。
    """
    jitter = stable_unit_float(
        f"{seed}|{system.system_id}|{sample.sample_id}|{env_fp}"
    )
    if sample.trigger in (TRIGGER_ERROR, TRIGGER_TIMEOUT):
        raw: float | None = None
        score = 0.0
        status, detail = classify_status(sample.trigger, score, params)
    else:
        lin = linear_combination(sample.features, system.weights, system.bias)
        base = sigmoid(lin)
        perturbed = clip(
            base + float(params["jitter_scale"]) * (jitter - 0.5), 0.0, 1.0
        )
        raw = round_fixed(perturbed, FLOAT_DIGITS)
        score = round_fixed(score_of(raw, sample.expected), FLOAT_DIGITS)
        status, detail = classify_status(TRIGGER_NONE, score, params)
    duration = deterministic_cost_ms(sample, system, params, jitter)
    rec = RawRecord(
        sample_id=sample.sample_id,
        system_id=system.system_id,
        raw_output=raw,
        score=score,
        duration_ms=duration,
        status=status,
        detail=detail,
    )
    rec.output_sha256 = record_core_digest(rec)
    return rec


def aggregate_status_counts(records: Sequence[RawRecord]) -> dict[str, int]:
    counts = {name: 0 for name in STATUSES}
    for rec in records:
        if rec.status in counts:
            counts[rec.status] += 1
        else:
            counts[rec.status] = counts.get(rec.status, 0) + 1
    return counts


def run_system(samples: Sequence[Sample], system: SystemConfig,
               env: EnvironmentConfig, seed: int, params: Mapping[str, Any],
               runtime: Mapping[str, str] | None = None) -> RunSession:
    """跑一套系统：本次运行独立重算评估集/环境指纹，逐条计算全部样本。

    ``runtime=None`` 时本次运行自行采集真实运行时；两次运行各自采集，随后
    由 ``verify_common_basis`` 比对，构成「同评估集同环境」的真实校验。
    """
    if runtime is None:
        runtime = collect_runtime()
    local_eval_fp = eval_set_fingerprint(samples)
    local_env_fp = environment_fingerprint(env)
    records = [
        compute_raw_output(sample, system, local_env_fp, seed, params)
        for sample in samples
    ]
    canonical = canonical_bytes([r.to_dict() for r in records])
    return RunSession(
        system_id=system.system_id,
        eval_fingerprint=local_eval_fp,
        env_fingerprint=local_env_fp,
        python_version=str(runtime.get("python_version", "")),
        platform=str(runtime.get("platform", "")),
        records=records,
        status_counts=aggregate_status_counts(records),
        canonical_sha256=sha256_hex(canonical),
    )


# ---------------------------------------------------------------------------
# 6. 校验函数（守恒 / 未修饰 / 同环境 / 确定性 / 近重复）
# ---------------------------------------------------------------------------


def verify_conservation(samples: Sequence[Sample],
                        session: RunSession) -> tuple[bool, str]:
    """「输入样本数 = 输出记录数」守恒，且每条样本 ID 都有且仅有一条输出。"""
    input_ids = [s.sample_id for s in samples]
    output_ids = [r.sample_id for r in session.records]
    count_ok = len(input_ids) == len(output_ids)
    same_order = input_ids == output_ids
    ok = bool(count_ok and same_order and len(set(output_ids)) == len(output_ids))
    detail = (f"输入 {len(input_ids)} 条 / 输出 {len(output_ids)} 条，"
              f"ID 顺序一致={same_order}")
    return ok, detail


def verify_no_tamper(samples: Sequence[Sample], session: RunSession,
                     system: SystemConfig, env_fp: str, seed: int,
                     params: Mapping[str, Any]) -> tuple[bool, str]:
    """用系统函数对每条落盘记录直接重算，证明原始输出未被改写修饰。

    对每条记录，用与落盘时完全相同的系统配置、环境指纹、种子、参数重新调用
    ``compute_raw_output``，逐字段比对；任何丢弃或改写都会在此被检出。
    """
    sample_map = {s.sample_id: s for s in samples}
    checked = 0
    for rec in session.records:
        sample = sample_map.get(rec.sample_id)
        if sample is None:
            return False, f"记录 {rec.sample_id} 在评估集中无对应样本"
        fresh = compute_raw_output(sample, system, env_fp, seed, params)
        if (fresh.to_dict()["raw_output"] != rec.raw_output
                or fresh.to_dict()["score"] != rec.score
                or fresh.to_dict()["duration_ms"] != rec.duration_ms
                or fresh.status != rec.status
                or fresh.detail != rec.detail
                or fresh.output_sha256 != rec.output_sha256):
            return False, f"记录 {rec.sample_id} 与系统直接计算值不符"
        checked += 1
    return True, f"逐条直接重算比对 {checked} 条，全部一致"


def verify_common_basis(session_a: RunSession,
                        session_b: RunSession) -> ComparisonVerdict:
    """两次运行是否读取了同一评估集与同一环境：逐项指纹比对。"""
    eval_match = session_a.eval_fingerprint == session_b.eval_fingerprint
    env_match = session_a.env_fingerprint == session_b.env_fingerprint
    python_match = session_a.python_version == session_b.python_version
    platform_match = session_a.platform == session_b.platform
    all_ok = eval_match and env_match and python_match and platform_match
    reasons: list[str] = []
    if not eval_match:
        reasons.append("评估集指纹不一致")
    if not env_match:
        reasons.append("环境配置指纹不一致")
    if not python_match:
        reasons.append("Python 版本不一致")
    if not platform_match:
        reasons.append("运行平台不一致")
    return ComparisonVerdict(
        eval_match=eval_match,
        env_match=env_match,
        python_match=python_match,
        platform_match=platform_match,
        blocked=not all_ok,
        reason="; ".join(reasons) if reasons else "同评估集同环境，校验通过",
    )


def verify_determinism(samples: Sequence[Sample], system: SystemConfig,
                       env: EnvironmentConfig, seed: int,
                       params: Mapping[str, Any],
                       runtime: Mapping[str, str]) -> dict[str, Any]:
    """同一系统两次独立运行的原始输出记录必须字节级一致。"""
    first = run_system(samples, system, env, seed, params, runtime)
    second = run_system(samples, system, env, seed, params, runtime)
    b1 = canonical_bytes([r.to_dict() for r in first.records])
    b2 = canonical_bytes([r.to_dict() for r in second.records])
    return {
        "identical": bool(b1 == b2),
        "first_sha256": sha256_hex(b1),
        "second_sha256": sha256_hex(b2),
        "record_count": first.record_count,
        "system_id": system.system_id,
    }


def detect_near_duplicate_ids(samples: Sequence[Sample],
                              max_distance: int = 1) -> list[tuple[str, str, int]]:
    """用编辑距离做样本 ID 近重复检测（信息性，不修改/丢弃任何样本）。"""
    ids = [s.sample_id for s in samples]
    found: list[tuple[str, str, int]] = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            distance = levenshtein(ids[i], ids[j])
            if distance <= max_distance:
                found.append((ids[i], ids[j], distance))
    return found


# ---------------------------------------------------------------------------
# 7. 多格式渲染（JSON / JSONL / CSV / Markdown / TXT 全部由真实数据生成）
# ---------------------------------------------------------------------------


def _json_bytes(obj: Any, *, pretty: bool = True) -> bytes:
    return io.dumps_json(obj, pretty=pretty).encode("utf-8")


def render_jsonl_bytes(records: Iterable[Mapping[str, Any]]) -> bytes:
    lines = [io.dumps_json(dict(rec), pretty=False).rstrip("\n")
             for rec in records]
    return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")


def csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if isinstance(value, (dict, list, tuple, set)):
        return io.dumps_json(value, pretty=False)
    return value


def render_csv_bytes(rows: Sequence[Mapping[str, Any]],
                     fieldnames: Sequence[str]) -> bytes:
    buf = _StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(fieldnames),
                            extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: csv_cell(row.get(k)) for k in fieldnames})
    return buf.getvalue().encode("utf-8")


def raw_record_rows(sessions: Sequence[RunSession]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for session in sessions:
        for rec in session.records:
            rows.append(rec.to_dict())
    return rows


def build_report_data(sessions: Sequence[RunSession], metadata: RunMetadata,
                      verdict: ComparisonVerdict,
                      determinism: Mapping[str, Mapping[str, Any]],
                      conservation: Mapping[str, Mapping[str, Any]],
                      tamper: Mapping[str, Mapping[str, Any]],
                      eval_fp: str, env_fp: str, source_sha: str,
                      params: Mapping[str, Any], seed: int,
                      index_obj: Mapping[str, Any],
                      upstream: Mapping[str, Any]) -> dict[str, Any]:
    """把真实运行对象聚合成渲染上下文；不含任何结论性文字。"""
    systems_view = []
    for session in sessions:
        systems_view.append({
            "system_id": session.system_id,
            "eval_fingerprint": session.eval_fingerprint,
            "env_fingerprint": session.env_fingerprint,
            "record_count": session.record_count,
            "failure_count": session.failure_count,
            "status_counts": dict(session.status_counts),
            "canonical_sha256": session.canonical_sha256,
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "seed": seed,
        "eval_set_sha256": eval_fp,
        "env_fingerprint": env_fp,
        "source_sha256": source_sha,
        "systems": systems_view,
        "verdict": verdict.to_dict(),
        "determinism": {k: dict(v) for k, v in determinism.items()},
        "conservation": {k: dict(v) for k, v in conservation.items()},
        "tamper": {k: dict(v) for k, v in tamper.items()},
        "metadata": metadata.to_dict(),
        "index": dict(index_obj),
        "upstream": dict(upstream),
        "parameters": dict(params),
    }


def build_raw_outputs_obj(sessions: Sequence[RunSession],
                          data: Mapping[str, Any]) -> dict[str, Any]:
    """结构化原始输出 JSON：逐条记录 + 内容哈希 + 守恒/未修饰校验结果。"""
    rows = raw_record_rows(sessions)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "record_count": len(rows),
        "systems": [s.system_id for s in sessions],
        "content_sha256": canonical_sha256(rows),
        "conservation": data["conservation"],
        "tamper": data["tamper"],
        "verdict": data["verdict"],
        "records": rows,
    }


def build_environment_obj(env: EnvironmentConfig,
                          runtime: Mapping[str, str]) -> dict[str, Any]:
    """环境快照：固定声明 + 真实运行时 + 两者指纹。"""
    return {
        "declared_environment": env.to_dict(),
        "runtime_snapshot": dict(runtime),
        "env_config_fingerprint": environment_fingerprint(env),
    }


def build_run_metadata_obj(metadata: RunMetadata,
                           data: Mapping[str, Any]) -> dict[str, Any]:
    obj = metadata.to_dict()
    obj["step"] = STEP_NUM
    obj["slug"] = SLUG
    obj["eval_set_name"] = str(data.get("eval_set_name", ""))
    obj["status_counts_by_system"] = {
        item["system_id"]: item["status_counts"]
        for item in data["systems"]
    }
    obj["failure_counts_by_system"] = {
        item["system_id"]: item["failure_count"]
        for item in data["systems"]
    }
    return obj


def build_determinism_obj(data: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "eval_set_sha256": data["eval_set_sha256"],
        "env_fingerprint": data["env_fingerprint"],
        "common_basis": data["verdict"],
        "determinism": data["determinism"],
        "conservation": data["conservation"],
        "no_tamper": data["tamper"],
        "note": "确定性字节一致仅针对原始输出记录；含时间戳的元数据不参与比对",
    }


def render_markdown_report(data: Mapping[str, Any]) -> str:
    """README.md：由真实运行数据渲染，回写验收标准与全部可复核指纹。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · {SLUG} · 试点运行原始输出")
    lines.append("")
    lines.append("> 本目录为**目录型主产物**：两次系统运行的**原始输出**逐条落盘，")
    lines.append("> 不筛选、不修饰、不丢弃任何样本。自检产物不是科研结论。")
    lines.append("")
    lines.append(f"- 验收标准（来自 steps_data.py）：`{data['spec_acceptance']}`")
    lines.append(f"- 数据来源：selftest=`SYNTHETIC_SELFTEST` / real=`RESEARCHER_INPUT`")
    lines.append(f"- 固定种子：`{data['seed']}`")
    lines.append(f"- 评估集 SHA-256：`{data['eval_set_sha256']}`")
    lines.append(f"- 环境配置指纹：`{data['env_fingerprint']}`")
    lines.append(f"- 源码 SHA-256：`{data['source_sha256']}`")
    lines.append("")
    lines.append("## 1. 同评估集同环境校验")
    lines.append("")
    verdict = data["verdict"]
    lines.append(io.markdown_table(
        ["校验项", "结果"],
        [["评估集指纹一致", str(verdict["eval_match"])],
         ["环境配置指纹一致", str(verdict["env_match"])],
         ["Python 版本一致", str(verdict["python_match"])],
         ["运行平台一致", str(verdict["platform_match"])],
         ["是否拦截", str(verdict["blocked"])],
         ["说明", verdict["reason"]]],
    ))
    lines.append("## 2. 两系统运行概览")
    lines.append("")
    lines.append(io.markdown_table(
        ["系统", "输出记录数", "失败/非正常样本数", "状态分布", "记录哈希"],
        [[item["system_id"], item["record_count"], item["failure_count"],
          io.dumps_json(item["status_counts"], pretty=False),
          item["canonical_sha256"]]
         for item in data["systems"]],
    ))
    lines.append("## 3. 原始输出守恒与未修饰证明")
    lines.append("")
    cons_rows = []
    for sid, cons in data["conservation"].items():
        cons_rows.append([sid, str(cons["ok"]), cons["input_count"],
                          cons["output_count"], cons["detail"]])
    lines.append(io.markdown_table(
        ["系统", "守恒通过", "输入样本数", "输出记录数", "依据"], cons_rows))
    lines.append("")
    tamp_rows = []
    for sid, tamp in data["tamper"].items():
        tamp_rows.append([sid, str(tamp["ok"]), tamp["checked"], tamp["detail"]])
    lines.append(io.markdown_table(
        ["系统", "未修饰通过", "直接重算条数", "依据"], tamp_rows))
    lines.append("")
    lines.append("## 4. 两次运行确定性字节一致校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["系统", "字节一致", "首次 SHA-256", "重跑 SHA-256", "记录数"],
        [[sid, str(det["identical"]), det["first_sha256"],
          det["second_sha256"], det["record_count"]]
         for sid, det in data["determinism"].items()],
    ))
    lines.append("## 5. 运行元数据")
    lines.append("")
    meta = data["metadata"]
    lines.append(io.markdown_table(
        ["字段", "值"],
        [[k, meta.get(k, "")] for k in METADATA_REQUIRED_FIELDS],
    ))
    lines.append("## 6. 目录产物清单（_index.json 含每文件 SHA-256）")
    lines.append("")
    idx = data["index"]
    lines.append(f"- 目录内真实文件数：`{idx.get('file_count', len(DIR_FILES))}`")
    lines.append("- 逐文件 SHA-256 清单见同目录 `_index.json`（写入阶段生成），")
    lines.append("  覆盖：" + "、".join(f"`{name}`" for name in DIR_FILES) + "。")
    lines.append("")
    lines.append("## 7. 多格式输出")
    lines.append("")
    lines.append("- `raw_outputs.jsonl`：原始输出逐条 JSONL（每行一条记录）")
    lines.append("- `raw_outputs.csv`：原始输出逐条 CSV")
    lines.append("- `raw_outputs.json`：结构化原始输出 + content_sha256")
    lines.append("- `run_metadata.json` / `environment.json`：运行元数据与环境快照")
    lines.append("- `determinism_report.json`：确定性/守恒/未修饰/同环境校验明细")
    lines.append("- `README.md` / `report.txt`：人读报告")
    lines.append("- `_index.json`：目录内每个文件的 SHA-256 清单")
    lines.append("")
    lines.append("说明：低分、异常（error）、超时（timeout）样本全部逐条保留，")
    lines.append("失败样本显式计数；程序不对两系统输出下任何优劣判断。")
    lines.append("")
    return "\n".join(lines)


def render_text_report(data: Mapping[str, Any]) -> str:
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append(f"STEP {STEP_NUM:03d} {SLUG} - PILOT RUN RAW OUTPUTS")
    lines.append("=" * 72)
    lines.append(f"spec_acceptance : {data['spec_acceptance']}")
    lines.append(f"seed            : {data['seed']}")
    lines.append(f"eval_set_sha256 : {data['eval_set_sha256']}")
    lines.append(f"env_fingerprint : {data['env_fingerprint']}")
    lines.append(f"source_sha256   : {data['source_sha256']}")
    verdict = data["verdict"]
    lines.append(f"common_basis    : blocked={verdict['blocked']} "
                 f"({verdict['reason']})")
    lines.append("-" * 72)
    for item in data["systems"]:
        lines.append(
            f"[{item['system_id']}] records={item['record_count']} "
            f"failures={item['failure_count']} "
            f"counts={io.dumps_json(item['status_counts'], pretty=False)}"
        )
    lines.append("-" * 72)
    for sid, cons in data["conservation"].items():
        lines.append(f"conservation[{sid}] : ok={cons['ok']} "
                     f"{cons['input_count']} -> {cons['output_count']}")
    for sid, tamp in data["tamper"].items():
        lines.append(f"no_tamper[{sid}]    : ok={tamp['ok']} "
                     f"checked={tamp['checked']}")
    for sid, det in data["determinism"].items():
        lines.append(f"determinism[{sid}]  : identical={det['identical']} "
                     f"{det['first_sha256']}")
    lines.append("=" * 72)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 8. 目录型产物写入（≥2 个真实文件 + _index.json 含 SHA-256）
# ---------------------------------------------------------------------------


class _MemStore:
    """内存字节仓库：供 self_test 验证 write_bytes 接口与 _index.json 一致性。

    与 ArtifactStore 具备相同的 ``write_bytes(rel, payload)`` 接口，但内容
    留存在字典中，不触碰外部文件，保证自测独立、确定性。
    """

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def write_bytes(self, rel: str, payload: bytes) -> str:
        self.data[str(rel)] = bytes(payload)
        return str(rel)


def build_dir_payloads(sessions: Sequence[RunSession],
                       metadata: RunMetadata,
                       data: Mapping[str, Any],
                       env: EnvironmentConfig,
                       runtime: Mapping[str, str]) -> dict[str, bytes]:
    """生成目录型主产物内 8 个真实文件的字节内容（确定性）。"""
    payloads: dict[str, bytes] = {}
    prefix = ARTIFACT_DIR + "/"
    rows = raw_record_rows(sessions)
    env_obj = build_environment_obj(env, runtime)
    env_bytes = _json_bytes(env_obj)
    env_sha = sha256_hex(env_bytes)
    metadata.env_snapshot_sha256 = env_sha
    metadata.env_snapshot_ref = prefix + BUNDLE_ENVIRONMENT
    # 报告上下文里的元数据需带上刚算出的环境快照哈希；其余字段沿用真实运行值。
    view = dict(data)
    view["metadata"] = metadata.to_dict()
    payloads[prefix + BUNDLE_RAW_JSONL] = render_jsonl_bytes(rows)
    payloads[prefix + BUNDLE_RAW_CSV] = render_csv_bytes(rows, CSV_FIELDS)
    payloads[prefix + BUNDLE_RAW_JSON] = _json_bytes(
        build_raw_outputs_obj(sessions, view))
    payloads[prefix + BUNDLE_METADATA] = _json_bytes(
        build_run_metadata_obj(metadata, view))
    payloads[prefix + BUNDLE_ENVIRONMENT] = env_bytes
    payloads[prefix + BUNDLE_DETERMINISM] = _json_bytes(
        build_determinism_obj(view))
    payloads[prefix + BUNDLE_README] = render_markdown_report(
        view).encode("utf-8")
    payloads[prefix + BUNDLE_REPORT_TXT] = render_text_report(
        view).encode("utf-8")
    return payloads


def assemble_index_bytes(dir_payloads: Mapping[str, bytes],
                         dir_name: str) -> bytes:
    """由目录内真实字节生成 _index.json（含每个文件 SHA-256）。"""
    files = []
    for rel in sorted(dir_payloads.keys()):
        payload = dir_payloads[rel]
        name = rel[len(dir_name) + 1:] if rel.startswith(dir_name + "/") else rel
        files.append({
            "name": name,
            "path": rel,
            "sha256": sha256_hex(payload),
            "size_bytes": len(payload),
        })
    index_obj = {
        "artifact_dir": dir_name,
        "file_count": len(files),
        "hash_algorithm": "sha256",
        "files": files,
    }
    return _json_bytes(index_obj)


def write_run_bundle(store: Any, dir_payloads: Mapping[str, bytes],
                     root_payloads: Mapping[str, bytes],
                     dir_name: str) -> tuple[list[str], dict[str, Any]]:
    """写目录型主产物（含 _index.json）与根级辅助产物，返回相对路径清单。"""
    written: list[str] = []
    for rel in sorted(dir_payloads.keys()):
        store.write_bytes(rel, dir_payloads[rel])
        written.append(rel)
    index_bytes = assemble_index_bytes(dir_payloads, dir_name)
    index_rel = dir_name + "/" + ARTIFACT_INDEX
    store.write_bytes(index_rel, index_bytes)
    written.append(index_rel)
    for rel in sorted(root_payloads.keys()):
        store.write_bytes(rel, root_payloads[rel])
        written.append(rel)
    index_obj = json.loads(index_bytes.decode("utf-8"))
    return written, index_obj


# ---------------------------------------------------------------------------
# 9. 确定性内嵌自测（≥40 用例，含已知参考值断言）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    # 用例值需要可 JSON 序列化（会落盘到 052_self_test.json）；字节统一转十六进制。
    if isinstance(actual, bytes):
        actual = actual.hex()
    if isinstance(expected, bytes):
        expected = expected.hex()
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # ---- 局部构造：合成测试数据仅存在于 self_test 函数体内 ----
    def mk_samples():
        rows = [
            ("T001", [0.1, 0.2, 0.3], 0.35, "typical", TRIGGER_NONE),
            ("T002", [0.9, 0.8, 0.7], 0.80, "typical", TRIGGER_NONE),
            ("T003", [0.5, 0.5, 0.5], 0.99, "boundary", TRIGGER_NONE),
            ("T004", [0.4, 0.4, 0.4], 0.50, "error", TRIGGER_ERROR),
            ("T005", [0.3, 0.3, 0.3], 0.50, "timeout", TRIGGER_TIMEOUT),
            ("T006", [0.95, 0.05, 0.95], 0.02, "boundary", TRIGGER_NONE),
        ]
        return [Sample(sid, list(f), exp, tag, trig)
                for sid, f, exp, tag, trig in rows]

    def mk_systems():
        return {
            "baseline": SystemConfig("baseline", [0.5, 0.3, 0.2], 0.0, 1.0),
            "improved": SystemConfig("improved", [0.2, 0.3, 0.5], 0.1, 1.25),
        }

    def mk_env(seed=20261115):
        return EnvironmentConfig("3.13.12", "win32", "Windows-10",
                                 "AMD64", "self-test environment", seed)

    def mk_params():
        return dict(DEFAULT_PARAMS)

    def mk_runtime():
        return {"python_version": "3.13.12", "platform": "win32-test",
                "machine": "AMD64"}

    class CfgStub:
        def __init__(self, values):
            self.values = dict(values)
            self.seed = 20261115

        def config_value(self, key, default=None):
            return self.values.get(key, default)

    samples = mk_samples()
    systems = mk_systems()
    env = mk_env()
    params = mk_params()
    runtime = mk_runtime()
    eval_fp = eval_set_fingerprint(samples)
    env_fp = environment_fingerprint(env)

    # ---- 规格与常量 ----
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("spec_acceptance_contains_metadata",
                       "运行元数据" in spec_of(STEP_NUM).acceptance, True))
    cases.append(_case("statuses_tuple_size", len(STATUSES), 4))
    cases.append(_case("dir_files_min_two", len(DIR_FILES) >= 2, True))
    cases.append(_case("csv_fields_complete",
                       all(k in CSV_FIELDS for k in
                           ("sample_id", "raw_output", "status", "output_sha256")),
                       True))

    # ---- 已知参考值：SHA-256 / 编辑距离 / 正态分位数 / sigmoid ----
    cases.append(_case("sha256_empty", sha256_hex(b""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc", sha256_hex(b"abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_text_matches", sha256_text("abc"),
                       sha256_hex(b"abc")))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_symmetric",
                       levenshtein("MARTHA", "MARHTA"),
                       levenshtein("MARHTA", "MARTHA")))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("normal_cdf_1p96", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_neg", normal_cdf(-1.96), 0.0249979,
                       tolerance=1e-6))
    cases.append(_case("sigmoid_zero", sigmoid(0.0), 0.5))
    cases.append(_case("sigmoid_bounded",
                       all(0.0 < sigmoid(x) < 1.0
                           for x in (-10, -1, 0, 1, 10)), True))
    cases.append(_case("sigmoid_large_positive_stable",
                       sigmoid(1000.0), 1.0))

    # ---- 文本规范化与稳定哈希 ----
    cases.append(_case("normalize_text_case_punct",
                       normalize_text(" A, Study: of X! "), "a study of x"))
    cases.append(_case("tokenize_basic", tokenize("Alpha, beta! Beta"),
                       ["alpha", "beta", "beta"]))
    cases.append(_case("fnv1a_deterministic",
                       fnv1a_64("S001"), fnv1a_64("S001")))
    cases.append(_case("fnv1a_differs",
                       fnv1a_64("S001") != fnv1a_64("S002"), True))
    cases.append(_case("stable_unit_range",
                       0.0 <= stable_unit_float("k") < 1.0, True))
    cases.append(_case("stable_unit_deterministic",
                       stable_unit_float("seed|sys|sid|env"),
                       stable_unit_float("seed|sys|sid|env")))
    cases.append(_case("stable_unit_seed_changes",
                       stable_unit_float("a|k") != stable_unit_float("b|k"),
                       True))

    # ---- 确定性序列化 ----
    obj_a = {"b": 2, "a": 1, "nested": {"y": 2, "x": 1}}
    obj_b = {"nested": {"x": 1, "y": 2}, "a": 1, "b": 2}
    cases.append(_case("canonical_key_order_independent",
                       canonical_bytes(obj_a), canonical_bytes(obj_b)))
    cases.append(_case("canonical_change_detected",
                       canonical_sha256({"x": 1}) != canonical_sha256({"x": 2}),
                       True))
    cases.append(_case("hex64_valid", HEX64_RE.match(eval_fp) is not None, True))
    cases.append(_case("hex64_reject_short",
                       HEX64_RE.match("abc") is not None, False))

    # ---- 指纹 ----
    cases.append(_case("eval_fingerprint_stable",
                       eval_set_fingerprint(samples), eval_fp))
    shifted = list(reversed(samples))
    cases.append(_case("eval_fingerprint_order_sensitive",
                       eval_set_fingerprint(shifted) != eval_fp, True))
    mod_sample = Sample("T001", [0.1, 0.2, 0.9], 0.35, "typical", TRIGGER_NONE)
    cases.append(_case("eval_fingerprint_content_sensitive",
                       eval_set_fingerprint([mod_sample] + samples[1:]) != eval_fp,
                       True))
    cases.append(_case("env_fingerprint_stable",
                       environment_fingerprint(env), env_fp))
    cases.append(_case("env_fingerprint_seed_sensitive",
                       environment_fingerprint(mk_env(999)) != env_fp, True))
    cases.append(_case("system_fingerprint_stable",
                       system_config_fingerprint(systems["baseline"]),
                       canonical_sha256(systems["baseline"].to_dict())))

    # ---- 数值内核 ----
    cases.append(_case("linear_combination_known",
                       linear_combination([1.0, 2.0, 3.0],
                                         [0.5, 0.25, 0.0], 0.1),
                       1.1, tolerance=1e-12))
    cases.append(_case("linear_combination_zip_short",
                       linear_combination([1.0, 2.0], [1.0], 0.0), 1.0))
    cases.append(_case("score_perfect", round_fixed(score_of(0.5, 0.5)), 1.0))
    cases.append(_case("score_clipped", round_fixed(score_of(0.0, 1.0)), 0.0))
    cases.append(_case("score_none_expected", score_of(0.5, None), 0.0))
    cases.append(_case("clip_lower", clip(-3.0, 0.0, 1.0), 0.0))
    cases.append(_case("clip_upper", clip(3.0, 0.0, 1.0), 1.0))
    cases.append(_case("round_fixed_stable",
                       round_fixed(0.123456789123456),
                       round_fixed(0.123456789123456)))

    # ---- 状态分类 ----
    cases.append(_case("classify_error",
                       classify_status(TRIGGER_ERROR, 0.0, params)[0],
                       STATUS_ERROR))
    cases.append(_case("classify_timeout",
                       classify_status(TRIGGER_TIMEOUT, 0.0, params)[0],
                       STATUS_FAILURE))
    cases.append(_case("classify_low",
                       classify_status(TRIGGER_NONE, 0.2, params)[0],
                       STATUS_LOW))
    cases.append(_case("classify_ok",
                       classify_status(TRIGGER_NONE, 0.9, params)[0],
                       STATUS_OK))

    # ---- 单条确定性计算 ----
    r1 = compute_raw_output(samples[0], systems["baseline"], env_fp, 20261115,
                            params)
    r2 = compute_raw_output(samples[0], systems["baseline"], env_fp, 20261115,
                            params)
    cases.append(_case("compute_deterministic", r1.to_dict(), r2.to_dict()))
    r_other_sys = compute_raw_output(samples[0], systems["improved"], env_fp,
                                     20261115, params)
    cases.append(_case("compute_system_sensitive",
                       r1.raw_output != r_other_sys.raw_output, True))
    r_other_seed = compute_raw_output(samples[0], systems["baseline"], env_fp,
                                      777, params)
    cases.append(_case("compute_seed_used",
                       r1.raw_output != r_other_seed.raw_output, True))
    r_other_env = compute_raw_output(samples[0], systems["baseline"],
                                     "different_env_fp", 20261115, params)
    cases.append(_case("compute_env_sensitive",
                       r1.raw_output != r_other_env.raw_output, True))
    cases.append(_case("compute_digest_hex64",
                       HEX64_RE.match(r1.output_sha256) is not None, True))
    cases.append(_case("compute_status_valid", r1.status in STATUSES, True))
    err_rec = compute_raw_output(samples[3], systems["baseline"], env_fp,
                                 20261115, params)
    cases.append(_case("error_sample_no_output", err_rec.raw_output, None))
    cases.append(_case("error_sample_status", err_rec.status, STATUS_ERROR))
    cases.append(_case("error_sample_still_recorded",
                       err_rec.sample_id, "T004"))
    tmo_rec = compute_raw_output(samples[4], systems["baseline"], env_fp,
                                 20261115, params)
    cases.append(_case("timeout_sample_status", tmo_rec.status, STATUS_FAILURE))
    cases.append(_case("cost_model_deterministic",
                       deterministic_cost_ms(samples[0], systems["baseline"],
                                             params, 0.5),
                       deterministic_cost_ms(samples[0], systems["baseline"],
                                             params, 0.5)))
    cases.append(_case("cost_model_nonnegative",
                       deterministic_cost_ms(samples[0], systems["baseline"],
                                             params, 0.1) >= 0.0, True))

    # ---- 运行、守恒、未修饰、同环境、确定性 ----
    sess_base = run_system(samples, systems["baseline"], env, 20261115,
                           params, runtime)
    sess_impr = run_system(samples, systems["improved"], env, 20261115,
                           params, runtime)
    cases.append(_case("run_all_samples", sess_base.record_count,
                       len(samples)))
    cases.append(_case("run_contains_failure_samples",
                       sess_base.failure_count > 0, True))
    cases.append(_case("run_status_counts_complete",
                       sum(sess_base.status_counts.values()),
                       sess_base.record_count))
    cons_ok, _ = verify_conservation(samples, sess_base)
    cases.append(_case("conservation_ok", cons_ok, True))
    dropped = RunSession.from_dict(sess_base.to_dict())
    dropped.records = dropped.records[:-1]
    cons_bad, _ = verify_conservation(samples, dropped)
    cases.append(_case("conservation_detects_drop", cons_bad, False))
    tamp_ok, _ = verify_no_tamper(samples, sess_base, systems["baseline"],
                                  env_fp, 20261115, params)
    cases.append(_case("no_tamper_ok", tamp_ok, True))
    tampered = RunSession.from_dict(sess_base.to_dict())
    tampered.records[0].raw_output = 0.999999
    tamp_bad, _ = verify_no_tamper(samples, tampered, systems["baseline"],
                                   env_fp, 20261115, params)
    cases.append(_case("no_tamper_detects_modification", tamp_bad, False))
    verdict = verify_common_basis(sess_base, sess_impr)
    cases.append(_case("common_basis_ok", verdict.ok, True))
    cases.append(_case("common_basis_not_blocked", verdict.blocked, False))
    other_samples = mk_samples()[:-1]
    sess_eval_diff = run_system(other_samples, systems["baseline"], env,
                                20261115, params, runtime)
    v_eval = verify_common_basis(sess_base, sess_eval_diff)
    cases.append(_case("common_basis_blocks_eval_mismatch",
                       v_eval.blocked and not v_eval.eval_match, True))
    sess_env_diff = run_system(samples, systems["baseline"], mk_env(999),
                               20261115, params, runtime)
    v_env = verify_common_basis(sess_base, sess_env_diff)
    cases.append(_case("common_basis_blocks_env_mismatch",
                       v_env.blocked and not v_env.env_match, True))
    runtime_diff = dict(runtime)
    runtime_diff["python_version"] = "3.9.0"
    sess_py_diff = run_system(samples, systems["baseline"], env, 20261115,
                              params, runtime_diff)
    v_py = verify_common_basis(sess_base, sess_py_diff)
    cases.append(_case("common_basis_blocks_python_mismatch",
                       v_py.blocked and not v_py.python_match, True))
    det = verify_determinism(samples, systems["baseline"], env, 20261115,
                             params, runtime)
    cases.append(_case("determinism_identical", det["identical"], True))
    cases.append(_case("determinism_sha_equal",
                       det["first_sha256"], det["second_sha256"]))
    cases.append(_case("determinism_sha_hex64",
                       HEX64_RE.match(det["first_sha256"]) is not None, True))
    recs = [r.to_dict() for r in sess_base.records]
    tampered_rows = [dict(x) for x in recs]
    tampered_rows[0]["raw_output"] = 0.999999
    cases.append(_case("byte_hash_detects_tamper",
                       canonical_sha256(tampered_rows)
                       != canonical_sha256(recs), True))

    # ---- 近重复检测 ----
    dup = [Sample("X001", [1.0], 0.5), Sample("X002", [1.0], 0.5)]
    cases.append(_case("near_dup_found",
                       len(detect_near_duplicate_ids(dup, 1)), 1))
    far = [Sample("AAAA", [1.0], 0.5), Sample("BBBB", [1.0], 0.5)]
    cases.append(_case("near_dup_none",
                       len(detect_near_duplicate_ids(far, 1)), 0))

    # ---- dataclass JSON 往返一致 ----
    cases.append(_case("roundtrip_sample",
                       Sample.from_dict(samples[0].to_dict()).to_dict(),
                       samples[0].to_dict()))
    cases.append(_case("roundtrip_sample_none_output",
                       Sample("Z", [1.0], None).to_dict(),
                       Sample.from_dict(Sample("Z", [1.0], None).to_dict()).to_dict()))
    cases.append(_case("roundtrip_system",
                       SystemConfig.from_dict(systems["improved"].to_dict()).to_dict(),
                       systems["improved"].to_dict()))
    cases.append(_case("roundtrip_env",
                       EnvironmentConfig.from_dict(env.to_dict()).to_dict(),
                       env.to_dict()))
    cases.append(_case("roundtrip_record",
                       RawRecord.from_dict(r1.to_dict()).to_dict(), r1.to_dict()))
    cases.append(_case("roundtrip_error_record",
                       RawRecord.from_dict(err_rec.to_dict()).to_dict(),
                       err_rec.to_dict()))
    cases.append(_case("roundtrip_session",
                       RunSession.from_dict(sess_base.to_dict()).to_dict(),
                       sess_base.to_dict()))
    meta = RunMetadata("3.13.12", "win32", "AMD64", 20261115, eval_fp,
                       "052_run_outputs/environment.json", "a" * 64,
                       "b" * 64, "2026-01-01T00:00:00+00:00",
                       "2026-01-01T00:00:01+00:00", dict(params))
    cases.append(_case("roundtrip_metadata",
                       RunMetadata.from_dict(meta.to_dict()).to_dict(),
                       meta.to_dict()))
    cases.append(_case("roundtrip_verdict",
                       ComparisonVerdict.from_dict(verdict.to_dict()).to_dict(),
                       verdict.to_dict()))

    # ---- 参数覆盖 ----
    base_params = effective_params(CfgStub({}), {"parameters": {}})
    cases.append(_case("effective_params_default",
                       base_params["jitter_scale"], DEFAULT_JITTER_SCALE))
    over_params = effective_params(
        CfgStub({"pilot_low_score_threshold": 0.9}),
        {"parameters": {"low_score_threshold": 0.3}})
    cases.append(_case("effective_params_config_override",
                       over_params["low_score_threshold"], 0.9))
    cases.append(_case("effective_seed_from_payload",
                       effective_seed(CfgStub({}), {"seed": 123}), 123))
    cases.append(_case("effective_seed_config_override",
                       effective_seed(CfgStub({"pilot_seed": 456}),
                                      {"seed": 123}), 456))

    # ---- 输入 schema 校验 ----
    good_payload = {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "seed": 1,
        "eval_set": {"name": "n", "samples": [
            {"sample_id": "A1", "features": [0.1], "expected": 0.2}]},
        "environment": {"platform": "win32"},
        "systems": [
            {"system_id": "baseline", "weights": [1.0]},
            {"system_id": "improved", "weights": [1.0]},
        ],
    }
    schema_ok = True
    try:
        validate_payload(good_payload)
    except PilotInputSchemaError:
        schema_ok = False
    cases.append(_case("validate_payload_accepts_good", schema_ok, True))
    bad_no_notice = dict(good_payload)
    bad_no_notice["notice"] = "wrong"
    rejected = False
    try:
        validate_payload(bad_no_notice)
    except PilotInputSchemaError:
        rejected = True
    cases.append(_case("validate_payload_rejects_bad_notice", rejected, True))
    bad_dup = json.loads(json.dumps(good_payload))
    bad_dup["eval_set"]["samples"].append(
        {"sample_id": "A1", "features": [0.2], "expected": 0.3})
    rejected2 = False
    try:
        validate_payload(bad_dup)
    except PilotInputSchemaError:
        rejected2 = True
    cases.append(_case("validate_payload_rejects_dup_id", rejected2, True))

    # ---- 多格式渲染（纯内存字节级核验） ----
    rows = raw_record_rows([sess_base, sess_impr])
    jsonl_bytes = render_jsonl_bytes(rows)
    jsonl_lines = [ln for ln in jsonl_bytes.decode("utf-8").splitlines()
                   if ln.strip()]
    cases.append(_case("render_jsonl_line_count", len(jsonl_lines), len(rows)))
    parsed_line = json.loads(jsonl_lines[0])
    cases.append(_case("render_jsonl_parseable",
                       parsed_line["sample_id"], rows[0]["sample_id"]))
    csv_bytes = render_csv_bytes(rows, CSV_FIELDS)
    csv_rows = list(csv.DictReader(_StringIO(csv_bytes.decode("utf-8"))))
    cases.append(_case("render_csv_row_count", len(csv_rows), len(rows)))
    cases.append(_case("render_csv_header",
                       list(csv_rows[0].keys()), list(CSV_FIELDS)))
    json_obj = build_raw_outputs_obj(
        [sess_base, sess_impr],
        {"conservation": {}, "tamper": {}, "verdict": verdict.to_dict()},
    )
    cases.append(_case("render_json_content_hash",
                       canonical_sha256(json_obj["records"]),
                       json_obj["content_sha256"]))
    envs_obj = build_environment_obj(env, runtime)
    cases.append(_case("environment_obj_fingerprint",
                       envs_obj["env_config_fingerprint"], env_fp))

    # ---- 报告渲染 ----
    data = build_report_data(
        [sess_base, sess_impr], meta, verdict,
        {"baseline": det, "improved": det},
        {"baseline": {"ok": True, "input_count": len(samples),
                      "output_count": sess_base.record_count, "detail": "d"},
         "improved": {"ok": True, "input_count": len(samples),
                      "output_count": sess_impr.record_count, "detail": "d"}},
        {"baseline": {"ok": True, "checked": len(samples), "detail": "d"},
         "improved": {"ok": True, "checked": len(samples), "detail": "d"}},
        eval_fp, env_fp, "c" * 64, params, 20261115, {},
        {"upstream_051_available": False},
    )
    md = render_markdown_report(data)
    cases.append(_case("markdown_has_eval_sha", eval_fp in md, True))
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance in md, True))
    cases.append(_case("markdown_has_both_systems",
                       "baseline" in md and "improved" in md, True))
    cases.append(_case("markdown_has_metadata_section",
                       "运行元数据" in md, True))
    txt = render_text_report(data)
    cases.append(_case("text_report_has_eval_sha", eval_fp in txt, True))

    # ---- 目录型产物与 _index.json（用内存仓库做字节级核验） ----
    mem = _MemStore()
    dir_payloads = build_dir_payloads([sess_base, sess_impr], meta, data,
                                      env, runtime)
    cases.append(_case("dir_payload_count", len(dir_payloads), len(DIR_FILES)))
    cases.append(_case("dir_payload_min_two", len(dir_payloads) >= 2, True))
    written, index_obj = write_run_bundle(mem, dir_payloads, {}, ARTIFACT_DIR)
    cases.append(_case("bundle_has_index", ARTIFACT_INDEX in " ".join(written),
                       True))
    cases.append(_case("index_file_count",
                       index_obj["file_count"], len(DIR_FILES)))
    cases.append(_case("index_hash_algorithm",
                       index_obj["hash_algorithm"], "sha256"))
    index_ok = all(
        entry["path"] in mem.data
        and entry["name"] == entry["path"].split("/")[-1]
        for entry in index_obj["files"]
    )
    hash_ok = all(
        HEX64_RE.match(entry["sha256"]) is not None
        and sha256_hex(mem.data[entry["path"]]) == entry["sha256"]
        for entry in index_obj["files"]
    )
    cases.append(_case("index_sha256_matches_bytes", hash_ok, True))
    cases.append(_case("index_paths_present", index_ok, True))
    cases.append(_case("index_jsonl_bytes_match",
                       mem.data["052_run_outputs/" + BUNDLE_RAW_JSONL],
                       render_jsonl_bytes(rows)))
    cases.append(_case("index_csv_bytes_match",
                       mem.data["052_run_outputs/" + BUNDLE_RAW_CSV],
                       render_csv_bytes(rows, CSV_FIELDS)))
    cases.append(_case("source_sha_hex64",
                       HEX64_RE.match(source_file_sha256()) is not None, True))

    return cases


# ---------------------------------------------------------------------------
# 10. 步骤实现
# ---------------------------------------------------------------------------


class Step052(Step):
    """052 pilot_run_outputs：确定性双系统试点运行与原始输出登记。"""

    SPEC_NUM = 52  # 与 steps_data.py 的 num=52 对应（审计按字面量校验）
    requires_human = False
    description = ("基线与改进各跑一遍同一评估集/同一环境，逐条登记原始输出，"
                   "校验守恒、未修饰、确定性字节一致与运行元数据")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.samples: list[Sample] = []
        self.systems: dict[str, SystemConfig] = {}
        self.system_ids: list[str] = []
        self.environment: EnvironmentConfig = EnvironmentConfig()
        self.seed: int = 0
        self.params: dict[str, Any] = {}
        self.eval_fp: str = ""
        self.env_fp: str = ""
        self.loaded: dict[str, Any] = {}
        self.sessions: dict[str, RunSession] = {}
        self.verdict: ComparisonVerdict = ComparisonVerdict()
        self.conservation: dict[str, dict[str, Any]] = {}
        self.tamper: dict[str, dict[str, Any]] = {}
        self.determinism: dict[str, dict[str, Any]] = {}
        self.metadata: RunMetadata = RunMetadata()
        self.runtime: dict[str, str] = {}
        self.upstream_availability: dict[str, Any] = {}
        self.near_duplicates: list[tuple[str, str, int]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.written_rels: list[str] = []
        self.index_obj: dict[str, Any] = {}

    def _load(self) -> None:
        self.loaded = load_pilot_input(self.ctx)
        self.samples = list(self.loaded["samples"])
        self.systems = dict(self.loaded["systems"])
        self.system_ids = list(self.loaded["system_ids"])
        self.environment = self.loaded["environment"]
        self.seed = int(self.loaded["seed"])
        self.params = dict(self.loaded["params"])
        self.upstream_availability = probe_upstreams(self.ctx)
        self.near_duplicates = detect_near_duplicate_ids(self.samples, 1)

    def _run_systems(self) -> None:
        self.runtime = collect_runtime()
        self.eval_fp = eval_set_fingerprint(self.samples)
        self.env_fp = environment_fingerprint(self.environment)
        for sid in self.system_ids:
            system = self.systems[sid]
            self.sessions[sid] = run_system(
                self.samples, system, self.environment, self.seed, self.params
            )
        if len(self.system_ids) < MIN_SYSTEMS:
            raise EnvironmentMismatchError("系统数不足，无法进行同环境校验")
        a = self.sessions[self.system_ids[0]]
        b = self.sessions[self.system_ids[1]]
        self.verdict = verify_common_basis(a, b)
        if self.verdict.blocked:
            raise EnvironmentMismatchError(
                "基线/改进两次运行未读取同一评估集或同一环境，显式拦截："
                + self.verdict.reason
            )
        for session in self.sessions.values():
            if session.eval_fingerprint != self.eval_fp:
                raise EvalSetMismatchError(
                    f"系统 {session.system_id} 运行读取的评估集指纹与登记值不一致"
                )

    def _verify(self) -> None:
        self.runtime = collect_runtime()
        for sid, session in self.sessions.items():
            cons_ok, cons_detail = verify_conservation(self.samples, session)
            self.conservation[sid] = {
                "ok": bool(cons_ok),
                "input_count": len(self.samples),
                "output_count": session.record_count,
                "detail": cons_detail,
            }
            if not cons_ok:
                raise OutputTamperError(
                    f"系统 {sid} 输入样本数与输出记录数不守恒：{cons_detail}"
                )
            tamp_ok, tamp_detail = verify_no_tamper(
                self.samples, session, self.systems[sid],
                session.env_fingerprint, self.seed, self.params
            )
            self.tamper[sid] = {
                "ok": bool(tamp_ok),
                "checked": session.record_count,
                "detail": tamp_detail,
            }
            if not tamp_ok:
                raise OutputTamperError(
                    f"系统 {sid} 原始输出与系统直接计算值不符：{tamp_detail}"
                )
            self.determinism[sid] = verify_determinism(
                self.samples, self.systems[sid], self.environment,
                self.seed, self.params, self.runtime
            )
            if not self.determinism[sid]["identical"]:
                raise DeterminismError(
                    f"系统 {sid} 两次独立运行的原始输出记录字节不一致"
                )

    def _build_metadata(self) -> None:
        self.metadata = RunMetadata(
            python_version=self.runtime.get("python_version", ""),
            platform=self.runtime.get("platform", ""),
            machine=self.runtime.get("machine", ""),
            seed=self.seed,
            eval_set_sha256=self.eval_fp,
            env_snapshot_ref=ARTIFACT_DIR + "/" + BUNDLE_ENVIRONMENT,
            env_snapshot_sha256="",
            source_sha256=source_file_sha256(),
            started_at=io.utc_now_iso(),
            finished_at=io.utc_now_iso(),
            parameters=dict(self.params),
        )

    def _report_data(self) -> dict[str, Any]:
        sessions = [self.sessions[sid] for sid in self.system_ids]
        data = build_report_data(
            sessions, self.metadata, self.verdict,
            self.determinism, self.conservation, self.tamper,
            self.eval_fp, self.env_fp, self.metadata.source_sha256,
            self.params, self.seed, self.index_obj,
            self.upstream_availability,
        )
        data["eval_set_name"] = str(self.loaded.get("eval_set_name", ""))
        return data

    def _write(self) -> list[str]:
        self.selftest_results = self_test()
        sessions = [self.sessions[sid] for sid in self.system_ids]
        data = self._report_data()
        dir_payloads = build_dir_payloads(
            sessions, self.metadata, data, self.environment, self.runtime
        )
        root_payloads = {
            ARTIFACT_SELFTEST: _json_bytes({
                "total": len(self.selftest_results),
                "passed": sum(1 for c in self.selftest_results if c["passed"]),
                "cases": self.selftest_results,
            }),
            ARTIFACT_VERIFICATION: _json_bytes({
                "step": STEP_NUM,
                "spec_acceptance": spec_of(STEP_NUM).acceptance,
                "eval_set_sha256": self.eval_fp,
                "env_fingerprint": self.env_fp,
                "source_sha256": self.metadata.source_sha256,
                "verdict": self.verdict.to_dict(),
                "conservation": self.conservation,
                "tamper": self.tamper,
                "determinism": self.determinism,
                "status_counts": {
                    sid: dict(self.sessions[sid].status_counts)
                    for sid in self.system_ids
                },
                "failure_counts": {
                    sid: self.sessions[sid].failure_count
                    for sid in self.system_ids
                },
                "near_duplicate_ids": len(self.near_duplicates),
                "upstream": dict(self.upstream_availability),
                "data_origin": self.loaded.get("data_origin", ""),
            }),
        }
        self.written_rels, self.index_obj = write_run_bundle(
            self.store, dir_payloads, root_payloads, ARTIFACT_DIR
        )
        return list(self.written_rels)

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", input_name=INPUT_NAME)
        self._load()
        self._run_systems()
        self._verify()
        self._build_metadata()
        written = self._write()
        total_failures = sum(
            self.sessions[sid].failure_count for sid in self.system_ids
        )
        return self.ctx.result(
            artifacts=written,
            metrics={
                "sample_count": len(self.samples),
                "system_ids": list(self.system_ids),
                "records_per_system": len(self.samples),
                "total_output_records": len(self.samples) * len(self.system_ids),
                "failure_samples_explicit_count": total_failures,
                "status_counts": {
                    sid: dict(self.sessions[sid].status_counts)
                    for sid in self.system_ids
                },
                "eval_set_sha256": self.eval_fp,
                "env_fingerprint": self.env_fp,
                "source_sha256": self.metadata.source_sha256,
                "common_basis_blocked": self.verdict.blocked,
                "conservation_all_ok": all(v["ok"]
                                           for v in self.conservation.values()),
                "no_tamper_all_ok": all(v["ok"] for v in self.tamper.values()),
                "determinism_all_identical": all(
                    v["identical"] for v in self.determinism.values()),
                "seed": self.seed,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "dir_file_count": self.index_obj.get("file_count", 0),
                "near_duplicate_ids": len(self.near_duplicates),
                "data_origin": self.loaded.get("data_origin", ""),
                **self.upstream_availability,
            },
            note=("评估集、系统参数、环境配置、种子均来自输入材料；程序只做"
                  "确定性逐条计算、原始输出登记、守恒/未修饰/确定性/同环境校验"
                  "与运行元数据登记，不筛选不修饰不丢弃样本，不下科研结论"),
        )

    def _checks(self) -> list[Check]:
        """把 052 三条验收标准展开为基于产物内容/真实复算的逐条断言。"""
        checks: list[Check] = []
        if not self.sessions:
            return [Check("sessions_built", False, "两次系统运行未构建",
                          BUNDLE_RAW_JSON)]
        prefix = ARTIFACT_DIR + "/"
        jsonl_rel = prefix + BUNDLE_RAW_JSONL
        csv_rel = prefix + BUNDLE_RAW_CSV
        json_rel = prefix + BUNDLE_RAW_JSON
        meta_rel = prefix + BUNDLE_METADATA
        env_rel = prefix + BUNDLE_ENVIRONMENT
        det_rel = prefix + BUNDLE_DETERMINISM
        readme_rel = prefix + BUNDLE_README
        txt_rel = prefix + BUNDLE_REPORT_TXT
        index_rel = prefix + ARTIFACT_INDEX
        sample_count = len(self.samples)
        total_records = sample_count * len(self.system_ids)

        # 读回结构化原始输出，作为后续所有断言的真实产物依据。
        raw_obj: dict[str, Any] = {}
        if self.store.exists(json_rel):
            raw_obj = self.store.read_json(json_rel)
        readback_rows = list(raw_obj.get("records", []))

        # 1-2. 两系统各自「输入样本数 = 输出记录数」守恒
        for sid in self.system_ids:
            session = self.sessions[sid]
            recs = [r for r in readback_rows if r.get("system_id") == sid]
            checks.append(Check(
                f"conservation_{sid}",
                len(recs) == sample_count
                and self.conservation.get(sid, {}).get("ok", False),
                f"系统 {sid}: 输入 {sample_count} / 落盘 {len(recs)} 条",
                json_rel))

        # 3-5. 三种明细格式的行数守恒
        jsonl_count = 0
        if self.store.exists(jsonl_rel):
            jsonl_count = len([ln for ln in
                               self.store.read_text(jsonl_rel).splitlines()
                               if ln.strip()])
        checks.append(Check(
            "jsonl_row_count_matches",
            jsonl_count == total_records,
            f"raw_outputs.jsonl {jsonl_count} 行 / 应 {total_records} 条",
            jsonl_rel))
        csv_count = 0
        if self.store.exists(csv_rel):
            csv_count = len(list(csv.DictReader(
                _StringIO(self.store.read_text(csv_rel)))))
        checks.append(Check(
            "csv_row_count_matches",
            csv_count == total_records,
            f"raw_outputs.csv {csv_count} 行 / 应 {total_records} 条",
            csv_rel))
        checks.append(Check(
            "json_record_count_matches",
            len(readback_rows) == total_records,
            f"raw_outputs.json {len(readback_rows)} 条 / 应 {total_records} 条",
            json_rel))

        # 6-8. 同评估集同环境校验
        checks.append(Check(
            "same_eval_set_fingerprint",
            all(s.eval_fingerprint == self.eval_fp
                for s in self.sessions.values()),
            f"两次运行评估集指纹均等于 {self.eval_fp[:16]}...",
            det_rel))
        checks.append(Check(
            "same_environment_fingerprint",
            all(s.env_fingerprint == self.env_fp
                for s in self.sessions.values()),
            f"两次运行环境指纹均等于 {self.env_fp[:16]}...",
            det_rel))
        checks.append(Check(
            "common_basis_not_blocked",
            self.verdict.ok and not self.verdict.blocked
            and self.verdict.eval_match and self.verdict.env_match,
            f"同评估集同环境校验：{self.verdict.reason}",
            det_rel))

        # 9-10. 两次运行确定性字节一致
        for sid in self.system_ids:
            det = self.determinism.get(sid, {})
            checks.append(Check(
                f"determinism_{sid}_bytes_identical",
                bool(det.get("identical"))
                and det.get("first_sha256") == det.get("second_sha256"),
                f"系统 {sid} 两次运行哈希 {det.get('first_sha256', '')[:16]}...",
                det_rel))

        # 11. 落盘内容哈希 == 直接计算值哈希 == JSONL 读回哈希（证明未修饰）
        direct_hash = canonical_sha256(readback_rows)
        jsonl_hash = ""
        if self.store.exists(jsonl_rel):
            jsonl_rows = []
            for ln in self.store.read_text(jsonl_rel).splitlines():
                if ln.strip():
                    jsonl_rows.append(json.loads(ln))
            jsonl_hash = canonical_sha256(jsonl_rows)
        checks.append(Check(
            "content_hash_matches_direct_computation",
            bool(readback_rows)
            and raw_obj.get("content_sha256") == direct_hash == jsonl_hash,
            "raw_outputs.json / JSONL / 直接重算三处内容哈希一致",
            json_rel))

        # 12-13. 逐条用系统函数直接重算，证明无修饰
        for sid in self.system_ids:
            tamp = self.tamper.get(sid, {})
            checks.append(Check(
                f"no_tamper_{sid}",
                bool(tamp.get("ok")) and tamp.get("checked") == sample_count,
                f"系统 {sid} 直接重算比对 {tamp.get('checked')} 条全部一致",
                json_rel))

        # 14. 失败/低分/异常样本显式计数且仍在记录中
        non_ok = [r for r in readback_rows if r.get("status") != STATUS_OK]
        meta_obj = self.store.read_json(meta_rel) \
            if self.store.exists(meta_rel) else {}
        failure_counts = meta_obj.get("failure_counts_by_system", {})
        checks.append(Check(
            "failure_samples_explicitly_recorded",
            len(non_ok) > 0
            and sum(int(v) for v in failure_counts.values()) == len(non_ok)
            and all(r.get("sample_id") in {s.sample_id for s in self.samples}
                    for r in non_ok),
            f"非正常样本 {len(non_ok)} 条全部逐条保留且显式计数",
            meta_rel))

        # 15. 全部样本 ID 在两系统记录中齐全（无丢弃）
        expected_ids = {s.sample_id for s in self.samples}
        checks.append(Check(
            "all_sample_ids_present",
            all({r.get("sample_id") for r in readback_rows
                 if r.get("system_id") == sid} == expected_ids
                for sid in self.system_ids),
            f"每系统均覆盖全部 {sample_count} 个样本 ID",
            json_rel))

        # 16-17. 运行元数据完整 + 时间戳有序
        md_ok = all(k in meta_obj for k in METADATA_REQUIRED_FIELDS) \
            and HEX64_RE.match(str(meta_obj.get("eval_set_sha256", ""))) \
            is not None \
            and HEX64_RE.match(str(meta_obj.get("source_sha256", ""))) \
            is not None \
            and HEX64_RE.match(str(meta_obj.get("env_snapshot_sha256", ""))) \
            is not None
        checks.append(Check(
            "run_metadata_complete",
            bool(md_ok),
            "元数据含 Python/平台/种子/评估集 SHA/环境快照/源码指纹/时间戳/参数",
            meta_rel))
        started = str(meta_obj.get("started_at", ""))
        finished = str(meta_obj.get("finished_at", ""))
        checks.append(Check(
            "run_metadata_timestamps_ordered",
            bool(started) and bool(finished) and started <= finished,
            f"起 {started} / 止 {finished}",
            meta_rel))

        # 18. 环境快照引用指向真实存在且哈希一致的文件
        env_sha = str(meta_obj.get("env_snapshot_sha256", ""))
        env_ref = str(meta_obj.get("env_snapshot_ref", ""))
        env_ok = bool(env_ref) and self.store.exists(env_rel) \
            and io.sha256_file(self.store.resolve(env_rel)) == env_sha
        checks.append(Check(
            "environment_snapshot_reference_valid",
            bool(env_ok),
            f"环境快照引用 {env_ref} 与落盘文件哈希一致",
            env_rel))

        # 19. 目录型 _index.json 的 SHA-256 校验 + 文件数
        index_obj = self.store.read_json(index_rel) \
            if self.store.exists(index_rel) else {}
        index_ok = bool(index_obj.get("files")) and all(
            HEX64_RE.match(str(e.get("sha256", ""))) is not None
            and self.store.exists(e.get("path", ""))
            and io.sha256_file(self.store.resolve(e.get("path", "")))
            == e.get("sha256")
            for e in index_obj.get("files", [])
        )
        checks.append(Check(
            "dir_index_sha256_valid",
            bool(index_ok) and len(index_obj.get("files", [])) >= 2,
            f"_index.json 校验 {len(index_obj.get('files', []))} 个文件 SHA-256",
            index_rel))

        # 20. 多格式产物齐全且可解析
        formats_ok = all(self.store.exists(rel) for rel in
                         (jsonl_rel, csv_rel, json_rel, readme_rel, txt_rel))
        readme_text = self.store.read_text(readme_rel) \
            if self.store.exists(readme_rel) else ""
        checks.append(Check(
            "multi_format_artifacts_present",
            bool(formats_ok) and self.eval_fp in readme_text
            and spec_of(STEP_NUM).acceptance in readme_text,
            "JSONL/JSON/CSV/Markdown/TXT 齐全，Markdown 回写指纹与验收标准",
            readme_rel))

        # 21. 失败/异常样本的原始输出未被删除或改写
        error_rows = [r for r in readback_rows
                      if r.get("status") in (STATUS_ERROR, STATUS_FAILURE)]
        checks.append(Check(
            "raw_output_unmodified_for_failure_samples",
            len(error_rows) > 0
            and all(r.get("raw_output") is None
                    and HEX64_RE.match(str(r.get("output_sha256", "")))
                    is not None
                    for r in error_rows),
            f"{len(error_rows)} 条异常/超时记录的原始输出为空且哈希完整",
            json_rel))

        # 22. 记录 dataclass 读回往返一致
        roundtrip_ok = bool(readback_rows) and all(
            RawRecord.from_dict(r).to_dict() == r for r in readback_rows
        )
        checks.append(Check(
            "raw_record_roundtrip_consistent",
            bool(roundtrip_ok),
            "落盘记录通过 RawRecord.from_dict/to_dict 往返一致",
            json_rel))

        # 23. 内嵌自测全部通过且 ≥40
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step052


# ---------------------------------------------------------------------------
# 11. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 052 pilot_run_outputs：确定性双系统试点运行与原始输出登记")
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
