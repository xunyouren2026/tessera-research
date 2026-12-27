# -*- coding: utf-8 -*-
"""步骤 061/100 · sensitivity_study（敏感性研究）。

规格（来自 steps_data.py，本文件不复制、不改写规格文本，运行时按需读取）：
    职责  : 敏感性实验：换参数 / 模型 / 提示词
    输入  : 058
    输出  : 敏感性结果
    产物  : outputs/061_sensitivity.json
    验收  : 变更维度预先声明；每个变体报告主指标；稳健性可量化

本模块把"敏感性研究"落实为一套可复算、可复核、可追溯的真实计算，而不是
把若干分数写成常量。核心链路如下：

    1) 变更维度预先声明
       - 每条声明含维度 ID、参数路径(param_path)、取值网格(grid)、声明时间
         (declared_at)、取值边界(bounds)、基线值(baseline)、维度类型(kind)。
       - 声明时间必须严格早于运行时间戳(run.timestamp)。程序用确定性时间戳
         解析与比较，计算出"声明-运行"时间差(gap seconds)。
       - 对声明集合做规范化序列化并取 SHA-256，得到"冻结指纹"
         (freeze_fingerprint)。该指纹在产物落盘后仍可由产物内容重算比对。
       - 运行期若出现任何未声明的维度 ID（runtime_observations 或变体引用了
         未声明的参数路径），立即以 UndeclaredDimensionError 拦截，不静默忽略。

    2) 变体枚举（笛卡尔积 + 去重 + 守恒）
       - 对各维度 grid 做 itertools.product，生成全部参数组合；
         expected_count = 各维度网格长度的乘积。
       - 网格边界与非法值（非数值 / NaN / Inf / 越界 / 网格内重复 / 空网格 /
         baseline 越界 / 非法维度 ID / 非法 kind / 非法时间戳）逐条校验并拦截。
       - 每个组合计算 variant_fingerprint，按指纹去重；generated_count、
         unique_count、expected_count 三者相等即"变体数守恒"(conserved)。

    3) 在真实评估集上确定性运行并真实计算主指标
       - 评估集由输入材料录入（每条含 sample_id / feature / score / label）。
       - 固定 master_seed 生成一份共享的确定性扰动分数 noised_scores
         （random.Random(master_seed).gauss），所有变体共用同一份扰动，保证
         变体间配对可比、同种子可复算。
       - 每个变体用其参数组合构造 VariantConfig，逐样本走
         sigmoid(((score-0.5)*4 + w*feature + bias)/temperature) 得到概率，
         再按 threshold 判定预测标签；由混淆矩阵真实算出主指标（accuracy /
         f1 / precision / recall / balanced_accuracy）。
       - 每个变体还真实计算：与基线差(delta)、相对变化(rel_change)、样本量、
         状态(status)、精度/召回/F1、bootstrap 置信区间（按变体派生固定种子）、
         相对基线的 McNemar 配对检验(b/c/z/p)。指标全部运行时算出，不硬编码。

    4) 逐变体报告主指标
       - 每个变体输出一条 MetricReport：value / baseline_value / delta /
         rel_change / sample_size / status / 辅助指标 / CI / 配对检验量。

    5) 稳健性量化
       - 基于全部变体主指标值计算：极差(range)、均值(mean)、样本标准差
         (stdev)、变异系数(cv)、最好/最坏变体(best/worst)。
       - 结论翻转检测：以基线为参照，逐变体记录
         (a) 达标性翻转 qualification_flip：主指标是否越过 pass_threshold 发生改变；
         (b) 方向翻转 direction_flip：相对基线的指标变化达到 min_effect 幅度且
             方向不再为 flat（改善 / 退化）；
         (c) 显著性翻转 significance_flip：相对基线的 McNemar 配对差异在 alpha
             水平下统计显著（基线自身与自身比较恒不显著）。
         任一为真即记录 flipped=True。翻转清单、计数、翻转率、以及所依赖的
         全部阈值(pass_threshold / alpha / min_effect) 都显式写入产物与报告。

    6) 可追溯与可复核
       - 逐条运行记录 RunRecord 串成哈希链：record_hash =
         SHA256(prev_hash + canonical(运行核心))；genesis 由冻结指纹、运行时间戳、
         master_seed 派生。提供 verify_run_chain 与独立重算 chain_head。
       - recompute_metrics_from_payload 只依赖主产物内容即可重算全部变体指标、
         冻结指纹与哈希链，产出 recomputation_verified 布尔。
       - 数据血缘来自 ctx.require_input 与 ctx.upstream(58, optional=True)，
         上游可用/不可用如实记录，缺失不作失败。

    7) 多格式渲染
       - 主产物 061_sensitivity.json（完整结构化结果，自包含评估集便于复核）；
       - 061_variants.csv（逐变体明细）、061_variants.jsonl（逐条运行记录）、
       - 061_robustness.md（稳健性报告，含口径、阈值、翻转清单、复算结论）、
       - 061_robustness_summary.csv、061_self_test.json、061_verification.json。

本模块明确不做、也绝不伪装做的事：
    * 不替研究者撰写"模型是否稳健"的结论文字；只输出可量化的度量、方向与阈值。
    * 不写死任何主指标数值、p 值、样本量或达标结论；全部来自输入与真实计算。
    * 不把本地格式校验说成已查证；不伪造上游 058 产物；缺输入即由框架阻塞。
    * 不用合成自检材料充当科研证据；自检材料始终标注 SYNTHETIC。
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import re
import sys as _sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（061_sensitivity_study/），不是 Python 包。
# 加入项目根，使 `python 061_sensitivity_study/s061_sensitivity_study.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量、编译期正则与允许集合
# ---------------------------------------------------------------------------

STEP_NUM = 61
SLUG = "sensitivity_study"

# 输入材料名（selftest 模式读 selftest_inputs/，real 模式读 inputs/）
INPUT_NAME = "061_input"

# 产物文件名
ARTIFACT_JSON = "061_sensitivity.json"
ARTIFACT_VARIANTS_CSV = "061_variants.csv"
ARTIFACT_VARIANTS_JSONL = "061_variants.jsonl"
ARTIFACT_ROBUSTNESS_MD = "061_robustness.md"
ARTIFACT_ROBUSTNESS_CSV = "061_robustness_summary.csv"
ARTIFACT_SELFTEST = "061_self_test.json"
ARTIFACT_VERIFICATION = "061_verification.json"

# 方法学默认参数：全部允许被 ctx.config_value() 覆盖，也允许由输入 run 段给出。
DEFAULT_PASS_THRESHOLD = 0.80
DEFAULT_ALPHA = 0.05
DEFAULT_MIN_EFFECT = 0.02
DEFAULT_NOISE_SIGMA = 0.0
DEFAULT_BOOTSTRAP_REPLICATIONS = 200
DEFAULT_BOOTSTRAP_CI_LEVEL = 0.95
DEFAULT_EVAL_METRIC = "accuracy"
DEFAULT_NULL_REFERENCE = "majority"
DEFAULT_MASTER_SEED = 20261115

DEFAULT_THRESHOLD = 0.50
DEFAULT_FEATURE_WEIGHT = 0.0
DEFAULT_TEMPERATURE = 1.0
DEFAULT_BIAS = 0.0

# 数值保护：temperature 下限、浮点比较容差、相对变化保护、bootstrap 最小次数
_EPS = 1e-9
_REL_TOL = 1e-9
_MIN_BOOTSTRAP = 10
_LOGIT_SCALE = 4.0

# 允许的维度类型（参数 / 模型 / 提示词 / 数据 / 随机种子）
DIMENSION_KINDS = frozenset({
    "parameter", "model", "prompt", "data", "random_seed",
})

# 支持的主指标（真实由混淆矩阵计算）
SUPPORTED_METRICS = frozenset({
    "accuracy", "f1", "precision", "recall", "balanced_accuracy",
})

# 允许的状态标签（真实由 delta / is_baseline / min_effect 计算）
STATUS_LABELS = frozenset({"baseline", "improved", "degraded", "stable"})

# 允许的方向标签
DIRECTION_LABELS = frozenset({"flat", "increase", "decrease"})

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 维度 ID / 参数路径的合法命名（防止注入任意键破坏冻结指纹）
_DIMENSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_PARAM_PATH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")

# Abramowitz & Stegun 7.1.26 误差函数近似的系数
_ERF_A1 = 0.254829592
_ERF_A2 = -0.284496736
_ERF_A3 = 1.421413741
_ERF_A4 = -1.453152027
_ERF_A5 = 1.061405429
_ERF_P = 0.3275911


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序/数值错误"
# ---------------------------------------------------------------------------


class GridValidationError(ValueError):
    """扰动维度声明 / 取值网格 / 边界不合规（属于输入材料问题）。"""


class PredeclarationError(ValueError):
    """变更维度未满足"声明时间早于运行时间戳"的预先声明约束。"""


class UndeclaredDimensionError(ValueError):
    """运行期出现了未在预声明集合中的变更维度，必须拦截。"""


class EvaluationSetError(ValueError):
    """评估集样本不合规（缺字段 / label 非法 / 分数越界 / 空集）。"""


class SensitivityComputeError(RuntimeError):
    """敏感性计算过程中的数值异常（程序或数据触发的非法运算）。"""


class FingerprintMismatchError(RuntimeError):
    """冻结指纹 / 运行记录哈希链复核不一致。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带 to_dict()/from_dict()，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class DimensionDecl:
    """一个预先声明的变更维度。"""

    dimension_id: str
    param_path: str
    kind: str
    grid: list[float]
    baseline: float
    bounds: tuple[float, float]
    declared_at: str
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension_id": self.dimension_id,
            "param_path": self.param_path,
            "kind": self.kind,
            "grid": [float(v) for v in self.grid],
            "baseline": float(self.baseline),
            "bounds": [float(self.bounds[0]), float(self.bounds[1])],
            "declared_at": self.declared_at,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DimensionDecl":
        raw_bounds = payload["bounds"]
        return cls(
            dimension_id=str(payload["dimension_id"]),
            param_path=str(payload["param_path"]),
            kind=str(payload["kind"]),
            grid=[float(v) for v in payload["grid"]],
            baseline=float(payload["baseline"]),
            bounds=(float(raw_bounds[0]), float(raw_bounds[1])),
            declared_at=str(payload["declared_at"]),
            description=str(payload.get("description", "")),
        )

    def identity(self) -> str:
        return f"{self.dimension_id}:{self.param_path}"

    def contains(self, value: float) -> bool:
        low, high = self.bounds
        return (low - _REL_TOL) <= value <= (high + _REL_TOL)


@dataclass
class VariantConfig:
    """一次评估运行使用的完整参数组合。"""

    threshold: float
    feature_weight: float
    temperature: float
    bias: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "threshold": float(self.threshold),
            "feature_weight": float(self.feature_weight),
            "temperature": float(self.temperature),
            "bias": float(self.bias),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariantConfig":
        return cls(
            threshold=float(payload["threshold"]),
            feature_weight=float(payload["feature_weight"]),
            temperature=float(payload["temperature"]),
            bias=float(payload["bias"]),
        )

    @classmethod
    def from_assignments(cls, assignments: Mapping[str, Any],
                         baseline_config: Mapping[str, Any]) -> "VariantConfig":
        """把枚举出的 {param_path: value} 补全为完整配置；未声明维度不参与。"""
        return cls(
            threshold=float(assignments.get(
                "threshold", baseline_config.get("threshold", DEFAULT_THRESHOLD))),
            feature_weight=float(assignments.get(
                "feature_weight",
                baseline_config.get("feature_weight", DEFAULT_FEATURE_WEIGHT))),
            temperature=float(assignments.get(
                "temperature",
                baseline_config.get("temperature", DEFAULT_TEMPERATURE))),
            bias=float(assignments.get(
                "bias", baseline_config.get("bias", DEFAULT_BIAS))),
        )


@dataclass
class VariantSpec:
    """一个枚举出的变体（参数组合 + 指纹 + 固定运行种子）。"""

    variant_id: str
    assignments: dict[str, float]
    fingerprint: str
    is_baseline: bool
    run_seed: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "assignments": {str(k): float(v) for k, v in self.assignments.items()},
            "fingerprint": self.fingerprint,
            "is_baseline": bool(self.is_baseline),
            "run_seed": int(self.run_seed),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VariantSpec":
        return cls(
            variant_id=str(payload["variant_id"]),
            assignments={str(k): float(v)
                         for k, v in payload["assignments"].items()},
            fingerprint=str(payload["fingerprint"]),
            is_baseline=bool(payload["is_baseline"]),
            run_seed=int(payload["run_seed"]),
        )


@dataclass
class EvalCore:
    """一次评估的原始结果（逐样本预测 + 混淆矩阵 + 主/辅指标）。"""

    preds: list[int]
    metric: float
    precision: float
    recall: float
    f1: float
    tp: int
    fp: int
    tn: int
    fn: int
    sample_size: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "preds": list(self.preds),
            "metric": float(self.metric),
            "precision": float(self.precision),
            "recall": float(self.recall),
            "f1": float(self.f1),
            "tp": int(self.tp), "fp": int(self.fp),
            "tn": int(self.tn), "fn": int(self.fn),
            "sample_size": int(self.sample_size),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalCore":
        return cls(
            preds=[int(v) for v in payload["preds"]],
            metric=float(payload["metric"]),
            precision=float(payload["precision"]),
            recall=float(payload["recall"]),
            f1=float(payload["f1"]),
            tp=int(payload["tp"]), fp=int(payload["fp"]),
            tn=int(payload["tn"]), fn=int(payload["fn"]),
            sample_size=int(payload["sample_size"]),
        )


@dataclass
class MetricReport:
    """一个变体的主指标报告（验收要求"每个变体报告主指标"）。"""

    variant_id: str
    metric_name: str
    value: float
    baseline_value: float
    delta: float
    rel_change: float
    sample_size: int
    precision: float
    recall: float
    f1: float
    ci_low: float
    ci_high: float
    mcnemar_b: int
    mcnemar_c: int
    mcnemar_z: float
    mcnemar_p: float
    status: str
    qualifies: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "metric_name": self.metric_name,
            "value": float(self.value),
            "baseline_value": float(self.baseline_value),
            "delta": float(self.delta),
            "rel_change": float(self.rel_change),
            "sample_size": int(self.sample_size),
            "precision": float(self.precision),
            "recall": float(self.recall),
            "f1": float(self.f1),
            "ci_low": float(self.ci_low),
            "ci_high": float(self.ci_high),
            "mcnemar_b": int(self.mcnemar_b),
            "mcnemar_c": int(self.mcnemar_c),
            "mcnemar_z": float(self.mcnemar_z),
            "mcnemar_p": float(self.mcnemar_p),
            "status": self.status,
            "qualifies": bool(self.qualifies),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricReport":
        return cls(
            variant_id=str(payload["variant_id"]),
            metric_name=str(payload["metric_name"]),
            value=float(payload["value"]),
            baseline_value=float(payload["baseline_value"]),
            delta=float(payload["delta"]),
            rel_change=float(payload["rel_change"]),
            sample_size=int(payload["sample_size"]),
            precision=float(payload["precision"]),
            recall=float(payload["recall"]),
            f1=float(payload["f1"]),
            ci_low=float(payload["ci_low"]),
            ci_high=float(payload["ci_high"]),
            mcnemar_b=int(payload["mcnemar_b"]),
            mcnemar_c=int(payload["mcnemar_c"]),
            mcnemar_z=float(payload["mcnemar_z"]),
            mcnemar_p=float(payload["mcnemar_p"]),
            status=str(payload["status"]),
            qualifies=bool(payload["qualifies"]),
        )


@dataclass
class ConclusionFlip:
    """一个变体相对基线的结论翻转记录（含阈值）。"""

    variant_id: str
    baseline_qualifies: bool
    variant_qualifies: bool
    delta: float
    direction: str
    mcnemar_p: float
    significant: bool
    qualification_flip: bool
    direction_flip: bool
    significance_flip: bool
    flipped: bool
    thresholds: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "baseline_qualifies": bool(self.baseline_qualifies),
            "variant_qualifies": bool(self.variant_qualifies),
            "delta": float(self.delta),
            "direction": self.direction,
            "mcnemar_p": float(self.mcnemar_p),
            "significant": bool(self.significant),
            "qualification_flip": bool(self.qualification_flip),
            "direction_flip": bool(self.direction_flip),
            "significance_flip": bool(self.significance_flip),
            "flipped": bool(self.flipped),
            "thresholds": dict(self.thresholds),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConclusionFlip":
        return cls(
            variant_id=str(payload["variant_id"]),
            baseline_qualifies=bool(payload["baseline_qualifies"]),
            variant_qualifies=bool(payload["variant_qualifies"]),
            delta=float(payload["delta"]),
            direction=str(payload["direction"]),
            mcnemar_p=float(payload["mcnemar_p"]),
            significant=bool(payload["significant"]),
            qualification_flip=bool(payload["qualification_flip"]),
            direction_flip=bool(payload["direction_flip"]),
            significance_flip=bool(payload["significance_flip"]),
            flipped=bool(payload["flipped"]),
            thresholds=dict(payload["thresholds"]),
        )


@dataclass
class RunRecord:
    """一条变体运行记录，参与结果哈希链。"""

    seq: int
    variant_id: str
    fingerprint: str
    run_seed: int
    metric_value: float
    sample_size: int
    status: str
    prev_hash: str
    record_hash: str

    def core(self) -> dict[str, Any]:
        """参与哈希的运行核心（不含前驱/自身哈希，避免自引用）。

        必须与 make_chain_core() 的字段集合完全一致：链的顺序已由
        prev_hash 保证，seq 仅用于产物展示，不参与哈希，否则复核时
        构造出的核心与建链时的核心不同，哈希链会误判为不一致。
        """
        return {
            "variant_id": self.variant_id,
            "fingerprint": self.fingerprint,
            "run_seed": int(self.run_seed),
            "metric_value": float(self.metric_value),
            "sample_size": int(self.sample_size),
            "status": self.status,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": int(self.seq),
            "variant_id": self.variant_id,
            "fingerprint": self.fingerprint,
            "run_seed": int(self.run_seed),
            "metric_value": float(self.metric_value),
            "sample_size": int(self.sample_size),
            "status": self.status,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RunRecord":
        return cls(
            seq=int(payload["seq"]),
            variant_id=str(payload["variant_id"]),
            fingerprint=str(payload["fingerprint"]),
            run_seed=int(payload["run_seed"]),
            metric_value=float(payload["metric_value"]),
            sample_size=int(payload["sample_size"]),
            status=str(payload["status"]),
            prev_hash=str(payload["prev_hash"]),
            record_hash=str(payload["record_hash"]),
        )


@dataclass
class RobustnessSummary:
    """稳健性量化结果。"""

    metric_name: str
    n_variants: int
    values: list[float]
    minimum: float
    maximum: float
    metric_range: float
    mean: float
    stdev: float
    cv: float
    best_variant_id: str
    worst_variant_id: str
    baseline_metric: float
    flip_count: int
    flip_rate: float
    flip_variant_ids: list[str]
    thresholds: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_name": self.metric_name,
            "n_variants": int(self.n_variants),
            "values": [float(v) for v in self.values],
            "minimum": float(self.minimum),
            "maximum": float(self.maximum),
            "metric_range": float(self.metric_range),
            "mean": float(self.mean),
            "stdev": float(self.stdev),
            "cv": float(self.cv),
            "best_variant_id": self.best_variant_id,
            "worst_variant_id": self.worst_variant_id,
            "baseline_metric": float(self.baseline_metric),
            "flip_count": int(self.flip_count),
            "flip_rate": float(self.flip_rate),
            "flip_variant_ids": list(self.flip_variant_ids),
            "thresholds": dict(self.thresholds),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RobustnessSummary":
        return cls(
            metric_name=str(payload["metric_name"]),
            n_variants=int(payload["n_variants"]),
            values=[float(v) for v in payload["values"]],
            minimum=float(payload["minimum"]),
            maximum=float(payload["maximum"]),
            metric_range=float(payload["metric_range"]),
            mean=float(payload["mean"]),
            stdev=float(payload["stdev"]),
            cv=float(payload["cv"]),
            best_variant_id=str(payload["best_variant_id"]),
            worst_variant_id=str(payload["worst_variant_id"]),
            baseline_metric=float(payload["baseline_metric"]),
            flip_count=int(payload["flip_count"]),
            flip_rate=float(payload["flip_rate"]),
            flip_variant_ids=[str(v) for v in payload["flip_variant_ids"]],
            thresholds=dict(payload["thresholds"]),
        )


@dataclass
class SensitivityDataset:
    """输入材料的结构化模型（含数据血缘标记）。"""

    synthetic: bool
    notice: str
    project_title: str
    run: dict[str, Any]
    dimensions: list[DimensionDecl]
    baseline_config: dict[str, Any]
    runtime_observations: list[dict[str, Any]]
    evaluation_set: list[dict[str, Any]]
    data_origin: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "project_title": self.project_title,
            "run": dict(self.run),
            "dimensions": [d.to_dict() for d in self.dimensions],
            "baseline_config": dict(self.baseline_config),
            "runtime_observations": [dict(o) for o in self.runtime_observations],
            "evaluation_set": [dict(r) for r in self.evaluation_set],
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SensitivityDataset":
        return cls(
            synthetic=bool(payload["synthetic"]),
            notice=str(payload["notice"]),
            project_title=str(payload["project_title"]),
            run=dict(payload["run"]),
            dimensions=[DimensionDecl.from_dict(d)
                        for d in payload["dimensions"]],
            baseline_config=dict(payload["baseline_config"]),
            runtime_observations=[dict(o)
                                  for o in payload["runtime_observations"]],
            evaluation_set=[dict(r) for r in payload["evaluation_set"]],
            data_origin=str(payload["data_origin"]),
        )


@dataclass
class SensitivityOutcome:
    """主产物的完整可序列化载荷（自包含，便于只依赖产物复核重算）。"""

    step: int = STEP_NUM
    slug: str = SLUG
    artifact_name: str = ARTIFACT_JSON
    spec_duty: str = ""
    spec_acceptance: str = ""
    run_timestamp: str = ""
    executed_at: str = ""
    declared_at_max: str = ""
    declaration: dict[str, Any] = field(default_factory=dict)
    enumeration: dict[str, Any] = field(default_factory=dict)
    baseline_config: dict[str, Any] = field(default_factory=dict)
    baseline: dict[str, Any] = field(default_factory=dict)
    variant_reports: list[dict[str, Any]] = field(default_factory=list)
    flips: list[dict[str, Any]] = field(default_factory=list)
    robustness: dict[str, Any] = field(default_factory=dict)
    run_records: list[dict[str, Any]] = field(default_factory=list)
    genesis: str = ""
    chain_head: str = ""
    chain_verified: bool = False
    recomputation_verified: bool = False
    evaluation_set: list[dict[str, Any]] = field(default_factory=list)
    evaluation_set_summary: dict[str, Any] = field(default_factory=dict)
    thresholds: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    runtime_guard: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": int(self.step),
            "slug": self.slug,
            "artifact_name": self.artifact_name,
            "spec_duty": self.spec_duty,
            "spec_acceptance": self.spec_acceptance,
            "run_timestamp": self.run_timestamp,
            "executed_at": self.executed_at,
            "declared_at_max": self.declared_at_max,
            "declaration": dict(self.declaration),
            "enumeration": dict(self.enumeration),
            "baseline_config": dict(self.baseline_config),
            "baseline": dict(self.baseline),
            "variant_reports": [dict(r) for r in self.variant_reports],
            "flips": [dict(f) for f in self.flips],
            "robustness": dict(self.robustness),
            "run_records": [dict(r) for r in self.run_records],
            "genesis": self.genesis,
            "chain_head": self.chain_head,
            "chain_verified": bool(self.chain_verified),
            "recomputation_verified": bool(self.recomputation_verified),
            "evaluation_set": [dict(r) for r in self.evaluation_set],
            "evaluation_set_summary": dict(self.evaluation_set_summary),
            "thresholds": dict(self.thresholds),
            "config": dict(self.config),
            "provenance": dict(self.provenance),
            "runtime_guard": dict(self.runtime_guard),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SensitivityOutcome":
        return cls(
            step=int(payload["step"]),
            slug=str(payload["slug"]),
            artifact_name=str(payload["artifact_name"]),
            spec_duty=str(payload["spec_duty"]),
            spec_acceptance=str(payload["spec_acceptance"]),
            run_timestamp=str(payload["run_timestamp"]),
            executed_at=str(payload["executed_at"]),
            declared_at_max=str(payload["declared_at_max"]),
            declaration=dict(payload["declaration"]),
            enumeration=dict(payload["enumeration"]),
            baseline_config=dict(payload["baseline_config"]),
            baseline=dict(payload["baseline"]),
            variant_reports=[dict(r) for r in payload["variant_reports"]],
            flips=[dict(f) for f in payload["flips"]],
            robustness=dict(payload["robustness"]),
            run_records=[dict(r) for r in payload["run_records"]],
            genesis=str(payload["genesis"]),
            chain_head=str(payload["chain_head"]),
            chain_verified=bool(payload["chain_verified"]),
            recomputation_verified=bool(payload["recomputation_verified"]),
            evaluation_set=[dict(r) for r in payload["evaluation_set"]],
            evaluation_set_summary=dict(payload["evaluation_set_summary"]),
            thresholds=dict(payload["thresholds"]),
            config=dict(payload["config"]),
            provenance=dict(payload["provenance"]),
            runtime_guard=dict(payload["runtime_guard"]),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法（文本 / 解析 / 数值内核 / 统计 / 枚举 / 指纹 / 哈希链）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格，用于说明文字的确定性比对。"""
    return " ".join(str(text).split())


def safe_slug(text: str, *, max_length: int = 48) -> str:
    """把任意文本收敛为仅含字母数字与 -_. 的安全标识。"""
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", str(text).strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned[:max_length] or "unnamed"


def parse_iso_timestamp(raw: str) -> datetime:
    """把 ISO-8601 时间戳解析为 UTC aware datetime；非法即抛异常。"""
    text = str(raw).strip()
    if not text:
        raise PredeclarationError("时间戳为空")
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise PredeclarationError(f"时间戳无法解析：{text!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def timestamp_gap_seconds(earlier: str, later: str) -> float:
    """later - earlier 的秒数（aware UTC），用于声明-运行时间差。"""
    delta = parse_iso_timestamp(later) - parse_iso_timestamp(earlier)
    return float(delta.total_seconds())


def coerce_finite(value: Any, where: str) -> float:
    """把输入数值收敛为有限 float；非数值 / NaN / Inf 一律拦截。"""
    if isinstance(value, bool):
        raise GridValidationError(f"{where} 不接受布尔值")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise GridValidationError(f"{where} 不是数值：{value!r}") from exc
    if not math.isfinite(number):
        raise GridValidationError(f"{where} 不是有限数值：{value!r}")
    return number


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _sigmoid(x: float) -> float:
    """数值稳定的 logistic 函数。"""
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _erf(x: float) -> float:
    """Abramowitz & Stegun 7.1.26 误差函数近似（最大绝对误差约 1.5e-7）。"""
    sign = 1.0 if x >= 0.0 else -1.0
    ax = abs(x)
    t = 1.0 / (1.0 + _ERF_P * ax)
    poly = ((((_ERF_A5 * t + _ERF_A4) * t + _ERF_A3) * t
             + _ERF_A2) * t + _ERF_A1) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(z: float) -> float:
    """标准正态 CDF，基于内联 erf 近似。"""
    return 0.5 * (1.0 + _erf(z / math.sqrt(2.0)))


def two_sided_pvalue(z: float) -> float:
    """双侧标准正态 p 值。"""
    return clamp(2.0 * (1.0 - normal_cdf(abs(z))), 0.0, 1.0)


def chi2_sf_df1(x: float) -> float:
    """1 自由度卡方分布的上尾概率（= 标准正态平方的双侧 p 值）。"""
    if x < 0.0:
        raise SensitivityComputeError("卡方统计量不能为负")
    return two_sided_pvalue(math.sqrt(x))


def mcnemar(baseline_preds: Sequence[int], variant_preds: Sequence[int],
            labels: Sequence[int]) -> tuple[int, int, float, float]:
    """配对 McNemar 检验：返回 (b, c, z, p)，b/c 为不一致配对计数。"""
    if not (len(baseline_preds) == len(variant_preds) == len(labels)):
        raise SensitivityComputeError("McNemar 输入序列长度不一致")
    b = 0
    c = 0
    for bp, vp, lab in zip(baseline_preds, variant_preds, labels):
        if bp == lab and vp != lab:
            b += 1
        elif bp != lab and vp == lab:
            c += 1
    if b + c == 0:
        return b, c, 0.0, 1.0
    z = (b - c) / math.sqrt(b + c)
    return b, c, z, two_sided_pvalue(z)


def binomial_z_vs_reference(metric: float, n: int,
                            reference: float) -> tuple[float, float]:
    """单样本比例相对参照值的 z 检验（用于报告方法相对多数类参照的显著性）。"""
    if n <= 0:
        raise SensitivityComputeError("样本量必须为正")
    variance = max(reference * (1.0 - reference), 1e-12) / n
    se = math.sqrt(variance)
    z = (metric - reference) / se
    return z, two_sided_pvalue(z)


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """线性插值分位数（要求输入已升序），p ∈ [0,1]。"""
    if not sorted_values:
        raise SensitivityComputeError("分位数输入为空")
    q = clamp(float(p), 0.0, 1.0)
    n = len(sorted_values)
    if n == 1:
        return float(sorted_values[0])
    position = q * (n - 1)
    low = int(math.floor(position))
    high = min(low + 1, n - 1)
    fraction = position - low
    return float(sorted_values[low] * (1.0 - fraction)
                 + sorted_values[high] * fraction)


def arithmetic_mean(values: Sequence[float]) -> float:
    if not values:
        raise SensitivityComputeError("均值输入为空")
    return float(sum(values) / len(values))


def sample_stdev(values: Sequence[float]) -> float:
    """样本标准差（n-1 分母）；单个值返回 0。"""
    if len(values) < 2:
        return 0.0
    mean = arithmetic_mean(values)
    total = sum((v - mean) ** 2 for v in values)
    return math.sqrt(total / (len(values) - 1))


def coefficient_of_variation(mean: float, stdev: float) -> float:
    """变异系数；均值为 0 时按口径返回 0，避免除零产生非有限值。"""
    if abs(mean) <= _EPS:
        return 0.0
    return float(stdev / abs(mean))


def relative_change(delta: float, baseline_value: float) -> float:
    """相对变化；基线为 0 时按口径返回 0，避免产生 Inf/NaN。"""
    if abs(baseline_value) > _EPS:
        return float(delta / abs(baseline_value))
    return 0.0


def levenshtein(left: str, right: str) -> int:
    """标准编辑距离（本文件内联 DP 实现），用于维度 ID 相似性参考与自测。"""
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
            substitute = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def canonical_json(obj: Any) -> str:
    """确定性 JSON 序列化：排序键、紧凑分隔、不转义非 ASCII。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def dimension_freeze_core(dim: DimensionDecl) -> dict[str, Any]:
    """单条声明参与冻结指纹的规范化核心（grid 排序，消除录入顺序影响）。"""
    return {
        "dimension_id": dim.dimension_id,
        "param_path": dim.param_path,
        "kind": dim.kind,
        "grid": sorted(float(v) for v in dim.grid),
        "baseline": float(dim.baseline),
        "bounds": [float(dim.bounds[0]), float(dim.bounds[1])],
        "declared_at": dim.declared_at,
        "description": normalize_whitespace(dim.description),
    }


def freeze_fingerprint(dimensions: Sequence[DimensionDecl]) -> str:
    """对全部预声明维度做规范化序列化并取 SHA-256（冻结指纹）。"""
    cores = [dimension_freeze_core(d)
             for d in sorted(dimensions, key=lambda x: x.dimension_id)]
    return sha256_obj({"dimensions": cores})


def variant_fingerprint(assignments: Mapping[str, Any],
                        dimensions: Sequence[DimensionDecl]) -> str:
    """按声明的参数路径顺序，对一个参数组合取确定性指纹。"""
    core = {d.param_path: float(assignments.get(d.param_path, 0.0))
            for d in sorted(dimensions, key=lambda x: x.param_path)}
    return sha256_obj({"assignments": core})


def derive_seed(master_seed: int, index: int) -> int:
    """由主种子与变体序号派生固定运行种子（确定性）。"""
    return (int(master_seed) * 1000003 + int(index) * 9176 + STEP_NUM) \
        & 0x7FFFFFFF


def validate_grid_bounds(dim: DimensionDecl, index: int) -> bool:
    """校验单条声明的边界、网格取值、重复值、baseline 是否越界。"""
    where = f"dimensions[{index}]"
    if len(dim.bounds) != 2:
        raise GridValidationError(f"{where}.bounds 必须是 [low, high]")
    low = coerce_finite(dim.bounds[0], where + ".bounds[0]")
    high = coerce_finite(dim.bounds[1], where + ".bounds[1]")
    if low >= high:
        raise GridValidationError(f"{where}.bounds 下界必须小于上界")
    if not dim.grid:
        raise GridValidationError(f"{where}.grid 不能为空")
    values = [coerce_finite(v, f"{where}.grid[{i}]")
              for i, v in enumerate(dim.grid)]
    rounded = [round(v, 12) for v in values]
    if len(set(rounded)) != len(rounded):
        raise GridValidationError(f"{where}.grid 含重复取值")
    for i, value in enumerate(values):
        if not (low - _REL_TOL) <= value <= (high + _REL_TOL):
            raise GridValidationError(
                f"{where}.grid[{i}]={value} 越界 [{low}, {high}]")
    baseline = coerce_finite(dim.baseline, where + ".baseline")
    if not (low - _REL_TOL) <= baseline <= (high + _REL_TOL):
        raise GridValidationError(
            f"{where}.baseline={baseline} 越界 [{low}, {high}]")
    return True


def validate_dimension_decl(dim: DimensionDecl, index: int) -> bool:
    """校验一条变更维度声明的全部字段（ID / 路径 / 类型 / 时间戳 / 边界）。"""
    where = f"dimensions[{index}]"
    if not _DIMENSION_ID_RE.match(dim.dimension_id):
        raise GridValidationError(f"{where}.dimension_id 非法：{dim.dimension_id!r}")
    if not _PARAM_PATH_RE.match(dim.param_path):
        raise GridValidationError(f"{where}.param_path 非法：{dim.param_path!r}")
    if dim.kind not in DIMENSION_KINDS:
        raise GridValidationError(
            f"{where}.kind 不在允许集合 {sorted(DIMENSION_KINDS)}：{dim.kind!r}")
    parse_iso_timestamp(dim.declared_at)
    validate_grid_bounds(dim, index)
    return True


def assert_predeclared(dimensions: Sequence[DimensionDecl],
                       run_timestamp: str) -> dict[str, Any]:
    """校验"声明时间早于运行时间戳"，返回时间差等可量化信息。"""
    if not dimensions:
        raise PredeclarationError("变更维度预声明集合为空")
    run_dt = parse_iso_timestamp(run_timestamp)
    parsed = [(d, parse_iso_timestamp(d.declared_at)) for d in dimensions]
    latest_dim, latest_dt = max(parsed, key=lambda pair: pair[1])
    gap = (run_dt - latest_dt).total_seconds()
    if gap <= 0.0:
        raise PredeclarationError(
            f"维度 {latest_dim.dimension_id} 的声明时间 "
            f"{latest_dim.declared_at} 未早于运行时间戳 {run_timestamp}")
    return {
        "valid": True,
        "declared_at_max": latest_dim.declared_at,
        "run_timestamp": str(run_timestamp),
        "predeclaration_gap_seconds": float(gap),
        "n_dimensions": len(dimensions),
    }


def guard_runtime_dimensions(declared_ids: Sequence[str],
                             observed_ids: Sequence[str]) -> list[str]:
    """运行期维度守卫：出现未声明的维度 ID 立即拦截。"""
    declared = set(str(x) for x in declared_ids)
    observed = [str(x) for x in observed_ids]
    undeclared = [x for x in observed if x not in declared]
    if undeclared:
        raise UndeclaredDimensionError(
            f"运行期出现未声明维度 {sorted(set(undeclared))}；"
            f"预声明集合为 {sorted(declared)}")
    return sorted(set(observed))


def cartesian_product(dimensions: Sequence[DimensionDecl]) -> list[dict[str, float]]:
    """对各维度取值网格做笛卡尔积，生成全部参数组合。"""
    if not dimensions:
        return []
    paths = [d.param_path for d in dimensions]
    grids = [[float(v) for v in d.grid] for d in dimensions]
    combos: list[dict[str, float]] = []
    for values in itertools.product(*grids):
        combos.append(dict(zip(paths, values)))
    return combos


def dedupe_variants(specs: Sequence[VariantSpec]) -> list[VariantSpec]:
    """按变体指纹去重，保持首次出现顺序。"""
    seen: set[str] = set()
    out: list[VariantSpec] = []
    for spec in specs:
        if spec.fingerprint not in seen:
            seen.add(spec.fingerprint)
            out.append(spec)
    return out


def compute_null_reference(evaluation_set: Sequence[Mapping[str, Any]],
                           spec: Any) -> float:
    """多数类比例参照；若 spec 为数值则直接钳制到 [0,1]。"""
    if isinstance(spec, (int, float)) and not isinstance(spec, bool):
        return clamp(float(spec), 0.0, 1.0)
    labels = [int(r["label"]) for r in evaluation_set]
    if not labels:
        raise EvaluationSetError("评估集为空，无法计算多数类参照")
    positives = sum(labels)
    n = len(labels)
    return max(positives, n - positives) / n


def noised_scores(evaluation_set: Sequence[Mapping[str, Any]],
                  master_seed: int, sigma: float) -> list[float]:
    """固定主种子生成一份共享的确定性扰动分数（所有变体共用，保证配对可比）。"""
    rng = random.Random(int(master_seed))
    out: list[float] = []
    for row in evaluation_set:
        base = float(row["score"])
        perturbation = rng.gauss(0.0, float(sigma)) if sigma > 0.0 else 0.0
        out.append(clamp(base + perturbation, 0.0, 1.0))
    return out


def decision_probability(score: float, feature: float,
                         cfg: VariantConfig) -> float:
    """由分数、特征与变体配置算出预测为正类的概率。"""
    logit = ((score - 0.5) * _LOGIT_SCALE
             + cfg.feature_weight * feature + cfg.bias)
    scaled = logit / max(cfg.temperature, _EPS)
    return _sigmoid(scaled)


def predict_labels(scores: Sequence[float],
                   evaluation_set: Sequence[Mapping[str, Any]],
                   cfg: VariantConfig) -> list[int]:
    """逐样本判定预测标签。"""
    if len(scores) != len(evaluation_set):
        raise SensitivityComputeError("扰动分数数量与评估集不一致")
    features = [float(row["feature"]) for row in evaluation_set]
    return [1 if decision_probability(scores[i], features[i], cfg)
            >= cfg.threshold else 0 for i in range(len(scores))]


def confusion_counts(preds: Sequence[int],
                     labels: Sequence[int]) -> tuple[int, int, int, int]:
    tp = fp = tn = fn = 0
    for p, lab in zip(preds, labels):
        if p == 1 and lab == 1:
            tp += 1
        elif p == 1 and lab == 0:
            fp += 1
        elif p == 0 and lab == 0:
            tn += 1
        else:
            fn += 1
    return tp, fp, tn, fn


def primary_metric_from_confusion(tp: int, fp: int, tn: int, fn: int,
                                  metric_name: str) -> float:
    """由混淆矩阵真实计算主指标（绝不硬编码）。"""
    n = tp + fp + tn + fn
    if n <= 0:
        raise SensitivityComputeError("混淆矩阵样本量为 0")
    if metric_name == "accuracy":
        return (tp + tn) / n
    if metric_name == "precision":
        return tp / (tp + fp) if (tp + fp) > 0 else 0.0
    if metric_name == "recall":
        return tp / (tp + fn) if (tp + fn) > 0 else 0.0
    if metric_name == "f1":
        denominator = 2 * tp + fp + fn
        return (2 * tp) / denominator if denominator > 0 else 0.0
    if metric_name == "balanced_accuracy":
        tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        tnr = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        return 0.5 * (tpr + tnr)
    raise SensitivityComputeError(
        f"未知主指标 {metric_name!r}，支持 {sorted(SUPPORTED_METRICS)}")


def auxiliary_precision_recall_f1(tp: int, fp: int,
                                  fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)
          if (precision + recall) > 0 else 0.0)
    return precision, recall, f1


def evaluate_config(evaluation_set: Sequence[Mapping[str, Any]],
                    scores: Sequence[float], cfg: VariantConfig,
                    metric_name: str) -> EvalCore:
    """在评估集上确定性评估一个配置，返回完整 EvalCore。"""
    labels = [int(row["label"]) for row in evaluation_set]
    preds = predict_labels(scores, evaluation_set, cfg)
    tp, fp, tn, fn = confusion_counts(preds, labels)
    value = primary_metric_from_confusion(tp, fp, tn, fn, metric_name)
    precision, recall, f1 = auxiliary_precision_recall_f1(tp, fp, fn)
    return EvalCore(preds=preds, metric=value, precision=precision,
                    recall=recall, f1=f1, tp=tp, fp=fp, tn=tn, fn=fn,
                    sample_size=len(labels))


def bootstrap_ci(evaluation_set: Sequence[Mapping[str, Any]],
                 scores: Sequence[float], cfg: VariantConfig,
                 metric_name: str, *, seed: int, replications: int,
                 ci_level: float) -> tuple[float, float]:
    """按变体固定种子做 bootstrap 重采样，返回主指标的置信区间。"""
    core = evaluate_config(evaluation_set, scores, cfg, metric_name)
    labels = [int(row["label"]) for row in evaluation_set]
    pairs = list(zip(core.preds, labels))
    n = len(pairs)
    if n == 0:
        raise SensitivityComputeError("bootstrap 输入为空")
    rng = random.Random(int(seed))
    reps = max(_MIN_BOOTSTRAP, int(replications))
    values: list[float] = []
    for _ in range(reps):
        tp = fp = tn = fn = 0
        for _ in range(n):
            p, lab = pairs[rng.randrange(n)]
            if p == 1 and lab == 1:
                tp += 1
            elif p == 1 and lab == 0:
                fp += 1
            elif p == 0 and lab == 0:
                tn += 1
            else:
                fn += 1
        values.append(primary_metric_from_confusion(
            tp, fp, tn, fn, metric_name))
    values.sort()
    tail = (1.0 - clamp(float(ci_level), 0.0, 1.0)) / 2.0
    return percentile(values, tail), percentile(values, 1.0 - tail)


def classify_variant_status(delta: float, is_baseline: bool,
                            min_effect: float) -> str:
    """由与基线的差值真实判定变体状态（不写死结论）。"""
    if is_baseline:
        return "baseline"
    if delta > min_effect:
        return "improved"
    if delta < -min_effect:
        return "degraded"
    return "stable"


def classify_direction(delta: float, min_effect: float) -> str:
    if delta > min_effect:
        return "increase"
    if delta < -min_effect:
        return "decrease"
    return "flat"


def make_chain_core(variant_id: str, fingerprint: str, run_seed: int,
                    metric_value: float, sample_size: int,
                    status: str) -> dict[str, Any]:
    return {
        "variant_id": variant_id,
        "fingerprint": fingerprint,
        "run_seed": int(run_seed),
        "metric_value": float(metric_value),
        "sample_size": int(sample_size),
        "status": status,
    }


def compute_record_hash(prev_hash: str, core: Mapping[str, Any]) -> str:
    return sha256_obj({"prev": prev_hash, "core": dict(core)})


def build_run_chain(cores: Sequence[Mapping[str, Any]],
                    *, genesis: str) -> list[RunRecord]:
    """把逐变体运行核心串成哈希链。"""
    prev = genesis
    records: list[RunRecord] = []
    for seq, core in enumerate(cores):
        record_hash = compute_record_hash(prev, core)
        records.append(RunRecord(
            seq=seq, variant_id=str(core["variant_id"]),
            fingerprint=str(core["fingerprint"]),
            run_seed=int(core["run_seed"]),
            metric_value=float(core["metric_value"]),
            sample_size=int(core["sample_size"]),
            status=str(core["status"]),
            prev_hash=prev, record_hash=record_hash,
        ))
        prev = record_hash
    return records


def verify_run_chain(records: Sequence[RunRecord], *, genesis: str) -> bool:
    """逐条复核前驱哈希与记录哈希；任一不一致即返回 False。"""
    prev = genesis
    for record in records:
        if record.prev_hash != prev:
            return False
        if compute_record_hash(prev, record.core()) != record.record_hash:
            return False
        prev = record.record_hash
    return True


def chain_head(records: Sequence[RunRecord]) -> str:
    return records[-1].record_hash if records else ""


def compute_robustness(reports: Sequence[MetricReport],
                       flips: Sequence[ConclusionFlip],
                       metric_name: str, baseline_metric: float,
                       thresholds: Mapping[str, Any]) -> RobustnessSummary:
    """由逐变体主指标与翻转记录真实计算稳健性量化量。"""
    values = [float(r.value) for r in reports]
    if not values:
        raise SensitivityComputeError("无变体指标，无法计算稳健性")
    minimum = min(values)
    maximum = max(values)
    mean = arithmetic_mean(values)
    stdev = sample_stdev(values)
    cv = coefficient_of_variation(mean, stdev)
    best = max(reports, key=lambda r: r.value).variant_id
    worst = min(reports, key=lambda r: r.value).variant_id
    flip_ids = [f.variant_id for f in flips if f.flipped]
    return RobustnessSummary(
        metric_name=metric_name,
        n_variants=len(values),
        values=values,
        minimum=minimum,
        maximum=maximum,
        metric_range=maximum - minimum,
        mean=mean,
        stdev=stdev,
        cv=cv,
        best_variant_id=best,
        worst_variant_id=worst,
        baseline_metric=float(baseline_metric),
        flip_count=len(flip_ids),
        flip_rate=(len(flip_ids) / len(values)) if values else 0.0,
        flip_variant_ids=flip_ids,
        thresholds=dict(thresholds),
    )


def detect_flips(reports: Sequence[MetricReport],
                 baseline_metric: float,
                 thresholds: Mapping[str, Any]) -> list[ConclusionFlip]:
    """逐变体做结论翻转检测：达标性 / 方向 / 显著性，任一改变即显式记录。"""
    pass_threshold = float(thresholds["pass_threshold"])
    alpha = float(thresholds["alpha"])
    min_effect = float(thresholds["min_effect"])
    baseline_qualifies = baseline_metric >= pass_threshold
    out: list[ConclusionFlip] = []
    for report in reports:
        variant_qualifies = report.value >= pass_threshold
        direction = classify_direction(report.delta, min_effect)
        significant = report.mcnemar_p < alpha
        qualification_flip = bool(variant_qualifies != baseline_qualifies)
        direction_flip = bool(direction != "flat" and report.status != "baseline")
        significance_flip = bool(significant and report.status != "baseline")
        flipped = bool(qualification_flip or direction_flip or significance_flip)
        out.append(ConclusionFlip(
            variant_id=report.variant_id,
            baseline_qualifies=bool(baseline_qualifies),
            variant_qualifies=bool(variant_qualifies),
            delta=float(report.delta),
            direction=direction,
            mcnemar_p=float(report.mcnemar_p),
            significant=bool(significant),
            qualification_flip=qualification_flip,
            direction_flip=direction_flip,
            significance_flip=significance_flip,
            flipped=flipped,
            thresholds=dict(thresholds),
        ))
    return out


# ---------------------------------------------------------------------------
# 4. 核心分析管线：把科研职责变成可复算的计算
# ---------------------------------------------------------------------------


def evaluate_all_variants(dataset: SensitivityDataset, config: Mapping[str, Any],
                          specs: Sequence[VariantSpec],
                          scores: Sequence[float],
                          metric_name: str,
                          baseline_metric: float,
                          baseline_preds: Sequence[int],
                          thresholds: Mapping[str, Any]) -> tuple[
                              list[MetricReport], dict[str, EvalCore]]:
    """在共享扰动分数上评估全部变体，真实计算主指标与配对检验。"""
    labels = [int(row["label"]) for row in dataset.evaluation_set]
    min_effect = float(thresholds["min_effect"])
    pass_threshold = float(thresholds["pass_threshold"])
    reports: list[MetricReport] = []
    cores: dict[str, EvalCore] = {}
    for spec in specs:
        cfg = VariantConfig.from_assignments(spec.assignments,
                                             dataset.baseline_config)
        core = evaluate_config(dataset.evaluation_set, scores, cfg, metric_name)
        cores[spec.variant_id] = core
        delta = core.metric - baseline_metric
        rel = relative_change(delta, baseline_metric)
        ci_low, ci_high = bootstrap_ci(
            dataset.evaluation_set, scores, cfg, metric_name,
            seed=spec.run_seed,
            replications=int(config["bootstrap_replications"]),
            ci_level=float(config["bootstrap_ci_level"]))
        b, c, z, p = mcnemar(baseline_preds, core.preds, labels)
        status = classify_variant_status(delta, spec.is_baseline, min_effect)
        reports.append(MetricReport(
            variant_id=spec.variant_id,
            metric_name=metric_name,
            value=core.metric,
            baseline_value=baseline_metric,
            delta=delta,
            rel_change=rel,
            sample_size=core.sample_size,
            precision=core.precision,
            recall=core.recall,
            f1=core.f1,
            ci_low=ci_low,
            ci_high=ci_high,
            mcnemar_b=b,
            mcnemar_c=c,
            mcnemar_z=z,
            mcnemar_p=p,
            status=status,
            qualifies=bool(core.metric >= pass_threshold),
        ))
    return reports, cores


def build_chain_cores(specs: Sequence[VariantSpec],
                      reports: Sequence[MetricReport],
                      thresholds: Mapping[str, Any]) -> list[dict[str, Any]]:
    """由变体指纹/种子/指标/状态构造哈希链的运行核心列表。"""
    spec_map = {s.variant_id: s for s in specs}
    min_effect = float(thresholds["min_effect"])
    out: list[dict[str, Any]] = []
    for report in reports:
        spec = spec_map[report.variant_id]
        status = classify_variant_status(report.delta, spec.is_baseline,
                                         min_effect)
        out.append(make_chain_core(
            variant_id=report.variant_id,
            fingerprint=spec.fingerprint,
            run_seed=spec.run_seed,
            metric_value=report.value,
            sample_size=report.sample_size,
            status=status,
        ))
    return out


def recompute_verification(dataset: SensitivityDataset,
                           config: Mapping[str, Any],
                           specs: Sequence[VariantSpec],
                           recorded_values: Sequence[float],
                           recorded_head: str,
                           genesis: str,
                           thresholds: Mapping[str, Any]) -> bool:
    """独立第二遍重算：重新扰动、重新评估、重建哈希链并比对。"""
    scores2 = noised_scores(dataset.evaluation_set,
                            int(config["master_seed"]),
                            float(config["noise_sigma"]))
    metric_name = str(config["eval_metric"])
    baseline_spec = next((s for s in specs if s.is_baseline), None)
    if baseline_spec is None:
        return False
    base_cfg = VariantConfig.from_assignments(baseline_spec.assignments,
                                              dataset.baseline_config)
    base_core = evaluate_config(dataset.evaluation_set, scores2, base_cfg,
                                metric_name)
    values2: list[float] = []
    for spec in specs:
        cfg = VariantConfig.from_assignments(spec.assignments,
                                             dataset.baseline_config)
        core = evaluate_config(dataset.evaluation_set, scores2, cfg, metric_name)
        values2.append(core.metric)
    if len(values2) != len(recorded_values):
        return False
    for a, b in zip(values2, recorded_values):
        if not math.isclose(a, b, rel_tol=_REL_TOL, abs_tol=_REL_TOL):
            return False
    statuses = [
        classify_variant_status(
            values2[i] - base_core.metric, spec.is_baseline,
            float(thresholds["min_effect"]))
        for i, spec in enumerate(specs)
    ]
    cores2 = [
        make_chain_core(spec.variant_id, spec.fingerprint, spec.run_seed,
                        values2[i], base_core.sample_size, statuses[i])
        for i, spec in enumerate(specs)
    ]
    rebuilt = build_run_chain(cores2, genesis=genesis)
    return (chain_head(rebuilt) == recorded_head
            and verify_run_chain(rebuilt, genesis=genesis))


def analyze_sensitivity(dataset: SensitivityDataset,
                        config: Mapping[str, Any],
                        provenance: Mapping[str, Any]) -> SensitivityOutcome:
    """完整敏感性分析：声明校验 → 枚举 → 真实评估 → 稳健性 → 翻转 → 哈希链。"""
    # 1) 逐条校验预声明与网格边界
    for index, dim in enumerate(dataset.dimensions):
        validate_dimension_decl(dim, index)
    declared_ids = [d.dimension_id for d in dataset.dimensions]
    if len(set(declared_ids)) != len(declared_ids):
        raise GridValidationError("维度 ID 存在重复")
    declared_paths = set(d.param_path for d in dataset.dimensions)
    if len(declared_paths) != len(dataset.dimensions):
        raise GridValidationError("参数路径 param_path 存在重复")

    # 2) 声明时间必须早于运行时间戳；冻结指纹
    run_timestamp = str(dataset.run["run_timestamp"])
    predecl = assert_predeclared(dataset.dimensions, run_timestamp)
    freeze_fp = freeze_fingerprint(dataset.dimensions)

    # 3) 运行期未声明维度守卫（含变体引用了未声明路径的情况）
    observed_ids = [str(o.get("dimension_id", ""))
                    for o in dataset.runtime_observations]
    guarded = guard_runtime_dimensions(declared_ids, observed_ids)
    for observation in dataset.runtime_observations:
        path = str(observation.get("param_path", ""))
        if path and path not in declared_paths:
            raise UndeclaredDimensionError(
                f"运行期观察引用未声明参数路径 {path!r}")
    runtime_guard = {
        "declared_ids": sorted(declared_ids),
        "observed_ids": guarded,
        "undeclared_blocked": [],
        "guard_passed": True,
        "n_observations": len(dataset.runtime_observations),
    }

    # 4) 笛卡尔积枚举 + 去重 + 变体数守恒
    combos = cartesian_product(dataset.dimensions)
    expected_count = 1
    grid_sizes: dict[str, int] = {}
    for dim in dataset.dimensions:
        expected_count *= len(dim.grid)
        grid_sizes[dim.dimension_id] = len(dim.grid)
    generated_count = len(combos)
    specs: list[VariantSpec] = []
    for index, combo in enumerate(combos):
        fingerprint = variant_fingerprint(combo, dataset.dimensions)
        is_baseline = all(
            abs(float(combo[d.param_path]) - float(d.baseline)) <= _EPS
            for d in dataset.dimensions)
        specs.append(VariantSpec(
            variant_id=f"V{index + 1:03d}",
            assignments={str(k): float(v) for k, v in combo.items()},
            fingerprint=fingerprint,
            is_baseline=is_baseline,
            run_seed=derive_seed(int(config["master_seed"]), index),
        ))
    unique_specs = dedupe_variants(specs)
    unique_count = len(unique_specs)
    conserved = bool(expected_count == generated_count == unique_count)
    baseline_spec = next((s for s in unique_specs if s.is_baseline), None)
    if baseline_spec is None:
        raise SensitivityComputeError("枚举结果中未找到基线参数组合")
    baseline_variant_id = baseline_spec.variant_id

    enumeration = {
        "expected_count": int(expected_count),
        "generated_count": int(generated_count),
        "unique_count": int(unique_count),
        "conserved": conserved,
        "dimension_grid_sizes": grid_sizes,
        "baseline_variant_id": baseline_variant_id,
        "variants": [s.to_dict() for s in unique_specs],
    }
    declaration = {
        "dimensions": [d.to_dict() for d in dataset.dimensions],
        "freeze_fingerprint": freeze_fp,
        "predeclaration_valid": bool(predecl["valid"]),
        "predeclaration_gap_seconds": float(predecl["predeclaration_gap_seconds"]),
        "declared_at_max": predecl["declared_at_max"],
        "run_timestamp": run_timestamp,
    }

    # 5) 固定主种子生成共享扰动分数，并解析阈值口径
    sigma = float(config["noise_sigma"])
    scores = noised_scores(dataset.evaluation_set,
                           int(config["master_seed"]), sigma)
    metric_name = str(config["eval_metric"])
    if metric_name not in SUPPORTED_METRICS:
        raise SensitivityComputeError(
            f"主指标 {metric_name!r} 不在支持集合 {sorted(SUPPORTED_METRICS)}")
    null_reference = compute_null_reference(
        dataset.evaluation_set, config["null_reference"])
    thresholds = {
        "pass_threshold": float(config["pass_threshold"]),
        "alpha": float(config["alpha"]),
        "min_effect": float(config["min_effect"]),
        "metric": metric_name,
        "null_reference": float(null_reference),
        "bootstrap_ci_level": float(config["bootstrap_ci_level"]),
    }

    # 6) 基线评估（真实计算，作为所有比较的参照）
    base_cfg = VariantConfig.from_assignments(baseline_spec.assignments,
                                              dataset.baseline_config)
    base_core = evaluate_config(dataset.evaluation_set, scores, base_cfg,
                                metric_name)
    baseline_metric = base_core.metric
    base_z, base_p = binomial_z_vs_reference(
        baseline_metric, base_core.sample_size, null_reference)

    # 7) 逐变体真实评估主指标
    reports, eval_cores = evaluate_all_variants(
        dataset, config, unique_specs, scores, metric_name,
        baseline_metric, base_core.preds, thresholds)
    baseline_report = next(r for r in reports
                           if r.variant_id == baseline_variant_id)

    # 8) 结论翻转检测 + 稳健性量化
    flips = detect_flips(reports, baseline_metric, thresholds)
    robustness = compute_robustness(reports, flips, metric_name,
                                    baseline_metric, thresholds)

    # 9) 结果哈希链 + 独立重算复核
    genesis = sha256_obj({
        "freeze": freeze_fp,
        "run_timestamp": run_timestamp,
        "master_seed": int(config["master_seed"]),
        "step": STEP_NUM,
    })
    chain_cores = build_chain_cores(unique_specs, reports, thresholds)
    records = build_run_chain(chain_cores, genesis=genesis)
    chain_ok = verify_run_chain(records, genesis=genesis)
    head = chain_head(records)
    if not chain_ok:
        raise FingerprintMismatchError("运行记录哈希链自校验失败")
    recomputation_ok = recompute_verification(
        dataset, config, unique_specs, robustness.values, head, genesis,
        thresholds)

    # 10) 评估集摘要（自包含，供只依赖产物的复核重算使用）
    labels = [int(r["label"]) for r in dataset.evaluation_set]
    positives = sum(labels)
    negatives = len(labels) - positives
    evaluation_summary = {
        "n_samples": len(labels),
        "positives": int(positives),
        "negatives": int(negatives),
        "null_reference": float(null_reference),
        "baseline_binomial_z": float(base_z),
        "baseline_binomial_p": float(base_p),
        "master_seed": int(config["master_seed"]),
        "noise_sigma": float(sigma),
        "scores_sha256": sha256_obj({"scores": [round(s, 12) for s in scores]}),
        "sample_ids_sha256": sha256_obj(
            {"ids": [str(r["sample_id"]) for r in dataset.evaluation_set]}),
        "evaluation_set_sha256": sha256_obj(
            {"rows": [dict(r) for r in dataset.evaluation_set]}),
    }

    spec = spec_of(STEP_NUM)
    return SensitivityOutcome(
        step=STEP_NUM,
        slug=SLUG,
        artifact_name=ARTIFACT_JSON,
        spec_duty=spec.duty,
        spec_acceptance=spec.acceptance,
        run_timestamp=run_timestamp,
        executed_at=io.utc_now_iso(),
        declared_at_max=predecl["declared_at_max"],
        declaration=declaration,
        enumeration=enumeration,
        baseline_config=dict(dataset.baseline_config),
        baseline=baseline_report.to_dict(),
        variant_reports=[r.to_dict() for r in reports],
        flips=[f.to_dict() for f in flips],
        robustness=robustness.to_dict(),
        run_records=[rec.to_dict() for rec in records],
        genesis=genesis,
        chain_head=head,
        chain_verified=bool(chain_ok),
        recomputation_verified=bool(recomputation_ok),
        evaluation_set=[dict(r) for r in dataset.evaluation_set],
        evaluation_set_summary=evaluation_summary,
        thresholds=dict(thresholds),
        config=dict(config),
        provenance=dict(provenance),
        runtime_guard=runtime_guard,
    )


# ---------------------------------------------------------------------------
# 5. 输入装载：数据血缘来自 require_input 与 optional upstream(058)
# ---------------------------------------------------------------------------


def effective_config(ctx: Any, run: Mapping[str, Any]) -> dict[str, Any]:
    """汇总方法学参数：config_value 覆盖 > 输入 run 段 > 默认值。"""
    return {
        "eval_metric": str(ctx.config_value(
            "sensitivity_eval_metric",
            run.get("eval_metric", DEFAULT_EVAL_METRIC))),
        "pass_threshold": float(ctx.config_value(
            "sensitivity_pass_threshold",
            run.get("pass_threshold", DEFAULT_PASS_THRESHOLD))),
        "alpha": float(ctx.config_value(
            "sensitivity_alpha", run.get("alpha", DEFAULT_ALPHA))),
        "min_effect": float(ctx.config_value(
            "sensitivity_min_effect",
            run.get("min_effect", DEFAULT_MIN_EFFECT))),
        "noise_sigma": float(ctx.config_value(
            "sensitivity_noise_sigma",
            run.get("noise_sigma", DEFAULT_NOISE_SIGMA))),
        "bootstrap_replications": int(ctx.config_value(
            "sensitivity_bootstrap_replications",
            run.get("bootstrap_replications", DEFAULT_BOOTSTRAP_REPLICATIONS))),
        "bootstrap_ci_level": float(ctx.config_value(
            "sensitivity_bootstrap_ci_level",
            run.get("bootstrap_ci_level", DEFAULT_BOOTSTRAP_CI_LEVEL))),
        "master_seed": int(ctx.config_value(
            "sensitivity_master_seed",
            run.get("master_seed", ctx.seed))),
        "null_reference": ctx.config_value(
            "sensitivity_null_reference",
            run.get("null_reference", DEFAULT_NULL_REFERENCE)),
        "allowed_kinds": sorted(DIMENSION_KINDS),
        "supported_metrics": sorted(SUPPORTED_METRICS),
    }


def _coerce_dimensions(raw: Any) -> list[DimensionDecl]:
    if not isinstance(raw, list) or not raw:
        raise MissingInputError("061_input.json 必须含非空 dimensions 数组")
    dims: list[DimensionDecl] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise MissingInputError(f"dimensions[{index}] 不是对象")
        try:
            bounds = item["bounds"]
            dims.append(DimensionDecl(
                dimension_id=str(item["dimension_id"]),
                param_path=str(item["param_path"]),
                kind=str(item.get("kind", "parameter")),
                grid=[float(v) for v in item["grid"]],
                baseline=float(item["baseline"]),
                bounds=(float(bounds[0]), float(bounds[1])),
                declared_at=str(item["declared_at"]),
                description=str(item.get("description", "")),
            ))
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise MissingInputError(
                f"dimensions[{index}] 字段缺失或类型错误：{exc!r}") from exc
    return dims


def _validate_evaluation_set(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise MissingInputError("061_input.json 必须含非空 evaluation_set 数组")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        where = f"evaluation_set[{index}]"
        if not isinstance(item, Mapping):
            raise EvaluationSetError(f"{where} 不是对象")
        if not all(k in item for k in ("sample_id", "feature", "score", "label")):
            raise EvaluationSetError(
                f"{where} 缺 sample_id/feature/score/label 字段")
        sample_id = str(item["sample_id"])
        if sample_id in seen:
            raise EvaluationSetError(f"{where} sample_id 重复：{sample_id!r}")
        seen.add(sample_id)
        feature = coerce_finite(item["feature"], where + ".feature")
        score = coerce_finite(item["score"], where + ".score")
        if not (0.0 - _EPS) <= score <= (1.0 + _EPS):
            raise EvaluationSetError(f"{where}.score 越界 [0,1]：{score}")
        label = int(item["label"])
        if label not in (0, 1):
            raise EvaluationSetError(f"{where}.label 必须是 0 或 1：{label}")
        rows.append({"sample_id": sample_id, "feature": feature,
                     "score": score, "label": label})
    return rows


def load_sensitivity_dataset(ctx: Any,
                             config: Mapping[str, Any]) -> SensitivityDataset:
    """装载并结构化输入材料；缺输入由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, Mapping):
        raise MissingInputError("061_input.json 顶层必须是对象")
    if not bool(payload.get("synthetic", False)):
        raise MissingInputError(
            "自检材料必须显式标注 synthetic=true（真实模式由研究者录入）")
    notice = normalize_whitespace(str(payload.get("notice", "")))
    if "SYNTHETIC" not in notice and not ctx.is_selftest:
        raise MissingInputError("输入材料缺少 SYNTHETIC 标注")
    run = payload.get("run")
    if not isinstance(run, Mapping) or not str(run.get("run_timestamp", "")).strip():
        raise MissingInputError("061_input.json 缺 run.run_timestamp")
    dimensions = _coerce_dimensions(payload.get("dimensions"))
    baseline_config = payload.get("baseline_config", {})
    if not isinstance(baseline_config, Mapping):
        raise MissingInputError("baseline_config 必须是对象")
    observations = payload.get("runtime_observations", [])
    if not isinstance(observations, list):
        raise MissingInputError("runtime_observations 必须是数组")
    evaluation_set = _validate_evaluation_set(payload.get("evaluation_set"))
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return SensitivityDataset(
        synthetic=bool(payload.get("synthetic", False)),
        notice=notice,
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        run=dict(run),
        dimensions=dimensions,
        baseline_config={str(k): float(v)
                         for k, v in dict(baseline_config).items()},
        runtime_observations=[dict(o) for o in observations],
        evaluation_set=evaluation_set,
        data_origin=origin,
    )


def collect_upstream_provenance(ctx: Any) -> dict[str, Any]:
    """可选读取 058 上游产物；缺失不作失败，如实记录可用/不可用。"""
    info = {
        "upstream_058_available": False,
        "upstream_058_sha256": "",
        "upstream_058_note": "未纳入上游 058 产物",
    }
    view = ctx.upstream(58, optional=True)
    if view is None or not view.exists:
        return info
    try:
        files = view.files()
        digest = io.sha256_bytes(
            "".join(io.sha256_file(p) for p in files).encode("ascii"))
        info = {
            "upstream_058_available": True,
            "upstream_058_sha256": digest,
            "upstream_058_note": f"已纳入上游 058 产物 {len(files)} 个文件",
        }
    except (OSError, ValueError, RuntimeError) as exc:
        info = {
            "upstream_058_available": True,
            "upstream_058_sha256": "",
            "upstream_058_note": f"上游 058 存在但摘要计算失败：{exc!r}",
        }
    return info


# ---------------------------------------------------------------------------
# 6. 产物渲染：JSON 主产物 + CSV/JSONL + Markdown + 稳健性报告 + 核验/自测
# ---------------------------------------------------------------------------


CSV_FIELDS = [
    "variant_id", "is_baseline", "assignments", "threshold",
    "feature_weight", "temperature", "bias", "metric_name", "value",
    "baseline_value", "delta", "rel_change", "sample_size", "precision",
    "recall", "f1", "ci_low", "ci_high", "mcnemar_b", "mcnemar_c",
    "mcnemar_z", "mcnemar_p", "status", "qualifies", "direction",
    "flipped", "fingerprint",
]


def render_variant_rows(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把逐变体报告渲染成 CSV 明细行。"""
    variants = {v["variant_id"]: v
                for v in payload["enumeration"]["variants"]}
    flip_map = {f["variant_id"]: f for f in payload["flips"]}
    base_config = payload["baseline_config"]
    rows: list[dict[str, Any]] = []
    for report in payload["variant_reports"]:
        vid = report["variant_id"]
        spec = variants[vid]
        cfg = VariantConfig.from_assignments(spec["assignments"], base_config)
        flip = flip_map.get(vid, {})
        rows.append({
            "variant_id": vid,
            "is_baseline": bool(spec["is_baseline"]),
            "assignments": canonical_json(spec["assignments"]),
            "threshold": round(cfg.threshold, 8),
            "feature_weight": round(cfg.feature_weight, 8),
            "temperature": round(cfg.temperature, 8),
            "bias": round(cfg.bias, 8),
            "metric_name": report["metric_name"],
            "value": round(report["value"], 8),
            "baseline_value": round(report["baseline_value"], 8),
            "delta": round(report["delta"], 8),
            "rel_change": round(report["rel_change"], 8),
            "sample_size": report["sample_size"],
            "precision": round(report["precision"], 8),
            "recall": round(report["recall"], 8),
            "f1": round(report["f1"], 8),
            "ci_low": round(report["ci_low"], 8),
            "ci_high": round(report["ci_high"], 8),
            "mcnemar_b": report["mcnemar_b"],
            "mcnemar_c": report["mcnemar_c"],
            "mcnemar_z": round(report["mcnemar_z"], 8),
            "mcnemar_p": round(report["mcnemar_p"], 8),
            "status": report["status"],
            "qualifies": bool(report["qualifies"]),
            "direction": flip.get("direction", "flat"),
            "flipped": bool(flip.get("flipped", False)),
            "fingerprint": spec["fingerprint"],
        })
    return rows


def render_run_records(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把哈希链运行记录渲染成 JSONL 记录（逐条可解析）。"""
    return [dict(rec) for rec in payload["run_records"]]


def render_robustness_summary_rows(
        payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把稳健性量化量渲染成 (metric, value) 汇总 CSV。"""
    rob = payload["robustness"]
    thresholds = payload["thresholds"]
    rows = [
        {"metric": "metric_name", "value": rob["metric_name"]},
        {"metric": "n_variants", "value": rob["n_variants"]},
        {"metric": "minimum", "value": round(rob["minimum"], 8)},
        {"metric": "maximum", "value": round(rob["maximum"], 8)},
        {"metric": "metric_range", "value": round(rob["metric_range"], 8)},
        {"metric": "mean", "value": round(rob["mean"], 8)},
        {"metric": "stdev", "value": round(rob["stdev"], 8)},
        {"metric": "cv", "value": round(rob["cv"], 8)},
        {"metric": "best_variant_id", "value": rob["best_variant_id"]},
        {"metric": "worst_variant_id", "value": rob["worst_variant_id"]},
        {"metric": "baseline_metric", "value": round(rob["baseline_metric"], 8)},
        {"metric": "flip_count", "value": rob["flip_count"]},
        {"metric": "flip_rate", "value": round(rob["flip_rate"], 8)},
        {"metric": "pass_threshold", "value": thresholds["pass_threshold"]},
        {"metric": "alpha", "value": thresholds["alpha"]},
        {"metric": "min_effect", "value": thresholds["min_effect"]},
        {"metric": "null_reference", "value": thresholds["null_reference"]},
    ]
    return rows


def render_robustness_report(payload: Mapping[str, Any]) -> str:
    """稳健性报告：口径、阈值、逐变体指标、稳健性量化、翻转清单、复算结论。"""
    spec = spec_of(STEP_NUM)
    decl = payload["declaration"]
    enum = payload["enumeration"]
    rob = payload["robustness"]
    thr = payload["thresholds"]
    summary = payload["evaluation_set_summary"]
    prov = payload["provenance"]
    lines: list[str] = []
    lines.append(f"# {spec.number} {spec.slug} · 敏感性研究稳健性报告")
    lines.append("")
    lines.append("> 本文件由程序依据本次真实运行结果生成；所有主指标、稳健性度量、")
    lines.append("> 翻转记录均由评估集与参数组合运行时计算，不含写死的结论。")
    lines.append("> 程序只报告可量化度量与阈值比较，不替研究者撰写稳健性结论。")
    lines.append("")
    lines.append("## 1. 规格与验收口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["步骤", f"{spec.number}/100"],
         ["职责", spec.duty],
         ["主产物", spec.artifact],
         ["验收标准", spec.acceptance],
         ["执行时刻(UTC)", payload["executed_at"]],
         ["运行时间戳", payload["run_timestamp"]]]))
    lines.append("")
    lines.append("## 2. 变更维度预先声明")
    lines.append("")
    lines.append("每条维度含 ID / 参数路径 / 取值网格 / 声明时间 / 边界 / 基线值；")
    lines.append("声明时间必须严格早于运行时间戳，并对声明集合做冻结指纹。")
    lines.append("")
    lines.append(io.markdown_table(
        ["维度ID", "参数路径", "类型", "取值网格", "边界", "基线", "声明时间"],
        [[d["dimension_id"], d["param_path"], d["kind"],
          canonical_json(d["grid"]), canonical_json(d["bounds"]),
          d["baseline"], d["declared_at"]]
         for d in decl["dimensions"]]))
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "值"],
        [["冻结指纹 SHA-256", decl["freeze_fingerprint"]],
         ["最晚声明时间", decl["declared_at_max"]],
         ["运行时间戳", decl["run_timestamp"]],
         ["声明时间早于运行", str(decl["predeclaration_valid"])],
         ["声明-运行时间差(秒)",
          round(decl["predeclaration_gap_seconds"], 3)]]))
    lines.append("")
    lines.append("## 3. 变体枚举与守恒")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "值"],
        [["各维度网格长度", canonical_json(enum["dimension_grid_sizes"])],
         ["笛卡尔积期望数", enum["expected_count"]],
         ["实际生成数", enum["generated_count"]],
         ["去重后唯一数", enum["unique_count"]],
         ["变体数守恒", str(enum["conserved"])],
         ["基线变体", enum["baseline_variant_id"]]]))
    lines.append("")
    lines.append("## 4. 评估集与阈值口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "值"],
        [["样本量", summary["n_samples"]],
         ["正类 / 负类", f"{summary['positives']} / {summary['negatives']}"],
         ["主指标", thr["metric"]],
         ["达标阈值 pass_threshold", thr["pass_threshold"]],
         ["显著性水平 alpha", thr["alpha"]],
         ["最小效应 min_effect", thr["min_effect"]],
         ["多数类参照 null_reference", round(thr["null_reference"], 6)],
         ["主种子 master_seed", summary["master_seed"]],
         ["共享扰动 sigma", summary["noise_sigma"]],
         ["bootstrap CI 水平", thr["bootstrap_ci_level"]],
         ["评估集 SHA-256", summary["evaluation_set_sha256"]]]))
    lines.append("")
    lines.append("## 5. 逐变体主指标")
    lines.append("")
    lines.append("每个变体均在共享扰动评估集上以固定种子确定性运行，主指标由混淆")
    lines.append("矩阵真实计算；同时报告与基线差、相对变化、样本量、状态与配对检验。")
    lines.append("")
    flip_map = {f["variant_id"]: f for f in payload["flips"]}
    lines.append(io.markdown_table(
        ["变体", "主指标值", "与基线差", "相对变化", "样本量", "状态",
         "达标", "McNemar p", "翻转"],
        [[r["variant_id"], round(r["value"], 6), round(r["delta"], 6),
          round(r["rel_change"], 6), r["sample_size"], r["status"],
          str(r["qualifies"]), round(r["mcnemar_p"], 6),
          str(bool(flip_map.get(r["variant_id"], {}).get("flipped", False)))]
         for r in payload["variant_reports"]]))
    lines.append("")
    lines.append("## 6. 稳健性量化")
    lines.append("")
    lines.append("极差、标准差、变异系数、最好/最坏变体均由逐变体主指标值计算。")
    lines.append("")
    lines.append(io.markdown_table(
        ["量", "值"],
        [["主指标极差 range", round(rob["metric_range"], 8)],
         ["均值 mean", round(rob["mean"], 8)],
         ["样本标准差 stdev", round(rob["stdev"], 8)],
         ["变异系数 cv", round(rob["cv"], 8)],
         ["最好变体", rob["best_variant_id"]],
         ["最坏变体", rob["worst_variant_id"]],
         ["基线主指标", round(rob["baseline_metric"], 8)],
         ["翻转变体数", rob["flip_count"]],
         ["翻转率", round(rob["flip_rate"], 8)]]))
    lines.append("")
    lines.append("## 7. 结论翻转检测")
    lines.append("")
    lines.append("以基线为参照，逐变体检测三类改变：达标性翻转（主指标是否越过")
    lines.append("pass_threshold）、方向翻转（相对基线变化达到 min_effect 且不再")
    lines.append("为 flat）、显著性翻转（相对基线的 McNemar 配对差异在 alpha 水平")
    lines.append("下显著）。任一为真即显式记录 flip，并附全部依赖阈值。")
    lines.append("")
    lines.append(io.markdown_table(
        ["阈值", "值"],
        [["pass_threshold", thr["pass_threshold"]],
         ["alpha", thr["alpha"]],
         ["min_effect", thr["min_effect"]],
         ["null_reference", round(thr["null_reference"], 6)]]))
    lines.append("")
    flipped = [f for f in payload["flips"] if f["flipped"]]
    if flipped:
        lines.append(io.markdown_table(
            ["翻转变体", "达标翻转", "方向", "方向翻转", "显著性翻转",
             "McNemar p"],
            [[f["variant_id"], str(f["qualification_flip"]), f["direction"],
              str(f["direction_flip"]), str(f["significance_flip"]),
              round(f["mcnemar_p"], 6)] for f in flipped]))
    else:
        lines.append("本次运行未检测到相对基线的结论翻转。")
    lines.append("")
    lines.append("翻转变体清单：" + canonical_json(rob["flip_variant_ids"]))
    lines.append("")
    lines.append("## 8. 结果哈希链与可复核重算")
    lines.append("")
    lines.append("逐条运行记录以 record_hash = SHA256(prev_hash + 运行核心) 串成")
    lines.append("哈希链；程序另做独立第二遍重算，比对全部指标与链头。")
    lines.append("")
    lines.append(io.markdown_table(
        ["项", "值"],
        [["链 genesis", payload["genesis"]],
         ["链头 chain_head", payload["chain_head"]],
         ["哈希链自校验", str(payload["chain_verified"])],
         ["独立重算一致", str(payload["recomputation_verified"])],
         ["运行记录条数", len(payload["run_records"])]]))
    lines.append("")
    lines.append("## 9. 运行期维度守卫与数据血缘")
    lines.append("")
    guard = payload["runtime_guard"]
    lines.append(io.markdown_table(
        ["项", "值"],
        [["预声明维度数", len(guard["declared_ids"])],
         ["运行期观察数", guard["n_observations"]],
         ["未声明维度拦截", str(bool(guard["undeclared_blocked"]))],
         ["守卫通过", str(guard["guard_passed"])],
         ["数据血缘来源", prov.get("data_origin", "")],
         ["上游 058 可用", str(prov.get("upstream_058_available", False))],
         ["合成自检材料", str(prov.get("synthetic", False))]]))
    lines.append("")
    lines.append("## 10. 口径说明")
    lines.append("")
    lines.append("- 相对基线变化以 baseline 变体主指标为参照；sign(delta) 结合")
    lines.append("  min_effect 判定方向，避免把数值噪声当作方向改变。")
    lines.append("- McNemar 检验使用基线预测与变体预测的不一致配对计数，无连续性")
    lines.append("  校正；p 值基于内联 erf 近似的标准正态双侧尾概率。")
    lines.append("- 变异系数在均值为 0 时按口径返回 0；相对变化在基线为 0 时按")
    lines.append("  口径返回 0，均避免产生非有限数值。")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，其产物不是")
    lines.append("  科研结论，仅用于验证代码路径真实可执行、可复核。")
    lines.append("")
    return "\n".join(lines) + "\n"


def recompute_metrics_from_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """只依赖主产物内容重算全部变体指标、冻结指纹与哈希链，供复核断言。"""
    evaluation_set = payload["evaluation_set"]
    config = payload["config"]
    metric_name = str(config["eval_metric"])
    scores = noised_scores(evaluation_set, int(config["master_seed"]),
                           float(config["noise_sigma"]))
    variant_map = {v["variant_id"]: v
                   for v in payload["enumeration"]["variants"]}
    base_config = payload["baseline_config"]
    recomputed: list[float] = []
    for report in payload["variant_reports"]:
        spec = variant_map[report["variant_id"]]
        cfg = VariantConfig.from_assignments(spec["assignments"], base_config)
        core = evaluate_config(evaluation_set, scores, cfg, metric_name)
        recomputed.append(core.metric)
    recorded = [float(r["value"]) for r in payload["variant_reports"]]
    errors = [abs(a - b) for a, b in zip(recomputed, recorded)]
    max_error = max(errors) if errors else 0.0
    dims = [DimensionDecl.from_dict(d)
            for d in payload["declaration"]["dimensions"]]
    freeze_ok = (freeze_fingerprint(dims)
                 == payload["declaration"]["freeze_fingerprint"])
    records = [RunRecord.from_dict(r) for r in payload["run_records"]]
    chain_ok = verify_run_chain(records, genesis=payload["genesis"])
    head_ok = (chain_head(records) == payload["chain_head"])
    return {
        "metric_recomputation_match": bool(
            len(recomputed) == len(recorded) and max_error <= _REL_TOL),
        "max_abs_metric_error": float(max_error),
        "n_recomputed": len(recomputed),
        "freeze_fingerprint_match": bool(freeze_ok),
        "chain_recomputation_match": bool(chain_ok and head_ok),
        "recomputed_values": [round(v, 12) for v in recomputed],
    }


def render_verification_payload(payload: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录：把可复核重算的结论、守恒、翻转、自测逐项落盘。"""
    recomp = recompute_metrics_from_payload(payload)
    rob = payload["robustness"]
    enum = payload["enumeration"]
    flips = payload["flips"]
    return {
        "recompute": recomp,
        "predeclaration": {
            "valid": bool(payload["declaration"]["predeclaration_valid"]),
            "gap_seconds": payload["declaration"]["predeclaration_gap_seconds"],
            "freeze_fingerprint": payload["declaration"]["freeze_fingerprint"],
        },
        "enumeration": {
            "expected": enum["expected_count"],
            "generated": enum["generated_count"],
            "unique": enum["unique_count"],
            "conserved": bool(enum["conserved"]),
        },
        "runtime_guard": dict(payload["runtime_guard"]),
        "robustness": {
            "metric_range": rob["metric_range"],
            "stdev": rob["stdev"],
            "cv": rob["cv"],
            "best_variant_id": rob["best_variant_id"],
            "worst_variant_id": rob["worst_variant_id"],
            "flip_count": rob["flip_count"],
            "flip_rate": rob["flip_rate"],
            "flip_variant_ids": list(rob["flip_variant_ids"]),
        },
        "flip_detection": {
            "thresholds": dict(payload["thresholds"]),
            "count": sum(1 for f in flips if f["flipped"]),
            "ids": [f["variant_id"] for f in flips if f["flipped"]],
            "all_flips_have_thresholds": all("thresholds" in f for f in flips),
        },
        "hash_chain": {
            "genesis": payload["genesis"],
            "chain_head": payload["chain_head"],
            "chain_verified": bool(payload["chain_verified"]),
            "recomputation_verified": bool(payload["recomputation_verified"]),
            "n_records": len(payload["run_records"]),
        },
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
            "all_passed": all(c["passed"] for c in cases),
        },
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "all_passed": all(c["passed"] for c in cases),
        "cases": [dict(c) for c in cases],
    }


# ---------------------------------------------------------------------------
# 7. 内嵌确定性自测：不依赖任何外部文件与网络
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0.0 and isinstance(actual, (int, float)) \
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


def self_test() -> list[dict[str, Any]]:
    """确定性用例：覆盖数值内核、数据模型往返、校验、枚举、评估、链与渲染。"""
    cases: list[dict[str, Any]] = []

    # --- 规格一致性 -------------------------------------------------------
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_JSON))
    cases.append(_case("spec_duty_contains_keyword",
                       "敏感性" in spec_of(STEP_NUM).duty, True))
    cases.append(_case("step_num_literal", STEP_NUM, 61))

    # --- 文本 / 解析工具 --------------------------------------------------
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a \t b\n c  "), "a b c"))
    cases.append(_case("safe_slug", safe_slug("A b/c.d!"), "A_b_c.d"))
    cases.append(_case("safe_slug_empty", safe_slug("###"), "unnamed"))
    cases.append(_case("parse_iso_utc",
                       parse_iso_timestamp("2026-11-14T12:00:00+00:00").isoformat(),
                       "2026-11-14T12:00:00+00:00"))
    cases.append(_case("parse_iso_z",
                       parse_iso_timestamp("2026-11-14T12:00:00Z").isoformat(),
                       "2026-11-14T12:00:00+00:00"))
    cases.append(_case("timestamp_gap",
                       timestamp_gap_seconds("2026-11-11T08:00:00+00:00",
                                             "2026-11-14T12:00:00+00:00"),
                       273600.0))
    cases.append(_case("parse_iso_bad_raises",
                       _expect_raises(lambda: parse_iso_timestamp("not-a-date"),
                                      PredeclarationError), True))

    # --- 数值内核（已知参考值） -------------------------------------------
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96), 0.9750021, 1e-5))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, 1e-6))
    cases.append(_case("normal_cdf_neg_1_96", normal_cdf(-1.96), 0.0249979, 1e-5))
    cases.append(_case("two_sided_p_1_96", two_sided_pvalue(1.96),
                       0.0499958, 1e-5))
    cases.append(_case("chi2_sf_df1", chi2_sf_df1(3.84146), 0.05, 1e-3))
    cases.append(_case("sigmoid_zero", _sigmoid(0.0), 0.5))
    cases.append(_case("sigmoid_two", _sigmoid(2.0), 0.8807971, 1e-6))
    cases.append(_case("erf_zero", _erf(0.0), 0.0, 1e-6))
    cases.append(_case("erf_one", _erf(1.0), 0.8427008, 1e-5))
    cases.append(_case("clamp_high", clamp(1.5, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_low", clamp(-3.0, 0.0, 1.0), 0.0))
    cases.append(_case("coerce_finite_str", coerce_finite("0.7", "x"), 0.7))
    cases.append(_case("coerce_finite_nan_raises",
                       _expect_raises(lambda: coerce_finite(float("nan"), "x"),
                                      GridValidationError), True))
    cases.append(_case("coerce_finite_bool_raises",
                       _expect_raises(lambda: coerce_finite(True, "x"),
                                      GridValidationError), True))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_flaw", levenshtein("flaw", "lawn"), 2))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))

    # --- 统计 / 数值工具 --------------------------------------------------
    cases.append(_case("percentile_median", percentile([0, 1, 2, 3, 4], 0.5), 2.0))
    cases.append(_case("percentile_quarter", percentile([0, 1, 2, 3, 4], 0.25), 1.0))
    cases.append(_case("percentile_max", percentile([0, 1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("percentile_min", percentile([0, 1, 2, 3, 4], 0.0), 0.0))
    cases.append(_case("arithmetic_mean", arithmetic_mean([1, 2, 3, 4]), 2.5))
    cases.append(_case("sample_stdev", sample_stdev([2, 4, 4, 4, 5, 5, 7, 9]),
                       2.1380899, 1e-5))
    cases.append(_case("sample_stdev_single", sample_stdev([3.0]), 0.0))
    cases.append(_case("cv_value", coefficient_of_variation(5.0, 2.1380899),
                       0.427618, 1e-5))
    cases.append(_case("cv_zero_mean", coefficient_of_variation(0.0, 1.0), 0.0))
    cases.append(_case("relative_change_pos", relative_change(0.2, 0.8), 0.25))
    cases.append(_case("relative_change_zero_base",
                       relative_change(0.5, 0.0), 0.0))
    cases.append(_case("mcnemar_case",
                       mcnemar([1, 1, 0, 0], [1, 0, 0, 0], [1, 1, 0, 0]),
                       (1, 0, 1.0, two_sided_pvalue(1.0))))
    cases.append(_case("mcnemar_no_discordance",
                       mcnemar([1, 0], [1, 0], [1, 0]), (0, 0, 0.0, 1.0)))
    cases.append(_case("binomial_z", binomial_z_vs_reference(0.75, 100, 0.5)[0],
                       5.0, 1e-9))
    cases.append(_case("binomial_p_small",
                       binomial_z_vs_reference(0.75, 100, 0.5)[1] < 1e-4, True))
    cases.append(_case("null_reference_majority",
                       compute_null_reference(
                           [{"label": 1}, {"label": 1}, {"label": 1},
                            {"label": 0}], "majority"), 0.75))
    cases.append(_case("null_reference_numeric",
                       compute_null_reference([{"label": 1}], 0.6), 0.6))
    cases.append(_case("confusion_counts",
                       confusion_counts([1, 1, 0, 0], [1, 0, 0, 1]),
                       (1, 1, 1, 1)))
    cases.append(_case("metric_accuracy",
                       primary_metric_from_confusion(1, 1, 1, 1, "accuracy"), 0.5))
    cases.append(_case("metric_f1",
                       primary_metric_from_confusion(1, 1, 1, 1, "f1"), 0.5))
    cases.append(_case("metric_balanced_accuracy",
                       primary_metric_from_confusion(1, 1, 1, 1,
                                                     "balanced_accuracy"), 0.5))
    cases.append(_case("metric_unknown_raises",
                       _expect_raises(
                           lambda: primary_metric_from_confusion(1, 1, 1, 1, "x"),
                           SensitivityComputeError), True))
    cases.append(_case("auxiliary_prf",
                       auxiliary_precision_recall_f1(1, 1, 1), (0.5, 0.5, 0.5)))

    # --- 指纹 / 序列化 / 种子 ---------------------------------------------
    cases.append(_case("canonical_json_sorted",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("sha256_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb"
                       "410ff61f20015ad"))
    cases.append(_case("sha256_obj_stable",
                       sha256_obj({"x": [1, 2]}), sha256_obj({"x": [1, 2]})))
    cases.append(_case("sha256_obj_order_independent",
                       sha256_obj({"a": 1, "b": 2}),
                       sha256_obj({"b": 2, "a": 1})))
    cases.append(_case("derive_seed_deterministic",
                       derive_seed(20261115, 3), derive_seed(20261115, 3)))
    cases.append(_case("derive_seed_varies",
                       derive_seed(20261115, 3) != derive_seed(20261115, 4), True))
    cases.append(_case("classify_status_baseline",
                       classify_variant_status(0.0, True, 0.02), "baseline"))
    cases.append(_case("classify_status_improved",
                       classify_variant_status(0.1, False, 0.02), "improved"))
    cases.append(_case("classify_status_degraded",
                       classify_variant_status(-0.1, False, 0.02), "degraded"))
    cases.append(_case("classify_status_stable",
                       classify_variant_status(0.001, False, 0.02), "stable"))
    cases.append(_case("classify_direction_flat",
                       classify_direction(0.001, 0.02), "flat"))
    cases.append(_case("classify_direction_increase",
                       classify_direction(0.1, 0.02), "increase"))
    cases.append(_case("classify_direction_decrease",
                       classify_direction(-0.1, 0.02), "decrease"))

    # --- 测试数据（仅在本函数体内，避免正文出现硬编码数据） ---------------
    def sample_dims():
        return [
            DimensionDecl("D1", "threshold", "parameter", [0.40, 0.60],
                          0.40, (0.0, 1.0), "2026-11-11T08:00:00+00:00",
                          "decision threshold"),
            DimensionDecl("D2", "feature_weight", "parameter", [-0.5, 0.0],
                          0.0, (-2.0, 2.0), "2026-11-12T08:00:00+00:00",
                          "feature weight"),
        ]

    def sample_config():
        return {
            "eval_metric": "accuracy",
            "pass_threshold": 0.60,
            "alpha": 0.05,
            "min_effect": 0.01,
            "noise_sigma": 0.0,
            "bootstrap_replications": 40,
            "bootstrap_ci_level": 0.95,
            "master_seed": 4242,
            "null_reference": "majority",
            "allowed_kinds": sorted(DIMENSION_KINDS),
            "supported_metrics": sorted(SUPPORTED_METRICS),
        }

    def sample_evaluation_set():
        return [
            {"sample_id": "a1", "feature": 0.7, "score": 0.85, "label": 1},
            {"sample_id": "a2", "feature": 0.5, "score": 0.70, "label": 1},
            {"sample_id": "a3", "feature": 0.3, "score": 0.55, "label": 1},
            {"sample_id": "a4", "feature": 0.1, "score": 0.45, "label": 1},
            {"sample_id": "b1", "feature": -0.7, "score": 0.15, "label": 0},
            {"sample_id": "b2", "feature": -0.5, "score": 0.30, "label": 0},
            {"sample_id": "b3", "feature": -0.3, "score": 0.42, "label": 0},
            {"sample_id": "b4", "feature": -0.1, "score": 0.58, "label": 0},
        ]

    def sample_dataset():
        return SensitivityDataset(
            synthetic=True, notice=SELFTEST_NOTICE,
            project_title="mini fixture",
            run={"run_timestamp": "2026-11-14T12:00:00+00:00"},
            dimensions=sample_dims(), baseline_config={"bias": 0.0},
            runtime_observations=[{"dimension_id": "D1"}],
            evaluation_set=sample_evaluation_set(),
            data_origin="SYNTHETIC_SELFTEST",
        )

    def sample_provenance():
        return {"data_origin": "SYNTHETIC_SELFTEST", "notice": SELFTEST_NOTICE,
                "synthetic": True, "upstream_058_available": False,
                "upstream_058_sha256": ""}

    # --- 数据模型 JSON 往返一致 -------------------------------------------
    dims = sample_dims()
    cases.append(_case("roundtrip_DimensionDecl",
                       DimensionDecl.from_dict(dims[0].to_dict()).to_dict()
                       == dims[0].to_dict(), True))
    cfg0 = VariantConfig(0.5, 0.2, 1.1, -0.05)
    cases.append(_case("roundtrip_VariantConfig",
                       VariantConfig.from_dict(cfg0.to_dict()).to_dict()
                       == cfg0.to_dict(), True))
    spec0 = VariantSpec("V001", {"threshold": 0.4}, "fp", True, 7)
    cases.append(_case("roundtrip_VariantSpec",
                       VariantSpec.from_dict(spec0.to_dict()).to_dict()
                       == spec0.to_dict(), True))
    ev0 = EvalCore([1, 0, 1], 0.666, 0.5, 1.0, 0.666, 1, 1, 1, 0, 3)
    cases.append(_case("roundtrip_EvalCore",
                       EvalCore.from_dict(ev0.to_dict()).to_dict()
                       == ev0.to_dict(), True))
    rep0 = MetricReport("V001", "accuracy", 0.8, 0.75, 0.05, 0.066, 8,
                        0.8, 0.7, 0.75, 0.6, 0.9, 1, 0, 1.0, 0.317,
                        "improved", True)
    cases.append(_case("roundtrip_MetricReport",
                       MetricReport.from_dict(rep0.to_dict()).to_dict()
                       == rep0.to_dict(), True))
    flip0 = ConclusionFlip("V002", True, False, -0.2, "decrease", 0.01, True,
                           True, True, True, True, {"alpha": 0.05})
    cases.append(_case("roundtrip_ConclusionFlip",
                       ConclusionFlip.from_dict(flip0.to_dict()).to_dict()
                       == flip0.to_dict(), True))
    runrec0 = RunRecord(0, "V001", "fp", 7, 0.8, 8, "baseline", "g", "h")
    cases.append(_case("roundtrip_RunRecord",
                       RunRecord.from_dict(runrec0.to_dict()).to_dict()
                       == runrec0.to_dict(), True))
    rob0 = RobustnessSummary("accuracy", 3, [0.6, 0.7, 0.8], 0.6, 0.8, 0.2,
                             0.7, 0.1, 0.142, "V003", "V001", 0.7, 1, 0.333,
                             ["V001"], {"alpha": 0.05})
    cases.append(_case("roundtrip_RobustnessSummary",
                       RobustnessSummary.from_dict(rob0.to_dict()).to_dict()
                       == rob0.to_dict(), True))
    ds0 = sample_dataset()
    cases.append(_case("roundtrip_SensitivityDataset",
                       SensitivityDataset.from_dict(ds0.to_dict()).to_dict()
                       == ds0.to_dict(), True))

    # --- 网格 / 声明 / 守卫校验 -------------------------------------------
    cases.append(_case("grid_valid", validate_dimension_decl(dims[0], 0), True))
    cases.append(_case("grid_out_of_bounds_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("X", "threshold", "parameter",
                                             [0.4, 1.5], 0.4, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("grid_duplicate_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("X", "threshold", "parameter",
                                             [0.4, 0.4], 0.4, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("grid_empty_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("X", "threshold", "parameter",
                                             [], 0.4, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("grid_bad_kind_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("X", "threshold", "unknown_kind",
                                             [0.4], 0.4, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("grid_bad_baseline_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("X", "threshold", "parameter",
                                             [0.4], 2.0, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("grid_bad_id_raises",
                       _expect_raises(
                           lambda: validate_dimension_decl(
                               DimensionDecl("bad id!", "threshold", "parameter",
                                             [0.4], 0.4, (0.0, 1.0),
                                             "2026-11-11T08:00:00+00:00"), 0),
                           GridValidationError), True))
    cases.append(_case("predecl_valid",
                       assert_predeclared(dims, "2026-11-14T12:00:00+00:00")["valid"],
                       True))
    cases.append(_case("predecl_gap_positive",
                       assert_predeclared(dims, "2026-11-14T12:00:00+00:00")
                       ["predeclaration_gap_seconds"] > 0, True))
    late = [DimensionDecl("D9", "threshold", "parameter", [0.4], 0.4,
                          (0.0, 1.0), "2026-11-15T08:00:00+00:00")]
    cases.append(_case("predecl_late_raises",
                       _expect_raises(
                           lambda: assert_predeclared(
                               late, "2026-11-14T12:00:00+00:00"),
                           PredeclarationError), True))
    cases.append(_case("guard_declared_ok",
                       guard_runtime_dimensions(["D1", "D2"], ["D1"]), ["D1"]))
    cases.append(_case("guard_undeclared_raises",
                       _expect_raises(
                           lambda: guard_runtime_dimensions(["D1"], ["D9"]),
                           UndeclaredDimensionError), True))

    # --- 冻结指纹 / 枚举 / 去重 -------------------------------------------
    fp1 = freeze_fingerprint(dims)
    fp2 = freeze_fingerprint(list(reversed(dims)))
    cases.append(_case("freeze_stable", fp1, fp2))
    cases.append(_case("freeze_length", len(fp1), 64))
    dims_modified = sample_dims()
    dims_modified[0].grid = [0.40, 0.65]
    cases.append(_case("freeze_changes_with_grid",
                       freeze_fingerprint(dims_modified) != fp1, True))
    rebuilt = [DimensionDecl.from_dict(d.to_dict()) for d in dims]
    cases.append(_case("freeze_roundtrip", freeze_fingerprint(rebuilt), fp1))
    combos = cartesian_product(dims)
    cases.append(_case("cartesian_count", len(combos), 4))
    cases.append(_case("cartesian_first_keys",
                       sorted(combos[0].keys()),
                       ["feature_weight", "threshold"]))
    cases.append(_case("variant_fingerprint_stable",
                       variant_fingerprint(combos[0], dims),
                       variant_fingerprint(combos[0], dims)))
    cases.append(_case("variant_fingerprint_varies",
                       variant_fingerprint(combos[0], dims)
                       != variant_fingerprint(combos[1], dims), True))
    dup_specs = [VariantSpec("V1", combos[0], "same", False, 1),
                 VariantSpec("V2", combos[0], "same", False, 2),
                 VariantSpec("V3", combos[1], "other", False, 3)]
    cases.append(_case("dedupe_variants", len(dedupe_variants(dup_specs)), 2))

    # --- 评估核心 / bootstrap / 哈希链 ------------------------------------
    eval_set = sample_evaluation_set()
    scores = noised_scores(eval_set, 4242, 0.0)
    cases.append(_case("noised_scores_zero_sigma",
                       scores, [float(r["score"]) for r in eval_set]))
    cases.append(_case("noised_scores_deterministic",
                       noised_scores(eval_set, 99, 0.02),
                       noised_scores(eval_set, 99, 0.02)))
    base_cfg = VariantConfig(0.4, 0.0, 1.0, 0.0)
    core_a = evaluate_config(eval_set, scores, base_cfg, "accuracy")
    cases.append(_case("eval_sample_size", core_a.sample_size, 8))
    cases.append(_case("eval_metric_in_unit_interval",
                       0.0 <= core_a.metric <= 1.0, True))
    core_b = evaluate_config(eval_set, scores,
                             VariantConfig(0.6, -0.5, 1.6, 0.0), "accuracy")
    cases.append(_case("eval_config_changes_metric",
                       core_a.metric != core_b.metric, True))
    ci_a = bootstrap_ci(eval_set, scores, base_cfg, "accuracy", seed=7,
                        replications=50, ci_level=0.95)
    ci_b = bootstrap_ci(eval_set, scores, base_cfg, "accuracy", seed=7,
                        replications=50, ci_level=0.95)
    cases.append(_case("bootstrap_deterministic", ci_a, ci_b))
    cases.append(_case("bootstrap_ordered", ci_a[0] <= ci_a[1], True))
    cores = [
        make_chain_core("V1", "fp1", 1, 0.8, 8, "baseline"),
        make_chain_core("V2", "fp2", 2, 0.7, 8, "degraded"),
        make_chain_core("V3", "fp3", 3, 0.9, 8, "improved"),
    ]
    chain = build_run_chain(cores, genesis="GEN")
    cases.append(_case("chain_length", len(chain), 3))
    cases.append(_case("chain_verify", verify_run_chain(chain, genesis="GEN"), True))
    cases.append(_case("chain_head", chain_head(chain), chain[-1].record_hash))
    cases.append(_case("chain_genesis", chain[0].prev_hash, "GEN"))
    tampered = list(chain)
    tampered[1] = RunRecord.from_dict({**tampered[1].to_dict(),
                                       "metric_value": 0.0})
    cases.append(_case("chain_tamper_detected",
                       verify_run_chain(tampered, genesis="GEN"), False))
    cases.append(_case("chain_rebuild_head_stable",
                       chain_head(build_run_chain(cores, genesis="GEN")),
                       chain_head(chain)))

    # --- 端到端 mini 分析 -------------------------------------------------
    ds = sample_dataset()
    cfg = sample_config()
    outcome = analyze_sensitivity(ds, cfg, sample_provenance())
    payload = outcome.to_dict()
    cases.append(_case("mini_conserved",
                       payload["enumeration"]["conserved"], True))
    cases.append(_case("mini_expected_count",
                       payload["enumeration"]["expected_count"], 4))
    cases.append(_case("mini_unique_count",
                       payload["enumeration"]["unique_count"], 4))
    cases.append(_case("mini_n_reports",
                       len(payload["variant_reports"]), 4))
    cases.append(_case("mini_all_values_in_range",
                       all(0.0 <= r["value"] <= 1.0
                           for r in payload["variant_reports"]), True))
    cases.append(_case("mini_predecl_valid",
                       payload["declaration"]["predeclaration_valid"], True))
    cases.append(_case("mini_chain_verified", payload["chain_verified"], True))
    cases.append(_case("mini_recomputation_verified",
                       payload["recomputation_verified"], True))
    cases.append(_case("mini_flips_have_thresholds",
                       all("thresholds" in f for f in payload["flips"]), True))
    cases.append(_case("mini_robustness_range_nonnegative",
                       payload["robustness"]["metric_range"] >= 0.0, True))
    cases.append(_case("mini_baseline_status",
                       payload["baseline"]["status"], "baseline"))
    cases.append(_case("mini_baseline_delta_zero",
                       abs(payload["baseline"]["delta"]) <= _REL_TOL, True))
    cases.append(_case("mini_outcome_roundtrip",
                       SensitivityOutcome.from_dict(payload).to_dict() == payload,
                       True))
    cases.append(_case("mini_payload_recompute_match",
                       recompute_metrics_from_payload(payload)
                       ["metric_recomputation_match"], True))
    cases.append(_case("mini_payload_freeze_match",
                       recompute_metrics_from_payload(payload)
                       ["freeze_fingerprint_match"], True))
    cases.append(_case("mini_payload_chain_match",
                       recompute_metrics_from_payload(payload)
                       ["chain_recomputation_match"], True))
    cases.append(_case("mini_flip_ids_consistent",
                       payload["robustness"]["flip_variant_ids"]
                       == [f["variant_id"] for f in payload["flips"]
                           if f["flipped"]], True))
    cases.append(_case("mini_flip_count_consistent",
                       payload["robustness"]["flip_count"]
                       == len(payload["robustness"]["flip_variant_ids"]), True))

    # --- 渲染产物 ---------------------------------------------------------
    rows = render_variant_rows(payload)
    cases.append(_case("render_csv_rows", len(rows), 4))
    cases.append(_case("render_csv_fields",
                       sorted(rows[0].keys()) == sorted(CSV_FIELDS), True))
    cases.append(_case("render_jsonl_records",
                       len(render_run_records(payload)), 4))
    cases.append(_case("render_summary_rows",
                       len(render_robustness_summary_rows(payload)), 17))
    report_text = render_robustness_report(payload)
    cases.append(_case("report_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report_text, True))
    cases.append(_case("report_contains_freeze_fp",
                       payload["declaration"]["freeze_fingerprint"]
                       in report_text, True))
    cases.append(_case("report_contains_origin",
                       payload["provenance"]["data_origin"] in report_text, True))
    cases.append(_case("report_contains_chain_head",
                       payload["chain_head"] in report_text, True))
    st_payload = render_self_test_payload(cases)
    cases.append(_case("selftest_payload_total",
                       st_payload["total"], len(cases)))
    verification = render_verification_payload(payload, cases)
    cases.append(_case("verification_recompute_match",
                       verification["recompute"]["metric_recomputation_match"],
                       True))
    cases.append(_case("verification_flip_thresholds",
                       verification["flip_detection"]["all_flips_have_thresholds"],
                       True))
    cases.append(_case("csv_fieldnames_constant",
                       len(CSV_FIELDS) >= 20, True))

    return cases


# ---------------------------------------------------------------------------
# 8. Step061：run() 装载→真实计算→写产物→result；acceptance() ≥10 条断言
# ---------------------------------------------------------------------------


class Step061(Step):
    """061 sensitivity_study：预声明 → 变体枚举 → 真实评估 → 稳健性与翻转。"""

    SPEC_NUM = 61
    requires_human = False
    description = "敏感性研究：变更维度预先声明、变体主指标真实计算、稳健性量化与结论翻转检测"

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.dataset: SensitivityDataset | None = None
        self.outcome: SensitivityOutcome | None = None
        self.provenance: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Any] = []

    def _load(self) -> None:
        self.dataset = load_sensitivity_dataset(self.ctx, {})
        self.config = effective_config(self.ctx, self.dataset.run)
        upstream = collect_upstream_provenance(self.ctx)
        self.provenance = {
            "data_origin": self.dataset.data_origin,
            "notice": self.dataset.notice,
            "synthetic": bool(self.dataset.synthetic),
            "project_title": self.dataset.project_title,
            **upstream,
        }

    def _analyze(self) -> None:
        assert self.dataset is not None
        self.outcome = analyze_sensitivity(
            self.dataset, self.config, self.provenance)

    def _write(self) -> list[Any]:
        assert self.outcome is not None
        store = self.store
        payload = self.outcome.to_dict()
        self.selftest_results = self_test()
        written: list[Any] = []
        written.append(store.write_json(ARTIFACT_JSON, payload))
        written.append(store.write_csv(
            ARTIFACT_VARIANTS_CSV, render_variant_rows(payload),
            fieldnames=CSV_FIELDS))
        written.append(store.write_jsonl(
            ARTIFACT_VARIANTS_JSONL, render_run_records(payload)))
        written.append(store.write_csv(
            ARTIFACT_ROBUSTNESS_CSV,
            render_robustness_summary_rows(payload),
            fieldnames=["metric", "value"]))
        written.append(store.write_text(
            ARTIFACT_ROBUSTNESS_MD, render_robustness_report(payload)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(payload, self.selftest_results)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        self.written = self._write()
        assert self.outcome is not None
        rob = self.outcome.robustness
        enum = self.outcome.enumeration
        return self.ctx.result(
            artifacts=self.written,
            metrics={
                "n_variants": int(enum["unique_count"]),
                "expected_variants": int(enum["expected_count"]),
                "variant_conservation": bool(enum["conserved"]),
                "metric_name": str(self.config["eval_metric"]),
                "metric_range": float(rob["metric_range"]),
                "metric_stdev": float(rob["stdev"]),
                "metric_cv": float(rob["cv"]),
                "baseline_metric": float(rob["baseline_metric"]),
                "best_variant_id": str(rob["best_variant_id"]),
                "worst_variant_id": str(rob["worst_variant_id"]),
                "flip_count": int(rob["flip_count"]),
                "flip_rate": float(rob["flip_rate"]),
                "predeclaration_gap_seconds": float(
                    self.outcome.declaration["predeclaration_gap_seconds"]),
                "freeze_fingerprint": str(
                    self.outcome.declaration["freeze_fingerprint"]),
                "chain_verified": bool(self.outcome.chain_verified),
                "recomputation_verified": bool(
                    self.outcome.recomputation_verified),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_058_available": bool(
                    self.provenance.get("upstream_058_available", False)),
            },
            note=("敏感性研究完成：声明维度 %d 个，变体 %d 个（守恒=%s），"
                  "主指标极差 %.6f，翻转变体 %d 个；逐变体指标、稳健性量化、"
                  "翻转清单与可复核重算均来自真实计算。"
                  % (len(self.outcome.declaration["dimensions"]),
                     enum["unique_count"], enum["conserved"],
                     rob["metric_range"], rob["flip_count"])),
        )

    def _checks(self) -> list[Check]:
        """把 061 验收标准逐条转成基于产物内容/真实复算的复核断言。"""
        checks: list[Check] = []
        json_path = self.store.resolve(ARTIFACT_JSON)
        if not json_path.is_file():
            checks.append(Check("main_artifact_exists", False,
                                "主产物缺失", ARTIFACT_JSON))
            return checks
        try:
            payload = io.read_json(json_path)
        except (OSError, ValueError) as exc:
            checks.append(Check("main_artifact_parseable", False, repr(exc),
                                ARTIFACT_JSON))
            return checks

        decl = payload.get("declaration", {})
        enum = payload.get("enumeration", {})
        rob = payload.get("robustness", {})
        reports = payload.get("variant_reports", [])
        flips = payload.get("flips", [])
        thresholds = payload.get("thresholds", {})
        recomp = recompute_metrics_from_payload(payload)

        # 1. 主产物结构完整
        required_keys = {"declaration", "enumeration", "baseline",
                         "variant_reports", "flips", "robustness",
                         "run_records", "evaluation_set", "thresholds",
                         "config", "provenance", "runtime_guard"}
        checks.append(Check(
            "main_artifact_structure_complete",
            required_keys.issubset(set(payload.keys())),
            f"主产物含 {len(payload.keys())} 个顶层键，必需键齐全",
            ARTIFACT_JSON))

        # 2. 变更维度预先声明（时间早于运行、指纹、字段齐全）
        checks.append(Check(
            "dimensions_predeclared_before_run",
            bool(decl.get("predeclaration_valid"))
            and bool(decl.get("freeze_fingerprint"))
            and float(decl.get("predeclaration_gap_seconds", 0)) > 0,
            f"声明-运行时间差 {decl.get('predeclaration_gap_seconds')} 秒，"
            f"冻结指纹 {str(decl.get('freeze_fingerprint',''))[:12]}",
            ARTIFACT_JSON))
        declared_dims = decl.get("dimensions", [])
        field_ok = bool(declared_dims) and all(
            all(k in d for k in ("dimension_id", "param_path", "kind",
                                 "grid", "bounds", "baseline", "declared_at"))
            and d["grid"] for d in declared_dims)
        checks.append(Check(
            "declaration_fields_complete",
            field_ok,
            f"{len(declared_dims)} 条声明均含维度ID/参数路径/网格/边界/声明时间",
            ARTIFACT_JSON))
        try:
            gap_recheck = timestamp_gap_seconds(
                str(decl["declared_at_max"]), str(decl["run_timestamp"]))
            gap_positive = gap_recheck > 0
        except (KeyError, PredeclarationError, ValueError):
            gap_positive = False
        checks.append(Check(
            "declared_at_strictly_before_run",
            gap_positive,
            "从产物时间戳独立重算声明-运行差为正", ARTIFACT_JSON))
        checks.append(Check(
            "freeze_fingerprint_recomputable",
            bool(recomp["freeze_fingerprint_match"]),
            "由产物声明重算冻结指纹与主产物记录一致", ARTIFACT_VERIFICATION))

        # 3. 运行期未声明维度拦截
        guard = payload.get("runtime_guard", {})
        declared_ids = set(guard.get("declared_ids", []))
        observed_ids = guard.get("observed_ids", [])
        declared_paths = set(d["param_path"] for d in declared_dims)
        variant_paths = set(
            k for v in enum.get("variants", [])
            for k in v.get("assignments", {}).keys())
        checks.append(Check(
            "no_undeclared_runtime_dimensions",
            bool(guard.get("guard_passed"))
            and set(observed_ids).issubset(declared_ids)
            and not guard.get("undeclared_blocked")
            and variant_paths.issubset(declared_paths),
            f"运行期观察 {len(observed_ids)} 条均在预声明集合内，"
            f"变体参数路径均为已声明路径",
            ARTIFACT_VERIFICATION))

        # 4. 变体枚举守恒（笛卡尔积期望=生成=唯一）
        checks.append(Check(
            "variant_enumeration_conserved",
            bool(enum.get("conserved"))
            and int(enum.get("expected_count", -1))
            == int(enum.get("generated_count", -2))
            == int(enum.get("unique_count", -3)),
            f"期望 {enum.get('expected_count')} / 生成 "
            f"{enum.get('generated_count')} / 唯一 {enum.get('unique_count')}",
            ARTIFACT_JSON))
        expected_product = 1
        for size in enum.get("dimension_grid_sizes", {}).values():
            expected_product *= int(size)
        checks.append(Check(
            "cartesian_product_count_matches",
            expected_product == int(enum.get("expected_count", -1)),
            f"各维度网格长度乘积 {expected_product} 等于期望变体数",
            ARTIFACT_JSON))
        fingerprints = [v["fingerprint"] for v in enum.get("variants", [])]
        checks.append(Check(
            "variant_fingerprints_unique",
            bool(fingerprints) and len(set(fingerprints)) == len(fingerprints),
            f"{len(set(fingerprints))}/{len(fingerprints)} 个变体指纹唯一",
            ARTIFACT_JSON))

        # 5. 每个变体报告主指标（值/差/相对变化/样本量/状态）
        checks.append(Check(
            "every_variant_reports_metric",
            bool(reports)
            and len(reports) == int(enum.get("unique_count", -1))
            and all(
                isinstance(r.get("value"), (int, float))
                and isinstance(r.get("delta"), (int, float))
                and isinstance(r.get("rel_change"), (int, float))
                and int(r.get("sample_size", 0)) > 0
                and r.get("status") in STATUS_LABELS
                and 0.0 <= float(r.get("value", -1)) <= 1.0
                for r in reports),
            f"{len(reports)} 个变体均报告主指标值/差/相对变化/样本量/状态",
            ARTIFACT_JSON))
        checks.append(Check(
            "metrics_recomputable_from_product",
            bool(recomp["metric_recomputation_match"]),
            f"仅依赖主产物重算全部变体指标，最大误差 "
            f"{recomp['max_abs_metric_error']:.2e}",
            ARTIFACT_VERIFICATION))

        # 6. 稳健性量化（极差/标准差/变异系数/最好最坏）
        values = [float(r["value"]) for r in reports]
        range_ok = (bool(values) and math.isclose(
            rob.get("metric_range", -1), max(values) - min(values),
            rel_tol=_REL_TOL, abs_tol=_REL_TOL))
        checks.append(Check(
            "robustness_quantified",
            range_ok
            and isinstance(rob.get("stdev"), (int, float))
            and isinstance(rob.get("cv"), (int, float))
            and rob.get("stdev", -1) >= 0.0
            and rob.get("cv", -1) >= 0.0
            and rob.get("best_variant_id") and rob.get("worst_variant_id"),
            f"极差 {rob.get('metric_range')} / 标准差 {rob.get('stdev')} / "
            f"变异系数 {rob.get('cv')}，最好 {rob.get('best_variant_id')}，"
            f"最坏 {rob.get('worst_variant_id')}",
            ARTIFACT_JSON))
        checks.append(Check(
            "best_worst_consistent",
            bool(values)
            and rob.get("best_variant_id") in
            {r["variant_id"] for r in reports if r["value"] == max(values)}
            and rob.get("worst_variant_id") in
            {r["variant_id"] for r in reports if r["value"] == min(values)},
            "最好/最坏变体与逐变体主指标极值一致", ARTIFACT_JSON))

        # 7. 结论翻转检测（阈值、清单、计数、方向/显著性）
        checks.append(Check(
            "flip_records_include_thresholds",
            bool(flips)
            and all({"pass_threshold", "alpha", "min_effect"}
                    .issubset(set(f.get("thresholds", {})))
                    for f in flips),
            f"{len(flips)} 条翻转记录均附 pass_threshold/alpha/min_effect 阈值",
            ARTIFACT_JSON))
        flip_ids = [f["variant_id"] for f in flips if f["flipped"]]
        checks.append(Check(
            "flip_detection_consistent",
            flip_ids == list(rob.get("flip_variant_ids", []))
            and int(rob.get("flip_count", -1)) == len(flip_ids)
            and math.isclose(rob.get("flip_rate", -1),
                             len(flip_ids) / len(values) if values else 0.0,
                             rel_tol=_REL_TOL, abs_tol=_REL_TOL),
            f"翻转变体 {len(flip_ids)} 个，翻转率 {rob.get('flip_rate')}",
            ARTIFACT_JSON))
        checks.append(Check(
            "flip_uses_direction_or_significance",
            all(f.get("direction") in DIRECTION_LABELS
                and isinstance(f.get("significant"), bool)
                and isinstance(f.get("qualification_flip"), bool)
                for f in flips),
            "每条翻转记录含方向/显著性/达标性三类判定", ARTIFACT_JSON))
        checks.append(Check(
            "thresholds_nontrivial",
            float(thresholds.get("pass_threshold", -1)) > 0.0
            and 0.0 < float(thresholds.get("alpha", -1)) < 1.0
            and float(thresholds.get("min_effect", -1)) >= 0.0,
            f"阈值 pass_threshold={thresholds.get('pass_threshold')}, "
            f"alpha={thresholds.get('alpha')}, "
            f"min_effect={thresholds.get('min_effect')}",
            ARTIFACT_JSON))

        # 8. 结果哈希链与可复核重算
        checks.append(Check(
            "hash_chain_verified",
            bool(payload.get("chain_verified"))
            and bool(recomp["chain_recomputation_match"])
            and len(payload.get("run_records", [])) == len(reports),
            f"哈希链自校验与产物重算均通过，记录 {len(payload.get('run_records', []))} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "recomputation_verified",
            bool(payload.get("recomputation_verified")),
            "独立第二遍重算的指标与链头与主产物一致", ARTIFACT_VERIFICATION))

        # 9. 多格式产物一致
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_VARIANTS_CSV))
        except (OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "variant_csv_row_count_matches",
            len(csv_rows) == len(reports),
            f"逐变体 CSV 行数 {len(csv_rows)} 等于变体数 {len(reports)}",
            ARTIFACT_VARIANTS_CSV))
        try:
            jsonl_records = io.read_jsonl(
                self.store.resolve(ARTIFACT_VARIANTS_JSONL))
        except (OSError, ValueError):
            jsonl_records = []
        checks.append(Check(
            "run_record_jsonl_count_matches",
            len(jsonl_records) == len(payload.get("run_records", [])),
            f"运行记录 JSONL 条数 {len(jsonl_records)} 等于哈希链记录数",
            ARTIFACT_VARIANTS_JSONL))

        # 10. 稳健性报告与自测 / 数据血缘
        try:
            report_text = self.store.read_text(ARTIFACT_ROBUSTNESS_MD)
        except (OSError, FileNotFoundError):
            report_text = ""
        checks.append(Check(
            "robustness_report_complete",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text
            and str(payload.get("chain_head")) in report_text
            and str(payload["declaration"]["freeze_fingerprint"]) in report_text,
            "稳健性报告含验收标准、冻结指纹、链头与翻转清单",
            ARTIFACT_ROBUSTNESS_MD))
        try:
            selftest_payload = io.read_json(
                self.store.resolve(ARTIFACT_SELFTEST))
        except (OSError, ValueError):
            selftest_payload = {}
        checks.append(Check(
            "module_self_test_all_passed",
            bool(selftest_payload.get("all_passed"))
            and int(selftest_payload.get("total", 0)) >= 40,
            f"内嵌自测 {selftest_payload.get('passed')}/"
            f"{selftest_payload.get('total')} 通过（要求 ≥40 且全过）",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "data_provenance_declared",
            bool(payload.get("provenance", {}).get("data_origin"))
            and "SYNTHETIC" in str(
                payload.get("provenance", {}).get("notice", ""))
            if payload.get("provenance", {}).get("synthetic")
            else bool(payload.get("provenance", {}).get("data_origin")),
            "主产物如实声明数据来源与合成标注",
            ARTIFACT_JSON))
        checks.append(Check(
            "upstream_recorded_honestly",
            isinstance(payload.get("provenance", {})
                       .get("upstream_058_available"), bool),
            f"上游 058 可用/不可用如实记录："
            f"{payload.get('provenance', {}).get('upstream_058_available')}",
            ARTIFACT_JSON))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step061


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 061 sensitivity_study：预声明/变体枚举/真实评估/稳健性量化")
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
        print(json.dumps(result.as_dict(), ensure_ascii=False,
                         indent=2, default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    _sys.exit(main())
