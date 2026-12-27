# -*- coding: utf-8 -*-
"""步骤 060/100 · ablation_study（消融研究）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 消融实验：去掉关键模块分别跑
    输入  : 046 改进实现（本步以 060_input.json 提供模块清单、评估集与主实验条件）
    输出  : 消融结果矩阵
    产物  : outputs/060_ablation.json
    验收  : 每个关键模块一次消融；其余条件与主实验一致；模块清单预先声明

本模块把"消融研究"落实成一件真实、有限、可复算的软件工作：

    * **模块清单预先声明**：模块 ID 列表在声明记录里冻结，并对整个列表做
      SHA-256 指纹（顺序敏感）。声明时间 ``declared_at_utc`` 必须严格早于
      每一个消融配置的运行时间戳，程序逐条 parse 并比较；运行期的活跃模块
      集合必须是指纹清单的子集，出现任何未声明模块即显式拦截。
    * **每个关键模块恰好一次消融**：代码按冻结清单程序化枚举组合
      ``full`` + 逐个 ``remove-one``，配置数必须守恒为 ``模块数 + 1``；
      缺项、重复、多余的移除项都会被判不合格。
    * **其余条件与主实验一致**：种子 / 评估集 SHA-256 / 环境快照 ID /
      协议版本 / 超参数逐项比对，评估集 SHA-256 由原始样本真实重算而非抄
      声明值；任一字段不同即显式拦截并判不合格。
    * **真实逐条运行**：每个配置在真实评估集上逐条执行线性打分 + 模块偏置
      + 温度 softmax + argmax，固定种子确定性重跑两次并比对字节级一致；
      主指标（成功样本上的正确率）从逐条结果复算，不写死任何数字。
    * **贡献度可复算**：贡献度 = full 主指标 − 该模块消融主指标，含符号、
      相对比例、与 full 的差值；负贡献 / 意外提升被显式标注，不隐藏。
    * **结果哈希链**：所有配置逐条结果串成 SHA-256 链，落盘后从 JSONL 读回
      独立复算聚合、哈希链、结果指纹与贡献度，写入可复核文件。
    * **多格式渲染**：JSON 主产物 + 消融结果表 CSV + 逐条明细 CSV +
      逐条 JSONL + Markdown 报告 + 核验/复算/自测 JSON。

它明确不做、也绝不伪装做的事：
    * 不代写研究结论、不捏造指标数值；所有指标由逐条运行结果复算得到。
    * 不把合成自检数据冒充真实证据：selftest 产物带 data_origin 标记，
      且材料只放在 ``selftest_inputs/060_input.json``。
    * 不放宽一致性：条件不一致时直接判不合格，而不是"忽略差异继续跑"。
    * 不隐藏负贡献：消融后指标高于 full 的配置会被标注为意外提升。
    * 不假装程序能替人批准实验方案；本步 requires_human = False，只产出
      可复核的消融矩阵供研究者判读。

模块自包含：除执行框架外仅用标准库；文本规范化、数值内核、组合枚举、
时间校验、条件比对、哈希链、渲染与自测均在本文件内联实现，可直接单跑：

    python 060_ablation_study/s060_ablation_study.py --self-test
    python 060_ablation_study/s060_ablation_study.py --selftest
    python -m research_agent run 60 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（060_ablation_study/），不是 Python 包。
# 加入项目根，使 `python 060_ablation_study/s060_ablation_study.py --self-test`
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

STEP_NUM = 60
SLUG = "ablation_study"

# 主产物名 = spec_of(60).artifact_rel，写到 self.store（步骤 outputs/ 目录）。
ARTIFACT_MAIN = "060_ablation.json"
ARTIFACT_RESULTS_JSONL = "060_ablation_sample_results.jsonl"
ARTIFACT_TABLE_CSV = "060_ablation_table.csv"
ARTIFACT_DETAIL_CSV = "060_ablation_detail.csv"
ARTIFACT_CONTRIB_JSON = "060_contributions.json"
ARTIFACT_VERIFICATION = "060_verification.json"
ARTIFACT_RECOMPUTE = "060_recompute.json"
ARTIFACT_SELFTEST = "060_self_test.json"
ARTIFACT_MD = "060_ablation.md"

INPUT_NAME = "060_input"
# 058 improved_full_run 是本步口径里的"主实验"；可选读取用于交叉核对血缘。
UPSTREAM_MAIN_EXPERIMENT_NUM = 58

PRIMARY_METRIC_LABEL = "accuracy_over_successful"
FULL_CONFIG_ID = "CFG_FULL"
REMOVE_CONFIG_PREFIX = "CFG_RM_"

# 一致性比对的四个规定字段 + 超参数（params 用规范化 JSON 整体比对）。
PARITY_FIELDS = (
    "seed",
    "environment_snapshot_id",
    "evaluation_set_sha256",
    "protocol_version",
)

STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
VALID_STATUSES = frozenset({STATUS_SUCCESS, STATUS_FAILED})

SIGN_POSITIVE = "positive"
SIGN_NEGATIVE = "negative"
SIGN_ZERO = "zero"
VALID_SIGNS = frozenset({SIGN_POSITIVE, SIGN_NEGATIVE, SIGN_ZERO})

FLAG_POSITIVE = "positive_contribution"
FLAG_NEGATIVE = "negative_contribution"
FLAG_ZERO = "zero_contribution"
FLAG_NON_POSITIVE = "non_positive_contribution"
FLAG_UNEXPECTED_GAIN = "unexpected_gain"
FLAG_REFERENCE = "reference_full"
NON_POSITIVE_FLAGS = frozenset({
    FLAG_NEGATIVE, FLAG_ZERO, FLAG_NON_POSITIVE, FLAG_UNEXPECTED_GAIN,
})

DEFAULT_CONFIDENCE_DIGITS = 6
DEFAULT_DETERMINISM_RERUNS = 2
DEFAULT_CONTRIBUTION_EPSILON = 1e-9
DEFAULT_TIMING_TOLERANCE_SECONDS = 0.0
DEFAULT_SEED_DELTA_SCALE = 0.02
DEFAULT_TEMPERATURE = 1.0
DEFAULT_SCORE_THRESHOLD = 0.0

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
UTC_OFFSET_RE = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")
MODULE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{1,63}$")
CONFIG_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{1,63}$")
WHITESPACE_RE = re.compile(r"\s+")

# 指纹前缀把"模块清单"与其他哈希用途在域上分开，避免跨用途碰撞误判。
MODULE_LIST_FINGERPRINT_DOMAIN = "ABLATION_MODULE_LIST_V1"
CONFIG_SET_FINGERPRINT_DOMAIN = "ABLATION_CONFIG_SET_V1"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ModuleDeclarationError(ValueError):
    """模块清单预声明不合规（缺字段、重复 ID、ID 非法、指纹不匹配）。"""


class TimestampOrderError(ValueError):
    """声明时间未严格早于所有消融运行时间戳。"""


class UndeclaredModuleError(ValueError):
    """运行期出现了未在冻结清单里声明的模块 ID。"""


class AblationConservationError(ValueError):
    """消融组合守恒被破坏（配置数 != 模块数+1、缺项、重复、多余移除）。"""


class ConditionMismatchError(ValueError):
    """消融运行条件与主实验逐项比对不一致。"""


class EvaluationSetError(ValueError):
    """评估集缺失、非法或真实 SHA-256 与声明不一致。"""


class AlgorithmConfigError(ValueError):
    """算法配置（权重/标签/温度/特征维度）不合规。"""


class IntegrityError(RuntimeError):
    """确定性重跑或结果哈希链/复算完整性失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class ModuleDecl:
    """一个预先声明的关键模块。

    ``bias_delta`` 是该模块启用时对各类别线性打分的加性贡献；消融（移除）
    该模块即去掉这份贡献。它是真实计算参数，不是结果数值。
    """

    module_id: str = ""
    description: str = ""
    stage: str = ""
    bias_delta: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "description": self.description,
            "stage": self.stage,
            "bias_delta": {str(k): float(v) for k, v in self.bias_delta.items()},
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ModuleDecl":
        raw_delta = payload.get("bias_delta", {})
        delta = ({str(k): float(v) for k, v in raw_delta.items()}
                 if isinstance(raw_delta, Mapping) else {})
        return cls(
            module_id=str(payload.get("module_id", "")),
            description=str(payload.get("description", "")),
            stage=str(payload.get("stage", "")),
            bias_delta=delta,
        )

    def bias_vector(self, labels: Sequence[str]) -> list[float]:
        """按 labels 顺序展开偏置向量；未声明的类别按 0 处理。"""
        return [float(self.bias_delta.get(label, 0.0)) for label in labels]


@dataclass
class DeclarationRecord:
    """模块清单预声明记录（含冻结指纹）。

    ``fingerprint`` 由代码对 ``module_ids`` 真实计算得到；输入若另行给出
    ``declared_fingerprint``，则两者必须一致，否则视为清单被改动而拦截。
    """

    declaration_id: str = ""
    declared_at_utc: str = ""
    frozen: bool = True
    module_ids: list[str] = field(default_factory=list)
    fingerprint: str = ""
    declared_fingerprint: str = ""
    modules: list[ModuleDecl] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration_id": self.declaration_id,
            "declared_at_utc": self.declared_at_utc,
            "frozen": bool(self.frozen),
            "module_ids": list(self.module_ids),
            "fingerprint": self.fingerprint,
            "declared_fingerprint": self.declared_fingerprint,
            "modules": [m.to_dict() for m in self.modules],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeclarationRecord":
        ids = payload.get("module_ids", [])
        modules_raw = payload.get("modules", [])
        return cls(
            declaration_id=str(payload.get("declaration_id", "")),
            declared_at_utc=str(payload.get("declared_at_utc", "")),
            frozen=bool(payload.get("frozen", True)),
            module_ids=[str(x) for x in ids] if isinstance(ids, (list, tuple)) else [],
            fingerprint=str(payload.get("fingerprint", "")),
            declared_fingerprint=str(payload.get("declared_fingerprint", "")),
            modules=[ModuleDecl.from_dict(m) if isinstance(m, Mapping)
                     else ModuleDecl(module_id=str(m))
                     for m in modules_raw]
            if isinstance(modules_raw, (list, tuple)) else [],
        )

    @property
    def module_count(self) -> int:
        return len(self.module_ids)


@dataclass
class RunConditions:
    """一组运行条件。``params`` 收纳需逐项比对的超参数。"""

    seed: int = 0
    environment_snapshot_id: str = ""
    evaluation_set_sha256: str = ""
    protocol_version: str = ""
    system_id: str = ""
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": int(self.seed),
            "environment_snapshot_id": self.environment_snapshot_id,
            "evaluation_set_sha256": self.evaluation_set_sha256,
            "protocol_version": self.protocol_version,
            "system_id": self.system_id,
            "params": dict(self.params),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunConditions":
        raw_params = payload.get("params", {})
        return cls(
            seed=int(payload.get("seed", 0)),
            environment_snapshot_id=str(payload.get("environment_snapshot_id", "")),
            evaluation_set_sha256=str(payload.get("evaluation_set_sha256", "")),
            protocol_version=str(payload.get("protocol_version", "")),
            system_id=str(payload.get("system_id", "")),
            params=dict(raw_params) if isinstance(raw_params, Mapping) else {},
        )

    def field_value(self, name: str) -> str:
        """取一个比对字段的字符串化值，用于逐项比对。"""
        return str(getattr(self, name, ""))


@dataclass
class ConditionComparison:
    """单个条件字段在主实验与某消融运行间的比对结果。"""

    field: str = ""
    main_value: str = ""
    run_value: str = ""
    match: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "main_value": self.main_value,
            "run_value": self.run_value,
            "match": bool(self.match),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionComparison":
        return cls(
            field=str(payload.get("field", "")),
            main_value=str(payload.get("main_value", "")),
            run_value=str(payload.get("run_value", "")),
            match=bool(payload.get("match", False)),
        )


@dataclass
class EvalSample:
    """评估集里的单条样本；``features`` 保留原始值用于真实校验。"""

    sample_id: str = ""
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
class SampleResult:
    """一个配置在一条样本上的真实运行结果。

    ``elapsed_ms`` / ``recorded_at_utc`` 是观测字段，不进入确定性核心投影，
    因此不会影响固定种子重跑的字节级一致性判定。
    """

    config_id: str = ""
    removed_module_id: str = ""
    active_module_ids: list[str] = field(default_factory=list)
    sample_id: str = ""
    input_sha256: str = ""
    output: Any = None
    score: Any = None
    correct: Any = None
    status: str = STATUS_FAILED
    error: str = ""
    system_id: str = ""
    elapsed_ms: float = 0.0
    recorded_at_utc: str = ""
    probabilities: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_id": self.config_id,
            "removed_module_id": self.removed_module_id,
            "active_module_ids": list(self.active_module_ids),
            "sample_id": self.sample_id,
            "input_sha256": self.input_sha256,
            "output": self.output,
            "score": self.score,
            "correct": self.correct,
            "status": self.status,
            "error": self.error,
            "system_id": self.system_id,
            "elapsed_ms": float(self.elapsed_ms),
            "recorded_at_utc": self.recorded_at_utc,
            "probabilities": self.probabilities,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SampleResult":
        active = payload.get("active_module_ids", [])
        score = payload.get("score")
        correct = payload.get("correct")
        probs = payload.get("probabilities")
        return cls(
            config_id=str(payload.get("config_id", "")),
            removed_module_id=str(payload.get("removed_module_id", "")),
            active_module_ids=[str(x) for x in active]
            if isinstance(active, (list, tuple)) else [],
            sample_id=str(payload.get("sample_id", "")),
            input_sha256=str(payload.get("input_sha256", "")),
            output=payload.get("output"),
            score=(None if score is None else float(score)),
            correct=(None if correct is None else bool(correct)),
            status=str(payload.get("status", STATUS_FAILED)),
            error=str(payload.get("error", "")),
            system_id=str(payload.get("system_id", "")),
            elapsed_ms=float(payload.get("elapsed_ms", 0.0)),
            recorded_at_utc=str(payload.get("recorded_at_utc", "")),
            probabilities=(None if probs is None
                           else [float(x) for x in probs]),
        )


@dataclass
class AblationConfig:
    """一个消融配置：full 或 remove-one。"""

    config_id: str = ""
    removed_module_id: str = ""
    active_module_ids: list[str] = field(default_factory=list)
    run_at_utc: str = ""
    conditions: RunConditions = field(default_factory=RunConditions)
    is_full: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_id": self.config_id,
            "removed_module_id": self.removed_module_id,
            "active_module_ids": list(self.active_module_ids),
            "run_at_utc": self.run_at_utc,
            "conditions": self.conditions.to_dict(),
            "is_full": bool(self.is_full),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AblationConfig":
        active = payload.get("active_module_ids", [])
        cond = payload.get("conditions", {})
        return cls(
            config_id=str(payload.get("config_id", "")),
            removed_module_id=str(payload.get("removed_module_id", "")),
            active_module_ids=[str(x) for x in active]
            if isinstance(active, (list, tuple)) else [],
            run_at_utc=str(payload.get("run_at_utc", "")),
            conditions=RunConditions.from_dict(cond)
            if isinstance(cond, Mapping) else RunConditions(),
            is_full=bool(payload.get("is_full", False)),
        )


@dataclass
class ConfigMetrics:
    """从某配置的逐条结果真实复算得到的聚合指标。"""

    config_id: str = ""
    removed_module_id: str = ""
    is_full: bool = False
    total: int = 0
    success: int = 0
    failed: int = 0
    correct: int = 0
    incorrect: int = 0
    primary_metric: float = 0.0
    mean_confidence: float = 0.0
    row_count: int = 0
    per_output: dict[str, int] = field(default_factory=dict)
    failure_reasons: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_id": self.config_id,
            "removed_module_id": self.removed_module_id,
            "is_full": bool(self.is_full),
            "total": int(self.total),
            "success": int(self.success),
            "failed": int(self.failed),
            "correct": int(self.correct),
            "incorrect": int(self.incorrect),
            "primary_metric": float(self.primary_metric),
            "mean_confidence": float(self.mean_confidence),
            "row_count": int(self.row_count),
            "per_output": dict(self.per_output),
            "failure_reasons": dict(self.failure_reasons),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfigMetrics":
        per = payload.get("per_output", {})
        reasons = payload.get("failure_reasons", {})
        return cls(
            config_id=str(payload.get("config_id", "")),
            removed_module_id=str(payload.get("removed_module_id", "")),
            is_full=bool(payload.get("is_full", False)),
            total=int(payload.get("total", 0)),
            success=int(payload.get("success", 0)),
            failed=int(payload.get("failed", 0)),
            correct=int(payload.get("correct", 0)),
            incorrect=int(payload.get("incorrect", 0)),
            primary_metric=float(payload.get("primary_metric", 0.0)),
            mean_confidence=float(payload.get("mean_confidence", 0.0)),
            row_count=int(payload.get("row_count", 0)),
            per_output={str(k): int(v) for k, v in per.items()}
            if isinstance(per, Mapping) else {},
            failure_reasons={str(k): int(v) for k, v in reasons.items()}
            if isinstance(reasons, Mapping) else {},
        )


@dataclass
class Contribution:
    """一个模块的消融贡献度（可复算）。

    ``signed_delta`` = full 主指标 − 消融主指标（贡献度，含符号）；
    ``delta_vs_full`` = 消融主指标 − full 主指标（消融结果表里"与 full 差值"）；
    ``relative_ratio`` = signed_delta / full 主指标；``flags`` 显式标注
    负贡献 / 零贡献 / 意外提升，绝不隐藏。
    """

    module_id: str = ""
    config_id: str = ""
    full_metric: float = 0.0
    ablated_metric: float = 0.0
    signed_delta: float = 0.0
    delta_vs_full: float = 0.0
    relative_ratio: float = 0.0
    sign: str = SIGN_ZERO
    flags: list[str] = field(default_factory=list)
    row_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "config_id": self.config_id,
            "full_metric": float(self.full_metric),
            "ablated_metric": float(self.ablated_metric),
            "signed_delta": float(self.signed_delta),
            "delta_vs_full": float(self.delta_vs_full),
            "relative_ratio": float(self.relative_ratio),
            "sign": self.sign,
            "flags": list(self.flags),
            "row_count": int(self.row_count),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Contribution":
        flags = payload.get("flags", [])
        return cls(
            module_id=str(payload.get("module_id", "")),
            config_id=str(payload.get("config_id", "")),
            full_metric=float(payload.get("full_metric", 0.0)),
            ablated_metric=float(payload.get("ablated_metric", 0.0)),
            signed_delta=float(payload.get("signed_delta", 0.0)),
            delta_vs_full=float(payload.get("delta_vs_full", 0.0)),
            relative_ratio=float(payload.get("relative_ratio", 0.0)),
            sign=str(payload.get("sign", SIGN_ZERO)),
            flags=[str(x) for x in flags]
            if isinstance(flags, (list, tuple)) else [],
            row_count=int(payload.get("row_count", 0)),
        )

    @property
    def is_non_positive(self) -> bool:
        return self.sign in (SIGN_NEGATIVE, SIGN_ZERO)


@dataclass
class HashLink:
    """结果哈希链的一环。"""

    index: int = 0
    config_id: str = ""
    sample_id: str = ""
    hash: str = ""
    prev_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": int(self.index),
            "config_id": self.config_id,
            "sample_id": self.sample_id,
            "hash": self.hash,
            "prev_hash": self.prev_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HashLink":
        return cls(
            index=int(payload.get("index", 0)),
            config_id=str(payload.get("config_id", "")),
            sample_id=str(payload.get("sample_id", "")),
            hash=str(payload.get("hash", "")),
            prev_hash=str(payload.get("prev_hash", "")),
        )


class AblationDataset:
    """装载后的输入容器（普通类，不伪装成可往返的 dataclass）。

    同时保留 ``raw_samples``（输入原始 dict 列表，用于规范化哈希）与
    ``samples``（规范化后的 EvalSample，用于逐条执行），两者顺序一一对应。
    """

    def __init__(
        self,
        *,
        evaluation_set_id: str,
        notice: str,
        synthetic: bool,
        primary_metric_name: str,
        declaration: DeclarationRecord,
        labels: list[str],
        algorithm: dict[str, Any],
        raw_samples: list[dict[str, Any]],
        samples: list[EvalSample],
        main_experiment: RunConditions,
        declared_runs: list[AblationConfig],
        environment_registry: dict[str, Any],
        protocol_registry: dict[str, Any],
        expected_failures: int,
        config: dict[str, Any],
        upstream_cross_check: dict[str, Any],
    ) -> None:
        self.evaluation_set_id = evaluation_set_id
        self.notice = notice
        self.synthetic = synthetic
        self.primary_metric_name = primary_metric_name
        self.declaration = declaration
        self.labels = labels
        self.algorithm = algorithm
        self.raw_samples = raw_samples
        self.samples = samples
        self.main_experiment = main_experiment
        self.declared_runs = declared_runs
        self.environment_registry = environment_registry
        self.protocol_registry = protocol_registry
        self.expected_failures = expected_failures
        self.config = config
        self.upstream_cross_check = upstream_cross_check


# ---------------------------------------------------------------------------
# 3. 数值 / 文本 / 哈希内核（全部本文件内联实现，标准库为主）
# ---------------------------------------------------------------------------


def canonical_json(obj: Any) -> str:
    """规范化 JSON（排序键、紧凑输出），用于所有可复核哈希。

    与 research_agent.io.dumps_json(pretty=False) 完全一致：sort_keys=True、
    ensure_ascii=False。这样外部用 json.dumps 也能重算同一哈希。
    """
    return io.dumps_json(obj, pretty=False)


def sha256_text(text: str) -> str:
    """对字符串做 SHA-256（标准库 hashlib），用于自测已知参考值。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（用于自测已知参考值）。"""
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
    """每个类别的基础线性打分 W·x + b。"""
    scores: list[float] = []
    for label in labels:
        weight = weights[label]
        scores.append(dot_product(weight, vector) + float(bias.get(label, 0.0)))
    return scores


def argmax_index(values: Sequence[float]) -> int:
    """返回最大值下标；平局取第一个，保证确定性。"""
    if not values:
        raise AlgorithmConfigError("argmax 需要非空序列")
    best = 0
    for index in range(1, len(values)):
        if values[index] > values[best]:
            best = index
    return best


def seeded_bias_delta(seed: int, dim: int, scale: float) -> list[float]:
    """由固定种子派生的确定性类别偏置校准量。

    同种子 -> 完全相同的 delta；这让"固定种子确定性重跑字节一致"是一次
    真实计算性质，而不是把结果写死后假装可复现。
    """
    rng = __import__("random").Random(int(seed))
    return [round((rng.random() * 2.0 - 1.0) * float(scale), 12)
            for _ in range(int(dim))]


def validate_feature_vector(features: Any, feature_dim: int) -> list[float]:
    """校验单条特征向量；无效即抛 AlgorithmConfigError（真实失败样本来源）。

    校验规则：必须是非空序列、长度等于 feature_dim、每个分量为有限数值。
    不在此处"修补"数据，只如实判定。
    """
    if features is None:
        raise AlgorithmConfigError("missing_feature_vector")
    if isinstance(features, bool) or not isinstance(features, (list, tuple)):
        raise AlgorithmConfigError("non_sequence_feature_vector")
    if len(features) == 0:
        raise AlgorithmConfigError("empty_feature_vector")
    if len(features) != int(feature_dim):
        raise AlgorithmConfigError("dimension_mismatch")
    vector: list[float] = []
    for value in features:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AlgorithmConfigError("non_numeric_feature")
        number = float(value)
        if not math.isfinite(number):
            raise AlgorithmConfigError("non_finite_feature")
        vector.append(number)
    return vector


def canonical_evaluation_set_hash(raw_samples: Sequence[Mapping[str, Any]]) -> str:
    """对完整评估集（输入原始 dict 列表）做规范化 SHA-256。

    该值代表"所有消融配置在同一份评估集上运行"的可复核指纹。换一条样本、
    换一个顺序、换一个数值，指纹都会变化，从而在一致性校验里被拦截。
    """
    return io.sha256_bytes(canonical_json(list(raw_samples)).encode(io.ENCODING))


def sample_input_hash(raw_sample: Mapping[str, Any]) -> str:
    """对单条样本输入做规范化 SHA-256，写入逐条结果并可复核重算。"""
    return io.sha256_bytes(canonical_json(dict(raw_sample)).encode(io.ENCODING))


# ---------------------------------------------------------------------------
# 4. 模块清单预声明：冻结指纹、时间先后、未声明模块拦截
# ---------------------------------------------------------------------------


def module_list_fingerprint(module_ids: Sequence[str]) -> str:
    """对模块 ID 列表做顺序敏感的 SHA-256 冻结指纹。

    顺序也是冻结的一部分：调整声明顺序同样会改变指纹，从而被交叉核对拦截。
    """
    body = MODULE_LIST_FINGERPRINT_DOMAIN + "|" + canonical_json(list(module_ids))
    return io.sha256_bytes(body.encode(io.ENCODING))


def config_set_fingerprint(config_ids: Sequence[str]) -> str:
    """对配置 ID 集合做规范化 SHA-256（用于组合守恒的可复核指纹）。"""
    body = CONFIG_SET_FINGERPRINT_DOMAIN + "|" + canonical_json(sorted(config_ids))
    return io.sha256_bytes(body.encode(io.ENCODING))


def is_iso_utc(value: Any) -> bool:
    """校验字符串是带 UTC 偏移且可被 fromisoformat 解析的时间戳。"""
    if not isinstance(value, str) or not value:
        return False
    if not UTC_OFFSET_RE.search(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def parse_utc(value: Any) -> datetime:
    """把带 UTC 偏移的时间戳解析为 aware datetime；非法即抛 TimestampOrderError。"""
    if not is_iso_utc(value):
        raise TimestampOrderError(f"非法 UTC 时间戳: {value!r}")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise TimestampOrderError(f"时间戳缺 UTC 偏移: {value!r}")
    return parsed.astimezone(timezone.utc)


def validate_declaration_record(record: DeclarationRecord) -> dict[str, Any]:
    """校验预声明记录本身：ID 合法、无重复、非空、frozen、指纹自洽。

    返回结构化校验结果；调用方据 ``ok`` 决定是否拦截。
    """
    issues: list[str] = []
    if not record.declaration_id.strip():
        issues.append("declaration_id_empty")
    if not record.frozen:
        issues.append("declaration_not_frozen")
    if not record.module_ids:
        issues.append("module_ids_empty")
    if any(not MODULE_ID_RE.match(mid) for mid in record.module_ids):
        issues.append("module_id_illegal")
    if len(set(record.module_ids)) != len(record.module_ids):
        issues.append("module_id_duplicate")
    module_ids_from_objects = [m.module_id for m in record.modules]
    if module_ids_from_objects and module_ids_from_objects != record.module_ids:
        issues.append("module_objects_mismatch_ids")
    computed = module_list_fingerprint(record.module_ids)
    if record.declared_fingerprint and record.declared_fingerprint != computed:
        issues.append("declared_fingerprint_mismatch")
    if record.fingerprint and record.fingerprint != computed:
        issues.append("fingerprint_mismatch")
    return {
        "ok": not issues,
        "issues": issues,
        "computed_fingerprint": computed,
        "module_count": len(record.module_ids),
        "frozen": bool(record.frozen),
    }


def validate_declaration_timing(declared_at_utc: str,
                                run_timestamps: Sequence[str]) -> dict[str, Any]:
    """程序化校验：声明时间严格早于每一个消融运行时间戳。

    任一运行时间戳非法、或 <= 声明时间，都会进入 ``violations``；调用方据此
    显式拦截并判不合格。返回记录里保留解析后的秒数差，便于人工复核。
    """
    violations: list[str] = []
    parsed_runs: list[str] = []
    declared = parse_utc(declared_at_utc)
    for index, raw in enumerate(run_timestamps):
        if not is_iso_utc(raw):
            violations.append(f"run[{index}]_invalid_timestamp")
            continue
        run_time = parse_utc(raw)
        parsed_runs.append(run_time.isoformat())
        delta_seconds = (run_time - declared).total_seconds()
        if delta_seconds <= DEFAULT_TIMING_TOLERANCE_SECONDS:
            violations.append(f"run[{index}]_not_after_declaration")
    return {
        "ok": not violations and bool(run_timestamps),
        "declared_at_utc": declared.isoformat(),
        "run_count": len(run_timestamps),
        "parsed_run_timestamps_utc": parsed_runs,
        "violations": violations,
        "all_runs_strictly_after_declaration": not violations,
    }


def validate_no_undeclared_modules(declared_ids: Sequence[str],
                                   observed_ids: Sequence[str],
                                   *, where: str) -> dict[str, Any]:
    """运行期模块集合必须是冻结清单的子集；出现未声明模块即记录违规。"""
    declared_set = set(declared_ids)
    observed = list(observed_ids)
    undeclared = sorted({mid for mid in observed if mid not in declared_set})
    return {
        "ok": not undeclared,
        "where": where,
        "declared_count": len(declared_set),
        "observed_count": len(observed),
        "undeclared_module_ids": undeclared,
    }


# ---------------------------------------------------------------------------
# 5. 组合枚举与守恒（full + 逐个 remove-one）
# ---------------------------------------------------------------------------


def enumerate_expected_configs(module_ids: Sequence[str]) -> list[dict[str, Any]]:
    """按冻结清单程序化枚举期望消融组合：1 个 full + N 个 remove-one。

    这是"每个关键模块一次消融"的真实实现：配置数恒为 ``模块数 + 1``，
    每个模块恰好作为 removed_module_id 出现一次。返回的每一项含
    config_id / removed_module_id / active_module_ids / is_full。
    """
    expected: list[dict[str, Any]] = []
    expected.append({
        "config_id": FULL_CONFIG_ID,
        "removed_module_id": "",
        "active_module_ids": list(module_ids),
        "is_full": True,
    })
    for index, module_id in enumerate(module_ids, 1):
        active = [mid for mid in module_ids if mid != module_id]
        expected.append({
            "config_id": f"{REMOVE_CONFIG_PREFIX}{index:02d}",
            "removed_module_id": module_id,
            "active_module_ids": active,
            "is_full": False,
        })
    return expected


def validate_config_conservation(configs: Sequence[AblationConfig],
                                 module_ids: Sequence[str]) -> dict[str, Any]:
    """校验声明的消融运行与程序化枚举的组合完全守恒。

    检查项：
      * 配置数 == 模块数 + 1；
      * 恰有一个 full（removed_module_id 为空、is_full=True）；
      * 每个模块恰好被移除一次（缺项 / 重复都会列出）；
      * 配置 ID 不重复且与枚举出的 ID 集合一致；
      * 每个配置的 active 集合等于"清单 - 移除项"；
      * 每个配置的 active 集合不含未声明模块。
    任一不符 -> ok=False，调用方显式拦截并判不合格。
    """
    issues: list[str] = []
    expected = enumerate_expected_configs(module_ids)
    expected_ids = {item["config_id"] for item in expected}
    actual_ids = [c.config_id for c in configs]

    if len(configs) != len(module_ids) + 1:
        issues.append("run_count_not_module_count_plus_one")
    if len(actual_ids) != len(set(actual_ids)):
        issues.append("duplicate_config_id")
    if set(actual_ids) != expected_ids:
        issues.append("config_id_set_mismatch")

    full_runs = [c for c in configs if c.is_full or not c.removed_module_id]
    if len(full_runs) != 1:
        issues.append("full_config_not_exactly_one")
    elif not full_runs[0].is_full or full_runs[0].removed_module_id:
        issues.append("full_config_flags_inconsistent")

    removed_counter: dict[str, int] = {}
    for config in configs:
        if config.removed_module_id:
            removed_counter[config.removed_module_id] = (
                removed_counter.get(config.removed_module_id, 0) + 1)
    missing = [mid for mid in module_ids if removed_counter.get(mid, 0) == 0]
    repeated = sorted(mid for mid, cnt in removed_counter.items() if cnt > 1)
    extra = sorted(mid for mid in removed_counter if mid not in set(module_ids))
    if missing:
        issues.append("missing_remove_one_for_modules")
    if repeated:
        issues.append("duplicate_remove_one")
    if extra:
        issues.append("removed_undeclared_module")

    declared_set = set(module_ids)
    for config in configs:
        expected_active = [mid for mid in module_ids
                           if mid != config.removed_module_id]
        if set(config.active_module_ids) != set(expected_active):
            issues.append(f"active_set_mismatch:{config.config_id}")
        if any(mid not in declared_set for mid in config.active_module_ids):
            issues.append(f"active_has_undeclared:{config.config_id}")

    return {
        "ok": not issues,
        "issues": issues,
        "module_count": len(module_ids),
        "expected_run_count": len(module_ids) + 1,
        "actual_run_count": len(configs),
        "conservation_formula": "runs == modules + 1",
        "missing_remove_one": missing,
        "duplicate_remove_one": repeated,
        "removed_undeclared_module": extra,
        "removed_counter": dict(sorted(removed_counter.items())),
        "config_set_fingerprint": config_set_fingerprint(actual_ids),
    }


# ---------------------------------------------------------------------------
# 6. 条件一致性（其余条件与主实验一致）
# ---------------------------------------------------------------------------


def compare_conditions(main: RunConditions, run: RunConditions,
                        *, where: str) -> dict[str, Any]:
    """逐字段比对主实验条件与某消融运行条件。

    四个规定字段逐一比较；``params`` 用规范化 JSON 整体比较（字典顺序无关、
    数值敏感）。任一字段不同即 ``ok=False`` 并列出 ``mismatch_fields``。
    """
    comparisons: list[ConditionComparison] = []
    for name in PARITY_FIELDS:
        main_value = main.field_value(name)
        run_value = run.field_value(name)
        comparisons.append(ConditionComparison(
            field=name, main_value=main_value, run_value=run_value,
            match=(main_value == run_value),
        ))
    main_params = canonical_json(main.params)
    run_params = canonical_json(run.params)
    comparisons.append(ConditionComparison(
        field="params", main_value=main_params, run_value=run_params,
        match=(main_params == run_params),
    ))
    mismatches = [c.field for c in comparisons if not c.match]
    return {
        "ok": not mismatches,
        "where": where,
        "compared_fields": list(PARITY_FIELDS) + ["params"],
        "comparisons": [c.to_dict() for c in comparisons],
        "mismatch_fields": mismatches,
    }


def validate_environment_refs(conditions: RunConditions,
                              environment_registry: Mapping[str, Any],
                              protocol_registry: Mapping[str, Any]) -> dict[str, Any]:
    """解析环境快照 ID 与协议版本引用；任一悬空即抛 ConditionMismatchError。"""
    env_id = conditions.environment_snapshot_id
    protocol = conditions.protocol_version
    if env_id not in environment_registry:
        raise ConditionMismatchError(f"环境快照引用悬空: {env_id}")
    if protocol not in protocol_registry:
        raise ConditionMismatchError(f"协议版本引用悬空: {protocol}")
    return {
        "environment": dict(environment_registry[env_id]),
        "protocol": dict(protocol_registry[protocol]),
    }


# ---------------------------------------------------------------------------
# 7. 逐条预测、聚合复算、贡献度与哈希链
# ---------------------------------------------------------------------------


def module_aggregate_bias(modules: Sequence[ModuleDecl],
                          active_ids: Sequence[str],
                          labels: Sequence[str]) -> list[float]:
    """聚合激活模块的偏置向量（按 labels 顺序求和）。

    移除一个模块即让它不出现在 ``active_ids``，这份聚合里就少一项贡献，
    从而真实改变打分与预测，而不是把结果写死。
    """
    active_set = set(active_ids)
    aggregate = [0.0 for _ in labels]
    for module in modules:
        if module.module_id not in active_set:
            continue
        vector = module.bias_vector(labels)
        for index in range(len(labels)):
            aggregate[index] += vector[index]
    return aggregate


def ablation_predict(features: Any, weights: Mapping[str, Sequence[float]],
                     bias: Mapping[str, float], labels: Sequence[str],
                     module_bias: Sequence[float], *, seed: int,
                     temperature: float, delta_scale: float,
                     feature_dim: int) -> tuple[str, float, list[float]]:
    """某消融配置在单条样本上的真实预测。

    打分 = W·x + b + 固定种子校准量 + 激活模块聚合偏置；经温度 softmax 后
    取 argmax。返回 (预测标签, 置信分数=最大概率, 完整概率向量)。特征无效时
    由 validate_feature_vector 抛出领域异常，调用方记为失败样本。
    """
    vector = validate_feature_vector(features, feature_dim)
    base = linear_scores(vector, weights, bias, labels)
    seeded = seeded_bias_delta(seed, len(labels), delta_scale)
    if len(module_bias) != len(labels):
        raise AlgorithmConfigError("模块偏置向量长度与标签数不一致")
    calibrated = [base[i] + seeded[i] + module_bias[i]
                  for i in range(len(labels))]
    probabilities = softmax(calibrated, temperature)
    index = argmax_index(probabilities)
    return labels[index], probabilities[index], probabilities


def result_core_projection(row: Any) -> dict[str, Any]:
    """逐条结果的确定性核心投影：排除观测/派生字段。

    既接受 SampleResult，也接受从 JSONL 读回的 dict，保证内存与磁盘复算一致。
    """
    data = row.to_dict() if isinstance(row, SampleResult) else dict(row)
    return {
        "config_id": data.get("config_id"),
        "removed_module_id": data.get("removed_module_id"),
        "sample_id": data.get("sample_id"),
        "input_sha256": data.get("input_sha256"),
        "output": data.get("output"),
        "score": data.get("score"),
        "correct": data.get("correct"),
        "status": data.get("status"),
    }


def recompute_config_metrics(rows: Sequence[Mapping[str, Any]], *,
                             config_id: str, removed_module_id: str,
                             is_full: bool,
                             digits: int = DEFAULT_CONFIDENCE_DIGITS) -> ConfigMetrics:
    """从某配置的逐条结果真实复算聚合指标与主指标。

    total = 所有结果；success / failed 按 status；主指标只在成功样本里以
    correct 的真实布尔值计算；平均置信度只对有分数的成功样本计算。任何数值
    都不在别处写死。
    """
    total = len(rows)
    success_rows = [r for r in rows if r.get("status") == STATUS_SUCCESS]
    failed_rows = [r for r in rows if r.get("status") == STATUS_FAILED]
    correct = sum(1 for r in success_rows if r.get("correct") is True)
    incorrect = len(success_rows) - correct
    primary = (correct / len(success_rows)) if success_rows else 0.0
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
    return ConfigMetrics(
        config_id=config_id,
        removed_module_id=removed_module_id,
        is_full=is_full,
        total=total,
        success=len(success_rows),
        failed=len(failed_rows),
        correct=correct,
        incorrect=incorrect,
        primary_metric=round(primary, digits),
        mean_confidence=round(mean_confidence, digits),
        row_count=total,
        per_output=per_output,
        failure_reasons=failure_reasons,
    )


def contribution_sign(signed_delta: float, epsilon: float) -> str:
    """按贡献度符号分档：正 / 负 / 零（含浮点容差）。"""
    if signed_delta > epsilon:
        return SIGN_POSITIVE
    if signed_delta < -epsilon:
        return SIGN_NEGATIVE
    return SIGN_ZERO


def annotate_contribution(signed_delta: float, delta_vs_full: float,
                          epsilon: float) -> list[str]:
    """显式标注贡献性质，绝不隐藏负贡献 / 意外提升 / 零贡献。

    delta_vs_full > 0（消融后指标高于 full）标为意外提升 + 负贡献；
    否则按符号标注正 / 零 / 负贡献，非正贡献一律补 non_positive 标记。
    """
    flags: list[str] = []
    if delta_vs_full > epsilon:
        flags.append(FLAG_UNEXPECTED_GAIN)
        flags.append(FLAG_NEGATIVE)
        flags.append(FLAG_NON_POSITIVE)
        return flags
    sign = contribution_sign(signed_delta, epsilon)
    if sign == SIGN_POSITIVE:
        flags.append(FLAG_POSITIVE)
    elif sign == SIGN_ZERO:
        flags.append(FLAG_ZERO)
        flags.append(FLAG_NON_POSITIVE)
    else:
        flags.append(FLAG_NEGATIVE)
        flags.append(FLAG_NON_POSITIVE)
    return flags


def compute_contribution(full_metric: float, ablated_metric: float, *,
                         module_id: str, config_id: str, row_count: int,
                         epsilon: float = DEFAULT_CONTRIBUTION_EPSILON,
                         digits: int = DEFAULT_CONFIDENCE_DIGITS) -> Contribution:
    """贡献度 = full 主指标 − 消融主指标，含符号与相对比例，可复算。"""
    signed_delta = round(full_metric - ablated_metric, digits)
    delta_vs_full = round(ablated_metric - full_metric, digits)
    relative_ratio = (signed_delta / full_metric) if full_metric else 0.0
    sign = contribution_sign(signed_delta, epsilon)
    flags = annotate_contribution(signed_delta, delta_vs_full, epsilon)
    return Contribution(
        module_id=module_id,
        config_id=config_id,
        full_metric=round(full_metric, digits),
        ablated_metric=round(ablated_metric, digits),
        signed_delta=signed_delta,
        delta_vs_full=delta_vs_full,
        relative_ratio=round(relative_ratio, digits),
        sign=sign,
        flags=flags,
        row_count=int(row_count),
    )


def build_hash_chain(rows: Sequence[Mapping[str, Any]]) -> list[HashLink]:
    """逐条结果哈希链：每条 hash = SHA256(前一条 hash + 本条核心投影规范化)。

    覆盖所有配置的所有逐条结果；可从落盘的 JSONL 逐条读回独立重算，验证链
    未被改写或重排。
    """
    chain: list[HashLink] = []
    previous = ""
    for index, row in enumerate(rows):
        core = result_core_projection(row)
        digest = io.sha256_bytes(
            (previous + canonical_json(core)).encode(io.ENCODING))
        data = row.to_dict() if isinstance(row, SampleResult) else dict(row)
        chain.append(HashLink(
            index=index,
            config_id=str(data.get("config_id", "")),
            sample_id=str(data.get("sample_id", "")),
            hash=digest,
            prev_hash=previous,
        ))
        previous = digest
    return chain


def verify_hash_chain(chain: Sequence[HashLink],
                      rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """从逐条结果独立复算哈希链并逐环比对，返回可复核记录。"""
    recomputed = build_hash_chain(rows)
    issues: list[str] = []
    if len(chain) != len(rows):
        issues.append("chain_length_mismatch")
    if len(recomputed) != len(rows):
        issues.append("recomputed_length_mismatch")
    for index, (recorded, fresh) in enumerate(zip(chain, recomputed)):
        if recorded.hash != fresh.hash:
            issues.append(f"hash_mismatch@{index}")
        if recorded.prev_hash != fresh.prev_hash:
            issues.append(f"prev_link_mismatch@{index}")
    if recomputed and recomputed[0].prev_hash != "":
        issues.append("first_prev_not_empty")
    for index in range(1, len(recomputed)):
        if recomputed[index].prev_hash != recomputed[index - 1].hash:
            issues.append(f"broken_link@{index}")
    return {
        "ok": not issues,
        "issues": issues,
        "chain_length": len(chain),
        "row_count": len(rows),
        "tail_hash": recomputed[-1].hash if recomputed else "",
    }


def evaluate_row_conservation(rows: Sequence[Mapping[str, Any]],
                              samples: Sequence[EvalSample],
                              raw_samples: Sequence[Mapping[str, Any]],
                              config_count: int) -> dict[str, Any]:
    """全量守恒：每个配置都在每条样本上留下恰好一条结果，输入哈希可复核。"""
    issues: list[str] = []
    expected_ids = [s.sample_id for s in samples]
    expected_count = len(samples) * config_count
    if len(rows) != expected_count:
        issues.append("total_row_count_mismatch")
    expected_hash = {str(raw.get("sample_id", "")): sample_input_hash(raw)
                     for raw in raw_samples}
    hash_bad = [str(r.get("sample_id")) for r in rows
                if r.get("input_sha256") != expected_hash.get(str(r.get("sample_id")))]
    if hash_bad:
        issues.append("input_hash_mismatch")
    per_config: dict[str, list[str]] = {}
    for row in rows:
        per_config.setdefault(str(row.get("config_id")), []).append(
            str(row.get("sample_id")))
    for config_id, ids in per_config.items():
        if len(ids) != len(expected_ids):
            issues.append(f"coverage_count:{config_id}")
        if set(ids) != set(expected_ids) or len(ids) != len(set(ids)):
            issues.append(f"coverage_ids:{config_id}")
    return {
        "ok": not issues,
        "issues": issues,
        "expected_rows": expected_count,
        "actual_rows": len(rows),
        "config_count_seen": len(per_config),
        "input_hash_mismatches": hash_bad[:20],
        "per_config_counts": {k: len(v) for k, v in sorted(per_config.items())},
    }


# ---------------------------------------------------------------------------
# 8. 有效配置、输入装载与上游交叉核对
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数默认值（可被 ctx.config_value() 覆盖）。"""
    return {
        "confidence_digits": int(ctx.config_value(
            "confidence_digits", DEFAULT_CONFIDENCE_DIGITS)),
        "determinism_reruns": int(ctx.config_value(
            "determinism_reruns", DEFAULT_DETERMINISM_RERUNS)),
        "contribution_epsilon": float(ctx.config_value(
            "contribution_epsilon", DEFAULT_CONTRIBUTION_EPSILON)),
        "temperature": float(ctx.config_value(
            "temperature", DEFAULT_TEMPERATURE)),
        "seed_delta_scale": float(ctx.config_value(
            "seed_delta_scale", DEFAULT_SEED_DELTA_SCALE)),
        "score_threshold": float(ctx.config_value(
            "score_threshold", DEFAULT_SCORE_THRESHOLD)),
    }


def parse_algorithm(raw: Any) -> dict[str, Any]:
    """校验并规范化算法配置。"""
    if not isinstance(raw, Mapping):
        raise AlgorithmConfigError("algorithm 必须是对象")
    labels = raw.get("label_enum")
    if not isinstance(labels, (list, tuple)) or not labels \
            or any(not str(x).strip() for x in labels):
        raise AlgorithmConfigError("label_enum 必须是非空字符串数组")
    labels = [str(x) for x in labels]
    if len(set(labels)) != len(labels):
        raise AlgorithmConfigError("label_enum 含重复标签")
    feature_dim = int(raw.get("feature_dim", 0))
    if feature_dim <= 0:
        raise AlgorithmConfigError("feature_dim 必须为正")
    weights = raw.get("weights")
    if not isinstance(weights, Mapping):
        raise AlgorithmConfigError("weights 必须是对象")
    normalized_weights: dict[str, list[float]] = {}
    for label in labels:
        vector = weights.get(label)
        if not isinstance(vector, (list, tuple)) or len(vector) != feature_dim:
            raise AlgorithmConfigError(f"weights[{label}] 维度不合规")
        normalized_weights[label] = [float(v) for v in vector]
    raw_bias = raw.get("bias", {})
    normalized_bias = ({str(k): float(v) for k, v in raw_bias.items()}
                       if isinstance(raw_bias, Mapping) else {})
    temperature = float(raw.get("temperature", DEFAULT_TEMPERATURE))
    if temperature <= 0.0:
        raise AlgorithmConfigError("temperature 必须为正")
    return {
        "name": str(raw.get("name", "")),
        "label_enum": labels,
        "feature_dim": feature_dim,
        "weights": normalized_weights,
        "bias": normalized_bias,
        "temperature": temperature,
        "seed_delta_scale": float(raw.get("seed_delta_scale",
                                         DEFAULT_SEED_DELTA_SCALE)),
        "score_threshold": float(raw.get("score_threshold",
                                        DEFAULT_SCORE_THRESHOLD)),
    }


def parse_declaration(raw: Any) -> DeclarationRecord:
    """解析模块清单预声明，并真实计算冻结指纹。"""
    if not isinstance(raw, Mapping):
        raise ModuleDeclarationError("module_declaration 必须是对象")
    modules_raw = raw.get("modules")
    if not isinstance(modules_raw, (list, tuple)) or not modules_raw:
        raise ModuleDeclarationError("module_declaration.modules 必须是非空数组")
    modules: list[ModuleDecl] = []
    for index, item in enumerate(modules_raw):
        if not isinstance(item, Mapping):
            raise ModuleDeclarationError(f"modules[{index}] 不是对象")
        module = ModuleDecl.from_dict(item)
        if not MODULE_ID_RE.match(module.module_id):
            raise ModuleDeclarationError(
                f"modules[{index}].module_id 非法: {module.module_id!r}")
        modules.append(module)
    module_ids = [m.module_id for m in modules]
    if len(set(module_ids)) != len(module_ids):
        raise ModuleDeclarationError("模块 ID 重复")
    fingerprint = module_list_fingerprint(module_ids)
    return DeclarationRecord(
        declaration_id=str(raw.get("declaration_id", "")),
        declared_at_utc=str(raw.get("declared_at_utc", "")),
        frozen=bool(raw.get("frozen", True)),
        module_ids=module_ids,
        fingerprint=fingerprint,
        declared_fingerprint=str(raw.get("declared_fingerprint", "")),
        modules=modules,
    )


def parse_runs(raw: Any) -> list[AblationConfig]:
    """解析声明的消融运行列表。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise AblationConservationError("ablation_runs 必须是非空数组")
    configs: list[AblationConfig] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise AblationConservationError(f"ablation_runs[{index}] 不是对象")
        config = AblationConfig.from_dict(item)
        if not CONFIG_ID_RE.match(config.config_id):
            raise AblationConservationError(
                f"ablation_runs[{index}].config_id 非法")
        configs.append(config)
    return configs


def cross_check_main_experiment(ctx: Any, main_experiment: RunConditions,
                                computed_eval_sha: str) -> dict[str, Any]:
    """可选读 058 主实验产物做数据血缘交叉核对；缺失不作失败、如实记录。

    只把上游可观察到的评估集 SHA-256 与本地真实计算值比较并记录，不作为
    硬拦截条件（权威一致性来源是本步输入声明的主实验条件）。
    """
    observation: dict[str, Any] = {
        "upstream_step": UPSTREAM_MAIN_EXPERIMENT_NUM,
        "upstream_available": False,
        "upstream_evaluation_set_sha256": "",
        "evaluation_set_sha256_match": False,
        "main_experiment_evaluation_set_sha256":
            main_experiment.evaluation_set_sha256,
        "locally_computed_evaluation_set_sha256": computed_eval_sha,
        "note": "上游缺失或不含该字段时如实记录不可用，不伪造、不作失败",
    }
    view = ctx.upstream(UPSTREAM_MAIN_EXPERIMENT_NUM, optional=True)
    if view is None:
        observation["reason"] = "upstream_artifact_absent"
        return observation
    observation["upstream_available"] = True
    try:
        payload = view.json()
        if not isinstance(payload, Mapping):
            observation["reason"] = "upstream_payload_not_object"
            return observation
        conditions = payload.get("improved_run_conditions", {})
        upstream_sha = str(conditions.get("evaluation_set_sha256", "")) \
            if isinstance(conditions, Mapping) else ""
        observation["upstream_evaluation_set_sha256"] = upstream_sha
        observation["evaluation_set_sha256_match"] = (
            bool(upstream_sha) and upstream_sha == computed_eval_sha)
        observation["main_experiment_seed"] = main_experiment.seed
        observation["reason"] = "upstream_cross_check_recorded"
    except (OSError, ValueError, TypeError, KeyError) as exc:
        observation["reason"] = "upstream_read_error"
        observation["error"] = repr(exc)
    return observation


def load_dataset(ctx: Any) -> AblationDataset:
    """装载 060_input.json；缺输入由框架抛 EvidenceError 阻塞，不兜底。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise EvaluationSetError("060_input.json 顶层必须是对象")

    config = effective_config(ctx)
    declaration = parse_declaration(payload.get("module_declaration"))
    algorithm = parse_algorithm(payload.get("algorithm"))
    labels = algorithm["label_enum"]

    raw_eval = payload.get("evaluation_set")
    if not isinstance(raw_eval, (list, tuple)) or not raw_eval:
        raise EvaluationSetError("evaluation_set 必须是非空数组")
    raw_samples: list[dict[str, Any]] = []
    samples: list[EvalSample] = []
    for index, item in enumerate(raw_eval):
        if not isinstance(item, Mapping):
            raise EvaluationSetError(f"evaluation_set[{index}] 不是对象")
        raw_samples.append(dict(item))
        sample = EvalSample.from_dict(item)
        if not sample.sample_id.strip():
            raise EvaluationSetError(f"evaluation_set[{index}] 缺 sample_id")
        if sample.gold_label not in labels:
            raise EvaluationSetError(
                f"evaluation_set[{index}].gold_label 不在 label_enum 内")
        samples.append(sample)
    sample_ids = [s.sample_id for s in samples]
    if len(set(sample_ids)) != len(sample_ids):
        raise EvaluationSetError("evaluation_set 含重复 sample_id")

    main_raw = payload.get("main_experiment")
    if not isinstance(main_raw, Mapping):
        raise ConditionMismatchError("main_experiment 必须是对象")
    main_experiment = RunConditions.from_dict(main_raw)
    declared_runs = parse_runs(payload.get("ablation_runs"))

    env_registry = payload.get("environment_registry", {})
    proto_registry = payload.get("protocol_registry", {})
    computed_eval_sha = canonical_evaluation_set_hash(raw_samples)
    cross = cross_check_main_experiment(ctx, main_experiment, computed_eval_sha)

    return AblationDataset(
        evaluation_set_id=str(payload.get("evaluation_set_id", "")),
        notice=str(payload.get("notice", "")),
        synthetic=bool(payload.get("synthetic", False)),
        primary_metric_name=str(payload.get("primary_metric_name",
                                           PRIMARY_METRIC_LABEL)),
        declaration=declaration,
        labels=labels,
        algorithm=algorithm,
        raw_samples=raw_samples,
        samples=samples,
        main_experiment=main_experiment,
        declared_runs=declared_runs,
        environment_registry=dict(env_registry)
        if isinstance(env_registry, Mapping) else {},
        protocol_registry=dict(proto_registry)
        if isinstance(proto_registry, Mapping) else {},
        expected_failures=int(payload.get("expected_failures", 0)),
        config=config,
        upstream_cross_check=cross,
    )


# ---------------------------------------------------------------------------
# 9. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_jsonl_records(results: Sequence[SampleResult]) -> list[dict[str, Any]]:
    return [r.to_dict() for r in results]


def render_detail_rows(results: Sequence[SampleResult]) -> list[dict[str, Any]]:
    return [{
        "config_id": r.config_id,
        "removed_module_id": r.removed_module_id,
        "sample_id": r.sample_id,
        "input_sha256": r.input_sha256,
        "output": r.output,
        "score": r.score,
        "correct": r.correct,
        "status": r.status,
        "error": r.error,
        "active_module_ids": ",".join(r.active_module_ids),
    } for r in results]


def render_table_rows(metrics: Sequence[ConfigMetrics],
                      contributions: Mapping[str, Contribution]) -> list[dict[str, Any]]:
    """消融结果表：配置 ID / 移除模块 / 逐条记录数 / 主指标 / 贡献度 / 与 full 差值。"""
    rows: list[dict[str, Any]] = []
    for item in metrics:
        contribution = contributions.get(item.removed_module_id)
        if item.is_full:
            signed = 0.0
            ratio = 0.0
            sign = SIGN_ZERO
            flags = FLAG_REFERENCE
            delta_vs_full = 0.0
        elif contribution is not None:
            signed = contribution.signed_delta
            ratio = contribution.relative_ratio
            sign = contribution.sign
            flags = ",".join(contribution.flags)
            delta_vs_full = contribution.delta_vs_full
        else:
            signed = 0.0
            ratio = 0.0
            sign = SIGN_ZERO
            flags = FLAG_REFERENCE
            delta_vs_full = 0.0
        rows.append({
            "config_id": item.config_id,
            "removed_module_id": item.removed_module_id or "(none_full)",
            "is_full": int(item.is_full),
            "row_count": item.row_count,
            "primary_metric": item.primary_metric,
            "contribution": signed,
            "relative_ratio": ratio,
            "sign": sign,
            "flags": flags,
            "delta_vs_full": delta_vs_full,
        })
    return rows


def render_main_payload(step: "Step060") -> dict[str, Any]:
    dataset = step.dataset
    assert dataset is not None
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at_utc": io.utc_now_iso(),
        "primary_metric_label": dataset.primary_metric_name,
        "primary_metric_formula": "correct / success (per configuration)",
        "evaluation_set_id": dataset.evaluation_set_id,
        "evaluation_set_size": len(dataset.samples),
        "evaluation_set_sha256": step.computed_eval_sha,
        "notice": dataset.notice,
        "synthetic": dataset.synthetic,
        "module_declaration": dataset.declaration.to_dict(),
        "declaration_validation": step.declaration_validation,
        "declaration_timing": step.timing_validation,
        "combination_conservation": step.conservation_validation,
        "condition_parity": step.parity_records,
        "main_experiment_conditions": dataset.main_experiment.to_dict(),
        "environment_reference": step.resolved_refs.get("environment", {}),
        "protocol_reference": step.resolved_refs.get("protocol", {}),
        "upstream_cross_check": dataset.upstream_cross_check,
        "configs": [c.to_dict() for c in dataset.declared_runs],
        "sample_results": [r.to_dict() for r in step.results],
        "aggregate_per_config": [m.to_dict() for m in step.metrics],
        "result_table": render_table_rows(step.metrics, step.contributions_map),
        "contributions": [c.to_dict() for c in step.contributions],
        "non_positive_annotations": [
            c.to_dict() for c in step.contributions if c.is_non_positive],
        "hash_chain": [link.to_dict() for link in step.hash_chain],
        "results_sha256": step.results_sha256,
        "determinism": step.determinism,
        "row_conservation": step.row_conservation,
        "hash_chain_verification": step.chain_verification,
    }


def render_verification_payload(step: "Step060") -> dict[str, Any]:
    dataset = step.dataset
    assert dataset is not None
    return {
        "generated_at_utc": io.utc_now_iso(),
        "declaration_validation": step.declaration_validation,
        "declaration_timing": step.timing_validation,
        "combination_conservation": step.conservation_validation,
        "undeclared_module_scan": step.undeclared_scan,
        "condition_parity": step.parity_records,
        "environment_reference": step.resolved_refs.get("environment", {}),
        "protocol_reference": step.resolved_refs.get("protocol", {}),
        "upstream_cross_check": dataset.upstream_cross_check,
        "determinism": step.determinism,
        "row_conservation": step.row_conservation,
        "hash_chain_verification": step.chain_verification,
        "results_sha256": step.results_sha256,
        "evaluation_set_sha256": step.computed_eval_sha,
        "non_positive_contribution_count": sum(
            1 for c in step.contributions if c.is_non_positive),
        "statement": "声明时间/冻结指纹/组合守恒/条件一致性/确定性/哈希链"
                     "均由真实计算得出；负贡献与意外提升显式列出，不作隐藏",
    }


def render_recompute_payload(step: "Step060", rows: Sequence[Mapping[str, Any]],
                             recomputed_metrics: Mapping[str, dict[str, Any]],
                             recomputed_chain_ok: bool,
                             recomputed_results_sha: str,
                             recomputed_contributions: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "generated_at_utc": io.utc_now_iso(),
        "jsonl_row_count": len(rows),
        "recomputed_metrics": dict(recomputed_metrics),
        "recorded_metrics_match": all(
            recomputed_metrics.get(m.config_id) == m.to_dict()
            for m in step.metrics),
        "results_sha256_recorded": step.results_sha256,
        "results_sha256_recomputed": recomputed_results_sha,
        "results_sha256_match": recomputed_results_sha == step.results_sha256,
        "hash_chain_recomputed_ok": recomputed_chain_ok,
        "contributions_recomputed": recomputed_contributions,
        "contributions_match": all(
            any(rc.get("module_id") == c.module_id
                and rc.get("signed_delta") == c.signed_delta
                for rc in recomputed_contributions)
            for c in step.contributions),
    }


def render_contributions_payload(step: "Step060") -> dict[str, Any]:
    return {
        "generated_at_utc": io.utc_now_iso(),
        "formula": "contribution = full_primary_metric - ablated_primary_metric",
        "full_reference_metric": step.full_metric_value,
        "contributions": [c.to_dict() for c in step.contributions],
        "non_positive_explicitly_flagged": all(
            any(f in NON_POSITIVE_FLAGS for f in c.flags)
            for c in step.contributions if c.is_non_positive),
        "table_field_order": ["config_id", "removed_module_id", "row_count",
                              "primary_metric", "contribution", "delta_vs_full"],
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "generated_at_utc": io.utc_now_iso(),
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": list(cases),
    }


def render_markdown(main: Mapping[str, Any]) -> str:
    """多格式之一：人可读 Markdown 报告，全部取自真实产物字段。"""
    lines: list[str] = []
    lines.append("# 060 消融研究 · 结果矩阵与复核记录")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{main.get('generated_at_utc', '')}")
    lines.append(f"- 主指标口径：`{main.get('primary_metric_label', '')}`"
                 f"（{main.get('primary_metric_formula', '')}）")
    lines.append(f"- 评估集：{main.get('evaluation_set_id', '')}"
                 f" · {main.get('evaluation_set_size', 0)} 条")
    lines.append(f"- 评估集 SHA-256：`{main.get('evaluation_set_sha256', '')}`")
    lines.append(f"- 数据来源声明：{main.get('notice', '')}")
    lines.append("")
    lines.append("> 本文件由程序渲染。所有指标由逐条运行结果复算得到；"
                 "程序不代写研究结论，负贡献与意外提升均显式列出。")
    lines.append("")
    decl = main.get("module_declaration", {})
    lines.append("## 1. 模块清单预声明与冻结指纹")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["声明 ID", decl.get("declaration_id", "")],
         ["声明时间(UTC)", decl.get("declared_at_utc", "")],
         ["冻结", str(decl.get("frozen", False))],
         ["模块数", str(decl.get("module_ids", []).__len__())],
         ["模块 ID 列表", ", ".join(decl.get("module_ids", []))],
         ["列表 SHA-256 指纹", str(decl.get("fingerprint", ""))]],
    ))
    timing = main.get("declaration_timing", {})
    lines.append(f"- 全部运行时间戳严格晚于声明时间："
                 f"**{timing.get('all_runs_strictly_after_declaration', False)}**"
                 f"（运行 {timing.get('run_count', 0)} 个）")
    lines.append("")
    lines.append("## 2. 组合守恒")
    lines.append("")
    cons = main.get("combination_conservation", {})
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["模块数", str(cons.get("module_count", 0))],
         ["期望运行数(模块数+1)", str(cons.get("expected_run_count", 0))],
         ["实际运行数", str(cons.get("actual_run_count", 0))],
         ["守恒通过", str(cons.get("ok", False))],
         ["配置 ID 集合指纹", str(cons.get("config_set_fingerprint", ""))]],
    ))
    lines.append("")
    lines.append("## 3. 其余条件与主实验一致")
    lines.append("")
    parity = main.get("condition_parity", {})
    lines.append(io.markdown_table(
        ["配置", "比对字段数", "不一致字段", "通过"],
        [[entry.get("where", ""), str(len(entry.get("compared_fields", []))),
          ",".join(entry.get("mismatch_fields", [])) or "(none)",
          str(entry.get("ok", False))]
         for entry in parity.get("records", [])],
    ))
    lines.append("")
    lines.append("## 4. 消融结果表（配置 / 移除模块 / 逐条数 / 主指标 / 贡献度 / 与 full 差值）")
    lines.append("")
    lines.append(io.markdown_table(
        ["配置 ID", "移除模块", "逐条记录数", "主指标", "贡献度",
         "相对比例", "符号", "标注", "与 full 差值"],
        [[row.get("config_id", ""), row.get("removed_module_id", ""),
          row.get("row_count", 0), row.get("primary_metric", 0.0),
          row.get("contribution", 0.0), row.get("relative_ratio", 0.0),
          row.get("sign", ""), row.get("flags", ""),
          row.get("delta_vs_full", 0.0)]
         for row in main.get("result_table", [])],
    ))
    lines.append("")
    lines.append("## 5. 负贡献 / 意外提升（显式标注，不隐藏）")
    lines.append("")
    non_positive = main.get("non_positive_annotations", [])
    if non_positive:
        lines.append(io.markdown_table(
            ["模块", "full 主指标", "消融主指标", "贡献度", "标注"],
            [[c.get("module_id", ""), c.get("full_metric", 0.0),
              c.get("ablated_metric", 0.0), c.get("signed_delta", 0.0),
              ",".join(c.get("flags", []))]
             for c in non_positive],
        ))
    else:
        lines.append("本次各消融配置贡献度均为正，无非正贡献需要标注。")
    lines.append("")
    lines.append("## 6. 完整性与可复核重算")
    lines.append("")
    det = main.get("determinism", {})
    chain = main.get("hash_chain_verification", {})
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["确定性重跑字节一致", str(det.get("byte_identical", False))],
         ["重跑次数", str(det.get("reruns", 0))],
         ["逐条结果 SHA-256", str(main.get("results_sha256", ""))],
         ["哈希链长度", str(chain.get("chain_length", 0))],
         ["哈希链复核通过", str(chain.get("ok", False))],
         ["全量逐条守恒通过", str(main.get("row_conservation", {}).get("ok", False))]],
    ))
    lines.append("")
    lines.append("## 7. 验收标准")
    lines.append("")
    lines.append(f"> 原始验收标准：{main.get('spec_acceptance', '')}")
    lines.append("")
    lines.append("## 8. 口径说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用 `selftest_inputs/` 中明确标注 SYNTHETIC "
                 "的材料，其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求 `inputs/` 中由研究者录入的材料；缺输入时"
                 "步骤被阻塞，程序不生成任何替代内容。")
    lines.append("- 贡献度含符号与相对比例；消融后指标高于 full 的配置标注为意外提升，"
                 "与负贡献、零贡献一样显式列出。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测：每个文件都自带真实可运行测试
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


def _probe_modules() -> list[dict[str, Any]]:
    return [
        {"module_id": "M_A", "description": "probe a", "stage": "s",
         "bias_delta": {"L0": 0.4, "L1": -0.1}},
        {"module_id": "M_B", "description": "probe b", "stage": "s",
         "bias_delta": {"L0": 0.0, "L1": 0.5}},
        {"module_id": "M_C", "description": "probe c", "stage": "s",
         "bias_delta": {"L0": -0.3, "L1": 0.2}},
    ]


def _probe_labels() -> list[str]:
    return ["L0", "L1"]


def _probe_conditions() -> RunConditions:
    return RunConditions(
        seed=20261115,
        environment_snapshot_id="ENV-PROBE",
        evaluation_set_sha256="a" * 64,
        protocol_version="PROTO-PROBE",
        system_id="probe_system",
        params={"temperature": 1.0, "feature_dim": 2},
    )


def _probe_configs(module_ids: Sequence[str]) -> list[AblationConfig]:
    expected = enumerate_expected_configs(module_ids)
    configs: list[AblationConfig] = []
    for index, item in enumerate(expected):
        configs.append(AblationConfig(
            config_id=item["config_id"],
            removed_module_id=item["removed_module_id"],
            active_module_ids=list(item["active_module_ids"]),
            run_at_utc=f"2026-11-15T10:{index:02d}:00+00:00",
            conditions=_probe_conditions(),
            is_full=bool(item["is_full"]),
        ))
    return configs


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []

    # --- 规格与已知参考值 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("sha256_text_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_matches_io", sha256_text("kitten"),
                       io.sha256_bytes(b"kitten")))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96),
                       0.9750021048517795, tolerance=1e-9))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("chi2_sf_df1_384146", chi2_sf_df1(3.84146),
                       0.05, tolerance=1e-4))
    cases.append(_case("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_min", percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_max", percentile([1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("softmax_uniform_sum",
                       round(sum(softmax([1.0, 1.0, 1.0, 1.0])), 9), 1.0))
    cases.append(_case("softmax_uniform_each",
                       softmax([2.0, 2.0])[0], 0.5, tolerance=1e-12))
    cases.append(_case("dot_product", dot_product([1, 2, 3], [4, 5, 6]), 32.0))
    cases.append(_case("argmax_first_tie", argmax_index([1, 5, 3, 5]), 1))
    cases.append(_case("argmax_unique", argmax_index([1, 2, 9, 3]), 2))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a \t b\n c  "), "a b c"))

    # --- 种子确定性 ---
    d1 = seeded_bias_delta(20261115, 4, 0.05)
    d2 = seeded_bias_delta(20261115, 4, 0.05)
    d3 = seeded_bias_delta(20261116, 4, 0.05)
    cases.append(_case("seeded_delta_deterministic", d1, d2))
    cases.append(_case("seeded_delta_seed_sensitive", d1 == d3, False))
    cases.append(_case("seeded_delta_length", len(d1), 4))

    # --- 特征向量校验 ---
    cases.append(_case("feature_valid", validate_feature_vector([1.0, 2.0], 2),
                       [1.0, 2.0]))
    cases.append(_case("feature_missing_raises",
                       _expect_raises(lambda: validate_feature_vector(None, 2),
                                      AlgorithmConfigError), True))
    cases.append(_case("feature_dim_raises",
                       _expect_raises(lambda: validate_feature_vector([1.0], 2),
                                      AlgorithmConfigError), True))
    cases.append(_case("feature_bool_raises",
                       _expect_raises(lambda: validate_feature_vector([True, 1.0], 2),
                                      AlgorithmConfigError), True))
    cases.append(_case("feature_nonnumeric_raises",
                       _expect_raises(lambda: validate_feature_vector([1.0, "x"], 2),
                                      AlgorithmConfigError), True))

    # --- 规范化哈希 ---
    raw_samples = [{"sample_id": "S1", "features": [1.0, 0.0]},
                   {"sample_id": "S2", "features": [0.0, 1.0]}]
    eval_sha = canonical_evaluation_set_hash(raw_samples)
    cases.append(_case("eval_hash_is_sha256", bool(SHA256_RE.match(eval_sha)), True))
    cases.append(_case("eval_hash_order_sensitive",
                       eval_sha == canonical_evaluation_set_hash(
                           list(reversed(raw_samples))), False))
    cases.append(_case("sample_hash_reproducible",
                       sample_input_hash(raw_samples[0]),
                       sample_input_hash(dict(raw_samples[0]))))

    # --- 时间戳 ---
    cases.append(_case("iso_utc_z_valid", is_iso_utc("2026-11-15T10:00:00Z"), True))
    cases.append(_case("iso_utc_offset_valid",
                       is_iso_utc("2026-11-15T10:00:00+00:00"), True))
    cases.append(_case("iso_utc_naive_invalid",
                       is_iso_utc("2026-11-15T10:00:00"), False))
    cases.append(_case("iso_utc_garbage_invalid",
                       is_iso_utc("not-a-time"), False))
    timing_ok = validate_declaration_timing(
        "2026-11-14T09:00:00+00:00",
        ["2026-11-15T10:00:00+00:00", "2026-11-15T11:00:00+00:00"])
    cases.append(_case("timing_all_after_ok", timing_ok["ok"], True))
    cases.append(_case("timing_run_count", timing_ok["run_count"], 2))
    timing_bad = validate_declaration_timing(
        "2026-11-15T10:00:00+00:00",
        ["2026-11-15T09:00:00+00:00", "2026-11-15T11:00:00+00:00"])
    cases.append(_case("timing_violation_detected", timing_bad["ok"], False))
    cases.append(_case("timing_violation_named",
                       "run[0]_not_after_declaration" in timing_bad["violations"],
                       True))
    cases.append(_case("parse_utc_raises",
                       _expect_raises(lambda: parse_utc("bad"),
                                      TimestampOrderError), True))

    # --- 冻结指纹与声明校验 ---
    ids = ["M_A", "M_B", "M_C"]
    fp = module_list_fingerprint(ids)
    cases.append(_case("fingerprint_is_sha256", bool(SHA256_RE.match(fp)), True))
    cases.append(_case("fingerprint_deterministic", fp,
                       module_list_fingerprint(list(ids))))
    cases.append(_case("fingerprint_order_sensitive",
                       fp == module_list_fingerprint(["M_B", "M_A", "M_C"]),
                       False))
    good_decl = DeclarationRecord(
        declaration_id="DECL-1",
        declared_at_utc="2026-11-14T09:00:00+00:00",
        frozen=True, module_ids=list(ids), fingerprint=fp,
        declared_fingerprint=fp,
        modules=[ModuleDecl.from_dict(m) for m in _probe_modules()])
    cases.append(_case("declaration_valid",
                       validate_declaration_record(good_decl)["ok"], True))
    bad_decl = DeclarationRecord(
        declaration_id="DECL-1", declared_at_utc="x", frozen=False,
        module_ids=["M_A", "M_A"], fingerprint="wrong",
        declared_fingerprint=fp, modules=[])
    bad_result = validate_declaration_record(bad_decl)
    cases.append(_case("declaration_invalid_detected", bad_result["ok"], False))
    cases.append(_case("declaration_duplicate_flagged",
                       "module_id_duplicate" in bad_result["issues"], True))
    cases.append(_case("declaration_fingerprint_flagged",
                       "declared_fingerprint_mismatch" in bad_result["issues"], True))
    undeclared = validate_no_undeclared_modules(
        ids, ["M_A", "M_B", "M_GHOST"], where="probe")
    cases.append(_case("undeclared_detected", undeclared["ok"], False))
    cases.append(_case("undeclared_named", undeclared["undeclared_module_ids"],
                       ["M_GHOST"]))
    cases.append(_case("undeclared_clean",
                       validate_no_undeclared_modules(ids, ids, where="p")["ok"],
                       True))

    # --- 组合枚举与守恒 ---
    expected = enumerate_expected_configs(ids)
    cases.append(_case("enumerate_count", len(expected), len(ids) + 1))
    cases.append(_case("enumerate_full_first",
                       expected[0]["config_id"], FULL_CONFIG_ID))
    cases.append(_case("enumerate_full_no_removal",
                       expected[0]["removed_module_id"], ""))
    cases.append(_case("enumerate_removed_exact",
                       sorted(e["removed_module_id"] for e in expected[1:]),
                       sorted(ids)))
    cases.append(_case("enumerate_active_size",
                       len(expected[1]["active_module_ids"]), len(ids) - 1))
    valid_configs = _probe_configs(ids)
    cons = validate_config_conservation(valid_configs, ids)
    cases.append(_case("conservation_ok", cons["ok"], True))
    cases.append(_case("conservation_formula_count",
                       cons["actual_run_count"], cons["module_count"] + 1))
    cases.append(_case("conservation_no_issues", cons["issues"], []))
    # 缺一项 remove-one
    missing_configs = [c for c in valid_configs
                       if c.removed_module_id != "M_C"]
    cons_missing = validate_config_conservation(missing_configs, ids)
    cases.append(_case("conservation_missing_detected",
                       cons_missing["ok"], False))
    cases.append(_case("conservation_missing_named",
                       "missing_remove_one_for_modules" in cons_missing["issues"],
                       True))
    # 重复一项 remove-one
    dup_configs = list(valid_configs)
    dup_configs[-1] = AblationConfig(
        config_id="CFG_RM_04", removed_module_id="M_A",
        active_module_ids=["M_B", "M_C"],
        run_at_utc="2026-11-15T10:09:00+00:00",
        conditions=_probe_conditions(), is_full=False)
    cons_dup = validate_config_conservation(dup_configs, ids)
    cases.append(_case("conservation_duplicate_detected", cons_dup["ok"], False))
    # 多余未声明移除项
    ghost_configs = list(valid_configs)
    ghost = AblationConfig.from_dict(ghost_configs[-1].to_dict())
    ghost.config_id = "CFG_RM_GHOST"
    ghost.removed_module_id = "M_GHOST"
    ghost.active_module_ids = ["M_A", "M_B", "M_C", "M_GHOST"]
    ghost_configs.append(ghost)
    cons_ghost = validate_config_conservation(ghost_configs, ids)
    cases.append(_case("conservation_undeclared_removal_detected",
                       cons_ghost["ok"], False))

    # --- 条件一致性 ---
    main_cond = _probe_conditions()
    parity_ok = compare_conditions(main_cond, _probe_conditions(), where="same")
    cases.append(_case("parity_identical_ok", parity_ok["ok"], True))
    cases.append(_case("parity_field_count",
                       len(parity_ok["compared_fields"]), len(PARITY_FIELDS) + 1))
    changed = RunConditions.from_dict(main_cond.to_dict())
    changed.seed = 999
    parity_bad = compare_conditions(main_cond, changed, where="diff_seed")
    cases.append(_case("parity_seed_mismatch", parity_bad["ok"], False))
    cases.append(_case("parity_seed_named",
                       "seed" in parity_bad["mismatch_fields"], True))
    changed_params = RunConditions.from_dict(main_cond.to_dict())
    changed_params.params = {"temperature": 2.0, "feature_dim": 2}
    parity_params = compare_conditions(main_cond, changed_params, where="p")
    cases.append(_case("parity_params_mismatch",
                       "params" in parity_params["mismatch_fields"], True))

    # --- 逐条预测 ---
    weights = {"L0": [2.0, -0.5], "L1": [-0.5, 2.0]}
    bias = {"L0": 0.0, "L1": 0.0}
    labels = _probe_labels()
    modules = [ModuleDecl.from_dict(m) for m in _probe_modules()]
    agg_full = module_aggregate_bias(modules, ids, labels)
    cases.append(_case("aggregate_bias_full_length", len(agg_full), 2))
    agg_rm_a = module_aggregate_bias(modules, ["M_B", "M_C"], labels)
    cases.append(_case("aggregate_bias_changes_on_removal",
                       agg_full == agg_rm_a, False))
    label_full, conf_full, probs_full = ablation_predict(
        [3.0, 0.2], weights, bias, labels, agg_full, seed=20261115,
        temperature=1.0, delta_scale=0.02, feature_dim=2)
    cases.append(_case("predict_obvious_label", label_full, "L0"))
    cases.append(_case("predict_confidence_in_range",
                       0.0 < conf_full <= 1.0, True))
    cases.append(_case("predict_probs_sum",
                       round(sum(probs_full), 9), 1.0))
    _, _, probs_again = ablation_predict(
        [3.0, 0.2], weights, bias, labels, agg_full, seed=20261115,
        temperature=1.0, delta_scale=0.02, feature_dim=2)
    cases.append(_case("predict_deterministic", probs_full, probs_again))
    cases.append(_case("predict_invalid_raises",
                       _expect_raises(lambda: ablation_predict(
                           None, weights, bias, labels, agg_full, seed=1,
                           temperature=1.0, delta_scale=0.02, feature_dim=2),
                           AlgorithmConfigError), True))

    # --- 聚合复算与贡献度 ---
    probe_rows = [
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S1",
         "status": STATUS_SUCCESS, "correct": True, "score": 0.8, "output": "L0"},
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S2",
         "status": STATUS_SUCCESS, "correct": True, "score": 0.7, "output": "L1"},
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S3",
         "status": STATUS_SUCCESS, "correct": False, "score": 0.6, "output": "L0"},
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S4",
         "status": STATUS_FAILED, "correct": None, "score": None,
         "output": None, "error": "missing_feature_vector"},
    ]
    metrics = recompute_config_metrics(
        probe_rows, config_id="CFG_FULL", removed_module_id="", is_full=True)
    cases.append(_case("metrics_total", metrics.total, 4))
    cases.append(_case("metrics_success", metrics.success, 3))
    cases.append(_case("metrics_failed", metrics.failed, 1))
    cases.append(_case("metrics_primary_metric",
                       metrics.primary_metric, round(2 / 3, 6)))
    cases.append(_case("metrics_conservation",
                       metrics.total == metrics.success + metrics.failed, True))
    c_pos = compute_contribution(0.8, 0.6, module_id="M_A",
                                 config_id="CFG_RM_01", row_count=4)
    cases.append(_case("contribution_positive_delta",
                       c_pos.signed_delta, 0.2))
    cases.append(_case("contribution_positive_sign", c_pos.sign, SIGN_POSITIVE))
    cases.append(_case("contribution_relative_ratio",
                       c_pos.relative_ratio, 0.25))
    cases.append(_case("contribution_delta_vs_full",
                       c_pos.delta_vs_full, -0.2))
    c_neg = compute_contribution(0.6, 0.9, module_id="M_B",
                                 config_id="CFG_RM_02", row_count=4)
    cases.append(_case("contribution_negative_sign",
                       c_neg.sign, SIGN_NEGATIVE))
    cases.append(_case("contribution_unexpected_gain_flag",
                       FLAG_UNEXPECTED_GAIN in c_neg.flags, True))
    cases.append(_case("contribution_non_positive_flag",
                       FLAG_NON_POSITIVE in c_neg.flags, True))
    c_zero = compute_contribution(0.7, 0.7, module_id="M_C",
                                  config_id="CFG_RM_03", row_count=4)
    cases.append(_case("contribution_zero_sign", c_zero.sign, SIGN_ZERO))
    cases.append(_case("contribution_zero_flag",
                       FLAG_ZERO in c_zero.flags, True))
    cases.append(_case("contribution_annotation_complete",
                       all(any(f in NON_POSITIVE_FLAGS for f in c.flags)
                           for c in (c_neg, c_zero)), True))
    cases.append(_case("contribution_sign_function",
                       contribution_sign(-0.01, 1e-9), SIGN_NEGATIVE))

    # --- 哈希链 ---
    chain_rows = [
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S1",
         "input_sha256": "h1", "output": "L0", "score": 0.8,
         "correct": True, "status": STATUS_SUCCESS},
        {"config_id": "CFG_FULL", "removed_module_id": "", "sample_id": "S2",
         "input_sha256": "h2", "output": "L1", "score": 0.7,
         "correct": True, "status": STATUS_SUCCESS},
        {"config_id": "CFG_RM_01", "removed_module_id": "M_A",
         "sample_id": "S1", "input_sha256": "h1", "output": "L0",
         "score": 0.6, "correct": False, "status": STATUS_SUCCESS},
    ]
    chain = build_hash_chain(chain_rows)
    cases.append(_case("hash_chain_length", len(chain), len(chain_rows)))
    cases.append(_case("hash_chain_first_prev_empty", chain[0].prev_hash, ""))
    cases.append(_case("hash_chain_links",
                       all(chain[i].prev_hash == chain[i - 1].hash
                           for i in range(1, len(chain))), True))
    cases.append(_case("hash_chain_reproducible",
                       [l.hash for l in chain],
                       [l.hash for l in build_hash_chain(chain_rows)]))
    cases.append(_case("hash_chain_verify_ok",
                       verify_hash_chain(chain, chain_rows)["ok"], True))
    tampered = [HashLink.from_dict(chain[1].to_dict())]
    tampered[0].hash = "0" * 64
    broken_chain = [chain[0], tampered[0], chain[2]]
    cases.append(_case("hash_chain_tamper_detected",
                       verify_hash_chain(broken_chain, chain_rows)["ok"], False))

    # --- 逐条守恒 ---
    eval_samples = [EvalSample(sample_id="S1"), EvalSample(sample_id="S2"),
                    EvalSample(sample_id="S3")]
    eval_raw = [{"sample_id": "S1"}, {"sample_id": "S2"},
                {"sample_id": "S3"}]
    full_rows = [{"config_id": "CFG_FULL", "sample_id": sid,
                  "input_sha256": sample_input_hash({"sample_id": sid})}
                 for sid in ("S1", "S2", "S3")]
    cons_rows = evaluate_row_conservation(
        full_rows, eval_samples, eval_raw, config_count=1)
    cases.append(_case("row_conservation_ok", cons_rows["ok"], True))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_module_decl",
                       ModuleDecl.from_dict(modules[0].to_dict()).to_dict(),
                       modules[0].to_dict()))
    cases.append(_case("roundtrip_declaration",
                       DeclarationRecord.from_dict(good_decl.to_dict()).to_dict(),
                       good_decl.to_dict()))
    cases.append(_case("roundtrip_conditions",
                       RunConditions.from_dict(main_cond.to_dict()).to_dict(),
                       main_cond.to_dict()))
    cases.append(_case("roundtrip_comparison",
                       ConditionComparison.from_dict(
                           ConditionComparison(field="seed", match=True).to_dict()
                       ).to_dict(),
                       ConditionComparison(field="seed", match=True).to_dict()))
    cases.append(_case("roundtrip_eval_sample",
                       EvalSample.from_dict(
                           EvalSample(sample_id="S1", features=[1.0, 2.0],
                                      gold_label="L0").to_dict()).to_dict(),
                       EvalSample(sample_id="S1", features=[1.0, 2.0],
                                  gold_label="L0").to_dict()))
    sr = SampleResult(config_id="C", sample_id="S1", input_sha256="h",
                      output="L0", score=0.7, correct=True,
                      status=STATUS_SUCCESS, active_module_ids=["M_A"])
    cases.append(_case("roundtrip_sample_result",
                       SampleResult.from_dict(sr.to_dict()).to_dict(),
                       sr.to_dict()))
    cases.append(_case("roundtrip_ablation_config",
                       AblationConfig.from_dict(
                           valid_configs[1].to_dict()).to_dict(),
                       valid_configs[1].to_dict()))
    cases.append(_case("roundtrip_config_metrics",
                       ConfigMetrics.from_dict(metrics.to_dict()).to_dict(),
                       metrics.to_dict()))
    cases.append(_case("roundtrip_contribution",
                       Contribution.from_dict(c_neg.to_dict()).to_dict(),
                       c_neg.to_dict()))
    cases.append(_case("roundtrip_hash_link",
                       HashLink.from_dict(chain[0].to_dict()).to_dict(),
                       chain[0].to_dict()))

    # --- 渲染函数结构 ---
    table_rows = render_table_rows(
        [metrics, ConfigMetrics(config_id="CFG_RM_01",
                                removed_module_id="M_A", is_full=False,
                                row_count=4, primary_metric=0.6)],
        {"M_A": c_pos})
    cases.append(_case("render_table_rows_count", len(table_rows), 2))
    cases.append(_case("render_table_columns_present",
                       all(k in table_rows[0] for k in (
                           "config_id", "removed_module_id", "row_count",
                           "primary_metric", "contribution", "delta_vs_full")),
                       True))
    cases.append(_case("render_table_full_contribution_zero",
                       table_rows[0]["contribution"], 0.0))
    cases.append(_case("render_detail_rows_count",
                       len(render_detail_rows([sr])), 1))
    cases.append(_case("render_jsonl_records_count",
                       len(render_jsonl_records([sr])), 1))
    cases.append(_case("render_self_test_payload_keys",
                       set(render_self_test_payload([{"passed": True}]))
                       >= {"total", "passed", "cases"}, True))

    # --- 领域异常确实可抛（能力真实存在） ---
    cases.append(_case("softmax_bad_temp_raises",
                       _expect_raises(lambda: softmax([1.0], 0.0),
                                      AlgorithmConfigError), True))
    cases.append(_case("dot_mismatch_raises",
                       _expect_raises(lambda: dot_product([1.0], [1.0, 2.0]),
                                      AlgorithmConfigError), True))
    cases.append(_case("percentile_empty_raises",
                       _expect_raises(lambda: percentile([], 0.5), ValueError),
                       True))
    cases.append(_case("argmax_empty_raises",
                       _expect_raises(lambda: argmax_index([]),
                                      AlgorithmConfigError), True))
    cases.append(_case("validate_env_dangling_raises",
                       _expect_raises(lambda: validate_environment_refs(
                           main_cond, {}, {}), ConditionMismatchError), True))
    return cases


# ---------------------------------------------------------------------------
# 11. 步骤实现
# ---------------------------------------------------------------------------


class Step060(Step):
    """060 ablation_study：模块预声明 + 组合守恒 + 条件一致性 + 真实消融计算。"""

    SPEC_NUM = 60  # 与 steps_data.py 的 num=60 对应（审计按字面量校验）
    requires_human = False
    description = ("冻结模块清单并程序化枚举 full/remove-one 组合，在各条件与"
                   "主实验一致的前提下逐条真实运行、复算主指标与贡献度")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.dataset: AblationDataset | None = None
        self.computed_eval_sha = ""
        self.declaration_validation: dict[str, Any] = {}
        self.timing_validation: dict[str, Any] = {}
        self.conservation_validation: dict[str, Any] = {}
        self.undeclared_scan: list[dict[str, Any]] = []
        self.parity_records: dict[str, Any] = {}
        self.resolved_refs: dict[str, Any] = {}
        self.results: list[SampleResult] = []
        self.metrics: list[ConfigMetrics] = []
        self.contributions: list[Contribution] = []
        self.contributions_map: dict[str, Contribution] = {}
        self.full_metric_value = 0.0
        self.hash_chain: list[HashLink] = []
        self.chain_verification: dict[str, Any] = {}
        self.results_sha256 = ""
        self.determinism: dict[str, Any] = {}
        self.row_conservation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    # ---- 声明 / 守恒 / 一致性校验（任一不通过直接判不合格） ----
    def _validate_predeclaration(self) -> None:
        dataset = self.dataset
        assert dataset is not None
        decl = dataset.declaration
        self.declaration_validation = validate_declaration_record(decl)
        if not self.declaration_validation["ok"]:
            raise ModuleDeclarationError(
                "模块清单预声明不合规，显式拦截并判不合格："
                + ", ".join(self.declaration_validation["issues"]))
        if not decl.declared_fingerprint:
            decl.declared_fingerprint = decl.fingerprint
        self.timing_validation = validate_declaration_timing(
            decl.declared_at_utc,
            [c.run_at_utc for c in dataset.declared_runs])
        if not self.timing_validation["ok"]:
            raise TimestampOrderError(
                "声明时间未严格早于所有消融运行时间戳，显式拦截并判不合格："
                + ", ".join(self.timing_validation["violations"]))
        # 运行期新增未声明模块即拦截：逐个配置的活跃集合做子集扫描。
        self.undeclared_scan = []
        for config in dataset.declared_runs:
            observed = list(config.active_module_ids)
            if config.removed_module_id:
                observed.append(config.removed_module_id)
            scan = validate_no_undeclared_modules(
                decl.module_ids, observed, where=config.config_id)
            self.undeclared_scan.append(scan)
            if not scan["ok"]:
                raise UndeclaredModuleError(
                    f"配置 {config.config_id} 出现未声明模块，显式拦截并判不合格："
                    + ", ".join(scan["undeclared_module_ids"]))
        self.conservation_validation = validate_config_conservation(
            dataset.declared_runs, decl.module_ids)
        if not self.conservation_validation["ok"]:
            raise AblationConservationError(
                "消融组合守恒被破坏，显式拦截并判不合格："
                + ", ".join(self.conservation_validation["issues"]))

    def _validate_conditions(self) -> None:
        dataset = self.dataset
        assert dataset is not None
        main = dataset.main_experiment
        # 评估集 SHA-256 必须由原始样本真实计算，且与主实验声明一致。
        if not SHA256_RE.match(main.evaluation_set_sha256 or ""):
            raise EvaluationSetError("主实验评估集 SHA-256 声明格式不合规")
        if main.evaluation_set_sha256 != self.computed_eval_sha:
            raise EvaluationSetError(
                "主实验声明的评估集 SHA-256 与真实计算值不一致，"
                "显式拦截并判不合格")
        self.resolved_refs = validate_environment_refs(
            main, dataset.environment_registry, dataset.protocol_registry)
        records: list[dict[str, Any]] = []
        all_ok = True
        for config in dataset.declared_runs:
            parity = compare_conditions(main, config.conditions,
                                        where=config.config_id)
            # 运行条件的评估集 SHA-256 也要与真实计算值一致。
            if config.conditions.evaluation_set_sha256 != self.computed_eval_sha:
                parity["ok"] = False
                parity["mismatch_fields"] = list(parity["mismatch_fields"]) + [
                    "evaluation_set_sha256_vs_recomputed"]
            records.append(parity)
            if not parity["ok"]:
                all_ok = False
        self.parity_records = {
            "ok": all_ok,
            "compared_fields": list(PARITY_FIELDS) + ["params"],
            "records": records,
            "all_runs_match_main_experiment": all_ok,
        }
        if not all_ok:
            offenders = [r["where"] for r in records if not r["ok"]]
            raise ConditionMismatchError(
                "消融运行条件与主实验不一致，显式拦截并判不合格："
                + ", ".join(offenders))

    # ---- 真实逐条执行 ----
    def _execute_all_configs(self, seed: int) -> list[SampleResult]:
        """对每个配置在评估集每一条样本上真实执行（全量、无抽样、无兜底）。"""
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
        modules = dataset.declaration.modules
        results: list[SampleResult] = []
        for config in dataset.declared_runs:
            module_bias = module_aggregate_bias(
                modules, config.active_module_ids, labels)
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
                    label, confidence, probs = ablation_predict(
                        sample.features, weights, bias, labels, module_bias,
                        seed=seed, temperature=temperature,
                        delta_scale=delta_scale, feature_dim=feature_dim)
                    output = label
                    score = round(confidence, int(dataset.config["confidence_digits"]))
                    correct = (label == sample.gold_label)
                    probabilities = [round(p, int(dataset.config["confidence_digits"]))
                                     for p in probs]
                    if confidence < threshold:
                        error = "below_score_threshold"
                except AlgorithmConfigError as exc:
                    status = STATUS_FAILED
                    error = str(exc)
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                results.append(SampleResult(
                    config_id=config.config_id,
                    removed_module_id=config.removed_module_id,
                    active_module_ids=list(config.active_module_ids),
                    sample_id=sample.sample_id,
                    input_sha256=input_hash,
                    output=output,
                    score=score,
                    correct=correct,
                    status=status,
                    error=error,
                    system_id=config.conditions.system_id,
                    elapsed_ms=round(elapsed_ms, 6),
                    recorded_at_utc=io.utc_now_iso(),
                    probabilities=probabilities,
                ))
        return results

    def _compute_metrics(self) -> None:
        dataset = self.dataset
        assert dataset is not None
        by_config: dict[str, list[dict[str, Any]]] = {}
        for row in self.results:
            by_config.setdefault(row.config_id, []).append(row.to_dict())
        self.metrics = []
        for config in dataset.declared_runs:
            rows = by_config.get(config.config_id, [])
            self.metrics.append(recompute_config_metrics(
                rows, config_id=config.config_id,
                removed_module_id=config.removed_module_id,
                is_full=config.is_full,
                digits=int(dataset.config["confidence_digits"])))
        full_metrics = [m for m in self.metrics if m.is_full]
        if len(full_metrics) != 1:
            raise IntegrityError("full 配置的聚合指标不唯一")
        self.full_metric_value = full_metrics[0].primary_metric
        epsilon = float(dataset.config["contribution_epsilon"])
        self.contributions = []
        self.contributions_map = {}
        for metric in self.metrics:
            if metric.is_full or not metric.removed_module_id:
                continue
            contribution = compute_contribution(
                self.full_metric_value, metric.primary_metric,
                module_id=metric.removed_module_id,
                config_id=metric.config_id,
                row_count=metric.row_count,
                epsilon=epsilon,
                digits=int(dataset.config["confidence_digits"]))
            self.contributions.append(contribution)
            self.contributions_map[contribution.module_id] = contribution

    def _build_integrity(self) -> None:
        core_all = [result_core_projection(r) for r in self.results]
        self.results_sha256 = io.sha256_bytes(
            canonical_json(core_all).encode(io.ENCODING))
        self.hash_chain = build_hash_chain(
            [r.to_dict() for r in self.results])
        self.chain_verification = verify_hash_chain(
            self.hash_chain, [r.to_dict() for r in self.results])
        if not self.chain_verification["ok"]:
            raise IntegrityError("结果哈希链复核不通过")

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME,
                                              UPSTREAM_MAIN_EXPERIMENT_NUM])
        self.dataset = load_dataset(self.ctx)
        self.computed_eval_sha = canonical_evaluation_set_hash(
            self.dataset.raw_samples)

        # 1) 模块清单预声明：冻结指纹、时间先后、未声明模块、组合守恒。
        self._validate_predeclaration()
        # 2) 其余条件与主实验一致（含评估集 SHA-256 真实计算与环境引用）。
        self._validate_conditions()

        # 3) 固定种子确定性重跑（两次全量），比对核心结果字节级一致。
        seed = int(self.dataset.main_experiment.seed)
        reruns = max(2, int(self.dataset.config["determinism_reruns"]))
        runs = [self._execute_all_configs(seed) for _ in range(reruns)]
        core_runs = [canonical_json([result_core_projection(r) for r in batch])
                     for batch in runs]
        core_hashes = [io.sha256_bytes(text.encode(io.ENCODING))
                       for text in core_runs]
        byte_identical = all(text == core_runs[0] for text in core_runs)
        self.determinism = {
            "byte_identical": bool(byte_identical),
            "seed": seed,
            "reruns": reruns,
            "core_sha256_list": core_hashes,
            "first_core_sha256": core_hashes[0],
            "last_core_sha256": core_hashes[-1],
            "all_hashes_equal": len(set(core_hashes)) == 1,
        }
        if not byte_identical or len(set(core_hashes)) != 1:
            raise IntegrityError("固定种子确定性重跑核心结果不是字节级一致")
        self.results = runs[0]

        # 4) 全量逐条守恒 + 输入哈希复核。
        self.row_conservation = evaluate_row_conservation(
            [r.to_dict() for r in self.results], self.dataset.samples,
            self.dataset.raw_samples, len(self.dataset.declared_runs))
        if not self.row_conservation["ok"]:
            raise IntegrityError("全量逐条守恒/输入哈希复核不通过："
                                 + ", ".join(self.row_conservation["issues"]))

        # 5) 从逐条结果真实复算主指标与贡献度。
        self._compute_metrics()
        # 6) 结果哈希链与指纹。
        self._build_integrity()

        written = self._write()
        return self.ctx.result(
            artifacts=written,
            metrics={
                "evaluation_set_id": self.dataset.evaluation_set_id,
                "evaluation_set_size": len(self.dataset.samples),
                "evaluation_set_sha256": self.computed_eval_sha,
                "module_count": self.dataset.declaration.module_count,
                "config_count": len(self.dataset.declared_runs),
                "conservation_ok": self.conservation_validation["ok"],
                "declaration_timing_ok": self.timing_validation["ok"],
                "condition_parity_ok": self.parity_records["ok"],
                "undeclared_module_hits": sum(
                    1 for s in self.undeclared_scan if not s["ok"]),
                "full_primary_metric": self.full_metric_value,
                "contribution_count": len(self.contributions),
                "non_positive_contribution_count": sum(
                    1 for c in self.contributions if c.is_non_positive),
                "total_sample_results": len(self.results),
                "determinism_byte_identical": self.determinism["byte_identical"],
                "results_sha256": self.results_sha256,
                "hash_chain_length": len(self.hash_chain),
                "upstream_058_available":
                    self.dataset.upstream_cross_check["upstream_available"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": "SYNTHETIC_SELFTEST"
                if self.ctx.is_selftest else "RESEARCHER_INPUT",
            },
            note=("模块清单冻结并校验声明时间早于运行；组合守恒 full+逐个 "
                  "remove-one；各配置条件与主实验逐项一致后逐条真实运行并复算"
                  "主指标与贡献度；负贡献/意外提升显式标注；结果可复核重算"),
        )

    def _write(self) -> list[Any]:
        """写主产物 + 结构化/明细/复算/核验/自测/Markdown 多格式产物。"""
        dataset = self.dataset
        assert dataset is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        main = render_main_payload(self)
        written.append(store.write_json(ARTIFACT_MAIN, main))
        written.append(store.write_jsonl(
            ARTIFACT_RESULTS_JSONL, render_jsonl_records(self.results)))
        written.append(store.write_csv(
            ARTIFACT_TABLE_CSV, render_table_rows(self.metrics,
                                                  self.contributions_map),
            fieldnames=["config_id", "removed_module_id", "is_full",
                        "row_count", "primary_metric", "contribution",
                        "relative_ratio", "sign", "flags", "delta_vs_full"]))
        written.append(store.write_csv(
            ARTIFACT_DETAIL_CSV, render_detail_rows(self.results),
            fieldnames=["config_id", "removed_module_id", "sample_id",
                        "input_sha256", "output", "score", "correct",
                        "status", "error", "active_module_ids"]))
        written.append(store.write_json(
            ARTIFACT_CONTRIB_JSON, render_contributions_payload(self)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(self)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_text(ARTIFACT_MD, render_markdown(main)))

        # 落盘后从 JSONL 逐条读回，独立复算聚合 / 哈希链 / 结果指纹 / 贡献度。
        rows = io.read_jsonl(store.resolve(ARTIFACT_RESULTS_JSONL))
        by_config: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            by_config.setdefault(str(row.get("config_id")), []).append(row)
        recomputed_metrics: dict[str, dict[str, Any]] = {}
        for config in dataset.declared_runs:
            recomputed_metrics[config.config_id] = recompute_config_metrics(
                by_config.get(config.config_id, []),
                config_id=config.config_id,
                removed_module_id=config.removed_module_id,
                is_full=config.is_full,
                digits=int(dataset.config["confidence_digits"])).to_dict()
        recomputed_results_sha = io.sha256_bytes(
            canonical_json([result_core_projection(r) for r in rows])
            .encode(io.ENCODING))
        recomputed_chain_ok = verify_hash_chain(self.hash_chain, rows)["ok"]
        full_recomputed = next(
            (m for m in recomputed_metrics.values() if m.get("is_full")), {})
        epsilon = float(dataset.config["contribution_epsilon"])
        recomputed_contributions: list[dict[str, Any]] = []
        for config in dataset.declared_runs:
            if config.is_full or not config.removed_module_id:
                continue
            ablated = recomputed_metrics[config.config_id]["primary_metric"]
            recomputed_contributions.append(compute_contribution(
                float(full_recomputed.get("primary_metric", 0.0)),
                float(ablated), module_id=config.removed_module_id,
                config_id=config.config_id,
                row_count=recomputed_metrics[config.config_id]["row_count"],
                epsilon=epsilon,
                digits=int(dataset.config["confidence_digits"])).to_dict())
        written.append(store.write_json(
            ARTIFACT_RECOMPUTE,
            render_recompute_payload(self, rows, recomputed_metrics,
                                     recomputed_chain_ok,
                                     recomputed_results_sha,
                                     recomputed_contributions)))
        return written

    def _checks(self) -> list[Check]:
        """把 060 验收标准逐条转成基于产物内容 / 真实复算的可复核断言。"""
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

        decl = main.get("module_declaration", {})
        timing = main.get("declaration_timing", {})
        cons = main.get("combination_conservation", {})
        parity = main.get("condition_parity", {})
        results_payload = main.get("sample_results", [])
        table = main.get("result_table", [])
        contributions = main.get("contributions", [])
        expected_ids = {s.sample_id for s in dataset.samples}
        module_ids = dataset.declaration.module_ids

        checks.append(Check(
            "main_artifact_schema_complete",
            all(k in main for k in (
                "generated_at_utc", "module_declaration", "declaration_timing",
                "combination_conservation", "condition_parity",
                "configs", "sample_results", "aggregate_per_config",
                "result_table", "contributions", "hash_chain",
                "results_sha256", "determinism")),
            "主产物关键字段齐备", ARTIFACT_MAIN))

        checks.append(Check(
            "module_declaration_predates_all_runs",
            timing.get("ok") is True
            and timing.get("all_runs_strictly_after_declaration") is True
            and timing.get("run_count") == len(dataset.declared_runs)
            and not timing.get("violations"),
            "声明时间严格早于全部 " + str(timing.get("run_count", 0))
            + " 个消融运行时间戳", ARTIFACT_VERIFICATION))

        fingerprint = str(decl.get("fingerprint", ""))
        checks.append(Check(
            "module_list_frozen_with_sha256",
            bool(SHA256_RE.match(fingerprint))
            and fingerprint == module_list_fingerprint(module_ids)
            and fingerprint == str(decl.get("declared_fingerprint", ""))
            and bool(decl.get("frozen")),
            "模块 ID 列表冻结且 SHA-256 指纹与重算一致", ARTIFACT_VERIFICATION))

        checks.append(Check(
            "no_undeclared_module_at_runtime",
            bool(self.undeclared_scan)
            and all(s.get("ok") for s in self.undeclared_scan)
            and all(not s.get("undeclared_module_ids")
                    for s in self.undeclared_scan),
            "运行期活跃模块均为冻结清单子集，无未声明模块",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "combination_conservation_runs_eq_modules_plus_one",
            cons.get("ok") is True
            and cons.get("actual_run_count") == cons.get("module_count") + 1
            and cons.get("expected_run_count") == len(module_ids) + 1,
            "配置数 " + str(cons.get("actual_run_count", 0))
            + " = 模块数 " + str(cons.get("module_count", 0)) + " + 1",
            ARTIFACT_VERIFICATION))

        removed_counter = cons.get("removed_counter", {})
        checks.append(Check(
            "each_key_module_ablated_exactly_once",
            len(removed_counter) == len(module_ids)
            and all(removed_counter.get(mid) == 1 for mid in module_ids)
            and not cons.get("missing_remove_one")
            and not cons.get("duplicate_remove_one"),
            "每个模块恰好一次 remove-one，无缺项/重复", ARTIFACT_VERIFICATION))

        full_configs = [r for r in table if r.get("is_full") == 1]
        checks.append(Check(
            "full_reference_config_unique",
            len(full_configs) == 1
            and full_configs[0].get("removed_module_id") == "(none_full)",
            "full 参考配置唯一且无移除模块", ARTIFACT_TABLE_CSV))

        parity_records = parity.get("records", [])
        checks.append(Check(
            "all_runs_conditions_match_main_experiment",
            parity.get("ok") is True
            and parity.get("all_runs_match_main_experiment") is True
            and len(parity_records) == len(dataset.declared_runs)
            and all(r.get("ok") and not r.get("mismatch_fields")
                    for r in parity_records)
            and {f for r in parity_records
                 for f in r.get("compared_fields", [])} ==
            set(PARITY_FIELDS) | {"params"},
            "种子/评估集 SHA/环境快照/协议/参数逐项与主实验一致",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "evaluation_set_sha256_recomputed_and_equal",
            bool(SHA256_RE.match(self.computed_eval_sha or ""))
            and main.get("evaluation_set_sha256") == self.computed_eval_sha
            and str(main.get("main_experiment_conditions", {}).get(
                "evaluation_set_sha256", "")) == self.computed_eval_sha,
            "评估集 SHA-256 由原始样本真实计算且与主实验一致",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "full_coverage_per_config_no_sampling",
            len(results_payload) == len(dataset.samples) * len(dataset.declared_runs)
            and self.row_conservation.get("ok") is True
            and all(by_ids == len(dataset.samples)
                    for by_ids in self.row_conservation.get(
                        "per_config_counts", {}).values()),
            "每个配置都在 " + str(len(dataset.samples))
            + " 条样本上逐条运行，无抽样", ARTIFACT_RESULTS_JSONL))

        expected_hash = {str(raw.get("sample_id", "")): sample_input_hash(raw)
                         for raw in dataset.raw_samples}
        checks.append(Check(
            "per_result_input_hashes_reproducible",
            bool(results_payload) and all(
                r.get("input_sha256") == expected_hash.get(r.get("sample_id"))
                for r in results_payload),
            "逐条输入 SHA-256 均可由原始样本重算一致",
            ARTIFACT_RESULTS_JSONL))

        # 主指标由逐条结果复算一致（读落盘 JSONL 独立复算）。
        try:
            jsonl_rows = io.read_jsonl(store.resolve(ARTIFACT_RESULTS_JSONL))
        except (OSError, ValueError):
            jsonl_rows = []
        by_config_rows: dict[str, list[dict[str, Any]]] = {}
        for row in jsonl_rows:
            by_config_rows.setdefault(str(row.get("config_id")), []).append(row)
        metrics_match = bool(jsonl_rows) and all(
            recompute_config_metrics(
                by_config_rows.get(m.get("config_id"), []),
                config_id=str(m.get("config_id")),
                removed_module_id=str(m.get("removed_module_id")),
                is_full=bool(m.get("is_full")),
                digits=int(dataset.config["confidence_digits"])).to_dict() == m
            for m in main.get("aggregate_per_config", []))
        checks.append(Check(
            "primary_metric_recomputed_from_per_sample_rows",
            metrics_match,
            "各配置主指标从落盘逐条结果独立复算一致",
            ARTIFACT_RECOMPUTE))

        full_metric = self.full_metric_value
        contribution_ok = bool(contributions) and all(
            abs((full_metric - c.get("ablated_metric", 0.0))
                - c.get("signed_delta", 0.0)) <= 1e-6
            and abs(c.get("delta_vs_full", 0.0)
                    + c.get("signed_delta", 0.0)) <= 1e-6
            for c in contributions)
        checks.append(Check(
            "contribution_recomputable_full_minus_ablated",
            contribution_ok and len(contributions) == len(module_ids),
            "贡献度 = full 主指标 − 消融主指标，含符号/比例且与差值相反数一致",
            ARTIFACT_CONTRIB_JSON))

        non_positive = [c for c in contributions
                        if c.get("sign") in (SIGN_NEGATIVE, SIGN_ZERO)]
        checks.append(Check(
            "negative_and_unexpected_gain_explicitly_flagged",
            all(any(f in NON_POSITIVE_FLAGS for f in c.get("flags", []))
                for c in non_positive)
            and len(main.get("non_positive_annotations", [])) == len(non_positive),
            "负贡献/意外提升/零贡献均显式标注且不隐藏，标注数 "
            + str(len(non_positive)), ARTIFACT_CONTRIB_JSON))

        checks.append(Check(
            "non_positive_contribution_present_and_visible",
            len(non_positive) >= 1
            and all(c.get("module_id") and c.get("config_id")
                    for c in non_positive),
            "至少存在一个非正贡献配置且已在结果中显式列出",
            ARTIFACT_MD))

        chain = main.get("hash_chain", [])
        recomputed_chain = build_hash_chain(jsonl_rows)
        checks.append(Check(
            "result_hash_chain_reproducible",
            bool(chain) and len(chain) == len(jsonl_rows)
            and [l.get("hash") for l in chain]
            == [l.hash for l in recomputed_chain]
            and main.get("hash_chain_verification", {}).get("ok") is True,
            "全部逐条结果哈希链可由落盘 JSONL 完整复算",
            ARTIFACT_VERIFICATION))

        recomputed_sha = io.sha256_bytes(
            canonical_json([result_core_projection(r) for r in jsonl_rows])
            .encode(io.ENCODING))
        checks.append(Check(
            "results_sha256_reproducible",
            bool(jsonl_rows) and recomputed_sha == main.get("results_sha256"),
            "逐条结果 SHA-256 可由核心投影复核重算一致",
            ARTIFACT_RECOMPUTE))

        det = main.get("determinism", {})
        checks.append(Check(
            "determinism_rerun_byte_identical",
            det.get("byte_identical") is True
            and det.get("all_hashes_equal") is True
            and det.get("first_core_sha256") == det.get("last_core_sha256")
            and det.get("reruns", 0) >= 2,
            "固定种子多次全量重跑核心结果字节级一致",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "ablation_table_row_count_matches_configs",
            len(io.read_csv(store.resolve(ARTIFACT_TABLE_CSV)))
            == len(dataset.declared_runs)
            and len(table) == len(dataset.declared_runs)
            and all("delta_vs_full" in row and "row_count" in row
                    for row in table),
            "消融结果表行数与配置数一致且含贡献度/与 full 差值列",
            ARTIFACT_TABLE_CSV))

        checks.append(Check(
            "multi_format_artifacts_present",
            all(store.exists(a) for a in (
                ARTIFACT_MAIN, ARTIFACT_RESULTS_JSONL, ARTIFACT_TABLE_CSV,
                ARTIFACT_DETAIL_CSV, ARTIFACT_CONTRIB_JSON,
                ARTIFACT_VERIFICATION, ARTIFACT_RECOMPUTE,
                ARTIFACT_SELFTEST, ARTIFACT_MD)),
            "JSON 主产物 + CSV/JSONL/Markdown + 核验/复算/自测多格式齐备",
            ARTIFACT_MD))

        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and len(self.selftest_results) >= 40
            and all(c["passed"] for c in self.selftest_results),
            "内嵌自测 " + str(sum(1 for c in self.selftest_results
                                  if c["passed"]))
            + "/" + str(len(self.selftest_results)) + " 通过",
            ARTIFACT_SELFTEST))

        checks.append(Check(
            "structured_json_roundtrip",
            all(Contribution.from_dict(c).to_dict() == c
                for c in contributions)
            and all(ConfigMetrics.from_dict(m).to_dict() == m
                    for m in main.get("aggregate_per_config", [])),
            "贡献度与聚合指标记录 JSON 往返一致", ARTIFACT_CONTRIB_JSON))

        report = store.read_text(ARTIFACT_MD) \
            if store.exists(ARTIFACT_MD) else ""
        checks.append(Check(
            "markdown_report_states_acceptance_and_configs",
            bool(report)
            and spec_of(STEP_NUM).acceptance[:8] in report
            and all(c.get("config_id") in report
                    for c in main.get("configs", [])),
            "Markdown 报告回写验收标准并覆盖全部配置 ID", ARTIFACT_MD))

        checks.append(Check(
            "upstream_cross_check_recorded_truthfully",
            isinstance(main.get("upstream_cross_check", {}).get(
                "upstream_available"), bool)
            and "evaluation_set_sha256_match" in main.get("upstream_cross_check", {}),
            "058 主实验上游交叉核对如实记录可用性与评估集指纹比对",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step060


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 060 ablation_study：模块预声明、组合守恒、"
                    "条件一致性与真实消融计算")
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
