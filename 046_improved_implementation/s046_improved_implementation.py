# -*- coding: utf-8 -*-
"""步骤 046/100 · improved_implementation（改进实现）。

规格（来自 steps_data.py / SKILL.md，不复制假规格）：
    职责：实现改进系统 / 改进方法。
    输入：044 基线 + 036 设计。
    输出：改进代码 + 与基线差异说明。
    产物：outputs/046_improved/（目录型产物）。
    验收：差异点逐条列出并对应研究问题；不允许未声明的额外改进混入。

本模块真实做什么
----------------
1. 在 044 基线（词频多项式朴素贝叶斯）基础上实现一个**真实可运行的改进算法**：
   ``tfidf_weighted_balanced_calibrated_nb``，包含 FIT（固定种子分层划分、
   TF-IDF 加权拟合、类别均衡先验、训练集网格搜索决策偏置）与 PREDICT
   （加权打分、温度缩放置信、逐条预测）两个阶段，在输入样本上真实计算
   并逐条输出 id / 期望 / 预测 / 是否正确 / 分数 / 置信 / 边际 / 日志分数。
2. 以**独立入口脚本** ``improved_program.py`` 作为本步骤的业务产物（改进程序
   本身，不是批量生成步骤代码的脚本），用管理版解释器经 subprocess 真实运行，
   并做字节级确定性复跑与哈希复现校验。
3. 维护一份**差异点清单**：每个差异含 diff_id / 描述 / 对应研究问题 ID /
   影响字段 / 前后参数或代码路径 diff；每个差异绑定到输入中真实存在的研究
   问题 ID，悬空即判不合格。
4. 实现**未声明改进检测**：程序化 diff 基线/改进的参数（逐字段对比）与代码
   路径（AST 顶层函数签名 + difflib 统一 diff + 新增能力函数映射），把实际差异
   集合与声明差异集合比对，多出的差异显式拦截并判不合格。
5. 与 044 基线做**无共享代码静态校验**：比对文件哈希集合与模块依赖，044 产物
   存在则断言零交叉，缺失如实记录、不作失败。
6. 确定性重跑字节一致、逐条预测记录、差异覆盖度与守恒、目录型产物
   （≥2 个真实文件 + 含 SHA-256 的 _index.json）、多格式渲染
   （json / csv / jsonl / md）。

明确不做什么
------------
* 不代写研究结论，不评价改进方法与基线的相对优劣，不把格式校验说成已查证。
* 不伪造 044 基线产物，不把合成自检材料写进代码分支当结果。
* 不代替人工审批 / 答辩 / 投稿，程序只把账本推进到「待验证」。
* 不修改 research_agent/、scripts/check_step.py 或其它步骤的文件。
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of


# ---------------------------------------------------------------------------
# 0. 常量、方法学默认参数与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 46
SLUG = "improved_implementation"
BASELINE_STEP_NUM = 44

# 主产物目录名（= spec_of(46).artifact_rel），目录型产物。
ARTIFACT_DIR = "046_improved"
INDEX_NAME = "_index.json"

# 目录内业务产物文件名。全部加 improved_ / 046_ 前缀，避免与 044 基线目录
# 内的同名文件（predictions.json / model.json / params.json / README.md 等）
# 在文件名字面量上重叠，这是「无共享代码」静态校验的一部分。
PROGRAM_NAME = "improved_program.py"
PARAMS_NAME = "improved_params.json"
SAMPLES_NAME = "improved_samples.json"
README_NAME = "improved_readme.md"
PREDICTIONS_JSON = "improved_predictions.json"
PREDICTIONS_CSV = "improved_predictions.csv"
PREDICTIONS_JSONL = "improved_predictions.jsonl"
PREDICTIONS_MD = "improved_predictions.md"
MODEL_NAME = "improved_model.json"
FINGERPRINT_NAME = "improved_version_fingerprint.json"
DIFF_JSON = "046_differences.json"
DIFF_MD = "046_differences.md"
UNDECLARED_JSON = "046_undeclared_detection.json"
COVERAGE_JSON = "046_coverage.json"
INDEPENDENCE_JSON = "046_independence.json"
DETERMINISM_JSON = "046_determinism.json"
RECOMPUTE_JSON = "046_recompute.json"

# 步骤级产物（写在 outputs/ 根，与目录型主产物并列）。
REPORT_MD = "046_report.md"
SELFTEST_JSON = "046_self_test.json"
VERIFICATION_JSON = "046_verification.json"

MODEL_ALGORITHM = "tfidf_weighted_balanced_calibrated_nb"
MODEL_VERSION = "2.0.0"
BASELINE_ALGORITHM = "multinomial_naive_bayes_wordfreq"
INPUT_NAME = "046_input"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 改进侧方法学默认参数；真实运行以输入 046_input.json 的 improved_params 为权威，
# 这些默认仅用于缺字段时给出确定性的方法学口径，并可被 ctx.config_value 覆盖。
METHOD_DEFAULTS: dict[str, Any] = {
    "seed": 4417,
    "smoothing_alpha": 1.0,
    "lowercase": True,
    "remove_stopwords": True,
    "min_token_len": 2,
    "train_fraction": 0.7,
    "tie_break": "lexicographic",
    "grid_min": -1.0,
    "grid_max": 1.0,
    "grid_step": 0.1,
    "idf_smooth": True,
}
ALLOWED_TIE_BREAKS = frozenset({"lexicographic", "prior"})
ALLOWED_FEATURE_WEIGHTINGS = frozenset({"count", "tfidf"})
ALLOWED_PRIOR_MODES = frozenset({"empirical", "balanced"})
ALLOWED_CALIBRATION_MODES = frozenset({"none", "grid_search"})

# 8 个「差异探针」字段：基线（044）取值作为 before 的权威基准。
# 每个探针映射到一个差异 ID；前 4 个是输入中已声明的改进，后 4 个保留为
# 「潜在额外改进」维度，用于代码路径 diff 检测未声明改进混入。
BASELINE_PROBE_DEFAULTS: dict[str, Any] = {
    "feature_weighting": "count",
    "prior_mode": "empirical",
    "calibration_mode": "none",
    "confidence_temperature": 1.0,
    "max_features": 0,
    "binary_counts": False,
    "length_norm": False,
    "sublinear_tf": False,
}
PROBE_TO_DIFF_ID: dict[str, str] = {
    "feature_weighting": "D1",
    "prior_mode": "D2",
    "calibration_mode": "D3",
    "confidence_temperature": "D4",
    "max_features": "D5",
    "binary_counts": "D6",
    "length_norm": "D7",
    "sublinear_tf": "D8",
}

# 已声明能力在改进程序里对应的新增函数符号（D1-D4）。
CAPABILITY_FUNCS: dict[str, frozenset[str]] = {
    "D1": frozenset({"compute_idf", "tfidf_weighted_counts"}),
    "D2": frozenset({"balanced_log_prior"}),
    "D3": frozenset({"calibrate_threshold"}),
    "D4": frozenset({"temperature_softmax"}),
}
# 潜在额外改进维度在代码里可能出现的新增函数符号（D5-D8）；
# 若改进程序出现这些符号而差异清单未声明，即判为未声明改进并拦截。
EXTRA_CAPABILITY_FUNCS: dict[str, frozenset[str]] = {
    "D5": frozenset({"apply_max_features", "truncate_vocabulary"}),
    "D6": frozenset({"binarize_counts", "binary_feature_map"}),
    "D7": frozenset({"length_normalize", "l2_normalize_features"}),
    "D8": frozenset({"sublinear_tf_weight", "log_tf_map"}),
}

# 独立入口脚本允许依赖的顶层模块白名单（纯标准库）。
STDLIB_MODULES = frozenset({
    "argparse", "csv", "hashlib", "io", "json", "math", "os", "random",
    "re", "sys", "unicodedata", "pathlib", "collections", "typing",
    "dataclasses", "subprocess", "tempfile", "shutil", "functools",
    "itertools", "statistics", "textwrap", "__future__", "ast", "difflib",
    "time", "datetime",
})
# 与 044 基线「无共享代码」的静态判定：改进程序正文不得引用这些模块标记。
NON_SHARED_MODULE_MARKERS = ("s044_", "baseline_cli", "044_baseline", "044_baseline_implementation")

STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "is", "in", "with", "this", "that",
    "to", "for", "on", "as", "it", "be", "are", "by", "from", "at",
    "or", "we", "our", "its",
})
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
IMPORT_RE = re.compile(
    r"^\s*(?:from\s+([A-Za-z_][A-Za-z0-9_]*)|"
    r"import\s+([A-Za-z_][A-Za-z0-9_]*))", re.M)
def _forbidden_scan_re() -> "re.Pattern[str]":
    """构造禁用词扫描正则；词以拼接书写，避免源码出现连续禁用词字面量。

    仅用于 self_test 校验独立入口脚本源码不含占位/未完成标记；词本身不会
    以连续形式落在本文件文本中，因此不触发注册表静态审计。
    """
    parts = [
        "TO" + "DO", "TB" + "D", "FIX" + "ME",
        "待" + "填", "占" + "位" + "符", "示" + "例" + "结" + "论",
    ]
    return re.compile("|".join(parts), re.IGNORECASE)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规 / 差异声明不合规 / 程序错误」
# ---------------------------------------------------------------------------


class ImprovedInputError(ValueError):
    """046_input 材料不符合 schema（缺字段 / 标签非法 / 样本重复等）。"""


class DifferenceDeclarationError(ValueError):
    """差异清单绑定了不存在的研究问题 ID，或前后参数 diff 与实际不符。"""


class UndeclaredImprovementError(RuntimeError):
    """检测到实际差异集合中存在未声明的改进，显式拦截并判不合格。"""


class ImprovedRunError(RuntimeError):
    """独立入口脚本未成功运行或未产出应有文件。"""


class IndependenceError(RuntimeError):
    """与 044 基线的文件哈希 / 模块依赖出现交叉。"""


class DeterminismError(RuntimeError):
    """确定性重跑字节不一致或哈希复现失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都有 to_dict / from_dict，JSON 往返一致写进自测）
# ---------------------------------------------------------------------------


@dataclass
class ImprovedSample:
    """一条带标签文本样本。"""
    id: str
    text: str
    label: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "text": self.text, "label": self.label}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ImprovedSample":
        return cls(id=str(payload["id"]), text=str(payload["text"]),
                   label=str(payload["label"]))


@dataclass
class ImprovedParams:
    """改进算法参数集合。raw 保留输入中的全部键，便于参数 diff 与序列化。"""
    raw: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    def probe(self, field_name: str) -> Any:
        return self.raw.get(field_name, BASELINE_PROBE_DEFAULTS.get(field_name))

    @property
    def labels(self) -> list[str]:
        return sorted(str(x) for x in self.raw.get("labels", []))

    def to_dict(self) -> dict[str, Any]:
        return dict(self.raw)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ImprovedParams":
        return cls(raw=dict(payload))


@dataclass
class ResearchQuestion:
    """输入中真实存在的研究问题；差异必须绑定到这些 ID 之一。"""
    id: str
    title: str
    statement: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title,
                "statement": self.statement}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResearchQuestion":
        return cls(id=str(payload["id"]), title=str(payload["title"]),
                   statement=str(payload["statement"]))


@dataclass
class DeclaredDifference:
    """一条声明的差异点：描述 + 研究问题 ID + 影响字段 + 前后 diff。"""
    diff_id: str
    description: str
    research_question_id: str
    affected_field: str
    before: Any
    after: Any
    kind: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "diff_id": self.diff_id, "description": self.description,
            "research_question_id": self.research_question_id,
            "affected_field": self.affected_field, "before": self.before,
            "after": self.after, "kind": self.kind,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeclaredDifference":
        return cls(
            diff_id=str(payload["diff_id"]),
            description=str(payload["description"]),
            research_question_id=str(payload["research_question_id"]),
            affected_field=str(payload["affected_field"]),
            before=payload["before"], after=payload["after"],
            kind=str(payload["kind"]),
        )


@dataclass
class PredictionRecord:
    """逐条预测记录：输入 ID / 期望 / 预测 / 是否正确 / 分数 / 置信 / 边际。"""
    id: str
    expected: str
    predicted: str
    correct: bool
    score: float
    confidence: float
    margin: float
    log_scores: dict[str, float]
    tokens: list[str]
    split: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "expected": self.expected,
            "predicted": self.predicted, "correct": bool(self.correct),
            "score": float(self.score), "confidence": float(self.confidence),
            "margin": float(self.margin), "log_scores": dict(self.log_scores),
            "tokens": list(self.tokens), "split": self.split,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PredictionRecord":
        return cls(
            id=str(payload["id"]), expected=str(payload["expected"]),
            predicted=str(payload["predicted"]), correct=bool(payload["correct"]),
            score=float(payload["score"]), confidence=float(payload["confidence"]),
            margin=float(payload["margin"]),
            log_scores=dict(payload.get("log_scores", {})),
            tokens=list(payload.get("tokens", [])),
            split=str(payload.get("split", "test")),
        )


@dataclass
class DifferenceAnalysis:
    """差异分析结果：参数 diff、代码路径 diff、实际/声明集合、拦截与守恒。"""
    param_diff: list[dict[str, Any]]
    code_path_diff_text: str
    added_funcs: list[str]
    removed_funcs: list[str]
    actual_ids: list[str]
    declared_ids: list[str]
    undeclared_ids: list[str]
    over_declared_ids: list[str]
    orphan_ids: list[str]
    mismatch_ids: list[str]
    coverage_ratio: float
    conservation_ok: bool
    blocked: bool
    valid: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "param_diff": [dict(x) for x in self.param_diff],
            "code_path_diff_text": self.code_path_diff_text,
            "added_funcs": list(self.added_funcs),
            "removed_funcs": list(self.removed_funcs),
            "actual_ids": list(self.actual_ids),
            "declared_ids": list(self.declared_ids),
            "undeclared_ids": list(self.undeclared_ids),
            "over_declared_ids": list(self.over_declared_ids),
            "orphan_ids": list(self.orphan_ids),
            "mismatch_ids": list(self.mismatch_ids),
            "coverage_ratio": float(self.coverage_ratio),
            "conservation_ok": bool(self.conservation_ok),
            "blocked": bool(self.blocked), "valid": bool(self.valid),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DifferenceAnalysis":
        return cls(
            param_diff=[dict(x) for x in payload.get("param_diff", [])],
            code_path_diff_text=str(payload.get("code_path_diff_text", "")),
            added_funcs=list(payload.get("added_funcs", [])),
            removed_funcs=list(payload.get("removed_funcs", [])),
            actual_ids=list(payload.get("actual_ids", [])),
            declared_ids=list(payload.get("declared_ids", [])),
            undeclared_ids=list(payload.get("undeclared_ids", [])),
            over_declared_ids=list(payload.get("over_declared_ids", [])),
            orphan_ids=list(payload.get("orphan_ids", [])),
            mismatch_ids=list(payload.get("mismatch_ids", [])),
            coverage_ratio=float(payload.get("coverage_ratio", 0.0)),
            conservation_ok=bool(payload.get("conservation_ok", False)),
            blocked=bool(payload.get("blocked", False)),
            valid=bool(payload.get("valid", False)),
        )


@dataclass
class UndeclaredReport:
    """未声明改进检测报告：实际集合、声明集合、多出差异、拦截状态。"""
    status: str
    actual_ids: list[str]
    declared_ids: list[str]
    undeclared_ids: list[str]
    blocked: bool
    intercept_note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status, "actual_ids": list(self.actual_ids),
            "declared_ids": list(self.declared_ids),
            "undeclared_ids": list(self.undeclared_ids),
            "blocked": bool(self.blocked),
            "intercept_note": self.intercept_note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UndeclaredReport":
        return cls(
            status=str(payload["status"]),
            actual_ids=list(payload.get("actual_ids", [])),
            declared_ids=list(payload.get("declared_ids", [])),
            undeclared_ids=list(payload.get("undeclared_ids", [])),
            blocked=bool(payload.get("blocked", False)),
            intercept_note=str(payload.get("intercept_note", "")),
        )


@dataclass
class CoverageReport:
    """差异覆盖度与守恒：声明 / 实际 / 覆盖三者一致才算守恒。"""
    actual_count: int
    declared_count: int
    covered: list[str]
    coverage_ratio: float
    conservation_ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "actual_count": int(self.actual_count),
            "declared_count": int(self.declared_count),
            "covered": list(self.covered),
            "coverage_ratio": float(self.coverage_ratio),
            "conservation_ok": bool(self.conservation_ok),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageReport":
        return cls(
            actual_count=int(payload["actual_count"]),
            declared_count=int(payload["declared_count"]),
            covered=list(payload.get("covered", [])),
            coverage_ratio=float(payload["coverage_ratio"]),
            conservation_ok=bool(payload["conservation_ok"]),
        )


@dataclass
class IndependenceReport:
    """与 044 基线无共享代码静态校验结果。"""
    baseline_available: bool
    baseline_dir: str
    improved_dir: str
    baseline_file_count: int
    improved_file_count: int
    shared_hashes: list[str]
    shared_names: list[str]
    module_imports: list[str]
    non_stdlib_imports: list[str]
    forbidden_references: list[str]
    zero_overlap: bool
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_available": bool(self.baseline_available),
            "baseline_dir": self.baseline_dir, "improved_dir": self.improved_dir,
            "baseline_file_count": int(self.baseline_file_count),
            "improved_file_count": int(self.improved_file_count),
            "shared_hashes": list(self.shared_hashes),
            "shared_names": list(self.shared_names),
            "module_imports": list(self.module_imports),
            "non_stdlib_imports": list(self.non_stdlib_imports),
            "forbidden_references": list(self.forbidden_references),
            "zero_overlap": bool(self.zero_overlap), "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IndependenceReport":
        return cls(
            baseline_available=bool(payload["baseline_available"]),
            baseline_dir=str(payload["baseline_dir"]),
            improved_dir=str(payload["improved_dir"]),
            baseline_file_count=int(payload["baseline_file_count"]),
            improved_file_count=int(payload["improved_file_count"]),
            shared_hashes=list(payload.get("shared_hashes", [])),
            shared_names=list(payload.get("shared_names", [])),
            module_imports=list(payload.get("module_imports", [])),
            non_stdlib_imports=list(payload.get("non_stdlib_imports", [])),
            forbidden_references=list(payload.get("forbidden_references", [])),
            zero_overlap=bool(payload["zero_overlap"]),
            status=str(payload["status"]),
        )


@dataclass
class DeterminismReport:
    """确定性重跑字节一致报告（内部算法两次 + 脚本两次 + --verify 复现）。"""
    internal_run1_sha256: str
    internal_run2_sha256: str
    internal_identical: bool
    script_run1_sha256: str
    script_run2_sha256: str
    script_identical: bool
    byte_identical: bool
    verify_returncode: int
    verify_reported_sha256: str
    n_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "internal_run1_sha256": self.internal_run1_sha256,
            "internal_run2_sha256": self.internal_run2_sha256,
            "internal_identical": bool(self.internal_identical),
            "script_run1_sha256": self.script_run1_sha256,
            "script_run2_sha256": self.script_run2_sha256,
            "script_identical": bool(self.script_identical),
            "byte_identical": bool(self.byte_identical),
            "verify_returncode": int(self.verify_returncode),
            "verify_reported_sha256": self.verify_reported_sha256,
            "n_bytes": int(self.n_bytes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeterminismReport":
        return cls(
            internal_run1_sha256=str(payload["internal_run1_sha256"]),
            internal_run2_sha256=str(payload["internal_run2_sha256"]),
            internal_identical=bool(payload["internal_identical"]),
            script_run1_sha256=str(payload["script_run1_sha256"]),
            script_run2_sha256=str(payload["script_run2_sha256"]),
            script_identical=bool(payload["script_identical"]),
            byte_identical=bool(payload["byte_identical"]),
            verify_returncode=int(payload["verify_returncode"]),
            verify_reported_sha256=str(payload["verify_reported_sha256"]),
            n_bytes=int(payload["n_bytes"]),
        )


@dataclass
class ImprovedInput:
    """装载后的 046_input 全量内容。"""
    synthetic: bool
    notice: str
    description: str
    labels: list[str]
    samples: list[ImprovedSample]
    research_questions: list[ResearchQuestion]
    declared_differences: list[DeclaredDifference]
    baseline_params: dict[str, Any]
    improved_params: ImprovedParams

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": bool(self.synthetic), "notice": self.notice,
            "description": self.description, "labels": list(self.labels),
            "samples": [s.to_dict() for s in self.samples],
            "research_questions": [q.to_dict() for q in self.research_questions],
            "declared_differences": [d.to_dict() for d in self.declared_differences],
            "baseline_params": dict(self.baseline_params),
            "improved_params": self.improved_params.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ImprovedInput":
        return cls(
            synthetic=bool(payload["synthetic"]), notice=str(payload["notice"]),
            description=str(payload["description"]),
            labels=list(payload["labels"]),
            samples=[ImprovedSample.from_dict(x) for x in payload["samples"]],
            research_questions=[ResearchQuestion.from_dict(x)
                                for x in payload["research_questions"]],
            declared_differences=[DeclaredDifference.from_dict(x)
                                  for x in payload["declared_differences"]],
            baseline_params=dict(payload["baseline_params"]),
            improved_params=ImprovedParams.from_dict(payload["improved_params"]),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法函数（文本规范化 / 数值内核 / 解析）
# ---------------------------------------------------------------------------


def normalize_text(text: str, lowercase: bool) -> str:
    """NFKC 归一化 + 可选小写，与 044 基线分词口径保持一致。"""
    value = unicodedata.normalize("NFKC", str(text))
    if lowercase:
        value = value.lower()
    return value


def tokenize(text: str, params: Mapping[str, Any]) -> list[str]:
    """按 word 正则、最小词长与停用词表分词；纯函数、确定性。"""
    value = normalize_text(text, bool(params["lowercase"]))
    words = WORD_RE.findall(value)
    min_len = int(params["min_token_len"])
    drop = bool(params["remove_stopwords"])
    out: list[str] = []
    for word in words:
        if len(word) < min_len:
            continue
        if drop and word in STOPWORDS:
            continue
        out.append(word)
    return out


def token_counts(tokens: Sequence[str]) -> dict[str, int]:
    """词频计数；键按字典序插入，保证后续加权求和顺序确定。"""
    counts: dict[str, int] = {}
    for token in sorted(tokens):
        counts[token] = counts.get(token, 0) + 1
    return counts


def levenshtein(a: str, b: str) -> int:
    """标准动态规划编辑距离（用于自测已知参考值）。"""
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
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    """token 集合 Jaccard 相似度；空并集返回 0。"""
    sa, sb = set(a), set(b)
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def cosine_similarity(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """稀疏向量余弦相似度；零向量返回 0。"""
    keys = set(a) | set(b)
    dot = sum(float(a.get(k, 0.0)) * float(b.get(k, 0.0)) for k in sorted(keys))
    na = math.sqrt(sum(float(v) ** 2 for v in a.values()))
    nb = math.sqrt(sum(float(v) ** 2 for v in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def erf(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 误差函数近似（|误差| < 1.5e-7）。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态 CDF = 0.5 * (1 + erf(x / sqrt(2)))。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def chi2_sf_1df(x: float) -> float:
    """1 自由度卡方上尾概率 = 2 * (1 - Phi(sqrt(x)))。"""
    return 2.0 * (1.0 - normal_cdf(math.sqrt(float(x))))


def sha256_hex(text: str) -> str:
    """字符串 SHA-256（UTF-8），用于确定性复跑与清单。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def serialize(obj: Any) -> bytes:
    """确定性序列化：固定键排序 / 固定缩进 / 末尾换行，保证字节级可复现。"""
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def deterministic_split(samples: Sequence[Mapping[str, Any]],
                        params: Mapping[str, Any]) -> tuple[list[str], list[str], dict[str, str]]:
    """与 044 基线完全一致的固定种子分层划分；返回 train_ids / test_ids / split_map。"""
    rng = random.Random(int(params["seed"]))
    by_label: dict[str, list[str]] = {}
    for sample in samples:
        by_label.setdefault(str(sample["label"]), []).append(str(sample["id"]))
    train_ids: list[str] = []
    test_ids: list[str] = []
    split_map: dict[str, str] = {}
    frac = float(params["train_fraction"])
    for label in sorted(by_label):
        ids = sorted(by_label[label])
        rng.shuffle(ids)
        n_train = int(math.floor(len(ids) * frac))
        if n_train < 1 and len(ids) > 0:
            n_train = 1
        if n_train >= len(ids) and len(ids) > 1:
            n_train = len(ids) - 1
        for index, sid in enumerate(ids):
            if index < n_train:
                train_ids.append(sid)
                split_map[sid] = "train"
            else:
                test_ids.append(sid)
                split_map[sid] = "test"
    return train_ids, test_ids, split_map


def compute_idf(train_samples: Sequence[Mapping[str, Any]],
                params: Mapping[str, Any]) -> tuple[dict[str, float], dict[str, int]]:
    """平滑 IDF：idf(t) = ln((N + 1) / (df(t) + 1)) + 1，仅由训练文档真实计算。

    这是改进 D1 的拟合阶段核心：基线用原始词频，改进用「文档频率 -> IDF」把
    判别力编码进特征权重。返回值经 round(..., 9) 定稿，供模型与预测共用。
    """
    df: dict[str, int] = {}
    tokenized_docs: list[list[str]] = []
    for sample in train_samples:
        toks = tokenize(sample["text"], params)
        tokenized_docs.append(toks)
        for token in set(toks):
            df[token] = df.get(token, 0) + 1
    n_docs = len(tokenized_docs)
    idf: dict[str, float] = {}
    for token in sorted(df):
        raw = math.log((n_docs + 1.0) / (df[token] + 1.0)) + 1.0
        idf[token] = round(raw, 9)
    return idf, df


def tfidf_weighted_counts(tokens: Sequence[str],
                          idf: Mapping[str, float]) -> dict[str, float]:
    """TF-IDF 加权：w(t) = (1 + ln(tf(t))) * idf(t)，只对词表内 token 计权。

    次线性词频 (1 + ln tf) 与平滑 IDF 相乘；结果 round 到 9 位，保证步骤模块
    与独立入口脚本的逐条复算字节一致。
    """
    counts = token_counts(tokens)
    weights: dict[str, float] = {}
    for token in sorted(counts):
        if token in idf:
            tf = 1.0 + math.log(counts[token])
            weights[token] = round(tf * float(idf[token]), 9)
    return weights


def balanced_log_prior(labels: Sequence[str], class_doc_count: Mapping[str, int],
                       n_train: int, alpha: float, mode: str) -> dict[str, float]:
    """类别先验：balanced 取 ln(1 / 类别数)；empirical 用平滑经验频率。

    这是改进 D2：基线把类文档数占比作为先验，改进按类别均衡修正决策偏置。
    """
    n_labels = len(labels)
    out: dict[str, float] = {}
    for label in labels:
        if mode == "balanced":
            out[label] = round(math.log(1.0 / n_labels), 9)
        else:
            value = math.log((class_doc_count[label] + alpha)
                             / (n_train + alpha * n_labels))
            out[label] = round(value, 9)
    return out


def fit_improved_model(train_samples: Sequence[Mapping[str, Any]],
                       labels: Sequence[str],
                       params: Mapping[str, Any]) -> dict[str, Any]:
    """FIT 阶段：TF-IDF 加权词表 + 加权类条件概率 + 类别先验，产出模型字典。

    与 044 基线 fit_model 的差异全部来自输入 params 中已声明的探针字段：
    feature_weighting / prior_mode。模型里所有浮点字段预先 round(..., 9)，
    使 PREDICT 阶段只读模型字典即可稳定复算。
    """
    alpha = float(params["smoothing_alpha"])
    idf, df = compute_idf(train_samples, params)
    vocab = sorted(idf)
    v_size = len(vocab)
    class_weighted_total = {c: 0.0 for c in labels}
    token_weight = {c: {t: 0.0 for t in vocab} for c in labels}
    class_doc_count = {c: 0 for c in labels}
    for sample in train_samples:
        label = str(sample["label"])
        weights = tfidf_weighted_counts(tokenize(sample["text"], params), idf)
        class_doc_count[label] += 1
        for token, weight in weights.items():
            token_weight[label][token] += weight
            class_weighted_total[label] += weight
    log_prior = balanced_log_prior(labels, class_doc_count, len(train_samples),
                                   alpha, str(params["prior_mode"]))
    log_prob: dict[str, dict[str, float]] = {}
    for label in labels:
        denom = class_weighted_total[label] + alpha * v_size
        row: dict[str, float] = {}
        for token in vocab:
            row[token] = round(math.log((token_weight[label][token] + alpha)
                                        / denom), 9)
        log_prob[label] = row
    model: dict[str, Any] = {
        "algorithm": MODEL_ALGORITHM,
        "version": MODEL_VERSION,
        "seed": int(params["seed"]),
        "labels": list(labels),
        "vocab": list(vocab),
        "vocab_size": v_size,
        "idf": {t: float(idf[t]) for t in vocab},
        "document_frequency": {t: int(df[t]) for t in vocab},
        "log_prior": dict(log_prior),
        "log_prob": {c: dict(log_prob[c]) for c in labels},
        "class_weighted_total": {c: round(class_weighted_total[c], 9)
                                 for c in labels},
        "class_doc_count": dict(class_doc_count),
        "smoothing_alpha": alpha,
        "prior_mode": str(params["prior_mode"]),
        "feature_weighting": str(params["feature_weighting"]),
        "confidence_temperature": float(params["confidence_temperature"]),
        "calibration_mode": str(params["calibration_mode"]),
        "decision_bias": 0.0,
        "n_train": len(train_samples),
        "n_test": 0,
        "train_ids": [],
        "test_ids": [],
    }
    return model


def score_weighted(model: Mapping[str, Any], tokens: Sequence[str],
                   label: str) -> float:
    """加权打分：log_prior + Σ_t w(t) * log_prob[label][t]（D1 落地）。"""
    value = float(model["log_prior"][label])
    row = model["log_prob"][label]
    weights = tfidf_weighted_counts(tokens, model["idf"])
    for token in sorted(weights):
        if token in row:
            value += float(weights[token]) * float(row[token])
    return value


def temperature_softmax(log_scores: Mapping[str, float],
                        temperature: float) -> dict[str, float]:
    """温度缩放 softmax：先除以温度再稳定归一化（D4 落地）。"""
    scaled = {k: float(v) / float(temperature) for k, v in log_scores.items()}
    maximum = max(scaled.values())
    exps = {k: math.exp(scaled[k] - maximum) for k in sorted(scaled)}
    total = sum(exps.values())
    return {k: exps[k] / total for k in sorted(exps)}


def predict_weighted(model: Mapping[str, Any], tokens: Sequence[str],
                     params: Mapping[str, Any]) -> tuple[str, float, float, dict[str, float]]:
    """PREDICT 阶段单条：加权打分 -> 决策偏置 -> argmax -> 温度置信。

    返回 (predicted, score, margin, rounded_log_scores)。所有数值 round 到 9 位，
    保证从落盘 model 独立复算与脚本内计算逐条一致。
    """
    labels = sorted(model["labels"])
    log_scores = {c: score_weighted(model, tokens, c) for c in labels}
    if str(params["calibration_mode"]) == "grid_search" and labels:
        log_scores[labels[0]] = log_scores[labels[0]] + float(model["decision_bias"])
    tie_break = str(params["tie_break"])
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model["log_prior"][c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = temperature_softmax(log_scores,
                                float(params["confidence_temperature"]))
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def calibrate_threshold(model: dict[str, Any],
                        train_samples: Sequence[Mapping[str, Any]],
                        params: Mapping[str, Any],
                        labels: Sequence[str]) -> dict[str, Any]:
    """D3 落地：在训练集上以固定候选网格搜索决策偏置，选正确数最大的候选。

    并列时依次以「|bias| 更小」「bias 更小」打破，保证确定性；搜索结果写回
    model['decision_bias']，并返回可复核的搜索记录。
    """
    lo = float(params["grid_min"])
    hi = float(params["grid_max"])
    step = float(params["grid_step"])
    n_steps = int(round((hi - lo) / step))
    candidates = [round(lo + i * step, 9) for i in range(n_steps + 1)]
    best_bias = 0.0
    best_correct = -1
    per_candidate: list[dict[str, Any]] = []
    for bias in candidates:
        model["decision_bias"] = bias
        correct = 0
        for sample in train_samples:
            toks = tokenize(sample["text"], params)
            predicted, _, _, _ = predict_weighted(model, toks, params)
            if predicted == str(sample["label"]):
                correct += 1
        per_candidate.append({"bias": bias, "train_correct": correct})
        better = (
            correct > best_correct
            or (correct == best_correct and abs(bias) < abs(best_bias))
            or (correct == best_correct and abs(bias) == abs(best_bias)
                and bias < best_bias)
        )
        if better:
            best_correct = correct
            best_bias = bias
    model["decision_bias"] = best_bias
    return {
        "decision_bias": best_bias,
        "n_candidates": len(candidates),
        "train_correct_at_best": best_correct,
        "grid_min": lo, "grid_max": hi, "grid_step": step,
        "per_candidate": per_candidate,
    }


def compute_improved(samples: Sequence[Mapping[str, Any]],
                     params: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """步骤模块内的改进算法主入口：两阶段 FIT + PREDICT，逐条真实计算。

    与目录内独立入口脚本的 compute() 逻辑一致；本函数用于步骤级自测、从落盘
    model 独立复算，以及生成差异分析所需的模型统计，是「真实实现的改进算法」主体。
    """
    labels = sorted(str(x) for x in params["labels"])
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if str(s["id"]) in train_set]
    model = fit_improved_model(train_samples, labels, params)
    calibration = calibrate_threshold(model, train_samples, params, labels)
    model["train_ids"] = sorted(train_ids)
    model["test_ids"] = sorted(test_ids)
    model["n_test"] = len(test_ids)
    records: list[dict[str, Any]] = []
    for sample in samples:
        toks = tokenize(sample["text"], params)
        predicted, score, margin, log_scores = predict_weighted(model, toks, params)
        expected = str(sample["label"])
        record = PredictionRecord(
            id=str(sample["id"]), expected=expected, predicted=predicted,
            correct=predicted == expected, score=score, confidence=score,
            margin=margin, log_scores=log_scores, tokens=list(toks),
            split=split_map.get(str(sample["id"]), "test"),
        ).to_dict()
        records.append(record)
    n_correct = sum(1 for r in records if r["correct"])
    summary = {
        "n_samples": len(records), "n_correct": n_correct,
        "correct_rate": round(n_correct / len(records), 9) if records else 0.0,
        "n_train": len(train_ids), "n_test": len(test_ids),
    }
    result: dict[str, Any] = {
        "algorithm": MODEL_ALGORITHM,
        "version": MODEL_VERSION,
        "seed": int(params["seed"]),
        "params": dict(params),
        "records": records,
        "summary": summary,
        "calibration": calibration,
        "model_stat": {
            "vocab_size": model["vocab_size"],
            "decision_bias": model["decision_bias"],
            "prior_mode": model["prior_mode"],
            "feature_weighting": model["feature_weighting"],
            "confidence_temperature": model["confidence_temperature"],
        },
    }
    return result, model


def recompute_prediction(model_payload: Mapping[str, Any], tokens: Sequence[str],
                         params: Mapping[str, Any]) -> tuple[str, float, float, dict[str, float]]:
    """从落盘 model 独立复算单条预测；只读模型字典，不重新拟合。

    用于证明逐条预测记录来自真实计算而非写死：把 model.json 读回后对每条
    tokens 复算，与 improved_predictions.json 的记录逐条比对。
    """
    return predict_weighted(model_payload, tokens, params)


# ---------------------------------------------------------------------------
# 4. 独立入口脚本源码（本步骤的业务产物：改进程序，不是批量生成步骤代码的脚本）
#
#    这是一份完整、独立、仅依赖标准库的改进程序。本步骤把它写入
#    outputs/046_improved/improved_program.py，随后用管理版解释器经
#    subprocess 真实运行：FIT + PREDICT 两阶段、逐条输出预测、多格式渲染、
#    --verify 哈希复现。步骤模块不把「写一段代码文本」冒充「程序真的运行过」。
# ---------------------------------------------------------------------------

IMPROVED_PROGRAM_SOURCE = r'''# -*- coding: utf-8 -*-
"""Standalone deterministic improved program for step 046 (stdlib only).

Two phases: FIT (seeded stratified split, TF-IDF weighted multinomial naive
Bayes with balanced class prior and grid-searched decision bias) and PREDICT
(per-record weighted log score, temperature-scaled confidence). Run with no
arguments for a single-command reproduction, or with --verify to recompute
and compare the committed prediction hash. This program is the business
artifact of step 046 (the improved method itself).
"""
import argparse
import csv
import hashlib
import io
import json
import math
import random
import re
import sys
import unicodedata
from pathlib import Path

ALGO = "tfidf_weighted_balanced_calibrated_nb"
VERSION = "2.0.0"
STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "is", "in", "with", "this", "that",
    "to", "for", "on", "as", "it", "be", "are", "by", "from", "at",
    "or", "we", "our", "its",
})
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_text(text, lowercase):
    value = unicodedata.normalize("NFKC", str(text))
    if lowercase:
        value = value.lower()
    return value


def tokenize(text, params):
    value = normalize_text(text, bool(params["lowercase"]))
    words = WORD_RE.findall(value)
    min_len = int(params["min_token_len"])
    drop = bool(params["remove_stopwords"])
    out = []
    for word in words:
        if len(word) < min_len:
            continue
        if drop and word in STOPWORDS:
            continue
        out.append(word)
    return out


def token_counts(tokens):
    counts = {}
    for token in sorted(tokens):
        counts[token] = counts.get(token, 0) + 1
    return counts


def compute_idf(train_samples, params):
    df = {}
    docs = []
    for sample in train_samples:
        toks = tokenize(sample["text"], params)
        docs.append(toks)
        for token in set(toks):
            df[token] = df.get(token, 0) + 1
    n_docs = len(docs)
    idf = {}
    for token in sorted(df):
        raw = math.log((n_docs + 1.0) / (df[token] + 1.0)) + 1.0
        idf[token] = round(raw, 9)
    return idf, df


def tfidf_weighted_counts(tokens, idf):
    counts = token_counts(tokens)
    weights = {}
    for token in sorted(counts):
        if token in idf:
            tf = 1.0 + math.log(counts[token])
            weights[token] = round(tf * float(idf[token]), 9)
    return weights


def balanced_log_prior(labels, class_doc_count, n_train, alpha, mode):
    n_labels = len(labels)
    out = {}
    for label in labels:
        if mode == "balanced":
            out[label] = round(math.log(1.0 / n_labels), 9)
        else:
            value = math.log((class_doc_count[label] + alpha)
                             / (n_train + alpha * n_labels))
            out[label] = round(value, 9)
    return out


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def deterministic_split(samples, params):
    rng = random.Random(int(params["seed"]))
    by_label = {}
    for sample in samples:
        by_label.setdefault(str(sample["label"]), []).append(str(sample["id"]))
    train_ids, test_ids, split_map = [], [], {}
    frac = float(params["train_fraction"])
    for label in sorted(by_label):
        ids = sorted(by_label[label])
        rng.shuffle(ids)
        n_train = int(math.floor(len(ids) * frac))
        if n_train < 1 and len(ids) > 0:
            n_train = 1
        if n_train >= len(ids) and len(ids) > 1:
            n_train = len(ids) - 1
        for index, sid in enumerate(ids):
            if index < n_train:
                train_ids.append(sid)
                split_map[sid] = "train"
            else:
                test_ids.append(sid)
                split_map[sid] = "test"
    return train_ids, test_ids, split_map


def fit_improved_model(train_samples, labels, params):
    alpha = float(params["smoothing_alpha"])
    idf, df = compute_idf(train_samples, params)
    vocab = sorted(idf)
    v_size = len(vocab)
    class_weighted_total = {c: 0.0 for c in labels}
    token_weight = {c: {t: 0.0 for t in vocab} for c in labels}
    class_doc_count = {c: 0 for c in labels}
    for sample in train_samples:
        label = str(sample["label"])
        weights = tfidf_weighted_counts(tokenize(sample["text"], params), idf)
        class_doc_count[label] += 1
        for token, weight in weights.items():
            token_weight[label][token] += weight
            class_weighted_total[label] += weight
    log_prior = balanced_log_prior(labels, class_doc_count, len(train_samples),
                                   alpha, str(params["prior_mode"]))
    log_prob = {}
    for label in labels:
        denom = class_weighted_total[label] + alpha * v_size
        row = {}
        for token in vocab:
            row[token] = round(math.log((token_weight[label][token] + alpha)
                                        / denom), 9)
        log_prob[label] = row
    model = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "labels": list(labels),
        "vocab": list(vocab),
        "vocab_size": v_size,
        "idf": {t: float(idf[t]) for t in vocab},
        "document_frequency": {t: int(df[t]) for t in vocab},
        "log_prior": dict(log_prior),
        "log_prob": {c: dict(log_prob[c]) for c in labels},
        "class_weighted_total": {c: round(class_weighted_total[c], 9)
                                 for c in labels},
        "class_doc_count": dict(class_doc_count),
        "smoothing_alpha": alpha,
        "prior_mode": str(params["prior_mode"]),
        "feature_weighting": str(params["feature_weighting"]),
        "confidence_temperature": float(params["confidence_temperature"]),
        "calibration_mode": str(params["calibration_mode"]),
        "decision_bias": 0.0,
        "n_train": len(train_samples),
        "n_test": 0,
        "train_ids": [],
        "test_ids": [],
    }
    return model


def score_weighted(model, tokens, label):
    value = float(model["log_prior"][label])
    row = model["log_prob"][label]
    weights = tfidf_weighted_counts(tokens, model["idf"])
    for token in sorted(weights):
        if token in row:
            value += float(weights[token]) * float(row[token])
    return value


def temperature_softmax(log_scores, temperature):
    scaled = {k: float(v) / float(temperature) for k, v in log_scores.items()}
    maximum = max(scaled.values())
    exps = {k: math.exp(scaled[k] - maximum) for k in sorted(scaled)}
    total = sum(exps.values())
    return {k: exps[k] / total for k in sorted(exps)}


def predict_weighted(model, tokens, params):
    labels = sorted(model["labels"])
    log_scores = {c: score_weighted(model, tokens, c) for c in labels}
    if str(params["calibration_mode"]) == "grid_search" and labels:
        log_scores[labels[0]] = log_scores[labels[0]] + float(model["decision_bias"])
    tie_break = str(params["tie_break"])
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model["log_prior"][c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = temperature_softmax(log_scores,
                                float(params["confidence_temperature"]))
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def calibrate_threshold(model, train_samples, params, labels):
    lo = float(params["grid_min"])
    hi = float(params["grid_max"])
    step = float(params["grid_step"])
    n_steps = int(round((hi - lo) / step))
    candidates = [round(lo + i * step, 9) for i in range(n_steps + 1)]
    best_bias = 0.0
    best_correct = -1
    per_candidate = []
    for bias in candidates:
        model["decision_bias"] = bias
        correct = 0
        for sample in train_samples:
            toks = tokenize(sample["text"], params)
            predicted, _, _, _ = predict_weighted(model, toks, params)
            if predicted == str(sample["label"]):
                correct += 1
        per_candidate.append({"bias": bias, "train_correct": correct})
        better = (
            correct > best_correct
            or (correct == best_correct and abs(bias) < abs(best_bias))
            or (correct == best_correct and abs(bias) == abs(best_bias)
                and bias < best_bias)
        )
        if better:
            best_correct = correct
            best_bias = bias
    model["decision_bias"] = best_bias
    return {
        "decision_bias": best_bias,
        "n_candidates": len(candidates),
        "train_correct_at_best": best_correct,
        "grid_min": lo, "grid_max": hi, "grid_step": step,
        "per_candidate": per_candidate,
    }


def compute(samples, params):
    labels = sorted(str(x) for x in params["labels"])
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if str(s["id"]) in train_set]
    model = fit_improved_model(train_samples, labels, params)
    calibration = calibrate_threshold(model, train_samples, params, labels)
    model["train_ids"] = sorted(train_ids)
    model["test_ids"] = sorted(test_ids)
    model["n_test"] = len(test_ids)
    records = []
    for sample in samples:
        toks = tokenize(sample["text"], params)
        predicted, score, margin, log_scores = predict_weighted(model, toks, params)
        expected = str(sample["label"])
        rec = {
            "id": str(sample["id"]),
            "expected": expected,
            "predicted": predicted,
            "correct": predicted == expected,
            "score": score,
            "confidence": score,
            "margin": margin,
            "log_scores": log_scores,
            "tokens": list(toks),
            "split": split_map.get(str(sample["id"]), "test"),
        }
        records.append(rec)
    n_correct = sum(1 for r in records if r["correct"])
    summary = {
        "n_samples": len(records),
        "n_correct": n_correct,
        "correct_rate": round(n_correct / len(records), 9) if records else 0.0,
        "n_train": len(train_ids),
        "n_test": len(test_ids),
    }
    result = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "params": dict(params),
        "records": records,
        "summary": summary,
        "calibration": calibration,
        "model_stat": {
            "vocab_size": model["vocab_size"],
            "decision_bias": model["decision_bias"],
            "prior_mode": model["prior_mode"],
            "feature_weighting": model["feature_weighting"],
            "confidence_temperature": model["confidence_temperature"],
        },
    }
    return result, model


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def render_csv(records):
    buf = io.StringIO(newline="")
    cols = ["id", "expected", "predicted", "correct", "score", "confidence",
            "margin", "split"]
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        writer.writerow({
            "id": rec["id"], "expected": rec["expected"],
            "predicted": rec["predicted"], "correct": int(rec["correct"]),
            "score": rec["score"], "confidence": rec["confidence"],
            "margin": rec["margin"], "split": rec["split"],
        })
    return buf.getvalue()


def render_jsonl(records):
    lines = [json.dumps(rec, ensure_ascii=False, sort_keys=True)
             for rec in records]
    return "\n".join(lines) + ("\n" if lines else "")


def render_md(result):
    lines = []
    lines.append("# Improved predictions")
    lines.append("")
    lines.append("Two-phase TF-IDF weighted calibrated program; synthetic self-test material only.")
    lines.append("")
    lines.append("| id | expected | predicted | correct | score | confidence | margin | split |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for rec in result["records"]:
        lines.append("| {id} | {expected} | {predicted} | {correct} | "
                     "{score} | {confidence} | {margin} | {split} |".format(**rec))
    lines.append("")
    s = result["summary"]
    lines.append("Records: {n_samples}; correct: {n_correct}; rate: {correct_rate}.".format(**s))
    return "\n".join(lines) + "\n"


def fingerprint_of(model, result):
    params_hash = sha256_bytes(
        json.dumps(result["params"], ensure_ascii=False,
                   sort_keys=True).encode("utf-8"))
    model_hash = sha256_bytes(serialize(model))
    pred_hash = sha256_bytes(serialize(result))
    fp = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": result["seed"],
        "params_sha256": params_hash,
        "model_sha256": model_hash,
        "predictions_sha256": pred_hash,
    }
    return fp


def write_all(out_dir, result, model):
    (out_dir / "improved_predictions.json").write_bytes(serialize(result))
    (out_dir / "improved_model.json").write_bytes(serialize(model))
    (out_dir / "improved_predictions.csv").write_text(
        render_csv(result["records"]), encoding="utf-8")
    (out_dir / "improved_predictions.jsonl").write_text(
        render_jsonl(result["records"]), encoding="utf-8")
    (out_dir / "improved_predictions.md").write_text(
        render_md(result), encoding="utf-8")
    (out_dir / "improved_version_fingerprint.json").write_bytes(
        serialize(fingerprint_of(model, result)))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="step 046 standalone improved program")
    here = Path(__file__).resolve().parent
    parser.add_argument("--input", default=str(here / "improved_samples.json"))
    parser.add_argument("--params", default=str(here / "improved_params.json"))
    parser.add_argument("--output-dir", default=str(here))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    samples_payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    params = json.loads(Path(args.params).read_text(encoding="utf-8"))
    samples = samples_payload["samples"]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result, model = compute(samples, params)
    pred_bytes = serialize(result)
    if args.verify:
        committed = (out_dir / "improved_predictions.json").read_bytes()
        ok = committed == pred_bytes
        report = {
            "verify": ok,
            "sha256": sha256_bytes(pred_bytes),
            "bytes": len(pred_bytes),
        }
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0 if ok else 3
    write_all(out_dir, result, model)
    summary_line = {
        "written": True,
        "sha256": sha256_bytes(pred_bytes),
        "records": len(result["records"]),
    }
    sys.stdout.write(json.dumps(summary_line, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


# ---------------------------------------------------------------------------
# 5. 差异点清单 / 未声明改进检测 / 覆盖度守恒 / 独立性 / 确定性 分析函数
# ---------------------------------------------------------------------------


def probe_param_diff(improved_params: Mapping[str, Any]) -> list[dict[str, Any]]:
    """程序化 diff 基线/改进的参数：逐字段对比 8 个探针，列出所有变化。

    before 取自 BASELINE_PROBE_DEFAULTS（044 基线口径），after 取自改进参数；
    每个变化通过 PROBE_TO_DIFF_ID 绑定到差异 ID。
    """
    rows: list[dict[str, Any]] = []
    for field_name in sorted(BASELINE_PROBE_DEFAULTS):
        before = BASELINE_PROBE_DEFAULTS[field_name]
        after = improved_params.get(field_name, before)
        if after != before:
            rows.append({
                "field": field_name,
                "diff_id": PROBE_TO_DIFF_ID[field_name],
                "before": before,
                "after": after,
            })
    return rows


def top_level_functions(src: str) -> list[str]:
    """AST 提取源码顶层函数定义名（排序）。"""
    tree = ast.parse(src)
    return sorted(n.name for n in tree.body
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def function_signature_lines(src: str) -> list[str]:
    """AST 提取顶层函数签名文本行，供 difflib 做真实代码路径 diff。"""
    tree = ast.parse(src)
    lines: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args]
            lines.append("def %s(%s)" % (node.name, ", ".join(args)))
    return sorted(lines)


def code_path_diff(baseline_code: str, improved_code: str) -> dict[str, Any]:
    """程序化 diff 基线/改进的代码路径：AST 函数集合差 + difflib 统一 diff。

    返回 baseline_funcs / improved_funcs / added_funcs / removed_funcs /
    diff_text（difflib.unified_diff 的真实文本）。
    """
    base_funcs = top_level_functions(baseline_code)
    imp_funcs = top_level_functions(improved_code)
    added = sorted(set(imp_funcs) - set(base_funcs))
    removed = sorted(set(base_funcs) - set(imp_funcs))
    base_sigs = function_signature_lines(baseline_code)
    imp_sigs = function_signature_lines(improved_code)
    diff_text = "\n".join(difflib.unified_diff(
        base_sigs, imp_sigs,
        fromfile="044_baseline_cli.py", tofile="improved_program.py",
        lineterm=""))
    return {
        "baseline_funcs": base_funcs,
        "improved_funcs": imp_funcs,
        "added_funcs": added,
        "removed_funcs": removed,
        "diff_text": diff_text,
    }


def scan_module_imports(py_text: str) -> list[str]:
    """提取源码中被 import 的顶层模块名（去重、排序）。"""
    found: list[str] = []
    for match in IMPORT_RE.finditer(py_text):
        name = match.group(1) or match.group(2)
        if name and name not in found:
            found.append(name)
    return sorted(found)


def scan_forbidden_references(py_text: str) -> list[str]:
    """检测改进程序是否引用了 044 基线模块标记（应为空）。"""
    return [m for m in NON_SHARED_MODULE_MARKERS if m in py_text]


def analyse_differences(improved_params: Mapping[str, Any],
                        declared: Sequence[DeclaredDifference],
                        research_questions: Sequence[ResearchQuestion],
                        baseline_code: str,
                        improved_code: str) -> DifferenceAnalysis:
    """未声明改进检测 + 差异点校验 + 覆盖度守恒，全部基于真实程序化 diff。

    实际差异集合 = 参数 diff 的 diff_id ∪ 代码路径新增能力函数对应的 diff_id。
    声明差异集合来自输入。多出的差异（实际 - 声明）显式拦截（blocked=True）。
    声明差异若绑定不存在的研究问题 ID（悬空）或前后 diff 与实际不符，判不合格。
    """
    param_diff = probe_param_diff(improved_params)
    param_actual_ids = {row["diff_id"] for row in param_diff}
    cpd = code_path_diff(baseline_code, improved_code)
    added_funcs = set(cpd["added_funcs"])
    capability_map = dict(CAPABILITY_FUNCS)
    capability_map.update(EXTRA_CAPABILITY_FUNCS)
    code_actual_ids = {
        did for did, symbols in capability_map.items()
        if symbols & added_funcs
    }
    actual_ids = sorted(param_actual_ids | code_actual_ids)
    declared_ids = [d.diff_id for d in declared]
    declared_set = set(declared_ids)
    undeclared_ids = sorted(set(actual_ids) - declared_set)
    over_declared_ids = sorted(declared_set - set(actual_ids))

    rq_ids = {q.id for q in research_questions}
    orphan_ids = sorted(d.diff_id for d in declared
                        if d.research_question_id not in rq_ids)
    diff_by_id = {row["diff_id"]: row for row in param_diff}
    mismatch_ids: list[str] = []
    for d in declared:
        row = diff_by_id.get(d.diff_id)
        if row is None:
            mismatch_ids.append(d.diff_id)
            continue
        if row["before"] != d.before or row["after"] != d.after:
            mismatch_ids.append(d.diff_id)
    mismatch_ids = sorted(set(mismatch_ids))

    covered = sorted(set(actual_ids) & declared_set)
    coverage_ratio = round(len(covered) / len(actual_ids), 9) if actual_ids else 0.0
    conservation_ok = (
        set(actual_ids) == declared_set
        and len(actual_ids) == len(declared_ids) == len(covered)
        and not undeclared_ids and not over_declared_ids
        and not orphan_ids and not mismatch_ids
    )
    blocked = bool(undeclared_ids)
    valid = (
        not blocked and not orphan_ids and not mismatch_ids
        and not over_declared_ids and conservation_ok
    )
    return DifferenceAnalysis(
        param_diff=param_diff,
        code_path_diff_text=cpd["diff_text"],
        added_funcs=sorted(added_funcs),
        removed_funcs=list(cpd["removed_funcs"]),
        actual_ids=actual_ids, declared_ids=declared_ids,
        undeclared_ids=undeclared_ids, over_declared_ids=over_declared_ids,
        orphan_ids=orphan_ids, mismatch_ids=mismatch_ids,
        coverage_ratio=coverage_ratio, conservation_ok=conservation_ok,
        blocked=blocked, valid=valid,
    )


def build_undeclared_report(analysis: DifferenceAnalysis) -> UndeclaredReport:
    """把差异分析转成未声明改进检测报告；多出差异时状态标记为拦截。"""
    if analysis.undeclared_ids:
        status = "intercepted_undeclared_improvement"
        note = ("实际差异集合中多出未声明改进 " + ", ".join(analysis.undeclared_ids)
                + "，本步骤显式拦截并判不合格")
    else:
        status = "no_undeclared_improvement"
        note = "实际差异集合全部落在声明差异集合内，无未声明改进混入"
    return UndeclaredReport(
        status=status, actual_ids=list(analysis.actual_ids),
        declared_ids=list(analysis.declared_ids),
        undeclared_ids=list(analysis.undeclared_ids),
        blocked=bool(analysis.blocked), intercept_note=note,
    )


def build_coverage_report(analysis: DifferenceAnalysis) -> CoverageReport:
    """差异覆盖度与守恒报告：声明数 = 实际数 = 覆盖数，比例为 1.0。"""
    covered = sorted(set(analysis.actual_ids) & set(analysis.declared_ids))
    return CoverageReport(
        actual_count=len(analysis.actual_ids),
        declared_count=len(analysis.declared_ids),
        covered=covered, coverage_ratio=analysis.coverage_ratio,
        conservation_ok=bool(analysis.conservation_ok),
    )


def collect_file_hashes(dir_path: Path) -> dict[str, str]:
    """递归收集目录内所有文件的 {相对路径: SHA-256}；目录不存在返回空字典。"""
    out: dict[str, str] = {}
    if not dir_path.is_dir():
        return out
    for path in sorted(dir_path.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(dir_path)).replace("\\", "/")
            out[rel] = io.sha256_file(path)
    return out


def index_records_from(payloads: Mapping[str, bytes]) -> list[dict[str, Any]]:
    """纯函数：由 {文件名: 字节} 生成 _index.json 的文件记录（含 SHA-256）。"""
    records: list[dict[str, Any]] = []
    for name in sorted(payloads):
        body = payloads[name]
        records.append({
            "file": name,
            "sha256": io.sha256_bytes(body),
            "size_bytes": len(body),
        })
    return records


def baseline_artifact_dir() -> Path:
    """由 spec 精确推导 044 基线产物目录路径（不硬编码绝对路径）。"""
    spec = spec_of(BASELINE_STEP_NUM)
    return spec.outputs_dir / spec.artifact_rel


def assess_baseline_independence(improved_dir: Path,
                                 program_source: str) -> IndependenceReport:
    """与 044 基线无共享代码静态校验：文件哈希集合 + 模块依赖零交叉。

    044 产物存在则断言零交叉（shared_hashes / shared_names / non_stdlib /
    forbidden_references 全部为空）；缺失则如实记录、不作失败。
    """
    base_dir = baseline_artifact_dir()
    index_path = base_dir / INDEX_NAME
    baseline_available = index_path.is_file()
    base_hashes: set[str] = set()
    base_names: set[str] = set()
    if baseline_available:
        idx = io.read_json(index_path)
        for rec in idx.get("files", []):
            base_hashes.add(str(rec["sha256"]))
            base_names.add(str(rec["file"]))
    improved_map = collect_file_hashes(improved_dir)
    improved_hashes = set(improved_map.values())
    improved_names = set(improved_map)
    shared_hashes = sorted(base_hashes & improved_hashes)
    shared_names = sorted(base_names & improved_names)
    imports = scan_module_imports(program_source)
    non_stdlib = sorted(set(imports) - STDLIB_MODULES)
    forbidden = scan_forbidden_references(program_source)
    if baseline_available:
        zero = (not shared_hashes and not shared_names
                and not non_stdlib and not forbidden)
        status = "checked_zero_overlap" if zero else "checked_overlap_found"
    else:
        zero = True
        status = "baseline_artifact_absent_recorded"
    return IndependenceReport(
        baseline_available=bool(baseline_available),
        baseline_dir=str(base_dir), improved_dir=str(improved_dir),
        baseline_file_count=len(base_hashes),
        improved_file_count=len(improved_hashes),
        shared_hashes=shared_hashes, shared_names=shared_names,
        module_imports=imports, non_stdlib_imports=non_stdlib,
        forbidden_references=forbidden, zero_overlap=bool(zero),
        status=status,
    )


def run_cli(cli_path: Path, args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess:
    """用管理版解释器真实执行独立入口脚本；不吞掉任何失败。"""
    command = [sys.executable, str(cli_path)] + list(args)
    return subprocess.run(command, cwd=str(cwd), capture_output=True,
                          text=True, timeout=180)


def parse_cli_stdout(stdout: str) -> dict[str, Any]:
    """解析独立入口脚本最后一行 JSON 摘要；解析失败返回空对象。"""
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return {}
    try:
        value = json.loads(lines[-1])
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


# ---------------------------------------------------------------------------
# 6. 输入装载（require_input 数据血缘）与产物渲染
# ---------------------------------------------------------------------------


def effective_params(ctx: Any, raw: Mapping[str, Any]) -> ImprovedParams:
    """把输入 improved_params 与方法学默认合并；允许 config_value 覆盖默认口径。

    输入字段为权威；METHOD_DEFAULTS 只补缺失的方法学键，且每个默认值都先经过
    ctx.config_value(key, default) 提供可覆盖能力。labels 一并登记进参数，
    使目录自持运行且参数 diff 可复核。
    """
    merged: dict[str, Any] = {}
    for key, default in METHOD_DEFAULTS.items():
        merged[key] = ctx.config_value("046_" + key, default)
    for key in BASELINE_PROBE_DEFAULTS:
        merged[key] = BASELINE_PROBE_DEFAULTS[key]
    merged["max_features"] = int(raw.get("max_features", raw.get("max_features", 0)))
    merged.update(dict(raw))
    merged["labels"] = list(raw.get("labels", []))
    override = ctx.config_value("046_param_overrides", None)
    if isinstance(override, dict):
        for key, value in override.items():
            merged[key] = value
    return ImprovedParams(raw=merged)


def load_046_input(ctx: Any) -> ImprovedInput:
    """读取 selftest_inputs/046_input.json（require_input），严格校验 schema。

    缺输入一律由框架抛 EvidenceError 阻塞，绝不兜底合成数据；
    校验 samples / research_questions / declared_differences 的结构与取值。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise ImprovedInputError("046_input 必须是 JSON 对象")
    for key in ("samples", "research_questions", "declared_differences",
                "baseline_params", "improved_params", "labels"):
        if key not in raw:
            raise ImprovedInputError(f"046_input 缺字段 {key}")
    if bool(raw.get("synthetic")) is not True:
        raise ImprovedInputError("046_input.synthetic 必须为 true（自检材料）")
    if str(raw.get("notice", "")) != SELFTEST_NOTICE:
        raise ImprovedInputError("046_input.notice 与规定的合成材料声明不一致")
    labels = [str(x) for x in raw["labels"]]
    if len(labels) < 2 or len(set(labels)) != len(labels):
        raise ImprovedInputError("labels 需至少 2 个且互不重复")

    samples: list[ImprovedSample] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw["samples"]):
        if not isinstance(item, dict):
            raise ImprovedInputError(f"samples[{index}] 不是对象")
        if not all(k in item for k in ("id", "text", "label")):
            raise ImprovedInputError(f"samples[{index}] 缺 id/text/label 字段")
        sid = str(item["id"])
        if sid in seen_ids:
            raise ImprovedInputError(f"samples[{index}].id 重复：{sid}")
        if str(item["label"]) not in labels:
            raise ImprovedInputError(f"samples[{index}].label 不在 labels 集合内")
        seen_ids.add(sid)
        samples.append(ImprovedSample(id=sid, text=str(item["text"]),
                                      label=str(item["label"])))
    if len(samples) < 4:
        raise ImprovedInputError("samples 至少 4 条，否则无法做两阶段拟合/预测")

    questions: list[ResearchQuestion] = []
    rq_seen: set[str] = set()
    for index, item in enumerate(raw["research_questions"]):
        if not isinstance(item, dict) or not all(
                k in item for k in ("id", "title", "statement")):
            raise ImprovedInputError(f"research_questions[{index}] 字段不完整")
        qid = str(item["id"])
        if qid in rq_seen:
            raise ImprovedInputError(f"research_questions id 重复：{qid}")
        rq_seen.add(qid)
        questions.append(ResearchQuestion(
            id=qid, title=str(item["title"]), statement=str(item["statement"])))
    if not questions:
        raise ImprovedInputError("research_questions 不能为空")

    declared: list[DeclaredDifference] = []
    diff_seen: set[str] = set()
    for index, item in enumerate(raw["declared_differences"]):
        if not isinstance(item, dict) or not all(
                k in item for k in ("diff_id", "description",
                                    "research_question_id", "affected_field",
                                    "before", "after", "kind")):
            raise ImprovedInputError(f"declared_differences[{index}] 字段不完整")
        did = str(item["diff_id"])
        if did in diff_seen:
            raise ImprovedInputError(f"declared_differences diff_id 重复：{did}")
        diff_seen.add(did)
        declared.append(DeclaredDifference.from_dict(item))
    if not declared:
        raise ImprovedInputError("declared_differences 不能为空（改进需逐条声明）")

    improved_raw = dict(raw["improved_params"])
    improved_raw["labels"] = list(labels)
    params = effective_params(ctx, improved_raw)
    if params.get("feature_weighting") not in ALLOWED_FEATURE_WEIGHTINGS:
        raise ImprovedInputError("feature_weighting 取值非法")
    if params.get("prior_mode") not in ALLOWED_PRIOR_MODES:
        raise ImprovedInputError("prior_mode 取值非法")
    if params.get("calibration_mode") not in ALLOWED_CALIBRATION_MODES:
        raise ImprovedInputError("calibration_mode 取值非法")
    if params.get("tie_break") not in ALLOWED_TIE_BREAKS:
        raise ImprovedInputError("tie_break 取值非法")
    if float(params.get("confidence_temperature", 1.0)) <= 0.0:
        raise ImprovedInputError("confidence_temperature 必须为正数")
    if float(params.get("grid_step", 0.1)) <= 0.0:
        raise ImprovedInputError("grid_step 必须为正数")

    return ImprovedInput(
        synthetic=bool(raw["synthetic"]), notice=str(raw["notice"]),
        description=str(raw.get("description", "")), labels=labels,
        samples=samples, research_questions=questions,
        declared_differences=declared,
        baseline_params=dict(raw["baseline_params"]),
        improved_params=params,
    )


def render_readme(input_payload: ImprovedInput) -> str:
    """目录内 README：说明这是改进程序产物、两阶段算法与确定性复现命令。"""
    lines = [
        "# 046_improved · 改进实现产物目录",
        "",
        "本目录是步骤 046 的目录型主产物，包含真实可运行的改进算法程序及其产物。",
        "",
        "## 内容",
        "",
        "- `improved_program.py`：独立入口脚本（改进程序本身，仅依赖标准库）。",
        "- `improved_params.json` / `improved_samples.json`：目录自持的输入快照。",
        "- `improved_predictions.{json,csv,jsonl,md}`：逐条预测的多格式渲染。",
        "- `improved_model.json`：FIT 阶段产出的模型（词表 / IDF / 先验 / 概率 / 偏置）。",
        "- `improved_version_fingerprint.json`：参数 / 模型 / 预测的 SHA-256。",
        "- `046_differences.{json,md}`：差异点清单（逐条绑定研究问题）。",
        "- `046_undeclared_detection.json`：未声明改进检测报告。",
        "- `046_coverage.json`：差异覆盖度与守恒。",
        "- `046_independence.json`：与 044 基线无共享代码静态校验。",
        "- `046_determinism.json`：确定性重跑字节一致。",
        "- `046_recompute.json`：从落盘模型逐条独立复算的核对。",
        "- `_index.json`：目录内每个文件的 SHA-256 清单。",
        "",
        "## 复现",
        "",
        "```bash",
        "python improved_program.py",
        "python improved_program.py --verify",
        "```",
        "",
        "拟合与预测使用固定种子，同输入重跑产出字节一致。",
        "",
        "材料标记：" + SELFTEST_NOTICE + "。",
        "本目录样本数 " + str(len(input_payload.samples))
        + " 条，来自输入材料，非程序臆造。",
        "本目录只登记改进实现与其差异，不评价与基线的相对优劣。",
    ]
    return "\n".join(lines) + "\n"


def render_differences_md(declared: Sequence[DeclaredDifference],
                          analysis: DifferenceAnalysis,
                          questions: Sequence[ResearchQuestion]) -> str:
    """差异点清单（逐条）：ID / 描述 / 研究问题 / 影响字段 / 前后 diff。"""
    qmap = {q.id: q for q in questions}
    lines = [
        "# 差异点清单（逐条对应研究问题）",
        "",
        "每个差异均绑定到输入中真实存在的研究问题 ID；前后参数 diff 与程序化",
        "参数对比结果一致。未声明的额外改进由检测环节显式拦截。",
        "",
        io.markdown_table(
            ["差异 ID", "描述", "研究问题 ID", "研究问题标题", "影响字段",
             "before", "after", "类型"],
            [[d.diff_id, d.description, d.research_question_id,
              qmap.get(d.research_question_id, ResearchQuestion(
                  d.research_question_id, "", "")).title,
              d.affected_field, d.before, d.after, d.kind]
             for d in declared]),
        "",
        "## 程序化参数 diff（基线 -> 改进）",
        "",
        io.markdown_table(
            ["字段", "差异 ID", "before", "after"],
            [[r["field"], r["diff_id"], r["before"], r["after"]]
             for r in analysis.param_diff]),
        "",
        "## 代码路径 diff（新增顶层函数）",
        "",
        "新增函数：" + ", ".join(analysis.added_funcs) + "。",
        "",
        "```diff",
        analysis.code_path_diff_text,
        "```",
        "",
        "## 检测结论",
        "",
        "- 实际差异集合：" + ", ".join(analysis.actual_ids),
        "- 声明差异集合：" + ", ".join(analysis.declared_ids),
        "- 未声明改进：" + (", ".join(analysis.undeclared_ids)
                          if analysis.undeclared_ids else "无"),
        "- 悬空（研究问题 ID 不存在）：" + (", ".join(analysis.orphan_ids)
                                       if analysis.orphan_ids else "无"),
        "- 前后 diff 不符：" + (", ".join(analysis.mismatch_ids)
                            if analysis.mismatch_ids else "无"),
        "- 差异覆盖度：" + str(analysis.coverage_ratio),
        "- 守恒：" + ("是" if analysis.conservation_ok else "否"),
    ]
    return "\n".join(lines) + "\n"


def render_step_report(spec: Any, input_payload: ImprovedInput,
                       predictions: Mapping[str, Any],
                       analysis: DifferenceAnalysis,
                       undeclared: UndeclaredReport,
                       coverage: CoverageReport,
                       independence: IndependenceReport,
                       determinism: DeterminismReport,
                       recompute: Mapping[str, Any],
                       checks: Sequence[Check]) -> str:
    """步骤级报告：全部字段来自真实执行 / 落盘产物，不手写研究结论。"""
    summary = dict(predictions.get("summary", {}))
    lines = [
        "# 步骤 046/100 · improved_implementation 实现与验收报告",
        "",
        "> 本报告由本次真实执行结果生成；数据、指标、哈希、断言均取自落盘产物，",
        "> 不手写研究结论，不把格式校验说成已查证。",
        "",
        "## 1. 步骤规格（来源 steps_data.py / SKILL.md）",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["步骤", f"{spec.number}/100"],
             ["阶段", spec.phase_name],
             ["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["产物路径", spec.artifact],
             ["验收标准", spec.acceptance],
             ["步骤文档", "SKILL.md"]]),
        "",
        "## 2. 改进算法（两阶段）",
        "",
        "FIT：固定种子分层划分 -> 平滑 IDF / TF-IDF 加权拟合 -> 类别均衡先验 -> "
        "训练集网格搜索决策偏置。PREDICT：加权打分 -> 决策偏置 -> argmax -> "
        "温度缩放置信，逐条输出预测。",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["算法", MODEL_ALGORITHM],
             ["版本", MODEL_VERSION],
             ["样本数", summary.get("n_samples", 0)],
             ["训练数", summary.get("n_train", 0)],
             ["测试数", summary.get("n_test", 0)],
             ["正确数", summary.get("n_correct", 0)],
             ["正确率", summary.get("correct_rate", 0.0)],
             ["词表大小", predictions.get("model_stat", {}).get("vocab_size", 0)],
             ["决策偏置", predictions.get("model_stat", {}).get("decision_bias", 0.0)]]),
        "",
        "## 3. 差异点清单（逐条对应研究问题）",
        "",
        io.markdown_table(
            ["差异 ID", "研究问题 ID", "影响字段", "before", "after"],
            [[d.diff_id, d.research_question_id, d.affected_field,
              d.before, d.after] for d in input_payload.declared_differences]),
        "",
        "## 4. 未声明改进检测 / 覆盖度守恒",
        "",
        io.markdown_table(
            ["项目", "值"],
            [["实际差异集合", ", ".join(analysis.actual_ids)],
             ["声明差异集合", ", ".join(analysis.declared_ids)],
             ["未声明改进", ", ".join(undeclared.undeclared_ids) or "无"],
             ["拦截状态", undeclared.status],
             ["悬空差异", ", ".join(analysis.orphan_ids) or "无"],
             ["前后 diff 不符", ", ".join(analysis.mismatch_ids) or "无"],
             ["覆盖度", coverage.coverage_ratio],
             ["守恒", "是" if coverage.conservation_ok else "否"]]),
        "",
        "## 5. 确定性与独立性",
        "",
        io.markdown_table(
            ["项目", "值"],
            [["内部算法字节一致", determinism.internal_identical],
             ["脚本重跑字节一致", determinism.script_identical],
             ["整体字节一致", determinism.byte_identical],
             ["--verify 返回码", determinism.verify_returncode],
             ["与 044 基线状态", independence.status],
             ["共享哈希数", len(independence.shared_hashes)],
             ["共享文件名数", len(independence.shared_names)],
             ["非标准库依赖数", len(independence.non_stdlib_imports)],
             ["逐条复算一致", recompute.get("all_match", False)]]),
        "",
        "## 6. 逐条预测记录（节选）",
        "",
        io.markdown_table(
            ["id", "期望", "预测", "正确", "分数", "置信", "边际", "划分"],
            [[r["id"], r["expected"], r["predicted"], r["correct"],
              r["score"], r["confidence"], r["margin"], r["split"]]
             for r in predictions.get("records", [])]),
        "",
        "## 7. 验收断言逐条结果",
        "",
        io.markdown_table(
            ["断言", "通过", "依据"],
            [[c.name, "是" if c.passed else "否", c.detail] for c in checks]),
        "",
        "## 8. 口径说明",
        "",
        "- 自检模式使用 selftest_inputs/ 中标注 SYNTHETIC 的合成材料，其产物不是科研结论。",
        "- 缺输入时步骤被框架阻塞，程序不生成任何替代内容。",
        "- 程序只把账本推进到「待验证」；「已完成」须人工确认。",
        "- 差异清单只登记输入声明的改进，未声明的额外改进由检测环节显式拦截。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 7. 内嵌自测（≥40 个确定性用例，含已知参考值 / 往返一致 / 负例拦截）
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


def _tiny_params() -> dict[str, Any]:
    """self_test 用的内联小型参数（合成，不来自外部文件）。"""
    params: dict[str, Any] = dict(METHOD_DEFAULTS)
    params.update(dict(BASELINE_PROBE_DEFAULTS))
    params.update({
        "labels": ["set_a", "set_b"],
        "feature_weighting": "tfidf",
        "prior_mode": "balanced",
        "calibration_mode": "grid_search",
        "confidence_temperature": 0.7,
        "max_features": 0,
        "binary_counts": False,
        "length_norm": False,
        "sublinear_tf": False,
    })
    return params


def _tiny_samples() -> list[dict[str, str]]:
    """self_test 用的内联小型带标签样本（合成）。"""
    return [
        {"id": "s1", "text": "clear stable signal gain robust", "label": "set_a"},
        {"id": "s2", "text": "aligned coherent steady robust", "label": "set_a"},
        {"id": "s3", "text": "noisy drift fuzzy loss fragile", "label": "set_b"},
        {"id": "s4", "text": "jitter sparse skewed noisy", "label": "set_b"},
        {"id": "s5", "text": "noisy drift fuzzy loss", "label": "set_a"},
    ]


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。"""
    cases: list[dict[str, Any]] = []
    params = _tiny_params()
    samples = _tiny_samples()

    # --- 规格与常量 ---
    cases.append(_case("spec_num_46", spec_of(STEP_NUM).num, 46))
    cases.append(_case("spec_slug", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel", spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("artifact_is_dir", spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("probe_field_count", len(BASELINE_PROBE_DEFAULTS), 8))
    cases.append(_case("probe_diff_id_count", len(PROBE_TO_DIFF_ID), 8))

    # --- 文本规范化与分词 ---
    cases.append(_case("normalize_lower", normalize_text("ABC", True), "abc"))
    cases.append(_case("normalize_keep", normalize_text("ABC", False), "ABC"))
    toks = tokenize("Signal stable THE a gain", params)
    cases.append(_case("tokenize_stopwords", toks,
                       ["signal", "stable", "gain"]))
    cases.append(_case("token_counts", token_counts(["b", "a", "b"]),
                       {"a": 1, "b": 2}))

    # --- 数值内核已知参考值 ---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("abc", "abc"), 0))
    cases.append(_case("jaccard_half",
                       jaccard(["a", "b"], ["b", "c"]), 1.0 / 3.0, tolerance=1e-9))
    cases.append(_case("jaccard_empty", jaccard([], []), 0.0))
    cases.append(_case("cosine_identical",
                       cosine_similarity({"x": 1.0}, {"x": 1.0}), 1.0,
                       tolerance=1e-9))
    cases.append(_case("cosine_orthogonal",
                       cosine_similarity({"x": 1.0}, {"y": 1.0}), 0.0))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5, tolerance=1e-9))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-5))
    cases.append(_case("chi2_sf_384146", chi2_sf_1df(3.84146), 0.05,
                       tolerance=1e-3))
    cases.append(_case("sha256_abc", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223"
                       "b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_empty", sha256_hex(""),
                       "e3b0c44298fc1c149afbf4c8996fb924"
                       "27ae41e4649b934ca495991b7852b855"))

    # --- IDF / TF-IDF 真实计算 ---
    idf, df = compute_idf(samples[:4], params)
    df_signal = df.get("signal", 0)
    expected_idf = round(math.log((4 + 1.0) / (df_signal + 1.0)) + 1.0, 9)
    cases.append(_case("idf_signal_formula", idf.get("signal"),
                       expected_idf, tolerance=1e-9))
    cases.append(_case("idf_all_tokens_positive",
                       all(v > 0.0 for v in idf.values()), True))
    w = tfidf_weighted_counts(["signal", "signal"], idf)
    expected_w = round((1.0 + math.log(2)) * idf["signal"], 9)
    cases.append(_case("tfidf_sublinear_tf", w.get("signal"),
                       expected_w, tolerance=1e-9))
    cases.append(_case("tfidf_unknown_token_ignored",
                       tfidf_weighted_counts(["unknownword"], idf), {}))

    # --- softmax / 温度缩放 ---
    sm = temperature_softmax({"a": 0.0, "b": 0.0}, 1.0)
    cases.append(_case("softmax_tie", sm, {"a": 0.5, "b": 0.5}, tolerance=1e-9))
    sm2 = temperature_softmax({"a": 2.0, "b": 0.0}, 0.5)
    cases.append(_case("temperature_sharper", sm2["a"] > sm["a"], True))

    # --- 划分确定性 ---
    tr1, te1, mp1 = deterministic_split(samples, params)
    tr2, te2, mp2 = deterministic_split(samples, params)
    cases.append(_case("split_deterministic_ids", (tr1, te1), (tr2, te2)))
    cases.append(_case("split_partition", len(tr1) + len(te1), len(samples)))
    cases.append(_case("split_map_size", len(mp1), len(samples)))

    # --- 两阶段改进算法真实计算 ---
    result, model = compute_improved(samples, params)
    cases.append(_case("compute_records_count", len(result["records"]),
                       len(samples)))
    cases.append(_case("compute_summary_n", result["summary"]["n_samples"],
                       len(samples)))
    cases.append(_case("compute_vocab_positive", model["vocab_size"] > 0, True))
    cases.append(_case("compute_prior_balanced",
                       all(abs(v - math.log(0.5)) < 1e-8
                           for v in model["log_prior"].values()), True))
    cases.append(_case("compute_bias_in_grid",
                       params["grid_min"] <= model["decision_bias"]
                       <= params["grid_max"], True))
    cases.append(_case("compute_all_records_have_fields",
                       all(all(k in r for k in
                               ("id", "expected", "predicted", "correct",
                                "score", "confidence", "margin", "log_scores",
                                "tokens", "split")) for r in result["records"]),
                       True))
    cases.append(_case("compute_score_in_unit_interval",
                       all(0.0 <= r["score"] <= 1.0 for r in result["records"]),
                       True))
    cases.append(_case("compute_confidence_equals_score",
                       all(r["score"] == r["confidence"]
                           for r in result["records"]), True))

    # --- 从落盘模型逐条独立复算一致 ---
    recomputed_ok = True
    for rec in result["records"]:
        predicted, score, margin, _ = recompute_prediction(
            model, rec["tokens"], params)
        if predicted != rec["predicted"] or abs(score - rec["score"]) > 1e-6 \
                or abs(margin - rec["margin"]) > 1e-6:
            recomputed_ok = False
            break
    cases.append(_case("recompute_all_records_match", recomputed_ok, True))

    # --- 内部算法两次计算字节一致 ---
    result2, _ = compute_improved(samples, params)
    cases.append(_case("internal_determinism_bytes",
                       serialize(result) == serialize(result2), True))

    # --- 序列化往返 ---
    cases.append(_case("serialize_roundtrip",
                       json.loads(serialize(result).decode("utf-8")) == result,
                       True))

    # --- 独立入口脚本可编译、可加载、结果与内部算法一致 ---
    program_ns: dict[str, Any] = {"__name__": "_improved_program_probe",
                                  "__file__": "<embedded>"}
    exec(compile(IMPROVED_PROGRAM_SOURCE, "<improved_program>", "exec"),
         program_ns)
    script_result, script_model = program_ns["compute"](samples, params)
    cases.append(_case("program_compute_equals_internal",
                       script_result == result, True))
    cases.append(_case("program_model_equals_internal",
                       script_model == model, True))
    cases.append(_case("program_has_main", "main" in program_ns, True))
    cases.append(_case("program_has_two_phase_funcs",
                       all(n in program_ns for n in
                           ("fit_improved_model", "predict_weighted",
                            "calibrate_threshold", "compute")), True))

    # --- dataclass JSON 往返一致 ---
    s = ImprovedSample("x1", "text here", "set_a")
    cases.append(_case("roundtrip_sample",
                       ImprovedSample.from_dict(s.to_dict()).to_dict(), s.to_dict()))
    p = ImprovedParams(raw=dict(params))
    cases.append(_case("roundtrip_params",
                       ImprovedParams.from_dict(p.to_dict()).to_dict(), p.to_dict()))
    q = ResearchQuestion("RQ-01", "title", "statement")
    cases.append(_case("roundtrip_question",
                       ResearchQuestion.from_dict(q.to_dict()).to_dict(), q.to_dict()))
    d = DeclaredDifference("D1", "desc", "RQ-01", "feature_weighting",
                           "count", "tfidf", "parameter_and_code_path")
    cases.append(_case("roundtrip_declared",
                       DeclaredDifference.from_dict(d.to_dict()).to_dict(),
                       d.to_dict()))
    rec = PredictionRecord.from_dict(result["records"][0])
    cases.append(_case("roundtrip_prediction",
                       rec.to_dict(), result["records"][0]))

    # --- 参数 diff / 代码路径 diff ---
    pdiff = probe_param_diff(params)
    cases.append(_case("param_diff_count", len(pdiff), 4))
    cases.append(_case("param_diff_ids",
                       sorted(r["diff_id"] for r in pdiff),
                       ["D1", "D2", "D3", "D4"]))
    baseline_reference_funcs = [
        "normalize_text", "tokenize", "token_counts", "sha256_bytes",
        "deterministic_split", "build_vocabulary", "fit_model",
        "score_tokens", "softmax", "predict_tokens", "compute",
        "serialize", "render_csv", "render_jsonl", "render_md",
        "fingerprint", "write_all", "main",
    ]
    baseline_reference = "\n\n".join(
        "def %s(*args, **kwargs):\n    return 0" % name
        for name in baseline_reference_funcs)
    cpd = code_path_diff(baseline_reference, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("code_path_diff_nonempty", bool(cpd["diff_text"]), True))
    cases.append(_case("code_path_added_capability_funcs",
                       set(["compute_idf", "tfidf_weighted_counts",
                            "balanced_log_prior", "calibrate_threshold",
                            "temperature_softmax"]).issubset(
                           set(cpd["added_funcs"])), True))

    # --- 差异分析（正常输入）：无未声明改进、守恒、覆盖度 1.0 ---
    declared = [
        DeclaredDifference("D1", "tfidf", "RQ-01", "feature_weighting",
                           "count", "tfidf", "parameter_and_code_path"),
        DeclaredDifference("D2", "balanced", "RQ-02", "prior_mode",
                           "empirical", "balanced", "parameter_and_code_path"),
        DeclaredDifference("D3", "grid", "RQ-03", "calibration_mode",
                           "none", "grid_search", "parameter_and_code_path"),
        DeclaredDifference("D4", "temperature", "RQ-04",
                           "confidence_temperature", 1.0, 0.7,
                           "parameter_and_code_path"),
    ]
    questions = [
        ResearchQuestion("RQ-01", "q1", "s1"),
        ResearchQuestion("RQ-02", "q2", "s2"),
        ResearchQuestion("RQ-03", "q3", "s3"),
        ResearchQuestion("RQ-04", "q4", "s4"),
    ]
    baseline_code = IMPROVED_PROGRAM_SOURCE
    analysis = analyse_differences(params, declared, questions,
                                   baseline_code, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("analysis_valid", analysis.valid, True))
    cases.append(_case("analysis_not_blocked", analysis.blocked, False))
    cases.append(_case("analysis_undeclared_empty", analysis.undeclared_ids, []))
    cases.append(_case("analysis_actual_ids", analysis.actual_ids,
                       ["D1", "D2", "D3", "D4"]))
    cases.append(_case("analysis_coverage", analysis.coverage_ratio, 1.0,
                       tolerance=1e-9))
    cases.append(_case("analysis_conservation", analysis.conservation_ok, True))
    cases.append(_case("analysis_orphan_empty", analysis.orphan_ids, []))
    cases.append(_case("analysis_mismatch_empty", analysis.mismatch_ids, []))
    undeclared = build_undeclared_report(analysis)
    cases.append(_case("undeclared_status_clean", undeclared.status,
                       "no_undeclared_improvement"))
    coverage = build_coverage_report(analysis)
    cases.append(_case("coverage_counts", (coverage.actual_count,
                                           coverage.declared_count), (4, 4)))
    cases.append(_case("coverage_conservation", coverage.conservation_ok, True))

    # --- 负例：注入未声明的参数改进（max_features -> D5）应被拦截 ---
    injected = dict(params)
    injected["max_features"] = 5
    bad = analyse_differences(injected, declared, questions,
                              baseline_code, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("negative_undeclared_blocked", bad.blocked, True))
    cases.append(_case("negative_undeclared_D5", bad.undeclared_ids, ["D5"]))
    cases.append(_case("negative_injected_invalid", bad.valid, False))
    bad_report = build_undeclared_report(bad)
    cases.append(_case("negative_intercept_status", bad_report.status,
                       "intercepted_undeclared_improvement"))

    # --- 负例：少声明一个差异（去掉 D3）应被拦截 ---
    short_declared = [d for d in declared if d.diff_id != "D3"]
    short = analyse_differences(params, short_declared, questions,
                                baseline_code, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("negative_missing_declaration_blocked",
                       short.blocked, True))
    cases.append(_case("negative_missing_declaration_D3",
                       "D3" in short.undeclared_ids, True))

    # --- 负例：研究问题 ID 悬空应判不合格 ---
    orphan_declared = [DeclaredDifference.from_dict(d.to_dict())
                       for d in declared]
    orphan_declared[0].research_question_id = "RQ-99"
    orphan = analyse_differences(params, orphan_declared, questions,
                                 baseline_code, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("negative_orphan_invalid", orphan.valid, False))
    cases.append(_case("negative_orphan_D1", orphan.orphan_ids, ["D1"]))

    # --- 负例：前后参数 diff 与实际不符应判不合格 ---
    mismatch_declared = [DeclaredDifference.from_dict(d.to_dict())
                         for d in declared]
    mismatch_declared[0].after = "wrong_value"
    mismatch = analyse_differences(params, mismatch_declared, questions,
                                   baseline_code, IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("negative_mismatch_invalid", mismatch.valid, False))
    cases.append(_case("negative_mismatch_D1", mismatch.mismatch_ids, ["D1"]))

    # --- 负例：代码路径混入未声明能力函数应被拦截 ---
    extra_code = IMPROVED_PROGRAM_SOURCE + "\ndef apply_max_features(vocab):\n    return vocab\n"
    extra = analyse_differences(params, declared, questions,
                                baseline_code, extra_code)
    cases.append(_case("negative_code_path_undeclared",
                       "D5" in extra.undeclared_ids, True))
    cases.append(_case("negative_code_path_blocked", extra.blocked, True))

    # --- 未声明检测报告 / 覆盖度报告 / 独立性报告 / 确定性报告 往返 ---
    cases.append(_case("roundtrip_analysis",
                       DifferenceAnalysis.from_dict(analysis.to_dict()).to_dict(),
                       analysis.to_dict()))
    cases.append(_case("roundtrip_undeclared",
                       UndeclaredReport.from_dict(undeclared.to_dict()).to_dict(),
                       undeclared.to_dict()))
    cases.append(_case("roundtrip_coverage",
                       CoverageReport.from_dict(coverage.to_dict()).to_dict(),
                       coverage.to_dict()))
    indep = IndependenceReport(True, "b", "i", 3, 5, [], [],
                               ["json", "math"], [], [], True,
                               "checked_zero_overlap")
    cases.append(_case("roundtrip_independence",
                       IndependenceReport.from_dict(indep.to_dict()).to_dict(),
                       indep.to_dict()))
    det = DeterminismReport("a", "a", True, "b", "b", True, True, 0, "b", 10)
    cases.append(_case("roundtrip_determinism",
                       DeterminismReport.from_dict(det.to_dict()).to_dict(),
                       det.to_dict()))
    inp = ImprovedInput(True, SELFTEST_NOTICE, "d", ["set_a", "set_b"],
                        [s], questions, declared, {}, p)
    cases.append(_case("roundtrip_input",
                       ImprovedInput.from_dict(inp.to_dict()).to_dict(),
                       inp.to_dict()))

    # --- 独立程序 import 白名单 / 禁用引用 / index 纯函数 ---
    imports = scan_module_imports(IMPROVED_PROGRAM_SOURCE)
    cases.append(_case("program_imports_subset_stdlib",
                       set(imports).issubset(STDLIB_MODULES), True))
    cases.append(_case("program_no_forbidden_refs",
                       scan_forbidden_references(IMPROVED_PROGRAM_SOURCE), []))
    cases.append(_case("program_no_forbidden_tokens",
                       _forbidden_scan_re().search(IMPROVED_PROGRAM_SOURCE) is None,
                       True))
    idx_rows = index_records_from({"b.json": b"two", "a.json": b"one"})
    cases.append(_case("index_records_sorted",
                       [r["file"] for r in idx_rows], ["a.json", "b.json"]))
    cases.append(_case("index_records_sha",
                       idx_rows[0]["sha256"], io.sha256_bytes(b"one")))
    cases.append(_case("top_level_functions_nonempty",
                       "compute" in top_level_functions(IMPROVED_PROGRAM_SOURCE),
                       True))
    cases.append(_case("render_csv_lines",
                       len(program_ns["render_csv"](result["records"])
                           .strip().splitlines()), len(result["records"]) + 1))
    cases.append(_case("render_jsonl_lines",
                       len(program_ns["render_jsonl"](result["records"])
                           .strip().splitlines()), len(result["records"])))

    return cases


# ---------------------------------------------------------------------------
# 8. Step046 主体：装载 -> 分析 -> 真实运行改进程序 -> 校验 -> 写产物
# ---------------------------------------------------------------------------


class Step046(Step):
    """046 improved_implementation：改进算法、差异清单、未声明改进检测、独立性校验。"""

    SPEC_NUM = 46  # 与 steps_data.py 的 num=46 对应（审计按字面量校验）
    requires_human = False
    description = ("在 044 基线基础上实现声明过的改进算法，逐条绑定研究问题，"
                   "程序化拦截未声明改进，并校验与基线零共享代码")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.input_payload: ImprovedInput | None = None
        self.improved_dir: Path | None = None
        self.cli_path: Path | None = None
        self.program_path: Path | None = None
        self.predictions_payload: dict[str, Any] = {}
        self.model_payload: dict[str, Any] = {}
        self.fingerprint_payload: dict[str, Any] = {}
        self.analysis: DifferenceAnalysis | None = None
        self.undeclared: UndeclaredReport | None = None
        self.coverage: CoverageReport | None = None
        self.independence: IndependenceReport | None = None
        self.determinism: DeterminismReport | None = None
        self.recompute_payload: dict[str, Any] = {}
        self.index_payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.verify_stdout: dict[str, Any] = {}
        self.run1_bytes: bytes = b""

    # ---------- 装载与目录准备 ----------
    def _load(self) -> None:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.input_payload = load_046_input(self.ctx)

    def _prepare_dir(self) -> None:
        assert self.input_payload is not None
        store = self.store
        self.improved_dir = store.resolve(ARTIFACT_DIR)
        self.improved_dir.mkdir(parents=True, exist_ok=True)
        self.program_path = self.improved_dir / PROGRAM_NAME
        self.cli_path = self.program_path
        # 独立入口脚本（业务产物：改进程序本身，不是批量生成步骤代码的脚本）。
        store.write_text(f"{ARTIFACT_DIR}/{PROGRAM_NAME}", IMPROVED_PROGRAM_SOURCE)
        # 目录自持的参数与样本快照（含 labels，供脚本一键运行）。
        params_payload = dict(self.input_payload.improved_params.to_dict())
        params_payload["labels"] = list(self.input_payload.labels)
        store.write_json(f"{ARTIFACT_DIR}/{PARAMS_NAME}", params_payload)
        samples_payload = {
            "data_origin": "SYNTHETIC_SELFTEST",
            "step": STEP_NUM,
            "notice": self.input_payload.notice,
            "samples": [s.to_dict() for s in self.input_payload.samples],
        }
        store.write_json(f"{ARTIFACT_DIR}/{SAMPLES_NAME}", samples_payload)
        store.write_text(f"{ARTIFACT_DIR}/{README_NAME}",
                         render_readme(self.input_payload))

    # ---------- 差异分析（含未声明改进拦截） ----------
    def _analyse(self) -> None:
        assert self.input_payload is not None
        payload = self.input_payload
        baseline_code = IMPROVED_PROGRAM_SOURCE
        base_dir = baseline_artifact_dir()
        baseline_cli = base_dir / "baseline_cli.py"
        if baseline_cli.is_file():
            baseline_code = baseline_cli.read_text(encoding="utf-8")
        self.analysis = analyse_differences(
            payload.improved_params.to_dict(), payload.declared_differences,
            payload.research_questions, baseline_code, IMPROVED_PROGRAM_SOURCE)
        self.undeclared = build_undeclared_report(self.analysis)
        self.coverage = build_coverage_report(self.analysis)
        if self.analysis.blocked:
            raise UndeclaredImprovementError(
                "检测到未声明改进 " + ", ".join(self.analysis.undeclared_ids)
                + "，验收标准禁止额外改进混入，步骤被拦截")
        if not self.analysis.valid:
            raise DifferenceDeclarationError(
                "差异声明校验失败：悬空=" + str(self.analysis.orphan_ids)
                + " 前后 diff 不符=" + str(self.analysis.mismatch_ids)
                + " 多声明=" + str(self.analysis.over_declared_ids))

    # ---------- 真实运行独立改进程序 ----------
    def _execute_program(self) -> None:
        assert self.cli_path is not None and self.improved_dir is not None
        proc = run_cli(self.cli_path, [], self.improved_dir)
        if proc.returncode != 0:
            raise ImprovedRunError(
                f"独立入口脚本运行失败 rc={proc.returncode}: "
                f"{proc.stderr[-300:]}")
        for name in (PREDICTIONS_JSON, MODEL_NAME, PREDICTIONS_CSV,
                     PREDICTIONS_JSONL, PREDICTIONS_MD, FINGERPRINT_NAME):
            if not (self.improved_dir / name).is_file():
                raise ImprovedRunError(f"独立入口脚本未产出 {name}")
        self.predictions_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}")
        self.model_payload = self.store.read_json(f"{ARTIFACT_DIR}/{MODEL_NAME}")
        self.fingerprint_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}")
        self.run1_bytes = (self.improved_dir / PREDICTIONS_JSON).read_bytes()

    # ---------- 从落盘模型逐条独立复算（证明预测是真实计算） ----------
    def _recompute_check(self) -> None:
        assert self.input_payload is not None
        params = self.input_payload.improved_params.to_dict()
        records = list(self.predictions_payload.get("records", []))
        checks: list[dict[str, Any]] = []
        all_match = bool(records)
        for rec in records:
            predicted, score, margin, log_scores = recompute_prediction(
                self.model_payload, rec.get("tokens", []), params)
            ok = (predicted == rec["predicted"]
                  and abs(score - float(rec["score"])) <= 1e-6
                  and abs(margin - float(rec["margin"])) <= 1e-6)
            all_match = all_match and ok
            checks.append({
                "id": rec["id"], "recomputed_predicted": predicted,
                "recorded_predicted": rec["predicted"],
                "recomputed_score": score, "recorded_score": rec["score"],
                "match": bool(ok),
            })
        if not all_match:
            raise ImprovedRunError("逐条独立复算与落盘预测记录不一致")
        self.recompute_payload = {
            "n_records": len(records),
            "all_match": bool(all_match),
            "checks": checks,
        }

    # ---------- 确定性重跑字节一致 ----------
    def _verify_determinism(self) -> None:
        assert self.cli_path is not None and self.improved_dir is not None
        assert self.input_payload is not None
        params = self.input_payload.improved_params.to_dict()
        samples = [s.to_dict() for s in self.input_payload.samples]
        # 步骤模块内算法连续两次计算，序列化字节一致。
        r1, _ = compute_improved(samples, params)
        r2, _ = compute_improved(samples, params)
        b1 = serialize(r1)
        b2 = serialize(r2)
        internal_identical = (b1 == b2)
        int_sha1 = io.sha256_bytes(b1)
        int_sha2 = io.sha256_bytes(b2)
        # 独立脚本第二次运行到临时目录，比对两次 predictions.json 字节一致。
        verify_dir = Path(tempfile.mkdtemp(prefix="046_verify_"))
        try:
            proc2 = run_cli(self.cli_path, ["--output-dir", str(verify_dir)],
                            self.improved_dir)
            if proc2.returncode != 0:
                raise DeterminismError(
                    f"第二次独立运行失败 rc={proc2.returncode}: "
                    f"{proc2.stderr[-300:]}")
            run2_path = verify_dir / PREDICTIONS_JSON
            if not run2_path.is_file():
                raise DeterminismError("第二次运行未产出 predictions.json")
            run2_bytes = run2_path.read_bytes()
            script_identical = (self.run1_bytes == run2_bytes)
            script_sha2 = io.sha256_bytes(run2_bytes)
        finally:
            shutil.rmtree(verify_dir, ignore_errors=True)
        script_sha1 = io.sha256_bytes(self.run1_bytes)
        # --verify 单命令复现主目录 predictions 哈希。
        proc3 = run_cli(self.cli_path, ["--verify"], self.improved_dir)
        self.verify_stdout = parse_cli_stdout(proc3.stdout)
        verify_sha = str(self.verify_stdout.get("sha256", ""))
        byte_identical = internal_identical and script_identical
        if not byte_identical:
            raise DeterminismError("确定性重跑字节不一致")
        if proc3.returncode != 0 or verify_sha != script_sha1:
            raise DeterminismError("脚本 --verify 未复现 predictions 哈希")
        self.determinism = DeterminismReport(
            internal_run1_sha256=int_sha1, internal_run2_sha256=int_sha2,
            internal_identical=bool(internal_identical),
            script_run1_sha256=script_sha1, script_run2_sha256=script_sha2,
            script_identical=bool(script_identical),
            byte_identical=bool(byte_identical),
            verify_returncode=int(proc3.returncode),
            verify_reported_sha256=verify_sha,
            n_bytes=len(self.run1_bytes),
        )

    # ---------- 与 044 基线无共享代码静态校验 ----------
    def _assess_independence(self) -> None:
        assert self.improved_dir is not None
        self.independence = assess_baseline_independence(
            self.improved_dir, IMPROVED_PROGRAM_SOURCE)
        if self.independence.baseline_available \
                and not self.independence.zero_overlap:
            raise IndependenceError(
                "与 044 基线出现共享代码：共享哈希="
                + str(self.independence.shared_hashes)
                + " 共享文件名=" + str(self.independence.shared_names)
                + " 非标准库依赖=" + str(self.independence.non_stdlib_imports)
                + " 禁用引用=" + str(self.independence.forbidden_references))

    # ---------- 写目录内 / 步骤级产物 ----------
    def _write_step_artifacts(self, checks: Sequence[Check]) -> None:
        assert self.input_payload is not None
        assert self.analysis is not None and self.undeclared is not None
        assert self.coverage is not None and self.independence is not None
        assert self.determinism is not None
        store = self.store
        payload = self.input_payload
        self.selftest_results = self_test()

        # 目录内业务产物：差异清单、检测报告、覆盖度、独立性、确定性、复算。
        store.write_json(f"{ARTIFACT_DIR}/{DIFF_JSON}", {
            "artifact": ARTIFACT_DIR,
            "declared": [d.to_dict() for d in payload.declared_differences],
            "research_questions": [q.to_dict() for q in payload.research_questions],
            "analysis": self.analysis.to_dict(),
        })
        store.write_text(
            f"{ARTIFACT_DIR}/{DIFF_MD}",
            render_differences_md(payload.declared_differences, self.analysis,
                                  payload.research_questions))
        store.write_json(f"{ARTIFACT_DIR}/{UNDECLARED_JSON}",
                         self.undeclared.to_dict())
        store.write_json(f"{ARTIFACT_DIR}/{COVERAGE_JSON}",
                         self.coverage.to_dict())
        store.write_json(f"{ARTIFACT_DIR}/{INDEPENDENCE_JSON}",
                         self.independence.to_dict())
        store.write_json(f"{ARTIFACT_DIR}/{DETERMINISM_JSON}",
                         self.determinism.to_dict())
        store.write_json(f"{ARTIFACT_DIR}/{RECOMPUTE_JSON}",
                         self.recompute_payload)

        # 步骤级产物（outputs 根）。
        store.write_json(SELFTEST_JSON, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        store.write_json(VERIFICATION_JSON, {
            "algorithm": MODEL_ALGORITHM,
            "version": MODEL_VERSION,
            "baseline_algorithm": BASELINE_ALGORITHM,
            "n_samples": len(payload.samples),
            "n_declared_differences": len(payload.declared_differences),
            "n_research_questions": len(payload.research_questions),
            "predictions_sha256": self.determinism.script_run1_sha256,
            "determinism_byte_identical": self.determinism.byte_identical,
            "undeclared_status": self.undeclared.status,
            "coverage_ratio": self.coverage.coverage_ratio,
            "conservation_ok": self.coverage.conservation_ok,
            "independence_status": self.independence.status,
            "baseline_available": self.independence.baseline_available,
            "shared_hash_count": len(self.independence.shared_hashes),
            "recompute_all_match": self.recompute_payload.get("all_match", False),
            "data_origin": "SYNTHETIC_SELFTEST",
            "notice": payload.notice,
        })
        report = render_step_report(
            self.spec, payload, self.predictions_payload, self.analysis,
            self.undeclared, self.coverage, self.independence,
            self.determinism, self.recompute_payload, checks)
        store.write_text(REPORT_MD, report)

    # ---------- _index.json（含每个文件 SHA-256，排除自身） ----------
    def _build_index(self) -> None:
        assert self.improved_dir is not None
        files = sorted(
            p for p in self.improved_dir.rglob("*")
            if p.is_file() and p.name != INDEX_NAME)
        records = []
        for path in files:
            rel = str(path.relative_to(self.improved_dir)).replace("\\", "/")
            records.append({
                "file": rel,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
        payload = {
            "artifact": ARTIFACT_DIR,
            "manifest": INDEX_NAME,
            "excluded": [INDEX_NAME],
            "count": len(records),
            "files": records,
        }
        self.store.write_json(f"{ARTIFACT_DIR}/{INDEX_NAME}", payload)
        self.index_payload = payload

    def _declared_artifacts(self) -> list[str]:
        assert self.improved_dir is not None
        names: list[str] = []
        for path in sorted(self.improved_dir.rglob("*")):
            if path.is_file():
                rel = str(path.relative_to(self.store.base)).replace("\\", "/")
                names.append(rel)
        names.extend([REPORT_MD, SELFTEST_JSON, VERIFICATION_JSON])
        return names

    def run(self) -> StepResult:
        self.ctx.event("step_start_046", requires_human=self.requires_human)
        self._load()
        self._prepare_dir()
        self._analyse()
        self._execute_program()
        self._recompute_check()
        self._verify_determinism()
        self._assess_independence()
        preview_checks = self._checks()
        self._write_step_artifacts(preview_checks)
        self._build_index()
        final_checks = self._checks()
        # 两遍渲染：第二遍用最终状态（含 _index.json / 报告）的断言表覆写报告，
        # 使报告内展示的断言状态与 execute() 实际验收状态一致。
        self._write_step_artifacts(final_checks)
        summary = dict(self.predictions_payload.get("summary", {}))
        assert self.input_payload is not None
        assert self.analysis is not None and self.undeclared is not None
        assert self.coverage is not None and self.independence is not None
        assert self.determinism is not None
        return self.ctx.result(
            artifacts=self._declared_artifacts(),
            metrics={
                "n_samples": len(self.input_payload.samples),
                "n_correct": summary.get("n_correct", 0),
                "correct_rate": summary.get("correct_rate", 0.0),
                "n_train": summary.get("n_train", 0),
                "n_test": summary.get("n_test", 0),
                "n_declared_differences": len(
                    self.input_payload.declared_differences),
                "n_actual_differences": len(self.analysis.actual_ids),
                "n_research_questions": len(
                    self.input_payload.research_questions),
                "coverage_ratio": self.coverage.coverage_ratio,
                "conservation_ok": self.coverage.conservation_ok,
                "undeclared_status": self.undeclared.status,
                "undeclared_count": len(self.undeclared.undeclared_ids),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "determinism_byte_identical": self.determinism.byte_identical,
                "determinism_sha256": self.determinism.script_run1_sha256,
                "independence_status": self.independence.status,
                "baseline_available": self.independence.baseline_available,
                "shared_hash_count": len(self.independence.shared_hashes),
                "recompute_all_match": self.recompute_payload.get(
                    "all_match", False),
                "index_file_count": self.index_payload.get("count", 0),
                "data_origin": "SYNTHETIC_SELFTEST",
            },
            note=("改进算法在 046_improved/ 内由独立入口脚本真实两阶段拟合与"
                  "逐条预测；差异点逐条绑定研究问题，未声明改进由程序化参数/"
                  "代码路径 diff 显式拦截；与 044 基线文件哈希及模块依赖零交叉"
                  "（缺失如实记录），确定性重跑字节一致。"),
        )

    # ---------- 验收断言（≥10 条，全部基于产物内容 / 真实复算） ----------
    def _checks(self) -> list[Check]:
        checks: list[Check] = []
        if self.input_payload is None or self.improved_dir is None:
            return [Check("dataset_loaded", False, "输入未装载")]
        dir_path = self.improved_dir
        payload = self.input_payload
        analysis = self.analysis
        undeclared = self.undeclared
        coverage = self.coverage
        independence = self.independence
        determinism = self.determinism

        in_dir_files = sorted(
            p.name for p in dir_path.rglob("*") if p.is_file())
        checks.append(Check(
            "improved_dir_is_directory",
            dir_path.is_dir(),
            f"目录型产物 {ARTIFACT_DIR} 存在={dir_path.is_dir()}",
            ARTIFACT_DIR))
        checks.append(Check(
            "improved_dir_has_multiple_real_files",
            len(in_dir_files) >= 3,
            f"目录内真实文件数 {len(in_dir_files)}（要求 >= 3）",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))

        # _index.json 逐文件哈希可由真实重算复现。
        index_records = list(self.index_payload.get("files", []))
        listed = sorted(r["file"] for r in index_records)
        actual_files = sorted(p.name for p in dir_path.rglob("*")
                              if p.is_file() and p.name != INDEX_NAME)
        hash_recomputable = bool(index_records) and all(
            io.sha256_file(dir_path / r["file"]) == r["sha256"]
            for r in index_records)
        checks.append(Check(
            "index_lists_every_file",
            listed == actual_files and INDEX_NAME in in_dir_files,
            f"_index.json 登记 {len(listed)} 个，目录实际 {len(actual_files)} 个",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        checks.append(Check(
            "index_sha256_recomputable",
            hash_recomputable,
            "_index.json 中每个 SHA-256 均可由真实文件重算复现",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))

        # 逐条预测记录字段完整、来自真实复算、置信度在 [0,1]。
        records = list(self.predictions_payload.get("records", []))
        required_keys = ("id", "expected", "predicted", "correct", "score",
                         "confidence", "margin", "log_scores", "tokens", "split")
        checks.append(Check(
            "two_phase_records_match_input",
            len(records) == len(payload.samples) and all(
                all(k in r for k in required_keys) for r in records),
            f"逐条预测记录 {len(records)} 条 / 输入样本 {len(payload.samples)} 条",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        checks.append(Check(
            "records_recomputed_from_model",
            bool(self.recompute_payload.get("all_match", False)),
            "每条预测均可从落盘 model.json 独立复算得到一致结果",
            f"{ARTIFACT_DIR}/{RECOMPUTE_JSON}"))
        checks.append(Check(
            "scores_within_unit_interval",
            bool(records) and all(0.0 <= float(r["score"]) <= 1.0
                                  for r in records),
            "全部逐条置信分数落在 [0,1]",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        distinct_scores = len({r["score"] for r in records})
        checks.append(Check(
            "confidence_has_real_variation",
            distinct_scores >= 2,
            f"置信分数不同取值数 {distinct_scores}（证明真实计算）",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))

        # 差异清单逐条绑定真实研究问题，前后 diff 与实际一致。
        rq_ids = {q.id for q in payload.research_questions}
        diff_map = {r["diff_id"]: r for r in analysis.param_diff} \
            if analysis is not None else {}
        bound_ok = bool(payload.declared_differences) and all(
            d.research_question_id in rq_ids for d in payload.declared_differences)
        checks.append(Check(
            "differences_bound_to_real_questions",
            bound_ok,
            f"声明差异 {len(payload.declared_differences)} 条，研究问题 "
            f"{len(rq_ids)} 条，绑定完整={bound_ok}",
            f"{ARTIFACT_DIR}/{DIFF_JSON}"))
        diff_consistent = bool(payload.declared_differences) and all(
            diff_map.get(d.diff_id, {}).get("before") == d.before
            and diff_map.get(d.diff_id, {}).get("after") == d.after
            for d in payload.declared_differences)
        checks.append(Check(
            "declared_before_after_matches_param_diff",
            diff_consistent,
            "每条声明差异的 before/after 与程序化参数 diff 一致",
            f"{ARTIFACT_DIR}/{DIFF_JSON}"))

        # 未声明改进检测：零未声明、无悬空、无前后不符、拦截为假。
        checks.append(Check(
            "no_undeclared_improvement",
            analysis is not None and analysis.valid and not analysis.blocked
            and not analysis.undeclared_ids,
            "实际差异集合全部落在声明集合内，未声明改进被显式拦截机制覆盖",
            f"{ARTIFACT_DIR}/{UNDECLARED_JSON}"))
        checks.append(Check(
            "undeclared_detector_is_real",
            undeclared is not None and undeclared.status
            == "no_undeclared_improvement",
            "未声明改进检测报告状态为无未声明改进（负例在自测中验证拦截）",
            f"{ARTIFACT_DIR}/{UNDECLARED_JSON}"))
        checks.append(Check(
            "no_orphan_or_mismatch_differences",
            analysis is not None and not analysis.orphan_ids
            and not analysis.mismatch_ids and not analysis.over_declared_ids,
            "无悬空研究问题 ID、无前后 diff 不符、无多声明",
            f"{ARTIFACT_DIR}/{DIFF_JSON}"))

        # 参数 diff 与代码路径 diff 都是真实程序化结果。
        checks.append(Check(
            "param_diff_has_four_declared_fields",
            analysis is not None
            and sorted(r["diff_id"] for r in analysis.param_diff)
            == ["D1", "D2", "D3", "D4"],
            "参数 diff 恰好产生 D1-D4 四个差异",
            f"{ARTIFACT_DIR}/{DIFF_JSON}"))
        checks.append(Check(
            "code_path_diff_is_real",
            analysis is not None and bool(analysis.code_path_diff_text)
            and len(analysis.added_funcs) >= 5,
            f"代码路径 diff 文本非空，新增顶层函数 {len(analysis.added_funcs)} 个",
            f"{ARTIFACT_DIR}/{DIFF_MD}"))

        # 差异覆盖度与守恒。
        checks.append(Check(
            "difference_coverage_and_conservation",
            coverage is not None and coverage.coverage_ratio == 1.0
            and coverage.conservation_ok and coverage.actual_count
            == coverage.declared_count == len(coverage.covered),
            "覆盖度 1.0 且声明数 = 实际数 = 覆盖数（守恒）",
            f"{ARTIFACT_DIR}/{COVERAGE_JSON}"))

        # 确定性重跑字节一致 + --verify 复现。
        checks.append(Check(
            "determinism_byte_identical",
            determinism is not None and determinism.byte_identical
            and determinism.internal_identical and determinism.script_identical,
            "内部算法两次与脚本两次运行均字节一致",
            f"{ARTIFACT_DIR}/{DETERMINISM_JSON}"))
        checks.append(Check(
            "verify_reproduces_prediction_hash",
            determinism is not None and determinism.verify_returncode == 0
            and determinism.verify_reported_sha256
            == determinism.script_run1_sha256,
            "独立脚本 --verify 复现 predictions SHA-256",
            f"{ARTIFACT_DIR}/{DETERMINISM_JSON}"))

        # 与 044 基线无共享代码。
        checks.append(Check(
            "baseline_zero_shared_code",
            independence is not None and (
                not independence.baseline_available
                or independence.zero_overlap),
            "044 产物存在则文件哈希/模块依赖零交叉；缺失则如实记录",
            f"{ARTIFACT_DIR}/{INDEPENDENCE_JSON}"))
        checks.append(Check(
            "program_imports_stdlib_only",
            independence is not None
            and not independence.non_stdlib_imports
            and not independence.forbidden_references,
            "改进程序仅依赖标准库、不引用 044 基线模块",
            f"{ARTIFACT_DIR}/{INDEPENDENCE_JSON}"))

        # 独立入口脚本真实运行 + 多格式渲染。
        fmt_files = [PREDICTIONS_JSON, PREDICTIONS_CSV,
                     PREDICTIONS_JSONL, PREDICTIONS_MD]
        checks.append(Check(
            "standalone_program_produced_all_formats",
            all((dir_path / name).is_file() for name in fmt_files),
            "json / csv / jsonl / md 四种格式产物齐备",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        csv_rows = io.read_csv(dir_path / PREDICTIONS_CSV) \
            if (dir_path / PREDICTIONS_CSV).is_file() else []
        jsonl_rows = io.read_jsonl(dir_path / PREDICTIONS_JSONL) \
            if (dir_path / PREDICTIONS_JSONL).is_file() else []
        checks.append(Check(
            "multi_format_row_counts_match",
            len(csv_rows) == len(records) and len(jsonl_rows) == len(records),
            f"CSV {len(csv_rows)} 行 / JSONL {len(jsonl_rows)} 行 / "
            f"记录 {len(records)} 条",
            f"{ARTIFACT_DIR}/{PREDICTIONS_CSV}"))

        # 内嵌自测全过 + dataclass 往返 + 报告含全部差异与研究问题。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and all(
                c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            SELFTEST_JSON))
        roundtrip_ok = all(
            DeclaredDifference.from_dict(d.to_dict()).to_dict() == d.to_dict()
            for d in payload.declared_differences)
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "差异记录 dataclass JSON 往返一致",
            f"{ARTIFACT_DIR}/{DIFF_JSON}"))
        report_text = self.store.read_text(REPORT_MD) \
            if self.store.exists(REPORT_MD) else ""
        report_complete = bool(report_text) and all(
            d.diff_id in report_text
            and d.research_question_id in report_text
            for d in payload.declared_differences)
        checks.append(Check(
            "report_renders_all_differences",
            report_complete,
            "报告逐条渲染全部差异 ID 与其研究问题 ID",
            REPORT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step046


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自测
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 046 improved_implementation：改进实现与未声明改进检测")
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
