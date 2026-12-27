# -*- coding: utf-8 -*-
"""步骤 058/100 · improved_full_run（改进版全量运行）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的规格）：
    职责  : 改进完整跑测试集，记录结果
    输入  : 056 + 051
    输出  : 改进完整结果 + 原始日志
    产物  : outputs/058_improved_results.json
    验收  : 同 057；两系统运行条件一致（同种子/同环境）

其中 057 的验收为：全量无抽样；失败样本保留并计数；结果含时间戳与环境引用。
本步在其之上额外要求：改进系统与基线系统的运行条件必须逐字段一致。

本模块做的是一件真实、有限、可复算的软件工作：把「同一份冻结评估集 +
改进算法参数 + 改进运行条件 + 基线运行条件 + 环境/协议登记」变成：
    * 对评估集每一条样本真实执行改进算法（全量、无抽样、无兜底）；
    * 逐条记录 ID / 输入哈希 / 输出 / 分数 / 是否正确 / 状态 / 耗时 / 系统 ID
      / UTC 时间戳 / 失败原因 / 概率向量；
    * 真实校验两系统运行条件（种子 / 环境快照 ID / 评估集 SHA-256 / 协议版本），
      任一不一致即显式拦截并判不合格；
    * 失败样本保留并计数，守恒断言 total = success + failed 与逐 ID 覆盖；
    * 固定种子确定性重跑并做核心结果字节级比对；
    * 从逐条结果真实复算聚合指标，再把结果落盘后从磁盘读回独立复算核对；
    * 结果 SHA-256、逐条哈希链均可复核重算；
    * 主产物 JSON / 明细 JSONL / 明细 CSV / 聚合复算 JSON / 核验 JSON /
      自测 JSON / Markdown 报告多格式渲染。

它明确不做、也绝不伪装做的事：
    * 不代写任何科研结论，不声称改进系统一定更优；「是否正确」只由预测标签
      与输入金标准标签逐条比对得到，准确率由逐条结果真实复算，不在代码里写死；
    * 不抽样、不跳过任何一条样本、不丢弃失败样本；
    * 不把"两系统条件看起来一样"当作已核对：一致性必须由四个字段的真实值
      逐字段比对得出，且基线条件有明确、如实记录的来源；
    * 不放过悬空引用：环境快照 ID 与协议版本必须能在登记表中解析到真实条目；
    * 不把自检合成数据冒充真实材料：selftest 模式输入来自 selftest_inputs/，
      real 模式输入来自 inputs/，缺输入即由框架抛 EvidenceError 阻塞；
    * 不伪造上游 057 产物：仅以 ctx.upstream(57, optional=True) 只读交叉核对，
      存在则纳入，缺失不作失败但在 metrics 与产物里如实记录来源不可用。

模块自包含：除执行框架 research_agent.core / research_agent.io /
research_agent.spec 外不依赖第三方包；所有数值内核、文本规范化、哈希、
一致性校验、聚合复算、渲染、自测均在本文件内真实实现，可直接单跑：

    python 058_improved_full_run/s058_improved_full_run.py --self-test
    python 058_improved_full_run/s058_improved_full_run.py --selftest
    python -m research_agent run 058 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（058_improved_full_run/），不是 Python 包。
# 加入项目根，使 `python 058_improved_full_run/s058_improved_full_run.py --self-test`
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

STEP_NUM = 58
SLUG = "improved_full_run"

ARTIFACT_MAIN = "058_improved_results.json"
ARTIFACT_JSONL = "058_sample_results.jsonl"
ARTIFACT_CSV = "058_sample_results.csv"
ARTIFACT_AGGREGATE = "058_aggregate_recompute.json"
ARTIFACT_VERIFICATION = "058_verification.json"
ARTIFACT_SELFTEST = "058_self_test.json"
ARTIFACT_MD = "058_improved_results.md"

INPUT_NAME = "058_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 两系统运行条件一致性校验的四个字段（顺序固定，便于逐条复核）。
PARITY_FIELDS = ("seed", "environment_snapshot_id",
                 "evaluation_set_sha256", "protocol_version")

BASELINE_SOURCE_UPSTREAM = "upstream_step_057"
BASELINE_SOURCE_DECLARED = "input_declared_baseline"
ALLOWED_BASELINE_SOURCES = frozenset({
    BASELINE_SOURCE_UPSTREAM, BASELINE_SOURCE_DECLARED,
})

STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
ALLOWED_STATUSES = frozenset({STATUS_SUCCESS, STATUS_FAILED})

# 方法学默认参数；均可被 ctx.config_value() 覆盖，输入材料声明的值优先。
DEFAULT_TEMPERATURE = 1.0
DEFAULT_SEED_DELTA_SCALE = 0.05
DEFAULT_SCORE_THRESHOLD = 0.0
DEFAULT_SEED = 20261115
DEFAULT_CONFIDENCE_DIGITS = 6

# 用户要求的逐条结果八项必需字段（ID/输入哈希/输出/分数/是否正确/状态/耗时/系统 ID）。
RESULT_REQUIRED_FIELDS = (
    "sample_id", "input_sha256", "output", "score", "correct",
    "status", "elapsed_ms", "system_id",
)
# SampleResult.to_dict() 的完整字段顺序，用作 CSV 表头。
RESULT_FIELDS = (
    "sample_id", "input_sha256", "output", "score", "correct", "status",
    "elapsed_ms", "system_id", "recorded_at_utc", "error", "probabilities",
)

UTC_OFFSET_RE = re.compile(r"(Z|\+00:00|-00:00)$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误 / 显式拦截"
# ---------------------------------------------------------------------------


class EvaluationSetError(ValueError):
    """评估集或逐条结果不满足全量/守恒/逐 ID 覆盖约束。"""


class AlgorithmConfigError(ValueError):
    """改进算法参数、运行条件声明或输入自洽性不合规。"""


class InvalidFeatureVectorError(ValueError):
    """单条样本的特征向量无效，该样本应被真实判为失败样本并保留。"""


class RunConditionMismatchError(ValueError):
    """两系统运行条件不一致：显式拦截并判不合格。"""


class DanglingEnvironmentRefError(ValueError):
    """环境快照 ID 或协议版本引用悬空（登记表中解析不到真实条目）。"""


class DeterminismError(RuntimeError):
    """固定种子确定性重跑的核心结果不是字节级一致。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个 @dataclass 都带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class EvalSample:
    """评估集中的一条样本。

    ``features`` 保留输入原样（可能是数值向量、空列表或 None）。无效特征不在
    装载阶段被"修好"，而是留到执行阶段由改进算法真实判定为失败样本。
    """

    sample_id: str
    features: Any = None
    gold_label: str = ""
    difficulty: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "features": self.features,
            "gold_label": self.gold_label,
            "difficulty": self.difficulty,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalSample":
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            features=payload.get("features"),
            gold_label=str(payload.get("gold_label", "")),
            difficulty=str(payload.get("difficulty", "")),
        )


@dataclass
class RunConditions:
    """一个系统（改进或基线）的运行条件声明。

    ``evaluation_set_sha256`` 对改进系统而言必须由评估集真实计算得到，而不是
    直接抄输入声明；这样"同一评估集"才是一次可复核的计算而不是一句口号。
    """

    seed: int = -1
    environment_snapshot_id: str = ""
    evaluation_set_sha256: str = ""
    protocol_version: str = ""
    system_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "environment_snapshot_id": self.environment_snapshot_id,
            "evaluation_set_sha256": self.evaluation_set_sha256,
            "protocol_version": self.protocol_version,
            "system_id": self.system_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunConditions":
        return cls(
            seed=int(payload.get("seed", -1)),
            environment_snapshot_id=str(payload.get("environment_snapshot_id", "")),
            evaluation_set_sha256=str(payload.get("evaluation_set_sha256", "")),
            protocol_version=str(payload.get("protocol_version", "")),
            system_id=str(payload.get("system_id", "")),
        )


@dataclass
class ConditionComparison:
    """单个运行条件字段的逐字段比对结果。"""

    field: str
    improved_value: str = ""
    baseline_value: str = ""
    match: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "improved_value": self.improved_value,
            "baseline_value": self.baseline_value,
            "match": self.match,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionComparison":
        return cls(
            field=str(payload.get("field", "")),
            improved_value=str(payload.get("improved_value", "")),
            baseline_value=str(payload.get("baseline_value", "")),
            match=bool(payload.get("match", False)),
        )


@dataclass
class ConditionParity:
    """两系统运行条件一致性校验的完整结果。"""

    comparisons: list[ConditionComparison] = field(default_factory=list)
    ok: bool = False
    mismatch_fields: list[str] = field(default_factory=list)
    baseline_source: str = ""
    compared_fields: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "comparisons": [c.to_dict() for c in self.comparisons],
            "ok": self.ok,
            "mismatch_fields": list(self.mismatch_fields),
            "baseline_source": self.baseline_source,
            "compared_fields": list(self.compared_fields),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionParity":
        raw = payload.get("comparisons", [])
        comps = [ConditionComparison.from_dict(c) for c in raw
                 if isinstance(c, Mapping)]
        return cls(
            comparisons=comps,
            ok=bool(payload.get("ok", False)),
            mismatch_fields=[str(x) for x in payload.get("mismatch_fields", [])],
            baseline_source=str(payload.get("baseline_source", "")),
            compared_fields=[str(x) for x in payload.get("compared_fields", [])],
        )


@dataclass
class SampleResult:
    """一条样本的真实执行结果（含观测字段与确定性核心字段）。

    ``elapsed_ms`` 与 ``recorded_at_utc`` 属于观测字段，随时钟变化；确定性重跑
    与结果 SHA-256 只使用 ``result_core_projection()`` 投影出的核心字段。
    """

    sample_id: str = ""
    input_sha256: str = ""
    output: Any = None
    score: Any = None
    correct: Any = None
    status: str = STATUS_FAILED
    elapsed_ms: float = 0.0
    system_id: str = ""
    recorded_at_utc: str = ""
    error: str = ""
    probabilities: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "input_sha256": self.input_sha256,
            "output": self.output,
            "score": self.score,
            "correct": self.correct,
            "status": self.status,
            "elapsed_ms": self.elapsed_ms,
            "system_id": self.system_id,
            "recorded_at_utc": self.recorded_at_utc,
            "error": self.error,
            "probabilities": (list(self.probabilities)
                              if self.probabilities is not None else None),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SampleResult":
        score = payload.get("score")
        correct = payload.get("correct")
        probs = payload.get("probabilities")
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            input_sha256=str(payload.get("input_sha256", "")),
            output=payload.get("output"),
            score=(None if score is None else float(score)),
            correct=(None if correct is None else bool(correct)),
            status=str(payload.get("status", STATUS_FAILED)),
            elapsed_ms=float(payload.get("elapsed_ms", 0.0)),
            system_id=str(payload.get("system_id", "")),
            recorded_at_utc=str(payload.get("recorded_at_utc", "")),
            error=str(payload.get("error", "")),
            probabilities=(None if probs is None
                           else [float(x) for x in probs]),
        )


@dataclass
class AggregateMetrics:
    """从逐条结果真实复算得到的聚合指标（不在任何分支里写死数值）。"""

    total: int = 0
    success: int = 0
    failed: int = 0
    correct: int = 0
    incorrect: int = 0
    accuracy: float = 0.0
    mean_confidence: float = 0.0
    per_output: dict[str, int] = field(default_factory=dict)
    failure_reasons: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "success": self.success,
            "failed": self.failed,
            "correct": self.correct,
            "incorrect": self.incorrect,
            "accuracy": self.accuracy,
            "mean_confidence": self.mean_confidence,
            "per_output": dict(self.per_output),
            "failure_reasons": dict(self.failure_reasons),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AggregateMetrics":
        per = payload.get("per_output", {})
        reasons = payload.get("failure_reasons", {})
        return cls(
            total=int(payload.get("total", 0)),
            success=int(payload.get("success", 0)),
            failed=int(payload.get("failed", 0)),
            correct=int(payload.get("correct", 0)),
            incorrect=int(payload.get("incorrect", 0)),
            accuracy=float(payload.get("accuracy", 0.0)),
            mean_confidence=float(payload.get("mean_confidence", 0.0)),
            per_output={str(k): int(v) for k, v in per.items()}
            if isinstance(per, Mapping) else {},
            failure_reasons={str(k): int(v) for k, v in reasons.items()}
            if isinstance(reasons, Mapping) else {},
        )


class ImprovedDataset:
    """装载后的输入容器（普通类，不伪装成可往返的 dataclass）。

    同时保留 ``raw_samples``（输入原始 dict 列表，用于规范化哈希）与
    ``samples``（规范化后的 EvalSample，用于逐条执行），两者顺序一一对应。
    """

    def __init__(
        self,
        *,
        evaluation_set_id: str,
        notice: str,
        labels: list[str],
        feature_dim: int,
        raw_samples: list[dict[str, Any]],
        samples: list[EvalSample],
        algorithm: dict[str, Any],
        improved_decl: RunConditions,
        declared_baseline: RunConditions,
        environment_registry: dict[str, Any],
        protocol_registry: dict[str, Any],
        expected_failures: int,
        config: dict[str, Any],
    ) -> None:
        self.evaluation_set_id = evaluation_set_id
        self.notice = notice
        self.labels = labels
        self.feature_dim = feature_dim
        self.raw_samples = raw_samples
        self.samples = samples
        self.algorithm = algorithm
        self.improved_decl = improved_decl
        self.declared_baseline = declared_baseline
        self.environment_registry = environment_registry
        self.protocol_registry = protocol_registry
        self.expected_failures = expected_failures
        self.config = config


# ---------------------------------------------------------------------------
# 3. 数值 / 文本 / 哈希内核（全部本文件内联实现，标准库为主）
# ---------------------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """规范化 JSON（排序键、紧凑输出），用于所有可复核哈希。

    与 research_agent.io.dumps_json(pretty=False) 完全一致：sort_keys=True、
    ensure_ascii=False、默认分隔符。这样外部用 json.dumps 也能重算同一哈希。
    """
    return io.dumps_json(obj, pretty=False)


def sha256_text(text: str) -> str:
    """对字符串做 SHA-256（标准库 hashlib），用于自测已知参考值。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格并去首尾。"""
    return " ".join(str(text).split())


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（用于自测已知参考值与 ID 稳健性辅助）。"""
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
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def normal_cdf(z: float) -> float:
    """标准正态 CDF，用标准库 math.erf 精确实现（无第三方依赖）。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def chi2_sf_df1(x: float) -> float:
    """自由度 1 的卡方生存函数 = erfc(sqrt(x/2))，用于自测已知参考值。"""
    return math.erfc(math.sqrt(float(x) / 2.0))


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与常见 'linear' 口径一致），用于自测已知参考值。"""
    if not values:
        raise ValueError("percentile 需要至少一个数值")
    ordered = sorted(float(v) for v in values)
    if p <= 0.0:
        return ordered[0]
    if p >= 1.0:
        return ordered[-1]
    pos = float(p) * (len(ordered) - 1)
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return ordered[low]
    frac = pos - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def softmax(logits: Sequence[float], temperature: float = 1.0) -> list[float]:
    """数值稳定 softmax：先减最大值再指数化，避免大 logits 溢出。"""
    if temperature <= 0.0:
        raise AlgorithmConfigError("temperature 必须为正")
    vals = [float(v) for v in logits]
    if not vals:
        return []
    peak = max(vals)
    exps = [math.exp((v - peak) / float(temperature)) for v in vals]
    total = sum(exps)
    return [e / total for e in exps]


def dot_product(left: Sequence[float], right: Sequence[float]) -> float:
    """两个等长向量的点积。"""
    if len(left) != len(right):
        raise AlgorithmConfigError("点积向量长度不一致")
    return sum(float(a) * float(b) for a, b in zip(left, right))


def linear_scores(vector: Sequence[float], weights: Mapping[str, Sequence[float]],
                  bias: Mapping[str, float], labels: Sequence[str]) -> list[float]:
    """每个类别的线性打分 W·x + b。"""
    scores: list[float] = []
    for label in labels:
        weight = weights[label]
        scores.append(dot_product(weight, vector) + float(bias.get(label, 0.0)))
    return scores


def argmax_index(values: Sequence[float]) -> int:
    """返回最大值下标；平局取第一个，保证确定性。"""
    best = 0
    for index in range(1, len(values)):
        if values[index] > values[best]:
            best = index
    return best


def seeded_bias_delta(seed: int, dim: int, scale: float) -> list[float]:
    """由固定种子派生的确定性类别偏置校准量（改进算法的核心改进项）。

    同种子 -> 完全相同的 delta；不同种子 -> 不同的 delta。这样"固定种子确定性
    重跑字节一致"是一次真实计算性质，而不是把结果写死后假装可复现。
    """
    rng = random.Random(int(seed))
    return [round((rng.random() * 2.0 - 1.0) * float(scale), 12)
            for _ in range(int(dim))]


def validate_feature_vector(features: Any, feature_dim: int) -> list[float]:
    """校验单条特征向量；无效即抛 InvalidFeatureVectorError（真实失败样本来源）。

    校验规则：必须是非空序列、长度等于 feature_dim、每个分量为有限数值。
    不在此处"修补"数据，只如实判定。
    """
    if features is None:
        raise InvalidFeatureVectorError("missing_feature_vector")
    if isinstance(features, bool) or not isinstance(features, (list, tuple)):
        raise InvalidFeatureVectorError("non_sequence_feature_vector")
    if len(features) == 0:
        raise InvalidFeatureVectorError("empty_feature_vector")
    if len(features) != int(feature_dim):
        raise InvalidFeatureVectorError("dimension_mismatch")
    vector: list[float] = []
    for value in features:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidFeatureVectorError("non_numeric_feature")
        number = float(value)
        if not math.isfinite(number):
            raise InvalidFeatureVectorError("non_finite_feature")
        vector.append(number)
    return vector


def improve_predict(features: Any, weights: Mapping[str, Sequence[float]],
                    bias: Mapping[str, float], labels: Sequence[str], *,
                    seed: int, temperature: float, delta_scale: float,
                    feature_dim: int) -> tuple[str, float, list[float]]:
    """改进算法：线性打分 + 种子校准偏置 + 温度 softmax + argmax。

    返回 (预测标签, 置信分数=最大 softmax 概率, 完整概率向量)。这是本步真正
    "对每一条样本真实执行"的计算，特征无效时由 validate_feature_vector 抛出
    领域异常，由调用方记为失败样本。
    """
    vector = validate_feature_vector(features, feature_dim)
    delta = seeded_bias_delta(seed, len(labels), delta_scale)
    base = linear_scores(vector, weights, bias, labels)
    calibrated = [base[i] + delta[i] for i in range(len(labels))]
    probabilities = softmax(calibrated, temperature)
    index = argmax_index(probabilities)
    return labels[index], probabilities[index], probabilities


def canonical_evaluation_set_hash(raw_samples: Sequence[Mapping[str, Any]]) -> str:
    """对完整评估集（输入原始 dict 列表）做规范化 SHA-256。

    该值代表"两系统在同一份评估集上运行"的可复核指纹。任何一方换一条样本、
    换一个顺序、换一个数值，指纹都会变化，从而在一致性校验里被拦截。
    """
    return io.sha256_bytes(canonical_json(list(raw_samples)).encode(io.ENCODING))


def sample_input_hash(raw_sample: Mapping[str, Any]) -> str:
    """对单条样本输入做规范化 SHA-256，写入逐条结果并可复核重算。"""
    return io.sha256_bytes(canonical_json(dict(raw_sample)).encode(io.ENCODING))


def result_core_projection(row: Any) -> dict[str, Any]:
    """逐条结果的确定性核心投影：排除 elapsed_ms / recorded_at_utc / error /
    probabilities 等观测或派生字段，只保留确定性重跑与结果哈希所需字段。

    既接受 SampleResult，也接受从 JSONL 读回的 dict，保证内存与磁盘复算一致。
    """
    data = row.to_dict() if isinstance(row, SampleResult) else dict(row)
    return {
        "sample_id": data.get("sample_id"),
        "input_sha256": data.get("input_sha256"),
        "output": data.get("output"),
        "score": data.get("score"),
        "correct": data.get("correct"),
        "status": data.get("status"),
        "system_id": data.get("system_id"),
    }


def recompute_aggregate(rows: Sequence[Mapping[str, Any]]) -> AggregateMetrics:
    """从逐条结果真实复算聚合指标。

    total = 所有结果；success / failed 按 status；accuracy 只在成功样本里以
    correct 的真实布尔值计算；mean_confidence 只对有分数的成功样本计算；
    per_output 与 failure_reasons 分别从逐条统计。任何数值都不在别处写死。
    """
    total = len(rows)
    success_rows = [r for r in rows if r.get("status") == STATUS_SUCCESS]
    failed_rows = [r for r in rows if r.get("status") == STATUS_FAILED]
    correct = sum(1 for r in success_rows if r.get("correct") is True)
    incorrect = len(success_rows) - correct
    accuracy = (correct / len(success_rows)) if success_rows else 0.0
    confidences = [float(r["score"]) for r in success_rows
                   if r.get("score") is not None]
    mean_confidence = (sum(confidences) / len(confidences)) \
        if confidences else 0.0
    per_output: dict[str, int] = {}
    for row in success_rows:
        key = str(row.get("output"))
        per_output[key] = per_output.get(key, 0) + 1
    failure_reasons: dict[str, int] = {}
    for row in failed_rows:
        reason = str(row.get("error") or "unknown")
        failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
    return AggregateMetrics(
        total=total,
        success=len(success_rows),
        failed=len(failed_rows),
        correct=correct,
        incorrect=incorrect,
        accuracy=round(accuracy, DEFAULT_CONFIDENCE_DIGITS),
        mean_confidence=round(mean_confidence, DEFAULT_CONFIDENCE_DIGITS),
        per_output=per_output,
        failure_reasons=failure_reasons,
    )


def compute_condition_parity(improved: RunConditions, baseline: RunConditions,
                             source: str) -> ConditionParity:
    """两系统运行条件一致性校验：四个字段逐字段真实比对。

    任一字段不一致 -> ok=False 且 mismatch_fields 列出该字段，调用方据此显式
    拦截并判不合格。source 必须是被允许的基线来源之一，防止来源不明。
    """
    if source not in ALLOWED_BASELINE_SOURCES:
        raise AlgorithmConfigError(f"未知基线条件来源: {source}")
    comparisons: list[ConditionComparison] = []
    for name in PARITY_FIELDS:
        improved_value = str(getattr(improved, name, ""))
        baseline_value = str(getattr(baseline, name, ""))
        comparisons.append(ConditionComparison(
            field=name,
            improved_value=improved_value,
            baseline_value=baseline_value,
            match=(improved_value == baseline_value),
        ))
    mismatch = [c.field for c in comparisons if not c.match]
    return ConditionParity(
        comparisons=comparisons,
        ok=not mismatch,
        mismatch_fields=mismatch,
        baseline_source=source,
        compared_fields=list(PARITY_FIELDS),
    )


def validate_environment_refs(conditions: RunConditions,
                             environment_registry: Mapping[str, Any],
                             protocol_registry: Mapping[str, Any]) -> dict[str, Any]:
    """解析环境快照 ID 与协议版本引用；任一悬空即抛 DanglingEnvironmentRefError。

    返回解析到的真实登记条目，供产物写入"环境引用"并证明其非悬空。
    """
    env_id = conditions.environment_snapshot_id
    protocol = conditions.protocol_version
    if env_id not in environment_registry:
        raise DanglingEnvironmentRefError(f"环境快照引用悬空: {env_id}")
    if protocol not in protocol_registry:
        raise DanglingEnvironmentRefError(f"协议版本引用悬空: {protocol}")
    return {
        "environment": dict(environment_registry[env_id]),
        "protocol": dict(protocol_registry[protocol]),
    }


def evaluate_conservation(results: Sequence[SampleResult],
                          samples: Sequence[EvalSample],
                          raw_samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """全量守恒断言 + 逐 ID 覆盖 + 输入哈希可复核。

    检查：结果数等于评估集样本数；结果 ID 集合与样本 ID 集合完全相同且无重复；
    每条 input_sha256 等于对该样本原始输入真实重算的哈希；status 守恒
    total = success + failed。
    """
    expected_ids = [s.sample_id for s in samples]
    result_ids = [r.sample_id for r in results]
    issues: list[str] = []
    if len(result_ids) != len(expected_ids):
        issues.append("result_count_mismatch")
    if set(result_ids) != set(expected_ids):
        issues.append("id_coverage_mismatch")
    if len(result_ids) != len(set(result_ids)):
        issues.append("duplicate_result_id")
    expected_hash = {str(raw.get("sample_id", "")): sample_input_hash(raw)
                     for raw in raw_samples}
    hash_bad = [r.sample_id for r in results
                if r.input_sha256 != expected_hash.get(r.sample_id)]
    if hash_bad:
        issues.append("input_hash_mismatch")
    success = sum(1 for r in results if r.status == STATUS_SUCCESS)
    failed = sum(1 for r in results if r.status == STATUS_FAILED)
    if success + failed != len(results):
        issues.append("status_conservation_broken")
    return {
        "ok": not issues,
        "total": len(results),
        "expected_total": len(expected_ids),
        "unique_ids": len(set(result_ids)),
        "success": success,
        "failed": failed,
        "issues": issues,
        "input_hash_mismatches": hash_bad,
    }


def build_hash_chain(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """逐条结果哈希链：每条 hash = SHA256(前一条 hash + 本条核心投影规范化)。

    可从落盘的 JSONL 逐条读回独立重算，验证链未被改写或重排。
    """
    chain: list[dict[str, Any]] = []
    previous = ""
    for row in rows:
        core = result_core_projection(row)
        digest = io.sha256_bytes(
            (previous + canonical_json(core)).encode(io.ENCODING))
        chain.append({
            "sample_id": row.get("sample_id"),
            "hash": digest,
            "prev_hash": previous,
        })
        previous = digest
    return chain


def is_iso_utc(value: Any) -> bool:
    """校验字符串是带 UTC 偏移且可被 fromisoformat 解析的时间戳。"""
    if not isinstance(value, str) or not value:
        return False
    if not UTC_OFFSET_RE.search(value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------------------
# 4. 输入装载、有效配置、运行条件解析与基线来源交叉核对
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学默认参数，可被 ctx.config_value() 覆盖；此处只做类型与范围校验。"""
    temperature = float(ctx.config_value("058_temperature", DEFAULT_TEMPERATURE))
    delta_scale = float(ctx.config_value("058_seed_delta_scale",
                                         DEFAULT_SEED_DELTA_SCALE))
    threshold = float(ctx.config_value("058_score_threshold",
                                       DEFAULT_SCORE_THRESHOLD))
    seed = int(ctx.config_value("058_seed", DEFAULT_SEED))
    digits = int(ctx.config_value("058_confidence_digits",
                                  DEFAULT_CONFIDENCE_DIGITS))
    if temperature <= 0.0:
        raise AlgorithmConfigError("058_temperature 必须为正")
    if delta_scale < 0.0:
        raise AlgorithmConfigError("058_seed_delta_scale 不能为负")
    if not (0.0 <= threshold <= 1.0):
        raise AlgorithmConfigError("058_score_threshold 必须在 [0, 1]")
    if not (0 <= digits <= 12):
        raise AlgorithmConfigError("058_confidence_digits 必须在 [0, 12]")
    if seed < 0:
        raise AlgorithmConfigError("058_seed 不能为负")
    return {
        "temperature": temperature,
        "seed_delta_scale": delta_scale,
        "score_threshold": threshold,
        "seed": seed,
        "confidence_digits": digits,
    }


def parse_conditions(raw: Any, *, where: str) -> RunConditions:
    """把一段运行条件声明解析为 RunConditions；缺关键字段即抛异常。"""
    if not isinstance(raw, Mapping):
        raise AlgorithmConfigError(f"{where} 必须是对象")
    seed = int(raw.get("seed", -1))
    if seed < 0:
        raise AlgorithmConfigError(f"{where} 缺合法 seed")
    env = str(raw.get("environment_snapshot_id", "")).strip()
    digest = str(raw.get("evaluation_set_sha256", "")).strip()
    protocol = str(raw.get("protocol_version", "")).strip()
    system = str(raw.get("system_id", "")).strip()
    if not env:
        raise AlgorithmConfigError(f"{where} 缺 environment_snapshot_id")
    if not protocol:
        raise AlgorithmConfigError(f"{where} 缺 protocol_version")
    if not system:
        raise AlgorithmConfigError(f"{where} 缺 system_id")
    return RunConditions(
        seed=seed,
        environment_snapshot_id=env,
        evaluation_set_sha256=digest,
        protocol_version=protocol,
        system_id=system,
    )


def validate_algorithm(raw: Any, labels: Sequence[str], feature_dim: int,
                       config: Mapping[str, Any]) -> dict[str, Any]:
    """校验并规范化改进算法参数（权重矩阵、偏置、温度、种子校准尺度、阈值）。

    输入声明的值优先；缺项用 effective_config() 提供的（可被配置覆盖的）默认值。
    """
    if not isinstance(raw, Mapping):
        raise AlgorithmConfigError("algorithm 必须是对象")
    name = str(raw.get("name", "")).strip()
    strategy = str(raw.get("strategy", "")).strip()
    if not name or not strategy:
        raise AlgorithmConfigError("algorithm 缺 name / strategy")
    weights_raw = raw.get("weights")
    if not isinstance(weights_raw, Mapping):
        raise AlgorithmConfigError("algorithm.weights 必须是对象")
    weights: dict[str, list[float]] = {}
    for label in labels:
        row = weights_raw.get(label)
        if not isinstance(row, (list, tuple)) or len(row) != feature_dim:
            raise AlgorithmConfigError(f"权重 {label} 维度不符")
        vector: list[float] = []
        for cell in row:
            if isinstance(cell, bool) or not isinstance(cell, (int, float)) \
                    or not math.isfinite(float(cell)):
                raise AlgorithmConfigError(f"权重 {label} 含非有限数值")
            vector.append(float(cell))
        weights[label] = vector
    bias_raw = raw.get("bias", {})
    if not isinstance(bias_raw, Mapping):
        raise AlgorithmConfigError("algorithm.bias 必须是对象")
    bias: dict[str, float] = {}
    for label in labels:
        value = bias_raw.get(label, 0.0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(float(value)):
            raise AlgorithmConfigError(f"偏置 {label} 非有限数值")
        bias[label] = float(value)
    temperature = float(raw.get("temperature", config["temperature"]))
    delta_scale = float(raw.get("seed_delta_scale", config["seed_delta_scale"]))
    threshold = float(raw.get("score_threshold", config["score_threshold"]))
    if temperature <= 0.0:
        raise AlgorithmConfigError("algorithm.temperature 必须为正")
    if delta_scale < 0.0:
        raise AlgorithmConfigError("algorithm.seed_delta_scale 不能为负")
    if not (0.0 <= threshold <= 1.0):
        raise AlgorithmConfigError("algorithm.score_threshold 越界")
    return {
        "name": name,
        "strategy": strategy,
        "weights": weights,
        "bias": bias,
        "temperature": temperature,
        "seed_delta_scale": delta_scale,
        "score_threshold": threshold,
        "feature_dim": feature_dim,
    }


def load_dataset(ctx: Any) -> ImprovedDataset:
    """用 ctx.require_input 装载真实输入，并逐字段校验；缺输入由框架阻塞。

    real 模式读 inputs/058_input.json，selftest 模式读
    selftest_inputs/058_input.json；两条路径都不做兜底造假数据。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, Mapping):
        raise EvaluationSetError("058_input 必须是 JSON 对象")
    notice = str(raw.get("notice", ""))
    if ctx.is_selftest:
        if raw.get("synthetic") is not True or notice != SELFTEST_NOTICE:
            raise EvaluationSetError("自检材料缺少合成声明")
    evaluation_set_id = str(raw.get("evaluation_set_id", "")).strip()
    if not evaluation_set_id:
        raise EvaluationSetError("缺 evaluation_set_id")
    labels_raw = raw.get("label_enum")
    if not isinstance(labels_raw, list) or not labels_raw \
            or len(set(str(x) for x in labels_raw)) != len(labels_raw):
        raise EvaluationSetError("label_enum 必须是非空且无重复的列表")
    labels = [str(x) for x in labels_raw]
    feature_dim = int(raw.get("feature_dim", 0))
    if feature_dim <= 0:
        raise EvaluationSetError("feature_dim 必须为正整数")
    raw_samples = raw.get("evaluation_set")
    if not isinstance(raw_samples, list) or not raw_samples:
        raise EvaluationSetError("评估集为空，禁止抽样或兜底")
    samples: list[EvalSample] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_samples):
        if not isinstance(item, Mapping):
            raise EvaluationSetError(f"评估集第 {index + 1} 条不是对象")
        sample_id = str(item.get("sample_id", "")).strip()
        if not SAMPLE_ID_RE.match(sample_id):
            raise EvaluationSetError(f"第 {index + 1} 条 sample_id 非法")
        if sample_id in seen:
            raise EvaluationSetError(f"重复 sample_id: {sample_id}")
        seen.add(sample_id)
        gold = str(item.get("gold_label", "")).strip()
        if gold not in labels:
            raise EvaluationSetError(f"{sample_id} 的 gold_label 不在枚举内")
        samples.append(EvalSample(
            sample_id=sample_id,
            features=item.get("features"),
            gold_label=gold,
            difficulty=str(item.get("difficulty", "")),
        ))
    config = effective_config(ctx)
    algorithm = validate_algorithm(raw.get("algorithm"), labels,
                                   feature_dim, config)
    improved_decl = parse_conditions(raw.get("improved_run"),
                                     where="improved_run")
    declared_baseline = parse_conditions(
        raw.get("declared_baseline_conditions"),
        where="declared_baseline_conditions")
    env_reg = raw.get("environment_registry")
    proto_reg = raw.get("protocol_registry")
    if not isinstance(env_reg, Mapping) or not env_reg:
        raise AlgorithmConfigError("environment_registry 不能为空")
    if not isinstance(proto_reg, Mapping) or not proto_reg:
        raise AlgorithmConfigError("protocol_registry 不能为空")
    expected_failures = int(raw.get("expected_failures", 0))
    if expected_failures < 0:
        raise AlgorithmConfigError("expected_failures 不能为负")
    return ImprovedDataset(
        evaluation_set_id=evaluation_set_id,
        notice=notice,
        labels=labels,
        feature_dim=feature_dim,
        raw_samples=[dict(item) for item in raw_samples],
        samples=samples,
        algorithm=algorithm,
        improved_decl=improved_decl,
        declared_baseline=declared_baseline,
        environment_registry=dict(env_reg),
        protocol_registry=dict(proto_reg),
        expected_failures=expected_failures,
        config=config,
    )


def build_improved_conditions(dataset: ImprovedDataset,
                              computed_sha: str) -> RunConditions:
    """构建改进系统运行条件：评估集 SHA-256 使用真实计算值，其余取声明。

    同时校验输入里改进侧声明的评估集 SHA-256 与真实计算值一致，防止输入
    自相矛盾（声明一份、实际用另一份）。
    """
    declared_sha = dataset.improved_decl.evaluation_set_sha256
    if declared_sha != computed_sha:
        raise AlgorithmConfigError(
            "改进运行声明的评估集 SHA-256 与真实计算值不一致，显式拦截")
    return RunConditions(
        seed=dataset.improved_decl.seed,
        environment_snapshot_id=dataset.improved_decl.environment_snapshot_id,
        evaluation_set_sha256=computed_sha,
        protocol_version=dataset.improved_decl.protocol_version,
        system_id=dataset.improved_decl.system_id,
    )


def extract_upstream_conditions(payload: Any) -> dict[str, Any]:
    """从 057 基线主产物提取可交叉核对的运行信息（不假设其 schema 与 058 一致）。

    057 是独立实现，字段命名与 058 不同；这里容错地从多个可能位置提取
    seed / 环境快照 ID / 协议版本 / 结果 SHA-256，并标记是否暴露评估集
    SHA-256。提取不到就记为 None 或空字符串，绝不伪造上游内容。
    """
    observations: dict[str, Any] = {
        "seed": None,
        "environment_snapshot_id": "",
        "protocol_version": "",
        "results_sha256": "",
        "exposes_evaluation_set_sha256": False,
    }
    if not isinstance(payload, Mapping):
        return observations
    seed = payload.get("seed")
    if seed is None and isinstance(payload.get("config"), Mapping):
        seed = payload["config"].get("seed")
    if isinstance(seed, (int, float)) and not isinstance(seed, bool):
        observations["seed"] = int(seed)
    env_id = ""
    env_obj = payload.get("environment")
    if isinstance(env_obj, Mapping):
        env_id = str(env_obj.get("snapshot_id", ""))
    if not env_id and isinstance(payload.get("reference_resolution"), Mapping):
        ref = payload["reference_resolution"].get("environment_snapshot")
        if isinstance(ref, Mapping):
            env_id = str(ref.get("ref_id", ""))
    observations["environment_snapshot_id"] = env_id
    proto_id = ""
    proto_obj = payload.get("protocol")
    if isinstance(proto_obj, Mapping):
        proto_id = str(proto_obj.get("protocol_ref", "")
                       or proto_obj.get("protocol_id", ""))
    if not proto_id and isinstance(payload.get("reference_resolution"), Mapping):
        ref = payload["reference_resolution"].get("protocol")
        if isinstance(ref, Mapping):
            proto_id = str(ref.get("ref_id", ""))
    observations["protocol_version"] = proto_id
    observations["results_sha256"] = str(payload.get("results_sha256", ""))
    observations["exposes_evaluation_set_sha256"] = (
        "evaluation_set_sha256" in payload)
    return observations


def cross_check_upstream(observations: Mapping[str, Any],
                         declared: RunConditions) -> dict[str, Any]:
    """把 057 上游可观测运行信息与输入声明逐字段对照（参考性核对，如实记录）。

    seed / 环境快照 / 协议版本：观测到就比对，未观测到记 not_observed_upstream；
    评估集 SHA-256：上游通常不暴露，如实标注，其权威值仍取输入声明。
    """
    pairs = (
        ("seed", observations.get("seed"), declared.seed),
        ("environment_snapshot_id",
         observations.get("environment_snapshot_id"),
         declared.environment_snapshot_id),
        ("protocol_version", observations.get("protocol_version"),
         declared.protocol_version),
    )
    comparisons: list[dict[str, Any]] = []
    for name, observed, declared_value in pairs:
        if observed in (None, ""):
            status = "not_observed_upstream"
        elif str(observed) == str(declared_value):
            status = "match"
        else:
            status = "mismatch"
        comparisons.append({
            "field": name,
            "observed": None if observed is None else str(observed),
            "declared": str(declared_value),
            "status": status,
        })
    if observations.get("exposes_evaluation_set_sha256"):
        eval_status = "upstream_exposes_eval_set_sha256"
    else:
        eval_status = "upstream_does_not_expose_eval_set_sha256_declared_authoritative"
    comparisons.append({
        "field": "evaluation_set_sha256",
        "observed": None,
        "declared": declared.evaluation_set_sha256,
        "status": eval_status,
    })
    mismatches = [c["field"] for c in comparisons
                  if c["status"] == "mismatch"]
    return {
        "comparisons": comparisons,
        "mismatches": mismatches,
        "all_observed_match": not mismatches,
        "evaluation_set_sha256_source": "input_declared_baseline",
    }


def resolve_baseline(ctx: Any, dataset: ImprovedDataset) -> dict[str, Any]:
    """解析基线运行条件来源并与 057 可选上游真实交叉核对。

    * 优先读 ctx.upstream(57, optional=True) 的主产物，提取其运行信息并与输入
      声明逐字段对照，写进 upstream_observations / upstream_cross_check；
    * 仅当上游提供结构化 run_conditions 块时以它为权威基线；否则（含上游缺失）
      用输入声明的基线条件，来源记为 input_declared_baseline；
    * upstream_057_available / 差异 / 交叉核对结果全部如实记录，缺失绝不作失败，
      也绝不伪造上游产物。
    """
    view = ctx.upstream(57, optional=True)
    upstream_available = view is not None
    source = BASELINE_SOURCE_DECLARED
    baseline: RunConditions = dataset.declared_baseline
    discrepancies: list[str] = []
    observations = extract_upstream_conditions(None)
    cross = cross_check_upstream(observations, dataset.declared_baseline)
    cross["upstream_available"] = upstream_available
    if view is not None:
        payload: Any = None
        try:
            payload = view.json()
        except Exception as exc:  # noqa: BLE001 - 上游存在但不可读，如实记录
            discrepancies.append(
                f"上游 057 产物读取失败: {type(exc).__name__}")
        observations = extract_upstream_conditions(payload)
        cross = cross_check_upstream(observations, dataset.declared_baseline)
        cross["upstream_available"] = True
        raw = None
        if isinstance(payload, Mapping):
            raw = payload.get("baseline_run_conditions") \
                or payload.get("run_conditions")
        if isinstance(raw, Mapping):
            try:
                baseline = parse_conditions(raw, where="upstream_057")
                source = BASELINE_SOURCE_UPSTREAM
            except AlgorithmConfigError as exc:
                discrepancies.append(str(exc))
        if source == BASELINE_SOURCE_UPSTREAM:
            for name in PARITY_FIELDS:
                left = str(getattr(baseline, name, ""))
                right = str(getattr(dataset.declared_baseline, name, ""))
                if left != right:
                    discrepancies.append(
                        f"上游 057 与输入声明字段 {name} 不一致")
        else:
            discrepancies.append(
                "上游 057 未提供结构化 run_conditions 块；权威基线条件取输入声明，"
                "交叉核对结果如实记录")
        for field_name in cross["mismatches"]:
            discrepancies.append(
                f"交叉核对发现上游 057 与声明字段 {field_name} 不一致")
    else:
        discrepancies.append(
            "上游 057 产物不存在，基线条件取自输入声明")
    return {
        "baseline": baseline,
        "source": source,
        "upstream_057_available": upstream_available,
        "discrepancies": discrepancies,
        "observations": observations,
        "cross_check": cross,
    }


# ---------------------------------------------------------------------------
# 5. 产物渲染（主产物 JSON / JSONL / CSV / 聚合复算 / 核验 / 自测 / Markdown）
# ---------------------------------------------------------------------------


def render_jsonl_records(results: Sequence[SampleResult]) -> list[dict[str, Any]]:
    """逐条结果 -> JSONL 记录（每条一个对象，字段保真，供可复核重算）。"""
    return [r.to_dict() for r in results]


def render_result_rows(results: Sequence[SampleResult]) -> list[dict[str, Any]]:
    """逐条结果 -> CSV 行（字段顺序固定）。"""
    return [r.to_dict() for r in results]


def render_main_payload(step: "Step058") -> dict[str, Any]:
    """组装主产物 058_improved_results.json 的完整内容。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at_utc": io.utc_now_iso(),
        "notice": step.dataset.notice,
        "evaluation_set_id": step.dataset.evaluation_set_id,
        "evaluation_set_size": len(step.dataset.samples),
        "evaluation_set_sha256": step.computed_eval_sha,
        "system_id": step.improved.system_id,
        "algorithm": {
            "name": step.dataset.algorithm["name"],
            "strategy": step.dataset.algorithm["strategy"],
            "temperature": step.dataset.algorithm["temperature"],
            "seed_delta_scale": step.dataset.algorithm["seed_delta_scale"],
            "score_threshold": step.dataset.algorithm["score_threshold"],
            "feature_dim": step.dataset.feature_dim,
            "label_enum": list(step.dataset.labels),
        },
        "improved_run_conditions": step.improved.to_dict(),
        "baseline_conditions": step.baseline.to_dict(),
        "baseline_condition_source": step.baseline_resolution["source"],
        "upstream_057_available": step.baseline_resolution["upstream_057_available"],
        "upstream_cross_check_notes": list(
            step.baseline_resolution["discrepancies"]),
        "upstream_observations": dict(
            step.baseline_resolution["observations"]),
        "upstream_cross_check": dict(
            step.baseline_resolution["cross_check"]),
        "condition_parity": step.parity.to_dict(),
        "environment_reference": step.resolved_refs["environment"],
        "protocol_reference": step.resolved_refs["protocol"],
        "aggregate": step.aggregate.to_dict(),
        "expected_failures_declared": step.dataset.expected_failures,
        "results": [r.to_dict() for r in step.results],
        "results_sha256": step.results_sha256,
        "hash_chain": step.hash_chain,
        "determinism": step.determinism,
        "conservation": step.conservation,
    }


def render_verification_payload(step: "Step058") -> dict[str, Any]:
    """核验记录：一致性、守恒、确定性、引用、哈希链、来源，全部来自真实执行。"""
    return {
        "step": STEP_NUM,
        "generated_at_utc": io.utc_now_iso(),
        "parity_fields": list(PARITY_FIELDS),
        "condition_parity": step.parity.to_dict(),
        "baseline_resolution": {
            "source": step.baseline_resolution["source"],
            "upstream_057_available":
                step.baseline_resolution["upstream_057_available"],
            "discrepancies": list(step.baseline_resolution["discrepancies"]),
            "upstream_observations": dict(
                step.baseline_resolution["observations"]),
            "upstream_cross_check": dict(
                step.baseline_resolution["cross_check"]),
        },
        "evaluation_set_sha256": step.computed_eval_sha,
        "environment_snapshot_id": step.improved.environment_snapshot_id,
        "protocol_version": step.improved.protocol_version,
        "environment_reference_resolved": bool(step.resolved_refs["environment"]),
        "protocol_reference_resolved": bool(step.resolved_refs["protocol"]),
        "conservation": step.conservation,
        "determinism": step.determinism,
        "results_sha256": step.results_sha256,
        "hash_chain_length": len(step.hash_chain),
        "hash_chain_tail": step.hash_chain[-1] if step.hash_chain else {},
        "statuses": sorted(ALLOWED_STATUSES),
        "notice": "两系统运行条件一致性由四个字段逐字段真实比对得出；"
                  "任一不一致会在 run() 抛 RunConditionMismatchError 判不合格",
    }


def render_aggregate_recompute_payload(
    in_memory: AggregateMetrics,
    recomputed: AggregateMetrics,
    rows: Sequence[Mapping[str, Any]],
    recomputed_sha: str,
    recorded_sha: str,
) -> dict[str, Any]:
    """把"落盘后从 JSONL 读回独立复算"的事实写成可核对记录。"""
    return {
        "step": STEP_NUM,
        "generated_at_utc": io.utc_now_iso(),
        "source_file": ARTIFACT_JSONL,
        "rows_read_back": len(rows),
        "aggregate_in_memory": in_memory.to_dict(),
        "aggregate_recomputed_from_rows": recomputed.to_dict(),
        "aggregate_match": in_memory.to_dict() == recomputed.to_dict(),
        "results_sha256_recorded": recorded_sha,
        "results_sha256_recomputed": recomputed_sha,
        "results_sha256_match": recorded_sha == recomputed_sha,
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """把内嵌自测结果写成结构化 JSON。"""
    return {
        "step": STEP_NUM,
        "generated_at_utc": io.utc_now_iso(),
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_markdown(main: Mapping[str, Any]) -> str:
    """把主产物渲染成 Markdown 报告（多格式渲染之一，纯函数、可自测）。"""
    lines: list[str] = []
    lines.append(f"# 步骤 058 · {SLUG} 改进版全量运行结果")
    lines.append("")
    lines.append("> 本报告由本次真实执行结果渲染，不手写研究结论。")
    lines.append("")
    lines.append(f"- 生成时间(UTC)：{main.get('generated_at_utc', '')}")
    lines.append(f"- 评估集：{main.get('evaluation_set_id', '')} "
                 f"（{main.get('evaluation_set_size', 0)} 条，全量无抽样）")
    lines.append(f"- 评估集 SHA-256：`{main.get('evaluation_set_sha256', '')}`")
    lines.append(f"- 改进系统：{main.get('system_id', '')}")
    lines.append(f"- 基线条件来源：{main.get('baseline_condition_source', '')} "
                 f"（上游 057 可用：{main.get('upstream_057_available', False)}）")
    lines.append("")
    lines.append("## 1. 验收标准（来自 steps_data.py）")
    lines.append("")
    lines.append(str(spec_of(STEP_NUM).acceptance))
    lines.append("")
    lines.append("## 2. 两系统运行条件一致性（同种子 / 同环境）")
    lines.append("")
    parity = main.get("condition_parity", {})
    cond_rows = [[c.get("field", ""), c.get("improved_value", ""),
                  c.get("baseline_value", ""),
                  "一致" if c.get("match") else "不一致"]
                 for c in parity.get("comparisons", [])]
    lines.append(io.markdown_table(
        ["字段", "改进运行", "基线运行", "结论"], cond_rows))
    lines.append(f"一致性总结：{'全部一致' if parity.get('ok') else '存在不一致'}；"
                 f"不一致字段 {parity.get('mismatch_fields', [])}")
    lines.append("")
    lines.append("## 3. 环境 / 协议引用（悬空即判不合格）")
    lines.append("")
    improved = main.get("improved_run_conditions", {})
    lines.append(io.markdown_table(
        ["引用类型", "标识", "已解析条目字段"],
        [["环境快照", improved.get("environment_snapshot_id", ""),
          ",".join(sorted(main.get("environment_reference", {}).keys()))],
         ["协议版本", improved.get("protocol_version", ""),
          ",".join(sorted(main.get("protocol_reference", {}).keys()))]]))
    lines.append("")
    lines.append("## 4. 聚合指标（从逐条结果真实复算）")
    lines.append("")
    agg = main.get("aggregate", {})
    agg_rows = [[k, v] for k, v in sorted(agg.items())]
    lines.append(io.markdown_table(["指标", "值"], agg_rows))
    lines.append("")
    lines.append("## 5. 逐条结果（ID / 状态 / 输出 / 分数 / 是否正确 / 耗时 / 系统 ID）")
    lines.append("")
    res_rows = [[r.get("sample_id", ""), r.get("status", ""),
                 r.get("output", ""), r.get("score", ""),
                 r.get("correct", ""), r.get("elapsed_ms", ""),
                 r.get("system_id", "")]
                for r in main.get("results", [])]
    lines.append(io.markdown_table(
        ["样本ID", "状态", "输出", "分数", "是否正确", "耗时(ms)", "系统ID"],
        res_rows))
    lines.append("")
    lines.append("## 6. 可复核性")
    lines.append("")
    det = main.get("determinism", {})
    cons = main.get("conservation", {})
    lines.append(io.markdown_table(
        ["项目", "值"],
        [["逐条结果 SHA-256", str(main.get("results_sha256", ""))],
         ["确定性重跑字节一致", str(det.get("byte_identical", False))],
         ["确定性重跑次数", str(det.get("reruns", 0))],
         ["守恒 total=success+failed",
          f"{cons.get('total', 0)} = {cons.get('success', 0)} + "
          f"{cons.get('failed', 0)}"],
         ["逐 ID 覆盖唯一数", str(cons.get("unique_ids", 0))],
         ["哈希链长度", str(len(main.get("hash_chain", [])))]],
    ))
    lines.append("")
    lines.append("## 7. 口径说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用 `selftest_inputs/` 中标注 SYNTHETIC 的材料，")
    lines.append("  其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 失败样本（无效特征向量）保留并计数，不丢弃、不抽样。")
    lines.append("- 程序不声称改进系统优于基线；正确性仅由逐条标签比对与复算得到。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 6. 内嵌确定性自测（≥40 用例，含已知参考值与往返一致断言）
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
    return False


class _CfgProbe:
    """仅供 self_test() 使用的最小配置探针（不读取任何外部文件）。"""

    def __init__(self, overrides: Mapping[str, Any] | None = None) -> None:
        self.overrides = dict(overrides or {})

    def config_value(self, key: str, default: Any = None) -> Any:
        return self.overrides.get(key, default)


def _probe_conditions() -> RunConditions:
    return RunConditions(
        seed=20261115,
        environment_snapshot_id="ENV-A",
        evaluation_set_sha256="a" * 64,
        protocol_version="PROTO-v1",
        system_id="improved_v2",
    )


def _probe_algorithm() -> dict[str, Any]:
    labels = ["relevant", "irrelevant", "partial", "undecidable"]
    weights = {
        "relevant": [2.0, -0.5, -0.3, -0.2],
        "irrelevant": [-0.5, 2.0, -0.3, -0.2],
        "partial": [-0.3, -0.3, 2.0, -0.2],
        "undecidable": [-0.2, -0.2, -0.3, 2.0],
    }
    bias = {label: 0.0 for label in labels}
    return {"labels": labels, "weights": weights, "bias": bias}


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    probe = _probe_algorithm()
    labels = probe["labels"]
    weights = probe["weights"]
    bias = probe["bias"]

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("parity_fields_count", len(PARITY_FIELDS), 4))
    cases.append(_case("required_result_fields_count",
                       len(RESULT_REQUIRED_FIELDS), 8))
    cases.append(_case("statuses_allowed",
                       {STATUS_SUCCESS, STATUS_FAILED}, set(ALLOWED_STATUSES)))

    # --- 哈希 / 文本 / 数值内核：已知参考值 ---
    cases.append(_case("sha256_text_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_text_empty", sha256_text(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_matches_io",
                       sha256_text("kitten"),
                       io.sha256_bytes(b"kitten")))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal",
                       levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty",
                       levenshtein("", "abc"), 3))
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96),
                       0.9750021, tolerance=1e-6))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("chi2_sf_df1_critical", chi2_sf_df1(3.84146),
                       0.05, tolerance=1e-4))
    cases.append(_case("percentile_median", percentile([1, 2, 3, 4, 5], 0.5),
                       3.0))
    cases.append(_case("percentile_quarter", percentile([0, 10], 0.25), 2.5))
    cases.append(_case("percentile_min", percentile([4, 1, 9], 0.0), 1.0))
    cases.append(_case("percentile_max", percentile([4, 1, 9], 1.0), 9.0))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a \t b\n c  "), "a b c"))

    # --- softmax / 线性代数 / 确定性种子 ---
    cases.append(_case("softmax_equal", softmax([0.0, 0.0], 1.0),
                       [0.5, 0.5]))
    soft = softmax([1000.0, 1001.0], 1.0)
    cases.append(_case("softmax_large_stable_sum", round(sum(soft), 9), 1.0))
    cases.append(_case("softmax_all_finite",
                       all(math.isfinite(v) for v in soft), True))
    cases.append(_case("dot_product_known", dot_product([1, 2, 3], [4, 5, 6]),
                       32.0))
    cases.append(_case("linear_scores_length",
                       len(linear_scores([1, 0, 0, 0], weights, bias, labels)),
                       len(labels)))
    cases.append(_case("linear_scores_relevant_top",
                       argmax_index(linear_scores([3, 0, 0, 0], weights,
                                                  bias, labels)), 0))
    cases.append(_case("argmax_index", argmax_index([1.0, 3.0, 2.0]), 1))
    cases.append(_case("argmax_tie_first", argmax_index([2.0, 2.0, 1.0]), 0))
    cases.append(_case("seeded_delta_same_seed",
                       seeded_bias_delta(7, 4, 0.05),
                       seeded_bias_delta(7, 4, 0.05)))
    cases.append(_case("seeded_delta_diff_seed",
                       seeded_bias_delta(7, 4, 0.5)
                       != seeded_bias_delta(8, 4, 0.5), True))
    cases.append(_case("seeded_delta_length",
                       len(seeded_bias_delta(1, 5, 0.1)), 5))

    # --- 特征向量校验（真实失败样本来源） ---
    cases.append(_case("validate_feature_ok",
                       validate_feature_vector([1.0, 2.0, 3.0, 4.0], 4),
                       [1.0, 2.0, 3.0, 4.0]))
    cases.append(_case("validate_feature_none_raises",
                       _expect_raises(
                           lambda: validate_feature_vector(None, 4),
                           InvalidFeatureVectorError), True))
    cases.append(_case("validate_feature_empty_raises",
                       _expect_raises(
                           lambda: validate_feature_vector([], 4),
                           InvalidFeatureVectorError), True))
    cases.append(_case("validate_feature_dim_raises",
                       _expect_raises(
                           lambda: validate_feature_vector([1.0, 2.0], 4),
                           InvalidFeatureVectorError), True))
    cases.append(_case("validate_feature_nan_raises",
                       _expect_raises(
                           lambda: validate_feature_vector(
                               [1.0, float("nan"), 3.0, 4.0], 4),
                           InvalidFeatureVectorError), True))

    # --- 改进算法：真实执行、确定性、枚举内 ---
    pred_a = improve_predict([3.0, 0.1, 0.1, 0.1], weights, bias, labels,
                             seed=11, temperature=1.0, delta_scale=0.05,
                             feature_dim=4)
    pred_b = improve_predict([3.0, 0.1, 0.1, 0.1], weights, bias, labels,
                             seed=11, temperature=1.0, delta_scale=0.05,
                             feature_dim=4)
    cases.append(_case("improve_predict_label_in_enum",
                       pred_a[0] in labels, True))
    cases.append(_case("improve_predict_deterministic_same_seed",
                       pred_a, pred_b))
    cases.append(_case("improve_predict_score_in_unit_interval",
                       0.0 < pred_a[1] <= 1.0, True))
    cases.append(_case("improve_predict_probabilities_sum",
                       round(sum(pred_a[2]), 9) if pred_a[2] else 0.0,
                       1.0, tolerance=1e-6))
    cases.append(_case("improve_predict_invalid_raises",
                       _expect_raises(
                           lambda: improve_predict(None, weights, bias, labels,
                                                   seed=11, temperature=1.0,
                                                   delta_scale=0.05,
                                                   feature_dim=4),
                           InvalidFeatureVectorError), True))

    # --- 规范化哈希：稳定、可区分 ---
    raw_a = [{"sample_id": "S1", "features": [1.0, 2.0], "gold_label": "x"}]
    raw_b = [{"sample_id": "S1", "features": [1.0, 2.1], "gold_label": "x"}]
    cases.append(_case("eval_hash_stable",
                       canonical_evaluation_set_hash(raw_a),
                       canonical_evaluation_set_hash(list(raw_a))))
    cases.append(_case("eval_hash_changes_on_edit",
                       canonical_evaluation_set_hash(raw_a)
                       != canonical_evaluation_set_hash(raw_b), True))
    cases.append(_case("eval_hash_is_sha256",
                       bool(SHA256_RE.match(
                           canonical_evaluation_set_hash(raw_a))), True))
    cases.append(_case("sample_hash_stable",
                       sample_input_hash(raw_a[0]),
                       sample_input_hash(dict(raw_a[0]))))
    cases.append(_case("canonical_json_sorted_keys",
                       canonical_json({"b": 1, "a": 2}),
                       json.dumps({"b": 1, "a": 2}, ensure_ascii=False,
                                  sort_keys=True)))

    # --- 核心投影 / 聚合复算（已知公式结果） ---
    core = result_core_projection({
        "sample_id": "S1", "input_sha256": "h", "output": "x", "score": 0.9,
        "correct": True, "status": STATUS_SUCCESS, "system_id": "sys",
        "elapsed_ms": 12.3, "recorded_at_utc": "ts", "error": "",
        "probabilities": [0.9],
    })
    cases.append(_case("core_projection_excludes_elapsed",
                       "elapsed_ms" in core, False))
    cases.append(_case("core_projection_excludes_timestamp",
                       "recorded_at_utc" in core, False))
    cases.append(_case("core_projection_keeps_status",
                       core.get("status"), STATUS_SUCCESS))
    rows = [
        {"sample_id": "A", "status": STATUS_SUCCESS, "correct": True,
         "output": "x", "score": 0.8, "error": ""},
        {"sample_id": "B", "status": STATUS_SUCCESS, "correct": False,
         "output": "y", "score": 0.6, "error": ""},
        {"sample_id": "C", "status": STATUS_FAILED, "correct": None,
         "output": None, "score": None, "error": "dimension_mismatch"},
    ]
    agg = recompute_aggregate(rows)
    cases.append(_case("recompute_total", agg.total, 3))
    cases.append(_case("recompute_success", agg.success, 2))
    cases.append(_case("recompute_failed", agg.failed, 1))
    cases.append(_case("recompute_conservation",
                       agg.total == agg.success + agg.failed, True))
    cases.append(_case("recompute_accuracy_formula", agg.accuracy, 0.5))
    cases.append(_case("recompute_mean_confidence", agg.mean_confidence, 0.7))
    cases.append(_case("recompute_failure_reasons",
                       agg.failure_reasons.get("dimension_mismatch"), 1))
    cases.append(_case("recompute_per_output", agg.per_output.get("x"), 1))

    # --- 两系统运行条件一致性校验 ---
    base_cond = _probe_conditions()
    parity_ok = compute_condition_parity(base_cond, _probe_conditions(),
                                         BASELINE_SOURCE_DECLARED)
    cases.append(_case("parity_all_match_ok", parity_ok.ok, True))
    cases.append(_case("parity_all_match_no_mismatch",
                       parity_ok.mismatch_fields, []))
    cases.append(_case("parity_comparison_count",
                       len(parity_ok.comparisons), len(PARITY_FIELDS)))
    for name in PARITY_FIELDS:
        altered = _probe_conditions()
        setattr(altered, name, "DIFFERENT_VALUE")
        bad = compute_condition_parity(base_cond, altered,
                                       BASELINE_SOURCE_UPSTREAM)
        cases.append(_case(f"parity_mismatch_{name}",
                           (not bad.ok) and (name in bad.mismatch_fields),
                           True))
    cases.append(_case("parity_rejects_unknown_source",
                       _expect_raises(
                           lambda: compute_condition_parity(
                               base_cond, base_cond, "unknown_source"),
                           AlgorithmConfigError), True))
    cases.append(_case("parity_seed_string_compare",
                       compute_condition_parity(base_cond, base_cond,
                                                BASELINE_SOURCE_DECLARED)
                       .comparisons[0].match, True))

    # --- 环境 / 协议引用悬空校验 ---
    env_reg = {"ENV-A": {"python_version": "3.13.12"}}
    proto_reg = {"PROTO-v1": {"rounds": 3}}
    resolved = validate_environment_refs(base_cond, env_reg, proto_reg)
    cases.append(_case("env_ref_resolves",
                       resolved["environment"].get("python_version"),
                       "3.13.12"))
    dangling = _probe_conditions()
    dangling.environment_snapshot_id = "ENV-MISSING"
    cases.append(_case("env_ref_dangling_raises",
                       _expect_raises(
                           lambda: validate_environment_refs(
                               dangling, env_reg, proto_reg),
                           DanglingEnvironmentRefError), True))
    dangling2 = _probe_conditions()
    dangling2.protocol_version = "PROTO-MISSING"
    cases.append(_case("protocol_ref_dangling_raises",
                       _expect_raises(
                           lambda: validate_environment_refs(
                               dangling2, env_reg, proto_reg),
                           DanglingEnvironmentRefError), True))

    # --- 守恒 / 逐 ID 覆盖 / 哈希链 ---
    s_a = EvalSample("A", [1.0, 2.0, 3.0, 4.0], "x", "easy")
    s_b = EvalSample("B", None, "y", "corrupt")
    samples = [s_a, s_b]
    raws = [s_a.to_dict(), s_b.to_dict()]
    results = [
        SampleResult(sample_id="A", input_sha256=sample_input_hash(raws[0]),
                     status=STATUS_SUCCESS),
        SampleResult(sample_id="B", input_sha256=sample_input_hash(raws[1]),
                     status=STATUS_FAILED),
    ]
    cons = evaluate_conservation(results, samples, raws)
    cases.append(_case("conservation_ok", cons["ok"], True))
    cases.append(_case("conservation_success_failed",
                       (cons["success"], cons["failed"]), (1, 1)))
    missing = evaluate_conservation(results[:1], samples, raws)
    cases.append(_case("conservation_detects_missing_id", missing["ok"], False))
    cases.append(_case("conservation_reports_id_coverage",
                       "id_coverage_mismatch" in missing["issues"], True))
    chain = build_hash_chain([r.to_dict() for r in results])
    cases.append(_case("hash_chain_length", len(chain), len(results)))
    cases.append(_case("hash_chain_reproducible",
                       chain, build_hash_chain([r.to_dict() for r in results])))
    cases.append(_case("hash_chain_prev_links",
                       chain[1]["prev_hash"] == chain[0]["hash"], True))

    # --- 时间戳校验 ---
    cases.append(_case("iso_utc_valid",
                       is_iso_utc("2026-11-15T12:00:00+00:00"), True))
    cases.append(_case("iso_utc_reject_naive",
                       is_iso_utc("2026-11-15T12:00:00"), False))
    cases.append(_case("iso_utc_reject_garbage",
                       is_iso_utc("not-a-time"), False))

    # --- parse_conditions / effective_config ---
    cases.append(_case("parse_conditions_valid",
                       parse_conditions(
                           {"seed": 5, "environment_snapshot_id": "E",
                            "evaluation_set_sha256": "h",
                            "protocol_version": "P", "system_id": "S"},
                           where="probe").seed, 5))
    cases.append(_case("parse_conditions_missing_raises",
                       _expect_raises(
                           lambda: parse_conditions({"seed": 1}, where="probe"),
                           AlgorithmConfigError), True))
    cfg = effective_config(_CfgProbe())
    cases.append(_case("effective_config_default_temperature",
                       cfg["temperature"], DEFAULT_TEMPERATURE))
    cases.append(_case("effective_config_default_seed",
                       cfg["seed"], DEFAULT_SEED))
    cfg2 = effective_config(_CfgProbe({"058_temperature": 2.5}))
    cases.append(_case("effective_config_overridable", cfg2["temperature"], 2.5))
    cases.append(_case("effective_config_rejects_bad_temp",
                       _expect_raises(
                           lambda: effective_config(
                               _CfgProbe({"058_temperature": -1.0})),
                           AlgorithmConfigError), True))

    # --- dataclass JSON 往返一致（6 个模型） ---
    cases.append(_case("eval_sample_roundtrip",
                       EvalSample.from_dict(s_a.to_dict()).to_dict(),
                       s_a.to_dict()))
    cases.append(_case("eval_sample_none_features_roundtrip",
                       EvalSample.from_dict(s_b.to_dict()).to_dict(),
                       s_b.to_dict()))
    cases.append(_case("run_conditions_roundtrip",
                       RunConditions.from_dict(base_cond.to_dict()).to_dict(),
                       base_cond.to_dict()))
    comp = ConditionComparison("seed", "1", "1", True)
    cases.append(_case("condition_comparison_roundtrip",
                       ConditionComparison.from_dict(comp.to_dict()).to_dict(),
                       comp.to_dict()))
    cases.append(_case("condition_parity_roundtrip",
                       ConditionParity.from_dict(parity_ok.to_dict()).to_dict(),
                       parity_ok.to_dict()))
    sr = SampleResult(sample_id="A", input_sha256="h", output="x",
                      score=0.75, correct=True, status=STATUS_SUCCESS,
                      elapsed_ms=1.25, system_id="sys",
                      recorded_at_utc="2026-11-15T12:00:00+00:00",
                      error="", probabilities=[0.75, 0.25])
    cases.append(_case("sample_result_roundtrip",
                       SampleResult.from_dict(sr.to_dict()).to_dict(),
                       sr.to_dict()))
    cases.append(_case("aggregate_metrics_roundtrip",
                       AggregateMetrics.from_dict(agg.to_dict()).to_dict(),
                       agg.to_dict()))

    # --- 渲染函数结构可回读 ---
    cases.append(_case("render_jsonl_records_length",
                       len(render_jsonl_records(results)), len(results)))
    cases.append(_case("render_result_rows_has_required_fields",
                       all(k in render_result_rows(results)[0]
                           for k in RESULT_REQUIRED_FIELDS), True))
    cases.append(_case("render_self_test_payload_total",
                       render_self_test_payload(cases)["total"], len(cases)))
    mini_main = {
        "generated_at_utc": "2026-11-15T12:00:00+00:00",
        "evaluation_set_id": "EVAL-PROBE", "evaluation_set_size": 1,
        "evaluation_set_sha256": "h", "system_id": "sys",
        "baseline_condition_source": BASELINE_SOURCE_DECLARED,
        "upstream_057_available": False,
        "condition_parity": parity_ok.to_dict(),
        "improved_run_conditions": base_cond.to_dict(),
        "environment_reference": env_reg["ENV-A"],
        "protocol_reference": proto_reg["PROTO-v1"],
        "aggregate": agg.to_dict(),
        "results": [sr.to_dict()], "results_sha256": "h",
        "hash_chain": chain, "determinism": {"byte_identical": True,
                                             "reruns": 2},
        "conservation": cons,
    }
    report = render_markdown(mini_main)
    cases.append(_case("render_markdown_contains_table",
                       "|" in report, True))
    cases.append(_case("render_markdown_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:8] in report, True))
    cases.append(_case("render_markdown_contains_sample_id",
                       sr.sample_id in report, True))

    # --- 057 上游运行信息提取与交叉核对（纯函数，含上游缺失形态） ---
    up_payload = {
        "seed": 20261115,
        "environment": {"snapshot_id": "ENV-057-CPU-01"},
        "protocol": {"protocol_ref": "PROTO-057-FROZEN-01"},
        "results_sha256": "ab" * 32,
    }
    obs = extract_upstream_conditions(up_payload)
    cases.append(_case("upstream_extract_seed", obs["seed"], 20261115))
    cases.append(_case("upstream_extract_env",
                       obs["environment_snapshot_id"], "ENV-057-CPU-01"))
    cases.append(_case("upstream_extract_protocol",
                       obs["protocol_version"], "PROTO-057-FROZEN-01"))
    cases.append(_case("upstream_extract_no_eval_sha",
                       obs["exposes_evaluation_set_sha256"], False))
    aligned = RunConditions(
        seed=20261115, environment_snapshot_id="ENV-057-CPU-01",
        evaluation_set_sha256="h" * 64,
        protocol_version="PROTO-057-FROZEN-01", system_id="s")
    cross_ok = cross_check_upstream(obs, aligned)
    cases.append(_case("upstream_cross_check_all_match",
                       cross_ok["all_observed_match"], True))
    cases.append(_case("upstream_cross_check_no_mismatch",
                       cross_ok["mismatches"], []))
    misaligned = RunConditions(
        seed=999, environment_snapshot_id="ENV-OTHER",
        evaluation_set_sha256="h" * 64,
        protocol_version="PROTO-OTHER", system_id="s")
    cross_bad = cross_check_upstream(obs, misaligned)
    cases.append(_case("upstream_cross_check_detects_mismatch",
                       len(cross_bad["mismatches"]), 3))
    cases.append(_case("upstream_extract_missing_payload",
                       extract_upstream_conditions(None)["seed"], None))
    cases.append(_case("upstream_extract_ref_fallback",
                       extract_upstream_conditions({
                           "reference_resolution": {
                               "environment_snapshot": {"ref_id": "E2"},
                               "protocol": {"ref_id": "P2"},
                           },
                       })["environment_snapshot_id"], "E2"))
    cases.append(_case("upstream_extract_config_seed_fallback",
                       extract_upstream_conditions({
                           "config": {"seed": 42},
                       })["seed"], 42))
    return cases


# ---------------------------------------------------------------------------
# 7. Step058：全量真实执行、一致性校验、确定性重跑、复算与验收
# ---------------------------------------------------------------------------


class Step058(Step):
    """058 improved_full_run：改进版全量运行的真实实现。"""

    SPEC_NUM = 58  # 与 steps_data.py 的 num=58 对应（审计按字面量校验）
    requires_human = False
    description = ("在两系统运行条件逐字段一致的前提下，对同一评估集全量真实执行"
                   "改进算法，保留失败样本、逐条记录、确定性重跑并复算聚合")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.dataset: ImprovedDataset | None = None
        self.computed_eval_sha = ""
        self.improved: RunConditions | None = None
        self.baseline: RunConditions | None = None
        self.baseline_resolution: dict[str, Any] = {}
        self.parity: ConditionParity | None = None
        self.resolved_refs: dict[str, Any] = {}
        self.results: list[SampleResult] = []
        self.aggregate: AggregateMetrics | None = None
        self.conservation: dict[str, Any] = {}
        self.determinism: dict[str, Any] = {}
        self.hash_chain: list[dict[str, Any]] = []
        self.results_sha256 = ""
        self.selftest_results: list[dict[str, Any]] = []

    def _execute_all(self, seed: int) -> list[SampleResult]:
        """对评估集每一条样本真实执行改进算法（全量、无抽样、无兜底）。

        逐条测量真实耗时、记录 UTC 时间戳；无效特征向量被真实捕获为失败样本
        并保留，不跳过、不丢弃。
        """
        dataset = self.dataset
        assert dataset is not None
        algorithm = dataset.algorithm
        labels = dataset.labels
        weights = algorithm["weights"]
        bias = algorithm["bias"]
        temperature = float(algorithm["temperature"])
        delta_scale = float(algorithm["seed_delta_scale"])
        threshold = float(algorithm["score_threshold"])
        feature_dim = int(algorithm["feature_dim"])
        system_id = self.improved.system_id if self.improved else ""
        digits = int(dataset.config["confidence_digits"])
        results: list[SampleResult] = []
        for index, sample in enumerate(dataset.samples):
            raw = dataset.raw_samples[index]
            input_hash = sample_input_hash(raw)
            started = time.perf_counter()
            status = STATUS_SUCCESS
            output: Any = None
            score: Any = None
            correct: Any = None
            probabilities: Any = None
            error = ""
            try:
                label, confidence, probs = improve_predict(
                    sample.features, weights, bias, labels,
                    seed=seed, temperature=temperature,
                    delta_scale=delta_scale, feature_dim=feature_dim)
                output = label
                score = round(confidence, digits)
                correct = (label == sample.gold_label)
                probabilities = [round(p, digits) for p in probs]
                if confidence < threshold:
                    error = "below_score_threshold"
            except InvalidFeatureVectorError as exc:
                status = STATUS_FAILED
                error = str(exc)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            results.append(SampleResult(
                sample_id=sample.sample_id,
                input_sha256=input_hash,
                output=output,
                score=score,
                correct=correct,
                status=status,
                elapsed_ms=round(elapsed_ms, 6),
                system_id=system_id,
                recorded_at_utc=io.utc_now_iso(),
                error=error,
                probabilities=probabilities,
            ))
        return results

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.dataset = load_dataset(self.ctx)

        # 评估集 SHA-256 由输入原始样本真实计算，不抄任何声明值。
        self.computed_eval_sha = canonical_evaluation_set_hash(
            self.dataset.raw_samples)
        self.improved = build_improved_conditions(self.dataset,
                                                  self.computed_eval_sha)

        # 基线条件来源：057 可选上游交叉核对；缺失则回退输入声明并如实记录。
        self.baseline_resolution = resolve_baseline(self.ctx, self.dataset)
        self.baseline = self.baseline_resolution["baseline"]

        # 环境 / 协议引用：任一悬空即抛异常，判不合格。
        self.resolved_refs = validate_environment_refs(
            self.improved, self.dataset.environment_registry,
            self.dataset.protocol_registry)

        # 两系统运行条件一致性：四个字段逐字段比对，任一不一致即显式拦截。
        self.parity = compute_condition_parity(
            self.improved, self.baseline,
            self.baseline_resolution["source"])
        if not self.parity.ok:
            raise RunConditionMismatchError(
                "两系统运行条件不一致，显式拦截并判不合格："
                + ", ".join(self.parity.mismatch_fields))

        # 固定种子确定性重跑：两次全量执行，比对核心结果字节级一致。
        seed = self.improved.seed
        first = self._execute_all(seed)
        second = self._execute_all(seed)
        core_first = canonical_json([result_core_projection(r) for r in first])
        core_second = canonical_json([result_core_projection(r) for r in second])
        self.determinism = {
            "byte_identical": core_first == core_second,
            "first_core_sha256": io.sha256_bytes(
                core_first.encode(io.ENCODING)),
            "second_core_sha256": io.sha256_bytes(
                core_second.encode(io.ENCODING)),
            "seed": seed,
            "reruns": 2,
        }
        if not self.determinism["byte_identical"]:
            raise DeterminismError("固定种子确定性重跑核心结果不是字节级一致")

        self.results = first

        # 全量守恒 + 逐 ID 覆盖 + 输入哈希复核。
        self.conservation = evaluate_conservation(
            self.results, self.dataset.samples, self.dataset.raw_samples)
        if not self.conservation["ok"]:
            raise EvaluationSetError(
                "全量守恒/逐 ID 覆盖不通过："
                + ", ".join(self.conservation["issues"]))

        # 从逐条结果真实复算聚合指标。
        self.aggregate = recompute_aggregate(
            [r.to_dict() for r in self.results])

        # 结果 SHA-256 与逐条哈希链（均可从落盘 JSONL 复核重算）。
        core_all = [result_core_projection(r) for r in self.results]
        self.results_sha256 = io.sha256_bytes(
            canonical_json(core_all).encode(io.ENCODING))
        self.hash_chain = build_hash_chain(
            [r.to_dict() for r in self.results])

        written = self._write()
        return self.ctx.result(
            artifacts=written,
            metrics={
                "evaluation_set_id": self.dataset.evaluation_set_id,
                "evaluation_set_size": len(self.dataset.samples),
                "evaluation_set_sha256": self.computed_eval_sha,
                "total": self.aggregate.total,
                "success": self.aggregate.success,
                "failed": self.aggregate.failed,
                "accuracy_recomputed": self.aggregate.accuracy,
                "condition_parity_ok": self.parity.ok,
                "condition_parity_mismatch_fields":
                    list(self.parity.mismatch_fields),
                "baseline_condition_source":
                    self.baseline_resolution["source"],
                "upstream_057_available":
                    self.baseline_resolution["upstream_057_available"],
                "determinism_byte_identical":
                    self.determinism["byte_identical"],
                "results_sha256": self.results_sha256,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("改进算法对同一评估集全量逐条真实执行；两系统运行条件四字段"
                  "逐字段一致后方放行；失败样本保留并计数；聚合与哈希均由逐条"
                  "结果复算，不代写结论"),
        )

    def _write(self) -> list[Any]:
        """写主产物 + 结构化/明细/复算/核验/自测/Markdown 多格式产物。

        聚合复算与结果 SHA-256 复核都在落盘后从 JSONL 读回独立进行，并写入
        058_aggregate_recompute.json，供 acceptance() 再次核对。
        """
        assert self.dataset is not None
        assert self.aggregate is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        main = render_main_payload(self)
        written.append(store.write_json(ARTIFACT_MAIN, main))
        written.append(store.write_jsonl(
            ARTIFACT_JSONL, render_jsonl_records(self.results)))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_result_rows(self.results),
            fieldnames=list(RESULT_FIELDS)))

        # 落盘后从 JSONL 逐条读回，独立复算聚合与结果 SHA-256。
        rows = io.read_jsonl(store.resolve(ARTIFACT_JSONL))
        recomputed = recompute_aggregate(rows)
        recomputed_sha = io.sha256_bytes(
            canonical_json([result_core_projection(r) for r in rows])
            .encode(io.ENCODING))
        written.append(store.write_json(
            ARTIFACT_AGGREGATE,
            render_aggregate_recompute_payload(
                self.aggregate, recomputed, rows,
                recomputed_sha, self.results_sha256)))

        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(self)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_text(
            ARTIFACT_MD, render_markdown(main)))
        return written

    def _checks(self) -> list[Check]:
        """把 058 验收标准逐条转成基于产物内容 / 真实复算的可复核断言。"""
        checks: list[Check] = []
        store = self.store
        dataset = self.dataset
        if dataset is None:
            return [Check("dataset_loaded", False, "输入未装载")]
        try:
            main = store.read_json(ARTIFACT_MAIN)
        except (OSError, ValueError):
            return [Check("main_artifact_readable", False,
                          "主产物不可读", ARTIFACT_MAIN)]
        results_payload = main.get("results", [])
        aggregate = main.get("aggregate", {})
        expected_ids = {s.sample_id for s in dataset.samples}

        checks.append(Check(
            "main_artifact_schema_complete",
            all(k in main for k in (
                "generated_at_utc", "improved_run_conditions",
                "baseline_conditions", "condition_parity", "aggregate",
                "results", "results_sha256", "determinism", "conservation")),
            "主产物关键字段齐备", ARTIFACT_MAIN))

        checks.append(Check(
            "full_coverage_no_sampling",
            len(results_payload) == len(dataset.samples)
            == len(dataset.raw_samples),
            f"逐条结果 {len(results_payload)} 条，评估集 "
            f"{len(dataset.samples)} 条，全量无抽样",
            ARTIFACT_MAIN))

        got_ids = {r.get("sample_id") for r in results_payload}
        checks.append(Check(
            "per_id_coverage_exact",
            bool(expected_ids) and got_ids == expected_ids
            and len(results_payload) == len(got_ids),
            f"结果 ID 集合与评估集一致，唯一数 {len(got_ids)}",
            ARTIFACT_JSONL))

        checks.append(Check(
            "status_conservation_total_eq_success_plus_failed",
            aggregate.get("total") == aggregate.get("success", 0)
            + aggregate.get("failed", 0) == len(results_payload),
            f"total={aggregate.get('total')} = "
            f"success={aggregate.get('success')} + failed={aggregate.get('failed')}",
            ARTIFACT_MAIN))

        failed_rows = [r for r in results_payload
                       if r.get("status") == STATUS_FAILED]
        checks.append(Check(
            "failed_samples_preserved_and_counted",
            len(failed_rows) == dataset.expected_failures
            and bool(failed_rows)
            and all(r.get("error") for r in failed_rows),
            f"失败样本 {len(failed_rows)} 条，声明 {dataset.expected_failures} 条，"
            "均保留且带失败原因",
            ARTIFACT_JSONL))

        checks.append(Check(
            "per_result_fields_complete",
            bool(results_payload) and all(
                all(k in r for k in RESULT_REQUIRED_FIELDS)
                for r in results_payload),
            f"每条结果均含 {len(RESULT_REQUIRED_FIELDS)} 项必需字段",
            ARTIFACT_JSONL))

        expected_hash = {
            str(raw.get("sample_id", "")): sample_input_hash(raw)
            for raw in dataset.raw_samples}
        checks.append(Check(
            "input_hashes_reproducible",
            bool(results_payload) and all(
                r.get("input_sha256") == expected_hash.get(r.get("sample_id"))
                for r in results_payload),
            "逐条输入 SHA-256 均可由原始样本重算一致",
            ARTIFACT_JSONL))

        parity = main.get("condition_parity", {})
        comparisons = parity.get("comparisons", [])
        checks.append(Check(
            "condition_parity_all_four_fields_match",
            parity.get("ok") is True
            and len(comparisons) == len(PARITY_FIELDS)
            and all(c.get("match") for c in comparisons),
            "两系统种子/环境快照/评估集 SHA-256/协议版本四字段全部一致",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "condition_parity_field_set_exact",
            {c.get("field") for c in comparisons} == set(PARITY_FIELDS),
            "一致性校验覆盖且仅覆盖四个规定字段",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "baseline_source_recorded_truthfully",
            main.get("baseline_condition_source") in ALLOWED_BASELINE_SOURCES
            and isinstance(main.get("upstream_057_available"), bool),
            f"基线来源={main.get('baseline_condition_source')}，"
            f"上游057可用={main.get('upstream_057_available')}",
            ARTIFACT_VERIFICATION))

        cross = main.get("upstream_cross_check", {})
        cross_comps = cross.get("comparisons", [])
        cross_fields = {c.get("field") for c in cross_comps}
        cross_statuses = {c.get("status") for c in cross_comps}
        legal_status = {
            "match", "mismatch", "not_observed_upstream",
            "upstream_exposes_eval_set_sha256",
            "upstream_does_not_expose_eval_set_sha256_declared_authoritative",
        }
        checks.append(Check(
            "upstream_cross_check_recorded_completely",
            (not main.get("upstream_057_available"))
            or ({"seed", "environment_snapshot_id", "protocol_version",
                 "evaluation_set_sha256"}.issubset(cross_fields)
                and bool(cross_statuses)
                and cross_statuses.issubset(legal_status)),
            f"与 057 交叉核对覆盖 {len(cross_comps)} 项，"
            f"不一致字段 {cross.get('mismatches', [])}",
            ARTIFACT_VERIFICATION))

        env_ok = (
            main.get("improved_run_conditions", {}).get(
                "environment_snapshot_id") in dataset.environment_registry
            and bool(main.get("environment_reference")))
        checks.append(Check(
            "environment_reference_not_dangling",
            bool(env_ok),
            "环境快照 ID 可在登记表解析到真实条目（非悬空）",
            ARTIFACT_VERIFICATION))

        proto_ok = (
            main.get("improved_run_conditions", {}).get(
                "protocol_version") in dataset.protocol_registry
            and bool(main.get("protocol_reference")))
        checks.append(Check(
            "protocol_reference_not_dangling",
            bool(proto_ok),
            "协议版本可在登记表解析到真实条目（非悬空）",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "utc_timestamps_valid",
            is_iso_utc(main.get("generated_at_utc"))
            and all(is_iso_utc(r.get("recorded_at_utc"))
                    for r in results_payload),
            "主产物与每条结果均为合法 UTC 时间戳",
            ARTIFACT_MAIN))

        determinism = main.get("determinism", {})
        checks.append(Check(
            "determinism_rerun_byte_identical",
            determinism.get("byte_identical") is True
            and determinism.get("first_core_sha256")
            == determinism.get("second_core_sha256")
            and determinism.get("reruns") == 2,
            "固定种子两次全量重跑核心结果字节级一致",
            ARTIFACT_VERIFICATION))

        rows = io.read_jsonl(store.resolve(ARTIFACT_JSONL))
        recomputed = recompute_aggregate(rows)
        checks.append(Check(
            "aggregate_recomputed_from_per_sample_rows",
            recomputed.to_dict() == aggregate,
            "从落盘 JSONL 逐条读回独立复算聚合指标与主产物一致",
            ARTIFACT_AGGREGATE))

        recomputed_sha = io.sha256_bytes(
            canonical_json([result_core_projection(r) for r in rows])
            .encode(io.ENCODING))
        checks.append(Check(
            "results_sha256_reproducible",
            recomputed_sha == main.get("results_sha256"),
            "结果 SHA-256 可由逐条核心投影复核重算一致",
            ARTIFACT_AGGREGATE))

        chain = main.get("hash_chain", [])
        recomputed_chain = build_hash_chain(rows)
        checks.append(Check(
            "hash_chain_reproducible",
            bool(chain) and len(chain) == len(rows)
            and chain == recomputed_chain,
            "逐条结果哈希链可由落盘 JSONL 完整复算",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "evaluation_set_sha256_recomputed",
            main.get("improved_run_conditions", {}).get(
                "evaluation_set_sha256") == self.computed_eval_sha
            and main.get("baseline_conditions", {}).get(
                "evaluation_set_sha256") == self.computed_eval_sha
            and bool(SHA256_RE.match(self.computed_eval_sha or "")),
            "两系统评估集 SHA-256 均等于真实计算值",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "jsonl_and_csv_row_count_match_total",
            len(rows) == aggregate.get("total")
            and len(io.read_csv(store.resolve(ARTIFACT_CSV)))
            == aggregate.get("total"),
            "JSONL / CSV 明细行数均等于聚合 total",
            ARTIFACT_CSV))

        checks.append(Check(
            "multi_format_artifacts_present",
            all(store.exists(a) for a in (
                ARTIFACT_MAIN, ARTIFACT_JSONL, ARTIFACT_CSV,
                ARTIFACT_AGGREGATE, ARTIFACT_VERIFICATION,
                ARTIFACT_SELFTEST, ARTIFACT_MD)),
            "主产物/明细/复算/核验/自测/Markdown 多格式产物齐备",
            ARTIFACT_MD))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))

        report = store.read_text(ARTIFACT_MD) \
            if store.exists(ARTIFACT_MD) else ""
        checks.append(Check(
            "markdown_report_states_acceptance_and_ids",
            bool(report)
            and spec_of(STEP_NUM).acceptance[:8] in report
            and all(sid in report for sid in expected_ids),
            "Markdown 报告回写验收标准并覆盖全部样本 ID",
            ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step058


# ---------------------------------------------------------------------------
# 8. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 058 improved_full_run：改进版全量运行与条件一致性校验")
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
