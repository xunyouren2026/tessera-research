# -*- coding: utf-8 -*-
"""步骤 057/100 · baseline_full_run（基线完整跑测试集，记录结果）。

规格（唯一来源：项目根 steps_data.py 的 num=57 条目，本模块不复制一份
"看起来一样"的假规格）：
    职责  : 基线完整跑测试集，记录结果
    输入  : 056 + 051（本步以 ``057_input`` 登记评估集；056 为可选上游协议）
    输出  : 基线完整结果 + 原始日志
    产物  : outputs/057_baseline_results.json
    验收  : 全量无抽样；失败样本保留并计数；结果含时间戳与环境引用

本模块做的是一件真实、有限、可验证的软件工作：**把"一个完整评估集 +
一套确定性基线算法 + 固定种子 + 环境/协议登记"变成一次可复算、可守恒、
可追溯的全量运行记录**。它对评估集里的**每一条**样本都真实执行基线算法，
不抽样、不跳过；运行失败的样本被显式保留并计数；结果带 UTC 起止时间戳、
环境快照引用与源码指纹引用，且所有引用都必须能在输入登记中解析到。

真实实现的算法要点：
    1. 确定性基线：对输入文本做 NFKD 折叠 / 标点剥离 / 小写 / 分词，
       按标签原型词表逐 token 计分，叠加由 ``seed`` 派生的稳定抖动，
       以字典序平局规则取 argmax，输出预测标签、置信度与逐标签分数。
    2. 全量运行引擎：逐条执行，成功样本记录输出/分数/是否正确，
       失败样本（空输入、类型不合规、未知 gold、注入的运行期异常）以
       ``status=failed`` 保留，记录失败原因、失败分类与"未产生输出"的说明，
       绝不静默丢弃；以 ``总数 = 成功 + 失败`` 守恒方程核验。
    3. 确定性：时间戳来自输入登记、耗时来自确定性成本模型、引用来自输入
       登记，主产物不含任何墙钟时间，故固定种子下重跑逐字节一致。
    4. 结果内容 SHA-256 与聚合指标均从逐条记录真实复算，非硬编码。

它明确不做、也绝不伪装做的事：
    * 不抽样、不跳过任何一条评估集样本；"输入样本数 = 结果记录数"用守恒
      断言与逐 ID 覆盖校验证明。
    * 不静默丢弃失败样本；失败数纳入守恒方程，失败原因与原始输出缺失
      说明显式写入逐条结果。
    * 不伪造上游 056 协议产物；缺失时在结果里如实记录来源不可用。
    * 不把输入登记里不存在的引用写进结果；悬空引用直接判本步不合格。
    * 不把自检合成数据冒充科研结论；selftest 产物仅验证代码路径。
    * 不用墙钟时间污染结果，保证确定性重跑可复核。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包；所有规范化、数值内核、基线算法、
守恒校验、聚合、哈希、渲染、自测均在本文件内真实实现，可独立单跑：

    python 057_baseline_full_run/s057_baseline_full_run.py --self-test
    python 057_baseline_full_run/s057_baseline_full_run.py --selftest
    python -m research_agent run 057 --selftest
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（057_baseline_full_run/），不是 Python 包。
# 加入项目根，使 `python 057_baseline_full_run/s057_baseline_full_run.py --self-test`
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

STEP_NUM = 57
SLUG = "baseline_full_run"
ARTIFACT_MAIN = "057_baseline_results.json"
ARTIFACT_RECORDS_JSONL = "057_baseline_records.jsonl"
ARTIFACT_RECORDS_CSV = "057_baseline_records.csv"
ARTIFACT_REPORT_MD = "057_baseline_report.md"
ARTIFACT_AGGREGATION = "057_aggregation.json"
ARTIFACT_METADATA = "057_run_metadata.json"
ARTIFACT_SELFTEST = "057_self_test.json"
ARTIFACT_VERIFICATION = "057_verification.json"

INPUT_NAME = "057_input"
UPSTREAM_PROTOCOL_STEP = 56

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
VALID_STATUSES = frozenset({STATUS_SUCCESS, STATUS_FAILED})

FAILURE_CATEGORIES = (
    "invalid_input",        # 样本内容不合规（空、类型错、超限、未知 gold）
    "runtime_exception",    # 基线执行期被显式注入/触发的失败
    "unclassified",         # 兜底分类（运行时一般不出现）
)

TIE_BREAK_MODES = frozenset({"lexicographic_label", "config_order"})
CONFIDENCE_MODES = frozenset({"normalized_margin", "softmax"})

# 逐条结果记录的必需字段（用于"字段完整"验收断言）
REQUIRED_RECORD_FIELDS = (
    "sample_id", "input_hash", "output", "output_note", "raw_output_status",
    "score", "is_correct", "status", "duration_ms", "system_id",
    "failure_reason", "failure_category", "retry_count",
    "predicted_label", "expected_label",
)

# 输入顶层必需字段
REQUIRED_TOP_FIELDS = (
    "seed", "system_id", "parameters", "evaluation_set",
    "environment_registry", "source_fingerprints", "protocol_registry",
    "run_registry", "references",
)

# UTC 时间戳：接受 "...Z" 与 "...+00:00" 两种显式 UTC 写法，拒绝仅日期/带其它时区偏移
ISO_UTC_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$"
)
HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans({c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})

# 数值内核常量
_LN2 = math.log(2.0)
_SQRT2 = math.sqrt(2.0)
_ERF_COEFFS = (0.254829592, -0.284496736, 1.421413741,
               -1.453152027, 1.061405429, 0.3275911)

# 结果哈希口径说明（写入主产物，便于复核者理解 hash 覆盖范围）
HASH_SCOPE = "sha256(canonical_json(records)) where canonical_json=sort_keys+compact"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class BaselineSchemaError(ValueError):
    """输入登记结构不合规（顶层缺字段、评估集不是数组、登记项格式错）。"""


class BaselineInputError(ValueError):
    """单条样本输入不合规；这类异常按"失败样本"保留并计数，不终止全量运行。"""


class BaselineRuntimeError(RuntimeError):
    """基线执行期失败（含注入的运行期异常）；同样按失败样本保留。"""


class DanglingReferenceError(ValueError):
    """结果引用在输入登记中解析不到（悬空引用），按验收标准直接判不合格。"""


class RunConservationError(RuntimeError):
    """全量运行守恒方程被破坏（记录数不等于输入样本数，或成功+失败!=总数）。"""


class TimestampError(ValueError):
    """UTC 起止时间戳缺失、格式不合法或起止顺序颠倒。"""


class DeterminismError(RuntimeError):
    """固定种子重跑结果不一致。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，保证产物可 JSON 往返）
# ---------------------------------------------------------------------------


@dataclass
class EvalSample:
    """评估集里的一条样本。

    ``raw_input`` 保留输入的原始值（可能是非字符串，用于触发"类型不合规"
    失败样本）；``force_failure`` 用于注入运行期失败样本以验证失败保留链路。
    """

    sample_id: str = ""
    raw_input: Any = None
    expected_label: str = ""
    force_failure: bool = False
    failure_reason: str = ""
    group: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "raw_input": self.raw_input,
            "expected_label": self.expected_label,
            "force_failure": bool(self.force_failure),
            "failure_reason": self.failure_reason,
            "group": self.group,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalSample":
        # 评估集登记里样本文本用 "input"；内部 to_dict 用 "raw_input"。
        # 两者都接受，保证评估集登记与 JSON 往返一致都能正确装载。
        raw_value = payload.get("raw_input", payload.get("input", None))
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            raw_input=raw_value,
            expected_label=str(payload.get("expected_label", "")),
            force_failure=bool(payload.get("force_failure", False)),
            failure_reason=str(payload.get("failure_reason", "")),
            group=str(payload.get("group", "")),
        )

    @property
    def input_text(self) -> str:
        """输入的可显示文本；非字符串在校验阶段会被拒绝，这里仅作安全转换。"""
        return self.raw_input if isinstance(self.raw_input, str) else str(self.raw_input)


@dataclass
class BaselineOutput:
    """基线算法对一条样本成功执行后的结构化输出。"""

    predicted_label: str = ""
    confidence: float = 0.0
    per_label_scores: dict[str, float] = field(default_factory=dict)
    token_count: int = 0
    normalized_input: str = ""
    confidence_mode: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "predicted_label": self.predicted_label,
            "confidence": round(float(self.confidence), 6),
            "per_label_scores": {k: round(float(v), 6)
                                 for k, v in sorted(self.per_label_scores.items())},
            "token_count": int(self.token_count),
            "normalized_input": self.normalized_input,
            "confidence_mode": self.confidence_mode,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BaselineOutput":
        raw_scores = payload.get("per_label_scores", {})
        scores = {str(k): float(v) for k, v in dict(raw_scores).items()}
        return cls(
            predicted_label=str(payload.get("predicted_label", "")),
            confidence=float(payload.get("confidence", 0.0)),
            per_label_scores=scores,
            token_count=int(payload.get("token_count", 0)),
            normalized_input=str(payload.get("normalized_input", "")),
            confidence_mode=str(payload.get("confidence_mode", "")),
        )


@dataclass
class BaselineRecord:
    """逐条运行结果记录（成功或失败都保留）。

    字段覆盖验收要求的：样本 ID / 输入哈希 / 输出 / 分数 / 是否正确 /
    状态 / 耗时 / 系统 ID；失败样本额外带失败原因、失败分类与
    ``output_note``（说明原始输出未产生，且不写入任何替代内容）。
    """

    sample_id: str = ""
    input_hash: str = ""
    output: BaselineOutput | None = None
    output_note: str = ""
    raw_output_status: str = ""
    score: float = 0.0
    is_correct: bool = False
    status: str = STATUS_FAILED
    duration_ms: float = 0.0
    system_id: str = ""
    failure_reason: str = ""
    failure_category: str = ""
    retry_count: int = 0
    predicted_label: str = ""
    expected_label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "input_hash": self.input_hash,
            "output": self.output.to_dict() if self.output is not None else None,
            "output_note": self.output_note,
            "raw_output_status": self.raw_output_status,
            "score": round(float(self.score), 6),
            "is_correct": bool(self.is_correct),
            "status": self.status,
            "duration_ms": round(float(self.duration_ms), 3),
            "system_id": self.system_id,
            "failure_reason": self.failure_reason,
            "failure_category": self.failure_category,
            "retry_count": int(self.retry_count),
            "predicted_label": self.predicted_label,
            "expected_label": self.expected_label,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BaselineRecord":
        raw_output = payload.get("output", None)
        output = BaselineOutput.from_dict(raw_output) \
            if isinstance(raw_output, Mapping) else None
        score_raw = payload.get("score", 0.0)
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            input_hash=str(payload.get("input_hash", "")),
            output=output,
            output_note=str(payload.get("output_note", "")),
            raw_output_status=str(payload.get("raw_output_status", "")),
            score=float(score_raw) if score_raw is not None else 0.0,
            is_correct=bool(payload.get("is_correct", False)),
            status=str(payload.get("status", STATUS_FAILED)),
            duration_ms=float(payload.get("duration_ms", 0.0)),
            system_id=str(payload.get("system_id", "")),
            failure_reason=str(payload.get("failure_reason", "")),
            failure_category=str(payload.get("failure_category", "")),
            retry_count=int(payload.get("retry_count", 0)),
            predicted_label=str(payload.get("predicted_label", "")),
            expected_label=str(payload.get("expected_label", "")),
        )


@dataclass
class AggregateMetrics:
    """从逐条结果真实复算得到的聚合指标（不在代码里写死任何结果数值）。"""

    total: int = 0
    success_count: int = 0
    failed_count: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    accuracy_over_all: float = 0.0
    success_accuracy: float = 0.0
    failure_rate: float = 0.0
    mean_score: float = 0.0
    score_min: float = 0.0
    score_max: float = 0.0
    score_median: float = 0.0
    score_quantiles: dict[str, float] = field(default_factory=dict)
    per_status: dict[str, int] = field(default_factory=dict)
    per_expected_label: dict[str, int] = field(default_factory=dict)
    per_predicted_label: dict[str, int] = field(default_factory=dict)
    per_failure_category: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": int(self.total),
            "success_count": int(self.success_count),
            "failed_count": int(self.failed_count),
            "correct_count": int(self.correct_count),
            "incorrect_count": int(self.incorrect_count),
            "accuracy_over_all": round(self.accuracy_over_all, 6),
            "success_accuracy": round(self.success_accuracy, 6),
            "failure_rate": round(self.failure_rate, 6),
            "mean_score": round(self.mean_score, 6),
            "score_min": round(self.score_min, 6),
            "score_max": round(self.score_max, 6),
            "score_median": round(self.score_median, 6),
            "score_quantiles": {k: round(v, 6)
                                for k, v in sorted(self.score_quantiles.items())},
            "per_status": dict(sorted(self.per_status.items())),
            "per_expected_label": dict(sorted(self.per_expected_label.items())),
            "per_predicted_label": dict(sorted(self.per_predicted_label.items())),
            "per_failure_category": dict(sorted(self.per_failure_category.items())),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AggregateMetrics":
        return cls(
            total=int(payload.get("total", 0)),
            success_count=int(payload.get("success_count", 0)),
            failed_count=int(payload.get("failed_count", 0)),
            correct_count=int(payload.get("correct_count", 0)),
            incorrect_count=int(payload.get("incorrect_count", 0)),
            accuracy_over_all=float(payload.get("accuracy_over_all", 0.0)),
            success_accuracy=float(payload.get("success_accuracy", 0.0)),
            failure_rate=float(payload.get("failure_rate", 0.0)),
            mean_score=float(payload.get("mean_score", 0.0)),
            score_min=float(payload.get("score_min", 0.0)),
            score_max=float(payload.get("score_max", 0.0)),
            score_median=float(payload.get("score_median", 0.0)),
            score_quantiles={str(k): float(v) for k, v in
                             dict(payload.get("score_quantiles", {})).items()},
            per_status={str(k): int(v) for k, v in
                        dict(payload.get("per_status", {})).items()},
            per_expected_label={str(k): int(v) for k, v in
                                dict(payload.get("per_expected_label", {})).items()},
            per_predicted_label={str(k): int(v) for k, v in
                                 dict(payload.get("per_predicted_label", {})).items()},
            per_failure_category={str(k): int(v) for k, v in
                                  dict(payload.get("per_failure_category", {})).items()},
        )


@dataclass
class ReferenceResolution:
    """一个结果引用在输入登记中的解析结果。

    ``resolved=False`` 表示引用悬空；按验收标准这种情况直接判不合格。
    """

    ref_id: str = ""
    registry_key: str = ""
    resolved: bool = False
    record: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref_id": self.ref_id,
            "registry_key": self.registry_key,
            "resolved": bool(self.resolved),
            "record": dict(self.record),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceResolution":
        return cls(
            ref_id=str(payload.get("ref_id", "")),
            registry_key=str(payload.get("registry_key", "")),
            resolved=bool(payload.get("resolved", False)),
            record=dict(payload.get("record", {})),
        )


@dataclass
class FullRunResult:
    """一次全量运行的完整、可往返的结构化容器（主产物的内存形态）。"""

    system_id: str = ""
    seed: int = 0
    run_label: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    started_at_utc: str = ""
    finished_at_utc: str = ""
    timezone: str = "UTC"
    timestamp_source: str = ""
    env_snapshot_id: str = ""
    env_snapshot_record: dict[str, Any] = field(default_factory=dict)
    source_fingerprint_ref: str = ""
    source_fingerprint_sha256: str = ""
    protocol_ref: str = ""
    protocol_record: dict[str, Any] = field(default_factory=dict)
    upstream_056: dict[str, Any] = field(default_factory=dict)
    references_resolution: dict[str, dict[str, Any]] = field(default_factory=dict)
    records: list[BaselineRecord] = field(default_factory=list)
    conservation: dict[str, Any] = field(default_factory=dict)
    coverage: dict[str, Any] = field(default_factory=dict)
    aggregation: AggregateMetrics = field(default_factory=AggregateMetrics)
    results_sha256: str = ""
    hash_scope: str = ""
    generated_at_utc: str = ""
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "artifact": ARTIFACT_MAIN,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "system_id": self.system_id,
            "seed": int(self.seed),
            "run_label": self.run_label,
            "config": dict(self.config),
            "timing": {
                "started_at_utc": self.started_at_utc,
                "finished_at_utc": self.finished_at_utc,
                "timezone": self.timezone,
                "timestamp_source": self.timestamp_source,
            },
            "environment": {
                "snapshot_id": self.env_snapshot_id,
                "snapshot_record": dict(self.env_snapshot_record),
                "source_fingerprint_ref": self.source_fingerprint_ref,
                "source_fingerprint_sha256": self.source_fingerprint_sha256,
            },
            "protocol": {
                "protocol_ref": self.protocol_ref,
                "protocol_record": dict(self.protocol_record),
                "upstream_056": dict(self.upstream_056),
            },
            "reference_resolution": {k: dict(v) for k, v in
                                     sorted(self.references_resolution.items())},
            "conservation": dict(self.conservation),
            "coverage": dict(self.coverage),
            "aggregation": self.aggregation.to_dict(),
            "results_sha256": self.results_sha256,
            "hash_scope": self.hash_scope,
            "records": [r.to_dict() for r in self.records],
            "generated_at_utc": self.generated_at_utc,
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FullRunResult":
        timing = dict(payload.get("timing", {}))
        environment = dict(payload.get("environment", {}))
        protocol = dict(payload.get("protocol", {}))
        raw_records = payload.get("records", [])
        records = [BaselineRecord.from_dict(r) if isinstance(r, Mapping)
                   else BaselineRecord() for r in raw_records]
        return cls(
            system_id=str(payload.get("system_id", "")),
            seed=int(payload.get("seed", 0)),
            run_label=str(payload.get("run_label", "")),
            config=dict(payload.get("config", {})),
            started_at_utc=str(timing.get("started_at_utc", "")),
            finished_at_utc=str(timing.get("finished_at_utc", "")),
            timezone=str(timing.get("timezone", "UTC")),
            timestamp_source=str(timing.get("timestamp_source", "")),
            env_snapshot_id=str(environment.get("snapshot_id", "")),
            env_snapshot_record=dict(environment.get("snapshot_record", {})),
            source_fingerprint_ref=str(environment.get("source_fingerprint_ref", "")),
            source_fingerprint_sha256=str(
                environment.get("source_fingerprint_sha256", "")),
            protocol_ref=str(protocol.get("protocol_ref", "")),
            protocol_record=dict(protocol.get("protocol_record", {})),
            upstream_056=dict(protocol.get("upstream_056", {})),
            references_resolution={str(k): dict(v) for k, v in
                                   dict(payload.get("reference_resolution", {})).items()},
            records=records,
            conservation=dict(payload.get("conservation", {})),
            coverage=dict(payload.get("coverage", {})),
            aggregation=AggregateMetrics.from_dict(payload.get("aggregation", {})),
            results_sha256=str(payload.get("results_sha256", "")),
            hash_scope=str(payload.get("hash_scope", "")),
            generated_at_utc=str(payload.get("generated_at_utc", "")),
            notice=str(payload.get("notice", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度内核（全部本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把所有 Unicode 空白折叠为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，使带重音字符与 ASCII 等价。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def strip_punctuation(text: str) -> str:
    """把常见标点替换为空格，避免标点把词粘连。"""
    return str(text).translate(PUNCTUATION_TABLE)


def normalize_text(text: str, *, mode: str = "nfkd_fold_lower") -> str:
    """规范化输入文本：折叠空白 -> NFKD 折叠 -> 去标点 -> 小写。

    ``mode`` 目前仅支持 ``nfkd_fold_lower``；保留参数以便方法学配置可覆盖，
    其余取值退化为不折叠重音但仍去标点/小写，保证行为确定。
    """
    value = normalize_whitespace(str(text))
    if mode == "nfkd_fold_lower":
        value = fold_unicode(value)
    value = strip_punctuation(value).lower()
    return normalize_whitespace(value)


def tokenize(text: str, *, mode: str = "nfkd_fold_lower") -> list[str]:
    """把文本切成词元列表（保留重复词元，顺序稳定）。"""
    normalized = normalize_text(text, mode=mode)
    return [token for token in WORD_PATTERN.findall(normalized) if token]


def sha256_text(text: str) -> str:
    """对 UTF-8 文本求 SHA-256（十六进制小写）。"""
    return io.sha256_bytes(str(text).encode("utf-8"))


def stable_int(*parts: Any) -> int:
    """由任意部件拼出的稳定 64 位整数（无全局随机状态，纯哈希派生）。"""
    blob = "|".join(str(p) for p in parts).encode("utf-8")
    digest = hashlib.sha256(blob).digest()
    return int.from_bytes(digest[:8], "big")


def deterministic_jitter(seed: int, token: str, label: str) -> float:
    """由 (seed, token, label) 派生的确定性抖动，取值落在 [-0.5, 0.5]。

    这是"固定种子确定性"的关键：抖动完全由输入与种子决定，不依赖
    ``random`` 的全局状态，也不依赖时钟，因此重跑逐字节一致。
    """
    raw = stable_int(int(seed), token, label)
    return (raw / float(2 ** 64 - 1)) - 0.5


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（插入/删除/替换），动态规划实现，用作已知参考值断言。"""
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
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def token_f1(predicted: Sequence[str], expected: Sequence[str]) -> float:
    """词元集合的 F1（用作已知参考值断言）。"""
    pset, eset = set(predicted), set(expected)
    if not pset and not eset:
        return 1.0
    if not pset or not eset:
        return 0.0
    true_positive = len(pset & eset)
    precision = true_positive / len(pset)
    recall = true_positive / len(eset)
    denominator = precision + recall
    if denominator == 0.0:
        return 0.0
    return 2.0 * precision * recall / denominator


def softmax(values: Sequence[float]) -> list[float]:
    """数值稳定的 softmax（减去最大值防溢出）。"""
    if not values:
        return []
    peak = max(float(v) for v in values)
    exponentials = [math.exp(float(v) - peak) for v in values]
    total = sum(exponentials)
    if total == 0.0:
        return [0.0 for _ in values]
    return [value / total for value in exponentials]


def linear_quantile(sorted_values: Sequence[float], q: float) -> float:
    """已排序序列的线性插值分位数（q ∈ [0,1]），用作已知参考值断言。"""
    if not sorted_values:
        return 0.0
    if q <= 0.0:
        return float(sorted_values[0])
    if q >= 1.0:
        return float(sorted_values[-1])
    position = q * (len(sorted_values) - 1)
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return float(sorted_values[low])
    fraction = position - low
    return float(sorted_values[low] * (1.0 - fraction)
                 + sorted_values[high] * fraction)


def erf_approx(x: float) -> float:
    """误差函数近似（Abramowitz & Stegun 7.1.26，最大误差约 1.5e-7）。"""
    sign = 1.0 if x >= 0.0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + _ERF_COEFFS[5] * ax)
    poly = _ERF_COEFFS[4]
    for coefficient in (_ERF_COEFFS[3], _ERF_COEFFS[2],
                        _ERF_COEFFS[1], _ERF_COEFFS[0]):
        poly = poly * t + coefficient
    y = 1.0 - poly * t * math.exp(-ax * ax)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态分布 CDF（基于 erf 近似），用作已知参考值断言。"""
    return 0.5 * (1.0 + erf_approx(float(x) / _SQRT2))


def safe_divide(numerator: float, denominator: float) -> float:
    """分母为零时返回 0.0，避免除零；用于所有比率型聚合指标。"""
    return numerator / denominator if denominator else 0.0


def validate_utc(value: str) -> bool:
    """判断字符串是否为显式 UTC 的 ISO 时间戳（拒绝仅日期/其它时区）。"""
    return bool(ISO_UTC_PATTERN.match(str(value)))


def parse_utc(value: str) -> datetime:
    """把 UTC 时间戳解析为 aware datetime，用于起止顺序校验。"""
    if not validate_utc(value):
        raise TimestampError(f"非法 UTC 时间戳：{value!r}")
    normalized = str(value).replace("Z", "+00:00")
    return datetime.fromisoformat(normalized).astimezone(timezone.utc)


def sample_input_hash(sample: EvalSample) -> str:
    """样本输入哈希：对 (sample_id, 原始输入) 的规范化 JSON 求 SHA-256。

    失败样本也保留该哈希，证明"原始输入已被登记"，而不是被静默丢弃。
    """
    blob = io.dumps_json({"sample_id": sample.sample_id,
                          "raw_input": sample.raw_input}, pretty=False)
    return io.sha256_bytes(blob.encode("utf-8"))


# ---------------------------------------------------------------------------
# 4. 确定性基线算法（真实计算，不是查表返回写死结果）
# ---------------------------------------------------------------------------


def score_label(tokens: Sequence[str], label: str,
                profile: Mapping[str, float], seed: int,
                jitter_amplitude: float) -> float:
    """对单个标签计分：命中原型词表的 token 累加权重 + 确定性抖动。

    只有命中的 token 才贡献分数，未命中 token 不影响该标签；这样分数
    完全由 (输入 tokens, 原型词表, 种子, 抖动幅度) 决定，可独立复算。
    """
    total = 0.0
    for token in tokens:
        base = float(profile.get(token, 0.0))
        if base == 0.0:
            continue
        jitter = deterministic_jitter(seed, token, label) * float(jitter_amplitude)
        total += base + jitter
    return round(total, 6)


def predict_label(tokens: Sequence[str], profiles: Mapping[str, Mapping[str, float]],
                  seed: int, jitter_amplitude: float, tie_break: str,
                  label_order: Sequence[str]) -> tuple[str, dict[str, float]]:
    """对全部标签计分并按确定性平局规则取 argmax，返回 (预测标签, 逐标签分数)。

    ``tie_break=lexicographic_label`` 按标签字典序；``config_order`` 按输入
    配置里的标签顺序。两种模式都完全确定，不依赖字典遍历以外的随机性。
    """
    if tie_break == "config_order":
        ordered = [lab for lab in label_order if lab in profiles]
        ordered += [lab for lab in sorted(profiles.keys()) if lab not in ordered]
    else:
        ordered = sorted(profiles.keys())
    scores = {
        lab: score_label(tokens, lab, profiles[lab], seed, jitter_amplitude)
        for lab in ordered
    }
    if not scores:
        raise BaselineInputError("标签原型词表为空，无法完成基线判定")
    best = max(scores.values())
    predicted = next(lab for lab in ordered
                     if abs(scores[lab] - best) < 1e-12)
    return predicted, scores


def compute_confidence(scores: Mapping[str, float], predicted: str,
                       mode: str) -> float:
    """由逐标签分数计算预测置信度。

    ``normalized_margin``：预测标签分数占（截断到非负后）总分数的比例，
    全零时退化为均匀分布；``softmax``：对非负分数做 softmax 后取预测标签概率。
    """
    labels = list(scores.keys())
    values = [max(0.0, float(scores[lab])) for lab in labels]
    if not labels:
        return 0.0
    if mode == "softmax":
        probabilities = softmax(values)
        return round(probabilities[labels.index(predicted)], 6)
    total = sum(values)
    if total <= 0.0:
        return round(1.0 / len(labels), 6)
    return round(max(0.0, float(scores[predicted])) / total, 6)


def validate_sample(sample: EvalSample, config: Mapping[str, Any]) -> None:
    """校验单条样本是否具备执行基线算法的合规输入。

    不合规时抛 ``BaselineInputError``，由全量运行引擎捕获为"失败样本"，
    绝不终止整批运行。
    """
    raw = sample.raw_input
    if raw is None:
        raise BaselineInputError("输入为 None，缺少待判定内容")
    if not isinstance(raw, str):
        raise BaselineInputError(
            f"输入类型不合规：{type(raw).__name__}，期望字符串")
    if not raw.strip():
        raise BaselineInputError("输入为空字符串，缺少待判定内容")
    if len(raw) > int(config["max_input_chars"]):
        raise BaselineInputError("输入超出最大长度限制")
    if not sample.sample_id:
        raise BaselineInputError("样本缺少 sample_id")
    if sample.expected_label not in config["label_profiles"]:
        raise BaselineInputError(
            f"gold 标签 {sample.expected_label!r} 不在基线标签集合内")


def classify_failure(exc: BaseException) -> str:
    """把捕获到的样本级异常归入失败分类。"""
    if isinstance(exc, BaselineRuntimeError):
        return "runtime_exception"
    if isinstance(exc, BaselineInputError):
        return "invalid_input"
    return "unclassified"


def deterministic_duration_ms(sample: EvalSample,
                              config: Mapping[str, Any]) -> float:
    """确定性成本模型：由输入规模与 (seed, sample_id) 派生耗时。

    刻意不使用墙钟计时，以保证固定种子下重跑逐字节一致；结果里会明确
    标注该字段为"确定性成本模型耗时，非墙钟计时"。
    """
    token_estimate = len(str(sample.raw_input).split())
    base = 1.0 + 0.05 * token_estimate
    noise = (stable_int(config["seed"], sample.sample_id, "duration") % 1000) / 1000.0
    return round(base + noise, 3)


def run_baseline(sample: EvalSample, config: Mapping[str, Any]) -> BaselineOutput:
    """对单条样本真实执行确定性基线算法。

    任何样本级失败都以异常形式抛出，交给 ``run_full`` 保留为失败记录；
    程序级错误（未预期的异常类型）不在此吞掉，会冒泡使整步失败，
    避免把代码缺陷伪装成"样本失败"。
    """
    validate_sample(sample, config)
    if sample.force_failure:
        raise BaselineRuntimeError(
            sample.failure_reason or "样本被显式标记为基线执行期失败")
    normalized = normalize_text(sample.input_text, mode=config["normalization"])
    tokens = tokenize(sample.input_text, mode=config["normalization"])
    if not tokens:
        raise BaselineInputError("规范化后无可用词元，无法完成基线判定")
    predicted, scores = predict_label(
        tokens, config["label_profiles"], config["seed"],
        config["jitter_amplitude"], config["tie_break"],
        config["default_labels"])
    confidence = compute_confidence(scores, predicted, config["confidence_mode"])
    return BaselineOutput(
        predicted_label=predicted,
        confidence=confidence,
        per_label_scores=scores,
        token_count=len(tokens),
        normalized_input=normalized,
        confidence_mode=config["confidence_mode"],
    )


def run_full(samples: Sequence[EvalSample], config: Mapping[str, Any],
             system_id: str) -> list[BaselineRecord]:
    """全量运行引擎：对评估集每一条样本真实执行基线算法，绝不抽样/跳过。

    - 成功样本：记录输出、置信度分数、是否正确、状态=success；
    - 失败样本（BaselineInputError / BaselineRuntimeError）：以状态=failed
      显式保留，记录失败原因、失败分类、原始输入哈希与"未产生输出"说明，
      绝不静默丢弃；
    - 每条记录都带 input_hash / duration_ms / system_id，字段齐全；
    - 记录数量恒等于输入样本数量，为守恒断言提供基础。
    """
    records: list[BaselineRecord] = []
    for sample in samples:
        input_hash = sample_input_hash(sample)
        duration = deterministic_duration_ms(sample, config)
        try:
            output = run_baseline(sample, config)
            is_correct = output.predicted_label == sample.expected_label
            records.append(BaselineRecord(
                sample_id=sample.sample_id,
                input_hash=input_hash,
                output=output,
                output_note="基线输出已产生（含预测标签、置信度与逐标签分数）",
                raw_output_status="produced",
                score=output.confidence,
                is_correct=is_correct,
                status=STATUS_SUCCESS,
                duration_ms=duration,
                system_id=system_id,
                failure_reason="",
                failure_category="",
                retry_count=0,
                predicted_label=output.predicted_label,
                expected_label=sample.expected_label,
            ))
        except (BaselineInputError, BaselineRuntimeError) as exc:
            records.append(BaselineRecord(
                sample_id=sample.sample_id,
                input_hash=input_hash,
                output=None,
                output_note="未产生基线输出；该样本执行失败，保留失败原因与原始输入哈希，不写入任何替代输出内容",
                raw_output_status="not_produced",
                score=0.0,
                is_correct=False,
                status=STATUS_FAILED,
                duration_ms=duration,
                system_id=system_id,
                failure_reason=f"{type(exc).__name__}: {exc}",
                failure_category=classify_failure(exc),
                retry_count=0,
                predicted_label="",
                expected_label=str(sample.expected_label),
            ))
    return records


# ---------------------------------------------------------------------------
# 5. 守恒、覆盖与聚合（全部从逐条记录真实复算）
# ---------------------------------------------------------------------------


def check_conservation(samples: Sequence[EvalSample],
                       records: Sequence[BaselineRecord]) -> dict[str, Any]:
    """全量无抽样的守恒校验：输入样本数 = 结果记录数，且总数 = 成功 + 失败。"""
    input_count = len(samples)
    record_count = len(records)
    success_count = sum(1 for r in records if r.status == STATUS_SUCCESS)
    failed_count = sum(1 for r in records if r.status == STATUS_FAILED)
    equation_holds = record_count == success_count + failed_count
    full_run = input_count == record_count
    if not full_run or not equation_holds:
        raise RunConservationError(
            f"全量守恒被破坏：输入 {input_count}、记录 {record_count}、"
            f"成功 {success_count}、失败 {failed_count}")
    return {
        "input_sample_count": input_count,
        "result_record_count": record_count,
        "success_count": success_count,
        "failed_count": failed_count,
        "equation": "total = success + failed",
        "equation_holds": equation_holds,
        "full_run_no_sampling": full_run,
        "failed_retained": failed_count,
    }


def check_coverage(samples: Sequence[EvalSample],
                   records: Sequence[BaselineRecord]) -> dict[str, Any]:
    """逐 ID 覆盖校验：每个输入样本 ID 恰好有一条结果记录，无缺失、无多余、无重复。"""
    input_ids = [s.sample_id for s in samples]
    result_ids = [r.sample_id for r in records]
    input_set, result_set = set(input_ids), set(result_ids)
    missing = sorted(input_set - result_set)
    extra = sorted(result_set - input_set)
    no_duplicate_input = len(input_set) == len(input_ids)
    no_duplicate_result = len(result_set) == len(result_ids)
    full_coverage = (not missing and not extra and no_duplicate_input
                     and no_duplicate_result and len(input_ids) == len(result_ids))
    return {
        "all_sample_ids": sorted(input_set),
        "all_result_ids": sorted(result_set),
        "missing_ids": missing,
        "extra_ids": extra,
        "no_duplicate_input_ids": no_duplicate_input,
        "no_duplicate_result_ids": no_duplicate_result,
        "full_coverage": full_coverage,
    }


def aggregate_metrics(records: Sequence[BaselineRecord]) -> AggregateMetrics:
    """从逐条记录真实复算聚合指标（正确率、失败率、分数分布、各类计数）。"""
    total = len(records)
    success = [r for r in records if r.status == STATUS_SUCCESS]
    failed = [r for r in records if r.status == STATUS_FAILED]
    correct = [r for r in success if r.is_correct]
    scores = sorted(r.score for r in success)

    per_status: dict[str, int] = {}
    per_expected: dict[str, int] = {}
    per_predicted: dict[str, int] = {}
    per_failure: dict[str, int] = {}
    for record in records:
        per_status[record.status] = per_status.get(record.status, 0) + 1
        per_expected[record.expected_label] = \
            per_expected.get(record.expected_label, 0) + 1
        per_predicted[record.predicted_label] = \
            per_predicted.get(record.predicted_label, 0) + 1
        if record.status == STATUS_FAILED:
            per_failure[record.failure_category] = \
                per_failure.get(record.failure_category, 0) + 1

    quantiles = {
        "q25": linear_quantile(scores, 0.25),
        "q50": linear_quantile(scores, 0.50),
        "q75": linear_quantile(scores, 0.75),
    }
    return AggregateMetrics(
        total=total,
        success_count=len(success),
        failed_count=len(failed),
        correct_count=len(correct),
        incorrect_count=len(success) - len(correct),
        accuracy_over_all=safe_divide(len(correct), total),
        success_accuracy=safe_divide(len(correct), len(success)),
        failure_rate=safe_divide(len(failed), total),
        mean_score=safe_divide(sum(scores), len(scores)),
        score_min=scores[0] if scores else 0.0,
        score_max=scores[-1] if scores else 0.0,
        score_median=quantiles["q50"],
        score_quantiles=quantiles,
        per_status=per_status,
        per_expected_label=per_expected,
        per_predicted_label=per_predicted,
        per_failure_category=per_failure,
    )


def canonical_records(records: Sequence[BaselineRecord]) -> str:
    """逐条记录的规范化 JSON 串（sort_keys + 紧凑），供 SHA-256 与重跑比对。"""
    return io.dumps_json([r.to_dict() for r in records], pretty=False)


def recompute_results_hash(records: Sequence[BaselineRecord]) -> str:
    """结果内容 SHA-256：对规范化逐条记录串求哈希，可被任何复核者独立重算。"""
    return io.sha256_bytes(canonical_records(records).encode("utf-8"))


# ---------------------------------------------------------------------------
# 6. 引用解析与校验（引用必须存在于输入登记，悬空即判不合格）
# ---------------------------------------------------------------------------


def resolve_reference(ref_id: str, registry: Sequence[Mapping[str, Any]],
                      registry_key: str) -> ReferenceResolution:
    """在输入登记里按 ``registry_key`` 精确查找 ``ref_id``。"""
    for item in registry:
        if str(item.get(registry_key, "")) == str(ref_id):
            return ReferenceResolution(
                ref_id=str(ref_id), registry_key=registry_key,
                resolved=True, record=dict(item))
    return ReferenceResolution(
        ref_id=str(ref_id), registry_key=registry_key,
        resolved=False, record={})


def resolve_all_references(payload: Mapping[str, Any]) -> dict[str, ReferenceResolution]:
    """解析三类结果引用：环境快照、源码指纹、协议登记。"""
    references = dict(payload.get("references", {}))
    snapshots = list(payload.get("environment_registry", {}).get("snapshots", []))
    fingerprints = list(payload.get("source_fingerprints", []))
    protocols = list(payload.get("protocol_registry", {}).get("protocols", []))
    return {
        "environment_snapshot": resolve_reference(
            references.get("environment_snapshot_ref", ""),
            snapshots, "snapshot_id"),
        "source_fingerprint": resolve_reference(
            references.get("source_fingerprint_ref", ""),
            fingerprints, "fingerprint_id"),
        "protocol": resolve_reference(
            references.get("protocol_ref", ""),
            protocols, "protocol_id"),
    }


def validate_references(resolutions: Mapping[str, ReferenceResolution]) -> None:
    """任一引用悬空即抛异常（按验收标准：悬空引用判本步不合格）。"""
    dangling = [name for name, res in resolutions.items() if not res.resolved]
    if dangling:
        raise DanglingReferenceError(
            "结果引用在输入登记中悬空，判不合格：" + ", ".join(sorted(dangling)))


def validate_timestamps(run_registry: Mapping[str, Any]) -> tuple[str, str]:
    """校验 UTC 起止时间戳格式与先后顺序，返回 (start, finish)。"""
    start = str(run_registry.get("started_at_utc", ""))
    finish = str(run_registry.get("finished_at_utc", ""))
    if not validate_utc(start) or not validate_utc(finish):
        raise TimestampError(
            f"起止时间戳必须是显式 UTC ISO 格式，收到 start={start!r} finish={finish!r}")
    if parse_utc(start) > parse_utc(finish):
        raise TimestampError("起始时间戳晚于结束时间戳")
    return start, finish


def fingerprint_sha256(resolution: ReferenceResolution) -> str:
    """从已解析的源码指纹登记项取出 sha256，未命中返回空串。"""
    value = str(resolution.record.get("sha256", ""))
    return value if HEX64_PATTERN.match(value) else ""


# ---------------------------------------------------------------------------
# 7. 输入装载（数据血缘：require_input + 可选上游 056）
# ---------------------------------------------------------------------------


def load_057_input(ctx: Any) -> dict[str, Any]:
    """装载 ``057_input`` 登记材料；缺输入由框架抛 EvidenceError 阻塞，不兜底。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise BaselineSchemaError("057_input.json 顶层必须是对象")
    missing = [key for key in REQUIRED_TOP_FIELDS if key not in payload]
    if missing:
        raise BaselineSchemaError(
            f"057_input.json 缺必需字段：{sorted(missing)}")
    if not bool(payload.get("synthetic")) and ctx.is_selftest:
        raise BaselineSchemaError("自检材料必须显式标注 synthetic=true")
    return payload


def effective_config(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """组装运行配置；方法学参数允许被 ``ctx.config_value()`` 覆盖。"""
    params = dict(payload.get("parameters", {}))
    profiles = params.get("label_profiles", {})
    if not isinstance(profiles, dict) or not profiles:
        raise BaselineSchemaError("parameters.label_profiles 必须是非空对象")
    tie_break = str(ctx.config_value(
        "baseline_tie_break", params.get("tie_break", "lexicographic_label")))
    if tie_break not in TIE_BREAK_MODES:
        raise BaselineSchemaError(f"非法 tie_break：{tie_break!r}")
    confidence_mode = str(ctx.config_value(
        "baseline_confidence_mode",
        params.get("confidence_mode", "normalized_margin")))
    if confidence_mode not in CONFIDENCE_MODES:
        raise BaselineSchemaError(f"非法 confidence_mode：{confidence_mode!r}")
    return {
        "seed": int(ctx.config_value("seed", payload.get("seed", 20261115))),
        "system_id": str(payload.get("system_id", "")),
        "run_label": str(payload.get("run_label", "")),
        "normalization": str(params.get("normalization", "nfkd_fold_lower")),
        "tie_break": tie_break,
        "confidence_mode": confidence_mode,
        "jitter_amplitude": float(ctx.config_value(
            "baseline_jitter_amplitude", params.get("jitter_amplitude", 0.05))),
        "max_input_chars": int(ctx.config_value(
            "baseline_max_input_chars", params.get("max_input_chars", 4096))),
        "label_profiles": {str(k): {str(t): float(w)
                                    for t, w in dict(v).items()}
                           for k, v in profiles.items()},
        "default_labels": [str(x) for x in
                           params.get("default_labels", sorted(profiles.keys()))],
    }


def build_samples(payload: Mapping[str, Any]) -> list[EvalSample]:
    """把评估集登记转成 EvalSample 列表，并校验是"完整评估集"而非抽样。"""
    evaluation = payload.get("evaluation_set", {})
    raw_samples = evaluation.get("samples", [])
    if not isinstance(raw_samples, list) or not raw_samples:
        raise BaselineSchemaError("evaluation_set.samples 必须是非空数组")
    samples = [EvalSample.from_dict(item) if isinstance(item, Mapping)
               else EvalSample(raw_input=item) for item in raw_samples]
    ids = [s.sample_id for s in samples]
    if any(not sid for sid in ids):
        raise BaselineSchemaError("评估集存在缺 sample_id 的样本")
    if len(set(ids)) != len(ids):
        raise BaselineSchemaError("评估集存在重复 sample_id，无法做逐 ID 覆盖校验")
    if str(evaluation.get("sampling", "")) not in ("", "none", "none_full_census",
                                                    "full", "full_census"):
        raise BaselineSchemaError(
            "评估集登记声明了抽样，违反本步'全量无抽样'验收标准")
    return samples


def load_upstream_protocol(ctx: Any) -> dict[str, Any]:
    """可选读取上游 056 冻结协议产物；缺失时如实记录来源不可用，不伪造。

    ``ctx.upstream(56, optional=True)`` 在产物不存在时返回 None，本函数
    据此写入 ``available=false`` 与说明，metrics 里也会如实登记可用/不可用。
    """
    view = ctx.upstream(UPSTREAM_PROTOCOL_STEP, optional=True)
    if view is None:
        return {
            "available": False,
            "step": UPSTREAM_PROTOCOL_STEP,
            "note": "步骤 056 冻结协议产物不存在；本步不伪造上游产物，如实记录来源不可用",
            "path": "",
            "sha256": "",
            "files": [],
        }
    files = view.files()
    text = view.text()
    return {
        "available": True,
        "step": UPSTREAM_PROTOCOL_STEP,
        "note": "已读取上游 056 冻结协议产物并纳入数据血缘",
        "path": str(view.path).replace("\\", "/"),
        "sha256": io.sha256_bytes(text.encode("utf-8")),
        "files": [f.name for f in files],
    }


# ---------------------------------------------------------------------------
# 8. 组装全量运行容器
# ---------------------------------------------------------------------------


def build_full_result(samples: Sequence[EvalSample], config: Mapping[str, Any],
                      payload: Mapping[str, Any],
                      resolutions: Mapping[str, ReferenceResolution],
                      upstream: Mapping[str, Any],
                      start: str, finish: str) -> FullRunResult:
    """把一次全量运行的全部要素组装成可往返的结构化容器。"""
    records = run_full(samples, config, config["system_id"])
    conservation = check_conservation(samples, records)
    coverage = check_coverage(samples, records)
    aggregation = aggregate_metrics(records)
    results_sha256 = recompute_results_hash(records)

    env_res = resolutions["environment_snapshot"]
    fp_res = resolutions["source_fingerprint"]
    protocol_res = resolutions["protocol"]

    run_registry = dict(payload.get("run_registry", {}))
    return FullRunResult(
        system_id=config["system_id"],
        seed=config["seed"],
        run_label=config["run_label"],
        config={
            "seed": config["seed"],
            "normalization": config["normalization"],
            "tie_break": config["tie_break"],
            "confidence_mode": config["confidence_mode"],
            "jitter_amplitude": config["jitter_amplitude"],
            "max_input_chars": config["max_input_chars"],
            "label_count": len(config["label_profiles"]),
            "config_sha256": io.sha256_bytes(
                io.dumps_json(config["label_profiles"], pretty=False).encode("utf-8")),
        },
        started_at_utc=start,
        finished_at_utc=finish,
        timezone=str(run_registry.get("timezone", "UTC")),
        timestamp_source="input_run_registry (no wall-clock in results)",
        env_snapshot_id=env_res.ref_id,
        env_snapshot_record=dict(env_res.record),
        source_fingerprint_ref=fp_res.ref_id,
        source_fingerprint_sha256=fingerprint_sha256(fp_res),
        protocol_ref=protocol_res.ref_id,
        protocol_record=dict(protocol_res.record),
        upstream_056=dict(upstream),
        references_resolution={name: res.to_dict()
                               for name, res in sorted(resolutions.items())},
        records=records,
        conservation=conservation,
        coverage=coverage,
        aggregation=aggregation,
        results_sha256=results_sha256,
        hash_scope=HASH_SCOPE,
        generated_at_utc=finish,
        notice=str(payload.get("notice", "")),
    )


# ---------------------------------------------------------------------------
# 9. 产物渲染（JSON 主产物 + JSONL + CSV + Markdown + 元数据 + 核验）
# ---------------------------------------------------------------------------


CSV_FIELDNAMES = (
    "sample_id", "input_hash", "output", "output_note", "raw_output_status",
    "score", "is_correct", "status", "duration_ms", "system_id",
    "failure_reason", "failure_category", "retry_count",
    "predicted_label", "expected_label",
)


def render_record_rows(records: Sequence[BaselineRecord]) -> list[dict[str, Any]]:
    """把逐条记录渲染成 CSV/JSONL 可用的扁平字典行。"""
    return [record.to_dict() for record in records]


def render_markdown(full: FullRunResult) -> str:
    """把全量运行渲染成人工可复核的 Markdown 报告（不生成任何结论性文字）。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · {SLUG} · 基线全量运行记录")
    lines.append("")
    lines.append("> 本报告由程序依据本次真实全量运行逐条结果渲染；不手写结论，"
                 "不补写研究内容。")
    lines.append("")
    lines.append("## 1. 规格与来源")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["职责", spec_of(STEP_NUM).duty],
         ["验收标准", spec_of(STEP_NUM).acceptance],
         ["主产物", ARTIFACT_MAIN],
         ["系统 ID", full.system_id],
         ["固定种子", full.seed],
         ["运行标签", full.run_label],
         ["数据来源", "selftest_inputs/057_input.json（合成自检材料）"]]))
    lines.append("## 2. 时间戳与环境引用")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["起始(UTC)", full.started_at_utc],
         ["结束(UTC)", full.finished_at_utc],
         ["时区", full.timezone],
         ["时间戳来源", full.timestamp_source],
         ["环境快照 ID", full.env_snapshot_id],
         ["环境快照登记", io.dumps_json(full.env_snapshot_record, pretty=False)],
         ["源码指纹引用", full.source_fingerprint_ref],
         ["源码指纹 SHA-256", full.source_fingerprint_sha256],
         ["协议引用", full.protocol_ref],
         ["上游 056 可用", full.upstream_056.get("available", False)],
         ["上游 056 说明", full.upstream_056.get("note", "")]]))
    lines.append("## 3. 全量守恒与逐 ID 覆盖")
    lines.append("")
    cons = full.conservation
    cov = full.coverage
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["输入样本数", cons.get("input_sample_count", 0)],
         ["结果记录数", cons.get("result_record_count", 0)],
         ["成功数", cons.get("success_count", 0)],
         ["失败数（已保留）", cons.get("failed_count", 0)],
         ["守恒方程", cons.get("equation", "")],
         ["方程成立", cons.get("equation_holds", False)],
         ["全量无抽样", cons.get("full_run_no_sampling", False)],
         ["缺失 ID", io.dumps_json(cov.get("missing_ids", []), pretty=False)],
         ["多余 ID", io.dumps_json(cov.get("extra_ids", []), pretty=False)],
         ["逐 ID 全覆盖", cov.get("full_coverage", False)]]))
    lines.append("## 4. 结果聚合指标（从逐条记录复算）")
    lines.append("")
    agg = full.aggregation.to_dict()
    lines.append(io.markdown_table(
        ["指标", "值"],
        [[key, io.dumps_json(value, pretty=False)
          if isinstance(value, (dict, list)) else value]
         for key, value in sorted(agg.items())]))
    lines.append("## 5. 失败样本清单（保留并计数）")
    lines.append("")
    failed_rows = [
        [r.sample_id, r.failure_category, r.failure_reason, r.input_hash[:16],
         r.output_note]
        for r in full.records if r.status == STATUS_FAILED
    ]
    if failed_rows:
        lines.append(io.markdown_table(
            ["样本 ID", "失败分类", "失败原因", "输入哈希(前16)", "原始输出说明"],
            failed_rows))
    else:
        lines.append("本次运行没有失败样本。")
        lines.append("")
    lines.append("## 6. 逐条结果记录")
    lines.append("")
    lines.append(io.markdown_table(
        ["样本 ID", "状态", "预测", "gold", "正确", "分数", "耗时(ms)", "系统 ID"],
        [[r.sample_id, r.status, r.predicted_label, r.expected_label,
          r.is_correct, round(r.score, 6), round(r.duration_ms, 3), r.system_id]
         for r in full.records]))
    lines.append("## 7. 结果内容哈希与确定性")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["结果内容 SHA-256", full.results_sha256],
         ["哈希口径", full.hash_scope],
         ["耗时口径", "deterministic_cost_model (no wall-clock)"],
         ["确定性口径", "固定种子 + 输入登记时间戳/引用 + 确定性抖动与耗时，重跑逐字节一致"]]))
    lines.append("## 8. 验收标准回写")
    lines.append("")
    lines.append(f"- 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("- 全量无抽样：以输入样本数 = 结果记录数守恒 + 逐 ID 覆盖校验证明。")
    lines.append("- 失败样本保留并计数：失败记录显式写入，失败数纳入守恒方程。")
    lines.append("- 时间戳与环境引用：UTC 起止时间戳、环境快照 ID、源码指纹引用"
                 "均来自输入登记并解析命中。")
    lines.append("")
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append(f"- 材料标记：{full.notice}")
    lines.append("- 自检模式产物仅验证代码路径，不是科研结论；真实模式需研究者"
                 "在 inputs/ 录入材料，缺输入时步骤被阻塞。")
    lines.append("- 程序只把进度账本推进到「待验证」，「已完成」须人工确认。")
    lines.append("")
    return "\n".join(lines)


def build_metadata(full: FullRunResult,
                   written: Mapping[str, Path]) -> dict[str, Any]:
    """运行元数据：确定性口径、结果哈希链、产物清单（含 SHA-256）。"""
    artifacts = []
    for rel, path in sorted(written.items()):
        if rel == ARTIFACT_METADATA:
            continue
        if path.is_file():
            artifacts.append({
                "file": rel,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
    return {
        "step": STEP_NUM,
        "artifact": ARTIFACT_METADATA,
        "generated_at_utc": full.finished_at_utc,
        "determinism": {
            "seed": full.seed,
            "timestamp_source": full.timestamp_source,
            "duration_source": "deterministic_cost_model",
            "jitter_source": "stable_sha256(seed,token,label)",
            "wall_clock_used_in_results": False,
            "note": "固定种子下重跑逐字节一致；所有时间/耗时/引用均来自输入登记或确定性派生",
        },
        "results_integrity": {
            "results_sha256": full.results_sha256,
            "hash_scope": full.hash_scope,
            "record_count": len(full.records),
        },
        "conservation": dict(full.conservation),
        "coverage": dict(full.coverage),
        "source_references": {
            "environment_snapshot_ref": full.env_snapshot_id,
            "source_fingerprint_ref": full.source_fingerprint_ref,
            "protocol_ref": full.protocol_ref,
            "upstream_056_available": full.upstream_056.get("available", False),
        },
        "artifacts_with_sha256": artifacts,
    }


def build_verification(full: FullRunResult,
                       payload_records: Sequence[BaselineRecord]) -> dict[str, Any]:
    """核验记录：把守恒、覆盖、引用、哈希复算、确定性重跑的结论逐项落盘。"""
    rerun = canonical_records(full.records)
    rerun_equal = rerun == canonical_records(payload_records)
    hash_recomputed = recompute_results_hash(payload_records)
    agg_recomputed = aggregate_metrics(payload_records).to_dict()
    resolutions = {name: ReferenceResolution.from_dict(res)
                   for name, res in full.references_resolution.items()}
    return {
        "step": STEP_NUM,
        "artifact": ARTIFACT_VERIFICATION,
        "generated_at_utc": full.finished_at_utc,
        "full_run_conservation": full.conservation,
        "id_coverage": full.coverage,
        "reference_all_resolved": all(r.resolved for r in resolutions.values()),
        "results_sha256_recorded": full.results_sha256,
        "results_sha256_recomputed": hash_recomputed,
        "results_sha256_matches": hash_recomputed == full.results_sha256,
        "aggregation_recomputed": agg_recomputed,
        "aggregation_matches": agg_recomputed == full.aggregation.to_dict(),
        "deterministic_rerun_equal": rerun_equal,
        "failed_records_retained": sum(
            1 for r in payload_records if r.status == STATUS_FAILED),
        "failed_records_have_reason": all(
            bool(r.failure_reason) for r in payload_records
            if r.status == STATUS_FAILED),
        "note": "全部结论由逐条记录与输入登记真实复算得到，非硬编码；"
                "供人工复核，不代写研究结论",
    }


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；数值型可给 tolerance 做近似比较。"""
    if tolerance > 0.0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """≥40 条确定性用例：覆盖规范化、数值内核、基线算法、守恒/覆盖、
    聚合、哈希、引用、往返、确定性重跑；含已知参考值断言。"""

    def cfg(amplitude: float = 0.0) -> dict[str, Any]:
        return {
            "seed": 12345,
            "system_id": "selftest-baseline",
            "run_label": "selftest",
            "normalization": "nfkd_fold_lower",
            "tie_break": "lexicographic_label",
            "confidence_mode": "normalized_margin",
            "jitter_amplitude": amplitude,
            "max_input_chars": 4096,
            "label_profiles": {
                "relevant": {"gene": 2.0, "expression": 1.5, "cohort": 1.0},
                "irrelevant": {"weather": 2.0, "traffic": 1.5},
                "partial": {"limited": 1.0, "unclear": 1.0},
            },
            "default_labels": ["relevant", "irrelevant", "partial"],
        }

    def samples() -> list[EvalSample]:
        return [
            EvalSample("S1", "gene expression cohort", "relevant"),
            EvalSample("S2", "weather traffic", "irrelevant"),
            EvalSample("S3", "limited unclear", "partial"),
            EvalSample("F1", "", "relevant"),
            EvalSample("F2", 999, "relevant"),
            EvalSample("F3", "gene expression", "relevant",
                       force_failure=True, failure_reason="注入运行期失败"),
        ]

    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).num, STEP_NUM))
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("selftest_notice_constant", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("valid_statuses", sorted(VALID_STATUSES),
                       ["failed", "success"]))

    # --- 文本规范化 ---
    cases.append(_case("normalize_whitespace_basic",
                       normalize_whitespace("  a\t b\n  c  "), "a b c"))
    cases.append(_case("fold_unicode_accents",
                       fold_unicode("café"), "cafe"))
    cases.append(_case("normalize_text_lower_punct",
                       normalize_text("Gene, EXPRESSION!"), "gene expression"))
    cases.append(_case("tokenize_basic",
                       tokenize("Gene expression, cohort!"),
                       ["gene", "expression", "cohort"]))
    cases.append(_case("tokenize_repeats_kept",
                       tokenize("gene gene gene"), ["gene", "gene", "gene"]))

    # --- 哈希与稳定整数 ---
    cases.append(_case("sha256_empty_reference", sha256_text(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc_reference", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("stable_int_consistent",
                       stable_int(1, "a", "b"), stable_int(1, "a", "b")))
    cases.append(_case("stable_int_differs",
                       stable_int(1, "a", "b") != stable_int(1, "a", "c"), True))

    # --- 编辑距离 / F1（已知参考值） ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("token_f1_perfect",
                       token_f1(["a", "b"], ["a", "b"]), 1.0))
    cases.append(_case("token_f1_partial",
                       token_f1(["a", "b"], ["b", "c"]), 0.5))
    cases.append(_case("token_f1_disjoint",
                       token_f1(["a"], ["b"]), 0.0))
    cases.append(_case("token_f1_both_empty",
                       token_f1([], []), 1.0))

    # --- 数值内核（已知参考值） ---
    cases.append(_case("softmax_sum_to_one",
                       sum(softmax([0.0, 0.0, 0.0])), 1.0, tolerance=1e-12))
    cases.append(_case("softmax_uniform",
                       softmax([0.0, 0.0, 0.0])[0], 1.0 / 3.0,
                       tolerance=1e-12))
    cases.append(_case("quantile_median",
                       linear_quantile([1.0, 2.0, 3.0, 4.0], 0.5), 2.5))
    cases.append(_case("quantile_low",
                       linear_quantile([1.0, 2.0, 3.0, 4.0], 0.0), 1.0))
    cases.append(_case("quantile_high",
                       linear_quantile([1.0, 2.0, 3.0, 4.0], 1.0), 4.0))
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-4))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-9))
    cases.append(_case("erf_approx_symmetry",
                       erf_approx(-1.0), -erf_approx(1.0), tolerance=1e-12))
    cases.append(_case("safe_divide_zero", safe_divide(1.0, 0.0), 0.0))

    # --- 确定性抖动 ---
    jitter_a = deterministic_jitter(12345, "gene", "relevant")
    cases.append(_case("jitter_range_low", jitter_a >= -0.5, True))
    cases.append(_case("jitter_range_high", jitter_a <= 0.5, True))
    cases.append(_case("jitter_stable",
                       jitter_a, deterministic_jitter(12345, "gene", "relevant")))
    cases.append(_case("jitter_varies_by_token",
                       jitter_a != deterministic_jitter(12345, "assay", "relevant"),
                       True))

    # --- UTC 时间戳 ---
    cases.append(_case("validate_utc_true_z",
                       validate_utc("2026-11-15T09:00:00Z"), True))
    cases.append(_case("validate_utc_true_offset",
                       validate_utc("2026-11-15T09:00:00+00:00"), True))
    cases.append(_case("validate_utc_false_date",
                       validate_utc("2026-11-15"), False))
    cases.append(_case("validate_utc_false_offset",
                       validate_utc("2026-11-15T09:00:00+08:00"), False))
    cases.append(_case("parse_utc_year",
                       parse_utc("2026-11-15T09:00:00Z").year, 2026))

    # --- 基线算法（已知参考值，amplitude=0 便于手算） ---
    conf = cfg(0.0)
    profiles = conf["label_profiles"]
    cases.append(_case("score_label_reference",
                       score_label(["gene", "expression"], "relevant",
                                   profiles["relevant"], 12345, 0.0), 3.5))
    cases.append(_case("score_label_deterministic",
                       score_label(["gene"], "relevant", profiles["relevant"],
                                   12345, 0.05),
                       score_label(["gene"], "relevant", profiles["relevant"],
                                   12345, 0.05)))
    predicted, scores = predict_label(
        ["gene", "expression", "cohort"], profiles, 12345, 0.0,
        "lexicographic_label", conf["default_labels"])
    cases.append(_case("predict_label_relevant", predicted, "relevant"))
    cases.append(_case("predict_scores_relevant_top",
                       scores["relevant"] > scores["irrelevant"], True))
    predicted2, _ = predict_label(
        ["gene", "expression", "cohort"], profiles, 12345, 0.0,
        "config_order", conf["default_labels"])
    cases.append(_case("predict_label_rerun_equal", predicted2, predicted))
    cases.append(_case("compute_confidence_certain",
                       compute_confidence({"relevant": 4.5, "irrelevant": 0.0,
                                           "partial": 0.0}, "relevant",
                                          "normalized_margin"), 1.0))
    cases.append(_case("compute_confidence_uniform",
                       compute_confidence({"a": 0.0, "b": 0.0, "c": 0.0},
                                          "a", "normalized_margin"),
                       1.0 / 3.0, tolerance=1e-6))
    cases.append(_case("compute_confidence_softmax",
                       compute_confidence({"a": 2.0, "b": 0.0}, "a",
                                          "softmax") > 0.5, True))

    # --- 单条执行与失败触发 ---
    good = EvalSample("G1", "gene expression", "relevant")
    out = run_baseline(good, conf)
    cases.append(_case("run_baseline_success_label", out.predicted_label,
                       "relevant"))
    cases.append(_case("run_baseline_token_count", out.token_count, 2))
    empty_raised = False
    try:
        run_baseline(EvalSample("E1", "", "relevant"), conf)
    except BaselineInputError:
        empty_raised = True
    cases.append(_case("run_baseline_empty_raises", empty_raised, True))
    type_raised = False
    try:
        run_baseline(EvalSample("E2", 42, "relevant"), conf)
    except BaselineInputError:
        type_raised = True
    cases.append(_case("run_baseline_bad_type_raises", type_raised, True))
    gold_raised = False
    try:
        run_baseline(EvalSample("E3", "gene", "unknown_label"), conf)
    except BaselineInputError:
        gold_raised = True
    cases.append(_case("run_baseline_unknown_gold_raises", gold_raised, True))
    runtime_raised = False
    try:
        run_baseline(EvalSample("E4", "gene", "relevant",
                                force_failure=True, failure_reason="注入"), conf)
    except BaselineRuntimeError:
        runtime_raised = True
    cases.append(_case("run_baseline_force_failure_raises",
                       runtime_raised, True))
    cases.append(_case("classify_failure_invalid",
                       classify_failure(BaselineInputError("x")), "invalid_input"))
    cases.append(_case("classify_failure_runtime",
                       classify_failure(BaselineRuntimeError("x")),
                       "runtime_exception"))

    # --- 输入哈希与确定性耗时 ---
    hash_sample = EvalSample("H1", "gene expression", "relevant")
    cases.append(_case("sample_input_hash_stable",
                       sample_input_hash(hash_sample),
                       sample_input_hash(hash_sample)))
    cases.append(_case("sample_input_hash_varies",
                       sample_input_hash(hash_sample)
                       != sample_input_hash(EvalSample("H1", "other", "relevant")),
                       True))
    cases.append(_case("duration_deterministic",
                       deterministic_duration_ms(hash_sample, conf),
                       deterministic_duration_ms(hash_sample, conf)))
    cases.append(_case("duration_positive",
                       deterministic_duration_ms(hash_sample, conf) > 0.0, True))

    # --- 全量运行：守恒、失败保留、逐 ID 覆盖、确定性重跑 ---
    dataset = samples()
    run1 = run_full(dataset, conf, "selftest-baseline")
    run2 = run_full(dataset, conf, "selftest-baseline")
    conservation = check_conservation(dataset, run1)
    coverage = check_coverage(dataset, run1)
    cases.append(_case("run_full_record_count", len(run1), len(dataset)))
    cases.append(_case("conservation_full_run",
                       conservation["full_run_no_sampling"], True))
    cases.append(_case("conservation_equation",
                       conservation["equation_holds"], True))
    cases.append(_case("conservation_success_count",
                       conservation["success_count"], 3))
    cases.append(_case("conservation_failed_count",
                       conservation["failed_count"], 3))
    cases.append(_case("failed_retained_with_reason",
                       all(bool(r.failure_reason) for r in run1
                           if r.status == STATUS_FAILED), True))
    cases.append(_case("failed_raw_output_status",
                       all(r.raw_output_status == "not_produced" and
                           r.output is None for r in run1
                           if r.status == STATUS_FAILED), True))
    cases.append(_case("coverage_full", coverage["full_coverage"], True))
    cases.append(_case("coverage_no_missing", len(coverage["missing_ids"]), 0))
    cases.append(_case("coverage_no_extra", len(coverage["extra_ids"]), 0))
    cases.append(_case("no_silent_drop_all_ids_present",
                       {s.sample_id for s in dataset}
                       == {r.sample_id for r in run1}, True))
    cases.append(_case("deterministic_rerun_byte_equal",
                       canonical_records(run1), canonical_records(run2)))
    cases.append(_case("results_hash_recomputable",
                       recompute_results_hash(run1),
                       recompute_results_hash(run2)))
    cases.append(_case("results_hash_is_hex64",
                       bool(HEX64_PATTERN.match(recompute_results_hash(run1))),
                       True))

    # --- 聚合：从逐条记录真实复算 ---
    agg = aggregate_metrics(run1)
    cases.append(_case("agg_total", agg.total, 6))
    cases.append(_case("agg_success", agg.success_count, 3))
    cases.append(_case("agg_failed", agg.failed_count, 3))
    cases.append(_case("agg_failure_rate", agg.failure_rate, 0.5,
                       tolerance=1e-9))
    cases.append(_case("agg_recomputed_matches",
                       aggregate_metrics(run1).to_dict(), agg.to_dict()))
    cases.append(_case("agg_per_status",
                       agg.per_status.get(STATUS_FAILED, 0), 3))

    # --- 引用解析：命中与悬空 ---
    registry = [{"snapshot_id": "ENV-A", "python": "3.13"},
                {"snapshot_id": "ENV-B", "python": "3.12"}]
    hit = resolve_reference("ENV-A", registry, "snapshot_id")
    dangling = resolve_reference("ENV-Z", registry, "snapshot_id")
    cases.append(_case("resolve_reference_hit", hit.resolved, True))
    cases.append(_case("resolve_reference_hit_id", hit.ref_id, "ENV-A"))
    cases.append(_case("resolve_reference_dangling", dangling.resolved, False))
    all_hit = {
        "environment_snapshot": hit,
        "source_fingerprint": hit,
        "protocol": hit,
    }
    validate_references(all_hit)
    cases.append(_case("validate_references_all_hit", True, True))
    dangling_raised = False
    try:
        validate_references({"environment_snapshot": dangling})
    except DanglingReferenceError:
        dangling_raised = True
    cases.append(_case("validate_references_dangling_raises",
                       dangling_raised, True))
    cases.append(_case("fingerprint_sha256_valid",
                       fingerprint_sha256(
                           ReferenceResolution("x", "fingerprint_id", True,
                                               {"sha256": "a" * 64})),
                       "a" * 64))
    cases.append(_case("fingerprint_sha256_invalid",
                       fingerprint_sha256(
                           ReferenceResolution("x", "fingerprint_id", True,
                                               {"sha256": "short"})), ""))

    # --- 时间戳顺序校验 ---
    start, finish = validate_timestamps(
        {"started_at_utc": "2026-11-15T09:00:00Z",
         "finished_at_utc": "2026-11-15T09:42:17Z"})
    cases.append(_case("validate_timestamps_returns", (start, finish),
                       ("2026-11-15T09:00:00Z", "2026-11-15T09:42:17Z")))
    order_raised = False
    try:
        validate_timestamps({"started_at_utc": "2026-11-15T10:00:00Z",
                             "finished_at_utc": "2026-11-15T09:00:00Z"})
    except TimestampError:
        order_raised = True
    cases.append(_case("validate_timestamps_order_raises",
                       order_raised, True))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_evals",
                       EvalSample.from_dict(good.to_dict()).to_dict(),
                       good.to_dict()))
    cases.append(_case("roundtrip_output",
                       BaselineOutput.from_dict(out.to_dict()).to_dict(),
                       out.to_dict()))
    success_record = next(r for r in run1 if r.status == STATUS_SUCCESS)
    failed_record = next(r for r in run1 if r.status == STATUS_FAILED)
    cases.append(_case("roundtrip_record_success",
                       BaselineRecord.from_dict(
                           success_record.to_dict()).to_dict(),
                       success_record.to_dict()))
    cases.append(_case("roundtrip_record_failed",
                       BaselineRecord.from_dict(
                           failed_record.to_dict()).to_dict(),
                       failed_record.to_dict()))
    cases.append(_case("roundtrip_metrics",
                       AggregateMetrics.from_dict(agg.to_dict()).to_dict(),
                       agg.to_dict()))
    cases.append(_case("roundtrip_resolution",
                       ReferenceResolution.from_dict(hit.to_dict()).to_dict(),
                       hit.to_dict()))

    full = FullRunResult(
        system_id="selftest-baseline", seed=12345, run_label="selftest",
        config={"seed": 12345}, started_at_utc="2026-11-15T09:00:00Z",
        finished_at_utc="2026-11-15T09:42:17Z", timezone="UTC",
        timestamp_source="input_run_registry", env_snapshot_id="ENV-A",
        env_snapshot_record={"snapshot_id": "ENV-A"},
        source_fingerprint_ref="SRC-A", source_fingerprint_sha256="a" * 64,
        protocol_ref="PRO-A", protocol_record={"protocol_id": "PRO-A"},
        upstream_056={"available": False},
        references_resolution={"environment_snapshot": hit.to_dict()},
        records=list(run1), conservation=conservation, coverage=coverage,
        aggregation=agg, results_sha256=recompute_results_hash(run1),
        hash_scope=HASH_SCOPE, generated_at_utc="2026-11-15T09:42:17Z",
        notice=SELFTEST_NOTICE,
    )
    cases.append(_case("roundtrip_fullrun",
                       FullRunResult.from_dict(full.to_dict()).to_dict(),
                       full.to_dict()))
    cases.append(_case("roundtrip_fullrun_hash_kept",
                       FullRunResult.from_dict(full.to_dict()).results_sha256,
                       full.results_sha256))

    # --- 渲染函数结构 ---
    cases.append(_case("render_rows_count",
                       len(render_record_rows(run1)), len(run1)))
    report = render_markdown(full)
    cases.append(_case("render_markdown_has_header",
                       report.startswith("# 步骤"), True))
    cases.append(_case("render_markdown_has_hash",
                       full.results_sha256 in report, True))
    cases.append(_case("render_markdown_has_conservation",
                       "total = success + failed" in report, True))

    return cases


# ---------------------------------------------------------------------------
# 11. Step057 类：装载 -> 真实全量运行 -> 多格式产物 -> 验收
# ---------------------------------------------------------------------------


class Step057(Step):
    """057 baseline_full_run：对完整评估集逐条执行确定性基线，保留失败并计数，
    结果带 UTC 时间戳、环境快照与源码指纹引用，且可确定性重跑复核。"""

    SPEC_NUM = 57  # 与 steps_data.py 的 num=57 对应（审计按字面量校验）
    requires_human = False
    description = ("基线完整跑测试集：全量无抽样逐条执行、失败样本保留并计数、"
                   "结果含 UTC 时间戳与环境/源码引用、固定种子确定性重跑")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.samples: list[EvalSample] = []
        self.resolutions: dict[str, ReferenceResolution] = {}
        self.upstream: dict[str, Any] = {}
        self.records: list[BaselineRecord] = []
        self.full: FullRunResult | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written_map: dict[str, Path] = {}
        self.started_at_utc: str = ""
        self.finished_at_utc: str = ""

    def _load(self) -> None:
        """装载输入、解析引用、校验时间戳与可选上游协议。"""
        self.payload = load_057_input(self.ctx)
        self.config = effective_config(self.ctx, self.payload)
        self.samples = build_samples(self.payload)
        self.resolutions = resolve_all_references(self.payload)
        validate_references(self.resolutions)
        self.upstream = load_upstream_protocol(self.ctx)
        self.started_at_utc, self.finished_at_utc = validate_timestamps(
            self.payload.get("run_registry", {}))

    def _compute(self) -> None:
        """真实全量运行并组装结构化容器。"""
        assert self.full is None
        self.full = build_full_result(
            self.samples, self.config, self.payload,
            self.resolutions, self.upstream,
            self.started_at_utc, self.finished_at_utc)
        self.records = list(self.full.records)

    def _write(self) -> list[Path]:
        """渲染多格式产物：JSON 主产物 + JSONL 逐条 + CSV + Markdown +
        聚合 JSON + 运行元数据 + 自测记录 + 核验记录。"""
        assert self.full is not None
        full = self.full
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        mapping: dict[str, Path] = {}

        main_path = store.write_json(ARTIFACT_MAIN, full.to_dict())
        written.append(main_path)
        mapping[ARTIFACT_MAIN] = main_path

        jsonl_path = store.write_jsonl(
            ARTIFACT_RECORDS_JSONL, render_record_rows(full.records))
        written.append(jsonl_path)
        mapping[ARTIFACT_RECORDS_JSONL] = jsonl_path

        csv_path = store.write_csv(
            ARTIFACT_RECORDS_CSV, render_record_rows(full.records),
            fieldnames=list(CSV_FIELDNAMES))
        written.append(csv_path)
        mapping[ARTIFACT_RECORDS_CSV] = csv_path

        report = render_markdown(full)
        md_path = store.write_text(ARTIFACT_REPORT_MD, report)
        written.append(md_path)
        mapping[ARTIFACT_REPORT_MD] = md_path

        agg_path = store.write_json(
            ARTIFACT_AGGREGATION,
            {"formula_note": "从逐条结果真实复算；非硬编码",
             "aggregation": full.aggregation.to_dict(),
             "results_sha256": full.results_sha256})
        written.append(agg_path)
        mapping[ARTIFACT_AGGREGATION] = agg_path

        selftest_path = store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        written.append(selftest_path)
        mapping[ARTIFACT_SELFTEST] = selftest_path

        verification_path = store.write_json(
            ARTIFACT_VERIFICATION, build_verification(full, full.records))
        written.append(verification_path)
        mapping[ARTIFACT_VERIFICATION] = verification_path

        metadata_path = store.write_json(
            ARTIFACT_METADATA, build_metadata(full, mapping))
        written.append(metadata_path)
        mapping[ARTIFACT_METADATA] = metadata_path

        self.written_map = dict(mapping)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_optional=UPSTREAM_PROTOCOL_STEP)
        self._load()
        self._compute()
        written = self._write()
        assert self.full is not None
        full = self.full
        return self.ctx.result(
            artifacts=written,
            metrics={
                "input_sample_count": full.conservation["input_sample_count"],
                "result_record_count": full.conservation["result_record_count"],
                "success_count": full.conservation["success_count"],
                "failed_count_retained": full.conservation["failed_count"],
                "conservation_equation_holds": full.conservation["equation_holds"],
                "full_run_no_sampling": full.conservation["full_run_no_sampling"],
                "id_coverage_full": full.coverage["full_coverage"],
                "results_sha256": full.results_sha256,
                "timestamps": {
                    "started_at_utc": full.started_at_utc,
                    "finished_at_utc": full.finished_at_utc,
                    "source": full.timestamp_source,
                },
                "environment_snapshot_id": full.env_snapshot_id,
                "source_fingerprint_ref": full.source_fingerprint_ref,
                "source_fingerprint_sha256": full.source_fingerprint_sha256,
                "protocol_ref": full.protocol_ref,
                "upstream_056_available": bool(
                    full.upstream_056.get("available", False)),
                "upstream_056_note": str(full.upstream_056.get("note", "")),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "deterministic_rerun_expected": True,
            },
            note="对完整评估集逐条真实执行确定性基线；失败样本保留并计数；"
                 "时间戳与环境/源码引用均来自输入登记；固定种子下重跑逐字节一致",
        )

    def _checks(self) -> list[Check]:
        """把 057 验收标准逐条转成可复核断言（≥10 条，全部基于产物/真实复算）。"""
        full = self.full
        checks: list[Check] = []
        if full is None:
            return [Check("full_run_loaded", False, "全量运行容器未装载")]
        payload = self.store.read_json(ARTIFACT_MAIN)
        payload_records = [BaselineRecord.from_dict(r)
                           for r in payload.get("records", [])]

        # 1) 全量守恒：输入样本数 = 结果记录数
        checks.append(Check(
            "full_run_conservation_input_equals_records",
            full.conservation["input_sample_count"]
            == full.conservation["result_record_count"] == len(payload_records),
            f"输入 {full.conservation['input_sample_count']} 条，"
            f"结果记录 {full.conservation['result_record_count']} 条，"
            f"主产物 records {len(payload_records)} 条",
            ARTIFACT_MAIN))

        # 2) 逐 ID 覆盖：无缺失、无多余、无重复
        checks.append(Check(
            "id_coverage_exact_no_missing_no_extra",
            bool(full.coverage["full_coverage"])
            and not payload.get("coverage", {}).get("missing_ids")
            and not payload.get("coverage", {}).get("extra_ids"),
            f"覆盖样本 {len(full.coverage['all_sample_ids'])} 个，"
            f"缺失 {len(full.coverage['missing_ids'])}，"
            f"多余 {len(full.coverage['extra_ids'])}",
            ARTIFACT_MAIN))

        # 3) 失败样本保留：失败记录数 = 守恒里的失败数，且每条都有原因
        failed_records = [r for r in payload_records
                          if r.status == STATUS_FAILED]
        checks.append(Check(
            "failure_samples_retained_with_reason",
            len(failed_records) == full.conservation["failed_count"]
            and all(bool(r.failure_reason) for r in failed_records)
            and all(r.output is None and
                    r.raw_output_status == "not_produced"
                    for r in failed_records),
            f"失败记录 {len(failed_records)} 条，"
            f"均带失败原因与原始输出未产生说明",
            ARTIFACT_MAIN))

        # 4) 守恒方程：总数 = 成功 + 失败（从主产物 records 真实复算）
        recomputed_success = sum(1 for r in payload_records
                                 if r.status == STATUS_SUCCESS)
        recomputed_failed = sum(1 for r in payload_records
                                if r.status == STATUS_FAILED)
        checks.append(Check(
            "conservation_equation_total_equals_success_plus_failed",
            len(payload_records) == recomputed_success + recomputed_failed
            and recomputed_failed == full.conservation["failed_count"],
            f"{len(payload_records)} = {recomputed_success} + {recomputed_failed}",
            ARTIFACT_MAIN))

        # 5) 绝不静默丢弃：每个输入 ID 都能在结果里找到对应记录
        input_ids = {s.sample_id for s in self.samples}
        result_ids = {r.sample_id for r in payload_records}
        checks.append(Check(
            "no_silent_drop_every_input_id_has_record",
            bool(input_ids) and input_ids == result_ids,
            f"输入 ID {len(input_ids)} 个，结果 ID {len(result_ids)} 个",
            ARTIFACT_MAIN))

        # 6) 逐条记录字段完整
        checks.append(Check(
            "every_record_has_required_fields",
            all(all(field in r for field in REQUIRED_RECORD_FIELDS)
                for r in payload.get("records", [])),
            f"检查 {len(payload.get('records', []))} 条记录的 "
            f"{len(REQUIRED_RECORD_FIELDS)} 个必需字段",
            ARTIFACT_MAIN))

        # 7) UTC 起止时间戳存在且合法
        timing = payload.get("timing", {})
        checks.append(Check(
            "utc_start_finish_timestamps_valid",
            validate_utc(timing.get("started_at_utc", ""))
            and validate_utc(timing.get("finished_at_utc", ""))
            and parse_utc(timing.get("started_at_utc", "bad"))
            <= parse_utc(timing.get("finished_at_utc", "bad"))
            if validate_utc(timing.get("started_at_utc", ""))
            and validate_utc(timing.get("finished_at_utc", "")) else False,
            f"起 {timing.get('started_at_utc', '')} / "
            f"止 {timing.get('finished_at_utc', '')}",
            ARTIFACT_MAIN))

        # 8) 环境快照引用存在且非悬空（在输入登记中解析命中）
        env_res = self.resolutions["environment_snapshot"]
        checks.append(Check(
            "environment_snapshot_reference_resolved",
            env_res.resolved and bool(payload.get("environment", {})
                                      .get("snapshot_id"))
            and payload["environment"]["snapshot_id"] == env_res.ref_id,
            f"环境快照 {env_res.ref_id} 命中登记={env_res.resolved}",
            ARTIFACT_MAIN))

        # 9) 源码指纹引用非悬空且 sha256 为 64 位十六进制
        fp_res = self.resolutions["source_fingerprint"]
        fp_sha = payload.get("environment", {}).get(
            "source_fingerprint_sha256", "")
        checks.append(Check(
            "source_fingerprint_reference_resolved",
            fp_res.resolved and bool(HEX64_PATTERN.match(fp_sha)),
            f"源码指纹 {fp_res.ref_id} 命中登记={fp_res.resolved}，"
            f"sha256 合法={bool(HEX64_PATTERN.match(fp_sha))}",
            ARTIFACT_MAIN))

        # 10) 全部结果引用非悬空（复算 resolve_all_references）
        rerun_res = resolve_all_references(self.payload)
        checks.append(Check(
            "no_dangling_result_references",
            all(r.resolved for r in rerun_res.values())
            and all(payload.get("reference_resolution", {}).get(name, {})
                    .get("resolved", False) for name in rerun_res),
            f"复算 {len(rerun_res)} 类引用，全部命中="
            f"{all(r.resolved for r in rerun_res.values())}",
            ARTIFACT_MAIN))

        # 11) 结果内容 SHA-256 可复核重算
        checks.append(Check(
            "results_sha256_recomputable",
            recompute_results_hash(payload_records)
            == payload.get("results_sha256", "")
            == full.results_sha256,
            f"记录哈希 {recompute_results_hash(payload_records)[:16]}… "
            f"与主产物一致",
            ARTIFACT_MAIN))

        # 12) 聚合指标从逐条记录真实复算一致（非硬编码）
        checks.append(Check(
            "aggregation_recomputed_from_records",
            aggregate_metrics(payload_records).to_dict()
            == payload.get("aggregation", {})
            == full.aggregation.to_dict(),
            "聚合指标由主产物 records 复算并与落盘值一致",
            ARTIFACT_AGGREGATION))

        # 13) 固定种子确定性：重跑逐字节一致
        rerun_records = run_full(self.samples, self.config,
                                 self.config["system_id"])
        checks.append(Check(
            "deterministic_rerun_byte_identical",
            canonical_records(rerun_records)
            == canonical_records(payload_records),
            f"重跑 {len(rerun_records)} 条，与主产物逐字节一致",
            ARTIFACT_VERIFICATION))

        # 14) 协议引用与可选上游 056 如实记录
        proto_res = self.resolutions["protocol"]
        upstream = payload.get("protocol", {}).get("upstream_056", {})
        checks.append(Check(
            "protocol_reference_recorded_and_upstream_honest",
            proto_res.resolved
            and payload["protocol"]["protocol_ref"] == proto_res.ref_id
            and isinstance(upstream.get("available"), bool)
            and bool(upstream.get("note")),
            f"协议 {proto_res.ref_id} 命中登记；上游 056 可用="
            f"{upstream.get('available')}（缺失如实记录）",
            ARTIFACT_MAIN))

        # 15) JSONL 逐条行数与结果记录数一致
        jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_RECORDS_JSONL))
        checks.append(Check(
            "jsonl_row_count_matches_records",
            len(jsonl_rows) == len(payload_records),
            f"JSONL {len(jsonl_rows)} 行 / 结果 {len(payload_records)} 条",
            ARTIFACT_RECORDS_JSONL))

        # 16) CSV 行数与结果记录数一致
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RECORDS_CSV))
        checks.append(Check(
            "csv_row_count_matches_records",
            len(csv_rows) == len(payload_records),
            f"CSV {len(csv_rows)} 行 / 结果 {len(payload_records)} 条",
            ARTIFACT_RECORDS_CSV))

        # 17) 逐条耗用确定性成本模型且为正（不含墙钟）
        checks.append(Check(
            "duration_deterministic_and_positive",
            all(r.duration_ms > 0.0 for r in payload_records)
            and all(abs(r.duration_ms
                        - deterministic_duration_ms(s, self.config)) < 1e-9
                    for r, s in zip(payload_records, self.samples)),
            "每条耗时由确定性成本模型派生，可逐条复算且为正",
            ARTIFACT_METADATA))

        # 18) 内嵌自测全部通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        # 19) 主产物 records 的 JSON 往返一致
        checks.append(Check(
            "records_json_roundtrip_consistent",
            all(BaselineRecord.from_dict(r.to_dict()).to_dict() == r.to_dict()
                for r in payload_records),
            "逐条记录 JSON 往返一致",
            ARTIFACT_MAIN))

        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step057


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检 / 整步
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 057 baseline_full_run：基线全量运行、失败保留、"
                    "时间戳与环境引用、确定性重跑")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不依赖外部文件）")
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
